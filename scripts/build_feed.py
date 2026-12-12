# -*- coding: utf-8 -*-
"""Rebuild data/feed.json from a public FDA OOPD export.

Source: https://www.accessdata.fda.gov/scripts/opdlisting/oopd/ (search form, Output_Format=Excel,
1983-01-01 to today, saved as CSV). The repo ships the result, so this is only needed to refresh data.

    python scripts/build_feed.py path/to/oopd_export.csv

Keeps every designation from the feed year (default 2026) plus every older record that has a
Korean link, so the demo shows one full year and the whole Korean history.
"""
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import odd_bridge  # noqa: E402


def iso(d):
    try:
        return datetime.strptime(d.strip(), "%m/%d/%Y").strftime("%Y-%m-%d")
    except ValueError:
        return ""


def main(src, year="2026"):
    rules = odd_bridge.load_rules()
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
    seen, feed = set(), []
    for r in rows:
        rec = {
            "key": r["CF Grid Key"],
            "designated": iso(r["Date Designated"]),
            "generic_name": r["Generic Name"].strip(),
            "trade_name": r["Trade Name"].strip(),
            "designation": r["Orphan Designation"].strip(),
            "approval_status": r["FDA Orphan Approval Status"].strip(),
            "sponsor": r["Sponsor Company"].strip(),
            "country": r["Sponsor Country"].strip(),
        }
        if not rec["designated"] or rec["key"] in seen:
            continue
        linked = odd_bridge.match(rec, rules)["link"] != "NOT_KR"
        if rec["designated"].startswith(year) or linked:
            seen.add(rec["key"])
            feed.append(rec)
    feed.sort(key=lambda x: (x["designated"], x["key"]), reverse=True)
    out = {"source": "FDA Orphan Drug Designations and Approvals (OOPD), public export",
           "snapshot_date": max(x["designated"] for x in feed),
           "feed_year": year, "records": feed}
    (ROOT / "data" / "feed.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(feed)} records -> data/feed.json")


if __name__ == "__main__":
    main(*sys.argv[1:])
