#!/usr/bin/env python3
"""Music-Adaptive Envelope-Following Foley Mixer for Rosie MVs & Films.

Solves the classic V2A Foley mixing trap: static gain or fixed `loudnorm` either buries subtle
Foley (zippers, footsteps) during loud music sections or lets sudden loud Foley spikes (door slams)
drown out quiet/lo-fi vocal passages.

Algorithm:
  1. High-pass filters raw Foley (default 65Hz) so sub-bass rumble never collides with 808 kicks.
  2. Computes 250ms sliding-window RMS envelopes (10ms hop) for Master BGM and Foley.
  3. Computes automatic baseline makeup gain (capped by --max-boost-db to prevent room-tone pumping).
  4. Enforces a dynamic music-following ceiling at every frame: Foley RMS is smoothly attenuated
     (fast 30ms attack / musical 300ms release) whenever it would come within `--margin-db` of the
     local BGM energy, keeping vocals and music unmistakably in the foreground even during quiet drops.
  5. Applies soft-clip limiting and muxes onto the locked video (`-c:v copy`, 320k AAC).

Requires Python 3.10+, FFmpeg in PATH, and NumPy (`uv run --with numpy python3 scripts/mix_foley.py ...`).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def require_numpy():
    try:
        import numpy as np
        return np
    except ImportError:
        sys.exit("NumPy is required. Run via: uv run --with numpy python3 scripts/mix_foley.py ...")


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1", str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def load_stereo_f32(
    path: Path,
    sr: int,
    start_sec: float = 0.0,
    duration_sec: float | None = None,
    af: str | None = None,
    np=None,
):
    cmd = ["ffmpeg", "-v", "error"]
    if start_sec > 0:
        cmd += ["-ss", f"{start_sec:.3f}"]
    cmd += ["-i", str(path)]
    if duration_sec is not None:
        cmd += ["-t", f"{duration_sec:.3f}"]
    if af:
        cmd += ["-af", af]
    cmd += ["-ac", "2", "-ar", str(sr), "-f", "f32le", "-"]
    raw = subprocess.check_output(cmd)
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def main() -> int:
    np = require_numpy()
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        sys.exit("Error: ffmpeg and ffprobe must be in PATH.")

    parser = argparse.ArgumentParser(description="Mix V2A Foley adaptively beneath a master BGM track.")
    parser.add_argument("--video", required=True, help="Locked video file (video stream copied untouched)")
    parser.add_argument("--bgm", required=True, help="Lossless/master BGM audio file")
    parser.add_argument("--foley", required=True, help="Generated Foley/SFX audio track (wav/mp3/etc.)")
    parser.add_argument("--out", required=True, help="Output MP4 path (or .wav if --audio-only)")
    parser.add_argument("--bgm-start", type=float, default=0.0, help="Start offset inside master BGM (sec)")
    parser.add_argument("--duration", type=float, default=None, help="Explicit duration (defaults to video duration)")
    parser.add_argument("--margin-db", type=float, default=7.5, help="Min dB Foley stays below local BGM envelope (default: 7.5)")
    parser.add_argument("--max-boost-db", type=float, default=13.0, help="Cap baseline Foley boost to avoid noise-floor pumping (default: 13.0)")
    parser.add_argument("--bgm-gain", type=float, default=0.96, help="Master BGM linear scale before sum (default: 0.96)")
    parser.add_argument("--highpass", type=float, default=65.0, help="Foley high-pass cutoff Hz (default: 65, 0 to disable)")
    parser.add_argument("--window-ms", type=float, default=250.0, help="RMS envelope window in ms (default: 250)")
    parser.add_argument("--attack-ms", type=float, default=30.0, help="Gain reduction attack time in ms (default: 30)")
    parser.add_argument("--release-ms", type=float, default=300.0, help="Gain recovery release time in ms (default: 300)")
    parser.add_argument(
        "--section-gain",
        action="append",
        default=[],
        help="Optional per-section Foley trim 'START:END:DB' (repeatable, e.g. '78:88:+5.5' or '129:140.5:-2.8')",
    )
    parser.add_argument(
        "--true-peak-db",
        type=float,
        default=-1.0,
        help="Transparent brickwall peak ceiling in dBFS/dBTP via FFmpeg alimiter (default: -1.0; 0 to disable)",
    )
    parser.add_argument("--sr", type=int, default=48000, help="Processing sample rate (default: 48000)")
    parser.add_argument("--audio-only", action="store_true", help="Write mixed WAV to --out instead of muxing MP4")
    parser.add_argument("--report", action="store_true", help="Print per-block dB telemetry")
    args = parser.parse_args()

    video_p = Path(args.video).resolve()
    bgm_p = Path(args.bgm).resolve()
    foley_p = Path(args.foley).resolve()
    out_p = Path(args.out).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)

    sr = args.sr
    dur = args.duration if args.duration is not None else probe_duration(video_p)

    bgm_a = load_stereo_f32(bgm_p, sr, start_sec=args.bgm_start, duration_sec=dur, np=np)
    foley_af = f"highpass=f={args.highpass:.1f}" if args.highpass > 0 else None
    sfx_a = load_stereo_f32(foley_p, sr, start_sec=0.0, duration_sec=dur, af=foley_af, np=np)

    # Pad Foley with silence if slightly shorter than BGM/video; otherwise match BGM length
    n = len(bgm_a)
    if len(sfx_a) < n:
        pad = np.zeros((n - len(sfx_a), 2), dtype=np.float32)
        sfx_a = np.concatenate([sfx_a, pad], axis=0)
    else:
        sfx_a = sfx_a[:n]

    hop = max(1, int(sr * 0.010))
    win = max(hop, int(sr * (args.window_ms / 1000.0)))
    n_frames = max(1, (n - win) // hop + 1)

    def env_rms(x):
        mono = np.mean(x * x, axis=1)
        cs = np.concatenate([[0.0], np.cumsum(mono, dtype=np.float64)])
        idx = np.arange(n_frames) * hop
        idx_end = np.minimum(idx + win, n)
        means = (cs[idx_end] - cs[idx]) / np.maximum(1, idx_end - idx)
        return np.sqrt(np.maximum(means, 1e-12))

    e_bgm = env_rms(bgm_a)
    e_sfx = env_rms(sfx_a)

    # Baseline makeup gain calibrated to 85th-percentile Foley vs 75th-percentile BGM, capped safely
    max_boost_lin = 10.0 ** (args.max_boost_db / 20.0)
    sfx_p85 = float(np.percentile(e_sfx, 85))
    bgm_p75 = float(np.percentile(e_bgm, 75))
    base_gain = float(np.clip((bgm_p75 * (10.0 ** (-args.margin_db / 20.0))) / max(sfx_p85, 1e-6), 0.20, max_boost_lin))

    # Dynamic music-following ceiling: Foley automatically ducks during quiet drops & loud Foley spikes
    frame_times = (np.arange(n_frames) * hop + win // 2) / float(sr)
    sec_gain_db = np.zeros(n_frames, dtype=np.float64)
    sec_ceil_db = np.zeros(n_frames, dtype=np.float64)
    ramp = 0.35
    for spec in args.section_gain:
        parts = spec.split(":")
        if len(parts) != 3:
            sys.exit(f"Invalid --section-gain '{spec}'; expected START:END:DB")
        t0, t1, gdb = float(parts[0]), float(parts[1]), float(parts[2])
        w_in = np.clip((frame_times - (t0 - ramp)) / max(ramp, 1e-3), 0.0, 1.0)
        w_out = np.clip(((t1 + ramp) - frame_times) / max(ramp, 1e-3), 0.0, 1.0)
        w = 0.5 - 0.5 * np.cos(np.pi * np.minimum(w_in, w_out))
        sec_gain_db += gdb * w
        if gdb < 0.0:
            sec_ceil_db += gdb * w

    max_sfx_allowed = e_bgm * (10.0 ** (-(args.margin_db - sec_ceil_db) / 20.0))
    raw_gain = base_gain * (10.0 ** (sec_gain_db / 20.0))
    projected = e_sfx * raw_gain
    over = projected > max_sfx_allowed
    raw_gain[over] = max_sfx_allowed[over] / np.maximum(e_sfx[over], 1e-9)

    # Smooth asymmetric attack/release envelope
    dt = hop / sr
    a_atk = 1.0 - float(np.exp(-dt / max(args.attack_ms / 1000.0, 1e-3)))
    a_rel = 1.0 - float(np.exp(-dt / max(args.release_ms / 1000.0, 1e-3)))
    smooth_gain = np.empty_like(raw_gain)
    g = float(raw_gain[0])
    for i in range(n_frames):
        target = float(raw_gain[i])
        a = a_atk if target < g else a_rel
        g = g + a * (target - g)
        smooth_gain[i] = g

    t_frames = np.arange(n_frames) * hop + win // 2
    gain_samples = np.interp(np.arange(n), t_frames, smooth_gain).astype(np.float32)[:, None]

    sfx_out = sfx_a * gain_samples
    summed = (bgm_a * float(args.bgm_gain) + sfx_out).astype(np.float32)
    mixed = summed if args.true_peak_db < 0 else (np.tanh(summed * 0.98) / np.tanh(0.98)).astype(np.float32)

    if args.report:
        step_sec = 5 if dur > 25 else 1
        print(f"base_gain={20*np.log10(base_gain):+.1f} dB | margin={args.margin_db:.1f} dB | tp={args.true_peak_db:.1f} dB | dur={dur:.2f}s")
        print("sec_range | BGM_dB | adaptSFX_dB | gain_dB | delta")
        for s0 in range(0, int(dur), step_sec):
            i0 = s0 * sr
            i1 = min(n, (s0 + step_sec) * sr)
            if i1 <= i0:
                break
            b_db = 20 * np.log10(np.sqrt(np.mean(bgm_a[i0:i1] ** 2) + 1e-12))
            f_db = 20 * np.log10(np.sqrt(np.mean(sfx_out[i0:i1] ** 2) + 1e-12))
            g_db = 20 * np.log10(np.mean(gain_samples[i0:i1]) + 1e-12)
            print(f"{s0:4d}-{min(int(dur), s0+step_sec):4d} | {b_db:6.1f} | {f_db:11.1f} | {g_db:+7.1f} | {f_db - b_db:+6.1f} dB")

    lim_af: list[str] = []
    if args.true_peak_db < 0:
        lim_lin = 10.0 ** (args.true_peak_db / 20.0)
        lim_af = ["-af", f"alimiter=limit={lim_lin:.6f}:attack=3:release=50:level=disabled"]

    with tempfile.NamedTemporaryFile(suffix=".pcm", delete=False) as tf:
        pcm_tmp = Path(tf.name)
    try:
        mixed.tofile(pcm_tmp)
        if args.audio_only:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", str(pcm_tmp),
                    *lim_af,
                    "-c:a", "pcm_s16le", str(out_p),
                ],
                check=True,
            )
        else:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(video_p),
                    "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", str(pcm_tmp),
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", *lim_af, "-c:a", "aac", "-b:a", "320k",
                    "-shortest", "-movflags", "+faststart",
                    str(out_p),
                ],
                check=True,
            )
    finally:
        pcm_tmp.unlink(missing_ok=True)

    print(f"Saved music-adaptive Foley mix ({dur:.2f}s): {out_p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
