"""
tests/test_agy_matt_updater.py

Public-seam behavioral and integration tests for Ticket 01:
Atomic Per-Project Self-Update Engine (`scripts/agy_matt/updater.py`) and
`agy-matt update` CLI integration:
- [UPD-01] 4-tier GitHub download cascade, 11-asset staging, cache purge, +x perms, atomic swap
- [UPD-02] --dry-run (--json and text) validates in temp staging with zero target mutation
- [UPD-03] Automatic migration of legacy symlinks (valid, ../.., dangling) to physical 11-asset bundle
- [ERR-UPD-01] Download/timeout failures, bad repo/branch/URL, traversal/escaping tarballs, bad manifest, missing assets
- [ERR-UPD-02] Git submodule fail-safe rejection, unwritable plugins dir, mid-flight OSError rollback
- [ERR-UPD-03] Authoring-root self-overwrite guard, double-nesting normalization, global plugin root rejection
- [EDGE-UPD-01] Nested cwd self-update idempotency with colliding stale backup directories
"""

from __future__ import annotations

import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

REPO_ROOT = Path(__file__).resolve().parent.parent
AGY_MATT_BIN = REPO_ROOT / "scripts" / "agy-matt"
ENABLE_SCRIPT = REPO_ROOT / "scripts" / "enable-in-project.sh"

CANONICAL_ASSETS: tuple[str, ...] = (
    "plugin.json",
    "hooks.json",
    "icon.png",
    "README.md",
    "skills",
    "agents",
    "rules",
    "scripts",
    "templates",
)


def _create_9_asset_tree(
    root: Path,
    *,
    version: str = "1.2.3",
    plugin_name: str = "agy-matt",
    omit_assets: set[str] | None = None,
    include_authoring_clutter: bool = False,
    extra_10th_asset: bool = False,
    non_executable_scripts: bool = False,
    include_legacy_hooks_schemas: bool = False,
) -> Path:
    """Populate a realistic plugin source tree with 9 canonical runtime assets."""
    omitted = omit_assets or set()
    root.mkdir(parents=True, exist_ok=True)

    if "plugin.json" not in omitted:
        (root / "plugin.json").write_text(
            json.dumps({"name": plugin_name, "version": version}, indent=2) + "\n",
            encoding="utf-8",
        )
    if "hooks.json" not in omitted:
        (root / "hooks.json").write_text('{"hooks": {}}\n', encoding="utf-8")
    if "icon.png" not in omitted:
        (root / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\nfake-icon")
    if "README.md" not in omitted:
        (root / "README.md").write_text(f"# agy-matt {version}\n", encoding="utf-8")

    if "skills" not in omitted:
        (root / "skills" / "tdd").mkdir(parents=True, exist_ok=True)
        (root / "skills" / "tdd" / "SKILL.md").write_text("---\nname: tdd\ndescription: TDD\n---\n", encoding="utf-8")
    if "agents" not in omitted:
        (root / "agents").mkdir(parents=True, exist_ok=True)
        (root / "agents" / "spec-implementer.md").write_text("# Spec Implementer\n", encoding="utf-8")
    if "rules" not in omitted:
        (root / "rules").mkdir(parents=True, exist_ok=True)
        (root / "rules" / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")
    if "scripts" not in omitted:
        pkg_dir = root / "scripts" / "agy_matt"
        pkg_dir.mkdir(parents=True, exist_ok=True)
        for py_file in (REPO_ROOT / "scripts" / "agy_matt").glob("*.py"):
            shutil.copy2(py_file, pkg_dir / py_file.name)
        cli_dest = root / "scripts" / "agy-matt"
        shutil.copy2(REPO_ROOT / "scripts" / "agy-matt", cli_dest)
        gate_dest = root / "scripts" / "adaptive-gate.sh"
        gate_dest.write_text("#!/usr/bin/env bash\necho '{}'\n", encoding="utf-8")
        mode = 0o644 if non_executable_scripts else 0o755
        os.chmod(cli_dest, mode)
        os.chmod(gate_dest, mode)
    if "templates" not in omitted:
        (root / "templates").mkdir(parents=True, exist_ok=True)
        (root / "templates" / "CONSTRAINTS.md").write_text("# Constraints\n", encoding="utf-8")

    if include_legacy_hooks_schemas:
        (root / "hooks").mkdir(parents=True, exist_ok=True)
        hook_file = root / "hooks" / "research-cache.sh"
        hook_file.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        os.chmod(hook_file, 0o644 if non_executable_scripts else 0o755)
        (root / "schemas").mkdir(parents=True, exist_ok=True)
        (root / "schemas" / "workflow-schema.json").write_text("{}\n", encoding="utf-8")

    if include_authoring_clutter:
        for d in (".git", "tests", "evals", "docs", ".scratch", ".agents"):
            (root / d).mkdir(parents=True, exist_ok=True)
            (root / d / "marker.txt").write_text("authoring-only\n", encoding="utf-8")
        for f in ("PROJECT_STATE.md", "ARCHITECTURE.md", "CODING_STANDARDS.md", "GLOSSARY.md"):
            (root / f).write_text("authoring-doc\n", encoding="utf-8")
        cache_dir = root / "scripts" / "agy_matt" / "__pycache__"
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / "cli.cpython-314.pyc").write_bytes(b"\x00\x00pyc")
        (root / "skills" / ".DS_Store").write_bytes(b"ds")
        (root / "rules" / "Thumbs.db").write_bytes(b"thumbs")
        (root / "templates" / ".CONSTRAINTS.md.swp").write_bytes(b"swp")

    if extra_10th_asset:
        (root / "EXTRA_METADATA.json").write_text('{"extra": true}\n', encoding="utf-8")

    return root


def _build_tar_gz_bytes(source_dir: Path, *, top_prefix: str = "") -> bytes:
    """Create a gzipped tar archive from source_dir with optional top-level folder wrapper."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for item in sorted(source_dir.rglob("*")):
            rel = item.relative_to(source_dir)
            arcname = f"{top_prefix}/{rel.as_posix()}" if top_prefix else rel.as_posix()
            tf.add(item, arcname=arcname, recursive=False)
    return buf.getvalue()


class _FixtureHTTPServer:
    """Local HTTP server serving configurable routes and tracking request paths."""

    def __init__(self, routes: dict[str, bytes | int], *, delay_seconds: float = 0.0) -> None:
        self.routes = routes
        self.delay_seconds = delay_seconds
        self.requests: list[str] = []
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                server_ref.requests.append(self.path)
                if server_ref.delay_seconds > 0:
                    time.sleep(server_ref.delay_seconds)
                payload = server_ref.routes.get(self.path, 404)
                if isinstance(payload, int):
                    self.send_response(payload)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/gzip")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format: str, *args: object) -> None:
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        host, port = self._httpd.server_address[:2]
        host_str = host.decode("ascii") if isinstance(host, bytes) else str(host)
        return f"http://{host_str}:{port}"

    def __enter__(self) -> _FixtureHTTPServer:
        self._thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=2)


class TestAgyMattUpdater(unittest.TestCase):
    def test_upd_01_four_tier_cascade_clean_9_assets_perms_and_atomic_swap(self) -> None:
        """
        [UPD-01]: run_self_update() and CLI cascade through release, branch, gh-api, and
        git-clone strategies with bounded timeouts, stage strictly 9 runtime assets, strip
        authoring files & caches, enforce +x on scripts/, and clean up backups.
        """
        from scripts.agy_matt import CANONICAL_RUNTIME_ASSETS as PKG_CANONICAL_ASSETS
        from scripts.agy_matt.updater import (
            CANONICAL_RUNTIME_ASSETS,
            UpdateConfig,
            run_self_update,
        )

        self.assertEqual(CANONICAL_RUNTIME_ASSETS, CANONICAL_ASSETS)
        self.assertEqual(PKG_CANONICAL_ASSETS, CANONICAL_ASSETS)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            src_tree = _create_9_asset_tree(
                tmp / "src-release",
                version="2.0.0",
                include_authoring_clutter=True,
                extra_10th_asset=True,
                non_executable_scripts=True,
            )
            release_tgz = _build_tar_gz_bytes(src_tree)
            branch_tgz = _build_tar_gz_bytes(src_tree, top_prefix="agy-matt-main")

            # Strategy 1: release tarball via CLI inside installed consumer workspace
            ws1 = tmp / "ws-release"
            plugin1 = ws1 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin1, version="1.0.0")
            (plugin1 / "STALE_OLD_FILE.txt").write_text("stale", encoding="utf-8")

            with _FixtureHTTPServer(
                {"/satriyabajuhitam/agy-matt/releases/latest/download/agy-matt.tar.gz": release_tgz}
            ) as srv:
                proc = subprocess.run(
                    [
                        str(plugin1 / "scripts" / "agy-matt"),
                        "update",
                        "--base-url",
                        srv.base_url,
                    ],
                    cwd=str(ws1),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, msg=proc.stderr)
                self.assertEqual(
                    srv.requests,
                    ["/satriyabajuhitam/agy-matt/releases/latest/download/agy-matt.tar.gz"],
                )

            top_entries = {p.name for p in plugin1.iterdir()}
            self.assertEqual(top_entries, set(CANONICAL_ASSETS))
            self.assertFalse((plugin1 / "STALE_OLD_FILE.txt").exists())
            self.assertFalse((plugin1 / "EXTRA_METADATA.json").exists())
            self.assertFalse(list(plugin1.rglob("__pycache__")))
            self.assertFalse(list(plugin1.rglob("*.pyc")))
            self.assertFalse(list(plugin1.rglob(".DS_Store")))
            self.assertFalse(list(plugin1.rglob("Thumbs.db")))
            self.assertFalse(list(plugin1.rglob("*.swp")))
            manifest = json.loads((plugin1 / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["version"], "2.0.0")
            self.assertTrue(os.access(plugin1 / "scripts" / "agy-matt", os.X_OK))
            self.assertTrue(os.access(plugin1 / "scripts" / "adaptive-gate.sh", os.X_OK))
            self.assertFalse((plugin1 / "hooks").exists())
            self.assertFalse((plugin1 / "schemas").exists())
            self.assertEqual([p.name for p in (ws1 / ".agents" / "plugins").iterdir()], ["agy-matt"])

            # Strategy 2: branch archive fallback (release returns 404)
            ws2 = tmp / "ws-branch"
            plugin2 = ws2 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin2, version="1.0.0")
            with _FixtureHTTPServer(
                {
                    "/satriyabajuhitam/agy-matt/releases/latest/download/agy-matt.tar.gz": 404,
                    "/satriyabajuhitam/agy-matt/archive/refs/heads/main.tar.gz": branch_tgz,
                }
            ) as srv2:
                res2 = run_self_update(
                    UpdateConfig(root=ws2, base_url=srv2.base_url, connect_timeout=10, max_time=120)
                )
                self.assertEqual(res2.strategy, "branch")
                self.assertEqual(res2.asset_count, 9)
                self.assertEqual({p.name for p in plugin2.iterdir()}, set(CANONICAL_ASSETS))

            # Strategy 3: gh api fallback (release & branch 404, no explicit URL override)
            ws3 = tmp / "ws-gh"
            plugin3 = ws3 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin3, version="1.0.0")
            bin_dir3 = tmp / "bin-gh"
            bin_dir3.mkdir()
            gh_tar_path = tmp / "gh-tar.tar.gz"
            gh_tar_path.write_bytes(branch_tgz)
            gh_shim = bin_dir3 / "gh"
            gh_shim.write_text(
                f"#!/usr/bin/env bash\ncat {str(gh_tar_path)!r}\n",
                encoding="utf-8",
            )
            os.chmod(gh_shim, 0o755)
            with _FixtureHTTPServer({}) as srv3:
                old_path = os.environ.get("PATH", "")
                with mock.patch.dict(os.environ, {"PATH": f"{bin_dir3}:{old_path}"}):
                    res3 = run_self_update(UpdateConfig(root=ws3, base_url=srv3.base_url))
                    self.assertEqual(res3.strategy, "gh-api")
                    self.assertEqual({p.name for p in plugin3.iterdir()}, set(CANONICAL_ASSETS))

            # Strategy 4: git clone fallback (release & branch 404, gh fails)
            ws4 = tmp / "ws-git"
            plugin4 = ws4 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin4, version="1.0.0")
            bin_dir4 = tmp / "bin-git"
            bin_dir4.mkdir()
            gh_fail = bin_dir4 / "gh"
            gh_fail.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
            os.chmod(gh_fail, 0o755)
            git_shim = bin_dir4 / "git"
            git_shim.write_text(
                f"#!/usr/bin/env python3\n"
                f"import shutil, sys\n"
                f"if len(sys.argv) >= 2 and sys.argv[1] == 'clone':\n"
                f"    shutil.copytree({str(src_tree)!r}, sys.argv[-1])\n"
                f"    sys.exit(0)\n"
                f"sys.exit(1)\n",
                encoding="utf-8",
            )
            os.chmod(git_shim, 0o755)
            with _FixtureHTTPServer({}) as srv4:
                old_path = os.environ.get("PATH", "")
                with mock.patch.dict(os.environ, {"PATH": f"{bin_dir4}:{old_path}"}):
                    res4 = run_self_update(UpdateConfig(root=ws4, base_url=srv4.base_url))
                    self.assertEqual(res4.strategy, "git-clone")
                    self.assertEqual({p.name for p in plugin4.iterdir()}, set(CANONICAL_ASSETS))

    def test_upd_02_dry_run_validates_in_staging_without_mutating_target(self) -> None:
        """
        [UPD-02]: --dry-run (with --json and default text output) stages and validates
        in temporary staging while leaving .agents/plugins/agy-matt byte-for-byte intact.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            ws = tmp / "ws"
            plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0")
            sentinel = plugin / "SENTINEL.txt"
            sentinel.write_text("keep-me-unchanged\n", encoding="utf-8")
            manifest_before = (plugin / "plugin.json").read_bytes()

            new_tree = _create_9_asset_tree(
                tmp / "new-tree", version="3.0.0", include_authoring_clutter=True
            )
            release_tgz = _build_tar_gz_bytes(new_tree)

            with _FixtureHTTPServer({"/release.tar.gz": release_tgz}) as srv:
                proc_json = subprocess.run(
                    [
                        str(plugin / "scripts" / "agy-matt"),
                        "update",
                        "--release-url",
                        f"{srv.base_url}/release.tar.gz",
                        "--dry-run",
                        "--json",
                    ],
                    cwd=str(ws),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_json.returncode, 0, msg=proc_json.stderr)
                payload = json.loads(proc_json.stdout)
                self.assertTrue(payload["dryRun"])
                self.assertEqual(payload["strategy"], "release")
                self.assertEqual(payload["assetCount"], 9)
                self.assertEqual(payload["version"], "3.0.0")

                proc_text = subprocess.run(
                    [
                        str(plugin / "scripts" / "agy-matt"),
                        "update",
                        "--release-url",
                        f"{srv.base_url}/release.tar.gz",
                        "--dry-run",
                    ],
                    cwd=str(ws),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_text.returncode, 0, msg=proc_text.stderr)
                self.assertIn("release", proc_text.stdout)

            self.assertEqual((plugin / "plugin.json").read_bytes(), manifest_before)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep-me-unchanged\n")
            self.assertEqual([p.name for p in (ws / ".agents" / "plugins").iterdir()], ["agy-matt"])

    def test_upd_03_migrates_legacy_symlinks_without_mutating_symlink_target(self) -> None:
        """
        [UPD-03]: Legacy symbolic links (valid local checkout, ../.., and dangling) are
        automatically replaced with standalone physical 11-asset directories without mutating
        the symlink target, and enable-in-project.sh --verify exits 0.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            new_tree = _create_9_asset_tree(tmp / "new-release", version="2.1.0")
            release_tgz = _build_tar_gz_bytes(new_tree)

            external_checkout = _create_9_asset_tree(tmp / "external-checkout", version="0.9.0")
            marker = external_checkout / "DO_NOT_MUTATE.txt"
            marker.write_text("untouched\n", encoding="utf-8")

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv:
                # Case 1: valid local symlink; Case 2: ../.. symlink; Case 3: dangling symlink
                cases: tuple[tuple[str, Path], ...] = (
                    ("valid-local", external_checkout),
                    ("dotdot", Path("../..")),
                    ("dangling", tmp / "nonexistent-target-dir"),
                )
                for case_name, link_target in cases:
                    with self.subTest(case=case_name):
                        ws = tmp / f"ws-{case_name}"
                        plugins_dir = ws / ".agents" / "plugins"
                        plugins_dir.mkdir(parents=True)
                        if case_name == "dotdot":
                            _create_9_asset_tree(ws, version="0.1.0")
                        plugin_link = plugins_dir / "agy-matt"
                        plugin_link.symlink_to(link_target)

                        proc = subprocess.run(
                            [
                                str(AGY_MATT_BIN),
                                "update",
                                "--root",
                                str(ws),
                                "--release-url",
                                f"{srv.base_url}/rel.tar.gz",
                            ],
                            cwd=str(ws),
                            capture_output=True,
                            text=True,
                        )
                        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
                        self.assertFalse(plugin_link.is_symlink())
                        self.assertTrue(plugin_link.is_dir())
                        self.assertEqual({p.name for p in plugin_link.iterdir()}, set(CANONICAL_ASSETS))
                        self.assertEqual(
                            json.loads((plugin_link / "plugin.json").read_text(encoding="utf-8"))["version"],
                            "2.1.0",
                        )

                        proc_verify = subprocess.run(
                            [str(ENABLE_SCRIPT), str(ws), "--verify"],
                            cwd=str(ws),
                            capture_output=True,
                            text=True,
                        )
                        self.assertEqual(proc_verify.returncode, 0, msg=proc_verify.stderr)

            self.assertEqual(marker.read_text(encoding="utf-8"), "untouched\n")
            self.assertEqual(
                json.loads((external_checkout / "plugin.json").read_text(encoding="utf-8"))["version"],
                "0.9.0",
            )

    def test_err_upd_01_rejects_bad_inputs_timeouts_malicious_tarballs_and_incomplete_bundles(self) -> None:
        """
        [ERR-UPD-01] & [ERR-CLI-04]: Malformed inputs, disallowed URL schemes, non-existent --root,
        timeouts/download failures, traversal/escaping tarballs, invalid plugin.json, and missing
        runtime assets abort cleanly without mutating target or leaking staging dirs.
        """
        from scripts.agy_matt.updater import (
            UpdateConfig,
            UpdateError,
            UpdateValidationError,
            run_self_update,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            ws = tmp / "ws"
            plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0")
            sentinel = plugin / "SENTINEL.txt"
            sentinel.write_text("intact\n", encoding="utf-8")

            # Validation errors -> exit 2
            bad_configs = [
                UpdateConfig(root=ws, repo="../evil"),
                UpdateConfig(root=ws, repo="owner/repo;rm"),
                UpdateConfig(root=ws, repo="invalid repo!"),
                UpdateConfig(root=ws, branch="../escape"),
                UpdateConfig(root=ws, branch="main;id"),
                UpdateConfig(root=ws, base_url="file:///etc/passwd"),
                UpdateConfig(root=ws, release_url="ftp://example.com/a.tar.gz"),
                UpdateConfig(root=ws, branch_url="javascript:alert(1)"),
            ]
            for cfg in bad_configs:
                with self.subTest(cfg=cfg):
                    with self.assertRaises(UpdateValidationError):
                        run_self_update(cfg)

            # Non-existent --root -> exit 1 (UpdateError)
            with self.assertRaises(UpdateError):
                run_self_update(UpdateConfig(root=tmp / "nonexistent-xyz"))

            # Timeout / failing download -> UpdateError
            with _FixtureHTTPServer({"/slow.tar.gz": b"late"}, delay_seconds=1.5) as slow_srv:
                with self.assertRaises(UpdateError):
                    run_self_update(
                        UpdateConfig(
                            root=ws,
                            release_url=f"{slow_srv.base_url}/slow.tar.gz",
                            branch_url=f"{slow_srv.base_url}/missing.tar.gz",
                            connect_timeout=1,
                            max_time=1,
                        )
                    )

            # Malicious tarballs (absolute path, .. traversal, escaping symlink, escaping hardlink)
            def _make_malicious_tar(kind: str) -> bytes:
                buf = io.BytesIO()
                with tarfile.open(fileobj=buf, mode="w:gz") as tf:
                    info = tarfile.TarInfo()
                    if kind == "abs":
                        info.name = "/etc/evil"
                        data = b"pwn"
                        info.size = len(data)
                        tf.addfile(info, io.BytesIO(data))
                    elif kind == "dotdot":
                        info.name = "../../outside.txt"
                        data = b"pwn"
                        info.size = len(data)
                        tf.addfile(info, io.BytesIO(data))
                    elif kind == "symlink":
                        info.name = "scripts/evil_link"
                        info.type = tarfile.SYMTYPE
                        info.linkname = "../../../../etc/passwd"
                        tf.addfile(info)
                    elif kind == "hardlink":
                        info.name = "scripts/evil_hard"
                        info.type = tarfile.LNKTYPE
                        info.linkname = "../../outside.txt"
                        tf.addfile(info)
                return buf.getvalue()

            for kind in ("abs", "dotdot", "symlink", "hardlink"):
                with self.subTest(malicious_tar=kind):
                    bad_tgz = _make_malicious_tar(kind)
                    with _FixtureHTTPServer({"/bad.tar.gz": bad_tgz}) as srv:
                        with self.assertRaises(UpdateError):
                            run_self_update(
                                UpdateConfig(root=ws, release_url=f"{srv.base_url}/bad.tar.gz")
                            )

            # Missing/wrong plugin.json -> UpdateValidationError (exit 2)
            bad_manifest_tree = _create_9_asset_tree(tmp / "wrong-name", plugin_name="evil-plugin")
            wrong_name_tgz = _build_tar_gz_bytes(bad_manifest_tree)
            no_manifest_tree = _create_9_asset_tree(tmp / "no-manifest", omit_assets={"plugin.json"})
            no_manifest_tgz = _build_tar_gz_bytes(no_manifest_tree)
            for tgz in (wrong_name_tgz, no_manifest_tgz):
                with _FixtureHTTPServer({"/m.tar.gz": tgz}) as srv:
                    with self.assertRaises(UpdateValidationError):
                        run_self_update(
                            UpdateConfig(root=ws, release_url=f"{srv.base_url}/m.tar.gz")
                        )

            # Missing runtime asset (templates) or broken symlink inside asset -> UpdateError (exit 1)
            incomplete_tree = _create_9_asset_tree(tmp / "no-templates", omit_assets={"templates"})
            incomplete_tgz = _build_tar_gz_bytes(incomplete_tree)
            with _FixtureHTTPServer({"/inc.tar.gz": incomplete_tgz}) as srv:
                with self.assertRaises(UpdateError):
                    run_self_update(
                        UpdateConfig(root=ws, release_url=f"{srv.base_url}/inc.tar.gz")
                    )

            from scripts.agy_matt.updater import validate_staged_bundle

            broken_asset_tree = _create_9_asset_tree(tmp / "broken-asset")
            (broken_asset_tree / "skills" / "broken_link").symlink_to("does-not-exist")
            with self.assertRaises(UpdateError):
                validate_staged_bundle(broken_asset_tree)

            self.assertEqual(sentinel.read_text(encoding="utf-8"), "intact\n")
            self.assertEqual([p.name for p in (ws / ".agents" / "plugins").iterdir()], ["agy-matt"])

    def test_err_upd_02_submodule_rejection_unwritable_dir_and_midflight_rollback(self) -> None:
        """
        [ERR-UPD-02]:
        (a) Git submodule (.git or .gitmodules) aborts BEFORE download with remediation cmd;
        (b) Unwritable .agents/plugins/ fails with exit 1 leaving existing bundle intact;
        (c) Mid-flight OSError during atomic rename restores .agy-matt.bak.<pid> cleanly.
        """
        from scripts.agy_matt.updater import (
            UpdateConfig,
            UpdateError,
            atomic_swap_bundle,
            run_self_update,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            new_tree = _create_9_asset_tree(tmp / "new-release", version="2.0.0")
            release_tgz = _build_tar_gz_bytes(new_tree)

            # (a1) .git present inside .agents/plugins/agy-matt
            ws_sub1 = tmp / "ws-sub1"
            sub1 = ws_sub1 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(sub1, version="1.0.0")
            (sub1 / ".git").write_text("gitdir: ../../.git/modules/agy-matt\n", encoding="utf-8")

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv:
                proc_sub1 = subprocess.run(
                    [
                        str(AGY_MATT_BIN),
                        "update",
                        "--root",
                        str(ws_sub1),
                        "--release-url",
                        f"{srv.base_url}/rel.tar.gz",
                    ],
                    cwd=str(ws_sub1),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_sub1.returncode, 1)
                self.assertIn("git submodule update --remote --merge .agents/plugins/agy-matt", proc_sub1.stderr)
                self.assertEqual(srv.requests, [], "Must abort BEFORE downloading!")

            # (a2) .gitmodules declares .agents/plugins/agy-matt
            ws_sub2 = tmp / "ws-sub2"
            sub2 = ws_sub2 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(sub2, version="1.0.0")
            (ws_sub2 / ".gitmodules").write_text(
                '[submodule ".agents/plugins/agy-matt"]\n\tpath = .agents/plugins/agy-matt\n\turl = https://github.com/satriyabajuhitam/agy-matt.git\n',
                encoding="utf-8",
            )
            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv2:
                proc_sub2 = subprocess.run(
                    [
                        str(AGY_MATT_BIN),
                        "update",
                        "--root",
                        str(ws_sub2),
                        "--release-url",
                        f"{srv2.base_url}/rel.tar.gz",
                    ],
                    cwd=str(ws_sub2),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_sub2.returncode, 1)
                self.assertIn("git submodule update --remote --merge .agents/plugins/agy-matt", proc_sub2.stderr)
                self.assertEqual(srv2.requests, [], "Must abort BEFORE downloading!")

            # (b) Unwritable .agents/plugins/ (chmod 555)
            if os.geteuid() != 0:
                ws_ro = tmp / "ws-ro"
                plugins_ro = ws_ro / ".agents" / "plugins"
                plugin_ro = plugins_ro / "agy-matt"
                _create_9_asset_tree(plugin_ro, version="1.0.0")
                (plugin_ro / "KEEP.txt").write_text("safe\n", encoding="utf-8")
                os.chmod(plugins_ro, 0o555)
                try:
                    with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv3:
                        proc_ro = subprocess.run(
                            [
                                str(AGY_MATT_BIN),
                                "update",
                                "--root",
                                str(ws_ro),
                                "--release-url",
                                f"{srv3.base_url}/rel.tar.gz",
                            ],
                            cwd=str(ws_ro),
                            capture_output=True,
                            text=True,
                        )
                        self.assertEqual(proc_ro.returncode, 1)
                        self.assertIn("writable", proc_ro.stderr.lower())
                        self.assertEqual((plugin_ro / "KEEP.txt").read_text(encoding="utf-8"), "safe\n")
                finally:
                    os.chmod(plugins_ro, 0o755)

            # (c) Mid-flight OSError on atomic sibling swap restores backup automatically
            ws_fail = tmp / "ws-fail"
            plugin_fail = ws_fail / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin_fail, version="1.0.0")
            (plugin_fail / "ROLLBACK_SENTINEL.txt").write_text("original-bundle\n", encoding="utf-8")

            real_replace = os.replace
            call_count = 0

            def failing_second_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
                nonlocal call_count
                call_count += 1
                if call_count == 2:
                    raise OSError("Simulated mid-flight rename failure")
                real_replace(src, dst)

            with mock.patch("scripts.agy_matt.updater.os.replace", side_effect=failing_second_replace):
                with self.assertRaises(UpdateError):
                    atomic_swap_bundle(new_tree, plugin_fail)

            self.assertTrue(plugin_fail.is_dir())
            self.assertEqual(
                (plugin_fail / "ROLLBACK_SENTINEL.txt").read_text(encoding="utf-8"),
                "original-bundle\n",
            )
            self.assertEqual(
                json.loads((plugin_fail / "plugin.json").read_text(encoding="utf-8"))["version"],
                "1.0.0",
            )
            self.assertEqual([p.name for p in (ws_fail / ".agents" / "plugins").iterdir()], ["agy-matt"])

    def test_err_upd_03_authoring_guard_double_nesting_and_global_prohibition(self) -> None:
        """
        [ERR-UPD-03]: Authoring-root self-overwrite guard confines to <repo>/.agents/plugins/agy-matt,
        normalizes --root <ws>/.agents/plugins/agy-matt without double-nesting, and rejects
        ~/.gemini/config/plugins with exit 1 under Global Install Prohibition.
        """
        from scripts.agy_matt.updater import UpdateError, atomic_swap_bundle, resolve_plugin_target

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            new_tree = _create_9_asset_tree(tmp / "new-release", version="2.5.0")
            release_tgz = _build_tar_gz_bytes(new_tree)

            # (a) Invoked from authoring repo root
            authoring_repo = _create_9_asset_tree(
                tmp / "agy-matt-authoring",
                version="0.1.0",
                include_authoring_clutter=True,
            )
            (authoring_repo / "tests" / "sentinel_test.py").write_text("KEEP = True\n", encoding="utf-8")

            resolved_auth = resolve_plugin_target(cwd=authoring_repo)
            self.assertEqual(resolved_auth, (authoring_repo / ".agents" / "plugins" / "agy-matt").resolve())

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv:
                proc_auth = subprocess.run(
                    [
                        str(authoring_repo / "scripts" / "agy-matt"),
                        "update",
                        "--release-url",
                        f"{srv.base_url}/rel.tar.gz",
                    ],
                    cwd=str(authoring_repo),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_auth.returncode, 0, msg=proc_auth.stderr)

            # Authoring files intact; update went strictly to .agents/plugins/agy-matt
            self.assertEqual((authoring_repo / "tests" / "sentinel_test.py").read_text(encoding="utf-8"), "KEEP = True\n")
            self.assertEqual(
                json.loads((authoring_repo / "plugin.json").read_text(encoding="utf-8"))["version"],
                "0.1.0",
            )
            self.assertEqual(
                json.loads(
                    (authoring_repo / ".agents" / "plugins" / "agy-matt" / "plugin.json").read_text(
                        encoding="utf-8"
                    )
                )["version"],
                "2.5.0",
            )

            # Direct atomic_swap_bundle guard refuses authoring repo path
            with self.assertRaises(UpdateError):
                atomic_swap_bundle(new_tree, authoring_repo)

            # (b) --root <workspace>/.agents/plugins/agy-matt normalizes without double-nesting
            ws = tmp / "consumer"
            ws_plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(ws_plugin, version="1.0.0")
            normalized = resolve_plugin_target(ws_plugin)
            self.assertEqual(normalized, ws_plugin.resolve())
            self.assertFalse((ws_plugin / ".agents" / "plugins" / "agy-matt").exists())

            # (c) ~/.gemini/config/plugins rejected with exit 1
            fake_home = tmp / "home"
            fake_home.mkdir()
            for bad_global in (
                fake_home / ".gemini" / "config" / "plugins" / "agy-matt",
                fake_home / ".gemini" / "config" / "plugins",
            ):
                with self.subTest(bad_global=bad_global):
                    env_home = {**os.environ, "HOME": str(fake_home)}
                    proc_global = subprocess.run(
                        [str(AGY_MATT_BIN), "update", "--root", str(bad_global)],
                        cwd=str(tmp),
                        env=env_home,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc_global.returncode, 1)
                    self.assertIn("Global Install Prohibition", proc_global.stderr)
                    self.assertFalse((fake_home / ".gemini").exists())

    def test_edge_upd_01_nested_cwd_sequential_self_update_with_colliding_backups(self) -> None:
        """
        [EDGE-UPD-01]: Two sequential self-updates from deeply nested subdirectory with
        colliding stale .agy-matt.bak.* directories succeed idempotently with zero import crashes
        and without deleting unrelated concurrent backups.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            project = tmp / "monorepo"
            nested_cwd = project / "packages" / "api" / "src"
            nested_cwd.mkdir(parents=True)
            plugin = project / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0")

            stale_bak_1 = project / ".agents" / "plugins" / ".agy-matt.bak.99999"
            stale_bak_1.mkdir()
            (stale_bak_1 / "keep.txt").write_text("stale-99999\n", encoding="utf-8")

            # Also seed colliding .agy-matt.bak.<pid> for child process simulation via API call
            from scripts.agy_matt.updater import UpdateConfig, run_self_update

            colliding_pid_bak = project / ".agents" / "plugins" / f".agy-matt.bak.{os.getpid()}"
            colliding_pid_bak.mkdir()
            (colliding_pid_bak / "concurrent.txt").write_text("concurrent\n", encoding="utf-8")

            new_tree = _create_9_asset_tree(tmp / "v3", version="3.1.4")
            release_tgz = _build_tar_gz_bytes(new_tree)

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv:
                res_api = run_self_update(
                    UpdateConfig(release_url=f"{srv.base_url}/rel.tar.gz"),
                    cwd=nested_cwd,
                )
                self.assertEqual(res_api.plugin_target, plugin.resolve())
                self.assertTrue(colliding_pid_bak.is_dir())
                self.assertEqual((colliding_pid_bak / "concurrent.txt").read_text(encoding="utf-8"), "concurrent\n")

                # Two sequential subprocess self-updates from nested_cwd
                for run_idx in (1, 2):
                    proc = subprocess.run(
                        [
                            str(plugin / "scripts" / "agy-matt"),
                            "update",
                            "--release-url",
                            f"{srv.base_url}/rel.tar.gz",
                        ],
                        cwd=str(nested_cwd),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc.returncode, 0, msg=f"Run {run_idx} failed: {proc.stderr}")

            self.assertTrue(stale_bak_1.is_dir())
            self.assertEqual((stale_bak_1 / "keep.txt").read_text(encoding="utf-8"), "stale-99999\n")
            self.assertEqual(
                json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))["version"],
                "3.1.4",
            )
            self.assertEqual({p.name for p in plugin.iterdir()}, set(CANONICAL_ASSETS))

    def test_sec_02_symlink_confinement_rejects_escaping_and_allows_internal_symlinks(self) -> None:
        """
        [SEC-02]: Escaping relative/absolute symlinks (including symlinks to existing files
        outside staging_dir, symlinks to staging_root itself, and chained escaping symlinks)
        are rejected in validate_staged_bundle() and git-clone strategy before atomic swap,
        while valid internal relative symlinks inside staging_dir remain permitted.
        """
        from scripts.agy_matt.updater import (
            UpdateConfig,
            UpdateError,
            UpdateValidationError,
            run_self_update,
            validate_staged_bundle,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            outside_file = tmp / "outside_secret.txt"
            outside_file.write_text("SECRET_TOKEN\n", encoding="utf-8")
            outside_dir = tmp / "outside_dir"
            outside_dir.mkdir()
            (outside_dir / "secret.md").write_text("SECRET_DIR\n", encoding="utf-8")
            outside_manifest = tmp / "outside_plugin.json"
            outside_manifest.write_text('{"name":"agy-matt","version":"9.9.9"}\n', encoding="utf-8")

            # (a) validate_staged_bundle rejects escaping symlinks to existing host files/dirs
            rel_escape_to_outside = os.path.relpath(outside_file, tmp)
            cases: list[tuple[str, str, str, type[UpdateError]]] = [
                ("top_asset_abs", "icon.png", str(outside_file), UpdateError),
                ("nested_file_abs", "skills/tdd/leak.md", str(outside_file), UpdateError),
                ("nested_file_rel", "skills/tdd/leak_rel.md", f"../../../{rel_escape_to_outside}", UpdateError),
                ("nested_dir_abs", "skills/ext_dir", str(outside_dir), UpdateError),
                ("self_staging_root", "skills/self_root", "..", UpdateError),
                ("manifest_abs", "plugin.json", str(outside_manifest), UpdateValidationError),
            ]
            for label, rel_link, target, exc_cls in cases:
                with self.subTest(case=label):
                    bundle = _create_9_asset_tree(tmp / f"bundle-{label}")
                    link_path = bundle / rel_link
                    if link_path.exists() or link_path.is_symlink():
                        link_path.unlink()
                    link_path.symlink_to(target)
                    with self.assertRaises(exc_cls):
                        validate_staged_bundle(bundle)

            # Chained relative symlink escaping staging_dir
            chain_bundle = _create_9_asset_tree(tmp / "bundle-chain")
            (chain_bundle / "skills" / "hop2").symlink_to(f"../../{rel_escape_to_outside}")
            (chain_bundle / "skills" / "tdd" / "hop1").symlink_to("../hop2")
            with self.assertRaises(UpdateError):
                validate_staged_bundle(chain_bundle)

            # (b) Valid internal relative symlinks inside staging_dir are allowed
            internal_bundle = _create_9_asset_tree(tmp / "bundle-internal")
            (internal_bundle / "skills" / "tdd" / "rules_ref.md").symlink_to("../../rules/AGENTS.md")
            meta = validate_staged_bundle(internal_bundle)
            self.assertEqual(meta["version"], "1.2.3")

            # (c) git-clone strategy passes '--' and rejects escaping symlinks before atomic_swap_bundle
            ws = tmp / "ws-git-sec02"
            plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0")
            (plugin / "SENTINEL.txt").write_text("intact\n", encoding="utf-8")

            malicious_clone_src = _create_9_asset_tree(tmp / "clone-evil-src", version="2.0.0")
            (malicious_clone_src / "skills" / "tdd" / "leak.md").symlink_to(str(outside_file))

            bin_dir = tmp / "bin-sec02"
            bin_dir.mkdir()
            gh_fail = bin_dir / "gh"
            gh_fail.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
            os.chmod(gh_fail, 0o755)

            git_args_file = tmp / "git_args.json"
            git_shim = bin_dir / "git"
            git_shim.write_text(
                f"#!/usr/bin/env python3\n"
                f"import json, shutil, sys\n"
                f"with open({str(git_args_file)!r}, 'w', encoding='utf-8') as f:\n"
                f"    json.dump(sys.argv[1:], f)\n"
                f"if len(sys.argv) >= 2 and sys.argv[1] == 'clone':\n"
                f"    shutil.copytree({str(malicious_clone_src)!r}, sys.argv[-1], symlinks=True)\n"
                f"    sys.exit(0)\n"
                f"sys.exit(1)\n",
                encoding="utf-8",
            )
            os.chmod(git_shim, 0o755)

            with _FixtureHTTPServer({}) as srv:
                old_path = os.environ.get("PATH", "")
                with mock.patch.dict(os.environ, {"PATH": f"{bin_dir}:{old_path}"}):
                    with self.assertRaises(UpdateError):
                        run_self_update(UpdateConfig(root=ws, base_url=srv.base_url))

            recorded_args = json.loads(git_args_file.read_text(encoding="utf-8"))
            self.assertIn("--", recorded_args)
            self.assertEqual(recorded_args[recorded_args.index("--") + 1], f"{srv.base_url}/satriyabajuhitam/agy-matt.git")
            self.assertEqual((plugin / "SENTINEL.txt").read_text(encoding="utf-8"), "intact\n")
            self.assertEqual(
                json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))["version"],
                "1.0.0",
            )

    def test_edge_parity_03_upgrade_cleans_legacy_hooks_and_schemas(self) -> None:
        """
        [EDGE-PARITY-03]: Idempotent 9-asset upgrade via run_self_update() replaces a legacy
        11-asset bundle (containing hooks/ and schemas/) with a clean 9-asset bundle with zero
        residual hooks/ or schemas/, zero broken symlinks, zero __pycache__, and intact live state.
        """
        from scripts.agy_matt.updater import UpdateConfig, run_self_update

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            ws = tmp / "consumer-ws"
            plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0", include_legacy_hooks_schemas=True)
            self.assertTrue((plugin / "hooks" / "research-cache.sh").is_file())
            self.assertTrue((plugin / "schemas" / "workflow-schema.json").is_file())

            live_state = ws / ".scratch" / "feat" / "state.json"
            live_state.parent.mkdir(parents=True)
            live_state.write_text('{"ticket": "03"}\n', encoding="utf-8")

            # Source archive that still contains legacy hooks/ and schemas/ + __pycache__
            new_tree = _create_9_asset_tree(
                tmp / "src-with-legacy",
                version="2.0.0",
                include_authoring_clutter=True,
                include_legacy_hooks_schemas=True,
            )
            release_tgz = _build_tar_gz_bytes(new_tree)

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv:
                res = run_self_update(
                    UpdateConfig(root=ws, release_url=f"{srv.base_url}/rel.tar.gz")
                )

            self.assertEqual(res.asset_count, 9)
            self.assertEqual(res.assets, CANONICAL_ASSETS)
            self.assertEqual({p.name for p in plugin.iterdir()}, set(CANONICAL_ASSETS))
            self.assertFalse((plugin / "hooks").exists())
            self.assertFalse((plugin / "schemas").exists())
            self.assertFalse(list(plugin.rglob("__pycache__")))
            self.assertFalse(list(plugin.rglob("*.pyc")))
            self.assertEqual(live_state.read_text(encoding="utf-8"), '{"ticket": "03"}\n')


if __name__ == "__main__":
    unittest.main()
