# 실행 기록 5건 / Execution log

모델: Claude (claude-haiku-5-5). 생성: `python agent/scenarios.py` (2026-12-14T09:20:53+09:00). 원장: `runs/scenario/ledger.jsonl`.

## 1. 행동 — 알림 발송 → 승인

- 입력: `replay:S09` Aptabio Therapeutics Inc. · 2025-06-29 · treatment of pancreatic cancer
- 연결: SPONSOR_KR 압타바이오 293780 (출처 rule)
- 근거: 뉴스 0건 (recorded (lead ledger), 색인 FULL) · DART 1건
- 판정: **buy_signal** (규칙 엔진 buy_signal) · 사유 코드 SIG_QUIET, SIG_DISC_NONE · agent_ticker_ignored:293780 (rule-confirmed SPONSOR_KR)
- 도구 호출: lookup_rules → search_korean_news → search_dart → write_ledger
- 에이전트 기록: 규칙 엔진 확정(압타바이오 293780). DART 20250728900087은 ABF-101 미국 FDA 제1상 IND 공시로 대상질환이 나이관련황반변성이며 췌장암 지정과 무관한 다른 임상이라 제외. 뉴스 기사 없음.
- 최종 행동: 알림 발송(sent) → [승인] → approved, 리서치 노트 발행 `runs\notes\replay_S09.md`
- trace: https://smith.langchain.com/o/60e1a392-da00-44c6-9f3b-cbb6e7177fcb/projects/p/7983b8a7-be22-4702-ba84-ae2261914806/r/01a271ec-2d13-759d-8863-8ac3fa8517e2?poll=true

## 2. 행동 — 알림 발송 → 사람 판단 대기

- 입력: `replay:S08` GemVax & KAEL Co., Ltd. · 2025-05-01 · treatment of progressive supranuclear palsy
- 연결: SPONSOR_KR 젬백스 082270 (출처 rule)
- 근거: 뉴스 0건 + 묶음 기사 1건 (recorded (lead ledger), 색인 FULL) · DART 0건
- 판정: **buy_signal** (규칙 엔진 buy_signal) · 사유 코드 SIG_QUIET, SIG_DISC_NONE, SIG_ROUNDUP
- 도구 호출: lookup_rules → search_korean_news → search_dart → write_ledger
- 에이전트 기록: 규칙 엔진 확정(젬백스 082270). 2025-04-28~06-15 뉴스 기사 없음, DART 공시 없음 → 국내 미공지.
- 최종 행동: 알림 발송(sent), 승인 대기 → 5번에서 사람이 [이 건 제외]
- trace: https://smith.langchain.com/o/60e1a392-da00-44c6-9f3b-cbb6e7177fcb/projects/p/7983b8a7-be22-4702-ba84-ae2261914806/r/01a271ec-2d13-759d-8863-8ac3fa8517e2?poll=true

## 3. 침묵 — 새 지정 없음

- 입력: 같은 날 두 번째 실행 (run `20261214-092044-replay-default`)
- 도구 호출: fetch_fda_diff 1회 (새 지정 0건, 이미 처리 3건) → 다른 도구 호출 없음
- 결과: **SILENT** · 알림 0건 · 원장에 판정 행 추가 없음
- trace: https://smith.langchain.com/o/60e1a392-da00-44c6-9f3b-cbb6e7177fcb/projects/p/7983b8a7-be22-4702-ba84-ae2261914806/r/01a271ec-5b0a-714f-bd08-2153dac5208b?poll=true

## 4. 보류 — 뉴스 색인이 얇은 해

- 입력: `replay:S03` Hanmi Pharmaceutical Co., Ltd. · 2021-05-10 · Treatment of idiopathic pulmonary fibrosis
- 연결: SPONSOR_KR 한미약품 128940 (출처 rule)
- 근거: 뉴스 0건 + 묶음 기사 1건 (recorded (lead ledger), 색인 PARTIAL) · DART 0건
- 판정: **hold** (규칙 엔진 hold) · 사유 코드 SIG_THIN_INDEX
- 도구 호출: lookup_rules → search_dart → search_korean_news → write_ledger
- 에이전트 기록: 규칙 엔진 확정(한미약품 128940). 뉴스·DART 없음. 지정일 2021년이라 신규 대상 아님.
- 최종 행동: 알림 안 함(기록만). 2024년 이전은 '기사 없음'을 믿을 수 없어 신호로 쓰지 않음
- trace: https://smith.langchain.com/o/60e1a392-da00-44c6-9f3b-cbb6e7177fcb/projects/p/7983b8a7-be22-4702-ba84-ae2261914806/r/01a271ec-2d13-759d-8863-8ac3fa8517e2?poll=true

## 5. 승인 거절 — [이 건 제외]와 그 효과

- 입력: 2번 알림(`replay:S08` 젬백스 082270)에 사람이 [이 건 제외]
- 원장: action **rejected** (이전 sent) · profile.rejected += {"event_id": "replay:S08", "ticker": "082270", "at": "2026-12-14T09:20:44+09:00"}
- 효과: 같은 건을 새 원장에서 다시 판정 → 판정 buy_signal, 전달 **suppressed** (rejected_event) — 알림이 다시 가지 않음
- trace: https://smith.langchain.com/o/60e1a392-da00-44c6-9f3b-cbb6e7177fcb/projects/p/7983b8a7-be22-4702-ba84-ae2261914806/r/01a271ec-6513-70e9-bbd5-15b2f64ee537?poll=true
