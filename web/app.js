// Soundtrack Theme Finder: listening UI. Vanilla ES module, Web Audio player, no build step.
// The server decides matches; this file only displays the typed search outcome.
// Two sources feed the same player: the verified library (POST /api/search) and two files the listener
// drops in (POST /api/compare on this computer's loopback server; see privateMatcher).

const $ = (id) => document.getElementById(id);
// The engine searches phrases of 8 to 30 s (retrieval_config.json min_query_sec / max_query_sec).
const MIN_SPAN = 8, MAX_SPAN = 30, DEFAULT_SPAN = 15, MAX_OWN_BYTES = 80 * 1024 * 1024;

const S = {
  library: [], state: "loading", trackId: null, lib: null,
  source: "library",                      // library | own (two files the listener dropped in)
  span: { start: 0, end: DEFAULT_SPAN },
  selVersion: 0, searchSeq: 0, abort: null, result: null,
  sides: { A: null, B: null },            // {trackId, start, end, title}
  mode: "single",                         // single | compare
  active: "A", playing: false, loop: false, pos: 0, // pos = track seconds of the active side
  keysOn: true,
  own: { phase: "idle", log: [] },        // phase: idle|decoding|ready|indexing|match|no-match|unsupported|failed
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
const ownTracks = {};                     // "own:a" / "own:b": decoded in this tab, never listed by the server
const track = (id) => ownTracks[id] || S.library.find((t) => t.track_id === id);
const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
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
    if (S.source === "library") {
      if (!S.trackId) { const first = S.library.find((t) => t.status === "indexed") || S.library[0]; if (first) selectTrack(first.track_id, false); }
      else renderTrack();
    }
    if (lib.state !== "ready" && lib.state !== "empty") setTimeout(loadLibrary, 700);
  } catch (e) {
    $("index-status").textContent = "⚠ Could not reach the local server. Is it running?";
    setTimeout(loadLibrary, 2000);
  }
}

function renderLibrary(lib) {
  S.lib = lib;
  const pill = $("index-status");
  if (S.source === "own") pill.textContent = "🔒 Private: your files stay on this computer";
  else if (lib.state === "empty") pill.textContent = "∅ Library is empty. Add rights-cleared audio and a manifest entry to start.";
  else if (lib.state === "ready") pill.textContent = `✓ ${lib.tracks.filter((t) => t.status === "indexed").length} of ${lib.total} recordings ready`;
  else if (lib.phase === "duplicates") pill.textContent = `◌ Preparing: checking for duplicate recordings (${lib.done} of ${lib.total})`;
  else pill.textContent = `◌ Preparing for search: ${lib.done} of ${lib.total}`;
  const sel = $("track");
  const opts = lib.tracks.map((t) => [t.track_id, t.title + (t.status === "indexed" ? "" : t.status === "unavailable" ? " (unavailable)"
    : t.status === "failed" ? " (could not prepare)" : t.status === "needs_model" ? " (needs the matching model)"
    : t.playable ? " (preparing, can play)" : " (preparing)")]);
  const sig = JSON.stringify(opts);
  if (sel.dataset.sig !== sig) {  // rebuild only when something changed, so an open picker is not disturbed
    sel.dataset.sig = sig; sel.innerHTML = "";
    for (const [id, label] of opts) sel.append(new Option(label, id));  // unavailable rows stay selectable so the reason can be read
  }
  if (S.source === "library" && S.trackId) sel.value = S.trackId;
  renderGallery(lib);
}
// Credits for every gallery recording, from /api/library (title, duration, attribution text, rights line).
function renderGallery(lib) {
  const sig = JSON.stringify(lib.tracks.map((t) => [t.track_id, t.status]));
  const el = $("gallery-list"); if (el.dataset.sig === sig) return;
  el.dataset.sig = sig; el.innerHTML = "";
  for (const t of lib.tracks) {
    const li = document.createElement("li"); li.dataset.trackId = t.track_id;
    const b = document.createElement("b"); b.textContent = t.title;
    li.append(b, ` · ${fmt(t.duration_sec)}`, document.createElement("br"), t.attribution || rightsText(t));
    el.append(li);
  }
  $("gallery-count").textContent = String(lib.tracks.length);
}

function selectTrack(id, user) {
  const t = track(id); if (!t) return;
  stop();
  invalidateQuery();
  S.trackId = id; S.mode = "single"; S.active = "A"; S.pos = 0;
  // Opening selection: the catalog's featured phrase (a suggested phrase) when it has one,
  // otherwise the first few seconds. The search itself never sees where the selection came from.
  const fp = suggested(t);
  S.sides = { A: { trackId: id, start: fp ? fp.start : 0, end: fp ? fp.end : Math.min(DEFAULT_SPAN, t.duration_sec || DEFAULT_SPAN), title: t.title }, B: null };
  S.span = { start: S.sides.A.start, end: S.sides.A.end };
  S.spanSource = fp ? "featured" : "default";
  S.selVersion++;
  if (S.source === "library") $("track").value = id;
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
// Track B on screen: the matched recording once compared, else (own files) the dropped B, else nothing.
const trackB = () => S.sides.B ? track(S.sides.B.trackId) : (S.source === "own" ? ownTracks["own:b"] : null);
const sideTrack = (which) => which === "A" ? track(S.trackId) : trackB();
const bothOwn = () => !!(ownTracks["own:a"] && ownTracks["own:b"]);
const canFind = () => {
  if (S.source === "own") return bothOwn();
  const q = track(S.trackId); return !!q && q.status === "indexed" && S.state !== "empty";
};

// ---------- deck: both waveforms ----------
function renderTrack() {
  const q = track(S.trackId), b = trackB();
  const act = track(side()?.trackId);
  for (const [X, t] of [["A", q], ["B", b]]) {
    const x = X.toLowerCase(), card = $(`card-${x}`);
    card.dataset.empty = String(!t); card.dataset.active = String(S.active === X);
    $(`title-${x}`).textContent = t ? t.title : X === "A" ? "No recording" : "No match yet";
    $(`dur-${x}`).textContent = t ? fmt(t.duration_sec) : "";
    $(`wave-${x}`).setAttribute("aria-label", X === "A"
      ? `Track A waveform${t ? ", " + t.title : ""}. Drag to mark the theme, tap to move the playhead.`
      : `Track B waveform${t ? ", " + t.title : ""}. Tap to move the playhead.`);
  }
  $("track-credit").textContent = S.source === "own" ? "" : (q ? q.attribution || rightsText(q) : "");
  $("dur").textContent = act ? `of ${fmt(act.duration_sec)}` : "";
  $("start").max = $("end").max = q ? q.duration_sec : 0;
  $("start").disabled = $("end").disabled = !q;
  $("play").disabled = !act || act.status === "unavailable" || act.playable === false;
  $("find").textContent = S.source === "own" ? "Compare my files" : "Find this theme";
  $("find").disabled = !canFind();
  $("find-note").textContent = S.source === "own"
    ? "Compare searches Track B once for the theme you marked in Track A. Both files are analysed on this computer and deleted afterwards."
    : !q ? ""
    : q.status === "indexed"
      ? "Find searches every other ready recording once. It excludes this recording and its copies; other re-releases are searched once, as their original."
      : q.status === "unavailable" ? "Unavailable recordings cannot be searched."
      : q.status === "needs_model" ? "This recording can be played, but searching it needs the matching model, which is not installed (see the README quick start)."
      : `This recording is still being prepared for search.${q.playable ? " You can already listen to it." : ""}`;
  renderSpan(); drawWaves(); renderRuler(); renderTransport();
}

function drawCanvas(c, t) {
  const r = c.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  c.width = Math.max(1, r.width * dpr); c.height = Math.max(1, r.height * dpr);
  const g = c.getContext("2d"); g.clearRect(0, 0, c.width, c.height);
  if (!t || !t.peaks || !t.peaks.length) return;
  g.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--wave").trim() || "#888";
  const n = t.peaks.length, w = c.width / n, mid = c.height / 2;
  for (let i = 0; i < n; i++) { const h = Math.max(1, t.peaks[i] * (c.height * 0.9)); g.fillRect(i * w, mid - h / 2, Math.max(1, w - 0.5), h); }
}
function drawWaves() { drawCanvas($("canvas-a"), track(S.trackId)); drawCanvas($("canvas-b"), trackB()); }

// Highlights: the query motif in A, the detected recurrence in B (positions are fractions of the track).
function placeSel(el, tr, sp) {
  const d = tr ? tr.duration_sec || 1 : 1;
  el.hidden = !sp;
  el.style.left = sp ? `${(sp.start / d) * 100}%` : "0%";
  el.style.width = sp ? `${((sp.end - sp.start) / d) * 100}%` : "0%";
}
function renderSpan() {
  const t = track(S.trackId);
  const a = S.mode === "compare" ? S.sides.A : S.span, b = S.sides.B;
  placeSel($("sel-a"), t, t ? a : null); placeSel($("sel-b"), trackB(), b);
  $("cap-a").textContent = t ? `Query motif ${fmt(a.start)} to ${fmt(a.end)}` : "Choose or drop a recording.";
  $("cap-b").textContent = b ? `Detected recurrence ${fmt(b.start)} to ${fmt(b.end)}`
    : S.source === "own" ? (!trackB() ? "Drop Track B above." : bothOwn() ? "Press Compare my files to find the motif here." : "Drop Track A above.")
    : "Appears here when the theme is found.";
  if (!t) { $("span-len").textContent = ""; return; }
  if (document.activeElement !== $("start")) $("start").value = S.span.start.toFixed(1);
  if (document.activeElement !== $("end")) $("end").value = S.span.end.toFixed(1);
  const fp = suggested(t);
  const onFeatured = fp && Math.abs(fp.start - S.span.start) < 0.05 && Math.abs(fp.end - S.span.end) < 0.05;
  const cue = onFeatured ? "Suggested phrase. Drag the waveform to choose another."
    : S.spanSource === "default" ? "Opening seconds. Drag the waveform to mark the melody." : "Your phrase.";
  $("span-len").textContent = `${(S.span.end - S.span.start).toFixed(1)} s. ${cue}`;
  if (S.mode === "single" && S.sides.A) { S.sides.A.start = S.span.start; S.sides.A.end = S.span.end; }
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
  if (clamped) announce(`Phrase adjusted to ${words(S.span.start)} to ${words(S.span.end)}. Phrases are ${MIN_SPAN} to ${MAX_SPAN} seconds.`);
  else if (why) announce(`Phrase ${words(S.span.start)} to ${words(S.span.end)}.`);
}

// A tap on either waveform moves the playhead on that side (and makes it the active side); a drag on A marks the theme.
function wavePointer(which) {
  const el = $(`wave-${which.toLowerCase()}`); let anchor = null, startX = 0, moved = false;
  const toSec = (x) => { const r = el.getBoundingClientRect(); return clamp((x - r.left) / r.width, 0, 1) * (sideTrack(which)?.duration_sec || 0); };
  el.addEventListener("pointerdown", (e) => { if (!sideTrack(which)) return; el.setPointerCapture(e.pointerId); anchor = toSec(e.clientX); startX = e.clientX; moved = false; e.preventDefault(); });
  el.addEventListener("pointermove", (e) => {
    if (anchor === null) return;
    if (!moved && which === "A" && Math.abs(e.clientX - startX) > 4) { moved = true; invalidateQuery(); }
    if (moved) { const s = toSec(e.clientX); S.span = { start: Math.min(anchor, s), end: Math.max(anchor, s) }; S.spanSource = "user"; renderSpan(); }
  });
  const up = (e) => {
    if (anchor === null) return;
    const s = toSec(e.clientX);
    if (moved) setSpan(Math.min(anchor, s), Math.max(anchor, s), "drag");
    else if (S.mode === "compare" && which !== S.active) switchTo(which, false, s);
    else seek(s);
    anchor = null;
  };
  el.addEventListener("pointerup", up); el.addEventListener("pointercancel", () => { anchor = null; });
}

// ---------- audio engine ----------
function getCtx() {
  if (!A.ctx) { A.ctx = new (window.AudioContext || window.webkitAudioContext)(); A.gain = A.ctx.createGain(); A.gain.connect(A.ctx.destination); }
  return A.ctx;
}
async function ensureCtx() { if (getCtx().state !== "running") await A.ctx.resume(); }
async function buffer(id) {
  if (A.buffers.has(id)) return A.buffers.get(id);
  if (id.startsWith("own:")) throw new Error("unavailable");  // dropped files are decoded once, in this tab; there is nothing to fetch
  const r = await fetch(`/audio/${encodeURIComponent(id)}`);
  if (!r.ok) throw new Error("unavailable");
  const b = await A.ctx.decodeAudioData(await r.arrayBuffer());
  A.buffers.set(id, b); return b;
}
const side = () => S.sides[S.active];
function loopRange() { const sd = side(); return S.loop && sd ? [sd.start, sd.end] : null; }
// Only a source that is really sounding for the active side drives the clock; otherwise the held position S.pos shows.
function currentPos() {
  if (!S.playing || !A.ctx || !A.src) return S.pos;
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
function seek(sec) { const was = wantsPlay(); stop(); S.pos = sec; if (was) startAt(sec); renderTransport(); renderRuler(); }
async function setLoop(on) {
  S.loop = on;
  if (S.playing) { const p = currentPos(); await startAt(p, false); }
  renderTransport(); announce(on ? "Loop on." : "Loop off.");
}
function phaseOf(sd, pos) { return clamp((pos - sd.start) / (sd.end - sd.start), 0, 1); }
// The same musical moment on the other side. The engine's alignment path (pairs of [A seconds, B seconds],
// absolute track times, in S.sides.B.path) is interpolated; without a path the same fraction of the phrase is used.
function mapPos(from, to, p) {
  const path = S.sides.B?.path, i = from === "A" ? 0 : 1, j = 1 - i;
  let y;
  if (Array.isArray(path) && path.length >= 2) {
    const last = path.length - 1;
    if (p <= path[0][i]) y = path[0][j];
    else if (p >= path[last][i]) y = path[last][j];
    else {
      let k = 0; while (k < last - 1 && path[k + 1][i] <= p) k++;
      const [x0, x1] = [path[k][i], path[k + 1][i]];
      y = x1 > x0 ? path[k][j] + ((p - x0) / (x1 - x0)) * (path[k + 1][j] - path[k][j]) : path[k][j];
    }
  } else y = S.sides[to].start + phaseOf(S.sides[from], p) * (S.sides[to].end - S.sides[to].start);
  return clamp(y, S.sides[to].start, S.sides[to].end);
}
// hear=true (the A/B buttons and keys) also starts the one transport; the T key keeps the current play state.
// atPos (a tap on the other waveform) overrides the mapped position.
async function switchTo(target, hear = false, atPos = null) {
  if (S.mode !== "compare") return;
  if (target === S.active) { if (hear && !wantsPlay()) togglePlay(); return; }
  const p = currentPos();
  const np = atPos ?? mapPos(S.active, target, p);
  const was = wantsPlay() || hear;
  A.intent++; A.pending = false;  // a play or switch still loading for the other side is now obsolete
  stopSource();                   // the old side's source must stop driving the clock before the active side changes
  S.active = target;
  const to = side();
  S.pos = np; S.playing = was;    // the ruler holds the new side's position while its audio starts
  syncPlaybackError(); renderTrack();
  const t = track(to.trackId);
  if (was) { if (await startAt(np)) announce(`Now playing ${target}, ${t.title}, at ${fmt(np)}.${S.loop ? " Loop on." : ""}`); }
  else { S.playing = false; renderTransport(); announce(`Now on ${target}, ${t.title}, at ${fmt(np)}.${S.loop ? " Loop on." : ""}`); }
}

function renderTransport() {
  const lab = S.playing ? "⏸ Pause" : "▶ Play";
  $("play").textContent = lab; $("play").setAttribute("aria-label", S.playing ? "Pause" : "Play");
  $("loop").setAttribute("aria-pressed", String(S.loop));
  $("side-a").setAttribute("aria-pressed", String(S.active === "A")); $("side-b").setAttribute("aria-pressed", String(S.active === "B"));
  for (const X of ["A", "B"]) { $(`card-${X.toLowerCase()}`).dataset.active = String(S.active === X); }
}
// The ruler and the playhead follow the active side. Called every frame and synchronously on every switch or seek.
function renderRuler() {
  const sd = side(), t = track(sd?.trackId), p = currentPos();
  $("pos").textContent = S.mode === "compare" && sd ? `${S.active} ${fmt(p)} · ${Math.round(phaseOf(sd, p) * 100)}% through the phrase` : fmt(p);
  for (const X of ["A", "B"]) {
    const h = $(`head-${X.toLowerCase()}`), on = t && S.active === X;
    h.hidden = !on; if (on) h.style.left = `${(p / (t.duration_sec || 1)) * 100}%`;
  }
}
function tick() { renderRuler(); requestAnimationFrame(tick); }

// ---------- search ----------
const STATUS_UI = {
  matched: ["ok", "✓"], no_reliable_match: ["warn", "○"], query_too_short_or_ambiguous: ["warn", "↔"], invalid_query: ["warn", "↔"],
  indexing: ["warn", "◌"], not_indexed: ["warn", "◌"], unavailable: ["bad", "⚠"], index_empty: ["warn", "∅"], failed: ["bad", "✕"],
  unsupported_file: ["bad", "⚠"], model_missing: ["bad", "⚠"], needs_model: ["bad", "⚠"],
};
const STATE_OF = { matched: "match", no_reliable_match: "no-match", unsupported_file: "unsupported", failed: "failed", model_missing: "model-missing", needs_model: "model-missing" };
// Two independent visible lines. #res-status shows the base status, which says what the rest of the page
// describes: "search" (a search or its outcome), "idle" or "track" (the selected track is unavailable).
// Only search text belongs to a query, and its alert (#alerter) lives exactly as long as a failed search
// outcome is shown. #play-status shows a playback failure ({trackId}), which belongs to the recording that
// failed: it stays, with its alert (#play-alerter), until that recording actually starts playing or stops
// being the one Play would load. Search outcomes neither hide nor clear it, and it never hides them.
// S.statusSource names what #res-status shows; data-state names the outcome (own files: decoding, indexing,
// match, no-match, unsupported, failed).
const idleText = () => S.source === "own" ? (bothOwn() ? "Mark the theme in A, then press Compare my files." : "Drop Track A and Track B to compare them.") : "Mark a phrase and press Find this theme.";
const ST = { base: { kind: "", icon: "·", text: "Mark a phrase and press Find this theme.", source: "idle", state: "idle" }, play: null };
const PLAY_ERROR = { kind: "bad", icon: "⚠", text: "This recording is unavailable, so it cannot be played.", source: "audio" };
function paintStatus() {
  const s = ST.base, el = $("res-status");
  el.dataset.kind = s.kind; el.dataset.state = s.state; el.querySelector(".icon").textContent = s.icon; el.querySelector(".text").textContent = s.text; S.statusSource = s.source;
  const pe = $("play-status");
  pe.hidden = !ST.play; pe.dataset.kind = PLAY_ERROR.kind; pe.querySelector(".icon").textContent = PLAY_ERROR.icon;
  pe.querySelector(".text").textContent = ST.play ? PLAY_ERROR.text : "";
}
// Replace the base status. A playback failure that is still true for the active recording is kept.
function setStatus(kind, icon, text, source = "search", state = "") { ST.base = { kind, icon, text, source, state: state || (source === "idle" ? "idle" : source) }; paintStatus(); }
function showPlaybackError(trackId) { ST.play = { trackId }; paintStatus(); alertMsg("Playback unavailable for this recording.", "playback"); }
function clearPlaybackError(trackId) {
  if (!ST.play || (trackId !== undefined && ST.play.trackId !== trackId)) return;
  ST.play = null; clearAlert("playback"); paintStatus();
}
// Called whenever the active recording changes: a failure for a recording Play would no longer load goes.
function syncPlaybackError() { if (ST.play && ST.play.trackId !== side()?.trackId) clearPlaybackError(); }
const IDLE_EVIDENCE = "Run a search to see the z-score, thresholds and alignment.";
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
  $("closest").hidden = true; $("closest-list").innerHTML = ""; $("b-credit").textContent = ""; $("metrics").hidden = true;
  $("evidence-body").textContent = IDLE_EVIDENCE;
}
function idleOwnPhase() { if (S.source === "own") { S.own.phase = bothOwn() ? "ready" : "idle"; S.own.log.push(S.own.phase); } }
function clearResults() { clearOutcome(); setStatus("", "·", idleText(), "idle"); idleOwnPhase(); }
// The query identity (track or phrase bounds) changed. Every search output for the old identity goes:
// any request in flight, the stored result and its visible evidence, the comparison and its playback,
// and an announcement or alert about the old outcome.
function invalidateQuery() {
  const pending = abandonSearch();
  const shown = S.result !== null || ST.base.source === "search";
  S.selVersion++;
  clearOutcome();
  if (ST.base.source === "search") { setStatus("", "·", idleText(), "idle"); idleOwnPhase(); }
  exitCompare();
  if (shown || pending) { silence(); clearAlert("search"); }
}

// The one place that knows where a private comparison runs. To move matching into the browser, replace
// compare() with a function that resolves to the same result shape ({status, matches, candidates, ...}).
const privateMatcher = {
  async compare(fileA, fileB, span, signal) {
    const fd = new FormData();
    fd.append("a", fileA, fileA.name); fd.append("b", fileB, fileB.name);
    fd.append("start_sec", String(span.start)); fd.append("end_sec", String(span.end));
    const r = await fetch("/api/compare", { method: "POST", body: fd, signal });  // same origin: this computer's 127.0.0.1 server
    return await r.json();
  },
};
// The server names the dropped files "a" and "b"; the page knows them as own:a and own:b.
function adaptOwn(res) {
  const fix = (m) => m.track_id === "b" ? { ...m, track_id: "own:b", title: ownTracks["own:b"].title } : m;
  return { ...res, matches: (res.matches || []).map(fix), candidates: (res.candidates || []).map(fix) };
}
// True when a single-key shortcut would act right now (the same test the key handler applies).
function shortcutsActive() { return S.keysOn && !["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName); }

function ownPhase(phase, text) {
  S.own.phase = phase; S.own.log.push(phase);
  setStatus("", "◌", text, "search", phase);
}
async function find() {
  const t = track(S.trackId); if (!t || !canFind()) return;
  if (S.abort) S.abort.abort();
  const own = S.source === "own";
  const seq = ++S.searchSeq, ver = S.selVersion, ctl = new AbortController(); S.abort = ctl;
  const req = { track_id: S.trackId, start_sec: S.span.start, end_sec: S.span.end };
  $("results").setAttribute("aria-busy", "true");
  // A repeat search replaces the previous outcome at once, so its status, evidence and comparison are
  // never shown next to a search that has not answered yet.
  clearOutcome(); exitCompare(); clearAlert("search");
  $("evidence-body").textContent = "Searching. The z-score, thresholds and alignment appear when the search finishes.";
  if (own) ownPhase("indexing", "Indexing: analysing both files on this computer. This can take up to a minute for long recordings.");
  else setStatus("", "◌", `Searching the other recordings…`, "search", "searching");
  announce(own ? `Comparing ${fmt(req.start_sec)} to ${fmt(req.end_sec)} on this computer.` : `Searching for ${fmt(req.start_sec)} to ${fmt(req.end_sec)}.`);
  let res;
  try {
    if (own) res = adaptOwn(await privateMatcher.compare(ownTracks["own:a"].file, ownTracks["own:b"].file, S.span, ctl.signal));
    else { const r = await fetch("/api/search", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(req), signal: ctl.signal }); res = await r.json(); }
  } catch (e) {
    if (e.name === "AbortError") { if (seq === S.searchSeq) { S.abort = null; $("evidence-body").textContent = IDLE_EVIDENCE; setStatus("", "·", "Search cancelled."); idleOwnPhase(); announce("Search cancelled."); $("results").setAttribute("aria-busy", "false"); } return; }
    res = { status: "failed", message: own ? "Comparison failed. This is a problem with the app, not with your files." : "Search failed. This is a problem with the app, not with the phrase you chose.", error_id: "network" };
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
const subEl = (t) => { const s = document.createElement("span"); s.className = "sub"; s.textContent = t; return s; };
function setMetric(id, main, sub) { const el = $(id); el.textContent = main; if (sub) el.append(subEl(sub)); }
// Key shift and tempo ratio come from the aligner's top candidate. Match strength is the engine's similarity, a
// cohort z-score (standard deviations above what unrelated music scores against the candidate), with the band its
// own thresholds give it: strong (z >= tau_strong), possible (z >= tau_abs), or below the admission threshold.
function renderMetrics(res) {
  const ok = res.status === "matched", top = ok ? res.matches[0] : (res.candidates || [])[0], th = res.thresholds || {};
  const sign = (k) => (k > 0 ? "+" : k < 0 ? "−" : "") + Math.abs(k);
  setMetric("m-key", ok ? `${sign(top.key_shift_semitones)} semitones` : "–", ok ? `B is ${plainShift(top.key_shift_semitones)}` : "");
  setMetric("m-tempo", ok ? `${top.tempo_ratio.toFixed(2)}×` : "–", ok ? `B plays at ${plainTempo(top.tempo_ratio)}` : "");
  if (!top) setMetric("m-conf", "None", "No candidate was scored.");
  else {
    const band = top.strength === "strong" ? "Strong" : top.strength === "possible" ? "Possible" : "Not reliable";
    setMetric("m-conf", `${band} · z ${top.similarity.toFixed(2)}`, top.admitted ? `z-score above background; admitted from z ${th.tau_abs.toFixed(2)}, strong from z ${th.tau_strong.toFixed(2)}` : `z-score above background; z ${th.tau_abs.toFixed(2)} needed`);
  }
  $("metrics").hidden = false;
}
function renderResult(req, res) {
  const [kind, icon] = STATUS_UI[res.status] || ["bad", "✕"];
  const state = STATE_OF[res.status] || res.status;
  const own = S.source === "own";
  const acts = $("res-actions"); acts.innerHTML = "";
  const ol = $("matches"); ol.innerHTML = "";
  if (own) { S.own.phase = state; S.own.log.push(state); }
  let text = res.message;
  if (res.status === "matched") {
    const best = res.matches[0];
    res.matches.forEach((m) => {  // every match, in the details panel; the best one is already loaded as B
      const li = document.createElement("li");
      li.innerHTML = `${esc(m.title)} ${fmt(m.start_sec)} to ${fmt(m.end_sec)} · ${m.strength === "strong" ? "strong" : "possible"} (z ${m.similarity.toFixed(2)}) · ${plainShift(m.key_shift_semitones)} · ${plainTempo(m.tempo_ratio)}`;
      const b = document.createElement("button"); b.type = "button"; b.className = "btn"; b.textContent = "Use as B";
      b.setAttribute("aria-label", `Compare with ${m.title} at ${fmt(m.start_sec)}`);
      b.addEventListener("click", () => enterCompare(m, true));
      li.append(b); ol.append(li);
    });
    const more = res.matches.length > 1 ? ` ${res.matches.length - 1} more in details.` : "";
    text = `${best.strength === "strong" ? "Strong" : "Possible"} match in ${best.title} at ${fmt(best.start_sec)}, ${plainShift(best.key_shift_semitones)}, ${plainTempo(best.tempo_ratio)}.${more}`;
    setStatus(kind, icon, text, "search", state);
    enterCompare(best, false);
    renderMetrics(res);
    // Advertise a key only while it would act: the A/B keys are off when shortcuts are off or focus is in a field.
    announce(`${text} ${shortcutsActive() ? "Press B to hear it." : "Use the B button to hear it."}`);
  } else {
    if (res.status === "no_reliable_match") text = own ? "No reliable match: the theme you marked in A does not come back in B. The closest candidate scored below the z threshold."
      : `No reliable match in ${res.searched} searched tracks. The closest candidate scored below the z threshold.`;
    if (res.status === "indexing" && res.progress) text = `The library is still being prepared for search (${res.progress.done} of ${res.progress.total}). Try again in a moment.`;
    if (res.status === "failed") text = `${own ? "Comparison failed. This is a problem with the app, not with your files." : res.message} Error id: ${res.error_id || "unknown"}.`;
    if (res.status === "unavailable") text = `${res.message} Reason: ${res.reason}.`;
    if (res.status === "model_missing" || res.status === "needs_model") text = own
      ? "Comparing your own two files needs the matching model, which is not installed on this computer (see the README quick start). The gallery recordings still search without it."
      : `${res.message}`;
    if (res.status === "unsupported_file") text = `“${res.name}” (Track ${String(res.which || "a").toUpperCase()}) cannot be used. ${res.message}`;
    setStatus(kind, icon, text, "search", state);
    if (["no_reliable_match", "query_too_short_or_ambiguous"].includes(res.status)) addAction("Widen phrase by 2 s each side", () => { setSpan(S.span.start - 2, S.span.end + 2, "widen"); find(); });
    const fp = suggested(track(S.trackId));
    if (fp && ["no_reliable_match", "query_too_short_or_ambiguous"].includes(res.status) && (Math.abs(fp.start - S.span.start) > 0.05 || Math.abs(fp.end - S.span.end) > 0.05))
      addAction(`Use suggested phrase (${fmt(fp.start)} to ${fmt(fp.end)})`, () => { setSpan(fp.start, fp.end, "suggested"); find(); });
    if (["failed", "indexing"].includes(res.status)) addAction(res.status === "failed" ? "Retry search" : "Check again", find);
    if (res.status === "failed") alertMsg(text, "search"); else announce(text);
    exitCompare();
    if (res.status === "no_reliable_match") renderMetrics(res);
  }
  const below = (res.candidates || []).filter((c) => !c.admitted).slice(0, 3);
  $("closest").hidden = !below.length;
  $("closest-list").innerHTML = below.map((c) => `<li>${esc(c.title)} ${fmt(c.start_sec)} to ${fmt(c.end_sec)}: z ${c.similarity.toFixed(2)} (below ${res.thresholds.tau_abs.toFixed(2)})</li>`).join("");
  renderEvidence(res);
}
function addAction(label, fn) { const b = document.createElement("button"); b.type = "button"; b.className = "btn"; b.textContent = label; b.addEventListener("click", fn); $("res-actions").append(b); }
function renderEvidence(res) {
  const top = (res.candidates || [])[0];
  const rows = [["Outcome", res.status], ["Tracks searched", res.searched], ["Admission / strong threshold (z)", res.thresholds?.tau_abs == null ? "n/a" : `${res.thresholds.tau_abs} / ${res.thresholds.tau_strong}`],
    ["Top candidate", top ? `${top.title}: z ${top.similarity} (raw similarity ${top.raw_similarity})` : "none"],
    ["Alignment", top ? `${plainShift(top.key_shift_semitones)}, target span ${top.alignment_ratio}× the query length` : "n/a"],
    ["Excluded", (res.excluded || []).map((e) => `${e.track_id} (${e.why})`).join("; ") || "none"],
    ["Index version", res.index_version], ["Config", res.config_hash], ["Search time", `${res.elapsed_ms} ms`]];
  $("evidence-body").innerHTML = `<p>Why this result:</p><dl>${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
    <p>Matching encodes each recording into short frame embeddings with a cover-song model (CoverHunter), slides your phrase along every other recording, aligns the best passage in time, then converts the raw similarity into a z-score against a cohort of unrelated music. It does not say anything about who wrote what, and a look-alike can still score above the threshold.</p>`;
}

// ---------- compare ----------
function enterCompare(m, user) {
  stop();
  const q = track(S.trackId);
  S.mode = "compare";
  S.sides = { A: { trackId: S.trackId, start: S.span.start, end: S.span.end, title: q.title }, B: { trackId: m.track_id, start: m.start_sec, end: m.end_sec, title: m.title, path: m.path } };
  S.active = user ? "B" : "A"; S.loop = true; S.pos = side().start;
  syncPlaybackError();
  $("side-a").setAttribute("aria-label", `Hear A, ${q.title}, ${fmt(S.span.start)} to ${fmt(S.span.end)}`);
  $("side-b").setAttribute("aria-label", `Hear B, ${m.title}, ${fmt(m.start_sec)} to ${fmt(m.end_sec)}`);
  $("b-credit").textContent = m.attribution ? `B: ${m.title} · ${m.attribution}` : "";
  $("sides").hidden = false; renderTrack();
  getCtx(); Promise.all([buffer(S.sides.A.trackId), buffer(S.sides.B.trackId)]).catch(() => {});  // decode both sides now so the first A/B switch is instant
  if (user) { announce(`B is now ${m.title} at ${fmt(m.start_sec)}. Press Play.`); $("side-b").focus(); }
}
function exitCompare() {
  if (S.mode !== "compare") return;
  stop(); S.mode = "single"; S.active = "A";
  S.sides = { A: { trackId: S.trackId, start: S.span.start, end: S.span.end, title: track(S.trackId)?.title }, B: null };
  syncPlaybackError();
  $("sides").hidden = true; $("b-credit").textContent = ""; $("metrics").hidden = true; renderTrack();
}

// ---------- your own two files ----------
const OWN_OK = /\.(mp3|wav)$/i;
const ownSeq = { a: 0, b: 0 };
function dropStatus(which, state, text) {
  const d = $(`drop-${which}`); d.dataset.state = state; $(`drop-${which}-status`).textContent = text;
}
function peaksOf(buf, n = 800) {
  const ch = [...Array(buf.numberOfChannels).keys()].map((i) => buf.getChannelData(i)), len = buf.length, out = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    const a = Math.floor((i * len) / n), b = Math.floor(((i + 1) * len) / n); let m = 0;
    for (const d of ch) for (let k = a; k < b; k++) { const v = Math.abs(d[k]); if (v > m) m = v; }
    out[i] = m;
  }
  const top = Math.max(...out, 1e-9);
  return out.map((v) => Math.round((v / top) * 1000) / 1000);
}
// Decode a dropped file in this tab (never sent anywhere here). It becomes Track A or Track B once it plays.
async function loadOwn(which, file) {
  if (!file) return;
  const id = `own:${which}`, X = which.toUpperCase(), seq = ++ownSeq[which];
  const prior = ownTracks[id];
  const reject = (code, why) => {
    if (seq !== ownSeq[which]) return;
    const keep = prior ? ` Track ${X} is still ${prior.title}.` : "";
    dropStatus(which, prior ? "ready" : "unsupported", `${file.name}: ${why}${keep}`);
    S.own.phase = "unsupported"; S.own.log.push("unsupported");
    const msg = `“${file.name}” was not loaded. ${why}${keep}`;
    setStatus("bad", "⚠", msg, "search", "unsupported"); $("res-status").dataset.reason = code; announce(msg);
  };
  $("res-status").removeAttribute("data-reason");
  if (!OWN_OK.test(file.name) && !/^audio\/(mpeg|mp3|wav|x-wav|wave)$/.test(file.type)) return reject("unsupported", "This is not an MP3 or WAV file.");
  if (file.size > MAX_OWN_BYTES) return reject("too_large", `This file is over ${MAX_OWN_BYTES / 1048576} MB.`);
  dropStatus(which, "decoding", `${file.name}: decoding on this computer…`);
  ownPhase("decoding", `Decoding “${file.name}” on this computer…`); announce(`Decoding ${file.name} on this computer.`);
  let buf;
  try { buf = await getCtx().decodeAudioData(await file.arrayBuffer()); }
  catch { return reject("corrupt", "It could not be decoded. The file may be damaged, truncated or not really audio."); }
  if (seq !== ownSeq[which]) return;
  if (buf.duration < MIN_SPAN) return reject("too_short", `Recordings must be at least ${MIN_SPAN} seconds long.`);
  stop();
  ownTracks[id] = { track_id: id, title: file.name, duration_sec: buf.duration, peaks: peaksOf(buf), status: "indexed", playable: true, attribution: "", file };
  A.buffers.set(id, buf);
  dropStatus(which, "ready", `${file.name} · ${fmt(buf.duration)} · ready`);
  if (which === "a") selectTrack(id, false);  // a new Track A is a new query: default phrase, no stale result
  else { invalidateQuery(); renderTrack(); clearResults(); }
  announce(`${file.name} is ready as Track ${X}.${bothOwn() ? " Mark the theme in A and press Compare my files." : ""}`);
}
function setSource(src, user) {
  if (src === S.source) return;
  stop(); invalidateQuery();
  S.source = src;
  $("src-library").setAttribute("aria-pressed", String(src === "library")); $("src-own").setAttribute("aria-pressed", String(src === "own"));
  $("lib-pane").hidden = src !== "library"; $("own-pane").hidden = src !== "own";
  if (S.lib) renderLibrary(S.lib);
  if (src === "own") {
    if (ownTracks["own:a"]) selectTrack("own:a", false);
    else { S.trackId = null; S.mode = "single"; S.active = "A"; S.sides = { A: null, B: null }; renderTrack(); clearResults(); }
  } else {
    const keep = S.library.find((t) => t.track_id === $("track").value) || S.library.find((t) => t.status === "indexed") || S.library[0];
    S.trackId = null; if (keep) selectTrack(keep.track_id, false); else { S.sides = { A: null, B: null }; renderTrack(); clearResults(); }
  }
  if (user) announce(src === "own" ? "Your own files. Drop an MP3 or WAV for Track A and Track B." : "Library.");
}
function wireDrops() {
  for (const which of ["a", "b"]) {
    const zone = $(`drop-${which}`), input = $(`file-${which}`);
    input.addEventListener("change", () => { const f = input.files[0]; input.value = ""; loadOwn(which, f); });
    zone.addEventListener("dragover", (e) => { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; zone.dataset.over = "true"; });
    zone.addEventListener("dragleave", () => { delete zone.dataset.over; });
    zone.addEventListener("drop", (e) => { e.preventDefault(); delete zone.dataset.over; loadOwn(which, e.dataTransfer.files[0]); });
  }
  // A file dropped anywhere else must not make the browser navigate away to it.
  for (const ev of ["dragover", "drop"]) window.addEventListener(ev, (e) => { if (!e.target.closest?.(".drop")) e.preventDefault(); });
}

// ---------- wiring ----------
function syncKeysAttr() {
  const keys = { play: "Space", "side-a": "A", "side-b": "B", loop: "L", find: "F" };
  for (const [id, k] of Object.entries(keys)) { if (S.keysOn) $(id).setAttribute("aria-keyshortcuts", k); else $(id).removeAttribute("aria-keyshortcuts"); }
}
function wire() {
  $("play").addEventListener("click", togglePlay);
  $("loop").addEventListener("click", () => setLoop(!S.loop));
  $("side-a").addEventListener("click", () => switchTo("A", true)); $("side-b").addEventListener("click", () => switchTo("B", true));
  $("find").addEventListener("click", find);
  $("src-library").addEventListener("click", () => setSource("library", true)); $("src-own").addEventListener("click", () => setSource("own", true));
  $("track").addEventListener("change", (e) => selectTrack(e.target.value, true));
  // Typing one bound moves the window instead of swapping the bounds: a start past the end keeps the phrase length
  // (and an end before the start does the same), so editing start then end never trips over the old value of the other field.
  for (const id of ["start", "end"]) $(id).addEventListener("change", () => {
    let a = Number($("start").value), b = Number($("end").value);
    const len = S.span.end - S.span.start;
    if (id === "start" && !(b - a >= MIN_SPAN)) b = a + len;
    if (id === "end" && !(b - a >= MIN_SPAN)) a = b - len;
    setSpan(a, b, "typed");
    $("start").value = S.span.start.toFixed(1); $("end").value = S.span.end.toFixed(1);
  });
  $("keys-on").addEventListener("change", (e) => { S.keysOn = e.target.checked; syncKeysAttr(); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && S.abort) { S.abort.abort(); return; }
    if (!S.keysOn || e.metaKey || e.ctrlKey || e.altKey) return;
    const a = document.activeElement, inScope = a === document.body || $("player").contains(a);
    if (!inScope || ["INPUT", "SELECT", "TEXTAREA"].includes(a?.tagName)) return;
    const k = e.key.toLowerCase(), p = currentPos();
    if (k === " " && !["BUTTON", "SUMMARY"].includes(a?.tagName)) { e.preventDefault(); togglePlay(); return; }
    if (e.repeat) return;
    if (k === "[" && S.mode === "single") setSpan(p, Math.max(S.span.end, p + MIN_SPAN), "set");
    else if (k === "]" && S.mode === "single") setSpan(Math.min(S.span.start, p - MIN_SPAN), p, "set");
    else if (k === "f") find();
    else if (k === "t") switchTo(S.active === "A" ? "B" : "A");
    else if (k === "a" || k === "b") switchTo(k.toUpperCase(), true);
    else if (k === "l") setLoop(!S.loop);
  });
  window.addEventListener("resize", drawWaves);
  wavePointer("A"); wavePointer("B"); wireDrops(); syncKeysAttr();
}

// Test hook for the browser acceptance suite (read-only view of playback state).
window.__stf = {
  state: () => ({ trackId: S.trackId, source: S.source, spanSource: S.spanSource, mode: S.mode, active: S.active, playing: S.playing, loop: S.loop, position: currentPos(),
    phase: S.sides[S.active] ? phaseOf(S.sides[S.active], currentPos()) : null, sides: JSON.parse(JSON.stringify(S.sides)),
    durations: { A: track(S.trackId)?.duration_sec ?? null, B: trackB()?.duration_sec ?? null },
    span: { ...S.span }, ctxState: A.ctx ? A.ctx.state : "none", ctxTime: A.ctx ? A.ctx.currentTime : 0,
    result: S.result ? { status: S.result.res.status, req: S.result.req, first: S.result.res.matches?.[0] || null } : null,
    own: { phase: S.own.phase, log: [...S.own.log], loaded: Object.keys(ownTracks) },
    searchSeq: S.searchSeq, intent: A.intent, pending: A.pending, statusSource: S.statusSource, playbackError: ST.play ? { ...ST.play } : null }),
  // RMS of the decoded audio actually loaded for playback, to prove the span is audible.
  rms: (id, a, b) => { const buf = A.buffers.get(id); if (!buf) return null; const d = buf.getChannelData(0);
    const i0 = Math.floor(a * buf.sampleRate), i1 = Math.floor(b * buf.sampleRate); let s = 0;
    for (let i = i0; i < i1; i++) s += d[i] * d[i]; return Math.sqrt(s / Math.max(1, i1 - i0)); },
};

wire(); loadLibrary(); requestAnimationFrame(tick);
