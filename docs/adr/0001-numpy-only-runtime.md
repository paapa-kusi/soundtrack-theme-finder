# ADR 0001: numpy-only retrieval runtime, stdlib server

Status: accepted for the first slice (B1).

## Decision
The runtime depends on Python 3.11+ and numpy only. Audio I/O uses the stdlib `wave` module (16-bit mono WAV).
The STFT, pitch-class features and alignment are written in numpy. The server is stdlib `http.server.ThreadingHTTPServer`, bound to 127.0.0.1.

## Alternatives considered
- librosa (CQT, HPSS, chroma), suggested by R1. Rejected for the slice. It adds numba and soundfile, and pinning them on the Intel Mac is a risk. The synthetic library has no tuning offset or heavy drums that would need CQT tuning correction or HPSS. Revisit it when independent recordings arrive.
- soundfile or ffmpeg decoding. Not needed: the library is WAV, and WAV also avoids encoder-delay offsets in timestamps (R3).
- A web framework (Flask or FastAPI). Rejected. Four routes don't need one, and stdlib keeps setup to `python3 -m theme_finder.server`.

## Consequences
Only 22.05 kHz mono 16-bit WAV is accepted. Any other format is rejected with a clear error, and the track shows as failed or unavailable.
