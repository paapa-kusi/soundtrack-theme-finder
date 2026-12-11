"""Covers80 loading, decoding cache and the pinned split.

Audio stays outside the repo (BENCH_HOME, default ~/Projects/soundtrack-theme-finder-bench).
Covers80 is commercial music distributed by LabROSA for research; it is used for local
evaluation only and is never copied into the repo, the demo library or the release bundle.
"""
from __future__ import annotations
import json, os, subprocess, hashlib
from pathlib import Path
import numpy as np

BENCH_HOME = Path(os.environ.get("BENCH_HOME", Path.home() / "Projects/soundtrack-theme-finder-bench"))
C80 = BENCH_HOME / "covers80/coversongs/covers32k"
CACHE = BENCH_HOME / "cache"
SPLIT_FILE = Path(__file__).with_name("split.json")
SR = 16000  # native rate of the 32 kbps Covers80 mp3s

def recordings():
    """160 recordings as dicts: id, song, side ('1'|'2'), path."""
    out = []
    for side, lst in (("1", "list1.list"), ("2", "list2.list")):
        for line in (C80 / lst).read_text().split():
            song = line.split("/")[0]
            out.append({"id": f"{song}#{side}", "song": song, "side": side, "path": C80 / (line + ".mp3")})
    return out

def decode(path: Path, sr: int = SR) -> np.ndarray:
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{path}|{sr}".encode()).hexdigest()[:16]
    f = CACHE / f"{key}.npy"
    if f.exists():
        return np.load(f)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    y = np.frombuffer(raw, dtype="<f4").copy()
    np.save(f, y)
    return y

def make_split(seed: int = 20261211):
    songs = sorted({r["song"] for r in recordings()})
    rng = np.random.default_rng(seed)
    perm = list(rng.permutation(songs))
    return {"seed": seed, "val": sorted(perm[:40]), "test": sorted(perm[40:]),
            "note": "split by song (family); 40 songs = 80 recordings each; train is empty because every model is used as published/zero-shot"}

def load_split():
    return json.loads(SPLIT_FILE.read_text())

def split_recordings(name: str):
    s = set(load_split()[name])
    return [r for r in recordings() if r["song"] in s]

if __name__ == "__main__":
    import sys
    if "--write-split" in sys.argv:
        SPLIT_FILE.write_text(json.dumps(make_split(), indent=1))
        print("wrote", SPLIT_FILE)
    rs = recordings()
    print(len(rs), "recordings;", sum(p["path"].exists() for p in rs), "files present")
