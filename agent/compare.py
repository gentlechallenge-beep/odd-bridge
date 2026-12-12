# -*- coding: utf-8 -*-
"""Same 20 events, two profiles: what changes for the person.  /  프로필 2개 비교.

  python agent/compare.py --offline                      # scripted stand-in, no LLM (reproducible)
  python agent/compare.py                                # Claude (needs ANTHROPIC_API_KEY)
  python agent/compare.py --a profile.json --b profiles/focused.json

Writes runs/profile_compare.md. The verdicts are the same under both profiles; only delivery
(alert / folded / suppressed) changes, and every event stays in the ledger either way.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))
import ledger  # noqa: E402
import profile as prof  # noqa: E402
import run as R  # noqa: E402

OUT = ROOT / "runs" / "profile_compare.md"
DL = {"alert": "알림", "folded": "알림(관심 밖)", "suppressed": "알림 안 함", "silent": "기록만"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default=str(ROOT / "profile.json"))
    ap.add_argument("--b", default=str(ROOT / "profiles" / "focused.json"))
    ap.add_argument("--replay", default=str(ROOT / "tests" / "eval_samples.json"))
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args(argv)
    results = []
    for p in (args.a, args.b):
        name = prof.load(p)["name"]
        lp = ROOT / "runs" / "replay" / f"compare-{name}.jsonl"
        flags = ["--replay", args.replay, "--profile", p, "--ledger", str(lp)] + (["--offline"] if args.offline else [])
        R.main(flags)
        runs = [r for r in ledger.read(lp) if r.get("kind") == "run"]
        results.append((prof.load(p), {r["event_id"]: r for r in ledger.verdict_rows(lp)}, runs[-1]))

    (pa, ra, run_a), (pb, rb, run_b) = results
    ids = list(ra)

    def count(rows, d):
        return sum(1 for r in rows.values() if r["delivery"] == d)

    model = "scripted stand-in (offline, no LLM)" if args.offline else "Claude"
    lines = [f"# 프로필 비교 / Profile comparison", "",
             f"같은 입력 {len(ids)}건(`tests/eval_samples.json`)을 프로필 2개로 실행한 결과입니다. 모델: {model}.",
             "판정(verdict)은 두 프로필에서 같고, 프로필은 **누구에게 어떻게 알릴지**만 바꿉니다. "
             "알리지 않은 건도 원장에는 모두 남습니다.", "",
             "| 프로필 | 설정 | 알림 | 알림(관심 밖) | 알림 안 함 | 기록만 | trace |", "|---|---|---|---|---|---|---|"]
    for p, rows, run in ((pa, ra, run_a), (pb, rb, run_b)):
        cfg = []
        if p["watch_indications"]:
            cfg.append("관심 " + "·".join(p["watch_indications"]))
        if p["exclude_themes"]:
            cfg.append("제외 " + "·".join(p["exclude_themes"]))
        if p["universe"]:
            cfg.append(f"유니버스 {len(p['universe'])}종목")
        if p["min_market_cap"]:
            cfg.append(f"시총 {p['min_market_cap']}억 이상")
        lines.append(f"| {p['name']} | {', '.join(cfg) or '조건 없음'} | {count(rows, 'alert')} | {count(rows, 'folded')} | "
                     f"{count(rows, 'suppressed')} | {count(rows, 'silent')} | {run.get('trace_url') or '(tracing off)'} |")
    lines += ["", "## 알림 대상이 될 수 있는 건 (매수 신호·후보) / Alert-eligible events", "",
              f"| event | 종목 | 적응증 | 판정 | {pa['name']} | {pb['name']} |", "|---|---|---|---|---|---|"]
    for eid in ids:
        a, b = ra[eid], rb[eid]
        if a["delivery"] == "silent" and b["delivery"] == "silent":
            continue

        def cell(r):
            note = ", ".join(n for n in r["profile_notes"] if not n.startswith("watch")) if r["profile_notes"] else ""
            return DL[r["delivery"]] + (" ⭐" if r.get("watch") else "") + (f" ({note})" if note else "")
        lines.append(f"| {eid} | {a['link'].get('name', '')} {a['link'].get('ticker', '')} | "
                     f"{a['input'].get('designation', '')} | {a['verdict']} | {cell(a)} | {cell(b)} |")
    same = sum(1 for eid in ids if ra[eid]["delivery"] == "silent" and rb[eid]["delivery"] == "silent")
    lines += ["", f"나머지 {same}건은 두 프로필 모두 '기록만'(이미 알려짐·판정 보류·상장사 없음 등)입니다.", ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n-> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
