# -*- coding: utf-8 -*-
"""Five recorded runs for the submission: act x2, silent, hold, reject.  /  실행 기록 5건.

  python agent/scenarios.py            # Claude (needs ANTHROPIC_API_KEY; LangSmith for trace links)
  python agent/scenarios.py --offline  # scripted stand-in, no LLM: checks the flow only

Works in runs/scenario/ (its own ledger and a copy of profile.json), never the operating ledger.
Approvals go through approval.decide(), the same function the Telegram buttons call.
Writes runs/execution_log_5.md.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))
import approval  # noqa: E402
import ledger  # noqa: E402
import profile as prof  # noqa: E402
import run as R  # noqa: E402

DIR = ROOT / "runs" / "scenario"
OUT = ROOT / "runs" / "execution_log_5.md"
SAMPLES = str(ROOT / "tests" / "eval_samples.json")
EVENTS = "S09,S08,S03"


def evidence_line(r):
    ev = r["evidence"]
    news, dart = ev.get("news") or {}, ev.get("dart") or {}
    rnd = f" + 묶음 기사 {len(news['roundups'])}건" if news.get("roundups") else ""
    n = (f"뉴스 {len(news.get('articles', []))}건{rnd} ({news.get('source', '')}, 색인 {news.get('archive_tier', '')})"
         if news.get("status") == "ok" else f"뉴스 {news.get('status', '조회 안 함')}")
    d = (f"DART {len(dart.get('items', []))}건" if dart.get("status") == "ok"
         else "DART 확인 실패: " + dart.get("error", "")[:100] if dart.get("status") == "error" else "DART 조회 안 함")
    return f"{n} · {d}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args(argv)
    if DIR.exists():
        shutil.rmtree(DIR)
    DIR.mkdir(parents=True)
    lp, pp = DIR / "ledger.jsonl", DIR / "profile.json"
    base = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    pp.write_text(json.dumps({**base, "channel": "console"}, ensure_ascii=False, indent=1), encoding="utf-8")
    off = ["--offline"] if args.offline else []
    common = ["--replay", SAMPLES, "--only", EVENTS, "--profile", str(pp), "--ledger", str(lp)] + off

    # run 1: three new designations -> two alerts, one hold
    R.main(common)
    approval.notify_pending(lp, prof.load(pp))
    a1 = approval.decide("replay:S09", "approve", lp, pp, by="scenario")
    a2 = approval.decide("replay:S08", "reject", lp, pp, by="scenario")
    # run 2: same day again -> nothing new -> SILENT
    R.main(common + ["--keep-ledger"])
    # run 3: fresh ledger, same events, profile now carries the rejection -> GemVax not alerted
    lp3 = DIR / "ledger-after-reject.jsonl"
    R.main(["--replay", SAMPLES, "--only", "S08", "--profile", str(pp), "--ledger", str(lp3)] + off)

    runs = [r for r in ledger.read(lp) if r.get("kind") == "run"]
    rows = {r["event_id"]: r for r in ledger.verdict_rows(lp)}
    after = ledger.verdict_rows(lp3)[0]
    run3 = [r for r in ledger.read(lp3) if r.get("kind") == "run"][-1]
    import orchestrator as O
    model = "scripted stand-in (offline, no LLM)" if args.offline else f"Claude ({O.MODEL})"

    def block(no, kind, title, r, action, run):
        return [f"## {no}. {kind} — {title}", "",
                f"- 입력: `{r['event_id']}` {r['input']['sponsor']} · {r['input']['designated']} · {r['input']['designation']}",
                f"- 연결: {r['link']['link']} {r['link'].get('name', '')} {r['link'].get('ticker', '')} (출처 {r['link']['source']})",
                f"- 근거: {evidence_line(r)}",
                f"- 판정: **{r['verdict']}** (규칙 엔진 {r['rule_verdict']}) · 사유 코드 {', '.join(r['reason']) or '-'}"
                + (f" · {', '.join(r['notes'])}" if r["notes"] else ""),
                f"- 도구 호출: {' → '.join(r['tools'])}",
                f"- 에이전트 기록: {r['agent_reason'] or '-'}",
                f"- 최종 행동: {action}",
                f"- trace: {run.get('trace_url') or '(tracing off)'}", ""]

    lines = ["# 실행 기록 5건 / Execution log", "",
             f"모델: {model}. 생성: `python agent/scenarios.py{' --offline' if args.offline else ''}` "
             f"({ledger.now_iso()}). 원장: `runs/scenario/ledger.jsonl`.", ""]
    if args.offline:
        lines += ["> 이 파일은 LLM 없이(스크립트 모델) 흐름만 확인한 결과입니다. 제출본은 API 키와 LangSmith를 "
                  "설정한 PC에서 `python agent/scenarios.py`로 다시 만듭니다.", ""]
    lines += block(1, "행동", "알림 발송 → 승인", rows["replay:S09"],
                   f"알림 발송(sent) → [승인] → approved, 리서치 노트 발행 `{a1.get('note', '')}`", runs[0])
    lines += block(2, "행동", "알림 발송 → 사람 판단 대기", rows["replay:S08"],
                   "알림 발송(sent), 승인 대기 → 5번에서 사람이 [이 건 제외]", runs[0])
    silent = runs[1]
    lines += [f"## 3. 침묵 — 새 지정 없음", "",
              f"- 입력: 같은 날 두 번째 실행 (run `{silent['run_id']}`)",
              f"- 도구 호출: fetch_fda_diff 1회 (새 지정 0건, 이미 처리 {len(rows)}건) → 다른 도구 호출 없음",
              f"- 결과: **{silent['result']}** · 알림 0건 · 원장에 판정 행 추가 없음",
              f"- trace: {silent.get('trace_url') or '(tracing off)'}", ""]
    lines += block(4, "보류", "뉴스 색인이 얇은 해", rows["replay:S03"],
                   "알림 안 함(기록만). 2024년 이전은 '기사 없음'을 믿을 수 없어 신호로 쓰지 않음", runs[0])
    lines += [f"## 5. 승인 거절 — [이 건 제외]와 그 효과", "",
              f"- 입력: 2번 알림(`replay:S08` 젬백스 082270)에 사람이 [이 건 제외]",
              f"- 원장: action **{a2['action']}** (이전 {a2['previous']}) · profile.rejected += "
              f"{json.dumps(a2['profile_rejected'], ensure_ascii=False)}",
              f"- 효과: 같은 건을 새 원장에서 다시 판정 → 판정 {after['verdict']}, 전달 **{after['delivery']}** "
              f"({', '.join(after['profile_notes'])}) — 알림이 다시 가지 않음",
              f"- trace: {run3.get('trace_url') or '(tracing off)'}", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n-> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
