# Style: Kinetic Noir Archive (`kinetic-noir-archive`)

> **Genre / Aesthetic Lineage**: 4:3 Dark Bleach-Bypass Analog Film · Indie Trap/Rage Micro-Montage · Wong Kar-wai Step-Printing · Chiaroscuro Moving Split-Light · A24 / Criterion Editorial Serif Typography.

Turns large collections of everyday real-life photos (50–150+ smartphone shots) and real video clips into a cohesive, nocturnal, high-velocity cinema music video or year-end retrospective — **without** looking like an AI photo slideshow or a flat Ken Burns zoom reel.

## Package Layout

```text
styles/kinetic-noir-archive/
├── STYLE.md                          # This playbook
└── scripts/
    ├── optical_engine.py             # Full JSON-EDL optical, split-light & micro-edit engine
    └── render_editorial_titles.py    # Frame-0 serif cover + logo + top-left chapter stamp compositor
```

Pair with Rosie's cross-style `scripts/optical_post.py` (`extract-logo`, `subtitle`, `patch`) for transparent logo extraction, bottom-left equal-scale serif bilingual subtitles, and surgical frame-range patching.

---

## 1. Visual & Color Math

| Parameter | Target Range | Notes |
| --- | --- | --- |
| **Aspect Ratio & Canvas** | `4:3` (`1664×1248` or `1440×1080`), `25fps` | Academy framing compresses architectural depth and pairs naturally with smartphone 4:3 photos. |
| **Overall Luminance (`YAVG`)** | **`56 – 62`** (~55–60% of frames `< 55`) | Dark-eats-light exposure. Raw smartphone photos often sit at `YAVG 85–135` and look flat until crushed down. |
| **Shadow Floor (`YLOW`)** | `26 – 34` (lifted film toe ~3.2%) | Shadows collapse into rich charcoal/silhouette ink rather than muddy grey or clipped digital `#000000`. |
| **Contrast Span (`YHIGH - YLOW`)** | `> 125` on hero shots | Dark surroundings make sky slits, streetlamps, glass reflections, and signage pierce cleanly. |
| **Color Cast & Saturation** | Low saturation (`0.32–0.38`), cool-slate shadows, neutral silver-white highlights | **Hard rule: zero fake golden/amber tint** on lights and zero painterly skies. |
| **Highlight Halation** | Threshold top ~14% luma (`>160`), soft blur at `1/8` scale, additive `0.22–0.36` | Organic 16mm/35mm optical bloom strictly on real bright sources. |
| **Film Grain** | Fine monochrome grain (`sigma ~6–7` at half-res 2× upscaled) | Organic silver-halide texture; **disable heavy grain on legible screen/text shots**. |

---

## 2. Core Production Rule: Local Film Grading Beats AI Style Repainting

For real documentary photos, **do NOT pass every photo through an image-to-image style repainting model** before video generation:
- Image-to-image repainting hallucinates fake golden halation on every bulb, turns ordinary overcast skies into oil paintings, and destroys documentary authenticity.
- Instead, preprocess real photos locally with deterministic FFmpeg:
  1. Remove camera frames/watermarks via relative crop expressions (e.g. `crop=iw:trunc(ih*0.76):0:0` or `0.85` — safe even under EXIF auto-rotation).
  2. Center/smart-crop to `4:3`, apply restrained low-saturation film grading (`eq=brightness=-0.06:contrast=1.12:saturation=0.32:gamma=0.92`), and feed directly into end-to-end multishot video generation.
  3. For **legible screen/UI photos**, pre-sharpen gently (`unsharp=3:3:0.5:3:3:0.0`) with **zero noise** so small characters stay crisp.

---

## 3. Pacing, Cut Grammar & Non-Character Kinetic Tricks

Implemented directly in `scripts/optical_engine.py`:

1. **Sub-Second Cross-Cutting (`0.16s – 0.72s`)**:
   - Intercut contrasting worlds (Day ↔ Night, Winter ↔ Summer, Street ↔ Highway) on dense vocal bars and drum builds rather than letting any single clip linger for 3–4 seconds.
   - Accelerate sluggish wide/campus/architecture clips by `1.45×–1.75×` via EDL `speed`.
2. **A-B-A Teleport Ping-Pong Punches (`0.24s` = 6 frames @ 25fps)**:
   - Replaces human-actor jump-cuts when working with non-character archives: on major snare/kick hits, rapidly flip `zoom 1.26× + tilt +3° + gain 1.38 (2f) -> normal (2f) -> zoom 1.32× + tilt -2.6° + gain 1.44 (2f)` and snap back.
   - Automatically skipped on `screen_safe` and `outro` segments.
3. **Directional Whip-Pan Blur Slash (`1f before + 1f after` fast hard cuts)**:
   - 5-tap directional horizontal/diagonal smear across cut boundaries gives hard cuts physical camera inertia.
4. **Low-Shutter Step-Printing Smear**:
   - Blends `68% current + 32% previous graded frame` (`step_print: true`) on high-velocity street/highway/snow bursts.
5. **Beat-Synced Lighting Accents**:
   - **2–3 frame White Film-Burns** (`0.08–0.12s`) on structural drops and vocal tags. Avoid overly long `18-frame` all-white freezes unless the footage genuinely supports an overexposure swell.
   - **1-frame Black Beat Dips** (`0.04s`) on off-beat tension hits. Avoid `10+` frame black stalls that feel like playback glitches.
   - **5-frame High-Contrast B&W Radial Zoom Burst** (`light_mode: "bw_burst"`) on a single dramatic act break.

---

## 4. Lighting Layer: Alternating Split-Light Boundaries

- **Do**: Use `light_mode: "split"` for sharp architectural **moving split-light curtains / shadow boundaries** alternating across 6 directions/angles per segment (L→R diagonal, R→L diagonal, steep architectural beam, rising curtain, narrow window slit, double overpass band). Keep ~40–50% of segments in `light_mode: "clean"` so the split-light moments feel deliberate.
- **Never Do**: Never loop a single blotchy dark cloud mask drifting continuously left-to-right across the entire video — viewers read it immediately as a repetitive filter artifact.

---

## 5. Generation Prompt Rules & Hard Anti-Patterns

| Scene Type | Anti-Pattern (Reject) | Kinetic Noir Archive Prompt Rule |
| --- | --- | --- |
| **Architecture / Landmarks / Props** | "Camera slowly pushes in / zooms forward" (creates fake static Ken Burns photo zoom) | Mandate real physical motion: vehicle side-window whip-pass, foreground railings/trees/passersby occluding the lens, high-speed traffic/cloud hyperlapse, low-angle lateral parallax orbit around tabletop objects with passing neon reflections. |
| **Screens / Code / Terminals / UI** | Asking video models to scroll/invent text (causes garbled glyphs), OR holding a `1.5s` static zoom-in | Cut crisp locked-text screen clips tightly (`0.65–0.80s`) with `screen_safe` protection and a subtle diagonal glass-reflection sweep, **or** animate the crisp source photo locally with a smooth handheld lateral pan. |
| **Night Aerial / Outro Transitions** | "Extremely smooth gimbal glide over a city grid with swirling night clouds" (robotic AI drone look, flat uniform Lego houses, fake boiling clouds) | Mandate **raw handheld micro-shake & natural framing/focus adjustment** (e.g. stepping closer to a dim cabin window and passing through); specify a **cloudless pitch-black night sky** (explicitly ban clouds/mist) and **deeply layered 3D topography** at an oblique low-mid altitude (irregular tall skyscrapers, winding dark river reflections, multi-level highway interchanges, distant dark ridges). |
| **Endcard Logo Integration** | Relying purely on text prompt for brand typography | Pass clean logo artwork as an explicit reference image (`--ref-image`), specify fade-in timing (`6–7s` before end) + rock-solid static hold, and keep the final fade-to-black short (`~1.8s`). |

---

## 6. Real-Footage & Privacy Rules

1. **Apple Live Photos**: `scripts/catalog_assets.py` checks `com.apple.quicktime.live-photo.auto=1` and flags Live Photos separately from pure videos while allowing their brief real motion to be used as kinetic inserts.
2. **Portrait (`9:16`) Video into `4:3` Canvas**: Never blindly center-crop vertical phone footage when key subjects (logos, signage, faces) sit in the upper third; inspect a 5-frame crop strip and use an explicit top-biased crop (`crop=W:H:0:trunc(ih*0.10)`).
3. **Frame-Accurate Privacy Trimming**: Exclude private frames with filter-graph `trim=start=T0:end=T1,setpts=(PTS-STARTPTS)/SPEED` (not loose pre-input `-ss`) and verify a 5fps strip of the trimmed segment.

---

## 7. Running the Bundled Style Scripts

### A. Optical + Micro-Edit Engine (`scripts/optical_engine.py`)

Write a declarative JSON EDL (`design/edl.json`):

```json
{
  "width": 1664,
  "height": 1248,
  "fps": 25,
  "duration_sec": 138.05,
  "fade_out_start_sec": 136.10,
  "fade_out_duration_sec": 1.80,
  "clips": {
    "C01": "assets/clips/C01.mp4",
    "ROAD": { "path": "assets/clips/R01.mp4", "start": 13.6, "duration": 1.85, "pinned": true }
  },
  "screen_safe_windows": {
    "C04": [[4.55, 6.30], [7.20, 8.95]]
  },
  "segments": [
    { "start": 0.0, "end": 4.8, "clip": "C01", "src_start": 0.0, "speed": 1.05, "light_mode": "split", "step_print": false }
  ],
  "aba_hits": [
    { "t": 12.20, "dir": 1 },
    { "t": 16.44, "dir": -1 }
  ],
  "white_flashes": [
    { "t": 4.84, "frames": [0.85, 0.92, 0.42] }
  ],
  "black_dips": [
    { "t": 30.52, "frames": 1 }
  ]
}
```

Render:

```bash
uv run --with numpy --with pillow python3 styles/kinetic-noir-archive/scripts/optical_engine.py \
  --edl projects/<slug>/design/edl.json \
  --audio projects/<slug>/assets/audio/bgm.mp3 \
  --out projects/<slug>/output/cut-clean.mp4
```

### B. Editorial Opening Cover, Chapter Stamps & A24 3:4 Vertical Poster (`scripts/render_editorial_titles.py`)

Lock picture first, then composite the Frame-0 opening cover (`Palatino` large year + ALL-CAPS smaller title bottom-left + transparent logo bottom-right, solid `0:00–0:03.6` + `0.75s` fade-out), optional top-left chapter location/date stamps, and an optional **`3:4` (`1200×1600`) A24 Film-Poster Vertical Cover** (matte dark `#0B0B0D` canvas with subtle film grain framing the full uncut `4:3` hero still cleanly with a 1px hairline border — ideal for 3-column vertical feed grids like Douyin/Xiaohongshu/Instagram without cropping the 4:3 composition):

```bash
# Video opening cover + chapter stamps + 3:4 A24 vertical poster in one command
uv run --with numpy --with pillow python3 styles/kinetic-noir-archive/scripts/render_editorial_titles.py \
  --video projects/<slug>/output/cut-clean.mp4 \
  --out projects/<slug>/output/cut-titled.mp4 \
  --year "2026" \
  --title "ESCAPE PLAN" \
  --logo projects/<slug>/assets/logo-transparent.png \
  --stamp "8.8:2026.01   CITY A" \
  --stamp "35.0:2026.06   CITY B" \
  --poster-3x4 projects/<slug>/output/cover-3x4-poster.png \
  --poster-header "CITY A   CITY B   CITY C" \
  --poster-footer "A 2026 ARCHIVE FILM"

# Standalone 3:4 vertical poster only (no video re-encode)
uv run --with numpy --with pillow python3 styles/kinetic-noir-archive/scripts/render_editorial_titles.py \
  --poster-only --frame-image projects/<slug>/output/frame0-raw.png \
  --poster-3x4 projects/<slug>/output/cover-3x4-poster.png \
  --year "2026" --title "ESCAPE PLAN" --logo projects/<slug>/assets/logo-transparent.png \
  --poster-header "CITY A   CITY B   CITY C" --poster-duration "02 : 18"
```

### C. Bottom-Left Equal-Scale Serif Bilingual Subtitles (`scripts/optical_post.py subtitle`)

```bash
uv run --with numpy --with pillow python3 scripts/optical_post.py subtitle \
  projects/<slug>/output/cut-titled.mp4 \
  projects/<slug>/output/subtitles.srt \
  projects/<slug>/output/final-master.mp4
```
