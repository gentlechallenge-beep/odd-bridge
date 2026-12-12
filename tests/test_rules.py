# -*- coding: utf-8 -*-
"""Unit tests for the signal rules and the DART filing filter (no network, no key needed).

    python -m unittest tests/test_rules.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
import odd_bridge  # noqa: E402
import build_disclosures  # noqa: E402

LISTED = {"link": "SPONSOR_KR", "ticker": "293780"}
QUIET = {"first_news": "", "archive_tier": "FULL"}


class SignalRules(unittest.TestCase):
    def test_quiet_without_dart_is_buy(self):
        g = odd_bridge.signal(LISTED, QUIET)
        self.assertEqual(g["signal"], "BUY_SIGNAL")
        self.assertIn("SIG_DISC_UNCHECKED", [c for c, _ in g["trace"]])

    def test_quiet_with_no_disclosure_is_buy(self):
        g = odd_bridge.signal(LISTED, QUIET, {"checked": True, "first": None})
        self.assertEqual(g["signal"], "BUY_SIGNAL")
        self.assertIn("SIG_DISC_NONE", [c for c, _ in g["trace"]])

    def test_disclosure_means_already_known(self):
        disc = {"checked": True, "first": {"date": "2025-07-01", "lag": 2, "title": "투자판단관련주요경영사항(희귀의약품 지정)"}}
        self.assertEqual(odd_bridge.signal(LISTED, QUIET, disc)["signal"], "ALREADY_KNOWN")

    def test_news_means_already_known(self):
        self.assertEqual(odd_bridge.signal(LISTED, {"first_news": "2025-07-01", "archive_tier": "FULL"})["signal"], "ALREADY_KNOWN")

    def test_thin_index_is_hold(self):
        self.assertEqual(odd_bridge.signal(LISTED, {"first_news": "", "archive_tier": "PARTIAL"})["signal"], "HOLD")

    def test_no_ticker_is_no_target(self):
        self.assertEqual(odd_bridge.signal({"link": "KR_UNLISTED", "ticker": ""}, QUIET)["signal"], "NO_TARGET")


class DartFilter(unittest.TestCase):
    def test_pick_keeps_designation_filings_only(self):
        filings = [
            {"report_nm": "투자판단관련주요경영사항(희귀의약품지정)", "rcept_dt": "20250702", "rcept_no": "1"},
            {"report_nm": "임원ㆍ주요주주특정증권등소유상황보고서", "rcept_dt": "20250630", "rcept_no": "2"},
            {"report_nm": "기타경영사항(자율공시)(美 FDA 희귀의약품 지정)", "rcept_dt": "20250701", "rcept_no": "3"},
        ]
        hits = build_disclosures.pick(filings, "2025-06-29")
        self.assertEqual([h["rcept_no"] for h in hits], ["3", "1"])
        self.assertEqual(hits[0]["lag"], 2)


if __name__ == "__main__":
    unittest.main()
