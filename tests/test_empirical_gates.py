"""
Tests for Track 10: Empirical Decision Gates, Anti-Slop Discipline & Adversarial Interrogation.
Validates all Track 10 tickets (01 through 06).
"""

import os
import re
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


class TestEmpiricalQuestionGate(unittest.TestCase):
    """Test suite for Ticket 01: Empirical Question Classification Invariant."""

    def test_behavior_guardrails_section_7(self):
        """Verifies rules/gemini-behavior-guardrails.md has Section 7 with empirical classification."""
        guardrails_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        self.assertTrue(guardrails_path.is_file(), "rules/gemini-behavior-guardrails.md must exist")
        content = guardrails_path.read_text(encoding="utf-8")

        # Must contain Section 7 heading
        self.assertRegex(
            content,
            r"(?m)^##\s+7\.\s+Empirical Question Classification Invariant",
            "rules/gemini-behavior-guardrails.md must include Section 7 'Empirical Question Classification Invariant'",
        )

        # Must mention prohibition of ask_question for empirical facts
        self.assertIn("ask_question", content)
        self.assertTrue(
            "Empirical Fact" in content or "empirical fact" in content.lower(),
            "Must define observable empirical facts",
        )
        self.assertTrue(
            "Subjective" in content or "preference" in content.lower(),
            "Must define subjective preferences",
        )

        # Must mention prototype escalation path (/prototype or prototype-builder)
        self.assertTrue(
            "/prototype" in content or "prototype-builder" in content,
            "Must document autonomous prototype escalation path",
        )

    def test_agents_rule_master_composer_summary(self):
        """Verifies rules/AGENTS.md summarizes the Empirical Question Classification Invariant."""
        agents_rule_file = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(agents_rule_file.is_file(), "rules/AGENTS.md must exist")
        raw_content = agents_rule_file.read_text(encoding="utf-8")

        # Must mention Empirical Question Classification Invariant
        self.assertIn(
            "Empirical Question Classification Invariant",
            raw_content,
            "rules/AGENTS.md must summarize Empirical Question Classification Invariant",
        )

        # Resolved content through Antigravity @[label](path) directives
        full_content = raw_content
        for match in re.finditer(r"@\[[^\]]*\]\(([^)]+)\)", raw_content):
            inc_file = (REPO_ROOT / "rules" / match.group(1)).resolve()
            if inc_file.is_file():
                full_content += "\n" + inc_file.read_text(encoding="utf-8")

        self.assertIn("Empirical Question Classification Invariant", full_content)
        self.assertIn("ask_question", full_content)

    def test_grilling_skill_step_2_classification_gate(self):
        """Verifies skills/grilling/SKILL.md (Step 2) includes empirical classification gate."""
        grilling_path = REPO_ROOT / "skills" / "grilling" / "SKILL.md"
        self.assertTrue(grilling_path.is_file(), "skills/grilling/SKILL.md must exist")
        content = grilling_path.read_text(encoding="utf-8")

        # Must contain Step 2 classification gate
        self.assertTrue(
            re.search(r"###\s+Step 2.*?(Empirical|Classification)", content, re.IGNORECASE) is not None
            or "Empirical Question Classification" in content,
            "skills/grilling/SKILL.md must include Step 2 empirical classification gate",
        )
        self.assertIn("ask_question", content)
        self.assertTrue(
            "/prototype" in content or "prototype" in content.lower(),
            "skills/grilling/SKILL.md must reference prototyping for empirical forks",
        )

    def test_implement_skill_preflight_empirical_verification(self):
        """Verifies skills/implement/SKILL.md preflight verifies technical forks settled by runnable proof."""
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(implement_path.is_file(), "skills/implement/SKILL.md must exist")
        content = implement_path.read_text(encoding="utf-8")

        # Step 1 must have preflight check for empirical verification
        self.assertTrue(
            "Empirical" in content and "runnable proof" in content.lower(),
            "skills/implement/SKILL.md must include pre-flight verification confirming technical forks settled by runnable proof",
        )
        self.assertIn("ask_question", content)


class TestCleanCommentDiscipline(unittest.TestCase):
    """Test suite for Ticket 03: Clean Comment Discipline & Ban on Obvious Comments."""

    def test_typescript_standards_clean_comment_discipline(self):
        """Verifies rules/typescript-standards.md has Section 6 with Clean Comment Discipline."""
        ts_standards = REPO_ROOT / "rules" / "typescript-standards.md"
        self.assertTrue(ts_standards.is_file(), "rules/typescript-standards.md must exist")
        content = ts_standards.read_text(encoding="utf-8")

        # Must have Section 6 on Clean Comment Discipline
        self.assertRegex(
            content,
            r"##\s*6\.\s*Clean Comment Discipline",
            "rules/typescript-standards.md must contain Section 6 ('Clean Comment Discipline')",
        )

        # Must explicitly distinguish What-comments vs Why-comments
        self.assertIn("What-comment", content)
        self.assertIn("Why-comment", content)

        # Must ban redundant syntax-repeating comments
        self.assertTrue(
            any(
                phrase in content.lower()
                for phrase in [
                    "syntax repetition",
                    "repeat syntax",
                    "syntax-repeating",
                    "repeats syntax",
                ]
            ),
            "Section 6 must explicitly ban syntax-repeating comments",
        )

        # Must provide code examples demonstrating bad (What-comment) vs good (Why-comment)
        self.assertIn("```typescript", content)
        self.assertTrue(
            "// ❌" in content and "// ✅" in content,
            "Section 6 must provide bad vs good code examples with // ❌ and // ✅",
        )

    def test_fowler_smells_includes_smell_13(self):
        """Verifies skills/code-review/resources/fowler-smells.md includes Smell #13."""
        fowler_file = (
            REPO_ROOT / "skills" / "code-review" / "resources" / "fowler-smells.md"
        )
        self.assertTrue(
            fowler_file.is_file(),
            "skills/code-review/resources/fowler-smells.md must exist",
        )
        content = fowler_file.read_text(encoding="utf-8")

        # Must include Smell #13: Redundant / Obvious Comments
        self.assertRegex(
            content,
            r"###\s*13\.\s*(Redundant\s*/\s*)?Obvious Comments",
            "fowler-smells.md must include Smell #13 ('Redundant / Obvious Comments')",
        )

        # Must describe detection criteria (What-comments vs Why-comments) and remedy
        self.assertTrue(
            "what" in content.lower() and "why" in content.lower(),
            "Smell #13 must contrast 'what' comments with 'why' comments",
        )
        self.assertIn("Remedy", content)

        # Must include code example
        self.assertIn("```typescript", content)

    def test_code_reviewer_axis_a_inspects_smell_13(self):
        """Verifies agents/code-reviewer.md Axis A inspects diffs for Smell #13."""
        reviewer_file = REPO_ROOT / "agents" / "code-reviewer.md"
        self.assertTrue(reviewer_file.is_file(), "agents/code-reviewer.md must exist")
        content = reviewer_file.read_text(encoding="utf-8")

        # Must mention Smell #13 or Obvious Comments in Axis A
        self.assertIn(
            "Obvious Comments",
            content,
            "agents/code-reviewer.md Axis A must evaluate diffs against Smell #13 (Obvious Comments)",
        )
        self.assertTrue(
            "13" in content or "Smell #13" in content,
            "agents/code-reviewer.md must reference 13 code smells or Smell #13",
        )


class TestAttackThePremiseCircuitBreaker(unittest.TestCase):
    """Test suite for Ticket 02: Attack the Premise Circuit Breaker."""

    def test_diagnosing_bugs_skill_phase_2_and_3_circuit_breaker(self):
        """Verifies skills/diagnosing-bugs/SKILL.md Phase 2 and 3 include Attack the Premise circuit breaker."""
        skill_file = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"
        self.assertTrue(skill_file.is_file(), "skills/diagnosing-bugs/SKILL.md must exist")
        content = skill_file.read_text(encoding="utf-8")

        # Must mention Attack the Premise Circuit Breaker
        self.assertIn("Attack the Premise", content)

        # Phase 2 must reference premise examination when isolating load-bearing elements
        phase_2_match = re.search(r"##\s+Phase 2:.*?(?=##\s+Phase 3:)", content, re.DOTALL)
        self.assertIsNotNone(phase_2_match, "Must have Phase 2 section")
        phase_2_text = phase_2_match.group(0)
        self.assertTrue(
            "premise" in phase_2_text.lower() or "load-bearing" in phase_2_text.lower(),
            "Phase 2 must examine assumptions behind load-bearing elements",
        )

        # Phase 3 must define the 2-failure circuit breaker
        phase_3_match = re.search(r"##\s+Phase 3:.*?(?=##\s+Phase 4:)", content, re.DOTALL)
        self.assertIsNotNone(phase_3_match, "Must have Phase 3 section")
        phase_3_text = phase_3_match.group(0)
        self.assertIn("Attack the Premise", phase_3_text)
        self.assertTrue(
            "2 consecutive" in phase_3_text or "two consecutive" in phase_3_text,
            "Phase 3 must mandate halting after 2 consecutive failures",
        )
        self.assertIn("<shared_premise>", phase_3_text)
        self.assertIn("</shared_premise>", phase_3_text)
        self.assertIn("<falsification_test>", phase_3_text)
        self.assertIn("</falsification_test>", phase_3_text)

        # Phase 3 or Phase 5 must prohibit 3rd patch attempt
        self.assertTrue(
            "third patch" in content.lower() or "3rd patch" in content.lower() or "third attempt" in content.lower(),
            "Must strictly prohibit a third patch attempt before falsifying shared premise",
        )

        # Common Rationalizations must include the circuit breaker
        rationalizations_match = re.search(r"##\s+Common Rationalizations.*?(?=##\s+Red Flags)", content, re.DOTALL)
        self.assertIsNotNone(rationalizations_match, "Must have Common Rationalizations section")
        self.assertIn("premise", rationalizations_match.group(0).lower())

        # Red flags must include circuit breaker violation
        red_flags_match = re.search(r"##\s+Red Flags.*", content, re.DOTALL)
        self.assertIsNotNone(red_flags_match, "Must have Red Flags section")
        self.assertTrue(
            "premise" in red_flags_match.group(0).lower() or "consecutive" in red_flags_match.group(0).lower(),
            "Red Flags must include violating circuit breaker / failing to falsify premise",
        )

    def test_bug_diagnoser_agent_system_prompt_circuit_breaker(self):
        """Verifies agents/bug-diagnoser.md system prompt enforces circuit breaker and XML schema."""
        agent_file = REPO_ROOT / "agents" / "bug-diagnoser.md"
        self.assertTrue(agent_file.is_file(), "agents/bug-diagnoser.md must exist")
        content = agent_file.read_text(encoding="utf-8")

        # Must mention Attack the Premise Circuit Breaker
        self.assertIn("Attack the Premise", content)

        # Must enforce halting on 2 consecutive test failures
        self.assertTrue(
            "2 consecutive" in content or "two consecutive" in content,
            "agents/bug-diagnoser.md must enforce halting on 2 consecutive failures",
        )

        # Must mandate XML schema tags
        self.assertIn("<shared_premise>", content)
        self.assertIn("</shared_premise>", content)
        self.assertIn("<falsification_test>", content)
        self.assertIn("</falsification_test>", content)

        # Must prohibit third patch attempt until falsified
        self.assertTrue(
            "third" in content.lower() or "3rd" in content.lower() or "prohibit" in content.lower(),
            "agents/bug-diagnoser.md must prohibit premature 3rd patch attempt",
        )

    def test_subagent_orchestration_trigger_c_circuit_breaker(self):
        """Verifies rules/subagent-orchestration.md Trigger C references Attack the Premise circuit breaker."""
        orch_file = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(orch_file.is_file(), "rules/subagent-orchestration.md must exist")
        content = orch_file.read_text(encoding="utf-8")

        # Trigger C section must reference circuit breaker
        trigger_c_match = re.search(r"###\s+Trigger C:.*?(?=###\s+Trigger D:)", content, re.DOTALL)
        self.assertIsNotNone(trigger_c_match, "Must have Trigger C section")
        trigger_c_text = trigger_c_match.group(0)
        self.assertIn("Attack the Premise", trigger_c_text)
        self.assertTrue(
            "<shared_premise>" in trigger_c_text or "shared_premise" in trigger_c_text or "shared premise" in trigger_c_text.lower(),
            "Trigger C must reference shared premise isolation",
        )


class TestSubtractBeforeAddSlicing(unittest.TestCase):
    """Test suite for Ticket 04: Subtract-Before-Add Step in Task Graph Slicing."""

    def test_to_tickets_core_invariants_subtract_before_add(self):
        """Verifies skills/to-tickets/SKILL.md defines Subtract-Before-Add invariant."""
        to_tickets_path = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        self.assertTrue(to_tickets_path.is_file(), "skills/to-tickets/SKILL.md must exist")
        content = to_tickets_path.read_text(encoding="utf-8")

        # Must mention Subtract-Before-Add in Core Invariants
        self.assertIn("Subtract-Before-Add", content)
        self.assertTrue(
            "[PRUNE]" in content or "[SUBTRACT]" in content,
            "skills/to-tickets/SKILL.md must specify [PRUNE] or [SUBTRACT] prefix",
        )
        self.assertTrue(
            "dead code" in content.lower() or "unreferenced exports" in content.lower(),
            "Must specify pruning dead code or unreferenced exports",
        )
        self.assertTrue(
            "reduced baseline" in content.lower() or "cleaner, reduced baseline" in content.lower() or "cleaner base" in content.lower(),
            "Must specify verifying cleaner, reduced baseline",
        )

    def test_to_tickets_dag_and_examples_include_prune(self):
        """Verifies skills/to-tickets/SKILL.md includes PRUNE in runbook steps or DAG examples."""
        to_tickets_path = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        self.assertTrue(to_tickets_path.is_file(), "skills/to-tickets/SKILL.md must exist")
        content = to_tickets_path.read_text(encoding="utf-8")

        # Step 1 or Step 2 or DAG diagram must include PRUNE
        self.assertTrue(
            "[PRUNE]" in content or "PRUNE" in content,
            "skills/to-tickets/SKILL.md must reference PRUNE in runbook steps or DAG examples",
        )

    def test_implement_skill_prune_ticket_execution_and_reduced_baseline(self):
        """Verifies skills/implement/SKILL.md Step 1 handles [PRUNE] tickets and enforces dead-code verification."""
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(implement_path.is_file(), "skills/implement/SKILL.md must exist")
        content = implement_path.read_text(encoding="utf-8")

        # Step 1 must have explicit handling for [PRUNE] / [SUBTRACT] tickets
        self.assertTrue(
            "[PRUNE]" in content or "[SUBTRACT]" in content or "PRUNE" in content,
            "skills/implement/SKILL.md Step 1 must explicitly document [PRUNE] ticket verification",
        )
        self.assertTrue(
            "dead code" in content.lower() or "unreferenced" in content.lower(),
            "skills/implement/SKILL.md must practice dead code verification",
        )

        # Common Rationalizations or Red Flags must reference dead code / PRUNE
        self.assertTrue(
            "prune" in content.lower() or "dead code" in content.lower() or "subtract" in content.lower(),
            "skills/implement/SKILL.md rationalizations or red flags must cover dead code pruning",
        )


class TestAdversarialInterrogationProtocol(unittest.TestCase):
    """Test suite for Ticket 05: Adversarial Interrogation Protocol in Design Swarms."""

    def test_subagent_orchestration_trigger_e_adversarial_protocol(self):
        """Verifies rules/subagent-orchestration.md Trigger E defines Adversarial Interrogation Protocol."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        content = orch_path.read_text(encoding="utf-8")

        # Must contain Trigger E section with Adversarial Interrogation Protocol
        self.assertIn("Trigger E:", content)
        self.assertIn("Two-Pass Adversarial Interrogation Protocol", content)
        self.assertIn("Pass 1 (Concurrent Generation)", content)
        self.assertIn("Pass 2 (Adversarial Cross-Critique)", content)

        # Must mandate compiling a debate matrix before ask_question
        self.assertIn("Debate Matrix", content)
        self.assertIn("ask_question", content)

    def test_agents_master_composer_summarizes_adversarial_protocol(self):
        """Verifies rules/AGENTS.md summarizes Adversarial Interrogation Protocol."""
        agents_rule = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(agents_rule.is_file(), "rules/AGENTS.md must exist")
        content = agents_rule.read_text(encoding="utf-8")

        self.assertIn("Adversarial Interrogation Protocol", content)

    def test_design_explorer_subagent_system_prompt_adversarial_lifecycle(self):
        """Verifies agents/design-explorer.md documents Pass 1 and Pass 2 lifecycle."""
        agent_path = REPO_ROOT / "agents" / "design-explorer.md"
        self.assertTrue(agent_path.is_file(), "agents/design-explorer.md must exist")
        content = agent_path.read_text(encoding="utf-8")

        self.assertIn("Pass 1: Author Independent Interface Proposal", content)
        self.assertIn("Pass 2: Adversarial Cross-Critique", content)
        self.assertIn("Edge-Case Vulnerabilities", content)
        self.assertIn("Hidden Cognitive Load", content)
        self.assertIn("Leaky Abstractions", content)
        self.assertIn("PASS_2_CRITIQUE", content)

    def test_codebase_design_skill_and_reference_adversarial_workflow(self):
        """Verifies skills/codebase-design/SKILL.md and reference document cross-examination workflow."""
        skill_path = REPO_ROOT / "skills" / "codebase-design" / "SKILL.md"
        self.assertTrue(skill_path.is_file(), "skills/codebase-design/SKILL.md must exist")
        content = skill_path.read_text(encoding="utf-8")

        self.assertIn("Adversarial Interrogation Protocol", content)
        self.assertIn("Pass 2", content)
        self.assertIn("Debate Matrix", content)

        ref_path = REPO_ROOT / "skills" / "codebase-design" / "references" / "DESIGN-IT-TWICE.md"
        self.assertTrue(ref_path.is_file(), "DESIGN-IT-TWICE.md reference must exist")
        ref_content = ref_path.read_text(encoding="utf-8")

        self.assertIn("Adversarial Interrogation Protocol", ref_content)
        self.assertIn("Debate Matrix", ref_content)

    def test_adversarial_critique_structured_brief_tags(self):
        """Verifies Trigger E prompt structure enforces Structured Subagent Brief tags."""
        orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        content = orch_path.read_text(encoding="utf-8")

        trigger_e_match = re.search(r"###\s+Trigger E:.*?(?=###\s+Trigger F:)", content, re.DOTALL)
        self.assertIsNotNone(trigger_e_match, "Must have Trigger E section")
        trigger_e_text = trigger_e_match.group(0)

        self.assertIn("<role_and_objective>", trigger_e_text)
        self.assertIn("<context_pointers>", trigger_e_text)
        self.assertIn("<verification_gate>", trigger_e_text)
        self.assertIn("<completion_protocol>", trigger_e_text)


class TestTrack10IntegrityValidator(unittest.TestCase):
    """Test suite for Ticket 06: Track 10 Verification Suite & Mechanical Integrity Hardening."""

    def test_validate_track_10_invariants_real_repo(self):
        """Verifies validate_track_10_invariants passes with 0 errors on real repo."""
        validator = ManifestValidator()
        count, errors = validator.validate_track_10_invariants(REPO_ROOT)
        self.assertEqual(count, 5, "Must validate 5 Track 10 invariants")
        self.assertEqual(errors, [], f"Expected 0 errors on real repo, got: {errors}")

    def test_validate_track_10_empirical_gate_missing(self):
        """Verifies failure when rules/gemini-behavior-guardrails.md is missing Section 7."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir()
            (rules_dir / "gemini-behavior-guardrails.md").write_text("# Guardrails\nNo section 7\n", encoding="utf-8")
            count, errors = validator.validate_track_10_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "TRACK10_EMPIRICAL_GATE_VIOLATION" for e in errors),
                "Must report TRACK10_EMPIRICAL_GATE_VIOLATION when Section 7 is missing",
            )

    def test_validate_track_10_circuit_breaker_missing(self):
        """Verifies failure when skills/diagnosing-bugs/SKILL.md is missing Attack the Premise."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir()
            (rules_dir / "gemini-behavior-guardrails.md").write_text(
                "## 7. Empirical Question Classification Invariant\nask_question\nObservable Empirical Fact vs Subjective\n/prototype\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_10_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "TRACK10_CIRCUIT_BREAKER_VIOLATION" for e in errors),
                "Must report TRACK10_CIRCUIT_BREAKER_VIOLATION when diagnosing-bugs skill is missing",
            )

    def test_validate_track_10_clean_comment_missing(self):
        """Verifies failure when rules/typescript-standards.md is missing Section 6."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir()
            (rules_dir / "gemini-behavior-guardrails.md").write_text(
                "## 7. Empirical Question Classification Invariant\nask_question\nObservable Empirical Fact vs Subjective\n/prototype\n",
                encoding="utf-8",
            )
            skills_dir = tmp_root / "skills"
            bugs_dir = skills_dir / "diagnosing-bugs"
            bugs_dir.mkdir(parents=True)
            (bugs_dir / "SKILL.md").write_text(
                "Attack the Premise\n2 consecutive\n<shared_premise>\n<falsification_test>\nthird patch\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_10_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "TRACK10_CLEAN_COMMENT_VIOLATION" for e in errors),
                "Must report TRACK10_CLEAN_COMMENT_VIOLATION when typescript-standards.md is missing",
            )

    def test_validate_track_10_subtract_before_add_missing(self):
        """Verifies failure when skills/to-tickets/SKILL.md is missing Subtract-Before-Add."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir()
            (rules_dir / "gemini-behavior-guardrails.md").write_text(
                "## 7. Empirical Question Classification Invariant\nask_question\nObservable Empirical Fact vs Subjective\n/prototype\n",
                encoding="utf-8",
            )
            (rules_dir / "typescript-standards.md").write_text(
                "## 6. Clean Comment Discipline\nWhat-comment vs Why-comment\nsyntax repetition\n// ❌\n// ✅\n",
                encoding="utf-8",
            )
            skills_dir = tmp_root / "skills"
            bugs_dir = skills_dir / "diagnosing-bugs"
            bugs_dir.mkdir(parents=True)
            (bugs_dir / "SKILL.md").write_text(
                "Attack the Premise\n2 consecutive\n<shared_premise>\n<falsification_test>\nthird patch\n",
                encoding="utf-8",
            )
            fowler_dir = skills_dir / "code-review" / "resources"
            fowler_dir.mkdir(parents=True)
            (fowler_dir / "fowler-smells.md").write_text(
                "### 13. Obvious Comments\nwhat vs why\nRemedy\n```typescript\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_10_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "TRACK10_SUBTRACT_BEFORE_ADD_VIOLATION" for e in errors),
                "Must report TRACK10_SUBTRACT_BEFORE_ADD_VIOLATION when to-tickets skill is missing",
            )

    def test_validate_track_10_adversarial_interrogation_missing(self):
        """Verifies failure when rules/subagent-orchestration.md is missing Adversarial Interrogation Protocol."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir()
            (rules_dir / "gemini-behavior-guardrails.md").write_text(
                "## 7. Empirical Question Classification Invariant\nask_question\nObservable Empirical Fact vs Subjective\n/prototype\n",
                encoding="utf-8",
            )
            (rules_dir / "typescript-standards.md").write_text(
                "## 6. Clean Comment Discipline\nWhat-comment vs Why-comment\nsyntax repetition\n// ❌\n// ✅\n",
                encoding="utf-8",
            )
            (rules_dir / "subagent-orchestration.md").write_text(
                "### Trigger C\nAttack the Premise\n### Trigger E\nSingle design\n",
                encoding="utf-8",
            )
            skills_dir = tmp_root / "skills"
            bugs_dir = skills_dir / "diagnosing-bugs"
            bugs_dir.mkdir(parents=True)
            (bugs_dir / "SKILL.md").write_text(
                "Attack the Premise\n2 consecutive\n<shared_premise>\n<falsification_test>\nthird patch\n",
                encoding="utf-8",
            )
            fowler_dir = skills_dir / "code-review" / "resources"
            fowler_dir.mkdir(parents=True)
            (fowler_dir / "fowler-smells.md").write_text(
                "### 13. Obvious Comments\nwhat vs why\nRemedy\n```typescript\n",
                encoding="utf-8",
            )
            to_tickets_dir = skills_dir / "to-tickets"
            to_tickets_dir.mkdir(parents=True)
            (to_tickets_dir / "SKILL.md").write_text(
                "Subtract-Before-Add\n[PRUNE]\ndead code\nreduced baseline\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_10_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "TRACK10_ADVERSARIAL_INTERROGATION_VIOLATION" for e in errors),
                "Must report TRACK10_ADVERSARIAL_INTERROGATION_VIOLATION when Trigger E lacks Adversarial Interrogation Protocol",
            )


if __name__ == "__main__":
    unittest.main()


