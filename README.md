# Rosie

**No-SaaS, No-Harness Video Agent Infra.**

Rosie is a lightweight, file-based video production infrastructure designed to be loaded as a standard [Agent Skill](https://agentskills.io) by **any** agent harness — Codex, Claude Code, Antigravity, Cursor, or your own CLI agent.

Rosie intentionally ships **no SaaS backend** and **no harness loop**. Your agent harness brings the reasoning loop, tool execution, and whichever multimodal model APIs you prefer. Rosie brings the video production operating system: workspace conventions, declarative shot manifests, format playbooks, a provider-agnostic model adapter contract, and deterministic FFmpeg tooling.

## Install as a Skill

Install directly from GitHub into `~/.agents/skills` (and link to detected harnesses) via `npx skills`:

```bash
# Interactive global install into ~/.agents/skills
npx skills add JacksonHe04/rosie -g

# Non-interactive install for all harnesses (Codex, Claude Code, Antigravity, Cursor, ...)
npx skills add JacksonHe04/rosie -g -a '*' -y

# Inspect without installing
npx skills add JacksonHe04/rosie --list
```

## Why No-SaaS & No-Harness?

- **Zero lock-in**: Projects are plain Markdown, JSON, shell/Python scripts, and local media files on disk.
- **No embedded harness loop**: Does not compete with your coding agent's loop, memory, or subagent model. Works identically across Codex, Claude Code, Antigravity, and future harnesses.
- **Bring any model API**: Use any image, video, TTS, music, SFX, or vision model — via REST/Queue APIs, CLIs, MCP servers, or another installed skill.
- **Multi-format & style-package ready**: Built for **MV**, **animation / IP shorts**, **short drama**, and **promos / visual essays**, with self-contained style packages under `styles/<style-id>/` (`STYLE.md` + `scripts/`, starting with [`kinetic-noir-archive`](styles/kinetic-noir-archive/STYLE.md)).
- **Deterministic assembly & optical post**: Binds `mediakit-cli --local` (18 offline, schema-validated editing tools with zero API key) alongside raw `ffmpeg`/`ffprobe` and Python optical scripts for exact timing, cover frames, alternating split-light boundaries, surgical frame-range patching, and pixel-exact bilingual serif subtitles without NLE agent credit paywalls.

## Repository Structure

```text
rosie/
├── SKILL.md                   # Agent-facing protocol (entrypoint for any harness)
├── README.md                  # This file
├── LICENSE                    # MIT
├── .env.example               # Optional provider-agnostic API key placeholders
├── styles/                    # Self-contained style packages (STYLE.md + scripts/)
│   ├── README.md              # Style registry & folder contract
│   └── kinetic-noir-archive/  # 4:3 dark bleach-bypass micro-montage + serif bilingual style
│       ├── STYLE.md           # Aesthetic spec, color/cut math & prompt rules
│       └── scripts/           # optical_engine.py + render_editorial_titles.py (incl. 3:4 A24 poster)
├── references/                # On-demand production playbooks
│   ├── project-layout.md      # Directory contract, project.json schema, naming
│   ├── pipeline.md            # 6-stage video production pipeline & stage gates
│   ├── formats.md             # Recipes for MV, animation, short drama, promo
│   ├── casting-sheets.md      # Two-tier real-person casting sheets & anti-AI-slop 35mm prompting
│   ├── reference-ingest.md    # Douyin/reference video ingest & local _satellites/ study archives
│   ├── model-adapters.md      # Provider-agnostic modality contract & cost gate
│   ├── mediakit-local.md      # Bound mediakit-cli --local offline editing tools (18 tools)
│   └── ffmpeg-assembly.md     # Normalization, sync, audio mix, transitions, patch & QC
├── scripts/                   # Deterministic Python scripts (stdlib + optional uv numpy/pillow)
│   ├── init_project.py        # Scaffold a new project under projects/<slug>/
│   ├── probe_assets.py        # Inspect media metadata via ffprobe as JSON
│   ├── catalog_assets.py      # Index 100+ photos/videos/Live Photos into 5x5 contact sheets
│   ├── build_identity_sheet.py # Zero-clipping candidate sheets & neural-matted Base Identity Sheets
│   ├── analyze_audio.py       # Detect sub-bass drops, pauses & energy envelope for MVs
│   ├── decrypt_ncm.py         # Zero-dep local NCM -> lossless MP3/FLAC decryptor (+ optional --to-mp3)
│   ├── analyze_reference_mv.py # Hardware-accelerated single-pass MV cut/strobe/luma deconstruction
│   ├── ingest_reference.py    # Download/mux Douyin & reference videos into _satellites/<collection>/
│   ├── track_cost.py          # Pre-flight cost estimator & per-project actual/public cost ledger
│   ├── mix_foley.py           # Music-adaptive envelope-following V2A Foley mixer beneath master BGM
│   ├── render_end_slate.py    # Deterministic cinema end-slate renderer (verified fonts + logo artifact trim)
│   └── optical_post.py        # Local ROI serif bilingual subtitles, logo cutout & surgical patch
├── assets/
│   └── templates/
│       ├── project.json       # Declarative project manifest template
│       └── storyboard.md      # Storyboard & shotlist template
├── projects/                  # (gitignored) Your local video projects
└── _satellites/               # (gitignored) Local reference study archives (e.g. _satellites/mv/)
```

## Quickstart

### Prerequisites

- Python 3.10+
- `ffmpeg` and `ffprobe` available in `PATH` (on macOS, install `brew install ffmpeg-full` for full `libass`/`freetype` subtitle burning support)
- *(Recommended, offline)* `@volcengine/mediakit-cli` in **local-first** mode (no account or API key required for the 18 local tools):
  ```bash
  npx @volcengine/mediakit-cli install -y
  mediakit-cli init --mode local-first --yes
  mediakit-cli doctor
  ```
- Access to any multimodal model API / CLI / skill for image, video, and audio generation

### Scaffold a project

```bash
# MV project (16:9, 24fps)
python3 scripts/init_project.py my-mv --format mv --aspect 16:9 --fps 24 --title "My MV"

# Animation / IP short
python3 scripts/init_project.py ep01-pilot --format animation --aspect 16:9 --fps 24 --title "EP01 Pilot"

# Vertical short drama (9:16)
python3 scripts/init_project.py drama-01 --format short-drama --aspect 9:16 --fps 24 --title "Episode 1"
```

### Probe local assets

```bash
python3 scripts/probe_assets.py projects/my-mv/assets
```

### Work with any Agent Harness

Once installed via `npx skills add JacksonHe04/rosie -g`, prompt your agent directly:

> "Use the `rosie` skill to plan and scaffold a 60s animation short under `projects/my-short`, build character sheets first, and assemble the final cut with FFmpeg."

## Local Workspace Privacy

By default, `.gitignore` excludes `/projects/`, `/_satellites/`, `/AGENTS.md`, `/.agents/`, `/.claude/`, `.env*` (except `.env.example`), and media binaries (`*.png`, `*.jpg`, `*.mp4`, `*.mp3`, `*.lrc`, etc.). Keep your private project briefs, personal reference archives (`_satellites/mv/`), personal photos, and local provider routing in your local workspace while sharing improvements to the core infra cleanly.

## License

MIT — see [LICENSE](LICENSE).
