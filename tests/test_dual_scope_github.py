"""
Dual-Scope GitHub Installation Compatibility Integration Test Suite.
Tests global GitHub clones (~/.gemini/config/plugins/agy-matt) and
workspace-scoped installations (<project>/.agents/plugins/agy-matt)
under isolated temporary directory fixtures ([TEST-ISO-02]).

Validates Acceptance Criteria for Ticket 06:
- [DUAL-01]: Fresh GitHub clone lacking .scratch, .worktrees, and .agents
             passes verify-plugin-integrity.sh with exit code 0 and zero
             BROKEN_INTERNAL_LINK errors, and disarms adaptive-gate.sh
             in no-project sessions ({}).
- [DUAL-02]: Global, workspace-scoped, and concurrent dual installations
             gate active project workspaces normally via workspacePaths[0]
             when projects have failing Tier 1-3 verification checks.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.adaptive_gate import (
    resolve_target_repo,
    run_adaptive_gate,
)
from scripts.internal.verify_integrity import (
    LinkIntegrityValidator,
    run_integrity_check,
)


class TestDualScopeGitHubCompatibility(unittest.TestCase):
    """
    Acceptance tests for Ticket 06:
    - [DUAL-01]: Fresh GitHub clone lacking ephemeral dirs passes integrity verification
                 and disarms no-project Stop hooks cleanly ({}) with exit code 0.
    - [DUAL-02]: Global, workspace-scoped, and concurrent dual plugin installations
                 gate active project workspaces normally via workspacePaths[0].
    """

    def setUp(self) -> None:
        super().setUp()

    def _create_github_clone(self, target_dir: Path) -> Path:
        """
        Simulate a fresh git clone of agy-matt into target_dir.
        Clones from local repository and overlays working tree scripts/assets
        while guaranteeing .scratch, .worktrees, and .agents are absent.
        """
        target_dir.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "--depth", "1", f"file://{REPO_ROOT}", str(target_dir)],
            check=True,
            capture_output=True,
            text=True,
        )

        # Overlay any working tree modifications from REPO_ROOT into clone
        for rel_dir in ["scripts", "rules", "skills", "agents", "schemas", "templates"]:
            src_path = REPO_ROOT / rel_dir
            if src_path.is_dir():
                dst_path = target_dir / rel_dir
                if dst_path.exists():
                    shutil.rmtree(dst_path)
                shutil.copytree(
                    src_path,
                    dst_path,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                )
        for rel_file in ["plugin.json", "hooks.json", "README.md", "icon.png"]:
            src_file = REPO_ROOT / rel_file
            if src_file.is_file():
                shutil.copy2(src_file, target_dir / rel_file)

        # Enforce fresh-clone state: ephemeral dirs must not exist on disk
        for ephem in [".scratch", ".worktrees", ".agents"]:
            ephem_path = target_dir / ephem
            if ephem_path.exists():
                if ephem_path.is_dir():
                    shutil.rmtree(ephem_path)
                else:
                    ephem_path.unlink()

        return target_dir

    def _create_failing_project(self, project_dir: Path, tier: int = 1) -> Path:
        """
        Create a consumer project workspace outside plugin install roots
        configured with a failing verification suite for the specified tier.
        """
        project_dir.mkdir(parents=True, exist_ok=True)

        if tier == 1:
            scripts_dir = project_dir / "scripts"
            scripts_dir.mkdir(parents=True, exist_ok=True)
            verify_build = scripts_dir / "verify-build.sh"
            verify_build.write_text("#!/bin/sh\necho 'tier 1 build failure'\nexit 1\n", encoding="utf-8")
            verify_build.chmod(verify_build.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        elif tier == 2:
            agents_dir = project_dir / ".agents"
            agents_dir.mkdir(parents=True, exist_ok=True)
            gate_json = agents_dir / "matt-gate.json"
            gate_json.write_text(
                json.dumps({"command": "sh -c 'echo tier 2 gate failure && exit 1'"}),
                encoding="utf-8",
            )
        elif tier == 3:
            tests_dir = project_dir / "tests"
            tests_dir.mkdir(parents=True, exist_ok=True)
            test_file = tests_dir / "test_failing.py"
            test_file.write_text(
                "import unittest\n\n"
                "class FailingTest(unittest.TestCase):\n"
                "    def test_sample(self):\n"
                "        self.fail('tier 3 unittest failure')\n",
                encoding="utf-8",
            )

        return project_dir

    # =========================================================================
    # Acceptance Scenario [DUAL-01]: Fresh Global GitHub Clone Integrity & Bypass
    # =========================================================================

    def test_dual_01_fresh_global_clone_integrity_and_no_project_bypass_empty_workspace_paths(self) -> None:
        """[DUAL-01] Fresh clone passes verify-plugin-integrity.sh with exit 0 and disarms adaptive-gate.sh on empty workspacePaths."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            clone_dir = temp_root / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(clone_dir)

            # Assert absence of ephemeral directories on disk
            self.assertFalse((clone_dir / ".scratch").exists(), ".scratch must not exist on fresh clone")
            self.assertFalse((clone_dir / ".worktrees").exists(), ".worktrees must not exist on fresh clone")
            self.assertFalse((clone_dir / ".agents").exists(), ".agents must not exist on fresh clone")

            # 1. Integrity Validator verification
            int_code = run_integrity_check(clone_dir)
            self.assertEqual(int_code, 0, "run_integrity_check must exit 0 on fresh clone")

            _, _, link_errors = LinkIntegrityValidator().validate_all(clone_dir)
            self.assertEqual(link_errors, [], "LinkIntegrityValidator must find 0 link errors on fresh clone")

            # Execute ./scripts/verify-plugin-integrity.sh via subprocess
            verify_sh = clone_dir / "scripts" / "verify-plugin-integrity.sh"
            proc_verify = subprocess.run(
                [str(verify_sh)],
                cwd=str(clone_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                proc_verify.returncode,
                0,
                f"verify-plugin-integrity.sh must exit 0, got: {proc_verify.stderr}\n{proc_verify.stdout}",
            )
            self.assertNotIn("BROKEN_INTERNAL_LINK", proc_verify.stdout)
            self.assertNotIn("BROKEN_INTERNAL_LINK", proc_verify.stderr)

            # 2. Adaptive Gate disarm with empty workspacePaths: []
            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [],
            }
            res_py = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res_py, {}, "run_adaptive_gate must return {} on empty workspacePaths")

            gate_sh = clone_dir / "scripts" / "adaptive-gate.sh"
            proc_gate = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload),
                cwd=str(clone_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_gate.returncode, 0, "adaptive-gate.sh must exit 0 on no-project session")
            self.assertEqual(proc_gate.stdout.strip(), "{}", "adaptive-gate.sh must print {} on no-project session")

    def test_dual_01_fresh_global_clone_integrity_and_no_project_bypass_omitted_workspace_paths(self) -> None:
        """[DUAL-01] Fresh clone disarms adaptive-gate.sh when workspacePaths is omitted entirely or contains blank entries."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            clone_dir = temp_root / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(clone_dir)

            gate_sh = clone_dir / "scripts" / "adaptive-gate.sh"

            # Case A: workspacePaths completely omitted
            payload_omitted = {"terminationReason": "NO_TOOL_CALL"}
            res_omitted = run_adaptive_gate(None, json.dumps(payload_omitted))
            self.assertEqual(res_omitted, {})

            proc_omitted = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload_omitted),
                cwd=str(clone_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_omitted.returncode, 0)
            self.assertEqual(proc_omitted.stdout.strip(), "{}")

            # Case B: workspacePaths contains only whitespace/blank strings
            payload_blank = {"terminationReason": "NO_TOOL_CALL", "workspacePaths": ["", "   "]}
            res_blank = run_adaptive_gate(None, json.dumps(payload_blank))
            self.assertEqual(res_blank, {})

            proc_blank = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload_blank),
                cwd=str(clone_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_blank.returncode, 0)
            self.assertEqual(proc_blank.stdout.strip(), "{}")

    # =========================================================================
    # Acceptance Scenario [DUAL-02]: Active Project Workspace Gating
    # =========================================================================

    def test_dual_02_global_plugin_gates_failing_project_workspace(self) -> None:
        """[DUAL-02] Global plugin installation gates active consumer project workspace with failing check."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            global_plugin = temp_root / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(global_plugin)

            consumer_project = temp_root / "consumer-workspace" / "app"
            self._create_failing_project(consumer_project, tier=1)

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(consumer_project)],
            }

            # Python API verification
            target = resolve_target_repo(None, payload)
            self.assertEqual(
                target,
                consumer_project.resolve(),
                "Target must resolve to consumer project from workspacePaths[0]",
            )

            res_py = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res_py.get("decision"), "continue", "Gate must return continue on failing project")
            self.assertIn("tier 1 build failure", str(res_py.get("reason", "")))

            # Subprocess wrapper verification
            gate_sh = global_plugin / "scripts" / "adaptive-gate.sh"
            proc = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload),
                cwd=str(global_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, "adaptive-gate.sh must always exit 0")
            parsed = json.loads(proc.stdout)
            self.assertEqual(parsed.get("decision"), "continue")
            self.assertIn("tier 1 build failure", parsed.get("reason", ""))

    def test_dual_02_workspace_scoped_plugin_gates_failing_project_workspace(self) -> None:
        """[DUAL-02] Workspace-scoped plugin installation gates active consumer project workspace normally."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            consumer_project = temp_root / "consumer-workspace" / "repo"
            self._create_failing_project(consumer_project, tier=1)

            ws_plugin = consumer_project / ".agents" / "plugins" / "agy-matt"
            self._create_github_clone(ws_plugin)

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(consumer_project)],
            }

            # Python API verification
            target = resolve_target_repo(None, payload)
            self.assertEqual(target, consumer_project.resolve())

            res_py = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res_py.get("decision"), "continue")
            self.assertIn("tier 1 build failure", str(res_py.get("reason", "")))

            # Subprocess wrapper verification
            gate_sh = ws_plugin / "scripts" / "adaptive-gate.sh"
            proc = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload),
                cwd=str(ws_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0)
            parsed = json.loads(proc.stdout)
            self.assertEqual(parsed.get("decision"), "continue")
            self.assertIn("tier 1 build failure", parsed.get("reason", ""))

    def test_dual_02_concurrent_dual_installed_plugins_gate_failing_project_workspace(self) -> None:
        """[DUAL-02] Concurrently installed global and workspace-scoped plugins both gate project workspace."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()

            # Global plugin installation
            global_plugin = temp_root / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(global_plugin)

            # Consumer project with workspace-scoped plugin installation
            consumer_project = temp_root / "consumer-workspace" / "monorepo"
            self._create_failing_project(consumer_project, tier=1)
            ws_plugin = consumer_project / ".agents" / "plugins" / "agy-matt"
            self._create_github_clone(ws_plugin)

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(consumer_project)],
            }

            # 1. Global plugin gates project
            proc_global = subprocess.run(
                [str(global_plugin / "scripts" / "adaptive-gate.sh")],
                input=json.dumps(payload),
                cwd=str(global_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_global.returncode, 0)
            data_global = json.loads(proc_global.stdout)
            self.assertEqual(data_global.get("decision"), "continue")
            self.assertIn("tier 1 build failure", data_global.get("reason", ""))

            # 2. Workspace plugin gates project
            proc_ws = subprocess.run(
                [str(ws_plugin / "scripts" / "adaptive-gate.sh")],
                input=json.dumps(payload),
                cwd=str(ws_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_ws.returncode, 0)
            data_ws = json.loads(proc_ws.stdout)
            self.assertEqual(data_ws.get("decision"), "continue")
            self.assertIn("tier 1 build failure", data_ws.get("reason", ""))

    def test_dual_02_skip_gate_environment_bypasses_all_installations(self) -> None:
        """[DUAL-02] AGY_MATT_SKIP_GATE=1 disarms quality gate even when consumer project has failing check."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            global_plugin = temp_root / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(global_plugin)

            consumer_project = temp_root / "consumer-project"
            self._create_failing_project(consumer_project, tier=1)

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(consumer_project)],
            }

            orig_skip = os.environ.get("AGY_MATT_SKIP_GATE")
            try:
                os.environ["AGY_MATT_SKIP_GATE"] = "1"

                # Python API disarm
                res_py = run_adaptive_gate(None, json.dumps(payload))
                self.assertEqual(res_py, {}, "AGY_MATT_SKIP_GATE=1 must bypass gate")

                # Subprocess disarm
                gate_sh = global_plugin / "scripts" / "adaptive-gate.sh"
                proc = subprocess.run(
                    [str(gate_sh)],
                    input=json.dumps(payload),
                    cwd=str(global_plugin),
                    capture_output=True,
                    text=True,
                    env={**os.environ, "AGY_MATT_SKIP_GATE": "1"},
                )
                self.assertEqual(proc.returncode, 0)
                self.assertEqual(proc.stdout.strip(), "{}")
            finally:
                if orig_skip is None:
                    os.environ.pop("AGY_MATT_SKIP_GATE", None)
                else:
                    os.environ["AGY_MATT_SKIP_GATE"] = orig_skip

    def test_dual_02_resolves_workspace_paths_0_for_tier2_and_tier3_failures(self) -> None:
        """[DUAL-02] Gating correctly enforces Tier 2 declarative gates and Tier 3 toolchain test failures."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            global_plugin = temp_root / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(global_plugin)

            # 1. Tier 2 test: .agents/matt-gate.json
            project_tier2 = temp_root / "project-tier2"
            self._create_failing_project(project_tier2, tier=2)
            payload_tier2 = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(project_tier2)],
            }
            res_tier2 = run_adaptive_gate(None, json.dumps(payload_tier2))
            self.assertEqual(res_tier2.get("decision"), "continue")
            self.assertIn("tier 2 gate failure", str(res_tier2.get("reason", "")))

            # 2. Tier 3 test: Python unittest
            project_tier3 = temp_root / "project-tier3"
            self._create_failing_project(project_tier3, tier=3)
            payload_tier3 = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(project_tier3)],
            }
            res_tier3 = run_adaptive_gate(None, json.dumps(payload_tier3))
            self.assertEqual(res_tier3.get("decision"), "continue")
            self.assertIn("tier 3 unittest failure", str(res_tier3.get("reason", "")))

    def test_dual_02_multiple_workspace_paths_strictly_resolves_first_entry(self) -> None:
        """[DUAL-02] When workspacePaths contains multiple entries, workspacePaths[0] is strictly resolved."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            failing_proj = temp_root / "failing-proj"
            self._create_failing_project(failing_proj, tier=1)

            passing_proj = temp_root / "passing-proj"
            passing_proj.mkdir(parents=True, exist_ok=True)
            passing_scripts = passing_proj / "scripts"
            passing_scripts.mkdir(parents=True, exist_ok=True)
            passing_build = passing_scripts / "verify-build.sh"
            passing_build.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            passing_build.chmod(passing_build.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

            # Case A: failing_proj is workspacePaths[0]
            payload_failing_first = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(failing_proj), str(passing_proj)],
            }
            target_a = resolve_target_repo(None, payload_failing_first)
            self.assertEqual(target_a, failing_proj.resolve())
            res_a = run_adaptive_gate(None, json.dumps(payload_failing_first))
            self.assertEqual(res_a.get("decision"), "continue")

            # Case B: passing_proj is workspacePaths[0]
            payload_passing_first = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(passing_proj), str(failing_proj)],
            }
            target_b = resolve_target_repo(None, payload_passing_first)
            self.assertEqual(target_b, passing_proj.resolve())
            res_b = run_adaptive_gate(None, json.dumps(payload_passing_first))
            self.assertEqual(res_b, {})


if __name__ == "__main__":
    unittest.main()
