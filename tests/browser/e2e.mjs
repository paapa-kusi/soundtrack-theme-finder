// Real-browser acceptance journey (Chromium via Playwright, real Web Audio playback).
// Usage: STF_URLS='{"main":...,"empty":...,"slow":...,"unavailable":...,"fault":...}' STF_OUT=dir node tests/browser/e2e.mjs
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const URLS = JSON.parse(process.env.STF_URLS);
const OUT = process.env.STF_OUT;
const ANN = fs.readFileSync(process.env.STF_ANNOTATIONS, "utf8").trim().split("\n").map((l) => JSON.parse(l));
fs.mkdirSync(path.join(OUT, "screens"), { recursive: true });

const checks = [];
function check(name, ok, details = {}) { checks.push({ name, ok: !!ok, ...details }); console.log(`${ok ? "PASS" : "FAIL"} ${name} ${JSON.stringify(details)}`); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const st = (page) => page.evaluate(() => window.__stf.state());
const statusText = (page) => page.locator("#res-status .text").textContent();
async function waitResult(page, seq) { await page.waitForFunction((s) => { const x = window.__stf.state(); return x.result && x.searchSeq >= s && document.querySelector("#results").getAttribute("aria-busy") === "false"; }, seq, { timeout: 15000 }); }
async function selectTrack(page, id) { await page.click(`.track[data-track="${id}"]`); }
async function typeSpan(page, a, b) {
  const cur = (await st(page)).span;
  if (a >= cur.end) {  // moving later: set the end first so the two fields never cross
    await page.focus("#end"); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.type(String(b)); await page.keyboard.press("Tab");
  }
  await page.focus("#start"); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.type(String(a)); await page.keyboard.press("Tab");
  await page.focus("#end"); await page.keyboard.press("ControlOrMeta+A"); await page.keyboard.type(String(b)); await page.keyboard.press("Tab");
}
async function tabTo(page, id, max = 25) {
  for (let i = 0; i < max; i++) { if (await page.evaluate((x) => document.activeElement?.id === x, id)) return true; await page.keyboard.press("Tab"); }
  return false;
}
async function find(page) { const seq = (await st(page)).searchSeq + 1; await page.click("#find"); await waitResult(page, seq); return st(page); }

const browser = await chromium.launch();
// Test-only audio capture: everything the page connects to its AudioContext destination is also
// recorded through MediaRecorder, so the capture carries the browser's real Web Audio output.
const AUDIO_TAP = `(() => {
  const orig = AudioNode.prototype.connect;
  window.__tap = { chunks: [], startedAt: null };
  AudioNode.prototype.connect = function (dest, ...rest) {
    const r = orig.call(this, dest, ...rest);
    if (dest instanceof AudioDestinationNode) {
      const ctx = dest.context;
      if (!ctx.__tapDest) {
        ctx.__tapDest = ctx.createMediaStreamDestination();
        const rec = new MediaRecorder(ctx.__tapDest.stream, { mimeType: "audio/webm;codecs=opus" });
        rec.ondataavailable = (e) => { if (e.data.size) window.__tap.chunks.push(e.data); };
        rec.start(250); window.__tap.rec = rec; window.__tap.startedAt = performance.now();
      }
      orig.call(this, ctx.__tapDest);
    }
    return r;
  };
  window.__tapDump = async () => {
    const t = window.__tap; if (!t.rec) return null;
    await new Promise((res) => { t.rec.onstop = res; t.rec.stop(); });
    const buf = new Uint8Array(await new Blob(t.chunks, { type: "audio/webm" }).arrayBuffer());
    let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
    return { b64: btoa(bin), startedAtMs: t.startedAt };
  };
})();`;
const videoDir = path.join(OUT, "video-raw");
const errors = [];

// ---------------- Desktop journey, recorded ----------------
const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, recordVideo: { dir: videoDir, size: { width: 1280, height: 860 } } });
await ctx.addInitScript(AUDIO_TAP);
const page = await ctx.newPage();
page.on("pageerror", (e) => errors.push(String(e)));
const pageT0 = Date.now();
await page.goto(URLS.main);
await page.waitForFunction(() => /ready/.test(document.querySelector("#index-status").textContent));
let s = await st(page);
check("no autoplay on load", !s.playing && s.ctxState === "none", { playing: s.playing, ctx: s.ctxState });
const bossAnn = ANN.filter((a) => a.track_id === "lantern_boss").map((a) => a.start_sec);
const onsetOf = (r) => (r && r.first ? Math.min(...bossAnn.map((a) => Math.abs(a - r.first.start_sec))) : null);

// Fresh listener: the very first click on Find, with the opening selection untouched.
const opening = { track: s.trackId, span: s.span, source: s.spanSource, cue: await page.locator("#span-len").textContent() };
await sleep(600);
let seq = s.searchSeq + 1;
await page.click("#find");
await waitResult(page, seq);
s = await st(page);
const freshActions = await page.locator("#res-actions button").allTextContents();
const freshOk = s.result.status === "matched"
  ? s.result.first.track_id === "lantern_boss" && onsetOf(s.result) <= 1.0
  : s.result.status === "no_reliable_match" && freshActions.length > 0;
check("first fresh click on the untouched opening selection returns the labeled arrangement or abstains with a widening path",
  freshOk && s.result.first?.track_id !== "harbor_lookalike" && opening.source === "featured",
  { opening, status: s.result.status, first: s.result.first?.track_id, start: s.result.first?.start_sec, strength: s.result.first?.strength, onset_error_s: onsetOf(s.result), actions: freshActions });
await sleep(1200);

// Former opening crop (0-6 s, mostly the shared chord intro): the decoy must be rejected in the UI too.
await typeSpan(page, 0, 6);
s = await find(page);
const crop = s.result;
const cropText = await statusText(page);
const cropActions = await page.locator("#res-actions button").allTextContents();
const cropClosest = await page.locator("#closest-list").textContent();
check("mixed 0-6 s crop: Harbor Lights is not admitted; explicit no-match with raw scores and a selection path",
  crop.first?.track_id !== "harbor_lookalike" && (crop.status === "no_reliable_match" ? /No reliable match/.test(cropText) && cropActions.some((x) => /first phrase/.test(x)) : crop.first?.track_id === "lantern_boss")
  && /Harbor Lights .*similarity 0\.\d+ \(below/.test(cropClosest),
  { status: crop.status, first: crop.first?.track_id, text: cropText, actions: cropActions, closest: cropClosest });
await page.screenshot({ path: path.join(OUT, "screens", "desktop-mixed-crop-no-match.png"), fullPage: true });
await sleep(1500);
seq = (await st(page)).searchSeq + 1;
await page.locator("#res-actions button", { hasText: "first phrase" }).click();
await waitResult(page, seq);
s = await st(page);
check("selection path from the abstention reaches the labeled return", s.result.status === "matched" && s.result.first.track_id === "lantern_boss", { status: s.result.status, req: s.result.req });
await sleep(1200);

// Keyboard-only span selection and search.
await selectTrack(page, "lantern_piano");
await typeSpan(page, 2.9, 8.6);
check("keyboard reaches Find by Tab", await tabTo(page, "find"));
const focusOutline = await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle);
check("focus is visible on Find", focusOutline !== "none", { outline: focusOutline });
const t0 = Date.now();
seq = (await st(page)).searchSeq + 1;
await page.keyboard.press("Enter");
await waitResult(page, seq);
const clickToResult = Date.now() - t0;
s = await st(page);
const onsetErr = s.result.first ? Math.min(...bossAnn.map((a) => Math.abs(a - s.result.first.start_sec))) : null;
check("known cross-track return: first admitted is the boss arrangement within 1 s", s.result.status === "matched" && s.result.first.track_id === "lantern_boss" && onsetErr <= 1.0,
  { status: s.result.status, first: s.result.first?.track_id, start: s.result.first?.start_sec, onset_error_s: onsetErr, key_shift: s.result.first?.key_shift_semitones, tempo_ratio: s.result.first?.tempo_ratio, click_to_result_ms: clickToResult });
await sleep(150);
const ann1 = await page.locator("#announcer").textContent();
check("result announced in live region", /match/i.test(ann1), { announcement: ann1 });
s = await st(page);
check("no autoplay after search", !s.playing);
await page.screenshot({ path: path.join(OUT, "screens", "desktop-matched.png"), fullPage: true });

// Play A, switch A->B and B->A, check phase within 250 ms of mapped time.
await page.focus("#cmp-play"); await page.keyboard.press("Enter");
await page.waitForFunction(() => window.__stf.state().playing);
await sleep(1500);
async function measureSwitch(target) {
  return page.evaluate(async (tgt) => {
    const b = window.__stf.state();
    document.querySelector(tgt === "B" ? "#side-b" : "#side-a").click();
    await new Promise((r) => setTimeout(r, 60));
    const a = window.__stf.state();
    const from = b.sides[b.active], to = a.sides[a.active];
    const phase = Math.min(1, Math.max(0, (b.position - from.start) / (from.end - from.start)));
    const mapped = to.start + phase * (to.end - to.start);
    const dt = a.ctxTime - b.ctxTime;
    return { from: b.active, to: a.active, before: b.position, after: a.position, mapped, dt, error_s: Math.abs(a.position - dt - mapped), playing: a.playing, loop: a.loop };
  }, target);
}
const ab = await measureSwitch("B");
check("A to B keeps phrase position within 250 ms", ab.to === "B" && ab.error_s <= 0.25 && ab.playing, ab);
const rmsB = await page.evaluate(() => { const x = window.__stf.state().sides.B; return window.__stf.rms(x.trackId, x.start, x.end); });
check("matched span B is decoded and audible", rmsB > 0.01, { rms: rmsB });
await sleep(1200);
const ba = await measureSwitch("A");
check("B to A keeps phrase position within 250 ms", ba.to === "A" && ba.error_s <= 0.25 && ba.playing, ba);
await page.keyboard.press("t"); // shortcut, focus is inside the comparison
await sleep(100);
s = await st(page);
check("T shortcut switches side", s.active === "B" && s.playing, { active: s.active });

// Loop: on B, the position must wrap back to the phrase start.
const side = s.sides.B; const len = side.end - side.start;
let maxPos = 0, wrapped = false, prev = s.position, afterWrap = null;
const tEnd = Date.now() + (len + 1.0) * 1000;
while (Date.now() < tEnd) { const x = await st(page); maxPos = Math.max(maxPos, x.position); if (x.position < prev - 0.5) { wrapped = true; afterWrap = x.position; } prev = x.position; await sleep(40); }
check("loop resets to the same phrase", wrapped && maxPos <= side.end + 0.05 && afterWrap - side.start < 0.4, { wrapped, max_pos: maxPos, span: [side.start, side.end], after_wrap: afterWrap });

// Pause, then switch while paused: stays paused, maps position.
await page.click("#cmp-play"); await sleep(100);
const p1 = await st(page);
await page.click("#side-a"); await sleep(100);
const p2 = await st(page);
const ph1 = (p1.position - p1.sides.B.start) / (p1.sides.B.end - p1.sides.B.start), ph2 = (p2.position - p2.sides.A.start) / (p2.sides.A.end - p2.sides.A.start);
check("pause stays stable across a switch and keeps phase", !p1.playing && !p2.playing && Math.abs(ph1 - ph2) < 0.01, { phase_b: ph1, phase_a: ph2 });
await page.screenshot({ path: path.join(OUT, "screens", "desktop-compare.png"), fullPage: true });

// No-match and lookalike queries.
await selectTrack(page, "ember_waltz"); await typeSpan(page, 1.4, 6.8);
s = await find(page);
const nmText = await statusText(page);
check("genuine no-match shows explicit no-match state", s.result.status === "no_reliable_match" && /No reliable match/.test(nmText) && await page.locator("text=Widen phrase").count() === 1, { status: s.result.status, text: nmText });
await page.screenshot({ path: path.join(OUT, "screens", "desktop-no-match.png"), fullPage: true });
await selectTrack(page, "harbor_lookalike"); await typeSpan(page, 2.9, 8.6);
s = await find(page);
check("same-harmony lookalike query is not admitted", s.result.status === "no_reliable_match", { status: s.result.status });

// Late response for an expired selection must not replace the newer one.
let delayed = false;
await page.route("**/api/search", async (route) => { if (!delayed) { delayed = true; await sleep(1500); } await route.continue(); });
await selectTrack(page, "lantern_piano"); await typeSpan(page, 2.9, 8.6);
await page.click("#find");
await sleep(150);
await typeSpan(page, 14.3, 20.0);
seq = (await st(page)).searchSeq + 1;
await page.click("#find");
await waitResult(page, seq);
await sleep(1800);
s = await st(page);
check("late response for an older selection is ignored", s.result.req.start_sec === 14.3 && s.result.status === "no_reliable_match", { shown_req: s.result.req, status: s.result.status });
await page.unroute("**/api/search");

// V2 regression: abandoning a search by changing tracks, with NO replacement search, must settle the UI.
// Hold a real search response, switch track past the 300 ms loading timer, then release the held reply.
{
  let routed, release, fulfilled = "not attempted";
  const arrived = new Promise((r) => { routed = r; });
  const gate = new Promise((r) => { release = r; });
  await page.route("**/api/search", async (route) => {
    const response = await route.fetch();
    routed();
    await gate;
    try { await route.fulfill({ response }); fulfilled = "delivered"; } catch (e) { fulfilled = "request already cancelled by the page"; }
  });
  await selectTrack(page, "lantern_piano"); await typeSpan(page, 2.9, 8.6);
  const seqBefore = (await st(page)).searchSeq;
  await page.click("#find");
  await arrived;
  const busyDuring = await page.locator("#results").getAttribute("aria-busy");
  await selectTrack(page, "ember_waltz");
  await sleep(350);
  const view = () => page.evaluate(() => ({ result: window.__stf.state().result, searchSeq: window.__stf.state().searchSeq,
    busy: document.querySelector("#results").getAttribute("aria-busy"), status: document.querySelector("#res-status").textContent.trim(),
    announcer: document.querySelector("#announcer").textContent, matches: document.querySelectorAll("#matches li").length }));
  const held = await view();
  release();
  await sleep(400);
  const after = await view();
  const settled = (v) => v.result === null && v.busy === "false" && !/Searching/.test(v.status) && !/Searching/.test(v.announcer) && v.matches === 0;
  check("abandoned search (track change, no new query) clears busy, stale status and announcement, and ignores the held reply",
    busyDuring === "true" && settled(held) && settled(after) && after.searchSeq > seqBefore,
    { busy_during: busyDuring, while_held: held, after_release: after, held_reply: fulfilled });
  await page.unroute("**/api/search");
  // A new search after the abandoned one still shows normal loading and completes.
  await typeSpan(page, 1.4, 6.8);
  await page.route("**/api/search", async (route) => { await sleep(700); await route.continue(); });
  const nseq = (await st(page)).searchSeq + 1;
  await page.click("#find");
  await sleep(450);
  const loading = await page.evaluate(() => ({ busy: document.querySelector("#results").getAttribute("aria-busy"), status: document.querySelector("#res-status").textContent.trim() }));
  await waitResult(page, nseq);
  await page.unroute("**/api/search");
  const r = await st(page);
  check("new search after an abandoned one shows normal loading and completes", loading.busy === "true" && /Searching/.test(loading.status)
    && r.result.status === "no_reliable_match" && r.result.req.track_id === "ember_waltz", { loading, status: r.result.status });
}

// Accessibility basics: named controls, live region present.
const unnamed = await page.evaluate(() => [...document.querySelectorAll("button, input, summary")].filter((el) => {
  if (el.closest("[hidden]")) return false;
  const lab = el.getAttribute("aria-label") || el.textContent.trim() || (el.id && document.querySelector(`label[for="${el.id}"]`)?.textContent) || el.closest("label")?.textContent;
  return !lab || !lab.trim();
}).map((el) => el.outerHTML.slice(0, 80)));
check("all visible controls have accessible names", unnamed.length === 0, { unnamed });
check("polite live region and alert region exist", await page.locator("[aria-live=polite]#announcer").count() === 1 && await page.locator("[role=alert]#alerter").count() === 1);
const rightsNote = await page.locator("#rights-note").textContent();
const credit = await page.locator("#track-credit").textContent();
check("rights wording separates local demo use from the pending public CC0 dedication",
  /locally/.test(rightsNote) && /pending owner confirmation/.test(rightsNote) && /pending/.test(credit) && !/\(CC0-1\.0\)/.test(rightsNote), { rightsNote, credit });
const tap = await page.evaluate(() => window.__tapDump());
const navStartWall = await page.evaluate(() => performance.timeOrigin);
await ctx.close();
const vids = fs.existsSync(videoDir) ? fs.readdirSync(videoDir).filter((f) => f.endsWith(".webm")) : [];
if (vids.length) { fs.copyFileSync(path.join(videoDir, vids[0]), path.join(OUT, "interaction-video.webm")); }
fs.rmSync(videoDir, { recursive: true, force: true });
let audioInfo = { captured: false };
if (tap) {
  fs.writeFileSync(path.join(OUT, "interaction-audio.webm"), Buffer.from(tap.b64, "base64"));
  // audio starts when the page first connects to its destination; video starts at context creation (about pageT0)
  const offset = Math.max(0, (navStartWall + tap.startedAtMs - pageT0) / 1000);
  audioInfo = { captured: true, bytes: Buffer.from(tap.b64, "base64").length, offset_s: Math.round(offset * 100) / 100, offset_note: "approximate: video clock starts at context creation, audio at the first Web Audio connection" };
  try {
    const { execFileSync } = await import("node:child_process");
    execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", path.join(OUT, "interaction-video.webm"), "-itsoffset", String(offset), "-i", path.join(OUT, "interaction-audio.webm"),
      "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy", path.join(OUT, "interaction.webm")]);
    const { spawnSync } = await import("node:child_process");
    const vd = spawnSync("ffmpeg", ["-hide_banner", "-i", path.join(OUT, "interaction-audio.webm"), "-af", "volumedetect", "-f", "null", "-"], { encoding: "utf8" });
    audioInfo.volumedetect = vd.stderr;
  } catch (e) { audioInfo.mux_error = String(e).slice(0, 300); audioInfo.volumedetect = String(e.stderr || "").slice(-600); }
  const m = /mean_volume: (-?[\d.]+) dB[\s\S]*max_volume: (-?[\d.]+) dB/.exec(audioInfo.volumedetect || "");
  audioInfo.mean_volume_db = m ? Number(m[1]) : null; audioInfo.max_volume_db = m ? Number(m[2]) : null;
  delete audioInfo.volumedetect;
}
if (!fs.existsSync(path.join(OUT, "interaction.webm")) && fs.existsSync(path.join(OUT, "interaction-video.webm"))) fs.copyFileSync(path.join(OUT, "interaction-video.webm"), path.join(OUT, "interaction.webm"));
check("interaction recording saved (span, search, mixed-crop no-match, A/B)", fs.existsSync(path.join(OUT, "interaction.webm")));
check("recording carries the browser's Web Audio output (non-silent)", audioInfo.captured && audioInfo.mean_volume_db !== null && audioInfo.mean_volume_db > -60, audioInfo);

// ---------------- Mobile journey with touch ----------------
const mctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
const m = await mctx.newPage();
m.on("pageerror", (e) => errors.push(String(e)));
await m.goto(URLS.main);
await m.waitForFunction(() => /ready/.test(document.querySelector("#index-status").textContent));
await m.tap('.track[data-track="lantern_piano"]');
const box = await m.locator("#wave").boundingBox();
const cdp = await mctx.newCDPSession(m);
const y = box.y + box.height / 2, x0 = box.x + box.width * (2.9 / 41.0), x1 = box.x + box.width * (8.6 / 41.0);
await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: x0, y }] });
for (let i = 1; i <= 8; i++) await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: x0 + ((x1 - x0) * i) / 8, y }] });
await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
await sleep(200);
let ms = await st(m);
check("touch drag on waveform marks a phrase", Math.abs(ms.span.start - 2.9) < 0.6 && Math.abs(ms.span.end - 8.6) < 0.6, { span: ms.span });
const mseq = ms.searchSeq + 1;
await m.tap("#find"); await waitResult(m, mseq);
ms = await st(m);
check("mobile search finds the boss arrangement", ms.result.status === "matched" && ms.result.first.track_id === "lantern_boss", { status: ms.result.status });
await m.tap("#cmp-play"); await m.waitForFunction(() => window.__stf.state().playing); await sleep(800);
await m.tap("#toggle"); await sleep(100);
ms = await st(m);
check("mobile tap A/B switch while playing", ms.active === "B" && ms.playing, { active: ms.active });
const hscroll = await m.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
check("no horizontal page scroll at 390 px", hscroll <= 1, { overflow_px: hscroll });
await m.tap("#cmp-play");
await m.screenshot({ path: path.join(OUT, "screens", "mobile-compare.png"), fullPage: true });
await mctx.close();

// ---------------- Failure taxonomy in the real UI ----------------
const messages = {};
async function failurePage(name, url, fn) {
  const c = await browser.newContext({ viewport: { width: 1280, height: 860 } });
  const p = await c.newPage(); p.on("pageerror", (e) => errors.push(String(e)));
  await p.goto(url); await sleep(500);
  try { await fn(p); } catch (e) { check(`${name} journey ran`, false, { error: String(e) }); }
  await p.screenshot({ path: path.join(OUT, "screens", `state-${name}.png`), fullPage: true });
  await c.close();
}
await failurePage("empty", URLS.empty, async (p) => {
  const pill = await p.locator("#index-status").textContent();
  const lib = await p.locator("#library").textContent();
  messages.empty = pill;
  check("empty index has its own state", /empty/i.test(pill) && /No recordings yet/.test(lib), { pill });
});
await failurePage("indexing", URLS.slow, async (p) => {
  const pill = await p.locator("#index-status").textContent();
  const note = await p.locator("#find-note").textContent();
  const disabled = await p.locator("#find").isDisabled();
  messages.indexing = pill;
  check("in-progress index shows progress and blocks search with a reason", /Preparing library/.test(pill) && disabled && /still being prepared/.test(note), { pill, note });
});
await failurePage("unavailable", URLS.unavailable, async (p) => {
  await p.waitForFunction(() => /ready/.test(document.querySelector("#index-status").textContent));
  const row = await p.locator('.track[data-track="lantern_boss"]').textContent();
  await selectTrack(p, "lantern_boss");
  const text = await statusText(p);
  messages.unavailable = text;
  check("missing source audio is marked unavailable and cannot be played", /Unavailable/.test(row) && /unavailable/.test(text) && await p.locator("#play").isDisabled(), { row, text });
  await selectTrack(p, "lantern_piano"); await typeSpan(p, 2.9, 8.6);
  const r = await find(p);
  check("search still works without the missing track and never returns it", r.result.status === "no_reliable_match", { status: r.result.status });
});
await failurePage("failed", URLS.fault, async (p) => {
  await p.waitForFunction(() => /ready/.test(document.querySelector("#index-status").textContent));
  await selectTrack(p, "lantern_piano"); await typeSpan(p, 2.9, 8.6);
  const r = await find(p);
  const text = await statusText(p);
  messages.failed = text;
  await sleep(100);
  const alertText = await p.locator("#alerter").textContent();
  check("internal failure shows search-failed with error id, retry and alert", r.result.status === "failed" && /Error id/.test(text) && await p.locator("text=Retry search").count() === 1 && /failed/i.test(alertText), { text });
});
messages.no_match = nmText;
const vals = Object.values(messages);
check("failure and empty messages are distinct", new Set(vals).size === vals.length, { messages });
check("no page errors", errors.length === 0, { errors });

await browser.close();
const out = { ok: checks.every((c) => c.ok), checks, audio: audioInfo, browser: "chromium (Playwright 1.65.2, headless)",
  notes: ["Audio plays through Chromium's headless audio sink; timing comes from AudioContext.currentTime.",
          "interaction.webm muxes Playwright's video with a MediaRecorder capture of the page's Web Audio destination (test-only instrumentation). It proves the audio graph output, not speaker output; A/V offset is approximate.",
          "axe-core was not run (not installed); accessibility checks here are named controls, live regions, focus outline and keyboard flow."] };
fs.writeFileSync(path.join(OUT, "e2e-results.json"), JSON.stringify(out, null, 1));
process.exit(out.ok ? 0 : 1);
