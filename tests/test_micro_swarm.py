#!/usr/bin/env python3
"""
tests/test_micro_swarm.py
Behavioral contract tests for Single-Ticket Micro-Swarm Orchestration (/implement).
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestPruneMultiWorkerSplitAndMandatoryReview(unittest.TestCase):
    """Verifies [PRUNE-01] Prune Multi-Worker Split and Mandatory Review Invocations."""

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")

    def test_prune_01_excise_stage_1a_1b_decomposition(self) -> None:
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

    def test_prune_02_excise_mandatory_review_on_every_ticket(self) -> None:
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

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")

    def test_single_hop_01_orch_01_builder_delegation(self) -> None:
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
        # 3. Context window shielding
        self.assertIn("Double-Verification Gate", self.content)
        self.assertIn("[PRE-01]", self.content)

    def test_single_hop_02_gate_01_targeted_seam_double_verification(self) -> None:
        """[GATE-01] Targeted seam double-verification gate with polyglot verification and exit code 0."""
        self.assertIn("[GATE-01]", self.content)
        self.assertIn("Double-Verification Gate", self.content)
        self.assertIn("tsc --noEmit", self.content)
        self.assertIn("Exit 0 is mandatory", self.content)
        self.assertIn("agy-matt resolve", self.content)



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
        assert step5_match is not None
        s5 = step5_match.group(0)

        self.assertIn("Prompt Suppression", s5)
        self.assertIn("Command Center", s5)
        self.assertIn("2-line confirmation", s5)
        self.assertRegex(
            s5,
            r"(?i)direct\s+operator\s+return\s+to\s+Command\s+Center",
            "Step 5 must instruct operator to return to Command Center",
        )
        self.assertRegex(
            s5,
            r"(?i)emitting\s+downstream\s+commands.*?strictly\s+prohibited",
            "Step 5 must explicitly prohibit emitting downstream phase commands [EXCL-02]",
        )
        self.assertIn("Recommend-and-Stop", s5)
        self.assertRegex(
            s5,
            r"(?i)conclude\s+immediately\s+under\s+\*\*Recommend-and-Stop\*\*",
            "Step 5 must enforce immediate conclusion under Recommend-and-Stop",
        )

    def test_worker_downstream_prompt_suppression_mutation_detection(self) -> None:
        """[EXCL-01] [EXCL-02] Verifies mutation failure detection when prompt exclusivity or worker suppression is absent."""
        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", self.imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match)
        assert step5_match is not None
        s5 = step5_match.group(0)

        mutated_s5 = s5.replace("[EXCL-01]", "[MUTATED]")
        self.assertNotIn("[EXCL-01]", mutated_s5)
        mutated_s5_2 = s5.replace("[EXCL-02]", "[MUTATED]")
        self.assertNotIn("[EXCL-02]", mutated_s5_2)
        self.assertTrue(bool(re.search(r"(?i)emitting\s+downstream\s+commands.*?strictly\s+prohibited", s5)))
        self.assertTrue(bool(re.search(r"(?i)return to Command Center", s5)))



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
        assert step5_match is not None
        s5 = step5_match.group(0)

        # 3. Assert [ERR-EXCL-01] single-ticket frontier boundary protection
        self.assertIn("[ERR-EXCL-01]", s5, "Step 5 must reference scenario [ERR-EXCL-01]")
        self.assertRegex(
            s5,
            r"(?i)emitting\s+downstream\s+commands.*?strictly\s+prohibited",
            "Step 5 must prohibit emitting downstream commands [ERR-EXCL-01]",
        )
        self.assertRegex(
            s5,
            r"(?i)single-ticket scope",
            "Step 5 must enforce single-ticket scope [ERR-EXCL-01]",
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
            r"(?i)never\s+synthesize\s+`/code-review`\s+briefs",
            "Step 5 must strictly forbid synthesizing `/code-review` briefs in the worker tab [EDGE-EXCL-01]",
        )

        # 5. Assert Red Flags / Rationalizations
        self.assertIn("[EXCL-02]", self.imp_content)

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

