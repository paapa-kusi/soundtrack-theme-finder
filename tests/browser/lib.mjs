// Shared helpers for the browser runners: loopback server launcher, Web Audio tap, check recorder.
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import fs from "node:fs"; import os from "node:os"; import path from "node:path";
const require = createRequire(import.meta.url);
export const { chromium } = require("playwright");
export const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "../..");
export const CFG = "data/real/retrieval_config.json";

export function makeChecks() {
  const sub = [];
  const check = (name, ok, detail = {}) => { sub.push({ name, ok: !!ok, detail }); console.log(`${ok ? "PASS" : "FAIL"} ${name} ${JSON.stringify(detail).slice(0, 220)}`); return !!ok; };
  return { sub, check };
}

// Starts `python3 -m theme_finder.server` on data/real with a fresh feature cache and waits until it answers.
export async function startServer({ webDir = null, fault = null, cacheDir = null, tmpDir = null, port = null } = {}) {
  const cache = cacheDir || process.env.STF_CACHE_DIR || fs.mkdtempSync(path.join(os.tmpdir(), "stf-cache-"));
  const p = port || 8900 + Math.floor(Math.random() * 90);
  const args = ["-m", "theme_finder.server", "--port", String(p), "--data-dir", "data/real", "--config", CFG, "--cache-dir", cache];
  if (webDir) args.push("--web-dir", webDir);
  if (fault) args.push("--fault", fault);
  const env = { ...process.env, ...(tmpDir ? { TMPDIR: tmpDir } : {}) };
  const proc = spawn("python3", args, { cwd: root, stdio: "ignore", env });
  const url = `http://127.0.0.1:${p}/`;
  for (let i = 0; i < 100; i++) { try { await fetch(url + "api/status"); break; } catch { await new Promise((r) => setTimeout(r, 200)); } }
  return { proc, url, port: p, cache, stop: () => proc.kill() };
}
export const waitReady = (page, n = 3) => page.waitForFunction((k) => new RegExp(`${k} of ${k} recordings ready`).test(document.querySelector("#index-status").textContent), n, { timeout: 300000 });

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
