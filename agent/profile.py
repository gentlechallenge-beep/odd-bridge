# -*- coding: utf-8 -*-
"""User profile: which verdicts become alerts for this person.  /  개인화 프로필.

profile.json
  name               label shown in reports
  watch_indications  indication words to put on top with a star (English or the Korean aliases below)
  min_market_cap     minimum market cap in 억원 (100M KRW); needs data/market_cap.json, see below
  exclude_themes     themes to keep out of alerts (keys of THEMES)
  alert_time         "HH:MM" local time for --watch --loop
  channel            "telegram" or "console"
  universe           tickers to follow; empty list = every Korean listed company
  seen               event_ids already alerted (no second alert)
  rejected           [{"event_id", "ticker", "at"}] added by the [이 건 제외] button

The filter only decides delivery. It never changes the verdict, and every event is
written to the ledger whatever the profile says.
"""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ROOT / "profile.json"
MARKET_CAP = ROOT / "data" / "market_cap.json"   # optional: {"asof", "unit": "억원", "caps": {ticker: value}}

THEMES = {
    "oncology": ["cancer", "carcinoma", "tumor", "tumour", "leukemia", "lymphoma", "myeloma", "sarcoma",
                 "glioma", "blastoma", "melanoma", "neoplasm", "malignan"],
    "neurology": ["palsy", "sclerosis", "alzheimer", "parkinson", "dystrophy", "ataxia", "epilep",
                  "huntington", "neuropathy"],
    "metabolic": ["fabry", "gaucher", "pompe", "wilson", "amyloidosis", "phenylketonuria", "lysosomal"],
    "liver": ["hepat", "liver", "biliary", "cholang"],
}
KO_ALIAS = {"췌장암": "pancreatic", "췌장": "pancrea", "간암": "hepatocellular", "폐암": "lung",
            "위암": "gastric", "백혈병": "leukemia", "담도암": "biliary", "섬유증": "fibrosis"}
ALERTABLE = {"buy_signal", "candidate"}
DEFAULTS = {"name": "default", "watch_indications": [], "min_market_cap": 0, "exclude_themes": [],
            "alert_time": "07:35", "channel": "console", "universe": [], "seen": [], "rejected": []}


def load(path=DEFAULT):
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return {**copy.deepcopy(DEFAULTS), **data, "_path": str(p)}


def save(profile):
    p = Path(profile["_path"])
    data = {k: v for k, v in profile.items() if not k.startswith("_")}
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _caps():
    if MARKET_CAP.exists():
        return json.loads(MARKET_CAP.read_text(encoding="utf-8")).get("caps", {})
    return {}


def _words(w):
    w = str(w).strip()
    return KO_ALIAS.get(w, w).lower()


def deliver(profile, event, verdict, ticker):
    """-> {"delivery": alert | folded | suppressed | silent, "watch": bool, "notes": [..]}"""
    if verdict not in ALERTABLE:
        return {"delivery": "silent", "watch": False, "notes": []}
    text = str(event.get("designation") or "").lower()
    notes = []
    rejected = profile.get("rejected") or []
    if any(r.get("event_id") == event["event_id"] for r in rejected):
        return {"delivery": "suppressed", "watch": False, "notes": ["rejected_event"]}
    if ticker and any(r.get("ticker") == ticker for r in rejected):
        return {"delivery": "suppressed", "watch": False, "notes": [f"rejected_ticker:{ticker}"]}
    if event["event_id"] in (profile.get("seen") or []):
        return {"delivery": "suppressed", "watch": False, "notes": ["seen"]}
    universe = profile.get("universe") or []
    if universe and ticker not in universe:
        return {"delivery": "suppressed", "watch": False, "notes": [f"outside_universe:{ticker}"]}
    for theme in profile.get("exclude_themes") or []:
        if any(k in text for k in THEMES.get(theme, [])):
            return {"delivery": "suppressed", "watch": False, "notes": [f"excluded_theme:{theme}"]}
    floor = float(profile.get("min_market_cap") or 0)
    if floor > 0:
        cap = _caps().get(ticker)
        if cap is None:
            notes.append("market_cap_unknown")          # no data: do not hide the alert, say so
        elif float(cap) < floor:
            return {"delivery": "suppressed", "watch": False, "notes": [f"below_market_cap:{cap}<{floor:g}"]}
    watch = [_words(w) for w in profile.get("watch_indications") or []]
    if watch:
        hit = [w for w in watch if w and w in text]
        if hit:
            return {"delivery": "alert", "watch": True, "notes": notes + [f"watch:{hit[0]}"]}
        return {"delivery": "folded", "watch": False, "notes": notes + ["not_in_watch_list"]}
    return {"delivery": "alert", "watch": False, "notes": notes}
