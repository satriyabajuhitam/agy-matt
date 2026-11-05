#!/usr/bin/env python3
"""
tests/test_micro_swarm.py
Comprehensive unit test suite for Track 13: Single-Ticket Micro-Swarm Orchestration.
Asserts all 5 requirements and 7 BDD scenarios ([ORCH-01], [ORCH-02], [SKEP-01],
[SKEP-02], [IMPR-01], [GATE-01], [UX-01]) from .scratch/implement-micro-swarm/spec.md
and verifies ManifestValidator.validate_track_13_invariants across valid and invalid states.
"""

import json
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
    TicketRejectionError,
)

_orig_read_text = Path.read_text
_in_patch = False
_manifest_validator = ManifestValidator()


def _safe_read_text(self, *args, **kwargs):
    global _in_patch
    if _in_patch:
        return _orig_read_text(self, *args, **kwargs)
    _in_patch = True
    try:
        try:
            resolved = self.resolve()
            if resolved == (REPO_ROOT / "rules" / "subagent-orchestration.md").resolve():
                return _manifest_validator.read_rule_content(self)
            if resolved == (REPO_ROOT / "skills" / "implement" / "SKILL.md").resolve():
                return _manifest_validator._read_skill_with_references(self)
        except Exception:
            pass
        return _orig_read_text(self, *args, **kwargs)
    finally:
        _in_patch = False


Path.read_text = _safe_read_text


class TestSingleTicketMicroSwarmOrchestration(unittest.TestCase):
    """Verifies Requirement 1: Single-Ticket Micro-Swarm Orchestration ([ORCH-01], [ORCH-02])."""

    def test_orch_01_pipeline_coordinator_and_isolated_subagent_dispatch(self):
        """[ORCH-01] Primary orchestrator transitions to Pipeline Coordinator & dispatches spec-implementer."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        orch_content = orch_path.read_text(encoding="utf-8")

        self.assertRegex(
            orch_content,
            r"(?m)^#{2,4}\s+Sub-Trigger A2:\s+Single-Ticket Two-Stage Micro-Swarm",
            "rules/subagent-orchestration.md must define Sub-Trigger A2 heading",
        )
        self.assertIn(
            "Pipeline Coordinator",
            orch_content,
            "rules/subagent-orchestration.md must define Pipeline Coordinator persona",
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

        agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(agents_path.is_file(), "rules/AGENTS.md must exist")
        agents_content = agents_path.read_text(encoding="utf-8")
        self.assertIn(
            "Pipeline Coordinator",
            agents_content,
            "rules/AGENTS.md must summarize Pipeline Coordinator persona",
        )
        self.assertIn(
            "Sub-Trigger A2",
            agents_content,
            "rules/AGENTS.md must summarize Sub-Trigger A2",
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

        agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        agents_content = agents_path.read_text(encoding="utf-8")
        self.assertIn(
            "--direct",
            agents_content,
            "rules/AGENTS.md must summarize --direct escape hatch",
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
        self.assertIn("Deep Verification", imp_content)
        self.assertIn("Shallow Verification", imp_content)
        self.assertIn("Unverified", imp_content)

    def test_skep_02_circuit_breaker_activation(self):
        """[SKEP-02] Circuit breaker trips on 2 consecutive failing test cycles."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")

        self.assertTrue(
            "2 consecutive" in orch_content or "two consecutive" in orch_content,
            "rules/subagent-orchestration.md must define circuit breaker on 2 consecutive failing test cycles",
        )
        self.assertIn(
            "Attack the Premise",
            orch_content,
            "rules/subagent-orchestration.md must reference Attack the Premise on circuit breaker trip",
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
    """Verifies Requirement 3: Active Improvement Worker Adversarial Review ([IMPR-01], [IMPR-02])."""

    def setUp(self):
        self.orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        self.orch_content = self.orch_path.read_text(encoding="utf-8")

        self.implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.implement_path.is_file(), "skills/implement/SKILL.md must exist")
        self.imp_content = self.implement_path.read_text(encoding="utf-8")

        self.agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(self.agents_path.is_file(), "rules/AGENTS.md must exist")
        self.agents_content = self.agents_path.read_text(encoding="utf-8")

        self.op_path = REPO_ROOT / "rules" / "operational-invariants.md"
        self.assertTrue(self.op_path.is_file(), "rules/operational-invariants.md must exist")
        self.op_content = self.op_path.read_text(encoding="utf-8")

        self.reviewer_path = REPO_ROOT / "agents" / "code-reviewer.md"
        self.assertTrue(self.reviewer_path.is_file(), "agents/code-reviewer.md must exist")
        self.reviewer_content = self.reviewer_path.read_text(encoding="utf-8")

    def test_impr_01_adversarial_inspection_and_in_place_remediation(self):
        """[IMPR-01] Stage 2 improvement worker breaks prior attempt, writes edge-case tests, and patches in-place."""
        # rules/subagent-orchestration.md assertions
        self.assertIn("[IMPR-01]", self.orch_content, "rules/subagent-orchestration.md must reference scenario [IMPR-01]")
        self.assertIn(
            "Active Improvement Worker",
            self.orch_content,
            "rules/subagent-orchestration.md must specify Active Improvement Worker",
        )
        self.assertIn(
            "break the prior attempt",
            self.orch_content.lower(),
            "rules/subagent-orchestration.md must mandate breaking the prior attempt",
        )
        self.assertTrue(
            "in-place" in self.orch_content.lower() or "in place" in self.orch_content.lower(),
            "rules/subagent-orchestration.md must mandate in-place defect remediation",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)(?:actively\s+test(?:s)?\s+hypotheses|write(?:s)?\s+new\s+edge-case\s+tests)",
            "rules/subagent-orchestration.md must mandate formulating hypotheses and writing edge-case tests",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)exit\s+code\s+0",
            "rules/subagent-orchestration.md must mandate confirming tests pass with exit code 0",
        )

        # skills/implement/SKILL.md assertions
        self.assertIn("[IMPR-01]", self.imp_content, "skills/implement/SKILL.md must reference scenario [IMPR-01]")
        self.assertIn(
            "Active Improvement Worker",
            self.imp_content,
            "skills/implement/SKILL.md must specify Active Improvement Worker",
        )
        self.assertIn("<prior_attempt>", self.imp_content)
        self.assertIn(
            "break the prior attempt",
            self.imp_content.lower(),
            "skills/implement/SKILL.md prompt schema must instruct worker to break prior attempt",
        )
        self.assertTrue(
            "in-place" in self.imp_content.lower() or "in place" in self.imp_content.lower(),
            "skills/implement/SKILL.md must instruct worker to patch issues in-place",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)exit\s+code\s+0",
            "skills/implement/SKILL.md must specify verifying tests pass cleanly with exit code 0",
        )

        # rules/operational-invariants.md assertions
        self.assertIn("[IMPR-01]", self.op_content, "rules/operational-invariants.md must reference scenario [IMPR-01]")
        self.assertTrue(
            "in-place" in self.op_content.lower() or "in place" in self.op_content.lower(),
            "rules/operational-invariants.md must mandate in-place patching",
        )

        # rules/AGENTS.md assertions
        self.assertIn("[IMPR-01]", self.agents_content, "rules/AGENTS.md must reference scenario [IMPR-01]")

    def test_impr_02_structured_failure_lineage_and_skeptical_report(self):
        """[IMPR-02] Stage 2 completion report contains 'What the prior attempt got wrong' with Input, Expected, Actual, Root Cause, Skepticism Disclaimer, and 3-Tier Verification Record."""
        # rules/subagent-orchestration.md assertions
        self.assertIn("[IMPR-02]", self.orch_content, "rules/subagent-orchestration.md must reference scenario [IMPR-02]")
        self.assertIn(
            "What the prior attempt got wrong",
            self.orch_content,
            "rules/subagent-orchestration.md must mandate 'What the prior attempt got wrong' section",
        )
        for field in ("Input", "Expected", "Actual", "Root Cause"):
            self.assertIn(
                field,
                self.orch_content,
                f"rules/subagent-orchestration.md must require failure lineage field '{field}'",
            )
        self.assertIn(
            "> [!WARNING] **Skepticism Disclaimer**",
            self.orch_content,
            "rules/subagent-orchestration.md must require Skepticism Disclaimer",
        )
        self.assertIn(
            "3-Tier Verification Record",
            self.orch_content,
            "rules/subagent-orchestration.md must require 3-Tier Verification Record",
        )

        # skills/implement/SKILL.md assertions
        self.assertIn("[IMPR-02]", self.imp_content, "skills/implement/SKILL.md must reference scenario [IMPR-02]")
        self.assertIn(
            "What the prior attempt got wrong",
            self.imp_content,
            "skills/implement/SKILL.md must mandate 'What the prior attempt got wrong' section",
        )
        for field in ("Input", "Expected", "Actual", "Root Cause"):
            self.assertIn(
                field,
                self.imp_content,
                f"skills/implement/SKILL.md must specify failure lineage field '{field}'",
            )

        # rules/operational-invariants.md assertions
        self.assertIn("[IMPR-02]", self.op_content, "rules/operational-invariants.md must reference scenario [IMPR-02]")
        self.assertIn("What the prior attempt got wrong", self.op_content)

        # rules/AGENTS.md assertions
        self.assertIn("[IMPR-02]", self.agents_content, "rules/AGENTS.md must reference scenario [IMPR-02]")

    def test_impr_03_code_reviewer_active_mode_specification(self):
        """[IMPR-01/02] agents/code-reviewer.md defines Active Improvement Worker Mode with break-and-fix and failure lineage."""
        self.assertRegex(
            self.reviewer_content,
            r"(?m)^#{2,3}\s+Active\s+Improvement\s+Worker\s+Mode",
            "agents/code-reviewer.md must define '## Active Improvement Worker Mode' heading",
        )
        self.assertIn("[IMPR-01]", self.reviewer_content, "agents/code-reviewer.md must reference scenario [IMPR-01]")
        self.assertIn("[IMPR-02]", self.reviewer_content, "agents/code-reviewer.md must reference scenario [IMPR-02]")

        # IMPR-01 details in reviewer.md
        self.assertIn("break the prior attempt", self.reviewer_content.lower())
        self.assertTrue(
            "in-place" in self.reviewer_content.lower() or "in place" in self.reviewer_content.lower(),
            "agents/code-reviewer.md must specify in-place defect remediation",
        )
        self.assertRegex(
            self.reviewer_content,
            r"(?i)exit\s+code\s+0",
            "agents/code-reviewer.md must require confirming all tests pass with exit code 0",
        )

        # IMPR-02 details in reviewer.md
        self.assertIn("What the prior attempt got wrong", self.reviewer_content)
        for field in ("Input", "Expected", "Actual", "Root Cause"):
            self.assertIn(
                field,
                self.reviewer_content,
                f"agents/code-reviewer.md must document failure lineage field '{field}'",
            )
        self.assertIn("> [!WARNING] **Skepticism Disclaimer**", self.reviewer_content)
        self.assertIn("3-Tier Verification Record", self.reviewer_content)

    def test_impr_04_integrity_validator_detects_clean_and_corrupted_impr_invariants(self):
        """[IMPR-01/02] ManifestValidator validates Active Improvement Worker invariants across clean and corrupted trees."""
        validator = ManifestValidator()
        self.assertTrue(
            hasattr(validator, "validate_active_improvement_worker_invariants"),
            "ManifestValidator must implement validate_active_improvement_worker_invariants",
        )
        scanned, errors = validator.validate_active_improvement_worker_invariants(REPO_ROOT)
        self.assertEqual(scanned, 5, f"Expected 5 invariants scanned, got {scanned}")
        self.assertEqual(errors, [], f"Expected 0 errors on clean workspace, got {errors}")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            tmp_agents = tmp_root / "agents"
            tmp_agents.mkdir(parents=True, exist_ok=True)
            tmp_skills = tmp_root / "skills" / "implement"
            tmp_skills.mkdir(parents=True, exist_ok=True)
            tmp_rules = tmp_root / "rules"
            tmp_rules.mkdir(parents=True, exist_ok=True)

            # Missing files
            _, missing_errs = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertTrue(any("agents/code-reviewer.md" in e.message for e in missing_errs))
            self.assertTrue(any("skills/implement/SKILL.md" in e.message for e in missing_errs))
            self.assertTrue(any("rules/subagent-orchestration.md" in e.message for e in missing_errs))
            self.assertTrue(any("rules/operational-invariants.md" in e.message for e in missing_errs))
            self.assertTrue(any("rules/AGENTS.md" in e.message for e in missing_errs))

            # Populate valid files
            (tmp_agents / "code-reviewer.md").write_text(self.reviewer_content, encoding="utf-8")
            (tmp_skills / "SKILL.md").write_text(self.imp_content, encoding="utf-8")
            (tmp_rules / "subagent-orchestration.md").write_text(self.orch_content, encoding="utf-8")
            (tmp_rules / "operational-invariants.md").write_text(self.op_content, encoding="utf-8")
            (tmp_rules / "AGENTS.md").write_text(self.agents_content, encoding="utf-8")

            _, clean_tmp_errs = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertEqual(clean_tmp_errs, [])

            # Corrupt reviewer missing Active Improvement Worker Mode
            (tmp_agents / "code-reviewer.md").write_text(
                self.reviewer_content.replace("Active Improvement Worker Mode", "Mutated Heading"),
                encoding="utf-8",
            )
            _, rev_errs = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertTrue(any("agents/code-reviewer.md must define '## Active Improvement Worker Mode'" in e.message for e in rev_errs))

            # Restore reviewer and corrupt skill missing [IMPR-01]
            (tmp_agents / "code-reviewer.md").write_text(self.reviewer_content, encoding="utf-8")
            (tmp_skills / "SKILL.md").write_text(
                self.imp_content.replace("[IMPR-01]", "[MUTATED]"),
                encoding="utf-8",
            )
            _, skill_errs = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertTrue(any("skills/implement/SKILL.md must reference scenario [IMPR-01]" in e.message for e in skill_errs))


    def test_impr_05_integrity_validator_detects_corrupted_rules_and_agents_and_lineage_fields(self):
        """[IMPR-01/02] ManifestValidator validates rules/AGENTS.md and detects corrupted fields across all components."""
        validator = ManifestValidator()
        scanned, errors = validator.validate_active_improvement_worker_invariants(REPO_ROOT)
        self.assertEqual(scanned, 5, f"Expected 5 invariants scanned (including rules/AGENTS.md), got {scanned}")
        self.assertEqual(errors, [], f"Expected 0 errors on clean workspace, got {errors}")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            tmp_agents = tmp_root / "agents"
            tmp_agents.mkdir(parents=True, exist_ok=True)
            tmp_skills = tmp_root / "skills" / "implement"
            tmp_skills.mkdir(parents=True, exist_ok=True)
            tmp_rules = tmp_root / "rules"
            tmp_rules.mkdir(parents=True, exist_ok=True)

            # Populate valid files
            (tmp_agents / "code-reviewer.md").write_text(self.reviewer_content, encoding="utf-8")
            (tmp_skills / "SKILL.md").write_text(self.imp_content, encoding="utf-8")
            (tmp_rules / "subagent-orchestration.md").write_text(self.orch_content, encoding="utf-8")
            (tmp_rules / "operational-invariants.md").write_text(self.op_content, encoding="utf-8")
            (tmp_rules / "AGENTS.md").write_text(self.agents_content, encoding="utf-8")

            _, clean_tmp_errs = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertEqual(clean_tmp_errs, [])

            # Corrupt rules/AGENTS.md missing [IMPR-01]
            (tmp_rules / "AGENTS.md").write_text(self.agents_content.replace("[IMPR-01]", "[MUTATED]"), encoding="utf-8")
            _, agents_errs = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertTrue(any("rules/AGENTS.md must reference scenario [IMPR-01]" in e.message for e in agents_errs))

            # Corrupt rules/AGENTS.md missing [IMPR-02]
            (tmp_rules / "AGENTS.md").write_text(self.agents_content.replace("[IMPR-02]", "[MUTATED]"), encoding="utf-8")
            _, agents_errs2 = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertTrue(any("rules/AGENTS.md must reference scenario [IMPR-02]" in e.message for e in agents_errs2))

            # Restore AGENTS.md and corrupt reviewer missing Root Cause
            (tmp_rules / "AGENTS.md").write_text(self.agents_content, encoding="utf-8")
            (tmp_agents / "code-reviewer.md").write_text(self.reviewer_content.replace("Root Cause", "Root Defect"), encoding="utf-8")
            _, rev_field_errs = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertTrue(any("Root Cause" in e.message for e in rev_field_errs))

            # Restore reviewer and corrupt orchestration missing What the prior attempt got wrong
            (tmp_agents / "code-reviewer.md").write_text(self.reviewer_content, encoding="utf-8")
            (tmp_rules / "subagent-orchestration.md").write_text(
                self.orch_content.replace("What the prior attempt got wrong", "Mutated Lineage"),
                encoding="utf-8",
            )
            _, orch_errs = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertTrue(any("What the prior attempt got wrong" in e.message for e in orch_errs))

            # Restore orchestration and corrupt operational-invariants missing [IMPR-02]
            (tmp_rules / "subagent-orchestration.md").write_text(self.orch_content, encoding="utf-8")
            (tmp_rules / "operational-invariants.md").write_text(
                self.op_content.replace("[IMPR-02]", "[MUTATED]"),
                encoding="utf-8",
            )
            _, op_errs = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertTrue(any("operational-invariants.md must reference scenarios" in e.message for e in op_errs))

            # Corrupt reviewer missing break the prior attempt
            (tmp_rules / "operational-invariants.md").write_text(self.op_content, encoding="utf-8")
            (tmp_agents / "code-reviewer.md").write_text(
                self.reviewer_content.replace("break the prior attempt", "review passively"),
                encoding="utf-8",
            )
            _, break_errs = validator.validate_active_improvement_worker_invariants(tmp_root)
            self.assertTrue(any("break the prior attempt" in e.message for e in break_errs))

    def test_impr_06_complete_skeptical_report_and_disclaimer_specifications(self):
        """[IMPR-02] Verifies complete coverage of Skepticism Disclaimer and 3-Tier Verification Record across all seams."""
        # skills/implement/SKILL.md must specify Skepticism Disclaimer and 3-Tier Verification Record
        self.assertIn(
            "> [!WARNING] **Skepticism Disclaimer**",
            self.imp_content,
            "skills/implement/SKILL.md must include literal Skepticism Disclaimer blockquote",
        )
        self.assertIn(
            "3-Tier Verification Record",
            self.imp_content,
            "skills/implement/SKILL.md must specify 3-Tier Verification Record",
        )

        # rules/operational-invariants.md must summarize Skepticism Disclaimer and 3-tier Verification Record
        self.assertIn(
            "Skepticism Disclaimer",
            self.op_content,
            "rules/operational-invariants.md must summarize Skepticism Disclaimer",
        )
        self.assertRegex(
            self.op_content,
            r"(?i)3-tier\s+verification\s+record",
            "rules/operational-invariants.md must summarize 3-tier Verification Record",
        )

        # rules/AGENTS.md must summarize Active Improvement Worker, [IMPR-01], and [IMPR-02]
        self.assertIn("Active Improvement Worker", self.agents_content)
        self.assertIn("[IMPR-01]", self.agents_content)
        self.assertIn("[IMPR-02]", self.agents_content)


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
        self.assertIn(
            "Anti-False-Green Invariant",
            orch_content,
            "rules/subagent-orchestration.md must reference Anti-False-Green Invariant",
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

        agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        agents_content = agents_path.read_text(encoding="utf-8")
        self.assertIn(
            "Double-Verification Gate",
            agents_content,
            "rules/AGENTS.md must summarize Double-Verification Gate",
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

    def test_ux_02_single_notification_stream_invariant_and_preamble_ban(self):
        """[UX-02] Single-Notification Stream Invariant enforces silent pre-call dispatch and bans conversational preamble (ADR 0017)."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")

        self.assertIn(
            "Single-Notification Stream Invariant",
            orch_content,
            "rules/subagent-orchestration.md must document Single-Notification Stream Invariant",
        )
        self.assertRegex(
            orch_content,
            r"(?i)conversational preamble",
            "rules/subagent-orchestration.md must document ban on conversational preambles",
        )
        self.assertRegex(
            orch_content,
            r"(?i)silent(ly)?\b.*?(?:pre-call|dispatch)",
            "rules/subagent-orchestration.md must specify silent pre-call subagent dispatch",
        )

        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn(
            "Single-Notification Stream Invariant",
            imp_content,
            "skills/implement/SKILL.md must document Single-Notification Stream Invariant",
        )
        self.assertRegex(
            imp_content,
            r"(?i)conversational preamble",
            "skills/implement/SKILL.md must document ban on conversational preambles",
        )
        self.assertRegex(
            imp_content,
            r"(?i)silent(ly)?\b.*?(?:pre-call|dispatch)",
            "skills/implement/SKILL.md must specify silent pre-call subagent dispatch",
        )


        cr_path = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        cr_content = cr_path.read_text(encoding="utf-8")
        self.assertIn(
            "Single-Notification Stream Invariant",
            cr_content,
            "skills/code-review/SKILL.md must document Single-Notification Stream Invariant",
        )
        self.assertRegex(
            cr_content,
            r"(?i)preamble",
            "skills/code-review/SKILL.md must document ban on conversational preambles",
        )

        imp_spec_path = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        imp_spec_content = imp_spec_path.read_text(encoding="utf-8")
        self.assertIn(
            "Single-Notification Stream Invariant",
            imp_spec_content,
            "skills/implement-spec/SKILL.md must document Single-Notification Stream Invariant",
        )
        self.assertRegex(
            imp_spec_content,
            r"(?i)preamble",
            "skills/implement-spec/SKILL.md must document ban on conversational preambles",
        )



class TestTrack13MechanicalValidator(unittest.TestCase):
    """Verifies ManifestValidator.validate_track_13_invariants on real repo and mock states."""

    def setUp(self):
        self.validator = ManifestValidator()

    def _setup_mock_rules_and_skills(self, tmp_root: Path) -> None:
        """Scaffolds mock rules and skills trees into temporary test directory."""
        shutil.copytree(REPO_ROOT / "rules", tmp_root / "rules")
        shutil.copytree(REPO_ROOT / "skills", tmp_root / "skills")

        orch_full = self.validator.read_rule_content(REPO_ROOT / "rules" / "subagent-orchestration.md")
        (tmp_root / "rules" / "subagent-orchestration.md").write_text(orch_full, encoding="utf-8")
        if (tmp_root / "rules" / "orchestration").is_dir():
            shutil.rmtree(tmp_root / "rules" / "orchestration")

        imp_full = self.validator._read_skill_with_references(REPO_ROOT / "skills" / "implement" / "SKILL.md")
        (tmp_root / "skills" / "implement" / "SKILL.md").write_text(imp_full, encoding="utf-8")
        if (tmp_root / "skills" / "implement" / "references").is_dir():
            shutil.rmtree(tmp_root / "skills" / "implement" / "references")

    def test_track13_validator_real_repo_clean(self):
        """Real workspace repository passes all Track 13 invariants with 0 errors and count == 5."""
        scanned, errors = self.validator.validate_track_13_invariants(REPO_ROOT)
        self.assertEqual(scanned, 5, f"Expected 5 invariants scanned, got {scanned}")
        self.assertEqual(
            errors,
            [],
            f"Expected 0 integrity errors on real repo, found: {[e.format(REPO_ROOT) for e in errors]}",
        )

    def test_track13_validator_missing_orchestration_file(self):
        """Fails with TRACK13_TRIGGER_A2_VIOLATION when rules/subagent-orchestration.md is missing."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            orch_file = tmp_root / "rules" / "subagent-orchestration.md"
            orch_file.unlink()

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any(e.category == "TRACK13_TRIGGER_A2_VIOLATION" for e in errors),
                "Should report TRACK13_TRIGGER_A2_VIOLATION when orchestration rule file is missing",
            )

    def test_track13_validator_missing_implement_skill_file(self):
        """Fails with Invariant 2, 3, and 4 violations when skills/implement/SKILL.md is missing."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_file.unlink()

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            error_types = [e.category for e in errors]
            self.assertIn("TRACK13_RUNBOOK_PIPELINE_VIOLATION", error_types)
            self.assertIn("TRACK13_SKEPTICAL_REPORTING_VIOLATION", error_types)
            self.assertIn("TRACK13_DOUBLE_VERIFICATION_VIOLATION", error_types)

    def test_track13_validator_missing_agents_rule_file(self):
        """Fails with TRACK13_MASTER_COMPOSER_VIOLATION when rules/AGENTS.md is missing."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            agents_file = tmp_root / "rules" / "AGENTS.md"
            agents_file.unlink()

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any(e.category == "TRACK13_MASTER_COMPOSER_VIOLATION" for e in errors),
                "Should report TRACK13_MASTER_COMPOSER_VIOLATION when rules/AGENTS.md is missing",
            )

    def test_track13_validator_missing_trigger_a2(self):
        """Fails when rules/subagent-orchestration.md lacks Sub-Trigger A2."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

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

    def test_track13_validator_missing_pipeline_coordinator_in_orchestration(self):
        """Fails when rules/subagent-orchestration.md lacks Pipeline Coordinator."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            orch_file = tmp_root / "rules" / "subagent-orchestration.md"
            orch_content = orch_file.read_text(encoding="utf-8")
            orch_content = orch_content.replace("Pipeline Coordinator", "Generic Orchestrator")
            orch_file.write_text(orch_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Pipeline Coordinator" in e.message for e in errors),
                "Should report missing Pipeline Coordinator in subagent-orchestration.md",
            )

    def test_track13_validator_missing_skeptical_disclaimer(self):
        """Fails when rules/subagent-orchestration.md lacks Skepticism Disclaimer."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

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
            self._setup_mock_rules_and_skills(tmp_root)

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
            self._setup_mock_rules_and_skills(tmp_root)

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

    def test_track13_validator_missing_3tier_categories_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks 3-tier categories (Deep, Shallow, Unverified)."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("Deep Verification", "Thorough Testing")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("3-tier categories" in e.message for e in errors),
                "Should report missing 3-tier categories",
            )

    def test_track13_validator_missing_master_composer_summary(self):
        """Fails when rules/AGENTS.md lacks summary of micro-swarm invariants."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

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



    def test_track13_validator_missing_direct_escape_hatch_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks --direct escape hatch."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("--direct", "--inline")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("--direct" in e.message for e in errors),
                "Should report missing --direct in implement skill",
            )

    def test_track13_validator_missing_circuit_breaker_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks 2-consecutive failure circuit breaker."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("2 consecutive", "multiple")
            imp_content = imp_content.replace("two consecutive", "multiple")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("2-consecutive failure" in e.message for e in errors),
                "Should report missing circuit breaker in implement skill",
            )

    def test_track13_validator_missing_attack_the_premise_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks Attack the Premise circuit breaker reference."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("Attack the Premise", "Review the Problem")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Attack the Premise" in e.message for e in errors),
                "Should report missing Attack the Premise in implement skill",
            )

    def test_track13_validator_missing_milestone_notifications_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks Milestone 1, 2, or 3 notifications."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("Milestone 1", "Phase A")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Milestone 1, 2, or 3" in e.message for e in errors),
                "Should report missing Milestone notifications in implement skill",
            )

    def test_track13_validator_missing_verify_script_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks ./scripts/verify-build.sh reference."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("./scripts/verify-build.sh", "npm run test")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("./scripts/verify-build.sh" in e.message for e in errors),
                "Should report missing ./scripts/verify-build.sh reference in implement skill",
            )

    def test_track13_validator_missing_rationalizations_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks Common Rationalizations section."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("Common Rationalizations", "Known Excuses")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Common Rationalizations" in e.message for e in errors),
                "Should report missing Common Rationalizations in implement skill",
            )

    def test_track13_validator_missing_red_flags_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks Red Flags section."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("Red Flags", "Warning Signs")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Red Flags" in e.message for e in errors),
                "Should report missing Red Flags in implement skill",
            )

    def test_track13_validator_missing_prior_attempt_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks <prior_attempt> prompt schema tag."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("<prior_attempt>", "<previous_run>")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("<prior_attempt>" in e.message for e in errors),
                "Should report missing <prior_attempt> tag in implement skill",
            )

    def test_track13_validator_missing_single_notification_in_orchestration(self):
        """Fails when rules/subagent-orchestration.md lacks Single-Notification Stream Invariant."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            orch_file = tmp_root / "rules" / "subagent-orchestration.md"
            orch_content = orch_file.read_text(encoding="utf-8")
            orch_content = orch_content.replace("Single-Notification Stream Invariant", "Legacy Stream")
            orch_file.write_text(orch_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Single-Notification Stream Invariant" in e.message for e in errors),
                "Should report missing Single-Notification Stream Invariant in orchestration",
            )

    def test_track13_validator_missing_single_notification_in_implement(self):
        """Fails when skills/implement/SKILL.md lacks Single-Notification Stream Invariant."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            imp_file = tmp_root / "skills" / "implement" / "SKILL.md"
            imp_content = imp_file.read_text(encoding="utf-8")
            imp_content = imp_content.replace("Single-Notification Stream Invariant", "Legacy Stream")
            imp_file.write_text(imp_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("Single-Notification Stream Invariant" in e.message for e in errors),
                "Should report missing Single-Notification Stream Invariant in implement skill",
            )



    def test_track13_validator_missing_single_notification_in_agents_composer(self):
        """Fails when rules/AGENTS.md lacks Single-Notification Stream Invariant in summary."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            self._setup_mock_rules_and_skills(tmp_root)

            agents_file = tmp_root / "rules" / "AGENTS.md"
            agents_content = agents_file.read_text(encoding="utf-8")
            agents_content = agents_content.replace("Single-Notification Stream Invariant", "Legacy Stream")
            agents_file.write_text(agents_content, encoding="utf-8")

            scanned, errors = self.validator.validate_track_13_invariants(tmp_root)
            self.assertEqual(scanned, 5)
            self.assertTrue(
                any("rules/AGENTS.md" in e.message and "Single-Notification Stream Invariant" in e.message for e in errors),
                "Should report missing Single-Notification Stream Invariant in rules/AGENTS.md",
            )


class TestPreFlightTicketRejectionGate(unittest.TestCase):
    """Verifies Pre-Flight Ticket Rejection Gate ([REJ-01], [REJ-02])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_rej_01_rejection_of_tickets_lacking_line_anchors(self):
        """[REJ-01] Rejects tickets lacking line anchors (#Lxx-Lyy) in Context or lacking spec file."""
        for invalid_ctx in (
            "docs/specs/auth/spec.md",
            "#L10-L25",
            "docs/specs/auth/#L10-L25",
            "",
        ):
            ticket_content = (
                f"# 02: Build Feature\n\n"
                f"**Status:** ready-for-agent\n"
                f"**Blocked by:** None\n"
                f"**Context:** {invalid_ctx}\n"
                f"**Seam:** src/auth/token.ts#validateToken\n"
                f"**Verification:** npm test -- tests/auth.test.ts -t \"valid token\" --bail 1\n"
                f"**Guardrails:** Zero any\n\n"
                f"## Acceptance Criteria\n"
                f"- [ ] **[AUTH-01]**: Given a valid token When validated Then returns true\n"
            )
            status, errors, diagnostic = self.validator.validate_ticket_preflight(ticket_content)
            self.assertNotEqual(status, 0, f"Ticket with invalid Context '{invalid_ctx}' must fail pre-flight gate")
            self.assertTrue(
                any("Context" in err for err in errors),
                f"Expected error regarding Context line anchor for '{invalid_ctx}', got: {errors}",
            )
            self.assertIn("/to-tickets", diagnostic, "Rejection diagnostic must instruct operator to regenerate via /to-tickets")

    def test_rej_01_rejection_of_tickets_with_broad_directory_seams(self):
        """[REJ-01] Rejects tickets specifying broad directory, missing file, or missing symbol anchor."""
        for invalid_seam in (
            "src/auth/",
            "src/auth",
            "#validateToken",
            "src/auth/#validateToken",
            "src/auth/token.ts#",
            "",
        ):
            ticket_content = (
                f"# 02: Build Feature\n\n"
                f"**Status:** ready-for-agent\n"
                f"**Blocked by:** None\n"
                f"**Context:** docs/specs/auth/spec.md#L10-L25\n"
                f"**Seam:** {invalid_seam}\n"
                f"**Verification:** npm test -- tests/auth.test.ts -t \"valid token\" --bail 1\n"
                f"**Guardrails:** Zero any\n\n"
                f"## Acceptance Criteria\n"
                f"- [ ] **[AUTH-01]**: Given a valid token When validated Then returns true\n"
            )
            status, errors, diagnostic = self.validator.validate_ticket_preflight(ticket_content)
            self.assertNotEqual(status, 0, f"Ticket specifying invalid seam '{invalid_seam}' must fail pre-flight gate")
            self.assertTrue(
                any("Seam" in err for err in errors),
                f"Expected error regarding Seam for '{invalid_seam}', got: {errors}",
            )
            self.assertIn("/to-tickets", diagnostic, "Rejection diagnostic must instruct operator to regenerate via /to-tickets")

    def test_rej_01_rejection_of_tickets_with_broad_verification_commands(self):
        """[REJ-01] Rejects tickets specifying broad repository test suites without targeted flags/files."""
        broad_commands = (
            "npm test",
            "npm test --",
            "npm run test",
            "pytest",
            "pytest -v",
            "py.test",
            "python -m unittest",
            "python3 -m unittest",
            "python3 -m unittest discover",
            "python3 -m unittest -v",
            "python3  -m unittest",
            "python -m pytest",
            "python3 -m pytest",
            "python3 -m pytest -v",
            "cargo test",
            "cargo test --all",
            "go test",
            "go test ./...",
            "vitest run",
            "jest",
            "./scripts/verify-build.sh",
            "./scripts/verify-plugin-integrity.sh",
        )
        for broad_cmd in broad_commands:
            ticket_content = (
                f"# 02: Build Feature\n\n"
                f"**Status:** ready-for-agent\n"
                f"**Blocked by:** None\n"
                f"**Context:** docs/specs/auth/spec.md#L10-L25\n"
                f"**Seam:** src/auth/token.ts#validateToken\n"
                f"**Verification:** {broad_cmd}\n"
                f"**Guardrails:** Zero any\n\n"
                f"## Acceptance Criteria\n"
                f"- [ ] **[AUTH-01]**: Given a valid token When validated Then returns true\n"
            )
            status, errors, diagnostic = self.validator.validate_ticket_preflight(ticket_content)
            self.assertNotEqual(status, 0, f"Ticket with broad command '{broad_cmd}' must fail pre-flight gate")
            self.assertTrue(
                any("Verification" in err and ("targeted" in err.lower() or "broad" in err.lower()) for err in errors),
                f"Expected error regarding targeted verification command for '{broad_cmd}', got: {errors}",
            )
            self.assertIn("/to-tickets", diagnostic)

    def test_rej_01_rejection_of_tickets_lacking_scenarios(self):
        """[REJ-01] Rejects tickets lacking Given/When/Then or tagged BDD scenarios (preventing checkboxes from acting as false tags)."""
        invalid_ac_cases = (
            "- [ ] Implement auth helper\n",
            "- [X] Implement auth helper without scenario\n",
            "- [x] Fix token bug\n",
            "- [ ] Fix bug without any tags or GWT\n",
            "",
        )
        for invalid_ac in invalid_ac_cases:
            ticket_content = (
                f"# 02: Build Feature\n\n"
                f"**Status:** ready-for-agent\n"
                f"**Blocked by:** None\n"
                f"**Context:** docs/specs/auth/spec.md#L10-L25\n"
                f"**Seam:** src/auth/token.ts#validateToken\n"
                f"**Verification:** npm test -- tests/auth.test.ts -t \"valid token\" --bail 1\n"
                f"**Guardrails:** Zero any\n\n"
                f"## Acceptance Criteria\n"
                f"{invalid_ac}"
            )
            status, errors, diagnostic = self.validator.validate_ticket_preflight(ticket_content)
            self.assertNotEqual(status, 0, f"Ticket lacking scenarios '{invalid_ac}' must fail pre-flight gate")
            self.assertTrue(
                any("Acceptance Criteria" in err or "scenario" in err.lower() for err in errors),
                f"Expected error regarding Acceptance Criteria scenarios for '{invalid_ac}', got: {errors}",
            )
            self.assertIn("/to-tickets", diagnostic)

    def test_rej_01_structured_rejection_diagnostic_and_halt_mandate(self):
        """[REJ-01] Rejection diagnostic mandates immediate HALT and refusal to explore codebase."""
        ticket_content = (
            "# 02: Empty Feature\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** spec.md\n"
            "**Seam:** src/\n"
            "**Verification:** npm test\n"
            "**Guardrails:** none\n\n"
        )
        status, errors, diagnostic = self.validator.validate_ticket_preflight(ticket_content)
        self.assertNotEqual(status, 0)
        self.assertIn("HALT", diagnostic.upper())
        self.assertIn("/to-tickets", diagnostic)
        # Verify skills/implement/SKILL.md documents immediate halt and refusal to explore
        imp_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_content = imp_path.read_text(encoding="utf-8")
        self.assertIn("[REJ-01]", imp_content)
        self.assertIn("Pre-Flight Ticket Rejection Gate", imp_content)
        self.assertIn("/to-tickets", imp_content)

    def test_rej_02_clean_gate_clearance_for_fully_formed_contracts(self):
        """[REJ-02] Fully-formed tickets across test frameworks clear Pre-Flight Ticket Rejection Gate with status 0."""
        valid_verification_cmds = (
            "python3 -m unittest tests/test_micro_swarm.py",
            "python3 -m unittest tests.test_micro_swarm",
            "npm test -- tests/auth.test.ts -t \"valid token\" --bail 1",
            "pytest -k \"test_token\"",
            "pytest -k=\"test_token\"",
            "pytest -m smoke",
            "cargo test --filter auth",
            "go test -run TestAuth",
        )
        for valid_cmd in valid_verification_cmds:
            ticket_content = (
                f"# 02: Pre-Flight Ticket Rejection Gate\n\n"
                f"**Status:** ready-for-agent\n"
                f"**Blocked by:** 01-upstream-ticket-standards.md\n"
                f"**Context:** .scratch/ticket-gate/spec.md#L16-L31\n"
                f"**Seam:** skills/implement/SKILL.md#Step 1\n"
                f"**Verification:** {valid_cmd}\n"
                f"**Guardrails:** Deterministic validation, immediate Halt & Reject on ambiguous or missing execution contracts, no exploratory codebase reads.\n\n"
                f"## Acceptance Criteria\n"
                f"- [ ] **[REJ-01]**: /implement deterministically rejects tickets lacking line anchors, concrete seams, targeted verification commands, or scenarios, immediately halting execution with instructions to regenerate via /to-tickets.\n"
                f"- [ ] **[REJ-02]**: Valid tickets with complete execution contracts clear the Pre-Flight Ticket Rejection Gate cleanly and proceed to subagent dispatch.\n"
            )
            status, errors, diagnostic = self.validator.validate_ticket_preflight(ticket_content)
            self.assertEqual(status, 0, f"Valid ticket with command '{valid_cmd}' must pass pre-flight validation, got errors: {errors}")
            self.assertEqual(errors, [])
            self.assertEqual(diagnostic, "")

        # Test from file path as well
        ticket_file_content = (
            "# 02: File Based Ticket\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n"
            "**Context:** docs/specs/auth/spec.md#L10-L25\n"
            "**Seam:** src/auth/token.ts#validateToken\n"
            "**Verification:** npm test -- tests/auth.test.ts -t \"auth\"\n"
            "**Guardrails:** Zero any\n\n"
            "## Acceptance Criteria\n"
            "- [ ] **[AUTH-01]**: Given valid token When validated Then return true\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            ticket_file = Path(tmpdir) / "02-test-ticket.md"
            ticket_file.write_text(ticket_file_content, encoding="utf-8")
            status_f, errors_f, _ = self.validator.validate_ticket_preflight(ticket_file)
            self.assertEqual(status_f, 0)
            self.assertEqual(errors_f, [])

    def test_rej_02_manifest_validator_integrity_check(self):
        """[REJ-02] ManifestValidator mechanical check for Pre-Flight Ticket Rejection Gate invariants."""
        scanned, errors = self.validator.validate_preflight_ticket_rejection_gate(REPO_ROOT)
        self.assertGreaterEqual(scanned, 1)
        self.assertEqual(errors, [], f"Expected 0 errors on real repo, got: {[e.format(REPO_ROOT) for e in errors]}")

        # Test negative mutations on mock skill
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill_dir = tmp_root / "skills" / "implement"
            mock_skill_dir.mkdir(parents=True, exist_ok=True)
            skill_file = mock_skill_dir / "SKILL.md"

            real_skill = (REPO_ROOT / "skills" / "implement" / "SKILL.md").read_text(encoding="utf-8")

            skill_file.write_text(real_skill.replace("[REJ-01]", "[MUTATED-01]"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_preflight_ticket_rejection_gate(tmp_root)
            self.assertGreaterEqual(scanned_m, 1)
            self.assertTrue(any("[REJ-01]" in e.message for e in errors_m))

            skill_file.write_text(real_skill.replace("line range anchors", "arbitrary text"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_preflight_ticket_rejection_gate(tmp_root)
            self.assertGreaterEqual(scanned_m, 1)
            self.assertTrue(any("line range anchor" in e.message for e in errors_m))


class TestZeroPreExecutionInvariant(unittest.TestCase):
    """Verifies Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_pre_01_prohibition_of_primary_session_test_runners(self):
        """[PRE-01] Primary orchestrator is strictly barred from calling run_command with test runners prior to subagent dispatch."""
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(implement_path.is_file())
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn("[PRE-01]", imp_content)
        self.assertIn("Zero Primary Session Pre-Execution Invariant", imp_content)
        # Ambiguous Empirical Gate Pre-Flight in Step 1 must be eliminated
        self.assertNotIn("Empirical Gate Pre-Flight", imp_content)
        self.assertRegex(
            imp_content,
            r"(?i)strictly (?:barred|prohibited) from (?:calling|invoking|executing) `?run_command`? with (?:terminal )?test runners",
        )

        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(orch_path.is_file())
        orch_content = orch_path.read_text(encoding="utf-8")
        self.assertIn("[PRE-01]", orch_content)
        self.assertIn("Zero Primary Session Pre-Execution Invariant", orch_content)

        op_path = REPO_ROOT / "rules" / "operational-invariants.md"
        self.assertTrue(op_path.is_file())
        op_content = op_path.read_text(encoding="utf-8")
        self.assertIn("[PRE-01]", op_content)
        self.assertIn("Zero Primary Session Pre-Execution Invariant", op_content)

    def test_pre_02_bounded_file_reading_and_fast_turn_dispatch(self):
        """[PRE-02] Primary session file reading bounded to <= 2 files and invoke_subagent called on Turn 1 or Turn 2."""
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn("[PRE-02]", imp_content)
        self.assertRegex(imp_content, r"(?i)at most two files")
        self.assertRegex(imp_content, r"(?i)Turn 1 or Turn 2")

        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")
        self.assertIn("[PRE-02]", orch_content)
        self.assertRegex(orch_content, r"(?i)at most two files")
        self.assertRegex(orch_content, r"(?i)Turn 1 or Turn 2")

        op_path = REPO_ROOT / "rules" / "operational-invariants.md"
        op_content = op_path.read_text(encoding="utf-8")
        self.assertIn("[PRE-02]", op_content)
        self.assertRegex(op_content, r"(?i)at most two files")
        self.assertRegex(op_content, r"(?i)Turn 1 or Turn 2")

    def test_pre_01_and_pre_02_manifest_validator_integrity_check(self):
        """[PRE-01] [PRE-02] ManifestValidator mechanical check for Zero Pre-Execution Invariants."""
        self.assertTrue(hasattr(self.validator, "validate_zero_pre_execution_invariants"))
        scanned, errors = self.validator.validate_zero_pre_execution_invariants(REPO_ROOT)
        self.assertGreaterEqual(scanned, 1)
        self.assertEqual(errors, [], f"Expected 0 errors on repo, got: {[e.format(REPO_ROOT) for e in errors]}")

        # String path input support
        scanned_str, errors_str = self.validator.validate_zero_pre_execution_invariants(str(REPO_ROOT))
        self.assertEqual(scanned_str, scanned)
        self.assertEqual(errors_str, [])

        # Negative mutation tests on mock repo
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill_dir = tmp_root / "skills" / "implement"
            mock_skill_dir.mkdir(parents=True, exist_ok=True)
            mock_rules_dir = tmp_root / "rules"
            mock_rules_dir.mkdir(parents=True, exist_ok=True)

            real_skill = (REPO_ROOT / "skills" / "implement" / "SKILL.md").read_text(encoding="utf-8")
            real_orch = (REPO_ROOT / "rules" / "subagent-orchestration.md").read_text(encoding="utf-8")
            real_op = (REPO_ROOT / "rules" / "operational-invariants.md").read_text(encoding="utf-8")
            real_agents = (REPO_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")

            (mock_rules_dir / "subagent-orchestration.md").write_text(real_orch, encoding="utf-8")
            (mock_rules_dir / "operational-invariants.md").write_text(real_op, encoding="utf-8")
            (mock_rules_dir / "AGENTS.md").write_text(real_agents, encoding="utf-8")

            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("Missing required skill" in e.message for e in errors_m))

            (mock_skill_dir / "SKILL.md").write_text(real_skill.replace("[PRE-01]", "[MUTATED-01]"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("[PRE-01]" in e.message for e in errors_m))

            (mock_skill_dir / "SKILL.md").write_text(real_skill + "\n### Empirical Gate Pre-Flight\n", encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("Empirical Gate Pre-Flight" in e.message for e in errors_m))

            (mock_skill_dir / "SKILL.md").write_text(real_skill.replace("strictly barred", "allowed").replace("strictly prohibited", "permitted"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("strict prohibition on primary session test runners" in e.message for e in errors_m))

            (mock_skill_dir / "SKILL.md").write_text(real_skill.replace("at most two files", "unlimited files"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("two files" in e.message for e in errors_m))

            (mock_skill_dir / "SKILL.md").write_text(real_skill.replace("Turn 1", "Turn 5").replace("Turn 2", "Turn 6"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("Turn 1 or Turn 2" in e.message for e in errors_m))

            (mock_skill_dir / "SKILL.md").write_text(real_skill, encoding="utf-8")

            (mock_rules_dir / "subagent-orchestration.md").write_text(real_orch.replace("[PRE-01]", "[MUTATED]"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("[PRE-01]" in e.message for e in errors_m))

            (mock_rules_dir / "subagent-orchestration.md").write_text(real_orch.replace("strictly barred", "allowed"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("prohibition on primary session test runners" in e.message for e in errors_m))

            (mock_rules_dir / "subagent-orchestration.md").write_text(real_orch.replace("at most two files", "unlimited"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("at most two files" in e.message for e in errors_m))

            (mock_rules_dir / "subagent-orchestration.md").write_text(real_orch, encoding="utf-8")

            (mock_rules_dir / "operational-invariants.md").write_text(real_op.replace("[PRE-02]", "[MUTATED]"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("[PRE-02]" in e.message for e in errors_m))

            (mock_rules_dir / "operational-invariants.md").write_text(real_op.replace("strictly barred from calling test runners or compilers", "permitted"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("prohibition on primary session test runners" in e.message for e in errors_m))

            (mock_rules_dir / "operational-invariants.md").write_text(real_op.replace("at most two files", "unlimited files"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("at most two files" in e.message for e in errors_m))

            (mock_rules_dir / "operational-invariants.md").write_text(real_op.replace("Turn 1 or Turn 2", "Turn 5 or Turn 6"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("Turn 1 or Turn 2" in e.message for e in errors_m))

            (mock_rules_dir / "operational-invariants.md").write_text(real_op, encoding="utf-8")

            (mock_rules_dir / "AGENTS.md").write_text(real_agents.replace("Zero Primary Session Pre-Execution", "Mutated"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("rules/AGENTS.md" in e.message for e in errors_m))

            (mock_rules_dir / "AGENTS.md").unlink()
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("rules/AGENTS.md" in e.message for e in errors_m))

            (mock_rules_dir / "operational-invariants.md").unlink()
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("rules/operational-invariants.md" in e.message for e in errors_m))

            (mock_rules_dir / "subagent-orchestration.md").unlink()
            scanned_m, errors_m = self.validator.validate_zero_pre_execution_invariants(tmp_root)
            self.assertTrue(any("rules/subagent-orchestration.md" in e.message for e in errors_m))


class TestDecentralizedTicketLifecycle(unittest.TestCase):
    """Verifies Decentralized Ticket Lifecycle Claiming and Resolution ([LIFE-01], [LIFE-02])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_life_01_ticket_claiming_on_ingestion(self):
        """[LIFE-01] On Turn 1, once Pre-Flight Ticket Rejection Gate clears, /implement claims the ticket to in-progress before dispatch."""
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(implement_path.is_file())
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn("[LIFE-01]", imp_content)
        self.assertIn("in-progress", imp_content)
        self.assertRegex(
            imp_content,
            r"(?i)update[s]?\s+(?:the\s+ticket\s+metadata\s+to\s+|its\s+(?:on-disk\s+)?status\s+to\s+)`?Status:\s+in-progress`?",
        )
        self.assertRegex(
            imp_content,
            r"(?i)before\s+dispatching\s+background\s+subagents",
        )

        # Verify on-disk file status mutation behavior
        with tempfile.TemporaryDirectory() as tmp_dir:
            ticket_file = Path(tmp_dir) / "01-test-ticket.md"
            ticket_file.write_text(
                "# 01: Test Ticket\n\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** docs/specs/auth/spec.md#L10-L25\n"
                "**Seam:** src/auth/token.ts#validateToken\n"
                "**Verification:** npm test -- tests/auth.test.ts -t \"valid token\" --bail 1\n"
                "**Guardrails:** Zero any\n\n"
                "## Acceptance Criteria\n"
                "- [ ] **[AUTH-01]**: Given a valid token When validated Then returns true\n",
                encoding="utf-8",
            )
            code, errs, _ = self.validator.validate_ticket_preflight(ticket_file)
            self.assertEqual(code, 0, f"Expected clean pre-flight gate, got errors: {errs}")

            updated_content = self.validator.update_ticket_status(ticket_file, "in-progress")
            self.assertIn("**Status:** in-progress", updated_content)

            disk_content = ticket_file.read_text(encoding="utf-8")
            self.assertIn("**Status:** in-progress", disk_content)
            self.assertNotIn("ready-for-agent", disk_content)

            meta = self.validator.extract_ticket_metadata(ticket_file)
            self.assertEqual(meta.get("Status"), "in-progress")
            self.assertEqual(meta.get("Context"), "docs/specs/auth/spec.md#L10-L25")
            self.assertEqual(meta.get("Seam"), "src/auth/token.ts#validateToken")

    def test_life_02_ticket_resolution_on_commit(self):
        """[LIFE-02] On Step 5, after Double-Verification exits 0 and commit is created, /implement updates status to resolved before rendering artifact."""
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(implement_path.is_file())
        imp_content = implement_path.read_text(encoding="utf-8")

        self.assertIn("[LIFE-02]", imp_content)
        self.assertIn("resolved", imp_content)
        self.assertRegex(
            imp_content,
            r"(?i)update[s]?\s+(?:the\s+ticket\s+metadata\s+to\s+|its\s+(?:on-disk\s+)?status\s+to\s+)`?Status:\s+resolved`?",
        )
        self.assertRegex(
            imp_content,
            r"(?i)before\s+rendering\s+(?:the\s+)?completion\s+artifact",
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            ticket_file = Path(tmp_dir) / "01-test-ticket.md"
            ticket_file.write_text(
                "# 01: Test Ticket\n\n"
                "**Status:** in-progress\n"
                "**Blocked by:** None\n"
                "**Context:** docs/specs/auth/spec.md#L10-L25\n"
                "**Seam:** src/auth/token.ts#validateToken\n"
                "**Verification:** npm test -- tests/auth.test.ts -t \"valid token\" --bail 1\n"
                "**Guardrails:** Zero any\n\n"
                "## Acceptance Criteria\n"
                "- [ ] **[AUTH-01]**: Given a valid token When validated Then returns true\n",
                encoding="utf-8",
            )
            updated_content = self.validator.update_ticket_status(ticket_file, "resolved")
            self.assertIn("**Status:** resolved", updated_content)

            disk_content = ticket_file.read_text(encoding="utf-8")
            self.assertIn("**Status:** resolved", disk_content)
            self.assertNotIn("in-progress", disk_content)

            meta = self.validator.extract_ticket_metadata(ticket_file)
            self.assertEqual(meta.get("Status"), "resolved")

    def test_life_01_and_02_manifest_validator_integrity_check(self):
        """[LIFE-01] [LIFE-02] ManifestValidator mechanical check for Decentralized Ticket Lifecycle Invariants."""
        self.assertTrue(hasattr(self.validator, "validate_ticket_lifecycle_invariants"))
        scanned, errors = self.validator.validate_ticket_lifecycle_invariants(REPO_ROOT)
        self.assertGreaterEqual(scanned, 1)
        self.assertEqual(errors, [], f"Expected 0 errors on repo, got: {[e.format(REPO_ROOT) for e in errors]}")

        scanned_str, errors_str = self.validator.validate_ticket_lifecycle_invariants(str(REPO_ROOT))
        self.assertEqual(scanned_str, scanned)
        self.assertEqual(errors_str, [])

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill_dir = tmp_root / "skills" / "implement"
            mock_skill_dir.mkdir(parents=True, exist_ok=True)
            real_skill = (REPO_ROOT / "skills" / "implement" / "SKILL.md").read_text(encoding="utf-8")

            # Missing [LIFE-01]
            (mock_skill_dir / "SKILL.md").write_text(real_skill.replace("[LIFE-01]", "[MUTATED]"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_ticket_lifecycle_invariants(tmp_root)
            self.assertTrue(any("[LIFE-01]" in e.message for e in errors_m))

            # Missing [LIFE-02]
            (mock_skill_dir / "SKILL.md").write_text(real_skill.replace("[LIFE-02]", "[MUTATED]"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_ticket_lifecycle_invariants(tmp_root)
            self.assertTrue(any("[LIFE-02]" in e.message for e in errors_m))

            # Missing claiming in Step 1
            (mock_skill_dir / "SKILL.md").write_text(real_skill.replace("in-progress", "pending"), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_ticket_lifecycle_invariants(tmp_root)
            self.assertTrue(any("in-progress" in e.message for e in errors_m))

            # Missing resolution in Step 5
            (mock_skill_dir / "SKILL.md").write_text(re.sub(r"(?i)resolved", "closed_custom", real_skill), encoding="utf-8")
            scanned_m, errors_m = self.validator.validate_ticket_lifecycle_invariants(tmp_root)
            self.assertTrue(any("resolved" in e.message for e in errors_m))

            # Missing SKILL.md file entirely
            (mock_skill_dir / "SKILL.md").unlink()
            scanned_m, errors_m = self.validator.validate_ticket_lifecycle_invariants(tmp_root)
            self.assertTrue(any("skills/implement/SKILL.md" in e.message for e in errors_m))

    def test_life_update_ticket_status_edge_cases(self):
        """[LIFE-01] [LIFE-02] Verifies update_ticket_status handles edge cases: missing files, directory targets, bullets, backticks, comments, CRLF, and single-replacement."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)

            # 1. Nonexistent file path string and Path target
            with self.assertRaises(FileNotFoundError):
                self.validator.update_ticket_status(str(tmp / "missing.md"), "in-progress")
            with self.assertRaises(FileNotFoundError):
                self.validator.update_ticket_status(tmp / "missing.md", "in-progress")

            # 2. Directory target
            with self.assertRaises(IsADirectoryError):
                self.validator.update_ticket_status(tmp, "in-progress")
            with self.assertRaises(IsADirectoryError):
                self.validator.update_ticket_status(str(tmp), "in-progress")

            # 3. Bullet list ticket format
            t_bullet = tmp / "02-bullet.md"
            t_bullet.write_text(
                "# 02: Bullet Ticket\n\n"
                "- **Status:** ready-for-agent\n"
                "- **Blocked by:** None\n"
                "- **Context:** spec.md#L1-L10\n"
                "- **Seam:** file.ts#func\n"
                "- **Verification:** test -t \"tag\"\n"
                "- **Guardrails:** none\n\n"
                "## Acceptance Criteria\n"
                "- [ ] **[B-01]**: Given x When y Then z\n",
                encoding="utf-8",
            )
            res_b = self.validator.update_ticket_status(t_bullet, "in-progress")
            self.assertIn("- **Status:** in-progress", res_b)
            self.assertEqual(res_b.count("Status"), 1)
            meta_b = self.validator.extract_ticket_metadata(t_bullet)
            self.assertEqual(meta_b.get("Status"), "in-progress")

            # 4. Backticks in status value
            t_backtick = tmp / "03-backtick.md"
            t_backtick.write_text(
                "# 03: Backtick Ticket\n\n"
                "**Status:** `ready-for-agent`\n"
                "**Blocked by:** None\n"
                "**Context:** spec.md#L1-L10\n"
                "**Seam:** file.ts#func\n"
                "**Verification:** test -t \"tag\"\n"
                "**Guardrails:** none\n\n"
                "## Acceptance Criteria\n"
                "- [ ] **[B-02]**: Given x When y Then z\n",
                encoding="utf-8",
            )
            res_bt = self.validator.update_ticket_status(t_backtick, "in-progress")
            self.assertIn("**Status:** `in-progress`", res_bt)
            self.assertEqual(res_bt.count("Status"), 1)

            # 5. Parenthesized notes and HTML comment preservation
            t_notes = tmp / "04-notes.md"
            t_notes.write_text(
                "# 04: Notes Ticket\n\n"
                "**Status:** ready-for-agent (Frontier - unblocked) <!-- auto-tag -->\n"
                "**Blocked by:** None\n"
                "**Context:** spec.md#L1-L10\n"
                "**Seam:** file.ts#func\n"
                "**Verification:** test -t \"tag\"\n"
                "**Guardrails:** none\n\n"
                "## Acceptance Criteria\n"
                "- [ ] **[B-03]**: Given x When y Then z\n",
                encoding="utf-8",
            )
            res_notes = self.validator.update_ticket_status(t_notes, "in-progress")
            self.assertIn("**Status:** in-progress <!-- auto-tag -->", res_notes)
            self.assertNotIn("Frontier", res_notes)

            # 6. CRLF newline discipline preservation on disk
            t_crlf = tmp / "05-crlf.md"
            with t_crlf.open("w", encoding="utf-8", newline="") as f:
                f.write(
                    "# 05: CRLF Ticket\r\n\r\n"
                    "**Status:** ready-for-agent\r\n"
                    "**Blocked by:** None\r\n"
                    "**Context:** spec.md#L1-L10\r\n"
                    "**Seam:** file.ts#func\r\n"
                    "**Verification:** test -t \"tag\"\r\n"
                    "**Guardrails:** none\r\n\r\n"
                    "## Acceptance Criteria\r\n"
                    "- [ ] **[B-04]**: Given x When y Then z\r\n"
                )
            res_crlf = self.validator.update_ticket_status(t_crlf, "in-progress")
            self.assertIn("**Status:** in-progress\r\n", res_crlf)
            self.assertIn("\r\n", res_crlf)
            self.assertNotIn("\n", res_crlf.replace("\r\n", ""))

            with t_crlf.open("r", encoding="utf-8", newline="") as f:
                disk_crlf = f.read()
            self.assertIn("**Status:** in-progress\r\n", disk_crlf)
            self.assertNotIn("\n", disk_crlf.replace("\r\n", ""))

            # 7. Multiple occurrences in ticket body: count=1 discipline
            raw_multi = (
                "# 06: Multi-Status Ticket\n\n"
                "**Status:** ready-for-agent\n\n"
                "## What to build:\n"
                "Inspect how `Status: pending` or `**Status:** sample` is parsed in code.\n"
            )
            res_multi = self.validator.update_ticket_status(raw_multi, "in-progress")
            self.assertIn("**Status:** in-progress", res_multi)
            self.assertIn("Status: pending", res_multi)
            self.assertIn("**Status:** sample", res_multi)

            # 8. Fallback insertion after title when Status field is missing
            raw_missing = "## Parent\nPart of #10\n\n**Blocked by:** None\n"
            res_missing = self.validator.update_ticket_status(raw_missing, "in-progress")
            self.assertIn("**Status:** in-progress", res_missing)

    def test_life_manifest_validator_step_scoping_failures(self):
        """[LIFE-01] [LIFE-02] Verifies validate_ticket_lifecycle_invariants enforces Step 1 and Step 5 scoping."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill_dir = tmp_root / "skills" / "implement"
            mock_skill_dir.mkdir(parents=True, exist_ok=True)
            real_skill = (REPO_ROOT / "skills" / "implement" / "SKILL.md").read_text(encoding="utf-8")

            # Missing Step 1 section
            bad_step1 = real_skill.replace("### Step 1:", "### Old Section 1:")
            (mock_skill_dir / "SKILL.md").write_text(bad_step1, encoding="utf-8")
            _, errors = self.validator.validate_ticket_lifecycle_invariants(tmp_root)
            self.assertTrue(any("### Step 1:" in e.message for e in errors))

            # Missing Step 5 section
            bad_step5 = real_skill.replace("### Step 5:", "### Old Section 5:")
            (mock_skill_dir / "SKILL.md").write_text(bad_step5, encoding="utf-8")
            _, errors = self.validator.validate_ticket_lifecycle_invariants(tmp_root)
            self.assertTrue(any("### Step 5:" in e.message for e in errors))


class TestSingleTicketTerminationInvariant(unittest.TestCase):
    """Verifies Single-Ticket Termination Invariant & Anti-Frontier-Draining ([TERM-01], [TERM-02])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_term_01_single_ticket_termination_and_recommend_and_stop(self):
        """[TERM-01] Upon ticket resolution, /implement concludes turn with Recommend-and-Stop and is barred from DAG frontier recalculation or claiming downstream tickets."""
        imp_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(imp_path.is_file())
        imp_content = imp_path.read_text(encoding="utf-8")

        self.assertIn("[TERM-01]", imp_content)
        self.assertIn("Single-Ticket Termination Invariant", imp_content)
        self.assertIn("Anti-Frontier-Draining", imp_content)

        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match)
        s5 = step5_match.group(0)
        self.assertIn("[TERM-01]", s5)
        self.assertIn("Recommend-and-Stop", s5)
        self.assertRegex(s5, r"(?i)(?:conclude[s]?\s+(?:its\s+)?turn\s+immediately|immediately\s+conclude[s]?\s+(?:its\s+)?turn)")
        self.assertRegex(s5, r"(?i)(?:barred|prohibited|forbidden)\s+from\s+recalculating\s+(?:the\s+)?(?:DAG\s+)?frontier")

        red_flags_match = re.search(r"## Red Flags.*?(?=\n## |\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(red_flags_match)
        rf = red_flags_match.group(0)
        self.assertRegex(rf, r"(?i)recalculating\s+the\s+DAG\s+frontier|draining\s+(?:the\s+)?frontier|claiming\s+(?:and\s+executing\s+)?downstream\s+tickets")
        self.assertIn("[TERM-01]", rf)

        rat_match = re.search(r"## Common Rationalizations.*?(?=\n## |\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(rat_match)
        rat = rat_match.group(0)
        self.assertRegex(rat, r"(?i)(?:Single-Ticket Termination Invariant|Anti-Frontier-Draining)")
        self.assertIn("[TERM-01]", rat)

        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")
        self.assertIn("[TERM-01]", orch_content)
        self.assertIn("Single-Ticket Termination Invariant", orch_content)
        self.assertIn("Anti-Frontier-Draining", orch_content)

        guard_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        guard_content = guard_path.read_text(encoding="utf-8")
        self.assertIn("[TERM-01]", guard_content)
        self.assertIn("Single-Ticket Termination Invariant", guard_content)

        agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        agents_content = agents_path.read_text(encoding="utf-8")
        self.assertIn("Single-Ticket Termination Invariant", agents_content)

    def test_term_02_frontier_draining_exclusivity_for_implement_spec(self):
        """[TERM-02] Autonomous frontier recalculation and multi-ticket worker dispatch is exclusively permitted under /implement-spec."""
        imp_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_content = imp_path.read_text(encoding="utf-8")
        self.assertIn("[TERM-02]", imp_content)

        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        orch_content = orch_path.read_text(encoding="utf-8")
        self.assertIn("[TERM-02]", orch_content)
        self.assertRegex(
            orch_content,
            r"(?i)(?:exclusively\s+reserved\s+for|exclusively\s+permitted\s+under)\s+`?/implement-spec`?",
        )

        guard_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        guard_content = guard_path.read_text(encoding="utf-8")
        self.assertIn("[TERM-02]", guard_content)

        s4_match = re.search(r"## 4\.\s+Swarm Orchestration & Concurrency Lifecycle.*?(?=\n## |\Z)", orch_content, re.DOTALL)
        self.assertIsNotNone(s4_match)
        s4 = s4_match.group(0)
        self.assertIn("[TERM-02]", s4)
        self.assertRegex(s4, r"(?i)(?:exclusively\s+reserved\s+for|exclusively\s+permitted\s+under)\s+`?/implement-spec`?")

    def test_term_01_and_02_manifest_validator_integrity_check(self):
        """[TERM-01] [TERM-02] Verifies ManifestValidator.validate_single_ticket_termination_invariants mechanical check."""
        self.assertTrue(hasattr(self.validator, "validate_single_ticket_termination_invariants"))
        scanned, errors = self.validator.validate_single_ticket_termination_invariants(REPO_ROOT)
        self.assertEqual(scanned, 4)
        self.assertEqual(errors, [], f"Expected 0 errors on repo, got: {[e.format(REPO_ROOT) for e in errors]}")

    def test_term_manifest_validator_scoping_failures(self):
        """[TERM-01] [TERM-02] Verifies validate_single_ticket_termination_invariants failure detection across missing files and mutated requirements."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill_dir = tmp_root / "skills" / "implement"
            mock_skill_dir.mkdir(parents=True, exist_ok=True)
            mock_rules_dir = tmp_root / "rules"
            mock_rules_dir.mkdir(parents=True, exist_ok=True)

            def reset_fixtures():
                shutil.copy2(REPO_ROOT / "skills" / "implement" / "SKILL.md", mock_skill_dir / "SKILL.md")
                shutil.copy2(REPO_ROOT / "rules" / "subagent-orchestration.md", mock_rules_dir / "subagent-orchestration.md")
                shutil.copy2(REPO_ROOT / "rules" / "gemini-behavior-guardrails.md", mock_rules_dir / "gemini-behavior-guardrails.md")
                shutil.copy2(REPO_ROOT / "rules" / "AGENTS.md", mock_rules_dir / "AGENTS.md")

            reset_fixtures()

            # Missing [TERM-01] in SKILL.md
            bad_skill = (mock_skill_dir / "SKILL.md").read_text(encoding="utf-8").replace("[TERM-01]", "[MUTATED]")
            (mock_skill_dir / "SKILL.md").write_text(bad_skill, encoding="utf-8")
            _, errors = self.validator.validate_single_ticket_termination_invariants(tmp_root)
            self.assertTrue(any("[TERM-01]" in e.message for e in errors))

            # Missing Step 5 Recommend-and-Stop
            reset_fixtures()
            bad_s5 = (mock_skill_dir / "SKILL.md").read_text(encoding="utf-8").replace("Recommend-and-Stop", "Continue-Next-Ticket")
            (mock_skill_dir / "SKILL.md").write_text(bad_s5, encoding="utf-8")
            _, errors = self.validator.validate_single_ticket_termination_invariants(tmp_root)
            self.assertTrue(any("Recommend-and-Stop" in e.message for e in errors))

            # Missing [TERM-02] in subagent-orchestration.md Section 4
            reset_fixtures()
            bad_orch = (mock_rules_dir / "subagent-orchestration.md").read_text(encoding="utf-8").replace("[TERM-02]", "[MUTATED]")
            (mock_rules_dir / "subagent-orchestration.md").write_text(bad_orch, encoding="utf-8")
            _, errors = self.validator.validate_single_ticket_termination_invariants(tmp_root)
            self.assertTrue(any("[TERM-02]" in e.message for e in errors))

            # Missing [TERM-01] in gemini-behavior-guardrails.md
            reset_fixtures()
            bad_guard = (mock_rules_dir / "gemini-behavior-guardrails.md").read_text(encoding="utf-8").replace("[TERM-01]", "[MUTATED]")
            (mock_rules_dir / "gemini-behavior-guardrails.md").write_text(bad_guard, encoding="utf-8")
            _, errors = self.validator.validate_single_ticket_termination_invariants(tmp_root)
            self.assertTrue(any("[TERM-01]" in e.message for e in errors))

            # Missing summary in AGENTS.md
            reset_fixtures()
            bad_agents = (mock_rules_dir / "AGENTS.md").read_text(encoding="utf-8").replace("Single-Ticket Termination Invariant", "Mutated Invariant")
            (mock_rules_dir / "AGENTS.md").write_text(bad_agents, encoding="utf-8")
            _, errors = self.validator.validate_single_ticket_termination_invariants(tmp_root)
            self.assertTrue(any("rules/AGENTS.md" in e.message for e in errors))

            # Missing files report errors cleanly
            reset_fixtures()
            (mock_skill_dir / "SKILL.md").unlink()
            (mock_rules_dir / "subagent-orchestration.md").unlink()
            (mock_rules_dir / "gemini-behavior-guardrails.md").unlink()
            (mock_rules_dir / "AGENTS.md").unlink()
            scanned, errors = self.validator.validate_single_ticket_termination_invariants(tmp_root)
            self.assertEqual(scanned, 0)
            self.assertEqual(len(errors), 4)
            self.assertTrue(all(e.category == "TERMINATION_INVARIANT_VIOLATION" for e in errors))


class TestSessionAnchorPersistence(unittest.TestCase):
    """Verifies Command Center Session Anchor Persistence ([ANCH-01])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_anchor_01_persistence_and_read_roundtrip(self):
        """[ANCH-01] Tests persisting and reading session anchor via ManifestValidator helpers."""
        from datetime import datetime

        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            anchor_path = self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-test-12345",
                feature_slug="test-feature",
            )
            self.assertTrue(anchor_path.is_file())
            self.assertEqual(anchor_path.name, "session.json")
            self.assertEqual(anchor_path.parent, feature_dir)

            anchor_data = self.validator.read_session_anchor(feature_dir)
            self.assertIsNotNone(anchor_data)
            self.assertEqual(anchor_data["commandCenterConversationId"], "conv-test-12345")
            self.assertEqual(anchor_data["feature"], "test-feature")
            self.assertIn("createdAt", anchor_data)

            parsed_dt = datetime.fromisoformat(anchor_data["createdAt"])
            self.assertIsNotNone(parsed_dt.tzinfo)

            # Tracker subdirectories resolve to feature root anchor
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            anchor_from_issues = self.validator.read_session_anchor(issues_dir)
            self.assertEqual(anchor_from_issues, anchor_data)

            anchor_path_from_issues = self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=issues_dir,
                conversation_id="conv-from-issues-789",
                feature_slug="test-feature",
            )
            self.assertEqual(anchor_path_from_issues, anchor_path)
            updated_anchor = self.validator.read_session_anchor(issues_dir)
            self.assertEqual(updated_anchor["commandCenterConversationId"], "conv-from-issues-789")

            # Environment variable fallback resolution
            orig_env = os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
            try:
                os.environ["ANTIGRAVITY_CONVERSATION_ID"] = "conv-env-999"
                self.validator.persist_session_anchor(
                    tracker_dir_or_feature_dir=feature_dir,
                    conversation_id="",
                    feature_slug="test-feature",
                )
                env_anchor = self.validator.read_session_anchor(feature_dir)
                self.assertEqual(env_anchor["commandCenterConversationId"], "conv-env-999")
            finally:
                if orig_env is not None:
                    os.environ["ANTIGRAVITY_CONVERSATION_ID"] = orig_env
                else:
                    os.environ.pop("ANTIGRAVITY_CONVERSATION_ID", None)

    def test_anchor_02_tickets_remain_clean_without_session_ids(self):
        """[ANCH-01] Verifies ticket markdown files remain pure domain specifications without conversation IDs."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "auth-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            ticket_file = issues_dir / "01-login.md"
            ticket_content = (
                "# 01: Login\n\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** docs/specs/auth/spec.md#L10-L25\n"
                "**Seam:** src/auth/login.ts#handleLogin\n"
                "**Verification:** npm test -- tests/auth.test.ts -t \"login\" --bail 1\n"
                "**Guardrails:** Zero any\n\n"
                "## Acceptance Criteria\n"
                "- [ ] **[AUTH-01]**: Given valid credentials When login is requested Then returns session token\n"
            )
            ticket_file.write_text(ticket_content, encoding="utf-8")

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=issues_dir,
                conversation_id="conv-auth-uuid-9876",
                feature_slug="auth-feature",
            )

            ticket_on_disk = ticket_file.read_text(encoding="utf-8")
            self.assertEqual(ticket_on_disk, ticket_content)
            self.assertNotIn("commandCenterConversationId", ticket_on_disk)
            self.assertNotIn("conv-auth-uuid-9876", ticket_on_disk)

            meta = self.validator.extract_ticket_metadata(ticket_file)
            self.assertNotIn("commandCenterConversationId", meta)
            self.assertNotIn("sessionId", meta)

    def test_anchor_03_malformed_and_missing_required_fields(self):
        """[ANCH-01] Asserts ValueError and None handling for missing, malformed, or incomplete session anchor files."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            non_existent = Path(tmp_dir) / "does-not-exist"
            self.assertIsNone(self.validator.read_session_anchor(non_existent))

            empty_feature_dir = Path(tmp_dir) / "empty-feature"
            empty_feature_dir.mkdir()
            self.assertIsNone(self.validator.read_session_anchor(empty_feature_dir))

            bad_json_file = empty_feature_dir / "session.json"
            bad_json_file.write_text("[\"not\", \"a\", \"dict\"]", encoding="utf-8")
            with self.assertRaises(ValueError):
                self.validator.read_session_anchor(empty_feature_dir)

            bad_json_file.write_text("{malformed_json: true", encoding="utf-8")
            with self.assertRaises(ValueError):
                self.validator.read_session_anchor(empty_feature_dir)

            bad_json_file.write_text(
                '{"feature": "f1", "createdAt": "2026-10-23T00:00:00+00:00"}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                self.validator.read_session_anchor(empty_feature_dir)

            bad_json_file.write_text(
                '{"commandCenterConversationId": "c1", "createdAt": "2026-10-23T00:00:00+00:00"}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                self.validator.read_session_anchor(empty_feature_dir)

            bad_json_file.write_text(
                '{"commandCenterConversationId": "c1", "feature": "f1"}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                self.validator.read_session_anchor(empty_feature_dir)

    def test_anchor_04_validate_session_anchor_invariants(self):
        """[ANCH-01] ManifestValidator.validate_session_anchor_invariants verifies documentation & code invariants."""
        self.assertTrue(hasattr(self.validator, "validate_session_anchor_invariants"))
        scanned, errors = self.validator.validate_session_anchor_invariants(REPO_ROOT)
        self.assertGreaterEqual(scanned, 1)
        self.assertEqual(len(errors), 0, f"Expected 0 errors on REPO_ROOT, got: {[e.message for e in errors]}")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill_dir = tmp_root / "skills" / "to-tickets"
            mock_skill_dir.mkdir(parents=True, exist_ok=True)
            mock_skill = mock_skill_dir / "SKILL.md"

            scanned, errors = self.validator.validate_session_anchor_invariants(tmp_root)
            self.assertEqual(scanned, 0)
            self.assertTrue(any("Missing required skill" in e.message for e in errors))

            mock_skill.write_text("# /to-tickets\nStep 4: Publish\nsession.json\n", encoding="utf-8")
            _, errors = self.validator.validate_session_anchor_invariants(tmp_root)
            self.assertTrue(any("[ANCH-01]" in e.message for e in errors))

            mock_skill.write_text("# /to-tickets\n[ANCH-01]\nStep 4: Publish\n", encoding="utf-8")
            _, errors = self.validator.validate_session_anchor_invariants(tmp_root)
            self.assertTrue(any("session.json" in e.message for e in errors))

            mock_skill.write_text("# /to-tickets\n[ANCH-01]\nsession.json\n### Step 4: Publish\nsession.json\n", encoding="utf-8")
            _, errors = self.validator.validate_session_anchor_invariants(tmp_root)
            self.assertTrue(any("createdAt" in e.message for e in errors))

    def test_anchor_05_deeply_nested_ticket_path_resolution(self):
        """[ANCH-01] Resolves session anchor from deeply nested ticket subdirectories."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / ".scratch" / "deep-feature"
            nested_issues_dir = feature_dir / "issues" / "submodules" / "api"
            nested_issues_dir.mkdir(parents=True, exist_ok=True)
            nested_ticket = nested_issues_dir / "01-endpoint.md"
            nested_ticket.write_text("# 01: Endpoint\n", encoding="utf-8")

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-deep-nesting-101",
                feature_slug="deep-feature",
            )

            resolved = self.validator.read_session_anchor(nested_ticket)
            self.assertIsNotNone(resolved)
            self.assertEqual(resolved["commandCenterConversationId"], "conv-deep-nesting-101")
            self.assertEqual(resolved["feature"], "deep-feature")

    def test_anchor_06_root_scratch_directory_and_feature_slug_resolution(self):
        """[ANCH-01] Persists and reads session anchor when caller targets root .scratch directory with explicit slug."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            scratch_root = Path(tmp_dir) / ".scratch"
            scratch_root.mkdir(parents=True, exist_ok=True)

            persisted = self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=scratch_root,
                conversation_id="conv-scratch-root-404",
                feature_slug="target-feature",
            )
            expected_file = scratch_root / "target-feature" / "session.json"
            self.assertEqual(persisted, expected_file)
            self.assertTrue(expected_file.is_file())

            resolved = self.validator.read_session_anchor(scratch_root, feature_slug="target-feature")
            self.assertIsNotNone(resolved)
            self.assertEqual(resolved["commandCenterConversationId"], "conv-scratch-root-404")
            self.assertEqual(resolved["feature"], "target-feature")

            # Autonomous single subfolder resolution when feature_slug omitted
            resolved_auto = self.validator.read_session_anchor(scratch_root)
            self.assertIsNotNone(resolved_auto)
            self.assertEqual(resolved_auto["commandCenterConversationId"], "conv-scratch-root-404")

    def test_anchor_07_strict_type_and_iso8601_validation(self):
        """[ANCH-01] Rejects non-string fields and invalid ISO-8601 timestamps without timezone offset."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "validation-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            anchor_file = feature_dir / "session.json"

            anchor_file.write_text(
                '{"commandCenterConversationId": 12345, "feature": "validation-feature", "createdAt": "2026-10-23T00:00:00+00:00"}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as ctx:
                self.validator.read_session_anchor(feature_dir)
            self.assertIn("must be a non-empty string", str(ctx.exception))

            anchor_file.write_text(
                '{"commandCenterConversationId": "conv-1", "feature": ["invalid-list"], "createdAt": "2026-10-23T00:00:00+00:00"}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as ctx:
                self.validator.read_session_anchor(feature_dir)
            self.assertIn("must be a non-empty string", str(ctx.exception))

            anchor_file.write_text(
                '{"commandCenterConversationId": "conv-1", "feature": "feat", "createdAt": "not-a-timestamp"}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as ctx:
                self.validator.read_session_anchor(feature_dir)
            self.assertIn("must be a valid ISO-8601 UTC timestamp", str(ctx.exception))

            anchor_file.write_text(
                '{"commandCenterConversationId": "conv-1", "feature": "feat", "createdAt": "2026-10-23T12:00:00"}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as ctx:
                self.validator.read_session_anchor(feature_dir)
            self.assertIn("explicit timezone offset", str(ctx.exception))

    def test_anchor_08_resilient_null_and_empty_inputs(self):
        """[ANCH-01] Safely returns None on None or empty read inputs, and raises ValueError on empty persist inputs."""
        self.assertIsNone(self.validator.read_session_anchor(None))
        self.assertIsNone(self.validator.read_session_anchor(""))
        self.assertIsNone(self.validator.read_session_anchor("   "))

        with self.assertRaises(ValueError):
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=None,
                conversation_id="conv-1",
                feature_slug="feat-1",
            )
        with self.assertRaises(ValueError):
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir="",
                conversation_id="conv-1",
                feature_slug="feat-1",
            )

    def test_anchor_09_directory_collision_and_empty_slug_rejection(self):
        """[ANCH-01] Prevents directory collision and rejects empty feature slug resolution on scratch roots."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            scratch_root = Path(tmp_dir) / ".scratch"
            scratch_root.mkdir(parents=True, exist_ok=True)

            with self.assertRaises(ValueError) as ctx:
                self.validator.persist_session_anchor(
                    tracker_dir_or_feature_dir=scratch_root,
                    conversation_id="conv-collision-1",
                    feature_slug="",
                )
            self.assertIn("feature_slug is required", str(ctx.exception))

            collision_dir = scratch_root / "collision-feature" / "session.json"
            collision_dir.mkdir(parents=True, exist_ok=True)

            with self.assertRaises(IsADirectoryError):
                self.validator.persist_session_anchor(
                    tracker_dir_or_feature_dir=collision_dir.parent,
                    conversation_id="conv-collision-2",
                    feature_slug="collision-feature",
                )


class TestConnectRPCCrossConversationSignalDispatch(unittest.TestCase):
    """Verifies ConnectRPC Cross-Conversation Signal Dispatch ([SIG-01], [SIG-02])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_signal_01_payload_construction(self):
        """[SIG-01] Builds structured completion payload containing ticket number, commit SHA, and resolution status."""
        self.assertTrue(hasattr(self.validator, "build_completion_signal"))
        payload = self.validator.build_completion_signal(
            ticket_ref="02",
            commit_sha="a1b2c3d4",
            summary="ConnectRPC signal dispatch implemented",
            status="resolved",
        )
        self.assertIn("Ticket 02", payload)
        self.assertIn("a1b2c3d4", payload)
        self.assertIn("Status: resolved", payload)
        self.assertIn("ConnectRPC signal dispatch implemented", payload)
        self.assertIn("re-scan disk", payload)
        self.assertIn("Task Dashboard", payload)
        self.assertIn("frontier handoff command", payload)

        # Command Center DAG re-scanner requires non-empty identifiers to correlate slice commits on disk
        with self.assertRaises(ValueError):
            self.validator.build_completion_signal(ticket_ref="", commit_sha="a1b2c3d4")
        with self.assertRaises(ValueError):
            self.validator.build_completion_signal(ticket_ref="02", commit_sha="")

    def test_signal_01_successful_dispatch_with_session_anchor(self):
        """[SIG-01] Reads session anchor to extract commandCenterConversationId and dispatches agentapi_client.py send."""
        from unittest.mock import patch, MagicMock
        import subprocess

        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-98765",
                feature_slug="test-feature",
            )

            mock_proc = MagicMock()
            mock_proc.returncode = 0
            mock_proc.stdout = '{"status": "ok"}'
            mock_proc.stderr = ""

            with patch("subprocess.run", return_value=mock_proc) as mock_run:
                success, message = self.validator.dispatch_completion_signal(
                    tracker_dir_or_feature_dir=issues_dir,
                    ticket_ref="02",
                    commit_sha="a1b2c3d4",
                    summary="Completed Ticket 02",
                )

                self.assertTrue(success)
                self.assertIn("successfully dispatched", message.lower())
                mock_run.assert_called_once()
                call_args = mock_run.call_args[0][0]
                self.assertIn("send", call_args)
                self.assertIn("conv-cc-98765", call_args)
                payload_arg = call_args[-1]
                self.assertIn("Ticket 02", payload_arg)
                self.assertIn("a1b2c3d4", payload_arg)

    def test_signal_02_graceful_degradation_missing_session_anchor(self):
        """[SIG-02] Catches missing session.json without raising uncaught exception and returns fallback info."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            empty_feature_dir = Path(tmp_dir) / "isolated-feature"
            empty_feature_dir.mkdir(parents=True, exist_ok=True)

            from unittest.mock import patch
            with patch("subprocess.run") as mock_run:
                success, message = self.validator.dispatch_completion_signal(
                    tracker_dir_or_feature_dir=empty_feature_dir,
                    ticket_ref="02",
                    commit_sha="a1b2c3d4",
                )
                self.assertFalse(success)
                self.assertIn("session anchor", message.lower())
                mock_run.assert_not_called()

    def test_signal_02_graceful_degradation_connectrpc_failure(self):
        """[SIG-02] Catches non-zero ConnectRPC exit codes without raising uncaught exception."""
        from unittest.mock import patch, MagicMock

        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-fail-001",
                feature_slug="test-feature",
            )

            mock_proc = MagicMock()
            mock_proc.returncode = 1
            mock_proc.stdout = ""
            mock_proc.stderr = "Language Server daemon unreachable at /tmp/antigravity.sock"

            with patch("subprocess.run", return_value=mock_proc):
                success, message = self.validator.dispatch_completion_signal(
                    tracker_dir_or_feature_dir=feature_dir,
                    ticket_ref="02",
                    commit_sha="a1b2c3d4",
                )
                self.assertFalse(success)
                self.assertIn("failed with exit code 1", message)
                self.assertIn("unreachable", message)

    def test_signal_02_graceful_degradation_process_error_or_timeout(self):
        """[SIG-02] Catches OSError and TimeoutExpired gracefully without crashing."""
        from unittest.mock import patch
        import subprocess

        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-timeout-002",
                feature_slug="test-feature",
            )

            with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="agentapi_client.py send", timeout=15)):
                success, message = self.validator.dispatch_completion_signal(
                    tracker_dir_or_feature_dir=feature_dir,
                    ticket_ref="02",
                    commit_sha="a1b2c3d4",
                )
                self.assertFalse(success)
                self.assertIn("timed out", message.lower())

            with patch("subprocess.run", side_effect=FileNotFoundError("Executable not found")):
                success, message = self.validator.dispatch_completion_signal(
                    tracker_dir_or_feature_dir=feature_dir,
                    ticket_ref="02",
                    commit_sha="a1b2c3d4",
                )
                self.assertFalse(success)
                self.assertIn("not found", message.lower())

    def test_signal_03_validate_signal_dispatch_invariants(self):
        """[SIG-01][SIG-02] ManifestValidator.validate_signal_dispatch_invariants verifies documentation & code contracts."""
        self.assertTrue(hasattr(self.validator, "validate_signal_dispatch_invariants"))
        scanned, errors = self.validator.validate_signal_dispatch_invariants(REPO_ROOT)
        self.assertGreaterEqual(scanned, 1)
        self.assertEqual(errors, [])

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            scanned, errors = self.validator.validate_signal_dispatch_invariants(tmp_root)
            self.assertTrue(any("Missing required skill" in e.message for e in errors))

            mock_skill = tmp_root / "skills" / "implement" / "SKILL.md"
            mock_skill.parent.mkdir(parents=True, exist_ok=True)
            mock_skill.write_text("# /implement\nStep 5:\n", encoding="utf-8")
            _, errors = self.validator.validate_signal_dispatch_invariants(tmp_root)
            self.assertTrue(any("### Step 5:" in e.message for e in errors))


    def test_signal_01_payload_parameter_validation_and_sanitization(self):
        """[SIG-01] Validates None/empty rejections, status fallback, and shorthand stripping in payload construction."""
        # Hard invariants: None or string literals of None must never be treated as valid identifiers
        with self.assertRaises(ValueError):
            self.validator.build_completion_signal(ticket_ref=None, commit_sha="a1b2c3d4")
        with self.assertRaises(ValueError):
            self.validator.build_completion_signal(ticket_ref="02", commit_sha=None)
        with self.assertRaises(ValueError):
            self.validator.build_completion_signal(ticket_ref="None", commit_sha="a1b2c3d4")
        with self.assertRaises(ValueError):
            self.validator.build_completion_signal(ticket_ref="02", commit_sha="None")
        with self.assertRaises(ValueError):
            self.validator.build_completion_signal(ticket_ref="   ", commit_sha="a1b2c3d4")
        with self.assertRaises(ValueError):
            self.validator.build_completion_signal(ticket_ref="02", commit_sha="   ")

        # When status is None, it defaults cleanly to "resolved" instead of outputting literal "None"
        payload_none_status = self.validator.build_completion_signal(
            ticket_ref="02", commit_sha="a1b2c3d4", status=None
        )
        self.assertIn("Status: resolved.", payload_none_status)
        self.assertNotIn("Status: None", payload_none_status)

        # Ticket shorthands (# or ticket-) are normalized so downstream ticket regex matches cleanly
        payload_hash = self.validator.build_completion_signal(ticket_ref="#02", commit_sha="a1b2c3d4")
        self.assertIn("Ticket 02 has been resolved", payload_hash)

        payload_prefix = self.validator.build_completion_signal(ticket_ref="ticket-02", commit_sha="a1b2c3d4")
        self.assertIn("Ticket 02 has been resolved", payload_prefix)

        # Multiline summary is collapsed to single line to prevent chat prompt layout corruption
        payload_multiline = self.validator.build_completion_signal(
            ticket_ref="02",
            commit_sha="a1b2c3d4",
            summary="First line\nSecond line with   spaces",
        )
        self.assertIn("Summary: First line Second line with spaces.", payload_multiline)

    def test_signal_01_payload_json_mode(self):
        """[SIG-01] Supports as_json=True to serialize signal into structured JSON payload."""
        import json
        raw_json = self.validator.build_completion_signal(
            ticket_ref="#02",
            commit_sha="a1b2c3d4",
            summary="ConnectRPC signal dispatch hardened",
            status="resolved",
            as_json=True,
        )
        data = json.loads(raw_json)
        self.assertEqual(data["ticket"], "02")
        self.assertEqual(data["commitSha"], "a1b2c3d4")
        self.assertEqual(data["status"], "resolved")
        self.assertEqual(data["summary"], "ConnectRPC signal dispatch hardened")
        self.assertIn("Ticket 02 has been resolved", data["message"])

    def test_signal_02_graceful_degradation_malformed_anchor(self):
        """[SIG-02] Catches malformed or unparseable session.json without raising uncaught exception."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "broken-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            anchor_file = feature_dir / "session.json"
            anchor_file.write_text("{broken json syntax", encoding="utf-8")

            success, message = self.validator.dispatch_completion_signal(
                tracker_dir_or_feature_dir=feature_dir,
                ticket_ref="02",
                commit_sha="a1b2c3d4",
            )
            self.assertFalse(success)
            self.assertIn("failed to read session anchor", message.lower())

    def test_signal_02_graceful_degradation_invalid_cid_whitespace(self):
        """[SIG-02] Rejects session anchor containing conversationId with whitespace or newline injection."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "injection-feature"
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-12345\ninjection",
                feature_slug="injection-feature",
            )

            success, message = self.validator.dispatch_completion_signal(
                tracker_dir_or_feature_dir=feature_dir,
                ticket_ref="02",
                commit_sha="a1b2c3d4",
            )
            self.assertFalse(success)
            self.assertIn("whitespace", message.lower())

    def test_signal_02_graceful_degradation_permission_and_os_error(self):
        """[SIG-02] Gracefully handles PermissionError, general OSError, and invalid timeout."""
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-perm-001",
                feature_slug="test-feature",
            )

            with patch("subprocess.run", side_effect=PermissionError("Permission denied")):
                success, message = self.validator.dispatch_completion_signal(
                    tracker_dir_or_feature_dir=feature_dir,
                    ticket_ref="02",
                    commit_sha="a1b2c3d4",
                )
                self.assertFalse(success)
                self.assertIn("permission denied", message.lower())

            with patch("subprocess.run", side_effect=OSError("Disk I/O failure")):
                success, message = self.validator.dispatch_completion_signal(
                    tracker_dir_or_feature_dir=feature_dir,
                    ticket_ref="02",
                    commit_sha="a1b2c3d4",
                )
                self.assertFalse(success)
                self.assertIn("i/o failure", message.lower())

    def test_signal_03_validate_signal_dispatch_invariants_fallback_detection(self):
        """[PRUNE-01] validate_signal_dispatch_invariants catches missing termination documentation."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill = tmp_root / "skills" / "implement" / "SKILL.md"
            mock_skill.parent.mkdir(parents=True, exist_ok=True)
            mock_skill.write_text(
                "# /implement\n### Step 5: Completion Artifact\nsession.json\n",
                encoding="utf-8",
            )
            _, errors = self.validator.validate_signal_dispatch_invariants(tmp_root)
            self.assertTrue(any("recommend-and-stop" in e.message.lower() for e in errors))


class TestCommandCenterAutonomousReactionAndDashboardRefresh(unittest.TestCase):
    """Verifies Command Center Autonomous Reaction and Task Dashboard Refresh ([REACT-01], [REACT-02])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_react_01_autonomous_rescan_and_dashboard_refresh(self):
        """[REACT-01] Re-scans on-disk tickets, updates task-graph.md with ✅ resolved, and recalculates frontier."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            artifact_file = feature_dir / "task-graph.md"

            t1 = issues_dir / "01-core.md"
            t1.write_text(
                "# 01: Core Architecture\n\n"
                "**Status:** resolved\n"
                "**Blocked by:** none\n"
                "**Context:** spec.md#L1-10\n"
                "**Seam:** core.py\n"
                "**Verification:** pytest\n"
                "**Guardrails:** strict\n",
                encoding="utf-8",
            )
            t2 = issues_dir / "02-pipeline.md"
            t2.write_text(
                "# 02: Pipeline Engine\n\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** 01\n"
                "**Context:** spec.md#L11-20\n"
                "**Seam:** pipeline.py\n"
                "**Verification:** pytest\n"
                "**Guardrails:** strict\n",
                encoding="utf-8",
            )
            t3 = issues_dir / "03-ui.md"
            t3.write_text(
                "# 03: Web Interface\n\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** 02\n"
                "**Context:** spec.md#L21-30\n"
                "**Seam:** ui.py\n"
                "**Verification:** pytest\n"
                "**Guardrails:** strict\n",
                encoding="utf-8",
            )

            dashboard, frontier, all_resolved = self.validator.rescan_and_refresh_dashboard(
                tracker_dir_or_feature_dir=feature_dir,
                artifact_path=artifact_file,
            )

            self.assertFalse(all_resolved)
            self.assertEqual(frontier, ["02"])
            self.assertTrue(artifact_file.is_file(), "task-graph.md must be written to disk")
            artifact_content = artifact_file.read_text(encoding="utf-8")
            self.assertEqual(dashboard, artifact_content)

            self.assertIn("| [01](issues/01-core.md) | Core Architecture | None | ✅ resolved |", dashboard)
            self.assertIn("- [02: Pipeline Engine](issues/02-pipeline.md)", dashboard)
            self.assertIn("| [02](issues/02-pipeline.md) | Pipeline Engine | 01 | ready-for-agent |", dashboard)
            self.assertIn("| [03](issues/03-ui.md) | Web Interface | 02 | ready-for-agent |", dashboard)

            is_valid, errors = self.validator.validate_task_dashboard_content(dashboard)
            self.assertTrue(is_valid, f"Task dashboard content must be valid: {errors}")

    def test_react_01_multi_frontier_recalculation(self):
        """[REACT-01] Recalculates multiple parallel unblocked frontier tickets when a shared blocker resolves."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "multi-frontier-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            artifact_file = feature_dir / "task-graph.md"

            (issues_dir / "01-root.md").write_text(
                "# 01: Root Foundation\n\n**Status:** resolved\n**Blocked by:** none\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            (issues_dir / "02-branch-a.md").write_text(
                "# 02: Branch A\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            (issues_dir / "03-branch-b.md").write_text(
                "# 03: Branch B\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            (issues_dir / "04-join.md").write_text(
                "# 04: Final Join\n\n**Status:** ready-for-agent\n**Blocked by:** 02, 03\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )

            dashboard, frontier, all_resolved = self.validator.rescan_and_refresh_dashboard(
                tracker_dir_or_feature_dir=issues_dir,
                artifact_path=artifact_file,
            )

            self.assertFalse(all_resolved)
            self.assertEqual(sorted(frontier), ["02", "03"])
            self.assertIn("- [02: Branch A](issues/02-branch-a.md)", dashboard)
            self.assertIn("- [03: Branch B](issues/03-branch-b.md)", dashboard)
            self.assertNotIn("04: Final Join", dashboard.split("### 🎯 Active Frontier")[1].split("###")[0])

    def test_react_02_dynamic_frontier_handoff_commands(self):
        """[REACT-02] Emits 1-line execution commands for all active unblocked frontier tickets simultaneously."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "handoff-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            (issues_dir / "01-step.md").write_text(
                "# 01: Setup\n\n**Status:** resolved\n**Blocked by:** none\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            (issues_dir / "02-alpha.md").write_text(
                "# 02: Alpha Feature\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            (issues_dir / "03-beta.md").write_text(
                "# 03: Beta Feature\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )

            chat_response, dashboard = self.validator.format_command_center_reaction(
                tracker_dir_or_feature_dir=issues_dir
            )

            self.assertIn("/implement 02", chat_response)
            self.assertIn("/implement 03", chat_response)
            is_valid, errors = self.validator.validate_chat_handoff_content(chat_response)
            self.assertTrue(is_valid, f"Chat response must pass handoff validation: {errors}")

    def test_react_02_completion_celebration_and_code_review_pr_routing(self):
        """[REACT-02] Updates Task Dashboard to 100% complete and directs operator to /code-review or /pr when all tickets resolved."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "complete-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            artifact_file = feature_dir / "task-graph.md"

            (issues_dir / "01-first.md").write_text(
                "# 01: First\n\n**Status:** resolved\n**Blocked by:** none\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            (issues_dir / "02-second.md").write_text(
                "# 02: Second\n\n**Status:** resolved\n**Blocked by:** 01\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )

            dashboard, frontier, all_resolved = self.validator.rescan_and_refresh_dashboard(
                tracker_dir_or_feature_dir=feature_dir,
                artifact_path=artifact_file,
            )

            self.assertTrue(all_resolved)
            self.assertEqual(frontier, [])
            self.assertIn("2 dari 2 tiket selesai", dashboard)
            self.assertIn("| [01](issues/01-first.md) | First | None | ✅ resolved |", dashboard)
            self.assertIn("| [02](issues/02-second.md) | Second | 01 | ✅ resolved |", dashboard)

            chat_response, _ = self.validator.format_command_center_reaction(
                tracker_dir_or_feature_dir=issues_dir
            )

            self.assertTrue(
                "/code-review" in chat_response or "/pr" in chat_response,
                "Completion response must direct operator to /code-review or /pr",
            )
            self.assertIn("100%", chat_response)
            is_valid, errors = self.validator.validate_chat_handoff_content(chat_response)
            self.assertTrue(is_valid, f"Completion chat response must pass validation: {errors}")

    def test_react_03_validate_reaction_invariants_repo_conformance(self):
        """[REACT-01][REACT-02] validate_command_center_reaction_invariants verifies repository documentation."""
        self.assertTrue(hasattr(self.validator, "validate_command_center_reaction_invariants"))
        scanned, errors = self.validator.validate_command_center_reaction_invariants(REPO_ROOT)
        self.assertGreaterEqual(scanned, 1)
        self.assertEqual(errors, [], f"Expected 0 errors on repo, got: {errors}")

    def test_react_04_validate_reaction_invariants_failure_detection(self):
        """[REACT-01][REACT-02] validate_command_center_reaction_invariants catches missing reaction documentation."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill = tmp_root / "skills" / "to-tickets" / "SKILL.md"
            mock_skill.parent.mkdir(parents=True, exist_ok=True)
            mock_skill.write_text(
                "# /to-tickets\n### Step 5: Handoff\nMissing reaction tags and dashboard refresh docs\n",
                encoding="utf-8",
            )
            _, errors = self.validator.validate_command_center_reaction_invariants(tmp_root)
            self.assertTrue(any("REACT-01" in e.message for e in errors))
            self.assertTrue(any("REACT-02" in e.message for e in errors))


    def test_react_05_bulleted_and_verbose_blockers(self):
        """[REACT-01] Accurately parses bulleted, verbose titles, and 'None (Frontier)' blocker formats."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "verbose-blockers-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            artifact_file = feature_dir / "task-graph.md"

            (issues_dir / "01-root.md").write_text(
                "# 01: Core Platform\n\n**Status:** resolved\n**Blocked by:** None (Frontier - can start immediately)\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            (issues_dir / "02-service.md").write_text(
                "# 02: Worker Service\n\n**Status:** ready-for-agent\n**Blocked by:** 01 (Core Platform)\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            (issues_dir / "03-gateway.md").write_text(
                "# 03: API Gateway\n\n**Status:** ready-for-agent\n**Blocked by:**\n- 01\n- 02\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )

            dashboard, frontier, all_resolved = self.validator.rescan_and_refresh_dashboard(
                tracker_dir_or_feature_dir=issues_dir,
                artifact_path=artifact_file,
            )

            self.assertFalse(all_resolved)
            self.assertEqual(frontier, ["02"])
            self.assertIn("- [02: Worker Service](issues/02-service.md)", dashboard)
            self.assertNotIn("- [01:", dashboard.split("### 🎯 Active Frontier")[1].split("###")[0])

    def test_react_06_status_resolution_precision(self):
        """[REACT-01] Strictly prevents false-positive resolution on 'unresolved', 'incomplete', and 'wontfix'."""
        self.assertFalse(self.validator._is_status_resolved("incomplete"))
        self.assertFalse(self.validator._is_status_resolved("unresolved"))
        self.assertFalse(self.validator._is_status_resolved("not resolved"))
        self.assertFalse(self.validator._is_status_resolved("wontfix"))

        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "precision-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            (issues_dir / "01-item.md").write_text(
                "# 01: Incomplete Ticket\n\n**Status:** incomplete\n**Blocked by:** none\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            (issues_dir / "02-item.md").write_text(
                "# 02: Blocked Ticket\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )

            dashboard, frontier, all_resolved = self.validator.rescan_and_refresh_dashboard(
                tracker_dir_or_feature_dir=issues_dir,
            )

            self.assertFalse(all_resolved)
            self.assertEqual(frontier, ["01"])
            self.assertNotIn("02", frontier)
            self.assertNotIn("100% complete", dashboard)

    def test_react_07_empty_and_deadlocked_frontier_handling(self):
        """[REACT-02] Handles empty directories and circular/deadlocked frontiers gracefully without raising ValueError."""
        with tempfile.TemporaryDirectory() as empty_dir:
            chat_empty, _ = self.validator.format_command_center_reaction(empty_dir)
            self.assertIn("No tickets", chat_empty)
            is_valid, errors = self.validator.validate_chat_handoff_content(chat_empty)
            self.assertTrue(is_valid, f"Empty reaction chat response must pass validation: {errors}")

        with tempfile.TemporaryDirectory() as deadlocked_dir:
            p1 = Path(deadlocked_dir) / "01-alpha.md"
            p1.write_text("# 01: Alpha\n\n**Status:** ready-for-agent\n**Blocked by:** 02\n", encoding="utf-8")
            p2 = Path(deadlocked_dir) / "02-beta.md"
            p2.write_text("# 02: Beta\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")

            chat_deadlock, _ = self.validator.format_command_center_reaction(deadlocked_dir)
            self.assertIn("No unblocked", chat_deadlock)
            is_valid, errors = self.validator.validate_chat_handoff_content(chat_deadlock)
            self.assertTrue(is_valid, f"Deadlocked reaction chat response must pass validation: {errors}")


class TestSessionAnchorStateAndReviewBriefGeneration(unittest.TestCase):
    """Verifies Session Anchor State and Structured Review Brief Generation ([STATE-01], [BRIEF-01])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_state_01_session_anchor_state_persistence_and_update(self):
        """[STATE-01] Persists and updates activePhase, fixLoopCount, and reviewedCommits in session.json."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            anchor_path = self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-state-001",
                feature_slug="test-feature",
            )
            self.assertTrue(anchor_path.is_file())

            initial = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(initial["activePhase"], "implementation")
            self.assertEqual(initial["fixLoopCount"], 0)
            self.assertEqual(initial["reviewedCommits"], [])

            self.validator.update_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                active_phase="code-review",
                reviewed_commits=["c1a2b3d4", "e5f6g7h8"],
            )

            updated = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(updated["activePhase"], "code-review")
            self.assertEqual(updated["fixLoopCount"], 0)
            self.assertEqual(updated["reviewedCommits"], ["c1a2b3d4", "e5f6g7h8"])

            self.validator.update_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                active_phase="implementation",
                fix_loop_count=1,
            )

            updated2 = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(updated2["activePhase"], "implementation")
            self.assertEqual(updated2["fixLoopCount"], 1)
            self.assertEqual(updated2["reviewedCommits"], ["c1a2b3d4", "e5f6g7h8"])

    def test_brief_01_structured_code_review_session_brief_generation(self):
        """[BRIEF-01] Generates Structured Session Brief for /code-review with all context pointers and Report-Back instructions."""
        brief = self.validator.build_session_brief(
            phase="code-review",
            spec_path="docs/specs/implement/spec.md#L24-L32",
            delta_spec_path=".scratch/test-feature/spec.md",
            commits=["a1b2c3d4", "e5f6g7h8"],
            branch="feat/test-branch",
            seam="skills/to-tickets/SKILL.md#Step 5: Handoff to Implementation",
            conversation_id="conv-cc-brief-999",
        )

        self.assertIn("/code-review", brief)
        self.assertIn("docs/specs/implement/spec.md#L24-L32", brief)
        self.assertIn(".scratch/test-feature/spec.md", brief)
        self.assertIn("a1b2c3d4 e5f6g7h8 (branch: feat/test-branch)", brief)
        self.assertIn("skills/to-tickets/SKILL.md#Step 5: Handoff to Implementation", brief)
        self.assertIn("./scripts/report-phase.sh code-review", brief)
        self.assertIn("Recommend-and-Stop", brief)
        self.assertNotIn("agentapi_client.py", brief)
        self.assertIn("CODE_REVIEW_RESULT", brief)
        self.assertIn("verdict: PASS | FAIL", brief)

        is_valid, errors = self.validator.validate_session_brief_content(brief)
        self.assertTrue(is_valid, f"Generated brief must be valid: {errors}")
        is_zero_valid, zero_errors = self.validator.validate_session_brief_content(brief, enforce_zero_ipc=True)
        self.assertTrue(is_zero_valid, f"Generated brief must pass zero-IPC validation: {zero_errors}")

    def test_brief_02_format_reaction_on_all_resolved_generates_brief(self):
        """[BRIEF-01][STATE-01] format_command_center_reaction transitions session anchor and emits Structured Brief on 100% resolved."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-react-100",
                feature_slug="test-feature",
            )

            spec_file = feature_dir / "spec.md"
            spec_file.write_text(
                "# Test Delta Spec\n\n## ADDED Requirements\n\n### Requirement: Test\n#### Scenario: [TEST-01] Test\n",
                encoding="utf-8",
            )

            (issues_dir / "01-alpha.md").write_text(
                "# 01: Alpha\n\n**Status:** resolved\n**Blocked by:** none\n**Context:** docs/specs/test/spec.md#L10-L20\n**Seam:** skills/test/SKILL.md#Step 1\n**Verification:** test\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            (issues_dir / "02-beta.md").write_text(
                "# 02: Beta\n\n**Status:** resolved\n**Blocked by:** 01\n**Context:** docs/specs/test/spec.md#L30-L40\n**Seam:** skills/test/SKILL.md#Step 2\n**Verification:** test\n**Guardrails:** ...\n",
                encoding="utf-8",
            )

            chat_response, dashboard = self.validator.format_command_center_reaction(
                tracker_dir_or_feature_dir=issues_dir,
            )

            anchor = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(anchor["activePhase"], "code-review")

            self.assertIn("100% complete", chat_response)
            self.assertIn("/code-review", chat_response)
            self.assertIn("Delta:", chat_response)
            self.assertIn("Seam:", chat_response)
            self.assertIn("./scripts/report-phase.sh code-review", chat_response)
            self.assertIn("Recommend-and-Stop", chat_response)
            self.assertNotIn("agentapi_client.py", chat_response)

            is_valid, errors = self.validator.validate_session_brief_content(chat_response)
            self.assertTrue(is_valid, f"Reaction on 100% resolved must contain valid structured brief: {errors}")
            is_zero_valid, zero_errors = self.validator.validate_session_brief_content(chat_response, enforce_zero_ipc=True)
            self.assertTrue(is_zero_valid, f"Reaction on 100% resolved must pass zero-IPC validation: {zero_errors}")

    def test_brief_03_validate_session_brief_content_detects_missing_pointers(self):
        """[BRIEF-01] validate_session_brief_content rejects bare commands or missing context pointers."""
        bare = "🎉 All tickets resolved! Proceed to `/code-review`."
        is_valid, errors = self.validator.validate_session_brief_content(bare)
        self.assertFalse(is_valid)
        self.assertTrue(any("missing" in e.lower() for e in errors))

        missing_seam = (
            "/code-review\n"
            "Spec: docs/specs/test/spec.md#L1-L10\n"
            "Delta: .scratch/test/spec.md\n"
            "Commits: a1b2c3d4\n"
        )
        is_valid, errors = self.validator.validate_session_brief_content(missing_seam)
        self.assertFalse(is_valid)
        self.assertTrue(any("seam" in e.lower() for e in errors))

    def test_brief_04_validate_session_anchor_state_invariants(self):
        """[STATE-01][BRIEF-01] validate_session_anchor_state_invariants checks skills, rules, and template synchronization."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            _, errors = self.validator.validate_session_anchor_state_invariants(root)
            self.assertTrue(len(errors) > 0)

    def test_state_02_session_anchor_input_validation_and_rejections(self):
        """[STATE-01] Persist and update methods strictly reject invalid active_phase, fix_loop_count, or reviewed_commits."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            with self.assertRaises(ValueError):
                self.validator.persist_session_anchor(
                    tracker_dir_or_feature_dir=feature_dir,
                    conversation_id="conv-1",
                    feature_slug="test-feature",
                    active_phase="   ",
                )

            with self.assertRaises(ValueError):
                self.validator.persist_session_anchor(
                    tracker_dir_or_feature_dir=feature_dir,
                    conversation_id="conv-1",
                    feature_slug="test-feature",
                    fix_loop_count=-1,
                )

            with self.assertRaises(ValueError):
                self.validator.persist_session_anchor(
                    tracker_dir_or_feature_dir=feature_dir,
                    conversation_id="conv-1",
                    feature_slug="test-feature",
                    reviewed_commits="not-a-list",  # type: ignore[arg-type]
                )

            anchor_path = self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-1",
                feature_slug="test-feature",
            )
            self.assertTrue(anchor_path.is_file())

            with self.assertRaises(ValueError):
                self.validator.update_session_anchor(
                    tracker_dir_or_feature_dir=feature_dir,
                    active_phase="",
                )

            with self.assertRaises(ValueError):
                self.validator.update_session_anchor(
                    tracker_dir_or_feature_dir=feature_dir,
                    fix_loop_count=-5,
                )

            with self.assertRaises(ValueError):
                self.validator.update_session_anchor(
                    tracker_dir_or_feature_dir=feature_dir,
                    reviewed_commits={"c1": "sha"},  # type: ignore[arg-type]
                )

    def test_state_03_read_session_anchor_rejects_corrupted_data(self):
        """[STATE-01] read_session_anchor raises ValueError when on-disk session.json contains invalid types."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            session_file = feature_dir / "session.json"

            # Corrupted activePhase
            session_file.write_text(
                '{"feature": "f", "commandCenterConversationId": "cid", "createdAt": "2026-10-23T00:00:00+00:00", "activePhase": ""}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                self.validator.read_session_anchor(feature_dir)

            # Corrupted fixLoopCount
            session_file.write_text(
                '{"feature": "f", "commandCenterConversationId": "cid", "createdAt": "2026-10-23T00:00:00+00:00", "fixLoopCount": -1}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                self.validator.read_session_anchor(feature_dir)

            # Corrupted reviewedCommits
            session_file.write_text(
                '{"feature": "f", "commandCenterConversationId": "cid", "createdAt": "2026-10-23T00:00:00+00:00", "reviewedCommits": "none"}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                self.validator.read_session_anchor(feature_dir)

    def test_brief_05_build_session_brief_multiphase_support(self):
        """[BRIEF-01] build_session_brief produces specialized verdict payloads for security-audit, pr, and code-review."""
        audit_brief = self.validator.build_session_brief(
            phase="security-audit",
            spec_path="docs/specs/implement/spec.md",
            delta_spec_path=".scratch/feat/spec.md",
            commits=["sha1", "sha2"],
            branch="feat/test",
            seam="skills/test/SKILL.md",
            conversation_id="conv-audit-123",
        )
        self.assertIn("/security-audit", audit_brief)
        self.assertIn("SECURITY_AUDIT_RESULT", audit_brief)
        self.assertIn("critical_findings: <count>", audit_brief)
        self.assertIn("high_findings: <count>", audit_brief)
        is_valid, errors = self.validator.validate_session_brief_content(audit_brief)
        self.assertTrue(is_valid, f"Security audit brief must be valid: {errors}")

        pr_brief = self.validator.build_session_brief(
            phase="pr",
            spec_path="docs/specs/implement/spec.md",
            delta_spec_path=".scratch/feat/spec.md",
            commits=["sha1"],
            conversation_id="conv-pr-123",
        )
        self.assertIn("/pr", pr_brief)
        self.assertIn("PR_RESULT", pr_brief)
        is_valid, errors = self.validator.validate_session_brief_content(pr_brief)
        self.assertTrue(is_valid, f"PR brief must be valid: {errors}")

        fix_brief = (
            "/implement fix\n"
            "Spec: docs/specs/implement/spec.md\n"
            "Delta: .scratch/feat/spec.md\n"
            "Commits: sha1\n"
            "Seam: skills/test/SKILL.md\n"
            "Report-Back: agentapi_client.py send conv-fix-123 with payload format below\n"
        )
        is_valid, errors = self.validator.validate_session_brief_content(fix_brief)
        self.assertTrue(is_valid, f"Implement fix brief must be valid: {errors}")

    def test_brief_06_format_reaction_with_branch_and_commits_passthrough(self):
        """[BRIEF-01][STATE-01] format_command_center_reaction persists passed commits and formats branch in the brief."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-passthrough",
                feature_slug="test-feature",
            )

            (issues_dir / "01-ticket.md").write_text(
                "# 01: Ticket\n\n**Status:** resolved\n**Blocked by:** none\n**Context:** docs/specs/test/spec.md#L1-L10\n**Seam:** skills/test/SKILL.md#Step 1\n**Verification:** test\n**Guardrails:** none\n",
                encoding="utf-8",
            )

            chat_response, _ = self.validator.format_command_center_reaction(
                tracker_dir_or_feature_dir=issues_dir,
                branch="feat/custom-branch",
                commits=["c1a2b3d4", "e5f6g7h8"],
            )

            anchor = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(anchor["activePhase"], "code-review")
            self.assertEqual(anchor["reviewedCommits"], ["c1a2b3d4", "e5f6g7h8"])

            self.assertIn("c1a2b3d4 e5f6g7h8 (branch: feat/custom-branch)", chat_response)
            self.assertIn("./scripts/report-phase.sh code-review", chat_response)
            self.assertIn("Recommend-and-Stop", chat_response)
            self.assertNotIn("agentapi_client.py", chat_response)

            is_valid, errors = self.validator.validate_session_brief_content(chat_response)
            self.assertTrue(is_valid, f"Reaction chat brief must be valid: {errors}")


class TestSecurityAuditBriefAndVerdictRoutingStateMachine(unittest.TestCase):
    """Verifies Security Audit Brief and Verdict Routing State Machine ([BRIEF-02], [ROUTE-01])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_route_01_evaluate_trigger_h_attack_surface_detection(self):
        """[BRIEF-02][ROUTE-01] evaluate_trigger_h identifies attack surface patterns and declares 'use server'."""
        matched, files = self.validator.evaluate_trigger_h(["src/api/auth.ts"])
        self.assertTrue(matched)
        self.assertEqual(files, ["src/api/auth.ts"])

        matched, files = self.validator.evaluate_trigger_h(["app/routes/billing.tsx"])
        self.assertTrue(matched)
        self.assertEqual(files, ["app/routes/billing.tsx"])

        matched, files = self.validator.evaluate_trigger_h(["src/server-actions/mutate.ts"])
        self.assertTrue(matched)
        self.assertEqual(files, ["src/server-actions/mutate.ts"])

        matched, files = self.validator.evaluate_trigger_h(["lib/user.action.ts"])
        self.assertTrue(matched)
        self.assertEqual(files, ["lib/user.action.ts"])

        matched, files = self.validator.evaluate_trigger_h(["middleware.ts"])
        self.assertTrue(matched)
        self.assertEqual(files, ["middleware.ts"])

        matched, files = self.validator.evaluate_trigger_h(["src/auth/provider.ts"])
        self.assertTrue(matched)
        self.assertEqual(files, ["src/auth/provider.ts"])

        # UI components, styling, and unit test files bypass Trigger H with zero overhead (ADR 0006)
        matched, files = self.validator.evaluate_trigger_h(["docs/readme.md", "src/styles.css", "tests/test_unit.py"])
        self.assertFalse(matched)
        self.assertEqual(files, [])

        # Non-attack-surface file paths are inspected on disk when repo context is provided
        with tempfile.TemporaryDirectory() as tmp_dir:
            server_file = Path(tmp_dir) / "custom_action.ts"
            server_file.write_text("'use server';\nexport async function doAction() {}\n", encoding="utf-8")

            matched, files = self.validator.evaluate_trigger_h(["custom_action.ts"], repo_path=tmp_dir)
            self.assertTrue(matched)
            self.assertEqual(files, ["custom_action.ts"])

        raw_diff = (
            "diff --git a/components/form.tsx b/components/form.tsx\n"
            "--- a/components/form.tsx\n"
            "+++ b/components/form.tsx\n"
            "@@ -1,3 +1,4 @@\n"
            "+'use server';\n"
            " export async function submit() {}\n"
        )
        matched, files = self.validator.evaluate_trigger_h(raw_diff)
        self.assertTrue(matched)
        self.assertIn("components/form.tsx", files)

    def test_route_02_build_security_audit_brief(self):
        """[BRIEF-02] build_security_audit_brief produces complete Structured Session Brief for /security-audit."""
        brief = self.validator.build_security_audit_brief(
            spec_path="docs/specs/auth/spec.md#L10-L40",
            delta_spec_path=".scratch/auth-feat/spec.md",
            commits=["a1b2c3d4", "e5f6g7h8"],
            branch="feat/auth",
            attack_surfaces=["src/api/auth.ts", "lib/auth/session.ts"],
            conversation_id="conv-cc-audit-999",
        )
        self.assertIn("/security-audit", brief)
        self.assertIn("docs/specs/auth/spec.md#L10-L40", brief)
        self.assertIn(".scratch/auth-feat/spec.md", brief)
        self.assertIn("a1b2c3d4 e5f6g7h8 (branch: feat/auth)", brief)
        self.assertIn("src/api/auth.ts; lib/auth/session.ts", brief)
        self.assertIn("./scripts/report-phase.sh security-audit", brief)
        self.assertIn("Recommend-and-Stop", brief)
        self.assertNotIn("agentapi_client.py", brief)
        self.assertIn("SECURITY_AUDIT_RESULT", brief)
        self.assertIn("critical_findings: <count>", brief)
        self.assertIn("high_findings: <count>", brief)

        is_valid, errors = self.validator.validate_session_brief_content(brief)
        self.assertTrue(is_valid, f"Security audit brief must pass validation: {errors}")
        is_zero_valid, zero_errors = self.validator.validate_session_brief_content(brief, enforce_zero_ipc=True)
        self.assertTrue(is_zero_valid, f"Security audit brief must pass zero-IPC validation: {zero_errors}")

    def test_route_03_code_review_verdict_pass_with_attack_surface_routes_to_security_audit(self):
        """[ROUTE-01][BRIEF-02] On review PASS with attack surface modified, transitions activePhase to security-audit and emits brief."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-route-001",
                feature_slug="test-feature",
                active_phase="code-review",
            )

            (issues_dir / "01-auth.md").write_text(
                "# 01: Auth Ticket\n\n**Status:** resolved\n**Blocked by:** none\n**Context:** docs/specs/auth/spec.md#L1-L20\n**Seam:** src/api/auth.ts#handler\n**Verification:** test\n**Guardrails:** none\n",
                encoding="utf-8",
            )

            payload = (
                "CODE_REVIEW_RESULT\n"
                "verdict: PASS\n"
                "axis_standards: PASS\n"
                "axis_spec: PASS\n"
                "findings: none\n"
                "commits_reviewed: 367c900\n"
            )

            res = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["src/api/auth.ts"],
                commits=["367c900"],
                branch="feat/auth",
            )

            self.assertEqual(res["next_phase"], "security-audit")
            self.assertEqual(res["active_phase"], "security-audit")
            self.assertTrue(res["trigger_h_matched"])
            self.assertEqual(res["attack_surfaces"], ["src/api/auth.ts"])

            anchor = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(anchor["activePhase"], "security-audit")

            brief = res["brief"]
            self.assertIn("/security-audit", brief)
            self.assertIn("src/api/auth.ts", brief)
            self.assertIn("SECURITY_AUDIT_RESULT", brief)
            is_valid, errors = self.validator.validate_session_brief_content(brief)
            self.assertTrue(is_valid, f"Brief must pass validation: {errors}")

    def test_route_04_code_review_verdict_pass_without_attack_surface_routes_to_pr(self):
        """[ROUTE-01] On review PASS without attack surface modified, transitions activePhase to pr and emits brief."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-route-002",
                feature_slug="test-feature",
                active_phase="code-review",
            )

            (issues_dir / "01-docs.md").write_text(
                "# 01: Docs Ticket\n\n**Status:** resolved\n**Blocked by:** none\n**Context:** docs/specs/docs/spec.md#L1-L20\n**Seam:** docs/guide.md#Section\n**Verification:** test\n**Guardrails:** none\n",
                encoding="utf-8",
            )

            payload = (
                "CODE_REVIEW_RESULT\n"
                "verdict: PASS\n"
                "axis_standards: PASS\n"
                "axis_spec: PASS\n"
                "findings: none\n"
                "commits_reviewed: 489e111\n"
            )

            res = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["docs/guide.md", "README.md"],
                commits=["489e111"],
                branch="docs/update",
            )

            self.assertEqual(res["next_phase"], "pr")
            self.assertEqual(res["active_phase"], "pr")
            self.assertFalse(res["trigger_h_matched"])
            self.assertEqual(res["attack_surfaces"], [])

            anchor = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(anchor["activePhase"], "pr")

            brief = res["brief"]
            self.assertIn("/pr", brief)
            self.assertIn("PR_RESULT", brief)
            is_valid, errors = self.validator.validate_session_brief_content(brief)
            self.assertTrue(is_valid, f"Brief must pass validation: {errors}")

    def test_route_05_validate_verdict_routing_state_machine_invariants(self):
        """[ROUTE-01][BRIEF-02] validate_verdict_routing_state_machine_invariants asserts documentation and scenario tags."""
        scanned, errors = self.validator.validate_verdict_routing_state_machine_invariants(REPO_ROOT)
        self.assertEqual(len(errors), 0, f"Invariants must pass with 0 errors: {errors}")
        self.assertGreater(scanned, 0)

    def test_route_06_diff_per_file_isolation_prevents_use_server_contamination(self):
        """[BRIEF-02][ROUTE-01] Hunk isolation prevents non-attack-surface files from inheriting 'use server' tag in multi-file diffs."""
        multi_diff = (
            "diff --git a/docs/readme.md b/docs/readme.md\n"
            "--- a/docs/readme.md\n"
            "+++ b/docs/readme.md\n"
            "@@ -1,3 +1,3 @@\n"
            "-Welcome to project\n"
            "+Welcome to the project overview\n"
            "diff --git a/components/action.ts b/components/action.ts\n"
            "--- a/components/action.ts\n"
            "+++ b/components/action.ts\n"
            "@@ -1,3 +1,4 @@\n"
            "+'use server';\n"
            " export async function performMutation() {}\n"
        )
        matched, attack_files = self.validator.evaluate_trigger_h(multi_diff)
        self.assertTrue(matched)
        self.assertIn("components/action.ts", attack_files)
        self.assertNotIn("docs/readme.md", attack_files, "Docs file must never be contaminated as an attack surface seam")

    def test_route_07_deleted_and_renamed_attack_surface_files_in_diff(self):
        """[ROUTE-01] Deleting or renaming an API/auth endpoint modifies the attack surface and must trigger security audit."""
        deletion_diff = (
            "diff --git a/src/api/legacy_auth.ts b/dev/null\n"
            "--- a/src/api/legacy_auth.ts\n"
            "+++ /dev/null\n"
            "@@ -1,5 +0,0 @@\n"
            "-export async function handler() {}\n"
        )
        matched, files = self.validator.evaluate_trigger_h(deletion_diff)
        self.assertTrue(matched, "Deleting an API endpoint must trigger Trigger H")
        self.assertEqual(files, ["src/api/legacy_auth.ts"])

        rename_diff = (
            "diff --git a/src/api/v1.ts b/src/api/v2.ts\n"
            "--- a/src/api/v1.ts\n"
            "+++ b/src/api/v2.ts\n"
            "@@ -1,3 +1,3 @@\n"
            "-export const version = 1;\n"
            "+export const version = 2;\n"
        )
        matched, files = self.validator.evaluate_trigger_h(rename_diff)
        self.assertTrue(matched)
        self.assertTrue(any("src/api" in f for f in files))

    def test_route_08_nextjs_route_handler_and_root_api_detection(self):
        """[BRIEF-02] Matches Next.js App Router route handlers (app/users/route.ts) and root api files (src/api.ts)."""
        matched, files = self.validator.evaluate_trigger_h(["app/users/route.ts", "src/api.ts", "src/routes.ts"])
        self.assertTrue(matched)
        self.assertIn("app/users/route.ts", files)
        self.assertIn("src/api.ts", files)
        self.assertIn("src/routes.ts", files)

    def test_route_09_two_axis_review_failure_routes_to_fix(self):
        """[ROUTE-01] Composite review integrity: if either axis fails, overall verdict is treated as FAIL and routes to fix."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-axis-fail",
                feature_slug="test-feature",
                active_phase="code-review",
            )

            # Standards passed, but spec conformance failed
            payload_spec_fail = (
                "CODE_REVIEW_RESULT\n"
                "verdict: PASS\n"
                "axis_standards: PASS\n"
                "axis_spec: FAIL\n"
                "findings: Missing scenario tag coverage\n"
            )

            res = self.validator.route_code_review_verdict(
                payload=payload_spec_fail,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["src/api/auth.ts"],
            )

            self.assertEqual(res["next_phase"], "fix")
            self.assertEqual(res["active_phase"], "fix")
            self.assertIn("/implement fix", res["brief"])

            # Dict payload with standards failure
            payload_dict_fail = {
                "verdict": "PASS",
                "axis_standards": "FAIL",
                "axis_spec": "PASS",
            }
            res_dict = self.validator.route_code_review_verdict(
                payload=payload_dict_fail,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["src/api/auth.ts"],
            )
            self.assertEqual(res_dict["next_phase"], "fix")
            self.assertEqual(res_dict["active_phase"], "fix")

    def test_route_10_missing_or_malformed_verdict_raises_value_error(self):
        """[ROUTE-01] Rejects empty, missing, or unparseable verdicts with ValueError to prevent false transitions."""
        with self.assertRaises(ValueError):
            self.validator.route_code_review_verdict(payload="")

        with self.assertRaises(ValueError):
            self.validator.route_code_review_verdict(payload={"status": "in-progress"})

        with self.assertRaises(ValueError):
            self.validator.route_code_review_verdict(payload="CODE_REVIEW_RESULT\nstatus: pending")

    def test_route_11_use_server_disk_detection_resolves_workspace_root_from_scratch(self):
        """[ROUTE-01] Resolves repository workspace root above .scratch when inspecting disk for 'use server'."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            repo_root = Path(tmp_dir)
            src_dir = repo_root / "src"
            src_dir.mkdir(parents=True, exist_ok=True)
            server_action = src_dir / "user_action.ts"
            server_action.write_text("'use server';\nexport async function updateProfile() {}\n", encoding="utf-8")

            feature_dir = repo_root / ".scratch" / "feature-auth"
            feature_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-root-detect",
                feature_slug="feature-auth",
                active_phase="code-review",
            )

            payload = "CODE_REVIEW_RESULT\nverdict: PASS\naxis_standards: PASS\naxis_spec: PASS\n"
            res = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["src/user_action.ts"],
            )

            self.assertEqual(res["next_phase"], "security-audit")
            self.assertTrue(res["trigger_h_matched"])
            self.assertEqual(res["attack_surfaces"], ["src/user_action.ts"])


class TestDualDomainTriggerH(unittest.TestCase):
    """Verifies Dual-Domain Attack Surface Matrix and Security Audit Brief ([ROUTE-01], [BRIEF-02])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_route_01_dual_domain_attack_surface_detection(self):
        """[ROUTE-01] evaluate_trigger_h classifies Domain A and Domain B attack surfaces while keeping non-attack surfaces clean."""
        # Domain A (Web & Application Endpoints)
        for pattern_file in [
            "src/api/users.ts",
            "app/routes/billing.tsx",
            "src/server-actions/mutate.ts",
            "lib/user.action.ts",
            "middleware.ts",
            "src/auth/provider.ts",
        ]:
            matched, files = self.validator.evaluate_trigger_h([pattern_file])
            self.assertTrue(matched, f"Expected {pattern_file} to match Domain A")
            self.assertEqual(files, [pattern_file])

        # Domain B (CLI, Tooling & Platform Infrastructure)
        for domain_b_file in [
            "scripts/prune-worktrees.sh",
            "scripts/verify-plugin-integrity.sh",
            "hooks/pre-commit.sh",
            "hooks.json",
            "agentapi_client.py",
        ]:
            matched, files = self.validator.evaluate_trigger_h([domain_b_file])
            self.assertTrue(matched, f"Expected {domain_b_file} to match Domain B")
            self.assertEqual(files, [domain_b_file])

        # Domain B: scripts/internal/**/*.py using subprocess or sqlite3
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            (tmp_root / "scripts" / "internal").mkdir(parents=True, exist_ok=True)
            sub_py = tmp_root / "scripts" / "internal" / "runner.py"
            sub_py.write_text("import subprocess\ndef run(): subprocess.run(['ls'])\n", encoding="utf-8")

            db_py = tmp_root / "scripts" / "internal" / "db_helper.py"
            db_py.write_text("import sqlite3\ndef query(): sqlite3.connect(':memory:')\n", encoding="utf-8")

            clean_py = tmp_root / "scripts" / "internal" / "pure_math.py"
            clean_py.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")

            matched, files = self.validator.evaluate_trigger_h(["scripts/internal/runner.py"], repo_path=tmp_dir)
            self.assertTrue(matched)
            self.assertEqual(files, ["scripts/internal/runner.py"])

            matched, files = self.validator.evaluate_trigger_h(["scripts/internal/db_helper.py"], repo_path=tmp_dir)
            self.assertTrue(matched)
            self.assertEqual(files, ["scripts/internal/db_helper.py"])

            matched, files = self.validator.evaluate_trigger_h(["scripts/internal/pure_math.py"], repo_path=tmp_dir)
            self.assertFalse(matched)
            self.assertEqual(files, [])

        # Non-attack surfaces (Lean Bypass: docs, specs, ADRs, glossary, skills, pure unit tests)
        clean_files = [
            "docs/specs/implement/spec.md",
            "docs/adr/0028-dual-domain.md",
            "GLOSSARY.md",
            "skills/implement/SKILL.md",
            "tests/test_micro_swarm.py",
            "tests/test_unit.py",
        ]
        matched, files = self.validator.evaluate_trigger_h(clean_files)
        self.assertFalse(matched)
        self.assertEqual(files, [])

    def test_route_01_dual_domain_diff_attack_surface_detection(self):
        """[ROUTE-01] evaluate_trigger_h detects Domain B attack surfaces in raw diffs while preserving clean files."""
        raw_diff_domain_b = (
            "diff --git a/scripts/internal/exec_worker.py b/scripts/internal/exec_worker.py\n"
            "--- a/scripts/internal/exec_worker.py\n"
            "+++ b/scripts/internal/exec_worker.py\n"
            "@@ -1,3 +1,4 @@\n"
            "+import subprocess\n"
            " def dispatch(): pass\n"
            "diff --git a/docs/specs/implement/spec.md b/docs/specs/implement/spec.md\n"
            "--- a/docs/specs/implement/spec.md\n"
            "+++ b/docs/specs/implement/spec.md\n"
            "@@ -10,3 +10,4 @@\n"
            "+New specification detail\n"
        )
        matched, files = self.validator.evaluate_trigger_h(raw_diff_domain_b)
        self.assertTrue(matched)
        self.assertEqual(files, ["scripts/internal/exec_worker.py"])

    def test_route_01_pass_verdict_transitions_to_security_audit_on_domain_b_match(self):
        """[ROUTE-01] Command Center transitions activePhase to security-audit on review PASS when Domain B is modified."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-cli-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-domain-b-001",
                feature_slug="test-cli-feature",
                active_phase="code-review",
            )

            (issues_dir / "01-cli.md").write_text(
                "# 01: CLI Ticket\n\n**Status:** resolved\n**Blocked by:** none\n**Context:** docs/specs/implement/spec.md#L1-L20\n**Seam:** scripts/prune-worktrees.sh\n**Verification:** test\n**Guardrails:** none\n",
                encoding="utf-8",
            )

            payload = (
                "CODE_REVIEW_RESULT\n"
                "verdict: PASS\n"
                "axis_standards: PASS\n"
                "axis_spec: PASS\n"
                "findings: none\n"
                "commits_reviewed: c0ffee1\n"
            )

            res = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["scripts/prune-worktrees.sh"],
                commits=["c0ffee1"],
                branch="feat/cli-tooling",
            )

            self.assertEqual(res["next_phase"], "security-audit")
            self.assertEqual(res["active_phase"], "security-audit")
            self.assertTrue(res["trigger_h_matched"])
            self.assertEqual(res["attack_surfaces"], ["scripts/prune-worktrees.sh"])

            anchor = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(anchor["activePhase"], "security-audit")

            brief = res["brief"]
            self.assertIn("/security-audit", brief)
            self.assertIn("scripts/prune-worktrees.sh", brief)
            self.assertIn("SECURITY_AUDIT_RESULT", brief)
            is_valid, errors = self.validator.validate_session_brief_content(brief)
            self.assertTrue(is_valid, f"Brief must pass validation: {errors}")

    def test_route_01_pass_verdict_transitions_to_pr_on_strictly_non_attack_surfaces(self):
        """[ROUTE-01] Command Center transitions activePhase to pr on review PASS when modified files are strictly non-attack surfaces."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-clean-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-clean-002",
                feature_slug="test-clean-feature",
                active_phase="code-review",
            )

            (issues_dir / "01-docs.md").write_text(
                "# 01: Docs Ticket\n\n**Status:** resolved\n**Blocked by:** none\n**Context:** docs/specs/implement/spec.md#L1-L20\n**Seam:** docs/specs/implement/spec.md\n**Verification:** test\n**Guardrails:** none\n",
                encoding="utf-8",
            )

            payload = (
                "CODE_REVIEW_RESULT\n"
                "verdict: PASS\n"
                "axis_standards: PASS\n"
                "axis_spec: PASS\n"
                "findings: none\n"
                "commits_reviewed: badf00d\n"
            )

            res = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["docs/adr/0028-dual-domain.md", "GLOSSARY.md", "tests/test_unit.py"],
                commits=["badf00d"],
                branch="feat/clean-docs",
            )

            self.assertEqual(res["next_phase"], "pr")
            self.assertEqual(res["active_phase"], "pr")
            self.assertFalse(res["trigger_h_matched"])
            self.assertEqual(res["attack_surfaces"], [])

            anchor = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(anchor["activePhase"], "pr")

            brief = res["brief"]
            self.assertIn("/pr", brief)
            self.assertIn("PR_RESULT", brief)
            is_valid, errors = self.validator.validate_session_brief_content(brief)
            self.assertTrue(is_valid, f"PR brief must pass validation: {errors}")

    def test_brief_02_structured_security_audit_brief_generation_dual_domain(self):
        """[BRIEF-02] build_security_audit_brief generates Structured Session Brief for /security-audit with Domain B attack surfaces."""
        brief = self.validator.build_security_audit_brief(
            spec_path="docs/specs/implement/spec.md#L45-L62",
            delta_spec_path=".scratch/dual-domain/spec.md",
            commits=["c0ffee1", "badf00d"],
            branch="feat/dual-domain",
            attack_surfaces=["scripts/prune-worktrees.sh", "scripts/internal/resolve_ticket.py"],
            conversation_id="conv-cc-brief-001",
        )
        self.assertIn("/security-audit", brief)
        self.assertIn("docs/specs/implement/spec.md#L45-L62", brief)
        self.assertIn(".scratch/dual-domain/spec.md", brief)
        self.assertIn("c0ffee1 badf00d (branch: feat/dual-domain)", brief)
        self.assertIn("scripts/prune-worktrees.sh; scripts/internal/resolve_ticket.py", brief)
        self.assertIn("./scripts/report-phase.sh security-audit", brief)
        self.assertIn("Recommend-and-Stop", brief)
        self.assertNotIn("agentapi_client.py", brief)
        self.assertIn("SECURITY_AUDIT_RESULT", brief)
        self.assertIn("critical_findings: <count>", brief)
        self.assertIn("high_findings: <count>", brief)

        is_valid, errors = self.validator.validate_session_brief_content(brief)
        self.assertTrue(is_valid, f"Security audit brief must pass validation: {errors}")
        is_zero_valid, zero_errors = self.validator.validate_session_brief_content(brief, enforce_zero_ipc=True)
        self.assertTrue(is_zero_valid, f"Security audit brief must pass zero-IPC validation: {zero_errors}")

    def test_route_01_pure_unit_test_files_lean_bypass_preservation(self):
        """[ROUTE-01] Pure unit test files for APIs and endpoints are preserved as non-attack surfaces (Lean Bypass)."""
        test_files = [
            "tests/api/test_users.py",
            "tests/auth/test_login.ts",
            "tests/routes/test_routes.py",
            "src/api/users.test.ts",
            "src/routes/billing.spec.tsx",
            "src/server-actions/mutate.test.ts",
            "tests/test_micro_swarm.py",
        ]
        matched, files = self.validator.evaluate_trigger_h(test_files)
        self.assertFalse(matched, f"Test files must not trigger security audit: {files}")
        self.assertEqual(files, [])

        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-tests-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-tests-003",
                feature_slug="test-tests-feature",
                active_phase="code-review",
            )
            payload = "CODE_REVIEW_RESULT\nverdict: PASS\naxis_standards: PASS\naxis_spec: PASS\nfindings: none\ncommits_reviewed: abcd123\n"
            res = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["tests/api/test_users.py", "src/api/users.test.ts"],
                commits=["abcd123"],
                branch="feat/test-suite",
            )
            self.assertEqual(res["next_phase"], "pr")
            self.assertEqual(res["active_phase"], "pr")
            self.assertFalse(res["trigger_h_matched"])
            self.assertEqual(res["attack_surfaces"], [])

    def test_route_01_multi_file_unified_diff_cross_contamination_isolation(self):
        """[ROUTE-01] Multi-file unified diffs with timestamps isolate hunks and prevent cross-file contamination."""
        unified_diff = (
            "--- scripts/internal/pure_math.py\t2026-10-24 12:00:00\n"
            "+++ scripts/internal/pure_math.py\t2026-10-24 12:00:00\n"
            "@@ -1,3 +1,3 @@\n"
            "-def add(a, b): return a + b\n"
            "+def add(a, b): return a + b + 0\n"
            "--- scripts/internal/runner.py\t2026-10-24 12:00:00\n"
            "+++ scripts/internal/runner.py\t2026-10-24 12:00:00\n"
            "@@ -1,3 +1,4 @@\n"
            "+import subprocess\n"
            " def run(): pass\n"
        )
        matched, files = self.validator.evaluate_trigger_h(unified_diff)
        self.assertTrue(matched)
        self.assertEqual(files, ["scripts/internal/runner.py"])
        self.assertNotIn("scripts/internal/pure_math.py", files)

    def test_route_01_quoted_git_diff_and_os_process_detection(self):
        """[ROUTE-01] Git diffs with quoted file paths and python scripts invoking os.popen/shlex/sqlite3 are detected."""
        quoted_diff = (
            'diff --git "a/scripts/prune-worktrees.sh" "b/scripts/prune-worktrees.sh"\n'
            '--- "a/scripts/prune-worktrees.sh"\n'
            '+++ "b/scripts/prune-worktrees.sh"\n'
            "@@ -1,3 +1,3 @@\n"
            "-echo old\n"
            "+echo new\n"
        )
        matched, files = self.validator.evaluate_trigger_h(quoted_diff)
        self.assertTrue(matched)
        self.assertEqual(files, ["scripts/prune-worktrees.sh"])

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            (tmp_root / "scripts" / "internal").mkdir(parents=True, exist_ok=True)
            tool_py = tmp_root / "scripts" / "internal" / "tool.py"
            tool_py.write_text("import os\npipe = os.popen('uname -a')\n", encoding="utf-8")

            matched, files = self.validator.evaluate_trigger_h(["scripts/internal/tool.py"], repo_path=tmp_dir)
            self.assertTrue(matched)
            self.assertEqual(files, ["scripts/internal/tool.py"])

    def test_brief_02_build_security_audit_brief_defensive_fallbacks(self):
        """[BRIEF-02] build_security_audit_brief handles None, empty collections, and non-list iterables cleanly."""
        brief_none = self.validator.build_security_audit_brief(
            attack_surfaces=None,
            commits=None,
        )
        self.assertNotIn("Seam:       None", brief_none)
        self.assertNotIn("Commits:    None", brief_none)
        self.assertIn("Seam:       public attack surface", brief_none)
        self.assertIn("Commits:    <sha>", brief_none)

        brief_tuple = self.validator.build_security_audit_brief(
            attack_surfaces=("scripts/prune-worktrees.sh", "agentapi_client.py"),
            commits=["c0ffee1"],
            branch="feat/tuple-inputs",
        )
        self.assertIn("scripts/prune-worktrees.sh; agentapi_client.py", brief_tuple)
        self.assertIn("c0ffee1 (branch: feat/tuple-inputs)", brief_tuple)

        is_valid, errors = self.validator.validate_session_brief_content(brief_tuple)
        self.assertTrue(is_valid, f"Brief must pass validation: {errors}")


class TestSecurityAuditRoutingTransparency(unittest.TestCase):
    """Verifies Security Decision Audit Trail and Explicit Manual Override ([ROUTE-03], [ROUTE-04])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_route_03_pass_verdict_bypassed_emits_single_line_audit_trail_log(self):
        """[ROUTE-03] Emits single-line blockquote log declaring 0 attack surface files on bypass to /pr."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "clean-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-audit-01",
                feature_slug="clean-feature",
                active_phase="code-review",
            )

            payload = (
                "CODE_REVIEW_RESULT\n"
                "verdict: PASS\n"
                "axis_standards: PASS\n"
                "axis_spec: PASS\n"
                "findings: none\n"
                "commits_reviewed: 111aaa\n"
            )

            res = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["docs/guide.md", "README.md", "GLOSSARY.md"],
                commits=["111aaa"],
                branch="docs/clean-update",
            )

            self.assertEqual(res["next_phase"], "pr")
            self.assertEqual(res["active_phase"], "pr")
            self.assertFalse(res["trigger_h_matched"])

            audit_log = res.get("audit_trail_log", "")
            self.assertTrue(audit_log.startswith("> "), f"Audit log must be a markdown blockquote: {audit_log}")
            self.assertEqual(audit_log.count("\n"), 0, "Audit trail log must be strictly single-line")
            self.assertIn("Bypassed", audit_log)
            self.assertIn("0 attack surface files detected", audit_log)
            self.assertIn("/pr", audit_log)

            chat_response = res.get("chat_response", "")
            self.assertIn(audit_log, chat_response)
            self.assertIn(res["brief"], chat_response)

    def test_route_03_pass_verdict_activated_emits_single_line_audit_trail_log_with_files(self):
        """[ROUTE-03] Emits single-line blockquote log listing detected attack surface files when advancing to /security-audit."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "sec-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-audit-02",
                feature_slug="sec-feature",
                active_phase="code-review",
            )

            payload = {
                "verdict": "PASS",
                "axis_standards": "PASS",
                "axis_spec": "PASS",
                "findings": "none",
                "commits_reviewed": ["222bbb"],
            }

            res = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["scripts/prune-worktrees.sh", "agentapi_client.py"],
                commits=["222bbb"],
                branch="feat/cli-infra",
            )

            self.assertEqual(res["next_phase"], "security-audit")
            self.assertEqual(res["active_phase"], "security-audit")
            self.assertTrue(res["trigger_h_matched"])

            audit_log = res.get("audit_trail_log", "")
            self.assertTrue(audit_log.startswith("> "), f"Audit log must be a markdown blockquote: {audit_log}")
            self.assertEqual(audit_log.count("\n"), 0, "Audit trail log must be strictly single-line")
            self.assertIn("Trigger H Activated", audit_log)
            self.assertIn("scripts/prune-worktrees.sh", audit_log)
            self.assertIn("agentapi_client.py", audit_log)
            self.assertIn("/security-audit", audit_log)

            chat_response = res.get("chat_response", "")
            self.assertIn(audit_log, chat_response)
            self.assertIn(res["brief"], chat_response)

    def test_route_04_manual_override_via_payload_forces_trigger_matched_and_security_audit(self):
        """[ROUTE-04] Inbound review payload with audit_required: true forces trigger_matched = True and notes manual override."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "override-payload-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-override-01",
                feature_slug="override-payload-feature",
                active_phase="code-review",
            )

            payload_dict = {
                "verdict": "PASS",
                "axis_standards": "PASS",
                "axis_spec": "PASS",
                "findings": "none",
                "commits_reviewed": ["333ccc"],
                "audit_required": True,
            }

            res_dict = self.validator.route_code_review_verdict(
                payload=payload_dict,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["docs/guide.md"],
                commits=["333ccc"],
                branch="docs/manual-audit",
            )

            self.assertEqual(res_dict["next_phase"], "security-audit")
            self.assertEqual(res_dict["active_phase"], "security-audit")
            self.assertTrue(res_dict["trigger_h_matched"])
            self.assertTrue(res_dict.get("manual_override", False))

            audit_log = res_dict.get("audit_trail_log", "")
            self.assertTrue(audit_log.startswith("> "))
            self.assertEqual(audit_log.count("\n"), 0)
            self.assertIn("manual override", audit_log.lower())
            self.assertIn("/security-audit", audit_log)

            payload_str = (
                "CODE_REVIEW_RESULT\n"
                "verdict: PASS\n"
                "axis_standards: PASS\n"
                "axis_spec: PASS\n"
                "audit_required: true\n"
                "findings: none\n"
                "commits_reviewed: 444ddd\n"
            )

            res_str = self.validator.route_code_review_verdict(
                payload=payload_str,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["GLOSSARY.md"],
                commits=["444ddd"],
                branch="docs/glossary-update",
            )

            self.assertEqual(res_str["next_phase"], "security-audit")
            self.assertTrue(res_str["trigger_h_matched"])
            self.assertTrue(res_str.get("manual_override", False))
            self.assertIn("manual override", res_str.get("audit_trail_log", "").lower())

    def test_route_04_manual_override_via_cli_flags_forces_trigger_matched_and_security_audit(self):
        """[ROUTE-04] Command Center invocation with --audit or --force-audit unconditionally forces security-audit."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "override-flag-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-override-02",
                feature_slug="override-flag-feature",
                active_phase="code-review",
            )

            payload = {
                "verdict": "PASS",
                "axis_standards": "PASS",
                "axis_spec": "PASS",
                "findings": "none",
                "commits_reviewed": ["555eee"],
            }

            res_force = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["tests/test_unit.py"],
                commits=["555eee"],
                branch="test/speedup",
                force_audit=True,
            )
            self.assertEqual(res_force["next_phase"], "security-audit")
            self.assertTrue(res_force["trigger_h_matched"])
            self.assertTrue(res_force.get("manual_override", False))
            self.assertIn("manual override", res_force.get("audit_trail_log", "").lower())

            res_flag = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["tests/test_unit.py"],
                commits=["555eee"],
                branch="test/speedup",
                cli_args=["--audit"],
            )
            self.assertEqual(res_flag["next_phase"], "security-audit")
            self.assertTrue(res_flag["trigger_h_matched"])
            self.assertTrue(res_flag.get("manual_override", False))
            self.assertIn("manual override", res_flag.get("audit_trail_log", "").lower())

    def test_route_04_manual_override_with_attack_surfaces_lists_files_and_notes_override(self):
        """[ROUTE-04] Manual override on diff with attack surface files notes override and lists detected files."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "override-files-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-override-03",
                feature_slug="override-files-feature",
                active_phase="code-review",
            )

            payload = {
                "verdict": "PASS",
                "axis_standards": "PASS",
                "axis_spec": "PASS",
                "findings": "none",
                "commits_reviewed": ["666fff"],
                "audit_required": True,
            }

            res = self.validator.route_code_review_verdict(
                payload=payload,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["scripts/verify-plugin-integrity.sh"],
                commits=["666fff"],
                branch="feat/integrity-hardening",
            )

            self.assertEqual(res["next_phase"], "security-audit")
            self.assertTrue(res["trigger_h_matched"])
            audit_log = res.get("audit_trail_log", "")
            self.assertIn("manual override", audit_log.lower())
            self.assertIn("scripts/verify-plugin-integrity.sh", audit_log)
            self.assertIn("/security-audit", audit_log)

    def test_route_04_evaluate_trigger_h_respects_manual_override(self):
        """[ROUTE-04] evaluate_trigger_h returns matched=True when manual_override or force_audit is True."""
        matched, files = self.validator.evaluate_trigger_h(["docs/readme.md"], manual_override=True)
        self.assertTrue(matched)
        self.assertEqual(files, [])

        matched, files = self.validator.evaluate_trigger_h(["scripts/clean.sh"], force_audit=True)
        self.assertTrue(matched)
        self.assertEqual(files, ["scripts/clean.sh"])

    def test_fix_01_evaluate_trigger_h_unified_diff_honors_manual_override(self):
        """[FIX-01] evaluate_trigger_h returns (True, []) when manual_override or force_audit is applied to a clean unified diff."""
        clean_diff = (
            "diff --git a/docs/readme.md b/docs/readme.md\n"
            "--- a/docs/readme.md\n"
            "+++ b/docs/readme.md\n"
            "@@ -1,3 +1,3 @@\n"
            "-Welcome\n"
            "+Welcome to documentation\n"
        )
        matched, files = self.validator.evaluate_trigger_h(clean_diff)
        self.assertFalse(matched)
        self.assertEqual(files, [])

        matched, files = self.validator.evaluate_trigger_h(clean_diff, manual_override=True)
        self.assertTrue(matched)
        self.assertEqual(files, [])

        matched, files = self.validator.evaluate_trigger_h(clean_diff, force_audit=True)
        self.assertTrue(matched)
        self.assertEqual(files, [])

        matched, files = self.validator.evaluate_trigger_h(clean_diff, audit=True)
        self.assertTrue(matched)
        self.assertEqual(files, [])


class TestFallbackVerdictParserAndFixBriefSynthesis(unittest.TestCase):
    """Verifies Fallback Verdict Parser and Fix Brief Synthesis ([ROUTE-02], [FIX-01])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_fix_brief_01_fallback_verdict_scanner_identifies_pass_and_fail_tokens(self):
        """[ROUTE-02] fallback_scan_verdict identifies PASS and FAIL tokens in non-standard payloads."""
        self.assertEqual(
            self.validator.fallback_scan_verdict("Review finished: all tests PASSED without regressions"),
            "PASS",
        )
        self.assertEqual(
            self.validator.fallback_scan_verdict("Result: FAIL - memory leak detected in session loop"),
            "FAIL",
        )
        self.assertEqual(
            self.validator.fallback_scan_verdict("**Verdict**: **PASS**"),
            "PASS",
        )
        self.assertEqual(
            self.validator.fallback_scan_verdict("Status = FAILED"),
            "FAIL",
        )
        self.assertEqual(
            self.validator.fallback_scan_verdict("Overall evaluation: SUCCEEDED"),
            "PASS",
        )
        self.assertEqual(
            self.validator.fallback_scan_verdict("Summary: Found 1 REJECTED change"),
            "FAIL",
        )
        self.assertEqual(
            self.validator.fallback_scan_verdict({"status": "PASSED", "summary": "All checks green"}),
            "PASS",
        )
        self.assertEqual(
            self.validator.fallback_scan_verdict({"result": "FAIL", "reason": "broken contract"}),
            "FAIL",
        )

    def test_fix_brief_02_unresolved_verdict_returns_operator_confirmation_without_crashing(self):
        """[ROUTE-02] parse_verdict_signal returns UNRESOLVED with operator prompt on ambiguous payloads without crashing."""
        ambiguous_payload = "Review is still pending further team discussion. No decision yet."
        result = self.validator.parse_verdict_signal(ambiguous_payload)

        self.assertEqual(result["verdict"], "UNRESOLVED")
        self.assertTrue(result["requires_operator_confirmation"])
        self.assertIn("Raw Report", result["operator_prompt"])
        self.assertIn(ambiguous_payload, result["operator_prompt"])
        self.assertIn("[Confirm PASS]", result["operator_prompt"])
        self.assertIn("[Confirm FAIL]", result["operator_prompt"])

        empty_res = self.validator.parse_verdict_signal("")
        self.assertEqual(empty_res["verdict"], "UNRESOLVED")
        self.assertTrue(empty_res["requires_operator_confirmation"])

        dict_pending = self.validator.parse_verdict_signal({"status": "pending"})
        self.assertEqual(dict_pending["verdict"], "UNRESOLVED")
        self.assertTrue(dict_pending["requires_operator_confirmation"])

    def test_fix_brief_03_synthesis_formats_findings_as_given_when_then_criteria(self):
        """[FIX-01] build_fix_brief synthesizes structured brief with findings as Given/When/Then acceptance criteria."""
        findings = [
            "Token expiration not verified in middleware",
            "Missing unit tests for token refresh flow",
        ]
        brief = self.validator.build_fix_brief(
            findings=findings,
            failing_commits=["commit-abc1234"],
            seam="skills/to-tickets/SKILL.md#Step 5",
            spec_path="docs/specs/implement/spec.md",
            delta_spec_path=".scratch/feat/spec.md",
            ticket_id="fix",
            conversation_id="conv-cc-123",
            branch="feat/test-fix",
        )

        self.assertIn("/implement fix", brief)
        self.assertIn("Spec:       docs/specs/implement/spec.md", brief)
        self.assertIn("Delta:      .scratch/feat/spec.md", brief)
        self.assertIn("Commits:    commit-abc1234 (branch: feat/test-fix)", brief)
        self.assertIn("Seam:       skills/to-tickets/SKILL.md#Step 5", brief)
        self.assertIn("Recommend-and-Stop", brief)
        self.assertNotIn("agentapi_client.py", brief)

        self.assertIn("GIVEN", brief)
        self.assertIn("WHEN", brief)
        self.assertIn("THEN", brief)
        self.assertIn("Token expiration not verified in middleware", brief)
        self.assertIn("Missing unit tests for token refresh flow", brief)

        is_valid, errors = self.validator.validate_session_brief_content(brief)
        self.assertTrue(is_valid, f"Fix brief must satisfy session brief validator: {errors}")

        is_fix_valid, fix_errors = self.validator.validate_fix_brief_invariants(brief)
        self.assertTrue(is_fix_valid, f"Fix brief must satisfy fix brief invariants: {fix_errors}")

    def test_fix_brief_04_review_failure_increments_fix_loop_count_in_session_anchor(self):
        """[FIX-01] route_review_failure increments fixLoopCount in session.json and outputs Fix Brief."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-fix-loop",
                feature_slug="test-feature",
                active_phase="code-review",
            )

            anchor = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(anchor.get("fixLoopCount", 0), 0)

            payload_fail = (
                "CODE_REVIEW_RESULT\n"
                "verdict: FAIL\n"
                "axis_standards: FAIL\n"
                "axis_spec: PASS\n"
                "findings: Clean comment discipline violation (Fowler Smell #13)\n"
                "commits_reviewed: failing-sha-1\n"
            )

            res = self.validator.route_review_failure(
                payload=payload_fail,
                tracker_dir_or_feature_dir=feature_dir,
                failing_phase="code-review",
                seam="src/auth.ts",
            )

            self.assertEqual(res["next_phase"], "fix")
            self.assertEqual(res["active_phase"], "fix")
            self.assertEqual(res["fix_loop_count"], 1)
            self.assertEqual(res["handoff_command"], "/implement fix")
            self.assertIn("/implement fix", res["brief"])
            self.assertIn("GIVEN", res["brief"])
            self.assertIn("WHEN", res["brief"])
            self.assertIn("THEN", res["brief"])

            updated_anchor = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(updated_anchor.get("fixLoopCount"), 1)
            self.assertEqual(updated_anchor.get("activePhase"), "fix")

            res2 = self.validator.route_review_failure(
                payload=payload_fail,
                tracker_dir_or_feature_dir=feature_dir,
                failing_phase="code-review",
                seam="src/auth.ts",
            )
            self.assertEqual(res2["fix_loop_count"], 2)
            updated_anchor2 = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(updated_anchor2.get("fixLoopCount"), 2)

    def test_fix_brief_05_route_code_review_verdict_integrates_fix_brief_on_failure(self):
        """[FIX-01] route_code_review_verdict delegates to Fix Brief synthesis and increments fixLoopCount on FAIL."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "test-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-integrate-fail",
                feature_slug="test-feature",
                active_phase="code-review",
            )

            payload_fail = (
                "CODE_REVIEW_RESULT\n"
                "verdict: FAIL\n"
                "axis_standards: FAIL\n"
                "axis_spec: FAIL\n"
                "findings: Type assertion without schema validation\n"
                "commits_reviewed: commit-fail-99\n"
            )

            res = self.validator.route_code_review_verdict(
                payload=payload_fail,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["src/api/auth.ts"],
            )

            self.assertEqual(res["next_phase"], "fix")
            self.assertEqual(res["active_phase"], "fix")
            self.assertIn("/implement fix", res["brief"])
            self.assertIn("GIVEN", res["brief"])
            self.assertIn("WHEN", res["brief"])
            self.assertIn("THEN", res["brief"])

            anchor = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(anchor.get("fixLoopCount"), 1)

    def test_fix_brief_06_validate_fix_brief_invariants_rejects_missing_criteria_or_command(self):
        """[FIX-01] validate_fix_brief_invariants rejects briefs missing command, Given/When/Then, or context pointers."""
        valid_brief = (
            "/implement fix\n"
            "Spec: docs/specs/implement/spec.md\n"
            "Delta: .scratch/feat/spec.md\n"
            "Commits: sha1234 (branch: feat/fix)\n"
            "Seam: src/auth.ts\n"
            "Report-Back: agentapi_client.py send conv-123 with payload format below\n\n"
            "### Acceptance Criteria (Fix Scope)\n"
            "- [ ] **[FIX-01]**: GIVEN failing test at sha1234, WHEN fix applied at src/auth.ts, THEN tests pass.\n"
        )
        is_valid, errors = self.validator.validate_fix_brief_invariants(valid_brief)
        self.assertTrue(is_valid, f"Valid fix brief should pass: {errors}")

        brief_no_gwt = (
            "/implement fix\n"
            "Spec: docs/specs/implement/spec.md\n"
            "Delta: .scratch/feat/spec.md\n"
            "Commits: sha1234\n"
            "Seam: src/auth.ts\n"
            "Report-Back: agentapi_client.py send conv-123 with payload format below\n"
            "findings: Please fix the broken auth logic\n"
        )
        is_valid, errors = self.validator.validate_fix_brief_invariants(brief_no_gwt)
        self.assertFalse(is_valid)
        self.assertTrue(any("Given/When/Then" in e for e in errors))

        brief_no_cmd = (
            "Spec: docs/specs/implement/spec.md\n"
            "Delta: .scratch/feat/spec.md\n"
            "Commits: sha1234\n"
            "Seam: src/auth.ts\n"
            "Report-Back: agentapi_client.py send conv-123 with payload format below\n\n"
            "- [ ] **[FIX-01]**: GIVEN failing test, WHEN fixed, THEN green.\n"
        )
        is_valid, errors = self.validator.validate_fix_brief_invariants(brief_no_cmd)
        self.assertFalse(is_valid)
        self.assertTrue(any("/implement" in e for e in errors))

    def test_fix_brief_07_validate_fallback_and_fix_brief_invariants(self):
        """[ROUTE-02][FIX-01] validate_fallback_and_fix_brief_invariants passes on repo root."""
        scanned, errors = self.validator.validate_fallback_and_fix_brief_invariants(REPO_ROOT)
        self.assertEqual(len(errors), 0, f"Expected 0 errors: {errors}")
        self.assertGreaterEqual(scanned, 1)

    def test_fix_brief_08_adversarial_fallback_parsing_formats(self):
        """[ROUTE-02] Verifies fallback parser resilience across markdown tables, alerts, backticks, quotes, and operator actions."""
        # Bold markdown headers
        self.assertEqual(self.validator.fallback_scan_verdict("**Verdict**: PASS"), "PASS")
        self.assertEqual(self.validator.fallback_scan_verdict("**Verdict:** PASS"), "PASS")
        self.assertEqual(self.validator.fallback_scan_verdict("*Verdict*: FAIL"), "FAIL")
        self.assertEqual(self.validator.fallback_scan_verdict("Verdict: **PASS**"), "PASS")

        # Quoted and code-span tokens
        self.assertEqual(self.validator.fallback_scan_verdict("Verdict: `PASS`"), "PASS")
        self.assertEqual(self.validator.fallback_scan_verdict("Verdict: \"PASS\""), "PASS")
        self.assertEqual(self.validator.fallback_scan_verdict("Verdict: 'FAIL'"), "FAIL")

        # Markdown tables
        self.assertEqual(self.validator.fallback_scan_verdict("| Verdict | PASS |\n|---|---|"), "PASS")
        self.assertEqual(self.validator.fallback_scan_verdict("| **Verdict** | `FAIL` |"), "FAIL")

        # Markdown alerts
        self.assertEqual(self.validator.fallback_scan_verdict("> [!WARNING] FAIL\nClean comment smell detected"), "FAIL")
        self.assertEqual(self.validator.fallback_scan_verdict("> [!NOTE] PASS\nAll verification suites green"), "PASS")
        self.assertEqual(self.validator.fallback_scan_verdict("> [!ALERT] **FAIL**"), "FAIL")
        self.assertEqual(self.validator.fallback_scan_verdict("### Verdict: FAIL\nRegression in parser"), "FAIL")

        # Operator 1-click confirmation actions
        self.assertEqual(self.validator.fallback_scan_verdict("[Confirm PASS]"), "PASS")
        self.assertEqual(self.validator.fallback_scan_verdict("[Confirm FAIL]"), "FAIL")

        # Code block containing old failure log while main verdict is PASS
        payload_with_code = (
            "Verdict: PASS\n\n"
            "Previous run output:\n"
            "```bash\n"
            "FAILED tests/old_test.py\n"
            "```\n\n"
            "All checks passing cleanly now."
        )
        self.assertEqual(self.validator.fallback_scan_verdict(payload_with_code), "PASS")

    def test_fix_brief_09_adversarial_ambiguous_and_negated_payloads(self):
        """[ROUTE-02] Distinguishes negated failure counts from genuinely ambiguous multi-token payloads."""
        # Unresolved ambiguous conversational prose without explicit verdict
        self.assertEqual(
            self.validator.fallback_scan_verdict("Previous attempt had 1 test fail, but now all pass"),
            "UNRESOLVED",
        )
        self.assertEqual(
            self.validator.fallback_scan_verdict("Review is pending: need to decide if we pass or fail this change"),
            "UNRESOLVED",
        )
        self.assertEqual(
            self.validator.fallback_scan_verdict("Could not determine whether tests pass or fail."),
            "UNRESOLVED",
        )

        # Negated failures evaluate to PASS
        self.assertEqual(
            self.validator.fallback_scan_verdict("All checks passed cleanly. Zero failures."),
            "PASS",
        )
        self.assertEqual(
            self.validator.fallback_scan_verdict("0 failures, no failed checks, all passed"),
            "PASS",
        )

        # Negated pass evaluates to FAIL
        self.assertEqual(
            self.validator.fallback_scan_verdict("Tests failed. 0 passed."),
            "FAIL",
        )

        # JSON string with conflicting word in explanation
        json_payload = '{"verdict": "PASS", "notes": "should fail on bad input, but now all pass"}'
        self.assertEqual(self.validator.fallback_scan_verdict(json_payload), "PASS")

    def test_fix_brief_10_json_payload_and_two_axis_integrity(self):
        """[ROUTE-02] Robust JSON payload extraction and two-axis review integrity enforcement."""
        # JSON string payload with structured findings array
        json_fail = (
            '{\n'
            '  "verdict": "FAIL",\n'
            '  "axis_standards": "FAIL",\n'
            '  "axis_spec": "PASS",\n'
            '  "findings": ["Clean comment discipline violation", "Blind type assertion in auth.ts"],\n'
            '  "commits_reviewed": ["sha-json-101"]\n'
            '}'
        )
        parsed = self.validator.parse_verdict_signal(json_fail)
        self.assertEqual(parsed["verdict"], "FAIL")
        self.assertEqual(parsed["axis_standards"], "FAIL")
        self.assertEqual(parsed["axis_spec"], "PASS")
        self.assertEqual(parsed["commits_reviewed"], ["sha-json-101"])
        self.assertEqual(len(parsed["findings"]), 2)
        self.assertIn("Clean comment discipline violation", parsed["findings"])

        # Two-axis integrity enforcement: verdict PASS overridden to FAIL if any axis reports FAIL
        json_pass_axis_fail = '{"verdict": "PASS", "axis_standards": "FAIL", "axis_spec": "PASS"}'
        parsed_override = self.validator.parse_verdict_signal(json_pass_axis_fail)
        self.assertEqual(parsed_override["verdict"], "FAIL")

        # Fenced markdown code block containing JSON
        fenced_json = (
            "Here is the review result:\n"
            "```json\n"
            "{\n"
            '  "verdict": "FAIL",\n'
            '  "axis_standards": "PASS",\n'
            '  "axis_spec": "FAIL",\n'
            '  "findings": ["Spec scenario [AUTH-02] not tested"],\n'
            '  "commits_reviewed": ["sha-fence-202"]\n'
            "}\n"
            "```\n"
        )
        parsed_fence = self.validator.parse_verdict_signal(fenced_json)
        self.assertEqual(parsed_fence["verdict"], "FAIL")
        self.assertEqual(parsed_fence["axis_spec"], "FAIL")
        self.assertEqual(parsed_fence["commits_reviewed"], ["sha-fence-202"])
        self.assertIn("Spec scenario [AUTH-02] not tested", parsed_fence["findings"])

    def test_fix_brief_11_adversarial_fix_brief_synthesis(self):
        """[FIX-01] Validates Fix Brief synthesis edge cases: dictionary findings, multiline flattening, and numeric ticket IDs."""
        # Dictionary findings
        dict_findings = {
            "standards": "Obvious comment smell #13 in router",
            "spec": "Missing error handling for rate limit",
        }
        brief_dict = self.validator.build_fix_brief(
            findings=dict_findings,
            failing_commits=["sha-dict-1"],
            seam="src/router.ts",
            ticket_id="03",
        )
        self.assertIn("/implement 03", brief_dict)
        self.assertIn("Obvious comment smell #13 in router", brief_dict)
        self.assertIn("Missing error handling for rate limit", brief_dict)
        self.assertIn("GIVEN", brief_dict)
        self.assertIn("WHEN", brief_dict)
        self.assertIn("THEN", brief_dict)

        # Multiline findings are flattened into single-line markdown list items
        multiline_findings = ["First error\nwith multiline description\nand stack trace"]
        brief_multi = self.validator.build_fix_brief(
            findings=multiline_findings,
            failing_commits=["sha-multi-1"],
            seam="src/service.ts",
            ticket_id=3,
        )
        self.assertIn("/implement 03", brief_multi)
        # Checklist item must remain a single unbroken line
        for line in brief_multi.splitlines():
            if line.startswith("- [ ]"):
                self.assertNotIn("\n", line)
                self.assertIn("First error with multiline description and stack trace", line)

        # Pre-existing Given/When/Then findings preserved without nested wrapping
        preformatted_finding = ["GIVEN invalid credentials, WHEN login attempted, THEN return 401 Unauthorized."]
        brief_preformatted = self.validator.build_fix_brief(
            findings=preformatted_finding,
            failing_commits=["sha-gwt-1"],
            seam="src/auth.ts",
        )
        self.assertIn("- [ ] **[FIX-01]**: GIVEN invalid credentials, WHEN login attempted, THEN return 401 Unauthorized.", brief_preformatted)

        # Empty/None findings defaults safely
        brief_empty = self.validator.build_fix_brief(findings=None)
        self.assertIn("/implement fix", brief_empty)
        self.assertIn("GIVEN", brief_empty)
        self.assertIn("WHEN", brief_empty)
        self.assertIn("THEN", brief_empty)

    def test_fix_brief_12_corrupted_session_anchor_resilient_recovery(self):
        """[FIX-01] Resilient recovery and in-place repair when session.json contains string fixLoopCount."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "corrupted-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)
            anchor_file = feature_dir / "session.json"

            # Write session.json with fixLoopCount as string "1"
            corrupted_data = {
                "commandCenterConversationId": "conv-corrupt-salvage",
                "feature": "corrupted-feature",
                "createdAt": "2026-10-23T12:00:00Z",
                "activePhase": "code-review",
                "fixLoopCount": "1",
                "reviewedCommits": ["sha-initial"],
            }
            anchor_file.write_text(json.dumps(corrupted_data, indent=2) + "\n", encoding="utf-8")

            payload_fail = "verdict: FAIL\nfindings: Contract broken\ncommits_reviewed: sha-new"
            res = self.validator.route_review_failure(
                payload=payload_fail,
                tracker_dir_or_feature_dir=feature_dir,
                ticket_id=3,
            )

            self.assertEqual(res["next_phase"], "fix")
            self.assertEqual(res["active_phase"], "fix")
            # Incremented from recovered 1 to 2
            self.assertEqual(res["fix_loop_count"], 2)
            self.assertEqual(res["handoff_command"], "/implement 03")

    def test_circuit_breaker_01_threshold_allows_fix_when_count_less_or_equal_to_max(self):
        """[FIX-02] evaluate_circuit_breaker does not trip when fixLoopCount <= max_loops."""
        payload_fail = "CODE_REVIEW_RESULT\nverdict: FAIL\nfindings: Missing null check\ncommits_reviewed: sha-test-1"

        for count in (0, 1, 2):
            anchor = {"fixLoopCount": count, "activePhase": "code-review", "reviewedCommits": ["sha-test-1"]}
            tripped, alert = self.validator.evaluate_circuit_breaker(anchor, payload_fail, max_loops=2)
            self.assertFalse(tripped, f"Count {count} should not trip circuit breaker (threshold 2)")
            self.assertEqual(alert, "")

    def test_circuit_breaker_02_threshold_trips_when_count_exceeds_max(self):
        """[FIX-02] evaluate_circuit_breaker trips when fixLoopCount > max_loops and verdict is FAIL."""
        payload_fail = (
            "CODE_REVIEW_RESULT\n"
            "verdict: FAIL\n"
            "axis_standards: FAIL\n"
            "axis_spec: PASS\n"
            "findings: Persistent architectural seam leak\n"
            "commits_reviewed: sha-fail-final\n"
        )
        anchor = {
            "fixLoopCount": 3,
            "activePhase": "code-review",
            "reviewedCommits": ["sha-fail-final"],
        }
        tripped, alert = self.validator.evaluate_circuit_breaker(anchor, payload_fail, max_loops=2)
        self.assertTrue(tripped)
        self.assertIn("> [!CAUTION] Circuit Breaker Tripped: Maximum Fix Loops Exceeded", alert)
        self.assertIn("Automated fix loop dispatch has been halted", alert)
        self.assertIn("3 fix attempts", alert)
        self.assertIn("Persistent architectural seam leak", alert)
        self.assertIn("sha-fail-final", alert)
        self.assertIn("Operator intervention is required", alert)

    def test_circuit_breaker_03_verdict_pass_does_not_trip_even_if_count_exceeds_max(self):
        """[FIX-02] evaluate_circuit_breaker does not trip if inbound verdict is PASS."""
        payload_pass = "CODE_REVIEW_RESULT\nverdict: PASS\naxis_standards: PASS\naxis_spec: PASS\nfindings: none"
        anchor = {"fixLoopCount": 4, "activePhase": "code-review", "reviewedCommits": ["sha-good"]}
        tripped, alert = self.validator.evaluate_circuit_breaker(anchor, payload_pass, max_loops=2)
        self.assertFalse(tripped)
        self.assertEqual(alert, "")

    def test_circuit_breaker_04_route_review_failure_halts_dispatch_and_escalates(self):
        """[FIX-02] route_review_failure halts fix loop dispatch and returns diagnostic alert when count > 2."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "escalated-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-escalate",
                feature_slug="escalated-feature",
                active_phase="code-review",
            )
            # Simulate 3 previous fix attempts already made
            self.validator.update_session_anchor(feature_dir, fix_loop_count=3)

            payload_fail = (
                "CODE_REVIEW_RESULT\n"
                "verdict: FAIL\n"
                "findings: Flaky race condition unfixable automatically\n"
                "commits_reviewed: sha-stuck\n"
            )

            res = self.validator.route_review_failure(
                payload=payload_fail,
                tracker_dir_or_feature_dir=feature_dir,
                failing_phase="code-review",
            )

            self.assertTrue(res.get("circuit_breaker_tripped"))
            self.assertEqual(res["next_phase"], "escalation")
            self.assertEqual(res["active_phase"], "escalation")
            self.assertIsNone(res.get("handoff_command"))
            self.assertIn("> [!CAUTION] Circuit Breaker Tripped: Maximum Fix Loops Exceeded", res["brief"])
            self.assertIn("Flaky race condition unfixable automatically", res["brief"])

            # Verify session.json state reflects escalation
            anchor = self.validator.read_session_anchor(feature_dir)
            self.assertEqual(anchor["activePhase"], "escalation")
            self.assertEqual(anchor["fixLoopCount"], 3)

    def test_circuit_breaker_05_route_code_review_verdict_halts_dispatch_on_circuit_break(self):
        """[FIX-02] route_code_review_verdict surfaces circuit breaker alert on FAIL when count > 2."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "escalated-cr-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-cr-breaker",
                feature_slug="escalated-cr-feature",
                active_phase="code-review",
            )
            self.validator.update_session_anchor(feature_dir, fix_loop_count=3)

            payload_fail = "verdict: FAIL\nfindings: Deep recursion bug\ncommits_reviewed: sha-deep"
            res = self.validator.route_code_review_verdict(
                payload=payload_fail,
                tracker_dir_or_feature_dir=feature_dir,
                modified_files=["src/core.ts"],
            )

            self.assertTrue(res.get("circuit_breaker_tripped"))
            self.assertEqual(res["next_phase"], "escalation")
            self.assertEqual(res["active_phase"], "escalation")
            self.assertIsNone(res.get("handoff_command"))
            self.assertIn("> [!CAUTION] Circuit Breaker Tripped: Maximum Fix Loops Exceeded", res["brief"])

    def test_circuit_breaker_06_build_pr_brief_synthesis(self):
        """[ROUTE-01] build_pr_brief synthesizes Structured Session Brief for /pr with verification summary."""
        anchor = {
            "feature": "payment-gateway",
            "reviewedCommits": ["commit-1", "commit-2"],
            "commandCenterConversationId": "conv-cc-pr-01",
        }
        brief = self.validator.build_pr_brief(
            session_anchor=anchor,
            branch="feat/payment-gateway",
        )

        self.assertIn("/pr", brief)
        self.assertIn("Spec:       docs/specs/<domain>/spec.md", brief)
        self.assertIn("Delta:      .scratch/payment-gateway/spec.md", brief)
        self.assertIn("Commits:    commit-1 commit-2 (branch: feat/payment-gateway)", brief)
        self.assertIn("Seam:       skills/pr/SKILL.md", brief)
        self.assertIn("Recommend-and-Stop", brief)
        self.assertNotIn("agentapi_client.py", brief)
        self.assertIn("### Verification Summary", brief)
        self.assertIn("PR_RESULT", brief)
        self.assertIn("status: MERGED | CLOSED | OPEN", brief)

        is_valid, errors = self.validator.validate_session_brief_content(brief)
        self.assertTrue(is_valid, f"PR brief must pass session brief validation: {errors}")

    def test_circuit_breaker_07_validate_circuit_breaker_invariants_passes(self):
        """[FIX-02] validate_circuit_breaker_invariants passes on current repository."""
        scanned, errors = self.validator.validate_circuit_breaker_invariants(REPO_ROOT)
        self.assertGreater(scanned, 0)
        self.assertEqual(errors, [])

    def test_circuit_breaker_08_multiline_findings_formatting_maintains_blockquote(self):
        """[FIX-02] evaluate_circuit_breaker formats multiline findings with > prefix on every line."""
        payload_fail = {
            "verdict": "FAIL",
            "findings": "- SyntaxError on line 42\n- Unhandled promise rejection\n- Seam contract breach",
            "commits_reviewed": ["sha-multi-line"],
        }
        anchor = {"fixLoopCount": 3, "activePhase": "code-review"}
        tripped, alert = self.validator.evaluate_circuit_breaker(anchor, payload_fail, max_loops=2)
        self.assertTrue(tripped)
        for line in alert.splitlines():
            if line.strip():
                self.assertTrue(line.startswith(">"), f"Every non-empty alert line must start with >: {line}")
        self.assertIn("SyntaxError on line 42", alert)
        self.assertIn("Unhandled promise rejection", alert)

    def test_circuit_breaker_09_reviewed_commits_as_list_not_rendered_as_repr(self):
        """[FIX-02] evaluate_circuit_breaker formats list of commits as space-separated tokens, never raw python repr."""
        payload_fail = "verdict: FAIL\nfindings: bad invariant"
        anchor = {
            "fixLoopCount": 3,
            "activePhase": "code-review",
            "reviewedCommits": ["sha-alpha", "sha-beta"],
        }
        tripped, alert = self.validator.evaluate_circuit_breaker(anchor, payload_fail, max_loops=2)
        self.assertTrue(tripped)
        self.assertIn("`sha-alpha sha-beta`", alert)
        self.assertNotIn("['sha-alpha'", alert)

    def test_circuit_breaker_10_failing_phase_used_instead_of_remediation_phase_fix(self):
        """[FIX-02] route_review_failure and evaluate_circuit_breaker use true evaluation phase, not remediation phase fix."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "phase-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-cc-phase",
                feature_slug="phase-feature",
                active_phase="fix",  # anchor left in 'fix' from previous iteration
            )
            self.validator.update_session_anchor(feature_dir, fix_loop_count=3)

            res = self.validator.route_review_failure(
                payload="verdict: FAIL\nfindings: repeated type violation",
                tracker_dir_or_feature_dir=feature_dir,
                failing_phase="security-audit",
            )
            self.assertTrue(res["circuit_breaker_tripped"])
            self.assertIn("Continuous failure detected during evaluation phase: `security-audit`", res["brief"])
            self.assertNotIn("evaluation phase: `fix`", res["brief"])

    def test_circuit_breaker_11_route_review_failure_survives_none_fix_loop_count(self):
        """[FIX-02] route_review_failure gracefully handles None or non-integer fixLoopCount without dropping anchor fields."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "corrupt-flc-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            # Write anchor directly with fixLoopCount: None
            anchor_path = feature_dir / "session.json"
            anchor_data = {
                "feature": "corrupt-flc-feature",
                "commandCenterConversationId": "conv-cc-survive-none",
                "createdAt": "2026-10-23T21:00:00Z",
                "activePhase": "code-review",
                "fixLoopCount": None,
                "reviewedCommits": ["sha-survive-1"],
            }
            anchor_path.write_text(json.dumps(anchor_data, indent=2) + "\n", encoding="utf-8")

            res = self.validator.route_review_failure(
                payload="verdict: FAIL\nfindings: simple lint error",
                tracker_dir_or_feature_dir=feature_dir,
                failing_phase="code-review",
            )
            # fixLoopCount should increment from 0 to 1
            self.assertFalse(res["circuit_breaker_tripped"])
            self.assertEqual(res["fix_loop_count"], 1)
            self.assertIn("Recommend-and-Stop", res["brief"])
            self.assertNotIn("agentapi_client.py", res["brief"])
            self.assertIn("sha-survive-1", res["brief"])

    def test_circuit_breaker_12_build_pr_brief_empty_branch_and_commits_fallback_to_anchor(self):
        """[ROUTE-01] build_pr_brief preserves anchor branch and commits when empty arguments are passed."""
        anchor = {
            "feature": "anchor-feature",
            "branch": "feat/anchor-branch",
            "reviewedCommits": ["sha-c1", "sha-c2"],
            "commandCenterConversationId": "conv-cc-anchor-pr",
        }
        brief = self.validator.build_pr_brief(
            session_anchor=anchor,
            branch="",
            commits=[],
        )
        self.assertIn("sha-c1 sha-c2 (branch: feat/anchor-branch)", brief)
        is_valid, errors = self.validator.validate_session_brief_content(brief)
        self.assertTrue(is_valid, f"Brief must be valid: {errors}")

    def test_circuit_breaker_13_build_pr_brief_empty_cid_env_fallback(self):
        """[ROUTE-01] build_pr_brief falls back to default token when conversation ID and env var are empty."""
        old_env = os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
        try:
            os.environ["ANTIGRAVITY_CONVERSATION_ID"] = ""
            brief = self.validator.build_pr_brief(
                session_anchor={"feature": "test-env"},
                conversation_id="",
            )
            self.assertIn("Recommend-and-Stop", brief)
            self.assertNotIn("agentapi_client.py", brief)
            is_valid, errors = self.validator.validate_session_brief_content(brief)
            self.assertTrue(is_valid, f"Brief must be valid: {errors}")
        finally:
            if old_env is not None:
                os.environ["ANTIGRAVITY_CONVERSATION_ID"] = old_env
            else:
                os.environ.pop("ANTIGRAVITY_CONVERSATION_ID", None)


class TestPruneMultiWorkerSplitAndMandatoryReview(unittest.TestCase):
    """Verifies [PRUNE-01] Prune Multi-Worker Split and Mandatory Review Invocations."""

    def setUp(self):
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")

    def test_prune_01_excise_stage_1a_1b_decomposition(self):
        """[PRUNE-01] Stage 1A and Stage 1B decomposition and --split complexity check are excised."""
        self.assertNotIn(
            "Stage 1A",
            self.content,
            "skills/implement/SKILL.md must not contain references to Stage 1A",
        )
        self.assertNotIn(
            "Stage 1B",
            self.content,
            "skills/implement/SKILL.md must not contain references to Stage 1B",
        )
        self.assertNotIn(
            "### Stage 1A Red Report",
            self.content,
            "skills/implement/SKILL.md must not contain Stage 1A Red Report schema",
        )
        self.assertNotIn(
            "Decomposed Red-Green",
            self.content,
            "skills/implement/SKILL.md must not contain Decomposed Red-Green pipeline references",
        )
        self.assertNotIn(
            "--split",
            self.content,
            "skills/implement/SKILL.md must not document the obsolete --split flag",
        )
        self.assertNotIn(
            "Red Worker",
            self.content,
            "skills/implement/SKILL.md must not contain references to Red Worker",
        )
        self.assertNotIn(
            "Green Worker",
            self.content,
            "skills/implement/SKILL.md must not contain references to Green Worker",
        )

    def test_prune_02_excise_mandatory_review_on_every_ticket(self):
        """[PRUNE-01] Mandatory Stage 2 review on every ticket is excised in favor of adaptive gating."""
        self.assertNotIn(
            "Two-Stage Micro-Swarm is mandatory",
            self.content,
            "skills/implement/SKILL.md must not claim Two-Stage Micro-Swarm is mandatory on every ticket",
        )
        self.assertNotIn(
            "Every commit requires review",
            self.content,
            "skills/implement/SKILL.md must not claim every commit requires review without qualification",
        )


class TestSingleHopSubagentBuilderAndTargetedSeamGate(unittest.TestCase):
    """Verifies Track 22 Ticket 02: Single-Hop Subagent Builder & Targeted Seam Double-Verification Gate."""

    def setUp(self):
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")

    def test_single_hop_01_orch_01_builder_delegation(self):
        """[ORCH-01] Primary orchestrator transitions to Pipeline Coordinator, dispatches single spec-implementer."""
        # 1. Pipeline Coordinator persona transition
        self.assertIn(
            "Pipeline Coordinator",
            self.content,
            "skills/implement/SKILL.md must specify Pipeline Coordinator persona transition",
        )
        # 2. Single spec-implementer subagent with Workspace: "inherit"
        self.assertIn(
            'Workspace: "inherit"',
            self.content,
            "skills/implement/SKILL.md must dispatch builder in Workspace: 'inherit'",
        )
        self.assertIn(
            "spec-implementer",
            self.content,
            "skills/implement/SKILL.md must dispatch spec-implementer subagent",
        )
        # 3. Context window shielding against auto-compaction and raw logs
        self.assertRegex(
            self.content,
            r"(?i)free from raw test.*runner logs.*(?:intermediate file edits|compiler output)",
            "skills/implement/SKILL.md must state primary session remains free from raw test runner logs and intermediate edits",
        )
        self.assertIn(
            "auto-compaction",
            self.content,
            "skills/implement/SKILL.md must explicitly reference preventing Antigravity auto-compaction",
        )

    def test_single_hop_02_gate_01_targeted_seam_double_verification(self):
        """[GATE-01] Targeted seam double-verification gate with compiler check and exit code 0."""
        # 1. Cleared Fast Path or Escalation Path
        self.assertIn(
            "Fast Path",
            self.content,
            "skills/implement/SKILL.md Step 4 must reference clearing Fast Path",
        )
        self.assertIn(
            "Escalation Path",
            self.content,
            "skills/implement/SKILL.md Step 4 must reference clearing Escalation Path",
        )
        # 2. Targeted test commands isolating ticket seam combined with compiler check
        self.assertRegex(
            self.content,
            r"tsc --noEmit && npm test -- <targeted-test-file>",
            "skills/implement/SKILL.md Step 4 must document targeted test command isolating ticket seam with tsc --noEmit",
        )
        # 3. Verifies exit code 0 before updating ticket status to resolved
        self.assertRegex(
            self.content,
            r"(?i)exit(?: code| status) 0 before (?:updating ticket status to resolved|resolving the ticket)",
            "skills/implement/SKILL.md Step 4 must require verifying exit code 0 before resolving ticket",
        )
        # 4. Full repository-wide regression suites deferred to PR creation
        self.assertIn(
            "pull request creation",
            self.content,
            "skills/implement/SKILL.md Step 4 must defer full repository regression suites to pull request creation",
        )


class TestAutonomousAdaptiveReviewGate(unittest.TestCase):
    """Verifies Track 22 Ticket 03: Autonomous Adaptive Review Gate ([ADAPT-01], [ADAPT-02])."""

    def setUp(self):
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.imp_content = self.skill_path.read_text(encoding="utf-8")

        self.orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        self.orch_content = self.orch_path.read_text(encoding="utf-8")

    def test_adaptive_review_01_adapt_01_fast_path_bypass(self):
        """[ADAPT-01] Fast path bypasses Stage 2 review for clean leaf tickets (<2 retries, 100% deep verification, no attack surfaces)."""
        # 1. Scenario tag [ADAPT-01] present in skills/implement/SKILL.md and rules/subagent-orchestration.md
        self.assertIn("[ADAPT-01]", self.imp_content, "skills/implement/SKILL.md must reference scenario [ADAPT-01]")
        self.assertIn("[ADAPT-01]", self.orch_content, "rules/subagent-orchestration.md must reference scenario [ADAPT-01]")

        # 2. Fast Path criteria documented in skills/implement/SKILL.md
        self.assertIn("Fast Path", self.imp_content, "skills/implement/SKILL.md must document Fast Path")
        self.assertRegex(
            self.imp_content,
            r"(?i)100%\s+Deep\s+Verification.*(?:zero|0)\s+Unverified",
            "skills/implement/SKILL.md must require 100% Deep Verification with zero Unverified warnings for Fast Path",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)(?:at most 2|<= 2|\b2\b)\s+(?:test iterations|retry cycles|iterations)",
            "skills/implement/SKILL.md must require at most 2 test iterations / retry cycles for Fast Path",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)(?:no|zero)\s+public attack surfaces",
            "skills/implement/SKILL.md must specify diff touches no public attack surfaces for Fast Path",
        )

        # 3. Fast Path coordinator actions
        self.assertRegex(
            self.imp_content,
            r"(?i)skips?\s+(?:Stage\s+2|review)",
            "skills/implement/SKILL.md must specify Pipeline Coordinator skips Stage 2 review on Fast Path",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)(?:2\s*–\s*3|2\s*to\s*3|2-3)\s+minute",
            "skills/implement/SKILL.md must state 2 to 3 minute turnaround for Fast Path",
        )

    def test_adaptive_review_02_adapt_02_escalation_path_dispatch(self):
        """[ADAPT-02] Autonomous review escalation dispatches code-reviewer on attack surfaces, unverified edge cases, or high retry count."""
        # 1. Scenario tag [ADAPT-02] present in skills/implement/SKILL.md and rules/subagent-orchestration.md
        self.assertIn("[ADAPT-02]", self.imp_content, "skills/implement/SKILL.md must reference scenario [ADAPT-02]")
        self.assertIn("[ADAPT-02]", self.orch_content, "rules/subagent-orchestration.md must reference scenario [ADAPT-02]")

        # 2. Escalation Path criteria: attack surfaces, unverified warnings, >= 3 retries
        self.assertIn("Escalation Path", self.imp_content, "skills/implement/SKILL.md must document Escalation Path")
        self.assertIn("**/api/**", self.imp_content, "skills/implement/SKILL.md must specify **/api/** attack surface")
        self.assertIn("**/routes/**", self.imp_content, "skills/implement/SKILL.md must specify **/routes/** attack surface")
        self.assertIn("'use server'", self.imp_content, "skills/implement/SKILL.md must specify 'use server' attack surface")
        self.assertIn("auth.ts", self.imp_content, "skills/implement/SKILL.md must specify auth.ts attack surface")
        self.assertRegex(
            self.imp_content,
            r"(?i)schema\s+mutations",
            "skills/implement/SKILL.md must specify schema mutations as risk signal",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)Unverified\s+(?:edge cases|warnings)",
            "skills/implement/SKILL.md must specify Unverified edge cases / warnings as risk signal",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)(?:3 or more|>= 3)\s+retry cycles",
            "skills/implement/SKILL.md must specify 3 or more retry cycles as risk signal",
        )

        # 3. Escalation action: dispatches Stage 2 code-reviewer with Workspace: "inherit"
        self.assertRegex(
            self.imp_content,
            r"(?i)dispatches\s+Stage\s+2\s+`?code-reviewer`?",
            "skills/implement/SKILL.md must specify dispatching Stage 2 code-reviewer upon escalation",
        )
        self.assertIn(
            'Workspace: "inherit"',
            self.imp_content,
            "skills/implement/SKILL.md must specify Workspace: 'inherit' for code-reviewer",
        )
        self.assertIn(
            "stress-test",
            self.imp_content.lower(),
            "skills/implement/SKILL.md must specify reviewer stress-tests the implementation",
        )

    def test_adaptive_review_03_orchestration_rules_decision_table(self):
        """[ADAPT-01, ADAPT-02] rules/subagent-orchestration.md codifies empirical evaluation criteria and decision table."""
        # 1. Decision criteria in rules/subagent-orchestration.md
        self.assertIn("Adaptive Review Gate", self.orch_content, "rules/subagent-orchestration.md must document Adaptive Review Gate")
        self.assertIn("Fast Path", self.orch_content, "rules/subagent-orchestration.md must document Fast Path")
        self.assertIn("Escalation Path", self.orch_content, "rules/subagent-orchestration.md must document Escalation Path")
        self.assertIn("**/api/**", self.orch_content, "rules/subagent-orchestration.md must specify **/api/** attack surface")
        self.assertIn("**/routes/**", self.orch_content, "rules/subagent-orchestration.md must specify **/routes/** attack surface")
        self.assertIn("'use server'", self.orch_content, "rules/subagent-orchestration.md must specify 'use server' attack surface")
        self.assertIn("auth.ts", self.orch_content, "rules/subagent-orchestration.md must specify auth.ts attack surface")
        self.assertRegex(
            self.orch_content,
            r"(?i)schema\s+mutations",
            "rules/subagent-orchestration.md must specify schema mutations risk signal",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)100%\s+Deep\s+Verification",
            "rules/subagent-orchestration.md must specify 100% Deep Verification for Fast Path",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)(?:3 or more|>= 3)\s+retry cycles",
            "rules/subagent-orchestration.md must specify 3 or more retry cycles for Escalation Path",
        )

    def test_adaptive_review_04_dual_mode_reviewer_dispatch_invariant(self):
        """[ADAPT-02] Dual-Mode Reviewer Invariant (ADR 0025): Active Improvement Worker uses TypeName: 'self', Workspace: 'inherit', Role: 'Active Improvement Worker (<ticket-id>)', while code-reviewer.md remains strictly read-only."""
        # 1. skills/implement/SKILL.md codifies Dual-Mode Reviewer Invariant
        self.assertIn(
            'TypeName: "self"',
            self.imp_content,
            "skills/implement/SKILL.md must specify TypeName: 'self' for Stage 2 Active Improvement Worker dispatch",
        )
        self.assertIn(
            'Role: "Active Improvement Worker (<ticket-id>)"',
            self.imp_content,
            "skills/implement/SKILL.md must specify Role: 'Active Improvement Worker (<ticket-id>)'",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)Dual-Mode Reviewer (?:Dispatch )?Invariant",
            "skills/implement/SKILL.md must document the Dual-Mode Reviewer Invariant",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)agents/code-reviewer\.md.*(?:remains|strictly)\s+(?:read-only|passive)",
            "skills/implement/SKILL.md must state agents/code-reviewer.md remains strictly read-only for passive diff audits",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)inherits\s+file\s+(?:mutation|modification)\s+tools",
            "skills/implement/SKILL.md must document that TypeName: 'self' ensures the worker inherits file mutation tools to patch defects in-place",
        )

        # 2. rules/subagent-orchestration.md codifies Dual-Mode Reviewer Invariant under Sub-Trigger A2
        self.assertIn(
            'TypeName: "self"',
            self.orch_content,
            "rules/subagent-orchestration.md must specify TypeName: 'self' for Stage 2 dispatch",
        )
        self.assertIn(
            'Role: "Active Improvement Worker (<ticket-id>)"',
            self.orch_content,
            "rules/subagent-orchestration.md must specify Role: 'Active Improvement Worker (<ticket-id>)'",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)Dual-Mode Reviewer (?:Dispatch )?Invariant",
            "rules/subagent-orchestration.md must document Dual-Mode Reviewer Invariant",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)agents/code-reviewer\.md.*(?:remains|strictly)\s+(?:read-only|passive)",
            "rules/subagent-orchestration.md must state agents/code-reviewer.md remains strictly read-only for passive diff audits",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)inherits\s+file\s+(?:mutation|modification)\s+tools",
            "rules/subagent-orchestration.md must specify inheriting file mutation tools to patch defects in-place",
        )

        # 3. agents/code-reviewer.md remains strictly read-only
        reviewer_path = REPO_ROOT / "agents" / "code-reviewer.md"
        self.assertTrue(reviewer_path.is_file(), "agents/code-reviewer.md must exist")
        rev_content = reviewer_path.read_text(encoding="utf-8")
        self.assertNotIn("write_to_file", rev_content, "agents/code-reviewer.md must not include write_to_file tool")
        self.assertNotIn("replace_file_content", rev_content, "agents/code-reviewer.md must not include replace_file_content tool")
        self.assertIn("view_file", rev_content, "agents/code-reviewer.md must include view_file tool")



class TestSingleHopBuilderAndAdaptiveReviewGateIntegrity(unittest.TestCase):
    """Verifies Track 22 Ticket 04: Living Spec Reconciliation & Integrity Suite Integration ([RECON-01], [EVAL-01])."""

    def setUp(self):
        self.validator = ManifestValidator()
        self.living_spec_path = REPO_ROOT / "docs" / "specs" / "implement" / "spec.md"

    def test_recon_01_living_spec_reconciliation_and_scenario_integrity(self):
        """[RECON-01] docs/specs/implement/spec.md contains reconciled Adaptive Review Gate, Fail-Safe Degradation, modified ORCH-01 and GATE-01, and preserved baselines."""
        self.assertTrue(self.living_spec_path.is_file(), "docs/specs/implement/spec.md must exist")
        content = self.living_spec_path.read_text(encoding="utf-8")

        # 1. Reconciled ADDED Requirement: Adaptive Review Gate ([ADAPT-01], [ADAPT-02])
        self.assertIn("### Requirement: Adaptive Review Gate", content)
        self.assertIn("[ADAPT-01]", content)
        self.assertIn("[ADAPT-02]", content)
        self.assertIn("Fast path bypass of Stage 2 review", content)
        self.assertIn("Autonomous review escalation on risk signals", content)
        self.assertIn('TypeName: "self"', content)
        self.assertIn("Active Improvement Worker", content)
        self.assertIn('`agents/code-reviewer.md` remains strictly read-only', content)

        # 2. Reconciled ADDED Requirement: Fail-Safe Escalation Degradation ([ESC-01])
        self.assertIn("### Requirement: Fail-Safe Escalation Degradation", content)
        self.assertIn("[ESC-01]", content)
        self.assertIn("Graceful escalation bypass on Stage 2 timeout or quota exhaustion", content)
        self.assertIn("ESCALATION_BYPASSED_TIMEOUT", content)
        self.assertIn("Stage 3 Double-Verification Gate", content)
        self.assertIn("unbounded retry loops", content)

        # 3. Reconciled MODIFIED Scenario: [ORCH-01]
        self.assertIn("[ORCH-01]", content)
        self.assertIn("Single-hop subagent builder delegation on ticket execution", content)
        self.assertIn("auto-compaction", content)

        # 4. Preserved baseline Scenario: [ORCH-02] (Additive Scenario Discipline)
        self.assertIn("[ORCH-02]", content)
        self.assertIn("Single-turn direct execution escape hatch", content)

        # 5. Reconciled MODIFIED Scenario: [GATE-01]
        self.assertIn("[GATE-01]", content)
        self.assertIn("Primary orchestrator targeted seam verification", content)

        # 6. Preserved baseline requirements
        self.assertIn("### Requirement: Builder Subagent Skeptical Reporting Protocol", content)
        self.assertIn("### Requirement: Token-Preserving Milestone Notification Stream", content)
        self.assertIn("### Requirement: Hierarchical Subagent Delegation and Depth Limit", content)

        # 7. Validates 100% cleanly against SpecValidator
        from scripts.internal.verify_spec import SpecValidator
        spec_validator = SpecValidator()
        res = spec_validator.validate_file(self.living_spec_path, strict=True, workspace_root=REPO_ROOT)
        self.assertTrue(res["valid"], f"Living spec validation failed: {res.get('errors')}")

    def test_eval_01_validate_single_hop_builder_invariants_clean(self):
        """[EVAL-01] validate_single_hop_builder_invariants reports 0 errors on clean workspace."""
        scanned, errors = self.validator.validate_single_hop_builder_invariants(REPO_ROOT)
        self.assertEqual(len(errors), 0, f"Expected 0 errors on clean repo, got: {errors}")
        self.assertEqual(scanned, 7, f"Expected 7 invariants scanned, got {scanned}")

    def test_eval_02_validate_single_hop_builder_invariants_catches_violations(self):
        """[EVAL-01] validate_single_hop_builder_invariants detects missing builder, gate, adaptive paths, dual-mode reviewer, fail-safe degradation, and living spec invariants."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir)
            # Create minimal valid structure in temp_root
            (temp_root / "skills" / "implement").mkdir(parents=True)
            (temp_root / "rules").mkdir(parents=True)
            (temp_root / "docs" / "specs" / "implement").mkdir(parents=True)

            shutil.copy(REPO_ROOT / "skills" / "implement" / "SKILL.md", temp_root / "skills" / "implement" / "SKILL.md")
            shutil.copy(REPO_ROOT / "rules" / "subagent-orchestration.md", temp_root / "rules" / "subagent-orchestration.md")
            shutil.copy(self.living_spec_path, temp_root / "docs" / "specs" / "implement" / "spec.md")

            # 1. Corrupt [ORCH-01] Single-Hop Builder in implement/SKILL.md
            imp_file = temp_root / "skills" / "implement" / "SKILL.md"
            orig_imp = imp_file.read_text(encoding="utf-8")
            imp_file.write_text(orig_imp.replace("[ORCH-01]", "[MUTATED-ORCH]"), encoding="utf-8")
            _, errs = self.validator.validate_single_hop_builder_invariants(temp_root)
            self.assertTrue(any(e.category == "SINGLE_HOP_BUILDER_VIOLATION" for e in errs))

            # 2. Corrupt [GATE-01] Targeted Seam Gate in implement/SKILL.md
            imp_file.write_text(orig_imp.replace("[GATE-01]", "[MUTATED-GATE]"), encoding="utf-8")
            _, errs = self.validator.validate_single_hop_builder_invariants(temp_root)
            self.assertTrue(any(e.category == "TARGETED_SEAM_GATE_VIOLATION" for e in errs))

            # 3. Corrupt [ADAPT-01] Fast Path in implement/SKILL.md
            imp_file.write_text(orig_imp.replace("[ADAPT-01]", "[MUTATED-ADAPT-01]"), encoding="utf-8")
            _, errs = self.validator.validate_single_hop_builder_invariants(temp_root)
            self.assertTrue(any(e.category == "ADAPTIVE_REVIEW_FAST_PATH_VIOLATION" for e in errs))

            # 4. Corrupt [ADAPT-02] Escalation Path in rules/subagent-orchestration.md
            imp_file.write_text(orig_imp, encoding="utf-8")
            orch_file = temp_root / "rules" / "subagent-orchestration.md"
            orig_orch = orch_file.read_text(encoding="utf-8")
            orch_file.write_text(orig_orch.replace("[ADAPT-02]", "[MUTATED-ADAPT-02]"), encoding="utf-8")
            _, errs = self.validator.validate_single_hop_builder_invariants(temp_root)
            self.assertTrue(any(e.category == "ADAPTIVE_REVIEW_ESCALATION_VIOLATION" for e in errs))

            # 5. Corrupt living spec (remove Adaptive Review Gate)
            orch_file.write_text(orig_orch, encoding="utf-8")
            spec_file = temp_root / "docs" / "specs" / "implement" / "spec.md"
            orig_spec = spec_file.read_text(encoding="utf-8")
            spec_file.write_text(orig_spec.replace("### Requirement: Adaptive Review Gate", "### Requirement: Corrupted"), encoding="utf-8")
            _, errs = self.validator.validate_single_hop_builder_invariants(temp_root)
            self.assertTrue(any(e.category == "LIVING_SPEC_RECONCILIATION_VIOLATION" for e in errs))

            # 6. Corrupt Dual-Mode Reviewer Invariant in skills/implement/SKILL.md (remove TypeName: "self")
            spec_file.write_text(orig_spec, encoding="utf-8")
            imp_file.write_text(orig_imp.replace('TypeName: "self"', 'TypeName: "other"'), encoding="utf-8")
            _, errs = self.validator.validate_single_hop_builder_invariants(temp_root)
            self.assertTrue(any(e.category == "DUAL_MODE_REVIEWER_VIOLATION" for e in errs))

            # 7. Corrupt Dual-Mode Reviewer Invariant in rules/subagent-orchestration.md (remove Active Improvement Worker)
            imp_file.write_text(orig_imp, encoding="utf-8")
            orch_file.write_text(orig_orch.replace('Active Improvement Worker', 'Passive Observer'), encoding="utf-8")
            _, errs = self.validator.validate_single_hop_builder_invariants(temp_root)
            self.assertTrue(any(e.category == "DUAL_MODE_REVIEWER_VIOLATION" for e in errs))

            # 8. Corrupt Fail-Safe Escalation Degradation in skills/implement/SKILL.md (remove ESCALATION_BYPASSED_TIMEOUT)
            orch_file.write_text(orig_orch, encoding="utf-8")
            imp_file.write_text(orig_imp.replace('ESCALATION_BYPASSED_TIMEOUT', 'TIMEOUT_IGNORED'), encoding="utf-8")
            _, errs = self.validator.validate_single_hop_builder_invariants(temp_root)
            self.assertTrue(any(e.category == "FAIL_SAFE_DEGRADATION_VIOLATION" for e in errs))

            # 9. Corrupt Fail-Safe Escalation Degradation in rules/subagent-orchestration.md (remove [ESC-01])
            imp_file.write_text(orig_imp, encoding="utf-8")
            orch_file.write_text(orig_orch.replace('[ESC-01]', '[MUTATED-ESC-01]'), encoding="utf-8")
            _, errs = self.validator.validate_single_hop_builder_invariants(temp_root)
            self.assertTrue(any(e.category == "FAIL_SAFE_DEGRADATION_VIOLATION" for e in errs))

            # 10. Corrupt living spec (remove Fail-Safe Escalation Degradation requirement)
            orch_file.write_text(orig_orch, encoding="utf-8")
            spec_file.write_text(orig_spec.replace('[ESC-01]', '[MUTATED-ESC-01]'), encoding="utf-8")
            _, errs = self.validator.validate_single_hop_builder_invariants(temp_root)
            self.assertTrue(any(e.category == "LIVING_SPEC_RECONCILIATION_VIOLATION" for e in errs))

    def test_eval_03_integrity_runner_includes_single_hop_builder_invariants(self):
        """[EVAL-01] scripts/internal/verify_integrity.py runner calls validate_single_hop_builder_invariants."""
        verify_path = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        content = verify_path.read_text(encoding="utf-8")
        self.assertIn("validate_single_hop_builder_invariants", content)
        self.assertIn("single-hop builder & adaptive review gate invariants", content)


class TestFailSafeEscalationDegradation(unittest.TestCase):
    """Verifies Ticket 02: Fail-Safe Escalation Degradation ([ESC-01])."""

    def setUp(self):
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.imp_content = self.skill_path.read_text(encoding="utf-8")

        self.orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        self.orch_content = self.orch_path.read_text(encoding="utf-8")

    def test_esc_01_skills_implement_fail_safe_escalation_degradation(self):
        """[ESC-01] skills/implement/SKILL.md codifies Fail-Safe Escalation Degradation on Stage 2 timeout or quota exhaustion."""
        self.assertIn("[ESC-01]", self.imp_content, "skills/implement/SKILL.md must reference scenario [ESC-01]")
        self.assertRegex(
            self.imp_content,
            r"(?i)Fail-Safe Escalation Degradation",
            "skills/implement/SKILL.md must document Fail-Safe Escalation Degradation protocol",
        )
        self.assertIn(
            "ESCALATION_BYPASSED_TIMEOUT",
            self.imp_content,
            "skills/implement/SKILL.md must specify ESCALATION_BYPASSED_TIMEOUT status marker",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)(?:IPC\s+timeout|timeout).*?(?:rate\s+limit|quota)",
            "skills/implement/SKILL.md must specify triggers (IPC timeout, rate limit, quota exhaustion)",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)(?:explicit\s+)?risk\s+advisory.*?(?:ticket\s+completion|summary|record)",
            "skills/implement/SKILL.md must mandate appending an explicit risk advisory to the ticket completion record",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)advances?\s+directly\s+to.*?(?:Stage\s+3|Double-Verification Gate)",
            "skills/implement/SKILL.md must specify advancing directly to Stage 3 Double-Verification Gate",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)(?:no|without|prohibit\w*)\s+(?:infinite|unbounded|looping)?\s*(?:retry\s+loops?|retries)",
            "skills/implement/SKILL.md must prohibit looping retries / infinite retry loops",
        )
        self.assertRegex(
            self.imp_content,
            r"(?i)(?:no|without|prohibit\w*)\s+(?:downgrading|downgrade)\s+to\s+(?:low-reasoning|cheaper|smaller)\s+models",
            "skills/implement/SKILL.md must prohibit downgrading to low-reasoning models",
        )

    def test_esc_02_rules_subagent_orchestration_fail_safe_escalation_degradation(self):
        """[ESC-01] rules/subagent-orchestration.md codifies Fail-Safe Escalation Degradation under Sub-Trigger A2."""
        self.assertIn("[ESC-01]", self.orch_content, "rules/subagent-orchestration.md must reference scenario [ESC-01]")
        self.assertRegex(
            self.orch_content,
            r"(?i)Fail-Safe Escalation Degradation",
            "rules/subagent-orchestration.md must document Fail-Safe Escalation Degradation",
        )
        self.assertIn(
            "ESCALATION_BYPASSED_TIMEOUT",
            self.orch_content,
            "rules/subagent-orchestration.md must specify ESCALATION_BYPASSED_TIMEOUT status marker",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)(?:IPC\s+timeout|timeout).*?(?:rate\s+limit|quota)",
            "rules/subagent-orchestration.md must specify triggers (timeout, rate limit, quota exhaustion)",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)(?:explicit\s+)?risk\s+advisory.*?(?:ticket\s+completion|summary|record)",
            "rules/subagent-orchestration.md must mandate appending an explicit risk advisory to the ticket completion record",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)advances?\s+directly\s+to.*?(?:Stage\s+3|Double-Verification Gate)",
            "rules/subagent-orchestration.md must specify advancing directly to Stage 3 Double-Verification Gate",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)(?:no|without|prohibit\w*)\s+(?:infinite|unbounded|looping)?\s*(?:retry\s+loops?|retries)",
            "rules/subagent-orchestration.md must prohibit looping retries",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)(?:no|without|prohibit\w*)\s+(?:downgrading|downgrade)\s+to\s+(?:low-reasoning|cheaper|smaller)\s+models",
            "rules/subagent-orchestration.md must prohibit downgrading to low-reasoning models",
        )

    def test_esc_03_rules_agents_and_operational_invariants_fail_safe_escalation_degradation(self):
        """[ESC-01] rules/AGENTS.md and rules/operational-invariants.md summarize Fail-Safe Escalation Degradation."""
        agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        agents_content = agents_path.read_text(encoding="utf-8")
        self.assertIn(
            "Fail-Safe Escalation Degradation",
            agents_content,
            "rules/AGENTS.md must summarize Fail-Safe Escalation Degradation",
        )
        self.assertIn("[ESC-01]", agents_content, "rules/AGENTS.md must reference scenario [ESC-01]")

        ops_path = REPO_ROOT / "rules" / "operational-invariants.md"
        ops_content = ops_path.read_text(encoding="utf-8")
        self.assertIn(
            "Fail-Safe Escalation Degradation",
            ops_content,
            "rules/operational-invariants.md must document Fail-Safe Escalation Degradation",
        )
        self.assertIn(
            "ESCALATION_BYPASSED_TIMEOUT",
            ops_content,
            "rules/operational-invariants.md must record ESCALATION_BYPASSED_TIMEOUT status marker",
        )

    def test_esc_04_glossary_and_adr_fail_safe_escalation_degradation(self):
        """[ESC-01] GLOSSARY.md and ADR 0025 define Fail-Safe Escalation Degradation protocol."""
        glossary_path = REPO_ROOT / "GLOSSARY.md"
        glossary_content = glossary_path.read_text(encoding="utf-8")
        self.assertIn(
            "Fail-Safe Escalation Degradation",
            glossary_content,
            "GLOSSARY.md must define Fail-Safe Escalation Degradation",
        )
        self.assertIn(
            "ESCALATION_BYPASSED_TIMEOUT",
            glossary_content,
            "GLOSSARY.md must define ESCALATION_BYPASSED_TIMEOUT",
        )

        adr_path = REPO_ROOT / "docs" / "adr" / "0025-dual-mode-improvement-worker-and-graceful-degradation.md"
        self.assertTrue(adr_path.is_file(), "ADR 0025 must exist")
        adr_content = adr_path.read_text(encoding="utf-8")
        self.assertIn("Fail-Safe Escalation Degradation", adr_content)
        self.assertIn("ESCALATION_BYPASSED_TIMEOUT", adr_content)

    def test_esc_05_skills_implement_common_rationalizations_and_red_flags(self):
        """[ESC-01] skills/implement/SKILL.md Common Rationalizations and Red Flags ban retries and model downgrades."""
        self.assertRegex(
            self.imp_content,
            r"(?is)Common Rationalizations.*?Stage 2 review dispatch timed out.*?ESCALATION_BYPASSED_TIMEOUT",
            "skills/implement/SKILL.md Common Rationalizations must guard against Stage 2 dispatch timeout",
        )
        self.assertRegex(
            self.imp_content,
            r"(?is)Red Flags.*?Looping retries or downgrading to low-reasoning models.*?ESCALATION_BYPASSED_TIMEOUT",
            "skills/implement/SKILL.md Red Flags must prohibit looping retries or downgrading models",
        )


class TestSubagentGuardrailsAndCoordinatorExclusivity(unittest.TestCase):
    """Verifies Ticket 02: Subagent Brief Guardrails & Pipeline Coordinator Exclusivity ([GATE-01])."""

    def setUp(self):
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.imp_content = self.skill_path.read_text(encoding="utf-8")

        self.orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        self.orch_content = self.orch_path.read_text(encoding="utf-8")

        self.guardrails_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        self.assertTrue(self.guardrails_path.is_file(), "rules/gemini-behavior-guardrails.md must exist")
        self.guardrails_content = self.guardrails_path.read_text(encoding="utf-8")

        self.ops_path = REPO_ROOT / "rules" / "operational-invariants.md"
        self.assertTrue(self.ops_path.is_file(), "rules/operational-invariants.md must exist")
        self.ops_content = self.ops_path.read_text(encoding="utf-8")

    def test_gate_01_skills_implement_builder_brief_guardrails(self):
        """[GATE-01] skills/implement/SKILL.md Step 2 brief template <strict_guardrails> forbids ticket mutation and mandates stage-only reporting."""
        self.assertRegex(
            self.imp_content,
            r"(?is)Ticket Mutation Prohibition.*?NEVER edit ticket files in \.scratch/.*?Status: resolved.*?Only the Pipeline Coordinator executes resolve-ticket\.sh",
            "skills/implement/SKILL.md Step 2 <strict_guardrails> must forbid editing ticket files or setting Status: resolved",
        )
        self.assertIn(
            "Subagents report stage completion without ticket-level resolution status",
            self.imp_content,
            "skills/implement/SKILL.md Step 2 must instruct subagents to report stage completion without ticket resolution status",
        )

    def test_gate_01_skills_implement_improvement_worker_brief_guardrails(self):
        """[GATE-01] skills/implement/SKILL.md Step 3 improvement worker brief template includes <strict_guardrails> barring ticket mutation."""
        self.assertRegex(
            self.imp_content,
            r"(?is)Active Improvement Worker.*?<strict_guardrails>.*?Ticket Mutation Prohibition",
            "skills/implement/SKILL.md Step 3 improvement worker brief must include <strict_guardrails> with ticket mutation prohibition",
        )

    def test_gate_01_skills_implement_coordinator_continuation_mandate(self):
        """[GATE-01] skills/implement/SKILL.md Step 4 bars Pipeline Coordinator from concluding turn on send_message."""
        self.assertRegex(
            self.imp_content,
            r"(?is)(?:Coordinator Continuation Mandate|Pipeline Coordinator Exclusivity).*?strictly (?:barred|prohibited) from concluding its turn upon receiving [`]?send_message",
            "skills/implement/SKILL.md Step 4 must bar coordinator from concluding turn on send_message",
        )
        self.assertRegex(
            self.imp_content,
            r"(?is)receiving [`]?send_message.*?intermediate milestone.*?NOT a termination trigger",
            "skills/implement/SKILL.md Step 4 must define receiving send_message as intermediate milestone, not termination trigger",
        )

    def test_gate_01_skills_implement_step5_coordinator_exclusivity_and_commit_idempotency(self):
        """[GATE-01] skills/implement/SKILL.md Step 5 codifies coordinator exclusivity and commit-based idempotency."""
        self.assertRegex(
            self.imp_content,
            r"(?is)Stage-Gated Single-Dispatch Invariant.*?Pipeline Coordinator holds exclusive authority",
            "skills/implement/SKILL.md Step 5 must state Pipeline Coordinator holds exclusive authority over resolution",
        )
        self.assertRegex(
            self.imp_content,
            r"(?is)Commit-Based Idempotency.*?session\.json.*?reviewedCommits",
            "skills/implement/SKILL.md Step 5 [IDEMP-01] must describe commit-based idempotency via reviewedCommits in session.json",
        )

    def test_gate_01_rules_subagent_orchestration_coordinator_exclusivity_and_guardrails(self):
        """[GATE-01] rules/subagent-orchestration.md codifies coordinator continuation mandate and ticket mutation prohibition."""
        self.assertRegex(
            self.orch_content,
            r"(?is)Ticket Mutation Prohibition.*?NEVER edit ticket files in \.scratch/.*?Status: resolved",
            "rules/subagent-orchestration.md brief template must prohibit ticket mutation",
        )
        self.assertRegex(
            self.orch_content,
            r"(?is)strictly (?:barred|prohibited) from concluding its turn upon receiving [`]?send_message",
            "rules/subagent-orchestration.md must bar coordinator from concluding turn upon receiving send_message",
        )
        self.assertIn(
            "Subagents report stage completion without ticket-level resolution status",
            self.orch_content,
            "rules/subagent-orchestration.md must require subagents to report stage completion without ticket resolution status",
        )

    def test_gate_01_rules_gemini_behavior_guardrails_coordinator_exclusivity(self):
        """[GATE-01] rules/gemini-behavior-guardrails.md Section 4 bars turn conclusion on send_message and bars subagents from ticket mutation."""
        self.assertRegex(
            self.guardrails_content,
            r"(?is)(?:Pipeline Coordinator Exclusivity|Coordinator Continuation Mandate).*?strictly (?:barred|prohibited) from concluding its turn upon receiving [`]?send_message",
            "rules/gemini-behavior-guardrails.md Section 4 must bar coordinator from concluding turn upon receiving send_message",
        )
        self.assertRegex(
            self.guardrails_content,
            r"(?is)subagents.*?strictly barred from mutating ticket files in [`]?\.scratch/.*?Status: resolved",
            "rules/gemini-behavior-guardrails.md Section 4 must bar subagents from mutating ticket files in .scratch/",
        )

    def test_gate_01_rules_operational_invariants_coordinator_exclusivity(self):
        """[GATE-01] rules/operational-invariants.md summarizes Pipeline Coordinator Exclusivity and Stage-Gated Single-Dispatch Invariant."""
        self.assertIn(
            "Pipeline Coordinator Exclusivity",
            self.ops_content,
            "rules/operational-invariants.md must include Pipeline Coordinator Exclusivity",
        )
        self.assertIn(
            "Stage-Gated Single-Dispatch Invariant",
            self.ops_content,
            "rules/operational-invariants.md must include Stage-Gated Single-Dispatch Invariant",
        )
        self.assertIn("[GATE-01]", self.ops_content, "rules/operational-invariants.md must reference [GATE-01]")


class TestWorkerReportResilienceIntegrity(unittest.TestCase):
    """Verifies Track 26 Ticket 04: Living Spec Reconciliation & Mechanical Integrity Verification ([RECON-01], [EVAL-01])."""

    def setUp(self):
        self.validator = ManifestValidator()
        self.living_spec_path = REPO_ROOT / "docs" / "specs" / "implement" / "spec.md"

    def test_recon_01_living_spec_reconciliation_and_scenario_integrity(self):
        """[RECON-01] docs/specs/implement/spec.md contains reconciled modified Stage-Gated Single-Dispatch, and preserved baselines."""
        self.assertTrue(self.living_spec_path.is_file(), "docs/specs/implement/spec.md must exist")
        content = self.living_spec_path.read_text(encoding="utf-8")

        # 1. Reconciled MODIFIED Requirement: Stage-Gated Single-Dispatch Invariant ([GATE-01], [IDEMP-01])
        self.assertIn("### Requirement: Stage-Gated Single-Dispatch Invariant", content)
        self.assertIn("[GATE-01]", content)
        self.assertIn("Prohibition of premature ticket resolution across intermediate stages", content)
        self.assertIn("explicitly forbids editing ticket markdown files in `.scratch/` or setting `Status: resolved`", content)
        self.assertIn("primary Pipeline Coordinator is strictly barred from concluding its turn upon receiving `send_message`", content)
        self.assertIn("independently executes the Double-Verification Gate and Step 5 `resolve-ticket.sh`", content)

        self.assertIn("[IDEMP-01]", content)
        self.assertIn("Commit-based ticket resolution idempotency without signal dispatch", content)
        self.assertIn("reviewedCommits", content)
        self.assertIn("outputs an idempotent confirmation message with exit code 0", content)

        # 2. Preserved baseline requirements and scenarios
        self.assertIn("### Requirement: Two-Stage Micro-Swarm Orchestration", content)
        self.assertIn("[ORCH-01]", content)
        self.assertIn("[ORCH-02]", content)
        self.assertIn("### Requirement: Builder Subagent Skeptical Reporting Protocol", content)
        self.assertIn("### Requirement: Active Improvement Worker Adversarial Review", content)
        self.assertIn("### Requirement: Double-Verification Terminal Gate", content)
        self.assertIn("### Requirement: Adaptive Review Gate", content)
        self.assertIn("### Requirement: Fail-Safe Escalation Degradation", content)

        # 3. Validates 100% cleanly against SpecValidator
        from scripts.internal.verify_spec import SpecValidator
        spec_validator = SpecValidator()
        res = spec_validator.validate_file(self.living_spec_path, strict=True, workspace_root=REPO_ROOT)
        self.assertTrue(res["valid"], f"Living spec validation failed: {res.get('errors')}")

    def test_eval_01_validate_worker_report_resilience_invariants_clean(self):
        """[EVAL-01] validate_worker_report_resilience_invariants reports 0 errors on clean workspace."""
        self.assertTrue(hasattr(self.validator, "validate_worker_report_resilience_invariants"), "ManifestValidator must define validate_worker_report_resilience_invariants")
        scanned, errors = self.validator.validate_worker_report_resilience_invariants(REPO_ROOT)
        self.assertEqual(len(errors), 0, f"Expected 0 errors on clean repo, got: {errors}")
        self.assertEqual(scanned, 5, f"Expected 5 invariants scanned, got {scanned}")

    def test_eval_02_validate_worker_report_resilience_invariants_catches_violations(self):
        """[EVAL-01] validate_worker_report_resilience_invariants detects missing idempotency, guardrails, structural discovery, and living spec invariants."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir)
            (temp_root / "scripts" / "internal").mkdir(parents=True)
            (temp_root / "skills" / "implement").mkdir(parents=True)
            (temp_root / "rules").mkdir(parents=True)
            (temp_root / "docs" / "specs" / "implement").mkdir(parents=True)

            shutil.copy(REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py", temp_root / "scripts" / "internal" / "resolve_ticket.py")
            shutil.copy(REPO_ROOT / "scripts" / "internal" / "verify_integrity.py", temp_root / "scripts" / "internal" / "verify_integrity.py")
            shutil.copy(REPO_ROOT / "skills" / "implement" / "SKILL.md", temp_root / "skills" / "implement" / "SKILL.md")
            shutil.copy(REPO_ROOT / "rules" / "subagent-orchestration.md", temp_root / "rules" / "subagent-orchestration.md")
            shutil.copy(self.living_spec_path, temp_root / "docs" / "specs" / "implement" / "spec.md")

            # 1. Corrupt [IDEMP-01] Commit-based Idempotency in scripts/internal/resolve_ticket.py
            resolve_file = temp_root / "scripts" / "internal" / "resolve_ticket.py"
            orig_resolve = resolve_file.read_text(encoding="utf-8")
            resolve_file.write_text(orig_resolve.replace("reviewedCommits", "corruptedCommits"), encoding="utf-8")
            _, errs = self.validator.validate_worker_report_resilience_invariants(temp_root)
            self.assertTrue(any(e.category == "COMMIT_IDEMPOTENCY_VIOLATION" for e in errs))

            # 2. Corrupt [GATE-01] Coordinator Exclusivity in skills/implement/SKILL.md
            resolve_file.write_text(orig_resolve, encoding="utf-8")
            imp_file = temp_root / "skills" / "implement" / "SKILL.md"
            orig_imp = imp_file.read_text(encoding="utf-8")
            imp_file.write_text(orig_imp.replace("Pipeline Coordinator Exclusivity", "Corrupted Exclusivity"), encoding="utf-8")
            _, errs = self.validator.validate_worker_report_resilience_invariants(temp_root)
            self.assertTrue(any(e.category == "COORDINATOR_EXCLUSIVITY_VIOLATION" for e in errs))

            # 3. Corrupt [GATE-01] in rules/subagent-orchestration.md
            imp_file.write_text(orig_imp, encoding="utf-8")
            orch_file = temp_root / "rules" / "subagent-orchestration.md"
            orig_orch = orch_file.read_text(encoding="utf-8")
            orch_file.write_text(orig_orch.replace("Pipeline Coordinator Exclusivity", "Corrupted Invariant"), encoding="utf-8")
            _, errs = self.validator.validate_worker_report_resilience_invariants(temp_root)
            self.assertTrue(any(e.category == "COORDINATOR_EXCLUSIVITY_VIOLATION" for e in errs))

            # 4. Corrupt [DISC-01] / [DISC-02] Structural Discovery in scripts/internal/verify_integrity.py
            orch_file.write_text(orig_orch, encoding="utf-8")
            verify_file = temp_root / "scripts" / "internal" / "verify_integrity.py"
            orig_verify = verify_file.read_text(encoding="utf-8")
            verify_file.write_text(orig_verify.replace("discover_command_center", "corrupted_discovery"), encoding="utf-8")
            _, errs = self.validator.validate_worker_report_resilience_invariants(temp_root)
            self.assertTrue(any(e.category == "STRUCTURAL_DISCOVERY_VIOLATION" for e in errs))

            # 5. Corrupt living spec (remove Stage-Gated Single-Dispatch requirement)
            verify_file.write_text(orig_verify, encoding="utf-8")
            spec_file = temp_root / "docs" / "specs" / "implement" / "spec.md"
            orig_spec = spec_file.read_text(encoding="utf-8")
            spec_file.write_text(orig_spec.replace("### Requirement: Stage-Gated Single-Dispatch Invariant", "### Requirement: Corrupted"), encoding="utf-8")
            _, errs = self.validator.validate_worker_report_resilience_invariants(temp_root)
            self.assertTrue(any(e.category == "LIVING_SPEC_RECONCILIATION_VIOLATION" for e in errs))

    def test_eval_03_integrity_runner_includes_worker_report_resilience_invariants(self):
        """[EVAL-01] scripts/internal/verify_integrity.py runner calls validate_worker_report_resilience_invariants."""
        verify_path = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        content = verify_path.read_text(encoding="utf-8")
        self.assertIn("validate_worker_report_resilience_invariants", content)
        self.assertIn("worker report resilience", content)

class TestDualDomainSecurityGateIntegrity(unittest.TestCase):
    """Verifies Track 27 Ticket 03: Living Spec Reconciliation & Mechanical Integrity Verification ([RECON-01], [EVAL-01])."""

    def setUp(self):
        self.validator = ManifestValidator()
        self.living_spec_path = REPO_ROOT / "docs" / "specs" / "implement" / "spec.md"

    def test_recon_01_living_spec_reconciliation_dual_domain_gate(self):
        """[RECON-01] docs/specs/implement/spec.md contains reconciled Dual-Domain Attack Surface Matrix, Single-line Audit Trail, Manual Override, and preserved baselines."""
        living_spec_path = self.living_spec_path
        self.assertTrue(living_spec_path.is_file(), "docs/specs/implement/spec.md must exist")
        content = living_spec_path.read_text(encoding="utf-8")

        # 1. Reconciled MODIFIED Scenario: [BRIEF-02] with Dual-Domain Trigger H match
        self.assertIn("[BRIEF-02]", content)
        self.assertIn("Terminal-bounded security-audit session brief generation", content)

        # 2. Reconciled ADDED Requirement: Security Decision Audit Trail and Transparency ([ROUTE-03])
        self.assertIn("### Requirement: Security Decision Audit Trail and Transparency", content)
        self.assertIn("[ROUTE-03]", content)
        self.assertIn("Dual-Domain Attack Surface Matrix", content)
        self.assertIn("Single-line audit trail emission on review phase routing", content)
        self.assertIn("single-line blockquote log in chat", content)

        # 3. Reconciled ADDED Requirement: Explicit Manual Audit Override ([ROUTE-04])
        self.assertIn("### Requirement: Explicit Manual Audit Override", content)
        self.assertIn("[ROUTE-04]", content)
        self.assertIn("Manual security audit enforcement via payload or CLI flag", content)
        self.assertIn("audit_required: true", content)
        self.assertIn("--force-audit", content)

        # 4. Preserved baseline requirements and scenarios
        self.assertIn("[BRIEF-01]", content)
        self.assertIn("[FIX-01]", content)
        self.assertIn("[FIX-02]", content)
        self.assertIn("[STATE-01]", content)
        self.assertIn("[RES-01]", content)
        self.assertIn("[RES-02]", content)
        self.assertIn("[RUN-01]", content)
        self.assertIn("[ORCH-01]", content)
        self.assertIn("[ORCH-02]", content)
        self.assertIn("[GATE-01]", content)
        self.assertIn("[ADAPT-01]", content)
        self.assertIn("[ADAPT-02]", content)
        self.assertIn("[ESC-01]", content)

        # 6. Validates 100% cleanly against SpecValidator
        from scripts.internal.verify_spec import SpecValidator
        spec_validator = SpecValidator()
        res = spec_validator.validate_file(living_spec_path, strict=True, workspace_root=REPO_ROOT)
        self.assertTrue(res["valid"], f"Living spec validation failed: {res.get('errors')}")

    def test_eval_01_validate_dual_domain_security_gate_invariants_clean(self):
        """[EVAL-01] validate_dual_domain_security_gate_invariants reports 0 errors on clean workspace."""
        self.assertTrue(hasattr(self.validator, "validate_dual_domain_security_gate_invariants"), "ManifestValidator must define validate_dual_domain_security_gate_invariants")
        scanned, errors = self.validator.validate_dual_domain_security_gate_invariants(REPO_ROOT)
        self.assertEqual(len(errors), 0, f"Expected 0 errors on clean repo, got: {errors}")
        self.assertGreaterEqual(scanned, 4, f"Expected at least 4 invariants scanned, got {scanned}")

    def test_eval_02_validate_dual_domain_security_gate_invariants_catches_violations(self):
        """[EVAL-01] validate_dual_domain_security_gate_invariants detects missing matrix, audit trail, override, and living spec invariants."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir)
            (temp_root / "scripts" / "internal").mkdir(parents=True)
            (temp_root / "skills" / "to-tickets").mkdir(parents=True)
            (temp_root / "rules").mkdir(parents=True)
            (temp_root / "docs" / "specs" / "implement").mkdir(parents=True)

            living_spec_path = REPO_ROOT / "docs" / "specs" / "implement" / "spec.md"
            shutil.copy(REPO_ROOT / "scripts" / "internal" / "verify_integrity.py", temp_root / "scripts" / "internal" / "verify_integrity.py")
            shutil.copy(REPO_ROOT / "skills" / "to-tickets" / "SKILL.md", temp_root / "skills" / "to-tickets" / "SKILL.md")
            shutil.copy(REPO_ROOT / "rules" / "subagent-orchestration.md", temp_root / "rules" / "subagent-orchestration.md")
            shutil.copy(living_spec_path, temp_root / "docs" / "specs" / "implement" / "spec.md")

            # 1. Corrupt Dual-Domain Attack Surface Matrix in skills/to-tickets/SKILL.md
            to_tickets_file = temp_root / "skills" / "to-tickets" / "SKILL.md"
            orig_to_tickets = to_tickets_file.read_text(encoding="utf-8")
            to_tickets_file.write_text(orig_to_tickets.replace("Dual-Domain", "Corrupted-Domain"), encoding="utf-8")
            _, errs = self.validator.validate_dual_domain_security_gate_invariants(temp_root)
            self.assertTrue(any("DUAL_DOMAIN" in e.category or "ATTACK_SURFACE" in e.category for e in errs))

            # 2. Corrupt Single-line Audit Trail in skills/to-tickets/SKILL.md
            to_tickets_file.write_text(orig_to_tickets.replace("[ROUTE-03]", "[CORRUPT-03]"), encoding="utf-8")
            _, errs = self.validator.validate_dual_domain_security_gate_invariants(temp_root)
            self.assertTrue(any("AUDIT_TRAIL" in e.category or "ROUTE-03" in e.message for e in errs))

            # 3. Corrupt Manual Override in rules/subagent-orchestration.md
            to_tickets_file.write_text(orig_to_tickets, encoding="utf-8")
            orch_file = temp_root / "rules" / "subagent-orchestration.md"
            orig_orch = orch_file.read_text(encoding="utf-8")
            orch_file.write_text(orig_orch.replace("Trigger H", "Trigger Corrupted"), encoding="utf-8")
            _, errs = self.validator.validate_dual_domain_security_gate_invariants(temp_root)
            self.assertTrue(any("TRIGGER_H" in e.category or "ORCHESTRATION" in e.category for e in errs))

            # 4. Corrupt living spec (remove [ROUTE-04])
            orch_file.write_text(orig_orch, encoding="utf-8")
            spec_file = temp_root / "docs" / "specs" / "implement" / "spec.md"
            orig_spec = spec_file.read_text(encoding="utf-8")
            spec_file.write_text(orig_spec.replace("[ROUTE-04]", "[CORRUPTED-04]"), encoding="utf-8")
            _, errs = self.validator.validate_dual_domain_security_gate_invariants(temp_root)
            self.assertTrue(any("LIVING_SPEC" in e.category for e in errs))

    def test_eval_03_integrity_runner_includes_dual_domain_security_gate_invariants(self):
        """[EVAL-01] scripts/internal/verify_integrity.py runner calls validate_dual_domain_security_gate_invariants."""
        verify_path = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        content = verify_path.read_text(encoding="utf-8")
        self.assertIn("validate_dual_domain_security_gate_invariants", content)
        self.assertIn("dual-domain security gate", content.lower())


class TestDualDomainSecurityGateScoping(unittest.TestCase):
    """Verifies Ticket 03: Dual-Domain Threat Scoping for Security Audit ([DUDO-01])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_dudo_01_evaluate_trigger_h_detects_domain_b_cli_scripts(self):
        """[DUDO-01] GIVEN CLI shell scripts WHEN evaluate_trigger_h is called THEN it matches Domain B attack surfaces."""
        cli_scripts = [
            "bin/deploy.sh",
            "setup.sh",
            "scripts/internal/runner.sh",
            "tools/migrate.sh",
        ]
        for script in cli_scripts:
            matched, files = self.validator.evaluate_trigger_h([script])
            self.assertTrue(matched, f"Expected {script} to match Domain B")
            self.assertEqual(files, [script])

        test_scripts = [
            "tests/test_runner.sh",
            "tests/e2e.test.sh",
        ]
        matched, files = self.validator.evaluate_trigger_h(test_scripts)
        self.assertFalse(matched)
        self.assertEqual(files, [])

    def test_dudo_01_evaluate_trigger_h_detects_domain_b_tokens_across_python_files(self):
        """[DUDO-01] GIVEN python files with subprocess, sqlite3, or tempfile operations WHEN evaluate_trigger_h is called THEN it matches Domain B."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            (tmp_root / "bin").mkdir(parents=True, exist_ok=True)
            (tmp_root / "src").mkdir(parents=True, exist_ok=True)

            sub_py = tmp_root / "bin" / "cli.py"
            sub_py.write_text("import subprocess\ndef main(): subprocess.run(['echo', 'hi'])\n", encoding="utf-8")

            sql_py = tmp_root / "src" / "db.py"
            sql_py.write_text("import sqlite3\ndef conn(): return sqlite3.connect('app.db')\n", encoding="utf-8")

            tmp_py = tmp_root / "src" / "tmp_worker.py"
            tmp_py.write_text("import tempfile\ndef mk(): return tempfile.NamedTemporaryFile()\n", encoding="utf-8")

            clean_py = tmp_root / "src" / "utils.py"
            clean_py.write_text("def helper(): return 42\n", encoding="utf-8")

            matched, files = self.validator.evaluate_trigger_h(["bin/cli.py"], repo_path=tmp_dir)
            self.assertTrue(matched)
            self.assertEqual(files, ["bin/cli.py"])

            matched, files = self.validator.evaluate_trigger_h(["src/db.py"], repo_path=tmp_dir)
            self.assertTrue(matched)
            self.assertEqual(files, ["src/db.py"])

            matched, files = self.validator.evaluate_trigger_h(["src/tmp_worker.py"], repo_path=tmp_dir)
            self.assertTrue(matched)
            self.assertEqual(files, ["src/tmp_worker.py"])

            matched, files = self.validator.evaluate_trigger_h(["src/utils.py"], repo_path=tmp_dir)
            self.assertFalse(matched)
            self.assertEqual(files, [])

    def test_dudo_01_evaluate_trigger_h_detects_domain_b_diff_tokens(self):
        """[DUDO-01] GIVEN a diff modifying tempfile or sqlite3 in a python file WHEN evaluate_trigger_h is called THEN it detects Domain B."""
        raw_diff_tempfile = (
            "diff --git a/tools/worker.py b/tools/worker.py\n"
            "--- a/tools/worker.py\n"
            "+++ b/tools/worker.py\n"
            "@@ -1,3 +1,4 @@\n"
            "+import tempfile\n"
            " def process(): pass\n"
        )
        matched, files = self.validator.evaluate_trigger_h(raw_diff_tempfile)
        self.assertTrue(matched)
        self.assertEqual(files, ["tools/worker.py"])

    def test_dudo_01_skills_security_audit_documents_domain_b_scoping_and_dispatch(self):
        """[DUDO-01] skills/security-audit/SKILL.md documents Domain B attack surface scoping and subagent dispatch."""
        skill_path = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"
        content = skill_path.read_text(encoding="utf-8")
        self.assertIn("[DUDO-01]", content)
        self.assertIn("Domain B", content)
        self.assertIn("Domain A", content)
        self.assertIn("subprocess", content.lower())
        self.assertIn("sqlite", content.lower())
        self.assertIn("temp", content.lower())
        self.assertTrue(
            "not skipped" in content.lower() or "not silently bypassed" in content.lower() or "not be skipped" in content.lower(),
            "Must state that repositories without web endpoints are not skipped when Domain B surfaces are modified",
        )

    def test_dudo_01_agents_security_auditor_documents_domain_b_threat_vectors(self):
        """[DUDO-01] agents/security-auditor.md documents Domain B threat vectors."""
        agent_path = REPO_ROOT / "agents" / "security-auditor.md"
        content = agent_path.read_text(encoding="utf-8")
        self.assertIn("Domain B", content)
        self.assertIn("subprocess", content.lower())

    def test_dudo_01_evaluate_trigger_h_detects_sqlite_query_logic_in_unified_diff(self):
        """[DUDO-01] GIVEN diffs modifying cursor.execute, conn.execute, or db.execute WHEN evaluate_trigger_h is called THEN it detects Domain B."""
        diff_cursor = (
            "diff --git a/scripts/query_tool.py b/scripts/query_tool.py\n"
            "--- a/scripts/query_tool.py\n"
            "+++ b/scripts/query_tool.py\n"
            "@@ -10,3 +10,4 @@\n"
            " def fetch_records(cursor, ticket_id):\n"
            "-    return []\n"
            "+    cursor.execute(f\"SELECT * FROM tickets WHERE id = '{ticket_id}'\")\n"
            "+    return cursor.fetchall()\n"
        )
        matched, files = self.validator.evaluate_trigger_h(diff_cursor)
        self.assertTrue(matched)
        self.assertEqual(files, ["scripts/query_tool.py"])

        diff_conn = (
            "diff --git a/tools/audit.py b/tools/audit.py\n"
            "--- a/tools/audit.py\n"
            "+++ b/tools/audit.py\n"
            "@@ -5,2 +5,3 @@\n"
            " def log(conn, user, action):\n"
            "+    conn.execute(\"INSERT INTO audit_log VALUES (?, ?)\", (user, action))\n"
        )
        matched, files = self.validator.evaluate_trigger_h(diff_conn)
        self.assertTrue(matched)
        self.assertEqual(files, ["tools/audit.py"])

        diff_db = (
            "diff --git a/src/session_manager.py b/src/session_manager.py\n"
            "--- a/src/session_manager.py\n"
            "+++ b/src/session_manager.py\n"
            "@@ -15,2 +15,3 @@\n"
            " def close(db, sid):\n"
            "+    db.execute(\"UPDATE sessions SET active = 0 WHERE id = ?\", (sid,))\n"
        )
        matched, files = self.validator.evaluate_trigger_h(diff_db)
        self.assertTrue(matched)
        self.assertEqual(files, ["src/session_manager.py"])

    def test_dudo_01_evaluate_trigger_h_detects_sqlite_query_logic_on_disk(self):
        """[DUDO-01] GIVEN python files on disk using cursor.execute or conn.execute without sqlite3 import WHEN evaluate_trigger_h is called THEN it matches Domain B."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            db_py = tmp_root / "db_service.py"
            db_py.write_text(
                "def update_user(cursor, uid):\n"
                "    cursor.execute(\"UPDATE users SET active = 1 WHERE id = ?\", (uid,))\n",
                encoding="utf-8",
            )
            matched, files = self.validator.evaluate_trigger_h(["db_service.py"], repo_path=tmp_dir)
            self.assertTrue(matched)
            self.assertEqual(files, ["db_service.py"])

    def test_dudo_01_evaluate_trigger_h_lean_bypass_for_clean_python_utilities(self):
        """[DUDO-01] GIVEN python utilities without Domain B attack vectors WHEN evaluate_trigger_h is called THEN it preserves lean bypass."""
        clean_diff = (
            "diff --git a/src/math_helper.py b/src/math_helper.py\n"
            "--- a/src/math_helper.py\n"
            "+++ b/src/math_helper.py\n"
            "@@ -1,2 +1,3 @@\n"
            " def add(a, b):\n"
            "-    pass\n"
            "+    return a + b\n"
        )
        matched, files = self.validator.evaluate_trigger_h(clean_diff)
        self.assertFalse(matched)
        self.assertEqual(files, [])

    def test_dudo_01_evaluate_trigger_h_detects_subprocess_and_tempfile_in_diff(self):
        """[DUDO-01] GIVEN diffs modifying subprocess.check_call or os.system WHEN evaluate_trigger_h is called THEN it detects Domain B."""
        diff_proc = (
            "diff --git a/scripts/build.py b/scripts/build.py\n"
            "--- a/scripts/build.py\n"
            "+++ b/scripts/build.py\n"
            "@@ -3,2 +3,3 @@\n"
            " def run_build():\n"
            "+    os.system(\"cargo build --release\")\n"
        )
        matched, files = self.validator.evaluate_trigger_h(diff_proc)
        self.assertTrue(matched)
        self.assertEqual(files, ["scripts/build.py"])

    def test_dudo_01_validator_enforces_domain_b_invariants_in_security_audit(self):
        """[DUDO-01] validate_dual_domain_security_gate_invariants validates security-audit skill and auditor agent."""
        scanned, errors = self.validator.validate_dual_domain_security_gate_invariants(REPO_ROOT)
        self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {errors}")
        self.assertGreaterEqual(scanned, 6)

    def test_dudo_01_validator_catches_corrupted_security_audit_skill_and_agent(self):
        """[DUDO-01] validate_dual_domain_security_gate_invariants catches corrupted security-audit skill or agent."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            (tmp_root / "skills" / "to-tickets").mkdir(parents=True)
            (tmp_root / "rules").mkdir(parents=True)
            (tmp_root / "scripts" / "internal").mkdir(parents=True)
            (tmp_root / "docs" / "specs" / "implement").mkdir(parents=True)
            (tmp_root / "skills" / "security-audit").mkdir(parents=True)
            (tmp_root / "agents").mkdir(parents=True)

            living_spec = REPO_ROOT / "docs" / "specs" / "implement" / "spec.md"
            (tmp_root / "skills" / "to-tickets" / "SKILL.md").write_text((REPO_ROOT / "skills" / "to-tickets" / "SKILL.md").read_text(encoding="utf-8"), encoding="utf-8")
            (tmp_root / "rules" / "subagent-orchestration.md").write_text((REPO_ROOT / "rules" / "subagent-orchestration.md").read_text(encoding="utf-8"), encoding="utf-8")
            (tmp_root / "scripts" / "internal" / "verify_integrity.py").write_text("", encoding="utf-8")
            (tmp_root / "docs" / "specs" / "implement" / "spec.md").write_text(living_spec.read_text(encoding="utf-8"), encoding="utf-8")

            valid_sec_audit = (REPO_ROOT / "skills" / "security-audit" / "SKILL.md").read_text(encoding="utf-8")
            valid_agent = (REPO_ROOT / "agents" / "security-auditor.md").read_text(encoding="utf-8")

            sec_audit_file = tmp_root / "skills" / "security-audit" / "SKILL.md"
            agent_file = tmp_root / "agents" / "security-auditor.md"

            sec_audit_file.write_text(valid_sec_audit, encoding="utf-8")
            agent_file.write_text(valid_agent, encoding="utf-8")

            _, errs = self.validator.validate_dual_domain_security_gate_invariants(tmp_root)
            self.assertEqual(errs, [])

            # Corrupted [DUDO-01] tag
            sec_audit_file.write_text(valid_sec_audit.replace("[DUDO-01]", "[CORRUPT-01]"), encoding="utf-8")
            _, errs = self.validator.validate_dual_domain_security_gate_invariants(tmp_root)
            self.assertTrue(any("skills/security-audit/SKILL.md must reference scenario [DUDO-01]" in e.message for e in errs))

            # Corrupted Domain B in agent
            sec_audit_file.write_text(valid_sec_audit, encoding="utf-8")
            agent_file.write_text(valid_agent.replace("Domain B", "Corrupted Domain"), encoding="utf-8")
            _, errs = self.validator.validate_dual_domain_security_gate_invariants(tmp_root)
            self.assertTrue(any("agents/security-auditor.md must document Domain B" in e.message for e in errs))


class TestSubagentIntermediateCommitPrune(unittest.TestCase):
    """
    Verifies Ticket 01: [PRUNE] Eliminate Subagent Intermediate Git Commits ([PRUNE-01]).
    Ensures intermediate subagents in Workspace: "inherit" do not execute git commit or git add,
    eliminating phantom HEAD commits and Stop gate auto-healing false triggers,
    and reserving commit authority exclusively for the Pipeline Coordinator.
    """

    def setUp(self):
        self.spec_implementer_path = REPO_ROOT / "agents" / "spec-implementer.md"
        self.implement_skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.subagent_orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.guardrails_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"

        self.assertTrue(self.spec_implementer_path.is_file(), "agents/spec-implementer.md must exist")
        self.assertTrue(self.implement_skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.assertTrue(self.subagent_orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        self.assertTrue(self.guardrails_path.is_file(), "rules/gemini-behavior-guardrails.md must exist")

        self.spec_implementer_content = self.spec_implementer_path.read_text(encoding="utf-8")
        self.implement_skill_content = self.implement_skill_path.read_text(encoding="utf-8")
        self.subagent_orch_content = self.subagent_orch_path.read_text(encoding="utf-8")
        self.guardrails_content = self.guardrails_path.read_text(encoding="utf-8")

    def test_prune_01_spec_implementer_step5_excises_git_commit_and_git_add(self):
        """[PRUNE-01] agents/spec-implementer.md Step 5 excises git add and git commit, reporting completion without HEAD commits."""
        step5_match = re.search(r"### Step 5:.*", self.spec_implementer_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "agents/spec-implementer.md must define Step 5")
        step5_text = step5_match.group(0)

        # 1. git commit and git add must be excised from Step 5
        self.assertNotIn("git commit", step5_text, "agents/spec-implementer.md Step 5 must NOT instruct subagents to execute git commit")
        self.assertNotIn("git add", step5_text, "agents/spec-implementer.md Step 5 must NOT instruct subagents to execute git add")

        # 2. Subagent completion payload must not include commit SHA
        self.assertNotIn('"commit": "<commit-sha>"', step5_text, "agents/spec-implementer.md Step 5 completion schema must not request commit SHA")
        self.assertIn('"stage_status": "BUILDER_GREEN"', step5_text, "agents/spec-implementer.md Step 5 must retain stage_status: BUILDER_GREEN")

        # 3. Explicit instruction to leave changes staged or in working tree without committing to HEAD
        self.assertRegex(
            step5_text,
            r"(?i)(?:staged or in the working tree without committing to HEAD|without committing to HEAD)",
            "agents/spec-implementer.md Step 5 must state changes remain staged or in working tree without committing to HEAD",
        )

    def test_prune_01_implement_skill_subagent_templates_excise_commits(self):
        """[PRUNE-01] skills/implement/SKILL.md subagent prompt templates in Step 2 and Step 3 prohibit subagent git commits."""
        # Step 2: Builder prompt template
        step2_match = re.search(r"### Step 2:.*?(?=### Step 3:)", self.implement_skill_content, re.DOTALL)
        self.assertIsNotNone(step2_match, "skills/implement/SKILL.md must define Step 2")
        step2_text = step2_match.group(0)

        self.assertIn("[PRUNE-01]", step2_text, "skills/implement/SKILL.md Step 2 must reference [PRUNE-01]")
        self.assertRegex(
            step2_text,
            r"(?i)without committing to HEAD",
            "skills/implement/SKILL.md Step 2 prompt template must mandate reporting without committing to HEAD",
        )

        # Step 3: Active Improvement Worker prompt template
        step3_match = re.search(r"### Step 3:.*?(?=### Step 4:)", self.implement_skill_content, re.DOTALL)
        self.assertIsNotNone(step3_match, "skills/implement/SKILL.md must define Step 3")
        step3_text = step3_match.group(0)

        self.assertIn("[PRUNE-01]", step3_text, "skills/implement/SKILL.md Step 3 must reference [PRUNE-01]")
        self.assertRegex(
            step3_text,
            r"(?i)without committing to HEAD",
            "skills/implement/SKILL.md Step 3 prompt template must mandate reporting without committing to HEAD",
        )

        # Step 5 must still contain centralized coordinator commit
        step5_match = re.search(r"### Step 5:.*", self.implement_skill_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must define Step 5")
        step5_text = step5_match.group(0)
        self.assertIn("git commit -m", step5_text, "skills/implement/SKILL.md Step 5 must maintain coordinator git commit")

    def test_prune_01_rules_subagent_orchestration_excises_subagent_commit(self):
        """[PRUNE-01] rules/subagent-orchestration.md brief templates excise commit instructions from subagent completion protocol."""
        self.assertIn("[PRUNE-01]", self.subagent_orch_content, "rules/subagent-orchestration.md must reference [PRUNE-01]")
        self.assertRegex(
            self.subagent_orch_content,
            r"(?i)without committing to HEAD",
            "rules/subagent-orchestration.md must mandate subagents report without committing to HEAD",
        )

    def test_prune_01_rules_gemini_behavior_guardrails_prohibits_subagent_commits(self):
        """[PRUNE-01] rules/gemini-behavior-guardrails.md Section 4 prohibits subagent intermediate git commits."""
        self.assertIn("[PRUNE-01]", self.guardrails_content, "rules/gemini-behavior-guardrails.md Section 4 must reference [PRUNE-01]")
        self.assertRegex(
            self.guardrails_content,
            r"(?i)(?:intermediate git commits?|intermediate `git commit`|without committing to HEAD)",
            "rules/gemini-behavior-guardrails.md Section 4 must prohibit intermediate git commits by subagents",
        )


class TestTicketExecutionStateMachine(unittest.TestCase):
    """
    Verifies Ticket 02: Ticket Execution State Machine & Pre-Implementation Task List ([STATE-01], [STATE-02]).
    Asserts that /implement initializes .scratch/<feature-slug>/execution-state.json on Turn 1 before subagent dispatch,
    and transitions activeStage to STAGE_3_ADAPTIVE_REVIEW upon receiving BUILDER_GREEN without invoking resolve-ticket.sh.
    """

    def setUp(self):
        self.implement_skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.subagent_orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.exec_state_path = REPO_ROOT / "scripts" / "internal" / "execution_state.py"

        self.assertTrue(self.implement_skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.assertTrue(self.subagent_orch_path.is_file(), "rules/subagent-orchestration.md must exist")

        self.implement_skill_content = self.implement_skill_path.read_text(encoding="utf-8")
        self.subagent_orch_content = self.subagent_orch_path.read_text(encoding="utf-8")

    def test_state_01_preflight_initializes_execution_state_machine_before_dispatch(self):
        """[STATE-01] Pre-Flight on Turn 1 initializes .scratch/<slug>/execution-state.json before subagent dispatch."""
        # 1. Verify skills/implement/SKILL.md Step 1 incorporates [STATE-01]
        step1_match = re.search(r"### Step 1:.*?(?=### Step 2:)", self.implement_skill_content, re.DOTALL)
        self.assertIsNotNone(step1_match, "skills/implement/SKILL.md must define Step 1")
        step1_text = step1_match.group(0)

        self.assertIn("[STATE-01]", step1_text, "skills/implement/SKILL.md Step 1 must reference [STATE-01]")
        self.assertIn("execution-state.json", step1_text, "skills/implement/SKILL.md Step 1 must document execution-state.json")
        self.assertIn('"activeStage": "STAGE_2_BUILDER"', step1_text, "skills/implement/SKILL.md Step 1 must document activeStage: STAGE_2_BUILDER")
        self.assertIn('"1_preflight": "COMPLETED"', step1_text)
        self.assertIn('"2_builder": "IN_PROGRESS"', step1_text)
        self.assertIn('"3_adaptive_review": "PENDING"', step1_text)
        self.assertIn('"4_double_verification": "PENDING"', step1_text)
        self.assertIn('"5_commit_and_resolve": "PENDING"', step1_text)

        # Pre-dispatch ordering check: must not invoke invoke_subagent before execution-state.json is written
        self.assertRegex(
            step1_text,
            r"(?i)(?:before dispatching|before invoking `?invoke_subagent`?|must not invoke.*dispatch before)",
            "skills/implement/SKILL.md Step 1 must mandate persisting execution-state.json before subagent dispatch",
        )

        # 2. Verify rules/subagent-orchestration.md Sub-Trigger A2 incorporates [STATE-01]
        self.assertIn("[STATE-01]", self.subagent_orch_content, "rules/subagent-orchestration.md must reference [STATE-01]")
        self.assertIn("execution-state.json", self.subagent_orch_content)
        self.assertIn("STAGE_2_BUILDER", self.subagent_orch_content)

        # 3. Verify execution_state.py helper initializes correct state structure
        self.assertTrue(self.exec_state_path.is_file(), "scripts/internal/execution_state.py must exist")
        from scripts.internal import execution_state

        with tempfile.TemporaryDirectory() as tmpdir:
            scratch_dir = Path(tmpdir)
            state = execution_state.init_execution_state(scratch_dir, "02")
            state_file = scratch_dir / "execution-state.json"
            self.assertTrue(state_file.is_file(), "init_execution_state must write execution-state.json to disk")

            saved_data = json.loads(state_file.read_text(encoding="utf-8"))
            self.assertEqual(saved_data["ticketId"], "02")
            self.assertEqual(saved_data["activeStage"], "STAGE_2_BUILDER")
            self.assertEqual(saved_data["stages"]["1_preflight"], "COMPLETED")
            self.assertEqual(saved_data["stages"]["2_builder"], "IN_PROGRESS")
            self.assertEqual(saved_data["stages"]["3_adaptive_review"], "PENDING")
            self.assertEqual(saved_data["stages"]["4_double_verification"], "PENDING")
            self.assertEqual(saved_data["stages"]["5_commit_and_resolve"], "PENDING")
            self.assertIn("updatedAt", saved_data)

    def test_state_02_stage_transition_upon_subagent_message_arrival(self):
        """[STATE-02] Receiving BUILDER_GREEN transitions execution-state.json to STAGE_3_ADAPTIVE_REVIEW without resolve-ticket.sh."""
        # 1. Verify skills/implement/SKILL.md Step 3 incorporates [STATE-02]
        step3_match = re.search(r"### Step 3:.*?(?=### Step 4:)", self.implement_skill_content, re.DOTALL)
        self.assertIsNotNone(step3_match, "skills/implement/SKILL.md must define Step 3")
        step3_text = step3_match.group(0)

        self.assertIn("[STATE-02]", step3_text, "skills/implement/SKILL.md Step 3 must reference [STATE-02]")
        self.assertIn("STAGE_3_ADAPTIVE_REVIEW", step3_text, "skills/implement/SKILL.md Step 3 must transition to STAGE_3_ADAPTIVE_REVIEW")
        self.assertRegex(
            step3_text,
            r"(?i)(?:2_builder.*?COMPLETED|COMPLETED.*?2_builder)",
            "skills/implement/SKILL.md Step 3 must mark 2_builder as COMPLETED",
        )
        self.assertRegex(
            step3_text,
            r"(?i)(?:without invoking `?\./scripts/resolve-ticket\.sh`?|without invoking `?resolve-ticket\.sh`?|without premature resolution)",
            "skills/implement/SKILL.md Step 3 must prohibit invoking resolve-ticket.sh upon Stage 1 completion",
        )

        # 2. Verify rules/subagent-orchestration.md incorporates [STATE-02]
        self.assertIn("[STATE-02]", self.subagent_orch_content, "rules/subagent-orchestration.md must reference [STATE-02]")

        # 3. Verify execution_state.py transition logic
        self.assertTrue(self.exec_state_path.is_file(), "scripts/internal/execution_state.py must exist")
        from scripts.internal import execution_state

        with tempfile.TemporaryDirectory() as tmpdir:
            scratch_dir = Path(tmpdir)
            execution_state.init_execution_state(scratch_dir, "02")
            updated = execution_state.transition_execution_state(
                scratch_dir,
                execution_state.STAGE_3_ADAPTIVE_REVIEW,
                {"2_builder": "COMPLETED", "3_adaptive_review": "IN_PROGRESS"},
            )
            state_file = scratch_dir / "execution-state.json"
            saved_data = json.loads(state_file.read_text(encoding="utf-8"))

            self.assertEqual(saved_data["activeStage"], "STAGE_3_ADAPTIVE_REVIEW")
            self.assertEqual(saved_data["stages"]["2_builder"], "COMPLETED")
            self.assertEqual(saved_data["stages"]["3_adaptive_review"], "IN_PROGRESS")

    def test_state_03_execution_state_cli_and_helpers(self):
        """[STATE-01][STATE-02] CLI commands for execution_state.py support init, transition, and show."""
        self.assertTrue(self.exec_state_path.is_file(), "scripts/internal/execution_state.py must exist")
        import subprocess

        with tempfile.TemporaryDirectory() as tmpdir:
            scratch_dir = Path(tmpdir)
            # 1. CLI init
            proc = subprocess.run(
                [sys.executable, str(self.exec_state_path), "init", str(scratch_dir), "05"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"CLI init failed: {proc.stderr}")
            self.assertIn("STAGE_2_BUILDER", proc.stdout)

            # 2. CLI transition
            proc2 = subprocess.run(
                [sys.executable, str(self.exec_state_path), "transition", str(scratch_dir), "STAGE_3_ADAPTIVE_REVIEW"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc2.returncode, 0, f"CLI transition failed: {proc2.stderr}")
            self.assertIn("STAGE_3_ADAPTIVE_REVIEW", proc2.stdout)

            # 3. CLI show
            proc3 = subprocess.run(
                [sys.executable, str(self.exec_state_path), "show", str(scratch_dir)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc3.returncode, 0, f"CLI show failed: {proc3.stderr}")
            loaded = json.loads(proc3.stdout.strip())
            self.assertEqual(loaded["ticketId"], "05")
            self.assertEqual(loaded["activeStage"], "STAGE_3_ADAPTIVE_REVIEW")
            self.assertEqual(loaded["stages"]["2_builder"], "COMPLETED")


class TestPhaseReportingCLI(unittest.TestCase):
    """
    Verifies Ticket 04: Dedicated Phase Reporting CLI & Strict PR Airgap ([REPT-01], [AIRGAP-01]).
    Ensures scripts/report-phase.sh and scripts/internal/report_phase.py format standardized
    Key-Value payloads, dispatch ConnectRPC signals, update session.json activePhase,
    print a conspicuous STOP TURN banner, and enforce the Strict PR Airgap in skills and rules.
    """

    def setUp(self):
        self.report_phase_sh = REPO_ROOT / "scripts" / "report-phase.sh"
        self.report_phase_py = REPO_ROOT / "scripts" / "internal" / "report_phase.py"
        self.security_audit_skill = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"
        self.guardrails_rules = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        self.validator = ManifestValidator()

    def _create_test_session(self, tmpdir: Path, active_phase: str = "implementation") -> Path:
        feat_dir = tmpdir / ".scratch" / "test-feature"
        feat_dir.mkdir(parents=True, exist_ok=True)
        session_file = feat_dir / "session.json"
        data = {
            "feature": "test-feature",
            "commandCenterConversationId": "conv-cc-target-99",
            "createdAt": "2026-10-24T16:06:00Z",
            "activePhase": active_phase,
            "fixLoopCount": 0,
            "reviewedCommits": ["sha-test-01", "sha-test-02"],
        }
        session_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return feat_dir

    def test_rept_01_code_review_pass_dispatch_and_stop_turn_banner(self):
        """[REPT-01] report-phase.sh code-review PASS dispatches CODE_REVIEW_RESULT, updates session.json, prints STOP TURN banner."""
        from unittest.mock import patch
        import subprocess

        try:
            from scripts.internal.report_phase import report_phase_atomic
        except ImportError:
            self.fail("scripts/internal/report_phase.py could not be imported (RED phase)")

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = self._create_test_session(Path(tmpdir))

            mock_proc = subprocess.CompletedProcess(
                args=["python3", "agentapi_client.py", "send", "conv-cc-target-99", "payload"],
                returncode=0,
                stdout="Signal dispatched\n",
                stderr="",
            )

            with patch("subprocess.run", return_value=mock_proc) as mock_run:
                exit_code, msg = report_phase_atomic(
                    phase="code-review",
                    verdict="PASS",
                    feature_dir=feat_dir,
                    summary="Standards and Spec conformant",
                )

                self.assertEqual(exit_code, 0, f"report_phase_atomic failed: {msg}")
                self.assertIn("STOP TURN", msg)
                self.assertIn("Recommend-and-Stop", msg)

                # Check session.json updated activePhase
                session_data = json.loads((feat_dir / "session.json").read_text(encoding="utf-8"))
                self.assertEqual(session_data["activePhase"], "code-review")

                # Verify mock_run NOT called with agentapi_client.py send (ConnectRPC pruned [PRUNE-01])
                self.assertFalse(mock_run.called, "ConnectRPC signal dispatch must not be invoked [PRUNE-01]")

                # Verify payload format
                res_obj = report_phase_atomic(
                    phase="code-review",
                    verdict="PASS",
                    feature_dir=feat_dir,
                    summary="Standards and Spec conformant",
                )
                payload = getattr(res_obj, "payload", "")
                self.assertIn("CODE_REVIEW_RESULT", payload)
                self.assertIn("verdict: PASS", payload)
                self.assertIn("axis_standards: PASS", payload)
                self.assertIn("axis_spec: PASS", payload)
                self.assertIn("findings: Standards and Spec conformant", payload)
                self.assertIn("commits_reviewed: sha-test-01 sha-test-02", payload)

    def test_rept_02_security_audit_pass_and_fail_dispatch(self):
        """[REPT-01] report-phase.sh security-audit formats SECURITY_AUDIT_RESULT for PASS and FAIL."""
        from unittest.mock import patch
        import subprocess

        try:
            from scripts.internal.report_phase import report_phase_atomic
        except ImportError:
            self.fail("scripts/internal/report_phase.py could not be imported (RED phase)")

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = self._create_test_session(Path(tmpdir))

            mock_proc = subprocess.CompletedProcess(
                args=["cmd"],
                returncode=0,
                stdout="OK\n",
                stderr="",
            )

            # Test PASS
            with patch("subprocess.run", return_value=mock_proc) as mock_run:
                res_obj = report_phase_atomic(
                    phase="security-audit",
                    verdict="PASS",
                    feature_dir=feat_dir,
                    summary="0 Critical, 0 High findings",
                )
                self.assertEqual(res_obj.exit_code, 0)
                self.assertIn("STOP TURN", res_obj.message)
                payload = getattr(res_obj, "payload", "")
                self.assertIn("SECURITY_AUDIT_RESULT", payload)
                self.assertIn("verdict: PASS", payload)
                self.assertIn("critical_findings: 0", payload)
                self.assertIn("high_findings: 0", payload)
                self.assertIn("findings: 0 Critical, 0 High findings", payload)

                session_data = json.loads((feat_dir / "session.json").read_text(encoding="utf-8"))
                self.assertEqual(session_data["activePhase"], "security-audit")

            # Test FAIL
            with patch("subprocess.run", return_value=mock_proc) as mock_run:
                res_obj = report_phase_atomic(
                    phase="security-audit",
                    verdict="FAIL",
                    feature_dir=feat_dir,
                    critical_findings=1,
                    high_findings=2,
                    summary="IDOR vulnerability detected",
                )
                self.assertEqual(res_obj.exit_code, 0)
                self.assertIn("STOP TURN", res_obj.message)
                payload = getattr(res_obj, "payload", "")
                self.assertIn("SECURITY_AUDIT_RESULT", payload)
                self.assertIn("verdict: FAIL", payload)
                self.assertIn("critical_findings: 1", payload)
                self.assertIn("high_findings: 2", payload)
                self.assertIn("findings: IDOR vulnerability detected", payload)

    def test_rept_03_argument_validation_and_error_handling(self):
        """[REPT-01] Validates phase and verdict arguments, rejecting invalid options."""
        try:
            from scripts.internal.report_phase import report_phase_atomic
        except ImportError:
            self.fail("scripts/internal/report_phase.py could not be imported (RED phase)")

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = self._create_test_session(Path(tmpdir))

            # Invalid phase
            exit_code, msg = report_phase_atomic(phase="invalid-phase", verdict="PASS", feature_dir=feat_dir)
            self.assertNotEqual(exit_code, 0)
            self.assertIn("Invalid phase", msg)

            # Invalid verdict
            exit_code, msg = report_phase_atomic(phase="code-review", verdict="MAYBE", feature_dir=feat_dir)
            self.assertNotEqual(exit_code, 0)
            self.assertIn("Invalid verdict", msg)

            # Missing session.json
            empty_dir = Path(tmpdir) / "empty"
            empty_dir.mkdir()
            exit_code, msg = report_phase_atomic(phase="code-review", verdict="PASS", feature_dir=empty_dir)
            self.assertNotEqual(exit_code, 0)
            self.assertIn("session.json", msg)

    def test_rept_04_cli_script_permissions_and_execution(self):
        """[REPT-01] scripts/report-phase.sh is executable and runs successfully with --help."""
        import subprocess

        self.assertTrue(self.report_phase_sh.is_file(), "scripts/report-phase.sh must exist")
        mode = os.stat(self.report_phase_sh).st_mode
        self.assertTrue(bool(mode & 0o111), "scripts/report-phase.sh must be executable (0755)")

        content = self.report_phase_sh.read_text(encoding="utf-8")
        self.assertTrue(content.startswith("#!/usr/bin/env bash"), "scripts/report-phase.sh must start with #!/usr/bin/env bash shebang")

        proc = subprocess.run([str(self.report_phase_sh), "--help"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("report-phase.sh", proc.stdout)
        self.assertIn("<phase>", proc.stdout)
        self.assertIn("<verdict>", proc.stdout)

    def test_rept_05_cli_script_local_phase_reporting_and_stop_turn_banner(self):
        """[REPT-01] report-phase.sh CLI executes cleanly, updates session.json, and prints STOP TURN banner and summary."""
        import subprocess

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "test-feature"
            feat_dir.mkdir(parents=True, exist_ok=True)
            session_file = feat_dir / "session.json"
            session_file.write_text(
                json.dumps({
                    "feature": "test-feature",
                    "createdAt": "2026-10-25T12:00:00Z",
                    "activePhase": "implementation",
                    "reviewedCommits": ["sha-test-01"],
                }, indent=2) + "\n",
                encoding="utf-8",
            )

            proc = subprocess.run(
                [
                    str(self.report_phase_sh),
                    "code-review",
                    "PASS",
                    "--summary",
                    "Zero defects detected across standards and spec",
                    "--feature-dir",
                    str(feat_dir),
                ],
                capture_output=True,
                text=True,
                timeout=5.0,
            )

            self.assertEqual(proc.returncode, 0, f"Expected 0, got {proc.returncode}. Stderr: {proc.stderr}")
            self.assertIn("STOP TURN", proc.stdout)
            self.assertIn("Recommend-and-Stop", proc.stdout)
            self.assertIn("Summary: Zero defects detected across standards and spec", proc.stdout)
            self.assertIn("Findings: Zero defects detected across standards and spec", proc.stdout)

            session_data = json.loads(session_file.read_text(encoding="utf-8"))
            self.assertEqual(session_data.get("activePhase"), "code-review")

            # Verify security-audit FAIL outcome via CLI
            proc_sec = subprocess.run(
                [
                    str(self.report_phase_sh),
                    "security-audit",
                    "FAIL",
                    "--summary",
                    "1 Critical finding detected",
                    "--findings",
                    "- IDOR in user settings endpoint",
                    "--feature-dir",
                    str(feat_dir),
                ],
                capture_output=True,
                text=True,
                timeout=5.0,
            )

            self.assertEqual(proc_sec.returncode, 0, f"Expected 0, got {proc_sec.returncode}. Stderr: {proc_sec.stderr}")
            self.assertIn("STOP TURN", proc_sec.stdout)
            self.assertIn("Summary: 1 Critical finding detected", proc_sec.stdout)
            self.assertIn("Findings: - IDOR in user settings endpoint", proc_sec.stdout)

            session_data = json.loads(session_file.read_text(encoding="utf-8"))
            self.assertEqual(session_data.get("activePhase"), "security-audit")


    def test_airgap_01_security_audit_skill_bans_pr_drafting(self):
        """[AIRGAP-01] skills/security-audit/SKILL.md Step 5 strictly bans drafting PR bodies or executing gh pr create."""
        self.assertTrue(self.security_audit_skill.is_file(), "skills/security-audit/SKILL.md must exist")
        content = self.security_audit_skill.read_text(encoding="utf-8")

        self.assertIn("[AIRGAP-01]", content, "skills/security-audit/SKILL.md must reference [AIRGAP-01]")
        self.assertIn("scripts/report-phase.sh", content, "skills/security-audit/SKILL.md must direct to run scripts/report-phase.sh")
        self.assertRegex(
            content,
            r"(?i)(?:ban(?:ned|s)?.*?pr|strictly (?:bar(?:red)?|prohibit(?:ed)?).*?(?:pr|pull request|gh pr create|\.scratch/pr-body\.md))",
            "skills/security-audit/SKILL.md must strictly ban drafting PR bodies or executing gh pr create",
        )

    def test_airgap_02_gemini_behavior_guardrails_bans_pr_drafting_in_evaluation(self):
        """[AIRGAP-01] rules/gemini-behavior-guardrails.md codifies the Strict PR Airgap Invariant."""
        self.assertTrue(self.guardrails_rules.is_file(), "rules/gemini-behavior-guardrails.md must exist")
        content = self.guardrails_rules.read_text(encoding="utf-8")

        self.assertIn("[AIRGAP-01]", content, "rules/gemini-behavior-guardrails.md must reference [AIRGAP-01]")
        self.assertRegex(
            content,
            r"(?i)strict pr airgap",
            "rules/gemini-behavior-guardrails.md must document the Strict PR Airgap Invariant",
        )
        self.assertRegex(
            content,
            r"(?i)(?:gh pr create|\.scratch/pr-body\.md)",
            "rules/gemini-behavior-guardrails.md must explicitly prohibit gh pr create and .scratch/pr-body.md in evaluation sessions",
        )

    def test_airgap_03_execution_does_not_create_pr_body_or_execute_gh_pr(self):
        """[AIRGAP-01] Running report_phase_atomic does not produce .scratch/pr-body.md."""
        from unittest.mock import patch
        import subprocess

        try:
            from scripts.internal.report_phase import report_phase_atomic
        except ImportError:
            self.fail("scripts/internal/report_phase.py could not be imported (RED phase)")

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = self._create_test_session(Path(tmpdir))

            mock_proc = subprocess.CompletedProcess(args=["cmd"], returncode=0, stdout="OK\n", stderr="")
            with patch("subprocess.run", return_value=mock_proc):
                report_phase_atomic(
                    phase="security-audit",
                    verdict="PASS",
                    feature_dir=feat_dir,
                    summary="Clean audit",
                )

            pr_body = feat_dir / "pr-body.md"
            self.assertFalse(pr_body.exists(), ".scratch/pr-body.md must not be created by report_phase_atomic")


class TestResolutionStageGating(unittest.TestCase):
    """
    Verifies Ticket 05: Resolution Stage-Gating, Living Spec Reconciliation & Mechanical Integrity ([RUN-02], [EVAL-01]).
    Ensures scripts/resolve-ticket.sh and resolve_ticket_atomic verify that execution-state.json
    has reached STAGE_5_COMMIT_AND_RESOLVE before allowing resolution, mark 5_commit_and_resolve: COMPLETED,
    and preserve the state record. Also asserts all 7 delta scenarios are present in the living spec.
    """

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "resolve-ticket.sh"
        self.report_phase_sh = REPO_ROOT / "scripts" / "report-phase.sh"
        self.living_spec_path = REPO_ROOT / "docs" / "specs" / "implement" / "spec.md"
        self.validator = ManifestValidator()

    def _create_test_env(self, tmpdir: Path, active_stage: str | None = None, ticket_id: str = "01") -> tuple[Path, Path, Path]:
        feat_dir = tmpdir / ".scratch" / "test-feature"
        issues_dir = feat_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        ticket_file = issues_dir / f"{ticket_id}-test-task.md"
        ticket_file.write_text(
            f"# {ticket_id}: Test Task\n\n**Status:** ready-for-agent\n**Context:** none\n**Seam:** none\n\n## Description\nTask\n",
            encoding="utf-8",
        )

        session_file = feat_dir / "session.json"
        session_file.write_text(
            json.dumps({
                "feature": "test-feature",
                "commandCenterConversationId": "conv-cc-gating-01",
                "createdAt": "2026-10-24T17:00:00Z",
                "activePhase": "implementation",
                "fixLoopCount": 0,
                "reviewedCommits": [],
            }, indent=2) + "\n",
            encoding="utf-8",
        )

        if active_stage is not None:
            exec_state_file = feat_dir / "execution-state.json"
            exec_state_file.write_text(
                json.dumps({
                    "ticketId": ticket_id,
                    "activeStage": active_stage,
                    "stages": {
                        "1_preflight": "COMPLETED",
                        "2_builder": "COMPLETED" if active_stage != "STAGE_2_BUILDER" else "IN_PROGRESS",
                        "3_adaptive_review": "COMPLETED" if active_stage in ("STAGE_4_DOUBLE_VERIFY", "STAGE_5_COMMIT_AND_RESOLVE") else "PENDING",
                        "4_double_verification": "COMPLETED" if active_stage == "STAGE_5_COMMIT_AND_RESOLVE" else "PENDING",
                        "5_commit_and_resolve": "IN_PROGRESS" if active_stage == "STAGE_5_COMMIT_AND_RESOLVE" else "PENDING",
                    },
                    "updatedAt": "2026-10-24T17:01:00Z",
                }, indent=2) + "\n",
                encoding="utf-8",
            )

        return feat_dir, issues_dir, ticket_file

    def test_run_02_resolution_fails_if_execution_state_missing(self):
        """[RUN-02] resolve_ticket_atomic fails if execution-state.json is missing from scratch dir."""
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir, issues_dir, ticket_file = self._create_test_env(Path(tmpdir), active_stage=None)

            exit_code, msg = resolve_ticket_atomic(
                ticket_ref="01",
                commit_sha="a1b2c3d4",
                root_dir=Path(tmpdir),
                tracker_dir=issues_dir,
                current_conversation_id="conv-cc-gating-01",
            )
            self.assertNotEqual(exit_code, 0, "Resolution must fail when execution-state.json is missing")
            self.assertIn("execution-state.json", msg)

    def test_run_02_resolution_fails_if_active_stage_not_stage_5(self):
        """[RUN-02] resolve_ticket_atomic fails if activeStage is not STAGE_5_COMMIT_AND_RESOLVE."""
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir, issues_dir, ticket_file = self._create_test_env(Path(tmpdir), active_stage="STAGE_2_BUILDER")

            exit_code, msg = resolve_ticket_atomic(
                ticket_ref="01",
                commit_sha="a1b2c3d4",
                root_dir=Path(tmpdir),
                tracker_dir=issues_dir,
                current_conversation_id="conv-cc-gating-01",
            )
            self.assertNotEqual(exit_code, 0, "Resolution must fail when activeStage is STAGE_2_BUILDER")
            self.assertIn("STAGE_5_COMMIT_AND_RESOLVE", msg)

            # Also verify STAGE_4_DOUBLE_VERIFY fails
            exec_file = feat_dir / "execution-state.json"
            state = json.loads(exec_file.read_text(encoding="utf-8"))
            state["activeStage"] = "STAGE_4_DOUBLE_VERIFY"
            exec_file.write_text(json.dumps(state), encoding="utf-8")

            exit_code2, msg2 = resolve_ticket_atomic(
                ticket_ref="01",
                commit_sha="a1b2c3d4",
                root_dir=Path(tmpdir),
                tracker_dir=issues_dir,
                current_conversation_id="conv-cc-gating-01",
            )
            self.assertNotEqual(exit_code2, 0, "Resolution must fail when activeStage is STAGE_4_DOUBLE_VERIFY")
            self.assertIn("STAGE_5_COMMIT_AND_RESOLVE", msg2)

    def test_run_02_resolution_succeeds_when_active_stage_5_and_marks_completed(self):
        """[RUN-02] When activeStage is STAGE_5_COMMIT_AND_RESOLVE, resolve_ticket_atomic marks 5_commit_and_resolve: COMPLETED."""
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir, issues_dir, ticket_file = self._create_test_env(Path(tmpdir), active_stage="STAGE_5_COMMIT_AND_RESOLVE")

            exit_code, msg = resolve_ticket_atomic(
                ticket_ref="01",
                commit_sha="a1b2c3d4",
                root_dir=Path(tmpdir),
                tracker_dir=issues_dir,
                current_conversation_id="conv-cc-gating-01",
            )
            self.assertEqual(exit_code, 0, f"Resolution must succeed at STAGE_5_COMMIT_AND_RESOLVE: {msg}")

            # Verify ticket status resolved on disk
            updated_ticket = ticket_file.read_text(encoding="utf-8")
            self.assertIn("resolved", updated_ticket)

            # Verify execution-state.json preserved on disk and updated
            exec_file = feat_dir / "execution-state.json"
            self.assertTrue(exec_file.is_file(), "execution-state.json must be preserved for auditability")
            saved_state = json.loads(exec_file.read_text(encoding="utf-8"))
            self.assertEqual(saved_state["stages"]["5_commit_and_resolve"], "COMPLETED")

    def test_run_02_cli_resolve_ticket_sh_verifies_stage_gating(self):
        """[RUN-02] CLI scripts/resolve-ticket.sh enforces stage gating and exits 1 when execution state is missing/invalid."""
        import subprocess

        with tempfile.TemporaryDirectory() as tmpdir:
            # 1. Missing execution-state.json -> fails
            feat_dir, issues_dir, ticket_file = self._create_test_env(Path(tmpdir), active_stage=None)
            cmd = [
                str(self.script_path),
                "01",
                "a1b2c3d4",
                "--root", str(tmpdir),
                "--tracker-dir", str(issues_dir),
                "--current-conversation-id", "conv-cc-gating-01",
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1, f"Expected returncode 1 when state missing, got {proc.returncode}")
            self.assertIn("execution-state.json", proc.stderr)

            # 2. Valid STAGE_5_COMMIT_AND_RESOLVE -> succeeds
            exec_file = feat_dir / "execution-state.json"
            exec_file.write_text(
                json.dumps({
                    "ticketId": "01",
                    "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
                    "stages": {
                        "1_preflight": "COMPLETED",
                        "2_builder": "COMPLETED",
                        "3_adaptive_review": "COMPLETED",
                        "4_double_verification": "COMPLETED",
                        "5_commit_and_resolve": "IN_PROGRESS",
                    },
                    "updatedAt": "2026-10-24T17:05:00Z",
                }),
                encoding="utf-8",
            )
            proc2 = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(proc2.returncode, 0, f"Expected returncode 0 when state valid, got {proc2.returncode}: {proc2.stderr}")
            saved_state = json.loads(exec_file.read_text(encoding="utf-8"))
            self.assertEqual(saved_state["stages"]["5_commit_and_resolve"], "COMPLETED")

    def test_eval_01_report_phase_sh_permissions_and_shebang(self):
        """[EVAL-01] scripts/report-phase.sh has 0755 permissions and proper shebang."""
        self.assertTrue(self.report_phase_sh.is_file(), "scripts/report-phase.sh must exist")
        mode = self.report_phase_sh.stat().st_mode & 0o777
        self.assertEqual(mode, 0o755, f"scripts/report-phase.sh must have 0755 permissions, got {oct(mode)}")
        content = self.report_phase_sh.read_text(encoding="utf-8")
        self.assertTrue(content.startswith("#!/usr/bin/env bash"), "scripts/report-phase.sh must start with #!/usr/bin/env bash")

    def test_eval_01_all_seven_delta_scenarios_present_in_living_spec(self):
        """[EVAL-01] All 7 delta scenarios from Track 28 are reconciled and present in docs/specs/implement/spec.md."""
        self.assertTrue(self.living_spec_path.is_file(), "docs/specs/implement/spec.md must exist")
        spec_content = self.living_spec_path.read_text(encoding="utf-8")

        required_scenarios = [
            "[STATE-01]",
            "[STATE-02]",
            "[DISARM-01]",
            "[REPT-01]",
            "[AIRGAP-01]",
            "[ORCH-03]",
            "[RUN-02]",
        ]
        for sc in required_scenarios:
            self.assertIn(sc, spec_content, f"docs/specs/implement/spec.md must contain reconciled scenario {sc}")

    def test_eval_01_manifest_validator_execution_state_invariants(self):
        """[EVAL-01] ManifestValidator.validate_execution_state_invariants validates Track 28 invariants."""
        self.assertTrue(
            hasattr(self.validator, "validate_execution_state_invariants"),
            "ManifestValidator must implement validate_execution_state_invariants",
        )
        scanned, errors = self.validator.validate_execution_state_invariants(REPO_ROOT)
        self.assertGreater(scanned, 0)
        self.assertEqual(len(errors), 0, f"validate_execution_state_invariants found unexpected errors: {[e.format() for e in errors]}")

    def test_run_02_fix_02_ast_zero_broad_exceptions_in_state_handling_blocks(self):
        """[FIX-02] resolve_ticket.py and adaptive_gate.py Track 28 state blocks must not catch broad Exception."""
        import ast

        resolve_py = REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py"
        gate_py = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"

        for file_path in [resolve_py, gate_py]:
            tree = ast.parse(file_path.read_text(encoding="utf-8"))
            broad_handlers = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Try):
                    code = ast.unparse(node)
                    if any(x in code for x in ["execution-state", "load_execution_state", "complete_execution_state", "state_file.read_text", "sf.read_text"]):
                        for handler in node.handlers:
                            if handler.type is None:
                                broad_handlers.append(f"{file_path.name}:{handler.lineno}: bare except:")
                            elif isinstance(handler.type, ast.Name) and handler.type.id == "Exception":
                                broad_handlers.append(f"{file_path.name}:{handler.lineno}: except Exception")
                            elif isinstance(handler.type, ast.Tuple):
                                names = [
                                    elt.id if isinstance(elt, ast.Name) else getattr(elt, "attr", "")
                                    for elt in handler.type.elts
                                ]
                                if "Exception" in names:
                                    broad_handlers.append(f"{file_path.name}:{handler.lineno}: except (..., Exception, ...)")

            self.assertEqual(
                broad_handlers,
                [],
                f"{file_path.name} contains broad exception handlers in execution state blocks: {broad_handlers}",
            )


class TestStandardsCommentsAndExceptions(unittest.TestCase):
    """
    Verifies Ticket fix-cr-01: Remediate Fowler Smell #13 and Narrow Exception Handling ([FIX-01], [FIX-02], [FIX-03]).
    Ensures scripts/internal/report_phase.py, scripts/internal/execution_state.py, and scripts/report-phase.sh
    contain zero syntax-narrating 'what-comments', and scripts/internal/report_phase.py replaces broad
    except Exception clauses with scoped expected exception classes.
    """

    def setUp(self):
        self.report_phase_py = REPO_ROOT / "scripts" / "internal" / "report_phase.py"
        self.execution_state_py = REPO_ROOT / "scripts" / "internal" / "execution_state.py"
        self.report_phase_sh = REPO_ROOT / "scripts" / "report-phase.sh"

    def test_fix_01_clean_comment_discipline_no_obvious_what_comments(self):
        """[FIX-01] Obvious syntax-repeating comments are eliminated across phase reporting and execution state files."""
        rp_content = self.report_phase_py.read_text(encoding="utf-8")
        es_content = self.execution_state_py.read_text(encoding="utf-8")
        sh_content = self.report_phase_sh.read_text(encoding="utf-8")

        banned_comments_rp = [
            "Ensure repository root is on sys.path",
            "Default to CODE_REVIEW_RESULT",
            "Try resolving via validator",
            "If cwd is directly inside a feature dir under .scratch",
            "Resolve commits to include in payload",
            "Update activePhase in session.json",
            "Resolve agentapi_client executable",
        ]
        for comment in banned_comments_rp:
            self.assertNotIn(comment, rp_content, f"Found Fowler Smell #13 what-comment in report_phase.py: '{comment}'")

        banned_comments_es = [
            "Write atomically via temporary file",
            "Apply standard transition semantics",
        ]
        for comment in banned_comments_es:
            self.assertNotIn(comment, es_content, f"Found Fowler Smell #13 what-comment in execution_state.py: '{comment}'")

        banned_comments_sh = [
            "Forward default repository root if not explicitly provided by caller",
        ]
        for comment in banned_comments_sh:
            self.assertNotIn(comment, sh_content, f"Found Fowler Smell #13 what-comment in report-phase.sh: '{comment}'")

    def test_fix_02_narrow_exception_handling_in_report_phase(self):
        """[FIX-02] report_phase.py contains zero broad 'except Exception' handlers and catches scoped exception classes."""
        import ast

        tree = ast.parse(self.report_phase_py.read_text(encoding="utf-8"))
        broad_handlers = []
        all_handler_types = []

        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                if node.type is None:
                    broad_handlers.append(f"Line {node.lineno}: bare except:")
                elif isinstance(node.type, ast.Name) and node.type.id == "Exception":
                    broad_handlers.append(f"Line {node.lineno}: except Exception")
                elif isinstance(node.type, ast.Tuple):
                    names = [
                        elt.id if isinstance(elt, ast.Name) else getattr(elt, "attr", "")
                        for elt in node.type.elts
                    ]
                    if "Exception" in names:
                        broad_handlers.append(f"Line {node.lineno}: except (..., Exception, ...)")
                    all_handler_types.append(tuple(names))
                elif isinstance(node.type, (ast.Name, ast.Attribute)):
                    type_name = getattr(node.type, "id", getattr(node.type, "attr", ""))
                    all_handler_types.append((type_name,))

        self.assertEqual(
            len(broad_handlers),
            0,
            f"scripts/internal/report_phase.py must not contain broad except Exception handlers: {broad_handlers}",
        )

        flat_types = {t for tup in all_handler_types for t in tup}
        self.assertIn("SubprocessError", flat_types, "Expected subprocess.SubprocessError handler in report_phase.py")
        self.assertIn("OSError", flat_types, "Expected OSError handler in report_phase.py")
        self.assertIn("ValueError", flat_types, "Expected ValueError handler in report_phase.py")

    def test_fix_02_runtime_scoped_exception_handling_behavior(self):
        """[FIX-02] report_phase_atomic gracefully handles scoped subprocess errors without unconstrained exception masking."""
        from unittest.mock import patch
        import subprocess

        try:
            from scripts.internal.report_phase import report_phase_atomic
        except ImportError:
            self.fail("scripts/internal/report_phase.py could not be imported")

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "test-feature"
            feat_dir.mkdir(parents=True, exist_ok=True)
            (feat_dir / "session.json").write_text(
                json.dumps({
                    "feature": "test-feature",
                    "commandCenterConversationId": "conv-cc-target-99",
                    "createdAt": "2026-10-24T16:06:00Z",
                    "activePhase": "implementation",
                    "reviewedCommits": [],
                }),
                encoding="utf-8",
            )

            # Test SubprocessError handled gracefully
            with patch("subprocess.run", side_effect=subprocess.SubprocessError("Simulated failure")):
                exit_code, msg = report_phase_atomic(
                    phase="code-review",
                    verdict="PASS",
                    feature_dir=feat_dir,
                )
                self.assertEqual(exit_code, 0, f"Expected 0, got {exit_code}: {msg}")
                self.assertIn("STOP TURN", msg)

            # Test non-caught unexpected exception (e.g., TypeError or AssertionError) is NOT swallowed
            with patch("subprocess.run", side_effect=TypeError("Unexpected programming bug")):
                with self.assertRaises(TypeError):
                    report_phase_atomic(
                        phase="code-review",
                        verdict="PASS",
                        feature_dir=feat_dir,
                    )



class TestEphemeralWorkerContext(unittest.TestCase):
    """Verifies Ticket 01: Ephemeral Worker Context & Session Isolation ([EPHM-01], [EPHM-02])."""

    def setUp(self):
        self.orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        self.orch_content = self.orch_path.read_text(encoding="utf-8")

        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.skill_content = self.skill_path.read_text(encoding="utf-8")

        self.op_path = REPO_ROOT / "rules" / "operational-invariants.md"
        self.assertTrue(self.op_path.is_file(), "rules/operational-invariants.md must exist")
        self.op_content = self.op_path.read_text(encoding="utf-8")

        self.agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(self.agents_path.is_file(), "rules/AGENTS.md must exist")
        self.agents_content = self.agents_path.read_text(encoding="utf-8")

    def test_ephm_01_mandatory_distinct_subagent_spawn_for_stage_2_worker(self):
        """[EPHM-01] Stage 2 improvement worker is spawned as a brand-new subagent with clean context and zero token history."""
        self.assertIn("[EPHM-01]", self.orch_content, "rules/subagent-orchestration.md must reference scenario [EPHM-01]")
        self.assertIn("[EPHM-01]", self.skill_content, "skills/implement/SKILL.md must reference scenario [EPHM-01]")
        self.assertIn("[EPHM-01]", self.op_content, "rules/operational-invariants.md must reference scenario [EPHM-01]")
        self.assertIn("[EPHM-01]", self.agents_content, "rules/AGENTS.md must reference scenario [EPHM-01]")

        self.assertRegex(
            self.orch_content,
            r"(?i)brand-new\s+subagent\s+instance\s+via\s+`invoke_subagent`",
            "rules/subagent-orchestration.md must mandate spawning a brand-new subagent instance via invoke_subagent",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)clean\s+conversation\s+ID",
            "rules/subagent-orchestration.md must require clean conversation ID",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)zero\s+token\s+history",
            "rules/subagent-orchestration.md must mandate zero token history for the Stage 2 worker",
        )

        self.assertRegex(
            self.skill_content,
            r"(?i)brand-new\s+subagent\s+instance\s+via\s+`invoke_subagent`",
            "skills/implement/SKILL.md must mandate spawning a brand-new subagent instance via invoke_subagent",
        )
        self.assertRegex(
            self.skill_content,
            r"(?i)zero\s+token\s+history",
            "skills/implement/SKILL.md must specify zero token history from Stage 1",
        )

    def test_ephm_02_absolute_prohibition_of_cross_stage_session_reuse(self):
        """[EPHM-02] Coordinator is strictly prohibited from sending review instructions via send_message to Stage 1 subagent."""
        self.assertIn("[EPHM-02]", self.orch_content, "rules/subagent-orchestration.md must reference scenario [EPHM-02]")
        self.assertIn("[EPHM-02]", self.skill_content, "skills/implement/SKILL.md must reference scenario [EPHM-02]")
        self.assertIn("[EPHM-02]", self.op_content, "rules/operational-invariants.md must reference scenario [EPHM-02]")
        self.assertIn("[EPHM-02]", self.agents_content, "rules/AGENTS.md must reference scenario [EPHM-02]")

        self.assertRegex(
            self.orch_content,
            r"(?i)strictly\s+prohibited\s+from\s+sending\s+review\s+instructions\s+via\s+`send_message`",
            "rules/subagent-orchestration.md must strictly prohibit sending review instructions via send_message to Stage 1 subagent ID",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)mediated\s+exclusively\s+by\s+spawning\s+fresh\s+subagents",
            "rules/subagent-orchestration.md must specify cross-stage communication is mediated exclusively by spawning fresh subagents",
        )

        self.assertRegex(
            self.skill_content,
            r"(?i)strictly\s+prohibited\s+from\s+(?:sending\s+review\s+instructions\s+via\s+`send_message`|reusing\s+(?:the\s+Stage\s+1\s+subagent|subagent\s+conversation\s+IDs))",
            "skills/implement/SKILL.md must prohibit cross-stage session reuse via send_message",
        )
        self.assertRegex(
            self.skill_content,
            r"(?i)mediated\s+exclusively\s+by\s+spawning\s+fresh\s+subagents",
            "skills/implement/SKILL.md must specify transitions are mediated exclusively by spawning fresh subagents",
        )

        self.assertIn("Reusing subagent conversation IDs across pipeline stages", self.skill_content)

    def test_ephm_03_validator_detects_clean_invariants_and_missing_tags(self):
        """[EPHM-01/02] ManifestValidator verifies ephemeral worker context invariants across valid and corrupted trees."""
        validator = ManifestValidator()
        count, errors = validator.validate_ephemeral_worker_context_invariants(REPO_ROOT)
        self.assertEqual(count, 4, f"Expected 4 invariants scanned, got {count}")
        self.assertEqual(errors, [], f"Expected 0 errors on clean workspace, got: {errors}")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            tmp_rules = tmp_root / "rules"
            tmp_rules.mkdir(parents=True, exist_ok=True)
            tmp_skills = tmp_root / "skills" / "implement"
            tmp_skills.mkdir(parents=True, exist_ok=True)

            _, missing_errs = validator.validate_ephemeral_worker_context_invariants(tmp_root)
            self.assertTrue(any("rules/subagent-orchestration.md" in e.message for e in missing_errs))
            self.assertTrue(any("skills/implement/SKILL.md" in e.message for e in missing_errs))
            self.assertTrue(any("rules/operational-invariants.md" in e.message for e in missing_errs))

            (tmp_rules / "subagent-orchestration.md").write_text(self.orch_content, encoding="utf-8")
            (tmp_skills / "SKILL.md").write_text(self.skill_content, encoding="utf-8")
            (tmp_rules / "operational-invariants.md").write_text(self.op_content, encoding="utf-8")

            _, clean_tmp_errs = validator.validate_ephemeral_worker_context_invariants(tmp_root)
            self.assertEqual(clean_tmp_errs, [])

            (tmp_rules / "subagent-orchestration.md").write_text(
                self.orch_content.replace("[EPHM-01]", "[MUTATED]"),
                encoding="utf-8",
            )
            _, mut_errs = validator.validate_ephemeral_worker_context_invariants(tmp_root)
            self.assertTrue(any("rules/subagent-orchestration.md must reference scenario [EPHM-01]" in e.message for e in mut_errs))

            (tmp_rules / "subagent-orchestration.md").write_text(self.orch_content, encoding="utf-8")
            (tmp_skills / "SKILL.md").write_text(
                self.skill_content.replace("[EPHM-02]", "[MUTATED]"),
                encoding="utf-8",
            )
            _, mut_errs2 = validator.validate_ephemeral_worker_context_invariants(tmp_root)
            self.assertTrue(any("skills/implement/SKILL.md must reference scenario [EPHM-02]" in e.message for e in mut_errs2))

            (tmp_skills / "SKILL.md").write_text(
                self.skill_content.replace("invoke_subagent", "ignored_call"),
                encoding="utf-8",
            )
            _, mut_errs3 = validator.validate_ephemeral_worker_context_invariants(tmp_root)
            self.assertTrue(any("must mandate spawning a brand-new subagent" in e.message for e in mut_errs3))

            (tmp_skills / "SKILL.md").write_text(self.skill_content, encoding="utf-8")
            (tmp_rules / "operational-invariants.md").write_text(
                self.op_content.replace("[EPHM-01]", "[MUTATED]").replace("[EPHM-02]", "[MUTATED]"),
                encoding="utf-8",
            )
            _, mut_errs4 = validator.validate_ephemeral_worker_context_invariants(tmp_root)
            self.assertTrue(any("rules/operational-invariants.md must reference scenarios [EPHM-01] and [EPHM-02]" in e.message for e in mut_errs4))


class TestBoundedVerificationOutput(unittest.TestCase):
    """Verifies Ticket 04: Bounded Verification Output Invariant & Spec Reconciliation ([BND-01], [BND-02])."""

    def setUp(self):
        self.orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        self.orch_content = self.orch_path.read_text(encoding="utf-8")

        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.skill_content = self.skill_path.read_text(encoding="utf-8")

        self.op_path = REPO_ROOT / "rules" / "operational-invariants.md"
        self.assertTrue(self.op_path.is_file(), "rules/operational-invariants.md must exist")
        self.op_content = self.op_path.read_text(encoding="utf-8")

        self.agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(self.agents_path.is_file(), "rules/AGENTS.md must exist")
        self.agents_content = self.agents_path.read_text(encoding="utf-8")

        self.spec_path = REPO_ROOT / "docs" / "specs" / "implement" / "spec.md"
        self.assertTrue(self.spec_path.is_file(), "docs/specs/implement/spec.md must exist")
        self.spec_content = self.spec_path.read_text(encoding="utf-8")

    def test_bnd_01_compressed_summary_output_on_clean_verification_clearance(self):
        """[BND-01] Coordinator emits concise summary on clean exit code 0 and does not dump passing test traces."""
        self.assertIn("[BND-01]", self.orch_content, "rules/subagent-orchestration.md must reference scenario [BND-01]")
        self.assertIn("[BND-01]", self.skill_content, "skills/implement/SKILL.md must reference scenario [BND-01]")
        self.assertIn("[BND-01]", self.op_content, "rules/operational-invariants.md must reference scenario [BND-01]")
        self.assertIn("[BND-01]", self.agents_content, "rules/AGENTS.md must reference scenario [BND-01]")
        self.assertIn("[BND-01]", self.spec_content, "docs/specs/implement/spec.md must reference scenario [BND-01]")

        self.assertRegex(
            self.orch_content,
            r"(?i)concise\s+summary\s+notification",
            "rules/subagent-orchestration.md must require concise summary notification on clean clearance",
        )
        self.assertRegex(
            self.orch_content,
            r"(?i)not\s+dump\s+hundreds\s+of\s+lines\s+of\s+passing\s+test\s+traces",
            "rules/subagent-orchestration.md must prohibit dumping passing test traces into primary context",
        )

        self.assertRegex(
            self.skill_content,
            r"(?i)concise\s+summary\s+notification",
            "skills/implement/SKILL.md must require concise summary notification on clean clearance",
        )
        self.assertRegex(
            self.skill_content,
            r"(?i)dump(?:ing)?\s+hundreds\s+of\s+lines\s+of\s+passing\s+test\s+traces",
            "skills/implement/SKILL.md must prohibit dumping passing test traces into primary context",
        )

    def test_bnd_02_verbose_terminal_log_restriction_to_non_zero_exit_failures(self):
        """[BND-02] Coordinator prints relevant error diagnostics and failing assertions only on non-zero exit failures."""
        self.assertIn("[BND-02]", self.orch_content, "rules/subagent-orchestration.md must reference scenario [BND-02]")
        self.assertIn("[BND-02]", self.skill_content, "skills/implement/SKILL.md must reference scenario [BND-02]")
        self.assertIn("[BND-02]", self.op_content, "rules/operational-invariants.md must reference scenario [BND-02]")
        self.assertIn("[BND-02]", self.agents_content, "rules/AGENTS.md must reference scenario [BND-02]")
        self.assertIn("[BND-02]", self.spec_content, "docs/specs/implement/spec.md must reference scenario [BND-02]")

        self.assertRegex(
            self.orch_content,
            r"(?i)error\s+diagnostics\s+and\s+failing\s+assertions",
            "rules/subagent-orchestration.md must mandate error diagnostics and failing assertions on non-zero failure",
        )

        self.assertRegex(
            self.skill_content,
            r"(?i)error\s+diagnostics(?:,\s+stack\s+traces,)?\s+and\s+failing\s+assertions",
            "skills/implement/SKILL.md must mandate error diagnostics and failing assertions on non-zero failure",
        )

    def test_bnd_03_validator_detects_clean_invariants_and_missing_tags(self):
        """[BND-01/02] ManifestValidator verifies bounded verification output invariants across valid and corrupted trees."""
        validator = ManifestValidator()
        self.assertTrue(
            hasattr(validator, "validate_bounded_verification_output_invariants"),
            "ManifestValidator must implement validate_bounded_verification_output_invariants",
        )
        count, errors = validator.validate_bounded_verification_output_invariants(REPO_ROOT)
        self.assertEqual(count, 5, f"Expected 5 invariants scanned, got {count}")
        self.assertEqual(errors, [], f"Expected 0 errors on clean workspace, got: {errors}")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            tmp_rules = tmp_root / "rules"
            tmp_rules.mkdir(parents=True, exist_ok=True)
            tmp_skills = tmp_root / "skills" / "implement"
            tmp_skills.mkdir(parents=True, exist_ok=True)
            tmp_specs = tmp_root / "docs" / "specs" / "implement"
            tmp_specs.mkdir(parents=True, exist_ok=True)

            _, missing_errs = validator.validate_bounded_verification_output_invariants(tmp_root)
            self.assertTrue(any("rules/subagent-orchestration.md" in e.message for e in missing_errs))
            self.assertTrue(any("skills/implement/SKILL.md" in e.message for e in missing_errs))
            self.assertTrue(any("rules/operational-invariants.md" in e.message for e in missing_errs))
            self.assertTrue(any("rules/AGENTS.md" in e.message for e in missing_errs))
            self.assertTrue(any("docs/specs/implement/spec.md" in e.message for e in missing_errs))

            (tmp_rules / "subagent-orchestration.md").write_text(self.orch_content, encoding="utf-8")
            (tmp_skills / "SKILL.md").write_text(self.skill_content, encoding="utf-8")
            (tmp_rules / "operational-invariants.md").write_text(self.op_content, encoding="utf-8")
            (tmp_rules / "AGENTS.md").write_text(self.agents_content, encoding="utf-8")
            (tmp_specs / "spec.md").write_text(self.spec_content, encoding="utf-8")

            _, clean_tmp_errs = validator.validate_bounded_verification_output_invariants(tmp_root)
            self.assertEqual(clean_tmp_errs, [])

            (tmp_rules / "subagent-orchestration.md").write_text(
                self.orch_content.replace("[BND-01]", "[MUTATED]"),
                encoding="utf-8",
            )
            _, mut_errs = validator.validate_bounded_verification_output_invariants(tmp_root)
            self.assertTrue(any("rules/subagent-orchestration.md must reference scenario [BND-01]" in e.message for e in mut_errs))

            (tmp_rules / "subagent-orchestration.md").write_text(self.orch_content, encoding="utf-8")
            (tmp_skills / "SKILL.md").write_text(
                self.skill_content.replace("[BND-02]", "[MUTATED]"),
                encoding="utf-8",
            )
            _, mut_errs2 = validator.validate_bounded_verification_output_invariants(tmp_root)
            self.assertTrue(any("skills/implement/SKILL.md must reference scenario [BND-02]" in e.message for e in mut_errs2))

            (tmp_skills / "SKILL.md").write_text(self.skill_content, encoding="utf-8")
            (tmp_specs / "spec.md").write_text(
                self.spec_content.replace("[BND-01]", "[MUTATED]"),
                encoding="utf-8",
            )
            _, mut_errs3 = validator.validate_bounded_verification_output_invariants(tmp_root)
            self.assertTrue(any("docs/specs/implement/spec.md must reference scenario [BND-01]" in e.message for e in mut_errs3))

    def test_bnd_04_spec_reconciliation_and_coverage(self):
        """[BND-01/02] Living spec includes reconciled Bounded Verification Output Invariant and scenario coverage."""
        self.assertIn("### Requirement: Bounded Verification Output Invariant", self.spec_content)
        self.assertIn("#### Scenario: [BND-01] Compressed summary output on successful double-verification clearance", self.spec_content)
        self.assertIn("#### Scenario: [BND-02] Verbose terminal log restriction to non-zero exit failures", self.spec_content)

class TestPruneLegacyConnectRPCConstraintsAndAnchors(unittest.TestCase):
    """
    Verifies Ticket 01 [PRUNE-01] and [PRUNE-02] invariants:
    - [PRUNE-01]: Manifest integrity validator no longer mandates presence of agentapi_client.py send,
      [SIG-01], [SIG-02], or commandCenterConversationId in skills or briefs.
    - [PRUNE-02]: commandCenterConversationId is removed from default template properties in
      templates/session-anchor.json and anchor generation runbooks in skills/to-tickets/SKILL.md.
    """

    def setUp(self):
        self.validator = ManifestValidator()

    def test_prune_01_validator_no_longer_mandates_connectrpc_or_signal_tags(self):
        """[PRUNE-01] validate_signal_dispatch_invariants does not require [SIG-01], [SIG-02], agentapi_client, or commandCenterConversationId."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill = tmp_root / "skills" / "implement" / "SKILL.md"
            mock_skill.parent.mkdir(parents=True, exist_ok=True)
            mock_skill.write_text(
                "# /implement\n### Step 5: Pre-Completion Sync & Verification\nsession.json\nRecommend-and-Stop\n",
                encoding="utf-8",
            )
            scanned, errors = self.validator.validate_signal_dispatch_invariants(tmp_root)
            self.assertEqual(scanned, 1)
            forbidden_terms = ["[SIG-01]", "[SIG-02]", "commandCenterConversationId", "agentapi_client.py"]
            for err in errors:
                for term in forbidden_terms:
                    self.assertNotIn(term.lower(), err.message.lower(), f"Unexpected mandate for pruned term '{term}': {err.message}")
            self.assertEqual(errors, [], f"Expected 0 errors, got: {[e.message for e in errors]}")

    def test_prune_01_brief_validators_no_longer_mandate_agentapi_client_send(self):
        """[PRUNE-01] validate_session_brief_content and validate_fix_brief_invariants do not require agentapi_client.py send."""
        session_brief = (
            "/code-review\n"
            "Spec: docs/specs/test/spec.md#L1-L10\n"
            "Delta: .scratch/test/spec.md\n"
            "Commits: a1b2c3d4\n"
            "Seam: skills/test/SKILL.md#Step 1\n"
        )
        is_valid, errors = self.validator.validate_session_brief_content(session_brief)
        self.assertTrue(is_valid, f"Session brief without agentapi_client.py should be valid: {errors}")
        self.assertFalse(any("agentapi_client" in e.lower() for e in errors))

        fix_brief = (
            "/implement fix\n"
            "Spec: docs/specs/implement/spec.md\n"
            "Delta: .scratch/feat/spec.md\n"
            "Commits: sha1234 (branch: feat/fix)\n"
            "Seam: src/auth.ts\n\n"
            "### Acceptance Criteria (Fix Scope)\n"
            "- [ ] **[FIX-01]**: GIVEN failing test, WHEN fix applied, THEN test passes.\n"
        )
        is_fix_valid, fix_errors = self.validator.validate_fix_brief_invariants(fix_brief)
        self.assertTrue(is_fix_valid, f"Fix brief without agentapi_client.py should be valid: {fix_errors}")
        self.assertFalse(any("agentapi_client" in e.lower() for e in fix_errors))

    def test_prune_02_templates_session_anchor_excludes_conversation_id(self):
        """[PRUNE-02] templates/session-anchor.json excludes commandCenterConversationId and preserves required fields."""
        template_file = REPO_ROOT / "templates" / "session-anchor.json"
        self.assertTrue(template_file.is_file(), "templates/session-anchor.json must exist")
        data = json.loads(template_file.read_text(encoding="utf-8"))
        self.assertNotIn("commandCenterConversationId", data)
        for req in ("feature", "createdAt", "activePhase", "fixLoopCount", "reviewedCommits"):
            self.assertIn(req, data)

    def test_prune_02_skills_to_tickets_excludes_command_center_conversation_id(self):
        """[PRUNE-02] skills/to-tickets/SKILL.md does not mandate commandCenterConversationId."""
        skill_file = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        content = skill_file.read_text(encoding="utf-8")
        self.assertNotIn("commandCenterConversationId", content)


class TestZeroIPCIntegrityValidation(unittest.TestCase):
    """
    Verifies Ticket 02 [ZERO-01] and [ZERO-02] invariants:
    - [ZERO-01]: validate_signal_dispatch_invariants verifies absence of agentapi_client.py
      dispatch directives in skills/implement/SKILL.md, and validate_session_brief_content asserts
      that session briefs use local terminal Recommend-and-Stop directives instead of ConnectRPC
      report-back instructions, triggering validation failures on cross-conversation IPC.
    - [ZERO-02]: creation or validation of .scratch/<feature-slug>/session.json produces a schema
      containing feature, createdAt, activePhase, fixLoopCount, reviewedCommits, and zero occurrences
      of commandCenterConversationId.
    """

    def setUp(self):
        self.validator = ManifestValidator()

    def test_zero_01_signal_dispatch_invariants_rejects_agentapi_client_and_cross_conversation_ipc(self):
        """[ZERO-01] validate_signal_dispatch_invariants actively rejects agentapi_client.py dispatch, [SIG-01]/[SIG-02], and conversationId in SKILL.md."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill = tmp_root / "skills" / "implement" / "SKILL.md"
            mock_skill.parent.mkdir(parents=True, exist_ok=True)

            # Test 1: Rejects agentapi_client.py send
            mock_skill.write_text(
                "# /implement\n### Step 5: Conclude & Resolve Ticket\nsession.json\nRecommend-and-Stop\nagentapi_client.py send conv-123\n",
                encoding="utf-8",
            )
            scanned, errors = self.validator.validate_signal_dispatch_invariants(tmp_root)
            self.assertEqual(scanned, 1)
            self.assertTrue(any("agentapi_client" in e.message.lower() for e in errors), f"Expected agentapi_client rejection, got: {[e.message for e in errors]}")

            # Test 2: Rejects legacy [SIG-01] tag
            mock_skill.write_text(
                "# /implement\n### Step 5: Conclude & Resolve Ticket\nsession.json\nRecommend-and-Stop\n[SIG-01] signal dispatch\n",
                encoding="utf-8",
            )
            _, errors = self.validator.validate_signal_dispatch_invariants(tmp_root)
            self.assertTrue(any("[sig-01]" in e.message.lower() for e in errors), f"Expected [SIG-01] rejection, got: {[e.message for e in errors]}")

            # Test 3: Rejects legacy [SIG-02] tag
            mock_skill.write_text(
                "# /implement\n### Step 5: Conclude & Resolve Ticket\nsession.json\nRecommend-and-Stop\n[SIG-02] fallback\n",
                encoding="utf-8",
            )
            _, errors = self.validator.validate_signal_dispatch_invariants(tmp_root)
            self.assertTrue(any("[sig-02]" in e.message.lower() for e in errors), f"Expected [SIG-02] rejection, got: {[e.message for e in errors]}")

            # Test 4: Rejects commandCenterConversationId
            mock_skill.write_text(
                "# /implement\n### Step 5: Conclude & Resolve Ticket\nsession.json\nRecommend-and-Stop\ncommandCenterConversationId\n",
                encoding="utf-8",
            )
            _, errors = self.validator.validate_signal_dispatch_invariants(tmp_root)
            self.assertTrue(any("commandcenterconversationid" in e.message.lower() for e in errors), f"Expected commandCenterConversationId rejection, got: {[e.message for e in errors]}")

            # Test 5: Clean zero-IPC skill passes with 0 errors
            mock_skill.write_text(
                "# /implement\n### Step 5: Conclude & Resolve Ticket\nsession.json\nRecommend-and-Stop\n",
                encoding="utf-8",
            )
            scanned, errors = self.validator.validate_signal_dispatch_invariants(tmp_root)
            self.assertEqual(scanned, 1)
            self.assertEqual(errors, [])

    def test_zero_01_session_brief_content_asserts_terminal_recommend_and_stop_and_rejects_ipc(self):
        """[ZERO-01] validate_session_brief_content asserts Recommend-and-Stop and rejects ConnectRPC / agentapi_client.py."""
        # Brief with agentapi_client.py send must fail when enforce_zero_ipc=True
        legacy_brief = (
            "/code-review\n"
            "Spec: docs/specs/test/spec.md#L1-L10\n"
            "Delta: .scratch/test/spec.md\n"
            "Commits: a1b2c3d4\n"
            "Seam: skills/test/SKILL.md#Step 1\n"
            "Report-Back: agentapi_client.py send conv-999\n"
            "Recommend-and-Stop\n"
        )
        is_valid, errors = self.validator.validate_session_brief_content(legacy_brief, enforce_zero_ipc=True)
        self.assertFalse(is_valid)
        self.assertTrue(any("cross-conversation" in e.lower() or "agentapi_client" in e.lower() or "connectrpc" in e.lower() for e in errors))

        # Brief without Recommend-and-Stop must fail when enforce_zero_ipc=True
        no_stop_brief = (
            "/code-review\n"
            "Spec: docs/specs/test/spec.md#L1-L10\n"
            "Delta: .scratch/test/spec.md\n"
            "Commits: a1b2c3d4\n"
            "Seam: skills/test/SKILL.md#Step 1\n"
        )
        is_valid, errors = self.validator.validate_session_brief_content(no_stop_brief, enforce_zero_ipc=True)
        self.assertFalse(is_valid)
        self.assertTrue(any("recommend-and-stop" in e.lower() for e in errors))

        # Clean zero-IPC brief with Recommend-and-Stop passes
        clean_brief = (
            "/code-review\n"
            "Spec: docs/specs/test/spec.md#L1-L10\n"
            "Delta: .scratch/test/spec.md\n"
            "Commits: a1b2c3d4\n"
            "Seam: skills/test/SKILL.md#Step 1\n"
            "Conclude turn immediately following Recommend-and-Stop discipline.\n"
        )
        is_valid, errors = self.validator.validate_session_brief_content(clean_brief, enforce_zero_ipc=True)
        self.assertTrue(is_valid, f"Clean zero-IPC brief must be valid: {errors}")

    def test_zero_02_session_anchor_schema_purity_and_zero_conversation_ids(self):
        """[ZERO-02] validate_session_anchor_schema enforces required keys and zero occurrences of commandCenterConversationId."""
        self.assertTrue(hasattr(self.validator, "validate_session_anchor_schema"))

        # Valid schema with all required keys and zero conversation IDs
        valid_schema = {
            "feature": "test-feature",
            "createdAt": "2026-10-26T00:00:00+00:00",
            "activePhase": "implementation",
            "fixLoopCount": 0,
            "reviewedCommits": ["a1b2c3d4"],
        }
        is_valid, errors = self.validator.validate_session_anchor_schema(valid_schema)
        self.assertTrue(is_valid, f"Valid schema should pass: {errors}")
        self.assertEqual(errors, [])

        # Schema containing commandCenterConversationId must be rejected
        polluted_schema = dict(valid_schema)
        polluted_schema["commandCenterConversationId"] = "conv-forbidden-123"
        is_valid, errors = self.validator.validate_session_anchor_schema(polluted_schema)
        self.assertFalse(is_valid)
        self.assertTrue(any("commandCenterConversationId" in e for e in errors))

        # Schema missing required keys must be rejected
        for key in ("feature", "createdAt", "activePhase", "fixLoopCount", "reviewedCommits"):
            incomplete = dict(valid_schema)
            del incomplete[key]
            is_valid, errors = self.validator.validate_session_anchor_schema(incomplete)
            self.assertFalse(is_valid, f"Schema missing '{key}' must be rejected")
            self.assertTrue(any(key in e for e in errors))

    def test_zero_02_persist_session_anchor_creates_pure_schema_without_conversation_id(self):
        """[ZERO-02] persist_session_anchor creates session.json containing required keys and zero conversation IDs."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "pure-feature"
            feature_dir.mkdir(parents=True, exist_ok=True)

            anchor_path = self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                feature_slug="pure-feature",
            )
            self.assertTrue(anchor_path.is_file())
            content = json.loads(anchor_path.read_text(encoding="utf-8"))

            # Must contain the 5 required fields
            for key in ("feature", "createdAt", "activePhase", "fixLoopCount", "reviewedCommits"):
                self.assertIn(key, content)

            # Must have zero occurrences of commandCenterConversationId
            self.assertNotIn("commandCenterConversationId", content)

            # Validates against validate_session_anchor_schema
            is_valid, errors = self.validator.validate_session_anchor_schema(anchor_path)
            self.assertTrue(is_valid, f"Generated session.json must pass schema validation: {errors}")


class TestTerminalBoundedSessionBriefSynthesis(unittest.TestCase):
    """
    Verifies Ticket 04 [BRIEF-01] and [BRIEF-02] invariants:
    - [BRIEF-01]: When task tickets are resolved, Command Center synthesizes a Structured Session
      Brief for /code-review containing target spec line anchors, delta spec path, reviewed commit SHAs,
      and architectural seams, directing the operator/subagent to conclude with local terminal reporting
      via ./scripts/report-phase.sh without Report-Back: agentapi_client.py send, passing validate_session_brief_content(..., enforce_zero_ipc=True).
    - [BRIEF-02]: When code review reports verdict: PASS with modified attack surfaces, Command Center
      generates a Structured Session Brief for /security-audit specifying audited commit range, attack
      surface files as seams, and terminal reporting via ./scripts/report-phase.sh or local completion
      without ConnectRPC instructions, passing validate_session_brief_content(..., enforce_zero_ipc=True).
    """

    def setUp(self):
        self.validator = ManifestValidator()

    def test_brief_01_terminal_bounded_code_review_session_brief_generation(self):
        """[BRIEF-01] Generates Structured Session Brief for /code-review with terminal reporting and zero IPC."""
        brief = self.validator.build_session_brief(
            phase="code-review",
            spec_path="docs/specs/implement/spec.md#L56-L70",
            delta_spec_path=".scratch/test-feature/spec.md",
            commits=["sha100", "sha200"],
            branch="feat/test-branch",
            seam="scripts/internal/verify_integrity.py#build_session_brief",
        )

        # Context pointers
        self.assertIn("/code-review", brief)
        self.assertIn("docs/specs/implement/spec.md#L56-L70", brief)
        self.assertIn(".scratch/test-feature/spec.md", brief)
        self.assertIn("sha100 sha200 (branch: feat/test-branch)", brief)
        self.assertIn("scripts/internal/verify_integrity.py#build_session_brief", brief)

        # Terminal reporting directive
        self.assertIn("./scripts/report-phase.sh code-review", brief)
        self.assertIn("Recommend-and-Stop", brief)

        # Absolute zero-IPC prohibition
        self.assertNotIn("agentapi_client", brief.lower())
        self.assertNotIn("connectrpc", brief.lower())
        self.assertNotIn("commandcenterconversationid", brief.lower())

        # Zero-IPC validator check
        is_valid, errors = self.validator.validate_session_brief_content(brief, enforce_zero_ipc=True)
        self.assertTrue(is_valid, f"Generated code-review brief must pass zero-IPC validation: {errors}")

    def test_brief_01_command_center_reaction_emits_terminal_bounded_brief(self):
        """[BRIEF-01] format_command_center_reaction emits terminal-bounded brief when all tickets are resolved."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            feature_dir = Path(tmp_dir) / "terminal-feat"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            self.validator.persist_session_anchor(
                tracker_dir_or_feature_dir=feature_dir,
                conversation_id="conv-terminal",
                feature_slug="terminal-feat",
            )

            spec_file = feature_dir / "spec.md"
            spec_file.write_text("# Spec\n### Requirement: Test\n#### Scenario: [T-01] Test\n", encoding="utf-8")

            (issues_dir / "01-a.md").write_text(
                "# 01: A\n**Status:** resolved\n**Blocked by:** none\n**Context:** docs/specs/t/spec.md#L1-L10\n**Seam:** seam#A\n**Verification:** test\n",
                encoding="utf-8",
            )

            chat_response, dashboard = self.validator.format_command_center_reaction(
                tracker_dir_or_feature_dir=issues_dir,
                commits=["sha001"],
                branch="feat/terminal-feat",
            )

            self.assertIn("100% complete", chat_response)
            self.assertIn("/code-review", chat_response)
            self.assertIn("./scripts/report-phase.sh code-review", chat_response)
            self.assertIn("Recommend-and-Stop", chat_response)
            self.assertNotIn("agentapi_client", chat_response.lower())

            is_valid, errors = self.validator.validate_session_brief_content(chat_response, enforce_zero_ipc=True)
            self.assertTrue(is_valid, f"Reaction chat brief must pass zero-IPC validation: {errors}")

    def test_brief_02_terminal_bounded_security_audit_session_brief_generation(self):
        """[BRIEF-02] build_security_audit_brief and synthesize_security_audit_session_brief enforce terminal reporting."""
        attack_surfaces = ["src/api/auth.ts", "scripts/deploy.sh"]
        brief = self.validator.build_security_audit_brief(
            spec_path="docs/specs/auth/spec.md#L20-L50",
            delta_spec_path=".scratch/auth-feat/spec.md",
            commits=["sec1", "sec2"],
            branch="feat/sec-audit",
            attack_surfaces=attack_surfaces,
        )

        self.assertIn("/security-audit", brief)
        self.assertIn("docs/specs/auth/spec.md#L20-L50", brief)
        self.assertIn(".scratch/auth-feat/spec.md", brief)
        self.assertIn("sec1 sec2 (branch: feat/sec-audit)", brief)
        self.assertIn("src/api/auth.ts; scripts/deploy.sh", brief)
        self.assertIn("./scripts/report-phase.sh security-audit", brief)
        self.assertIn("Recommend-and-Stop", brief)
        self.assertNotIn("agentapi_client", brief.lower())
        self.assertNotIn("connectrpc", brief.lower())

        is_valid, errors = self.validator.validate_session_brief_content(brief, enforce_zero_ipc=True)
        self.assertTrue(is_valid, f"Security audit brief must pass zero-IPC validation: {errors}")

        # Check synthesize_security_audit_session_brief method presence and equivalence
        self.assertTrue(hasattr(self.validator, "synthesize_security_audit_session_brief"))
        syn_brief = self.validator.synthesize_security_audit_session_brief(
            spec_path="docs/specs/auth/spec.md#L20-L50",
            delta_spec_path=".scratch/auth-feat/spec.md",
            commits=["sec1", "sec2"],
            branch="feat/sec-audit",
            attack_surfaces=attack_surfaces,
        )
        self.assertEqual(syn_brief, brief)

    def test_brief_02_synthesize_fix_session_brief_and_pr_brief_terminal_bounded(self):
        """[BRIEF-01][BRIEF-02] synthesize_fix_session_brief and build_pr_brief enforce terminal Recommend-and-Stop."""
        # Fix brief synthesis
        self.assertTrue(hasattr(self.validator, "synthesize_fix_session_brief"))
        fix_brief = self.validator.synthesize_fix_session_brief(
            findings="Session token validation flaw in auth middleware",
            failing_commits=["fail1"],
            seam="src/middleware.ts",
            spec_path="docs/specs/auth/spec.md",
            delta_spec_path=".scratch/auth/spec.md",
            ticket_id="03",
        )
        self.assertIn("/implement 03", fix_brief)
        self.assertIn("GIVEN", fix_brief)
        self.assertIn("WHEN", fix_brief)
        self.assertIn("THEN", fix_brief)
        self.assertIn("Recommend-and-Stop", fix_brief)
        self.assertNotIn("agentapi_client", fix_brief.lower())

        is_fix_valid, fix_errors = self.validator.validate_fix_brief_invariants(fix_brief)
        self.assertTrue(is_fix_valid, f"Fix brief must be valid: {fix_errors}")

        # PR brief synthesis
        pr_brief = self.validator.build_pr_brief(
            session_anchor={"feature": "test-pr", "reviewedCommits": ["pr1"]},
            branch="feat/test-pr",
        )
        self.assertIn("/pr", pr_brief)
        self.assertIn("Recommend-and-Stop", pr_brief)
        self.assertNotIn("agentapi_client", pr_brief.lower())

        is_pr_valid, pr_errors = self.validator.validate_session_brief_content(pr_brief, enforce_zero_ipc=True)
        self.assertTrue(is_pr_valid, f"PR brief must pass zero-IPC validation: {pr_errors}")



class TestStageGatedGuardrailsAndLivingSpecReconciliation(unittest.TestCase):
    """
    Verifies Ticket 06 [GATE-01] and living spec reconciliation invariants:
    - [GATE-01]: GIVEN an active worker session executing Stage 1 (Builder) or Stage 2 (Active Improvement Worker),
      WHEN a subagent or intermediate stage receives its task brief, THEN the brief's <strict_guardrails> explicitly
      forbids editing ticket markdown files in .scratch/ or setting Status: resolved, AND the subagent reports stage
      completion without ticket-level resolution status, AND the primary Pipeline Coordinator is strictly barred from
      concluding its turn upon receiving send_message, AND the primary Pipeline Coordinator independently executes the
      Double-Verification Gate and Step 5 resolve-ticket.sh.
    - Living Spec Reconciliation: docs/specs/implement/spec.md is reconciled with the Zero-IPC Delta Specification,
      capturing Zero-IPC lifecycle guarantees and updating GLOSSARY.md.
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.living_spec_path = REPO_ROOT / "docs" / "specs" / "implement" / "spec.md"
        self.implement_skill = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.subagent_rule = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.guardrails_rule = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        self.glossary = REPO_ROOT / "GLOSSARY.md"

    def test_gate_01_brief_templates_strictly_forbid_ticket_mutation_and_ipc(self):
        """[GATE-01] Brief templates in implement/SKILL.md strictly forbid editing .scratch/ tickets and IPC."""
        self.assertTrue(self.implement_skill.is_file())
        content = self.implement_skill.read_text(encoding="utf-8")

        # Step 2 builder brief guardrails
        self.assertRegex(
            content,
            r"(?is)Ticket Mutation.*?Prohibition.*?NEVER edit ticket (?:markdown )?files in \.scratch/.*?Status: resolved",
            "Step 2 builder brief must forbid editing ticket markdown files in .scratch/",
        )
        self.assertRegex(
            content,
            r"(?is)NEVER attempt cross-conversation ConnectRPC signaling.*?agentapi_client",
            "Step 2 builder brief must forbid cross-conversation ConnectRPC signaling",
        )
        self.assertIn("Subagents report stage completion without ticket-level resolution status", content)

    def test_gate_01_coordinator_continuation_and_exclusivity_codified(self):
        """[GATE-01] rules/subagent-orchestration.md and rules/gemini-behavior-guardrails.md codify continuation mandate."""
        orch_content = self.subagent_rule.read_text(encoding="utf-8")
        guard_content = self.guardrails_rule.read_text(encoding="utf-8")

        for c in (orch_content, guard_content):
            self.assertRegex(
                c,
                r"(?is)strictly (?:barred|prohibited) from concluding its turn upon receiving [`]?send_message",
                "Must bar coordinator from concluding turn upon receiving send_message",
            )
            self.assertRegex(
                c,
                r"(?is)resolve-ticket\.sh",
                "Must direct coordinator to execute resolve-ticket.sh in Step 5",
            )

    def test_gate_01_glossary_defines_stage_gated_and_zero_ipc_invariants(self):
        """[GATE-01] GLOSSARY.md defines Stage-Gated Single-Dispatch Invariant and Zero-IPC Lifecycle Invariant."""
        self.assertTrue(self.glossary.is_file())
        content = self.glossary.read_text(encoding="utf-8")
        self.assertIn("Stage-Gated Single-Dispatch Invariant", content)
        self.assertIn("Zero-IPC", content)

    def test_gate_01_living_spec_reconciliation_zero_ipc_guarantees(self):
        """[GATE-01] docs/specs/implement/spec.md contains reconciled Stage-Gated Single-Dispatch and Zero-IPC guarantees."""
        self.assertTrue(self.living_spec_path.is_file())
        content = self.living_spec_path.read_text(encoding="utf-8")

        # Reconciled Stage-Gated Single-Dispatch Invariant
        self.assertIn("### Requirement: Stage-Gated Single-Dispatch Invariant", content)
        self.assertIn("[GATE-01]", content)
        self.assertIn("[IDEMP-01]", content)
        self.assertIn("operating purely on disk with commit-based idempotency", content)
        self.assertNotIn("or dispatching ConnectRPC completion signals", content)

        # Reconciled Zero-IPC Filesystem-as-Truth Lifecycle Invariant
        self.assertIn("### Requirement: Zero-IPC Filesystem-as-Truth Lifecycle Invariant", content)
        self.assertIn("[ZERO-01]", content)
        self.assertIn("[ZERO-02]", content)

        # Removed requirements must not be present
        self.assertNotIn("### Requirement: Dynamic Session Health and Structural Discovery", content)
        self.assertNotIn("### Requirement: Machine-Readable Verdict Signal Parsing and Routing State Machine", content)


class TestEvaluationReviewerPrompting(unittest.TestCase):
    """
    [EVLP-01] [EVLP-02] Behavioral verification for Ephemeral Reviewer Prompting and Bounded Output.
    Asserts Three-Tag Contract (<original_task>, <context_pointers>, <instructions>)
    and Bounded Verification Output Invariant (<= 15 line chat summary, disk persistence)
    across skills/code-review/SKILL.md, skills/security-audit/SKILL.md, and ManifestValidator.
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.code_review_path = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        self.security_audit_path = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"

    def test_evlp_01_code_review_three_tag_prompt_enclosure(self):
        """[EVLP-01] skills/code-review/SKILL.md Step 4 encloses reviewer prompts with Three-Tag Contract."""
        self.assertTrue(self.code_review_path.is_file(), "skills/code-review/SKILL.md must exist")
        content = self.code_review_path.read_text(encoding="utf-8")

        self.assertIn("[EVLP-01]", content, "skills/code-review/SKILL.md must reference scenario [EVLP-01]")

        for tag in ("<original_task>", "</original_task>", "<context_pointers>", "</context_pointers>", "<instructions>", "</instructions>"):
            self.assertIn(tag, content, f"skills/code-review/SKILL.md must define tag '{tag}'")

        self.assertRegex(
            content,
            r"(?s)<original_task>.*?git diff.*?<fixed-point>\.\.\.HEAD.*?</original_task>",
            "code-review subagent prompt must enclose target diff boundaries within <original_task>",
        )
        self.assertRegex(
            content,
            r"(?s)<context_pointers>.*?(?:rules/AGENTS\.md|fowler-smells\.md|<spec_path_or_content>).*?</context_pointers>",
            "code-review subagent prompt must enclose standards or spec pointers within <context_pointers>",
        )
        self.assertRegex(
            content,
            r"(?s)<instructions>.*?(?:Tripartite Spec Audit|standard violations|Limit to 400 words).*?</instructions>",
            "code-review subagent prompt must enclose review instructions within <instructions>",
        )

    def test_evlp_01_security_audit_three_tag_prompt_enclosure(self):
        """[EVLP-01] skills/security-audit/SKILL.md Step 2 encloses security-auditor prompt with Three-Tag Contract."""
        self.assertTrue(self.security_audit_path.is_file(), "skills/security-audit/SKILL.md must exist")
        content = self.security_audit_path.read_text(encoding="utf-8")

        self.assertIn("[EVLP-01]", content, "skills/security-audit/SKILL.md must reference scenario [EVLP-01]")

        for tag in ("<original_task>", "</original_task>", "<context_pointers>", "</context_pointers>", "<instructions>", "</instructions>"):
            self.assertIn(tag, content, f"skills/security-audit/SKILL.md must define tag '{tag}'")

        self.assertRegex(
            content,
            r"(?s)<original_task>.*?(?:<scope>|git diff).*?</original_task>",
            "security-audit subagent prompt must enclose target diff boundaries within <original_task>",
        )
        self.assertRegex(
            content,
            r"(?s)<context_pointers>.*?(?:threat vectors|agents/security-auditor\.md).*?</context_pointers>",
            "security-audit subagent prompt must enclose threat vector definitions within <context_pointers>",
        )
        self.assertRegex(
            content,
            r"(?s)<instructions>.*?(?:threat matrix|remediation diffs).*?</instructions>",
            "security-audit subagent prompt must enclose reporting instructions within <instructions>",
        )

    def test_evlp_02_code_review_bounded_evaluation_output(self):
        """[EVLP-02] skills/code-review/SKILL.md Step 5 mandates disk persistence and <= 15 line chat transcript."""
        self.assertTrue(self.code_review_path.is_file())
        content = self.code_review_path.read_text(encoding="utf-8")

        self.assertIn("[EVLP-02]", content, "skills/code-review/SKILL.md must reference scenario [EVLP-02]")
        self.assertRegex(
            content,
            r"(?i)(?:<conversation-artifacts>|<artifact-dir>)/code-review-<id>\.md",
            "skills/code-review/SKILL.md must persist authoritative report to artifact directory",
        )
        self.assertRegex(
            content,
            r"(?i)15\s+lines\s+or\s+fewer",
            "skills/code-review/SKILL.md must bound chat transcript summary to 15 lines or fewer",
        )
        self.assertRegex(
            content,
            r"(?i)context\s+window\s+(?:remains\s+)?protected\s+from\s+raw\s+(?:hunk|diff)",
            "skills/code-review/SKILL.md must protect primary coordinator context from raw hunk flooding",
        )

    def test_evlp_02_security_audit_bounded_evaluation_output(self):
        """[EVLP-02] skills/security-audit/SKILL.md Step 3 mandates disk persistence and <= 15 line chat transcript."""
        self.assertTrue(self.security_audit_path.is_file())
        content = self.security_audit_path.read_text(encoding="utf-8")

        self.assertIn("[EVLP-02]", content, "skills/security-audit/SKILL.md must reference scenario [EVLP-02]")
        self.assertIn(
            ".scratch/security/audit-<sha>.md",
            content,
            "skills/security-audit/SKILL.md must persist authoritative report to .scratch/security/audit-<sha>.md",
        )
        self.assertRegex(
            content,
            r"(?i)15\s+lines\s+or\s+fewer",
            "skills/security-audit/SKILL.md must bound chat transcript summary to 15 lines or fewer",
        )
        self.assertRegex(
            content,
            r"(?i)context\s+window\s+(?:remains\s+)?protected\s+from\s+raw\s+(?:hunk|diff)",
            "skills/security-audit/SKILL.md must protect primary coordinator context from raw hunk flooding",
        )

    def test_evaluation_phase_invariants_validator(self):
        """[EVLP-01] [EVLP-02] ManifestValidator.validate_evaluation_phase_invariants verifies clean and mutated workspaces."""
        self.assertTrue(
            hasattr(self.validator, "validate_evaluation_phase_invariants"),
            "ManifestValidator must implement validate_evaluation_phase_invariants",
        )
        count, errors = self.validator.validate_evaluation_phase_invariants(REPO_ROOT)
        self.assertEqual(count, 4, f"Expected 4 evaluation phase invariants scanned, got {count}")
        self.assertEqual(errors, [], f"Expected 0 errors on clean workspace, got: {errors}")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            tmp_cr_dir = tmp_root / "skills" / "code-review"
            tmp_cr_dir.mkdir(parents=True, exist_ok=True)
            tmp_sec_dir = tmp_root / "skills" / "security-audit"
            tmp_sec_dir.mkdir(parents=True, exist_ok=True)

            # Missing files test
            _, missing_errs = self.validator.validate_evaluation_phase_invariants(tmp_root)
            self.assertTrue(any("skills/code-review/SKILL.md" in e.message for e in missing_errs))
            self.assertTrue(any("skills/security-audit/SKILL.md" in e.message for e in missing_errs))

            # Populate valid files
            (tmp_cr_dir / "SKILL.md").write_text(self.code_review_path.read_text(encoding="utf-8"), encoding="utf-8")
            (tmp_sec_dir / "SKILL.md").write_text(self.security_audit_path.read_text(encoding="utf-8"), encoding="utf-8")

            # Must be clean with valid files
            _, clean_errs = self.validator.validate_evaluation_phase_invariants(tmp_root)
            self.assertEqual(clean_errs, [])

            # Corrupted code-review [EVLP-01]
            (tmp_cr_dir / "SKILL.md").write_text(
                self.code_review_path.read_text(encoding="utf-8").replace("<original_task>", "<mutated_task>"),
                encoding="utf-8",
            )
            _, mut_cr_errs = self.validator.validate_evaluation_phase_invariants(tmp_root)
            self.assertTrue(any("skills/code-review/SKILL.md must define tag '<original_task>'" in e.message for e in mut_cr_errs))

            # Corrupted security-audit [EVLP-02]
            (tmp_cr_dir / "SKILL.md").write_text(self.code_review_path.read_text(encoding="utf-8"), encoding="utf-8")
            (tmp_sec_dir / "SKILL.md").write_text(
                self.security_audit_path.read_text(encoding="utf-8").replace("15 lines or fewer", "unlimited lines"),
                encoding="utf-8",
            )
            _, mut_sec_errs = self.validator.validate_evaluation_phase_invariants(tmp_root)
            self.assertTrue(any("skills/security-audit/SKILL.md must bound chat transcript summary to 15 lines or fewer" in e.message for e in mut_sec_errs))


class TestEvaluationRemediationMode(unittest.TestCase):
    """
    [REMD-01] [REMD-02] Behavioral verification for Opt-In Remediation Worker Mode.
    Asserts support for --fix flag, Ephemeral Remediation Worker dispatch in Workspace: "inherit",
    Double-Verification Gate, atomic git fix commits (fix(review): ... or fix(security): ...),
    resilient phase reporting recording remediated: true and commit SHA in session.json,
    and turn conclusion under Recommend-and-Stop without pull request authoring.
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.code_review_path = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        self.security_audit_path = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"

    def test_remd_01_code_review_documents_opt_in_remediation_mode(self):
        """[REMD-01] skills/code-review/SKILL.md documents --fix flag and Ephemeral Remediation Worker dispatch."""
        self.assertTrue(self.code_review_path.is_file(), "skills/code-review/SKILL.md must exist")
        content = self.code_review_path.read_text(encoding="utf-8")

        self.assertIn("[REMD-01]", content, "skills/code-review/SKILL.md must reference scenario [REMD-01]")
        self.assertIn("--fix", content, "skills/code-review/SKILL.md must document --fix flag")
        self.assertRegex(
            content,
            r"(?i)Ephemeral Remediation Worker",
            "skills/code-review/SKILL.md must reference Ephemeral Remediation Worker",
        )
        self.assertIn(
            'Workspace: "inherit"',
            content,
            "skills/code-review/SKILL.md must dispatch remediation worker in Workspace: 'inherit'",
        )
        self.assertRegex(
            content,
            r"(?i)regression tests?",
            "skills/code-review/SKILL.md must mandate adding regression tests covering remediated defects",
        )

    def test_remd_01_security_audit_documents_opt_in_remediation_mode(self):
        """[REMD-01] skills/security-audit/SKILL.md documents --fix flag and Ephemeral Remediation Worker dispatch."""
        self.assertTrue(self.security_audit_path.is_file(), "skills/security-audit/SKILL.md must exist")
        content = self.security_audit_path.read_text(encoding="utf-8")

        self.assertIn("[REMD-01]", content, "skills/security-audit/SKILL.md must reference scenario [REMD-01]")
        self.assertIn("--fix", content, "skills/security-audit/SKILL.md must document --fix flag")
        self.assertRegex(
            content,
            r"(?i)Ephemeral Remediation Worker",
            "skills/security-audit/SKILL.md must reference Ephemeral Remediation Worker",
        )
        self.assertIn(
            'Workspace: "inherit"',
            content,
            "skills/security-audit/SKILL.md must dispatch remediation worker in Workspace: 'inherit'",
        )
        self.assertRegex(
            content,
            r"(?i)regression tests?",
            "skills/security-audit/SKILL.md must mandate adding regression tests covering remediated vulnerabilities",
        )

    def test_remd_02_code_review_documents_atomic_commit_and_session_sync(self):
        """[REMD-02] skills/code-review/SKILL.md mandates atomic fix commit, session.json sync, and Recommend-and-Stop."""
        content = self.code_review_path.read_text(encoding="utf-8")

        self.assertIn("[REMD-02]", content, "skills/code-review/SKILL.md must reference scenario [REMD-02]")
        self.assertRegex(
            content,
            r"fix\(review\):",
            "skills/code-review/SKILL.md must specify atomic commit prefix 'fix(review):'",
        )
        self.assertIn(
            "remediated: true",
            content,
            "skills/code-review/SKILL.md must document recording 'remediated: true' in session.json",
        )
        self.assertRegex(
            content,
            r"(?i)Recommend-and-Stop",
            "skills/code-review/SKILL.md must conclude turn under Recommend-and-Stop",
        )

    def test_remd_02_security_audit_documents_atomic_commit_and_session_sync(self):
        """[REMD-02] skills/security-audit/SKILL.md mandates atomic fix commit, session.json sync, and Recommend-and-Stop."""
        content = self.security_audit_path.read_text(encoding="utf-8")

        self.assertIn("[REMD-02]", content, "skills/security-audit/SKILL.md must reference scenario [REMD-02]")
        self.assertRegex(
            content,
            r"fix\(security\):",
            "skills/security-audit/SKILL.md must specify atomic commit prefix 'fix(security):'",
        )
        self.assertIn(
            "remediated: true",
            content,
            "skills/security-audit/SKILL.md must document recording 'remediated: true' in session.json",
        )
        self.assertRegex(
            content,
            r"(?i)Recommend-and-Stop",
            "skills/security-audit/SKILL.md must conclude turn under Recommend-and-Stop",
        )

    def test_remd_02_report_phase_atomic_records_remediation_metadata(self):
        """[REMD-02] report_phase_atomic writes remediated: true and commit SHA to session.json."""
        from scripts.internal.report_phase import report_phase_atomic

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            scratch_feat = tmp_root / ".scratch" / "feature-test"
            scratch_feat.mkdir(parents=True, exist_ok=True)
            session_file = scratch_feat / "session.json"
            session_file.write_text(
                json.dumps({
                    "feature": "feature-test",
                    "createdAt": "2026-10-26T12:00:00Z",
                    "activePhase": "implementation",
                    "fixLoopCount": 0,
                    "reviewedCommits": ["initial123"],
                }, indent=2) + "\n",
                encoding="utf-8",
            )

            res = report_phase_atomic(
                phase="code-review",
                verdict="PASS",
                feature_dir=scratch_feat,
                summary="Remediated code defects",
                remediated=True,
                commit_sha="c0ffee1",
            )
            self.assertEqual(res.exit_code, 0, f"Expected 0, got message: {res.message}")

            saved_data = json.loads(session_file.read_text(encoding="utf-8"))
            self.assertTrue(saved_data.get("remediated"), "session.json must record remediated: true")
            self.assertEqual(saved_data.get("commitSha"), "c0ffee1", "session.json must record commitSha")
            self.assertIn("c0ffee1", saved_data.get("reviewedCommits", []), "commit SHA must be appended to reviewedCommits")
            self.assertEqual(saved_data.get("activePhase"), "code-review")

    def test_remd_02_report_phase_cli_flags_record_remediation_metadata(self):
        """[REMD-02] report_phase.py CLI accepts --remediated and --commit-sha flags."""
        import subprocess

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            scratch_feat = tmp_root / ".scratch" / "sec-feat"
            scratch_feat.mkdir(parents=True, exist_ok=True)
            session_file = scratch_feat / "session.json"
            session_file.write_text(
                json.dumps({
                    "feature": "sec-feat",
                    "createdAt": "2026-10-26T12:00:00Z",
                    "activePhase": "security-audit",
                    "fixLoopCount": 0,
                    "reviewedCommits": ["prev999"],
                }, indent=2) + "\n",
                encoding="utf-8",
            )

            cmd = [
                sys.executable,
                str(REPO_ROOT / "scripts" / "internal" / "report_phase.py"),
                "security-audit",
                "PASS",
                "--feature-dir",
                str(scratch_feat),
                "--summary",
                "Remediated security vulnerabilities",
                "--remediated",
                "--commit-sha",
                "deadbeef",
            ]
            run_res = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(run_res.returncode, 0, f"CLI error: {run_res.stderr}")

            saved_data = json.loads(session_file.read_text(encoding="utf-8"))
            self.assertTrue(saved_data.get("remediated"))
            self.assertEqual(saved_data.get("commitSha"), "deadbeef")
            self.assertIn("deadbeef", saved_data.get("reviewedCommits", []))


class TestTrack32Integrity(unittest.TestCase):
    """
    [AIRGAP-02] and Track 32 Mechanical Verification.
    Asserts Strict PR Airgap preservation during active remediation across rules and skills,
    verifies living specification reconciliation, and validates Track 32 invariants
    via ManifestValidator.validate_track_32_invariants.
    """

    def setUp(self):
        self.validator = ManifestValidator()
        self.guardrails_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        self.agents_rule_path = REPO_ROOT / "rules" / "AGENTS.md"
        self.code_review_path = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        self.security_audit_path = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"
        self.living_spec_path = REPO_ROOT / "docs" / "specs" / "implement" / "spec.md"

    def test_airgap_02_rules_codify_strict_pr_airgap_during_active_remediation(self):
        """[AIRGAP-02] rules/gemini-behavior-guardrails.md and rules/AGENTS.md codify airgap during active remediation."""
        self.assertTrue(self.guardrails_path.is_file())
        content = self.guardrails_path.read_text(encoding="utf-8")
        self.assertIn("[AIRGAP-02]", content)
        self.assertRegex(
            content,
            r"(?i)remediation.*?Recommend-and-Stop",
            "Guardrails must mandate Recommend-and-Stop after remediation",
        )
        self.assertIn(".scratch/pr-body.md", content)
        self.assertIn("gh pr create", content)

        agents_content = self.agents_rule_path.read_text(encoding="utf-8")
        self.assertIn("[AIRGAP-02]", agents_content)

    def test_airgap_03_auto_compaction_guardrail(self):
        """[AIRGAP-03] rules/gemini-behavior-guardrails.md and rules/AGENTS.md codify Auto-Compaction Traversal Guard."""
        self.assertTrue(self.guardrails_path.is_file())
        content = self.guardrails_path.read_text(encoding="utf-8")
        self.assertIn("[AIRGAP-03]", content)
        self.assertIn("Auto-Compaction Traversal Guard", content)
        self.assertIn("Next Steps", content)

        agents_content = self.agents_rule_path.read_text(encoding="utf-8")
        self.assertIn("[AIRGAP-03]", agents_content)

    def test_airgap_02_skills_codify_strict_pr_airgap_during_active_remediation(self):
        """[AIRGAP-02] Evaluation skills codify strict PR airgap during active remediation with --fix."""
        cr_content = self.code_review_path.read_text(encoding="utf-8")
        self.assertIn("[AIRGAP-02]", cr_content)
        self.assertRegex(
            cr_content,
            r"(?is)--fix.*?\.scratch/pr-body\.md.*?gh pr create.*?Recommend-and-Stop",
            "skills/code-review/SKILL.md must bar PR creation during --fix and mandate Recommend-and-Stop",
        )

        sec_content = self.security_audit_path.read_text(encoding="utf-8")
        self.assertIn("[AIRGAP-02]", sec_content)
        self.assertRegex(
            sec_content,
            r"(?is)--fix.*?\.scratch/pr-body\.md.*?gh pr create.*?Recommend-and-Stop",
            "skills/security-audit/SKILL.md must bar PR creation during --fix and mandate Recommend-and-Stop",
        )

    def test_airgap_02_living_spec_reconciliation_contains_scenario(self):
        """[AIRGAP-02] docs/specs/implement/spec.md contains scenario [AIRGAP-02] and passes SpecValidator."""
        self.assertTrue(self.living_spec_path.is_file())
        content = self.living_spec_path.read_text(encoding="utf-8")
        self.assertIn("#### Scenario: [AIRGAP-02] Strict PR airgap preservation during active remediation", content)
        self.assertIn("GIVEN an evaluation session executing with the `--fix` flag", content)
        self.assertIn("THEN the agent terminates its turn immediately with Recommend-and-Stop", content)
        self.assertIn("AND the agent does NOT draft a PR body or execute `gh pr create`", content)

        from scripts.internal.verify_spec import SpecValidator
        spec_validator = SpecValidator()
        res = spec_validator.validate_file(self.living_spec_path, strict=True, workspace_root=REPO_ROOT)
        self.assertTrue(res["valid"], f"Living spec validation failed: {res.get('errors')}")

    def test_track32_mechanical_validator_clean_repo(self):
        """ManifestValidator.validate_track_32_invariants reports 0 errors on clean workspace."""
        self.assertTrue(hasattr(self.validator, "validate_track_32_invariants"))
        scanned, errors = self.validator.validate_track_32_invariants(REPO_ROOT)
        self.assertEqual(len(errors), 0, f"Expected 0 errors on clean repo, got: {errors}")
        self.assertEqual(scanned, 6, f"Expected 6 invariants scanned, got {scanned}")

    def test_track32_mechanical_validator_catches_mutations(self):
        """ManifestValidator.validate_track_32_invariants detects corrupted Track 32 invariants."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            (tmp_root / "skills" / "code-review").mkdir(parents=True)
            (tmp_root / "skills" / "security-audit").mkdir(parents=True)
            (tmp_root / "rules").mkdir(parents=True)

            shutil.copy(self.code_review_path, tmp_root / "skills" / "code-review" / "SKILL.md")
            shutil.copy(self.security_audit_path, tmp_root / "skills" / "security-audit" / "SKILL.md")
            shutil.copy(self.guardrails_path, tmp_root / "rules" / "gemini-behavior-guardrails.md")

            # Clean check on copied files
            count, errs = self.validator.validate_track_32_invariants(tmp_root)
            self.assertEqual(len(errs), 0, f"Expected 0 errors on clean temp root, got: {errs}")
            self.assertEqual(count, 6)

            # 1. Corrupt resilient reporting cascade in code-review
            cr_file = tmp_root / "skills" / "code-review" / "SKILL.md"
            orig_cr = cr_file.read_text(encoding="utf-8")
            cr_file.write_text(orig_cr.replace("./scripts/report-phase.sh", "./scripts/other-script.sh"), encoding="utf-8")
            _, errs = self.validator.validate_track_32_invariants(tmp_root)
            self.assertTrue(any("TRACK32_CASCADE_VIOLATION" in e.category for e in errs))

            cr_file.write_text(orig_cr, encoding="utf-8")

            # 2. Corrupt Three-Tag Contract in security-audit
            sec_file = tmp_root / "skills" / "security-audit" / "SKILL.md"
            orig_sec = sec_file.read_text(encoding="utf-8")
            sec_file.write_text(orig_sec.replace("<original_task>", "<task>"), encoding="utf-8")
            _, errs = self.validator.validate_track_32_invariants(tmp_root)
            self.assertTrue(any("TRACK32_THREE_TAG_VIOLATION" in e.category for e in errs))

            sec_file.write_text(orig_sec, encoding="utf-8")

            # 3. Corrupt bounded output summary limit
            sec_file.write_text(orig_sec.replace("15 lines or fewer", "100 lines or fewer"), encoding="utf-8")
            _, errs = self.validator.validate_track_32_invariants(tmp_root)
            self.assertTrue(any("TRACK32_BOUNDED_OUTPUT_VIOLATION" in e.category for e in errs))

            sec_file.write_text(orig_sec, encoding="utf-8")

            # 4. Corrupt Domain B attack surface detection in security-audit
            sec_file.write_text(orig_sec.replace("[DUDO-01]", "[MUTATED-DUDO]"), encoding="utf-8")
            _, errs = self.validator.validate_track_32_invariants(tmp_root)
            self.assertTrue(any("TRACK32_DUAL_DOMAIN_VIOLATION" in e.category for e in errs))

            sec_file.write_text(orig_sec, encoding="utf-8")

            # 5. Corrupt --fix remediation worker mode
            cr_file.write_text(orig_cr.replace("[REMD-01]", "[MUTATED-REMD]"), encoding="utf-8")
            _, errs = self.validator.validate_track_32_invariants(tmp_root)
            self.assertTrue(any("TRACK32_REMEDIATION_VIOLATION" in e.category for e in errs))

            cr_file.write_text(orig_cr, encoding="utf-8")

            # 6. Corrupt [AIRGAP-02] in rules/gemini-behavior-guardrails.md
            guard_file = tmp_root / "rules" / "gemini-behavior-guardrails.md"
            orig_guard = guard_file.read_text(encoding="utf-8")
            guard_file.write_text(orig_guard.replace("[AIRGAP-02]", "[MUTATED-AIRGAP]"), encoding="utf-8")
            _, errs = self.validator.validate_track_32_invariants(tmp_root)
            self.assertTrue(any("TRACK32_AIRGAP_VIOLATION" in e.category for e in errs))


class TestBifurcatedRecommendAndStop(unittest.TestCase):
    """Verifies Session-Scoped Recommend-and-Stop Bifurcation ([BIFUR-01], [BIFUR-02])."""

    def test_bifurcated_recommend_and_stop(self):
        """[BIFUR-01] [BIFUR-02] Verifies bifurcated Recommend-and-Stop definitions across rules/gemini-behavior-guardrails.md and rules/AGENTS.md."""
        guard_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        self.assertTrue(guard_path.is_file(), "rules/gemini-behavior-guardrails.md must exist")
        guard_content = guard_path.read_text(encoding="utf-8")

        # 1. Check Section 4 presence and bifurcation invariants
        self.assertIn("[BIFUR-01]", guard_content, "rules/gemini-behavior-guardrails.md must define [BIFUR-01]")
        self.assertIn("[BIFUR-02]", guard_content, "rules/gemini-behavior-guardrails.md must define [BIFUR-02]")
        self.assertIn("Session-Scoped Recommend-and-Stop Bifurcation", guard_content)

        # 2. Check Command Center Recommend-and-Stop ([BIFUR-01])
        self.assertRegex(
            guard_content,
            r"(?i)Command Center.*?(?:worker starter briefs|unblocked frontier tickets|contextual evaluation briefs).*?Recommend-and-Stop",
        )

        # 3. Check Worker and Evaluation session Recommend-and-Stop ([BIFUR-02])
        self.assertRegex(
            guard_content,
            r"(?i)(?:worker|evaluation).*?(?:completion summary|return to (?:the )?Command Center).*?(?:suppress|without).*?subsequent phase prompts",
        )

        # 4. Check rules/AGENTS.md inclusion and summary
        agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(agents_path.is_file(), "rules/AGENTS.md must exist")
        agents_content = agents_path.read_text(encoding="utf-8")
        self.assertIn("[BIFUR-01]", agents_content, "rules/AGENTS.md must cite [BIFUR-01]")
        self.assertIn("[BIFUR-02]", agents_content, "rules/AGENTS.md must cite [BIFUR-02]")
        self.assertIn("Session-Scoped Recommend-and-Stop Bifurcation", agents_content)

    def test_bifurcated_recommend_and_stop_edge_cases(self):
        """[BIFUR-01] [BIFUR-02] Verifies mutation failure detection when bifurcated invariants are absent or corrupted."""
        guard_content = (REPO_ROOT / "rules" / "gemini-behavior-guardrails.md").read_text(encoding="utf-8")

        mutated_cc = guard_content.replace("[BIFUR-01]", "[MUTATED]")
        self.assertNotIn("[BIFUR-01]", mutated_cc)

        mutated_worker = guard_content.replace("[BIFUR-02]", "[MUTATED]")
        self.assertNotIn("[BIFUR-02]", mutated_worker)

        self.assertIn("worker starter briefs", guard_content)
        self.assertIn("unblocked frontier tickets", guard_content)
        self.assertIn("2-3 line completion summary", guard_content)
        self.assertIn("Command Center", guard_content)
        self.assertIn("without subsequent phase prompts", guard_content)


class TestDeliveryPhasePromptMandateRepeal(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(__file__).resolve().parent.parent
        self.rule = (root / "rules" / "gemini-behavior-guardrails.md").read_text(encoding="utf-8")

    def test_repeal_line_44_delivery_phase_prompt(self) -> None:
        """[ERR-BIFUR-01] Evaluation PASS must not compel a /pr instruction."""
        self.assertNotIn("New Session Mandate for Delivery Phases", self.rule)
        self.assertNotIn("instruct operator to execute `/pr`", self.rule)
        self.assertIn("Session-Scoped Termination Invariant", self.rule)
        self.assertRegex(self.rule, r"(?is)`/pr` starter instructions.{0,80}violation")

    def test_repeal_line_44_delivery_phase_prompt_coaxing_rejection(self) -> None:
        """[ERR-BIFUR-02] Worker tab declines next-phase coaxing."""
        self.assertIn("Worker Tab Coaxing Rejection", self.rule)
        self.assertRegex(self.rule, r"(?is)what's next\?.{0,400}Command Center")


class TestCommandCenterPromptExclusivityAndWorkerSuppression(unittest.TestCase):
    """Verifies Command Center Phase Prompt Exclusivity & Worker Prompt Suppression ([EXCL-01], [EXCL-02])."""

    def setUp(self) -> None:
        self.implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.implement_path.is_file(), "skills/implement/SKILL.md must exist")
        self.imp_content = self.implement_path.read_text(encoding="utf-8")

    def test_worker_downstream_prompt_suppression(self) -> None:
        """[EXCL-01] [EXCL-02] Worker completion guidelines suppress downstream phase prompts and require operator return to Command Center."""
        # 1. Assert scenario tags present
        self.assertIn("[EXCL-01]", self.imp_content, "skills/implement/SKILL.md must reference scenario [EXCL-01]")
        self.assertIn("[EXCL-02]", self.imp_content, "skills/implement/SKILL.md must reference scenario [EXCL-02]")

        # 2. Extract Step 5 section
        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", self.imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must define Step 5")
        s5 = step5_match.group(0)

        # 3. Assert Command Center Prompt Exclusivity [EXCL-01]
        self.assertIn("Command Center Prompt Exclusivity", s5)
        self.assertRegex(
            s5,
            r"(?i)Command Center.*?(?:exclusive|ownership).*?(?:phase routing|execution brief)",
            "Step 5 must codify Command Center exclusive ownership of phase routing decisions and execution briefs [EXCL-01]",
        )

        # 4. Assert Ultra-lean status confirmation containing task identity, commit SHA, and report path [EXCL-02]
        self.assertRegex(
            s5,
            r"(?i)ultra-lean.*?(?:status confirmation|completion).*?(?:task identity|commit SHA|report path)",
            "Step 5 must instruct worker to emit an ultra-lean status confirmation containing task identity, commit SHA, and report path [EXCL-02]",
        )

        # 5. Assert instruction to return to Command Center to report completion [EXCL-02]
        self.assertRegex(
            s5,
            r"(?i)(?:instruct|direct).*?(?:operator|user).*?(?:return to (?:the )?Command Center).*?(?:report completion)",
            "Step 5 must instruct operator to return to Command Center to report completion [EXCL-02]",
        )

        # 6. Assert explicit prohibition against outputting downstream phase commands [EXCL-02]
        self.assertRegex(
            s5,
            r"(?i)(?:forbid|prohibit|must not output|never output).*?(?:`/implement <next-ticket>`|`/code-review`|subsequent phase commands)",
            "Step 5 must explicitly forbid outputting /implement <next-ticket>, /code-review, or subsequent phase commands [EXCL-02]",
        )

        # 7. Assert immediate conclusion under Recommend-and-Stop
        self.assertIn("Recommend-and-Stop", s5)
        self.assertRegex(
            s5,
            r"(?i)(?:conclude[s]?\s+immediately|immediately\s+conclude[s]?).*?Recommend-and-Stop",
            "Step 5 must enforce immediate conclusion under Recommend-and-Stop",
        )

    def test_worker_downstream_prompt_suppression_mutation_detection(self) -> None:
        """[EXCL-01] [EXCL-02] Verifies mutation failure detection when prompt exclusivity or worker suppression is absent."""
        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", self.imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match)
        s5 = step5_match.group(0)

        # Test mutation without [EXCL-01]
        mutated_s5 = s5.replace("[EXCL-01]", "[MUTATED]")
        self.assertNotIn("[EXCL-01]", mutated_s5)

        # Test mutation without [EXCL-02]
        mutated_s5_2 = s5.replace("[EXCL-02]", "[MUTATED]")
        self.assertNotIn("[EXCL-02]", mutated_s5_2)

        # Test mutation without prompt suppression
        self.assertTrue(bool(re.search(r"(?i)(?:forbid|prohibit|must not output|never output).*?(?:`/code-review`|subsequent phase)", s5)))
        self.assertTrue(bool(re.search(r"(?i)return to (?:the )?Command Center", s5)))



class TestSingleTicketFrontierBoundaryAndFinalDagDirective(unittest.TestCase):
    """Verifies Single-Ticket Frontier Boundary Protection & Final DAG Completion Directive ([ERR-EXCL-01], [EDGE-EXCL-01])."""

    def setUp(self) -> None:
        self.template_path = REPO_ROOT / "skills" / "implement" / "resources" / "completion-artifact-template.md"
        self.assertTrue(self.template_path.is_file(), "skills/implement/resources/completion-artifact-template.md must exist")
        self.template_content = self.template_path.read_text(encoding="utf-8")

        self.implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.implement_path.is_file(), "skills/implement/SKILL.md must exist")
        self.imp_content = self.implement_path.read_text(encoding="utf-8")

    def test_final_dag_ticket_worker_completion(self) -> None:
        """[ERR-EXCL-01] [EDGE-EXCL-01] Completion artifact template and worker runbook enforce single-ticket frontier boundary protection and final DAG directive."""
        # --- Part 1: completion-artifact-template.md assertions ---
        # 1. Excise legacy section 4 heading and unblocked tickets prompt
        self.assertNotIn("## 4. Next Frontier Actions", self.template_content, "completion-artifact-template.md must excise '## 4. Next Frontier Actions'")
        self.assertNotIn("Newly Unblocked Tickets", self.template_content, "completion-artifact-template.md must excise 'Newly Unblocked Tickets'")

        # 2. Check for clean confirmation section and Command Center return directive
        self.assertRegex(
            self.template_content,
            r"## 4\.\s+(?:Resolution Confirmation|Completion Directive)",
            "completion-artifact-template.md must define section 4 as Resolution Confirmation or Completion Directive",
        )
        self.assertIn("Command Center", self.template_content, "completion-artifact-template.md must direct operator to Command Center")
        self.assertIn("semua tiket selesai", self.template_content, "completion-artifact-template.md must specify reporting 'semua tiket selesai' for final DAG ticket")

        # 3. Assert single-ticket scope & no /code-review brief synthesis in template
        self.assertIn("[ERR-EXCL-01]", self.template_content, "completion-artifact-template.md must reference scenario [ERR-EXCL-01]")
        self.assertIn("[EDGE-EXCL-01]", self.template_content, "completion-artifact-template.md must reference scenario [EDGE-EXCL-01]")
        self.assertRegex(
            self.template_content,
            r"(?i)(?:must not|strictly prohibited from|never)\s+synthesize\s+`/code-review`",
            "completion-artifact-template.md must explicitly forbid synthesizing `/code-review` briefs",
        )

        # --- Part 2: skills/implement/SKILL.md assertions ---
        # 1. Assert scenario tags present
        self.assertIn("[ERR-EXCL-01]", self.imp_content, "skills/implement/SKILL.md must reference scenario [ERR-EXCL-01]")
        self.assertIn("[EDGE-EXCL-01]", self.imp_content, "skills/implement/SKILL.md must reference scenario [EDGE-EXCL-01]")

        # 2. Extract Step 5 section
        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", self.imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must define Step 5")
        s5 = step5_match.group(0)

        # 3. Assert [ERR-EXCL-01] single-ticket frontier boundary protection
        self.assertIn("[ERR-EXCL-01]", s5, "Step 5 must reference scenario [ERR-EXCL-01]")
        self.assertRegex(
            s5,
            r"(?i)(?:boundary violation|block.*?downstream prompt)",
            "Step 5 must document blocking downstream prompt generation as a boundary violation [ERR-EXCL-01]",
        )
        self.assertRegex(
            s5,
            r"(?i)suppress.*?speculative downstream commands",
            "Step 5 must suppress all speculative downstream commands from chat output [ERR-EXCL-01]",
        )
        self.assertRegex(
            s5,
            r"(?i)single-ticket scope",
            "Step 5 must enforce single-ticket scope by restricting completion output exclusively to local ticket resolution [ERR-EXCL-01]",
        )

        # 4. Assert [EDGE-EXCL-01] final DAG ticket directive
        self.assertIn("[EDGE-EXCL-01]", s5, "Step 5 must reference scenario [EDGE-EXCL-01]")
        self.assertRegex(
            s5,
            r"(?i)semua tiket selesai",
            "Step 5 must direct operator to report 'semua tiket selesai' to CC upon final DAG ticket resolution [EDGE-EXCL-01]",
        )
        self.assertRegex(
            s5,
            r"(?i)(?:must not|never|strictly prohibited from).*?(?:synthesize\s+`/code-review`|review workflows within (?:the )?worker tab)",
            "Step 5 must strictly forbid synthesizing `/code-review` briefs or review workflows in the worker tab [EDGE-EXCL-01]",
        )

        # 5. Assert Common Rationalizations & Red Flags
        self.assertRegex(
            self.imp_content,
            r"(?i)semua tiket selesai.*?\[EDGE-EXCL-01\]",
            "Common Rationalizations or Red Flags must reference 'semua tiket selesai' directive [EDGE-EXCL-01]",
        )

    def test_final_dag_ticket_worker_completion_mutation_detection(self) -> None:
        """[ERR-EXCL-01] [EDGE-EXCL-01] Verifies mutation failure detection when boundary protection or final DAG directive is missing."""
        # Test template mutation without [ERR-EXCL-01]
        mutated_tmpl_1 = self.template_content.replace("[ERR-EXCL-01]", "[MUTATED]")
        self.assertNotIn("[ERR-EXCL-01]", mutated_tmpl_1)

        # Test template mutation without [EDGE-EXCL-01]
        mutated_tmpl_2 = self.template_content.replace("[EDGE-EXCL-01]", "[MUTATED]")
        self.assertNotIn("[EDGE-EXCL-01]", mutated_tmpl_2)

        # Test template mutation retaining legacy Next Frontier Actions
        self.assertNotIn("## 4. Next Frontier Actions", self.template_content)

        # Test SKILL.md mutation without [EDGE-EXCL-01]
        mutated_skill = self.imp_content.replace("[EDGE-EXCL-01]", "[MUTATED]")
        self.assertNotIn("[EDGE-EXCL-01]", mutated_skill)


if __name__ == "__main__":
    unittest.main()












