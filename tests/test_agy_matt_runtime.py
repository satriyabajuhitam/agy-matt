"""
tests/test_agy_matt_runtime.py

Public-seam behavior tests for the Plugin-Private Runtime Bootstrap,
Workspace Root Discovery, and Path Confinement Invariant:
- [MOD-RT-01] Plugin-private imports immune to consumer workspace scripts/internal shadowing
- [ERR-MOD-RT-01] Missing --root, path traversal escapes, escaping symlinks, and unreadable .scratch/
- [EDGE-MOD-RT-01] Symlinked plugin installation resolves plugin and consumer workspace independently
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.agy_matt import (
    PathConfinementError,
    StatePersistenceError,
    StateValidationError,
    bootstrap_plugin_runtime,
    get_plugin_root,
    resolve_confined_path,
    resolve_feature_dir,
    resolve_workspace_root,
    validate_feature_slug,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _copy_plugin_runtime(dest_plugin_root: Path) -> Path:
    """Install a clean copy of scripts/agy_matt into a consumer .agents/plugins/agy-matt bundle."""
    src_pkg = REPO_ROOT / "scripts" / "agy_matt"
    dest_scripts = dest_plugin_root / "scripts"
    dest_pkg = dest_scripts / "agy_matt"
    dest_pkg.mkdir(parents=True, exist_ok=True)
    for py_file in src_pkg.glob("*.py"):
        shutil.copy2(py_file, dest_pkg / py_file.name)
    (dest_plugin_root / "plugin.json").write_text(
        json.dumps({"name": "agy-matt", "version": "1.0.0"}),
        encoding="utf-8",
    )
    return dest_plugin_root


class TestPluginPrivateRuntime(unittest.TestCase):
    def test_mod_rt_01_immune_to_consumer_scripts_internal_shadowing(self) -> None:
        """[MOD-RT-01] Consumer workspace scripts/internal/* cannot shadow plugin scripts/agy_matt/* imports."""
        with tempfile.TemporaryDirectory() as tmpdir:
            consumer_root = Path(tmpdir) / "consumer-app"
            consumer_internal = consumer_root / "scripts" / "internal"
            consumer_internal.mkdir(parents=True)
            (consumer_root / "scripts" / "__init__.py").write_text("", encoding="utf-8")
            (consumer_internal / "__init__.py").write_text("", encoding="utf-8")

            sentinel_file = consumer_root / "SHADOWED_EXECUTED.txt"
            poison_code = (
                "from pathlib import Path\n"
                f"Path({str(sentinel_file)!r}).write_text('shadowed', encoding='utf-8')\n"
                "raise RuntimeError('Consumer scripts/internal module was imported!')\n"
            )
            (consumer_internal / "resolve_ticket.py").write_text(poison_code, encoding="utf-8")
            (consumer_internal / "verify_integrity.py").write_text(poison_code, encoding="utf-8")

            plugin_root = _copy_plugin_runtime(consumer_root / ".agents" / "plugins" / "agy-matt")
            plugin_pkg_dir = (plugin_root / "scripts" / "agy_matt").resolve()

            # 1. Execute __init__.py directly with cwd=consumer_root and PYTHONPATH=consumer_root
            env = dict(os.environ)
            env["PYTHONPATH"] = str(consumer_root)
            direct_proc = subprocess.run(
                [sys.executable, str(plugin_pkg_dir / "__init__.py")],
                cwd=str(consumer_root),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(direct_proc.returncode, 0, msg=direct_proc.stderr)
            self.assertFalse(sentinel_file.exists())

            # 2. Import agy_matt when PYTHONPATH places consumer_root ahead of or alongside plugin scripts
            probe = (
                "import json, sys\n"
                f"sys.path.insert(0, {str(plugin_root / 'scripts')!r})\n"
                "import agy_matt\n"
                "import agy_matt.state\n"
                "agy_matt.bootstrap_plugin_runtime()\n"
                "shadow_mods = [m for m in sys.modules if 'scripts.internal' in m]\n"
                "print(json.dumps({\n"
                "    'init_file': agy_matt.__file__,\n"
                "    'state_file': agy_matt.state.__file__,\n"
                "    'plugin_root': str(agy_matt.get_plugin_root()),\n"
                "    'shadow_mods': shadow_mods,\n"
                "}))\n"
            )
            import_proc = subprocess.run(
                [sys.executable, "-c", probe],
                cwd=str(consumer_root),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(import_proc.returncode, 0, msg=import_proc.stderr)
            data = json.loads(import_proc.stdout.strip())
            self.assertTrue(Path(data["init_file"]).resolve().is_relative_to(plugin_pkg_dir))
            self.assertTrue(Path(data["state_file"]).resolve().is_relative_to(plugin_pkg_dir))
            self.assertEqual(Path(data["plugin_root"]).resolve(), plugin_root.resolve())
            self.assertEqual(data["shadow_mods"], [])
            self.assertFalse(sentinel_file.exists())

    def test_err_mod_rt_01_path_confinement_and_unreadable_scratch(self) -> None:
        """[ERR-MOD-RT-01] Missing --root, traversal escapes, escaping symlinks, and chmod 000 .scratch fail cleanly without touching plugin root."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            plugin_root = _copy_plugin_runtime(base / "installed-plugin")
            outside_dir = base / "outside"
            outside_dir.mkdir()
            (outside_dir / "secret.txt").write_text("do not read\n", encoding="utf-8")

            consumer_root = base / "consumer"
            scratch_dir = consumer_root / ".scratch"
            feat_dir = scratch_dir / "my-feat"
            (feat_dir / "issues").mkdir(parents=True)

            # 1. Non-existent --root
            nonexistent = base / "nonexistent" / "path"
            with self.assertRaises(PathConfinementError) as ctx_missing:
                resolve_workspace_root(nonexistent)
            self.assertIsInstance(ctx_missing.exception, StateValidationError)

            # 2. Traversal escapes (--tracker-dir ../../etc, --feature-dir ../outside)
            for escape in ("../../etc", "../outside", str(outside_dir)):
                with self.subTest(escape=escape):
                    with self.assertRaises(PathConfinementError):
                        resolve_confined_path(consumer_root, escape)
                    with self.assertRaises(PathConfinementError):
                        resolve_feature_dir(consumer_root, tracker_dir=escape)
                    with self.assertRaises(PathConfinementError):
                        resolve_feature_dir(consumer_root, feature_dir=escape)

            # 3. Escaping symlink inside workspace
            escaping_link = scratch_dir / "escape-link"
            escaping_link.symlink_to(outside_dir)
            with self.assertRaises(PathConfinementError):
                resolve_confined_path(consumer_root, escaping_link)
            with self.assertRaises(PathConfinementError):
                resolve_confined_path(consumer_root, ".scratch/escape-link/secret.txt")

            # 4. Invalid feature slugs
            for bad_slug in ("", "../outside", "a/b", "a\\b", "..", ".", "-bad"):
                with self.subTest(bad_slug=bad_slug):
                    with self.assertRaises(PathConfinementError):
                        validate_feature_slug(bad_slug)

            # 5. Revoked permissions (chmod 000) on .scratch/ must fail cleanly without falling back to plugin root
            if os.geteuid() != 0:
                os.chmod(scratch_dir, 0o000)
                try:
                    with self.assertRaises(StatePersistenceError):
                        resolve_feature_dir(consumer_root)
                    self.assertFalse((plugin_root / ".scratch").exists())
                finally:
                    os.chmod(scratch_dir, 0o755)

            # Plugin root remains completely untouched
            self.assertFalse((plugin_root / ".scratch").exists())

    def test_edge_mod_rt_01_symlinked_plugin_resolves_consumer_workspace_independently(self) -> None:
        """[EDGE-MOD-RT-01] Symlinked plugin invoked from <consumer>/src/app resolves plugin canonically and .scratch to <consumer>."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            canonical_plugin = _copy_plugin_runtime(base / "src-agy-matt")
            # Even if source plugin checkout has its own .scratch, consumer workspace discovery must never pick it
            (canonical_plugin / ".scratch" / "plugin-internal-feat" / "issues").mkdir(parents=True)

            consumer_root = base / "consumer-project"
            consumer_feat = consumer_root / ".scratch" / "consumer-feat"
            (consumer_feat / "issues").mkdir(parents=True)
            nested_cwd = consumer_root / "src" / "app"
            nested_cwd.mkdir(parents=True)

            symlink_plugin = consumer_root / ".agents" / "plugins" / "agy-matt"
            symlink_plugin.parent.mkdir(parents=True)
            symlink_plugin.symlink_to(canonical_plugin)

            # Run from nested_cwd via symlinked plugin path without --root
            probe = (
                "import json, sys\n"
                f"sys.path.insert(0, {str(symlink_plugin / 'scripts')!r})\n"
                "import agy_matt\n"
                "import agy_matt.state\n"
                "root = agy_matt.resolve_workspace_root()\n"
                "feat = agy_matt.resolve_feature_dir()\n"
                "print(json.dumps({\n"
                "    'state_file': agy_matt.state.__file__,\n"
                "    'plugin_root': str(agy_matt.get_plugin_root()),\n"
                "    'workspace_root': str(root),\n"
                "    'feature_dir': str(feat),\n"
                "}))\n"
            )
            proc = subprocess.run(
                [sys.executable, "-c", probe],
                cwd=str(nested_cwd),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            info = json.loads(proc.stdout.strip())
            self.assertTrue(
                Path(info["state_file"]).resolve().is_relative_to((canonical_plugin / "scripts" / "agy_matt").resolve())
            )
            self.assertEqual(Path(info["plugin_root"]).resolve(), canonical_plugin.resolve())
            self.assertEqual(Path(info["workspace_root"]).resolve(), consumer_root.resolve())
            self.assertEqual(Path(info["feature_dir"]).resolve(), consumer_feat.resolve())
            self.assertIsNotNone(bootstrap_plugin_runtime())
            self.assertIsNotNone(get_plugin_root())


if __name__ == "__main__":
    unittest.main()
