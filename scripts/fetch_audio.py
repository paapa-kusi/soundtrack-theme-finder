#!/usr/bin/env python3
"""Download the CC-licensed audio a fresh clone needs, and verify it against the manifests.

    python3 scripts/fetch_audio.py gallery     # 24 tracks -> data/soundtrack/audio
    python3 scripts/fetch_audio.py inst-dev    # 31 tracks -> data/instrumental/audio
    python3 scripts/fetch_audio.py gallery --out /some/dir

Needs Python 3.11+ (standard library only) and ffmpeg + ffprobe on PATH.

ok                WAV sha256 equals the manifest.
unverified-bytes  WAV sha256 differs (e.g. another ffmpeg build) but the duration is within 0.05 s.
                  The file is written; the app's hash check will still reject it.
FAILED            Nothing written. Exit code 1.

Re-running skips files whose sha256 already matches. Credits go to ATTRIBUTION.txt next to the
audio; for the gallery it is credits/ATTRIBUTION.txt, because `theme_finder.cli validate` rejects
unlisted files directly inside the audio folder.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import wave
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "generic-audio-fetcher/1.0 (Python-urllib)"
HOST_DELAY_S = 2.0
# Wikimedia answers 429 to bursts of original-file downloads from generic clients.
SLOW_HOSTS = {"upload.wikimedia.org": 15.0}
MAX_WAIT_S = 600
TRIES = 5
DURATION_TOL_S = 0.05


class Failed(Exception):
    """This track cannot be written; the message is the reason."""


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pcm_sha256(path: Path) -> str:
    with wave.open(str(path), "rb") as w:
        return hashlib.sha256(w.readframes(w.getnframes())).hexdigest()


# --- download ---------------------------------------------------------------------------------

class LogRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).netloc != urlsplit(req.full_url).netloc:
            print(f"  redirect to another host ({code}): {req.full_url} -> {newurl}", flush=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(LogRedirects)
LAST_REQUEST: dict[str, float] = {}


def download(url: str, dest: Path) -> None:
    """One request at a time, spaced per host, with backoff on transient errors."""
    if urlsplit(url).scheme not in ("http", "https"):
        raise Failed(f"missing or non-http URL: {url!r}")
    host = urlsplit(url).netloc
    for attempt in range(1, TRIES + 1):
        time.sleep(max(0.0, LAST_REQUEST.get(host, -1e9) + SLOW_HOSTS.get(host, HOST_DELAY_S) - time.monotonic()))
        backoff = 5 * 2 ** (attempt - 1)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with OPENER.open(req, timeout=60) as resp, dest.open("wb") as out:
                shutil.copyfileobj(resp, out)
                expected = resp.headers.get("Content-Length")
            if expected and dest.stat().st_size != int(expected):
                raise OSError(f"truncated: {dest.stat().st_size} of {expected} bytes")
            return
        except urllib.error.HTTPError as e:
            error = f"HTTP {e.code}"
            if e.code not in (408, 429, 500, 502, 503, 504):
                raise Failed(f"{error} for {url}") from None
            retry_after = e.headers.get("Retry-After", "")
            if retry_after.isdigit():
                backoff = max(backoff, int(retry_after))
                error += f" (Retry-After {retry_after} s)"
        except (OSError, http.client.HTTPException) as e:
            error = str(e) or type(e).__name__
        finally:
            LAST_REQUEST[host] = time.monotonic()
        if attempt < TRIES:
            wait = min(backoff, MAX_WAIT_S)
            print(f"  {error} for {url}; retry {attempt}/{TRIES - 1} in {wait} s", flush=True)
            time.sleep(wait)
    raise Failed(f"{error} for {url} after {TRIES} attempts")


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a" and dict(attrs).get("href"):
            self.hrefs.append(dict(attrs)["href"])


class Sources:
    """Downloads shared between tracks: several gallery rows come out of the same zip."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.done: dict[str, Path | Failed] = {}

    def file(self, url: str) -> Path:
        if url not in self.done:
            dest = self.tmp / f"dl-{len(self.done)}"
            try:
                download(url, dest)
                self.done[url] = dest
            except Failed as e:
                self.done[url] = e
        if isinstance(self.done[url], Failed):
            raise self.done[url]
        return self.done[url]

    def zip_linked_from(self, page_url: str, name: str) -> Path:
        """The manifest lists a page plus a zip name; fetch the same-host link with that name."""
        links = Links()
        links.feed(self.file(page_url).read_text(errors="replace"))
        for href in links.hrefs:
            url = urljoin(page_url, href)
            if unquote(urlsplit(url).path).rsplit("/", 1)[-1] == name:
                if urlsplit(url).netloc != urlsplit(page_url).netloc:
                    raise Failed(f"{name} is linked on another host: {url}")
                return self.file(url)
        raise Failed(f"no link to {name} on {page_url}")


# --- convert and verify -----------------------------------------------------------------------

def recipe(transformations: str) -> tuple[str, list[str], str | None]:
    """(source extension, ffmpeg output options, zip name) from the manifest field.

    Only the options listed here are accepted, so the field is never executed as a command.
    """
    m = re.search(r"ffmpeg(?: -v error -nostdin -y)? -i (.+?) ((?:-(?:ss|t|ac|ar|c:a) [\w.:]+ )+)\S+\.wav", transformations)
    ext = m and re.search(r"(\.(?:ogg|oga|mp3|flac|wav))>?$", m[1])
    if not ext:
        raise Failed(f"cannot parse the ffmpeg recipe: {transformations!r}")
    zipped = re.match(r"Extracted from (.+?\.zip) ", transformations)
    return ext[1], m[2].split(), zipped[1] if zipped else None


def run(cmd: list[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if p.returncode:
        raise Failed(f"{Path(cmd[0]).name} failed: {p.stderr.strip()[-300:]}")
    return p.stdout


def candidates(row: dict, sources: Sources, ext: str, zip_name: str | None, work: Path):
    """Yield (label, source file): the download itself, or each matching member of the zip."""
    url = row.get("download_url") or ""
    if not zip_name:
        yield "download", sources.file(url)
        return
    with zipfile.ZipFile(sources.zip_linked_from(url, zip_name)) as z:
        for i, info in enumerate(z.infolist()):
            name = info.filename
            if info.is_dir() or name.startswith("__MACOSX") or not name.lower().endswith(ext):
                continue
            member = work / f"member{i}{ext}"  # our own name; archive paths are never used on disk
            member.write_bytes(z.read(info))
            yield name, member


def fetch_track(row: dict, sources: Sources, dest: Path) -> tuple[str, str]:
    """Write dest and return (status, detail), or raise Failed."""
    if dest.is_file() and sha256(dest) == row["sha256"]:
        return "ok", "already present"
    ext, opts, zip_name = recipe(row["transformations"])
    with tempfile.TemporaryDirectory(dir=sources.tmp) as tmp:
        work = Path(tmp)
        same_pcm, same_length, seen = [], [], []
        for n, (label, src) in enumerate(candidates(row, sources, ext, zip_name, work)):
            if row.get("original_sha256") and sha256(src) != row["original_sha256"]:
                raise Failed(f"original sha256 mismatch ({src.stat().st_size} bytes, expected {row.get('original_bytes')})")
            out = work / f"out{n}.wav"
            run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), *opts, str(out)])
            picked = f"zip member {label!r}" if zip_name else ""
            if sha256(out) == row["sha256"]:
                os.replace(out, dest)
                return "ok", picked
            seconds = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)]))
            seen.append(seconds)
            if pcm_sha256(out) == row["pcm_sha256"]:
                same_pcm.append((out, picked, "PCM sha256 matches"))
            elif abs(seconds - row["duration_s"]) <= DURATION_TOL_S:
                same_length.append((out, picked, "PCM sha256 differs, duration matches"))
        matches = same_pcm[:1] or same_length
        if len(matches) == 1:
            out, picked, note = matches[0]
            os.replace(out, dest)
            return "unverified-bytes", "; ".join(filter(None, [note, picked]))
        if matches:
            raise Failed(f"{len(matches)} zip members have the expected duration and none matches by hash")
        if not seen:
            raise Failed(f"no {ext} file in the zip")
        got = ", ".join(f"{s:.3f}" for s in seen[:5])
        raise Failed(f"duration mismatch: got {got} s, manifest {row['duration_s']} s")


# --- sets -------------------------------------------------------------------------------------

def read_manifest(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def inst_dev_rows() -> list[dict]:
    """Same selection as bench.inst.split_rows('dev'), without its numpy/onnx imports."""
    rows = read_manifest(ROOT / "data" / "instrumental" / "manifest.jsonl")
    dev = json.loads((ROOT / "bench" / "inst_split.json").read_text())["dev"]
    members = [r for r in rows if r.get("role") == "member" and r["family"] in dev]
    others = sorted((r for r in rows if r.get("role") != "member"), key=lambda r: r["track_id"])
    return members + others[0::2]


def write_attribution(rows: list[dict], out: Path, path: Path) -> None:
    fields = ("title", "creator", "license_name", "license_url", "source_url", "attribution_text")
    lines = [" | ".join(" ".join(str(r[k]).split()) for k in fields) for r in rows if (out / r["file"]).is_file()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("title | creator | licence | licence url | source | attribution\n" + "".join(f"{x}\n" for x in lines), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("set", choices=["gallery", "inst-dev"])
    ap.add_argument("--out", type=Path, help="output directory")
    args = ap.parse_args(argv)
    missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
    if missing:
        sys.exit(f"error: {' and '.join(missing)} not found on PATH. Install ffmpeg and run again.")
    print(run(["ffmpeg", "-version"]).splitlines()[0])

    if args.set == "gallery":
        rows = read_manifest(ROOT / "data" / "soundtrack" / "manifest.jsonl")
        default = ROOT / "data" / "soundtrack" / "audio"
    else:
        rows = inst_dev_rows()
        default = ROOT / "data" / "instrumental" / "audio"
    out = args.out or default
    out.mkdir(parents=True, exist_ok=True)
    print(f"{args.set}: {len(rows)} tracks -> {out}", flush=True)

    results = []
    with tempfile.TemporaryDirectory(prefix=".fetch-", dir=out) as tmp:
        sources = Sources(Path(tmp))
        for n, row in enumerate(rows, 1):
            try:
                if Path(row["file"]).name != row["file"]:
                    raise Failed(f"unsafe file name {row['file']!r}")
                status, detail = fetch_track(row, sources, out / row["file"])
            except (Failed, OSError, zipfile.BadZipFile, wave.Error, KeyError, ValueError) as e:
                status, detail = "FAILED", str(e) if isinstance(e, Failed) else f"{type(e).__name__}: {e}"
                if (out / str(row.get("file"))).is_file():
                    detail += " (an older file that does not match is still there)"
            results.append((row["track_id"], status, detail))
            print(f"[{n}/{len(rows)}] {row['track_id']}: {status} {detail}".rstrip(), flush=True)

    credits = out / "credits" / "ATTRIBUTION.txt" if args.set == "gallery" else out / "ATTRIBUTION.txt"
    write_attribution(rows, out, credits)
    width = max(len(t) for t, _, _ in results)
    print(f"\n{'track':<{width}}  status            detail")
    for track, status, detail in results:
        print(f"{track:<{width}}  {status:<16}  {detail}".rstrip())
    counts = {s: sum(r[1] == s for r in results) for s in ("ok", "unverified-bytes", "FAILED")}
    print("\n" + ", ".join(f"{v} {k}" for k, v in counts.items()))
    print(f"credits: {credits}")
    if not args.out and args.set == "inst-dev":
        ignored = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", str(out / "x.wav")],
                                 capture_output=True).returncode if shutil.which("git") else 0
        if ignored == 1:
            print("reminder: data/instrumental/audio/ is not gitignored. Add it to .gitignore; never commit audio.")
    return 1 if counts["FAILED"] else 0


if __name__ == "__main__":
    sys.exit(main())
