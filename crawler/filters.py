"""공고 하나를 보고 '보여줄지'를 정하는 규칙. 조건을 바꾸고 싶으면 이 파일만 고치면 된다.

결과: match(조건 일치) / check(공고에 정보가 없어 직접 확인 필요) / None(제외)
"""
import re


def rx(p):
    return re.compile(p, re.I)


# 영문 약어는 앞뒤가 영문이 아닐 때만 인정한다 (email 안의 ai, PMO 안의 PM 방지)
def word(p):
    return rf"(?<![a-z])(?:{p})(?![a-z])"


AI = rx(word("ai|llm|gpt|genai|ax") + r"|인공지능|생성형|챗봇|chatbot|초거대|프롬프트|prompt|클로바|clova")

# --- 직무 ---------------------------------------------------------------
HARD_NO = rx(  # 개발·디자인·연구 등: 제목에 있으면 제외
    r"프로그래머|programmer|프로그래밍\s*담당|모델러|애니메이터|animator|아티스트|artist|원화|사운드|그래픽|개발자|엔지니어|engineer|developer|scientist|사이언티스트|researcher|연구원|리서처|architect|아키텍트"
    r"|(?:프론트엔드|백엔드|서버|앱|웹|소프트웨어|플랫폼|시스템|sw|ios|android|안드로이드|모델|게임|클라이언트)\s*개발"
    r"|front-?end|back-?end|devops|디자이너|designer|데이터\s*분석|data\s*analy|애널리스트"
    r"|" + word("sre|qa|dba|ml|r&d"))
PM = rx(
    r"서비스\s*기획|프로덕트\s*(?:매니저|오너|기획)|product\s*(?:manager|owner|management|planner)"
    r"|(?:project|program)\s*manager|(?:프로젝트|프로그램)\s*매니저|(?:플랫폼|앱|웹|ux|ui/ux|uiux|화면)\s*기획"
    r"|" + word("pm|po|tpm"))
MARKETING = rx(r"마케팅|마케터|marketing|marketer|그로스|growth|퍼포먼스|브랜딩|브랜드\s*(?:매니저|기획|전략|담당)"
               r"|brand\s*manager|홍보|광고|인플루언서|라이브\s*(?:커머스|운영)|커뮤니케이션|communications|카피라이터|프로모션|소셜\s*미디어|" + word("crm|pr|sns|seo|aso"))
CONTENT = rx(r"콘텐츠|컨텐츠|content|에디터|editor|ux\s*라이[터팅]|ux\s*writ|영상\s*(?:기획|제작)|크리에이터|웹툰|커뮤니티|큐레이[터션]")
# 회사가 붙인 직군이 마케팅·사업이어도 제목이 이렇면 제외 (마케팅·사업개발·PM이 함께 적힌 경우는 예외)
OTHER_JOB = rx(r"영업|세일즈|sales|교사|teacher|변호사|lawyer|counsel|컴플라이언스|compliance|준법|audit|프런트|식음료|재고"
               r"|서비스\s*개발(?!.*기획)|연구\s*(?:및|개발\s*담당)|" + word("hrd|amd"))
POOL = rx(r"인재\s*(?:풀|pool)|talent\s*pool")
SENIOR = rx(r"시니어(?!\s*(?:유저|사용자|고객|[/·&]))|[팀파트실본부센터]장(?=$|[\s,()\[\]/_-])|책임자|임원|리더|리드(?!\s*(?:제너|젠|미))|디렉터"
            r"|" + word(r"senior|sr|head|director|leader|lead(?!\s*gen)|chief|principal|vp|c[emotfp]o"))
MAX_YEARS = 5  # 이 연차 이상을 요구하면 AI 직무나 계약직이어도 제외 (주니어 기준)
BIZ_STRONG = rx(r"사업\s*(?:기획|개발)|전략\s*기획|business\s*development")
BIZ = rx(r"사업\s*(?:기획|개발|전략|운영|담당)|전략\s*기획|비즈니스|business|(?:서비스|상품|제휴|플랫폼|게임)\s*(?:전략|운영|제휴)"
         r"|제휴|strategy|신사업|" + word("pmo|bd"))
PLANNING = rx(r"기획|planner|planning")
BACK_OFFICE = rx(r"재무|회계|세무|인사(?!이트)|총무|법무|구매|영업|sales|세일즈|상담|물류|시공|보안|감사|공시|노무|account\s*(?:manager|executive)"
                 r"|채용\s*(?:담당|매니저|기획|운영)|recruit(?:er|ing)|talent|" + word("hr|ir|cs|md"))
AI_ETC = rx(r"운영|서비스|데이터\s*(?:구축|라벨링|검수|수집|가공)|annotat|label|전략|사업|컨설|튜터|트레이너|매니저|manager"
            r"|프롬프트|prompt|기획|스페셜리스트|specialist|담당")


def _role(text):
    pm = PM.search(text)
    if HARD_NO.search(text) and not pm:
        return "no"
    if pm:
        return "pm"
    if MARKETING.search(text):
        return "marketing"
    if CONTENT.search(text):
        return "content"
    if BIZ_STRONG.search(text):
        return "biz"
    if BACK_OFFICE.search(text):
        return "no"
    if BIZ.search(text):
        return "biz"
    if PLANNING.search(text):
        return "pm"
    return None


def classify_role(title, jobs=()):
    """제목 우선, 제목만으로 모르면 회사가 붙인 직군·직무 값으로 판단."""
    if POOL.search(title):
        return None
    if OTHER_JOB.search(title) and not (re.search(r"마케팅|마케터|marketing|marketer", title, re.I)
                                        or BIZ_STRONG.search(title) or PM.search(title)):
        return None
    if re.search(r"프롬프트|prompt", title, re.I):
        return "ai"
    if AI.search(title) and CONTENT.search(title) and re.search(r"디자이너|designer", title, re.I):
        return "content"  # AI 콘텐츠 제작 직무는 직함이 디자이너여도 비개발 직무로 본다
    role = _role(title)
    if role == "no":
        return None
    if role:
        return role
    for j in jobs:
        r = _role(j or "")
        if r and r != "no":
            return r
    if AI.search(title) and AI_ETC.search(title):
        return "ai"
    return None


# 게임 회사(companies.json의 "game": true)의 기획 직군은 IT 서비스 기획과 따로 분류한다
GAME_DESIGN = rx(r"기획|(?:game|level|content|system|combat|narrative)\s*designer|시나리오\s*(?:작가|라이터)|planner")
GAME_NOT = rx(r"(?:사업|서비스|마케팅|전략|상품|플랫폼|웹|앱|프로모션|이벤트|운영|행사|제휴|브랜드|커뮤니티|방송|영상|교육|프로그램)\s*[/·&]?\s*기획")

# 직무를 나누지 않고 뽑는 신입 공채·통합 인턴십
OPEN_HIRING = rx(r"공채|공개\s*채용|통합\s*채용|신입\s*사원|채용\s*(?:전환|연계)\s*형\s*인턴(?:십|쉽)?|인턴(?:십|쉽)\s*(?:#|\d|프로그램|모집|채용|\(|$)|internship\s*(?:program|,|$)")
TECHY = rx(r"엔지니어링|engineering|개발|디자인|design|연구|" + word("tech|qa|it"))


def is_open_hiring(title, jobs=()):
    text = " ".join([title, *(j or "" for j in jobs)])
    return bool(OPEN_HIRING.search(title)) and not any(r.search(text) for r in (HARD_NO, OTHER_JOB, BACK_OFFICE, POOL, TECHY))


# --- 경력 ---------------------------------------------------------------
YEARS = rx(r"(\d{1,2})\s*년?\s*[~\-–]\s*\d{1,2}\s*년|(\d{1,2})\s*년\s*(?:이상|차\s*이상|[~\-–]|↑)|(\d{1,2})\s*\+?\s*years")


def classify_exp(structured="", title="", text=""):
    """('new'|'any'|'career'|None, 최소연차|None)"""
    if SENIOR.search(title or "") and "신입" not in title:  # 직급이 제목에 있으면 '무관' 표기보다 우선
        return "career", _years(title) or _years(structured or "")
    for src in (structured or "", title or ""):
        years = _years(src)
        if re.search(r"무관|not_?\s*matter|irrelevant|any\s*experience", src, re.I):
            return "any", None
        if re.search(r"신입|new_?\s*comer|entry[- ]level|new\s*grad|졸업\s*예정", src, re.I):
            return "new", None
        if years or re.search(r"경력|experienced|시니어|senior|" + word("lead|head") + r"|팀장|리드(?!미)", src, re.I):
            if years is None:
                years = _text_years(text or "")
            return ("career", years) if years != 0 else ("new", None)
    text = text or ""
    if re.search(r"경력\s*(?:은\s*)?무관|신입\s*(?:지원\s*)?(?:도\s*)?(?:지원\s*)?가능|신입\s*[/·,및]\s*경력|신입\s*또는\s*경력|(?:신입|대졸)\s*(?:채용|공채|모집)|졸업\s*예정", text):
        return "any", None
    n = _text_years(text)
    return (None, None) if n is None else ("career", n) if n else ("new", None)


def _text_years(text):
    for m in YEARS.finditer(text):
        if re.search(r"경력|경험|실무|experience", text[max(0, m.start() - 30):m.end() + 40], re.I):
            return int(next(g for g in m.groups() if g))
    return None


def _years(s):
    m = YEARS.search(s)
    return int(next(g for g in m.groups() if g)) if m else None


# --- 고용형태 -------------------------------------------------------------
INTERN = rx(r"인턴|" + word("intern|interns|internship") + r"|intern_worker")
TRIAL = rx(r"체험형|전환\s*(?:되지|불가|없음|없는|없이|이\s*없|은\s*없)|직무\s*체험")
CONVERT = rx(r"(?:채용|정규직)\s*(?:연계|전환)|전환형|연계형|전환\s*(?:가능|기회|검토|심사|평가|면접)")
CONTRACT = rx(r"계약|기간제|비정규|fixed[- ]?term|temporary|contract(?!or)")
PART = rx(r"아르바이트|파트\s*타임|part[-_ ]?time")


def classify_emp(structured="", title="", text=""):
    head = f"{structured or ''} {title or ''}"
    text = text or ""
    if INTERN.search(head):
        for src in (head, text):  # 제목·필드에 답이 있으면 본문보다 우선
            trial, conv = TRIAL.search(src), CONVERT.search(src)
            if trial and not conv:
                return "intern_trial"
            if conv and not trial:
                return "intern_convert"
            if trial and conv:
                return "intern"
        return "intern"
    if CONTRACT.search(head) or re.search(r"(?:고용|근무|채용)\s*형태\s*[:：\-]?\s*.{0,10}계약직", text):
        return "contract"
    if "어시스턴트" in (structured or "") or re.search(r"\[(?:어시스턴트|assistant)\]", title or "", re.I):
        return "assistant"
    if PART.search(head):
        return "part"
    return "regular"


# --- 종합 판정 -------------------------------------------------------------
def too_senior(title, years):
    return bool(SENIOR.search(title)) or (years or 0) >= MAX_YEARS


def evaluate(raw, ai_company=False, game=False):
    title, jobs, text = raw["title"], raw.get("jobs") or [], raw.get("text") or ""
    role = classify_role(title, jobs)
    if game and role in (None, "pm", "content") and not HARD_NO.search(title) and not POOL.search(title) \
            and not PM.search(title) and not GAME_NOT.search(title) and not BACK_OFFICE.search(title) \
            and GAME_DESIGN.search(title):
        role = "game"
    if not role and is_open_hiring(title, jobs):
        role = "open"
    if not role:
        return None
    ai = ai_company or bool(AI.search(title) or any(AI.search(j or "") for j in jobs))
    exp, years = classify_exp(raw.get("exp"), title, text)
    emp = classify_emp(raw.get("emp"), title, text)
    out = {"role": role, "ai": ai, "exp": exp, "years": years, "emp": emp}

    if too_senior(title, years):
        return None
    if emp in ("intern_trial", "part"):
        return None
    if emp == "intern":
        return {**out, "status": "check", "why": "인턴 전환 여부가 공고에 표시되지 않음"}
    if role == "open":
        if exp == "career":
            return None
        return {**out, "status": "check", "why": "직무를 나누지 않은 통합 채용이라 모집 직무 확인 필요"}
    if emp == "assistant":
        return {**out, "status": "check", "why": "단기 근무하는 어시스턴트 직군이라 근무 기간과 시간 확인 필요"}
    if emp in ("intern_convert", "contract") or exp in ("new", "any") or ai:
        return {**out, "status": "match", "why": ""}
    if exp == "career":
        return None
    return {**out, "status": "check", "why": "경력 요건이 공고에 표시되지 않음"}
