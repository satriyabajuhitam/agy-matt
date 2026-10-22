"""
Tests for Track 8: Agent Prompting & Swarm UX Ergonomics.
Covers Ticket 01 (Starter Prompt Templates & Runbook Handoffs),
Ticket 02 (Structured Subagent Brief), Ticket 03 (Prompt Engineering Discipline),
and Ticket 04 (Verification & Integrity).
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
    LinkIntegrityValidator,
    ManifestValidator,
    ValidationError,
)


class TestStarterPromptTemplates(unittest.TestCase):
    """Test suite for Ticket 01: Ticket-Centric Metadata & Excision of Legacy Starter Prompts (ADR 0015)."""

    def test_ticket_template_local_metadata_contracts(self):
        """[TC-01] Local ticket template promotes execution contracts to first-class Markdown key-values."""
        template_file = (
            REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-local.md"
        )
        self.assertTrue(
            template_file.is_file(),
            "skills/to-tickets/resources/ticket-template-local.md must exist",
        )
        content = template_file.read_text(encoding="utf-8")

        self.assertIn("**Status:**", content)
        self.assertIn("**Blocked by:**", content)
        self.assertIn("**Context:**", content)
        self.assertIn("**Seam:**", content)
        self.assertIn("**Verification:**", content)
        self.assertIn("**Guardrails:**", content)
        self.assertIn("#Lxx-Lyy", content)

    def test_ticket_template_local_excision_of_starter_prompt(self):
        """[TC-02] Local ticket template completely excises legacy starter prompt section and /implement code block."""
        template_file = (
            REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-local.md"
        )
        content = template_file.read_text(encoding="utf-8")

        self.assertNotIn(
            "## Ready-to-Run Starter Prompt",
            content,
            "ticket-template-local.md must not include '## Ready-to-Run Starter Prompt' heading",
        )
        self.assertNotIn(
            "/implement",
            content,
            "ticket-template-local.md must not contain /implement invocation block",
        )

    def test_ticket_template_github_metadata_contracts(self):
        """[TC-01] GitHub ticket template promotes execution contracts to first-class Markdown key-values."""
        template_file = (
            REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-github.md"
        )
        self.assertTrue(
            template_file.is_file(),
            "skills/to-tickets/resources/ticket-template-github.md must exist",
        )
        content = template_file.read_text(encoding="utf-8")

        self.assertIn("**Status:**", content)
        self.assertIn("**Blocked by:**", content)
        self.assertIn("**Context:**", content)
        self.assertIn("**Seam:**", content)
        self.assertIn("**Verification:**", content)
        self.assertIn("**Guardrails:**", content)

    def test_ticket_template_github_excision_of_starter_prompt(self):
        """[TC-02] GitHub ticket template completely excises legacy starter prompt section and /implement code block."""
        template_file = (
            REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-github.md"
        )
        content = template_file.read_text(encoding="utf-8")

        self.assertNotIn(
            "## Ready-to-Run Starter Prompt",
            content,
            "ticket-template-github.md must not include '## Ready-to-Run Starter Prompt' heading",
        )
        self.assertNotIn(
            "/implement",
            content,
            "ticket-template-github.md must not contain /implement invocation block",
        )

    def test_to_tickets_skill_zero_click_push(self):
        skill_file = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        self.assertTrue(skill_file.is_file(), "skills/to-tickets/SKILL.md must exist")
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn(
            "Zero-Click Push",
            content,
            "skills/to-tickets/SKILL.md must mandate the Zero-Click Push Invariant",
        )
        self.assertTrue(
            "Ready-to-Run Starter Prompt" in content
            or "ready-to-run starter prompt" in content.lower(),
            "skills/to-tickets/SKILL.md must mention ready-to-run starter prompts",
        )
        # Check Step 3 and Step 5 inclusion
        self.assertIn("Step 3:", content)
        self.assertIn("Step 5:", content)

    def test_implement_skill_frontier_handoff(self):
        skill_file = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(skill_file.is_file(), "skills/implement/SKILL.md must exist")
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn(
            "Command Center session",
            content,
            "skills/implement/SKILL.md completion steps must direct developer back to Command Center session",
        )
        self.assertIn(
            "No Downstream Prompt Generation",
            content,
            "skills/implement/SKILL.md must prohibit generating downstream prompts in worker session",
        )
        self.assertIn(
            "Report-Back Instruction",
            content,
            "skills/implement/SKILL.md must specify report-back instruction to Command Center",
        )

    def test_code_review_skill_completion_handoff(self):
        skill_file = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        self.assertTrue(skill_file.is_file(), "skills/code-review/SKILL.md must exist")
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn(
            "/pr",
            content,
            "skills/code-review/SKILL.md must include starter prompt for /pr",
        )
        self.assertIn(
            "/security-audit",
            content,
            "skills/code-review/SKILL.md must include starter prompt for /security-audit --staged",
        )


class TestStructuredSubagentBrief(unittest.TestCase):
    """Test suite for Ticket 02: Structured Subagent Brief & Swarm Orchestration Contract."""

    def test_subagent_orchestration_brief_schema(self):
        rules_file = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(rules_file.is_file(), "rules/subagent-orchestration.md must exist")
        content = rules_file.read_text(encoding="utf-8")

        # Must define the 6-field Structured Subagent Brief schema with XML tags
        tags = [
            "<role_and_objective>",
            "</role_and_objective>",
            "<context_pointers>",
            "</context_pointers>",
            "<architectural_seam>",
            "</architectural_seam>",
            "<verification_gate>",
            "</verification_gate>",
            "<strict_guardrails>",
            "</strict_guardrails>",
            "<completion_protocol>",
            "</completion_protocol>",
        ]
        for tag in tags:
            self.assertIn(
                tag,
                content,
                f"rules/subagent-orchestration.md must define '{tag}' semantic tag",
            )

    def test_subagent_orchestration_triggers_briefs(self):
        rules_file = REPO_ROOT / "rules" / "subagent-orchestration.md"
        content = rules_file.read_text(encoding="utf-8")

        # Triggers A through H must be defined
        triggers = [
            "Trigger A: Multi-Ticket Implementation",
            "Trigger B: Code Review & Pre-Merge Audit",
            "Trigger C: Tough Bugs, Race Conditions, & Regressions",
            "Trigger D: External Fact-Finding & API Discovery",
            "Trigger E: Module Deepening & Alternative Interfaces",
            "Trigger F: Throwaway Spikes & Runnable Proof",
            "Trigger G: Inbound Issue & External PR Triage",
            "Trigger H: Pre-PR Attack Surface Security Gate",
        ]
        for trigger in triggers:
            self.assertIn(
                trigger,
                content,
                f"rules/subagent-orchestration.md must contain '{trigger}'",
            )

        # Trigger A must contain explicit structured brief tags
        self.assertIn("<role_and_objective>", content)
        self.assertIn("<context_pointers>", content)
        self.assertIn("<architectural_seam>", content)
        self.assertIn("<verification_gate>", content)
        self.assertIn("<strict_guardrails>", content)
        self.assertIn("<completion_protocol>", content)

    def test_implement_spec_skill_dispatch_brief_example(self):
        skill_file = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.assertTrue(skill_file.is_file(), "skills/implement-spec/SKILL.md must exist")
        content = skill_file.read_text(encoding="utf-8")

        # Must contain explicit runnable examples of the 6-field brief
        self.assertIn(
            "<role_and_objective>",
            content,
            "skills/implement-spec/SKILL.md must show <role_and_objective> in dispatch example",
        )
        self.assertIn(
            "<context_pointers>",
            content,
            "skills/implement-spec/SKILL.md must show <context_pointers> in dispatch example",
        )
        self.assertIn(
            "<architectural_seam>",
            content,
            "skills/implement-spec/SKILL.md must show <architectural_seam> in dispatch example",
        )
        self.assertIn(
            "<verification_gate>",
            content,
            "skills/implement-spec/SKILL.md must show <verification_gate> in dispatch example",
        )
        self.assertIn(
            "<strict_guardrails>",
            content,
            "skills/implement-spec/SKILL.md must show <strict_guardrails> in dispatch example",
        )
        self.assertIn(
            "<completion_protocol>",
            content,
            "skills/implement-spec/SKILL.md must show <completion_protocol> in dispatch example",
        )

    def test_implement_spec_skill_review_starter_prompt(self):
        skill_file = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        content = skill_file.read_text(encoding="utf-8")

        # Step 5 must generate ready-to-run starter prompt for /code-review
        self.assertIn(
            "/code-review",
            content,
            "skills/implement-spec/SKILL.md must generate starter prompt for /code-review",
        )
        self.assertIn(
            "--spec",
            content,
            "skills/implement-spec/SKILL.md starter prompt must pass --spec",
        )
        self.assertIn(
            "Ready-to-Run Starter Prompt",
            content,
            "skills/implement-spec/SKILL.md must have Ready-to-Run Starter Prompt section or block",
        )


class TestPromptEngineeringDiscipline(unittest.TestCase):
    """Test suite for Ticket 03: Prompt Engineering Discipline & Meta-Engineering Documentation."""

    def test_prompt_engineering_discipline_rule_exists_and_content(self):
        rule_file = REPO_ROOT / "rules" / "prompt-engineering-discipline.md"
        self.assertTrue(
            rule_file.is_file(),
            "rules/prompt-engineering-discipline.md must exist",
        )
        content = rule_file.read_text(encoding="utf-8")

        # Concrete instructions for semantic XML tagging
        self.assertIn("Semantic XML", content)
        self.assertIn("<objective>", content)
        self.assertIn("<context>", content)
        self.assertIn("<constraints>", content)
        self.assertIn("<instruction>", content)
        self.assertIn("<verification>", content)

        # Positive behavioral steering
        self.assertIn("Positive", content)
        self.assertIn("Negation Trap", content)

        # Context-load budgeting
        self.assertIn("Context-Load", content)
        self.assertIn("No-Op", content)

        # Chain-of-thought elicitation
        self.assertIn("Chain-of-Thought", content)

    def test_agents_master_composer_includes_prompt_engineering_rule(self):
        composer_file = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(composer_file.is_file(), "rules/AGENTS.md must exist")
        content = composer_file.read_text(encoding="utf-8")

        # Dynamic Antigravity include directive @[...](...prompt-engineering-discipline.md)
        self.assertTrue(
            re.search(
                r"@\[.*?\]\(\.?/?prompt-engineering-discipline\.md\)",
                content,
            ),
            "rules/AGENTS.md must include rules/prompt-engineering-discipline.md via Antigravity include directive",
        )

    def test_writing_for_agents_prompt_engineering_section(self):
        skill_file = REPO_ROOT / "skills" / "writing-for-agents" / "SKILL.md"
        self.assertTrue(skill_file.is_file(), "skills/writing-for-agents/SKILL.md must exist")
        content = skill_file.read_text(encoding="utf-8")

        # Dedicated section on Prompt Engineering for Agents & Subagents
        self.assertIn(
            "Prompt Engineering for Agents & Subagents",
            content,
            "skills/writing-for-agents/SKILL.md must contain dedicated Prompt Engineering for Agents & Subagents section",
        )
        self.assertIn(
            "Command Center",
            content,
            "skills/writing-for-agents/SKILL.md must explain Command Center vs. Worker session model",
        )
        self.assertIn(
            "Worker Session",
            content,
            "skills/writing-for-agents/SKILL.md must explain Worker session hygiene",
        )
        self.assertIn(
            "Structured Subagent Brief",
            content,
            "skills/writing-for-agents/SKILL.md must document Structured Subagent Brief contract",
        )
        self.assertIn(
            "Anti-Pattern",
            content,
            "skills/writing-for-agents/SKILL.md must provide patterns and anti-patterns",
        )


class TestVerificationAndIntegrity(unittest.TestCase):
    """Test suite for Ticket 04: Mechanical Validator Enhancement & Regression Test Suite."""

    def test_validate_ticket_templates_real_repo(self):
        validator = ManifestValidator()
        count, errors = validator.validate_ticket_templates(
            REPO_ROOT / "skills" / "to-tickets" / "resources"
        )
        self.assertEqual(count, 2, "Must validate 2 ticket templates")
        self.assertEqual(errors, [], f"Expected 0 errors on real repo, got: {errors}")

    def test_validate_ticket_templates_missing_metadata(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "ticket-template-local.md").write_text(
                "# Ticket\n**Status:** ready\n**Blocked by:** None\n",
                encoding="utf-8",
            )
            (tmp_path / "ticket-template-github.md").write_text(
                "## Parent\n**Context:** .scratch/spec.md\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_ticket_templates(tmp_path)
            self.assertTrue(
                any(e.category == "TEMPLATE_MISSING_METADATA" for e in errors),
                "Must report TEMPLATE_MISSING_METADATA when execution contract keys are absent",
            )

    def test_validate_ticket_templates_legacy_starter_prompt_heading(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            template_with_legacy = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** spec.md#L1-L10\n"
                "**Seam:** seam.py\n"
                "**Verification:** test.py\n"
                "**Guardrails:** none\n\n"
                "## Ready-to-Run Starter Prompt\n"
            )
            (tmp_path / "ticket-template-local.md").write_text(template_with_legacy, encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text(template_with_legacy, encoding="utf-8")
            count, errors = validator.validate_ticket_templates(tmp_path)
            self.assertTrue(
                any(e.category == "TEMPLATE_LEGACY_STARTER_PROMPT" for e in errors),
                "Must report TEMPLATE_LEGACY_STARTER_PROMPT when '## Ready-to-Run Starter Prompt' is present",
            )

    def test_validate_ticket_templates_legacy_implement_code_block(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            template_with_code_block = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** spec.md#L1-L10\n"
                "**Seam:** seam.py\n"
                "**Verification:** test.py\n"
                "**Guardrails:** none\n\n"
                "```markdown\n/implement 01\n```\n"
            )
            (tmp_path / "ticket-template-local.md").write_text(template_with_code_block, encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text(template_with_code_block, encoding="utf-8")
            count, errors = validator.validate_ticket_templates(tmp_path)
            self.assertTrue(
                any(e.category == "TEMPLATE_LEGACY_STARTER_PROMPT" for e in errors),
                "Must report TEMPLATE_LEGACY_STARTER_PROMPT when code block containing /implement is present",
            )

    def test_validate_ticket_templates_empty_file(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "ticket-template-local.md").write_text("", encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text("   \n", encoding="utf-8")
            count, errors = validator.validate_ticket_templates(tmp_path)
            self.assertTrue(
                any(e.category == "TEMPLATE_EMPTY" for e in errors),
                "Must report TEMPLATE_EMPTY when template file is empty",
            )

    def test_validate_ticket_templates_missing_file(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            count, errors = validator.validate_ticket_templates(tmp_path)
            self.assertTrue(
                any(e.category == "TEMPLATE_NOT_FOUND" for e in errors),
                "Must report TEMPLATE_NOT_FOUND when template files do not exist",
            )

    def test_validate_ticket_templates_unbolded_metadata_key(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            template_unbolded = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "Context: spec.md#L1-L10\n"
                "**Seam:** seam.py\n"
                "**Verification:** test.py\n"
                "**Guardrails:** none\n"
            )
            (tmp_path / "ticket-template-local.md").write_text(template_unbolded, encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text(template_unbolded, encoding="utf-8")
            count, errors = validator.validate_ticket_templates(tmp_path)
            self.assertTrue(
                any(e.category == "TEMPLATE_MISSING_METADATA" and "unbolded" in e.message for e in errors),
                "Must report TEMPLATE_MISSING_METADATA with unbolded guidance when key lacks ** formatting",
            )

    def test_validate_ticket_templates_misplaced_colon_metadata_key(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            template_misplaced = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context**: spec.md#L1-L10\n"
                "**Seam:** seam.py\n"
                "**Verification:** test.py\n"
                "**Guardrails:** none\n"
            )
            (tmp_path / "ticket-template-local.md").write_text(template_misplaced, encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text(template_misplaced, encoding="utf-8")
            count, errors = validator.validate_ticket_templates(tmp_path)
            self.assertTrue(
                any(e.category == "TEMPLATE_MISSING_METADATA" and "misplaced colon" in e.message for e in errors),
                "Must report TEMPLATE_MISSING_METADATA with misplaced colon guidance when key is formatted as **Key**:",
            )

    def test_validate_ticket_templates_metadata_in_prose_rejected(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            template_prose = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n\n"
                "In this ticket, refer to **Context:**, **Seam:**, **Verification:**, and **Guardrails:**.\n"
            )
            (tmp_path / "ticket-template-local.md").write_text(template_prose, encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text(template_prose, encoding="utf-8")
            count, errors = validator.validate_ticket_templates(tmp_path)
            self.assertTrue(
                any(e.category == "TEMPLATE_MISSING_METADATA" for e in errors),
                "Must reject prose occurrences of metadata keys when not formatted as line-level key-values",
            )

    def test_validate_ticket_templates_indented_metadata_key(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            template_indented = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "  **Context:** spec.md#L1-L10\n"
                "  **Seam:** seam.py\n"
                "  **Verification:** test.py\n"
                "  **Guardrails:** none\n"
            )
            (tmp_path / "ticket-template-local.md").write_text(template_indented, encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text(template_indented, encoding="utf-8")
            count, errors = validator.validate_ticket_templates(tmp_path)
            self.assertEqual(errors, [], "Must accept valid indented metadata key-values")

    def test_validate_ticket_templates_legacy_starter_prompt_heading_variants(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            variants = [
                "### Ready-to-Run Starter Prompt\n",
                "##  Ready-to-Run Starter Prompt\n",
                "## ready-to-run starter prompt\n",
            ]
            for variant in variants:
                t_content = (
                    "# Ticket\n"
                    "**Status:** ready-for-agent\n"
                    "**Blocked by:** None\n"
                    "**Context:** spec.md#L1-L10\n"
                    "**Seam:** seam.py\n"
                    "**Verification:** test.py\n"
                    "**Guardrails:** none\n\n"
                    + variant
                )
                (tmp_path / "ticket-template-local.md").write_text(t_content, encoding="utf-8")
                (tmp_path / "ticket-template-github.md").write_text(t_content, encoding="utf-8")
                count, errors = validator.validate_ticket_templates(tmp_path)
                self.assertTrue(
                    any(e.category == "TEMPLATE_LEGACY_STARTER_PROMPT" for e in errors),
                    f"Must report TEMPLATE_LEGACY_STARTER_PROMPT for variant: {variant.strip()}",
                )

    def test_validate_ticket_templates_legacy_implement_code_block_variants(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            tilde_block = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** spec.md#L1-L10\n"
                "**Seam:** seam.py\n"
                "**Verification:** test.py\n"
                "**Guardrails:** none\n\n"
                "~~~markdown\n/implement 01\n~~~\n"
            )
            (tmp_path / "ticket-template-local.md").write_text(tilde_block, encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text(tilde_block, encoding="utf-8")
            count, errors = validator.validate_ticket_templates(tmp_path)
            self.assertTrue(
                any(e.category == "TEMPLATE_LEGACY_STARTER_PROMPT" for e in errors),
                "Must report TEMPLATE_LEGACY_STARTER_PROMPT when tilde code block with /implement is present",
            )

    def test_validate_rules_real_repo(self):
        validator = ManifestValidator()
        count, errors = validator.validate_rules(REPO_ROOT / "rules")
        self.assertGreaterEqual(count, 5, "Must validate rules in rules/")
        self.assertEqual(errors, [], f"Expected 0 errors on real repo rules, got: {errors}")

    def test_validate_rules_missing_prompt_engineering_discipline(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text("@[prompt-engineering-discipline](prompt-engineering-discipline.md)\n", encoding="utf-8")
            count, errors = validator.validate_rules(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_NOT_FOUND" for e in errors),
                "Must report RULE_NOT_FOUND when prompt-engineering-discipline.md is missing",
            )

    def test_validate_rules_unreferenced_in_master_composer(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text("# Master Composer\nNo includes here\n", encoding="utf-8")
            (tmp_path / "prompt-engineering-discipline.md").write_text("# Prompt Engineering\nContent\n", encoding="utf-8")
            count, errors = validator.validate_rules(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_UNREFERENCED_IN_MASTER_COMPOSER" for e in errors),
                "Must report RULE_UNREFERENCED_IN_MASTER_COMPOSER when not included in AGENTS.md",
            )

    def test_validate_rules_broken_include_target(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text("@[prompt-engineering-discipline](prompt-engineering-discipline.md)\n@[ghost](ghost-rule.md)\n", encoding="utf-8")
            (tmp_path / "prompt-engineering-discipline.md").write_text("# Prompt Engineering\nContent\n", encoding="utf-8")
            count, errors = validator.validate_rules(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_INCLUDE_TARGET_NOT_FOUND" for e in errors),
                "Must report RULE_INCLUDE_TARGET_NOT_FOUND when included rule file does not exist",
            )

    def test_structured_brief_field_extraction(self):
        brief_text = """
<role_and_objective>
Implement ticket 04-verification-and-integrity.md adhering to TDD.
</role_and_objective>

<context_pointers>
- Ticket: .scratch/track-8/issues/04.md
- Spec: .scratch/track-8/spec.md#L136-L160
</context_pointers>

<architectural_seam>
Zero-dependency Python integrity validator and test runner
</architectural_seam>

<verification_gate>
./scripts/verify-plugin-integrity.sh --run-tests
</verification_gate>

<strict_guardrails>
Follow TDD Red-Green-Refactor, zero external dependencies, no lazy truncation.
</strict_guardrails>

<completion_protocol>
Report via send_message: status (COMPLETED), worktree branch ref, commit SHA, and verification output.
</completion_protocol>
        """
        tag_names = [
            "role_and_objective",
            "context_pointers",
            "architectural_seam",
            "verification_gate",
            "strict_guardrails",
            "completion_protocol",
        ]
        extracted = {}
        for tag in tag_names:
            pattern = rf"<{tag}>\s*(.*?)\s*</{tag}>"
            match = re.search(pattern, brief_text, re.DOTALL)
            self.assertIsNotNone(match, f"Must extract tag <{tag}>")
            extracted[tag] = match.group(1).strip()
            self.assertTrue(len(extracted[tag]) > 0, f"Tag <{tag}> must not be empty")

        self.assertEqual(len(extracted), 6)

    def test_track_8_markdown_links_and_anchors(self):
        validator = LinkIntegrityValidator()
        track_8_files = [
            REPO_ROOT / "rules" / "prompt-engineering-discipline.md",
            REPO_ROOT / "docs" / "adr" / "0007-agent-prompting-discipline-and-swarm-ux-ergonomics.md",
            REPO_ROOT / "skills" / "writing-for-agents" / "SKILL.md",
            REPO_ROOT / "skills" / "to-tickets" / "SKILL.md",
            REPO_ROOT / "skills" / "implement" / "SKILL.md",
            REPO_ROOT / "skills" / "implement-spec" / "SKILL.md",
            REPO_ROOT / "skills" / "code-review" / "SKILL.md",
        ]
        total_links = 0
        all_errors = []
        for f in track_8_files:
            self.assertTrue(f.is_file(), f"Track 8 target file {f} must exist")
            link_count, errors = validator.validate_file(f, REPO_ROOT)
            total_links += link_count
            all_errors.extend(errors)

        self.assertGreater(total_links, 0, "Must validate at least 1 link across Track 8 files")
        self.assertEqual(all_errors, [], f"Expected 0 broken links in Track 8 files, got: {all_errors}")


class TestIntelligentTicketIngestion(unittest.TestCase):
    """Test suite for Ticket 02: Engine Shorthand Resolution and Ticket Metadata Ingestion ([ING-01], [ING-02], ADR 0015)."""

    def test_shorthand_resolution_numeric_padding(self):
        """[ING-01] Shorthand ticket invocation resolves 1- and 2-digit numbers to ticket markdown files."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            issues_dir = Path(tmpdir)
            t1 = issues_dir / "01-prune-legacy-prompts.md"
            t1.write_text("# 01: Prune\n**Status:** ready-for-agent\n", encoding="utf-8")
            t2 = issues_dir / "02-implement-shorthand.md"
            t2.write_text("# 02: Shorthand\n**Status:** ready-for-agent\n", encoding="utf-8")

            # Resolving 1 or 01 should find t1
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "1"), t1)
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "01"), t1)
            # Resolving 2 or 02 should find t2
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "2"), t2)
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "02"), t2)

    def test_shorthand_resolution_real_repo(self):
        """[ING-01] Resolves ticket 02 in real repo under .scratch/lean-main-flow/issues/."""
        validator = ManifestValidator()
        issues_dir = REPO_ROOT / ".scratch" / "lean-main-flow" / "issues"
        resolved = validator.resolve_ticket_shorthand(issues_dir, "02")
        self.assertTrue(resolved.is_file(), f"Resolved path {resolved} must exist")
        self.assertEqual(resolved.name, "02-implement-shorthand-and-ticket-metadata-ingestion.md")

    def test_shorthand_resolution_unmatched_raises_error(self):
        """[ING-01] Resolving non-existent ticket number raises FileNotFoundError."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            issues_dir = Path(tmpdir)
            (issues_dir / "01-ticket.md").write_text("# 01", encoding="utf-8")
            with self.assertRaises(FileNotFoundError):
                validator.resolve_ticket_shorthand(issues_dir, "99")

    def test_ticket_metadata_extraction_valid(self):
        """[ING-02] Extracts Context, Seam, Verification, and Guardrails directly from ticket file."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            ticket_file = Path(tmpdir) / "01-ticket.md"
            ticket_file.write_text(
                "# 01: Implement Feature\n\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** .scratch/feature/spec.md#L10-L25\n"
                "**Seam:** skills/implement/SKILL.md\n"
                "**Verification:** ./scripts/verify-plugin-integrity.sh\n"
                "**Guardrails:** Strict TDD, no any.\n\n"
                "## Acceptance Criteria\n- [ ] Done\n",
                encoding="utf-8",
            )
            meta = validator.extract_ticket_metadata(ticket_file)
            self.assertEqual(meta["title"], "01: Implement Feature")
            self.assertEqual(meta["Status"], "ready-for-agent")
            self.assertEqual(meta["Blocked by"], "None")
            self.assertEqual(meta["Context"], ".scratch/feature/spec.md#L10-L25")
            self.assertEqual(meta["Seam"], "skills/implement/SKILL.md")
            self.assertEqual(meta["Verification"], "./scripts/verify-plugin-integrity.sh")
            self.assertEqual(meta["Guardrails"], "Strict TDD, no any.")

    def test_ticket_metadata_extraction_missing_required_key(self):
        """[ING-02] Incomplete ticket metadata raises ValueError identifying missing key."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            ticket_file = Path(tmpdir) / "01-ticket.md"
            ticket_file.write_text(
                "# 01: Incomplete Ticket\n\n"
                "**Status:** ready-for-agent\n"
                "**Context:** spec.md#L1-L10\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as ctx:
                validator.extract_ticket_metadata(ticket_file)
            self.assertIn("Seam", str(ctx.exception))

    def test_autonomous_brief_construction(self):
        """[ING-02] Constructs 6-field Structured Subagent Brief autonomously from ticket metadata."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            spec_file = tmp_path / "spec.md"
            spec_file.write_text(
                "# Spec\n"
                "Line 2\n"
                "Line 3\n"
                "Line 4: Feature Scenario\n"
                "Line 5: Another requirement\n",
                encoding="utf-8",
            )
            ticket_file = tmp_path / "02-ticket.md"
            ticket_file.write_text(
                "# 02: Build Seam\n\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** 01\n"
                f"**Context:** {spec_file.name}#L3-L5\n"
                "**Seam:** my_module.py\n"
                "**Verification:** pytest my_test.py\n"
                "**Guardrails:** Zero any, no mocking internals\n\n"
                "## Acceptance Criteria\n- [ ] Seam verified\n",
                encoding="utf-8",
            )
            brief = validator.synthesize_subagent_brief(ticket_file, spec_root=tmp_path)
            self.assertIn("<role_and_objective>", brief)
            self.assertIn("02: Build Seam", brief)
            self.assertIn("<context_pointers>", brief)
            self.assertIn("02-ticket.md", brief)
            self.assertIn("spec.md#L3-L5", brief)
            self.assertIn("<architectural_seam>", brief)
            self.assertIn("my_module.py", brief)
            self.assertIn("<verification_gate>", brief)
            self.assertIn("pytest my_test.py", brief)
            self.assertIn("<strict_guardrails>", brief)
            self.assertIn("Zero any, no mocking internals", brief)
            self.assertIn("<completion_protocol>", brief)
            self.assertIn("Skeptical Reporting Protocol", brief)

    def test_implement_skill_shorthand_and_metadata_ingestion_contract(self):
        """[ING-01, ING-02] skills/implement/SKILL.md defines intelligent shorthand ingestion and autonomous brief synthesis."""
        implement_file = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(implement_file.is_file(), "skills/implement/SKILL.md must exist")
        content = implement_file.read_text(encoding="utf-8")

        # Shorthand resolution /implement <NN>
        self.assertIn("/implement <NN>", content, "skills/implement/SKILL.md must document /implement <NN> shorthand syntax")
        self.assertIn(".scratch/<feature-slug>/issues/<NN>-*.md", content, "skills/implement/SKILL.md must document ticket filename pattern matching")

        # Autonomous ticket metadata ingestion
        self.assertIn("**Context:**", content)
        self.assertIn("**Seam:**", content)
        self.assertIn("**Verification:**", content)
        self.assertIn("**Guardrails:**", content)

        # Prohibition of prompting user for path or metadata
        self.assertTrue(
            "without prompting" in content.lower() or "without asking" in content.lower(),
            "skills/implement/SKILL.md must prohibit asking operator for full path or metadata strings",
        )

    def test_subagent_orchestration_subtrigger_a2_ingestion(self):
        """[ING-01, ING-02] rules/subagent-orchestration.md Sub-Trigger A2 documents autonomous ticket metadata extraction."""
        orch_file = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(orch_file.is_file(), "rules/subagent-orchestration.md must exist")
        content = orch_file.read_text(encoding="utf-8")

        # Sub-Trigger A2 ticket ingestion protocol
        self.assertIn("/implement <NN>", content, "rules/subagent-orchestration.md must document shorthand syntax")
        self.assertIn("Ticket Ingestion & Metadata Extraction Protocol", content, "rules/subagent-orchestration.md must define ticket ingestion protocol in Sub-Trigger A2")
        self.assertIn("Context", content)
        self.assertIn("Seam", content)
        self.assertIn("Verification", content)
        self.assertIn("Guardrails", content)

    def test_validate_track_14_invariants_real_repo(self):
        """ManifestValidator.validate_track_14_invariants passes with 0 errors on real repository."""
        validator = ManifestValidator()
        count, errors = validator.validate_track_14_invariants(REPO_ROOT)
        self.assertGreaterEqual(count, 2, "Must scan at least 2 Track 14 invariants")
        self.assertEqual(errors, [], f"Expected 0 errors on real repo, got: {errors}")

    def test_validate_track_14_invariants_missing_files(self):
        """ManifestValidator reports violation when implement skill, orchestration rule, to-tickets, prompt rule, code-review, security-audit, or pr is missing."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(any(e.category == "TRACK14_IMPLEMENT_INGESTION_VIOLATION" for e in errors))
            self.assertTrue(any(e.category == "TRACK14_TRIGGER_A2_INGESTION_VIOLATION" for e in errors))
            self.assertTrue(any(e.category == "TRACK14_TO_TICKETS_DASHBOARD_VIOLATION" for e in errors))
            self.assertTrue(any(e.category == "TRACK14_PROMPT_DISCIPLINE_VIOLATION" for e in errors))
            self.assertTrue(any(e.category == "TRACK14_CODE_REVIEW_AUTO_VIOLATION" for e in errors))
            self.assertTrue(any(e.category == "TRACK14_SECURITY_AUDIT_AUTO_VIOLATION" for e in errors))
            self.assertTrue(any(e.category == "TRACK14_PR_AUTO_VIOLATION" for e in errors))

    def test_validate_track_14_invariants_missing_shorthand_in_skill(self):
        """ManifestValidator reports violation when implement skill lacks /implement <NN> shorthand."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            skills_dir = tmp_root / "skills" / "implement"
            skills_dir.mkdir(parents=True)
            (skills_dir / "SKILL.md").write_text("# Implement\nNo shorthand here\n", encoding="utf-8")

            rules_dir = tmp_root / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "subagent-orchestration.md").write_text(
                "Sub-Trigger A2: Single-Ticket Two-Stage Micro-Swarm\n"
                "/implement <NN>\n"
                "Ticket Ingestion & Metadata Extraction Protocol\n"
                "Context, Seam, Verification, Guardrails\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "TRACK14_IMPLEMENT_INGESTION_VIOLATION" and "/implement <NN>" in e.message for e in errors)
            )

    def test_validate_track_14_invariants_missing_protocol_in_rules(self):
        """ManifestValidator reports violation when subagent orchestration lacks ticket ingestion protocol."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            skills_dir = tmp_root / "skills" / "implement"
            skills_dir.mkdir(parents=True)
            (skills_dir / "SKILL.md").write_text(
                "/implement <NN>\n"
                ".scratch/<feature-slug>/issues/<NN>-*.md\n"
                "**Context:**\n"
                "**Seam:**\n"
                "**Verification:**\n"
                "**Guardrails:**\n"
                "without prompting the user\n",
                encoding="utf-8",
            )

            rules_dir = tmp_root / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "subagent-orchestration.md").write_text(
                "Sub-Trigger A2: Single-Ticket Two-Stage Micro-Swarm\nNo protocol here\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "TRACK14_TRIGGER_A2_INGESTION_VIOLATION" and "Ticket Ingestion & Metadata Extraction Protocol" in e.message for e in errors)
            )


    def test_shorthand_resolution_three_digit_zero_and_hash_prefix(self):
        """[ING-01] Resolves 3-digit, zero-padded, '#NN', and 'ticket-NN' shorthands."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            issues_dir = Path(tmpdir)
            t0 = issues_dir / "00-init.md"
            t0.write_text("# 00: Init", encoding="utf-8")
            t1 = issues_dir / "001-setup.md"
            t1.write_text("# 001: Setup", encoding="utf-8")
            t100 = issues_dir / "100-big.md"
            t100.write_text("# 100: Big", encoding="utf-8")

            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "0"), t0)
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "00"), t0)
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "1"), t1)
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "#1"), t1)
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "#001"), t1)
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "ticket-001"), t1)
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "100"), t100)
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "#100"), t100)

    def test_shorthand_resolution_multiple_features_disambiguation(self):
        """[ING-01] Disambiguates between multiple feature trackers via active branch or raises ValueError."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            scratch = tmp_path / ".scratch"
            feat_a = scratch / "feature-alpha" / "issues"
            feat_b = scratch / "feature-beta" / "issues"
            feat_a.mkdir(parents=True)
            feat_b.mkdir(parents=True)

            t_a = feat_a / "01-alpha.md"
            t_a.write_text("# 01: Alpha", encoding="utf-8")
            t_b = feat_b / "01-beta.md"
            t_b.write_text("# 01: Beta", encoding="utf-8")

            with self.assertRaises(ValueError) as ctx:
                validator.resolve_ticket_shorthand(scratch, "01")
            self.assertIn("Ambiguous ticket shorthand '01'", str(ctx.exception))
            self.assertIn("feature-alpha", str(ctx.exception))
            self.assertIn("feature-beta", str(ctx.exception))

            git_dir = tmp_path / ".git"
            git_dir.mkdir()
            (git_dir / "HEAD").write_text("ref: refs/heads/feat/feature-beta" + chr(10), encoding="utf-8")

            resolved = validator.resolve_ticket_shorthand(tmp_path, "01")
            self.assertEqual(resolved, t_b)

    def test_ticket_metadata_extraction_edge_cases(self):
        """[ING-02] Extracts metadata with colons in values, CRLF, HTML comments, misplaced colons, and multi-line guardrails."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            ticket_file = Path(tmpdir) / "02-edge-cases.md"
            crlf = chr(13) + chr(10)
            lines = [
                "# 02: Edge Cases",
                "",
                "**Status:** ready-for-agent <!-- automated tag -->",
                "**Blocked by:** None",
                "**Context**: .scratch/spec.md#L10-L20",
                "**Seam:** my_pkg/boundary.py",
                "**Verification:** ./scripts/test.sh --flag:val --exec:run",
                "**Guardrails:**",
                "- Zero tolerance on any",
                "- Verify tsc --noEmit",
                "",
                "## Acceptance Criteria",
                "- [ ] Criterion A",
                "- [ ] Criterion B",
            ]
            ticket_file.write_bytes(crlf.join(lines).encode("utf-8"))

            meta = validator.extract_ticket_metadata(ticket_file)
            self.assertEqual(meta["title"], "02: Edge Cases")
            self.assertEqual(meta["Status"], "ready-for-agent")
            self.assertEqual(meta["Context"], ".scratch/spec.md#L10-L20")
            self.assertEqual(meta["Seam"], "my_pkg/boundary.py")
            self.assertEqual(meta["Verification"], "./scripts/test.sh --flag:val --exec:run")
            self.assertIn("- Zero tolerance on any", meta["Guardrails"])
            self.assertIn("- Verify tsc --noEmit", meta["Guardrails"])
            self.assertIn("Criterion A", meta["Acceptance Criteria"])

    def test_inspect_spec_context_success_and_fallback(self):
        """[ING-02] inspect_spec_context extracts line ranges accurately and falls back gracefully when file is missing."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            spec_file = tmp_path / "spec.md"
            spec_file.write_text(
                "Line 1" + chr(10) + "Line 2: Target Start" + chr(10) + "Line 3: Target Middle" + chr(10) + "Line 4: Target End" + chr(10) + "Line 5" + chr(10),
                encoding="utf-8",
            )

            path, excerpt = validator.inspect_spec_context("spec.md#L2-L4", spec_root=tmp_path)
            self.assertIsNotNone(path)
            self.assertEqual(path.resolve(), spec_file.resolve())
            self.assertIn("Line 2: Target Start", excerpt)
            self.assertIn("Line 3: Target Middle", excerpt)
            self.assertIn("Line 4: Target End", excerpt)
            self.assertNotIn("Line 1", excerpt)
            self.assertNotIn("Line 5", excerpt)

            path_missing, excerpt_missing = validator.inspect_spec_context("ghost-spec.md#L1-L10", spec_root=tmp_path)
            self.assertIsNone(path_missing)
            self.assertIsNone(excerpt_missing)

            t_file = tmp_path / "01.md"
            t_file.write_text(
                "# 01: Test" + chr(10) + "**Context:** ghost-spec.md#L1-L10" + chr(10) + "**Seam:** seam.py" + chr(10) + "**Verification:** test.sh" + chr(10) + "**Guardrails:** none" + chr(10),
                encoding="utf-8",
            )
            brief = validator.synthesize_subagent_brief(t_file, spec_root=tmp_path)
            self.assertIn("<role_and_objective>", brief)
            self.assertIn("ghost-spec.md#L1-L10", brief)


class TestCleanVisualTaskDashboard(unittest.TestCase):
    """
    Test suite for Ticket 03: Clean Visual Task Dashboard and Single-Line Chat Stream (ADR 0015).
    Covers scenarios [DASH-01] and [DASH-02].
    """

    def test_dash_01_render_task_dashboard_structure(self):
        """[DASH-01] render_task_dashboard generates Mermaid DAG and status table without prompt code blocks."""
        validator = ManifestValidator()
        tickets = [
            {"id": "01", "title": "[PRUNE] Eliminate Dead Legacy Helpers", "blockers": [], "status": "ready-for-agent"},
            {"id": "02", "title": "Implement Core Engine Slice", "blockers": ["01"], "status": "blocked"},
            {"id": "03", "title": "Secondary Feature Slice", "blockers": ["01"], "status": "blocked"},
            {"id": "04", "title": "End-to-End Integration", "blockers": ["02", "03"], "status": "blocked"},
        ]
        frontier = ["01"]

        dashboard = validator.render_task_dashboard(tickets, frontier)

        self.assertIn("```mermaid", dashboard)
        self.assertIn("graph TD", dashboard)
        self.assertIn('T01["01: [PRUNE] Eliminate Dead Legacy Helpers (Frontier)"]', dashboard)
        self.assertIn("T01 --> T02", dashboard)
        self.assertIn("T01 --> T03", dashboard)
        self.assertIn("T02 --> T04", dashboard)
        self.assertIn("T03 --> T04", dashboard)

        self.assertIn("| Ticket | Title | Blockers | Status |", dashboard)
        self.assertIn("| 01 | [PRUNE] Eliminate Dead Legacy Helpers | None (Frontier) | ready-for-agent |", dashboard)
        self.assertIn("| 02 | Implement Core Engine Slice | 01 | blocked |", dashboard)
        self.assertIn("| 04 | End-to-End Integration | 02, 03 | blocked |", dashboard)

        self.assertNotIn("## Ready-to-Run Starter Prompt", dashboard)
        self.assertNotIn("```markdown\n/implement", dashboard)
        self.assertNotIn("```bash\n/implement", dashboard)
        self.assertNotIn("/implement 01", dashboard)

        is_valid, errors = validator.validate_task_dashboard_content(dashboard)
        self.assertTrue(is_valid, f"Expected dashboard to be valid, got errors: {errors}")
        self.assertEqual(errors, [])

    def test_dash_01_render_task_dashboard_empty_and_robustness(self):
        """[DASH-01] render_task_dashboard handles empty ticket list, key variations, escaping, and ghost blockers."""
        validator = ManifestValidator()

        empty_dash = validator.render_task_dashboard([], [])
        self.assertIn("%% Empty task graph - no tickets scheduled", empty_dash)
        self.assertIn("| None | No tasks scheduled | None | complete |", empty_dash)
        is_valid, errors = validator.validate_task_dashboard_content(empty_dash)
        self.assertTrue(is_valid, f"Expected empty dashboard to be valid, got: {errors}")

        tickets = [
            {"number": 1, "title": 'Add "clean" dashboard', "blocked_by": 2, "status": "ready-for-agent"},
            {"ticket": "02", "title": "Engine | Core Slice", "blockers": [3, "None"], "status": "blocked"},
            {"id": "03", "title": "Leaf Node", "blockers": None, "status": "blocked"},
        ]
        dashboard = validator.render_task_dashboard(tickets, [1, "#02", "ticket-03"])

        # Quotes inside Mermaid node labels must be escaped as #quot;
        self.assertIn('T01["01: Add #quot;clean#quot; dashboard (Frontier)"]', dashboard)
        # Pipes inside Markdown table columns must be escaped as \|
        self.assertIn(r"| 02 | Engine \| Core Slice | 03 | blocked |", dashboard)
        # Numeric blockers generate correct edges
        self.assertIn("T02 --> T01", dashboard)
        self.assertIn("T03 --> T02", dashboard)
        # Ghost blocker "None" must not generate a dependency edge
        self.assertNotIn("TNone", dashboard)

        is_valid, errors = validator.validate_task_dashboard_content(dashboard)
        self.assertTrue(is_valid, f"Expected robust dashboard to be valid, got: {errors}")

    def test_dash_01_validate_task_dashboard_content_violations(self):
        """[DASH-01] validate_task_dashboard_content catches missing DAG, missing table, prompt headers, and code blocks."""
        validator = ManifestValidator()

        bad_no_dag = "# Dashboard\n\n| Ticket | Title | Blockers | Status |\n| 01 | Init | None | done |\n"
        is_valid, errors = validator.validate_task_dashboard_content(bad_no_dag)
        self.assertFalse(is_valid)
        self.assertTrue(any("Mermaid DAG" in e for e in errors))

        bad_no_table = "```mermaid\ngraph TD\n  T01 --> T02\n```\n"
        is_valid, errors = validator.validate_task_dashboard_content(bad_no_table)
        self.assertFalse(is_valid)
        self.assertTrue(any("progress table" in e.lower() for e in errors))

        bad_with_prompt_heading = (
            "```mermaid\ngraph TD\n  T01 --> T02\n```\n\n"
            "| Ticket | Title | Blockers | Status |\n| 01 | Init | None | done |\n\n"
            "## Starter Prompt\nRun /implement 01\n"
        )
        is_valid, errors = validator.validate_task_dashboard_content(bad_with_prompt_heading)
        self.assertFalse(is_valid)
        self.assertTrue(any("prohibited" in e.lower() or "prompt" in e.lower() for e in errors))

        bad_with_prompt = (
            "```mermaid\ngraph TD\n  T01 --> T02\n```\n\n"
            "| Ticket | Title | Blockers | Status |\n| 01 | Init | None | done |\n\n"
            "## Ready-to-Run Starter Prompt\n"
            "```markdown\n/implement 01\nContext: spec.md\n```\n"
        )
        is_valid, errors = validator.validate_task_dashboard_content(bad_with_prompt)
        self.assertFalse(is_valid)
        self.assertTrue(any("prohibited" in e.lower() or "prompt" in e.lower() for e in errors))

        crlf_dash = (
            "```mermaid\r\ngraph TD\r\n  T01 --> T02\r\n```\r\n\r\n"
            "| Ticket | Title | Blockers | Status |\r\n| 01 | Init | None | done |\r\n"
        )
        self.assertTrue(validator.validate_task_dashboard_content(crlf_dash)[0])

        tilde_dash = (
            "~~~mermaid\ngraph TD\n  T01 --> T02\n~~~\n\n"
            "| Ticket | Title | Blockers | Status |\n| 01 | Init | None | done |\n"
        )
        self.assertTrue(validator.validate_task_dashboard_content(tilde_dash)[0])

    def test_dash_02_format_chat_handoff(self):
        """[DASH-02] format_chat_handoff returns minimal 1-line execution command for ticket shorthand, number, path, or dict."""
        validator = ManifestValidator()

        self.assertEqual(validator.format_chat_handoff("01"), "/implement 01")
        self.assertEqual(validator.format_chat_handoff(1), "/implement 01")
        self.assertEqual(validator.format_chat_handoff("2"), "/implement 02")
        self.assertEqual(validator.format_chat_handoff("#3"), "/implement 03")
        self.assertEqual(validator.format_chat_handoff("ticket-04"), "/implement 04")
        self.assertEqual(
            validator.format_chat_handoff(".scratch/lean-main-flow/issues/01-prune.md"),
            "/implement .scratch/lean-main-flow/issues/01-prune.md",
        )
        self.assertEqual(
            validator.format_chat_handoff(Path(".scratch/lean-main-flow/issues/01-prune.md")),
            "/implement .scratch/lean-main-flow/issues/01-prune.md",
        )
        self.assertEqual(
            validator.format_chat_handoff({"id": "01", "title": "Prune Legacy Code"}),
            "/implement 01",
        )
        self.assertEqual(
            validator.format_chat_handoff({"number": 2, "title": "Implement Shorthand"}),
            "/implement 02",
        )
        self.assertEqual(
            validator.format_chat_handoff({"ticket": "03", "title": "Task Dashboard"}),
            "/implement 03",
        )
        self.assertEqual(
            validator.format_chat_handoff({"path": ".scratch/lean-main-flow/issues/01-prune.md"}),
            "/implement .scratch/lean-main-flow/issues/01-prune.md",
        )

        handoff = validator.format_chat_handoff("01")
        is_valid, errors = validator.validate_chat_handoff_content(handoff)
        self.assertTrue(is_valid, f"Expected handoff to be valid, got: {errors}")
        self.assertEqual(errors, [])

    def test_dash_02_format_chat_handoff_invalid_inputs(self):
        """[DASH-02] format_chat_handoff raises ValueError on empty or invalid inputs."""
        validator = ManifestValidator()

        with self.assertRaises(ValueError):
            validator.format_chat_handoff(None)
        with self.assertRaises(ValueError):
            validator.format_chat_handoff("")
        with self.assertRaises(ValueError):
            validator.format_chat_handoff("   ")
        with self.assertRaises(ValueError):
            validator.format_chat_handoff({})
        with self.assertRaises(ValueError):
            validator.format_chat_handoff({"title": "No ID or path"})

    def test_dash_02_validate_chat_handoff_content_violations(self):
        """[DASH-02] validate_chat_handoff_content accepts clean 1-line commands and catches multi-line prompt blocks."""
        validator = ManifestValidator()

        self.assertTrue(validator.validate_chat_handoff_content("/implement 01")[0])
        self.assertTrue(
            validator.validate_chat_handoff_content(
                "Frontier ticket ready: run `/implement 01` to start execution."
            )[0]
        )
        self.assertTrue(validator.validate_chat_handoff_content("```bash\n/implement 01\n```")[0])

        no_cmd = "You can now begin working on the frontier tickets."
        is_valid, errors = validator.validate_chat_handoff_content(no_cmd)
        self.assertFalse(is_valid)
        self.assertTrue(any("Missing /implement" in e for e in errors))

        verbose_prompt = (
            "Here is the starter prompt:\n\n"
            "```markdown\n"
            "/implement 01\n"
            "Context: .scratch/lean-main-flow/spec.md#L46-L61\n"
            "Seam: skills/to-tickets/SKILL.md\n"
            "Verification: ./scripts/verify-plugin-integrity.sh\n"
            "Guardrails: Restrict task graph artifacts\n"
            "```\n"
        )
        is_valid, errors = validator.validate_chat_handoff_content(verbose_prompt)
        self.assertFalse(is_valid)
        self.assertTrue(any("multi-line" in e.lower() or "prompt block" in e.lower() for e in errors))

        lowercase_prompt = "```\n/implement 01\ncontext: spec.md\nseam: seam.py\n```"
        is_valid, errors = validator.validate_chat_handoff_content(lowercase_prompt)
        self.assertFalse(is_valid)

        unfenced_bold = "/implement 01\n**Context:** spec.md\n**Seam:** seam.py\n"
        is_valid, errors = validator.validate_chat_handoff_content(unfenced_bold)
        self.assertFalse(is_valid)

        unfenced_italic = "/implement 01\n*verification:* npm test\n"
        is_valid, errors = validator.validate_chat_handoff_content(unfenced_italic)
        self.assertFalse(is_valid)

        generic_multiline_block = "```\n/implement 01\nRun this command first\nThen wait\n```"
        is_valid, errors = validator.validate_chat_handoff_content(generic_multiline_block)
        self.assertFalse(is_valid)

    def test_dash_01_skills_to_tickets_spec_conformance(self):
        """[DASH-01] skills/to-tickets/SKILL.md restricts artifacts to Mermaid DAG and progress table, banning prompt code blocks."""
        skill_file = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn("Mermaid", content)
        self.assertIn("graph TD", content)
        self.assertTrue(
            "status progress table" in content.lower() or "progress table" in content.lower(),
            "skills/to-tickets/SKILL.md must mandate status progress table in artifact",
        )
        self.assertTrue(
            "prohibit" in content.lower() or "ban" in content.lower() or "eliminate" in content.lower(),
            "skills/to-tickets/SKILL.md must prohibit raw starter prompt code blocks in artifacts",
        )
        self.assertIn("[DASH-01]", content)

    def test_dash_02_skills_to_tickets_and_rules_spec_conformance(self):
        """[DASH-02] skills/to-tickets/SKILL.md and rules/prompt-engineering-discipline.md enforce minimal 1-line chat command."""
        skill_file = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        s_content = skill_file.read_text(encoding="utf-8")

        self.assertIn("[DASH-02]", s_content)
        self.assertIn("/implement 01", s_content)
        self.assertTrue(
            "1-line" in s_content or "one-line" in s_content,
            "skills/to-tickets/SKILL.md must mandate 1-line execution command in chat handoff",
        )
        self.assertTrue(
            "prohibit" in s_content.lower() or "ban" in s_content.lower() or "avoid" in s_content.lower(),
            "skills/to-tickets/SKILL.md must prohibit printing multi-line prompt blocks in chat",
        )

        rule_file = REPO_ROOT / "rules" / "prompt-engineering-discipline.md"
        r_content = rule_file.read_text(encoding="utf-8")
        self.assertIn("[DASH-01]", r_content)
        self.assertIn("[DASH-02]", r_content)
        self.assertIn("/implement 01", r_content)
        self.assertTrue(
            "1-line" in r_content or "one-line" in r_content,
            "rules/prompt-engineering-discipline.md must mandate 1-line execution recommendations",
        )

    def test_track_14_invariants_verification_dash_and_auto(self):
        """[DASH-01, DASH-02, AUTO-01, AUTO-02, AUTO-03] validate_track_14_invariants scans 7 invariants and passes cleanly on repo."""
        validator = ManifestValidator()
        count, errors = validator.validate_track_14_invariants(REPO_ROOT)
        self.assertEqual(count, 7, "Track 14 must scan 7 invariants")
        self.assertEqual(errors, [], f"Expected 0 errors on clean repository, got: {errors}")

    def test_validate_track_14_invariants_to_tickets_violations(self):
        """[DASH-01 & DASH-02] validate_track_14_invariants catches missing Mermaid DAG, progress table, and prompt block prohibitions in to-tickets."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            skills_dir = tmp_root / "skills"
            (skills_dir / "implement").mkdir(parents=True)
            (skills_dir / "to-tickets").mkdir(parents=True)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir(parents=True)

            (skills_dir / "implement" / "SKILL.md").write_text(
                "/implement <NN>\n.scratch/<feature-slug>/issues/<NN>-*.md\n"
                "**Context:**\n**Seam:**\n**Verification:**\n**Guardrails:**\nwithout prompting the user\n",
                encoding="utf-8",
            )
            (rules_dir / "subagent-orchestration.md").write_text(
                "/implement <NN>\nTicket Ingestion & Metadata Extraction Protocol\nContext, Seam, Verification, Guardrails\n",
                encoding="utf-8",
            )
            (rules_dir / "prompt-engineering-discipline.md").write_text(
                "## Section 5: Command Center Session\n[DASH-01]\n[DASH-02]\n/implement 01\n1-line recommendations\n",
                encoding="utf-8",
            )

            # Missing Mermaid DAG in to-tickets
            (skills_dir / "to-tickets" / "SKILL.md").write_text(
                "[DASH-01]\n[DASH-02]\nstatus progress table\nprohibit raw starter prompt code blocks\n/implement 01\n1-line command\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertTrue(any(e.category == "TRACK14_TO_TICKETS_DASHBOARD_VIOLATION" and "Mermaid" in e.message for e in errors))

            # Missing 1-line handoff in to-tickets
            (skills_dir / "to-tickets" / "SKILL.md").write_text(
                "[DASH-01]\n[DASH-02]\nMermaid\ngraph TD\nstatus progress table\nprohibit raw starter prompt code blocks\n/implement 01\nmulti-line command\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertTrue(any(e.category == "TRACK14_TO_TICKETS_CHAT_HANDOFF_VIOLATION" and "1-line" in e.message for e in errors))

    def test_validate_track_14_invariants_prompt_rule_violations(self):
        """[DASH-01 & DASH-02] validate_track_14_invariants catches missing Command Center session or 1-line guidance in prompt discipline rule."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            skills_dir = tmp_root / "skills"
            (skills_dir / "implement").mkdir(parents=True)
            (skills_dir / "to-tickets").mkdir(parents=True)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir(parents=True)

            (skills_dir / "implement" / "SKILL.md").write_text(
                "/implement <NN>\n.scratch/<feature-slug>/issues/<NN>-*.md\n"
                "**Context:**\n**Seam:**\n**Verification:**\n**Guardrails:**\nwithout prompting the user\n",
                encoding="utf-8",
            )
            (rules_dir / "subagent-orchestration.md").write_text(
                "/implement <NN>\nTicket Ingestion & Metadata Extraction Protocol\nContext, Seam, Verification, Guardrails\n",
                encoding="utf-8",
            )
            (skills_dir / "to-tickets" / "SKILL.md").write_text(
                "[DASH-01]\n[DASH-02]\nMermaid\ngraph TD\nstatus progress table\nprohibit raw starter prompt code blocks\n/implement 01\n1-line command\n",
                encoding="utf-8",
            )

            # Missing Section 5 in prompt rule
            (rules_dir / "prompt-engineering-discipline.md").write_text(
                "# Prompt Discipline\n[DASH-01]\n[DASH-02]\n/implement 01\n1-line\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertTrue(any(e.category == "TRACK14_PROMPT_DISCIPLINE_VIOLATION" and "Command Center Session" in e.message for e in errors))

            # Missing 1-line requirement in prompt rule
            (rules_dir / "prompt-engineering-discipline.md").write_text(
                "## Section 5: Command Center Session\n[DASH-01]\n[DASH-02]\n/implement 01\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertTrue(any(e.category == "TRACK14_PROMPT_DISCIPLINE_VIOLATION" and "1-line" in e.message for e in errors))

    def test_auto_01_skills_code_review_spec_conformance(self):
        """[AUTO-01] skills/code-review/SKILL.md defines zero-argument invocation with merge-base, spec detection, and 1-line handoffs."""
        skill_file = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn("[AUTO-01]", content)
        self.assertIn("git merge-base main HEAD", content)
        self.assertTrue(
            ".scratch/<feature-slug>/spec.md" in content or "docs/specs/" in content,
            "skills/code-review/SKILL.md must mention resolving active spec from .scratch/<feature-slug>/spec.md or docs/specs/",
        )
        self.assertTrue(
            "without prompting the user" in content.lower() or "without prompting" in content.lower(),
            "skills/code-review/SKILL.md must mandate zero-argument resolution without prompting the user",
        )
        self.assertTrue(
            "1-line" in content or "one-line" in content,
            "skills/code-review/SKILL.md Step 6 must mandate minimal 1-line handoff commands",
        )
        self.assertNotIn(
            "Branch: <current-branch>",
            content,
            "skills/code-review/SKILL.md Step 6 must not contain multi-line starter prompt blocks",
        )

    def test_auto_02_skills_security_audit_spec_conformance(self):
        """[AUTO-02] skills/security-audit/SKILL.md defines zero-argument invocation scoping against merge-base."""
        skill_file = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn("[AUTO-02]", content)
        self.assertIn("git merge-base main HEAD", content)
        self.assertTrue(
            "without prompting" in content.lower() or "without requiring flags" in content.lower(),
            "skills/security-audit/SKILL.md must mandate zero-argument scoping without prompting for flags",
        )
        self.assertIn("5 full-stack threat vectors", content)

    def test_auto_03_skills_pr_spec_conformance(self):
        """[AUTO-03] skills/pr/SKILL.md defines zero-argument invocation gathering tickets, spec delta, and zero manual prose."""
        skill_file = REPO_ROOT / "skills" / "pr" / "SKILL.md"
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn("[AUTO-03]", content)
        self.assertTrue(
            ".scratch/<feature-slug>/issues/" in content or "issues/" in content,
            "skills/pr/SKILL.md must document gathering completed tickets from issues/",
        )
        self.assertTrue(
            "specification delta" in content.lower() or "spec delta" in content.lower(),
            "skills/pr/SKILL.md must document extracting specification delta from active spec",
        )
        self.assertTrue(
            "without requesting manual prose" in content.lower() or "without asking" in content.lower() or "zero-prose" in content.lower(),
            "skills/pr/SKILL.md must compile PR body without requesting manual prose from the operator",
        )

    def test_validate_track_14_invariants_downstream_auto_violations(self):
        """[AUTO-01, AUTO-02, AUTO-03] validate_track_14_invariants catches violations in code-review, security-audit, and pr skills."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            skills_dir = tmp_root / "skills"
            (skills_dir / "implement").mkdir(parents=True)
            (skills_dir / "to-tickets").mkdir(parents=True)
            (skills_dir / "code-review").mkdir(parents=True)
            (skills_dir / "security-audit").mkdir(parents=True)
            (skills_dir / "pr").mkdir(parents=True)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir(parents=True)

            (skills_dir / "implement" / "SKILL.md").write_text(
                "/implement <NN>\n.scratch/<feature-slug>/issues/<NN>-*.md\n"
                "**Context:**\n**Seam:**\n**Verification:**\n**Guardrails:**\nwithout prompting the user\n",
                encoding="utf-8",
            )
            (rules_dir / "subagent-orchestration.md").write_text(
                "/implement <NN>\nTicket Ingestion & Metadata Extraction Protocol\nContext, Seam, Verification, Guardrails\n",
                encoding="utf-8",
            )
            (rules_dir / "prompt-engineering-discipline.md").write_text(
                "## Section 5: Command Center Session\n[DASH-01]\n[DASH-02]\n/implement 01\n1-line recommendations\n",
                encoding="utf-8",
            )
            (skills_dir / "to-tickets" / "SKILL.md").write_text(
                "[DASH-01]\n[DASH-02]\nMermaid\ngraph TD\nstatus progress table\nprohibit raw starter prompt code blocks\n/implement 01\n1-line command\n",
                encoding="utf-8",
            )

            # Valid base files for code-review, security-audit, and pr
            valid_cr = (
                "[AUTO-01]\ngit merge-base main HEAD\n.scratch/<feature-slug>/spec.md\n"
                "without prompting the user\n1-line handoff commands\n"
            )
            valid_sa = (
                "[AUTO-02]\ngit merge-base main HEAD\n5 full-stack threat vectors\n"
                "without prompting for scoping flags\n"
            )
            valid_pr = (
                "[AUTO-03]\n.scratch/<feature-slug>/issues/\nSpecification Delta\n"
                "without requesting manual prose input\n"
            )

            # Test missing code-review invariant
            (skills_dir / "code-review" / "SKILL.md").write_text("prompt the user for fixed point\n", encoding="utf-8")
            (skills_dir / "security-audit" / "SKILL.md").write_text(valid_sa, encoding="utf-8")
            (skills_dir / "pr" / "SKILL.md").write_text(valid_pr, encoding="utf-8")
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(any(e.category == "TRACK14_CODE_REVIEW_AUTO_VIOLATION" for e in errors))

            # Test missing security-audit invariant
            (skills_dir / "code-review" / "SKILL.md").write_text(valid_cr, encoding="utf-8")
            (skills_dir / "security-audit" / "SKILL.md").write_text("requires --branch flag\n", encoding="utf-8")
            (skills_dir / "pr" / "SKILL.md").write_text(valid_pr, encoding="utf-8")
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertTrue(any(e.category == "TRACK14_SECURITY_AUDIT_AUTO_VIOLATION" for e in errors))

            # Test missing pr invariant
            (skills_dir / "code-review" / "SKILL.md").write_text(valid_cr, encoding="utf-8")
            (skills_dir / "security-audit" / "SKILL.md").write_text(valid_sa, encoding="utf-8")
            (skills_dir / "pr" / "SKILL.md").write_text("ask user to write PR description\n", encoding="utf-8")
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertTrue(any(e.category == "TRACK14_PR_AUTO_VIOLATION" for e in errors))


if __name__ == "__main__":
    unittest.main()
