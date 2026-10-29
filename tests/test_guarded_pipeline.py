#!/usr/bin/env python3
"""
tests/test_guarded_pipeline.py
Unit test suite for Guarded Autonomous Swarm Pipeline & Anti-Tautology Invariants.
Covers Ticket 01: [PRUNE] Excision of Obsolete ConnectRPC and Parallel Worktree Contracts ([PRUNE-01], [PRUNE-02]).
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    from scripts.internal.execution_state import init_guarded_pipeline
except ImportError:
    init_guarded_pipeline = None  # type: ignore[assignment]



class TestPruneObsoleteContracts(unittest.TestCase):
    """
    Verifies excision of obsolete ConnectRPC signals and parallel worktree contracts
    per ADR 0030 and ADR 0036.
    """

    def setUp(self):
        self.implement_spec_skill = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.subagent_rules = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.implement_spec_skill.is_file(), "skills/implement-spec/SKILL.md must exist")
        self.assertTrue(self.subagent_rules.is_file(), "rules/subagent-orchestration.md must exist")
        self.implement_spec_content = self.implement_spec_skill.read_text(encoding="utf-8")
        self.subagent_rules_content = self.subagent_rules.read_text(encoding="utf-8")

    def test_prune_01_excision_of_connectrpc_and_signals(self):
        """
        // Scenario: [PRUNE-01] Excises obsolete agentapi_client.py send, ConnectRPC signal blocks,
        and socket coordination from skills/implement-spec/SKILL.md and orchestration rules per ADR 0030/0036.
        """
        # 1. skills/implement-spec/SKILL.md must not contain obsolete ConnectRPC or socket IPC
        self.assertNotIn(
            "agentapi_client.py send",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must not contain 'agentapi_client.py send'",
        )
        self.assertNotIn(
            "TICKET_RESOLVED_SIGNAL",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must not contain 'TICKET_RESOLVED_SIGNAL'",
        )
        self.assertNotIn(
            "connectrpc",
            self.implement_spec_content.lower(),
            "skills/implement-spec/SKILL.md must not contain 'connectrpc'",
        )

        # 2. In-band native invoke_subagent orchestration
        self.assertIn(
            "invoke_subagent",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must use native invoke_subagent",
        )
        self.assertIn(
            "send_message",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must use native send_message",
        )

        # 3. rules/subagent-orchestration.md Sub-Trigger A1 must not mandate cross-conversation signals
        sub_trigger_a1_match = re.search(
            r"#### Sub-Trigger A1:.*?(?=#### Sub-Trigger A2:|\Z)",
            self.subagent_rules_content,
            re.DOTALL,
        )
        self.assertIsNotNone(sub_trigger_a1_match, "Sub-Trigger A1 must exist in rules/subagent-orchestration.md")
        a1_text = sub_trigger_a1_match.group(0)
        self.assertNotIn(
            "agentapi_client.py send",
            a1_text,
            "Sub-Trigger A1 must not contain 'agentapi_client.py send'",
        )
        self.assertNotIn(
            "TICKET_RESOLVED_SIGNAL",
            a1_text,
            "Sub-Trigger A1 must not contain 'TICKET_RESOLVED_SIGNAL'",
        )

    def test_prune_02_retire_speculative_parallel_worktrees_and_pools(self):
        """
        // Scenario: [PRUNE-02] Retires speculative parallel worktree allocations (.worktrees/ticket-<NN>)
        and multi-tab worker pools ([POOL-01], [POOL-02]) in favor of sequential draining directly on the integration branch HEAD.
        """
        # 1. skills/implement-spec/SKILL.md must not contain speculative parallel worktree allocations (.worktrees/ticket-<NN> or .worktrees/<ticket-id>)
        self.assertNotRegex(
            self.implement_spec_content,
            r"\.worktrees/(?:ticket-|<ticket-id>|\$\{ticket_id\})",
            "skills/implement-spec/SKILL.md must not contain speculative parallel worktree allocations (.worktrees/ticket-<NN>)",
        )

        # 2. skills/implement-spec/SKILL.md must not contain multi-tab worker pools or [POOL-01]/[POOL-02]
        self.assertNotIn(
            "[POOL-01]",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must not reference legacy [POOL-01]",
        )
        self.assertNotIn(
            "[POOL-02]",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must not reference legacy [POOL-02]",
        )

        # 3. skills/implement-spec/SKILL.md must mandate Sequential Dependency Draining directly on integration branch HEAD per ADR 0036
        self.assertIn(
            "Sequential Dependency Draining",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must document Sequential Dependency Draining per ADR 0036",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)integration\s+branch\s+HEAD",
            "skills/implement-spec/SKILL.md must specify draining directly on integration branch HEAD",
        )

        # 4. Mermaid diagram in skills/implement-spec/SKILL.md must not contain parallel isolated worktrees
        self.assertNotIn(
            "Parallel Isolated Worktrees",
            self.implement_spec_content,
            "Mermaid diagram in skills/implement-spec/SKILL.md must retire 'Parallel Isolated Worktrees'",
        )

        # 5. rules/subagent-orchestration.md Sub-Trigger A1 must document sequential dependency draining on integration branch HEAD
        sub_trigger_a1_match = re.search(
            r"#### Sub-Trigger A1:.*?(?=#### Sub-Trigger A2:|\Z)",
            self.subagent_rules_content,
            re.DOTALL,
        )
        self.assertIsNotNone(sub_trigger_a1_match)
        a1_text = sub_trigger_a1_match.group(0)
        self.assertIn(
            "Sequential Dependency Draining",
            a1_text,
            "rules/subagent-orchestration.md Sub-Trigger A1 must document Sequential Dependency Draining",
        )
        self.assertRegex(
            a1_text,
            r"(?i)integration\s+branch\s+HEAD",
            "rules/subagent-orchestration.md Sub-Trigger A1 must specify draining directly on integration branch HEAD",
        )
        self.assertNotIn(
            "Parallel Multi-Ticket Worktree Swarm",
            a1_text,
            "rules/subagent-orchestration.md Sub-Trigger A1 heading must retire 'Parallel Multi-Ticket Worktree Swarm'",
        )


class TestCommandCenterIngestion(unittest.TestCase):
    """
    Verifies Command Center Swarm Ingestion & Branch Initialization
    per Track 40 Guarded Pipeline ([INGEST-01], [INGEST-02], [ERR-INGEST-01]).
    """

    def setUp(self):
        self.implement_spec_skill = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.assertTrue(self.implement_spec_skill.is_file(), "skills/implement-spec/SKILL.md must exist")
        self.implement_spec_content = self.implement_spec_skill.read_text(encoding="utf-8")

    def test_ingest_01_skill_docs_guarded_pipeline_initialization(self):
        """
        // Scenario: [INGEST-01] Valid task graph ingestion and guarded pipeline initialization
        in skills/implement-spec/SKILL.md.
        """
        self.assertIn(
            "[INGEST-01]",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must reference scenario [INGEST-01]",
        )
        self.assertIn(
            'executionMode: "guarded-pipeline"',
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must document recording 'executionMode: \"guarded-pipeline\"' in session.json",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"feat/spec-<feature-slug>",
            "skills/implement-spec/SKILL.md must document establishing integration branch feat/spec-<feature-slug>",
        )
        self.assertIn(
            "step_1_ingest_spec",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must contain seam anchor step_1_ingest_spec",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)topological.*frontier",
            "skills/implement-spec/SKILL.md must document computing topological DAG frontier",
        )

    def test_ingest_02_skill_docs_rejection_of_uninspected_or_dirty_git_state(self):
        """
        // Scenario: [INGEST-02] Rejection of uninspected direct execution or dirty git state
        in skills/implement-spec/SKILL.md.
        """
        self.assertIn(
            "[INGEST-02]",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must reference scenario [INGEST-02]",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)dirty.*working\s+tree",
            "skills/implement-spec/SKILL.md must document rejecting dirty working tree",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)stash|commit",
            "skills/implement-spec/SKILL.md must instruct operator to commit or stash uncommitted changes",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"/to-tickets",
            "skills/implement-spec/SKILL.md must direct operator to run /to-tickets first",
        )

    def test_err_ingest_01_skill_docs_malformed_anchor_or_corrupted_task_graph(self):
        """
        // Scenario: [ERR-INGEST-01] Malformed session anchor schema or corrupted task graph rejection
        in skills/implement-spec/SKILL.md.
        """
        self.assertIn(
            "[ERR-INGEST-01]",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must reference scenario [ERR-INGEST-01]",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)abort.*exit\s+code\s+1",
            "skills/implement-spec/SKILL.md must specify aborting with exit code 1 on malformed anchor or corrupted task graph",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)schema\s+validation\s+diagnostic",
            "skills/implement-spec/SKILL.md must document schema validation diagnostic pinpointing parse errors",
        )

    def test_ingest_01_functional_valid_ingestion_and_branch_initialization(self):
        """
        // Scenario: [INGEST-01] Functional initialization recording executionMode: 'guarded-pipeline'
        and computing branch feat/spec-<feature-slug>.
        """
        self.assertIsNotNone(init_guarded_pipeline, "init_guarded_pipeline must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "auth-flow"
            scratch_feat.mkdir(parents=True)
            issues_dir = scratch_feat / "issues"
            issues_dir.mkdir()
            (issues_dir / "01-login.md").write_text("# 01: Login\nStatus: ready-for-agent\n", encoding="utf-8")
            (scratch_feat / "task-graph.md").write_text("# Task Graph\n```mermaid\ngraph TD\n01[01: Login]\n```\n", encoding="utf-8")
            session_data = {
                "feature": "auth-flow",
                "createdAt": "2026-10-29T00:00:00Z",
                "activePhase": "implementation",
                "fixLoopCount": 0,
                "reviewedCommits": [],
            }
            (scratch_feat / "session.json").write_text(json.dumps(session_data, indent=2), encoding="utf-8")

            success, updated_data, diag = init_guarded_pipeline(scratch_feat, allow_dirty=True)
            self.assertTrue(success, f"init_guarded_pipeline failed: {diag}")
            self.assertEqual(updated_data.get("executionMode"), "guarded-pipeline")
            self.assertEqual(updated_data.get("integrationBranch"), "feat/spec-auth-flow")

            # Check disk session.json was updated
            disk_session = json.loads((scratch_feat / "session.json").read_text(encoding="utf-8"))
            self.assertEqual(disk_session.get("executionMode"), "guarded-pipeline")

    def test_ingest_02_functional_dirty_git_state_rejection(self):
        """
        // Scenario: [INGEST-02] Rejection when git working tree contains uncommitted changes.
        """
        self.assertIsNotNone(init_guarded_pipeline, "init_guarded_pipeline must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
            (tmp_path / "uncommitted.txt").write_text("dirty content", encoding="utf-8")
            scratch_feat = tmp_path / ".scratch" / "dirty-feature"
            scratch_feat.mkdir(parents=True)
            (scratch_feat / "task-graph.md").write_text("# Task Graph\n", encoding="utf-8")
            (scratch_feat / "issues").mkdir()
            (scratch_feat / "session.json").write_text(
                json.dumps({
                    "feature": "dirty-feature",
                    "createdAt": "2026-10-29T00:00:00Z",
                    "activePhase": "implementation",
                    "fixLoopCount": 0,
                    "reviewedCommits": [],
                }),
                encoding="utf-8",
            )

            success, _, diag = init_guarded_pipeline(scratch_feat, git_root=tmp_path, allow_dirty=False)
            self.assertFalse(success)
            self.assertTrue(any("[INGEST-02]" in d for d in diag), f"Diagnostic must reference [INGEST-02]: {diag}")
            self.assertTrue(any("stash" in d.lower() or "commit" in d.lower() for d in diag))

    def test_ingest_02_functional_missing_task_graph_rejection(self):
        """
        // Scenario: [INGEST-02] Rejection when task graph or session anchor is missing.
        """
        self.assertIsNotNone(init_guarded_pipeline, "init_guarded_pipeline must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "empty-feature"
            scratch_feat.mkdir(parents=True)

            success, _, diag = init_guarded_pipeline(scratch_feat, allow_dirty=True)
            self.assertFalse(success)
            self.assertTrue(any("[INGEST-02]" in d for d in diag))
            self.assertTrue(any("/to-tickets" in d for d in diag))

    def test_err_ingest_01_functional_malformed_session_anchor_rejection(self):
        """
        // Scenario: [ERR-INGEST-01] Aborts when session.json is malformed or missing required schema fields.
        """
        self.assertIsNotNone(init_guarded_pipeline, "init_guarded_pipeline must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "corrupt-feature"
            scratch_feat.mkdir(parents=True)
            (scratch_feat / "task-graph.md").write_text("# Task Graph\n", encoding="utf-8")
            (scratch_feat / "issues").mkdir()
            (scratch_feat / "session.json").write_text("{invalid json", encoding="utf-8")

            success, _, diag = init_guarded_pipeline(scratch_feat, allow_dirty=True)
            self.assertFalse(success)
            self.assertTrue(any("[ERR-INGEST-01]" in d for d in diag))
            self.assertTrue(any("schema" in d.lower() or "json" in d.lower() or "parse" in d.lower() for d in diag))


if __name__ == "__main__":
    unittest.main()

