# -*- coding: utf-8 -*-
"""Run the 20-sample evaluation set.

    python tests/eval_20.py            # prints a table and the summary
    python tests/eval_20.py --json     # prints only the summary JSON

Writes tests/eval_report.json. Same input -> same output: the engine is rule-based, has no
network calls and no randomness, and every sample is run 3 times to check that.
"""
import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import odd_bridge  # noqa: E402

REPEATS = 3


def run_one(sample, rules):
    try:
        r = odd_bridge.match(sample["input"], rules)
        return {"link": r["link"], "ticker": r["ticker"], "parent_ticker": r["parent_ticker"]}
    except odd_bridge.InvalidInput:
        return {"link": "INVALID_INPUT", "ticker": "", "parent_ticker": ""}


def baseline(sample, rules):
    """Country filter + the same company-name table. No substance matching."""
    rec = sample["input"]
    if not (rec["sponsor"] or rec["generic_name"]):
        return {"link": "NOT_KR", "ticker": ""}
    if not odd_bridge.baseline_country_filter(rec):
        return {"link": "NOT_KR", "ticker": ""}
    hit = rules["sponsor_kr"].get(odd_bridge.bare(rec["sponsor"], rules))
    return {"link": "KR", "ticker": hit["ticker"] if hit else ""}


def web_engine_results():
    node = shutil.which("node")
    if not node:
        return None
    p = subprocess.run([node, str(ROOT / "tests" / "parity.cjs")], capture_output=True, text=True, timeout=30)
    return json.loads(p.stdout) if p.returncode == 0 else None


def main():
    quiet = "--json" in sys.argv
    rules = odd_bridge.load_rules()
    samples = json.loads((ROOT / "tests" / "eval_samples.json").read_text(encoding="utf-8"))["samples"]

    t0 = time.perf_counter()
    rows, latencies, stable = [], [], 0
    for s in samples:
        outs = []
        for _ in range(REPEATS):
            t = time.perf_counter()
            outs.append(run_one(s, rules))
            latencies.append((time.perf_counter() - t) * 1000)
        got = outs[0]
        stable += all(o == got for o in outs)
        exp = s["expected"]
        ok = (got["link"] == exp["link"] and got["ticker"] == exp.get("ticker", "")
              and got["parent_ticker"] == exp.get("parent_ticker", ""))
        rows.append({"id": s["id"], "category": s["category"], "sponsor": s["input"]["sponsor"],
                     "expected": exp, "got": got, "pass": ok, "baseline": baseline(s, rules)})
    total_ms = (time.perf_counter() - t0) * 1000

    kr = [r for r in rows if r["expected"]["korea_related"]]
    with_ticker = [r for r in rows if r["expected"].get("ticker")]
    non_kr = [r for r in rows if not r["expected"]["korea_related"] and r["expected"]["link"] != "INVALID_INPUT"]
    detected = lambda link: link not in ("NOT_KR", "INVALID_INPUT")

    web = web_engine_results()
    parity = None if web is None else sum(
        web.get(r["id"]) == {k: r["got"][k] for k in ("link", "ticker", "parent_ticker")} for r in rows)

    summary = {
        "samples": len(rows),
        "passed": sum(r["pass"] for r in rows),
        "failed": sum(not r["pass"] for r in rows),
        "accuracy": round(sum(r["pass"] for r in rows) / len(rows), 3),
        "korea_link_recall": {"odd_bridge": f"{sum(detected(r['got']['link']) for r in kr)}/{len(kr)}",
                              "country_filter": f"{sum(r['baseline']['link'] == 'KR' for r in kr)}/{len(kr)}"},
        "listed_ticker_accuracy": {
            "odd_bridge": f"{sum(r['got']['ticker'] == r['expected']['ticker'] for r in with_ticker)}/{len(with_ticker)}",
            "country_filter": f"{sum(r['baseline']['ticker'] == r['expected']['ticker'] for r in with_ticker)}/{len(with_ticker)}"},
        "false_positive_on_foreign": f"{sum(detected(r['got']['link']) for r in non_kr)}/{len(non_kr)}",
        "invalid_input_handled": all(r["pass"] for r in rows if r["expected"]["link"] == "INVALID_INPUT"),
        "deterministic_runs": f"{stable}/{len(rows)} samples identical over {REPEATS} runs",
        "web_engine_parity": "node not found - skipped" if parity is None else f"{parity}/{len(rows)}",
        "time_total_ms": round(total_ms, 2),
        "time_per_sample_ms": {"mean": round(statistics.mean(latencies), 4),
                               "p95": round(sorted(latencies)[int(len(latencies) * 0.95) - 1], 4)},
        "failed_ids": [r["id"] for r in rows if not r["pass"]],
    }
    (ROOT / "tests" / "eval_report.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")

    if quiet:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print(f"{'ID':4} {'결과':4} {'유형':8} {'기대':>20} {'실제':>20}  지정권자")
        for r in rows:
            e = f"{r['expected']['link']} {r['expected'].get('ticker', '')}".strip()
            g = f"{r['got']['link']} {r['got']['ticker']}".strip()
            print(f"{r['id']:4} {'PASS' if r['pass'] else 'FAIL':4} {r['category']:8} {e:>20} {g:>20}  {r['sponsor'][:34]}")
        print()
        s = summary
        print(f"성공 {s['passed']} / 실패 {s['failed']} (정확도 {s['accuracy']:.0%})  실패 ID: {', '.join(s['failed_ids']) or '-'}")
        print(f"한국 연관 탐지  ODD Bridge {s['korea_link_recall']['odd_bridge']}  vs  국적 필터 {s['korea_link_recall']['country_filter']}")
        print(f"상장사 종목코드 ODD Bridge {s['listed_ticker_accuracy']['odd_bridge']}  vs  국적 필터 {s['listed_ticker_accuracy']['country_filter']}")
        print(f"해외 기업 오탐 {s['false_positive_on_foreign']}  |  빈 입력 오류 처리 {'OK' if s['invalid_input_handled'] else 'FAIL'}")
        print(f"재현성 {s['deterministic_runs']}  |  웹 엔진 일치 {s['web_engine_parity']}")
        print(f"실행 시간 총 {s['time_total_ms']} ms, 건당 평균 {s['time_per_sample_ms']['mean']} ms (p95 {s['time_per_sample_ms']['p95']} ms)")
        print("상세: tests/eval_report.json")
    return 0 if summary["accuracy"] >= 0.9 else 1


if __name__ == "__main__":
    sys.exit(main())
