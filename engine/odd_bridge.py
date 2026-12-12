# -*- coding: utf-8 -*-
"""ODD Bridge engine, two steps.

Step 1  match():  FDA orphan drug designation record -> Korean listed company
  SPONSOR_KR    the sponsor itself is a Korean listed company
  LICENSED_OUT  sponsor is foreign, but the substance was licensed out by a Korean company
  KR_UNLISTED   Korean company, not listed (nothing to buy)
  KR_UNMAPPED   sponsor country is Korea but the company is not in the rule table
  NOT_KR        no Korean link found

Step 2  signal(): is the designation already known in Korea?
  BUY_SIGNAL    listed target, no Korean news (reliable news index) and no DART disclosure
  ALREADY_KNOWN Korean press covered it (the market already knows)
  HOLD          no coverage found, but the news archive for that year is too thin to trust
  UNCHECKED     listed target, Korean coverage not checked yet
  NO_TARGET     nothing listed to buy

Rules live in data/rules.json and are shared with web/engine.js. Both engines return the same
codes; trace entries are [code, params] so the web page can show them in Korean or English.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "data" / "rules.json"
COVERAGE_PATH = ROOT / "data" / "coverage.json"
CONF = {"확인": "CONFIRMED", "추정": "LIKELY"}


class InvalidInput(ValueError):
    code = "INVALID_INPUT"


def load_rules(path=RULES_PATH):
    rules = json.loads(Path(path).read_text(encoding="utf-8"))
    rules["_legal"] = re.compile(rules["legal_suffix_regex"], re.I)
    return rules


def load_coverage(path=COVERAGE_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))["records"]


def bare(s, rules):
    """'Hanmi Pharmaceutical Co., Ltd.' and 'Hanmi Pharmaceutical Company, Ltd.'
    both become 'hanmipharmaceutical'. Only legal suffixes and punctuation go;
    industry words stay so 'Cure Therapeutics' does not collapse to 'cure'."""
    return re.sub(r"[^0-9a-z]+", "", rules["_legal"].sub(" ", str(s or "").lower()))


def _result(link, trace, **kw):
    out = {"link": link, "ticker": "", "name": "", "name_en": "", "confidence": "",
           "matched_on": "", "note": "", "note_en": "",
           "parent_ticker": "", "parent_name": "", "parent_name_en": "", "trace": trace}
    out.update(kw)
    return out


def match(record, rules):
    """record: {"sponsor", "country", "generic_name", "trade_name"} -> result dict."""
    sponsor = str(record.get("sponsor") or "").strip()
    generic = str(record.get("generic_name") or "").strip()
    trade = str(record.get("trade_name") or "").strip()
    country = str(record.get("country") or "").strip()
    if not sponsor and not generic and not trade:
        raise InvalidInput("지정권자(sponsor) 또는 물질명(generic name) 중 하나는 필요합니다.")

    b = bare(sponsor, rules)
    trace = [["NORMALIZE", {"raw": sponsor, "bare": b}]]

    hit = rules["sponsor_kr"].get(b) if b else None
    if hit:
        trace.append(["SPONSOR_HIT", {}])
        out = _result("SPONSOR_KR", trace, ticker=hit["ticker"], name=hit["name"], name_en=hit["name_en"],
                      confidence="CONFIRMED", matched_on=f"sponsor '{b}'")
        parent = rules["parent"].get(hit["ticker"])
        if parent:
            out.update(parent_ticker=parent["ticker"], parent_name=parent["name"], parent_name_en=parent["name_en"],
                       note=parent["why"], note_en=parent["why_en"])
            trace.append(["PARENT", {"ticker": parent["ticker"], "name": parent["name"], "name_en": parent["name_en"]}])
        return out
    trace.append(["SPONSOR_MISS", {}])

    if b and b in rules["kr_unlisted"]:
        u = rules["kr_unlisted"][b]
        trace.append(["UNLISTED_HIT", {}])
        return _result("KR_UNLISTED", trace, name=u["name"], name_en=u["name_en"],
                       confidence="CONFIRMED", matched_on=f"sponsor '{b}'")
    trace.append(["UNLISTED_MISS", {}])

    hay = f"{generic} {trade}".lower()
    for lic in rules["licensed_out"]:
        if lic["token"] in hay:
            trace.append(["LICENSE_HIT", {"token": lic["token"]}])
            return _result("LICENSED_OUT", trace, ticker=lic["ticker"], name=lic["name"], name_en=lic["name_en"],
                           confidence=CONF.get(lic["confidence"], "LIKELY"), matched_on=f"substance '{lic['token']}'",
                           note=lic["why"], note_en=lic["why_en"])
    trace.append(["LICENSE_MISS", {}])

    if "korea" in country.lower():
        trace.append(["COUNTRY_KR", {"country": country}])
        return _result("KR_UNMAPPED", trace, name=sponsor[:60], name_en=sponsor[:60],
                       confidence="UNRESOLVED", matched_on=f"country {country}")
    trace.append(["COUNTRY_OTHER", {"country": country}])
    return _result("NOT_KR", trace)


def signal(m, cov, disc=None):
    """m: match() result.
    cov:  Korean news check for the record (data/coverage.json), None if not checked.
          {"first_news", "first_news_lag", "roundup", "roundup_lag", "archive_tier"}
    disc: DART disclosure check (data/disclosure.json), None if not checked.
          {"checked": True, "first": {"date", "lag", "title", ...} or None}"""
    if not m["ticker"]:
        return {"signal": "NO_TARGET", "trace": [["SIG_NO_TARGET", {"link": m["link"]}]]}
    if disc and disc.get("first"):
        f = disc["first"]
        return {"signal": "ALREADY_KNOWN",
                "trace": [["SIG_DISCLOSURE", {"date": f["date"], "lag": f.get("lag"), "title": f.get("title", "")}]]}
    if not cov:
        return {"signal": "UNCHECKED", "trace": [["SIG_UNCHECKED", {}]]}
    if cov.get("first_news"):
        return {"signal": "ALREADY_KNOWN",
                "trace": [["SIG_NEWS", {"date": cov["first_news"], "lag": cov.get("first_news_lag")}]]}
    if cov.get("archive_tier") == "FULL":
        tr = [["SIG_QUIET", {}], ["SIG_DISC_NONE" if disc else "SIG_DISC_UNCHECKED", {}]]
        if cov.get("roundup"):
            tr.append(["SIG_ROUNDUP", {"date": cov["roundup"], "lag": cov.get("roundup_lag")}])
        if m["link"] == "LICENSED_OUT":
            tr.append(["SIG_INDIRECT", {}])
        return {"signal": "BUY_SIGNAL", "trace": tr}
    return {"signal": "HOLD", "trace": [["SIG_THIN_INDEX", {"tier": cov.get("archive_tier", "")}]]}


def baseline_country_filter(record):
    """Comparison baseline: what a plain 'Sponsor Country == Korea' filter sees."""
    return "korea" in str(record.get("country") or "").lower()


if __name__ == "__main__":
    import sys
    args = sys.argv[1:] + ["", "", ""]
    res = match({"sponsor": args[0], "country": args[1], "generic_name": args[2]}, load_rules())
    print(json.dumps(res, ensure_ascii=False, indent=1))
