# MediaKit Local Capabilities (`mediakit-cli --local`)

Rosie binds `@volcengine/mediakit-cli` in **Local mode (`--local`)** as a structured, schema-validated front-end over local `ffmpeg` / `ffprobe`. Local mode runs **100% offline with zero SaaS dependency and zero API key** — preserving Rosie's no-SaaS, no-harness design while eliminating fragile hand-written `ffmpeg -filter_complex` commands for common edits.

## Setup & Prerequisites

Install the CLI (and its companion skills if desired) and default to `local-first`:

```bash
npx @volcengine/mediakit-cli install -y
mediakit-cli init --mode local-first --yes
mediakit-cli doctor
```

- **macOS full subtitle/font support**: Homebrew's stripped `ffmpeg` formula omits `libass`/`freetype`/`fontconfig`/`harfbuzz`. Install `ffmpeg-full` so `add-subtitle-to-video` works locally:
  ```bash
  brew install ffmpeg-full
  brew unlink ffmpeg && brew link --force --overwrite ffmpeg-full
  ```

## Invocation Rules

1. Always pass `--local` (or ensure `mode: local-first` in `mediakit-cli config show`) so standard edits never fall back to paid Cloud APIs unexpectedly.
2. Always pass `--output-path <project-output-file-or-dir>` so outputs land inside `projects/<slug>/assets/` or `projects/<slug>/output/` instead of a global temp directory.
3. Inject `MEDIAKIT_SURFACE=skill` and `MEDIAKIT_RUNTIME=<harness>` (e.g. `codex`, `claude-code`, `antigravity`, `cursor`, `unknown`) when running real commands.
4. Check `mediakit-cli --local <domain> <tool> --help` or `--schema` before composing flags; Local mode rejects unsupported Cloud-only flags explicitly rather than ignoring them silently.

Example:

```bash
MEDIAKIT_SURFACE=skill MEDIAKIT_RUNTIME=unknown \
  mediakit-cli --local editing concat-video \
  --video-urls projects/demo/assets/clips/S01.mp4,projects/demo/assets/clips/S02.mp4 \
  --output-path projects/demo/output/rough-cut.mp4
```

## Bound Local Capabilities (18 Tools, Offline)

### Metadata Probing (2)
| Domain | Tool | Purpose |
| --- | --- | --- |
| `video` | `probe-video-metadata` | Standardized video stream/container metadata |
| `audio` | `probe-audio-metadata` | Standardized audio stream/container metadata |

### Video & Audio Editing (15)
| Domain | Tool | Purpose |
| --- | --- | --- |
| `editing` | `trim-video` | Trim video by start/end timestamps |
| `editing` | `trim-audio` | Trim audio by start/end timestamps |
| `editing` | `concat-video` | Concatenate video clips in order (supports transitions) |
| `editing` | `concat-audio` | Concatenate audio clips sequentially |
| `editing` | `adjust-video-speed` | Speed up or slow down video |
| `editing` | `adjust-audio-speed` | Speed up or slow down audio |
| `editing` | `adjust-video-volume` | Adjust video track volume or mute |
| `editing` | `extract-audio` | Extract standalone audio track from video |
| `editing` | `fade-audio` | Fade in / fade out standalone audio |
| `editing` | `fade-video-audio` | Fade in / fade out a video's audio track |
| `editing` | `flip-video` | Horizontal or vertical mirror flip |
| `editing` | `mix-audio` | Mix multiple simultaneous audio tracks (BGM + VO + SFX) |
| `editing` | `mux-audio-video` | Mux audio and video streams (keep/replace audio, align lengths) |
| `editing` | `add-image-to-video` | Overlay an image (logo, badge, graphic) onto video |
| `editing` | `add-subtitle-to-video` | Burn subtitle files or structured text into video |

### Compositing / Keying (1)
| Domain | Tool | Purpose |
| --- | --- | --- |
| `video` | `matte-greenscreen-video` | Chroma-key greenscreen or solid-color background locally |

## Practical Notes & Pitfalls (Field-Tested)

- **`trim-audio` outputs AAC**: In `--local` mode, `mediakit-cli --local editing trim-audio` encodes output as AAC. Always pass an `.m4a` (not `.mp3`) path to `--output-path`, otherwise FFmpeg fails writing AAC into an MP3 container.
- **Surgical watermark erasure (optional Cloud)**: When a real source photo has a corner watermark that cannot be cropped away cleanly, `mediakit-cli --cloud image erase-image --standard-scene selected_area_erase --selected-area '{"top_left_x":...}'` removes it cleanly (pre-scale inputs to ≤ `2560×1440` and ≤ `10 MB` first; requires `MEDIAKIT_API_KEY` and user confirmation).

## When to Drop Down to Raw FFmpeg

Use raw `ffmpeg` ([ffmpeg-assembly.md](ffmpeg-assembly.md)) instead of `mediakit-cli --local` when you need low-level control that local templates do not expose:

- Prepending a 1-frame cover at Frame 0 + embedding MP4 `attached_pic` metadata
- Stream normalization across mismatched fps/SAR/pixel formats before concat
- Exact end-frame freeze (`tpad=stop_mode=clone`)
- Broadcast/web loudness normalization (`loudnorm=I=-14`) and sidechain ducking
- Contact-sheet QC frame grids (`tile=5x6`) and exact frame-index inspection (`select=eq(n\,...)`)
