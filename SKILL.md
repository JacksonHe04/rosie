---
name: rosie
description: No-SaaS, no-harness Video Agent Infra (without any embedded harness loop) for producing end-to-end videos with any agent harness (Codex, Claude Code, Antigravity, Cursor, etc.), any multimodal model API, and FFmpeg. Use when planning, scaffolding, scripting, generating assets/keyframes/clips/audio, inspecting media, or assembling videos of any format — MV, animation, IP shorts, short drama, promo, or visual essay. 中文触发：做视频、视频制作、视频工作流、MV、动画短片、短剧、分镜、关键帧、图生视频、文生视频、音画拼接、FFmpeg 剪辑、新建视频项目、rosie。
license: MIT
compatibility: Requires Python 3.10+ and FFmpeg/ffprobe in PATH; optionally binds mediakit-cli (--local) for schema-validated offline editing. Model generation works with any user-configured multimodal API, CLI, MCP server, or local skill.
allowed-tools: Read Write Edit Bash Grep Glob
metadata:
  author: JacksonHe04
  version: "0.3.0"
  updated: "2026-12-31"
  repo: "https://github.com/JacksonHe04/rosie"
  audience: agent
  scope: public
---

# Rosie — Video Agent Infra

Rosie is a **no-SaaS, no-harness** video production infrastructure. It contains **no harness loop**, no proprietary orchestrator, and no locked-in model gateway. The host agent harness provides the reasoning loop, tool execution, and model API access; Rosie provides the filesystem contract, production pipeline, format playbooks, cost gate, and deterministic media scripts.

## Core Principles

1. **Filesystem is state**: Every project lives in a self-contained directory (`projects/<slug>/`) with declarative state (`project.json`), human-readable plans (`design/`), reproducible prompts (`prompts/`), executable request scripts (`requests/`), local media (`assets/`), and final renders (`output/`).
2. **No harness loop inside Rosie**: Never spin up a nested agent loop or autonomous batch runner. Execute one stage at a time inside the host harness, inspect outputs, and advance state in `project.json`.
3. **Provider-agnostic model calls**: Call whatever multimodal API, CLI, MCP server, or local model skill is available in the current environment (image gen/edit, video T2V/I2V/F2V/R2V, TTS/voice, music, SFX, vision QC). Never hardcode a single vendor into project structure.
4. **Mandatory cost confirmation gate**: Before executing any paid or batch generation request (image, video, audio), present the exact shot IDs, modality, chosen model/provider, count, and estimated scope, and obtain explicit user confirmation.
5. **Deterministic post-production**: Prefer `mediakit-cli --local` (18 schema-validated offline tools over local FFmpeg) for standard edits (trim, concat, mix, mux, fade, speed, volume, overlay, subtitle burn-in, greenscreen keying), and drop down to raw FFmpeg + Python scripts for custom/low-level control (cover frames, `attached_pic`, `loudnorm`, QC contact sheets).

## Skill Layout

```text
rosie/
├── SKILL.md                   # This agent protocol
├── README.md                  # Human guide & npx skills installation
├── LICENSE
├── references/
│   ├── project-layout.md      # Directory contract, project.json schema, asset naming
│   ├── pipeline.md            # 6-stage video production workflow & stage gates
│   ├── formats.md             # Playbooks for MV, animation, short drama, promo/essay
│   ├── model-adapters.md      # Provider-agnostic modality interface & upload/queue rules
│   ├── mediakit-local.md      # Bound mediakit-cli --local offline editing capabilities (18 tools)
│   └── ffmpeg-assembly.md     # Normalization, sync, transitions, audio mix & QC strips
├── scripts/
│   ├── init_project.py        # Scaffold projects/<slug>/ from templates
│   ├── probe_assets.py        # Inspect media files via ffprobe -> structured JSON
│   ├── catalog_assets.py      # Catalog 100+ mixed photos/videos into JSON + 5x5 contact sheets
│   ├── analyze_audio.py       # Extract full/sub-bass energy timeline & drop/pause timestamps
│   └── analyze_reference_mv.py # Deconstruct reference MV cut cadence, luma/sat & timeline sheets
└── assets/
    └── templates/
        ├── project.json       # Declarative project manifest template
        └── storyboard.md      # Storyboard & shotlist template
```

## Quick Workflow

### 1. Scaffold or open a project

Run `scripts/init_project.py` to create a new project workspace (defaults to `./projects/<slug>` in the current working directory):

```bash
python3 scripts/init_project.py <slug> \
  --format mv|animation|short-drama|general \
  --aspect 16:9 \
  --fps 24 \
  --title "Project Title"
```

When resuming an existing project, read `projects/<slug>/project.json` and `projects/<slug>/design/storyboard.md` first, then run `scripts/probe_assets.py` to see what media already exists on disk.

### 2. Follow the 6-stage pipeline

Read [references/pipeline.md](references/pipeline.md) for full stage details and [references/formats.md](references/formats.md) for format-specific rules:

1. **Brief & Constraints**: Lock format, duration, aspect ratio, fps, visual style, audio strategy, and source assets.
2. **Storyboard & Shotlist**: Write `design/storyboard.md` and populate `shots[]` in `project.json` with explicit timing, subjects, and transitions.
3. **Identity & Style Anchors**: Create reusable character turnarounds / reference sheets and style frames in `assets/sheets/` before generating scene shots.
4. **Keyframes**: Generate or normalize scene keyframes into `assets/keyframes/` using anchor sheets for visual consistency. Write one prompt file per shot in `prompts/`.
5. **Video & Audio Generation**: Generate video clips (`assets/clips/`) and dialogue/SFX/music (`assets/audio/`). Respect the cost confirmation gate before every generation batch. Download remote URLs immediately to local disk.
6. **FFmpeg Assembly & QC**: Probe every clip with `scripts/probe_assets.py`, normalize streams, assemble to `output/`, extract contact-sheet QC frames for inspection, and iterate on weak shots.

### 3. Inspect media, audio structure, and reference pacing deterministically

- Probe durations/codecs: `python3 scripts/probe_assets.py projects/<slug>/assets`
- Catalog 50–200+ mixed photos/videos into numbered `5×5` contact sheets (avoid reading 100 individual files):
  ```bash
  python3 scripts/catalog_assets.py projects/<slug>/assets/source \
    --catalog-out projects/<slug>/design/source-catalog.json \
    --sheets-dir projects/<slug>/output/source-sheets
  ```
- Extract audio energy & bass drops/pauses for MV timing:
  ```bash
  python3 scripts/analyze_audio.py projects/<slug>/assets/audio/bgm.mp3
  ```
- Deconstruct a reference MV's cut frequency, darkness/saturation, and visual rhythm:
  ```bash
  python3 scripts/analyze_reference_mv.py reference.mp4 --out-dir projects/<slug>/output/ref-analysis
  ```

## Reference Map

Load only the reference needed for the current stage:

- Workspace contract & manifest schema → [references/project-layout.md](references/project-layout.md)
- End-to-end production stages & checklists → [references/pipeline.md](references/pipeline.md)
- Recipes for MV, Animation, Short Drama, Promo → [references/formats.md](references/formats.md)
- Calling any image/video/audio model API cleanly → [references/model-adapters.md](references/model-adapters.md)
- Offline structured editing via `mediakit-cli --local` (18 tools) → [references/mediakit-local.md](references/mediakit-local.md)
- Raw FFmpeg normalization, assembly, cover frames, audio mix & QC → [references/ffmpeg-assembly.md](references/ffmpeg-assembly.md)
