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
check("polite live region and separate search and playback alert regions exist", await page.locator("[aria-live=polite]#announcer").count() === 1
  && await page.locator("[role=alert]#alerter").count() === 1 && await page.locator("[role=alert]#play-alerter").count() === 1);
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

// ---------------- Query identity lifecycle (V3 regression) ----------------
// A new track or changed phrase bounds is a new query. Whatever belonged to the old one (stored result,
// match rows, closest candidates, actions, evidence, comparison and its playback, pending request,
// busy flag, announcement) must go, with or without a search in flight, and a held reply delivered
// later must not bring any of it back. Every case below reuses the real server response, held in place.
{
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 } });
  const apiSearch = async (req) => (await fetch(new URL("api/search", URLS.main), { method: "POST",
    headers: { "Content-Type": "application/json" }, body: JSON.stringify(req) })).json();
  const view = (p) => p.evaluate(() => { const x = window.__stf.state(); return {
    result: x.result, mode: x.mode, playing: x.playing, span: x.span, searchSeq: x.searchSeq,
    busy: document.querySelector("#results").getAttribute("aria-busy"),
    status: document.querySelector("#res-status .text").textContent, announcer: document.querySelector("#announcer").textContent,
    alerter: document.querySelector("#alerter").textContent,
    rows: document.querySelectorAll("#matches li").length, actions: document.querySelectorAll("#res-actions button").length,
    closestHidden: document.querySelector("#closest").hidden, closestItems: document.querySelectorAll("#closest-list li").length,
    evidence: document.querySelector("#evidence-body").textContent, evidenceOpen: document.querySelector("#evidence").open,
    compareHidden: document.querySelector("#compare").hidden }; });
  const clean = (v) => v.result === null && v.busy === "false" && v.mode === "single" && v.rows === 0 && v.actions === 0
    && v.closestHidden && v.closestItems === 0 && v.compareHidden && !/Lantern Siege|matched|similarity/i.test(v.evidence)
    && !/Searching|match|cancel/i.test(v.status) && !/Searching|match|Lantern Siege/i.test(v.announcer) && v.alerter === "";
  async function openPage() {
    const p = await ctx.newPage(); p.on("pageerror", (e) => errors.push(String(e)));
    await p.goto(URLS.main);
    await p.waitForFunction(() => !document.querySelector("#find").disabled && window.__stf.state().trackId === "lantern_piano");
    const sp = (await st(p)).span;
    if (sp.start !== 2.9 || sp.end !== 8.6) await typeSpan(p, 2.9, 8.6);
    return p;
  }
  // Holds the next real search response until release(); records whether delivery reached the page.
  async function holdNext(p) {
    let routed, release, finished; const h = { outcome: "not attempted" };
    const arrived = new Promise((r) => { routed = r; }); const gate = new Promise((r) => { release = r; });
    const done = new Promise((r) => { finished = r; });
    const handler = async (route) => {
      const response = await route.fetch(); routed(); await gate;
      try { await route.fulfill({ response }); h.outcome = "delivered"; } catch (e) { h.outcome = "request already cancelled by the page"; }
      finished();
    };
    await p.route("**/api/search", handler);
    h.arrived = arrived; h.release = async () => { release(); await done; await p.unroute("**/api/search", handler); };
    return h;
  }
  const nudgeLater = (p) => p.getByRole("button", { name: "Start half a second later" }).click();
  const nudgeEarlier = (p) => p.getByRole("button", { name: "Start half a second earlier" }).click();
  async function abandonWithHeldReply(p) {
    const h = await holdNext(p);
    await p.click("#find");
    await h.arrived;
    await p.waitForFunction(() => /Searching/.test(document.querySelector("#res-status .text").textContent));
    const atStart = await view(p);
    await nudgeLater(p);
    await sleep(350);                  // past the old 300 ms loading timer
    const held = await view(p);
    await h.release();
    await sleep(300);
    return { atStart, held, after: await view(p), reply: h.outcome };
  }
  async function freshAbstains(p) {
    const r = await find(p); const v = await view(p);
    const api = await apiSearch({ track_id: "lantern_piano", start_sec: 3.4, end_sec: 8.6 });
    return { ok: r.result.status === "no_reliable_match" && r.result.req.start_sec === 3.4 && r.result.req.end_sec === 8.6
      && api.status === r.result.status && /No reliable match/.test(v.status) && v.rows === 0 && v.compareHidden
      && /no_reliable_match/.test(v.evidence), status: r.result.status, req: r.result.req, api: api.status, top: api.candidates?.[0]?.similarity };
  }

  // 1. First search ever, abandoned by a nudge while its reply is held.
  {
    const p = await openPage();
    const r = await abandonWithHeldReply(p);
    check("query identity: first search abandoned by a phrase nudge settles and ignores the held reply",
      r.atStart.busy === "true" && clean(r.held) && clean(r.after) && r.after.span.start === 3.4, r);
    const f = await freshAbstains(p);
    check("query identity: fresh 3.4-8.6 search after the abandoned first search abstains like the API", f.ok, f);
    await p.close();
  }
  // 2. Exact V3 reproduction: default match, open evidence, repeat, nudge 2.9 -> 3.4, hold past 300 ms, deliver.
  {
    const p = await openPage();
    const m = await find(p);
    await p.getByText("Why these matched", { exact: true }).click();
    const before = await view(p);
    const matched = m.result.status === "matched" && m.result.first.track_id === "lantern_boss" && /Lantern Siege/.test(before.evidence) && before.evidenceOpen;
    const r = await abandonWithHeldReply(p);
    const s0 = r.atStart;
    check("query identity: starting a repeat search drops the previous outcome, evidence and comparison at once",
      matched && s0.busy === "true" && s0.result === null && s0.rows === 0 && s0.actions === 0 && s0.closestHidden && s0.compareHidden
        && /Searching/.test(s0.status) && !/Lantern Siege|similarity|matched/i.test(s0.evidence), { matched, at_start: s0 });
    check("query identity: V3 repro (repeat after match, nudge to 3.4, held reply delivered late) leaves no stale result or evidence",
      matched && clean(r.held) && clean(r.after) && r.after.span.start === 3.4 && r.after.span.end === 8.6,
      { held: r.held, after: r.after, reply: r.reply });
    const f = await freshAbstains(p);
    check("query identity: V3 repro fresh 3.4-8.6 search correctly abstains", f.ok, f);
    await nudgeEarlier(p);
    const rec = await find(p); const rv = await view(p);
    check("query identity: recovery search at 2.9-8.6 matches Lantern Siege again with matching evidence",
      rec.result.status === "matched" && rec.result.first.track_id === "lantern_boss" && rec.result.first.start_sec === 4
        && !rv.compareHidden && rv.rows >= 1 && /Lantern Siege/.test(rv.evidence) && /matched/.test(rv.evidence),
      { status: rec.result.status, first: rec.result.first?.track_id, start: rec.result.first?.start_sec });
    await p.close();
  }
  // 3. Idle edit after a completed match, while the comparison plays; single-mode playback survives edits.
  {
    const p = await openPage();
    const m = await find(p);
    await p.getByText("Why these matched", { exact: true }).click();
    await p.click("#cmp-play");
    await p.waitForFunction(() => window.__stf.state().playing);
    const seqBefore = (await st(p)).searchSeq;
    await nudgeLater(p);
    await sleep(200);
    const v = await view(p);
    check("query identity: idle nudge after a completed match clears result, evidence, comparison and its playback",
      m.result.status === "matched" && clean(v) && !v.playing && v.searchSeq === seqBefore && v.span.start === 3.4, { view: v });
    await p.click("#play");
    await p.waitForFunction(() => window.__stf.state().playing);
    await p.getByRole("button", { name: "End half a second earlier" }).click();
    await sleep(250);
    const pl = await st(p);
    const posOk = pl.position > 0;
    await p.click("#play");
    check("query identity: single-track playback keeps playing through a phrase edit", pl.playing && pl.mode === "single" && posOk && pl.span.end === 8.1,
      { playing: pl.playing, position: pl.position, span: pl.span });
    const f = await (async () => { await p.getByRole("button", { name: "End half a second later" }).click(); return freshAbstains(p); })();
    check("query identity: search after an idle edit abstains like the API", f.ok, f);
    await nudgeEarlier(p);
    const rec = await find(p);
    check("query identity: recovery after an idle edit finds Lantern Siege at 4.0 s", rec.result.status === "matched" && rec.result.first.track_id === "lantern_boss" && rec.result.first.start_sec === 4,
      { status: rec.result.status });
    await p.close();
  }
  await ctx.close();
}

// ---------------- Transport intent lifecycle (V4 regression) ----------------
// A playback request that is still loading (context resume, audio fetch or decode) must never start
// media, change the transport or report an error after a later action made it obsolete: comparison
// exit, track change, A/B switch, seek or a newer Play. Real audio responses are held at the network.
// A test-only probe counts AudioBufferSourceNode starts and samples the destination's output level.
{
  const PROBE = `(() => {
    const os = AudioBufferSourceNode.prototype.start; window.__starts = 0;
    AudioBufferSourceNode.prototype.start = function (...a) { window.__starts++; return os.apply(this, a); };
    const oc = AudioNode.prototype.connect;
    AudioNode.prototype.connect = function (dest, ...rest) {
      const r = oc.call(this, dest, ...rest);
      if (dest instanceof AudioDestinationNode) {
        const c = dest.context;
        if (!c.__an) { c.__an = c.createAnalyser(); c.__an.fftSize = 2048; const z = c.createGain(); z.gain.value = 0; oc.call(c.__an, z); oc.call(z, dest); window.__an = c.__an;
          const k = c.createConstantSource(); k.offset.value = 0; oc.call(k, c.__an); k.start(); }  // keeps the analyser live after sources stop
        oc.call(this, c.__an);
      }
      return r;
    };
    window.__outRms = () => { const an = window.__an; if (!an) return 0; const d = new Float32Array(an.fftSize); an.getFloatTimeDomainData(d);
      let s = 0; for (const x of d) s += x * x; return Math.sqrt(s / d.length); };
  })();`;
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 } });
  await ctx.addInitScript(PROBE);
  const tv = (p) => p.evaluate(() => { const x = window.__stf.state(); return {
    playing: x.playing, pending: x.pending, mode: x.mode, active: x.active, trackId: x.trackId, position: x.position, span: x.span,
    sideB: x.sides.B, result: x.result?.status ?? null, starts: window.__starts,
    status: document.querySelector("#res-status .text").textContent, announcer: document.querySelector("#announcer").textContent,
    alerter: document.querySelector("#alerter").textContent, compareHidden: document.querySelector("#compare").hidden,
    playAlerter: document.querySelector("#play-alerter").textContent,
    playStatus: document.querySelector("#play-status").hidden ? "" : document.querySelector("#play-status .text").textContent,
    retrySearch: [...document.querySelectorAll("#res-actions button")].some((b) => b.textContent === "Retry search"),
    playLabel: document.querySelector("#play").textContent }; });
  // Peak output level over a short window, from the page's real Web Audio destination.
  const outPeak = async (p, ms = 500) => { let mx = 0; const end = Date.now() + ms; while (Date.now() < end) { mx = Math.max(mx, await p.evaluate(() => window.__outRms())); await sleep(50); } return mx; };
  async function openT() {
    const p = await ctx.newPage(); p.on("pageerror", (e) => errors.push(String(e)));
    await p.goto(URLS.main);
    await p.waitForFunction(() => !document.querySelector("#find").disabled && window.__stf.state().trackId === "lantern_piano");
    const sp = (await st(p)).span;
    if (sp.start !== 2.9 || sp.end !== 8.6) await typeSpan(p, 2.9, 8.6);
    return p;
  }
  // Holds every request for /audio/<id> until release(); failStatus answers with that HTTP error instead.
  async function holdAudio(p, id, failStatus = 0) {
    let routed, release; const h = { requests: 0, delivered: 0 }; const pending = [];
    h.arrived = new Promise((r) => { routed = r; }); const gate = new Promise((r) => { release = r; });
    const handler = async (route) => {
      h.requests++; let done; pending.push(new Promise((r) => { done = r; }));
      const response = failStatus ? null : await route.fetch(); routed(); await gate;
      try { if (failStatus) await route.fulfill({ status: failStatus, body: "held" }); else await route.fulfill({ response }); h.delivered++; } catch {}
      done();
    };
    await p.route(`**/audio/${id}`, handler);
    h.release = async () => { release(); await Promise.all(pending); await p.unroute(`**/audio/${id}`, handler); };
    return h;
  }
  const typedStart = async (p, n) => { await p.locator("#start").fill(String(n)); await p.locator("#start").press("Tab"); };
  const quiet = (v, starts) => !v.playing && !v.pending && v.starts === starts && /Play/.test(v.playLabel)
    && !/Playing|unavailable/i.test(v.status) && !/Playing|unavailable|Now playing/i.test(v.announcer) && v.alerter === ""
    && v.playStatus === "" && v.playAlerter === "";
  async function legitPlay(p, sel = "#play") {
    const before = (await tv(p)).starts;
    await p.click(sel);
    await p.waitForFunction(() => window.__stf.state().playing, null, { timeout: 10000 });
    const a = await tv(p); const level = await outPeak(p); const b = await tv(p);
    return { started: b.starts - before, playing: b.playing, advanced: b.position - a.position, level, announcer: b.announcer, trackId: b.trackId, active: b.active, position: b.position };
  }

  // 1. Exact V4 repro: fresh match, hold /audio/lantern_boss, comparison Play, edit start to 3.4, release.
  try {
    const p = await openT();
    const m = await find(p);
    const h = await holdAudio(p, "lantern_boss");
    await p.click("#cmp-play");
    await h.arrived;
    await typedStart(p, 3.4);
    const atEdit = await tv(p);
    await h.release();
    await sleep(750);
    const after = await tv(p); const level = await outPeak(p, 400);
    check("transport: V4 repro (delayed comparison Play, start edited to 3.4, audio released) starts nothing and shows no stale status",
      m.result.status === "matched" && atEdit.compareHidden && quiet(atEdit, 0) && quiet(after, 0) && after.compareHidden && after.result === null
        && after.span.start === 3.4 && level < 1e-4 && h.delivered >= 1,
      { at_edit: atEdit, after, output_rms: level, audio_requests: h.requests, delivered: h.delivered });
    const lp = await legitPlay(p);
    check("transport: after the obsolete Play settles, a new Play starts one source at 3.4 s with audible output",
      lp.started === 1 && lp.playing && lp.advanced > 0.2 && lp.position >= 3.4 && lp.level > 0.005 && /Playing Lantern Walk/.test(lp.announcer), lp);
    await p.close();
  } catch (e) { check(`transport: case 1 ran to completion`, false, { error: String(e).slice(0, 400) }); }
  // 2. A held audio failure after the comparison closed reports nothing; a current failure still reports and Play retries.
  try {
    const p = await openT();
    await find(p);
    let h = await holdAudio(p, "lantern_boss", 503);
    await p.click("#cmp-play"); await h.arrived; await typedStart(p, 3.4); await h.release(); await sleep(400);
    const stale = await tv(p);
    await typedStart(p, 2.9); await find(p);
    await p.click("#side-b");  // B's audio is the one that fails, so make it the side Play loads
    const fail = (route) => route.fulfill({ status: 503, body: "down" });
    await p.route("**/audio/lantern_boss", fail);
    await p.click("#cmp-play");
    await p.waitForFunction(() => /unavailable/.test(document.querySelector("#play-status .text").textContent), null, { timeout: 10000 });
    await sleep(100);
    const cur = await tv(p);
    await p.unroute("**/audio/lantern_boss", fail);
    const retry = await legitPlay(p, "#cmp-play");
    check("transport: a delayed audio failure for an obsolete Play shows no error, a current one does, and Play then retries",
      quiet(stale, 0) && /unavailable/.test(cur.playStatus) && /unavailable/i.test(cur.playAlerter) && !cur.playing
        && retry.started === 1 && retry.playing && retry.level > 0.005 && retry.active === "B",
      { stale, current: cur, retry });
    await p.close();
  } catch (e) { check(`transport: case 2 ran to completion`, false, { error: String(e).slice(0, 400) }); }
  // 3. A/B switch while the comparison Play is held: exactly one source, on B, at B's phrase start.
  try {
    const p = await openT();
    await find(p);
    const h = await holdAudio(p, "lantern_boss");
    await p.click("#cmp-play"); await h.arrived;
    await p.click("#side-b");
    await h.release();
    await p.waitForFunction(() => window.__stf.state().playing, null, { timeout: 10000 });
    await sleep(300);
    const v = await tv(p); const level = await outPeak(p, 400);
    check("transport: switching to B while the comparison Play is loading plays B once, from its phrase start",
      v.playing && v.active === "B" && v.starts === 1 && v.position >= v.sideB.start && v.position < v.sideB.start + 1.5
        && /Now playing B/.test(v.announcer) && level > 0.005, { view: v, output_rms: level, audio_requests: h.requests });
    await p.click("#cmp-play");
    await p.close();
  } catch (e) { check(`transport: case 3 ran to completion`, false, { error: String(e).slice(0, 400) }); }
  // 4. Single-track Play held, then a track change: nothing starts; the new track then plays normally.
  try {
    const p = await openT();
    const h = await holdAudio(p, "lantern_piano");
    await p.click("#play"); await h.arrived;
    await selectTrack(p, "lantern_boss");
    await h.release(); await sleep(750);
    const after = await tv(p);
    const lp = await legitPlay(p);
    check("transport: a delayed single-track Play followed by a track change starts nothing; the new track then plays",
      quiet(after, 0) && after.trackId === "lantern_boss" && lp.started === 1 && lp.playing && lp.trackId === "lantern_boss" && lp.level > 0.005 && /Lantern Siege/.test(lp.announcer),
      { after, play: lp });
    await p.close();
  } catch (e) { check(`transport: case 4 ran to completion`, false, { error: String(e).slice(0, 400) }); }
  // 5. Competing actions while a Play is held: a second Play and a waveform seek replace it; one source starts at the seek.
  try {
    const p = await openT();
    const h = await holdAudio(p, "lantern_piano");
    await p.click("#play"); await h.arrived;
    await p.click("#play");
    const box = await p.locator("#wave").boundingBox(); const dur = await p.evaluate(() => Number(document.querySelector("#end").max));
    const target = 20;
    await p.mouse.click(box.x + box.width * (target / dur), box.y + box.height / 2);
    await h.release();
    await p.waitForFunction(() => window.__stf.state().playing, null, { timeout: 10000 });
    await sleep(300);
    const v = await tv(p); const level = await outPeak(p, 400);
    check("transport: a second Play and a seek while Play is loading start exactly one source, at the seek position",
      v.playing && v.starts === 1 && Math.abs(v.position - target) < 1.5 && level > 0.005, { view: v, target, output_rms: level, audio_requests: h.requests });
    await p.click("#play");
    const paused = await tv(p);
    await sleep(150);  // let the analyser window move past the last rendered audio
    const silent = await outPeak(p, 300);
    check("transport: explicit pause after the replaced Play stops output", !paused.playing && !paused.pending && silent < 1e-4, { paused, output_rms: silent });
    await p.close();
  } catch (e) { check(`transport: case 5 ran to completion`, false, { error: String(e).slice(0, 400) }); }

  // ---------------- Playback failure recovery (V5 regression) ----------------
  // A failed Play owns its status text and alert. They stay while retries fail, and an actual audible
  // retry of the same recording clears them and restores the search status underneath. They never hide
  // or clear a newer search failure, and an obsolete retry neither reports nor clears anything.
  const pv = async (p) => ({ ...(await tv(p)), statusSource: await p.evaluate(() => window.__stf.state().statusSource),
    playbackError: await p.evaluate(() => window.__stf.state().playbackError), evidence: await p.locator("#evidence-body").textContent() });
  // A fresh match with B (Lantern Siege) as the active side; its audio fails while ctl.bad is true.
  async function failingB(mode) {
    const p = await openT();
    await find(p);
    await p.click("#side-b");
    const ctl = { bad: true, failed: 0 };
    await p.route("**/audio/lantern_boss", async (route) => {
      if (!ctl.bad) return route.fallback();
      ctl.failed++;
      if (mode === "wav") return route.fulfill({ status: 200, contentType: "audio/wav", body: Buffer.from("RIFF\x24\x00\x00\x00WAVEjunk-not-a-wav") });
      return route.abort("failed");
    });
    const matched = await pv(p);
    await p.click("#cmp-play");
    await p.waitForFunction(() => /Playback unavailable/.test(document.querySelector("#play-alerter").textContent), null, { timeout: 10000 });
    const failed = await pv(p);
    return { p, ctl, matched, failed };
  }
  const errShown = (v) => /unavailable, so it cannot be played/.test(v.playStatus) && /Playback unavailable/.test(v.playAlerter) && !v.playing && !v.pending && v.starts === 0;
  const keptSearch = (v, m) => v.result === "matched" && v.evidence === m.evidence && !v.compareHidden;
  async function recovers(name, mode) {
    try {
      const { p, ctl, matched, failed } = await failingB(mode);
      // A retry that fails again keeps (and re-raises) the failure.
      await p.evaluate(() => { document.querySelector("#play-alerter").textContent = ""; });
      await p.click("#cmp-play");
      await p.waitForFunction(() => /Playback unavailable/.test(document.querySelector("#play-alerter").textContent), null, { timeout: 10000 });
      const again = await pv(p);
      ctl.bad = false;
      const retry = await legitPlay(p, "#cmp-play");
      await sleep(1000);
      const settled = await pv(p); const level = await outPeak(p, 300);
      check(`playback recovery: ${name}: failure shows while retries fail, then audible retry clears its own status and alert and restores the match summary`,
        matched.status === "1 match in 4 searched tracks." && errShown(failed) && keptSearch(failed, matched) && errShown(again) && keptSearch(again, matched) && ctl.failed >= 2
          && retry.started === 1 && retry.playing && retry.active === "B" && retry.level > 0.005 && /Playing B, Lantern Siege/.test(retry.announcer)
          && settled.playing && settled.status === matched.status && settled.statusSource === "search" && settled.alerter === "" && settled.playAlerter === "" && settled.playStatus === "" && settled.playbackError === null
          && keptSearch(settled, matched) && level > 0.005,
        { matched_status: matched.status, failed, again, retry, settled, output_rms: level, failed_requests: ctl.failed });
      await p.click("#cmp-play"); await p.close();
    } catch (e) { check(`playback recovery: ${name}: ran to completion`, false, { error: String(e).slice(0, 400) }); }
  }
  await recovers("transient network failure of B's audio", "net");
  await recovers("transient bad WAV body for B's audio", "wav");
  const failSearchOnce = (p) => p.route("**/api/search", (route) => route.abort("failed"), { times: 1 });
  // A newer search failure replaces the playback failure; a later successful Play leaves it alone.
  try {
    const { p, ctl, failed } = await failingB("net");
    await failSearchOnce(p);
    await p.click("#find");
    await p.waitForFunction(() => /Search failed/.test(document.querySelector("#res-status .text").textContent), null, { timeout: 10000 });
    await sleep(100);
    const sf = await pv(p);
    ctl.bad = false;
    const lp = await legitPlay(p);
    await sleep(300);
    const after = await pv(p);
    check("playback recovery: a newer search failure replaces the playback failure and a later audible Play does not clear it",
      errShown(failed) && /Search failed/.test(sf.status) && /Search failed/.test(sf.alerter) && sf.playbackError === null
        && lp.started === 1 && lp.playing && lp.level > 0.005 && after.status === sf.status && after.alerter === sf.alerter && after.statusSource === "search" && after.playAlerter === "" && after.playStatus === "",
      { failed, search_failed: sf, play: lp, after });
    await p.click("#play"); await p.close();
  } catch (e) { check("playback recovery: newer search failure case ran to completion", false, { error: String(e).slice(0, 400) }); }
  // An obsolete retry (held, then made obsolete by a failing search) neither starts, reports nor clears the newer error.
  try {
    const { p, ctl, failed } = await failingB("net");
    ctl.bad = false;
    const h = await holdAudio(p, "lantern_boss");
    await p.click("#cmp-play"); await h.arrived;
    await failSearchOnce(p);
    await p.click("#find");
    await p.waitForFunction(() => /Search failed/.test(document.querySelector("#res-status .text").textContent), null, { timeout: 10000 });
    await sleep(100);
    const sf = await pv(p);
    await h.release(); await sleep(750);
    const after = await pv(p); const level = await outPeak(p, 300);
    check("playback recovery: an obsolete held retry settles without starting, reporting or clearing the newer search failure",
      errShown(failed) && /Search failed/.test(sf.status) && after.status === sf.status && /Search failed/.test(after.alerter) && !after.playing && !after.pending
        && after.starts === 0 && level < 1e-4 && !/Playing/.test(after.announcer),
      { failed, search_failed: sf, after, output_rms: level });
    await p.close();
  } catch (e) { check("playback recovery: obsolete retry case ran to completion", false, { error: String(e).slice(0, 400) }); }
  // The failure belongs to B's recording: switching to A (paused) or editing the phrase drops it.
  try {
    const { p, matched, failed } = await failingB("net");
    await p.click("#side-a");
    await sleep(100);
    const onA = await pv(p);
    check("playback recovery: switching to A after B's failure shows the match summary and no playback alert",
      errShown(failed) && onA.active === "A" && !onA.playing && onA.status === matched.status && onA.alerter === "" && onA.playAlerter === "" && onA.playStatus === "" && onA.playbackError === null && keptSearch(onA, matched),
      { failed, on_a: onA });
    await p.click("#side-b");
    await p.click("#cmp-play");
    await p.waitForFunction(() => /Playback unavailable/.test(document.querySelector("#play-alerter").textContent), null, { timeout: 10000 });
    const again = await pv(p);
    await typedStart(p, 3.4);
    await sleep(200);
    const edited = await pv(p);
    check("playback recovery: a phrase edit after B's failure clears the comparison, its playback failure and alert",
      errShown(again) && edited.compareHidden && edited.result === null && /^Mark a phrase/.test(edited.status) && edited.alerter === "" && edited.playAlerter === "" && edited.playStatus === "" && edited.playbackError === null && !edited.playing,
      { again, edited });
    await p.close();
  } catch (e) { check("playback recovery: side switch and edit case ran to completion", false, { error: String(e).slice(0, 400) }); }

  // ---------------- Independent search and playback alerts (V6 regression) ----------------
  // Each domain owns its own visible line and its own role=alert node. A failure in one domain never
  // overwrites or clears the other, and each clears only on its own recovery or invalidation.
  const watchAlerts = (p) => p.evaluate(() => {
    const log = window.__alertLog = [];
    for (const id of ["alerter", "play-alerter"]) {
      const el = document.getElementById(id);
      new MutationObserver(() => log.push([id, el.textContent])).observe(el, { subtree: true, childList: true, characterData: true });
    }
  });
  const alertLog = (p) => p.evaluate(() => window.__alertLog.slice());
  const failPianoOnce = (p) => p.route("**/audio/lantern_piano", (route) => route.abort("failed"), { times: 1 });
  const waitPlayAlert = (p) => p.waitForFunction(() => /Playback unavailable/.test(document.querySelector("#play-alerter").textContent), null, { timeout: 10000 });
  const waitSearchAlert = (p) => p.waitForFunction(() => /Search failed/.test(document.querySelector("#alerter").textContent), null, { timeout: 10000 });
  // Exact V6 order: search fails, then Play fails, then an audible retry.
  try {
    const p = await openT(); await watchAlerts(p);
    await failSearchOnce(p);
    await p.click("#find"); await waitSearchAlert(p); await sleep(100);
    const sf = await pv(p);
    await failPianoOnce(p);
    await p.click("#play"); await waitPlayAlert(p); await sleep(100);
    const both = await pv(p);
    const lp = await legitPlay(p);
    await sleep(300);
    const after = await pv(p); const log = await alertLog(p);
    const searchWrites = log.filter(([id]) => id === "alerter").map(([, t]) => t);
    check("alert ownership: V6 order (search fails, Play fails, audible retry) keeps the search error, Retry search and search alert, and clears only the playback alert",
      /Search failed/.test(sf.status) && sf.alerter === sf.status && sf.retrySearch && sf.playAlerter === "" && sf.playStatus === "" && sf.statusSource === "search"
        && errShown(both) && both.status === sf.status && both.alerter === sf.alerter && both.retrySearch && both.statusSource === "search"
        && lp.started === 1 && lp.playing && lp.level > 0.005 && /Playing Lantern Walk/.test(lp.announcer)
        && after.playing && after.status === sf.status && after.alerter === sf.alerter && after.retrySearch && after.statusSource === "search"
        && after.playAlerter === "" && after.playStatus === "" && after.playbackError === null
        && JSON.stringify(searchWrites) === JSON.stringify([sf.alerter]),
      { search_failed: sf, both, play: lp, after, alert_log: log });
    // Retrying the search (successfully) clears the search error and its alert; playback stays quiet.
    const m = await find(p);
    const retried = await pv(p);
    check("alert ownership: a successful Retry search after the V6 sequence clears only the search error and alert",
      m.result.status === "matched" && retried.status === "1 match in 4 searched tracks." && retried.alerter === "" && !retried.retrySearch
        && retried.playAlerter === "" && retried.playStatus === "", { retried });
    await p.close();
  } catch (e) { check("alert ownership: V6 order ran to completion", false, { error: String(e).slice(0, 400) }); }
  // Opposite order: Play fails, then search fails, then search recovers, then an audible retry.
  try {
    const p = await openT(); await watchAlerts(p);
    await failPianoOnce(p);
    await p.click("#play"); await waitPlayAlert(p); await sleep(100);
    const pf = await pv(p);
    await failSearchOnce(p);
    await p.click("#find"); await waitSearchAlert(p); await sleep(100);
    const both = await pv(p);
    const m = await find(p);  // Retry the search, now answered
    await sleep(100);
    const recovered = await pv(p);
    const lp = await legitPlay(p, "#cmp-play");
    await sleep(300);
    const after = await pv(p); const log = await alertLog(p);
    const playWrites = log.filter(([id]) => id === "play-alerter").map(([, t]) => t);
    check("alert ownership: opposite order (Play fails, search fails) shows both errors, a search recovery keeps the unresolved playback error, and an audible retry clears only it",
      errShown(pf) && /^Mark a phrase/.test(pf.status) && pf.alerter === ""
        && errShown(both) && /Search failed/.test(both.status) && both.alerter === both.status && both.retrySearch && both.playAlerter === pf.playAlerter
        && m.result.status === "matched" && recovered.status === "1 match in 4 searched tracks." && recovered.alerter === "" && !recovered.retrySearch
        && errShown(recovered) && recovered.playAlerter === pf.playAlerter && recovered.active === "A"
        && lp.started === 1 && lp.playing && lp.level > 0.005 && /Playing A, Lantern Walk/.test(lp.announcer)
        && after.playing && after.status === recovered.status && after.statusSource === "search" && after.alerter === "" && after.playAlerter === "" && after.playStatus === ""
        && after.playbackError === null && JSON.stringify(playWrites) === JSON.stringify([pf.playAlerter, ""]),
      { play_failed: pf, both, recovered, play: lp, after, alert_log: log });
    await p.click("#cmp-play"); await p.close();
  } catch (e) { check("alert ownership: opposite order ran to completion", false, { error: String(e).slice(0, 400) }); }
  // Selection reset and cancellation remove only stale state.
  try {
    const p = await openT();
    await failPianoOnce(p);
    await p.click("#play"); await waitPlayAlert(p);
    await failSearchOnce(p);
    await p.click("#find"); await waitSearchAlert(p); await sleep(100);
    const both = await pv(p);
    await typedStart(p, 3.4); await sleep(200);
    const edited = await pv(p);  // phrase edit: the search outcome is stale; the piano recording still failed
    await p.route("**/api/search", async (route) => { await sleep(3000); route.abort("failed").catch(() => {}); }, { times: 1 });
    await p.click("#find"); await sleep(150);
    await p.keyboard.press("Escape"); await sleep(200);
    const cancelled = await pv(p);
    await selectTrack(p, "ember_waltz"); await sleep(200);
    const moved = await pv(p);  // new track: the failed recording is no longer what Play would load
    check("alert ownership: a phrase edit and a cancelled search clear only search state; selecting another track clears the playback error",
      errShown(both) && /Search failed/.test(both.alerter)
        && edited.alerter === "" && /^Mark a phrase/.test(edited.status) && !edited.retrySearch && errShown(edited)
        && /cancelled/.test(cancelled.status) && cancelled.alerter === "" && errShown(cancelled)
        && moved.trackId === "ember_waltz" && moved.playStatus === "" && moved.playAlerter === "" && moved.alerter === "" && moved.playbackError === null,
      { both, edited, cancelled, moved });
    await p.close();
  } catch (e) { check("alert ownership: reset and cancellation case ran to completion", false, { error: String(e).slice(0, 400) }); }
  await ctx.close();
}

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
  await p.getByRole("button", { name: "Start half a second later" }).click();
  const kept = await statusText(p);
  check("query identity: a phrase edit keeps the unavailable-recording status", /unavailable/.test(kept) && kept === text, { kept });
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
