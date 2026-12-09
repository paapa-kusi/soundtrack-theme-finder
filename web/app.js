// Soundtrack Theme Finder: listening UI. Vanilla ES module, Web Audio player, no build step.
// The server decides matches; this file only displays the typed search outcome.

const $ = (id) => document.getElementById(id);
const MIN_SPAN = 2, MAX_SPAN = 30, DEFAULT_SPAN = 6;

const S = {
  library: [], state: "loading", trackId: null,
  span: { start: 0, end: DEFAULT_SPAN },
  selVersion: 0, searchSeq: 0, abort: null, result: null,
  sides: { A: null, B: null },          // {trackId, start, end, title}
  mode: "single",                         // single | compare
  active: "A", playing: false, loop: false, pos: 0, // pos = track seconds of the active side
  keysOn: true,
};
const A = { ctx: null, buffers: new Map(), src: null, gain: null, startedAt: 0, startPos: 0, loopRange: null,
  intent: 0, pending: false };
// Transport intent invariant: every playback request takes a fresh token from claimIntent(), and every
// action that makes earlier requests obsolete (pause/stop, track change, comparison exit or entry,
// A/B switch, seek, a newer Play) advances A.intent. After each await (context resume, audio fetch and
// decode) a request continues only while its token is still current; an obsolete one settles silently,
// without starting media, changing transport state or reporting an error. A.pending is true while the
// current token is waiting to start, so seek and switch can carry the listener's wish to play forward.
const claimIntent = () => { A.pending = true; return ++A.intent; };
const current = (tok) => tok === A.intent;

// ---------- helpers ----------
const fmt = (t) => { t = Math.max(0, t || 0); const m = Math.floor(t / 60); const s = t - m * 60; return `${m}:${s.toFixed(1).padStart(4, "0")}`; };
const words = (t) => { t = Math.max(0, t || 0); const m = Math.floor(t / 60); const s = Math.round(t - m * 60); return m ? `${m} minute${m > 1 ? "s" : ""} ${s} seconds` : `${s} seconds`; };
const track = (id) => S.library.find((t) => t.track_id === id);
const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
let annTimer = null;
function announce(msg) { const el = $("announcer"); clearTimeout(annTimer); el.textContent = ""; annTimer = setTimeout(() => { el.textContent = msg; }, 30); }
function silence() { clearTimeout(annTimer); annTimer = null; $("announcer").textContent = ""; }
// Two persistent alert regions, one per domain: #alerter for a failed search and #play-alerter for a
// failed Play. Each domain writes and clears only its own node, so one failure never overwrites the
// other's text and recovering one never silences the other.
const ALERTS = { search: { id: "alerter", timer: null }, playback: { id: "play-alerter", timer: null } };
function alertMsg(msg, owner) { const a = ALERTS[owner], el = $(a.id); clearTimeout(a.timer); el.textContent = ""; a.timer = setTimeout(() => { el.textContent = msg; }, 30); }
function clearAlert(owner) { const a = ALERTS[owner]; clearTimeout(a.timer); a.timer = null; $(a.id).textContent = ""; }

// ---------- library ----------
async function loadLibrary() {
  try {
    const r = await fetch("/api/library", { cache: "no-store" });
    const lib = await r.json();
    S.library = lib.tracks; S.state = lib.state;
    renderLibrary(lib);
    if (!S.trackId) { const first = S.library.find((t) => t.status === "indexed") || S.library[0]; if (first) selectTrack(first.track_id, false); }
    else renderTrack();
    if (lib.state !== "ready" && lib.state !== "empty") setTimeout(loadLibrary, 700);
  } catch (e) {
    $("index-status").textContent = "⚠ Could not reach the local server. Is it running?";
    setTimeout(loadLibrary, 2000);
  }
}

function renderLibrary(lib) {
  const pill = $("index-status");
  if (lib.state === "empty") pill.textContent = "∅ Library is empty";
  else if (lib.state === "ready") pill.textContent = `✓ ${lib.tracks.filter((t) => t.status === "indexed").length} of ${lib.total} tracks ready`;
  else if (lib.phase === "duplicates") pill.textContent = `◌ Preparing library for search: checking for duplicate recordings (${lib.done} of ${lib.total})`;
  else pill.textContent = `◌ Preparing library for search: ${lib.done} of ${lib.total}`;
  const ul = $("library"); ul.innerHTML = "";
  if (!lib.tracks.length) {
    const li = document.createElement("li");
    li.innerHTML = `<p class="fine">No recordings yet. Add rights-cleared audio and a manifest entry to data/dev to start.</p>`;
    ul.append(li); return;
  }
  for (const t of lib.tracks) {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button"; b.className = "track"; b.dataset.track = t.track_id;
    const st = t.status === "indexed" ? "" : t.status === "unavailable" ? "⚠ Unavailable: " + t.reason : t.status === "failed" ? "⚠ Could not prepare" : t.playable ? "◌ Preparing for search · can play now" : "◌ Preparing for search…";
    b.innerHTML = `<span>${esc(t.title)}</span><span class="meta">${fmt(t.duration_sec)} · ${esc(t.instrumentation || "")}</span>${st ? `<span class="meta">${esc(st)}</span>` : ""}`;
    b.dataset.status = t.status;  // unavailable rows stay selectable so the reason can be read
    b.setAttribute("aria-current", String(t.track_id === S.trackId));
    b.addEventListener("click", () => selectTrack(t.track_id, true));
    li.append(b); ul.append(li);
  }
}
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function selectTrack(id, user) {
  const t = track(id); if (!t) return;
  stop();
  invalidateQuery();
  S.trackId = id; S.mode = "single"; S.active = "A"; S.pos = 0;
  // Opening selection: the catalog's featured phrase (first statement of the melody) when it has one,
  // otherwise the first few seconds. The search itself never sees where the selection came from.
  const fp = suggested(t);
  S.sides = { A: { trackId: id, start: fp ? fp.start : 0, end: fp ? fp.end : Math.min(DEFAULT_SPAN, t.duration_sec || DEFAULT_SPAN), title: t.title }, B: null };
  S.span = { start: S.sides.A.start, end: S.sides.A.end };
  S.spanSource = fp ? "featured" : "default";
  S.selVersion++;
  $("compare").hidden = true;
  document.querySelectorAll(".track").forEach((b) => b.setAttribute("aria-current", String(b.dataset.track === id)));
  syncPlaybackError();  // a failure for the previous recording no longer describes what Play would load
  renderTrack(); clearResults();
  if (t.status === "unavailable") setStatus("bad", "⚠", `“${t.title}” is unavailable, so it cannot be played or searched. Reason: ${t.reason}.`, "track");
  if (user) announce(`Selected ${t.title}.`);
}

function suggested(t) {
  const f = t && t.featured_phrase;
  if (!f || !(f.end_sec > f.start_sec)) return null;
  return { start: Math.round(f.start_sec * 10) / 10, end: Math.round(f.end_sec * 10) / 10 };
}
function rightsText(t) {
  const pending = t.public_status && t.public_status !== "confirmed";
  return pending ? `Original, local demo use · public ${t.public_license || "license"} dedication pending owner confirmation` : t.license;
}
function renderTrack() {
  const t = track(S.trackId); if (!t) return;
  $("track-title").textContent = t.title;
  $("track-credit").textContent = `${t.source_tier.replaceAll("_", " ")} · ${rightsText(t)}`;
  $("dur").textContent = fmt(t.duration_sec);
  $("start").max = $("end").max = t.duration_sec;
  const ready = t.status === "indexed";
  $("play").disabled = t.status === "unavailable" || t.playable === false;
  $("find").disabled = !ready || S.state === "empty";
  $("find-note").textContent = ready
    ? "Searches every other ready track once. Excludes this recording and its copies; other re-releases are searched once, as their original."
    : t.status === "unavailable" ? "Unavailable recordings cannot be searched."
    : `This track is still being prepared for search.${t.playable ? " You can already listen to it." : ""}`;
  renderSpan(); drawWave();
}

// ---------- waveform & selection ----------
function drawWave() {
  const t = track(S.trackId), c = $("wave-canvas");
  const r = c.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  c.width = Math.max(1, r.width * dpr); c.height = Math.max(1, r.height * dpr);
  const g = c.getContext("2d"); g.clearRect(0, 0, c.width, c.height);
  if (!t || !t.peaks || !t.peaks.length) return;
  g.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--wave").trim() || "#888";
  const n = t.peaks.length, w = c.width / n, mid = c.height / 2;
  for (let i = 0; i < n; i++) { const h = Math.max(1, t.peaks[i] * (c.height * 0.9)); g.fillRect(i * w, mid - h / 2, Math.max(1, w - 0.5), h); }
}
function renderSpan() {
  const t = track(S.trackId); if (!t) return;
  const d = t.duration_sec || 1;
  $("sel").style.left = `${(S.span.start / d) * 100}%`;
  $("sel").style.width = `${((S.span.end - S.span.start) / d) * 100}%`;
  if (document.activeElement !== $("start")) $("start").value = S.span.start.toFixed(1);
  if (document.activeElement !== $("end")) $("end").value = S.span.end.toFixed(1);
  const fp = suggested(track(S.trackId));
  const onFeatured = fp && Math.abs(fp.start - S.span.start) < 0.05 && Math.abs(fp.end - S.span.end) < 0.05;
  const cue = onFeatured ? "Starting phrase: the first statement of this track's melody. Drag the waveform or type times to choose another."
    : S.spanSource === "default" ? "Starting phrase: the first seconds of the track. Drag the waveform or type times to mark the melody you want."
    : "Your phrase.";
  $("span-len").textContent = `${fmt(S.span.start)} to ${fmt(S.span.end)} (${(S.span.end - S.span.start).toFixed(1)} s). ${cue}`;
  if (S.mode === "single") { S.sides.A.start = S.span.start; S.sides.A.end = S.span.end; }
}
function setSpan(start, end, why) {
  const t = track(S.trackId); if (!t) return;
  const d = t.duration_sec;
  let a = clamp(Number(start), 0, d), b = clamp(Number(end), 0, d);
  if (!(isFinite(a) && isFinite(b))) return;
  if (b < a) [a, b] = [b, a];
  let clamped = false;
  if (b - a < MIN_SPAN) { b = Math.min(d, a + MIN_SPAN); a = Math.max(0, b - MIN_SPAN); clamped = true; }
  if (b - a > MAX_SPAN) { b = a + MAX_SPAN; clamped = true; }
  const next = { start: Math.round(a * 10) / 10, end: Math.round(b * 10) / 10 };
  // Changed bounds are a new query: the stored result, its evidence, comparison and any pending search
  // all belong to the old phrase. Unchanged bounds keep what is shown and any search in flight.
  if (next.start !== S.span.start || next.end !== S.span.end) invalidateQuery();
  S.span = next; S.spanSource = "user";
  renderSpan();
  if (clamped) announce(`Phrase adjusted to ${words(S.span.start)} to ${words(S.span.end)}. Phrases are 2 to 30 seconds.`);
  else if (why) announce(`Phrase ${words(S.span.start)} to ${words(S.span.end)}.`);
}

function wavePointer() {
  const el = $("wave"); let anchor = null, startX = 0, moved = false;
  const toSec = (x) => { const r = el.getBoundingClientRect(); return clamp((x - r.left) / r.width, 0, 1) * (track(S.trackId)?.duration_sec || 0); };
  el.addEventListener("pointerdown", (e) => { if (!track(S.trackId)) return; el.setPointerCapture(e.pointerId); anchor = toSec(e.clientX); startX = e.clientX; moved = false; e.preventDefault(); });
  el.addEventListener("pointermove", (e) => {
    if (anchor === null) return;
    if (!moved && Math.abs(e.clientX - startX) > 4) { moved = true; invalidateQuery(); }
    if (moved) { const s = toSec(e.clientX); S.span = { start: Math.min(anchor, s), end: Math.max(anchor, s) }; S.spanSource = "user"; renderSpan(); }
  });
  const up = (e) => {
    if (anchor === null) return;
    const s = toSec(e.clientX);
    if (moved) setSpan(Math.min(anchor, s), Math.max(anchor, s), "drag");
    else seek(s);
    anchor = null;
  };
  el.addEventListener("pointerup", up); el.addEventListener("pointercancel", () => { anchor = null; });
}

// ---------- audio engine ----------
async function ensureCtx() {
  if (!A.ctx) { A.ctx = new (window.AudioContext || window.webkitAudioContext)(); A.gain = A.ctx.createGain(); A.gain.connect(A.ctx.destination); }
  if (A.ctx.state !== "running") await A.ctx.resume();
}
async function buffer(id) {
  if (A.buffers.has(id)) return A.buffers.get(id);
  const r = await fetch(`/audio/${encodeURIComponent(id)}`);
  if (!r.ok) throw new Error("unavailable");
  const b = await A.ctx.decodeAudioData(await r.arrayBuffer());
  A.buffers.set(id, b); return b;
}
const side = () => S.sides[S.active];
function loopRange() { const sd = side(); return S.loop && sd ? [sd.start, sd.end] : null; }
function currentPos() {
  if (!S.playing || !A.ctx) return S.pos;
  let p = A.startPos + (A.ctx.currentTime - A.startedAt);
  const lr = A.loopRange;
  if (lr && p > lr[1]) p = lr[0] + ((p - lr[0]) % (lr[1] - lr[0]));
  return p;
}
// Starts the active side at pos. Returns true only if this request (tok) actually started playback.
async function startAt(pos, fade = true, tok = claimIntent()) {
  const sd = side();
  let buf;
  try { await ensureCtx(); if (!current(tok)) return false; buf = await buffer(sd.trackId); }
  catch {
    if (!current(tok)) return false;
    A.pending = false; stopSource(); S.playing = false;
    showPlaybackError(sd.trackId);
    renderTransport(); return false;
  }
  if (!current(tok) || side() !== sd) return false;
  A.pending = false;
  stopSource();
  const lr = loopRange();
  if (lr) pos = clamp(pos, lr[0], lr[1] - 0.01);
  pos = clamp(pos, 0, buf.duration - 0.01);
  const src = A.ctx.createBufferSource(); src.buffer = buf;
  if (lr) { src.loop = true; src.loopStart = lr[0]; src.loopEnd = lr[1]; }
  const now = A.ctx.currentTime;
  if (fade) { A.gain.gain.cancelScheduledValues(now); A.gain.gain.setValueAtTime(0, now); A.gain.gain.linearRampToValueAtTime(1, now + 0.02); }
  src.connect(A.gain); src.start(now, pos);
  src.onended = () => { if (A.src === src) { S.pos = 0; S.playing = false; A.src = null; renderTransport(); } };
  A.src = src; A.startedAt = now; A.startPos = pos; A.loopRange = lr; S.playing = true; S.pos = pos;
  clearPlaybackError(sd.trackId);  // this recording now plays, so its own earlier failure no longer holds
  renderTransport();
  return true;
}
function stopSource() { if (A.src) { const s = A.src; A.src = null; try { s.onended = null; s.stop(); } catch {} } }
// Stops playback and cancels any pending start: every stop makes earlier playback requests obsolete.
function stop() { if (S.playing) S.pos = currentPos(); A.intent++; A.pending = false; stopSource(); S.playing = false; renderTransport(); }
const wantsPlay = () => S.playing || A.pending;
async function togglePlay() {
  if (S.playing) { stop(); announce("Paused."); return; }
  const t = track(side()?.trackId); if (!t || t.status === "unavailable") return;
  const tok = claimIntent();  // a newer Play replaces any Play still loading
  if (S.mode === "compare") {  // decode both sides first so A/B switches are instant
    try { await ensureCtx(); await Promise.all([buffer(S.sides.A.trackId), buffer(S.sides.B.trackId)]); } catch {}
    if (!current(tok)) return;
  }
  let p = S.pos;
  if (S.mode === "compare" || S.loop) { const sd = side(); if (p < sd.start || p >= sd.end) p = sd.start; }
  const mode = S.mode, active = S.active;
  if (await startAt(p, true, tok)) announce(`Playing ${mode === "compare" ? active + ", " : ""}${t.title} at ${fmt(p)}.`);
}
// A seek during playback, or while a Play is still loading, restarts at the new position.
function seek(sec) { const was = wantsPlay(); stop(); S.pos = sec; if (was) startAt(sec); renderTransport(); }
async function setLoop(on) {
  S.loop = on;
  if (S.playing) { const p = currentPos(); await startAt(p, false); }
  renderTransport(); announce(on ? "Loop on." : "Loop off.");
}
function phaseOf(sd, pos) { return clamp((pos - sd.start) / (sd.end - sd.start), 0, 1); }
async function switchTo(target) {
  if (S.mode !== "compare" || target === S.active) return;
  const from = side(), p = currentPos();
  const phase = phaseOf(from, p);
  const was = wantsPlay();
  if (S.playing) S.pos = p;
  A.intent++; A.pending = false;  // a play or switch still loading for the other side is now obsolete
  S.active = target;
  syncPlaybackError();
  const to = side();
  const np = to.start + phase * (to.end - to.start);
  const t = track(to.trackId);
  if (was) { if (await startAt(np)) announce(`Now playing ${target}, ${t.title}, at ${fmt(np)}.${S.loop ? " Loop on." : ""}`); }
  else { stopSource(); S.playing = false; S.pos = np; renderTransport(); announce(`Now on ${target}, ${t.title}, at ${fmt(np)}.${S.loop ? " Loop on." : ""}`); }
}

function renderTransport() {
  const lab = S.playing ? "⏸ Pause" : "▶ Play";
  for (const id of ["play", "cmp-play"]) { $(id).textContent = lab; $(id).setAttribute("aria-label", S.playing ? "Pause" : "Play"); }
  $("loop").setAttribute("aria-pressed", String(S.loop)); $("cmp-loop").setAttribute("aria-pressed", String(S.loop));
  $("side-a").setAttribute("aria-pressed", String(S.active === "A")); $("side-b").setAttribute("aria-pressed", String(S.active === "B"));
}
function tick() {
  const t = track(S.sides[S.active]?.trackId || S.trackId);
  const p = currentPos();
  $("pos").textContent = fmt(p);
  if (S.mode === "single" && t) $("head").style.left = `${(p / (t.duration_sec || 1)) * 100}%`;
  if (S.mode === "compare") { const sd = side(); $("cmp-pos").textContent = `${S.active} at ${fmt(p)} · ${Math.round(phaseOf(sd, p) * 100)}% through the phrase`; }
  requestAnimationFrame(tick);
}

// ---------- search ----------
const STATUS_UI = {
  matched: ["ok", "✓"], no_reliable_match: ["warn", "○"], query_too_short_or_ambiguous: ["warn", "↔"], invalid_query: ["warn", "↔"],
  indexing: ["warn", "◌"], not_indexed: ["warn", "◌"], unavailable: ["bad", "⚠"], index_empty: ["warn", "∅"], failed: ["bad", "✕"],
};
// Two independent visible lines. #res-status shows the base status, which says what the rest of the page
// describes: "search" (a search or its outcome), "idle" or "track" (the selected track is unavailable).
// Only search text belongs to a query, and its alert (#alerter) lives exactly as long as a failed search
// outcome is shown. #play-status shows a playback failure ({trackId}), which belongs to the recording that
// failed: it stays, with its alert (#play-alerter), until that recording actually starts playing or stops
// being the one Play would load. Search outcomes neither hide nor clear it, and it never hides them.
// S.statusSource names what #res-status shows.
const IDLE_STATUS = "Mark a phrase and press Find this theme.";
const ST = { base: { kind: "", icon: "·", text: IDLE_STATUS, source: "idle" }, play: null };
const PLAY_ERROR = { kind: "bad", icon: "⚠", text: "This recording is unavailable, so it cannot be played.", source: "audio" };
function paintStatus() {
  const s = ST.base, el = $("res-status");
  el.dataset.kind = s.kind; el.querySelector(".icon").textContent = s.icon; el.querySelector(".text").textContent = s.text; S.statusSource = s.source;
  const pe = $("play-status");
  pe.hidden = !ST.play; pe.dataset.kind = PLAY_ERROR.kind; pe.querySelector(".icon").textContent = PLAY_ERROR.icon;
  pe.querySelector(".text").textContent = ST.play ? PLAY_ERROR.text : "";
}
// Replace the base status. A playback failure that is still true for the active recording is kept.
function setStatus(kind, icon, text, source = "search") { ST.base = { kind, icon, text, source }; paintStatus(); }
function showPlaybackError(trackId) { ST.play = { trackId }; paintStatus(); alertMsg("Playback unavailable for this recording.", "playback"); }
function clearPlaybackError(trackId) {
  if (!ST.play || (trackId !== undefined && ST.play.trackId !== trackId)) return;
  ST.play = null; clearAlert("playback"); paintStatus();
}
// Called whenever the active recording changes: a failure for a recording Play would no longer load goes.
function syncPlaybackError() { if (ST.play && ST.play.trackId !== side()?.trackId) clearPlaybackError(); }
const IDLE_EVIDENCE = "Run a search to see the score, threshold and alignment.";
// Abandon an in-flight search. Invalidates its sequence number (so a late reply or abort is ignored),
// cancels the request and clears the busy flag and the pending "Searching for…" announcement.
function abandonSearch() {
  if (!S.abort) return false;
  S.searchSeq++;
  const ctl = S.abort; S.abort = null;
  ctl.abort();
  $("results").setAttribute("aria-busy", "false");
  silence();
  return true;
}
// Remove everything that describes a search outcome: stored result, match rows, actions, closest
// candidates and evidence. Status text is reset only when it describes a search, so track and playback
// availability messages survive a query change.
function clearOutcome() {
  S.result = null; $("matches").innerHTML = ""; $("res-actions").innerHTML = "";
  $("closest").hidden = true; $("closest-list").innerHTML = "";
  $("evidence-body").textContent = IDLE_EVIDENCE;
}
function clearResults() { clearOutcome(); setStatus("", "·", IDLE_STATUS, "idle"); }
// The query identity (track or phrase bounds) changed. Every search output for the old identity goes:
// any request in flight, the stored result and its visible evidence, the comparison and its playback,
// and an announcement or alert about the old outcome.
function invalidateQuery() {
  const pending = abandonSearch();
  const shown = S.result !== null || ST.base.source === "search";
  S.selVersion++;
  clearOutcome();
  if (ST.base.source === "search") setStatus("", "·", IDLE_STATUS, "idle");
  exitCompare();
  if (shown || pending) { silence(); clearAlert("search"); }
}
async function find() {
  const t = track(S.trackId); if (!t || $("find").disabled) return;
  if (S.abort) S.abort.abort();
  const seq = ++S.searchSeq, ver = S.selVersion, ctl = new AbortController(); S.abort = ctl;
  const req = { track_id: S.trackId, start_sec: S.span.start, end_sec: S.span.end };
  $("results").setAttribute("aria-busy", "true");
  // A repeat search replaces the previous outcome at once, so its status, evidence and comparison are
  // never shown next to a search that has not answered yet.
  clearOutcome(); exitCompare(); clearAlert("search");
  $("evidence-body").textContent = "Searching. The score, threshold and alignment appear when the search finishes.";
  setStatus("", "◌", `Searching ${S.library.length - 1} tracks…`);
  announce(`Searching for ${fmt(req.start_sec)} to ${fmt(req.end_sec)}.`);
  let res;
  try {
    const r = await fetch("/api/search", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(req), signal: ctl.signal });
    res = await r.json();
  } catch (e) {
    if (e.name === "AbortError") { if (seq === S.searchSeq) { S.abort = null; $("evidence-body").textContent = IDLE_EVIDENCE; setStatus("", "·", "Search cancelled."); announce("Search cancelled."); $("results").setAttribute("aria-busy", "false"); } return; }
    res = { status: "failed", message: "Search failed. This is a problem with the app, not with the phrase you chose.", error_id: "network" };
  }
  // A late response for an older selection must never replace a newer one.
  if (seq !== S.searchSeq || ver !== S.selVersion || req.track_id !== S.trackId
      || req.start_sec !== S.span.start || req.end_sec !== S.span.end) return;
  S.abort = null;
  $("results").setAttribute("aria-busy", "false");
  S.result = { req, res };
  renderResult(req, res);
}
function plainShift(k) { return k === 0 ? "same key" : `${Math.abs(k)} semitone${Math.abs(k) > 1 ? "s" : ""} ${k > 0 ? "higher" : "lower"}`; }
function plainTempo(r) { return Math.abs(r - 1) < 0.06 ? "same tempo" : r > 1 ? `about ${r.toFixed(1)}× faster` : `about ${(1 / r).toFixed(1)}× slower`; }
function renderResult(req, res) {
  const [kind, icon] = STATUS_UI[res.status] || ["bad", "✕"];
  const acts = $("res-actions"); acts.innerHTML = "";
  const ol = $("matches"); ol.innerHTML = "";
  let text = res.message;
  if (res.status === "matched") {
    const best = res.matches[0];
    text = `${res.matches.length} match${res.matches.length > 1 ? "es" : ""} in ${res.searched} searched tracks.`;
    res.matches.forEach((m, i) => {
      const li = document.createElement("li"); li.className = "match";
      const strong = m.strength === "strong";
      li.innerHTML = `<div><div class="title">${i + 1}. ${esc(m.title)}</div>
        <div class="detail">${fmt(m.start_sec)} to ${fmt(m.end_sec)} · <span class="strength">${strong ? "● Strong match" : "◐ Possible match"}</span> · ${plainShift(m.key_shift_semitones)} · ${plainTempo(m.tempo_ratio)}</div>
        <div class="detail">${esc(m.attribution)}</div></div>`;
      const b = document.createElement("button"); b.type = "button"; b.className = "btn primary"; b.textContent = "Compare A/B";
      b.setAttribute("aria-label", `Compare with ${m.title} at ${fmt(m.start_sec)}`);
      b.addEventListener("click", () => enterCompare(m, true));
      li.append(b); ol.append(li);
    });
    setStatus(kind, icon, text);
    announce(`${text} Best: ${best.title}, ${words(best.start_sec)} to ${words(best.end_sec)}, ${best.strength === "strong" ? "strong" : "possible"} match, ${plainShift(best.key_shift_semitones)}.`);
    enterCompare(best, false);
    $("res-h").focus?.();
  } else {
    if (res.status === "no_reliable_match") text = `No reliable match in ${res.searched} searched tracks. The closest candidate did not pass the threshold.`;
    if (res.status === "indexing" && res.progress) text = `The library is still being prepared for search (${res.progress.done} of ${res.progress.total}). Try again in a moment.`;
    if (res.status === "failed") text = `${res.message} Error id: ${res.error_id || "unknown"}.`;
    if (res.status === "unavailable") text = `${res.message} Reason: ${res.reason}.`;
    setStatus(kind, icon, text);
    if (["no_reliable_match", "query_too_short_or_ambiguous"].includes(res.status)) addAction("Widen phrase by 2 s each side", () => { setSpan(S.span.start - 2, S.span.end + 2, "widen"); find(); });
    const fp = suggested(track(S.trackId));
    if (fp && ["no_reliable_match", "query_too_short_or_ambiguous"].includes(res.status) && (Math.abs(fp.start - S.span.start) > 0.05 || Math.abs(fp.end - S.span.end) > 0.05))
      addAction(`Use the melody's first phrase (${fmt(fp.start)} to ${fmt(fp.end)})`, () => { setSpan(fp.start, fp.end, "suggested"); find(); });
    if (res.status === "no_reliable_match") addAction("Try another phrase", () => { $("start").focus(); });
    if (["failed", "indexing"].includes(res.status)) addAction(res.status === "failed" ? "Retry search" : "Check again", find);
    if (res.status === "failed") alertMsg(text, "search"); else announce(text);
    exitCompare();
  }
  const below = (res.candidates || []).filter((c) => !c.admitted).slice(0, 3);
  $("closest").hidden = !below.length;
  $("closest-list").innerHTML = below.map((c) => `<li>${esc(c.title)} ${fmt(c.start_sec)} to ${fmt(c.end_sec)}: similarity ${c.similarity.toFixed(3)} (below ${res.thresholds.tau_abs})</li>`).join("");
  renderEvidence(res);
}
function addAction(label, fn) { const b = document.createElement("button"); b.type = "button"; b.className = "btn"; b.textContent = label; b.addEventListener("click", fn); $("res-actions").append(b); }
function renderEvidence(res) {
  const top = (res.candidates || [])[0];
  const rows = [["Outcome", res.status], ["Tracks searched", res.searched], ["Admission threshold", res.thresholds?.tau_abs],
    ["Top candidate", top ? `${top.title}: similarity ${top.similarity}, margin over the rest ${top.margin_over_background}` : "none"],
    ["Alignment", top ? `${plainShift(top.key_shift_semitones)}, target span ${top.alignment_ratio}× the query length` : "n/a"],
    ["Excluded", (res.excluded || []).map((e) => `${e.track_id} (${e.why})`).join("; ") || "none"],
    ["Index version", res.index_version], ["Config", res.config_hash], ["Search time", `${res.elapsed_ms} ms`]];
  $("evidence-body").innerHTML = `<dl>${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
    <p>Matching compares pitch-class patterns across all 12 keys and a range of tempos, then refines the timing with constrained alignment. It does not say anything about who wrote what.</p>`;
}

// ---------- compare ----------
function enterCompare(m, user) {
  stop();
  const q = track(S.trackId);
  S.mode = "compare";
  S.sides = { A: { trackId: S.trackId, start: S.span.start, end: S.span.end, title: q.title }, B: { trackId: m.track_id, start: m.start_sec, end: m.end_sec, title: m.title } };
  S.active = user ? "B" : "A"; S.loop = true; S.pos = side().start;
  syncPlaybackError();
  $("side-a-text").textContent = `${q.title} · ${fmt(S.span.start)} to ${fmt(S.span.end)}`;
  $("side-b-text").textContent = `${m.title} · ${fmt(m.start_sec)} to ${fmt(m.end_sec)}`;
  $("compare").hidden = false; renderTransport();
  if (user) { announce(`Ready to compare. B is ${m.title} at ${fmt(m.start_sec)}. Press play.`); $("cmp-play").focus(); }
}
function exitCompare() {
  if (S.mode !== "compare") return;
  stop(); S.mode = "single"; S.active = "A";
  S.sides = { A: { trackId: S.trackId, start: S.span.start, end: S.span.end, title: track(S.trackId)?.title }, B: null };
  syncPlaybackError();
  $("compare").hidden = true; renderTransport();
}

// ---------- wiring ----------
function wire() {
  $("play").addEventListener("click", togglePlay); $("cmp-play").addEventListener("click", togglePlay);
  $("loop").addEventListener("click", () => setLoop(!S.loop)); $("cmp-loop").addEventListener("click", () => setLoop(!S.loop));
  $("toggle").addEventListener("click", () => switchTo(S.active === "A" ? "B" : "A"));
  $("side-a").addEventListener("click", () => switchTo("A")); $("side-b").addEventListener("click", () => switchTo("B"));
  $("find").addEventListener("click", find);
  $("set-start").addEventListener("click", () => setSpan(currentPos(), Math.max(S.span.end, currentPos() + MIN_SPAN), "set"));
  $("set-end").addEventListener("click", () => setSpan(Math.min(S.span.start, currentPos() - MIN_SPAN), currentPos(), "set"));
  for (const id of ["start", "end"]) $(id).addEventListener("change", () => setSpan(Number($("start").value), Number($("end").value), "typed"));
  document.querySelectorAll("[data-nudge]").forEach((b) => b.addEventListener("click", () => {
    const d = Number(b.dataset.d);
    if (b.dataset.nudge === "start") setSpan(S.span.start + d, S.span.end, "nudge"); else setSpan(S.span.start, S.span.end + d, "nudge");
  }));
  $("keys-on").addEventListener("change", (e) => { S.keysOn = e.target.checked; });
  const scoped = ["player", "results", "compare"];
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && S.abort) { S.abort.abort(); return; }
    if (!S.keysOn || e.metaKey || e.ctrlKey || e.altKey) return;
    const inScope = scoped.some((id) => $(id).contains(document.activeElement));
    const typing = document.activeElement?.tagName === "INPUT";
    if (!inScope || typing) return;
    const k = e.key.toLowerCase();
    if (k === " " && !["BUTTON", "SUMMARY"].includes(document.activeElement?.tagName)) { e.preventDefault(); togglePlay(); }
    else if (k === "[") $("set-start").click();
    else if (k === "]") $("set-end").click();
    else if (k === "f") find();
    else if (k === "t") $("toggle").click();
    else if (k === "l") setLoop(!S.loop);
  });
  window.addEventListener("resize", drawWave);
  wavePointer();
}

// Test hook for the browser acceptance suite (read-only view of playback state).
window.__stf = {
  state: () => ({ trackId: S.trackId, spanSource: S.spanSource, mode: S.mode, active: S.active, playing: S.playing, loop: S.loop, position: currentPos(),
    phase: S.sides[S.active] ? phaseOf(S.sides[S.active], currentPos()) : null, sides: JSON.parse(JSON.stringify(S.sides)),
    span: { ...S.span }, ctxState: A.ctx ? A.ctx.state : "none", ctxTime: A.ctx ? A.ctx.currentTime : 0,
    result: S.result ? { status: S.result.res.status, req: S.result.req, first: S.result.res.matches?.[0] || null } : null,
    searchSeq: S.searchSeq, intent: A.intent, pending: A.pending, statusSource: S.statusSource, playbackError: ST.play ? { ...ST.play } : null }),
  // RMS of the decoded audio actually loaded for playback, to prove the span is audible.
  rms: (id, a, b) => { const buf = A.buffers.get(id); if (!buf) return null; const d = buf.getChannelData(0);
    const i0 = Math.floor(a * buf.sampleRate), i1 = Math.floor(b * buf.sampleRate); let s = 0;
    for (let i = i0; i < i1; i++) s += d[i] * d[i]; return Math.sqrt(s / Math.max(1, i1 - i0)); },
};

wire(); loadLibrary(); requestAnimationFrame(tick);
