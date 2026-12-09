#!/usr/bin/env python3
"""Development acceptance runner for the first vertical slice.

  python3 ops/demo_acceptance.py --evidence-dir artifacts/vertical-slice

Runs provenance, unit, CLI benchmark, shared-path, failure-taxonomy, latency
and real-browser gates against the current checkout. Writes every command,
the revision, dirty state, environment, hashes, raw predictions and the
recording path into <evidence-dir>/evidence.json. Exit code 0 only if every
required gate passes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from theme_finder.provenance import validate  # noqa: E402
from theme_finder.search import comparable, config_hash, load_config  # noqa: E402

DATA = ROOT / "data" / "dev"
GATES: list[dict] = []
COMMANDS: list[str] = []


def gate(name: str, ok: bool, **details) -> bool:
    GATES.append({"gate": name, "ok": bool(ok), **details})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {json.dumps(details)[:400]}" if not ok else ""), flush=True)
    return ok


def run(cmd: list[str], env: dict | None = None, timeout: int = 600) -> subprocess.CompletedProcess:
    COMMANDS.append(" ".join(cmd))
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env={**os.environ, **(env or {})}, timeout=timeout)


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(args: list[str]) -> tuple[subprocess.Popen, str]:
    port = free_port()
    cmd = [sys.executable, "-m", "theme_finder.server", "--port", str(port), *args]
    COMMANDS.append(" ".join(cmd))
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    url = f"http://127.0.0.1:{port}/"
    for _ in range(100):
        try:
            urllib.request.urlopen(url + "api/status", timeout=1)
            return proc, url
        except Exception:
            time.sleep(0.1)
    raise RuntimeError(f"server did not start: {cmd}")


def get(url: str) -> dict:
    return json.loads(urllib.request.urlopen(url, timeout=30).read())


def post(url: str, body: dict) -> dict:
    req = urllib.request.Request(url + "api/search", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def wait_ready(url: str, timeout: float = 60) -> None:
    t = time.time() + timeout
    while time.time() < t:
        if get(url + "api/status")["state"] in ("ready", "empty"):
            return
        time.sleep(0.2)
    raise RuntimeError("index never became ready")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence-dir", required=True)
    ap.add_argument("--skip-browser", action="store_true", help="debug only; the gate then fails")
    a = ap.parse_args()
    ev = (ROOT / a.evidence_dir).resolve() if not Path(a.evidence_dir).is_absolute() else Path(a.evidence_dir)
    ev.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="stf-accept-"))
    procs: list[subprocess.Popen] = []
    started = time.time()
    rev = run(["git", "rev-parse", "HEAD"]).stdout.strip()
    rel_ev = os.path.relpath(ev, ROOT)
    status_lines = run(["git", "status", "--porcelain", "--untracked-files=all"]).stdout.splitlines()
    dirty = [x for x in status_lines if not x[3:].startswith(rel_ev)]  # evidence outputs are not candidate code
    try:
        # 1. Provenance, including fail-closed rejection of bad entries.
        rep = validate(DATA / "manifest.jsonl", DATA)
        gate("provenance: every catalog asset matches its manifest hash and rights", rep["ok"], report=rep)
        bad = tmp / "bad"
        shutil.copytree(DATA, bad)
        rows = [json.loads(x) for x in (bad / "manifest.jsonl").read_text().splitlines()]
        rows[1]["content_sha256"] = "0" * 64           # mismatched bytes
        rows[2]["composition_rights"] = "unknown"       # unknown rights
        dropped = rows.pop(3)                           # audio with no manifest entry
        rows[4]["allowed_uses"] = dict(rows[4]["allowed_uses"], public_playback=True, redistribution=True)  # overclaim
        (bad / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        brep = validate(bad / "manifest.jsonl", bad)
        gate("provenance: mismatched hash, unknown rights and unlisted audio are rejected",
             not brep["ok"] and not brep["entries"][rows[1]["track_id"]]["ok"] and not brep["entries"][rows[2]["track_id"]]["ok"]
             and Path(dropped["audio_relpath"]).name in brep["unlisted_audio"], report=brep)
        gate("provenance: public playback or redistribution claimed while the CC0 dedication is pending is rejected",
             not brep["entries"][rows[4]["track_id"]]["ok"], reason=brep["entries"][rows[4]["track_id"]]["reason"])
        man = [json.loads(x) for x in (DATA / "manifest.jsonl").read_text().splitlines()]
        gate("rights declarations: local demo permission granted, public CC0 dedication recorded as pending (not public)",
             all(e["allowed_uses"].get("local_demo_playback") is True and e["public_dedication_status"] == "pending_owner_confirmation"
                 and e["allowed_uses"].get("public_playback") is False and e["allowed_uses"].get("redistribution") is False
                 and "CC0" not in e["composition_rights"] + e["recording_rights"] for e in man))

        # 2. Unit tests.
        ut = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
        (ev / "unit-tests.txt").write_text(ut.stdout + ut.stderr)
        gate("unit tests", ut.returncode == 0, tail=(ut.stderr or ut.stdout)[-600:])

        # 3. CLI benchmark with raw predictions.
        pr = run([sys.executable, "-m", "theme_finder.cli", "predict", "--out", str(ev / "predictions.jsonl"), "--summary", str(ev / "scores.json")])
        scores = json.loads((ev / "scores.json").read_text()) if (ev / "scores.json").exists() else {}
        per = {r["query_id"]: r for r in scores.get("per_query", [])}
        preds = {json.loads(x)["query_id"]: json.loads(x)["result"] for x in (ev / "predictions.jsonl").read_text().splitlines()} if (ev / "predictions.jsonl").exists() else {}
        q1 = per.get("q01_piano_to_boss", {})
        gate("known cross-track return (key +6, tempo x1.43, piano to brass): first admitted within 1 s",
             q1.get("pass") is True, result=q1)
        gate("reverse direction (boss query finds the piano family)", per.get("q02_boss_to_piano", {}).get("pass") is True, result=per.get("q02_boss_to_piano"))
        gate("lookalike: true match removed -> no reliable match although the decoy is eligible",
             per.get("q03_lookalike_true_removed", {}).get("pass") is True and "harbor_lookalike" in per["q03_lookalike_true_removed"]["eligible_ranks"],
             result=per.get("q03_lookalike_true_removed"))
        r1 = preds.get("q01_piano_to_boss", {})
        ranks = {c["track_id"]: c["rank"] for c in r1.get("candidates", [])}
        gate("lookalike: true match present -> ranked above the decoy and the decoy is not admitted",
             ranks.get("lantern_boss", 99) < ranks.get("harbor_lookalike", 0) and all(m["track_id"] != "harbor_lookalike" for m in r1.get("matches", [])), ranks=ranks)
        gate("lookalike query and genuine no-match queries abstain",
             all(per.get(q, {}).get("pass") for q in ("q04_lookalike_query", "q05_waltz_no_match", "q06_march_no_match")),
             results=[per.get(q) for q in ("q04_lookalike_query", "q05_waltz_no_match", "q06_march_no_match")])
        excl = {e["track_id"] for e in r1.get("excluded", [])}
        elig = {c["track_id"] for c in r1.get("candidates", [])}
        gate("exact and near-duplicate recordings are excluded by default",
             {"lantern_piano_rerelease", "lantern_piano_remaster"} <= excl and not elig & {"lantern_piano_rerelease", "lantern_piano_remaster", "lantern_piano"}
             and per.get("q07_bridge_only_in_duplicates", {}).get("pass") is True, excluded=sorted(excl))
        r2 = preds.get("q02_boss_to_piano", {})
        elig2 = [c["track_id"] for c in r2.get("candidates", [])]
        excl2 = {e["track_id"]: e.get("canonical") for e in r2.get("excluded", [])}
        gate("reverse eligibility: canonical original is ranked, re-release and remaster never enter eligible rankings",
             "lantern_piano" in elig2 and not {"lantern_piano_rerelease", "lantern_piano_remaster"} & set(elig2)
             and excl2.get("lantern_piano_rerelease") == "lantern_piano" and excl2.get("lantern_piano_remaster") == "lantern_piano"
             and r2.get("matches") and r2["matches"][0]["track_id"] == "lantern_piano" and "lantern_boss" in excl2,
             eligible=elig2, excluded=excl2)
        r8 = preds.get("q08_mixed_intro_crop", {})
        h8 = [c for c in r8.get("candidates", []) if c["track_id"] == "harbor_lookalike"]
        gate("mixed 0-6 s crop (former opening selection, CLI): Harbor Lights is scored but not admitted",
             per.get("q08_mixed_intro_crop", {}).get("pass") is True and h8 and not h8[0]["admitted"],
             harbor=h8[0]["similarity"] if h8 else None, status=r8.get("status"), tau_abs=r8.get("thresholds", {}).get("tau_abs"))
        gate("CLI benchmark overall", pr.returncode == 0, summary={k: scores.get(k) for k in ("passage_hit_at_1", "passage_hit_at_3", "false_accepts", "coverage_admitted")})

        # 4. Servers: main, empty, in-progress, missing audio, injected fault.
        p, main_url = start_server([]); procs.append(p)
        (tmp / "empty").mkdir()
        (tmp / "empty" / "manifest.jsonl").write_text("")
        p, empty_url = start_server(["--data-dir", str(tmp / "empty"), "--cache-dir", str(tmp / "c-empty")]); procs.append(p)
        p, slow_url = start_server(["--index-delay", "30", "--cache-dir", str(tmp / "c-slow")]); procs.append(p)
        miss = tmp / "missing"
        shutil.copytree(DATA, miss)
        (miss / "audio" / "lantern_boss.wav").unlink()
        p, miss_url = start_server(["--data-dir", str(miss), "--cache-dir", str(tmp / "c-miss")]); procs.append(p)
        p, fault_url = start_server(["--fault", "search"]); procs.append(p)
        for u in (main_url, miss_url, fault_url):
            wait_ready(u)

        # 5. Shared path: identical results from the API and the CLI.
        queries = [json.loads(x) for x in (DATA / "queries.jsonl").read_text().splitlines()]
        same = []
        for q in queries:
            if q["remove_track_ids"]:
                continue
            api = post(main_url, {"track_id": q["query_track_id"], "start_sec": q["start_sec"], "end_sec": q["end_sec"]})
            same.append((q["query_id"], comparable(api) == comparable(preds[q["query_id"]])))
        changed = [("lantern_piano", 3.4, 9.1), ("lantern_boss", 20.0, 24.0), ("lantern_piano", 26.0, 31.0)]
        for tid, s0, s1 in changed:
            cli = run([sys.executable, "-m", "theme_finder.cli", "search", "--track", tid, "--start", str(s0), "--end", str(s1)])
            api = post(main_url, {"track_id": tid, "start_sec": s0, "end_sec": s1})
            same.append((f"{tid}@{s0}-{s1}", comparable(json.loads(cli.stdout)) == comparable(api)))
        gate("shared path: API and CLI return identical index, ranks, timing and admission", all(ok for _, ok in same), compared=same)
        crop_api = post(main_url, {"track_id": "lantern_piano", "start_sec": 0, "end_sec": 6})
        gate("mixed 0-6 s crop through the app API: Harbor Lights is not admitted",
             all(m["track_id"] != "harbor_lookalike" for m in crop_api["matches"]) and crop_api["status"] in ("matched", "no_reliable_match"),
             status=crop_api["status"])
        lib = get(main_url + "api/library")
        first = next(t for t in lib["tracks"] if t["status"] == "indexed")
        fp = first.get("featured_phrase") or {}
        fresh = post(main_url, {"track_id": first["track_id"], "start_sec": round(fp.get("start_sec", 0), 1), "end_sec": round(fp.get("end_sec", 6), 1)})
        gate("opening selection (first ready track's catalog-featured phrase) returns a real match or abstains, never the decoy",
             bool(fp) and (fresh["status"] == "no_reliable_match" or (fresh["matches"] and fresh["matches"][0]["track_id"] != "harbor_lookalike")),
             track=first["track_id"], featured=fp, status=fresh["status"], first=fresh["matches"][0]["track_id"] if fresh["matches"] else None)
        src = {f.name: f.read_text() for f in (ROOT / "theme_finder").glob("*.py")}
        defs = [n for n, t in src.items() if "def search(" in t]
        gate("shared path: exactly one retrieval entry point, called by both server and CLI",
             defs == ["search.py"] and "search(index, req, config, fault=fault)" in src["server.py"] and "search(idx" in src["cli.py"], defined_in=defs)
        moved = post(main_url, {"track_id": "lantern_piano", "start_sec": 3.4, "end_sec": 9.1})
        base = preds["q01_piano_to_boss"]
        gate("changed query span changes the aligned output (input-sensitive)",
             moved["matches"] and moved["matches"][0]["start_sec"] != base["matches"][0]["start_sec"],
             base=base["matches"][0]["start_sec"], moved=moved["matches"][0]["start_sec"] if moved["matches"] else None)
        lbl = (ROOT / "theme_finder" / "search.py").read_text()
        gate("runtime ranking never reads labels", all(w not in lbl for w in ("annotations.jsonl", "queries.jsonl", "\"family_id\"", "expected_track")))

        # 6. Failure taxonomy through the API.
        body = {"track_id": "lantern_piano", "start_sec": 2.9, "end_sec": 8.6}
        tax = {"empty": post(empty_url, body), "indexing": post(slow_url, body),
               "unavailable": post(miss_url, {"track_id": "lantern_boss", "start_sec": 4, "end_sec": 8}),
               "failed": post(fault_url, body), "no_match": post(main_url, {"track_id": "ember_waltz", "start_sec": 1.4, "end_sec": 6.8}),
               "too_short": post(main_url, {"track_id": "lantern_piano", "start_sec": 3.0, "end_sec": 4.0})}
        want = {"empty": "index_empty", "indexing": "indexing", "unavailable": "unavailable", "failed": "failed",
                "no_match": "no_reliable_match", "too_short": "query_too_short_or_ambiguous"}
        got = {k: v["status"] for k, v in tax.items()}
        msgs = [v["message"] for v in tax.values()]
        gate("failure taxonomy: empty, in-progress, missing audio, internal failure, no match and too short are distinct",
             got == want and len(set(msgs)) == len(msgs) and tax["failed"]["error_id"] and tax["indexing"]["progress"], got=got)
        # 6b. V2 regression: an observed partial index must never publish duplicate-unsafe ranks.
        p, part_url = start_server(["--index-delay", "1.0", "--cache-dir", str(tmp / "c-partial")]); procs.append(p)
        partial, observed = None, None
        deadline = time.time() + 60
        while time.time() < deadline:
            stp = get(part_url + "api/status")
            if stp["state"] == "indexing" and stp["done"] >= 4:
                partial = post(part_url, body)
                observed = get(part_url + "api/status")
                break
            time.sleep(0.05)
        dup_ids = {"lantern_piano_rerelease", "lantern_piano_remaster"}
        part_audio = None
        if partial is not None:
            try:
                part_audio = urllib.request.urlopen(part_url + "audio/lantern_piano", timeout=10).status
            except Exception as exc:  # noqa: BLE001
                part_audio = str(exc)
        gate("partial index (observed mid-build): default search reports preparation, ranks nothing, admits no copy",
             partial is not None and observed["state"] == "indexing" and observed["searchable"] is False
             and partial["status"] == "indexing" and not partial["candidates"] and not partial["matches"]
             and partial["progress"] and partial["progress"]["done"] >= 4,
             observed={k: observed.get(k) for k in ("state", "phase", "searchable", "done", "counts")} if observed else None,
             status=partial and partial["status"], candidates=partial and [c["track_id"] for c in partial["candidates"]],
             progress=partial and partial["progress"])
        gate("partial index: already verified audio still plays while search is being prepared", part_audio == 200, audio=part_audio)
        wait_ready(part_url)
        done_res = post(part_url, body)
        gate("partial index: after publication the same request ranks the boss arrangement and no copy",
             done_res["status"] == "matched" and done_res["matches"][0]["track_id"] == "lantern_boss"
             and not dup_ids & {c["track_id"] for c in done_res["candidates"]} and dup_ids <= {e["track_id"] for e in done_res["excluded"]},
             status=done_res["status"], candidates=[c["track_id"] for c in done_res["candidates"]])
        p.terminate()

        miss_ok = post(miss_url, body)
        gate("missing audio is never returned as a match", all(c["track_id"] != "lantern_boss" for c in miss_ok["candidates"])
             and any(u["track_id"] == "lantern_boss" for u in miss_ok["unavailable"]), status=miss_ok["status"])

        # 7. Latency, cold and warm.
        bench = run([sys.executable, "-m", "theme_finder.cli", "bench", "--cold", "3", "--warm", "70", "--out", str(ev / "latency.json")])
        lat = json.loads((ev / "latency.json").read_text()) if bench.returncode == 0 else {}
        gate("latency measured cold and warm (recorded, not a pass/fail target)", bench.returncode == 0, warm=lat.get("warm"), cold=lat.get("cold"))

        # 8. Real browser.
        if a.skip_browser:
            gate("browser journey", False, reason="skipped by flag")
        else:
            env = {"STF_URLS": json.dumps({"main": main_url, "empty": empty_url, "slow": slow_url, "unavailable": miss_url, "fault": fault_url}),
                   "STF_OUT": str(ev), "STF_ANNOTATIONS": str(DATA / "annotations.jsonl")}
            # the in-progress server must still be indexing; restart it so the browser sees that state
            procs[2].terminate()
            p, slow_url2 = start_server(["--index-delay", "30", "--cache-dir", str(tmp / "c-slow2")]); procs.append(p)
            env["STF_URLS"] = json.dumps({"main": main_url, "empty": empty_url, "slow": slow_url2, "unavailable": miss_url, "fault": fault_url})
            br = run(["node", "tests/browser/e2e.mjs"], env=env, timeout=600)
            (ev / "e2e-log.txt").write_text(br.stdout + br.stderr)
            res = json.loads((ev / "e2e-results.json").read_text()) if (ev / "e2e-results.json").exists() else {}
            failed = [c for c in res.get("checks", []) if not c["ok"]]
            byname = {c["name"]: c for c in res.get("checks", [])}
            stale = next((c for n, c in byname.items() if n.startswith("abandoned search (track change, no new query)")), None)
            gate("abandoned search: changing track with a held reply and no second query settles busy, status and announcement (browser)",
                 bool(stale and stale["ok"]), check=stale)
            ident = [c for n, c in byname.items() if n.startswith("query identity:")]
            gate("query identity: new track or changed bounds clears result, evidence, comparison and held replies; V3 repro, repeat start, idle edit and recovery (browser)",
                 len(ident) == 11 and all(c["ok"] for c in ident), checks=ident, count=len(ident))
            trans = [c for n, c in byname.items() if n.startswith("transport:")]
            gate("transport: a held Play never starts or reports after comparison exit, track change, switch, seek or a newer Play; V4 repro, then audible playback (browser)",
                 len(trans) == 7 and all(c["ok"] for c in trans), checks=trans, count=len(trans))
            rec = [c for n, c in byname.items() if n.startswith("playback recovery:")]
            gate("playback recovery: a failed Play keeps its status and alert until the same recording plays audibly, then restores the search status; newer search errors and obsolete retries are untouched (browser)",
                 len(rec) == 6 and all(c["ok"] for c in rec), checks=rec, count=len(rec))
            own = [c for n, c in byname.items() if n.startswith("alert ownership:")]
            gate("alert ownership: search and playback errors keep separate visible lines and alert regions in both failure orders; each clears only on its own recovery, reset or cancellation; V6 repro (browser)",
                 len(own) == 4 and all(c["ok"] for c in own), checks=own, count=len(own))
            gate("real-browser journey (keyboard, A/B phase, loop, touch, mobile, states, recording)", br.returncode == 0 and res.get("ok"),
                 failed=failed, checks=len(res.get("checks", [])))
    finally:
        for p in procs:
            p.terminate()
        shutil.rmtree(tmp, ignore_errors=True)

    cfg = load_config()
    files = {name: sha256(ev / name) for name in ("predictions.jsonl", "scores.json", "latency.json", "e2e-results.json", "interaction.webm", "interaction-audio.webm")
             if (ev / name).exists()}
    evidence = {
        "command": "python3 ops/demo_acceptance.py --evidence-dir " + a.evidence_dir,
        "candidate_revision": rev, "dirty_paths": dirty, "dirty": bool(dirty),
        "dirty_note": f"git status excluding the evidence directory {rel_ev}",
        "ran_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "duration_s": round(time.time() - started, 1),
        "environment": {"python": platform.python_version(), "python_executable": sys.executable, "platform": platform.platform(), "machine": platform.machine(),
                        "processor": platform.processor(), "cpu_count": os.cpu_count(),
                        "node": run(["node", "--version"]).stdout.strip(), "numpy": __import__("numpy").__version__},
        "catalog": {"manifest_sha256": sha256(DATA / "manifest.jsonl"), "annotations_sha256": sha256(DATA / "annotations.jsonl"),
                    "queries_sha256": sha256(DATA / "queries.jsonl"),
                    "audio": {p.name: sha256(p) for p in sorted((DATA / "audio").glob("*.wav"))}},
        "config": cfg, "config_hash": config_hash(cfg), "seeds": "synthesis seeds 1-6 are fixed in theme_finder/library.py; retrieval is deterministic",
        "commands_run": COMMANDS, "outputs": files,
        "paths": {"raw_predictions": str(ev / "predictions.jsonl"), "recording": str(ev / "interaction.webm"), "recording_audio": str(ev / "interaction-audio.webm"), "screens": str(ev / "screens")},
        "gates": GATES, "ok": all(g["ok"] for g in GATES),
    }
    (ev / "evidence.json").write_text(json.dumps(evidence, indent=1) + "\n")
    print(f"\n{sum(g['ok'] for g in GATES)}/{len(GATES)} gates passed. Evidence: {ev / 'evidence.json'}")
    return 0 if evidence["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
