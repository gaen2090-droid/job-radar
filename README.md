# 기획·마케팅 채용 모음

IT 기업 공식 채용 페이지에서 내 조건에 맞는 공고만 모아 보여주는 개인용 웹사이트.

## 내 컴퓨터에서 실행 (Python 3.11 이상, 추가 설치 없음)

```
python -m crawler                          # 공고 수집
python -m http.server 8000 -d site         # http://localhost:8000 에서 보기
python -m crawler --only naver,kakao       # 일부 회사만 수집
```

## 자동 업데이트 웹사이트로 올리기

1. GitHub 저장소에 올린다. (무료 계정은 공개 저장소여야 Pages를 쓸 수 있다)
2. Settings → Pages → Source를 **GitHub Actions**로 바꾼다.
3. Actions → "채용공고 업데이트" → Run workflow. 이후 매일 10시, 13시, 15시, 18시에 맞춰 자동 실행된다.

## 선별 규칙 (`crawler/filters.py`)

| 구분 | 처리 |
|---|---|
| 서비스 기획·PM, 콘텐츠, 마케팅, 사업·전략, AI 운영 | 포함 |
| 게임 회사의 게임·시스템·시나리오 기획 | 포함 ("게임 기획"으로 분류) |
| 직무를 나누지 않은 신입 공채·통합 인턴십 | "확인 필요" 탭 |
| 개발, 디자인, 연구, 데이터 분석, 영업, 인사, 재무 등 | 제외 |
| 신입, 경력 무관, 계약직, 채용연계형 인턴 | 포함 |
| 체험형 인턴, 아르바이트 | 제외 |
| 경력직 | AI 관련 직무만 포함 |
| 팀장·리더·시니어·임원급, 경력 5년 이상 요구 | 항상 제외 (`MAX_YEARS`로 조정) |
| 경력 요건이나 인턴 전환 여부가 안 적힌 공고 | "확인 필요" 탭 |

등록일은 회사가 제공한 게시일(또는 접수 시작일)이다. 제공하지 않는 회사는 처음 수집한 날을 "발견"으로 표시한다.

## 회사 추가 (`companies.json`)

주소가 `○○.career.greetinghr.com`이면 한 줄만 추가하면 된다.

```json
{"id": "example", "name": "회사명", "type": "greeting", "home": "https://example.career.greetinghr.com/ko/home"}
```

`greenhouse`(board 필요), `ninehire`, `recruiter`, `workday` 방식도 지원한다.
AI가 주력인 회사는 `"ai_company": true`를 넣으면 비개발 직무를 경력까지 모두 포함한다.

## 수집 원칙

- robots.txt가 막은 경로는 수집하지 않고 "자동 수집 불허"로 표시한다.
- 사이트마다 요청 간격을 1초 이상 둔다. 공고 본문은 저장하지 않는다.
- 수집에 실패한 회사는 이전 공고를 7일까지 유지하고, 화면 아래 회사 목록에 실패로 표시한다.
