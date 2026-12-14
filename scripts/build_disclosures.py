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
Ambiguous titles (FDA/투자판단 only) also store the first BODY_CHARS characters of the body.
Filings listed in data/rules.json "dart_unrelated" (checked against the body: another drug or
disease) stay in "items" but are not counted, so "first" is the first related filing.
"""
import html
import io
import json
import re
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
STRONG = ("희귀", "오펀", "orphan", "odd")   # 제목이 지정을 직접 언급 / title names the designation
BODY_CHARS = 1500                           # 애매한 공시는 본문 앞 1500자 저장 (500자면 투자 유의사항 문구에서 끝남) / ambiguous filings: first 1500 body chars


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


def body_head(key, rcept_no, n=BODY_CHARS):
    """First n characters of a filing body (document.xml), tags stripped. Same as agent search_dart."""
    raw = get("document.xml", {"rcept_no": rcept_no}, key)
    if not raw.startswith(b"PK"):
        raise RuntimeError(f"document.xml is not a zip: {raw[:80]!r}")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        text = z.read(z.namelist()[0]).decode("utf-8", "ignore")
    text = re.sub(r"(?is)<(style|script)\b.*?</\1\s*>", " ", text)   # CSS/JS before the body text
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()[:n]


def add_bodies(hits, key):
    """Ambiguous titles (FDA/투자판단 only) get body_head so the agent can judge them in replay too."""
    for h in hits:
        if any(k in h["title"].lower() for k in STRONG):
            continue
        try:
            h["body_head"] = body_head(key, h["rcept_no"])
        except Exception as err:
            h["body_head"], h["body_error"] = "", type(err).__name__
        time.sleep(SLEEP)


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
    unrelated = rules.get("dart_unrelated", {})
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
        add_bodies(hits, key)
        for h in hits:   # rules.json dart_unrelated: filings a person checked are about something else
            if h["rcept_no"] in unrelated:
                h["unrelated"] = unrelated[h["rcept_no"]]["why"]
        related = [h for h in hits if "unrelated" not in h]
        out[rec["key"]] = {"checked": True, "first": related[0] if related else None, "count": len(related),
                           "unrelated": len(hits) - len(related), "items": hits}
        print(f"{rec['designated']} {m['ticker']} {m['name']}: {len(related)}건"
              + (f" ({related[0]['date']})" if related else "")
              + (f", 무관 {len(hits) - len(related)}건 제외" if len(hits) > len(related) else ""))
    meta = {"source": "DART OpenAPI list.json, title keywords " + "/".join(KEYWORDS)
                      + f"; ambiguous titles carry body_head (document.xml, first {BODY_CHARS} chars)"
                      + "; filings in rules.json dart_unrelated are kept in items but not counted",
            "window_days": [-WIN_BEFORE, WIN_AFTER], "checked": date.today().isoformat(),
            "tickers_without_corp_code": sorted(set(missing))}
    (ROOT / "data" / "disclosure.json").write_text(
        json.dumps({"meta": meta, "records": out}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(out)} records -> data/disclosure.json")


if __name__ == "__main__":
    main()
