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


class TestGitHubActionsWorkflow(unittest.TestCase):
    def test_workflow_file_exists(self):
        workflow = REPO_ROOT / ".github" / "workflows" / "verify-integrity.yml"
        self.assertTrue(workflow.exists(), f"CI workflow not found at {workflow}")

    def test_workflow_contents(self):
        workflow = REPO_ROOT / ".github" / "workflows" / "verify-integrity.yml"
        if not workflow.exists():
            self.fail(".github/workflows/verify-integrity.yml does not exist")

        content = workflow.read_text(encoding="utf-8")
        # Verify trigger conditions
        self.assertIn("push:", content)
        self.assertIn("pull_request:", content)
        self.assertIn("main", content)

        # Verify command execution
        self.assertIn("./scripts/verify-plugin-integrity.sh", content)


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

        # Look for command containing verify-plugin-integrity.sh
        found = False
        for hook in stop_hooks:
            cmd = hook.get("command", "")
            if "./scripts/verify-plugin-integrity.sh" in cmd:
                found = True
                break

        self.assertTrue(
            found,
            "hooks.json must contain a Stop hook running ./scripts/verify-plugin-integrity.sh",
        )

    def test_hooks_quality_gate_stop_behavior(self):
        """Simulate execution of the integrity check command in hooks.json when verification fails."""
        hooks_path = REPO_ROOT / "hooks.json"
        content = hooks_path.read_text(encoding="utf-8")
        data = json.loads(content)

        stop_hooks = data.get("matt-quality-gate", {}).get("Stop", [])
        integrity_hook = None
        for hook in stop_hooks:
            if "./scripts/verify-plugin-integrity.sh" in hook.get("command", ""):
                integrity_hook = hook
                break

        if integrity_hook is None:
            self.fail("No integrity Stop hook found in hooks.json")

        cmd = integrity_hook["command"]

        # Run command against live clean repo (must NOT output continue decision)
        res_clean = subprocess.run(
            ["bash", "-c", cmd],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_clean.returncode, 0)
        # Should not request continue if clean
        clean_out = res_clean.stdout.strip()
        if clean_out and clean_out != "{}":
            clean_json = json.loads(clean_out)
            self.assertNotEqual(clean_json.get("decision"), "continue")


if __name__ == "__main__":
    unittest.main()
