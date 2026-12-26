"""채용 사이트별 수집기. 각 함수는 공통 형식의 dict 목록을 돌려준다.

{id, title, url, company?, jobs[], exp, emp, deadline, posted, location, text?, detail?}
text(본문)는 판정에만 쓰고 저장하지 않는다. detail은 본문을 받는 주소가 url과 다를 때만 넣는다.
"""
import html as H
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from .filters import classify_role
from .http import RobotsBlocked, get, get_json


def strip_html(s):
    s = re.sub("[\u200b-\u200d\ufeff]", "", s or "")
    s = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", H.unescape(s))
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def next_data(page):
    m = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if not m:
        raise ValueError("__NEXT_DATA__ 없음 (페이지 구조 변경 가능성)")
    return json.loads(m.group(1))["props"]["pageProps"]


def names(items, key="name"):
    return [i[key] for i in items or [] if isinstance(i, dict) and i.get(key)]


def need(d, key):
    """응답 형식이 바뀌면 '0건'으로 조용히 넘어가지 않고 오류로 드러낸다."""
    if not isinstance(d, dict) or not isinstance(d.get(key), list):
        raise ValueError(f"응답에 '{key}' 목록이 없음 (사이트 구조 변경 가능성)")
    return d[key]


# --- 대형 IT ---------------------------------------------------------------
def naver(c):
    api, first, seen = "https://recruit.navercorp.com/rcrt/loadJobList.do", 0, {}
    while True:
        d = get_json(api, params={"firstIndex": first}, headers={"Referer": "https://recruit.navercorp.com/rcrt/list.do"})
        rows = need(d, "list")
        before = len(seen)
        for r in rows:
            seen[r["annoId"]] = r
        first += len(rows)
        if not rows or len(seen) == before or first >= int(d.get("totalSize") or 0):
            break
    return [{"id": r["annoId"], "title": r.get("annoSubject"), "company": r.get("sysCompanyCdNm"),
             "url": f"https://recruit.navercorp.com/rcrt/view.do?annoId={r['annoId']}",
             "jobs": [r.get("subJobCdNm"), r.get("classCdNm")], "exp": r.get("entTypeCdNm"),
             "emp": r.get("empTypeCdNm"), "deadline": r.get("endYmdTime") or r.get("endYmd"), "posted": r.get("staYmdTime") or r.get("staYmd")}
            for r in seen.values() if r.get("stateCd") in (None, "0040")]


def kakao(c):
    out = {}
    for part in ("BUSINESS_SERVICES", "STAFF", "TECHNOLOGY", "DESIGN"):
        page = 1
        while True:
            d = get_json("https://careers.kakao.com/public/api/job-list",
                         params={"part": part, "company": "ALL", "page": page})
            for r in need(d, "jobList"):
                if r.get("closeFlag"):
                    continue
                out[r["realId"]] = {
                    "id": r["realId"], "title": r.get("jobOfferTitle"), "company": r.get("companyName") or "카카오",
                    "url": f"https://careers.kakao.com/jobs/{r['realId']}", "jobs": [r.get("jobPartName")],
                    "emp": r.get("employeeTypeName"), "location": r.get("locationName"),
                    "deadline": r.get("endDate") or r.get("resumeSubmissionEndDatetime"), "posted": r.get("regDate"),
                    "text": strip_html(" ".join(str(r.get(k) or "") for k in
                                                ("introduction", "workContentDesc", "qualification", "jobOfferProcessDesc")))}
            if page >= int(d.get("totalPage") or 1):
                break
            page += 1
    return list(out.values())


def line(c):
    d = get_json("https://careers.linecorp.com/page-data/ko/jobs/page-data.json")
    out = []
    for e in need(d["result"]["data"]["allStrapiJobs"], "edges"):
        r = e["node"]
        regions = " ".join(names(r.get("regions")) + names(r.get("cities")))
        if not r.get("publish") or not r.get("is_public"):
            continue
        if not re.search(r"korea|한국|seoul|서울|bundang|분당|gwacheon|과천", regions, re.I):
            continue  # 해외 법인 공고 제외
        out.append({"id": r["strapiId"], "title": r.get("title"), "company": (names(r.get("companies")) or ["LINE"])[0],
                    "url": f"https://careers.linecorp.com/ko/jobs/{r['strapiId']}",
                    "jobs": names(r.get("job_fields")) + names(r.get("job_unit")),
                    "emp": " ".join(names(r.get("employment_type"))), "location": ", ".join(names(r.get("cities"))),
                    "deadline": None if r.get("until_filled") else r.get("end_date"), "posted": r.get("start_date")})
    return out


def toss(c):
    d = get_json("https://api-public.toss.im/api/v3/ipd-eggnog/career/jobs",
                 headers={"Origin": "https://toss.im", "Referer": "https://toss.im/career/jobs"})

    out = []
    for r in need(d, "success"):
        meta = {m.get("name", ""): m.get("value") for m in r.get("metadata") or []}

        def m(part):
            return next((str(v) for k, v in meta.items() if part in k and v), "")
        if m("미노출").lower() == "true":
            continue
        out.append({"id": r["id"], "title": r.get("title"), "company": m("소속 자회사") or "토스",
                    "url": r.get("absolute_url") or f"https://toss.im/career/job-detail?gh_jid={r['id']}",
                    "jobs": [m("세부 포지션"), m("Job Category")], "emp": m("Employment_Type"),
                    "location": (r.get("location") or {}).get("name"), "deadline": m("클로징 일자"), "posted": r.get("first_published"),
                    "text": strip_html(r.get("content"))})
    return out


def daangn(c):
    page = get("https://careers.daangn.com/jobs/")
    cards = re.findall(r"(<li\b[^>]*\bdata-job-card[^>]*>)(.*?)</li>", page, re.S)
    if not cards:
        raise ValueError("공고 카드를 찾지 못함 (페이지 구조 변경 가능성)")
    out = []
    for tag, body in cards:
        attr = {k: H.unescape(v) for k, v in re.findall(r'data-([\w-]+)="([^"]*)"', tag)}
        href, h3 = re.search(r'href="([^"]+)"', body), re.search(r"<h3[^>]*>(.*?)</h3>", body, re.S)
        if not href or not h3:
            continue
        etype = attr.get("employment-type", "")
        out.append({"id": href.group(1).rstrip("/").split("/")[-1], "title": strip_html(h3.group(1)),
                    "url": "https://careers.daangn.com" + href.group(1),
                    "company": "당근페이" if "pay" in attr.get("corporate", "").lower() else "당근",
                    "jobs": [s.replace("-", " ") for s in attr.get("department-slugs", "").split()],
                    "emp": etype.replace("-", " ").replace("_", " ")})
    return out


def woowahan(c):
    out, page = [], 0
    while True:
        d = get_json("https://career.woowahan.com/w1/recruits", params={"page": page, "size": 100}).get("data") or {}

        def nm(v):
            return next((str(v[k]) for k in ("primaryName", "recruitItemName", "name", "text") if v.get(k)), "") if isinstance(v, dict) else ""
        for r in need(d, "list"):
            out.append({"id": r["recruitSeq"], "title": r.get("recruitName"), "jobs": [nm(r.get("jobGroup"))],
                        "url": f"https://career.woowahan.com/recruitment/{r['recruitSeq']}/detail",
                        "exp": nm(r.get("careerType")), "emp": nm(r.get("employmentType")), "deadline": r.get("recruitEndDate")})
        page += 1
        if page >= int(d.get("totalPageNumber") or 1):
            return out


def kakaobank(c):
    out, page = [], 1
    while True:
        d = get_json("https://recruit.kakaobank.com/api/recruits", body={"pageNumber": page},
                     headers={"Referer": "https://recruit.kakaobank.com/jobs"})
        for r in need(d, "list"):
            u = r.get("recruitNoticeUrl") or "recruit.kakaobank.com/jobs"
            out.append({"id": r["recruitNoticeSn"], "title": r.get("recruitNoticeName"),
                        "url": u if u.startswith("http") else "https://" + u, "jobs": [r.get("recruitClassName")],
                        "exp": r.get("recruitTypeName"), "emp": r.get("recruitTypeName"), "deadline": r.get("receiveEndDatetime"),
                        "posted": r.get("receiveStartDatetime")})
        if page >= int((d.get("paging") or {}).get("totalPages") or 0):
            return out
        page += 1


def nhn(c):
    out, page = [], 0
    while page < 20:
        d = get_json("https://careers.nhn.com/v1/job-postings", params={"page": page, "size": 100},
                     headers={"Referer": "https://careers.nhn.com/recruits"})
        rows = need(d, "result")
        for r in rows:
            if r.get("postingYn") == "Y" and r.get("finishYn") != "Y":
                s = r.get("jobSeries") or []
                out.append({"id": r["id"], "title": r.get("name"), "company": (r.get("corporation") or {}).get("name") or "NHN",
                            "url": f"https://careers.nhn.com/recruits/{r['id']}",
                            "jobs": names(s) + [(x.get("jobGroup") or {}).get("name") for x in s],
                            "exp": (r.get("careerType") or {}).get("name"), "emp": (r.get("employeeType") or {}).get("name"),
                            "deadline": r.get("postingEndDatetime"), "posted": r.get("postingStaDatetime")})
        page += 1
        if not rows or page * 100 >= int(d.get("totalCount") or 0):
            break
    return out


def kt(c):
    out, page = [], 1
    while page < 20:
        rows = need(get_json("https://recruit.kt.com/api/recruit", params={
            "currentPage": page, "pageSize": 100, "isInProgress": "true", "isContainsContents": "false"}), "data")
        for r in rows:
            if not r.get("isTimeOver"):
                out.append({"id": r["recruitNoticeSn"], "title": r.get("recruitNoticeName") or r.get("title"),
                            "company": r.get("company") or "KT", "url": r.get("recruitNoticeUrl") or "https://recruit.kt.com/careers",
                            "jobs": names(r.get("recruitSectorList"), "recruitSectorName"), "exp": r.get("recruitClassName"),
                            "emp": r.get("recruitTypeName"), "deadline": r.get("receiveEndDatetime")})
        if len(rows) < 100:
            break
        page += 1
    return out


def socar(c):
    page = get("https://www.socarcorp.kr/careers/jobs")
    rows = need(next_data(page)["jobList"]["jsonResult"], "data")
    lab = {k: strip_html(v) for k, v in re.findall(r'<button[^>]*value="((?:JG|CR|ET|WA)\d+)"[^>]*>(.*?)</button>', page, re.S)}
    for tag in re.findall(r"<input[^>]+>", page):
        v, i = re.search(r'value="((?:JG|CR|ET|WA)\d+)"', tag), re.search(r'id="([^"]+)"', tag)
        if v and i:
            m = re.search(rf'<label[^>]*for="{re.escape(i.group(1))}"[^>]*>(.*?)</label>', page, re.S)
            if m:
                lab.setdefault(v.group(1), strip_html(m.group(1)))
    return [{"id": r["recruitment_id"], "title": r.get("title"), "company": r.get("company_name") or "쏘카",
             "url": r.get("notice_url") or c["home"], "jobs": [lab.get(r.get("job_group_code"))],
             "exp": lab.get(r.get("career_code")), "emp": lab.get(r.get("employment_type_code")),
             "location": lab.get(r.get("work_area_code"))} for r in rows]


def imweb(c):
    d = get_json("https://gateway-platform.imwebapis.com/greetinghr/api/jobs",
                 params={"page": 0, "pageSize": 1000, "status": "OPEN"}, headers={"Referer": "https://team.imweb.me/career"})
    return [{"id": r["id"], "title": r.get("title"), "jobs": [r.get("job")], "emp": str(r.get("employment") or ""),
             "exp": str(r.get("career") or ""), "deadline": r.get("dueDate"),
             "url": "https://" + re.sub(r"^https?://", "", r["url"]) if r.get("url") else c["home"]} for r in need(d, "openings")]


def banksalad(c):
    d = get_json("https://www.banksalad.com/proxy/api/greeting/openings", headers={"Referer": c["home"]})
    return [{"id": r["id"], "title": r.get("title"), "url": r.get("url") or c["home"], "jobs": [g.get("department")],
             "exp": str(r.get("careerInfo") or ""), "emp": str(r.get("employmentType") or "")}
            for g in need(d, "jobs") for r in g.get("data") or []]


def bucketplace(c):
    d = get_json("https://www.bucketplace.com/page-data/careers/page-data.json")
    out = []
    for n in need(d["result"]["data"]["position"], "nodes"):
        r = n["frontmatter"]
        if r.get("isPool") or not re.search(r"korea|seoul|한국|서울", r.get("region") or "Korea", re.I):
            continue
        slug = r.get("slug") or ""
        date = re.search(r"/(\d{4}-\d{2}-\d{2})-", slug)
        out.append({"id": (r.get("recruitUrl") or slug).rstrip("/").split("/")[-1], "title": r.get("name"),
                    "url": r.get("recruitUrl") or "https://www.bucketplace.com" + slug, "jobs": [r.get("teamName")],
                    "emp": r.get("hiringType"), "location": r.get("region"), "posted": date and date.group(1)})
    return out


def channeltalk(c):
    return [_lever(r) for r in need(next_data(get("https://channel.io/kr/careers")), "jobs")
            if (r.get("country") or "KR") == "KR"]


def _ms_date(ms):
    return datetime.fromtimestamp(ms / 1000, timezone(timedelta(hours=9))).date().isoformat() if ms else None


# --- 여러 회사가 같이 쓰는 채용 솔루션 ---------------------------------------
def netmarble(c):
    d = get_json("https://career.netmarble.com/api/v1/apply/announces", params={"page": 1, "size": 1000},
                 headers={"Referer": c["home"]})
    return [{"id": r["carAnnoId"], "title": r.get("annoSubject"), "company": r.get("companyNm"),
             "url": f"https://career.netmarble.com/announce/view?anno_id={r['carAnnoId']}",
             "detail": f"https://career.netmarble.com/api/v1/apply/announces/{r['carAnnoId']}/view", "jobs": [r.get("carWorkGroupNm")],
             "exp": {"공통": "경력무관"}.get(r.get("reqTypeNm"), r.get("reqTypeNm")), "emp": r.get("entTypeNm"),
             "deadline": r.get("endDate"), "posted": r.get("staDate")} for r in need(d, "content")]


def smilegate(c):
    d = get_json("https://careers.smilegate.com/api/apply/announce/guest", headers={"Referer": c["home"]}, body={
        **{k: [] for k in ("careerTypeCd", "companyCd", "gameGenreCd", "hireTypeCd", "jobDtlCd", "jobMainCd")},
        "pageIndex": 1, "pageSize": 500, "projectSeq": None, "usreId": None})
    return [{"id": r["announceSeq"], "title": r.get("title"), "company": r.get("companyNm"),
             "url": f"https://careers.smilegate.com/apply/announce/view?seq={r['announceSeq']}",
             "detail": f"https://careers.smilegate.com/api/apply/announce/guest/{r['announceSeq']}",
             "jobs": [r.get("jobDtlNm"), r.get("jobMainNm")], "exp": r.get("careerTypeNm"), "emp": r.get("hireTypeNm"),
             "deadline": r.get("endDate")} for r in need(d, "announce")]


def pearlabyss(c):
    page = get(c["home"])
    out = {}
    for no, body in re.findall(r'<a href="[^"]*_jobOpeningNo=(\d+)"[^>]*class="career_list_item"[^>]*>(.*?)</a>', page, re.S):
        cell = {k: strip_html(v) for k, v in re.findall(r'<div class="list_category cell_(\w+)">(.*?)</div>', body, re.S)}
        title = re.search(r'<p class="title">(.*?)</p>', body, re.S)
        due = re.search(r'<span class="full_day">(.*?)</span>', body, re.S)
        dates = re.findall(r"\d{4}[-.]\d{2}[-.]\d{2}", due.group(1) if due else "")
        out[no] = {"id": no, "title": strip_html(title.group(1)) if title else "", "jobs": [cell.get("category")],
                   "url": f"https://www.pearlabyss.com/ko-KR/Company/Careers/detail?_jobOpeningNo={no}",
                   "exp": cell.get("career"), "emp": cell.get("work_type"), "location": cell.get("office"),
                   "deadline": dates[-1] if dates else None}
    if not out:
        raise ValueError("공고 목록을 찾지 못함 (페이지 구조 변경 가능성)")
    return list(out.values())


def manual(c):
    raise RobotsBlocked(c["reason"])


def lever(c):
    return [_lever(r) for r in get_json(f"https://api.lever.co/v0/postings/{c['board']}", params={"mode": "json"})]


def _lever(r):
    cat = r.get("categories") or {}
    return {"id": r["id"], "title": r.get("text"), "url": r.get("hostedUrl"), "jobs": [cat.get("team")],
            "emp": cat.get("commitment"), "posted": _ms_date(r.get("createdAt")), "location": cat.get("location"),
            "text": strip_html(" ".join([r.get("descriptionPlain") or ""] + [x.get("content") or "" for x in r.get("lists") or []]))}


def greenhouse(c):
    d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{c['board']}/jobs", params={"content": "true"})
    out = []
    for r in need(d, "jobs"):
        loc = (r.get("location") or {}).get("name") or ""
        if not re.search(r"korea|seoul|한국|서울|pangyo|판교", loc, re.I):
            continue
        out.append({"id": r["id"], "title": r.get("title"), "url": r.get("absolute_url"), "location": loc,
                    "jobs": names(r.get("departments")), "company": c.get("company"),
                    "emp": next((str(m["value"]) for m in r.get("metadata") or []
                                 if m.get("name") == "Employment Type" and m.get("value")), ""),
                    "deadline": r.get("application_deadline"), "posted": r.get("first_published"),
                    "text": strip_html(r.get("content"))})
    return out


def greeting(c):
    """그리팅: 채용 홈 HTML에 전체 공고가 JSON으로 들어 있다."""
    base = "https://" + urlsplit(c["home"]).netloc
    queries, rows = [], None
    for url in dict.fromkeys([c["home"], base + "/ko/home", base + "/ko"]):
        try:
            queries = next_data(get(url)).get("dehydratedState", {}).get("queries", [])
        except (OSError, ValueError, KeyError):
            continue
        rows = next((q["state"].get("data") or [] for q in queries if q.get("queryKey") == ["openings"]), None)
        if rows is None:
            rows = next((q["state"]["data"] for q in queries if isinstance(q.get("state", {}).get("data"), list)
                         and q["state"]["data"] and "openingId" in str(q["state"]["data"][0])), None)
        if rows is not None:
            break
        ws = next((p["workspaceId"] for q in queries for p in q.get("queryKey") or []
                   if isinstance(p, dict) and "workspaceId" in p), None)
        if ws:
            d = get_json(f"https://api.greetinghr.com/ats/v1.1/career/workspaces/{ws}/openings",
                         params={"locale": "ko", "page": 0, "pageSize": 200})
            rows = (d.get("data") or {}).get("datas") or []
            break
    if rows is None:
        raise ValueError("공고 목록을 찾지 못함 (페이지 구조 변경 가능성)")
    out = []
    for r in rows:
        if r.get("deploy") is False:
            continue
        pos = (r.get("openingJobPosition") or {}).get("openingJobPositions") or []
        jobs, exp, emp, loc = [], [], [], []
        for p in pos:
            jobs += [(p.get("workspaceJob") or {}).get("job"), (p.get("workspaceOccupation") or {}).get("occupation")]
            career = p.get("jobPositionCareer") or {}
            exp.append(f"{career.get('careerType') or ''} {str(career['careerFrom']) + '년 이상' if career.get('careerFrom') else ''}")
            emp.append((p.get("jobPositionEmployment") or {}).get("employment"))
            loc.append((p.get("workspacePlace") or {}).get("place"))
        out.append({"id": r["openingId"], "title": r.get("title"), "url": f"{base}/ko/o/{r['openingId']}",
                    "jobs": jobs, "exp": " ".join(exp), "emp": " ".join(e for e in emp if e),
                    "location": ", ".join(dict.fromkeys(x for x in loc if x)), "deadline": r.get("dueDate"),
                    "posted": r.get("openDate")})
    return out


def ninehire(c):
    """나인하이어: 사이트맵에 공개된 공고 상세 페이지를 읽는다 (/api는 robots 차단)."""
    base = c["home"].rstrip("/")
    out = []
    for url in re.findall(r"<loc>\s*(.*?)\s*</loc>", get(base + "/sitemap.xml"), re.S):
        if "/job_posting/" not in url:
            continue
        page = get(url)
        r = next_data(page).get("recruitment") or {}
        if r.get("status") != "in_progress":
            continue
        out.append({"id": r["recruitmentId"], "title": r.get("externalTitle"), "url": url,
                    "jobs": [(r.get("jobTask") or {}).get("title"), (r.get("jobGroup") or {}).get("title")],
                    "exp": json.dumps(r.get("career") or "", ensure_ascii=False),
                    "emp": json.dumps(r.get("employmentType") or "", ensure_ascii=False),
                    "deadline": r.get("closedAt"), "posted": r.get("createdAt"), "text": strip_html(page)})
    return out


def workday(c):
    """Workday: 목록에 경력·고용형태가 없어 직무가 맞는 공고만 상세를 읽는다."""
    u = urlsplit(c["home"])
    site = u.path.rstrip("/").split("/")[-1]
    api = f"https://{u.netloc}/wday/cxs/{u.netloc.split('.')[0]}/{site}"
    rows, total = [], None
    while total is None or len(rows) < total:
        d = get_json(api + "/jobs", body={"appliedFacets": {}, "limit": 20, "offset": len(rows), "searchText": ""})
        batch = need(d, "jobPostings")
        total = total if total is not None else int(d.get("total") or 0)
        rows += batch
        if not batch:
            break
    out = []
    for r in rows:
        if not r.get("title") or not r.get("externalPath"):
            continue
        info = {}
        if classify_role(r["title"]):
            info = get_json(api + r["externalPath"]).get("jobPostingInfo") or {}
        out.append({"id": r["externalPath"].rsplit("_", 1)[-1], "title": r["title"], "url": c["home"].rstrip("/") + r["externalPath"],
                    "jobs": [], "emp": info.get("timeType"), "location": r.get("locationsText"), "posted": info.get("startDate"),
                    "deadline": info.get("endDate"), "text": strip_html(info.get("jobDescription"))})
    return out


def recruiter(c):
    host = urlsplit(c["home"]).netloc
    out, page = [], 1
    while page < 20:
        d = get_json("https://api-recruiter.recruiter.co.kr/position/v1/jobflex",
                     headers={"prefix": host, "Referer": f"https://{host}/", "Origin": f"https://{host}"},
                     body={"pageableRq": {"page": page, "size": 100, "sort": ["CREATED_DATE_TIME"]},
                           "filter": {"keyword": "", **{k: [] for k in (
                               "tagSnList", "jobGroupSnList", "careerTypeList", "regionSnList", "submissionStatusList",
                               "openStatusList", "resumeLanguageTypeList")}}})
        rows = need(d, "list")
        for r in rows:
            if r.get("openStatus") == "OPEN" and r.get("submissionStatus") == "IN_SUBMISSION":
                tags = names(r.get("tagList"), "tagName")
                out.append({"id": r["positionSn"], "title": r.get("title"), "url": f"https://{host}/career/jobs/{r['positionSn']}",
                            "jobs": [r.get("classificationCode")] + tags, "exp": str(r.get("careerType") or ""),
                            "emp": " ".join(tags), "deadline": r.get("endDateTime"), "posted": r.get("startDateTime")})
        if not rows or page * 100 >= int((d.get("pagination") or {}).get("totalCount") or 0):
            break
        page += 1
    return out


ADAPTERS = {f.__name__: f for f in (naver, kakao, line, toss, daangn, woowahan, kakaobank, nhn, kt, socar, imweb,
                                    banksalad, bucketplace, channeltalk, workday,
                                    netmarble, smilegate, pearlabyss, manual, lever, greenhouse, greeting, ninehire, recruiter)}
