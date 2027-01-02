# Real-Person Casting Sheets & Anti-AI-Slop Prompting

When a music video, short drama, or commercial spot features a **real person / recording artist** across multiple outfits, hairstyles, and locations, a single character turnaround is not enough. Use Rosie's **Two-Tier Casting Sheet System** in Stage 3 before touching video generation.

## 1. Two-Tier Casting Architecture

| Tier | Artifact in `assets/sheets/` | Purpose | How it is produced |
| :--- | :--- | :--- | :--- |
| **Layer 1** | `base-identity-<subject>.jpg` | Pure bone-structure, eye/nose/jawline, and body-proportion lock across 8–12 real angles | Curated real photos → neural person matting → uniform neutral studio grey (`#383A3F`) |
| **Layer 2** | `approved/look-01-*.png` … `look-08-*.png` | Reusable `2×2` multi-angle scene/wardrobe/hair/lighting casting sheets (**6–8 distinct looks**) | Reference-conditioned image model anchored **strictly** to Layer 1 (`1` ref only) |

### Why Two Tiers Beat Single-Photo Prompting

1. **Removes background contamination**: Raw screenshots from live shows, vlogs, or MVs contain chaotic lighting, color casts, microphones, and clutter that bleed into downstream generations. Isolating the subject onto neutral studio grey forces the image model to read only facial geometry and lean proportions.
2. **Enables commercial MV intercutting**: Each `2×2` Look Sheet locks 4 angles of one complete look — `(TL)` front close-up, `(TR)` medium shot, `(BL)` 3/4 profile, `(BR)` full-body head-to-toe height proportion — so multiple shots across the timeline can reuse one consistent look without drift.
3. **Separates identity QA from video spend**: Fixing likeness in `2K` still sheets costs pennies and seconds; discovering face drift after rendering 15 ten-second video clips wastes the whole budget.

---

## 2. Building Layer 1 — Isolated Base Identity Sheet

### Source Curation Rules

- **Collect broadly, prune ruthlessly**: Pull from daylight vlogs, studio interviews, high-res MV frames, and candid portraits — not just one music video.
- **Avoid low-light stage/livehouse footage**: Club/livehouse backlighting crushes facial planes, adds motion blur, and hides eye geometry.
- **Require unobstructed faces**: Reject frames where hands, microphones, sunglasses, bangs, or extreme wide-angle lens distortion hide or warp the face.
- **Include full-body anchors**: Include 1–2 full-body or 3/4-body shots alongside front, 3/4, and profile close-ups so downstream full-body panels preserve real height and shoulder-to-head proportions.
- **Zero-clipping contact sheets**: Never build candidate review sheets with square center-crops (`ImageOps.fit`), which slice off hair, chins, or shoes. Always use proportional `contain` scaling:

```bash
# 1. Build numbered zero-clipping candidate contact sheet for human selection
uv run --with pillow python3 scripts/build_identity_sheet.py candidates \
  projects/<slug>/assets/source/raw-candidates \
  --out projects/<slug>/assets/sheets/candidates-sheet.jpg \
  --manifest projects/<slug>/assets/sheets/candidates.json

# 2. After human selects exact clean IDs (e.g. 8–12 frames), run neural person matting + uniform scaling
uv run --with pillow python3 scripts/build_identity_sheet.py build \
  selected-01.jpg selected-02.jpg ... selected-12.jpg \
  --out projects/<slug>/assets/sheets/base-identity.jpg \
  --cutouts-dir projects/<slug>/assets/sheets/cutouts
```

> **Scale discipline**: Always normalize cutouts with explicit proportional `resize()` (not `PIL.Image.thumbnail()`), so crisp smaller headshots are upscaled to match larger panels rather than sitting tiny inside their grid cell.

---

## 3. Generating Layer 2 — Multi-Look Casting Sheets

### Recommended Look Portfolio for a Commercial MV (6–8 Sheets)

- **2–3 Narrative Looks**: Storyline outfits & lived-in real settings tied to the lyric arc.
- **3–4 Performance Looks**: Distinct silhouettes, hair variations, and everyday real environments (elevator, billiard hall, convenience-store night street, overcast industrial warehouse, parking garage, stairwell) for high-energy chorus/verse intercuts.
- **1–2 Dual-Mood / Flashback Looks**: High-contrast B&W 35mm + crisp natural-daylight location contrast for bridge/memory flashes.

### The Single-Base-Ref Likeness Rule

When calling reference-conditioned image models (e.g., GPT Image Edit/R2I) to generate `2×2` Look Sheets:

- **Pass ONLY `[base-identity.jpg]`** (the unified 8–12 panel isolated sheet).
- **Do NOT stack an extra single-angle selfie cutout** alongside the Base Identity Sheet. Empirically, stacking a high-angle or stylized selfie on top of the balanced grid skews eye size and triggers "idol beautification" or face-angle bias.
- Keep **all 4 panels at straight eye-level lens geometry** (`TL` front CU, `TR` upright medium, `BL` crisp 3/4 profile, `BR` head-to-toe full body).

---

## 4. Anti-AI-Slop Photorealism Prompting Table

Real-person 35mm documentary MV sheets fail in predictable ways when generic "cinematic AI" buzzwords sneak into prompts. Avoid the left column; use the right column.

| Prompt Pattern to AVOID | Observed Failure Mode | Proven 35mm Replacement |
| :--- | :--- | :--- |
| `real skin pores`, `gritty`, `raw weathered skin` | Oily plastic forehead shine + synthetic dark freckles | `natural dry matte clean skin` (no oily shine, no exaggerated freckles, no beauty-filter smoothing) |
| `dramatic rim light`, `teal-and-orange`, `rain-slick wet neon asphalt`, `volumetric fog` | Generic glossy Midjourney AI slop, fake puddles | `flat overhead fluorescent tube`, `ordinary overcast daylight`, `dry lived-in tiled sidewalk`, `flat ambient streetlight` |
| `unglamorous`, `heavy-lidded`, `mouth slightly parted mid-lyric` | Ages a 22yo subject by 10+ years into an exhausted, haggard stranger | `calm composed closed-mouth deadpan gaze`, `exact natural youthful face matching reference` |
| `direct on-camera flash` combined with bright dyed hair | Flattens cheeks, hardens bone structure, shifts likeness | Even flat ambient streetlight / overhead fluorescent / soft overcast window daylight |
| Repeating `slim` / editorial fashion designer names + tilted low-angle camera | Vertically elongates midface ("horse-face drift") | `exact compact shorter midface matching reference`, straight eye-level lens, upright posture |
| `overexposed dream haze`, `soft afternoon blur`, `gentle wistful smile` | Melts bone structure into a generic stock-photo stranger | `crisp sharply focused 35mm documentary color`, `clear natural daylight`, `calm understated deadpan expression` |
| `rapping hand gesture` | Cheesy pointing-finger caricature | `hands casually in jacket pockets`, relaxed detached anti-hero posture |
| `empty grey concrete corridor` | Sterile CG Backrooms geometry | Real specific lived-in details (scratched stainless elevator wall, faded pale-green residential stairwell paint, convenience-store glass window with snacks inside) |

### Painterly Background Mitigation Downstream

If an approved Look Sheet nails facial likeness and wardrobe but has a slightly painterly/oil-like background (common in overcast industrial scenes), lock the sheet anyway and add explicit camera-realism anchoring (`crisp real 35mm cinema camera photography, authentic raw concrete texture, zero painterly brushwork`) when feeding that sheet into Stage 5 video generation.

---

## 5. Reproducible `requests/` Discipline

Never leave `projects/<slug>/requests/` empty by running ad-hoc inline shell heredocs. For every Stage 3–5 batch:

1. Save each prompt as its own Markdown file in `projects/<slug>/prompts/<name>.md`.
2. Write a clean, parameterized runner script in `projects/<slug>/requests/` (e.g., `gen_look_sheets.py`) that reads prompts from `prompts/` and logs outputs cleanly.
3. Obtain explicit user cost confirmation, then execute the script and copy human-approved sheets into `assets/sheets/approved/` and record them in `project.json`.
