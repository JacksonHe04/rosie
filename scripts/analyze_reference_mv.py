#!/usr/bin/env python3
"""Deconstruct a reference video/MV: cut cadence (scdet), luminance/saturation profile, and timeline contact sheets."""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze a reference MV's cut frequency, grading profile, and timeline sheets.")
    parser.add_argument("video", help="Path to reference video file")
    parser.add_argument("--out-dir", required=True, help="Output directory for JSON report and timeline contact sheets")
    parser.add_argument("--scdet-threshold", type=float, default=12.0, help="FFmpeg scdet threshold (default: 12)")
    parser.add_argument("--sample-interval", type=float, default=1.5, help="Seconds per frame on timeline sheets (default: 1.5)")
    args = parser.parse_args()

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("Error: ffmpeg and ffprobe must be in PATH.", file=sys.stderr)
        return 1

    video = Path(args.video).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    dur = float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(video)],
            text=True,
        ).strip()
    )

    # 1+2. Single-pass hardware-accelerated cut detection (scdet) + full-rate luminance/contrast/strobe stats
    proc = subprocess.run(
        [
            "ffmpeg", "-hwaccel", "auto", "-an", "-i", str(video),
            "-vf", f"scale=320:-2,scdet=t={args.scdet_threshold},scale=160:120,signalstats,metadata=print:file=-",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    cuts = []
    for line in proc.stderr.splitlines():
        m = re.search(r"lavfi\.scd\.score:\s*([\d.]+),\s*lavfi\.scd\.time:\s*([\d.]+)", line)
        if m:
            cuts.append({"t": round(float(m.group(2)), 2), "score": round(float(m.group(1)), 1)})

    frames = []
    cur = {}
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("frame:"):
            if cur:
                frames.append(cur)
            t = 0.0
            for p in line.split():
                if p.startswith("pts_time:"):
                    t = float(p.split(":")[1])
            cur = {"t": t}
        elif "=" in line:
            k, v = line.split("=", 1)
            if k.startswith("lavfi.signalstats."):
                try:
                    cur[k.split(".")[-1]] = float(v)
                except ValueError:
                    pass
    if cur:
        frames.append(cur)

    yavgs = [f.get("YAVG", 0.0) for f in frames]
    ylows = [f.get("YLOW", 0.0) for f in frames]
    yhighs = [f.get("YHIGH", 0.0) for f in frames]
    satavgs = [f.get("SATAVG", 0.0) for f in frames]
    ydifs = [f.get("YDIF", 0.0) for f in frames]

    micro_hits = []
    for i in range(1, len(frames)):
        prev_w = sorted(ydifs[max(0, i - 4) : i] or [0.0])
        next_w = sorted(ydifs[i + 1 : min(len(frames), i + 5)] or [0.0])
        base_d = max(prev_w[len(prev_w) // 2], next_w[len(next_w) // 2], 1.5)
        if (ydifs[i] > 12.0 and ydifs[i] > 2.2 * base_d) or ydifs[i] > 28.0:
            micro_hits.append(frames[i]["t"])

    bursts = []
    bi = 0
    while bi < len(micro_hits):
        bj = bi
        while bj + 1 < len(micro_hits) and micro_hits[bj + 1] - micro_hits[bj] <= 0.65:
            bj += 1
        if bj - bi >= 2:
            bursts.append({"start": round(micro_hits[bi], 2), "end": round(micro_hits[bj], 2), "hits": bj - bi + 1})
            bi = bj + 1
        else:
            bi += 1

    white_flash_frames = [round(f["t"], 2) for f in frames if f.get("YAVG", 0.0) >= 165.0]
    black_dip_frames = [round(f["t"], 2) for f in frames if f.get("YAVG", 0.0) <= 22.0]

    # 3. Timeline contact sheets (6x5 = 30 frames per sheet; cap sheets at 8 for long videos)
    eff_interval = args.sample_interval
    if dur / (30 * eff_interval) > 8:
        eff_interval = round(dur / (30 * 8), 2)
    chunk_sec = 30 * eff_interval
    sheets = []
    n_sheets = max(1, math.ceil(dur / chunk_sec))
    for i in range(n_sheets):
        st = i * chunk_sec
        seg = min(chunk_sec, max(0.5, dur - st))
        sheet_out = out_dir / f"timeline-{i + 1:02d}.jpg"
        subprocess.run(
            [
                "ffmpeg", "-y", "-hwaccel", "auto", "-an", "-ss", f"{st:.2f}", "-t", f"{seg:.2f}", "-i", str(video),
                "-vf", (
                    f"fps=1/{eff_interval},scale=320:-2,"
                    f"drawtext=text='%{{pts\\:hms\\:{st:.0f}}}':x=6:y=6:fontsize=16:fontcolor=yellow:box=1:boxcolor=black@0.7,"
                    "tile=6x5:padding=3:color=#050505"
                ),
                "-frames:v", "1", "-q:v", "3", str(sheet_out), "-loglevel", "error",
            ],
            check=True,
        )
        sheets.append(str(sheet_out))

    report = {
        "video": str(video),
        "duration_sec": round(dur, 2),
        "cut_count": len(cuts),
        "avg_shot_sec": round(dur / max(1, len(cuts) + 1), 2),
        "micro_transition_frames": len(micro_hits),
        "rapid_strobe_bursts": len(bursts),
        "luma_yavg_mean": round(sum(yavgs) / len(yavgs), 1) if yavgs else None,
        "luma_ylow_mean": round(sum(ylows) / len(ylows), 1) if ylows else None,
        "luma_yhigh_mean": round(sum(yhighs) / len(yhighs), 1) if yhighs else None,
        "contrast_span_mean": round(sum(h - l for h, l in zip(yhighs, ylows)) / len(frames), 1) if frames else None,
        "pct_dark_under_55": round(100 * sum(y < 55 for y in yavgs) / len(yavgs), 1) if yavgs else None,
        "pct_dark_under_60": round(100 * sum(y < 60 for y in yavgs) / len(yavgs), 1) if yavgs else None,
        "sat_satavg_mean": round(sum(satavgs) / len(satavgs), 1) if satavgs else None,
        "white_flash_frame_count": len(white_flash_frames),
        "black_dip_frame_count": len(black_dip_frames),
        "strobe_bursts": bursts,
        "timeline_sheets": sheets,
        "cuts": cuts,
    }
    report_path = out_dir / "reference-analysis.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("cuts", "strobe_bursts")}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
