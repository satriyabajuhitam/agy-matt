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


if __name__ == "__main__":
    unittest.main()
