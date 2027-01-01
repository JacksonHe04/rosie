#!/usr/bin/env python3
"""Ingest reference videos (e.g. Douyin links or batch manifests) into a local
structured study archive (default: _satellites/mv/) with lossless DASH muxing,
visible metadata capture, and optional parallel Rosie optical analysis.

Design constraints:
- Strictly read-only: reuses the user's logged-in EgoLite browser session via
  `ego-browser nodejs` without reading/exporting cookies or credentials.
- Never bypasses CAPTCHA / anti-bot challenges: hands off cleanly via
  `task.handOff()` if verification appears.
- Always closes self-created EgoLite TaskSpaces via `task.finish({ keep: [] })`.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROSIE_ROOT = Path(__file__).resolve().parent.parent
ANALYZER = ROSIE_ROOT / "scripts" / "analyze_reference_mv.py"

DEFAULT_CLUSTERS = [
    ("kinetic-noir-archive", "Kinetic Noir 暗调高频微剪辑系"),
    ("fujii-underground-analog", "地下暗夜 / VJ 视觉系"),
    ("insi9ht-surreal-tape", "暗黑高概念 × AIGC 视觉系"),
    ("coagulab-editorial-strobe", "高定棚拍 / 肢体表演与频闪秀场系"),
    ("cinema-concept-narrative", "电影工业级概念剧情叙事系"),
    ("single-space-live", "单空间 Live 现场系"),
    ("uncategorized", "未分组 / 其他参考"),
]


def _slugify(text: str, fallback: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return s[:64] if s else fallback


def _extract_douyin_id(url: str) -> str | None:
    m = re.search(r"/(?:video|note)/(\d{15,22})", url)
    return m.group(1) if m else None


def probe_video(path: Path) -> dict | None:
    if not path.exists() or path.stat().st_size < 100_000:
        return None
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    data = json.loads(proc.stdout)
    vs = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    as_ = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    dur = float(data.get("format", {}).get("duration", 0) or 0)
    w = int(vs.get("width", 0)) if vs else 0
    h = int(vs.get("height", 0)) if vs else 0
    g = math.gcd(w, h) if (w and h) else 1
    fps = 0.0
    if vs and vs.get("r_frame_rate") and "/" in vs["r_frame_rate"]:
        n, d = vs["r_frame_rate"].split("/")
        fps = round(float(n) / max(1.0, float(d)), 2)
    return {
        "duration_sec": round(dur, 2),
        "width": w,
        "height": h,
        "aspect_ratio": f"{w // g}:{h // g}" if (w and h) else None,
        "fps": fps,
        "video_codec": vs.get("codec_name") if vs else None,
        "audio_codec": as_.get("codec_name") if as_ else None,
        "size_mb": round(path.stat().st_size / (1024 * 1024), 2),
    }


def normalize_publish_date(raw: str | None) -> str | None:
    if not raw:
        return None
    m = re.search(r"(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}(?:\s+\d{1,2}:\d{2})?)", raw)
    if m:
        s = m.group(1).replace("年", "-").replace("月", "-").replace("日", "").replace("/", "-")
        parts = s.split()
        dparts = parts[0].split("-")
        dnorm = f"{int(dparts[0]):04d}-{int(dparts[1]):02d}-{int(dparts[2]):02d}"
        return f"{dnorm} {parts[1]}" if len(parts) > 1 else dnorm
    cleaned = raw.replace("发布时间：", "").strip()
    return cleaned or None


def cmd_mux(args: argparse.Namespace) -> int:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        print("Error: ffmpeg and ffprobe must be in PATH.", file=sys.stderr)
        return 1
    video_in = Path(args.video).resolve()
    audio_in = Path(args.audio).resolve()
    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    codec = subprocess.check_output(
        [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name", "-of", "default=nw=1:nk=1", str(video_in)],
        text=True,
    ).strip()
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(video_in), "-i", str(audio_in), "-map", "0:v:0", "-map", "1:a:0", "-c", "copy"]
    if codec == "hevc":
        cmd += ["-tag:v", "hvc1"]
    cmd += ["-movflags", "+faststart", str(out_path)]
    subprocess.run(cmd, check=True)
    info = probe_video(out_path)
    print(json.dumps({"output": str(out_path), "media": info}, indent=2, ensure_ascii=False))
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    ego = shutil.which("ego-browser")
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    curl = shutil.which("curl")
    if not ego:
        print("Error: ego-browser CLI not found in PATH. Install EgoLite first.", file=sys.stderr)
        return 1
    if not ffmpeg or not ffprobe or not curl:
        print("Error: ffmpeg, ffprobe, and curl must be installed in PATH.", file=sys.stderr)
        return 1

    archive_dir = Path(args.archive_dir).resolve()
    archive_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(archive_dir, 0o700)

    targets: list[dict] = []
    if args.manifest:
        manifest_path = Path(args.manifest).resolve()
        targets = json.loads(manifest_path.read_text(encoding="utf-8"))
    elif args.url:
        vid_id = _extract_douyin_id(args.url) or _slugify(args.slug or "ref-video", "ref-video")
        slug = args.slug or _slugify(vid_id, "ref-video")
        targets = [{"id": vid_id, "slug": slug, "url": args.url}]
    else:
        print("Error: pass either --url <douyin-url> or --manifest <items.json>.", file=sys.stderr)
        return 1

    details_path = archive_dir / "details-raw.json"
    config = {
        "archiveDir": str(archive_dir),
        "detailsPath": str(details_path),
        "ffmpeg": ffmpeg,
        "ffprobe": ffprobe,
        "curl": curl,
        "spaceName": args.space_name,
        "paceMs": int(args.pace_sec * 1000),
        "curlTimeoutMs": int(args.curl_timeout * 1000),
        "force": bool(args.force),
        "targets": targets,
    }

    js_script = f"""
const fs = await import("node:fs/promises");
const {{ execFileSync }} = await import("node:child_process");

const CFG = {json.dumps(config, ensure_ascii=False)};
let details = {{}};
try {{
  details = JSON.parse(await fs.readFile(CFG.detailsPath, "utf-8"));
}} catch {{}}

const CURL_HEADERS = [
  "-H", "Referer: https://www.douyin.com/",
  "-H", "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
];

const spaces = await listTaskSpaces();
const existing = spaces.find((s) => s.name === CFG.spaceName);
const task = !existing
  ? await createTaskSpace(CFG.spaceName)
  : existing.ownership === "user"
    ? await claimTaskSpace(CFG.spaceName)
    : existing.ownership === "agentDelegatedToUser"
      ? await takeOverTaskSpace(CFG.spaceName)
      : await useTaskSpace(CFG.spaceName);
const page = task.page("p1");

let hitCaptcha = false;
let downloaded = 0;

for (let i = 0; i < CFG.targets.length; i++) {{
  const it = CFG.targets[i];
  const itemDir = `${{CFG.archiveDir}}/items/${{it.slug}}`;
  await fs.mkdir(itemDir, {{ recursive: true }});
  const videoPath = `${{itemDir}}/video.mp4`;

  let hasVideo = false;
  if (!CFG.force) {{
    try {{
      const st = await fs.stat(videoPath);
      if (st.size > 500_000) hasVideo = true;
    }} catch {{}}
  }}

  if (hasVideo && details[it.id]?.publish_time) {{
    console.log(`[${{i + 1}}/${{CFG.targets.length}}] SKIP (already downloaded): ${{it.slug}}`);
    continue;
  }}

  console.log(`[${{i + 1}}/${{CFG.targets.length}}] Visiting ${{it.slug}} (${{it.url}})...`);
  await page.goto(it.url).catch(() => {{}});
  await new Promise((r) => setTimeout(r, 5000));

  // Gently nudge muted playback if paused so DASH segments register in performance entries
  await page.evaluate(() => {{
    const v = document.querySelector("video");
    if (v && v.paused) {{
      v.muted = true;
      v.play().catch(() => {{}});
    }}
  }}).catch(() => {{}});
  await new Promise((r) => setTimeout(r, 2200));

  const info = await page.evaluate(() => {{
    const txt = document.body?.innerText || "";
    const captcha = /请完成下列验证|按住滑块|安全验证|操作太频繁|访问过于频繁/.test(txt);
    const pubEl = document.querySelector('[data-e2e="detail-video-publish-time"]');
    const infoEl = document.querySelector('[data-e2e="detail-video-info"]');
    const descEl = document.querySelector('[data-e2e="video-desc"]');
    const authorEl = document.querySelector('[data-e2e="user-info"] a, [data-e2e="detail-video-author"]');
    const vids = Array.from(document.querySelectorAll("video")).map((v) => ({{
      currentSrc: v.currentSrc || "",
      src: v.src || "",
      duration: Number.isFinite(v.duration) ? v.duration : 0,
      w: v.videoWidth || 0,
      h: v.videoHeight || 0,
      sources: Array.from(v.querySelectorAll("source")).map((s) => s.src).filter(Boolean),
    }}));
    const resEntries = performance.getEntriesByType("resource")
      .map((e) => ({{ name: e.name, size: e.transferSize || 0, type: e.initiatorType }}))
      .filter((e) => /douyinvod\\.com|zjcdn\\.com|bytevcloud|media-video|media-audio|tos-cn-v|\\.mp4|video\\/tos/.test(e.name));
    const statBtns = Array.from(document.querySelectorAll('[data-e2e="video-player-digg"], [data-e2e="feed-comment-icon"], [data-e2e="video-player-collect"], [data-e2e="video-player-share"]'))
      .map((el) => ({{ e2e: el.getAttribute("data-e2e"), text: (el.innerText || "").trim() }}));
    return {{
      captcha,
      finalUrl: location.href,
      title: document.title || "",
      publish_time: pubEl?.innerText?.trim() || "",
      detail_info: infoEl?.innerText?.trim() || "",
      video_desc: descEl?.innerText?.trim() || "",
      author_detail: authorEl?.innerText?.trim() || "",
      stats: statBtns,
      vids,
      resEntries,
    }};
  }});

  if (info.captcha) {{
    console.log(`CAPTCHA_DETECTED at ${{it.slug}} — stopping cleanly and handing off!`);
    hitCaptcha = true;
    break;
  }}

  const canonicalId = (info.finalUrl.match(/\\/(?:video|note)\\/(\\d{{15,22}})/) || [])[1] || it.id;
  details[canonicalId] = {{
    id: canonicalId,
    slug: it.slug,
    url: info.finalUrl || it.url,
    publish_time: info.publish_time,
    title: info.title,
    video_desc: info.video_desc,
    detail_info: info.detail_info.slice(0, 1500),
    author_detail: info.author_detail,
    stats: info.stats,
  }};
  await fs.writeFile(CFG.detailsPath, JSON.stringify(details, null, 2) + "\\n", {{ mode: 0o600 }});

  if (!hasVideo) {{
    const mediaVids = info.resEntries.filter((e) => /media-video/.test(e.name));
    const mediaAuds = info.resEntries.filter((e) => /media-audio/.test(e.name));
    const directCandidates = [];
    for (const v of info.vids) {{
      for (const u of [v.currentSrc, v.src, ...(v.sources || [])]) {{
        if (u && u.startsWith("http") && !u.startsWith("blob:")) directCandidates.push({{ u, dur: v.duration }});
      }}
    }}
    const vodDirect = info.resEntries.filter(
      (e) => !/media-audio/.test(e.name) && !/media-video/.test(e.name) && /douyinvod|zjcdn|video\\/tos/.test(e.name)
    );

    try {{
      if (mediaVids.length > 0 && mediaAuds.length > 0) {{
        const vUrl = mediaVids.sort((a, b) => b.size - a.size)[0].name;
        const aUrl = mediaAuds.sort((a, b) => b.size - a.size)[0].name;
        const tmpV = `/tmp/rosie_dl_${{canonicalId}}_v.mp4`;
        const tmpA = `/tmp/rosie_dl_${{canonicalId}}_a.m4a`;
        execFileSync(CFG.curl, ["-fsSL", ...CURL_HEADERS, vUrl, "-o", tmpV], {{ timeout: CFG.curlTimeoutMs }});
        execFileSync(CFG.curl, ["-fsSL", ...CURL_HEADERS, aUrl, "-o", tmpA], {{ timeout: Math.min(CFG.curlTimeoutMs, 180000) }});
        const vCodec = execFileSync(CFG.ffprobe, ["-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name", "-of", "default=nw=1:nk=1", tmpV], {{ encoding: "utf-8" }}).trim();
        const ffArgs = ["-y", "-loglevel", "error", "-i", tmpV, "-i", tmpA, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy"];
        if (vCodec === "hevc") ffArgs.push("-tag:v", "hvc1");
        ffArgs.push("-movflags", "+faststart", videoPath);
        execFileSync(CFG.ffmpeg, ffArgs, {{ timeout: 120000 }});
        await fs.rm(tmpV, {{ force: true }});
        await fs.rm(tmpA, {{ force: true }});
        const st = await fs.stat(videoPath);
        downloaded++;
        console.log(`  DOWNLOADED (DASH ${{vCodec}}+aac, ${{(st.size / 1024 / 1024).toFixed(1)}}MB) -> ${{videoPath}}`);
      }} else if (directCandidates.length > 0 || vodDirect.length > 0) {{
        const dlUrl = directCandidates[0]?.u || vodDirect.sort((a, b) => b.size - a.size)[0].name;
        execFileSync(CFG.curl, ["-fsSL", ...CURL_HEADERS, dlUrl, "-o", videoPath], {{ timeout: CFG.curlTimeoutMs }});
        const st = await fs.stat(videoPath);
        if (st.size > 500_000) {{
          downloaded++;
          console.log(`  DOWNLOADED (direct ${{(st.size / 1024 / 1024).toFixed(1)}}MB) -> ${{videoPath}}`);
        }}
      }} else {{
        console.log(`  WARN: No downloadable stream found (vids=${{info.vids.length}}, res=${{info.resEntries.length}})`);
      }}
    }} catch (err) {{
      console.log(`  ERR ${{it.slug}}: ${{err?.message?.slice(0, 220)}}`);
    }}
  }}

  if (i + 1 < CFG.targets.length) {{
    await new Promise((r) => setTimeout(r, CFG.paceMs));
  }}
}}

if (hitCaptcha) {{
  await task.handOff();
}} else {{
  await task.finish({{ keep: [] }});
}}
console.log(`INGEST_FETCH_DONE downloaded=${{downloaded}} hitCaptcha=${{hitCaptcha}}`);
"""

    proc = subprocess.run([ego, "nodejs"], input=js_script, text=True)
    if proc.returncode != 0:
        return proc.returncode

    if args.analyze or args.build_catalog:
        cat_ns = argparse.Namespace(
            archive_dir=str(archive_dir),
            manifest=args.manifest,
            credits=args.credits,
            analyze=args.analyze,
            jobs=args.jobs,
            title=args.title,
        )
        return cmd_catalog(cat_ns)
    return 0


def cmd_catalog(args: argparse.Namespace) -> int:
    archive_dir = Path(args.archive_dir).resolve()
    archive_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(archive_dir, 0o700)

    manifest_path = Path(args.manifest).resolve() if args.manifest else (archive_dir / "raw-favorites.json")
    raw_items: list[dict] = []
    if manifest_path.exists():
        raw_items = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        items_dir = archive_dir / "items"
        if items_dir.exists():
            for d in sorted(items_dir.iterdir()):
                if d.is_dir():
                    raw_items.append({"id": d.name, "slug": d.name, "url": ""})

    details: dict = {}
    det_path = archive_dir / "details-raw.json"
    if det_path.exists():
        details = json.loads(det_path.read_text(encoding="utf-8"))

    curated: dict = {}
    credits_path = Path(args.credits).resolve() if args.credits else (archive_dir / "credits-overrides.json")
    if credits_path.exists():
        curated = json.loads(credits_path.read_text(encoding="utf-8"))

    if args.analyze:
        to_analyze = []
        for it in raw_items:
            slug = it["slug"]
            vp = archive_dir / "items" / slug / "video.mp4"
            ad = archive_dir / "items" / slug / "analysis"
            aj = ad / "reference-analysis.json"
            if vp.exists() and vp.stat().st_size > 100_000 and not aj.exists():
                to_analyze.append((slug, vp, ad))

        def _run_one(item_tuple: tuple[str, Path, Path]) -> str:
            slug, vp, ad = item_tuple
            print(f"[analyze] start {slug}", flush=True)
            subprocess.run(
                [sys.executable, str(ANALYZER), str(vp), "--out-dir", str(ad)],
                check=False,
                stdout=subprocess.DEVNULL,
            )
            return slug

        if to_analyze:
            with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
                futs = [ex.submit(_run_one, t) for t in to_analyze]
                for fut in as_completed(futs):
                    print(f"[analyze] done  {fut.result()}", flush=True)

    catalog = []
    for it in raw_items:
        vid_id = str(it.get("id") or it["slug"])
        slug = it["slug"]
        cur = curated.get(vid_id) or curated.get(slug) or {}
        det = details.get(vid_id) or details.get(slug) or {}
        item_dir = archive_dir / "items" / slug
        item_dir.mkdir(parents=True, exist_ok=True)
        video_path = item_dir / "video.mp4"
        analysis_json = item_dir / "analysis" / "reference-analysis.json"

        caption = det.get("video_desc") or it.get("caption") or ""
        tags = sorted(set(re.findall(r"#([^\s#@]+)", caption)))
        pub_raw = det.get("publish_time", "")
        pub_date = normalize_publish_date(pub_raw)
        media = probe_video(video_path)

        ref_stats = None
        if analysis_json.exists():
            ra = json.loads(analysis_json.read_text(encoding="utf-8"))
            sheets_rel = []
            for p in ra.get("timeline_sheets", []):
                pp = Path(p)
                try:
                    sheets_rel.append(str(pp.relative_to(archive_dir)))
                except ValueError:
                    # Fallback if archive was moved after analysis
                    sheets_rel.append(f"items/{slug}/analysis/{pp.name}")
            ref_stats = {
                "cut_count": ra.get("cut_count"),
                "avg_shot_sec": ra.get("avg_shot_sec"),
                "micro_transition_frames": ra.get("micro_transition_frames"),
                "rapid_strobe_bursts": ra.get("rapid_strobe_bursts"),
                "luma_yavg_mean": ra.get("luma_yavg_mean"),
                "contrast_span_mean": ra.get("contrast_span_mean"),
                "sat_satavg_mean": ra.get("sat_satavg_mean"),
                "white_flash_frame_count": ra.get("white_flash_frame_count"),
                "black_dip_frame_count": ra.get("black_dip_frame_count"),
                "timeline_sheets": sheets_rel,
            }

        meta = {
            "slug": slug,
            "source_id": vid_id,
            "url": det.get("url") or it.get("url") or "",
            "song": cur.get("song") or (caption[:48] if caption else slug),
            "artist": cur.get("artist") or det.get("author_detail") or it.get("author") or "",
            "featuring": cur.get("featuring", []),
            "source_account": it.get("author") or det.get("author_detail") or "",
            "publish_date": pub_date,
            "publish_time_raw": pub_raw or None,
            "likes_display": it.get("metric"),
            "stats": det.get("stats", []),
            "style_cluster": cur.get("style_cluster") or it.get("style_cluster") or "uncategorized",
            "style_label": cur.get("style_label", ""),
            "credits": {
                "director": cur.get("director"),
                "creative_director": cur.get("creative_director"),
                "producer": cur.get("producer"),
                "dp": cur.get("dp"),
                "editor": cur.get("editor"),
                "colorist": cur.get("colorist"),
                "vj": cur.get("vj"),
                "aigc": cur.get("aigc"),
                "mastering": cur.get("mastering"),
                "production_house": cur.get("production_house"),
                "special_guests": cur.get("special_guests"),
            },
            "tags": tags,
            "caption_raw": caption,
            "downloaded": media is not None,
            "video_file": f"items/{slug}/video.mp4" if media else None,
            "media": media,
            "reference_analysis": ref_stats,
        }
        meta_path = item_dir / "meta.json"
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        meta_path.chmod(0o600)
        catalog.append(meta)

    cat_path = archive_dir / "catalog.json"
    cat_path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    cat_path.chmod(0o600)

    downloaded_n = sum(1 for x in catalog if x["downloaded"])
    title = args.title or f"Reference Study Archive (`{archive_dir.name}`)"
    lines = [
        f"# {title}",
        "",
        f"> 本地私有参考片拉片库（位于 Rosie gitignored 目录 `_satellites/` 下，永不入仓）。共收录 **{len(catalog)} 支作品**，本地无损原片 **{downloaded_n}/{len(catalog)}**。",
        "",
        "## 目录结构",
        "```text",
        f"_satellites/{archive_dir.name}/",
        "├── README.md               # 本总表（按风格脉络分组，含演职表、发布日期、规格与 Rosie 拉片指标）",
        "├── catalog.json            # 全量结构化 JSON 索引",
        "├── raw-favorites.json      # 原始采集清单（可选）",
        "├── details-raw.json        # 详情页可见字段缓存",
        "├── credits-overrides.json  # 人工/文案结构化演职表与风格分组（可选）",
        "└── items/<slug>/",
        "    ├── meta.json           # 单片完整演职表、日期、文案、媒体与光学指标",
        "    ├── video.mp4           # 本地无损原片",
        "    └── analysis/           # Rosie analyze_reference_mv.py 输出（切镜/频闪/亮度 + 时间轴缩略图）",
        "```",
        "",
        "## 全量总览（按风格脉络分组）",
        "",
    ]

    known_ids = {c[0] for c in DEFAULT_CLUSTERS}
    extra_clusters = []
    for x in catalog:
        cid = x["style_cluster"]
        if cid not in known_ids and cid not in [e[0] for e in extra_clusters]:
            extra_clusters.append((cid, x.get("style_label") or cid))

    idx = 0
    for cid, label in [*DEFAULT_CLUSTERS, *extra_clusters]:
        grp = [x for x in catalog if x["style_cluster"] == cid]
        if not grp:
            continue
        idx += 1
        lines.append(f"### {idx}. {label}")
        lines.append("")
        lines.append("| 作品 | 音乐人 | 导演 / 制作方 | 发布日期 | 赞数 | 规格 / 时长 | Rosie 拉片指标 (切镜 / 爆闪 / 亮度) | 本地文件 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for x in grp:
            cr = x["credits"]
            dir_parts = [p for p in [cr.get("director"), cr.get("production_house")] if p]
            if cr.get("aigc"):
                dir_parts.append(f"AIGC:{cr['aigc']}")
            dir_str = " / ".join(dir_parts) or "—"
            pub = (x.get("publish_date") or "—")[:10]
            likes = x.get("likes_display") or "—"
            m = x.get("media")
            spec = f"{m['width']}×{m['height']} · {m['duration_sec']:.0f}s ({m['size_mb']:.0f}MB)" if m else "待下载"
            ra = x.get("reference_analysis")
            an = (
                f"{ra['cut_count']}切 ({ra['avg_shot_sec']}s/镜) · 爆闪{ra['rapid_strobe_bursts']}组 · Y={ra['luma_yavg_mean']}"
                if ra
                else "—"
            )
            fcol = f"[video](items/{x['slug']}/video.mp4) · [meta](items/{x['slug']}/meta.json)" if m else f"[meta](items/{x['slug']}/meta.json)"
            lines.append(f"| **{x['song']}** | {x['artist']} | {dir_str} | {pub} | {likes} | {spec} | {an} | {fcol} |")
        lines.append("")

    readme_path = archive_dir / "README.md"
    readme_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    readme_path.chmod(0o600)
    print(f"BUILT ARCHIVE: {downloaded_n}/{len(catalog)} videos | catalog={cat_path} | readme={readme_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Rosie reference video ingest & local _satellites study archive builder.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_fetch = sub.add_parser("fetch", help="Fetch single or batch Douyin reference videos via logged-in EgoLite + lossless DASH mux")
    p_fetch.add_argument("--url", help="Single Douyin video URL or share link")
    p_fetch.add_argument("--slug", help="Item slug for single --url mode")
    p_fetch.add_argument("--manifest", help="Batch JSON array of {id, slug, url, ...}")
    p_fetch.add_argument("--archive-dir", default=str(ROSIE_ROOT / "_satellites" / "mv"), help="Local archive root (default: <rosie>/_satellites/mv)")
    p_fetch.add_argument("--credits", help="Optional curated credits JSON file")
    p_fetch.add_argument("--space-name", default="rosie-ref-ingest", help="EgoLite TaskSpace name")
    p_fetch.add_argument("--pace-sec", type=float, default=2.2, help="Polite delay between pages in seconds (default: 2.2)")
    p_fetch.add_argument("--curl-timeout", type=int, default=600, help="Max curl timeout per stream in seconds (default: 600)")
    p_fetch.add_argument("--force", action="store_true", help="Re-download even if video.mp4 already exists")
    p_fetch.add_argument("--analyze", action="store_true", help="Run Rosie analyze_reference_mv.py after downloading")
    p_fetch.add_argument("--build-catalog", action="store_true", help="Rebuild meta.json, catalog.json, and README.md after fetching")
    p_fetch.add_argument("--jobs", type=int, default=3, help="Parallel analysis workers (default: 3)")
    p_fetch.add_argument("--title", help="Custom title for archive README.md")
    p_fetch.set_defaults(func=cmd_fetch)

    p_cat = sub.add_parser("catalog", help="Rebuild meta.json, catalog.json, README.md, and optional parallel Rosie analysis")
    p_cat.add_argument("--archive-dir", default=str(ROSIE_ROOT / "_satellites" / "mv"), help="Local archive root")
    p_cat.add_argument("--manifest", help="Optional manifest JSON (defaults to <archive-dir>/raw-favorites.json)")
    p_cat.add_argument("--credits", help="Optional curated credits JSON (defaults to <archive-dir>/credits-overrides.json)")
    p_cat.add_argument("--analyze", action="store_true", help="Run analyze_reference_mv.py on videos missing analysis")
    p_cat.add_argument("--jobs", type=int, default=3, help="Parallel analysis workers (default: 3)")
    p_cat.add_argument("--title", help="Custom title for archive README.md")
    p_cat.set_defaults(func=cmd_catalog)

    p_mux = sub.add_parser("mux", help="Losslessly mux split DASH video + audio into faststart MP4 (HEVC hvc1 compatible)")
    p_mux.add_argument("--video", required=True, help="Split video stream file")
    p_mux.add_argument("--audio", required=True, help="Split audio stream file")
    p_mux.add_argument("--output", required=True, help="Output MP4 path")
    p_mux.set_defaults(func=cmd_mux)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
