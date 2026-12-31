#!/usr/bin/env python3
"""Reusable local optical post-production utilities for Rosie (requires numpy + pillow via uv/venv).

Subcommands:
  subtitle      Burn pixel-exact bottom-left equal-scale serif bilingual subtitles from an SRT file
                using ultra-fast ROI alpha compositing (no fontconfig fallback surprises).
  extract-logo  Convert a white-on-dark logo image into a clean anti-aliased transparent PNG.
  patch         Frame-accurately splice a replacement video clip into [start_sec, end_sec] of a
                master video while preserving all unaffected frames cleanly.

Example:
  uv run --with numpy --with pillow python3 scripts/optical_post.py extract-logo logo.png logo-alpha.png
  uv run --with numpy --with pillow python3 scripts/optical_post.py subtitle master.mp4 subs.srt final.mp4
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path


def _require_imaging():
    try:
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont
        return np, Image, ImageDraw, ImageFont
    except ImportError:
        print(
            "Error: numpy and pillow are required. Run with:\n"
            "  uv run --with numpy --with pillow python3 scripts/optical_post.py ...",
            file=sys.stderr,
        )
        raise SystemExit(1)


def _probe_video(path: Path) -> tuple[int, int, float, int]:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate:format=duration",
            "-of", "default=noprint_wrappers=1", str(path),
        ],
        text=True,
    )
    kv = {}
    for line in out.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip()
    w = int(kv["width"])
    h = int(kv["height"])
    num, den = kv["r_frame_rate"].split("/")
    fps = float(num) / float(den)
    dur = float(kv["duration"])
    return w, h, fps, int(round(dur * fps))


def _parse_srt_time(ts: str) -> float:
    hh, mm, rest = ts.strip().split(":")
    ss, ms = rest.replace(".", ",").split(",")
    return int(hh) * 3600 + int(mm) * 60 + int(ss) + int(ms) / 1000.0


def _parse_srt(srt_path: Path) -> list[tuple[float, float, list[str]]]:
    text = srt_path.read_text(encoding="utf-8-sig")
    blocks = re.split(r"\n\s*\n", text.strip())
    cues = []
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        time_idx = 1 if "-->" in lines[1] else (0 if "-->" in lines[0] else -1)
        if time_idx < 0:
            continue
        t0_s, t1_s = lines[time_idx].split("-->")
        body = lines[time_idx + 1 :]
        if body:
            cues.append((_parse_srt_time(t0_s), _parse_srt_time(t1_s), body))
    return cues


def cmd_extract_logo(args: argparse.Namespace) -> int:
    np, Image, _, _ = _require_imaging()
    im = Image.open(args.input).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

    fg = luma > args.fg_threshold
    ys, xs = np.where(fg)
    if len(ys) == 0:
        print("Error: no foreground pixels above threshold.", file=sys.stderr)
        return 1
    pad = args.pad
    y0, y1 = max(0, int(ys.min()) - pad), min(im.height, int(ys.max()) + pad + 1)
    x0, x1 = max(0, int(xs.min()) - pad), min(im.width, int(xs.max()) + pad + 1)
    crop = luma[y0:y1, x0:x1]

    alpha = np.clip((crop - args.bg_floor) / max(1.0, (220.0 - args.bg_floor)), 0.0, 1.0)
    rgba = np.zeros((crop.shape[0], crop.shape[1], 4), dtype=np.uint8)
    rgba[:, :, :3] = 255
    rgba[:, :, 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(out_path)
    print(f"Saved transparent logo -> {out_path} ({crop.shape[1]}x{crop.shape[0]})")
    return 0


def cmd_subtitle(args: argparse.Namespace) -> int:
    np, Image, ImageDraw, ImageFont = _require_imaging()
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("Error: ffmpeg and ffprobe must be in PATH.", file=sys.stderr)
        return 1

    video_in = Path(args.video)
    srt_in = Path(args.srt)
    video_out = Path(args.output)
    video_out.parent.mkdir(parents=True, exist_ok=True)

    w, h, fps, total_frames = _probe_video(video_in)
    cues_raw = _parse_srt(srt_in)
    if not cues_raw:
        print("Error: no cues parsed from SRT.", file=sys.stderr)
        return 1

    # Resolve fonts (macOS defaults when omitted)
    primary_font = args.primary_font or "/System/Library/Fonts/Supplemental/Songti.ttc"
    secondary_font = args.secondary_font or "/System/Library/Fonts/Palatino.ttc"
    f_pri = ImageFont.truetype(primary_font, args.primary_size, index=args.primary_face)
    f_sec = ImageFont.truetype(secondary_font, args.secondary_size, index=args.secondary_face)

    roi_x0 = max(0, int(w * args.margin_left) - 22)
    roi_h = int(args.primary_size + args.secondary_size + args.line_gap + 44)
    roi_y0 = max(0, int(h * (1.0 - args.margin_bottom)) - roi_h)
    roi_w = min(w - roi_x0, int(w * 0.78))

    def draw_spaced(draw, xy, text, font, fill, tracking):
        cx, cy = xy
        for ch in text:
            draw.text((cx, cy), ch, font=font, fill=fill)
            cx += draw.textbbox((0, 0), ch, font=font)[2] + tracking

    cues = []
    for t0, t1, lines in cues_raw:
        im = Image.new("RGBA", (roi_w, roi_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        lx = 22
        ly1 = 16
        ly2 = ly1 + args.primary_size + args.line_gap
        draw_spaced(d, (lx, ly1 + 2), lines[0], f_pri, (0, 0, 0, 175), args.primary_tracking)
        draw_spaced(d, (lx, ly1), lines[0], f_pri, (250, 250, 246, 242), args.primary_tracking)
        if len(lines) > 1:
            draw_spaced(d, (lx, ly2 + 2), lines[1], f_sec, (0, 0, 0, 165), args.secondary_tracking)
            draw_spaced(d, (lx, ly2), lines[1], f_sec, (236, 236, 230, 208), args.secondary_tracking)
        arr = np.asarray(im, dtype=np.float32)
        cues.append((t0, t1, arr[:, :, :3], arr[:, :, 3:4] / 255.0))

    dec = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(video_in), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE,
    )
    enc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", f"{fps:.6f}", "-i", "-",
            "-i", str(video_in),
            "-map", "0:v:0", "-map", "1:a:0?",
            "-c:v", "libx264", "-preset", "fast", "-crf", str(args.crf), "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-shortest", "-movflags", "+faststart",
            str(video_out),
        ],
        stdin=subprocess.PIPE,
    )
    assert dec.stdout is not None and enc.stdin is not None
    fb = w * h * 3
    fade_d = args.fade

    for fi in range(total_frames + 5):
        raw = dec.stdout.read(fb)
        if len(raw) < fb:
            break
        t = fi / fps
        active = None
        for t0, t1, rgb, alpha in cues:
            if t0 <= t <= t1:
                gain = 1.0
                if fade_d > 0:
                    if t - t0 < fade_d:
                        gain = max(0.0, (t - t0) / fade_d)
                    elif t1 - t < fade_d:
                        gain = max(0.0, (t1 - t) / fade_d)
                active = (rgb, alpha * gain)
                break
        if active is None:
            enc.stdin.write(raw)
        else:
            rgb, a = active
            frame = np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 3)).copy()
            roi = frame[roi_y0 : roi_y0 + roi_h, roi_x0 : roi_x0 + roi_w].astype(np.float32)
            frame[roi_y0 : roi_y0 + roi_h, roi_x0 : roi_x0 + roi_w] = np.clip(roi * (1.0 - a) + rgb * a, 0, 255).astype(np.uint8)
            enc.stdin.write(frame.tobytes())

    dec.stdout.close()
    enc.stdin.close()
    dec.wait()
    if enc.wait() != 0:
        print("Error: FFmpeg subtitle encode failed.", file=sys.stderr)
        return 1
    print(f"Saved subtitled video ({len(cues)} cues) -> {video_out}")
    return 0


def cmd_patch(args: argparse.Namespace) -> int:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("Error: ffmpeg and ffprobe must be in PATH.", file=sys.stderr)
        return 1

    base_in = Path(args.base)
    repl_in = Path(args.replacement)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    w, h, fps, total_frames = _probe_video(base_in)
    start_f = max(0, int(round(args.start * fps)))
    end_f = min(total_frames, int(round(args.end * fps)))
    need = max(1, end_f - start_f)

    # Decode replacement clip normalized to base WxH @ fps
    repl_raw = subprocess.check_output(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(repl_in),
            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={fps:.6f},setsar=1",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]
    )
    fb = w * h * 3
    n_repl = len(repl_raw) // fb
    if n_repl == 0:
        print("Error: replacement clip decoded 0 frames.", file=sys.stderr)
        return 1

    dec = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(base_in), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE,
    )
    enc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", f"{fps:.6f}", "-i", "-",
            "-i", str(base_in),
            "-map", "0:v:0", "-map", "1:a:0?",
            "-c:v", "libx264", "-preset", "fast", "-crf", str(args.crf), "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-shortest", "-movflags", "+faststart",
            str(out_path),
        ],
        stdin=subprocess.PIPE,
    )
    assert dec.stdout is not None and enc.stdin is not None

    for fi in range(total_frames + 5):
        raw = dec.stdout.read(fb)
        if len(raw) < fb:
            break
        if start_f <= fi < end_f:
            ri = min(fi - start_f, n_repl - 1)
            enc.stdin.write(repl_raw[ri * fb : (ri + 1) * fb])
        else:
            enc.stdin.write(raw)

    dec.stdout.close()
    enc.stdin.close()
    dec.wait()
    if enc.wait() != 0:
        print("Error: FFmpeg patch splice failed.", file=sys.stderr)
        return 1
    print(f"Patched [{args.start:.2f}s..{args.end:.2f}s] ({need} frames) -> {out_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Rosie local optical post-production CLI.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_logo = sub.add_parser("extract-logo", help="Extract clean transparent white logo PNG from dark background")
    p_logo.add_argument("input", help="Input logo image")
    p_logo.add_argument("output", help="Output transparent PNG path")
    p_logo.add_argument("--fg-threshold", type=float, default=120.0)
    p_logo.add_argument("--bg-floor", type=float, default=55.0)
    p_logo.add_argument("--pad", type=int, default=4)
    p_logo.set_defaults(func=cmd_extract_logo)

    p_sub = sub.add_parser("subtitle", help="Render pixel-exact bottom-left equal-scale serif bilingual subtitles")
    p_sub.add_argument("video", help="Input video path")
    p_sub.add_argument("srt", help="Input SRT file (1 or 2 lines per cue)")
    p_sub.add_argument("output", help="Output video path")
    p_sub.add_argument("--primary-font", default=None)
    p_sub.add_argument("--primary-face", type=int, default=5, help="TTC face index (default: 5 = Songti TC Light on macOS)")
    p_sub.add_argument("--primary-size", type=int, default=27)
    p_sub.add_argument("--primary-tracking", type=int, default=2)
    p_sub.add_argument("--secondary-font", default=None)
    p_sub.add_argument("--secondary-face", type=int, default=1, help="TTC face index (default: 1 = Palatino Italic on macOS)")
    p_sub.add_argument("--secondary-size", type=int, default=26)
    p_sub.add_argument("--secondary-tracking", type=int, default=1)
    p_sub.add_argument("--line-gap", type=int, default=13)
    p_sub.add_argument("--margin-left", type=float, default=0.055)
    p_sub.add_argument("--margin-bottom", type=float, default=0.030)
    p_sub.add_argument("--fade", type=float, default=0.16)
    p_sub.add_argument("--crf", type=int, default=17)
    p_sub.set_defaults(func=cmd_subtitle)

    p_patch = sub.add_parser("patch", help="Frame-accurately splice a replacement clip into [start, end] of a master video")
    p_patch.add_argument("base", help="Base master video")
    p_patch.add_argument("replacement", help="Replacement video clip")
    p_patch.add_argument("output", help="Output video path")
    p_patch.add_argument("--start", type=float, required=True, help="Start time in seconds")
    p_patch.add_argument("--end", type=float, required=True, help="End time in seconds")
    p_patch.add_argument("--crf", type=int, default=17)
    p_patch.set_defaults(func=cmd_patch)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
