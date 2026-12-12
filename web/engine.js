// ODD Bridge web engine. Same rules (data/rules.json), same steps and same codes as
// engine/odd_bridge.py. tests/parity.cjs checks both engines agree on the 20 eval samples.
(function (root) {
  "use strict";
  const CONF = { "확인": "CONFIRMED", "추정": "LIKELY" };

  function prepare(rules) {
    // Python's \b and JS's \b behave the same for the ASCII words used here.
    rules._legal = new RegExp(rules.legal_suffix_regex, "gi");
    return rules;
  }

  function bare(s, rules) {
    rules._legal.lastIndex = 0;
    return String(s || "").toLowerCase().replace(rules._legal, " ").replace(/[^0-9a-z]+/g, "");
  }

  function result(link, trace, kw) {
    return Object.assign({ link, ticker: "", name: "", name_en: "", confidence: "", matched_on: "",
      note: "", note_en: "", parent_ticker: "", parent_name: "", parent_name_en: "", trace }, kw || {});
  }

  function match(record, rules) {
    const sponsor = String(record.sponsor || "").trim();
    const generic = String(record.generic_name || "").trim();
    const trade = String(record.trade_name || "").trim();
    const country = String(record.country || "").trim();
    if (!sponsor && !generic && !trade) {
      const err = new Error("지정권자(sponsor) 또는 물질명(generic name) 중 하나는 필요합니다.");
      err.code = "INVALID_INPUT";
      throw err;
    }

    const b = bare(sponsor, rules);
    const trace = [["NORMALIZE", { raw: sponsor, bare: b }]];

    const hit = b ? rules.sponsor_kr[b] : null;
    if (hit) {
      trace.push(["SPONSOR_HIT", {}]);
      const out = result("SPONSOR_KR", trace, { ticker: hit.ticker, name: hit.name, name_en: hit.name_en,
        confidence: "CONFIRMED", matched_on: `sponsor '${b}'` });
      const p = rules.parent[hit.ticker];
      if (p) {
        Object.assign(out, { parent_ticker: p.ticker, parent_name: p.name, parent_name_en: p.name_en,
          note: p.why, note_en: p.why_en });
        trace.push(["PARENT", { ticker: p.ticker, name: p.name, name_en: p.name_en }]);
      }
      return out;
    }
    trace.push(["SPONSOR_MISS", {}]);

    if (b && Object.prototype.hasOwnProperty.call(rules.kr_unlisted, b)) {
      const u = rules.kr_unlisted[b];
      trace.push(["UNLISTED_HIT", {}]);
      return result("KR_UNLISTED", trace, { name: u.name, name_en: u.name_en, confidence: "CONFIRMED",
        matched_on: `sponsor '${b}'` });
    }
    trace.push(["UNLISTED_MISS", {}]);

    const hay = `${generic} ${trade}`.toLowerCase();
    for (const lic of rules.licensed_out) {
      if (hay.includes(lic.token)) {
        trace.push(["LICENSE_HIT", { token: lic.token }]);
        return result("LICENSED_OUT", trace, { ticker: lic.ticker, name: lic.name, name_en: lic.name_en,
          confidence: CONF[lic.confidence] || "LIKELY", matched_on: `substance '${lic.token}'`,
          note: lic.why, note_en: lic.why_en });
      }
    }
    trace.push(["LICENSE_MISS", {}]);

    if (country.toLowerCase().includes("korea")) {
      trace.push(["COUNTRY_KR", { country }]);
      return result("KR_UNMAPPED", trace, { name: sponsor.slice(0, 60), name_en: sponsor.slice(0, 60),
        confidence: "UNRESOLVED", matched_on: `country ${country}` });
    }
    trace.push(["COUNTRY_OTHER", { country }]);
    return result("NOT_KR", trace);
  }

  function signal(m, cov, disc) {
    if (!m.ticker) return { signal: "NO_TARGET", trace: [["SIG_NO_TARGET", { link: m.link }]] };
    if (disc && disc.first) return { signal: "ALREADY_KNOWN",
      trace: [["SIG_DISCLOSURE", { date: disc.first.date, lag: disc.first.lag ?? null, title: disc.first.title || "" }]] };
    if (!cov) return { signal: "UNCHECKED", trace: [["SIG_UNCHECKED", {}]] };
    if (cov.first_news) return { signal: "ALREADY_KNOWN",
      trace: [["SIG_NEWS", { date: cov.first_news, lag: cov.first_news_lag ?? null }]] };
    if (cov.archive_tier === "FULL") {
      const tr = [["SIG_QUIET", {}], [disc ? "SIG_DISC_NONE" : "SIG_DISC_UNCHECKED", {}]];
      if (cov.roundup) tr.push(["SIG_ROUNDUP", { date: cov.roundup, lag: cov.roundup_lag ?? null }]);
      if (m.link === "LICENSED_OUT") tr.push(["SIG_INDIRECT", {}]);
      return { signal: "BUY_SIGNAL", trace: tr };
    }
    return { signal: "HOLD", trace: [["SIG_THIN_INDEX", { tier: cov.archive_tier || "" }]] };
  }

  function baselineCountryFilter(record) {
    return String(record.country || "").toLowerCase().includes("korea");
  }

  const api = { prepare, bare, match, signal, baselineCountryFilter };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.OddBridge = api;
})(typeof self !== "undefined" ? self : this);
