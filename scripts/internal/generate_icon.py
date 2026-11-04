#!/usr/bin/env python3
"""Zero-dependency deterministic 256x256 RGBA PNG icon generator for agy-matt."""

from __future__ import annotations

import argparse
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path

REPO_ROOT: Path = Path(__file__).resolve().parent.parent.parent
DEFAULT_ICON_PATH: Path = REPO_ROOT / "icon.png"

PNG_SIGNATURE: bytes = b"\x89PNG\r\n\x1a\n"
ICON_WIDTH: int = 256
ICON_HEIGHT: int = 256
SAFE_MARGIN_PX: int = 28
CORNER_RADIUS_PX: int = 40
BORDER_WIDTH_PX: int = 6

COLOR_TRANSPARENT: bytes = bytes((0, 0, 0, 0))
COLOR_SLATE_BG: bytes = bytes((15, 23, 42, 255))
COLOR_SKY_BORDER: bytes = bytes((56, 189, 248, 255))
COLOR_MONOGRAM_FG: bytes = bytes((248, 250, 252, 255))


def _pack_png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    """Pack a PNG chunk per RFC 2083: CRC-32 covers chunk_type concatenated with payload, excluding length."""
    crc = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", crc)


def _pixel_rgba(x: int, y: int) -> bytes:
    min_bound = SAFE_MARGIN_PX
    max_bound = ICON_WIDTH - 1 - SAFE_MARGIN_PX
    if x < min_bound or x > max_bound or y < min_bound or y > max_bound:
        return COLOR_TRANSPARENT

    inner_min = min_bound + CORNER_RADIUS_PX
    inner_max = max_bound - CORNER_RADIUS_PX
    dx = max(0, inner_min - x, x - inner_max)
    dy = max(0, inner_min - y, y - inner_max)
    dist_sq = dx * dx + dy * dy
    if dist_sq > CORNER_RADIUS_PX * CORNER_RADIUS_PX:
        return COLOR_TRANSPARENT

    inner_radius = CORNER_RADIUS_PX - BORDER_WIDTH_PX
    if (
        x < min_bound + BORDER_WIDTH_PX
        or x > max_bound - BORDER_WIDTH_PX
        or y < min_bound + BORDER_WIDTH_PX
        or y > max_bound - BORDER_WIDTH_PX
        or dist_sq >= inner_radius * inner_radius
    ):
        return COLOR_SKY_BORDER

    in_left_stem = 68 <= x <= 91 and 74 <= y <= 174
    in_right_stem = 164 <= x <= 187 and 74 <= y <= 174
    in_left_diag = 74 <= y <= 138 and 80 <= x <= 128 and abs((x - 80) * 64 - (y - 74) * 48) <= 13 * 64
    in_right_diag = 74 <= y <= 138 and 127 <= x <= 175 and abs((175 - x) * 64 - (y - 74) * 48) <= 13 * 64
    if in_left_stem or in_right_stem or in_left_diag or in_right_diag:
        return COLOR_MONOGRAM_FG

    if 92 <= x <= 163 and 186 <= y <= 195:
        return COLOR_SKY_BORDER

    return COLOR_SLATE_BG


def _encode_icon_png_bytes() -> bytes:
    """Build deterministic PNG bytes omitting tIME/metadata chunks so SHA-256 never drifts."""
    ihdr_payload = struct.pack(">IIBBBBB", ICON_WIDTH, ICON_HEIGHT, 8, 6, 0, 0, 0)
    scanlines = bytearray()
    for y in range(ICON_HEIGHT):
        # RFC 2083 Section 4.1.3 requires each scanline to start with a 1-byte filter selector (0 = None).
        scanlines.append(0)
        for x in range(ICON_WIDTH):
            scanlines.extend(_pixel_rgba(x, y))

    compressed_idat = zlib.compress(bytes(scanlines), level=9)
    return (
        PNG_SIGNATURE
        + _pack_png_chunk(b"IHDR", ihdr_payload)
        + _pack_png_chunk(b"IDAT", compressed_idat)
        + _pack_png_chunk(b"IEND", b"")
    )


def _write_bytes_atomically(target: Path, payload: bytes) -> None:
    if target.exists():
        if target.is_dir():
            raise IsADirectoryError(f"Target output path is an existing directory: {target}")
        # POSIX os.replace checks parent directory permissions rather than target file mode,
        # so read-only locked target files must be rejected explicitly before staging.
        if (target.stat().st_mode & 0o222) == 0 or not os.access(target, os.W_OK):
            raise PermissionError(f"Permission denied: target file is read-only: {target}")

    parent_dir = target.parent
    parent_dir.mkdir(parents=True, exist_ok=True)

    tmp_fd, tmp_name = tempfile.mkstemp(prefix=".icon_", suffix=".tmp", dir=str(parent_dir))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(tmp_fd, "wb") as handle:
            handle.write(payload)
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, target)
    except BaseException:
        try:
            os.close(tmp_fd)
        except OSError:
            pass
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def generate_icon(output_path: Path | str = DEFAULT_ICON_PATH) -> Path:
    """Synthesize deterministic 256x256 8-bit RGBA PNG badge at output_path."""
    target = Path(output_path)
    png_bytes = _encode_icon_png_bytes()
    _write_bytes_atomically(target, png_bytes)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate deterministic 256x256 RGBA PNG badge for agy-matt."
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=DEFAULT_ICON_PATH,
        help=f"Output PNG file path (default: {DEFAULT_ICON_PATH})",
    )
    args = parser.parse_args(argv)
    try:
        generate_icon(args.output)
    except OSError as exc:
        print(f"OSError: failed to write icon to '{args.output}': {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
