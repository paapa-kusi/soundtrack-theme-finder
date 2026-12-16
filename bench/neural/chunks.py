"""Chunking helpers for the CoverHunter whole-track / 135 s chunk variants (our code; uses theme_finder.coverhunter)."""
import numpy as np
from theme_finder.coverhunter import MODEL_FPS, PAD_DB, run


def chunk_starts(n_frames: int, chunk: int, hop: int):
    """Chunk starts in model frames: while start+chunk < n, always including 0."""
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
