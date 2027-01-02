# Format Playbooks

Rosie supports multiple video genres on the same filesystem contract. Pick the recipe matching `project.json -> format`.

## 1. MV (`format: "mv"`)

- **Clock source**: Master audio track (`assets/audio/bgm.*`) and optional timestamped lyrics (`.lrc`, kept locally and gitignored). Probe exact track duration first.
- **Structure**: Map song sections (Intro / Verse / Pre-Chorus / Chorus / Bridge / Outro) to acts and shot windows.
- **Generation pattern**:
  - **Commercial intercut MV grammar ("Filmic Texture, Non-Linear Continuity")**: Do not treat an MV like a single-outfit linear short film. Intercut three visual threads on beat every few seconds — **Narrative Thread (A)** (coherent story arc if mentally stitched together), **Multi-Look Performance Thread (B)** (3–4 distinct outfits, hairstyles, and lived-in locations), and **Atmospheric / Metaphor Flashbacks (C)**. Even a viewer who never decodes the narrative still feels rhythmic momentum and cinematic texture.
  - **Real-person / artist casting**: Use Rosie's Two-Tier Casting Sheet System (`references/casting-sheets.md` + `scripts/build_identity_sheet.py`): first build an isolated neural-matted **Base Identity Sheet** (8–12 unobstructed real angles on neutral studio grey), then generate 6–8 reusable `2×2` **Multi-Look Casting Sheets** passing **only** the Base Identity Sheet (zero extra selfie stacking, anti-AI-slop 35mm prompting).
  - **End-to-end multishot at target cadence**: Trust modern video models to cut 6–8 shots directly inside an 8–10s clip at the target MV pace (`~1.0–1.5s/shot`) rather than over-generating slow `3.5s/shot` clips and trimming away 70%.
  - **Real-photo documentary MVs**: Prefer local deterministic FFmpeg preprocessing (watermark crop + aspect crop + subtle low-saturation/exposure grade) over AI image-to-image repainting, which tends to hallucinate fake golden glow and painterly skies.
  - **Motion-vs-duration balance**: Ban lazy Ken Burns static zoom-ins on photos. Give architecture, props, and landscape shots explicit physical world motion (hyperlapse traffic, rapid day-to-night, vehicle side-window whip-pass, foreground occlusion, handheld lateral parallax). Keep inherently slow legible shots (logos, signs) short (`0.65–0.90s`).
  - **Screen / UI text shots**: Never ask video diffusion models to scroll or synthesize new text on real screens (it causes garbled glyphs), and avoid holding a slow `1.5s` static zoom-in. Pre-sharpen screen photos with zero grain, either hold locked-text clips briefly (`0.65–0.80s`) with a subtle diagonal light-reflection sweep or animate the crisp source locally with a smooth handheld lateral pan.
  - **Lighting & sub-second kinetics**: For high-energy dark indie/trap MVs, attach the [`kinetic-noir-archive`](../styles/kinetic-noir-archive/STYLE.md) style package (`styles/kinetic-noir-archive/scripts/optical_engine.py` + `render_editorial_titles.py` for alternating split-light boundaries, beat-locked 0.24s A-B-A punches, whip-pan cut blur, 2f white film-burns, and editorial serif titles/subtitles after picture lock).
  - Lock recurring people with character sheets passed as element/identity references (separate from start/end keyframes when the video API distinguishes identity refs from frame anchors).
  - Generate video clips **muted** (or drop native clip audio during mux) so no random model audio fights the BGM.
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
