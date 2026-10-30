#!/usr/bin/env python3
"""
tests/test_execution_state.py
Security regression test suite for execution_state.py vulnerabilities ([SEC-01], [SEC-02]).
Covers:
- SEC-01: Git CLI Option Injection in evaluate_checkpoint_1_post_implementation.
- SEC-02: Polynomial Regular Expression Denial of Service (ReDoS) in evaluate_evaluation_circuit_breaker.
"""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from typing import Dict

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.execution_state import (
    evaluate_checkpoint_1_post_implementation,
    evaluate_evaluation_circuit_breaker,
)


class TestExecutionStateSecurityRemediations(unittest.TestCase):
    """
    Regression test cases for security audit findings SEC-01 and SEC-02.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.tmp_path = Path(self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create_scratch_with_tickets(
        self,
        tickets_status: Dict[str, str],
        session_extra: Dict[str, str] | None = None,
    ) -> Path:
        scratch_dir = self.tmp_path / ".scratch" / "test-feature"
        issues_dir = scratch_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        session_payload: Dict[str, str] = {
            "feature": "test-feature",
            "executionMode": "guarded-pipeline",
            "integrationBranch": "feat/test-feature",
            "updatedAt": "2026-10-30T00:00:00Z",
        }
        if session_extra:
            session_payload.update(session_extra)

        session_file = scratch_dir / "session.json"
        session_file.write_text(json.dumps(session_payload, indent=2) + "\n", encoding="utf-8")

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
        subprocess.run(
            ["git", "config", "user.email", "security@test.local"],
            cwd=repo_dir,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Security Test"],
            cwd=repo_dir,
            check=True,
            capture_output=True,
        )

        readme = repo_dir / "README.md"
        readme.write_text("# Initial Repo\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "initial base commit"],
            cwd=repo_dir,
            check=True,
            capture_output=True,
        )

        branch_proc = subprocess.run(["git", "branch"], cwd=repo_dir, capture_output=True, text=True)
        base_branch = "master" if "master" in branch_proc.stdout else "main"

        subprocess.run(
            ["git", "checkout", "-b", "feat/test-feature"],
            cwd=repo_dir,
            check=True,
            capture_output=True,
        )
        feature_file = repo_dir / "feature.py"
        feature_file.write_text("def feature(): return 'secure'\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "feat: ticket implementation"],
            cwd=repo_dir,
            check=True,
            capture_output=True,
        )

        return repo_dir, base_branch

    # =========================================================================
    # SEC-01: Git CLI Option Injection in evaluate_checkpoint_1_post_implementation
    # =========================================================================

    def test_sec_01_checkpoint_1_git_option_injection_prevented_via_base_ref_arg(self) -> None:
        """
        // Scenario: [SEC-01] Calling evaluate_checkpoint_1_post_implementation with a
        malicious base_ref starting with '-' (e.g. '--output=evil.txt') safely sanitizes
        and discards the invalid ref, preventing arbitrary file overwrite via git diff.
        """
        scratch_dir = self._create_scratch_with_tickets({"01": "resolved"})
        repo_dir, _ = self._create_git_repo()

        evil_file = repo_dir / "evil.txt"
        evil_arg = f"--output={evil_file}"

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref=evil_arg,
            operator_approved=None,
        )

        # File must NOT have been written by git diff --stat --output=evil.txt
        self.assertFalse(evil_file.exists(), f"Vulnerability SEC-01 active: {evil_file} was created!")
        self.assertFalse((Path.cwd() / "evil.txt").exists(), "evil.txt created in CWD")

        # Checkpoint 1 must still evaluate successfully using safe fallback branch
        self.assertTrue(paused, "Must pause at Checkpoint 1 awaiting sign-off")
        self.assertEqual(payload.get("status"), "PAUSED_AWAITING_SIGNOFF")
        self.assertIn("feature.py", payload.get("diff_summary", ""))

    def test_sec_01_checkpoint_1_git_option_injection_prevented_via_session_json(self) -> None:
        """
        // Scenario: [SEC-01] Malicious baseBranch or baseRef stored in session.json
        starting with '-' (e.g. '--output=session_evil.txt') is safely sanitized and discarded.
        """
        evil_session_file = self.tmp_path / "session_evil.txt"
        scratch_dir = self._create_scratch_with_tickets(
            {"01": "resolved"},
            session_extra={
                "baseBranch": f"--output={evil_session_file}",
                "baseRef": "--output=ref_evil.txt",
            },
        )
        repo_dir, _ = self._create_git_repo()

        paused, payload, diag = evaluate_checkpoint_1_post_implementation(
            scratch_dir=scratch_dir,
            git_root=repo_dir,
            base_ref=None,
            operator_approved=None,
        )

        self.assertFalse(
            evil_session_file.exists(),
            f"Vulnerability SEC-01 active: {evil_session_file} was created via session.json!",
        )
        self.assertTrue(paused)
        self.assertEqual(payload.get("status"), "PAUSED_AWAITING_SIGNOFF")

    def test_sec_01_checkpoint_1_discards_invalid_characters_in_base_ref(self) -> None:
        """
        // Scenario: [SEC-01] base_ref strings with illegal characters (spaces, semicolons,
        command substitutions) are rejected and cleanly fall back to valid git branches.
        """
        scratch_dir = self._create_scratch_with_tickets({"01": "resolved"})
        repo_dir, _ = self._create_git_repo()

        invalid_refs = [
            "main; rm -rf /",
            "$(whoami)",
            "feature`touch evil`",
            "main & touch evil",
            "--upload-pack=evil",
            "-X",
        ]

        for inv in invalid_refs:
            paused, payload, diag = evaluate_checkpoint_1_post_implementation(
                scratch_dir=scratch_dir,
                git_root=repo_dir,
                base_ref=inv,
                operator_approved=None,
            )
            self.assertTrue(paused, f"Failed for invalid ref: {inv}")
            self.assertEqual(payload.get("status"), "PAUSED_AWAITING_SIGNOFF")

    def test_sec_01_checkpoint_1_accepts_valid_git_revisions(self) -> None:
        """
        // Scenario: [SEC-01] Valid git revision names (alphanumeric, slashes, dots, tildes,
        carets, at-signs) pass sanitization and are utilized directly.
        """
        scratch_dir = self._create_scratch_with_tickets({"01": "resolved"})
        repo_dir, base_branch = self._create_git_repo()

        valid_refs = [
            base_branch,
            "HEAD~1",
            "HEAD^",
            "main@{0}",
        ]

        for ref in valid_refs:
            paused, payload, diag = evaluate_checkpoint_1_post_implementation(
                scratch_dir=scratch_dir,
                git_root=repo_dir,
                base_ref=ref,
                operator_approved=None,
            )
            self.assertTrue(paused, f"Should accept valid ref: {ref}")
            self.assertEqual(payload.get("status"), "PAUSED_AWAITING_SIGNOFF")

    # =========================================================================
    # SEC-02: Polynomial ReDoS in evaluate_evaluation_circuit_breaker
    # =========================================================================

    def test_sec_02_circuit_breaker_redos_resistance_long_whitespace_in_findings(self) -> None:
        """
        // Scenario: [SEC-02] Passing long indented whitespace strings (>30,000 chars)
        to evaluate_evaluation_circuit_breaker completes instantaneously (<100ms) without ReDoS.
        """
        scratch_dir = self._create_scratch_with_tickets({"01": "resolved"})

        # Construct pathological ReDoS input: 40,000 whitespace characters followed by non-matching text
        pathological_input = ("   \t  " * 6000) + "Non-matching tail description without severity keyword"
        self.assertGreater(len(pathological_input), 35000)

        start = time.perf_counter()
        tripped, payload, diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="security-audit",
            verdict="FAIL",
            findings=[pathological_input],
        )
        elapsed = time.perf_counter() - start

        # Must execute instantaneously (<100ms, typically <10ms)
        self.assertLess(
            elapsed,
            0.10,
            f"Vulnerability SEC-02 active: regex took {elapsed:.3f}s (>100ms) to evaluate, indicating ReDoS!",
        )
        # Should not trip because there are no matching blocking findings
        self.assertFalse(tripped)

    def test_sec_02_circuit_breaker_redos_resistance_in_raw_report(self) -> None:
        """
        // Scenario: [SEC-02] Passing a raw audit report with 50,000 characters of
        interleaved indentation and list symbols completes in <100ms.
        """
        scratch_dir = self._create_scratch_with_tickets({"01": "resolved"})

        pathological_lines = [
            "Verdict: FAIL",
            ("    * - " * 5000) + "Non-matching audit text",
            ("         " * 5000) + "Another non-matching note",
        ]
        raw_report = "\n".join(pathological_lines)
        self.assertGreater(len(raw_report), 50000)

        start = time.perf_counter()
        tripped, payload, diag = evaluate_evaluation_circuit_breaker(
            scratch_dir=scratch_dir,
            phase="security-audit",
            verdict="FAIL",
            raw_report=raw_report,
        )
        elapsed = time.perf_counter() - start

        self.assertLess(
            elapsed,
            0.10,
            f"Vulnerability SEC-02 active: raw_report parsing took {elapsed:.3f}s (>100ms)!",
        )
        self.assertFalse(tripped)

    def test_sec_02_circuit_breaker_valid_findings_still_detected(self) -> None:
        """
        // Scenario: [SEC-02] Valid CRITICAL, HIGH, and BLOCKING findings formatted
        with markdown lists, asterisks, brackets, or bullets continue to match cleanly.
        """
        scratch_dir = self._create_scratch_with_tickets({"01": "resolved"})

        valid_raw_findings = [
            "* [CRITICAL] SQL injection vulnerability in user query endpoint",
            "1. **HIGH**: Missing authorization check on admin action",
            "> BLOCKING - Hardcoded private encryption key discovered",
            "- severity: HIGH Remote code execution in file parser",
        ]

        for item in valid_raw_findings:
            tripped, payload, diag = evaluate_evaluation_circuit_breaker(
                scratch_dir=scratch_dir,
                phase="security-audit",
                verdict="FAIL",
                findings=[item],
            )
            self.assertTrue(tripped, f"Valid finding should trip breaker: {item}")
            self.assertEqual(payload.get("reason"), "ESCALATION_BLOCKING_FINDINGS")
            blocking = payload.get("blocking_findings", [])
            self.assertGreaterEqual(len(blocking), 1)


if __name__ == "__main__":
    unittest.main()
