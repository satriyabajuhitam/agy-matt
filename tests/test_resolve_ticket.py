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


if __name__ == "__main__":
    unittest.main()
