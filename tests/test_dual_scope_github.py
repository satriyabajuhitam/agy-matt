"""
Dual-Scope & Defense-in-Depth GitHub Compatibility Integration Test Suite.
Tests manually placed global GitHub clones/copies (~/.gemini/config/plugins/agy-matt)
and workspace-scoped installations (<project>/.agents/plugins/agy-matt)
under isolated temporary directory fixtures ([TEST-ISO-02]).

Validates Acceptance Criteria for [DUAL-01], [DUAL-02], [ERR-DUAL-01], [EDGE-DUAL-01], and [WS-DIST-03]:
- [DUAL-01]: Fresh GitHub clone lacking .scratch, .worktrees, and .agents
             passes verify-plugin-integrity.sh with exit code 0 and zero
             BROKEN_INTERNAL_LINK errors, and disarms adaptive-gate.sh
             in no-project sessions ({}).
- [DUAL-02]: Manually placed global, workspace-scoped, and concurrent installations
             gate active project workspaces normally via workspacePaths[0]
             when projects have failing Tier 1-3 verification checks.
- [WS-DIST-03]: Defense-in-depth No-Project Gate Bypass and Plugin Self-Target Guard
                protect sessions when a user manually copies or clones agy-matt
                into ~/.gemini/config/plugins/agy-matt outside supported installers.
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
from typing import List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.adaptive_gate import (
    is_qualified_workspace,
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
        for rel_dir in ["scripts", "rules", "skills", "agents", "templates", "evals", "tests"]:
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
        for rel_file in ["plugin.json", "hooks.json", "icon.png", "install.sh", "uninstall.sh"]:
            src_file = REPO_ROOT / rel_file
            if src_file.is_file():
                shutil.copy2(src_file, target_dir / rel_file)
        # Keep docs/agents while pruning out-of-scope authoring root docs/ADRs/specs owned by Ticket 08
        for stale_doc in ["AGENTS.md", "ARCHITECTURE.md", "CODING_STANDARDS.md", "PROJECT_STATE.md"]:
            stale_path = target_dir / stale_doc
            if stale_path.is_file():
                stale_path.unlink()
        for stale_docs_sub in ["adr", "specs", "research", "archive"]:
            sub_dir = target_dir / "docs" / stale_docs_sub
            if sub_dir.is_dir():
                shutil.rmtree(sub_dir)
        (target_dir / "README.md").write_text("# agy-matt\n\nFresh clone fixture.\n", encoding="utf-8")

        # Enforce fresh-clone state: ephemeral dirs must not exist on disk
        for ephem in [".scratch", ".worktrees", ".agents"]:
            ephem_path = target_dir / ephem
            if ephem_path.exists():
                if ephem_path.is_dir():
                    shutil.rmtree(ephem_path)
                else:
                    ephem_path.unlink()

        return target_dir

    def _create_failing_project(self, project_dir: Path, tier: int = 1, qualified: bool = True) -> Path:
        """
        Create a consumer project workspace outside plugin install roots
        configured with a failing verification suite for the specified tier.
        When qualified is True (default), equips project with Marker 3 (CONSTRAINTS.md)
        unless tier == 2 which already supplies Marker 3 (.agents/matt-gate.json).
        """
        project_dir.mkdir(parents=True, exist_ok=True)
        if qualified and tier != 2:
            (project_dir / "CONSTRAINTS.md").write_text("# Project Constraints\n", encoding="utf-8")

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
            (passing_proj / "CONSTRAINTS.md").write_text("# Project Constraints\n", encoding="utf-8")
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

    # =========================================================================
    # Acceptance Scenario [DUAL-02]: Global Plugin Qualified Gating Contract
    # =========================================================================

    def test_global_plugin_qualified_gating_canonical_markers(self) -> None:
        """
        [DUAL-02] GIVEN agy-matt installed globally at ~/.gemini/config/plugins/agy-matt:
        WHEN Antigravity triggers ./scripts/adaptive-gate.sh with terminationReason: NO_TOOL_CALL
        and workspacePaths pointing to a workspace qualified via any of the 3 canonical markers:
        - Marker 1: Source checkout (scripts/adaptive-gate.sh + plugin.json name: agy-matt)
        - Marker 2: Workspace-scoped plugin (.agents/plugins/agy-matt/)
        - Marker 3a: Declarative CONSTRAINTS.md
        - Marker 3b: Declarative .agents/matt-gate.json
        THEN run_adaptive_gate() and adaptive-gate.sh MUST gate the project and return decision: continue.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            global_plugin = temp_root / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(global_plugin)
            gate_sh = global_plugin / "scripts" / "adaptive-gate.sh"

            # Marker 1: Source Repository Marker
            marker1_src = temp_root / "qualified-source" / "agy-matt"
            self._create_github_clone(marker1_src)
            self._create_failing_project(marker1_src, tier=1, qualified=False)
            payload_m1 = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(marker1_src)],
            }
            self.assertTrue(is_qualified_workspace(marker1_src))
            self.assertEqual(resolve_target_repo(None, payload_m1), marker1_src.resolve())
            res_m1 = run_adaptive_gate(None, json.dumps(payload_m1))
            self.assertEqual(res_m1.get("decision"), "continue")
            self.assertIn("tier 1 build failure", str(res_m1.get("reason", "")))

            proc_m1 = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload_m1),
                cwd=str(global_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_m1.returncode, 0)
            parsed_m1 = json.loads(proc_m1.stdout)
            self.assertEqual(parsed_m1.get("decision"), "continue")

            # Marker 2: Workspace-Scoped Plugin Marker
            marker2_proj = temp_root / "qualified-ws-plugin"
            marker2_proj.mkdir(parents=True, exist_ok=True)
            marker2_plugin = marker2_proj / ".agents" / "plugins" / "agy-matt"
            marker2_plugin.mkdir(parents=True, exist_ok=True)
            self._create_failing_project(marker2_proj, tier=1, qualified=False)
            payload_m2 = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(marker2_proj)],
            }
            self.assertTrue(is_qualified_workspace(marker2_proj))
            self.assertEqual(resolve_target_repo(None, payload_m2), marker2_proj.resolve())
            res_m2 = run_adaptive_gate(None, json.dumps(payload_m2))
            self.assertEqual(res_m2.get("decision"), "continue")
            self.assertIn("tier 1 build failure", str(res_m2.get("reason", "")))

            proc_m2 = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload_m2),
                cwd=str(global_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_m2.returncode, 0)
            parsed_m2 = json.loads(proc_m2.stdout)
            self.assertEqual(parsed_m2.get("decision"), "continue")

            # Marker 3a: Declarative CONSTRAINTS.md
            marker3a_proj = temp_root / "qualified-constraints"
            self._create_failing_project(marker3a_proj, tier=1, qualified=True)
            payload_m3a = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(marker3a_proj)],
            }
            self.assertTrue(is_qualified_workspace(marker3a_proj))
            self.assertEqual(resolve_target_repo(None, payload_m3a), marker3a_proj.resolve())
            res_m3a = run_adaptive_gate(None, json.dumps(payload_m3a))
            self.assertEqual(res_m3a.get("decision"), "continue")

            proc_m3a = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload_m3a),
                cwd=str(global_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_m3a.returncode, 0)
            parsed_m3a = json.loads(proc_m3a.stdout)
            self.assertEqual(parsed_m3a.get("decision"), "continue")

            # Marker 3b: Declarative .agents/matt-gate.json
            marker3b_proj = temp_root / "qualified-matt-gate"
            self._create_failing_project(marker3b_proj, tier=2, qualified=False)
            payload_m3b = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(marker3b_proj)],
            }
            self.assertTrue(is_qualified_workspace(marker3b_proj))
            self.assertEqual(resolve_target_repo(None, payload_m3b), marker3b_proj.resolve())
            res_m3b = run_adaptive_gate(None, json.dumps(payload_m3b))
            self.assertEqual(res_m3b.get("decision"), "continue")
            self.assertIn("tier 2 gate failure", str(res_m3b.get("reason", "")))

            proc_m3b = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload_m3b),
                cwd=str(global_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_m3b.returncode, 0)
            parsed_m3b = json.loads(proc_m3b.stdout)
            self.assertEqual(parsed_m3b.get("decision"), "continue")

    def test_global_plugin_qualified_gating_unqualified_foreign_projects_disarm(self) -> None:
        """
        [DUAL-02] GIVEN agy-matt installed globally at ~/.gemini/config/plugins/agy-matt:
        WHEN Antigravity triggers ./scripts/adaptive-gate.sh with terminationReason: NO_TOOL_CALL
        and workspacePaths pointing to an unqualified foreign project (lacking all 3 canonical markers)
        even when containing failing scripts or tests:
        THEN run_adaptive_gate() MUST disarm immediately to {} with exit code 0
        AND project verification commands MUST NOT be evaluated.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            global_plugin = temp_root / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(global_plugin)
            gate_sh = global_plugin / "scripts" / "adaptive-gate.sh"

            # Foreign project with failing Tier 1 verify-build.sh and execution sentinel
            foreign_t1 = temp_root / "foreign-tier1"
            foreign_t1.mkdir(parents=True, exist_ok=True)
            sentinel_t1 = foreign_t1 / "sentinel_t1_executed.txt"
            scripts_dir = foreign_t1 / "scripts"
            scripts_dir.mkdir(parents=True, exist_ok=True)
            verify_build = scripts_dir / "verify-build.sh"
            verify_build.write_text(
                f"#!/bin/sh\necho 'RAN' > '{sentinel_t1}'\nexit 1\n",
                encoding="utf-8",
            )
            verify_build.chmod(verify_build.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

            payload_t1 = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(foreign_t1)],
            }

            self.assertFalse(is_qualified_workspace(foreign_t1))
            self.assertIsNone(resolve_target_repo(None, payload_t1))
            res_t1 = run_adaptive_gate(None, json.dumps(payload_t1))
            self.assertEqual(res_t1, {}, "Unqualified foreign project must disarm to {}")
            self.assertFalse(sentinel_t1.exists(), "Verification command must NOT be executed on unqualified project")

            proc_t1 = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload_t1),
                cwd=str(global_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_t1.returncode, 0, "adaptive-gate.sh must exit 0 on foreign project")
            self.assertEqual(proc_t1.stdout.strip(), "{}", "adaptive-gate.sh stdout must be {}")
            self.assertFalse(sentinel_t1.exists(), "Subprocess must NOT execute verification command on unqualified project")

            # Foreign project with failing Tier 3 Python test suite and execution sentinel
            foreign_t3 = temp_root / "foreign-tier3"
            foreign_t3.mkdir(parents=True, exist_ok=True)
            sentinel_t3 = foreign_t3 / "sentinel_t3_executed.txt"
            tests_dir = foreign_t3 / "tests"
            tests_dir.mkdir(parents=True, exist_ok=True)
            test_file = tests_dir / "test_failing.py"
            test_file.write_text(
                "import unittest\nfrom pathlib import Path\n"
                "class FailingForeignTest(unittest.TestCase):\n"
                f"    def test_fail(self):\n"
                f"        Path('{sentinel_t3}').write_text('RAN', encoding='utf-8')\n"
                "        self.fail('foreign test fail')\n",
                encoding="utf-8",
            )

            payload_t3 = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(foreign_t3)],
            }

            self.assertFalse(is_qualified_workspace(foreign_t3))
            self.assertIsNone(resolve_target_repo(None, payload_t3))
            res_t3 = run_adaptive_gate(None, json.dumps(payload_t3))
            self.assertEqual(res_t3, {})
            self.assertFalse(sentinel_t3.exists())

            proc_t3 = subprocess.run(
                [str(gate_sh)],
                input=json.dumps(payload_t3),
                cwd=str(global_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_t3.returncode, 0)
            self.assertEqual(proc_t3.stdout.strip(), "{}")
            self.assertFalse(sentinel_t3.exists())

    def test_global_plugin_qualified_gating_concurrent_dual_installations(self) -> None:
        """
        [DUAL-02] Concurrently installed global and workspace-scoped plugins gate qualified
        workspaces and disarm immediately on unqualified foreign projects.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            global_plugin = temp_root / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(global_plugin)

            # Qualified consumer project (Marker 2 + failing Tier 1 check)
            qualified_proj = temp_root / "monorepo-qualified"
            self._create_failing_project(qualified_proj, tier=1, qualified=False)
            ws_plugin = qualified_proj / ".agents" / "plugins" / "agy-matt"
            self._create_github_clone(ws_plugin)

            # Unqualified foreign project (failing Tier 1 check, no markers)
            foreign_proj = temp_root / "foreign-unqualified"
            self._create_failing_project(foreign_proj, tier=1, qualified=False)

            payload_qual = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(qualified_proj)],
            }
            payload_foreign = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(foreign_proj)],
            }

            # 1. Global plugin gates qualified project, disarms unqualified project
            proc_g_qual = subprocess.run(
                [str(global_plugin / "scripts" / "adaptive-gate.sh")],
                input=json.dumps(payload_qual),
                cwd=str(global_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_g_qual.returncode, 0)
            data_g_qual = json.loads(proc_g_qual.stdout)
            self.assertEqual(data_g_qual.get("decision"), "continue")

            proc_g_foreign = subprocess.run(
                [str(global_plugin / "scripts" / "adaptive-gate.sh")],
                input=json.dumps(payload_foreign),
                cwd=str(global_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_g_foreign.returncode, 0)
            self.assertEqual(proc_g_foreign.stdout.strip(), "{}")

            # 2. Workspace-scoped plugin gates qualified project, disarms unqualified project
            proc_ws_qual = subprocess.run(
                [str(ws_plugin / "scripts" / "adaptive-gate.sh")],
                input=json.dumps(payload_qual),
                cwd=str(ws_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_ws_qual.returncode, 0)
            data_ws_qual = json.loads(proc_ws_qual.stdout)
            self.assertEqual(data_ws_qual.get("decision"), "continue")

            proc_ws_foreign = subprocess.run(
                [str(ws_plugin / "scripts" / "adaptive-gate.sh")],
                input=json.dumps(payload_foreign),
                cwd=str(ws_plugin),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_ws_foreign.returncode, 0)
            self.assertEqual(proc_ws_foreign.stdout.strip(), "{}")


class TestDualScopeCoexistenceAndBoundaries(unittest.TestCase):
    """
    Acceptance tests for [ERR-DUAL-01], [EDGE-DUAL-01], and [WS-DIST-03]:
    - [ERR-DUAL-01]: Corrupt, missing, or dangling-symlink workspacePaths payloads under manually
                     placed global copies or clones fail safe without self-gating.
    - [EDGE-DUAL-01]: Symlinked global placement and dual-scope coexistence preserve source
                      and project gating while guarding plugin paths and no-project sessions.
    - [WS-DIST-03]: Defense-in-depth No-Project Gate Bypass and Plugin Self-Target Guard
                    remain active against manually copied or cloned ~/.gemini/config/plugins/agy-matt.
    """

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

        for ephem in [".scratch", ".worktrees", ".agents"]:
            ephem_path = target_dir / ephem
            if ephem_path.exists():
                if ephem_path.is_dir():
                    shutil.rmtree(ephem_path)
                else:
                    ephem_path.unlink()

        return target_dir

    def _create_manual_global_copy_install(self, home_dir: Path) -> Path:
        """
        Simulate a user manually copying a workspace-installed agy-matt bundle into
        <HOME>/.gemini/config/plugins/agy-matt outside supported installers ([WS-DIST-03]).
        First installs into a temporary workspace via ./install.sh --project ... --copy,
        verifies zero writes under home_dir, then manually copies the bundle into
        <HOME>/.gemini/config/plugins/agy-matt.
        """
        home_dir.mkdir(parents=True, exist_ok=True)
        stage_workspace = home_dir.parent / f"_stage_ws_{home_dir.name}"
        stage_workspace.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "HOME": str(home_dir)}
        proc = subprocess.run(
            [str(REPO_ROOT / "install.sh"), "--project", str(stage_workspace), "--copy"],
            env=env,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(proc.returncode, 0, f"install.sh --project --copy failed: {proc.stderr}")
        self.assertFalse(
            (home_dir / ".gemini").exists(),
            "install.sh must not create ~/.gemini under Workspace-Level Plugin Invariant",
        )
        staged_bundle = stage_workspace / ".agents" / "plugins" / "agy-matt"
        self.assertTrue(staged_bundle.is_dir(), f"Staged bundle missing at {staged_bundle}")

        installed_plugin = home_dir / ".gemini" / "config" / "plugins" / "agy-matt"
        installed_plugin.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(staged_bundle, installed_plugin)
        self.assertTrue(installed_plugin.is_dir(), f"Copied plugin dir missing at {installed_plugin}")
        return installed_plugin

    def _create_failing_project(self, project_dir: Path, failure_msg: str = "tier 1 build failure") -> Path:
        """Create a consumer project with a failing Tier 1 verification script."""
        project_dir.mkdir(parents=True, exist_ok=True)
        scripts_dir = project_dir / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        verify_build = scripts_dir / "verify-build.sh"
        verify_build.write_text(f"#!/bin/sh\necho '{failure_msg}'\nexit 1\n", encoding="utf-8")
        verify_build.chmod(verify_build.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return project_dir

    def _create_passing_project(self, project_dir: Path) -> Path:
        """Create a consumer project with a passing Tier 1 verification script."""
        project_dir.mkdir(parents=True, exist_ok=True)
        scripts_dir = project_dir / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        verify_build = scripts_dir / "verify-build.sh"
        verify_build.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        verify_build.chmod(verify_build.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return project_dir

    # =========================================================================
    # Acceptance Scenario [ERR-DUAL-01]: Corrupt, Missing, and Broken Payloads
    # =========================================================================

    def test_err_dual_01_global_copy_boundary_payload_failures_disarm_cleanly(self) -> None:
        """
        [ERR-DUAL-01] Manually copied global bundle (<HOME>/.gemini/config/plugins/agy-matt)
        disarms to {} with exit 0 when hook stdin payload is empty, malformed, omits workspacePaths,
        contains non-strings, or references missing dirs or dangling symlinks, never falling back to REPO_ROOT or cwd.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            home_dir = temp_root / "userhome"
            global_plugin = self._create_manual_global_copy_install(home_dir)

            # Equip global plugin with a failing Tier 1 check to verify zero fallback to self/cwd
            scripts_dir = global_plugin / "scripts"
            scripts_dir.mkdir(parents=True, exist_ok=True)
            self._create_failing_project(global_plugin, failure_msg="ERR-DUAL-01 fallback leak detected")

            gate_sh = global_plugin / "scripts" / "adaptive-gate.sh"
            self.assertTrue(gate_sh.is_file(), f"adaptive-gate.sh missing in {global_plugin}")

            # Create a dangling symlink pointing to a nonexistent target
            dangling_link = temp_root / "broken_symlink_target"
            os.symlink(temp_root / "does_not_exist_target_dir", dangling_link)
            self.assertTrue(dangling_link.is_symlink(), "dangling_link must be a symlink")
            self.assertFalse(dangling_link.exists(), "dangling_link target must not exist")

            boundary_cases: List[Tuple[str, str]] = [
                ("", "empty stdin"),
                ("    \n\t  ", "whitespace stdin"),
                ("{malformed: true, invalid json", "malformed JSON"),
                (json.dumps({"terminationReason": "NO_TOOL_CALL"}), "omitted workspacePaths"),
                (json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [None]}), "null in workspacePaths"),
                (json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [12345]}), "integer in workspacePaths"),
                (json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [{}]}), "dict in workspacePaths"),
                (
                    json.dumps({
                        "terminationReason": "NO_TOOL_CALL",
                        "workspacePaths": [str(temp_root / "missing_dir_path")],
                    }),
                    "missing directory",
                ),
                (
                    json.dumps({
                        "terminationReason": "NO_TOOL_CALL",
                        "workspacePaths": [str(dangling_link)],
                    }),
                    "dangling broken symlink",
                ),
            ]

            for raw_stdin, scenario_name in boundary_cases:
                # 1. Python API verification
                if raw_stdin.strip() and not raw_stdin.startswith("{malformed"):
                    try:
                        parsed_payload = json.loads(raw_stdin)
                        if isinstance(parsed_payload, dict):
                            resolved_dir = resolve_target_repo(None, parsed_payload)
                            self.assertIsNone(
                                resolved_dir,
                                f"resolve_target_repo must return None for {scenario_name}, got {resolved_dir}",
                            )
                    except json.JSONDecodeError:
                        pass

                res_py = run_adaptive_gate(None, raw_stdin)
                self.assertEqual(
                    res_py,
                    {},
                    f"run_adaptive_gate must return {{}} for {scenario_name}, got: {res_py}",
                )

                # 2. Subprocess adaptive-gate.sh execution with cwd=global_plugin
                proc = subprocess.run(
                    [str(gate_sh)],
                    input=raw_stdin,
                    cwd=str(global_plugin),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"adaptive-gate.sh must exit 0 for {scenario_name}, got {proc.returncode}: {proc.stderr}",
                )
                self.assertEqual(
                    proc.stdout.strip(),
                    "{}",
                    f"adaptive-gate.sh must print {{}} on stdout for {scenario_name}, got: {proc.stdout!r}",
                )

    def test_err_dual_01_global_clone_boundary_payload_failures_disarm_cleanly(self) -> None:
        """
        [ERR-DUAL-01] Global git clone install disarms to {} with exit 0 when hook stdin payload
        is corrupt, missing, non-string, or dangling symlink, never falling back to REPO_ROOT or cwd.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()
            clone_dir = temp_root / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(clone_dir)

            # Equip clone with failing verification check to ensure zero self-gating fallback
            self._create_failing_project(clone_dir, failure_msg="ERR-DUAL-01 clone fallback leak")

            gate_sh = clone_dir / "scripts" / "adaptive-gate.sh"
            self.assertTrue(gate_sh.is_file())

            dangling_link = temp_root / "dangling_clone_symlink"
            os.symlink(temp_root / "nonexistent_dir", dangling_link)

            boundary_cases: List[Tuple[str, str]] = [
                ("", "empty stdin"),
                ("   ", "whitespace stdin"),
                ("{malformed_json_payload", "malformed JSON"),
                (json.dumps({"terminationReason": "NO_TOOL_CALL"}), "omitted workspacePaths"),
                (json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [None]}), "null workspacePaths[0]"),
                (json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [True]}), "boolean workspacePaths[0]"),
                (json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [[]]}), "list workspacePaths[0]"),
                (
                    json.dumps({
                        "terminationReason": "NO_TOOL_CALL",
                        "workspacePaths": [str(temp_root / "nonexistent_project_folder")],
                    }),
                    "nonexistent directory path",
                ),
                (
                    json.dumps({
                        "terminationReason": "NO_TOOL_CALL",
                        "workspacePaths": [str(dangling_link)],
                    }),
                    "dangling symlink path",
                ),
            ]

            for raw_stdin, scenario_name in boundary_cases:
                # 1. Python API verification
                res_py = run_adaptive_gate(None, raw_stdin)
                self.assertEqual(res_py, {}, f"run_adaptive_gate must return {{}} for {scenario_name}")

                # 2. Subprocess execution
                proc = subprocess.run(
                    [str(gate_sh)],
                    input=raw_stdin,
                    cwd=str(clone_dir),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, f"Exit code must be 0 for {scenario_name}")
                self.assertEqual(proc.stdout.strip(), "{}", f"Stdout must be {{}} for {scenario_name}")

    # =========================================================================
    # Acceptance Scenario [EDGE-DUAL-01]: Symlinked Global & Dual Coexistence
    # =========================================================================

    def test_edge_dual_01_symlinked_global_and_workspace_coexistence_gating_and_disarm(self) -> None:
        """
        [EDGE-DUAL-01] GIVEN a user manually symlinked ~/.gemini/config/plugins/agy-matt
        to an isolated source checkout /path/to/src/agy-matt alongside an open consumer project
        <project> containing <project>/.agents/plugins/agy-matt:
        WHEN ./scripts/adaptive-gate.sh runs with workspacePaths: ["/path/to/src/agy-matt"] or
        ["<project>"] vs ["<HOME>/.gemini/config/plugins/agy-matt"], ["<project>/.agents/plugins/agy-matt"], or []
        THEN opening source checkout or consumer project MUST execute Tier 1-4 normally
        while opening either plugin path or a no-project session ([]) MUST disarm to {}.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()

            # 1. Isolated source checkout: /path/to/src/agy-matt
            src_checkout = temp_root / "src" / "agy-matt"
            self._create_github_clone(src_checkout)
            self._create_failing_project(src_checkout, failure_msg="source checkout failing build")

            # 2. Symlinked global installation in isolated HOME: <HOME>/.gemini/config/plugins/agy-matt
            user_home = temp_root / "home"
            global_plugin = user_home / ".gemini" / "config" / "plugins" / "agy-matt"
            global_plugin.parent.mkdir(parents=True, exist_ok=True)
            global_plugin.symlink_to(src_checkout)
            self.assertTrue(global_plugin.is_symlink(), "global_plugin must be a symlink")
            self.assertEqual(global_plugin.resolve(), src_checkout.resolve(), "global_plugin must resolve to src_checkout")

            # 3. Consumer project with workspace-scoped plugin: <project>/.agents/plugins/agy-matt
            consumer_project = temp_root / "consumer-app"
            self._create_failing_project(consumer_project, failure_msg="consumer app failing build")
            ws_plugin = consumer_project / ".agents" / "plugins" / "agy-matt"
            self._create_github_clone(ws_plugin)
            self.assertTrue(ws_plugin.is_dir(), "ws_plugin must exist on disk")

            # Test using entrypoints from all three locations:
            # - Global symlink adaptive-gate.sh
            # - Source checkout adaptive-gate.sh
            # - Workspace-scoped plugin adaptive-gate.sh
            entrypoint_scripts = [
                ("global_symlink", global_plugin / "scripts" / "adaptive-gate.sh"),
                ("source_checkout", src_checkout / "scripts" / "adaptive-gate.sh"),
                ("workspace_scoped", ws_plugin / "scripts" / "adaptive-gate.sh"),
            ]

            payload_src = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(src_checkout)],
            }
            payload_proj = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(consumer_project)],
            }
            payload_global_plugin = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(global_plugin)],
            }
            payload_ws_plugin = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(ws_plugin)],
            }
            payload_no_project = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [],
            }

            # Python API resolution checks
            self.assertEqual(
                resolve_target_repo(None, payload_src),
                src_checkout.resolve(),
                "Target must resolve to source checkout",
            )
            self.assertEqual(
                resolve_target_repo(None, payload_proj),
                consumer_project.resolve(),
                "Target must resolve to consumer project",
            )
            self.assertIsNone(
                resolve_target_repo(None, payload_global_plugin),
                "Target must be None for global plugin path",
            )
            self.assertIsNone(
                resolve_target_repo(None, payload_ws_plugin),
                "Target must be None for workspace plugin path",
            )
            self.assertIsNone(
                resolve_target_repo(None, payload_no_project),
                "Target must be None for empty workspacePaths",
            )

            # Subprocess execution checks across all entrypoint scripts
            for entry_name, gate_sh in entrypoint_scripts:
                self.assertTrue(gate_sh.is_file(), f"{entry_name} gate script missing at {gate_sh}")

                # A. Opening source checkout executes Tier 1-4 normally (gates failure)
                proc_src = subprocess.run(
                    [str(gate_sh)],
                    input=json.dumps(payload_src),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_src.returncode, 0)
                parsed_src = json.loads(proc_src.stdout)
                self.assertEqual(
                    parsed_src.get("decision"),
                    "continue",
                    f"{entry_name}: Gate must continue on failing source checkout",
                )
                self.assertIn("source checkout failing build", parsed_src.get("reason", ""))

                # B. Opening consumer project executes Tier 1-4 normally (gates failure)
                proc_proj = subprocess.run(
                    [str(gate_sh)],
                    input=json.dumps(payload_proj),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_proj.returncode, 0)
                parsed_proj = json.loads(proc_proj.stdout)
                self.assertEqual(
                    parsed_proj.get("decision"),
                    "continue",
                    f"{entry_name}: Gate must continue on failing consumer project",
                )
                self.assertIn("consumer app failing build", parsed_proj.get("reason", ""))

                # C. Opening global symlinked plugin path MUST disarm to {}
                proc_global = subprocess.run(
                    [str(gate_sh)],
                    input=json.dumps(payload_global_plugin),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_global.returncode, 0)
                self.assertEqual(
                    proc_global.stdout.strip(),
                    "{}",
                    f"{entry_name}: Opening global plugin must disarm to {{}}",
                )

                # D. Opening workspace-scoped plugin path MUST disarm to {}
                proc_ws = subprocess.run(
                    [str(gate_sh)],
                    input=json.dumps(payload_ws_plugin),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_ws.returncode, 0)
                self.assertEqual(
                    proc_ws.stdout.strip(),
                    "{}",
                    f"{entry_name}: Opening workspace plugin must disarm to {{}}",
                )

                # E. No-project session ([]) MUST disarm to {}
                proc_no_proj = subprocess.run(
                    [str(gate_sh)],
                    input=json.dumps(payload_no_project),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_no_proj.returncode, 0)
                self.assertEqual(
                    proc_no_proj.stdout.strip(),
                    "{}",
                    f"{entry_name}: Opening no-project session must disarm to {{}}",
                )

    def test_edge_dual_01_passing_project_and_source_checkout_execute_and_pass(self) -> None:
        """
        [EDGE-DUAL-01] Under symlinked global and workspace coexistence, opening a passing source
        checkout or passing consumer project executes Tier 1-4 verification and exits with code 0 and {}.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()

            # 1. Passing source checkout
            src_checkout = temp_root / "src" / "agy-matt"
            self._create_github_clone(src_checkout)
            self._create_passing_project(src_checkout)

            # 2. Symlink global plugin
            user_home = temp_root / "home"
            global_plugin = user_home / ".gemini" / "config" / "plugins" / "agy-matt"
            global_plugin.parent.mkdir(parents=True, exist_ok=True)
            global_plugin.symlink_to(src_checkout)

            # 3. Passing consumer project with workspace plugin
            consumer_project = temp_root / "passing-consumer-app"
            self._create_passing_project(consumer_project)
            ws_plugin = consumer_project / ".agents" / "plugins" / "agy-matt"
            self._create_github_clone(ws_plugin)

            gate_sh = global_plugin / "scripts" / "adaptive-gate.sh"

            # A. Source checkout executes passing Tier 1 check and returns {}
            res_src = run_adaptive_gate(
                None,
                json.dumps({
                    "terminationReason": "NO_TOOL_CALL",
                    "workspacePaths": [str(src_checkout)],
                }),
            )
            self.assertEqual(res_src, {}, "Passing source checkout must return {}")

            proc_src = subprocess.run(
                [str(gate_sh)],
                input=json.dumps({
                    "terminationReason": "NO_TOOL_CALL",
                    "workspacePaths": [str(src_checkout)],
                }),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_src.returncode, 0)
            self.assertEqual(proc_src.stdout.strip(), "{}")

            # B. Consumer project executes passing Tier 1 check and returns {}
            res_proj = run_adaptive_gate(
                None,
                json.dumps({
                    "terminationReason": "NO_TOOL_CALL",
                    "workspacePaths": [str(consumer_project)],
                }),
            )
            self.assertEqual(res_proj, {}, "Passing consumer project must return {}")

            proc_proj = subprocess.run(
                [str(gate_sh)],
                input=json.dumps({
                    "terminationReason": "NO_TOOL_CALL",
                    "workspacePaths": [str(consumer_project)],
                }),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_proj.returncode, 0)
            self.assertEqual(proc_proj.stdout.strip(), "{}")

    def test_ws_dist_03_manual_global_copy_and_clone_self_target_guard_and_no_project_bypass(self) -> None:
        """
        [WS-DIST-03] Defense-in-depth runtime guards remain active when a user manually copies
        or clones agy-matt into ~/.gemini/config/plugins/agy-matt outside supported installers:
        - No-Project Gate Bypass: workspacePaths: [] disarms immediately to {}.
        - Plugin Self-Target Guard: workspacePaths targeting ~/.gemini/config/plugins/agy-matt
          (absolute or tilde-expanded) disarms immediately to {} even when CONSTRAINTS.md and
          failing verify-build.sh exist inside the global plugin directory.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir).resolve()

            copy_home = temp_root / "copy_home"
            manual_copy = self._create_manual_global_copy_install(copy_home)
            (manual_copy / "CONSTRAINTS.md").write_text("# Guard Sentinel\n", encoding="utf-8")
            self._create_failing_project(manual_copy, failure_msg="WS-DIST-03 copy self-target leak")

            clone_home = temp_root / "clone_home"
            manual_clone = clone_home / ".gemini" / "config" / "plugins" / "agy-matt"
            self._create_github_clone(manual_clone)
            (manual_clone / "CONSTRAINTS.md").write_text("# Guard Sentinel\n", encoding="utf-8")
            self._create_failing_project(manual_clone, failure_msg="WS-DIST-03 clone self-target leak")

            for home_root, plugin_dir, label in (
                (copy_home, manual_copy, "manual_copy"),
                (clone_home, manual_clone, "manual_clone"),
            ):
                gate_sh = plugin_dir / "scripts" / "adaptive-gate.sh"
                self.assertTrue(gate_sh.is_file(), f"adaptive-gate.sh missing for {label}")

                no_project_payload = {
                    "terminationReason": "NO_TOOL_CALL",
                    "workspacePaths": [],
                }
                abs_self_payload = {
                    "terminationReason": "NO_TOOL_CALL",
                    "workspacePaths": [str(plugin_dir)],
                }
                tilde_self_payload = {
                    "terminationReason": "NO_TOOL_CALL",
                    "workspacePaths": ["~/.gemini/config/plugins/agy-matt"],
                }

                orig_home = os.environ.get("HOME")
                try:
                    os.environ["HOME"] = str(home_root)
                    for case_name, payload in (
                        ("no_project", no_project_payload),
                        ("abs_self_target", abs_self_payload),
                        ("tilde_self_target", tilde_self_payload),
                    ):
                        self.assertIsNone(
                            resolve_target_repo(None, payload),
                            f"{label}/{case_name}: resolve_target_repo must disarm to None",
                        )
                        self.assertEqual(
                            run_adaptive_gate(None, json.dumps(payload)),
                            {},
                            f"{label}/{case_name}: run_adaptive_gate must disarm to {{}}",
                        )
                        proc = subprocess.run(
                            [str(gate_sh)],
                            input=json.dumps(payload),
                            cwd=str(plugin_dir),
                            env={**os.environ, "HOME": str(home_root)},
                            capture_output=True,
                            text=True,
                        )
                        self.assertEqual(proc.returncode, 0, f"{label}/{case_name} exit != 0: {proc.stderr}")
                        self.assertEqual(
                            proc.stdout.strip(),
                            "{}",
                            f"{label}/{case_name}: adaptive-gate.sh must output {{}}",
                        )
                finally:
                    if orig_home is None:
                        os.environ.pop("HOME", None)
                    else:
                        os.environ["HOME"] = orig_home


if __name__ == "__main__":
    unittest.main()
