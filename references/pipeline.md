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

- **Animation / IP characters**: Generate one **character turnaround sheet** per recurring subject into `assets/sheets/` (front / 3/4 / side / expression cues, neutral lighting, clean plain background, consistent wardrobe).
- **Real people / commercial MV artists**: Follow [casting-sheets.md](casting-sheets.md) using the **Two-Tier Casting Sheet System**:
  1. **Layer 1 (Isolated Base Identity Sheet)**: Build a numbered zero-clipping candidate contact sheet via `scripts/build_identity_sheet.py candidates`, let the user select 8–12 unobstructed angles (incl. full-body proportions), then run `scripts/build_identity_sheet.py build` for native neural person matting onto uniform neutral studio grey (`#383A3F`).
  2. **Layer 2 (Multi-Look Casting Sheets)**: Generate 6–8 reusable `2×2` Look Sheets (front CU / upright medium / 3/4 profile / head-to-toe full body) passing **only** the unified Layer-1 Base Identity Sheet and following the Anti-AI-Slop 35mm prompting table. Lock human-approved sheets into `assets/sheets/approved/` and record them in `project.json`.
- Optionally generate 1–2 **style/location anchor frames** to lock palette, texture, and lighting.
- Review sheets visually and obtain human approval before Stage 4/5.

## Stage 4 — Keyframes

1. Write one prompt file per keyframe in `prompts/` (e.g., `S01-kf-start.md`).
2. Generate scene keyframes into `assets/keyframes/` referencing the locked character/style sheets.
3. For real-photo or vertical-to-horizontal adaptation, instruct natural scene outpainting matching lighting/perspective — never blurred pillarboxes.
4. Visually verify every keyframe for identity drift, framing, aspect ratio, and visual artifacts before moving to video.

## Stage 5 — Video & Audio Generation

1. **Cost confirmation gate**: List the exact shots, modality, provider/model, clip durations, and count, and wait for user approval before executing requests.
2. Write reproducible prompts (`prompts/S01-video.md`) and save executable request runner scripts into `requests/` (reading from `prompts/`) before calling any generation API — never rely on ephemeral inline heredocs that leave `requests/` empty.
3. For Audio-Driven singing/lip-sync shots, slice exact timestamp-matched `.mp3` reference segments (`scripts/analyze_audio.py --slice`), pass them as `--ref-audio`, and save both `*-raw.mp4` (to audit native audio preservation) and `*-muxed.mp4` (master BGM swapped cleanly via FFmpeg).
4. **Use async wait windows productively**: While remote Stage 3–5 generation batches execute asynchronously (`2–6 min`), do not sit idle — update `design/cost-ledger.json`, refine upcoming shot prompts, or distill newly validated craft lessons back into Rosie.
5. Download returned media URLs to `assets/clips/` and `assets/audio/` immediately — hosted provider URLs expire.
6. Keep failed/rejected takes (`-v1`, `-v2`) until the approved take is verified and recorded in `selected_clip`.

## Stage 6 — FFmpeg Assembly & QC

1. Run `python3 scripts/probe_assets.py projects/<slug>/assets` to verify actual durations, resolutions, fps, and audio streams.
2. Normalize all selected clips to identical resolution, fps, SAR, pixel format (`yuv420p`), and audio layout before concatenating (see [ffmpeg-assembly.md](ffmpeg-assembly.md)).
3. Assemble rough cut to `output/<slug>-rough.mp4`.
4. **Review efficiently**: In interactive sessions, deliver the muxed playable cut directly to the user for human visual review (fastest and highest-signal). Reserve automated contact-sheet frame extraction (`output/qc-strip.png`) for unattended batch QA or when debugging specific frame defects.
5. Regenerate only the failing shots, re-assemble `output/<slug>-final.mp4`, and update `project.json`.
