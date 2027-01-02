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
    p.add_argument("--brand-size", type=int, default=120, help="Brand logo max height/width px (default: 120)")
    p.add_argument("--brand-wordmark", default="", help="Optional brand wordmark placed beside brand logo; use 'BOLD|LIGHT' to split heavy/thin weights matching tech-logo cap height")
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
    p.add_argument("--fade-out", type=float, default=0.45, help="Fade-out seconds for standalone MP4 (0 to hold steady to last frame)")
    p.add_argument("--overlay-video", default="", help="Optional background video MP4 to darken while staggering the 3 title rows in before pure black (holds full brightness to final frame)")
    p.add_argument("--darken-start", type=float, default=0.0, help="Seconds into --overlay-video when background begins darkening to black")
    p.add_argument("--darken-dur", type=float, default=2.6, help="Seconds for background video to fade smoothly to pure black")
    p.add_argument("--hold-black", type=float, default=3.14, help="Extra seconds of pure black holding all 3 rows steady after --overlay-video ends")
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

    def render_wordmark_rgba(spec: str, target_cap_h: int) -> Image.Image:
        """Render crisp geometric bold|light wordmark cropped to exact optical cap height."""
        parts = spec.split("|", 1)
        bold_txt = parts[0].strip()
        light_txt = parts[1].strip() if len(parts) > 1 else ""

        font_path = "/System/Library/Fonts/Avenir Next.ttc"
        if not Path(font_path).exists():
            font_path = "/System/Library/Fonts/HelveticaNeue.ttc"
            bold_idx, light_idx = 1, 5
        else:
            bold_idx, light_idx = 0, 10

        # Render oversized then scale to exact cap-height so optical alignment matches tech logo 1:1
        probe_sz = max(32, int(round(target_cap_h * 1.48)))
        f_b = ImageFont.truetype(font_path, probe_sz, index=bold_idx)
        f_l = ImageFont.truetype(font_path, probe_sz, index=light_idx)
        tr_b = max(2.0, probe_sz * 0.14)
        tr_l = max(2.0, probe_sz * 0.16)
        word_gap = probe_sz * 0.42

        tmp = Image.new("RGBA", (2400, probe_sz * 3), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        x = 20.0
        y0 = probe_sz // 2
        for ch in bold_txt:
            td.text((x, y0), ch, font=f_b, fill=(244, 244, 240, 255))
            bb = td.textbbox((0, 0), ch, font=f_b)
            x += (bb[2] - bb[0]) + tr_b
        if light_txt:
            x += word_gap
            for ch in light_txt:
                td.text((x, y0), ch, font=f_l, fill=(224, 226, 232, 255))
                bb = td.textbbox((0, 0), ch, font=f_l)
                x += (bb[2] - bb[0]) + tr_l

        bbox = tmp.getbbox()
        if not bbox:
            return tmp.crop((0, 0, 1, 1))
        cropped = tmp.crop(bbox)
        scale = target_cap_h / max(1, cropped.height)
        return cropped.resize((max(1, int(round(cropped.width * scale))), target_cap_h), Image.Resampling.LANCZOS)

    w_img = None
    if args.brand_wordmark:
        target_wm_h = max(16, int(round(args.tech_height * sy * 0.92)))
        w_img = render_wordmark_rgba(args.brand_wordmark, target_wm_h)

    # Build 3 separate RGBA layers so we can composite both static PNG AND staggered 3-row fade-in over darkening video!
    layer1 = Image.new("RGBA", (W, H), (0, 0, 0, 0))  # Row 1: main title
    layer2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))  # Row 2: subtitle + horizontal hairline
    layer3 = Image.new("RGBA", (W, H), (0, 0, 0, 0))  # Row 3: brand icon + wordmark | tech logo
    d1, d2, d3 = ImageDraw.Draw(layer1), ImageDraw.Draw(layer2), ImageDraw.Draw(layer3)

    if args.layout == "row":
        draw_tracked_centered(d1, W, args.title, int(round(270 * sy)), f_title, (244, 244, 240, 255), tracking=3.2)
        if args.subtitle:
            draw_tracked_centered(d2, W, args.subtitle, int(round(362 * sy)), f_sub, (168, 170, 176, 255), tracking=2.2)

        d2.line([(W // 2 - 280, int(round(448 * sy))), (W // 2 + 280, int(round(448 * sy)))], fill=(48, 50, 56, 255), width=1)

        row_cy = int(round(625 * sy))
        icon_wm_gap = int(round(30 * sy)) if (b_img and w_img) else 0
        left_w = (b_img.width if b_img else 0) + icon_wm_gap + (w_img.width if w_img else 0)
        right_w = t_img.width if t_img else 0
        gap = int(round(args.row_gap * sy)) if (left_w and right_w) else 0
        total_w = left_w + gap + right_w
        x = (W - total_w) // 2

        if b_img:
            layer3.alpha_composite(b_img, (x, row_cy - b_img.height // 2))
            x += b_img.width + icon_wm_gap
        if w_img:
            layer3.alpha_composite(w_img, (x, row_cy - w_img.height // 2))
            x += w_img.width

        if left_w and right_w:
            div_x = x + gap // 2
            div_h = int(round(34 * sy))
            d3.line([(div_x, row_cy - div_h), (div_x, row_cy + div_h)], fill=(60, 62, 68, 255), width=1)
            x += gap

        if t_img:
            layer3.alpha_composite(t_img, (x, row_cy - t_img.height // 2))
    else:
        draw_tracked_centered(d1, W, args.title, int(round(138 * sy)), f_title, (244, 244, 240, 255), tracking=3.0)
        if args.subtitle:
            draw_tracked_centered(d2, W, args.subtitle, int(round(224 * sy)), f_sub, (168, 170, 176, 255), tracking=2.2)

        d2.line([(W // 2 - 220, int(round(288 * sy))), (W // 2 + 220, int(round(288 * sy)))], fill=(48, 50, 56, 255), width=1)

        if b_img:
            by = int(round(346 * sy)) + max(0, (args.brand_size - b_img.height) // 2)
            layer3.alpha_composite(b_img, ((W - b_img.width) // 2, by))

        if t_img:
            d3.line([(W // 2 - 120, int(round(746 * sy))), (W // 2 + 120, int(round(746 * sy)))], fill=(44, 46, 52, 255), width=1)
            layer3.alpha_composite(t_img, ((W - t_img.width) // 2, int(round(808 * sy))))

    for lyr in (layer1, layer2, layer3):
        img.alpha_composite(lyr)

    out_png = Path(args.out_png).resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_png, quality=98)
    print(f"Saved end-slate PNG ({W}x{H}): {out_png}")

    if args.overlay_video and args.out_mp4:
        # Staggered 3-row reveal while background video darkens smoothly to black, then holds all 3 rows at 100% to final frame!
        ov_src = Path(args.overlay_video).resolve()
        out_mp4 = Path(args.out_mp4).resolve()
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        vid_dur = float(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(ov_src)],
                text=True,
            ).strip()
        )
        total_dur = vid_dur + max(0.0, args.hold_black)
        p_l1 = out_png.with_name(out_png.stem + "_layer1.png")
        p_l2 = out_png.with_name(out_png.stem + "_layer2.png")
        p_l3 = out_png.with_name(out_png.stem + "_layer3.png")
        layer1.save(p_l1)
        layer2.save(p_l2)
        layer3.save(p_l3)

        # Stagger Row 1 -> Row 2 -> Row 3 across the darken window so ALL 3 rows are 100% visible by the instant background hits pure black!
        d_st = args.darken_start
        d_dur = max(0.6, args.darken_dur)
        r1_st, r1_d = d_st + d_dur * 0.08, d_dur * 0.34
        r2_st, r2_d = d_st + d_dur * 0.36, d_dur * 0.34
        r3_st, r3_d = d_st + d_dur * 0.64, d_dur * 0.34

        fc = (
            f"[0:v]fps={args.fps},scale={W}:{H}:flags=lanczos,setsar=1,"
            f"tpad=stop_mode=add:stop_duration={max(0.0, args.hold_black):.3f}:color=black,"
            f"fade=t=out:st={d_st:.3f}:d={d_dur:.3f}:color=black[bg];"
            f"[1:v]format=rgba,fade=t=in:st={r1_st:.3f}:d={r1_d:.3f}:alpha=1[l1];"
            f"[2:v]format=rgba,fade=t=in:st={r2_st:.3f}:d={r2_d:.3f}:alpha=1[l2];"
            f"[3:v]format=rgba,fade=t=in:st={r3_st:.3f}:d={r3_d:.3f}:alpha=1[l3];"
            f"[bg][l1]overlay=0:0:shortest=1[v1];"
            f"[v1][l2]overlay=0:0:shortest=1[v2];"
            f"[v2][l3]overlay=0:0:shortest=1,format=yuv420p[vout]"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(ov_src),
                "-loop", "1", "-t", f"{total_dur:.3f}", "-i", str(p_l1),
                "-loop", "1", "-t", f"{total_dur:.3f}", "-i", str(p_l2),
                "-loop", "1", "-t", f"{total_dur:.3f}", "-i", str(p_l3),
                "-filter_complex", fc,
                "-map", "[vout]", "-t", f"{total_dur:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
                str(out_mp4),
            ],
            check=True,
        )
        print(f"Saved staggered overlay end-slate MP4 ({total_dur:.2f}s, holds 100% to final frame): {out_mp4}")
    elif args.out_mp4:
        out_mp4 = Path(args.out_mp4).resolve()
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        vf = f"fps={args.fps},format=yuv420p,fade=t=in:st=0:d={args.fade_in:.3f}"
        if args.fade_out > 0:
            fo_st = max(0.0, args.duration - args.fade_out)
            vf += f",fade=t=out:st={fo_st:.3f}:d={args.fade_out:.3f}"
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-loop", "1", "-i", str(out_png), "-t", f"{args.duration:.3f}",
                "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
                str(out_mp4),
            ],
            check=True,
        )
        print(f"Saved end-slate MP4 ({args.duration:.2f}s @ {args.fps}fps): {out_mp4}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
