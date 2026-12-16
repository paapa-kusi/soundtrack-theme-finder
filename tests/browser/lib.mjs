// Shared helpers for the browser runners: gallery data, loopback server launcher, Web Audio tap, check recorder.
// Environment (see README quick start): `python3` must be the project's Python (numpy, scipy, onnxruntime) with ffmpeg on PATH,
// STF_MODEL must point at the CoverHunter ONNX file, and data/soundtrack/audio must exist (python3 -m theme_finder.prepare ...).
import { createRequire } from "node:module";
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs"; import os from "node:os"; import path from "node:path";
const require = createRequire(import.meta.url);
export const { chromium } = require("playwright");
export const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "../..");
export const DATA = "data/soundtrack";
// Stored receipts keep z-scores but never the raw similarity: raw scores plus z-scores would let anyone back out the per-reference normalisation statistics (model outputs).
export const NO_RAW = (k, v) => (k === "raw_similarity" || k === "raw" ? undefined : v);
const jsonl = (f) => fs.readFileSync(path.join(root, DATA, f), "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l));
export const MANIFEST = Object.fromEntries(jsonl("manifest.jsonl").map((e) => [e.track_id, e]));
export const PAIRS = Object.fromEntries(jsonl("pairs.jsonl").map((p) => [p.pair_id, p]));
export const WAV = (id) => path.join(root, DATA, "audio", `${id}.wav`);
export const family = (id) => MANIFEST[id]?.group;
export const pair = (prefix) => Object.values(PAIRS).find((p) => p.pair_id.startsWith(prefix));
// The positives these runners use. midi=true: the target span is score-derived (pairs 1 and 2), so time tolerance is asserted;
// the others are single-reviewed, machine-assisted spans, so only the family is asserted.
export const POSITIVES = [["pair_01", true], ["pair_02", true], ["pair_05", false], ["pair_06", false], ["st_q07", false], ["st_q08", false], ["st_q09", false], ["st_q10", false]]
  .map(([prefix, midi]) => ({ ...pair(prefix), midi }));
// Time-span tolerance (MIDI-derived pairs only): returned start within 1.5 s of an annotated target or alternate span, or IoU >= 0.5 with it.
export function spanHit(p, start, end) {
  const spans = [[p.target_start_s, p.target_end_s], ...(p.alternate_target_spans || []).map((a) => [a.start_s, a.end_s])];
  const iou = (a0, a1, b0, b1) => Math.max(0, Math.min(a1, b1) - Math.max(a0, b0)) / (Math.max(a1, b1) - Math.min(a0, b0));
  return spans.some(([a, b]) => Math.abs(start - a) <= 1.5 || iou(start, end, a, b) >= 0.5);
}
export function revision() {
  const sh = (...a) => spawnSync("git", a, { cwd: root, encoding: "utf8" }).stdout.trim();
  return { candidate_revision: sh("rev-parse", "HEAD"), dirty_outside_receipts: sh("status", "--porcelain", "--", ".", ":!tests/browser/receipts") !== "" };
}

export function makeChecks() {
  const sub = [];
  const check = (name, ok, detail = {}) => { sub.push({ name, ok: !!ok, detail }); console.log(`${ok ? "PASS" : "FAIL"} ${name} ${JSON.stringify(detail, NO_RAW).slice(0, 220)}`); return !!ok; };
  return { sub, check };
}

// Starts `python3 -m theme_finder.server` on data/soundtrack (its default config) with a fresh feature cache and waits until it answers.
export async function startServer({ webDir = null, fault = null, cacheDir = null, tmpDir = null, port = null } = {}) {
  const cache = cacheDir || process.env.STF_CACHE_DIR || fs.mkdtempSync(path.join(os.tmpdir(), "stf-cache-"));
  const p = port || 8900 + Math.floor(Math.random() * 90);
  const args = ["-m", "theme_finder.server", "--port", String(p), "--data-dir", DATA, "--cache-dir", cache];
  if (webDir) args.push("--web-dir", webDir);
  if (fault) args.push("--fault", fault);
  const env = { ...process.env, ...(tmpDir ? { TMPDIR: tmpDir } : {}) };
  const proc = spawn("python3", args, { cwd: root, stdio: "ignore", env });
  const url = `http://127.0.0.1:${p}/`;
  for (let i = 0; i < 100; i++) { try { await fetch(url + "api/status"); break; } catch { await new Promise((r) => setTimeout(r, 200)); } }
  return { proc, url, port: p, cache, stop: () => proc.kill() };
}
export const waitReady = (page, n = 24) => page.waitForFunction((k) => new RegExp(`${k} of ${k} recordings ready`).test(document.querySelector("#index-status").textContent), n, { timeout: 600000 });

// Init script: every node that connects to the context destination also feeds (1) an AnalyserNode, read by
// __tapRms() for instantaneous output RMS, and (2) a MediaRecorder capture dumped by __tapDump().
export const AUDIO_TAP = `(() => {
  const orig = AudioNode.prototype.connect; window.__tap = { chunks: [], startedAt: null, an: null, buf: null };
  AudioNode.prototype.connect = function (dest, ...rest) {
    const r = orig.call(this, dest, ...rest);
    if (dest instanceof AudioDestinationNode) { const ctx = dest.context;
      if (!ctx.__tapDest) {
        const an = ctx.createAnalyser(); an.fftSize = 2048; orig.call(this, an); window.__tap.an = an; window.__tap.buf = new Float32Array(an.fftSize);
        ctx.__tapDest = ctx.createMediaStreamDestination();
        const rec = new MediaRecorder(ctx.__tapDest.stream, { mimeType: "audio/webm;codecs=opus" });
        rec.ondataavailable = (e) => { if (e.data.size) window.__tap.chunks.push(e.data); };
        rec.start(250); window.__tap.rec = rec; window.__tap.startedAt = performance.now(); }
      orig.call(this, ctx.__tapDest); }
    return r; };
  window.__tapRms = () => { const t = window.__tap; if (!t.an) return null; t.an.getFloatTimeDomainData(t.buf); let s = 0; for (const v of t.buf) s += v * v; return Math.sqrt(s / t.buf.length); };
  window.__tapDump = async () => { const t = window.__tap; if (!t.rec) return null;
    await new Promise((res) => { t.rec.onstop = res; t.rec.stop(); });
    const buf = new Uint8Array(await new Blob(t.chunks, { type: "audio/webm" }).arrayBuffer());
    let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
    return { b64: btoa(bin), startedAtMs: t.startedAt }; };
})();`;

export const st = (p) => p.evaluate(() => window.__stf.state());
export async function findAndWait(p, timeout = 300000) {
  const seq = (await st(p)).searchSeq;
  await p.click("#find");
  await p.waitForFunction((s) => { const x = window.__stf.state(); return x.searchSeq > s && x.result; }, seq, { timeout });
  return st(p);
}

// ---------- shared player checks (used by private-player.mjs and gallery-listen-slice.mjs) ----------
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// The fields commit on change (blur), exactly as typing then tabbing does; the engine takes 8 to 30 s.
export async function setSpanTyped(p, s, e) {
  await p.fill("#start", String(s)); await p.dispatchEvent("#start", "change");
  await p.fill("#end", String(e)); await p.dispatchEvent("#end", "change");
}
export const layout = (p, width) => p.evaluate((expect) => {
  const vis = [...document.querySelectorAll("button")].filter((b) => { const r = b.getBoundingClientRect(); return r.width && r.height && !b.closest("[hidden]") && !b.closest("details:not([open])"); })
    .map((b) => b.getAttribute("aria-label") || b.textContent.trim());
  return { overflow: document.documentElement.scrollWidth > (expect || window.innerWidth), scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth,
    transports: vis.filter((b) => /^(Play|Pause)$/.test(b)).length, findBottom: document.querySelector("#find").getBoundingClientRect().bottom, innerHeight: window.innerHeight };
}, width);
// Highlight geometry -> seconds, read from the rendered rectangles only (not from the app's state).
export async function alignment(p) {
  const g = await p.evaluate(() => {
    // The highlight is positioned inside the waveform's padding box (its 1 px border excluded), so measure against that box.
    const frac = (w, s) => { const E = document.querySelector(w), W = E.getBoundingClientRect(), S = document.querySelector(s).getBoundingClientRect(), x0 = W.left + E.clientLeft;
      return { l: (S.left - x0) / E.clientWidth, r: (S.right - x0) / E.clientWidth, widthPx: E.clientWidth }; };
    const canvasInk = (c) => { const k = document.querySelector(c), d = k.getContext("2d").getImageData(0, 0, k.width, k.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) n++; return n; };
    return { state: window.__stf.state(), a: frac("#wave-a", "#sel-a"), b: frac("#wave-b", "#sel-b"), ink: { a: canvasInk("#canvas-a"), b: canvasInk("#canvas-b") } };
  });
  const dA = g.state.durations.A, dB = g.state.durations.B, S = g.state.sides;
  const err = { a0: g.a.l * dA - S.A.start, a1: g.a.r * dA - S.A.end, b0: g.b.l * dB - S.B.start, b1: g.b.r * dB - S.B.end };
  const worst = Math.max(...Object.values(err).map(Math.abs));
  return { ok: worst <= 0.25 && g.ink.a > 500 && g.ink.b > 500, worst_err_s: +worst.toFixed(3), err_s: Object.fromEntries(Object.entries(err).map(([k, v]) => [k, +v.toFixed(3)])),
    px_per_s: { a: +(g.a.widthPx / dA).toFixed(2), b: +(g.b.widthPx / dB).toFixed(2) }, spans: { A: [S.A.start, S.A.end], B: [S.B.start, S.B.end] }, waveform_ink_pixels: g.ink };
}
// Toggle to B then A (and T on desktop), then tap the Web Audio graph while each side plays.
export async function verifyAB(p, label, mode) {
  const res = { label, mode, sides: {} };
  await p.focus("#find");
  const go = async (X) => { if (mode === "keys") await p.keyboard.press(X.toLowerCase()); else await p.tap(`#side-${X.toLowerCase()}`); };
  let allOk = true;
  for (const X of ["B", "A"]) {
    await go(X);
    await p.waitForFunction((x) => { const s = window.__stf.state(); return s.active === x && s.playing && !s.pending; }, X, { timeout: 30000 });  // pending = audio still loading
    await sleep(500);
    const samples = [];
    for (let i = 0; i < 10; i++) { samples.push(await p.evaluate(() => { const s = window.__stf.state(); return { rms: window.__tapRms(), pos: s.position, active: s.active, playing: s.playing }; })); await sleep(120); }
    const s = await st(p), sp = s.sides[X];
    const bufRms = await p.evaluate(([id, a, b]) => window.__stf.rms(id, a, b), [sp.trackId, sp.start, sp.end]);
    const inSpan = samples.every((x) => x.active === X && x.playing && x.pos >= sp.start - 0.05 && x.pos <= sp.end + 0.05);
    const maxRms = Math.max(...samples.map((x) => x.rms ?? 0));
    const ok = inSpan && maxRms > 0.005 && bufRms > 0.005;
    allOk = allOk && ok;
    res.sides[X] = { ok, span: [sp.start, sp.end], pos_first_last: [+samples[0].pos.toFixed(2), +samples.at(-1).pos.toFixed(2)], analyser_rms_max: +maxRms.toFixed(4), analyser_rms_samples: samples.map((x) => +(x.rms ?? 0).toFixed(4)), decoded_buffer_rms_in_span: +bufRms.toFixed(4) };
  }
  if (mode === "keys") {  // T keeps playing and flips the side
    const before = (await st(p)).active; await p.keyboard.press("t"); await sleep(400); const s = await st(p);
    res.t_key = { from: before, to: s.active, playing: s.playing }; allOk = allOk && s.active !== before && s.playing;
  }
  res.ok = allOk;
  await p.click("#play"); await p.waitForFunction(() => !window.__stf.state().playing);
  // Paused: the active playhead must sit where the state says (within 0.25 s).
  const head = await p.evaluate(() => { const s = window.__stf.state(), X = s.active.toLowerCase(), E = document.querySelector("#wave-" + X), W = E.getBoundingClientRect(), H = document.querySelector("#head-" + X).getBoundingClientRect();
    return { head_sec: ((H.left - W.left - E.clientLeft) / E.clientWidth) * s.durations[s.active], pos: s.position, visible_inactive: !document.querySelector("#head-" + (s.active === "A" ? "b" : "a")).hidden }; });
  res.playhead = { err_s: +Math.abs(head.head_sec - head.pos).toFixed(3), inactive_head_visible: head.visible_inactive };
  res.ok = res.ok && Math.abs(head.head_sec - head.pos) <= 0.25 && !head.visible_inactive;
  return res;
}
// Loop: park the playhead just before the end of B's span, play, and see it wrap back inside the span.
export async function verifyLoop(p) {
  const s = await st(p), B = s.sides.B;
  if (s.active !== "B") { await p.click("#side-b"); await p.click("#play"); await p.waitForFunction(() => !window.__stf.state().playing); }
  const box = await (await p.$("#wave-b")).boundingBox();
  await p.mouse.click(box.x + box.width * ((B.end - 0.8) / s.durations.B), box.y + box.height / 2);
  await p.click("#play"); await p.waitForFunction(() => window.__stf.state().playing);
  const first = (await st(p)).position; await sleep(2200); const later = await st(p);
  const ok = later.loop && later.playing && later.position >= B.start - 0.05 && later.position <= B.end + 0.05 && later.position < first;
  await p.click("#play"); await p.waitForFunction(() => !window.__stf.state().playing);
  return { ok, loop: later.loop, parked_at: +first.toFixed(2), after_2_2s: +later.position.toFixed(2), span: [B.start, B.end] };
}
// Open a library recording and type the phrase bounds (the same fields a listener uses).
export async function useQuery(p, trackId, start, end) {
  await p.selectOption("#track", trackId);
  await p.waitForFunction((id) => window.__stf.state().trackId === id, trackId);
  await setSpanTyped(p, start, end);
}
