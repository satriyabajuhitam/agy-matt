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


class TestResilientPhaseReportingCascade(unittest.TestCase):
    """
    [CASC-01] [CASC-02] Behavioral verification for Resilient Phase Reporting Cascade.
    Validates two-stage CLI fallback cascade across consumer workspaces and skill runbooks.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.consumer_root = Path(self.tmp_dir.name)

        # Initialize consumer git repository with a real commit for canonical SHA verification
        subprocess.run(["git", "init", "-q"], cwd=str(self.consumer_root), check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.consumer_root), check=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.consumer_root), check=True)
        subprocess.run(["git", "commit", "--allow-empty", "-q", "-m", "chore: init"], cwd=str(self.consumer_root), check=True)
        self.head_sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(self.consumer_root), text=True
        ).strip()

        self.feature_slug = "evaluation-phase-feature"
        self.scratch_dir = self.consumer_root / ".scratch" / self.feature_slug
        self.scratch_dir.mkdir(parents=True, exist_ok=True)

        initial_session = {
            "feature": self.feature_slug,
            "createdAt": "2026-10-26T10:00:00Z",
            "activePhase": "implementation",
            "reviewedCommits": [self.head_sha],
        }
        (self.scratch_dir / "session.json").write_text(json.dumps(initial_session, indent=2) + "\n", encoding="utf-8")

        # Symlink plugin tree into consumer repository under .agents/plugins/agy-matt
        plugin_scripts_dir = self.consumer_root / ".agents" / "plugins" / "agy-matt" / "scripts"
        plugin_scripts_dir.mkdir(parents=True, exist_ok=True)
        os.symlink(REPO_ROOT / "scripts" / "report-phase.sh", plugin_scripts_dir / "report-phase.sh")
        os.symlink(REPO_ROOT / "scripts" / "agy-matt", plugin_scripts_dir / "agy-matt")
        os.symlink(REPO_ROOT / "scripts" / "agy_matt", plugin_scripts_dir / "agy_matt")
        os.symlink(REPO_ROOT / "scripts" / "internal", plugin_scripts_dir / "internal")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_resilient_phase_reporting_cascade_casc_01(self):
        """[CASC-01] Canonical agy-matt report invocation executes cleanly in consumer workspace and updates activePhase."""
        code_review_skill = (REPO_ROOT / "skills" / "code-review" / "SKILL.md").read_text(encoding="utf-8")
        security_audit_skill = (REPO_ROOT / "skills" / "security-audit" / "SKILL.md").read_text(encoding="utf-8")

        self.assertNotIn('[ -f "./scripts/report-phase.sh" ] &&', code_review_skill)
        self.assertNotIn('[ -f "./scripts/report-phase.sh" ] &&', security_audit_skill)
        self.assertIn("agy-matt report code-review", code_review_skill)
        self.assertIn("agy-matt report security-audit", security_audit_skill)

        # Execute canonical .agents/plugins/agy-matt/scripts/agy-matt report in consumer workspace
        proc = subprocess.run(
            [
                str(self.consumer_root / ".agents" / "plugins" / "agy-matt" / "scripts" / "agy-matt"),
                "report",
                "security-audit",
                "PASS",
                "--summary",
                "0 Critical, 0 High findings",
            ],
            cwd=str(self.consumer_root),
            capture_output=True,
            text=True,
            timeout=10.0,
        )

        self.assertEqual(proc.returncode, 0, f"Canonical agy-matt report failed: {proc.stderr}")
        self.assertIn("STOP TURN: Phase evaluation complete.", proc.stdout)
        self.assertIn("Phase: security-audit | Verdict: PASS", proc.stdout)
        self.assertIn("Recommend-and-Stop", proc.stdout)

        # state.json in consumer workspace must reflect updated activePhase
        state_data = json.loads((self.scratch_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data.get("activePhase"), "security-audit")

    def test_resilient_phase_reporting_cascade_casc_02(self):
        """[CASC-02] Code-review phase completion updates activePhase and emits STOP TURN for PASS and FAIL."""
        code_review_skill = (REPO_ROOT / "skills" / "code-review" / "SKILL.md").read_text(encoding="utf-8")

        self.assertIn("agy-matt report code-review PASS", code_review_skill)
        self.assertIn("agy-matt report code-review FAIL", code_review_skill)
        self.assertIn("Recommend-and-Stop", code_review_skill)

        agy_matt_bin = str(self.consumer_root / ".agents" / "plugins" / "agy-matt" / "scripts" / "agy-matt")

        # 1. Execute PASS review report
        pass_proc = subprocess.run(
            [agy_matt_bin, "report", "code-review", "PASS", "--summary", "Standards and Spec conformant"],
            cwd=str(self.consumer_root),
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(pass_proc.returncode, 0, f"PASS report command failed: {pass_proc.stderr}")
        self.assertIn("STOP TURN: Phase evaluation complete.", pass_proc.stdout)
        self.assertIn("Phase: code-review | Verdict: PASS", pass_proc.stdout)
        self.assertIn("Recommend-and-Stop", pass_proc.stdout)

        state_data = json.loads((self.scratch_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data.get("activePhase"), "code-review")

        # 2. Reset activePhase to verify FAIL execution
        state_data["activePhase"] = "implementation"
        (self.scratch_dir / "state.json").write_text(json.dumps(state_data, indent=2) + "\n", encoding="utf-8")

        fail_proc = subprocess.run(
            [agy_matt_bin, "report", "code-review", "FAIL", "--summary", "Violations detected on Standards axis"],
            cwd=str(self.consumer_root),
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(fail_proc.returncode, 0, f"FAIL report command failed: {fail_proc.stderr}")
        self.assertIn("STOP TURN: Phase evaluation complete.", fail_proc.stdout)
        self.assertIn("Phase: code-review | Verdict: FAIL", fail_proc.stdout)
        self.assertIn("Recommend-and-Stop", fail_proc.stdout)

        state_data = json.loads((self.scratch_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data.get("activePhase"), "fix")

    def test_report_phase_refreshes_task_graph_on_disk(self):
        """[SYNC-02] report_phase_atomic refreshes task-graph.md on disk when issues/ exists."""
        from scripts.internal.report_phase import report_phase_atomic

        issues_dir = self.scratch_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)
        (issues_dir / "01-feat.md").write_text(
            f"# 01: Feature Ticket\n**Status:** resolved\n**Verified Commit:** {self.head_sha}\n",
            encoding="utf-8",
        )

        res = report_phase_atomic(
            phase="code-review",
            verdict="PASS",
            feature_dir=self.scratch_dir,
            summary="All standards and specs met",
        )
        self.assertEqual(res.exit_code, 0)

        # task-graph.md must be generated / updated on disk
        tg_file = self.scratch_dir / "task-graph.md"
        self.assertTrue(tg_file.is_file(), "task-graph.md must exist on disk after report_phase")
        content = tg_file.read_text(encoding="utf-8")
        self.assertIn("Stage I: Inception & Architecture", content)
        self.assertIn("Feature Ticket", content)


class TestStopTurnBannerAndValidation(unittest.TestCase):
    """
    [SNTZ-02] [ERR-SNTZ-02] Behavioral verification for Phase Reporter Conspicuous STOP TURN Banner
    and parameter validation rejecting corrupted inputs with non-zero exit codes.
    """

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)
        subprocess.run(["git", "init", "-q"], cwd=str(self.test_root), check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), check=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.test_root), check=True)
        subprocess.run(["git", "commit", "--allow-empty", "-q", "-m", "chore: init"], cwd=str(self.test_root), check=True)
        head_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), text=True).strip()

        self.feature_slug = "banner-test-feature"
        self.scratch_dir = self.test_root / ".scratch" / self.feature_slug
        self.scratch_dir.mkdir(parents=True, exist_ok=True)

        session_data = {
            "feature": self.feature_slug,
            "createdAt": "2026-10-26T10:00:00Z",
            "activePhase": "implementation",
            "reviewedCommits": [head_sha],
        }
        (self.scratch_dir / "session.json").write_text(
            json.dumps(session_data, indent=2) + "\n",
            encoding="utf-8",
        )
        self.script_path = REPO_ROOT / "scripts" / "report-phase.sh"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_stop_turn_banner_directs_cc_unit(self):
        """
        [SNTZ-02] format_stop_turn_banner formats conspicuous STOP TURN banner directing
        return to Command Center and prohibiting prompt generation in evaluation tab.
        """
        from scripts.internal.report_phase import format_stop_turn_banner, report_phase_atomic

        for phase, verdict in [("code-review", "PASS"), ("security-audit", "FAIL")]:
            banner = format_stop_turn_banner(phase, verdict)
            self.assertIn("🛑 STOP TURN: Phase evaluation complete.", banner)
            self.assertIn(f"Verdict: {verdict}", banner)
            self.assertIn("Return to the Command Center (CC) session to report this result.", banner)
            self.assertIn("Do NOT generate prompts or commands for the next phase in this tab.", banner)
            self.assertIn("Conclude your turn immediately with Recommend-and-Stop.", banner)
            self.assertNotIn("Do NOT proceed with code modifications or author pull requests.", banner)

            # Also verify integration through report_phase_atomic
            res = report_phase_atomic(
                phase=phase,
                verdict=verdict,
                feature_dir=self.scratch_dir,
                summary="Audit completed",
            )
            self.assertEqual(res.exit_code, 0)
            self.assertIn("🛑 STOP TURN: Phase evaluation complete.", res.message)
            self.assertIn(f"Verdict: {verdict}", res.message)
            self.assertIn("Return to the Command Center (CC) session to report this result.", res.message)
            self.assertIn("Do NOT generate prompts or commands for the next phase in this tab.", res.message)
            self.assertIn("Conclude your turn immediately with Recommend-and-Stop.", res.message)

    def test_stop_turn_banner_directs_cc_cli_invocation(self):
        """
        [SNTZ-02] CLI invocation of report-phase.sh prints the conspicuous STOP TURN banner with CC directive.
        """
        proc = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "PASS",
                "--summary",
                "All standards and specs met",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.scratch_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"CLI command failed: {proc.stderr}")
        self.assertIn("🛑 STOP TURN: Phase evaluation complete.", proc.stdout)
        self.assertIn("Verdict: PASS", proc.stdout)
        self.assertIn("Return to the Command Center (CC) session to report this result.", proc.stdout)
        self.assertIn("Do NOT generate prompts or commands for the next phase in this tab.", proc.stdout)
        self.assertIn("Conclude your turn immediately with Recommend-and-Stop.", proc.stdout)

    def test_stop_turn_banner_directs_cc_invalid_phase_rejected(self):
        """
        [ERR-SNTZ-02] report-phase.sh rejects invalid phase identifier with actionable error on stderr,
        omits STOP TURN banner, and exits with non-zero code.
        """
        proc = subprocess.run(
            [
                str(self.script_path),
                "invalid-phase",
                "PASS",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.scratch_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertNotEqual(proc.returncode, 0, "CLI must exit with non-zero code on invalid phase")
        self.assertIn("Invalid evaluation phase 'invalid-phase'", proc.stderr)
        self.assertIn("Permitted phases: 'code-review', 'security-audit'", proc.stderr)
        self.assertNotIn("🛑 STOP TURN", proc.stdout)
        self.assertNotIn("🛑 STOP TURN", proc.stderr)

    def test_stop_turn_banner_directs_cc_corrupted_verdict_rejected(self):
        """
        [ERR-SNTZ-02] report-phase.sh rejects corrupted verdict argument with actionable error on stderr,
        omits STOP TURN banner, and exits with non-zero code.
        """
        proc = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "CORRUPTED_VERDICT",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.scratch_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertNotEqual(proc.returncode, 0, "CLI must exit with non-zero code on corrupted verdict")
        self.assertIn("Invalid verdict 'CORRUPTED_VERDICT'", proc.stderr)
        self.assertIn("Permitted verdicts: 'PASS', 'FAIL'", proc.stderr)
        self.assertNotIn("🛑 STOP TURN", proc.stdout)
        self.assertNotIn("🛑 STOP TURN", proc.stderr)

    def test_stop_turn_banner_directs_cc_missing_args_rejected(self):
        """
        [ERR-SNTZ-02] report-phase.sh rejects missing positional arguments with usage error on stderr,
        omits STOP TURN banner, and exits with non-zero code.
        """
        proc = subprocess.run(
            [str(self.script_path)],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertNotEqual(proc.returncode, 0, "CLI must exit with non-zero code on missing arguments")
        self.assertIn("Error: <phase> is required", proc.stderr)
        self.assertNotIn("🛑 STOP TURN", proc.stdout)
        self.assertNotIn("🛑 STOP TURN", proc.stderr)



class TestCodeReviewRemediationWindowAndSealing(unittest.TestCase):
    """
    [REMED-01] [REMED-02] Verification of the Evaluation In-Session Remediation Window
    and PASS Sealing Protocol in skills/code-review/SKILL.md Step 6.
    """

    def setUp(self):
        self.code_review_skill = REPO_ROOT / "skills" / "code-review" / "SKILL.md"

    def test_code_review_remediation_window_sealing(self):
        """
        [REMED-01] [REMED-02] Verifies that skills/code-review/SKILL.md formalizes:
        - In-session remediation window activation on FAIL advising operator to invoke /code-review --fix
          in the same session tab and remain within the remediation loop until clean verification is attained or circuit breaker triggers.
        - Immediate remediation window sealing on PASS verdict with concise 2-line confirmation (verdict and report path),
          explicit return directive to Command Center, strict suppression of subsequent attack surface evaluations
          or commands for /security-audit, /pr, or /retro, and immediate conclusion with Recommend-and-Stop.
        """
        self.assertTrue(self.code_review_skill.is_file(), "skills/code-review/SKILL.md must exist")
        content = self.code_review_skill.read_text(encoding="utf-8")

        # Must cite [REMED-01] and [REMED-02]
        self.assertIn("[REMED-01]", content, "skills/code-review/SKILL.md must reference scenario [REMED-01]")
        self.assertIn("[REMED-02]", content, "skills/code-review/SKILL.md must reference scenario [REMED-02]")

        # [REMED-01] In-session remediation window activation on FAIL
        self.assertIn("/code-review --fix", content, "skills/code-review/SKILL.md must reference /code-review --fix")
        self.assertTrue(
            "same session tab" in content.lower() or "same session" in content.lower(),
            "skills/code-review/SKILL.md must mandate running --fix in the same session tab",
        )
        self.assertTrue(
            "remediation loop" in content.lower(),
            "skills/code-review/SKILL.md must specify remaining within remediation loop",
        )
        self.assertTrue(
            "circuit breaker" in content.lower(),
            "skills/code-review/SKILL.md must specify circuit breaker exit condition for remediation loop",
        )

        # [REMED-02] Immediate remediation window sealing on PASS
        self.assertTrue(
            "seal" in content.lower(),
            "skills/code-review/SKILL.md must mandate sealing the remediation window upon PASS",
        )
        self.assertTrue(
            "2-line" in content.lower() or "two-line" in content.lower(),
            "skills/code-review/SKILL.md must mandate a concise 2-line confirmation displaying verdict and report path",
        )
        self.assertTrue(
            "command center" in content.lower(),
            "skills/code-review/SKILL.md must direct operator to return to Command Center",
        )
        self.assertTrue(
            "recommend-and-stop" in content.lower(),
            "skills/code-review/SKILL.md must mandate concluding turn under Recommend-and-Stop",
        )

        # [REMED-02] Strict suppression of phase advancement commands on PASS
        self.assertTrue(
            "/retro" in content,
            "skills/code-review/SKILL.md must explicitly prohibit emitting commands for /retro",
        )
        self.assertTrue(
            "without evaluating subsequent attack surfaces" in content.lower()
            or "must not evaluate subsequent attack surfaces" in content.lower(),
            "skills/code-review/SKILL.md must prohibit evaluating subsequent attack surfaces on PASS",
        )

    def test_code_review_excision_of_attack_surface_handoff(self):
        """
        [ERR-REMED-01] [EDGE-REMED-01] Verifies that skills/code-review/SKILL.md Step 6:
        - References scenarios [ERR-REMED-01] and [EDGE-REMED-01].
        - Completely excises Domain A/B attack surface matrix evaluation and 1-line execution
          handoff commands advancing to /security-audit or /pr.
        - Mandates that any attempt to autonomously evaluate Domain A/B attack surfaces or draft
          PR descriptions in the review tab must be rejected ([ERR-REMED-01]).
        - Restricts review session chat output strictly to the Command Center return instruction under
          Command Center Prompt Exclusivity ([EXCL-01], [EXCL-02], [BIFUR-02]).
        - Directly marks remediation window as sealed on initial clean PASS (zero findings), completely
          bypassing the remediation loop without executing --fix, emitting STOP TURN banner, and directing
          return to Command Center ([EDGE-REMED-01]).
        """
        self.assertTrue(self.code_review_skill.is_file(), "skills/code-review/SKILL.md must exist")
        content = self.code_review_skill.read_text(encoding="utf-8")

        # Must cite [ERR-REMED-01] and [EDGE-REMED-01]
        self.assertIn("[ERR-REMED-01]", content, "skills/code-review/SKILL.md must reference scenario [ERR-REMED-01]")
        self.assertIn("[EDGE-REMED-01]", content, "skills/code-review/SKILL.md must reference scenario [EDGE-REMED-01]")

        # [ERR-REMED-01] Excision of attack surface handoff commands
        self.assertNotIn("Advancing to /security-audit", content, "skills/code-review/SKILL.md must excise 'Advancing to /security-audit'")
        self.assertNotIn("Advancing directly to /pr", content, "skills/code-review/SKILL.md must excise 'Advancing directly to /pr'")
        self.assertNotIn("Dual-Domain Attack Surface Matrix", content, "skills/code-review/SKILL.md must excise Dual-Domain Attack Surface Matrix evaluation")

        # [ERR-REMED-01] Prohibition of execution handoff commands advancing to /security-audit or /pr
        self.assertTrue(
            "must not output execution handoff commands advancing to `/security-audit` or `/pr`" in content.lower()
            or "must not output execution handoff commands advancing to /security-audit or /pr" in content.lower(),
            "skills/code-review/SKILL.md must mandate agent must not output execution handoff commands advancing to /security-audit or /pr",
        )

        # [ERR-REMED-01] Rejection of autonomous attack surface evaluation or PR drafting in review tab
        self.assertTrue(
            "domain a/b attack surfaces" in content.lower() and "rejected" in content.lower(),
            "skills/code-review/SKILL.md must mandate that any attempt to evaluate Domain A/B attack surfaces in review tab is rejected",
        )

        # [ERR-REMED-01] Restrict chat output strictly to Command Center return instruction
        self.assertTrue(
            "restricted to the command center return instruction" in content.lower()
            or "restricted to command center return" in content.lower(),
            "skills/code-review/SKILL.md must restrict chat output to Command Center return instruction",
        )

        # [EDGE-REMED-01] Clean initial evaluation bypassing remediation loop directly to sealed state
        self.assertTrue(
            "bypassing the remediation loop completely" in content.lower()
            or "completely bypassing the remediation loop" in content.lower(),
            "skills/code-review/SKILL.md must specify bypassing the remediation loop on initial clean PASS",
        )
        self.assertTrue(
            "without executing `--fix`" in content or "without executing --fix" in content,
            "skills/code-review/SKILL.md must specify sealing without executing --fix on initial clean PASS",
        )



class TestPrTerminationDirectiveAndMultiTurnHygiene(unittest.TestCase):
    """
    [EDGE-BIFUR-01] [EDGE-BIFUR-02] Verification of Multi-Turn Worker Termination Hygiene
    and PR Post-Publish Directive.
    """

    def setUp(self):
        self.pr_skill_path = REPO_ROOT / "skills" / "pr" / "SKILL.md"
        self.implement_skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.guardrails_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        self.prompt_discipline_path = REPO_ROOT / "rules" / "prompt-engineering-discipline.md"

    def test_pr_termination_directive_and_multi_turn_hygiene(self):
        """
        [EDGE-BIFUR-01] [EDGE-BIFUR-02] Verifies that:
        - Multi-turn worker termination hygiene ([EDGE-BIFUR-01]) is codified in skills/implement/SKILL.md,
          rules/gemini-behavior-guardrails.md, and rules/prompt-engineering-discipline.md:
          worker sessions undergoing multiple turns must not synthesize retroactive or predictive summaries
          of subsequent tickets, concluding strictly with the 2-line status confirmation and Command Center return instruction.
        - Post-publish completion directive in skills/pr/SKILL.md ([EDGE-BIFUR-02]) and rules/gemini-behavior-guardrails.md:
          post-publish outputs PR URL and branch name, instructs operator to return to Command Center session to report
          PR publication or proceed with workflow archival, strictly forbids autonomously evaluating or recommending
          Phase 8 (/retro) starter prompts, and concludes immediately with Recommend-and-Stop.
        """
        # 1. Verify skills/pr/SKILL.md [EDGE-BIFUR-02]
        self.assertTrue(self.pr_skill_path.is_file(), "skills/pr/SKILL.md must exist")
        pr_content = self.pr_skill_path.read_text(encoding="utf-8")
        self.assertIn("[EDGE-BIFUR-02]", pr_content, "skills/pr/SKILL.md must reference scenario [EDGE-BIFUR-02]")
        self.assertTrue(
            "url" in pr_content.lower() and "branch" in pr_content.lower(),
            "skills/pr/SKILL.md post-publish must output published PR URL and branch",
        )
        self.assertTrue(
            "command center" in pr_content.lower(),
            "skills/pr/SKILL.md post-publish must direct return to Command Center",
        )
        self.assertTrue(
            "archival" in pr_content.lower() or "workflow archival" in pr_content.lower(),
            "skills/pr/SKILL.md post-publish must reference workflow archival",
        )
        self.assertTrue(
            "/retro" in pr_content,
            "skills/pr/SKILL.md post-publish must explicitly prohibit evaluating or recommending /retro prompts",
        )
        self.assertTrue(
            "recommend-and-stop" in pr_content.lower(),
            "skills/pr/SKILL.md post-publish must mandate concluding with Recommend-and-Stop",
        )

        # 2. Verify skills/implement/SKILL.md [EDGE-BIFUR-01]
        self.assertTrue(self.implement_skill_path.is_file(), "skills/implement/SKILL.md must exist")
        imp_content = self.implement_skill_path.read_text(encoding="utf-8")
        self.assertIn("[EDGE-BIFUR-01]", imp_content, "skills/implement/SKILL.md must reference scenario [EDGE-BIFUR-01]")
        self.assertTrue(
            "subsequent tickets" in imp_content.lower(),
            "skills/implement/SKILL.md must forbid synthesizing summaries of subsequent tickets",
        )
        self.assertTrue(
            "multi-turn" in imp_content.lower(),
            "skills/implement/SKILL.md must document multi-turn worker termination hygiene",
        )

        # 3. Verify rules/gemini-behavior-guardrails.md [EDGE-BIFUR-01] and [EDGE-BIFUR-02]
        self.assertTrue(self.guardrails_path.is_file(), "rules/gemini-behavior-guardrails.md must exist")
        guard_content = self.guardrails_path.read_text(encoding="utf-8")
        self.assertIn("[EDGE-BIFUR-01]", guard_content, "rules/gemini-behavior-guardrails.md must reference [EDGE-BIFUR-01]")
        self.assertIn("[EDGE-BIFUR-02]", guard_content, "rules/gemini-behavior-guardrails.md must reference [EDGE-BIFUR-02]")
        self.assertTrue(
            "/retro" in guard_content,
            "rules/gemini-behavior-guardrails.md must prohibit Phase 8 /retro recommendation from PR session",
        )

        # 4. Verify rules/prompt-engineering-discipline.md [EDGE-BIFUR-01]
        self.assertTrue(self.prompt_discipline_path.is_file(), "rules/prompt-engineering-discipline.md must exist")
        prompt_content = self.prompt_discipline_path.read_text(encoding="utf-8")
        self.assertIn("[EDGE-BIFUR-01]", prompt_content, "rules/prompt-engineering-discipline.md must reference [EDGE-BIFUR-01]")
        self.assertTrue(
            "subsequent tickets" in prompt_content.lower(),
            "rules/prompt-engineering-discipline.md must forbid summaries of subsequent tickets",
        )


class TestReportPhaseStartClaimProtocol(unittest.TestCase):
    """
    [PHASE-START-01] [EDGE-PHASE-START-01]
    Tests for Phase Start Claim Protocol via ./scripts/report-phase.sh <phase> --start
    and scripts/internal/report_phase.py#report_phase_atomic(..., start=True).
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "report-phase.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "report_phase.py"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)

        self.feature_slug = "test-phase-start-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        (self.issues_dir / "01-core.md").write_text(
            "# 01: Core\n\n**Status:** resolved\n**Blocked by:** None\n",
            encoding="utf-8",
        )

        self.session_data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": "conv-cc-start-01",
            "createdAt": "2026-11-11T10:00:00Z",
            "activePhase": "implementation",
            "fixLoopCount": 0,
            "reviewedCommits": [],
        }
        (self.feature_dir / "session.json").write_text(
            json.dumps(self.session_data, indent=2) + "\n", encoding="utf-8"
        )

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_phase_start_usage_in_help(self):
        """[PHASE-START-01] Verifies --start is documented in report-phase.sh --help."""
        proc = subprocess.run(
            [str(self.script_path), "--help"],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("--start", proc.stdout)

    def test_phase_start_missing_phase_error(self):
        """[PHASE-START-01] Verifies report-phase.sh --start without <phase> exits non-zero."""
        proc = subprocess.run(
            [str(self.script_path), "--start"],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Error: <phase> is required", proc.stderr)

    def test_phase_start_01_code_review_claim(self):
        """
        [PHASE-START-01] GIVEN resolved Phase 4 tickets and code-review readiness,
        WHEN ./scripts/report-phase.sh code-review --start executes,
        THEN it transitions Phase 5 to '🟡 in-progress' in state.json and task-graph.md,
        sets activePhase in state.json, and exits cleanly with code 0.
        """
        tg_path = self.feature_dir / "task-graph.md"
        proc = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"report-phase.sh --start failed (exit {proc.returncode}):\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}",
        )

        # 1. Verify task-graph.md has transitioned to 🟡 in-progress
        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", updated_tg)
        self.assertNotIn("⏳ ready-for-review", updated_tg)
        # Verify subsequent phases remain pending
        self.assertIn("| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⬜ pending |", updated_tg)

        # 2. Verify state.json activePhase updated to 'code-review'
        state_data = json.loads((self.feature_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data.get("activePhase"), "code-review")
        self.assertEqual(state_data["phases"]["5"]["status"], "🟡 in-progress")

    def test_phase_start_01_security_audit_claim(self):
        """
        [PHASE-START-01] GIVEN code-review completed in state.json/session.json,
        WHEN ./scripts/report-phase.sh security-audit --start executes,
        THEN it transitions Phase 6 to '🟡 in-progress' in state.json and task-graph.md.
        """
        self.session_data["phaseOverrides"] = {"5": "✅ completed"}
        (self.feature_dir / "session.json").write_text(
            json.dumps(self.session_data, indent=2) + "\n", encoding="utf-8"
        )
        tg_path = self.feature_dir / "task-graph.md"

        proc = subprocess.run(
            [
                str(self.script_path),
                "security-audit",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"report-phase.sh --start failed (exit {proc.returncode}):\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}",
        )

        # 1. Verify task-graph.md has transitioned to 🟡 in-progress
        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 6 | Semantic Security Audit (optional / attack-surface dependent) | 🟡 in-progress |", updated_tg)
        self.assertNotIn("⏳ ready-for-audit", updated_tg)
        self.assertIn("| 5 | Two-Axis Code Review | ✅ completed |", updated_tg)

        # 2. Verify state.json activePhase updated to 'security-audit'
        state_data = json.loads((self.feature_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data.get("activePhase"), "security-audit")
        self.assertEqual(state_data["phases"]["6"]["status"], "🟡 in-progress")

    def test_edge_phase_start_01_idempotent_repeated_claim(self):
        """
        [EDGE-PHASE-START-01] GIVEN <phase> is already marked '🟡 in-progress' in state.json,
        WHEN ./scripts/report-phase.sh <phase> --start is executed repeatedly,
        THEN it preserves the existing state without corrupting markdown tables or duplicating rows
        and exits cleanly with code 0.
        """
        self.session_data["phaseOverrides"] = {"5": "🟡 in-progress"}
        (self.feature_dir / "session.json").write_text(
            json.dumps(self.session_data, indent=2) + "\n", encoding="utf-8"
        )
        tg_path = self.feature_dir / "task-graph.md"

        # Execute 3 times repeatedly
        for i in range(3):
            proc = subprocess.run(
                [
                    str(self.script_path),
                    "code-review",
                    "--start",
                    "--root",
                    str(self.test_root),
                    "--feature-dir",
                    str(self.feature_dir),
                ],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Repeated execution {i+1} failed with exit code {proc.returncode}:\n{proc.stderr}",
            )
            self.assertIn("already in-progress", proc.stdout.lower())

        # Verify task-graph.md preserves single Phase 5 row and valid structure
        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertEqual(updated_tg.count("| 5 | Two-Axis Code Review |"), 1)
        self.assertIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", updated_tg)

        # Verify state.json remains valid
        state_data = json.loads((self.feature_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data.get("activePhase"), "code-review")

    def test_phase_start_01_python_api_direct(self):
        """
        [PHASE-START-01] Validates report_phase_atomic direct Python invocation with start=True.
        """
        from scripts.internal.report_phase import report_phase_atomic

        tg_path = self.feature_dir / "task-graph.md"

        res = report_phase_atomic(
            phase="code-review",
            start=True,
            feature_dir=self.feature_dir,
            root_dir=self.test_root,
        )
        self.assertEqual(res.exit_code, 0, f"report_phase_atomic failed: {res.message}")
        self.assertIn("transitioned to '🟡 in-progress'", res.message)

        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", updated_tg)
        self.assertNotIn("⏳ ready-for-review", updated_tg)

    def test_runbook_integration_step_1_phase_start_claim(self):
        """
        [REPT-01] [PHASE-START-01] Verifies that Step 1 of evaluation skill runbooks
        (skills/code-review/SKILL.md and skills/security-audit/SKILL.md)
        integrates the Phase Start Claim Protocol (agy-matt report <phase> --start).
        """
        cr_content = (REPO_ROOT / "skills" / "code-review" / "SKILL.md").read_text(encoding="utf-8")
        sec_content = (REPO_ROOT / "skills" / "security-audit" / "SKILL.md").read_text(encoding="utf-8")

        # 1. Assert Step 1 in code-review/SKILL.md defines phase start claim
        self.assertIn("Step 1:", cr_content)
        self.assertIn("Phase Start Claim Protocol", cr_content)
        self.assertIn("agy-matt report code-review --start", cr_content)
        self.assertIn("[PHASE-START-01]", cr_content)

        # 2. Assert Step 1 in security-audit/SKILL.md defines phase start claim
        self.assertIn("Step 1:", sec_content)
        self.assertIn("Phase Start Claim Protocol", sec_content)
        self.assertIn("agy-matt report security-audit --start", sec_content)
        self.assertIn("[PHASE-START-01]", sec_content)


class TestReportPhaseStartPrerequisites(unittest.TestCase):
    """
    [ERR-PHASE-START-01] [ERR-PHASE-START-INVALID-PHASE]
    Tests prerequisite and argument schema validation for phase start claims:
    - Rejects --start on 'code-review' when Phase 4 tickets remain unresolved.
    - Rejects --start on 'security-audit' when 'code-review' has not cleared with PASS.
    - Rejects --start on 'pr' when 'security-audit' has not cleared with PASS or bypassed.
    - Rejects --start with invalid phase identifiers (to-tickets, implementation, invalid-phase).
    - Preserves on-disk state (task-graph.md and session.json) without corruption on rejection.
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "report-phase.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "report_phase.py"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)

        self.feature_slug = "test-prereq-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)

        self.session_data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": "conv-cc-prereq-01",
            "createdAt": "2026-11-11T10:00:00Z",
            "activePhase": "implementation",
            "fixLoopCount": 0,
            "reviewedCommits": [],
        }
        (self.feature_dir / "session.json").write_text(
            json.dumps(self.session_data, indent=2) + "\n", encoding="utf-8"
        )

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_phase_start_prerequisites_code_review_rejected_when_tickets_unresolved(self):
        """
        [ERR-PHASE-START-01] Rejects 'code-review --start' when Phase 4 tickets in issues/ remain unresolved.
        """
        issues_dir = self.feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)
        (issues_dir / "01-core.md").write_text(
            "# 01: Core\n**Status:** in-progress\n**Blocked by:** None\n**Context:** ctx\n**Seam:** seam\n**Verification:** ver\n**Guardrails:** g\n",
            encoding="utf-8",
        )
        (issues_dir / "02-cli.md").write_text(
            "# 02: CLI\n**Status:** resolved\n**Blocked by:** 01\n**Context:** ctx\n**Seam:** seam\n**Verification:** ver\n**Guardrails:** g\n",
            encoding="utf-8",
        )
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 4 | Test-Driven Implementation Swarm | 🟡 in-progress (1/2 resolved) | `/implement` | Code |\n"
            "| 5 | Two-Axis Code Review | ⏳ ready-for-review | `/code-review` | `code-review.md` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        proc = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Phase 4 tickets remain unresolved", proc.stderr)
        self.assertIn("01", proc.stderr)

        # Verify task-graph.md uncorrupted
        self.assertEqual(tg_path.read_text(encoding="utf-8"), tg_content)

        # Verify session.json unmodified
        session_data = json.loads((self.feature_dir / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session_data.get("activePhase"), "implementation")

    def test_phase_start_prerequisites_code_review_rejected_when_task_graph_pending(self):
        """
        [ERR-PHASE-START-01] Rejects 'code-review --start' when no Phase 4 tickets exist in state.json/issues/,
        ignoring any stale task-graph.md rows.
        """
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 4 | Test-Driven Implementation Swarm | 🟡 in-progress | `/implement` | Code |\n"
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `code-review.md` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        proc = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("no tickets found in Phase 4", proc.stderr)
        self.assertEqual(tg_path.read_text(encoding="utf-8"), tg_content)

    def test_phase_start_prerequisites_security_audit_rejected_when_code_review_not_passed(self):
        """
        [ERR-PHASE-START-01] Rejects 'security-audit --start' when 'code-review' has not cleared with PASS.
        """
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 5 | Two-Axis Code Review | ⏳ ready-for-review | `/code-review` | `code-review.md` |\n"
            "| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⬜ pending | `/security-audit` | `security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | PR |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        proc = subprocess.run(
            [
                str(self.script_path),
                "security-audit",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("'code-review' has not cleared with PASS", proc.stderr)
        self.assertEqual(tg_path.read_text(encoding="utf-8"), tg_content)

    def test_phase_start_prerequisites_pr_rejected_when_security_audit_not_cleared(self):
        """
        [ERR-PHASE-START-01] Rejects 'pr --start' when upstream evaluation prerequisites are not cleared.
        """
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 5 | Two-Axis Code Review | ✅ completed | `/code-review` | `code-review.md` |\n"
            "| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⏳ ready-for-audit | `/security-audit` | `security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | PR |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        self.session_data["phaseOverrides"] = {"5": "✅ completed", "6": "🟡 in-progress"}
        (self.feature_dir / "session.json").write_text(
            json.dumps(self.session_data, indent=2) + "\n", encoding="utf-8"
        )

        proc = subprocess.run(
            [
                str(self.script_path),
                "pr",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("security-audit", proc.stderr)
        self.assertEqual(tg_path.read_text(encoding="utf-8"), tg_content)

    def test_phase_start_prerequisites_pr_allowed_when_security_audit_passed(self):
        """
        [ERR-PHASE-START-01] Allows 'pr --start' when 'security-audit' cleared with PASS in state.json/session.json.
        """
        issues_dir = self.feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)
        (issues_dir / "01-core.md").write_text("# 01: Core\n\n**Status:** resolved\n", encoding="utf-8")
        self.session_data["phaseOverrides"] = {"5": "✅ completed", "6": "✅ completed"}
        (self.feature_dir / "session.json").write_text(
            json.dumps(self.session_data, indent=2) + "\n", encoding="utf-8"
        )
        tg_path = self.feature_dir / "task-graph.md"

        proc = subprocess.run(
            [
                str(self.script_path),
                "pr",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}")
        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 7 | Pull Request & Sync | 🟡 in-progress |", updated_tg)
        state_data = json.loads((self.feature_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data.get("activePhase"), "pr")

    def test_phase_start_prerequisites_pr_allowed_when_security_audit_bypassed(self):
        """
        [ERR-PHASE-START-01] Allows 'pr --start' when 'security-audit' was bypassed.
        """
        issues_dir = self.feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)
        (issues_dir / "01-core.md").write_text("# 01: Core\n\n**Status:** resolved\n", encoding="utf-8")
        self.session_data["auditBypassed"] = True
        self.session_data["phaseOverrides"] = {"5": "✅ completed", "6": "⏭️ bypassed"}
        (self.feature_dir / "session.json").write_text(
            json.dumps(self.session_data, indent=2) + "\n", encoding="utf-8"
        )
        tg_path = self.feature_dir / "task-graph.md"

        proc = subprocess.run(
            [
                str(self.script_path),
                "pr",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}")
        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 7 | Pull Request & Sync | 🟡 in-progress |", updated_tg)
        state_data = json.loads((self.feature_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data.get("activePhase"), "pr")

    def test_phase_start_prerequisites_invalid_phase_rejected(self):
        """
        [ERR-PHASE-START-INVALID-PHASE] Rejects invalid phase identifiers with actionable error on stderr.
        """
        for invalid_p in ["to-tickets", "implementation", "invalid-phase"]:
            proc = subprocess.run(
                [
                    str(self.script_path),
                    invalid_p,
                    "--start",
                    "--root",
                    str(self.test_root),
                    "--feature-dir",
                    str(self.feature_dir),
                ],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(f"Invalid evaluation phase '{invalid_p}'", proc.stderr)
            self.assertIn("Permitted phases:", proc.stderr)

    def test_phase_start_prerequisites_python_api_direct(self):
        """
        [ERR-PHASE-START-01] Validates report_phase_atomic direct Python prerequisite rejection.
        """
        from scripts.internal.report_phase import report_phase_atomic

        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            "| 5 | Two-Axis Code Review | ⏳ ready-for-review | `/code-review` | `code-review.md` |\n"
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `security-audit.md` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        res = report_phase_atomic(
            phase="security-audit",
            start=True,
            feature_dir=self.feature_dir,
            root_dir=self.test_root,
        )
        self.assertEqual(res.exit_code, 1)
        self.assertIn("'code-review' has not cleared with PASS", res.message)
        # Verify task-graph.md remains uncorrupted
        self.assertEqual(tg_path.read_text(encoding="utf-8"), tg_content)


class TestPhaseCascadeAndLockResilience(unittest.TestCase):
    """
    [PHASE-PASS-01] [EDGE-PHASE-START-LOCK]
    Tests downstream evaluation readiness cascades on PASS verdicts
    and file I/O / Git lock contention resilience during --start and atomic phase reporting.
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "report-phase.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "report_phase.py"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)

        # Initialize mock git repository with an initial commit
        subprocess.run(["git", "init", "-q"], cwd=str(self.test_root), check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.test_root), check=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(self.test_root), check=True)
        subprocess.run(["git", "commit", "--allow-empty", "-q", "-m", "chore: init"], cwd=str(self.test_root), check=True)
        self.head_sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(self.test_root), text=True
        ).strip()

        self.feature_slug = "test-cascade-feature"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)

        # Create issues/ dir with resolved ticket so Phase 4 prerequisite is cleanly satisfied
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        (self.issues_dir / "01-core.md").write_text(
            f"# 01: Core\n**Status:** resolved\n**Blocked by:** None\n**Context:** ctx\n**Seam:** seam\n**Verification:** ver\n**Guardrails:** g\n**Verified Commit:** {self.head_sha}\n",
            encoding="utf-8",
        )

        self.session_data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": "conv-cc-cascade-01",
            "createdAt": "2026-11-11T10:00:00Z",
            "activePhase": "code-review",
            "fixLoopCount": 0,
            "reviewedCommits": [self.head_sha],
            "phaseOverrides": {},
        }
        (self.feature_dir / "session.json").write_text(
            json.dumps(self.session_data, indent=2) + "\n", encoding="utf-8"
        )

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_phase_cascade_01_code_review_pass_cascades_to_ready_for_audit(self):
        """
        [PHASE-PASS-01] GIVEN Phase 5 (code-review) completing with verdict PASS,
        WHEN report-phase.sh code-review PASS is executed,
        THEN Phase 5 is marked '✅ completed' and Phase 6 cascades to '⏳ ready-for-audit' in task-graph.md
        and session.json phaseOverrides reflects both states.
        """
        tg_path = self.feature_dir / "task-graph.md"

        proc = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "PASS",
                "--summary",
                "Standards and Spec fully verified",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"Command failed: {proc.stderr}")

        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 5 | Two-Axis Code Review | ✅ completed |", updated_tg)
        self.assertIn("⏳ ready-for-audit", updated_tg)
        self.assertIn("| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⏳ ready-for-audit |", updated_tg)
        self.assertIn("| 7 | Pull Request & Sync | ⏳ ready-for-pr |", updated_tg)

        state_data = json.loads((self.feature_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data["phases"]["5"]["status"], "✅ completed")
        self.assertEqual(state_data["phases"]["6"]["status"], "⏳ ready-for-audit")

    def test_phase_cascade_02_security_audit_pass_cascades_to_ready_for_pr(self):
        """
        [PHASE-PASS-01] GIVEN Phase 6 (security-audit) completing with verdict PASS,
        WHEN report-phase.sh security-audit PASS is executed,
        THEN Phase 6 is marked '✅ completed' and Phase 7 cascades to '⏳ ready-for-pr' in state.json and task-graph.md.
        """
        self.session_data["phaseOverrides"] = {"5": "✅ completed", "6": "🟡 in-progress"}
        (self.feature_dir / "session.json").write_text(
            json.dumps(self.session_data, indent=2) + "\n", encoding="utf-8"
        )
        tg_path = self.feature_dir / "task-graph.md"

        proc = subprocess.run(
            [
                str(self.script_path),
                "security-audit",
                "PASS",
                "--summary",
                "0 Critical, 0 High findings across all attack surfaces",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"Command failed: {proc.stderr}")

        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 5 | Two-Axis Code Review | ✅ completed |", updated_tg)
        self.assertIn("| 6 | Semantic Security Audit (optional / attack-surface dependent) | ✅ completed |", updated_tg)
        self.assertIn("⏳ ready-for-pr", updated_tg)
        self.assertIn("| 7 | Pull Request & Sync | ⏳ ready-for-pr |", updated_tg)

        state_data = json.loads((self.feature_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data["phases"]["6"]["status"], "✅ completed")
        self.assertEqual(state_data["phases"]["7"]["status"], "⏳ ready-for-pr")

    def test_phase_cascade_03_pr_pass_marks_pr_completed(self):
        """
        [PHASE-PASS-01] GIVEN Phase 7 (pr) completing with verdict PASS,
        WHEN report-phase.sh pr PASS is executed,
        THEN Phase 7 is marked '✅ completed' in task-graph.md and state.json.
        """
        self.session_data["phaseOverrides"] = {"5": "✅ completed", "6": "✅ completed", "7": "🟡 in-progress"}
        (self.feature_dir / "session.json").write_text(
            json.dumps(self.session_data, indent=2) + "\n", encoding="utf-8"
        )
        tg_path = self.feature_dir / "task-graph.md"

        proc = subprocess.run(
            [
                str(self.script_path),
                "pr",
                "PASS",
                "--summary",
                "PR created and synchronized with upstream",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc.returncode, 0, f"Command failed: {proc.stderr}")

        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 7 | Pull Request & Sync | ✅ completed |", updated_tg)

        state_data = json.loads((self.feature_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data["phases"]["7"]["status"], "✅ completed")

    def test_phase_cascade_04_git_lock_during_start_traps_error(self):
        """
        [EDGE-PHASE-START-LOCK] GIVEN an active Git lock (.git/index.lock),
        WHEN ./scripts/report-phase.sh <phase> --start is executed,
        THEN it traps the error safely, exits with non-zero code, outputs structured diagnostic,
        and task-graph.md remains untruncated and unmutated.
        """
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## Stage III: Verification & Delivery (Evaluation Pipeline)\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            f"| 5 | Two-Axis Code Review | ⏳ ready-for-review | `/code-review` | `.scratch/{self.feature_slug}/code-review.md` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        # Create active index.lock
        lock_file = self.test_root / ".git" / "index.lock"
        lock_file.write_text("locked", encoding="utf-8")

        proc = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("index.lock", proc.stderr)
        self.assertIn("Repository state preserved", proc.stderr)

        # Assert task-graph.md is not truncated or corrupted
        self.assertEqual(tg_path.read_text(encoding="utf-8"), tg_content)

    def test_phase_cascade_05_git_lock_during_report_verdict_traps_error(self):
        """
        [EDGE-PHASE-START-LOCK] GIVEN an active Git lock (.git/index.lock),
        WHEN ./scripts/report-phase.sh <phase> PASS is executed,
        THEN it traps the lock contention safely, exits with non-zero code, outputs structured diagnostic,
        and does NOT mark the phase as PASS in task-graph.md or session.json.
        """
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## Stage III: Verification & Delivery (Evaluation Pipeline)\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            f"| 5 | Two-Axis Code Review | 🟡 in-progress | `/code-review` | `.scratch/{self.feature_slug}/code-review.md` |\n"
            f"| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⬜ pending | `/security-audit` | `.scratch/{self.feature_slug}/security-audit.md` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        # Create active index.lock
        lock_file = self.test_root / ".git" / "index.lock"
        lock_file.write_text("locked", encoding="utf-8")

        proc = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "PASS",
                "--summary",
                "Passing checks",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("index.lock", proc.stderr)

        # Assert Phase 5 is NOT marked completed and Phase 6 is NOT cascaded
        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertEqual(updated_tg, tg_content)

    def test_phase_cascade_06_io_failure_during_start_traps_error(self):
        """
        [EDGE-PHASE-START-LOCK] GIVEN a filesystem I/O error during --start,
        WHEN report_phase_atomic is called with start=True,
        THEN it traps the error safely, exits non-zero, outputs structured error diagnostic,
        and task-graph.md remains untruncated.
        """
        from scripts.internal.report_phase import report_phase_atomic

        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            f"| 5 | Two-Axis Code Review | ⏳ ready-for-review | `/code-review` | `code-review.md` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        with patch.object(Path, "replace", side_effect=OSError("Disk write error")):
            with patch.object(Path, "write_text", side_effect=OSError("Permission denied on write")):
                res = report_phase_atomic(
                    phase="code-review",
                    start=True,
                    feature_dir=self.feature_dir,
                    root_dir=self.test_root,
                )
                self.assertNotEqual(res.exit_code, 0)
                self.assertIn("Filesystem IO error", res.message)
                self.assertIn("[EDGE-PHASE-START-LOCK]", res.message)

    def test_edge_rept_lock_git_lock_during_remediated_verdict_traps_error(self):
        """
        [EDGE-REPT-LOCK] GIVEN an active Git lock file (.git/index.lock) during phase verdict reporting with --remediated,
        WHEN ./scripts/report-phase.sh <phase> PASS executes,
        THEN it traps the lock safely, rejects PASS, logs structured diagnostic [ERR-REMED-03],
        and preserves repository state without corruption.
        """
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## Stage III: Verification & Delivery (Evaluation Pipeline)\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            f"| 5 | Two-Axis Code Review | 🟡 in-progress | `/code-review` | `.scratch/{self.feature_slug}/code-review.md` |\n"
            f"| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⬜ pending | `/security-audit` | `.scratch/{self.feature_slug}/security-audit.md` |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        initial_session = (self.feature_dir / "session.json").read_text(encoding="utf-8")

        # Create active index.lock
        lock_file = self.test_root / ".git" / "index.lock"
        lock_file.write_text("locked", encoding="utf-8")

        proc = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "PASS",
                "--summary",
                "Remediated review violations",
                "--remediated",
                "--commit-sha",
                self.head_sha,
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("index.lock", proc.stderr)
        self.assertIn("Repository state preserved", proc.stderr)

        # Assert Phase 5 is NOT marked completed and Phase 6 is NOT cascaded
        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertEqual(updated_tg, tg_content)

        # Assert session.json was preserved without marking PASS or adding remediation commit
        updated_session = (self.feature_dir / "session.json").read_text(encoding="utf-8")
        self.assertEqual(updated_session, initial_session)

    def test_rept_01_step_1_start_claim_and_subsequent_verdict_reporting(self):
        """
        [REPT-01] GIVEN an evaluation session (/code-review or /security-audit),
        WHEN Step 1 executes ./scripts/report-phase.sh <phase> --start,
        THEN it validates arguments and marks the phase 🟡 in-progress on disk,
        and subsequent verdict reporting executes with STOP TURN banner enforcement without network IPC.
        """
        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## Stage III: Verification & Delivery (Evaluation Pipeline)\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            f"| 5 | Two-Axis Code Review | ⏳ ready-for-review | `/code-review` | `.scratch/{self.feature_slug}/code-review.md` |\n"
            f"| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⬜ pending | `/security-audit` | `.scratch/{self.feature_slug}/security-audit.md` |\n"
            f"| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        pre_start_session = {**self.session_data, "activePhase": "implementation"}
        (self.feature_dir / "session.json").write_text(
            json.dumps(pre_start_session, indent=2) + "\n", encoding="utf-8"
        )

        # Step 1: Execute report-phase.sh code-review --start
        proc_start = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_start.returncode, 0, f"Start claim failed: {proc_start.stderr}")
        self.assertIn("Phase 'code-review' transitioned to '🟡 in-progress'", proc_start.stdout)

        # Assert task-graph.md has Phase 5 as 🟡 in-progress
        tg_after_start = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", tg_after_start)

        # Step 2: Subsequent verdict reporting executes with STOP TURN banner enforcement without network IPC
        proc_verdict = subprocess.run(
            [
                str(self.script_path),
                "code-review",
                "PASS",
                "--summary",
                "Review verified clean",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_verdict.returncode, 0, f"Verdict reporting failed: {proc_verdict.stderr}")
        self.assertIn("🛑 STOP TURN: Phase evaluation complete.", proc_verdict.stdout)
        self.assertIn("Phase: code-review | Verdict: PASS", proc_verdict.stdout)
        self.assertIn("Return to the Command Center (CC) session to report this result.", proc_verdict.stdout)
        self.assertIn("Conclude your turn immediately with Recommend-and-Stop.", proc_verdict.stdout)

        # Assert task-graph.md cascaded Phase 6 to ⏳ ready-for-audit
        tg_after_verdict = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 5 | Two-Axis Code Review | ✅ completed |", tg_after_verdict)
        self.assertIn("| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⏳ ready-for-audit |", tg_after_verdict)

        # Step 3: Security-audit --start and subsequent PASS verdict
        proc_sec_start = subprocess.run(
            [
                str(self.script_path),
                "security-audit",
                "--start",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_sec_start.returncode, 0, f"Security-audit start claim failed: {proc_sec_start.stderr}")
        self.assertIn("Phase 'security-audit' transitioned to '🟡 in-progress'", proc_sec_start.stdout)

        tg_sec_started = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 6 | Semantic Security Audit (optional / attack-surface dependent) | 🟡 in-progress |", tg_sec_started)

        proc_sec_verdict = subprocess.run(
            [
                str(self.script_path),
                "security-audit",
                "PASS",
                "--summary",
                "Zero vulnerabilities detected",
                "--root",
                str(self.test_root),
                "--feature-dir",
                str(self.feature_dir),
            ],
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        self.assertEqual(proc_sec_verdict.returncode, 0, f"Security-audit verdict reporting failed: {proc_sec_verdict.stderr}")
        self.assertIn("🛑 STOP TURN: Phase evaluation complete.", proc_sec_verdict.stdout)
        self.assertIn("Phase: security-audit | Verdict: PASS", proc_sec_verdict.stdout)

        tg_final = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 6 | Semantic Security Audit (optional / attack-surface dependent) | ✅ completed |", tg_final)
        self.assertIn("| 7 | Pull Request & Sync | ⏳ ready-for-pr |", tg_final)

    def test_edge_phase_start_race_concurrent_start_claims_atomic_safety(self):
        """
        [EDGE-PHASE-START-RACE] GIVEN two concurrent evaluation sessions attempting to execute
        ./scripts/report-phase.sh <phase> --start simultaneously for the same feature,
        WHEN atomic file replacement executes against .scratch/<feature-slug>/task-graph.md
        using temporary files with unique process IDs and random UUIDs,
        THEN both processes exit cleanly with exit code 0,
        and task-graph.md reflects '🟡 in-progress' without line corruption, truncated tables, or lost phase rows.
        """
        import concurrent.futures
        from scripts.internal.report_phase import report_phase_atomic

        tg_content = (
            f"# Task Graph: {self.feature_slug}\n\n"
            "## Stage III: Verification & Delivery (Evaluation Pipeline)\n"
            "| # | Phase | Status | Command | Deliverable |\n"
            "| :-: | :--- | :---: | :--- | :--- |\n"
            f"| 5 | Two-Axis Code Review | ⏳ ready-for-review | `/code-review` | `.scratch/{self.feature_slug}/code-review.md` |\n"
            f"| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⬜ pending | `/security-audit` | `.scratch/{self.feature_slug}/security-audit.md` |\n"
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |\n"
        )
        tg_path = self.feature_dir / "task-graph.md"
        tg_path.write_text(tg_content, encoding="utf-8")

        def run_cli_start():
            return subprocess.run(
                [
                    str(self.script_path),
                    "code-review",
                    "--start",
                    "--root",
                    str(self.test_root),
                    "--feature-dir",
                    str(self.feature_dir),
                ],
                capture_output=True,
                text=True,
                timeout=15.0,
            )

        # Exercise concurrent execution using ThreadPoolExecutor across multiple workers
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(run_cli_start) for _ in range(4)]
            results = [f.result() for f in futures]

        for idx, res in enumerate(results):
            self.assertEqual(res.returncode, 0, f"Worker {idx} failed with stderr: {res.stderr}")

        # Assert task-graph.md reflects 🟡 in-progress and is uncorrupted
        updated_tg = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", updated_tg)
        self.assertIn("| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⬜ pending |", updated_tg)
        self.assertIn("| 7 | Pull Request & Sync | ⬜ pending |", updated_tg)

        # Verify no corrupted lines, truncated tables, or lost phase rows
        table_rows = [
            line.strip()
            for line in updated_tg.splitlines()
            if line.strip().startswith("|") and not line.strip().startswith("| :-")
        ]
        self.assertGreaterEqual(len(table_rows), 4)  # header + 3 phase rows
        self.assertTrue(any("| 5 |" in r and "🟡 in-progress" in r for r in table_rows))
        self.assertTrue(any("| 6 |" in r and "⬜ pending" in r for r in table_rows))
        self.assertTrue(any("| 7 |" in r and "⬜ pending" in r for r in table_rows))

        # Assert state.json activePhase reflects code-review and phase 5 reflects 🟡 in-progress
        state_data = json.loads((self.feature_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_data.get("activePhase"), "code-review")
        self.assertEqual(state_data["phases"]["5"]["status"], "🟡 in-progress")

        # Also exercise direct Python report_phase_atomic concurrent calls
        tg_path.write_text(tg_content, encoding="utf-8")
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            py_futures = [
                executor.submit(
                    report_phase_atomic,
                    phase="code-review",
                    start=True,
                    root_dir=self.test_root,
                    feature_dir=self.feature_dir,
                )
                for _ in range(4)
            ]
            py_results = [f.result() for f in py_futures]

        for idx, res in enumerate(py_results):
            self.assertEqual(res.exit_code, 0, f"Python worker {idx} failed: {res.message}")

        updated_tg_py = tg_path.read_text(encoding="utf-8")
        self.assertIn("| 5 | Two-Axis Code Review | 🟡 in-progress |", updated_tg_py)

    def test_report_phase_immune_to_preimported_consumer_scripts(self) -> None:
        """[MOD-RT-01] Ensures consumer workspace scripts/ cannot shadow report_phase.py imports."""
        report_script = REPO_ROOT / "scripts" / "internal" / "report_phase.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            consumer = Path(tmpdir)
            (consumer / "scripts" / "internal").mkdir(parents=True)
            (consumer / "scripts" / "__init__.py").write_text("", encoding="utf-8")
            (consumer / "scripts" / "internal" / "__init__.py").write_text("", encoding="utf-8")
            (consumer / "scripts" / "internal" / "verify_integrity.py").write_text(
                "raise RuntimeError('Consumer verify_integrity shadowed report_phase!')\n",
                encoding="utf-8",
            )
            code = (
                "import importlib.util, sys\n"
                f"sys.path.insert(0, {str(consumer)!r})\n"
                "import scripts\n"
                f"spec = importlib.util.spec_from_file_location('plugin_report', {str(report_script)!r})\n"
                "mod = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(mod)\n"
                "assert hasattr(mod, 'report_phase_atomic')\n"
            )
            proc = subprocess.run(
                [sys.executable, "-c", code],
                cwd=str(consumer),
                env={**os.environ, "PYTHONPATH": str(consumer)},
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            self.assertEqual(proc.returncode, 0, f"Shadowing test failed:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}")

    def test_pr_pass_does_not_emit_phase_8_or_ready_for_retro_and_rejects_retro(self) -> None:
        """[MOD-COCKPIT-01] [ECO-FLOW-01] report_phase_atomic('pr', 'PASS') omits Phase 8 / ready-for-retro and rejects retro."""
        from scripts.internal.report_phase import report_phase_atomic

        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(repo), check=True)
            subprocess.run(["git", "commit", "--allow-empty", "-q", "-m", "chore: init"], cwd=str(repo), check=True)
            head_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(repo), text=True).strip()

            feat_dir = repo / ".scratch" / "three-stage-pr-test"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            (issues_dir / "01-core.md").write_text(
                f"# 01: Core\n**Status:** resolved\n**Verified Commit:** {head_sha}\n",
                encoding="utf-8",
            )
            (feat_dir / "session.json").write_text(
                json.dumps(
                    {
                        "feature": "three-stage-pr-test",
                        "createdAt": "2026-11-26T10:00:00Z",
                        "activePhase": "pr",
                        "reviewedCommits": [head_sha],
                        "phaseOverrides": {"5": "✅ completed", "6": "✅ completed", "7": "🟡 in-progress", "8": "⏳ ready-for-retro"},
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )

            res = report_phase_atomic(
                phase="pr",
                verdict="PASS",
                root_dir=repo,
                feature_dir=feat_dir,
                summary="PR published cleanly",
            )
            self.assertEqual(res.exit_code, 0, res.message)

            session_after = json.loads((feat_dir / "session.json").read_text(encoding="utf-8"))
            overrides_after = session_after.get("phaseOverrides", {})
            self.assertEqual(overrides_after.get("7"), "✅ completed")
            self.assertNotIn("8", overrides_after)

            state_after = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(tuple(state_after["phases"].keys()), ("1", "2", "3", "4", "5", "6", "7"))
            self.assertEqual(state_after["phases"]["7"]["status"], "✅ completed")

            tg_after = (feat_dir / "task-graph.md").read_text(encoding="utf-8")
            self.assertNotIn("ready-for-retro", tg_after)
            self.assertNotIn("## Stage IV", tg_after)
            self.assertIn("Stage III — Completed & Shipped", tg_after)

            res_retro_start = report_phase_atomic(phase="retro", start=True, root_dir=repo, feature_dir=feat_dir)
            self.assertEqual(res_retro_start.exit_code, 1)
            self.assertIn("Engineering Operation", res_retro_start.message)

            res_retro_pass = report_phase_atomic(phase="retro", verdict="PASS", root_dir=repo, feature_dir=feat_dir)
            self.assertEqual(res_retro_pass.exit_code, 1)
            self.assertIn("Engineering Operation", res_retro_pass.message)


if __name__ == "__main__":
    unittest.main()




