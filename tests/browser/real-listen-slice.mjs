// Real-recording listening slice, cold: node tests/browser/real-listen-slice.mjs <outDir>
// Starts the loopback server on data/real with data/real/retrieval_config.json and an EMPTY feature cache,
// then writes one receipt (receipt.json) with five user-facing checks, raw API and CLI predictions for the
// 12 M1 windows, screenshots and a short interaction recording (Playwright video + Web Audio capture).
// The repeat spans below are test-only development labels; the app and search never see them.
import { createRequire } from "node:module";
import { spawn, spawnSync, execFileSync } from "node:child_process";
import fs from "node:fs"; import os from "node:os"; import path from "node:path";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "../..");
const out = path.resolve(process.argv[2] || fs.mkdtempSync(path.join(os.tmpdir(), "stf-real-")));
fs.mkdirSync(out, { recursive: true });
const CFG = "data/real/retrieval_config.json";
const PAPALIN_A_M2_3 = [[9.7, 25.7], [57.7, 73.7]];  // score-derived repeat spans (M1 frozen labels)
const WINDOWS = [["Q1", "debra_air", 1.5, 17.4], ["Q2", "debra_air", 9.5, 25.4], ["Q3", "debra_air", 1.5, 25.4], ["Q4", "debra_air", 97.3, 121.3],
  ["Q5", "papalin_air", 1.7, 17.7], ["Q6", "papalin_air", 9.7, 25.7], ["Q7", "papalin_air", 1.7, 25.7], ["Q8", "papalin_air", 97.7, 121.7],
  ["Q9", "debra_kanon", 2.4, 18.4], ["Q10", "debra_kanon", 18.4, 34.4], ["Q11", "debra_kanon", 48.0, 64.0], ["Q12", "debra_kanon", 96.0, 120.0]];
const sub = []; const check = (name, ok, detail = {}) => { sub.push({ name, ok: !!ok, detail }); console.log(`${ok ? "PASS" : "FAIL"} ${name} ${JSON.stringify(detail).slice(0, 160)}`); return !!ok; };
const iou = (a0, a1, b0, b1) => Math.max(0, Math.min(a1, b1) - Math.max(a0, b0)) / (Math.max(a1, b1) - Math.min(a0, b0));
const strip = (r) => { const { elapsed_ms, error_id, ...rest } = r; return rest; };
const t0 = Date.now();

// 1. Rights and hashes (fail-closed validator over the exact bytes).
const v = spawnSync("python3", ["-m", "theme_finder.cli", "--data", "data/real", "validate"], { cwd: root, encoding: "utf8" });
fs.writeFileSync(`${out}/validate.json`, v.stdout);
const rights = check("rights and hashes", v.status === 0 && JSON.parse(v.stdout || "{}").ok === true, { exit: v.status });

const cache = fs.mkdtempSync(path.join(os.tmpdir(), "stf-real-cache-"));
const port = 8900 + Math.floor(Math.random() * 90), url = `http://127.0.0.1:${port}/`;
const srv = spawn("python3", ["-m", "theme_finder.server", "--port", String(port), "--data-dir", "data/real", "--config", CFG, "--cache-dir", cache], { cwd: root, stdio: "ignore" });
for (let i = 0; i < 100; i++) { try { await fetch(url + "api/status"); break; } catch { await new Promise((r) => setTimeout(r, 200)); } }
const AUDIO_TAP = `(() => {
  const orig = AudioNode.prototype.connect; window.__tap = { chunks: [], startedAt: null };
  AudioNode.prototype.connect = function (dest, ...rest) {
    const r = orig.call(this, dest, ...rest);
    if (dest instanceof AudioDestinationNode) { const ctx = dest.context;
      if (!ctx.__tapDest) { ctx.__tapDest = ctx.createMediaStreamDestination();
        const rec = new MediaRecorder(ctx.__tapDest.stream, { mimeType: "audio/webm;codecs=opus" });
        rec.ondataavailable = (e) => { if (e.data.size) window.__tap.chunks.push(e.data); };
        rec.start(250); window.__tap.rec = rec; window.__tap.startedAt = performance.now(); }
      orig.call(this, ctx.__tapDest); }
    return r; };
  window.__tapDump = async () => { const t = window.__tap; if (!t.rec) return null;
    await new Promise((res) => { t.rec.onstop = res; t.rec.stop(); });
    const buf = new Uint8Array(await new Blob(t.chunks, { type: "audio/webm" }).arrayBuffer());
    let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
    return { b64: btoa(bin), startedAtMs: t.startedAt }; };
})();`;
const st = (p) => p.evaluate(() => window.__stf.state());
const layout = (p) => p.evaluate(() => {
  const vis = [...document.querySelectorAll("button")].filter((b) => { const r = b.getBoundingClientRect(); return r.width && r.height && !b.closest("[hidden]") && !b.closest("details:not([open])"); })
    .map((b) => b.getAttribute("aria-label") || b.textContent.trim());
  return { overflow: document.documentElement.scrollWidth > window.innerWidth, scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth,
    transports: vis.filter((b) => /^(Play|Pause)$/.test(b)).length, buttons: vis.length, findBottom: document.querySelector("#find").getBoundingClientRect().bottom };
});
async function find(p) { const seq = (await st(p)).searchSeq; await p.click("#find"); await p.waitForFunction((s) => { const x = window.__stf.state(); return x.searchSeq > s && x.result; }, seq, { timeout: 60000 }); return st(p); }

const browser = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
let match = false, control = false, listen = false, layoutOk = true, coldMs = null;
const views = {};
try {
  // Desktop, recorded: cold ready library -> default phrase -> Find -> hear A and B -> Canon abstains.
  const vdir = path.join(out, "video-raw"), ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, recordVideo: { dir: vdir, size: { width: 1280, height: 860 } } });
  await ctx.addInitScript(AUDIO_TAP);
  const p = await ctx.newPage(); const pageT0 = Date.now();
  await p.goto(url);
  await p.waitForFunction(() => /3 of 3 recordings ready/.test(document.querySelector("#index-status").textContent), null, { timeout: 120000 });
  coldMs = Date.now() - t0;
  let s = await st(p);
  const titles = await p.$$eval("#track option", (o) => o.map((x) => x.textContent));
  check("cold library ready with three real recordings", titles.length === 3, { titles, cold_ready_ms: coldMs });
  check("opens on De Bra Air 9.5-25.4 s from the manifest", s.trackId === "debra_air" && s.span.start === 9.5 && s.span.end === 25.4 && s.spanSource === "featured", s.span);
  views.desktop_cold = await layout(p); await p.screenshot({ path: `${out}/desktop-cold.png` });
  const clickT = Date.now(); s = await find(p); const clickMs = Date.now() - clickT;
  const f = s.result.first;
  const geo = f ? PAPALIN_A_M2_3.map(([a0, a1]) => ({ onset_err: +Math.abs(f.start_sec - a0).toFixed(2), iou: +iou(f.start_sec, f.end_sec, a0, a1).toFixed(3) })).sort((a, b) => b.iou - a.iou)[0] : null;
  match = check("default phrase finds Papalin's repeat (onset <=1.5 s, IoU >=0.5)", s.result.status === "matched" && f.track_id === "papalin_air" && geo.onset_err <= 1.5 && geo.iou >= 0.5,
    { status: s.result.status, track: f?.track_id, span: f && [f.start_sec, f.end_sec], similarity: f?.similarity, strength: f?.strength, key_shift: f?.key_shift_semitones, geo, click_to_result_ms: clickMs });
  views.desktop_matched = await layout(p); await p.screenshot({ path: `${out}/desktop-matched.png` });
  const resText = await p.textContent("#res-status");
  // Listen: B on the one transport, then A, with the page's real Web Audio buffers non-silent in each span.
  await p.click("#side-b"); await p.waitForFunction(() => window.__stf.state().playing, null, { timeout: 30000 }); await p.waitForTimeout(2500);
  const b = await st(p); const rmsB = await p.evaluate(([a, z]) => window.__stf.rms("papalin_air", a, z), [b.sides.B.start, b.sides.B.end]);
  await p.click("#side-a"); await p.waitForTimeout(2500);
  const a = await st(p); const rmsA = await p.evaluate(([x, z]) => window.__stf.rms("debra_air", x, z), [a.sides.A.start, a.sides.A.end]);
  await p.click("#play"); const paused = await st(p);
  listen = check("A/B plays both spans on one looping transport", b.active === "B" && b.sides.B.trackId === "papalin_air" && b.loop && b.position >= b.sides.B.start && b.position <= b.sides.B.end
    && a.active === "A" && a.playing && a.position >= a.sides.A.start && a.position <= a.sides.A.end && rmsA > 0.005 && rmsB > 0.005 && !paused.playing,
    { B: { pos: +b.position.toFixed(2), span: [b.sides.B.start, b.sides.B.end], rms: rmsB }, A: { pos: +a.position.toFixed(2), span: [a.sides.A.start, a.sides.A.end], rms: rmsA }, loop: b.loop, paused: !paused.playing, result_text: resText });
  // Unrelated control: Canon opening (M1 Q9) must abstain with no comparison offered.
  await p.selectOption("#track", "debra_kanon"); await p.fill("#start", "2.4"); await p.dispatchEvent("#start", "change"); await p.fill("#end", "18.4"); await p.dispatchEvent("#end", "change");
  s = await find(p);
  control = check("Canon 2.4-18.4 s abstains", s.result.status === "no_reliable_match" && s.result.req.start_sec === 2.4 && s.result.req.end_sec === 18.4 && await p.isHidden("#sides") && /No reliable match/.test(await p.textContent("#res-status")),
    { status: s.result.status, req: s.result.req });
  await p.screenshot({ path: `${out}/desktop-canon.png` });
  const tap = await p.evaluate(() => window.__tapDump()); const origin = await p.evaluate(() => performance.timeOrigin);
  await ctx.close();
  const vids = fs.existsSync(vdir) ? fs.readdirSync(vdir).filter((x) => x.endsWith(".webm")) : [];
  if (vids.length) fs.copyFileSync(path.join(vdir, vids[0]), `${out}/interaction-video.webm`);
  fs.rmSync(vdir, { recursive: true, force: true });
  let audio = { captured: false };
  if (tap) {
    fs.writeFileSync(`${out}/interaction-audio.webm`, Buffer.from(tap.b64, "base64"));
    const offset = Math.max(0, (origin + tap.startedAtMs - pageT0) / 1000);
    try { execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", `${out}/interaction-video.webm`, "-itsoffset", String(offset), "-i", `${out}/interaction-audio.webm`, "-map", "0:v", "-map", "1:a", "-c", "copy", `${out}/interaction.webm`]); } catch (e) { audio.mux_error = String(e).slice(0, 200); }
    const vd = spawnSync("ffmpeg", ["-hide_banner", "-i", `${out}/interaction-audio.webm`, "-af", "volumedetect", "-f", "null", "-"], { encoding: "utf8" });
    const m = /mean_volume: (-?[\d.]+) dB[\s\S]*max_volume: (-?[\d.]+) dB/.exec(vd.stderr || "");
    audio = { ...audio, captured: true, offset_s: +offset.toFixed(2), mean_volume_db: m ? +m[1] : null, max_volume_db: m ? +m[2] : null };
  }
  listen = check("captured Web Audio output is non-silent", audio.captured && audio.max_volume_db !== null && audio.max_volume_db > -40, audio) && listen;
  // Phone: same matched view at 390 x 844.
  const ph = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await ph.goto(url); await ph.waitForFunction(() => /3 of 3 recordings ready/.test(document.querySelector("#index-status").textContent));
  views.phone_cold = await layout(ph); await ph.screenshot({ path: `${out}/phone-cold.png` });
  const ps = await find(ph); views.phone_matched = await layout(ph); await ph.screenshot({ path: `${out}/phone-matched.png` });
  check("phone repeats the same match", ps.result.status === "matched" && ps.result.first.track_id === "papalin_air" && ps.result.first.start_sec === f.start_sec, { first: ps.result.first?.start_sec });
  await ph.close();
  for (const [k, l] of Object.entries(views)) layoutOk = check(`${k}: no horizontal overflow, one transport${k.endsWith("cold") ? ", Find above the fold" : ""}`,
    !l.overflow && l.transports === 1 && (!k.endsWith("cold") || l.findBottom <= (k.startsWith("phone") ? 844 : 860)), l) && layoutOk;
} finally { await browser.close(); }

// 5. Raw output: every M1 window through the API and through the CLI, compared byte for byte.
const api = [], cli = [];
for (const [id, track_id, start_sec, end_sec] of WINDOWS) {
  const r = await (await fetch(url + "api/search", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ track_id, start_sec, end_sec }) })).json();
  api.push({ query_id: id, result: strip(r) });
  const c = spawnSync("python3", ["-m", "theme_finder.cli", "--data", "data/real", "--config", CFG, "search", "--track", track_id, "--start", String(start_sec), "--end", String(end_sec)], { cwd: root, encoding: "utf8", maxBuffer: 1 << 26 });
  cli.push({ query_id: id, result: c.status === 0 ? strip(JSON.parse(c.stdout)) : { cli_exit: c.status, stderr: c.stderr.slice(-300) } });
}
srv.kill();
fs.writeFileSync(`${out}/raw-api.jsonl`, api.map((x) => JSON.stringify(x)).join("\n") + "\n");
fs.writeFileSync(`${out}/raw-cli.jsonl`, cli.map((x) => JSON.stringify(x)).join("\n") + "\n");
const same = api.every((x, i) => JSON.stringify(x.result) === JSON.stringify(cli[i].result));
const summary = api.map(({ query_id, result: r }) => ({ query_id, status: r.status, top: r.matches[0] ? [r.matches[0].track_id, r.matches[0].similarity, r.matches[0].start_sec, r.matches[0].end_sec, r.matches[0].strength] : null, movement: r.query_info?.melodic_movement ?? null }));
const raw = check("raw API = CLI for all 12 M1 windows", same && api.length === 12, { summary });

const five = [
  { check: "1 source rights and hashes", ok: rights },
  { check: "2 passage match and timestamp", ok: match },
  { check: "3 unrelated control abstains", ok: control },
  { check: "4 cold listening with A/B (one transport, 390 px and desktop)", ok: listen && layoutOk },
  { check: "5 reproducible raw output and recording", ok: raw && fs.existsSync(`${out}/interaction.webm`) },
];
const head = spawnSync("git", ["rev-parse", "HEAD"], { cwd: root, encoding: "utf8" }).stdout.trim();
const dirty = spawnSync("git", ["status", "--porcelain"], { cwd: root, encoding: "utf8" }).stdout.trim() !== "";
fs.writeFileSync(`${out}/receipt.json`, JSON.stringify({ candidate_revision: head, dirty, data: "data/real (3 rights-verified real recordings)", config: CFG,
  scope: "cold: empty feature cache, fresh server and browser; development demonstration on Air/Canon (seen during method choice), not a blind test",
  five, checks: sub, total_ms: Date.now() - t0 }, null, 1));
console.log(five.map((x) => `${x.ok ? "PASS" : "FAIL"} ${x.check}`).join("\n") + `\nreceipt: ${out}/receipt.json`);
process.exit(five.every((x) => x.ok) ? 0 : 1);
