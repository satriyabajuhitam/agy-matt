#!/usr/bin/env python3
"""
tests/test_micro_swarm.py
Comprehensive unit test suite for Track 13: Single-Ticket Micro-Swarm Orchestration.
Asserts all 5 requirements and 7 BDD scenarios ([ORCH-01], [ORCH-02], [SKEP-01],
[SKEP-02], [IMPR-01], [GATE-01], [UX-01]) from .scratch/implement-micro-swarm/spec.md
and verifies ManifestValidator.validate_track_13_invariants across valid and invalid states.
"""

import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import (
    ManifestValidator,
    ValidationError,
)


class TestSingleTicketMicroSwarmOrchestration(unittest.TestCase):
    """Verifies Requirement 1: Single-Ticket Micro-Swarm Orchestration ([ORCH-01], [ORCH-02])."""

    def test_orch_01_pipeline_coordinator_and_isolated_subagent_dispatch(self):
        """[ORCH-01] Primary orchestrator transitions to Pipeline Coordinator & dispatches spec-implementer."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        orch_content = orch_path.read_text(encoding="utf-8")

        self.assertRegex(
            orch_content,
            r"####\s+Sub-Trigger A2:\s+Single-Ticket Two-Stage Micro-Swarm",
            "rules/subagent-orchestration.md must define Sub-Trigger A2",
        )
        self.assertIn(
            'Workspace: "inherit"',
            orch_content,
            "Sub-Trigger A2 must use fast workspace mode Workspace: 'inherit'",
        )
        self.assertIn(
            "spec-implementer",
            orch_content,
            "Sub-Trigger A2 must dispatch spec-implementer builder subagent",
        )

        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(implement_path.is_file(), "skills/implement/SKILL.md must exist")
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn(
            "Pipeline Coordinator",
            imp_content,
            "skills/implement/SKILL.md must transition primary session to Pipeline Coordinator persona",
        )
        self.assertIn(
            'Workspace: "inherit"',
            imp_content,
            "skills/implement/SKILL.md must dispatch builder in Workspace: 'inherit'",
        )

    def test_orch_02_single_turn_direct_execution_escape_hatch(self):
        """[ORCH-02] Single-turn direct execution escape hatch via --direct flag."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")

        self.assertIn(
            "--direct",
            orch_content,
            "rules/subagent-orchestration.md must document --direct escape hatch",
        )

        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn(
            "--direct",
            imp_content,
            "skills/implement/SKILL.md must document --direct escape hatch flag",
        )
        self.assertRegex(
            imp_content,
            r"(?i)--direct.*?primary session",
            "skills/implement/SKILL.md must specify direct execution in primary session when --direct is used",
        )


class TestSkepticalReportingProtocol(unittest.TestCase):
    """Verifies Requirement 2: Builder Subagent Skeptical Reporting Protocol ([SKEP-01], [SKEP-02])."""

    def test_skep_01_skeptical_report_payload_structure(self):
        """[SKEP-01] Builder subagent must format completion payload with Skepticism Disclaimer & 3-tier record."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")

        self.assertIn(
            "Skeptical Reporting Protocol",
            orch_content,
            "rules/subagent-orchestration.md must mandate Skeptical Reporting Protocol",
        )
        self.assertIn(
            "> [!WARNING] **Skepticism Disclaimer**",
            orch_content,
            "rules/subagent-orchestration.md must include Skepticism Disclaimer callout",
        )
        self.assertIn("3-Tier Verification Record", orch_content)
        self.assertIn("Deep Verification", orch_content)
        self.assertIn("Shallow Verification", orch_content)
        self.assertIn("Unverified", orch_content)

        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn(
            "Skeptical Reporting Protocol",
            imp_content,
            "skills/implement/SKILL.md must mandate Skeptical Reporting Protocol",
        )
        self.assertIn(
            "> [!WARNING] **Skepticism Disclaimer**",
            imp_content,
            "skills/implement/SKILL.md must specify Skepticism Disclaimer",
        )
        self.assertIn("3-Tier Verification Record", imp_content)

    def test_skep_02_circuit_breaker_activation(self):
        """[SKEP-02] Circuit breaker trips on 2 consecutive failing test cycles."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")

        self.assertTrue(
            "2 consecutive" in orch_content or "two consecutive" in orch_content,
            "rules/subagent-orchestration.md must define circuit breaker on 2 consecutive failing test cycles",
        )

        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertTrue(
            "2 consecutive" in imp_content or "two consecutive" in imp_content,
            "skills/implement/SKILL.md must define circuit breaker on 2 consecutive failures",
        )
        self.assertIn(
            "Attack the Premise",
            imp_content,
            "skills/implement/SKILL.md must reference Attack the Premise upon circuit breaker tripping",
        )


class TestActiveImprovementWorkerAdversarialReview(unittest.TestCase):
    """Verifies Requirement 3: Active Improvement Worker Adversarial Review ([IMPR-01])."""

    def test_impr_01_adversarial_inspection_and_in_place_remediation(self):
        """[IMPR-01] Stage 2 improvement worker breaks prior attempt and patches in-place."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")

        self.assertIn(
            "Active Improvement Worker",
            orch_content,
            "rules/subagent-orchestration.md must specify Active Improvement Worker",
        )
        self.assertIn(
            "break the prior attempt",
            orch_content.lower(),
            "rules/subagent-orchestration.md must mandate breaking the prior attempt",
        )
        self.assertTrue(
            "in-place" in orch_content.lower() or "in place" in orch_content.lower(),
            "rules/subagent-orchestration.md must mandate in-place defect remediation",
        )

        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn(
            "Active Improvement Worker",
            imp_content,
            "skills/implement/SKILL.md must specify Active Improvement Worker",
        )
        self.assertIn("<prior_attempt>", imp_content)
        self.assertIn(
            "break the prior attempt",
            imp_content.lower(),
            "skills/implement/SKILL.md prompt schema must instruct worker to break prior attempt",
        )
        self.assertTrue(
            "in-place" in imp_content.lower() or "in place" in imp_content.lower(),
            "skills/implement/SKILL.md must instruct worker to patch issues in-place",
        )


class TestDoubleVerificationTerminalGate(unittest.TestCase):
    """Verifies Requirement 4: Double-Verification Terminal Gate ([GATE-01])."""

    def test_gate_01_primary_orchestrator_physical_verification(self):
        """[GATE-01] Primary orchestrator executes physical verification command in primary session."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")

        self.assertIn(
            "Double-Verification Gate",
            orch_content,
            "rules/subagent-orchestration.md must mandate Double-Verification Gate",
        )
        self.assertTrue(
            "./scripts/verify-build.sh" in orch_content or "verify-build.sh" in orch_content,
            "rules/subagent-orchestration.md must reference verification script",
        )

        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn(
            "Double-Verification Gate",
            imp_content,
            "skills/implement/SKILL.md must include Double-Verification Gate",
        )
        self.assertIn(
            "./scripts/verify-build.sh",
            imp_content,
            "skills/implement/SKILL.md must instruct executing ./scripts/verify-build.sh in primary session",
        )
        self.assertIn(
            "Anti-False-Green Invariant",
            imp_content,
            "skills/implement/SKILL.md must enforce Anti-False-Green Invariant",
        )


class TestMilestoneNotificationStream(unittest.TestCase):
    """Verifies Requirement 5: Token-Preserving Milestone Notification Stream ([UX-01])."""

    def test_ux_01_phase_transition_progress_updates(self):
        """[UX-01] Primary orchestrator emits concise milestone notifications across stages."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")

        self.assertIn(
            "Milestone Notification Stream",
            orch_content,
            "rules/subagent-orchestration.md must document Milestone Notification Stream",
        )

        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn(
            "Milestone 1",
            imp_content,
            "skills/implement/SKILL.md must define Milestone 1 notification",
        )
        self.assertIn(
            "Milestone 2",
            imp_content,
            "skills/implement/SKILL.md must define Milestone 2 notification",
        )
        self.assertIn(
            "Milestone 3",
            imp_content,
            "skills/implement/SKILL.md must define Milestone 3 notification",
        )


class TestTrack13MechanicalValidator(unittest.TestCase):
    """Verifies ManifestValidator.validate_track_13_invariants on real repo and mock states."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_track13_validator_real_repo_clean(self):
        """Real workspace repository passes all Track 13 invariants with 0 errors and count == 5."""
        scanned, errors = self.validator.validate_track_13_invariants(REPO_ROOT)
        self.assertEqual(scanned, 5, f"Expected 5 invariants scanned, got {scanned}")
        self.assertEqual(
            errors,
            [],
            f"Expected 0 integrity errors on real repo, found: {[e.format(REPO_ROOT) for e in errors]}",
        )

    def test_track13_validator_missing_trigger_a2(self):
        """Fails when rules/subagent-orchestration.md lacks Sub-Trigger A2."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            shutil.copytree(REPO_ROOT / "rules", tmp_root / "rules")
            shutil.copytree(REPO_ROOT / "skills", tmp_root / "skills")

            orch_file = tmp_root / "rules" / "subagent-orchestration.md"
            orch_content = orch_file.read_text(encoding="utf-8")
            orch_content = orch_content.replace("Sub-Trigger A2", "Legacy Section")
            orch_file.write_text(orch_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Sub-Trigger A2" in e.message for e in errors),
                "Should report missing Sub-Trigger A2 in subagent-orchestration.md",
            )

    def test_track13_validator_missing_skeptical_disclaimer(self):
        """Fails when rules/subagent-orchestration.md lacks Skepticism Disclaimer."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            shutil.copytree(REPO_ROOT / "rules", tmp_root / "rules")
            shutil.copytree(REPO_ROOT / "skills", tmp_root / "skills")

            orch_file = tmp_root / "rules" / "subagent-orchestration.md"
            orch_content = orch_file.read_text(encoding="utf-8")
            orch_content = orch_content.replace("Skepticism Disclaimer", "Generic Note")
            orch_file.write_text(orch_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Skepticism Disclaimer" in e.message for e in errors),
                "Should report missing Skepticism Disclaimer",
            )

    def test_track13_validator_missing_active_improvement_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks Active Improvement Worker mandate."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            shutil.copytree(REPO_ROOT / "rules", tmp_root / "rules")
            shutil.copytree(REPO_ROOT / "skills", tmp_root / "skills")

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("Active Improvement Worker", "Passive Reviewer")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Active Improvement Worker" in e.message for e in errors),
                "Should report missing Active Improvement Worker in implement skill",
            )

    def test_track13_validator_missing_double_verification(self):
        """Fails when skills/implement/SKILL.md lacks Double-Verification Gate."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            shutil.copytree(REPO_ROOT / "rules", tmp_root / "rules")
            shutil.copytree(REPO_ROOT / "skills", tmp_root / "skills")

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("Double-Verification Gate", "Single Verification")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Double-Verification Gate" in e.message for e in errors),
                "Should report missing Double-Verification Gate",
            )

    def test_track13_validator_missing_master_composer_summary(self):
        """Fails when rules/AGENTS.md lacks summary of micro-swarm invariants."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            shutil.copytree(REPO_ROOT / "rules", tmp_root / "rules")
            shutil.copytree(REPO_ROOT / "skills", tmp_root / "skills")

            agents_file = tmp_root / "rules" / "AGENTS.md"
            agents_content = agents_file.read_text(encoding="utf-8")
            agents_content = agents_content.replace("Sub-Trigger A2", "Old Trigger")
            agents_file.write_text(agents_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("rules/AGENTS.md" in e.message for e in errors),
                "Should report missing summary in rules/AGENTS.md",
            )


if __name__ == "__main__":
    unittest.main()
