# ODD Bridge

**한국어** · [English](#english)

국적 필터로는 못 잡는 기술이전·자회사 건까지 FDA 희귀의약품(ODD) 지정을 한국 상장사 종목코드로 연결하고, 국내 기사·공시가 없으면 매수 신호로 냅니다.

- 라이브 데모: https://gentlechallenge-beep.github.io/odd-bridge/ (설치·로그인 없음, 영어는 상단 `EN` 버튼 또는 `?lang=en`, 시연용 오류 화면은 `?fail=1`)
- 평가셋 20건: 19건 성공, 상장사 종목코드 13/14 (국적 필터 10/14), 매수 신호 판정 19/20, 찾은 매수 신호 2건(젬백스, 압타바이오). DART 공시 반영(2026-12-14)
- 에이전트(Claude Haiku 5.5) 20건 재생 4회: 판정 20/20 세 번, 19/20 한 번. S09 압타바이오는 4회 모두 공시 본문(대상질환 나이관련황반변성)을 읽고 무관 공시로 제외했고, S19 신라젠 미국 자회사는 4회 중 3회 신라젠(215600)으로 연결했습니다

## 실행

```bash
git clone https://github.com/gentlechallenge-beep/odd-bridge && cd odd-bridge
python tests/eval_20.py          # 20건 평가 (영어: --lang en) → tests/eval_report.json
python -m http.server 8000       # 웹 데모: http://localhost:8000
```

엔진·평가·웹 데모는 Python 3.9+ 표준 라이브러리만 씁니다. Node가 있으면 웹 엔진과 파이썬 엔진의 결과가 같은지도 확인합니다. 규칙 단위 테스트: `python -m unittest tests/test_rules.py`.

### DART 공시 반영 (선택, 내 PC에서)

```bash
set DART_API_KEY=발급받은_키            # macOS/Linux: export DART_API_KEY=발급받은_키 (또는 저장소 루트 .env 파일)
python scripts/build_disclosures.py   # → data/disclosure.json (공시 목록만 저장, 키는 저장하지 않음)
```

키는 환경변수나 git에서 제외된 `.env` 파일에서만 읽고, 웹 데모는 DART를 직접 부르지 않습니다. 만들어진 `data/disclosure.json`을 커밋하면 데모와 평가에 반영됩니다. 공시가 확인된 건은 '이미 보도됨'으로 바뀌므로, 평가셋 정답(`tests/eval_samples.json`의 `expected.signal`)도 확인해 맞춰 주세요. 제목에 FDA·투자판단만 있는 애매한 공시는 본문 앞 1500자를 함께 저장합니다. 본문을 읽어 다른 약물·질환 공시로 확인되면 `data/rules.json`의 `dart_unrelated`에 넣어 판정에서 뺍니다.

## 에이전트 (Deep Agents)

```bash
pip install -r requirements.txt                                   # Python 3.11+
python agent/run.py --replay tests/eval_samples.json --offline    # 키 없이 흐름 확인 (스크립트 모델, LLM 아님)
python agent/run.py --replay tests/eval_samples.json              # Claude로 20건 재생 (ANTHROPIC_API_KEY)
python agent/run.py --profile profile.json --watch                # 운영: data/feed.json의 새 지정만 처리
```

`agent/orchestrator.py`가 `create_deep_agent`로 Claude에게 도구 5개를 줍니다. 기본 모델은 `claude-opus-5-5`이고 환경변수 `ODD_MODEL`로 바꿉니다. `runs/`의 기록은 `ODD_MODEL=claude-haiku-5-5`로 실행했습니다. 규칙 엔진은 그대로 두고 도구로 감쌌습니다.

| 도구 | 하는 일 |
|---|---|
| `fetch_fda_diff` | 지난 실행 이후 새 FDA 지정 목록 (원장에 있는 건은 제외) |
| `lookup_rules` | 규칙 엔진 ① 연결. 규칙표가 확정한 건은 `confirmed`, 국적으로만 정한 건은 `fallback` |
| `search_korean_news` | 지정일 −3일~+45일 구글뉴스 (운영 수집기와 같은 검색어·묶음 기사 구분) |
| `search_dart` | 같은 기간 DART 공시. 제목이 FDA·투자판단뿐인 애매한 공시는 본문 앞 1500자를 함께 반환 |
| `write_ledger` | 근거로 판정을 계산해 `runs/ledger.jsonl`에 1행 기록 |

통제 장치:
- 판정은 도구가 모은 근거로 코드가 계산합니다. 에이전트가 판단하는 것은 규칙표가 못 정한 건(`fallback`)의 상장사 연결과, 애매한 DART 공시가 지정 공시인지 여부 두 가지이고, 이유는 원장의 `agent_reason`에 따로 남습니다. 규칙표가 확정한 연결은 바꿀 수 없고, 규칙표에 없는 종목코드 제안은 기록만 하고 판정에 쓰지 않습니다.
- DART나 뉴스 조회가 실패하면 '없음'으로 보지 않습니다. 매수 신호는 '후보(candidate)'로 내려가고 알림에 "DART 확인 필요"가 붙습니다.
- 에이전트에게는 밖으로 보내는 도구가 없습니다. 알림 대상은 `awaiting_approval`로 남고, 텔레그램 [승인][보류][이 건 제외] 버튼(`python agent/approval.py listen`)이나 `python agent/approval.py decide EVENT_ID approve|hold|reject`로 사람이 정합니다. 승인하면 `runs/notes/`에 노트를 발행하고, 승인 후 제외하면 철회(`revoked`)로 기록합니다.
- 새 지정이 없으면 다른 도구를 부르지 않고 `SILENT`로 끝나며, 원장에 있는 건은 다시 처리하지 않습니다.

개인화: `profile.json`의 관심 적응증(`watch_indications`), 제외 테마(`exclude_themes`), 관심 종목(`universe`), 최소 시가총액(`min_market_cap`, `data/market_cap.json`이 있을 때), 알림 시각·채널, `seen`·`rejected`가 알림 대상과 순서를 바꿉니다. 판정은 바꾸지 않고, 알리지 않은 건도 원장에는 남습니다. `python agent/compare.py`는 같은 20건을 프로필 2개(`profile.json`, `profiles/focused.json`)로 돌려 `runs/profile_compare.md`를 만듭니다.

기록: `runs/ledger.jsonl`(입력·근거·연결·판정·행동·사유·agent_reason), `runs/trace_index.md`(실행별 LangSmith trace URL), `runs/execution_log_5.md`(`python agent/scenarios.py`: 행동 2·침묵 1·보류 1·거절 1). 재생 실행은 끝에 규칙 엔진과 판정이 다른 건만 따로 출력합니다. 테스트: `python -m unittest tests/test_agent.py` (API 호출 없음).

키는 저장소 루트의 `.env`(git 제외)나 환경변수로만 넣습니다: `ANTHROPIC_API_KEY`, `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT=odd-bridge`(`LANGCHAIN_*` 이름도 됨), `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DART_API_KEY`. 운영 모드 전에 `python scripts/build_feed.py FDA_내려받은.csv`로 `data/feed.json`을 갱신합니다. 첫 실행은 기준 스냅샷만 저장합니다.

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
  FEED --> AG[Deep Agents 오케스트레이터<br/>agent/ · Claude]
  AG -->|lookup_rules| E1
  AG -->|search_korean_news · search_dart| E2
  PROF[profile.json] --> LEDGER
  AG -->|write_ledger| LEDGER[runs/ledger.jsonl]
  LEDGER --> GATE[승인 게이트<br/>텔레그램 승인·보류·제외]
  GATE -->|제외| PROF
```

**① 연결:** 사명 정규화(법인격·구두점만 제거) → 상장사 사명표 → 비상장 한국 기업표 → 기술이전 물질표(물질명으로 매칭) → 국적 순서로 판정합니다. 결과는 직접 지정, 기술이전, 비상장, 미해결, 연결 없음 중 하나입니다.

**② 신호:** 상장 종목이 있고 국내 기사와 DART 공시가 모두 없으면 매수 신호를 냅니다. 이미 보도된 건은 '이미 보도됨'으로 빠집니다. 뉴스 색인이 얇은 2024년 이전 건은 '판정 보류'로 둡니다. 국내 기사가 확인된 14건은 지정 후 중앙값 1.5일 만에 보도됐고, FDA DB 게시는 그보다 늦기 때문에 신호는 국내에서 조용히 지나간 건에만 냅니다.

**운영:** 같은 규칙으로 매일 07:35 FDA DB 전체(약 8,300행)를 받아 전날과 비교하고, 한국 상장사와 연결되는 새 지정이 나오면 그 자리에서 국내 기사와 DART 공시를 확인해 매수 신호 여부를 붙여 텔레그램으로 알립니다. 운영 파이프라인은 별도 비공개 저장소에 있고, 이 저장소에는 판정 엔진과 데모만 담았습니다.

같은 규칙 파일을 파이썬 엔진과 웹 엔진이 함께 씁니다. 서버·외부 API·난수가 없어 같은 입력은 항상 같은 결과를 냅니다.

## 현재 한계

1. 매수 신호의 주가 성과는 아직 검증하지 않았습니다. 신호 사례가 2건뿐입니다. 웹 데모와 규칙 엔진은 DART 공시를 제목 키워드(희귀·오펀·orphan·FDA·투자판단)로 넓게 잡습니다. 그래서 다른 약물의 임상·허가 공시도 걸립니다. 본문을 읽고 판단하는 것은 에이전트의 `search_dart`뿐이고, 규칙 엔진은 `data/rules.json`의 `dart_unrelated` 표(본문 대상질환으로 확인한 무관 공시 19건)에 있는 공시만 뺍니다. 이 표에 없는 새 공시는 제목만 맞으면 공시로 칩니다.
2. 규칙 엔진은 규칙표에 없는 해외 자회사 명의 지정을 놓칩니다. 평가셋 S19(신라젠 미국 자회사 명의의 Pexa-Vec)가 실패 사례입니다. 에이전트는 이런 건에 상장사 연결을 제안할 수 있지만, 규칙표에 있는 종목코드만 판정에 쓰고 원장에 '에이전트 연결'로 따로 표시합니다. 이 판단은 실행마다 달라질 수 있습니다(Haiku 5.5로 4회 중 3회 연결). 상장사 사명표 33곳과 기술이전 물질 3건은 사람이 검증해 넣었습니다.

데이터: 미국 FDA Orphan Drug Designations and Approvals 공개 검색 결과(2026-12-08 스냅샷), 국내 보도는 구글뉴스 검색(2026-12-10 기준), DART 공시는 OpenAPI(2026-12-14 기준). 투자 판단과 책임은 이용자에게 있습니다.

---

## English

ODD Bridge links FDA orphan drug designations (ODD) to Korean listed-company tickers, including licensed-out and subsidiary cases a country filter misses, and raises a buy signal when there is no Korean news or disclosure yet.

- Live demo: https://gentlechallenge-beep.github.io/odd-bridge/ (no install, no sign-in; English via the `EN` button or `?lang=en`; demo error screen via `?fail=1`)
- 20-sample eval: 19 passed, listed ticker 13/14 (country filter 10/14), signal agreement 19/20, 2 buy signals found (GemVax & KAEL, AptaBio); DART filings included (2026-12-14)
- Agent (Claude Haiku 5.5), 4 replays of the 20 samples: 20/20 three times, 19/20 once. In all 4, it read the body of AptaBio's filing (target disease: age-related macular degeneration) and set it aside as unrelated; it linked S19 (SillaJen's US subsidiary) to SillaJen (215600) in 3 of 4

### Run

```bash
git clone https://github.com/gentlechallenge-beep/odd-bridge && cd odd-bridge
python tests/eval_20.py --lang en   # 20-sample eval → tests/eval_report.json
python -m http.server 8000          # web demo: http://localhost:8000/?lang=en
```

The engine, the eval and the web demo use only the Python 3.9+ standard library. If Node is installed, the eval also checks that the web and Python engines agree. Rule unit tests: `python -m unittest tests/test_rules.py`.

#### Adding DART disclosures (optional, on your own machine)

```bash
export DART_API_KEY=your_key          # Windows: set DART_API_KEY=your_key (or a .env file in the repo root)
python scripts/build_disclosures.py   # → data/disclosure.json (filing list only; the key is never stored)
```

The key is read only from the environment or a git-ignored `.env` file, and the web demo never calls DART. Commit the generated `data/disclosure.json` to include it in the demo and the eval. Designations with a filing turn into "already reported", so check the eval labels (`expected.signal` in `tests/eval_samples.json`) as well. For an ambiguous title (FDA or 투자판단 only) the first 1500 characters of the body are stored too; a filing whose body shows another drug or disease goes into `dart_unrelated` in `data/rules.json` and no longer counts.

### Agent (Deep Agents)

```bash
pip install -r requirements.txt                                   # Python 3.11+
python agent/run.py --replay tests/eval_samples.json --offline    # no key: scripted stand-in model, not an LLM
python agent/run.py --replay tests/eval_samples.json              # replay 20 events with Claude (ANTHROPIC_API_KEY)
python agent/run.py --profile profile.json --watch                # operations: only new designations in data/feed.json
```

`agent/orchestrator.py` builds the agent with `create_deep_agent` and gives Claude five tools (default model `claude-opus-5-5`, set another with `ODD_MODEL`; the records in `runs/` were made with `ODD_MODEL=claude-haiku-5-5`); the rule engine is wrapped as a tool, unchanged: `fetch_fda_diff` (new designations since the last run), `lookup_rules` (step ① link; `confirmed` or `fallback`), `search_korean_news` (Google News, −3 to +45 days, same query as the production collector), `search_dart` (DART filings in the same window; for an ambiguous title the first 1500 characters of the body), `write_ledger` (computes the verdict from the evidence and appends one row to `runs/ledger.jsonl`).

Controls:
- The verdict is computed in code from the evidence. The model decides only two things: the listed-company link for events the rule table could not settle (`fallback`), and whether an ambiguous DART filing is about the designation. Its reason goes to `agent_reason`. It cannot change a rule-confirmed link, and a ticker outside the rule table is recorded but not used.
- A failed news or DART check never counts as "nothing found": a buy signal becomes a `candidate` marked "check DART".
- The agent has no tool that sends anything. Alert-worthy rows wait as `awaiting_approval`; a person decides with the Telegram buttons [Approve] [Hold] [Exclude] (`python agent/approval.py listen`) or `python agent/approval.py decide EVENT_ID approve|hold|reject`. Approval publishes a note to `runs/notes/`; excluding after approval records `revoked`.
- With no new designation the agent calls no other tool and ends with `SILENT`; events already in the ledger are not processed again.

Personalization: `profile.json` (watched indications, excluded themes, a ticker universe, minimum market cap when `data/market_cap.json` exists, alert time and channel, `seen`, `rejected`) changes which events are alerted and in what order. It never changes a verdict, and every event stays in the ledger. `python agent/compare.py` runs the same 20 events under two profiles and writes `runs/profile_compare.md`.

Records: `runs/ledger.jsonl`, `runs/trace_index.md` (LangSmith trace URL per run), `runs/execution_log_5.md` (`python agent/scenarios.py`: 2 actions, 1 silent run, 1 hold, 1 rejection). A replay ends by listing only the events where the agent's verdict differs from the rule engine's. Tests: `python -m unittest tests/test_agent.py` (no API calls).

Keys go only in a git-ignored `.env` or the environment: `ANTHROPIC_API_KEY`, `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT=odd-bridge` (`LANGCHAIN_*` names also work), `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DART_API_KEY`. Before operations, refresh `data/feed.json` with `python scripts/build_feed.py export.csv`; the first watch run only saves the baseline snapshot.

### How it works

See the diagram above.
- **① Link:** normalize the sponsor name (only legal suffixes and punctuation are removed), then check the listed-company table, the unlisted Korean company table, the licensed-out substance table (matched by substance name) and finally the sponsor country.
- **② Signal:** a listed target with no Korean news and no DART filing is a buy signal. Designations already reported in Korea are dropped. Pre-2025 cases stay on hold because the news archive for those years is too thin to trust a "not found". The 14 designations with Korean news were reported a median 1.5 days after designation, and the FDA database posts later than that, so signals are raised only for designations that went unreported in Korea.

**In production:** with the same rules, a job downloads the whole FDA database (about 8,300 rows) every day at 07:35 KST, compares it with the day before, and when a new designation links to a Korean listed company, it checks Korean news and DART filings on the spot and sends a Telegram alert marked with the buy-signal verdict. That pipeline lives in a separate private repository; this repository holds the engine and the demo.

Both engines read the same rule file. With no server, external API or randomness, the same input always gives the same output.

### Current limits

1. Price performance after a buy signal is not yet tested; there are only 2 signal cases. The web demo and the rule engine catch DART filings broadly by title keyword (orphan, FDA, 투자판단), so filings about other drugs get caught too. Only the agent's `search_dart` reads filing bodies; the rule engine drops only the filings in the `dart_unrelated` table of `data/rules.json` (19 filings whose body names a different target disease). A new filing outside that table counts if its title matches.
2. The rule engine misses designations filed by foreign subsidiaries that are not in the rule table. Sample S19 (Pexa-Vec, filed by SillaJen's US subsidiary) is the failing case. The agent can propose a link for such an event, but only tickers in the rule table are used for the verdict, and the ledger marks the link as the agent's. This judgment can vary between runs (Haiku 5.5 linked it in 3 of 4). The 33 listed companies and 3 licensed-out substances were verified by hand.

Data: US FDA Orphan Drug Designations and Approvals public search (snapshot 2026-12-08); Korean coverage from Google News search (as of 2026-12-10); DART filings from the OpenAPI (as of 2026-12-14). Not investment advice.
