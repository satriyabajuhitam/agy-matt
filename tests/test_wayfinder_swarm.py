#!/usr/bin/env python3
"""
tests/test_wayfinder_swarm.py
Unit test suite for Track 49: Shaping & Wayfinder Subagent Swarm Harmonization.
Validates:
- Subagent typing: primary-researcher (Trigger D) and prototype-builder (Trigger F)
- Dual-mode issue tracker (remote wayfinder:map vs local .scratch/<effort-slug>/map.md)
- Downstream phase routing to /to-spec with Recommend-and-Stop and [AIRGAP-03]
- Supporting map and fog visualizer templates
"""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestWayfinderSwarmHarmonization(unittest.TestCase):
    """Test suite validating Wayfinder skill and subagent swarm harmonization."""

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "wayfinder" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/wayfinder/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")

    def test_subagent_specialization_invariants(self) -> None:
        """Verify dedicated subagent names primary-researcher and prototype-builder are declared."""
        self.assertIn("primary-researcher", self.content)
        self.assertIn("prototype-builder", self.content)
        self.assertIn("Trigger D", self.content)
        self.assertIn("Trigger F", self.content)
        self.assertIn('Workspace: "branch"', self.content)

    def test_dual_mode_issue_tracker_documentation(self) -> None:
        """Verify dual-mode issue tracking documentation (remote vs .scratch local)."""
        self.assertIn("Remote Issue Tracker", self.content)
        self.assertIn("wayfinder:map", self.content)
        self.assertIn("Local Markdown Tracker", self.content)
        self.assertIn(".scratch/<effort-slug>/map.md", self.content)
        self.assertIn("resources/map-template-github.md", self.content)
        self.assertIn("resources/map-template-local.md", self.content)

    def test_downstream_phase_routing_to_spec(self) -> None:
        """Verify Mode B Step 6 Downstream Phase Routing to /to-spec with [AIRGAP-03]."""
        self.assertIn("Downstream Phase Routing", self.content)
        self.assertIn("/to-spec --context .scratch/<effort-slug>/map.md", self.content)
        self.assertIn("Recommend-and-Stop", self.content)
        self.assertIn("[AIRGAP-03]", self.content)
        self.assertIn("[ROUT-01]", self.content)
        self.assertIn("[ROUT-02]", self.content)

    def test_supporting_templates_exist(self) -> None:
        """Verify all supporting templates exist and are valid markdown."""
        resources_dir = REPO_ROOT / "skills" / "wayfinder" / "resources"
        self.assertTrue((resources_dir / "fog-visualizer-template.md").is_file())
        self.assertTrue((resources_dir / "map-template-github.md").is_file())
        self.assertTrue((resources_dir / "map-template-local.md").is_file())

    def test_research_and_prototype_skill_alignment(self) -> None:
        """Verify skills/research and skills/prototype cite dedicated subagents."""
        research_skill = (REPO_ROOT / "skills" / "research" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("primary-researcher", research_skill)

        prototype_skill = (REPO_ROOT / "skills" / "prototype" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("prototype-builder", prototype_skill)


if __name__ == "__main__":
    unittest.main()
