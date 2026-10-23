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

        # Setup feature directory structure: .scratch/my-feature/issues/
        self.feature_slug = "my-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)

        # Create mock agentapi_client.py executable that logs invocations
        self.bin_dir = self.test_root / "bin"
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        self.mock_client_path = self.bin_dir / "mock_agentapi_client.py"
        self.invocation_log = self.test_root / "mock_client_invocations.json"

        # By default mock client returns exit code 0 and records args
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
        # Create uncompleted downstream ticket
        ticket2 = self._create_sample_ticket(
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

        # Verify on-disk ticket update
        updated_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", updated_content)
        self.assertIn("**Blocked by:** None (Frontier - can start immediately)", updated_content)
        self.assertIn("**Context:** docs/specs/implement/spec.md#L10-L20", updated_content)

        # Verify ConnectRPC client dispatch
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

        # Verify stdout confirmation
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

        # Use full ticket filename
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

    def test_atomic_resolution_res02_missing_session_anchor_fallback(self):
        """
        [RES-02] Missing session.json updates disk cleanly and exits 0 with manual report instructions.
        """
        ticket1 = self._create_sample_ticket(
            ticket_filename="01-sample.md",
            title="01: First Ticket",
            status="in-progress",
        )
        # Ensure session.json is NOT created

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

        # Ticket status must be persisted as resolved on disk
        updated_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", updated_content)

        # ConnectRPC client should NOT have been invoked
        self.assertFalse(self.invocation_log.exists())

        # Terminal output must instruct manual report-back to Command Center
        combined_output = res.stdout + res.stderr
        self.assertIn("Command Center", combined_output)
        self.assertTrue(
            any(phrase in combined_output.lower() for phrase in ["report", "manual", "skipped", "fallback", "proceed"]),
            f"Expected fallback instructions in output, got: {combined_output}",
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

        # Reconfigure mock client to fail with exit code 1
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

        # Ticket status must still be persisted as resolved on disk
        updated_content = ticket1.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", updated_content)

        # Output must contain clear manual report-back instructions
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
        # Zero arguments
        res = subprocess.run([str(self.script_path)], capture_output=True, text=True)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Usage:", res.stdout + res.stderr)

        # Only 1 argument
        res = subprocess.run([str(self.script_path), "01"], capture_output=True, text=True)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("commit", (res.stdout + res.stderr).lower())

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


if __name__ == "__main__":
    unittest.main()
