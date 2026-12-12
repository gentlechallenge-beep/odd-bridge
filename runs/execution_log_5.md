# 실행 기록 5건 / Execution log

모델: scripted stand-in (offline, no LLM). 생성: `python agent/scenarios.py --offline` (2026-12-12T12:09:45+00:00). 원장: `runs/scenario/ledger.jsonl`.

> 이 파일은 LLM 없이(스크립트 모델) 흐름만 확인한 결과입니다. 제출본은 API 키와 LangSmith를 설정한 PC에서 `python agent/scenarios.py`로 다시 만듭니다.

## 1. 행동 — 알림 발송 → 승인

- 입력: `replay:S09` Aptabio Therapeutics Inc. · 2025-06-29 · treatment of pancreatic cancer
- 연결: SPONSOR_KR 압타바이오 293780 (출처 rule)
- 근거: 뉴스 0건 (recorded (lead ledger), 색인 FULL) · DART 확인 실패: no DART record in data/disclosure.json (offline replay; scripts/build_disclosures.py fills it)
- 판정: **candidate** (규칙 엔진 candidate) · 사유 코드 SIG_QUIET, SIG_DISC_UNCHECKED · dart_unverified
- 도구 호출: lookup_rules → search_korean_news → search_dart → write_ledger
- 에이전트 기록: 오프라인 재생(스크립트 모델): 규칙 판정 그대로
- 최종 행동: 알림 발송(sent) → [승인] → approved, 리서치 노트 발행 `runs/notes/replay_S09.md`
- trace: (tracing off)

## 2. 행동 — 알림 발송 → 사람 판단 대기

- 입력: `replay:S08` GemVax & KAEL Co., Ltd. · 2025-05-01 · treatment of progressive supranuclear palsy
- 연결: SPONSOR_KR 젬백스 082270 (출처 rule)
- 근거: 뉴스 0건 + 묶음 기사 1건 (recorded (lead ledger), 색인 FULL) · DART 확인 실패: no DART record in data/disclosure.json (offline replay; scripts/build_disclosures.py fills it)
- 판정: **candidate** (규칙 엔진 candidate) · 사유 코드 SIG_QUIET, SIG_DISC_UNCHECKED, SIG_ROUNDUP · dart_unverified
- 도구 호출: lookup_rules → search_korean_news → search_dart → write_ledger
- 에이전트 기록: 오프라인 재생(스크립트 모델): 규칙 판정 그대로
- 최종 행동: 알림 발송(sent), 승인 대기 → 5번에서 사람이 [이 건 제외]
- trace: (tracing off)

## 3. 침묵 — 새 지정 없음

- 입력: 같은 날 두 번째 실행 (run `20261212-120945-replay-default`)
- 도구 호출: fetch_fda_diff 1회 (새 지정 0건, 이미 처리 3건) → 다른 도구 호출 없음
- 결과: **SILENT** · 알림 0건 · 원장에 판정 행 추가 없음
- trace: (tracing off)

## 4. 보류 — 뉴스 색인이 얇은 해

- 입력: `replay:S03` Hanmi Pharmaceutical Co., Ltd. · 2021-05-10 · Treatment of idiopathic pulmonary fibrosis
- 연결: SPONSOR_KR 한미약품 128940 (출처 rule)
- 근거: 뉴스 0건 + 묶음 기사 1건 (recorded (lead ledger), 색인 PARTIAL) · DART 확인 실패: no DART record in data/disclosure.json (offline replay; scripts/build_disclosures.py fills it)
- 판정: **hold** (규칙 엔진 hold) · 사유 코드 SIG_THIN_INDEX
- 도구 호출: lookup_rules → search_korean_news → search_dart → write_ledger
- 에이전트 기록: 오프라인 재생(스크립트 모델): 규칙 판정 그대로
- 최종 행동: 알림 안 함(기록만). 2024년 이전은 '기사 없음'을 믿을 수 없어 신호로 쓰지 않음
- trace: (tracing off)

## 5. 승인 거절 — [이 건 제외]와 그 효과

- 입력: 2번 알림(`replay:S08` 젬백스 082270)에 사람이 [이 건 제외]
- 원장: action **rejected** (이전 sent) · profile.rejected += {"event_id": "replay:S08", "ticker": "082270", "at": "2026-12-12T12:09:45+00:00"}
- 효과: 같은 건을 새 원장에서 다시 판정 → 판정 candidate, 전달 **suppressed** (rejected_event) — 알림이 다시 가지 않음
- trace: (tracing off)
