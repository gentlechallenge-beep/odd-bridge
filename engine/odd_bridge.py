# -*- coding: utf-8 -*-
"""ODD Bridge engine: FDA orphan drug designation record -> Korean listed company.

Rules live in data/rules.json and are shared with the web engine (web/engine.js),
so the browser demo and the evaluation script give the same answer.

Link types (kept separate on purpose):
  SPONSOR_KR    the sponsor itself is a Korean listed company
  LICENSED_OUT  sponsor is foreign, but the substance was licensed out by a Korean company
  KR_UNLISTED   Korean company, not listed (nothing to buy)
  KR_UNMAPPED   sponsor country is Korea but the company is not in the rule table
  NOT_KR        no Korean link found
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "data" / "rules.json"


class InvalidInput(ValueError):
    pass


def load_rules(path=RULES_PATH):
    rules = json.loads(Path(path).read_text(encoding="utf-8"))
    rules["_legal"] = re.compile(rules["legal_suffix_regex"], re.I)
    return rules


def bare(s, rules):
    """'Hanmi Pharmaceutical Co., Ltd.' and 'Hanmi Pharmaceutical Company, Ltd.'
    both become 'hanmipharmaceutical'. Only legal suffixes and punctuation go;
    industry words stay so 'Cure Therapeutics' does not collapse to 'cure'."""
    return re.sub(r"[^0-9a-z]+", "", rules["_legal"].sub(" ", str(s or "").lower()))


def match(record, rules):
    """record: {"sponsor", "country", "generic_name", "trade_name"} -> result dict."""
    sponsor = str(record.get("sponsor") or "").strip()
    generic = str(record.get("generic_name") or "").strip()
    trade = str(record.get("trade_name") or "").strip()
    country = str(record.get("country") or "").strip()
    if not sponsor and not generic and not trade:
        raise InvalidInput("지정권자(sponsor) 또는 물질명(generic name) 중 하나는 필요합니다.")

    b = bare(sponsor, rules)
    trace = [f"1. 사명 정규화: '{sponsor}' -> '{b}'"]

    hit = rules["sponsor_kr"].get(b) if b else None
    if hit:
        trace.append("2. 상장사 사명표 일치 -> SPONSOR_KR")
        out = _result("SPONSOR_KR", hit["ticker"], hit["name"], "확인", f"사명 '{b}'", "", trace)
        parent = rules["parent"].get(hit["ticker"])
        if parent:
            out["parent_ticker"], out["parent_name"] = parent["ticker"], parent["name"]
            out["note"] = parent["why"]
            trace.append(f"3. 비상장/자회사 -> 상장 모회사 {parent['name']}({parent['ticker']}) 연결")
        return out
    trace.append("2. 상장사 사명표: 일치 없음")

    if b and b in rules["kr_unlisted"]:
        trace.append("3. 비상장 한국 기업표 일치 -> KR_UNLISTED")
        return _result("KR_UNLISTED", "", rules["kr_unlisted"][b], "확인", f"사명 '{b}'",
                       "상장사가 아니다 - 매수 대상 없음", trace)
    trace.append("3. 비상장 한국 기업표: 일치 없음")

    hay = f"{generic} {trade}".lower()
    for lic in rules["licensed_out"]:
        if lic["token"] in hay:
            trace.append(f"4. 물질명에 기술이전 물질 '{lic['token']}' 포함 -> LICENSED_OUT")
            return _result("LICENSED_OUT", lic["ticker"], lic["name"], lic["confidence"],
                           f"물질 '{lic['token']}'",
                           f"지정권자는 {sponsor[:40]} ({country or '국적 미상'}). {lic['why']}", trace)
    trace.append("4. 기술이전 물질표: 일치 없음")

    if "korea" in country.lower():
        trace.append("5. 국적이 한국 -> KR_UNMAPPED (수동 확인 대상)")
        return _result("KR_UNMAPPED", "", sponsor[:60], "미해결", f"국적 {country}",
                       "한국 기업이지만 상장 여부 미확인 - 수동 확인 대상", trace)
    trace.append("5. 국적 한국 아님 -> 연결 없음")
    return _result("NOT_KR", "", "", "", "", "한국 상장사와의 연결을 찾지 못했다", trace)


def baseline_country_filter(record):
    """Comparison baseline: what a plain 'Sponsor Country == Korea' filter sees."""
    return "korea" in str(record.get("country") or "").lower()


def _result(link, ticker, name, confidence, matched_on, note, trace):
    return {"link": link, "ticker": ticker, "name": name, "confidence": confidence,
            "matched_on": matched_on, "note": note, "parent_ticker": "", "parent_name": "",
            "trace": trace}


if __name__ == "__main__":
    import sys
    r = load_rules()
    args = sys.argv[1:] + ["", "", ""]
    print(json.dumps(match({"sponsor": args[0], "country": args[1], "generic_name": args[2]}, r),
                     ensure_ascii=False, indent=1))
