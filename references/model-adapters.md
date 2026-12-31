# Provider-Agnostic Model Adapter Contract

Rosie does not bundle a model SDK or hardcode a vendor. Use whichever multimodal API, CLI, MCP server, or local skill is configured in the host agent harness.

## Modality Map

Map each production step to the best available provider in your environment:

| Modality | Typical Use in Rosie | Key Inputs | Expected Local Output |
| --- | --- | --- | --- |
| **Image Gen (T2I)** | Style anchors, initial concept frames, backgrounds | `prompt`, `aspect_ratio`, `resolution`, `seed` | `assets/sheets/*.png` or `assets/keyframes/*.png` |
| **Image Edit / Multi-Ref (I2I)** | Character sheets, consistent scene keyframes | `prompt`, `reference_images[]`, `aspect_ratio` | `assets/keyframes/*.png` |
| **Video Gen (T2V / I2V / F2V / R2V)** | Shot clips from text, single frame, start/end frames, or subject+reference video | `prompt`, `duration`, `aspect_ratio`, `frames[]`, `reference_images[]`, `reference_videos[]`, `generate_audio` | `assets/clips/Sxx.mp4` |
| **TTS / Voice Clone** | Character dialogue, narration | `text`, `voice_id` or `reference_audio`, `speed`, `format` | `assets/audio/vo-Sxx.wav` or `.mp3` |
| **Music Gen** | BGM, underscore stems | `style_prompt`, `lyrics` or `instrumental`, `duration` | `assets/audio/bgm.wav` or `.mp3` |
| **SFX Gen** | Foley, transitions, ambience | `prompt`, `duration` (or video-to-audio input) | `assets/audio/sfx-*.wav` |
| **Vision / Multimodal QA** | Inspect keyframes, check character drift, inspect QC strips | Local image paths or extracted frames | Review notes in chat or `design/notes.md` |

## Mandatory Operational Rules

1. **Confirm before spending & log costs**: Before running any paid or multi-shot generation call, estimate the batch via `scripts/track_cost.py estimate` and summarize:
   - Shot IDs and count
   - Modality & chosen model/provider
   - Duration / resolution / key parameters & estimated cost
   Wait for explicit user confirmation before executing. After generation finishes, log calls into `design/cost-ledger.json` (`scripts/track_cost.py log`) and roll up `cost_summary` into `project.json` (`scripts/track_cost.py summary --sync-project`) so both actual billed spend (including `$0` dev/free tiers) and public-API equivalent cost (kept vs discarded takes) remain auditable.
2. **Sync vs Async Queue**:
   - Short tasks (image gen, TTS) may run synchronously.
   - Long tasks (video gen, music gen) should use async submit → poll status (≥5–10s interval) → fetch final result URL to avoid gateway timeouts.
3. **Local Reference Upload Hygiene**:
   - When an API requires public URLs for reference images/videos, upload local assets via your provider's upload helper or storage endpoint first.
   - Always pass **ASCII filenames** during upload (copy to `/tmp/<ascii-name>.jpg` first if a source file has non-ASCII characters).
4. **Immediate Local Persistence**:
   - Provider output URLs are frequently ephemeral. Download every artifact to `assets/` immediately and verify file integrity with `scripts/probe_assets.py`.
5. **Secrets Isolation**:
   - Never hardcode API keys in `prompts/`, `requests/`, `project.json`, or committed files. Read credentials from environment variables, `.env.local` (gitignored), or your local auth/CLI session.
