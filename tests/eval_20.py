# -*- coding: utf-8 -*-
"""Run the 20-sample evaluation set.  /  20건 평가셋 실행.

    python tests/eval_20.py              # 한국어 표 + 요약
    python tests/eval_20.py --lang en    # English table + summary
    python tests/eval_20.py --json       # summary JSON only

A sample passes when both steps are right: (1) Korean listed-company link (link, ticker, parent)
and (2) the signal (BUY_SIGNAL / ALREADY_KNOWN / HOLD / UNCHECKED / NO_TARGET).
Writes tests/eval_report.json. The engine is rule-based, with no network calls and no randomness;
every sample runs 3 times to check that the output is the same.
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
TXT = {
    "ko": {
        "head": "{:4} {:4} {:10} {:>22} {:>22} {:>14}  지정권자",
        "cols": ("ID", "결과", "유형", "기대(연결)", "실제(연결)", "신호"),
        "pass": "성공", "fail": "실패",
        "l1": "성공 {passed} / 실패 {failed} (정확도 {acc:.0%})  실패 ID: {ids}",
        "l2": "1단계 한국 연관 탐지   ODD Bridge {a}  vs  국적 필터 {b}",
        "l3": "1단계 상장사 종목코드   ODD Bridge {a}  vs  국적 필터 {b}",
        "l4": "2단계 매수 신호 판정 일치 {a}  |  찾은 매수 신호 {n}건: {names}",
        "l5": "해외 기업 오탐 {fp}  |  빈 입력 오류 처리 {inv}",
        "l6": "재현성 {det}  |  웹 엔진 일치 {par}  |  DART 공시 {dart}",
        "l7": "실행 시간 총 {t} ms, 건당 평균 {m} ms (p95 {p} ms)",
        "l8": "상세: tests/eval_report.json",
        "cat": "category",
    },
    "en": {
        "head": "{:4} {:4} {:18} {:>22} {:>22} {:>14}  Sponsor",
        "cols": ("ID", "Res", "Type", "Expected link", "Got link", "Signal"),
        "pass": "PASS", "fail": "FAIL",
        "l1": "Passed {passed} / failed {failed} (accuracy {acc:.0%})  failed IDs: {ids}",
        "l2": "Step 1 Korea-link recall     ODD Bridge {a}  vs  country filter {b}",
        "l3": "Step 1 listed ticker         ODD Bridge {a}  vs  country filter {b}",
        "l4": "Step 2 signal agreement {a}  |  buy signals found {n}: {names}",
        "l5": "False positives on foreign companies {fp}  |  empty input handled {inv}",
        "l6": "Determinism {det}  |  web engine parity {par}  |  DART disclosures {dart}",
        "l7": "Time total {t} ms, mean per sample {m} ms (p95 {p} ms)",
        "l8": "Details: tests/eval_report.json",
        "cat": "category_en",
    },
}


def run_one(sample, rules):
    try:
        m = odd_bridge.match(sample["input"], rules)
        g = odd_bridge.signal(m, sample.get("coverage"), sample.get("disclosure"))
        return {"link": m["link"], "ticker": m["ticker"], "parent_ticker": m["parent_ticker"],
                "signal": g["signal"], "name": m["name"], "name_en": m["name_en"]}
    except odd_bridge.InvalidInput:
        return {"link": "INVALID_INPUT", "ticker": "", "parent_ticker": "", "signal": "INVALID_INPUT",
                "name": "", "name_en": ""}


def baseline(sample, rules):
    """Country filter + the same company-name table. No substance matching, no coverage check."""
    rec = sample["input"]
    if not (rec["sponsor"] or rec["generic_name"]) or not odd_bridge.baseline_country_filter(rec):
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
    lang = "en" if "--lang" in sys.argv and sys.argv[sys.argv.index("--lang") + 1:][:1] == ["en"] else "ko"
    T = TXT[lang]
    rules = odd_bridge.load_rules()
    samples = json.loads((ROOT / "tests" / "eval_samples.json").read_text(encoding="utf-8"))["samples"]
    disc_path = ROOT / "data" / "disclosure.json"
    disc = json.loads(disc_path.read_text(encoding="utf-8"))["records"] if disc_path.exists() else None
    for s in samples:
        s["disclosure"] = disc.get(s["source_key"]) if disc else None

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
        link_ok = (got["link"] == exp["link"] and got["ticker"] == exp.get("ticker", "")
                   and got["parent_ticker"] == exp.get("parent_ticker", ""))
        sig_ok = got["signal"] == exp["signal"]
        rows.append({"id": s["id"], "category": s["category"], "category_en": s["category_en"],
                     "sponsor": s["input"]["sponsor"], "expected": exp, "got": got,
                     "link_ok": link_ok, "signal_ok": sig_ok, "pass": link_ok and sig_ok,
                     "baseline": baseline(s, rules)})
    total_ms = (time.perf_counter() - t0) * 1000

    kr = [r for r in rows if r["expected"]["korea_related"]]
    with_ticker = [r for r in rows if r["expected"].get("ticker")]
    non_kr = [r for r in rows if not r["expected"]["korea_related"] and r["expected"]["link"] != "INVALID_INPUT"]
    detected = lambda link: link not in ("NOT_KR", "INVALID_INPUT")
    buys = [r for r in rows if r["got"]["signal"] == "BUY_SIGNAL"]

    web = web_engine_results()
    keys = ("link", "ticker", "parent_ticker", "signal")
    parity = None if web is None else sum(web.get(r["id"]) == {k: r["got"][k] for k in keys} for r in rows)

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
        "signal_agreement": f"{sum(r['signal_ok'] for r in rows)}/{len(rows)}",
        "buy_signals": [{"id": r["id"], "ticker": r["got"]["ticker"], "name": r["got"]["name"],
                         "name_en": r["got"]["name_en"]} for r in buys],
        "false_positive_on_foreign": f"{sum(detected(r['got']['link']) for r in non_kr)}/{len(non_kr)}",
        "invalid_input_handled": all(r["pass"] for r in rows if r["expected"]["link"] == "INVALID_INPUT"),
        "deterministic_runs": f"{stable}/{len(rows)}",
        "dart_disclosures": "used" if disc is not None else "not checked (run scripts/build_disclosures.py)",
        "web_engine_parity": "skipped (node not found)" if parity is None else f"{parity}/{len(rows)}",
        "time_total_ms": round(total_ms, 2),
        "time_per_sample_ms": {"mean": round(statistics.mean(latencies), 4),
                               "p95": round(sorted(latencies)[int(len(latencies) * 0.95) - 1], 4)},
        "failed_ids": [r["id"] for r in rows if not r["pass"]],
    }
    (ROOT / "tests" / "eval_report.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")

    if "--json" in sys.argv:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print(T["head"].format(*T["cols"]))
        for r in rows:
            e = f"{r['expected']['link']} {r['expected'].get('ticker', '')}".strip()
            g = f"{r['got']['link']} {r['got']['ticker']}".strip()
            print(T["head"].replace("  지정권자", "  {}").replace("  Sponsor", "  {}").format(
                r["id"], T["pass"] if r["pass"] else T["fail"], r[T["cat"]], e, g, r["got"]["signal"], r["sponsor"][:30]))
        s = summary
        nm = "name_en" if lang == "en" else "name"
        print()
        print(T["l1"].format(passed=s["passed"], failed=s["failed"], acc=s["accuracy"], ids=", ".join(s["failed_ids"]) or "-"))
        print(T["l2"].format(a=s["korea_link_recall"]["odd_bridge"], b=s["korea_link_recall"]["country_filter"]))
        print(T["l3"].format(a=s["listed_ticker_accuracy"]["odd_bridge"], b=s["listed_ticker_accuracy"]["country_filter"]))
        print(T["l4"].format(a=s["signal_agreement"], n=len(s["buy_signals"]),
                             names=", ".join(f"{b[nm]} {b['ticker']}" for b in s["buy_signals"]) or "-"))
        print(T["l5"].format(fp=s["false_positive_on_foreign"], inv="OK" if s["invalid_input_handled"] else "FAIL"))
        print(T["l6"].format(det=s["deterministic_runs"], par=s["web_engine_parity"],
                             dart=("반영" if lang == "ko" else "used") if disc is not None else ("미확인" if lang == "ko" else "not checked")))
        print(T["l7"].format(t=s["time_total_ms"], m=s["time_per_sample_ms"]["mean"], p=s["time_per_sample_ms"]["p95"]))
        print(T["l8"])
    return 0 if summary["accuracy"] >= 0.9 else 1


if __name__ == "__main__":
    sys.exit(main())
