# Reference Video Ingest & Local Study Archives (`_satellites/`)

Rosie treats reference deconstruction as a first-class stage before storyboarding or creating a new `styles/<style-id>/` package. Reference videos downloaded from platforms such as Douyin live in Rosie's **gitignored satellite directory** (`_satellites/<collection>/`, e.g., `_satellites/mv/`), completely isolated from public Git history.

## Privacy & Safety Contract

- **Gitignored by default**: `/_satellites/` is listed in Rosie's `.gitignore`. Never commit downloaded reference videos, personal favorite manifests, or third-party account snapshots.
- **Private permissions**: `scripts/ingest_reference.py` sets archive directories to `0700` and metadata files (`meta.json`, `catalog.json`, `README.md`) to `0600`.
- **Read-only browser reuse**: When downloading from Douyin, `ingest_reference.py` drives `ego-browser nodejs` inside the user's already-logged-in browser profile — never reading/exporting cookies or credentials, never interacting (no likes/comments/follows), and **never bypassing CAPTCHA/anti-bot challenges** (if verification appears, it immediately stops and calls `task.handOff()`).
- **Clean teardown**: On normal completion, the temporary EgoLite TaskSpace is closed automatically via `task.finish({ keep: [] })`.

## Satellite Directory Layout

```text
_satellites/mv/
├── README.md                 # Master table grouped by style cluster (credits, date, specs, optical metrics)
├── catalog.json              # Machine-readable master index of all items
├── raw-favorites.json        # Optional source list exported from a browser session
├── details-raw.json          # Visible detail-page metadata cache (publish time, caption, stats)
├── credits-overrides.json    # Optional structured credits (director, DP, editor, colorist, VJ, AIGC, studio)
└── items/<slug>/
    ├── meta.json             # Complete per-item metadata + technical specs + Rosie analysis summary
    ├── video.mp4             # Lossless original MP4 (DASH HEVC/H.264 + AAC muxed with -c copy + hvc1)
    └── analysis/             # Output of scripts/analyze_reference_mv.py (cut cadence, strobe bursts, YAVG, sheets)
```

## CLI Usage (`scripts/ingest_reference.py`)

### 1. Fetch a single Douyin reference video

```bash
python3 scripts/ingest_reference.py fetch \
  --url "https://www.douyin.com/video/<id>" \
  --slug "01-artist-song" \
  --archive-dir _satellites/mv \
  --analyze --build-catalog
```

### 2. Batch-ingest a manifest of references

Prepare a local manifest JSON (e.g., `_satellites/mv/raw-favorites.json`) with entries `[{"id": "...", "slug": "...", "url": "https://www.douyin.com/video/..."}]`, then run:

```bash
python3 scripts/ingest_reference.py fetch \
  --manifest _satellites/mv/raw-favorites.json \
  --archive-dir _satellites/mv \
  --pace-sec 2.2 \
  --analyze --build-catalog --jobs 3
```

Already-downloaded items (`video.mp4` > 500 KB with cached metadata) are automatically skipped unless `--force` is passed.

### 3. Rebuild metadata, parallel Rosie analysis, and `README.md`

```bash
python3 scripts/ingest_reference.py catalog \
  --archive-dir _satellites/mv \
  --analyze --jobs 3
```

### 4. Losslessly mux split DASH video + audio tracks

```bash
python3 scripts/ingest_reference.py mux \
  --video /tmp/video_stream.mp4 \
  --audio /tmp/audio_stream.m4a \
  --output _satellites/mv/items/01-sample/video.mp4
```

## How DASH Lossless Capture Works

1. The browser loads the video detail page in a normal logged-in EgoLite TaskSpace (if paused, muted playback is nudged once so the player requests media segments).
2. The script inspects `performance.getEntriesByType("resource")` for `media-video` and `media-audio` DASH streams (falling back to direct `<video>` HTTP MP4 URLs when non-DASH).
3. Both streams are downloaded with standard `Referer` headers via `curl`, probed with absolute-path `ffprobe`, and losslessly remuxed via `ffmpeg -c copy -movflags +faststart` (adding `-tag:v hvc1` for HEVC streams so macOS QuickTime and browsers play them natively).
4. Finally, `scripts/analyze_reference_mv.py` runs a single-pass hardware-accelerated (`-hwaccel auto -an`) FFmpeg pass extracting `scdet` cuts, full-rate `signalstats` (`YAVG`, `YLOW`, `YHIGH`, `SATAVG`, `YDIF`), rapid micro-strobe bursts, white flashes, black dips, and timeline contact sheets.
