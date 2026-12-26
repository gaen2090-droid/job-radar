"""python -m crawler [--only naver,kakao]"""
import argparse
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .filters import AI, classify_emp, classify_exp, classify_role, evaluate, too_senior
from .http import RobotsBlocked, get
from .sources import ADAPTERS, strip_html

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "data" / "jobs.json"
CACHE = ROOT / "site" / "data" / "detail_cache.json"
KST = timezone(timedelta(hours=9))
MAX_DETAILS = 40   # 한 번 실행에 회사당 본문을 확인할 최대 공고 수
STALE_DAYS = 7     # 수집 실패한 회사의 이전 공고를 유지하는 기간


def norm_date(v):
    """'YYYY-MM-DD' 또는 None(상시·채용 시 마감)."""
    v = str(v or "")
    m = re.match(r"(\d{4})[-./]?(\d{2})[-./]?(\d{2})", v)
    if not m or int(m[1]) >= 2090:
        return None
    if v.endswith("Z") and "T" in v:
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(KST).date().isoformat()
        except ValueError:
            pass
    return "-".join(m.groups())


def enrich(raw, cache, key, budget, ai_company):
    """목록에 경력/전환 정보가 없을 때만 상세 페이지 본문을 확인한다."""
    if raw.get("text") or not raw.get("url") or not classify_role(raw["title"], raw["jobs"]):
        return
    exp0, years0 = classify_exp(raw.get("exp"), raw["title"])
    need_years = exp0 == "career" and years0 is None and (
        ai_company or AI.search(raw["title"]) or classify_emp(raw.get("emp"), raw["title"]) == "contract")  # "경력"으로만 적힌 공고는 본문에서 연차를 찾는다
    unknown = exp0 is None or need_years or classify_emp(raw.get("emp"), raw["title"]) == "intern"
    if not unknown:
        return
    if key not in cache:
        if budget[0] <= 0:
            return
        budget[0] -= 1
        try:
            text = strip_html(get(raw.get("detail") or raw["url"]))
        except Exception:
            return
        # 본문은 저장하지 않고 판정에 필요한 문구만 요약해 남긴다
        exp, years = classify_exp(text=text)
        cache[key] = {"exp": "경력무관" if exp in ("any", "new") else f"경력 {years}년 이상" if exp else "",
                      "emp": {"intern_convert": "채용연계형", "intern_trial": "체험형"}.get(classify_emp("인턴", "", text), "")
                      if classify_emp(raw.get("emp"), raw["title"]) == "intern" else ""}
    c = cache[key]
    if not need_years or re.match(r"경력 \d", c["exp"]):
        raw["exp"] = f"{raw.get('exp') or ''} {c['exp']}".strip()
    raw["emp"] = f"{raw.get('emp') or ''} {c['emp']}".strip()


def crawl(c, cache, today):
    rows = ADAPTERS[c["type"]](c)
    budget, out = [MAX_DETAILS], []
    for raw in rows:
        raw["title"] = re.sub(r"\s+", " ", html.unescape(raw.get("title") or "")).strip()
        raw["jobs"] = [str(j) for j in raw.get("jobs") or [] if j]
        deadline = norm_date(raw.get("deadline"))
        if not raw["title"] or (deadline and deadline < today):
            continue
        if re.search(r"일본|japan|tokyo|도쿄|singapore|싱가포르|taiwan|대만|미국|베트남", raw.get("location") or "", re.I):
            continue  # 해외 근무
        key = f"{c['id']}:{raw['id']}"
        enrich(raw, cache, key, budget, c.get("ai_company", False))
        res = evaluate(raw, c.get("ai_company", False), c.get("game", False))
        if res:
            out.append({"id": key, "source": c["id"], "company": raw.get("company") or c["name"], "title": raw["title"],
                        "url": raw.get("url") or c["home"], "location": raw.get("location") or "", "deadline": deadline,
                        "posted": norm_date(raw.get("posted")), **res})
    return len(rows), out


def load(path, default):
    return json.loads(path.read_text("utf-8")) if path.exists() else default


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="쉼표로 구분한 회사 id")
    only = ap.parse_args().only
    companies = json.loads((ROOT / "companies.json").read_text("utf-8"))
    if only and (bad := set(only.split(",")) - {c["id"] for c in companies}):
        sys.exit(f"companies.json에 없는 id: {', '.join(sorted(bad))}")
    now = datetime.now(KST)
    today = now.date().isoformat()
    prev = load(OUT, {"jobs": [], "sources": []})
    cache = load(CACHE, {})
    prev_jobs = {j["id"]: j for j in prev["jobs"]}
    prev_src = {s["id"]: s for s in prev["sources"]}
    active = [c for c in companies if not only or c["id"] in only.split(",")]

    def run(c):
        try:
            return c, *crawl(c, cache, today), None
        except Exception as e:
            return c, 0, [], e

    with ThreadPoolExecutor(8) as ex:
        results = {r[0]["id"]: r for r in ex.map(run, active)}

    jobs, sources = [], []
    for c in companies:
        info = {"id": c["id"], "name": c["name"], "home": c["home"]}
        old = [j for j in prev_jobs.values() if j["source"] == c["id"] and not (j["deadline"] and j["deadline"] < today)
               and not too_senior(j["title"], j["years"])]
        if c["id"] not in results:  # --only 로 건너뛴 회사는 그대로 둔다
            jobs += old
            if c["id"] in prev_src:
                sources.append(prev_src[c["id"]])
            continue
        _, total, found, err = results[c["id"]]
        last_ok = prev_src.get(c["id"], {}).get("last_ok")
        if err:
            status = "blocked" if isinstance(err, RobotsBlocked) else "error"
            limit = (now.date() - timedelta(days=STALE_DAYS)).isoformat()
            if status == "error" and last_ok and last_ok >= limit:
                jobs += old
            sources.append({**info, "status": status, "last_ok": last_ok, "error": str(err)[:200], "total": 0, "kept": 0})
        else:
            jobs += found
            sources.append({**info, "status": "ok", "last_ok": today, "total": total, "kept": len(found)})
        s = sources[-1]
        print(f"[{s['status']:7}] {c['name']}: 전체 {s['total']} → 선별 {s['kept']} {s.get('error', '')}")

    # 계열사 공고가 그룹 사이트와 자회사 사이트에 함께 올라오면 하나만 남긴다
    unique = {}
    for j in jobs:
        title = re.sub(r"\[[^\]]*\]|\([^)]*계약[^)]*\)", "", j["title"]).replace(j["company"], "")
        k = re.sub(r"[\W_]+", "", f"{j['company']}{title}").lower()
        if k not in unique or (unique[k]["exp"] is None and j["exp"]):  # 경력 정보가 있는 쪽을 남긴다
            unique[k] = j
    jobs = list(unique.values())

    for j in jobs:
        j["first_seen"] = prev_jobs.get(j["id"], j).get("first_seen") or today
    jobs.sort(key=lambda j: (j.get("posted") or j["first_seen"], j["id"]), reverse=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"updated": now.isoformat(timespec="minutes"), "jobs": jobs, "sources": sources},
                              ensure_ascii=False, indent=1), "utf-8")
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0, sort_keys=True), "utf-8")
    print(f"\n조건 일치 {sum(j['status'] == 'match' for j in jobs)}건, 확인 필요 {sum(j['status'] == 'check' for j in jobs)}건")
    if results and all(r[3] and not isinstance(r[3], RobotsBlocked) for r in results.values()):
        sys.exit("모든 사이트 수집 실패")


if __name__ == "__main__":
    main()
