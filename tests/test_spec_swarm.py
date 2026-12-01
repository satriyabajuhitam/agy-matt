#!/usr/bin/env python3
"""
tests/test_spec_swarm.py
Behavioral and structural tests for Two-Stage Ephemeral Spec Swarm orchestration (/to-spec)
and scripts/agy_matt/spec.py seams.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.agy_matt.spec import SpecBaselineDiffChecker, SpecSeamVerifier


class TestSpecSwarmContracts(unittest.TestCase):
    """Verifies [SWARM-01..02], [SEAM-01..02], [QUOTA-01..02], [DIFF-01..02], and [GATE-01..02] in /to-spec."""

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.guide_path = REPO_ROOT / "skills" / "to-spec" / "references" / "spec-swarm-and-audit-guide.md"
        self.skill_text = self.skill_path.read_text(encoding="utf-8")
        self.guide_text = self.guide_path.read_text(encoding="utf-8")
        self.combined = self.skill_text + "\n" + self.guide_text
        self.tmpdir = Path(tempfile.mkdtemp(prefix="test_spec_swarm_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_swarm_orchestration_and_circuit_breaker_codified(self) -> None:
        """[SWARM-01] [SWARM-02] Two-Stage Drafter/Auditor swarm and failure lineage codified."""
        self.assertIn("[SWARM-01]", self.skill_text)
        self.assertIn("[SWARM-02]", self.skill_text)
        self.assertIn("Spec Drafter", self.skill_text)
        self.assertIn("Adversarial Spec Auditor", self.skill_text)
        self.assertIn('Workspace: "inherit"', self.skill_text)
        self.assertIn(".agents/plugins/agy-matt/scripts/agy-matt spec --preflight", self.skill_text)
        for field in ("Input", "Expected", "Actual", "Root Cause"):
            self.assertIn(field, self.guide_text)

    def test_seam_quota_diff_and_gate_contracts_codified(self) -> None:
        """[SEAM-01..02] [QUOTA-01..02] [DIFF-01..02] [GATE-01..02] directives live in SKILL.md and reference guide."""
        for tag in ("[SEAM-01]", "[SEAM-02]", "[QUOTA-01]", "[QUOTA-02]", "[DIFF-01]", "[DIFF-02]", "[GATE-01]", "[GATE-02]"):
            self.assertIn(tag, self.combined, f"Missing scenario tag {tag} in to-spec docs")
        self.assertIn(".agents/plugins/agy-matt/scripts/agy-matt spec verify-seams", self.skill_text)
        self.assertIn(".agents/plugins/agy-matt/scripts/agy-matt spec diff-check", self.skill_text)
        self.assertIn(".agents/plugins/agy-matt/scripts/agy-matt spec validate", self.skill_text)

    def test_diff_check_detects_and_restores_omitted_baseline_scenario(self) -> None:
        """[DIFF-01] [DIFF-02] SpecBaselineDiffChecker detects and restores dropped baseline scenarios."""
        living = self.tmpdir / "living.md"
        living.write_text(
            "# Spec: Auth\nDomain: auth\nStatus: ready-for-agent\n\n## Context & Motivation\nAuth.\n\n## Requirements\n\n"
            "### Requirement: Token Issue\nThe module MUST issue tokens.\n\n"
            "#### Scenario: [TOK-01] Happy\n- GIVEN valid user\n- WHEN issued\n- THEN token returned\n\n"
            "#### Scenario: [ERR-TOK-01] Expired\n- GIVEN expired user\n- WHEN issued\n- THEN error returned\n",
            encoding="utf-8",
        )
        delta = self.tmpdir / "delta.md"
        delta.write_text(
            "# Spec Delta: Auth\nTarget Domain: auth\nTarget Spec: living.md\nStatus: ready-for-agent\n\n## Context & Motivation\nUpdate.\n\n"
            "## MODIFIED Requirements\n\n### Requirement: Token Issue\nThe module MUST issue scoped tokens.\n\n"
            "#### Scenario: [TOK-01] Happy\n- GIVEN valid user\n- WHEN issued\n- THEN scoped token returned\n",
            encoding="utf-8",
        )
        checker = SpecBaselineDiffChecker()
        report = checker.diff_check_files(delta, target_path=living)
        self.assertFalse(report["valid"])
        self.assertTrue(any("ERR-TOK-01" in item["tag"] for item in report["omitted_scenarios"]))

        res = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "agy-matt"), "spec", "diff-check", str(delta), "--target", str(living), "--restore"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("ERR-TOK-01", delta.read_text(encoding="utf-8"))

    def test_verify_seams_validates_existing_and_rejects_missing_file(self) -> None:
        """[SEAM-01] SpecSeamVerifier verifies existing seam files and rejects nonexistent targets."""
        seam_file = self.tmpdir / "mod.py"
        seam_file.write_text("def handle_request() -> None:\n    pass\n", encoding="utf-8")
        spec_file = self.tmpdir / "spec.md"
        spec_file.write_text(
            "# Spec: Mod\nDomain: mod\nStatus: ready-for-agent\n\n## Context & Motivation\nMod.\n\n"
            "## Testing Seams\n- **Testing Seam:** `mod.py#handle_request`\n\n"
            "## Requirements\n\n### Requirement: Req\nThe module MUST work.\n\n"
            "#### Scenario: [MOD-01] Ok\n- GIVEN x\n- WHEN y\n- THEN z\n",
            encoding="utf-8",
        )
        verifier = SpecSeamVerifier()
        ok_res = verifier.verify_seams_file(spec_file, repo_root=self.tmpdir)
        self.assertTrue(ok_res["valid"], ok_res["errors"])

        spec_bad = self.tmpdir / "spec_bad.md"
        spec_bad.write_text(spec_file.read_text(encoding="utf-8").replace("mod.py", "missing/nope.py"), encoding="utf-8")
        bad_res = verifier.verify_seams_file(spec_bad, repo_root=self.tmpdir)
        self.assertFalse(bad_res["valid"])


if __name__ == "__main__":
    unittest.main()
