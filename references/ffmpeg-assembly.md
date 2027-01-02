# FFmpeg Assembly & Quality Control

> For standard offline edits (trim, concat, mix, mux, fade, speed, volume, image overlay, subtitle burn-in, greenscreen keying), prefer Rosie's bound `mediakit-cli --local` tools first ([mediakit-local.md](mediakit-local.md)) to avoid fragile filtergraph syntax. Use the raw FFmpeg recipes below for low-level control: stream normalization, cover frames, `tpad` holds, `loudnorm`, and QC contact sheets.

Use FFmpeg deterministically after probing all input files with `python3 scripts/probe_assets.py <dir>`.

## 1. Normalize Clips Before Concatenation

AI-generated clips often vary in fps, SAR, pixel format, or audio track presence. Normalize every clip to a common mezzanine format before concatenating:

```bash
ffmpeg -y -i input.mp4 \
  -vf "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,fps=24,setsar=1" \
  -c:v libx264 -preset medium -crf 16 -pix_fmt yuv420p \
  -an \
  normalized/S01.mp4
```

For `9:16` vertical projects, replace `1920:1080` with `1080:1920`. Drop `-an` and add `-c:a aac -ar 48000 -ac 2 -b:a 192k` when preserving native clip audio.

## 2. Exact Trimming & End-Frame Hold

Trim a clip cleanly (re-encoding avoids keyframe drift):

```bash
ffmpeg -y -ss 00:00:00.500 -i raw.mp4 -t 5.5 \
  -c:v libx264 -crf 16 -pix_fmt yuv420p -an trimmed.mp4
```

Extend the final frame by `2.0` seconds (useful when a closing shot finishes slightly before the music fade-out):

```bash
ffmpeg -y -i S13.mp4 \
  -vf "tpad=stop_mode=clone:stop_duration=2.0" \
  -c:v libx264 -crf 16 -pix_fmt yuv420p -an S13-held.mp4
```

## 3. Hard-Cut Concatenation (Deterministic)

Create `concat.txt`:

```text
file 'normalized/S01.mp4'
file 'normalized/S02.mp4'
file 'normalized/S03.mp4'
```

Assemble video with a master BGM track:

```bash
ffmpeg -y -f concat -safe 0 -i concat.txt -i assets/audio/bgm.mp3 \
  -map 0:v:0 -map 1:a:0 \
  -c:v copy -c:a aac -ar 48000 -b:a 192k \
  -shortest -movflags +faststart \
  output/cut-v1.mp4
```

## 4. Crossfade / Fade-Out Transitions

Use `xfade` when blending two normalized clips (`offset = clip1_duration - fade_duration`):

```bash
ffmpeg -y -i normalized/S01.mp4 -i normalized/S02.mp4 \
  -filter_complex "[0:v][1:v]xfade=transition=fade:duration=0.5:offset=5.5[v]" \
  -map "[v]" -c:v libx264 -crf 16 -pix_fmt yuv420p output/pair.mp4
```

## 5. Audio Mixing & Loudness Normalization

Duck music under dialogue/narration and normalize final loudness to `-14 LUFS` (web standard):

```bash
ffmpeg -y -i assets/audio/bgm.mp3 -i assets/audio/voiceover.wav \
  -filter_complex "\
    [0:a]volume=0.25[bgm]; \
    [1:a]volume=1.0[vo]; \
    [bgm][vo]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]" \
  -map "[aout]" -c:a aac -ar 48000 -b:a 192k output/mix.m4a
```

## 6. Visual QC Contact Sheet

Extract one frame every 2 seconds into a contact sheet so the host agent can inspect pacing, framing, transitions, and visual glitches in one image read:

```bash
ffmpeg -y -i output/cut-v1.mp4 \
  -vf "fps=0.5,scale=480:-1,tile=5x6" \
  -frames:v 1 output/qc-strip.png
```

## 7. Portrait-to-4:3 Smart Cropping & Frame-Accurate Privacy Trimming

When integrating `9:16` vertical smartphone videos into a `4:3` or `16:9` master, avoid blind center-crops if signage/logos or faces sit in the upper third:

```bash
# Top-biased crop (starts at 10% height instead of 50% center)
ffmpeg -y -i vertical.mov \
  -vf "trim=start=4.15:end=6.68,setpts=(PTS-STARTPTS)/1.11,scale=1664:-2,crop=1664:1248:0:trunc(ih*0.10),fps=25,setsar=1" \
  -c:v libx264 -crf 16 -pix_fmt yuv420p -an cropped.mp4
```

Use filter-graph `trim=start=T0:end=T1,setpts=...` (rather than loose pre-input `-ss`) whenever frame-exact boundaries are needed to exclude private frames.

## 8. Surgical Frame-Range Patching & ROI Subtitle Burn-In

After assembling a full master cut, avoid re-rendering the entire timeline for isolated 1–10s fixes:

```bash
# Frame-accurately swap [85.24s..86.00s] without re-processing unaffected frames
uv run --with numpy --with pillow python3 scripts/optical_post.py patch \
  output/master-v1.mp4 output/fix-clip.mp4 output/master-v2.mp4 --start 85.24 --end 86.00

# Burn pixel-exact bottom-left equal-scale serif bilingual subtitles from SRT
uv run --with numpy --with pillow python3 scripts/optical_post.py subtitle \
  output/master-v2.mp4 output/subtitles.srt output/final-master.mp4
```

Always check final duration, resolution, fps, and audio presence with `scripts/probe_assets.py output/final-master.mp4`.

## 9. Video-to-Audio (V2A) Foley Layering Beneath Master BGM

When a Video-to-Audio model (e.g., Seed Audio 1.5) generates tactile Foley SFX (zippers, footsteps, latches, breeze, room tone) from a muted locked MV cut, **avoid static gain or fixed `loudnorm`**: raw Foley tracks typically average `-28` to `-30 dB` while mastered music tracks sit around `-12` to `-14 dB`, AND quiet/lo-fi vocal breaks drop `-8` to `-12 dB` right where a loud Foley spike (like a closing door) can swallow the music completely.

**Universal solution — Music-Adaptive Envelope-Following Foley Mixer (`scripts/mix_foley.py`):**

Tracks the `250ms` sliding RMS envelope of the master BGM (`E_bgm(t)`) and enforces a dynamic ceiling (`--margin-db 7.5`, `30ms` fast attack / `300ms` musical release, `65Hz` Foley high-pass, capped baseline boost) so subtle footsteps/zippers stay crisp during loud sections while sudden Foley spikes automatically duck whenever the music drops quiet:

```bash
uv run --with numpy python3 scripts/mix_foley.py \
  --video output/locked-cut.mp4 \
  --bgm assets/audio/bgm.mp3 \
  --foley assets/audio/foley/v2a-foley.wav \
  --out output/final-with-foley.mp4 \
  --margin-db 7.5 --report
```

*(For long locked cuts fed to upload-capped APIs like 32 MB gateways, transcode a lightweight `720p -an -crf 28` silent visual proxy for V2A Foley generation, then mux the resulting WAV onto the untouched `1080p` master via `scripts/mix_foley.py`.)*

**Avoiding phantom lip-sync speech in multimodal V2A models (e.g., Seed Audio 1.5):**
1. **Chunk into `10–20s` scene-aligned segments concurrently** rather than feeding a 2-minute video in one pass — parallel chunks run faster and produce far tighter visual-to-Foley synchronization.
2. **Use square-bracket SFX-only formatting** (`[Scene ambience and physical sound effects only... No dialogue, no speech, no singing, no music]`).
3. **Physically strip the speech stem via stem separation**: Joint speech+SFX models still tend to hallucinate faint mumbling whenever a singer's lips move on screen. Run each generated chunk through stem separation (`operation: "stem"`) and discard `speaker` and `bgm` stems, retaining **exclusively the `sfx` stem** before concatenating and feeding into `scripts/mix_foley.py`.

## 10. Cutaway-Bridge Seam Repair & Still-to-Micro-Motion Prop Inserts

Two deterministic editing patterns that consistently beat repeated diffusion retries when polishing a locked cut:

1. **Cutaway-Bridge Seam Repair (Eliminating Continuation Jump-Cut Jitter)**:
   - When a reference-video continuation (`--ref-video`) faithfully preserves the exact architecture/prop across a clip boundary (e.g., the same doorway or room) but has a slight micro-shift at the seam — while prompting a fresh camera angle causes the video model to invent a completely different door/room — **keep the matching continuation clip and insert a `0.5–0.9s` thematic cutaway bridge** (e.g., a sunlit curtain in breeze, a hand detail, or an atmospheric motif already approved elsewhere in the timeline) right across the seam.
   - The brief cutaway resets human spatial eye-memory so cutting back to the continuation reads as intentional rhythmic montage with **zero perceived jitter** and 100% architectural continuity.

2. **Still-to-Micro-Motion Live-Action Prop Insert (Bypassing Video-Model Object Priors)**:
   - Video diffusion models carry strong structural priors on common consumer hardware (e.g., hallucinating a punch-hole/waterdrop front camera on a notchless smartphone, or warping brand marks/dials) that persist even with reference images or negative phrasing.
   - For isolated `1.5–2.5s` object inserts, generate a single spotless 2K still with a high-fidelity image model, verify pixels with `read_file`, and synthesize the live-action insert deterministically in a project script (`projects/<slug>/scripts/`):
     - Overscan slightly (e.g., `1980×1114` for `1920×1080`) and apply gentle organic handheld sinusoidal drift (`±6–10px`),
     - Apply localized smoothstep brightness/color masks if the object changes state (e.g., a phone screen dimming to sleep or an indicator light fading),
     - Add subtle live per-frame luminance film grain (`σ ≈ 2.0–2.5`) so the still breathes identically to adjacent video clips with zero pixel drift.
