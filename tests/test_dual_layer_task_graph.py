"""
Behavioral and invariant test suite for the Dual-Layer Task Graph Cockpit.
Validates [COCKPIT-01], [COCKPIT-02], [DISK-01], [DISK-02], [RES-01], and [RUN-03].
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import ManifestValidator


class TestDISKDualLayerTaskGraph(unittest.TestCase):
    """
    Covers scenarios [DISK-01] and [DISK-02] for canonical on-disk persistence
    and mirrored Brain UI artifact projection.
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_disk_01_validator_rejects_missing_invariants(self):
        """[DISK-01] [DISK-02] validate_ticket_deconstruction_invariants reports errors when required scenarios or pending review phases are absent."""
        fake_root = self.root / "fake_repo"
        fake_skill = fake_root / "skills" / "to-tickets" / "SKILL.md"
        fake_doc = fake_root / "docs" / "agents" / "issue-tracker.md"
        fake_skill.parent.mkdir(parents=True, exist_ok=True)
        fake_doc.parent.mkdir(parents=True, exist_ok=True)

        fake_skill.write_text("[DISK-01] [DISK-02] Phase 1 Phase 2 Phase 3 ✅ completed 0/N resolved review phases ⬜ pending brain artifact authoritative persistence target", encoding="utf-8")
        fake_doc.write_text("No task-graph mentioned here.", encoding="utf-8")

        count, errors = self.validator.validate_ticket_deconstruction_invariants(fake_root)
        self.assertTrue(any("docs/agents/issue-tracker.md" in e.message for e in errors))

        fake_skill.write_text("[DISK-01] [DISK-02] Phase 1 Phase 2 Phase 3 ✅ completed 0/N resolved brain artifact authoritative persistence target", encoding="utf-8")
        fake_doc.write_text("task-graph.md persistent physical single source of truth", encoding="utf-8")

        count, errors = self.validator.validate_ticket_deconstruction_invariants(fake_root)
        self.assertTrue(any("⬜ pending" in e.message for e in errors))

class TestRESDualLayerTaskGraph(unittest.TestCase):
    """
    Covers scenarios [RES-01] and [RUN-03] for atomic resolution of the Dual-Layer
    Task Graph Cockpit and macro SDLC lifecycle phase synchronization.
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)
        self.repo_root = Path(__file__).resolve().parent.parent
        self.script_path = self.repo_root / "scripts" / "resolve-ticket.sh"
        self.skill_path = self.repo_root / "skills" / "implement" / "SKILL.md"

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _init_execution_state(self, feature_dir: Path, ticket_id: str) -> None:
        exec_file = feature_dir / "execution-state.json"
        data = {
            "ticketId": ticket_id,
            "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
            "stages": {
                "1_preflight": "COMPLETED",
                "2_builder": "COMPLETED",
                "3_adaptive_review": "COMPLETED",
                "4_double_verification": "COMPLETED",
                "5_commit_and_resolve": "IN_PROGRESS",
            },
            "updatedAt": "2026-10-26T12:00:00Z",
        }
        exec_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def _init_session(self, feature_dir: Path, feature_slug: str) -> None:
        session_file = feature_dir / "session.json"
        data = {
            "feature": feature_slug,
            "createdAt": "2026-10-26T12:00:00Z",
            "activePhase": "implementation",
            "executionMode": "manual",
            "fixLoopCount": 0,
            "reviewedCommits": [],
        }
        session_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def test_res_01_atomic_dual_layer_task_graph_resolution_and_macro_counter(self):
        """[RES-01] Valid ticket ID and commit SHA updates ticket status, micro status table with commit SHA, Mermaid node, and Layer 1 Phase 4 counter; marks Phase 4 completed and Phase 5 in-progress when all resolved."""
        feature_slug = "payment-gateway"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        t1 = issues_dir / "01-stripe-checkout.md"
        t1.write_text(
            "# 01: Stripe Checkout\n\n**Status:** ready-for-agent\n**Blocked by:** None\n**Context:** spec.md#L10-L20\n",
            encoding="utf-8",
        )
        t2 = issues_dir / "02-webhook-handler.md"
        t2.write_text(
            "# 02: Webhook Handler\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n**Context:** spec.md#L21-L30\n",
            encoding="utf-8",
        )

        self._init_session(feature_dir, feature_slug)
        from scripts.agy_matt.cli import _bootstrap_feature_state
        from scripts.agy_matt.renderer import write_task_graph

        boot_state = _bootstrap_feature_state(feature_dir, workspace_root=self.root)
        canonical_path = write_task_graph(feature_dir, boot_state)
        content = canonical_path.read_text(encoding="utf-8")
        self.assertTrue(canonical_path.is_file())
        self.assertIn("0 dari 2 tiket selesai", content)
        self.assertIn("| 5 | Two-Axis Code Review | ⬜ pending |", content)

        self._init_execution_state(feature_dir, "01")

        commit_sha_1 = "a1b2c3d"
        res1 = subprocess.run(
            [str(self.script_path), "01", commit_sha_1, "--root", str(self.root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res1.returncode, 0, f"Expected 0, stderr: {res1.stderr}")

        # AC [RES-01]: Marks ticket Status: resolved in issues/ preserving metadata formatting
        t1_content = t1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", t1_content)
        self.assertIn("**Context:** spec.md#L10-L20", t1_content)

        # AC [RES-01]: Updates corresponding ticket entry in task-graph.md to ✅ resolved with commit SHA
        tg_after_1 = canonical_path.read_text(encoding="utf-8")
        self.assertIn("✅ resolved", tg_after_1)
        self.assertIn(commit_sha_1, tg_after_1)
        self.assertIn("Stripe Checkout", tg_after_1)

        # AC [RES-01]: Updates Layer 1 Phase 4 progress counter (1/2 resolved)
        self.assertIn("1 dari 2 tiket selesai", tg_after_1)
        self.assertIn("| 5 | Two-Axis Code Review | ⬜ pending |", tg_after_1)

        # AC [RES-01]: Stdout outputs human-readable confirmation and next-step execution commands
        self.assertIn("01", res1.stdout)
        self.assertIn("resolved", res1.stdout.lower())
        self.assertTrue("/implement" in res1.stdout or "Command Center" in res1.stdout)
        self.assertNotIn("connectrpc", res1.stdout.lower())

        # Now resolve the final ticket 02
        self._init_execution_state(feature_dir, "02")
        commit_sha_2 = "e4f5a6b"
        res2 = subprocess.run(
            [str(self.script_path), "02", commit_sha_2, "--root", str(self.root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res2.returncode, 0, f"Expected 0, stderr: {res2.stderr}")

        t2_content = t2.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", t2_content)

        tg_after_2 = canonical_path.read_text(encoding="utf-8")
        self.assertIn(commit_sha_2, tg_after_2)

        # AC [RES-01]: If all tickets in DAG are resolved, marks Layer 1 Phase 4 as completed and Phase 5 as ⏳ ready-for-review
        self.assertTrue(
            "2 dari 2 tiket selesai" in tg_after_2
            or "2/2 resolved" in tg_after_2,
            f"Phase 4 not marked completed:\n{tg_after_2}",
        )
        self.assertIn("| 5 | Two-Axis Code Review | ⏳ ready-for-review |", tg_after_2)
        self.assertNotIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", tg_after_2)

        # AC [RES-01]: Stdout milestone completion notice directing return to Command Center
        self.assertTrue("/code-review" in res2.stdout or "Command Center" in res2.stdout)
        self.assertNotIn("connectrpc", res2.stdout.lower())

    def test_run_03_terminal_hand_off_and_dual_layer_sync_confirmation(self):
        """[RUN-03] skills/implement/SKILL.md Step 5 confirms on-disk update of task-graph.md, emits next action or review recommendation, rejects cross-conversation signal claims, and enforces Recommend-and-Stop."""
        self.assertTrue(self.skill_path.is_file(), f"{self.skill_path} must exist")
        skill_text = self.skill_path.read_text(encoding="utf-8")

        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", skill_text, re.DOTALL)
        self.assertIsNotNone(step5_match, "Step 5 section must be present")
        s5 = step5_match.group(0)

        self.assertIn("[RUN-03]", s5)
        self.assertIn("task-graph.md", s5)
        self.assertIn("/implement", s5)
        self.assertIn("recommend-and-stop", s5.lower())
        self.assertIn("does not output any claim of dispatching cross-conversation signals to command center", s5.lower())
        self.assertNotIn("dispatched signal to command center", s5.lower())


class TestLOOPDualLayerTaskGraph(unittest.TestCase):
    """
    Covers scenarios [LOOP-01] and [LOOP-02] for dynamic evaluation feedback loops,
    remediation sub-rows, Trigger H attack surface bypasses, and circuit breaker escalations.
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _setup_feature_env(self, feature_slug: str = "eval-flow"):
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        t1 = issues_dir / "01-core.md"
        t1.write_text("# 01: Core\n\n**Status:** resolved\n**Commit:** c111111\n", encoding="utf-8")
        t2 = issues_dir / "02-api.md"
        t2.write_text("# 02: API\n\n**Status:** resolved\n**Blocked by:** 01\n**Commit:** c222222\n", encoding="utf-8")

        tickets = [
            {"id": "01", "title": "Core", "status": "resolved", "commit": "c111111", "blockers": []},
            {"id": "02", "title": "API", "status": "resolved", "commit": "c222222", "blockers": ["01"]},
        ]
        return feature_dir, issues_dir, tickets

    def test_loop_02_attack_surface_bypass_marks_phase_6_bypassed_and_unblocks_phase_7(self):
        """[LOOP-02] When Trigger H detects 0 attack surface files, Phase 6 is marked bypassed and Phase 7 is unblocked (🟡 in-progress)."""
        feature_dir, issues_dir, tickets = self._setup_feature_env("bypass-flow")

        session_file = feature_dir / "session.json"
        session_data = {
            "commandCenterConversationId": "conv-bypass-1",
            "feature": "bypass-flow",
            "createdAt": "2026-10-26T12:00:00+00:00",
            "activePhase": "code-review",
            "fixLoopCount": 0,
            "reviewedCommits": ["c111111", "c222222"],
        }
        session_file.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

        review_payload = {
            "verdict": "PASS",
            "axis_standards": "PASS",
            "axis_spec": "PASS",
            "commits_reviewed": ["c111111", "c222222"],
            "summary": "Clean documentation improvements with zero standard violations.",
        }

        non_attack_files = ["docs/specs/test/spec.md", "README.md"]
        result = self.validator.route_code_review_verdict(
            payload=review_payload,
            tracker_dir_or_feature_dir=feature_dir,
            modified_files=non_attack_files,
        )

        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["next_phase"], "pr")
        self.assertFalse(result["trigger_h_matched"])

        dashboard = (feature_dir / "task-graph.md").read_text(encoding="utf-8")

        self.assertIn("| 5 | Two-Axis Code Review | ✅ completed |", dashboard)
        self.assertIn("⏭️ bypassed (0 attack surface files detected) |", dashboard)
        self.assertIn("| 7 | Pull Request & Sync | 🟡 in-progress |", dashboard)

        chat_resp, _ = self.validator.format_command_center_reaction(feature_dir)
        self.assertIn("/pr", chat_resp)

    def test_loop_01_route_code_review_failure_updates_anchor_and_refreshes_dashboard(self):
        """[LOOP-01] When /code-review fails, session.json records failingPhase/scope and task-graph.md refreshes immediately."""
        feature_dir, issues_dir, tickets = self._setup_feature_env("cr-fail-refresh")

        session_file = feature_dir / "session.json"
        session_data = {
            "commandCenterConversationId": "conv-fail-1",
            "feature": "cr-fail-refresh",
            "createdAt": "2026-10-26T12:00:00+00:00",
            "activePhase": "code-review",
            "fixLoopCount": 0,
            "reviewedCommits": ["c111111"],
        }
        session_file.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

        review_failure_payload = {
            "verdict": "FAIL",
            "axis_standards": "FAIL",
            "axis_spec": "PASS",
            "findings": "Missing runtime schema validation at boundary",
            "commits_reviewed": ["c111111"],
        }

        result = self.validator.route_code_review_verdict(
            payload=review_failure_payload,
            tracker_dir_or_feature_dir=feature_dir,
            commits=["c111111"],
        )

        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual(result["next_phase"], "fix")
        self.assertEqual(result["fix_loop_count"], 1)

        saved_session = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertEqual(saved_session.get("activePhase"), "fix")
        self.assertEqual(saved_session.get("failingPhase"), "code-review")
        self.assertEqual(saved_session.get("fixLoopCount"), 1)
        self.assertIn("Missing runtime schema validation", str(saved_session.get("remediationScope")))

        canonical_tg = feature_dir / "task-graph.md"
        self.assertTrue(canonical_tg.is_file(), "task-graph.md must be refreshed on evaluation failure")
        tg_content = canonical_tg.read_text(encoding="utf-8")
        self.assertIn("| 5 | Two-Axis Code Review | 🔄 fix-loop (attempt 1/2) |", tg_content)
        self.assertIn("↳ Remediation Fix", tg_content)

    def test_loop_02_format_reaction_handles_security_audit_active_phase(self):
        """[LOOP-02] When activePhase is security-audit, format_command_center_reaction returns security audit handoff."""
        feature_dir, issues_dir, tickets = self._setup_feature_env("sec-audit-active")

        session_file = feature_dir / "session.json"
        session_data = {
            "commandCenterConversationId": "conv-sec-active-1",
            "feature": "sec-audit-active",
            "createdAt": "2026-10-26T12:00:00+00:00",
            "activePhase": "security-audit",
            "fixLoopCount": 0,
            "reviewedCommits": ["c111111", "c222222"],
        }
        session_file.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

        chat_resp, dashboard = self.validator.format_command_center_reaction(feature_dir)
        self.assertIn("Security Audit", chat_resp)
        self.assertIn("/security-audit", chat_resp)
        self.assertNotIn("Handoff: Code Review", chat_resp)

    def test_loop_01_fix_attempt_formatting_never_zero(self):
        """[LOOP-01] When activePhase is fix with fixLoopCount 0, chat handoff formats attempt as 1/2 rather than 0/2."""
        feature_dir, issues_dir, tickets = self._setup_feature_env("fix-zero-count")

        session_file = feature_dir / "session.json"
        session_data = {
            "commandCenterConversationId": "conv-zero-1",
            "feature": "fix-zero-count",
            "createdAt": "2026-10-26T12:00:00+00:00",
            "activePhase": "fix",
            "failingPhase": "code-review",
            "fixLoopCount": 0,
            "reviewedCommits": ["c111111"],
        }
        session_file.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

        chat_resp, _ = self.validator.format_command_center_reaction(feature_dir)
        self.assertIn("attempt 1/2", chat_resp)
        self.assertNotIn("attempt 0/2", chat_resp)


class TestREFRESHDualLayerTaskGraph(unittest.TestCase):
    """
    Covers scenarios [REFRESH-01] and [REFRESH-02] for in-place Command Center dashboard
    refresh, Brain UI artifact synchronization, dynamic frontier recalculation,
    standby notifications, and full SDLC lifecycle integration (ADR 0033).
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)
        self.repo_root = Path(__file__).resolve().parent.parent

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _setup_feature_env(self, feature_slug: str = "refresh-flow"):
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        t1 = issues_dir / "01-core.md"
        t1.write_text("# 01: Core Architecture\n\n**Status:** resolved\n**Commit:** c111111\n**Blocked by:** none\n", encoding="utf-8")
        t2 = issues_dir / "02-api.md"
        t2.write_text("# 02: API Integration\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")
        t3 = issues_dir / "03-ui.md"
        t3.write_text("# 03: UI Polish\n\n**Status:** blocked\n**Blocked by:** 02\n", encoding="utf-8")

        from scripts.agy_matt.cli import _bootstrap_feature_state
        from scripts.agy_matt.renderer import write_task_graph

        boot_state = _bootstrap_feature_state(feature_dir, workspace_root=self.root)
        write_task_graph(feature_dir, boot_state)
        state_file = feature_dir / "state.json"
        if state_file.exists():
            state_file.unlink()

        brain_dir = self.root / "appDataDir" / "brain" / "conv-cc-1"
        artifact_file = brain_dir / "task-graph.md"

        return feature_dir, issues_dir, artifact_file

    def test_refresh_01_autonomous_rescan_and_inplace_task_graph_refresh(self):
        """[REFRESH-01] GIVEN an operator returning to the Command Center session tab after executing a ticket in a worker session, WHEN the operator sends an update message or prompt, THEN the Command Center agent immediately re-scans .scratch/<feature-slug>/task-graph.md and issues/ on disk via rescan_and_refresh_dashboard, AND writes the updated state directly to .scratch/<feature-slug>/task-graph.md on the workspace filesystem, AND zero files are created or updated in the conversation brain artifact directory."""
        feature_dir, issues_dir, artifact_file = self._setup_feature_env("refresh-disk-flow")

        t2 = issues_dir / "02-api.md"
        t2.write_text("# 02: API Integration\n\n**Status:** resolved\n**Commit:** c222222\n**Blocked by:** 01\n", encoding="utf-8")

        chat_resp, refreshed_dash = self.validator.format_command_center_reaction(
            tracker_dir_or_feature_dir=feature_dir,
            artifact_path=artifact_file,
            prefer_paths=True,
        )

        # Brain artifact file and directory must NOT exist (zero files created or updated in brain/)
        self.assertFalse(artifact_file.exists())
        self.assertFalse(artifact_file.parent.exists())

        disk_tg = feature_dir / "task-graph.md"
        self.assertTrue(disk_tg.is_file())
        disk_content = disk_tg.read_text(encoding="utf-8")
        self.assertEqual(disk_content, refreshed_dash)

        self.assertIn("API Integration", disk_content)
        self.assertIn("✅ resolved", disk_content)
        self.assertIn("c222222", disk_content)
        self.assertIn("03: UI Polish", disk_content)
        self.assertIn("2 dari 3 tiket selesai", disk_content)

    def test_refresh_02_dynamic_frontier_recalculation_and_execution_commands(self):
        """[REFRESH-02] Recalculates unblocked active frontier tickets from refreshed on-disk state and emits copy-pasteable 1-line execution commands (/implement <ticket-path>) for all unblocked frontier tickets simultaneously."""
        feature_dir, issues_dir, artifact_file = self._setup_feature_env("refresh-frontier-flow")

        chat_resp, dash = self.validator.format_command_center_reaction(
            tracker_dir_or_feature_dir=feature_dir,
            artifact_path=artifact_file,
            prefer_paths=True,
        )

        self.assertIn("/implement", chat_resp)
        self.assertTrue(
            "/implement .scratch/refresh-frontier-flow/issues/02-api.md" in chat_resp
            or "02-api.md" in chat_resp,
            f"Expected ticket path in chat response:\n{chat_resp}",
        )
        self.assertNotIn("03-ui.md", chat_resp)

        t4 = issues_dir / "04-docs.md"
        t4.write_text("# 04: Documentation\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")

        chat_resp_multi, _ = self.validator.format_command_center_reaction(
            tracker_dir_or_feature_dir=feature_dir,
            artifact_path=artifact_file,
            prefer_paths=True,
        )

        self.assertIn("02-api.md", chat_resp_multi)
        self.assertIn("04-docs.md", chat_resp_multi)

    def test_refresh_02_standby_notification_when_all_active_frontier_in_progress(self):
        """[REFRESH-02] When all active frontier tickets are in-progress, outputs standby notification awaiting worker completion."""
        feature_dir, issues_dir, artifact_file = self._setup_feature_env("refresh-standby-flow")

        t2 = issues_dir / "02-api.md"
        t2.write_text("# 02: API Integration\n\n**Status:** in-progress (worker-tab-2)\n**Blocked by:** 01\n", encoding="utf-8")

        chat_resp, dash = self.validator.format_command_center_reaction(
            tracker_dir_or_feature_dir=feature_dir,
            artifact_path=artifact_file,
        )

        self.assertIn("Standby", chat_resp)
        self.assertIn("in-progress", chat_resp.lower())
        self.assertIn("Awaiting worker completion", chat_resp)
        self.assertNotIn("/implement", chat_resp)

    def test_refresh_02_transitions_to_code_review_when_all_tickets_resolved(self):
        """[REFRESH-02] When all tickets in the task DAG are resolved, transitions Phase 4 to completed, Phase 5 to ⏳ ready-for-review, records target activePhase as "code-review", and emits Structured Session Brief for /code-review."""
        feature_dir, issues_dir, artifact_file = self._setup_feature_env("refresh-complete-flow")

        (issues_dir / "02-api.md").write_text("# 02: API Integration\n\n**Status:** resolved\n**Commit:** c222222\n**Blocked by:** 01\n", encoding="utf-8")
        (issues_dir / "03-ui.md").write_text("# 03: UI Polish\n\n**Status:** resolved\n**Commit:** c333333\n**Blocked by:** 02\n", encoding="utf-8")

        chat_resp, dash = self.validator.format_command_center_reaction(
            tracker_dir_or_feature_dir=feature_dir,
            artifact_path=artifact_file,
        )

        self.assertTrue(
            "3 dari 3 tiket selesai" in dash
            or "3/3 resolved" in dash,
            f"Phase 4 not completed:\n{dash}",
        )
        self.assertIn("| 5 | Two-Axis Code Review | ⏳ ready-for-review |", dash)
        self.assertNotIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", dash)

        self.assertIn("/code-review", chat_resp)
        self.assertIn("CODE_REVIEW_RESULT", chat_resp)
        self.assertIn("Downstream Phase Handoff: Code Review", chat_resp)

        disk_tg = feature_dir / "task-graph.md"
        self.assertTrue(disk_tg.is_file())
        disk_content = disk_tg.read_text(encoding="utf-8")
        self.assertEqual(disk_content, dash)
        self.assertIn("| 5 | Two-Axis Code Review | ⏳ ready-for-review |", disk_content)
        self.assertNotIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", disk_content)
        self.assertFalse(artifact_file.exists())

        # Verify state.json records target activePhase as "code-review"
        anchor_file = feature_dir / "state.json"
        self.assertTrue(anchor_file.is_file())
        anchor_data = json.loads(anchor_file.read_text(encoding="utf-8"))
        self.assertEqual(anchor_data.get("activePhase"), "code-review")

    def test_refresh_invariants_validator_and_repo_conformance(self):
        """[REFRESH-01][REFRESH-02] Validates repository conformance for in-place dashboard refresh and lifecycle integration invariants."""
        scanned, errors = self.validator.validate_command_center_refresh_invariants(self.repo_root)
        self.assertGreaterEqual(scanned, 1)
        self.assertEqual(errors, [], f"Expected 0 errors on repo, got: {errors}")

    def test_refresh_invariants_validator_failure_detection(self):
        """[REFRESH-01][REFRESH-02] validate_command_center_refresh_invariants detects missing tags and incomplete documentation."""
        fake_root = self.root / "fake_repo"
        fake_skill = fake_root / "skills" / "to-tickets" / "SKILL.md"
        fake_rules = fake_root / "rules" / "operational-invariants.md"
        fake_skill.parent.mkdir(parents=True, exist_ok=True)
        fake_rules.parent.mkdir(parents=True, exist_ok=True)

        fake_skill.write_text("No refresh tags here", encoding="utf-8")
        fake_rules.write_text("No refresh tags here either", encoding="utf-8")

        scanned, errors = self.validator.validate_command_center_refresh_invariants(fake_root)
        self.assertTrue(any("REFRESH-01" in e.message for e in errors))
        self.assertTrue(any("REFRESH-02" in e.message for e in errors))

    def test_api_03_validate_ticket_deconstruction_invariants_rejects_brain_mirroring(self):
        """[API-03] validate_ticket_deconstruction_invariants reports an error when skills/to-tickets/SKILL.md directs Brain UI Artifact mirroring."""
        fake_root = self.root / "fake_repo_api03_deconstruct"
        fake_skill = fake_root / "skills" / "to-tickets" / "SKILL.md"
        fake_doc = fake_root / "docs" / "agents" / "issue-tracker.md"
        fake_skill.parent.mkdir(parents=True, exist_ok=True)
        fake_doc.parent.mkdir(parents=True, exist_ok=True)

        fake_skill.write_text(
            "[DISK-01] [DISK-02] [BAN-01] Phase 1 Phase 2 Phase 3 ✅ completed 0/N resolved review phases ⬜ pending "
            "authoritative persistence target exclusively .scratch/<feature-slug>/task-graph.md "
            "before mirroring it to the Antigravity Brain UI Artifact directory",
            encoding="utf-8",
        )
        fake_doc.write_text("task-graph.md persistent physical single source of truth", encoding="utf-8")

        count, errors = self.validator.validate_ticket_deconstruction_invariants(fake_root)
        self.assertTrue(
            any("brain" in e.message.lower() for e in errors),
            f"Expected brain mirroring violation error, got: {errors}",
        )

    def test_api_03_validate_command_center_refresh_invariants_rejects_brain_mirroring_and_enforces_lean_summary(self):
        """[API-03] validate_command_center_refresh_invariants asserts zero brain mirroring and enforces Lean 3-Line Summary format."""
        fake_root = self.root / "fake_repo_api03_refresh"
        fake_skill = fake_root / "skills" / "to-tickets" / "SKILL.md"
        fake_rules = fake_root / "rules" / "operational-invariants.md"
        fake_imp = fake_root / "skills" / "implement" / "SKILL.md"
        fake_skill.parent.mkdir(parents=True, exist_ok=True)
        fake_rules.parent.mkdir(parents=True, exist_ok=True)
        fake_imp.parent.mkdir(parents=True, exist_ok=True)

        # 1. Test failure when to-tickets Step 5 directs brain artifact update
        fake_skill.write_text(
            "[REFRESH-01] [REFRESH-02]\n### Step 5: Handoff\n"
            "rescan disk\nupdate task-graph.md in-place\n"
            "update the local Antigravity Brain UI Artifact (<appDataDir>/brain/<conversation-id>/task-graph.md)\n"
            "standby\n/code-review\nLean 3-Line Summary\nprohibit diagram dump in chat transcript\n",
            encoding="utf-8",
        )
        fake_rules.write_text(
            "## 4. Ticket Ingestion & Command Center Ergonomics\n[REFRESH-01] [REFRESH-02]\n"
            "Lean 3-Line Summary\nprohibit transcript diagram dumps\n",
            encoding="utf-8",
        )
        fake_imp.write_text(
            "update task-graph.md on disk\nconcise completion summary\nprohibit transcript diagram dumps\n",
            encoding="utf-8",
        )

        scanned, errors = self.validator.validate_command_center_refresh_invariants(fake_root)
        self.assertTrue(
            any("brain" in e.message.lower() for e in errors),
            f"Expected brain violation in Step 5, got: {errors}",
        )

        # 2. Test failure when to-tickets Step 5 omits Lean 3-Line Summary
        fake_skill.write_text(
            "[REFRESH-01] [REFRESH-02]\n### Step 5: Handoff\n"
            "rescan disk\nupdate task-graph.md in-place on workspace filesystem\n"
            "standby\n/code-review\nprohibit diagram dump in chat transcript\n",
            encoding="utf-8",
        )
        scanned, errors = self.validator.validate_command_center_refresh_invariants(fake_root)
        self.assertTrue(
            any("lean 3-line summary" in e.message.lower() or "3-line summary" in e.message.lower() for e in errors),
            f"Expected lean 3-line summary error, got: {errors}",
        )

        # 3. Test failure when to-tickets Step 5 omits diagram dump prohibition
        fake_skill.write_text(
            "[REFRESH-01] [REFRESH-02]\n### Step 5: Handoff\n"
            "rescan disk\nupdate task-graph.md in-place on workspace filesystem\n"
            "standby\n/code-review\nLean 3-Line Summary\n",
            encoding="utf-8",
        )
        scanned, errors = self.validator.validate_command_center_refresh_invariants(fake_root)
        self.assertTrue(
            any("prohibit" in e.message.lower() and ("diagram" in e.message.lower() or "transcript" in e.message.lower()) for e in errors),
            f"Expected diagram dump prohibition error, got: {errors}",
        )

    def test_api_03_validate_implement_skill_and_rules_sync(self):
        """[API-03] validate_command_center_refresh_invariants detects violations in skills/implement/SKILL.md and rules/operational-invariants.md."""
        fake_root = self.root / "fake_repo_api03_sync"
        fake_skill = fake_root / "skills" / "to-tickets" / "SKILL.md"
        fake_rules = fake_root / "rules" / "operational-invariants.md"
        fake_imp = fake_root / "skills" / "implement" / "SKILL.md"
        fake_skill.parent.mkdir(parents=True, exist_ok=True)
        fake_rules.parent.mkdir(parents=True, exist_ok=True)
        fake_imp.parent.mkdir(parents=True, exist_ok=True)

        fake_skill.write_text(
            "[REFRESH-01] [REFRESH-02]\n### Step 5: Handoff\n"
            "rescan disk\nupdate task-graph.md in-place on workspace filesystem\n"
            "standby\n/code-review\nLean 3-Line Summary\nprohibit transcript diagram dumps\n",
            encoding="utf-8",
        )
        # Case A: operational-invariants.md mentions UI artifact mirroring
        fake_rules.write_text(
            "## 4. Ticket Ingestion & Command Center Ergonomics\n[REFRESH-01] [REFRESH-02]\n"
            "Rescans disk, updates UI artifact and task-graph.md in-place\nLean 3-Line Summary\nprohibit transcript diagram dumps\n",
            encoding="utf-8",
        )
        fake_imp.write_text(
            "update task-graph.md on disk\nconcise completion summary\nprohibit transcript diagram dumps\n",
            encoding="utf-8",
        )

        scanned, errors = self.validator.validate_command_center_refresh_invariants(fake_root)
        self.assertTrue(
            any(e.file_path == fake_rules and ("ui artifact" in e.message.lower() or "brain" in e.message.lower()) for e in errors),
            f"Expected UI artifact error on fake_rules, got: {errors}",
        )

        # Case B: implement/SKILL.md mentions brain mirroring
        fake_rules.write_text(
            "## 4. Ticket Ingestion & Command Center Ergonomics\n[REFRESH-01] [REFRESH-02]\n"
            "Rescans disk, updates task-graph.md on disk\nLean 3-Line Summary\nprohibit transcript diagram dumps\n",
            encoding="utf-8",
        )
        fake_imp.write_text(
            "update task-graph.md on disk\nmirroring to brain UI artifact\nconcise completion summary\nprohibit transcript diagram dumps\n",
            encoding="utf-8",
        )
        scanned, errors = self.validator.validate_command_center_refresh_invariants(fake_root)
        self.assertTrue(
            any(e.file_path == fake_imp and "brain" in e.message.lower() for e in errors),
            f"Expected brain error on fake_imp, got: {errors}",
        )

    def test_api_03_has_active_brain_mirroring_multiline_and_edge_cases(self):
        """[API-03] _has_active_brain_mirroring correctly disambiguates multiline negations, lists, and unrelated clause negations."""
        multiline_ban = "- Absolute ban on\n  Brain UI Artifact mirroring across all sessions."
        self.assertFalse(
            self.validator._has_active_brain_mirroring(multiline_ban),
            "Expected multiline ban to be recognized as negative",
        )

        header_ban = "Prohibited actions:\n- Brain UI Artifact mirroring\n- Direct edits"
        self.assertFalse(
            self.validator._has_active_brain_mirroring(header_ban),
            "Expected bullet under prohibited header to be recognized as negative",
        )

        unrelated_no = "Ensure no tickets are blocked, then update the local Antigravity Brain UI Artifact (<appDataDir>/brain/<conversation-id>/task-graph.md)."
        self.assertTrue(
            self.validator._has_active_brain_mirroring(unrelated_no),
            "Expected active brain update to be detected despite unrelated 'no'",
        )

        no_delay = "Perform git pull with no delay; mirror to brain."
        self.assertTrue(
            self.validator._has_active_brain_mirroring(no_delay),
            "Expected active mirror to brain to be detected despite 'no delay'",
        )

        clause_prohibit = "Strictly prohibit transcript dumps; mirror to brain UI artifact."
        self.assertTrue(
            self.validator._has_active_brain_mirroring(clause_prohibit),
            "Expected active mirror to brain to be detected across semicolon clause boundary",
        )

        post_dep = "mirroring task graphs into conversation brain artifact directories (`<appDataDir>/brain/<conversation-id>/task-graph.md`) is permanently deprecated and prohibited."
        self.assertFalse(
            self.validator._has_active_brain_mirroring(post_dep),
            "Expected post-phrase deprecation to be recognized as negative",
        )

    def test_api_03_validate_issue_tracker_and_helper_scripts_sync(self):
        """[API-03] Invariant validators reject Brain UI Artifact mirroring in issue-tracker.md, rules/AGENTS.md, and resolve_ticket.py."""
        fake_root = self.root / "fake_repo_api03_helpers"
        fake_skill = fake_root / "skills" / "to-tickets" / "SKILL.md"
        fake_doc = fake_root / "docs" / "agents" / "issue-tracker.md"
        fake_rules = fake_root / "rules" / "operational-invariants.md"
        fake_agents = fake_root / "rules" / "AGENTS.md"
        fake_imp = fake_root / "skills" / "implement" / "SKILL.md"
        fake_helper = fake_root / "scripts" / "internal" / "resolve_ticket.py"

        for p in (fake_skill, fake_doc, fake_rules, fake_agents, fake_imp, fake_helper):
            p.parent.mkdir(parents=True, exist_ok=True)

        fake_skill.write_text(
            "[DISK-01] [DISK-02] [BAN-01] [REFRESH-01] [REFRESH-02] Phase 1 Phase 2 Phase 3 ✅ completed 0/N resolved review phases ⬜ pending "
            "authoritative persistence target exclusively .scratch/<feature-slug>/task-graph.md\n"
            "### Step 5: Handoff\nrescan disk\nupdate task-graph.md in-place on workspace filesystem\n"
            "standby\n/code-review\nLean 3-Line Summary\nprohibit transcript diagram dumps\n",
            encoding="utf-8",
        )
        fake_rules.write_text(
            "## 4. Ticket Ingestion & Command Center Ergonomics\n[REFRESH-01] [REFRESH-02]\n"
            "Rescans disk, updates task-graph.md on disk\nLean 3-Line Summary\nprohibit transcript diagram dumps\n",
            encoding="utf-8",
        )
        fake_agents.write_text(
            "[BAN-01] [SUMM-01] [SUMM-02]\nLean 3-Line Summary\nprohibit transcript diagram dumps\nzero Brain UI Artifact mirroring\n",
            encoding="utf-8",
        )
        fake_imp.write_text(
            "update task-graph.md on disk\nconcise completion summary\nprohibit transcript diagram dumps\n",
            encoding="utf-8",
        )
        fake_helper.write_text(
            "def format_operator_handoff():\n    # Supports Lean 3-Line Summary Protocol\n    return ''\n",
            encoding="utf-8",
        )

        fake_doc.write_text(
            "task-graph.md persistent physical single source of truth for the Dual-Layer Task Graph Cockpit, mirrored into Antigravity Brain UI artifacts\n",
            encoding="utf-8",
        )
        _, errs_deconstruct = self.validator.validate_ticket_deconstruction_invariants(fake_root)
        self.assertTrue(
            any(e.file_path == fake_doc and "brain" in e.message.lower() for e in errs_deconstruct),
            f"Expected brain error on fake_doc, got: {errs_deconstruct}",
        )

        fake_doc.write_text(
            "task-graph.md persistent physical single source of truth for the Dual-Layer Task Graph Cockpit, zero Brain UI Artifact mirroring\n",
            encoding="utf-8",
        )
        _, errs_deconstruct_fixed = self.validator.validate_ticket_deconstruction_invariants(fake_root)
        self.assertEqual(errs_deconstruct_fixed, [])

        fake_helper.write_text(
            "def sync():\n    mirror it to the brain ui artifact\n    # lean_summary\n",
            encoding="utf-8",
        )
        _, errs_refresh = self.validator.validate_command_center_refresh_invariants(fake_root)
        self.assertTrue(
            any(e.file_path == fake_helper and "brain" in e.message.lower() for e in errs_refresh),
            f"Expected brain error on fake_helper, got: {errs_refresh}",
        )

    def test_api_03_repo_conformance_passes_cleanly(self):
        """[API-03] Full repository conformance passes validate_ticket_deconstruction_invariants and validate_command_center_refresh_invariants cleanly with 0 errors."""
        count1, errors1 = self.validator.validate_ticket_deconstruction_invariants(self.repo_root)
        self.assertEqual(errors1, [], f"Expected 0 deconstruction errors on repo, got: {errors1}")

        count2, errors2 = self.validator.validate_command_center_refresh_invariants(self.repo_root)
        self.assertEqual(errors2, [], f"Expected 0 refresh errors on repo, got: {errors2}")

    def test_rescan_err_refresh_01_regenerates_corrupt_or_missing_task_graph(self):
        """[ERR-REFRESH-01] GIVEN an active Command Center session triggered to refresh its dashboard upon operator input, WHEN .scratch/<feature-slug>/task-graph.md is deleted, empty, or contains corrupted non-markdown content, THEN rescan_and_refresh_dashboard reconstructs the entire Dual-Layer Task Graph Cockpit directly from valid ticket markdown files in .scratch/<feature-slug>/issues/, AND the engine safely regenerates and rewrites .scratch/<feature-slug>/task-graph.md in-place on the workspace filesystem, AND the Command Center emits the refreshed Lean 3-Line Summary without crashing the session."""
        feature_dir, issues_dir, artifact_file = self._setup_feature_env("rescan-err-flow")
        disk_tg = feature_dir / "task-graph.md"
        self.assertTrue(disk_tg.is_file())

        # 1. Deleted/missing task-graph.md
        disk_tg.unlink()
        self.assertFalse(disk_tg.exists())

        # Calling format_command_center_reaction with feature_dir reconstructs task-graph.md
        _, dash = self.validator.format_command_center_reaction(
            tracker_dir_or_feature_dir=feature_dir,
            artifact_path=artifact_file,
            prefer_paths=True,
        )
        self.assertTrue(disk_tg.is_file())
        reconstructed = disk_tg.read_text(encoding="utf-8")
        self.assertEqual(reconstructed, dash)
        self.assertIn("# 🧭 Task Graph:", reconstructed)
        self.assertIn("Implementation Swarm", reconstructed)
        self.assertIn("Stage I: Inception & Architecture", reconstructed)
        self.assertIn("Core Architecture", reconstructed)
        self.assertIn("API Integration", reconstructed)

        # Calling format_command_center_reaction with explicit task-graph.md path when deleted also reconstructs
        disk_tg.unlink()
        self.assertFalse(disk_tg.exists())
        self.validator.format_command_center_reaction(
            tracker_dir_or_feature_dir=disk_tg,
            artifact_path=artifact_file,
            prefer_paths=True,
        )
        self.assertTrue(disk_tg.is_file())
        self.assertIn("API Integration", disk_tg.read_text(encoding="utf-8"))

        # 2. Empty task-graph.md
        disk_tg.write_text("   \n\n  ", encoding="utf-8")
        self.validator.format_command_center_reaction(
            tracker_dir_or_feature_dir=feature_dir,
            artifact_path=artifact_file,
            prefer_paths=True,
        )
        self.assertTrue(len(disk_tg.read_text(encoding="utf-8").strip()) > 100)
        self.assertIn("Stage I: Inception & Architecture", disk_tg.read_text(encoding="utf-8"))

        # 3. Corrupted non-markdown content
        disk_tg.write_bytes(b"\x00\x01\x02\xffCORRUPTED_NON_MARKDOWN_BINARY_GARBAGE\xfe\xfd")
        chat_resp, dash_corrupt = self.validator.format_command_center_reaction(
            tracker_dir_or_feature_dir=feature_dir,
            artifact_path=artifact_file,
            prefer_paths=True,
        )
        self.assertNotIn("CORRUPTED", disk_tg.read_text(encoding="utf-8", errors="replace"))
        self.assertIn("API Integration", disk_tg.read_text(encoding="utf-8"))
        self.assertIn("/implement", chat_resp)
        self.assertIn("02-api.md", chat_resp)

        # 4. Refreshed Lean 3-Line Summary under corrupted task-graph.md
        disk_tg.write_bytes(b"\xff\xfeCORRUPTED_NON_MARKDOWN_BINARY_GARBAGE\x00\x01")
        chat_resp_lean, dash_lean = self.validator.format_command_center_reaction(
            tracker_dir_or_feature_dir=feature_dir,
            artifact_path=artifact_file,
            prefer_paths=True,
            lean_summary=True,
        )
        lean_lines = chat_resp_lean.splitlines()
        self.assertEqual(len(lean_lines), 3)
        self.assertTrue(lean_lines[0].startswith("📊 **Progress**: `1/3 resolved`"))
        self.assertTrue(lean_lines[1].startswith("🎯 **Active Frontier**: /implement "))
        self.assertIn("02-api.md", lean_lines[1])
        self.assertTrue(lean_lines[2].startswith("📁 **Task Graph**: [`.scratch/rescan-err-flow/task-graph.md`]("))
        self.assertIn(disk_tg.resolve().as_uri(), lean_lines[2])
        self.assertIn("API Integration", disk_tg.read_text(encoding="utf-8"))

class TestSecurityHardeningsDualLayerTaskGraph(unittest.TestCase):
    """
    Covers security vulnerabilities and defensive hardenings [SEC-01] through [SEC-07].
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_sec_01_resolve_artifact_file_traversal_and_non_markdown(self):
        """[SEC-01] ManifestValidator._resolve_artifact_file raises ValueError on path traversal and non-markdown targets."""
        with self.assertRaises(ValueError) as ctx:
            self.validator._resolve_artifact_file("../evil/path.md")
        self.assertIn("Path traversal detected", str(ctx.exception))

        with self.assertRaises(ValueError) as ctx:
            self.validator._resolve_artifact_file("/tmp/foo/../../etc/passwd.md")
        self.assertIn("Path traversal detected", str(ctx.exception))

        with self.assertRaises(ValueError) as ctx:
            self.validator._resolve_artifact_file(".bashrc")
        self.assertIn("dotfiles or hidden files", str(ctx.exception))

        with self.assertRaises(ValueError) as ctx:
            self.validator._resolve_artifact_file("/path/to/target.json")
        self.assertIn("must be a Markdown file", str(ctx.exception))

        with self.assertRaises(ValueError) as ctx:
            self.validator._resolve_artifact_file("arbitrary_binary.exe")
        self.assertIn("must be a Markdown file", str(ctx.exception))

        valid_file = self.validator._resolve_artifact_file("dashboard.md")
        self.assertEqual(valid_file, Path("dashboard.md"))

        valid_dir = self.validator._resolve_artifact_file("/valid/dir")
        self.assertEqual(valid_dir, Path("/valid/dir/task-graph.md"))

        self.assertIsNone(self.validator._resolve_artifact_file(None))
        self.assertIsNone(self.validator._resolve_artifact_file(""))

    def test_sec_02_resolve_feature_dir_traversal(self):
        """[SEC-02] ManifestValidator._resolve_feature_dir raises ValueError on path traversal and empty targets."""
        with self.assertRaises(ValueError) as ctx:
            self.validator._resolve_feature_dir("../escaped_dir")
        self.assertIn("Path traversal detected", str(ctx.exception))

        with self.assertRaises(ValueError) as ctx:
            self.validator._resolve_feature_dir("/safe/path/../../etc")
        self.assertIn("Path traversal detected", str(ctx.exception))

        with self.assertRaises(ValueError):
            self.validator._resolve_feature_dir("")

        res = self.validator._resolve_feature_dir("/path/to/feature")
        self.assertEqual(res, Path("/path/to/feature"))

    def test_sec_06_record_verified_commit_preserves_advanced_active_phase(self):
        """[SEC-06] _record_verified_commit_in_anchor preserves activePhase when already advanced beyond implementation."""
        from scripts.internal.resolve_ticket import _record_verified_commit_in_anchor

        feat_dir = self.root / ".scratch" / "sec06-feat"
        feat_dir.mkdir(parents=True, exist_ok=True)
        session_file = feat_dir / "session.json"
        session_file.write_text(
            json.dumps({
                "feature": "sec06-feat",
                "activePhase": "security-audit",
                "reviewedCommits": ["c111"],
            }, indent=2),
            encoding="utf-8",
        )

        _record_verified_commit_in_anchor(
            self.validator,
            feat_dir,
            clean_sha="c222",
            active_phase="implementation",
        )

        data = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertEqual(data["activePhase"], "security-audit")
        self.assertIn("c222", data["reviewedCommits"])


class TestREVDualLayerTaskGraph(unittest.TestCase):
    """
    Covers Two-Axis Code Review On-Disk Reporting & Brain Artifact Deprecation:
    - [REV-01]: Direct and exclusive on-disk report persistence to .scratch/<feature-slug>/code-review.md without ArtifactMetadata or brain UI cards.
    - [REV-02]: Lean chat summary bounded to <= 15 lines with axis verdicts and clickable file:// link.
    - [ERR-REV-01]: Resilient fallback directory resolution to .scratch/reports/code-review-<timestamp>.md when outside feature branch.
    """

    def setUp(self):
        self.repo_root = Path(__file__).resolve().parent.parent
        self.code_review_skill = self.repo_root / "skills" / "code-review" / "SKILL.md"
        self.template_file = self.repo_root / "skills" / "code-review" / "resources" / "review-artifact-template.md"

    def test_rev_01_code_review_skill_mandates_exclusive_on_disk_persistence(self):
        """[REV-01] skills/code-review/SKILL.md and template mandate exclusive on-disk persistence to .scratch/<feature-slug>/code-review.md and prohibit brain artifacts."""
        self.assertTrue(self.code_review_skill.is_file(), "skills/code-review/SKILL.md must exist")
        skill_text = self.code_review_skill.read_text(encoding="utf-8")

        self.assertIn("[REV-01]", skill_text, "skills/code-review/SKILL.md must reference scenario [REV-01]")
        self.assertIn(".scratch/<feature-slug>/code-review.md", skill_text, "skills/code-review/SKILL.md must mandate persistence to .scratch/<feature-slug>/code-review.md")
        self.assertIn("without `ArtifactMetadata`", skill_text, "skills/code-review/SKILL.md must mandate write_file without ArtifactMetadata")
        self.assertRegex(
            skill_text,
            r"(?i)prohibit(?:ed|ion)?.*?(?:brain|<appDataDir>/brain)",
            "skills/code-review/SKILL.md must prohibit writing or mirroring into brain directory",
        )

        self.assertTrue(self.template_file.is_file(), "review-artifact-template.md must exist")
        template_text = self.template_file.read_text(encoding="utf-8")
        self.assertIn(".scratch/<feature-slug>/code-review.md", template_text, "Template must document .scratch/<feature-slug>/code-review.md target")
        self.assertRegex(
            template_text,
            r"(?i)deprecat(?:ed|ion)?.*?(?:brain|ArtifactMetadata)",
            "Template must document permanent deprecation of Brain UI Artifact cards",
        )

    def test_rev_02_code_review_skill_mandates_lean_chat_summary_and_file_link(self):
        """[REV-02] skills/code-review/SKILL.md mandates token-bounded chat summary (<= 15 lines) with file:// link and prohibits dumping full report."""
        self.assertTrue(self.code_review_skill.is_file())
        skill_text = self.code_review_skill.read_text(encoding="utf-8")

        self.assertIn("[REV-02]", skill_text, "skills/code-review/SKILL.md must reference scenario [REV-02]")
        self.assertRegex(
            skill_text,
            r"(?i)15\s+lines\s+or\s+fewer",
            "skills/code-review/SKILL.md must bound chat transcript summary to 15 lines or fewer",
        )
        self.assertIn("file://", skill_text, "skills/code-review/SKILL.md must mandate clickable file:// scheme link")
        self.assertRegex(
            skill_text,
            r"(?i)prohibit(?:ed|ion)?.*?(?:dumping|dump).*?(?:multi-page|report)",
            "skills/code-review/SKILL.md must prohibit dumping full review report into chat transcript",
        )

    def test_err_rev_01_code_review_fallback_directory_resolution(self):
        """[ERR-REV-01] skills/code-review/SKILL.md mandates fallback persistence to .scratch/reports/code-review-<timestamp>.md when outside feature branch."""
        self.assertTrue(self.code_review_skill.is_file())
        skill_text = self.code_review_skill.read_text(encoding="utf-8")

        self.assertIn("[ERR-REV-01]", skill_text, "skills/code-review/SKILL.md must reference scenario [ERR-REV-01]")
        self.assertIn(
            ".scratch/reports/code-review-<timestamp>.md",
            skill_text,
            "skills/code-review/SKILL.md must mandate fallback persistence to .scratch/reports/code-review-<timestamp>.md",
        )


class TestSECDualLayerTaskGraph(unittest.TestCase):
    """
    Covers Semantic Security Audit On-Disk Reporting & Brain Artifact Deprecation:
    - [SEC-01]: Direct and exclusive on-disk report persistence to .scratch/<feature-slug>/security-audit.md without ArtifactMetadata or brain UI cards.
    - [SEC-02]: Lean chat summary bounded to <= 15 lines with overall gate verdict, critical/high count, and clickable file:// link.
    - [ERR-SEC-01]: Resilient fallback directory resolution to .scratch/security/security-audit-<sha>.md when outside feature branch.
    """

    def setUp(self):
        self.repo_root = Path(__file__).resolve().parent.parent
        self.security_audit_skill = self.repo_root / "skills" / "security-audit" / "SKILL.md"
        self.template_file = self.repo_root / "skills" / "security-audit" / "resources" / "audit-report-template.md"

    def test_sec_01_security_audit_skill_mandates_exclusive_on_disk_persistence(self):
        """[SEC-01] skills/security-audit/SKILL.md and template mandate exclusive on-disk persistence to .scratch/<feature-slug>/security-audit.md and prohibit brain artifacts."""
        self.assertTrue(self.security_audit_skill.is_file(), "skills/security-audit/SKILL.md must exist")
        skill_text = self.security_audit_skill.read_text(encoding="utf-8")

        self.assertIn("[SEC-01]", skill_text, "skills/security-audit/SKILL.md must reference scenario [SEC-01]")
        self.assertIn(".scratch/<feature-slug>/security-audit.md", skill_text, "skills/security-audit/SKILL.md must mandate persistence to .scratch/<feature-slug>/security-audit.md")
        self.assertIn("without `ArtifactMetadata`", skill_text, "skills/security-audit/SKILL.md must mandate write_file without ArtifactMetadata")
        self.assertRegex(
            skill_text,
            r"(?i)prohibit(?:ed|ion)?.*?(?:brain|<appDataDir>/brain)",
            "skills/security-audit/SKILL.md must prohibit writing or mirroring into brain directory",
        )

        self.assertTrue(self.template_file.is_file(), "audit-report-template.md must exist")
        template_text = self.template_file.read_text(encoding="utf-8")
        self.assertIn(".scratch/<feature-slug>/security-audit.md", template_text, "Template must document .scratch/<feature-slug>/security-audit.md target")
        self.assertRegex(
            template_text,
            r"(?i)deprecat(?:ed|ion)?.*?(?:brain|ArtifactMetadata)",
            "Template must document permanent deprecation of Brain UI Artifact cards",
        )

    def test_sec_02_security_audit_skill_mandates_lean_chat_summary_and_file_link(self):
        """[SEC-02] skills/security-audit/SKILL.md mandates token-bounded chat summary (<= 15 lines) with file:// link and prohibits dumping full report."""
        self.assertTrue(self.security_audit_skill.is_file())
        skill_text = self.security_audit_skill.read_text(encoding="utf-8")

        self.assertIn("[SEC-02]", skill_text, "skills/security-audit/SKILL.md must reference scenario [SEC-02]")
        self.assertRegex(
            skill_text,
            r"(?i)15\s+lines\s+or\s+fewer",
            "skills/security-audit/SKILL.md must bound chat transcript summary to 15 lines or fewer",
        )
        self.assertIn("file://", skill_text, "skills/security-audit/SKILL.md must mandate clickable file:// scheme link")
        self.assertRegex(
            skill_text,
            r"(?i)prohibit(?:ed|ion)?.*?(?:dumping|dump).*?(?:multi-page|report)",
            "skills/security-audit/SKILL.md must prohibit dumping full security report into chat transcript",
        )

    def test_err_sec_01_security_audit_fallback_directory_resolution(self):
        """[ERR-SEC-01] skills/security-audit/SKILL.md mandates fallback persistence to .scratch/security/security-audit-<sha>.md when outside feature branch."""
        self.assertTrue(self.security_audit_skill.is_file())
        skill_text = self.security_audit_skill.read_text(encoding="utf-8")

        self.assertIn("[ERR-SEC-01]", skill_text, "skills/security-audit/SKILL.md must reference scenario [ERR-SEC-01]")
        self.assertIn(
            ".scratch/security/security-audit-<sha>.md",
            skill_text,
            "skills/security-audit/SKILL.md must mandate fallback persistence to .scratch/security/security-audit-<sha>.md",
        )


class TestEvaluationFallbackAndIntegrityRules(unittest.TestCase):
    """
    Covers Ticket 15: Evaluation Fallback Resilience & Integrity Rules:
    - [ERR-REV-01]: Code review fallback directory resolution to .scratch/reports/code-review-<timestamp>.md and prohibition of brain writes.
    - [ERR-SEC-01]: Security audit fallback directory resolution to .scratch/security/security-audit-<sha>.md and prohibition of brain writes.
    - ManifestValidator.validate_evaluation_phase_invariants enforcement of fallback paths and zero references to Brain UI Artifacts or ArtifactMetadata across evaluation phase runbooks.
    """

    def setUp(self):
        self.repo_root = Path(__file__).resolve().parent.parent
        self.validator = ManifestValidator()
        self.code_review_skill = self.repo_root / "skills" / "code-review" / "SKILL.md"
        self.security_audit_skill = self.repo_root / "skills" / "security-audit" / "SKILL.md"

    def test_err_rev_01_code_review_fallback_and_integrity_invariants(self):
        """[ERR-REV-01] validate_evaluation_phase_invariants verifies code review fallback path and zero brain artifact references."""
        count, errors = self.validator.validate_evaluation_phase_invariants(self.repo_root)
        self.assertEqual(count, 4)
        self.assertEqual(errors, [])

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            tmp_cr_dir = tmp_root / "skills" / "code-review"
            tmp_cr_dir.mkdir(parents=True, exist_ok=True)
            tmp_sec_dir = tmp_root / "skills" / "security-audit"
            tmp_sec_dir.mkdir(parents=True, exist_ok=True)

            cr_text = self.code_review_skill.read_text(encoding="utf-8")
            sec_text = self.security_audit_skill.read_text(encoding="utf-8")

            # Missing [ERR-REV-01]
            (tmp_cr_dir / "SKILL.md").write_text(cr_text.replace("[ERR-REV-01]", "[MUTATED_TAG]"), encoding="utf-8")
            (tmp_sec_dir / "SKILL.md").write_text(sec_text, encoding="utf-8")
            _, errs = self.validator.validate_evaluation_phase_invariants(tmp_root)
            self.assertTrue(any("[ERR-REV-01]" in e.message for e in errs), f"Expected [ERR-REV-01] violation, got: {errs}")

            # Missing fallback path
            (tmp_cr_dir / "SKILL.md").write_text(
                cr_text.replace(".scratch/reports/code-review-<timestamp>.md", ".scratch/reports/mutated.md"),
                encoding="utf-8",
            )
            _, errs = self.validator.validate_evaluation_phase_invariants(tmp_root)
            self.assertTrue(
                any(".scratch/reports/code-review-<timestamp>.md" in e.message for e in errs),
                f"Expected fallback path violation, got: {errs}",
            )

            # Active ArtifactMetadata usage
            (tmp_cr_dir / "SKILL.md").write_text(
                cr_text.replace("without `ArtifactMetadata`", "with `ArtifactMetadata`"),
                encoding="utf-8",
            )
            _, errs = self.validator.validate_evaluation_phase_invariants(tmp_root)
            self.assertTrue(
                any("ArtifactMetadata" in e.message or "Brain UI Artifact" in e.message for e in errs),
                f"Expected ArtifactMetadata violation, got: {errs}",
            )

    def test_err_sec_01_security_audit_fallback_and_integrity_invariants(self):
        """[ERR-SEC-01] validate_evaluation_phase_invariants verifies security audit fallback path and zero brain artifact references."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            tmp_cr_dir = tmp_root / "skills" / "code-review"
            tmp_cr_dir.mkdir(parents=True, exist_ok=True)
            tmp_sec_dir = tmp_root / "skills" / "security-audit"
            tmp_sec_dir.mkdir(parents=True, exist_ok=True)

            cr_text = self.code_review_skill.read_text(encoding="utf-8")
            sec_text = self.security_audit_skill.read_text(encoding="utf-8")

            # Missing [ERR-SEC-01]
            (tmp_cr_dir / "SKILL.md").write_text(cr_text, encoding="utf-8")
            (tmp_sec_dir / "SKILL.md").write_text(sec_text.replace("[ERR-SEC-01]", "[MUTATED_TAG]"), encoding="utf-8")
            _, errs = self.validator.validate_evaluation_phase_invariants(tmp_root)
            self.assertTrue(any("[ERR-SEC-01]" in e.message for e in errs), f"Expected [ERR-SEC-01] violation, got: {errs}")

            # Missing fallback path
            (tmp_sec_dir / "SKILL.md").write_text(
                sec_text.replace(".scratch/security/security-audit-<sha>.md", ".scratch/security/mutated.md"),
                encoding="utf-8",
            )
            _, errs = self.validator.validate_evaluation_phase_invariants(tmp_root)
            self.assertTrue(
                any(".scratch/security/security-audit-<sha>.md" in e.message for e in errs),
                f"Expected fallback path violation, got: {errs}",
            )

            # Active Brain UI Artifact creation
            (tmp_sec_dir / "SKILL.md").write_text(
                sec_text + "\n- create an Antigravity Brain UI Artifact card in <appDataDir>/brain/.\n",
                encoding="utf-8",
            )
            _, errs = self.validator.validate_evaluation_phase_invariants(tmp_root)
            self.assertTrue(
                any("Brain UI Artifact" in e.message or "ArtifactMetadata" in e.message for e in errs),
                f"Expected Brain UI Artifact violation, got: {errs}",
            )


if __name__ == "__main__":
    unittest.main()




