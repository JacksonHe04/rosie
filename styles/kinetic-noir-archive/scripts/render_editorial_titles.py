#!/usr/bin/env python3
"""Kinetic Noir Archive — Editorial Opening Cover, Chapter Stamps & A24 3:4 Vertical Poster Generator.

Renders:
1. Frame-0 Opening Screen = Cover (solid 0:00 -> hold_sec, then smooth alpha fade-out):
   - Large serif year + smaller ALL-CAPS wide-tracked title at bottom-left
   - Optional transparent-background brand/model logo at bottom-right
   - Subtle dark bottom-third legibility gradient
2. Optional top-left serif chapter location/date stamps (0.25s fade-in, 2.0s hold, 0.40s fade-out).
3. Optional 3:4 A24-style vertical film-poster cover (1200x1600, matte charcoal canvas with subtle
   film grain, uncut 4:3 cinema still + 1px hairline border, wide-tracked header, bottom-left serif
   year/title, bottom-right transparent logo, and hairline footer with runtime) — works alongside
   video compositing OR standalone via --poster-only.

Examples:
  # Full video titles + 3:4 vertical poster in one pass
  uv run --with numpy --with pillow python3 styles/kinetic-noir-archive/scripts/render_editorial_titles.py \
    --video output/cut-clean.mp4 --out output/cut-titled.mp4 \
    --year "2026" --title "ESCAPE PLAN" --logo assets/logo-transparent.png \
    --stamp "8.8:2026.01   CITY A" --stamp "35.0:2026.06   CITY B" \
    --poster-3x4 output/cover-3x4-poster.png --poster-header "CITY A   CITY B   CITY C" \
    --poster-footer "A 2026 ARCHIVE FILM" --poster-duration "02 : 18"

  # Standalone 3:4 vertical poster only (from an image or Frame 0 of a video)
  uv run --with numpy --with pillow python3 styles/kinetic-noir-archive/scripts/render_editorial_titles.py \
    --poster-only --frame-image output/frame0-raw.png --poster-3x4 output/cover-3x4-poster.png \
    --year "2026" --title "ESCAPE PLAN" --logo assets/logo-transparent.png \
    --poster-header "CITY A   CITY B   CITY C" --poster-duration "02 : 18"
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


def _probe_video_info(video: Path) -> tuple[int, int, float]:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height:format=duration",
            "-of", "default=noprint_wrappers=1", str(video),
        ],
        text=True,
    )
    kv = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    return int(kv["width"]), int(kv["height"]), float(kv.get("duration", 0.0))


def _fmt_mm_ss(sec: float) -> str:
    m = int(sec // 60)
    s = int(round(sec % 60))
    return f"{m:02d} : {s:02d}"


def draw_spaced_text(draw, xy, text: str, font, fill, tracking: int = 8, anchor: str = "la"):
    widths = [draw.textbbox((0, 0), ch, font=font)[2] for ch in text]
    total_w = sum(widths) + tracking * max(0, len(text) - 1)
    x, y = xy
    if anchor.startswith("m"):
        x -= total_w / 2
    elif anchor.startswith("r"):
        x -= total_w
    for i, ch in enumerate(text):
        draw.text((x, y), ch, font=font, fill=fill)
        x += widths[i] + tracking
    return total_w


def paste_logo(canvas, Image, ImageFilter, logo_path: str, target_w: int, x: int, y: int, anchor: str = "ra", opacity: float = 0.96, with_shadow: bool = True):
    lg_src = Image.open(logo_path).convert("RGBA")
    lw = max(40, int(target_w))
    lh = int(round(lg_src.height * (lw / lg_src.width)))
    lg = lg_src.resize((lw, lh), Image.Resampling.LANCZOS)
    if opacity < 1.0:
        lg.putalpha(lg.split()[3].point(lambda p: int(p * opacity)))
    px = int(x - lw / 2) if anchor.startswith("m") else (int(x - lw) if anchor.startswith("r") else int(x))
    py = int(y)
    if with_shadow:
        shadow = Image.new("RGBA", lg.size, (0, 0, 0, 0))
        shadow.putalpha(lg.split()[3].point(lambda p: int(p * 0.58)))
        shadow = shadow.filter(ImageFilter.GaussianBlur(radius=7))
        canvas.alpha_composite(shadow, (px, py + 4))
    canvas.alpha_composite(lg, (px, py))


def render_a24_poster_3x4(
    np, Image, ImageDraw, ImageFont, ImageFilter,
    base_im, out_path: Path, font_path: str,
    year: str, title: str, logo: str | None,
    header: str, footer_left: str, duration_label: str,
) -> None:
    """Render an A24/Criterion-style 1200x1600 (3:4) matte dark gallery film poster."""
    pw, ph = 1200, 1600
    poster = Image.new("RGBA", (pw, ph), (11, 11, 13, 255))
    rng = np.random.default_rng(2027)
    bg_arr = np.asarray(poster, dtype=np.float32)
    bg_arr[:, :, :3] += rng.normal(0.0, 2.2, (ph, pw, 1))
    poster = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), "RGBA")

    # Frame uncut 4:3 still (1080x810) with gallery margins
    img_w, img_h = 1080, 810
    still_ratio = img_w / img_h
    src_ratio = base_im.width / base_im.height
    if abs(src_ratio - still_ratio) > 0.02:
        sc = max(img_w / base_im.width, img_h / base_im.height)
        rw, rh = int(round(base_im.width * sc)), int(round(base_im.height * sc))
        tmp_im = base_im.resize((rw, rh), Image.Resampling.LANCZOS)
        still = tmp_im.crop(((rw - img_w) // 2, (rh - img_h) // 2, (rw + img_w) // 2, (rh + img_h) // 2))
    else:
        still = base_im.resize((img_w, img_h), Image.Resampling.LANCZOS)

    ix, iy = (pw - img_w) // 2, 230
    poster.alpha_composite(still, (ix, iy))

    dp = ImageDraw.Draw(poster)
    dp.rectangle([ix - 1, iy - 1, ix + img_w, iy + img_h], outline=(255, 255, 255, 28), width=1)

    if header:
        f_top = ImageFont.truetype(font_path, 28)
        draw_spaced_text(dp, (pw // 2, 118), header, f_top, (220, 220, 214, 155), tracking=8, anchor="ma")

    if year:
        fy = ImageFont.truetype(font_path, 148)
        draw_spaced_text(dp, (ix, 1110), year, fy, (250, 250, 246, 250), tracking=8)

    if title:
        fs = ImageFont.truetype(font_path, 52)
        draw_spaced_text(dp, (ix + 4, 1280), title, fs, (230, 230, 224, 225), tracking=11)

    if logo:
        paste_logo(poster, Image, ImageFilter, logo, target_w=300, x=ix + img_w, y=1280, anchor="ra", opacity=0.95, with_shadow=False)

    dp.line([(ix, 1435), (ix + img_w, 1435)], fill=(255, 255, 255, 36), width=1)
    f_foot = ImageFont.truetype(font_path, 24)
    if footer_left:
        draw_spaced_text(dp, (ix, 1468), footer_left, f_foot, (205, 205, 198, 130), tracking=6)
    if duration_label:
        draw_spaced_text(dp, (ix + img_w, 1468), duration_label, f_foot, (205, 205, 198, 130), tracking=5, anchor="ra")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    poster.convert("RGB").save(out_path)
    print(f"SAVED 3:4 POSTER -> {out_path} ({pw}x{ph})")


def main() -> int:
    parser = argparse.ArgumentParser(description="Composite Kinetic Noir editorial opening cover, chapter stamps, and 3:4 vertical poster.")
    parser.add_argument("--video", default=None, help="Input picture-locked video")
    parser.add_argument("--out", default=None, help="Output titled video (required unless --poster-only)")
    parser.add_argument("--poster-only", action="store_true", help="Only render the 3:4 vertical poster without re-encoding video")
    parser.add_argument("--frame-image", default=None, help="Optional still image for --poster-only (defaults to Frame 0 of --video)")
    parser.add_argument("--poster-3x4", default=None, help="Optional output PNG path for 1200x1600 A24 3:4 vertical poster")
    parser.add_argument("--poster-header", default="", help="Optional top wide-tracked header on 3:4 poster (e.g. 'CITY A   CITY B   CITY C')")
    parser.add_argument("--poster-footer", default="ARCHIVE FILM", help="Bottom-left footer text on 3:4 poster")
    parser.add_argument("--poster-duration", default="", help="Bottom-right runtime label on 3:4 poster (auto-detected from --video if omitted)")
    parser.add_argument("--year", default="", help="Large serif hero line (e.g. '2026')")
    parser.add_argument("--title", default="", help="Smaller ALL-CAPS title underneath (e.g. 'ESCAPE PLAN')")
    parser.add_argument("--logo", default=None, help="Optional transparent PNG logo placed bottom-right")
    parser.add_argument("--logo-width", type=int, default=330, help="Target logo width in px for video cover (default: 330)")
    parser.add_argument("--font", default="/System/Library/Fonts/Palatino.ttc", help="Serif font path")
    parser.add_argument("--cover-hold", type=float, default=3.60, help="Solid hold seconds for opening cover (default: 3.60)")
    parser.add_argument("--cover-fade", type=float, default=0.75, help="Fade-out seconds for opening cover (default: 0.75)")
    parser.add_argument("--stamp", action="append", default=[], help="Chapter stamp as 'START_SEC:TEXT' (repeatable)")
    parser.add_argument("--stamp-dur", type=float, default=2.70, help="Total duration per chapter stamp (default: 2.70)")
    parser.add_argument("--cover-preview", default=None, help="Optional PNG path to save Frame-0 cover preview")
    parser.add_argument("--crf", type=int, default=17)
    args = parser.parse_args()

    np, Image, ImageDraw, ImageFont, ImageFilter = _require_imaging()
    tmp = Path(tempfile.mkdtemp(prefix="rosie-titles-"))
    try:
        video_in = Path(args.video).resolve() if args.video else None
        dur_sec = 0.0
        w, h = 1664, 1248
        if video_in is not None:
            if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
                print("Error: ffmpeg and ffprobe must be in PATH.", file=sys.stderr)
                return 1
            w, h, dur_sec = _probe_video_info(video_in)

        # Helper to obtain Frame 0 still when needed for poster or cover preview
        f0_im = None
        if args.poster_3x4 or args.cover_preview:
            if args.frame_image:
                f0_im = Image.open(args.frame_image).convert("RGBA")
            elif video_in is not None:
                f0 = tmp / "f0.png"
                subprocess.run(["ffmpeg", "-y", "-i", str(video_in), "-vf", "select=eq(n\\,0)", "-vframes", "1", str(f0), "-loglevel", "error"], check=True)
                f0_im = Image.open(f0).convert("RGBA")
            else:
                print("Error: provide --frame-image or --video to render a poster/preview.", file=sys.stderr)
                return 1

        # Optional 3:4 A24 vertical poster
        if args.poster_3x4:
            dur_lbl = args.poster_duration or (_fmt_mm_ss(dur_sec) if dur_sec > 0 else "")
            render_a24_poster_3x4(
                np, Image, ImageDraw, ImageFont, ImageFilter,
                f0_im, Path(args.poster_3x4).resolve(), args.font,
                args.year, args.title, args.logo,
                args.poster_header, args.poster_footer, dur_lbl,
            )

        if args.poster_only:
            if not args.poster_3x4:
                print("Error: --poster-only requires --poster-3x4 <out.png>.", file=sys.stderr)
                return 1
            return 0

        if video_in is None or not args.out:
            print("Error: --video and --out are required unless --poster-only is set.", file=sys.stderr)
            return 1

        video_out = Path(args.out).resolve()
        video_out.parent.mkdir(parents=True, exist_ok=True)
        scale = h / 1248.0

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
            paste_logo(cover_ov, Image, ImageFilter, args.logo, target_w=int(round(args.logo_width * scale)), x=w - int(round(88 * scale)), y=int(h * 0.835), anchor="ra", opacity=0.96, with_shadow=True)

        cover_png = tmp / "cover.png"
        cover_ov.save(cover_png)

        if args.cover_preview and f0_im is not None:
            Image.alpha_composite(f0_im.copy(), cover_ov).convert("RGB").save(args.cover_preview)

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
