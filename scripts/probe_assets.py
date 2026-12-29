#!/usr/bin/env python3
"""Probe media files (video, audio, image) with ffprobe and emit structured JSON."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".opus"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tiff", ".tif", ".avif"}
MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS | IMAGE_EXTS


def parse_fps(raw: str | None) -> float | None:
    if not raw or raw in ("0/0", "N/A"):
        return None
    if "/" in raw:
        num_s, den_s = raw.split("/", 1)
        try:
            num, den = float(num_s), float(den_s)
            return round(num / den, 3) if den else None
        except ValueError:
            return None
    try:
        return round(float(raw), 3)
    except ValueError:
        return None


def probe_file(path: Path) -> dict:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return {"path": str(path), "error": proc.stderr.strip() or f"ffprobe exit {proc.returncode}"}

    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    fmt = data.get("format", {})
    v_stream = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    ext = path.suffix.lower()
    if ext in IMAGE_EXTS:
        kind = "image"
    elif ext in AUDIO_EXTS and not v_stream:
        kind = "audio"
    elif v_stream:
        kind = "video"
    elif a_stream:
        kind = "audio"
    else:
        kind = "unknown"

    dur_raw = fmt.get("duration") or (v_stream or {}).get("duration") or (a_stream or {}).get("duration")
    try:
        duration = round(float(dur_raw), 3) if dur_raw not in (None, "N/A") and kind != "image" else None
    except ValueError:
        duration = None

    return {
        "path": str(path),
        "kind": kind,
        "size_bytes": path.stat().st_size,
        "duration_sec": duration,
        "width": v_stream.get("width") if v_stream else None,
        "height": v_stream.get("height") if v_stream else None,
        "fps": parse_fps(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate")) if v_stream and kind == "video" else None,
        "video_codec": v_stream.get("codec_name") if v_stream else None,
        "audio_codec": a_stream.get("codec_name") if a_stream else None,
        "sample_rate": int(a_stream["sample_rate"]) if a_stream and str(a_stream.get("sample_rate", "")).isdigit() else None,
        "channels": a_stream.get("channels") if a_stream else None,
    }


def collect_targets(paths: list[str]) -> list[Path]:
    found: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            found.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and child.suffix.lower() in MEDIA_EXTS:
                    found.append(child)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect local media assets via ffprobe.")
    parser.add_argument("paths", nargs="+", help="Files or directories to probe")
    args = parser.parse_args()

    if not shutil.which("ffprobe"):
        print("Error: ffprobe not found in PATH. Install FFmpeg first.", file=sys.stderr)
        return 1

    targets = collect_targets(args.paths)
    results = [probe_file(p) for p in targets]
    summary = {
        "count": len(results),
        "video_count": sum(1 for r in results if r.get("kind") == "video"),
        "audio_count": sum(1 for r in results if r.get("kind") == "audio"),
        "image_count": sum(1 for r in results if r.get("kind") == "image"),
        "files": results,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
