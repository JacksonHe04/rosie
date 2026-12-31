#!/usr/bin/env python3
"""Kinetic Noir Archive — Editorial Opening Cover & Top-Left Chapter Stamp Compositor.

Renders:
1. Frame-0 Opening Screen = Cover (solid 0:00 -> hold_sec, then smooth alpha fade-out):
   - Large serif year + smaller ALL-CAPS wide-tracked title at bottom-left
   - Optional transparent-background brand/model logo at bottom-right
   - Subtle dark bottom-third legibility gradient
2. Optional top-left serif chapter location/date stamps (0.25s fade-in, 2.0s hold, 0.40s fade-out).

Usage:
  uv run --with numpy --with pillow python3 styles/kinetic-noir-archive/scripts/render_editorial_titles.py \
    --video output/cut-clean.mp4 --out output/cut-titled.mp4 \
    --year "2026" --title "ESCAPE PLAN" --logo assets/logo-transparent.png \
    --stamp "8.8:2026.01   CITY A" --stamp "35.0:2026.06   CITY B"
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def _require_imaging():
    try:
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont, ImageFilter
        return np, Image, ImageDraw, ImageFont, ImageFilter
    except ImportError:
        print(
            "Error: numpy and pillow are required. Run via:\n"
            "  uv run --with numpy --with pillow python3 styles/kinetic-noir-archive/scripts/render_editorial_titles.py ...",
            file=sys.stderr,
        )
        raise SystemExit(1)


def _probe_wh(video: Path) -> tuple[int, int]:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video)],
        text=True,
    ).strip()
    w, h = out.split(",")
    return int(w), int(h)


def draw_spaced_text(draw, xy, text: str, font, fill, tracking: int = 8):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textbbox((0, 0), ch, font=font)[2] + tracking


def main() -> int:
    parser = argparse.ArgumentParser(description="Composite Kinetic Noir editorial opening cover and chapter stamps.")
    parser.add_argument("--video", required=True, help="Input picture-locked video")
    parser.add_argument("--out", required=True, help="Output titled video")
    parser.add_argument("--year", default="", help="Large serif hero line (e.g. '2026')")
    parser.add_argument("--title", default="", help="Smaller ALL-CAPS title underneath (e.g. 'ESCAPE PLAN')")
    parser.add_argument("--logo", default=None, help="Optional transparent PNG logo placed bottom-right")
    parser.add_argument("--logo-width", type=int, default=330, help="Target logo width in px (default: 330)")
    parser.add_argument("--font", default="/System/Library/Fonts/Palatino.ttc", help="Serif font path")
    parser.add_argument("--cover-hold", type=float, default=3.60, help="Solid hold seconds for opening cover (default: 3.60)")
    parser.add_argument("--cover-fade", type=float, default=0.75, help="Fade-out seconds for opening cover (default: 0.75)")
    parser.add_argument("--stamp", action="append", default=[], help="Chapter stamp as 'START_SEC:TEXT' (repeatable)")
    parser.add_argument("--stamp-dur", type=float, default=2.70, help="Total duration per chapter stamp (default: 2.70)")
    parser.add_argument("--cover-preview", default=None, help="Optional PNG path to save Frame-0 cover preview")
    parser.add_argument("--crf", type=int, default=17)
    args = parser.parse_args()

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("Error: ffmpeg and ffprobe must be in PATH.", file=sys.stderr)
        return 1

    np, Image, ImageDraw, ImageFont, ImageFilter = _require_imaging()
    video_in = Path(args.video).resolve()
    video_out = Path(args.out).resolve()
    video_out.parent.mkdir(parents=True, exist_ok=True)
    w, h = _probe_wh(video_in)
    scale = h / 1248.0

    tmp = Path(tempfile.mkdtemp(prefix="rosie-titles-"))
    try:
        # 1. Opening-screen / cover transparent overlay
        ov_arr = np.zeros((h, w, 4), dtype=np.uint8)
        yy = np.linspace(0, 1, h)[:, None]
        ov_arr[:, :, 3] = np.clip(np.maximum(0, (yy - 0.60) / 0.40) * 185, 0, 185).astype(np.uint8)
        cover_ov = Image.fromarray(ov_arr, "RGBA")
        d = ImageDraw.Draw(cover_ov)

        if args.year:
            fy = ImageFont.truetype(args.font, max(20, int(round(140 * scale))))
            x0, y0 = int(round(88 * scale)), int(h * 0.722)
            draw_spaced_text(d, (x0, y0 + 5), args.year, fy, (0, 0, 0, 180), tracking=max(2, int(round(8 * scale))))
            draw_spaced_text(d, (x0, y0), args.year, fy, (250, 250, 246, 252), tracking=max(2, int(round(8 * scale))))

        if args.title:
            fs = ImageFont.truetype(args.font, max(16, int(round(56 * scale))))
            x1, y1 = int(round(92 * scale)), int(h * 0.850)
            draw_spaced_text(d, (x1, y1 + 4), args.title, fs, (0, 0, 0, 170), tracking=max(2, int(round(11 * scale))))
            draw_spaced_text(d, (x1, y1), args.title, fs, (240, 240, 234, 238), tracking=max(2, int(round(11 * scale))))

        if args.logo:
            lg_src = Image.open(args.logo).convert("RGBA")
            lw = max(40, int(round(args.logo_width * scale)))
            lh = int(round(lg_src.height * (lw / lg_src.width)))
            lg = lg_src.resize((lw, lh), Image.Resampling.LANCZOS)
            px = w - int(round(88 * scale)) - lw
            py = int(h * 0.835)
            shadow = Image.new("RGBA", lg.size, (0, 0, 0, 0))
            shadow.putalpha(lg.split()[3].point(lambda p: int(p * 0.58)))
            shadow = shadow.filter(ImageFilter.GaussianBlur(radius=7))
            cover_ov.alpha_composite(shadow, (px, py + 4))
            cover_ov.alpha_composite(lg, (px, py))

        cover_png = tmp / "cover.png"
        cover_ov.save(cover_png)

        if args.cover_preview:
            f0 = tmp / "f0.png"
            subprocess.run(["ffmpeg", "-y", "-i", str(video_in), "-vf", "select=eq(n\\,0)", "-vframes", "1", str(f0), "-loglevel", "error"], check=True)
            base_im = Image.open(f0).convert("RGBA")
            Image.alpha_composite(base_im, cover_ov).convert("RGB").save(args.cover_preview)

        # 2. Chapter stamps
        stamp_specs = []
        f_st = ImageFont.truetype(args.font, max(14, int(round(34 * scale))))
        for idx, raw_s in enumerate(args.stamp):
            t_str, txt = raw_s.split(":", 1)
            t0 = float(t_str.strip())
            st_im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            ds = ImageDraw.Draw(st_im)
            sx, sy = int(round(82 * scale)), int(round(66 * scale))
            draw_spaced_text(ds, (sx, sy + 2), txt.strip(), f_st, (0, 0, 0, 175), tracking=max(2, int(round(6 * scale))))
            draw_spaced_text(ds, (sx, sy), txt.strip(), f_st, (244, 244, 238, 228), tracking=max(2, int(round(6 * scale))))
            sp = tmp / f"stamp_{idx}.png"
            st_im.save(sp)
            stamp_specs.append((t0, sp))

        # 3. Single-pass FFmpeg overlay filtergraph
        cover_total = args.cover_hold + args.cover_fade + 0.05
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_in)]
        cmd += ["-loop", "1", "-t", f"{cover_total:.2f}", "-i", str(cover_png)]
        for _, sp in stamp_specs:
            cmd += ["-loop", "1", "-t", f"{args.stamp_dur:.2f}", "-i", str(sp)]

        filters = [f"[1:v]format=rgba,fade=t=out:st={args.cover_hold:.2f}:d={args.cover_fade:.2f}:alpha=1[ov0]"]
        for i, (t0, _) in enumerate(stamp_specs, start=1):
            fade_out_st = max(0.30, args.stamp_dur - 0.45)
            filters.append(
                f"[{i + 1}:v]format=rgba,fade=t=in:st=0:d=0.25:alpha=1,"
                f"fade=t=out:st={fade_out_st:.2f}:d=0.40:alpha=1,setpts=PTS+{t0:.2f}/TB[ov{i}]"
            )

        prev_label = "0:v"
        filters.append(f"[{prev_label}][ov0]overlay=0:0:eof_action=pass[m0]")
        prev_label = "m0"
        for i, (t0, _) in enumerate(stamp_specs, start=1):
            nxt = f"m{i}"
            filters.append(f"[{prev_label}][ov{i}]overlay=0:0:enable='between(t,{t0:.2f},{t0 + args.stamp_dur:.2f})':eof_action=pass[{nxt}]")
            prev_label = nxt

        cmd += [
            "-filter_complex", ";".join(filters),
            "-map", f"[{prev_label}]", "-map", "0:a:0?",
            "-c:v", "libx264", "-preset", "fast", "-crf", str(args.crf), "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-movflags", "+faststart",
            str(video_out),
        ]
        subprocess.run(cmd, check=True)
        print(f"DONE -> {video_out}")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
