"""Deterministic pure-numpy synthesis of the original development library.

Every note, chord and drum hit is written in this file. No samples, SoundFonts
or third-party recordings are used, so the composition and the recording are
both original works of this project (local demo use; public CC0-1.0 dedication pending, see data/dev/RIGHTS.md).
"""
from __future__ import annotations

import io
import wave

import numpy as np

SR = 22050
SYNTH_VERSION = "stf-synth-1"


def midi_hz(m: float) -> float:
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def _t(n: int) -> np.ndarray:
    return np.arange(n, dtype=np.float64) / SR


def _attack(x: np.ndarray, sec: float) -> np.ndarray:
    n = min(len(x), max(1, int(sec * SR)))
    x[:n] *= np.linspace(0.0, 1.0, n)
    return x


def _release(x: np.ndarray, sec: float) -> np.ndarray:
    n = min(len(x), max(1, int(sec * SR)))
    x[-n:] *= np.linspace(1.0, 0.0, n)
    return x


def piano(f: float, dur: float) -> np.ndarray:
    n = int((dur + 0.6) * SR)
    t = _t(n)
    x = np.zeros(n)
    for h in range(1, 7):
        if f * h > SR / 2 - 500:
            break
        x += (1.0 / h ** 1.3) * np.sin(2 * np.pi * f * h * t) * np.exp(-t * (1.2 + 0.7 * h))
    x = _attack(x, 0.005)
    hold = int(dur * SR)
    x[hold:] *= np.exp(-np.arange(n - hold) / (0.12 * SR))
    return x


def brass(f: float, dur: float) -> np.ndarray:
    n = int((dur + 0.08) * SR)
    t = _t(n)
    vib = 1.0 + 0.004 * np.sin(2 * np.pi * 5.2 * t)
    x = np.zeros(n)
    for h in range(1, 9):
        if f * h > SR / 2 - 500:
            break
        x += (1.0 / h) * np.sin(2 * np.pi * f * h * t * vib)
    return _release(_attack(x * 0.8, 0.04), 0.08)


def strings(f: float, dur: float) -> np.ndarray:
    n = int((dur + 0.2) * SR)
    t = _t(n)
    x = np.zeros(n)
    for h in range(1, 6):
        x += (1.0 / h ** 1.6) * np.sin(2 * np.pi * f * h * t + 0.3 * h)
    return _release(_attack(x, 0.15), 0.2)


def pluck(f: float, dur: float) -> np.ndarray:
    n = int((dur + 0.5) * SR)
    t = _t(n)
    x = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t * 6)
    x += 0.15 * np.sin(2 * np.pi * 3 * f * t) * np.exp(-t * 9)
    return _attack(x * np.exp(-t * 3.0), 0.003)


def bass(f: float, dur: float) -> np.ndarray:
    n = int((dur + 0.05) * SR)
    t = _t(n)
    x = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * 2 * f * t)
    return _release(_attack(x, 0.01), 0.05)


def kick() -> np.ndarray:
    n = int(0.3 * SR)
    t = _t(n)
    freq = 45 + 70 * np.exp(-t * 25)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    return np.sin(phase) * np.exp(-t * 14)


def hat(rng: np.random.Generator) -> np.ndarray:
    n = int(0.06 * SR)
    noise = rng.standard_normal(n + 2)
    x = np.diff(noise, 2)  # crude high-pass
    return 0.15 * x * np.exp(-_t(n) * 70)


INSTRUMENTS = {"piano": piano, "brass": brass, "strings": strings, "pluck": pluck, "bass": bass}


class Score:
    """A list of timed events rendered into a mono float buffer."""

    def __init__(self, bpm: float, seconds: float, seed: int):
        self.spb = 60.0 / bpm
        self.buf = np.zeros(int(seconds * SR) + SR)
        self.rng = np.random.default_rng(seed)

    def note(self, beat: float, beats: float, midi: float, inst: str, vel: float = 1.0) -> None:
        x = INSTRUMENTS[inst](midi_hz(midi), beats * self.spb) * vel
        self._mix(beat, x)

    def chord(self, beat: float, beats: float, midis, inst: str, vel: float) -> None:
        for m in midis:
            self.note(beat, beats, m, inst, vel)

    def drum(self, beat: float, kind: str, vel: float = 1.0) -> None:
        self._mix(beat, (kick() if kind == "kick" else hat(self.rng)) * vel)

    def _mix(self, beat: float, x: np.ndarray) -> None:
        i = int(round(beat * self.spb * SR))
        j = min(len(self.buf), i + len(x))
        self.buf[i:j] += x[: j - i]

    def seconds(self, beat: float) -> float:
        return beat * self.spb

    def to_wav_bytes(self, total_seconds: float) -> bytes:
        x = self.buf[: int(total_seconds * SR)]
        x = x / (np.max(np.abs(x)) + 1e-9) * 0.89
        return pcm_to_wav(np.round(x * 32767).astype("<i2"))


def pcm_to_wav(pcm: np.ndarray) -> bytes:
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.astype("<i2").tobytes())
    return bio.getvalue()


def read_wav(data: bytes) -> np.ndarray:
    with wave.open(io.BytesIO(data), "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise ValueError("expected 16-bit mono WAV")
        sr = w.getframerate()
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    if sr != SR:
        raise ValueError(f"expected {SR} Hz, got {sr}")
    return pcm.astype(np.float64) / 32768.0
