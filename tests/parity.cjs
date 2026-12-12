// Runs the web engine (web/engine.js) on the 20 eval samples and prints one JSON object.
// tests/eval_20.py compares this output with the Python engine.
const fs = require("fs");
const path = require("path");
const root = path.join(__dirname, "..");
const engine = require(path.join(root, "web", "engine.js"));
const rules = engine.prepare(JSON.parse(fs.readFileSync(path.join(root, "data", "rules.json"), "utf8")));
const { samples } = JSON.parse(fs.readFileSync(path.join(__dirname, "eval_samples.json"), "utf8"));
const out = {};
for (const s of samples) {
  try {
    const m = engine.match(s.input, rules);
    const g = engine.signal(m, s.coverage);
    out[s.id] = { link: m.link, ticker: m.ticker, parent_ticker: m.parent_ticker, signal: g.signal };
  } catch (e) {
    out[s.id] = { link: e.code || "ERROR", ticker: "", parent_ticker: "", signal: e.code || "ERROR" };
  }
}
process.stdout.write(JSON.stringify(out));
