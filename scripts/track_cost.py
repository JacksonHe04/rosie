#!/usr/bin/env python3
"""Provider-agnostic cost estimator and ledger for Rosie video projects (stdlib-only).

Tracks both actual billed spend (e.g. $0 on internal/dev/free tiers) and public-API equivalent
cost across video, image, audio, and cloud editing calls, split by kept vs discarded iterations.

Subcommands:
  estimate   Pre-flight cost estimate before triggering a generation batch (cost gate helper).
  log        Append a completed call entry to design/cost-ledger.json.
  summary    Aggregate totals by model/modality/kept-vs-discarded, optionally syncing project.json.

Examples:
  python3 scripts/track_cost.py estimate --video-sec 120 --video-rate 0.08 --images 4 --image-rate 0.11 --fx 7.25
  python3 scripts/track_cost.py log projects/my-mv/design/cost-ledger.json \
    --clip-id C01-v1 --modality video --model my-video-model --units 10 --unit-type sec \
    --unit-rate 0.08 --billed-usd 0.00 --kept
  python3 scripts/track_cost.py summary projects/my-mv/design/cost-ledger.json \
    --sync-project projects/my-mv/project.json --markdown
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys


def load_ledger(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "schema_version": "0.1",
        "currency": "USD",
        "fx_rate_cny": 7.25,
        "entries": [],
    }


def save_ledger(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def compute_summary(ledger: dict, fx_override: float | None = None) -> dict:
    fx = float(fx_override if fx_override is not None else ledger.get("fx_rate_cny", 7.25))
    entries = ledger.get("entries", [])

    by_model: dict[str, dict] = defaultdict(
        lambda: {
            "modality": "",
            "provider": "",
            "calls": 0,
            "units": 0.0,
            "unit_type": "",
            "kept_calls": 0,
            "kept_units": 0.0,
            "discarded_calls": 0,
            "discarded_units": 0.0,
            "public_usd": 0.0,
            "kept_public_usd": 0.0,
            "batch_public_usd": 0.0,
            "billed_usd": 0.0,
        }
    )

    total_public = 0.0
    total_kept_public = 0.0
    total_batch_public = 0.0
    total_billed = 0.0
    total_video_sec = 0.0
    kept_video_sec = 0.0
    total_images = 0

    for e in entries:
        model = e["model"]
        mod = e.get("modality", "other")
        units = float(e.get("units", 0))
        rate = float(e.get("unit_rate_usd", 0.0))
        batch_rate = float(e.get("batch_unit_rate_usd", rate))
        pub_usd = float(e["public_usd"]) if e.get("public_usd") is not None else round(units * rate, 6)
        batch_usd = float(e["batch_public_usd"]) if e.get("batch_public_usd") is not None else round(units * batch_rate, 6)
        billed_usd = float(e.get("billed_usd", pub_usd))
        kept = bool(e.get("kept", True))

        rec = by_model[model]
        rec["modality"] = mod
        rec["provider"] = e.get("provider", rec["provider"])
        rec["unit_type"] = e.get("unit_type", rec["unit_type"])
        rec["calls"] += 1
        rec["units"] += units
        rec["public_usd"] += pub_usd
        rec["batch_public_usd"] += batch_usd
        rec["billed_usd"] += billed_usd
        if kept:
            rec["kept_calls"] += 1
            rec["kept_units"] += units
            rec["kept_public_usd"] += pub_usd
        else:
            rec["discarded_calls"] += 1
            rec["discarded_units"] += units

        total_public += pub_usd
        total_batch_public += batch_usd
        total_billed += billed_usd
        if kept:
            total_kept_public += pub_usd
        if mod == "video":
            total_video_sec += units
            if kept:
                kept_video_sec += units
        elif mod == "image":
            total_images += int(round(units))

    models_out = {}
    for m, r in by_model.items():
        models_out[m] = {
            **r,
            "units": round(r["units"], 2),
            "kept_units": round(r["kept_units"], 2),
            "discarded_units": round(r["discarded_units"], 2),
            "public_usd": round(r["public_usd"], 4),
            "kept_public_usd": round(r["kept_public_usd"], 4),
            "batch_public_usd": round(r["batch_public_usd"], 4),
            "billed_usd": round(r["billed_usd"], 4),
        }

    return {
        "currency": ledger.get("currency", "USD"),
        "fx_rate_cny": fx,
        "total_calls": len(entries),
        "video_seconds_total": round(total_video_sec, 2),
        "video_seconds_kept": round(kept_video_sec, 2),
        "video_seconds_discarded": round(total_video_sec - kept_video_sec, 2),
        "images_total": total_images,
        "actual_billed_usd": round(total_billed, 4),
        "actual_billed_cny": round(total_billed * fx, 2),
        "public_equiv_usd": round(total_public, 4),
        "public_equiv_cny": round(total_public * fx, 2),
        "kept_only_public_usd": round(total_kept_public, 4),
        "kept_only_public_cny": round(total_kept_public * fx, 2),
        "batch_equiv_usd": round(total_batch_public, 4),
        "batch_equiv_cny": round(total_batch_public * fx, 2),
        "by_model": models_out,
    }


def cmd_estimate(args: argparse.Namespace) -> int:
    v_usd = args.video_sec * args.video_rate
    i_usd = args.images * args.image_rate
    a_usd = args.audio_units * args.audio_rate
    total_usd = v_usd + i_usd + a_usd
    out = {
        "video": {"seconds": args.video_sec, "rate_usd": args.video_rate, "usd": round(v_usd, 4)},
        "image": {"count": args.images, "rate_usd": args.image_rate, "usd": round(i_usd, 4)},
        "audio": {"units": args.audio_units, "rate_usd": args.audio_rate, "usd": round(a_usd, 4)},
        "total_usd": round(total_usd, 4),
        "fx_rate_cny": args.fx,
        "total_cny": round(total_usd * args.fx, 2),
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


def cmd_log(args: argparse.Namespace) -> int:
    path = Path(args.ledger).resolve()
    ledger = load_ledger(path)
    if args.fx is not None:
        ledger["fx_rate_cny"] = args.fx

    pub_usd = round(args.units * args.unit_rate, 6)
    batch_rate = args.batch_rate if args.batch_rate is not None else args.unit_rate
    entry = {
        "timestamp": args.timestamp or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "clip_id": args.clip_id,
        "modality": args.modality,
        "model": args.model,
        "provider": args.provider,
        "units": args.units,
        "unit_type": args.unit_type,
        "unit_rate_usd": args.unit_rate,
        "batch_unit_rate_usd": batch_rate,
        "public_usd": pub_usd,
        "batch_public_usd": round(args.units * batch_rate, 6),
        "billed_usd": args.billed_usd if args.billed_usd is not None else pub_usd,
        "kept": not args.discarded,
        "note": args.note,
    }
    ledger["entries"].append(entry)
    save_ledger(path, ledger)
    print(json.dumps({"logged": entry, "total_entries": len(ledger["entries"])}, indent=2, ensure_ascii=False))
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    path = Path(args.ledger).resolve()
    if not path.exists():
        print(f"Error: ledger not found: {path}", file=sys.stderr)
        return 1
    ledger = load_ledger(path)
    summary = compute_summary(ledger, fx_override=args.fx)

    if args.sync_project:
        proj_path = Path(args.sync_project).resolve()
        proj_data = json.loads(proj_path.read_text(encoding="utf-8"))
        proj_data["cost_summary"] = {
            "ledger": str(path.relative_to(proj_path.parent)) if path.is_relative_to(proj_path.parent) else str(path),
            "total_calls": summary["total_calls"],
            "video_seconds_total": summary["video_seconds_total"],
            "video_seconds_kept": summary["video_seconds_kept"],
            "video_seconds_discarded": summary["video_seconds_discarded"],
            "images_total": summary["images_total"],
            "actual_billed_usd": summary["actual_billed_usd"],
            "public_equiv_usd": summary["public_equiv_usd"],
            "public_equiv_cny": summary["public_equiv_cny"],
            "kept_only_public_usd": summary["kept_only_public_usd"],
            "kept_only_public_cny": summary["kept_only_public_cny"],
            "batch_equiv_usd": summary["batch_equiv_usd"],
            "batch_equiv_cny": summary["batch_equiv_cny"],
            "fx_rate_cny": summary["fx_rate_cny"],
        }
        proj_path.write_text(json.dumps(proj_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.markdown:
        lines = [
            "| Model | Modality | Calls (Kept/Total) | Units | Public Equiv (USD) | Actual Billed (USD) |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for m, r in summary["by_model"].items():
            lines.append(
                f"| `{m}` | {r['modality']} | {r['kept_calls']}/{r['calls']} | {r['units']} {r['unit_type']} | "
                f"${r['public_usd']:.4f} | ${r['billed_usd']:.4f} |"
            )
        lines.append(
            f"\n- **Total Public Equivalent (Real-Time)**: `${summary['public_equiv_usd']:.2f}` (~¥{summary['public_equiv_cny']:.1f} @ {summary['fx_rate_cny']})"
        )
        lines.append(
            f"- **Kept-in-Final-Cut Only**: `${summary['kept_only_public_usd']:.2f}` (~¥{summary['kept_only_public_cny']:.1f})"
        )
        lines.append(
            f"- **Batch API Equivalent**: `${summary['batch_equiv_usd']:.2f}` (~¥{summary['batch_equiv_cny']:.1f})"
        )
        lines.append(
            f"- **Actual Billed (Gateway/Dev)**: `${summary['actual_billed_usd']:.2f}` (~¥{summary['actual_billed_cny']:.1f})"
        )
        print("\n".join(lines))
    else:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Rosie provider-agnostic cost estimator and ledger.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pe = sub.add_parser("estimate", help="Pre-flight cost estimate before running a batch")
    pe.add_argument("--video-sec", type=float, default=0.0)
    pe.add_argument("--video-rate", type=float, default=0.08, help="USD per output video second")
    pe.add_argument("--images", type=int, default=0)
    pe.add_argument("--image-rate", type=float, default=0.10, help="USD per image")
    pe.add_argument("--audio-units", type=float, default=0.0)
    pe.add_argument("--audio-rate", type=float, default=0.0)
    pe.add_argument("--fx", type=float, default=7.25, help="USD->CNY reference exchange rate")
    pe.set_defaults(func=cmd_estimate)

    pl = sub.add_parser("log", help="Append one call record to a project's cost-ledger.json")
    pl.add_argument("ledger", help="Path to design/cost-ledger.json")
    pl.add_argument("--clip-id", default="")
    pl.add_argument("--modality", choices=["video", "image", "audio", "cloud_edit", "other"], required=True)
    pl.add_argument("--model", required=True)
    pl.add_argument("--provider", default="")
    pl.add_argument("--units", type=float, required=True)
    pl.add_argument("--unit-type", default="sec")
    pl.add_argument("--unit-rate", type=float, required=True, help="Public real-time unit rate in USD")
    pl.add_argument("--batch-rate", type=float, default=None, help="Optional batch API unit rate in USD")
    pl.add_argument("--billed-usd", type=float, default=None, help="Actual billed USD (e.g. 0.0 on dev/free tier)")
    pl.add_argument("--discarded", action="store_true", help="Mark as superseded/discarded in later iteration")
    pl.add_argument("--timestamp", default=None)
    pl.add_argument("--note", default="")
    pl.add_argument("--fx", type=float, default=None)
    pl.set_defaults(func=cmd_log)

    ps = sub.add_parser("summary", help="Summarize a project's cost-ledger.json")
    ps.add_argument("ledger", help="Path to design/cost-ledger.json")
    ps.add_argument("--sync-project", default=None, help="Optional path to project.json to update cost_summary")
    ps.add_argument("--fx", type=float, default=None)
    ps.add_argument("--markdown", action="store_true", help="Output a human-readable Markdown summary")
    ps.set_defaults(func=cmd_summary)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
