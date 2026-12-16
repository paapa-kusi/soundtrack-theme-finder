"""Fixed impostor cohort for reference-side normalisation: 3 x 30 s centre crops of every INST-dev recording.
python -m bench.build_cohort  ->  data/cohort/cohort-inst-dev-v1.npz  (frames float16; recordings are PD/CC, see data/instrumental)"""
import numpy as np
from pathlib import Path
from bench import inst
from theme_finder import coverhunter as ch

if __name__ == "__main__":
    ex, ids = [], []
    for r in inst.split_rows("dev"):
        H = inst.feats(r)[1]
        for k, frac in enumerate((0.25, 0.5, 0.75)):
            n = int(30 * ch.ENC_FPS); c = int(frac * len(H)); a = min(max(0, c - n // 2), max(0, len(H) - n))
            x = H[a:a + n]
            if len(x) == n:
                ex.append(x.astype(np.float16)); ids.append(f"{r['track_id']}@{k}")
    out = Path("data/cohort"); out.mkdir(exist_ok=True)
    np.savez_compressed(out / "cohort-inst-dev-v1.npz", frames=np.stack(ex), ids=np.array(ids))
    print(len(ex), "excerpts", ex[0].shape)
