# -*- coding: utf-8 -*-
"""Rebuild data/coverage.json: was there Korean press coverage of each Korea-linked designation?

Input is the lead ledger CSV produced by the collection pipeline (not in this repo):
one row per Korea-linked listed-company designation, with the first Korean news date found by
Google News search in the window [designated - 3 days, designated + 45 days].

    python scripts/build_coverage.py path/to/FDA_ODD_LEAD_LEDGER.csv

archive_tier says how far a "not found" can be trusted. Google News archives thin out with age:
FULL (2025-) means "not found" means no coverage; PARTIAL (2021-2024) and SPARSE (-2020) do not.
"""
import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(src):
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
    out = {}
    for r in rows:
        out[r["key"]] = {
            "first_news": r["t3_kr_news"],
            "first_news_lag": int(r["kr_lag"]) if r["kr_lag"].lstrip("-").isdigit() else None,
            "first_news_title": r["t3_title"],
            "roundup": r["t3b_roundup"],
            "roundup_lag": int(r["roundup_lag"]) if r["roundup_lag"].lstrip("-").isdigit() else None,
            "archive_tier": r["archive_tier"],
        }
    lags = [v["first_news_lag"] for v in out.values() if v["first_news_lag"] is not None]
    meta = {"source": "Google News RSS search, Korean keywords, window [-3, +45] days",
            "checked": "2026-12-10", "news_lag_median_days": statistics.median(lags), "news_lag_n": len(lags)}
    (ROOT / "data" / "coverage.json").write_text(
        json.dumps({"meta": meta, "records": out}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(out)} records -> data/coverage.json (news lag median {meta['news_lag_median_days']}d, n={len(lags)})")


if __name__ == "__main__":
    main(sys.argv[1])
