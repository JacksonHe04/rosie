# Format Playbooks

Rosie supports multiple video genres on the same filesystem contract. Pick the recipe matching `project.json -> format`.

## 1. MV (`format: "mv"`)

- **Clock source**: Master audio track (`assets/audio/bgm.*`) and optional timestamped lyrics (`.lrc`, kept locally and gitignored). Probe exact track duration first.
- **Structure**: Map song sections (Intro / Verse / Pre-Chorus / Chorus / Bridge / Outro) to acts and shot windows.
- **Generation pattern**:
  - Prefer **multi-keyframe → multi-shot clips** (~8–12s integer clips covering one scene cluster) or beat-aligned 4–6s cuts.
  - Lock recurring people with character sheets passed as element/identity references (separate from start/end keyframes when the video API distinguishes identity refs from frame anchors).
  - Generate video clips **muted** so no random model audio fights the BGM.
- **Assembly**: Cut on musical beats; use hard cuts inside high-energy choruses and restrained crossfades/fade-outs at act boundaries; if a final shot ends slightly early, extend with subtle slow-motion or end-frame hold rather than cutting off the music.

## 2. Animation / IP Shorts (`format: "animation"`)

- **Clock source**: Story beats + voiceover/dialogue timing.
- **Identity & world lock**:
  - Create a **character turnaround sheet** (front / 3/4 / side / expression cues) for every IP character in `assets/sheets/`.
  - Define an explicit **style bible** in `project.json -> style` (line weight, shading style, color palette, lens/texture, strict negative rules such as "no photoreal skin" or "no 3D glossy plastic").
- **Generation pattern**:
  - Generate keyframes first with character sheet + style anchor; inspect every keyframe for off-model ears/eyes/costume/proportions.
  - Animate with I2V or F2V keeping motion physically readable (one clear action beat per 4–6s shot).
  - Generate dialogue via consistent voice IDs / voice cloning, then layer foley SFX and underscore.
- **Assembly**: Match lip/action beats to dialogue stems first, then duck music under speech (`-14` to `-18 dB` relative to voice) and loudness-normalize final mix.

## 3. Short Drama (`format: "short-drama"`)

- **Canvas**: Default `9:16` (`1080x1920`), `24` or `30` fps. Keep faces and subtitles inside vertical safe zones (avoid top 12% and bottom 20% UI overlays).
- **Pacing**: Hook within the first 3 seconds; short shot lengths (2–5s) with clear shot-reverse-shot eyelines and emotional reaction beats.
- **Dialogue & continuity**:
  - Script dialogue with exact speaker tags and timing before video generation.
  - Lock wardrobe and room lighting per scene in `assets/sheets/scene-<n>.png` so cutbacks do not shift outfit or time of day.
  - Decide early between native audio-video generation (for direct lip-sync) vs TTS + lip-sync / reaction-cut coverage.
- **Subtitles**: Generate clean `.srt` / `.ass` from the locked dialogue script and burn in only at the final FFmpeg pass (keep a clean textless master in `output/`).

## 4. Promo / Visual Essay (`format: "general"`)

- **Clock source**: Narration script (TTS or human voiceover) recorded/generated first so visual duration follows spoken cadence.
- **Visual rhythm**: Alternate hero concept shots, close-up detail inserts, and clean title/product frames.
- **Assembly**: Keep consistent typography/margins if burning titles, and verify audio loudness (`-14 LUFS` for web platforms).
