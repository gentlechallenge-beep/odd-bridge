# 프로필 비교 / Profile comparison

같은 입력 20건(`tests/eval_samples.json`)을 프로필 2개로 실행한 결과입니다. 모델: scripted stand-in (offline, no LLM).
판정(verdict)은 두 프로필에서 같고, 프로필은 **누구에게 어떻게 알릴지**만 바꿉니다. 알리지 않은 건도 원장에는 모두 남습니다.

| 프로필 | 설정 | 알림 | 알림(관심 밖) | 알림 안 함 | 기록만 | trace |
|---|---|---|---|---|---|---|
| default | 조건 없음 | 2 | 0 | 0 | 18 | https://smith.langchain.com/o/60e1a392-da00-44c6-9f3b-cbb6e7177fcb/projects/p/7983b8a7-be22-4702-ba84-ae2261914806/r/01a271ec-8dc0-730b-8d8b-150d0eea97bf?poll=true |
| focused | 관심 췌장암·간암, 제외 neurology | 1 | 0 | 1 | 18 | https://smith.langchain.com/o/60e1a392-da00-44c6-9f3b-cbb6e7177fcb/projects/p/7983b8a7-be22-4702-ba84-ae2261914806/r/01a271ec-a607-750d-9a94-d98d28e65c54?poll=true |

## 알림 대상이 될 수 있는 건 (매수 신호·후보) / Alert-eligible events

| event | 종목 | 적응증 | 판정 | default | focused |
|---|---|---|---|---|---|
| replay:S08 | 젬백스 082270 | treatment of progressive supranuclear palsy | buy_signal | 알림 | 알림 안 함 (excluded_theme:neurology) |
| replay:S09 | 압타바이오 293780 | treatment of pancreatic cancer | buy_signal | 알림 | 알림 ⭐ |

나머지 18건은 두 프로필 모두 '기록만'(이미 알려짐·판정 보류·상장사 없음 등)입니다.
