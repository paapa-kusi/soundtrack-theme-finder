"""CoverHunter (Liu et al. 2023, arXiv:2306.09025) as a zero-shot CPU/ONNX embedder.

Input pipeline reproduces the official repo exactly (tools/extract_csi_features.py + src/cqt.py PyCqt +
src/dataset.py `shorter`):
  16 kHz mono -> peak-normalise to 0.999 -> 96-bin CQT (32 Hz .. 8 kHz, 12 bins/oct, Hamming kernels,
  25 frames/s) -> dB re. track max -> mean-pool 3 frames (8.33 fps) -> model.
The model (BatchNorm CMVN -> 6-block Conformer with 4x conv subsampling -> attentive statistics pooling)
gives one 128-d embedding per chunk, and per-frame encoder outputs at ~2.08 fps (time // 4).

Torch is only needed to export the ONNX file (`python -m bench.neural.coverhunter export`). Scoring uses
ONNX Runtime + numpy only. Weights and the cloned repo live under BENCH_HOME, never in git.
"""
from __future__ import annotations
import sys, time
from pathlib import Path
import numpy as np
import scipy.sparse

from bench.data import BENCH_HOME

REPO = BENCH_HOME / "ext/CoverHunter"            # git clone, commit 8ab82d0
CKPT = BENCH_HOME / "models/coverhunter_dl/pretrain_model"   # Google Drive 1rDZ9CDInpxQUvXRLv87mr-hfDfnV7Y-j
ONNX = BENCH_HOME / "models/coverhunter.onnx"

SR = 16000
CQT_FPS = 25          # hop 0.04 s
MEAN_SIZE = 3         # model frame rate = 25/3 fps
MODEL_FPS = CQT_FPS / MEAN_SIZE
ENC_FPS = MODEL_FPS / 4   # conformer output rate (conv2d subsampling x4)
PAD_DB = -100.0           # official pad value for chunks shorter than chunk_len


# ---------------------------------------------------------------- CQT (vectorised PyCqt) ----------
def _cqt_kernel(sr=SR, octave_resolution=12, fmin=32.0, fmax=None):
    """Identical to CoverHunter src/cqt.py PyCqt._compute_cqt_kernel."""
    fmax = fmax or sr // 2
    q = 1 / (pow(2, 1 / octave_resolution) - 1)
    nfreq = round(octave_resolution * np.log2(fmax / fmin))
    nfft = int(pow(2, np.ceil(np.log2(q * sr / fmin))))
    k = np.zeros((nfreq, nfft), dtype=complex)
    for i in range(nfreq):
        f = fmin * pow(2, i / octave_resolution)
        wl = 2 * round(q * sr / f / 2) + 1
        tk = (np.hamming(wl) * np.exp(2 * np.pi * 1j * q * np.arange(-(wl - 1) / 2, (wl - 1) / 2 + 1) / wl) / wl)
        pw = int((nfft - wl + 1) / 2)
        k[i, pw: pw + wl] = tk
    k = np.fft.fft(k, axis=1)
    k[np.absolute(k) < 0.01] = 0
    k = scipy.sparse.csr_matrix(k)
    return (np.conjugate(k) / nfft).tocsr()

_K = None

def cqt(y: np.ndarray, block: int = 512) -> np.ndarray:
    """(T, 96) dB CQT at 25 fps, numerically the official PyCqt.compute_cqt(feat_dim_first=False)
    after the official peak normalisation, but with FFTs batched over frames."""
    global _K
    if _K is None:
        _K = _cqt_kernel()
    y = np.asarray(y, dtype=np.float64)
    y = y / max(0.001, np.max(np.abs(y))) * 0.999
    step = round(SR / CQT_FPS)
    nt = int(np.floor(len(y) / step))
    nfreq, nfft = _K.shape
    yp = np.pad(y, (int(np.ceil((nfft - step) / 2)), int(np.floor((nfft - step) / 2))))
    frames = np.lib.stride_tricks.sliding_window_view(yp, nfft)[::step][:nt]
    out = np.empty((nfreq, nt))
    KT = _K.T.tocsc()
    for s in range(0, nt, block):
        F = np.fft.fft(frames[s:s + block], axis=1)          # (b, nfft)
        out[:, s:s + block] = np.abs(F @ KT).T                # (b, nfreq) -> (nfreq, b)
    out = out + 1e-9
    out = 20 * np.log10(out) - 20 * np.log10(np.max(out))
    return out.T


def shorter(feat: np.ndarray, mean_size: int = MEAN_SIZE) -> np.ndarray:
    """Official src/dataset.py `shorter`: non-overlapping mean of `mean_size` frames (tail dropped)."""
    n = len(feat) // mean_size
    return feat[: n * mean_size].reshape(n, mean_size, -1).mean(1)


def model_input(y: np.ndarray) -> np.ndarray:
    """(T', 96) float32 model-rate features for the whole track (8.33 fps)."""
    return shorter(cqt(y)).astype(np.float32)


# ---------------------------------------------------------------- torch model + ONNX export ------
def load_torch():
    import torch, yaml
    sys.path.insert(0, str(REPO))
    import src.model as sm                 # official model code, unchanged
    # CenterLoss is training-only (weight 0.0 in the released hparams) and calls .cuda() in __init__,
    # which fails on CPU-only torch; replace it with a no-op module and drop its `centers` from the
    # checkpoint (the only key removed; load is otherwise strict).
    sm.CenterLoss = lambda **kw: torch.nn.Identity()
    Model = sm.Model
    hp =yaml.safe_load((CKPT / "config/hparams.yaml").read_text())
    m = Model(hp)
    sd = torch.load(CKPT / "pt_model/g_00000040", map_location="cpu", weights_only=True)["generator"]
    sd.pop("_center_loss.centers")
    m.load_state_dict(sd, strict=True)
    return m.eval()


def _wrapper(m):
    import torch

    class Export(torch.nn.Module):
        """feat (B, T, 96) -> (embed (B, 128), frames (B, T//4-ish, 128)); same ops as Model.forward."""
        def __init__(self, m):
            super().__init__(); self.m = m

        def forward(self, x):
            x = self.m._global_cmvn(x.transpose(1, 2)).transpose(1, 2)
            lens = torch.full([x.size(0)], fill_value=x.size(1), dtype=torch.long)
            h, _ = self.m._encoder(x, xs_lens=lens, decoding_chunk_size=-1)
            return self.m._pool_layer(h), h
    return Export(m).eval()


def export(path: Path = ONNX, opset: int = 17):
    import torch
    w = _wrapper(load_torch())
    x = torch.from_numpy(np.random.default_rng(0).normal(-40, 15, (1, 1125, 96)).astype(np.float32))
    with torch.no_grad():
        torch.onnx.export(w, (x,), str(path), input_names=["feat"], output_names=["embed", "frames"],
                          dynamic_axes={"feat": {0: "B", 1: "T"}, "embed": {0: "B"}, "frames": {0: "B", 1: "T4"}},
                          opset_version=opset, do_constant_folding=True)
    return path


def parity(lengths=(1125, 900, 675, 240, 2400), seed=0):
    """max |torch - onnx| for embed and frames over random and real-scale inputs of several lengths."""
    import torch
    w = _wrapper(load_torch())
    sess = session(threads=1)
    rng = np.random.default_rng(seed)
    rows = []
    inputs = [(f"random T={T}", rng.normal(-40, 15, (2, T, 96)).astype(np.float32)) for T in lengths]
    from bench.data import split_recordings, decode
    for r in split_recordings("val")[:2]:                       # real val audio: official 135 s chunks + whole track
        F = model_input(decode(r["path"]))
        inputs.append((f"{r['id']} 135s chunks", cut(F, 1125, 1125)))
        inputs.append((f"{r['id']} whole T={len(F)}", F[None]))
    for T, x in inputs:
        with torch.no_grad():
            e_t, f_t = (v.numpy() for v in w(torch.from_numpy(x)))
        e_o, f_o = sess.run(None, {"feat": x})
        rows.append({"input": T, "embed_maxabs": float(np.abs(e_t - e_o).max()),
                     "frames_maxabs": float(np.abs(f_t - f_o).max()),
                     "embed_cos_min": float(min(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b)
                                                for a, b in zip(e_t, e_o)))})
    return rows


# ---------------------------------------------------------------- ONNX inference ----------------
def session(threads: int = 1, path: Path = ONNX):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    return ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])


def run(sess, chunks: np.ndarray):
    """chunks (B, T, 96) float32 -> (embed (B,128), frames (B,T4,128))."""
    return sess.run(None, {"feat": np.ascontiguousarray(chunks, dtype=np.float32)})


def chunk_starts(n_frames: int, chunk: int, hop: int):
    """Official _cut_one_line_with_dur rule in model frames: starts while start+chunk < n, always 0."""
    s, out = 0, []
    while s + chunk < n_frames or s == 0:
        out.append(s); s += hop
    return out


def cut(F: np.ndarray, chunk: int, hop: int) -> np.ndarray:
    out = []
    for s in chunk_starts(len(F), chunk, hop):
        c = F[s:s + chunk]
        if len(c) < chunk:
            c = np.pad(c, ((0, chunk - len(c)), (0, 0)), constant_values=PAD_DB)
        out.append(c)
    return np.stack(out)


def embed_chunks(sess, F: np.ndarray, chunk_s: float, hop_s: float, batch: int = 8):
    """L2-normalised chunk embeddings (N,128) and start times (s) for model-rate features F."""
    chunk, hop = int(round(chunk_s * MODEL_FPS)), int(round(hop_s * MODEL_FPS))
    C = cut(F, chunk, hop)
    E = np.concatenate([run(sess, C[i:i + batch])[0] for i in range(0, len(C), batch)])
    E /= np.linalg.norm(E, axis=1, keepdims=True)
    return E, np.array(chunk_starts(len(F), chunk, hop)) / MODEL_FPS


def frames_full(sess, F: np.ndarray):
    """Encoder frame outputs for the whole track in one pass (T//4, 128), L2-normalised per frame."""
    _, H = run(sess, F[None])
    H = H[0]
    return H / np.maximum(np.linalg.norm(H, axis=1, keepdims=True), 1e-9)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "parity"
    if cmd == "export":
        p = export(); print("wrote", p, f"{p.stat().st_size / 1e6:.1f} MB")
    if cmd in ("export", "parity"):
        for r in parity():
            print(r)
