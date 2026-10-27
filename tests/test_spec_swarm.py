#!/usr/bin/env python3
"""
tests/test_spec_swarm.py
Unit test suite for Track 34: Adversarial Red-Team Spec Auditor & Seam Verification (to-spec).
Covers Ticket 01: Two-Stage Ephemeral Spec Swarm Orchestration ([SWARM-01], [SWARM-02]).
"""

import os
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestSWARMSpecOrchestration(unittest.TestCase):
    """Verifies Requirement: Two-Stage Ephemeral Spec Swarm Orchestration ([SWARM-01], [SWARM-02])."""

    def setUp(self):
        self.to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.assertTrue(self.to_spec_path.is_file(), "skills/to-spec/SKILL.md must exist")
        self.to_spec_content = self.to_spec_path.read_text(encoding="utf-8")

    def test_swarm_01_two_stage_ephemeral_subagent_swarm_dispatch(self):
        """[SWARM-01] Two-stage ephemeral subagent swarm dispatch in skills/to-spec/SKILL.md."""
        content = self.to_spec_content

        self.assertIn(
            "Pipeline Coordinator",
            content,
            "skills/to-spec/SKILL.md must transition primary orchestrator to Pipeline Coordinator persona",
        )

        self.assertIn("Spec Drafter", content)
        self.assertIn('TypeName: "self"', content)
        self.assertIn('Role: "Spec Drafter"', content)
        self.assertIn('Workspace: "inherit"', content)
        self.assertRegex(
            content,
            r"\.scratch/<feature-slug>/spec\.md|\.scratch/<slug>/spec\.md",
            "skills/to-spec/SKILL.md must draft spec directly to disk at .scratch/<feature-slug>/spec.md",
        )

        self.assertIn("Adversarial Spec Auditor", content)
        self.assertRegex(
            content,
            r"(?i)pristine context window|0 prior tokens",
            "skills/to-spec/SKILL.md must specify Stage 2 Auditor runs with pristine context window",
        )

        self.assertIn("<original_task>", content)
        self.assertIn("<prior_attempt>", content)
        self.assertIn("<instructions>", content)

        self.assertRegex(
            content,
            r"15,?000 tokens",
            "skills/to-spec/SKILL.md must mandate primary context window remains lean (< 15,000 tokens)",
        )

    def test_swarm_02_single_turn_direct_escape_hatch_and_circuit_breaker(self):
        """[SWARM-02] Single-turn direct escape hatch (--direct) and failure circuit breaker."""
        content = self.to_spec_content

        self.assertIn(
            "--direct",
            content,
            "skills/to-spec/SKILL.md must document --direct escape hatch flag",
        )
        self.assertRegex(
            content,
            r"(?i)--direct.*?primary session",
            "skills/to-spec/SKILL.md must document that --direct synthesizes directly in the primary session",
        )

        self.assertRegex(
            content,
            r"(?i)circuit breaker",
            "skills/to-spec/SKILL.md must document circuit breaker tripping on failure",
        )
        self.assertRegex(
            content,
            r"(?i)failure lineage",
            "skills/to-spec/SKILL.md must document emitting diagnostic alert with failure lineage",
        )


class TestSEAMPhysicalVerification(unittest.TestCase):
    """Verifies Requirement: Mandatory Physical Testing Seam Verification ([SEAM-01], [SEAM-02])."""

    def setUp(self):
        self.to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.assertTrue(self.to_spec_path.is_file(), "skills/to-spec/SKILL.md must exist")
        self.to_spec_content = self.to_spec_path.read_text(encoding="utf-8")

    def test_seam_01_physical_source_file_inspection_and_export_validation(self):
        """[SEAM-01] Physical source file inspection and export validation using read_file."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?i)Step 2:\s*Establish & Verify Testing Seams \(Mandatory Physical Testing Seam Verification Protocol\)\s*\(\[SEAM-01\],\s*\[SEAM-02\]\)",
            "skills/to-spec/SKILL.md Step 2 must be titled with Mandatory Physical Testing Seam Verification Protocol",
        )
        self.assertRegex(
            content,
            r"(?i)Stage 2 Adversarial Spec Auditor MUST physically inspect.*?using `?read_file`?",
            "skills/to-spec/SKILL.md must mandate Stage 2 Auditor physically inspects using read_file",
        )
        self.assertRegex(
            content,
            r"(?i)public functions,\s*API routes,\s*or CLI flags exist in the physical codebase",
            "skills/to-spec/SKILL.md must mandate verifying public functions, API routes, or CLI flags exist in physical codebase",
        )
        self.assertRegex(
            content,
            r"(?i)non-existent files or unexported symbols",
            "skills/to-spec/SKILL.md must address non-existent files or unexported symbols",
        )
        self.assertRegex(
            content,
            r"(?i)refactors? the testing seam in-place in `?\.scratch/<feature-slug>/spec\.md`? to target the actual public module boundary",
            "skills/to-spec/SKILL.md must require refactoring hallucinated or unexported seams in-place to target actual public boundary",
        )

    def test_seam_02_greenfield_contract_and_private_mocking_rejection(self):
        """[SEAM-02] Greenfield module contract declaration and private mocking rejection."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?i)verifies parent package boundaries",
            "skills/to-spec/SKILL.md must mandate verifying parent package boundaries for greenfield modules",
        )
        self.assertRegex(
            content,
            r"(?i)new public interface contract requiring vertical slice scaffolding in Ticket 01",
            "skills/to-spec/SKILL.md must specify declaring a new public interface contract requiring vertical slice scaffolding in Ticket 01",
        )
        self.assertRegex(
            content,
            r"(?i)anchor a testing seam to a private internal helper or mock internal implementation details",
            "skills/to-spec/SKILL.md must prohibit anchoring seams to private internal helpers or mocking internal details",
        )
        self.assertRegex(
            content,
            r"(?i)rejects the seam as a violation and rewrites the scenario in-place to exercise the highest public boundary",
            "skills/to-spec/SKILL.md must require rewriting seams to exercise the highest public boundary",
        )

    def test_seam_03_stage2_instructions_and_double_verification_gate(self):
        """[SEAM-01, SEAM-02] Verifies Stage 2 instructions and physical Double-Verification Gate in to-spec."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?is)`?<instructions>`?:.*?read_file.*?\[SEAM-01\].*?\[SEAM-02\]",
            "skills/to-spec/SKILL.md must encapsulate SEAM-01 and SEAM-02 directives in Stage 2 Three-Tag instructions",
        )
        self.assertRegex(
            content,
            r"(?is)Step 4:\s*Double-Verification Gate & Specification Grammar Validation",
            "skills/to-spec/SKILL.md Step 4 must be titled Double-Verification Gate & Specification Grammar Validation",
        )
        self.assertRegex(
            content,
            r"(?is)Double-Verification Gate.*?Physical Seam Existence & Interface Contract Check.*?\[SEAM-01\],\s*\[SEAM-02\]",
            "skills/to-spec/SKILL.md Step 4 must execute physical seam existence and interface contract check at Double-Verification Gate",
        )


if __name__ == "__main__":
    unittest.main()

