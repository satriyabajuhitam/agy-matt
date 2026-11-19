"""
Unit and integration tests for Git Hook Installer, CI Workflow, and Lifecycle Quality Gate (Ticket 04).
Zero third-party dependencies; uses Python standard library unittest.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import ManifestValidator


class TestGitHookInstaller(unittest.TestCase):
    def test_installer_script_exists_and_is_executable(self):
        installer = REPO_ROOT / "scripts" / "install-git-hooks.sh"
        self.assertTrue(installer.exists(), f"Installer script not found at {installer}")
        self.assertTrue(
            os.access(installer, os.X_OK),
            f"Installer script at {installer} must be executable (+x)",
        )

    def _setup_temp_git_repo(self, tmppath: Path) -> Path:
        """Helper to initialize an isolated git repo with standard test user and scripts scaffolding."""
        subprocess.run(["git", "init"], cwd=str(tmppath), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(tmppath), check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(tmppath), check=True)

        scripts_dir = tmppath / "scripts"
        scripts_dir.mkdir(parents=True)
        installer = REPO_ROOT / "scripts" / "install-git-hooks.sh"
        if not installer.exists():
            self.fail("scripts/install-git-hooks.sh does not exist")
        shutil.copy(installer, scripts_dir / "install-git-hooks.sh")
        return scripts_dir

    def test_installer_in_temp_git_repo(self):
        """Test installing the pre-commit hook in an isolated temporary Git repository."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = self._setup_temp_git_repo(tmppath)

            shutil.copy(
                REPO_ROOT / "scripts" / "verify-plugin-integrity.sh",
                scripts_dir / "verify-plugin-integrity.sh",
            )
            # Copy internal scripts for execution if needed
            shutil.copytree(
                REPO_ROOT / "scripts" / "internal",
                scripts_dir / "internal",
            )

            # Run installer script
            result = subprocess.run(
                ["bash", str(scripts_dir / "install-git-hooks.sh")],
                cwd=tmpdir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                result.returncode,
                0,
                f"install-git-hooks.sh failed: {result.stderr}\nOutput: {result.stdout}",
            )

            hook_path = tmppath / ".git" / "hooks" / "pre-commit"
            self.assertTrue(hook_path.exists(), "pre-commit hook was not created in .git/hooks/")
            self.assertTrue(
                os.access(hook_path, os.X_OK),
                "pre-commit hook must be executable (+x)",
            )

            # Verify idempotency by running installer a second time
            result2 = subprocess.run(
                ["bash", str(scripts_dir / "install-git-hooks.sh")],
                cwd=tmpdir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result2.returncode, 0, "Second invocation must succeed idempotently")
            self.assertTrue(hook_path.exists())

    def test_pre_commit_hook_blocks_on_integrity_failure(self):
        """Verify that pre-commit hook blocks commits if verify-plugin-integrity.sh fails."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = self._setup_temp_git_repo(tmppath)

            # Create a mock verify-plugin-integrity.sh that fails
            failing_validator = scripts_dir / "verify-plugin-integrity.sh"
            failing_validator.write_text(
                "#!/usr/bin/env bash\necho 'Integrity failure mock' >&2\nexit 1\n",
                encoding="utf-8",
            )
            os.chmod(failing_validator, 0o755)

            # Install the hook
            subprocess.run(["bash", str(scripts_dir / "install-git-hooks.sh")], cwd=tmpdir, check=True)

            # Stage a test file and attempt commit
            test_file = tmppath / "test.txt"
            test_file.write_text("Hello", encoding="utf-8")
            subprocess.run(["git", "add", "test.txt"], cwd=tmpdir, check=True)

            commit_result = subprocess.run(
                ["git", "commit", "-m", "test commit"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(
                commit_result.returncode,
                0,
                "Pre-commit hook must reject git commit when integrity validator fails",
            )
            self.assertIn("Integrity failure mock", commit_result.stderr + commit_result.stdout)

            # Now replace with a passing validator
            passing_validator = scripts_dir / "verify-plugin-integrity.sh"
            passing_validator.write_text(
                "#!/usr/bin/env bash\necho 'Integrity passed mock'\nexit 0\n",
                encoding="utf-8",
            )
            os.chmod(passing_validator, 0o755)

            commit_result_pass = subprocess.run(
                ["git", "commit", "-m", "test commit"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                commit_result_pass.returncode,
                0,
                f"Pre-commit hook must allow commit when integrity validator passes: {commit_result_pass.stderr}",
            )


class TestHooksQualityGate(unittest.TestCase):
    def test_hooks_json_validates_cleanly(self):
        hooks_path = REPO_ROOT / "hooks.json"
        validator = ManifestValidator()
        errors = validator.validate_hooks(hooks_path)
        self.assertEqual(errors, [], f"hooks.json failed validation: {errors}")

    def test_hooks_json_contains_plugin_integrity_check(self):
        hooks_path = REPO_ROOT / "hooks.json"
        content = hooks_path.read_text(encoding="utf-8")
        data = json.loads(content)

        quality_gate = data.get("matt-quality-gate", {})
        stop_hooks = quality_gate.get("Stop", [])
        expected_gate_cmd = "bash -c '[ -f \"./scripts/adaptive-gate.sh\" ] && [ -x \"./scripts/adaptive-gate.sh\" ] && exec ./scripts/adaptive-gate.sh || exit 0'"

        found_gate = False
        for hook in stop_hooks:
            if hook.get("command") == expected_gate_cmd and hook.get("timeout") == 60:
                found_gate = True
                break

        self.assertTrue(
            found_gate,
            f"hooks.json must contain a Stop hook running exact command '{expected_gate_cmd}' with 60-second timeout",
        )

        research_cache = data.get("matt-research-cache", {})
        pre_tool_hooks = research_cache.get("PreToolUse", [])
        expected_cache_cmd = "bash -c '[ -f \"./hooks/research-cache.sh\" ] && [ -x \"./hooks/research-cache.sh\" ] && exec ./hooks/research-cache.sh || exit 0'"

        found_cache = False
        for entry in pre_tool_hooks:
            if entry.get("matcher") == "read_url_content":
                for hook in entry.get("hooks", []):
                    if hook.get("command") == expected_cache_cmd and hook.get("timeout") == 30:
                        found_cache = True
                        break

        self.assertTrue(
            found_cache,
            f"hooks.json must contain a PreToolUse hook running exact command '{expected_cache_cmd}' with 30-second timeout",
        )

    def test_hooks_json_precheck_absent_in_foreign_workspace(self) -> None:
        """[HOOK-PRECHECK-01] Missing local script in foreign workspace PWD exits 0 immediately without error."""
        hooks_path = REPO_ROOT / "hooks.json"
        data = json.loads(hooks_path.read_text(encoding="utf-8"))

        gate_cmd = data["matt-quality-gate"]["Stop"][0]["command"]
        cache_cmd = data["matt-research-cache"]["PreToolUse"][0]["hooks"][0]["command"]

        with tempfile.TemporaryDirectory() as foreign_dir:
            for label, cmd in [("quality-gate", gate_cmd), ("research-cache", cache_cmd)]:
                t0 = time.perf_counter()
                res = subprocess.run(
                    ["bash", "-c", cmd],
                    cwd=foreign_dir,
                    input='{"terminationReason": "NO_TOOL_CALL"}',
                    capture_output=True,
                    text=True,
                )
                duration = time.perf_counter() - t0

                self.assertEqual(
                    res.returncode,
                    0,
                    f"Hook {label} in foreign dir failed with code {res.returncode}: {res.stderr}",
                )
                self.assertEqual(
                    res.stderr,
                    "",
                    f"Hook {label} emitted shell errors in foreign workspace: {res.stderr}",
                )
                self.assertEqual(
                    res.stdout,
                    "",
                    f"Hook {label} emitted unexpected stdout in foreign workspace: {res.stdout}",
                )
                self.assertLess(
                    duration,
                    1.0,
                    f"Hook {label} took too long to exit when script is absent: {duration:.4f}s",
                )

    def test_hooks_json_precheck_existing_script_exec_and_stdin(self) -> None:
        """[HOOK-PRECHECK-02] Existing local script executes via exec and inherits stdin payload intact."""
        hooks_path = REPO_ROOT / "hooks.json"
        data = json.loads(hooks_path.read_text(encoding="utf-8"))

        gate_cmd = data["matt-quality-gate"]["Stop"][0]["command"]
        cache_cmd = data["matt-research-cache"]["PreToolUse"][0]["hooks"][0]["command"]

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            hooks_dir = tmppath / "hooks"
            hooks_dir.mkdir(parents=True)

            mock_gate = scripts_dir / "adaptive-gate.sh"
            mock_gate.write_text(
                "#!/usr/bin/env bash\n"
                "read -r input_line\n"
                "echo \"GATE_ECHO: $input_line\"\n"
                "exit 0\n",
                encoding="utf-8",
            )
            mock_gate.chmod(0o755)

            mock_cache = hooks_dir / "research-cache.sh"
            mock_cache.write_text(
                "#!/usr/bin/env bash\n"
                "read -r input_line\n"
                "echo \"CACHE_ECHO: $input_line\"\n"
                "exit 0\n",
                encoding="utf-8",
            )
            mock_cache.chmod(0o755)

            gate_res = subprocess.run(
                ["bash", "-c", gate_cmd],
                cwd=tmpdir,
                input='{"test_key": "gate_value"}\n',
                capture_output=True,
                text=True,
            )
            self.assertEqual(gate_res.returncode, 0)
            self.assertIn('GATE_ECHO: {"test_key": "gate_value"}', gate_res.stdout)

            cache_res = subprocess.run(
                ["bash", "-c", cache_cmd],
                cwd=tmpdir,
                input='{"test_key": "cache_value"}\n',
                capture_output=True,
                text=True,
            )
            self.assertEqual(cache_res.returncode, 0)
            self.assertIn('CACHE_ECHO: {"test_key": "cache_value"}', cache_res.stdout)

    def test_hooks_quality_gate_error_passthrough(self) -> None:
        """[ERR-HOOK-MALFORMED-01] Non-zero script failures, stderr, and stdout pass through transparently via exec."""
        hooks_path = REPO_ROOT / "hooks.json"
        data = json.loads(hooks_path.read_text(encoding="utf-8"))

        gate_cmd = data["matt-quality-gate"]["Stop"][0]["command"]
        cache_cmd = data["matt-research-cache"]["PreToolUse"][0]["hooks"][0]["command"]

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            hooks_dir = tmppath / "hooks"
            hooks_dir.mkdir(parents=True)

            mock_gate = scripts_dir / "adaptive-gate.sh"
            mock_gate.write_text(
                "#!/usr/bin/env bash\n"
                "echo 'GATE_STDOUT_ERROR_PAYLOAD'\n"
                "echo 'GATE_STDERR_FATAL_ERROR' >&2\n"
                "exit 42\n",
                encoding="utf-8",
            )
            mock_gate.chmod(0o755)

            mock_cache = hooks_dir / "research-cache.sh"
            mock_cache.write_text(
                "#!/usr/bin/env bash\n"
                "echo 'CACHE_STDOUT_ERROR_PAYLOAD'\n"
                "echo 'CACHE_STDERR_FATAL_ERROR' >&2\n"
                "exit 99\n",
                encoding="utf-8",
            )
            mock_cache.chmod(0o755)

            gate_res = subprocess.run(
                ["bash", "-c", gate_cmd],
                cwd=tmpdir,
                input='{"test": 1}\n',
                capture_output=True,
                text=True,
            )
            self.assertEqual(gate_res.returncode, 42)
            self.assertIn("GATE_STDOUT_ERROR_PAYLOAD", gate_res.stdout)
            self.assertIn("GATE_STDERR_FATAL_ERROR", gate_res.stderr)

            cache_res = subprocess.run(
                ["bash", "-c", cache_cmd],
                cwd=tmpdir,
                input='{"test": 2}\n',
                capture_output=True,
                text=True,
            )
            self.assertEqual(cache_res.returncode, 99)
            self.assertIn("CACHE_STDOUT_ERROR_PAYLOAD", cache_res.stdout)
            self.assertIn("CACHE_STDERR_FATAL_ERROR", cache_res.stderr)

    def test_hooks_quality_gate_non_executable_fallback(self) -> None:
        """[ERR-HOOK-NONEXEC-01] Non-executable script file in PWD fails safe with exit code 0 via fallback."""
        hooks_path = REPO_ROOT / "hooks.json"
        data = json.loads(hooks_path.read_text(encoding="utf-8"))

        gate_cmd = data["matt-quality-gate"]["Stop"][0]["command"]
        cache_cmd = data["matt-research-cache"]["PreToolUse"][0]["hooks"][0]["command"]

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            hooks_dir = tmppath / "hooks"
            hooks_dir.mkdir(parents=True)

            mock_gate = scripts_dir / "adaptive-gate.sh"
            mock_gate.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
            mock_gate.chmod(0o644)  # non-executable

            mock_cache = hooks_dir / "research-cache.sh"
            mock_cache.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
            mock_cache.chmod(0o644)  # non-executable

            gate_res = subprocess.run(
                ["bash", "-c", gate_cmd],
                cwd=tmpdir,
                input='{"terminationReason": "NO_TOOL_CALL"}\n',
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                gate_res.returncode,
                0,
                f"Non-executable adaptive-gate.sh failed to exit 0: code={gate_res.returncode}, stderr={gate_res.stderr}",
            )
            self.assertEqual(
                gate_res.stderr,
                "",
                f"Non-executable adaptive-gate.sh emitted unexpected stderr: {gate_res.stderr}",
            )

            cache_res = subprocess.run(
                ["bash", "-c", cache_cmd],
                cwd=tmpdir,
                input='{"test": 1}\n',
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                cache_res.returncode,
                0,
                f"Non-executable research-cache.sh failed to exit 0: code={cache_res.returncode}, stderr={cache_res.stderr}",
            )
            self.assertEqual(
                cache_res.stderr,
                "",
                f"Non-executable research-cache.sh emitted unexpected stderr: {cache_res.stderr}",
            )

    def test_hooks_quality_gate_timeout_contracts(self) -> None:
        """[EDGE-HOOK-TIMEOUT-01] 60s and 30s timeout contracts preserved in hooks.json."""
        hooks_path = REPO_ROOT / "hooks.json"
        data = json.loads(hooks_path.read_text(encoding="utf-8"))

        quality_gate = data.get("matt-quality-gate", {})
        stop_hooks = quality_gate.get("Stop", [])
        self.assertTrue(len(stop_hooks) > 0, "No Stop hook found in matt-quality-gate")
        self.assertIsInstance(stop_hooks[0].get("timeout"), int)
        self.assertEqual(stop_hooks[0].get("timeout"), 60, "matt-quality-gate Stop timeout must be 60")

        research_cache = data.get("matt-research-cache", {})
        pre_tool_hooks = research_cache.get("PreToolUse", [])
        self.assertTrue(len(pre_tool_hooks) > 0, "No PreToolUse entry found in matt-research-cache")
        cache_hooks = pre_tool_hooks[0].get("hooks", [])
        self.assertTrue(len(cache_hooks) > 0, "No hooks under PreToolUse found in matt-research-cache")
        self.assertIsInstance(cache_hooks[0].get("timeout"), int)
        self.assertEqual(cache_hooks[0].get("timeout"), 30, "matt-research-cache timeout must be 30")

    def test_hooks_quality_gate_whitespace_and_symlink_resilience(self) -> None:
        """[EDGE-HOOK-WHITESPACE-01] Working directory with spaces, special characters, or symlinks evaluates safely."""
        hooks_path = REPO_ROOT / "hooks.json"
        data = json.loads(hooks_path.read_text(encoding="utf-8"))

        gate_cmd = data["matt-quality-gate"]["Stop"][0]["command"]
        cache_cmd = data["matt-research-cache"]["PreToolUse"][0]["hooks"][0]["command"]

        # Structural validation: shell test expressions must quote target script paths to prevent word-splitting
        self.assertIn('[ -f "./scripts/adaptive-gate.sh" ]', gate_cmd)
        self.assertIn('[ -x "./scripts/adaptive-gate.sh" ]', gate_cmd)
        self.assertIn('[ -f "./hooks/research-cache.sh" ]', cache_cmd)
        self.assertIn('[ -x "./hooks/research-cache.sh" ]', cache_cmd)

        with tempfile.TemporaryDirectory() as tmpdir:
            base_path = Path(tmpdir)

            whitespace_paths = [
                base_path / "workspace with spaces",
                base_path / "workspace with spaces & (special) [chars] #1",
            ]

            for ws_dir in whitespace_paths:
                ws_dir.mkdir(parents=True, exist_ok=True)

                # Foreign workspace: absent script in working directory with spaces and special characters
                for label, cmd in [("quality-gate", gate_cmd), ("research-cache", cache_cmd)]:
                    res = subprocess.run(
                        ["bash", "-c", cmd],
                        cwd=str(ws_dir),
                        input='{"terminationReason": "NO_TOOL_CALL"}\n',
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(
                        res.returncode,
                        0,
                        f"Hook {label} failed in whitespace directory {ws_dir}: exit={res.returncode}, stderr={res.stderr}",
                    )
                    self.assertEqual(
                        res.stderr,
                        "",
                        f"Hook {label} emitted stderr in whitespace directory {ws_dir}: {res.stderr}",
                    )
                    self.assertEqual(
                        res.stdout,
                        "",
                        f"Hook {label} emitted unexpected stdout in whitespace directory {ws_dir}: {res.stdout}",
                    )

                # Qualified workspace: executable script exists in working directory with spaces and special characters
                scripts_dir = ws_dir / "scripts"
                scripts_dir.mkdir(parents=True, exist_ok=True)
                hooks_dir = ws_dir / "hooks"
                hooks_dir.mkdir(parents=True, exist_ok=True)

                mock_gate = scripts_dir / "adaptive-gate.sh"
                mock_gate.write_text(
                    "#!/usr/bin/env bash\n"
                    "read -r line\n"
                    "echo \"GATE_ECHO: $line\"\n"
                    "exit 0\n",
                    encoding="utf-8",
                )
                mock_gate.chmod(0o755)

                mock_cache = hooks_dir / "research-cache.sh"
                mock_cache.write_text(
                    "#!/usr/bin/env bash\n"
                    "read -r line\n"
                    "echo \"CACHE_ECHO: $line\"\n"
                    "exit 0\n",
                    encoding="utf-8",
                )
                mock_cache.chmod(0o755)

                gate_res = subprocess.run(
                    ["bash", "-c", gate_cmd],
                    cwd=str(ws_dir),
                    input='{"workspace_test": "gate_spaces"}\n',
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(gate_res.returncode, 0)
                self.assertIn('GATE_ECHO: {"workspace_test": "gate_spaces"}', gate_res.stdout)
                self.assertEqual(gate_res.stderr, "")

                cache_res = subprocess.run(
                    ["bash", "-c", cache_cmd],
                    cwd=str(ws_dir),
                    input='{"workspace_test": "cache_spaces"}\n',
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(cache_res.returncode, 0)
                self.assertIn('CACHE_ECHO: {"workspace_test": "cache_spaces"}', cache_res.stdout)
                self.assertEqual(cache_res.stderr, "")

            # Symbolic link resilience: symlink pointing to workspace directory with spaces
            symlink_ws = base_path / "symlink to workspace with spaces"
            target_ws = whitespace_paths[1]
            os.symlink(target_ws, symlink_ws)

            gate_symlink_res = subprocess.run(
                ["bash", "-c", gate_cmd],
                cwd=str(symlink_ws),
                input='{"symlink": true}\n',
                capture_output=True,
                text=True,
            )
            self.assertEqual(gate_symlink_res.returncode, 0)
            self.assertIn('GATE_ECHO: {"symlink": true}', gate_symlink_res.stdout)
            self.assertEqual(gate_symlink_res.stderr, "")

            cache_symlink_res = subprocess.run(
                ["bash", "-c", cache_cmd],
                cwd=str(symlink_ws),
                input='{"symlink": true}\n',
                capture_output=True,
                text=True,
            )
            self.assertEqual(cache_symlink_res.returncode, 0)
            self.assertIn('CACHE_ECHO: {"symlink": true}', cache_symlink_res.stdout)
            self.assertEqual(cache_symlink_res.stderr, "")

            # Symbolic link resilience: symlink pointing to empty foreign directory (script absent)
            foreign_target = base_path / "empty target with spaces"
            foreign_target.mkdir(parents=True, exist_ok=True)
            symlink_foreign = base_path / "symlink to empty foreign"
            os.symlink(foreign_target, symlink_foreign)

            for label, cmd in [("quality-gate", gate_cmd), ("research-cache", cache_cmd)]:
                res_sym_foreign = subprocess.run(
                    ["bash", "-c", cmd],
                    cwd=str(symlink_foreign),
                    input='{"test": 1}\n',
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res_sym_foreign.returncode, 0)
                self.assertEqual(res_sym_foreign.stderr, "")
                self.assertEqual(res_sym_foreign.stdout, "")

    def test_hooks_quality_gate_stop_behavior(self):
        """Simulate execution of the adaptive quality gate Stop hook on clean repository."""
        hooks_path = REPO_ROOT / "hooks.json"
        content = hooks_path.read_text(encoding="utf-8")
        data = json.loads(content)

        stop_hooks = data.get("matt-quality-gate", {}).get("Stop", [])
        gate_hook = None
        for hook in stop_hooks:
            if "./scripts/adaptive-gate.sh" in hook.get("command", ""):
                gate_hook = hook
                break

        if gate_hook is None:
            self.fail("No adaptive-gate.sh Stop hook found in hooks.json")

        cmd = gate_hook["command"]

        # Run command against live clean repo (must output {} and exit 0)
        res_clean = subprocess.run(
            ["bash", "-c", cmd],
            cwd=str(REPO_ROOT),
            input='{"terminationReason": "NO_TOOL_CALL"}',
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_clean.returncode, 0)
        clean_out = res_clean.stdout.strip()
        if clean_out and clean_out != "{}":
            clean_json = json.loads(clean_out)
            self.assertNotEqual(clean_json.get("decision"), "continue")


if __name__ == "__main__":
    unittest.main()
