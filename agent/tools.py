# -*- coding: utf-8 -*-
"""The agent's five tools.  /  에이전트 도구 5개.

Plain Python functions with no LangChain import, so they can be tested without the
agent stack. agent/orchestrator.py wraps them as LangChain tools.

  fetch_fda_diff      read: new FDA orphan designations since the last snapshot
  lookup_rules        deterministic: the rule engine (engine/odd_bridge.py), step 1 link
  search_korean_news  read: Korean news in the window designated -3 .. +45 days
  search_dart         read: DART filings in the same window, title class + body head
  write_ledger        the only write: one verdict row in the ledger

The verdict is computed here, in code, from the evidence the tools collected. The model
contributes only two things, and both are recorded in agent_reason:
  - a ticker for an event the rule table could not resolve (checked against the table)
  - which ambiguous DART filings (title has FDA / 투자판단 but no designation word) are
    not about the designation
None of the tools sends anything outside; alerts go out only after a person approves.

Modes: "replay" uses evidence recorded in tests/eval_samples.json and data/disclosure.json
(no network); "live" calls Google News RSS and DART OpenAPI.
"""
import html
import io
import json
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "agent"))
import odd_bridge  # noqa: E402
import ledger  # noqa: E402
import profile as prof  # noqa: E402

WIN_BEFORE, WIN_AFTER = 3, 45
STRONG = ("희귀", "오펀", "orphan", "odd")        # title names the designation
WEAK = ("fda", "투자판단")                        # may or may not be about it: read the body
STATE = ROOT / "runs" / "state"
FEED = ROOT / "data" / "feed.json"
SNAPSHOT = STATE / "feed_snapshot.json"
DISCLOSURE = ROOT / "data" / "disclosure.json"
VERDICT_OF = {"BUY_SIGNAL": "buy_signal", "ALREADY_KNOWN": "already_known", "HOLD": "hold",
              "UNCHECKED": "unchecked", "NO_TARGET": "no_target"}


class Session:
    """State shared by the tools during one run."""

    def __init__(self, mode, events, ledger_path=ledger.DEFAULT, profile=None, run_id="", today=None):
        self.mode = mode
        self.events = {e["event_id"]: e for e in events}
        self.ledger_path = ledger_path
        self.profile = profile or prof.load()
        self.run_id = run_id
        self.today = today or date.today()
        self.rules = odd_bridge.load_rules()
        self.evidence = {}          # event_id -> {"news": .., "dart": .., "lookup": ..}
        self.calls = []             # (tool, event_id) in call order
        self.lock = threading.Lock()

    def ev(self, event_id):
        return self.evidence.setdefault(event_id, {})


S = None


def configure(session):
    global S
    S = session
    return session


def _log(tool, event_id=""):
    S.calls.append((tool, event_id))


def _event(event_id):
    e = S.events.get(event_id)
    if not e:
        raise KeyError(f"unknown event_id {event_id!r}; use an event_id from fetch_fda_diff")
    return e


def _tier(designated):
    y = int(designated[:4]) if designated[:4].isdigit() else 0
    return "FULL" if y >= 2025 else "PARTIAL" if y >= 2021 else "SPARSE"


def _window(designated):
    d0 = date.fromisoformat(designated)
    return d0 - timedelta(days=WIN_BEFORE), min(S.today, d0 + timedelta(days=WIN_AFTER))


def _public(e):
    return {k: e.get(k, "") for k in ("event_id", "designated", "sponsor", "country", "generic_name",
                                      "trade_name", "designation")}


# ---------------------------------------------------------------- 1. fetch_fda_diff

def live_events(feed_path=FEED, snapshot_path=SNAPSHOT):
    """New records in data/feed.json that are not in the last snapshot.
    With no snapshot yet, the first run only records the baseline."""
    recs = json.loads(Path(feed_path).read_text(encoding="utf-8"))["records"]
    snap = Path(snapshot_path)
    if not snap.exists():
        return [], {"baseline": True, "keys": sorted(r["key"] for r in recs)}
    seen = set(json.loads(snap.read_text(encoding="utf-8"))["keys"])
    new = [{"event_id": f"odd:{r['key']}", **r} for r in recs if r["key"] not in seen]
    return new, {"baseline": False, "keys": sorted(seen | {r["key"] for r in recs})}


def fetch_fda_diff() -> dict:
    """Read the FDA orphan drug designations that are new since the last run.

    Call this first. If new_count is 0, stop and answer SILENT without calling any other tool.
    Events already in the ledger are left out (they were handled in an earlier run).

    Returns:
        new_count, already_processed and events (event_id, designated, sponsor, country,
        generic_name, trade_name, designation).
    """
    _log("fetch_fda_diff")
    done = ledger.processed_ids(S.ledger_path)
    new = [e for e in S.events.values() if e["event_id"] not in done]
    return {"mode": S.mode, "new_count": len(new), "already_processed": len(S.events) - len(new),
            "events": [_public(e) for e in new]}


# ---------------------------------------------------------------- 2. lookup_rules

def lookup_rules(event_id: str, sponsor: str = "", substance: str = "", country: str = "") -> dict:
    """Run the deterministic rule engine (step 1) on one designation.

    status "confirmed": the rule table matched (or the input is invalid); use this link as is.
    status "fallback": the table did not match and the link comes from the sponsor country only.
    Only in that case may you propose a Korean listed ticker to write_ledger (agent_ticker),
    for example a foreign subsidiary of a Korean company. known_listed lists the tickers the
    table knows; a ticker outside it is recorded but not used for the verdict.

    Args:
        event_id: event_id from fetch_fda_diff.
        sponsor: sponsor company as in the FDA record (defaults to the event's).
        substance: generic name (defaults to the event's).
        country: sponsor country (defaults to the event's).
    """
    _log("lookup_rules", event_id)
    e = _event(event_id)
    rec = {"sponsor": sponsor or e.get("sponsor", ""), "country": country or e.get("country", ""),
           "generic_name": substance or e.get("generic_name", ""), "trade_name": e.get("trade_name", "")}
    try:
        m = odd_bridge.match(rec, S.rules)
    except odd_bridge.InvalidInput as err:
        out = {"status": "confirmed", "link": "INVALID_INPUT", "error": str(err)}
        S.ev(event_id)["lookup"] = out
        return out
    status = "fallback" if m["link"] in ("KR_UNMAPPED", "NOT_KR") else "confirmed"
    out = {"status": status, "link": m["link"], "ticker": m["ticker"], "name": m["name"],
           "name_en": m["name_en"], "parent_ticker": m["parent_ticker"], "parent_name": m["parent_name"],
           "confidence": m["confidence"], "matched_on": m["matched_on"],
           "trace": [c for c, _ in m["trace"]]}
    if status == "fallback":
        out["known_listed"] = known_listed()
    S.ev(event_id)["lookup"] = out
    return out


def known_listed():
    seen = {}
    for v in S.rules["sponsor_kr"].values():
        seen.setdefault(v["ticker"], f"{v['name_en']} ({v['name']})")
    for v in S.rules["licensed_out"]:
        seen.setdefault(v["ticker"], f"{v['name_en']} ({v['name']})")
    return seen


# ---------------------------------------------------------------- 3. search_korean_news

GNEWS = "https://news.google.com/rss/search"
NEWS_KW = ("희귀의약품", "희귀약", "오펀", "orphan", "odd")     # same as the production collector (fda_odd_lead.py)


def _gnews(name, d_from, d_to):
    """Same query and split as the production collector: titles must carry a designation word;
    a title with the company name is a direct report, one without it is a roundup article."""
    q = f"{name} 희귀의약품 after:{d_from.isoformat()} before:{(d_to + timedelta(days=1)).isoformat()}"
    url = GNEWS + "?" + urllib.parse.urlencode({"q": q, "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 odd-bridge"})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    direct, roundup = [], []
    for it in root.iter("item"):
        try:
            day = parsedate_to_datetime(it.findtext("pubDate")).date()
        except (TypeError, ValueError):
            continue
        title = html.unescape(it.findtext("title") or "").strip()
        if not (d_from <= day <= d_to) or not any(k in title.lower() for k in NEWS_KW):
            continue
        a = {"date": day.isoformat(), "title": title, "url": it.findtext("link") or ""}
        (direct if name[:3] in title else roundup).append(a)
    return sorted(direct, key=lambda a: a["date"]), sorted(roundup, key=lambda a: a["date"])


def search_korean_news(event_id: str, name: str, date: str = "") -> dict:
    """Search Korean news for the designation, from 3 days before to 45 days after it.

    Use the Korean listed company's name from lookup_rules (name). Skip this tool when
    lookup_rules found no listed ticker. "articles" are reports on this designation;
    "roundups" are list articles naming many designations at once (they do not count as coverage).

    Args:
        event_id: event_id from fetch_fda_diff.
        name: Korean company name to search for.
        date: designation date YYYY-MM-DD (defaults to the event's).
    """
    _log("search_korean_news", event_id)
    e = _event(event_id)
    designated = date or e["designated"]
    d0 = datetime.strptime(designated, "%Y-%m-%d").date()
    d_from, d_to = _window(designated)
    base = {"window": [d_from.isoformat(), d_to.isoformat()], "archive_tier": _tier(designated)}
    if S.mode == "replay":
        cov = e.get("coverage")
        if cov is None:
            out = {"status": "not_checked", **base, "note": "no recorded news check for this event"}
        else:
            arts = []
            if cov.get("first_news"):
                arts.append({"date": cov["first_news"], "lag": cov.get("first_news_lag"),
                             "title": cov.get("first_news_title", ""), "url": ""})
            rnd = ([{"date": cov["roundup"], "lag": cov.get("roundup_lag"), "url": ""}] if cov.get("roundup") else [])
            out = {"status": "ok", "source": "recorded (lead ledger)", **base,
                   "archive_tier": cov.get("archive_tier") or base["archive_tier"], "articles": arts,
                   "roundups": rnd}
    else:
        try:
            arts, rnd = _gnews(name, d_from, d_to)
            for a in arts + rnd:
                a["lag"] = (datetime.strptime(a["date"], "%Y-%m-%d").date() - d0).days
            out = {"status": "ok", "source": "Google News RSS", **base, "articles": arts, "roundups": rnd}
        except Exception as err:  # network, parse: say so, never guess
            out = {"status": "error", **base, "error": f"{type(err).__name__}: {err}"}
    S.ev(event_id)["news"] = out
    return out


def news_to_cov(news):
    """Tool output -> the coverage dict engine.signal() expects (None = not checked)."""
    if not news or news.get("status") != "ok":
        return None
    arts, rnd = news.get("articles", []), news.get("roundups", [])
    return {"first_news": arts[0]["date"] if arts else "", "first_news_lag": arts[0].get("lag") if arts else None,
            "roundup": rnd[0]["date"] if rnd else "", "roundup_lag": rnd[0].get("lag") if rnd else None,
            "archive_tier": news.get("archive_tier", "")}


# ---------------------------------------------------------------- 4. search_dart

def _dart_key():
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_disclosures as bd
    try:
        return bd, bd.read_key()
    except SystemExit as err:
        raise RuntimeError(str(err)) from None


def _corp_codes(bd, key):
    cache = STATE / "dart_corpcode.json"
    if cache.exists() and time.time() - cache.stat().st_mtime < 7 * 86400:
        return json.loads(cache.read_text(encoding="utf-8"))
    codes = bd.corp_codes(key)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(codes), encoding="utf-8")
    return codes


def _body_head(bd, key, rcept_no, n=None):
    return bd.body_head(key, rcept_no, n or bd.BODY_CHARS)   # one implementation, shared with scripts/build_disclosures.py


def _scrub(msg):
    """Never let a key reach the ledger or a trace through an error message."""
    import os
    for k in (os.environ.get("DART_API_KEY", ""),):
        if k and len(k) > 8:
            msg = msg.replace(k, "***")
    return re.sub(r"crtfc_key=[^&\s]+", "crtfc_key=***", msg)


def classify(title):
    t = title.lower()
    if any(k in t for k in STRONG):
        return "designation"
    if any(k in t for k in WEAK):
        return "ambiguous"
    return "other"


def search_dart(event_id: str, name: str = "", date: str = "", ticker: str = "") -> dict:
    """List DART filings of the listed company from 3 days before to 45 days after the designation.

    Each filing has class "designation" (title names the orphan designation), "ambiguous"
    (title says FDA or 투자판단 only; body_head holds the first 1500 characters of the body) or
    "other". If status is "error" the check failed: do not treat it as "no disclosure".

    Args:
        event_id: event_id from fetch_fda_diff.
        name: company name, for your own reference.
        date: designation date YYYY-MM-DD (defaults to the event's).
        ticker: 6-digit ticker (defaults to the one lookup_rules found, plus its parent).
    """
    _log("search_dart", event_id)
    e = _event(event_id)
    designated = date or e["designated"]
    look = S.ev(event_id).get("lookup") or {}
    tickers = [t for t in [ticker or look.get("ticker", ""), look.get("parent_ticker", "")] if t]
    if S.mode == "replay":
        rec = None
        if DISCLOSURE.exists():
            rec = json.loads(DISCLOSURE.read_text(encoding="utf-8"))["records"].get(e.get("key", ""))
        if not rec:
            out = {"status": "error", "error": "no DART record in data/disclosure.json "
                                               "(offline replay; scripts/build_disclosures.py fills it)"}
        else:
            items = rec.get("items") or ([rec["first"]] if rec.get("first") else [])
            out = {"status": "ok", "source": "recorded (data/disclosure.json)",
                   "items": [{**{k: v for k, v in i.items() if k != "unrelated"},   # the agent judges on its own
                              "class": classify(i.get("title", "")), "body_head": i.get("body_head", "")}
                             for i in items]}
    elif not tickers:
        out = {"status": "error", "error": "no ticker: call lookup_rules first"}
    else:
        try:
            bd, key = _dart_key()
            codes = _corp_codes(bd, key)
            d0 = datetime.strptime(designated, "%Y-%m-%d").date()
            items = []
            for tk in tickers:
                cc = codes.get(tk)
                if not cc:
                    raise RuntimeError(f"no DART corp_code for ticker {tk}")
                for f in bd.filings(cc, designated, key):
                    day = date_(f["rcept_dt"])
                    it = {"date": day.isoformat(), "lag": (day - d0).days,
                          "title": f.get("report_nm", "").strip(), "rcept_no": f.get("rcept_no", ""),
                          "corp_name": f.get("corp_name", "")}
                    it["class"] = classify(it["title"])
                    if it["class"] == "ambiguous":
                        try:
                            it["body_head"] = _body_head(bd, key, it["rcept_no"])
                        except Exception as err:
                            it["body_head"], it["body_error"] = "", _scrub(f"{type(err).__name__}: {err}")
                    items.append(it)
                time.sleep(0.3)
            keep = [i for i in items if i["class"] != "other"]
            out = {"status": "ok", "source": "DART OpenAPI", "checked": len(items),
                   "items": sorted(keep, key=lambda i: i["date"])}
        except Exception as err:
            out = {"status": "error", "error": _scrub(f"{type(err).__name__}: {err}")}
    S.ev(event_id)["dart"] = out
    return out


def date_(yyyymmdd):
    return date(int(yyyymmdd[:4]), int(yyyymmdd[4:6]), int(yyyymmdd[6:8]))


def dart_to_disc(dart, unrelated=()):
    """Tool output -> the disclosure dict engine.signal() expects.
    Ambiguous filings count as disclosure unless the agent judged them unrelated
    (conservative: a missed signal is cheaper than a wrong one). Filings in rules.json
    dart_unrelated (checked by a person) never count, for the rule verdict as well."""
    if not dart or dart.get("status") != "ok":
        return None
    unrelated = set(unrelated) | set((S.rules or {}).get("dart_unrelated", {}))
    hits = [i for i in dart.get("items", [])
            if i.get("class") == "designation" or (i.get("class") == "ambiguous" and i.get("rcept_no") not in unrelated)]
    hits.sort(key=lambda i: i["date"])
    return {"checked": True, "first": hits[0] if hits else None, "count": len(hits)}


# ---------------------------------------------------------------- 5. write_ledger

def decide(event, look, news, dart, agent_ticker="", dart_unrelated=()):
    """Verdict from evidence, in code. Returns (verdict, link, signal_trace, notes)."""
    notes = []
    if look is None or look.get("link") == "INVALID_INPUT":
        try:
            m = odd_bridge.match(event, S.rules)
        except odd_bridge.InvalidInput:
            return "invalid_input", {"link": "INVALID_INPUT", "ticker": "", "source": "rule"}, [], notes
    else:
        m = odd_bridge.match(event, S.rules)
    link = {"link": m["link"], "ticker": m["ticker"], "name": m["name"], "parent_ticker": m["parent_ticker"],
            "source": "rule"}
    if agent_ticker:
        fallback = m["link"] in ("KR_UNMAPPED", "NOT_KR")
        known = known_listed()
        if not fallback:
            notes.append(f"agent_ticker_ignored:{agent_ticker} (rule-confirmed {m['link']})")
        elif agent_ticker not in known:
            notes.append(f"agent_ticker_unverified:{agent_ticker} (not in rule table; needs a person)")
        else:
            m = {**m, "link": "AGENT_KR", "ticker": agent_ticker, "parent_ticker": ""}
            link = {"link": "AGENT_KR", "ticker": agent_ticker, "name": known[agent_ticker],
                    "parent_ticker": "", "source": "agent"}
    cov = news_to_cov(news)
    disc = dart_to_disc(dart, set(dart_unrelated))
    sig = odd_bridge.signal(m, cov, disc)
    verdict = VERDICT_OF[sig["signal"]]
    if verdict == "buy_signal" and disc is None:
        verdict = "candidate"                      # DART not checked or failed: needs a person
        notes.append("dart_unverified")
    return verdict, link, [c for c, _ in sig["trace"]], notes


def write_ledger(event_id: str, agent_reason: str = "", agent_verdict: str = "", agent_ticker: str = "",
                 dart_unrelated: list[str] | None = None) -> dict:
    """Write the verdict row for one event to the ledger. Call it exactly once per event.

    The verdict itself is computed from the evidence the other tools returned; your fields
    are recorded next to it. Rule-confirmed links are never overridden.

    Args:
        event_id: event_id from fetch_fda_diff.
        agent_reason: one line on what you decided and why (required when you set agent_ticker
            or dart_unrelated; otherwise a short summary).
        agent_verdict: what you expect: buy_signal, candidate, already_known, hold, unchecked,
            no_target or invalid_input.
        agent_ticker: only for lookup_rules status "fallback": the Korean listed ticker you
            believe is linked (e.g. the parent of a foreign subsidiary). Leave empty otherwise.
        dart_unrelated: rcept_no of "ambiguous" DART filings whose body shows they are NOT about
            this orphan designation. Ambiguous filings not listed here count as disclosure.
    """
    _log("write_ledger", event_id)
    e = _event(event_id)
    with S.lock:
        if event_id in ledger.processed_ids(S.ledger_path):
            return {"status": "duplicate", "event_id": event_id, "note": "already in the ledger; not written again"}
        ev = S.ev(event_id)
        look, news, dart = ev.get("lookup"), ev.get("news"), ev.get("dart")
        unrelated = list(dart_unrelated or [])
        verdict, link, trace, notes = decide(e, look, news, dart, agent_ticker, unrelated)
        rule_verdict, _, _, _ = decide(e, look, news, dart)          # same evidence, no agent input
        ticker = link.get("ticker", "")
        dl = prof.deliver(S.profile, e, verdict, ticker)
        action = "awaiting_approval" if dl["delivery"] in ("alert", "folded") else "logged"
        row = {
            "kind": "verdict", "run_id": S.run_id, "mode": S.mode, "event_id": event_id,
            "input": _public(e),
            "evidence": {"lookup": look, "news": news, "dart": dart},
            "link": link, "verdict": verdict, "rule_verdict": rule_verdict,
            "differs_from_rule": verdict != rule_verdict,
            "action": action, "delivery": dl["delivery"], "watch": dl["watch"],
            "profile": S.profile.get("name"), "profile_notes": dl["notes"],
            "reason": trace, "notes": notes,
            "agent_reason": agent_reason.strip(), "agent_verdict": agent_verdict,
            "agent_ticker": agent_ticker, "dart_unrelated": unrelated,
            "tools": [t for t, i in S.calls if i == event_id],
        }
        ledger.append(row, S.ledger_path)
    return {"status": "written", "event_id": event_id, "verdict": verdict, "rule_verdict": rule_verdict,
            "action": action, "delivery": dl["delivery"], "notes": notes}


TOOLS = [fetch_fda_diff, lookup_rules, search_korean_news, search_dart, write_ledger]
