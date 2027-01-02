#!/usr/bin/env python3
"""Scaffold a new Rosie video project workspace under projects/<slug>/."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ASPECT_RESOLUTIONS = {
    "16:9": "1920x1080",
    "9:16": "1080x1920",
    "1:1": "1080x1080",
    "4:3": "1440x1080",
    "2.39:1": "1920x804",
}

FORMAT_DEFAULTS = {
    "mv": {"audio_mode": "bgm_only", "subtitles": False, "fps": 24},
    "animation": {"audio_mode": "dialogue_and_score", "subtitles": False, "fps": 24},
    "short-drama": {"audio_mode": "dialogue_and_score", "subtitles": True, "fps": 30},
    "general": {"audio_mode": "dialogue_and_score", "subtitles": False, "fps": 24},
}

PROJECT_DIRS = [
    "design",
    "prompts",
    "requests",
    "scripts",
    "assets/source",
    "assets/sheets",
    "assets/keyframes",
    "assets/clips",
    "assets/audio",
    "output",
]


def validate_slug(slug: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", slug):
        raise ValueError(
            f"Invalid slug '{slug}': use lowercase letters, digits, and hyphens (1-64 chars)."
        )
    return slug


def main() -> int:
    parser = argparse.ArgumentParser(description="Scaffold a Rosie video project.")
    parser.add_argument("slug", help="Project directory slug (e.g. 261229-pilot-ep01)")
    parser.add_argument(
        "--format",
        dest="fmt",
        choices=sorted(FORMAT_DEFAULTS.keys()),
        default="general",
        help="Video format preset (default: general)",
    )
    parser.add_argument(
        "--aspect",
        default=None,
        help="Aspect ratio (e.g. 16:9, 9:16, 1:1). Defaults to 9:16 for short-drama, 16:9 otherwise.",
    )
    parser.add_argument("--fps", type=int, default=None, help="Target frame rate")
    parser.add_argument("--duration", type=int, default=60, help="Target duration in seconds")
    parser.add_argument("--title", default=None, help="Human-readable project title")
    parser.add_argument(
        "--root",
        default=".",
        help="Workspace root where projects/<slug>/ will be created (default: current directory)",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite existing manifest/storyboard")
    args = parser.parse_args()

    try:
        slug = validate_slug(args.slug)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    preset = FORMAT_DEFAULTS[args.fmt]
    aspect = args.aspect or ("9:16" if args.fmt == "short-drama" else "16:9")
    resolution = ASPECT_RESOLUTIONS.get(aspect, "1920x1080")
    fps = args.fps or preset["fps"]
    title = args.title or slug.replace("-", " ").title()
    today = dt.date.today().isoformat()

    skill_root = Path(__file__).resolve().parent.parent
    template_dir = skill_root / "assets" / "templates"
    project_dir = Path(args.root).resolve() / "projects" / slug

    if project_dir.exists() and not args.force:
        print(f"Error: Project already exists at {project_dir} (use --force to overwrite templates).", file=sys.stderr)
        return 1

    for rel in PROJECT_DIRS:
        (project_dir / rel).mkdir(parents=True, exist_ok=True)

    manifest = json.loads((template_dir / "project.json").read_text(encoding="utf-8"))
    manifest["slug"] = slug
    manifest["title"] = title
    manifest["format"] = args.fmt
    manifest["created_at"] = today
    manifest["spec"]["aspect_ratio"] = aspect
    manifest["spec"]["resolution"] = resolution
    manifest["spec"]["fps"] = fps
    manifest["spec"]["target_duration_sec"] = args.duration
    manifest["spec"]["audio_mode"] = preset["audio_mode"]
    manifest["spec"]["subtitles"] = preset["subtitles"]

    (project_dir / "project.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    storyboard = (template_dir / "storyboard.md").read_text(encoding="utf-8")
    storyboard = (
        storyboard.replace("{{TITLE}}", title)
        .replace("{{FORMAT}}", args.fmt)
        .replace("{{ASPECT}}", aspect)
        .replace("{{FPS}}", str(fps))
        .replace("{{DATE}}", today)
    )
    (project_dir / "design" / "storyboard.md").write_text(storyboard, encoding="utf-8")

    print(
        json.dumps(
            {
                "created": str(project_dir),
                "manifest": str(project_dir / "project.json"),
                "storyboard": str(project_dir / "design" / "storyboard.md"),
                "format": args.fmt,
                "aspect_ratio": aspect,
                "resolution": resolution,
                "fps": fps,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
