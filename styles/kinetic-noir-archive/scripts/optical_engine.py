#!/usr/bin/env python3
"""Kinetic Noir Archive — JSON-EDL Optical Lighting & Micro-Edit Engine.

Implements the complete visual & rhythmic signature of styles/kinetic-noir-archive:
- Dark-eats-light optical S-curve LUT (target YAVG ~56-62) + Screen-Safe text protection LUT
- Alternating 6-direction moving split-light boundaries (zero monotonous rolling dark clouds)
- Audio-RMS-reactive shutter exposure breathing & edge vignette
- Beat-locked 0.24s A-B-A teleport ping-pong punches (zoom + tilt + exposure snap)
- 5-tap directional whip-pan motion blur across fast hard cuts
- Low-shutter step-printing ghost trails (68/32 blend)
- High-contrast B&W radial zoom burst (bw_burst), 2-3f white film-burns, 1f black beat dips
- Neutral silver-white highlight halation & 16mm fine monochrome grain
- Memory-bounded LRU clip cache (safe for 2-5 min full-resolution renders)

Usage:
  uv run --with numpy --with pillow python3 styles/kinetic-noir-archive/scripts/optical_engine.py \
    --edl projects/<slug>/design/edl.json \
    --audio projects/<slug>/assets/audio/bgm.mp3 \
    --out projects/<slug>/output/master-clean.mp4
"""

from __future__ import annotations

import argparse
from collections import OrderedDict
import json
import math
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path


def _require_imaging():
    try:
        import numpy as np
        from PIL import Image, ImageFilter
        return np, Image, ImageFilter
    except ImportError:
        print(
            "Error: numpy and pillow are required. Run via:\n"
            "  uv run --with numpy --with pillow python3 styles/kinetic-noir-archive/scripts/optical_engine.py ...",
            file=sys.stderr,
        )
        raise SystemExit(1)


def decode_clip(np, path: Path, w: int, h: int, fps: int, t0: float = 0.0, dur: float | None = None):
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error"]
    if t0 > 0:
        cmd += ["-ss", f"{t0:.3f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += [
        "-i", str(path),
        "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={fps},setsar=1",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.check_output(cmd)
    fb = w * h * 3
    n = len(raw) // fb
    if n == 0:
        raise RuntimeError(f"Decoded 0 frames from {path}")
    return np.frombuffer(raw[: n * fb], dtype=np.uint8).reshape((n, h, w, 3)).copy()


class ClipLRU:
    def __init__(self, np, clip_specs: dict, base_dir: Path, w: int, h: int, fps: int, max_clips: int = 3):
        self.np = np
        self.specs = {}
        self.w, self.h, self.fps = w, h, fps
        self.max_clips = max_clips
        self.pinned = {}
        self.cache: OrderedDict = OrderedDict()

        for k, v in clip_specs.items():
            if isinstance(v, str):
                spec = {"path": v, "start": 0.0, "duration": None, "pinned": False}
            else:
                spec = {
                    "path": v["path"],
                    "start": float(v.get("start", 0.0)),
                    "duration": float(v["duration"]) if v.get("duration") is not None else None,
                    "pinned": bool(v.get("pinned", False)),
                }
            p = Path(spec["path"])
            if not p.is_absolute():
                p = (base_dir / p).resolve()
            spec["path"] = p
            self.specs[k] = spec
            if spec["pinned"]:
                self.pinned[k] = decode_clip(np, p, w, h, fps, spec["start"], spec["duration"])

    def get_frame(self, key: str, src_t: float):
        if key in self.pinned:
            arr = self.pinned[key]
        else:
            if key in self.cache:
                self.cache.move_to_end(key)
                arr = self.cache[key]
            else:
                if len(self.cache) >= self.max_clips:
                    self.cache.popitem(last=False)
                s = self.specs[key]
                arr = decode_clip(self.np, s["path"], self.w, self.h, self.fps, s["start"], s["duration"])
                self.cache[key] = arr
        idx = max(0, min(len(arr) - 1, int(round(src_t * self.fps))))
        return arr[idx]


def extract_audio_rms(np, audio_path: Path, total_frames: int, fps: int):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tf:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(audio_path), "-ac", "1", "-ar", "16000", tf.name, "-loglevel", "error"],
            check=True,
        )
        with wave.open(tf.name, "rb") as wv:
            raw = wv.readframes(wv.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    hop = 16000 // fps
    rms = np.zeros(total_frames, dtype=np.float32)
    for i in range(total_frames):
        seg = samples[i * hop : (i + 1) * hop]
        if len(seg):
            rms[i] = math.sqrt(float(np.mean(seg * seg)))
    p95 = float(np.percentile(rms, 95)) or 1.0
    return np.clip(rms / p95, 0.0, 1.35)


def build_luts(np):
    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    y = np.power(x, 1.40)
    s = 1.0 / (1.0 + np.exp(-6.0 * (y - 0.37)))
    s = (s - s[0]) / (s[-1] - s[0])
    curve = np.clip(0.032 + 0.968 * (0.58 * y + 0.42 * s), 0.0, 1.0)
    dark_lut = (
        np.clip(curve * 0.978 * 255.0, 0, 255).astype(np.uint8),
        np.clip(curve * 0.992 * 255.0, 0, 255).astype(np.uint8),
        np.clip((curve * 1.024 + 0.008 * (1.0 - curve)) * 255.0, 0, 255).astype(np.uint8),
    )

    ys = np.power(x, 1.08)
    ss = 1.0 / (1.0 + np.exp(-4.5 * (ys - 0.42)))
    ss = (ss - ss[0]) / (ss[-1] - ss[0])
    scurve = np.clip(0.02 + 0.98 * (0.72 * ys + 0.28 * ss), 0.0, 1.0)
    screen_lut = (
        np.clip(scurve * 0.985 * 255.0, 0, 255).astype(np.uint8),
        np.clip(scurve * 0.995 * 255.0, 0, 255).astype(np.uint8),
        np.clip(scurve * 1.015 * 255.0, 0, 255).astype(np.uint8),
    )
    return dark_lut, screen_lut


def render_split_light_mask(np, Image, nx, ny, w: int, h: int, prog: float, style_id: int, intensity: float = 0.50):
    p = max(0.0, min(1.0, prog))
    if style_id == 0:
        coord, edge = nx * 0.88 + ny * 0.42, -1.15 + 2.30 * p
        mult = (1.0 - intensity) + (intensity + 0.22) / (1.0 + np.exp(-9.5 * (coord - edge)))
    elif style_id == 1:
        coord, edge = -nx * 0.85 + ny * 0.48, -1.15 + 2.30 * p
        mult = (1.0 - intensity) + (intensity + 0.22) / (1.0 + np.exp(-9.5 * (coord - edge)))
    elif style_id == 2:
        coord, edge = nx * 0.50 - ny * 0.86, -1.10 + 2.20 * p
        mult = (1.0 - intensity) + (intensity + 0.20) / (1.0 + np.exp(-8.5 * (coord - edge)))
    elif style_id == 3:
        coord, edge = -ny * 0.92 + nx * 0.25, -1.05 + 2.10 * p
        mult = (1.0 - intensity) + (intensity + 0.20) / (1.0 + np.exp(-8.0 * (coord - edge)))
    elif style_id == 4:
        coord, center = nx * 0.82 - ny * 0.35, -0.95 + 1.90 * p
        mult = (1.0 - intensity * 0.85) + (intensity * 1.15) * np.exp(-((coord - center) / 0.38) ** 2)
    else:
        coord, center = -nx * 0.92 - ny * 0.28, -1.2 + 2.4 * p
        band = np.exp(-((coord - center) / 0.26) ** 2) + 0.65 * np.exp(-((coord - center + 0.72) / 0.22) ** 2)
        mult = (1.0 - intensity * 0.78) + (intensity * 1.05) * np.clip(band, 0.0, 1.2)
    m_u8 = np.clip(mult / 1.5 * 255.0, 0, 255).astype(np.uint8)
    m_full = np.asarray(Image.fromarray(m_u8).resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) * (1.5 / 255.0)
    return m_full[:, :, None]


def punch_transform(np, Image, frame, w: int, h: int, zoom: float, angle: float, dx: float, dy: float):
    im = Image.fromarray(frame)
    if abs(angle) > 0.1:
        im = im.rotate(angle, resample=Image.Resampling.BILINEAR, expand=False)
    cw, ch = int(w / zoom), int(h / zoom)
    x0 = max(0, min(w - cw, int(w * (0.5 + dx)) - cw // 2))
    y0 = max(0, min(h - ch, int(h * (0.5 + dy)) - ch // 2))
    return np.asarray(im.crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.Resampling.BILINEAR), dtype=np.uint8)


def whip_blur(np, frame, dx: int = 28, dy: int = 5):
    acc = frame.astype(np.float32) * 0.28
    for k, wt in [(-2, 0.14), (-1, 0.22), (1, 0.22), (2, 0.14)]:
        acc += np.roll(frame, shift=(k * dy, k * dx), axis=(0, 1)).astype(np.float32) * wt
    return np.clip(acc, 0, 255).astype(np.uint8)


def radial_bw_burst(np, Image, frame, w: int, h: int, intensity: float = 1.0):
    gray = (0.299 * frame[:, :, 0] + 0.587 * frame[:, :, 1] + 0.114 * frame[:, :, 2]).astype(np.uint8)
    g = np.clip((gray.astype(np.float32) - 92.0) * 2.7 + 128.0, 0, 255).astype(np.uint8)
    base_im = Image.fromarray(g)
    acc = g.astype(np.float32) * 0.30
    for z, wt in [(1.06, 0.22), (1.14, 0.18), (1.24, 0.14), (1.36, 0.10), (1.50, 0.06)]:
        cw, ch = int(w / z), int(h / z)
        x0, y0 = (w - cw) // 2, (h - ch) // 2
        layer = base_im.crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.Resampling.BILINEAR)
        acc += np.asarray(layer, dtype=np.float32) * wt
    acc = np.clip(acc * (1.0 + 0.35 * intensity), 0, 255).astype(np.uint8)
    return np.stack([acc, acc, acc], axis=-1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Kinetic Noir Archive JSON-EDL optical & micro-edit renderer.")
    parser.add_argument("--edl", required=True, help="Path to JSON EDL config")
    parser.add_argument("--audio", required=True, help="Path to master BGM audio file")
    parser.add_argument("--out", required=True, help="Output MP4 path")
    parser.add_argument("--crf", type=int, default=17, help="H.264 CRF (default: 17)")
    parser.add_argument("--preset", default="medium", help="x264 preset (default: medium)")
    args = parser.parse_args()

    if not shutil.which("ffmpeg"):
        print("Error: ffmpeg not found in PATH.", file=sys.stderr)
        return 1

    np, Image, ImageFilter = _require_imaging()
    edl_path = Path(args.edl).resolve()
    cfg = json.loads(edl_path.read_text(encoding="utf-8"))
    base_dir = edl_path.parent

    w = int(cfg.get("width", 1664))
    h = int(cfg.get("height", 1248))
    fps = int(cfg.get("fps", 25))
    dur = float(cfg["duration_sec"])
    total_frames = int(round(dur * fps))
    fade_st = cfg.get("fade_out_start_sec")
    fade_dur = float(cfg.get("fade_out_duration_sec", 2.0))

    segments = cfg["segments"]
    screen_windows = cfg.get("screen_safe_windows", {})
    cut_frames = {int(round(seg["start"] * fps)) for seg in segments if seg["start"] > 0 and seg.get("light_mode") != "outro"}

    aba_map = {}
    for hit in cfg.get("aba_hits", []):
        sf = int(round(float(hit["t"]) * fps))
        d = int(hit.get("dir", 1))
        steps = [
            (2, 1.26, 3.0 * d, 0.032 * d, -0.02, 1.38),
            (2, 1.00, 0.0, 0.0, 0.0, 0.86),
            (2, 1.32, -2.6 * d, -0.032 * d, 0.02, 1.44),
        ]
        cf = sf
        for df, z, ang, dx, dy, gain in steps:
            for k in range(df):
                aba_map[cf + k] = (z, ang, dx, dy, gain)
            cf += df

    white_flashes = {}
    for fl in cfg.get("white_flashes", []):
        sf = int(round(float(fl["t"]) * fps))
        for k, a in enumerate(fl["frames"]):
            white_flashes[sf + k] = max(white_flashes.get(sf + k, 0.0), float(a))

    black_dips = set()
    for bd in cfg.get("black_dips", []):
        sf = int(round(float(bd["t"]) * fps))
        for k in range(int(bd.get("frames", 1))):
            black_dips.add(sf + k)

    lru = ClipLRU(np, cfg["clips"], base_dir, w, h, fps, max_clips=int(cfg.get("cache_clips", 3)))
    rms = extract_audio_rms(np, Path(args.audio), total_frames, fps)
    (dr, dg, db), (sr, sg, sb) = build_luts(np)

    gw, gh = 208, 156
    gy, gx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    nx, ny = (gx / gw) * 2.0 - 1.0, (gy / gh) * 2.0 - 1.0

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    vx, vy = (xx / w - 0.5) * 2.0, (yy / h - 0.5) * 2.0
    vignette = np.clip(1.0 - 0.40 * np.power(vx * vx + vy * vy, 1.4), 0.42, 1.0)[:, :, None].astype(np.float32)

    rng = np.random.default_rng(777)
    grain_pool = [rng.normal(0.0, 6.8, (h // 2, w // 2, 1)).astype(np.float32) for _ in range(12)]

    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
            "-i", str(args.audio),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "48000", "-b:a", "256k",
            "-shortest", "-movflags", "+faststart",
            str(out_path),
        ],
        stdin=subprocess.PIPE,
    )
    assert enc.stdin is not None

    prev_graded = None
    seg_idx = 0
    luma_acc = 0.0

    for fi in range(total_frames):
        t = fi / fps
        if fi % 500 == 0:
            print(f"  progress: {fi}/{total_frames} ({100.0 * fi / total_frames:.0f}%) t={t:.1f}s", flush=True)
        while seg_idx + 1 < len(segments) and t >= float(segments[seg_idx]["end"]):
            seg_idx += 1
        seg = segments[seg_idx]
        s0, s1 = float(seg["start"]), float(seg["end"])
        pkey = seg["clip"]
        src_t = float(seg.get("src_start", 0.0)) + (t - s0) * float(seg.get("speed", 1.0))
        lmode = seg.get("light_mode", "clean")
        step_print = bool(seg.get("step_print", False))
        seg_prog = (t - s0) / max(0.05, s1 - s0)

        frame = lru.get_frame(pkey, src_t)
        screen_safe = any(lo <= src_t <= hi for lo, hi in screen_windows.get(pkey, []))

        if lmode == "bw_burst":
            out_u8 = radial_bw_burst(np, Image, frame, w, h, intensity=1.0 - 0.3 * seg_prog)
            prev_graded = out_u8.astype(np.float32)
            luma_acc += float(np.mean(out_u8))
            enc.stdin.write(out_u8.tobytes())
            continue

        if fi in black_dips and not screen_safe:
            out_u8 = np.full((h, w, 3), 13, dtype=np.uint8)
            luma_acc += 13.0
            enc.stdin.write(out_u8.tobytes())
            continue

        aba_gain = 1.0
        if fi in aba_map and not screen_safe and lmode != "outro":
            z, ang, dx, dy, aba_gain = aba_map[fi]
            if z > 1.01 or abs(ang) > 0.1:
                frame = punch_transform(np, Image, frame, w, h, z, ang, dx, dy)

        if not screen_safe and lmode not in ("outro", "white_bloom") and (fi in cut_frames or (fi + 1) in cut_frames):
            sign = 1 if (fi % 2 == 0) else -1
            frame = whip_blur(np, frame, dx=28 * sign, dy=5 * sign)

        graded = np.empty_like(frame)
        if screen_safe:
            graded[:, :, 0], graded[:, :, 1], graded[:, :, 2] = sr[frame[:, :, 0]], sg[frame[:, :, 1]], sb[frame[:, :, 2]]
        else:
            graded[:, :, 0], graded[:, :, 1], graded[:, :, 2] = dr[frame[:, :, 0]], dg[frame[:, :, 1]], db[frame[:, :, 2]]
        f32 = graded.astype(np.float32)

        if step_print and not screen_safe and prev_graded is not None:
            f32 = 0.68 * f32 + 0.32 * prev_graded

        if screen_safe:
            f32 *= render_split_light_mask(np, Image, nx, ny, w, h, seg_prog, style_id=seg_idx % 2, intensity=0.22)
        elif lmode == "split":
            f32 *= render_split_light_mask(np, Image, nx, ny, w, h, seg_prog, style_id=seg_idx % 6, intensity=0.52)
        elif lmode == "strobe":
            f32 *= render_split_light_mask(np, Image, nx, ny, w, h, (seg_prog * 2.0) % 1.0, style_id=(seg_idx + fi // 5) % 6, intensity=0.45)

        beat = float(rms[fi])
        if screen_safe:
            f32 *= (1.0 + 0.015 * math.sin(fi * 1.4))
        elif lmode == "outro":
            f32 *= (0.97 + 0.025 * math.sin(fi * 0.22))
        else:
            f_amp = 0.13 if lmode == "strobe" else 0.055
            f32 *= ((1.0 + f_amp * math.sin(fi * 2.15 + math.sin(fi * 0.7)) + 0.08 * (beat - 0.65)) * aba_gain)

        small_im = Image.fromarray(np.clip(f32, 0, 255).astype(np.uint8)).resize((208, 156), Image.Resampling.BILINEAR)
        hi = np.clip((np.asarray(small_im, dtype=np.float32) - 160.0) * 2.0, 0, 255).astype(np.uint8)
        hi_blur = Image.fromarray(hi).filter(ImageFilter.GaussianBlur(radius=6)).resize((w, h), Image.Resampling.BILINEAR)
        bloom_w = 0.08 if screen_safe else (0.30 if lmode == "outro" else (0.36 if lmode == "strobe" else 0.24))
        f32 += np.asarray(hi_blur, dtype=np.float32) * bloom_w

        vig_w = np.clip(vignette + (0.0 if screen_safe else 0.05 * (beat - 0.6)), 0.40, 1.0)
        f32 *= (0.80 + 0.20 * vig_w) if screen_safe else vig_w

        if not screen_safe:
            g_full = np.repeat(np.repeat(grain_pool[fi % 12], 2, axis=0), 2, axis=1)
            f32 += g_full * (0.55 if lmode == "outro" else 0.90)

        if lmode == "white_bloom":
            b_amt = math.sin(min(1.0, seg_prog) * math.pi) ** 1.4
            f32 = f32 * (1.0 + 1.5 * b_amt) + 220.0 * b_amt

        if fi in white_flashes and not screen_safe:
            amt = white_flashes[fi]
            f32 = f32 * (1.0 - amt * 0.50) + 240.0 * amt

        if fade_st is not None and t >= float(fade_st):
            f32 *= max(0.0, 1.0 - (t - float(fade_st)) / max(0.01, fade_dur))

        out_u8 = np.clip(f32, 0, 255).astype(np.uint8)
        prev_graded = out_u8.astype(np.float32)
        luma_acc += float(np.mean(out_u8))
        enc.stdin.write(out_u8.tobytes())

    enc.stdin.close()
    if enc.wait() != 0:
        print("Error: FFmpeg encode failed.", file=sys.stderr)
        return 1
    print(f"DONE -> {out_path} (mean_luma={luma_acc / max(1, total_frames):.1f}, frames={total_frames})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
