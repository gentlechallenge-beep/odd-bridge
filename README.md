# ODD Bridge

국적 필터로는 못 잡는 기술이전·자회사 건까지, 미국 FDA 희귀의약품(ODD) 지정 기록을 한국 상장사 종목코드로 연결합니다.

- 라이브 데모: GitHub Pages 주소 (설치·로그인 없음, 시연용 오류 화면은 주소 뒤에 `?fail=1`)
- 평가셋 20건: 19건 성공, 상장사 종목코드 정확도 13/14 (국적 필터 10/14), 해외 기업 오탐 0/2

## 실행

```bash
git clone https://github.com/<owner>/odd-bridge && cd odd-bridge
python tests/eval_20.py          # 20건 평가: 성공/실패, 지표, 실행 시간 출력 + tests/eval_report.json
python -m http.server 8000       # 웹 데모: http://localhost:8000
```

Python 3.9+ 표준 라이브러리만 씁니다. Node가 있으면 평가 스크립트가 웹 엔진과 파이썬 엔진의 결과가 같은지도 확인합니다.

## 구조

```mermaid
flowchart LR
  FDA[FDA OOPD 공개 검색 결과<br/>CSV 내보내기] -->|scripts/build_feed.py| FEED[data/feed.json<br/>2026년 지정 + 한국 연관 이력 455건]
  RULES[data/rules.json<br/>상장사 사명표 · 비상장표 · 기술이전 물질표 · 모회사표]
  RULES --> PY[engine/odd_bridge.py]
  RULES --> JS[web/engine.js]
  FEED --> WEB[index.html<br/>정적 웹 데모]
  JS --> WEB
  PY --> EVAL[tests/eval_20.py]
  SAMPLES[tests/eval_samples.json<br/>정답 20건] --> EVAL
  JS -->|tests/parity.cjs| EVAL
  EVAL --> REPORT[tests/eval_report.json] --> WEB
```

판정 순서: 사명 정규화(법인격·구두점만 제거) → 상장사 사명표 → 비상장 한국 기업표 → 기술이전 물질표(물질명으로 매칭) → 국적. 결과는 `SPONSOR_KR`(직접 지정), `LICENSED_OUT`(기술이전), `KR_UNLISTED`(비상장), `KR_UNMAPPED`(한국 기업, 미해결), `NOT_KR` 다섯 가지이며, 거친 단계를 함께 돌려줍니다. 서버·외부 API·난수가 없어 같은 입력은 항상 같은 결과를 냅니다.

## 현재 한계

1. 규칙표에 없는 해외 자회사 명의 지정은 놓칩니다. 평가셋 S19(신라젠 미국 자회사 명의의 Pexa-Vec)가 실패 사례입니다. 상장사 사명표 33곳과 기술이전 물질 3건은 사람이 검증해 넣은 것입니다.
2. 데이터는 2026-12-08 스냅샷입니다. 매일 수집하는 파이프라인은 포함하지 않았고, `scripts/build_feed.py`로 새 내보내기 파일을 넣어 다시 만들 수 있습니다.

데이터 출처: U.S. FDA Orphan Drug Designations and Approvals (accessdata.fda.gov/scripts/opdlisting/oopd). 투자 권유가 아닌 정보 연결 도구입니다.
