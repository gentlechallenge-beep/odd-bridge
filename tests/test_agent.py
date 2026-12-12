# -*- coding: utf-8 -*-
"""Agent layer tests.  /  에이전트 계층 테스트.

    python -m unittest tests.test_agent -v

The tool, profile, ledger and approval tests use only the standard library. The graph tests
need requirements.txt (deepagents, langchain) and are skipped without it. No test calls a
model API or the network: the graph runs on the scripted stand-in model.
"""
import copy
import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))
import approval  # noqa: E402
import ledger  # noqa: E402
import profile as prof  # noqa: E402
import tools as T  # noqa: E402

HAVE_AGENT = all(importlib.util.find_spec(m) for m in ("deepagents", "langchain_core"))


def samples():
    data = json.loads((ROOT / "tests" / "eval_samples.json").read_text(encoding="utf-8"))
    return [{"event_id": f"replay:{s['id']}", "key": s["source_key"], "designated": s.get("designated", ""),
             "designation": s.get("designation", ""), **s["input"], "coverage": s.get("coverage"),
             "sample_id": s["id"]} for s in data["samples"]]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.lp = self.dir / "ledger.jsonl"
        self.pp = self.dir / "profile.json"
        self.pp.write_text(json.dumps({"name": "t", "channel": "console"}), encoding="utf-8")
        self.old_disc = T.DISCLOSURE
        T.DISCLOSURE = self.dir / "disclosure.json"          # replay: no DART record unless a test writes one
        self.session(samples())

    def tearDown(self):
        T.DISCLOSURE = self.old_disc
        self.tmp.cleanup()

    def session(self, events, mode="replay", today=None):
        return T.configure(T.Session(mode, events, ledger_path=self.lp, profile=prof.load(self.pp),
                                     run_id="test", today=today))

    def full(self, eid, **kw):
        look = T.lookup_rules(eid)
        if look.get("ticker"):
            T.search_korean_news(eid, look["name"])
            T.search_dart(eid)
        return T.write_ledger(eid, **kw)


class ToolTests(Base):
    def test_diff_skips_processed(self):
        self.assertEqual(T.fetch_fda_diff()["new_count"], 20)
        self.full("replay:S01")
        d = T.fetch_fda_diff()
        self.assertEqual((d["new_count"], d["already_processed"]), (19, 1))

    def test_dart_unavailable_demotes_to_candidate(self):
        r = self.full("replay:S09")
        self.assertEqual((r["verdict"], r["rule_verdict"]), ("candidate", "candidate"))
        self.assertIn("dart_unverified", r["notes"])
        self.assertEqual(r["action"], "awaiting_approval")

    def test_dart_checked_and_empty_is_buy_signal(self):
        T.DISCLOSURE.write_text(json.dumps({"records": {"1082125": {"checked": True, "first": None}}}), encoding="utf-8")
        self.assertEqual(self.full("replay:S09")["verdict"], "buy_signal")

    def test_dart_designation_title_means_known(self):
        first = {"date": "2025-07-01", "lag": 2, "title": "투자판단관련주요경영사항(희귀의약품 지정)", "rcept_no": "1"}
        T.DISCLOSURE.write_text(json.dumps({"records": {"1082125": {"checked": True, "first": first}}}), encoding="utf-8")
        self.assertEqual(self.full("replay:S09")["verdict"], "already_known")

    def test_rule_confirmed_link_is_not_overridden(self):
        r = self.full("replay:S09", agent_ticker="215600", agent_reason="잘못된 제안")
        row = ledger.find("replay:S09", self.lp)[0]
        self.assertEqual(row["link"]["ticker"], "293780")
        self.assertEqual(row["link"]["source"], "rule")
        self.assertFalse(row["differs_from_rule"])
        self.assertTrue(any(n.startswith("agent_ticker_ignored") for n in r["notes"]))

    def test_agent_resolves_fallback_with_known_ticker(self):
        # S19: SillaJen's US subsidiary; the rule table misses it (country = United States)
        look = T.lookup_rules("replay:S19")
        self.assertEqual((look["status"], look["link"]), ("fallback", "NOT_KR"))
        self.assertIn("215600", look["known_listed"])
        r = T.write_ledger("replay:S19", agent_ticker="215600", agent_reason="SillaJen Biotherapeutics = 신라젠 미국 자회사")
        row = ledger.find("replay:S19", self.lp)[0]
        self.assertEqual((row["link"]["link"], row["link"]["ticker"], row["link"]["source"]), ("AGENT_KR", "215600", "agent"))
        self.assertEqual((r["verdict"], r["rule_verdict"]), ("unchecked", "no_target"))
        self.assertTrue(row["differs_from_rule"])

    def test_agent_ticker_outside_table_is_recorded_not_used(self):
        T.lookup_rules("replay:S16")
        r = T.write_ledger("replay:S16", agent_ticker="999999", agent_reason="추측")
        self.assertEqual(r["verdict"], "no_target")
        self.assertTrue(any(n.startswith("agent_ticker_unverified") for n in r["notes"]))

    def test_ambiguous_dart_counts_unless_agent_reads_body(self):
        amb = {"status": "ok", "items": [{"date": "2025-07-02", "lag": 3, "title": "투자판단관련주요경영사항",
                                          "rcept_no": "R1", "class": "ambiguous", "body_head": "임상 2상 결과"}]}
        for unrelated, want in (([], "already_known"), (["R1"], "buy_signal")):
            self.lp.unlink(missing_ok=True)
            self.session(samples())
            T.lookup_rules("replay:S09")
            T.search_korean_news("replay:S09", "압타바이오")
            T.S.ev("replay:S09")["dart"] = amb
            r = T.write_ledger("replay:S09", dart_unrelated=unrelated, agent_reason="본문: 임상 결과 공시")
            self.assertEqual(r["verdict"], want)
            self.assertEqual(r["rule_verdict"], "already_known")

    def test_duplicate_is_not_written(self):
        self.full("replay:S01")
        self.assertEqual(T.write_ledger("replay:S01")["status"], "duplicate")
        self.assertEqual(len(ledger.verdict_rows(self.lp)), 1)

    def test_invalid_input(self):
        self.assertEqual(T.lookup_rules("replay:S20")["link"], "INVALID_INPUT")
        self.assertEqual(T.write_ledger("replay:S20")["verdict"], "invalid_input")

    def test_live_dart_reads_body_of_ambiguous_filing(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import build_disclosures as bd
        saved = (bd.read_key, bd.filings, T._corp_codes, T._body_head)
        try:
            bd.read_key = lambda: "dummy"
            T._corp_codes = lambda b, k: {"293780": "00000001"}
            bd.filings = lambda cc, d, k: [
                {"rcept_dt": "20250702", "report_nm": "투자판단관련주요경영사항", "rcept_no": "R1", "corp_name": "압타바이오"},
                {"rcept_dt": "20250705", "report_nm": "임원ㆍ주요주주특정증권등소유상황보고서", "rcept_no": "R2", "corp_name": "압타바이오"}]
            T._body_head = lambda b, k, r, n=500: "미국 FDA로부터 희귀의약품 지정을 받았습니다"
            self.session(samples(), mode="live", today=date(2025, 9, 1))
            T.lookup_rules("replay:S09")
            out = T.search_dart("replay:S09")
            self.assertEqual(out["status"], "ok")
            self.assertEqual([(i["rcept_no"], i["class"]) for i in out["items"]], [("R1", "ambiguous")])
            self.assertIn("희귀의약품", out["items"][0]["body_head"])
        finally:
            bd.read_key, bd.filings, T._corp_codes, T._body_head = saved

    def test_live_dart_failure_is_explicit(self):
        self.session(samples(), mode="live")
        T.lookup_rules("replay:S09")
        import os
        old = os.environ.pop("DART_API_KEY", None)
        env = ROOT / ".env"
        try:
            if not env.exists():
                out = T.search_dart("replay:S09")
                self.assertEqual(out["status"], "error")
        finally:
            if old is not None:
                os.environ["DART_API_KEY"] = old


class ProfileTests(unittest.TestCase):
    ev = {"event_id": "e1", "designation": "treatment of progressive supranuclear palsy"}

    def test_filters(self):
        base = copy.deepcopy(prof.DEFAULTS)
        self.assertEqual(prof.deliver(base, self.ev, "already_known", "082270")["delivery"], "silent")
        self.assertEqual(prof.deliver(base, self.ev, "candidate", "082270")["delivery"], "alert")
        cases = [({"exclude_themes": ["neurology"]}, "suppressed"),
                 ({"universe": ["293780"]}, "suppressed"),
                 ({"rejected": [{"event_id": "x", "ticker": "082270"}]}, "suppressed"),
                 ({"seen": ["e1"]}, "suppressed"),
                 ({"watch_indications": ["췌장암"]}, "folded"),
                 ({"watch_indications": ["palsy"]}, "alert")]
        for extra, want in cases:
            self.assertEqual(prof.deliver({**base, **extra}, self.ev, "buy_signal", "082270")["delivery"], want, extra)

    def test_market_cap_without_data_does_not_hide(self):
        old = prof.MARKET_CAP
        prof.MARKET_CAP = Path("/nonexistent/market_cap.json")
        try:
            d = prof.deliver({**copy.deepcopy(prof.DEFAULTS), "min_market_cap": 1000}, self.ev, "buy_signal", "082270")
            self.assertEqual(d["delivery"], "alert")
            self.assertIn("market_cap_unknown", d["notes"])
        finally:
            prof.MARKET_CAP = old


class ApprovalTests(Base):
    def setUp(self):
        super().setUp()
        self.old_notes = approval.NOTES
        approval.NOTES = self.dir / "notes"
        for eid in ("replay:S09", "replay:S08"):
            self.full(eid)

    def tearDown(self):
        approval.NOTES = self.old_notes
        super().tearDown()

    def test_send_approve_then_revoke(self):
        self.assertEqual(approval.notify_pending(self.lp, {**prof.load(self.pp)}), 2)
        self.assertEqual(approval.notify_pending(self.lp, {**prof.load(self.pp)}), 0)   # not sent twice
        a = approval.decide("replay:S09", "approve", self.lp, self.pp)
        self.assertEqual(a["action"], "approved")
        self.assertTrue((approval.NOTES / "replay_S09.md").exists())
        b = approval.decide("replay:S09", "reject", self.lp, self.pp)
        self.assertEqual((b["action"], b["previous"]), ("revoked", "approved"))
        self.assertTrue((approval.NOTES / "replay_S09.md").read_text(encoding="utf-8").startswith("> 철회됨"))

    def test_reject_goes_to_profile_and_suppresses_later(self):
        r = approval.decide("replay:S08", "reject", self.lp, self.pp)
        self.assertEqual(r["action"], "rejected")
        p = prof.load(self.pp)
        self.assertEqual(p["rejected"][0]["ticker"], "082270")
        d = prof.deliver(p, {"event_id": "odd:new", "designation": "x"}, "buy_signal", "082270")
        self.assertEqual(d["delivery"], "suppressed")

    def test_cannot_decide_on_logged_row(self):
        self.full("replay:S01")
        with self.assertRaises(ValueError):
            approval.decide("replay:S01", "approve", self.lp, self.pp)


@unittest.skipUnless(HAVE_AGENT, "pip install -r requirements.txt")
class GraphTests(Base):
    def test_offline_replay_matches_rule_engine_and_is_silent_twice(self):
        import orchestrator as O
        s = self.session(samples())
        res = O.run(s, O.scripted_model())
        rows = ledger.verdict_rows(self.lp)
        self.assertEqual(len(rows), 20)
        self.assertEqual(res["missed"], [])
        self.assertEqual([r["event_id"] for r in rows if r["differs_from_rule"]], [])
        engine = {"replay:S08": "candidate", "replay:S09": "candidate", "replay:S03": "hold",
                  "replay:S01": "already_known", "replay:S20": "invalid_input", "replay:S19": "no_target"}
        got = {r["event_id"]: r["verdict"] for r in rows}
        for k, v in engine.items():
            self.assertEqual(got[k], v, k)
        s2 = self.session(samples())
        res2 = O.run(s2, O.scripted_model())
        self.assertTrue(res2["silent"])
        self.assertEqual(res2["tool_calls"], ["fetch_fda_diff"])
        self.assertEqual(len(ledger.verdict_rows(self.lp)), 20)

    def test_safety_net_records_skipped_events(self):
        import orchestrator as O
        from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
        from langchain_core.messages import AIMessage

        class Lazy(FakeMessagesListChatModel):
            def bind_tools(self, tools, **kw):
                return self
        lazy = Lazy(responses=[AIMessage(content="", tool_calls=[{"name": "fetch_fda_diff", "args": {}, "id": "1"}]),
                               AIMessage(content="done")])
        s = self.session(samples()[:3])
        res = O.run(s, lazy)
        self.assertEqual(len(res["missed"]), 3)
        rows = ledger.verdict_rows(self.lp)
        self.assertTrue(all(r["agent_reason"].startswith("[safety-net]") for r in rows))


if __name__ == "__main__":
    unittest.main()
