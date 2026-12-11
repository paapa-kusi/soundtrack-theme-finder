"""Place the library's WAVs into data/soundtrack/audio after checking every hash.

    python3 -m theme_finder.prepare --source-dir ~/Projects/soundtrack-theme-finder-bench/library

The WAVs are CC-licensed (see data/soundtrack/README.md) but not committed; a release bundle ships them with credits.
Nothing that fails its pinned sha256 is copied.
"""
from __future__ import annotations
import argparse, hashlib, shutil, sys
from pathlib import Path
from .provenance import load_manifest

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-dir", required=True)
    ap.add_argument("--data", default=str(ROOT / "data" / "soundtrack"))
    a = ap.parse_args(argv)
    data, src = Path(a.data), Path(a.source_dir).expanduser()
    (data / "audio").mkdir(parents=True, exist_ok=True)
    bad = 0
    for e in load_manifest(data / "manifest.jsonl"):
        f = src / e["file"]
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != e["sha256"]:
            print(f"SKIP {e['track_id']}: {f} missing or hash mismatch", file=sys.stderr); bad += 1
            continue
        shutil.copyfile(f, data / "audio" / e["file"]); print("ok", e["track_id"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
