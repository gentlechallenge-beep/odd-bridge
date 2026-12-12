# -*- coding: utf-8 -*-
"""ODD Bridge agent entry point.  /  에이전트 실행.

  python agent/run.py --replay tests/eval_samples.json            # 20 recorded events, Claude
  python agent/run.py --replay tests/eval_samples.json --offline  # same, scripted stand-in (no LLM, no key)
  python agent/run.py --profile profile.json --watch              # operations: new designations in data/feed.json
  python agent/run.py --profile profile.json --watch --loop       # ... every day at profile.alert_time

Claude needs ANTHROPIC_API_KEY (or `ant auth login`). LangSmith tracing is on when
LANGSMITH_TRACING=true (or LANGCHAIN_TRACING_V2=true) and LANGSMITH_API_KEY / LANGCHAIN_API_KEY are set;
the project is LANGSMITH_PROJECT / LANGCHAIN_PROJECT (default odd-bridge). Each run's trace URL is
printed and appended to runs/trace_index.md.

Replay writes a fresh ledger per profile (runs/replay/ledger-<profile>.jsonl) and lists the events
where the agent's verdict differs from the rule engine's on the same evidence.
"""
import argparse
import json
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))
import ledger  # noqa: E402
import profile as prof  # noqa: E402
import tools as T  # noqa: E402

RUNS = ROOT / "runs"
TRACE_INDEX = RUNS / "trace_index.md"


def load_env():
    """Read KEY=VALUE lines from a git-ignored .env without printing anything."""
    import os
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def replay_events(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for s in data["samples"]:
        out.append({"event_id": f"replay:{s['id']}", "key": s.get("source_key", ""),
                    "designated": s.get("designated", ""), "designation": s.get("designation", ""),
                    **s["input"], "coverage": s.get("coverage"), "sample_id": s["id"]})
    return out


def append_trace_index(run_id, mode, profile_name, result, url, model_name):
    new = not TRACE_INDEX.exists()
    TRACE_INDEX.parent.mkdir(parents=True, exist_ok=True)
    with TRACE_INDEX.open("a", encoding="utf-8") as f:
        if new:
            f.write("# Trace index / 실행 기록 색인\n\n| run_id | 시각 | 모드 | 프로필 | 모델 | 결과 | trace |\n"
                    "|---|---|---|---|---|---|---|\n")
        f.write(f"| {run_id} | {ledger.now_iso()} | {mode} | {profile_name} | {model_name} | {result} | "
                f"{url or '(tracing off)'} |\n")


def summarize(ledger_path, run_id):
    rows = [r for r in ledger.verdict_rows(ledger_path) if r.get("run_id") == run_id]
    print(f"\n{'event':14} {'link':13} {'ticker':7} {'verdict':14} {'rule':14} {'action':18} delivery")
    for r in rows:
        print(f"{r['event_id'][-14:]:14} {r['link']['link']:13} {r['link'].get('ticker', ''):7} {r['verdict']:14} "
              f"{r['rule_verdict']:14} {r['action']:18} {r['delivery']}{' *' if r.get('watch') else ''}")
    diffs = [r for r in rows if r["differs_from_rule"]]
    print(f"\n규칙 엔진과 다른 판정 / differs from the rule engine: {len(diffs)}")
    for r in diffs:
        print(f"  {r['event_id']}: rule {r['rule_verdict']} -> agent {r['verdict']} | {r['agent_reason']}")
    unverified = [r for r in rows if any(n.startswith("agent_ticker_unverified") for n in r["notes"])]
    for r in unverified:
        print(f"  (기록만) {r['event_id']}: {r['notes']} | {r['agent_reason']}")
    return rows, diffs


def run_once(args, events, mode, ledger_path, model, model_name):
    import orchestrator as O
    profile = prof.load(args.profile)
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{mode}-{profile['name']}"
    session = T.Session(mode, events, ledger_path=ledger_path, profile=profile, run_id=run_id,
                        today=date.fromisoformat(args.today) if args.today else None)
    t0 = time.time()
    res = O.run(session, model)
    secs = time.time() - t0
    result = "SILENT" if res["silent"] else f"{len(events)} events"
    print(f"[{run_id}] {result} | tool calls {len(res['tool_calls'])} | {secs:.1f}s | model {model_name}")
    if res["missed"]:
        print(f"  safety net wrote {len(res['missed'])} events the agent skipped: {res['missed']}")
    print(f"  trace: {res['trace_url'] or '(tracing off: set LANGSMITH_TRACING=true and an API key)'}")
    if not args.offline:                      # the index lists model runs only
        append_trace_index(run_id, mode, profile["name"], result, res["trace_url"], model_name)
    if not res["silent"]:
        print("\n" + res["text"].strip())
    rows, diffs = summarize(ledger_path, run_id)
    return session, res, rows, diffs, run_id


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--replay", help="eval samples JSON to replay as events")
    ap.add_argument("--watch", action="store_true", help="operations: diff data/feed.json against the last snapshot")
    ap.add_argument("--loop", action="store_true", help="with --watch: run every day at profile.alert_time")
    ap.add_argument("--profile", default=str(ROOT / "profile.json"))
    ap.add_argument("--offline", action="store_true", help="scripted stand-in model instead of Claude (no LLM)")
    ap.add_argument("--model", default=None, help="Claude model id (default claude-opus-5-5 or ODD_MODEL)")
    ap.add_argument("--ledger", help="ledger path (default: replay runs/replay/ledger-<profile>.jsonl, watch runs/ledger.jsonl)")
    ap.add_argument("--keep-ledger", action="store_true", help="replay: keep the existing replay ledger (shows dedupe)")
    ap.add_argument("--notify", action="store_true", help="send awaiting_approval alerts (watch does this by default)")
    ap.add_argument("--today", help="override today's date YYYY-MM-DD (bounds the news window)")
    ap.add_argument("--only", help="replay: comma-separated sample ids, e.g. S09,S08,S03")
    args = ap.parse_args(argv)
    if not args.replay and not args.watch:
        ap.error("use --replay FILE or --watch")
    load_env()
    import orchestrator as O
    if args.offline:
        model, model_name = O.scripted_model(), "scripted (offline, no LLM)"
    else:
        name = args.model or O.MODEL
        model, model_name = O.make_model(name), name
    profile = prof.load(args.profile)

    if args.replay:
        lp = Path(args.ledger) if args.ledger else RUNS / "replay" / f"ledger-{profile['name']}.jsonl"
        if lp.exists() and not args.keep_ledger:
            lp.unlink()
        events = replay_events(args.replay)
        if args.only:
            keep = set(args.only.split(","))
            events = [e for e in events if e["sample_id"] in keep]
        session, res, rows, diffs, run_id = run_once(args, events, "replay", lp, model, model_name)
        if args.notify:
            import approval
            replay_profile = {k: v for k, v in prof.load(args.profile).items() if k != "_path"}
            approval.notify_pending(lp, replay_profile)      # replay never edits the profile file
        return 0

    import approval
    lp = Path(args.ledger) if args.ledger else ledger.DEFAULT
    while True:
        events, snap = T.live_events()
        if snap["baseline"]:
            T.SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
            T.SNAPSHOT.write_text(json.dumps({"saved": ledger.now_iso(), "keys": snap["keys"]}), encoding="utf-8")
            print(f"baseline saved: {len(snap['keys'])} designations in data/feed.json; later runs report new ones")
        else:
            run_once(args, events, "watch", lp, model, model_name)
            T.SNAPSHOT.write_text(json.dumps({"saved": ledger.now_iso(), "keys": snap["keys"]}), encoding="utf-8")
            approval.notify_pending(lp, prof.load(args.profile))
        if not args.loop:
            return 0
        hh, mm = (int(x) for x in prof.load(args.profile)["alert_time"].split(":"))
        now = datetime.now()
        nxt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if nxt <= now:
            nxt += timedelta(days=1)
        print(f"next run {nxt:%Y-%m-%d %H:%M}")
        time.sleep((nxt - now).total_seconds())


if __name__ == "__main__":
    sys.exit(main())
