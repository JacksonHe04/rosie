#!/usr/bin/env python3
"""Analyze an audio track's full-band and sub-bass (<140Hz) energy envelope and detect major drops/pauses.

Zero external Python dependencies (uses FFmpeg PCM decode + Python stdlib).
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import struct
import subprocess
import sys
from pathlib import Path


def decode_pcm(audio_path: Path, af: str | None = None) -> tuple[int, ...]:
    cmd = ["ffmpeg", "-v", "error", "-i", str(audio_path)]
    if af:
        cmd += ["-af", af]
    cmd += ["-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    raw = subprocess.check_output(cmd)
    n = len(raw) // 2
    return struct.unpack(f"<{n}h", raw)


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze audio energy timeline and slice exact Audio-Driven clips.")
    parser.add_argument("audio", help="Path to audio file (mp3, wav, m4a, etc.)")
    parser.add_argument("--window", type=float, default=0.25, help="Analysis step in seconds (default: 0.25)")
    parser.add_argument("--jump-threshold", type=float, default=0.14, help="Energy delta to flag a structural transition")
    parser.add_argument("--json-out", default=None, help="Optional path to save full JSON timeline")
    parser.add_argument("--slice", nargs=2, type=float, metavar=("START", "DURATION"), help="Export an exact 320k/48kHz MP3 slice for Audio-Driven video generation")
    parser.add_argument("--slice-out", default=None, help="Output MP3 path when --slice is set")
    args = parser.parse_args()

    if not shutil.which("ffmpeg"):
        print("Error: ffmpeg not found in PATH.", file=sys.stderr)
        return 1

    audio_path = Path(args.audio).resolve()
    if args.slice:
        start_sec, dur_sec = args.slice
        out_p = Path(args.slice_out) if args.slice_out else audio_path.with_name(f"{audio_path.stem}_{start_sec:06.2f}_{start_sec + dur_sec:06.2f}.mp3")
        out_p.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{start_sec:.3f}", "-i", str(audio_path), "-t", f"{dur_sec:.3f}",
                "-vn", "-c:a", "libmp3lame", "-b:a", "320k", "-ar", "48000", "-ac", "2",
                str(out_p),
            ],
            check=True,
        )
        print(json.dumps({"sliced": str(out_p.resolve()), "start_sec": start_sec, "duration_sec": dur_sec}, indent=2))
        return 0
    full = decode_pcm(audio_path)
    bass = decode_pcm(audio_path, af="lowpass=f=140")
    step = max(1, int(16000 * args.window))

    frames = []
    for i in range(0, min(len(full), len(bass)), step):
        sf = full[i : i + step]
        sb = bass[i : i + step]
        if not sf:
            break
        rms_f = math.sqrt(sum(x * x for x in sf) / len(sf)) / 32768.0
        rms_b = math.sqrt(sum(x * x for x in sb) / len(sb)) / 32768.0
        frames.append({"t": round(i / 16000.0, 2), "full": round(rms_f, 3), "bass": round(rms_b, 3)})

    transitions = []
    for idx in range(4, len(frames) - 4):
        pb = sum(f["bass"] for f in frames[idx - 4 : idx]) / 4
        nb = sum(f["bass"] for f in frames[idx : idx + 4]) / 4
        pf = sum(f["full"] for f in frames[idx - 4 : idx]) / 4
        nf = sum(f["full"] for f in frames[idx : idx + 4]) / 4
        if abs(nb - pb) > args.jump_threshold or abs(nf - pf) > args.jump_threshold:
            transitions.append(
                {
                    "t": frames[idx]["t"],
                    "kind": "drop_in" if nb > pb else "drop_out",
                    "full_before": round(pf, 3),
                    "full_after": round(nf, 3),
                    "bass_before": round(pb, 3),
                    "bass_after": round(nb, 3),
                }
            )

    # Collapse adjacent transition hits within 1.5s into peak jumps
    merged = []
    for tr in transitions:
        if merged and tr["t"] - merged[-1]["t"] < 1.5 and tr["kind"] == merged[-1]["kind"]:
            if abs(tr["bass_after"] - tr["bass_before"]) > abs(merged[-1]["bass_after"] - merged[-1]["bass_before"]):
                merged[-1] = tr
        else:
            merged.append(tr)

    result = {
        "audio": str(audio_path),
        "duration_sec": round(len(full) / 16000.0, 3),
        "step_sec": args.window,
        "major_transitions": merged,
    }
    if args.json_out:
        out_p = Path(args.json_out).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps({**result, "envelope": frames}, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
