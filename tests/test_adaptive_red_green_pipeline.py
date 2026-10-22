#!/usr/bin/env python3
"""
tests/test_adaptive_red_green_pipeline.py
Unit test suite for Ticket 02: Adaptive Red-Green Pipeline.
Validates scenarios [ORCH-01], [ORCH-02], and [ORCH-03] in skills/implement/SKILL.md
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
    """Verifies Requirement: Two-Stage Micro-Swarm Orchestration ([ORCH-01], [ORCH-02], [ORCH-03])."""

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

    def test_orch_03_complexity_assessment_criteria(self):
        """[ORCH-03] Autonomous complexity assessment evaluates scenarios, modules, and --split flag."""
        self.assertIn("[ORCH-03]", self.content, "skills/implement/SKILL.md must reference scenario [ORCH-03]")
        self.assertTrue(
            "complexity assessment" in self.content.lower() or "complexity threshold" in self.content.lower(),
            "skills/implement/SKILL.md must define Autonomous Complexity Assessment",
        )
        self.assertIn("Given/When/Then", self.content, "skills/implement/SKILL.md must mention Given/When/Then scenarios in assessment")
        self.assertIn("--split", self.content, "skills/implement/SKILL.md must document the explicit --split flag")

    def test_orch_03_decomposed_red_green_stages(self):
        """[ORCH-03] Decomposed Stage 1A (Red Worker) and Stage 1B (Green Worker) execution."""
        self.assertIn("Stage 1A", self.content, "skills/implement/SKILL.md must document Stage 1A (Red Worker / Test Builder)")
        self.assertIn("Stage 1B", self.content, "skills/implement/SKILL.md must document Stage 1B (Green Worker / Code Builder)")
        self.assertTrue(
            "fresh context" in self.content.lower(),
            "skills/implement/SKILL.md must emphasize fresh context window for Green Worker",
        )
        self.assertIn(
            "> 🔴 **Stage 1A (Red Worker)**: Subagent `spec-implementer` active in background",
            self.content,
            "skills/implement/SKILL.md must specify milestone notification for Stage 1A (Red Worker)",
        )
        self.assertIn(
            "> 🟢 **Stage 1B (Green Worker)**: Subagent `spec-implementer` active in background",
            self.content,
            "skills/implement/SKILL.md must specify milestone notification for Stage 1B (Green Worker)",
        )

    def test_orch_flowchart_mermaid_hybrid_adaptive_pipeline(self):
        """Flowchart in SKILL.md reflects Hybrid Adaptive Pipeline with Complexity Assessment and Red-Green split."""
        self.assertIn("flowchart TD", self.content, "SKILL.md must contain a mermaid flowchart TD")
        self.assertTrue(
            "Stage 1A" in self.content or "S1A" in self.content,
            "Flowchart must depict Stage 1A (Red Worker / Test Builder)",
        )
        self.assertTrue(
            "Stage 1B" in self.content or "S1B" in self.content,
            "Flowchart must depict Stage 1B (Green Worker / Code Builder)",
        )
        self.assertTrue(
            "complexity" in self.content.lower(),
            "Flowchart must depict Complexity Assessment check",
        )

    def test_orch_03_stage_1a_termination_and_red_report(self):
        """[ORCH-03] Stage 1A must specify termination rule and format for Stage 1A Red Report."""
        self.assertTrue(
            "termination rule" in self.content.lower() or "terminates immediately" in self.content.lower(),
            "skills/implement/SKILL.md must specify Stage 1A termination rule",
        )
        self.assertIn("### Stage 1A Red Report", self.content, "skills/implement/SKILL.md must document Stage 1A Red Report format")
        self.assertIn("Failing Command", self.content, "Stage 1A Red Report must include Failing Command")
        self.assertIn("Exit Code", self.content, "Stage 1A Red Report must include failing Exit Code")

    def test_orch_03_structured_briefs_in_path_b(self):
        """[ORCH-03] Path B documents canonical 6-field Structured Subagent Briefs for Stage 1A and Stage 1B."""
        self.assertIn("<role_and_objective>", self.content)
        self.assertIn("<context_pointers>", self.content)
        self.assertIn("<architectural_seam>", self.content)
        self.assertIn("<verification_gate>", self.content)
        self.assertIn("<strict_guardrails>", self.content)
        self.assertIn("<completion_protocol>", self.content)
        self.assertIn("Stage 1A Red Worker / Test Builder", self.content)
        self.assertIn("Stage 1B Green Worker / Code Builder", self.content)

    def test_orch_03_false_red_ban(self):
        """[ORCH-03] Guardrail bans False Red outcomes if the test initially passes with exit code 0."""
        self.assertIn("False Red", self.content, "skills/implement/SKILL.md must ban False Red outcomes in Stage 1A")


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
        """Validator reports error when [ORCH-01], [ORCH-02], or [ORCH-03] is missing."""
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
        """Validator reports error when Stage 1A or Stage 1B milestone notification format is missing."""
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
[ORCH-03] Complexity Assessment Given/When/Then --split
Stage 1A Stage 1B fresh context
flowchart TD
S1A S1B complexity
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("milestone" in e.message.lower() or "stage 1a" in e.message.lower() for e in errors))

    def test_validate_adaptive_pipeline_missing_module_threshold(self):
        """Validator reports error when module scope criterion is missing in complexity assessment."""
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
[ORCH-03] Complexity Assessment Given/When/Then --split
Stage 1A Stage 1B fresh context
Termination Rule: As soon as test fails, terminates immediately.
### Stage 1A Red Report
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
> 🔴 **Stage 1A (Red Worker)**: Subagent `spec-implementer` active in background
> 🟢 **Stage 1B (Green Worker)**: Subagent `spec-implementer` active in background
flowchart TD
Stage 1A Stage 1B
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("module" in e.message.lower() for e in errors))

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
[ORCH-02] direct trivial 1-line
[ORCH-03] Complexity Assessment Given/When/Then modules --split
Stage 1A Stage 1B fresh context
Termination Rule: As soon as test fails, terminates immediately.
### Stage 1A Red Report
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
> 🔴 **Stage 1A (Red Worker)**: Subagent `spec-implementer` active in background
> 🟢 **Stage 1B (Green Worker)**: Subagent `spec-implementer` active in background
flowchart TD
Stage 1A Stage 1B
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("--direct" in e.message for e in errors))

    def test_validate_adaptive_pipeline_missing_fresh_context(self):
        """Validator reports error when fresh context requirement for Stage 1B is missing."""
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
[ORCH-03] Complexity Assessment Given/When/Then modules --split
Stage 1A Stage 1B
Termination Rule: As soon as test fails, terminates immediately.
### Stage 1A Red Report
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
> 🔴 **Stage 1A (Red Worker)**: Subagent `spec-implementer` active in background
> 🟢 **Stage 1B (Green Worker)**: Subagent `spec-implementer` active in background
flowchart TD
Stage 1A Stage 1B
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("fresh context" in e.message.lower() for e in errors))

    def test_validate_adaptive_pipeline_missing_termination_rule(self):
        """Validator reports error when Stage 1A termination rule is missing."""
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
[ORCH-03] Complexity Assessment Given/When/Then modules --split
Stage 1A Stage 1B fresh context
### Stage 1A Red Report
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background
> 🔴 **Stage 1A (Red Worker)**: Subagent `spec-implementer` active in background
> 🟢 **Stage 1B (Green Worker)**: Subagent `spec-implementer` active in background
flowchart TD
Stage 1A Stage 1B
"""
            (skill_dir / "SKILL.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_adaptive_pipeline_invariants(tmppath)
            self.assertTrue(any("termination rule" in e.message.lower() for e in errors))


if __name__ == "__main__":
    unittest.main()
