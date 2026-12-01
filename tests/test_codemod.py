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


class TestCodemodPolyglotRunnerAutoDetection(unittest.TestCase):
    """Behavioral tests for runner auto-detection [CASCADE-01] and pre-flight check [ERR-CASCADE-04]."""

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "codemod.sh"

    def _setup_git_repo(self, repo_dir: Path):
        subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test Agent"], cwd=str(repo_dir), check=True)
        subprocess.run(["git", "config", "user.email", "agent@example.com"], cwd=str(repo_dir), check=True)

        src_file = repo_dir / "sample.ts"
        src_file.write_text("export const greeting = 'original hello';\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "initial commit"], cwd=str(repo_dir), check=True, capture_output=True)

    def test_help_mentions_runner(self):
        """Verifies --help mentions runner options."""
        res = subprocess.run([str(self.script_path), "--help"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertIn("runner", res.stdout.lower())
        self.assertIn("--runner", res.stdout)

    def test_runner_autodetect_python(self):
        """[CASCADE-01] Auto-detects python3 runner for .py transformer scripts."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            py_transformer = repo_dir / "transformer.py"
            py_transformer.write_text(
                "import sys\n"
                "from pathlib import Path\n"
                "p = Path('sample.ts')\n"
                "p.write_text(p.read_text().replace('original hello', 'python hello'))\n",
                encoding="utf-8",
            )

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add py transformer"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(py_transformer),
                    "--compiler-check",
                    "true",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stdout: {res.stdout}, stderr: {res.stderr}")
            self.assertIn("Executing AST transformer: python3", res.stdout)
            sample_content = (repo_dir / "sample.ts").read_text(encoding="utf-8")
            self.assertIn("python hello", sample_content)

    def test_runner_autodetect_python_virtualenv(self):
        """[CASCADE-01] Auto-detects active virtualenv python interpreter when VIRTUAL_ENV is set."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # Create mock virtualenv
            fake_venv = repo_dir / ".venv"
            fake_bin = fake_venv / "bin"
            fake_bin.mkdir(parents=True)
            fake_python = fake_bin / "python3"
            # Write wrapper that delegates to real python3 but can be identified
            real_python = sys.executable
            fake_python.write_text(
                f"#!/bin/sh\nexec {real_python} \"$@\"\n",
                encoding="utf-8",
            )
            fake_python.chmod(0o755)

            py_transformer = repo_dir / "transformer.py"
            py_transformer.write_text(
                "from pathlib import Path\n"
                "p = Path('sample.ts')\n"
                "p.write_text(p.read_text().replace('original hello', 'venv python hello'))\n",
                encoding="utf-8",
            )

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add venv and py transformer"], cwd=str(repo_dir), check=True, capture_output=True)

            env = os.environ.copy()
            env["VIRTUAL_ENV"] = str(fake_venv)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(py_transformer),
                    "--compiler-check",
                    "true",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stdout: {res.stdout}, stderr: {res.stderr}")
            self.assertIn(str(fake_python), res.stdout)
            sample_content = (repo_dir / "sample.ts").read_text(encoding="utf-8")
            self.assertIn("venv python hello", sample_content)

    def test_runner_autodetect_javascript(self):
        """[CASCADE-01] Auto-detects node runner for .js transformer scripts."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            js_transformer = repo_dir / "transformer.js"
            js_transformer.write_text(
                "const fs = require('fs');\n"
                "const content = fs.readFileSync('sample.ts', 'utf8');\n"
                "fs.writeFileSync('sample.ts', content.replace('original hello', 'node hello'));\n",
                encoding="utf-8",
            )

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add js transformer"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(js_transformer),
                    "--compiler-check",
                    "true",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stdout: {res.stdout}, stderr: {res.stderr}")
            self.assertIn("Executing AST transformer: node", res.stdout)
            sample_content = (repo_dir / "sample.ts").read_text(encoding="utf-8")
            self.assertIn("node hello", sample_content)

    def test_runner_autodetect_typescript_precedence(self):
        """[CASCADE-01] Auto-detects npx tsx for .ts/.tsx with fallback to tsx or node."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            ts_transformer = repo_dir / "transformer.ts"
            ts_transformer.write_text("// dummy ts transformer\n", encoding="utf-8")

            # Case A: npx is in PATH -> resolves to 'npx tsx'
            bin_dir_npx = repo_dir / "bin_npx"
            bin_dir_npx.mkdir()
            mock_npx = bin_dir_npx / "npx"
            mock_npx.write_text("#!/bin/sh\necho \"[MOCK NPX] $@\"\nexit 0\n", encoding="utf-8")
            mock_npx.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add ts and mock npx"], cwd=str(repo_dir), check=True, capture_output=True)

            env_npx = os.environ.copy()
            env_npx["PATH"] = f"{bin_dir_npx}:{env_npx['PATH']}"

            res_a = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(ts_transformer),
                    "--compiler-check",
                    "true",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env_npx,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_a.returncode, 0, f"stderr: {res_a.stderr}")
            self.assertIn("Executing AST transformer: npx tsx", res_a.stdout)

            # Case B: npx is absent, tsx is in PATH -> resolves to 'tsx'
            bin_dir_tsx = repo_dir / "bin_tsx"
            bin_dir_tsx.mkdir()
            mock_tsx = bin_dir_tsx / "tsx"
            mock_tsx.write_text("#!/bin/sh\necho \"[MOCK TSX] $@\"\nexit 0\n", encoding="utf-8")
            mock_tsx.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add mock tsx"], cwd=str(repo_dir), check=True, capture_output=True)

            # Filter out npx from PATH if present
            clean_paths = [p for p in os.environ["PATH"].split(os.pathsep) if not Path(p, "npx").exists()]
            env_tsx = os.environ.copy()
            env_tsx["PATH"] = f"{bin_dir_tsx}:{os.pathsep.join(clean_paths)}"

            res_b = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(ts_transformer),
                    "--compiler-check",
                    "true",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env_tsx,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_b.returncode, 0, f"stderr: {res_b.stderr}")
            self.assertIn("Executing AST transformer: tsx", res_b.stdout)

    def test_runner_autodetect_go(self):
        """[CASCADE-01] Auto-detects go run for .go transformer scripts."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            go_transformer = repo_dir / "transformer.go"
            go_transformer.write_text("// dummy go transformer\npackage main\nfunc main() {}\n", encoding="utf-8")

            # Mock go binary
            bin_dir = repo_dir / "mock_go_bin"
            bin_dir.mkdir()
            mock_go = bin_dir / "go"
            mock_go.write_text(
                "#!/usr/bin/env bash\n"
                "if [ \"$1\" = \"run\" ]; then\n"
                "  echo \"[MOCK GO RUN] running go script $2\"\n"
                "  exit 0\n"
                "fi\n"
                "exit 1\n",
                encoding="utf-8",
            )
            mock_go.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add go and mock"], cwd=str(repo_dir), check=True, capture_output=True)

            env = os.environ.copy()
            env["PATH"] = f"{bin_dir}:{env['PATH']}"

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(go_transformer),
                    "--compiler-check",
                    "true",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("Executing AST transformer: go run", res.stdout)
            self.assertIn("[MOCK GO RUN]", res.stdout)

    def test_runner_autodetect_executable_direct(self):
        """[CASCADE-01] Executes POSIX executable (+x) scripts directly without external runner."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # Transformer with +x permissions and custom extension (.custom)
            transformer = repo_dir / "transform.custom"
            transformer.write_text(
                "#!/usr/bin/env bash\n"
                "sed -i \"s/'original hello'/'direct hello'/g\" sample.ts\n",
                encoding="utf-8",
            )
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add executable script"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--compiler-check",
                    "true",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            sample_content = (repo_dir / "sample.ts").read_text(encoding="utf-8")
            self.assertIn("direct hello", sample_content)

    def test_runner_autodetect_bash(self):
        """[CASCADE-01] Auto-detects bash runner for .sh/.bash scripts even without +x permissions."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # Transformer with .sh extension without +x permission
            transformer = repo_dir / "transform.sh"
            transformer.write_text(
                "sed -i \"s/'original hello'/'bash hello'/g\" sample.ts\n",
                encoding="utf-8",
            )
            transformer.chmod(0o644)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add bash script"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--compiler-check",
                    "true",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("Executing AST transformer: bash", res.stdout)
            sample_content = (repo_dir / "sample.ts").read_text(encoding="utf-8")
            self.assertIn("bash hello", sample_content)

    def test_explicit_runner_override(self):
        """Overrides auto-detected runner when --runner is explicitly passed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # File is named .py, but we explicitly pass --runner bash
            script = repo_dir / "run.py"
            script.write_text(
                "sed -i \"s/'original hello'/'explicit runner hello'/g\" sample.ts\n",
                encoding="utf-8",
            )

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add script"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(script),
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
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("Executing AST transformer: bash", res.stdout)
            sample_content = (repo_dir / "sample.ts").read_text(encoding="utf-8")
            self.assertIn("explicit runner hello", sample_content)

    def test_err_cascade_04_missing_runner_aborts_before_mutation(self):
        """[ERR-CASCADE-04] Aborts with exit code 1 before file mutation when runner executable is missing from PATH."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # .go transformer when go is missing from PATH
            go_transformer = repo_dir / "transformer.go"
            go_transformer.write_text("package main\n", encoding="utf-8")

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add go script"], cwd=str(repo_dir), check=True, capture_output=True)

            # Ensure PATH has NO 'go' binary
            env = os.environ.copy()
            clean_paths = [p for p in env["PATH"].split(os.pathsep) if not Path(p, "go").exists()]
            env["PATH"] = os.pathsep.join(clean_paths)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(go_transformer),
                ],
                cwd=str(repo_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("not found in PATH", res.stderr + res.stdout)

            # Verify working tree was not mutated
            status = subprocess.run(["git", "status", "--porcelain"], cwd=str(repo_dir), capture_output=True, text=True)
            self.assertEqual(status.stdout.strip(), "")

    def test_err_cascade_04_nonexistent_custom_runner_aborts(self):
        """[ERR-CASCADE-04] Aborts with exit code 1 when explicit --runner command is missing from PATH."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            script = repo_dir / "dummy.txt"
            script.write_text("dummy\n", encoding="utf-8")

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add dummy"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(script),
                    "--runner",
                    "nonexistent_runner_binary_xyz123",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("not found in PATH", res.stderr + res.stdout)


class TestCodemodSecurityRegression(unittest.TestCase):
    """[SEC-01] Regression tests ensuring shell metacharacters are never evaluated."""

    def setUp(self) -> None:
        self.script_path = REPO_ROOT / "scripts" / "codemod.sh"

    def _setup_git_repo(self, repo_dir: Path) -> None:
        subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test Agent"], cwd=str(repo_dir), check=True)
        subprocess.run(["git", "config", "user.email", "agent@example.com"], cwd=str(repo_dir), check=True)
        (repo_dir / "sample.ts").write_text("export const x = 1;\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "initial commit"], cwd=str(repo_dir), check=True, capture_output=True)

    def test_sec01_target_shell_metacharacters_not_executed(self) -> None:
        """[SEC-01] Command substitution, backticks, and quote breakouts in --target must not execute."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir) / "repo"
            repo_dir.mkdir()
            self._setup_git_repo(repo_dir)

            transformer = repo_dir / "echo_args.py"
            transformer.write_text(
                "import json, sys\nprint('ARGV_JSON:' + json.dumps(sys.argv[1:]))\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add echo_args"], cwd=str(repo_dir), check=True, capture_output=True)

            markers_dir = Path(tmpdir) / "markers"
            markers_dir.mkdir()
            payloads = [
                f"$(touch {markers_dir / 'cmdsubst'})",
                f"`touch {markers_dir / 'backtick'}`",
                f'foo"; touch {markers_dir / "quote"}; #',
            ]

            for idx, payload in enumerate(payloads):
                res = subprocess.run(
                    [
                        str(self.script_path),
                        "--script",
                        str(transformer),
                        "--target",
                        payload,
                        "--compiler-check",
                        "true",
                    ],
                    cwd=str(repo_dir),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 0, f"Payload #{idx} failed: {res.stderr}")
                self.assertEqual(
                    list(markers_dir.iterdir()),
                    [],
                    f"Shell injection executed for --target payload #{idx}: {payload}",
                )
                self.assertIn(f'"--target", "{payload.replace(chr(34), chr(92) + chr(34))}"', res.stdout)

    def test_sec01_script_path_shell_metacharacters_not_executed(self) -> None:
        """[SEC-01] Shell metacharacters in --script filename must not execute via eval."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir) / "repo"
            repo_dir.mkdir()
            self._setup_git_repo(repo_dir)

            marker_name = "pwned_script"
            malicious_name = f"tr_$(touch {marker_name}).py"
            transformer = repo_dir / malicious_name
            transformer.write_text("print('SAFE_SCRIPT_RAN')\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add script"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                    "--compiler-check",
                    "true",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertIn("SAFE_SCRIPT_RAN", res.stdout)
            self.assertFalse((repo_dir / marker_name).exists(), "Shell injection executed via --script filename")

    def test_sec01_tier2_verify_build_with_spaces_and_dollar_in_repo_root(self) -> None:
        """[SEC-01] Tier 2 repo_root/scripts/verify-build.sh executes safely with spaces and '$' in path."""
        with tempfile.TemporaryDirectory() as tmpdir:
            marker_name = "pwned_root"
            repo_dir = Path(tmpdir) / f"repo space $(touch {marker_name})"
            repo_dir.mkdir()
            self._setup_git_repo(repo_dir)

            scripts_dir = repo_dir / "scripts"
            scripts_dir.mkdir()
            verify_script = scripts_dir / "verify-build.sh"
            verify_script.write_text("#!/usr/bin/env bash\necho 'SPACE_VERIFY_OK'\nexit 0\n", encoding="utf-8")
            verify_script.chmod(0o755)

            subdir = repo_dir / "sub"
            subdir.mkdir()
            transformer = subdir / "tr.py"
            transformer.write_text("print('TR_OK')\n", encoding="utf-8")

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "setup"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.script_path),
                    "--script",
                    str(transformer),
                ],
                cwd=str(subdir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stdout: {res.stdout}\nstderr: {res.stderr}")
            self.assertIn("SPACE_VERIFY_OK", res.stdout)
            self.assertFalse((subdir / marker_name).exists(), "Shell injection executed via repo_root path")


if __name__ == "__main__":
    unittest.main()

