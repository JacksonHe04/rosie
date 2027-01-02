# Format Playbooks

Rosie supports multiple video genres on the same filesystem contract. Pick the recipe matching `project.json -> format`.

## 1. MV (`format: "mv"`)

- **Clock source**: Master audio track (`assets/audio/bgm.*`) and optional timestamped lyrics (`.lrc`, kept locally and gitignored). Probe exact track duration first.
- **Structure**: Map song sections (Intro / Verse / Pre-Chorus / Chorus / Bridge / Outro) to acts and shot windows.
- **Generation pattern**:
  - **Commercial intercut MV grammar ("Filmic Texture, Non-Linear Continuity")**: Do not treat an MV like a single-outfit linear short film. Intercut three visual threads on beat every few seconds — **Narrative Thread (A)** (coherent story arc if mentally stitched together), **Multi-Look Performance Thread (B)** (3–4 distinct outfits, hairstyles, and lived-in locations), and **Atmospheric / Metaphor Flashbacks (C)**. Even a viewer who never decodes the narrative still feels rhythmic momentum and cinematic texture.
  - **Real-person / artist casting**: Use Rosie's Two-Tier Casting Sheet System (`references/casting-sheets.md` + `scripts/build_identity_sheet.py`): first build an isolated neural-matted **Base Identity Sheet** (8–12 unobstructed real angles on neutral studio grey), then generate 6–8 reusable `2×2` **Multi-Look Casting Sheets** passing **only** the Base Identity Sheet (zero extra selfie stacking, anti-AI-slop 35mm prompting).
  - **Audio-Driven lip-sync & acoustic directing (real-person MVs)**:
    - **Universal Audio-Driven rule & ZERO quoted lyrics**: Any shot where the artist visibly sings — whether in a performance thread (B) or a narrative thread (A) — MUST receive an exact timestamp-matched `--ref-audio` slice (`320kbps 48kHz MP3`) and explicitly mark every beat `[AUDIO-DRIVEN LIP-SYNC]` vs `[SILENT — NO SINGING]`. **Never put quoted lyric text inside an Audio-Driven video prompt**: joint audio-video models treat quoted lyrics as a pronunciation/clarity override and re-enunciate deliberately slurred or auto-tuned vocals, corrupting both audio preservation and lip-sync. Instruct verbatim reference-audio preservation, and always keep both `*-raw.mp4` (to audit audio preservation) and `*-muxed.mp4` (lossless master BGM swapped in via FFmpeg).
    - **Listen-first acoustic breakpoints**: Inspect/listen to each audio slice at `0.1s` precision before writing beat times. Cut right on vocal timbre or phrase shifts (e.g., `1.8s` as a lead-in phrase transitions into rhythmic flow) rather than uniform `2.0s` grids.
    - **Vocal-scale visual matching**: When the vocal drops quiet or shifts to a distant radio/telephone lo-fi filter, shrink the subject's visual scale or cut away (e.g., distant wide architectural shot with subject at ~15% frame height walking away) — never hold a center-frame close-up singing directly to lens during a tiny muffled vocal.
    - **Short-video 0–1s face-hook & spatial geography lock**: Never open frame 1 with the lead artist's face hidden, but keep an idle opening face-hook snappy (`~1.0s`, before the subject blinks idly twice) and cut immediately into motion. Lock fixed architectural geography across opening/closing cuts of the same scene (e.g., door consistently on the *left side wall*, never flipping to the *end wall*). Hard-cut from silent narrative chores to a dedicated interior/performance look for sung lines.
    - **Action-driven framing, faceless cinema inserts & alive upper-face acting**: Minimize tight face-only close-ups that crop out the upper torso (keep `≤1.0s` if used); favor **waist-up moving medium shots** and **faceless cinematic detail inserts** (boots striding across carpet, hand gripping luggage, half-back framing wind-blown curtains and architecture), which look dramatically more filmic and natural. Ban repetitive `deadpan stare straight into camera` (causes vacant blank eyes above the nose) and `shoulder bounce on beat` (triggers forced robotic shrugging) — direct varied, relaxed eye-line shifts (glancing off-axis then back, squinting in sunlight, turning head mid-stride) matching the song's true energy.
    - **Exposed-skin & pristine-fabric anti-fake rule**: Whenever bare arms, shoulders, or bright white garments appear against gritty concrete or raw environments, specify rumpled lived-in fabric, coarse 35mm grain, and natural shadow falloff (or layer a worn overshirt) so the body never looks artificially spotless or pasted onto the background.
    - **Match visual strategy to MV archetype (never one-size-fits-all)**:
      - *Visual-velocity / vibe-driven MVs* (hyper-kinetic montage, rage/trap): rapid scene switching, visual contrast, and kinetic rhythm take top priority over linear storytelling — viewers judge pure visual momentum and edit energy.
      - *Narrative / autobiographical MVs*: ground verses in concrete physical storytelling (packing, opening/locking doors, climbing stairs, leaving a classroom, handling props) and let the artist sing naturally *mid-action* rather than padding verses with repetitive hands-in-pockets sidewalk-walking close-ups; intercut performance beats for rhythmic contrast.
    - **Recurring surreal/album motif callbacks**: Never strand signature cover-art or surreal visual motifs (e.g., distinctive patterned carpets, masked figures) exclusively inside the intro. Weave brief `1–2s` callbacks across verses and transitions so the entire MV feels like one cohesive visual universe.
    - **Real hardware & era prop verification**: Whenever a lyric names a specific real-world device or era prop (e.g., a specific phone model or sneaker), verify its real physical silhouette first (e.g., notchless full-screen vs notched phone, realistic subtle wear instead of exaggerated shattered glass) and lock a dedicated 1-image prop anchor before video generation.
    - **Silent-video Video-to-Audio (V2A) Foley layer**: Because master-BGM replacement strips physical world sounds (zippers, footsteps, door latches, wind, room tone), pass `10–20s` muted locked chunks concurrently to a Video-to-Audio Foley model, run stem separation (`operation: "stem"`) to physically discard hallucinated `speaker`/`bgm` stems and keep ONLY the `sfx` stem, then mix beneath the lossless master BGM via `scripts/mix_foley.py`.
    - **Cross-clip `--ref-video` architectural continuation**: When consecutive `10s` clips must continue directly across the exact same physical doorway, corridor, lighting, or wardrobe transition (e.g., pushing a door open at the end of Clip N and stepping out in Clip N+1), extract the final `2.5–3.0s` silent tail of locked Clip N and pass it as `--ref-video` into Clip N+1 rather than regenerating the space purely from still sheets.
    - **Verified deterministic title cards & end-slates**: Render end-slates and typography via `scripts/render_end_slate.py` (never ephemeral inline heredocs), always verifying real FreeType font paths (forbidding Pillow bitmap fallbacks), trimming stray alpha pixels off transparent logos, and visually inspecting the rendered PNG before delivering to the user. Keep rough-cut assembly strictly separated from finishing polish (per-shot color grading/LUTs, surgical recuts/intercuts, fine audio balancing) before moving to subtitles or distribution.
  - **Dynamic model–tool frontier (video model multishot vs FFmpeg)**:
    - Treat this boundary as a **living empirical hypothesis, not a fixed rule** — both video models and host agent models advance quickly. Re-test A/B across models and judge strictly by **output quality × efficiency** under the human audience north star (*"would a real viewer hit Like?"*) plus granular director taste feedback.
    - *Current working split*: let Audio-Driven video models own audio-triggered cut points, `1.1–1.8s` rhythmic A→B→A scene return cuts (`6–7` beats per `10s`), and organic in-shot motion/breathing continuity; let deterministic FFmpeg own lossless master BGM swap, frame-accurate (`0.04s`) trimming of sluggish/frozen tail frames, cross-clip beat alignment, and sub-second (`0.25–0.5s`) micro-strobe flash intercuts beyond a single generation's shot budget.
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
