#!/usr/bin/env python3
"""Decrypt NetEase Cloud Music (.ncm) files locally into lossless MP3/FLAC or 320kbps MP3.

Zero external Python dependencies (pure-Python FIPS-197 AES-128-ECB + C-speed streaming XOR).
Optionally uses local `ffmpeg` to embed metadata/cover art and transcode lossless audio
(FLAC/WAV/OGG/M4A) to MP3 when `--to-mp3` is requested.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

# Public NCM container constants
NCM_MAGIC = b"CTENFDAM"
CORE_KEY = bytes.fromhex("687a4852416d736f356b496e62617857")
META_KEY = bytes.fromhex("2331346c6a6b5f215c5d2630553c2728")
CHUNK_SIZE = 1024 * 1024  # 1 MiB (exact multiple of 256)

TRANSCODABLE_FORMATS = {"flac", "wav", "ogg", "m4a", "aac", "webm"}
TAGGABLE_FORMATS = {"mp3", "flac"}

# ---------------------------------------------------------------------------
# Pure-Python FIPS-197 AES-128-ECB decryption (only runs on <2 KB NCM headers)
# ---------------------------------------------------------------------------

_SBOX = (
    0x63, 0x7C, 0x77, 0x7B, 0xF2, 0x6B, 0x6F, 0xC5, 0x30, 0x01, 0x67, 0x2B, 0xFE, 0xD7, 0xAB, 0x76,
    0xCA, 0x82, 0xC9, 0x7D, 0xFA, 0x59, 0x47, 0xF0, 0xAD, 0xD4, 0xA2, 0xAF, 0x9C, 0xA4, 0x72, 0xC0,
    0xB7, 0xFD, 0x93, 0x26, 0x36, 0x3F, 0xF7, 0xCC, 0x34, 0xA5, 0xE5, 0xF1, 0x71, 0xD8, 0x31, 0x15,
    0x04, 0xC7, 0x23, 0xC3, 0x18, 0x96, 0x05, 0x9A, 0x07, 0x12, 0x80, 0xE2, 0xEB, 0x27, 0xB2, 0x75,
    0x09, 0x83, 0x2C, 0x1A, 0x1B, 0x6E, 0x5A, 0xA0, 0x52, 0x3B, 0xD6, 0xB3, 0x29, 0xE3, 0x2F, 0x84,
    0x53, 0xD1, 0x00, 0xED, 0x20, 0xFC, 0xB1, 0x5B, 0x6A, 0xCB, 0xBE, 0x39, 0x4A, 0x4C, 0x58, 0xCF,
    0xD0, 0xEF, 0xAA, 0xFB, 0x43, 0x4D, 0x33, 0x85, 0x45, 0xF9, 0x02, 0x7F, 0x50, 0x3C, 0x9F, 0xA8,
    0x51, 0xA3, 0x40, 0x8F, 0x92, 0x9D, 0x38, 0xF5, 0xBC, 0xB6, 0xDA, 0x21, 0x10, 0xFF, 0xF3, 0xD2,
    0xCD, 0x0C, 0x13, 0xEC, 0x5F, 0x97, 0x44, 0x17, 0xC4, 0xA7, 0x7E, 0x3D, 0x64, 0x5D, 0x19, 0x73,
    0x60, 0x81, 0x4F, 0xDC, 0x22, 0x2A, 0x90, 0x88, 0x46, 0xEE, 0xB8, 0x14, 0xDE, 0x5E, 0x0B, 0xDB,
    0xE0, 0x32, 0x3A, 0x0A, 0x49, 0x06, 0x24, 0x5C, 0xC2, 0xD3, 0xAC, 0x62, 0x91, 0x95, 0xE4, 0x79,
    0xE7, 0xC8, 0x37, 0x6D, 0x8D, 0xD5, 0x4E, 0xA9, 0x6C, 0x56, 0xF4, 0xEA, 0x65, 0x7A, 0xAE, 0x08,
    0xBA, 0x78, 0x25, 0x2E, 0x1C, 0xA6, 0xB4, 0xC6, 0xE8, 0xDD, 0x74, 0x1F, 0x4B, 0xBD, 0x8B, 0x8A,
    0x70, 0x3E, 0xB5, 0x66, 0x48, 0x03, 0xF6, 0x0E, 0x61, 0x35, 0x57, 0xB9, 0x86, 0xC1, 0x1D, 0x9E,
    0xE1, 0xF8, 0x98, 0x11, 0x69, 0xD9, 0x8E, 0x94, 0x9B, 0x1E, 0x87, 0xE9, 0xCE, 0x55, 0x28, 0xDF,
    0x8C, 0xA1, 0x89, 0x0D, 0xBF, 0xE6, 0x42, 0x68, 0x41, 0x99, 0x2D, 0x0F, 0xB0, 0x54, 0xBB, 0x16,
)
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i
_INV_SBOX = tuple(_INV_SBOX)
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _gf_mul(a: int, b: int) -> int:
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1B
        b >>= 1
    return p


_MUL9 = tuple(_gf_mul(i, 9) for i in range(256))
_MUL11 = tuple(_gf_mul(i, 11) for i in range(256))
_MUL13 = tuple(_gf_mul(i, 13) for i in range(256))
_MUL14 = tuple(_gf_mul(i, 14) for i in range(256))


def _expand_key_128(key: bytes) -> list[bytes]:
    if len(key) != 16:
        raise ValueError("AES-128 requires a 16-byte key")
    words = [list(key[i : i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 44):
        temp = words[i - 1][:]
        if i % 4 == 0:
            temp = [_SBOX[temp[1]] ^ _RCON[i // 4 - 1], _SBOX[temp[2]], _SBOX[temp[3]], _SBOX[temp[0]]]
        prev = words[i - 4]
        words.append([prev[j] ^ temp[j] for j in range(4)])
    return [bytes(sum(words[r * 4 : r * 4 + 4], [])) for r in range(11)]


def _decrypt_block_128(block: bytes, round_keys: list[bytes]) -> bytes:
    rk = round_keys[10]
    s = [block[i] ^ rk[i] for i in range(16)]
    for r in range(9, 0, -1):
        # InvShiftRows + InvSubBytes
        s = [
            _INV_SBOX[s[0]], _INV_SBOX[s[13]], _INV_SBOX[s[10]], _INV_SBOX[s[7]],
            _INV_SBOX[s[4]], _INV_SBOX[s[1]], _INV_SBOX[s[14]], _INV_SBOX[s[11]],
            _INV_SBOX[s[8]], _INV_SBOX[s[5]], _INV_SBOX[s[2]], _INV_SBOX[s[15]],
            _INV_SBOX[s[12]], _INV_SBOX[s[9]], _INV_SBOX[s[6]], _INV_SBOX[s[3]],
        ]
        # AddRoundKey
        rk = round_keys[r]
        s = [s[i] ^ rk[i] for i in range(16)]
        # InvMixColumns
        out = [0] * 16
        for c in range(0, 16, 4):
            a0, a1, a2, a3 = s[c], s[c + 1], s[c + 2], s[c + 3]
            out[c] = _MUL14[a0] ^ _MUL11[a1] ^ _MUL13[a2] ^ _MUL9[a3]
            out[c + 1] = _MUL9[a0] ^ _MUL14[a1] ^ _MUL11[a2] ^ _MUL13[a3]
            out[c + 2] = _MUL13[a0] ^ _MUL9[a1] ^ _MUL14[a2] ^ _MUL11[a3]
            out[c + 3] = _MUL11[a0] ^ _MUL13[a1] ^ _MUL9[a2] ^ _MUL14[a3]
        s = out
    # Final round
    s = [
        _INV_SBOX[s[0]], _INV_SBOX[s[13]], _INV_SBOX[s[10]], _INV_SBOX[s[7]],
        _INV_SBOX[s[4]], _INV_SBOX[s[1]], _INV_SBOX[s[14]], _INV_SBOX[s[11]],
        _INV_SBOX[s[8]], _INV_SBOX[s[5]], _INV_SBOX[s[2]], _INV_SBOX[s[15]],
        _INV_SBOX[s[12]], _INV_SBOX[s[9]], _INV_SBOX[s[6]], _INV_SBOX[s[3]],
    ]
    rk = round_keys[0]
    return bytes(s[i] ^ rk[i] for i in range(16))


def aes128_ecb_decrypt_unpad(ciphertext: bytes, key: bytes) -> bytes:
    if not ciphertext or len(ciphertext) % 16 != 0:
        raise ValueError(f"Invalid AES-128-ECB ciphertext length: {len(ciphertext)}")
    round_keys = _expand_key_128(key)
    plain = b"".join(_decrypt_block_128(ciphertext[i : i + 16], round_keys) for i in range(0, len(ciphertext), 16))
    pad = plain[-1]
    if pad < 1 or pad > 16 or plain[-pad:] != bytes([pad]) * pad:
        raise ValueError("Invalid PKCS#7 padding after AES decryption")
    return plain[:-pad]


# ---------------------------------------------------------------------------
# NCM container parsing & streaming XOR decryption
# ---------------------------------------------------------------------------


def build_ncm_key_box(key_data: bytes) -> bytes:
    if not key_data:
        raise ValueError("Empty RC4 key data")
    box = list(range(256))
    key_len = len(key_data)
    c = 0
    for i in range(256):
        c = (box[i] + c + key_data[i % key_len]) & 0xFF
        box[i], box[c] = box[c], box[i]
    out = bytearray(256)
    for i in range(256):
        j = (i + 1) & 0xFF
        v1 = box[j]
        v2 = box[(j + v1) & 0xFF]
        out[i] = box[(v1 + v2) & 0xFF]
    return bytes(out)


def detect_image_ext(data: bytes) -> str | None:
    if len(data) < 4:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:4] == b"\x89PNG":
        return "png"
    if data[:3] == b"GIF":
        return "gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def detect_audio_format(header: bytes, meta_format: str | None) -> str:
    if len(header) >= 12:
        if header[:4] == b"av3a" or b"av3a" in header[:12]:
            return "av3a"
        if header[:4] == b"fLaC":
            return "flac"
        if header[:4] == b"RIFF":
            return "wav"
        if header[:4] == b"OggS":
            return "ogg"
        if header[4:8] == b"ftyp":
            return "m4a"
        if header[:3] == b"ID3" or (header[0] == 0xFF and (header[1] & 0xE0) == 0xE0):
            return "mp3"
    if meta_format:
        cleaned = meta_format.strip().lower().lstrip(".")
        if cleaned:
            return cleaned
    return "mp3"


def parse_ncm_header(fh) -> tuple[bytes, dict[str, Any], bytes | None, str | None, int]:
    """Parse NCM header from an open binary file handle.

    Returns (key_box, metadata_dict, cover_bytes, cover_ext, audio_offset).
    """
    magic = fh.read(8)
    if magic != NCM_MAGIC:
        raise ValueError("Not a valid .ncm file (missing CTENFDAM magic)")
    fh.seek(2, os.SEEK_CUR)  # 2-byte reserved gap

    # 1. Key block
    key_len_raw = fh.read(4)
    if len(key_len_raw) < 4:
        raise ValueError("Truncated NCM key length")
    (key_len,) = struct.unpack("<I", key_len_raw)
    enc_key = fh.read(key_len)
    if len(enc_key) < key_len:
        raise ValueError("Truncated NCM key block")
    xored_key = bytes(b ^ 0x64 for b in enc_key)
    key_plain = aes128_ecb_decrypt_unpad(xored_key, CORE_KEY)
    if len(key_plain) <= 17:
        raise ValueError("Decrypted NCM key block is unexpectedly short")
    key_box = build_ncm_key_box(key_plain[17:])

    # 2. Metadata block
    meta_len_raw = fh.read(4)
    if len(meta_len_raw) < 4:
        raise ValueError("Truncated NCM metadata length")
    (meta_len,) = struct.unpack("<I", meta_len_raw)
    meta: dict[str, Any] = {}
    if meta_len > 0:
        enc_meta = fh.read(meta_len)
        if len(enc_meta) < meta_len:
            raise ValueError("Truncated NCM metadata block")
        xored_meta = bytes(b ^ 0x63 for b in enc_meta)
        b64_payload = xored_meta[22:]
        meta_cipher = base64.b64decode(b64_payload)
        meta_text = aes128_ecb_decrypt_unpad(meta_cipher, META_KEY).decode("utf-8", errors="replace")
        colon = meta_text.find(":")
        if colon != -1:
            prefix = meta_text[:colon]
            parsed = json.loads(meta_text[colon + 1 :])
            if prefix == "dj" and isinstance(parsed, dict) and isinstance(parsed.get("mainMusic"), dict):
                meta = parsed["mainMusic"]
            elif isinstance(parsed, dict):
                meta = parsed

    # 3. CRC32 (4) + gap (1) + image_frame_size (4) + image_size (4) = 13 bytes
    img_hdr = fh.read(13)
    if len(img_hdr) < 13:
        raise ValueError("Truncated NCM image header")
    image_frame_size = struct.unpack("<I", img_hdr[5:9])[0]
    image_size = struct.unpack("<I", img_hdr[9:13])[0]
    img_start = fh.tell()
    audio_offset = img_start + image_frame_size

    cover_bytes: bytes | None = None
    cover_ext: str | None = None
    actual_img_size = image_size if 0 < image_size <= image_frame_size else image_frame_size
    if actual_img_size > 0:
        candidate = fh.read(actual_img_size)
        ext = detect_image_ext(candidate)
        if ext:
            cover_bytes = candidate
            cover_ext = ext

    fh.seek(audio_offset, os.SEEK_SET)
    return key_box, meta, cover_bytes, cover_ext, audio_offset


def stream_xor_decrypt(src_fh, dst_fh, key_box: bytes) -> tuple[int, bytes]:
    """Decrypt NCM audio stream from current offset in src_fh into dst_fh.

    Returns (total_bytes_written, first_32_decrypted_bytes).
    """
    full_mask = key_box * (CHUNK_SIZE // 256)
    full_mask_int = int.from_bytes(full_mask, "little")
    total = 0
    header_sample = b""

    while True:
        chunk = src_fh.read(CHUNK_SIZE)
        if not chunk:
            break
        n = len(chunk)
        if n == CHUNK_SIZE:
            dec = (int.from_bytes(chunk, "little") ^ full_mask_int).to_bytes(n, "little")
        else:
            mask = (key_box * (n // 256 + 1))[:n]
            dec = (int.from_bytes(chunk, "little") ^ int.from_bytes(mask, "little")).to_bytes(n, "little")
        if not header_sample:
            header_sample = dec[:32]
        dst_fh.write(dec)
        total += n

    return total, header_sample


def extract_meta_fields(meta: dict[str, Any]) -> dict[str, str]:
    title = str(meta.get("musicName") or "").strip()
    album = str(meta.get("album") or "").strip()
    artists: list[str] = []
    raw_artists = meta.get("artist")
    if isinstance(raw_artists, list):
        for entry in raw_artists:
            if isinstance(entry, list) and entry and entry[0]:
                artists.append(str(entry[0]).strip())
            elif isinstance(entry, str) and entry.strip():
                artists.append(entry.strip())
    return {
        "title": title,
        "artist": " / ".join(a for a in artists if a),
        "album": album,
    }


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name).strip().strip(".")
    return cleaned or "untitled"


def finalize_with_ffmpeg(
    raw_audio: Path,
    final_output: Path,
    src_ext: str,
    target_ext: str,
    meta_fields: dict[str, str],
    cover_bytes: bytes | None,
    cover_ext: str | None,
    bitrate: str,
    keep_tags: bool,
    keep_cover: bool,
) -> tuple[bool, str | None]:
    """Remux (lossless) or transcode (to MP3) via FFmpeg with metadata & cover art."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        if src_ext != target_ext:
            raise RuntimeError("ffmpeg is required in PATH to transcode audio to MP3")
        shutil.move(str(raw_audio), str(final_output))
        return False, "ffmpeg not found; wrote raw decrypted audio without tag/cover rewrite"

    transcode = src_ext != target_ext
    has_meta = keep_tags and any(meta_fields.values())
    has_cover = keep_cover and cover_bytes is not None and cover_ext is not None

    if not transcode and not has_meta and not has_cover:
        shutil.move(str(raw_audio), str(final_output))
        return False, None

    if not transcode and src_ext not in TAGGABLE_FORMATS:
        shutil.move(str(raw_audio), str(final_output))
        return False, f"container '{src_ext}' written raw (metadata remux skipped)"

    with tempfile.TemporaryDirectory(prefix="rosie-ncm-") as tmpdir:
        tmp_out = Path(tmpdir) / f"out.{target_ext}"
        cmd = [ffmpeg, "-y", "-v", "error", "-i", str(raw_audio)]

        if has_cover and cover_bytes is not None and cover_ext is not None:
            cover_path = Path(tmpdir) / f"cover.{cover_ext}"
            cover_path.write_bytes(cover_bytes)
            cmd += ["-i", str(cover_path), "-map", "0:a:0", "-map", "1:v:0"]
            if cover_ext in ("jpg", "png"):
                cmd += ["-c:v", "copy"]
            else:
                cmd += ["-c:v", "mjpeg"]
            cmd += [
                "-disposition:v:0", "attached_pic",
                "-metadata:s:v", "title=Album cover",
                "-metadata:s:v", "comment=Cover (front)",
            ]
        else:
            cmd += ["-map", "0"]
            if not transcode:
                cmd += ["-c:v", "copy"]

        if transcode:
            cmd += ["-c:a", "libmp3lame", "-b:a", bitrate]
        else:
            cmd += ["-c:a", "copy"]

        if target_ext == "mp3":
            cmd += ["-id3v2_version", "3"]

        if keep_tags:
            for key in ("title", "artist", "album"):
                val = meta_fields.get(key)
                if val:
                    cmd += ["-metadata", f"{key}={val}"]

        cmd.append(str(tmp_out))
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            if transcode:
                raise RuntimeError(f"ffmpeg transcode failed: {proc.stderr.strip()}")
            shutil.move(str(raw_audio), str(final_output))
            return False, f"ffmpeg remux warning (wrote raw audio): {proc.stderr.strip()}"

        shutil.move(str(tmp_out), str(final_output))
        return transcode, None


def collect_ncm_files(inputs: list[str], recursive: bool) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for raw in inputs:
        p = Path(raw).expanduser().resolve()
        if p.is_file():
            if p.suffix.lower() == ".ncm" and p not in seen:
                seen.add(p)
                found.append(p)
        elif p.is_dir():
            it = p.rglob("*") if recursive else p.iterdir()
            for child in sorted(it):
                if child.is_file() and child.suffix.lower() == ".ncm":
                    rp = child.resolve()
                    if rp not in seen:
                        seen.add(rp)
                        found.append(rp)
    return found


def convert_one(
    ncm_path: Path,
    out_dir: Path | None,
    to_mp3: bool,
    bitrate: str,
    keep_tags: bool,
    keep_cover: bool,
    extract_cover: bool,
    name_from_meta: bool,
    overwrite: bool,
    dry_run: bool,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    dest_dir = (out_dir or ncm_path.parent).resolve()

    with ncm_path.open("rb") as fh:
        key_box, meta, cover_bytes, cover_ext, audio_offset = parse_ncm_header(fh)
        meta_fields = extract_meta_fields(meta)

        # Peek first 32 bytes to detect real format without writing anything yet
        peek_enc = fh.read(32)
        peek_dec = bytes(peek_enc[i] ^ key_box[i & 255] for i in range(len(peek_enc)))
        src_ext = detect_audio_format(peek_dec, meta.get("format"))
        will_transcode = to_mp3 and src_ext in TRANSCODABLE_FORMATS
        target_ext = "mp3" if will_transcode else src_ext

        if name_from_meta and meta_fields["title"]:
            artist_for_name = meta_fields["artist"].replace(" / ", ", ")
            stem = f"{artist_for_name} - {meta_fields['title']}" if artist_for_name else meta_fields["title"]
            stem = sanitize_filename(stem)
        else:
            stem = ncm_path.stem

        final_output = dest_dir / f"{stem}.{target_ext}"
        cover_output = (dest_dir / f"{stem}.{cover_ext}") if (extract_cover and cover_bytes and cover_ext) else None

        if dry_run:
            return {
                "input": str(ncm_path),
                "output": str(final_output),
                "status": "dry_run",
                "source_format": src_ext,
                "output_format": target_ext,
                "transcode": will_transcode,
                "has_embedded_cover": cover_bytes is not None,
                "metadata": meta_fields,
            }

        if final_output.exists() and not overwrite:
            return {
                "input": str(ncm_path),
                "output": str(final_output),
                "status": "skipped_exists",
                "source_format": src_ext,
                "output_format": target_ext,
                "size_bytes": final_output.stat().st_size,
                "metadata": meta_fields,
            }

        dest_dir.mkdir(parents=True, exist_ok=True)
        fh.seek(audio_offset, os.SEEK_SET)

        with tempfile.TemporaryDirectory(prefix="rosie-ncm-raw-") as raw_tmp:
            raw_audio = Path(raw_tmp) / f"raw.{src_ext}"
            with raw_audio.open("wb") as out_fh:
                raw_bytes, _ = stream_xor_decrypt(fh, out_fh, key_box)

            transcoded, warning = finalize_with_ffmpeg(
                raw_audio=raw_audio,
                final_output=final_output,
                src_ext=src_ext,
                target_ext=target_ext,
                meta_fields=meta_fields,
                cover_bytes=cover_bytes,
                cover_ext=cover_ext,
                bitrate=bitrate,
                keep_tags=keep_tags,
                keep_cover=keep_cover,
            )

        if cover_output is not None and cover_bytes is not None:
            if overwrite or not cover_output.exists():
                cover_output.write_bytes(cover_bytes)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    result: dict[str, Any] = {
        "input": str(ncm_path),
        "output": str(final_output),
        "status": "ok",
        "source_format": src_ext,
        "output_format": target_ext,
        "transcoded": transcoded,
        "raw_bytes": raw_bytes,
        "output_bytes": final_output.stat().st_size,
        "has_embedded_cover": cover_bytes is not None,
        "elapsed_ms": elapsed_ms,
        "metadata": meta_fields,
    }
    if cover_output is not None:
        result["cover_output"] = str(cover_output)
    if warning:
        result["warning"] = warning
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Decrypt NetEase Cloud Music (.ncm) files locally into MP3/FLAC (zero upload, zero pip deps)."
    )
    parser.add_argument("inputs", nargs="+", help="One or more .ncm files or directories containing .ncm files")
    parser.add_argument("-o", "--out-dir", default=None, help="Output directory (defaults to each input file's directory)")
    parser.add_argument("--recursive", "-r", action="store_true", help="Recursively scan directories for .ncm files")
    parser.add_argument("--to-mp3", action="store_true", help="Transcode lossless outputs (FLAC/WAV/OGG/M4A) to MP3 via FFmpeg")
    parser.add_argument("--bitrate", default="320k", help="MP3 bitrate when --to-mp3 is used (default: 320k)")
    parser.add_argument("--no-tags", action="store_true", help="Skip rewriting title/artist/album tags via FFmpeg")
    parser.add_argument("--no-cover", action="store_true", help="Skip embedding cover art into output audio")
    parser.add_argument("--extract-cover", action="store_true", help="Also write embedded cover image next to output audio")
    parser.add_argument("--name-from-meta", action="store_true", help="Name output files as 'Artist - Title.<ext>' from NCM metadata")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing output files")
    parser.add_argument("--dry-run", action="store_true", help="Inspect NCM headers and planned outputs without writing files")
    args = parser.parse_args()

    files = collect_ncm_files(args.inputs, recursive=args.recursive)
    if not files:
        print(json.dumps({"count": 0, "items": [], "error": "No .ncm files found"}, ensure_ascii=False, indent=2))
        return 1

    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else None
    items: list[dict[str, Any]] = []
    failed = 0

    for ncm_path in files:
        try:
            item = convert_one(
                ncm_path=ncm_path,
                out_dir=out_dir,
                to_mp3=args.to_mp3,
                bitrate=args.bitrate,
                keep_tags=not args.no_tags,
                keep_cover=not args.no_cover,
                extract_cover=args.extract_cover,
                name_from_meta=args.name_from_meta,
                overwrite=args.overwrite,
                dry_run=args.dry_run,
            )
            items.append(item)
        except Exception as exc:
            failed += 1
            items.append({"input": str(ncm_path), "status": "error", "error": str(exc)})

    summary = {
        "count": len(files),
        "succeeded": sum(1 for x in items if x["status"] == "ok"),
        "skipped": sum(1 for x in items if x["status"] == "skipped_exists"),
        "dry_run": sum(1 for x in items if x["status"] == "dry_run"),
        "failed": failed,
        "items": items,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
