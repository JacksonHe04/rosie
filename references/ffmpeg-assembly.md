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

Always check final duration, resolution, fps, and audio presence with `scripts/probe_assets.py output/cut-v1.mp4`.
