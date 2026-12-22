"""HTTP 요청: robots.txt 준수, 사이트당 간격 유지, 재시도."""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "JobRadar/1.0 (personal job board; low frequency)"
DELAY = 1.0
_locks, _last, _robots, _guard = {}, {}, {}, threading.Lock()


class RobotsBlocked(Exception):
    pass


def _open(url, data=None, headers=None, timeout=25):
    h = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9", **(headers or {})}
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def parse_robots(txt):
    """우리에게 적용되는 규칙 [(allow?, pattern)]. (RFC 9309, * 와 $ 지원)"""
    txt = txt.lstrip("\ufeff").strip()
    if txt.startswith('"'):  # 배민처럼 전체가 JSON 문자열로 감싸진 경우도 규칙으로 인정한다
        txt = txt.strip('"').replace("\\r", "").replace("\\n", "\n")
    groups, agents, fresh = {}, [], True
    for line in txt.splitlines():
        k, sep, v = line.split("#", 1)[0].partition(":")
        k, v = k.strip().lower(), v.strip()
        if not sep:
            continue
        if k == "user-agent":
            if not fresh:
                agents, fresh = [], True
            agents.append(v.lower())
            groups.setdefault(v.lower(), [])
        elif k in ("allow", "disallow"):
            fresh = False
            for a in agents:
                if v:
                    groups[a].append((k == "allow", v))
    return groups.get("jobradar", groups.get("*", []))


def robots_allows(rules, path):
    best = (-1, True)
    for allow, pat in rules:
        r = re.escape(pat).replace(r"\*", ".*")
        r = r[:-2] + "$" if r.endswith(r"\$") else r
        if re.match(r, path):
            best = max(best, (len(pat), allow))
    return best[1]


def _check_robots(url):
    p = urllib.parse.urlsplit(url)
    host = f"{p.scheme}://{p.netloc}"
    if host not in _robots:
        try:
            _robots[host] = parse_robots(_open(host + "/robots.txt"))
        except urllib.error.HTTPError as e:
            if e.code >= 500:
                raise
            _robots[host] = []  # 4xx = robots.txt 없음 → 제한 없음
    if not robots_allows(_robots[host], (p.path or "/") + (f"?{p.query}" if p.query else "")):
        raise RobotsBlocked(f"robots.txt가 막은 경로: {p.netloc}{p.path}")


def get(url, params=None, body=None, headers=None):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    host = urllib.parse.urlsplit(url).netloc
    with _guard:
        lock = _locks.setdefault(host, threading.Lock())
    data = json.dumps(body).encode() if body is not None else None
    headers = dict(headers or {})
    if data:
        headers["Content-Type"] = "application/json"
    with lock:
        _check_robots(url)
        for attempt in range(3):
            time.sleep(max(0, _last.get(host, 0) + DELAY * (attempt * 2 + 1) - time.time()))
            try:
                return _open(url, data, headers)
            except urllib.error.HTTPError as e:
                if attempt == 2 or (e.code < 500 and e.code != 429):
                    raise
            except OSError:
                if attempt == 2:
                    raise
            finally:
                _last[host] = time.time()


def get_json(url, **kw):
    kw["headers"] = {"Accept": "application/json", **(kw.get("headers") or {})}
    return json.loads(get(url, **kw))
