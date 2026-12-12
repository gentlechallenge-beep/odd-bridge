# ODD Bridge

**한국어** · [English](#english)

국적 필터로는 못 잡는 기술이전·자회사 건까지 FDA 희귀의약품(ODD) 지정을 한국 상장사 종목코드로 연결하고, 국내 기사·공시가 없으면 매수 신호로 냅니다.

- 라이브 데모: https://gentlechallenge-beep.github.io/odd-bridge/ (설치·로그인 없음, 영어는 상단 `EN` 버튼 또는 `?lang=en`, 시연용 오류 화면은 `?fail=1`)
- 평가셋 20건: 19건 성공, 상장사 종목코드 13/14 (국적 필터 10/14), 매수 신호 판정 19/20, 찾은 매수 신호 2건(젬백스, 압타바이오)

## 실행

```bash
git clone https://github.com/gentlechallenge-beep/odd-bridge && cd odd-bridge
python tests/eval_20.py          # 20건 평가 (영어: --lang en) → tests/eval_report.json
python -m http.server 8000       # 웹 데모: http://localhost:8000
```

Python 3.9+ 표준 라이브러리만 씁니다. Node가 있으면 웹 엔진과 파이썬 엔진의 결과가 같은지도 확인합니다. 규칙 단위 테스트: `python -m unittest tests/test_rules.py`.

### DART 공시 반영 (선택, 내 PC에서)

```bash
set DART_API_KEY=발급받은_키            # macOS/Linux: export DART_API_KEY=발급받은_키 (또는 저장소 루트 .env 파일)
python scripts/build_disclosures.py   # → data/disclosure.json (공시 목록만 저장, 키는 저장하지 않음)
```

키는 환경변수나 git에서 제외된 `.env` 파일에서만 읽고, 웹 데모는 DART를 직접 부르지 않습니다. 만들어진 `data/disclosure.json`을 커밋하면 데모와 평가에 반영됩니다. 공시가 확인된 건은 '이미 보도됨'으로 바뀌므로, 평가셋 정답(`tests/eval_samples.json`의 `expected.signal`)도 확인해 맞춰 주세요.

## 구조

```mermaid
flowchart LR
  FDA[FDA OOPD 공개 검색 결과] -->|scripts/build_feed.py| FEED[data/feed.json<br/>지정 455건]
  NEWS[국내 뉴스 검색 원장<br/>지정일 −3일~+45일] -->|scripts/build_coverage.py| COV[data/coverage.json<br/>상장사 연결 61건]
  DART[DART OpenAPI<br/>PC에서 실행] -->|scripts/build_disclosures.py| DISC[data/disclosure.json]
  DISC --> E2
  RULES[data/rules.json<br/>상장사 사명표 · 비상장표 · 기술이전 물질표 · 모회사표]
  RULES --> E1[① 연결 match]
  FEED --> E1
  E1 --> E2[② 신호 signal]
  COV --> E2
  E2 --> WEB[index.html 웹 데모<br/>web/engine.js]
  E2 --> EVAL[tests/eval_20.py<br/>engine/odd_bridge.py]
  SAMPLES[tests/eval_samples.json 정답 20건] --> EVAL
```

**① 연결:** 사명 정규화(법인격·구두점만 제거) → 상장사 사명표 → 비상장 한국 기업표 → 기술이전 물질표(물질명으로 매칭) → 국적 순서로 판정합니다. 결과는 직접 지정, 기술이전, 비상장, 미해결, 연결 없음 중 하나입니다.

**② 신호:** 상장 종목이 있고 국내 기사와 DART 공시가 모두 없으면 매수 신호를 냅니다. 이미 보도된 건은 '이미 보도됨'으로 빠집니다. 뉴스 색인이 얇은 2024년 이전 건은 '판정 보류'로 둡니다. 국내 기사가 확인된 14건은 지정 후 중앙값 1.5일 만에 보도됐고, FDA DB 게시는 그보다 늦기 때문에 신호는 국내에서 조용히 지나간 건에만 냅니다.

**운영:** 같은 규칙으로 매일 07:35 FDA DB 전체(약 8,300행)를 받아 전날과 비교하고, 한국 상장사와 연결되는 새 지정이 나오면 그 자리에서 국내 기사와 DART 공시를 확인해 매수 신호 여부를 붙여 텔레그램으로 알립니다. 운영 파이프라인은 별도 비공개 저장소에 있고, 이 저장소에는 판정 엔진과 데모만 담았습니다.

같은 규칙 파일을 파이썬 엔진과 웹 엔진이 함께 씁니다. 서버·외부 API·난수가 없어 같은 입력은 항상 같은 결과를 냅니다.

## 현재 한계

1. 매수 신호의 주가 성과는 아직 검증하지 않았습니다. 신호 사례가 2건뿐입니다. DART 공시는 제목 키워드로만 확인해서 본문에만 지정 내용이 있는 공시는 놓칠 수 있고, 현재 데모 데이터에는 DART 결과가 아직 반영되지 않았습니다.
2. 규칙표에 없는 해외 자회사 명의 지정은 놓칩니다. 평가셋 S19(신라젠 미국 자회사 명의의 Pexa-Vec)가 실패 사례입니다. 상장사 사명표 33곳과 기술이전 물질 3건은 사람이 검증해 넣었습니다.

데이터: 미국 FDA Orphan Drug Designations and Approvals 공개 검색 결과(2026-12-08 스냅샷), 국내 보도는 구글뉴스 검색(2026-12-10 기준). 투자 판단과 책임은 이용자에게 있습니다.

---

## English

ODD Bridge links FDA orphan drug designations (ODD) to Korean listed-company tickers, including licensed-out and subsidiary cases a country filter misses, and raises a buy signal when there is no Korean news or disclosure yet.

- Live demo: https://gentlechallenge-beep.github.io/odd-bridge/ (no install, no sign-in; English via the `EN` button or `?lang=en`; demo error screen via `?fail=1`)
- 20-sample eval: 19 passed, listed ticker 13/14 (country filter 10/14), signal agreement 19/20, 2 buy signals found (GemVax & KAEL, AptaBio)

### Run

```bash
git clone https://github.com/gentlechallenge-beep/odd-bridge && cd odd-bridge
python tests/eval_20.py --lang en   # 20-sample eval → tests/eval_report.json
python -m http.server 8000          # web demo: http://localhost:8000/?lang=en
```

Python 3.9+ standard library only. If Node is installed, the eval also checks that the web and Python engines agree. Rule unit tests: `python -m unittest tests/test_rules.py`.

#### Adding DART disclosures (optional, on your own machine)

```bash
export DART_API_KEY=your_key          # Windows: set DART_API_KEY=your_key (or a .env file in the repo root)
python scripts/build_disclosures.py   # → data/disclosure.json (filing list only; the key is never stored)
```

The key is read only from the environment or a git-ignored `.env` file, and the web demo never calls DART. Commit the generated `data/disclosure.json` to include it in the demo and the eval. Designations with a filing turn into "already reported", so check the eval labels (`expected.signal` in `tests/eval_samples.json`) as well.

### How it works

See the diagram above.
- **① Link:** normalize the sponsor name (only legal suffixes and punctuation are removed), then check the listed-company table, the unlisted Korean company table, the licensed-out substance table (matched by substance name) and finally the sponsor country.
- **② Signal:** a listed target with no Korean news and no DART filing is a buy signal. Designations already reported in Korea are dropped. Pre-2025 cases stay on hold because the news archive for those years is too thin to trust a "not found". The 14 designations with Korean news were reported a median 1.5 days after designation, and the FDA database posts later than that, so signals are raised only for designations that went unreported in Korea.

**In production:** with the same rules, a job downloads the whole FDA database (about 8,300 rows) every day at 07:35 KST, compares it with the day before, and when a new designation links to a Korean listed company, it checks Korean news and DART filings on the spot and sends a Telegram alert marked with the buy-signal verdict. That pipeline lives in a separate private repository; this repository holds the engine and the demo.

Both engines read the same rule file. With no server, external API or randomness, the same input always gives the same output.

### Current limits

1. Price performance after a buy signal is not yet tested; there are only 2 signal cases. DART filings are matched by title keywords, so a filing that mentions the designation only in its body can be missed, and the demo data does not include DART results yet.
2. Designations filed by foreign subsidiaries missing from the rule table are missed. Sample S19 (Pexa-Vec, filed by SillaJen's US subsidiary) is the failing case. The 33 listed companies and 3 licensed-out substances were verified by hand.

Data: US FDA Orphan Drug Designations and Approvals public search (snapshot 2026-12-08); Korean coverage from Google News search (as of 2026-12-10). Not investment advice.
