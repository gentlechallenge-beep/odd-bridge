# 2분 시연 순서

**한국어** · [English](#english)

데모 주소를 열면 시드 데이터가 이미 들어 있어 바로 시작할 수 있습니다. 상단 메뉴의 시간 표시가 아래 구간과 같습니다. 각 구간의 클릭은 최대 3번입니다.

| 시간 | 화면 | 할 일 | 보여 줄 숫자 |
|---|---|---|---|
| 0:00 결과 | 첫 화면 | 그대로 보여 줍니다. 오른쪽 패널에 압타바이오 293780(매수 신호)이 이미 선택돼 있습니다. | 2025년 이후 상장사 연결 8건 중 국내 미보도 2건 → 매수 신호 |
| 0:15 문제 | 메뉴 `문제` | 막대 비교와 '국적 필터가 놓친 기술이전 건' 표를 보여 줍니다. | 한국 연관 143 vs 국적 필터 139, 종목코드 61 vs 0, 국내 보도 중앙값 1.5일 |
| 0:40 작동 | 메뉴 `작동` | `국내 미보도: 압타바이오` → `기술이전: tovecimig` → `빈 입력(오류)` 순서로 누릅니다. | 매수 신호 → 이미 보도됨 → 오류 코드 INVALID_INPUT |
| 1:20 차별점 | 메뉴 `차별점` | 막대 비교와 S19 실패 행을 보여 줍니다. | 19/20 성공, 종목코드 13/14 vs 10/14, 신호 19/20 |
| 1:45 다음 | 메뉴 `다음` | 한계 2가지, 매수 신호가 붙은 텔레그램 알림 형식, 다음 단계를 보여 줍니다. | 매일 07:35 수집 → 연결·신호 판정 → 알림, 다음은 신호 성과표 |

**설명의 중심:** ① 국적 필터가 놓치는 연결을 찾고, ② 국내 기사·공시가 없으면 매수 신호로 연결합니다. 이미 보도된 건은 시장이 아는 건이라 신호에서 뺀다는 점도 함께 말합니다.

## 오류 화면 보여 주기

- **입력 오류:** `작동` 구간의 `빈 입력(오류)` 버튼을 누릅니다.
- **데이터 로드 실패:** 주소 뒤에 `?fail=1`을 붙여 엽니다. `다시 시도`를 누르면 정상 화면으로 돌아옵니다.
- **검색 결과 없음:** 첫 화면 검색창에 `zzz`를 입력합니다.

## 녹화 전 확인

1. `python tests/eval_20.py`를 실행해 `성공 19 / 실패 1`이 나오는지 확인합니다.
2. 브라우저 창 너비는 1280px, 확대는 100%로 둡니다.
3. 영어로 녹화하려면 `EN` 버튼을 누르거나 주소 뒤에 `?lang=en`을 붙입니다.

---

## English

The demo opens with seed data already loaded. The time labels in the top menu match the segments below. Each segment needs at most three clicks.

| Time | Screen | Do | Numbers to show |
|---|---|---|---|
| 0:00 Result | First screen | Show it as is. The right panel already shows AptaBio 293780 (buy signal). | 2 of 8 listed-company designations since 2025 unreported in Korea → buy signals |
| 0:15 Problem | Menu `Problem` | Show the bars and the "licensed-out designations a country filter misses" table. | Korea-linked 143 vs country filter 139, tickers 61 vs 0, median Korean news lag 1.5 days |
| 0:40 How | Menu `How` | Click `Unreported: AptaBio` → `Licensed out: tovecimig` → `Empty input (error)`. | Buy signal → already reported → error code INVALID_INPUT |
| 1:20 Edge | Menu `Edge` | Show the bars and the failing S19 row. | 19/20 passed, tickers 13/14 vs 10/14, signals 19/20 |
| 1:45 Next | Menu `Next` | Show the two limits, the Telegram alert with the buy-signal line and next steps. | Daily 07:35 collection → link and signal → alert; next: signal scorecard |

**Core message:** ① find the links a country filter misses, and ② turn a designation with no Korean news or disclosure into a buy signal. Also say that designations already reported in Korea are dropped, because the market already knows about them.

### Error screens

- **Invalid input:** click `Empty input (error)` in the `How` segment.
- **Data load failure:** open the URL with `?fail=1`. `Retry` returns to the normal screen.
- **No search results:** type `zzz` in the search box on the first screen.

### Before recording

1. Run `python tests/eval_20.py --lang en` and check that it reports `Passed 19 / failed 1`.
2. Set the browser window to 1280px wide at 100% zoom.
3. Open with `?lang=en` or click `EN`.
