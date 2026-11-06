#!/usr/bin/env python3
"""
Unit and behavioral tests for the 4-Tier Polyglot Compiler Auto-Rollback Cascade in scripts/codemod.sh.
[CASCADE-02, CASCADE-04, EDGE-CASCADE-01, EDGE-CASCADE-02]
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


class TestCodemodPolyglotCompilerCascade(unittest.TestCase):
    """Behavioral tests for the 4-tier Polyglot Compiler Auto-Rollback Cascade."""

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "codemod.sh"

    def _setup_git_repo(self, repo_dir: Path):
        subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test Agent"], cwd=str(repo_dir), check=True)
        subprocess.run(["git", "config", "user.email", "agent@example.com"], cwd=str(repo_dir), check=True)

        src_file = repo_dir / "sample.ts"
        src_file.write_text("export const greeting = 'initial';\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "initial commit"], cwd=str(repo_dir), check=True, capture_output=True)

    def _create_mock_bin(self, repo_dir: Path, name: str, script_body: str) -> Path:
        bin_dir = repo_dir / f"mock_bin_{name}"
        bin_dir.mkdir(parents=True, exist_ok=True)
        bin_file = bin_dir / name
        bin_file.write_text(f"#!/usr/bin/env bash\n{script_body}\n", encoding="utf-8")
        bin_file.chmod(0o755)
        return bin_dir

    def test_tier_1_explicit_compiler_check_flag(self):
        """[CASCADE-02] Tier 1: CLI flag --compiler-check overrides verify-build.sh and manifests."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # Tier 2 script to prove Tier 1 takes precedence
            scripts_dir = repo_dir / "scripts"
            scripts_dir.mkdir()
            verify_script = scripts_dir / "verify-build.sh"
            verify_script.write_text("#!/usr/bin/env bash\necho 'TIER 2 EXECUTED' >&2\nexit 1\n", encoding="utf-8")
            verify_script.chmod(0o755)

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--compiler-check",
                    "echo 'TIER 1 EXECUTED'",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("TIER 1 EXECUTED", res.stdout)
            self.assertNotIn("TIER 2 EXECUTED", res.stderr + res.stdout)

    def test_tier_2_executable_verify_build_script(self):
        """[CASCADE-02] Tier 2: Uses root ./scripts/verify-build.sh when executable and present."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            scripts_dir = repo_dir / "scripts"
            scripts_dir.mkdir()
            verify_script = scripts_dir / "verify-build.sh"
            verify_script.write_text("#!/usr/bin/env bash\necho 'TIER 2 EXECUTED'\nexit 0\n", encoding="utf-8")
            verify_script.chmod(0o755)

            # Manifest to show Tier 2 takes precedence over Tier 3
            (repo_dir / "pyproject.toml").write_text("[tool.mypy]\n", encoding="utf-8")

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("TIER 2 EXECUTED", res.stdout)
            self.assertIn("verify-build.sh", res.stdout)

    def test_tier_2_non_executable_verify_build_script_bypassed(self):
        """[CASCADE-02] Tier 2: Non-executable ./scripts/verify-build.sh is bypassed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            scripts_dir = repo_dir / "scripts"
            scripts_dir.mkdir()
            verify_script = scripts_dir / "verify-build.sh"
            verify_script.write_text("#!/usr/bin/env bash\necho 'SHOULD NOT RUN'\nexit 1\n", encoding="utf-8")
            verify_script.chmod(0o644)  # Not executable

            mock_cargo_dir = self._create_mock_bin(repo_dir, "cargo", "echo 'MOCK CARGO CHECK'; exit 0")
            (repo_dir / "Cargo.toml").write_text("[package]\nname = \"dummy\"\n", encoding="utf-8")

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            env = os.environ.copy()
            env["PATH"] = f"{mock_cargo_dir}:{env['PATH']}"

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("MOCK CARGO CHECK", res.stdout)
            self.assertNotIn("SHOULD NOT RUN", res.stderr + res.stdout)

    def test_tier_3_python_mypy_precedence(self):
        """[CASCADE-02] Tier 3: Python manifest resolves to python3 -m mypy . when mypy available."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            (repo_dir / "pyproject.toml").write_text("[tool.mypy]\n", encoding="utf-8")
            (repo_dir / "app.py").write_text("x: int = 1\n", encoding="utf-8")
            mock_mypy_dir = self._create_mock_bin(repo_dir, "mypy", "echo 'MOCK MYPY RUNNING'; exit 0")

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            env = os.environ.copy()
            env["PATH"] = f"{mock_mypy_dir}:{env['PATH']}"

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("python3 -m mypy .", res.stdout)

    def test_tier_3_python_ruff_fallback(self):
        """[CASCADE-02] Tier 3: Python manifest falls back to ruff check . when mypy missing but ruff present."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            (repo_dir / "setup.cfg").write_text("[metadata]\nname = dummy\n", encoding="utf-8")
            (repo_dir / "app.py").write_text("x: int = 1\n", encoding="utf-8")
            mock_bin_dir = repo_dir / "mock_bin_ruff"
            mock_bin_dir.mkdir(parents=True, exist_ok=True)
            (mock_bin_dir / "ruff").write_text("#!/usr/bin/env bash\necho 'MOCK RUFF RUNNING'\nexit 0\n", encoding="utf-8")
            (mock_bin_dir / "ruff").chmod(0o755)

            real_python = sys.executable
            (mock_bin_dir / "python3").write_text(
                f"#!/bin/sh\n"
                f"if [ \"$1\" = \"-m\" ] && [ \"$2\" = \"mypy\" ]; then\n"
                f"    exit 1\n"
                f"fi\n"
                f"exec {real_python} \"$@\"\n",
                encoding="utf-8",
            )
            (mock_bin_dir / "python3").chmod(0o755)

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            env = os.environ.copy()
            clean_paths = [p for p in env["PATH"].split(os.pathsep) if not Path(p, "mypy").exists()]
            clean_paths.insert(0, str(mock_bin_dir))
            env["PATH"] = os.pathsep.join(clean_paths)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("ruff check .", res.stdout)

    def test_tier_3_rust_cargo_check(self):
        """[CASCADE-02] Tier 3: Cargo.toml resolves to cargo check."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            (repo_dir / "Cargo.toml").write_text("[package]\nname = \"dummy\"\n", encoding="utf-8")
            mock_cargo_dir = self._create_mock_bin(repo_dir, "cargo", "echo 'MOCK CARGO RUNNING'; exit 0")

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            env = os.environ.copy()
            env["PATH"] = f"{mock_cargo_dir}:{env['PATH']}"

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("cargo check", res.stdout)
            self.assertIn("MOCK CARGO RUNNING", res.stdout)

    def test_tier_3_go_mod_go_vet(self):
        """[CASCADE-02] Tier 3: go.mod resolves to go vet ./..."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            (repo_dir / "go.mod").write_text("module example.com/test\n\ngo 1.21\n", encoding="utf-8")
            mock_go_dir = self._create_mock_bin(repo_dir, "go", "echo 'MOCK GO VET RUNNING'; exit 0")

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            env = os.environ.copy()
            env["PATH"] = f"{mock_go_dir}:{env['PATH']}"

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("go vet ./...", res.stdout)
            self.assertIn("MOCK GO VET RUNNING", res.stdout)

    def test_tier_3_typescript_package_json(self):
        """[CASCADE-02] Tier 3: package.json resolves to npx tsc --noEmit."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            (repo_dir / "package.json").write_text("{\"name\": \"dummy\"}\n", encoding="utf-8")
            mock_npx_dir = self._create_mock_bin(repo_dir, "npx", "echo 'MOCK NPX TSC RUNNING'; exit 0")

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            env = os.environ.copy()
            env["PATH"] = f"{mock_npx_dir}:{env['PATH']}"

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("npx tsc --noEmit", res.stdout)
            self.assertIn("MOCK NPX TSC RUNNING", res.stdout)

    def test_tier_4_advisory_skip_when_no_manifest(self):
        """[CASCADE-02] Tier 4: Advisory warning logged and compiler step skipped without failing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            combined = res.stderr + res.stdout
            self.assertTrue(
                "advisory" in combined.lower() or "skipping" in combined.lower() or "warning" in combined.lower(),
                f"Expected advisory warning in output: {combined}",
            )
            sample_content = (repo_dir / "sample.ts").read_text(encoding="utf-8")
            self.assertIn("mod", sample_content)

    def test_edge_cascade_01_script_language_matching_in_multimanifest(self):
        """[EDGE-CASCADE-01] Multi-manifest workspace prioritizes compiler matching script language."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # Both package.json and pyproject.toml present
            (repo_dir / "package.json").write_text("{\"name\": \"polyglot\"}\n", encoding="utf-8")
            (repo_dir / "pyproject.toml").write_text("[tool.mypy]\n", encoding="utf-8")

            mock_mypy_dir = self._create_mock_bin(repo_dir, "mypy", "echo 'PYPROJECT MYPY EXECUTED'; exit 0")

            py_transformer = repo_dir / "transform.py"
            py_transformer.write_text("import sys\n", encoding="utf-8")

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            env = os.environ.copy()
            env["PATH"] = f"{mock_mypy_dir}:{env['PATH']}"

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(py_transformer),
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("python3 -m mypy .", res.stdout)
            self.assertNotIn("npx tsc --noEmit", res.stdout)

    def test_cascade_04_auto_rollback_restores_workspace_on_compiler_failure(self):
        """[CASCADE-04] Compiler failure logs [AUTO-ROLLBACK], runs checkout/clean, and exits 1."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            transformer = repo_dir / "transform.sh"
            transformer.write_text(
                "#!/usr/bin/env bash\n"
                "echo 'corrupt modification' >> sample.ts\n"
                "echo 'untracked artifact' > untracked.tmp\n",
                encoding="utf-8",
            )
            transformer.chmod(0o755)

            (repo_dir / "Cargo.toml").write_text("[package]\nname = \"dummy\"\n", encoding="utf-8")
            mock_cargo_dir = self._create_mock_bin(repo_dir, "cargo", "echo 'SYNTAX ERROR' >&2; exit 2")

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            original_sample = (repo_dir / "sample.ts").read_text(encoding="utf-8")

            env = os.environ.copy()
            env["PATH"] = f"{mock_cargo_dir}:{env['PATH']}"

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("[AUTO-ROLLBACK]", res.stderr + res.stdout)

            # Assert sample.ts restored to clean state
            self.assertEqual((repo_dir / "sample.ts").read_text(encoding="utf-8"), original_sample)
            # Assert untracked.tmp was wiped out by git clean -fd
            self.assertFalse((repo_dir / "untracked.tmp").exists())

    def test_edge_cascade_02_preserves_gitignored_files_during_rollback(self):
        """[EDGE-CASCADE-02] Auto-rollback preserves untracked files ignored by .gitignore."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            (repo_dir / ".gitignore").write_text("*.ignored\n", encoding="utf-8")
            (repo_dir / "important.ignored").write_text("preserve me\n", encoding="utf-8")

            transformer = repo_dir / "transform.sh"
            transformer.write_text(
                "#!/usr/bin/env bash\n"
                "echo 'corrupt' >> sample.ts\n"
                "echo 'ephemeral' > ephemeral.tmp\n",
                encoding="utf-8",
            )
            transformer.chmod(0o755)

            subprocess.run(["git", "add", ".gitignore", "transform.sh"], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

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
            self.assertIn("[AUTO-ROLLBACK]", res.stderr + res.stdout)

            # Ignored file MUST still exist!
            self.assertTrue((repo_dir / "important.ignored").exists())
            self.assertEqual((repo_dir / "important.ignored").read_text(encoding="utf-8"), "preserve me\n")
            # Ephemeral untracked file NOT in gitignore MUST be deleted
            self.assertFalse((repo_dir / "ephemeral.tmp").exists())

    def test_tier_1_complex_compiler_check_command(self):
        """[CASCADE-02] Tier 1: Complex command with flags, pipes, quotes in --compiler-check."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--compiler-check",
                    "echo 'one two' | grep -q 'two' && python3 -c 'import sys; sys.exit(0)'",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("[SUCCESS]", res.stdout)

    def test_tier_1_whitespace_compiler_check_rejected(self):
        """[CASCADE-02] Tier 1: Whitespace-only argument to --compiler-check is rejected with code 1."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            transformer = repo_dir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--compiler-check",
                    "   ",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("Error: --compiler-check requires a command string", res.stderr)

    def test_tier_2_subdirectory_workspace_root_discovery(self):
        """[CASCADE-02] Tier 2: Resolves root ./scripts/verify-build.sh when invoked from subdirectory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            scripts_dir = repo_dir / "scripts"
            scripts_dir.mkdir()
            verify_script = scripts_dir / "verify-build.sh"
            verify_script.write_text("#!/usr/bin/env bash\necho 'ROOT TIER 2 EXECUTED'\nexit 0\n", encoding="utf-8")
            verify_script.chmod(0o755)

            subdir = repo_dir / "subdir"
            subdir.mkdir()
            transformer = subdir / "transform.sh"
            transformer.write_text("#!/usr/bin/env bash\necho 'mod' >> ../sample.ts\n", encoding="utf-8")
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--runner",
                    "bash",
                    "--verbose",
                ],
                cwd=str(subdir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("ROOT TIER 2 EXECUTED", res.stdout)


if __name__ == "__main__":
    unittest.main()
