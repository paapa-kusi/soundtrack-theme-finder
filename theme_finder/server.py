"""Loopback-only HTTP server: static UI, library, status, audio, search and private compare.

POST /api/search calls theme_finder.search.search, the same function the CLI
benchmark calls. POST /api/compare takes two user files, decodes them with
ffmpeg inside a temporary directory that is deleted before the response is
sent, and runs that same search() over the pair; nothing is cached or kept.
The server binds to 127.0.0.1 and never contacts the network.
"""
from __future__ import annotations

import argparse
import email
import email.policy
import json
import subprocess
import sys
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import features as F
from .index import Index, TrackRecord
from .search import CONFIG_PATH, SearchRequest, load_config, search
from . import coverhunter as ch
from .audio import SR, read_wav, to_16k

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
# The page may talk only to this origin: no third-party script, font, image or request can load.
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self' blob:; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
MAX_UPLOAD_BYTES = 160 * 1024 * 1024  # request body, both files
MAX_DECODED_SEC = 600                 # per file; longer files are refused, not silently cut
DECODE_TIMEOUT_SEC = 120
_COMPARE_LOCK = threading.Lock()      # one private comparison at a time on a laptop CPU


# ---- private compare ---------------------------------------------------------
class FileProblem(Exception):
    """A user file that cannot be compared. which is "a" or "b"; code is a stable machine tag."""

    def __init__(self, which: str, code: str, message: str):
        super().__init__(message)
        self.which, self.code, self.message = which, code, message


def sniff_audio(data: bytes) -> str | None:
    """Return "wav" or "mp3" from the file's own bytes (the file name is never trusted), else None."""
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:3] == b"ID3":
        return "mp3"
    head = data[:8192]
    for i in range(len(head) - 3):  # an MP3 frame sync: 11 set bits, valid version and layer
        if head[i] == 0xFF and (head[i + 1] & 0xE0) == 0xE0 and (head[i + 1] & 0x18) != 0x08 and (head[i + 1] & 0x06) != 0:
            return "mp3"
    return None


def decode_to_mono(data: bytes, which: str, workdir: Path):
    """ffmpeg -> 22.05 kHz mono samples (float64 in [-1, 1]). Raises FileProblem or RuntimeError."""
    kind = sniff_audio(data)
    if kind is None:
        raise FileProblem(which, "unsupported", "This is not an MP3 or WAV file.")
    src, dst = workdir / f"{which}.{kind}", workdir / f"{which}.out.wav"
    src.write_bytes(data)
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), "-t", str(MAX_DECODED_SEC + 1),
           "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(dst)]
    try:
        run = subprocess.run(cmd, capture_output=True, timeout=DECODE_TIMEOUT_SEC)
    except FileNotFoundError as exc:
        raise RuntimeError("ffmpeg is not installed or not on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ffmpeg timed out while decoding") from exc
    if run.returncode != 0 or not dst.is_file() or dst.stat().st_size <= 44:
        raise FileProblem(which, "corrupt", "The file looks like audio but could not be decoded. It may be damaged or truncated.")
    x = read_wav(dst.read_bytes())
    if len(x) / SR > MAX_DECODED_SEC:
        raise FileProblem(which, "too_long", f"The recording is longer than {MAX_DECODED_SEC // 60} minutes. Trim it and try again.")
    if len(x) / SR < 2.0:
        raise FileProblem(which, "too_short", "The recording is shorter than 2 seconds.")
    return x


def compare_private(file_a: bytes, file_b: bytes, start_sec: float, end_sec: float, config: dict,
                    names: tuple = ("A", "B"), fault: str | None = None) -> dict:
    """Where does A[start_sec:end_sec] come back in B? The one swap point for a future in-browser matcher.

    Decodes both files in a temporary directory, builds a two-recording index in memory with no cache
    directory, and calls the same search() as the library path. The directory is gone when this returns.
    """
    with tempfile.TemporaryDirectory(prefix="stf-private-") as tmp:
        work = Path(tmp)
        xa, xb = decode_to_mono(file_a, "a", work), decode_to_mono(file_b, "b", work)
        (work / "manifest.jsonl").write_text("")
        idx = Index(work / "manifest.jsonl", work, None)  # cache_dir=None: nothing is stored by content hash
        recs, info = {}, {}
        for tid, x, name in (("a", xa, names[0]), ("b", xb, names[1])):
            feats, peaks = F.features(x), F.peaks(x)
            sess = idx._session()
            frames = ch.encode(sess, to_16k(x)) if sess is not None else None
            meta = {"track_id": tid, "title": name, "duration_sec": round(len(x) / SR, 3), "attribution_text": ""}
            from . import cohort as CO
            st = "indexed" if frames is not None else "needs_model"
            bg = CO.background(frames, spans=(8, 15, 30)) if (frames is not None and tid == "b") else None
            recs[tid] = TrackRecord(meta=meta, status=st, feats=feats, frames=frames, bg=bg, peaks=peaks, dup_group=tid, prep=st, playable=True,
                                    reason="" if frames is not None else "the matching model is not installed (run scripts/fetch_model.py once)")
            info[tid] = {"name": name, "duration_sec": meta["duration_sec"], "peaks": peaks}
        idx.tracks, idx.state, idx.phase = recs, "ready", "ready"
        res = search(idx, SearchRequest(track_id="a", start_sec=start_sec, end_sec=end_sec, max_results=1), config, fault=fault)
    res.pop("request", None)
    return dict(res, private=True, a=info["a"], b=info["b"])


def parse_multipart(ctype: str, body: bytes) -> dict:
    msg = email.message_from_bytes(b"Content-Type: " + ctype.encode("latin-1", "replace") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body,
                                   policy=email.policy.HTTP)
    if not msg.is_multipart():
        raise ValueError("expected multipart/form-data")
    out = {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if name:
            out[name] = (part.get_filename(), part.get_payload(decode=True) or b"")
    return out


def handle_compare(ctype: str, body: bytes, config: dict, fault: str | None) -> tuple[int, dict]:
    try:
        parts = parse_multipart(ctype, body)
        fa, fb = parts["a"][1], parts["b"][1]
        start, end = float(parts["start_sec"][1].decode()), float(parts["end_sec"][1].decode())
        names = tuple((parts[k][0] or k.upper())[:120] for k in ("a", "b"))
    except Exception as exc:
        return 400, {"status": "invalid_query", "message": "Malformed compare request.", "reason": str(exc)}
    with _COMPARE_LOCK:
        try:
            return 200, compare_private(fa, fb, start, end, config, names, fault=fault)
        except FileProblem as p:
            return 200, {"status": "unsupported_file", "which": p.which, "code": p.code, "message": p.message,
                         "name": names[0 if p.which == "a" else 1], "private": True}
        except Exception as exc:
            return 500, {"status": "failed", "message": "Comparison failed. This is a problem with the app, not with your files.",
                         "error_id": uuid.uuid4().hex[:8], "reason": f"{type(exc).__name__}: {exc}", "private": True}


def make_handler(index: Index, config: dict, fault: str | None, web: Path = WEB):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ThemeFinder/0.1"

        def log_message(self, fmt, *args):  # quiet; no audio or query data in logs
            pass

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, obj, code: int = 200):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def _local(self) -> bool:
            """Reject a DNS-rebound Host or a cross-site Origin: only this page may use the loopback API."""
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            if host not in LOCAL_HOSTS:
                return False
            origin = self.headers.get("Origin")
            return origin is None or origin == f"http://{self.headers.get('Host')}"

        def do_GET(self):
            if not self._local():
                return self._json({"error": "forbidden"}, 403)
            path = self.path.split("?", 1)[0]
            if path == "/":
                path = "/index.html"
            if path == "/api/library":
                snap = index.snapshot()
                with index.lock:
                    tracks = [{"track_id": t, "title": r.meta.get("title", t), "duration_sec": r.meta.get("duration_sec"),
                               "status": r.status, "prep": r.prep, "playable": r.playable, "reason": r.reason, "attribution": r.meta.get("attribution_text", ""),
                               "instrumentation": r.meta.get("instrumentation", ""),
                               "source_tier": r.meta.get("source_tier", ""), "license": r.meta.get("recording_rights", ""),
                               "public_license": r.meta.get("intended_public_license", ""),
                               "public_status": r.meta.get("public_dedication_status", ""),
                               "featured_phrase": r.meta.get("featured_phrase"),
                               "peaks": r.peaks} for t, r in index.tracks.items()]
                return self._json({"state": snap["state"], "searchable": snap["searchable"], "phase": snap["phase"],
                                   "done": snap["done"], "total": snap["total"],
                                   "index_version": snap["index_version"], "tracks": tracks})
            if path == "/api/status":
                return self._json(index.snapshot())
            if path.startswith("/audio/"):
                tid = path[len("/audio/"):]
                with index.lock:
                    rec = index.tracks.get(tid)
                # Playback needs only verified source audio, so it works while search is still being prepared.
                if rec is None or not rec.playable:
                    return self._json({"error": "unavailable", "reason": rec.reason if rec else "unknown track"}, 404)
                data = (index.data_dir / rec.meta["audio_relpath"]).read_bytes()
                return self._send(200, data, "audio/wav")
            f = (web / path.lstrip("/")).resolve()
            if web.resolve() in f.parents and f.is_file():
                return self._send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))
            self._json({"error": "not found"}, 404)

        do_HEAD = do_GET

        def do_POST(self):
            if not self._local():
                return self._json({"error": "forbidden"}, 403)
            if self.path == "/api/compare":
                n = int(self.headers.get("Content-Length", "0") or 0)
                if n <= 0 or n > MAX_UPLOAD_BYTES:
                    return self._json({"status": "unsupported_file", "code": "too_large", "which": "a", "name": "",
                                       "message": f"The two files together must be under {MAX_UPLOAD_BYTES // (1024 * 1024)} MB."}, 413)
                code, out = handle_compare(self.headers.get("Content-Type", ""), self.rfile.read(n), config, fault)
                return self._json(out, code)
            if self.path != "/api/search":
                return self._json({"error": "not found"}, 404)
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0") or 0)) or b"{}")
                req = SearchRequest(track_id=str(body["track_id"]), start_sec=float(body["start_sec"]),
                                    end_sec=float(body["end_sec"]), max_results=int(body.get("max_results", 5)),
                                    include_duplicates=bool(body.get("include_duplicates", False)))
            except Exception as exc:
                return self._json({"status": "invalid_query", "message": "Malformed search request.", "reason": str(exc)}, 400)
            self._json(search(index, req, config, fault=fault))

    return Handler


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Serve the Soundtrack Theme Finder demo on loopback.")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data-dir", default=str(ROOT / "data" / "soundtrack"))
    ap.add_argument("--manifest", default=None, help="defaults to <data-dir>/manifest.jsonl")
    ap.add_argument("--cache-dir", default=str(ROOT / ".cache" / "index"))
    ap.add_argument("--config", default=str(CONFIG_PATH))
    ap.add_argument("--web-dir", default=str(WEB), help="test hook: serve the UI from another directory")
    ap.add_argument("--index-delay", type=float, default=0.0, help="test hook: seconds to wait per track while indexing")
    ap.add_argument("--fault", choices=["search"], default=None, help="test hook: make every search raise internally")
    a = ap.parse_args(argv)
    data = Path(a.data_dir)
    index = Index(Path(a.manifest) if a.manifest else data / "manifest.jsonl", data,
                  Path(a.cache_dir) if a.cache_dir else None, delay=a.index_delay)
    index.build_in_background()
    httpd = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(index, load_config(Path(a.config)), a.fault, Path(a.web_dir)))
    print(f"Soundtrack Theme Finder on http://127.0.0.1:{httpd.server_address[1]}/", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
