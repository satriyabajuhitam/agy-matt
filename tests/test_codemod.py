#!/usr/bin/env python3
"""
Unit and behavioral tests for the Codemod Engine & 3-Step Auto-Rollback Gate.
Ticket 01 (Track 6): scripts/codemod.sh, skills/codemod/SKILL.md, and templates.
"""

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestCodemodScriptIntegrity(unittest.TestCase):
    """Tests script presence, permissions, and shebang."""

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "codemod.sh"

    def test_script_exists_and_is_executable(self):
        self.assertTrue(self.script_path.exists(), f"{self.script_path} must exist")
        self.assertTrue(
            os.access(self.script_path, os.X_OK),
            f"{self.script_path} must be executable (+x)",
        )
        mode = self.script_path.stat().st_mode & 0o777
        self.assertEqual(mode, 0o755, f"{self.script_path} must have 0755 permissions, got {oct(mode)}")

    def test_script_shebang(self):
        if not self.script_path.exists():
            self.skipTest("Script does not exist yet")
        first_line = self.script_path.read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(first_line.strip(), "#!/usr/bin/env bash")

    def test_templates_exist_and_non_empty(self):
        ts_morph_template = REPO_ROOT / "skills" / "codemod" / "resources" / "ts-morph-transformer.ts"
        native_ts_template = REPO_ROOT / "skills" / "codemod" / "resources" / "native-ts-transformer.ts"

        self.assertTrue(ts_morph_template.exists(), f"Template missing: {ts_morph_template}")
        self.assertTrue(native_ts_template.exists(), f"Template missing: {native_ts_template}")

        self.assertGreater(ts_morph_template.stat().st_size, 100, "ts-morph template must not be empty")
        self.assertGreater(native_ts_template.stat().st_size, 100, "native-ts template must not be empty")

        ts_morph_content = ts_morph_template.read_text(encoding="utf-8")
        native_ts_content = native_ts_template.read_text(encoding="utf-8")

        # Invariant: No 'any' in templates
        self.assertNotIn(": any", ts_morph_content, "ts-morph template must not contain 'any'")
        self.assertNotIn("as any", ts_morph_content, "ts-morph template must not contain 'as any'")
        self.assertNotIn(": any", native_ts_content, "native-ts template must not contain 'any'")
        self.assertNotIn("as any", native_ts_content, "native-ts template must not contain 'as any'")


class TestCodemodCLIBehavior(unittest.TestCase):
    """Behavioral tests for scripts/codemod.sh CLI options and gates."""

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "codemod.sh"

    def _setup_git_repo(self, repo_dir: Path):
        subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test Agent"], cwd=str(repo_dir), check=True)
        subprocess.run(["git", "config", "user.email", "agent@example.com"], cwd=str(repo_dir), check=True)

        # Create initial test file
        src_file = repo_dir / "sample.ts"
        src_file.write_text("export const greeting = 'hello world';\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "initial commit"], cwd=str(repo_dir), check=True, capture_output=True)

    def test_help_flag(self):
        res = subprocess.run([str(self.script_path), "--help"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertIn("Usage:", res.stdout)
        self.assertIn("--script", res.stdout)
        self.assertIn("--dry-run", res.stdout)

    def test_missing_script_flag_rejection(self):
        res = subprocess.run([str(self.script_path)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 1)
        self.assertIn("Error", res.stderr + res.stdout)
        self.assertIn("--script", res.stderr + res.stdout)

    def test_nonexistent_script_rejection(self):
        res = subprocess.run([str(self.script_path), "--script", "does-not-exist.ts"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 1)
        self.assertIn("not found", res.stderr + res.stdout)

    def test_preflight_dirty_working_tree_rejection(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # Make working tree dirty with uncommitted modification
            dirty_file = repo_dir / "sample.ts"
            dirty_file.write_text("export const greeting = 'dirty modification';\n", encoding="utf-8")

            # Dummy transformer
            dummy_script = repo_dir / "transform.sh"
            dummy_script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            dummy_script.chmod(0o755)

            res = subprocess.run(
                [str(self.script_path), "--script", str(dummy_script), "--runner", "bash"],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("Working tree contains uncommitted changes", res.stderr + res.stdout)
            # Ensure dirty file was NOT wiped out
            self.assertEqual(dirty_file.read_text(encoding="utf-8"), "export const greeting = 'dirty modification';\n")

    def test_successful_transform_and_compiler_pass(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # Dummy transformer that updates sample.ts
            transformer = repo_dir / "transform.sh"
            transformer.write_text(
                "#!/usr/bin/env bash\nsed -i \"s/'hello world'/'hello antigravity'/g\" sample.ts\n",
                encoding="utf-8",
            )
            transformer.chmod(0o755)

            # Commit the transformer so working tree is clean
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add transformer"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--compiler-check",
                    "true",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0)
            sample_content = (repo_dir / "sample.ts").read_text(encoding="utf-8")
            self.assertIn("hello antigravity", sample_content)

    def test_compiler_failure_triggers_auto_rollback(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # Transformer that introduces breaking syntax
            transformer = repo_dir / "transform.sh"
            transformer.write_text(
                "#!/usr/bin/env bash\necho 'corrupt syntax !!!' >> sample.ts\n",
                encoding="utf-8",
            )
            transformer.chmod(0o755)

            # Commit the transformer so working tree is clean
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add transformer"], cwd=str(repo_dir), check=True, capture_output=True)

            original_sample = (repo_dir / "sample.ts").read_text(encoding="utf-8")

            # Run with compiler check that fails (false)
            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--compiler-check",
                    "false",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("AUTO-ROLLBACK", res.stderr + res.stdout)

            # Crucial assertion: sample.ts must be restored to original clean state
            restored_sample = (repo_dir / "sample.ts").read_text(encoding="utf-8")
            self.assertEqual(restored_sample, original_sample)

    def test_dry_run_displays_diff_and_rolls_back(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            transformer = repo_dir / "transform.sh"
            transformer.write_text(
                "#!/usr/bin/env bash\nsed -i \"s/'hello world'/'dry run diff test'/g\" sample.ts\n",
                encoding="utf-8",
            )
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add transformer"], cwd=str(repo_dir), check=True, capture_output=True)

            original_sample = (repo_dir / "sample.ts").read_text(encoding="utf-8")

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--dry-run",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0)
            self.assertIn("DRY-RUN", res.stdout)
            self.assertIn("sample.ts", res.stdout)

            # Working tree must be untouched after dry-run
            restored_sample = (repo_dir / "sample.ts").read_text(encoding="utf-8")
            self.assertEqual(restored_sample, original_sample)

    def test_verbose_flag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add transformer"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--compiler-check",
                    "true",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0)
            self.assertIn("[VERBOSE]", res.stdout)


if __name__ == "__main__":
    unittest.main()
