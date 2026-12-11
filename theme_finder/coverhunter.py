"""CoverHunter CQT front end and ONNX runtime (NumPy, SciPy, onnxruntime; no torch).

The front end reproduces the CQT of the CoverHunter reference code (github.com/Liu-Feng-deeplearning/CoverHunter,
commit 8ab82d0, src/cqt.py) with the FFTs batched over frames; it was checked against the reference
(max abs diff 0.0 dB on a 60 s excerpt). The model weights are NOT in this repository: see scripts/fetch_model.py.
The upstream repository carries no license, so this front end and the model need the author's permission before
they are redistributed in a public release.
"""
from __future__ import annotations
import os
from pathlib import Path
import numpy as np
import scipy.sparse

ENCODER_TAG = "coverhunter-8ab82d0-g40"   # which published checkpoint produced cached frames
ROOT = Path(__file__).resolve().parent.parent
ONNX = Path(os.environ.get("STF_MODEL", ROOT / "models" / "coverhunter.onnx"))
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




# ---- ONNX inference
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



def frames_full(sess, F: np.ndarray):
    """Encoder frame outputs for a whole recording in one pass: (T//4, 128), L2-normalised, ENC_FPS per second."""
    _, H = run(sess, F[None])
    H = H[0]
    return H / np.maximum(np.linalg.norm(H, axis=1, keepdims=True), 1e-9)


def encode(sess, y16k: np.ndarray) -> np.ndarray:
    """16 kHz mono float samples -> L2-normalised encoder frames."""
    return frames_full(sess, model_input(y16k))
