#!/usr/bin/env python3
"""
rambodwnldr backend - a small self-hosted video downloader.

Serves the rambodwnldr page and performs REAL downloads on your own
server using yt-dlp + ffmpeg. No third-party downloader sites involved.

Endpoints:
  GET  /                -> the rambodwnldr page (index.html)
  POST /api/info        -> {url} -> title, thumbnail, quality list
  GET  /api/download    -> ?url=...&fid=... -> the file itself

Optional: drop a cookies.txt next to this file (exported from your
browser) if YouTube shows "Sign in to confirm you're not a bot"
errors - common on datacenter/VPS IPs. See README.md.
"""

import os
import re
import shutil
import tempfile

import yt_dlp
from flask import Flask, abort, jsonify, request, send_file

BASE = os.path.dirname(os.path.abspath(__file__))


def find_cookies():
    # Next to app.py (VPS), or Render's secret-file location.
    for cand in (os.path.join(BASE, "cookies.txt"), "/etc/secrets/cookies.txt"):
        if os.path.exists(cand):
            return cand
    return None

app = Flask(__name__)


@app.after_request
def add_cors(resp):
    # Lets the page live on a different host (e.g. InfinityFree)
    # while this backend runs on a VPS.
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp


@app.route("/api/info", methods=["OPTIONS"])
def info_options():
    return ("", 204)


def ydl_opts(extra=None):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    cookies = find_cookies()
    if cookies:
        opts["cookiefile"] = cookies
    if extra:
        opts.update(extra)
    return opts


def safe_name(name):
    name = re.sub(r'[\\/:*?"<>|]+', "_", name or "video").strip()
    return name[:120] or "video"


@app.get("/")
def home():
    return send_file(os.path.join(BASE, "index.html"))


@app.post("/api/info")
def info():
    data = request.get_json(force=True, silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url:
        return jsonify(error="Paste a video link first."), 400
    try:
        with yt_dlp.YoutubeDL(ydl_opts()) as ydl:
            meta = ydl.extract_info(url, download=False)
    except Exception as e:
        return jsonify(error="Could not fetch that link: %s" % e), 400

    if meta.get("_type") == "playlist":
        entries = meta.get("entries") or []
        if entries:
            meta = entries[0]

    # Pick the best video format per resolution (prefer mp4).
    best_by_height = {}
    for f in meta.get("formats", []):
        h = f.get("height")
        if not h or not f.get("vcodec") or f.get("vcodec") == "none":
            continue
        score = (1 if f.get("ext") == "mp4" else 0, f.get("tbr") or 0)
        if h not in best_by_height or score > best_by_height[h][0]:
            best_by_height[h] = (score, f)

    formats = []
    for h in sorted(best_by_height, reverse=True):
        f = best_by_height[h][1]
        formats.append({
            "id": f["format_id"],
            "label": "%dp" % h,
            "ext": f.get("ext", "mp4"),
            "note": f.get("format_note") or "",
        })
    formats.append({"id": "mp3-320", "label": "MP3 audio", "ext": "mp3", "note": "320 kbps"})
    formats.append({"id": "mp3-128", "label": "MP3 audio", "ext": "mp3", "note": "128 kbps"})

    return jsonify(
        title=meta.get("title"),
        thumbnail=meta.get("thumbnail"),
        duration=meta.get("duration"),
        formats=formats,
    )


@app.get("/api/download")
def download():
    url = (request.args.get("url") or "").strip()
    fid = (request.args.get("fid") or "").strip()
    if not url or not fid:
        abort(400)

    tmp = tempfile.mkdtemp(prefix="rambodwnldr-")
    try:
        if fid.startswith("mp3"):
            quality = "320" if fid.endswith("320") else "128"
            opts = ydl_opts({
                "format": "bestaudio/best",
                "outtmpl": os.path.join(tmp, "%(title).120s.%(ext)s"),
                "postprocessors": [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": quality,
                }],
            })
        else:
            opts = ydl_opts({
                "format": "%s+bestaudio/best" % fid,
                "merge_output_format": "mp4",
                "outtmpl": os.path.join(tmp, "%(title).120s.%(ext)s"),
            })

        with yt_dlp.YoutubeDL(opts) as ydl:
            meta = ydl.extract_info(url, download=True)
            path = ydl.prepare_filename(meta)

        if fid.startswith("mp3"):
            path = os.path.splitext(path)[0] + ".mp3"
        if not os.path.exists(path):
            files = [os.path.join(tmp, f) for f in os.listdir(tmp)]
            if files:
                path = files[0]
        if not os.path.exists(path):
            return jsonify(error="Download failed on the server."), 500

        resp = send_file(path, as_attachment=True,
                         download_name=safe_name(os.path.basename(path)))
        resp.call_on_close(lambda: shutil.rmtree(tmp, ignore_errors=True))
        return resp
    except Exception as e:
        shutil.rmtree(tmp, ignore_errors=True)
        return jsonify(error="Download failed: %s" % e), 400


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
