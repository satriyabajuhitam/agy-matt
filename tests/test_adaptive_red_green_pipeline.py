#!/usr/bin/env python3
"""
tests/test_adaptive_red_green_pipeline.py
Unit test suite for Ticket 01: [PRUNE] Excise Multi-Worker Split and Mandatory Review Invocations.
Validates scenarios [ORCH-01], [ORCH-02], and [PRUNE-01] in skills/implement/SKILL.md
and verifies ManifestValidator.validate_adaptive_pipeline_invariants across valid and invalid states.
"""

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import (
    ManifestValidator,
    ValidationError,
    parse_frontmatter,
)


class TestAdaptiveRedGreenPipelineDocs(unittest.TestCase):
    """Verifies Requirement: Single-Hop Builder Orchestration ([ORCH-01], [ORCH-02], [PRUNE-01])."""

    def setUp(self):
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")
        self.frontmatter = parse_frontmatter(self.content)

    def test_orch_01_automatic_micro_swarm_delegation(self):
        """[ORCH-01] Single ticket invocations default to Pipeline Coordinator and background delegation."""
        self.assertIn("[ORCH-01]", self.content, "skills/implement/SKILL.md must reference scenario [ORCH-01]")
        self.assertIn("Pipeline Coordinator", self.content, "skills/implement/SKILL.md must reference Pipeline Coordinator persona")
        self.assertIn('Workspace: "inherit"', self.content, "skills/implement/SKILL.md must document Workspace: \"inherit\" mode")
        self.assertIn("Anti-Monolithic Invariant", self.content, "skills/implement/SKILL.md must document Anti-Monolithic Invariant")
        self.assertIn(
            "> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background",
            self.content,
            "skills/implement/SKILL.md must include milestone notification for Stage 1",
        )

    def test_orch_02_direct_execution_escape_hatch(self):
        """[ORCH-02] Single-turn direct execution escape hatch for trivial 1-line edits."""
        self.assertIn("[ORCH-02]", self.content, "skills/implement/SKILL.md must reference scenario [ORCH-02]")
        self.assertIn("--direct", self.content, "skills/implement/SKILL.md must document the --direct flag")
        self.assertTrue(
            "trivial" in self.content.lower() or "1-line" in self.content.lower(),
            "skills/implement/SKILL.md must document trivial / 1-line scope for --direct execution",
        )

    def test_prune_01_excise_stage_1a_1b(self):
        """[PRUNE-01] Obsolete Stage 1A and Stage 1B decomposition and --split are excised."""
        self.assertNotIn("Stage 1A", self.content, "skills/implement/SKILL.md must not contain Stage 1A")
        self.assertNotIn("Stage 1B", self.content, "skills/implement/SKILL.md must not contain Stage 1B")
        self.assertNotIn("### Stage 1A Red Report", self.content, "skills/implement/SKILL.md must not contain Stage 1A Red Report")
        self.assertNotIn("--split", self.content, "skills/implement/SKILL.md must not contain --split flag")
        self.assertNotIn("Red Worker", self.content, "skills/implement/SKILL.md must not contain Red Worker")
        self.assertNotIn("Green Worker", self.content, "skills/implement/SKILL.md must not contain Green Worker")

    def test_prune_02_excise_mandatory_review(self):
        """[PRUNE-01] Mandatory Stage 2 review on every ticket is excised in favor of adaptive gating."""
        self.assertNotIn("Two-Stage Micro-Swarm is mandatory", self.content)
        self.assertNotIn("Every commit requires review", self.content)

    def test_orch_flowchart_mermaid_single_hop_pipeline(self):
        """Flowchart in SKILL.md reflects Single-Hop Builder Pipeline without obsolete Stage 1A/1B."""
        self.assertIn("flowchart TD", self.content, "SKILL.md must contain a mermaid flowchart TD")
        self.assertNotIn("Stage 1A", self.content, "Flowchart must not depict Stage 1A")
        self.assertNotIn("Stage 1B", self.content, "Flowchart must not depict Stage 1B")


class TestIntegrityValidatorAdaptivePipelineInvariants(unittest.TestCase):
    """Verifies ManifestValidator.validate_adaptive_pipeline_invariants across valid and invalid states."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_validate_adaptive_pipeline_invariants_method_exists(self):
        """ManifestValidator must provide validate_adaptive_pipeline_invariants."""
        self.assertTrue(
            hasattr(self.validator, "validate_adaptive_pipeline_invariants"),
            "ManifestValidator must implement validate_adaptive_pipeline_invariants",
        )

    def test_validate_adaptive_pipeline_invariants_pass_on_repo(self):
        """validate_adaptive_pipeline_invariants returns zero errors on current valid repo."""
        scanned, errors = self.validator.validate_adaptive_pipeline_invariants(REPO_ROOT)
        self.assertGreater(scanned, 0)
        self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {[e.message for e in errors]}")

    def test_validate_adaptive_pipeline_missing_skill_file(self):
        """Validator reports error when skills/implement/SKILL.md does not exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("ADAPTIVE_PIPELINE_VIOLATION" in e.category for e in errors))

    def test_validate_adaptive_pipeline_missing_scenario_tags(self):
        """Validator reports error when [ORCH-01] or [ORCH-02] is missing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "implement"
            skill_dir.mkdir(parents=True)
            dummy_content = """---
name: implement
description: Test
---
# Implement
Pipeline Coordinator Workspace: "inherit" Anti-Monolithic Invariant
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("ORCH" in e.message for e in errors))

    def test_validate_adaptive_pipeline_missing_milestones(self):
        """Validator reports error when Stage 1 milestone notification format is missing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "implement"
            skill_dir.mkdir(parents=True)
            dummy_content = """---
name: implement
description: Test
---
# Implement
[ORCH-01] Pipeline Coordinator Workspace: "inherit" Anti-Monolithic Invariant
[ORCH-02] --direct trivial 1-line
flowchart TD
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("milestone" in e.message.lower() for e in errors))

    def test_validate_adaptive_pipeline_missing_direct_flag(self):
        """Validator reports error when --direct escape hatch is missing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "implement"
            skill_dir.mkdir(parents=True)
            dummy_content = """---
name: implement
description: Test
---
# Implement
[ORCH-01] Pipeline Coordinator Workspace: "inherit" Anti-Monolithic Invariant
direct trivial 1-line
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
flowchart TD
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("--direct" in e.message for e in errors))

    def test_validate_adaptive_pipeline_detects_obsolete_stage_1a(self):
        """Validator reports error when obsolete Stage 1A is detected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "implement"
            skill_dir.mkdir(parents=True)
            dummy_content = """---
name: implement
description: Test
---
# Implement
[ORCH-01] Pipeline Coordinator Workspace: "inherit" Anti-Monolithic Invariant
[ORCH-02] --direct trivial 1-line
Stage 1A Red Worker
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
flowchart TD
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("Stage 1A" in e.message for e in errors))

    def test_validate_adaptive_pipeline_detects_obsolete_stage_1b(self):
        """Validator reports error when obsolete Stage 1B is detected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "implement"
            skill_dir.mkdir(parents=True)
            dummy_content = """---
name: implement
description: Test
---
# Implement
[ORCH-01] Pipeline Coordinator Workspace: "inherit" Anti-Monolithic Invariant
[ORCH-02] --direct trivial 1-line
Stage 1B Green Worker
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
flowchart TD
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("Stage 1B" in e.message for e in errors))

    def test_validate_adaptive_pipeline_detects_obsolete_split_flag(self):
        """Validator reports error when obsolete --split flag is detected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "implement"
            skill_dir.mkdir(parents=True)
            dummy_content = """---
name: implement
description: Test
---
# Implement
[ORCH-01] Pipeline Coordinator Workspace: "inherit" Anti-Monolithic Invariant
[ORCH-02] --direct trivial 1-line
Option --split complex tickets
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
flowchart TD
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("--split" in e.message for e in errors))

    def test_validate_adaptive_pipeline_detects_mandatory_review_claim(self):
        """Validator reports error when mandatory review on every ticket is claimed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "implement"
            skill_dir.mkdir(parents=True)
            dummy_content = """---
name: implement
description: Test
---
# Implement
[ORCH-01] Pipeline Coordinator Workspace: "inherit" Anti-Monolithic Invariant
[ORCH-02] --direct trivial 1-line
Two-Stage Micro-Swarm is mandatory
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
flowchart TD
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("Stage 2 review is mandatory" in e.message for e in errors))


if __name__ == "__main__":
    unittest.main()
