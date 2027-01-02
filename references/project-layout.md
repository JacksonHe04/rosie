# Project Layout & Manifest Contract

Every video project lives in a self-contained folder under `projects/<slug>/` (gitignored by default so personal photos, scripts, and large media never leak into Git).

## Directory Structure

```text
projects/<slug>/
├── project.json          # Single source of truth for spec, cast, tracks, and shots
├── design/
│   ├── storyboard.md     # Acts, beat sheet, shotlist, transitions
│   ├── cost-ledger.json  # Per-call API spend ledger (actual billed vs public equiv, kept vs discarded)
│   └── notes.md          # Optional creative brief, lyrics/script, review logs
├── prompts/              # One Markdown file per generation unit (reproducible prompts)
│   ├── sheet-<id>.md
│   ├── S01-keyframe.md
│   └── S01-video.md
├── requests/             # API/model generation request scripts calling `prompts/*.md`
├── scripts/              # Project-specific local assembly, end-slate, grade, and preview scripts
├── assets/
│   ├── source/           # Raw user-provided photos, clips, lyrics, brand files
│   ├── sheets/           # Character turnarounds, prop/location reference sheets
│   ├── keyframes/        # Generated or edited scene keyframes (first/mid/last frames)
│   ├── clips/            # Generated or trimmed video clips (S01.mp4, S02.mp4, ...)
│   └── audio/            # BGM, TTS dialogue lines, voice clones, SFX stems
└── output/               # Assembled cuts, QC contact sheets, final master renders
```

## Naming Conventions

- **Project slug**: `YYMMDD-<short-slug>` or `<series>-<ep>` (lowercase ASCII, digits, hyphens).
- **Shot IDs**: Zero-padded `S01`, `S02`, ... (or `C01`, `C02` for multi-shot clips). Keep IDs stable across `project.json`, `storyboard.md`, `prompts/`, `keyframes/`, and `clips/`.
- **ASCII filenames for API uploads**: Avoid spaces and non-ASCII characters in filenames passed to remote upload APIs (many HTTP/multipart SDKs fail on non-ASCII filenames). Keep canonical asset paths ASCII (`s01-kf-start.png`, `char-hero-sheet.png`).
- **Takes / iterations**: Suffix retries with `-v1`, `-v2` (e.g., `S04-v2.mp4`) and record the selected path in `project.json` rather than overwriting previous takes prematurely.

## `project.json` Shot Schema

Each entry in `shots[]` tracks one reproducible shot or multi-shot clip:

```json
{
  "id": "S01",
  "act": "act-1",
  "duration_sec": 6,
  "mode": "f2v",
  "prompt_file": "prompts/S01-video.md",
  "references": {
    "sheets": ["assets/sheets/hero-sheet.png"],
    "keyframes": ["assets/keyframes/S01-start.png", "assets/keyframes/S01-end.png"],
    "videos": [],
    "audio": []
  },
  "audio": {
    "generate_native_audio": false,
    "dialogue_lines": []
  },
  "transition_out": "cut",
  "selected_clip": "assets/clips/S01-v1.mp4",
  "status": "planned"
}
```

Valid `status` values: `planned` → `keyframes_ready` → `clip_ready` → `approved` (or `needs_retry`).
