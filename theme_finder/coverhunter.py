"""CoverHunter encoder: runtime glue only (NumPy, SciPy, onnxruntime; no torch).

CoverHunter (github.com/Liu-Feng-deeplearning/CoverHunter, commit 8ab82d0) carries NO licence, so this repository
contains none of its code, weights or encoder outputs. `scripts/fetch_model.py` clones the author's repository and
downloads the author's checkpoint onto the user's machine (models/_build/CoverHunter, models/coverhunter.onnx). At
run time this module loads the author's own `src/cqt.py` from that clone (PyCqt and `shorter`) for the constant-Q
front end and feeds the result to the exported ONNX model. Without that fetch the matcher cannot run.
Set STF_COVERHUNTER_SRC to use a clone elsewhere and STF_MODEL for another ONNX path.
"""
from __future__ import annotations
import importlib.util, os, sys, types
from pathlib import Path
import numpy as np
import scipy.sparse  # noqa: F401  (the author's cqt.py uses scipy.sparse after only `import scipy`)

ENCODER_TAG = "coverhunter-8ab82d0-g40"   # which published checkpoint produced cached frames
ROOT = Path(__file__).resolve().parent.parent
ONNX = Path(os.environ.get("STF_MODEL", ROOT / "models" / "coverhunter.onnx"))
SR = 16000
CQT_FPS = 25          # hop 0.04 s
MEAN_SIZE = 3         # model frame rate = 25/3 fps
MODEL_FPS = CQT_FPS / MEAN_SIZE
ENC_FPS = MODEL_FPS / 4   # conformer output rate (conv2d subsampling x4)
PAD_DB = -100.0           # official pad value for chunks shorter than chunk_len


# ---------------------------------------------------------------- front end: the author's own code, loaded from the clone
SRC = Path(os.environ.get("STF_COVERHUNTER_SRC", ROOT / "models" / "_build" / "CoverHunter"))
_UP = None
_PYCQT = None


def _upstream():
    """The author's src/cqt.py, loaded by file path from the user's clone (it needs only numpy and scipy; its unused
    librosa import is stubbed when librosa is absent)."""
    global _UP
    if _UP is None:
        f = SRC / "src" / "cqt.py"
        if not f.is_file():
            raise FileNotFoundError(f"CoverHunter source not found at {SRC}; run scripts/fetch_model.py (see README)")
        if "librosa" not in sys.modules:
            try:
                import librosa  # noqa: F401
            except ImportError:
                sys.modules["librosa"] = types.ModuleType("librosa")
        spec = importlib.util.spec_from_file_location("coverhunter_upstream_cqt", f)
        _UP = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_UP)
    return _UP


def available() -> bool:
    return (SRC / "src" / "cqt.py").is_file() and ONNX.is_file()


def cqt(y: np.ndarray) -> np.ndarray:
    """(T, 96) dB constant-Q at 25 frames/s: peak-normalise to 0.999, then the author's PyCqt (hop 0.04 s, 32 Hz to 8 kHz)."""
    global _PYCQT
    up = _upstream()
    if _PYCQT is None:
        _PYCQT = up.PyCqt(sample_rate=SR, hop_size=1 / CQT_FPS)
    y = np.asarray(y, dtype=np.float64)
    y = y / max(0.001, np.max(np.abs(y))) * 0.999
    return _PYCQT.compute_cqt(signal_float=y, feat_dim_first=False)


def model_input(y: np.ndarray) -> np.ndarray:
    """(T', 96) float32 model-rate features for the whole track (8.33 fps): the author's `shorter` over 3 frames."""
    return _upstream().shorter(cqt(y), MEAN_SIZE).astype(np.float32)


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
