// Private player acceptance (item 3), cold: node tests/browser/private-player.mjs <outDir>
// Fresh server on data/real (empty feature cache, TMPDIR pointed at an empty dir) and a fresh browser.
//   1. Regression checks for the two A/B bugs (ab-regressions.mjs).
//   2. Library match shown on both waveforms: highlight pixels -> seconds within 0.25 s of the reported spans,
//      key shift / tempo ratio / confidence equal to the engine's fields, A/B keys and buttons, loop.
//   3. Web Audio tap (AnalyserNode RMS + decoded-buffer RMS) non-silent inside the A span and the B span after toggling.
//   4. Drop your own two real files (WAV pair, MP3 pair, genuine no-match, unsupported, corrupt, failure), with
//      network, temp-dir and cache checks that nothing leaves the machine or is kept.
//   5. Desktop and 390 x 844 screenshots.
// Needs: python3 data/real/prepare.py (WAVs in data/real/audio) and the MP3s in STF_SOURCE_DIR.
import { spawnSync } from "node:child_process";
import http from "node:http";
import fs from "node:fs"; import os from "node:os"; import path from "node:path";
import { chromium, root, makeChecks, startServer, waitReady, AUDIO_TAP, st, findAndWait } from "./lib.mjs";
import { abRegressions } from "./ab-regressions.mjs";

const out = path.resolve(process.argv[2] || fs.mkdtempSync(path.join(os.tmpdir(), "stf-private-")));
fs.mkdirSync(out, { recursive: true });
const SRC = process.env.STF_SOURCE_DIR || path.join(os.homedir(), "Projects/soundtrack-theme-finder/.crew/evidence/real-pair");
const WAV = (id) => path.join(root, "data/real/audio", `${id}.wav`), MP3 = (id) => path.join(SRC, `${id}.mp3`);
const need = [WAV("debra_air"), WAV("papalin_air"), WAV("debra_kanon"), MP3("debra_air"), MP3("papalin_air")];
const missing = need.filter((f) => !fs.existsSync(f));
if (missing.length) { console.error("missing real files (run data/real/prepare.py, set STF_SOURCE_DIR):\n" + missing.join("\n")); process.exit(2); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const { sub, check } = makeChecks();
const t0 = Date.now();
const WATCH = `document.addEventListener("DOMContentLoaded", () => { const el = document.querySelector("#res-status"); window.__seen = {};
  const rec = () => { window.__seen[el.dataset.state] = el.textContent.trim(); }; new MutationObserver(rec).observe(el, { subtree: true, childList: true, characterData: true, attributes: true }); rec(); });`;
const strip = (r) => { const { a, b, ...rest } = r; return { ...rest, a: a && { ...a, peaks: undefined }, b: b && { ...b, peaks: undefined }, candidates: (r.candidates || []).map(({ path, ...c }) => c), matches: (r.matches || []).map(({ path, ...c }) => c) }; };

// ---------- helpers ----------
async function setSpanTyped(p, s, e) { for (const [id, v] of [["#end", e], ["#start", s]]) { await p.fill(id, String(v)); await p.dispatchEvent(id, "change"); } }
const layout = (p, width) => p.evaluate((expect) => {
  const vis = [...document.querySelectorAll("button")].filter((b) => { const r = b.getBoundingClientRect(); return r.width && r.height && !b.closest("[hidden]") && !b.closest("details:not([open])"); })
    .map((b) => b.getAttribute("aria-label") || b.textContent.trim());
  return { overflow: document.documentElement.scrollWidth > (expect || window.innerWidth), scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth,
    transports: vis.filter((b) => /^(Play|Pause)$/.test(b)).length, findBottom: document.querySelector("#find").getBoundingClientRect().bottom, innerHeight: window.innerHeight };
}, width);
// Highlight geometry -> seconds, read from the rendered rectangles only (not from the app's state).
async function alignment(p) {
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
async function verifyAB(p, label, mode) {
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
async function verifyLoop(p) {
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
function post(port, pathname, headers, body) {
  return new Promise((resolve, reject) => {
    const r = http.request({ host: "127.0.0.1", port, path: pathname, method: body ? "POST" : "GET", headers: { ...headers, ...(body ? { "Content-Length": body.length } : {}) } }, (res) => {
      const c = []; res.on("data", (d) => c.push(d)); res.on("end", () => resolve({ code: res.statusCode, headers: res.headers, body: Buffer.concat(c).toString() }));
    }); r.on("error", reject); if (body) r.write(body); r.end();
  });
}
function multipart(fields) {
  const bd = "----stf" + Math.random().toString(16).slice(2); const parts = [];
  for (const [k, v] of Object.entries(fields)) {
    if (typeof v === "string") parts.push(Buffer.from(`--${bd}\r\nContent-Disposition: form-data; name="${k}"\r\n\r\n${v}\r\n`));
    else parts.push(Buffer.from(`--${bd}\r\nContent-Disposition: form-data; name="${k}"; filename="${v.name}"\r\nContent-Type: application/octet-stream\r\n\r\n`), v.data, Buffer.from("\r\n"));
  }
  parts.push(Buffer.from(`--${bd}--\r\n`)); return { body: Buffer.concat(parts), type: `multipart/form-data; boundary=${bd}` };
}
const dirList = (d) => fs.existsSync(d) ? fs.readdirSync(d).sort() : [];

// ---------- run ----------
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "stf-srv-tmp-"));  // the server's TMPDIR: private files may only appear here, briefly
const cacheDir = fs.mkdtempSync(path.join(os.tmpdir(), "stf-cache-"));
const srv = await startServer({ tmpDir, cacheDir });
const browser = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
const compareResults = [], seen = {}, requests = [], errors = [], views = {};
let faultSrv = null;
const watchPage = (p, ctx) => { p.on("pageerror", (e) => errors.push(String(e).slice(0, 200))); p.on("console", (m) => { if (m.type() === "error" && !/status of 500/.test(m.text())) errors.push(m.text().slice(0, 200)); }); };  // the fault server's 500 is expected
try {
  const vdir = path.join(out, "video-raw");
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, recordVideo: { dir: vdir, size: { width: 1280, height: 860 } } });
  await ctx.addInitScript(AUDIO_TAP); await ctx.addInitScript(WATCH);
  ctx.on("request", (r) => requests.push(r.url()));
  const p = await ctx.newPage(); watchPage(p);
  p.on("response", async (r) => { if (r.url().endsWith("/api/compare")) { try { compareResults.push(strip(await r.json())); } catch {} } });
  const pageT0 = Date.now();
  await p.goto(srv.url); await waitReady(p);
  const cacheBefore = dirList(cacheDir);
  views.desktop_cold = await layout(p); await p.screenshot({ path: `${out}/desktop-library-cold.png` });

  // 1. the two A/B regressions, then the library match on both waveforms
  await abRegressions(p, check);
  let s = await findAndWait(p);
  const f = s.result.first;
  check("library: default phrase matches Papalin's repeat", s.result.status === "matched" && f.track_id === "papalin_air" && Math.abs(f.start_sec - 57.7) <= 1.5, { start: f?.start_sec, end: f?.end_sec });
  const shown = await p.evaluate(() => ({ key: document.querySelector("#m-key").textContent, tempo: document.querySelector("#m-tempo").textContent, conf: document.querySelector("#m-conf").textContent, hidden: document.querySelector("#metrics").hidden }));
  const sign = f.key_shift_semitones > 0 ? "+" : f.key_shift_semitones < 0 ? "−" : "";
  check("library: key shift, tempo ratio and confidence shown from the engine's fields", !shown.hidden && shown.key.startsWith(`${sign}${Math.abs(f.key_shift_semitones)} semitones`) && shown.tempo.startsWith(`${f.tempo_ratio.toFixed(2)}×`)
    && shown.conf.startsWith(`${f.strength === "strong" ? "Strong" : "Possible"} · ${f.similarity.toFixed(3)}`), { shown, engine: { key_shift_semitones: f.key_shift_semitones, tempo_ratio: f.tempo_ratio, similarity: f.similarity, strength: f.strength } });
  const vis = await p.evaluate(() => ["#wave-a", "#wave-b"].map((q) => { const r = document.querySelector(q).getBoundingClientRect(); return r.width > 100 && r.height > 30 && r.bottom <= window.innerHeight; }));
  check("library: Track A and Track B waveforms are both visible", vis.every(Boolean), { visible: vis });
  const al = await alignment(p); check("library: highlight pixels map to the reported spans within 0.25 s (A motif, B recurrence)", al.ok, al);
  await p.screenshot({ path: `${out}/desktop-library-matched.png` });
  const abKeys = await verifyAB(p, "library", "keys"); check("library: after A/B keys and T, Web Audio output is non-silent inside the A span and the B span", abKeys.ok, abKeys);
  const loop = await verifyLoop(p); check("library: loop wraps inside the matched phrase", loop.ok, loop);

  // 2. drop your own two real files: WAV pair, via the keyboard-operable pickers
  await p.click("#src-own");
  const ownUi = await p.evaluate(() => ({ lib: document.querySelector("#lib-pane").hidden, own: !document.querySelector("#own-pane").hidden, findDisabled: document.querySelector("#find").disabled, text: document.querySelector("#res-status .text").textContent }));
  check("own: two empty drop zones, Compare disabled until both files are in", ownUi.lib && ownUi.own && ownUi.findDisabled, ownUi);
  await p.focus("#file-a");
  const focus = await p.evaluate(() => { const z = document.querySelector("#drop-a"), c = getComputedStyle(z); return { within: z.matches(":focus-within"), outline: c.outlineStyle, width: c.outlineWidth }; });
  const chooser = p.waitForEvent("filechooser"); await p.keyboard.press("Enter"); await (await chooser).setFiles(WAV("debra_air"));
  check("own: drop zone is keyboard operable (Enter opens the picker) with a visible focus ring", focus.within && focus.outline !== "none" && parseFloat(focus.width) >= 2, focus);
  await p.waitForFunction(() => document.querySelector("#title-a").textContent === "debra_air.wav", null, { timeout: 60000 });
  await p.setInputFiles("#file-b", WAV("papalin_air"));
  await p.waitForFunction(() => document.querySelector("#title-b").textContent === "papalin_air.wav", null, { timeout: 60000 });
  await setSpanTyped(p, 9.5, 25.4);
  await p.screenshot({ path: `${out}/desktop-own-loaded.png` });
  const tCmp = Date.now(); s = await findAndWait(p); const wavMs = Date.now() - tCmp;
  const m = s.result.first, wavRes = compareResults.at(-1);
  check("own WAV pair: match found in B near 57-74 s with key shift -2", s.result.status === "matched" && m.track_id === "own:b" && Math.abs(m.start_sec - 57.2) <= 1.0 && m.key_shift_semitones === -2, { span: [m.start_sec, m.end_sec], key: m.key_shift_semitones, tempo: m.tempo_ratio, similarity: m.similarity, strength: m.strength, request_ms: wavMs });
  const log = s.own.log, ix = (x, from = 0) => log.indexOf(x, from);
  const order = [ix("decoding"), ix("ready", ix("decoding")), ix("indexing"), ix("match", ix("indexing"))];
  check("own: states go decoding -> ready -> indexing -> match", order.every((v, i) => v >= 0 && (i === 0 || v > order[i - 1])), { log });
  const ownShown = await p.evaluate(() => ({ key: document.querySelector("#m-key").textContent, tempo: document.querySelector("#m-tempo").textContent, conf: document.querySelector("#m-conf").textContent }));
  check("own: key shift, tempo ratio and confidence shown", /^−2 semitones/.test(ownShown.key) && /^\d\.\d\d×/.test(ownShown.tempo) && /^(Possible|Strong) · 0\.\d{3}/.test(ownShown.conf), ownShown);
  const al2 = await alignment(p); check("own: highlight pixels map to the reported spans within 0.25 s", al2.ok, al2);
  await p.screenshot({ path: `${out}/desktop-own-matched.png` });
  const abOwn = await verifyAB(p, "own WAV", "keys"); check("own: Web Audio output non-silent inside the A span and the B span after toggling", abOwn.ok, abOwn);

  // 3. MP3 pair: the other accepted format, decoded by the browser and by ffmpeg
  await p.setInputFiles("#file-a", MP3("debra_air")); await p.waitForFunction(() => document.querySelector("#title-a").textContent === "debra_air.mp3", null, { timeout: 60000 });
  await p.setInputFiles("#file-b", MP3("papalin_air")); await p.waitForFunction(() => document.querySelector("#title-b").textContent === "papalin_air.mp3", null, { timeout: 60000 });
  await setSpanTyped(p, 9.5, 25.4);
  s = await findAndWait(p); const m3 = s.result.first;
  check("own MP3 pair: same match as the WAV pair (+-1 s, key -2)", s.result.status === "matched" && Math.abs(m3.start_sec - m.start_sec) <= 1.0 && m3.key_shift_semitones === -2, { mp3: [m3.start_sec, m3.end_sec, m3.similarity], wav: [m.start_sec, m.end_sec, m.similarity] });
  const abMp3 = await verifyAB(p, "own MP3", "keys"); check("own MP3 pair: audio non-silent in both spans", abMp3.ok, abMp3);

  // 4. a genuine no-match: the Pachelbel Canon opening against the Bach Air
  await p.setInputFiles("#file-a", WAV("debra_kanon")); await p.waitForFunction(() => document.querySelector("#title-a").textContent === "debra_kanon.wav", null, { timeout: 60000 });
  await p.setInputFiles("#file-b", WAV("papalin_air")); await p.waitForFunction(() => document.querySelector("#title-b").textContent === "papalin_air.wav", null, { timeout: 60000 });
  await setSpanTyped(p, 2.4, 18.4);
  s = await findAndWait(p);
  const nm = await p.evaluate(() => ({ text: document.querySelector("#res-status .text").textContent, state: document.querySelector("#res-status").dataset.state, sidesHidden: document.querySelector("#sides").hidden, conf: document.querySelector("#m-conf").textContent, metrics: !document.querySelector("#metrics").hidden }));
  check("own no-match: Canon opening vs Bach Air abstains, no A/B offered", s.result.status === "no_reliable_match" && nm.state === "no-match" && nm.sidesHidden && /No reliable match/.test(nm.text) && /^Not reliable/.test(nm.conf), { ...nm, top: compareResults.at(-1).candidates[0] });
  await p.screenshot({ path: `${out}/desktop-own-nomatch.png` });

  // 5. unsupported and corrupt files: distinct from decoding and from a failed comparison; the earlier file stays
  const before = await st(p);
  const dt = await p.evaluateHandle(() => { const d = new DataTransfer(); d.items.add(new File(["not audio"], "notes.txt", { type: "text/plain" })); return d; });
  await p.dispatchEvent("#drop-b", "drop", { dataTransfer: dt });
  await p.waitForFunction(() => document.querySelector("#res-status").dataset.state === "unsupported");
  const uns = await p.evaluate(() => ({ text: document.querySelector("#res-status .text").textContent, reason: document.querySelector("#res-status").dataset.reason, drop: document.querySelector("#drop-b-status").textContent, titleB: document.querySelector("#title-b").textContent }));
  await p.screenshot({ path: `${out}/desktop-own-unsupported.png` });
  await p.setInputFiles("#file-b", { name: "broken.mp3", mimeType: "audio/mpeg", buffer: Buffer.from(Array.from({ length: 4000 }, (_, i) => (i * 7919) % 251)) });
  await p.waitForFunction(() => document.querySelector("#res-status").dataset.reason === "corrupt");
  const cor = await p.evaluate(() => ({ text: document.querySelector("#res-status .text").textContent, reason: document.querySelector("#res-status").dataset.reason, titleB: document.querySelector("#title-b").textContent }));
  check("own: unsupported (notes.txt) and corrupt (broken.mp3) files are reported distinctly and keep the loaded file", uns.reason === "unsupported" && /not an MP3 or WAV/.test(uns.text) && cor.reason === "corrupt" && /could not be decoded/.test(cor.text) && uns.titleB === "papalin_air.wav" && cor.titleB === "papalin_air.wav", { uns, cor, before: before.own.loaded });

  // 6. server-side contract: unsupported / corrupt rejected from the bytes, forged Host or Origin refused, CSP set
  const wavBytes = fs.readFileSync(WAV("papalin_air")).subarray(0, 200000);
  const post1 = async (a, b, extra = {}) => { const mp = multipart({ a, b, start_sec: "1", end_sec: "5" }); return post(srv.port, "/api/compare", { "Content-Type": mp.type, Host: `127.0.0.1:${srv.port}`, ...extra }, mp.body); };
  const rUns = JSON.parse((await post1({ name: "x.mp3", data: Buffer.from("plain text, not audio") }, { name: "y.wav", data: wavBytes })).body);
  const rCor = JSON.parse((await post1({ name: "x.wav", data: Buffer.concat([Buffer.from("RIFF\x24\x00\x00\x00WAVEfmt "), Buffer.alloc(40, 7)]) }, { name: "y.wav", data: wavBytes })).body);
  const rHost = await post(srv.port, "/api/compare", { Host: "evil.example", "Content-Type": "multipart/form-data; boundary=x" }, Buffer.alloc(0));
  const rOrigin = await post(srv.port, "/api/compare", { Host: `127.0.0.1:${srv.port}`, Origin: "http://evil.example", "Content-Type": "multipart/form-data; boundary=x" }, Buffer.alloc(0));
  const root1 = await post(srv.port, "/", { Host: `127.0.0.1:${srv.port}` });
  const csp = root1.headers["content-security-policy"] || "";
  check("server: unsupported/corrupt rejected from bytes; forged Host/Origin refused; CSP limits the page to its own origin",
    rUns.status === "unsupported_file" && rUns.code === "unsupported" && rCor.status === "unsupported_file" && rCor.code === "corrupt" && rHost.code === 403 && rOrigin.code === 403 && /default-src 'none'/.test(csp) && /connect-src 'self'/.test(csp),
    { unsupported: [rUns.status, rUns.code, rUns.which], corrupt: [rCor.status, rCor.code, rCor.which], forged_host: rHost.code, forged_origin: rOrigin.code, csp });

  // 7. privacy: no foreign request, nothing left in the temp dir, nothing new in the feature cache
  const foreign = requests.filter((u) => !(u.startsWith(srv.url) || u.startsWith("blob:") || u.startsWith("data:")));
  const cacheAfter = dirList(cacheDir), tmpLeft = dirList(tmpDir);
  check("own: no request left 127.0.0.1, the server's temp dir is empty, the shared cache gained no entry", foreign.length === 0 && tmpLeft.length === 0 && JSON.stringify(cacheAfter) === JSON.stringify(cacheBefore),
    { requests: requests.length, foreign, temp_dir_entries: tmpLeft, cache_before: cacheBefore.length, cache_after: cacheAfter.length });

  // 8. failure: a server whose search is made to fail; the UI must say "failed", not "no match" or "unsupported"
  faultSrv = await startServer({ fault: "search", cacheDir, tmpDir: fs.mkdtempSync(path.join(os.tmpdir(), "stf-fault-tmp-")) });
  const pf = await ctx.newPage(); watchPage(pf);
  await pf.goto(faultSrv.url); await waitReady(pf);
  await pf.click("#src-own"); await pf.setInputFiles("#file-a", WAV("debra_air")); await pf.waitForFunction(() => document.querySelector("#title-a").textContent === "debra_air.wav", null, { timeout: 60000 });
  await pf.setInputFiles("#file-b", WAV("papalin_air")); await pf.waitForFunction(() => document.querySelector("#title-b").textContent === "papalin_air.wav", null, { timeout: 60000 });
  await pf.click("#find"); await pf.waitForFunction(() => document.querySelector("#res-status").dataset.state === "failed", null, { timeout: 120000 });
  await pf.waitForFunction(() => document.querySelector("#alerter").textContent !== "");
  const fail = await pf.evaluate(() => ({ text: document.querySelector("#res-status .text").textContent, alert: document.querySelector("#alerter").textContent, retry: [...document.querySelectorAll("#res-actions button")].map((b) => b.textContent) }));
  await pf.screenshot({ path: `${out}/desktop-own-failed.png` });
  check("own: a failed comparison is its own state (not no-match, not unsupported) with an alert and Retry", /Comparison failed/.test(fail.text) && /Comparison failed/.test(fail.alert) && fail.retry.includes("Retry search"), fail);
  Object.assign(seen, await pf.evaluate(() => window.__seen)); await pf.close(); faultSrv.stop();
  Object.assign(seen, await p.evaluate(() => window.__seen));
  const need6 = ["decoding", "indexing", "match", "no-match", "unsupported", "failed"];
  check("own: six visibly distinct states (decoding, indexing, match, no reliable match, unsupported/corrupt, failure)", need6.every((k) => seen[k]) && new Set(need6.map((k) => seen[k])).size === 6, Object.fromEntries(need6.map((k) => [k, (seen[k] || "").slice(0, 70)])));

  const tap = await p.evaluate(() => window.__tapDump()); const origin = await p.evaluate(() => performance.timeOrigin);
  await ctx.close();
  const vids = fs.existsSync(vdir) ? fs.readdirSync(vdir).filter((x) => x.endsWith(".webm")) : [];
  if (vids.length) fs.copyFileSync(path.join(vdir, vids[0]), `${out}/interaction-video.webm`);
  fs.rmSync(vdir, { recursive: true, force: true });
  if (tap) {
    fs.writeFileSync(`${out}/interaction-audio.webm`, Buffer.from(tap.b64, "base64"));
    const vd = spawnSync("ffmpeg", ["-hide_banner", "-i", `${out}/interaction-audio.webm`, "-af", "volumedetect", "-f", "null", "-"], { encoding: "utf8" });
    const mm = /mean_volume: (-?[\d.]+) dB[\s\S]*max_volume: (-?[\d.]+) dB/.exec(vd.stderr || "");
    check("captured Web Audio output of the whole run is non-silent", !!mm && +mm[2] > -40, { mean_volume_db: mm && +mm[1], max_volume_db: mm && +mm[2], offset_s: +((origin + tap.startedAtMs - pageT0) / 1000).toFixed(2) });
  }

  // 9. phone: 390 x 844 touch, library then own files
  const pctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
  await pctx.addInitScript(AUDIO_TAP);
  pctx.on("request", (r) => requests.push(r.url()));
  const ph = await pctx.newPage(); watchPage(ph);
  await ph.goto(srv.url); await waitReady(ph);
  views.phone_cold = await layout(ph, 390); await ph.screenshot({ path: `${out}/phone-library-cold.png` });
  const ps = await findAndWait(ph); views.phone_matched = await layout(ph, 390); await ph.screenshot({ path: `${out}/phone-library-matched.png` });
  check("phone: library match equals desktop", ps.result.status === "matched" && ps.result.first.start_sec === f.start_sec, { start: ps.result.first?.start_sec });
  const alP = await alignment(ph); check("phone: highlight pixels map to the reported spans within 0.25 s", alP.ok, alP);
  const abP = await verifyAB(ph, "phone library", "buttons"); check("phone: A and B buttons play non-silent audio inside both spans", abP.ok, abP);
  await ph.tap("#src-own");
  await ph.setInputFiles("#file-a", WAV("debra_air")); await ph.waitForFunction(() => document.querySelector("#title-a").textContent === "debra_air.wav", null, { timeout: 60000 });
  await ph.setInputFiles("#file-b", WAV("papalin_air")); await ph.waitForFunction(() => document.querySelector("#title-b").textContent === "papalin_air.wav", null, { timeout: 60000 });
  await setSpanTyped(ph, 9.5, 25.4);
  views.phone_own_loaded = await layout(ph, 390); await ph.screenshot({ path: `${out}/phone-own-loaded.png` });
  const pso = await findAndWait(ph); views.phone_own_matched = await layout(ph, 390); await ph.screenshot({ path: `${out}/phone-own-matched.png` });
  check("phone: own WAV pair matches as on desktop", pso.result.status === "matched" && Math.abs(pso.result.first.start_sec - m.start_sec) <= 0.5, { start: pso.result.first?.start_sec });
  const alPo = await alignment(ph); check("phone: own-file highlight pixels map to the reported spans within 0.25 s", alPo.ok, alPo);
  const abPo = await verifyAB(ph, "phone own", "buttons"); check("phone: own-file A/B buttons play non-silent audio inside both spans", abPo.ok, abPo);
  await pctx.close();
  for (const [k, l] of Object.entries(views)) check(`${k}: no horizontal overflow, one Play/Pause${k.endsWith("cold") ? ", Find above the fold" : ""}`, !l.overflow && l.transports === 1 && (!k.endsWith("cold") || l.findBottom <= l.innerHeight), l);
  check("no page errors or console errors", errors.length === 0, { errors: errors.slice(0, 5) });
  const foreign2 = requests.filter((u) => !(u.startsWith(srv.url) || (faultSrv && u.startsWith(faultSrv.url)) || u.startsWith("blob:") || u.startsWith("data:")));
  check("whole run (desktop and phone): every request stayed on 127.0.0.1", foreign2.length === 0, { requests: requests.length, foreign: foreign2.slice(0, 5) });
} catch (e) { check("runner completed", false, { error: String(e).slice(0, 400), stack: String(e.stack).split("\n").slice(1, 3).join(" | ") }); }
finally { await browser.close(); srv.stop(); faultSrv?.stop(); }

fs.writeFileSync(`${out}/drop-flow-results.json`, JSON.stringify(compareResults, null, 1));
const head = spawnSync("git", ["rev-parse", "HEAD"], { cwd: root, encoding: "utf8" }).stdout.trim();
const dirty = spawnSync("git", ["status", "--porcelain", "--", ".", ":!tests/browser/receipts"], { cwd: root, encoding: "utf8" }).stdout.trim() !== "";
const allOk = sub.every((x) => x.ok);
fs.writeFileSync(`${out}/receipt.json`, JSON.stringify({ candidate_revision: head, dirty_outside_receipts: dirty, command: "node tests/browser/private-player.mjs <outDir>", data: "data/real WAVs (prepare.py) and the three source MP3s",
  scope: "cold: fresh server, empty feature cache, fresh browser; development demonstration on Air/Canon (seen during method choice); no human listened, headless Chromium plays to a null sink",
  all_ok: allOk, checks: sub, total_ms: Date.now() - t0 }, null, 1));
console.log(`${allOk ? "PASS" : "FAIL"} ${sub.filter((x) => x.ok).length}/${sub.length} checks; receipt: ${out}/receipt.json`);
process.exit(allOk ? 0 : 1);
