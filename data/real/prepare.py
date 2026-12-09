"""Place the three real recordings in data/real/audio, byte-verified against manifest.jsonl.

Inputs are the already downloaded originals (MP3) named in each entry's ``prepared_from``.
For each track the source MP3 must match its recorded size and sha256. Then:
  1. if ``<source-dir>/<track_id>.wav`` exists with the manifest content_sha256, it is
     hard-linked (or copied, across filesystems) into data/real/audio, so no second copy is made;
  2. otherwise the MP3 is decoded with the command in ``transformations``
     (ffmpeg -i src -ac 1 -ar 22050 -c:a pcm_s16le; byte-exact with ffmpeg 8.1.1).
The result must match content_sha256 and pcm_sha256 or nothing is placed. No network access.

    python3 data/real/prepare.py --source-dir <dir with debra_air.mp3, papalin_air.mp3, debra_kanon.mp3>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pcm_sha256(p: Path) -> str:
    with wave.open(str(p), "rb") as w:
        return hashlib.sha256(w.readframes(w.getnframes())).hexdigest()


def verified(p: Path, e: dict) -> bool:
    return p.is_file() and sha256_file(p) == e["content_sha256"] and pcm_sha256(p) == e["pcm_sha256"]


def prepare(source_dir: Path, out_dir: Path = HERE) -> list[str]:
    entries = [json.loads(l) for l in (out_dir / "manifest.jsonl").read_text().splitlines() if l.strip()]
    errors, log = [], []
    for e in entries:
        tid, src = e["track_id"], e["prepared_from"]
        mp3 = source_dir / src["file"]
        if not mp3.is_file() or mp3.stat().st_size != src["bytes"] or sha256_file(mp3) != src["sha256"]:
            errors.append(f"{tid}: source {mp3} missing or not the recorded bytes ({src['sha256'][:12]})")
            continue
        dest = out_dir / e["audio_relpath"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        if verified(dest, e):
            log.append(f"{tid}: already in place, verified")
            continue
        tmp = Path(tempfile.mkdtemp(dir=dest.parent)) / dest.name
        sibling = source_dir / f"{tid}.wav"
        if verified(sibling, e):
            try:
                os.link(sibling, tmp)
                how = "hard-linked verified WAV"
            except OSError:
                shutil.copyfile(sibling, tmp)
                how = "copied verified WAV"
        else:
            cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(mp3), "-ac", "1", "-ar", "22050", "-c:a", "pcm_s16le", str(tmp)]
            try:
                subprocess.run(cmd, check=True)
            except (OSError, subprocess.CalledProcessError) as exc:
                errors.append(f"{tid}: decode failed: {exc}")
                shutil.rmtree(tmp.parent, ignore_errors=True)
                continue
            how = "decoded from MP3"
        if verified(tmp, e):
            tmp.replace(dest)
            log.append(f"{tid}: {how}, sha256 {e['content_sha256'][:12]} pcm {e['pcm_sha256'][:12]} verified")
        else:
            errors.append(f"{tid}: prepared WAV does not match the manifest hashes ({how}); not placed")
        shutil.rmtree(tmp.parent, ignore_errors=True)
    for line in log:
        print(line)
    for line in errors:
        print("ERROR " + line, file=sys.stderr)
    return errors


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source-dir", required=True, type=Path)
    sys.exit(1 if prepare(ap.parse_args().source_dir) else 0)
