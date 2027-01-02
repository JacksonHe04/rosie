---
name: rosie
description: No-SaaS, no-harness Video Agent Infra (without any embedded harness loop) for producing end-to-end videos with any agent harness (Codex, Claude Code, Antigravity, Cursor, etc.), any multimodal model API, and FFmpeg. Use when planning, scaffolding, scripting, generating assets/keyframes/clips/audio, decrypting local NCM music tracks to MP3/FLAC, inspecting media, or assembling videos of any format — MV, animation, IP shorts, short drama, promo, or visual essay. 中文触发：做视频、视频制作、视频工作流、MV、动画短片、短剧、分镜、关键帧、图生视频、文生视频、音画拼接、FFmpeg 剪辑、NCM转MP3、NCM解密、网易云音频转换、新建视频项目、rosie。
license: MIT
compatibility: Requires Python 3.10+ and FFmpeg/ffprobe in PATH; optionally binds mediakit-cli (--local) for schema-validated offline editing. Model generation works with any user-configured multimodal API, CLI, MCP server, or local skill.
allowed-tools: Read Write Edit Bash Grep Glob
metadata:
  author: JacksonHe04
  version: "0.11.5"
  updated: "2027-01-02"
  repo: "https://github.com/JacksonHe04/rosie"
  audience: agent
  scope: public
---

# Rosie — Video Agent Infra

Rosie is a **no-SaaS, no-harness** video production infrastructure. It contains **no harness loop**, no proprietary orchestrator, and no locked-in model gateway. The host agent harness provides the reasoning loop, tool execution, and model API access; Rosie provides the filesystem contract, production pipeline, format playbooks, cost gate, and deterministic media scripts.

## Core Principles

1. **Filesystem is state (no ephemeral inline code; strict 3-tier script split)**: Every project lives in a self-contained directory (`projects/<slug>/`) with declarative state (`project.json`), human-readable plans (`design/`), reproducible prompts (`prompts/`), API generation callers (`requests/`), project-specific local assembly/render/post scripts (`scripts/`), local media (`assets/`), and final renders (`output/`). **Never run non-trivial generation, title-card rendering, logo cleanup, or assembly logic as disposable inline `python3 - <<'PY'` shell heredocs** — keep the 3 script tiers cleanly separated:
   - Rosie repo root `scripts/` → cross-project reusable deterministic tools;
   - `projects/<slug>/requests/` → model/API request callers invoking `prompts/*.md`;
   - `projects/<slug>/scripts/` → project-specific local rendering, stitching, grading, and preview scripts.
2. **No harness loop inside Rosie**: Never spin up a nested agent loop or autonomous batch runner. Execute one stage at a time inside the host harness, inspect outputs, and advance state in `project.json`.
3. **Provider-agnostic model calls**: Call whatever multimodal API, CLI, MCP server, or local model skill is available in the current environment (image gen/edit, video T2V/I2V/F2V/R2V, TTS/voice, music, SFX, vision QC). Never hardcode a single vendor into project structure.
4. **Mandatory cost confirmation gate**: Before executing any paid or batch generation request (image, video, audio), present the exact shot IDs, modality, chosen model/provider, count, and estimated scope, and obtain explicit user confirmation.
5. **Deterministic post-production**: Prefer `mediakit-cli --local` (18 schema-validated offline tools over local FFmpeg) for standard edits (trim, concat, mix, mux, fade, speed, volume, overlay, subtitle burn-in, greenscreen keying), and drop down to raw FFmpeg + Python scripts for custom/low-level control (cover frames, `attached_pic`, `loudnorm`, QC contact sheets).
6. **Dynamic model–tool frontier, judged by human taste**: Never treat the split between end-to-end video model generation and deterministic local tools (FFmpeg/Python) as fixed dogma. Both video models and agent models evolve rapidly, so continuously re-test the boundary on real outputs and optimize for **quality × production efficiency**. The ultimate north star is human audience judgment (*"as a real viewer, would I hit Like on this video?"*); capture the director's granular aesthetic, rhythmic, and craft feedback back into Rosie during async model wait windows so the system evolves continuously.

## Skill Layout

```text
rosie/
├── SKILL.md                   # This agent protocol
├── README.md                  # Human guide & npx skills installation
├── LICENSE
├── styles/                    # Self-contained style packages (STYLE.md + style scripts/)
│   ├── README.md              # Style registry & folder contract
│   └── kinetic-noir-archive/  # 4:3 dark bleach-bypass micro-montage + serif bilingual style
│       ├── STYLE.md           # Aesthetic spec, color/cut math, prompt rules & anti-patterns
│       └── scripts/           # optical_engine.py + render_editorial_titles.py (incl. 3:4 A24 poster)
├── references/
│   ├── project-layout.md      # Directory contract, project.json schema, asset naming
│   ├── pipeline.md            # 6-stage video production workflow & stage gates
│   ├── formats.md             # Playbooks for MV, animation, short drama, promo/essay
│   ├── casting-sheets.md      # Two-tier real-person casting sheets, single-base-ref rule & anti-AI-slop prompts
│   ├── reference-ingest.md    # Douyin/reference video ingest & local _satellites/ study archives
│   ├── model-adapters.md      # Provider-agnostic modality interface & upload/queue rules
│   ├── mediakit-local.md      # Bound mediakit-cli --local offline editing capabilities (18 tools)
│   └── ffmpeg-assembly.md     # Normalization, sync, transitions, audio mix, surgical patch & QC
├── scripts/
│   ├── init_project.py        # Scaffold projects/<slug>/ from templates
│   ├── probe_assets.py        # Inspect media files via ffprobe -> structured JSON
│   ├── catalog_assets.py      # Catalog 100+ mixed photos/videos/Live Photos into JSON + 5x5 sheets
│   ├── build_identity_sheet.py # Zero-clipping candidate sheets & Apple Vision neural-matted Base Identity Sheets
│   ├── analyze_audio.py       # Extract full/sub-bass energy timeline & drop/pause timestamps
│   ├── decrypt_ncm.py         # Zero-dep local NCM -> lossless MP3/FLAC decryptor (+ optional --to-mp3)
│   ├── analyze_reference_mv.py # Hardware-accelerated single-pass MV cut/strobe/luma deconstruction
│   ├── ingest_reference.py    # Download/mux Douyin & reference videos into _satellites/<collection>/
│   ├── track_cost.py          # Pre-flight cost estimator & per-project cost ledger (actual vs public equiv)
│   ├── mix_foley.py           # Music-adaptive envelope-following V2A Foley mixer beneath master BGM
│   ├── render_end_slate.py    # Deterministic cinema end-slate renderer (verified fonts + stray-pixel logo trim)
│   └── optical_post.py        # Local ROI serif bilingual subtitles, transparent logo extract & surgical frame patch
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
5. **Video & Audio Generation**: Generate video clips (`assets/clips/`) and dialogue/SFX/music (`assets/audio/`). Respect the cost confirmation gate before every generation batch. For any singing/lip-sync shot (performance or narrative), slice exact timestamped `--ref-audio` segments (`scripts/analyze_audio.py --slice`), keep `*-raw.mp4` + `*-muxed.mp4`, and use async generation wait windows productively to update `cost-ledger.json` or codify newly validated craft lessons back into Rosie. Download remote URLs immediately to local disk.
6. **FFmpeg Assembly, Surgical Patching & Review**: Probe every clip with `scripts/probe_assets.py`, normalize streams, assemble to `output/`, and iterate on weak shots via surgical frame-range patching (`scripts/optical_post.py patch`) instead of full timeline re-renders. Respect user review preference: deliver rendered `.mp4` files directly when the user prefers visual playback over self-extracted QC strips. Lock picture completely before burning final typography/subtitles.

### 3. Attach a Style Preset (Optional)

Browse `styles/README.md` before storyboarding. Each style lives in its own folder (`styles/<style-id>/{STYLE.md, scripts/}`) bundling both the creative playbook and its deterministic post-production scripts. For personal photo-archive MVs or high-velocity dark indie retrospectives, load [styles/kinetic-noir-archive/STYLE.md](styles/kinetic-noir-archive/STYLE.md) and set `project.json -> style.preset = "kinetic-noir-archive"`.

### 4. Inspect media, audio structure, reference pacing, and post-production deterministically

- Probe durations/codecs: `python3 scripts/probe_assets.py projects/<slug>/assets`
- Catalog 50–200+ mixed photos/videos/Live Photos into numbered `5×5` contact sheets (avoid reading 100 individual files):
  ```bash
  python3 scripts/catalog_assets.py projects/<slug>/assets/source \
    --catalog-out projects/<slug>/design/source-catalog.json \
    --sheets-dir projects/<slug>/output/source-sheets
  ```
- Build zero-clipping real-person candidate review sheets & neural-matted Isolated Base Identity Sheets (Layer 1 for Two-Tier Casting Sheets, see [references/casting-sheets.md](references/casting-sheets.md)):
  ```bash
  uv run --with pillow python3 scripts/build_identity_sheet.py candidates raw-photos/ --out projects/<slug>/assets/sheets/candidates.jpg
  uv run --with pillow python3 scripts/build_identity_sheet.py build picked-01.jpg picked-02.jpg ... --out projects/<slug>/assets/sheets/base-identity.jpg --cutouts-dir projects/<slug>/assets/sheets/cutouts
  ```
- Extract audio energy, bass drops/pauses, or slice exact 320k/48kHz MP3 segments for Audio-Driven `--ref-audio` lip-sync:
  ```bash
  python3 scripts/analyze_audio.py projects/<slug>/assets/audio/bgm.mp3
  python3 scripts/analyze_audio.py projects/<slug>/assets/audio/bgm.mp3 --slice 54.25 10.0 --slice-out projects/<slug>/assets/audio/slices/chorus1.mp3
  ```
- Decrypt local NetEase `.ncm` tracks directly into `assets/audio/` (100% offline, zero pip deps, preserves original MP3/FLAC + tags/cover; add `--to-mp3` to transcode lossless FLAC to 320kbps MP3, `--extract-cover` to save cover art, `-r` for folders):
  ```bash
  python3 scripts/decrypt_ncm.py track.ncm -o projects/<slug>/assets/audio
  python3 scripts/decrypt_ncm.py ./ncm-folder -r -o projects/<slug>/assets/audio --to-mp3 --name-from-meta
  ```
- Ingest reference MVs from Douyin (single URL or batch manifest) into Rosie's gitignored `_satellites/mv/` study archive with lossless DASH muxing (`-c copy` + HEVC `hvc1`), structured `meta.json` / `catalog.json` / `README.md`, and parallel Rosie optical analysis (see [references/reference-ingest.md](references/reference-ingest.md)):
  ```bash
  python3 scripts/ingest_reference.py fetch --url "https://www.douyin.com/video/<id>" --slug "01-ref" --archive-dir _satellites/mv --analyze --build-catalog
  python3 scripts/ingest_reference.py catalog --archive-dir _satellites/mv --analyze --jobs 3
  ```
- Deconstruct a reference MV's cut cadence, 25fps micro-strobe bursts, white flashes, black dips, and darkness/contrast profile:
  ```bash
  python3 scripts/analyze_reference_mv.py reference.mp4 --out-dir projects/<slug>/output/ref-analysis
  ```
- Estimate batch cost before spending & maintain a per-project cost ledger (`design/cost-ledger.json` → `project.json -> cost_summary`):
  ```bash
  python3 scripts/track_cost.py estimate --video-sec 120 --video-rate 0.08 --images 4 --image-rate 0.11
  python3 scripts/track_cost.py summary projects/<slug>/design/cost-ledger.json --sync-project projects/<slug>/project.json --markdown
  ```
- Mix V2A Foley SFX adaptively beneath a master BGM track (automatically ducks Foley peaks during quiet/lo-fi vocal breaks without burying footsteps or zippers):
  ```bash
  uv run --with numpy python3 scripts/mix_foley.py --video output/locked.mp4 --bgm assets/audio/bgm.mp3 --foley assets/audio/foley.wav --out output/final-foley.mp4 --report
  ```
- Render a deterministic cinema end-slate (verifies real FreeType fonts — never silently falls back to bitmap default — and auto-trims stray alpha specks above/below transparent logos):
  ```bash
  uv run --with numpy --with pillow python3 scripts/render_end_slate.py --title "Artist — Track" --subtitle "Unofficial Visual Spec" --brand-logo brand.png --tech-logo model-logo.png --out-png output/end-slate.png --out-mp4 output/end-slate.mp4
  ```
- Run local optical post-production (transparent logo cutout, pixel-exact bottom-left equal-scale serif bilingual subtitles, surgical frame-range patching — zero NLE agent paywalls):
  ```bash
  uv run --with numpy --with pillow python3 scripts/optical_post.py extract-logo logo.png logo-alpha.png
  uv run --with numpy --with pillow python3 scripts/optical_post.py subtitle master.mp4 subs.srt final.mp4
  uv run --with numpy --with pillow python3 scripts/optical_post.py patch master.mp4 fix.mp4 out.mp4 --start 85.24 --end 86.00
  ```

## Reference Map

Load only the reference needed for the current stage:

- Reusable style presets (`Kinetic Noir Archive`, etc.) → [styles/README.md](styles/README.md)
- Workspace contract & manifest schema → [references/project-layout.md](references/project-layout.md)
- End-to-end production stages & checklists → [references/pipeline.md](references/pipeline.md)
- Recipes for MV, Animation, Short Drama, Promo → [references/formats.md](references/formats.md)
- Real-person two-tier casting sheets & anti-AI-slop prompting → [references/casting-sheets.md](references/casting-sheets.md)
- Reference video ingest (Douyin lossless DASH + `_satellites/` archives) → [references/reference-ingest.md](references/reference-ingest.md)
- Calling any image/video/audio model API cleanly → [references/model-adapters.md](references/model-adapters.md)
- Offline structured editing via `mediakit-cli --local` (18 tools) → [references/mediakit-local.md](references/mediakit-local.md)
- Raw FFmpeg normalization, assembly, cover frames, audio mix & QC → [references/ffmpeg-assembly.md](references/ffmpeg-assembly.md)
