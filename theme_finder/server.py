"""Loopback-only HTTP server: static UI, library, status, audio and search.

POST /api/search calls theme_finder.search.search, the same function the CLI
benchmark calls. The server binds to 127.0.0.1 and never contacts the network.
"""
from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .index import Index
from .search import CONFIG_PATH, SearchRequest, load_config, search

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}


def make_handler(index: Index, config: dict, fault: str | None):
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
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, obj, code: int = 200):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self):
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
            f = (WEB / path.lstrip("/")).resolve()
            if WEB.resolve() in f.parents and f.is_file():
                return self._send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))
            self._json({"error": "not found"}, 404)

        do_HEAD = do_GET

        def do_POST(self):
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
    ap.add_argument("--data-dir", default=str(ROOT / "data" / "dev"))
    ap.add_argument("--manifest", default=None, help="defaults to <data-dir>/manifest.jsonl")
    ap.add_argument("--cache-dir", default=str(ROOT / ".cache" / "index"))
    ap.add_argument("--config", default=str(CONFIG_PATH))
    ap.add_argument("--index-delay", type=float, default=0.0, help="test hook: seconds to wait per track while indexing")
    ap.add_argument("--fault", choices=["search"], default=None, help="test hook: make every search raise internally")
    a = ap.parse_args(argv)
    data = Path(a.data_dir)
    index = Index(Path(a.manifest) if a.manifest else data / "manifest.jsonl", data,
                  Path(a.cache_dir) if a.cache_dir else None, delay=a.index_delay)
    index.build_in_background()
    httpd = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(index, load_config(Path(a.config)), a.fault))
    print(f"Soundtrack Theme Finder on http://127.0.0.1:{httpd.server_address[1]}/", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
