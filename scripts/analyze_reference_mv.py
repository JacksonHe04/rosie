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

    # 1. Cut detection
    proc = subprocess.run(
        ["ffmpeg", "-i", str(video), "-vf", f"scale=480:-1,scdet=t={args.scdet_threshold}", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    cuts = []
    for line in proc.stderr.splitlines():
        m = re.search(r"lavfi\.scd\.score:\s*([\d.]+),\s*lavfi\.scd\.time:\s*([\d.]+)", line)
        if m:
            cuts.append({"t": round(float(m.group(2)), 2), "score": round(float(m.group(1)), 1)})

    # 2. 1fps luminance & saturation statistics
    proc2 = subprocess.run(
        ["ffmpeg", "-i", str(video), "-vf", "fps=1,scale=160:-1,signalstats,metadata=print:file=-", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    yavgs, satavgs = [], []
    for line in proc2.stdout.splitlines():
        if "lavfi.signalstats.YAVG=" in line:
            yavgs.append(float(line.split("=")[1]))
        elif "lavfi.signalstats.SATAVG=" in line:
            satavgs.append(float(line.split("=")[1]))

    # 3. Timeline contact sheets (6x5 = 30 frames per sheet)
    chunk_sec = 30 * args.sample_interval
    sheets = []
    n_sheets = max(1, math.ceil(dur / chunk_sec))
    for i in range(n_sheets):
        st = i * chunk_sec
        seg = min(chunk_sec, max(0.5, dur - st))
        sheet_out = out_dir / f"timeline-{i + 1:02d}.jpg"
        subprocess.run(
            [
                "ffmpeg", "-y", "-ss", f"{st:.2f}", "-t", f"{seg:.2f}", "-i", str(video),
                "-vf", (
                    f"fps=1/{args.sample_interval},scale=320:-2,"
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
        "luma_yavg_mean": round(sum(yavgs) / len(yavgs), 1) if yavgs else None,
        "pct_dark_under_60": round(100 * sum(y < 60 for y in yavgs) / len(yavgs), 1) if yavgs else None,
        "sat_satavg_mean": round(sum(satavgs) / len(satavgs), 1) if satavgs else None,
        "timeline_sheets": sheets,
        "cuts": cuts,
    }
    report_path = out_dir / "reference-analysis.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "cuts"}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
