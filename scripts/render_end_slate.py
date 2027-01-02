#!/usr/bin/env python3
"""Deterministic Cinema End-Slate & Title Card Renderer for Rosie.

Renders clean, editorial cinema end-slates (PNG + optional fade-in/out MP4) with:
  - Real FreeType font verification (NEVER silently falls back to Pillow's 10px bitmap default)
  - Editorial CJK Serif (Songti SC Bold) + High-Contrast Smallcaps Serif (Bodoni 72 Smallcaps) pairing
  - Automatic row-density alpha-artifact trimming for transparent PNG logos (removes stray top/bottom specks)
  - Balanced hierarchy: prominent track/work title, subtle credit line, centered studio emblem,
    and clean standalone partner/model logo.

Requires Python 3.10+, Pillow, NumPy (`uv run --with numpy --with pillow python3 scripts/render_end_slate.py ...`),
and FFmpeg if `--out-mp4` is requested.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def require_deps():
    try:
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont
        return np, Image, ImageDraw, ImageFont
    except ImportError:
        sys.exit(
            "NumPy and Pillow are required. Run via: "
            "uv run --with numpy --with pillow python3 scripts/render_end_slate.py ..."
        )


DEFAULT_TITLE_FONTS = [
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 1),   # Songti SC Bold
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 0),
]

DEFAULT_SUB_FONTS = [
    ("/System/Library/Fonts/Supplemental/Bodoni 72 Smallcaps Book.ttf", 0),
    ("/System/Library/Fonts/Supplemental/Didot.ttc", 0),
    ("/System/Library/Fonts/Supplemental/Baskerville.ttc", 0),
    ("/System/Library/Fonts/Supplemental/Georgia.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", 0),
]


def load_verified_font(ImageFont, explicit_path: str | None, explicit_index: int, fallbacks: list[tuple[str, int]], size: int):
    if explicit_path:
        p = Path(explicit_path)
        if not p.exists():
            sys.exit(f"Requested font not found: {p}")
        return ImageFont.truetype(str(p), size, index=explicit_index)
    for path_str, idx in fallbacks:
        if Path(path_str).exists():
            try:
                return ImageFont.truetype(path_str, size, index=idx)
            except OSError:
                continue
    sys.exit(
        f"No real FreeType font found among candidates: {[p for p, _ in fallbacks]}. "
        "Pass --title-font / --subtitle-font explicitly (silent bitmap fallback is forbidden)."
    )


def trim_logo_artifacts(img_rgba, np, row_coverage_threshold: float = 0.05):
    """Trim stray isolated pixels above/below a transparent PNG logo via row alpha density."""
    arr = np.array(img_rgba)
    alpha = arr[:, :, 3]
    row_cov = (alpha > 30).mean(axis=1)
    main_rows = np.where(row_cov >= row_coverage_threshold)[0]
    if len(main_rows) == 0:
        bbox = img_rgba.getbbox()
        return img_rgba.crop(bbox) if bbox else img_rgba
    y0, y1 = int(main_rows[0]), int(main_rows[-1]) + 1
    col_mask = (alpha[y0:y1, :] > 30).any(axis=0)
    main_cols = np.where(col_mask)[0]
    if len(main_cols) == 0:
        return img_rgba.crop((0, y0, img_rgba.width, y1))
    x0, x1 = int(main_cols[0]), int(main_cols[-1]) + 1
    return img_rgba.crop((x0, y0, x1, y1))


def draw_tracked_centered(draw, width: int, text: str, y: int, font, fill, tracking: float = 0.0):
    widths = [draw.textbbox((0, 0), ch, font=font)[2] - draw.textbbox((0, 0), ch, font=font)[0] for ch in text]
    total_w = sum(widths) + tracking * max(0, len(text) - 1)
    x = (width - total_w) / 2.0
    for ch, cw in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=fill)
        x += cw + tracking


def main() -> int:
    np, Image, ImageDraw, ImageFont = require_deps()

    p = argparse.ArgumentParser(description="Render a cinema-grade editorial end-slate PNG (+ optional fade MP4).")
    p.add_argument("--title", required=True, help="Main title line (e.g. 'Artist — Track Title')")
    p.add_argument("--subtitle", default="", help="Secondary credit line (smallcaps serif)")
    p.add_argument("--brand-logo", default="", help="Optional studio/brand logo PNG")
    p.add_argument("--brand-size", type=int, default=180, help="Brand logo max height/width px (default: 180)")
    p.add_argument("--tech-logo", default="", help="Optional standalone partner/model transparent PNG logo")
    p.add_argument("--tech-height", type=int, default=44, help="Partner/model logo height px (default: 44)")
    p.add_argument("--tech-opacity", type=float, default=0.90, help="Partner/model logo opacity 0..1 (default: 0.90)")
    p.add_argument("--layout", choices=["row", "stacked"], default="row", help="Logo lockup layout: side-by-side row (default) or vertical stacked")
    p.add_argument("--row-gap", type=int, default=96, help="Horizontal gap between brand and tech logos in row layout (default: 96)")
    p.add_argument("--title-size", type=int, default=58, help="Main title font size px (default: 58)")
    p.add_argument("--subtitle-size", type=int, default=25, help="Subtitle font size px (default: 25)")
    p.add_argument("--title-font", default=None, help="Explicit TrueType/OpenType font path for title")
    p.add_argument("--title-font-index", type=int, default=0)
    p.add_argument("--subtitle-font", default=None, help="Explicit TrueType/OpenType font path for subtitle")
    p.add_argument("--subtitle-font-index", type=int, default=0)
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--out-png", required=True, help="Output still PNG path")
    p.add_argument("--out-mp4", default="", help="Optional fade-in/out video MP4 path")
    p.add_argument("--duration", type=float, default=3.14, help="MP4 duration in seconds (default: 3.14)")
    p.add_argument("--fps", type=int, default=25)
    p.add_argument("--fade-in", type=float, default=0.85)
    p.add_argument("--fade-out", type=float, default=0.45)
    args = p.parse_args()

    W, H = args.width, args.height
    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    draw = ImageDraw.Draw(img)

    f_title = load_verified_font(ImageFont, args.title_font, args.title_font_index, DEFAULT_TITLE_FONTS, args.title_size)
    f_sub = load_verified_font(ImageFont, args.subtitle_font, args.subtitle_font_index, DEFAULT_SUB_FONTS, args.subtitle_size)

    # Vertical layout calibrated for 1920x1080 (scales proportionally for other heights)
    sy = H / 1080.0

    b_img = None
    if args.brand_logo:
        bp = Path(args.brand_logo)
        if not bp.exists():
            sys.exit(f"Brand logo not found: {bp}")
        raw_b = Image.open(bp).convert("RGBA")
        scale = min(args.brand_size / raw_b.width, args.brand_size / raw_b.height)
        bw, bh = max(1, int(round(raw_b.width * scale))), max(1, int(round(raw_b.height * scale)))
        b_img = raw_b.resize((bw, bh), Image.Resampling.LANCZOS)

    t_img = None
    if args.tech_logo:
        tp = Path(args.tech_logo)
        if not tp.exists():
            sys.exit(f"Tech logo not found: {tp}")
        raw_t = trim_logo_artifacts(Image.open(tp).convert("RGBA"), np)
        th = max(1, int(round(args.tech_height * sy)))
        tw = max(1, int(round(raw_t.width * (th / raw_t.height))))
        raw_t = raw_t.resize((tw, th), Image.Resampling.LANCZOS)
        r, g, b, a = raw_t.split()
        t_img = Image.merge("RGBA", (r, g, b, a.point(lambda v: int(v * args.tech_opacity))))

    if args.layout == "row":
        # Balanced cinema title + single-row side-by-side logo lockup (brand left | vertical tick | tech right)
        draw_tracked_centered(draw, W, args.title, int(round(270 * sy)), f_title, (244, 244, 240, 255), tracking=3.2)
        if args.subtitle:
            draw_tracked_centered(draw, W, args.subtitle, int(round(362 * sy)), f_sub, (168, 170, 176, 255), tracking=2.2)

        draw.line([(W // 2 - 260, int(round(446 * sy))), (W // 2 + 260, int(round(446 * sy)))], fill=(48, 50, 56, 255), width=1)

        row_cy = int(round(635 * sy))
        if b_img and t_img:
            gap = int(round(args.row_gap * sy))
            total_w = b_img.width + gap + t_img.width
            left_x = (W - total_w) // 2
            img.alpha_composite(b_img, (left_x, row_cy - b_img.height // 2))
            # Subtle vertical hairline centered between brand emblem and tech logo
            div_x = left_x + b_img.width + gap // 2
            div_h = int(round(42 * sy))
            draw.line([(div_x, row_cy - div_h), (div_x, row_cy + div_h)], fill=(54, 56, 62, 255), width=1)
            img.alpha_composite(t_img, (left_x + b_img.width + gap, row_cy - t_img.height // 2))
        elif b_img:
            img.alpha_composite(b_img, ((W - b_img.width) // 2, row_cy - b_img.height // 2))
        elif t_img:
            img.alpha_composite(t_img, ((W - t_img.width) // 2, row_cy - t_img.height // 2))
    else:
        draw_tracked_centered(draw, W, args.title, int(round(138 * sy)), f_title, (244, 244, 240, 255), tracking=3.0)
        if args.subtitle:
            draw_tracked_centered(draw, W, args.subtitle, int(round(224 * sy)), f_sub, (168, 170, 176, 255), tracking=2.2)

        draw.line([(W // 2 - 220, int(round(288 * sy))), (W // 2 + 220, int(round(288 * sy)))], fill=(48, 50, 56, 255), width=1)

        if b_img:
            by = int(round(346 * sy)) + max(0, (args.brand_size - b_img.height) // 2)
            img.alpha_composite(b_img, ((W - b_img.width) // 2, by))

        if t_img:
            draw.line([(W // 2 - 120, int(round(746 * sy))), (W // 2 + 120, int(round(746 * sy)))], fill=(44, 46, 52, 255), width=1)
            img.alpha_composite(t_img, ((W - t_img.width) // 2, int(round(808 * sy))))

    out_png = Path(args.out_png).resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_png, quality=98)
    print(f"Saved end-slate PNG ({W}x{H}): {out_png}")

    if args.out_mp4:
        out_mp4 = Path(args.out_mp4).resolve()
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        fo_st = max(0.0, args.duration - args.fade_out)
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-loop", "1", "-i", str(out_png), "-t", f"{args.duration:.3f}",
                "-vf", f"fps={args.fps},format=yuv420p,fade=t=in:st=0:d={args.fade_in:.3f},fade=t=out:st={fo_st:.3f}:d={args.fade_out:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
                str(out_mp4),
            ],
            check=True,
        )
        print(f"Saved end-slate MP4 ({args.duration:.2f}s @ {args.fps}fps): {out_mp4}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
