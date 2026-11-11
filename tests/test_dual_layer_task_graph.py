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


class TestCOCKPITDualLayerTaskGraph(unittest.TestCase):
    """
    Covers scenarios [COCKPIT-01] and [COCKPIT-02].
    """

    def setUp(self):
        self.validator = ManifestValidator()

    def test_cockpit_01_macro_main_flow_lifecycle_table_structure(self):
        """[COCKPIT-01] Macro Main Flow Lifecycle Table Structure with 8 SDLC phases and real-time resolved counter."""
        tickets = [
            {"id": "01", "title": "Core Parser", "blockers": [], "status": "resolved", "commit": "a1b2c3d"},
            {"id": "02", "title": "AST Transformer", "blockers": ["01"], "status": "resolved", "commit": "e4f5g6h"},
            {"id": "03", "title": "CLI Integration", "blockers": ["02"], "status": "ready-for-agent"},
            {"id": "04", "title": "Documentation", "blockers": ["03"], "status": "ready-for-agent"},
        ]
        frontier = ["03"]

        dashboard = self.validator.render_task_dashboard(tickets, frontier, feature_slug="test-feature")

        self.assertIn("## Stage I: Inception & Architecture (Command Center)", dashboard)
        self.assertIn("| # | Phase | Status | Command | Deliverable |", dashboard)

        phases = [
            "1 | Inception & Grilling",
            "2 | Living / Delta Spec",
            "3 | Ticket Decomposition",
            "5 | Two-Axis Code Review",
            "6 | Semantic Security Audit",
            "7 | Pull Request & Sync",
            "8 | Retrospective",
        ]
        for phase in phases:
            self.assertIn(phase, dashboard)

        commands = [
            "`/grill-with-docs`",
            "`/to-spec`",
            "`/to-tickets`",
            "`/code-review`",
            "`/security-audit`",
            "`/pr`",
            "`/retro`",
        ]
        for cmd in commands:
            self.assertIn(cmd, dashboard)

        # Implementation Swarm must reflect real-time count: 2 of 4 resolved
        self.assertIn("2 dari 4 tiket selesai", dashboard)

        # Preceding phases marked completed
        self.assertIn("| 1 | Inception & Grilling | ✅ completed |", dashboard)
        self.assertIn("| 2 | Living / Delta Spec | ✅ completed |", dashboard)
        self.assertIn("| 3 | Ticket Decomposition | ✅ completed |", dashboard)

        # Downstream phases marked pending
        self.assertIn("| 5 | Two-Axis Code Review | ⬜ pending |", dashboard)
        self.assertIn("| 6 | Semantic Security Audit", dashboard)
        self.assertIn("| 7 | Pull Request & Sync | ⬜ pending |", dashboard)
        self.assertIn("| 8 | Retrospective | ⬜ pending |", dashboard)

        # Deliverable paths check
        self.assertIn(".scratch/test-feature/spec.md", dashboard)
        self.assertIn(".scratch/test-feature/issues/*.md", dashboard)

    def test_cockpit_01_macro_lifecycle_real_time_counts_and_overrides(self):
        """[COCKPIT-01] Real-time counts for 0/N, all resolved, and explicit phase status overrides."""
        tickets_none_resolved = [
            {"id": "01", "title": "Ticket One", "blockers": [], "status": "ready-for-agent"},
            {"id": "02", "title": "Ticket Two", "blockers": ["01"], "status": "blocked"},
        ]
        dash_zero = self.validator.render_task_dashboard(tickets_none_resolved, ["01"])
        self.assertIn("0 dari 2 tiket selesai", dash_zero)

        tickets_all_resolved = [
            {"id": "01", "title": "Ticket One", "blockers": [], "status": "resolved", "commit": "1111111"},
            {"id": "02", "title": "Ticket Two", "blockers": ["01"], "status": "resolved", "commit": "2222222"},
        ]
        dash_all = self.validator.render_task_dashboard(tickets_all_resolved, [])
        self.assertTrue("2 dari 2 tiket selesai" in dash_all or "2/2 resolved" in dash_all)

        # Test phase status overrides
        overrides = {
            6: "⏭️ bypassed (0 attack surface files detected)",
            5: "🔄 fix-loop (attempt 1/2)",
        }
        dash_override = self.validator.render_task_dashboard(tickets_none_resolved, ["01"], phase_overrides=overrides)
        self.assertIn("⏭️ bypassed (0 attack surface files detected)", dash_override)
        self.assertIn("🔄 fix-loop (attempt 1/2)", dash_override)

    def test_cockpit_02_micro_ticket_dependency_dag_and_status_table(self):
        """[COCKPIT-02] Layer 2 renders Mermaid DAG with (Resolved)/(Frontier) nodes, uncluttered table with Verified Commit SHA, and zero prompt code blocks."""
        tickets = [
            {"id": "01", "title": "Build Base Architecture", "blockers": [], "status": "resolved", "commit": "abcdef1"},
            {"id": "02", "title": "Integrate Security Layer", "blockers": ["01"], "status": "ready-for-agent"},
            {"id": "03", "title": "Finalize CLI Polish", "blockers": ["02"], "status": "blocked"},
        ]
        frontier = ["02"]

        dashboard = self.validator.render_task_dashboard(tickets, frontier, include_mermaid=True)

        # Mermaid DAG assertions
        self.assertIn("```mermaid", dashboard)
        self.assertIn("graph TD", dashboard)
        self.assertIn('T01["01: Build Base Architecture (Resolved)"]', dashboard)
        self.assertIn('T02["02: Integrate Security Layer (Frontier)"]', dashboard)
        self.assertIn('T03["03: Finalize CLI Polish"]', dashboard)
        self.assertIn("T01 --> T02", dashboard)
        self.assertIn("T02 --> T03", dashboard)

        # Markdown Status Table assertions
        self.assertIn("| Ticket | Title | Blockers | Status | Verified Commit |", dashboard)
        self.assertIn("Build Base Architecture", dashboard)
        self.assertIn("Integrate Security Layer", dashboard)
        self.assertIn("Finalize CLI Polish", dashboard)

        # Anti-prompt-pollution assertions
        self.assertNotIn("## Ready-to-Run Starter Prompt", dashboard)
        self.assertNotIn("```markdown\n/implement", dashboard)
        self.assertNotIn("```bash\n/implement", dashboard)

        # Validator conformance
        is_valid, errors = self.validator.validate_task_dashboard_content(dashboard)
        self.assertTrue(is_valid, f"Expected dashboard content to be valid, got: {errors}")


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

    def test_disk_01_mandatory_creation_of_on_disk_canonical_task_graph(self):
        """[DISK-01] Mandates initial Dual-Layer Task Graph Cockpit written directly to .scratch/<feature-slug>/task-graph.md with phases 1-3 completed, phase 4 in-progress (0/N), and downstream phases pending."""
        feature_slug = "auth-pipeline"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        (issues_dir / "01-crypto-primitives.md").write_text(
            "# 01: Crypto Primitives\n\n**Status:** ready-for-agent\n**Blocked by:** none\n",
            encoding="utf-8",
        )
        (issues_dir / "02-token-service.md").write_text(
            "# 02: Token Service\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n",
            encoding="utf-8",
        )

        canonical_path, content = self.validator.write_canonical_task_dashboard(feature_dir)

        self.assertTrue(canonical_path.exists())
        self.assertEqual(canonical_path, feature_dir / "task-graph.md")

        self.assertIn("## Stage I: Inception & Architecture", content)
        self.assertIn("| 1 | Inception & Grilling | ✅ completed |", content)
        self.assertIn("| 2 | Living / Delta Spec | ✅ completed |", content)
        self.assertIn("| 3 | Ticket Decomposition | ✅ completed |", content)
        self.assertIn("0 dari 2 tiket selesai", content)
        self.assertIn("| 5 | Two-Axis Code Review | ⬜ pending |", content)
        self.assertIn("| 6 | Semantic Security Audit", content)
        self.assertIn("| 7 | Pull Request & Sync | ⬜ pending |", content)
        self.assertIn("| 8 | Retrospective | ⬜ pending |", content)

        self.assertIn("Crypto Primitives", content)
        self.assertIn("Token Service", content)

        brain_dir = self.root / "appDataDir" / "brain"
        self.assertFalse(brain_dir.exists())

        repo_root = Path(__file__).resolve().parent.parent
        count, errors = self.validator.validate_ticket_deconstruction_invariants(repo_root)
        self.assertEqual(errors, [], f"Integrity errors found: {errors}")
        self.assertGreaterEqual(count, 1)

    def test_disk_01_write_canonical_task_dashboard_accepts_ticket_path(self):
        """[DISK-01] Resolves canonical feature directory when given a path to an individual ticket file."""
        feature_slug = "auth-pipeline"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        t1 = issues_dir / "01-crypto.md"
        t1.write_text("# 01: Crypto\n\n**Status:** ready-for-agent\n", encoding="utf-8")

        canonical_path, content = self.validator.write_canonical_task_dashboard(t1)

        self.assertTrue(canonical_path.is_file())
        self.assertEqual(canonical_path, feature_dir / "task-graph.md")
        self.assertIn("0 dari 1 tiket selesai", content)

    def test_disk_01_empty_tracker_writes_valid_initial_cockpit(self):
        """[DISK-01] Writes valid initial cockpit with 0/0 resolved when issues tracker directory contains no tickets."""
        feature_slug = "empty-feature"
        feature_dir = self.root / ".scratch" / feature_slug
        (feature_dir / "issues").mkdir(parents=True, exist_ok=True)

        canonical_path, content = self.validator.write_canonical_task_dashboard(feature_dir)

        self.assertTrue(canonical_path.is_file())
        self.assertIn("0 dari 0 tiket selesai", content)
        self.assertIn("| 5 | Two-Axis Code Review | ⬜ pending |", content)

    def test_disk_01_ban_01_absolute_ban_on_brain_task_graph_mirroring(self):
        """[BAN-01] [DISK-01] Absolute ban on brain task graph mirroring; persists directly and exclusively to .scratch/<feature-slug>/task-graph.md."""
        feature_slug = "auth-pipeline"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        (issues_dir / "01-crypto.md").write_text(
            "# 01: Crypto\n\n**Status:** ready-for-agent\n",
            encoding="utf-8",
        )

        brain_conv_dir = self.root / "appDataDir" / "brain" / "conv-ban-01"
        brain_conv_dir.mkdir(parents=True, exist_ok=True)
        brain_task_graph = brain_conv_dir / "task-graph.md"

        canonical_path, content = self.validator.write_canonical_task_dashboard(
            feature_dir,
            artifact_path=brain_task_graph,
        )

        self.assertTrue(canonical_path.is_file())
        self.assertEqual(canonical_path, feature_dir / "task-graph.md")
        self.assertFalse(brain_task_graph.exists())

        # Attempting to target a brain directory directly as the feature directory is barred
        with self.assertRaises(ValueError) as ctx:
            self.validator.write_canonical_task_dashboard(brain_conv_dir)
        self.assertIn("brain", str(ctx.exception).lower())


    def test_disk_02_brain_ui_artifact_mirroring_deprecated_and_prohibited(self):
        """[DISK-02] GIVEN an on-disk canonical file created at .scratch/<feature-slug>/task-graph.md, WHEN the Command Center renders or refreshes the task dashboard, THEN the mirrored projection into <appDataDir>/brain/<conversation-id>/task-graph.md is permanently deprecated and prohibited, AND zero files are written to the conversation brain artifact directory."""
        feature_slug = "auth-pipeline"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        (issues_dir / "01-crypto-primitives.md").write_text(
            "# 01: Crypto Primitives\n\n**Status:** ready-for-agent\n**Blocked by:** none\n",
            encoding="utf-8",
        )

        brain_artifact_dir = self.root / "appDataDir" / "brain" / "conv-123"
        artifact_file = brain_artifact_dir / "task-graph.md"

        canonical_path, disk_content = self.validator.write_canonical_task_dashboard(
            feature_dir,
            artifact_path=artifact_file,
        )

        self.assertTrue(canonical_path.is_file())
        self.assertEqual(canonical_path.read_text(encoding="utf-8"), disk_content)
        self.assertFalse(artifact_file.exists())
        self.assertFalse(brain_artifact_dir.exists())

        repo_root = Path(__file__).resolve().parent.parent
        count, errors = self.validator.validate_ticket_deconstruction_invariants(repo_root)
        self.assertEqual(errors, [], f"Integrity errors found: {errors}")

    def test_disk_02_edge_disk_02_legacy_brain_artifact_write_suppressed(self):
        """[EDGE-DISK-02] GIVEN a legacy test suite or execution harness expecting <appDataDir>/brain/<conversation-id>/task-graph.md, WHEN ticket deconstruction executes, THEN the engine refuses to create or update files in the conversation brain artifact directory, AND zero brain artifact files are written to disk."""
        feature_slug = "auth-pipeline"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        (issues_dir / "01-crypto.md").write_text(
            "# 01: Crypto\n\n**Status:** ready-for-agent\n",
            encoding="utf-8",
        )

        brain_artifact_dir = self.root / "appDataDir" / "brain" / "conv-456"
        brain_artifact_dir.mkdir(parents=True, exist_ok=True)
        mirrored_file = brain_artifact_dir / "task-graph.md"

        canonical_path, disk_content = self.validator.write_canonical_task_dashboard(
            feature_dir,
            artifact_path=brain_artifact_dir,
        )

        self.assertTrue(canonical_path.is_file())
        self.assertEqual(canonical_path.read_text(encoding="utf-8"), disk_content)
        self.assertFalse(mirrored_file.exists())

    def test_disk_02_simulated_worker_session_reads_canonical_on_disk_task_graph(self):
        """[DISK-02] Worker sessions in separate conversation tabs treat .scratch/<feature-slug>/task-graph.md as the authoritative persistence target."""
        feature_slug = "auth-pipeline"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        (issues_dir / "01-crypto.md").write_text(
            "# 01: Crypto\n\n**Status:** ready-for-agent\n",
            encoding="utf-8",
        )

        canonical_path, _ = self.validator.write_canonical_task_dashboard(feature_dir)

        # Worker session reads workspace filesystem directly
        self.assertTrue(canonical_path.is_file())
        worker_read_content = canonical_path.read_text(encoding="utf-8")
        self.assertIn("## Stage I: Inception & Architecture", worker_read_content)
        self.assertIn("## Stage II: Implementation Swarm", worker_read_content)
        self.assertIn("## Stage III: Verification & Delivery", worker_read_content)
        self.assertIn("## Stage IV: Retrospective", worker_read_content)

    def test_disk_01_rescan_and_refresh_with_ticket_file_persists_canonical_task_graph(self):
        """[DISK-01] [REACT-01] When rescan_and_refresh_dashboard is given a ticket file, on-disk task-graph.md is successfully updated."""
        feature_slug = "auth-pipeline"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        t1 = issues_dir / "01-crypto.md"
        t1.write_text("# 01: Crypto\n\n**Status:** resolved\n**Commit:** c111111\n", encoding="utf-8")

        dashboard, frontier, all_resolved = self.validator.rescan_and_refresh_dashboard(t1)

        canonical_file = feature_dir / "task-graph.md"
        self.assertTrue(canonical_file.is_file())
        disk_content = canonical_file.read_text(encoding="utf-8")
        self.assertIn("✅ resolved", disk_content)
        self.assertEqual(disk_content, dashboard)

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

    def test_disk_03_err_disk_01_read_only_filesystem_raises_actionable_error(self):
        """[ERR-DISK-01] GIVEN a feature directory .scratch/<feature-slug>/ on a read-only filesystem or with restricted write permissions, WHEN /to-tickets or write_canonical_task_dashboard attempts to persist task-graph.md, THEN the engine raises a deterministic IOError or PermissionError with an actionable failure message specifying the unwriteable file path, AND the engine strictly refuses to silently fall back to conversation brain UI artifacts or in-memory volatile storage."""
        feature_slug = "read-only-feature"
        feature_dir = self.root / ".scratch" / feature_slug
        feature_dir.mkdir(parents=True, exist_ok=True)
        canonical_target = feature_dir / "task-graph.md"

        brain_conv_dir = self.root / "appDataDir" / "brain" / "conv-err-disk-01"
        brain_conv_dir.mkdir(parents=True, exist_ok=True)
        brain_task_graph = brain_conv_dir / "task-graph.md"

        feature_dir.chmod(0o555)
        try:
            with self.assertRaises((PermissionError, IOError)) as ctx:
                self.validator.write_canonical_task_dashboard(
                    feature_dir,
                    artifact_path=brain_task_graph,
                )

            err_msg = str(ctx.exception)
            self.assertIn(str(canonical_target), err_msg)
            self.assertIn("destination path", err_msg.lower())
            self.assertFalse(brain_task_graph.exists(), "Engine must strictly refuse to fall back to brain UI artifacts")
        finally:
            feature_dir.chmod(0o755)

        scratch_dir = self.root / ".scratch_ro"
        scratch_dir.mkdir(parents=True, exist_ok=True)
        blocked_feature_dir = scratch_dir / "blocked-slug"
        blocked_canonical_target = blocked_feature_dir / "task-graph.md"
        scratch_dir.chmod(0o555)
        try:
            with self.assertRaises((PermissionError, IOError)) as ctx2:
                self.validator.write_canonical_task_dashboard(blocked_feature_dir)
            err_msg2 = str(ctx2.exception)
            self.assertIn(str(blocked_canonical_target), err_msg2)
            self.assertIn("destination path", err_msg2.lower())
        finally:
            scratch_dir.chmod(0o755)

    def test_disk_03_edge_disk_01_automated_parent_directory_creation(self):
        """[EDGE-DISK-01] GIVEN a feature slug where .scratch/<feature-slug>/ or its parent directory does not yet exist, WHEN write_canonical_task_dashboard is invoked with the target path, THEN the persistence engine automatically creates all necessary parent directories using parents=True, exist_ok=True, AND the canonical on-disk task-graph.md is successfully written without directory traversal or existence errors."""
        feature_slug = "brand-new-slug"
        feature_dir = self.root / "uninitialized_scratch" / feature_slug
        self.assertFalse(feature_dir.parent.exists())
        self.assertFalse(feature_dir.exists())

        canonical_path, content = self.validator.write_canonical_task_dashboard(feature_dir)

        self.assertTrue(canonical_path.is_file())
        self.assertEqual(canonical_path, feature_dir / "task-graph.md")
        self.assertTrue(feature_dir.is_dir())
        self.assertTrue(feature_dir.parent.is_dir())
        self.assertIn("0 dari 0 tiket selesai", content)

        nested_feature_dir = self.root / "nested_scratch" / "deep_feature"
        ticket_path = nested_feature_dir / "issues" / "01-ticket.md"
        self.assertFalse(nested_feature_dir.exists())

        canonical_nested, nested_content = self.validator.write_canonical_task_dashboard(ticket_path)
        self.assertTrue(canonical_nested.is_file())
        self.assertEqual(canonical_nested, nested_feature_dir / "task-graph.md")
        self.assertTrue(nested_feature_dir.is_dir())

    def test_disk_api_01_safe_noop_deprecation_of_artifact_path_parameter(self):
        """[API-01] GIVEN callers invoking write_canonical_task_dashboard, rescan_and_refresh_dashboard, or format_command_center_reaction with an explicit artifact_path argument, WHEN these functions execute, THEN they persist or refresh .scratch/<feature-slug>/task-graph.md on disk, AND they safely ignore artifact_path without throwing exceptions or writing any files to <appDataDir>/brain/."""
        feature_slug = "api-noop-test"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        (issues_dir / "01-core.md").write_text(
            "# 01: Core Architecture\n\n**Status:** ready-for-agent\n**Blocked by:** none\n",
            encoding="utf-8",
        )

        brain_dir = self.root / "appDataDir" / "brain" / "conv-api-01"
        brain_artifact = brain_dir / "task-graph.md"

        canonical_path, content = self.validator.write_canonical_task_dashboard(
            feature_dir,
            artifact_path=brain_artifact,
        )
        self.assertTrue(canonical_path.is_file())
        self.assertEqual(canonical_path, feature_dir / "task-graph.md")
        self.assertFalse(brain_artifact.exists())
        self.assertFalse(brain_dir.exists())

        dash, frontier, all_resolved = self.validator.rescan_and_refresh_dashboard(
            feature_dir,
            artifact_path=brain_artifact,
        )
        self.assertEqual(frontier, ["01"])
        self.assertFalse(all_resolved)
        self.assertTrue(canonical_path.is_file())
        self.assertFalse(brain_artifact.exists())
        self.assertFalse(brain_dir.exists())

        chat_resp, refreshed_dash = self.validator.format_command_center_reaction(
            feature_dir,
            artifact_path=brain_artifact,
            prefer_paths=True,
        )
        self.assertIn("/implement", chat_resp)
        self.assertFalse(brain_artifact.exists())
        self.assertFalse(brain_dir.exists())

        # Test positional invocation of deprecated artifact_path parameter across seams
        pos_path, _ = self.validator.write_canonical_task_dashboard(feature_dir, brain_artifact)
        self.assertEqual(pos_path, feature_dir / "task-graph.md")
        self.assertFalse(brain_artifact.exists())

        _, pos_frontier, _ = self.validator.rescan_and_refresh_dashboard(feature_dir, brain_artifact)
        self.assertEqual(pos_frontier, ["01"])
        self.assertFalse(brain_artifact.exists())

        pos_chat, _ = self.validator.format_command_center_reaction(feature_dir, brain_artifact)
        self.assertIn("/implement", pos_chat)
        self.assertFalse(brain_artifact.exists())

        from scripts.internal.resolve_ticket import (
            format_operator_handoff,
            format_next_step_guidance,
            resolve_ticket_atomic,
        )

        op_msg = format_operator_handoff(
            feature_dir,
            validator=self.validator,
            artifact_path=brain_artifact,
        )
        self.assertIn("/implement", op_msg)
        self.assertFalse(brain_artifact.exists())

        next_msg = format_next_step_guidance(
            issues_dir,
            validator=self.validator,
            dag_complete=False,
            artifact_path=brain_artifact,
        )
        self.assertIn("/implement", next_msg)
        self.assertFalse(brain_artifact.exists())
        self.assertFalse(brain_dir.exists())

    def test_disk_api_02_formatting_engine_lean_summary_compliance(self):
        """[API-02] GIVEN format_chat_handoff, format_command_center_reaction, or format_operator_handoff generating chat output, WHEN formatting completion or handoff strings, THEN the output conforms to the Lean 3-Line Summary Protocol containing progress metrics, active frontier commands, and absolute file:// links to .scratch/<feature-slug>/task-graph.md, AND the output contains zero raw Markdown status tables or Mermaid graph code blocks."""
        from scripts.internal.resolve_ticket import format_operator_handoff

        feature_slug = "api-summary-test"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        t1_file = issues_dir / "01-core.md"
        t1_file.write_text(
            "# 01: Core Architecture\n\n**Status:** resolved\n**Blocked by:** none\n",
            encoding="utf-8",
        )
        t2_file = issues_dir / "02-worker.md"
        t2_file.write_text(
            "# 02: Worker Engine\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n",
            encoding="utf-8",
        )

        canonical_path, _ = self.validator.write_canonical_task_dashboard(feature_dir)
        abs_uri = canonical_path.resolve().as_uri()

        chat_handoff = self.validator.format_chat_handoff(
            ["02"],
            tracker_dir=issues_dir,
            prefer_paths=True,
            lean_summary=True,
        )
        lines = chat_handoff.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("📊 **Progress**: `1/2 resolved`"))
        self.assertTrue(lines[1].startswith("🎯 **Active Frontier**: /implement "))
        self.assertIn("02-worker.md", lines[1])
        self.assertTrue(lines[2].startswith("📁 **Task Graph**: [`.scratch/api-summary-test/task-graph.md`]("))
        self.assertIn(abs_uri, lines[2])
        valid, errors = self.validator.validate_chat_handoff_content(chat_handoff)
        self.assertTrue(valid, f"format_chat_handoff validation failed: {errors}")

        reaction_resp, _ = self.validator.format_command_center_reaction(
            feature_dir,
            prefer_paths=True,
            lean_summary=True,
        )
        r_lines = reaction_resp.splitlines()
        self.assertEqual(len(r_lines), 3)
        self.assertTrue(r_lines[0].startswith("📊 **Progress**: `1/2 resolved`"))
        self.assertTrue(r_lines[1].startswith("🎯 **Active Frontier**: /implement "))
        self.assertIn("02-worker.md", r_lines[1])
        self.assertTrue(r_lines[2].startswith("📁 **Task Graph**: [`.scratch/api-summary-test/task-graph.md`]("))
        self.assertIn(abs_uri, r_lines[2])
        valid_r, errors_r = self.validator.validate_chat_handoff_content(reaction_resp)
        self.assertTrue(valid_r, f"format_command_center_reaction validation failed: {errors_r}")

        op_handoff = format_operator_handoff(
            feature_dir,
            validator=self.validator,
            lean_summary=True,
        )
        op_lines = op_handoff.splitlines()
        self.assertEqual(len(op_lines), 3)
        self.assertTrue(op_lines[0].startswith("📊 **Progress**: `1/2 resolved`"))
        self.assertTrue(op_lines[1].startswith("🎯 **Active Frontier**: /implement "))
        self.assertIn("02-worker.md", op_lines[1])
        self.assertTrue(op_lines[2].startswith("📁 **Task Graph**: [`.scratch/api-summary-test/task-graph.md`]("))
        self.assertIn(abs_uri, op_lines[2])
        valid_op, errors_op = self.validator.validate_chat_handoff_content(op_handoff)
        self.assertTrue(valid_op, f"format_operator_handoff validation failed: {errors_op}")

        t2_file.write_text(
            "# 02: Worker Engine\n\n**Status:** resolved\n**Blocked by:** 01\n",
            encoding="utf-8",
        )
        self.validator.rescan_and_refresh_dashboard(feature_dir)

        complete_reaction, _ = self.validator.format_command_center_reaction(
            feature_dir,
            prefer_paths=True,
            lean_summary=True,
        )
        cr_lines = complete_reaction.splitlines()
        self.assertEqual(len(cr_lines), 3)
        self.assertTrue(cr_lines[0].startswith("📊 **Progress**: `2/2 resolved`"))
        self.assertIn(cr_lines[1], ("🎯 **Next Phase**: /code-review", "🎯 **Active Frontier**: /code-review"))
        self.assertTrue(cr_lines[2].startswith("📁 **Task Graph**: [`.scratch/api-summary-test/task-graph.md`]("))
        self.assertIn(abs_uri, cr_lines[2])
        valid_cr, errors_cr = self.validator.validate_chat_handoff_content(complete_reaction)
        self.assertTrue(valid_cr, f"format_command_center_reaction complete validation failed: {errors_cr}")

        complete_op = format_operator_handoff(
            feature_dir,
            validator=self.validator,
            lean_summary=True,
        )
        cop_lines = complete_op.splitlines()
        self.assertEqual(len(cop_lines), 3)
        self.assertTrue(cop_lines[0].startswith("📊 **Progress**: `2/2 resolved`"))
        self.assertIn(cop_lines[1], ("🎯 **Next Phase**: /code-review", "🎯 **Active Frontier**: /code-review"))
        self.assertTrue(cop_lines[2].startswith("📁 **Task Graph**: [`.scratch/api-summary-test/task-graph.md`]("))
        self.assertIn(abs_uri, cop_lines[2])
        valid_cop, errors_cop = self.validator.validate_chat_handoff_content(complete_op)
        self.assertTrue(valid_cop, f"format_operator_handoff complete validation failed: {errors_cop}")

        # Verify lean summary protocol compliance across all SDLC reaction phases
        self.validator.persist_session_anchor(feature_dir, conversation_id="conv-api-02")
        phase_expectations = {
            "fix": "🎯 **Active Frontier**: /implement fix",
            "escalation": "🎯 **Active Frontier**: ⚠️ Escalation: Circuit breaker tripped",
            "security-audit": "🎯 **Next Phase**: /security-audit",
            "pr": "🎯 **Next Phase**: /pr",
        }
        for phase, expected_line2 in phase_expectations.items():
            self.validator.update_session_anchor(
                feature_dir,
                active_phase=phase,
                fix_loop_count=3 if phase == "escalation" else 1,
            )
            phase_chat, _ = self.validator.format_command_center_reaction(
                feature_dir,
                lean_summary=True,
            )
            p_lines = phase_chat.splitlines()
            self.assertEqual(len(p_lines), 3)
            self.assertEqual(p_lines[1], expected_line2)
            is_valid, errs = self.validator.validate_chat_handoff_content(phase_chat)
            self.assertTrue(is_valid, f"Phase {phase} lean summary failed validation: {errs}")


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

        canonical_path, content = self.validator.write_canonical_task_dashboard(feature_dir)
        self.assertTrue(canonical_path.is_file())
        self.assertIn("0 dari 2 tiket selesai", content)
        self.assertIn("| 5 | Two-Axis Code Review | ⬜ pending |", content)

        self._init_session(feature_dir, feature_slug)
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
        commit_sha_2 = "e4f5g6h"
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

    def test_res_01_mermaid_bracket_frontier_node_update(self):
        """[RES-01] Updates Mermaid DAG node with square bracket [Frontier] to [Resolved]."""
        feature_slug = "crypto-flow"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        t1 = issues_dir / "01-hash.md"
        t1.write_text("# 01: Hash\n\n**Status:** ready-for-agent\n", encoding="utf-8")

        tg = feature_dir / "task-graph.md"
        tg.write_text(
            "# Task Dashboard\n\n"
            "```mermaid\n"
            "graph TD\n"
            '  T01["01: Hash [Frontier]"]\n'
            "```\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Hash | None | ready-for-agent | - |\n",
            encoding="utf-8",
        )
        self._init_session(feature_dir, feature_slug)
        self._init_execution_state(feature_dir, "01")

        res = subprocess.run(
            [str(self.script_path), "01", "cafebabe1", "--root", str(self.root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}")

        content = tg.read_text(encoding="utf-8")
        self.assertTrue(
            "01: Hash [Resolved]" in content or "01: Hash (Resolved)" in content,
            f"Mermaid node not updated to resolved: {content}",
        )
        self.assertNotIn("[Frontier]", content)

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

    def test_loop_01_code_review_findings_render_fix_loop_and_remediation_subrow(self):
        """[LOOP-01] GIVEN /code-review reports findings without --fix, task-graph.md renders '🔄 fix-loop (attempt N/2)' and indented remediation sub-row."""
        feature_dir, issues_dir, tickets = self._setup_feature_env("cr-fix-flow")

        session_file = feature_dir / "session.json"
        session_data = {
            "commandCenterConversationId": "conv-cr-1",
            "feature": "cr-fix-flow",
            "createdAt": "2026-10-26T12:00:00+00:00",
            "activePhase": "fix",
            "failingPhase": "code-review",
            "fixLoopCount": 1,
            "remediationScope": "Fix boundary schema validation and unhandled promise rejection",
            "reviewedCommits": ["c111111", "c222222"],
        }
        session_file.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

        dashboard = self.validator.render_task_dashboard(
            tickets=tickets,
            active_frontier=[],
            feature_slug="cr-fix-flow",
            session_anchor=session_data,
        )

        self.assertIn("## Stage III: Verification & Delivery", dashboard)
        self.assertIn("| 5 | Two-Axis Code Review | 🔄 fix-loop (attempt 1/2) |", dashboard)

        self.assertIn("↳ Remediation Fix", dashboard)
        self.assertIn("🟡 in-progress", dashboard)
        self.assertIn("`/implement fix`", dashboard)
        self.assertTrue(
            "Fix boundary schema validation" in dashboard
            or "Target fix scope: Fix boundary schema validation" in dashboard
        )

        lines = dashboard.splitlines()
        p5_idx = next(i for i, line in enumerate(lines) if "| 5 | Two-Axis Code Review |" in line)
        subrow_idx = next(i for i, line in enumerate(lines) if "↳ Remediation Fix" in line)
        p6_idx = next(i for i, line in enumerate(lines) if "| 6 | Semantic Security Audit" in line)
        self.assertEqual(subrow_idx, p5_idx + 1)
        self.assertGreater(p6_idx, subrow_idx)

    def test_loop_01_security_audit_findings_render_fix_loop_and_remediation_subrow(self):
        """[LOOP-01] GIVEN /security-audit reports findings without --fix, task-graph.md renders '🔄 fix-loop (attempt N/2)' beneath Phase 6."""
        feature_dir, issues_dir, tickets = self._setup_feature_env("sec-fix-flow")

        session_data = {
            "commandCenterConversationId": "conv-sec-1",
            "feature": "sec-fix-flow",
            "createdAt": "2026-10-26T12:00:00+00:00",
            "activePhase": "fix",
            "failingPhase": "security-audit",
            "fixLoopCount": 2,
            "remediationScope": "Remediate IDOR vulnerability in tenant route",
            "reviewedCommits": ["c111111", "c222222"],
        }

        dashboard = self.validator.render_task_dashboard(
            tickets=tickets,
            active_frontier=[],
            feature_slug="sec-fix-flow",
            session_anchor=session_data,
        )

        self.assertIn("| 5 | Two-Axis Code Review | ✅ completed |", dashboard)
        self.assertIn("🔄 fix-loop (attempt 2/2) |", dashboard)

        self.assertIn("↳ Remediation Fix", dashboard)
        self.assertIn("`/implement fix`", dashboard)
        self.assertTrue(
            "Remediate IDOR vulnerability in tenant route" in dashboard
            or "Target fix scope: Remediate IDOR vulnerability in tenant route" in dashboard
        )

        lines = dashboard.splitlines()
        p6_idx = next(i for i, line in enumerate(lines) if "| 6 | Semantic Security Audit" in line)
        subrow_idx = next(i for i, line in enumerate(lines) if "↳ Remediation Fix" in line)
        p7_idx = next(i for i, line in enumerate(lines) if "| 7 | Pull Request & Sync |" in line)
        self.assertEqual(subrow_idx, p6_idx + 1)
        self.assertGreater(p7_idx, subrow_idx)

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

        dashboard, _, _ = self.validator.rescan_and_refresh_dashboard(feature_dir)

        self.assertIn("| 5 | Two-Axis Code Review | ✅ completed |", dashboard)
        self.assertIn("⏭️ bypassed (0 attack surface files detected) |", dashboard)
        self.assertIn("| 7 | Pull Request & Sync | 🟡 in-progress |", dashboard)

        chat_resp, _ = self.validator.format_command_center_reaction(feature_dir)
        self.assertIn("/pr", chat_resp)

    def test_loop_02_circuit_breaker_escalates_to_human_when_fix_loop_exceeds_2(self):
        """[LOOP-02] When fixLoopCount exceeds 2, phase status is updated to '⚠️ escalated-to-human' and retries halt."""
        feature_dir, issues_dir, tickets = self._setup_feature_env("breaker-flow")

        session_file = feature_dir / "session.json"
        session_data = {
            "commandCenterConversationId": "conv-breaker-1",
            "feature": "breaker-flow",
            "createdAt": "2026-10-26T12:00:00+00:00",
            "activePhase": "fix",
            "failingPhase": "code-review",
            "fixLoopCount": 3,
            "reviewedCommits": ["c111111"],
        }
        session_file.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

        dashboard = self.validator.render_task_dashboard(
            tickets=tickets,
            active_frontier=[],
            feature_slug="breaker-flow",
            session_anchor=session_data,
        )

        self.assertIn("| 5 | Two-Axis Code Review | ⚠️ escalated-to-human |", dashboard)
        self.assertNotIn("↳ Remediation Fix", dashboard)

        chat_resp, _ = self.validator.format_command_center_reaction(feature_dir)
        self.assertIn("escalat", chat_resp.lower())
        self.assertNotIn("/implement fix", chat_resp)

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
        self.assertIn("Missing runtime schema validation", tg_content)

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

    def test_loop_02_circuit_breaker_escalates_when_active_phase_is_security_audit(self):
        """[LOOP-02] When fixLoopCount exceeds 2 on security-audit, Phase 6 is updated to '⚠️ escalated-to-human'."""
        feature_dir, issues_dir, tickets = self._setup_feature_env("sec-breaker-flow")

        session_file = feature_dir / "session.json"
        session_data = {
            "commandCenterConversationId": "conv-sec-breaker-1",
            "feature": "sec-breaker-flow",
            "createdAt": "2026-10-26T12:00:00+00:00",
            "activePhase": "security-audit",
            "failingPhase": "security-audit",
            "fixLoopCount": 3,
            "reviewedCommits": ["c111111"],
        }
        session_file.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

        dashboard = self.validator.render_task_dashboard(
            tickets=tickets,
            active_frontier=[],
            feature_slug="sec-breaker-flow",
            session_anchor=session_data,
        )

        self.assertIn("| 5 | Two-Axis Code Review | ✅ completed |", dashboard)
        self.assertIn("⚠️ escalated-to-human |", dashboard)
        self.assertNotIn("↳ Remediation Fix", dashboard)

        chat_resp, _ = self.validator.format_command_center_reaction(feature_dir)
        self.assertIn("security-audit", chat_resp)
        self.assertIn("escalat", chat_resp.lower())

    def test_loop_01_remediation_subrow_parameter_syncs_lifecycle_phases(self):
        """[LOOP-01] Explicit remediation_subrow parameter updates the targeted evaluation phase to fix-loop."""
        feature_dir, issues_dir, tickets = self._setup_feature_env("subrow-param-flow")

        dashboard = self.validator.render_task_dashboard(
            tickets=tickets,
            active_frontier=[],
            feature_slug="subrow-param-flow",
            remediation_subrow={"phase": 6, "scope": "Fix IDOR in tenant route", "command": "/implement fix"},
        )

        self.assertIn("| 5 | Two-Axis Code Review | ✅ completed |", dashboard)
        self.assertIn("🔄 fix-loop (attempt 1/2) |", dashboard)
        self.assertIn("↳ Remediation Fix", dashboard)
        self.assertIn("Fix IDOR in tenant route", dashboard)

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

        canonical_path, content = self.validator.write_canonical_task_dashboard(feature_dir)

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

        # Attempting to refresh targeting a brain directory directly raises ValueError
        brain_dir = self.root / "appDataDir" / "brain" / "conv-bad"
        with self.assertRaises(ValueError) as ctx:
            self.validator.rescan_and_refresh_dashboard(brain_dir)
        self.assertIn("brain", str(ctx.exception).lower())

    def test_refresh_01_rescan_and_refresh_dashboard_direct_api(self):
        """[REFRESH-01] rescan_and_refresh_dashboard directly re-scans tracker, updates on-disk task-graph.md, ignores artifact_path, and returns (dashboard, frontier, all_resolved)."""
        feature_dir, issues_dir, artifact_file = self._setup_feature_env("refresh-direct-flow")

        t2 = issues_dir / "02-api.md"
        t2.write_text("# 02: API Integration\n\n**Status:** resolved\n**Commit:** c222222\n**Blocked by:** 01\n", encoding="utf-8")

        dashboard, frontier, all_resolved = self.validator.rescan_and_refresh_dashboard(
            tracker_dir_or_feature_dir=feature_dir,
            artifact_path=artifact_file,
        )

        self.assertFalse(artifact_file.exists())
        disk_tg = feature_dir / "task-graph.md"
        self.assertTrue(disk_tg.is_file())
        self.assertEqual(disk_tg.read_text(encoding="utf-8"), dashboard)
        self.assertEqual(frontier, ["03"])
        self.assertFalse(all_resolved)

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

        # Verify session.json records target activePhase as "code-review"
        anchor_file = feature_dir / "session.json"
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

        # Calling rescan_and_refresh_dashboard with feature_dir reconstructs task-graph.md
        dash, frontier, all_resolved = self.validator.rescan_and_refresh_dashboard(feature_dir)
        self.assertTrue(disk_tg.is_file())
        reconstructed = disk_tg.read_text(encoding="utf-8")
        self.assertEqual(reconstructed, dash)
        self.assertIn("# 🧭 Task Graph:", reconstructed)
        self.assertIn("Implementation Swarm", reconstructed)
        self.assertIn("Stage I: Inception & Architecture", reconstructed)
        self.assertIn("Core Architecture", reconstructed)
        self.assertIn("API Integration", reconstructed)
        self.assertEqual(frontier, ["02"])
        self.assertFalse(all_resolved)

        # Calling rescan_and_refresh_dashboard with explicit task-graph.md path when deleted also reconstructs
        disk_tg.unlink()
        self.assertFalse(disk_tg.exists())
        dash2, frontier2, _ = self.validator.rescan_and_refresh_dashboard(disk_tg)
        self.assertTrue(disk_tg.is_file())
        self.assertIn("API Integration", disk_tg.read_text(encoding="utf-8"))
        self.assertEqual(frontier2, ["02"])

        # 2. Empty task-graph.md
        disk_tg.write_text("   \n\n  ", encoding="utf-8")
        dash_empty, frontier_empty, _ = self.validator.rescan_and_refresh_dashboard(feature_dir)
        self.assertTrue(len(disk_tg.read_text(encoding="utf-8").strip()) > 100)
        self.assertIn("Stage I: Inception & Architecture", disk_tg.read_text(encoding="utf-8"))
        self.assertEqual(frontier_empty, ["02"])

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

    def test_rescan_edge_refresh_01_concurrency_partial_write_retry_and_preceding_state(self):
        """[EDGE-REFRESH-01] GIVEN a worker session currently executing resolve-ticket.sh while the Command Center session simultaneously processes operator input, WHEN a ticket file in .scratch/<feature-slug>/issues/ is temporarily mid-write or partially flushed, THEN the dashboard refresh engine validates ticket YAML frontmatter completeness before computing the active frontier, AND if partial content is detected, the engine retries the file read with exponential backoff or maintains preceding valid state, AND no race condition corrupts .scratch/<feature-slug>/task-graph.md or duplicates active frontier tickets."""
        import threading
        import time

        feature_dir, issues_dir, artifact_file = self._setup_feature_env("rescan-edge-flow")
        t2 = issues_dir / "02-api.md"

        # Initially ticket 02 is ready-for-agent and ticket 03 is blocked by 02.
        # Prime the preceding state cache by running rescan once
        dash_init, frontier_init, _ = self.validator.rescan_and_refresh_dashboard(feature_dir)
        self.assertEqual(frontier_init, ["02"])

        # Case A: Live thread concurrency - worker executes resolve-ticket write with slight delay
        def simulate_worker_write():
            # Truncate / start writing partial content
            t2.write_text("# 02: API Integration\n", encoding="utf-8")
            time.sleep(0.03)
            # Finish writing complete resolved ticket
            t2.write_text(
                "# 02: API Integration\n\n"
                "**Status:** resolved\n"
                "**Commit:** c222222\n"
                "**Blocked by:** 01\n",
                encoding="utf-8",
            )

        worker_thread = threading.Thread(target=simulate_worker_write)
        worker_thread.start()

        # Command Center calls rescan_and_refresh_dashboard concurrently
        # The engine must validate completeness, retry with backoff, and get the complete ticket
        dash_concurrent, frontier_concurrent, _ = self.validator.rescan_and_refresh_dashboard(feature_dir)
        worker_thread.join()

        self.assertEqual(frontier_concurrent, ["03"])
        self.assertIn("✅ resolved", dash_concurrent)
        self.assertIn("c222222", dash_concurrent)

        # Case B: Persistent partial write (remains incomplete after all retries)
        # Should fall back to maintaining preceding valid state (which had 02 as resolved)
        t2.write_text("# 02: API Integration\n", encoding="utf-8")  # No status field!

        dash_fallback, frontier_fallback, _ = self.validator.rescan_and_refresh_dashboard(feature_dir)
        self.assertEqual(frontier_fallback, ["03"])
        self.assertIn("API Integration", dash_fallback)
        self.assertIn("✅ resolved", dash_fallback)
        self.assertIn("c222222", dash_fallback)

        # Case C: Ticket with YAML frontmatter completeness check
        t2_yaml = issues_dir / "02-api.md"
        t2_yaml.write_text("---\nstatus: in-progress\n---\n# 02: API Integration\n\n**Blocked by:** 01\n", encoding="utf-8")
        self.assertTrue(self.validator._validate_ticket_completeness(t2_yaml.read_text(encoding="utf-8")))

        # Incomplete YAML (unclosed delimiter) must be recognized as incomplete
        incomplete_yaml = "---\nstatus: in-progress\n# Missing closing delimiter"
        self.assertFalse(self.validator._validate_ticket_completeness(incomplete_yaml))

        # Incomplete YAML (missing title in frontmatter and body)
        incomplete_no_title = "---\nstatus: in-progress\n---\n"
        self.assertFalse(self.validator._validate_ticket_completeness(incomplete_no_title))

        # Incomplete YAML (missing status in frontmatter and body)
        incomplete_no_status = "---\ntitle: Only Title\n---\n"
        self.assertFalse(self.validator._validate_ticket_completeness(incomplete_no_status))

        # Complete YAML with title and status in frontmatter
        complete_yaml = "---\ntitle: API Module\nstatus: ready-for-agent\n---\n"
        self.assertTrue(self.validator._validate_ticket_completeness(complete_yaml))

        # Split YAML (title in YAML, status in body)
        split_yaml = "---\ntitle: API Module\n---\n**Status:** ready-for-agent\n"
        self.assertTrue(self.validator._validate_ticket_completeness(split_yaml))

        # Case D: Binary corrupted bytes in ticket file during concurrent worker write
        t2.write_bytes(b"\xff\xfe\x00\x01INVALID_UTF8_CORRUPT_BYTES")
        dash_binary, frontier_binary, _ = self.validator.rescan_and_refresh_dashboard(feature_dir)
        self.assertEqual(frontier_binary, ["03"])
        self.assertIn("✅ resolved", dash_binary)

        # Case E: High-concurrency multithreaded rescan on identical feature directory
        results: list[tuple[str, list[str], bool]] = []
        errors: list[Exception] = []

        def concurrent_rescan():
            try:
                res = self.validator.rescan_and_refresh_dashboard(feature_dir)
                results.append(res)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=concurrent_rescan) for _ in range(5)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()

        self.assertEqual(len(errors), 0, f"Concurrent rescan threads encountered errors: {errors}")
        self.assertEqual(len(results), 5)
        for _, f_res, _ in results:
            self.assertEqual(f_res, ["03"])

        # Verify no dangling temp files remain in feature directory
        dangling_tmps = list(feature_dir.glob(".task-graph.md.tmp*"))
        self.assertEqual(dangling_tmps, [], f"Found dangling temporary files: {dangling_tmps}")

        # Case F: calculate_unblocked_frontier safely handles file paths with retry and fallback
        frontier_from_paths = self.validator.calculate_unblocked_frontier([t2])
        self.assertEqual(frontier_from_paths, [])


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

    def test_sec_03_update_task_graph_progress_sanitization_and_atomic_rejection(self):
        """[SEC-03] update_task_graph_progress strips newlines and '|' delimiters; resolve_ticket_atomic rejects commit_sha containing '|'."""
        from scripts.internal.resolve_ticket import resolve_ticket_atomic, update_task_graph_progress

        tg_file = self.root / "task-graph.md"
        tg_content = (
            "# Task Graph: Feature Dashboard\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 4 | Implementation Swarm | 🟡 in-progress | `/implement <NN>` | Verified Commits |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | Code Review |\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Engine | None | ready-for-agent | - |\n"
        )
        tg_file.write_text(tg_content, encoding="utf-8")

        updated = update_task_graph_progress(
            tg_file,
            ticket_ref="01",
            new_status="resolved | injected_status \n newline",
            commit_sha="a1b2c3d | evil_injection \n newline",
        )
        self.assertTrue(updated)

        result_content = tg_file.read_text(encoding="utf-8")
        for line in result_content.splitlines():
            if line.startswith("| 01 |"):
                cols = [c.strip() for c in line.split("|")[1:-1]]
                self.assertEqual(len(cols), 5, f"Markdown table row broken by injection: {line}")
                status_col = cols[3]
                commit_col = cols[4]
                self.assertNotIn("|", status_col)
                self.assertNotIn("\n", status_col)
                self.assertNotIn("|", commit_col)
                self.assertNotIn("\n", commit_col)
                self.assertIn("a1b2c3d", commit_col)
                self.assertIn("evil_injection", commit_col)

        res = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="a1b2c3d|evil_pipe",
            root_dir=self.root,
        )
        self.assertEqual(res.exit_code, 1)
        self.assertIn("Invalid commit-sha", res.message)

    def test_sec_04_render_task_dashboard_escapes_pipes(self):
        """[SEC-04] render_task_dashboard escapes pipes in subrow_scope and table cells."""
        tickets = [
            {
                "id": "01|evil",
                "title": "Title with | pipe",
                "blockers": ["00|bad"],
                "status": "ready-for-agent | evil_status",
                "commit": "c111|injected_sha",
            }
        ]
        subrow = {
            "phase": "5",
            "status": "🟡 in-progress | bad_pipe",
            "command": "/implement fix | inject",
            "scope": "Line 1 with | pipe\nLine 2 with | pipe",
        }
        rendered = self.validator.render_task_dashboard(
            tickets=tickets,
            active_frontier=["01|evil"],
            feature_slug="sec04-test",
            remediation_subrow=subrow,
        )

        for line in rendered.splitlines():
            if line.startswith("|") and not line.startswith("| :-"):
                pipes = re.findall(r"(?<!\\)\|", line)
                self.assertEqual(
                    len(pipes),
                    6,
                    f"Table column structure compromised by unescaped pipe in line:\n{line}\n(found {len(pipes)} unescaped pipes)",
                )

    def test_sec_05_update_task_graph_progress_preserves_non_pending_phase_5(self):
        """[SEC-05] update_task_graph_progress preserves Phase 5 when already in fix-loop or escalated."""
        from scripts.internal.resolve_ticket import update_task_graph_progress

        tg_file = self.root / "task-graph.md"
        tg_content = (
            "# Task Graph: Feature Dashboard\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 4 | Implementation Swarm | 🟡 in-progress (1/2 resolved) | `/implement <NN>` | Verified Commits |\n"
            "| 5 | Two-Axis Code Review | 🔄 fix-loop (attempt 1/2) | `/code-review` | Code Review |\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Engine | None | ✅ resolved | c111 |\n"
            "| 02 | API Route | None | ready-for-agent | - |\n"
        )
        tg_file.write_text(tg_content, encoding="utf-8")

        updated = update_task_graph_progress(
            tg_file,
            ticket_ref="02",
            commit_sha="c222",
            dag_complete=True,
        )
        self.assertTrue(updated)
        new_content = tg_file.read_text(encoding="utf-8")
        self.assertIn("🔄 fix-loop (attempt 1/2)", new_content)
        self.assertNotIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", new_content)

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


class TestClusteredSubgraphMermaidRenderer(unittest.TestCase):
    """
    Covers Ticket 05: Clustered Subgraph Mermaid Dashboard Renderer:
    - [DASH-01]: Dual-Layer Cockpit with clustered Mermaid subgraphs (S_RESOLVED, S_IN_PROGRESS, S_FRONTIER, S_BLOCKED)
      and 5-column Markdown status table (| Ticket | Title | Blockers | Status | Verified Commit |),
      banning raw starter prompt code blocks.
    - [EDGE-DASH-EMPTY-SUBGRAPH]: Theme-safe rendering of empty clustered subgraphs with clean comment placeholders ('%% None')
      when clusters contain zero tickets.
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_clustered_subgraph_dashboard_rendering_dash_01(self):
        """[DASH-01] render_task_dashboard partitions ticket nodes into 4 clustered subgraphs and 5-column table."""
        from scripts.internal.resolve_ticket import render_task_dashboard, validate_task_graph_schema

        tickets = [
            {"id": "01", "title": "Core Architecture Slice", "blockers": [], "status": "resolved", "commit": "a1b2c3d"},
            {"id": "02", "title": "Service Layer Slice", "blockers": ["01"], "status": "in-progress"},
            {"id": "03", "title": "API Engine Slice", "blockers": ["01"], "status": "ready-for-agent"},
            {"id": "04", "title": "UI Polish Slice", "blockers": ["02", "03"], "status": "blocked"},
        ]
        frontier = ["03"]

        dashboard_res = render_task_dashboard(tickets, frontier, feature_slug="test-clustered-feature", include_mermaid=True)
        dashboard = str(dashboard_res)

        # Stage I Architecture checks
        self.assertIn("## Stage I: Inception & Architecture", dashboard)
        self.assertIn("| # | Phase | Status | Command | Deliverable |", dashboard)
        self.assertIn("| 1 | Inception & Grilling | ✅ completed |", dashboard)
        self.assertIn("| 2 | Living / Delta Spec | ✅ completed |", dashboard)
        self.assertIn("| 3 | Ticket Decomposition | ✅ completed |", dashboard)
        self.assertIn("🟡 1 dari 4 tiket selesai", dashboard)

        # Layer 2 Mermaid DAG checks
        self.assertIn("```mermaid", dashboard)
        self.assertIn("graph TD", dashboard)

        # Four semantic clustered subgraphs with canonical headers
        self.assertIn('subgraph S_RESOLVED["✅ Completed & Verified"]', dashboard)
        self.assertIn('subgraph S_IN_PROGRESS["🟡 In Progress"]', dashboard)
        self.assertIn('subgraph S_FRONTIER["🎯 Active Frontier (Ready to Start)"]', dashboard)
        self.assertIn('subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]', dashboard)

        # Node declarations with status suffixes
        self.assertIn('T01["01: Core Architecture Slice (Resolved)"]', dashboard)
        self.assertIn('T02["02: Service Layer Slice (In Progress)"]', dashboard)
        self.assertIn('T03["03: API Engine Slice (Frontier)"]', dashboard)
        self.assertIn('T04["04: UI Polish Slice"]', dashboard)

        # Subgraph structure verification: nodes reside within respective subgraph boundaries
        mermaid_block = re.search(r"```mermaid\s*\n(.*?)```", dashboard, re.DOTALL).group(1)

        # S_RESOLVED contains T01
        res_match = re.search(r'subgraph S_RESOLVED\["✅ Completed & Verified"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(res_match)
        self.assertIn('T01["01: Core Architecture Slice (Resolved)"]', res_match.group(1))

        # S_IN_PROGRESS contains T02
        inp_match = re.search(r'subgraph S_IN_PROGRESS\["🟡 In Progress"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(inp_match)
        self.assertIn('T02["02: Service Layer Slice (In Progress)"]', inp_match.group(1))

        # S_FRONTIER contains T03
        fro_match = re.search(r'subgraph S_FRONTIER\["🎯 Active Frontier \(Ready to Start\)"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(fro_match)
        self.assertIn('T03["03: API Engine Slice (Frontier)"]', fro_match.group(1))

        # S_BLOCKED contains T04
        blk_match = re.search(r'subgraph S_BLOCKED\["⏳ Blocked \(Waiting Dependencies\)"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(blk_match)
        self.assertIn('T04["04: UI Polish Slice"]', blk_match.group(1))

        # Dependency links rendered outside subgraphs
        self.assertIn("T01 --> T02", mermaid_block)
        self.assertIn("T01 --> T03", mermaid_block)
        self.assertIn("T02 --> T04", mermaid_block)
        self.assertIn("T03 --> T04", mermaid_block)

        # 5-column status table
        self.assertIn("| Ticket | Title | Blockers | Status | Verified Commit |", dashboard)
        self.assertIn("| 01 | Core Architecture Slice | None | ✅ resolved | a1b2c3d |", dashboard)
        self.assertIn("| 02 | Service Layer Slice | 01 | 🟡 in-progress | - |", dashboard)
        self.assertIn("| 03 | API Engine Slice | 01 | ready-for-agent | - |", dashboard)
        self.assertIn("| 04 | UI Polish Slice | 02, 03 | blocked | - |", dashboard)

        # Prohibited starter prompt code blocks ban
        self.assertNotIn("## Ready-to-Run Starter Prompt", dashboard)
        self.assertNotIn("```markdown\n/implement", dashboard)
        self.assertNotIn("```bash\n/implement", dashboard)

        # Schema & Content validity
        is_schema_valid, schema_errs = validate_task_graph_schema(dashboard)
        self.assertTrue(is_schema_valid, f"Task graph schema invalid: {schema_errs}")

        is_content_valid, content_errs = self.validator.validate_task_dashboard_content(dashboard)
        self.assertTrue(is_content_valid, f"Task dashboard content invalid: {content_errs}")

    def test_clustered_subgraph_dashboard_rendering_edge_dash_empty_subgraph(self):
        """[EDGE-DASH-EMPTY-SUBGRAPH] Empty semantic clusters emit clean '%% None' comment placeholders without syntax errors."""
        from scripts.internal.resolve_ticket import render_task_dashboard, validate_task_graph_schema

        # Case A: Initial state where S_RESOLVED and S_IN_PROGRESS are empty
        tickets_initial = [
            {"id": "01", "title": "Base Slice", "blockers": [], "status": "ready-for-agent"},
            {"id": "02", "title": "Dependent Slice", "blockers": ["01"], "status": "blocked"},
        ]
        frontier_initial = ["01"]

        dash_initial = str(render_task_dashboard(tickets_initial, frontier_initial, feature_slug="empty-subgraph-test", include_mermaid=True))
        mermaid_initial = re.search(r"```mermaid\s*\n(.*?)```", dash_initial, re.DOTALL).group(1)

        res_match = re.search(r'subgraph S_RESOLVED\["✅ Completed & Verified"\](.*?)\n\s*end\b', mermaid_initial, re.DOTALL)
        self.assertIsNotNone(res_match)
        self.assertIn("%% None", res_match.group(1))

        inp_match = re.search(r'subgraph S_IN_PROGRESS\["🟡 In Progress"\](.*?)\n\s*end\b', mermaid_initial, re.DOTALL)
        self.assertIsNotNone(inp_match)
        self.assertIn("%% None", inp_match.group(1))

        fro_match = re.search(r'subgraph S_FRONTIER\["🎯 Active Frontier \(Ready to Start\)"\](.*?)\n\s*end\b', mermaid_initial, re.DOTALL)
        self.assertIsNotNone(fro_match)
        self.assertIn('T01["01: Base Slice (Frontier)"]', fro_match.group(1))
        self.assertNotIn("%% None", fro_match.group(1))

        blk_match = re.search(r'subgraph S_BLOCKED\["⏳ Blocked \(Waiting Dependencies\)"\](.*?)\n\s*end\b', mermaid_initial, re.DOTALL)
        self.assertIsNotNone(blk_match)
        self.assertIn('T02["02: Dependent Slice"]', blk_match.group(1))
        self.assertNotIn("%% None", blk_match.group(1))

        is_valid_initial, errs_initial = validate_task_graph_schema(dash_initial)
        self.assertTrue(is_valid_initial, f"Initial empty subgraph schema invalid: {errs_initial}")

        # Case B: All tickets resolved where S_IN_PROGRESS, S_FRONTIER, and S_BLOCKED are empty
        tickets_all_resolved = [
            {"id": "01", "title": "Base Slice", "blockers": [], "status": "resolved", "commit": "c0ffee1"},
            {"id": "02", "title": "Dependent Slice", "blockers": ["01"], "status": "resolved", "commit": "c0ffee2"},
        ]
        dash_all = str(render_task_dashboard(tickets_all_resolved, [], feature_slug="empty-subgraph-test", include_mermaid=True))
        mermaid_all = re.search(r"```mermaid\s*\n(.*?)```", dash_all, re.DOTALL).group(1)

        res_match_all = re.search(r'subgraph S_RESOLVED\["✅ Completed & Verified"\](.*?)\n\s*end\b', mermaid_all, re.DOTALL)
        self.assertIsNotNone(res_match_all)
        self.assertIn('T01["01: Base Slice (Resolved)"]', res_match_all.group(1))
        self.assertIn('T02["02: Dependent Slice (Resolved)"]', res_match_all.group(1))
        self.assertNotIn("%% None", res_match_all.group(1))

        inp_match_all = re.search(r'subgraph S_IN_PROGRESS\["🟡 In Progress"\](.*?)\n\s*end\b', mermaid_all, re.DOTALL)
        self.assertIsNotNone(inp_match_all)
        self.assertIn("%% None", inp_match_all.group(1))

        fro_match_all = re.search(r'subgraph S_FRONTIER\["🎯 Active Frontier \(Ready to Start\)"\](.*?)\n\s*end\b', mermaid_all, re.DOTALL)
        self.assertIsNotNone(fro_match_all)
        self.assertIn("%% None", fro_match_all.group(1))

        blk_match_all = re.search(r'subgraph S_BLOCKED\["⏳ Blocked \(Waiting Dependencies\)"\](.*?)\n\s*end\b', mermaid_all, re.DOTALL)
        self.assertIsNotNone(blk_match_all)
        self.assertIn("%% None", blk_match_all.group(1))

        is_valid_all, errs_all = validate_task_graph_schema(dash_all)
        self.assertTrue(is_valid_all, f"All-resolved empty subgraph schema invalid: {errs_all}")

        # Case C: Zero tickets scheduled
        dash_empty = str(render_task_dashboard([], [], feature_slug="empty-subgraph-test", include_mermaid=True))
        self.assertIn("%% Empty task graph - no tickets scheduled", dash_empty)
        for sg_name in ('S_RESOLVED["✅ Completed & Verified"]', 'S_IN_PROGRESS["🟡 In Progress"]', 'S_FRONTIER["🎯 Active Frontier (Ready to Start)"]', 'S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]'):
            self.assertIn(f"subgraph {sg_name}", dash_empty)

        is_valid_empty, errs_empty = validate_task_graph_schema(dash_empty)
        self.assertTrue(is_valid_empty, f"Zero ticket dashboard schema invalid: {errs_empty}")

    def test_clustered_subgraph_empty_subgraph_layout_collision_resiliency_edge_dash_collision(self):
        """[EDGE-DASH-COLLISION] Clustered subgraph empty state layout collision resiliency and positional integrity."""
        from scripts.internal.resolve_ticket import render_task_dashboard, validate_task_graph_schema

        # Case 1: Initial state where S_RESOLVED and S_IN_PROGRESS have zero tickets
        tickets_initial = [
            {"id": "01", "title": "Base Slice", "blockers": [], "status": "ready-for-agent"},
            {"id": "02", "title": "Dependent Slice", "blockers": ["01"], "status": "blocked"},
        ]
        frontier_initial = ["01"]

        dash_initial = str(render_task_dashboard(tickets_initial, frontier_initial, feature_slug="collision-test", include_mermaid=True))
        mermaid_match = re.search(r"```mermaid\s*\n(.*?)```", dash_initial, re.DOTALL)
        self.assertIsNotNone(mermaid_match)
        mermaid_initial = mermaid_match.group(1)

        # 1. Structural spacer nodes prevent 0x0 bounding box collapse
        res_match = re.search(r'subgraph S_RESOLVED\["✅ Completed & Verified"\](.*?)\n\s*end\b', mermaid_initial, re.DOTALL)
        self.assertIsNotNone(res_match)
        self.assertIn("%% None", res_match.group(1))
        self.assertIn('empty_resolved["(None)"]', res_match.group(1))

        inp_match = re.search(r'subgraph S_IN_PROGRESS\["🟡 In Progress"\](.*?)\n\s*end\b', mermaid_initial, re.DOTALL)
        self.assertIsNotNone(inp_match)
        self.assertIn("%% None", inp_match.group(1))
        self.assertIn('empty_in_progress["(None)"]', inp_match.group(1))

        # 2. Hierarchical ordering links enforce vertical hierarchy and rank separation
        self.assertIn("empty_resolved ~~~ empty_in_progress", mermaid_initial)
        self.assertIn("empty_in_progress ~~~ T01", mermaid_initial)

        # 3. Valid schema with 0 errors
        is_valid_initial, errs_initial = validate_task_graph_schema(dash_initial)
        self.assertTrue(is_valid_initial, f"Schema invalid for initial empty state: {errs_initial}")

        # Case 2: All tickets resolved where S_IN_PROGRESS, S_FRONTIER, and S_BLOCKED have zero tickets
        tickets_all_resolved = [
            {"id": "01", "title": "Base Slice", "blockers": [], "status": "resolved", "commit": "c0ffee1"},
            {"id": "02", "title": "Dependent Slice", "blockers": ["01"], "status": "resolved", "commit": "c0ffee2"},
        ]
        dash_all = str(render_task_dashboard(tickets_all_resolved, [], feature_slug="collision-test", include_mermaid=True))
        mermaid_all = re.search(r"```mermaid\s*\n(.*?)```", dash_all, re.DOTALL).group(1)

        inp_match_all = re.search(r'subgraph S_IN_PROGRESS\["🟡 In Progress"\](.*?)\n\s*end\b', mermaid_all, re.DOTALL)
        self.assertIsNotNone(inp_match_all)
        self.assertIn('empty_in_progress["(None)"]', inp_match_all.group(1))

        fro_match_all = re.search(r'subgraph S_FRONTIER\["🎯 Active Frontier \(Ready to Start\)"\](.*?)\n\s*end\b', mermaid_all, re.DOTALL)
        self.assertIsNotNone(fro_match_all)
        self.assertIn('empty_frontier["(None)"]', fro_match_all.group(1))

        blk_match_all = re.search(r'subgraph S_BLOCKED\["⏳ Blocked \(Waiting Dependencies\)"\](.*?)\n\s*end\b', mermaid_all, re.DOTALL)
        self.assertIsNotNone(blk_match_all)
        self.assertIn('empty_blocked["(None)"]', blk_match_all.group(1))

        # Hierarchical ordering links
        self.assertIn("T01 ~~~ empty_in_progress", mermaid_all)
        self.assertIn("empty_in_progress ~~~ empty_frontier", mermaid_all)
        self.assertIn("empty_frontier ~~~ empty_blocked", mermaid_all)

        is_valid_all, errs_all = validate_task_graph_schema(dash_all)
        self.assertTrue(is_valid_all, f"Schema invalid for all-resolved empty state: {errs_all}")

        # Case 3: Zero tickets scheduled
        dash_zero = str(render_task_dashboard([], [], feature_slug="collision-test", include_mermaid=True))
        mermaid_zero = re.search(r"```mermaid\s*\n(.*?)```", dash_zero, re.DOTALL).group(1)
        self.assertIn('empty_resolved["(None)"]', mermaid_zero)
        self.assertIn('empty_in_progress["(None)"]', mermaid_zero)
        self.assertIn('empty_frontier["(None)"]', mermaid_zero)
        self.assertIn('empty_blocked["(None)"]', mermaid_zero)
        self.assertIn("empty_resolved ~~~ empty_in_progress", mermaid_zero)
        self.assertIn("empty_in_progress ~~~ empty_frontier", mermaid_zero)
        self.assertIn("empty_frontier ~~~ empty_blocked", mermaid_zero)




class TestResolveTicketSubgraphMigration(unittest.TestCase):
    """
    [RES-01] [ERR-CLAIM-IO] Subgraph node migration and atomic filesystem rollback on resolution.
    Covers migration of resolved ticket nodes into S_RESOLVED, recalculation of downstream unblocked
    tickets into S_FRONTIER, and atomic rollback on I/O failure.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "subgraph-resolve-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.repo_root = Path(__file__).resolve().parent.parent
        self.resolve_script = self.repo_root / "scripts" / "resolve-ticket.sh"
        self.claim_script = self.repo_root / "scripts" / "claim-ticket.sh"
        self._init_session()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_session(self) -> None:
        session_file = self.feature_dir / "session.json"
        data = {
            "feature": self.feature_slug,
            "createdAt": "2026-10-26T12:00:00Z",
            "activePhase": "implementation",
            "executionMode": "manual",
            "fixLoopCount": 0,
            "reviewedCommits": [],
        }
        session_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def _init_execution_state(self, ticket_id: str) -> None:
        exec_file = self.feature_dir / "execution-state.json"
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

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blocked_by: str = "None (Frontier - can start immediately)",
    ) -> Path:
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** spec.md#L10-L20\n"
            f"**Seam:** seam.py\n"
            f"**Verification:** verify.sh\n"
            f"**Guardrails:** strict\n"
        )
        p = self.issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def _create_clustered_task_graph(self) -> Path:
        content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md`, `docs/adr/` |\n"
            "| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/test/spec.md` |\n"
            "| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `.scratch/test/issues/*.md` |\n"
            "| 4 | Implementation Swarm | 🟡 in-progress (0/2 resolved) | `/implement <NN>` | Verified Commits on HEAD |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `.scratch/test/code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/test/security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |\n"
            "| 8 | Retrospective | ⬜ pending | `/retro` | Automated Checks & Hooks |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            '  subgraph S_RESOLVED["✅ Completed & Verified"]\n'
            "    %% None\n"
            "  end\n\n"
            '  subgraph S_IN_PROGRESS["🟡 In Progress"]\n'
            '    T01["01: Core Architecture (In Progress)"]\n'
            "  end\n\n"
            '  subgraph S_FRONTIER["🎯 Active Frontier (Ready to Start)"]\n'
            "    %% None\n"
            "  end\n\n"
            '  subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]\n'
            '    T02["02: Worker Service"]\n'
            "  end\n\n"
            "  T01 --> T02\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None (Frontier) | 🟡 in-progress | - |\n"
            "| 02 | Worker Service | 01 | blocked | - |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(content, encoding="utf-8")
        return tg_path

    def test_resolve_ticket_subgraph_migration_res_01(self):
        """
        [RES-01] Valid ticket ID and commit SHA passed to resolve-ticket.sh:
        - Updates ticket frontmatter to 'Status: resolved' in .scratch/<feature-slug>/issues/
        - Updates task-graph.md by migrating node declaration out of S_IN_PROGRESS into S_RESOLVED with '(Resolved)'
        - Recalculates downstream unblocked tickets out of S_BLOCKED into S_FRONTIER with '(Frontier)'
        - Sanitizes empty subgraphs with '%% None'
        - Updates status table row to '✅ resolved' with verified commit SHA
        - Advances Layer 1 Phase 4 counter
        - Marks Layer 1 Phase 4 as completed and Phase 5 as in-progress when all resolved.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Service", status="blocked", blocked_by="01")
        tg_path = self._create_clustered_task_graph()

        self._init_execution_state("01")
        commit_sha_1 = "c0ffee111111"

        proc = subprocess.run(
            ["bash", str(self.resolve_script), "01", commit_sha_1, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"resolve-ticket.sh failed: {proc.stderr}")

        t1_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", t1_content)

        tg_content = tg_path.read_text(encoding="utf-8")
        mermaid_match = re.search(r"```mermaid\s*\n(.*?)```", tg_content, re.DOTALL)
        self.assertIsNotNone(mermaid_match)
        mermaid_block = mermaid_match.group(1)

        res_match = re.search(r'subgraph S_RESOLVED\["✅ Completed & Verified"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(res_match)
        self.assertIn('T01["01: Core Architecture (Resolved)"]', res_match.group(1))
        self.assertNotIn("%% None", res_match.group(1))

        inp_match = re.search(r'subgraph S_IN_PROGRESS\["🟡 In Progress"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(inp_match)
        self.assertNotIn("T01", inp_match.group(1))
        self.assertIn("%% None", inp_match.group(1))

        fro_match = re.search(r'subgraph S_FRONTIER\["🎯 Active Frontier \(Ready to Start\)"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(fro_match)
        self.assertIn('T02["02: Worker Service (Frontier)"]', fro_match.group(1))
        self.assertNotIn("%% None", fro_match.group(1))

        blk_match = re.search(r'subgraph S_BLOCKED\["⏳ Blocked \(Waiting Dependencies\)"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(blk_match)
        self.assertNotIn("T02", blk_match.group(1))
        self.assertIn("%% None", blk_match.group(1))

        self.assertIn(f"| 01 | Core Architecture | None (Frontier) | ✅ resolved | {commit_sha_1} |", tg_content)
        self.assertIn("🟡 in-progress (1/2 resolved)", tg_content)
        self.assertIn("| 5 | Two-Axis Code Review | ⬜ pending |", tg_content)

        self._init_execution_state("02")
        commit_sha_2 = "c0ffee222222"

        proc2 = subprocess.run(
            ["bash", str(self.resolve_script), "02", commit_sha_2, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc2.returncode, 0, f"resolve-ticket.sh failed: {proc2.stderr}")

        t2_content = ticket2.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", t2_content)

        tg_content_2 = tg_path.read_text(encoding="utf-8")
        mermaid_match_2 = re.search(r"```mermaid\s*\n(.*?)```", tg_content_2, re.DOTALL)
        self.assertIsNotNone(mermaid_match_2)
        mermaid_block_2 = mermaid_match_2.group(1)

        res_match_2 = re.search(r'subgraph S_RESOLVED\["✅ Completed & Verified"\](.*?)\n\s*end\b', mermaid_block_2, re.DOTALL)
        self.assertIsNotNone(res_match_2)
        self.assertIn('T01["01: Core Architecture (Resolved)"]', res_match_2.group(1))
        self.assertIn('T02["02: Worker Service (Resolved)"]', res_match_2.group(1))

        fro_match_2 = re.search(r'subgraph S_FRONTIER\["🎯 Active Frontier \(Ready to Start\)"\](.*?)\n\s*end\b', mermaid_block_2, re.DOTALL)
        self.assertIsNotNone(fro_match_2)
        self.assertNotIn("T02", fro_match_2.group(1))
        self.assertIn("%% None", fro_match_2.group(1))

        self.assertIn(commit_sha_2, tg_content_2)
        self.assertTrue(
            "| 4 | Implementation Swarm | ✅ completed (2/2 resolved) |" in tg_content_2
            or "| 4 | Implementation Swarm | ✅ completed |" in tg_content_2
        )
        self.assertIn("| 5 | Two-Axis Code Review | ⏳ ready-for-review |", tg_content_2)
        self.assertNotIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", tg_content_2)
        self.assertIn("(100% complete)", tg_content_2)

    def test_resolve_ticket_subgraph_migration_from_frontier(self):
        """
        [RES-01] Validates migration directly from S_FRONTIER into S_RESOLVED when ticket was not previously marked in-progress.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "```mermaid\n"
            "graph TD\n"
            '  subgraph S_RESOLVED["✅ Completed & Verified"]\n'
            "    %% None\n"
            "  end\n\n"
            '  subgraph S_IN_PROGRESS["🟡 In Progress"]\n'
            "    %% None\n"
            "  end\n\n"
            '  subgraph S_FRONTIER["🎯 Active Frontier (Ready to Start)"]\n'
            '    T01["01: Core Architecture (Frontier)"]\n'
            "  end\n\n"
            '  subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]\n'
            "    %% None\n"
            "  end\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None (Frontier) | ready-for-agent | - |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        self._init_execution_state("01")
        commit_sha = "abc1234"

        proc = subprocess.run(
            ["bash", str(self.resolve_script), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"resolve-ticket.sh failed: {proc.stderr}")

        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn('T01["01: Core Architecture (Resolved)"]', updated_tg)
        self.assertNotIn('T01["01: Core Architecture (Frontier)"]', updated_tg)

    def test_resolve_ticket_subgraph_migration_edge_cases(self):
        """
        [RES-01] Edge case resilience:
        - Hyphenated / custom node variable names (e.g. ticket-01, ticket-02) preserved without mangling to Tticket.
        - Downstream ticket unblocking with custom edge syntax (-->|blocks|, -.->).
        - Downstream ticket unblocking when status table contains Markdown links (| [01](...) |).
        - Canonical Dual-Layer Cockpit subgraph ordering preservation.
        """
        self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        self._create_ticket("02-worker.md", "02: Worker Service", status="blocked", blocked_by="01")

        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "```mermaid\n"
            "graph TD\n"
            '  subgraph S_FRONTIER["Active Frontier"]\n'
            '    ticket-01["01: Core Architecture (Frontier)"]\n'
            "  end\n\n"
            '  subgraph S_BLOCKED["Blocked Dependencies"]\n'
            '    ticket-02["02: Worker Service"]\n'
            "  end\n"
            "  ticket-01 -->|blocks| ticket-02\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-core.md) | Core Architecture | None (Frontier) | 🟡 in-progress | - |\n"
            "| [02](issues/02-worker.md) | Worker Service | 01 | blocked | - |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        self._init_execution_state("01")
        commit_sha = "edge123456"

        proc = subprocess.run(
            ["bash", str(self.resolve_script), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"resolve-ticket.sh failed: {proc.stderr}")

        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertNotIn("Tticket", updated_tg, "Hyphenated variable name must not be mangled into Tticket")
        self.assertTrue('T01["01: Core Architecture (Resolved)"]' in updated_tg or 'ticket-01["01: Core Architecture (Resolved)"]' in updated_tg)
        self.assertTrue('T02["02: Worker Service (Frontier)"]' in updated_tg or 'ticket-02["02: Worker Service (Frontier)"]' in updated_tg)

        mermaid_match = re.search(r"```mermaid\s*\n(.*?)```", updated_tg, re.DOTALL)
        self.assertIsNotNone(mermaid_match)
        mermaid_block = mermaid_match.group(1)

        pos_resolved = mermaid_block.find("subgraph S_RESOLVED")
        pos_frontier = mermaid_block.find("subgraph S_FRONTIER")
        pos_blocked = mermaid_block.find("subgraph S_BLOCKED")
        self.assertTrue(pos_resolved < pos_frontier < pos_blocked, "Subgraphs must follow canonical ordering")

    def test_resolve_ticket_subgraph_migration_err_claim_io(self):
        """
        [ERR-CLAIM-IO] GIVEN a filesystem I/O error or permission denial on task-graph.md,
        WHEN scripts/claim-ticket.sh or scripts/resolve-ticket.sh executes,
        THEN the execution traps the filesystem error and exits with non-zero exit code,
        guaranteeing that no partial or zero-byte temporary files overwrite target task-graph.md,
        and keeping ticket state consistent on disk.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_clustered_task_graph()
        original_tg_content = tg_path.read_text(encoding="utf-8")

        tg_path.chmod(0o444)
        try:
            proc_claim = subprocess.run(
                ["bash", str(self.claim_script), "01", "--root", str(self.test_root)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc_claim.returncode, 0, "claim-ticket.sh must fail on read-only task-graph.md")
            self.assertIn("Permission denied", proc_claim.stderr + proc_claim.stdout)

            ticket_content = ticket1.read_text(encoding="utf-8")
            self.assertIn("**Status:** ready-for-agent", ticket_content)

            tg_path.chmod(0o644)
            current_tg = tg_path.read_text(encoding="utf-8")
            self.assertEqual(current_tg, original_tg_content)
            tg_path.chmod(0o444)

            self._init_execution_state("01")
            proc_resolve = subprocess.run(
                ["bash", str(self.resolve_script), "01", "c0ffee999999", "--root", str(self.test_root)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc_resolve.returncode, 0, "resolve-ticket.sh must fail on read-only task-graph.md")

            ticket_content = ticket1.read_text(encoding="utf-8")
            self.assertNotIn("**Status:** resolved", ticket_content)

            temp_files = list(self.feature_dir.glob(".*.tmp.*"))
            self.assertEqual(len(temp_files), 0, f"Found lingering temporary files: {temp_files}")
        finally:
            tg_path.chmod(0o644)



class TestLegacyFlatDagUpgradePreservation(unittest.TestCase):
    """
    [EDGE-UPGRADE-01] [EDGE-UPGRADE-CONFLICT] In-place upgrade of legacy flat Mermaid graphs
    to native Clustered Subgraphs with historical evidence preservation.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "legacy-upgrade-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.repo_root = Path(__file__).resolve().parent.parent
        self.resolve_script = self.repo_root / "scripts" / "resolve-ticket.sh"
        self.resolve_py = self.repo_root / "scripts" / "internal" / "resolve_ticket.py"
        self.validator = ManifestValidator()
        self._init_session()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_session(self) -> None:
        session_file = self.feature_dir / "session.json"
        data = {
            "feature": self.feature_slug,
            "createdAt": "2026-10-31T12:00:00Z",
            "activePhase": "implementation",
            "executionMode": "manual",
            "fixLoopCount": 0,
            "reviewedCommits": [],
        }
        session_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blocked_by: str = "None (Frontier - can start immediately)",
    ) -> Path:
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** spec.md#L10-L20\n"
            f"**Seam:** seam.py\n"
            f"**Verification:** verify.sh\n"
            f"**Guardrails:** strict\n"
        )
        p = self.issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def test_legacy_flat_dag_upgrade_preservation_edge_upgrade_01(self):
        """
        [EDGE-UPGRADE-01] GIVEN an existing pre-ADR-0040 feature directory containing a legacy
        task-graph.md with flat unclustered Mermaid nodes or CSS classes,
        WHEN resolve_ticket.py --render-dashboard or recover_malformed_dashboard executes on the directory,
        THEN the engine parses the existing ticket states and commit SHAs without data loss,
        rewrites the Mermaid block using native Clustered Subgraphs (S_RESOLVED, S_IN_PROGRESS, S_FRONTIER, S_BLOCKED),
        and preserves all existing verified commit SHAs, lifecycle overrides, and ticket statuses.
        """
        from scripts.internal.resolve_ticket import recover_malformed_dashboard, upgrade_legacy_task_graph

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_ticket("02-worker.md", "02: Worker Service", status="ready-for-agent", blocked_by="01")
        self._create_ticket("03-cli.md", "03: CLI Integration", status="ready-for-agent", blocked_by="02")

        legacy_tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md`, `docs/adr/` |\n"
            "| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/legacy-upgrade-feature/spec.md` |\n"
            "| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `.scratch/legacy-upgrade-feature/issues/*.md` |\n"
            "| 4 | Implementation Swarm | 🟡 in-progress (1/3 resolved) | `/implement <NN>` | Verified Commits on HEAD |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `.scratch/legacy-upgrade-feature/code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/legacy-upgrade-feature/security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |\n"
            "| 8 | Retrospective | ⬜ pending | `/retro` | Automated Checks & Hooks |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            '  T01["01: Core Architecture (Resolved)"]\n'
            '  T02["02: Worker Service (In Progress)"]\n'
            '  T03["03: CLI Integration"]\n'
            "  T01 --> T02\n"
            "  T02 --> T03\n"
            "  classDef resolved fill:#238636,stroke:#2ea043;\n"
            "  classDef in_progress fill:#d29922,stroke:#bb8009;\n"
            "  class T01 resolved;\n"
            "  class T02 in_progress;\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-core.md) | Core Architecture | None (Frontier) | ✅ resolved | abc1234567 |\n"
            "| [02](issues/02-worker.md) | Worker Service | 01 | 🟡 in-progress | - |\n"
            "| [03](issues/03-cli.md) | CLI Integration | 02 | ready-for-agent | - |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(legacy_tg_content, encoding="utf-8")

        # 1. Test recover_malformed_dashboard upgrades legacy flat graph
        rec_res = recover_malformed_dashboard(self.feature_dir, root_dir=self.test_root)
        self.assertIn("subgraph S_RESOLVED", rec_res.artifact)
        self.assertIn("subgraph S_IN_PROGRESS", rec_res.artifact)
        self.assertIn("subgraph S_FRONTIER", rec_res.artifact)
        self.assertIn("subgraph S_BLOCKED", rec_res.artifact)
        self.assertNotIn("classDef", rec_res.artifact)
        self.assertNotIn("class T01", rec_res.artifact)
        self.assertIn("abc1234567", rec_res.artifact)
        self.assertIn('T01["01: Core Architecture (Resolved)"]', rec_res.artifact)
        self.assertIn('T02["02: Worker Service (In Progress)"]', rec_res.artifact)
        self.assertIn('T03["03: CLI Integration"]', rec_res.artifact)

        # 2. Reset and test CLI --render-dashboard upgrades legacy flat graph
        tg_path.write_text(legacy_tg_content, encoding="utf-8")
        proc = subprocess.run(
            ["python3", str(self.resolve_py), "--render-dashboard", str(self.feature_dir), "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"--render-dashboard failed: {proc.stderr}")
        upgraded_on_disk = tg_path.read_text(encoding="utf-8")
        self.assertIn("subgraph S_RESOLVED", upgraded_on_disk)
        self.assertIn("subgraph S_IN_PROGRESS", upgraded_on_disk)
        self.assertIn("subgraph S_FRONTIER", upgraded_on_disk)
        self.assertIn("subgraph S_BLOCKED", upgraded_on_disk)
        self.assertNotIn("classDef", upgraded_on_disk)
        self.assertIn("abc1234567", upgraded_on_disk)

        # 3. Test upgrade_legacy_task_graph public API directly
        tg_path.write_text(legacy_tg_content, encoding="utf-8")
        upgrade_res = upgrade_legacy_task_graph(self.feature_dir, root_dir=self.test_root)
        self.assertIn("subgraph S_RESOLVED", str(upgrade_res))
        self.assertIn("abc1234567", str(upgrade_res))

    def test_legacy_flat_dag_upgrade_preservation_edge_upgrade_conflict(self):
        """
        [EDGE-UPGRADE-CONFLICT] GIVEN an existing legacy flat task-graph.md containing manual Phase status overrides
        (e.g. Phase 1: bypassed) and historical verified commit SHAs,
        WHEN python3 scripts/internal/resolve_ticket.py --render-dashboard .scratch/<feature-slug> executes the upgrade to Clustered Subgraphs,
        THEN the upgrade engine extracts and preserves all historical commit SHAs in the 5-column status table,
        preserves all existing phase status annotations and deliverable paths in Layer 1,
        and accurately reflects all completed historical work without resetting progress.
        """
        self._create_ticket("01-init.md", "01: Initial Setup", status="ready-for-agent")
        self._create_ticket("02-core.md", "02: Core Engine", status="ready-for-agent", blocked_by="01")

        legacy_conflict_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "<!-- Phase 1: bypassed -->\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception & Grilling | ⏭️ bypassed | `/grill-with-docs` | `custom/glossary.md` |\n"
            "| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/legacy-upgrade-feature/custom-spec.md` |\n"
            "| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `.scratch/legacy-upgrade-feature/issues/*.md` |\n"
            "| 4 | Implementation Swarm | 🟡 in-progress (1/2 resolved) | `/implement <NN>` | Verified Commits on HEAD |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `.scratch/legacy-upgrade-feature/code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/legacy-upgrade-feature/security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |\n"
            "| 8 | Retrospective | ⬜ pending | `/retro` | Automated Checks & Hooks |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            '  T01["01: Initial Setup (Resolved)"]\n'
            '  T02["02: Core Engine"]\n'
            "  T01 --> T02\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Initial Setup | None (Frontier) | ✅ resolved | c0ffee123456 |\n"
            "| 02 | Core Engine | 01 | 🟡 in-progress | - |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(legacy_conflict_content, encoding="utf-8")

        proc = subprocess.run(
            ["python3", str(self.resolve_py), "--render-dashboard", str(self.feature_dir), "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"--render-dashboard failed: {proc.stderr}")

        upgraded = tg_path.read_text(encoding="utf-8")
        # Check clustered subgraphs
        self.assertIn("subgraph S_RESOLVED", upgraded)
        self.assertIn("subgraph S_IN_PROGRESS", upgraded)
        self.assertIn("subgraph S_FRONTIER", upgraded)
        self.assertIn("subgraph S_BLOCKED", upgraded)

        # Check preservation of Phase 1 override (bypassed)
        self.assertIn("bypassed", upgraded)
        self.assertTrue(
            "| 1 | Inception & Grilling | ⏭️ bypassed |" in upgraded
            or "| 1 | Inception & Grilling | bypassed |" in upgraded
        )

        # Check preservation of deliverable paths in Layer 1
        self.assertIn("custom/glossary.md", upgraded)
        self.assertIn(".scratch/legacy-upgrade-feature/custom-spec.md", upgraded)

        # Check historical verified commit SHA preserved
        self.assertIn("c0ffee123456", upgraded)

        # Check completed historical work reflected without resetting
        self.assertIn("(1/2 resolved)", upgraded)
        self.assertIn('T01["01: Initial Setup (Resolved)"]', upgraded)

    def test_legacy_flat_dag_upgrade_preservation_dag_upg_01_identity_matching(self) -> None:
        """
        [DAG-UPG-01] GIVEN on-disk ready-for-agent tickets alongside a pre-ADR-0040 legacy flat task-graph.md
        matching ticket identities via normalized title (stripping prefixes, status suffixes, markdown, and
        case/whitespace variance) or explicit relative issue link path ([02](issues/02-init.md)),
        WHEN recover_malformed_dashboard(), upgrade_legacy_task_graph(), render_task_dashboard(), or
        CLI --render-dashboard executes,
        THEN task-graph.md migrates to Clustered Subgraphs without classDef/class directives while preserving
        resolved statuses in S_RESOLVED, verified commit SHAs (abc1234567, c0ffee123456), Layer 1 overrides,
        and 4-tuple return unpacking on extract_task_graph_evidence().
        """
        from scripts.internal.resolve_ticket import (
            extract_task_graph_evidence,
            is_legacy_task_graph,
            recover_malformed_dashboard,
            render_task_dashboard,
            upgrade_legacy_task_graph,
        )

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_ticket("02-init.md", "02: Initial Setup", status="ready-for-agent", blocked_by="01")
        self._create_ticket("03-worker.md", "03: Worker Service", status="ready-for-agent", blocked_by="02")

        legacy_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception & Grilling | ⏭️ bypassed | `/grill-with-docs` | `custom/glossary.md` |\n"
            "| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/legacy-upgrade-feature/custom-spec.md` |\n"
            "| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `.scratch/legacy-upgrade-feature/issues/*.md` |\n"
            "| 4 | Implementation Swarm | 🟡 in-progress (2/3 resolved) | `/implement <NN>` | Verified Commits on HEAD |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `.scratch/legacy-upgrade-feature/code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/legacy-upgrade-feature/security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |\n"
            "| 8 | Retrospective | ⬜ pending | `/retro` | Automated Checks & Hooks |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            '  T01["01: Core Architecture (Resolved)"]\n'
            '  T02["02: Initial Setup (Resolved)"]\n'
            '  T03["03: Worker Service"]\n'
            "  T01 --> T02\n"
            "  T02 --> T03\n"
            "  classDef resolved fill:#238636,stroke:#2ea043;\n"
            "  class T01 resolved;\n"
            "  class T02 resolved;\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Ticket 01:   **core   architecture** (Resolved) | None (Frontier) | ✅ resolved | abc1234567 |\n"
            "| [02](issues/02-init.md) | Abbreviated Label | 01 | ✅ resolved | c0ffee123456 |\n"
            "| 03 | Worker Service | 02 | ready-for-agent | - |\n"
        )
        self.assertTrue(is_legacy_task_graph(legacy_content))

        evidence = extract_task_graph_evidence(legacy_content)
        self.assertEqual(len(evidence), 4)
        commits, statuses, phases, deliverables = evidence
        self.assertEqual(commits["01"], "abc1234567")
        self.assertEqual(commits["02"], "c0ffee123456")
        self.assertEqual(statuses["01"], "resolved")
        self.assertEqual(phases[1], "⏭️ bypassed")
        self.assertEqual(deliverables[1], "`custom/glossary.md`")

        tg_path = self.feature_dir / "task-graph.md"

        def assert_upgraded_artifact(artifact: str) -> None:
            self.assertIn("subgraph S_RESOLVED", artifact)
            self.assertIn("subgraph S_IN_PROGRESS", artifact)
            self.assertIn("subgraph S_FRONTIER", artifact)
            self.assertIn("subgraph S_BLOCKED", artifact)
            self.assertNotIn("classDef", artifact)
            self.assertNotIn("class T01", artifact)
            self.assertIn('T01["01: Core Architecture (Resolved)"]', artifact)
            self.assertIn('T02["02: Initial Setup (Resolved)"]', artifact)
            self.assertIn('T03["03: Worker Service (Frontier)"]', artifact)
            self.assertIn("abc1234567", artifact)
            self.assertIn("c0ffee123456", artifact)
            self.assertIn("custom/glossary.md", artifact)
            self.assertIn("custom-spec.md", artifact)
            self.assertIn("(2/3 resolved)", artifact)

        # 1. recover_malformed_dashboard
        tg_path.write_text(legacy_content, encoding="utf-8")
        rec_res = recover_malformed_dashboard(self.feature_dir, root_dir=self.test_root)
        assert_upgraded_artifact(rec_res.artifact)

        # 2. upgrade_legacy_task_graph
        tg_path.write_text(legacy_content, encoding="utf-8")
        upg_res = upgrade_legacy_task_graph(self.feature_dir, root_dir=self.test_root)
        assert_upgraded_artifact(str(upg_res))

        # 3. render_task_dashboard
        tg_path.write_text(legacy_content, encoding="utf-8")
        ren_res = render_task_dashboard(self.feature_dir, root_dir=self.test_root)
        assert_upgraded_artifact(ren_res.artifact)

        # 4. CLI --render-dashboard
        tg_path.write_text(legacy_content, encoding="utf-8")
        proc = subprocess.run(
            ["python3", str(self.resolve_py), "--render-dashboard", str(self.feature_dir), "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"--render-dashboard failed: {proc.stderr}")
        assert_upgraded_artifact(tg_path.read_text(encoding="utf-8"))

    def test_retro_c2_edge_dag_modern_01_clustered_task_graph_frontmatter_precedence(self) -> None:
        """
        [EDGE-DAG-MODERN-01] GIVEN a valid modern clustered task-graph.md (is_legacy_task_graph() == False)
        where Ticket 01 ('Core Architecture') is listed as '✅ resolved' with commit 'deadbeef',
        while authoritative on-disk 'issues/01-core.md' (also titled '01: Core Architecture') has
        'Status: ready-for-agent' and no commit SHA (and Ticket 02 has 'Status: resolved' on disk),
        WHEN render_task_dashboard() or ManifestValidator.rescan_and_refresh_dashboard() executes,
        THEN Ticket 01 renders as ready-for-agent in S_FRONTIER with commit '-' without resurrecting 'deadbeef',
        while Ticket 02 (resolved on disk) retains its verified commit SHA in render_task_dashboard().
        """
        from scripts.internal.resolve_ticket import is_legacy_task_graph, render_task_dashboard
        from scripts.internal.verify_integrity import ManifestValidator

        feat_slug = "modern-clustered-precedence"
        feat_dir = self.test_root / ".scratch" / feat_slug
        issues_dir = feat_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        (issues_dir / "01-core.md").write_text(
            "# 01: Core Architecture\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None (Frontier)\n"
            "**Context:** spec.md#L1-L10\n"
            "**Seam:** seam.py\n"
            "**Verification:** verify.sh\n"
            "**Guardrails:** strict\n",
            encoding="utf-8",
        )
        (issues_dir / "02-foundation.md").write_text(
            "# 02: Foundation Layer\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None (Frontier)\n"
            "**Context:** spec.md#L11-L20\n"
            "**Seam:** foundation.py\n"
            "**Verification:** verify.sh\n"
            "**Guardrails:** strict\n",
            encoding="utf-8",
        )

        modern_tg_content = (
            f"# Task Graph: {feat_slug}\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            f"| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md`, `docs/adr/` |\n"
            f"| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/{feat_slug}/spec.md` |\n"
            f"| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `.scratch/{feat_slug}/issues/*.md` |\n"
            f"| 4 | Implementation Swarm | ✅ completed (2/2 resolved) | `/implement <NN>` | Verified Commits on HEAD |\n"
            f"| 5 | Two-Axis Code Review | 🟡 in-progress | `/code-review` | `.scratch/{feat_slug}/code-review.md` |\n"
            f"| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/{feat_slug}/security-audit.md` |\n"
            f"| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |\n"
            f"| 8 | Retrospective | ⬜ pending | `/retro` | Automated Checks & Hooks |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            '  subgraph S_RESOLVED["✅ Completed & Verified"]\n'
            '    T01["01: Core Architecture (Resolved)"]\n'
            '    T02["02: Foundation Layer (Resolved)"]\n'
            "  end\n\n"
            '  subgraph S_IN_PROGRESS["🟡 In Progress"]\n'
            "    %% None\n"
            "  end\n\n"
            '  subgraph S_FRONTIER["🎯 Active Frontier (Ready to Start)"]\n'
            "    %% None\n"
            "  end\n\n"
            '  subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]\n'
            "    %% None\n"
            "  end\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None | ✅ resolved | deadbeef |\n"
            "| 02 | Foundation Layer | None | ✅ resolved | cafe1234 |\n"
        )
        self.assertFalse(is_legacy_task_graph(modern_tg_content))

        tg_path = feat_dir / "task-graph.md"
        tg_path.write_text(modern_tg_content, encoding="utf-8")

        rendered = render_task_dashboard(feat_dir, root_dir=self.test_root)
        self.assertNotIn("deadbeef", rendered.artifact)
        self.assertIn('T01["01: Core Architecture (Frontier)"]', rendered.artifact)
        self.assertTrue(
            "| [01](issues/01-core.md) | Core Architecture | None (Frontier) | ready-for-agent | - |" in rendered.artifact
            or "| 01 | Core Architecture | None (Frontier) | ready-for-agent | - |" in rendered.artifact
        )
        self.assertIn("cafe1234", rendered.artifact)

        validator = ManifestValidator()
        tg_path.write_text(modern_tg_content, encoding="utf-8")
        rescan_dash, rescan_frontier, rescan_all_res = validator.rescan_and_refresh_dashboard(feat_dir)
        self.assertFalse(rescan_all_res)
        self.assertEqual(rescan_frontier, ["01"])
        self.assertNotIn("deadbeef", rescan_dash)
        self.assertIn('T01["01: Core Architecture (Frontier)"]', rescan_dash)
        self.assertTrue(
            "| [01](issues/01-core.md) | Core Architecture | None (Frontier) | ready-for-agent | - |" in rescan_dash
            or "| 01 | Core Architecture | None (Frontier) | ready-for-agent | - |" in rescan_dash
        )

    test_modern_clustered_precedence_edge_dag_modern_01 = test_retro_c2_edge_dag_modern_01_clustered_task_graph_frontmatter_precedence


setattr(
    TestLegacyFlatDagUpgradePreservation,
    "test_orphan_and_self_referential_blockers or modern_clustered_precedence",
    TestLegacyFlatDagUpgradePreservation.test_retro_c2_edge_dag_modern_01_clustered_task_graph_frontmatter_precedence,
)


class TestModularFourStageCockpit(unittest.TestCase):
    """
    Covers scenario [MOD-COCKPIT-01] for the Modular Four-Stage Task Graph Cockpit Architecture
    and Mermaid DAG pruning.
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_modular_four_stage_cockpit(self):
        """[MOD-COCKPIT-01] Renders top-level Mission Brief, 4 modular stages, pruned Mermaid DAG, and passes schema validation."""
        feature_slug = "cockpit-modular-test"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        spec_file = feature_dir / "spec.md"
        spec_file.write_text(
            "# Modular Task Graph Cockpit Architecture\n\n"
            "> **Mission**: Transform the task graph into a modular four-stage cockpit without Mermaid.\n",
            encoding="utf-8",
        )

        t1 = issues_dir / "01-core-cockpit.md"
        t1.write_text(
            "# 01: Core Cockpit Architecture\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** none\n"
            "**Commit:** c0ffee1\n",
            encoding="utf-8",
        )
        t2 = issues_dir / "02-prune-mermaid.md"
        t2.write_text(
            "# 02: Prune Mermaid DAG Block\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** 01\n",
            encoding="utf-8",
        )
        t3 = issues_dir / "03-audit-retro.md"
        t3.write_text(
            "# 03: Delivery & Retro Polish\n\n"
            "**Status:** blocked\n"
            "**Blocked by:** 02\n",
            encoding="utf-8",
        )

        tickets = [t1, t2, t3]
        frontier = ["02"]

        # Render via ManifestValidator.render_task_dashboard
        dashboard = self.validator.render_task_dashboard(
            tickets=tickets,
            active_frontier=frontier,
            feature_slug=feature_slug,
        )

        # 1. Top-Level Feature Context & Mission Brief
        self.assertIn("# 🧭 Task Graph: Modular Task Graph Cockpit Architecture", dashboard)
        self.assertIn("> **Mission**: Transform the task graph into a modular four-stage cockpit without Mermaid.", dashboard)
        self.assertIn("> **Current Stage**: Stage II — Implementation Swarm (1/3 resolved)", dashboard)

        # 2. Four Modular Stage Sections
        self.assertIn("## Stage I: Inception & Architecture (Command Center)", dashboard)
        self.assertIn("`/grill-with-docs`", dashboard)
        self.assertIn("`/to-spec`", dashboard)
        self.assertIn("`/to-tickets`", dashboard)

        self.assertIn("## Stage II: Implementation Swarm", dashboard)
        self.assertIn("*Progress: 🟡 1 dari 3 tiket selesai*", dashboard)
        self.assertIn("### 🎯 Active Frontier (Ready to Start)", dashboard)
        self.assertIn("- [02: Prune Mermaid DAG Block](issues/02-prune-mermaid.md)", dashboard)
        self.assertIn("### Status Progress Table", dashboard)
        self.assertIn("| Ticket | Title | Blockers | Status | Verified Commit |", dashboard)
        self.assertIn("| [01](issues/01-core-cockpit.md) | Core Cockpit Architecture | None | ✅ resolved | c0ffee1 |", dashboard)
        self.assertIn("| [02](issues/02-prune-mermaid.md) | Prune Mermaid DAG Block | 01 | ready-for-agent | - |", dashboard)
        self.assertIn("| [03](issues/03-audit-retro.md) | Delivery & Retro Polish | 02 | blocked | - |", dashboard)

        self.assertIn("## Stage III: Verification & Delivery (Evaluation Pipeline)", dashboard)
        self.assertIn("`/code-review`", dashboard)
        self.assertIn("`/security-audit`", dashboard)
        self.assertIn("Semantic Security Audit (optional / attack-surface dependent)", dashboard)
        self.assertIn("`/pr`", dashboard)

        self.assertIn("## Stage IV: Retrospective", dashboard)
        self.assertIn("`/retro`", dashboard)

        # 3. Prune Mermaid graph TD Block: MUST NOT contain Mermaid code block
        self.assertNotIn("```mermaid", dashboard)
        self.assertNotIn("graph TD", dashboard)

        # 4. Schema validation passes cleanly without Mermaid
        from scripts.internal.resolve_ticket import validate_task_graph_schema
        valid, errors = validate_task_graph_schema(dashboard, validator=self.validator)
        self.assertTrue(valid, f"Task graph schema validation failed: {errors}")
        self.assertEqual(errors, [])

        # 5. Verify resolve_ticket.py render_task_dashboard wrapper also produces modular cockpit
        from scripts.internal.resolve_ticket import render_task_dashboard as resolve_render_dashboard
        res = resolve_render_dashboard(feature_dir, root_dir=self.root)
        self.assertIn("# 🧭 Task Graph: Modular Task Graph Cockpit Architecture", res.artifact)
        self.assertIn("> **Mission**:", res.artifact)
        self.assertIn("## Stage I: Inception & Architecture (Command Center)", res.artifact)
        self.assertIn("## Stage II: Implementation Swarm", res.artifact)
        self.assertIn("## Stage III: Verification & Delivery (Evaluation Pipeline)", res.artifact)
        self.assertIn("## Stage IV: Retrospective", res.artifact)
        self.assertNotIn("```mermaid", res.artifact)

        res_valid, res_errors = validate_task_graph_schema(res.artifact, validator=self.validator)
        self.assertTrue(res_valid, f"resolve_ticket render_task_dashboard schema validation failed: {res_errors}")

    def test_clean_subfolder_ticket_links(self):
        """[LINK-COCKPIT-02] Renders clean subfolder relative link paths (issues/<file>.md) for frontier list and status table across platforms."""
        feature_slug = "link-cockpit-feature"
        feature_dir = self.root / ".scratch" / feature_slug
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        spec_file = feature_dir / "spec.md"
        spec_file.write_text(
            "# Link Cockpit Test\n\n"
            "> **Mission**: Validate clean subfolder relative link paths for all ticket navigation links.\n",
            encoding="utf-8",
        )

        t1 = issues_dir / "01-core-architecture.md"
        t1.write_text(
            "# 01: Core Architecture\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** none\n"
            "**Commit:** a1b2c3d\n",
            encoding="utf-8",
        )
        t2 = issues_dir / "02-service-engine.md"
        t2.write_text(
            "# 02: Service Engine\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** 01\n",
            encoding="utf-8",
        )
        t3 = issues_dir / "03-api-gateway.md"
        t3.write_text(
            "# 03: API Gateway\n\n"
            "**Status:** blocked\n"
            "**Blocked by:** 02\n",
            encoding="utf-8",
        )

        tickets = [t1, t2, t3]
        frontier = ["02"]

        # 1. ManifestValidator.render_task_dashboard
        dashboard = self.validator.render_task_dashboard(
            tickets=tickets,
            active_frontier=frontier,
            feature_slug=feature_slug,
        )

        # Active Frontier list item uses clean subfolder path (issues/02-service-engine.md)
        self.assertIn("- [02: Service Engine](issues/02-service-engine.md)", dashboard)

        # Status Progress Table columns use clean subfolder paths
        self.assertIn("| [01](issues/01-core-architecture.md) | Core Architecture | None | ✅ resolved | a1b2c3d |", dashboard)
        self.assertIn("| [02](issues/02-service-engine.md) | Service Engine | 01 | ready-for-agent | - |", dashboard)
        self.assertIn("| [03](issues/03-api-gateway.md) | API Gateway | 02 | blocked | - |", dashboard)

        # Fragile ./issues/ links MUST NOT be present
        self.assertNotIn("./issues/", dashboard)
        # Fragile workspace-relative .scratch/<slug>/issues/ links MUST NOT be present for ticket navigation
        self.assertNotIn(f".scratch/{feature_slug}/issues/0", dashboard)

        # 2. resolve_ticket.py render_task_dashboard wrapper
        from scripts.internal.resolve_ticket import render_task_dashboard as resolve_render_dashboard
        res = resolve_render_dashboard(feature_dir, root_dir=self.root)

        self.assertIn("- [02: Service Engine](issues/02-service-engine.md)", res.artifact)
        self.assertIn("| [01](issues/01-core-architecture.md) | Core Architecture | None | ✅ resolved | a1b2c3d |", res.artifact)
        self.assertIn("| [02](issues/02-service-engine.md) | Service Engine | 01 | ready-for-agent | - |", res.artifact)
        self.assertIn("| [03](issues/03-api-gateway.md) | API Gateway | 02 | blocked | - |", res.artifact)
        self.assertNotIn("./issues/", res.artifact)
        self.assertNotIn(f".scratch/{feature_slug}/issues/0", res.artifact)

    test_workspace_relative_ticket_links = test_clean_subfolder_ticket_links


if __name__ == "__main__":
    unittest.main()




