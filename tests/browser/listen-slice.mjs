// Primary listening journey, standalone: node tests/browser/listen-slice.mjs [outDir]
// Starts the loopback server on data/dev, which at this revision holds the HISTORICAL SYNTHETIC
// development recordings: these checks prove UI structure and transport behaviour, not real-music accuracy.
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import fs from "node:fs"; import os from "node:os"; import path from "node:path";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "../..");
const out = process.argv[2] || fs.mkdtempSync(path.join(os.tmpdir(), "stf-listen-"));
fs.mkdirSync(out, { recursive: true });
const port = 8900 + Math.floor(Math.random() * 90), url = `http://127.0.0.1:${port}/`;
const srv = spawn("python3", ["-m", "theme_finder.server", "--port", String(port), "--cache-dir", fs.mkdtempSync(path.join(os.tmpdir(), "stf-cache-"))], { cwd: root, stdio: "ignore" });
const results = []; let failed = 0;
const check = (name, ok, detail = "") => { results.push({ name, ok: !!ok, detail }); if (!ok) failed++; console.log(`${ok ? "PASS" : "FAIL"} ${name} ${detail}`); };
const st = (p) => p.evaluate(() => window.__stf.state());
const visibleButtons = (p) => p.evaluate(() => [...document.querySelectorAll("button")].filter((b) => {
  const r = b.getBoundingClientRect(); return r.width && r.height && !b.closest("[hidden]") && !b.closest("details:not([open])"); })
  .map((b) => b.getAttribute("aria-label") || b.textContent.trim()));
const box = (p, sel) => p.locator(sel).boundingBox();
for (let i = 0; i < 50; i++) { try { await fetch(url + "api/status"); break; } catch { await new Promise((r) => setTimeout(r, 200)); } }
const browser = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
try {
  for (const [name, w, h] of [["desktop", 1280, 800], ["tablet", 768, 1024], ["phone", 390, 844]]) {
    const p = await browser.newPage({ viewport: { width: w, height: h } });
    await p.goto(url);
    await p.waitForFunction(() => window.__stf?.state().trackId && !document.querySelector("#find").disabled, null, { timeout: 20000 });
    await p.selectOption("#track", "lantern_piano");
    const cold = await box(p, "#find"), playCold = await box(p, "#play");
    check(`${name}: Find and Play above the fold`, cold.y + cold.height <= h && playCold.y + playCold.height <= h, `find y=${Math.round(cold.y)}`);
    await p.screenshot({ path: `${out}/${name}-cold.png` });
    await p.click("#find");
    await p.waitForFunction(() => window.__stf.state().result);
    const s = await st(p), btns = await visibleButtons(p), after = await box(p, "#find");
    check(`${name}: phrase finds its arrangement`, s.result.status === "matched" && s.result.first.track_id === "lantern_boss", s.result.first?.track_id);
    check(`${name}: <=6 visible buttons, one Play`, btns.length <= 6 && btns.filter((b) => /^(Play|Pause)$/.test(b)).length === 1, btns.join(" | "));
    check(`${name}: no layout jump above results`, Math.abs(after.y - cold.y) < 1, `${cold.y}→${after.y}`);
    await p.screenshot({ path: `${out}/${name}-matched.png` });
    if (name !== "desktop") { await p.close(); continue; }
    // Hear the match: B uses the one transport, loops its span, and Play/Pause stays the same control.
    await p.click("#side-b");
    await p.waitForFunction(() => window.__stf.state().playing);
    await p.waitForTimeout(600);
    let t = await st(p);
    check("B plays the matched span on the one transport", t.active === "B" && t.sides.B.trackId === "lantern_boss" && t.loop && t.position >= t.sides.B.start && t.position <= t.sides.B.end, `pos=${t.position.toFixed(2)}`);
    check("waveform and title follow B", (await p.textContent("#track-title")).startsWith("B · Lantern Siege"));
    await p.click("#side-a"); await p.waitForTimeout(300); t = await st(p);
    check("A/B switch keeps playing on A", t.active === "A" && t.playing && t.sides.A.trackId === "lantern_piano");
    await p.click("#play"); t = await st(p);
    check("one Play/Pause pauses", !t.playing && (await p.getAttribute("#play", "aria-label")) === "Play");
    // Abstention is a plain visible outcome with no comparison offered.
    await p.selectOption("#track", "ember_waltz"); await p.click("#find");
    await p.waitForFunction(() => window.__stf.state().result);
    t = await st(p);
    check("unrelated phrase abstains clearly", t.result.status === "no_reliable_match" && await p.isHidden("#sides") && /No reliable match/.test(await p.textContent("#res-status")));
    // Stale protection: a held response for an old phrase never replaces the new one.
    await p.selectOption("#track", "lantern_piano");
    let release; const held = new Promise((r) => { release = r; });
    await p.route("**/api/search", async (route) => { await held; await route.continue(); });
    await p.click("#find"); await p.fill("#start", "3.5"); await p.dispatchEvent("#start", "change");
    release(); await p.waitForTimeout(1500); t = await st(p);
    check("late result for an old phrase is ignored", t.result === null && t.span.start === 3.5 && /Mark a phrase/.test(await p.textContent("#res-status")));
    await p.unroute("**/api/search");
    // Playback failure is visible and alerted.
    await p.route("**/audio/**", (route) => route.abort());
    await p.selectOption("#track", "harbor_lookalike"); await p.click("#play");
    await p.waitForSelector("#play-status:not([hidden])");
    check("playback failure is shown", /cannot be played/.test(await p.textContent("#play-status")));
    await p.close();
  }
} finally { await browser.close(); srv.kill(); }
fs.writeFileSync(`${out}/listen-slice.json`, JSON.stringify({ data: "data/dev historical synthetic recordings (UI structure only)", results }, null, 1));
console.log(`${results.length - failed}/${results.length} checks passed; evidence in ${out}`);
process.exit(failed ? 1 : 0);
