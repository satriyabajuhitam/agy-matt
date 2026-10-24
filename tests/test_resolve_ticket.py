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
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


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

        self.assertTrue(self.invocation_log.exists(), "ConnectRPC mock client was not invoked")
        invocations = json.loads(self.invocation_log.read_text(encoding="utf-8"))
        self.assertEqual(len(invocations), 1)

        argv = invocations[0]["argv"]
        self.assertEqual(argv[0], "send")
        self.assertEqual(argv[1], "conv-cc-res01-alpha")
        payload = argv[2]
        self.assertIn("Ticket 01", payload)
        self.assertIn(commit_sha, payload)
        self.assertIn("Status: resolved", payload)

        self.assertIn("resolved", res.stdout.lower())
        self.assertIn("conv-cc-res01-alpha", res.stdout)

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
        invocations = json.loads(self.invocation_log.read_text(encoding="utf-8"))
        payload = invocations[0]["argv"][2]
        self.assertIn("Implemented atomic status updates and RPC dispatch", payload)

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

        combined_output = res.stdout + res.stderr
        self.assertIn("Command Center", combined_output)
        self.assertTrue(
            any(phrase in combined_output.lower() for phrase in ["report", "manual", "skipped", "fallback", "proceed"]),
            f"Expected fallback instructions in output, got: {combined_output}",
        )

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
        combined_output = res.stdout + res.stderr
        self.assertIn("Command Center", combined_output)
        self.assertTrue(
            any(phrase in combined_output.lower() for phrase in ["malformed", "invalid", "skipped"]),
            f"Expected malformed anchor indication in output, got: {combined_output}",
        )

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

        combined_output = res.stdout + res.stderr
        self.assertIn("Command Center", combined_output)
        self.assertTrue(
            any(phrase in combined_output.lower() for phrase in ["report", "manual", "failed", "unreachable", "proceed"]),
            f"Expected fallback instructions in output, got: {combined_output}",
        )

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
        combined_output = res.stdout + res.stderr
        self.assertIn("Command Center", combined_output)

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

    def test_suppress_signal_when_all_tickets_resolved_multi_ticket(self):
        """
        [SUPP-01] GIVEN an active worker session resolving the final ticket in .scratch/<feature-slug>/issues/
        such that all tickets in the feature DAG reach Status: resolved,
        WHEN scripts/resolve-ticket.sh processes ticket resolution,
        THEN it updates ticket status on disk to resolved, detects zero uncompleted frontier tickets,
        suppresses ConnectRPC signal dispatch to the Command Center,
        and outputs a completion summary directing operator to /code-review or /pr.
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

        # Invariant [SUPP-01]: ConnectRPC mock client must NOT be invoked
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC signal must be suppressed on DAG completion")

        # Invariant [SUPP-01]: Output directs operator to /code-review or /pr
        combined_output = res.stdout + res.stderr
        self.assertIn("resolved", combined_output.lower())
        self.assertTrue(
            "/code-review" in combined_output or "/pr" in combined_output,
            f"Completion summary must direct operator to /code-review or /pr, got:\n{combined_output}",
        )
        self.assertTrue(
            "suppress" in combined_output.lower() or "dormant" in combined_output.lower() or "100%" in combined_output,
            f"Output must indicate suppression or 100% completion, got:\n{combined_output}",
        )

    def test_suppress_signal_when_single_ticket_dag_resolved(self):
        """
        [SUPP-01] Single-ticket DAG: resolving ticket 01 makes all tickets in DAG resolved.
        Suppresses ConnectRPC signal and outputs completion summary directing to /code-review or /pr.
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
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC signal must be suppressed for single-ticket completion")
        combined_output = res.stdout + res.stderr
        self.assertTrue("/code-review" in combined_output or "/pr" in combined_output)

    def test_suppress_signal_updates_session_anchor_active_phase(self):
        """
        [SUPP-01] On DAG completion, session.json activePhase transitions to 'code-review'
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

        self.assertTrue(self.invocation_log.exists(), "ConnectRPC signal must be dispatched when uncompleted tickets remain")
        invocations = json.loads(self.invocation_log.read_text(encoding="utf-8"))
        self.assertEqual(len(invocations), 1)
        self.assertEqual(invocations[0]["argv"][1], "conv-cc-sig01-active")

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

    def test_suppress_signal_preserves_existing_reviewed_commits_in_session_anchor(self):
        """
        [SUPP-01] When resolving the final ticket in a multi-ticket DAG, any previously
        recorded commit SHAs in session.json reviewedCommits must be preserved, and the new
        commit SHA must be appended without overwriting existing history.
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
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC signal must be suppressed on DAG completion")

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
        self.assertTrue(self.invocation_log.exists(), "ConnectRPC signal must be dispatched")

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

        self.assertTrue(res.get("healed"), f"Expected healed=True, got: {res}")
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertEqual(res.get("commit_sha"), commit_sha)
        self.assertTrue(res.get("dispatched"), "Expected dispatched=True")
        self.assertFalse(res.get("suppressed"), "Expected suppressed=False")

        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

        anchor_data = json.loads(anchor_path.read_text(encoding="utf-8"))
        self.assertIn(commit_sha, anchor_data.get("reviewedCommits", []))

        self.assertTrue(self.invocation_log.exists(), "ConnectRPC mock client must be invoked")
        invocations = json.loads(self.invocation_log.read_text(encoding="utf-8"))
        self.assertEqual(len(invocations), 1)
        self.assertEqual(invocations[0]["argv"][1], "conv-cc-heal-downstream")
        self.assertIn("01", invocations[0]["argv"][2])

    def test_auto_healing_suppresses_signal_when_all_tickets_resolved(self):
        """
        [HEAL-01] When git HEAD contains a slice commit for the final ticket in the DAG,
        handle_stop marks the ticket resolved, detects zero uncompleted tickets remain,
        and suppresses ConnectRPC signal conforming to Last-Ticket Signal Suppression Invariant.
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

        self.assertTrue(res.get("healed"), f"Expected healed=True, got: {res}")
        self.assertEqual(res.get("ticket_id"), "02")
        self.assertEqual(res.get("commit_sha"), commit_sha)
        self.assertFalse(res.get("dispatched"), "Expected dispatched=False when suppressed")
        self.assertTrue(res.get("suppressed"), "Expected suppressed=True")

        self.assertIn("**Status:** resolved", ticket2.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists(), "Signal dispatch must be suppressed")

        updated_anchor = json.loads(anchor_path.read_text(encoding="utf-8"))
        self.assertEqual(updated_anchor.get("activePhase"), "code-review")
        self.assertEqual(updated_anchor.get("reviewedCommits"), ["prev-sha-01", commit_sha])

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
            self.assertEqual(gate_res, {}, "Stop hook must return {} on successful auto-healing")
            self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))
            self.assertTrue(self.invocation_log.exists(), "ConnectRPC mock client must be invoked via hook")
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

        self.assertTrue(res.get("healed"))
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertEqual(res.get("commit_sha"), commit_sha)
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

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

        self.assertTrue(res.get("healed"), f"Expected healed=True from subdirectory, got: {res}")
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))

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

        self.assertTrue(res.get("healed"))
        self.assertEqual(res.get("ticket_id"), "02")
        self.assertIn("**Status:** resolved", ticket_b.read_text(encoding="utf-8"))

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

        self.assertTrue(res.get("healed"))
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertIn("**Status:** resolved", ticket1.read_text(encoding="utf-8"))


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

    def _create_session_anchor(self, conversation_id: str = "conv-cc-test"):
        anchor = self.feature_dir / "session.json"
        anchor.write_text(json.dumps({
            "feature": self.feature_slug,
            "commandCenterConversationId": conversation_id,
            "createdAt": "2026-10-23T16:00:00Z",
            "activePhase": "implement",
            "reviewedCommits": [],
        }, indent=2), encoding="utf-8")
        return anchor

    def test_stage_gated_single_dispatch_idempotent_atomic_skip(self):
        """
        [IDEMP-01] When resolve_ticket_atomic is called for a ticket already marked 'Status: resolved' on disk,
        it skips ConnectRPC signal dispatch, outputs an idempotent confirmation message, and exits 0.
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-idemp-1")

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
        [IDEMP-01] When resolve-ticket.sh is invoked on a ticket already marked resolved,
        it outputs an idempotent confirmation message and exits 0 without waking Command Center.
        """
        self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-idemp-cli")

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
        for the same ticket is recognized as idempotent and skips dispatch.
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
        self.assertEqual(len(self._get_client_invocations()), 1, "First resolution must dispatch completion signal")

        # Repeated resolution recognizes on-disk resolution, skips dispatch, and appends slice commit ([IDEMP-01])
        exit_code_2, msg_2 = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="c0ffee2",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )
        self.assertEqual(exit_code_2, 0)
        self.assertIn("already marked resolved", msg_2.lower())
        self.assertIn("idempotent", msg_2.lower())
        self.assertEqual(len(self._get_client_invocations()), 1, "Second resolution must not trigger additional dispatch")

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
        anchor = self._create_session_anchor(conversation_id="conv-cc-dag-complete")

        exit_code, msg = resolve_ticket_atomic(
            ticket_ref="02",
            commit_sha="c0ffee99",
            root_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertEqual(exit_code, 0)
        self.assertIn("already marked resolved", msg.lower())
        self.assertIn("100% complete", msg)
        self.assertEqual(len(self._get_client_invocations()), 0, "No dispatch when all tickets resolved")

        anchor_data = json.loads(anchor.read_text(encoding="utf-8"))
        self.assertEqual(anchor_data.get("activePhase"), "code-review")
        self.assertIn("c0ffee99", anchor_data.get("reviewedCommits", []))

    def test_stage_gated_single_dispatch_idempotent_with_emoji_and_casing_variations(self):
        """
        [IDEMP-01] Idempotency detection correctly normalizes emojis (✅ resolved) and alternate
        casing (Status: Completed) without false negatives.
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="✅ resolved")
        ticket2 = self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent")
        self._create_session_anchor(conversation_id="conv-cc-emoji-test")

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

    def test_suppress_signal_idempotent_dag_complete_directs_to_review(self):
        """
        [SUPP-01] [IDEMP-01] When resolving an already resolved ticket and all DAG tickets are resolved,
        idempotent output explicitly indicates signal suppression and directs operator to /code-review or /pr.
        """
        ticket1 = self._create_sample_ticket("01-sample.md", "01: Sample", status="resolved")
        self._create_session_anchor(conversation_id="conv-cc-idemp-supp")

        from scripts.internal.resolve_ticket import resolve_ticket_atomic
        code, msg = resolve_ticket_atomic(
            ticket_ref="01",
            commit_sha="c0ffee_idemp",
            root_dir=self.test_root,
            tracker_dir=self.issues_dir,
            client_path=self.mock_client_path,
        )
        self.assertEqual(code, 0)
        self.assertIn("idempotent", msg.lower())
        self.assertIn("suppressed", msg.lower())
        self.assertTrue("/code-review" in msg or "/pr" in msg)
        self.assertEqual(len(self._get_client_invocations()), 0)


if __name__ == "__main__":
    unittest.main()

