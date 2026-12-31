#!/usr/bin/env python3
"""Catalog a folder of mixed photos/videos (JPG/PNG/HEIC/MOV/MP4) into JSON + numbered 5x5 contact sheets.

Solves context explosion when an agent needs to inspect 50-200+ local assets before storyboarding.
Stdlib-only Python + FFmpeg/ffprobe (uses macOS mdls/sips when available, gracefully falls back elsewhere).
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

IMG_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif"}
VID_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm"}


def read_macos_mdls(path: Path) -> dict:
    out: dict = {}
    if platform.system() != "Darwin" or not shutil.which("mdls"):
        return out
    proc = subprocess.run(
        [
            "mdls",
            "-name", "kMDItemContentCreationDate",
            "-name", "kMDItemLatitude",
            "-name", "kMDItemLongitude",
            "-name", "kMDItemPixelWidth",
            "-name", "kMDItemPixelHeight",
            "-name", "kMDItemDurationSeconds",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    for line in proc.stdout.splitlines():
        if "=" not in line:
            continue
        k, v = [x.strip() for x in line.split("=", 1)]
        if v == "(null)":
            continue
        if k == "kMDItemContentCreationDate":
            out["date"] = v.replace(" +0000", "").strip()
        elif k == "kMDItemLatitude":
            try:
                out["lat"] = round(float(v), 4)
            except ValueError:
                pass
        elif k == "kMDItemLongitude":
            try:
                out["lon"] = round(float(v), 4)
            except ValueError:
                pass
        elif k == "kMDItemPixelWidth":
            try:
                out["width"] = int(float(v))
            except ValueError:
                pass
        elif k == "kMDItemPixelHeight":
            try:
                out["height"] = int(float(v))
            except ValueError:
                pass
        elif k == "kMDItemDurationSeconds":
            try:
                out["duration_sec"] = round(float(v), 2)
            except ValueError:
                pass
    return out


def probe_fallback(path: Path, info: dict) -> None:
    if not shutil.which("ffprobe"):
        return
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return
    data = json.loads(proc.stdout)
    vs = next(
        (s for s in data.get("streams", []) if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")),
        None,
    )
    if vs:
        info["width"] = info.get("width") or vs.get("width")
        info["height"] = info.get("height") or vs.get("height")
    dur = data.get("format", {}).get("duration")
    if info["kind"] == "video" and dur and dur != "N/A" and info.get("duration_sec") is None:
        try:
            info["duration_sec"] = round(float(dur), 2)
        except ValueError:
            pass
    tags = data.get("format", {}).get("tags", {})
    ct = tags.get("creation_time")
    if ct and not info.get("date"):
        info["date"] = ct[:19].replace("T", " ")
    if info["kind"] == "video" and (
        str(tags.get("com.apple.quicktime.live-photo.auto", "")).strip() == "1"
        or "com.apple.quicktime.live-photo.vitality-score" in tags
    ):
        info["is_live_photo"] = True


def build_thumb(item: dict, dst: Path, tmp: Path) -> None:
    p = Path(item["abs_path"])
    date_short = (item.get("date") or "")[5:10]
    tag = f"V{item['duration_sec']}s" if item["kind"] == "video" else "IMG"
    label = f"#{item['id']} {date_short} {tag}".strip().replace(":", "\\:").replace("'", "")
    vf = (
        "scale=320:180:force_original_aspect_ratio=decrease,"
        "pad=320:180:(ow-iw)/2:(oh-ih)/2:color=#111111,"
        "drawbox=x=0:y=0:w=320:h=24:color=black@0.72:t=fill,"
        f"drawtext=text='{label}':x=6:y=5:fontsize=14:fontcolor=white"
    )
    src_in = p
    if item["kind"] == "image" and shutil.which("sips") and platform.system() == "Darwin":
        # macOS sips normalizes HEIC and EXIF-rotated JPEGs reliably before FFmpeg
        converted = tmp / f"norm_{item['id']}.jpg"
        r = subprocess.run(
            ["sips", "-s", "format", "jpeg", "-Z", "640", str(p), "--out", str(converted)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if r.returncode == 0 and converted.exists():
            src_in = converted

    if item["kind"] == "video":
        seek = min(1.0, (item.get("duration_sec") or 0) * 0.25)
        cmd = ["ffmpeg", "-y", "-ss", f"{seek:.2f}", "-i", str(src_in), "-vf", vf, "-frames:v", "1", "-q:v", "4", str(dst), "-loglevel", "error"]
    else:
        cmd = ["ffmpeg", "-y", "-i", str(src_in), "-vf", vf, "-frames:v", "1", "-q:v", "4", str(dst), "-loglevel", "error"]

    res = subprocess.run(cmd)
    if res.returncode != 0 or not dst.exists():
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#222222:s=320x180",
                "-vf", f"drawtext=text='ERR {label}':x=6:y=80:fontsize=14:fontcolor=red",
                "-frames:v", "1", str(dst), "-loglevel", "error",
            ],
            check=False,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Catalog mixed media assets and build numbered contact sheets.")
    parser.add_argument("source_dir", help="Directory containing photos/videos")
    parser.add_argument("--catalog-out", required=True, help="Output JSON catalog path")
    parser.add_argument("--sheets-dir", required=True, help="Output directory for 5x5 contact-sheet JPEGs")
    parser.add_argument("--per-sheet", type=int, default=25, help="Thumbnails per sheet (default: 25 = 5x5)")
    args = parser.parse_args()

    if not shutil.which("ffmpeg"):
        print("Error: ffmpeg not found in PATH.", file=sys.stderr)
        return 1

    src_dir = Path(args.source_dir).resolve()
    files = sorted(
        p for p in src_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in (IMG_EXTS | VID_EXTS) and not p.name.startswith(".")
    )

    items = []
    for p in files:
        ext = p.suffix.lower()
        kind = "image" if ext in IMG_EXTS else "video"
        info = {
            "rel_path": str(p.relative_to(src_dir)),
            "abs_path": str(p),
            "name": p.name,
            "ext": ext,
            "kind": kind,
            "size_bytes": p.stat().st_size,
            "date": None,
            "lat": None,
            "lon": None,
            "width": None,
            "height": None,
            "duration_sec": None,
            "is_live_photo": False,
        }
        info.update(read_macos_mdls(p))
        if info["width"] is None or kind == "video" or not info["date"]:
            probe_fallback(p, info)
        if not info["date"]:
            info["date"] = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        items.append(info)

    items.sort(key=lambda x: (x["date"] or "9999", x["name"]))
    for idx, it in enumerate(items, 1):
        it["id"] = f"{idx:03d}"

    catalog_path = Path(args.catalog_out).resolve()
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    catalog_path.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    sheets_dir = Path(args.sheets_dir).resolve()
    sheets_dir.mkdir(parents=True, exist_ok=True)

    cols = int(math.isqrt(args.per_sheet))
    rows = math.ceil(args.per_sheet / cols)

    tmp = Path(tempfile.mkdtemp(prefix="rosie-catalog-"))
    sheet_paths = []
    try:
        thumbs = []
        for it in items:
            tb = tmp / f"{it['id']}.jpg"
            build_thumb(it, tb, tmp)
            thumbs.append(tb)

        for s in range(math.ceil(len(thumbs) / args.per_sheet)):
            batch = thumbs[s * args.per_sheet : (s + 1) * args.per_sheet]
            sdir = tmp / f"s{s}"
            sdir.mkdir()
            for k, tb in enumerate(batch):
                shutil.copy2(tb, sdir / f"img_{k:03d}.jpg")
            for k in range(len(batch), cols * rows):
                subprocess.run(
                    ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#0a0a0a:s=320x180", "-frames:v", "1", str(sdir / f"img_{k:03d}.jpg"), "-loglevel", "error"],
                    check=True,
                )
            out_sheet = sheets_dir / f"sheet-{s + 1:02d}.jpg"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(sdir / "img_%03d.jpg"),
                    "-vf", f"tile={cols}x{rows}:padding=4:color=#050505",
                    "-frames:v", "1", "-q:v", "3", str(out_sheet), "-loglevel", "error",
                ],
                check=True,
            )
            sheet_paths.append(str(out_sheet))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    live_count = sum(1 for x in items if x.get("is_live_photo"))
    img_count = sum(1 for x in items if x["kind"] == "image")
    vid_count = sum(1 for x in items if x["kind"] == "video")
    print(
        json.dumps(
            {
                "total": len(items),
                "images": img_count,
                "live_photos": live_count,
                "photos_including_live": img_count + live_count,
                "pure_videos": vid_count - live_count,
                "videos_total_mov_mp4": vid_count,
                "catalog": str(catalog_path),
                "sheets": sheet_paths,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
