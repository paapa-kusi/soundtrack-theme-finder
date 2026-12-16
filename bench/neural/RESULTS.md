# Neural lane: pretrained cover models on CPU/ONNX (val split only)

Date: 2026-12-11. Machine: i9-9880H, CPU only. Split: `val` from `bench/split.json` (40 songs, 80 recordings, 335.6 min of audio). The `test` split was never loaded, scored or looked at in this lane, and `bench/neural/score.py` refuses any split except `val`. No model was trained or fine-tuned. Every model is used zero-shot, as published.

## Val results

The metrics come from `bench.metrics.report(S_val, songs_val)`. tau is the smallest threshold that keeps the partner-removed FPR at or below 5% on val. "Embed" covers CQT plus ONNX. "Search" covers all pair scoring. Both are CPU seconds per audio minute, single process, with ONNX Runtime `intra_op_num_threads=1` and BLAS, OMP and numba each at 1 thread.

| method (val) | MAP | MR1 | P@1 | P@10 | tau | FPR | TPR | embed s/min | search s/min |
|---|---|---|---|---|---|---|---|---|---|
| DSP `dsp-val-e4875ca1` (lead) | 0.366 | 19.24 | 0.288 | 0.475 | 0.9734 | 0.050 | 0.050 | 14.0 total | |
| DSP best so far, `qmax-val-367fff96` (lead) | 0.683 | | 0.650 | | | | 0.475 | 2.7 total | |
| **CoverHunter `whole`** | **0.950** | **1.35** | **0.925** | 0.988 | 0.8524 | 0.050 | 0.825 | 2.25 | <0.001 |
| CoverHunter `chunk135` (official eval rule) | 0.934 | 1.66 | 0.912 | 0.975 | 0.8498 | 0.050 | **0.850** | 2.21 | <0.001 |
| CoverHunter `framedtw` (passage-capable) | 0.921 | 1.35 | 0.887 | **1.000** | 0.7051 | 0.050 | 0.812 | 2.25 | 0.305 |
| CoverHunter `seg60` | 0.929 | 1.74 | 0.912 | 0.963 | 0.9035 | 0.050 | 0.700 | 2.26 | 0.001 |
| CoverHunter `seg45` | 0.899 | 2.45 | 0.887 | 0.925 | 0.9214 | 0.050 | 0.650 | 2.26 | 0.002 |
| CoverHunter `seg30` | 0.835 | 2.60 | 0.787 | 0.950 | 0.9527 | 0.050 | 0.200 | 2.26 | 0.002 |
| CoverHunter `seg20` | 0.780 | 4.24 | 0.738 | 0.887 | 0.9632 | 0.050 | 0.000 | 2.26 | 0.002 |

The lead's DSP rows were recomputed here from the lead's val matrices with `bench.metrics.report`. Blank cells were not printed by that recomputation; the full numbers are in the lead's JSON files.

Window protocol (PROTOCOL.md: three 30 s excerpts per recording, taken at 25/50/75% of its duration). Each excerpt is encoded on its own and searched against the full gallery tracks, with the query's own recording masked. That gives 240 queries. tau is set on these queries' partner-removed top-1 scores.

| window method (val) | P@1 | MAP | tau | FPR | TPR | search s/query |
|---|---|---|---|---|---|---|
| `win-framedtw`: excerpt frames vs reference whole-track frames, subsequence DTW | **0.800** | 0.831 | 0.5748 | 0.050 | **0.654** | 0.082 |
| `win-seg30`: excerpt embedding vs reference 30 s segment embeddings (hop 15 s), max cosine | 0.762 | 0.803 | 0.9090 | 0.050 | 0.371 | 0.002 |

The DSP window protocol was not computed in this lane. That number belongs to the lead's DSP path.

Is the gap real? `python -m bench.neural.compare` runs a paired bootstrap that resamples songs, 10,000 draws.
- `whole` vs `qmax-367fff96`: ΔMAP = +0.266, 95% CI [+0.151, +0.391]. Queries where the partner ranks higher: 28 for `whole`, 1 for DSP. No draw had Δ ≤ 0.
- `chunk135` vs `qmax-367fff96`: ΔMAP = +0.251, CI [+0.136, +0.376].
- `framedtw` vs `qmax-367fff96`: ΔMAP = +0.238, CI [+0.128, +0.358].

The first candidate won decisively, so per the brief no further candidates were added (see "Not run").

### Variant definitions (all in `bench/neural/score.py`)
- `chunk135` follows the official `src/eval_testset.py` rule: 135 s chunks with a 135 s hop. The tail past the last full chunk is dropped unless the track is shorter than one chunk; a short track is padded with -100 dB. The track score is the maximum cosine over chunk pairs.
- `whole` encodes the whole track in one ONNX pass and takes the cosine of the pooled 128-d embeddings. That is longer than the 81–135 s training chunks, but it works and has the highest val MAP.
- `segW` uses W-second chunks with a W/2 hop, each encoded alone. The track score is the mean of the top 3 query-segment best matches, the same aggregation as the DSP baseline.
- `framedtw` uses the per-frame Conformer outputs from the whole-track pass (128-d, about 2.08 fps, L2-normalised). The query is cut into 20 s windows with a 10 s hop. Each window is aligned into the reference with `bench.dsp._sdtw` on cost 1 - cos, with no key shifts, since the model was trained with pitch-roll augmentation. The track score is the mean of the top 3 windows. This is the passage-retrieval route: the DTW path gives a time-aligned match in the reference.

Saved matrices use the `bench/mkmatrix.py` format: `S[q, r]` over `split_recordings('val')` order, diagonal `-inf`, and the meta JSON carries `songs`, `ids` and the CPU numbers. All files are in `~/Projects/soundtrack-theme-finder-bench/matrices/`:
`neural-coverhunter-{whole-val-67ede583, chunk135-val-f46a0eed, framedtw-val-1e1f8e17, seg20-val-0b01e38f, seg30-val-4d1fa924, seg45-val-0c4e2fd5, seg60-val-6eebbb6e}.npy`.
The window matrices are `neural-coverhunter-win-{framedtw-val-c949bf72, seg30-val-14936bd7}.npy`, with shape (240, 80). Row `3*i+k` is excerpt k of recording i. The summary is in `neural-coverhunter-val-summary.json`.

### CPU cost detail
- The CQT front end costs 2.14 s per audio minute, which is 95% of embedding cost. The ONNX model costs 0.07 s/min for `chunk135` and 0.11 s/min for whole-track or segment passes. Encoding the three 30 s window excerpts costs 0.82 s per recording-minute, almost all of it CQT.
- **Caveat:** the timed run shared the machine with other lanes, with load average between 200 and 430. CPU seconds under that much hyperthread contention are inflated, so treat them as upper bounds. A quiet-machine re-time is still owed.
- Optimization left on the table, deliberately: the CQT kernel's support spans FFT bins 30–8766 of 16384, past N/2. An `rfft` plus a conjugate fold could cut the CQT roughly in half and stay exact. I kept the bit-exact official form for the benchmark.

## Model, parity, files
- **Model:** CoverHunter (Liu et al. 2023, arXiv:2306.09025). Code is from github.com/Liu-Feng-deeplearning/CoverHunter at commit `8ab82d0`. The checkpoint is the README-linked Google Drive file `1rDZ9CDInpxQUvXRLv87mr-hfDfnV7Y-j` (`pretrain_model.tar.gz`, 68.5 MB, sha256 `d1919252…9d1`), using `g_00000040` (sha256 `8594b2ab…2283`). It downloaded publicly with `gdown`, with no sign-in. The README says it was trained on SHS100K-train and that Covers80 is not in its training set.
- **ONNX:** `~/Projects/soundtrack-theme-finder-bench/models/coverhunter.onnx`, 11.7 MB, opset 17, sha256 `9c04fac8…a981`. Input is `feat` (B, T, 96), with dynamic B and T. Outputs are `embed` (B, 128) and `frames` (B, T4, 128). It has 2.2M inference parameters; the 3.84M-parameter training CE head is not exported.
- **Input pipeline reproduced:** peak-normalise to 0.999, then the official 96-bin PyCqt (32 Hz to 8 kHz, 25 fps, dB relative to the track maximum), then 3-frame mean pooling. My vectorised CQT matched the official `src/cqt.py` with max abs diff 0.0 dB on a 60 s val excerpt. (That copy was removed from the repository on 2026-12-15 for licence reasons; the code now loads the author's own `src/cqt.py` at run time and gives identical features. See README, Licensing.)
- **PyTorch vs ONNX parity:** max |Δ| ≤ 1e-3 is required. Output of `python -m bench.neural.coverhunter parity`, also saved to `models/coverhunter-parity.txt`:

| input | embed max abs diff | frames max abs diff | min cosine |
|---|---|---|---|
| random T=1125/900/675/240/2400 | ≤ 2.1e-6 | ≤ 2.4e-5 | 1.0000000 |
| Abracadabra#1 (val), 135 s chunks / whole T=1856 | 5.1e-7 / 3.5e-7 | 2.9e-6 / 3.6e-6 | 1.0 |
| Addicted_To_Love#1 (val), 135 s chunks / whole T=3031 | 3.6e-7 / 3.1e-7 | 3.8e-6 / 3.4e-6 | 1.0 |

## Licenses and terms (checked 2026-12-11)

| model | code license | weights terms | local eval | ship weights in a public demo |
|---|---|---|---|---|
| CoverHunter | **none**: the repo has no LICENSE file and the GitHub API reports `license: null`. The CoverHunterMPS fork also has none. | Public Drive link in the README with no stated terms | OK (public, research use) | **Not permitted as-is.** With no license, default copyright applies, so redistributing the weights or code needs explicit permission from the author (Feng Liu). |
| MOVE / Re-MOVE | AGPL-3.0 (repo LICENSE; GitHub API agrees) | `saved_models/*.pt` sit in the AGPL repo | OK | Allowed only under AGPL-3.0, meaning the combined app's source must be offered under AGPL, including to network users. Not scored here. |
| MERT-v1-95M | n/a | CC-BY-NC-4.0 (Hugging Face model card tag) | OK | Non-commercial only, with attribution. Not scored here. |

**Shipping consequence:** the best model cannot go into the public demo bundle without the author's permission. This is Paapa's call. The options are: (a) ask the author for a license; (b) ship DSP in the demo and report CoverHunter as a benchmark-only result; (c) score MOVE or Re-MOVE as the clean-license neural candidate (see below).

## Not run, failures and dead ends
- **MOVE / Re-MOVE: not scored.** The brief says to stop adding candidates once the first one wins decisively. Scoring them would also need cremaPCP features, from `crema` with a TensorFlow/Keras chord model, at 44.1 kHz with hop 4096. The bench venv runs Python 3.13 and has no TensorFlow, so it would need a separate Python 3.11 venv. The MOVE README warns that other chroma variants may underperform, so a librosa-chroma stand-in would not be a fair test. Estimated cost: one Python 3.11 venv with TensorFlow and about 30–60 minutes. This is only worth doing if the license question pushes toward an AGPL model.
- **MERT: not scored**, for the same stop rule. With a CC-BY-NC license it can't ship commercially anyway.
- Upstream `src/loss.py` `CenterLoss.__init__` calls `.cuda()` and fails on CPU torch. The loader replaces it with a no-op, since it is training-only with weight 0.0. It also drops the checkpoint's `_center_loss.centers`; that is the only key removed, and the load is otherwise `strict=True`. Upstream files are unchanged.
- `pip install "onnx<1.18"` tried to build from source and stalled. I used binary wheels instead: `pip install --only-binary=:all: "typeguard<3" onnx "protobuf>=5,<7"`. typeguard<3 is needed for upstream's `check_argument_types`. protobuf is pinned below 7 because of the venv's opentelemetry-proto. The venv also sees base-Anaconda packages, so `import onnx` resolves to 1.17.0. Export worked with torch 2.5.1 and onnxruntime 1.23.0.
- Short segments embedded alone (`seg20`, `seg30`) are weak, especially at the operating point (TPR 0.00 and 0.20). Generic 20–30 s chunks produce high-scoring false matches, which is out of distribution for a model trained on 81–135 s chunks. For passage search, use frame-level outputs with alignment (`framedtw` / `win-framedtw`), not short pooled embeddings.

## Exact commands
```bash
cd <repo worktree>; B=~/Projects/soundtrack-theme-finder-bench
git clone https://github.com/Liu-Feng-deeplearning/CoverHunter.git $B/ext/CoverHunter && git -C $B/ext/CoverHunter checkout 8ab82d0
mkdir -p $B/models/coverhunter_dl && (cd $B/models/coverhunter_dl && $B/.venv/bin/gdown 1rDZ9CDInpxQUvXRLv87mr-hfDfnV7Y-j && tar xzf pretrain_model.tar.gz)
$B/.venv/bin/pip install --only-binary=:all: gdown "typeguard<3" onnx "protobuf>=5,<7"
$B/.venv/bin/python -m bench.neural.coverhunter export      # writes models/coverhunter.onnx, prints parity
$B/.venv/bin/python -m bench.neural.coverhunter parity      # parity only (random + 2 real val tracks)
$B/.venv/bin/python -m bench.neural.score val               # all val matrices + summary (~50 min under heavy load)
$B/.venv/bin/python -m bench.neural.compare $B/matrices/neural-coverhunter-whole-val-67ede583.npy $B/matrices/qmax-val-367fff96.npy
```
Scoring needs only `onnxruntime`, `numpy`, `scipy` and `bench.dsp` (numba, for `framedtw`). Torch is needed only for export and parity.
