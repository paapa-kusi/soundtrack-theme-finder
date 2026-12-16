"""Build the normalisation cohort from the INST-dev audio (needs scripts/fetch_model.py and `scripts/fetch_audio.py inst-dev`).

    python3 scripts/build_cohort.py [--audio-dir data/instrumental/audio]

93 excerpts: three 30 s centre crops (25/50/75 % of the recording) of every INST-dev recording, as CoverHunter encoder
frames. The result (data/cohort/cohort-inst-dev-v1.npz) is derived from the unlicensed CoverHunter model, so it is
generated locally and never committed. The dev rule below is the one in bench/inst.py `split_rows('dev')`.
"""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from theme_finder import coverhunter as ch
from theme_finder.audio import read_wav, to_16k


def dev_rows():
    rows = [json.loads(l) for l in (ROOT / "data" / "instrumental" / "manifest.jsonl").read_text().splitlines() if l.strip()]
    dev = set(json.loads((ROOT / "bench" / "inst_split.json").read_text())["dev"])
    out = [r for r in rows if r.get("role") == "member" and r["family"] in dev]
    dis = sorted((r for r in rows if r.get("role") != "member"), key=lambda r: r["track_id"])
    return out + dis[0::2]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio-dir", default=str(ROOT / "data" / "instrumental" / "audio"))
    ap.add_argument("--out", default=str(ROOT / "data" / "cohort" / "cohort-inst-dev-v1.npz"))
    a = ap.parse_args(argv)
    sess = ch.session(threads=2)
    ex, ids = [], []
    for r in dev_rows():
        f = Path(a.audio_dir) / r["file"]
        if not f.is_file():
            print(f"missing {f}; run: python3 scripts/fetch_audio.py inst-dev", file=sys.stderr); return 1
        if hashlib.sha256(f.read_bytes()).hexdigest() != r["sha256"]:
            print(f"{f} does not match the pinned sha256 in the manifest (different ffmpeg build?); refusing to build a different cohort", file=sys.stderr); return 1
        H = ch.encode(sess, to_16k(read_wav(f.read_bytes()))).astype(np.float16).astype(np.float32)
        for k, frac in enumerate((0.25, 0.5, 0.75)):
            n = int(30 * ch.ENC_FPS); c = int(frac * len(H)); s = min(max(0, c - n // 2), max(0, len(H) - n))
            x = H[s:s + n]
            if len(x) == n:
                ex.append(x.astype(np.float16)); ids.append(f"{r['track_id']}@{k}")
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, frames=np.stack(ex), ids=np.array(ids))
    print(len(ex), "excerpts", ex[0].shape, "->", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
