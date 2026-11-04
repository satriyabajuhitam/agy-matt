#!/usr/bin/env python3
"""Behavioral tests for scripts/internal/generate_icon.py and deterministic icon.png asset.

Covers scenarios [MANIFEST-02], [EDGE-MANIFEST-01], and [ERR-MANIFEST-02].
"""

from __future__ import annotations

import ast
import hashlib
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

REPO_ROOT: Path = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.generate_icon import DEFAULT_ICON_PATH, generate_icon

PNG_SIGNATURE: bytes = b"\x89PNG\r\n\x1a\n"
EXPECTED_WIDTH: int = 256
EXPECTED_HEIGHT: int = 256
EXPECTED_BIT_DEPTH: int = 8
EXPECTED_COLOR_TYPE_RGBA: int = 6
MAX_ICON_BYTES: int = 15360
SAFE_ZONE_MARGIN_PX: int = 26


def _paeth_predictor(left: int, above: int, upper_left: int) -> int:
    estimate = left + above - upper_left
    dist_left = abs(estimate - left)
    dist_above = abs(estimate - above)
    dist_upper_left = abs(estimate - upper_left)
    if dist_left <= dist_above and dist_left <= dist_upper_left:
        return left
    if dist_above <= dist_upper_left:
        return above
    return upper_left


def _decode_rgba_png(
    raw_bytes: bytes,
) -> tuple[tuple[int, int, int, int, int, int, int], list[tuple[bytes, bytes]], list[list[tuple[int, int, int, int]]]]:
    """Independently parse PNG binary chunks and reconstruct 8-bit RGBA scanlines per RFC 2083."""
    if not raw_bytes.startswith(PNG_SIGNATURE):
        raise ValueError("Missing 8-byte PNG signature")

    offset = len(PNG_SIGNATURE)
    chunks: list[tuple[bytes, bytes]] = []
    while offset < len(raw_bytes):
        if offset + 8 > len(raw_bytes):
            raise ValueError("Truncated PNG chunk header")
        length, chunk_type = struct.unpack(">I4s", raw_bytes[offset : offset + 8])
        offset += 8
        if offset + length + 4 > len(raw_bytes):
            raise ValueError(f"Truncated PNG chunk body for {chunk_type!r}")
        chunk_data = raw_bytes[offset : offset + length]
        offset += length
        (expected_crc,) = struct.unpack(">I", raw_bytes[offset : offset + 4])
        offset += 4
        actual_crc = zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise ValueError(f"CRC mismatch in chunk {chunk_type!r}: {actual_crc:#x} != {expected_crc:#x}")
        chunks.append((chunk_type, chunk_data))
        if chunk_type == b"IEND":
            break

    if offset != len(raw_bytes):
        raise ValueError("Trailing bytes after IEND chunk")
    if not chunks or chunks[0][0] != b"IHDR":
        raise ValueError("First chunk must be IHDR")
    if chunks[-1][0] != b"IEND" or chunks[-1][1] != b"":
        raise ValueError("Final chunk must be empty IEND")

    ihdr = struct.unpack(">IIBBBBB", chunks[0][1])
    width, height, bit_depth, color_type, compression, filter_method, interlace = ihdr
    if (bit_depth, color_type, compression, filter_method, interlace) != (8, 6, 0, 0, 0):
        return ihdr, chunks, []

    idat_compressed = b"".join(data for ctype, data in chunks if ctype == b"IDAT")
    decompressed = zlib.decompress(idat_compressed)
    stride = width * 4
    expected_scanline_bytes = height * (1 + stride)
    if len(decompressed) != expected_scanline_bytes:
        raise ValueError(f"Decompressed IDAT size {len(decompressed)} != {expected_scanline_bytes}")

    pixels: list[list[tuple[int, int, int, int]]] = []
    prev_row = bytearray(stride)
    pos = 0
    for _ in range(height):
        filter_type = decompressed[pos]
        pos += 1
        raw_row = decompressed[pos : pos + stride]
        pos += stride
        recon = bytearray(stride)
        for idx in range(stride):
            raw_val = raw_row[idx]
            left = recon[idx - 4] if idx >= 4 else 0
            above = prev_row[idx]
            upper_left = prev_row[idx - 4] if idx >= 4 else 0
            if filter_type == 0:
                recon[idx] = raw_val
            elif filter_type == 1:
                recon[idx] = (raw_val + left) & 0xFF
            elif filter_type == 2:
                recon[idx] = (raw_val + above) & 0xFF
            elif filter_type == 3:
                recon[idx] = (raw_val + ((left + above) >> 1)) & 0xFF
            elif filter_type == 4:
                recon[idx] = (raw_val + _paeth_predictor(left, above, upper_left)) & 0xFF
            else:
                raise ValueError(f"Unsupported PNG filter type {filter_type}")

        row_pixels: list[tuple[int, int, int, int]] = [
            (recon[col * 4], recon[col * 4 + 1], recon[col * 4 + 2], recon[col * 4 + 3])
            for col in range(width)
        ]
        pixels.append(row_pixels)
        prev_row = recon

    return ihdr, chunks, pixels


class TestGenerateIconContract(unittest.TestCase):
    """Public-seam behavioral tests for zero-dependency 256x256 RGBA icon generation."""

    def test_manifest_02_generate_icon_creates_valid_256_rgba_png_with_safe_zone(self) -> None:
        """[MANIFEST-02] generate_icon synthesizes <15KB 256x256 8-bit RGBA PNG with >=26px transparent margin."""
        self.assertEqual(DEFAULT_ICON_PATH, REPO_ROOT / "icon.png")

        with tempfile.TemporaryDirectory() as tmp:
            target_path = Path(tmp) / "icon.png"
            returned_path = generate_icon(target_path)

            self.assertEqual(returned_path, target_path)
            self.assertTrue(target_path.is_file(), "Expected generate_icon() to create icon.png file on disk")

            raw = target_path.read_bytes()
            self.assertGreaterEqual(len(raw), 26)
            self.assertLess(len(raw), MAX_ICON_BYTES)
            self.assertTrue(raw.startswith(PNG_SIGNATURE))

            ihdr, chunks, pixels = _decode_rgba_png(raw)
            width, height, bit_depth, color_type, compression, filter_method, interlace = ihdr
            self.assertEqual((width, height), (EXPECTED_WIDTH, EXPECTED_HEIGHT))
            self.assertEqual(bit_depth, EXPECTED_BIT_DEPTH)
            self.assertEqual(color_type, EXPECTED_COLOR_TYPE_RGBA)
            self.assertEqual((compression, filter_method, interlace), (0, 0, 0))

            chunk_types = [ctype for ctype, _ in chunks]
            self.assertNotIn(b"tIME", chunk_types)

            opaque_interior_colors: set[tuple[int, int, int]] = set()
            opaque_interior_count = 0
            for y in range(EXPECTED_HEIGHT):
                for x in range(EXPECTED_WIDTH):
                    r, g, b, alpha = pixels[y][x]
                    in_outer_safe_zone = (
                        x < SAFE_ZONE_MARGIN_PX
                        or x >= EXPECTED_WIDTH - SAFE_ZONE_MARGIN_PX
                        or y < SAFE_ZONE_MARGIN_PX
                        or y >= EXPECTED_HEIGHT - SAFE_ZONE_MARGIN_PX
                    )
                    if in_outer_safe_zone:
                        self.assertEqual(
                            alpha,
                            0,
                            f"Outer safe-zone pixel ({x}, {y}) must be completely transparent (alpha == 0), got {alpha}",
                        )
                    elif alpha == 255:
                        opaque_interior_count += 1
                        opaque_interior_colors.add((r, g, b))

            self.assertGreater(
                opaque_interior_count,
                10000,
                "Interior badge region must contain substantial opaque branding pixels",
            )
            self.assertGreaterEqual(
                len(opaque_interior_colors),
                2,
                "Interior branding must contain distinct foreground and background colors",
            )
            luminances = [0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in opaque_interior_colors]
            self.assertGreater(
                max(luminances) - min(luminances),
                120.0,
                "Interior branding must provide high luminance contrast between foreground and background",
            )

    def test_edge_manifest_01_cli_and_default_icon_deterministic_idempotency(self) -> None:
        """[EDGE-MANIFEST-01] CLI and repeated generate_icon runs produce identical SHA-256 and clean git status."""
        script_path = REPO_ROOT / "scripts" / "internal" / "generate_icon.py"
        self.assertTrue(script_path.is_file())
        self.assertTrue(os.access(script_path, os.X_OK), "generate_icon.py must be executable (+x)")

        source_text = script_path.read_text(encoding="utf-8")
        self.assertTrue(source_text.startswith("#!/usr/bin/env python3\n"))

        allowed_imports = {"__future__", "argparse", "os", "pathlib", "struct", "sys", "tempfile", "zlib"}
        parsed_ast = ast.parse(source_text, filename=str(script_path))
        for node in ast.walk(parsed_ast):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertIn(alias.name.split(".")[0], allowed_imports)
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                self.assertIn(node.module.split(".")[0], allowed_imports)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cli_out = tmp_dir / "nested" / "cli_icon.png"
            proc_py = subprocess.run(
                [sys.executable, str(script_path), "--output", str(cli_out)],
                capture_output=True,
                text=True,
                timeout=10.0,
                check=False,
            )
            self.assertEqual(proc_py.returncode, 0, f"CLI failed: {proc_py.stderr}")
            self.assertTrue(cli_out.is_file(), "CLI --output must write target PNG file")

            exec_out = tmp_dir / "exec_icon.png"
            proc_exec = subprocess.run(
                [str(script_path), "--output", str(exec_out)],
                capture_output=True,
                text=True,
                timeout=10.0,
                check=False,
            )
            self.assertEqual(proc_exec.returncode, 0, f"Direct shebang execution failed: {proc_exec.stderr}")
            self.assertTrue(exec_out.is_file())

            str_out = tmp_dir / "str_icon.png"
            returned_from_str = generate_icon(str(str_out))
            self.assertEqual(returned_from_str, str_out)

            expected_digest = hashlib.sha256(cli_out.read_bytes()).hexdigest()
            self.assertEqual(hashlib.sha256(exec_out.read_bytes()).hexdigest(), expected_digest)
            self.assertEqual(hashlib.sha256(str_out.read_bytes()).hexdigest(), expected_digest)

            git_repo = tmp_dir / "git_repo"
            git_repo.mkdir()
            git_icon = git_repo / "icon.png"
            subprocess.run(["git", "init", "-q"], cwd=git_repo, check=True, timeout=5.0)

            first_run = subprocess.run(
                [sys.executable, str(script_path), "--output", str(git_icon)],
                capture_output=True,
                text=True,
                timeout=10.0,
                check=False,
            )
            self.assertEqual(first_run.returncode, 0)
            subprocess.run(["git", "add", "icon.png"], cwd=git_repo, check=True, timeout=5.0)
            subprocess.run(
                ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "-m", "initial icon"],
                cwd=git_repo,
                check=True,
                timeout=5.0,
            )

            for _ in range(2):
                repeat_run = subprocess.run(
                    [sys.executable, str(script_path), "--output", str(git_icon)],
                    capture_output=True,
                    text=True,
                    timeout=10.0,
                    check=False,
                )
                self.assertEqual(repeat_run.returncode, 0)
                self.assertEqual(hashlib.sha256(git_icon.read_bytes()).hexdigest(), expected_digest)

            porcelain = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=git_repo,
                capture_output=True,
                text=True,
                timeout=5.0,
                check=True,
            )
            self.assertEqual(porcelain.stdout.strip(), "", "Repeat regenerations must leave git status --porcelain clean")

        self.assertTrue(DEFAULT_ICON_PATH.is_file(), f"Repository root asset {DEFAULT_ICON_PATH} must exist")
        baseline_root_digest = hashlib.sha256(DEFAULT_ICON_PATH.read_bytes()).hexdigest()
        self.assertEqual(baseline_root_digest, expected_digest)

        for _ in range(2):
            default_run = subprocess.run(
                [sys.executable, str(script_path)],
                capture_output=True,
                text=True,
                timeout=10.0,
                check=False,
            )
            self.assertEqual(default_run.returncode, 0, f"Default CLI invocation failed: {default_run.stderr}")
            self.assertEqual(hashlib.sha256(DEFAULT_ICON_PATH.read_bytes()).hexdigest(), baseline_root_digest)

    def test_err_manifest_02_icon_write_io_error_handling(self) -> None:
        """[ERR-MANIFEST-02] Read-only dir or locked target fails cleanly with OSError stderr and zero partial files."""
        script_path = REPO_ROOT / "scripts" / "internal" / "generate_icon.py"

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            readonly_dir = tmp_dir / "readonly_out"
            readonly_dir.mkdir()
            readonly_target = readonly_dir / "icon.png"

            writable_dir = tmp_dir / "writable_out"
            writable_dir.mkdir()
            locked_target = writable_dir / "locked_icon.png"
            locked_target.write_bytes(b"LOCKED_SENTINEL")

            dir_target_parent = tmp_dir / "dir_target_parent"
            dir_target_parent.mkdir()
            existing_dir_target = dir_target_parent / "existing_dir"
            existing_dir_target.mkdir()

            readonly_dir.chmod(0o555)
            locked_target.chmod(0o444)
            try:
                with self.assertRaises(OSError):
                    generate_icon(readonly_target)
                self.assertEqual(list(readonly_dir.iterdir()), [], "No partial/temp files may remain in read-only dir")

                proc_ro = subprocess.run(
                    [sys.executable, str(script_path), "--output", str(readonly_target)],
                    capture_output=True,
                    text=True,
                    timeout=10.0,
                    check=False,
                )
                self.assertNotEqual(proc_ro.returncode, 0)
                self.assertIn("OSError", proc_ro.stderr)
                self.assertNotIn("Traceback (most recent call last)", proc_ro.stderr)
                self.assertEqual(list(readonly_dir.iterdir()), [])

                proc_locked = subprocess.run(
                    [sys.executable, str(script_path), "--output", str(locked_target)],
                    capture_output=True,
                    text=True,
                    timeout=10.0,
                    check=False,
                )
                self.assertNotEqual(proc_locked.returncode, 0)
                self.assertIn("OSError", proc_locked.stderr)
                self.assertNotIn("Traceback (most recent call last)", proc_locked.stderr)
                self.assertEqual(locked_target.read_bytes(), b"LOCKED_SENTINEL")
                self.assertEqual(
                    list(writable_dir.iterdir()),
                    [locked_target],
                    "No temporary files may remain beside locked target file",
                )

                proc_dir = subprocess.run(
                    [sys.executable, str(script_path), "--output", str(existing_dir_target)],
                    capture_output=True,
                    text=True,
                    timeout=10.0,
                    check=False,
                )
                self.assertNotEqual(proc_dir.returncode, 0)
                self.assertIn("OSError", proc_dir.stderr)
                self.assertNotIn("Traceback (most recent call last)", proc_dir.stderr)
                self.assertEqual(list(dir_target_parent.iterdir()), [existing_dir_target])
            finally:
                readonly_dir.chmod(0o755)
                locked_target.chmod(0o644)

    test_err_manifest_02_icon_write_failure_emits_oserror_without_partial_files = test_err_manifest_02_icon_write_io_error_handling


if __name__ == "__main__":
    unittest.main()
