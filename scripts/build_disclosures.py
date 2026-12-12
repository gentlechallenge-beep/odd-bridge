# -*- coding: utf-8 -*-
"""Rebuild data/disclosure.json: did the Korean company file a DART disclosure about the designation?

Run this on your own machine. The DART key is read from the DART_API_KEY environment variable
or from a .env file in the repository root (listed in .gitignore). The key is never printed or
written anywhere; only the public disclosure list goes into data/disclosure.json.

    # Windows (cmd)          set DART_API_KEY=your_key
    # macOS / Linux          export DART_API_KEY=your_key
    python scripts/build_disclosures.py

For every Korea-linked listed-company designation it lists the company's DART filings (and the
listed parent's, if any) from designation - 3 days to + 45 days, the same window as the news
check, and keeps filings whose title mentions the designation (KEYWORDS).
"""
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import odd_bridge  # noqa: E402

API = "https://opendart.fss.or.kr/api"
WIN_BEFORE, WIN_AFTER = 3, 45
KEYWORDS = ("희귀", "오펀", "orphan", "odd", "fda", "투자판단")  # 운영 알림(fda_odd_signal.py)과 같은 기준: 넓게 잡는다
SLEEP = 0.3


def read_key():
    key = os.environ.get("DART_API_KEY", "").strip()
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("DART_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("DART_API_KEY 가 없습니다. 환경변수나 .env 파일에 넣어 주세요. / DART_API_KEY is not set.")
    return key


def get(path, params, key):
    q = urllib.parse.urlencode({"crtfc_key": key, **params})
    with urllib.request.urlopen(f"{API}/{path}?{q}", timeout=60) as r:
        return r.read()


def corp_codes(key):
    """stock_code -> corp_code from DART's corpCode.xml (a zip)."""
    raw = get("corpCode.xml", {}, key)
    if not raw.startswith(b"PK"):
        sys.exit(f"corpCode.xml 응답이 zip이 아닙니다 / not a zip: {raw[:120]!r}")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        root = ET.fromstring(z.read(z.namelist()[0]))
    return {(e.findtext("stock_code") or "").strip(): e.findtext("corp_code")
            for e in root.iter("list") if (e.findtext("stock_code") or "").strip()}


def pick(filings, designated):
    """Filings whose title mentions the designation, earliest first, with lag in days."""
    d0 = date.fromisoformat(designated)
    hits = []
    for f in filings:
        title = f.get("report_nm", "")
        if any(k in title.lower() for k in KEYWORDS):
            dt = f["rcept_dt"]
            day = date(int(dt[:4]), int(dt[4:6]), int(dt[6:8]))
            hits.append({"date": day.isoformat(), "lag": (day - d0).days, "title": title.strip(),
                         "rcept_no": f.get("rcept_no", ""), "corp_name": f.get("corp_name", "")})
    return sorted(hits, key=lambda h: h["date"])


def filings(corp_code, designated, key):
    d0 = date.fromisoformat(designated)
    params = {"corp_code": corp_code, "bgn_de": (d0 - timedelta(days=WIN_BEFORE)).strftime("%Y%m%d"),
              "end_de": (d0 + timedelta(days=WIN_AFTER)).strftime("%Y%m%d"), "page_count": 100}
    data = json.loads(get("list.json", params, key))
    if data.get("status") == "013":          # no filings in the window
        return []
    if data.get("status") != "000":
        raise RuntimeError(f"DART status {data.get('status')}: {data.get('message')}")
    return data.get("list", [])


def main():
    key = read_key()
    rules = odd_bridge.load_rules()
    feed = json.loads((ROOT / "data" / "feed.json").read_text(encoding="utf-8"))["records"]
    codes = corp_codes(key)
    out, missing = {}, []
    for rec in feed:
        m = odd_bridge.match(rec, rules)
        if not m["ticker"]:
            continue
        tickers = [m["ticker"]] + ([m["parent_ticker"]] if m["parent_ticker"] else [])
        hits = []
        for tk in tickers:
            cc = codes.get(tk)
            if not cc:
                missing.append(tk)
                continue
            hits += pick(filings(cc, rec["designated"], key), rec["designated"])
            time.sleep(SLEEP)
        hits.sort(key=lambda h: h["date"])
        out[rec["key"]] = {"checked": True, "first": hits[0] if hits else None, "count": len(hits)}
        print(f"{rec['designated']} {m['ticker']} {m['name']}: {len(hits)}건" + (f" ({hits[0]['date']})" if hits else ""))
    meta = {"source": "DART OpenAPI list.json, title keywords " + "/".join(KEYWORDS),
            "window_days": [-WIN_BEFORE, WIN_AFTER], "checked": date.today().isoformat(),
            "tickers_without_corp_code": sorted(set(missing))}
    (ROOT / "data" / "disclosure.json").write_text(
        json.dumps({"meta": meta, "records": out}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(out)} records -> data/disclosure.json")


if __name__ == "__main__":
    main()
