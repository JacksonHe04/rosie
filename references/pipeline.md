# 6-Stage Video Production Pipeline

Execute stages sequentially inside the host agent harness. Do not build an autonomous batch loop; verify each stage's outputs before spending budget on the next.

## Stage 1 — Brief & Technical Spec

Lock these decisions in `project.json` before writing shots:

- **Format**: `mv`, `animation`, `short-drama`, or `general` (see [formats.md](formats.md)).
- **Target canvas**: `aspect_ratio` (`16:9`, `9:16`, `1:1`, `2.39:1`), `resolution`, `fps` (default `24` for filmic/animation, `30` for snappy vertical short drama).
- **Duration & pacing**: Exact runtime or song/script length. If a master BGM track exists, run `scripts/probe_assets.py` immediately to get exact duration in seconds.
- **Audio strategy**:
  - `bgm_only`: generate clips muted, lay master BGM in FFmpeg.
  - `dialogue_and_score`: generate TTS/dialogue stems first (so dialogue timing drives shot duration), then mix with underscore and SFX.
  - `native_plus_mix`: keep model-generated ambience/SFX/dialogue where reliable, normalize loudness in FFmpeg.

## Stage 2 — Storyboard & Shotlist

1. Draft `design/storyboard.md` with acts/beats and a complete shot table.
2. Mirror the shot table into `project.json` (`shots[]`).
3. Prefer **event-driven prompts** (what visibly happens from start to end of the shot) over static camera zooms or slideshow descriptions.
4. Keep individual shot durations within the target video model's sweet spot (typically 4–10s per shot, or 8–15s for multi-keyframe multishot clips).

## Stage 3 — Identity & Style Anchors

Never jump straight to video generation when recurring characters, props, or worlds matter.

1. Generate one **character sheet** per recurring subject into `assets/sheets/` (front + 3/4 or side view, neutral lighting, clean plain background, consistent wardrobe).
2. Optionally generate 1–2 **style/location anchor frames** to lock palette, texture, and lighting.
3. Review sheets visually (via the host harness's image reading capability) and lock them before Stage 4.

## Stage 4 — Keyframes

1. Write one prompt file per keyframe in `prompts/` (e.g., `S01-kf-start.md`).
2. Generate scene keyframes into `assets/keyframes/` referencing the locked character/style sheets.
3. For real-photo or vertical-to-horizontal adaptation, instruct natural scene outpainting matching lighting/perspective — never blurred pillarboxes.
4. Visually verify every keyframe for identity drift, framing, aspect ratio, and visual artifacts before moving to video.

## Stage 5 — Video & Audio Generation

1. **Cost confirmation gate**: List the exact shots, modality, provider/model, clip durations, and count, and wait for user approval before executing requests.
2. Write reproducible prompts (`prompts/S01-video.md`) and optional request scripts (`requests/`).
3. Download returned media URLs to `assets/clips/` and `assets/audio/` immediately — hosted provider URLs expire.
4. Keep failed/rejected takes (`-v1`, `-v2`) until the approved take is verified and recorded in `selected_clip`.

## Stage 6 — FFmpeg Assembly & QC

1. Run `python3 scripts/probe_assets.py projects/<slug>/assets` to verify actual durations, resolutions, fps, and audio streams.
2. Normalize all selected clips to identical resolution, fps, SAR, pixel format (`yuv420p`), and audio layout before concatenating (see [ffmpeg-assembly.md](ffmpeg-assembly.md)).
3. Assemble rough cut to `output/<slug>-rough.mp4`.
4. **Review efficiently**: In interactive sessions, deliver the muxed playable cut directly to the user for human visual review (fastest and highest-signal). Reserve automated contact-sheet frame extraction (`output/qc-strip.png`) for unattended batch QA or when debugging specific frame defects.
5. Regenerate only the failing shots, re-assemble `output/<slug>-final.mp4`, and update `project.json`.
