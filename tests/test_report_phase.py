#!/usr/bin/env python3
"""
Unit and behavioral tests for Local Phase Reporting CLI Helper & Strict PR Airgap.
Ticket 01: [PRUNE] Eliminate Cross-Conversation ConnectRPC Infrastructure.
Validates [PRUNE-01] and [REPT-01].
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestReportPhaseScriptIntegrity(unittest.TestCase):
    """Tests scripts/report-phase.sh file presence, permissions, and shebang."""

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "report-phase.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "report_phase.py"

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
            "scripts/report-phase.sh must declare strict mode 'set -euo pipefail'",
        )

    def test_prune_01_script_usage_does_not_advertise_connectrpc_flags(self):
        """[PRUNE-01] scripts/report-phase.sh --help must not advertise ConnectRPC options."""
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


class TestReportPhasePruneConnectRPC(unittest.TestCase):
    """
    [PRUNE-01] Validates that phase reporting executes without referencing agentapi_client.py,
    socket ports, or network timeouts, and no ConnectRPC signal dispatch attempts occur.
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "report-phase.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "report_phase.py"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)

        self.feature_slug = "test-phase-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)

        session_data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": "conv-cc-target-99",
            "createdAt": "2026-10-24T10:00:00Z",
            "activePhase": "implementation",
            "reviewedCommits": ["c0ffee123456"],
        }
        (self.feature_dir / "session.json").write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_prune_01_source_code_contains_no_agentapi_references(self):
        """[PRUNE-01] scripts/internal/report_phase.py contains no agentapi_client.py references."""
        py_content = self.py_path.read_text(encoding="utf-8")
        self.assertNotIn("agentapi_client", py_content, "Found agentapi_client reference in scripts/internal/report_phase.py")
        self.assertNotIn("find_agentapi_client", py_content, "Found find_agentapi_client reference in scripts/internal/report_phase.py")

    def test_prune_01_report_phase_atomic_does_not_dispatch_ipc(self):
        """[PRUNE-01] report_phase_atomic executes cleanly without invoking subprocess or ConnectRPC dispatch."""
        from scripts.internal.report_phase import report_phase_atomic

        with patch("subprocess.run") as mock_run:
            # mock git rev-parse if called for commit resolution
            mock_run.return_value = subprocess.CompletedProcess(
                args=["git", "rev-parse", "HEAD"],
                returncode=0,
                stdout="c0ffee123456\n",
                stderr="",
            )

            res = report_phase_atomic(
                phase="code-review",
                verdict="PASS",
                feature_dir=self.feature_dir,
                summary="All standards and specs met",
            )

            self.assertEqual(res.exit_code, 0)
            self.assertFalse(res.dispatched, "Expected dispatched=False on pruned baseline [PRUNE-01]")
            self.assertIn("STOP TURN", res.message)
            self.assertIn("Recommend-and-Stop", res.message)

            # session.json must have activePhase updated
            session_data = json.loads((self.feature_dir / "session.json").read_text(encoding="utf-8"))
            self.assertEqual(session_data.get("activePhase"), "code-review")

            # Check that subprocess.run was NEVER called with agentapi_client or send
            for call in mock_run.call_args_list:
                args = call[0][0] if call[0] else []
                self.assertNotIn("send", args, "subprocess.run must not be invoked with 'send' [PRUNE-01]")
                self.assertNotIn("agentapi_client.py", str(args), "subprocess.run must not invoke agentapi_client.py [PRUNE-01]")


if __name__ == "__main__":
    unittest.main()
