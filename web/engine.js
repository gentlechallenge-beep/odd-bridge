// ODD Bridge web engine. Same rules (data/rules.json) and same steps as engine/odd_bridge.py.
// tests/parity.mjs checks that both engines return the same link/ticker for the 20 eval samples.
(function (root) {
  "use strict";

  function prepare(rules) {
    // Python's \b and JS's \b behave the same for the ASCII words used here.
    rules._legal = new RegExp(rules.legal_suffix_regex, "gi");
    return rules;
  }

  function bare(s, rules) {
    rules._legal.lastIndex = 0;
    return String(s || "").toLowerCase().replace(rules._legal, " ").replace(/[^0-9a-z]+/g, "");
  }

  function result(link, ticker, name, confidence, matchedOn, note, trace) {
    return { link, ticker, name, confidence, matched_on: matchedOn, note,
             parent_ticker: "", parent_name: "", trace };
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
    const trace = [`1. 사명 정규화: '${sponsor}' -> '${b}'`];

    const hit = b ? rules.sponsor_kr[b] : null;
    if (hit) {
      trace.push("2. 상장사 사명표 일치 -> SPONSOR_KR");
      const out = result("SPONSOR_KR", hit.ticker, hit.name, "확인", `사명 '${b}'`, "", trace);
      const parent = rules.parent[hit.ticker];
      if (parent) {
        out.parent_ticker = parent.ticker;
        out.parent_name = parent.name;
        out.note = parent.why;
        trace.push(`3. 비상장/자회사 -> 상장 모회사 ${parent.name}(${parent.ticker}) 연결`);
      }
      return out;
    }
    trace.push("2. 상장사 사명표: 일치 없음");

    if (b && Object.prototype.hasOwnProperty.call(rules.kr_unlisted, b)) {
      trace.push("3. 비상장 한국 기업표 일치 -> KR_UNLISTED");
      return result("KR_UNLISTED", "", rules.kr_unlisted[b], "확인", `사명 '${b}'`,
                    "상장사가 아니다 - 매수 대상 없음", trace);
    }
    trace.push("3. 비상장 한국 기업표: 일치 없음");

    const hay = `${generic} ${trade}`.toLowerCase();
    for (const lic of rules.licensed_out) {
      if (hay.includes(lic.token)) {
        trace.push(`4. 물질명에 기술이전 물질 '${lic.token}' 포함 -> LICENSED_OUT`);
        return result("LICENSED_OUT", lic.ticker, lic.name, lic.confidence, `물질 '${lic.token}'`,
                      `지정권자는 ${sponsor.slice(0, 40)} (${country || "국적 미상"}). ${lic.why}`, trace);
      }
    }
    trace.push("4. 기술이전 물질표: 일치 없음");

    if (country.toLowerCase().includes("korea")) {
      trace.push("5. 국적이 한국 -> KR_UNMAPPED (수동 확인 대상)");
      return result("KR_UNMAPPED", "", sponsor.slice(0, 60), "미해결", `국적 ${country}`,
                    "한국 기업이지만 상장 여부 미확인 - 수동 확인 대상", trace);
    }
    trace.push("5. 국적 한국 아님 -> 연결 없음");
    return result("NOT_KR", "", "", "", "", "한국 상장사와의 연결을 찾지 못했다", trace);
  }

  function baselineCountryFilter(record) {
    return String(record.country || "").toLowerCase().includes("korea");
  }

  const api = { prepare, bare, match, baselineCountryFilter };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.OddBridge = api;
})(typeof self !== "undefined" ? self : this);
