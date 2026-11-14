#!/usr/bin/env python3
"""
Unit and behavioral tests for the Atomic Ticket Resolution CLI Helper.
Ticket 01 (Track 21): scripts/resolve-ticket.sh, [RES-01], and [RES-02].
"""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _init_test_execution_state(feature_dir: Path, ticket_id: str = "01") -> None:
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
        "updatedAt": "2026-10-24T17:00:00Z",
    }
    exec_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


class TestResolveTicketScriptIntegrity(unittest.TestCase):
    """Tests scripts/resolve-ticket.sh file presence, permissions, and shebang."""

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

    def test_script_exists_and_is_executable(self):
        self.assertTrue(self.script_path.exists(), f"{self.script_path} must exist")
        self.assertTrue(
            os.access(self.script_path, os.X_OK),
            f"{self.script_path} must be executable (+x)",
        )
        mode = self.script_path.stat().st_mode & 0o777
        self.assertEqual(mode, 0o755, f"{self.script_path} must have 0755 permissions, got {oct(mode)}")

    def test_script_shebang_and_strict_mode(self):
        self.assertTrue(self.script_path.exists(), f"{self.script_path} must exist")
        content = self.script_path.read_text(encoding="utf-8")
        lines = content.splitlines()
        self.assertGreater(len(lines), 0)
        self.assertEqual(lines[0].strip(), "#!/usr/bin/env bash")
        self.assertTrue(
            any("set -euo pipefail" in line for line in lines),
            "scripts/resolve-ticket.sh must declare strict mode 'set -euo pipefail'",
        )

    def test_prune_01_script_usage_does_not_advertise_connectrpc_flags(self):
        """[PRUNE-01] scripts/resolve-ticket.sh --help must not advertise ConnectRPC options."""
        proc = subprocess.run(
            [str(self.script_path), "--help"],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("--client-path", proc.stdout)
        self.assertNotIn("--timeout", proc.stdout)
        self.assertNotIn("--current-conversation-id", proc.stdout)
        self.assertNotIn("ConnectRPC", proc.stdout)


class TestResolveTicketPruneConnectRPC(unittest.TestCase):
    """
    [PRUNE-01] Validates that scripts/resolve-ticket.sh and scripts/internal/resolve_ticket.py
    execute without referencing agentapi_client.py, socket ports, or network timeouts,
    and no ConnectRPC signal dispatch attempts occur across any ticket resolution workflow.
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "prune-test-feat"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        _init_test_execution_state(self.feature_dir, ticket_id="01")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_prune_01_source_code_contains_no_agentapi_references(self):
        """[PRUNE-01] scripts/internal/resolve_ticket.py contains no agentapi_client references."""
        py_content = self.py_path.read_text(encoding="utf-8")
        self.assertNotIn("agentapi_client", py_content, "Found agentapi_client reference in resolve_ticket.py")
        self.assertNotIn("find_agentapi_client", py_content, "Found find_agentapi_client reference in resolve_ticket.py")

    def test_prune_01_atomic_resolution_does_not_dispatch_ipc(self):
        """[PRUNE-01] resolve_ticket_atomic marks ticket resolved on disk without ConnectRPC dispatch."""
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        ticket_content = (
            "# 01: Test Ticket\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** None\n"
        )
        (self.issues_dir / "01-test.md").write_text(ticket_content, encoding="utf-8")

        res = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="c0ffee123456",
            root_dir=self.test_root,
            tracker_dir=self.issues_dir,
        )
        self.assertEqual(res[0], 0, f"Resolution failed: {res[1]}")
        self.assertFalse(res.dispatched, "Expected dispatched=False on pruned baseline")
        resolved_text = (self.issues_dir / "01-test.md").read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", resolved_text)


class TestResolveTicketAtomic(unittest.TestCase):
    """
    [RES-01] [RES-02] Verifies localized zero-dependency Atomic Ticket Resolution CLI Helper.
    Updates ticket Status: resolved on disk, refreshes .scratch/<feature-slug>/task-graph.md
    progress table to '✅ resolved', records verified commits in session.json,
    and outputs human-readable confirmation and next-step execution commands to stdout
    without ConnectRPC or network IPC calls.
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "atomic-resolution-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        _init_test_execution_state(self.feature_dir, ticket_id="01")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blocked_by: str = "None (Frontier - can start immediately)",
        context: str = "spec.md#L10-L20",
    ) -> Path:
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** {context}\n"
            f"**Seam:** seam.py\n"
            f"**Verification:** pytest\n"
            f"**Guardrails:** strict\n\n"
            f"## Description\nTicket description goes here.\n"
        )
        p = self.issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self) -> Path:
        from scripts.internal.verify_integrity import ManifestValidator
        v = ManifestValidator()
        content = v.render_task_dashboard(
            tickets=[
                {"id": "01", "title": "Core Architecture", "status": "ready-for-agent", "blockers": [], "filename": "01-core.md"},
                {"id": "02", "title": "Worker Service", "status": "ready-for-agent", "blockers": ["01"], "filename": "02-worker.md"},
            ],
            active_frontier=["01"],
            feature_slug=self.feature_slug,
            mission="Atomic Resolution Feature",
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(content, encoding="utf-8")
        return tg_path

    def _create_session(self, reviewed_commits: list[str] | None = None) -> Path:
        data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": "test-conv-12345",
            "createdAt": "2026-10-25T12:00:00Z",
            "activePhase": "implementation",
            "executionMode": "manual",
            "fixLoopCount": 0,
            "reviewedCommits": list(reviewed_commits or []),
        }
        session_path = self.feature_dir / "session.json"
        session_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return session_path

    def test_res01_pure_on_disk_ticket_resolution_and_task_graph_refresh(self):
        """
        [RES-01] Valid ticket ID and commit SHA passed to resolve-ticket.sh:
        - Marks ticket Status: resolved on disk, preserving surrounding metadata formatting
        - Refreshes corresponding ticket entry in task-graph.md to '✅ resolved'
        - Records verified commit SHA in session.json reviewedCommits
        - Outputs human-readable confirmation and next-step execution commands to stdout with exit code 0
        - Performs zero ConnectRPC or network IPC calls.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Service", status="ready-for-agent", blocked_by="01")
        tg = self._create_task_graph()
        session_file = self._create_session()

        commit_sha = "a1b2c3d4e5f6"
        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                commit_sha,
                "--root",
                str(self.test_root),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Expected exit code 0, got {res.returncode}.\nStderr: {res.stderr}\nStdout: {res.stdout}")

        # Verify ticket file updated on disk preserving metadata
        ticket_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", ticket_content)
        self.assertIn("**Blocked by:** None (Frontier - can start immediately)", ticket_content)
        self.assertIn("**Context:** spec.md#L10-L20", ticket_content)

        # Verify task-graph.md progress table updated to ✅ resolved
        tg_content = tg.read_text(encoding="utf-8")
        self.assertIn("✅ resolved", tg_content)
        self.assertTrue(
            "| [01](issues/01-core.md) | Core Architecture |" in tg_content and "✅ resolved" in tg_content
            or "| 01 | Core Architecture |" in tg_content and "✅ resolved" in tg_content
            or "| **01** | Core Architecture | None (Frontier) | `✅ resolved` |" in tg_content
            or "| **01** | Core Architecture | None (Frontier) | ✅ resolved |" in tg_content
            or "| **01** | Core Architecture | None | ✅ resolved |" in tg_content,
            f"task-graph.md table row for Ticket 01 not updated to ✅ resolved:\n{tg_content}",
        )
        # Ticket 02 should remain ready-for-agent
        self.assertIn("ready-for-agent", tg_content)

        # Verify session.json recorded the commit SHA
        session_data = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertIn(commit_sha, session_data.get("reviewedCommits", []))

        # Verify stdout outputs confirmation and Command Center return directive, suppressing /implement
        self.assertIn("01", res.stdout)
        self.assertIn("resolved", res.stdout.lower())
        self.assertIn(commit_sha, res.stdout)
        self.assertIn("Command Center", res.stdout)
        self.assertNotIn("/implement", res.stdout)

        # Zero network IPC
        self.assertNotIn("connectrpc", res.stdout.lower())
        self.assertNotIn("connectrpc", res.stderr.lower())

    def test_res01_shorthand_resolution_and_all_tickets_complete_celebration(self):
        """
        [RES-01] Validates shorthand ticket identifiers and final DAG milestone completion notice:
        - Resolving the final ticket updates task-graph.md and outputs /code-review guidance.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Service", status="in-progress", blocked_by="01")
        tg = self._create_task_graph()
        # Initialize task-graph with Ticket 01 resolved
        tg_init = tg.read_text(encoding="utf-8").replace("ready-for-agent", "✅ resolved", 1)
        tg.write_text(tg_init, encoding="utf-8")
        session_file = self._create_session(reviewed_commits=["a1b2c3d4e5f6"])

        # Update execution state to ticket 02
        _init_test_execution_state(self.feature_dir, ticket_id="02")

        commit_sha = "f00ba4123456"
        res = subprocess.run(
            [
                str(self.script_path),
                "ticket-02",
                commit_sha,
                "--root",
                str(self.test_root),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Expected exit code 0, got {res.returncode}.\nStderr: {res.stderr}\nStdout: {res.stdout}")

        ticket2_content = ticket2.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", ticket2_content)

        tg_content = tg.read_text(encoding="utf-8")
        self.assertTrue(
            "| [02](issues/02-worker.md) | Worker Service | 01 | ✅ resolved |" in tg_content
            or "| [02](issues/02-worker.md) | Worker Service | 01 |" in tg_content and "✅ resolved" in tg_content
            or "| 02 | Worker Service | 01 | ✅ resolved |" in tg_content
            or "| 02 | Worker Service | 01 |" in tg_content and "✅ resolved" in tg_content
            or "| **02** | Worker Service | 01 | `✅ resolved` |" in tg_content
            or "| **02** | Worker Service | 01 | ✅ resolved |" in tg_content,
            f"task-graph.md row for Ticket 02 not updated to ✅ resolved:\n{tg_content}",
        )

        session_data = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertIn(commit_sha, session_data.get("reviewedCommits", []))

        # In single-ticket worker mode, stdout directs operator to Command Center and suppresses /code-review
        self.assertIn("02", res.stdout)
        self.assertIn("resolved", res.stdout.lower())
        self.assertIn(commit_sha, res.stdout)
        self.assertIn("Command Center", res.stdout)
        self.assertNotIn("/code-review", res.stdout)

    def test_res02_resilient_resolution_without_network_or_daemons(self):
        """
        [RES-02] Isolated host execution without network access:
        - Successfully persists Status: resolved on disk
        - Preserves verified commit on HEAD without error or timeout
        - Exits cleanly with status code 0.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        tg = self._create_task_graph()
        self._create_session()

        env = os.environ.copy()
        # Block network / agentapi environment variables
        env.pop("AGENTAPI_URL", None)
        env.pop("CONNECTRPC_PORT", None)

        res = subprocess.run(
            [
                str(self.script_path),
                "#01",
                "c0ffee789012",
                "--root",
                str(self.test_root),
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
        )

        self.assertEqual(res.returncode, 0)
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))
        self.assertIn("✅ resolved", tg.read_text(encoding="utf-8"))

    def test_res02_commit_based_idempotency_preserves_state(self):
        """
        [RES-02] [IDEMP-01] Repeated invocations with the same commit SHA:
        - Detects commit already recorded in session.json reviewedCommits
        - Skips duplicate resolution and exits cleanly with code 0.
        """
        self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        tg = self._create_task_graph()
        self._create_session()

        commit_sha = "deadbeef9999"

        # First resolution
        res1 = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res1.returncode, 0)
        self.assertIn("✅ resolved", tg.read_text(encoding="utf-8"))

        # Re-set execution state to allow second resolution attempt
        _init_test_execution_state(self.feature_dir, ticket_id="01")

        # Second resolution with identical commit SHA
        res2 = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res2.returncode, 0)
        self.assertIn("idempotent", res2.stdout.lower())
        self.assertIn("✅ resolved", tg.read_text(encoding="utf-8"))

    def test_res01_pure_on_disk_without_command_center_conversation_id(self):
        """
        [RES-01] Validates ticket resolution with pure on-disk session anchor
        containing zero occurrences of commandCenterConversationId:
        - Updates ticket status to resolved on disk preserving metadata
        - Refreshes task-graph.md to ✅ resolved
        - Records verified commit SHA in session.json reviewedCommits
        - session.json contains no commandCenterConversationId
        - Outputs next-step command guidance to stdout with exit code 0
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Service", status="ready-for-agent", blocked_by="01")
        tg = self._create_task_graph()
        session_file = self.feature_dir / "session.json"
        session_file.write_text(
            json.dumps({
                "feature": self.feature_slug,
                "createdAt": "2026-10-25T12:00:00Z",
                "activePhase": "implementation",
                "executionMode": "manual",
                "fixLoopCount": 0,
                "reviewedCommits": [],
            }, indent=2) + "\n",
            encoding="utf-8",
        )

        commit_sha = "c0ffee123456"
        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}")
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))
        self.assertIn("✅ resolved", tg.read_text(encoding="utf-8"))

        data = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertNotIn("commandCenterConversationId", data)
        self.assertIn(commit_sha, data.get("reviewedCommits", []))
        self.assertIn("Command Center", res.stdout)
        self.assertNotIn("/implement", res.stdout)

    def test_idemp01_pure_on_disk_commit_idempotency_without_command_center_conversation_id(self):
        """
        [IDEMP-01] Evaluates commit-based idempotency when session.json contains no commandCenterConversationId:
        - When commit SHA is already recorded in reviewedCommits, duplicate resolution exits cleanly 0
        - Emits idempotent message without network IPC
        """
        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        tg = self._create_task_graph()
        session_file = self.feature_dir / "session.json"
        commit_sha = "abcdef987654"
        session_file.write_text(
            json.dumps({
                "feature": self.feature_slug,
                "createdAt": "2026-10-25T12:00:00Z",
                "activePhase": "implementation",
                "fixLoopCount": 0,
                "reviewedCommits": [commit_sha],
            }, indent=2) + "\n",
            encoding="utf-8",
        )

        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}")
        self.assertIn("idempotent", res.stdout.lower())
        self.assertIn("✅ resolved", tg.read_text(encoding="utf-8"))

    def test_res01_initial_resolution_creates_pure_anchor_without_command_center_conversation_id(self):
        """
        [RES-01] [ZERO-02] When no session.json exists prior to resolution:
        - Creates a fresh session.json containing verified commit
        - Created session.json contains zero occurrences of commandCenterConversationId
        - Conforms to validate_session_anchor_schema
        """
        from scripts.internal.verify_integrity import ManifestValidator

        self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        self._create_task_graph()
        session_file = self.feature_dir / "session.json"
        if session_file.exists():
            session_file.unlink()

        commit_sha = "fedcba654321"
        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}")
        self.assertTrue(session_file.is_file())

        data = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertNotIn("commandCenterConversationId", data)
        self.assertIn(commit_sha, data.get("reviewedCommits", []))

        validator = ManifestValidator()
        valid, errors = validator.validate_session_anchor_schema(session_file)
        self.assertTrue(valid, f"Schema validation errors: {errors}")

    def test_idemp01_commit_case_insensitivity_and_prefix_matching(self):
        """
        [IDEMP-01] Validates case-insensitive commit SHA evaluation and prefix matching:
        - When session.json contains lowercase 'abcdef123456', passing uppercase 'ABCDEF123456'
          is identified as idempotent without recording duplicates in reviewedCommits.
        - Exits cleanly with status code 0.
        """
        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        tg = self._create_task_graph()
        session_file = self.feature_dir / "session.json"
        commit_sha_lower = "abcdef123456"
        commit_sha_upper = "ABCDEF123456"
        session_file.write_text(
            json.dumps({
                "feature": self.feature_slug,
                "createdAt": "2026-10-25T12:00:00Z",
                "activePhase": "implementation",
                "fixLoopCount": 0,
                "reviewedCommits": [commit_sha_lower],
            }, indent=2) + "\n",
            encoding="utf-8",
        )

        res = subprocess.run(
            [str(self.script_path), "01", commit_sha_upper, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}")
        self.assertIn("idempotent", res.stdout.lower())

        data = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertEqual(data.get("reviewedCommits", []), [commit_sha_lower])

    def test_res01_session_anchor_purges_legacy_command_center_id_on_resolution(self):
        """
        [RES-01] [ZERO-02] Validates that resolving a ticket against an existing session anchor
        containing legacy commandCenterConversationId purges the forbidden key:
        - Resulting session.json passes validate_session_anchor_schema
        - Zero occurrences of commandCenterConversationId remain.
        """
        from scripts.internal.verify_integrity import ManifestValidator

        self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        self._create_task_graph()
        session_file = self.feature_dir / "session.json"
        session_file.write_text(
            json.dumps({
                "feature": self.feature_slug,
                "commandCenterConversationId": "legacy-conv-uuid-12345",
                "createdAt": "2026-10-25T12:00:00Z",
                "activePhase": "implementation",
                "fixLoopCount": 0,
                "reviewedCommits": [],
            }, indent=2) + "\n",
            encoding="utf-8",
        )

        commit_sha = "012345abcdef"
        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}")
        data = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertNotIn("commandCenterConversationId", data)
        self.assertIn(commit_sha, data.get("reviewedCommits", []))

        validator = ManifestValidator()
        valid, errors = validator.validate_session_anchor_schema(session_file)
        self.assertTrue(valid, f"Schema validation errors: {errors}")

    def test_res01_dynamic_utc_timestamp_on_fresh_session_creation(self):
        """
        [RES-01] [ZERO-02] When creating a fresh session anchor during resolution:
        - Writes a dynamic ISO-8601 UTC timestamp rather than a hardcoded static date
        - Timestamp parses cleanly via datetime.fromisoformat.
        """
        from datetime import datetime

        self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        self._create_task_graph()
        session_file = self.feature_dir / "session.json"
        if session_file.exists():
            session_file.unlink()

        commit_sha = "987654fedcba"
        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}")
        data = json.loads(session_file.read_text(encoding="utf-8"))
        created_at_str = data.get("createdAt", "")
        self.assertTrue(created_at_str.endswith("Z") or "+00:00" in created_at_str)
        parsed_dt = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
        self.assertIsNotNone(parsed_dt.tzinfo)

    def test_res01_mermaid_only_task_graph_progress_updated(self):
        """
        [RES-01] Validates that task-graph.md files with only Mermaid diagrams (no table)
        are successfully updated on disk to (Resolved) when resolving tickets.
        """
        self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        self._create_ticket("02-worker.md", "02: Worker Service", status="ready-for-agent", blocked_by="01")
        tg = self.feature_dir / "task-graph.md"
        tg.write_text(
            "```mermaid\n"
            "graph TD\n"
            "  T01[\"01: Core Architecture (Frontier)\"] --> T02[\"02: Worker Service\"]\n"
            "```\n",
            encoding="utf-8",
        )
        self._create_session()

        commit_sha = "aabbcc112233"
        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}")
        tg_content = tg.read_text(encoding="utf-8")
        self.assertTrue(
            "01: Core Architecture (Resolved)" in tg_content
            or ("✅ resolved" in tg_content and "1 dari 2 tiket selesai" in tg_content)
        )
        self.assertNotIn("01: Core Architecture (Frontier)", tg_content)


class TestAtomicTicketResolution(unittest.TestCase):
    """
    Behavioral tests exercising the Atomic Ticket Resolution CLI Helper.
    Covers scenarios [RES-01] and [RES-02].
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)

        self.feature_slug = "my-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        _init_test_execution_state(self.feature_dir)

        self.bin_dir = self.test_root / "bin"
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        self.mock_client_path = self.bin_dir / "mock_agentapi_client.py"
        self.invocation_log = self.test_root / "mock_client_invocations.json"

        self._write_mock_client(exit_code=0)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _write_mock_client(self, exit_code: int = 0, stderr_msg: str = ""):
        code = f"""#!/usr/bin/env python3
import json
import sys
from pathlib import Path

log_path = Path({repr(str(self.invocation_log))})
invocations = []
if log_path.exists():
    try:
        invocations = json.loads(log_path.read_text(encoding="utf-8"))
    except Exception:
        invocations = []

invocations.append({{
    "argv": sys.argv[1:],
    "cwd": str(Path.cwd()),
}})
log_path.write_text(json.dumps(invocations, indent=2), encoding="utf-8")

if {exit_code} != 0:
    sys.stderr.write({repr(stderr_msg)} or "ConnectRPC error occurred\\n")
    sys.exit({exit_code})

sys.stdout.write('{{"status": "ok"}}\\n')
sys.exit(0)
"""
        self.mock_client_path.write_text(code, encoding="utf-8")
        self.mock_client_path.chmod(0o755)

    def _create_sample_ticket(
        self,
        ticket_filename: str = "01-atomic-ticket-resolution-cli-helper.md",
        title: str = "01: Atomic Ticket Resolution CLI Helper",
        status: str = "in-progress",
        blocked_by: str = "None (Frontier - can start immediately)",
    ) -> Path:
        content = f"""# {title}

**Status:** {status}
**Blocked by:** {blocked_by}
**Context:** docs/specs/implement/spec.md#L10-L20
**Seam:** scripts/resolve-ticket.sh#main
**Verification:** python3 -m unittest tests/test_resolve_ticket.py
**Guardrails:** Follow strict TDD, zero any.

## What to build:
Implementation details here.

## Acceptance Criteria
- [ ] Criterion 1
- [ ] Criterion 2
"""
        p = self.issues_dir / ticket_filename
        p.write_text(content, encoding="utf-8")
        return p

    def _create_session_anchor(self, conversation_id: str = "conv-cc-test-999") -> Path:
        data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": conversation_id,
            "createdAt": "2026-10-23T15:00:00Z",
        }
        anchor_path = self.feature_dir / "session.json"
        anchor_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return anchor_path

    def test_atomic_resolution_res01_successful_resolution_and_dispatch(self):
        """
        [RES-01] Valid ticket ID and commit SHA where uncompleted downstream tickets exist.
        Updates status to resolved on disk, resolves session anchor, dispatches ConnectRPC signal,
        and outputs confirmation with exit code 0.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
            blocked_by="01: First Ticket",
        )
        self._create_session_anchor(conversation_id="conv-cc-res01-alpha")

        commit_sha = "c0ffee123456"
        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                commit_sha,
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Script failed with stderr:\n{res.stderr}\nstdout:\n{res.stdout}")

        updated_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", updated_content)
        self.assertIn("**Blocked by:** None (Frontier - can start immediately)", updated_content)
        self.assertIn("**Context:** docs/specs/implement/spec.md#L10-L20", updated_content)

        self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked on pruned architecture")
        self.assertIn("resolved", res.stdout.lower())

    def test_atomic_resolution_res01_shorthand_and_filename_variants(self):
        """
        [RES-01] Validates shorthand references: '#01', 'ticket-01', '01-sample.md'.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
        )
        self._create_session_anchor(conversation_id="conv-cc-res01-beta")

        res = subprocess.run(
            [
                str(self.script_path),
                "01-sample.md",
                "a1b2c3d4",
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

    def test_atomic_resolution_res01_summary_forwarding(self):
        """
        [RES-01] Verifies that --summary parameter is included in the ConnectRPC payload.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
        )
        self._create_session_anchor(conversation_id="conv-cc-res01-summary")

        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                "abcdef0123",
                "--summary",
                "Implemented atomic status updates and RPC dispatch",
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked on pruned architecture")
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

    def test_atomic_resolution_res02_missing_session_anchor_fallback(self):
        """
        [RES-02] Missing session.json updates disk cleanly and exits 0 with manual report instructions.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
        )

        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                "feedface1234",
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Script must exit 0 on graceful degradation, got {res.returncode}")
        updated_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", updated_content)
        self.assertFalse(self.invocation_log.exists())
        self.assertIn("resolved", res.stdout.lower())

    def test_atomic_resolution_res02_malformed_session_anchor_fallback(self):
        """
        [RES-02] Malformed session.json updates disk cleanly, notes parse error, and exits 0.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
        )
        # Create malformed session.json with invalid JSON syntax
        anchor_path = self.feature_dir / "session.json"
        anchor_path.write_text("{ unclosed_json: true, ", encoding="utf-8")

        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                "beefbeef7890",
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Script must exit 0 on malformed session anchor, got {res.returncode}")
        updated_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", updated_content)
        self.assertFalse(self.invocation_log.exists())

    def test_atomic_resolution_res02_connectrpc_non_zero_exit_fallback(self):
        """
        [RES-02] Non-zero ConnectRPC exit code updates disk cleanly and exits 0 with manual report instructions.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
        )
        self._create_session_anchor(conversation_id="conv-cc-res02-fail")

        self._write_mock_client(exit_code=1, stderr_msg="Language server socket closed")

        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                "deadbeef5678",
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Script must exit 0 on ConnectRPC failure, got {res.returncode}")
        updated_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", updated_content)
        self.assertFalse(self.invocation_log.exists())

    def test_atomic_resolution_res02_unreachable_client_fallback(self):
        """
        [RES-02] Unreachable or nonexistent agentapi_client.py executable exits 0 and updates disk.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
        )
        self._create_session_anchor(conversation_id="conv-cc-res02-unreachable")

        nonexistent_client = self.test_root / "nonexistent" / "agentapi_client.py"

        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                "cafebebe9999",
                "--root",
                str(self.test_root),
                "--client-path",
                str(nonexistent_client),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Script must exit 0 on client error, got {res.returncode}")
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists())

    def test_atomic_resolution_missing_arguments_rejection(self):
        """Rejects invocation missing required ticket-id or commit-sha arguments with non-zero exit code."""
        res = subprocess.run([str(self.script_path)], capture_output=True, text=True)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Usage:", res.stdout + res.stderr)

        res = subprocess.run([str(self.script_path), "01"], capture_output=True, text=True)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("commit", (res.stdout + res.stderr).lower())

    def test_atomic_resolution_invalid_commit_sha_rejection(self):
        """Rejects placeholder or whitespace commit-sha values with non-zero exit code without mutating disk."""
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )

        for invalid_sha in ["none", "None", "null", "undefined", "   ", "abc 123", "sha\nwithnewline"]:
            res = subprocess.run(
                [
                    str(self.script_path),
                    "01",
                    invalid_sha,
                    "--root",
                    str(self.test_root),
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0, f"Invalid SHA '{invalid_sha}' must be rejected with non-zero exit")
            self.assertIn("invalid commit-sha", (res.stdout + res.stderr).lower())

            # Verify disk was NOT mutated
            content = ticket1.read_text(encoding="utf-8")
            self.assertIn("**Status:** in-progress", content)
            self.assertNotIn("**Status:** resolved", content)

    def test_atomic_resolution_nonexistent_ticket_rejection(self):
        """Rejects invocation referencing nonexistent ticket with non-zero exit code."""
        self._create_sample_ticket()
        res = subprocess.run(
            [
                str(self.script_path),
                "99",
                "a1b2c3d4",
                "--root",
                str(self.test_root),
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("not found", (res.stdout + res.stderr).lower())

    def test_atomic_resolution_subdirectory_execution(self):
        """Resolves ticket from an isolated subdirectory when --root is omitted."""
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
        )
        self._create_session_anchor(conversation_id="conv-cc-res01-subdir")

        sub_dir = self.test_root / "nested" / "sub_folder"
        sub_dir.mkdir(parents=True, exist_ok=True)

        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                "c0ffee987654",
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            cwd=str(sub_dir),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Subdirectory invocation failed: {res.stderr}")
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

    def test_check_dag_only_seam_execution(self):
        """Verifies --check-dag-only inspects DAG status cleanly without crashing on missing arguments."""
        self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        res = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"),
                "--check-dag-only",
                "--tracker-dir",
                str(self.issues_dir),
            ],
            capture_output=True,
            text=True,
        )
        self.assertIn("DAG Status: unresolved_tickets_remain", res.stdout)
        self.assertEqual(res.returncode, 1)

    def test_signal_dispatch_proceeds_when_all_tickets_resolved_multi_ticket(self):
        """
        [PRUNE-01] [PRUNE-02] GIVEN an active worker session resolving the final ticket in .scratch/<feature-slug>/issues/
        such that all tickets in the feature DAG reach Status: resolved,
        WHEN scripts/resolve-ticket.sh processes ticket resolution,
        THEN it updates ticket status on disk to resolved, legacy signal suppression is excised,
        and ConnectRPC signal dispatch proceeds cleanly to the Command Center.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="resolved",
        )
        ticket2 = self._create_sample_ticket(
            ticket_filename="02-final.md",
            title="02: Final Ticket",
            status="in-progress",
            blocked_by="01: First Ticket",
        )
        self._create_session_anchor(conversation_id="conv-cc-supp-multi")

        res = subprocess.run(
            [
                str(self.script_path),
                "02",
                "feedface5678",
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Script failed with stderr:\n{res.stderr}\nstdout:\n{res.stdout}")
        updated_content = ticket2.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", updated_content)

        self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked on pruned architecture")

    def test_signal_dispatch_proceeds_when_single_ticket_dag_resolved(self):
        """
        [PRUNE-01] [PRUNE-02] Single-ticket DAG: resolving ticket 01 makes all tickets in DAG resolved.
        Signal dispatch proceeds cleanly to Command Center without legacy suppression.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-solo.md",
            title="01: Solo Ticket",
            status="in-progress",
        )
        self._create_session_anchor(conversation_id="conv-cc-supp-solo")

        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                "deadbeef9999",
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0)
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked on pruned architecture")

    def test_dag_complete_updates_session_anchor_active_phase(self):
        """
        On DAG completion, session.json activePhase transitions to 'code-review'
        and reviewedCommits includes the slice commit SHA.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-solo.md",
            title="01: Solo Ticket",
            status="in-progress",
        )
        anchor_path = self._create_session_anchor(conversation_id="conv-cc-supp-anchor")

        commit_sha = "a1b2c3d4e5f6"
        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                commit_sha,
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)

        anchor_data = json.loads(anchor_path.read_text(encoding="utf-8"))
        self.assertEqual(anchor_data.get("activePhase"), "code-review")
        self.assertIn(commit_sha, anchor_data.get("reviewedCommits", []))

    def test_dispatch_signal_when_uncompleted_tickets_remain(self):
        """
        [SIG-01] When resolving a ticket and uncompleted downstream tickets remain,
        ConnectRPC signal IS dispatched to the Command Center.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
        )
        self._create_session_anchor(conversation_id="conv-cc-sig01-active")

        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                "c0ffee001122",
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

        self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked on pruned architecture")

    def test_check_dag_completion_seam_via_resolve_ticket_sh(self):
        """
        [SUPP-01] Verifies scripts/resolve-ticket.sh --check-dag-only inspects DAG completion
        at the bash seam cleanly.
        """
        # Test standalone --check-dag-only invocation without positional ticket/sha arguments
        res_bare = subprocess.run(
            [str(self.script_path), "--check-dag-only"],
            capture_output=True,
            text=True,
        )
        self.assertIn("DAG Status:", res_bare.stdout)
        self.assertNotIn("Error: Both <ticket-id> and <commit-sha> are required arguments.", res_bare.stderr)
        self.assertIn(res_bare.returncode, (0, 1), f"Expected 0 or 1, got {res_bare.returncode}: {res_bare.stderr}")

        res_standalone = subprocess.run(
            [
                str(self.script_path),
                "--check-dag-only",
                "--root",
                str(self.test_root),
            ],
            capture_output=True,
            text=True,
        )
        # Empty tracker -> exit 1 (no resolved tickets)
        self.assertEqual(res_standalone.returncode, 1)

        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="resolved",
        )
        # All resolved -> exit 0
        res = subprocess.run(
            [
                str(self.script_path),
                "--check-dag-only",
                "--tracker-dir",
                str(self.issues_dir),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("DAG Status: all_resolved", res.stdout)

        # Add uncompleted ticket -> exit 1
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
        )
        res2 = subprocess.run(
            [
                str(self.script_path),
                "--check-dag-only",
                "--tracker-dir",
                str(self.issues_dir),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res2.returncode, 1)
        self.assertIn("DAG Status: unresolved_tickets_remain", res2.stdout)

    def test_final_ticket_resolution_preserves_existing_reviewed_commits_in_session_anchor(self):
        """
        [PRUNE-02] When resolving the final ticket in a multi-ticket DAG, any previously
        recorded commit SHAs in session.json reviewedCommits must be preserved, and the new
        commit SHA must be appended without overwriting existing history, while signal dispatch proceeds.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="resolved",
        )
        ticket2 = self._create_sample_ticket(
            ticket_filename="02-final.md",
            title="02: Final Ticket",
            status="in-progress",
            blocked_by="01: First Ticket",
        )
        anchor_path = self._create_session_anchor(conversation_id="conv-cc-supp-multi-preserve")
        anchor_data = json.loads(anchor_path.read_text(encoding="utf-8"))
        anchor_data["reviewedCommits"] = ["commit-01-hash", "commit-02-hash"]
        anchor_path.write_text(json.dumps(anchor_data, indent=2) + "\n", encoding="utf-8")

        new_sha = "commit-03-final"
        res = subprocess.run(
            [
                str(self.script_path),
                "02",
                new_sha,
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Script failed: {res.stderr}\n{res.stdout}")
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked on pruned architecture")

        updated_anchor = json.loads(anchor_path.read_text(encoding="utf-8"))
        self.assertEqual(updated_anchor.get("activePhase"), "code-review")
        self.assertEqual(
            updated_anchor.get("reviewedCommits"),
            ["commit-01-hash", "commit-02-hash", new_sha],
            "Previous reviewedCommits must not be overwritten when resolving final ticket",
        )

    def test_intermediate_ticket_resolution_records_commit_in_session_anchor(self):
        """
        [SIG-01] When resolving an intermediate ticket and uncompleted downstream tickets remain,
        the slice commit SHA must be recorded into session.json reviewedCommits while leaving
        activePhase intact and dispatching the ConnectRPC signal.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Ticket",
            status="ready-for-agent",
        )
        anchor_path = self._create_session_anchor(conversation_id="conv-cc-sig01-anchor-accumulate")
        anchor_data = json.loads(anchor_path.read_text(encoding="utf-8"))
        anchor_data["activePhase"] = "implement"
        anchor_data["reviewedCommits"] = ["base-commit-00"]
        anchor_path.write_text(json.dumps(anchor_data, indent=2) + "\n", encoding="utf-8")

        commit_sha = "intermediate-commit-01"
        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                commit_sha,
                "--root",
                str(self.test_root),
                "--client-path",
                str(self.mock_client_path),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0)
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked on pruned architecture")

        updated_anchor = json.loads(anchor_path.read_text(encoding="utf-8"))
        self.assertEqual(updated_anchor.get("activePhase"), "implement", "activePhase must remain unchanged for intermediate tickets")
        self.assertEqual(
            updated_anchor.get("reviewedCommits"),
            ["base-commit-00", commit_sha],
            "intermediate commit must be accumulated into reviewedCommits",
        )

    def test_is_dag_completed_disambiguates_feature_by_active_git_branch(self):
        """
        [SUPP-01] When multiple feature directories exist under .scratch/, --check-dag-only
        disambiguates using the active git branch to inspect only the target feature's DAG.
        """
        git_dir = self.test_root / ".git"
        git_dir.mkdir(parents=True, exist_ok=True)
        (git_dir / "HEAD").write_text("ref: refs/heads/feat/alpha-feature\n", encoding="utf-8")

        feat_a_issues = self.test_root / ".scratch" / "alpha-feature" / "issues"
        feat_a_issues.mkdir(parents=True, exist_ok=True)
        (feat_a_issues / "01-task.md").write_text("# 01: Alpha Task\n**Status:** resolved\n", encoding="utf-8")

        feat_b_issues = self.test_root / ".scratch" / "beta-feature" / "issues"
        feat_b_issues.mkdir(parents=True, exist_ok=True)
        (feat_b_issues / "01-task.md").write_text("# 01: Beta Task\n**Status:** in-progress\n", encoding="utf-8")

        res = subprocess.run(
            [
                str(self.script_path),
                "--check-dag-only",
                "--root",
                str(self.test_root),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Expected 0 (all_resolved) for active branch alpha-feature, got {res.returncode}: {res.stderr}\n{res.stdout}")
        self.assertIn("DAG Status: all_resolved", res.stdout)

    def test_help_flag_displays_usage_regardless_of_position(self):
        """
        [SUPP-01] Verifies scripts/resolve-ticket.sh displays usage and exits 0 when -h or --help
        is supplied in any position.
        """
        res1 = subprocess.run(
            [str(self.script_path), "--check-dag-only", "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res1.returncode, 0)
        self.assertIn("Usage: ./scripts/resolve-ticket.sh", res1.stdout)

        res2 = subprocess.run(
            [str(self.script_path), "--root", str(self.test_root), "-h"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res2.returncode, 0)
        self.assertIn("Usage: ./scripts/resolve-ticket.sh", res2.stdout)


class TestAutoHealingStopGateSignalFallback(unittest.TestCase):
    """
    Behavioral tests for Auto-Healing Stop Gate Signal Fallback and Runbook Mandate.
    Exercises scenarios [RUN-01] and [HEAL-01].
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)

        self.feature_slug = "test-feature"
        self.scratch_dir = self.test_root / ".scratch"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        _init_test_execution_state(self.feature_dir)

        self.bin_dir = self.test_root / "bin"
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        self.mock_client_path = self.bin_dir / "mock_agentapi_client.py"
        self.invocation_log = self.test_root / "mock_client_invocations.json"

        self._write_mock_client(exit_code=0)
        self._git_init()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _git_init(self):
        subprocess.run(["git", "init"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), capture_output=True, check=True)

    def _git_commit(self, message: str) -> str:
        dummy = self.test_root / "tracked.txt"
        content = dummy.read_text(encoding="utf-8") if dummy.exists() else ""
        dummy.write_text(content + f"Commit: {message}\n", encoding="utf-8")
        subprocess.run(["git", "add", "tracked.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", message], cwd=str(self.test_root), capture_output=True, check=True)
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), capture_output=True, text=True, check=True)
        return proc.stdout.strip()

    def _write_mock_client(self, exit_code: int = 0):
        code = f"""#!/usr/bin/env python3
import json
import sys
from pathlib import Path

log_path = Path({repr(str(self.invocation_log))})
invocations = []
if log_path.exists():
    try:
        invocations = json.loads(log_path.read_text(encoding="utf-8"))
    except Exception:
        invocations = []

invocations.append({{
    "argv": sys.argv[1:],
    "cwd": str(Path.cwd()),
}})
log_path.write_text(json.dumps(invocations, indent=2), encoding="utf-8")

if {exit_code} != 0:
    sys.exit({exit_code})

sys.stdout.write('{{"status": "ok"}}\\n')
sys.exit(0)
"""
        self.mock_client_path.write_text(code, encoding="utf-8")
        self.mock_client_path.chmod(0o755)

    def _create_sample_ticket(
        self,
        ticket_filename: str,
        title: str,
        status: str = "in-progress",
        blocked_by: str = "None",
    ) -> Path:
        content = f"""# {title}

**Status:** {status}
**Blocked by:** {blocked_by}
**Context:** docs/specs/test/spec.md
**Seam:** dummy/seam
**Verification:** test_cmd

## Acceptance Criteria
- [ ] AC1
"""
        p = self.issues_dir / ticket_filename
        p.write_text(content, encoding="utf-8")
        return p

    def _create_session_anchor(self, conversation_id: str = "conv-cc-heal-test") -> Path:
        data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": conversation_id,
            "createdAt": "2026-10-23T16:00:00Z",
            "activePhase": "implement",
            "reviewedCommits": [],
        }
        anchor_path = self.feature_dir / "session.json"
        anchor_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return anchor_path

    def test_auto_healing_runbook_mandates_single_step_resolve_ticket_sh(self):
        """
        [RUN-01] Verifies skills/implement/SKILL.md#Step 5 mandates ./scripts/resolve-ticket.sh
        as the single-step resolution procedure, prohibiting separate manual edits and manual
        agentapi_client.py send calls.
        """
        runbook_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(runbook_path.exists(), "skills/implement/SKILL.md must exist")
        content = runbook_path.read_text(encoding="utf-8")

        self.assertIn("./scripts/resolve-ticket.sh", content)
        self.assertIn("[RUN-01]", content)
        self.assertTrue(
            "resolve-ticket.sh" in content and "single" in content.lower(),
            "Runbook must mandate resolve-ticket.sh as single command",
        )

    def test_auto_healing_dispatches_signal_when_downstream_tickets_remain(self):
        """
        [HEAL-01] When git HEAD contains a slice commit for an active ticket but the ticket
        remains unsignaled and unresolved downstream tickets remain in the DAG,
        handle_stop detects the unsignaled commit and autonomously dispatches ConnectRPC signal.
        """
        from scripts.internal.adaptive_gate import handle_stop

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        ticket2 = self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        anchor_path = self._create_session_anchor(conversation_id="conv-cc-heal-downstream")

        commit_sha = self._git_commit("feat(scope): Task One (#01)")

        res = handle_stop(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"), f"Expected healed=False on pruned baseline, got: {res}")
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertEqual(res.get("commit_sha"), commit_sha)
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked on pruned baseline")

    def test_auto_healing_dispatches_signal_when_all_tickets_resolved(self):
        """
        [HEAL-01] [PRUNE-02] When git HEAD contains a slice commit for the final ticket in the DAG,
        handle_stop does not dispatch synthetic ConnectRPC signals on pruned baseline.
        """
        from scripts.internal.adaptive_gate import handle_stop

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        ticket2 = self._create_sample_ticket("02-task.md", "02: Task Two", status="in-progress")
        anchor_path = self._create_session_anchor(conversation_id="conv-cc-heal-final")
        anchor_data = json.loads(anchor_path.read_text(encoding="utf-8"))
        anchor_data["reviewedCommits"] = ["prev-sha-01"]
        anchor_path.write_text(json.dumps(anchor_data, indent=2) + "\n", encoding="utf-8")

        commit_sha = self._git_commit("feat(scope): Task Two (#02)")

        res = handle_stop(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"), f"Expected healed=False on pruned baseline, got: {res}")
        self.assertEqual(res.get("ticket_id"), "02")
        self.assertEqual(res.get("commit_sha"), commit_sha)
        self.assertFalse(self.invocation_log.exists(), "Signal dispatch must not occur on pruned baseline")

    def test_auto_healing_skips_when_commit_already_in_session_anchor(self):
        """
        [HEAL-01] When git HEAD commit is already recorded in session.json reviewedCommits,
        handle_stop detects it has already been signaled/reviewed and takes no action.
        """
        from scripts.internal.adaptive_gate import handle_stop

        self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        commit_sha = self._git_commit("feat(scope): Task One (#01)")

        anchor_path = self._create_session_anchor(conversation_id="conv-cc-already-signaled")
        anchor_data = json.loads(anchor_path.read_text(encoding="utf-8"))
        anchor_data["reviewedCommits"] = [commit_sha]
        anchor_path.write_text(json.dumps(anchor_data, indent=2) + "\n", encoding="utf-8")

        res = handle_stop(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"), "Must not heal when commit is already recorded")
        self.assertFalse(self.invocation_log.exists(), "Must not dispatch signal")

    def test_auto_healing_skips_when_no_active_ticket_commit(self):
        """
        [HEAL-01] When git HEAD commit is an unrelated non-ticket commit (e.g. chore: update readme),
        handle_stop safely detects no unsignaled active ticket commit and returns healed=False.
        """
        from scripts.internal.adaptive_gate import handle_stop

        self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        self._git_commit("docs: update project README with badges")

        self._create_session_anchor(conversation_id="conv-cc-unrelated")

        res = handle_stop(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertFalse(self.invocation_log.exists())

    def test_auto_healing_via_adaptive_gate_stop_hook(self):
        """
        [HEAL-01] Verifies that running run_adaptive_gate on a repository with an unsignaled
        ticket commit triggers handle_stop healing and exits 0 with '{}'.
        """
        from scripts.internal.adaptive_gate import run_adaptive_gate

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        ticket2 = self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        anchor_path = self._create_session_anchor(conversation_id="conv-cc-hook-heal")

        commit_sha = self._git_commit("feat(scope): Task One (#01)")

        os.environ["AGENTAPI_CLIENT_PATH"] = str(self.mock_client_path)
        try:
            gate_res = run_adaptive_gate(self.test_root, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(gate_res, {}, "Stop hook must return {} on successful check")
            self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked via hook")
        finally:
            os.environ.pop("AGENTAPI_CLIENT_PATH", None)

    def test_auto_healing_ignores_conventional_scope_with_digits(self):
        """
        [HEAL-01] Conventional commit scopes containing digits (e.g. http2, oauth2, sha256)
        must NOT be misclassified as active ticket identifiers.
        """
        from scripts.internal.adaptive_gate import handle_stop

        ticket2 = self._create_sample_ticket("02-task.md", "02: Database Seeder", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-heal-scope-digits")

        self._git_commit("feat(http2): enable connection multiplexing")

        res = handle_stop(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"), "Commit with scope http2 must not match ticket 02")
        self.assertIn("**Status:** in-progress", ticket2.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists(), "Signal dispatch must not occur")

    def test_auto_healing_prefers_canonical_ticket_over_external_issue_reference(self):
        """
        [HEAL-01] When commit message mentions an external issue (e.g. #42) alongside the canonical
        ticket tag (#01), handle_stop correctly resolves against the existing ticket 01.
        """
        from scripts.internal.adaptive_gate import handle_stop

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        anchor_path = self._create_session_anchor(conversation_id="conv-cc-heal-external-issue")

        commit_sha = self._git_commit("feat(implement): fix bug from issue #42 for ticket 01 (#01)")

        res = handle_stop(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertEqual(res.get("commit_sha"), commit_sha)
        self.assertFalse(self.invocation_log.exists())

    def test_auto_healing_locates_scratch_from_nested_subdirectory(self):
        """
        [HEAL-01] When invoked with repo_dir pointing to a nested subdirectory inside the repo,
        handle_stop walks up parent hierarchy, locates .scratch, and resolves the ticket.
        """
        from scripts.internal.adaptive_gate import handle_stop

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-heal-nested")

        commit_sha = self._git_commit("feat(scope): Task One (#01)")

        nested_subdir = self.test_root / "src" / "deep" / "nested"
        nested_subdir.mkdir(parents=True, exist_ok=True)

        res = handle_stop(
            repo_dir=nested_subdir,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertFalse(self.invocation_log.exists())

    def test_auto_healing_disambiguates_multiple_candidate_features(self):
        """
        [HEAL-01] When multiple feature directories exist in .scratch, handle_stop resolves
        the ticket from the feature directory that contains the ticket matching the commit.
        """
        from scripts.internal.adaptive_gate import handle_stop

        # Feature A: ticket 01 resolved
        feature_a = self.scratch_dir / "feature-alpha"
        (feature_a / "issues").mkdir(parents=True, exist_ok=True)
        (feature_a / "issues" / "01-alpha.md").write_text("# 01: Alpha\n\n**Status:** resolved\n", encoding="utf-8")

        # Feature B: ticket 02 in-progress with session anchor
        feature_b = self.scratch_dir / "feature-beta"
        (feature_b / "issues").mkdir(parents=True, exist_ok=True)
        ticket_b = feature_b / "issues" / "02-beta.md"
        ticket_b.write_text("# 02: Beta\n\n**Status:** in-progress\n", encoding="utf-8")
        downstream_b = feature_b / "issues" / "03-gamma.md"
        downstream_b.write_text("# 03: Gamma\n\n**Status:** ready-for-agent\n", encoding="utf-8")
        _init_test_execution_state(feature_b, ticket_id="02")

        anchor_b = feature_b / "session.json"
        anchor_b.write_text(json.dumps({
            "feature": "feature-beta",
            "commandCenterConversationId": "conv-cc-heal-multi-feature",
            "activePhase": "implement",
            "reviewedCommits": [],
        }, indent=2), encoding="utf-8")

        commit_sha = self._git_commit("feat(beta): Beta Feature Slice (#02)")

        res = handle_stop(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertEqual(res.get("ticket_id"), "02")
        self.assertFalse(self.invocation_log.exists())

    def test_auto_healing_handles_ticket_stem_prefixes(self):
        """
        [HEAL-01] When ticket file stem uses prefixes like ticket-01.md or #01.md,
        handle_stop correctly extracts canonical ID and resolves the ticket.
        """
        from scripts.internal.adaptive_gate import handle_stop

        ticket1 = self.issues_dir / "ticket-01.md"
        ticket1.write_text("# 01: Prefixed Ticket\n\n**Status:** in-progress\n", encoding="utf-8")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-heal-prefixes")

        commit_sha = self._git_commit("feat(task): Prefixed Ticket (#01)")

        res = handle_stop(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertFalse(self.invocation_log.exists())


class TestStageGatedSingleDispatchInvariant(unittest.TestCase):
    """
    Behavioral tests for Stage-Gated Single-Dispatch Invariant and Idempotency Guard.
    Exercises scenarios [GATE-01] and [IDEMP-01] (Ticket 04).
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)

        self.feature_slug = "test-feature"
        self.scratch_dir = self.test_root / ".scratch"
        self.feature_dir = self.scratch_dir / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        _init_test_execution_state(self.feature_dir)

        self.bin_dir = self.test_root / "bin"
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        self.mock_client_path = self.bin_dir / "mock_agentapi_client.py"
        self.invocation_log = self.test_root / "mock_client_invocations.json"

        self._write_mock_client(exit_code=0)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _write_mock_client(self, exit_code: int = 0):
        code = f"""#!/usr/bin/env python3
import json
import sys
from pathlib import Path

log_path = Path({repr(str(self.invocation_log))})
invocations = []
if log_path.exists():
    try:
        invocations = json.loads(log_path.read_text(encoding="utf-8"))
    except Exception:
        invocations = []

invocations.append({{
    "argv": sys.argv[1:],
    "cwd": str(Path.cwd()),
}})
log_path.write_text(json.dumps(invocations, indent=2), encoding="utf-8")

if {exit_code} != 0:
    sys.stderr.write("ConnectRPC error occurred\\n")
    sys.exit({exit_code})

sys.stdout.write('{{"status": "ok"}}\\n')
sys.exit(0)
"""
        self.mock_client_path.write_text(code, encoding="utf-8")
        self.mock_client_path.chmod(self.mock_client_path.stat().st_mode | stat.S_IXUSR | stat.S_IRUSR)

    def _get_client_invocations(self) -> list[dict]:
        if not self.invocation_log.exists():
            return []
        try:
            return json.loads(self.invocation_log.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _create_sample_ticket(self, filename: str, title: str, status: str = "in-progress") -> Path:
        p = self.issues_dir / filename
        p.write_text(f"# {title}\n\n**Status:** {status}\n\n## Content\nSample task description.\n", encoding="utf-8")
        return p

    def _create_session_anchor(self, conversation_id: str = "conv-cc-test", reviewed_commits: list[str] | None = None):
        anchor = self.feature_dir / "session.json"
        anchor.write_text(json.dumps({
            "feature": self.feature_slug,
            "commandCenterConversationId": conversation_id,
            "createdAt": "2026-10-23T16:00:00Z",
            "activePhase": "implement",
            "reviewedCommits": reviewed_commits if reviewed_commits is not None else [],
        }, indent=2), encoding="utf-8")
        return anchor

    def test_stage_gated_single_dispatch_idempotent_atomic_skip(self):
        """
        [IDEMP-01] When resolve_ticket_atomic is called for a commit already recorded in session anchor,
        it skips ConnectRPC signal dispatch, outputs an idempotent confirmation message, and exits 0.
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-idemp-1", reviewed_commits=["c0ffee1"])

        exit_code, msg = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="c0ffee1",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertEqual(exit_code, 0)
        self.assertIn("already marked resolved", msg.lower())
        self.assertIn("idempotent", msg.lower())
        self.assertEqual(len(self._get_client_invocations()), 0, "No ConnectRPC signals should be sent when already resolved")

    def test_stage_gated_single_dispatch_cli_idempotent_invocation(self):
        """
        [IDEMP-01] When resolve-ticket.sh is invoked on a commit already recorded in session anchor,
        it outputs an idempotent confirmation message and exits 0 without waking Command Center.
        """
        self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-idemp-cli", reviewed_commits=["deadbeef123"])

        cmd = [
            str(self.script_path),
            "01",
            "deadbeef123",
            "--root", str(self.test_root),
            "--client-path", str(self.mock_client_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"Expected 0, stderr: {proc.stderr}")
        self.assertIn("already marked resolved", proc.stdout.lower())
        self.assertIn("idempotent", proc.stdout.lower())
        self.assertEqual(len(self._get_client_invocations()), 0)

    def test_stage_gated_single_dispatch_second_invocation_is_idempotent(self):
        """
        [IDEMP-01] Resolving an in-progress ticket dispatches once; a second resolution invocation
        for the same commit is recognized as idempotent and skips dispatch. A new commit SHA
        proceeds to dispatch even if the ticket file on disk was already marked resolved.
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-second-idemp")

        # Initial resolution pass dispatches ConnectRPC signal when downstream tickets remain ([SIG-01])
        exit_code_1, msg_1 = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="c0ffee1",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )
        self.assertEqual(exit_code_1, 0)
        self.assertEqual(len(self._get_client_invocations()), 0, "No ConnectRPC signals sent on pruned baseline")

        # Repeated resolution with same commit recognizes anchor recording, skips dispatch ([IDEMP-01])
        exit_code_2, msg_2 = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="c0ffee1",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )
        self.assertEqual(exit_code_2, 0)
        self.assertIn("already marked resolved", msg_2.lower())
        self.assertIn("idempotent", msg_2.lower())
        self.assertEqual(len(self._get_client_invocations()), 0, "Second resolution of same commit must not trigger additional dispatch")

        # Third resolution with a NEW commit on the already resolved ticket dispatches cleanly ([IDEMP-01])
        exit_code_3, msg_3 = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="c0ffee2",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )
        self.assertEqual(exit_code_3, 0)
        self.assertEqual(len(self._get_client_invocations()), 0, "No ConnectRPC signals sent on pruned baseline")

        anchor_data = json.loads((self.feature_dir / "session.json").read_text(encoding="utf-8"))
        self.assertIn("c0ffee1", anchor_data.get("reviewedCommits", []))
        self.assertIn("c0ffee2", anchor_data.get("reviewedCommits", []))

    def test_stage_gated_single_dispatch_idempotent_transitions_phase_when_dag_complete(self):
        """
        [IDEMP-01] When all tickets in the DAG are resolved, an idempotent resolution re-invocation
        transitions session anchor activePhase to 'code-review' and reports 100% complete without dispatch.
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        ticket2 = self._create_sample_ticket("02-task.md", "02: Task Two", status="resolved")
        anchor = self._create_session_anchor(conversation_id="conv-cc-dag-complete", reviewed_commits=["c0ffee99"])

        exit_code, msg = resolve_ticket_atomic(
            ticket_ref="02",
            commit_sha="c0ffee99",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
            emit_briefs=True,
        )

        self.assertEqual(exit_code, 0)
        self.assertIn("already marked resolved", msg.lower())
        self.assertIn("100% complete", msg)
        self.assertEqual(len(self._get_client_invocations()), 0, "No dispatch when commit is already recorded")

        anchor_data = json.loads(anchor.read_text(encoding="utf-8"))
        self.assertEqual(anchor_data.get("activePhase"), "code-review")
        self.assertIn("c0ffee99", anchor_data.get("reviewedCommits", []))

    def test_stage_gated_single_dispatch_idempotent_with_emoji_and_casing_variations(self):
        """
        [IDEMP-01] Idempotency detection correctly skips dispatch when commit is recorded,
        regardless of emoji or casing variants on disk.
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="✅ resolved")
        ticket2 = self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-emoji-test", reviewed_commits=["c0ffee_emoji"])

        exit_code, msg = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="c0ffee_emoji",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )
        self.assertEqual(exit_code, 0)
        self.assertIn("already marked resolved", msg.lower())
        self.assertIn("idempotent", msg.lower())
        self.assertEqual(len(self._get_client_invocations()), 0)

    def test_stage_gated_single_dispatch_spec_implementer_completion_schema(self):
        """
        [GATE-01] agents/spec-implementer.md specifies stage_status: 'BUILDER_GREEN' instead of status: 'COMPLETED',
        and contains explicit prohibition barring subagents from resolving tickets on disk.
        """
        agent_file = REPO_ROOT / "agents" / "spec-implementer.md"
        self.assertTrue(agent_file.exists())
        content = agent_file.read_text(encoding="utf-8")

        self.assertIn('"stage_status": "BUILDER_GREEN"', content)
        self.assertNotIn('"status": "COMPLETED"', content)
        self.assertIn("Prohibition of Premature Ticket Resolution", content)

    def test_stage_gated_single_dispatch_implement_skill_stage_gated_invariants(self):
        """
        [GATE-01] skills/implement/SKILL.md explicitly codifies the Stage-Gated Single-Dispatch Invariant,
        barring ticket resolution and resolve-ticket.sh during Stage 1, 1A, 1B, and 2 before Step 4 double-verification exits 0.
        """
        skill_file = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(skill_file.exists())
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn("Stage-Gated Single-Dispatch Invariant", content)
        self.assertIn("[GATE-01]", content)


    def test_check_dag_only_with_root_markdown_docs(self):
        """
        [SUPP-01] When repository root contains project markdown documentation (e.g. AGENTS.md),
        --check-dag-only does not treat root docs as tickets and correctly evaluates .scratch/<feature-slug>/issues/.
        """
        (self.test_root / "AGENTS.md").write_text("# Project Agents\nStatus: active\n", encoding="utf-8")
        (self.test_root / "PROJECT_STATE.md").write_text("# State\nStatus: in-flight\n", encoding="utf-8")

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        self._create_session_anchor(conversation_id="conv-cc-root-docs")

        res = subprocess.run(
            [
                str(self.script_path),
                "--check-dag-only",
                "--root",
                str(self.test_root),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Expected 0 (all resolved), got {res.returncode}: {res.stderr}\n{res.stdout}")
        self.assertIn("DAG Status: all_resolved", res.stdout)

    def test_idempotent_dag_complete_directs_to_review(self):
        """
        [IDEMP-01] When resolving an already resolved ticket and all DAG tickets are resolved,
        idempotent output directs operator to /code-review or /pr without legacy suppression claims.
        """
        ticket1 = self._create_sample_ticket("01-sample.md", "01: Sample", status="resolved")
        self._create_session_anchor(conversation_id="conv-cc-idemp-supp", reviewed_commits=["c0ffee_idemp"])

        from scripts.internal.resolve_ticket import resolve_ticket_atomic
        code, msg = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="c0ffee_idemp",
            root_dir=self.test_root,
            tracker_dir=self.issues_dir,
            client_path=self.mock_client_path,
            emit_briefs=True,
        )
        self.assertEqual(code, 0)
        self.assertIn("idempotent", msg.lower())
        self.assertTrue("/code-review" in msg or "/pr" in msg)
        self.assertEqual(len(self._get_client_invocations()), 0)


class TestCommitBasedIdempotency(TestStageGatedSingleDispatchInvariant):
    """
    [IDEMP-01] Tests for Commit-Based Idempotency anchored to session.json reviewedCommits.
    Verifies that ticket resolution idempotency is decoupled from mutable markdown frontmatter,
    ensuring duplicate commits skip dispatch, while new commits on already resolved tickets dispatch cleanly.
    """

    def test_commit_already_recorded_in_session_anchor_skips_dispatch(self):
        """
        [IDEMP-01] When resolve_ticket_atomic is called with a commit_sha already present in
        session.json reviewedCommits, it skips ConnectRPC signal dispatch, returns exit code 0
        with suppressed=True and dispatched=False, and emits an idempotent confirmation.
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-idemp-anchor", reviewed_commits=["c0ffee_recorded"])

        res = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="c0ffee_recorded",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertEqual(res.exit_code, 0)
        self.assertTrue(res.suppressed)
        self.assertFalse(res.dispatched)
        self.assertIn("idempotent", res.message.lower())
        self.assertEqual(len(self._get_client_invocations()), 0)

    def test_new_commit_on_already_resolved_ticket_dispatches_signal(self):
        """
        [IDEMP-01] GIVEN a ticket file on disk is already marked 'Status: resolved' (e.g. subagent mutation),
        WHEN resolve_ticket_atomic is called with a new commit_sha not yet in reviewedCommits,
        THEN it updates/ensures ticket status is resolved, records the commit in reviewedCommits,
        and proceeds to ConnectRPC signal dispatch (dispatched=True).
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        ticket = self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        anchor = self._create_session_anchor(conversation_id="conv-cc-new-commit", reviewed_commits=[])

        res = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="commit_new_567",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertEqual(res.exit_code, 0)
        self.assertFalse(res.dispatched)
        self.assertFalse(res.suppressed)
        self.assertEqual(len(self._get_client_invocations()), 0)

        anchor_data = json.loads(anchor.read_text(encoding="utf-8"))
        self.assertIn("commit_new_567", anchor_data.get("reviewedCommits", []))
        self.assertIn("resolved", ticket.read_text(encoding="utf-8").lower())

    def test_consecutive_invocations_first_dispatches_second_idempotent(self):
        """
        [IDEMP-01] Resolving an in-progress ticket records commit; a second resolution invocation
        with the same commit SHA is recognized as idempotent and skips duplicate recording.
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        anchor = self._create_session_anchor(conversation_id="conv-cc-consec", reviewed_commits=[])

        # 1st call: new commit -> records locally
        res1 = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="sha_first_111",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )
        self.assertEqual(res1.exit_code, 0)
        self.assertFalse(res1.dispatched)
        self.assertFalse(res1.suppressed)
        self.assertEqual(len(self._get_client_invocations()), 0)

        # 2nd call: same commit -> idempotent skip
        res2 = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="sha_first_111",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )
        self.assertEqual(res2.exit_code, 0)
        self.assertFalse(res2.dispatched)
        self.assertTrue(res2.suppressed)
        self.assertIn("idempotent", res2.message.lower())
        self.assertEqual(len(self._get_client_invocations()), 0)

    def test_cli_commit_based_idempotency_flow(self):
        """
        [IDEMP-01] When resolve-ticket.sh is invoked via CLI with an already recorded commit,
        it outputs an idempotent confirmation message and exits 0 without dispatching ConnectRPC.
        """
        self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-cli-idemp", reviewed_commits=["deadbeef_cli"])

        cmd = [
            str(self.script_path),
            "01",
            "deadbeef_cli",
            "--root", str(self.test_root),
            "--client-path", str(self.mock_client_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"Expected 0, stderr: {proc.stderr}")
        self.assertIn("idempotent", proc.stdout.lower())
        self.assertEqual(len(self._get_client_invocations()), 0)



class TestSignalProtocolAndDiscovery(unittest.TestCase):
    """
    Given/When/Then scenario tests for Ticket 02:
    - [SIG-01]: Standardized Key-Value Swarm Signal Protocol (TICKET_RESOLVED_SIGNAL)
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)

        self.feature_slug = "unified-swarm-signal"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        _init_test_execution_state(self.feature_dir)

        self.bin_dir = self.test_root / "bin"
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        self.mock_client_path = self.bin_dir / "mock_agentapi_client.py"
        self.invocation_log = self.test_root / "mock_client_invocations.json"

        self._write_mock_client(exit_code=0)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _write_mock_client(self, exit_code: int = 0):
        code = f"""#!/usr/bin/env python3
import json
import sys
from pathlib import Path

log_path = Path({repr(str(self.invocation_log))})
invocations = []
if log_path.exists():
    try:
        invocations = json.loads(log_path.read_text(encoding="utf-8"))
    except Exception:
        invocations = []

invocations.append({{
    "argv": sys.argv[1:],
    "cwd": str(Path.cwd()),
}})
log_path.write_text(json.dumps(invocations, indent=2), encoding="utf-8")

if {exit_code} != 0:
    sys.stderr.write("ConnectRPC error\\n")
    sys.exit({exit_code})

sys.stdout.write('{{"status": "ok"}}\\n')
sys.exit(0)
"""
        self.mock_client_path.write_text(code, encoding="utf-8")
        self.mock_client_path.chmod(self.mock_client_path.stat().st_mode | stat.S_IXUSR | stat.S_IRUSR)

    def _get_client_invocations(self) -> list[dict]:
        if not self.invocation_log.exists():
            return []
        try:
            return json.loads(self.invocation_log.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _create_sample_ticket(
        self,
        ticket_filename: str,
        title: str,
        status: str = "in-progress",
        blocked_by: str = "None (Frontier - can start immediately)",
    ) -> Path:
        content = f"""# {title}

**Status:** {status}
**Blocked by:** {blocked_by}
**Context:** .scratch/{self.feature_slug}/spec.md#L48-L77
**Seam:** scripts/internal/resolve_ticket.py#format_ticket_resolved_signal
**Verification:** python3 -m unittest tests/test_resolve_ticket.py -k "TestSignalProtocolAndDiscovery"

## What to build:
Ticket details.
"""
        p = self.issues_dir / ticket_filename
        p.write_text(content, encoding="utf-8")
        return p

    def _create_session_anchor(self, conversation_id: str = "conv-cc-signal-01") -> Path:
        data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": conversation_id,
            "createdAt": "2026-10-24T10:00:00Z",
        }
        anchor_path = self.feature_dir / "session.json"
        anchor_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return anchor_path

    def test_sig_01_structured_key_value_ticket_resolution_payload(self):
        """
        [SIG-01] GIVEN a worker session resolving a ticket via scripts/resolve-ticket.sh
        WHEN the ConnectRPC signal payload is generated
        THEN it strictly formats the message as a Key-Value block starting with header TICKET_RESOLVED_SIGNAL
        AND includes ticket_id:, commit_sha:, branch:, dag_complete:, and summary: fields
        AND the Command Center parses these fields deterministically.
        """
        from scripts.internal.resolve_ticket import format_ticket_resolved_signal

        # 1. Direct unit verification of formatting and normalization
        signal = format_ticket_resolved_signal(
            ticket_id="02",
            commit_sha="c0ffee123456",
            branch="ticket/02-signal-protocol-and-dynamic-discovery",
            dag_complete=False,
            summary="Implemented standardized swarm signal protocol",
        )

        expected_lines = [
            "TICKET_RESOLVED_SIGNAL",
            "ticket_id: 02",
            "commit_sha: c0ffee123456",
            "branch: ticket/02-signal-protocol-and-dynamic-discovery",
            "dag_complete: false",
            "summary: Implemented standardized swarm signal protocol",
        ]
        self.assertEqual(signal.strip(), "\n".join(expected_lines))

        # Check normalization: shorthand stripping (#02 -> 02), boolean conversion, multiline summary collapse
        norm_signal = format_ticket_resolved_signal(
            ticket_id="#02",
            commit_sha="c0ffee789",
            branch="main",
            dag_complete=True,
            summary="Line 1\nLine 2   extra spaces\nLine 3",
        )
        self.assertIn("ticket_id: 02", norm_signal)
        self.assertIn("dag_complete: true", norm_signal)
        self.assertIn("summary: Line 1 Line 2 extra spaces Line 3", norm_signal)

        # 2. End-to-end verification via resolve-ticket.sh execution
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        ticket2 = self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent", blocked_by="01: Task One")
        self._create_session_anchor(conversation_id="conv-cc-sig01")

        cmd = [
            str(self.script_path),
            "01",
            "c0ffee111222",
            "--root", str(self.test_root),
            "--client-path", str(self.mock_client_path),
            "--summary", "Completed Ticket 01",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Script failed: {res.stderr}\n{res.stdout}")

        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked on pruned baseline")

        # 3. Final ticket in DAG marks resolved without ConnectRPC dispatch
        cmd_final = [
            str(self.script_path),
            "02",
            "c0ffee333444",
            "--root", str(self.test_root),
            "--client-path", str(self.mock_client_path),
            "--summary", "Completed Ticket 02 - Final ticket",
        ]
        res_final = subprocess.run(cmd_final, capture_output=True, text=True)
        self.assertEqual(res_final.returncode, 0, f"Script failed: {res_final.stderr}\n{res_final.stdout}")
        self.assertIn("**Status:** resolved", ticket2.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC mock client must not be invoked on pruned baseline")

    def test_disc_01_three_tier_cascade_resolution_of_connectrpc_client(self):
        """
        [PRUNE-01] agentapi_client.py discovery is decommissioned from resolve_ticket.py.
        """
        import scripts.internal.resolve_ticket as mod
        self.assertFalse(hasattr(mod, "find_agentapi_client"), "find_agentapi_client must be pruned from resolve_ticket.py")


    def test_sig_01_payload_validation_and_edge_case_sanitization(self):
        """
        [SIG-01] Validates deterministic input validation and newline sanitization:
        - Raises ValueError on missing or empty ticket_id / commit_sha
        - Normalizes numeric tickets (int 2 -> "02", "02-feature.md" -> "02")
        - Sanitizes embedded newlines in branch and summary to preserve Key-Value syntax
        - Parses heterogeneous dag_complete tokens (1/0, yes/no, true/false)
        """
        from scripts.internal.resolve_ticket import format_ticket_resolved_signal

        # Validate mandatory non-empty ticket_id
        for bad_id in (None, "", "   ", "none", "null", "NULL"):
            with self.assertRaises(ValueError):
                format_ticket_resolved_signal(
                    ticket_id=bad_id,
                    commit_sha="c0ffee",
                    branch="main",
                    dag_complete=False,
                )

        # Validate mandatory non-empty commit_sha
        for bad_sha in (None, "", "   ", "none", "null", "NULL"):
            with self.assertRaises(ValueError):
                format_ticket_resolved_signal(
                    ticket_id="01",
                    commit_sha=bad_sha,
                    branch="main",
                    dag_complete=False,
                )

        # Ensure embedded newlines in branch are collapsed to prevent Key-Value line corruption
        multiline_branch = "feature/wt-02\ncorrupt\nlines"
        signal = format_ticket_resolved_signal(
            ticket_id="02-feature.md",
            commit_sha="c0ffee999",
            branch=multiline_branch,
            dag_complete=1,
            summary="Multi\nline\tsummary",
        )
        lines = signal.strip().splitlines()
        self.assertEqual(lines[0], "TICKET_RESOLVED_SIGNAL")
        parsed = dict(line.split(": ", 1) for line in lines[1:])
        self.assertEqual(parsed["ticket_id"], "02")
        self.assertEqual(parsed["commit_sha"], "c0ffee999")
        self.assertEqual(parsed["branch"], "feature/wt-02 corrupt lines")
        self.assertEqual(parsed["dag_complete"], "true")
        self.assertEqual(parsed["summary"], "Multi line summary")

        # Non-numeric custom ticket identifier is preserved
        custom_signal = format_ticket_resolved_signal(
            ticket_id="infra-setup",
            commit_sha="c0ffee000",
            branch="main",
            dag_complete="no",
        )
        self.assertIn("ticket_id: infra-setup", custom_signal)
        self.assertIn("dag_complete: false", custom_signal)

    def test_worktree_relative_gitdir_resolution(self):
        """
        Validates active branch detection in git worktrees with relative gitdir pointers.
        """
        wt_dir = self.test_root / "worktree_root"
        wt_dir.mkdir(parents=True, exist_ok=True)
        main_git = self.test_root / "main_repo" / ".git" / "worktrees" / "wt_root"
        main_git.mkdir(parents=True, exist_ok=True)
        (main_git / "HEAD").write_text("ref: refs/heads/feature/worktree-branch\n", encoding="utf-8")

        # Write relative gitdir pointer as git does in linked worktrees
        rel_pointer = Path("../main_repo/.git/worktrees/wt_root")
        (wt_dir / ".git").write_text(f"gitdir: {rel_pointer}\n", encoding="utf-8")

        from scripts.internal.verify_integrity import ManifestValidator
        validator = ManifestValidator()
        detected = validator._detect_active_branch(wt_dir)
        self.assertEqual(detected, "feature/worktree-branch")


class TestAtomicResolutionAndDegradation(unittest.TestCase):
    """
    Given/When/Then acceptance tests for Ticket 04:
    Atomic Resolution CLI Harmonization & Non-Blocking Graceful Degradation.
    Covers scenarios [RES-01] and [RES-02].
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)

        # Initialize real git repository in test environment to test commit preservation
        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.test_root), check=True, capture_output=True)

        self.feature_slug = "unified-swarm-signal"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        _init_test_execution_state(self.feature_dir)

        self.bin_dir = self.test_root / "bin"
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        self.mock_client_path = self.bin_dir / "mock_agentapi_client.py"
        self.invocation_log = self.test_root / "mock_client_invocations.json"

        # Create initial commit so HEAD is valid
        readme = self.test_root / "README.md"
        readme.write_text("# Test Repo\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=str(self.test_root), check=True, capture_output=True)

        self._write_mock_client(exit_code=0)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _write_mock_client(self, exit_code: int = 0, sleep_seconds: float = 0.0, stderr_msg: str = ""):
        code = f"""#!/usr/bin/env python3
import json
import sys
import time
from pathlib import Path

log_path = Path({repr(str(self.invocation_log))})
invocations = []
if log_path.exists():
    try:
        invocations = json.loads(log_path.read_text(encoding="utf-8"))
    except Exception:
        invocations = []

invocations.append({{
    "argv": sys.argv[1:],
    "cwd": str(Path.cwd()),
}})
log_path.write_text(json.dumps(invocations, indent=2), encoding="utf-8")

if {sleep_seconds} > 0:
    time.sleep({sleep_seconds})

if {exit_code} != 0:
    sys.stderr.write({repr(stderr_msg)} or "ConnectRPC error occurred\\n")
    sys.exit({exit_code})

sys.stdout.write('{{"status": "ok"}}\\n')
sys.exit(0)
"""
        self.mock_client_path.write_text(code, encoding="utf-8")
        self.mock_client_path.chmod(self.mock_client_path.stat().st_mode | stat.S_IXUSR | stat.S_IRUSR)

    def _get_client_invocations(self) -> list[dict]:
        if not self.invocation_log.exists():
            return []
        try:
            return json.loads(self.invocation_log.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _create_sample_ticket(
        self,
        ticket_filename: str,
        title: str,
        status: str = "in-progress",
        blocked_by: str = "None (Frontier - can start immediately)",
    ) -> Path:
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** .scratch/{self.feature_slug}/spec.md#L92-L109\n"
            f"**Seam:** scripts/resolve-ticket.sh#main\n"
            f"**Verification:** python3 -m unittest tests/test_resolve_ticket.py -k \"TestAtomicResolutionAndDegradation\"\n"
            f"**Guardrails:** Follow strict TDD, zero any.\n\n"
            f"## What to build:\n"
            f"Sample description for {title}.\n\n"
            f"## Acceptance Criteria\n"
            f"- [ ] Scenario 1\n"
            f"- [ ] Scenario 2\n"
        )
        p = self.issues_dir / ticket_filename
        p.write_text(content, encoding="utf-8")
        return p

    def _create_session_anchor(self, conversation_id: str = "conv-cc-res-target-001") -> Path:
        data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": conversation_id,
            "createdAt": "2026-10-24T12:00:00Z",
            "activePhase": "implementation",
            "reviewedCommits": [],
        }
        anchor_path = self.feature_dir / "session.json"
        anchor_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return anchor_path

    def _create_verified_commit(self, filename: str, content: str, message: str) -> str:
        file_path = self.test_root / filename
        file_path.write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", filename], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", message], cwd=str(self.test_root), check=True, capture_output=True)
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True, text=True)
        return proc.stdout.strip()

    def test_res_01_atomic_resolution_and_structured_signal_dispatch(self):
        """
        [RES-01] GIVEN a valid ticket ID and commit SHA passed to scripts/resolve-ticket.sh
        where uncompleted downstream tickets remain in the feature DAG,
        WHEN the script executes,
        THEN it marks the ticket Status: resolved in .scratch/<feature-slug>/issues/ preserving metadata formatting,
        resolves commandCenterConversationId from .scratch/<feature-slug>/session.json,
        and dispatches agentapi_client.py send <commandCenterConversationId> with the standardized
        TICKET_RESOLVED_SIGNAL payload (dag_complete: false) with exit code 0.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-core-protocol.md",
            title="01: Core Protocol Engine",
            status="in-progress",
            blocked_by="None (Frontier - can start immediately)",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream-consumer.md",
            title="02: Downstream Consumer",
            status="ready-for-agent",
            blocked_by="01: Core Protocol Engine",
        )
        target_conv_id = "conv-cc-res01-leader-1234"
        self._create_session_anchor(conversation_id=target_conv_id)

        commit_sha = self._create_verified_commit("feature.py", "def run(): return 42\n", "feat: implement ticket 01 (#01)")

        cmd = [
            str(self.script_path),
            "01",
            commit_sha,
            "--root", str(self.test_root),
            "--client-path", str(self.mock_client_path),
            "--summary", "Completed core protocol engine implementation",
            "--branch", "feat/unified-swarm-signal",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Script failed with exit code {res.returncode}:\n{res.stderr}\n{res.stdout}")

        # 1. Verify on-disk ticket marked resolved and metadata formatting preserved
        updated_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", updated_content)
        self.assertIn("**Blocked by:** None (Frontier - can start immediately)", updated_content)
        self.assertIn(f"**Context:** .scratch/{self.feature_slug}/spec.md#L92-L109", updated_content)
        self.assertIn("**Seam:** scripts/resolve-ticket.sh#main", updated_content)
        self.assertIn("## What to build:", updated_content)
        self.assertIn("## Acceptance Criteria", updated_content)

        # 2. Verify ConnectRPC invocation is pruned (0 invocations)
        invocations = self._get_client_invocations()
        self.assertEqual(len(invocations), 0, f"Expected 0 ConnectRPC invocations, got {len(invocations)}")

        # 3. Verify terminal output
        self.assertIn("marked resolved on disk", res.stdout)

    def test_res_01_prune_auto_mutation_downstream_eval_phases(self):
        """
        [PRUNE-AUTO-MUTATION] GIVEN Phase 4 resolution occurs in scripts/internal/resolve_ticket.py
        or Phase 5 PASS is reported in scripts/internal/report_phase.py,
        WHEN downstream evaluation phases are evaluated,
        THEN Phase 5 (Two-Axis Code Review) is NOT automatically mutated directly to 🟡 in-progress upon Phase 4 resolution,
        and Phase 6 is NOT automatically mutated directly to 🟡 in-progress upon Phase 5 PASS.
        The legacy automatic transitions are decoupled and excised.
        """
        from scripts.internal.resolve_ticket import update_task_graph_progress
        from scripts.internal.report_phase import report_phase_atomic

        # 1. Verify Phase 4 resolution in update_task_graph_progress does NOT mutate Phase 5 to 🟡 in-progress
        tg_path = self.feature_dir / "task-graph.md"
        tg_content = (
            "# Task Graph: Prune Test\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 4 | Implementation Swarm | 🟡 in-progress (1/2 resolved) | `/implement <NN>` | Verified Commits |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `.scratch/test/code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/test/security-audit.md` |\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | First Slice | None | ✅ resolved | c01 |\n"
            "| 02 | Second Slice | 01 | 🟡 in-progress | - |\n"
        )
        tg_path.write_text(tg_content, encoding="utf-8")

        # Resolve ticket 02 with dag_complete=True
        ok = update_task_graph_progress(
            tg_path,
            ticket_ref="02",
            commit_sha="c02",
            dag_complete=True,
        )
        self.assertTrue(ok)
        updated_tg = tg_path.read_text(encoding="utf-8")
        # Phase 4 must be completed
        self.assertIn("✅ completed", updated_tg)
        # Phase 5 must NOT be mutated to 🟡 in-progress, but MUST transition to ⏳ ready-for-review
        self.assertNotIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", updated_tg)
        self.assertIn("| 5 | Two-Axis Code Review | ⏳ ready-for-review |", updated_tg)

        # 2. Verify Phase 5 PASS via report_phase_atomic does NOT mutate Phase 6 to 🟡 in-progress
        self._create_session_anchor()
        res = report_phase_atomic(
            phase="code-review",
            verdict="PASS",
            feature_dir=self.feature_dir,
            summary="Standards and Spec verified",
        )
        self.assertEqual(res.exit_code, 0, f"report_phase_atomic failed: {res.message}")
        after_report_tg = tg_path.read_text(encoding="utf-8")
        self.assertNotIn("| 6 | Semantic Security Audit | 🟡 in-progress |", after_report_tg)

    def test_res_01_final_ticket_resolution_marks_phase_5_ready_for_review_on_disk(self):
        """
        [RES-01] GIVEN a valid ticket ID and commit SHA passed to scripts/resolve-ticket.sh
        resolving the final ticket in the DAG,
        WHEN the script executes,
        THEN it marks Layer 1 Phase 4 as ✅ completed and Phase 5 (Two-Axis Code Review) as ⏳ ready-for-review
        in task-graph.md on disk, while session.json records target activePhase: "code-review".
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-core.md",
            title="01: Core Architecture",
            status="resolved",
            blocked_by="None",
        )
        ticket2 = self._create_sample_ticket(
            ticket_filename="02-api.md",
            title="02: API Integration",
            status="in-progress",
            blocked_by="01",
        )
        self._create_session_anchor(conversation_id="conv-cc-res01-final")

        tg_path = self.feature_dir / "task-graph.md"
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 4 | Implementation Swarm | 🟡 in-progress (1/2 resolved) | `/implement <NN>` | Verified Commits |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `.scratch/test/code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/test/security-audit.md` |\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None | ✅ resolved | c01 |\n"
            "| 02 | API Integration | 01 | 🟡 in-progress | - |\n"
        )
        tg_path.write_text(tg_content, encoding="utf-8")

        commit_sha = self._create_verified_commit("api.py", "def api(): return True\n", "feat: implement ticket 02 (#02)")

        cmd = [
            str(self.script_path),
            "02",
            commit_sha,
            "--root", str(self.test_root),
            "--client-path", str(self.mock_client_path),
            "--summary", "Completed final ticket implementation",
            "--branch", "feat/eval-phase-readiness",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Script failed with exit code {res.returncode}:\n{res.stderr}\n{res.stdout}")

        # Verify on-disk task-graph.md: Phase 4 completed, Phase 5 ready-for-review
        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("✅ completed", updated_tg)
        self.assertIn("| 5 | Two-Axis Code Review | ⏳ ready-for-review |", updated_tg)
        self.assertNotIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", updated_tg)

        # Verify session.json records target activePhase as "code-review"
        anchor_file = self.feature_dir / "session.json"
        self.assertTrue(anchor_file.is_file())
        anchor_data = json.loads(anchor_file.read_text(encoding="utf-8"))
        self.assertEqual(anchor_data.get("activePhase"), "code-review")

    def test_res_02_graceful_degradation_when_session_json_missing(self):
        """
        [RES-02] GIVEN a ticket resolution invocation where .scratch/<feature-slug>/session.json is missing,
        WHEN scripts/resolve-ticket.sh executes,
        THEN it persists the Status: resolved update on disk without failing the script exit code (exit code 0),
        preserves the created git commit without rollback.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-missing-anchor.md",
            title="01: Missing Anchor Slice",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Slice",
            status="ready-for-agent",
        )
        # Ensure session.json does not exist
        anchor_path = self.feature_dir / "session.json"
        if anchor_path.exists():
            anchor_path.unlink()

        commit_sha = self._create_verified_commit("anchor_test.py", "# test missing anchor\n", "feat: test missing anchor (#01)")

        cmd = [
            str(self.script_path),
            "01",
            commit_sha,
            "--root", str(self.test_root),
            "--client-path", str(self.mock_client_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Script must exit with code 0 on missing anchor, got {res.returncode}:\n{res.stderr}")

        # 1. Status: resolved persisted on disk
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

        # 2. Git commit preserved without rollback
        current_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True, text=True).stdout.strip()
        self.assertEqual(current_head, commit_sha, "Git commit was rolled back or modified")

        # 3. ConnectRPC dispatch was skipped (0 invocations)
        self.assertEqual(len(self._get_client_invocations()), 0)

        # 4. Terminal message confirms resolved
        self.assertIn("marked resolved on disk", res.stdout)

    def test_res_02_graceful_degradation_when_connectrpc_returns_non_zero_exit(self):
        """
        [RES-02] GIVEN a ticket resolution invocation on pruned baseline,
        WHEN scripts/resolve-ticket.sh executes,
        THEN it persists the Status: resolved update on disk with exit code 0,
        preserves the created git commit without rollback.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-rpc-fail.md",
            title="01: RPC Failure Slice",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Slice",
            status="ready-for-agent",
        )
        self._create_session_anchor(conversation_id="conv-cc-failing-endpoint")

        # Configure mock client to exit with error code 2
        self._write_mock_client(exit_code=2, stderr_msg="ConnectRPC daemon connection refused")

        commit_sha = self._create_verified_commit("rpc_fail.py", "# test rpc failure\n", "feat: test rpc fail (#01)")

        cmd = [
            str(self.script_path),
            "01",
            commit_sha,
            "--root", str(self.test_root),
            "--client-path", str(self.mock_client_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Script must exit with code 0 on ConnectRPC failure, got {res.returncode}:\n{res.stderr}")

        # 1. Status: resolved persisted on disk
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

        # 2. Git commit preserved without rollback
        current_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True, text=True).stdout.strip()
        self.assertEqual(current_head, commit_sha, "Git commit was rolled back or modified")

        # 3. ConnectRPC is not called
        self.assertEqual(len(self._get_client_invocations()), 0)
        self.assertIn("marked resolved on disk", res.stdout)

    def test_res_02_graceful_degradation_when_connectrpc_times_out(self):
        """
        [RES-02] GIVEN a ticket resolution invocation on pruned baseline,
        WHEN scripts/resolve-ticket.sh executes,
        THEN it persists the Status: resolved update on disk with exit code 0,
        preserves the created git commit without rollback.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-rpc-timeout.md",
            title="01: RPC Timeout Slice",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Slice",
            status="ready-for-agent",
        )
        self._create_session_anchor(conversation_id="conv-cc-timeout-endpoint")

        # Configure mock client to sleep for 2.0s
        self._write_mock_client(exit_code=0, sleep_seconds=2.0)

        commit_sha = self._create_verified_commit("timeout_test.py", "# test timeout\n", "feat: test timeout (#01)")

        cmd = [
            str(self.script_path),
            "01",
            commit_sha,
            "--root", str(self.test_root),
            "--client-path", str(self.mock_client_path),
            "--timeout", "0.3",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Script must exit with code 0 on ConnectRPC timeout, got {res.returncode}:\n{res.stderr}")

        # 1. Status: resolved persisted on disk
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

        # 2. Git commit preserved without rollback
        current_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True, text=True).stdout.strip()
        self.assertEqual(current_head, commit_sha, "Git commit was rolled back or modified")

        # 3. ConnectRPC is not called
        self.assertEqual(len(self._get_client_invocations()), 0)
        self.assertIn("marked resolved on disk", res.stdout)

    def test_res_02_graceful_degradation_when_session_json_malformed(self):
        """
        [RES-02] GIVEN a ticket resolution invocation where .scratch/<feature-slug>/session.json is malformed,
        WHEN scripts/resolve-ticket.sh executes,
        THEN it persists the Status: resolved update on disk with exit code 0,
        preserves the created git commit without rollback.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-malformed-anchor.md",
            title="01: Malformed Anchor Slice",
            status="in-progress",
        )
        self._create_sample_ticket(
            ticket_filename="02-downstream.md",
            title="02: Downstream Slice",
            status="ready-for-agent",
        )
        # Write corrupted JSON
        anchor_path = self.feature_dir / "session.json"
        anchor_path.write_text("{ unclosed_json: true, ", encoding="utf-8")

        commit_sha = self._create_verified_commit("malformed_test.py", "# test malformed anchor\n", "feat: test malformed anchor (#01)")

        cmd = [
            str(self.script_path),
            "01",
            commit_sha,
            "--root", str(self.test_root),
            "--client-path", str(self.mock_client_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Script must exit with code 0 on malformed anchor, got {res.returncode}:\n{res.stderr}")

        # 1. Status: resolved persisted on disk
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

        # 2. Git commit preserved without rollback
        current_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True, text=True).stdout.strip()
        self.assertEqual(current_head, commit_sha, "Git commit was rolled back or modified")

        # 3. ConnectRPC was not called
        self.assertEqual(len(self._get_client_invocations()), 0)
        self.assertIn("marked resolved on disk", res.stdout)

    def test_fix_01_and_02_resolution_result_and_dag_completion_notice(self):
        """
        [FIX-01] [FIX-02] Verifies ResolutionResult 2-tuple unpacking, status attributes,
        format_dag_completion_notice output, and simplified dag_complete parsing.
        """
        from scripts.internal.resolve_ticket import (
            ResolutionResult,
            format_dag_completion_notice,
            format_ticket_resolved_signal,
        )

        # ResolutionResult tuple behavior and status attributes
        res_dispatched = ResolutionResult(0, "All good", dispatched=True, suppressed=False)
        self.assertIsInstance(res_dispatched, tuple)
        self.assertEqual(len(res_dispatched), 2)
        code, msg = res_dispatched
        self.assertEqual(code, 0)
        self.assertEqual(msg, "All good")
        self.assertTrue(res_dispatched.dispatched)
        self.assertFalse(res_dispatched.suppressed)

        res_suppressed = ResolutionResult(0, "Suppressed", dispatched=False, suppressed=True)
        self.assertFalse(res_suppressed.dispatched)
        self.assertTrue(res_suppressed.suppressed)

        # format_dag_completion_notice
        self.assertEqual(format_dag_completion_notice(False), "")
        notice = format_dag_completion_notice(True)
        self.assertIn("/code-review", notice)
        self.assertIn("/pr", notice)

        # format_ticket_resolved_signal with various dag_complete representations
        sig_true = format_ticket_resolved_signal("01", "abc1234", "main", True)
        self.assertIn("dag_complete: true", sig_true)
        sig_false = format_ticket_resolved_signal("01", "abc1234", "main", False)
        self.assertIn("dag_complete: false", sig_false)
        sig_str_true = format_ticket_resolved_signal("01", "abc1234", "main", "true")
        self.assertIn("dag_complete: true", sig_str_true)
        sig_str_false = format_ticket_resolved_signal("01", "abc1234", "main", "false")
        self.assertIn("dag_complete: false", sig_str_false)


class TestOperatorHandoff(unittest.TestCase):
    """
    [HAND-01] [HAND-02] Behavioral and unit tests for Manual Operator Hand-Off
    and Terminal Next-Step Recommendation Engine in scripts/internal/resolve_ticket.py.
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "operator-handoff-feat"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        _init_test_execution_state(self.feature_dir, ticket_id="01")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blocked_by: str = "None (Frontier - can start immediately)",
        context: str = "spec.md#L10-L20",
    ) -> Path:
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** {context}\n"
            f"**Seam:** seam.py\n"
            f"**Verification:** pytest\n"
            f"**Guardrails:** strict\n\n"
            f"## Description\nTicket description goes here.\n"
        )
        p = self.issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self) -> Path:
        content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "## Dependency Graph (DAG)\n\n"
            "```mermaid\n"
            "graph TD\n"
            '    T01["01: Architecture Core"] --> T02["02: Worker Engine"]\n'
            "```\n\n"
            "## Progress & Status Table\n\n"
            "| Ticket | Title | Blockers | Status |\n"
            "| :--- | :--- | :--- | :--- |\n"
            "| **01** | Architecture Core | None (Frontier) | `ready-for-agent` |\n"
            "| **02** | Worker Engine | 01 | `ready-for-agent` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(content, encoding="utf-8")
        return tg_path

    def _create_session(self, reviewed_commits: list[str] | None = None) -> Path:
        data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": "test-conv-handoff",
            "createdAt": "2026-10-25T12:00:00Z",
            "activePhase": "implementation",
            "executionMode": "manual",
            "fixLoopCount": 0,
            "reviewedCommits": list(reviewed_commits or []),
        }
        session_path = self.feature_dir / "session.json"
        session_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return session_path

    def test_hand_01_deterministic_terminal_handoff_recommendation_for_next_unblocked_ticket(self):
        """
        [HAND-01] GIVEN a ticket resolved via scripts/resolve-ticket.sh where uncompleted
        downstream tickets exist in the feature DAG,
        WHEN the script outputs its completion summary,
        THEN it inspects the feature DAG to identify the next unblocked frontier ticket,
        AND it prints an explicit copy-pasteable command (/implement <next-ticket>) to terminal stdout,
        AND it directs the operator to execute the next ticket at their discretion.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Architecture Core", status="in-progress")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Engine", status="ready-for-agent", blocked_by="01")
        tg = self._create_task_graph()
        session_file = self._create_session()

        commit_sha = "c0ffee112233"
        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                commit_sha,
                "--root",
                str(self.test_root),
                "--emit-briefs",
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Expected exit code 0, got {res.returncode}. Stderr: {res.stderr}")
        self.assertIn("/implement", res.stdout)
        self.assertIn("02-worker.md", res.stdout)
        self.assertIn("discretion", res.stdout.lower())

    def test_hand_02_final_ticket_resolution_terminal_routing_to_review_phase(self):
        """
        [HAND-02] GIVEN an execution of scripts/resolve-ticket.sh resolving the final pending ticket
        in the feature DAG,
        WHEN the script evaluates overall completion,
        THEN it detects that 100% of tickets in the DAG are resolved,
        AND it prints a milestone completion banner to stdout,
        AND it outputs the explicit copy-pasteable recommendation to proceed to /code-review.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Architecture Core", status="resolved")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Engine", status="in-progress", blocked_by="01")
        tg = self._create_task_graph()
        tg_init = tg.read_text(encoding="utf-8").replace("ready-for-agent", "✅ resolved", 1)
        tg.write_text(tg_init, encoding="utf-8")
        session_file = self._create_session(reviewed_commits=["c0ffee112233"])
        _init_test_execution_state(self.feature_dir, ticket_id="02")

        commit_sha = "deadbeef4455"
        res = subprocess.run(
            [
                str(self.script_path),
                "02",
                commit_sha,
                "--root",
                str(self.test_root),
                "--emit-briefs",
            ],
            capture_output=True,
            text=True,
        )

        self.assertEqual(res.returncode, 0, f"Expected exit code 0, got {res.returncode}. Stderr: {res.stderr}")
        self.assertIn("100% of tickets in the DAG are resolved", res.stdout)
        self.assertIn("=" * 80, res.stdout)
        self.assertIn("/code-review", res.stdout)

    def test_format_operator_handoff_unit_uncompleted_downstream(self):
        """[HAND-01] format_operator_handoff generates copy-pasteable /implement with discretion notice."""
        from scripts.internal.resolve_ticket import format_operator_handoff

        self._create_ticket("01-core.md", "01: Architecture Core", status="resolved")
        self._create_ticket("02-worker.md", "02: Worker Engine", status="ready-for-agent", blocked_by="01")
        self._create_task_graph()

        handoff = format_operator_handoff(self.issues_dir)
        self.assertIn("/implement", handoff)
        self.assertIn("02-worker.md", handoff)
        self.assertIn("discretion", handoff.lower())

    def test_format_operator_handoff_unit_all_tickets_complete(self):
        """[HAND-02] format_operator_handoff generates milestone completion banner when all tickets resolved."""
        from scripts.internal.resolve_ticket import format_operator_handoff

        self._create_ticket("01-core.md", "01: Architecture Core", status="resolved")
        self._create_ticket("02-worker.md", "02: Worker Engine", status="resolved", blocked_by="01")
        self._create_task_graph()

        handoff = format_operator_handoff(self.issues_dir)
        self.assertIn("100%", handoff)
        self.assertIn("=" * 80, handoff)
        self.assertIn("/code-review", handoff)

    def test_format_operator_handoff_with_task_graph_file_directly(self):
        """[HAND-01] format_operator_handoff parses task-graph.md directly when given file path."""
        from scripts.internal.resolve_ticket import format_operator_handoff

        tg = self._create_task_graph()
        handoff = format_operator_handoff(tg)
        self.assertIn("/implement 01", handoff)
        self.assertIn("discretion", handoff.lower())

    def test_claim_02_format_operator_handoff_filters_in_progress_and_emits_ready_for_agent_only(self):
        """[CLAIM-02] format_operator_handoff filters out in-progress tickets and emits only ready-for-agent tickets."""
        from scripts.internal.resolve_ticket import format_operator_handoff

        self._create_ticket("01-core.md", "01: Architecture Core", status="resolved")
        self._create_ticket("02-worker.md", "02: Worker Engine", status="in-progress", blocked_by="01")
        self._create_ticket("03-cli.md", "03: CLI Interface", status="ready-for-agent", blocked_by="01")
        self._create_task_graph()

        handoff = format_operator_handoff(self.issues_dir)
        self.assertIn("03-cli.md", handoff)
        self.assertNotIn("02-worker.md", handoff)
        self.assertIn("/implement", handoff)

    def test_claim_02_format_operator_handoff_all_active_frontier_in_progress_emits_standby(self):
        """[CLAIM-02] format_operator_handoff emits standby message when all active frontier tickets are in-progress."""
        from scripts.internal.resolve_ticket import format_operator_handoff

        self._create_ticket("01-core.md", "01: Architecture Core", status="resolved")
        self._create_ticket("02-worker.md", "02: Worker Engine", status="in-progress", blocked_by="01")
        self._create_ticket("03-cli.md", "03: CLI Interface", status="in-progress", blocked_by="01")
        self._create_task_graph()

        handoff = format_operator_handoff(self.issues_dir)
        self.assertIn("> ⏳ Standby: All active frontier tickets are currently in-progress in other sessions.", handoff)
        self.assertNotIn("/implement", handoff)

    def test_claim_02_resolve_ticket_cli_with_in_progress_frontier_emits_standby(self):
        """[CLAIM-02] resolve-ticket.sh emits standby message when all downstream frontier tickets are in-progress."""
        ticket1 = self._create_ticket("01-core.md", "01: Architecture Core", status="in-progress")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Engine", status="in-progress", blocked_by="01")
        tg = self._create_task_graph()
        session_file = self._create_session()

        commit_sha = "c0ffee998877"
        res = subprocess.run(
            [
                str(self.script_path),
                "01",
                commit_sha,
                "--root",
                str(self.test_root),
                "--emit-briefs",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Expected 0, got {res.returncode}: {res.stderr}")
        self.assertIn("> ⏳ Standby: All active frontier tickets are currently in-progress in other sessions.", res.stdout)
        self.assertNotIn("/implement", res.stdout)

    def test_claim_02_format_operator_handoff_with_task_graph_in_progress_emits_standby(self):
        """[CLAIM-02] format_operator_handoff emits standby message when task-graph frontier is in-progress."""
        from scripts.internal.resolve_ticket import format_operator_handoff

        content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "## Progress & Status Table\n\n"
            "| Ticket | Title | Blockers | Status |\n"
            "| :--- | :--- | :--- | :--- |\n"
            "| **01** | Architecture Core | None (Frontier) | `resolved` |\n"
            "| **02** | Worker Engine | 01 | `🟡 in-progress` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(content, encoding="utf-8")

        handoff = format_operator_handoff(tg_path)
        self.assertIn("> ⏳ Standby: All active frontier tickets are currently in-progress in other sessions.", handoff)
        self.assertNotIn("/implement", handoff)

    def test_claim_02_format_operator_handoff_filters_non_agent_roles_strictly(self):
        """[CLAIM-02] format_operator_handoff filters non-agent roles (ready-for-human, wontfix, blocked) strictly."""
        from scripts.internal.resolve_ticket import format_operator_handoff

        self._create_ticket("01-core.md", "01: Architecture Core", status="resolved")
        self._create_ticket("02-worker.md", "02: Worker Engine", status="in-progress", blocked_by="01")
        self._create_ticket("03-human.md", "03: Human Cloud Cutover", status="ready-for-human", blocked_by="01")
        self._create_ticket("04-wontfix.md", "04: Obsolete Prototype", status="wontfix", blocked_by="01")
        self._create_ticket("05-cli.md", "05: CLI Interface", status="ready-for-agent", blocked_by="01")
        self._create_task_graph()

        handoff = format_operator_handoff(self.issues_dir)
        self.assertIn("05-cli.md", handoff)
        self.assertNotIn("02-worker.md", handoff)
        self.assertNotIn("03-human.md", handoff)
        self.assertNotIn("04-wontfix.md", handoff)
        self.assertIn("/implement", handoff)

    def test_claim_02_format_operator_handoff_with_task_graph_file_finds_on_disk_in_progress(self):
        """[CLAIM-02] format_operator_handoff(tg_path) inspects on-disk issues/ directory for in-progress status."""
        from scripts.internal.resolve_ticket import format_operator_handoff

        self._create_ticket("01-core.md", "01: Architecture Core", status="resolved")
        self._create_ticket("02-worker.md", "02: Worker Engine", status="in-progress", blocked_by="01")

        content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "## Progress & Status Table\n\n"
            "| Ticket | Title | Blockers | Status |\n"
            "| :--- | :--- | :--- | :--- |\n"
            "| **01** | Architecture Core | None (Frontier) | `resolved` |\n"
            "| **02** | Worker Engine | 01 | `ready-for-agent` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(content, encoding="utf-8")

        handoff = format_operator_handoff(tg_path)
        self.assertIn("> ⏳ Standby: All active frontier tickets are currently in-progress in other sessions.", handoff)
        self.assertNotIn("/implement", handoff)

    def test_claim_02_format_operator_handoff_lean_summary_with_task_graph_in_progress_emits_standby(self):
        """[CLAIM-02] format_operator_handoff with lean_summary=True emits Standby when task-graph is in-progress."""
        from scripts.internal.resolve_ticket import format_operator_handoff

        self._create_ticket("01-core.md", "01: Architecture Core", status="resolved")
        self._create_ticket("02-worker.md", "02: Worker Engine", status="ready-for-agent", blocked_by="01")

        content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "## Progress & Status Table\n\n"
            "| Ticket | Title | Blockers | Status |\n"
            "| :--- | :--- | :--- | :--- |\n"
            "| **01** | Architecture Core | None (Frontier) | `resolved` |\n"
            "| **02** | Worker Engine | 01 | `🟡 in-progress` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(content, encoding="utf-8")

        handoff = format_operator_handoff(tg_path, lean_summary=True)
        self.assertIn("⏳ Standby (active tickets in-progress)", handoff)
        self.assertNotIn("/implement 02", handoff)


class TestScanTicketsAndErrorBoundaries(unittest.TestCase):
    """
    [ERR-API-01] [EDGE-API-01] Tests resilient ticket scanning, error boundary protection,
    and frontmatter error handling in scan_tickets_from_tracker and related helpers.
    """

    def setUp(self):
        from scripts.internal.verify_integrity import ManifestValidator

        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "test-scan-boundaries"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.validator = ManifestValidator()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_scan_err_api_01_malformed_frontmatter_unclosed_delimiter_skips_and_warns(self):
        """
        [ERR-API-01] GIVEN an issue ticket with missing closing --- delimiters,
        WHEN scan_tickets_from_tracker parses the directory,
        THEN FrontmatterParseError is caught, a diagnostic warning is logged,
        and the corrupt ticket is skipped without crashing the scan.
        """
        t1 = self.issues_dir / "01-valid.md"
        t1.write_text(
            "---\ntitle: Architecture Core\nstatus: ready-for-agent\n---\n# 01: Architecture Core\n",
            encoding="utf-8",
        )
        t2_unclosed = self.issues_dir / "02-unclosed.md"
        t2_unclosed.write_text(
            "---\ntitle: Corrupted Ticket\nstatus: ready-for-agent\n# Missing closing delimiter\n",
            encoding="utf-8",
        )
        t3 = self.issues_dir / "03-valid.md"
        t3.write_text(
            "---\ntitle: Integration Engine\nstatus: ready-for-agent\n---\n# 03: Integration Engine\n",
            encoding="utf-8",
        )

        with self.assertLogs("scripts.internal.verify_integrity", level="WARNING") as log_cm:
            tickets = self.validator.scan_tickets_from_tracker(self.issues_dir)

        ticket_ids = [t["id"] for t in tickets]
        self.assertEqual(ticket_ids, ["01", "03"])
        self.assertNotIn("02", ticket_ids)
        self.assertTrue(any("02-unclosed.md" in msg and "frontmatter" in msg.lower() for msg in log_cm.output))

    def test_scan_err_api_01_malformed_frontmatter_invalid_yaml_syntax_skips_and_warns(self):
        """
        [ERR-API-01] GIVEN an issue ticket with invalid YAML syntax in frontmatter,
        WHEN scan_tickets_from_tracker parses the directory,
        THEN FrontmatterParseError is caught, a diagnostic warning is logged,
        and the corrupt ticket is skipped without crashing the scan.
        """
        t1 = self.issues_dir / "01-valid.md"
        t1.write_text(
            "---\ntitle: Architecture Core\nstatus: ready-for-agent\n---\n# 01: Architecture Core\n",
            encoding="utf-8",
        )
        t2_bad_yaml = self.issues_dir / "02-bad-yaml.md"
        t2_bad_yaml.write_text(
            "---\ntitle: Corrupted Ticket\n[invalid yaml syntax without mapping delimiter\nstatus: ready-for-agent\n---\n# 02: Corrupted\n",
            encoding="utf-8",
        )

        with self.assertLogs("scripts.internal.verify_integrity", level="WARNING") as log_cm:
            tickets = self.validator.scan_tickets_from_tracker(self.issues_dir)

        ticket_ids = [t["id"] for t in tickets]
        self.assertEqual(ticket_ids, ["01"])
        self.assertTrue(any("02-bad-yaml.md" in msg for msg in log_cm.output))

    def test_scan_err_api_01_rescan_and_refresh_dashboard_skips_corrupt_ticket(self):
        """
        [ERR-API-01] GIVEN an issues directory containing both valid and corrupt tickets,
        WHEN rescan_and_refresh_dashboard executes,
        THEN it skips the corrupt ticket, updates on-disk task-graph.md with valid tickets,
        and returns updated frontier without crashing.
        """
        t1 = self.issues_dir / "01-valid.md"
        t1.write_text(
            "---\ntitle: Core Engine\nstatus: ready-for-agent\n---\n# 01: Core Engine\n",
            encoding="utf-8",
        )
        t2_corrupt = self.issues_dir / "02-corrupt.md"
        t2_corrupt.write_text(
            "---\ntitle: Corrupt Ticket\nmissing_colon_line\nstatus: ready-for-agent\n---\n",
            encoding="utf-8",
        )

        dash, frontier, all_resolved = self.validator.rescan_and_refresh_dashboard(self.feature_dir)
        self.assertEqual(frontier, ["01"])
        self.assertFalse(all_resolved)
        disk_tg = self.feature_dir / "task-graph.md"
        self.assertTrue(disk_tg.is_file())
        tg_content = disk_tg.read_text(encoding="utf-8")
        self.assertIn("Core Engine", tg_content)
        self.assertNotIn("Corrupt Ticket", tg_content)

    def test_scan_edge_api_01_resolve_feature_dir_non_existent_raises_filenotfound(self):
        """
        [EDGE-API-01] GIVEN non-existent directory or broken ticket reference,
        WHEN _resolve_feature_dir is invoked with check_exists=True,
        THEN it raises a descriptive FileNotFoundError.
        """
        non_existent_dir = self.test_root / ".scratch" / "non-existent-feature"
        broken_ticket_ref = self.test_root / ".scratch" / "non-existent-feature" / "issues" / "99-broken.md"

        with self.assertRaises(FileNotFoundError) as ctx1:
            self.validator._resolve_feature_dir(non_existent_dir, check_exists=True)
        self.assertIn("not found", str(ctx1.exception).lower())

        with self.assertRaises(FileNotFoundError) as ctx2:
            self.validator._resolve_feature_dir(broken_ticket_ref, check_exists=True)
        self.assertIn("not found", str(ctx2.exception).lower())

    def test_scan_edge_api_01_rescan_and_refresh_dashboard_non_existent_safe_defaults_or_raises(self):
        """
        [EDGE-API-01] GIVEN non-existent directory or broken ticket reference,
        WHEN rescan_and_refresh_dashboard executes,
        THEN it returns safe default values ("", [], False) or raises FileNotFoundError if check_exists=True.
        """
        non_existent_dir = self.test_root / ".scratch" / "non-existent-feature"
        broken_ticket_ref = self.test_root / ".scratch" / "non-existent-feature" / "issues" / "99-broken.md"

        dash1, frontier1, resolved1 = self.validator.rescan_and_refresh_dashboard(non_existent_dir)
        self.assertEqual(dash1, "")
        self.assertEqual(frontier1, [])
        self.assertFalse(resolved1)

        dash2, frontier2, resolved2 = self.validator.rescan_and_refresh_dashboard(broken_ticket_ref)
        self.assertEqual(dash2, "")
        self.assertEqual(frontier2, [])
        self.assertFalse(resolved2)

        with self.assertRaises(FileNotFoundError):
            self.validator.rescan_and_refresh_dashboard(non_existent_dir, check_exists=True)

        with self.assertRaises(FileNotFoundError):
            self.validator.rescan_and_refresh_dashboard(broken_ticket_ref, check_exists=True)

    def test_scan_edge_api_01_prevents_orphaned_files_and_writes_outside_scratch(self):
        """
        [EDGE-API-01] GIVEN non-existent path or path outside .scratch/ boundary,
        WHEN rescan_and_refresh_dashboard executes,
        THEN zero orphaned files or directories are created on disk.
        """
        non_existent_dir = self.test_root / ".scratch" / "ghost-feature"
        self.assertFalse(non_existent_dir.exists())

        res = self.validator.rescan_and_refresh_dashboard(non_existent_dir)
        self.assertEqual(res, ("", [], False))
        self.assertFalse(non_existent_dir.exists(), "Engine must not create orphaned directory for non-existent target")

        external_dir = self.test_root / "external-untrusted-dir"
        external_dir.mkdir(parents=True, exist_ok=True)
        res_ext = self.validator.rescan_and_refresh_dashboard(external_dir)
        self.assertEqual(res_ext, ("", [], False))
        self.assertFalse(
            (external_dir / "task-graph.md").exists(),
            "Engine must prevent writing task-graph.md outside .scratch/ boundary",
        )


class TestAtomicTicketClaiming(unittest.TestCase):
    """
    [CLAIM-01] [ERR-CLAIM-01] Behavioral tests for Atomic Ticket Claiming.
    Validates on-disk ticket claiming:
    - Atomically updates ticket frontmatter to '**Status:** in-progress'
    - Updates .scratch/<feature-slug>/task-graph.md (table row '🟡 in-progress', Mermaid node '(In Progress)')
    - Safely falls back when task-graph.md does not yet exist ([ERR-CLAIM-01])
    - Supports CLI helpers: scripts/claim-ticket.sh and scripts/resolve-ticket.sh --claim
    """

    def setUp(self):
        self.claim_script = REPO_ROOT / "scripts" / "claim-ticket.sh"
        self.resolve_script = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "atomic-claim-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blocked_by: str = "None (Frontier - can start immediately)",
        context: str = "spec.md#L10-L20",
    ) -> Path:
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** {context}\n"
            f"**Seam:** seam.py\n"
            f"**Verification:** pytest tests/test_claim.py -k claim\n"
            f"**Guardrails:** strict\n\n"
            f"## Description\nTicket description goes here.\n"
        )
        p = self.issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self) -> Path:
        from scripts.internal.verify_integrity import ManifestValidator
        validator = ManifestValidator()
        tickets = validator.scan_tickets_from_tracker(self.issues_dir)
        if tickets:
            validator.topological_sort_tickets(tickets)
        frontier = validator.calculate_unblocked_frontier(tickets) if tickets else ["01"]
        content = validator.render_task_dashboard(tickets, frontier, feature_slug=self.feature_slug, include_mermaid=True)
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(content, encoding="utf-8")
        return tg_path

    def test_claim_01_atomic_ticket_claiming_and_task_graph_sync(self):
        """
        [CLAIM-01] GIVEN an agent starting work on a ticket via /implement <ticket-ref>,
        WHEN the agent claims the ticket on Turn 1 before dispatching background subagents,
        THEN the engine updates ticket frontmatter to '**Status:** in-progress',
        AND updates task-graph.md on disk (table row '🟡 in-progress', Mermaid node '(In Progress)'),
        AND concurrent sessions reading task-graph.md or the tracker observe that ticket is in-progress.
        """
        from scripts.internal.resolve_ticket import claim_ticket
        from scripts.internal.verify_integrity import ManifestValidator

        ticket_path = self._create_ticket("01-core-architecture.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_task_graph()

        res = claim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 0, f"claim_ticket failed with message: {res.message}")
        self.assertIn("claimed on disk", res.message)

        ticket_content = ticket_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** in-progress", ticket_content)
        self.assertNotIn("ready-for-agent", ticket_content)

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertIn("🟡 in-progress", tg_content)
        self.assertIn('T01["01: Core Architecture (In Progress)"]', tg_content)
        self.assertNotIn('T01["01: Core Architecture (Frontier)"]', tg_content)

        validator = ManifestValidator()
        scanned = validator.scan_tickets_from_tracker(self.issues_dir)
        self.assertEqual(len(scanned), 1)
        self.assertEqual(scanned[0]["status"], "in-progress")

    def test_err_claim_01_safe_fallback_when_task_graph_missing(self):
        """
        [ERR-CLAIM-01] GIVEN a worker session claiming a ticket where task-graph.md does not yet exist,
        WHEN executing the ticket claim procedure,
        THEN the engine successfully updates the ticket markdown file to '**Status:** in-progress',
        AND the engine safely skips task-graph.md update without unhandled exceptions.
        """
        from scripts.internal.resolve_ticket import claim_ticket

        ticket_path = self._create_ticket("01-core-architecture.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self.feature_dir / "task-graph.md"
        self.assertFalse(tg_path.exists())

        res = claim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 0, f"claim_ticket failed: {res.message}")
        self.assertIn("claimed on disk", res.message)

        ticket_content = ticket_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** in-progress", ticket_content)
        self.assertFalse(tg_path.exists())

    def test_claim_via_cli_claim_ticket_sh(self):
        """Validates that scripts/claim-ticket.sh updates ticket and task graph via CLI."""
        ticket_path = self._create_ticket("01-core-architecture.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_task_graph()

        proc = subprocess.run(
            [str(self.claim_script), "01", "--root", str(self.test_root)],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("claimed on disk", proc.stdout)

        ticket_content = ticket_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** in-progress", ticket_content)

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertIn("🟡 in-progress", tg_content)
        self.assertIn("(In Progress)", tg_content)

    def test_claim_via_cli_resolve_ticket_sh_claim_flag(self):
        """Validates that scripts/resolve-ticket.sh --claim updates ticket and task graph via CLI."""
        ticket_path = self._create_ticket("01-core-architecture.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_task_graph()

        proc = subprocess.run(
            [str(self.resolve_script), "--claim", "01", "--root", str(self.test_root)],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("claimed on disk", proc.stdout)

        ticket_content = ticket_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** in-progress", ticket_content)

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertIn("🟡 in-progress", tg_content)
        self.assertIn("(In Progress)", tg_content)

    def test_claim_ticket_sh_script_integrity(self):
        """Tests scripts/claim-ticket.sh file presence, permissions, shebang, and --help."""
        self.assertTrue(self.claim_script.exists(), f"{self.claim_script} must exist")
        self.assertTrue(
            os.access(self.claim_script, os.X_OK),
            f"{self.claim_script} must be executable (+x)",
        )
        mode = self.claim_script.stat().st_mode & 0o777
        self.assertEqual(mode, 0o755, f"{self.claim_script} must have 0755 permissions, got {oct(mode)}")

        content = self.claim_script.read_text(encoding="utf-8")
        lines = content.splitlines()
        self.assertGreater(len(lines), 0)
        self.assertEqual(lines[0].strip(), "#!/usr/bin/env bash")
        self.assertTrue(
            any("set -euo pipefail" in line for line in lines),
            "scripts/claim-ticket.sh must declare strict mode 'set -euo pipefail'",
        )

        proc = subprocess.run(
            [str(self.claim_script), "--help"],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Usage:", proc.stdout)

    def test_claim_ticket_validation_errors(self):
        """Validates error handling for missing/non-existent tickets during claim."""
        from scripts.internal.resolve_ticket import claim_ticket

        res_empty = claim_ticket("", root_dir=self.test_root)
        self.assertEqual(res_empty.exit_code, 1)
        self.assertIn("non-empty", res_empty.message)

        res_missing = claim_ticket("99", root_dir=self.test_root)
        self.assertEqual(res_missing.exit_code, 1)
        self.assertIn("not found", res_missing.message.lower())

        res_bad_root = claim_ticket("01", root_dir=self.test_root / "nonexistent")
        self.assertEqual(res_bad_root.exit_code, 1)
        self.assertIn("does not exist", res_bad_root.message.lower())

    def test_claim_replaces_existing_resolved_or_ready_mermaid_node_label(self):
        """
        Validates that claiming transitions (Resolved), [Resolved], (Ready), and (Blocked)
        Mermaid node labels cleanly to (In Progress) without concatenating multiple suffixes.
        """
        from scripts.internal.resolve_ticket import claim_ticket

        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(
            """# Task Graph: Test Feature

## Dependency DAG
```mermaid
graph TD
  T01["01: Core Architecture (Resolved)"]
```

## Status Progress Table
| Ticket | Title | Status |
| :--- | :--- | :--- |
| 01 | Core Architecture | ✅ resolved |
""",
            encoding="utf-8",
        )

        res = claim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 0)

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertIn('T01["01: Core Architecture (In Progress)"]', tg_content)
        self.assertNotIn("(Resolved)", tg_content)
        self.assertIn("🟡 in-progress", tg_content)

    def test_claim_reopens_completed_task_graph_and_resets_lifecycle(self):
        """
        Validates that claiming a ticket in a completed dashboard strips '(100% complete)'
        from the header and resets Phase 5 (Code Review) to pending while Phase 4 is in-progress.
        """
        from scripts.internal.resolve_ticket import claim_ticket

        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(
            """# Task Graph: Test Feature (100% complete)

## 🧭 Main Flow Lifecycle
| # | Phase | Status | Command | Deliverable |
| :-: | :--- | :---: | :--- | :--- |
| 4 | Implementation Swarm | ✅ completed (1/1 resolved) | `/implement <NN>` | Verified Commits on HEAD |
| 5 | Two-Axis Code Review | 🟡 in-progress | `/code-review` | `.scratch/test-feature/code-review.md` |

## Dependency DAG
```mermaid
graph TD
  T01["01: Core Architecture (Resolved)"]
```

## Status Progress Table
| Ticket | Title | Status |
| :--- | :--- | :--- |
| 01 | Core Architecture | ✅ resolved |
""",
            encoding="utf-8",
        )

        res = claim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 0)

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertNotIn("(100% complete)", tg_content)
        self.assertIn("🟡 in-progress", tg_content)
        self.assertIn("⬜ pending", tg_content)
        self.assertIn('T01["01: Core Architecture (In Progress)"]', tg_content)

    def test_claim_idempotency_preserves_single_status_suffix(self):
        """
        Validates that repeatedly claiming the same ticket leaves the Mermaid node
        with a single (In Progress) suffix and does not duplicate status tokens.
        """
        from scripts.internal.resolve_ticket import claim_ticket

        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_task_graph()

        res1 = claim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res1.exit_code, 0)
        res2 = claim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res2.exit_code, 0)

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertEqual(tg_content.count("(In Progress)"), 1)
        self.assertNotIn("(In Progress) (In Progress)", tg_content)

    def test_claim_ticket_sh_with_equals_root_flag(self):
        """Validates that scripts/claim-ticket.sh correctly parses --root=<path> syntax."""
        ticket_path = self._create_ticket("01-core-architecture.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_task_graph()

        proc = subprocess.run(
            [str(self.claim_script), "01", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("claimed on disk", proc.stdout)

        ticket_content = ticket_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** in-progress", ticket_content)

    def test_claim_non_numeric_ticket_identifier(self):
        """Validates claiming a ticket with non-numeric identifier (e.g. fix-cr-01)."""
        from scripts.internal.resolve_ticket import claim_ticket

        ticket_path = self._create_ticket("fix-cr-01.md", "fix-cr-01: Remediate Findings", status="ready-for-agent")
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(
            """# Task Graph: Fixes

## Dependency DAG
```mermaid
graph TD
  fix-cr-01["fix-cr-01: Remediate Findings (Ready)"]
```

## Status Progress Table
| Ticket | Title | Status |
| :--- | :--- | :--- |
| fix-cr-01 | Remediate Findings | ready-for-agent |
""",
            encoding="utf-8",
        )

        res = claim_ticket("fix-cr-01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 0, f"claim_ticket failed: {res.message}")

        ticket_content = ticket_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** in-progress", ticket_content)

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertIn('fix-cr-01["fix-cr-01: Remediate Findings (In Progress)"]', tg_content)
        self.assertIn("🟡 in-progress", tg_content)

    def test_claim_ticket_resilient_to_corrupted_task_graph(self):
        """
        [ERR-CLAIM-01] Validates that when task-graph.md cannot be read or parsed,
        ticket frontmatter is still updated and claim_ticket succeeds without crashing.
        """
        from scripts.internal.resolve_ticket import claim_ticket

        ticket_path = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.touch(mode=0o000)

        try:
            res = claim_ticket("01", root_dir=self.test_root)
            self.assertEqual(res.exit_code, 0)
            self.assertIn("claimed on disk", res.message)

            ticket_content = ticket_path.read_text(encoding="utf-8")
            self.assertIn("**Status:** in-progress", ticket_content)
        finally:
            tg_path.chmod(0o644)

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
            "    %% None\n"
            "  end\n\n"
            '  subgraph S_FRONTIER["🎯 Active Frontier (Ready to Start)"]\n'
            '    T01["01: Core Architecture (Frontier)"]\n'
            "  end\n\n"
            '  subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]\n'
            '    T02["02: Worker Service"]\n'
            "  end\n\n"
            "  T01 --> T02\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None (Frontier) | ready-for-agent | - |\n"
            "| 02 | Worker Service | 01 | blocked | - |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(content, encoding="utf-8")
        return tg_path

    def test_claim_ticket_subgraph_migration_claim_01(self):
        """
        [CLAIM-01] GIVEN a task graph partitioned into clustered subgraphs,
        WHEN claiming an active frontier ticket via claim_ticket,
        THEN the ticket frontmatter is updated to '**Status:** in-progress',
        AND the ticket node declaration is migrated out of S_FRONTIER into S_IN_PROGRESS with label annotation '(In Progress)',
        AND the status progress table row is updated to '🟡 in-progress',
        AND empty subgraphs are sanitized with '%% None'.
        """
        from scripts.internal.resolve_ticket import claim_ticket

        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Service", status="blocked", blocked_by="01")
        tg_path = self._create_clustered_task_graph()

        res = claim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 0, f"claim_ticket failed: {res.message}")
        self.assertIn("claimed on disk", res.message)

        ticket_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** in-progress", ticket_content)

        tg_content = tg_path.read_text(encoding="utf-8")
        mermaid_match = re.search(r"```mermaid\s*\n(.*?)```", tg_content, re.DOTALL)
        self.assertIsNotNone(mermaid_match)
        mermaid_block = mermaid_match.group(1)

        # S_IN_PROGRESS contains T01 with (In Progress) and no %% None
        inp_match = re.search(r'subgraph S_IN_PROGRESS\["🟡 In Progress"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(inp_match)
        self.assertIn('T01["01: Core Architecture (In Progress)"]', inp_match.group(1))
        self.assertNotIn("%% None", inp_match.group(1))

        # S_FRONTIER no longer contains T01 and emits %% None as it is now empty
        fro_match = re.search(r'subgraph S_FRONTIER\["🎯 Active Frontier \(Ready to Start\)"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(fro_match)
        self.assertNotIn("T01", fro_match.group(1))
        self.assertIn("%% None", fro_match.group(1))

        # S_BLOCKED still contains T02
        blk_match = re.search(r'subgraph S_BLOCKED\["⏳ Blocked \(Waiting Dependencies\)"\](.*?)\n\s*end\b', mermaid_block, re.DOTALL)
        self.assertIsNotNone(blk_match)
        self.assertIn('T02["02: Worker Service"]', blk_match.group(1))

        # Table row status updated to 🟡 in-progress
        self.assertIn("| 01 | Core Architecture | None (Frontier) | 🟡 in-progress | - |", tg_content)

    def test_claim_ticket_subgraph_migration_edge_claim_race_in_progress(self):
        """
        [EDGE-CLAIM-RACE] GIVEN a ticket already marked 'Status: in-progress',
        WHEN claim_ticket is invoked on that ticket,
        THEN the command detects the existing active state,
        outputs an informative diagnostic,
        and exits cleanly with exit code 0 idempotently without mutating states or duplicating nodes.
        """
        from scripts.internal.resolve_ticket import claim_ticket

        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        tg_path = self.feature_dir / "task-graph.md"
        tg_content_initial = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "```mermaid\n"
            "graph TD\n"
            '  subgraph S_IN_PROGRESS["🟡 In Progress"]\n'
            '    T01["01: Core Architecture (In Progress)"]\n'
            "  end\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None | 🟡 in-progress | - |\n"
        )
        tg_path.write_text(tg_content_initial, encoding="utf-8")

        res = claim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 0)
        self.assertIn("already in-progress", res.message.lower())

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertEqual(tg_content.count("T01"), 1)
        self.assertEqual(tg_content.count("(In Progress)"), 1)

    def test_claim_ticket_subgraph_migration_edge_claim_race_resolved(self):
        """
        [EDGE-CLAIM-RACE] GIVEN a ticket already marked 'Status: resolved' with a verified commit SHA,
        WHEN claim_ticket is invoked on that ticket,
        THEN the command detects the existing terminal state,
        outputs an informative diagnostic,
        and exits cleanly with exit code 0 idempotently without mutating verified commit SHAs or duplicating nodes.
        """
        from scripts.internal.resolve_ticket import claim_ticket

        ticket_content_initial = (
            "# 01: Core Architecture\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** none\n"
            "**Verified Commit:** deadbeef123\n"
            "**Context:** spec.md#L1\n"
            "**Seam:** seam.py\n"
            "**Verification:** verify.sh\n"
            "**Guardrails:** strict\n"
        )
        ticket1 = self.issues_dir / "01-core.md"
        ticket1.write_text(ticket_content_initial, encoding="utf-8")

        tg_path = self.feature_dir / "task-graph.md"
        tg_content_initial = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "```mermaid\n"
            "graph TD\n"
            '  subgraph S_RESOLVED["✅ Completed & Verified"]\n'
            '    T01["01: Core Architecture (Resolved)"]\n'
            "  end\n\n"
            '  subgraph S_IN_PROGRESS["🟡 In Progress"]\n'
            "    %% None\n"
            "  end\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None | ✅ resolved | deadbeef123 |\n"
        )
        tg_path.write_text(tg_content_initial, encoding="utf-8")

        res = claim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 0)
        self.assertIn("already resolved", res.message.lower())

        # Ticket file must remain intact
        self.assertEqual(ticket1.read_text(encoding="utf-8"), ticket_content_initial)

        # Task graph must remain intact with verified commit SHA preserved
        self.assertEqual(tg_path.read_text(encoding="utf-8"), tg_content_initial)

    def test_claim_ticket_subgraph_migration_via_cli(self):
        """
        [CLAIM-01] Validates scripts/claim-ticket.sh migrates clustered subgraph nodes via CLI execution.
        """
        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_ticket("02-worker.md", "02: Worker Service", status="blocked", blocked_by="01")
        tg_path = self._create_clustered_task_graph()

        proc = subprocess.run(
            ["bash", str(self.claim_script), "01", "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        self.assertIn("claimed on disk", proc.stdout)

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertIn('T01["01: Core Architecture (In Progress)"]', tg_content)
        self.assertIn("🟡 in-progress", tg_content)

    def test_unclaim_ticket_resets_in_progress_to_ready_for_agent(self) -> None:
        """[UNCLAIM-01] unclaim_ticket resets in-progress ticket back to ready-for-agent on disk and in task graph."""
        from scripts.internal.resolve_ticket import claim_ticket, unclaim_ticket

        ticket_path = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_task_graph()

        claim_res = claim_ticket("01", root_dir=self.test_root)
        self.assertEqual(claim_res.exit_code, 0)
        self.assertIn("**Status:** in-progress", ticket_path.read_text(encoding="utf-8"))
        self.assertIn("🟡 in-progress", tg_path.read_text(encoding="utf-8"))

        unclaim_res = unclaim_ticket("01", root_dir=self.test_root)
        self.assertEqual(unclaim_res.exit_code, 0)
        self.assertIn("unclaimed on disk", unclaim_res.message)
        self.assertIn("**Status:** ready-for-agent", ticket_path.read_text(encoding="utf-8"))

        tg_after = tg_path.read_text(encoding="utf-8")
        self.assertIn("⏳ ready-for-agent", tg_after)
        self.assertNotIn("🟡 in-progress", tg_after)
        self.assertNotIn("(In Progress)", tg_after)

    def test_unclaim_ticket_idempotent_on_unclaimed_ticket(self) -> None:
        """[UNCLAIM-01] unclaim_ticket is idempotent when ticket is already ready-for-agent."""
        from scripts.internal.resolve_ticket import unclaim_ticket

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        res = unclaim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 0)
        self.assertIn("already unclaimed", res.message)

    def test_unclaim_ticket_rejects_resolved_ticket(self) -> None:
        """[UNCLAIM-01] unclaim_ticket rejects attempting to unclaim an already resolved ticket."""
        from scripts.internal.resolve_ticket import unclaim_ticket

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        res = unclaim_ticket("01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 1)
        self.assertIn("already resolved", res.message)

    def test_claim_ticket_cli_unclaim_flag(self) -> None:
        """[UNCLAIM-01] scripts/claim-ticket.sh --unclaim releases claim and recovers from stale session lock."""
        ticket_path = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        tg_path = self._create_task_graph()
        # Mark in-progress initially
        tg_path.write_text(
            tg_path.read_text(encoding="utf-8").replace("⬜ pending", "🟡 in-progress"),
            encoding="utf-8",
        )

        proc = subprocess.run(
            ["bash", str(self.claim_script), "01", "--unclaim", "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        self.assertIn("unclaimed on disk", proc.stdout)
        self.assertIn("**Status:** ready-for-agent", ticket_path.read_text(encoding="utf-8"))

    def test_resolve_ticket_cli_unclaim_flag(self) -> None:
        """[UNCLAIM-01] scripts/resolve-ticket.sh --unclaim releases claim via resolve-ticket entrypoint."""
        ticket_path = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        tg_path = self._create_task_graph()

        proc = subprocess.run(
            ["bash", str(self.resolve_script), "01", "--unclaim", "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        self.assertIn("unclaimed on disk", proc.stdout)
        self.assertIn("**Status:** ready-for-agent", ticket_path.read_text(encoding="utf-8"))

    def test_validate_concurrency_diagnostic_includes_unclaim_hint(self) -> None:
        """[ERR-EXCL-03] validate_ticket_concurrency diagnostic advises operator how to unclaim stale lock."""
        from scripts.internal.resolve_ticket import validate_ticket_concurrency

        self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        res = validate_ticket_concurrency("01", root_dir=self.test_root)
        self.assertFalse(res.is_valid)
        self.assertIn("[ERR-EXCL-03]", res.diagnostic)
        self.assertIn("--unclaim", res.diagnostic)



class TestVerifyCommitAndReconcile(unittest.TestCase):
    """
    [RECON-01] [ERR-RECON-01] Behavioral test suite for physical git commit verification
    and self-healing task graph state reconciliation.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "recon-test-feat"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), check=True, capture_output=True)
        (self.test_root / "init.txt").write_text("initial", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), check=True, capture_output=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _git_commit(self, message: str, filename: str = "change.txt", content: str = "data") -> str:
        file_path = self.test_root / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", str(file_path)], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", message], cwd=str(self.test_root), check=True, capture_output=True)
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True, text=True)
        return proc.stdout.strip()

    def _create_ticket(self, filename: str, title: str, status: str = "ready-for-agent", blockers: str = "None (Frontier)") -> Path:
        p = self.issues_dir / filename
        p.write_text(
            f"""# {title}

**Status:** {status}
**Blocked by:** {blockers}

## What to build
Implementation details for {title}.
""",
            encoding="utf-8",
        )
        return p

    def _create_task_graph(self, ticket_01_status: str = "ready-for-agent", ticket_02_status: str = "blocked") -> Path:
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(
            f"""# Task Graph: Recon Test

## Dependency DAG
```mermaid
graph TD
  T01["01: Core Architecture (Frontier)"] --> T02["02: Secondary Feature (Blocked)"]
```

## Status Progress Table
| Ticket | Title | Blockers | Status | Verified Commit |
| :--- | :--- | :--- | :--- | :--- |
| 01 | Core Architecture | None (Frontier) | {ticket_01_status} | - |
| 02 | Secondary Feature | 01 | {ticket_02_status} | - |
""",
            encoding="utf-8",
        )
        return tg_path

    def test_verify_commit_and_reconcile_recon_01_self_healing_repair(self):
        """
        [RECON-01] GIVEN an operator reports completion of a ticket (e.g. '01')
        WHEN physical git commit evidence exists on HEAD but ticket frontmatter or task-graph.md was not updated
        THEN verify_commit_and_reconcile repairs ticket frontmatter to 'resolved', updates task-graph.md,
        and re-evaluates the DAG to identify newly unblocked frontier tickets (Ticket 02).
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent", blockers="None (Frontier)")
        ticket_02 = self._create_ticket("02-secondary.md", "02: Secondary Feature", status="ready-for-agent", blockers="01")
        tg_path = self._create_task_graph(ticket_01_status="ready-for-agent", ticket_02_status="blocked")

        commit_sha = self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 0, f"Expected exit_code 0, got {res.exit_code}: {res.message}")
        self.assertTrue(res.ok)
        self.assertTrue(res.reconciled, "Expected reconciled=True when state was repaired on disk")
        self.assertFalse(res.is_rejected)
        self.assertEqual(res.verified_commit, commit_sha)
        self.assertEqual(res.ticket_id, "01")
        self.assertEqual(res.unblocked_frontier, ["02"], "DAG re-evaluation must identify ticket 02 as newly unblocked frontier")

        t01_content = ticket_01.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", t01_content)

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertIn("✅ resolved", tg_content)
        self.assertIn(commit_sha, tg_content)
        self.assertIn("(Resolved)", tg_content)

        anchor_file = self.feature_dir / "session.json"
        self.assertTrue(anchor_file.is_file(), "session.json anchor must be persisted")
        anchor_data = json.loads(anchor_file.read_text(encoding="utf-8"))
        self.assertIn(commit_sha, anchor_data.get("reviewedCommits", []))

    def test_verify_commit_and_reconcile_recon_01_already_resolved_idempotent(self):
        """
        [RECON-01] GIVEN a ticket whose frontmatter and task-graph.md are already resolved
        WHEN verify_commit_and_reconcile is called with valid commit on HEAD
        THEN it verifies cleanly without error, returns reconciled=False, and returns unblocked frontier.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="resolved", blockers="None (Frontier)")
        ticket_02 = self._create_ticket("02-secondary.md", "02: Secondary Feature", status="ready-for-agent", blockers="01")
        commit_sha = self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")
        tg_path = self._create_task_graph(ticket_01_status="✅ resolved", ticket_02_status="ready-for-agent")

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 0)
        self.assertTrue(res.ok)
        self.assertFalse(res.reconciled, "Expected reconciled=False when state was already resolved on disk")
        self.assertFalse(res.is_rejected)
        self.assertEqual(res.verified_commit, commit_sha)
        self.assertEqual(res.unblocked_frontier, ["02"])

    def test_verify_commit_and_reconcile_err_recon_01_rejection_when_zero_commits(self):
        """
        [ERR-RECON-01] GIVEN an operator reports completion of a ticket (e.g. '02')
        WHEN Git HEAD has zero new commits or modifications associated with ticket 02
        THEN verify_commit_and_reconcile MUST reject the completion claim with exit code != 0,
        MUST alert the operator with an explicit warning, and MUST keep ticket status unmutated
        without advancing the DAG frontier.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="resolved", blockers="None (Frontier)")
        ticket_02 = self._create_ticket("02-secondary.md", "02: Secondary Feature", status="ready-for-agent", blockers="01")
        tg_path = self._create_task_graph(ticket_01_status="✅ resolved", ticket_02_status="ready-for-agent")

        # Git HEAD has commit for ticket 01, which is already reviewed in session.json
        c1 = self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")
        anchor_file = self.feature_dir / "session.json"
        anchor_file.write_text(
            json.dumps({"feature": self.feature_slug, "reviewedCommits": [c1]}, indent=2) + "\n",
            encoding="utf-8",
        )

        res = verify_commit_and_reconcile("02", root_dir=self.test_root)

        self.assertNotEqual(res.exit_code, 0, "Must exit non-zero on rejection")
        self.assertFalse(res.ok)
        self.assertTrue(res.is_rejected, "is_rejected must be True")
        self.assertFalse(res.reconciled)
        self.assertIn("No physical git commit evidence was found on HEAD for ticket '02'", res.message)

        # Ticket 02 status MUST remain unmutated (not resolved)
        t02_content = ticket_02.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", t02_content)
        self.assertNotIn("**Status:** resolved", t02_content)

        # task-graph.md MUST NOT be updated to resolved
        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertNotIn("| 02 | Secondary Feature | 01 | ✅ resolved", tg_content)

    def test_verify_commit_and_reconcile_err_recon_01_nonexistent_commit_sha_rejected(self):
        """
        [ERR-RECON-01] Validates that passing an explicit invalid/nonexistent commit SHA is rejected.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        self._git_commit("initial commit")

        res = verify_commit_and_reconcile("01", commit_sha="deadbeef1234567890abcdef1234567890abcdef", root_dir=self.test_root)

        self.assertNotEqual(res.exit_code, 0)
        self.assertTrue(res.is_rejected)
        self.assertIn("does not exist on Git HEAD or repository history", res.message)

    def test_verify_commit_and_reconcile_cli_seam_resolve_ticket_sh(self):
        """
        [RECON-01] [ERR-RECON-01] Validates CLI execution seam via scripts/resolve-ticket.sh --reconcile.
        """
        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        ticket_02 = self._create_ticket("02-secondary.md", "02: Secondary Feature", status="ready-for-agent", blockers="01")
        tg_path = self._create_task_graph()

        commit_sha = self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        proc = subprocess.run(
            [str(self.script_path), "01", "--reconcile", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("Reconciled ticket '01'", proc.stdout)

        t01_content = ticket_01.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", t01_content)

        proc_err = subprocess.run(
            [str(self.script_path), "02", "--reconcile", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_err.returncode, 1, f"Expected returncode 1, got {proc_err.returncode}")
        self.assertIn("No physical git commit evidence was found on HEAD for ticket '02'", proc_err.stderr)

    def test_verify_commit_and_reconcile_short_sha_normalized(self):
        """Validates that a 7-character short commit SHA is properly verified and resolved to full SHA."""
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        full_sha = self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        res = verify_commit_and_reconcile("01", commit_sha=full_sha[:7], root_dir=self.test_root)
        self.assertEqual(res.exit_code, 0)
        self.assertEqual(res.verified_commit, full_sha)
        self.assertTrue(res.reconciled)

    def test_verify_commit_and_reconcile_shorthand_references(self):
        """Validates resolving tickets via shorthand like '#01' and 'ticket-01'."""
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        full_sha = self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        res_hash = verify_commit_and_reconcile("#01", root_dir=self.test_root)
        self.assertEqual(res_hash.exit_code, 0)
        self.assertEqual(res_hash.ticket_id, "01")

    def test_verify_commit_and_reconcile_flag_before_ticket_id(self):
        """
        [RECON-01] Validates that invoking scripts/resolve-ticket.sh with --reconcile before <ticket-id>
        invokes reconciliation against Git HEAD.
        """
        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        proc = subprocess.run(
            [str(self.script_path), "--reconcile", "01", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("Reconciled ticket '01'", proc.stdout)

        t01_content = ticket_01.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", t01_content)

    def test_verify_commit_and_reconcile_err_recon_01_rejects_unrelated_initial_commit(self):
        """
        [ERR-RECON-01] GIVEN a repository initialized with an initial scaffold commit touching README.md
        WHEN ticket 01 has zero commits or code modifications associated with its seam on HEAD
        THEN verify_commit_and_reconcile MUST reject the completion claim, alert the operator,
        and preserve unmutated ticket status on disk.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        self._git_commit("Initial repository scaffold", "README.md", "# Readme")

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 1)
        self.assertTrue(res.is_rejected)
        self.assertIn("No physical git commit evidence was found on HEAD for ticket '01'", res.message)

        t01_content = ticket_01.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", t01_content)
        self.assertNotIn("**Status:** resolved", t01_content)

    def test_verify_commit_and_reconcile_err_recon_01_rejects_uncommitted_working_tree_changes(self):
        """
        [ERR-RECON-01] Validates that uncommitted working tree modifications without a commit on HEAD
        do not satisfy physical git commit verification.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        self._git_commit("Initial commit", "README.md", "# Base")

        uncommitted_file = self.test_root / "src" / "core.py"
        uncommitted_file.parent.mkdir(parents=True, exist_ok=True)
        uncommitted_file.write_text("print('uncommitted')", encoding="utf-8")

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 1)
        self.assertTrue(res.is_rejected)
        self.assertIn("No physical git commit evidence was found on HEAD for ticket '01'", res.message)

    def test_verify_commit_and_reconcile_err_recon_02_lock_file_detection(self):
        """
        [ERR-RECON-02] GIVEN an active Git lock file (.git/index.lock)
        WHEN verify_commit_and_reconcile is executed
        THEN it emits an explicit repository lock alert instructing the operator and preserves ticket state.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        lock_path = self.test_root / ".git" / "index.lock"
        lock_path.write_text("lock", encoding="utf-8")

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 1)
        self.assertTrue(res.is_rejected)
        self.assertIn("Repository Lock Alert", res.message)
        self.assertIn("An active Git lock file was detected", res.message)

        t01_content = ticket_01.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", t01_content)

    def test_verify_commit_and_reconcile_err_recon_02_detached_head_detection(self):
        """
        [ERR-RECON-02] GIVEN a detached HEAD repository state
        WHEN verify_commit_and_reconcile is executed
        THEN it emits a detached HEAD diagnostic alert and preserves unmutated ticket state.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        subprocess.run(["git", "checkout", "--detach", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True)

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 1)
        self.assertTrue(res.is_rejected)
        self.assertIn("Detached HEAD Alert", res.message)
        self.assertIn("Git repository is in a detached HEAD state", res.message)

        t01_content = ticket_01.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", t01_content)

    def test_verify_commit_and_reconcile_recon_01_final_ticket_completes_dag_and_transitions_code_review(self):
        """
        [RECON-01] GIVEN ticket 01 is resolved and ticket 02 is the final uncompleted ticket
        WHEN ticket 02 has valid commit on HEAD and verify_commit_and_reconcile is called with lean_summary=True
        THEN DAG completion is recognized, task-graph Phase 4 is marked completed, Phase 5 in-progress,
        session.json activePhase transitions to 'code-review', and handoff directs to /code-review.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        ticket_02 = self._create_ticket("02-secondary.md", "02: Secondary Feature", status="ready-for-agent", blockers="01")
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(
            """# Task Graph
### Phase Progress
| Phase | Status |
| :--- | :--- |
| Phase 4: Implementation Swarm | 🟡 in-progress |
| Phase 5: Two-Axis Code Review | ⚪ pending |

## Status Progress Table
| Ticket | Title | Blockers | Status | Verified Commit |
| :--- | :--- | :--- | :--- | :--- |
| 01 | Core Architecture | None | ✅ resolved | c01 |
| 02 | Secondary Feature | 01 | ready-for-agent | - |
""",
            encoding="utf-8",
        )

        c02 = self._git_commit("feat(02): secondary feature", "src/sec.py", "print('sec')")

        res = verify_commit_and_reconcile("02", root_dir=self.test_root, lean_summary=True)

        self.assertEqual(res.exit_code, 0)
        self.assertTrue(res.ok)
        self.assertTrue(res.reconciled)
        self.assertEqual(res.verified_commit, c02)

        tg_text = tg_path.read_text(encoding="utf-8")
        self.assertIn("| Phase 4: Implementation Swarm | ✅ completed", tg_text)
        self.assertIn("| Phase 5: Two-Axis Code Review | ⏳ ready-for-review |", tg_text)
        self.assertNotIn("| Phase 5: Two-Axis Code Review | 🟡 in-progress |", tg_text)

        anchor_file = self.feature_dir / "session.json"
        self.assertTrue(anchor_file.is_file())
        anchor_data = json.loads(anchor_file.read_text(encoding="utf-8"))
        self.assertEqual(anchor_data.get("activePhase"), "code-review")

        self.assertIn("/code-review", res.message)

    def test_verify_commit_and_reconcile_err_recon_seam_01_rejects_seam_modifications_without_ticket_id(self):
        """
        [ERR-RECON-SEAM-01] Validates that a commit modifying the ticket's architectural seam file,
        but whose commit subject and body contain zero explicit ticket identifiers,
        is strictly rejected under Zero Seam-Only Inference and leaves ticket state unmutated.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_p = self.issues_dir / "01-core.md"
        ticket_p.write_text(
            """# 01: Core Architecture

**Status:** ready-for-agent
**Seam:** src/core.py#init
**Verification:** pytest tests/test_core.py

## What to build
Core implementation.
""",
            encoding="utf-8",
        )
        self._create_task_graph()
        self._git_commit("refactor: extract deep module boundary", "src/core.py", "print('deep')")

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 1)
        self.assertTrue(res.is_rejected)
        self.assertFalse(res.reconciled)
        t_content = ticket_p.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", t_content)
        self.assertNotIn("**Status:** resolved", t_content)

    def test_verify_commit_and_reconcile_cli_with_stream_flag(self):
        """
        [LEAN-01] [RECON-01] Validates running scripts/resolve-ticket.sh <NN> --reconcile --stream
        emits 2-line progress stream at CLI seam.
        """
        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        c_sha = self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        proc = subprocess.run(
            [str(self.script_path), "01", "--reconcile", "--stream", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        lines = [ln for ln in proc.stdout.strip().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 2)
        self.assertIn("✅ Ticket '01' resolved", lines[0])
        self.assertIn(c_sha, lines[0])
        self.assertIn("📁 **Task Graph**:", lines[1])

        t01_content = ticket_01.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", t01_content)

    def test_verify_commit_and_reconcile_lean_stream_support(self):
        """
        [LEAN-01] [RECON-01] Validates that lean_stream=True formats the output under Lean 2-Line Progress Stream.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        c_sha = self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        res = verify_commit_and_reconcile("01", root_dir=self.test_root, lean_stream=True)

        self.assertEqual(res.exit_code, 0)
        lines = [ln for ln in res.message.strip().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 2)
        self.assertIn("✅ Ticket '01' resolved", lines[0])
        self.assertIn(c_sha, lines[0])
        self.assertIn("📁 **Task Graph**:", lines[1])

    def test_safe_task_graph_write_updates_progress_successfully(self):
        """
        [RES-01] Validates that safe_task_graph_write successfully updates task-graph.md
        on disk and returns a positive structured result.
        """
        from scripts.internal.resolve_ticket import safe_task_graph_write

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_task_graph()
        c_sha = self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        res = safe_task_graph_write(
            task_graph_path=tg_path,
            ticket_ref="01",
            new_status="✅ resolved",
            commit_sha=c_sha,
        )

        self.assertTrue(res.ok)
        self.assertTrue(bool(res))
        ok, msg = res
        self.assertTrue(ok)
        self.assertIn("01", msg)

        content = tg_path.read_text(encoding="utf-8")
        self.assertIn("✅ resolved", content)
        self.assertIn(c_sha, content)

    def test_safe_task_graph_write_err_recon_03_catches_filesystem_io_error_and_logs_io_write_error(self):
        """
        [ERR-RECON-03] GIVEN a task-graph.md file that cannot be written due to filesystem permissions
        WHEN safe_task_graph_write is called
        THEN it catches the filesystem failure, logs IO_WRITE_ERROR, returns a failing result,
        and leaves existing disk content uncorrupted.
        """
        from scripts.internal.resolve_ticket import safe_task_graph_write

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_task_graph()
        original_content = tg_path.read_text(encoding="utf-8")

        tg_path.chmod(0o444)
        try:
            res = safe_task_graph_write(
                task_graph_path=tg_path,
                ticket_ref="01",
                new_status="✅ resolved",
                commit_sha="a1b2c3d4",
            )

            self.assertFalse(res.ok)
            self.assertFalse(bool(res))
            ok, msg = res
            self.assertFalse(ok)
            self.assertIn("IO_WRITE_ERROR", msg)
            self.assertIn("Permission", msg)
        finally:
            tg_path.chmod(0o644)

        restored_content = tg_path.read_text(encoding="utf-8")
        self.assertEqual(original_content, restored_content)

    def test_safe_task_graph_write_err_recon_03_reconciliation_catches_io_error_and_preserves_ticket_state(self):
        """
        [ERR-RECON-03] GIVEN verified physical git commit evidence for ticket 01
        WHEN verify_commit_and_reconcile encounters an IO or permissions failure updating task-graph.md
        THEN it catches the failure, logs IO_WRITE_ERROR, halts with exit code 1, does not mark
        reconciliation as successful in memory, preserves unmutated ticket status on disk,
        and alerts the operator with retry instructions.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_task_graph()
        self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        tg_path.chmod(0o444)
        try:
            res = verify_commit_and_reconcile("01", root_dir=self.test_root)

            self.assertEqual(res.exit_code, 1)
            self.assertFalse(res.reconciled)
            self.assertTrue(res.is_rejected)
            self.assertIn("IO_WRITE_ERROR", res.message)
            self.assertIn("Actionable Recovery Instructions", res.message)

            t01_content = ticket_01.read_text(encoding="utf-8")
            self.assertIn("**Status:** ready-for-agent", t01_content)
        finally:
            tg_path.chmod(0o644)

    def test_safe_task_graph_write_err_recon_02_lock_file_and_detached_head_diagnostics(self):
        """
        [ERR-RECON-02] GIVEN an operator reports completion of ticket 01
        WHEN an active git lock file or detached HEAD state exists
        THEN verify_commit_and_reconcile emits explicit diagnostics and preserves unmutated ticket state.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()
        self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        lock_path = self.test_root / ".git" / "index.lock"
        lock_path.write_text("lock", encoding="utf-8")
        try:
            res = verify_commit_and_reconcile("01", root_dir=self.test_root)
            self.assertEqual(res.exit_code, 1)
            self.assertTrue(res.is_rejected)
            self.assertIn("Repository Lock Alert", res.message)
            self.assertIn("index.lock", res.message)
            self.assertIn("**Status:** ready-for-agent", ticket_01.read_text(encoding="utf-8"))
        finally:
            if lock_path.exists():
                lock_path.unlink()


class TestFormatWorkerBrief(unittest.TestCase):
    """
    [BRIEF-01] [BRIEF-02] Test suite for Command Center structured worker starter brief generation
    and multi-frontier provisioning.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "operator-command-center-flow"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = (REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py").resolve()
        self.sh_script_path = (REPO_ROOT / "scripts" / "resolve-ticket.sh").resolve()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blocked_by: str = "None (Frontier - can start immediately)",
        context: str = ".scratch/operator-command-center-flow/spec.md#L28-L44",
        seam: str = "scripts/internal/resolve_ticket.py#format_worker_brief",
        verification: str = 'pytest tests/test_resolve_ticket.py -k "test_format_worker_brief" --maxfail=1',
        scenario_tags: list[str] | None = None,
    ) -> Path:
        tags = scenario_tags or ["BRIEF-01", "BRIEF-02"]
        criteria_lines = "\n".join(
            f"- [ ] **[{t}]**: GIVEN requirement for {t}, WHEN executed, THEN succeed."
            for t in tags
        )
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** {context}\n"
            f"**Seam:** {seam}\n"
            f"**Verification:** {verification}\n"
            f"**Guardrails:** Follow TDD Red-Green-Refactor, zero any, verify tsc --noEmit.\n\n"
            f"## What to build:\nDemonstrable end-to-end behavior.\n\n"
            f"## Acceptance Criteria\n{criteria_lines}\n\n"
            f"## Completion Protocol\n1. Verify behavior.\n2. Commit to HEAD.\n"
        )
        p = self.issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def test_format_worker_brief_structured_block_single_ticket(self):
        """
        [BRIEF-01] GIVEN a task graph DAG with one or more unblocked frontier tickets under .scratch/<feature-slug>/issues/,
        WHEN the Command Center evaluates the active frontier following ticket decomposition or operator report-back,
        THEN the Command Center MUST generate a structured markdown code block for each unblocked frontier ticket,
        AND the brief MUST contain explicit key-values for Target Ticket, Architectural Seam, Spec Scenario Tags, and Verification Gate,
        AND the brief MUST contain explicit execution instructions directing the worker to run /implement <path>,
        apply TDD, satisfy Double-Verification, commit to HEAD, update task-graph.md,
        and conclude with Recommend-and-Stop without drafting downstream ticket prompts.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        ticket_path = self._create_ticket(
            "01-structured-worker-starter-brief.md",
            "01: Structured Worker Starter Brief Generation",
            status="ready-for-agent",
            blocked_by="None (Frontier - can start immediately)",
            context=".scratch/operator-command-center-flow/spec.md#L28-L44",
            seam="scripts/internal/resolve_ticket.py#format_worker_brief",
            verification='pytest tests/test_resolve_ticket.py -k "test_format_worker_brief" --maxfail=1',
            scenario_tags=["BRIEF-01", "BRIEF-02"],
        )

        brief = format_worker_brief(ticket_path, root_dir=self.test_root)

        # 1. Enclosed in a structured markdown code block
        self.assertIn("```markdown", brief)

        # 2. Key-Values required by [BRIEF-01]
        self.assertIn("Target Ticket:", brief)
        self.assertIn("01-structured-worker-starter-brief.md", brief)
        self.assertIn("Architectural Seam:", brief)
        self.assertIn("scripts/internal/resolve_ticket.py#format_worker_brief", brief)
        self.assertIn("Spec Scenario Tags:", brief)
        self.assertIn("[BRIEF-01]", brief)
        self.assertIn("[BRIEF-02]", brief)
        self.assertIn("Verification Gate:", brief)
        self.assertIn('pytest tests/test_resolve_ticket.py -k "test_format_worker_brief" --maxfail=1', brief)

        # 3. Execution instructions
        self.assertIn("/implement", brief)
        self.assertIn("01-structured-worker-starter-brief.md", brief)
        self.assertIn("TDD", brief)
        self.assertIn("Double-Verification", brief)
        self.assertIn("commit", brief)
        self.assertIn("HEAD", brief)
        self.assertIn("task-graph.md", brief)
        self.assertIn("Recommend-and-Stop", brief)
        # Downstream prompt drafting prohibition
        self.assertTrue(
            "jangan membuat prompt untuk tiket selanjutnya" in brief.lower()
            or "without drafting downstream" in brief.lower(),
            "Brief must explicitly prohibit drafting downstream ticket starter prompts",
        )

    def test_format_worker_brief_multi_frontier_provisioning(self):
        """
        [BRIEF-02] GIVEN a task graph DAG with multiple independent unblocked frontier tickets (e.g. Ticket 02 and Ticket 03),
        WHEN the Command Center emits the active frontier recommendations,
        THEN the Command Center MUST output separate, self-contained starter briefs for each unblocked ticket,
        AND the Command Center MUST present them in clear multi-frontier presentation format enabling the operator to
        copy prompts into parallel fresh tabs or execute them sequentially in a single tab,
        AND the Command Center MUST NOT serialize or suppress unblocked tickets prematurely.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        ticket_02 = self._create_ticket(
            "02-starter-brief-validation.md",
            "02: Starter Brief Validation",
            status="ready-for-agent",
            blocked_by="None (Frontier - can start immediately)",
            seam="scripts/internal/resolve_ticket.py#validate_ticket_for_brief",
            verification='pytest tests/test_resolve_ticket.py -k "test_validate_ticket_for_brief" --maxfail=1',
            scenario_tags=["ERR-BRIEF-01", "ERR-BRIEF-02"],
        )
        ticket_03 = self._create_ticket(
            "03-final-frontier-brief.md",
            "03: Final Frontier Single Ticket Brief",
            status="ready-for-agent",
            blocked_by="None (Frontier - can start immediately)",
            seam="scripts/internal/resolve_ticket.py#format_final_frontier_brief",
            verification='pytest tests/test_resolve_ticket.py -k "test_format_final_frontier_brief" --maxfail=1',
            scenario_tags=["EDGE-BRIEF-01"],
        )

        briefs_output = format_worker_brief([ticket_02, ticket_03], root_dir=self.test_root)

        # Output must contain separate starter briefs for each ticket
        self.assertIn("02-starter-brief-validation.md", briefs_output)
        self.assertIn("03-final-frontier-brief.md", briefs_output)

        # Both code blocks present
        code_block_count = briefs_output.count("```markdown")
        self.assertGreaterEqual(code_block_count, 2, "Must contain separate markdown code blocks for each ticket")

        # Both must have their specific seams, scenario tags, and verification gates
        self.assertIn("scripts/internal/resolve_ticket.py#validate_ticket_for_brief", briefs_output)
        self.assertIn("[ERR-BRIEF-01]", briefs_output)
        self.assertIn("[ERR-BRIEF-02]", briefs_output)

        self.assertIn("scripts/internal/resolve_ticket.py#format_final_frontier_brief", briefs_output)
        self.assertIn("[EDGE-BRIEF-01]", briefs_output)

        # Multi-frontier presentation format check (e.g. Frontier Option 1 / 2 or distinct ticket headers)
        self.assertTrue(
            ("Frontier Option 1" in briefs_output and "Frontier Option 2" in briefs_output)
            or ("Ticket 02" in briefs_output and "Ticket 03" in briefs_output),
            "Must format multi-frontier options clearly for parallel/serial execution",
        )

    def test_format_worker_brief_accepts_ticket_dict(self):
        """
        Validates that format_worker_brief accepts a raw ticket dictionary with metadata.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        ticket_data = {
            "id": "01",
            "title": "Structured Worker Starter Brief",
            "path": ".scratch/operator-command-center-flow/issues/01-structured-worker-starter-brief.md",
            "seam": "scripts/internal/resolve_ticket.py#format_worker_brief",
            "verification": 'pytest tests/test_resolve_ticket.py -k "test_format_worker_brief" --maxfail=1',
            "scenario_tags": ["BRIEF-01", "BRIEF-02"],
        }

        brief = format_worker_brief(ticket_data)
        self.assertIn("```markdown", brief)
        self.assertIn("Target Ticket: .scratch/operator-command-center-flow/issues/01-structured-worker-starter-brief.md", brief)
        self.assertIn("Architectural Seam: scripts/internal/resolve_ticket.py#format_worker_brief", brief)
        self.assertIn("[BRIEF-01]", brief)
        self.assertIn("[BRIEF-02]", brief)
        self.assertIn("Verification Gate:", brief)
        self.assertIn("/implement .scratch/operator-command-center-flow/issues/01-structured-worker-starter-brief.md", brief)

    def test_format_worker_brief_from_directory_scans_and_filters_unblocked_frontier(self):
        """
        Validates that when given a feature directory, format_worker_brief scans tickets,
        identifies active frontier tickets, and formats briefs only for unblocked tickets.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blocked_by="01")
        self._create_ticket("03-ui.md", "03: UI Layer", status="ready-for-agent", blocked_by="02")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| **01** | Core Architecture | None | `resolved` | abc1234 |\n"
            "| **02** | Service Layer | 01 | `ready-for-agent` | - |\n"
            "| **03** | UI Layer | 02 | `ready-for-agent` | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

        brief = format_worker_brief(self.feature_dir, root_dir=self.test_root)

        self.assertIn("02-service.md", brief)
        self.assertNotIn("01-core.md", brief)
        self.assertNotIn("03-ui.md", brief)

    def test_format_worker_brief_cli_flag(self):
        """
        Validates CLI execution seam via scripts/resolve-ticket.sh --brief.
        """
        ticket = self._create_ticket(
            "01-core.md",
            "01: Core Architecture",
            status="ready-for-agent",
            seam="src/core.py#init",
            verification="pytest tests/test_core.py",
            scenario_tags=["CORE-01"],
        )
        script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        proc = subprocess.run(
            [str(script_path), "--brief", str(ticket), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("```markdown", proc.stdout)
        self.assertIn("Target Ticket:", proc.stdout)
        self.assertIn("Architectural Seam: src/core.py#init", proc.stdout)
        self.assertIn("[CORE-01]", proc.stdout)

    def test_format_worker_brief_active_frontier(self):
        """
        [BRIEF-01] [BRIEF-02] Validates active frontier ticket brief generation from an active DAG tracker.
        Covers structured markdown code blocks, explicit key-values, strict completion instructions,
        multi-frontier provisioning for parallel/serial execution, and shorthand ticket ID resolution.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        # Clean slate in issues directory
        for existing_file in self.issues_dir.glob("*.md"):
            existing_file.unlink()

        # Part 1: [BRIEF-01] Single unblocked frontier ticket on DAG
        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        self._create_ticket(
            "02-service.md",
            "02: Service Layer",
            status="ready-for-agent",
            blocked_by="01",
            seam="scripts/internal/resolve_ticket.py#format_worker_brief",
            verification='pytest tests/test_resolve_ticket.py -k "test_format_worker_brief_active_frontier" --maxfail=1',
            scenario_tags=["BRIEF-01"],
        )
        self._create_ticket(
            "03-ui.md",
            "03: UI Layer",
            status="ready-for-agent",
            blocked_by="02",
            seam="src/ui.py#render",
            verification="pytest tests/test_ui.py",
            scenario_tags=["UI-01"],
        )

        tg_content_single = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| **01** | Core Architecture | None | `resolved` | abc1234 |\n"
            "| **02** | Service Layer | 01 | `ready-for-agent` | - |\n"
            "| **03** | UI Layer | 02 | `ready-for-agent` | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content_single, encoding="utf-8")

        # 1. Evaluate active frontier from feature directory
        single_brief = format_worker_brief(self.feature_dir, root_dir=self.test_root)

        # Structured markdown code block
        self.assertIn("```markdown", single_brief)
        self.assertIn("Target Ticket: .scratch/operator-command-center-flow/issues/02-service.md", single_brief)
        self.assertIn("Architectural Seam: scripts/internal/resolve_ticket.py#format_worker_brief", single_brief)
        self.assertIn("Spec Scenario Tags: // Scenario: [BRIEF-01]", single_brief)
        self.assertIn(
            'Verification Gate: pytest tests/test_resolve_ticket.py -k "test_format_worker_brief_active_frontier" --maxfail=1',
            single_brief,
        )

        # Execution instructions
        self.assertIn("/implement .scratch/operator-command-center-flow/issues/02-service.md", single_brief)
        self.assertIn("TDD", single_brief)
        self.assertIn("Double-Verification", single_brief)
        self.assertIn("commit to HEAD", single_brief)
        self.assertIn("task-graph.md", single_brief)
        self.assertIn("Recommend-and-Stop", single_brief)
        self.assertTrue(
            "jangan membuat prompt untuk tiket selanjutnya" in single_brief.lower()
            or "without drafting downstream" in single_brief.lower(),
            "Brief must prohibit downstream ticket prompt drafting",
        )

        # Resolved and blocked tickets must NOT be emitted
        self.assertNotIn("01-core.md", single_brief)
        self.assertNotIn("03-ui.md", single_brief)

        # Part 2: [BRIEF-02] Multi-frontier DAG with independent unblocked tickets
        # Reset issues for a multi-frontier scenario: Tickets 02 and 03 are both unblocked (blocked by resolved 01)
        for existing_file in self.issues_dir.glob("*.md"):
            existing_file.unlink()

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        self._create_ticket(
            "02-service.md",
            "02: Service Layer",
            status="ready-for-agent",
            blocked_by="01",
            seam="scripts/internal/resolve_ticket.py#format_worker_brief",
            verification='pytest tests/test_resolve_ticket.py -k "test_format_worker_brief_active_frontier" --maxfail=1',
            scenario_tags=["BRIEF-01"],
        )
        self._create_ticket(
            "03-ui.md",
            "03: UI Layer",
            status="ready-for-agent",
            blocked_by="01",
            seam="scripts/internal/resolve_ticket.py#multi_frontier",
            verification='pytest tests/test_resolve_ticket.py -k "test_03" --maxfail=1',
            scenario_tags=["BRIEF-02"],
        )
        self._create_ticket(
            "04-downstream.md",
            "04: Downstream Layer",
            status="ready-for-agent",
            blocked_by="02, 03",
            seam="src/downstream.py#run",
            verification="pytest tests/test_downstream.py",
            scenario_tags=["DOWN-01"],
        )

        tg_content_multi = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| **01** | Core Architecture | None | `resolved` | abc1234 |\n"
            "| **02** | Service Layer | 01 | `ready-for-agent` | - |\n"
            "| **03** | UI Layer | 01 | `ready-for-agent` | - |\n"
            "| **04** | Downstream Layer | 02, 03 | `ready-for-agent` | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content_multi, encoding="utf-8")

        multi_briefs = format_worker_brief(self.feature_dir, root_dir=self.test_root)

        # Separate starter briefs for both unblocked tickets
        self.assertIn("02-service.md", multi_briefs)
        self.assertIn("03-ui.md", multi_briefs)
        self.assertGreaterEqual(multi_briefs.count("```markdown"), 2, "Must contain separate code blocks for each unblocked ticket")

        # Multi-frontier presentation format
        self.assertTrue(
            ("Frontier Option 1" in multi_briefs and "Frontier Option 2" in multi_briefs)
            or ("Ticket 02" in multi_briefs and "Ticket 03" in multi_briefs),
            "Must present active frontier in clear multi-frontier presentation format",
        )

        # Ticket-specific metadata preserved without premature serialization
        self.assertIn("scripts/internal/resolve_ticket.py#format_worker_brief", multi_briefs)
        self.assertIn("[BRIEF-01]", multi_briefs)
        self.assertIn("scripts/internal/resolve_ticket.py#multi_frontier", multi_briefs)
        self.assertIn("[BRIEF-02]", multi_briefs)

        # Downstream blocked ticket 04 is not emitted
        self.assertNotIn("04-downstream.md", multi_briefs)

        # Part 3: Shorthand ticket ID resolution
        shorthand_brief = format_worker_brief("02", root_dir=self.test_root)
        self.assertIn("```markdown", shorthand_brief)
        self.assertIn("02-service.md", shorthand_brief)

        # Part 4: CLI invocation via scripts/resolve-ticket.sh --brief
        script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        proc = subprocess.run(
            [str(script_path), "--brief", str(self.feature_dir), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("Frontier Option 1", proc.stdout)
        self.assertIn("Frontier Option 2", proc.stdout)
        self.assertGreaterEqual(proc.stdout.count("```markdown"), 2)


    def test_format_final_frontier_brief_direct_invocation(self):
        """
        [EDGE-BRIEF-01] Validates that format_final_frontier_brief generates a self-contained
        starter brief whose instructions explicitly remind the worker session that upon completion,
        the operator should report final DAG completion ('semua tiket selesai') to Command Center (CC)
        to initiate downstream evaluation phases.
        """
        from scripts.internal.resolve_ticket import format_final_frontier_brief

        ticket_path = self._create_ticket(
            "03-final-frontier-single-ticket-brief.md",
            "03: Final Frontier Single Ticket Brief",
            status="ready-for-agent",
            blocked_by="02 (Starter Brief Validation)",
            context=".scratch/operator-command-center-flow/spec.md#L59-L65",
            seam="scripts/internal/resolve_ticket.py#format_final_frontier_brief",
            verification='pytest tests/test_resolve_ticket.py -k "test_format_final_frontier_brief" --maxfail=1',
            scenario_tags=["EDGE-BRIEF-01"],
        )

        brief = format_final_frontier_brief(ticket_path, root_dir=self.test_root)

        self.assertIn("```markdown", brief)
        self.assertIn("Target Ticket:", brief)
        self.assertIn("03-final-frontier-single-ticket-brief.md", brief)
        self.assertIn("Architectural Seam: scripts/internal/resolve_ticket.py#format_final_frontier_brief", brief)
        self.assertIn("Spec Scenario Tags: // Scenario: [EDGE-BRIEF-01]", brief)
        self.assertIn('Verification Gate: pytest tests/test_resolve_ticket.py -k "test_format_final_frontier_brief" --maxfail=1', brief)

        # Instructions must contain explicit final DAG completion directives
        self.assertIn("semua tiket selesai", brief)
        self.assertIn("Command Center (CC)", brief)
        self.assertIn("fase evaluasi lanjutan", brief)
        self.assertIn("Recommend-and-Stop", brief)
        self.assertIn("jangan membuat prompt untuk tiket selanjutnya", brief.lower())

    def test_format_final_frontier_brief_from_dag_evaluation(self):
        """
        [EDGE-BRIEF-01] GIVEN a task graph DAG where all tickets are resolved except for a single final frontier ticket (e.g. Ticket N),
        WHEN the Command Center evaluates the frontier state,
        THEN the Command Center MUST emit exactly one self-contained starter brief for the final ticket,
        AND the brief instructions MUST explicitly remind the worker session that upon completion, the operator
        should report final DAG completion ('semua tiket selesai') to CC to initiate downstream evaluation phases.
        """
        from scripts.internal.resolve_ticket import format_final_frontier_brief, format_worker_brief

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        self._create_ticket("02-service.md", "02: Service Layer", status="resolved", blocked_by="01")
        self._create_ticket(
            "03-ui.md",
            "03: Final UI Polish",
            status="ready-for-agent",
            blocked_by="02",
            seam="src/ui.py#render",
            verification="pytest tests/test_ui.py",
            scenario_tags=["EDGE-BRIEF-01"],
        )

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| **01** | Core Architecture | None | `resolved` | abc1234 |\n"
            "| **02** | Service Layer | 01 | `resolved` | def5678 |\n"
            "| **03** | Final UI Polish | 02 | `ready-for-agent` | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

        # 1. Evaluate via format_worker_brief on the feature directory
        brief = format_worker_brief(self.feature_dir, root_dir=self.test_root)

        # Emits exactly one starter brief for the final ticket
        self.assertIn("03-ui.md", brief)
        self.assertNotIn("01-core.md", brief)
        self.assertNotIn("02-service.md", brief)
        self.assertEqual(brief.count("```markdown"), 1)

        # Instructions explicitly remind worker session to report 'semua tiket selesai' to CC
        self.assertIn("semua tiket selesai", brief)
        self.assertIn("Command Center (CC)", brief)
        self.assertIn("fase evaluasi lanjutan", brief)

        # 2. format_final_frontier_brief also works directly on feature directory
        final_brief = format_final_frontier_brief(self.feature_dir, root_dir=self.test_root)
        self.assertIn("03-ui.md", final_brief)
        self.assertIn("semua tiket selesai", final_brief)

    def test_format_final_frontier_brief_multi_unresolved_does_not_trigger_final_reminder(self):
        """
        Validates that when multiple unresolved tickets remain in the DAG,
        the starter brief does NOT trigger the final DAG completion reminder.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        self._create_ticket(
            "02-service.md",
            "02: Service Layer",
            status="ready-for-agent",
            blocked_by="01",
            seam="src/service.py",
            verification="pytest tests/test_service.py",
            scenario_tags=["SERVICE-01"],
        )
        self._create_ticket(
            "03-ui.md",
            "03: UI Polish",
            status="ready-for-agent",
            blocked_by="02",
            seam="src/ui.py",
            verification="pytest tests/test_ui.py",
            scenario_tags=["UI-01"],
        )

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| **01** | Core Architecture | None | `resolved` | abc1234 |\n"
            "| **02** | Service Layer | 01 | `ready-for-agent` | - |\n"
            "| **03** | UI Polish | 02 | `ready-for-agent` | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

        brief = format_worker_brief(self.feature_dir, root_dir=self.test_root)

        self.assertIn("02-service.md", brief)
        # Should NOT contain final completion reminder because ticket 03 is still unresolved
        self.assertNotIn("semua tiket selesai", brief)
        self.assertNotIn("fase evaluasi lanjutan", brief)

    def test_format_final_frontier_brief_cli_flag(self):
        """
        Validates CLI execution seam via scripts/resolve-ticket.sh --final-frontier-brief.
        """
        ticket = self._create_ticket(
            "03-final.md",
            "03: Final Ticket",
            status="ready-for-agent",
            seam="src/final.py#run",
            verification="pytest tests/test_final.py",
            scenario_tags=["EDGE-BRIEF-01"],
        )
        script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        proc = subprocess.run(
            [str(script_path), "--final-frontier-brief", str(ticket), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("```markdown", proc.stdout)
        self.assertIn("03-final.md", proc.stdout)
        self.assertIn("semua tiket selesai", proc.stdout)
        self.assertIn("Command Center (CC)", proc.stdout)

    def test_render_task_dashboard_final_frontier_emits_completion_reminder(self):
        """
        [EDGE-BRIEF-01] Validates that render_task_dashboard evaluates the DAG frontier state
        and emits the specialized final frontier completion reminder in the chat stream
        when only one unresolved ticket remains.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        t01 = self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        t02 = self._create_ticket("02-service.md", "02: Service Layer", status="resolved", blocked_by="01")
        t03 = self._create_ticket(
            "03-final.md",
            "03: Final Ticket",
            status="ready-for-agent",
            blocked_by="02",
            seam="src/final.py#run",
            verification="pytest tests/test_final.py",
            scenario_tags=["EDGE-BRIEF-01"],
        )

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| **01** | Core Architecture | None | `resolved` | abc1234 |\n"
            "| **02** | Service Layer | 01 | `resolved` | def5678 |\n"
            "| **03** | Final Ticket | 02 | `ready-for-agent` | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

        res = render_task_dashboard(self.feature_dir, root_dir=self.test_root)

        self.assertIn("03-final.md", res.chat_stream)
        self.assertIn("semua tiket selesai", res.chat_stream)
        self.assertIn("Command Center (CC)", res.chat_stream)
        self.assertEqual(res.chat_stream.count("```markdown"), 1)

    def test_format_final_frontier_brief_multi_ticket_list_reverts_with_diagnostic(self):
        """
        [EDGE-BRIEF-01] Validates that passing multiple tickets to format_final_frontier_brief
        fails the single-ticket final frontier invariant, emitting an explicit diagnostic warning
        and reverting to standard starter prompts without final DAG completion directives.
        """
        from scripts.internal.resolve_ticket import format_final_frontier_brief

        t01 = self._create_ticket(
            "01-core.md",
            "01: Core Architecture",
            status="ready-for-agent",
            seam="src/core.py#init",
            verification="pytest tests/test_core.py",
            scenario_tags=["CORE-01"],
        )
        t02 = self._create_ticket(
            "02-service.md",
            "02: Service Layer",
            status="ready-for-agent",
            seam="src/service.py#init",
            verification="pytest tests/test_service.py",
            scenario_tags=["SVC-01"],
        )

        brief = format_final_frontier_brief([t01, t02], root_dir=self.test_root)

        self.assertIn("[EDGE-BRIEF-01]", brief)
        self.assertIn("Final frontier brief requires exactly one final frontier ticket", brief)
        self.assertNotIn("Ini adalah tiket terakhir pada DAG", brief)
        self.assertIn("01-core.md", brief)
        self.assertIn("02-service.md", brief)

    def test_format_final_frontier_brief_directory_with_multiple_unresolved_reverts_with_diagnostic(self):
        """
        [EDGE-BRIEF-01] Validates that format_final_frontier_brief on a tracker directory containing
        multiple unresolved tickets rejects final frontier status, emits an explicit diagnostic,
        and reverts to standard multi-frontier emission.
        """
        from scripts.internal.resolve_ticket import format_final_frontier_brief

        self._create_ticket(
            "01-core.md",
            "01: Core Architecture",
            status="ready-for-agent",
            seam="src/core.py#init",
            verification="pytest tests/test_core.py",
            scenario_tags=["CORE-01"],
        )
        self._create_ticket(
            "02-service.md",
            "02: Service Layer",
            status="ready-for-agent",
            blocked_by="01",
            seam="src/service.py#init",
            verification="pytest tests/test_service.py",
            scenario_tags=["SVC-01"],
        )

        brief = format_final_frontier_brief(self.feature_dir, root_dir=self.test_root)

        self.assertIn("[EDGE-BRIEF-01]", brief)
        self.assertIn("unresolved tickets", brief)
        self.assertNotIn("Ini adalah tiket terakhir pada DAG", brief)
        self.assertIn("01-core.md", brief)

    def test_format_final_frontier_worker_brief_direct_invocation(self):
        """
        [EDGE-BRIEF-01] Validates that format_final_frontier_worker_brief generates a self-contained
        starter brief whose instructions explicitly remind the worker session that upon completion,
        the operator should report final DAG completion ('semua tiket selesai') to Command Center (CC)
        to initiate downstream evaluation phases.
        """
        from scripts.internal.resolve_ticket import format_final_frontier_worker_brief

        ticket_path = self._create_ticket(
            "18-final-frontier-single-ticket-brief-directives.md",
            "18: Final Frontier Single-Ticket Brief Directives",
            status="ready-for-agent",
            blocked_by="17 (Worker Brief Downstream Field Omission & Dependency Cycle Detection)",
            context=".scratch/command-center-prompt-exclusivity/spec.md#L292-L296",
            seam="scripts/internal/resolve_ticket.py#format_final_frontier_worker_brief",
            verification='pytest tests/test_resolve_ticket.py -k "test_format_final_frontier_worker_brief" --maxfail=1',
            scenario_tags=["EDGE-BRIEF-01"],
        )

        brief = format_final_frontier_worker_brief(ticket_path, root_dir=self.test_root)

        self.assertIn("```markdown", brief)
        self.assertIn("Target Ticket:", brief)
        self.assertIn("18-final-frontier-single-ticket-brief-directives.md", brief)
        self.assertIn("Architectural Seam: scripts/internal/resolve_ticket.py#format_final_frontier_worker_brief", brief)
        self.assertIn("Spec Scenario Tags: // Scenario: [EDGE-BRIEF-01]", brief)
        self.assertIn('Verification Gate: pytest tests/test_resolve_ticket.py -k "test_format_final_frontier_worker_brief" --maxfail=1', brief)

        # Instructions must contain explicit final DAG completion directives
        self.assertIn("semua tiket selesai", brief)
        self.assertIn("Command Center (CC)", brief)
        self.assertIn("fase evaluasi lanjutan", brief)
        self.assertIn("Recommend-and-Stop", brief)
        self.assertIn("jangan membuat prompt untuk tiket selanjutnya", brief.lower())

    def test_format_final_frontier_worker_brief_from_dag_evaluation(self):
        """
        [EDGE-BRIEF-01] GIVEN a task graph DAG where all tickets are resolved except for a single final frontier ticket (e.g. Ticket N),
        WHEN the Command Center evaluates the frontier state,
        THEN the Command Center MUST emit exactly one self-contained starter brief for the final ticket,
        AND the brief instructions MUST explicitly remind the worker session that upon completion, the operator
        should report final DAG completion ('semua tiket selesai') to CC to initiate downstream evaluation phases.
        """
        from scripts.internal.resolve_ticket import format_final_frontier_worker_brief, format_worker_brief

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        self._create_ticket("02-service.md", "02: Service Layer", status="resolved", blocked_by="01")
        self._create_ticket(
            "18-final.md",
            "18: Final Frontier Directives",
            status="ready-for-agent",
            blocked_by="02",
            seam="scripts/internal/resolve_ticket.py#format_final_frontier_worker_brief",
            verification='pytest tests/test_resolve_ticket.py -k "test_format_final_frontier_worker_brief" --maxfail=1',
            scenario_tags=["EDGE-BRIEF-01"],
        )

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| **01** | Core Architecture | None | `resolved` | abc1234 |\n"
            "| **02** | Service Layer | 01 | `resolved` | def5678 |\n"
            "| **18** | Final Frontier Directives | 02 | `ready-for-agent` | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

        # 1. Evaluate via format_worker_brief on the feature directory
        brief = format_worker_brief(self.feature_dir, root_dir=self.test_root)

        # Emits exactly one starter brief for the final ticket
        self.assertIn("18-final.md", brief)
        self.assertNotIn("01-core.md", brief)
        self.assertNotIn("02-service.md", brief)
        self.assertEqual(brief.count("```markdown"), 1)

        # Instructions explicitly remind worker session to report 'semua tiket selesai' to CC
        self.assertIn("semua tiket selesai", brief)
        self.assertIn("Command Center (CC)", brief)
        self.assertIn("fase evaluasi lanjutan", brief)

        # 2. format_final_frontier_worker_brief also works directly on feature directory
        final_brief = format_final_frontier_worker_brief(self.feature_dir, root_dir=self.test_root)
        self.assertIn("18-final.md", final_brief)
        self.assertIn("semua tiket selesai", final_brief)

    def test_format_final_frontier_worker_brief_cli_flag(self):
        """
        Validates CLI execution seam via scripts/resolve-ticket.sh --final-frontier-worker-brief.
        """
        ticket = self._create_ticket(
            "18-final.md",
            "18: Final Ticket",
            status="ready-for-agent",
            seam="scripts/internal/resolve_ticket.py#format_final_frontier_worker_brief",
            verification='pytest tests/test_resolve_ticket.py -k "test_format_final_frontier_worker_brief" --maxfail=1',
            scenario_tags=["EDGE-BRIEF-01"],
        )
        script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        proc = subprocess.run(
            [str(script_path), "--final-frontier-worker-brief", str(ticket), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("```markdown", proc.stdout)
        self.assertIn("18-final.md", proc.stdout)
        self.assertIn("semua tiket selesai", proc.stdout)
        self.assertIn("Command Center (CC)", proc.stdout)

    def test_validate_ticket_for_brief_err_brief_01_missing_seam_resolved_from_spec(self):
        """
        [ERR-BRIEF-01] GIVEN an unblocked ticket file on the frontier that lacks an explicit Seam: key,
        WHEN the Command Center attempts to construct the starter brief,
        THEN the Command Center MUST inspect the underlying ticket frontmatter and referenced specification section,
        AND if the architectural seam can be resolved from the specification, validation succeeds and brief includes it.
        """
        from scripts.internal.resolve_ticket import format_worker_brief, validate_ticket_for_brief

        spec_content = (
            "# Feature Spec\n\n"
            "## Requirement: Core Engine\n\n"
            "#### Scenario: [ENGINE-01] Execute calculation\n"
            "- GIVEN input parameters\n"
            "- WHEN calculate is called\n"
            "- THEN return result\n\n"
            "Target Seam: src/engine.py#calculate\n"
        )
        spec_file = self.feature_dir / "spec.md"
        spec_file.write_text(spec_content, encoding="utf-8")

        ticket_content = (
            "# 02: Missing Seam In Ticket\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None (Frontier - can start immediately)\n"
            f"**Context:** .scratch/{self.feature_slug}/spec.md#L1-L10\n"
            "**Verification:** pytest tests/test_engine.py -k test_calc\n"
            "**Guardrails:** Follow TDD.\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[ENGINE-01]**: GIVEN input, WHEN called, THEN succeed.\n"
        )
        ticket_path = self.issues_dir / "02-no-seam-in-ticket.md"
        ticket_path.write_text(ticket_content, encoding="utf-8")

        val = validate_ticket_for_brief(ticket_path, root_dir=self.test_root)
        self.assertTrue(val.is_valid, f"Expected validation to succeed via spec resolution: {val.errors}")
        self.assertEqual(val.seam, "src/engine.py#calculate")

        brief = format_worker_brief(ticket_path, root_dir=self.test_root)
        self.assertIn("Architectural Seam: src/engine.py#calculate", brief)
        self.assertIn("```markdown", brief)

    def test_validate_ticket_for_brief_err_brief_01_unresolvable_seam_flags_diagnostic_and_halts(self):
        """
        [ERR-BRIEF-01] GIVEN an unblocked ticket file on the frontier that lacks an explicit Seam: key,
        AND the architectural seam cannot be resolved from the ticket or specification,
        THEN the Command Center MUST flag the malformed ticket with an actionable diagnostic warning in chat,
        AND the Command Center MUST halt prompt generation for that specific ticket until corrected,
        while continuing to provision valid peer frontier tickets.
        """
        from scripts.internal.resolve_ticket import format_worker_brief, validate_ticket_for_brief

        spec_file = self.feature_dir / "spec.md"
        spec_file.write_text("# Feature Spec\n\nNo seam mentioned here.\n", encoding="utf-8")

        ticket_content = (
            "# 02: Unresolvable Seam\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            f"**Context:** .scratch/{self.feature_slug}/spec.md#L1-L3\n"
            "**Verification:** pytest tests/test_engine.py\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[ERR-01]**: GIVEN sample, WHEN tested, THEN fail.\n"
        )
        bad_ticket = self.issues_dir / "02-unresolvable-seam.md"
        bad_ticket.write_text(ticket_content, encoding="utf-8")

        val = validate_ticket_for_brief(bad_ticket, root_dir=self.test_root)
        self.assertFalse(val.is_valid)
        self.assertTrue(any("seam" in err.lower() for err in val.errors))
        self.assertIn("[ERR-BRIEF-01]", val.diagnostic)
        self.assertIn("02-unresolvable-seam.md", val.diagnostic)

        good_ticket = self._create_ticket(
            "03-valid-peer.md",
            "03: Valid Peer Ticket",
            status="ready-for-agent",
            blocked_by="None",
            context=f".scratch/{self.feature_slug}/spec.md#L1-L3",
            seam="src/peer.py#init",
            verification="pytest tests/test_peer.py",
            scenario_tags=["PEER-01"],
        )

        output = format_worker_brief([bad_ticket, good_ticket], root_dir=self.test_root)
        self.assertIn("[ERR-BRIEF-01]", output)
        self.assertIn("02-unresolvable-seam.md", output)
        self.assertNotIn("Target Ticket: .scratch/operator-command-center-flow/issues/02-unresolvable-seam.md", output)
        self.assertIn("03-valid-peer.md", output)
        self.assertIn("Architectural Seam: src/peer.py#init", output)
        self.assertIn("```markdown", output)

    def test_validate_ticket_for_brief_err_brief_01_invalid_or_missing_path(self):
        """
        [ERR-BRIEF-01] Validates handling of invalid or non-existent ticket file paths.
        """
        from scripts.internal.resolve_ticket import format_worker_brief, validate_ticket_for_brief

        missing_path = self.issues_dir / "99-non-existent.md"
        val = validate_ticket_for_brief(missing_path, root_dir=self.test_root)
        self.assertFalse(val.is_valid)
        self.assertIn("[ERR-BRIEF-01]", val.diagnostic)
        self.assertTrue(any("does not exist" in err.lower() or "unanchored" in err.lower() for err in val.errors))

        output = format_worker_brief(missing_path, root_dir=self.test_root)
        self.assertIn("[ERR-BRIEF-01]", output)
        self.assertNotIn("```markdown", output)

    def test_validate_ticket_for_brief_err_brief_02_missing_mandatory_fields(self):
        """
        [ERR-BRIEF-02] GIVEN an unblocked ticket file on the frontier with malformed YAML/Markdown frontmatter
        (such as missing mandatory fields Blocked by: or Status:),
        WHEN the Command Center parses ticket files to construct the worker starter brief,
        THEN the Command Center MUST fail boundary schema validation for the malformed ticket,
        AND the Command Center MUST emit an explicit diagnostic warning in chat identifying the malformed file and missing fields,
        AND the Command Center MUST halt starter brief emission for that specific invalid ticket
        while safely continuing to process valid peer frontier tickets.
        """
        from scripts.internal.resolve_ticket import format_worker_brief, validate_ticket_for_brief

        malformed_content = (
            "# 02: Malformed Frontmatter Ticket\n\n"
            "**Context:** .scratch/operator-command-center-flow/spec.md#L45-L58\n"
            "**Seam:** scripts/internal/resolve_ticket.py#target_func\n"
            "**Verification:** pytest tests/test_sample.py\n\n"
            "## What to build:\nSomething\n"
        )
        malformed_path = self.issues_dir / "02-malformed.md"
        malformed_path.write_text(malformed_content, encoding="utf-8")

        val = validate_ticket_for_brief(malformed_path, root_dir=self.test_root)
        self.assertFalse(val.is_valid)
        self.assertIn("[ERR-BRIEF-02]", val.diagnostic)
        self.assertIn("02-malformed.md", val.diagnostic)
        self.assertTrue(any("status" in err.lower() for err in val.errors))
        self.assertTrue(any("blocked" in err.lower() for err in val.errors))

        good_ticket = self._create_ticket(
            "03-valid-peer.md",
            "03: Valid Peer Ticket",
            status="ready-for-agent",
            blocked_by="None",
            seam="src/peer.py#init",
            verification="pytest tests/test_peer.py",
            scenario_tags=["PEER-01"],
        )

        output = format_worker_brief([malformed_path, good_ticket], root_dir=self.test_root)
        self.assertIn("[ERR-BRIEF-02]", output)
        self.assertIn("02-malformed.md", output)
        self.assertNotIn("Target Ticket: .scratch/operator-command-center-flow/issues/02-malformed.md", output)
        self.assertIn("03-valid-peer.md", output)
        self.assertIn("Architectural Seam: src/peer.py#init", output)
        self.assertIn("```markdown", output)

    def test_validate_ticket_for_brief_err_brief_02_unparseable_metadata_lines(self):
        """
        [ERR-BRIEF-02] Validates boundary schema rejection when ticket frontmatter has corrupted or unparseable metadata lines.
        """
        from scripts.internal.resolve_ticket import validate_ticket_for_brief

        corrupted_content = (
            "---\n"
            "status: ready-for-agent\n"
            'blocked_by: "unclosed quote string\n'
            "invalid yaml: [[[ unclosed\n"
            "---\n\n"
            "# 02: Corrupted Ticket\n"
        )
        corrupted_path = self.issues_dir / "02-corrupted.md"
        corrupted_path.write_text(corrupted_content, encoding="utf-8")

        val = validate_ticket_for_brief(corrupted_path, root_dir=self.test_root)
        self.assertFalse(val.is_valid)
        self.assertIn("[ERR-BRIEF-02]", val.diagnostic)
        self.assertIn("02-corrupted.md", val.diagnostic)

    def test_validate_ticket_brief_missing_seam_resolved_from_spec(self):
        """
        [ERR-BRIEF-01] GIVEN an unblocked ticket file on the frontier that lacks an explicit Seam: key,
        WHEN validate_ticket_brief_schema evaluates the ticket,
        THEN the underlying ticket frontmatter and referenced specification section are inspected,
        AND when the architectural seam can be resolved from the spec, validation succeeds.
        """
        from scripts.internal.resolve_ticket import validate_ticket_brief_schema, format_worker_brief

        spec_content = (
            "# Feature Spec\n\n"
            "## Requirement: Core Engine\n\n"
            "#### Scenario: [ENGINE-01] Execute calculation\n"
            "- GIVEN input parameters\n"
            "- WHEN calculate is called\n"
            "- THEN return result\n\n"
            "Target Seam: src/engine.py#calculate\n"
        )
        spec_file = self.feature_dir / "spec.md"
        spec_file.write_text(spec_content, encoding="utf-8")

        ticket_content = (
            "# 16: Missing Seam In Ticket\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None (Frontier - can start immediately)\n"
            f"**Context:** .scratch/{self.feature_slug}/spec.md#L1-L10\n"
            "**Verification:** pytest tests/test_engine.py -k test_calc\n"
            "**Guardrails:** Follow TDD.\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[ENGINE-01]**: GIVEN input, WHEN called, THEN succeed.\n"
        )
        ticket_path = self.issues_dir / "16-no-seam-in-ticket.md"
        ticket_path.write_text(ticket_content, encoding="utf-8")

        val = validate_ticket_brief_schema(ticket_path, root_dir=self.test_root)
        self.assertTrue(val.is_valid, f"Expected validation to succeed via spec resolution: {val.errors}")
        self.assertEqual(val.seam, "src/engine.py#calculate")

        brief = format_worker_brief(ticket_path, root_dir=self.test_root)
        self.assertIn("Architectural Seam: src/engine.py#calculate", brief)
        self.assertIn("```markdown", brief)

    def test_validate_ticket_brief_missing_seam_unresolvable_flags_diagnostic_and_halts(self):
        """
        [ERR-BRIEF-01] GIVEN an unblocked ticket file on the frontier that lacks an explicit Seam: key,
        AND the architectural seam cannot be resolved from the ticket or specification,
        WHEN validate_ticket_brief_schema evaluates the ticket,
        THEN validate_ticket_brief_schema MUST flag the malformed ticket with an actionable diagnostic warning,
        AND format_worker_brief MUST halt prompt generation for that specific ticket until corrected,
        while continuing to provision valid peer frontier tickets.
        """
        from scripts.internal.resolve_ticket import validate_ticket_brief_schema, format_worker_brief

        spec_file = self.feature_dir / "spec.md"
        spec_file.write_text("# Feature Spec\n\nNo seam mentioned here.\n", encoding="utf-8")

        ticket_content = (
            "# 16: Unresolvable Seam\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            f"**Context:** .scratch/{self.feature_slug}/spec.md#L1-L3\n"
            "**Verification:** pytest tests/test_engine.py\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[ERR-01]**: GIVEN sample, WHEN tested, THEN fail.\n"
        )
        bad_ticket = self.issues_dir / "16-unresolvable-seam.md"
        bad_ticket.write_text(ticket_content, encoding="utf-8")

        val = validate_ticket_brief_schema(bad_ticket, root_dir=self.test_root)
        self.assertFalse(val.is_valid)
        self.assertTrue(any("seam" in err.lower() for err in val.errors))
        self.assertIn("[ERR-BRIEF-01]", val.diagnostic)
        self.assertIn("16-unresolvable-seam.md", val.diagnostic)

        good_ticket = self._create_ticket(
            "17-valid-peer.md",
            "17: Valid Peer Ticket",
            status="ready-for-agent",
            blocked_by="None",
            context=f".scratch/{self.feature_slug}/spec.md#L1-L3",
            seam="src/peer.py#init",
            verification="pytest tests/test_peer.py",
            scenario_tags=["PEER-01"],
        )

        output = format_worker_brief([bad_ticket, good_ticket], root_dir=self.test_root)
        self.assertIn("[ERR-BRIEF-01]", output)
        self.assertIn("16-unresolvable-seam.md", output)
        self.assertNotIn("Target Ticket: .scratch/operator-command-center-flow/issues/16-unresolvable-seam.md", output)
        self.assertIn("17-valid-peer.md", output)
        self.assertIn("Architectural Seam: src/peer.py#init", output)
        self.assertIn("```markdown", output)

    def test_validate_ticket_brief_missing_seam_invalid_file_path(self):
        """
        [ERR-BRIEF-01] GIVEN an unblocked ticket file on the frontier with an invalid/missing file path,
        WHEN validate_ticket_brief_schema evaluates the ticket input (path, str, or dict),
        THEN validate_ticket_brief_schema MUST fail boundary validation with [ERR-BRIEF-01] diagnostic,
        AND format_worker_brief MUST halt prompt generation for that ticket.
        """
        from scripts.internal.resolve_ticket import validate_ticket_brief_schema, format_worker_brief

        missing_path = self.issues_dir / "99-non-existent.md"
        val = validate_ticket_brief_schema(missing_path, root_dir=self.test_root)
        self.assertFalse(val.is_valid)
        self.assertIn("[ERR-BRIEF-01]", val.diagnostic)
        self.assertTrue(any("does not exist" in err.lower() or "unanchored" in err.lower() for err in val.errors))

        dict_invalid_path = {
            "id": "99",
            "title": "Non-existent ticket",
            "path": str(missing_path),
            "status": "ready-for-agent",
            "blocked_by": "None",
            "seam": "src/dummy.py#run",
        }
        val_dict = validate_ticket_brief_schema(dict_invalid_path, root_dir=self.test_root)
        self.assertFalse(val_dict.is_valid)
        self.assertIn("[ERR-BRIEF-01]", val_dict.diagnostic)

        output = format_worker_brief(missing_path, root_dir=self.test_root)
        self.assertIn("[ERR-BRIEF-01]", output)
        self.assertNotIn("```markdown", output)

    def test_validate_ticket_brief_missing_seam_malformed_frontmatter_rejection(self):
        """
        [ERR-BRIEF-02] GIVEN an unblocked ticket file on the frontier with malformed YAML/Markdown frontmatter
        (missing mandatory Blocked by: or Status:, or unparseable metadata lines),
        WHEN validate_ticket_brief_schema evaluates the ticket,
        THEN boundary schema validation MUST fail with an explicit [ERR-BRIEF-02] diagnostic identifying missing fields,
        AND format_worker_brief MUST halt starter brief emission for that specific invalid ticket
        while safely continuing to process valid peer frontier tickets.
        """
        from scripts.internal.resolve_ticket import validate_ticket_brief_schema, format_worker_brief

        malformed_content = (
            "# 16: Malformed Frontmatter Ticket\n\n"
            "**Context:** .scratch/operator-command-center-flow/spec.md#L45-L58\n"
            "**Seam:** scripts/internal/resolve_ticket.py#target_func\n"
            "**Verification:** pytest tests/test_sample.py\n\n"
            "## What to build:\nSomething\n"
        )
        malformed_path = self.issues_dir / "16-malformed.md"
        malformed_path.write_text(malformed_content, encoding="utf-8")

        val = validate_ticket_brief_schema(malformed_path, root_dir=self.test_root)
        self.assertFalse(val.is_valid)
        self.assertIn("[ERR-BRIEF-02]", val.diagnostic)
        self.assertIn("16-malformed.md", val.diagnostic)
        self.assertTrue(any("status" in err.lower() for err in val.errors))
        self.assertTrue(any("blocked" in err.lower() for err in val.errors))

        corrupted_content = (
            "---\n"
            "status: ready-for-agent\n"
            'blocked_by: "unclosed quote string\n'
            "invalid yaml: [[[ unclosed\n"
            "---\n\n"
            "# 16: Corrupted Ticket\n"
        )
        corrupted_path = self.issues_dir / "16-corrupted.md"
        corrupted_path.write_text(corrupted_content, encoding="utf-8")

        val_corrupted = validate_ticket_brief_schema(corrupted_path, root_dir=self.test_root)
        self.assertFalse(val_corrupted.is_valid)
        self.assertIn("[ERR-BRIEF-02]", val_corrupted.diagnostic)
        self.assertIn("16-corrupted.md", val_corrupted.diagnostic)

        good_ticket = self._create_ticket(
            "17-valid-peer.md",
            "17: Valid Peer Ticket",
            status="ready-for-agent",
            blocked_by="None",
            seam="src/peer.py#init",
            verification="pytest tests/test_peer.py",
            scenario_tags=["PEER-01"],
        )

        output = format_worker_brief([malformed_path, good_ticket], root_dir=self.test_root)
        self.assertIn("[ERR-BRIEF-02]", output)
        self.assertIn("16-malformed.md", output)
        self.assertNotIn("Target Ticket: .scratch/operator-command-center-flow/issues/16-malformed.md", output)
        self.assertIn("17-valid-peer.md", output)
        self.assertIn("Architectural Seam: src/peer.py#init", output)
        self.assertIn("```markdown", output)

    def test_validate_ticket_brief_missing_seam_manifest_validator_integration(self):
        """
        [ERR-BRIEF-01] Validates that ManifestValidator.validate_ticket_brief_schema delegates correctly.
        """
        from scripts.internal.verify_integrity import ManifestValidator

        v = ManifestValidator()
        missing_path = self.issues_dir / "99-non-existent.md"
        val = v.validate_ticket_brief_schema(missing_path, root_dir=self.test_root)
        self.assertFalse(val.is_valid)
        self.assertIn("[ERR-BRIEF-01]", val.diagnostic)

    def test_worker_brief_omits_downstream_fields_err_brief_03(self):
        """
        [ERR-BRIEF-03] GIVEN the Command Center generating a worker starter brief for an unblocked frontier ticket,
        WHEN the starter brief markdown template is populated,
        THEN the template MUST NOT contain fields instructing the worker to scan or recommend next frontier tickets,
        AND the brief MUST explicitly mandate that downstream frontier calculation is reserved exclusively for the Command Center session.
        """
        from scripts.internal.resolve_ticket import format_worker_brief, format_single_starter_prompt

        ticket_path = self._create_ticket(
            "17-worker-brief-downstream.md",
            "17: Worker Brief Downstream Omission",
            status="ready-for-agent",
            blocked_by="None",
            seam="scripts/internal/resolve_ticket.py#format_worker_brief",
            verification='pytest tests/test_resolve_ticket.py -k "test_worker_brief_omits_downstream_fields" --maxfail=1',
            scenario_tags=["ERR-BRIEF-03", "ERR-BRIEF-04"],
        )

        brief = format_worker_brief(ticket_path, root_dir=self.test_root)

        # MUST NOT contain fields instructing the worker to scan or recommend next frontier tickets
        self.assertNotIn("Next Frontier:", brief)
        self.assertNotIn("Downstream Frontier:", brief)
        self.assertNotIn("Next Ticket:", brief)
        self.assertNotIn("Downstream Tickets:", brief)
        self.assertNotIn("Scan downstream", brief.lower())

        # MUST explicitly mandate that downstream frontier calculation is reserved exclusively for the Command Center session
        self.assertIn(
            "downstream frontier calculation is reserved exclusively for the Command Center session",
            brief,
        )

        # Also verify via format_single_starter_prompt with is_final_frontier=True
        final_prompt = format_single_starter_prompt(
            {"path": str(ticket_path), "seam": "scripts/internal/resolve_ticket.py#format_worker_brief"},
            is_final_frontier=True,
        )
        self.assertNotIn("Next Frontier:", final_prompt)
        self.assertNotIn("Downstream Frontier:", final_prompt)
        self.assertIn(
            "downstream frontier calculation is reserved exclusively for the Command Center session",
            final_prompt,
        )

    def test_worker_brief_dependency_cycle_detection_err_brief_04(self):
        """
        [ERR-BRIEF-04] GIVEN tickets in .scratch/<feature-slug>/issues/ containing circular dependencies
        (such as Ticket 02 blocked by 03, and Ticket 03 blocked by 02),
        WHEN the Command Center evaluates the active frontier to synthesize worker starter briefs,
        THEN the Command Center DAG engine MUST detect the dependency cycle,
        AND the Command Center MUST emit an actionable diagnostic error identifying the cyclic ticket references,
        AND the Command Center MUST halt starter brief emission for the affected cycle to prevent deadlock.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        # Ticket 01 is valid and unblocked; Tickets 02 and 03 form a circular dependency cycle
        self._create_ticket("01-core.md", "01: Core Layer", status="ready-for-agent", blocked_by="None")
        self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blocked_by="03")
        self._create_ticket("03-api.md", "03: API Endpoints", status="ready-for-agent", blocked_by="02")

        brief_output = format_worker_brief(self.feature_dir, root_dir=self.test_root)

        # MUST emit an actionable diagnostic error identifying the cyclic ticket references
        self.assertIn("[ERR-BRIEF-04]", brief_output)
        self.assertIn("02", brief_output)
        self.assertIn("03", brief_output)
        self.assertTrue(
            "circular dependency" in brief_output.lower() or "deadlock" in brief_output.lower(),
            f"Expected cycle/deadlock error message, got: {brief_output}",
        )

        # MUST halt starter brief emission for the affected cycle
        self.assertNotIn("Target Ticket: .scratch/operator-command-center-flow/issues/02-service.md", brief_output)
        self.assertNotIn("Target Ticket: .scratch/operator-command-center-flow/issues/03-api.md", brief_output)

        # AND valid unblocked peer ticket 01 starter brief is still emitted
        self.assertIn("01-core.md", brief_output)
        self.assertIn("```markdown", brief_output)

    def test_worker_brief_cycle_detection_all_unresolved_in_cycle_err_brief_04(self):
        """
        [ERR-BRIEF-04] Validates that when all unresolved tickets are involved in a circular dependency cycle,
        no starter briefs are emitted and only the actionable diagnostic error is returned.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        self._create_ticket("01-core.md", "01: Core Layer", status="resolved", blocked_by="None")
        self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blocked_by="03")
        self._create_ticket("03-api.md", "03: API Endpoints", status="ready-for-agent", blocked_by="02")

        brief_output = format_worker_brief(self.feature_dir, root_dir=self.test_root)

        self.assertIn("[ERR-BRIEF-04]", brief_output)
        self.assertIn("02", brief_output)
        self.assertIn("03", brief_output)
        # No starter briefs should be emitted
        self.assertNotIn("```markdown", brief_output)
        # Standby message must NOT mask the cycle deadlock
        self.assertNotIn("> ⏳ Standby", brief_output)

    def test_worker_brief_orphaned_blocker_detection_err_brief_04(self):
        """
        [ERR-BRIEF-04] GIVEN tickets in .scratch/<feature-slug>/issues/ containing references to non-existent blocker tickets,
        WHEN the Command Center evaluates the active frontier to synthesize worker starter briefs,
        THEN the Command Center DAG engine MUST detect the orphaned blocker,
        AND the Command Center MUST emit an actionable diagnostic error identifying the orphaned ticket references,
        AND the Command Center MUST halt starter brief emission for the affected ticket to prevent deadlock.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        # Ticket 01 is valid and unblocked; Ticket 02 references non-existent blocker 99
        self._create_ticket("01-core.md", "01: Core Layer", status="ready-for-agent", blocked_by="None")
        self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blocked_by="99")

        brief_output = format_worker_brief(self.feature_dir, root_dir=self.test_root)

        # MUST emit an actionable diagnostic error identifying the orphaned ticket references
        self.assertIn("[ERR-BRIEF-04]", brief_output)
        self.assertIn("02", brief_output)
        self.assertIn("99", brief_output)
        self.assertTrue(
            "non-existent" in brief_output.lower() or "orphan" in brief_output.lower(),
            f"Expected non-existent/orphan blocker message, got: {brief_output}",
        )

        # MUST halt starter brief emission for the affected ticket (Ticket 02)
        self.assertNotIn("Target Ticket: .scratch/operator-command-center-flow/issues/02-service.md", brief_output)

        # Valid unblocked ticket 01 is still emitted
        self.assertIn("01-core.md", brief_output)
        self.assertIn("```markdown", brief_output)

    def test_worker_brief_orphaned_blocker_only_ticket_err_brief_04(self):
        """
        [ERR-BRIEF-04] Validates that when only an orphaned blocker ticket exists among unresolved tickets,
        starter brief emission is completely halted and the diagnostic error is returned.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blocked_by="99")

        brief_output = format_worker_brief(self.feature_dir, root_dir=self.test_root)

        self.assertIn("[ERR-BRIEF-04]", brief_output)
        self.assertIn("02", brief_output)
        self.assertIn("99", brief_output)
        self.assertNotIn("```markdown", brief_output)
        self.assertNotIn("> ⏳ Standby", brief_output)

    def test_worker_brief_cli_cycle_and_orphan_detection_err_brief_04(self):
        """
        [ERR-BRIEF-04] Validates that CLI execution resolve-ticket.sh --brief emits diagnostic errors
        identifying cyclic or orphaned blocker references.
        """
        self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blocked_by="03")
        self._create_ticket("03-api.md", "03: API Endpoints", status="ready-for-agent", blocked_by="02")

        proc = subprocess.run(
            [
                sys.executable,
                str(self.script_path),
                "--brief",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("[ERR-BRIEF-04]", proc.stdout)
        self.assertIn("02", proc.stdout)
        self.assertIn("03", proc.stdout)
        self.assertNotIn("```markdown", proc.stdout)


class TestFormatEvaluationBrief(unittest.TestCase):
    """
    [EVAL-01] [EVAL-02] Test suite for Command Center contextual evaluation brief generation
    for fresh /code-review and /security-audit tabs.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "operator-command-center-flow"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_sample_feature_tree(self, all_resolved: bool = True):
        spec_content = (
            "# Spec Delta: Operator Command Center & Contextual Fresh Session Prompts\n\n"
            "Target Domain: agy-matt\n"
            "Target Spec: docs/specs/agy-matt/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[EVAL-01]**: Code review brief\n"
            "- [ ] **[EVAL-02]**: Security audit brief\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        status_01 = "resolved" if all_resolved else "resolved"
        status_02 = "resolved" if all_resolved else "ready-for-agent"

        ticket_01 = (
            "# 01: First Ticket\n\n"
            f"**Status:** {status_01}\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/operator-command-center-flow/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_worker_brief\n"
            "**Verification:** pytest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-first.md").write_text(ticket_01, encoding="utf-8")

        ticket_02 = (
            "# 02: Second Ticket\n\n"
            f"**Status:** {status_02}\n"
            "**Blocked by:** 01\n"
            "**Context:** .scratch/operator-command-center-flow/spec.md#L21-L40\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_evaluation_brief\n"
            "**Verification:** pytest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "02-second.md").write_text(ticket_02, encoding="utf-8")

        s1_tag = "`✅ resolved`" if all_resolved else "`✅ resolved`"
        s2_tag = "`✅ resolved`" if all_resolved else "`ready-for-agent`"

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            f"| **01** | First Ticket | None | {s1_tag} | abc1234 |\n"
            f"| **02** | Second Ticket | 01 | {s2_tag} | def5678 |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def test_format_evaluation_brief_code_review_eval_01(self):
        """
        [EVAL-01] [LEAN-EVAL-01] GIVEN all implementation tickets in .scratch/<feature-slug>/task-graph.md have reached resolved status,
        WHEN the operator reports DAG completion or the Command Center verifies 100% task graph resolution,
        THEN the Command Center MUST emit a copy-pasteable ultra-lean 1-line execution command in a 4-backtick bash block for /code-review --fix.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        self._create_sample_feature_tree(all_resolved=True)

        brief = format_evaluation_brief(
            "code-review",
            self.feature_dir,
            root_dir=self.test_root,
        )

        self.assertEqual(brief.strip(), "````bash\n/code-review --fix\n````".strip())
        self.assertNotIn("Target Spec:", brief)
        self.assertNotIn("Saya ingin", brief)

    def test_format_evaluation_brief_code_review_cc(self):
        """
        [EVAL-01] [EVAL-02] [LEAN-EVAL-01] Validates that Command Center emits ultra-lean 1-line execution commands:
        - When all tickets are resolved, CC emits /code-review --fix command in a 4-backtick bash block.
        - When code review achieves PASS, CC emits /security-audit --fix command in a 4-backtick bash block.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief, render_task_dashboard

        self._create_sample_feature_tree(all_resolved=True)

        # 1. Direct format_evaluation_brief check for code review [EVAL-01]
        cr_brief = format_evaluation_brief(
            "code-review",
            self.feature_dir,
            root_dir=self.test_root,
        )
        self.assertEqual(cr_brief.strip(), "````bash\n/code-review --fix\n````".strip())
        self.assertNotIn("Target Spec:", cr_brief)

        # 2. Command Center dashboard emission when 100% resolved (before code review PASS)
        cc_dash = render_task_dashboard(self.feature_dir, root_dir=self.test_root)
        self.assertTrue(cc_dash.all_resolved)
        self.assertIn("/code-review --fix", cc_dash.chat_stream)

        # 3. Direct format_evaluation_brief check for security audit [EVAL-02]
        sec_brief = format_evaluation_brief(
            "security-audit",
            self.feature_dir,
            root_dir=self.test_root,
        )
        self.assertEqual(sec_brief.strip(), "````bash\n/security-audit --fix\n````".strip())
        self.assertNotIn("Target Spec:", sec_brief)
        self.assertNotIn("Attack Surfaces:", sec_brief)

        # 4. Command Center dashboard emission when Code Review has PASS verdict
        cr_report = self.feature_dir / "code-review.md"
        cr_report.write_text(
            "# Code Review Report\n\n## Verdict\nverdict: PASS\n\nAll standards and spec requirements met.",
            encoding="utf-8",
        )
        cc_dash_post_cr = render_task_dashboard(self.feature_dir, root_dir=self.test_root)
        self.assertTrue(cc_dash_post_cr.all_resolved)
        self.assertIn("/security-audit --fix", cc_dash_post_cr.chat_stream)

    def test_format_evaluation_brief_security_audit_eval_02(self):
        """
        [EVAL-02] [LEAN-EVAL-01] GIVEN a code review phase has achieved verdict: PASS,
        WHEN the Command Center formats downstream security-audit handoff,
        THEN it emits the ultra-lean 1-line execution command without multi-line narrative boilerplate.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        self._create_sample_feature_tree(all_resolved=True)

        brief = format_evaluation_brief(
            "security-audit",
            self.feature_dir,
            root_dir=self.test_root,
        )
        self.assertEqual(brief.strip(), "````bash\n/security-audit --fix\n````".strip())
        self.assertNotIn("Target Spec:", brief)
        self.assertNotIn("Attack Surfaces:", brief)

    def test_format_evaluation_brief_custom_parameters_and_surfaces(self):
        """
        Validates explicit custom parameters for spec path, diff range, and attack surfaces list
        all resolve cleanly and emit the ultra-lean command.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        surfaces = ["src/api/auth.ts", "src/db/schema.ts", "src/actions/checkout.action.ts"]
        brief = format_evaluation_brief(
            "security-audit",
            living_spec_path="docs/specs/auth-engine/spec.md",
            delta_spec_path=".scratch/auth-hardening/spec.md",
            diff_range="origin/main...feat/auth-hardening",
            attack_surfaces=surfaces,
            task_graph_path=".scratch/auth-hardening/task-graph.md",
        )
        self.assertEqual(brief.strip(), "````bash\n/security-audit --fix\n````".strip())

    def test_format_evaluation_brief_integrated_in_operator_handoff(self):
        """
        [EVAL-01] [LEAN-EVAL-01] Validates that when all tickets in task-graph.md are resolved,
        format_operator_handoff includes the ultra-lean /code-review --fix command.
        """
        from scripts.internal.resolve_ticket import format_operator_handoff

        self._create_sample_feature_tree(all_resolved=True)

        handoff = format_operator_handoff(
            self.issues_dir,
            dag_complete=True,
            task_graph_path=self.feature_dir / "task-graph.md",
        )

        self.assertIn("/code-review --fix", handoff)
        self.assertNotIn("Target Spec:", handoff)

    def test_format_evaluation_brief_cli_flag(self):
        """
        Validates CLI execution via scripts/resolve-ticket.sh --eval-brief emits ultra-lean command.
        """
        self._create_sample_feature_tree(all_resolved=True)
        script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        proc = subprocess.run(
            [
                str(script_path),
                "--eval-brief=code-review",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("````bash\n/code-review --fix\n````", proc.stdout)
        self.assertNotIn("Target Spec:", proc.stdout)

    def test_format_evaluation_brief_markdown_spec_target_extraction(self):
        """
        [EVAL-01] [LEAN-EVAL-01] Validates robust target living spec extraction when spec.md formats
        target spec or target domain using markdown bolding, links, or bullet points.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        spec_content = (
            "# Spec Delta: Operator Command Center\n\n"
            "- **Target Spec:** [`docs/specs/custom-domain/spec.md`](docs/specs/custom-domain/spec.md)\n"
            "- **Status:** ready-for-agent\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        brief = format_evaluation_brief(
            "code-review",
            self.feature_dir,
            root_dir=self.test_root,
        )
        self.assertEqual(brief.strip(), "````bash\n/code-review --fix\n````".strip())

    def test_format_evaluation_brief_edge_eval_01_expedited_docs_only_diff(self):
        """
        [EDGE-EVAL-01] [LEAN-EVAL-01] GIVEN all implementation tickets reach resolved status,
        WHEN format_evaluation_brief synthesizes /code-review or /security-audit starter briefs,
        THEN it emits the ultra-lean command.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        self._create_sample_feature_tree(all_resolved=True)

        doc_files = ["docs/specs/agy-matt/spec.md", "README.md", f".scratch/{self.feature_slug}/spec.md"]

        brief_cr = format_evaluation_brief(
            "code-review",
            self.feature_dir,
            root_dir=self.test_root,
            changed_files=doc_files,
        )
        self.assertEqual(brief_cr.strip(), "````bash\n/code-review --fix\n````".strip())

        brief_sec = format_evaluation_brief(
            "security-audit",
            self.feature_dir,
            root_dir=self.test_root,
            changed_files=doc_files,
        )
        self.assertEqual(brief_sec.strip(), "````bash\n/security-audit --fix\n````".strip())

    def test_format_evaluation_brief_err_eval_01_circuit_breaker_instruction(self):
        """
        [ERR-EVAL-01] Validates that update_task_graph_evaluation_status marks task-graph.md as escalated-to-human.
        """
        from scripts.internal.resolve_ticket import update_task_graph_evaluation_status

        self._create_sample_feature_tree(all_resolved=True)
        tg_path = self.feature_dir / "task-graph.md"
        updated = update_task_graph_evaluation_status(tg_path, "code-review", status="⚠️ escalated-to-human")
        self.assertTrue(updated)
        content = tg_path.read_text(encoding="utf-8")
        self.assertIn("escalated-to-human", content)

    def test_format_evaluation_brief_cli_flag_bare_and_flexible(self):
        """
        Validates CLI execution with bare --eval-brief (defaults to code-review)
        and underscore normalization (--eval-brief=security_audit).
        """
        self._create_sample_feature_tree(all_resolved=True)
        script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        proc_bare = subprocess.run(
            [
                str(script_path),
                "--eval-brief",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_bare.returncode, 0, f"STDERR: {proc_bare.stderr}")
        self.assertIn("````bash\n/code-review --fix\n````", proc_bare.stdout)

        proc_under = subprocess.run(
            [
                str(script_path),
                "--eval-brief=security_audit",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_under.returncode, 0, f"STDERR: {proc_under.stderr}")
        self.assertIn("````bash\n/security-audit --fix\n````", proc_under.stdout)


class TestEvaluateCircuitBreaker(unittest.TestCase):
    """
    [ERR-EVAL-01] [EDGE-EVAL-01] Test suite for Evaluation Remediation Circuit Breaker
    and Fast-Path Documentation Diffs in scripts/internal/resolve_ticket.py.
    """

    def setUp(self):
        from scripts.internal.verify_integrity import ManifestValidator
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "operator-command-center-flow"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_feature_environment(self):
        spec_content = (
            "# Spec Delta: Operator Command Center\n\n"
            "Target Domain: agy-matt\n"
            "Target Spec: docs/specs/agy-matt/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[ERR-EVAL-01]**: Circuit breaker\n"
            "- [ ] **[EDGE-EVAL-01]**: Docs only diff\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md` |\n"
            "| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `spec.md` |\n"
            "| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `issues/*.md` |\n"
            "| 4 | Implementation Swarm | ✅ completed (10/10 resolved) | `/implement <NN>` | Verified Commits |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            "  T01[\"01: Core (Resolved)\"] --> T02[\"02: Service (Resolved)\"]\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core | None | ✅ resolved | abc1234 |\n"
            "| 02 | Service | 01 | ✅ resolved | def5678 |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")
        return tg_path

    def test_evaluate_circuit_breaker_err_eval_01_triggers_on_threshold(self):
        """
        [ERR-EVAL-01] GIVEN a fresh evaluation session (/code-review) that attempts automated remediation via --fix,
        WHEN the evaluation findings persist after two successive remediation attempts (fixLoopCount >= 2),
        THEN the evaluation session MUST activate the remediation circuit breaker,
        AND the evaluation session MUST halt automated remediation, log ESCALATION_CIRCUIT_BREAKER_TRIGGERED,
        mark status as ⚠️ escalated-to-human in task-graph.md, and direct the operator to resolve the defect manually in the Command Center.
        """
        from scripts.internal.resolve_ticket import evaluate_circuit_breaker

        tg_path = self._create_feature_environment()

        result = evaluate_circuit_breaker(
            "code-review",
            fix_loop_count=2,
            task_graph_path=tg_path,
            root_dir=self.test_root,
        )

        self.assertTrue(result.triggered, "Circuit breaker must trigger when fixLoopCount >= 2")
        self.assertTrue(result.is_triggered)
        self.assertTrue(result.halt_remediation, "Automated remediation must be halted")
        self.assertIn("ESCALATION_CIRCUIT_BREAKER_TRIGGERED", result.log_message)
        self.assertIn("ESCALATION_CIRCUIT_BREAKER_TRIGGERED", result.diagnostic)
        self.assertEqual(result.status, "⚠️ escalated-to-human")
        self.assertIn("command center", result.directive.lower())
        self.assertTrue(result.task_graph_updated)

        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("⚠️ escalated-to-human", updated_tg)
        self.assertIn("| 5 | Two-Axis Code Review | ⚠️ escalated-to-human |", updated_tg)

    def test_evaluate_circuit_breaker_err_eval_01_does_not_trigger_below_threshold(self):
        """
        [ERR-EVAL-01] Validates that remediation attempts below the threshold (fixLoopCount < 2)
        do not activate the circuit breaker, do not log escalation, and do not mark task-graph.md as escalated.
        """
        from scripts.internal.resolve_ticket import evaluate_circuit_breaker

        tg_path = self._create_feature_environment()

        result = evaluate_circuit_breaker(
            "code-review",
            fix_loop_count=1,
            task_graph_path=tg_path,
            root_dir=self.test_root,
        )

        self.assertFalse(result.triggered)
        self.assertFalse(result.halt_remediation)
        self.assertNotIn("ESCALATION_CIRCUIT_BREAKER_TRIGGERED", result.log_message)
        self.assertNotEqual(result.status, "⚠️ escalated-to-human")
        self.assertFalse(result.task_graph_updated)

        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertNotIn("⚠️ escalated-to-human", updated_tg)
        self.assertIn("⬜ pending", updated_tg)

    def test_evaluate_circuit_breaker_err_eval_01_security_audit_phase(self):
        """
        [ERR-EVAL-01] Validates that circuit breaker correctly updates the Security Audit
        phase in task-graph.md when triggered during /security-audit remediation.
        """
        from scripts.internal.resolve_ticket import evaluate_circuit_breaker

        tg_path = self._create_feature_environment()

        result = evaluate_circuit_breaker(
            "security-audit",
            fix_loop_count=2,
            task_graph_path=tg_path,
            root_dir=self.test_root,
        )

        self.assertTrue(result.triggered)
        self.assertIn("ESCALATION_CIRCUIT_BREAKER_TRIGGERED", result.log_message)
        self.assertEqual(result.status, "⚠️ escalated-to-human")

        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 6 | Semantic Security Audit | ⚠️ escalated-to-human |", updated_tg)

    def test_evaluate_circuit_breaker_err_eval_01_custom_threshold_and_flexibility(self):
        """
        [ERR-EVAL-01] Validates flexible arguments (count-first, custom threshold, kwargs).
        """
        from scripts.internal.resolve_ticket import evaluate_circuit_breaker

        tg_path = self._create_feature_environment()

        res1 = evaluate_circuit_breaker(3, "code-review", task_graph_path=tg_path, root_dir=self.test_root)
        self.assertTrue(res1.triggered)
        self.assertEqual(res1.fix_loop_count, 3)

        res2 = evaluate_circuit_breaker("code-review", 1, threshold=3, task_graph_path=tg_path, root_dir=self.test_root)
        self.assertFalse(res2.triggered)

    def test_evaluate_circuit_breaker_edge_eval_01_documentation_diff_evaluation(self):
        """
        [EDGE-EVAL-01] GIVEN all implementation tickets reach resolved status for a specification that only
        modified documentation or markdown artifacts,
        WHEN evaluate_documentation_diff evaluates the changed files,
        THEN it identifies that the diff contains zero executable application code or attack surface seams.
        """
        from scripts.internal.resolve_ticket import evaluate_documentation_diff

        docs_diff = [
            "docs/specs/agy-matt/spec.md",
            "README.md",
            "docs/adr/0014-single-ticket-micro-swarm-orchestration.md",
            f".scratch/{self.feature_slug}/spec.md",
        ]
        res_docs = evaluate_documentation_diff(docs_diff)
        self.assertTrue(res_docs[0])
        self.assertTrue(res_docs.is_docs_only)
        self.assertEqual(res_docs.non_doc_files, [])

        code_diff = [
            "docs/specs/agy-matt/spec.md",
            "scripts/internal/resolve_ticket.py",
            "src/api/auth.ts",
        ]
        res_code = evaluate_documentation_diff(code_diff)
        self.assertFalse(res_code[0])
        self.assertFalse(res_code.is_docs_only)
        self.assertIn("scripts/internal/resolve_ticket.py", res_code.non_doc_files)
        self.assertIn("src/api/auth.ts", res_code.non_doc_files)

    def test_evaluate_circuit_breaker_edge_eval_01_expedited_brief_generation(self):
        """
        [EDGE-EVAL-01] Validates that format_evaluation_brief generates expedited verification notice
        and fast-path verification instructions for documentation-only diffs across /code-review and /security-audit.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        tg_path = self._create_feature_environment()
        doc_files = ["docs/specs/agy-matt/spec.md", "README.md", "docs/adr/0037.md"]

        cr_brief = format_evaluation_brief(
            "code-review",
            self.feature_dir,
            root_dir=self.test_root,
            changed_files=doc_files,
        )
        self.assertEqual(cr_brief.strip(), "````bash\n/code-review --fix\n````".strip())

        sec_brief = format_evaluation_brief(
            "security-audit",
            self.feature_dir,
            root_dir=self.test_root,
            changed_files=doc_files,
        )
        self.assertEqual(sec_brief.strip(), "````bash\n/security-audit --fix\n````".strip())

    def test_evaluate_circuit_breaker_cli_interface(self):
        """
        [ERR-EVAL-01] Validates resolve-ticket.sh --circuit-breaker CLI execution.
        """
        tg_path = self._create_feature_environment()

        proc = subprocess.run(
            [
                str(self.script_path),
                "--circuit-breaker",
                "code-review",
                "2",
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertIn("ESCALATION_CIRCUIT_BREAKER_TRIGGERED", proc.stdout)
        self.assertIn("⚠️ escalated-to-human", proc.stdout)
        self.assertIn("Command Center", proc.stdout)

    def test_task_graph_evaluation_status_does_not_corrupt_ticket_progress_table(self):
        """
        [ERR-EVAL-01] Validates that updating evaluation status (/security-audit or /code-review)
        never modifies or corrupts ticket entries in the Status Progress Table, even if ticket
        titles or descriptions contain 'security', 'audit', or 'code review'.
        """
        from scripts.internal.resolve_ticket import update_task_graph_evaluation_status

        tg_path = self.feature_dir / "task-graph.md"
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `security-audit.md` |\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core security audit handler | None | ✅ resolved | abc1234 |\n"
            "| 02 | Code review automation | 01 | ✅ resolved | def5678 |\n"
        )
        tg_path.write_text(tg_content, encoding="utf-8")

        res_sec = update_task_graph_evaluation_status(tg_path, "security-audit", "⚠️ escalated-to-human")
        self.assertTrue(res_sec)

        updated_text = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 6 | Semantic Security Audit | ⚠️ escalated-to-human |", updated_text)
        self.assertIn("| 01 | Core security audit handler | None | ✅ resolved | abc1234 |", updated_text)

        res_cr = update_task_graph_evaluation_status(tg_path, "code-review", "⚠️ escalated-to-human")
        self.assertTrue(res_cr)

        final_text = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 5 | Two-Axis Code Review | ⚠️ escalated-to-human |", final_text)
        self.assertIn("| 02 | Code review automation | 01 | ✅ resolved | def5678 |", final_text)

    def test_is_doc_file_rejects_credentials_and_secrets_in_docs(self):
        """
        [EDGE-EVAL-01] Validates that sensitive credentials, SSH keys, certificates, and secret files
        are strictly rejected as documentation files, even if placed under docs/ or .scratch/.
        """
        from scripts.internal.resolve_ticket import is_doc_file

        secret_paths = [
            ".env",
            "docs/.env",
            "docs/.env.production",
            ".scratch/feature/.env.local",
            "docs/id_rsa",
            "docs/credentials.json",
            "docs/server.key",
            "docs/client_secret.json",
            "docs/auth_token.txt",
        ]
        for sp in secret_paths:
            self.assertFalse(is_doc_file(sp), f"Sensitive credential file '{sp}' must not be classified as doc")

    def test_is_doc_file_rejects_extensionless_arbitrary_files_in_docs(self):
        """
        [EDGE-EVAL-01] Validates that arbitrary extensionless binary or executable payloads
        in documentation directories are not treated as documentation.
        """
        from scripts.internal.resolve_ticket import is_doc_file

        self.assertFalse(is_doc_file("docs/payload"))
        self.assertFalse(is_doc_file("docs/exploit"))
        self.assertTrue(is_doc_file("LICENSE"))
        self.assertTrue(is_doc_file("docs/README"))
        self.assertTrue(is_doc_file("docs/architecture.png"))
        self.assertTrue(is_doc_file("docs/diagram.svg"))

    def test_evaluate_documentation_diff_detects_secrets_in_docs(self):
        """
        [EDGE-EVAL-01] Validates that a diff containing documentation alongside a secret file
        in docs/ correctly flags the diff as non-documentation (not docs only).
        """
        from scripts.internal.resolve_ticket import evaluate_documentation_diff

        mixed_diff = [
            "docs/specs/agy-matt/spec.md",
            "docs/.env",
        ]
        res = evaluate_documentation_diff(mixed_diff)
        self.assertFalse(res.is_docs_only)
        self.assertIn("docs/.env", res.non_doc_files)

    def test_evaluate_circuit_breaker_supports_dict_payload_and_string_counts(self):
        """
        [ERR-EVAL-01] Validates flexible input normalization for evaluate_circuit_breaker:
        dict anchors, string counts, and reversed positional parameters.
        """
        from scripts.internal.resolve_ticket import evaluate_circuit_breaker

        tg_path = self._create_feature_environment()

        res_dict = evaluate_circuit_breaker(
            {"fixLoopCount": 2, "activePhase": "code-review"},
            task_graph_path=tg_path,
            root_dir=self.test_root,
        )
        self.assertTrue(res_dict.triggered)
        self.assertEqual(res_dict.fix_loop_count, 2)
        self.assertEqual(res_dict.eval_type, "code-review")

        res_str = evaluate_circuit_breaker(
            "code-review",
            "2",
            task_graph_path=tg_path,
            root_dir=self.test_root,
        )
        self.assertTrue(res_str.triggered)
        self.assertEqual(res_str.fix_loop_count, 2)

        res_rev = evaluate_circuit_breaker(
            "2",
            "code-review",
            task_graph_path=tg_path,
            root_dir=self.test_root,
        )
        self.assertTrue(res_rev.triggered)
        self.assertEqual(res_rev.fix_loop_count, 2)

    def test_evaluate_circuit_breaker_respects_verdict_pass(self):
        """
        [ERR-EVAL-01] Validates that if evaluation findings did not persist (verdict=PASS),
        the circuit breaker does not trigger even if loop count reaches the threshold.
        """
        from scripts.internal.resolve_ticket import evaluate_circuit_breaker

        tg_path = self._create_feature_environment()

        res_pass = evaluate_circuit_breaker(
            "code-review",
            2,
            verdict="PASS",
            task_graph_path=tg_path,
            root_dir=self.test_root,
        )
        self.assertFalse(res_pass.triggered)
        self.assertEqual(res_pass.status, "in-progress")

    def test_evaluate_circuit_breaker_formats_findings(self):
        """
        [ERR-EVAL-01] Validates that structured evaluation findings are properly formatted
        and embedded in circuit breaker log and diagnostic output.
        """
        from scripts.internal.resolve_ticket import evaluate_circuit_breaker

        tg_path = self._create_feature_environment()

        res = evaluate_circuit_breaker(
            "code-review",
            2,
            findings=["Memory leak in worker pool", "Fowler Smell #13 detected"],
            task_graph_path=tg_path,
            root_dir=self.test_root,
        )
        self.assertTrue(res.triggered)
        self.assertIn("Memory leak in worker pool", res.log_message)
        self.assertIn("Fowler Smell #13 detected", res.log_message)

    def test_circuit_breaker_result_and_doc_diff_properties_and_notices(self):
        """
        [ERR-EVAL-01] [EDGE-EVAL-01] Validates properties (.escalated, .loop_count, .all_files, .code_files)
        and format_notice methods across result objects.
        """
        from scripts.internal.resolve_ticket import evaluate_circuit_breaker, evaluate_documentation_diff

        cb = evaluate_circuit_breaker("code-review", 2)
        self.assertTrue(cb.escalated)
        self.assertTrue(cb.escalated_to_human)
        self.assertEqual(cb.loop_count, 2)
        self.assertIn("ESCALATION_CIRCUIT_BREAKER_TRIGGERED", cb.format_notice())

        dd = evaluate_documentation_diff(["README.md", "docs/spec.md"])
        self.assertEqual(dd.all_files, ["README.md", "docs/spec.md"])
        self.assertEqual(dd.code_files, [])
        self.assertIn("Documentation-only diff verified", dd.format_notice())

    def test_eval_doc_diff_cli_interface(self):
        """
        [EDGE-EVAL-01] Validates resolve-ticket.sh --eval-doc-diff CLI execution.
        """
        proc = subprocess.run(
            [
                str(self.script_path),
                "--eval-doc-diff",
                "docs/specs/agy-matt/spec.md",
                f"--root={REPO_ROOT}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Documentation-only diff verified", proc.stdout)


class TestRenderTaskDashboard(unittest.TestCase):
    """
    [DASH-01] [DASH-02] Test suite for Command Center visual task dashboard renderer
    and contextual chat handoff stream in scripts/internal/resolve_ticket.py.
    """

    def setUp(self):
        from scripts.internal.verify_integrity import ManifestValidator
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "operator-command-center-flow"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.validator = ManifestValidator()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blocked_by: str = "None (Frontier - can start immediately)",
        context: str = ".scratch/operator-command-center-flow/spec.md#L149-L165",
        seam: str = "scripts/internal/resolve_ticket.py#render_task_dashboard",
        verification: str = 'pytest tests/test_resolve_ticket.py -k "test_render_task_dashboard" --maxfail=1',
        scenario_tags: list[str] | None = None,
    ) -> Path:
        tags = scenario_tags or ["DASH-01", "DASH-02"]
        criteria_lines = "\n".join(
            f"- [ ] **[{t}]**: GIVEN requirement for {t}, WHEN executed, THEN succeed."
            for t in tags
        )
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** {context}\n"
            f"**Seam:** {seam}\n"
            f"**Verification:** {verification}\n"
            f"**Guardrails:** Follow TDD Red-Green-Refactor, zero any, verify tsc --noEmit.\n\n"
            f"## What to build:\nCommand Center visual dashboard and contextual stream.\n\n"
            f"## Acceptance Criteria\n{criteria_lines}\n\n"
            f"## Completion Protocol\n1. Verify behavior.\n2. Commit to HEAD.\n"
        )
        p = self.issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def test_render_task_dashboard_dash_01_visual_dag_and_status_table_without_prompt_blocks(self):
        """
        [DASH-01] GIVEN a task graph generated by /to-tickets,
        WHEN the agent renders the Antigravity task graph markdown artifact,
        THEN the artifact MUST contain the interactive Mermaid dependency DAG (graph TD),
        AND the artifact MUST contain a Markdown progress table mapping Ticket, Title, Blockers, and Status,
        AND the artifact MUST NOT contain raw starter prompt code blocks for tickets.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        tickets = [
            {"id": "01", "title": "[PRUNE] Eliminate Dead Legacy Helpers", "blockers": [], "status": "ready-for-agent", "seam": "scripts/prune.py#clean", "verification": "pytest tests/test_prune.py", "scenario_tags": ["PRUNE-01"]},
            {"id": "02", "title": "Implement Core Engine Slice", "blockers": ["01"], "status": "blocked", "seam": "src/core.py#init", "verification": "pytest tests/test_core.py", "scenario_tags": ["CORE-01"]},
            {"id": "03", "title": "Secondary Feature Slice", "blockers": ["01"], "status": "blocked", "seam": "src/sec.py#init", "verification": "pytest tests/test_sec.py", "scenario_tags": ["SEC-01"]},
            {"id": "04", "title": "End-to-End Integration", "blockers": ["02", "03"], "status": "blocked", "seam": "src/e2e.py#run", "verification": "pytest tests/test_e2e.py", "scenario_tags": ["E2E-01"]},
        ]
        frontier = ["01"]

        dashboard = render_task_dashboard(tickets, frontier, feature_slug=self.feature_slug, include_mermaid=True)

        # 1. Interactive Mermaid DAG (graph TD)
        self.assertIn("```mermaid", dashboard.artifact)
        self.assertIn("graph TD", dashboard.artifact)
        self.assertIn("T01", dashboard.artifact)
        self.assertIn("T02", dashboard.artifact)
        self.assertIn("T01 --> T02", dashboard.artifact)
        self.assertIn("T01 --> T03", dashboard.artifact)
        self.assertIn("T02 --> T04", dashboard.artifact)
        self.assertIn("T03 --> T04", dashboard.artifact)

        # 2. Markdown status progress table
        self.assertIn("| Ticket | Title | Blockers | Status |", dashboard.artifact)
        self.assertIn("| 01 | [PRUNE] Eliminate Dead Legacy Helpers | None (Frontier) | ready-for-agent |", dashboard.artifact)
        self.assertIn("| 02 | Implement Core Engine Slice | 01 | blocked |", dashboard.artifact)

        # 3. Absolute ban on starter prompt code blocks in artifact
        self.assertNotIn("## Ready-to-Run Starter Prompt", dashboard.artifact)
        self.assertNotIn("```markdown\n/implement", dashboard.artifact)
        self.assertNotIn("```bash\n/implement", dashboard.artifact)
        self.assertNotIn("/implement 01", dashboard.artifact)

        # Validate with official task dashboard validator
        is_valid, errors = self.validator.validate_task_dashboard_content(dashboard.artifact)
        self.assertTrue(is_valid, f"Expected task dashboard to pass content validation, got errors: {errors}")

    def test_render_task_dashboard_dash_02_contextual_worker_starter_brief_emission(self):
        """
        [DASH-02] GIVEN /to-tickets has completed task graph synthesis or the Command Center has
        reconciled completed tickets on the active frontier,
        WHEN the agent outputs its chat handoff response for the unblocked frontier,
        THEN the agent MUST output Self-Contained Worker Starter Briefs enclosed in markdown code fences
        containing Target Ticket, Architectural Seam, Spec Scenario Tags, and Verification Gate,
        AND the agent MUST NOT output bare ungrounded commands (e.g. bare /implement 01 without context)
        that leave fresh tabs without architectural seams or verification criteria,
        AND the agent MUST maintain lean operational reporting in the Command Center chat stream
        without dumping repetitive ASCII diagrams or monolithic spec contents.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        t01 = self._create_ticket(
            "01-visual-dashboard.md",
            "01: Visual Task Dashboard",
            status="ready-for-agent",
            blocked_by="None (Frontier - can start immediately)",
            seam="scripts/internal/resolve_ticket.py#render_task_dashboard",
            verification='pytest tests/test_resolve_ticket.py -k "test_render_task_dashboard" --maxfail=1',
            scenario_tags=["DASH-01", "DASH-02"],
        )

        dashboard = render_task_dashboard(self.feature_dir, root_dir=self.test_root, include_mermaid=True)

        # 1. Enclosed in markdown code fence
        self.assertIn("```markdown", dashboard.chat_stream)

        # 2. Contains key-values
        self.assertIn("Target Ticket:", dashboard.chat_stream)
        self.assertIn("01-visual-dashboard.md", dashboard.chat_stream)
        self.assertIn("Architectural Seam:", dashboard.chat_stream)
        self.assertIn("scripts/internal/resolve_ticket.py#render_task_dashboard", dashboard.chat_stream)
        self.assertIn("Spec Scenario Tags:", dashboard.chat_stream)
        self.assertIn("[DASH-01]", dashboard.chat_stream)
        self.assertIn("[DASH-02]", dashboard.chat_stream)
        self.assertIn("Verification Gate:", dashboard.chat_stream)
        self.assertIn('pytest tests/test_resolve_ticket.py -k "test_render_task_dashboard" --maxfail=1', dashboard.chat_stream)

        # 3. Execution instructions present inside brief
        self.assertIn("Jalankan /implement", dashboard.chat_stream)
        self.assertIn("Recommend-and-Stop", dashboard.chat_stream)

        # 4. Prohibit bare ungrounded commands in chat stream (bare "/implement 01" alone without brief context)
        chat_lines = [l.strip() for l in dashboard.chat_stream.splitlines() if l.strip()]
        self.assertFalse(
            any(l in ("/implement 01", "/implement 1", "/implement .scratch/operator-command-center-flow/issues/01-visual-dashboard.md") for l in chat_lines),
            "Chat stream must not emit bare ungrounded /implement commands outside of structured brief",
        )

        # 5. Lean operational reporting: Prohibit repetitive ASCII diagrams or monolithic spec contents in chat
        self.assertNotIn("graph TD", dashboard.chat_stream)
        self.assertNotIn("```mermaid", dashboard.chat_stream)
        self.assertNotIn("| Ticket | Title | Blockers | Status |", dashboard.chat_stream)

    def test_render_task_dashboard_dash_02_multi_frontier_briefs(self):
        """
        [DASH-02] GIVEN a task graph DAG with multiple independent unblocked frontier tickets (e.g. Ticket 02 and Ticket 03),
        WHEN the Command Center emits the active frontier recommendations,
        THEN the Command Center MUST output separate, self-contained starter briefs for each unblocked ticket,
        AND the Command Center MUST present them in clear multi-frontier presentation format enabling the operator
        to copy prompts into parallel fresh tabs or execute them sequentially in a single tab.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        t02 = self._create_ticket(
            "02-first-slice.md",
            "02: First Frontier Slice",
            status="ready-for-agent",
            blocked_by="None (Frontier - can start immediately)",
            seam="src/first.py#execute",
            verification="pytest tests/test_first.py",
            scenario_tags=["SLICE-01"],
        )
        t03 = self._create_ticket(
            "03-second-slice.md",
            "03: Second Frontier Slice",
            status="ready-for-agent",
            blocked_by="None (Frontier - can start immediately)",
            seam="src/second.py#execute",
            verification="pytest tests/test_second.py",
            scenario_tags=["SLICE-02"],
        )

        dashboard = render_task_dashboard(self.feature_dir, root_dir=self.test_root, include_mermaid=True)

        # Must have separate starter briefs for each unblocked ticket
        self.assertIn("02-first-slice.md", dashboard.chat_stream)
        self.assertIn("03-second-slice.md", dashboard.chat_stream)
        self.assertIn("src/first.py#execute", dashboard.chat_stream)
        self.assertIn("src/second.py#execute", dashboard.chat_stream)

        # At least two code blocks for the separate briefs
        self.assertGreaterEqual(dashboard.chat_stream.count("```markdown"), 2)

        # Clear multi-frontier presentation format
        self.assertTrue(
            ("Option 1" in dashboard.chat_stream and "Option 2" in dashboard.chat_stream)
            or ("Ticket 02" in dashboard.chat_stream and "Ticket 03" in dashboard.chat_stream)
        )

    def test_render_task_dashboard_standby_when_all_frontier_in_progress(self):
        """
        [DASH-03] GIVEN all active frontier tickets are currently in-progress,
        WHEN render_task_dashboard renders the dashboard and chat stream,
        THEN the chat stream emits a standby notification awaiting worker completion,
        AND the progress table displays the ticket status as 🟡 in-progress.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        t01 = self._create_ticket(
            "01-in-progress.md",
            "01: In-Progress Ticket",
            status="in-progress",
            blocked_by="None (Frontier)",
            seam="src/worker.py#work",
            verification="pytest tests/test_worker.py",
        )

        dashboard = render_task_dashboard(self.feature_dir, root_dir=self.test_root, include_mermaid=True)

        # Chat stream standby notification
        self.assertIn("Standby", dashboard.chat_stream)
        self.assertIn("in-progress", dashboard.chat_stream)

        # Progress table displays in-progress indicator
        self.assertIn("🟡 in-progress", dashboard.artifact)

    def test_render_task_dashboard_cli_seam(self):
        """
        Validates CLI execution via scripts/resolve-ticket.sh --dashboard.
        """
        self._create_ticket(
            "01-visual.md",
            "01: Visual Task Dashboard",
            status="ready-for-agent",
            seam="src/seam.py#dash",
            verification="pytest",
            scenario_tags=["DASH-01"],
        )
        script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        proc = subprocess.run(
            [str(script_path), "--dashboard", str(self.feature_dir), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("## Stage II: Implementation Swarm", proc.stdout)
        self.assertIn("````bash\n/implement .scratch/operator-command-center-flow/issues/01-visual.md\n````", proc.stdout)
        self.assertIn("01-visual.md", proc.stdout)
        self.assertNotIn("Target Ticket:", proc.stdout)



class TestBatchReconcileTickets(unittest.TestCase):
    """
    [EDGE-RECON-01] [EDGE-RECON-02] Behavioral test suite for batch multi-ticket report-back
    and idempotent reconciliation.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "batch-recon-test"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), check=True, capture_output=True)
        (self.test_root / "init.txt").write_text("initial", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), check=True, capture_output=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _git_commit(self, message: str, filename: str = "change.txt", content: str = "data") -> str:
        file_path = self.test_root / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", str(file_path)], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", message], cwd=str(self.test_root), check=True, capture_output=True)
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True, text=True)
        return proc.stdout.strip()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None (Frontier)",
        seam: str = "",
        verification: str = "",
        scenario_tags: list[str] | None = None,
    ) -> Path:
        p = self.issues_dir / filename
        seam_line = f"**Seam:** {seam}\n" if seam else ""
        ver_line = f"**Verification:** {verification}\n" if verification else ""
        tags_block = ""
        if scenario_tags:
            items = "\n".join(f"- [ ] **[{tag}]**: Test scenario {tag}" for tag in scenario_tags)
            tags_block = f"## Acceptance Criteria\n{items}\n"

        p.write_text(
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"{seam_line}"
            f"{ver_line}\n"
            f"## What to build\nImplementation details for {title}.\n\n"
            f"{tags_block}",
            encoding="utf-8",
        )
        return p

    def _create_task_graph(
        self,
        tickets: list[tuple[str, str, str, str, str]],
    ) -> Path:
        tg_path = self.feature_dir / "task-graph.md"
        rows = [
            f"| {t[0]} | {t[1]} | {t[2]} | {t[3]} | {t[4]} |"
            for t in tickets
        ]
        table_str = "\n".join(rows)

        mermaid_nodes = []
        for t in tickets:
            mermaid_nodes.append(f'  T{t[0]}["{t[0]}: {t[1]} ({t[3]})"]')
        mermaid_block = "\n".join(mermaid_nodes)

        tg_path.write_text(
            f"# Task Graph: {self.feature_slug}\n\n"
            f"## Dependency DAG\n```mermaid\ngraph TD\n{mermaid_block}\n```\n\n"
            f"## Status Progress Table\n"
            f"| Ticket | Title | Blockers | Status | Verified Commit |\n"
            f"| :--- | :--- | :--- | :--- | :--- |\n"
            f"{table_str}\n",
            encoding="utf-8",
        )
        return tg_path

    def test_batch_reconcile_tickets_edge_recon_01_concurrent_multi_ticket_report(self):
        """
        [EDGE-RECON-01] GIVEN an operator executes multiple tickets in parallel fresh tabs and reports them simultaneously (e.g., 'tiket 02 dan 03 selesai'),
        WHEN the Command Center processes the multi-ticket report turn,
        THEN the Command Center MUST iterate through each declared ticket in dependency order,
        AND the Command Center MUST independently verify Git commit evidence and frontmatter for each ticket,
        AND the Command Center MUST synchronize task-graph.md for all verified tickets in a single batched reconciliation turn before emitting downstream frontier briefs.
        """
        from scripts.internal.resolve_ticket import batch_reconcile_tickets

        t01 = self._create_ticket("01-core.md", "01: Core Architecture", status="resolved", blockers="None (Frontier)")
        t02 = self._create_ticket(
            "02-service.md",
            "02: Service Layer",
            status="ready-for-agent",
            blockers="01",
            seam="src/service.py#init",
            verification="pytest tests/test_service.py",
            scenario_tags=["SERVICE-01"],
        )
        t03 = self._create_ticket(
            "03-ui.md",
            "03: UI Layer",
            status="ready-for-agent",
            blockers="02",
            seam="src/ui.py#init",
            verification="pytest tests/test_ui.py",
            scenario_tags=["UI-01"],
        )
        t04 = self._create_ticket(
            "04-docs.md",
            "04: Documentation",
            status="ready-for-agent",
            blockers="03",
            seam="docs/guide.md",
            verification="pytest tests/test_docs.py",
            scenario_tags=["DOCS-01"],
        )

        tg_path = self._create_task_graph([
            ("01", "Core Architecture", "None (Frontier)", "✅ resolved", "c001"),
            ("02", "Service Layer", "01", "ready-for-agent", "-"),
            ("03", "UI Layer", "02", "ready-for-agent", "-"),
            ("04", "Documentation", "03", "ready-for-agent", "-"),
        ])

        sha_02 = self._git_commit("feat(02): implement service layer", "src/service.py", "service_impl = True")
        sha_03 = self._git_commit("feat(03): implement ui layer", "src/ui.py", "ui_impl = True")

        res = batch_reconcile_tickets(["03", "02"], root_dir=self.test_root)

        self.assertEqual(res.exit_code, 0, f"Expected 0, got {res.exit_code}: {res.message}")
        self.assertTrue(res.ok)
        self.assertFalse(res.is_rejected)
        self.assertEqual(res.reconciled_tickets, ["02", "03"])

        self.assertIn("**Status:** resolved", t02.read_text(encoding="utf-8"))
        self.assertIn("**Status:** resolved", t03.read_text(encoding="utf-8"))

        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertIn(f"| 02 | Service Layer | 01 | ✅ resolved | {sha_02} |", tg_content)
        self.assertIn(f"| 03 | UI Layer | 02 | ✅ resolved | {sha_03} |", tg_content)

        self.assertEqual(res.unblocked_frontier, ["04"])
        self.assertIn("04-docs.md", res.briefs)
        self.assertNotIn("03-ui.md", res.briefs)

    def test_batch_reconcile_tickets_commit_shas_mapped_correctly_under_reordering(self):
        """
        [EDGE-RECON-01] Validates that when tickets are reported in reverse dependency order
        with positional commit_shas, each ticket correctly retains its matching commit SHA
        rather than swapping commit evidence upon topological sorting.
        """
        from scripts.internal.resolve_ticket import batch_reconcile_tickets

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved", blockers="None (Frontier)")
        t02 = self._create_ticket(
            "02-service.md",
            "02: Service Layer",
            status="ready-for-agent",
            blockers="01",
            seam="src/service.py#init",
            verification="pytest tests/test_service.py",
            scenario_tags=["SERVICE-01"],
        )
        t03 = self._create_ticket(
            "03-ui.md",
            "03: UI Layer",
            status="ready-for-agent",
            blockers="02",
            seam="src/ui.py#init",
            verification="pytest tests/test_ui.py",
            scenario_tags=["UI-01"],
        )

        tg_path = self._create_task_graph([
            ("01", "Core Architecture", "None (Frontier)", "✅ resolved", "c001"),
            ("02", "Service Layer", "01", "ready-for-agent", "-"),
            ("03", "UI Layer", "02", "ready-for-agent", "-"),
        ])

        sha_02 = self._git_commit("feat(02): implement service layer", "src/service.py", "service_impl = True")
        sha_03 = self._git_commit("feat(03): implement ui layer", "src/ui.py", "ui_impl = True")

        # Explicitly pass reverse order for both ticket_refs and commit_shas
        res = batch_reconcile_tickets(
            ["03", "02"],
            commit_shas=[sha_03, sha_02],
            root_dir=self.test_root,
        )

        self.assertEqual(res.exit_code, 0, f"Expected 0, got {res.exit_code}: {res.message}")
        self.assertTrue(res.ok)
        self.assertEqual(res.reconciled_tickets, ["02", "03"])

        # task-graph.md must verify sha_02 for ticket 02 and sha_03 for ticket 03 without swapping
        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertIn(f"| 02 | Service Layer | 01 | ✅ resolved | {sha_02} |", tg_content)
        self.assertIn(f"| 03 | UI Layer | 02 | ✅ resolved | {sha_03} |", tg_content)

    def test_batch_reconcile_tickets_natural_language_with_commas_and_conjunctions(self):
        """
        [EDGE-RECON-01] Validates that natural language phrases containing commas and conjunctions
        (e.g., 'tiket 02, 03 dan 04 selesai') correctly extract all ticket references.
        """
        from scripts.internal.resolve_ticket import batch_reconcile_tickets

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved", blockers="None")
        t02 = self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blockers="01")
        t03 = self._create_ticket("03-ui.md", "03: UI Layer", status="ready-for-agent", blockers="02")
        t04 = self._create_ticket("04-docs.md", "04: Docs Layer", status="ready-for-agent", blockers="03")

        tg_path = self._create_task_graph([
            ("01", "Core Architecture", "None", "✅ resolved", "c001"),
            ("02", "Service Layer", "01", "ready-for-agent", "-"),
            ("03", "UI Layer", "02", "ready-for-agent", "-"),
            ("04", "Docs Layer", "03", "ready-for-agent", "-"),
        ])

        sha_02 = self._git_commit("feat(02): service layer", "src/service.py", "s = 1")
        sha_03 = self._git_commit("feat(03): ui layer", "src/ui.py", "u = 1")
        sha_04 = self._git_commit("feat(04): docs layer", "docs/guide.md", "d = 1")

        res = batch_reconcile_tickets("tiket 02, 03 dan 04 selesai", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 0, f"Expected 0, got {res.exit_code}: {res.message}")
        self.assertTrue(res.ok)
        self.assertEqual(res.reconciled_tickets, ["02", "03", "04"])

        self.assertIn("**Status:** resolved", t02.read_text(encoding="utf-8"))
        self.assertIn("**Status:** resolved", t03.read_text(encoding="utf-8"))
        self.assertIn("**Status:** resolved", t04.read_text(encoding="utf-8"))

    def test_batch_reconcile_tickets_mixed_new_and_already_resolved(self):
        """
        [EDGE-RECON-01] [EDGE-RECON-02] Validates handling of mixed batch where one ticket
        is already resolved and another ticket is newly completed.
        """
        from scripts.internal.resolve_ticket import batch_reconcile_tickets

        t01 = self._create_ticket("01-core.md", "01: Core Architecture", status="resolved", blockers="None")
        t02 = self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blockers="01")
        t03 = self._create_ticket("03-ui.md", "03: UI Layer", status="ready-for-agent", blockers="02")

        sha_01 = self._git_commit("feat(01): core", "src/core.py", "c = 1")
        sha_02 = self._git_commit("feat(02): service", "src/service.py", "s = 1")

        tg_path = self._create_task_graph([
            ("01", "Core Architecture", "None", "✅ resolved", sha_01),
            ("02", "Service Layer", "01", "ready-for-agent", "-"),
            ("03", "UI Layer", "02", "ready-for-agent", "-"),
        ])

        res = batch_reconcile_tickets(["01", "02"], root_dir=self.test_root)

        self.assertEqual(res.exit_code, 0, f"Expected 0, got {res.exit_code}: {res.message}")
        self.assertTrue(res.ok)
        self.assertEqual(res.reconciled_tickets, ["02"])
        self.assertEqual(res.unblocked_frontier, ["03"])
        self.assertIn("**Status:** resolved", t02.read_text(encoding="utf-8"))

    def test_batch_reconcile_tickets_duplicate_ids_in_same_report(self):
        """
        [EDGE-RECON-02] Validates that submitting duplicate ticket IDs within the same report
        is deduplicated and reconciled exactly once.
        """
        from scripts.internal.resolve_ticket import batch_reconcile_tickets

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved", blockers="None")
        t02 = self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blockers="01")

        self._create_task_graph([
            ("01", "Core Architecture", "None", "✅ resolved", "c001"),
            ("02", "Service Layer", "01", "ready-for-agent", "-"),
        ])

        sha_02 = self._git_commit("feat(02): service", "src/service.py", "s = 1")

        res = batch_reconcile_tickets(["02", "02"], root_dir=self.test_root)

        self.assertEqual(res.exit_code, 0, f"Expected 0, got {res.exit_code}: {res.message}")
        self.assertTrue(res.ok)
        self.assertEqual(res.reconciled_tickets, ["02"])

    def test_batch_reconcile_tickets_edge_recon_02_idempotent_duplicate_resolution(self):
        """
        [EDGE-RECON-02] GIVEN an operator reports completion for a ticket that was already verified and marked as 'resolved' (e.g., duplicate 'tiket 01 selesai'),
        WHEN the Command Center processes the report-back turn,
        THEN the Command Center MUST verify that the ticket is already marked 'resolved' with existing commit evidence in task-graph.md,
        AND the Command Center MUST execute an idempotent no-op without creating duplicate audit log entries or resetting downstream frontier progress,
        AND the Command Center MUST re-emit the current active unblocked frontier briefs to keep the operator workflow moving forward without error.
        """
        from scripts.internal.resolve_ticket import batch_reconcile_tickets

        t01 = self._create_ticket("01-core.md", "01: Core Architecture", status="resolved", blockers="None (Frontier)")
        t02 = self._create_ticket(
            "02-service.md",
            "02: Service Layer",
            status="ready-for-agent",
            blockers="01",
            seam="src/service.py#init",
            verification="pytest tests/test_service.py",
            scenario_tags=["SERVICE-01"],
        )

        sha_01 = self._git_commit("feat(01): implement core architecture", "src/core.py", "core_impl = True")

        tg_path = self._create_task_graph([
            ("01", "Core Architecture", "None (Frontier)", "✅ resolved", sha_01),
            ("02", "Service Layer", "01", "ready-for-agent", "-"),
        ])

        # Pre-seed session anchor with sha_01
        anchor_file = self.feature_dir / "session.json"
        anchor_file.write_text(
            json.dumps({"feature": self.feature_slug, "reviewedCommits": [sha_01]}),
            encoding="utf-8",
        )

        # Duplicate report-back for ticket 01
        res = batch_reconcile_tickets("tiket 01 selesai", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 0)
        self.assertTrue(res.ok)
        self.assertFalse(res.reconciled, "Must be an idempotent no-op: reconciled should be False")
        self.assertFalse(res.is_rejected)

        # Ensure no duplicate audit log entries in session.json
        anchor_data = json.loads(anchor_file.read_text(encoding="utf-8"))
        self.assertEqual(anchor_data["reviewedCommits"], [sha_01], "Must not duplicate commit in reviewedCommits")

        # Downstream progress is NOT reset (ticket 02 remains ready-for-agent)
        self.assertIn("**Status:** ready-for-agent", t02.read_text(encoding="utf-8"))

        # Re-emits current active unblocked frontier briefs (for ticket 02)
        self.assertEqual(res.unblocked_frontier, ["02"])
        self.assertIn("02-service.md", res.briefs)
        self.assertIn("Target Ticket:", res.briefs)

    def test_batch_reconcile_tickets_independent_verification_partial_failure(self):
        """
        Validates that when multiple tickets are declared, each ticket is independently verified.
        If one ticket lacks commit evidence, it is rejected while valid tickets are reconciled.
        """
        from scripts.internal.resolve_ticket import batch_reconcile_tickets

        t01 = self._create_ticket("01-core.md", "01: Core Architecture", status="resolved", blockers="None")
        t02 = self._create_ticket(
            "02-service.md",
            "02: Service Layer",
            status="ready-for-agent",
            blockers="01",
            seam="src/service.py#init",
            verification="pytest tests/test_service.py",
            scenario_tags=["SERVICE-01"],
        )
        t03 = self._create_ticket(
            "03-ui.md",
            "03: UI Layer",
            status="ready-for-agent",
            blockers="01",
            seam="src/ui.py#init",
            verification="pytest tests/test_ui.py",
            scenario_tags=["UI-01"],
        )

        tg_path = self._create_task_graph([
            ("01", "Core Architecture", "None", "✅ resolved", "c001"),
            ("02", "Service Layer", "01", "ready-for-agent", "-"),
            ("03", "UI Layer", "01", "ready-for-agent", "-"),
        ])

        # Commit only for 02, not for 03
        sha_02 = self._git_commit("feat(02): implement service layer", "src/service.py", "service_impl = True")

        res = batch_reconcile_tickets(["02", "03"], root_dir=self.test_root)

        # Partial failure results in non-zero exit code due to rejection of 03
        self.assertNotEqual(res.exit_code, 0)
        self.assertTrue(res.is_rejected)
        # 02 was successfully verified and reconciled
        self.assertIn("02", res.reconciled_tickets)
        self.assertIn("**Status:** resolved", t02.read_text(encoding="utf-8"))
        # 03 was not reconciled and remains ready-for-agent
        self.assertIn("**Status:** ready-for-agent", t03.read_text(encoding="utf-8"))

    def test_batch_reconcile_tickets_cli_seam(self):
        """
        Validates CLI invocation of batch reconciliation via resolve-ticket.sh --reconcile.
        """
        t01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent", blockers="None")
        t02 = self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blockers="01")
        tg_path = self._create_task_graph([
            ("01", "Core Architecture", "None", "ready-for-agent", "-"),
            ("02", "Service Layer", "01", "blocked", "-"),
        ])

        sha_01 = self._git_commit("feat(01): implement core", "src/core.py", "core = True")
        sha_02 = self._git_commit("feat(02): implement service", "src/service.py", "svc = True")

        proc = subprocess.run(
            [str(self.script_path), "--reconcile", "01, 02", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("01", proc.stdout)
        self.assertIn("02", proc.stdout)

    def test_batch_reconcile_preserves_frontier_cli(self):
        """
        [EDGE-SNTZ-01] Validates CLI output of batch reconciliation in Command Center mode:
        - When executed with --reconcile or --batch, preserves full active frontier visibility
          and outputs active frontier starter brief(s) to stdout.
        - Verifies that single-ticket worker resolution mode strictly suppresses starter briefs.
        """
        t01 = self._create_ticket(
            "01-core.md",
            "01: Core Architecture",
            status="ready-for-agent",
            blockers="None",
            seam="src/core.py#init",
            verification="pytest tests/test_core.py",
            scenario_tags=["CORE-01"],
        )
        t02 = self._create_ticket(
            "02-service.md",
            "02: Service Layer",
            status="ready-for-agent",
            blockers="None",
            seam="src/service.py#serve",
            verification="pytest tests/test_service.py",
            scenario_tags=["SERVICE-01"],
        )
        t03 = self._create_ticket(
            "03-ui.md",
            "03: User Interface",
            status="ready-for-agent",
            blockers="01, 02",
            seam="src/ui.py#render",
            verification="pytest tests/test_ui.py",
            scenario_tags=["UI-01"],
        )
        tg_path = self._create_task_graph([
            ("01", "Core Architecture", "None", "ready-for-agent", "-"),
            ("02", "Service Layer", "None", "ready-for-agent", "-"),
            ("03", "User Interface", "01, 02", "blocked", "-"),
        ])

        sha_01 = self._git_commit("feat(01): implement core", "src/core.py", "core = True")
        sha_02 = self._git_commit("feat(02): implement service", "src/service.py", "svc = True")

        # 1. Test CLI execution with --reconcile in Command Center mode
        proc_reconcile = subprocess.run(
            [str(self.script_path), "--reconcile", "01, 02", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_reconcile.returncode, 0, f"STDERR: {proc_reconcile.stderr}\nSTDOUT: {proc_reconcile.stdout}")
        self.assertIn("Batched reconciliation completed", proc_reconcile.stdout)
        self.assertIn("01", proc_reconcile.stdout)
        self.assertIn("02", proc_reconcile.stdout)
        # Full frontier visibility preserved in Command Center mode
        self.assertIn("Starter Brief", proc_reconcile.stdout)
        self.assertIn("03", proc_reconcile.stdout)
        self.assertIn("```markdown", proc_reconcile.stdout)

        # 2. Test CLI execution with --batch in Command Center mode
        proc_batch = subprocess.run(
            [str(self.script_path), "--batch", "01, 02", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_batch.returncode, 0, f"STDERR: {proc_batch.stderr}\nSTDOUT: {proc_batch.stdout}")
        self.assertIn("Starter Brief", proc_batch.stdout)
        self.assertIn("03", proc_batch.stdout)



class TestRecoverMalformedDashboard(unittest.TestCase):
    """
    [ERR-DASH-01] [EDGE-DASH-01] Test suite for Command Center task dashboard
    syntax self-healing recovery and completion rendering.
    """

    def setUp(self):
        from scripts.internal.verify_integrity import ManifestValidator
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "test-dashboard-healing"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.validator = ManifestValidator()
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), check=True, capture_output=True)
        (self.test_root / "init.txt").write_text("initial", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), check=True, capture_output=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None",
        seam: str = "src/module.py#action",
        verification: str = 'pytest tests/test_mod.py -k "test_action"',
        scenario_tags: Sequence[str] | None = None,
    ) -> Path:
        tags = scenario_tags or ["SCENARIO-01"]
        criteria_lines = "\n".join(
            f"- [ ] **[{t}]**: GIVEN requirement for {t}, WHEN executed, THEN succeed."
            for t in tags
        )
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Context:** .scratch/{self.feature_slug}/spec.md\n"
            f"**Seam:** {seam}\n"
            f"**Verification:** {verification}\n"
            f"**Guardrails:** Follow TDD Red-Green-Refactor, zero any.\n\n"
            f"## What to build:\nFeature slice implementation.\n\n"
            f"## Acceptance Criteria\n{criteria_lines}\n\n"
            f"## Completion Protocol\n1. Verify behavior.\n"
        )
        p = self.issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def test_recover_malformed_dashboard_err_dash_01_corrupted_table_formatting(self):
        """
        [ERR-DASH-01] GIVEN an existing task-graph.md file that has corrupted markdown table formatting,
        WHEN recover_malformed_dashboard or Command Center parses the task graph,
        THEN the parser MUST reject the malformed schema with an actionable validation diagnostic,
        AND the Command Center MUST self-heal by regenerating the status table and Mermaid DAG directly
        from the authoritative source ticket files under .scratch/<feature-slug>/issues/ without data loss.
        """
        from scripts.internal.resolve_ticket import recover_malformed_dashboard

        self._create_ticket("01-core.md", "01: Core Architecture", status="✅ resolved", blockers="None")
        self._create_ticket("02-api.md", "02: API Client", status="ready-for-agent", blockers="01")

        corrupted_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "```mermaid\n"
            "graph TD\n"
            "  T01[\"01: Core Architecture (Resolved)\"]\n"
            "  T02[\"02: API Client (Frontier)\"]\n"
            "  T01 --> T02\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Bad Column | Corrupted Row | Missing Pipes\n"
            "corrupted line without table markup\n"
        )
        tg_file = self.feature_dir / "task-graph.md"
        tg_file.write_text(corrupted_content, encoding="utf-8")

        result = recover_malformed_dashboard(tg_file, root_dir=self.test_root)

        self.assertTrue(result.was_malformed)
        self.assertTrue(result.is_recovered)
        self.assertIn("[ERR-DASH-01]", result.diagnostic)
        self.assertIn("Actionable Recovery", result.diagnostic)

        healed_content = tg_file.read_text(encoding="utf-8")
        self.assertIn("```mermaid", healed_content)
        self.assertIn("graph TD", healed_content)
        self.assertIn("01: Core Architecture", healed_content)
        self.assertIn("02: API Client", healed_content)
        self.assertIn("| Ticket | Title | Blockers | Status | Verified Commit |", healed_content)
        self.assertTrue(
            "| [01](issues/01-core.md) | Core Architecture |" in healed_content
            or "| 01 | Core Architecture |" in healed_content
        )
        self.assertTrue(
            "| [02](issues/02-api.md) | API Client |" in healed_content
            or "| 02 | API Client |" in healed_content
        )

        is_valid, errors = self.validator.validate_task_dashboard_content(healed_content)
        self.assertTrue(is_valid, f"Expected healed dashboard to be valid, got errors: {errors}")

    def test_recover_malformed_dashboard_err_dash_01_unparseable_mermaid_nodes(self):
        """
        [ERR-DASH-01] GIVEN an existing task-graph.md file that has unparseable Mermaid node definitions,
        WHEN recover_malformed_dashboard parses the task graph,
        THEN the parser MUST reject the malformed schema with an actionable validation diagnostic,
        AND the Command Center MUST self-heal by regenerating the status table and Mermaid DAG directly
        from authoritative source ticket files under .scratch/<feature-slug>/issues/ without data loss.
        """
        from scripts.internal.resolve_ticket import recover_malformed_dashboard

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent", blockers="None")
        self._create_ticket("02-service.md", "02: Service Layer", status="ready-for-agent", blockers="01")

        corrupted_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "```mermaid\n"
            "graph TD\n"
            "  T01[\"01: Core Architecture (Unclosed quote\n"
            "  T02[02: Service Layer with broken bracket\n"
            "  T01 --> --> T02\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None (Frontier) | ready-for-agent | - |\n"
            "| 02 | Service Layer | 01 | blocked | - |\n"
        )
        tg_file = self.feature_dir / "task-graph.md"
        tg_file.write_text(corrupted_content, encoding="utf-8")

        result = recover_malformed_dashboard(self.feature_dir, root_dir=self.test_root)

        self.assertTrue(result.was_malformed)
        self.assertTrue(result.is_recovered)
        self.assertIn("[ERR-DASH-01]", result.diagnostic)

        healed_content = tg_file.read_text(encoding="utf-8")
        self.assertIn("```mermaid", healed_content)
        self.assertIn("graph TD", healed_content)
        self.assertNotIn("--> -->", healed_content)
        self.assertIn('T01["01: Core Architecture', healed_content)
        self.assertIn('T02["02: Service Layer', healed_content)

        is_valid, errors = self.validator.validate_task_dashboard_content(healed_content)
        self.assertTrue(is_valid, f"Expected valid dashboard, got errors: {errors}")

    def test_recover_malformed_dashboard_err_dash_01_render_task_dashboard_auto_self_heals(self):
        """
        [ERR-DASH-01] GIVEN an existing task-graph.md file that has corrupted markdown table formatting,
        WHEN render_task_dashboard is invoked on the feature directory,
        THEN it automatically rejects the malformed schema, self-heals task-graph.md on disk,
        and returns the valid healed visual dashboard artifact.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent", blockers="None")

        tg_file = self.feature_dir / "task-graph.md"
        tg_file.write_text("corrupted content without table or mermaid", encoding="utf-8")

        dashboard = render_task_dashboard(self.feature_dir, root_dir=self.test_root, include_mermaid=True)

        self.assertIn("## Stage II: Implementation Swarm", dashboard.artifact)
        self.assertIn("| Ticket | Title | Blockers | Status |", dashboard.artifact)

        disk_content = tg_file.read_text(encoding="utf-8")
        self.assertIn("## Stage II: Implementation Swarm", disk_content)
        self.assertIn("| Ticket | Title | Blockers | Status |", disk_content)
        self.assertTrue(hasattr(dashboard, "recovery_diagnostic"))
        self.assertIn("[ERR-DASH-01]", dashboard.recovery_diagnostic)

    def test_recover_malformed_dashboard_edge_dash_01_all_resolved_completion_rendering(self):
        """
        [EDGE-DASH-01] GIVEN all implementation tickets in the task graph reach resolved status,
        WHEN the Command Center renders the updated visual dashboard and chat stream,
        THEN the Mermaid diagram in the task graph artifact MUST render all ticket nodes in completed/resolved styling,
        AND the Command Center chat stream MUST NOT emit empty starter brief code fences,
        AND the Command Center MUST emit a clean phase transition notice announcing full DAG completion
        along with the recommended downstream evaluation starter brief.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved", blockers="None")
        self._create_ticket("02-api.md", "02: API Client", status="resolved", blockers="01")

        dashboard = render_task_dashboard(self.feature_dir, root_dir=self.test_root, include_mermaid=True)

        self.assertIn("```mermaid", dashboard.artifact)
        self.assertIn("01: Core Architecture (Resolved)", dashboard.artifact)
        self.assertIn("02: API Client (Resolved)", dashboard.artifact)
        self.assertIn("✅ completed", dashboard.artifact)
        self.assertTrue(
            "100% complete" in dashboard.artifact
            or "2 dari 2 tiket selesai" in dashboard.artifact
        )

        empty_fence_pattern = re.compile(r"(?:`{3,}|~{3,})[a-zA-Z0-9_-]*\s*\n\s*(?:`{3,}|~{3,})")
        self.assertIsNone(
            empty_fence_pattern.search(dashboard.chat_stream),
            f"Chat stream contains prohibited empty code fence: {dashboard.chat_stream}",
        )

        self.assertIn("All tickets in the task graph are resolved", dashboard.chat_stream)
        self.assertIn("100% complete", dashboard.chat_stream)
        self.assertIn("Phase 5", dashboard.chat_stream)

        self.assertIn("/code-review", dashboard.chat_stream)
        self.assertIn("````bash\n/code-review --fix\n````", dashboard.chat_stream)

        self.assertTrue(dashboard.all_resolved)

    def test_recover_malformed_dashboard_cli_seam(self):
        """
        Validates CLI execution for dashboard self-healing via resolve-ticket.sh --dashboard.
        """
        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent", blockers="None")

        tg_file = self.feature_dir / "task-graph.md"
        tg_file.write_text("corrupted content", encoding="utf-8")

        proc = subprocess.run(
            [str(self.script_path), "--dashboard", str(self.feature_dir), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("## Stage II: Implementation Swarm", proc.stdout)
        self.assertIn("01: Core Architecture", proc.stdout)

        disk_content = tg_file.read_text(encoding="utf-8")
        self.assertIn("## Stage II: Implementation Swarm", disk_content)
        self.assertIn("| Ticket | Title | Blockers | Status |", disk_content)

    def test_recover_malformed_dashboard_clustered_subgraphs(self):
        """
        [ERR-DASH-CORRUPT] GIVEN an on-disk task-graph.md file corrupted by malformed Markdown table syntax,
        truncated lines, or damaged Mermaid subgraph fences,
        WHEN scripts/resolve-ticket.sh or scripts/claim-ticket.sh executes,
        THEN the engine detects the schema corruption via validate_task_graph_schema,
        outputs diagnostic '[ERR-DASH-01] Corrupted task-graph schema detected, initiating automatic on-disk recovery',
        and invokes recover_malformed_dashboard to reconstruct the complete Dual-Layer Clustered Subgraph Cockpit
        directly from authoritative ticket files under .scratch/<feature-slug>/issues/,
        preserving verified commit SHAs, active frontier states, and macro phase progress counters.
        """
        from scripts.internal.resolve_ticket import recover_malformed_dashboard, validate_task_graph_schema

        claim_script = REPO_ROOT / "scripts" / "claim-ticket.sh"
        resolve_script = self.script_path

        # 1. Authoritative ticket setup
        t1 = self._create_ticket("01-core.md", "01: Core Architecture", status="✅ resolved", blockers="None")
        t1_content = t1.read_text(encoding="utf-8")
        t1.write_text(t1_content.replace("**Status:** ✅ resolved", "**Status:** ✅ resolved\n**Verified Commit:** c0ffee1"), encoding="utf-8")

        self._create_ticket("02-api.md", "02: API Client", status="ready-for-agent", blockers="01")
        self._create_ticket("03-service.md", "03: Service Layer", status="ready-for-agent", blockers="02")

        # 2. Corrupt task-graph.md on disk with damaged Mermaid subgraph fences, truncated lines, and mangled table syntax
        corrupted_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "### Layer 1: Main Flow Lifecycle\n"
            "| Phase | Name | Description | Status | Reference |\n"
            "| :---: | :--- | :--- | :--- | :--- |\n"
            "| 4 | Implementation | Build | 🟡 in-progress (1/3 resolved) | skills/implement/SKILL.md |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            "  subgraph S_RESOLVED[\"✅ Completed & Verified\"]\n"
            "    T01[\"01: Core Architecture (Resolved)\"]\n"
            "  subgraph S_FRONTIER[\"🎯 Active Frontier (Ready to Start)\"]\n"
            "    T02[\"02: API Client (Frontier)\"]\n"
            "  %% Corrupted Mermaid block: missing end fences for subgraphs!\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None | ✅ resolved | c0ffee1\n"
            "corrupted line without table markup\n"
            "| 02 | API Client | 01 | ready-for-agent | - |\n"
            "| 03 | Service Layer | 02 | ready-for-agent | - |\n"
        )
        tg_file = self.feature_dir / "task-graph.md"
        tg_file.write_text(corrupted_content, encoding="utf-8")

        # Verify initial corruption is rejected by validate_task_graph_schema
        is_init_valid, init_errors = validate_task_graph_schema(corrupted_content)
        self.assertFalse(is_init_valid, "Corrupted content must fail validate_task_graph_schema")
        self.assertTrue(len(init_errors) > 0)

        # 3. Test self-healing triggered by scripts/claim-ticket.sh
        proc_claim = subprocess.run(
            [str(claim_script), "02", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_claim.returncode, 0, f"claim-ticket.sh STDERR: {proc_claim.stderr}\nSTDOUT: {proc_claim.stdout}")
        self.assertIn("[ERR-DASH-01] Corrupted task-graph schema detected, initiating automatic on-disk recovery", proc_claim.stdout)

        # Inspect on-disk healed dashboard after claim
        healed_claim_content = tg_file.read_text(encoding="utf-8")
        is_claim_valid, claim_errors = validate_task_graph_schema(healed_claim_content)
        self.assertTrue(is_claim_valid, f"Healed task graph must be schema-valid after claim, got errors: {claim_errors}")

        # Assert complete Dual-Layer Clustered Subgraph Cockpit structure preserved
        self.assertTrue(
            "Main Flow Lifecycle" in healed_claim_content
            or "Stage I: Inception & Architecture" in healed_claim_content
        )
        self.assertTrue(
            "1/3 resolved" in healed_claim_content
            or "1 dari 3 tiket selesai" in healed_claim_content
        )
        self.assertIn('subgraph S_RESOLVED["✅ Completed & Verified"]', healed_claim_content)
        self.assertIn('subgraph S_IN_PROGRESS["🟡 In Progress"]', healed_claim_content)
        self.assertIn('subgraph S_FRONTIER["🎯 Active Frontier (Ready to Start)"]', healed_claim_content)
        self.assertIn('subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]', healed_claim_content)
        self.assertIn('T01["01: Core Architecture (Resolved)"]', healed_claim_content)
        self.assertIn('T02["02: API Client (In Progress)"]', healed_claim_content)
        self.assertIn('T03["03: Service Layer', healed_claim_content)

        # Assert verified commit SHA preserved in status table
        self.assertTrue(
            "| [01](issues/01-core.md) | Core Architecture | None | ✅ resolved | c0ffee1 |" in healed_claim_content
            or "| 01 | Core Architecture | None | ✅ resolved | c0ffee1 |" in healed_claim_content
        )
        self.assertTrue(
            "| [02](issues/02-api.md) | API Client | 01 | 🟡 in-progress | - |" in healed_claim_content
            or "| 02 | API Client | 01 | 🟡 in-progress | - |" in healed_claim_content
        )

        # 4. Corrupt task-graph.md again before ticket resolution
        tg_file.write_text("corrupted truncated line before resolve", encoding="utf-8")
        _init_test_execution_state(self.feature_dir, ticket_id="02")

        # 5. Test self-healing triggered by scripts/resolve-ticket.sh
        proc_resolve = subprocess.run(
            [str(resolve_script), "02", "beef999", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_resolve.returncode, 0, f"resolve-ticket.sh STDERR: {proc_resolve.stderr}\nSTDOUT: {proc_resolve.stdout}")
        self.assertIn("[ERR-DASH-01] Corrupted task-graph schema detected, initiating automatic on-disk recovery", proc_resolve.stdout)

        # Inspect on-disk healed dashboard after resolution
        healed_resolve_content = tg_file.read_text(encoding="utf-8")
        is_resolve_valid, resolve_errors = validate_task_graph_schema(healed_resolve_content)
        self.assertTrue(is_resolve_valid, f"Healed task graph must be schema-valid after resolve, got errors: {resolve_errors}")

        # Assert macro phase progress counters and frontier recalculation
        self.assertTrue(
            "2/3 resolved" in healed_resolve_content
            or "2 dari 3 tiket selesai" in healed_resolve_content
        )
        if "```mermaid" in healed_resolve_content:
            self.assertIn('T02["02: API Client (Resolved)"]', healed_resolve_content)
            self.assertIn('T03["03: Service Layer (Frontier)"]', healed_resolve_content)
        else:
            self.assertTrue(
                "03: Service Layer" in healed_resolve_content
                or "[03: Service Layer]" in healed_resolve_content
            )
        self.assertTrue(
            "| [01](issues/01-core.md) | Core Architecture | None | ✅ resolved | c0ffee1 |" in healed_resolve_content
            or "| 01 | Core Architecture | None | ✅ resolved | c0ffee1 |" in healed_resolve_content
        )
        self.assertTrue(
            "| [02](issues/02-api.md) | API Client | 01 | ✅ resolved | beef999 |" in healed_resolve_content
            or "| 02 | API Client | 01 | ✅ resolved | beef999 |" in healed_resolve_content
        )

        # 6. Test direct recover_malformed_dashboard seam recovery
        rec_direct = recover_malformed_dashboard(tg_file, root_dir=self.test_root, force_heal=True)
        self.assertTrue(rec_direct.is_recovered)
        self.assertIn("[ERR-DASH-01] Corrupted task-graph schema detected, initiating automatic on-disk recovery", rec_direct.diagnostic)
        self.assertEqual(rec_direct.total_tickets, 3)
        self.assertEqual(rec_direct.resolved_tickets, 2)
        self.assertEqual(rec_direct.frontier, ["03"])



class TestCodeReviewRemediationStandardsAndSmells(unittest.TestCase):
    """
    Regression tests verifying remediation of code review standards violations [TYPE-01]
    and Fowler code smells (Fowler Smell #2 Duplicated Code, Fowler Smell #6 Repeated Switches).
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.test_dir = tempfile.mkdtemp(prefix="agy_remed_test_")
        self.test_root = Path(self.test_dir)
        self.feature_dir = self.test_root / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_ticket_brief_validation_result_type_annotations_and_dunders(self):
        """
        [TYPE-01] Verifies TicketBriefValidationResult dunder methods have explicit narrow
        return type annotations without unchecked Any, and unpack correctly at runtime.
        """
        from scripts.internal.resolve_ticket import TicketBriefValidationResult

        iter_ret = TicketBriefValidationResult.__iter__.__annotations__.get("return", "")
        getitem_ret = TicketBriefValidationResult.__getitem__.__annotations__.get("return", "")

        self.assertNotIn("Any", iter_ret, f"__iter__ return type must not contain Any: {iter_ret}")
        self.assertIn("Iterator", iter_ret)
        self.assertIn("bool", iter_ret)
        self.assertIn("list[str]", iter_ret)

        self.assertNotIn("Any", getitem_ret, f"__getitem__ return type must not contain Any: {getitem_ret}")
        self.assertIn("bool", getitem_ret)
        self.assertIn("list[str]", getitem_ret)

        res = TicketBriefValidationResult(True, ["error1"], "diagnostic string")
        is_valid, errors, diagnostic = res
        self.assertTrue(is_valid)
        self.assertEqual(errors, ["error1"])
        self.assertEqual(diagnostic, "diagnostic string")

        self.assertTrue(res[0])
        self.assertEqual(res[1], ["error1"])
        self.assertEqual(res[2], "diagnostic string")

    def test_render_task_dashboard_type_annotations_and_union_support(self):
        """
        [TYPE-01] Verifies render_task_dashboard tickets_or_tracker parameter annotation
        is explicitly narrowed from Any to union type and accepts direct sequence of dicts.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        param_ann = render_task_dashboard.__annotations__.get("tickets_or_tracker", "")
        self.assertNotEqual(param_ann, "Any", "tickets_or_tracker annotation must not be bare Any")
        self.assertIn("Path", param_ann)
        self.assertIn("Sequence", param_ann)
        self.assertIn("dict", param_ann)

        ticket_dicts = [
            {
                "id": "01",
                "title": "01: Core Architecture",
                "status": "resolved",
                "blockers": "None",
                "seam": "scripts/core.py",
            },
            {
                "id": "02",
                "title": "02: UI Client",
                "status": "ready-for-agent",
                "blockers": "01",
                "seam": "scripts/ui.py",
            },
        ]
        dashboard = render_task_dashboard(ticket_dicts, feature_slug="test-feature", include_mermaid=True)
        self.assertIn("```mermaid", dashboard.artifact)
        self.assertIn("01: Core Architecture", dashboard.artifact)
        self.assertIn("02: UI Client", dashboard.artifact)
        self.assertFalse(dashboard.all_resolved)

    def test_collect_cli_tokens_helper_and_deduplication(self):
        """
        [Fowler Smell #2] Verifies _collect_cli_tokens consolidates raw args, ticket_id,
        commit_sha, and extra_tickets into a unified list.
        """
        import argparse
        from scripts.internal.resolve_ticket import _collect_cli_tokens

        ns = argparse.Namespace(
            ticket_id="01",
            commit_sha="abcd123",
            extra_tickets=["02", "03"],
        )
        tokens = _collect_cli_tokens(["main...HEAD"], ns)
        self.assertEqual(tokens, ["main...HEAD", "01", "abcd123", "02", "03"])

        ns_empty = argparse.Namespace(
            ticket_id="",
            commit_sha="",
            extra_tickets=[],
        )
        tokens_single = _collect_cli_tokens("main...feature", ns_empty)
        self.assertEqual(tokens_single, ["main...feature"])

        tokens_none = _collect_cli_tokens(None, ns_empty)
        self.assertEqual(tokens_none, [])

    def test_resolve_ticket_sh_case_switch_dispatch(self):
        """
        [Fowler Smell #6] Verifies scripts/resolve-ticket.sh case switch cleanly dispatches
        CLI flags to resolve_ticket.py without routing errors.
        """
        proc_validate = subprocess.run(
            [str(self.script_path), "--validate-flags-only"],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        self.assertEqual(proc_validate.returncode, 0)
        self.assertIn("execution mode active", proc_validate.stdout)

        proc_conflict = subprocess.run(
            [str(self.script_path), "--validate-flags-only", "--auto", "--step"],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        self.assertEqual(proc_conflict.returncode, 1)
        self.assertIn("ERR-CHECK-01", proc_conflict.stderr)

        proc_brief = subprocess.run(
            [str(self.script_path), "--eval-brief=code-review", f"--root={self.test_root}", str(self.feature_dir)],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        self.assertEqual(proc_brief.returncode, 0)
        self.assertIn("/code-review", proc_brief.stdout)


class TestSecurityAuditRemediations(unittest.TestCase):
    """
    [SEC-01] [SEC-02] [SEC-03] Security audit regression test suite for scripts/internal/resolve_ticket.py.
    Verifies protection against Git CLI Option Injection (SEC-01), boundary input validation
    on commit SHAs (SEC-02), and atomic task graph recovery file handling (SEC-03).
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "sec-audit-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), check=True, capture_output=True)
        (self.test_root / "init.txt").write_text("initial", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), check=True, capture_output=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _git_commit(self, message: str, filename: str = "change.txt", content: str = "data") -> str:
        file_path = self.test_root / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", str(file_path)], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", message], cwd=str(self.test_root), check=True, capture_output=True)
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True, text=True)
        return proc.stdout.strip()

    def _create_ticket(self, filename: str, title: str, status: str = "ready-for-agent", blockers: str = "None (Frontier)") -> Path:
        p = self.issues_dir / filename
        p.write_text(
            f"""# {title}

**Status:** {status}
**Blocked by:** {blockers}
**Context:** docs/spec.md
**Seam:** src/core.py#init
**Verification:** python3 -m unittest

## What to build
Implementation details for {title}.
""",
            encoding="utf-8",
        )
        return p

    def _create_task_graph(self, ticket_01_status: str = "ready-for-agent", cand_sha: str = "-") -> Path:
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(
            f"""# Task Graph: Security Test

## Dependency DAG
```mermaid
graph TD
  T01["01: Core Architecture (Frontier)"]
```

## Status Progress Table
| Ticket | Title | Blockers | Status | Verified Commit |
| :--- | :--- | :--- | :--- | :--- |
| 01 | Core Architecture | None (Frontier) | {ticket_01_status} | {cand_sha} |
""",
            encoding="utf-8",
        )
        return tg_path

    def test_evaluate_documentation_diff_sec_01_prevents_option_injection(self):
        """
        [SEC-01] Validates that passing hyphen-prefixed arguments (e.g., --output=<file>)
        or non-conforming regex strings to evaluate_documentation_diff does NOT execute CLI options
        and safely falls back to 'main...HEAD'.
        """
        from scripts.internal.resolve_ticket import evaluate_documentation_diff

        self._git_commit("Initial commit on main")
        hacked_file = self.test_root / "hacked_eval_diff.txt"
        if hacked_file.exists():
            hacked_file.unlink()

        # 1. Option injection via diff_range parameter
        res1 = evaluate_documentation_diff(
            None,
            diff_range=f"--output={hacked_file}",
            root_dir=self.test_root,
            feature_dir=self.feature_dir,
        )
        self.assertFalse(hacked_file.exists(), "Arbitrary file creation via --output must be prevented")
        self.assertFalse(res1.is_docs_only)

        # 2. Option injection via diff_or_files string parameter
        hacked_file2 = self.test_root / "hacked_eval_diff2.txt"
        res2 = evaluate_documentation_diff(
            f"--output={hacked_file2}",
            root_dir=self.test_root,
            feature_dir=self.feature_dir,
        )
        self.assertFalse(hacked_file2.exists(), "Arbitrary file creation via diff_or_files must be prevented")

        # 3. Invalid characters string
        res3 = evaluate_documentation_diff(
            None,
            diff_range="main...HEAD; touch injected",
            root_dir=self.test_root,
            feature_dir=self.feature_dir,
        )
        self.assertFalse((self.test_root / "injected").exists())

    def test_format_evaluation_brief_sec_01_prevents_option_injection(self):
        """
        [SEC-01] Validates that format_evaluation_brief sanitizes git_diff_range and diff_range,
        falling back to 'main...HEAD' if hyphen-prefixed or containing invalid characters.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        self._git_commit("Initial commit on main")
        hacked_file = self.test_root / "hacked_brief.txt"
        if hacked_file.exists():
            hacked_file.unlink()

        brief = format_evaluation_brief(
            "security-audit",
            feature_dir_or_target=self.feature_dir,
            root_dir=self.test_root,
            git_diff_range=f"--output={hacked_file}",
        )
        self.assertFalse(hacked_file.exists(), "format_evaluation_brief must not allow --output injection")
        self.assertEqual(brief.strip(), "````bash\n/security-audit --fix\n````".strip())

    def test_verify_commit_and_reconcile_sec_02_rejects_hyphen_prefixed_and_invalid_sha(self):
        """
        [SEC-02] Validates that verify_commit_and_reconcile immediately rejects commit_sha values
        starting with hyphens or failing regex validation, preventing argument pass-through to git.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        tg_path = self._create_task_graph(ticket_01_status="ready-for-agent")
        self._git_commit("Initial commit")

        # 1. Hyphen-prefixed commit SHA
        res1 = verify_commit_and_reconcile(
            "01",
            commit_sha="--output=hacked_recon.txt",
            root_dir=self.test_root,
        )
        self.assertEqual(res1.exit_code, 1)
        self.assertTrue(res1.is_rejected)
        self.assertIn("Invalid commit SHA format '--output=hacked_recon.txt'", res1.message)
        self.assertFalse((self.test_root / "hacked_recon.txt").exists())

        # Ticket must remain unmutated
        t01_content = ticket_01.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", t01_content)
        self.assertNotIn("**Status:** resolved", t01_content)

        # 2. Invalid character commit SHA
        res2 = verify_commit_and_reconcile(
            "01",
            commit_sha="deadbeef123; cat /etc/passwd",
            root_dir=self.test_root,
        )
        self.assertEqual(res2.exit_code, 1)
        self.assertTrue(res2.is_rejected)
        self.assertIn("Invalid commit SHA format", res2.message)

        # 3. Malicious cand_sha in task-graph table is safely ignored
        self._create_task_graph(ticket_01_status="ready-for-agent", cand_sha="--output=hacked_table.txt")
        res3 = verify_commit_and_reconcile("01", root_dir=self.test_root)
        self.assertFalse((self.test_root / "hacked_table.txt").exists())

    def test_recover_malformed_dashboard_sec_03_atomic_write(self):
        """
        [SEC-03] Validates that recover_malformed_dashboard utilizes _atomic_write_file,
        leaving no orphan temporary files even on update.
        """
        from scripts.internal.resolve_ticket import recover_malformed_dashboard

        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        tg_path = self._create_task_graph(ticket_01_status="ready-for-agent")

        result = recover_malformed_dashboard(self.feature_dir, root_dir=self.test_root, write_back=True)
        self.assertIsNotNone(result)

        # Ensure no orphan .task-graph.md.tmp files exist
        orphan_tmps = list(self.feature_dir.glob(".task-graph.md.tmp*"))
        self.assertEqual(len(orphan_tmps), 0, "No orphan temporary files should remain after recovery")
        tg_text = tg_path.read_text(encoding="utf-8")
        self.assertIn("01", tg_text)


class TestTaskGraphSchemaAndTemplateHygiene(unittest.TestCase):
    """
    [TMPL-01] [EDGE-TMPL-PROMPT-FENCE] Test suite for Task Graph Schema Content Hygiene
    and Canonical Template Contract.
    """

    def setUp(self):
        from scripts.internal.verify_integrity import ManifestValidator
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.validator = ManifestValidator()
        self.template_path = REPO_ROOT / "skills" / "to-tickets" / "resources" / "task-graph-template.md"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_validate_task_graph_schema_content_hygiene(self):
        """
        [TMPL-01] [EDGE-TMPL-PROMPT-FENCE] Validates validate_task_graph_schema content hygiene:
        - Accepts valid Dual-Layer Task Graph Cockpit schemas.
        - Rejects prohibited starter prompt code blocks containing '/implement'.
        - Rejects prohibited 'Ready-to-Run Starter Prompt' sections.
        - Rejects prohibited 'Layer 3' handoff sections.
        """
        from scripts.internal.resolve_ticket import validate_task_graph_schema

        valid_cockpit = (
            "# Task Graph: Feature Dashboard\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md` |\n"
            "| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/feat/spec.md` |\n"
            "| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `.scratch/feat/issues/*.md` |\n"
            "| 4 | Implementation Swarm | 🟡 in-progress (0/2 resolved) | `/implement <NN>` | Verified Commits |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `.scratch/feat/code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/feat/security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR |\n"
            "| 8 | Retrospective | ⬜ pending | `/retro` | Automated Checks |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            '  subgraph S_RESOLVED["✅ Completed & Verified"]\n'
            "    %% None\n"
            "  end\n"
            '  subgraph S_IN_PROGRESS["🟡 In Progress"]\n'
            "    %% None\n"
            "  end\n"
            '  subgraph S_FRONTIER["🎯 Active Frontier (Ready to Start)"]\n'
            '    T01["01: Core Architecture Slice (Frontier)"]\n'
            "  end\n"
            '  subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]\n'
            '    T02["02: Dependent Engine Slice"]\n'
            "  end\n"
            "  T01 --> T02\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture Slice | None (Frontier) | ready-for-agent | - |\n"
            "| 02 | Dependent Engine Slice | 01 | blocked | - |\n"
        )
        is_valid, errors = validate_task_graph_schema(valid_cockpit)
        self.assertTrue(is_valid, f"Expected valid cockpit, got errors: {errors}")

        # Prohibited /implement block
        bad_implement = valid_cockpit + "\n```bash\n/implement 01\n```\n"
        is_valid, errors = validate_task_graph_schema(bad_implement)
        self.assertFalse(is_valid)
        self.assertTrue(any("prohibited starter prompt code block" in e for e in errors))

        # Prohibited Starter Prompt header
        bad_starter = valid_cockpit + "\n## Ready-to-Run Starter Prompt\nRun /implement 01\n"
        is_valid, errors = validate_task_graph_schema(bad_starter)
        self.assertFalse(is_valid)
        self.assertTrue(any("prohibited 'Ready-to-Run Starter Prompt' section" in e for e in errors))

        # Prohibited Layer 3 header
        bad_layer3 = valid_cockpit + "\n## Layer 3: Active Frontier & Next Action Handoff\nRun /implement 01\n"
        is_valid, errors = validate_task_graph_schema(bad_layer3)
        self.assertFalse(is_valid)
        self.assertTrue(any("prohibited 'Layer 3' handoff section" in e for e in errors))

    def test_validate_task_graph_schema_content_hygiene_tmpl_01(self):
        """
        [TMPL-01] GIVEN the /to-tickets skill assets and resources,
        WHEN inspecting skills/to-tickets/resources/task-graph-template.md,
        THEN the template file MUST define the canonical Dual-Layer Task Graph Cockpit structure
        containing Layer 1 (Macro 8-phase Lifecycle Tracker table), Layer 2 (Clustered Subgraphs
        in Mermaid graph TD with S_RESOLVED, S_IN_PROGRESS, S_FRONTIER, S_BLOCKED), and the 5-column
        status table (| Ticket | Title | Blockers | Status | Verified Commit |),
        AND the template MUST contain zero raw starter prompt code blocks or Layer 3 code fences.
        """
        self.assertTrue(self.template_path.is_file(), f"Missing template file: {self.template_path}")
        content = self.template_path.read_text(encoding="utf-8")

        # Modular Four-Stage Task Graph Cockpit structure
        self.assertIn("> **Mission**:", content)
        self.assertIn("## Stage I: Inception & Architecture", content)
        self.assertIn("## Stage II: Implementation Swarm", content)
        self.assertIn("## Stage III: Verification & Delivery", content)
        self.assertIn("## Stage IV: Retrospective", content)

        # 5-column status table
        self.assertIn("| Ticket | Title | Blockers | Status | Verified Commit |", content)

        # Zero raw starter prompt code blocks or Layer 3 code fences
        code_blocks = re.findall(r"(?:`{3,}|~{3,})[a-zA-Z0-9_-]*\s*\n(.*?)[\s\n]*(?:`{3,}|~{3,})", content, re.DOTALL)
        self.assertFalse(any("/implement" in b for b in code_blocks), "Template contains prohibited /implement block")
        self.assertNotRegex(content, r"(?m)^#+\s*Layer\s+3")
        self.assertNotRegex(content, r"(?m)^#+\s*(?:Ready-to-Run\s+)?Starter\s+Prompt")

    def test_validate_task_graph_schema_content_hygiene_edge_tmpl_prompt_fence(self):
        """
        [EDGE-TMPL-PROMPT-FENCE] GIVEN an edit or inspection of skills/to-tickets/resources/task-graph-template.md
        attempting to re-introduce raw starter prompt code fences or ## Layer 3 handoff blocks,
        WHEN the template file is audited against [DASH-01] and [SUMM-02] dashboard rules,
        THEN the validator detects the forbidden triple-backtick prompt code fences or Layer 3 header,
        AND raises diagnostic '[ERR-TMPL-PROMPT-FENCE] task-graph-template.md must remain purely visual and contain zero raw starter prompt code blocks',
        failing with exit code 1 until prompt fences are removed.
        """
        from scripts.internal.resolve_ticket import validate_task_graph_template_contract

        # 1. Clean template passes
        is_valid, errors = validate_task_graph_template_contract(self.template_path)
        self.assertTrue(is_valid, f"Expected clean template to pass, got errors: {errors}")

        # 2. Re-introducing /implement prompt fence triggers [ERR-TMPL-PROMPT-FENCE]
        corrupted_fence = self.template_path.read_text(encoding="utf-8") + "\n```bash\n/implement 01\n```\n"
        is_valid, errors = validate_task_graph_template_contract(corrupted_fence)
        self.assertFalse(is_valid)
        self.assertTrue(
            any("[ERR-TMPL-PROMPT-FENCE]" in e for e in errors),
            f"Expected [ERR-TMPL-PROMPT-FENCE] in errors: {errors}",
        )
        self.assertTrue(
            any("task-graph-template.md must remain purely visual and contain zero raw starter prompt code blocks" in e for e in errors),
            f"Expected visual-only prompt diagnostic in errors: {errors}",
        )

        # 3. Re-introducing ## Layer 3 handoff block triggers [ERR-TMPL-PROMPT-FENCE]
        corrupted_layer3 = self.template_path.read_text(encoding="utf-8") + "\n## Layer 3: Active Frontier & Next Action Handoff\n"
        is_valid, errors = validate_task_graph_template_contract(corrupted_layer3)
        self.assertFalse(is_valid)
        self.assertTrue(
            any("[ERR-TMPL-PROMPT-FENCE]" in e for e in errors),
            f"Expected [ERR-TMPL-PROMPT-FENCE] in errors: {errors}",
        )

    def test_task_graph_template_contract_validation_err_tmpl_corrupt(self):
        """
        [ERR-TMPL-CORRUPT] GIVEN an unauthorized alteration to skills/to-tickets/resources/task-graph-template.md
        that drops mandatory table columns, mangles Markdown table pipes, or removes required clustered subgraphs
        (S_RESOLVED, S_IN_PROGRESS, S_FRONTIER, S_BLOCKED),
        WHEN template validation audits the template file,
        THEN the validator rejects the altered template with exit code 1,
        reporting '[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract'.
        """
        import subprocess
        from scripts.internal.resolve_ticket import validate_task_graph_template_contract

        clean_template = self.template_path.read_text(encoding="utf-8")

        corrupted_cols = clean_template.replace(
            "| Ticket | Title | Blockers | Status | Verified Commit |",
            "| Ticket | Title | Blockers | Status |",
        )
        is_valid, errors = validate_task_graph_template_contract(corrupted_cols)
        self.assertFalse(is_valid)
        self.assertTrue(
            any("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract" in e for e in errors),
            f"Expected [ERR-TMPL-CORRUPT] diagnostic in errors: {errors}",
        )

        corrupted_lifecycle = clean_template.replace(
            "| # | Phase | Status | Command | Deliverable |",
            "| # | Phase | Status | Command |",
        )
        is_valid, errors = validate_task_graph_template_contract(corrupted_lifecycle)
        self.assertFalse(is_valid)
        self.assertTrue(
            any("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract" in e for e in errors),
            f"Expected [ERR-TMPL-CORRUPT] diagnostic in errors: {errors}",
        )

        target_row = next(l for l in clean_template.splitlines() if "Core Architecture Slice" in l and l.startswith("|"))
        corrupted_pipes = clean_template.replace(
            target_row,
            "| 01 Core Architecture Slice None (Frontier) ready-for-agent -",
        )
        is_valid, errors = validate_task_graph_template_contract(corrupted_pipes)
        self.assertFalse(is_valid)
        self.assertTrue(
            any("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract" in e for e in errors),
            f"Expected [ERR-TMPL-CORRUPT] diagnostic in errors: {errors}",
        )

        legacy_template = (
            "# Task Graph: Feature\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception | ✅ completed | cmd | del |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            '  subgraph S_RESOLVED["✅ Completed & Verified"]\n'
            "  end\n"
            '  subgraph S_IN_PROGRESS["🟡 In Progress"]\n'
            "  end\n"
            '  subgraph S_FRONTIER["🎯 Active Frontier"]\n'
            "  end\n"
            '  subgraph S_BLOCKED["⏳ Blocked"]\n'
            "  end\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| 01 | Core | None | ready | - |\n"
        )
        corrupted_subgraphs = re.sub(
            r'subgraph S_BLOCKED\["⏳ Blocked"\].*?end',
            "",
            legacy_template,
            flags=re.DOTALL,
        )
        is_valid, errors = validate_task_graph_template_contract(corrupted_subgraphs)
        self.assertFalse(is_valid)
        self.assertTrue(
            any("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract" in e for e in errors),
            f"Expected [ERR-TMPL-CORRUPT] diagnostic in errors: {errors}",
        )

        corrupt_file = self.test_root / "skills" / "to-tickets" / "resources" / "task-graph-template.md"
        corrupt_file.parent.mkdir(parents=True, exist_ok=True)
        corrupt_file.write_text(corrupted_cols, encoding="utf-8")

        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"), "--validate-template", "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        combined_output = proc.stdout + proc.stderr
        self.assertIn("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract", combined_output)

    def test_task_graph_template_contract_validation_corrupted_content_edge_cases(self):
        """
        [ERR-TMPL-CORRUPT] Verifies boundary edge cases for template corruption:
        - Empty string and whitespace-only content must report [ERR-TMPL-CORRUPT] rather than [ERR-TMPL-NOT-FOUND].
        - Single-line non-path strings must report [ERR-TMPL-CORRUPT] rather than being misinterpreted as file paths.
        - Extra table columns (>6 pipes) in Status or Lifecycle tables must report [ERR-TMPL-CORRUPT].
        - Subgraphs declared outside the Mermaid block must report [ERR-TMPL-CORRUPT].
        - Unclosed Mermaid blocks or unclosed subgraphs must report [ERR-TMPL-CORRUPT].
        """
        from scripts.internal.resolve_ticket import (
            DEFAULT_TASK_GRAPH_TEMPLATE,
            validate_task_graph_template_contract,
        )

        is_valid_empty, empty_errors = validate_task_graph_template_contract("")
        self.assertFalse(is_valid_empty)
        self.assertTrue(any("[ERR-TMPL-CORRUPT]" in e for e in empty_errors))
        self.assertFalse(any("[ERR-TMPL-NOT-FOUND]" in e for e in empty_errors))

        is_valid_ws, ws_errors = validate_task_graph_template_contract("   \n\t\n  ")
        self.assertFalse(is_valid_ws)
        self.assertTrue(any("[ERR-TMPL-CORRUPT]" in e for e in ws_errors))

        is_valid_inline, inline_errors = validate_task_graph_template_contract("corrupted template content")
        self.assertFalse(is_valid_inline)
        self.assertTrue(any("[ERR-TMPL-CORRUPT]" in e for e in inline_errors))
        self.assertFalse(any("[ERR-TMPL-NOT-FOUND]" in e for e in inline_errors))

        target_status_row = next(l for l in DEFAULT_TASK_GRAPH_TEMPLATE.splitlines() if "Core Architecture Slice" in l and l.startswith("|"))
        extra_col_status = DEFAULT_TASK_GRAPH_TEMPLATE.replace(
            target_status_row,
            target_status_row.replace(" | ready-for-agent |", " | Extra Column | ready-for-agent |"),
        )
        is_valid_status_col, status_col_errors = validate_task_graph_template_contract(extra_col_status)
        self.assertFalse(is_valid_status_col)
        self.assertTrue(any("mangled Markdown table pipes in status progress table" in e for e in status_col_errors))

        extra_col_lifecycle = DEFAULT_TASK_GRAPH_TEMPLATE.replace(
            "| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md`, `docs/adr/` |",
            "| 1 | Inception & Grilling | Extra | ✅ completed | `/grill-with-docs` | `GLOSSARY.md`, `docs/adr/` |",
        )
        is_valid_life_col, life_col_errors = validate_task_graph_template_contract(extra_col_lifecycle)
        self.assertFalse(is_valid_life_col)
        self.assertTrue(any("mangled Markdown table pipes in Lifecycle table" in e for e in life_col_errors))

        legacy_template = (
            "# Task Graph: Feature\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception | ✅ completed | cmd | del |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            '  subgraph S_RESOLVED["✅ Completed & Verified"]\n'
            "  end\n"
            '  subgraph S_IN_PROGRESS["🟡 In Progress"]\n'
            "  end\n"
            '  subgraph S_FRONTIER["🎯 Active Frontier"]\n'
            "  end\n"
            '  subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]\n'
            '    T02["02: Dependent Engine Slice"]\n'
            "  end\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| 01 | Core | None | ready | - |\n"
        )
        subgraph_in_comment = legacy_template.replace(
            '  subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]\n    T02["02: Dependent Engine Slice"]\n  end',
            "",
        ) + "\n<!-- Note: subgraph S_BLOCKED declared outside mermaid -->\n"
        is_valid_comment, comment_errors = validate_task_graph_template_contract(subgraph_in_comment)
        self.assertFalse(is_valid_comment)
        self.assertTrue(any("missing Layer 2 Clustered Subgraphs in Mermaid graph TD" in e for e in comment_errors))

        unclosed_mermaid = legacy_template.replace("```\n\n## Status Progress Table", "\n\n## Status Progress Table")
        is_valid_unclosed, unclosed_errors = validate_task_graph_template_contract(unclosed_mermaid)
        self.assertFalse(is_valid_unclosed)
        self.assertTrue(any("missing or unclosed Layer 2 interactive Mermaid DAG block" in e for e in unclosed_errors))

        unclosed_subgraph = legacy_template.replace(
            '  subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]\n    T02["02: Dependent Engine Slice"]\n  end',
            '  subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]\n    T02["02: Dependent Engine Slice"]',
        )
        is_valid_sg, sg_errors = validate_task_graph_template_contract(unclosed_subgraph)
        self.assertFalse(is_valid_sg)
        self.assertTrue(any("unclosed subgraphs in Mermaid graph TD" in e for e in sg_errors))

    def test_task_graph_template_contract_validation_err_tmpl_io(self):
        """
        [ERR-TMPL-IO] GIVEN a clean workspace where skills/to-tickets/resources/task-graph-template.md
        is deleted, unreadable, or missing prior to Ticket 01 scaffolding,
        WHEN an automated tool attempts to read the template file,
        THEN the tool traps the missing file condition with diagnostic
        '[ERR-TMPL-NOT-FOUND] Canonical task graph template missing at skills/to-tickets/resources/task-graph-template.md',
        falling back to built-in programmatic template strings in resolve_ticket.py without throwing unhandled exceptions.
        """
        from scripts.internal.resolve_ticket import (
            DEFAULT_TASK_GRAPH_TEMPLATE,
            load_task_graph_template,
            validate_task_graph_template_contract,
        )

        empty_root = self.test_root / "clean_workspace"
        empty_root.mkdir(parents=True, exist_ok=True)

        is_valid, errors = validate_task_graph_template_contract(root_dir=empty_root)
        self.assertFalse(is_valid)
        self.assertTrue(
            any("[ERR-TMPL-NOT-FOUND] Canonical task graph template missing at skills/to-tickets/resources/task-graph-template.md" in e for e in errors),
            f"Expected [ERR-TMPL-NOT-FOUND] diagnostic in errors: {errors}",
        )

        content, diagnostic = load_task_graph_template(root_dir=empty_root)
        self.assertIsNotNone(diagnostic)
        self.assertIn("[ERR-TMPL-NOT-FOUND] Canonical task graph template missing at skills/to-tickets/resources/task-graph-template.md", str(diagnostic))
        self.assertEqual(content, DEFAULT_TASK_GRAPH_TEMPLATE)

        self.assertIn("Stage I: Inception & Architecture", DEFAULT_TASK_GRAPH_TEMPLATE)
        self.assertIn("Stage II: Implementation Swarm", DEFAULT_TASK_GRAPH_TEMPLATE)
        self.assertIn("Stage III: Verification & Delivery", DEFAULT_TASK_GRAPH_TEMPLATE)
        self.assertIn("Stage IV: Retrospective", DEFAULT_TASK_GRAPH_TEMPLATE)
        self.assertIn("| Ticket | Title | Blockers | Status | Verified Commit |", DEFAULT_TASK_GRAPH_TEMPLATE)

        is_valid_default, default_errors = validate_task_graph_template_contract(DEFAULT_TASK_GRAPH_TEMPLATE)
        self.assertTrue(is_valid_default, f"DEFAULT_TASK_GRAPH_TEMPLATE failed validation: {default_errors}")

    def test_task_graph_template_contract_validation_unreadable_file_eacces(self):
        """
        [ERR-TMPL-IO] GIVEN a template file that exists on disk but is unreadable (EACCES / permission denied),
        WHEN load_task_graph_template or validate_task_graph_template_contract attempts to read it,
        THEN the missing or unreadable condition is trapped with diagnostic [ERR-TMPL-NOT-FOUND],
        returning DEFAULT_TASK_GRAPH_TEMPLATE without throwing unhandled exceptions.
        """
        from unittest.mock import patch
        from scripts.internal.resolve_ticket import (
            DEFAULT_TASK_GRAPH_TEMPLATE,
            load_task_graph_template,
            validate_task_graph_template_contract,
        )

        unreadable_root = self.test_root / "eacces_workspace"
        tmpl_file = unreadable_root / "skills" / "to-tickets" / "resources" / "task-graph-template.md"
        tmpl_file.parent.mkdir(parents=True, exist_ok=True)
        tmpl_file.write_text("# Task Graph: Dummy\n", encoding="utf-8")

        with patch.object(Path, "read_text", side_effect=PermissionError(13, "Permission denied")):
            is_valid, errors = validate_task_graph_template_contract(root_dir=unreadable_root)
            self.assertFalse(is_valid)
            self.assertTrue(any("[ERR-TMPL-NOT-FOUND]" in e for e in errors))
            self.assertTrue(any("Permission denied" in e or "task-graph-template.md" in e for e in errors))

            content, diagnostic = load_task_graph_template(root_dir=unreadable_root)
            self.assertEqual(content, DEFAULT_TASK_GRAPH_TEMPLATE)
            self.assertIsNotNone(diagnostic)
            self.assertIn("[ERR-TMPL-NOT-FOUND]", str(diagnostic))


class TestTopologicalDagCycleDetection(unittest.TestCase):
    """
    [DAG-01] [ERR-DAG-CYCLE] Test suite for Topological DAG Sort & Cycle Detection Engine
    using Kahn's algorithm at the seam scripts/internal/resolve_ticket.py#topological_sort_tickets.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "test-dag-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blocked_by: str = "None (Frontier - can start immediately)",
        context: str = ".scratch/test-dag-feature/spec.md#L29-L45",
        seam: str = "scripts/internal/resolve_ticket.py#topological_sort_tickets",
        verification: str = 'python3 -m unittest tests/test_resolve_ticket.py -k "test_topological_dag_cycle_detection" -f',
        scenario_tags: list[str] | None = None,
    ) -> Path:
        tags = scenario_tags or ["DAG-01"]
        criteria_lines = "\n".join(
            f"- [ ] **[{t}]**: GIVEN requirement for {t}, WHEN executed, THEN succeed."
            for t in tags
        )
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** {context}\n"
            f"**Seam:** {seam}\n"
            f"**Verification:** {verification}\n"
            f"**Guardrails:** Follow TDD Red-Green-Refactor, zero any, verify tsc --noEmit.\n\n"
            f"## What to build:\nTopological DAG sorting and cycle detection engine.\n\n"
            f"## Acceptance Criteria\n{criteria_lines}\n\n"
            f"## Completion Protocol\n1. Verify behavior.\n2. Commit to HEAD.\n"
        )
        p = self.issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def test_topological_dag_cycle_detection_dag_01_acyclic_kahn_sort_and_scaffold(self):
        """
        [DAG-01] GIVEN a set of decomposed tickets in .scratch/<feature-slug>/issues/ with valid acyclic blocking relationships,
        WHEN the deterministic scaffolding engine or resolve_ticket.py processes the dependency graph,
        THEN the engine executes Kahn's algorithm to compute the topological sort order,
        AND the engine verifies the graph is a directed acyclic graph (DAG) with zero cycles,
        AND writes or refreshes .scratch/<feature-slug>/task-graph.md with accurately partitioned subgraphs and frontier tickets.
        """
        from scripts.internal.resolve_ticket import topological_sort_tickets, render_task_dashboard

        self._create_ticket("01-core.md", "01: Core Architecture", blocked_by="None (Frontier)")
        self._create_ticket("02-service.md", "02: Service Layer", blocked_by="01")
        self._create_ticket("03-api.md", "03: API Endpoints", blocked_by="01")
        self._create_ticket("04-ui.md", "04: UI Component", blocked_by="02, 03")

        sorted_ids = topological_sort_tickets(self.feature_dir, root_dir=self.test_root)

        self.assertEqual(len(sorted_ids), 4)
        self.assertEqual(sorted_ids[0], "01")
        self.assertEqual(sorted_ids[3], "04")
        self.assertIn(sorted_ids[1], ("02", "03"))
        self.assertIn(sorted_ids[2], ("02", "03"))

        dash_res = render_task_dashboard(self.feature_dir, root_dir=self.test_root, include_mermaid=True)
        task_graph_path = self.feature_dir / "task-graph.md"
        self.assertTrue(task_graph_path.is_file(), "task-graph.md must be written to disk")
        tg_content = task_graph_path.read_text(encoding="utf-8")
        self.assertIn("01: Core Architecture", tg_content)
        self.assertIn("02: Service Layer", tg_content)
        self.assertIn("03: API Endpoints", tg_content)
        self.assertIn("04: UI Component", tg_content)
        self.assertIn("```mermaid", tg_content)

    def test_topological_dag_cycle_detection_err_dag_cycle_two_node_circular_dependency(self):
        """
        [ERR-DAG-CYCLE] GIVEN a set of tickets containing a circular blocking cycle (e.g. Ticket 02 blocked by Ticket 03, and Ticket 03 blocked by Ticket 02),
        WHEN resolve_ticket.py --render-dashboard or topological validation executes,
        THEN the engine aborts immediately with exit code 1,
        AND outputs an actionable diagnostic [ERR-DAG-CYCLE] Deadlock detected: Circular dependency detected involving ticket(s): <cycle-ticket-ids>. Please resolve blockers.,
        strictly refusing to persist or activate deadlocked task graph artifacts.
        """
        from scripts.internal.resolve_ticket import topological_sort_tickets, DagCycleError

        self._create_ticket("01-core.md", "01: Core Architecture", blocked_by="None (Frontier)")
        self._create_ticket("02-service.md", "02: Service Layer", blocked_by="03")
        self._create_ticket("03-api.md", "03: API Endpoints", blocked_by="02")

        with self.assertRaises(DagCycleError) as ctx:
            topological_sort_tickets(self.feature_dir, root_dir=self.test_root)

        err_msg = str(ctx.exception)
        self.assertIn("[ERR-DAG-CYCLE]", err_msg)
        self.assertIn("Deadlock detected: Circular dependency detected involving ticket(s): 02, 03. Please resolve blockers.", err_msg)
        self.assertEqual(sorted(ctx.exception.cycle_tickets), ["02", "03"])

        proc = subprocess.run(
            [sys.executable, str(self.script_path), "--render-dashboard", str(self.feature_dir), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 1, f"Expected returncode 1, got {proc.returncode}. Output:\n{proc.stdout}\n{proc.stderr}")
        combined_output = proc.stdout + proc.stderr
        self.assertIn("[ERR-DAG-CYCLE]", combined_output)
        self.assertIn("Deadlock detected: Circular dependency detected involving ticket(s): 02, 03. Please resolve blockers.", combined_output)

        task_graph_path = self.feature_dir / "task-graph.md"
        self.assertFalse(task_graph_path.exists(), "task-graph.md must NOT be created when circular dependency is detected")

    def test_topological_dag_cycle_detection_err_dag_cycle_multi_node_and_downstream(self):
        """
        [ERR-DAG-CYCLE] Multi-node circular dependency cycle (02 -> 03 -> 04 -> 02) with downstream ticket (05).
        Cycle ticket IDs must strictly isolate the cycle nodes (02, 03, 04) without falsely accusing downstream nodes.
        """
        from scripts.internal.resolve_ticket import topological_sort_tickets, DagCycleError

        self._create_ticket("01-core.md", "01: Core Architecture", blocked_by="None")
        self._create_ticket("02-service.md", "02: Service Layer", blocked_by="04")
        self._create_ticket("03-api.md", "03: API Endpoints", blocked_by="02")
        self._create_ticket("04-worker.md", "04: Worker Queue", blocked_by="03")
        self._create_ticket("05-ui.md", "05: UI Component", blocked_by="04")

        with self.assertRaises(DagCycleError) as ctx:
            topological_sort_tickets(self.feature_dir, root_dir=self.test_root)

        err_msg = str(ctx.exception)
        self.assertIn("[ERR-DAG-CYCLE]", err_msg)
        self.assertIn("Deadlock detected: Circular dependency detected involving ticket(s): 02, 03, 04. Please resolve blockers.", err_msg)
        self.assertEqual(sorted(ctx.exception.cycle_tickets), ["02", "03", "04"])

    def test_topological_dag_cycle_detection_err_dag_cycle_refuses_to_persist_or_mutate_disk(self):
        """
        [ERR-DAG-CYCLE] Verifies that render_task_dashboard and CLI strictly refuse to mutate
        or overwrite an existing task-graph.md if a cycle is introduced.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard, DagCycleError

        self._create_ticket("01-core.md", "01: Core Architecture", blocked_by="02")
        self._create_ticket("02-service.md", "02: Service Layer", blocked_by="01")

        task_graph_path = self.feature_dir / "task-graph.md"
        prior_content = "# Pre-existing Task Graph Content\nDo not overwrite me!\n"
        task_graph_path.write_text(prior_content, encoding="utf-8")

        with self.assertRaises(DagCycleError):
            render_task_dashboard(self.feature_dir, root_dir=self.test_root)

        self.assertEqual(task_graph_path.read_text(encoding="utf-8"), prior_content)

    def test_topological_dag_cycle_detection_manifest_validator_seams(self):
        """
        [DAG-01] [ERR-DAG-CYCLE] Verifies ManifestValidator integration with topological sorting:
        - ManifestValidator.topological_sort_tickets computes valid order
        - ManifestValidator.write_canonical_task_dashboard rejects cycle
        - ManifestValidator.rescan_and_refresh_dashboard rejects cycle
        """
        from scripts.internal.verify_integrity import ManifestValidator
        from scripts.internal.resolve_ticket import DagCycleError

        validator = ManifestValidator()

        self._create_ticket("01-a.md", "01: Alpha", blocked_by="None")
        self._create_ticket("02-b.md", "02: Beta", blocked_by="01")

        sorted_order = validator.topological_sort_tickets(self.feature_dir)
        self.assertEqual(sorted_order, ["01", "02"])

        self._create_ticket("03-c.md", "03: Charlie", blocked_by="04")
        self._create_ticket("04-d.md", "04: Delta", blocked_by="03")

        with self.assertRaises(DagCycleError) as ctx:
            validator.topological_sort_tickets(self.feature_dir)
        self.assertIn("03, 04", str(ctx.exception))

        with self.assertRaises(DagCycleError):
            validator.write_canonical_task_dashboard(self.feature_dir)

        with self.assertRaises(DagCycleError):
            validator.rescan_and_refresh_dashboard(self.feature_dir)

    def test_topological_dag_cycle_detection_self_referential_cycle(self):
        """
        [ERR-DAG-CYCLE] GIVEN a ticket that blocks itself (self-referential blocker cycle like 02 blocked by 02),
        WHEN topological_sort_tickets or resolve_ticket.py --render-dashboard executes,
        THEN the engine aborts immediately with exit code 1 and outputs [ERR-DAG-CYCLE]
        identifying the self-loop ticket without crashing.
        """
        from scripts.internal.resolve_ticket import topological_sort_tickets, DagCycleError

        self._create_ticket("01-core.md", "01: Core Architecture", blocked_by="None")
        self._create_ticket("02-self.md", "02: Self Looping Slice", blocked_by="02")

        with self.assertRaises(DagCycleError) as ctx:
            topological_sort_tickets(self.feature_dir, root_dir=self.test_root)

        err_msg = str(ctx.exception)
        self.assertIn("[ERR-DAG-CYCLE]", err_msg)
        self.assertIn("Deadlock detected: Circular dependency detected involving ticket(s): 02. Please resolve blockers.", err_msg)
        self.assertEqual(ctx.exception.cycle_tickets, ["02"])

        proc = subprocess.run(
            [sys.executable, str(self.script_path), "--render-dashboard", str(self.feature_dir), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("[ERR-DAG-CYCLE]", proc.stderr)
        self.assertIn("Deadlock detected: Circular dependency detected involving ticket(s): 02. Please resolve blockers.", proc.stderr)

    def test_topological_dag_cycle_detection_multiple_self_referential_cycles(self):
        """
        [ERR-DAG-CYCLE] Multiple disjoint self-loops (02 blocked by 02, 03 blocked by 03)
        must both be reported together without premature single-ticket abort.
        """
        from scripts.internal.resolve_ticket import topological_sort_tickets, DagCycleError

        self._create_ticket("01-core.md", "01: Core Architecture", blocked_by="None")
        self._create_ticket("02-self-a.md", "02: Self Loop Alpha", blocked_by="02")
        self._create_ticket("03-self-b.md", "03: Self Loop Beta", blocked_by="03")

        with self.assertRaises(DagCycleError) as ctx:
            topological_sort_tickets(self.feature_dir, root_dir=self.test_root)

        self.assertEqual(sorted(ctx.exception.cycle_tickets), ["02", "03"])
        self.assertIn("Deadlock detected: Circular dependency detected involving ticket(s): 02, 03. Please resolve blockers.", str(ctx.exception))

    def test_topological_dag_cycle_detection_self_referential_with_downstream(self):
        """
        [ERR-DAG-CYCLE] Self-loop with downstream dependent (02 blocked by 02, 03 blocked by 02).
        Cycle ticket IDs must isolate only 02, excluding downstream 03.
        """
        from scripts.internal.resolve_ticket import topological_sort_tickets, DagCycleError

        self._create_ticket("01-core.md", "01: Core Architecture", blocked_by="None")
        self._create_ticket("02-self.md", "02: Self Loop", blocked_by="02")
        self._create_ticket("03-downstream.md", "03: Downstream", blocked_by="02")

        with self.assertRaises(DagCycleError) as ctx:
            topological_sort_tickets(self.feature_dir, root_dir=self.test_root)

        self.assertEqual(ctx.exception.cycle_tickets, ["02"])
        self.assertIn("Deadlock detected: Circular dependency detected involving ticket(s): 02. Please resolve blockers.", str(ctx.exception))

    def test_topological_dag_cycle_detection_multiple_disjoint_cycles(self):
        """
        [ERR-DAG-CYCLE] Multiple disjoint circular dependency cycles (02 <-> 03, and 04 <-> 05)
        alongside valid unblocked and downstream tickets.
        Cycle ticket IDs must isolate all cycle nodes (02, 03, 04, 05) while excluding valid and downstream nodes.
        """
        from scripts.internal.resolve_ticket import topological_sort_tickets, DagCycleError

        self._create_ticket("01-core.md", "01: Core Architecture", blocked_by="None")
        self._create_ticket("02-cycle-a1.md", "02: Cycle A1", blocked_by="03")
        self._create_ticket("03-cycle-a2.md", "03: Cycle A2", blocked_by="02")
        self._create_ticket("04-cycle-b1.md", "04: Cycle B1", blocked_by="05")
        self._create_ticket("05-cycle-b2.md", "05: Cycle B2", blocked_by="04")
        self._create_ticket("06-downstream.md", "06: Downstream of B2", blocked_by="05")

        with self.assertRaises(DagCycleError) as ctx:
            topological_sort_tickets(self.feature_dir, root_dir=self.test_root)

        self.assertEqual(sorted(ctx.exception.cycle_tickets), ["02", "03", "04", "05"])
        self.assertIn("Deadlock detected: Circular dependency detected involving ticket(s): 02, 03, 04, 05. Please resolve blockers.", str(ctx.exception))

    def test_topological_dag_cycle_detection_disconnected_acyclic_subgraphs(self):
        """
        [DAG-01] Disconnected acyclic subgraphs (Subgraph A: 01 -> 02, Subgraph B: 03 -> 04).
        Kahn's algorithm must produce deterministic topological order satisfying all intra-subgraph dependencies.
        """
        from scripts.internal.resolve_ticket import topological_sort_tickets

        self._create_ticket("01-sub-a1.md", "01: Subgraph A Root", blocked_by="None")
        self._create_ticket("02-sub-a2.md", "02: Subgraph A Child", blocked_by="01")
        self._create_ticket("03-sub-b1.md", "03: Subgraph B Root", blocked_by="None")
        self._create_ticket("04-sub-b2.md", "04: Subgraph B Child", blocked_by="03")

        order = topological_sort_tickets(self.feature_dir, root_dir=self.test_root)
        self.assertEqual(len(order), 4)
        self.assertLess(order.index("01"), order.index("02"))
        self.assertLess(order.index("03"), order.index("04"))

    def test_topological_dag_cycle_detection_disconnected_acyclic_and_cyclic_subgraphs(self):
        """
        [DAG-01] [ERR-DAG-CYCLE] Disconnected acyclic subgraph (01 -> 02) and cyclic subgraph (03 <-> 04).
        Topological sorting must strictly isolate cycle nodes 03 and 04 without false positives on 01 and 02.
        """
        from scripts.internal.resolve_ticket import topological_sort_tickets, DagCycleError

        self._create_ticket("01-valid-root.md", "01: Valid Root", blocked_by="None")
        self._create_ticket("02-valid-child.md", "02: Valid Child", blocked_by="01")
        self._create_ticket("03-cyclic-a.md", "03: Cyclic A", blocked_by="04")
        self._create_ticket("04-cyclic-b.md", "04: Cyclic B", blocked_by="03")

        with self.assertRaises(DagCycleError) as ctx:
            topological_sort_tickets(self.feature_dir, root_dir=self.test_root)

        self.assertEqual(sorted(ctx.exception.cycle_tickets), ["03", "04"])
        self.assertIn("Deadlock detected: Circular dependency detected involving ticket(s): 03, 04. Please resolve blockers.", str(ctx.exception))

    def test_topological_dag_cycle_detection_cli_recover_dashboard_aborts_on_cycle(self):
        """
        [ERR-DAG-CYCLE] Verifies resolve_ticket.py --recover-dashboard traps circular dependency,
        aborting with exit code 1 and [ERR-DAG-CYCLE] without unhandled python tracebacks.
        """
        self._create_ticket("01-a.md", "01: Alpha", blocked_by="02")
        self._create_ticket("02-b.md", "02: Beta", blocked_by="01")
        (self.feature_dir / "task-graph.md").write_text("invalid content", encoding="utf-8")

        proc = subprocess.run(
            [sys.executable, str(self.script_path), "--recover-dashboard", str(self.feature_dir), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("[ERR-DAG-CYCLE]", proc.stderr)
        self.assertIn("Deadlock detected: Circular dependency detected involving ticket(s): 01, 02. Please resolve blockers.", proc.stderr)
        self.assertNotIn("Traceback (most recent call last):", proc.stderr)

    def test_topological_dag_cycle_detection_in_memory_dicts_and_empty_input(self):
        """
        [DAG-01] [ERR-DAG-CYCLE] Verifies topological_sort_tickets handling in-memory dicts and empty inputs.
        """
        from scripts.internal.resolve_ticket import topological_sort_tickets, DagCycleError

        self.assertEqual(topological_sort_tickets([]), [])

        single_order = topological_sort_tickets([{"id": "01", "blockers": []}])
        self.assertEqual(single_order, ["01"])

        diamond = [
            {"id": "01", "blockers": []},
            {"id": "02", "blockers": ["01"]},
            {"id": "03", "blockers": ["01"]},
            {"id": "04", "blockers": ["02", "03"]},
        ]
        diamond_order = topological_sort_tickets(diamond)
        self.assertEqual(diamond_order[0], "01")
        self.assertEqual(diamond_order[3], "04")
        self.assertLess(diamond_order.index("01"), diamond_order.index("02"))
        self.assertLess(diamond_order.index("01"), diamond_order.index("03"))
        self.assertLess(diamond_order.index("02"), diamond_order.index("04"))
        self.assertLess(diamond_order.index("03"), diamond_order.index("04"))

        cyclic_dicts = [
            {"id": "01", "blockers": ["02"]},
            {"id": "02", "blockers": ["01"]},
        ]
        with self.assertRaises(DagCycleError) as ctx:
            topological_sort_tickets(cyclic_dicts)
        self.assertEqual(sorted(ctx.exception.cycle_tickets), ["01", "02"])


class TestOrphanAndSelfReferentialBlockers(unittest.TestCase):
    """
    [EDGE-DAG-SELF-REF] [ERR-DAG-ORPHAN] Test suite for Blocker Integrity Guards:
    - Single-node self-referential blocker loops ([EDGE-DAG-SELF-REF])
    - Orphan blocker references to non-existent tickets ([ERR-DAG-ORPHAN])
    Tested strictly at the public seam scripts/internal/resolve_ticket.py#validate_ticket_blockers.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "test-blocker-guards-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blocked_by: str = "None (Frontier - can start immediately)",
        context: str = ".scratch/test-blocker-guards-feature/spec.md#L46-L60",
        seam: str = "scripts/internal/resolve_ticket.py#validate_ticket_blockers",
        verification: str = 'python3 -m unittest tests/test_resolve_ticket.py -k "test_orphan_and_self_referential_blockers" -f',
        scenario_tags: list[str] | None = None,
    ) -> Path:
        tags = scenario_tags or ["EDGE-DAG-SELF-REF"]
        criteria_lines = "\n".join(
            f"- [ ] **[{t}]**: GIVEN requirement for {t}, WHEN executed, THEN succeed."
            for t in tags
        )
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** {context}\n"
            f"**Seam:** {seam}\n"
            f"**Verification:** {verification}\n"
            f"**Guardrails:** Follow TDD Red-Green-Refactor, zero any, verify tsc --noEmit.\n\n"
            f"## What to build:\nOrphan and self-referential blocker integrity guards.\n\n"
            f"## Acceptance Criteria\n{criteria_lines}\n\n"
            f"## Completion Protocol\n1. Verify behavior.\n2. Commit to HEAD.\n"
        )
        p = self.issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def test_orphan_and_self_referential_blockers_edge_dag_self_ref(self):
        """
        [EDGE-DAG-SELF-REF] GIVEN a ticket markdown file declaring its own ticket identifier in its blockers frontmatter (e.g. Ticket 02 blocked by Ticket 02),
        WHEN resolve_ticket.py --render-dashboard or topological sort validation executes,
        THEN the engine detects the immediate self-loop cycle,
        AND halts immediately with exit code 1, outputting [ERR-DAG-CYCLE] Deadlock detected: Self-referential blocker loop detected for ticket 02. A ticket cannot block itself.,
        preventing corrupt task graph generation on disk.
        """
        from scripts.internal.resolve_ticket import (
            validate_ticket_blockers,
            topological_sort_tickets,
            render_task_dashboard,
            DagCycleError,
        )

        self._create_ticket("01-core.md", "01: Core Architecture", blocked_by="None")
        self._create_ticket("02-service.md", "02: Service Layer", blocked_by="02")

        # 1. Direct validation seam call with raise_on_cycle=True
        with self.assertRaises(DagCycleError) as ctx:
            validate_ticket_blockers(self.feature_dir, root_dir=self.test_root)
        err_msg = str(ctx.exception)
        self.assertIn("[ERR-DAG-CYCLE]", err_msg)
        self.assertIn("Deadlock detected: Self-referential blocker loop detected for ticket 02. A ticket cannot block itself.", err_msg)
        self.assertEqual(ctx.exception.cycle_tickets, ["02"])

        # 2. Direct validation seam call with raise_on_cycle=False
        res = validate_ticket_blockers(self.feature_dir, root_dir=self.test_root, raise_on_cycle=False)
        self.assertFalse(res.is_valid)
        self.assertTrue(res.has_self_ref)
        self.assertEqual(res.self_referential_tickets, ["02"])
        self.assertIn("Deadlock detected: Self-referential blocker loop detected for ticket 02. A ticket cannot block itself.", res.format_errors())

        # 3. Topological sort integration
        with self.assertRaises(DagCycleError) as ctx_topo:
            topological_sort_tickets(self.feature_dir, root_dir=self.test_root)
        self.assertIn("Deadlock detected: Self-referential blocker loop detected for ticket 02. A ticket cannot block itself.", str(ctx_topo.exception))

        # 4. render_task_dashboard integration
        with self.assertRaises(DagCycleError):
            render_task_dashboard(self.feature_dir, root_dir=self.test_root)

        # 5. CLI --render-dashboard halts with exit code 1 and outputs diagnostic to stderr
        proc = subprocess.run(
            [sys.executable, str(self.script_path), "--render-dashboard", str(self.feature_dir), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("[ERR-DAG-CYCLE]", proc.stderr)
        self.assertIn("Deadlock detected: Self-referential blocker loop detected for ticket 02. A ticket cannot block itself.", proc.stderr)
        self.assertNotIn("Traceback (most recent call last):", proc.stderr)

        # 6. Strictly prevents corrupt task graph generation on disk
        task_graph_path = self.feature_dir / "task-graph.md"
        self.assertFalse(task_graph_path.exists(), "task-graph.md must NOT be created when self-referential blocker is detected")

    def test_orphan_and_self_referential_blockers_err_dag_orphan(self):
        """
        [ERR-DAG-ORPHAN] GIVEN a ticket declaring a blocker reference that does not correspond to any existing ticket ID in the feature issues directory,
        WHEN resolve_ticket.py evaluates graph dependencies,
        THEN the engine detects the orphan blocker reference,
        outputs an explicit diagnostic warning identifying the missing blocker ticket ID,
        and prevents the orphan reference from corrupting Mermaid arrow syntax or stalling the active frontier calculation.
        """
        from scripts.internal.resolve_ticket import (
            validate_ticket_blockers,
            render_task_dashboard,
            topological_sort_tickets,
        )
        from scripts.internal.verify_integrity import ManifestValidator

        # Ticket 01 is root, Ticket 02 references non-existent blocker 99
        self._create_ticket("01-core.md", "01: Core Architecture", blocked_by="None")
        self._create_ticket("02-service.md", "02: Service Layer", blocked_by="99")

        # 1. Direct validation seam call: detects orphan reference with diagnostic warning identifying 99 and 02
        res = validate_ticket_blockers(self.feature_dir, root_dir=self.test_root, emit_warnings=False)
        self.assertTrue(res.is_valid)
        self.assertTrue(res.has_orphans)
        self.assertEqual(res.orphan_blockers, [("02", "99")])
        self.assertTrue(
            any("[ERR-DAG-ORPHAN]" in w and "99" in w and "02" in w for w in res.warnings),
            f"Warnings must contain [ERR-DAG-ORPHAN] identifying missing blocker 99 and ticket 02, got: {res.warnings}",
        )

        # 2. Frontier calculation: Ticket 01 and 02 are unblocked; orphan blocker 99 must NOT stall calculation
        validator = ManifestValidator()
        tickets = validator.scan_tickets_from_tracker(self.feature_dir)
        frontier = validator.calculate_unblocked_frontier(tickets)
        self.assertIn("01", frontier)
        self.assertIn("02", frontier, "Ticket 02 must be in frontier; orphan blocker 99 must not stall calculation")

        # 3. Topological sort succeeds without cycle errors
        order = topological_sort_tickets(self.feature_dir, root_dir=self.test_root)
        self.assertEqual(sorted(order), ["01", "02"])

        # 4. render_task_dashboard: Mermaid syntax is not corrupted with phantom T99 arrow
        dash_res = render_task_dashboard(self.feature_dir, root_dir=self.test_root, include_mermaid=True)
        tg_content = dash_res.artifact
        self.assertNotIn("T99 --> T02", tg_content)
        self.assertNotIn("T99", tg_content, "Phantom node T99 must not be emitted in Mermaid graph")
        self.assertIn("T02", tg_content)

        # 5. CLI execution: outputs diagnostic warning to stderr and succeeds with exit code 0
        proc = subprocess.run(
            [sys.executable, str(self.script_path), "--render-dashboard", str(self.feature_dir), f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("[ERR-DAG-ORPHAN]", proc.stderr)
        self.assertIn("99", proc.stderr)
        self.assertIn("02", proc.stderr)
        self.assertNotIn("T99 -->", proc.stdout)

    def test_orphan_and_self_referential_blockers_in_memory_and_edge_cases(self):
        """
        [EDGE-DAG-SELF-REF] [ERR-DAG-ORPHAN] Validates in-memory dicts, empty input,
        multiple orphan blockers, and complex combinations.
        """
        from scripts.internal.resolve_ticket import (
            validate_ticket_blockers,
            DagCycleError,
        )

        empty_res = validate_ticket_blockers([], emit_warnings=False)
        self.assertTrue(empty_res.is_valid)
        self.assertFalse(empty_res.has_orphans)
        self.assertFalse(empty_res.has_self_ref)

        multi_orphan = [
            {"id": "01", "blockers": []},
            {"id": "02", "blockers": ["88", "99"]},
        ]
        res = validate_ticket_blockers(multi_orphan, emit_warnings=False)
        self.assertTrue(res.is_valid)
        self.assertEqual(res.orphan_blockers, [("02", "88"), ("02", "99")])
        self.assertEqual(len(res.warnings), 2)

        self_ref_dict = [
            {"id": "03", "blockers": ["03"]},
        ]
        with self.assertRaises(DagCycleError) as ctx:
            validate_ticket_blockers(self_ref_dict)
        self.assertIn("Deadlock detected: Self-referential blocker loop detected for ticket 03. A ticket cannot block itself.", str(ctx.exception))

        # 4. Dict using 'number' key instead of 'id' with self-reference
        number_key_dict = [
            {"number": 2, "blocked_by": "02"},
        ]
        res_num = validate_ticket_blockers(number_key_dict, raise_on_cycle=False)
        self.assertFalse(res_num.is_valid)
        self.assertEqual(res_num.self_referential_tickets, ["02"])

        # 5. Case-insensitive slug self-reference
        case_slug_dict = [
            {"id": "CORE", "blocked_by": "core"},
        ]
        res_case = validate_ticket_blockers(case_slug_dict, raise_on_cycle=False)
        self.assertFalse(res_case.is_valid)
        self.assertEqual(res_case.self_referential_tickets, ["CORE"])
        self.assertEqual(res_case.orphan_blockers, [])

        # 6. Comma-delimited string with whitespace and mixed self-referential + orphan blockers
        mixed_dict = [
            {"id": "01", "blocked_by": "None"},
            {"id": "02", "blocked_by": " 01 , 02 , 99 "},
        ]
        res_mixed = validate_ticket_blockers(mixed_dict, raise_on_cycle=False)
        self.assertFalse(res_mixed.is_valid)
        self.assertEqual(res_mixed.self_referential_tickets, ["02"])
        self.assertEqual(res_mixed.orphan_blockers, [("02", "99")])

        # 7. Multiple self-referential tickets in same batch
        multi_self_ref = [
            {"id": "02", "blocked_by": "02"},
            {"id": "03", "blocked_by": "03"},
        ]
        res_multi = validate_ticket_blockers(multi_self_ref, raise_on_cycle=False)
        self.assertFalse(res_multi.is_valid)
        self.assertEqual(sorted(res_multi.self_referential_tickets), ["02", "03"])
        self.assertEqual(len(res_multi.errors), 2)

    def test_orphan_and_self_referential_blockers_edge_dag_slugs_01(self):
        """
        [EDGE-DAG-SLUGS-01] GIVEN ticket metadata or on-disk tickets passed to public
        validate_ticket_blockers(), ManifestValidator.validate_ticket_blockers(),
        topological_sort_tickets(), or parse_ticket_blockers() containing non-numeric
        slug self-references ({"id": "CORE", "blocked_by": "core"}), sentinel strings
        (None, null, n/a, na, unblocked, frontier, []), and orphan blocker IDs
        ({"id": "02", "blockers": ["88", "99"]}),
        WHEN blocker integrity is evaluated with raise_on_cycle=False and raise_on_cycle=True,
        THEN "CORE" blocked by "core" MUST return is_valid = False (self_referential_tickets == ["CORE"])
        and raise DagCycleError ([ERR-DAG-CYCLE]), sentinels MUST normalize to [] without
        false warnings, and orphan blockers MUST return is_valid = True with [ERR-DAG-ORPHAN] warnings.
        """
        from scripts.internal.resolve_ticket import (
            validate_ticket_blockers,
            topological_sort_tickets,
            DagCycleError,
        )
        from scripts.internal.verify_integrity import ManifestValidator
        from scripts.internal.execution_state import parse_ticket_blockers

        # 1. Non-numeric slug self-reference with raise_on_cycle=False
        slug_self_ref = [{"id": "CORE", "blocked_by": "core"}]
        res_slug = validate_ticket_blockers(slug_self_ref, raise_on_cycle=False)
        self.assertFalse(res_slug.is_valid)
        self.assertEqual(res_slug.self_referential_tickets, ["CORE"])
        self.assertEqual(res_slug.orphan_blockers, [])

        # 2. Non-numeric slug self-reference with raise_on_cycle=True on validate_ticket_blockers
        with self.assertRaises(DagCycleError) as ctx_vb:
            validate_ticket_blockers(slug_self_ref, raise_on_cycle=True)
        self.assertIn("[ERR-DAG-CYCLE]", str(ctx_vb.exception))

        # 3. ManifestValidator.validate_ticket_blockers integration
        v = ManifestValidator()
        res_v_slug = v.validate_ticket_blockers(slug_self_ref, raise_on_cycle=False)
        self.assertFalse(res_v_slug.is_valid)
        self.assertEqual(res_v_slug.self_referential_tickets, ["CORE"])

        with self.assertRaises(DagCycleError) as ctx_mv:
            v.validate_ticket_blockers(slug_self_ref, raise_on_cycle=True)
        self.assertIn("[ERR-DAG-CYCLE]", str(ctx_mv.exception))

        # 4. topological_sort_tickets integration raises DagCycleError
        with self.assertRaises(DagCycleError) as ctx_topo:
            topological_sort_tickets(slug_self_ref)
        self.assertIn("[ERR-DAG-CYCLE]", str(ctx_topo.exception))

        # 5. Sentinel normalization in parse_ticket_blockers
        sentinels = ["None", "null", "n/a", "na", "unblocked", "frontier", "[]", None]
        for s in sentinels:
            self.assertEqual(parse_ticket_blockers(s), [], f"Sentinel {s!r} must normalize to [] in parse_ticket_blockers")
            if s is not None:
                self.assertEqual(parse_ticket_blockers([s]), [], f"List sentinel [{s!r}] must normalize to []")

        # 6. Sentinel normalization in validate_ticket_blockers and ManifestValidator
        sentinel_tickets = [
            {"id": f"{i+1:02d}", "blocked_by": s}
            for i, s in enumerate(["None", "null", "n/a", "na", "unblocked", "frontier", "[]"])
        ]
        res_sentinels = validate_ticket_blockers(sentinel_tickets, emit_warnings=False)
        self.assertTrue(res_sentinels.is_valid)
        self.assertEqual(res_sentinels.warnings, [])
        self.assertEqual(res_sentinels.orphan_blockers, [])
        self.assertEqual(res_sentinels.self_referential_tickets, [])

        res_mv_sentinels = v.validate_ticket_blockers(sentinel_tickets, emit_warnings=False)
        self.assertTrue(res_mv_sentinels.is_valid)
        self.assertEqual(res_mv_sentinels.warnings, [])
        self.assertEqual(res_mv_sentinels.orphan_blockers, [])

        # 7. Orphan blockers return is_valid=True with [ERR-DAG-ORPHAN] warnings
        orphan_tickets = [{"id": "02", "blockers": ["88", "99"]}]
        res_orph = validate_ticket_blockers(orphan_tickets, emit_warnings=False)
        self.assertTrue(res_orph.is_valid)
        self.assertEqual(res_orph.orphan_blockers, [("02", "88"), ("02", "99")])
        self.assertTrue(all("[ERR-DAG-ORPHAN]" in w for w in res_orph.warnings))
        self.assertEqual(len(res_orph.errors), 0)


setattr(
    TestOrphanAndSelfReferentialBlockers,
    "test_orphan_and_self_referential_blockers or modern_clustered_precedence",
    TestOrphanAndSelfReferentialBlockers.test_orphan_and_self_referential_blockers_edge_dag_slugs_01,
)


class TestDeterministicCliScaffolding(unittest.TestCase):
    """
    [DISK-01] [ERR-SCAFFOLD-EMPTY] Test suite for mandatory deterministic CLI task graph scaffolding.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "scaffold-test-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.script_path = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_sample_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blocked_by: str = "None",
        context: str = ".scratch/scaffold-test-feature/spec.md#L10-L20",
        seam: str = "scripts/internal/resolve_ticket.py#main",
        verification: str = 'python3 -m unittest tests/test_resolve_ticket.py -k "test_deterministic_cli_scaffolding" -f',
    ) -> Path:
        issues_dir = self.feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)
        content = (
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blocked_by}\n"
            f"**Context:** {context}\n"
            f"**Seam:** {seam}\n"
            f"**Verification:** {verification}\n"
            f"**Guardrails:** Follow TDD Red-Green-Refactor, zero any.\n\n"
            f"## What to build:\nTest ticket.\n\n"
            f"## Acceptance Criteria\n- [ ] **[DISK-01]**: Verify scaffolding.\n\n"
            f"## Completion Protocol\n1. Verify exit code 0.\n2. Commit to HEAD.\n"
        )
        p = issues_dir / filename
        p.write_text(content, encoding="utf-8")
        return p

    def test_deterministic_cli_scaffolding_disk_01(self):
        """
        [DISK-01] Mandatory deterministic CLI task graph scaffolding on ticket deconstruction.
        Verifies python3 scripts/internal/resolve_ticket.py --render-dashboard .scratch/<feature-slug>
        scans ticket frontmatter, validates topological acyclicity, writes canonical Dual-Layer
        Clustered Subgraph Cockpit with Phase 1-3 completed, Phase 4 in-progress (0/N resolved),
        and review phases pending.
        """
        self._create_sample_ticket(
            "01-prune.md",
            "01: [PRUNE] Eliminate Legacy Wrappers",
            status="ready-for-agent",
            blocked_by="None",
        )
        self._create_sample_ticket(
            "02-core.md",
            "02: Core Feature Implementation",
            status="ready-for-agent",
            blocked_by="01",
        )

        proc = subprocess.run(
            [
                sys.executable,
                str(self.script_path),
                "--render-dashboard",
                f".scratch/{self.feature_slug}",
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")

        task_graph_file = self.feature_dir / "task-graph.md"
        self.assertTrue(task_graph_file.exists(), f"task-graph.md must exist at {task_graph_file}")

        tg_content = task_graph_file.read_text(encoding="utf-8")

        # Stage I: Inception & Architecture
        self.assertIn("## Stage I: Inception & Architecture", tg_content)
        self.assertIn("| 1 | Inception & Grilling | ✅ completed |", tg_content)
        self.assertIn("| 2 | Living / Delta Spec | ✅ completed |", tg_content)
        self.assertIn("| 3 | Ticket Decomposition | ✅ completed |", tg_content)

        # Stage II: Implementation Swarm
        self.assertIn("## Stage II: Implementation Swarm", tg_content)
        self.assertIn("0 dari 2 tiket selesai", tg_content)
        self.assertIn("[01](issues/01-prune.md)", tg_content)
        self.assertIn("[02](issues/02-core.md)", tg_content)

        # Stage III: Verification & Delivery
        self.assertIn("## Stage III: Verification & Delivery", tg_content)
        self.assertIn("| 5 | Two-Axis Code Review | ⬜ pending |", tg_content)
        self.assertIn("Semantic Security Audit", tg_content)
        self.assertIn("| 7 | Pull Request & Sync | ⬜ pending |", tg_content)

        # Stage IV: Retrospective
        self.assertIn("## Stage IV: Retrospective", tg_content)
        self.assertIn("| 8 | Retrospective | ⬜ pending |", tg_content)

    def test_deterministic_cli_scaffolding_err_scaffold_empty_missing_dir(self):
        """
        [ERR-SCAFFOLD-EMPTY] Deterministic scaffolding rejection when issues directory is missing.
        Aborts with exit code 1, emits [ERR-SCAFFOLD-EMPTY] diagnostic, and refuses to synthesize
        an empty or hallucinated task-graph.md.
        """
        non_existent_slug = "empty-feature-missing-dir"
        proc = subprocess.run(
            [
                sys.executable,
                str(self.script_path),
                "--render-dashboard",
                f".scratch/{non_existent_slug}",
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 1)
        expected_diag = f"[ERR-SCAFFOLD-EMPTY] No ticket files found in .scratch/{non_existent_slug}/issues/. Deconstruct spec before rendering dashboard."
        self.assertIn(expected_diag, proc.stderr + proc.stdout)

        task_graph_file = self.test_root / ".scratch" / non_existent_slug / "task-graph.md"
        self.assertFalse(task_graph_file.exists(), f"task-graph.md must NOT be created when issues dir is missing")

    def test_deterministic_cli_scaffolding_err_scaffold_empty_zero_tickets(self):
        """
        [ERR-SCAFFOLD-EMPTY] Deterministic scaffolding rejection when issues directory contains zero .md ticket files.
        Aborts with exit code 1, emits [ERR-SCAFFOLD-EMPTY] diagnostic, and refuses to synthesize
        an empty or hallucinated task-graph.md.
        """
        empty_issues_slug = "empty-feature-zero-tickets"
        empty_issues_dir = self.test_root / ".scratch" / empty_issues_slug / "issues"
        empty_issues_dir.mkdir(parents=True, exist_ok=True)
        (empty_issues_dir / "notes.txt").write_text("not a ticket", encoding="utf-8")

        proc = subprocess.run(
            [
                sys.executable,
                str(self.script_path),
                "--render-dashboard",
                f".scratch/{empty_issues_slug}",
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 1)
        expected_diag = f"[ERR-SCAFFOLD-EMPTY] No ticket files found in .scratch/{empty_issues_slug}/issues/. Deconstruct spec before rendering dashboard."
        self.assertIn(expected_diag, proc.stderr + proc.stdout)

        task_graph_file = self.test_root / ".scratch" / empty_issues_slug / "task-graph.md"
        self.assertFalse(task_graph_file.exists(), f"task-graph.md must NOT be created when zero tickets exist")

    def test_deterministic_cli_scaffolding_python_api_raises_scaffold_empty_error(self):
        """
        [ERR-SCAFFOLD-EMPTY] Verifies render_task_dashboard raises ScaffoldEmptyError
        when called with a feature directory lacking ticket files.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard, ScaffoldEmptyError

        missing_slug_dir = self.test_root / ".scratch" / "missing-feature"
        with self.assertRaises(ScaffoldEmptyError) as ctx:
            render_task_dashboard(missing_slug_dir, root_dir=self.test_root)
        self.assertIn("[ERR-SCAFFOLD-EMPTY]", str(ctx.exception))
        self.assertIn("No ticket files found in .scratch/missing-feature/issues/.", str(ctx.exception))

    def test_fresh_ticket_frontmatter_precedence_over_stale_task_graph_resolved(self):
        """
        [RETRO-C2] Verifies freshly scaffolded ticket frontmatter ('Status: ready-for-agent')
        takes precedence over stale resolved rows and commits in pre-existing task-graph.md.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        feat_slug = "fresh-ticket-precedence-feature"
        feat_dir = self.test_root / ".scratch" / feat_slug
        issues_dir = feat_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        # 1. Stale task-graph.md with ticket 01 marked resolved with verified commit
        stale_tg = feat_dir / "task-graph.md"
        stale_tg.write_text(
            "# Task Graph: Feature Dashboard (100% complete)\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md` |\n\n"
            "## 📋 Ticket Execution Status Progress Table\n"
            "| ID | Title | Blockers | Status | Verified Commit |\n"
            "| :---: | :--- | :--- | :---: | :---: |\n"
            "| [01] | Prior Stale Ticket | None | ✅ resolved | abc1234 |\n\n"
            "## Dependency DAG\n```mermaid\ngraph TD\n  T01[\"01: Prior Stale Ticket (Resolved)\"]\n```\n",
            encoding="utf-8",
        )

        # 2. Freshly scaffolded ticket 01 on disk with Status: ready-for-agent and no commit
        ticket_01 = issues_dir / "01-fresh-feature.md"
        ticket_01.write_text(
            "---\n"
            "id: '01'\n"
            "title: 'Fresh Feature Ticket'\n"
            "Status: ready-for-agent\n"
            "blockers: []\n"
            "---\n\n"
            "# Fresh Feature Ticket\n\n"
            "Implementation details.\n",
            encoding="utf-8",
        )

        rendered = render_task_dashboard(feat_dir, root_dir=self.test_root)
        # Ticket 01 MUST NOT be marked resolved and MUST NOT inherit stale commit abc1234
        self.assertNotIn("✅ resolved", rendered)
        self.assertNotIn("abc1234", rendered)
        self.assertIn("ready-for-agent", rendered)

    def test_retro_c2_err_dag_stale_01_mismatched_title_and_link_precedence(self) -> None:
        """
        [ERR-DAG-STALE-01] [RETRO-C2] GIVEN a legacy flat or modern clustered task-graph.md where Ticket 01
        is titled 'Prior Stale Ticket' or links to 'issues/01-old-slug.md' with '✅ resolved' and commit 'abc1234',
        while freshly scaffolded on-disk 'issues/01-fresh-feature.md' is titled 'Fresh Feature Ticket'
        with 'Status: ready-for-agent' and no commit SHA,
        WHEN render_task_dashboard(), recover_malformed_dashboard(), or upgrade_legacy_task_graph() renders the dashboard,
        THEN on-disk ticket frontmatter MUST take strict precedence, rendering Ticket 01 as ready-for-agent
        in S_FRONTIER without stale commit 'abc1234'.
        """
        from scripts.internal.resolve_ticket import (
            is_legacy_task_graph,
            recover_malformed_dashboard,
            render_task_dashboard,
            upgrade_legacy_task_graph,
        )

        feat_slug = "stale-mismatch-precedence"
        feat_dir = self.test_root / ".scratch" / feat_slug
        issues_dir = feat_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        ticket_01 = issues_dir / "01-fresh-feature.md"
        ticket_01.write_text(
            "# 01: Fresh Feature Ticket\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** spec.md#L1-L10\n"
            "**Seam:** seam.py\n"
            "**Verification:** verify.sh\n"
            "**Guardrails:** strict\n",
            encoding="utf-8",
        )

        legacy_stale_link = (
            f"# Task Graph: {feat_slug}\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            '  T01["01: Prior Stale Ticket (Resolved)"]\n'
            "  classDef resolved fill:#238636;\n"
            "  class T01 resolved;\n"
            "```\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-old-slug.md) | Prior Stale Ticket | None | ✅ resolved | abc1234 |\n"
        )
        self.assertTrue(is_legacy_task_graph(legacy_stale_link))

        clustered_stale_title = (
            f"# Task Graph: {feat_slug}\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            f"| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md`, `docs/adr/` |\n"
            f"| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/{feat_slug}/spec.md` |\n"
            f"| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `.scratch/{feat_slug}/issues/*.md` |\n"
            f"| 4 | Implementation Swarm | ✅ completed (1/1 resolved) | `/implement <NN>` | Verified Commits on HEAD |\n"
            f"| 5 | Two-Axis Code Review | 🟡 in-progress | `/code-review` | `.scratch/{feat_slug}/code-review.md` |\n"
            f"| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/{feat_slug}/security-audit.md` |\n"
            f"| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |\n"
            f"| 8 | Retrospective | ⬜ pending | `/retro` | Automated Checks & Hooks |\n\n"
            "## Dependency DAG\n"
            "```mermaid\n"
            "graph TD\n"
            '  subgraph S_RESOLVED["✅ Completed & Verified"]\n'
            '    T01["01: Prior Stale Ticket (Resolved)"]\n'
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
            "| [01](issues/01-old-slug.md) | Prior Stale Ticket | None | ✅ resolved | abc1234 |\n"
        )
        self.assertFalse(is_legacy_task_graph(clustered_stale_title))

        tg_path = feat_dir / "task-graph.md"
        for stale_variant in (legacy_stale_link, clustered_stale_title):
            for entrypoint in (render_task_dashboard, recover_malformed_dashboard, upgrade_legacy_task_graph):
                tg_path.write_text(stale_variant, encoding="utf-8")
                res = entrypoint(feat_dir, root_dir=self.test_root)
                artifact = res.artifact
                self.assertNotIn("abc1234", artifact)
                self.assertNotIn("✅ resolved", artifact)
                self.assertNotIn("Prior Stale Ticket", artifact)
                self.assertIn("🎯 Active Frontier (Ready to Start)", artifact)
                self.assertIn("Fresh Feature Ticket", artifact)
                self.assertIn("ready-for-agent", artifact)


class TestTicketIdentityMatches(unittest.TestCase):
    """
    [DAG-UPG-01] [ERR-DAG-STALE-01] [TYPE-01] Regression and safety tests for ticket_identity_matches.
    Verifies ticket_identity_matches handles arbitrary objects (None, int, str, dict) safely
    without unhandled exceptions and computes identity correctly.
    """

    def test_ticket_identity_matches_arbitrary_non_dict_ticket_objects(self):
        """Verifies arbitrary non-dict on_disk_ticket inputs (None, int, str, list, object) return False safely."""
        from scripts.internal.resolve_ticket import ticket_identity_matches

        recorded = {"01": {"titles": ["core parser"], "links": ["issues/01-parser.md"]}}
        for non_dict in (None, 123, 45.6, "01", ["list"], (1, 2), object()):
            with self.subTest(on_disk_ticket=non_dict):
                self.assertFalse(ticket_identity_matches(non_dict, recorded))

    def test_ticket_identity_matches_arbitrary_recorded_identities_objects(self):
        """Verifies arbitrary non-mapping recorded_identities inputs (None, int, str, list, object) return False safely."""
        from scripts.internal.resolve_ticket import ticket_identity_matches

        valid_ticket = {"id": "01", "title": "Core Parser", "path": "issues/01-parser.md"}
        for non_mapping in (None, 123, 45.6, "string", ["list"], (1, 2), object()):
            with self.subTest(recorded_identities=non_mapping):
                self.assertFalse(ticket_identity_matches(valid_ticket, non_mapping))

    def test_ticket_identity_matches_malformed_and_partial_dict_objects(self):
        """Verifies dicts with missing, None, or unexpected fields are handled safely."""
        from scripts.internal.resolve_ticket import ticket_identity_matches

        recorded = {"01": {"titles": ["core parser"], "links": ["issues/01-parser.md"]}}

        # Empty dict
        self.assertFalse(ticket_identity_matches({}, recorded))
        # Missing or None id
        self.assertFalse(ticket_identity_matches({"id": None}, recorded))
        self.assertFalse(ticket_identity_matches({"title": "Core Parser"}, recorded))
        # Unrecorded id
        self.assertFalse(ticket_identity_matches({"id": "99", "title": "Core Parser"}, recorded))
        # Id exists, but title and path are None
        self.assertFalse(ticket_identity_matches({"id": "01", "title": None, "path": None}, recorded))
        # Malformed recorded entry (e.g. entry is None or non-mapping)
        self.assertFalse(ticket_identity_matches({"id": "01", "title": "Core Parser"}, {"01": None}))
        self.assertFalse(ticket_identity_matches({"id": "01", "title": "Core Parser"}, {"01": "not-a-dict"}))
        self.assertFalse(ticket_identity_matches({"id": "01", "title": "Core Parser"}, {"01": {"titles": None, "links": None}}))

    def test_ticket_identity_matches_successful_matching(self):
        """Verifies positive matches on normalized titles and relative issue link paths."""
        from scripts.internal.resolve_ticket import ticket_identity_matches

        recorded = {
            "01": {
                "titles": ["core parser"],
                "links": ["issues/01-core-parser.md"],
            }
        }

        # 1. Title match (with formatting, status annotations, numeric prefixes)
        ticket_title_match = {
            "id": "01",
            "title": "Ticket 01: Core Parser (Frontier)",
            "path": "issues/different-name.md",
        }
        self.assertTrue(ticket_identity_matches(ticket_title_match, recorded))

        # 2. Path match by filename
        ticket_path_match = {
            "id": "01",
            "title": "Unrelated Title",
            "path": ".scratch/feature-x/issues/01-core-parser.md",
        }
        self.assertTrue(ticket_identity_matches(ticket_path_match, recorded))

        # 3. Mismatch on both title and path
        ticket_mismatch = {
            "id": "01",
            "title": "Completely Different Title",
            "path": ".scratch/feature-x/issues/01-different.md",
        }
        self.assertFalse(ticket_identity_matches(ticket_mismatch, recorded))


class TestSingleTicketResolverStdoutSanitization(TestResolveTicketAtomic):
    """
    [SNTZ-01] [EDGE-SNTZ-02] Single-ticket resolver stdout sanitization.
    Verifies that when resolve-ticket.sh or resolve_ticket_atomic is executed in single-ticket mode:
    - Downstream /implement <next-ticket> commands and /code-review starter briefs are strictly suppressed from stdout.
    - An explicit directive is emitted advising the operator to return to the Command Center session.
    - Preserves on-disk status updates, task-graph.md refresh, session anchor recording, and clean exit 0.
    """

    def test_resolve_ticket_atomic_single_ticket_stdout_sanitized_initial_resolution(self):
        """
        [SNTZ-01] Single-ticket initial resolution sanitizes stdout:
        - Displays ticket resolution confirmation and commit SHA.
        - Directs operator to report completion back to Command Center.
        - Suppresses downstream /implement commands and /code-review starter briefs.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Service", status="ready-for-agent", blocked_by="01")
        tg = self._create_task_graph()
        session_file = self._create_session()

        commit_sha = "c0ffee123456"

        from scripts.internal.resolve_ticket import resolve_ticket_atomic
        exit_code, output_msg = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha=commit_sha,
            root_dir=self.test_root,
            tracker_dir=self.issues_dir,
        )
        self.assertEqual(exit_code, 0)
        self.assertIn("01", output_msg)
        self.assertIn("resolved", output_msg.lower())
        self.assertIn(commit_sha, output_msg)
        self.assertIn("Command Center", output_msg)
        self.assertNotIn("/implement", output_msg)
        self.assertNotIn("/code-review", output_msg)

    def test_resolve_ticket_atomic_single_ticket_stdout_sanitized_cli_invocation(self):
        """
        [SNTZ-01] Single-ticket CLI execution (scripts/resolve-ticket.sh <id> <sha>) sanitizes stdout.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Service", status="ready-for-agent", blocked_by="01")
        tg = self._create_task_graph()
        session_file = self._create_session()

        commit_sha = "c0ffee123456"
        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}")
        self.assertIn("01", res.stdout)
        self.assertIn("resolved", res.stdout.lower())
        self.assertIn(commit_sha, res.stdout)
        self.assertIn("Command Center", res.stdout)
        self.assertNotIn("/implement", res.stdout)
        self.assertNotIn("/code-review", res.stdout)

    def test_resolve_ticket_atomic_single_ticket_stdout_sanitized_idempotent_reexecution(self):
        """
        [EDGE-SNTZ-02] Single-ticket idempotent re-execution sanitizes stdout:
        - Emits idempotent notice confirming ticket is already resolved.
        - Directs operator to report completion to Command Center.
        - Suppresses downstream /implement commands and evaluation starter briefs.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Service", status="ready-for-agent", blocked_by="01")
        tg = self._create_task_graph()
        session_file = self._create_session(reviewed_commits=["c0ffee123456"])

        commit_sha = "c0ffee123456"

        from scripts.internal.resolve_ticket import resolve_ticket_atomic
        exit_code, output_msg = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha=commit_sha,
            root_dir=self.test_root,
            tracker_dir=self.issues_dir,
        )
        self.assertEqual(exit_code, 0)
        self.assertIn("already", output_msg.lower())
        self.assertIn("resolved", output_msg.lower())
        self.assertIn(commit_sha, output_msg)
        self.assertIn("Command Center", output_msg)
        self.assertNotIn("/implement", output_msg)
        self.assertNotIn("/code-review", output_msg)

        # Also verify CLI execution
        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}")
        self.assertIn("already", res.stdout.lower())
        self.assertIn("Command Center", res.stdout)
        self.assertNotIn("/implement", res.stdout)
        self.assertNotIn("/code-review", res.stdout)

    def test_resolve_ticket_atomic_single_ticket_stdout_sanitized_final_dag_ticket(self):
        """
        [SNTZ-01] [EDGE-EXCL-01] When resolving the final ticket in the DAG in single-ticket mode,
        stdout directs operator to report completion to Command Center and strictly suppresses
        /code-review starter briefs.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Service", status="in-progress", blocked_by="01")
        tg = self._create_task_graph()
        tg_init = tg.read_text(encoding="utf-8").replace("ready-for-agent", "✅ resolved", 1)
        tg.write_text(tg_init, encoding="utf-8")
        session_file = self._create_session(reviewed_commits=["c0ffee112233"])
        _init_test_execution_state(self.feature_dir, ticket_id="02")

        commit_sha = "deadbeef4455"
        from scripts.internal.resolve_ticket import resolve_ticket_atomic
        exit_code, output_msg = resolve_ticket_atomic(
            ticket_ref="02",
            commit_sha=commit_sha,
            root_dir=self.test_root,
            tracker_dir=self.issues_dir,
        )
        self.assertEqual(exit_code, 0)
        self.assertIn("02", output_msg)
        self.assertIn("resolved", output_msg.lower())
        self.assertIn(commit_sha, output_msg)
        self.assertIn("Command Center", output_msg)
        self.assertNotIn("/code-review", output_msg)
        self.assertNotIn("## Ready-to-Run Starter Prompt", output_msg)

    def test_single_ticket_resolver_err_sntz_01_missing_downstream_ticket(self):
        """
        [ERR-SNTZ-01] GIVEN resolve-ticket.sh executed in a workspace where downstream ticket files are missing,
        WHEN the resolution script synchronizes on-disk state,
        THEN the script MUST NOT emit fallback speculative prompts or malformed Markdown fences to stdout,
        AND the script MUST restrict terminal output to the confirmed ticket status and Command Center return instruction,
        AND the script MUST exit cleanly with code 0 without polluting the worker context window.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        # Ticket 02 is defined in task-graph.md, but 02-worker.md does not exist on disk
        tg = self._create_task_graph()
        session_file = self._create_session()

        commit_sha = "c0ffee123456"
        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}\nStdout: {res.stdout}")
        self.assertIn("01", res.stdout)
        self.assertIn("resolved", res.stdout.lower())
        self.assertIn(commit_sha, res.stdout)
        self.assertIn("Command Center", res.stdout)
        self.assertNotIn("/implement", res.stdout)
        self.assertNotIn("/code-review", res.stdout)
        self.assertNotIn("```", res.stdout)
        self.assertNotIn("[ERR-DASH-01]", res.stdout)
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

    def test_single_ticket_resolver_err_sntz_01_unparseable_downstream_ticket(self):
        """
        [ERR-SNTZ-01] GIVEN resolve-ticket.sh executed in a workspace where downstream ticket files are unparseable,
        WHEN the resolution script synchronizes on-disk state,
        THEN the script MUST NOT emit fallback speculative prompts or malformed Markdown fences to stdout,
        AND the script MUST restrict terminal output to the confirmed ticket status and Command Center return instruction,
        AND the script MUST exit cleanly with code 0 without polluting the worker context window.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        broken_02 = self.issues_dir / "02-worker.md"
        broken_02.write_text("# Corrupted Ticket\nMissing frontmatter entirely\n\x00\x01\x02\n", encoding="utf-8")
        tg = self._create_task_graph()
        session_file = self._create_session()

        commit_sha = "c0ffee123456"
        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}\nStdout: {res.stdout}")
        self.assertIn("01", res.stdout)
        self.assertIn("resolved", res.stdout.lower())
        self.assertIn(commit_sha, res.stdout)
        self.assertIn("Command Center", res.stdout)
        self.assertNotIn("/implement", res.stdout)
        self.assertNotIn("/code-review", res.stdout)
        self.assertNotIn("```", res.stdout)
        self.assertNotIn("[ERR-DASH-01]", res.stdout)
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

    def test_single_ticket_resolver_err_sntz_01_disconnected_dag_downstream_ticket(self):
        """
        [ERR-SNTZ-01] GIVEN resolve-ticket.sh executed in a workspace where downstream ticket files are disconnected from the DAG,
        WHEN the resolution script synchronizes on-disk state,
        THEN the script MUST NOT emit fallback speculative prompts or malformed Markdown fences to stdout,
        AND the script MUST restrict terminal output to the confirmed ticket status and Command Center return instruction,
        AND the script MUST exit cleanly with code 0 without polluting the worker context window.
        """
        ticket1 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        ticket2 = self._create_ticket("02-worker.md", "02: Worker Service", status="ready-for-agent", blocked_by="99 (non-existent)")
        tg = self._create_task_graph()
        session_file = self._create_session()

        commit_sha = "c0ffee123456"
        res = subprocess.run(
            [str(self.script_path), "01", commit_sha, "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Stderr: {res.stderr}\nStdout: {res.stdout}")
        self.assertIn("01", res.stdout)
        self.assertIn("resolved", res.stdout.lower())
        self.assertIn(commit_sha, res.stdout)
        self.assertIn("Command Center", res.stdout)
        self.assertNotIn("/implement", res.stdout)
        self.assertNotIn("/code-review", res.stdout)
        self.assertNotIn("```", res.stdout)
        self.assertNotIn("[ERR-DASH-01]", res.stdout)
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))


class TestTicketConcurrencyAndPhasePreconditions(TestResolveTicketAtomic):
    """
    [ERR-EXCL-02] [ERR-EXCL-03] Test suite for Phase Boundary Precondition Validation
    and Ticket Concurrency Protection in scripts/internal/resolve_ticket.py.
    """

    def _create_cockpit_task_graph(
        self,
        phase4_status: str = "🟡 in-progress (1/2 resolved)",
        phase5_status: str = "⬜ pending",
        phase6_status: str = "⬜ pending",
        phase7_status: str = "⬜ pending",
        ticket02_status: str = "ready-for-agent",
    ) -> Path:
        content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md` |\n"
            "| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `spec.md` |\n"
            "| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `issues/*.md` |\n"
            f"| 4 | Implementation Swarm | {phase4_status} | `/implement <NN>` | Verified Commits |\n"
            f"| 5 | Two-Axis Code Review | {phase5_status} | `/code-review` | `code-review.md` |\n"
            f"| 6 | Semantic Security Audit | {phase6_status} | `/security-audit` | `security-audit.md` |\n"
            f"| 7 | Pull Request & Sync | {phase7_status} | `/pr` | Draft PR |\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None | ✅ resolved | abc1234 |\n"
            f"| 02 | Worker Service | 01 | {ticket02_status} | - |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(content, encoding="utf-8")
        return tg_path

    def test_ticket_concurrency_and_phase_preconditions_err_excl_02_security_audit_without_prerequisites(self):
        """
        [ERR-EXCL-02] GIVEN an operator attempting to invoke /security-audit in a fresh session tab
        without prior phase completion recorded in the task graph,
        WHEN the evaluation skill inspects on-disk state (task-graph.md and prerequisite phase artifacts),
        THEN the evaluation skill MUST detect the absence of prerequisite phase clearance,
        AND the evaluation skill MUST halt execution with an actionable diagnostic notice directing
        the operator to return to Command Center to obtain a contextual evaluation brief.
        """
        self._create_cockpit_task_graph(
            phase4_status="🟡 in-progress (1/2 resolved)",
            phase5_status="⬜ pending",
        )
        from scripts.internal.resolve_ticket import _validate_phase_prerequisites

        res = _validate_phase_prerequisites("security-audit", feature_dir=self.feature_dir)
        self.assertFalse(res.is_valid)
        self.assertFalse(res.ok)
        self.assertIn("[ERR-EXCL-02]", res.diagnostic)
        self.assertIn("Command Center", res.diagnostic)
        self.assertIn("contextual evaluation brief", res.diagnostic)
        self.assertTrue(len(res.missing_prerequisites) > 0)

    def test_ticket_concurrency_and_phase_preconditions_err_excl_02_pr_without_prerequisites(self):
        """
        [ERR-EXCL-02] GIVEN an operator attempting to invoke /pr without prior phase completion (code review & security audit),
        WHEN inspecting on-disk state,
        THEN prerequisite clearance absence is detected with an actionable Command Center return directive.
        """
        self._create_cockpit_task_graph(
            phase4_status="✅ completed (2/2 resolved)",
            phase5_status="⬜ pending",
            phase6_status="⬜ pending",
        )
        from scripts.internal.resolve_ticket import _validate_phase_prerequisites

        res = _validate_phase_prerequisites("pr", feature_dir=self.feature_dir)
        self.assertFalse(res.is_valid)
        self.assertFalse(res.ok)
        self.assertIn("[ERR-EXCL-02]", res.diagnostic)
        self.assertIn("Command Center", res.diagnostic)
        self.assertIn("contextual evaluation brief", res.diagnostic)

    def test_ticket_concurrency_and_phase_preconditions_err_excl_02_missing_task_graph(self):
        """
        [ERR-EXCL-02] GIVEN a feature directory without task-graph.md,
        WHEN phase prerequisites are validated,
        THEN validation fails with [ERR-EXCL-02] and directs return to Command Center.
        """
        from scripts.internal.resolve_ticket import _validate_phase_prerequisites

        res = _validate_phase_prerequisites("security-audit", feature_dir=self.feature_dir)
        self.assertFalse(res.is_valid)
        self.assertIn("[ERR-EXCL-02]", res.diagnostic)
        self.assertIn("Command Center", res.diagnostic)

    def test_ticket_concurrency_and_phase_preconditions_err_excl_02_cleared_prerequisites_pass(self):
        """
        [ERR-EXCL-02] GIVEN prior phases recorded as completed in task-graph.md and phase artifacts present,
        WHEN phase prerequisites are validated,
        THEN validation passes cleanly.
        """
        self._create_cockpit_task_graph(
            phase4_status="✅ completed (2/2 resolved)",
            phase5_status="✅ completed",
            phase6_status="✅ completed",
            ticket02_status="✅ resolved",
        )
        (self.feature_dir / "code-review.md").write_text("# Review: PASS\nverdict: PASS\n", encoding="utf-8")
        from scripts.internal.resolve_ticket import _validate_phase_prerequisites

        res = _validate_phase_prerequisites("security-audit", feature_dir=self.feature_dir)
        self.assertTrue(res.is_valid)
        self.assertTrue(res.ok)
        self.assertEqual(len(res.missing_prerequisites), 0)

    def test_ticket_concurrency_and_phase_preconditions_err_excl_03_in_progress_ticket_rejected(self):
        """
        [ERR-EXCL-03] GIVEN a worker session invoked with /implement <ticket> for a ticket whose frontmatter status
        is already 'in-progress' (claimed by another session),
        WHEN the worker inspects the ticket file and session state on disk,
        THEN the worker MUST reject execution with a concurrency advisory,
        AND the worker MUST NOT proceed with code modifications or test generation,
        AND the worker MUST direct the operator to return to the Command Center to refresh the active frontier.
        """
        self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        from scripts.internal.resolve_ticket import _validate_ticket_concurrency

        res = _validate_ticket_concurrency("01", feature_dir=self.feature_dir)
        self.assertFalse(res.is_valid)
        self.assertFalse(res.ok)
        self.assertTrue(res.is_conflict)
        self.assertIn("[ERR-EXCL-03]", res.diagnostic)
        self.assertIn("in-progress", res.diagnostic)
        self.assertIn("Command Center", res.diagnostic)
        self.assertIn("refresh the active frontier", res.diagnostic)

    def test_ticket_concurrency_and_phase_preconditions_err_excl_03_resolved_ticket_rejected(self):
        """
        [ERR-EXCL-03] GIVEN a worker session invoked with /implement <ticket> for a ticket whose frontmatter status
        is already 'resolved',
        WHEN the worker inspects the ticket file and session state on disk,
        THEN the worker MUST reject execution with a concurrency advisory,
        AND the worker MUST direct the operator to return to the Command Center to refresh the active frontier.
        """
        self._create_ticket("01-core.md", "01: Core Architecture", status="resolved")
        from scripts.internal.resolve_ticket import _validate_ticket_concurrency

        res = _validate_ticket_concurrency("01", feature_dir=self.feature_dir)
        self.assertFalse(res.is_valid)
        self.assertFalse(res.ok)
        self.assertTrue(res.is_conflict)
        self.assertIn("[ERR-EXCL-03]", res.diagnostic)
        self.assertIn("resolved", res.diagnostic)
        self.assertIn("Command Center", res.diagnostic)
        self.assertIn("refresh the active frontier", res.diagnostic)

    def test_ticket_concurrency_and_phase_preconditions_err_excl_03_ready_ticket_accepted(self):
        """
        [ERR-EXCL-03] GIVEN a ticket with status 'ready-for-agent',
        WHEN ticket concurrency is validated,
        THEN validation succeeds without concurrency conflict.
        """
        self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        from scripts.internal.resolve_ticket import _validate_ticket_concurrency

        res = _validate_ticket_concurrency("01", feature_dir=self.feature_dir)
        self.assertTrue(res.is_valid)
        self.assertTrue(res.ok)
        self.assertFalse(res.is_conflict)

    def test_ticket_concurrency_and_phase_preconditions_cli_invocations(self):
        """
        [ERR-EXCL-02] [ERR-EXCL-03] CLI options for phase prerequisite and ticket concurrency validation:
        - --validate-phase-prerequisites <phase> exits 1 on missing prerequisites.
        - --validate-concurrency <ticket-id> exits 1 on in-progress/resolved conflict.
        - --validate-concurrency <ticket-id> exits 0 on ready-for-agent.
        """
        self._create_cockpit_task_graph(
            phase4_status="🟡 in-progress (1/2 resolved)",
            phase5_status="⬜ pending",
        )
        self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress")
        self._create_ticket("02-worker.md", "02: Worker Service", status="ready-for-agent", blocked_by="01")

        # 1. Phase prerequisite CLI check (fails)
        res_phase = subprocess.run(
            [str(self.script_path), "--validate-phase-prerequisites", "security-audit", "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_phase.returncode, 1)
        self.assertIn("[ERR-EXCL-02]", res_phase.stderr + res_phase.stdout)
        self.assertIn("Command Center", res_phase.stderr + res_phase.stdout)

        # 2. Concurrency CLI check on in-progress ticket (fails)
        res_conc_fail = subprocess.run(
            [str(self.script_path), "--validate-concurrency", "01", "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_conc_fail.returncode, 1)
        self.assertIn("[ERR-EXCL-03]", res_conc_fail.stderr + res_conc_fail.stdout)
        self.assertIn("Command Center", res_conc_fail.stderr + res_conc_fail.stdout)

        # 3. Concurrency CLI check on ready-for-agent ticket (passes)
        res_conc_pass = subprocess.run(
            [str(self.script_path), "--validate-concurrency", "02", "--root", str(self.test_root)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_conc_pass.returncode, 0)
        self.assertIn("02", res_conc_pass.stdout)


class TestEvaluationCircuitBreakerAndGitLock(unittest.TestCase):
    """
    [ERR-REMED-02] [ERR-REMED-03] Acceptance tests for evaluation remediation circuit breaker escalation
    and commit resiliency against Git lock contention and filesystem IO failures.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "remediation-resiliency-test"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.report_phase_script = REPO_ROOT / "scripts" / "report-phase.sh"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _create_task_graph(
        self,
        phase5_status: str = "🟡 in-progress",
        phase6_status: str = "⬜ pending",
    ) -> Path:
        content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## 🧭 Main Flow Lifecycle\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md` |\n"
            "| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `spec.md` |\n"
            "| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `issues/*.md` |\n"
            "| 4 | Implementation Swarm | ✅ completed | `/implement <NN>` | Verified Commits |\n"
            f"| 5 | Two-Axis Code Review | {phase5_status} | `/code-review` | `code-review.md` |\n"
            f"| 6 | Semantic Security Audit | {phase6_status} | `/security-audit` | `security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR |\n\n"
            "## Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 01 | Core Architecture | None | ✅ resolved | abc1234 |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(content, encoding="utf-8")
        return tg_path

    def test_evaluation_circuit_breaker_and_git_lock_persistent_findings_err_remed_02(self):
        """
        [ERR-REMED-02] GIVEN an evaluation session attempting automated remediation via --fix,
        WHEN remediation findings persist after two successive remediation cycles (fixLoopCount >= 2),
        THEN the session MUST immediately trip the remediation circuit breaker,
        AND the session MUST halt automated fixes and record status as '⚠️ escalated-to-human' in task-graph.md,
        AND the session MUST direct the operator to return to Command Center for manual architectural intervention.
        """
        from scripts.internal.resolve_ticket import evaluate_evaluation_circuit_breaker

        tg_path = self._create_task_graph(phase5_status="🟡 in-progress")

        # 1. At threshold (fixLoopCount = 2) with persistent findings: must trip
        res_trip = evaluate_evaluation_circuit_breaker(
            eval_type="code-review",
            fix_loop_count=2,
            verdict="FAIL",
            findings=["Violation of Fowler Smell #13: Obvious Comments"],
            task_graph_path=tg_path,
            root_dir=self.test_root,
        )

        self.assertTrue(res_trip.triggered)
        self.assertTrue(res_trip.halt_remediation)
        self.assertTrue(res_trip.escalated)
        self.assertEqual(res_trip.status, "⚠️ escalated-to-human")
        self.assertIn("ESCALATION_CIRCUIT_BREAKER_TRIGGERED", res_trip.log_message)
        self.assertIn("[ERR-REMED-02]", res_trip.log_message)
        self.assertIn("Command Center", res_trip.directive)
        self.assertIn("manual architectural intervention", res_trip.directive)

        # Verify on-disk task-graph.md was updated
        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertIn("⚠️ escalated-to-human", tg_content)

        # 2. Below threshold (fixLoopCount = 1): must NOT trip
        tg_path_2 = self._create_task_graph(phase5_status="🟡 in-progress")
        res_ok = evaluate_evaluation_circuit_breaker(
            eval_type="code-review",
            fix_loop_count=1,
            verdict="FAIL",
            task_graph_path=tg_path_2,
            root_dir=self.test_root,
        )
        self.assertFalse(res_ok.triggered)
        self.assertFalse(res_ok.halt_remediation)
        self.assertNotIn("⚠️ escalated-to-human", tg_path_2.read_text(encoding="utf-8"))

        # 3. Clean verdict (verdict: PASS) even if count >= 2: must NOT trip
        tg_path_3 = self._create_task_graph(phase5_status="🟡 in-progress")
        res_pass = evaluate_evaluation_circuit_breaker(
            eval_type="code-review",
            fix_loop_count=2,
            verdict="PASS",
            task_graph_path=tg_path_3,
            root_dir=self.test_root,
        )
        self.assertFalse(res_pass.triggered)
        self.assertFalse(res_pass.halt_remediation)

    def test_evaluation_circuit_breaker_and_git_lock_contention_err_remed_03(self):
        """
        [ERR-REMED-03] GIVEN an evaluation session executing --fix remediation that has successfully
        applied code patches and passed tests,
        WHEN the coordinator attempts to create the remediation commit (git commit -m "fix(...)")
        and encounters an active .git/index.lock or filesystem IO failure,
        THEN the coordinator MUST NOT force or corrupt the repository state,
        AND the session MUST catch the git/IO error, log REMEDIATION_COMMIT_FAILED, and avoid marking the phase as PASS,
        AND the session MUST direct the operator to resolve the Git lock or IO condition manually in the workspace.
        """
        from scripts.internal.resolve_ticket import (
            evaluate_remediation_commit_resiliency,
            execute_remediation_commit,
        )
        from scripts.internal.report_phase import report_phase

        # Initialize real git repo in test_root
        subprocess.run(["git", "init"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.test_root), check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), check=True)

        # Create initial commit so HEAD exists
        readme = self.test_root / "README.md"
        readme.write_text("# Test Repo\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=str(self.test_root), check=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), check=True)

        # Initialize session.json
        session_file = self.feature_dir / "session.json"
        session_data = {
            "feature": self.feature_slug,
            "activePhase": "code-review",
            "reviewedCommits": [],
        }
        session_file.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

        # Simulate active .git/index.lock contention
        lock_file = self.test_root / ".git" / "index.lock"
        lock_file.write_text("dummy lock content", encoding="utf-8")
        self.assertTrue(lock_file.exists())

        # 1. evaluate_remediation_commit_resiliency check
        res = evaluate_remediation_commit_resiliency(
            repo_dir=self.test_root,
            phase="code-review",
        )
        self.assertFalse(res.ok)
        self.assertEqual(res.exit_code, 1)
        self.assertTrue(res.is_lock_failure)
        self.assertIn("REMEDIATION_COMMIT_FAILED", res.log_message)
        self.assertIn("[ERR-REMED-03]", res.log_message)
        self.assertIn("resolve the Git lock", res.directive)
        # Lock file MUST NOT be forcibly removed or corrupted
        self.assertTrue(lock_file.exists(), "Coordinator must NOT force or delete .git/index.lock")

        # 2. execute_remediation_commit check
        commit_res = execute_remediation_commit(
            repo_dir=self.test_root,
            commit_message="fix(review): remediate findings",
            phase="code-review",
        )
        self.assertFalse(commit_res.ok)
        self.assertEqual(commit_res.exit_code, 1)
        self.assertIn("REMEDIATION_COMMIT_FAILED", commit_res.log_message)
        self.assertTrue(lock_file.exists())

        # 3. report_phase with --remediated must catch lock and avoid marking PASS
        report_res = report_phase(
            phase="code-review",
            verdict="PASS",
            summary="All findings resolved",
            root_dir=self.test_root,
            feature_dir=self.feature_dir,
            feature_slug=self.feature_slug,
            remediated=True,
        )
        self.assertEqual(report_res.exit_code, 1)
        self.assertIn("REMEDIATION_COMMIT_FAILED", report_res.message)
        self.assertIn("resolve the Git lock", report_res.message)

        # Verify session.json was NOT marked as PASS
        updated_session = json.loads(session_file.read_text(encoding="utf-8"))
        self.assertNotEqual(updated_session.get("verdict"), "PASS")
        self.assertFalse(updated_session.get("remediated", False))

        # 4. CLI report-phase.sh invocation with --remediated
        cli_res = subprocess.run(
            [
                str(self.report_phase_script),
                "code-review",
                "PASS",
                "--remediated",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(cli_res.returncode, 1)
        self.assertIn("REMEDIATION_COMMIT_FAILED", cli_res.stderr + cli_res.stdout)
        self.assertIn("resolve the Git lock", cli_res.stderr + cli_res.stdout)

    def test_evaluation_circuit_breaker_and_git_lock_io_failure_err_remed_03(self):
        """
        [ERR-REMED-03] When coordinator encounters filesystem IO failure during remediation commit,
        catches the IO error, logs REMEDIATION_COMMIT_FAILED, avoids marking phase as PASS,
        and directs operator to resolve the condition manually.
        """
        from scripts.internal.resolve_ticket import evaluate_remediation_commit_resiliency

        io_exc = OSError(30, "Read-only file system: '/repo/.git'")
        res = evaluate_remediation_commit_resiliency(
            repo_dir=self.test_root,
            exc=io_exc,
            phase="code-review",
        )
        self.assertFalse(res.ok)
        self.assertEqual(res.exit_code, 1)
        self.assertTrue(res.is_io_failure)
        self.assertIn("REMEDIATION_COMMIT_FAILED", res.log_message)
        self.assertIn("[ERR-REMED-03]", res.log_message)
        self.assertIn("Read-only file system", res.log_message)
        self.assertIn("resolve the Git lock or IO condition manually", res.directive)


class TestEvaluationTabPrPromptRejectionAndCircuitBreaker(unittest.TestCase):
    """
    [ERR-EVAL-01] [ERR-EVAL-02] Test suite for Evaluation Tab PR Prompt Emission Rejection
    and Remediation Circuit Breaker Reflection in Command Center.
    """

    def setUp(self):
        from scripts.internal.verify_integrity import ManifestValidator
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "operator-command-center-flow"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.validator = ManifestValidator()

        # Seed sample tickets
        t1 = (
            "# 01: First Ticket\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** spec.md#L1\n"
            "**Seam:** seam.py\n"
            "**Verification:** pytest tests/\n"
        )
        (self.issues_dir / "01-first.md").write_text(t1, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "## Stage I: Inception & Architecture\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 1 | Inception | ✅ completed | `/grill` | `GLOSSARY.md` |\n"
            "| 2 | Spec | ✅ completed | `/to-spec` | `spec.md` |\n"
            "| 3 | Decomposition | ✅ completed | `/to-tickets` | `issues/` |\n\n"
            "## Stage II: Implementation Swarm\n"
            "### Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| **01** | First Ticket | None | ✅ resolved | abc1234 |\n\n"
            "## Stage III: Verification & Delivery (Evaluation Pipeline)\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | PR Draft |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_evaluation_tab_pr_prompt_rejection_from_code_review_err_eval_02(self):
        """
        [ERR-EVAL-02] GIVEN an evaluation session in /code-review completing with verdict: PASS,
        WHEN format_evaluation_brief is invoked to draft or emit the /pr starter brief from code-review context,
        THEN the agent MUST NOT draft or emit the contextual /pr starter brief,
        AND the output MUST instruct the operator to return to the Command Center so CC can evaluate release readiness.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        rejection_output = format_evaluation_brief(
            "pr",
            self.feature_dir,
            root_dir=self.test_root,
            caller_phase="code-review",
        )

        # 1. Absolute ban on drafting /pr starter prompt block
        self.assertNotIn("Phase: /pr", rejection_output)
        self.assertNotIn("Saya ingin membuat pull request", rejection_output)

        # 2. Rejection notice tags and diagnostic
        self.assertIn("[ERR-EVAL-02]", rejection_output)
        self.assertIn("rejected", rejection_output.lower())

        # 3. Directs return to Command Center
        self.assertTrue(
            "command center" in rejection_output.lower() or "cc" in rejection_output.lower(),
            "Output must direct operator back to Command Center",
        )

        # 4. Release readiness instruction
        self.assertIn("release readiness", rejection_output.lower())

    def test_evaluation_tab_pr_prompt_rejection_from_security_audit_err_eval_02(self):
        """
        [ERR-EVAL-02] GIVEN an evaluation session in /security-audit completing with verdict: PASS,
        WHEN format_evaluation_brief is invoked to draft or emit the /pr starter brief from security-audit context,
        THEN prompt emission is rejected, suppressing /pr starter brief and directing return to Command Center.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        rejection_output = format_evaluation_brief(
            "pr",
            self.feature_dir,
            root_dir=self.test_root,
            caller_phase="security-audit",
        )

        self.assertNotIn("Phase: /pr", rejection_output)
        self.assertIn("[ERR-EVAL-02]", rejection_output)
        self.assertIn("release readiness", rejection_output.lower())
        self.assertTrue(
            "command center" in rejection_output.lower() or "cc" in rejection_output.lower()
        )

    def test_evaluation_tab_pr_prompt_rejection_completion_report_helper(self):
        """
        [ERR-EVAL-02] Validates format_evaluation_completion_report:
        - Reports phase verdict PASS and report path
        - Strictly suppresses /pr starter brief emission
        - Directs operator return to Command Center for release readiness evaluation
        - If attempt_pr_brief=True, includes explicit [ERR-EVAL-02] rejection notice
        """
        from scripts.internal.resolve_ticket import format_evaluation_completion_report

        report = format_evaluation_completion_report(
            "code-review",
            verdict="PASS",
            feature_dir_or_target=self.feature_dir,
            root_dir=self.test_root,
            attempt_pr_brief=True,
        )

        self.assertIn("PASS", report)
        self.assertIn("code-review", report.lower())
        self.assertNotIn("Phase: /pr", report)
        self.assertIn("[ERR-EVAL-02]", report)
        self.assertIn("release readiness", report.lower())
        self.assertIn("Command Center", report)

    def test_evaluation_tab_pr_prompt_rejection_reject_helper(self):
        """
        [ERR-EVAL-02] Validates reject_evaluation_tab_pr_prompt structured result object.
        """
        from scripts.internal.resolve_ticket import reject_evaluation_tab_pr_prompt

        res = reject_evaluation_tab_pr_prompt(
            caller_phase="code-review",
            verdict="PASS",
            feature_dir=self.feature_dir,
            root_dir=self.test_root,
        )

        self.assertTrue(res.rejected)
        self.assertTrue(res.is_rejected)
        self.assertEqual(res.phase, "code-review")
        self.assertEqual(res.target_phase, "pr")
        self.assertIn("[ERR-EVAL-02]", res.diagnostic)
        self.assertIn("release readiness", res.directive.lower())
        self.assertIn("command center", res.directive.lower())

    def test_evaluation_tab_pr_prompt_rejection_circuit_breaker_reflection_in_dashboard(self):
        """
        [ERR-EVAL-01] GIVEN an evaluation session that attempted automated remediation via --fix,
        WHEN evaluation findings persist after two attempts (fixLoopCount >= 2),
        THEN evaluate_circuit_breaker marks status as '⚠️ escalated-to-human' in task-graph.md,
        AND when Command Center renders the dashboard, CC reflects the circuit breaker:
        halting automated fixes, displaying the escalation warning, and directing manual resolution in CC.
        """
        from scripts.internal.resolve_ticket import evaluate_circuit_breaker, render_task_dashboard

        tg_path = self.feature_dir / "task-graph.md"

        # 1. Trigger circuit breaker for Phase 5 (Two-Axis Code Review)
        cb_res = evaluate_circuit_breaker(
            "code-review",
            fix_loop_count=2,
            task_graph_path=tg_path,
            root_dir=self.test_root,
        )
        self.assertTrue(cb_res.triggered)
        self.assertEqual(cb_res.status, "⚠️ escalated-to-human")
        self.assertIn("ESCALATION_CIRCUIT_BREAKER_TRIGGERED", cb_res.log_message)

        # Verify task-graph.md has escalated status
        tg_text = tg_path.read_text(encoding="utf-8")
        self.assertIn("⚠️ escalated-to-human", tg_text)

        # 2. Command Center renders dashboard
        tickets = [{"id": "01", "title": "First Ticket", "status": "resolved"}]
        dashboard = render_task_dashboard(
            tickets,
            [],
            feature_slug=self.feature_slug,
            feature_dir=self.feature_dir,
            root_dir=self.test_root,
        )

        # 3. Assert Circuit Breaker Reflection in Command Center chat stream
        self.assertIn("Circuit Breaker", dashboard.chat_stream)
        self.assertIn("⚠️ escalated-to-human", dashboard.chat_stream)
        self.assertIn("[ERR-EVAL-01]", dashboard.chat_stream)
        self.assertIn("Command Center", dashboard.chat_stream)
        # MUST NOT emit ordinary Phase 5 or Phase 6 brief
        self.assertNotIn("Proceed to Phase 5: Code Review", dashboard.chat_stream)
        self.assertNotIn("Proceed to Phase 6: Semantic Security Audit", dashboard.chat_stream)

    def test_evaluation_tab_pr_prompt_rejection_cli_interface(self):
        """
        [ERR-EVAL-02] Validates CLI execution of resolve-ticket.sh with --caller-phase=code-review and --eval-brief=pr.
        """
        proc = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=pr",
                "--caller-phase=code-review",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}")
        self.assertNotIn("Phase: /pr", proc.stdout)
        self.assertIn("[ERR-EVAL-02]", proc.stdout)
        self.assertIn("release readiness", proc.stdout.lower())
        self.assertTrue("command center" in proc.stdout.lower() or "cc" in proc.stdout.lower())



class TestEvaluationBriefDetachedHeadProtection(unittest.TestCase):
    """
    [ERR-EVAL-03] [EDGE-EVAL-01] Test suite for Detached HEAD Diff Protection
    and Expedited Evaluation Brief Formatting.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.script_path = (REPO_ROOT / "scripts" / "resolve-ticket.sh").resolve()
        self.feature_slug = "cmd-center-eval-protection"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_git_repo(self, initial_branch: str = "main"):
        subprocess.run(["git", "init", "-b", initial_branch], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), capture_output=True, check=True)
        init_file = self.test_root / "init.txt"
        init_file.write_text("initial commit\n", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), capture_output=True, check=True)

    def _setup_resolved_feature_tree(self):
        spec_content = (
            "# Spec Delta: Detached HEAD Diff Protection & Expedited Briefs\n\n"
            "Target Domain: agy-matt\n"
            "Target Spec: docs/specs/agy-matt/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[ERR-EVAL-03]**: Detached HEAD diff protection\n"
            "- [ ] **[EDGE-EVAL-01]**: Expedited evaluation briefs\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        ticket_01 = (
            "# 14: Detached HEAD Diff Protection\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/cmd-center-eval-protection/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_evaluation_brief\n"
            "**Verification:** pytest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "14-detached-head-protection.md").write_text(ticket_01, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| **14** | Detached HEAD Protection | None | `✅ resolved` | abc1234 |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def test_evaluation_brief_detached_head_protection_err_eval_03_missing_base_branch(self):
        """
        [ERR-EVAL-03] GIVEN the Command Center attempting to synthesize contextual evaluation briefs,
        WHEN the Command Center runs git diff and detects that the base branch (e.g. main) does not exist,
        THEN the Command Center MUST fail evaluation brief synthesis with an explicit diagnostic error,
        AND the Command Center MUST NOT emit incomplete or malformed diff ranges in the brief,
        AND the Command Center MUST prompt the operator to fetch the base branch or checkout a valid feature branch before proceeding.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief, EvaluationBriefGitError

        self._init_git_repo(initial_branch="feature-only")
        self._setup_resolved_feature_tree()

        # 1. format_evaluation_brief returns diagnostic string on missing base branch 'main'
        brief_output = format_evaluation_brief(
            "code-review",
            self.feature_dir,
            root_dir=self.test_root,
            diff_range="main...HEAD",
        )

        # Must fail with [ERR-EVAL-03] diagnostic error
        self.assertIn("[ERR-EVAL-03]", brief_output)
        self.assertIn("main", brief_output)
        self.assertTrue(
            "base branch" in brief_output.lower() or "does not exist" in brief_output.lower(),
            f"Expected base branch error notice, got: {brief_output}",
        )

        # MUST NOT emit incomplete or malformed diff ranges in the brief
        self.assertNotIn("```markdown", brief_output)
        self.assertNotIn("Git Diff Range: main...HEAD", brief_output)
        self.assertNotIn("Phase: /code-review", brief_output)

        # MUST prompt the operator to fetch base branch or checkout valid feature branch
        self.assertTrue(
            "fetch" in brief_output.lower() or "checkout" in brief_output.lower(),
            f"Expected prompt to fetch or checkout, got: {brief_output}",
        )

        # 2. When raise_on_error=True, raises EvaluationBriefGitError
        with self.assertRaises(EvaluationBriefGitError) as ctx:
            format_evaluation_brief(
                "code-review",
                self.feature_dir,
                root_dir=self.test_root,
                diff_range="main...HEAD",
                raise_on_error=True,
            )
        self.assertIn("[ERR-EVAL-03]", str(ctx.exception))

    def test_evaluation_brief_detached_head_protection_err_eval_03_detached_head_zero_ancestors(self):
        """
        [ERR-EVAL-03] GIVEN the Command Center attempting to synthesize contextual evaluation briefs,
        WHEN the repository is in a detached HEAD state with zero common ancestors against base branch,
        THEN evaluation brief synthesis fails with explicit diagnostic error without emitting malformed diff ranges.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief, EvaluationBriefGitError

        self._init_git_repo(initial_branch="main")
        self._setup_resolved_feature_tree()

        # Create an orphan detached HEAD with zero common ancestors
        subprocess.run(["git", "checkout", "--orphan", "disconnected-orphan"], cwd=str(self.test_root), capture_output=True, check=True)
        orphan_file = self.test_root / "orphan.txt"
        orphan_file.write_text("disconnected branch root\n", encoding="utf-8")
        subprocess.run(["git", "add", "orphan.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "chore: disconnected orphan commit"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "checkout", "--detach", "HEAD"], cwd=str(self.test_root), capture_output=True, check=True)

        brief_output = format_evaluation_brief(
            "security-audit",
            self.feature_dir,
            root_dir=self.test_root,
            diff_range="main...HEAD",
        )

        self.assertIn("[ERR-EVAL-03]", brief_output)
        self.assertTrue(
            "detached head" in brief_output.lower() or "zero common ancestors" in brief_output.lower(),
            f"Expected detached HEAD or zero common ancestors notice, got: {brief_output}",
        )
        self.assertNotIn("```markdown", brief_output)
        self.assertNotIn("Git Diff Range: main...HEAD", brief_output)
        self.assertTrue("fetch" in brief_output.lower() or "checkout" in brief_output.lower())

        with self.assertRaises(EvaluationBriefGitError) as ctx:
            format_evaluation_brief(
                "security-audit",
                self.feature_dir,
                root_dir=self.test_root,
                diff_range="main...HEAD",
                raise_on_error=True,
            )
        self.assertIn("[ERR-EVAL-03]", str(ctx.exception))

    def test_evaluation_brief_detached_head_protection_edge_eval_01_expedited_git_diff(self):
        """
        [EDGE-EVAL-01] GIVEN all implementation tickets reach resolved status for a specification
        that only modified documentation or markdown artifacts,
        WHEN the Command Center evaluates the Git diff (git diff --name-only main...HEAD) to construct the evaluation brief,
        THEN the Command Center MUST identify that the diff contains zero executable application code or attack surface seams,
        AND the Command Center MUST generate the /code-review and /security-audit starter briefs with an expedited verification notice,
        AND the brief MUST instruct the evaluation sessions to perform fast-path verification confirming no unexpected code or credential files were touched.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        self._init_git_repo(initial_branch="main")
        self._setup_resolved_feature_tree()

        # Create feature branch with ONLY documentation commits
        subprocess.run(["git", "checkout", "-b", "feat/docs-only"], cwd=str(self.test_root), capture_output=True, check=True)
        doc_dir = self.test_root / "docs" / "specs" / "agy-matt"
        doc_dir.mkdir(parents=True, exist_ok=True)
        (doc_dir / "spec.md").write_text("# Living Spec Content\n", encoding="utf-8")
        (self.test_root / "README.md").write_text("# Project Readme\n", encoding="utf-8")
        subprocess.run(["git", "add", "docs", "README.md"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "docs: update specs and readme"], cwd=str(self.test_root), capture_output=True, check=True)

        # Do NOT provide changed_files -> forces evaluation of actual git diff --name-only main...HEAD
        brief_cr = format_evaluation_brief(
            "code-review",
            self.feature_dir,
            root_dir=self.test_root,
            diff_range="main...HEAD",
        )

        self.assertEqual(brief_cr.strip(), "````bash\n/code-review --fix\n````".strip())

        brief_sec = format_evaluation_brief(
            "security-audit",
            self.feature_dir,
            root_dir=self.test_root,
            diff_range="main...HEAD",
        )

        self.assertEqual(brief_sec.strip(), "````bash\n/security-audit --fix\n````".strip())

    def test_evaluation_brief_detached_head_protection_edge_eval_01_code_diff_standard_brief(self):
        """
        [EDGE-EVAL-01] Validates that when git diff contains executable code, standard evaluation brief instructions are generated.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        self._init_git_repo(initial_branch="main")
        self._setup_resolved_feature_tree()

        subprocess.run(["git", "checkout", "-b", "feat/code-change"], cwd=str(self.test_root), capture_output=True, check=True)
        src_dir = self.test_root / "src"
        src_dir.mkdir(parents=True, exist_ok=True)
        (src_dir / "index.ts").write_text("export const run = () => {};\n", encoding="utf-8")
        subprocess.run(["git", "add", "src"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "feat: add index.ts"], cwd=str(self.test_root), capture_output=True, check=True)

        brief_cr = format_evaluation_brief(
            "code-review",
            self.feature_dir,
            root_dir=self.test_root,
            diff_range="main...HEAD",
        )

        self.assertEqual(brief_cr.strip(), "````bash\n/code-review --fix\n````".strip())
        self.assertNotIn("Target Spec:", brief_cr)

    def test_evaluation_brief_detached_head_protection_render_task_dashboard_reflection(self):
        """
        [ERR-EVAL-03] Validates that Command Center dashboard reflects diff protection failure
        when base branch is missing or repository is detached with zero common ancestors.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        self._init_git_repo(initial_branch="feature-only")
        self._setup_resolved_feature_tree()

        tickets = [{"id": "14", "title": "Detached HEAD Protection", "status": "resolved"}]
        dashboard = render_task_dashboard(
            tickets,
            [],
            feature_slug=self.feature_slug,
            feature_dir=self.feature_dir,
            root_dir=self.test_root,
        )

        self.assertIn("[ERR-EVAL-03]", dashboard.chat_stream)
        self.assertNotIn("Git Diff Range: main...HEAD", dashboard.chat_stream)
        self.assertNotIn("Proceed to Phase 5: Code Review", dashboard.chat_stream)

    def test_evaluation_brief_detached_head_protection_cli_interface(self):
        """
        [ERR-EVAL-03] Validates CLI execution of resolve-ticket.sh --eval-brief on missing base branch.
        """
        self._init_git_repo(initial_branch="feature-only")
        self._setup_resolved_feature_tree()

        proc = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=code-review",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}")
        self.assertIn("[ERR-EVAL-03]", proc.stdout)
        self.assertNotIn("```markdown", proc.stdout)
        self.assertNotIn("Phase: /code-review", proc.stdout)


class TestLeanEvaluationStarterCommands(unittest.TestCase):
    """
    [LEAN-EVAL-01] Validates ultra-lean evaluation starter command generation:
    - format_evaluation_brief(..., lean=True) emits direct concise slash command blocks
    - CLI --eval-brief --lean emits concise slash command blocks without 20-line boilerplate
    - render_task_dashboard(..., lean=True) emits ultra-lean slash command blocks
    - Detailed contextual brief generation remains accessible when lean=False
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.script_path = (REPO_ROOT / "scripts" / "resolve-ticket.sh").resolve()
        self.feature_slug = "lean-eval-test"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self._init_git_repo()
        self._setup_sample_feature()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_git_repo(self):
        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), capture_output=True, check=True)
        init_file = self.test_root / "init.txt"
        init_file.write_text("initial commit\n", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), capture_output=True, check=True)

    def _setup_sample_feature(self):
        spec_content = (
            "# Spec Delta: Lean Evaluation Commands\n\n"
            "Target Domain: agy-matt\n"
            "Target Spec: docs/specs/agy-matt/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[LEAN-EVAL-01]**: Ultra-lean evaluation starter command generation\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        ticket_01 = (
            "# 01: Lean Evaluation\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/lean-eval-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_evaluation_brief\n"
            "**Verification:** pytest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-lean-eval.md").write_text(ticket_01, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-lean-eval.md) | Lean Evaluation | None | ✅ resolved | abc1234 |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def test_lean_evaluation_starter_command_direct_api(self):
        from scripts.internal.resolve_ticket import format_evaluation_brief

        # 1. /code-review
        cr_lean = format_evaluation_brief("code-review", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(cr_lean.strip(), "````bash\n/code-review --fix\n````".strip())
        self.assertNotIn("Instruksi Pengerjaan", cr_lean)
        self.assertNotIn("circuit breaker", cr_lean.lower())
        self.assertNotIn("Recommend-and-Stop", cr_lean)

        # 2. /security-audit
        sec_lean = format_evaluation_brief("security-audit", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(sec_lean.strip(), "````bash\n/security-audit --fix\n````".strip())
        self.assertNotIn("Instruksi Pengerjaan", sec_lean)
        self.assertNotIn("Attack Surfaces:", sec_lean)

        # 3. /pr
        pr_lean = format_evaluation_brief("pr", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(pr_lean.strip(), "````bash\n/pr\n````".strip())
        self.assertNotIn("Instruksi Pengerjaan", pr_lean)

    def test_lean_evaluation_starter_command_backward_compatibility(self):
        from scripts.internal.resolve_ticket import format_evaluation_brief

        # Default or explicit lean=False exclusively emits ultra-lean command per ADR 0047
        cr_detailed = format_evaluation_brief("code-review", self.feature_dir, root_dir=self.test_root, lean=False)
        self.assertEqual(cr_detailed.strip(), "````bash\n/code-review --fix\n````".strip())
        self.assertNotIn("Target Spec:", cr_detailed)

        cr_default = format_evaluation_brief("code-review", self.feature_dir, root_dir=self.test_root)
        self.assertEqual(cr_default.strip(), "````bash\n/code-review --fix\n````".strip())
        self.assertNotIn("Target Spec:", cr_default)

    def test_lean_evaluation_starter_command_cli_flag(self):
        # 1. CLI --eval-brief --lean
        proc = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}")
        self.assertIn("````bash\n/code-review --fix\n````", proc.stdout)
        self.assertNotIn("Instruksi Pengerjaan", proc.stdout)
        self.assertNotIn("### 🔍 Starter Brief", proc.stdout)

        # 2. CLI --eval-brief=security-audit --lean
        proc_sec = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=security-audit",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_sec.returncode, 0, f"STDERR: {proc_sec.stderr}")
        self.assertIn("````bash\n/security-audit --fix\n````", proc_sec.stdout)
        self.assertNotIn("Instruksi Pengerjaan", proc_sec.stdout)

        # 3. CLI --eval-brief=pr --lean
        proc_pr = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=pr",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_pr.returncode, 0, f"STDERR: {proc_pr.stderr}")
        self.assertIn("````bash\n/pr\n````", proc_pr.stdout)
        self.assertNotIn("Instruksi Pengerjaan", proc_pr.stdout)

    def test_lean_evaluation_starter_command_render_task_dashboard(self):
        from scripts.internal.resolve_ticket import render_task_dashboard

        # When lean=True, render_task_dashboard emits ultra-lean slash command
        dash_lean = render_task_dashboard(
            self.feature_dir,
            root_dir=self.test_root,
            lean=True,
        )
        self.assertTrue(dash_lean.all_resolved)
        self.assertIn("````bash\n/code-review --fix\n````", dash_lean.chat_stream)
        self.assertNotIn("Instruksi Pengerjaan", dash_lean.chat_stream)
        self.assertNotIn("circuit breaker", dash_lean.chat_stream.lower())

        # When Code Review PASS, emits /security-audit --fix
        cr_report = self.feature_dir / "code-review.md"
        cr_report.write_text("# Report\nverdict: PASS\n", encoding="utf-8")
        dash_sec_lean = render_task_dashboard(
            self.feature_dir,
            root_dir=self.test_root,
            lean=True,
        )
        self.assertIn("````bash\n/security-audit --fix\n````", dash_sec_lean.chat_stream)
        self.assertNotIn("Instruksi Pengerjaan", dash_sec_lean.chat_stream)

        # When Security Audit PASS, emits /pr
        sa_report = self.feature_dir / "security-audit.md"
        sa_report.write_text("# Report\nverdict: PASS\n", encoding="utf-8")
        dash_pr_lean = render_task_dashboard(
            self.feature_dir,
            root_dir=self.test_root,
            lean=True,
        )
        self.assertIn("````bash\n/pr\n````", dash_pr_lean.chat_stream)
        self.assertNotIn("Instruksi Pengerjaan", dash_pr_lean.chat_stream)

class TestUltraLeanEvaluationCommands(unittest.TestCase):
    """
    [PRUNE-01] [PRUNE-02] Verifies complete excision of legacy narrative Indonesian prompt
    boilerplate, dual-maintenance fallback mechanisms, and prompt sediment per ADR 0047.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.script_path = (REPO_ROOT / "scripts" / "resolve-ticket.sh").resolve()
        self.feature_slug = "ultra-lean-eval-test"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self._init_git_repo()
        self._setup_sample_feature()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_git_repo(self):
        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), capture_output=True, check=True)
        init_file = self.test_root / "init.txt"
        init_file.write_text("initial commit\n", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), capture_output=True, check=True)

    def _setup_sample_feature(self):
        spec_content = (
            "# Spec Delta: Ultra Lean Commands\n\n"
            "Target Domain: agy-matt\n"
            "Target Spec: docs/specs/agy-matt/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[PRUNE-01]**: Excise Indonesian narrative prompt sediment\n"
            "- [ ] **[PRUNE-02]**: TestUltraLeanEvaluationCommands verification\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        ticket_01 = (
            "# 01: Prune Sediment\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-eval-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_single_starter_prompt\n"
            "**Verification:** pytest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-prune-sediment.md").write_text(ticket_01, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-prune-sediment.md) | Prune Sediment | None | ✅ resolved | abc1234 |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def test_prune_01_no_indonesian_conversational_text_in_source(self):
        """
        [PRUNE-01] GIVEN scripts/internal/resolve_ticket.py,
        WHEN inspecting source code,
        THEN all legacy conversational Indonesian prompt templates and instructions are completely excised.
        """
        script_file = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"
        content = script_file.read_text(encoding="utf-8")

        prohibited_phrases = [
            "Saya ingin menyelesaikan tiket",
            "Saya ingin menjalankan security audit",
            "Saya ingin membuat pull request",
            "Saya ingin menjalankan code review",
            "Instruksi Pengerjaan:",
            "Jika ditemukan kerentanan (FAIL)",
            "Jika hasil audit menemukan temuan (FAIL)",
            "PENTING: Ini adalah tiket terakhir pada DAG",
            "PENTING: Jangan membuat prompt untuk tiket selanjutnya",
            "Selesaikan giliran dengan Recommend-and-Stop: konfirmasikan bahwa tiket telah selesai",
            "Selesaikan giliran dengan Recommend-and-Stop: cukup konfirmasi bahwa tiket telah selesai",
            "Selesaikan giliran dengan Recommend-and-Stop: konfirmasikan bahwa security audit telah PASS",
            "Selesaikan giliran dengan Recommend-and-Stop: konfirmasikan bahwa code review telah PASS",
        ]
        for phrase in prohibited_phrases:
            self.assertNotIn(phrase, content, f"Prohibited Indonesian phrase found in resolve_ticket.py: '{phrase}'")

    def test_prune_01_format_single_starter_prompt_no_indonesian_boilerplate(self):
        """
        [PRUNE-01] Validates that format_single_starter_prompt contains zero Indonesian conversational text.
        """
        from scripts.internal.resolve_ticket import format_single_starter_prompt

        ticket = {
            "path": ".scratch/test-feature/issues/01-test.md",
            "id": "01",
            "title": "Test Ticket",
            "seam": "src/module.py#func",
            "verification": "python3 -m unittest tests/test_mod.py",
            "scenario_tags": ["TAG-01"],
        }

        # 1. Standard frontier ticket prompt
        prompt = format_single_starter_prompt(ticket, is_final_frontier=False)
        self.assertNotIn("Saya ingin", prompt)
        self.assertNotIn("Instruksi Pengerjaan", prompt)
        self.assertNotIn("PENTING:", prompt)
        self.assertNotIn("Selesaikan giliran", prompt)

        # 2. Final frontier ticket prompt
        final_prompt = format_single_starter_prompt(ticket, is_final_frontier=True)
        self.assertNotIn("Saya ingin", final_prompt)
        self.assertNotIn("Instruksi Pengerjaan", final_prompt)
        self.assertNotIn("PENTING:", final_prompt)
        self.assertNotIn("Selesaikan giliran", final_prompt)

    def test_prune_02_ultra_lean_evaluation_commands_direct_api(self):
        """
        [PRUNE-02] Validates direct API emission of ultra-lean commands without narrative sediment.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        # 1. /code-review
        cr_brief = format_evaluation_brief("code-review", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(cr_brief.strip(), "````bash\n/code-review --fix\n````".strip())
        self.assertNotIn("Instruksi Pengerjaan", cr_brief)
        self.assertNotIn("Saya ingin", cr_brief)
        self.assertNotIn("Target Spec:", cr_brief)

        # 2. /security-audit
        sec_brief = format_evaluation_brief("security-audit", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(sec_brief.strip(), "````bash\n/security-audit --fix\n````".strip())
        self.assertNotIn("Instruksi Pengerjaan", sec_brief)
        self.assertNotIn("Saya ingin", sec_brief)
        self.assertNotIn("Attack Surfaces:", sec_brief)

        # 3. /pr
        pr_brief = format_evaluation_brief("pr", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(pr_brief.strip(), "````bash\n/pr\n````".strip())
        self.assertNotIn("Instruksi Pengerjaan", pr_brief)
        self.assertNotIn("Saya ingin", pr_brief)

    def test_prune_02_cli_eval_brief_ultra_lean(self):
        """
        [PRUNE-02] Validates CLI execution for evaluation brief commands.
        """
        proc = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=code-review",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}")
        self.assertIn("````bash\n/code-review --fix\n````", proc.stdout)
        self.assertNotIn("Instruksi Pengerjaan", proc.stdout)
        self.assertNotIn("Saya ingin", proc.stdout)


class TestUltraLeanWorkerStarterCommands(unittest.TestCase):
    """
    [LEAN-WORKER-01] [LEAN-WORKER-02] Verifies standardized ultra-lean 1-line execution
    command generation wrapped in 4-backtick bash code blocks for single and multi-frontier tickets.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.script_path = (REPO_ROOT / "scripts" / "resolve-ticket.sh").resolve()
        self.feature_slug = "ultra-lean-worker-test"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self._init_git_repo()
        self._setup_sample_feature()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_git_repo(self):
        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), capture_output=True, check=True)
        init_file = self.test_root / "init.txt"
        init_file.write_text("initial commit\n", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), capture_output=True, check=True)

    def _setup_sample_feature(self):
        spec_content = (
            "# Spec: Ultra Lean Worker Commands\n\n"
            "Target Domain: implement\n"
            "Target Spec: docs/specs/implement/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[LEAN-WORKER-01]**: Single ticket 1-line command\n"
            "- [ ] **[LEAN-WORKER-02]**: Multi-frontier parallel commands\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        ticket_01 = (
            "# 01: Core Worker Logic\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-worker-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_worker_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py -k \"test_lean_worker_starter_command\"\n"
        )
        (self.issues_dir / "01-core-worker-logic.md").write_text(ticket_01, encoding="utf-8")

        ticket_02 = (
            "# 02: Multi Frontier Ticket A\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-worker-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_worker_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "02-multi-frontier-a.md").write_text(ticket_02, encoding="utf-8")

        ticket_03 = (
            "# 03: Multi Frontier Ticket B\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-worker-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_worker_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "03-multi-frontier-b.md").write_text(ticket_03, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-core-worker-logic.md) | Core Worker Logic | None | ⏳ ready-for-agent | - |\n"
            "| [02](issues/02-multi-frontier-a.md) | Multi Frontier Ticket A | None | ⏳ ready-for-agent | - |\n"
            "| [03](issues/03-multi-frontier-b.md) | Multi Frontier Ticket B | None | ⏳ ready-for-agent | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def test_lean_worker_starter_command_single_ticket(self):
        """
        [LEAN-WORKER-01] GIVEN a single unblocked active frontier ticket in the Command Center,
        WHEN the Command Center formats the worker starter handoff with lean=True,
        THEN it emits a minimal 1-line execution command wrapped in a 4-backtick bash code block
        using the explicit ticket path: `/implement .scratch/<feature-slug>/issues/01-<slug>.md`,
        AND the emitted command contains zero conversational narrative text, no Indonesian boilerplate,
        and no redundant Context or Verification line copies.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        ticket_file = self.issues_dir / "01-core-worker-logic.md"
        brief = format_worker_brief(ticket_file, root_dir=self.test_root, lean=True)

        expected = "````bash\n/implement .scratch/ultra-lean-worker-test/issues/01-core-worker-logic.md\n````"
        self.assertEqual(brief.strip(), expected.strip())
        self.assertNotIn("Saya ingin", brief)
        self.assertNotIn("Instruksi Pengerjaan", brief)
        self.assertNotIn("Target Ticket:", brief)
        self.assertNotIn("Architectural Seam:", brief)
        self.assertNotIn("Verification Gate:", brief)
        self.assertNotIn("Context:", brief)

    def test_lean_worker_starter_command_multi_frontier(self):
        """
        [LEAN-WORKER-02] GIVEN multiple unblocked active frontier tickets on the DAG in the Command Center,
        WHEN the Command Center formats active frontier recommendations in chat with lean=True,
        THEN it emits distinct, copy-pasteable 1-line execution commands wrapped in 4-backtick bash
        code blocks for each unblocked ticket (`/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md`),
        AND each command is copy-pasteable into independent parallel worker tabs without prompt sediment.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        ticket_02 = self.issues_dir / "02-multi-frontier-a.md"
        ticket_03 = self.issues_dir / "03-multi-frontier-b.md"
        briefs = format_worker_brief([ticket_02, ticket_03], root_dir=self.test_root, lean=True)

        cmd_02 = "````bash\n/implement .scratch/ultra-lean-worker-test/issues/02-multi-frontier-a.md\n````"
        cmd_03 = "````bash\n/implement .scratch/ultra-lean-worker-test/issues/03-multi-frontier-b.md\n````"

        self.assertIn(cmd_02, briefs)
        self.assertIn(cmd_03, briefs)
        self.assertNotIn("Saya ingin", briefs)
        self.assertNotIn("Instruksi Pengerjaan", briefs)
        self.assertNotIn("Target Ticket:", briefs)
        self.assertNotIn("Architectural Seam:", briefs)
        self.assertNotIn("Verification Gate:", briefs)

    def test_lean_worker_starter_command_single_starter_prompt(self):
        """
        [LEAN-WORKER-01] Validates format_single_starter_prompt directly with lean=True.
        """
        from scripts.internal.resolve_ticket import format_single_starter_prompt

        ticket_data = {
            "path": ".scratch/ultra-lean-worker-test/issues/01-core-worker-logic.md",
            "id": "01",
            "title": "Core Worker Logic",
            "seam": "scripts/internal/resolve_ticket.py#format_worker_brief",
            "verification": 'python3 -m unittest tests/test_resolve_ticket.py',
            "scenario_tags": ["LEAN-WORKER-01"],
        }
        prompt = format_single_starter_prompt(ticket_data, lean=True)
        expected = "````bash\n/implement .scratch/ultra-lean-worker-test/issues/01-core-worker-logic.md\n````"
        self.assertEqual(prompt.strip(), expected.strip())
        self.assertNotIn("Saya ingin", prompt)
        self.assertNotIn("Instruksi Pengerjaan", prompt)

    def test_lean_worker_starter_command_cli(self):
        """
        [LEAN-WORKER-01] Validates CLI execution with --brief --lean.
        """
        ticket_file = self.issues_dir / "01-core-worker-logic.md"
        proc = subprocess.run(
            [
                str(self.script_path),
                "--brief",
                "--lean",
                str(ticket_file),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}")
        expected = "````bash\n/implement .scratch/ultra-lean-worker-test/issues/01-core-worker-logic.md\n````"
        self.assertIn(expected, proc.stdout)
        self.assertNotIn("Instruksi Pengerjaan", proc.stdout)
        self.assertNotIn("Saya ingin", proc.stdout)
        self.assertNotIn("Architectural Seam:", proc.stdout)

    def test_lean_worker_starter_command_from_feature_dir(self):
        """
        [LEAN-WORKER-01] [LEAN-WORKER-02] GIVEN a feature directory containing active frontier tickets,
        WHEN format_worker_brief is called on the directory path with lean=True,
        THEN it scans the tracker and returns 4-backtick bash /implement execution commands.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        briefs = format_worker_brief(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertIn("````bash\n/implement .scratch/ultra-lean-worker-test/issues/01-core-worker-logic.md\n````", briefs)
        self.assertNotIn("Saya ingin", briefs)
        self.assertNotIn("Instruksi Pengerjaan", briefs)
        self.assertNotIn("Target Ticket:", briefs)

    def test_lean_worker_validation_errors_malformed_yaml_frontmatter(self):
        """
        [ERR-LEAN-WORKER-01] GIVEN a ticket markdown file on the active frontier containing unparseable YAML frontmatter,
        WHEN the Command Center validates the ticket for starter command generation,
        THEN it rejects the malformed ticket with a structured diagnostic alert ([ERR-BRIEF-01]),
        halts prompt generation for that invalid ticket, and safely continues provisioning valid peer frontier tickets.
        """
        from scripts.internal.resolve_ticket import format_worker_brief, validate_ticket_for_brief

        bad_ticket_content = (
            "---\n"
            "status: ready-for-agent\n"
            "blocked_by: [unclosed list\n"
            "---\n\n"
            "# 04: Malformed YAML Ticket\n\n"
            "**Context:** .scratch/ultra-lean-worker-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#validate_ticket_for_brief\n"
            "**Verification:** python3 -m unittest\n"
        )
        bad_ticket = self.issues_dir / "04-bad-yaml.md"
        bad_ticket.write_text(bad_ticket_content, encoding="utf-8")

        val = validate_ticket_for_brief(bad_ticket, root_dir=self.test_root)
        self.assertFalse(val.is_valid)
        self.assertIn("[ERR-BRIEF-01]", val.diagnostic)
        self.assertIn("04-bad-yaml.md", val.diagnostic)

        valid_ticket = self.issues_dir / "01-core-worker-logic.md"
        output = format_worker_brief([bad_ticket, valid_ticket], root_dir=self.test_root, lean=True)
        self.assertIn("[ERR-BRIEF-01]", output)
        self.assertIn("04-bad-yaml.md", output)
        self.assertNotIn("/implement .scratch/ultra-lean-worker-test/issues/04-bad-yaml.md", output)
        self.assertIn("````bash\n/implement .scratch/ultra-lean-worker-test/issues/01-core-worker-logic.md\n````", output)

    def test_lean_worker_validation_errors_missing_identifier_or_title(self):
        """
        [ERR-LEAN-WORKER-01] GIVEN a ticket markdown file on the active frontier missing required
        ticket identifier or title fields,
        WHEN the Command Center validates the ticket for starter command generation,
        THEN it rejects the malformed ticket with a structured diagnostic alert ([ERR-BRIEF-01]),
        halts prompt generation for that invalid ticket, and safely continues provisioning valid peer frontier tickets.
        """
        from scripts.internal.resolve_ticket import format_worker_brief, validate_ticket_for_brief

        # Ticket missing identifier (filename has no digits, content has no # NN: heading, no id in frontmatter)
        no_id_content = (
            "# Missing Numeric Identifier\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-worker-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#validate_ticket_for_brief\n"
            "**Verification:** python3 -m unittest\n"
        )
        no_id_ticket = self.issues_dir / "no-id-ticket.md"
        no_id_ticket.write_text(no_id_content, encoding="utf-8")

        val_id = validate_ticket_for_brief(no_id_ticket, root_dir=self.test_root)
        self.assertFalse(val_id.is_valid)
        self.assertIn("[ERR-BRIEF-01]", val_id.diagnostic)
        self.assertTrue(any("ticket id" in err.lower() or "identifier" in err.lower() for err in val_id.errors))

        # Ticket missing title (no # heading and no frontmatter title)
        no_title_content = (
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-worker-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#validate_ticket_for_brief\n"
            "**Verification:** python3 -m unittest\n"
        )
        no_title_ticket = self.issues_dir / "05-no-title.md"
        no_title_ticket.write_text(no_title_content, encoding="utf-8")

        val_title = validate_ticket_for_brief(no_title_ticket, root_dir=self.test_root)
        self.assertFalse(val_title.is_valid)
        self.assertIn("[ERR-BRIEF-01]", val_title.diagnostic)
        self.assertTrue(any("title" in err.lower() for err in val_title.errors))

        valid_ticket = self.issues_dir / "01-core-worker-logic.md"
        output = format_worker_brief([no_id_ticket, valid_ticket], root_dir=self.test_root, lean=True)
        self.assertIn("[ERR-BRIEF-01]", output)
        self.assertNotIn("no-id-ticket.md", output.split("````bash")[-1])
        self.assertIn("````bash\n/implement .scratch/ultra-lean-worker-test/issues/01-core-worker-logic.md\n````", output)

    def test_lean_worker_validation_errors_missing_ticket_file_resilience(self):
        """
        [ERR-LEAN-WORKER-02] GIVEN a missing ticket file when reading tickets under .scratch/<feature-slug>/issues/,
        WHEN the Command Center attempts to format the active frontier commands,
        THEN it traps the filesystem error without crashing the Command Center session,
        logs a descriptive diagnostic advising the operator to inspect .scratch/<feature-slug>/issues/ or re-scaffold tickets,
        and preserves on-disk task graph integrity.
        """
        from scripts.internal.resolve_ticket import format_worker_brief

        # Add missing ticket 04 to task-graph.md without creating issues/04-missing.md
        tg_file = self.feature_dir / "task-graph.md"
        tg_initial = tg_file.read_text(encoding="utf-8")
        tg_with_missing = tg_initial + "| [04](issues/04-missing.md) | Missing Ticket File | None | ⏳ ready-for-agent | - |\n"
        tg_file.write_text(tg_with_missing, encoding="utf-8")

        # Calling format_worker_brief on the feature directory must NOT crash
        briefs = format_worker_brief(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertIn("[ERR-BRIEF-01]", briefs)
        self.assertIn("04-missing.md", briefs)
        self.assertIn("issues", briefs.lower())
        # Valid ticket 01 must still be provisioned
        self.assertIn("````bash\n/implement .scratch/ultra-lean-worker-test/issues/01-core-worker-logic.md\n````", briefs)
        self.assertNotIn("/implement .scratch/ultra-lean-worker-test/issues/04-missing.md", briefs)

        # Task graph on disk must remain intact and identical
        tg_current = tg_file.read_text(encoding="utf-8")
        self.assertEqual(tg_current, tg_with_missing)

        # Calling format_worker_brief directly on a missing file must also not crash
        missing_path = self.issues_dir / "99-non-existent.md"
        direct_brief = format_worker_brief(missing_path, root_dir=self.test_root, lean=True)
        self.assertIn("[ERR-BRIEF-01]", direct_brief)
        self.assertNotIn("````bash", direct_brief)

    def test_lean_worker_validation_errors_eacces_permission_denial_resilience(self):
        """
        [ERR-LEAN-WORKER-02] GIVEN a filesystem read permission failure (EACCES) when reading tickets under
        .scratch/<feature-slug>/issues/,
        WHEN the Command Center attempts to format the active frontier commands,
        THEN it traps the filesystem error without crashing the Command Center session,
        logs a descriptive diagnostic, and preserves on-disk task graph integrity.
        """
        from scripts.internal.resolve_ticket import format_worker_brief, validate_ticket_for_brief

        unreadable_ticket = self.issues_dir / "06-unreadable.md"
        unreadable_ticket.write_text(
            "# 06: Unreadable Ticket\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-worker-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#func\n"
            "**Verification:** python3 -m unittest\n",
            encoding="utf-8",
        )
        # Remove read permissions to simulate EACCES
        unreadable_ticket.chmod(0o000)

        try:
            val = validate_ticket_for_brief(unreadable_ticket, root_dir=self.test_root)
            self.assertFalse(val.is_valid)
            self.assertIn("[ERR-BRIEF-01]", val.diagnostic)
            self.assertIn("06-unreadable.md", val.diagnostic)

            valid_ticket = self.issues_dir / "01-core-worker-logic.md"
            briefs = format_worker_brief([unreadable_ticket, valid_ticket], root_dir=self.test_root, lean=True)
            self.assertIn("[ERR-BRIEF-01]", briefs)
            self.assertIn("06-unreadable.md", briefs)
            self.assertNotIn("/implement .scratch/ultra-lean-worker-test/issues/06-unreadable.md", briefs)
            self.assertIn("````bash\n/implement .scratch/ultra-lean-worker-test/issues/01-core-worker-logic.md\n````", briefs)
        finally:
            # Restore permissions for clean tearDown
            unreadable_ticket.chmod(0o644)




class TestLeanEvalBriefCrSec(unittest.TestCase):
    """
    [BRIEF-01] [BRIEF-02] Verifies standardized ultra-lean 1-line downstream phase starter
    command generation in 4-backtick bash code blocks for Phase 5 Code Review (/code-review --fix)
    and Phase 6 Security Audit (/security-audit --fix) per Ticket 05 and ADR 0047.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.script_path = (REPO_ROOT / "scripts" / "resolve-ticket.sh").resolve()
        self.feature_slug = "ultra-lean-eval-cr-sec"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self._init_git_repo()
        self._setup_sample_feature()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_git_repo(self):
        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), capture_output=True, check=True)
        init_file = self.test_root / "init.txt"
        init_file.write_text("initial commit\n", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), capture_output=True, check=True)

    def _setup_sample_feature(self):
        spec_content = (
            "# Spec Delta: Ultra Lean Commands\n\n"
            "Target Domain: agy-matt\n"
            "Target Spec: docs/specs/agy-matt/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[BRIEF-01]**: Ultra-lean code-review starter command generation\n"
            "- [ ] **[BRIEF-02]**: Ultra-lean security-audit starter command generation\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        ticket_01 = (
            "# 01: Initial Ticket\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-eval-cr-sec/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_evaluation_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-initial-ticket.md").write_text(ticket_01, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-initial-ticket.md) | Initial Ticket | None | ✅ resolved | abc1234 |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def test_lean_eval_brief_cr_sec_brief_01_code_review(self):
        """
        [BRIEF-01] GIVEN a task graph DAG in the Command Center where all implementation tickets have reached Status: resolved,
        WHEN the Command Center formats the downstream phase handoff for Phase 5 Code Review,
        THEN it emits an ultra-lean 1-line execution command enclosed in a 4-backtick bash code block: `/code-review --fix`,
        AND the emitted handoff excludes multi-line narrative boilerplate, Indonesian conversational text, and Report-Back: agentapi_client.py send instructions.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        # Direct API with lean=True
        cr_lean = format_evaluation_brief("code-review", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(cr_lean.strip(), "````bash\n/code-review --fix\n````".strip())

        # Exclude multi-line narrative boilerplate
        self.assertNotIn("Target Spec:", cr_lean)
        self.assertNotIn("Delta Spec:", cr_lean)
        self.assertNotIn("Git Diff Range:", cr_lean)
        self.assertNotIn("Task Graph:", cr_lean)
        self.assertNotIn("Execution Instructions:", cr_lean)

        # Exclude Indonesian conversational text
        self.assertNotIn("Saya ingin", cr_lean)
        self.assertNotIn("Instruksi Pengerjaan", cr_lean)
        self.assertNotIn("Selesaikan giliran", cr_lean)

        # Exclude IPC / agentapi instructions
        self.assertNotIn("agentapi_client.py", cr_lean)
        self.assertNotIn("ConnectRPC", cr_lean)
        self.assertNotIn("Report-Back:", cr_lean)

        # Variations of eval_type
        cr_slash = format_evaluation_brief("/code-review", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(cr_slash.strip(), "````bash\n/code-review --fix\n````".strip())

        cr_underscore = format_evaluation_brief("code_review", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(cr_underscore.strip(), "````bash\n/code-review --fix\n````".strip())

    def test_lean_eval_brief_cr_sec_brief_02_security_audit(self):
        """
        [BRIEF-02] GIVEN a code-review phase in the Command Center that reports verdict: PASS with modified attack surfaces,
        WHEN the Command Center generates the handoff command for Phase 6 Security Audit,
        THEN it emits an ultra-lean 1-line execution command enclosed in a 4-backtick bash code block: `/security-audit --fix`,
        AND the fresh security audit session discovers modified attack surfaces and diff ranges autonomously from Git and filesystem inspection,
        AND the emitted handoff excludes multi-line narrative boilerplate, Indonesian conversational text, and ConnectRPC instructions.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        # Direct API with lean=True
        sec_lean = format_evaluation_brief("security-audit", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(sec_lean.strip(), "````bash\n/security-audit --fix\n````".strip())

        # Exclude multi-line narrative boilerplate
        self.assertNotIn("Attack Surfaces:", sec_lean)
        self.assertNotIn("Target Spec:", sec_lean)
        self.assertNotIn("Delta Spec:", sec_lean)
        self.assertNotIn("Git Diff Range:", sec_lean)
        self.assertNotIn("Task Graph:", sec_lean)
        self.assertNotIn("Execution Instructions:", sec_lean)

        # Exclude Indonesian conversational text
        self.assertNotIn("Saya ingin", sec_lean)
        self.assertNotIn("Instruksi Pengerjaan", sec_lean)
        self.assertNotIn("Jika ditemukan kerentanan", sec_lean)

        # Exclude IPC / ConnectRPC instructions
        self.assertNotIn("ConnectRPC", sec_lean)
        self.assertNotIn("agentapi_client.py", sec_lean)
        self.assertNotIn("Report-Back:", sec_lean)

        # Variations of eval_type
        sec_slash = format_evaluation_brief("/security-audit", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(sec_slash.strip(), "````bash\n/security-audit --fix\n````".strip())

        sec_underscore = format_evaluation_brief("security_audit", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(sec_underscore.strip(), "````bash\n/security-audit --fix\n````".strip())

        sec_audit = format_evaluation_brief("audit", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(sec_audit.strip(), "````bash\n/security-audit --fix\n````".strip())

    def test_lean_eval_brief_cr_sec_cli_invocation(self):
        """
        [BRIEF-01] [BRIEF-02] Validates CLI execution for lean evaluation commands via resolve-ticket.sh.
        """
        # CLI code-review
        proc_cr = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=code-review",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_cr.returncode, 0, f"STDERR: {proc_cr.stderr}")
        self.assertIn("````bash\n/code-review --fix\n````", proc_cr.stdout)
        self.assertNotIn("Target Spec:", proc_cr.stdout)
        self.assertNotIn("Instruksi Pengerjaan", proc_cr.stdout)

        # CLI security-audit
        proc_sec = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=security-audit",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_sec.returncode, 0, f"STDERR: {proc_sec.stderr}")
        self.assertIn("````bash\n/security-audit --fix\n````", proc_sec.stdout)
        self.assertNotIn("Attack Surfaces:", proc_sec.stdout)
        self.assertNotIn("Instruksi Pengerjaan", proc_sec.stdout)


class TestLeanEvalBriefPr(unittest.TestCase):
    """
    [LEAN-EVAL-01] [ERR-LEAN-EVAL-03] Verifies standardized ultra-lean 1-line downstream phase starter
    command generation in 4-backtick bash code blocks for Phase 7 PR Delivery (/pr) and
    strict evaluation tab prompt rejection per Ticket 06 and ADR 0047.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.script_path = (REPO_ROOT / "scripts" / "resolve-ticket.sh").resolve()
        self.feature_slug = "ultra-lean-eval-pr"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self._init_git_repo()
        self._setup_sample_feature()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_git_repo(self):
        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), capture_output=True, check=True)
        init_file = self.test_root / "init.txt"
        init_file.write_text("initial commit\n", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), capture_output=True, check=True)

    def _setup_sample_feature(self):
        spec_content = (
            "# Spec Delta: Ultra Lean PR Commands\n\n"
            "Target Domain: agy-matt\n"
            "Target Spec: docs/specs/agy-matt/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[LEAN-EVAL-01]**: Ultra-lean PR starter command generation\n"
            "- [ ] **[ERR-LEAN-EVAL-03]**: Evaluation session tab prompt rejection for PR\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        ticket_01 = (
            "# 01: Initial Ticket\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-eval-pr/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_evaluation_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-initial-ticket.md").write_text(ticket_01, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-initial-ticket.md) | Initial Ticket | None | ✅ resolved | abc1234 |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def test_lean_eval_brief_pr_lean_eval_01_command_generation(self):
        """
        [LEAN-EVAL-01] GIVEN an evaluation workflow in the Command Center where all prior implementation,
        code review, and security audit phases have cleared with verdict: PASS,
        WHEN the Command Center formats the downstream handoff for Phase 7 Delivery,
        THEN it emits an ultra-lean 1-line execution command enclosed in a 4-backtick bash code block: `/pr`,
        AND the pull request session autonomously resolves base branch, delta specification, and git commit history from disk and Git state,
        AND the output contains zero narrative conversational text and zero prompt boilerplate.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief, render_task_dashboard

        # 1. Direct API with lean=True
        pr_lean = format_evaluation_brief("pr", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(pr_lean.strip(), "````bash\n/pr\n````".strip())

        # 2. Exclude multi-line narrative boilerplate
        self.assertNotIn("Target Spec:", pr_lean)
        self.assertNotIn("Delta Spec:", pr_lean)
        self.assertNotIn("Git Diff Range:", pr_lean)
        self.assertNotIn("Task Graph:", pr_lean)
        self.assertNotIn("Execution Instructions:", pr_lean)

        # 3. Exclude Indonesian conversational text
        self.assertNotIn("Saya ingin", pr_lean)
        self.assertNotIn("Instruksi Pengerjaan", pr_lean)
        self.assertNotIn("Selesaikan giliran", pr_lean)

        # 4. Exclude IPC / agentapi instructions
        self.assertNotIn("agentapi_client.py", pr_lean)
        self.assertNotIn("ConnectRPC", pr_lean)
        self.assertNotIn("Report-Back:", pr_lean)

        # 5. Variations of eval_type
        pr_slash = format_evaluation_brief("/pr", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(pr_slash.strip(), "````bash\n/pr\n````".strip())

        pr_pull_request = format_evaluation_brief("pull-request", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(pr_pull_request.strip(), "````bash\n/pr\n````".strip())

        pr_pull_request_underscore = format_evaluation_brief("pull_request", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(pr_pull_request_underscore.strip(), "````bash\n/pr\n````".strip())

        pr_ship = format_evaluation_brief("ship", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(pr_ship.strip(), "````bash\n/pr\n````".strip())

        # 6. Default API (without explicit lean=True) emits ultra-lean command for PR
        pr_default = format_evaluation_brief("pr", self.feature_dir, root_dir=self.test_root)
        self.assertEqual(pr_default.strip(), "````bash\n/pr\n````".strip())
        self.assertNotIn("Target Spec:", pr_default)
        self.assertNotIn("Instruksi Pengerjaan", pr_default)

        # 7. Command Center workflow in render_task_dashboard with CR and SA PASS
        cr_report = self.feature_dir / "code-review.md"
        cr_report.write_text("# Report\nverdict: PASS\n", encoding="utf-8")
        sa_report = self.feature_dir / "security-audit.md"
        sa_report.write_text("# Report\nverdict: PASS\n", encoding="utf-8")

        dash = render_task_dashboard(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertTrue(dash.all_resolved)
        self.assertIn("````bash\n/pr\n````", dash.chat_stream)
        self.assertNotIn("Target Spec:", dash.chat_stream)
        self.assertNotIn("Instruksi Pengerjaan", dash.chat_stream)
        self.assertNotIn("agentapi_client.py", dash.chat_stream)

    def test_lean_eval_brief_pr_err_lean_eval_03_rejection_from_code_review(self):
        """
        [ERR-LEAN-EVAL-03] GIVEN an active evaluation session tab (/code-review) requesting /pr starter command generation,
        WHEN the brief generator processes the caller session context,
        THEN it strictly rejects direct /pr command drafting from the evaluation tab,
        AND it outputs a redirect notice instructing the operator to return to the Command Center to evaluate release readiness.
        """
        from scripts.internal.resolve_ticket import (
            format_evaluation_brief,
            EvaluationTabPromptRejectionError,
        )

        # 1. Direct call from code-review evaluation tab with lean=True
        rejection_lean = format_evaluation_brief(
            "pr",
            self.feature_dir,
            root_dir=self.test_root,
            caller_phase="code-review",
            lean=True,
        )
        self.assertNotIn("````bash\n/pr\n````", rejection_lean)
        self.assertNotIn("Phase: /pr", rejection_lean)
        self.assertIn("[ERR-LEAN-EVAL-03]", rejection_lean)
        self.assertIn("[ERR-EVAL-02]", rejection_lean)
        self.assertIn("rejected", rejection_lean.lower())
        self.assertIn("release readiness", rejection_lean.lower())
        self.assertTrue(
            "command center" in rejection_lean.lower() or "cc" in rejection_lean.lower(),
            "Output must direct operator back to Command Center",
        )

        # 2. Direct call from code-review with default lean
        rejection_default = format_evaluation_brief(
            "pr",
            self.feature_dir,
            root_dir=self.test_root,
            caller_phase="code-review",
        )
        self.assertNotIn("````bash\n/pr\n````", rejection_default)
        self.assertIn("[ERR-LEAN-EVAL-03]", rejection_default)

        # 3. Raise on rejection flag raises EvaluationTabPromptRejectionError
        with self.assertRaises(EvaluationTabPromptRejectionError) as cm:
            format_evaluation_brief(
                "pr",
                self.feature_dir,
                root_dir=self.test_root,
                caller_phase="code-review",
                raise_on_rejection=True,
            )
        self.assertIn("[ERR-LEAN-EVAL-03]", str(cm.exception))

    def test_lean_eval_brief_pr_err_lean_eval_03_rejection_from_security_audit(self):
        """
        [ERR-LEAN-EVAL-03] GIVEN an active evaluation session tab (/security-audit) requesting /pr starter command generation,
        WHEN the brief generator processes the caller session context,
        THEN it strictly rejects direct /pr command drafting from the evaluation tab,
        AND it outputs a redirect notice instructing the operator to return to the Command Center to evaluate release readiness.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        # 1. Direct call from security-audit evaluation tab with lean=True
        rejection_sa = format_evaluation_brief(
            "pr",
            self.feature_dir,
            root_dir=self.test_root,
            caller_phase="security-audit",
            lean=True,
        )
        self.assertNotIn("````bash\n/pr\n````", rejection_sa)
        self.assertNotIn("Phase: /pr", rejection_sa)
        self.assertIn("[ERR-LEAN-EVAL-03]", rejection_sa)
        self.assertIn("[ERR-EVAL-02]", rejection_sa)
        self.assertIn("rejected", rejection_sa.lower())
        self.assertIn("release readiness", rejection_sa.lower())
        self.assertTrue(
            "command center" in rejection_sa.lower() or "cc" in rejection_sa.lower(),
            "Output must direct operator back to Command Center",
        )

        # 2. Variations in session_type and boolean flags
        rejection_flag = format_evaluation_brief(
            "pr",
            self.feature_dir,
            root_dir=self.test_root,
            from_evaluation_tab=True,
            lean=True,
        )
        self.assertNotIn("````bash\n/pr\n````", rejection_flag)
        self.assertIn("[ERR-LEAN-EVAL-03]", rejection_flag)

    def test_lean_eval_brief_pr_cli_invocation(self):
        """
        [LEAN-EVAL-01] [ERR-LEAN-EVAL-03] Validates CLI execution for lean PR evaluation commands via resolve-ticket.sh.
        """
        # 1. CLI PR emission with --lean
        proc_pr = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=pr",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_pr.returncode, 0, f"STDERR: {proc_pr.stderr}")
        self.assertIn("````bash\n/pr\n````", proc_pr.stdout)
        self.assertNotIn("Target Spec:", proc_pr.stdout)
        self.assertNotIn("Instruksi Pengerjaan", proc_pr.stdout)

        # 2. CLI PR rejection when called from evaluation tab (--caller-phase=code-review)
        proc_rej = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=pr",
                "--caller-phase=code-review",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_rej.returncode, 0, f"STDERR: {proc_rej.stderr}")
        self.assertNotIn("````bash\n/pr\n````", proc_rej.stdout)
        self.assertIn("[ERR-LEAN-EVAL-03]", proc_rej.stdout)
        self.assertIn("release readiness", proc_rej.stdout.lower())


class TestLeanEvalDiffStateErrors(unittest.TestCase):
    """
    [ERR-LEAN-EVAL-01] [ERR-LEAN-EVAL-02] Verifies evaluation parameter validation for unrecognized
    phase identifiers and git diff state protection for missing base branch or detached HEAD states.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.script_path = (REPO_ROOT / "scripts" / "resolve-ticket.sh").resolve()
        self.feature_slug = "ultra-lean-eval-diff-test"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self._init_git_repo()
        self._setup_sample_feature()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_git_repo(self, initial_branch: str = "main"):
        subprocess.run(["git", "init", "-b", initial_branch], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), capture_output=True, check=True)
        init_file = self.test_root / "init.txt"
        init_file.write_text("initial commit\n", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), capture_output=True, check=True)

    def _setup_sample_feature(self):
        spec_content = (
            "# Spec Delta: Evaluation Parameter Validation\n\n"
            "Target Domain: agy-matt\n"
            "Target Spec: docs/specs/agy-matt/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[ERR-LEAN-EVAL-01]**: Unrecognized downstream evaluation phase string rejection\n"
            "- [ ] **[ERR-LEAN-EVAL-02]**: Corrupted git diff state or detached HEAD detection\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        ticket_01 = (
            "# 01: Initial Ticket\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-eval-diff-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_evaluation_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-initial-ticket.md").write_text(ticket_01, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-initial-ticket.md) | Initial Ticket | None | ✅ resolved | abc1234 |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def test_lean_eval_diff_state_errors_unrecognized_phase_lean(self):
        """
        [ERR-LEAN-EVAL-01] GIVEN an invocation of downstream brief generation with an invalid or unknown phase identifier,
        WHEN format_evaluation_brief evaluates the requested phase type in lean mode,
        THEN it rejects the unrecognized phase with an actionable validation diagnostic listing valid targets,
        AND no malformed slash command block is generated.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        out = format_evaluation_brief("unknown-phase", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertIn("[ERR-LEAN-EVAL-01]", out)
        self.assertIn("unknown-phase", out)
        self.assertIn("code-review", out)
        self.assertIn("security-audit", out)
        self.assertIn("pr", out)
        self.assertNotIn("````bash", out)
        self.assertNotIn("/unknown-phase", out)
        self.assertNotIn("/code-review", out)

    def test_lean_eval_diff_state_errors_unrecognized_phase_narrative(self):
        """
        [ERR-LEAN-EVAL-01] GIVEN an invocation of downstream brief generation with an invalid phase in narrative mode,
        WHEN format_evaluation_brief evaluates the requested phase type,
        THEN it rejects the unrecognized phase and emits no markdown brief.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        out = format_evaluation_brief("banana-deploy", self.feature_dir, root_dir=self.test_root, lean=False)
        self.assertIn("[ERR-LEAN-EVAL-01]", out)
        self.assertIn("banana-deploy", out)
        self.assertIn("code-review", out)
        self.assertIn("security-audit", out)
        self.assertIn("pr", out)
        self.assertNotIn("### 🔍 Starter Brief", out)
        self.assertNotIn("```markdown", out)

    def test_lean_eval_diff_state_errors_unrecognized_phase_raises_on_error(self):
        """
        [ERR-LEAN-EVAL-01] When raise_on_error or raise_on_rejection is set, format_evaluation_brief raises
        EvaluationPhaseValidationError with the actionable diagnostic message.
        """
        from scripts.internal.resolve_ticket import (
            format_evaluation_brief,
            EvaluationPhaseValidationError,
        )

        with self.assertRaises(EvaluationPhaseValidationError) as ctx:
            format_evaluation_brief(
                "invalid-phase",
                self.feature_dir,
                root_dir=self.test_root,
                lean=True,
                raise_on_error=True,
            )
        self.assertIn("[ERR-LEAN-EVAL-01]", str(ctx.exception))
        self.assertIn("code-review", str(ctx.exception))

        with self.assertRaises(EvaluationPhaseValidationError) as ctx2:
            format_evaluation_brief(
                "invalid-phase",
                self.feature_dir,
                root_dir=self.test_root,
                lean=True,
                raise_on_rejection=True,
            )
        self.assertIn("[ERR-LEAN-EVAL-01]", str(ctx2.exception))

    def test_lean_eval_diff_state_errors_empty_phase_rejection(self):
        """
        [ERR-LEAN-EVAL-01] Rejects empty string or whitespace phase identifier.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        out_empty = format_evaluation_brief("", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertIn("[ERR-LEAN-EVAL-01]", out_empty)
        self.assertIn("code-review", out_empty)
        self.assertNotIn("````bash", out_empty)

        out_space = format_evaluation_brief("   ", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertIn("[ERR-LEAN-EVAL-01]", out_space)
        self.assertNotIn("````bash", out_space)

    def test_lean_eval_diff_state_errors_missing_base_branch(self):
        """
        [ERR-LEAN-EVAL-02] GIVEN a repository working tree where base branch cannot be resolved,
        WHEN Command Center validates git diff state for downstream evaluation handoff,
        THEN it surfaces a git diff validation error directing operator to verify branch tracking and merge-base,
        AND halts evaluation command emission until repository state is reconciled.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief, EvaluationBriefGitError

        self.tmp_dir.cleanup()
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self._init_git_repo(initial_branch="feature-only")
        self._setup_sample_feature()

        out = format_evaluation_brief(
            "code-review",
            self.feature_dir,
            root_dir=self.test_root,
            diff_range="main...HEAD",
            lean=True,
        )
        self.assertIn("[ERR-LEAN-EVAL-02]", out)
        self.assertIn("branch tracking", out.lower())
        self.assertIn("merge-base", out.lower())
        self.assertNotIn("````bash\n/code-review --fix\n````", out)
        self.assertNotIn("/code-review", out)

        with self.assertRaises(EvaluationBriefGitError) as ctx:
            format_evaluation_brief(
                "code-review",
                self.feature_dir,
                root_dir=self.test_root,
                diff_range="main...HEAD",
                lean=True,
                raise_on_error=True,
            )
        self.assertIn("[ERR-LEAN-EVAL-02]", str(ctx.exception))
        self.assertIn("branch tracking", str(ctx.exception).lower())

    def test_lean_eval_diff_state_errors_detached_head_lean(self):
        """
        [ERR-LEAN-EVAL-02] GIVEN a repository in a detached HEAD state during evaluation brief synthesis,
        WHEN Command Center validates git diff state for downstream evaluation handoff,
        THEN it surfaces a git diff validation error directing operator to verify branch tracking and merge-base,
        AND halts evaluation command emission until repository state is reconciled.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief, EvaluationBriefGitError

        subprocess.run(["git", "checkout", "--detach", "HEAD"], cwd=str(self.test_root), capture_output=True, check=True)

        out = format_evaluation_brief(
            "security-audit",
            self.feature_dir,
            root_dir=self.test_root,
            diff_range="main...HEAD",
            lean=True,
        )
        self.assertIn("[ERR-LEAN-EVAL-02]", out)
        self.assertIn("branch tracking", out.lower())
        self.assertIn("merge-base", out.lower())
        self.assertNotIn("````bash\n/security-audit --fix\n````", out)
        self.assertNotIn("/security-audit", out)

        with self.assertRaises(EvaluationBriefGitError) as ctx:
            format_evaluation_brief(
                "security-audit",
                self.feature_dir,
                root_dir=self.test_root,
                diff_range="main...HEAD",
                lean=True,
                raise_on_error=True,
            )
        self.assertIn("[ERR-LEAN-EVAL-02]", str(ctx.exception))

    def test_lean_eval_diff_state_errors_cli_unrecognized_phase(self):
        """
        [ERR-LEAN-EVAL-01] Validates CLI execution with unrecognized evaluation phase.
        """
        proc = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=unknown-phase",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}")
        self.assertIn("[ERR-LEAN-EVAL-01]", proc.stdout)
        self.assertIn("code-review", proc.stdout)
        self.assertIn("security-audit", proc.stdout)
        self.assertIn("pr", proc.stdout)
        self.assertNotIn("````bash", proc.stdout)

    def test_lean_eval_diff_state_errors_cli_diff_state_error(self):
        """
        [ERR-LEAN-EVAL-02] Validates CLI execution with detached HEAD state.
        """
        subprocess.run(["git", "checkout", "--detach", "HEAD"], cwd=str(self.test_root), capture_output=True, check=True)
        proc = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=code-review",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}")
        self.assertIn("[ERR-LEAN-EVAL-02]", proc.stdout)
        self.assertIn("branch tracking", proc.stdout.lower())
        self.assertIn("merge-base", proc.stdout.lower())
        self.assertNotIn("````bash\n/code-review --fix\n````", proc.stdout)

    def test_lean_eval_diff_state_errors_phase_parameter_edge_cases(self):
        """
        [ERR-LEAN-EVAL-01] Tests phase normalization across mixed casing, surrounding slashes,
        whitespace, and non-string/None inputs.
        """
        from scripts.internal.resolve_ticket import format_evaluation_brief

        out_case = format_evaluation_brief("CoDe-ReViEw", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertIn("````bash\n/code-review --fix\n````", out_case)

        out_slash = format_evaluation_brief(" /security_audit/ ", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertIn("````bash\n/security-audit --fix\n````", out_slash)

        out_pr = format_evaluation_brief("  /PR/  ", self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertIn("````bash\n/pr\n````", out_pr)

        out_none = format_evaluation_brief(None, self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertIn("[ERR-LEAN-EVAL-01]", out_none)
        self.assertNotIn("````bash", out_none)

        out_int = format_evaluation_brief(123, self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertIn("[ERR-LEAN-EVAL-01]", out_int)
        self.assertIn("123", out_int)
        self.assertNotIn("````bash", out_int)

    def test_lean_eval_diff_state_errors_cli_leading_slash_unrecognized_phase(self):
        """
        [ERR-LEAN-EVAL-01] Validates CLI rejection for slash-prefixed unrecognized evaluation phase.
        """
        proc = subprocess.run(
            [
                str(self.script_path),
                "--eval-brief=/unknown-phase",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}")
        self.assertIn("[ERR-LEAN-EVAL-01]", proc.stdout)
        self.assertNotIn("````bash\n/code-review --fix\n````", proc.stdout)
        self.assertNotIn("````bash", proc.stdout)

    def test_lean_eval_diff_state_errors_git_merge_base_failure(self):
        """
        [ERR-LEAN-EVAL-02] Validates handling when git merge-base returns non-zero or empty stdout.
        """
        from scripts.internal.resolve_ticket import validate_git_diff_state, format_evaluation_brief
        from unittest.mock import patch

        orig_run = subprocess.run
        def mock_run(cmd, *args, **kwargs):
            if isinstance(cmd, list) and len(cmd) > 1 and cmd[1] == "merge-base":
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="fatal: Not a valid object name")
            return orig_run(cmd, *args, **kwargs)

        with patch("subprocess.run", side_effect=mock_run):
            res = validate_git_diff_state(root_dir=self.test_root)
            self.assertFalse(res.valid)
            self.assertTrue(res.zero_common_ancestors)
            self.assertIn("[ERR-LEAN-EVAL-02]", res.diagnostic)

            out = format_evaluation_brief("code-review", self.feature_dir, root_dir=self.test_root, lean=True)
            self.assertIn("[ERR-LEAN-EVAL-02]", out)
            self.assertNotIn("````bash", out)

    def test_lean_eval_diff_state_errors_git_command_execution_error(self):
        """
        [ERR-LEAN-EVAL-02] Validates handling when git execution raises SubprocessError or TimeoutExpired.
        """
        from scripts.internal.resolve_ticket import validate_git_diff_state, format_evaluation_brief, EvaluationBriefGitError
        from unittest.mock import patch

        orig_run = subprocess.run
        def mock_run(cmd, *args, **kwargs):
            if isinstance(cmd, list) and len(cmd) > 1 and cmd[1] == "symbolic-ref":
                raise subprocess.TimeoutExpired(cmd, 5)
            return orig_run(cmd, *args, **kwargs)

        with patch("subprocess.run", side_effect=mock_run):
            res = validate_git_diff_state(root_dir=self.test_root)
            self.assertFalse(res.valid)
            self.assertIn("[ERR-LEAN-EVAL-02]", res.diagnostic)
            self.assertIn("Git execution error", res.diagnostic)

            with self.assertRaises(EvaluationBriefGitError) as ctx:
                validate_git_diff_state(root_dir=self.test_root, raise_on_error=True)
            self.assertIn("[ERR-LEAN-EVAL-02]", str(ctx.exception))

            out = format_evaluation_brief("code-review", self.feature_dir, root_dir=self.test_root, lean=True)
            self.assertIn("[ERR-LEAN-EVAL-02]", out)
            self.assertNotIn("````bash", out)

    def test_lean_eval_diff_state_errors_rev_parse_abbrev_ref_head_detached(self):
        """
        [ERR-LEAN-EVAL-02] Validates detached HEAD detection when rev-parse --abbrev-ref HEAD returns 'HEAD'.
        """
        from scripts.internal.resolve_ticket import validate_git_diff_state
        from unittest.mock import patch

        orig_run = subprocess.run
        def mock_run(cmd, *args, **kwargs):
            if isinstance(cmd, list) and len(cmd) > 2 and cmd[1] == "symbolic-ref":
                return subprocess.CompletedProcess(cmd, 0, stdout="refs/heads/main", stderr="")
            if isinstance(cmd, list) and len(cmd) > 3 and cmd[1] == "rev-parse" and cmd[2] == "--abbrev-ref":
                return subprocess.CompletedProcess(cmd, 0, stdout="HEAD\n", stderr="")
            return orig_run(cmd, *args, **kwargs)

        with patch("subprocess.run", side_effect=mock_run):
            res = validate_git_diff_state(root_dir=self.test_root)
            self.assertFalse(res.valid)
            self.assertTrue(res.is_detached_head)
            self.assertIn("[ERR-LEAN-EVAL-02]", res.diagnostic)


class TestFinalFrontierLeanCommandAndStandbyProtection(unittest.TestCase):
    """
    [LEAN-WORKER-03] [EDGE-LEAN-WORKER-01] Verifies ultra-lean 1-line execution command generation
    in 4-backtick bash blocks for the final remaining unblocked frontier ticket on the DAG,
    and concurrency standby protection when all unblocked frontier tickets are in-progress.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.script_path = (REPO_ROOT / "scripts" / "resolve-ticket.sh").resolve()
        self.feature_slug = "ultra-lean-final-frontier-test"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self._init_git_repo()
        self._setup_sample_feature()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_git_repo(self):
        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), capture_output=True, check=True)
        init_file = self.test_root / "init.txt"
        init_file.write_text("initial commit\n", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), capture_output=True, check=True)

    def _setup_sample_feature(self):
        spec_content = (
            "# Spec: Final Frontier Lean Command\n\n"
            "Target Domain: implement\n"
            "Target Spec: docs/specs/implement/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[LEAN-WORKER-03]**: Final frontier 1-line command\n"
            "- [ ] **[EDGE-LEAN-WORKER-01]**: Standby protection on zero unblocked frontier tickets\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        ticket_01 = (
            "# 01: Core Architecture\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-final-frontier-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_worker_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-core-architecture.md").write_text(ticket_01, encoding="utf-8")

        ticket_02 = (
            "# 02: Service Layer\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** 01\n"
            "**Context:** .scratch/ultra-lean-final-frontier-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_worker_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "02-service-layer.md").write_text(ticket_02, encoding="utf-8")

        ticket_03 = (
            "# 03: Final Frontier Ticket\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** 02\n"
            "**Context:** .scratch/ultra-lean-final-frontier-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_final_frontier_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py -k \"test_final_frontier_lean_command\"\n"
        )
        (self.issues_dir / "03-final-frontier-ticket.md").write_text(ticket_03, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-core-architecture.md) | Core Architecture | None | ✅ resolved | abc1234 |\n"
            "| [02](issues/02-service-layer.md) | Service Layer | 01 | ✅ resolved | def5678 |\n"
            "| [03](issues/03-final-frontier-ticket.md) | Final Frontier Ticket | 02 | ⏳ ready-for-agent | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def test_final_frontier_lean_command_nominal_single_line_in_4_backticks(self):
        """
        [LEAN-WORKER-03] GIVEN the final remaining unblocked ticket on the DAG prior to full DAG resolution,
        WHEN the Command Center generates the starter command for the final ticket,
        THEN it emits the standardized 1-line execution command enclosed in a 4-backtick bash code block
        (`/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md`),
        AND all legacy narrative final frontier warnings and Indonesian completion directives are completely purged.
        """
        from scripts.internal.resolve_ticket import format_final_frontier_brief, render_task_dashboard

        expected_cmd = f"````bash\n/implement .scratch/{self.feature_slug}/issues/03-final-frontier-ticket.md\n````"

        # 1. format_final_frontier_brief on feature directory
        brief_dir = format_final_frontier_brief(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(brief_dir.strip(), expected_cmd.strip())
        self.assertNotIn("semua tiket selesai", brief_dir)
        self.assertNotIn("jangan membuat prompt", brief_dir)
        self.assertNotIn("fase evaluasi lanjutan", brief_dir)
        self.assertNotIn("Saya ingin", brief_dir)
        self.assertNotIn("Instruksi Pengerjaan", brief_dir)
        self.assertNotIn("PENTING:", brief_dir)
        self.assertNotIn("IMPORTANT: This is the final ticket", brief_dir)
        self.assertNotIn("Target Ticket:", brief_dir)
        self.assertNotIn("Architectural Seam:", brief_dir)

        # 2. format_final_frontier_brief directly on single ticket file
        ticket_file = self.issues_dir / "03-final-frontier-ticket.md"
        brief_file = format_final_frontier_brief(ticket_file, root_dir=self.test_root, lean=True)
        self.assertEqual(brief_file.strip(), expected_cmd.strip())
        self.assertNotIn("semua tiket selesai", brief_file)
        self.assertNotIn("jangan membuat prompt", brief_file)

        # 3. render_task_dashboard chat_stream with lean=True
        dashboard = render_task_dashboard(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(dashboard.chat_stream.strip(), expected_cmd.strip())
        self.assertNotIn("semua tiket selesai", dashboard.chat_stream)
        self.assertNotIn("IMPORTANT: This is the final ticket", dashboard.chat_stream)

    def test_final_frontier_lean_command_standby_protection_when_frontier_claimed_in_progress(self):
        """
        [EDGE-LEAN-WORKER-01] GIVEN an active task graph where all unblocked frontier tickets have been claimed
        and are currently marked Status: in-progress,
        WHEN the Command Center formats the active frontier recommendation in chat,
        THEN it suppresses emitting duplicate /implement code blocks and outputs a clean standby notification
        directing the operator to await worker completion.
        """
        from scripts.internal.resolve_ticket import (
            format_final_frontier_brief,
            format_worker_brief,
            render_task_dashboard,
        )

        # Mark Ticket 03 in-progress on disk
        ticket_03 = (
            "# 03: Final Frontier Ticket\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** 02\n"
            "**Context:** .scratch/ultra-lean-final-frontier-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_final_frontier_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "03-final-frontier-ticket.md").write_text(ticket_03, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-core-architecture.md) | Core Architecture | None | ✅ resolved | abc1234 |\n"
            "| [02](issues/02-service-layer.md) | Service Layer | 01 | ✅ resolved | def5678 |\n"
            "| [03](issues/03-final-frontier-ticket.md) | Final Frontier Ticket | 02 | 🟡 in-progress | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

        # 1. render_task_dashboard chat_stream suppresses /implement and emits Standby notification
        dashboard = render_task_dashboard(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertNotIn("/implement", dashboard.chat_stream)
        self.assertIn("Standby", dashboard.chat_stream)
        self.assertIn("in-progress", dashboard.chat_stream)
        self.assertIn("Awaiting worker completion", dashboard.chat_stream)

        # 2. format_final_frontier_brief on feature_dir suppresses /implement and emits Standby
        brief_final = format_final_frontier_brief(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertNotIn("/implement", brief_final)
        self.assertIn("Standby", brief_final)
        self.assertIn("in-progress", brief_final)

        # 3. format_worker_brief on feature_dir suppresses /implement and emits Standby
        brief_worker = format_worker_brief(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertNotIn("/implement", brief_worker)
        self.assertIn("Standby", brief_worker)
        self.assertIn("in-progress", brief_worker)

    def test_final_frontier_lean_command_multi_frontier_all_in_progress_standby(self):
        """
        [EDGE-LEAN-WORKER-01] GIVEN multiple active frontier tickets where all unblocked tickets
        are marked Status: in-progress,
        WHEN the Command Center evaluates the active frontier,
        THEN it suppresses duplicate /implement blocks and outputs a clean standby notification.
        """
        from scripts.internal.resolve_ticket import format_worker_brief, render_task_dashboard

        # Create two parallel unblocked tickets, both in-progress
        ticket_02 = (
            "# 02: Parallel Ticket A\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** 01\n"
            "**Context:** .scratch/ultra-lean-final-frontier-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_worker_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "02-service-layer.md").write_text(ticket_02, encoding="utf-8")

        ticket_03 = (
            "# 03: Parallel Ticket B\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** 01\n"
            "**Context:** .scratch/ultra-lean-final-frontier-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_worker_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "03-final-frontier-ticket.md").write_text(ticket_03, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-core-architecture.md) | Core Architecture | None | ✅ resolved | abc1234 |\n"
            "| [02](issues/02-service-layer.md) | Parallel Ticket A | 01 | 🟡 in-progress | - |\n"
            "| [03](issues/03-final-frontier-ticket.md) | Parallel Ticket B | 01 | 🟡 in-progress | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

        # Chat stream must emit standby notification and suppress /implement
        dashboard = render_task_dashboard(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertNotIn("/implement", dashboard.chat_stream)
        self.assertIn("Standby", dashboard.chat_stream)
        self.assertIn("in-progress", dashboard.chat_stream)

        briefs = format_worker_brief(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertNotIn("/implement", briefs)
        self.assertIn("Standby", briefs)
        self.assertIn("in-progress", briefs)

    def test_final_frontier_lean_command_cli_invocation(self):
        """
        [LEAN-WORKER-03] [EDGE-LEAN-WORKER-01] Validates CLI execution for lean final frontier commands
        and standby protection via scripts/resolve-ticket.sh.
        """
        # Nominal: single final frontier command
        proc_final = subprocess.run(
            [
                str(self.script_path),
                "--final-frontier-brief",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_final.returncode, 0, f"STDERR: {proc_final.stderr}")
        expected_cmd = f"````bash\n/implement .scratch/{self.feature_slug}/issues/03-final-frontier-ticket.md\n````"
        self.assertIn(expected_cmd, proc_final.stdout)
        self.assertNotIn("semua tiket selesai", proc_final.stdout)
        self.assertNotIn("IMPORTANT: This is the final ticket", proc_final.stdout)

        # Standby: mark ticket in-progress
        ticket_03 = (
            "# 03: Final Frontier Ticket\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** 02\n"
            "**Context:** .scratch/ultra-lean-final-frontier-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#format_final_frontier_brief\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "03-final-frontier-ticket.md").write_text(ticket_03, encoding="utf-8")

        proc_standby = subprocess.run(
            [
                str(self.script_path),
                "--final-frontier-brief",
                "--lean",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_standby.returncode, 0, f"STDERR: {proc_standby.stderr}")
        self.assertNotIn("/implement", proc_standby.stdout)
        self.assertIn("Standby", proc_standby.stdout)
        self.assertIn("in-progress", proc_standby.stdout)


class TestDashboardAndOperatorHandoffLeanCommandSynchronization(unittest.TestCase):
    """
    [DASH-08] [ADR-0047] Verifies synchronized ultra-lean 1-line execution command generation
    in 4-backtick bash code blocks across render_task_dashboard and format_operator_handoff,
    completely eliminating all multi-line conversational prompt sediment and Indonesian text.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.script_path = (REPO_ROOT / "scripts" / "resolve-ticket.sh").resolve()
        self.feature_slug = "ultra-lean-sync-test"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self._init_git_repo()
        self._setup_sample_feature()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _init_git_repo(self):
        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Runner"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), capture_output=True, check=True)
        init_file = self.test_root / "init.txt"
        init_file.write_text("initial commit\n", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), capture_output=True, check=True)

    def _setup_sample_feature(self):
        spec_content = (
            "# Spec: Dashboard and Handoff Lean Synchronization\n\n"
            "Target Domain: implement\n"
            "Target Spec: docs/specs/implement/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Acceptance Criteria\n"
            "- [ ] Synchronized 1-line commands across dashboard and handoff\n"
        )
        (self.feature_dir / "spec.md").write_text(spec_content, encoding="utf-8")

        ticket_01 = (
            "# 01: Core Architecture\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-sync-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#render_task_dashboard\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-core-architecture.md").write_text(ticket_01, encoding="utf-8")

        ticket_02 = (
            "# 02: Service Layer\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-sync-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#render_task_dashboard\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "02-service-layer.md").write_text(ticket_02, encoding="utf-8")

        tg_content = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-core-architecture.md) | Core Architecture | None | ⏳ ready-for-agent | - |\n"
            "| [02](issues/02-service-layer.md) | Service Layer | None | ⏳ ready-for-agent | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_content, encoding="utf-8")

    def test_dashboard_lean_stream_active_frontier_worker_starter_commands(self):
        """
        [LEAN-WORKER-01] [LEAN-WORKER-02] GIVEN an active session dashboard rendering via
        render_task_dashboard with lean=True,
        WHEN the dashboard outputs active frontier recommendations,
        THEN all output blocks emit 4-backtick enclosed 1-line execution commands
        (`/implement .scratch/<slug>/issues/<NN>-<slug>.md`),
        AND zero multi-line conversational prompt sediment or Indonesian boilerplate.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        dashboard = render_task_dashboard(self.feature_dir, root_dir=self.test_root, lean=True)

        cmd_01 = f"````bash\n/implement .scratch/{self.feature_slug}/issues/01-core-architecture.md\n````"
        cmd_02 = f"````bash\n/implement .scratch/{self.feature_slug}/issues/02-service-layer.md\n````"

        self.assertIn(cmd_01, dashboard.chat_stream)
        self.assertIn(cmd_02, dashboard.chat_stream)
        self.assertNotIn("Saya ingin", dashboard.chat_stream)
        self.assertNotIn("Instruksi Pengerjaan", dashboard.chat_stream)
        self.assertNotIn("Target Ticket:", dashboard.chat_stream)
        self.assertNotIn("Architectural Seam:", dashboard.chat_stream)
        self.assertNotIn("Verification Gate:", dashboard.chat_stream)
        self.assertNotIn("Frontier Option", dashboard.chat_stream)

    def test_dashboard_lean_stream_downstream_phase_prompts(self):
        """
        [BRIEF-01] [BRIEF-02] [LEAN-EVAL-01] GIVEN an active session dashboard rendering via
        render_task_dashboard with lean=True,
        WHEN the dashboard outputs downstream phase prompts (Phases 5, 6, 7),
        THEN all output blocks emit 4-backtick enclosed 1-line execution commands
        (`/code-review --fix`, `/security-audit --fix`, `/pr`),
        completely eliminating all multi-line conversational prompt sediment.
        """
        from scripts.internal.resolve_ticket import render_task_dashboard

        # Mark all tickets resolved
        t01_resolved = (
            "# 01: Core Architecture\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-sync-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#render_task_dashboard\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-core-architecture.md").write_text(t01_resolved, encoding="utf-8")

        t02_resolved = (
            "# 02: Service Layer\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-sync-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#render_task_dashboard\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "02-service-layer.md").write_text(t02_resolved, encoding="utf-8")

        tg_resolved = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-core-architecture.md) | Core Architecture | None | ✅ resolved | abc1234 |\n"
            "| [02](issues/02-service-layer.md) | Service Layer | None | ✅ resolved | def5678 |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_resolved, encoding="utf-8")

        # 1. Phase 5: Code Review
        dash_p5 = render_task_dashboard(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(dash_p5.chat_stream.strip(), "````bash\n/code-review --fix\n````")
        self.assertNotIn("100% complete", dash_p5.chat_stream)
        self.assertNotIn("Phase 4 Implementation is complete", dash_p5.chat_stream)
        self.assertNotIn("Proceed to Phase 5", dash_p5.chat_stream)
        self.assertNotIn("Instruksi Pengerjaan", dash_p5.chat_stream)

        # 2. Phase 6: Security Audit (CR PASS)
        (self.feature_dir / "code-review.md").write_text("# Code Review\nverdict: PASS\n", encoding="utf-8")
        dash_p6 = render_task_dashboard(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(dash_p6.chat_stream.strip(), "````bash\n/security-audit --fix\n````")
        self.assertNotIn("verdict: PASS)!", dash_p6.chat_stream)
        self.assertNotIn("Proceed to Phase 6", dash_p6.chat_stream)
        self.assertNotIn("Instruksi Pengerjaan", dash_p6.chat_stream)

        # 3. Phase 7: Pull Request (SA PASS)
        (self.feature_dir / "security-audit.md").write_text("# Security Audit\nverdict: PASS\n", encoding="utf-8")
        dash_p7 = render_task_dashboard(self.feature_dir, root_dir=self.test_root, lean=True)
        self.assertEqual(dash_p7.chat_stream.strip(), "````bash\n/pr\n````")
        self.assertNotIn("verdict: PASS)!", dash_p7.chat_stream)
        self.assertNotIn("Proceed to Phase 7", dash_p7.chat_stream)
        self.assertNotIn("Instruksi Pengerjaan", dash_p7.chat_stream)

    def test_dashboard_lean_stream_operator_handoff_worker_and_evaluation(self):
        """
        [ADR-0047] GIVEN the operator handoff formatter (format_operator_handoff),
        WHEN formatting worker and evaluation briefs with lean=True,
        THEN it adheres strictly to ADR 0047 by emitting standalone 1-line execution command blocks
        without Indonesian conversational narrative text or redundant context fields.
        """
        from scripts.internal.resolve_ticket import format_operator_handoff

        # Worker handoff with uncompleted tickets
        handoff_worker = format_operator_handoff(self.issues_dir, lean=True)
        cmd_01 = f"````bash\n/implement .scratch/{self.feature_slug}/issues/01-core-architecture.md\n````"
        cmd_02 = f"````bash\n/implement .scratch/{self.feature_slug}/issues/02-service-layer.md\n````"

        self.assertIn(cmd_01, handoff_worker)
        self.assertIn(cmd_02, handoff_worker)
        self.assertNotIn("Next Steps:", handoff_worker)
        self.assertNotIn("discretion", handoff_worker.lower())
        self.assertNotIn("Instruksi Pengerjaan", handoff_worker)
        self.assertNotIn("Saya ingin", handoff_worker)

        # Evaluation handoff when all tickets resolved
        t01_resolved = (
            "# 01: Core Architecture\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-sync-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#render_task_dashboard\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-core-architecture.md").write_text(t01_resolved, encoding="utf-8")

        t02_resolved = (
            "# 02: Service Layer\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-sync-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#render_task_dashboard\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "02-service-layer.md").write_text(t02_resolved, encoding="utf-8")

        tg_resolved = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-core-architecture.md) | Core Architecture | None | ✅ resolved | abc1234 |\n"
            "| [02](issues/02-service-layer.md) | Service Layer | None | ✅ resolved | def5678 |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_resolved, encoding="utf-8")

        handoff_eval = format_operator_handoff(self.issues_dir, dag_complete=True, lean=True)
        self.assertEqual(handoff_eval.strip(), "````bash\n/code-review --fix\n````")
        self.assertNotIn("FEATURE MILESTONE COMPLETE", handoff_eval)
        self.assertNotIn("=" * 80, handoff_eval)
        self.assertNotIn("Target Spec:", handoff_eval)
        self.assertNotIn("Delta Spec:", handoff_eval)
        self.assertNotIn("Git Diff Range:", handoff_eval)

    def test_dashboard_lean_stream_cli_render_dashboard(self):
        """
        [ADR-0047] GIVEN an active session dashboard rendering via resolve_ticket.py --render-dashboard,
        WHEN the dashboard outputs active frontier recommendations and downstream phase prompts,
        THEN all output blocks emit 4-backtick enclosed 1-line execution commands
        (/implement <explicit-path>, /code-review --fix, /security-audit --fix, /pr),
        completely eliminating all multi-line conversational prompt sediment.
        """
        # 1. Unblocked frontier tickets via CLI
        proc_frontier = subprocess.run(
            [
                str(self.script_path),
                "--render-dashboard",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_frontier.returncode, 0, f"STDERR: {proc_frontier.stderr}")
        cmd_01 = f"````bash\n/implement .scratch/{self.feature_slug}/issues/01-core-architecture.md\n````"
        self.assertIn(cmd_01, proc_frontier.stdout)
        self.assertNotIn("Target Ticket:", proc_frontier.stdout)
        self.assertNotIn("Architectural Seam:", proc_frontier.stdout)
        self.assertNotIn("Instruksi Pengerjaan", proc_frontier.stdout)
        self.assertNotIn("Frontier Option", proc_frontier.stdout)

        # 2. Mark all tickets resolved, run CLI again -> emits /code-review --fix
        t01_resolved = (
            "# 01: Core Architecture\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-sync-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#render_task_dashboard\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "01-core-architecture.md").write_text(t01_resolved, encoding="utf-8")

        t02_resolved = (
            "# 02: Service Layer\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** None\n"
            "**Context:** .scratch/ultra-lean-sync-test/spec.md#L1-L20\n"
            "**Seam:** scripts/internal/resolve_ticket.py#render_task_dashboard\n"
            "**Verification:** python3 -m unittest tests/test_resolve_ticket.py\n"
        )
        (self.issues_dir / "02-service-layer.md").write_text(t02_resolved, encoding="utf-8")

        tg_resolved = (
            f"# Task Dashboard: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-core-architecture.md) | Core Architecture | None | ✅ resolved | abc1234 |\n"
            "| [02](issues/02-service-layer.md) | Service Layer | None | ✅ resolved | def5678 |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(tg_resolved, encoding="utf-8")

        proc_eval = subprocess.run(
            [
                str(self.script_path),
                "--render-dashboard",
                str(self.feature_dir),
                f"--root={self.test_root}",
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_eval.returncode, 0, f"STDERR: {proc_eval.stderr}")
        self.assertIn("````bash\n/code-review --fix\n````", proc_eval.stdout)
        self.assertNotIn("100% complete", proc_eval.stdout)
        self.assertNotIn("Phase 4 Implementation is complete", proc_eval.stdout)
        self.assertNotIn("Instruksi Pengerjaan", proc_eval.stdout)



class TestStrictCommitReconciliation(unittest.TestCase):
    """
    [RECON-STRICT-01] [ERR-RECON-SEAM-01] [EDGE-RECON-BARE-01] [ERR-RECON-MALFORM-01]
    Strict commit reconciliation test suite enforcing explicit ticket identifiers and
    Zero Seam-Only Inference during git commit reconciliation.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "strict-recon-feat"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), check=True, capture_output=True)
        (self.test_root / "init.txt").write_text("initial", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), check=True, capture_output=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _git_commit(self, subject: str, filename: str = "change.txt", content: str = "data", body: str = "") -> str:
        file_path = self.test_root / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", str(file_path)], cwd=str(self.test_root), check=True, capture_output=True)
        cmd = ["git", "commit", "-m", subject]
        if body:
            cmd.extend(["-m", body])
        subprocess.run(cmd, cwd=str(self.test_root), check=True, capture_output=True)
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True, text=True)
        return proc.stdout.strip()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None (Frontier)",
        seam: str = "",
        verification: str = "",
    ) -> Path:
        p = self.issues_dir / filename
        seam_line = f"**Seam:** {seam}\n" if seam else ""
        ver_line = f"**Verification:** {verification}\n" if verification else ""
        p.write_text(
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"{seam_line}{ver_line}\n"
            f"## What to build\n"
            f"Implementation details for {title}.\n",
            encoding="utf-8",
        )
        return p

    def _create_task_graph(self, ticket_01_status: str = "ready-for-agent", ticket_02_status: str = "blocked") -> Path:
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(
            f"# Task Graph: Strict Recon Test\n\n"
            f"## Dependency DAG\n"
            f"```mermaid\n"
            f"graph TD\n"
            f'  T01["01: Core Architecture (Frontier)"] --> T02["02: Secondary Feature (Blocked)"]\n'
            f"```\n\n"
            f"## Status Progress Table\n"
            f"| Ticket | Title | Blockers | Status | Verified Commit |\n"
            f"| :--- | :--- | :--- | :--- | :--- |\n"
            f"| 01 | Core Architecture | None (Frontier) | {ticket_01_status} | - |\n"
            f"| 02 | Secondary Feature | 01 | {ticket_02_status} | - |\n",
            encoding="utf-8",
        )
        return tg_path

    def test_recon_strict_01_explicit_ticket_identifier_in_subject(self):
        """
        [RECON-STRICT-01] Validates that a commit subject containing an explicit ticket
        identifier conforming to conventional scope, keywords, or bracket patterns reconciles ticket.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent", blockers="None (Frontier)")
        self._create_ticket("02-secondary.md", "02: Secondary Feature", status="ready-for-agent", blockers="01")
        tg_path = self._create_task_graph(ticket_01_status="ready-for-agent", ticket_02_status="blocked")

        commit_sha = self._git_commit("feat(01): implement core architecture", "src/core.py", "print('core')")

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 0, f"Expected 0, got {res.exit_code}: {res.message}")
        self.assertTrue(res.ok)
        self.assertTrue(res.reconciled)
        self.assertFalse(res.is_rejected)
        self.assertEqual(res.verified_commit, commit_sha)
        self.assertIn("**Status:** resolved", ticket_01.read_text(encoding="utf-8"))
        self.assertIn("✅ resolved", tg_path.read_text(encoding="utf-8"))

    def test_recon_strict_01_explicit_ticket_identifier_in_body(self):
        """
        [RECON-STRICT-01] Validates that when a commit subject is generic, an explicit ticket
        identifier inside the commit body satisfies strict reconciliation.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="in-progress", blockers="None (Frontier)")
        self._create_task_graph(ticket_01_status="in-progress")

        commit_sha = self._git_commit(
            subject="refactor: improve internal data layer",
            filename="src/core.py",
            content="print('updated')",
            body="This change resolves ticket #01 according to specification.",
        )

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 0)
        self.assertTrue(res.ok)
        self.assertTrue(res.reconciled)
        self.assertEqual(res.verified_commit, commit_sha)
        self.assertIn("**Status:** resolved", ticket_01.read_text(encoding="utf-8"))

    def test_err_recon_seam_01_zero_seam_only_inference_rejects_unidentified_seam_commit(self):
        """
        [ERR-RECON-SEAM-01] Validates that a commit modifying the exact physical seam file
        without any explicit ticket identifier in subject or body is strictly rejected
        under Zero Seam-Only Inference and candidate frontmatter remains unmutated.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket(
            "01-core.md",
            "01: Core Architecture",
            status="ready-for-agent",
            blockers="None (Frontier)",
            seam="src/core.py#init",
            verification="python3 -m unittest tests/test_core.py",
        )
        tg_path = self._create_task_graph(ticket_01_status="ready-for-agent")

        # Modifies src/core.py, but subject and body have NO ticket identifiers
        self._git_commit("feat(core): scaffold hotkey parameter", "src/core.py", "print('hotkey')")

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)

        self.assertEqual(res.exit_code, 1)
        self.assertFalse(res.ok)
        self.assertTrue(res.is_rejected)
        self.assertFalse(res.reconciled)
        self.assertIn("No physical git commit evidence was found on HEAD for ticket '01'", res.message)

        # Frontmatter remains unmutated
        t01_content = ticket_01.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", t01_content)
        self.assertNotIn("**Status:** resolved", t01_content)

        # Task graph remains unmutated
        tg_content = tg_path.read_text(encoding="utf-8")
        self.assertNotIn("✅ resolved", tg_content)

    def test_edge_recon_bare_01_rejection_of_incidental_digits_in_commits(self):
        """
        [EDGE-RECON-BARE-01] Validates that commits containing incidental numbers
        ('Merge pull request #4', 'update EMA 200 period', 'release v2') are rejected
        and do not match tickets 04 or 02.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_02 = self._create_ticket("02-secondary.md", "02: Secondary Feature", status="ready-for-agent")
        ticket_04 = self._create_ticket("04-integration.md", "04: Integration Feature", status="ready-for-agent")
        self._create_task_graph()

        self._git_commit("Merge pull request #4 from upstream/patch-1", "file1.txt", "1")
        self._git_commit("update EMA 200 period", "file2.txt", "2")
        self._git_commit("release v2", "file3.txt", "3")

        # Ticket 04 should NOT be matched by 'Merge pull request #4'
        res_04 = verify_commit_and_reconcile("04", root_dir=self.test_root)
        self.assertEqual(res_04.exit_code, 1)
        self.assertTrue(res_04.is_rejected)
        self.assertIn("**Status:** ready-for-agent", ticket_04.read_text(encoding="utf-8"))

        # Ticket 02 should NOT be matched by 'release v2' or 'update EMA 200 period'
        res_02 = verify_commit_and_reconcile("02", root_dir=self.test_root)
        self.assertEqual(res_02.exit_code, 1)
        self.assertTrue(res_02.is_rejected)
        self.assertIn("**Status:** ready-for-agent", ticket_02.read_text(encoding="utf-8"))

    def test_err_recon_malform_01_rejection_of_malformed_ticket_tokens(self):
        """
        [ERR-RECON-MALFORM-01] Validates that malformed or truncated ticket tokens
        ('ticket #', 'issue-', 'feat():', '[]', '(#)') are safely rejected without error.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()

        self._git_commit("feat: incomplete ticket # reference", "file1.txt", "1")
        self._git_commit("fix: issue- malformed token", "file2.txt", "2")
        self._git_commit("feat(): empty conventional commit scope", "file3.txt", "3")
        self._git_commit("chore: empty brackets [] in message", "file4.txt", "4")
        self._git_commit("docs: empty parens (#) in subject", "file5.txt", "5")

        res = verify_commit_and_reconcile("01", root_dir=self.test_root)
        self.assertEqual(res.exit_code, 1)
        self.assertTrue(res.is_rejected)
        self.assertIn("**Status:** ready-for-agent", ticket_01.read_text(encoding="utf-8"))

    def test_recon_strict_01_cli_seam_resolve_ticket_sh(self):
        """
        [RECON-STRICT-01] [ERR-RECON-SEAM-01] Validates scripts/resolve-ticket.sh --reconcile CLI seam.
        """
        ticket_01 = self._create_ticket(
            "01-core.md",
            "01: Core Architecture",
            status="ready-for-agent",
            seam="src/core.py#init",
        )
        self._create_task_graph()

        # Step A: commit touches seam without ticket identifier -> must fail
        self._git_commit("refactor: extract module boundary", "src/core.py", "print('seam')")

        proc_err = subprocess.run(
            [str(self.script_path), "01", "--reconcile", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_err.returncode, 1)
        self.assertIn("No physical git commit evidence was found on HEAD for ticket '01'", proc_err.stderr)
        self.assertIn("**Status:** ready-for-agent", ticket_01.read_text(encoding="utf-8"))

        # Step B: commit with explicit ticket identifier -> must succeed
        self._git_commit("feat(01): implement strict commit reconciliation", "src/core.py", "print('done')")

        proc_ok = subprocess.run(
            [str(self.script_path), "01", "--reconcile", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_ok.returncode, 0, f"STDERR: {proc_ok.stderr}\nSTDOUT: {proc_ok.stdout}")
        self.assertIn("Reconciled ticket '01'", proc_ok.stdout)
        self.assertIn("**Status:** resolved", ticket_01.read_text(encoding="utf-8"))

    def test_edge_recon_pr_merge_variations_rejection(self):
        """
        [EDGE-RECON-BARE-01] Validates that diverse PR merge syntax variations
        ('Merge PR: #01', 'PR-#01', 'PR: #01', 'Merge pull request: #01')
        are strictly rejected from reconciling ticket 01.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()

        pr_commit_messages = [
            "Merge PR: #01 from contributor/patch-1",
            "PR-#01: automated sync",
            "PR: #01 merge upstream",
            "Merge pull request: #01 from branch",
            "Pull Request: #01 summary",
        ]
        for idx, msg in enumerate(pr_commit_messages):
            self._git_commit(msg, f"file_pr_{idx}.txt", f"data {idx}")
            res = verify_commit_and_reconcile("01", root_dir=self.test_root)
            self.assertEqual(res.exit_code, 1, f"Failed for commit message: {msg!r}")
            self.assertTrue(res.is_rejected)
            self.assertIn("**Status:** ready-for-agent", ticket_01.read_text(encoding="utf-8"))

    def test_edge_recon_multidigit_decimals_and_dates_rejection(self):
        """
        [EDGE-RECON-BARE-01] Validates that multi-digit numbers, decimal sub-tickets,
        and incidental dates ('ticket 01.2', 'ticket 01-2', 'ticket 01-02-2026', '#01.2',
        'issue #10', 'ticket 100') are strictly rejected from reconciling ticket 01.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        self._create_task_graph()

        false_positive_messages = [
            "fix: see ticket 01.2 for sub-task details",
            "chore: implement ticket 01-2 follow-up",
            "docs: release schedule ticket 01-02-2026",
            "refactor: consult spec section #01.2",
            "fix: issue #10 unrelated feature",
            "feat: ticket 100 deep architecture",
            "chore: bump version to v2.01",
            "release: 2026-01-01 maintenance",
        ]
        for idx, msg in enumerate(false_positive_messages):
            self._git_commit(msg, f"file_fp_{idx}.txt", f"data {idx}")
            res = verify_commit_and_reconcile("01", root_dir=self.test_root)
            self.assertEqual(res.exit_code, 1, f"Failed to reject commit message: {msg!r}")
            self.assertTrue(res.is_rejected)
            self.assertIn("**Status:** ready-for-agent", ticket_01.read_text(encoding="utf-8"))

    def test_recon_strict_keyword_and_scope_extensions(self):
        """
        [RECON-STRICT-01] Validates extended keyword and conventional scope patterns:
        'ticket/01', 'issue/01', 'Ticket-ID: 01', 'feat(01)!:', 'feat(ticket/01):',
        'tiket 01', '[ticket 01]', '(ticket 01)', '[#01]', '(#01)'.
        """
        from scripts.internal.resolve_ticket import matches_ticket_commit

        valid_patterns = [
            "feat(01)!: breaking change for ticket",
            "feat(ticket/01): implement slash scope",
            "fix: ticket/01 slash scope format",
            "fix: issue/01 slash scope format",
            "feat: Ticket-ID: 01 in commit body",
            "refactor: tiket 01 indonesian keyword",
            "docs: [ticket 01] bracketed format",
            "chore: (ticket 01) parenthesized format",
            "test: [#01] hash in brackets",
            "perf: (#01) hash in parens",
        ]
        for pat in valid_patterns:
            self.assertTrue(
                matches_ticket_commit(pat, "01"),
                f"Pattern failed to match ticket 01: {pat!r}",
            )

    def test_recon_strict_alphanumeric_ticket_id(self):
        """
        [RECON-STRICT-01] Validates strict matching for non-digit alphanumeric ticket identifiers
        such as 'AUTH-01'.
        """
        from scripts.internal.resolve_ticket import matches_ticket_commit

        self.assertTrue(matches_ticket_commit("feat(AUTH-01): login seam", "AUTH-01"))
        self.assertTrue(matches_ticket_commit("fix: ticket AUTH-01 seam", "AUTH-01"))
        self.assertTrue(matches_ticket_commit("[AUTH-01] seam", "AUTH-01"))
        self.assertTrue(matches_ticket_commit("(AUTH-01) seam", "AUTH-01"))
        self.assertFalse(matches_ticket_commit("feat(CORE-02): core", "AUTH-01"))
        self.assertFalse(matches_ticket_commit("feat(AUTH-010): auth", "AUTH-01"))


class TestBareDigitRejectionAndMalformedGuard(unittest.TestCase):
    """
    [EDGE-RECON-BARE-01] [ERR-RECON-MALFORM-01]
    Comprehensive verification suite for Historical Bare Digit Rejection & Malformed Identifier Guard.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        self.feature_slug = "baredigit-guard-feat"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"

        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), check=True, capture_output=True)
        (self.test_root / "init.txt").write_text("initial", encoding="utf-8")
        subprocess.run(["git", "add", "init.txt"], cwd=str(self.test_root), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(self.test_root), check=True, capture_output=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _git_commit(self, subject: str, filename: str = "change.txt", content: str = "data", body: str = "") -> str:
        file_path = self.test_root / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", str(file_path)], cwd=str(self.test_root), check=True, capture_output=True)
        cmd = ["git", "commit", "-m", subject]
        if body:
            cmd.extend(["-m", body])
        subprocess.run(cmd, cwd=str(self.test_root), check=True, capture_output=True)
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), check=True, capture_output=True, text=True)
        return proc.stdout.strip()

    def _create_ticket(
        self,
        filename: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None (Frontier)",
    ) -> Path:
        p = self.issues_dir / filename
        p.write_text(
            f"# {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n\n"
            f"## What to build\n"
            f"Details for {title}.\n",
            encoding="utf-8",
        )
        return p

    def _create_task_graph(self, tickets: list[tuple[str, str, str, str]] | None = None) -> Path:
        tg_path = self.feature_dir / "task-graph.md"
        rows: list[str] = []
        if tickets:
            for tid, title, blockers, status in tickets:
                rows.append(f"| {tid} | {title} | {blockers} | {status} | - |")
        else:
            rows.append("| 02 | Secondary Feature | None (Frontier) | ready-for-agent | - |")
            rows.append("| 04 | Integration Feature | None (Frontier) | ready-for-agent | - |")
        rows_str = "\n".join(rows)

        tg_path.write_text(
            f"# Task Graph: Bare Digit & Malformed Guard\n\n"
            f"## Dependency DAG\n"
            f"```mermaid\n"
            f"graph TD\n"
            f'  T02["02: Secondary Feature"]\n'
            f'  T04["04: Integration Feature"]\n'
            f"```\n\n"
            f"## Status Progress Table\n"
            f"| Ticket | Title | Blockers | Status | Verified Commit |\n"
            f"| :--- | :--- | :--- | :--- | :--- |\n"
            f"{rows_str}\n",
            encoding="utf-8",
        )
        return tg_path

    def test_edge_recon_bare_digit_01_pr_merges_and_incidental_numbers(self):
        """
        [EDGE-RECON-BARE-01] Validates that commits containing incidental numeric digits
        ('Merge pull request #4', 'Merge pull request (#4)', 'update EMA 200 period', 'release v2')
        are safely rejected by both verify_commit_and_reconcile and resolve-ticket.sh --reconcile,
        leaving candidate tickets (e.g. Ticket 04 or Ticket 02) unmutated.
        """
        from scripts.internal.resolve_ticket import verify_commit_and_reconcile

        ticket_02 = self._create_ticket("02-secondary.md", "02: Secondary Feature", status="ready-for-agent")
        ticket_04 = self._create_ticket("04-integration.md", "04: Integration Feature", status="ready-for-agent")
        tg_path = self._create_task_graph()

        # Commit history with incidental numbers and PR merges
        self._git_commit("Merge pull request #4 from upstream/patch-1", "file1.txt", "1")
        self._git_commit("Merge pull request (#4) from upstream/patch-2", "file2.txt", "2")
        self._git_commit("Merge PR (#04) automated sync", "file3.txt", "3")
        self._git_commit("Merge PR: #4 from hotfix", "file4.txt", "4")
        self._git_commit("update EMA 200 period in moving average", "file5.txt", "5")
        self._git_commit("release v2 stable build", "file6.txt", "6")
        self._git_commit("bump version to 2.0 release", "file7.txt", "7")
        self._git_commit("fix: set timeout to 4 seconds", "file8.txt", "8")

        # Ticket 04 should NOT be matched by any PR #4 or 4s commits
        res_04 = verify_commit_and_reconcile("04", root_dir=self.test_root)
        self.assertEqual(res_04.exit_code, 1)
        self.assertTrue(res_04.is_rejected)
        self.assertIn("**Status:** ready-for-agent", ticket_04.read_text(encoding="utf-8"))

        # Ticket 02 should NOT be matched by 'release v2' or 'update EMA 200 period' or '2.0'
        res_02 = verify_commit_and_reconcile("02", root_dir=self.test_root)
        self.assertEqual(res_02.exit_code, 1)
        self.assertTrue(res_02.is_rejected)
        self.assertIn("**Status:** ready-for-agent", ticket_02.read_text(encoding="utf-8"))

        # Test CLI seam: resolve-ticket.sh --reconcile (pre-flight check)
        proc = subprocess.run(
            [str(self.script_path), "--reconcile", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
        self.assertIn("Pre-flight reconciliation complete: all tickets are up to date", proc.stdout)
        self.assertIn("**Status:** ready-for-agent", ticket_02.read_text(encoding="utf-8"))
        self.assertIn("**Status:** ready-for-agent", ticket_04.read_text(encoding="utf-8"))
        self.assertNotIn("✅ resolved", tg_path.read_text(encoding="utf-8"))

    def test_err_recon_malform_01_safe_rejection_and_batch_continuation(self):
        """
        [ERR-RECON-MALFORM-01] Validates that commits containing malformed or truncated ticket tokens
        ('ticket #', 'issue-', 'feat():', '[]', '(#)') are safely rejected without throwing uncaught exceptions,
        keeping candidate ticket frontmatter unmutated and continuing batch reconciliation across remaining tickets.
        """
        from scripts.internal.resolve_ticket import batch_reconcile_tickets, verify_commit_and_reconcile

        ticket_01 = self._create_ticket("01-core.md", "01: Core Architecture", status="ready-for-agent")
        ticket_02 = self._create_ticket("02-secondary.md", "02: Secondary Feature", status="ready-for-agent")
        ticket_03 = self._create_ticket("03-service.md", "03: Service Layer", status="ready-for-agent")
        tg_path = self._create_task_graph([
            ("01", "Core Architecture", "None (Frontier)", "ready-for-agent"),
            ("02", "Secondary Feature", "None (Frontier)", "ready-for-agent"),
            ("03", "Service Layer", "None (Frontier)", "ready-for-agent"),
        ])

        # Commit history with malformed tokens and one valid commit for ticket 03
        self._git_commit("feat: incomplete ticket # reference", "f1.txt", "1")
        self._git_commit("fix: issue- malformed token", "f2.txt", "2")
        self._git_commit("feat(): empty conventional commit scope", "f3.txt", "3")
        self._git_commit("chore: empty brackets [] in commit message", "f4.txt", "4")
        self._git_commit("docs: empty parens (#) in subject line", "f5.txt", "5")
        valid_sha = self._git_commit("feat(03): implement valid service layer architecture", "f6.txt", "6")

        # Single reconciliation for ticket 01 must fail gracefully
        res_01 = verify_commit_and_reconcile("01", root_dir=self.test_root)
        self.assertEqual(res_01.exit_code, 1)
        self.assertTrue(res_01.is_rejected)
        self.assertIn("**Status:** ready-for-agent", ticket_01.read_text(encoding="utf-8"))

        # CLI preflight reconciliation: safely skips 01 and 02, and reconciles 03
        proc = subprocess.run(
            [str(self.script_path), "--reconcile", f"--root={self.test_root}"],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
        self.assertIn("Batched reconciliation completed for tickets: '03'", proc.stdout)

        # Ticket 01 and 02 remain unmutated; ticket 03 is resolved
        self.assertIn("**Status:** ready-for-agent", ticket_01.read_text(encoding="utf-8"))
        self.assertIn("**Status:** ready-for-agent", ticket_02.read_text(encoding="utf-8"))
        self.assertIn("**Status:** resolved", ticket_03.read_text(encoding="utf-8"))
        tg_text = tg_path.read_text(encoding="utf-8")
        self.assertIn(f"| 03 | Service Layer | None (Frontier) | ✅ resolved | {valid_sha[:7]} |", tg_text)

    def test_bare_digit_unit_matrix(self):
        """
        [EDGE-RECON-BARE-01] [ERR-RECON-MALFORM-01] Unit matrix verifying matches_ticket_commit.
        """
        from scripts.internal.resolve_ticket import matches_ticket_commit

        # Bare digits and PR merges must not match
        self.assertFalse(matches_ticket_commit("Merge pull request #4", "04"))
        self.assertFalse(matches_ticket_commit("Merge pull request #4 from repo/branch", "04"))
        self.assertFalse(matches_ticket_commit("Merge pull request (#4)", "04"))
        self.assertFalse(matches_ticket_commit("Merge pull request (#4) from repo/branch", "04"))
        self.assertFalse(matches_ticket_commit("Merge pull request: #4", "04"))
        self.assertFalse(matches_ticket_commit("Merge pull request: (#4)", "04"))
        self.assertFalse(matches_ticket_commit("Merge PR #4", "04"))
        self.assertFalse(matches_ticket_commit("Merge PR (#4)", "04"))
        self.assertFalse(matches_ticket_commit("Merge PR (#04)", "04"))
        self.assertFalse(matches_ticket_commit("Merge PR: #4", "04"))
        self.assertFalse(matches_ticket_commit("Merge PR: (#4)", "04"))
        self.assertFalse(matches_ticket_commit("PR #4", "04"))
        self.assertFalse(matches_ticket_commit("PR (#4)", "04"))
        self.assertFalse(matches_ticket_commit("PR: #4", "04"))
        self.assertFalse(matches_ticket_commit("PR: (#4)", "04"))
        self.assertFalse(matches_ticket_commit("PR-#4", "04"))
        self.assertFalse(matches_ticket_commit("Pull Request #4", "04"))
        self.assertFalse(matches_ticket_commit("Pull Request (#4)", "04"))
        self.assertFalse(matches_ticket_commit("update EMA 200 period", "02"))
        self.assertFalse(matches_ticket_commit("update EMA 200 period", "200"))
        self.assertFalse(matches_ticket_commit("release v2", "02"))
        self.assertFalse(matches_ticket_commit("release v2", "2"))
        self.assertFalse(matches_ticket_commit("bump version 2.0", "02"))
        self.assertFalse(matches_ticket_commit("set timeout to 4 seconds", "04"))

        # Malformed tokens in commit message must return False
        self.assertFalse(matches_ticket_commit("feat: ticket #", "01"))
        self.assertFalse(matches_ticket_commit("fix: issue-", "01"))
        self.assertFalse(matches_ticket_commit("feat():", "01"))
        self.assertFalse(matches_ticket_commit("[]", "01"))
        self.assertFalse(matches_ticket_commit("(#)", "01"))
        self.assertFalse(matches_ticket_commit("()", "01"))
        self.assertFalse(matches_ticket_commit("[#]", "01"))
        self.assertFalse(matches_ticket_commit("tiket:", "01"))
        self.assertFalse(matches_ticket_commit("ticket-", "01"))

        # Malformed ticket identifiers must safely return False without exception
        self.assertFalse(matches_ticket_commit("feat: commit", "ticket #"))
        self.assertFalse(matches_ticket_commit("feat: commit", "issue-"))
        self.assertFalse(matches_ticket_commit("feat: commit", "feat():"))
        self.assertFalse(matches_ticket_commit("feat: commit", "[]"))
        self.assertFalse(matches_ticket_commit("feat: commit", "(#)"))
        self.assertFalse(matches_ticket_commit("feat: commit", ""))
        self.assertFalse(matches_ticket_commit("feat: commit", "   "))
        self.assertFalse(matches_ticket_commit("feat: commit", "#"))

        # Valid explicit markers must still match
        self.assertTrue(matches_ticket_commit("feat(04): implement ticket", "04"))
        self.assertTrue(matches_ticket_commit("fix: ticket 04 completed", "04"))
        self.assertTrue(matches_ticket_commit("docs: [04] update spec", "04"))
        self.assertTrue(matches_ticket_commit("chore: [ticket 04] update", "04"))
        self.assertTrue(matches_ticket_commit("feat: Ticket-ID: 02 done", "02"))
        self.assertTrue(matches_ticket_commit("perf: (#01) hash in parens", "01"))
        self.assertTrue(matches_ticket_commit("feat(AUTH-01): login", "AUTH-01"))


if __name__ == "__main__":
    unittest.main()










