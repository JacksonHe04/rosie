# Rosie Styles Registry

A **Style** in Rosie is a self-contained **style package directory** under `styles/<style-id>/` — containing both the creative/technical playbook (`STYLE.md`) and the executable scripts (`scripts/`) that actually realize its visual, rhythmic, lighting, and typographic signature.

Prose alone cannot reproduce frame-accurate micro-montage, alternating optical light boundaries, beat-synced A-B-A punches, or pixel-exact typography; bundling deterministic scripts directly inside each style folder makes any style genuinely reproducible across agent harnesses.

## Style Folder Contract

```text
styles/
├── README.md
└── <style-id>/
    ├── STYLE.md          # Aesthetic spec, color/cut math, prompt rules, anti-patterns & CLI usage
    ├── scripts/          # Style-specific deterministic Python / FFmpeg engines
    └── assets/           # (Optional) tiny reusable templates/LUTs (keep repo binary-light)
```

## Available Styles

| Style ID | Folder | Best For | Bundled Scripts |
| --- | --- | --- | --- |
| `kinetic-noir-archive` | [`styles/kinetic-noir-archive/`](kinetic-noir-archive/STYLE.md) | Personal photo-archive MVs, year-end recaps, indie/trap/rage MVs, nocturnal visual essays | `scripts/optical_engine.py` (JSON-EDL optical lighting, alternating split-light, A-B-A punch, whip-blur, step-printing), `scripts/render_editorial_titles.py` (frame-0 cover + chapter stamps) |

## How to Attach a Style to a Project

1. Read `styles/<style-id>/STYLE.md` before storyboarding or writing generation prompts.
2. Record `"preset": "<style-id>"` inside `projects/<slug>/project.json -> style`.
3. Generate base clips following the style's prompt rules, then run the style's bundled `scripts/` directly against your project's clips, audio, and EDL.

## Adding a New Style

Create `styles/<kebab-case-id>/{STYLE.md, scripts/}` after validating the look on at least one completed real production. Keep every script 100% project-agnostic (CLI args / JSON config, zero hardcoded personal paths or private assets).
