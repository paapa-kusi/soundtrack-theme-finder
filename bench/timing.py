"""CPU cost of the shipped path on real audio: python -m bench.timing  (writes bench/results/timing.json).
Encodes the first 120 s of three gallery tracks (single thread) and times the passage search of a 15 s query against
the full frames of every other gallery track. Needs the gallery audio and the fetched model."""
import os, json, time, platform
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"
from pathlib import Path
import numpy as np
from theme_finder import coverhunter as ch
from theme_finder.audio import read_wav, to_16k
from theme_finder.match import passage_match

ROOT = Path(__file__).resolve().parent.parent
tracks = ["little_town_snes", "airship_orch", "old_tower_med"]
sess = ch.session(threads=1)
enc_cpu, enc_audio, frames = 0.0, 0.0, {}
for t in tracks:
    y = to_16k(read_wav((ROOT / "data/soundtrack/audio" / f"{t}.wav").read_bytes()))[:16000 * 120]
    c = time.process_time(); H = ch.encode(sess, y); enc_cpu += time.process_time() - c; enc_audio += len(y) / 16000
    frames[t] = H
ref = np.concatenate(list(frames.values()))
q = frames["little_town_snes"][: int(15 * ch.ENC_FPS)]
reps = []
for _ in range(5):
    c = time.process_time(); passage_match(q, ref); reps.append(time.process_time() - c)
out = {"encode_cpu_s_per_audio_min": round(enc_cpu / (enc_audio / 60), 3), "encoded_audio_s": enc_audio,
       "search_cpu_s_15s_query_vs_ref": round(float(np.median(reps)), 4), "ref_minutes": round(len(ref) / ch.ENC_FPS / 60, 2),
       "loadavg_1m": os.getloadavg()[0], "machine": platform.processor() or platform.machine(), "threads": 1}
(ROOT / "bench/results/timing.json").write_text(json.dumps(out, indent=1)); print(out)
