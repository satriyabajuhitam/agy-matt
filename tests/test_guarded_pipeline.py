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
    from scripts.internal.execution_state import (
        build_in_band_stage1_builder_brief,
        build_in_band_stage2_active_worker_brief,
        can_advance_to_next_ticket,
        compute_sequential_frontier,
        evaluate_evaluation_circuit_breaker,
        evaluate_git_collision_circuit_breaker,
        evaluate_verification_circuit_breaker,
        handle_subagent_error,
        init_guarded_pipeline,
        is_pr_generation_prohibited,
        record_circuit_breaker_resumption,
        record_circuit_breaker_trip,
        resume_guarded_pipeline,
        select_next_sequential_ticket,
        validate_coordinator_continuation,
        validate_session_anchor,
    )
except ImportError:
    init_guarded_pipeline = None  # type: ignore[assignment]
    validate_session_anchor = None  # type: ignore[assignment]
    compute_sequential_frontier = None  # type: ignore[assignment]
    select_next_sequential_ticket = None  # type: ignore[assignment]
    can_advance_to_next_ticket = None  # type: ignore[assignment]
    build_in_band_stage1_builder_brief = None  # type: ignore[assignment]
    build_in_band_stage2_active_worker_brief = None  # type: ignore[assignment]
    validate_coordinator_continuation = None  # type: ignore[assignment]
    record_circuit_breaker_trip = None  # type: ignore[assignment]
    evaluate_verification_circuit_breaker = None  # type: ignore[assignment]
    evaluate_git_collision_circuit_breaker = None  # type: ignore[assignment]
    evaluate_evaluation_circuit_breaker = None  # type: ignore[assignment]
    is_pr_generation_prohibited = None  # type: ignore[assignment]
    record_circuit_breaker_resumption = None  # type: ignore[assignment]
    resume_guarded_pipeline = None  # type: ignore[assignment]
    handle_subagent_error = None  # type: ignore[assignment]

try:
    from scripts.internal.execution_state import (
        evaluate_checkpoint_1_post_implementation,
        parse_operator_input,
        prompt_operator_checkpoint_1,
    )
except ImportError:
    evaluate_checkpoint_1_post_implementation = None  # type: ignore[assignment]
    parse_operator_input = None  # type: ignore[assignment]
    prompt_operator_checkpoint_1 = None  # type: ignore[assignment]

try:
    from scripts.internal.execution_state import (
        evaluate_checkpoint_2_pre_pr,
        evaluate_step_execution,
        parse_execution_flags,
        validate_execution_flags,
    )
except ImportError:
    evaluate_checkpoint_2_pre_pr = None  # type: ignore[assignment]
    evaluate_step_execution = None  # type: ignore[assignment]
    validate_execution_flags = None  # type: ignore[assignment]
    parse_execution_flags = None  # type: ignore[assignment]

try:
    from scripts.internal.resolve_ticket import claim_ticket
except ImportError:
    claim_ticket = None  # type: ignore[assignment]

try:
    from scripts.internal.resolve_ticket import detect_dag_cycles
except ImportError:
    detect_dag_cycles = None  # type: ignore[assignment]

try:
    from scripts.internal.resolve_ticket import resolve_ticket_atomic
except ImportError:
    resolve_ticket_atomic = None  # type: ignore[assignment]

try:
    from scripts.internal.resolve_ticket import validate_cli_flags
except ImportError:
    validate_cli_flags = None  # type: ignore[assignment]

try:
    from scripts.internal.resolve_ticket import (
        FilesystemIoErrorResult,
        FilesystemSyncError,
        format_lean_progress_stream,
        handle_filesystem_io_error,
        sync_task_graph_on_disk,
    )
except ImportError:
    format_lean_progress_stream = None  # type: ignore[assignment]
    sync_task_graph_on_disk = None  # type: ignore[assignment]
    handle_filesystem_io_error = None  # type: ignore[assignment]
    FilesystemIoErrorResult = None  # type: ignore[assignment]
    FilesystemSyncError = None  # type: ignore[assignment]

try:
    from scripts.internal.verify_spec import (
        AntiTautologyVerifier,
        SpecASTParser,
        SpecReconciler,
        SpecValidator,
        reject_hallucinated_tags,
        validate_test_scenario_tags,
    )
except ImportError:
    validate_test_scenario_tags = None  # type: ignore[assignment]
    reject_hallucinated_tags = None  # type: ignore[assignment]
    SpecASTParser = None  # type: ignore[assignment]
    SpecValidator = None  # type: ignore[assignment]
    SpecReconciler = None  # type: ignore[assignment]
    AntiTautologyVerifier = None  # type: ignore[assignment]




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


class TestIngestionValidationErrors(unittest.TestCase):
    """
    Verifies Ticket 03 Ingestion Validation and Anchor Error Handling
    per Scenario [ERR-INGEST-01] and ADR 0036.
    """

    def setUp(self):
        self.execution_state_script = REPO_ROOT / "scripts" / "internal" / "execution_state.py"
        self.assertTrue(self.execution_state_script.is_file(), "scripts/internal/execution_state.py must exist")

    def test_err_ingest_01_seam_callable(self):
        """
        // Scenario: [ERR-INGEST-01] Architectural seam validate_session_anchor exists and is callable.
        """
        self.assertIsNotNone(validate_session_anchor, "validate_session_anchor must be implemented and callable")

    def test_err_ingest_01_malformed_json_syntax_rejection(self):
        """
        // Scenario: [ERR-INGEST-01] Malformed session anchor JSON syntax rejection with line/column diagnostic and zero git mutations.
        """
        self.assertIsNotNone(validate_session_anchor, "validate_session_anchor must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "agent@antigravity.test"], cwd=tmp_path, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Agent Tester"], cwd=tmp_path, check=True, capture_output=True)

            scratch_feat = tmp_path / ".scratch" / "broken-syntax"
            scratch_feat.mkdir(parents=True)
            issues_dir = scratch_feat / "issues"
            issues_dir.mkdir()
            (issues_dir / "01-test.md").write_text("# 01: Test\nStatus: ready-for-agent\n", encoding="utf-8")
            (scratch_feat / "task-graph.md").write_text("# Task Graph\n```mermaid\ngraph TD\n01[Test]\n```\n", encoding="utf-8")

            # Commit clean baseline
            subprocess.run(["git", "add", "."], cwd=tmp_path, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=tmp_path, check=True, capture_output=True)

            # Write malformed JSON with syntax error on line 2
            malformed_json = '{\n  "feature": "broken-syntax",\n  "createdAt": \n}'
            (scratch_feat / "session.json").write_text(malformed_json, encoding="utf-8")

            # Direct seam validation
            success, state, diag = validate_session_anchor(scratch_feat)
            self.assertFalse(success)
            self.assertEqual(state, {})
            self.assertTrue(any("[ERR-INGEST-01]" in d for d in diag), f"Diagnostic must contain [ERR-INGEST-01]: {diag}")
            self.assertTrue(any("line" in d.lower() and "column" in d.lower() for d in diag), f"Must pinpoint line and column: {diag}")

            # CLI execution via ingest subcommand
            res_ingest = subprocess.run(
                [sys.executable, str(self.execution_state_script), "ingest", str(scratch_feat), "--allow-dirty"],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_ingest.returncode, 1)
            self.assertIn("[ERR-INGEST-01]", res_ingest.stderr)

            # CLI execution via validate subcommand
            res_val = subprocess.run(
                [sys.executable, str(self.execution_state_script), "validate", str(scratch_feat)],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_val.returncode, 1)
            self.assertIn("[ERR-INGEST-01]", res_val.stderr)

            # Assert zero git branch creations or git mutations
            branches_res = subprocess.run(["git", "branch"], cwd=tmp_path, capture_output=True, text=True, check=True)
            self.assertNotIn("feat/spec-broken-syntax", branches_res.stdout)

    def test_err_ingest_01_missing_required_schema_fields(self):
        """
        // Scenario: [ERR-INGEST-01] Rejects session anchor missing required fields (feature, createdAt) or root non-dict.
        """
        self.assertIsNotNone(validate_session_anchor, "validate_session_anchor must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "missing-fields"
            scratch_feat.mkdir(parents=True)
            (scratch_feat / "issues").mkdir()
            (scratch_feat / "task-graph.md").write_text("# Task Graph\n```mermaid\ngraph TD\n01[Test]\n```\n", encoding="utf-8")

            # Case 1: missing createdAt
            (scratch_feat / "session.json").write_text(json.dumps({"feature": "missing-fields"}), encoding="utf-8")
            success, _, diag = validate_session_anchor(scratch_feat)
            self.assertFalse(success)
            self.assertTrue(any("[ERR-INGEST-01]" in d for d in diag))
            self.assertTrue(any("createdAt" in d for d in diag))

            # Case 2: missing feature
            (scratch_feat / "session.json").write_text(json.dumps({"createdAt": "2026-10-29T00:00:00Z"}), encoding="utf-8")
            success, _, diag = validate_session_anchor(scratch_feat)
            self.assertFalse(success)
            self.assertTrue(any("[ERR-INGEST-01]" in d for d in diag))
            self.assertTrue(any("feature" in d for d in diag))

            # Case 3: root is a JSON list
            (scratch_feat / "session.json").write_text(json.dumps(["feature", "createdAt"]), encoding="utf-8")
            success, _, diag = validate_session_anchor(scratch_feat)
            self.assertFalse(success)
            self.assertTrue(any("[ERR-INGEST-01]" in d for d in diag))
            self.assertTrue(any("object" in d.lower() or "dictionary" in d.lower() for d in diag))

            # Case 4: legacy forbidden key commandCenterConversationId
            (scratch_feat / "session.json").write_text(
                json.dumps({
                    "feature": "missing-fields",
                    "createdAt": "2026-10-29T00:00:00Z",
                    "commandCenterConversationId": "legacy-session-id",
                }),
                encoding="utf-8",
            )
            success, _, diag = validate_session_anchor(scratch_feat)
            self.assertFalse(success)
            self.assertTrue(any("[ERR-INGEST-01]" in d for d in diag))
            self.assertTrue(any("commandCenterConversationId" in d for d in diag))

    def test_err_ingest_01_corrupted_empty_task_graph(self):
        """
        // Scenario: [ERR-INGEST-01] Aborts when task-graph.md is empty or whitespace-only.
        """
        self.assertIsNotNone(validate_session_anchor, "validate_session_anchor must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "empty-tg"
            scratch_feat.mkdir(parents=True)
            (scratch_feat / "issues").mkdir()
            (scratch_feat / "session.json").write_text(
                json.dumps({"feature": "empty-tg", "createdAt": "2026-10-29T00:00:00Z"}),
                encoding="utf-8",
            )

            # Empty file
            (scratch_feat / "task-graph.md").write_text("", encoding="utf-8")
            success, _, diag = validate_session_anchor(scratch_feat)
            self.assertFalse(success)
            self.assertTrue(any("[ERR-INGEST-01]" in d for d in diag))
            self.assertTrue(any("empty" in d.lower() for d in diag))

            # Whitespace only
            (scratch_feat / "task-graph.md").write_text("   \n\t  \n  ", encoding="utf-8")
            success, _, diag = validate_session_anchor(scratch_feat)
            self.assertFalse(success)
            self.assertTrue(any("[ERR-INGEST-01]" in d for d in diag))
            self.assertTrue(any("empty" in d.lower() for d in diag))

    def test_err_ingest_01_unclosed_markdown_fence_in_task_graph(self):
        """
        // Scenario: [ERR-INGEST-01] Pinpoints unclosed markdown code fence in task-graph.md.
        """
        self.assertIsNotNone(validate_session_anchor, "validate_session_anchor must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "unclosed-fence"
            scratch_feat.mkdir(parents=True)
            (scratch_feat / "issues").mkdir()
            (scratch_feat / "session.json").write_text(
                json.dumps({"feature": "unclosed-fence", "createdAt": "2026-10-29T00:00:00Z"}),
                encoding="utf-8",
            )

            unclosed_content = "# Task Graph\n\n```mermaid\ngraph TD\n  01[Test]\n"
            (scratch_feat / "task-graph.md").write_text(unclosed_content, encoding="utf-8")

            success, _, diag = validate_session_anchor(scratch_feat)
            self.assertFalse(success)
            self.assertTrue(any("[ERR-INGEST-01]" in d for d in diag))
            self.assertTrue(any("unclosed" in d.lower() and "line 3" in d.lower() for d in diag), f"Must pinpoint line 3: {diag}")

    def test_err_ingest_01_empty_mermaid_block_in_task_graph(self):
        """
        // Scenario: [ERR-INGEST-01] Rejects empty or corrupt mermaid block in task-graph.md.
        """
        self.assertIsNotNone(validate_session_anchor, "validate_session_anchor must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "empty-mermaid"
            scratch_feat.mkdir(parents=True)
            (scratch_feat / "issues").mkdir()
            (scratch_feat / "session.json").write_text(
                json.dumps({"feature": "empty-mermaid", "createdAt": "2026-10-29T00:00:00Z"}),
                encoding="utf-8",
            )

            empty_mermaid_content = "# Task Graph\n\n```mermaid\n```\n"
            (scratch_feat / "task-graph.md").write_text(empty_mermaid_content, encoding="utf-8")

            success, _, diag = validate_session_anchor(scratch_feat)
            self.assertFalse(success)
            self.assertTrue(any("[ERR-INGEST-01]" in d for d in diag))
            self.assertTrue(any("mermaid" in d.lower() for d in diag))

    def test_err_ingest_01_valid_session_anchor_and_task_graph_succeeds(self):
        """
        // Scenario: [ERR-INGEST-01] Valid session anchor and task graph pass schema verification.
        """
        self.assertIsNotNone(validate_session_anchor, "validate_session_anchor must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "valid-feature"
            scratch_feat.mkdir(parents=True)
            (scratch_feat / "issues").mkdir()
            session_payload = {
                "feature": "valid-feature",
                "createdAt": "2026-10-29T00:00:00Z",
                "activePhase": "implementation",
                "fixLoopCount": 0,
                "reviewedCommits": [],
            }
            (scratch_feat / "session.json").write_text(json.dumps(session_payload, indent=2), encoding="utf-8")

            valid_tg = (
                "# Task Graph: Valid Feature\n\n"
                "## Dependency DAG\n"
                "```mermaid\n"
                "graph TD\n"
                "  01[01: Test]\n"
                "```\n\n"
                "## Status Progress Table\n"
                "| Ticket | Title | Blockers | Status |\n"
                "| :--- | :--- | :--- | :--- |\n"
                "| 01 | Test | None | ready-for-agent |\n"
            )
            (scratch_feat / "task-graph.md").write_text(valid_tg, encoding="utf-8")

            success, data, diag = validate_session_anchor(scratch_feat)
            self.assertTrue(success, f"Validation should succeed: {diag}")
            self.assertEqual(data.get("feature"), "valid-feature")
            self.assertEqual(data.get("createdAt"), "2026-10-29T00:00:00Z")


class TestSequentialDraining(unittest.TestCase):
    """
    Verifies Sequential Dependency Draining Engine directly on integration branch HEAD
    per Track 40 Guarded Pipeline ([DRAIN-01], [DRAIN-02]).
    """

    def setUp(self):
        self.implement_spec_skill = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.assertTrue(self.implement_spec_skill.is_file(), "skills/implement-spec/SKILL.md must exist")
        self.implement_spec_content = self.implement_spec_skill.read_text(encoding="utf-8")

    def test_drain_01_skill_docs_sequential_draining_invariants(self):
        """
        // Scenario: [DRAIN-01] Sequential ticket execution directly on integration branch HEAD
        documented in skills/implement-spec/SKILL.md.
        """
        self.assertIn(
            "[DRAIN-01]",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must reference scenario [DRAIN-01]",
        )
        self.assertIn(
            'id="step_3_frontier_dispatch"',
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must contain anchor 'step_3_frontier_dispatch'",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)sequential(?:ly)?.*(?:integration\s+branch\s+HEAD|on\s+HEAD)",
            "skills/implement-spec/SKILL.md must document sequential execution on integration branch HEAD",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)Ticket\s+\$?(?:N\+1|N\s*\+\s*1)\$?.*strictly\s+after.*Ticket\s+\$?N\$?.*(?:commit|verified)",
            "skills/implement-spec/SKILL.md must mandate Ticket N+1 strictly after Ticket N verifies and commits to HEAD",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)zero\s+parallel\s+worktree",
            "skills/implement-spec/SKILL.md must specify zero parallel worktrees",
        )

    def test_drain_02_skill_docs_topological_dependency_ordering(self):
        """
        // Scenario: [DRAIN-02] Topological dependency ordering enforcement
        documented in skills/implement-spec/SKILL.md.
        """
        self.assertIn(
            "[DRAIN-02]",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must reference scenario [DRAIN-02]",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)locked\s+in\s+`?BLOCKED`?\s+status\s+until.*(?:Status:\s*resolved|prerequisites.*resolved)",
            "skills/implement-spec/SKILL.md must specify dependent tickets locked in BLOCKED status until prerequisites reach Status: resolved",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)never\s+(?:dispatches|claims|dispatches\s+or\s+claims)\s+a\s+ticket\s+whose\s+dependencies\s+are\s+unresolved",
            "skills/implement-spec/SKILL.md must forbid dispatching tickets with unresolved dependencies",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)claim-ticket\.sh",
            "skills/implement-spec/SKILL.md must document claiming tickets via claim-ticket.sh",
        )

    def test_drain_01_functional_sequential_execution_gate(self):
        """
        // Scenario: [DRAIN-01] Functional gate enforces Ticket N+1 begins strictly after
        Ticket N has verified clean exit code 0 and committed to HEAD.
        """
        self.assertIsNotNone(can_advance_to_next_ticket, "can_advance_to_next_ticket must be implemented")

        # Case 1: unverified ticket blocks advancement
        can_adv, diag = can_advance_to_next_ticket("01", verified_clean=False, committed_to_head=True)
        self.assertFalse(can_adv)
        self.assertIn("[DRAIN-01]", diag)
        self.assertIn("Double-Verification Gate", diag)

        # Case 2: uncommitted ticket blocks advancement
        can_adv, diag = can_advance_to_next_ticket("01", verified_clean=True, committed_to_head=False)
        self.assertFalse(can_adv)
        self.assertIn("[DRAIN-01]", diag)
        self.assertIn("committed", diag)

        # Case 3: verified clean and committed to HEAD allows advancement
        can_adv, diag = can_advance_to_next_ticket("01", verified_clean=True, committed_to_head=True)
        self.assertTrue(can_adv)
        self.assertIn("[DRAIN-01]", diag)
        self.assertIn("Ready", diag)

    def test_drain_02_functional_topological_dependency_locking(self):
        """
        // Scenario: [DRAIN-02] Functional topological dependency ordering locking dependent
        tickets in BLOCKED status until all prerequisites reach Status: resolved.
        """
        self.assertIsNotNone(compute_sequential_frontier, "compute_sequential_frontier must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "dag-feature"
            issues_dir = scratch_feat / "issues"
            issues_dir.mkdir(parents=True)

            # Ticket 01: no blockers (frontier)
            (issues_dir / "01-root.md").write_text(
                "# 01: Root Setup\n\n**Status:** ready-for-agent\n**Blocked by:** None\n",
                encoding="utf-8",
            )
            # Ticket 02: blocked by 01
            (issues_dir / "02-service.md").write_text(
                "# 02: Service Layer\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n",
                encoding="utf-8",
            )
            # Ticket 03: blocked by 02
            (issues_dir / "03-endpoint.md").write_text(
                "# 03: Endpoint Layer\n\n**Status:** ready-for-agent\n**Blocked by:** 02\n",
                encoding="utf-8",
            )
            # Ticket 04: independent leaf (frontier)
            (issues_dir / "04-docs.md").write_text(
                "# 04: Documentation\n\n**Status:** ready-for-agent\n**Blocked by:** None\n",
                encoding="utf-8",
            )

            # Initial state: only 01 and 04 are unblocked, 02 and 03 are locked in BLOCKED status
            frontier = compute_sequential_frontier(scratch_feat)
            self.assertEqual(frontier, ["01", "04"])

            # Resolve Ticket 01
            (issues_dir / "01-root.md").write_text(
                "# 01: Root Setup\n\n**Status:** resolved\n**Blocked by:** None\n",
                encoding="utf-8",
            )

            # Next state: 02 is now unblocked; 03 remains locked in BLOCKED status
            frontier = compute_sequential_frontier(scratch_feat)
            self.assertEqual(frontier, ["02", "04"])

            # Resolve Ticket 04
            (issues_dir / "04-docs.md").write_text(
                "# 04: Documentation\n\n**Status:** resolved\n**Blocked by:** None\n",
                encoding="utf-8",
            )
            frontier = compute_sequential_frontier(scratch_feat)
            self.assertEqual(frontier, ["02"])

            # Resolve Ticket 02 -> now 03 is unlocked
            (issues_dir / "02-service.md").write_text(
                "# 02: Service Layer\n\n**Status:** resolved\n**Blocked by:** 01\n",
                encoding="utf-8",
            )
            frontier = compute_sequential_frontier(scratch_feat)
            self.assertEqual(frontier, ["03"])

            # Resolve Ticket 03 -> frontier is empty
            (issues_dir / "03-endpoint.md").write_text(
                "# 03: Endpoint Layer\n\n**Status:** resolved\n**Blocked by:** 02\n",
                encoding="utf-8",
            )
            frontier = compute_sequential_frontier(scratch_feat)
            self.assertEqual(frontier, [])

    def test_drain_01_functional_select_next_sequential_ticket(self):
        """
        // Scenario: [DRAIN-01] Functional selection of next sequential frontier ticket
        for integration branch HEAD execution with zero parallel worktree allocations.
        """
        self.assertIsNotNone(select_next_sequential_ticket, "select_next_sequential_ticket must be implemented")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "select-feature"
            issues_dir = scratch_feat / "issues"
            issues_dir.mkdir(parents=True)

            (issues_dir / "02-second.md").write_text(
                "# 02: Second Ticket\n\n**Status:** ready-for-agent\n**Blocked by:** None\n",
                encoding="utf-8",
            )
            (issues_dir / "01-first.md").write_text(
                "# 01: First Ticket\n\n**Status:** ready-for-agent\n**Blocked by:** None\n",
                encoding="utf-8",
            )

            # Must select the first ticket in canonical order (Ticket 01)
            next_ticket = select_next_sequential_ticket(scratch_feat)
            self.assertIsNotNone(next_ticket)
            self.assertEqual(next_ticket.get("id"), "01")
            self.assertEqual(next_ticket.get("title"), "First Ticket")


class TestCircularDependencyDetection(unittest.TestCase):
    """
    Verifies DAG Circular Dependency Detection Engine in scripts/internal/resolve_ticket.py
    per Track 40 Guarded Autonomous Swarm Pipeline ([ERR-DRAIN-01]).
    """

    def setUp(self):
        self.implement_spec_skill = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.assertTrue(self.implement_spec_skill.is_file(), "skills/implement-spec/SKILL.md must exist")
        self.implement_spec_content = self.implement_spec_skill.read_text(encoding="utf-8")

    def test_err_drain_01_skill_docs_cycle_detection(self):
        """
        // Scenario: [ERR-DRAIN-01] Circular dependency detection in task graph DAG
        documented in skills/implement-spec/SKILL.md.
        """
        self.assertIn(
            "[ERR-DRAIN-01]",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must reference scenario [ERR-DRAIN-01]",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)circular\s+dependency.*(?:cycle|detect)",
            "skills/implement-spec/SKILL.md must document circular dependency detection",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)halt.*(?:exit\s+code\s+1|diagnostics?)",
            "skills/implement-spec/SKILL.md must document halting on detected cycles",
        )

    def test_err_drain_01_detect_dag_cycles_mutual_loop(self):
        """
        // Scenario: [ERR-DRAIN-01] Circular dependency detection identifies mutual blocking loop
        between Ticket 02 and Ticket 03 with actionable cycle trace diagnostics.
        """
        self.assertIsNotNone(detect_dag_cycles, "detect_dag_cycles must be implemented in resolve_ticket.py")

        tickets = [
            {"id": "01", "blockers": []},
            {"id": "02", "blockers": ["03"]},
            {"id": "03", "blockers": ["02"]},
            {"id": "04", "blockers": ["01"]},
        ]
        result = detect_dag_cycles(tickets)
        self.assertTrue(result.has_cycle, "detect_dag_cycles must flag mutual loop as a cycle")
        self.assertTrue(bool(result), "detect_dag_cycles result must evaluate to truthy when cycle exists")
        self.assertTrue(len(result.cycles) > 0, "detect_dag_cycles must return identified cycle path")

        flat_cycle = [node for cycle in result.cycles for node in cycle]
        self.assertIn("02", flat_cycle)
        self.assertIn("03", flat_cycle)

        self.assertIn("[ERR-DRAIN-01]", result.diagnostic)
        self.assertIn("02", result.diagnostic)
        self.assertIn("03", result.diagnostic)

    def test_err_drain_01_detect_dag_cycles_multihop_loop(self):
        """
        // Scenario: [ERR-DRAIN-01] Circular dependency detection identifies 3-node dependency loop
        (01 -> 02 -> 03 -> 01).
        """
        self.assertIsNotNone(detect_dag_cycles, "detect_dag_cycles must be implemented in resolve_ticket.py")

        tickets = [
            {"id": "01", "blockers": ["03"]},
            {"id": "02", "blockers": ["01"]},
            {"id": "03", "blockers": ["02"]},
        ]
        result = detect_dag_cycles(tickets)
        self.assertTrue(result.has_cycle)
        self.assertIn("[ERR-DRAIN-01]", result.diagnostic)

        flat_cycle = [node for cycle in result.cycles for node in cycle]
        self.assertTrue(all(node in flat_cycle for node in ("01", "02", "03")))

    def test_err_drain_01_detect_dag_cycles_self_loop(self):
        """
        // Scenario: [ERR-DRAIN-01] Circular dependency detection identifies self-blocking ticket loop.
        """
        self.assertIsNotNone(detect_dag_cycles, "detect_dag_cycles must be implemented in resolve_ticket.py")

        tickets = [
            {"id": "01", "blockers": ["01"]},
        ]
        result = detect_dag_cycles(tickets)
        self.assertTrue(result.has_cycle)
        self.assertIn("[ERR-DRAIN-01]", result.diagnostic)
        self.assertIn("01", result.diagnostic)

    def test_err_drain_01_detect_dag_cycles_clean_dag(self):
        """
        // Scenario: [ERR-DRAIN-01] Valid acyclic DAG returns clean status with zero cycles.
        """
        self.assertIsNotNone(detect_dag_cycles, "detect_dag_cycles must be implemented in resolve_ticket.py")

        tickets = [
            {"id": "01", "blockers": []},
            {"id": "02", "blockers": ["01"]},
            {"id": "03", "blockers": ["01", "02"]},
            {"id": "04", "blockers": []},
        ]
        result = detect_dag_cycles(tickets)
        self.assertFalse(result.has_cycle)
        self.assertFalse(bool(result))
        self.assertEqual(result.cycles, [])
        self.assertEqual(result.diagnostic, "")

    def test_err_drain_01_detect_dag_cycles_from_scratch_directory(self):
        """
        // Scenario: [ERR-DRAIN-01] detect_dag_cycles directly scans scratch feature directory
        and identifies circular dependency from ticket markdown files.
        """
        self.assertIsNotNone(detect_dag_cycles, "detect_dag_cycles must be implemented in resolve_ticket.py")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "cycle-feat"
            issues_dir = scratch_feat / "issues"
            issues_dir.mkdir(parents=True)

            (issues_dir / "01-root.md").write_text(
                "# 01: Root\n\n**Status:** ready-for-agent\n**Blocked by:** 02\n",
                encoding="utf-8",
            )
            (issues_dir / "02-child.md").write_text(
                "# 02: Child\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n",
                encoding="utf-8",
            )

            result = detect_dag_cycles(scratch_feat)
            self.assertTrue(result.has_cycle)
            self.assertIn("[ERR-DRAIN-01]", result.diagnostic)
            self.assertIn("01", result.diagnostic)
            self.assertIn("02", result.diagnostic)

    def test_err_drain_01_init_guarded_pipeline_halts_on_cycle(self):
        """
        // Scenario: [ERR-DRAIN-01] init_guarded_pipeline halts initialization immediately
        with exit code 1 and actionable cycle diagnostic when task graph DAG contains cycles.
        """
        self.assertIsNotNone(init_guarded_pipeline, "init_guarded_pipeline must be implemented")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "cycle-feat"
            issues_dir = scratch_feat / "issues"
            issues_dir.mkdir(parents=True)

            session_file = scratch_feat / "session.json"
            session_file.write_text(
                json.dumps({
                    "feature": "cycle-feat",
                    "createdAt": "2026-10-29T00:00:00Z",
                    "executionMode": "guarded-pipeline",
                }),
                encoding="utf-8",
            )

            task_graph_file = scratch_feat / "task-graph.md"
            task_graph_file.write_text(
                "# Task Graph\n\n"
                "| Ticket | Title | Blocked by | Status |\n"
                "|---|---|---|---|\n"
                "| 01 | Setup | 02 | ⚪ ready-for-agent |\n"
                "| 02 | Core | 01 | ⚪ ready-for-agent |\n",
                encoding="utf-8",
            )

            (issues_dir / "01-setup.md").write_text(
                "# 01: Setup\n\n**Status:** ready-for-agent\n**Blocked by:** 02\n",
                encoding="utf-8",
            )
            (issues_dir / "02-core.md").write_text(
                "# 02: Core\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n",
                encoding="utf-8",
            )

            success, state, diagnostics = init_guarded_pipeline(scratch_feat, allow_dirty=True)
            self.assertFalse(success, "init_guarded_pipeline must halt when DAG has cycles")
            self.assertTrue(any("[ERR-DRAIN-01]" in d for d in diagnostics), "Diagnostics must include [ERR-DRAIN-01]")
            self.assertTrue(any("cycle" in d.lower() for d in diagnostics), "Diagnostics must mention cycle")

    def test_err_drain_01_claim_ticket_halts_on_cycle(self):
        """
        // Scenario: [ERR-DRAIN-01] claim_ticket refuses to claim tickets and leaves status
        unmodified when a circular dependency exists in the DAG.
        """
        self.assertIsNotNone(claim_ticket, "claim_ticket must be implemented in resolve_ticket.py")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "cycle-claim"
            issues_dir = scratch_feat / "issues"
            issues_dir.mkdir(parents=True)

            t1 = issues_dir / "01-alpha.md"
            t1.write_text(
                "# 01: Alpha\n\n**Status:** ready-for-agent\n**Blocked by:** 02\n",
                encoding="utf-8",
            )
            t2 = issues_dir / "02-beta.md"
            t2.write_text(
                "# 02: Beta\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n",
                encoding="utf-8",
            )

            res = claim_ticket("01", tracker_dir=issues_dir)
            self.assertEqual(res.exit_code, 1, "claim_ticket must exit with code 1 on circular dependency")
            self.assertIn("[ERR-DRAIN-01]", res.message)

            t1_after = t1.read_text(encoding="utf-8")
            self.assertIn("**Status:** ready-for-agent", t1_after)
            self.assertNotIn("in-progress", t1_after)

    def test_err_drain_01_compute_sequential_frontier_halts_on_cycle(self):
        """
        // Scenario: [ERR-DRAIN-01] compute_sequential_frontier halts with ValueError
        and actionable diagnostic when cycles are present in the DAG.
        """
        self.assertIsNotNone(compute_sequential_frontier, "compute_sequential_frontier must be implemented")

        cyclical_tickets = [
            {"id": "01", "blockers": ["02"]},
            {"id": "02", "blockers": ["01"]},
        ]
        with self.assertRaises(ValueError) as ctx:
            compute_sequential_frontier(cyclical_tickets)
        self.assertIn("[ERR-DRAIN-01]", str(ctx.exception))
        self.assertIn("01", str(ctx.exception))
        self.assertIn("02", str(ctx.exception))



class TestInBandMicroSwarm(unittest.TestCase):
    """
    Verifies In-Band Two-Stage Micro-Swarm Dispatch and Coordinator Continuation Mandate
    per Track 40 Guarded Autonomous Swarm Pipeline ([SWARM-01], [SWARM-02]).
    """

    def setUp(self):
        self.implement_spec_skill = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.subagent_rules = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.implement_spec_skill.is_file(), "skills/implement-spec/SKILL.md must exist")
        self.assertTrue(self.subagent_rules.is_file(), "rules/subagent-orchestration.md must exist")
        self.implement_spec_content = self.implement_spec_skill.read_text(encoding="utf-8")
        self.subagent_rules_content = self.subagent_rules.read_text(encoding="utf-8")

    def test_swarm_01_skill_docs_two_stage_swarm_dispatch(self):
        """
        // Scenario: [SWARM-01] In-band two-stage micro-swarm ticket execution
        documented in skills/implement-spec/SKILL.md at seam id="two_stage_swarm_dispatch".
        """
        content = self.implement_spec_content
        self.assertIn(
            "[SWARM-01]",
            content,
            "skills/implement-spec/SKILL.md must reference scenario [SWARM-01]",
        )
        self.assertRegex(
            content,
            r'id="two_stage_swarm_dispatch"|#two_stage_swarm_dispatch',
            "skills/implement-spec/SKILL.md must contain seam anchor 'two_stage_swarm_dispatch'",
        )
        self.assertRegex(
            content,
            r"(?i)Stage\s+1.*?(?:Builder|spec-implementer)",
            "skills/implement-spec/SKILL.md must document Stage 1 Builder (spec-implementer)",
        )
        self.assertRegex(
            content,
            r"(?i)Stage\s+2.*?(?:Active\s+(?:Improvement\s+)?Worker|code-reviewer)",
            "skills/implement-spec/SKILL.md must document Stage 2 Active Worker (code-reviewer)",
        )
        self.assertRegex(
            content,
            r"(?i)pristine\s+context\s+window|0\s+prior\s+tokens",
            "skills/implement-spec/SKILL.md must mandate pristine context window (0 prior tokens)",
        )
        self.assertIn(
            "<original_task>",
            content,
            "skills/implement-spec/SKILL.md must document Three-Tag Contract <original_task>",
        )
        self.assertIn(
            "<prior_attempt>",
            content,
            "skills/implement-spec/SKILL.md must document Three-Tag Contract <prior_attempt>",
        )
        self.assertIn(
            "<instructions>",
            content,
            "skills/implement-spec/SKILL.md must document Three-Tag Contract <instructions>",
        )
        self.assertIn(
            "send_message",
            content,
            "skills/implement-spec/SKILL.md must mandate send_message communication",
        )
        self.assertNotIn(
            "agentapi_client.py send",
            content,
            "skills/implement-spec/SKILL.md must not use obsolete agentapi_client.py send",
        )

    def test_swarm_01_subagent_rules_two_stage_micro_swarm(self):
        """
        // Scenario: [SWARM-01] rules/subagent-orchestration.md Sub-Trigger A1
        mandates ephemeral two-stage micro-swarm per claimed ticket.
        """
        sub_trigger_a1_match = re.search(
            r"#### Sub-Trigger A1:.*?(?=#### Sub-Trigger A2:|\Z)",
            self.subagent_rules_content,
            re.DOTALL,
        )
        self.assertIsNotNone(sub_trigger_a1_match, "Sub-Trigger A1 must exist in rules/subagent-orchestration.md")
        a1_text = sub_trigger_a1_match.group(0)

        self.assertRegex(
            a1_text,
            r"(?i)two-stage\s+micro-swarm|Stage\s+1.*?Stage\s+2",
            "Sub-Trigger A1 must document two-stage micro-swarm execution",
        )
        self.assertIn("spec-implementer", a1_text)
        self.assertIn("code-reviewer", a1_text)
        self.assertIn("<original_task>", a1_text)
        self.assertIn("<prior_attempt>", a1_text)
        self.assertIn("<instructions>", a1_text)

    def test_swarm_01_functional_stage1_builder_brief(self):
        """
        // Scenario: [SWARM-01] Functional generation of Stage 1 Builder Structured Subagent Brief
        with pristine context, Workspace: 'inherit', zero cross-conversation IPC, and send_message protocol.
        """
        self.assertIsNotNone(
            build_in_band_stage1_builder_brief,
            "build_in_band_stage1_builder_brief must be implemented in execution_state.py",
        )

        ticket = {
            "id": "06",
            "title": "In-Band Two-Stage Micro-Swarm Dispatch",
            "context": ".scratch/guarded-pipeline/spec.md#L61-L84",
            "seam": "skills/implement-spec/SKILL.md#two_stage_swarm_dispatch",
            "verification": 'python3 -m unittest tests/test_guarded_pipeline.py -k "TestInBandMicroSwarm" -v',
            "guardrails": "Strict TDD, zero any, host execution protocol",
            "path": ".scratch/guarded-pipeline/issues/06-in-band-two-stage-micro-swarm-dispatch.md",
        }

        brief = build_in_band_stage1_builder_brief(ticket, feature_slug="guarded-pipeline", branch="feat/spec-guarded-pipeline")
        self.assertEqual(brief.get("TypeName"), "self")
        self.assertIn("06", brief.get("Role", ""))
        self.assertIn("Implementer", brief.get("Role", ""))
        self.assertEqual(brief.get("Workspace"), "inherit")

        prompt = brief.get("Prompt", "")
        self.assertIn("<role_and_objective>", prompt)
        self.assertIn("<context_pointers>", prompt)
        self.assertIn("<architectural_seam>", prompt)
        self.assertIn("<verification_gate>", prompt)
        self.assertIn("<strict_guardrails>", prompt)
        self.assertIn("<completion_protocol>", prompt)

        self.assertIn(".scratch/guarded-pipeline/spec.md#L61-L84", prompt)
        self.assertIn("skills/implement-spec/SKILL.md#two_stage_swarm_dispatch", prompt)
        self.assertIn("BUILDER_GREEN", prompt)
        self.assertIn("send_message", prompt)
        self.assertNotIn("agentapi_client", prompt)
        self.assertNotIn("connectrpc", prompt.lower())

    def test_swarm_01_functional_stage2_active_worker_brief(self):
        """
        // Scenario: [SWARM-01] Functional generation of Stage 2 Active Worker Brief
        with Three-Tag Contract (<original_task>, <prior_attempt>, <instructions>), pristine context, and zero IPC.
        """
        self.assertIsNotNone(
            build_in_band_stage2_active_worker_brief,
            "build_in_band_stage2_active_worker_brief must be implemented in execution_state.py",
        )

        ticket = {
            "id": "06",
            "title": "In-Band Two-Stage Micro-Swarm Dispatch",
            "context": ".scratch/guarded-pipeline/spec.md#L61-L84",
            "seam": "skills/implement-spec/SKILL.md#two_stage_swarm_dispatch",
            "verification": 'python3 -m unittest tests/test_guarded_pipeline.py -k "TestInBandMicroSwarm" -v',
            "path": ".scratch/guarded-pipeline/issues/06-in-band-two-stage-micro-swarm-dispatch.md",
        }

        stage1_report = {
            "ticket_id": "06",
            "stage_status": "BUILDER_GREEN",
            "summary": "Implemented in-band two-stage swarm dispatch in skills/implement-spec/SKILL.md",
            "tests_added": ["tests/test_guarded_pipeline.py"],
            "verification_record": {
                "deep": ["TestInBandMicroSwarm passing exit 0"],
                "shallow": [],
                "unverified": [],
            },
        }

        brief = build_in_band_stage2_active_worker_brief(ticket, stage1_report, feature_slug="guarded-pipeline")
        self.assertEqual(brief.get("TypeName"), "self")
        self.assertIn("06", brief.get("Role", ""))
        self.assertIn("Active Improvement Worker", brief.get("Role", ""))
        self.assertEqual(brief.get("Workspace"), "inherit")

        prompt = brief.get("Prompt", "")
        self.assertIn("<original_task>", prompt)
        self.assertIn("<prior_attempt>", prompt)
        self.assertIn("<instructions>", prompt)

        self.assertIn(stage1_report["summary"], prompt)
        self.assertRegex(prompt, r"(?i)break\s+the\s+prior\s+attempt|patch.*?in-place")
        self.assertIn("send_message", prompt)
        self.assertNotIn("agentapi_client", prompt)
        self.assertNotIn("connectrpc", prompt.lower())

    def test_swarm_02_skill_docs_coordinator_continuation_and_atomic_resolution(self):
        """
        // Scenario: [SWARM-02] Coordinator continuation mandate and atomic ticket resolution
        documented in skills/implement-spec/SKILL.md.
        """
        content = self.implement_spec_content
        self.assertIn(
            "[SWARM-02]",
            content,
            "skills/implement-spec/SKILL.md must reference scenario [SWARM-02]",
        )
        self.assertRegex(
            content,
            r"(?i)coordinator\s+continuation\s+mandate",
            "skills/implement-spec/SKILL.md must document Coordinator Continuation Mandate",
        )
        self.assertRegex(
            content,
            r"(?i)Double-Verification\s+Gate",
            "skills/implement-spec/SKILL.md must document Double-Verification Gate",
        )
        self.assertRegex(
            content,
            r"scripts/resolve-ticket\.sh\s+<ticket-id>\s+<commit-sha>|\./scripts/resolve-ticket\.sh",
            "skills/implement-spec/SKILL.md must mandate resolve-ticket.sh execution",
        )
        self.assertRegex(
            content,
            r"(?i)not\s+conclude.*?prematurely|does\s+not\s+conclude\s+its\s+turn",
            "skills/implement-spec/SKILL.md must state coordinator does not conclude turn on worker send_message",
        )

    def test_swarm_02_functional_coordinator_continuation_gate(self):
        """
        // Scenario: [SWARM-02] validate_coordinator_continuation enforces coordinator continuation:
        refuses resolution if double-verification failed or changes not committed to HEAD.
        """
        self.assertIsNotNone(
            validate_coordinator_continuation,
            "validate_coordinator_continuation must be implemented in execution_state.py",
        )

        worker_report = {
            "ticket_id": "06",
            "status": "GREEN",
            "summary": "Completed review and stress testing",
        }

        can_resolve, diag = validate_coordinator_continuation(
            ticket_id="06",
            worker_report=worker_report,
            double_verify_exit_code=1,
            committed_to_head=False,
        )
        self.assertFalse(can_resolve, "Must not allow resolution if Double-Verification Gate fails")
        self.assertIn("[SWARM-02]", diag)
        self.assertIn("Double-Verification", diag)

        can_resolve, diag = validate_coordinator_continuation(
            ticket_id="06",
            worker_report=worker_report,
            double_verify_exit_code=0,
            committed_to_head=False,
        )
        self.assertFalse(can_resolve, "Must not allow resolution if verified changes not committed to HEAD")
        self.assertIn("[SWARM-02]", diag)
        self.assertIn("commit", diag.lower())

        can_resolve, diag = validate_coordinator_continuation(
            ticket_id="06",
            worker_report=worker_report,
            double_verify_exit_code=0,
            committed_to_head=True,
        )
        self.assertTrue(can_resolve, "Must allow resolution when Double-Verification passed and committed to HEAD")
        self.assertIn("[SWARM-02]", diag)

    def test_swarm_02_coordinator_continuation_rejects_worker_failure(self):
        """
        // Scenario: [SWARM-02] validate_coordinator_continuation refuses resolution if worker
        reported failure, an error status, or unhandled exceptions.
        """
        self.assertIsNotNone(
            validate_coordinator_continuation,
            "validate_coordinator_continuation must be implemented in execution_state.py",
        )

        failed_report = {
            "ticket_id": "06",
            "status": "FAILED",
            "error": "Unhandled assertion error during stress testing",
        }
        can_resolve, diag = validate_coordinator_continuation(
            ticket_id="06",
            worker_report=failed_report,
            double_verify_exit_code=0,
            committed_to_head=True,
        )
        self.assertFalse(can_resolve, "Must not allow resolution if worker reported failure")
        self.assertIn("[SWARM-02]", diag)
        self.assertIn("failure", diag.lower())

    def test_swarm_02_coordinator_continuation_rejects_mismatched_or_invalid_report(self):
        """
        // Scenario: [SWARM-02] validate_coordinator_continuation refuses resolution for
        mismatched ticket IDs, empty ticket IDs, or invalid worker reports.
        """
        valid_report = {
            "ticket_id": "05",
            "status": "GREEN",
            "summary": "Completed review for ticket 05",
        }
        can_resolve, diag = validate_coordinator_continuation(
            ticket_id="06",
            worker_report=valid_report,
            double_verify_exit_code=0,
            committed_to_head=True,
        )
        self.assertFalse(can_resolve, "Must not allow resolution when worker report is for a different ticket")
        self.assertIn("[SWARM-02]", diag)
        self.assertIn("does not match", diag.lower())

        can_resolve, diag = validate_coordinator_continuation(
            ticket_id="",
            worker_report={"status": "GREEN"},
            double_verify_exit_code=0,
            committed_to_head=True,
        )
        self.assertFalse(can_resolve, "Must not allow resolution with empty ticket ID")
        self.assertIn("[SWARM-02]", diag)

        can_resolve, diag = validate_coordinator_continuation(
            ticket_id="06",
            worker_report={},
            double_verify_exit_code=0,
            committed_to_head=True,
        )
        self.assertFalse(can_resolve, "Must not allow resolution with empty worker report")
        self.assertIn("[SWARM-02]", diag)

    def test_swarm_01_brief_builder_validations(self):
        """
        // Scenario: [SWARM-01] Brief builders validate dictionary inputs and non-empty ticket identifiers.
        """
        self.assertIsNotNone(build_in_band_stage1_builder_brief)
        self.assertIsNotNone(build_in_band_stage2_active_worker_brief)

        with self.assertRaises(ValueError):
            build_in_band_stage1_builder_brief({}, feature_slug="test")

        with self.assertRaises(ValueError):
            build_in_band_stage1_builder_brief({"id": ""}, feature_slug="test")

        with self.assertRaises(ValueError):
            build_in_band_stage1_builder_brief({"id": "01"}, feature_slug="")

        with self.assertRaises(TypeError):
            build_in_band_stage1_builder_brief("not-a-dict", feature_slug="test")  # type: ignore[arg-type]

        with self.assertRaises(ValueError):
            build_in_band_stage2_active_worker_brief({}, {"status": "GREEN"}, feature_slug="test")

        with self.assertRaises(ValueError):
            build_in_band_stage2_active_worker_brief({"id": "01"}, {}, feature_slug="test")

        with self.assertRaises(TypeError):
            build_in_band_stage2_active_worker_brief({"id": "01"}, "not-a-dict", feature_slug="test")  # type: ignore[arg-type]

    def test_swarm_01_stage2_brief_handles_non_dict_verification_record(self):
        """
        // Scenario: [SWARM-01] build_in_band_stage2_active_worker_brief safely handles
        verification_record whether provided as dict, string, or omitted.
        """
        ticket = {
            "id": "06",
            "context": "spec.md#L61-L84",
            "seam": "skills/implement-spec/SKILL.md",
            "verification": "python3 -m unittest",
        }
        string_vrec_report = {
            "ticket_id": "06",
            "stage_status": "BUILDER_GREEN",
            "summary": "Builder finished cleanly",
            "tests_added": ["tests/test_x.py"],
            "verification_record": "Deep: passed 10 tests, Shallow: none, Unverified: none",
        }
        brief = build_in_band_stage2_active_worker_brief(ticket, string_vrec_report, feature_slug="test")
        self.assertIn("Deep: passed 10 tests", brief["Prompt"])

    def test_swarm_01_customizable_type_name(self):
        """
        // Scenario: [SWARM-01] Brief builders support caller-specified TypeName while
        defaulting to 'self'.
        """
        ticket = {
            "id": "06",
            "context": "spec.md",
            "seam": "skills/implement-spec/SKILL.md",
            "verification": "python3 -m unittest",
        }
        b1 = build_in_band_stage1_builder_brief(ticket, feature_slug="test", type_name="spec-implementer")
        self.assertEqual(b1["TypeName"], "spec-implementer")

        b2 = build_in_band_stage2_active_worker_brief(
            ticket,
            {"ticket_id": "06", "summary": "ok"},
            feature_slug="test",
            type_name="code-reviewer",
        )
        self.assertEqual(b2["TypeName"], "code-reviewer")

    def test_swarm_02_atomic_resolution_execution(self):
        """
        // Scenario: [SWARM-02] scripts/resolve-ticket.sh atomically updates ticket status
        to 'resolved' on disk and updates task-graph.md.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            scratch_feat = tmp_path / ".scratch" / "atomic-resolve"
            issues_dir = scratch_feat / "issues"
            issues_dir.mkdir(parents=True)

            t1 = issues_dir / "06-swarm-dispatch.md"
            t1.write_text(
                "# 06: In-Band Two-Stage Micro-Swarm Dispatch\n\n**Status:** in-progress\n**Blocked by:** 04\n",
                encoding="utf-8",
            )

            task_graph = scratch_feat / "task-graph.md"
            task_graph.write_text(
                "# Task Graph\n\n"
                "| Ticket | Title | Blocked by | Status |\n"
                "|---|---|---|---|\n"
                "| 06 | In-Band Two-Stage Micro-Swarm Dispatch | 04 | 🟡 in-progress |\n\n"
                "```mermaid\ngraph TD\n  04 --> 06\n  class 06 in-progress;\n```\n",
                encoding="utf-8",
            )

            session_file = scratch_feat / "session.json"
            session_file.write_text(
                json.dumps({
                    "feature": "atomic-resolve",
                    "createdAt": "2026-10-29T00:00:00Z",
                    "executionMode": "guarded-pipeline",
                }),
                encoding="utf-8",
            )

            state_file = scratch_feat / "execution-state.json"
            state_file.write_text(
                json.dumps({
                    "ticketId": "06",
                    "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
                    "stages": {
                        "1_preflight": "COMPLETED",
                        "2_builder": "COMPLETED",
                        "3_adaptive_review": "COMPLETED",
                        "4_double_verification": "COMPLETED",
                        "5_commit_and_resolve": "IN_PROGRESS",
                    },
                    "updatedAt": "2026-10-29T00:00:00Z",
                }),
                encoding="utf-8",
            )

            res = subprocess.run(
                [
                    "python3",
                    str(REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"),
                    "06",
                    "commit_abc123",
                    "--tracker-dir",
                    str(issues_dir),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"resolve_ticket must succeed: {res.stderr}")

            t1_after = t1.read_text(encoding="utf-8")
            self.assertIn("**Status:** resolved", t1_after)
            self.assertNotIn("in-progress", t1_after)

            tg_after = task_graph.read_text(encoding="utf-8")
            self.assertIn("✅ resolved", tg_after)


try:
    from scripts.internal.execution_state import handle_subagent_error
except ImportError:
    handle_subagent_error = None  # type: ignore[assignment]


class TestSubagentCrashResilience(unittest.TestCase):
    """
    [ERR-SWARM-01] Ephemeral subagent crash or git working tree index lock handling.

    Tests the public seam `handle_subagent_error` in
    scripts/internal/execution_state.py for:
    - Detecting and safely removing stale .git/index.lock files
    - Reverting corrupted staged index on subagent crash
    - Emitting a structured diagnostic failure record
    - Signalling retry eligibility (up to 1 retry)
    - Never corrupting the git working tree
    """

    def setUp(self) -> None:
        self.assertIsNotNone(
            handle_subagent_error,
            "handle_subagent_error must be implemented in scripts/internal/execution_state.py",
        )
        self.tmp = tempfile.mkdtemp()
        self.tmp_path = Path(self.tmp)
        subprocess.run(["git", "init"], cwd=self.tmp_path, check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "agent@test.local"],
            cwd=self.tmp_path, check=True, capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Agent Test"],
            cwd=self.tmp_path, check=True, capture_output=True,
        )
        baseline = self.tmp_path / "readme.txt"
        baseline.write_text("baseline content\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.tmp_path, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "initial"],
            cwd=self.tmp_path, check=True, capture_output=True,
        )

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _git_root(self) -> Path:
        return self.tmp_path

    def _index_lock_path(self) -> Path:
        return self.tmp_path / ".git" / "index.lock"

    def test_err_swarm_01_index_lock_detected_and_removed(self) -> None:
        """
        [ERR-SWARM-01] Stale .git/index.lock file is detected and safely removed;
        structured diagnostic record is emitted; retry is signalled.
        """
        lock_file = self._index_lock_path()
        lock_file.write_text("LOCK\n", encoding="utf-8")
        self.assertTrue(lock_file.exists(), "Precondition: index.lock must exist")

        result = handle_subagent_error(
            git_root=self._git_root(),
            ticket_id="07",
            stage="STAGE_2_BUILDER",
            error_context={"reason": "subagent_crash", "retry_count": 0},
        )

        self.assertFalse(lock_file.exists(), "handle_subagent_error must remove stale index.lock")
        self.assertIsInstance(result, dict, "handle_subagent_error must return a dict diagnostic record")
        self.assertIn("tag", result, "Diagnostic record must include 'tag' key")
        self.assertEqual(result["tag"], "[ERR-SWARM-01]", "Diagnostic tag must be '[ERR-SWARM-01]'")
        self.assertIn("ticket_id", result, "Diagnostic record must include 'ticket_id'")
        self.assertEqual(result["ticket_id"], "07")
        self.assertIn("stage", result, "Diagnostic record must include 'stage'")
        self.assertIn("retry_eligible", result, "Diagnostic record must include 'retry_eligible'")
        self.assertTrue(result["retry_eligible"], "Must signal retry eligible on first crash (retry_count=0)")
        self.assertIn("index_lock_removed", result, "Diagnostic must record whether lock was removed")
        self.assertTrue(result["index_lock_removed"])
        self.assertIn("message", result, "Diagnostic must include a human-readable message")
        self.assertIn("[ERR-SWARM-01]", result["message"])

    def test_err_swarm_01_retry_exhausted_after_one_retry(self) -> None:
        """
        [ERR-SWARM-01] After 1 prior retry (retry_count=1), retry_eligible is False,
        tripping the verification circuit breaker.
        """
        result = handle_subagent_error(
            git_root=self._git_root(),
            ticket_id="07",
            stage="STAGE_2_BUILDER",
            error_context={"reason": "subagent_crash", "retry_count": 1},
        )

        self.assertIsInstance(result, dict)
        self.assertIn("retry_eligible", result)
        self.assertFalse(result["retry_eligible"], "Must not signal retry when retry_count >= 1 (circuit breaker)")
        self.assertIn("tag", result)
        self.assertEqual(result["tag"], "[ERR-SWARM-01]")

    def test_err_swarm_01_no_lock_file_still_returns_diagnostic(self) -> None:
        """
        [ERR-SWARM-01] When no index.lock is present (clean subagent crash with no
        git contention), handle_subagent_error still returns a valid diagnostic with
        index_lock_removed=False and correct retry_eligible logic.
        """
        lock_file = self._index_lock_path()
        self.assertFalse(lock_file.exists(), "Precondition: no index.lock present")

        result = handle_subagent_error(
            git_root=self._git_root(),
            ticket_id="07",
            stage="STAGE_3_ADAPTIVE_REVIEW",
            error_context={"reason": "unhandled_exception", "retry_count": 0},
        )

        self.assertIsInstance(result, dict)
        self.assertEqual(result["tag"], "[ERR-SWARM-01]")
        self.assertFalse(result["index_lock_removed"], "No lock file present means nothing was removed")
        self.assertTrue(result["retry_eligible"])
        self.assertEqual(result["ticket_id"], "07")
        self.assertFalse(lock_file.exists(), "Working tree must remain uncorrupted")

    def test_err_swarm_01_working_tree_not_corrupted(self) -> None:
        """
        [ERR-SWARM-01] After handle_subagent_error, the git working tree is intact
        (git status exits 0 and the baseline file is accessible).
        """
        lock_file = self._index_lock_path()
        lock_file.write_text("LOCK\n", encoding="utf-8")

        handle_subagent_error(
            git_root=self._git_root(),
            ticket_id="07",
            stage="STAGE_2_BUILDER",
            error_context={"reason": "subagent_crash", "retry_count": 0},
        )

        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=self._git_root(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(status.returncode, 0, "git status must exit 0 after handle_subagent_error")

    def test_err_swarm_01_structured_diagnostic_schema(self) -> None:
        """
        [ERR-SWARM-01] Diagnostic record emitted by handle_subagent_error satisfies
        the required schema: tag, ticket_id, stage, retry_eligible, index_lock_removed,
        message fields are all present and correctly typed.
        """
        result = handle_subagent_error(
            git_root=self._git_root(),
            ticket_id="07",
            stage="STAGE_2_BUILDER",
            error_context={"reason": "git_index_lock", "retry_count": 0},
        )

        self.assertIsInstance(result["tag"], str)
        self.assertIsInstance(result["ticket_id"], str)
        self.assertIsInstance(result["stage"], str)
        self.assertIsInstance(result["retry_eligible"], bool)
        self.assertIsInstance(result["index_lock_removed"], bool)
        self.assertIsInstance(result["message"], str)


class TestAntiTautologyGate(unittest.TestCase):
    """
    Unit test suite for Anti-Tautology Invariant & Scenario Traceability Gate.
    Covers Ticket 08: [TAUT-01], [TAUT-02], and [ERR-TAUT-01].
    """

    def setUp(self) -> None:
        self.assertIsNotNone(
            validate_test_scenario_tags,
            "scripts/internal/verify_spec.py#validate_test_scenario_tags must be defined and importable",
        )
        self.spec_file = REPO_ROOT / ".scratch" / "guarded-pipeline" / "spec.md"
        self.assertTrue(self.spec_file.is_file(), "guarded-pipeline spec.md must exist")

    def test_taut_01_mandatory_scenario_tagging_in_test_cases(self) -> None:
        """
        // Scenario: [TAUT-01] Mandatory living spec scenario tagging in test implementations
        Verifies that test cases explicitly citing valid Living Spec scenario tags
        pass validation with valid: True and matched tags.
        """
        valid_python_test = '''
import unittest

class TestFeature(unittest.TestCase):
    def test_first_behavior(self):
        """
        // Scenario: [TAUT-01] Mandatory living spec scenario tagging in test implementations
        """
        result = 2 + 2
        self.assertEqual(result, 4)

    # Scenario: [TAUT-02]
    def test_second_behavior(self):
        output = str(123)
        self.assertEqual(output, "123")
'''
        result = validate_test_scenario_tags(
            test_contents={"tests/test_sample.py": valid_python_test},
            spec_file=self.spec_file,
        )

        self.assertIsInstance(result, dict)
        self.assertTrue(result["valid"], f"Validation failed unexpectedly: {result.get('errors')}")
        self.assertEqual(len(result["untagged_cases"]), 0)
        self.assertEqual(len(result["invalid_tags"]), 0)
        self.assertEqual(len(result["tautological_assertions"]), 0)
        self.assertIn("TAUT-01", result["matched_tags"])
        self.assertIn("TAUT-02", result["matched_tags"])

    def test_taut_01_supports_python_and_typescript_comment_styles(self) -> None:
        """
        // Scenario: [TAUT-01] Mandatory living spec scenario tagging in test implementations
        Verifies that both Python and TypeScript comment syntax (// Scenario, # Scenario,
        docstrings, and test descriptions) are recognized.
        """
        valid_ts_test = '''
import { describe, it, expect } from 'vitest';

describe('Feature Suite', () => {
    // Scenario: [TAUT-01]
    it('exercises external behavior correctly', () => {
        const val = 10 * 2;
        expect(val).toBe(20);
    });

    it('[TAUT-02] Rejection of untagged or tautological suites', () => {
        const flag = false;
        expect(flag).toBe(false);
    });
});
'''
        result = validate_test_scenario_tags(
            test_contents={"src/__tests__/feature.test.ts": valid_ts_test},
            spec_file=self.spec_file,
        )

        self.assertTrue(result["valid"], f"TypeScript test validation failed: {result.get('errors')}")
        self.assertIn("TAUT-01", result["matched_tags"])
        self.assertIn("TAUT-02", result["matched_tags"])

    def test_taut_02_rejection_of_untagged_test_suite(self) -> None:
        """
        // Scenario: [TAUT-02] Double-Verification Gate rejection of untagged or tautological test suites
        Verifies that any test suite containing an untagged test case is rejected with valid: False
        and untagged_cases details.
        """
        untagged_python_test = '''
import unittest

class TestUntagged(unittest.TestCase):
    def test_tagged(self):
        """
        // Scenario: [TAUT-01]
        """
        self.assertEqual(1 + 1, 2)

    def test_unanchored_omission(self):
        self.assertEqual(2 * 3, 6)
'''
        result = validate_test_scenario_tags(
            test_contents={"tests/test_untagged.py": untagged_python_test},
            spec_file=self.spec_file,
        )

        self.assertFalse(result["valid"], "Must reject test suite containing untagged test cases")
        self.assertGreaterEqual(len(result["untagged_cases"]), 1)
        untagged_entry = result["untagged_cases"][0]
        self.assertEqual(untagged_entry["test_name"], "test_unanchored_omission")
        self.assertIn("test_untagged.py", untagged_entry["file"])
        self.assertTrue(any("Untagged" in err for err in result["errors"]))

    def test_taut_02_rejection_of_tautological_assertions_python(self) -> None:
        """
        // Scenario: [TAUT-02] Double-Verification Gate rejection of untagged or tautological test suites
        Verifies that self-referential tautological assertions (e.g. assertEqual(x, x),
        assertTrue(True), assert True) in Python test files are rejected.
        """
        tautological_test = '''
import unittest

class TestTautology(unittest.TestCase):
    def test_tautological_assert_equal(self):
        """
        // Scenario: [TAUT-01]
        """
        x = 42
        self.assertEqual(x, x)

    def test_tautological_assert_true(self):
        """
        // Scenario: [TAUT-02]
        """
        self.assertTrue(True)
'''
        result = validate_test_scenario_tags(
            test_contents={"tests/test_tautology.py": tautological_test},
            spec_file=self.spec_file,
        )

        self.assertFalse(result["valid"], "Must reject test suite containing tautological assertions")
        self.assertGreaterEqual(len(result["tautological_assertions"]), 2)
        reasons = [item["reason"] for item in result["tautological_assertions"]]
        self.assertTrue(any("identical" in r.lower() or "tautolog" in r.lower() for r in reasons))

    def test_taut_02_rejection_of_tautological_assertions_typescript(self) -> None:
        """
        // Scenario: [TAUT-02] Double-Verification Gate rejection of untagged or tautological test suites
        Verifies that self-referential assertions in TypeScript test files (e.g. expect(x).toBe(x),
        expect(true).toBe(true)) are rejected.
        """
        tautological_ts = '''
import { it, expect } from 'vitest';

it('[TAUT-01] tautological test', () => {
    const status = 'ok';
    expect(status).toBe(status);
});

it('[TAUT-02] constant boolean tautology', () => {
    expect(true).toBe(true);
});
'''
        result = validate_test_scenario_tags(
            test_contents={"tests/tautology.test.ts": tautological_ts},
            spec_file=self.spec_file,
        )

        self.assertFalse(result["valid"], "Must reject TypeScript tests containing tautological assertions")
        self.assertGreaterEqual(len(result["tautological_assertions"]), 2)

    def test_err_taut_01_rejection_of_hallucinated_scenario_tags(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies that test cases citing scenario tags that do not exist in the target specification
        are flagged as invalid traceability references and rejected.
        """
        hallucinated_test = '''
import unittest

class TestHallucination(unittest.TestCase):
    def test_invented_tag(self):
        """
        // Scenario: [NONEXISTENT-99] Hallucinated scenario
        """
        self.assertEqual(len([]), 0)
'''
        result = validate_test_scenario_tags(
            test_contents={"tests/test_hallucinated.py": hallucinated_test},
            spec_file=self.spec_file,
        )

        self.assertFalse(result["valid"], "Must reject unrecognized scenario tags")
        self.assertGreaterEqual(len(result["invalid_tags"]), 1)
        invalid_entry = result["invalid_tags"][0]
        self.assertEqual(invalid_entry["tag"], "NONEXISTENT-99")
        self.assertIn("spec.md", invalid_entry["reason"])
        self.assertIn("NONEXISTENT-99", result["unmatched_tags"])
        self.assertTrue(any("NONEXISTENT-99" in err for err in result["errors"]))

    def test_taut_02_cli_interface_exit_codes(self) -> None:
        """
        // Scenario: [TAUT-02] Double-Verification Gate rejection of untagged or tautological test suites
        Verifies that the CLI entrypoints (python3 scripts/internal/verify_spec.py validate-tags
        and scripts/verify-spec.sh --validate-tags) return exit code 0 for valid suites, exit code 1
        for invalid suites, and emit structured JSON with --json.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            valid_file = tmp_path / "test_valid.py"
            valid_file.write_text(
                'import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        """\n        // Scenario: [TAUT-01]\n        """\n        self.assertEqual(1, 1 + 0)\n',
                encoding="utf-8",
            )
            invalid_file = tmp_path / "test_invalid.py"
            invalid_file.write_text(
                'import unittest\nclass T(unittest.TestCase):\n    def test_b(self):\n        self.assertEqual(1, 1 + 0)\n',
                encoding="utf-8",
            )

            # Test 1: Valid test file exits 0
            proc_valid = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "internal" / "verify_spec.py"),
                    "validate-tags",
                    str(valid_file),
                    "--spec",
                    str(self.spec_file),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_valid.returncode, 0, f"Valid test must exit 0: {proc_valid.stderr}")
            self.assertIn("Passed", proc_valid.stdout)

            # Test 2: Invalid untagged file exits 1
            proc_invalid = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "internal" / "verify_spec.py"),
                    "validate-tags",
                    str(invalid_file),
                    "--spec",
                    str(self.spec_file),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_invalid.returncode, 1, "Untagged test must exit 1")
            self.assertIn("Untagged", proc_invalid.stderr)

            # Test 3: Structured JSON payload with --json
            proc_json = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "internal" / "verify_spec.py"),
                    "validate-tags",
                    str(invalid_file),
                    "--spec",
                    str(self.spec_file),
                    "--json",
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_json.returncode, 1)
            payload = json.loads(proc_json.stdout)
            self.assertFalse(payload["valid"])
            self.assertIn("untagged_cases", payload)

            # Test 4: scripts/verify-spec.sh wrapper forwarding --validate-tags
            proc_sh = subprocess.run(
                [
                    str(REPO_ROOT / "scripts" / "verify-spec.sh"),
                    "--validate-tags",
                    str(valid_file),
                    "--spec",
                    str(self.spec_file),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_sh.returncode, 0, f"verify-spec.sh wrapper must exit 0: {proc_sh.stderr}")

class TestCircuitBreakerEngine(unittest.TestCase):
    """
    Unit test suite for Multi-Tier Circuit Breaker Engine per Track 40 Guarded Swarm Pipeline.
    Covers Ticket 10:
    - [BREAKER-01]: Two-cycle verification failure circuit breaker, halting the pipeline,
      recording ESCALATION_VERIFICATION_FAILURE in session.json, and detailing compiler/test failures.
    - [BREAKER-02]: Git merge collision and dirty working tree circuit breaker, halting immediately
      on conflict detection, preserving workspace state, and prompting manual operator resolution.
    """

    def setUp(self) -> None:
        self.implement_spec_skill = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.assertTrue(self.implement_spec_skill.is_file(), "skills/implement-spec/SKILL.md must exist")
        self.implement_spec_content = self.implement_spec_skill.read_text(encoding="utf-8")
        self.tmp = tempfile.mkdtemp()
        self.tmp_path = Path(self.tmp)

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create_session_scratch(self) -> Path:
        scratch_dir = self.tmp_path / ".scratch" / "guarded-feature"
        scratch_dir.mkdir(parents=True, exist_ok=True)
        session_file = scratch_dir / "session.json"
        session_file.write_text(
            json.dumps(
                {
                    "feature": "guarded-feature",
                    "executionMode": "guarded-pipeline",
                    "integrationBranch": "feat/spec-guarded-feature",
                    "updatedAt": "2026-10-29T00:00:00Z",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        return scratch_dir

    def _create_git_repo(self) -> Path:
        repo_dir = self.tmp_path / "repo"
        repo_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "breaker@test.local"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Breaker Test"], cwd=repo_dir, check=True, capture_output=True)
        readme = repo_dir / "README.md"
        readme.write_text("# Initial\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "initial"], cwd=repo_dir, check=True, capture_output=True)
        return repo_dir

    def test_breaker_01_skill_documentation(self) -> None:
        """
        // Scenario: [BREAKER-01] Two-cycle verification failure circuit breaker
        documented in skills/implement-spec/SKILL.md at seam id="circuit_breaker_protocol".
        """
        content = self.implement_spec_content
        self.assertIn(
            "[BREAKER-01]",
            content,
            "skills/implement-spec/SKILL.md must reference scenario [BREAKER-01]",
        )
        self.assertRegex(
            content,
            r'id="circuit_breaker_protocol"|#circuit_breaker_protocol',
            "skills/implement-spec/SKILL.md must contain seam anchor 'circuit_breaker_protocol'",
        )
        self.assertRegex(
            content,
            r"(?i)Circuit\s+Breaker\s+1",
            "skills/implement-spec/SKILL.md must document Circuit Breaker 1",
        )
        self.assertIn(
            "ESCALATION_VERIFICATION_FAILURE",
            content,
            "skills/implement-spec/SKILL.md must reference 'ESCALATION_VERIFICATION_FAILURE'",
        )
        self.assertRegex(
            content,
            r"(?i)Double-Verification\s+Gate.*?2\s+(?:consecutive\s+)?cycles",
            "skills/implement-spec/SKILL.md must document halting after 2 consecutive verification failure cycles",
        )

    def test_breaker_01_two_cycle_failure_trips_circuit_breaker(self) -> None:
        """
        // Scenario: [BREAKER-01] Two-cycle verification failure circuit breaker
        trips when ticket fails Double-Verification Gate after 2 consecutive cycles,
        halting pipeline, recording ESCALATION_VERIFICATION_FAILURE in session.json,
        and returning detailed compiler/test diagnostics.
        """
        self.assertIsNotNone(
            evaluate_verification_circuit_breaker,
            "evaluate_verification_circuit_breaker must be implemented in scripts/internal/execution_state.py",
        )
        scratch_dir = self._create_session_scratch()
        failure_trace = "AssertionError: Expected exit 0 but got 1 in tests/test_core.py"

        tripped, payload, diag = evaluate_verification_circuit_breaker(
            scratch_dir=scratch_dir,
            ticket_id="10",
            cycle_count=2,
            test_exit_code=1,
            compiler_exit_code=0,
            failure_output=failure_trace,
        )

        self.assertTrue(tripped, "Circuit Breaker 1 must trip after 2 consecutive verification failures")
        self.assertEqual(payload.get("breaker"), 1)
        self.assertEqual(payload.get("reason"), "ESCALATION_VERIFICATION_FAILURE")
        self.assertIn("AssertionError", diag)
        self.assertIn("ESCALATION_VERIFICATION_FAILURE", diag)

        # Verify session.json updated on disk
        session_data = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session_data.get("escalation"), "ESCALATION_VERIFICATION_FAILURE")
        self.assertTrue(session_data.get("circuitBreaker", {}).get("tripped"))
        self.assertEqual(session_data.get("circuitBreaker", {}).get("breaker"), 1)
        self.assertEqual(
            session_data.get("circuitBreaker", {}).get("details", {}).get("failure_output"),
            failure_trace,
        )

    def test_breaker_01_single_cycle_failure_does_not_trip_circuit_breaker(self) -> None:
        """
        // Scenario: [BREAKER-01] Verification failure on cycle 1 does not trip
        Circuit Breaker 1 and signals retry eligibility for Stage 2 Active Worker.
        """
        self.assertIsNotNone(evaluate_verification_circuit_breaker)
        scratch_dir = self._create_session_scratch()

        tripped, payload, diag = evaluate_verification_circuit_breaker(
            scratch_dir=scratch_dir,
            ticket_id="10",
            cycle_count=1,
            test_exit_code=1,
            compiler_exit_code=0,
            failure_output="Test failed on cycle 1",
        )

        self.assertFalse(tripped, "Circuit Breaker 1 must not trip on single cycle failure (count 1 < 2)")
        self.assertTrue(payload.get("retry_eligible"), "Single cycle failure must remain retry-eligible")
        session_data = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertNotIn("circuitBreaker", session_data, "session.json must not record tripped breaker on cycle 1")

    def test_breaker_01_clean_verification_does_not_trip(self) -> None:
        """
        // Scenario: [BREAKER-01] Clean verification exit code 0 does not trip Circuit Breaker 1.
        """
        self.assertIsNotNone(evaluate_verification_circuit_breaker)
        scratch_dir = self._create_session_scratch()

        tripped, payload, diag = evaluate_verification_circuit_breaker(
            scratch_dir=scratch_dir,
            ticket_id="10",
            cycle_count=2,
            test_exit_code=0,
            compiler_exit_code=0,
        )

        self.assertFalse(tripped, "Clean verification must not trip circuit breaker")
        self.assertFalse(payload.get("tripped"))

    def test_breaker_02_skill_documentation(self) -> None:
        """
        // Scenario: [BREAKER-02] Git merge collision and dirty working tree circuit breaker
        documented in skills/implement-spec/SKILL.md at seam id="circuit_breaker_protocol".
        """
        content = self.implement_spec_content
        self.assertIn(
            "[BREAKER-02]",
            content,
            "skills/implement-spec/SKILL.md must reference scenario [BREAKER-02]",
        )
        self.assertRegex(
            content,
            r"(?i)Circuit\s+Breaker\s+2",
            "skills/implement-spec/SKILL.md must document Circuit Breaker 2",
        )
        self.assertRegex(
            content,
            r"(?i)merge\s+conflict|dirty\s+working\s+tree|index\s+lock",
            "skills/implement-spec/SKILL.md must document merge conflict, dirty working tree, or index lock triggers",
        )
        self.assertRegex(
            content,
            r"(?i)preserve[s]?\s+(?:local\s+)?workspace\s+state",
            "skills/implement-spec/SKILL.md must mandate preserving local workspace state",
        )
        self.assertRegex(
            content,
            r"(?i)prompt[s]?\s+.*?(?:manual\s+)?operator\s+resolution",
            "skills/implement-spec/SKILL.md must prompt manual operator resolution",
        )

    def test_breaker_02_git_merge_conflict_halts_pipeline(self) -> None:
        """
        // Scenario: [BREAKER-02] Unresolved git merge conflict activates Circuit Breaker 2,
        preserves workspace state with conflict markers intact, and prompts manual operator resolution.
        """
        self.assertIsNotNone(
            evaluate_git_collision_circuit_breaker,
            "evaluate_git_collision_circuit_breaker must be implemented in scripts/internal/execution_state.py",
        )
        repo_dir = self._create_git_repo()
        scratch_dir = self._create_session_scratch()

        # Create a conflicting branch and merge conflict
        subprocess.run(["git", "checkout", "-b", "conflict-branch"], cwd=repo_dir, check=True, capture_output=True)
        conflicted_file = repo_dir / "conflict.txt"
        conflicted_file.write_text("branch edit\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "branch commit"], cwd=repo_dir, check=True, capture_output=True)

        branch_proc = subprocess.run(["git", "branch"], cwd=repo_dir, capture_output=True, text=True)
        main_branch = "master" if "master" in branch_proc.stdout else "main"
        subprocess.run(["git", "checkout", main_branch], cwd=repo_dir, check=True, capture_output=True)
        conflicted_file.write_text("main edit\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "main commit"], cwd=repo_dir, check=True, capture_output=True)

        # Trigger merge conflict
        subprocess.run(["git", "merge", "conflict-branch"], cwd=repo_dir, capture_output=True)

        tripped, payload, diag = evaluate_git_collision_circuit_breaker(
            git_root=repo_dir,
            scratch_dir=scratch_dir,
        )

        self.assertTrue(tripped, "Circuit Breaker 2 must trip on git merge conflict")
        self.assertEqual(payload.get("breaker"), 2)
        self.assertEqual(payload.get("collision_type"), "merge_conflict")
        self.assertIn("merge conflict", diag.lower())
        self.assertIn("operator", diag.lower())

        # Local workspace state must be preserved
        self.assertTrue(conflicted_file.is_file(), "Conflicted file must remain in workspace")
        self.assertIn("<<<<<<<", conflicted_file.read_text(encoding="utf-8"), "Conflict markers must be preserved")

        # session.json must record Circuit Breaker 2
        session_data = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertTrue(session_data.get("circuitBreaker", {}).get("tripped"))
        self.assertEqual(session_data.get("circuitBreaker", {}).get("breaker"), 2)

    def test_breaker_02_dirty_working_tree_collision_halts_pipeline(self) -> None:
        """
        // Scenario: [BREAKER-02] Uncommitted working tree collision activates Circuit Breaker 2
        and preserves uncommitted files on disk.
        """
        self.assertIsNotNone(evaluate_git_collision_circuit_breaker)
        repo_dir = self._create_git_repo()
        scratch_dir = self._create_session_scratch()

        uncommitted = repo_dir / "uncommitted.txt"
        uncommitted.write_text("dirty edits in workspace\n", encoding="utf-8")

        tripped, payload, diag = evaluate_git_collision_circuit_breaker(
            git_root=repo_dir,
            scratch_dir=scratch_dir,
            allow_dirty=False,
        )

        self.assertTrue(tripped, "Circuit Breaker 2 must trip on dirty working tree")
        self.assertEqual(payload.get("breaker"), 2)
        self.assertEqual(payload.get("collision_type"), "dirty_working_tree")
        self.assertIn("dirty", diag.lower())
        self.assertTrue(uncommitted.is_file(), "Uncommitted file must remain preserved in working tree")

    def test_breaker_02_index_lock_collision_halts_pipeline(self) -> None:
        """
        // Scenario: [BREAKER-02] Git index lock collision activates Circuit Breaker 2
        and prompts operator resolution.
        """
        self.assertIsNotNone(evaluate_git_collision_circuit_breaker)
        repo_dir = self._create_git_repo()
        scratch_dir = self._create_session_scratch()

        lock_file = repo_dir / ".git" / "index.lock"
        lock_file.write_text("LOCKED\n", encoding="utf-8")

        tripped, payload, diag = evaluate_git_collision_circuit_breaker(
            git_root=repo_dir,
            scratch_dir=scratch_dir,
        )

        self.assertTrue(tripped, "Circuit Breaker 2 must trip on index.lock")
        self.assertEqual(payload.get("breaker"), 2)
        self.assertEqual(payload.get("collision_type"), "index_lock")
        self.assertTrue(lock_file.is_file(), "Lock file state preserved for operator inspection")

    def test_breaker_02_clean_working_tree_passes(self) -> None:
        """
        // Scenario: [BREAKER-02] Clean working tree with no conflicts or uncommitted changes does not trip Circuit Breaker 2.
        """
        self.assertIsNotNone(evaluate_git_collision_circuit_breaker)
        repo_dir = self._create_git_repo()
        scratch_dir = self._create_session_scratch()

        tripped, payload, diag = evaluate_git_collision_circuit_breaker(
            git_root=repo_dir,
            scratch_dir=scratch_dir,
        )

        self.assertFalse(tripped, "Clean working tree must not trip circuit breaker")
        self.assertFalse(payload.get("tripped"))

    def test_breaker_02_worktree_index_lock_halts_pipeline(self) -> None:
        """
        // Scenario: [BREAKER-02] Git index lock in isolated git worktree activates Circuit Breaker 2.
        """
        self.assertIsNotNone(evaluate_git_collision_circuit_breaker)
        repo_dir = self._create_git_repo()
        scratch_dir = self._create_session_scratch()

        worktree_dir = self.tmp_path / "wt-isolated"
        subprocess.run(
            ["git", "worktree", "add", "-b", "wt-isolated-branch", str(worktree_dir)],
            cwd=repo_dir,
            check=True,
            capture_output=True,
        )
        self.assertTrue((worktree_dir / ".git").is_file(), "Worktree .git must be a file reference")

        # Resolve worktree index.lock location via git rev-parse
        git_path_proc = subprocess.run(
            ["git", "rev-parse", "--git-path", "index.lock"],
            cwd=worktree_dir,
            capture_output=True,
            text=True,
            check=True,
        )
        lock_file = Path(git_path_proc.stdout.strip())
        if not lock_file.is_absolute():
            lock_file = worktree_dir / lock_file
        lock_file.write_text("WORKTREE_LOCKED\n", encoding="utf-8")

        tripped, payload, diag = evaluate_git_collision_circuit_breaker(
            git_root=worktree_dir,
            scratch_dir=scratch_dir,
        )

        self.assertTrue(tripped, "Circuit Breaker 2 must trip on worktree index.lock")
        self.assertEqual(payload.get("breaker"), 2)
        self.assertEqual(payload.get("collision_type"), "index_lock")
        self.assertTrue(lock_file.is_file(), "Worktree lock file state preserved for operator inspection")

    def test_breaker_02_git_error_halts_pipeline(self) -> None:
        """
        // Scenario: [BREAKER-02] Fatal git repository failure trips Circuit Breaker 2 rather than falsely reporting clean.
        """
        self.assertIsNotNone(evaluate_git_collision_circuit_breaker)
        non_git_dir = self.tmp_path / "not-a-git-repo"
        non_git_dir.mkdir(parents=True, exist_ok=True)
        scratch_dir = self._create_session_scratch()

        tripped, payload, diag = evaluate_git_collision_circuit_breaker(
            git_root=non_git_dir,
            scratch_dir=scratch_dir,
        )

        self.assertTrue(tripped, "Circuit Breaker 2 must trip when git status encounters fatal error")
        self.assertEqual(payload.get("breaker"), 2)
        self.assertEqual(payload.get("collision_type"), "git_error")
        self.assertIn("error", diag.lower())

    def test_breaker_02_allow_dirty_flag_permits_uncommitted_changes(self) -> None:
        """
        // Scenario: [BREAKER-02] allow_dirty flag permits uncommitted workspace changes without tripping Circuit Breaker 2.
        """
        self.assertIsNotNone(evaluate_git_collision_circuit_breaker)
        repo_dir = self._create_git_repo()
        scratch_dir = self._create_session_scratch()

        dirty_file = repo_dir / "allowed_dirty.txt"
        dirty_file.write_text("allowed dirty edits\n", encoding="utf-8")

        tripped, payload, diag = evaluate_git_collision_circuit_breaker(
            git_root=repo_dir,
            scratch_dir=scratch_dir,
            allow_dirty=True,
        )

        self.assertFalse(tripped, "allow_dirty=True must not trip Circuit Breaker 2 on dirty working tree")
        self.assertFalse(payload.get("tripped"))

    def test_breaker_01_missing_session_creates_minimal_anchor_and_records_escalation(self) -> None:
        """
        // Scenario: [BREAKER-01] Missing session.json creates minimal session anchor and records escalation without FileNotFoundError.
        """
        self.assertIsNotNone(evaluate_verification_circuit_breaker)
        scratch_dir = self.tmp_path / ".scratch" / "fresh-feature"
        scratch_dir.mkdir(parents=True, exist_ok=True)

        tripped, payload, diag = evaluate_verification_circuit_breaker(
            scratch_dir=scratch_dir,
            ticket_id="10",
            cycle_count=2,
            test_exit_code=1,
            compiler_exit_code=0,
            failure_output="Test failed on cycle 2",
        )

        self.assertTrue(tripped)
        session_file = scratch_dir / "session.json"
        self.assertTrue(session_file.is_file(), "Minimal session.json must be created")
        session_data = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertEqual(session_data.get("escalation"), "ESCALATION_VERIFICATION_FAILURE")
        self.assertTrue(session_data.get("circuitBreaker", {}).get("tripped"))


class TestCircuitBreakerResumption(unittest.TestCase):
    """
    Unit test suite for Circuit Breaker 3 (Blocking Evaluation Findings) and
    Idempotent Resumption State per Track 40 Guarded Swarm Pipeline.
    Covers Ticket 11:
    - [BREAKER-03]: Blocking evaluation findings circuit breaker, halting feature progression
      and prohibiting PR generation when audit reports un-remediated Critical or High findings.
    - [EDGE-BREAKER-01]: Idempotent state preservation and resumption on circuit breaker trip,
      allowing the operator to fix issues and resume /implement-spec without re-executing resolved tickets.
    """

    def setUp(self) -> None:
        self.implement_spec_skill = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.assertTrue(self.implement_spec_skill.is_file(), "skills/implement-spec/SKILL.md must exist")
        self.implement_spec_content = self.implement_spec_skill.read_text(encoding="utf-8")
        self.tmp = tempfile.mkdtemp()
        self.tmp_path = Path(self.tmp)

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create_feature_scratch(self, tickets_status: Dict[str, str], tripped_breaker: Optional[int] = None) -> Path:
        scratch_dir = self.tmp_path / ".scratch" / "guarded-feature"
        issues_dir = scratch_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        session_file = scratch_dir / "session.json"
        session_data: Dict[str, Any] = {
            "feature": "guarded-feature",
            "executionMode": "guarded-pipeline",
            "integrationBranch": "feat/spec-guarded-feature",
            "createdAt": "2026-10-29T00:00:00Z",
            "updatedAt": "2026-10-29T00:00:00Z",
        }
        if tripped_breaker is not None:
            reason = (
                "ESCALATION_BLOCKING_FINDINGS"
                if tripped_breaker == 3
                else ("ESCALATION_VERIFICATION_FAILURE" if tripped_breaker == 1 else "ESCALATION_GIT_COLLISION")
            )
            session_data["circuitBreaker"] = {
                "tripped": True,
                "breaker": tripped_breaker,
                "reason": reason,
                "trippedAt": "2026-10-29T01:00:00Z",
                "prohibit_pr": (tripped_breaker == 3),
                "details": {"test": True},
            }
            session_data["escalation"] = reason

        session_file.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

        task_graph_file = scratch_dir / "task-graph.md"
        tg_lines = [
            "# Task Graph: guarded-feature\n",
            "```mermaid",
            "flowchart TD",
        ]
        for tid, status in tickets_status.items():
            tg_lines.append(f"    T{tid}[\"Ticket {tid}\"]")
            t_file = issues_dir / f"{tid}-task.md"
            t_content = f"# {tid}: Task {tid}\n\n**Status:** {status}\n**Blocked by:** none\n"
            t_file.write_text(t_content, encoding="utf-8")
        tg_lines.append("```\n")
        task_graph_file.write_text("\n".join(tg_lines), encoding="utf-8")

        return scratch_dir

    def _create_git_repo(self) -> tuple[Path, str]:
        repo_dir = self.tmp_path / "repo"
        repo_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "breaker@test.local"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Breaker Test"], cwd=repo_dir, check=True, capture_output=True)

        readme = repo_dir / "README.md"
        readme.write_text("# Initial Repo\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "initial base commit"], cwd=repo_dir, check=True, capture_output=True)

        branch_proc = subprocess.run(["git", "branch"], cwd=repo_dir, capture_output=True, text=True)
        base_branch = "master" if "master" in branch_proc.stdout else "main"

        subprocess.run(["git", "checkout", "-b", "feat/spec-guarded-feature"], cwd=repo_dir, check=True, capture_output=True)
        feature_file = repo_dir / "feature.py"
        feature_file.write_text("def ticket_01(): return 'verified'\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "feat: ticket 01 verified commit"], cwd=repo_dir, check=True, capture_output=True)

        return repo_dir, base_branch

    def test_breaker_03_skill_documentation(self) -> None:
        """
        // Scenario: [BREAKER-03] Blocking evaluation findings circuit breaker
        documented in skills/implement-spec/SKILL.md at seam id="circuit_breaker_protocol".
        """
        content = self.implement_spec_content
        self.assertIn(
            "[BREAKER-03]",
            content,
            "skills/implement-spec/SKILL.md must reference scenario [BREAKER-03]",
        )
        self.assertRegex(
            content,
            r'id="circuit_breaker_protocol"|#circuit_breaker_protocol',
            "skills/implement-spec/SKILL.md must contain seam anchor 'circuit_breaker_protocol'",
        )
        self.assertRegex(
            content,
            r"(?i)Circuit\s+Breaker\s+3",
            "skills/implement-spec/SKILL.md must document Circuit Breaker 3",
        )
        self.assertRegex(
            content,
            r"(?i)CRITICAL|HIGH",
            "skills/implement-spec/SKILL.md must specify CRITICAL or HIGH severity findings",
        )
        self.assertRegex(
            content,
            r"(?i)prohibit[s]?\s+(?:pull\s+request|PR)\s+generation|gh\s+pr\s+create",
            "skills/implement-spec/SKILL.md must document prohibiting pull request generation",
        )
        self.assertIn(
            "ESCALATION_BLOCKING_FINDINGS",
            content,
            "skills/implement-spec/SKILL.md must specify ESCALATION_BLOCKING_FINDINGS escalation key",
        )

    def test_edge_breaker_01_skill_documentation(self) -> None:
        """
        // Scenario: [EDGE-BREAKER-01] Idempotent state preservation and resumption on circuit breaker trip
        documented in skills/implement-spec/SKILL.md.
        """
        content = self.implement_spec_content
        self.assertIn(
            "[EDGE-BREAKER-01]",
            content,
            "skills/implement-spec/SKILL.md must reference scenario [EDGE-BREAKER-01]",
        )
        self.assertRegex(
            content,
            r"(?i)resum(?:e|ption)",
            "skills/implement-spec/SKILL.md must document resumption protocol",
        )
        self.assertRegex(
            content,
            r"(?i)session\.json",
            "skills/implement-spec/SKILL.md must document inspecting session.json on resumption",
        )
        self.assertRegex(
            content,
            r"(?i)task-graph\.md",
            "skills/implement-spec/SKILL.md must document inspecting task-graph.md on resumption",
        )
        self.assertRegex(
            content,
            r"(?i)without\s+re-executing|strictly\s+from\s+the\s+remaining",
            "skills/implement-spec/SKILL.md must mandate resuming without re-executing resolved tickets",
        )

    def test_breaker_03_blocking_critical_or_high_findings_trips_circuit_breaker(self) -> None:
        """
        // Scenario: [BREAKER-03] Blocking evaluation findings circuit breaker
        trips when review/audit reports FAIL with un-remediated CRITICAL or HIGH findings,
        halting feature progression, prohibiting PR generation, and recording ESCALATION_BLOCKING_FINDINGS in session.json.
        """
        self.assertIsNotNone(
            evaluate_evaluation_circuit_breaker,
            "evaluate_evaluation_circuit_breaker must be implemented in scripts/internal/execution_state.py",
        )
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        findings = [
            {"severity": "CRITICAL", "description": "Unauthenticated server action allows IDOR", "file": "actions.ts"},
            {"severity": "HIGH", "description": "Client secret exposed in frontend bundle", "file": "config.ts"},
        ]

        tripped, payload, diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="security-audit",
            verdict="FAIL",
            findings=findings,
        )

        self.assertTrue(tripped, "Circuit Breaker 3 must trip on FAIL verdict with CRITICAL/HIGH findings")
        self.assertEqual(payload.get("breaker"), 3)
        self.assertEqual(payload.get("reason"), "ESCALATION_BLOCKING_FINDINGS")
        self.assertTrue(payload.get("prohibit_pr"))
        self.assertEqual(payload.get("blocking_count"), 2)
        self.assertIn("CRITICAL", diag)
        self.assertIn("prohibited", diag.lower())
        self.assertIn("ESCALATION_BLOCKING_FINDINGS", diag)

        # Inspect session.json updated on disk
        session_data = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session_data.get("escalation"), "ESCALATION_BLOCKING_FINDINGS")
        self.assertTrue(session_data.get("circuitBreaker", {}).get("tripped"))
        self.assertEqual(session_data.get("circuitBreaker", {}).get("breaker"), 3)
        self.assertTrue(session_data.get("circuitBreaker", {}).get("prohibit_pr"))

        prohibited, reason = is_pr_generation_prohibited(scratch_dir)
        self.assertTrue(prohibited, "PR generation must be prohibited when Circuit Breaker 3 is tripped")
        self.assertIn("Circuit Breaker 3", reason)

    def test_breaker_03_pass_verdict_does_not_trip_circuit_breaker(self) -> None:
        """
        // Scenario: [BREAKER-03] Clean PASS verdict with no blocking findings does not trip Circuit Breaker 3.
        """
        self.assertIsNotNone(evaluate_evaluation_circuit_breaker)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})

        tripped, payload, diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="code-review",
            verdict="PASS",
            findings=[],
        )

        self.assertFalse(tripped, "Circuit Breaker 3 must not trip on PASS verdict")
        self.assertFalse(payload.get("tripped"))
        self.assertIn("clean", diag.lower())

        prohibited, _ = is_pr_generation_prohibited(scratch_dir)
        self.assertFalse(prohibited, "PR generation must not be prohibited on clean session")

    def test_breaker_03_low_severity_findings_do_not_trip_circuit_breaker(self) -> None:
        """
        // Scenario: [BREAKER-03] FAIL verdict containing only LOW/INFO findings does not trip Circuit Breaker 3.
        """
        self.assertIsNotNone(evaluate_evaluation_circuit_breaker)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        low_findings = [
            {"severity": "LOW", "description": "Naming convention nitpick in helper.ts"},
            {"severity": "INFO", "description": "Consider adding docstring"},
        ]

        tripped, payload, diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="code-review",
            verdict="FAIL",
            findings=low_findings,
        )

        self.assertFalse(tripped, "Circuit Breaker 3 must not trip when findings lack CRITICAL or HIGH severity")
        self.assertFalse(payload.get("tripped"))
        self.assertEqual(payload.get("blocking_count"), 0)

    def test_breaker_03_false_positive_rejection_for_zero_or_negated_findings(self) -> None:
        """
        // Scenario: [BREAKER-03] Reports mentioning 0 Critical/High findings or asserting absence must not trip Breaker 3.
        """
        self.assertIsNotNone(evaluate_evaluation_circuit_breaker)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        raw_report = """
# Code Review Report
Verdict: FAIL (due to missing docstrings)
Findings:
- Critical: 0
- High: None
- No CRITICAL or HIGH vulnerabilities detected.
- Low: Missing docstring in helper.ts
"""
        tripped, payload, diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="code-review",
            verdict="FAIL",
            raw_report=raw_report,
        )
        self.assertFalse(tripped, "Circuit Breaker 3 must not trip on zero/negated critical findings")
        self.assertEqual(payload.get("blocking_count"), 0)

    def test_breaker_03_security_audit_verdicts_action_required_and_blocked(self) -> None:
        """
        // Scenario: [BREAKER-03] Security audit verdicts ACTION_REQUIRED and BLOCKED trip Circuit Breaker 3 on critical findings.
        """
        self.assertIsNotNone(evaluate_evaluation_circuit_breaker)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        raw_report = """
# Security Audit Report
Verdict: ACTION_REQUIRED
Findings:
- **CRITICAL**: IDOR vulnerability detected in /api/user/delete
"""
        tripped, payload, diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="security-audit",
            verdict="ACTION_REQUIRED",
            raw_report=raw_report,
        )
        self.assertTrue(tripped, "Circuit Breaker 3 must trip on ACTION_REQUIRED verdict with critical findings")
        self.assertEqual(payload.get("breaker"), 3)
        self.assertTrue(payload.get("prohibit_pr"))

        tripped_b, payload_b, _ = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="security-audit",
            verdict="BLOCKED",
            findings=[{"severity": "CRITICAL", "description": "RCE vulnerability in deserializer"}],
        )
        self.assertTrue(tripped_b, "Circuit Breaker 3 must trip on BLOCKED verdict with critical findings")

    def test_breaker_03_bracket_and_markdown_formatting_in_findings(self) -> None:
        """
        // Scenario: [BREAKER-03] Markdown brackets and bullet variations parse clean descriptions without leading punctuation.
        """
        self.assertIsNotNone(evaluate_evaluation_circuit_breaker)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        raw_report = """
# Review Findings
Verdict: FAIL
- [CRITICAL] Remote Code Execution in API parser
1. [HIGH] Missing CSRF protection on mutation routes
* [BLOCKING] Cross-tenant leak in reporting query
"""
        tripped, payload, diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="code-review",
            verdict="FAIL",
            raw_report=raw_report,
        )
        self.assertTrue(tripped)
        self.assertEqual(payload.get("blocking_count"), 3)
        descriptions = [f["description"] for f in payload.get("blocking_findings", [])]
        self.assertIn("Remote Code Execution in API parser", descriptions)
        self.assertIn("Missing CSRF protection on mutation routes", descriptions)
        self.assertIn("Cross-tenant leak in reporting query", descriptions)
        self.assertFalse(any(d.startswith("]") for d in descriptions), "Descriptions must not contain leading brackets")

    def test_breaker_03_raw_text_report_with_critical_findings(self) -> None:
        """
        // Scenario: [BREAKER-03] Raw text audit report containing CRITICAL findings trips Circuit Breaker 3.
        """
        self.assertIsNotNone(evaluate_evaluation_circuit_breaker)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        raw_report = """
# Security Audit Report
Verdict: FAIL
Findings:
- **CRITICAL**: IDOR vulnerability detected in /api/user/delete endpoint
- **HIGH**: Missing CSRF protection on mutation routes
"""

        tripped, payload, diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="security-audit",
            verdict="FAIL",
            raw_report=raw_report,
        )

        self.assertTrue(tripped, "Circuit Breaker 3 must trip on raw report containing CRITICAL/HIGH findings")
        self.assertEqual(payload.get("breaker"), 3)
        self.assertGreaterEqual(payload.get("blocking_count", 0), 1)
        self.assertTrue(payload.get("prohibit_pr"))

    def test_is_pr_generation_prohibited_with_subdirectories_and_corrupted_session(self) -> None:
        """
        // Scenario: [BREAKER-03] PR generation prohibition resolves subdirectories and safely rejects corrupted session anchors.
        """
        scratch_dir = self._create_feature_scratch({"01": "resolved"}, tripped_breaker=3)
        issues_dir = scratch_dir / "issues"
        ticket_file = issues_dir / "01-task.md"

        prohibited_sub, reason_sub = is_pr_generation_prohibited(issues_dir)
        self.assertTrue(prohibited_sub, "is_pr_generation_prohibited must resolve parent feature scratch dir from issues/")
        self.assertIn("Circuit Breaker 3", reason_sub)

        prohibited_file, _ = is_pr_generation_prohibited(ticket_file)
        self.assertTrue(prohibited_file, "is_pr_generation_prohibited must resolve parent feature scratch dir from ticket file")

        # Corrupted session anchor safety: prohibit PR generation
        (scratch_dir / "session.json").write_text("{ malformed json ", encoding="utf-8")
        prohibited_corrupt, reason_corrupt = is_pr_generation_prohibited(scratch_dir)
        self.assertTrue(prohibited_corrupt, "Corrupted session anchor must prohibit PR generation")
        self.assertIn("invalid or unreadable", reason_corrupt.lower())

    def test_edge_breaker_01_idempotent_state_preservation_and_resumption(self) -> None:
        """
        // Scenario: [EDGE-BREAKER-01] Idempotent state preservation and resumption on circuit breaker trip,
        allowing the operator to fix issues and resume /implement-spec without re-executing resolved tickets.
        """
        self.assertIsNotNone(
            record_circuit_breaker_resumption,
            "record_circuit_breaker_resumption must be implemented in scripts/internal/execution_state.py",
        )
        self.assertIsNotNone(
            resume_guarded_pipeline,
            "resume_guarded_pipeline must be implemented in scripts/internal/execution_state.py",
        )
        scratch_dir = self._create_feature_scratch(
            tickets_status={"01": "resolved", "02": "ready-for-agent", "03": "ready-for-agent"},
            tripped_breaker=3,
        )

        session_data_before = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertTrue(session_data_before.get("circuitBreaker", {}).get("tripped"))
        self.assertEqual(session_data_before.get("circuitBreaker", {}).get("breaker"), 3)

        success, resumed_session, diags = resume_guarded_pipeline(
            scratch_dir=scratch_dir,
            allow_dirty=True,
            notes="Operator resolved blocking findings manually",
        )

        self.assertTrue(success, f"Resumption must succeed: {diags}")
        self.assertFalse(resumed_session.get("circuitBreaker", {}).get("tripped"), "circuitBreaker.tripped must be False after resumption")
        self.assertTrue(resumed_session.get("circuitBreaker", {}).get("resumed"), "circuitBreaker.resumed must be True")
        self.assertNotIn("escalation", resumed_session, "session.json escalation must be cleared on resumption")
        self.assertIn("resumption", resumed_session, "session.json must record resumption metadata")
        self.assertEqual(resumed_session["resumption"]["priorBreaker"], 3)

        prohibited, _ = is_pr_generation_prohibited(scratch_dir)
        self.assertFalse(prohibited, "PR generation must no longer be prohibited after clean resumption")

        frontier = compute_sequential_frontier(scratch_dir)
        self.assertEqual(frontier, ["02", "03"], "Frontier must contain only unresolved tickets; resolved 01 must not re-execute")

        success_2, resumed_session_2, _ = resume_guarded_pipeline(
            scratch_dir=scratch_dir,
            allow_dirty=True,
        )
        self.assertTrue(success_2, "Repeated resumption must be completely idempotent")
        self.assertFalse(resumed_session_2.get("circuitBreaker", {}).get("tripped"))

    def test_edge_breaker_01_resumption_with_subdirectories_and_lineage_preservation(self) -> None:
        """
        // Scenario: [EDGE-BREAKER-01] Resumption resolves subdirectories and preserves audit history across multiple events.
        """
        scratch_dir = self._create_feature_scratch({"01": "resolved", "02": "ready-for-agent"}, tripped_breaker=3)
        issues_dir = scratch_dir / "issues"

        resumed = record_circuit_breaker_resumption(issues_dir, notes="First fix")
        self.assertFalse(resumed.get("circuitBreaker", {}).get("tripped"))
        self.assertEqual(len(resumed.get("resumptionHistory", [])), 1)

        record_circuit_breaker_trip(scratch_dir, 1, "ESCALATION_VERIFICATION_FAILURE")
        resumed_2 = record_circuit_breaker_resumption(scratch_dir, notes="Second fix")
        self.assertFalse(resumed_2.get("circuitBreaker", {}).get("tripped"))
        self.assertEqual(len(resumed_2.get("resumptionHistory", [])), 2)
        self.assertEqual(resumed_2["resumptionHistory"][0]["priorBreaker"], 3)
        self.assertEqual(resumed_2["resumptionHistory"][1]["priorBreaker"], 1)

    def test_breaker_03_automatic_report_file_resolution_from_scratch_dir(self) -> None:
        """
        // Scenario: [BREAKER-03] Automatic report discovery from .scratch/<feature-slug>/<phase>.md on disk.
        """
        self.assertIsNotNone(evaluate_evaluation_circuit_breaker)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        report_file = scratch_dir / "security-audit.md"
        report_file.write_text(
            "# Security Audit Report\n\nVerdict: ACTION_REQUIRED\n\n- **CRITICAL**: SQL injection vulnerability in search\n",
            encoding="utf-8",
        )

        tripped, payload, diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="security-audit",
        )
        self.assertTrue(tripped, "Must automatically discover and parse security-audit.md from scratch dir")
        self.assertEqual(payload.get("breaker"), 3)
        self.assertEqual(payload.get("blocking_count"), 1)
        self.assertTrue(payload.get("prohibit_pr"))

    def test_edge_breaker_01_preserves_git_head_commits_on_resumption(self) -> None:
        """
        // Scenario: [EDGE-BREAKER-01] Resumption preserves all existing commit SHAs on integration branch HEAD.
        """
        repo_dir, base_branch = self._create_git_repo()
        head_sha_before = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo_dir, capture_output=True, text=True, check=True
        ).stdout.strip()

        scratch_dir = self._create_feature_scratch(
            tickets_status={"01": "resolved", "02": "ready-for-agent"},
            tripped_breaker=1,
        )

        success, _, diags = resume_guarded_pipeline(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            allow_dirty=False,
        )

        self.assertTrue(success, f"Resumption must succeed: {diags}")
        head_sha_after = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo_dir, capture_output=True, text=True, check=True
        ).stdout.strip()

        self.assertEqual(
            head_sha_before,
            head_sha_after,
            "Resumption must preserve all previously committed ticket SHAs on integration branch HEAD intact",
        )

    def test_breaker_03_cli_circuit_breaker_and_resume(self) -> None:
        """
        // Scenario: [BREAKER-03] [EDGE-BREAKER-01] CLI circuit-breaker evaluation and resume commands.
        """
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        script_path = REPO_ROOT / "scripts" / "internal" / "execution_state.py"

        cb_proc = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "circuit-breaker",
                str(scratch_dir),
                "--breaker", "3",
                "--phase", "security-audit",
                "--verdict", "FAIL",
                "--findings", '[{"severity": "CRITICAL", "description": "SQL injection"}]',
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(cb_proc.returncode, 1, "Tripped circuit breaker CLI must exit 1")
        self.assertIn("Circuit Breaker 3 Activated", cb_proc.stdout)

        session_data = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertTrue(session_data.get("circuitBreaker", {}).get("tripped"))

        resume_proc = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "resume",
                str(scratch_dir),
                "--notes", "Manual fix applied",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(resume_proc.returncode, 0, f"Resume CLI must exit 0: {resume_proc.stderr}")
        self.assertIn("resumed", resume_proc.stdout.lower())

        session_resumed = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertFalse(session_resumed.get("circuitBreaker", {}).get("tripped"))
        self.assertTrue(session_resumed.get("circuitBreaker", {}).get("resumed"))


class TestHallucinatedTagRejection(unittest.TestCase):
    """
    Unit test suite for Hallucinated Tag Rejection & Syntax Enforcement.
    Covers Ticket 09: [ERR-TAUT-01].
    """

    def setUp(self) -> None:
        self.assertIsNotNone(
            reject_hallucinated_tags,
            "scripts/internal/verify_spec.py#reject_hallucinated_tags must be defined and importable",
        )
        self.spec_file = REPO_ROOT / ".scratch" / "guarded-pipeline" / "spec.md"
        self.assertTrue(self.spec_file.is_file(), "guarded-pipeline spec.md must exist")

    def test_err_taut_01_reject_hallucinated_scenario_tag_python(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies that Python tests referencing non-existent tags are rejected with line-specific diagnostics.
        """
        hallucinated_code = '''import unittest

class TestSample(unittest.TestCase):
    def test_something(self):
        """
        // Scenario: [NONEXISTENT-99] This tag does not exist
        """
        self.assertEqual(1, 1)
'''
        result = reject_hallucinated_tags(
            test_contents={"tests/test_hallucinated.py": hallucinated_code},
            spec_file=self.spec_file,
        )

        self.assertFalse(result["valid"], "Must reject hallucinated scenario tag")
        self.assertGreaterEqual(len(result["invalid_tags"]), 1)
        invalid_entry = result["invalid_tags"][0]
        self.assertEqual(invalid_entry["tag"], "NONEXISTENT-99")
        self.assertEqual(invalid_entry["line"], 6, "Line number must pinpoint the exact line of the hallucinated tag")
        self.assertIn("NONEXISTENT-99", result["unmatched_tags"])
        self.assertTrue(
            any("NONEXISTENT-99" in err and "6" in err for err in result["errors"]),
            f"Diagnostic must include tag and line number: {result['errors']}",
        )

    def test_err_taut_01_reject_hallucinated_scenario_tag_typescript(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies that TypeScript tests referencing non-existent tags are rejected with line-specific diagnostics.
        """
        hallucinated_ts = '''import { it, expect } from 'vitest';

// Line 3 comment
// Scenario: [HALLUCINATED-42] Unknown tag
it('runs behavior', () => {
    expect(1 + 1).toBe(2);
});
'''
        result = reject_hallucinated_tags(
            test_contents={"src/__tests__/sample.test.ts": hallucinated_ts},
            spec_file=self.spec_file,
        )

        self.assertFalse(result["valid"], "Must reject hallucinated scenario tag in TypeScript")
        self.assertGreaterEqual(len(result["invalid_tags"]), 1)
        invalid_entry = result["invalid_tags"][0]
        self.assertEqual(invalid_entry["tag"], "HALLUCINATED-42")
        self.assertEqual(invalid_entry["line"], 4, "Must pinpoint exact line of the tag comment")
        self.assertIn("HALLUCINATED-42", result["unmatched_tags"])

    def test_err_taut_01_syntax_enforcement_malformed_tags(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies that malformed scenario tags (missing brackets, lowercase, empty brackets,
        spaces, underscores) violate syntax enforcement and are rejected.
        """
        malformed_cases = [
            ("tests/test_no_brackets.py", 'def test_a():\n    # Scenario: MISSING-BRACKETS\n    pass\n', "brackets"),
            ("tests/test_lowercase.py", 'def test_b():\n    # Scenario: [lowercase-tag]\n    pass\n', "uppercase"),
            ("tests/test_empty.py", 'def test_c():\n    # Scenario: []\n    pass\n', "empty"),
            ("tests/test_spaces.py", 'def test_d():\n    # Scenario: [TAG WITH SPACES]\n    pass\n', "whitespace"),
            ("tests/test_underscores.py", 'def test_e():\n    # Scenario: [TAUT_01]\n    pass\n', "underscore"),
        ]

        for fname, code, error_needle in malformed_cases:
            result = reject_hallucinated_tags(
                test_contents={fname: code},
                spec_file=self.spec_file,
            )
            self.assertFalse(
                result["valid"],
                f"File {fname} with malformed tag must be rejected: {result}",
            )
            all_errors_str = " ".join(result["errors"]) + " " + str(result.get("invalid_tags", []))
            self.assertTrue(
                any(error_needle in all_errors_str.lower() for _ in [1]),
                f"Expected '{error_needle}' error in diagnostics for {fname}: {all_errors_str}",
            )

    def test_err_taut_01_accept_valid_living_spec_tags(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies that test cases citing valid tags present in the target specification AST pass validation.
        """
        valid_code = '''import unittest

class TestValid(unittest.TestCase):
    def test_first(self):
        """
        // Scenario: [TAUT-01]
        """
        self.assertEqual(2, 2)

    # Scenario: [ERR-TAUT-01]
    def test_second(self):
        self.assertEqual(3, 3)
'''
        result = reject_hallucinated_tags(
            test_contents={"tests/test_valid.py": valid_code},
            spec_file=self.spec_file,
        )

        self.assertTrue(result["valid"], f"Valid tags must pass validation: {result.get('errors')}")
        self.assertEqual(len(result["invalid_tags"]), 0)
        self.assertEqual(len(result["unmatched_tags"]), 0)
        self.assertIn("TAUT-01", result["matched_tags"])
        self.assertIn("ERR-TAUT-01", result["matched_tags"])

    def test_err_taut_01_seam_callable_directly_and_via_verifier(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies public seam parity: reject_hallucinated_tags is callable at top-level
        and as a method on AntiTautologyVerifier.
        """
        from scripts.internal.verify_spec import AntiTautologyVerifier

        verifier = AntiTautologyVerifier()
        self.assertTrue(hasattr(verifier, "reject_hallucinated_tags"))

        code = 'def test_foo():\n    # Scenario: [NONEXISTENT-99]\n    pass\n'
        res1 = reject_hallucinated_tags(
            test_contents={"test_a.py": code},
            spec_file=self.spec_file,
        )
        res2 = verifier.reject_hallucinated_tags(
            test_contents={"test_a.py": code},
            spec_file=self.spec_file,
        )

        self.assertEqual(res1["valid"], res2["valid"])
        self.assertEqual(res1["unmatched_tags"], res2["unmatched_tags"])

    def test_err_taut_01_cli_rejection_and_diagnostics(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies CLI exits code 1 and outputs line-specific diagnostics when hallucinated tags are present.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            hallucinated_file = tmp_path / "test_hallucinated.py"
            hallucinated_file.write_text(
                'import unittest\nclass T(unittest.TestCase):\n    # Scenario: [NONEXISTENT-99]\n    def test_x(self):\n        self.assertEqual(1, 1)\n',
                encoding="utf-8",
            )

            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "internal" / "verify_spec.py"),
                    "validate-tags",
                    str(hallucinated_file),
                    "--spec",
                    str(self.spec_file),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1, "CLI must exit code 1 for hallucinated tags")
            self.assertIn("NONEXISTENT-99", proc.stderr)
            self.assertIn("3", proc.stderr, "CLI output must include the line number of the tag")

            proc_json = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "internal" / "verify_spec.py"),
                    "validate-tags",
                    str(hallucinated_file),
                    "--spec",
                    str(self.spec_file),
                    "--json",
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_json.returncode, 1)
            payload = json.loads(proc_json.stdout)
            self.assertFalse(payload["valid"])
            self.assertIn("invalid_tags", payload)
            self.assertEqual(payload["invalid_tags"][0]["tag"], "NONEXISTENT-99")
            self.assertEqual(payload["invalid_tags"][0]["line"], 3)

    def test_err_taut_01_multiple_tags_single_line_mixed(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies that multiple tags on a single line are all parsed; valid tags are accepted while
        hallucinated tags are caught with line-specific rejection diagnostics.
        """
        code = '''def test_multi():
    # Scenario: [TAUT-01] and [NONEXISTENT-99]
    pass
'''
        result = reject_hallucinated_tags(
            test_contents={"tests/test_multi.py": code},
            spec_file=self.spec_file,
        )

        self.assertFalse(result["valid"], "Must reject when one of the tags is hallucinated")
        self.assertIn("TAUT-01", result["matched_tags"])
        self.assertIn("NONEXISTENT-99", result["unmatched_tags"])
        self.assertTrue(
            any("NONEXISTENT-99" in err and "2" in err for err in result["errors"]),
            f"Error diagnostic must pinpoint line 2: {result['errors']}",
        )

    def test_err_taut_01_multiple_tags_single_line_valid(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies that multiple valid scenario tags on a single line are all recorded as matched.
        """
        code = '''def test_multi_valid():
    # Scenario: [TAUT-01] [ERR-TAUT-01]
    pass
'''
        result = reject_hallucinated_tags(
            test_contents={"tests/test_multi_valid.py": code},
            spec_file=self.spec_file,
        )

        self.assertTrue(result["valid"], f"All valid tags must pass: {result['errors']}")
        self.assertIn("TAUT-01", result["matched_tags"])
        self.assertIn("ERR-TAUT-01", result["matched_tags"])
        self.assertEqual(len(result["unmatched_tags"]), 0)

    def test_err_taut_01_typescript_multi_test_no_tag_stealing(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies TypeScript test suites with adjacent test blocks do not suffer from overlapping
        window tag stealing, accurately attributing scenario tags to respective test cases.
        """
        code = '''it('first_test', () => {
    // Scenario: [TAUT-01]
    expect(1).toBe(1);
});

it('second_test', () => {
    // Scenario: [ERR-TAUT-01]
    expect(2).toBe(2);
});
'''
        result = reject_hallucinated_tags(
            test_contents={"src/__tests__/suite.test.ts": code},
            spec_file=self.spec_file,
        )

        self.assertTrue(result["valid"], f"Both tests must be validated as tagged: {result['errors']}")
        self.assertEqual(len(result["untagged_cases"]), 0, "No test case should be falsely marked untagged")
        tagged_map = {tc["test_name"]: tc["tag"] for tc in result["tagged_cases"]}
        self.assertEqual(tagged_map.get("first_test"), "TAUT-01")
        self.assertEqual(tagged_map.get("second_test"), "ERR-TAUT-01")

    def test_err_taut_01_invalid_character_syntax_rejection(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies tags with non-alphanumeric characters, nested brackets, or illegal hyphens
        are rejected under scenario tag syntax enforcement.
        """
        invalid_tags = [
            ("test_at.py", "def test_a():\n    # Scenario: [TAG@01]\n    pass\n"),
            ("test_nested.py", "def test_b():\n    # Scenario: [[NESTED]]\n    pass\n"),
            ("test_leading_hyphen.py", "def test_c():\n    # Scenario: [-TAG-]\n    pass\n"),
            ("test_double_hyphen.py", "def test_d():\n    # Scenario: [TAG--01]\n    pass\n"),
        ]

        for fname, code in invalid_tags:
            result = reject_hallucinated_tags(
                test_contents={fname: code},
                spec_file=self.spec_file,
            )
            self.assertFalse(result["valid"], f"{fname} must be rejected for syntax error")
            self.assertGreaterEqual(len(result["syntax_errors"]), 1, f"Expected syntax error for {fname}")
            all_errors = " ".join(result["errors"])
            self.assertIn("uppercase hyphenated alphanumeric", all_errors)

    def test_err_taut_01_normal_code_brackets_not_false_positives(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies normal comments containing brackets like arr[idx - 1] or markdown links [user-guide]
        are not falsely classified or rejected as malformed scenario tags.
        """
        code = '''def test_arrays():
    # Scenario: [TAUT-01]
    # compute arr[idx - 1] for boundary check
    # refer to docs at [user-guide]
    pass
'''
        result = reject_hallucinated_tags(
            test_contents={"tests/test_brackets.py": code},
            spec_file=self.spec_file,
        )

        self.assertTrue(result["valid"], f"Normal comment brackets must not fail validation: {result['errors']}")
        self.assertEqual(len(result["syntax_errors"]), 0)
        self.assertEqual(len(result["invalid_tags"]), 0)

    def test_err_taut_01_plural_scenarios_syntax_and_tags(self) -> None:
        """
        // Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
        Verifies 'Scenarios:' plural keyword is parsed identically to 'Scenario:'.
        """
        valid_code = '''def test_plural():
    # Scenarios: [TAUT-01], [ERR-TAUT-01]
    pass
'''
        result_valid = reject_hallucinated_tags(
            test_contents={"tests/test_plural.py": valid_code},
            spec_file=self.spec_file,
        )
        self.assertTrue(result_valid["valid"], f"Valid plural scenarios must pass: {result_valid['errors']}")
        self.assertIn("TAUT-01", result_valid["matched_tags"])
        self.assertIn("ERR-TAUT-01", result_valid["matched_tags"])

        invalid_code = '''def test_plural_bad():
    # Scenarios: [NONEXISTENT-99]
    pass
'''
        result_invalid = reject_hallucinated_tags(
            test_contents={"tests/test_plural_bad.py": invalid_code},
            spec_file=self.spec_file,
        )
        self.assertFalse(result_invalid["valid"], "Must reject hallucinated tag under Scenarios:")
        self.assertIn("NONEXISTENT-99", result_invalid["unmatched_tags"])



class TestCheckpointPostImplementation(unittest.TestCase):
    """
    Unit test suite for Checkpoint 1 (Post-Implementation Gate) per Track 40 Guarded Swarm Pipeline.
    Covers Ticket 12:
    - [CHECK-01]: Checkpoint 1 post-implementation gate pause upon 100% DAG completion,
      displaying cumulative diff summaries and requesting operator sign-off before advancing.
    - [EDGE-CHECK-01]: Operator rejection at Checkpoint 1 post-implementation gate,
      pausing pipeline progression cleanly without corrupting task graph progress.
    """

    def setUp(self) -> None:
        self.implement_spec_skill = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.assertTrue(self.implement_spec_skill.is_file(), "skills/implement-spec/SKILL.md must exist")
        self.implement_spec_content = self.implement_spec_skill.read_text(encoding="utf-8")
        self.tmp = tempfile.mkdtemp()
        self.tmp_path = Path(self.tmp)

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create_feature_scratch(self, tickets_status: Dict[str, str]) -> Path:
        scratch_dir = self.tmp_path / ".scratch" / "guarded-feature"
        issues_dir = scratch_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        session_file = scratch_dir / "session.json"
        session_file.write_text(
            json.dumps(
                {
                    "feature": "guarded-feature",
                    "executionMode": "guarded-pipeline",
                    "integrationBranch": "feat/spec-guarded-feature",
                    "updatedAt": "2026-10-29T00:00:00Z",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        for tid, status in tickets_status.items():
            t_file = issues_dir / f"{tid}-task.md"
            t_file.write_text(
                f"# {tid}: Task {tid}\n\n**Status:** {status}\n**Blocked by:** none\n",
                encoding="utf-8",
            )
        return scratch_dir

    def _create_git_repo(self) -> tuple[Path, str]:
        repo_dir = self.tmp_path / "repo"
        repo_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "checkpoint@test.local"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Checkpoint Test"], cwd=repo_dir, check=True, capture_output=True)

        readme = repo_dir / "README.md"
        readme.write_text("# Initial Repo\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "initial base commit"], cwd=repo_dir, check=True, capture_output=True)

        branch_proc = subprocess.run(["git", "branch"], cwd=repo_dir, capture_output=True, text=True)
        base_branch = "master" if "master" in branch_proc.stdout else "main"

        subprocess.run(["git", "checkout", "-b", "feat/spec-guarded-feature"], cwd=repo_dir, check=True, capture_output=True)
        feature_file = repo_dir / "feature.py"
        feature_file.write_text("def feature(): return 42\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "feat: ticket 01 implementation"], cwd=repo_dir, check=True, capture_output=True)

        return repo_dir, base_branch

    def test_check_01_skill_documentation(self) -> None:
        """
        // Scenario: [CHECK-01] Checkpoint 1 post-implementation gate pause
        documented in skills/implement-spec/SKILL.md at seam id="checkpoint_1_post_implementation".
        """
        content = self.implement_spec_content
        self.assertIn(
            "[CHECK-01]",
            content,
            "skills/implement-spec/SKILL.md must reference scenario [CHECK-01]",
        )
        self.assertRegex(
            content,
            r'id="checkpoint_1_post_implementation"|#checkpoint_1_post_implementation',
            "skills/implement-spec/SKILL.md must contain seam anchor 'checkpoint_1_post_implementation'",
        )
        self.assertRegex(
            content,
            r"(?i)Checkpoint\s+1.*?(?:Post-Implementation|Gate)",
            "skills/implement-spec/SKILL.md must document Checkpoint 1 (Post-Implementation Gate)",
        )
        self.assertRegex(
            content,
            r"(?i)100%\s+DAG|all\s+tickets.*?resolved",
            "skills/implement-spec/SKILL.md must specify trigger upon 100% DAG completion",
        )
        self.assertRegex(
            content,
            r"(?i)diff\s+summar(?:y|ies)|diff\s+stat(?:istics)?",
            "skills/implement-spec/SKILL.md must document displaying cumulative diff summaries",
        )
        self.assertRegex(
            content,
            r"(?i)operator\s+sign-off",
            "skills/implement-spec/SKILL.md must document requesting operator sign-off",
        )
        self.assertRegex(
            content,
            r"/code-review.*?/security-audit",
            "skills/implement-spec/SKILL.md must document advancing to /code-review and /security-audit",
        )

    def test_edge_check_01_skill_documentation(self) -> None:
        """
        // Scenario: [EDGE-CHECK-01] Operator rejection at Checkpoint 1 post-implementation gate
        documented in skills/implement-spec/SKILL.md.
        """
        content = self.implement_spec_content
        self.assertIn(
            "[EDGE-CHECK-01]",
            content,
            "skills/implement-spec/SKILL.md must reference scenario [EDGE-CHECK-01]",
        )
        self.assertRegex(
            content,
            r"(?i)operator\s+reject(?:ion|s)",
            "skills/implement-spec/SKILL.md must document operator rejection handling",
        )
        self.assertRegex(
            content,
            r"(?i)halt[s]?\s+execution\s+cleanly|clean\s+halt",
            "skills/implement-spec/SKILL.md must document halting execution cleanly on rejection",
        )
        self.assertRegex(
            content,
            r"(?i)leaves\s+the\s+integration\s+branch\s+HEAD\s+intact|HEAD\s+intact",
            "skills/implement-spec/SKILL.md must document preserving integration branch HEAD intact",
        )
        self.assertRegex(
            content,
            r"(?i)/implement\s+<NN>|manual.*?inspect",
            "skills/implement-spec/SKILL.md must document instructions for manual inspection or running /implement <NN> hotfixes",
        )

    def test_check_01_dag_completion_pauses_at_checkpoint_1_with_diff(self) -> None:
        """
        // Scenario: [CHECK-01] Checkpoint 1 post-implementation gate pause upon 100% DAG completion,
        displaying cumulative diff summaries and requesting operator sign-off before advancing.
        """
        self.assertIsNotNone(
            evaluate_checkpoint_1_post_implementation,
            "evaluate_checkpoint_1_post_implementation must be implemented in scripts/internal/execution_state.py",
        )
        scratch_dir = self._create_feature_scratch({"01": "resolved", "02": "resolved"})
        repo_dir, base_branch = self._create_git_repo()

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref=base_branch,
            operator_approved=None,
        )

        self.assertTrue(paused, "Must pause at Checkpoint 1 when 100% DAG tickets are resolved")
        self.assertEqual(payload.get("status"), "PAUSED_AWAITING_SIGNOFF")
        self.assertEqual(payload.get("checkpoint"), 1)
        self.assertTrue(payload.get("dag_complete"))
        self.assertEqual(payload.get("total_tickets"), 2)
        self.assertEqual(payload.get("resolved_tickets"), 2)
        self.assertIn("feature.py", payload.get("diff_summary", ""))
        self.assertIn("feature.py", diag)
        self.assertIn("sign-off", diag.lower())
        self.assertIn("/code-review", diag)
        self.assertIn("/security-audit", diag)

        session_data = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session_data.get("checkpoint1", {}).get("status"), "PAUSED_AWAITING_SIGNOFF")

    def test_check_01_dag_incomplete_does_not_trigger_checkpoint_1_pause(self) -> None:
        """
        // Scenario: [CHECK-01] Checkpoint 1 post-implementation gate does not pause
        if DAG still contains unresolved tickets (e.g. in-progress or ready-for-agent).
        """
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)
        scratch_dir = self._create_feature_scratch({"01": "resolved", "02": "in-progress"})
        repo_dir, base_branch = self._create_git_repo()

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref=base_branch,
        )

        self.assertFalse(paused, "Checkpoint 1 must not pause while DAG is incomplete")
        self.assertEqual(payload.get("status"), "DAG_INCOMPLETE")
        self.assertFalse(payload.get("dag_complete"))
        self.assertEqual(payload.get("resolved_tickets"), 1)
        self.assertEqual(payload.get("total_tickets"), 2)

    def test_edge_check_01_operator_rejection_halts_cleanly_and_preserves_workspace(self) -> None:
        """
        // Scenario: [EDGE-CHECK-01] Operator rejection at Checkpoint 1 post-implementation gate,
        pausing pipeline progression cleanly without corrupting task graph progress.
        """
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)
        scratch_dir = self._create_feature_scratch({"01": "resolved", "02": "resolved"})
        repo_dir, base_branch = self._create_git_repo()

        head_proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo_dir, capture_output=True, text=True, check=True)
        head_sha_before = head_proc.stdout.strip()

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref=base_branch,
            operator_approved=False,
        )

        self.assertFalse(paused, "Pipeline should halt execution when operator rejects")
        self.assertEqual(payload.get("status"), "OPERATOR_REJECTED")
        self.assertFalse(payload.get("advance_permitted"))
        self.assertTrue(payload.get("workspace_preserved"))
        self.assertIn("halt", diag.lower())
        self.assertIn("/implement <NN>", payload.get("instructions", ""))
        self.assertIn("/implement <NN>", diag)

        head_proc_after = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo_dir, capture_output=True, text=True, check=True)
        self.assertEqual(head_sha_before, head_proc_after.stdout.strip(), "Integration branch HEAD must remain intact")

        t1_content = (scratch_dir / "issues" / "01-task.md").read_text(encoding="utf-8")
        self.assertIn("resolved", t1_content)
        t2_content = (scratch_dir / "issues" / "02-task.md").read_text(encoding="utf-8")
        self.assertIn("resolved", t2_content)

        session_data = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session_data.get("checkpoint1", {}).get("status"), "OPERATOR_REJECTED")
        self.assertFalse(session_data.get("checkpoint1", {}).get("operatorApproved"))

    def test_check_01_operator_approval_advances_pipeline(self) -> None:
        """
        // Scenario: [CHECK-01] Operator approval at Checkpoint 1 allows advancing to /code-review and /security-audit.
        """
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        repo_dir, base_branch = self._create_git_repo()

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref=base_branch,
            operator_approved=True,
        )

        self.assertFalse(paused, "Pipeline does not pause once operator approved")
        self.assertEqual(payload.get("status"), "OPERATOR_APPROVED")
        self.assertTrue(payload.get("advance_permitted"))
        self.assertEqual(payload.get("next_phase"), "code-review")
        self.assertIn("code-review", diag.lower())

        session_data = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session_data.get("checkpoint1", {}).get("status"), "OPERATOR_APPROVED")
        self.assertTrue(session_data.get("checkpoint1", {}).get("operatorApproved"))

    def test_check_01_cli_checkpoint_pause_and_rejection(self) -> None:
        """
        // Scenario: [CHECK-01] [EDGE-CHECK-01] CLI checkpoint-1 invocation supports pause and rejection.
        """
        scratch_dir = self._create_feature_scratch({"01": "resolved", "02": "resolved"})
        repo_dir, base_branch = self._create_git_repo()
        script_path = REPO_ROOT / "scripts" / "internal" / "execution_state.py"

        pause_proc = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "checkpoint-1",
                str(scratch_dir),
                "--git-root", str(repo_dir),
                "--base-ref", base_branch,
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(pause_proc.returncode, 0)
        self.assertIn("PAUSED_AWAITING_SIGNOFF", pause_proc.stdout)
        self.assertIn("feature.py", pause_proc.stdout)

        reject_proc = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "checkpoint-1",
                str(scratch_dir),
                "--git-root", str(repo_dir),
                "--base-ref", base_branch,
                "--reject",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(reject_proc.returncode, 0)
        self.assertIn("OPERATOR_REJECTED", reject_proc.stdout)
        self.assertIn("/implement <NN>", reject_proc.stdout)

    def test_check_01_auto_discovers_git_root_when_git_root_is_none(self) -> None:
        """
        // Scenario: [CHECK-01] Auto-discovery of git repository root when git_root parameter is omitted.
        """
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)
        repo_dir, base_branch = self._create_git_repo()
        scratch_dir = repo_dir / ".scratch" / "guarded-feature"
        issues_dir = scratch_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)
        (issues_dir / "01-task.md").write_text("# 01: Task\n\n**Status:** resolved\n", encoding="utf-8")

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=None,
            base_ref=base_branch,
        )

        self.assertTrue(paused)
        self.assertEqual(payload.get("status"), "PAUSED_AWAITING_SIGNOFF")
        self.assertIn("feature.py", payload.get("diff_summary", ""))

    def test_check_01_git_diff_error_reported_accurately_without_zero_diff_misrepresentation(self) -> None:
        """
        // Scenario: [CHECK-01] Accurate git diff error diagnostics preventing false zero-diff reporting.
        """
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        repo_dir, _ = self._create_git_repo()

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref="nonexistent-branch-xyz",
        )

        self.assertTrue(paused)
        diff_summary = payload.get("diff_summary", "")
        self.assertNotIn("(No file diff detected against base ref)", diff_summary)
        self.assertIn("feature.py", diff_summary)

    def test_check_01_detects_untracked_files_in_checkpoint_payload_and_summary(self) -> None:
        """
        // Scenario: [CHECK-01] Untracked files detection and display in Checkpoint 1 summary.
        """
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        repo_dir, base_branch = self._create_git_repo()

        untracked_file = repo_dir / "untracked_work.py"
        untracked_file.write_text("print('untracked')\n", encoding="utf-8")

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref=base_branch,
        )

        self.assertTrue(paused)
        self.assertIn("untracked_work.py", payload.get("untracked_files", []))
        self.assertIn("untracked_work.py", payload.get("diff_summary", ""))
        self.assertIn("untracked", diag.lower())

    def test_check_01_operator_approved_string_and_type_normalization(self) -> None:
        """
        // Scenario: [CHECK-01] [EDGE-CHECK-01] Type-safe operator approval normalization for string variants.
        """
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)
        self.assertIsNotNone(parse_operator_input)
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        repo_dir, base_branch = self._create_git_repo()

        for approve_input in ("yes", "approve", "true", "1", "Y", "APPROVED"):
            paused, payload, diag = evaluate_checkpoint_1_post_implementation(
                scratch_dir=scratch_dir,
                git_root=repo_dir,
                base_ref=base_branch,
                operator_approved=approve_input,
            )
            self.assertFalse(paused)
            self.assertEqual(payload.get("status"), "OPERATOR_APPROVED")
            self.assertTrue(payload.get("advance_permitted"))

        for reject_input in ("no", "reject", "false", "0", "N", "REJECTED"):
            paused, payload, diag = evaluate_checkpoint_1_post_implementation(
                scratch_dir=scratch_dir,
                git_root=repo_dir,
                base_ref=base_branch,
                operator_approved=reject_input,
            )
            self.assertFalse(paused)
            self.assertEqual(payload.get("status"), "OPERATOR_REJECTED")
            self.assertFalse(payload.get("advance_permitted"))

    def test_check_01_interactive_prompt_loop_and_eof_handling(self) -> None:
        """
        // Scenario: [CHECK-01] [EDGE-CHECK-01] Interactive operator prompt loop with input normalization and safe EOF halt.
        """
        self.assertIsNotNone(prompt_operator_checkpoint_1)

        simulated_inputs = iter(["invalid-response", "yes"])
        res_approved = prompt_operator_checkpoint_1(input_func=lambda _: next(simulated_inputs))
        self.assertTrue(res_approved)

        def raise_eof(_: str) -> str:
            raise EOFError("simulated terminal disconnect")

        res_eof = prompt_operator_checkpoint_1(input_func=raise_eof)
        self.assertFalse(res_eof)

        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        repo_dir, base_branch = self._create_git_repo()
        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref=base_branch,
            interactive=True,
            prompt_func=raise_eof,
        )
        self.assertFalse(paused)
        self.assertEqual(payload.get("status"), "OPERATOR_REJECTED")

    def test_check_01_creates_session_json_if_missing(self) -> None:
        """
        // Scenario: [CHECK-01] Idempotent creation of session.json when absent during Checkpoint 1 evaluation.
        """
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)
        scratch_dir = self.tmp_path / ".scratch" / "missing-session-feature"
        issues_dir = scratch_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)
        (issues_dir / "01-task.md").write_text("# 01: Task\n\n**Status:** resolved\n", encoding="utf-8")
        repo_dir, base_branch = self._create_git_repo()

        session_file = scratch_dir / "session.json"
        self.assertFalse(session_file.exists())

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref=base_branch,
        )

        self.assertTrue(paused)
        self.assertTrue(session_file.is_file())
        session_data = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertEqual(session_data.get("checkpoint1", {}).get("status"), "PAUSED_AWAITING_SIGNOFF")

    def test_check_01_cli_mutually_exclusive_flags(self) -> None:
        """
        // Scenario: [CHECK-01] Mutually exclusive CLI flag enforcement for --approve, --reject, and --interactive.
        """
        scratch_dir = self._create_feature_scratch({"01": "resolved"})
        repo_dir, base_branch = self._create_git_repo()
        script_path = REPO_ROOT / "scripts" / "internal" / "execution_state.py"

        bad_proc = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "checkpoint-1",
                str(scratch_dir),
                "--approve",
                "--reject",
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(bad_proc.returncode, 0)
        self.assertIn("not allowed with", bad_proc.stderr)


class TestExecutionFlags(unittest.TestCase):
    """
    Verifies execution flags (--auto and --step) and Checkpoint 2 (Pre-PR Release Gate)
    per ADR 0036 and guarded-pipeline spec [CHECK-02], [CHECK-03], and [ERR-CHECK-01].
    """

    def setUp(self) -> None:
        self.implement_spec_skill = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.assertTrue(self.implement_spec_skill.is_file(), "skills/implement-spec/SKILL.md must exist")
        self.implement_spec_content = self.implement_spec_skill.read_text(encoding="utf-8")
        self.tmp = tempfile.mkdtemp()
        self.tmp_path = Path(self.tmp)

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create_feature_scratch(self, tickets_status: Dict[str, str]) -> Path:
        scratch_dir = self.tmp_path / ".scratch" / "guarded-feature"
        issues_dir = scratch_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        session_file = scratch_dir / "session.json"
        session_file.write_text(
            json.dumps(
                {
                    "feature": "guarded-feature",
                    "executionMode": "guarded-pipeline",
                    "integrationBranch": "feat/spec-guarded-feature",
                    "updatedAt": "2026-10-29T00:00:00Z",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        for tid, status in tickets_status.items():
            t_file = issues_dir / f"{tid}-task.md"
            t_file.write_text(
                f"# {tid}: Task {tid}\n\n**Status:** {status}\n**Blocked by:** none\n",
                encoding="utf-8",
            )
        return scratch_dir

    def _create_git_repo(self) -> tuple[Path, str]:
        repo_dir = self.tmp_path / "repo"
        repo_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "flags@test.local"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Flags Test"], cwd=repo_dir, check=True, capture_output=True)

        readme = repo_dir / "README.md"
        readme.write_text("# Initial Repo\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "initial base commit"], cwd=repo_dir, check=True, capture_output=True)

        branch_proc = subprocess.run(["git", "branch"], cwd=repo_dir, capture_output=True, text=True)
        base_branch = "master" if "master" in branch_proc.stdout else "main"

        subprocess.run(["git", "checkout", "-b", "feat/spec-guarded-feature"], cwd=repo_dir, check=True, capture_output=True)
        feature_file = repo_dir / "feature.py"
        feature_file.write_text("def feature(): return 42\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "feat: ticket 01 implementation"], cwd=repo_dir, check=True, capture_output=True)

        return repo_dir, base_branch

    def test_check_02_skill_documentation(self) -> None:
        """
        // Scenario: [CHECK-02] Full autonomous pipeline advancement under auto flag
        documented in skills/implement-spec/SKILL.md at seam id="execution_flags".
        """
        content = self.implement_spec_content
        self.assertIn(
            "[CHECK-02]",
            content,
            "skills/implement-spec/SKILL.md must reference scenario [CHECK-02]",
        )
        self.assertRegex(
            content,
            r'id="execution_flags"|#execution_flags',
            "skills/implement-spec/SKILL.md must contain seam anchor 'execution_flags'",
        )
        self.assertRegex(
            content,
            r"--auto",
            "skills/implement-spec/SKILL.md must document the '--auto' flag",
        )
        self.assertRegex(
            content,
            r"(?i)advances?\s+without\s+pausing\s+at\s+Checkpoint\s+1|without\s+pausing|bypasses?\s+Checkpoint\s+1",
            "skills/implement-spec/SKILL.md must document advancing past Checkpoint 1 without pausing",
        )
        self.assertRegex(
            content,
            r"/code-review",
            "skills/implement-spec/SKILL.md must document executing /code-review",
        )
        self.assertRegex(
            content,
            r"/security-audit",
            "skills/implement-spec/SKILL.md must document executing /security-audit",
        )
        self.assertRegex(
            content,
            r"scripts/verify-spec\.sh\s+--reconcile",
            "skills/implement-spec/SKILL.md must document reconciling living specifications via scripts/verify-spec.sh --reconcile",
        )
        self.assertRegex(
            content,
            r"(?i)Checkpoint\s+2.*?(?:Pre-PR|Release\s+Gate)",
            "skills/implement-spec/SKILL.md must document pausing at Checkpoint 2 (Pre-PR Release Gate)",
        )

    def test_check_03_skill_documentation(self) -> None:
        """
        // Scenario: [CHECK-03] Single-step ticket execution under step flag
        documented in skills/implement-spec/SKILL.md at seam id="execution_flags".
        """
        content = self.implement_spec_content
        self.assertIn(
            "[CHECK-03]",
            content,
            "skills/implement-spec/SKILL.md must reference scenario [CHECK-03]",
        )
        self.assertRegex(
            content,
            r"--step",
            "skills/implement-spec/SKILL.md must document the '--step' flag",
        )
        self.assertRegex(
            content,
            r"(?i)exactly\s+1\s+(?:unblocked\s+)?ticket|single[- ]step",
            "skills/implement-spec/SKILL.md must document single ticket execution under --step",
        )
        self.assertRegex(
            content,
            r"scripts/resolve-ticket\.sh",
            "skills/implement-spec/SKILL.md must document resolving ticket on disk via scripts/resolve-ticket.sh",
        )
        self.assertRegex(
            content,
            r"(?i)Recommend-and-Stop",
            "skills/implement-spec/SKILL.md must document concluding with Recommend-and-Stop",
        )

    def test_check_02_auto_advancement_bypasses_checkpoint_1_pause(self) -> None:
        """
        // Scenario: [CHECK-02] evaluate_checkpoint_1_post_implementation with auto_advance=True
        advances past Checkpoint 1 without pausing when 100% DAG tickets are resolved.
        """
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)
        scratch_dir = self._create_feature_scratch({"01": "resolved", "02": "resolved"})
        repo_dir, base_branch = self._create_git_repo()

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref=base_branch,
            auto_advance=True,
        )

        self.assertFalse(paused, "Must not pause at Checkpoint 1 when auto_advance is True")
        self.assertEqual(payload.get("status"), "AUTO_ADVANCED")
        self.assertTrue(payload.get("advance_permitted"))
        self.assertTrue(payload.get("auto_advance"))
        self.assertEqual(payload.get("next_phase"), "code-review")
        self.assertIn("[CHECK-02]", diag)
        self.assertIn("--auto", diag)

        session_data = json.loads((scratch_dir / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session_data.get("checkpoint1", {}).get("status"), "AUTO_ADVANCED")
        self.assertTrue(session_data.get("checkpoint1", {}).get("autoAdvanced"))

    def test_check_02_checkpoint_2_pre_pr_pauses_for_confirmation(self) -> None:
        """
        // Scenario: [CHECK-02] Checkpoint 2 (Pre-PR Release Gate) pauses execution awaiting
        operator confirmation before gh pr create.
        """
        self.assertIsNotNone(
            evaluate_checkpoint_2_pre_pr,
            "evaluate_checkpoint_2_pre_pr must be implemented in scripts/internal/execution_state.py",
        )
        scratch_dir = self._create_feature_scratch({"01": "resolved", "02": "resolved"})

        paused, payload, diag = evaluate_checkpoint_2_pre_pr(
            scratch_dir=scratch_dir,
            pr_title="feat: implement guarded pipeline",
            pr_body="Detailed PR description",
            operator_approved=None,
        )

        self.assertTrue(paused, "Checkpoint 2 must pause awaiting operator sign-off")
        self.assertEqual(payload.get("checkpoint"), 2)
        self.assertEqual(payload.get("status"), "PAUSED_AWAITING_PR_SIGNOFF")
        self.assertFalse(payload.get("ready_for_pr"))
        self.assertIn("Checkpoint 2", diag)
        self.assertIn("Pre-PR Release Gate", diag)

        # Operator approval clears Checkpoint 2
        paused_app, payload_app, diag_app = evaluate_checkpoint_2_pre_pr(
            scratch_dir=scratch_dir,
            pr_title="feat: implement guarded pipeline",
            operator_approved=True,
        )
        self.assertFalse(paused_app, "Checkpoint 2 does not pause once approved")
        self.assertEqual(payload_app.get("status"), "OPERATOR_APPROVED")
        self.assertTrue(payload_app.get("ready_for_pr"))
        self.assertTrue(payload_app.get("advance_permitted"))

    def test_check_03_single_step_execution_halts_with_recommend_and_stop(self) -> None:
        """
        // Scenario: [CHECK-03] Single-step execution under --step halts execution immediately
        with Recommend-and-Stop after completing exactly 1 ticket.
        """
        self.assertIsNotNone(
            evaluate_step_execution,
            "evaluate_step_execution must be implemented in scripts/internal/execution_state.py",
        )

        # Step mode active: must halt immediately
        can_continue, payload, diag = evaluate_step_execution("01", step_mode=True)
        self.assertFalse(can_continue, "Step mode must halt continuation to subsequent tickets")
        self.assertTrue(payload.get("step_mode"))
        self.assertTrue(payload.get("halt_required"))
        self.assertEqual(payload.get("status"), "STEP_COMPLETED")
        self.assertTrue(payload.get("recommend_and_stop"))
        self.assertIn("[CHECK-03]", diag)
        self.assertIn("Recommend-and-Stop", diag)

        # Non-step mode (continuous): does not halt
        can_continue_cont, payload_cont, diag_cont = evaluate_step_execution("01", step_mode=False)
        self.assertTrue(can_continue_cont)
        self.assertFalse(payload_cont.get("halt_required"))

    def test_check_03_can_advance_to_next_ticket_step_mode(self) -> None:
        """
        // Scenario: [CHECK-03] can_advance_to_next_ticket halts with Recommend-and-Stop under step_mode=True.
        """
        self.assertIsNotNone(can_advance_to_next_ticket)

        can_adv, msg = can_advance_to_next_ticket(
            current_ticket_id="01",
            verified_clean=True,
            committed_to_head=True,
            step_mode=True,
        )
        self.assertFalse(can_adv, "can_advance_to_next_ticket must reject advancement under step_mode=True")
        self.assertIn("[CHECK-03]", msg)
        self.assertIn("Recommend-and-Stop", msg)

        # Default continuous mode permits advancement
        can_adv_def, msg_def = can_advance_to_next_ticket(
            current_ticket_id="01",
            verified_clean=True,
            committed_to_head=True,
            step_mode=False,
        )
        self.assertTrue(can_adv_def)
        self.assertIn("[DRAIN-01]", msg_def)

    def test_execution_flags_validation(self) -> None:
        """
        // Scenario: [CHECK-02] [CHECK-03] [ERR-CHECK-01] Validation of execution flags (--auto, --step).
        """
        self.assertIsNotNone(
            validate_execution_flags,
            "validate_execution_flags must be implemented in scripts/internal/execution_state.py",
        )

        # Auto only
        ok, flags, diag = validate_execution_flags(auto=True, step=False)
        self.assertTrue(ok)
        self.assertTrue(flags.get("auto"))
        self.assertFalse(flags.get("step"))
        self.assertIn("[CHECK-02]", diag)

        # Step only
        ok, flags, diag = validate_execution_flags(auto=False, step=True)
        self.assertTrue(ok)
        self.assertFalse(flags.get("auto"))
        self.assertTrue(flags.get("step"))
        self.assertIn("[CHECK-03]", diag)

        # Default (neither)
        ok, flags, diag = validate_execution_flags(auto=False, step=False)
        self.assertTrue(ok)
        self.assertFalse(flags.get("auto"))
        self.assertFalse(flags.get("step"))

        # Mutually exclusive: both auto and step
        ok, flags, diag = validate_execution_flags(auto=True, step=True)
        self.assertFalse(ok)
        self.assertIn("[ERR-CHECK-01]", diag)
        self.assertIn("mutually exclusive", diag.lower())

    def test_execution_flags_cli_mutex_rejection(self) -> None:
        """
        // Scenario: [ERR-CHECK-01] CLI flags evaluation rejects simultaneous --auto and --step.
        """
        script_path = REPO_ROOT / "scripts" / "internal" / "execution_state.py"

        bad_proc = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "flags",
                "--auto",
                "--step",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(bad_proc.returncode, 1, "Must exit with code 1 on mutually exclusive flags")
        self.assertIn("mutually exclusive", bad_proc.stderr.lower() + bad_proc.stdout.lower())

        good_auto = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "flags",
                "--auto",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(good_auto.returncode, 0)
        self.assertIn('"auto": true', good_auto.stdout)

        good_step = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "flags",
                "--step",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(good_step.returncode, 0)
        self.assertIn('"step": true', good_step.stdout)

    def test_checkpoint_1_cli_auto_advancement(self) -> None:
        """
        // Scenario: [CHECK-02] CLI checkpoint-1 invocation supports --auto flag bypassing pause.
        """
        scratch_dir = self._create_feature_scratch({"01": "resolved", "02": "resolved"})
        repo_dir, base_branch = self._create_git_repo()
        script_path = REPO_ROOT / "scripts" / "internal" / "execution_state.py"

        auto_proc = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "checkpoint-1",
                str(scratch_dir),
                "--git-root", str(repo_dir),
                "--base-ref", base_branch,
                "--auto",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(auto_proc.returncode, 0)
        self.assertIn("AUTO_ADVANCED", auto_proc.stdout)
        self.assertIn("[CHECK-02]", auto_proc.stdout)


class TestFlagMutexValidation(unittest.TestCase):
    """
    Unit test suite for CLI Flag Mutex Validation & Error Handling per Track 40 Guarded Swarm Pipeline.
    Covers Ticket 14:
    - [ERR-CHECK-01]: Mutually exclusive CLI flag combination rejection, halting execution with exit code 1
      and displaying clear flag usage diagnostics.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.tmp_path = Path(self.tmp)
        self.script_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"

    def tear_down(self) -> None:
        import shutil
        if self.tmp_path.exists():
            shutil.rmtree(self.tmp, ignore_errors=True)

    def test_err_check_01_seam_callable(self) -> None:
        """
        // Scenario: [ERR-CHECK-01] validate_cli_flags exists and is callable in scripts/internal/resolve_ticket.py.
        """
        self.assertIsNotNone(
            validate_cli_flags,
            "validate_cli_flags must be implemented in scripts/internal/resolve_ticket.py",
        )

    def test_err_check_01_mutex_rejection_direct_call(self) -> None:
        """
        // Scenario: [ERR-CHECK-01] Mutually exclusive flags (--auto and --step) are rejected with exit code 1.
        """
        self.assertIsNotNone(validate_cli_flags)
        assert validate_cli_flags is not None

        # Test via list/argv input
        res_argv = validate_cli_flags(["--auto", "--step"])
        self.assertFalse(res_argv.is_valid)
        self.assertEqual(res_argv.exit_code, 1)
        self.assertTrue(res_argv.flags.get("auto"))
        self.assertTrue(res_argv.flags.get("step"))
        self.assertIn("[ERR-CHECK-01]", res_argv.diagnostic)
        self.assertIn("mutually exclusive", res_argv.diagnostic.lower())

        # Test via keyword arguments
        res_kwargs = validate_cli_flags(auto=True, step=True)
        self.assertFalse(res_kwargs.is_valid)
        self.assertEqual(res_kwargs.exit_code, 1)
        self.assertIn("[ERR-CHECK-01]", res_kwargs.diagnostic)

        # Test via dictionary input
        res_dict = validate_cli_flags({"auto": True, "step": True})
        self.assertFalse(res_dict.is_valid)
        self.assertEqual(res_dict.exit_code, 1)
        self.assertIn("[ERR-CHECK-01]", res_dict.diagnostic)

        # Test via argparse.Namespace input
        import argparse
        ns = argparse.Namespace(auto=True, step=True)
        res_ns = validate_cli_flags(ns)
        self.assertFalse(res_ns.is_valid)
        self.assertEqual(res_ns.exit_code, 1)
        self.assertIn("[ERR-CHECK-01]", res_ns.diagnostic)

    def test_err_check_01_mutex_rejection_exit_on_error(self) -> None:
        """
        // Scenario: [ERR-CHECK-01] validate_cli_flags with exit_on_error=True raises SystemExit(1).
        """
        self.assertIsNotNone(validate_cli_flags)
        assert validate_cli_flags is not None

        with self.assertRaises(SystemExit) as ctx:
            validate_cli_flags(["--auto", "--step"], exit_on_error=True)
        self.assertEqual(ctx.exception.code, 1)

    def test_err_check_01_valid_flag_combinations(self) -> None:
        """
        // Scenario: [ERR-CHECK-01] Valid flag invocations (--auto only, --step only, or neither) succeed.
        """
        self.assertIsNotNone(validate_cli_flags)
        assert validate_cli_flags is not None

        # Auto only
        res_auto = validate_cli_flags(["--auto"])
        self.assertTrue(res_auto.is_valid)
        self.assertEqual(res_auto.exit_code, 0)
        self.assertTrue(res_auto.flags.get("auto"))
        self.assertFalse(res_auto.flags.get("step"))
        self.assertIn("[CHECK-02]", res_auto.diagnostic)

        # Step only
        res_step = validate_cli_flags(["--step"])
        self.assertTrue(res_step.is_valid)
        self.assertEqual(res_step.exit_code, 0)
        self.assertFalse(res_step.flags.get("auto"))
        self.assertTrue(res_step.flags.get("step"))
        self.assertIn("[CHECK-03]", res_step.diagnostic)

        # Default (neither)
        res_none = validate_cli_flags([])
        self.assertTrue(res_none.is_valid)
        self.assertEqual(res_none.exit_code, 0)
        self.assertFalse(res_none.flags.get("auto"))
        self.assertFalse(res_none.flags.get("step"))

    def test_err_check_01_cli_subprocess_mutex_rejection(self) -> None:
        """
        // Scenario: [ERR-CHECK-01] resolve_ticket.py subprocess rejects simultaneous --auto and --step with exit code 1.
        """
        proc = subprocess.run(
            [
                sys.executable,
                str(self.script_path),
                "--auto",
                "--step",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1, "Must exit with code 1 when --auto and --step are both provided")
        combined_err = proc.stderr.lower() + proc.stdout.lower()
        self.assertIn("mutually exclusive", combined_err)
        self.assertIn("[err-check-01]", combined_err)

    def test_err_check_01_resolve_ticket_with_args_and_mutex_flags(self) -> None:
        """
        // Scenario: [ERR-CHECK-01] resolve_ticket.py with ticket arguments and conflicting flags halts immediately.
        """
        proc = subprocess.run(
            [
                sys.executable,
                str(self.script_path),
                "01",
                "c0ffee1",
                "--auto",
                "--step",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        combined_err = proc.stderr.lower() + proc.stdout.lower()
        self.assertIn("mutually exclusive", combined_err)
        self.assertIn("[err-check-01]", combined_err)

    def test_err_check_01_resolve_ticket_sh_mutex_rejection(self) -> None:
        """
        // Scenario: [ERR-CHECK-01] scripts/resolve-ticket.sh rejects simultaneous --auto and --step with exit code 1.
        """
        sh_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        if not sh_path.is_file():
            self.skipTest("scripts/resolve-ticket.sh not found")

        proc = subprocess.run(
            [
                "bash",
                str(sh_path),
                "01",
                "c0ffee1",
                "--auto",
                "--step",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        combined_err = proc.stderr.lower() + proc.stdout.lower()
        self.assertIn("mutually exclusive", combined_err)
        self.assertIn("[err-check-01]", combined_err)


class TestLeanProgressStream(unittest.TestCase):
    """
    Unit test suite for Lean Progress Stream & On-Disk Task Graph Sync per Track 40 Guarded Swarm Pipeline.
    Covers Ticket 15:
    - [LEAN-01]: Bounded 2-line chat progress stream notifications emitted after each ticket resolution,
      barring raw compiler dumps or Mermaid table dumps from transcripts.
    - [LEAN-02]: Authoritative on-disk task graph synchronization without brain mirroring,
      persisting updates directly to .scratch/<feature-slug>/task-graph.md.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.tmp_path = Path(self.tmp)
        self.scratch_dir = self.tmp_path / ".scratch" / "guarded-pipeline"
        self.issues_dir = self.scratch_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.task_graph_file = self.scratch_dir / "task-graph.md"
        self.session_file = self.scratch_dir / "session.json"

        self.task_graph_file.write_text(
            "# Task Graph: Guarded Pipeline\n\n"
            "```mermaid\n"
            "flowchart TD\n"
            "  T14[\"14: Checkpoint 2 (Resolved)\"]\n"
            "  T15[\"15: Lean Progress Stream (In Progress)\"]\n"
            "  T16[\"16: Filesystem Errors (Blocked)\"]\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            "| 14 | Checkpoint 2 | 13 | ✅ resolved | abc1234 |\n"
            "| 15 | Lean Progress Stream | 14 | 🟡 in-progress | - |\n"
            "| 16 | Filesystem Errors | 15 | ⬜ blocked | - |\n",
            encoding="utf-8",
        )
        self.session_file.write_text(
            json.dumps(
                {
                    "feature": "guarded-pipeline",
                    "executionMode": "guarded-pipeline",
                    "activePhase": "implementation",
                    "reviewedCommits": ["abc1234"],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (self.scratch_dir / "execution-state.json").write_text(
            json.dumps(
                {
                    "ticketId": "15",
                    "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
                    "stages": {
                        "1_preflight": "COMPLETED",
                        "2_builder": "COMPLETED",
                        "3_adaptive_review": "COMPLETED",
                        "4_double_verification": "COMPLETED",
                        "5_commit_and_resolve": "IN_PROGRESS",
                    },
                    "updatedAt": "2026-10-29T00:00:00Z",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (self.issues_dir / "14-checkpoint-2.md").write_text("# 14: Checkpoint 2\n\n**Status:** resolved\n", encoding="utf-8")
        (self.issues_dir / "15-lean-progress-stream.md").write_text("# 15: Lean Progress Stream\n\n**Status:** in-progress\n", encoding="utf-8")
        (self.issues_dir / "16-filesystem-errors.md").write_text("# 16: Filesystem Errors\n\n**Status:** ready-for-agent\n", encoding="utf-8")

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_lean_01_bounded_two_line_chat_progress_stream_notifications(self) -> None:
        """
        // Scenario: [LEAN-01] Bounded 2-line chat progress stream notifications emitted after each ticket resolution,
        // barring raw compiler dumps, Markdown tables, or Mermaid diagrams from transcripts.
        """
        self.assertIsNotNone(format_lean_progress_stream)
        assert format_lean_progress_stream is not None

        output = format_lean_progress_stream(
            ticket_id="15",
            commit_sha="def5678",
            task_graph_path=self.task_graph_file,
            feature_dir=self.scratch_dir,
            raw_output=(
                "error TS2322: Type 'string' is not assignable to type 'number'.\n"
                "  src/pipeline.ts:88:12\n\n"
                "| ID | Status |\n"
                "|---|---|\n"
                "| 15 | resolved |\n\n"
                "```mermaid\n"
                "flowchart TD\n"
                "  A --> B\n"
                "```\n"
            ),
        )

        lines = output.strip().splitlines()
        self.assertEqual(len(lines), 2, f"Output must contain strictly 2 lines, got {len(lines)}: {output!r}")

        line1 = lines[0]
        self.assertIn("15", line1)
        self.assertIn("def5678", line1)
        self.assertTrue("resolved" in line1.lower() or "✅" in line1)

        line2 = lines[1]
        self.assertIn("file://", line2)
        self.assertIn("task-graph.md", line2)

        self.assertNotIn("error TS2322", output)
        self.assertNotIn("src/pipeline.ts", output)
        self.assertNotIn("| ID | Status |", output)
        self.assertNotIn("flowchart TD", output)
        self.assertNotIn("mermaid", output.lower())

    def test_lean_01_atomic_resolution_cli_stream_flag(self) -> None:
        """
        // Scenario: [LEAN-01] CLI invocation with --stream/--lean-stream outputs strictly 2-line bounded progress stream.
        """
        script_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"
        proc = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "15",
                "c0ffee1",
                "--tracker-dir", str(self.issues_dir),
                "--root", str(self.tmp_path),
                "--stream",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"Process failed: {proc.stderr}")
        lines = proc.stdout.strip().splitlines()
        self.assertEqual(len(lines), 2, f"CLI output must contain strictly 2 lines, got {len(lines)}: {proc.stdout!r}")
        self.assertIn("15", lines[0])
        self.assertIn("c0ffee1", lines[0])
        self.assertIn("file://", lines[1])

    def test_lean_02_authoritative_on_disk_task_graph_sync_without_brain_mirroring(self) -> None:
        """
        // Scenario: [LEAN-02] Authoritative on-disk task graph synchronization without brain mirroring,
        // persisting updates directly to .scratch/<feature-slug>/task-graph.md and session.json.
        """
        self.assertIsNotNone(format_lean_progress_stream)
        assert format_lean_progress_stream is not None

        brain_conv_dir = self.tmp_path / "appDataDir" / "brain" / "conv-stream-01"
        brain_conv_dir.mkdir(parents=True, exist_ok=True)

        output = format_lean_progress_stream(
            ticket_id="15",
            commit_sha="99feed9",
            task_graph_path=self.task_graph_file,
            feature_dir=self.scratch_dir,
            sync_on_disk=True,
            app_data_dir=brain_conv_dir,
        )

        lines = output.strip().splitlines()
        self.assertEqual(len(lines), 2)

        tg_disk_content = self.task_graph_file.read_text(encoding="utf-8")
        self.assertIn("99feed9", tg_disk_content)
        self.assertIn("✅ resolved", tg_disk_content)

        session_disk_content = json.loads(self.session_file.read_text(encoding="utf-8"))
        self.assertIn("99feed9", session_disk_content.get("reviewedCommits", []))

        # Absolute ban on Brain UI Artifact mirroring ([BAN-01], [LEAN-02])
        self.assertEqual(list(brain_conv_dir.iterdir()), [], "Brain directory must contain zero mirrored artifacts")

    def test_lean_02_sync_task_graph_on_disk_helper(self) -> None:
        """
        // Scenario: [LEAN-02] sync_task_graph_on_disk helper directly updates on-disk files without brain mirroring.
        """
        self.assertIsNotNone(sync_task_graph_on_disk)
        assert sync_task_graph_on_disk is not None

        brain_conv_dir = self.tmp_path / "appDataDir" / "brain" / "conv-stream-02"
        brain_conv_dir.mkdir(parents=True, exist_ok=True)

        res_path = sync_task_graph_on_disk(
            feature_dir_or_task_graph=self.task_graph_file,
            ticket_id="15",
            commit_sha="feed123",
            status="✅ resolved",
            app_data_dir=brain_conv_dir,
        )

        self.assertEqual(res_path, self.task_graph_file)
        self.assertTrue(self.task_graph_file.is_file())
        tg_disk_content = self.task_graph_file.read_text(encoding="utf-8")
        self.assertIn("feed123", tg_disk_content)

        self.assertEqual(list(brain_conv_dir.iterdir()), [])

    def test_lean_01_idempotent_resolution_stream(self) -> None:
        """
        // Scenario: [LEAN-01] Idempotent ticket resolution with --stream outputs strictly 2-line bounded summary.
        """
        script_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"
        proc1 = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "15",
                "c0ffee1",
                "--tracker-dir", str(self.issues_dir),
                "--root", str(self.tmp_path),
                "--stream",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc1.returncode, 0)
        lines1 = proc1.stdout.strip().splitlines()
        self.assertEqual(len(lines1), 2)

        proc2 = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "15",
                "c0ffee1",
                "--tracker-dir", str(self.issues_dir),
                "--root", str(self.tmp_path),
                "--stream",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc2.returncode, 0)
        lines2 = proc2.stdout.strip().splitlines()
        self.assertEqual(len(lines2), 2)
        self.assertIn("15", lines2[0])
        self.assertIn("c0ffee1", lines2[0])
        self.assertIn("file://", lines2[1])

    def test_lean_01_ticket_id_formats(self) -> None:
        """
        // Scenario: [LEAN-01] format_lean_progress_stream correctly formats int, #NN, and filename ticket references.
        """
        self.assertIsNotNone(format_lean_progress_stream)
        assert format_lean_progress_stream is not None

        out_int = format_lean_progress_stream(
            ticket_id=15,
            commit_sha="abc0001",
            task_graph_path=self.task_graph_file,
        )
        lines_int = out_int.strip().splitlines()
        self.assertEqual(len(lines_int), 2)
        self.assertIn("15", lines_int[0])

        out_hash = format_lean_progress_stream(
            ticket_id="#15",
            commit_sha="abc0002",
            task_graph_path=self.task_graph_file,
        )
        lines_hash = out_hash.strip().splitlines()
        self.assertEqual(len(lines_hash), 2)
        self.assertIn("15", lines_hash[0])

        out_file = format_lean_progress_stream(
            ticket_id="15-lean-progress-stream.md",
            commit_sha="abc0003",
            task_graph_path=self.task_graph_file,
        )
        lines_file = out_file.strip().splitlines()
        self.assertEqual(len(lines_file), 2)
        self.assertIn("15", lines_file[0])

    def test_lean_01_accurate_progress_ratio_deterministic(self) -> None:
        """
        // Scenario: [LEAN-01] Progress ratio is deterministic and accounts for resolving ticket across sync modes.
        """
        out_no_sync = format_lean_progress_stream(
            ticket_id="15",
            commit_sha="def1111",
            task_graph_path=self.task_graph_file,
            feature_dir=self.scratch_dir,
            sync_on_disk=False,
        )
        line1_no_sync = out_no_sync.strip().splitlines()[0]
        self.assertTrue(line1_no_sync.startswith("[2/3] ✅ Ticket '15' resolved (commit: 'def1111')"))

        out_sync = format_lean_progress_stream(
            ticket_id="15",
            commit_sha="def2222",
            task_graph_path=self.task_graph_file,
            feature_dir=self.scratch_dir,
            sync_on_disk=True,
        )
        line1_sync = out_sync.strip().splitlines()[0]
        self.assertTrue(line1_sync.startswith("[2/3] ✅ Ticket '15' resolved (commit: 'def2222')"))

    def test_lean_01_status_propagation_and_formatting(self) -> None:
        """
        // Scenario: [LEAN-01] [LEAN-02] Non-resolved status is accurately formatted and synchronized to task-graph.md.
        """
        output = format_lean_progress_stream(
            ticket_id="15",
            commit_sha="",
            task_graph_path=self.task_graph_file,
            feature_dir=self.scratch_dir,
            status="🟡 in-progress",
            sync_on_disk=True,
        )
        lines = output.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("🟡 Ticket '15' in-progress", lines[0])

        tg_content = self.task_graph_file.read_text(encoding="utf-8")
        self.assertIn("🟡 in-progress", tg_content)

    def test_lean_02_nonexistent_task_graph_file_path_resolution(self) -> None:
        """
        // Scenario: [LEAN-02] sync_task_graph_on_disk resolves non-existent task-graph.md without path nesting.
        """
        nonexistent_path = self.tmp_path / "new_feature_dir" / "task-graph.md"
        resolved_path = sync_task_graph_on_disk(
            feature_dir_or_task_graph=nonexistent_path,
            ticket_id="15",
            commit_sha="abc9999",
        )
        self.assertEqual(resolved_path, nonexistent_path.resolve())
        self.assertFalse(str(resolved_path).endswith("task-graph.md/task-graph.md"))

    def test_lean_01_sanitization_and_none_commit_handling(self) -> None:
        """
        // Scenario: [LEAN-01] Sanitizes newlines in inputs and handles None commit_sha cleanly.
        """
        output = format_lean_progress_stream(
            ticket_id="15\n",
            commit_sha=None,
            task_graph_path=self.task_graph_file,
        )
        lines = output.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("Ticket '15' resolved", lines[0])
        self.assertNotIn("None", lines[0])


class TestFilesystemIoResilience(unittest.TestCase):
    """
    Unit test suite for Filesystem Permissions & I/O Error Resilience per Track 40 Guarded Swarm Pipeline.
    Covers Ticket 16:
    - [ERR-LEAN-01]: Filesystem write failure or permissions denial handling, catching I/O exceptions,
      preserving git commit references, halting with exit code 1, logging ESCALATION_IO_ERROR,
      strictly barring Antigravity Brain UI artifact creation, and outputting actionable recovery instructions.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.tmp_path = Path(self.tmp)
        self.scratch_dir = self.tmp_path / ".scratch" / "guarded-pipeline"
        self.issues_dir = self.scratch_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.task_graph_file = self.scratch_dir / "task-graph.md"
        self.session_file = self.scratch_dir / "session.json"
        self.brain_dir = self.tmp_path / "appDataDir" / "brain" / "conv-resilience-01"
        self.brain_dir.mkdir(parents=True, exist_ok=True)

        self.task_graph_file.write_text(
            "# Task Graph: Guarded Pipeline\n\n"
            "```mermaid\n"
            "flowchart TD\n"
            "  T15[\"15: Lean Progress Stream (Resolved)\"]\n"
            "  T16[\"16: Filesystem Errors (In Progress)\"]\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            "| 15 | Lean Progress Stream | 14 | ✅ resolved | abc1234 |\n"
            "| 16 | Filesystem Errors | 15 | 🟡 in-progress | - |\n",
            encoding="utf-8",
        )
        self.session_file.write_text(
            json.dumps(
                {
                    "feature": "guarded-pipeline",
                    "executionMode": "guarded-pipeline",
                    "activePhase": "implementation",
                    "reviewedCommits": ["abc1234"],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (self.scratch_dir / "execution-state.json").write_text(
            json.dumps(
                {
                    "ticketId": "16",
                    "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
                    "stages": {
                        "1_preflight": "COMPLETED",
                        "2_builder": "COMPLETED",
                        "3_adaptive_review": "COMPLETED",
                        "4_double_verification": "COMPLETED",
                        "5_commit_and_resolve": "IN_PROGRESS",
                    },
                    "updatedAt": "2026-10-29T00:00:00Z",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (self.issues_dir / "15-lean-progress-stream.md").write_text(
            "# 15: Lean Progress Stream\n\n**Status:** resolved\n", encoding="utf-8"
        )
        self.ticket_16_file = self.issues_dir / "16-filesystem-errors.md"
        self.ticket_16_file.write_text(
            "# 16: Filesystem Errors\n\n**Status:** in-progress\n", encoding="utf-8"
        )

    def tearDown(self) -> None:
        try:
            os.chmod(self.task_graph_file, 0o644)
        except OSError:
            pass
        try:
            os.chmod(self.session_file, 0o644)
        except OSError:
            pass
        try:
            os.chmod(self.ticket_16_file, 0o644)
        except OSError:
            pass
        try:
            os.chmod(self.scratch_dir, 0o755)
        except OSError:
            pass
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_err_lean_01_handle_filesystem_io_error_direct_seam(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] Target seam handle_filesystem_io_error catches I/O exception,
        // halts with exit code 1, logs ESCALATION_IO_ERROR, preserves commit SHA,
        // bars Antigravity Brain UI artifact creation, and provides actionable recovery instructions.
        """
        self.assertIsNotNone(
            handle_filesystem_io_error,
            "handle_filesystem_io_error must be defined in scripts/internal/resolve_ticket.py",
        )
        assert handle_filesystem_io_error is not None

        perm_exc = PermissionError(13, "Permission denied")
        failing_path = self.task_graph_file

        result = handle_filesystem_io_error(
            target_path=failing_path,
            exc=perm_exc,
            ticket_id="16",
            commit_sha="fedcba98",
            feature_dir=self.scratch_dir,
            action="synchronize ticket status",
            app_data_dir=self.brain_dir,
        )

        self.assertEqual(result.exit_code, 1, "Exit code must be 1 on filesystem error")
        self.assertEqual(result[0], 1, "Tuple exit_code must unpack as 1")
        self.assertEqual(result.escalation, "ESCALATION_IO_ERROR")
        self.assertEqual(result.tag, "[ERR-LEAN-01]")
        self.assertEqual(result.commit_sha, "fedcba98")
        self.assertEqual(result.target_path, failing_path)

        msg = result.message
        self.assertIn("ESCALATION_IO_ERROR", msg)
        self.assertIn(str(failing_path), msg)
        self.assertIn("Permission denied", msg)
        self.assertIn("fedcba98", msg)
        self.assertIn("./scripts/resolve-ticket.sh", msg)
        self.assertIn("chmod", msg.lower())

        self.assertEqual(
            list(self.brain_dir.iterdir()),
            [],
            "Strictly barred from falling back to Antigravity Brain UI artifact creation",
        )

    def test_err_lean_01_sync_task_graph_on_disk_catches_permission_denial(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] sync_task_graph_on_disk catches read-only permission denial,
        // triggers handle_filesystem_io_error, halts with exit code 1, and raises FilesystemSyncError.
        """
        self.assertIsNotNone(sync_task_graph_on_disk)
        assert sync_task_graph_on_disk is not None

        os.chmod(self.task_graph_file, 0o444)

        with self.assertRaises(OSError) as ctx:
            sync_task_graph_on_disk(
                feature_dir_or_task_graph=self.task_graph_file,
                ticket_id="16",
                commit_sha="c0ffee99",
                status="✅ resolved",
                app_data_dir=self.brain_dir,
            )

        err_obj = ctx.exception
        err_msg = str(err_obj)
        self.assertIn("ESCALATION_IO_ERROR", err_msg)
        self.assertIn(str(self.task_graph_file), err_msg)
        self.assertIn("c0ffee99", err_msg)
        self.assertEqual(list(self.brain_dir.iterdir()), [])

    def test_err_lean_01_resolve_ticket_atomic_task_graph_write_failure(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] resolve_ticket_atomic halts with exit code 1 and logs ESCALATION_IO_ERROR
        // when task-graph.md is read-only or encounters an I/O write failure, preserving commit SHA.
        """
        self.assertIsNotNone(resolve_ticket_atomic)
        assert resolve_ticket_atomic is not None

        os.chmod(self.task_graph_file, 0o444)

        res = resolve_ticket_atomic(
            ticket_ref="16",
            commit_sha="1a2b3c4d",
            root_dir=self.tmp_path,
            tracker_dir=self.issues_dir,
            lean_stream=True,
            app_data_dir=self.brain_dir,
        )

        exit_code, msg = res
        self.assertEqual(exit_code, 1, "resolve_ticket_atomic must halt with exit code 1 on I/O error")
        self.assertIn("ESCALATION_IO_ERROR", msg)
        self.assertIn(str(self.task_graph_file), msg)
        self.assertIn("1a2b3c4d", msg)
        self.assertIn("./scripts/resolve-ticket.sh", msg)
        self.assertEqual(list(self.brain_dir.iterdir()), [])

    def test_err_lean_01_resolve_ticket_atomic_session_anchor_write_failure(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] resolve_ticket_atomic halts with exit code 1 and logs ESCALATION_IO_ERROR
        // when session.json encounters a write failure or permission denial.
        """
        self.assertIsNotNone(resolve_ticket_atomic)
        assert resolve_ticket_atomic is not None

        os.chmod(self.session_file, 0o444)

        res = resolve_ticket_atomic(
            ticket_ref="16",
            commit_sha="5e6f7a8b",
            root_dir=self.tmp_path,
            tracker_dir=self.issues_dir,
            lean_stream=True,
            app_data_dir=self.brain_dir,
        )

        exit_code, msg = res
        self.assertEqual(exit_code, 1, "resolve_ticket_atomic must halt with exit code 1 on session.json error")
        self.assertIn("ESCALATION_IO_ERROR", msg)
        self.assertIn(str(self.session_file), msg)
        self.assertIn("5e6f7a8b", msg)
        self.assertIn("./scripts/resolve-ticket.sh", msg)
        self.assertEqual(list(self.brain_dir.iterdir()), [])

    def test_err_lean_01_resolve_ticket_atomic_ticket_frontmatter_write_failure(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] resolve_ticket_atomic halts with exit code 1 and logs ESCALATION_IO_ERROR
        // when updating ticket markdown frontmatter encounters a permission error.
        """
        self.assertIsNotNone(resolve_ticket_atomic)
        assert resolve_ticket_atomic is not None

        os.chmod(self.ticket_16_file, 0o444)

        res = resolve_ticket_atomic(
            ticket_ref="16",
            commit_sha="99887766",
            root_dir=self.tmp_path,
            tracker_dir=self.issues_dir,
            lean_stream=True,
            app_data_dir=self.brain_dir,
        )

        exit_code, msg = res
        self.assertEqual(exit_code, 1, "resolve_ticket_atomic must halt with exit code 1 on ticket file error")
        self.assertIn("ESCALATION_IO_ERROR", msg)
        self.assertIn(str(self.ticket_16_file), msg)
        self.assertIn("99887766", msg)
        self.assertIn("./scripts/resolve-ticket.sh", msg)
        self.assertEqual(list(self.brain_dir.iterdir()), [])

    def test_err_lean_01_cli_filesystem_io_error_halts_with_exit_code_1(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] CLI execution of resolve_ticket.py halts with exit code 1,
        // logs ESCALATION_IO_ERROR, outputs exact file path and system error to stderr,
        // and preserves git commit references with actionable recovery command.
        """
        script_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"
        os.chmod(self.task_graph_file, 0o444)

        proc = subprocess.run(
            [
                sys.executable,
                str(script_path),
                "16",
                "beef4444",
                "--tracker-dir", str(self.issues_dir),
                "--root", str(self.tmp_path),
                "--stream",
                "--app-data-dir", str(self.brain_dir),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(proc.returncode, 1, f"Process must exit 1, got {proc.returncode}")
        combined_output = proc.stdout + proc.stderr
        self.assertIn("ESCALATION_IO_ERROR", combined_output)
        self.assertIn(str(self.task_graph_file), combined_output)
        self.assertIn("beef4444", combined_output)
        self.assertIn("./scripts/resolve-ticket.sh", combined_output)
        self.assertEqual(list(self.brain_dir.iterdir()), [])

    def test_err_lean_01_execution_state_atomic_rollback(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] Execution state writers perform safe atomic rollback on OSError,
        // raising PermissionError/OSError and cleanly purging temporary .tmp files without state corruption.
        """
        from scripts.internal.execution_state import transition_execution_state

        state_file = self.scratch_dir / "execution-state.json"
        self.assertTrue(state_file.is_file())
        os.chmod(state_file, 0o444)

        with self.assertRaises(OSError):
            transition_execution_state(self.scratch_dir, "STAGE_3_ADAPTIVE_REVIEW")

        tmp_files = list(self.scratch_dir.glob("*.tmp*"))
        self.assertEqual(tmp_files, [], f"No orphaned temporary files should linger after write failure: {tmp_files}")

    def test_err_lean_01_enospc_on_session_anchor_identifies_session_json_target(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] Storage exhaustion (ENOSPC) on session.json during ticket resolution
        // correctly attributes target_path to session.json rather than defaulting to task-graph.md.
        """
        from unittest.mock import patch
        import errno

        with patch("scripts.internal.resolve_ticket._record_verified_commit_in_anchor") as mock_anchor:
            mock_anchor.side_effect = OSError(errno.ENOSPC, "No space left on device", str(self.session_file))

            res = resolve_ticket_atomic(
                ticket_ref="16",
                commit_sha="cafe9876",
                root_dir=self.tmp_path,
                tracker_dir=self.issues_dir,
                lean_stream=True,
                app_data_dir=self.brain_dir,
            )

            exit_code, msg = res
            self.assertEqual(exit_code, 1)
            self.assertIn("ESCALATION_IO_ERROR", msg)
            self.assertEqual(res.target_path, self.session_file)
            self.assertIn(str(self.session_file), msg)
            self.assertIn("cafe9876", msg)
            self.assertIn("ENOSPC", msg)

    def test_err_lean_01_enospc_on_task_graph_identifies_task_graph_target(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] Storage exhaustion (ENOSPC) on task-graph.md during sync_task_graph_on_disk
        // correctly attributes target_path to task-graph.md rather than session.json.
        """
        from unittest.mock import patch
        import errno

        with patch("scripts.internal.resolve_ticket.update_task_graph_progress") as mock_tg:
            mock_tg.side_effect = OSError(errno.ENOSPC, "No space left on device", str(self.task_graph_file))

            with self.assertRaises(FilesystemSyncError) as ctx:
                sync_task_graph_on_disk(
                    feature_dir_or_task_graph=self.task_graph_file,
                    ticket_id="16",
                    commit_sha="beef1234",
                    status="✅ resolved",
                    app_data_dir=self.brain_dir,
                )

            err = ctx.exception
            self.assertEqual(err.result.target_path, self.task_graph_file)
            self.assertIn(str(self.task_graph_file), err.result.message)
            self.assertIn("beef1234", err.result.message)

    def test_err_lean_01_temporary_file_path_sanitized_in_recovery_instructions(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] Temporary staging files (.task-graph.md.tmp.<pid>_<uuid>)
        // are normalized to the canonical target path in error diagnostics and recovery instructions.
        """
        temp_target = self.scratch_dir / ".task-graph.md.tmp.1234_abc987"
        perm_exc = PermissionError(13, f"Permission denied: '{temp_target}'")

        res = handle_filesystem_io_error(
            target_path=temp_target,
            exc=perm_exc,
            ticket_id="16",
            commit_sha="a1b2c3d4",
            feature_dir=self.scratch_dir,
            app_data_dir=self.brain_dir,
        )

        self.assertEqual(res.target_path, self.task_graph_file)
        self.assertNotIn(".tmp.", res.recovery_instructions)
        self.assertIn(str(self.task_graph_file), res.recovery_instructions)
        self.assertIn("a1b2c3d4", res.recovery_instructions)

    def test_err_lean_01_task_graph_atomic_rollback_on_write_failure_preserves_content(self) -> None:
        """
        // Scenario: [ERR-LEAN-01] Atomic write failure preserves existing file content intact,
        // strictly barring destructive in-place truncation.
        """
        from scripts.internal.resolve_ticket import _atomic_write_file

        original_content = self.task_graph_file.read_text(encoding="utf-8")
        self.assertGreater(len(original_content), 0)

        from unittest.mock import patch
        import errno

        with patch("os.replace") as mock_replace:
            mock_replace.side_effect = OSError(errno.ENOSPC, "No space left on device")
            with self.assertRaises(OSError):
                _atomic_write_file(self.task_graph_file, "# Broken Data\n", raise_on_error=True)

        current_content = self.task_graph_file.read_text(encoding="utf-8")
        self.assertEqual(current_content, original_content, "Original file content must not be truncated on write failure")





class TestGuardedPipelineE2E(unittest.TestCase):
    """
    Comprehensive End-to-End integration test suite for the Guarded Autonomous Swarm Pipeline
    and Living Specification Reconciliation per Track 40.
    Covers Ticket 17:
    - [E2E-01]: End-to-end validation of the Guarded Autonomous Swarm Pipeline executing sequential
      draining, Double-Verification Gate, Anti-Tautology enforcement, and Checkpoint pauses across
      all 24 delta specification scenarios.
    - [E2E-02]: Full mechanical reconciliation of .scratch/guarded-pipeline/spec.md into living
      specification docs/specs/implement-spec/spec.md with 100% scenario preservation via
      scripts/verify-spec.sh --reconcile.
    """

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        self.feature_slug = "test-e2e"
        self.scratch_dir = self.tmp_path / ".scratch" / self.feature_slug
        self.issues_dir = self.scratch_dir / "issues"
        self.brain_dir = self.tmp_path / "brain"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.brain_dir.mkdir(parents=True, exist_ok=True)

        self.session_file = self.scratch_dir / "session.json"
        self.task_graph_file = self.scratch_dir / "task-graph.md"

        self.session_file.write_text(
            json.dumps(
                {
                    "feature": self.feature_slug,
                    "activeSpec": "docs/specs/implement-spec/spec.md",
                    "createdAt": "2026-10-30T00:00:00Z",
                    "executionMode": "planning",
                    "activePhase": "to-tickets",
                    "git": {
                        "baseBranch": "main",
                        "integrationBranch": f"feat/spec-{self.feature_slug}",
                    },
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        self.task_graph_file.write_text(
            "# Task Graph: test-e2e\n\n"
            "| ID | Title | Status | Blocked By | Verification |\n"
            "|---|---|---|---|---|\n"
            "| 01 | Core Setup | ⏳ ready-for-agent | none | python3 -m unittest -v |\n"
            "| 02 | Auth Domain | 🔒 blocked | 01 | python3 -m unittest -v |\n"
            "| 03 | API Gateway | 🔒 blocked | 02 | python3 -m unittest -v |\n\n"
            "```mermaid\n"
            "flowchart TD\n"
            '    01["01: Core Setup"] --> 02["02: Auth Domain"]\n'
            '    02 --> 03["03: API Gateway"]\n'
            "```\n",
            encoding="utf-8",
        )

        (self.issues_dir / "01-core-setup.md").write_text(
            "# 01: Core Setup\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** none\n"
            "**Context:** docs/specs/implement-spec/spec.md\n"
            "**Seam:** src/core.py\n"
            "**Verification:** python3 -m unittest -v\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[CORE-01]**: Core setup verification.\n",
            encoding="utf-8",
        )

        (self.issues_dir / "02-auth-domain.md").write_text(
            "# 02: Auth Domain\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** 01\n"
            "**Context:** docs/specs/implement-spec/spec.md\n"
            "**Seam:** src/auth.py\n"
            "**Verification:** python3 -m unittest -v\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[AUTH-01]**: Auth verification.\n",
            encoding="utf-8",
        )

        (self.issues_dir / "03-api-gateway.md").write_text(
            "# 03: API Gateway\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** 02\n"
            "**Context:** docs/specs/implement-spec/spec.md\n"
            "**Seam:** src/gateway.py\n"
            "**Verification:** python3 -m unittest -v\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[GATEWAY-01]**: Gateway verification.\n",
            encoding="utf-8",
        )

        (self.scratch_dir / "execution-state.json").write_text(
            json.dumps({"ticketId": "01", "activeStage": "STAGE_5_COMMIT_AND_RESOLVE"}),
            encoding="utf-8",
        )
        (self.tmp_path / ".git").mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_e2e_01_full_pipeline_sequential_draining_and_checkpoints(self) -> None:
        """
        // Scenario: [E2E-01] End-to-end validation of the Guarded Autonomous Swarm Pipeline executing
        // sequential draining, Double-Verification Gate, Anti-Tautology enforcement, and Checkpoint pauses.
        """
        self.assertIsNotNone(validate_session_anchor)
        self.assertIsNotNone(init_guarded_pipeline)
        self.assertIsNotNone(compute_sequential_frontier)
        self.assertIsNotNone(claim_ticket)
        self.assertIsNotNone(build_in_band_stage1_builder_brief)
        self.assertIsNotNone(build_in_band_stage2_active_worker_brief)
        self.assertIsNotNone(validate_coordinator_continuation)
        self.assertIsNotNone(resolve_ticket_atomic)
        self.assertIsNotNone(can_advance_to_next_ticket)
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)

        # 1. Preflight rejection on uninspected specification or dirty git status [INGEST-02]
        uninspected_dir = self.tmp_path / "uninspected"
        uninspected_dir.mkdir(parents=True, exist_ok=True)
        uninspected_ok, _, uninspected_diags = init_guarded_pipeline(uninspected_dir, allow_dirty=True)
        self.assertFalse(uninspected_ok)
        self.assertTrue(any("[INGEST-02]" in d for d in uninspected_diags))

        from unittest.mock import patch
        with patch("subprocess.run") as mock_subproc:
            mock_subproc.return_value = unittest.mock.Mock(returncode=0, stdout=" M dirty_file.py\n")
            dirty_ok, _, dirty_diags = init_guarded_pipeline(self.scratch_dir, git_root=self.tmp_path, allow_dirty=False)
            self.assertFalse(dirty_ok)
            self.assertTrue(any("[INGEST-02]" in d for d in dirty_diags))

        # 2. Preflight rejection on malformed session anchor schema [ERR-INGEST-01]
        corrupted_dir = self.tmp_path / "corrupted"
        corrupted_dir.mkdir(parents=True, exist_ok=True)
        corrupted_session = corrupted_dir / "session.json"
        corrupted_session.write_text("{ broken: json", encoding="utf-8")
        corrupt_valid, _, corrupt_diags = validate_session_anchor(corrupted_session)
        self.assertFalse(corrupt_valid)
        self.assertTrue(any("[ERR-INGEST-01]" in d for d in corrupt_diags))

        # 3. Valid session anchor and pipeline initialization [INGEST-01]
        valid_anchor, anchor_data, anchor_diags = validate_session_anchor(self.scratch_dir)
        self.assertTrue(valid_anchor)
        self.assertEqual(anchor_data.get("feature"), self.feature_slug)

        init_ok, init_session, init_diags = init_guarded_pipeline(
            self.scratch_dir,
            allow_dirty=True,
        )
        self.assertTrue(init_ok)
        self.assertEqual(init_session.get("executionMode"), "guarded-pipeline")
        self.assertEqual(init_session.get("integrationBranch"), f"feat/spec-{self.feature_slug}")
        self.assertTrue(any("[INGEST-01]" in d for d in init_diags))

        # 4. Topological dependency ordering: Ticket 01 is candidate; 02 and 03 are locked [DRAIN-02]
        frontier_1 = compute_sequential_frontier(self.scratch_dir)
        self.assertEqual(frontier_1, ["01"])

        # 5. Claim ticket 01 [SWARM-01]
        claim_res_1 = claim_ticket("01", tracker_dir=self.issues_dir)
        self.assertEqual(claim_res_1.exit_code, 0)
        t1_content = (self.issues_dir / "01-core-setup.md").read_text(encoding="utf-8")
        self.assertIn("in-progress", t1_content)

        # 6. Formulate Stage 1 Builder brief with 6-field contract and pristine context [SWARM-01]
        t1_meta = {
            "id": "01",
            "path": str(self.issues_dir / "01-core-setup.md"),
            "context": "docs/specs/implement-spec/spec.md",
            "seam": "src/core.py",
            "verification": "python3 -m unittest -v",
        }
        b1_brief = build_in_band_stage1_builder_brief(t1_meta, feature_slug=self.feature_slug)
        self.assertIn("<role_and_objective>", b1_brief["Prompt"])
        self.assertIn("<context_pointers>", b1_brief["Prompt"])
        self.assertIn("<architectural_seam>", b1_brief["Prompt"])
        self.assertIn("<verification_gate>", b1_brief["Prompt"])
        self.assertIn("<strict_guardrails>", b1_brief["Prompt"])
        self.assertIn("<completion_protocol>", b1_brief["Prompt"])
        self.assertEqual(b1_brief["Workspace"], "inherit")

        # 7. Formulate Stage 2 Active Worker brief with Three-Tag Contract [SWARM-01]
        stage1_report_1 = {
            "ticket_id": "01",
            "stage_status": "BUILDER_GREEN",
            "summary": "Core setup implemented with strict public seams.",
            "tests_added": ["tests/test_core.py"],
            "verification_record": {"deep": ["test_core"], "shallow": [], "unverified": []},
        }
        b2_brief = build_in_band_stage2_active_worker_brief(
            t1_meta,
            stage1_report=stage1_report_1,
            feature_slug=self.feature_slug,
        )
        self.assertIn("<original_task>", b2_brief["Prompt"])
        self.assertIn("<prior_attempt>", b2_brief["Prompt"])
        self.assertIn("<instructions>", b2_brief["Prompt"])

        # 8. Coordinator Continuation Mandate: receiving completion does not conclude turn [SWARM-02]
        coord_cont_fail, coord_msg_fail = validate_coordinator_continuation(
            ticket_id="01",
            worker_report={"ticket_id": "01", "status": "COMPLETED"},
            double_verify_exit_code=1,
            committed_to_head=False,
        )
        self.assertFalse(coord_cont_fail)
        self.assertIn("[SWARM-02]", coord_msg_fail)
        self.assertIn("Double-Verification Gate failed", coord_msg_fail)

        coord_cont_uncommitted, coord_msg_uncommitted = validate_coordinator_continuation(
            ticket_id="01",
            worker_report={"ticket_id": "01", "status": "COMPLETED"},
            double_verify_exit_code=0,
            committed_to_head=False,
        )
        self.assertFalse(coord_cont_uncommitted)
        self.assertIn("[SWARM-02]", coord_msg_uncommitted)
        self.assertIn("have not been committed", coord_msg_uncommitted)

        coord_cont_err, coord_msg_err = validate_coordinator_continuation(
            ticket_id="01",
            worker_report={"ticket_id": "01", "stage_status": "BUILDER_FAILED"},
            double_verify_exit_code=0,
            committed_to_head=True,
        )
        self.assertFalse(coord_cont_err)
        self.assertIn("[SWARM-02]", coord_msg_err)

        coord_cont_1, coord_msg_1 = validate_coordinator_continuation(
            ticket_id="01",
            worker_report={"ticket_id": "01", "status": "COMPLETED"},
            double_verify_exit_code=0,
            committed_to_head=True,
        )
        self.assertTrue(coord_cont_1)
        self.assertIn("[SWARM-02]", coord_msg_1)

        # 9. Atomic resolution & HEAD commit without Brain UI mirroring [DRAIN-01] [LEAN-01] [LEAN-02]
        res_1 = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="aaa1111",
            tracker_dir=self.issues_dir,
            root_dir=self.tmp_path,
            lean_stream=True,
            app_data_dir=self.brain_dir,
        )
        self.assertEqual(res_1.exit_code, 0)
        self.assertEqual(list(self.brain_dir.iterdir()), [])
        self.assertIn("[1/3]", res_1.message)
        self.assertIn("aaa1111", res_1.message)

        # 10. Advance sequentially: Ticket 02 is now unblocked on the frontier [DRAIN-01] [DRAIN-02]
        can_adv_1, _ = can_advance_to_next_ticket(
            current_ticket_id="01",
            verified_clean=True,
            committed_to_head=True,
        )
        self.assertTrue(can_adv_1)
        frontier_2 = compute_sequential_frontier(self.scratch_dir)
        self.assertEqual(frontier_2, ["02"])

        claim_ticket("02", tracker_dir=self.issues_dir)
        (self.scratch_dir / "execution-state.json").write_text(
            json.dumps({"ticketId": "02", "activeStage": "STAGE_5_COMMIT_AND_RESOLVE"}),
            encoding="utf-8",
        )
        res_2 = resolve_ticket_atomic(
            ticket_ref="02",
            commit_sha="bbb2222",
            tracker_dir=self.issues_dir,
            root_dir=self.tmp_path,
            lean_stream=True,
            app_data_dir=self.brain_dir,
        )
        self.assertEqual(res_2.exit_code, 0)

        can_adv_2, _ = can_advance_to_next_ticket(
            current_ticket_id="02",
            verified_clean=True,
            committed_to_head=True,
        )
        self.assertTrue(can_adv_2)
        frontier_3 = compute_sequential_frontier(self.scratch_dir)
        self.assertEqual(frontier_3, ["03"])

        claim_ticket("03", tracker_dir=self.issues_dir)
        (self.scratch_dir / "execution-state.json").write_text(
            json.dumps({"ticketId": "03", "activeStage": "STAGE_5_COMMIT_AND_RESOLVE"}),
            encoding="utf-8",
        )
        res_3 = resolve_ticket_atomic(
            ticket_ref="03",
            commit_sha="ccc3333",
            tracker_dir=self.issues_dir,
            root_dir=self.tmp_path,
            lean_stream=True,
            app_data_dir=self.brain_dir,
        )
        self.assertEqual(res_3.exit_code, 0)

        # 11. Frontier is completely drained (100% DAG tickets resolved)
        frontier_final = compute_sequential_frontier(self.scratch_dir)
        self.assertEqual(frontier_final, [])

        # 12. Checkpoint 1 (Post-Implementation Gate) pause under default mode [CHECK-01]
        cp1_paused, cp1_payload, cp1_diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=self.scratch_dir,
            auto_advance=False,
            operator_approved=None,
        )
        self.assertTrue(cp1_paused)
        self.assertEqual(cp1_payload.get("status"), "PAUSED_AWAITING_SIGNOFF")
        self.assertIn("[CHECK-01]", cp1_diag)

        # 13. Operator rejection at Checkpoint 1 halts cleanly without advancing [EDGE-CHECK-01]
        reject_paused, reject_payload, reject_diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=self.scratch_dir,
            operator_approved=False,
        )
        self.assertFalse(reject_paused)
        self.assertEqual(reject_payload.get("status"), "OPERATOR_REJECTED")
        self.assertIn("[EDGE-CHECK-01]", reject_diag)
        self.assertTrue(reject_payload.get("workspace_preserved"))

    def test_e2e_01_execution_flags_autonomous_advance_and_single_step(self) -> None:
        """
        // Scenario: [E2E-01] End-to-end execution flag control under --auto and --step with mutex rejection.
        """
        self.assertIsNotNone(validate_execution_flags)
        self.assertIsNotNone(evaluate_step_execution)
        self.assertIsNotNone(evaluate_checkpoint_1_post_implementation)
        self.assertIsNotNone(evaluate_checkpoint_2_pre_pr)

        # 1. Mutually exclusive flag validation rejection [ERR-CHECK-01]
        mutex_valid, _, mutex_diag = validate_execution_flags(auto=True, step=True)
        self.assertFalse(mutex_valid)
        self.assertIn("[ERR-CHECK-01]", mutex_diag)
        self.assertIn("mutually exclusive", mutex_diag.lower())

        # 2. Autonomous advancement cruise control (--auto) bypassing Checkpoint 1 [CHECK-02]
        for tid in ["01", "02", "03"]:
            matches = list(self.issues_dir.glob(f"{tid}*.md"))
            if matches:
                content = matches[0].read_text(encoding="utf-8")
                content = re.sub(r"\*\*Status:\*\*.*", "**Status:** resolved", content)
                matches[0].write_text(content, encoding="utf-8")

        auto_paused, auto_payload, auto_diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=self.scratch_dir,
            auto_advance=True,
        )
        self.assertFalse(auto_paused)
        self.assertEqual(auto_payload.get("status"), "AUTO_ADVANCED")
        self.assertTrue(auto_payload.get("advance_permitted"))
        self.assertIn("[CHECK-02]", auto_diag)

        # Checkpoint 2 (Pre-PR Release Gate) pauses awaiting final operator sign-off [CHECK-02]
        cp2_paused, cp2_payload, cp2_diag = evaluate_checkpoint_2_pre_pr(
            scratch_dir=self.scratch_dir,
            pr_title="feat: implement test feature",
            operator_approved=True,
        )
        self.assertEqual(cp2_payload.get("status"), "OPERATOR_APPROVED")
        self.assertTrue(cp2_payload.get("ready_for_pr"))

        # 3. Single-step execution under --step flag [CHECK-03]
        step_cont, step_payload, step_diag = evaluate_step_execution(
            current_ticket_id="01",
            step_mode=True,
        )
        self.assertFalse(step_cont)
        self.assertTrue(step_payload.get("halt_required"))
        self.assertTrue(step_payload.get("recommend_and_stop"))
        self.assertIn("[CHECK-03]", step_diag)

    def test_e2e_01_anti_tautology_enforcement_and_scenario_traceability(self) -> None:
        """
        // Scenario: [E2E-01] Anti-Tautology enforcement and Living Spec scenario traceability in Double-Verification Gate.
        """
        self.assertIsNotNone(validate_test_scenario_tags)
        self.assertIsNotNone(reject_hallucinated_tags)

        sample_spec = (
            "# Spec: Test Architecture\n\n"
            "Domain: implement-spec\n"
            "Status: ready-for-agent\n\n"
            "## Requirements\n\n"
            "### Requirement: Core Verification\n\n"
            "#### Scenario: [CORE-01] Observable external contract\n"
            "- GIVEN a public module seam\n"
            "- WHEN invoked with parameters\n"
            "- THEN returns expected output\n"
        )

        # 1. Valid scenario tag passing verification [TAUT-01]
        valid_code = (
            "import unittest\n\n"
            "class TestSeam(unittest.TestCase):\n"
            "    def test_core_contract(self):\n"
            '        """\n'
            "        // Scenario: [CORE-01] Observable external contract\n"
            '        """\n'
            "        self.assertEqual(1 + 1, 2)\n"
        )
        res_valid = validate_test_scenario_tags(
            test_contents={"tests/test_valid.py": valid_code},
            spec_content=sample_spec,
            strict=True,
        )
        self.assertTrue(res_valid["valid"])
        self.assertIn("CORE-01", res_valid.get("matched_tags", []))

        # 2. Rejection of untagged test suites [TAUT-02]
        untagged_code = (
            "import unittest\n\n"
            "class TestSeam(unittest.TestCase):\n"
            "    def test_missing_tags(self):\n"
            "        self.assertEqual(1 + 1, 2)\n"
        )
        res_untagged = validate_test_scenario_tags(
            test_contents={"tests/test_untagged.py": untagged_code},
            spec_content=sample_spec,
            strict=True,
        )
        self.assertFalse(res_untagged["valid"])
        self.assertTrue(any("untagged" in e.lower() for e in res_untagged.get("errors", [])))

        # 3. Rejection of self-referential tautological tests [TAUT-02]
        tautology_code = (
            "import unittest\n\n"
            "class TestSeam(unittest.TestCase):\n"
            "    def test_tautology(self):\n"
            '        """\n'
            "        // Scenario: [CORE-01] Observable external contract\n"
            '        """\n'
            "        self.assertTrue(True)\n"
        )
        res_taut = validate_test_scenario_tags(
            test_contents={"tests/test_taut.py": tautology_code},
            spec_content=sample_spec,
            strict=True,
        )
        self.assertFalse(res_taut["valid"])
        self.assertTrue(any("tautology" in e.lower() for e in res_taut.get("errors", [])))

        tautology_identical = (
            "import unittest\n\n"
            "class TestSeam(unittest.TestCase):\n"
            "    def test_identical_comparison(self):\n"
            '        """\n'
            "        // Scenario: [CORE-01] Observable external contract\n"
            '        """\n'
            "        status_code = 200\n"
            "        self.assertEqual(status_code, status_code)\n"
        )
        res_taut_identical = validate_test_scenario_tags(
            test_contents={"tests/test_identical.py": tautology_identical},
            spec_content=sample_spec,
            strict=True,
        )
        self.assertFalse(res_taut_identical["valid"])
        self.assertTrue(any("identical expressions" in e.lower() for e in res_taut_identical.get("errors", [])))

        # 4. Rejection of hallucinated scenario tags not in specification AST [ERR-TAUT-01]
        hallucinated_code = (
            "import unittest\n\n"
            "class TestSeam(unittest.TestCase):\n"
            "    def test_hallucination(self):\n"
            '        """\n'
            "        // Scenario: [NONEXISTENT-99] Hallucinated scenario\n"
            '        """\n'
            "        self.assertEqual(2 * 2, 4)\n"
        )
        res_hallucinated = reject_hallucinated_tags(
            test_contents={"tests/test_hallucinated.py": hallucinated_code},
            spec_content=sample_spec,
            strict=True,
        )
        self.assertFalse(res_hallucinated["valid"])
        self.assertTrue(any("NONEXISTENT-99" in e for e in res_hallucinated.get("errors", [])))

    def test_e2e_01_circuit_breakers_and_idempotent_resumption(self) -> None:
        """
        // Scenario: [E2E-01] Multi-tier circuit breaker protocol, transient fault handling, and idempotent resumption.
        """
        self.assertIsNotNone(detect_dag_cycles)
        self.assertIsNotNone(handle_subagent_error)
        self.assertIsNotNone(evaluate_verification_circuit_breaker)
        self.assertIsNotNone(evaluate_git_collision_circuit_breaker)
        self.assertIsNotNone(evaluate_evaluation_circuit_breaker)
        self.assertIsNotNone(is_pr_generation_prohibited)
        self.assertIsNotNone(resume_guarded_pipeline)
        self.assertIsNotNone(handle_filesystem_io_error)

        # 1. Circular dependency detection halting execution with exit code 1 [ERR-DRAIN-01]
        cycle_tickets = [
            {"id": "01", "status": "ready-for-agent", "blocked_by": []},
            {"id": "02", "status": "ready-for-agent", "blocked_by": ["03"]},
            {"id": "03", "status": "ready-for-agent", "blocked_by": ["02"]},
        ]
        cycle_res = detect_dag_cycles(cycle_tickets)
        self.assertTrue(cycle_res.has_cycle)
        self.assertIn("[ERR-DRAIN-01]", cycle_res.diagnostic)

        # 2. Ephemeral subagent crash and index lock transient resilience [ERR-SWARM-01]
        crash_res = handle_subagent_error(
            git_root=self.tmp_path,
            ticket_id="01",
            stage="stage1_builder",
            error_context={"reason": "Subagent process terminated unexpectedly with SIGTERM", "retry_count": 0},
        )
        self.assertTrue(crash_res["retry_eligible"])
        self.assertIn("[ERR-SWARM-01]", crash_res["message"])

        # 3. Circuit Breaker 1: Two consecutive verification failures trips breaker [BREAKER-01]
        cb1_tripped, cb1_payload, cb1_diag = evaluate_verification_circuit_breaker(
            scratch_dir=self.scratch_dir,
            ticket_id="01",
            cycle_count=2,
            test_exit_code=1,
            compiler_exit_code=0,
            failure_output="AssertionError: Expected 200 OK, got 500 Internal Error",
        )
        self.assertTrue(cb1_tripped)
        self.assertEqual(cb1_payload.get("breaker"), 1)
        self.assertEqual(cb1_payload.get("reason"), "ESCALATION_VERIFICATION_FAILURE")
        self.assertIn("[BREAKER-01]", cb1_diag)

        # 4. Circuit Breaker 2: Git merge collision or dirty tree trips breaker [BREAKER-02]
        fake_lock = self.tmp_path / ".git" / "index.lock"
        fake_lock.parent.mkdir(parents=True, exist_ok=True)
        fake_lock.write_text("lock", encoding="utf-8")
        cb2_tripped, cb2_payload, cb2_diag = evaluate_git_collision_circuit_breaker(
            git_root=self.tmp_path,
            scratch_dir=self.scratch_dir,
            allow_dirty=False,
        )
        self.assertTrue(cb2_tripped)
        self.assertEqual(cb2_payload.get("breaker"), 2)
        self.assertIn("[BREAKER-02]", cb2_diag)
        fake_lock.unlink()

        # 5. Circuit Breaker 3: Blocking evaluation findings halts progression and bars PR [BREAKER-03]
        cb3_tripped, cb3_payload, cb3_diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=self.scratch_dir,
            phase="security-audit",
            verdict="FAIL",
            findings=[{"severity": "CRITICAL", "description": "Unauthenticated Server Action IDOR vulnerability"}],
        )
        self.assertTrue(cb3_tripped)
        self.assertEqual(cb3_payload.get("breaker"), 3)
        self.assertIn("[BREAKER-03]", cb3_diag)
        self.assertTrue(is_pr_generation_prohibited(self.scratch_dir))

        # 6. Idempotent resumption from session anchor preserving resolved ticket SHAs [EDGE-BREAKER-01]
        (self.scratch_dir / "execution-state.json").write_text(
            json.dumps({"ticketId": "01", "activeStage": "STAGE_5_COMMIT_AND_RESOLVE"}),
            encoding="utf-8",
        )
        resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="a1b2c3d4",
            tracker_dir=self.issues_dir,
            root_dir=self.tmp_path,
        )
        resume_ok, resume_session, resume_diags = resume_guarded_pipeline(
            scratch_dir=self.scratch_dir,
            allow_dirty=True,
            notes="Manual remediation applied for evaluation findings.",
        )
        self.assertTrue(resume_ok)
        self.assertFalse(resume_session.get("circuitBreaker", {}).get("tripped"))
        self.assertTrue(any("[EDGE-BREAKER-01]" in d for d in resume_diags))

        resumed_frontier = compute_sequential_frontier(self.scratch_dir)
        self.assertEqual(resumed_frontier, ["02"])

        # 7. Filesystem I/O error resilience without Brain UI fallback [ERR-LEAN-01]
        io_exc = PermissionError(13, f"Permission denied: '{self.task_graph_file}'")
        io_res = handle_filesystem_io_error(
            target_path=self.task_graph_file,
            exc=io_exc,
            ticket_id="02",
            commit_sha="cafe5678",
            feature_dir=self.scratch_dir,
            app_data_dir=self.brain_dir,
        )
        self.assertEqual(io_res.exit_code, 1)
        self.assertEqual(io_res.escalation, "ESCALATION_IO_ERROR")
        self.assertEqual(io_res.target_path, self.task_graph_file)
        self.assertIn("cafe5678", io_res.recovery_instructions)
        self.assertEqual(list(self.brain_dir.iterdir()), [])

    def test_e2e_02_mechanical_living_spec_reconciliation_preserves_all_24_scenarios(self) -> None:
        """
        // Scenario: [E2E-02] Full mechanical reconciliation of .scratch/guarded-pipeline/spec.md
        // into living specification docs/specs/implement-spec/spec.md with 100% scenario preservation.
        """
        self.assertIsNotNone(SpecReconciler)
        self.assertIsNotNone(SpecASTParser)
        self.assertIsNotNone(SpecValidator)

        delta_path = REPO_ROOT / ".scratch" / "guarded-pipeline" / "spec.md"
        living_path = REPO_ROOT / "docs" / "specs" / "implement-spec" / "spec.md"
        self.assertTrue(delta_path.is_file(), f"Delta specification must exist at {delta_path}")
        self.assertTrue(living_path.is_file(), f"Living specification must exist at {living_path}")

        reconciler = SpecReconciler()
        reconciled_text = reconciler.reconcile_files(
            delta_path=delta_path,
            target_path=living_path,
            dry_run=True,
        )
        self.assertGreater(len(reconciled_text), 0)

        parser = SpecASTParser()
        ast = parser.parse_string(reconciled_text)

        all_tags: set[str] = set()
        for r in ast.requirements + ast.added_requirements + ast.modified_requirements:
            for sc in r.scenarios:
                if sc.tag:
                    all_tags.add(sc.tag.upper())

        # Verify all 24 delta specification scenarios are 100% preserved [E2E-02]
        expected_24_scenarios = {
            "INGEST-01", "INGEST-02", "ERR-INGEST-01",
            "SWARM-01", "SWARM-02", "ERR-SWARM-01",
            "CHECK-01", "CHECK-02", "CHECK-03", "EDGE-CHECK-01", "ERR-CHECK-01",
            "DRAIN-01", "DRAIN-02", "ERR-DRAIN-01",
            "TAUT-01", "TAUT-02", "ERR-TAUT-01",
            "BREAKER-01", "BREAKER-02", "BREAKER-03", "EDGE-BREAKER-01",
            "LEAN-01", "LEAN-02", "ERR-LEAN-01",
        }
        missing_scenarios = expected_24_scenarios - all_tags
        self.assertEqual(
            missing_scenarios,
            set(),
            f"Reconciled living specification missed scenarios: {missing_scenarios}",
        )

        req_titles = [r.name.lower() for r in ast.requirements]
        self.assertFalse(any("connectrpc" in t for t in req_titles))
        self.assertFalse(any("parallel worktree fleet" in t for t in req_titles))
        self.assertFalse(any("dynamic swarm worker pool" in t for t in req_titles))

        validator = SpecValidator()
        validation_report = validator.validate_string(reconciled_text, strict=True)
        self.assertTrue(
            validation_report["valid"],
            f"Reconciled specification must pass strict validation: {validation_report.get('errors')}",
        )

        temp_living = self.tmp_path / "docs" / "specs" / "implement-spec" / "spec.md"
        temp_living.parent.mkdir(parents=True, exist_ok=True)
        temp_living.write_text(living_path.read_text(encoding="utf-8"), encoding="utf-8")
        reconciler.reconcile_files(
            delta_path=delta_path,
            target_path=temp_living,
            dry_run=False,
        )
        written_content = temp_living.read_text(encoding="utf-8")
        self.assertEqual(written_content.strip(), reconciled_text.strip())
        val_disk = validator.validate_file(temp_living, workspace_root=self.tmp_path, strict=True)
        self.assertTrue(val_disk["valid"], f"On-disk reconciled spec must pass strict validation: {val_disk.get('errors')}")

        reconciled_twice = reconciler.reconcile_strings(
            delta_path.read_text(encoding="utf-8"),
            reconciled_text,
        )
        self.assertEqual(
            reconciled_text.strip(),
            reconciled_twice.strip(),
            "Reconciliation must be strictly idempotent with zero scenario loss or section duplication",
        )

    def test_e2e_02_cli_verify_spec_reconcile_integration(self) -> None:
        """
        // Scenario: [E2E-02] CLI verification of verify-spec.sh --reconcile and --validate entrypoints.
        """
        delta_path = REPO_ROOT / ".scratch" / "guarded-pipeline" / "spec.md"
        living_path = REPO_ROOT / "docs" / "specs" / "implement-spec" / "spec.md"

        reconcile_proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "internal" / "verify_spec.py"),
                "reconcile",
                str(delta_path),
                "--dry-run",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(reconcile_proc.returncode, 0, f"Reconcile CLI failed: {reconcile_proc.stderr}")
        self.assertIn("[INGEST-01]", reconcile_proc.stdout)
        self.assertIn("[CHECK-01]", reconcile_proc.stdout)
        self.assertIn("[DRAIN-01]", reconcile_proc.stdout)
        self.assertIn("[BREAKER-01]", reconcile_proc.stdout)
        self.assertIn("[LEAN-01]", reconcile_proc.stdout)

        reconcile_flag_proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "internal" / "verify_spec.py"),
                "--reconcile",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(reconcile_flag_proc.returncode, 0, f"Reconcile flag CLI failed: {reconcile_flag_proc.stderr}")
        self.assertIn("Successfully reconciled", reconcile_flag_proc.stdout)

        validate_proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "internal" / "verify_spec.py"),
                "validate",
                str(living_path),
                "--strict",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(validate_proc.returncode, 0, f"Validate CLI failed: {validate_proc.stderr}")
        self.assertIn("Valid Specification", validate_proc.stdout)
        self.assertIn("implement-spec", validate_proc.stdout)


if __name__ == "__main__":
    unittest.main()


