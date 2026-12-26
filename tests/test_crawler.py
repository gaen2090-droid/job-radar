import unittest
from unittest.mock import patch

from crawler import sources
from crawler.__main__ import norm_date
from crawler.filters import evaluate
from crawler.http import parse_robots, robots_allows


def st(title, exp="", emp="", text="", jobs=()):
    r = evaluate({"title": title, "exp": exp, "emp": emp, "text": text, "jobs": list(jobs)})
    return r and r["status"]


class Filters(unittest.TestCase):
    def test_cases(self):
        for want, *a in [
            ("match", "서비스 기획자 채용", "신입"),
            ("match", "콘텐츠 마케터", "경력무관"),
            ("match", "퍼포먼스 마케터", "신입/경력"),
            ("match", "커머스 서비스 기획 (3년 이상)", "경력", "계약직"),      # 계약직은 경력 요건과 무관하게 포함
            ("match", "마케팅 인턴 (채용연계형)"),
            ("match", "PM Intern", "", "", "3개월 근무 후 정규직 전환 기회"),
            (None, "마케팅 체험형 인턴", "신입"),
            (None, "AI 서비스 기획 인턴 (체험형)"),
            (None, "서비스 기획 인턴", "", "", "본 인턴십은 정규직으로 전환되지 않습니다"),
            ("check", "서비스 기획 인턴"),
            (None, "Product Manager", "경력"),
            (None, "브랜드 마케터", "", "", "마케팅 경력 5년 이상이신 분"),
            ("check", "브랜드 마케터", "", "", "10년 이상 사랑받은 서비스"),
            ("match", "AI 서비스 기획자", "경력 3년 이상"),
            ("match", "생성형 AI 콘텐츠 에디터", "경력"),
            ("match", "AI 데이터 라벨링 운영 담당", "경력"),
            (None, "AI Engineer", "신입"),
            (None, "백엔드 개발자", "신입"),
            (None, "프로덕트 디자이너", "신입"),
            (None, "재무 기획", "신입"),
            (None, "AI 영업 담당", "신입"),
            (None, "Email 담당 총무", "신입"),
            ("match", "데이터 인사이트 콘텐츠 기획", "신입"),
            ("match", "사업개발 매니저", "NEWCOMER"),
            (None, "사업개발 매니저", "EXPERIENCED 3년 이상"),
            ("match", "2027 신입사원 모집", "신입", "", "", ["Planning"]),
            (None, "마케터", "", "정규직", "총 경력 3-7년의 마케팅 실무 경험"),
            (None, "프로덕트 매니저", "", "", "2~5년의 관련 경력"),
            ("check", "커머스마케팅", "", "어시스턴트"),
            ("match", "AI 콘텐츠 디자이너", "경력"),
            ("match", "AI 사업개발 및 세일즈", "경력"),
            (None, "Global B2B Account Manager", "", "계약직", "", ["Business Development"]),
            (None, "광고 영업 담당자", "무관", "계약직", "", ["마케팅"]),
            ("match", "Sales Marketing Internship (정규직 전환형)", "무관"),
            (None, "Childcare Teacher(커뮤니티 어린이집 교사)", "", "계약직"),
            (None, "In-house Lawyer", "", "", "", ["Marketing"]),
            (None, "인재풀 등록 - Marketing", "무관"),
            (None, "Sr. Strategy Manager", "NOT_MATTER"),
            ("check", "[어시스턴트] 틴즈 & 시니어 유저 그로스 지원", "신입"),
            (None, "AI 서비스 개발", "경력"),
            (None, "AI 웹서비스 개발 담당", "신입"),
            (None, "Game AI R&D 담당", "신입"),
            (None, "AI 연구 및 서비스 개발(HCI) 채용", "신입"),
            (None, "AI 플랫폼 운영 리더", "경력"),
            (None, "AI-BPO Unit Leader", "", "계약직"),
            (None, "Head of AI Product Manager", "경력"),
            (None, "AI 서비스 기획 팀장", "경력"),
            (None, "AI Product Manager", "경력 10년 이상"),
            (None, "AI Product Manager", "경력 5년 이상"),
            ("match", "AI Product Manager", "경력 4년 이상"),
            ("match", "성장 마케터 (Lead Generation)", "신입"),
            ("match", "현장 마케팅 시장 조사", "신입"),
            ("check", "International Marketing Manager"),                     # intern 오탐 방지
        ]:
            with self.subTest(a):
                self.assertEqual(st(*a), want)


    def test_game_and_open_hiring(self):
        def g(title, exp="", emp="", jobs=()):
            r = evaluate({"title": title, "exp": exp, "emp": emp, "jobs": list(jobs)}, game=True)
            return r and (r["role"], r["status"])
        self.assertEqual(g("PC 전투 기획자", "신입"), ("game", "match"))
        self.assertEqual(g("모바일 게임 사업 기획", "신입"), ("biz", "match"))
        self.assertEqual(g("신작 서비스 기획", "신입"), ("pm", "match"))
        self.assertIsNone(g("콘텐츠 프로그래머", "신입"))
        self.assertIsNone(g("전투 기획자", "경력"))
        self.assertEqual(g("2027년 채용전환형 인턴십 #2", "신입", "인턴", ["인턴십"]), ("open", "check"))
        self.assertIsNone(g("QA 신입사원 모집", "신입"))
        self.assertIsNone(g("Global Internship, Summer 2027", "신입", "인턴", ["공통", "Tech"]))

    def test_years_from_text(self):
        self.assertIsNone(st("AI 서비스 기획", "경력", "", "유관 업무 경력 5년 이상 7년 미만"))
        self.assertEqual(st("AI 서비스 기획", "경력", "", "관련 경력 2년 이상"), "match")


class Robots(unittest.TestCase):
    def test_rules(self):
        r = parse_robots("User-agent: Googlebot\nDisallow: /\n\nUser-agent: *\nAllow: /\nDisallow: /w1/\nDisallow: /o/*/apply\nDisallow: /career/jobs?*")
        self.assertFalse(robots_allows(r, "/w1/recruits?page=0"))
        self.assertFalse(robots_allows(r, "/o/12/apply"))
        self.assertFalse(robots_allows(r, "/career/jobs?x=1"))
        self.assertTrue(robots_allows(r, "/career/jobs"))
        self.assertTrue(robots_allows([], "/x"))

    def test_quoted_robots(self):
        r = parse_robots(r'"User-agent: *\nAllow: /\nDisallow: sign-in/**\nDisallow: /w1/**\n"')
        self.assertFalse(robots_allows(r, "/w1/recruits?page=0"))
        self.assertTrue(robots_allows(r, "/recruitment/1/detail"))
        self.assertFalse(robots_allows(parse_robots("\ufeffUser-agent: *\nDisallow: /a"), "/a"))


class Adapters(unittest.TestCase):
    def test_greeting(self):
        page = ('<script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"dehydratedState":{"queries":['
                '{"queryKey":["openings"],"state":{"data":[{"openingId":7,"title":"서비스 기획자","deploy":true,"dueDate":null,'
                '"openingJobPosition":{"openingJobPositions":[{"workspaceJob":{"job":"기획"},'
                '"jobPositionCareer":{"careerType":"NOT_MATTER"}}]}}]}}]}}}}</script>')
        with patch.object(sources, "get", return_value=page):
            row = sources.greeting({"home": "https://a.example/ko/home"})[0]
        self.assertEqual(row["url"], "https://a.example/ko/o/7")
        self.assertEqual(evaluate(row)["status"], "match")

    def test_workday(self):
        def fake(url, **kw):
            if url.endswith("/jobs"):
                n = kw["body"]["offset"]
                return {"total": 0 if n else 21, "jobPostings": [
                    {"title": "서비스 기획자", "externalPath": f"/job/Seoul/x_R{i}"} for i in range(n, min(n + 20, 21))]}
            return {"jobPostingInfo": {"startDate": "2026-12-01", "jobDescription": "<p>신입 지원 가능</p>"}}
        with patch.object(sources, "get_json", side_effect=fake):
            rows = sources.workday({"home": "https://a.wd1.myworkdayjobs.com/ko-KR/Ext"})
        self.assertEqual((len(rows), rows[0]["id"], rows[0]["posted"]), (21, "R0", "2026-12-01"))
        self.assertEqual(evaluate(rows[0])["status"], "match")

    def test_changed_format_is_error_not_zero(self):
        with patch.object(sources, "get_json", return_value={"oops": 1}), self.assertRaises(ValueError):
            sources.naver({})

    def test_dates(self):
        self.assertEqual(norm_date("2026.12.31 23:59"), "2026-12-31")
        self.assertEqual(norm_date("20261231"), "2026-12-31")
        self.assertEqual(norm_date("2026-12-31T15:00:00Z"), "2027-01-01")
        self.assertIsNone(norm_date("2999-12-31"))


if __name__ == "__main__":
    unittest.main()
