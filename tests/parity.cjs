// Runs the web engine (web/engine.js) on the 20 eval samples and prints JSON lines.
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
    const r = engine.match(s.input, rules);
    out[s.id] = { link: r.link, ticker: r.ticker, parent_ticker: r.parent_ticker };
  } catch (e) {
    out[s.id] = { link: e.code || "ERROR", ticker: "", parent_ticker: "" };
  }
}
process.stdout.write(JSON.stringify(out));
