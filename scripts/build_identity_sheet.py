#!/usr/bin/env python3
"""Build zero-clipping candidate contact sheets and neural-matted Isolated Base Identity Sheets.

Subcommands:
  candidates  Build a numbered, zero-clipping contact sheet from raw candidate photos/frames
              so a human can pick clean, unobstructed angles (never crops heads, chins, or shoes).
  matte       Run macOS Apple Vision neural person-only matting (hair-strand accurate, zero pip deps)
              on selected images and output transparent RGBA PNG cutouts.
  build       End-to-end Layer-1 Base Identity Sheet builder: optional neural person matting +
              bbox trim + uniform proportional scaling (upscales small crisp headshots so all
              panels share consistent scale) onto neutral studio grey (#383A3F).

Requires Python 3.10+ and Pillow (`uv run --with pillow python3 scripts/build_identity_sheet.py ...`).
Neural person matting uses native macOS 14+ Vision (`swiftc`) and automatically falls back when
`--no-matte` is passed or `swiftc` is unavailable.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp", ".tif", ".tiff"}

SWIFT_MATTE_SOURCE = r"""
import Foundation
import Vision
import CoreImage
import AppKit

let args = Array(CommandLine.arguments.dropFirst())
if args.count < 2 || args.count % 2 != 0 {
    fputs("Usage: rosie_person_matte in1 out1 [in2 out2 ...]\n", stderr)
    exit(1)
}

let ctx = CIContext()

for i in stride(from: 0, to: args.count, by: 2) {
    let inURL = URL(fileURLWithPath: args[i])
    let outURL = URL(fileURLWithPath: args[i + 1])

    guard let ciOrig = CIImage(contentsOf: inURL) else {
        fputs("ERR load \(inURL.path)\n", stderr)
        continue
    }
    let orient = Int32((ciOrig.properties[kCGImagePropertyOrientation as String] as? UInt32) ?? 1)
    let ciImage = ciOrig.oriented(forExifOrientation: orient)
    let handler = VNImageRequestHandler(ciImage: ciImage, options: [:])

    let personReq = VNGeneratePersonSegmentationRequest()
    personReq.qualityLevel = .accurate
    personReq.outputPixelFormat = kCVPixelFormatType_OneComponent8

    let fgReq = VNGenerateForegroundInstanceMaskRequest()

    do {
        try handler.perform([personReq, fgReq])
        var finalMask: CIImage? = nil

        if let pRes = personReq.results?.first {
            let pMaskRaw = CIImage(cvPixelBuffer: pRes.pixelBuffer)
            let sx = ciImage.extent.width / pMaskRaw.extent.width
            let sy = ciImage.extent.height / pMaskRaw.extent.height
            let pMask = pMaskRaw.transformed(by: CGAffineTransform(scaleX: sx, y: sy))
                .cropped(to: ciImage.extent)

            if let fgRes = fgReq.results?.first, !fgRes.allInstances.isEmpty {
                let fgBuf = try fgRes.generateScaledMaskForImage(forInstances: fgRes.allInstances, from: handler)
                let fgMask = CIImage(cvPixelBuffer: fgBuf).cropped(to: ciImage.extent)
                let pSoft = pMask
                    .applyingFilter("CIMorphologyMaximum", parameters: [kCIInputRadiusKey: 6.0])
                    .applyingFilter("CIGaussianBlur", parameters: [kCIInputRadiusKey: 3.0])
                    .cropped(to: ciImage.extent)
                finalMask = fgMask.applyingFilter("CIMultiplyCompositing", parameters: [kCIInputBackgroundImageKey: pSoft])
            } else {
                finalMask = pMask
            }
        }

        guard let mask = finalMask else {
            fputs("ERR no mask for \(inURL.path)\n", stderr)
            continue
        }

        let clearBg = CIImage(color: .clear).cropped(to: ciImage.extent)
        let cutout = ciImage.applyingFilter("CIBlendWithMask", parameters: [
            kCIInputBackgroundImageKey: clearBg,
            kCIInputMaskImageKey: mask,
        ])
        guard let cgImg = ctx.createCGImage(cutout, from: ciImage.extent) else { continue }
        let rep = NSBitmapImageRep(cgImage: cgImg)
        if let png = rep.representation(using: .png, properties: [:]) {
            try png.write(to: outURL)
            print("OK \(outURL.lastPathComponent) (\(cgImg.width)x\(cgImg.height))")
        }
    } catch {
        fputs("ERR \(inURL.lastPathComponent): \(error)\n", stderr)
    }
}
"""


def require_pillow():
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageOps  # noqa: F401
        return Image, ImageDraw, ImageFont, ImageOps
    except ImportError:
        sys.exit(
            "Pillow is required. Run via: uv run --with pillow python3 scripts/build_identity_sheet.py ..."
        )


def parse_hex_color(value: str) -> tuple[int, int, int]:
    h = value.strip().lstrip("#")
    if len(h) != 6:
        raise ValueError(f"Expected 6-digit hex color like #383A3F, got: {value}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def load_font(ImageFont, size: int):
    for candidate in (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                pass
    return ImageFont.load_default()


def collect_images(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            for child in sorted(p.iterdir()):
                if child.is_file() and child.suffix.lower() in IMAGE_EXTS and not child.name.startswith("."):
                    out.append(child)
        elif p.is_file():
            out.append(p)
        else:
            sys.exit(f"Input path not found: {p}")
    if not out:
        sys.exit("No input images found.")
    return out


def ensure_matte_binary() -> Path:
    if platform.system() != "Darwin" or not shutil.which("swiftc"):
        sys.exit(
            "Apple Vision neural person matting requires macOS with `swiftc` in PATH. "
            "Pass `--no-matte` to assemble without background removal."
        )
    digest = hashlib.sha256(SWIFT_MATTE_SOURCE.encode("utf-8")).hexdigest()[:12]
    cache_dir = Path(tempfile.gettempdir()) / "rosie_vision_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    bin_path = cache_dir / f"rosie_person_matte_{digest}"
    if bin_path.exists():
        return bin_path
    src_path = cache_dir / f"rosie_person_matte_{digest}.swift"
    src_path.write_text(SWIFT_MATTE_SOURCE.strip() + "\n", encoding="utf-8")
    proc = subprocess.run(
        ["swiftc", "-O", str(src_path), "-o", str(bin_path)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        sys.exit(f"Failed to compile Apple Vision matte helper:\n{proc.stderr}")
    return bin_path


def run_person_matte(inputs: list[Path], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    bin_path = ensure_matte_binary()
    pairs: list[str] = []
    outputs: list[Path] = []
    for idx, src in enumerate(inputs, 1):
        dst = out_dir / f"cut-{idx:02d}-{src.stem}.png"
        pairs.extend([str(src), str(dst)])
        outputs.append(dst)
    proc = subprocess.run([str(bin_path), *pairs], capture_output=True, text=True)
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.returncode != 0:
        sys.exit(f"Vision matting failed:\n{proc.stderr}")
    missing = [p for p in outputs if not p.exists()]
    if missing:
        sys.exit(f"Vision matting produced no output for: {[m.name for m in missing]}")
    return outputs


def scale_to_fit(img, target_w: int, target_h: int, Image):
    """Proportional fit that ALSO upscales small crisp crops (unlike PIL.Image.thumbnail)."""
    w, h = img.size
    if w <= 0 or h <= 0:
        return img
    scale = min(target_w / w, target_h / h)
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    return img.resize((nw, nh), Image.Resampling.LANCZOS)


def trim_alpha_bbox(rgba_img, pad_ratio: float = 0.03):
    alpha = rgba_img.getchannel("A")
    # Ignore near-zero alpha fringe (< 12) when finding true subject bounds
    mask = alpha.point(lambda a: 255 if a >= 12 else 0)
    bbox = mask.getbbox()
    if not bbox:
        return rgba_img
    x0, y0, x1, y1 = bbox
    bw, bh = x1 - x0, y1 - y0
    pad_x = int(round(bw * pad_ratio))
    pad_y = int(round(bh * pad_ratio))
    w, h = rgba_img.size
    return rgba_img.crop((max(0, x0 - pad_x), max(0, y0 - pad_y), min(w, x1 + pad_x), min(h, y1 + pad_y)))


def cmd_candidates(args: argparse.Namespace) -> int:
    Image, ImageDraw, ImageFont, ImageOps = require_pillow()
    images = collect_images(args.inputs)
    cols = max(1, args.cols)
    rows = math.ceil(len(images) / cols)
    gap = args.gap
    label_h = 34
    cell_w, cell_h = args.cell_w, args.cell_h
    bg = parse_hex_color(args.bg)

    canvas_w = gap + cols * (cell_w + gap)
    canvas_h = gap + rows * (cell_h + label_h + gap)
    sheet = Image.new("RGB", (canvas_w, canvas_h), bg)
    draw = ImageDraw.Draw(sheet)
    font = load_font(ImageFont, 18)

    manifest = []
    for idx, img_path in enumerate(images, 1):
        r, c = divmod(idx - 1, cols)
        x0 = gap + c * (cell_w + gap)
        y0 = gap + r * (cell_h + label_h + gap)

        with Image.open(img_path) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGB")
            orig_w, orig_h = im.size
            # Zero-clipping contain fit: preserves full head, chin, ears, and shoes
            fitted = scale_to_fit(im, cell_w, cell_h, Image)

        draw.rectangle([x0, y0, x0 + cell_w, y0 + cell_h], fill=(28, 30, 34))
        px = x0 + (cell_w - fitted.width) // 2
        py = y0 + (cell_h - fitted.height) // 2
        sheet.paste(fitted, (px, py))

        label = f"#{idx:02d}  {orig_w}x{orig_h}  {img_path.stem[:24]}"
        draw.rectangle([x0, y0 + cell_h, x0 + cell_w, y0 + cell_h + label_h], fill=(18, 20, 24))
        draw.text((x0 + 8, y0 + cell_h + 7), label, fill=(235, 238, 244), font=font)
        manifest.append({"id": f"{idx:02d}", "path": str(img_path), "width": orig_w, "height": orig_h})

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=94)
    print(f"Saved candidate contact sheet ({len(images)} items, {canvas_w}x{canvas_h}): {out_path}")

    if args.manifest:
        mpath = Path(args.manifest)
        mpath.parent.mkdir(parents=True, exist_ok=True)
        mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Saved manifest: {mpath}")
    return 0


def cmd_matte(args: argparse.Namespace) -> int:
    images = collect_images(args.inputs)
    outputs = run_person_matte(images, Path(args.out_dir))
    print(f"Matted {len(outputs)} cutouts into: {args.out_dir}")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    Image, ImageDraw, ImageFont, ImageOps = require_pillow()
    images = collect_images(args.inputs)

    if args.no_matte:
        panel_sources = images
    else:
        cutouts_dir = Path(args.cutouts_dir) if args.cutouts_dir else Path(args.out).with_suffix("") .parent / "cutouts"
        panel_sources = run_person_matte(images, cutouts_dir)

    cols = max(1, args.cols)
    rows = math.ceil(len(panel_sources) / cols)
    gap = args.gap
    cell_w, cell_h = args.cell_w, args.cell_h
    pad = args.pad
    bg = parse_hex_color(args.bg)

    canvas_w = gap + cols * (cell_w + gap)
    canvas_h = gap + rows * (cell_h + gap)
    sheet = Image.new("RGB", (canvas_w, canvas_h), bg)
    draw = ImageDraw.Draw(sheet)
    font = load_font(ImageFont, 20)

    inner_w = max(32, cell_w - 2 * pad)
    inner_h = max(32, cell_h - 2 * pad)

    for idx, src in enumerate(panel_sources, 1):
        r, c = divmod(idx - 1, cols)
        x0 = gap + c * (cell_w + gap)
        y0 = gap + r * (cell_h + gap)

        with Image.open(src) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGBA")
            if not args.no_matte:
                im = trim_alpha_bbox(im, pad_ratio=0.02)
            # Uniform proportional scaling (explicitly upscales smaller crisp headshots)
            fitted = scale_to_fit(im, inner_w, inner_h, Image)

        px = x0 + (cell_w - fitted.width) // 2
        # Anchor subjects slightly bottom-aligned so shoulders/feet sit naturally in frame
        py = y0 + cell_h - pad - fitted.height if not args.no_matte else y0 + (cell_h - fitted.height) // 2
        sheet.paste(fitted, (px, py), fitted)

        if not args.no_badges:
            badge = f"{idx:02d}"
            draw.rectangle([x0 + 10, y0 + 10, x0 + 50, y0 + 38], fill=(24, 26, 30))
            draw.text((x0 + 18, y0 + 13), badge, fill=(215, 220, 228), font=font)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=95)
    print(f"Saved Base Identity Sheet ({len(panel_sources)} panels, {canvas_w}x{canvas_h}): {out_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Build zero-clipping candidate sheets and neural-matted Base Identity Sheets.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_cand = sub.add_parser("candidates", help="Build a numbered zero-clipping candidate contact sheet")
    p_cand.add_argument("inputs", nargs="+", help="Image files or directories of raw candidate frames")
    p_cand.add_argument("--out", required=True, help="Output contact sheet path (.jpg/.png)")
    p_cand.add_argument("--manifest", help="Optional JSON manifest mapping #id to source path")
    p_cand.add_argument("--cols", type=int, default=5)
    p_cand.add_argument("--cell-w", type=int, default=420)
    p_cand.add_argument("--cell-h", type=int, default=420)
    p_cand.add_argument("--gap", type=int, default=14)
    p_cand.add_argument("--bg", default="#1A1C20")
    p_cand.set_defaults(func=cmd_candidates)

    p_matte = sub.add_parser("matte", help="Run macOS Apple Vision person matting on images")
    p_matte.add_argument("inputs", nargs="+", help="Selected image files or directory")
    p_matte.add_argument("--out-dir", required=True, help="Directory for transparent RGBA cutout PNGs")
    p_matte.set_defaults(func=cmd_matte)

    p_build = sub.add_parser("build", help="Matte + uniformly scale selected photos into a Base Identity Sheet")
    p_build.add_argument("inputs", nargs="+", help="Selected image files or directory (in panel order)")
    p_build.add_argument("--out", required=True, help="Output Base Identity Sheet path (.jpg/.png)")
    p_build.add_argument("--cutouts-dir", help="Optional directory to keep individual transparent cutout PNGs")
    p_build.add_argument("--cols", type=int, default=4)
    p_build.add_argument("--cell-w", type=int, default=600)
    p_build.add_argument("--cell-h", type=int, default=590)
    p_build.add_argument("--pad", type=int, default=20)
    p_build.add_argument("--gap", type=int, default=14)
    p_build.add_argument("--bg", default="#383A3F", help="Uniform neutral studio grey background hex")
    p_build.add_argument("--no-matte", action="store_true", help="Skip Apple Vision matting and assemble raw frames")
    p_build.add_argument("--no-badges", action="store_true", help="Omit small numeric panel badges")
    p_build.set_defaults(func=cmd_build)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
