// Gallery listening slice, cold:  node tests/browser/gallery-listen-slice.mjs <outDir>
// Starts the loopback server on data/soundtrack (24 real recordings, shipped frames, retrieval_config.json) with an EMPTY
// feature cache, then drives the page like a listener over the positive pairs of data/soundtrack/pairs.jsonl.
//   * Every assertion on a match is family-level (the top admitted match is in the query's family, per manifest.jsonl).
//     The returned time span is asserted only for the MIDI-derived pairs (pair_01, pair_02).
//   * Hard lookalikes (broken_kingdom_piano, going_home, hold_the_line_orch) are NOT asserted to abstain: the engine is known to
//     admit them. They are listed per query in receipt.json under `observations` so the behaviour stays visible.
//   * UI checks that do not depend on the engine being right (highlights, decoded-buffer RMS in both spans, ruler, A/B keys,
//     path-based A/B position) run for every query that returned a match.
// Writes receipt.json (commit SHA, commands, every check), raw-api.jsonl, raw-cli.jsonl and desktop/phone screenshots to <outDir>.
import { spawnSync } from "node:child_process";
import fs from "node:fs"; import path from "node:path"; import os from "node:os";
import { NO_RAW, chromium, root, DATA, MANIFEST, POSITIVES, family, spanHit, revision, makeChecks, startServer, waitReady, AUDIO_TAP, st, findAndWait,
  useQuery, layout, alignment, verifyAB, verifyLoop } from "./lib.mjs";

const out = path.resolve(process.argv[2] || fs.mkdtempSync(path.join(os.tmpdir(), "stf-gallery-")));
fs.mkdirSync(out, { recursive: true });
const missing = Object.keys(MANIFEST).filter((id) => !fs.existsSync(path.join(root, DATA, "audio", `${id}.wav`)));
if (missing.length) { console.error("missing gallery audio (run: python3 -m theme_finder.prepare --source-dir <library dir>):\n" + missing.join("\n")); process.exit(2); }
const { sub, check } = makeChecks();
const t0 = Date.now();
const strip = (r) => { const { elapsed_ms, error_id, ...rest } = r; return rest; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const fmtT = (t) => { const m = Math.floor(t / 60); return `${m}:${(t - m * 60).toFixed(1).padStart(4, "0")}`; };
const observations = [], apiRows = [];
const norm = (t) => t.replace(/-/g, " ");  // manifest says "CC-BY 3.0", credit lines say "CC BY 3.0"

// Test-side interpolation of the engine's alignment path (independent of the app's implementation).
function interp(path, i, p) {  // i = 0: A seconds -> B seconds; i = 1: B seconds -> A seconds
  const j = 1 - i; if (p <= path[0][i]) return path[0][j]; if (p >= path.at(-1)[i]) return path.at(-1)[j];
  for (let k = 0; k < path.length - 1; k++) if (p >= path[k][i] && p <= path[k + 1][i]) { const d = path[k + 1][i] - path[k][i]; return d > 0 ? path[k][j] + ((p - path[k][i]) / d) * (path[k + 1][j] - path[k][j]) : path[k][j]; }
}
const parseRuler = (t) => { const m = /^(?:([AB]) )?(\d+):(\d+\.\d)/.exec(t); return m ? { side: m[1] || null, sec: +m[2] * 60 + +m[3] } : null; };

// 1. Rights and hashes: fail-closed validator over the exact audio bytes.
const v = spawnSync("python3", ["-m", "theme_finder.cli", "validate"], { cwd: root, encoding: "utf8" });
fs.writeFileSync(`${out}/validate.json`, v.stdout);
check("rights and hashes: cli validate ok for all 24 recordings", v.status === 0 && JSON.parse(v.stdout || "{}").ok === true, { exit: v.status });

const srv = await startServer({});
const browser = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
const errors = [];
const watch = (page) => { page.on("pageerror", (e) => errors.push(String(e).slice(0, 200))); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 200)); });
  page.on("response", async (r) => { if (r.url().endsWith("/api/search")) { try { apiRows.push(await r.json()); } catch {} } }); };
const views = {};
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  await ctx.addInitScript(AUDIO_TAP);
  const p = await ctx.newPage(); watch(p);
  await p.goto(srv.url); await waitReady(p);

  // 2. The gallery list: 24 recordings with title, duration, credit and license from /api/library.
  const gal = await p.evaluate(() => ({ titles: [...document.querySelectorAll("#track option")].map((o) => o.textContent), credits: [...document.querySelectorAll("#gallery-list li")].map((l) => l.textContent),
    pill: document.querySelector("#index-status").textContent, text: document.body.innerText }));
  const ids = Object.keys(MANIFEST);
  check("library lists the 24 gallery recordings by title", gal.titles.length === 24 && ids.every((id) => gal.titles.includes(MANIFEST[id].title)), { n: gal.titles.length, pill: gal.pill });
  check("gallery credits show each recording's license name", gal.credits.length === 24 && ids.every((id, i) => gal.credits.some((c) => c.includes(MANIFEST[id].title) && norm(c).includes(norm(MANIFEST[id].license_name)))), { n: gal.credits.length, sample: gal.credits[0] });
  check("no leftover copy from the old Bach/Air demo", !/bach|debra|papalin|canon|air on the g|pitch.class|pitch patterns/i.test(gal.text), {});
  const open0 = await st(p);
  check("opens on the first gallery recording with a default 15 s phrase", open0.trackId === ids[0] && open0.span.start === 0 && open0.span.end === 15 && open0.spanSource === "default", { trackId: open0.trackId, span: open0.span });
  views.desktop_cold = await layout(p); await p.screenshot({ path: `${out}/desktop-cold.png` });

  // 3. Every positive pair, through the page.
  for (const pr of POSITIVES) {
    const fam = family(pr.query_track_id);
    await useQuery(p, pr.query_track_id, pr.query_start_s, pr.query_end_s);
    const s = await findAndWait(p, 300000);
    const res = apiRows.at(-1); const f = s.result.first;
    const ok = s.result.status === "matched" && !!f;
    const top = ok ? { track: f.track_id, family: family(f.track_id), start: f.start_sec, end: f.end_sec, z: f.similarity, raw: f.raw_similarity, strength: f.strength, key: f.key_shift_semitones, tempo: f.tempo_ratio } : null;
    const adm = (res.matches || []).map((m) => ({ track: m.track_id, family: family(m.track_id), role: MANIFEST[m.track_id].role, z: m.similarity, strength: m.strength, start: m.start_sec, end: m.end_sec }));
    observations.push({ pair_id: pr.pair_id, query: [pr.query_track_id, pr.query_start_s, pr.query_end_s], expected_family: fam, expected_target: pr.target_track_id, midi_derived: pr.midi, status: s.result.status, thresholds: res.thresholds,
      admitted: adm, lookalikes_admitted: adm.filter((m) => m.role === "lookalike"), other_family_admitted: adm.filter((m) => m.family !== fam), top_candidate: (res.candidates || [])[0] && { track: res.candidates[0].track_id, z: res.candidates[0].similarity } });
    check(`${pr.pair_id}: the page searched the typed span (the field rounds to 0.1 s)`, Math.abs(s.span.start - pr.query_start_s) <= 0.051 && Math.abs(s.span.end - pr.query_end_s) <= 0.051 && s.result.req.start_sec === s.span.start && s.result.req.end_sec === s.span.end && s.result.req.track_id === pr.query_track_id, { span: s.span, wanted: [pr.query_start_s, pr.query_end_s] });
    check(`${pr.pair_id}: top admitted match is in the same family (${fam})`, ok && top.family === fam, { status: s.result.status, top, expected_target: pr.target_track_id });
    if (pr.midi) check(`${pr.pair_id}: returned span within tolerance of the score-derived target (MIDI pair)`, ok && top.track === pr.target_track_id && spanHit(pr, f.start_sec, f.end_sec), { top: top && [top.track, top.start, top.end], target: [pr.target_track_id, pr.target_start_s, pr.target_end_s] });
    if (!ok) { check(`${pr.pair_id}: UI checks (highlights, decoded audio, ruler) need a match`, false, { status: s.result.status }); continue; }

    // UI checks that hold whichever recording the engine returned.
    const al = await alignment(p);
    check(`${pr.pair_id}: highlight pixels map to the reported spans within 0.25 s (A motif, B recurrence)`, al.ok, al);
    const sd = (await st(p)).sides;
    await p.waitForFunction(([a, b]) => window.__stf.rms(a.trackId, a.start, a.end) !== null && window.__stf.rms(b.trackId, b.start, b.end) !== null, [sd.A, sd.B], { timeout: 60000 });
    const rms = await p.evaluate(([a, b]) => ({ A: window.__stf.rms(a.trackId, a.start, a.end), B: window.__stf.rms(b.trackId, b.start, b.end) }), [sd.A, sd.B]);
    check(`${pr.pair_id}: real decoded audio is non-silent inside the A span and the B span`, rms.A > 0.005 && rms.B > 0.005, { A: [sd.A.trackId, sd.A.start, sd.A.end, +rms.A.toFixed(4)], B: [sd.B.trackId, sd.B.start, sd.B.end, +rms.B.toFixed(4)] });
    const txt = await p.evaluate(() => ({ capA: document.querySelector("#cap-a").textContent, capB: document.querySelector("#cap-b").textContent, durA: document.querySelector("#dur-a").textContent, durB: document.querySelector("#dur-b").textContent,
      titleB: document.querySelector("#title-b").textContent, pos: document.querySelector("#pos").textContent, conf: document.querySelector("#m-conf").textContent, key: document.querySelector("#m-key").textContent, tempo: document.querySelector("#m-tempo").textContent }));
    const sign = f.key_shift_semitones > 0 ? "+" : f.key_shift_semitones < 0 ? "−" : "";
    check(`${pr.pair_id}: ruler captions and durations show the reported timestamps`, txt.capA.includes(`${fmtT(sd.A.start)} to ${fmtT(sd.A.end)}`) && txt.capB.includes(`${fmtT(sd.B.start)} to ${fmtT(sd.B.end)}`)
      && txt.durA === fmtT(s.durations.A) && txt.durB === fmtT(s.durations.B) && txt.titleB === MANIFEST[f.track_id].title && parseRuler(txt.pos)?.side === "A" && Math.abs(parseRuler(txt.pos).sec - s.position) <= 0.15, txt);
    check(`${pr.pair_id}: key shift, tempo and match strength are the engine's fields (z-score)`, txt.key.startsWith(`${sign}${Math.abs(f.key_shift_semitones)} semitones`) && txt.tempo.startsWith(`${f.tempo_ratio.toFixed(2)}×`)
      && txt.conf.startsWith(`${f.strength === "strong" ? "Strong" : "Possible"} · z ${f.similarity.toFixed(2)}`) && /z-score above background/.test(txt.conf), txt);

    if (pr === POSITIVES[0]) {  // listening checks once, on pair_01 (the strongest, MIDI-backed pair)
      await p.screenshot({ path: `${out}/desktop-matched.png` });
      const full = apiRows.at(-1).matches[0];
      // Path-based position: park A mid-phrase, switch with T (stays paused), compare with the interpolated engine path; then back.
      const pathAB = full.path, A = sd.A, B = sd.B;
      const box = await (await p.$("#wave-a")).boundingBox();
      await p.mouse.click(box.x + box.width * ((A.start + 0.4 * (A.end - A.start)) / s.durations.A), box.y + box.height / 2);
      const sa = await st(p); await p.keyboard.press("t"); await p.waitForFunction(() => window.__stf.state().active === "B");
      await p.waitForFunction(() => /^Now on B, .* at \d+:\d\d\.\d/.test(document.querySelector("#announcer").textContent), null, { timeout: 5000 }).catch(() => {});
      const said = await p.evaluate(() => document.querySelector("#announcer").textContent);
      check("pair_01: the T switch announces the new side and position to assistive tech", /^Now on B, .* at \d+:\d\d\.\d/.test(said), { announcer: said });
      const sb = await st(p); const wantB = interp(pathAB, 0, sa.position); const prop = B.start + ((sa.position - A.start) / (A.end - A.start)) * (B.end - B.start);
      await p.keyboard.press("t"); await p.waitForFunction(() => window.__stf.state().active === "A"); const sa2 = await st(p);
      const wantA = interp(pathAB, 1, sb.position);
      check("pair_01: A to B switch lands where the engine's alignment path says (within 0.05 s), and back", sa.active === "A" && Math.abs(sb.position - Math.min(Math.max(wantB, B.start), B.end)) <= 0.05 && Math.abs(sa2.position - Math.min(Math.max(wantA, A.start), A.end)) <= 0.05,
        { a_pos: +sa.position.toFixed(2), b_pos: +sb.position.toFixed(2), path_expected_b: +wantB.toFixed(2), proportional_would_be: +prop.toFixed(2), back_to_a: +sa2.position.toFixed(2), path_expected_a: +wantA.toFixed(2), path_points: pathAB.length });
      const ab = await verifyAB(p, "gallery pair_01", "keys");
      check("pair_01: after A/B keys and T, live Web Audio output is non-silent inside the A span and the B span; keys switch and play", ab.ok, ab);
      const lp = await verifyLoop(p); check("pair_01: loop wraps inside the matched phrase", lp.ok, lp);
    }
  }

  // 4. Phone: the pair_01 query at 390 x 844 (touch), cold then matched.
  await ctx.close();
  const pctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
  await pctx.addInitScript(AUDIO_TAP);
  const ph = await pctx.newPage(); watch(ph);
  await ph.goto(srv.url); await waitReady(ph);
  views.phone_cold = await layout(ph, 390); await ph.screenshot({ path: `${out}/phone-cold.png` });
  const p1 = POSITIVES[0]; await useQuery(ph, p1.query_track_id, p1.query_start_s, p1.query_end_s);
  const ps = await findAndWait(ph, 300000); views.phone_matched = await layout(ph, 390); await ph.screenshot({ path: `${out}/phone-matched.png` });
  const o1 = observations[0];
  check("phone: pair_01 returns the same match as desktop", ps.result.status === "matched" && ps.result.first?.track_id === o1.admitted[0]?.track && ps.result.first?.start_sec === o1.admitted[0]?.start, { first: ps.result.first && [ps.result.first.track_id, ps.result.first.start_sec] });
  const alP = await alignment(ph); check("phone: highlight pixels map to the reported spans within 0.25 s", alP.ok, alP);
  const abP = await verifyAB(ph, "phone gallery", "buttons"); check("phone: A and B buttons play non-silent audio inside both spans", abP.ok, abP);
  await pctx.close();
  for (const [k, l] of Object.entries(views)) check(`${k}: no horizontal overflow, one Play/Pause${k.endsWith("cold") ? ", Find above the fold" : ""}`, !l.overflow && l.transports === 1 && (!k.endsWith("cold") || l.findBottom <= l.innerHeight), l);
  check("no page errors or console errors", errors.length === 0, { errors: errors.slice(0, 5) });
} catch (e) { check("runner completed", false, { error: String(e).slice(0, 400), stack: String(e.stack).split("\n").slice(1, 3).join(" | ") }); }
finally { await browser.close(); srv.stop(); }

// 5. Raw output: the same queries (the exact spans the page searched, rounded to 0.1 s) through the CLI must equal the HTTP API byte for byte (one retrieval path).
const cliRows = [];
for (const pr of POSITIVES) {
  const c = spawnSync("python3", ["-m", "theme_finder.cli", "search", "--track", pr.query_track_id, "--start", String(apiRows[POSITIVES.indexOf(pr)]?.request?.start_sec), "--end", String(apiRows[POSITIVES.indexOf(pr)]?.request?.end_sec), "--full"], { cwd: root, encoding: "utf8", maxBuffer: 1 << 26, timeout: 900000 });
  cliRows.push({ pair_id: pr.pair_id, result: c.status === 0 ? strip(JSON.parse(c.stdout)) : { cli_exit: c.status, stderr: (c.stderr || "").slice(-300) } });
}
const apiClean = POSITIVES.map((pr, i) => ({ pair_id: pr.pair_id, result: strip(apiRows[i] || {}) }));
fs.writeFileSync(`${out}/raw-api.jsonl`, apiClean.map((x) => JSON.stringify(x, NO_RAW)).join("\n") + "\n");
fs.writeFileSync(`${out}/raw-cli.jsonl`, cliRows.map((x) => JSON.stringify(x, NO_RAW)).join("\n") + "\n");
check("raw API = CLI for all 8 positive queries (shared retrieval path)", apiRows.length >= POSITIVES.length && apiClean.every((x, i) => JSON.stringify(x.result) === JSON.stringify(cliRows[i].result)), { api_rows: apiRows.length });

const allOk = sub.every((x) => x.ok);
const fa = observations.reduce((n, o) => n + o.lookalikes_admitted.length, 0);
fs.writeFileSync(`${out}/receipt.json`, JSON.stringify({ ...revision(), command: `node tests/browser/gallery-listen-slice.mjs ${path.relative(root, out)}`,
  env: "PATH=$HOME/Projects/soundtrack-theme-finder-bench/.venv/bin:$PATH STF_MODEL=$HOME/Projects/soundtrack-theme-finder-bench/models/coverhunter.onnx; audio prepared with python3 -m theme_finder.prepare --source-dir $HOME/Projects/soundtrack-theme-finder-bench/library",
  data: "data/soundtrack (24 rights-verified real recordings, 8 families)", config: "data/soundtrack/retrieval_config.json",
  scope: "cold: empty feature cache, fresh server and browser. Pair labels are single-reviewed and machine-assisted except pair_01/pair_02 (MIDI-derived); family-level assertions elsewhere. Headless Chromium plays to a null sink; no human listened.",
  all_ok: allOk, lookalike_admissions_observed_not_asserted: fa, observations, checks: sub, total_ms: Date.now() - t0 }, NO_RAW, 1));
for (const o of observations) console.log(`INFO ${o.pair_id} status=${o.status} admitted=${o.admitted.map((m) => `${m.track}(${m.family === o.expected_family ? "same" : "other"}${m.role === "lookalike" ? ",LOOKALIKE" : ""},z${m.z})`).join(" ") || "none"}`);
console.log(`${allOk ? "PASS" : "FAIL"} ${sub.filter((x) => x.ok).length}/${sub.length} checks; receipt: ${out}/receipt.json`);
process.exit(allOk ? 0 : 1);
