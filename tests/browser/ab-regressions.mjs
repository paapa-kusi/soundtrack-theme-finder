// Regression checks for two A/B bugs, written to FAIL on the code that had them (commit 154b6f3 and earlier):
//   (a) after an A/B switch the ruler (#pos) showed the previous side's time until the next animation frame;
//   (b) the live-region announcement said "Press B to hear it" although no B shortcut existed or was active.
// Standalone:  node tests/browser/ab-regressions.mjs [--web-dir <dir>]   (uses data/soundtrack; exit 1 on any failure)
// Imported by private-player.mjs, which passes its own page and check recorder.
import { chromium, startServer, waitReady, makeChecks, findAndWait, st, useQuery, AUDIO_TAP } from "./lib.mjs";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function abRegressions(p, check) {
  await useQuery(p, "little_town_snes", 0, 16.4);  // pair_01 query: the MIDI-backed Little Town theme, expected to match little_town_orch
  let s = await findAndWait(p);
  const ok = s.result.status === "matched" && s.mode === "compare" && s.active === "A";
  check("regression setup: Find matched and compare is open on A", ok, { status: s.result.status, active: s.active });
  const B = s.sides.B, A = s.sides.A;

  // (a1) paused: the ruler text must already describe B in the same task as the click, not one frame later.
  const sync = await p.evaluate(() => { document.querySelector("#side-b").click(); return document.querySelector("#pos").textContent; });
  const t = (txt) => { const m = /^([AB]) (\d+):(\d+\.\d)/.exec(txt); return m ? { side: m[1], sec: +m[2] * 60 + +m[3] } : null; };
  const k = t(sync);
  const aOk = !!k && k.side === "B" && k.sec >= B.start - 0.05 && k.sec <= B.end + 0.05;
  // (a2) playing: sample the ruler on every frame across a switch back to A; no frame may show B's time on A or the reverse.
  // The B button also starts the transport, so B is now playing.
  await p.waitForFunction(() => window.__stf.state().playing); await sleep(400);
  const frames = await p.evaluate(() => new Promise((res) => {
    const out = []; document.querySelector("#side-a").click(); out.push(document.querySelector("#pos").textContent);
    let n = 0; const f = () => { out.push(document.querySelector("#pos").textContent); if (++n < 40) requestAnimationFrame(f); else res(out); }; requestAnimationFrame(f);
  }));
  const bad = frames.map(t).filter((x) => !x || x.side !== "A" || x.sec < A.start - 0.3 || x.sec > A.end + 0.3);
  check("(a) ruler follows the active side at once after an A/B switch (paused and playing)", aOk && bad.length === 0,
    { sync_after_click: sync, expected_B_span: [B.start, B.end], frames: frames.length, bad_frames: bad.length, first_frame: frames[0] });
  await p.click("#play"); await p.waitForFunction(() => !window.__stf.state().playing);

  // (b) whatever the announcement advertises must work: run Find again and obey it.
  await p.click("#side-a");  // back to A, paused
  await p.waitForFunction(() => window.__stf.state().active === "A");
  async function announced() { await p.waitForFunction(() => /match/i.test(document.querySelector("#announcer").textContent), null, { timeout: 5000 }); return p.textContent("#announcer"); }
  await p.click("#find"); await p.waitForFunction(() => window.__stf.state().result, null, { timeout: 120000 });
  const said = await announced();
  let followed = null;
  if (/press b/i.test(said)) {  // shortcut advertised: pressing B must switch to B and play
    await p.keyboard.press("b"); await sleep(600); const x = await st(p); followed = { active: x.active, playing: x.playing };
  }
  const keyOk = /press b/i.test(said) ? followed.active === "B" && followed.playing : /B button/i.test(said);
  check("(b) announcement advertises a B shortcut only if pressing B works", keyOk, { said, followed });
  if (followed?.playing) await p.click("#play");

  // (b2) with single-key shortcuts switched off, the announcement must not advertise a key.
  await p.click("#more summary"); await p.uncheck("#keys-on");
  await p.click("#side-a"); await p.click("#find"); await p.waitForFunction(() => window.__stf.state().result, null, { timeout: 120000 });
  const said2 = await announced();
  check("(b) with shortcuts off the announcement does not advertise a key", !/press b/i.test(said2), { said: said2 });
  await p.check("#keys-on");
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const wi = process.argv.indexOf("--web-dir");
  const { sub, check } = makeChecks();
  const srv = await startServer({ webDir: wi > 0 ? process.argv[wi + 1] : null });
  const browser = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
  try {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 } }); await ctx.addInitScript(AUDIO_TAP);
    const p = await ctx.newPage(); await p.goto(srv.url); await waitReady(p);
    await abRegressions(p, check);
  } catch (e) { check("runner completed", false, { error: String(e).slice(0, 300) }); }
  finally { await browser.close(); srv.stop(); }
  process.exit(sub.every((x) => x.ok) ? 0 : 1);
}
