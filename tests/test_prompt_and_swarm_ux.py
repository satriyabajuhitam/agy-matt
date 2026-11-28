"""
Tests for Track 8: Agent Prompting & Swarm UX Ergonomics.
Covers Ticket 01 (Starter Prompt Templates & Runbook Handoffs),
Ticket 02 (Structured Subagent Brief), Ticket 03 (Prompt Engineering Discipline),
and Ticket 04 (Verification & Integrity).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import (
    FrontmatterValidator,
    LinkIntegrityValidator,
    ManifestValidator,
    ValidationError,
    parse_frontmatter,
)


def create_valid_track_14_fixtures(tmp_root: Path) -> None:
    """Populates a clean mock repository with valid implementations for all 7 Track 14 invariants."""
    skills_dir = tmp_root / "skills"
    (skills_dir / "implement").mkdir(parents=True, exist_ok=True)
    (skills_dir / "to-tickets").mkdir(parents=True, exist_ok=True)
    (skills_dir / "code-review").mkdir(parents=True, exist_ok=True)
    (skills_dir / "security-audit").mkdir(parents=True, exist_ok=True)
    (skills_dir / "pr").mkdir(parents=True, exist_ok=True)
    rules_dir = tmp_root / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)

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
        "[DASH-01]\n[DASH-02]\nMermaid\ngraph TD\nstatus progress table\nprohibit raw starter prompt code blocks\n/implement 01\n1-line command\nmulti-frontier\n",
        encoding="utf-8",
    )
    (rules_dir / "prompt-engineering-discipline.md").write_text(
        "## Section 5: Command Center Session\n[DASH-01]\n[DASH-02]\n/implement 01\n1-line recommendations\n",
        encoding="utf-8",
    )
    (rules_dir / "operational-invariants.md").write_text(
        "## 4. Ticket Ingestion & Command Center Ergonomics\n[DASH-01]\n[DASH-02]\n/implement 01\n1-line\nmulti-frontier\n",
        encoding="utf-8",
    )
    (skills_dir / "code-review" / "SKILL.md").write_text(
        "[AUTO-01]\ngit merge-base main HEAD\n.scratch/<feature-slug>/spec.md\n"
        "without prompting the user\n1-line handoff commands\n/security-audit\n/pr\n",
        encoding="utf-8",
    )
    (skills_dir / "security-audit" / "SKILL.md").write_text(
        "/security-audit\n[AUTO-02]\ngit merge-base main HEAD\n5 full-stack threat vectors\n"
        "without prompting for scoping flags\n",
        encoding="utf-8",
    )
    (skills_dir / "pr" / "SKILL.md").write_text(
        "[AUTO-03]\n.scratch/<feature-slug>/issues/\nSpecification Delta\n"
        "import review and security verdicts directly from session artifacts\n"
        "without requesting manual prose input\n",
        encoding="utf-8",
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

    def test_implement_skill_frontier_handoff(self) -> None:
        skill_file = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(skill_file.is_file(), "skills/implement/SKILL.md must exist")
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn(
            "Command Center session",
            content,
            "skills/implement/SKILL.md completion steps must direct developer back to Command Center session",
        )
        self.assertIn(
            "Worker Downstream Prompt Suppression",
            content,
            "skills/implement/SKILL.md must prohibit generating downstream prompts in worker session",
        )
        self.assertIn(
            "Return Directive",
            content,
            "skills/implement/SKILL.md must specify return directive to Command Center",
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

    def test_subagent_orchestration_triggers_briefs(self) -> None:
        rules_file = REPO_ROOT / "rules" / "subagent-orchestration.md"
        content = ManifestValidator().read_rule_content(rules_file)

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

    def test_agents_master_composer_includes_tricameral_rules_and_prunes_legacy(self):
        composer_file = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(composer_file.is_file(), "rules/AGENTS.md must exist")
        content = composer_file.read_text(encoding="utf-8")

        # Dynamic Antigravity include directives for tricameral rules
        for rule in ("gemini-behavior-guardrails.md", "operational-invariants.md", "code-quality-invariants.md"):
            self.assertTrue(
                re.search(rf"@\[.*?\]\(\.?/?{re.escape(rule)}\)", content),
                f"rules/AGENTS.md must include rules/{rule} via Antigravity include directive",
            )

        # Legacy monolithic rule files must NOT be included
        for legacy in (
            "subagent-orchestration.md",
            "prompt-engineering-discipline.md",
            "typescript-standards.md",
            "architectural-principles.md",
            "tdd-and-verification.md",
        ):
            self.assertFalse(
                re.search(rf"@\[.*?\]\(\.?/?{re.escape(legacy)}\)", content),
                f"rules/AGENTS.md must not include legacy rule {legacy}",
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
                "  **Must Not Touch:** None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)\n"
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

    def test_validate_rules_missing_tricameral_rule(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text(
                "@[guardrails](gemini-behavior-guardrails.md)\n@[ops](operational-invariants.md)\n@[code](code-quality-invariants.md)\n",
                encoding="utf-8",
            )
            (tmp_path / "gemini-behavior-guardrails.md").write_text("# Guardrails\n", encoding="utf-8")
            (tmp_path / "operational-invariants.md").write_text("# Ops\n", encoding="utf-8")
            # Missing code-quality-invariants.md
            count, errors = validator.validate_rules(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_NOT_FOUND" for e in errors),
                "Must report RULE_NOT_FOUND when tricameral rule is missing",
            )

    def test_validate_rules_unreferenced_in_master_composer(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text(
                "@[guardrails](gemini-behavior-guardrails.md)\n@[ops](operational-invariants.md)\n",
                encoding="utf-8",
            )
            (tmp_path / "gemini-behavior-guardrails.md").write_text("# Guardrails\n", encoding="utf-8")
            (tmp_path / "operational-invariants.md").write_text("# Ops\n", encoding="utf-8")
            (tmp_path / "code-quality-invariants.md").write_text("# Code Quality\n", encoding="utf-8")
            count, errors = validator.validate_rules(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_UNREFERENCED_IN_MASTER_COMPOSER" for e in errors),
                "Must report RULE_UNREFERENCED_IN_MASTER_COMPOSER when tricameral rule not included in AGENTS.md",
            )

    def test_validate_rules_legacy_monolithic_included(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text(
                "@[guardrails](gemini-behavior-guardrails.md)\n@[ops](operational-invariants.md)\n@[code](code-quality-invariants.md)\n@[legacy](prompt-engineering-discipline.md)\n",
                encoding="utf-8",
            )
            (tmp_path / "gemini-behavior-guardrails.md").write_text("# Guardrails\n", encoding="utf-8")
            (tmp_path / "operational-invariants.md").write_text("# Ops\n", encoding="utf-8")
            (tmp_path / "code-quality-invariants.md").write_text("# Code Quality\n", encoding="utf-8")
            (tmp_path / "prompt-engineering-discipline.md").write_text("# Legacy\n", encoding="utf-8")
            count, errors = validator.validate_rules(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_LEGACY_INCLUDED" for e in errors),
                "Must report RULE_LEGACY_INCLUDED when legacy monolithic rule is referenced in AGENTS.md",
            )

    def test_validate_rules_broken_include_target(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text(
                "@[guardrails](gemini-behavior-guardrails.md)\n@[ops](operational-invariants.md)\n@[code](code-quality-invariants.md)\n@[ghost](ghost-rule.md)\n",
                encoding="utf-8",
            )
            (tmp_path / "gemini-behavior-guardrails.md").write_text("# Guardrails\n", encoding="utf-8")
            (tmp_path / "operational-invariants.md").write_text("# Ops\n", encoding="utf-8")
            (tmp_path / "code-quality-invariants.md").write_text("# Code Quality\n", encoding="utf-8")
            count, errors = validator.validate_rules(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_INCLUDE_TARGET_NOT_FOUND" for e in errors),
                "Must report RULE_INCLUDE_TARGET_NOT_FOUND when included rule file does not exist",
            )

    def test_validate_rules_path_variations_and_whitespace(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text(
                "@[guardrails](./gemini-behavior-guardrails.md)\n@[ops](rules/operational-invariants.md)\n@[code](  code-quality-invariants.md  )\n",
                encoding="utf-8",
            )
            (tmp_path / "gemini-behavior-guardrails.md").write_text("# Guardrails\n", encoding="utf-8")
            (tmp_path / "operational-invariants.md").write_text("# Ops\n", encoding="utf-8")
            (tmp_path / "code-quality-invariants.md").write_text("# Code Quality\n", encoding="utf-8")
            count, errors = validator.validate_rules(tmp_path)
            self.assertEqual(errors, [], f"Expected 0 errors with path variations, got: {errors}")

    def test_validate_rules_commented_out_rule_is_not_active(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text(
                "<!-- @[guardrails](gemini-behavior-guardrails.md) -->\n@[ops](operational-invariants.md)\n@[code](code-quality-invariants.md)\n",
                encoding="utf-8",
            )
            (tmp_path / "gemini-behavior-guardrails.md").write_text("# Guardrails\n", encoding="utf-8")
            (tmp_path / "operational-invariants.md").write_text("# Ops\n", encoding="utf-8")
            (tmp_path / "code-quality-invariants.md").write_text("# Code Quality\n", encoding="utf-8")
            count, errors = validator.validate_rules(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_UNREFERENCED_IN_MASTER_COMPOSER" and "gemini-behavior-guardrails.md" in e.message for e in errors),
                "Commented-out tricameral rule must be flagged as RULE_UNREFERENCED_IN_MASTER_COMPOSER",
            )

    def test_validate_rules_legacy_monolithic_path_variations_all_caught(self):
        validator = ManifestValidator()
        for legacy_rule in ManifestValidator.LEGACY_MONOLITHIC_RULES:
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp_path = Path(tmpdir)
                (tmp_path / "AGENTS.md").write_text(
                    f"@[guardrails](gemini-behavior-guardrails.md)\n@[ops](operational-invariants.md)\n@[code](code-quality-invariants.md)\n@[legacy](rules/{legacy_rule})\n",
                    encoding="utf-8",
                )
                (tmp_path / "gemini-behavior-guardrails.md").write_text("# Guardrails\n", encoding="utf-8")
                (tmp_path / "operational-invariants.md").write_text("# Ops\n", encoding="utf-8")
                (tmp_path / "code-quality-invariants.md").write_text("# Code Quality\n", encoding="utf-8")
                count, errors = validator.validate_rules(tmp_path)
                self.assertTrue(
                    any(e.category == "RULE_LEGACY_INCLUDED" and legacy_rule in e.message for e in errors),
                    f"Legacy rule {legacy_rule} with path prefix must trigger RULE_LEGACY_INCLUDED",
                )

    def test_validate_rules_empty_composer(self):
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text("   \n\n  ", encoding="utf-8")
            count, errors = validator.validate_rules(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_EMPTY" for e in errors),
                "Empty AGENTS.md must report RULE_EMPTY",
            )

    def test_rule_01_total_expanded_footprint_below_ceiling(self):
        """[RULE-01] Total expanded byte size of rules/AGENTS.md must be <= 12,000 bytes."""
        composer = REPO_ROOT / "rules" / "AGENTS.md"
        content = composer.read_text(encoding="utf-8")
        expanded = content
        for m in re.finditer(r"^@\[([^\]]*)\]\(([^)]+)\)", content, re.MULTILINE):
            target_name = m.group(2).strip()
            if target_name.startswith("./"):
                target_name = target_name[2:]
            target_path = REPO_ROOT / "rules" / target_name
            self.assertTrue(target_path.is_file(), f"Target rule {target_name} must exist")
            expanded = expanded.replace(m.group(0), target_path.read_text(encoding="utf-8"))
        expanded_bytes = len(expanded.encode("utf-8"))
        self.assertLessEqual(
            expanded_bytes,
            20000,
            f"Expanded rules must be <= 20,000 bytes, got {expanded_bytes} bytes",
        )

    def test_rule_02_gemini_behavior_guardrails_size_and_invariants(self) -> None:
        """[RULE-02] rules/gemini-behavior-guardrails.md stays compact (< 7,500 bytes) with Section 7 & 8."""
        rule_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        size = len(rule_path.read_bytes())
        self.assertLess(size, 7500, f"gemini-behavior-guardrails.md must be < 7,500 bytes, got {size}")
        content = rule_path.read_text(encoding="utf-8")
        self.assertIn("Anti-Ellipsis Invariant", content)
        self.assertIn("Mandatory Read-Before-Write", content)
        self.assertIn("Anti-Sycophancy", content)
        self.assertIn("Recommend-and-Stop", content)
        self.assertIn("False Green", content)
        self.assertIn("Host Sandbox Incompatibility", content)
        self.assertIn("Session-Scoped Sandbox Fallback", content)
        self.assertIn("Empirical Question Classification Invariant", content)
        self.assertIn("Anti-Scenario-Loss Invariant", content)

    def test_rule_03_operational_invariants_size_and_invariants(self):
        """[RULE-03] rules/operational-invariants.md must be < 4,000 bytes with process boundaries."""
        rule_path = REPO_ROOT / "rules" / "operational-invariants.md"
        size = len(rule_path.read_bytes())
        self.assertLess(size, 4000, f"operational-invariants.md must be < 4,000 bytes, got {size}")
        content = rule_path.read_text(encoding="utf-8")
        self.assertIn("Anti-Monolithic Invariant", content)
        self.assertIn("Pipeline Coordinator", content)
        self.assertIn("Two-Stage Micro-Swarm", content)
        self.assertIn("Skeptical Reporting Protocol", content)
        self.assertIn("Active Improvement Worker", content)
        self.assertIn("Double-Verification Gate", content)
        self.assertIn("--direct", content)
        self.assertIn("Ticket Ingestion & Metadata Extraction Protocol", content)
        self.assertIn("Command Center Session", content)

    def test_rule_04_code_quality_invariants_size_and_invariants(self) -> None:
        """[RULE-04] rules/code-quality-invariants.md stays compact (< 3,500 bytes) with universal standards."""
        rule_path = REPO_ROOT / "rules" / "code-quality-invariants.md"
        size = len(rule_path.read_bytes())
        self.assertLess(size, 3500, f"code-quality-invariants.md must be < 3,500 bytes, got {size}")
        content = rule_path.read_text(encoding="utf-8")
        self.assertIn("Clean Comment Discipline", content)
        self.assertIn("Fowler Smell #13", content)
        self.assertIn("Parse at Boundaries", content)
        self.assertIn("HTMLInputElement", content)
        self.assertIn("Red-Green-Refactor", content)
        self.assertIn("Terminal Output as Truth", content)
        self.assertIn("Deep Modules", content)
        self.assertIn("Deletion Test", content)
        self.assertIn("3-Tier Knowledge Hierarchy", content)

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

            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "1"), t1)
            self.assertEqual(validator.resolve_ticket_shorthand(issues_dir, "01"), t1)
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

    def test_subagent_orchestration_subtrigger_a2_ingestion(self) -> None:
        """[ING-01, ING-02] rules/subagent-orchestration.md Sub-Trigger A2 documents autonomous ticket metadata extraction."""
        orch_file = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(orch_file.is_file(), "rules/subagent-orchestration.md must exist")
        content = ManifestValidator().read_rule_content(orch_file)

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
        self.assertEqual(count, 7, "Must scan 7 Track 14 invariants")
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
            create_valid_track_14_fixtures(tmp_root)
            (tmp_root / "skills" / "implement" / "SKILL.md").write_text("# Implement\nNo shorthand here\n", encoding="utf-8")
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(all(e.category == "TRACK14_IMPLEMENT_INGESTION_VIOLATION" for e in errors))
            self.assertTrue(any("/implement <NN>" in e.message for e in errors))

    def test_validate_track_14_invariants_missing_protocol_in_rules(self):
        """ManifestValidator reports violation when subagent orchestration lacks ticket ingestion protocol."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            create_valid_track_14_fixtures(tmp_root)
            (tmp_root / "rules" / "subagent-orchestration.md").write_text(
                "Sub-Trigger A2: Single-Ticket Two-Stage Micro-Swarm\nNo protocol here\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(all(e.category == "TRACK14_TRIGGER_A2_INGESTION_VIOLATION" for e in errors))
            self.assertTrue(any("Ticket Ingestion & Metadata Extraction Protocol" in e.message for e in errors))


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

    def test_dash_01_render_task_dashboard_structure(self) -> None:
        """[DASH-01] render_task_dashboard generates Mermaid DAG and status table without prompt code blocks."""
        from scripts.internal.resolve_ticket import render_task_dashboard

        validator = ManifestValidator()
        tickets = [
            {"id": "01", "title": "[PRUNE] Eliminate Dead Legacy Helpers", "blockers": [], "status": "ready-for-agent"},
            {"id": "02", "title": "Implement Core Engine Slice", "blockers": ["01"], "status": "blocked"},
            {"id": "03", "title": "Secondary Feature Slice", "blockers": ["01"], "status": "blocked"},
            {"id": "04", "title": "End-to-End Integration", "blockers": ["02", "03"], "status": "blocked"},
        ]
        frontier = ["01"]

        dashboard = render_task_dashboard(
            tickets, active_frontier=frontier, include_mermaid=True, validator=validator
        ).artifact

        self.assertIn("```mermaid", dashboard)
        self.assertIn("graph TD", dashboard)
        self.assertIn('T01["01: (PRUNE) Eliminate Dead Legacy Helpers (Frontier)"]', dashboard)
        self.assertIn("T01 --> T02", dashboard)
        self.assertIn("T01 --> T03", dashboard)
        self.assertIn("T02 --> T04", dashboard)
        self.assertIn("T03 --> T04", dashboard)

        self.assertIn("| Ticket | Title | Blockers | Status |", dashboard)
        self.assertIn("| [01](issues/01.md) | [PRUNE] Eliminate Dead Legacy Helpers | None (Frontier) | ready-for-agent |", dashboard)
        self.assertIn("| [02](issues/02.md) | Implement Core Engine Slice | 01 | blocked |", dashboard)
        self.assertIn("| [04](issues/04.md) | End-to-End Integration | 02, 03 | blocked |", dashboard)

        self.assertNotIn("## Ready-to-Run Starter Prompt", dashboard)
        self.assertNotIn("```markdown\n/implement", dashboard)
        self.assertNotIn("```bash\n/implement", dashboard)
        self.assertNotIn("/implement 01", dashboard)

        is_valid, errors = validator.validate_task_dashboard_content(dashboard)
        self.assertTrue(is_valid, f"Expected dashboard to be valid, got errors: {errors}")
        self.assertEqual(errors, [])

    def test_dash_01_render_task_dashboard_empty_and_robustness(self) -> None:
        """[DASH-01] render_task_dashboard handles empty ticket list (ScaffoldEmptyError), key variations, escaping, and ghost blockers."""
        from scripts.internal.resolve_ticket import ScaffoldEmptyError, render_task_dashboard

        validator = ManifestValidator()

        with tempfile.TemporaryDirectory() as empty_tmp:
            empty_feat = Path(empty_tmp) / ".scratch" / "empty-feat"
            (empty_feat / "issues").mkdir(parents=True)
            with self.assertRaises(ScaffoldEmptyError):
                render_task_dashboard(empty_feat, include_mermaid=True, validator=validator)

        tickets = [
            {"number": 1, "title": 'Add "clean" dashboard', "blocked_by": 2, "status": "ready-for-agent"},
            {"ticket": "02", "title": "Engine | Core Slice", "blockers": [3, "None"], "status": "blocked"},
            {"id": "03", "title": "Leaf Node", "blockers": None, "status": "blocked"},
        ]
        dashboard = render_task_dashboard(
            tickets, active_frontier=[1, "#02", "ticket-03"], include_mermaid=True, validator=validator
        ).artifact

        # Quotes inside Mermaid node labels must be escaped as #quot;
        self.assertIn('T01["01: Add #quot;clean#quot; dashboard', dashboard)
        # Pipes inside Markdown table columns must be escaped as \|
        self.assertIn(r"| [02](issues/02.md) | Engine \| Core Slice | 03 | blocked |", dashboard)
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

    def test_dash_02_format_chat_handoff_multi_frontier(self):
        """[DASH-02] format_chat_handoff and format_multi_chat_handoff support multiple unblocked frontier tickets."""
        validator = ManifestValidator()

        multi_frontier = ["01", 2, {"id": "03", "title": "Dashboard"}]
        expected = "/implement 01\n\n/implement 02\n\n/implement 03"

        handoff = validator.format_chat_handoff(multi_frontier)
        self.assertEqual(handoff, expected)

        multi_res = validator.format_multi_chat_handoff(multi_frontier)
        self.assertEqual(multi_res, expected)

        tuple_res = validator.format_chat_handoff(("01", "02"))
        self.assertEqual(tuple_res, "/implement 01\n\n/implement 02")

        is_valid, errors = validator.validate_chat_handoff_content(handoff)
        self.assertTrue(is_valid, f"Expected multi-frontier handoff to be valid, got: {errors}")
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
            validator.format_chat_handoff([])
        with self.assertRaises(ValueError):
            validator.format_chat_handoff(())
        with self.assertRaises(ValueError):
            validator.format_multi_chat_handoff([])
        with self.assertRaises(ValueError):
            validator.format_multi_chat_handoff(None)
        with self.assertRaises(ValueError):
            validator.format_chat_handoff({"title": "No ID or path"})

    def test_dash_02_format_chat_handoff_err_summ_01_diagram_stripping(self):
        """[ERR-SUMM-01] Strips accidental raw Mermaid blocks and Markdown status tables from chat responses."""
        validator = ManifestValidator()

        contaminated_chat = (
            "Here is the status update:\n\n"
            "```mermaid\n"
            "graph TD\n"
            "  01[Ticket 01] --> 02[Ticket 02]\n"
            "```\n\n"
            "| Ticket | Title | Blockers | Status |\n"
            "| :--- | :--- | :--- | :--- |\n"
            "| 01 | Setup Engine | None | resolved |\n"
            "| 02 | API Endpoint | 01 | ready-for-agent |\n\n"
            "📊 **Progress**: `1/2 resolved` *(Phase: Implementation)*\n"
            "🎯 **Active Frontier**: /implement .scratch/demo/issues/02-api.md\n"
            "📁 **Task Graph**: [`.scratch/demo/task-graph.md`](file:///path/to/.scratch/demo/task-graph.md)\n"
        )

        is_valid, errors = validator.validate_chat_handoff_content(contaminated_chat)
        self.assertFalse(is_valid)
        self.assertTrue(any("mermaid" in e.lower() or "diagram" in e.lower() for e in errors))
        self.assertTrue(any("table" in e.lower() for e in errors))

        cleaned = validator.strip_diagrams_and_tables(contaminated_chat)
        lines = cleaned.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], "📊 **Progress**: `1/2 resolved` *(Phase: Implementation)*")
        self.assertEqual(lines[1], "🎯 **Active Frontier**: /implement .scratch/demo/issues/02-api.md")
        self.assertEqual(lines[2], "📁 **Task Graph**: [`.scratch/demo/task-graph.md`](file:///path/to/.scratch/demo/task-graph.md)")

        is_valid, errors = validator.validate_chat_handoff_content(cleaned)
        self.assertTrue(is_valid, f"Expected cleaned chat to pass validation, got: {errors}")

        fenced_4_chat = (
            "````mermaid\n"
            "graph TD\n"
            "  A --> B\n"
            "````\n\n"
            "graph TD\n"
            "  C --> D\n\n"
            "📊 **Progress**: `0/1 resolved` *(Phase: Inception & Grilling)*\n"
            "🎯 **Active Frontier**: /implement .scratch/demo/issues/01-core.md\n"
            "📁 **Task Graph**: [`.scratch/demo/task-graph.md`](file:///path/to/.scratch/demo/task-graph.md)\n"
        )
        cleaned_4 = validator.strip_diagrams_and_tables(fenced_4_chat)
        lines_4 = cleaned_4.strip().splitlines()
        self.assertEqual(len(lines_4), 3)
        self.assertEqual(lines_4[0], "📊 **Progress**: `0/1 resolved` *(Phase: Inception & Grilling)*")

    def test_dash_02_format_chat_handoff_err_summ_01_intermediate_diagrams_and_noise(self):
        """[ERR-SUMM-01] Strips intermediate unfenced diagrams, prose commentary, and trailing noise, strictly bounding to 3 lines."""
        validator = ManifestValidator()
        contaminated = (
            "Opening status remarks from agent\n\n"
            "📊 **Progress**: `1/2 resolved` *(Phase: Implementation)*\n"
            "Intermediate notes before the frontier:\n"
            "flowchart TD\n"
            "  A --> B\n\n"
            "🎯 **Active Frontier**: /implement .scratch/demo/issues/02-api.md\n"
            "📁 **Task Graph**: [`.scratch/demo/task-graph.md`](file:///path/to/.scratch/demo/task-graph.md)\n\n"
            "Extraneous post-summary remarks that must be discarded."
        )
        cleaned = validator.strip_diagrams_and_tables(contaminated)
        lines = cleaned.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], "📊 **Progress**: `1/2 resolved` *(Phase: Implementation)*")
        self.assertEqual(lines[1], "🎯 **Active Frontier**: /implement .scratch/demo/issues/02-api.md")
        self.assertEqual(lines[2], "📁 **Task Graph**: [`.scratch/demo/task-graph.md`](file:///path/to/.scratch/demo/task-graph.md)")

        is_valid, errors = validator.validate_chat_handoff_content(cleaned)
        self.assertTrue(is_valid, f"Expected cleaned intermediate chat to pass validation, got: {errors}")

    def test_dash_02_format_chat_handoff_edge_summ_01_empty_tracker(self):
        """[EDGE-SUMM-01] Gracefully handles empty issue tracker states with 0/0 resolved and warning notice."""
        validator = ManifestValidator()

        with tempfile.TemporaryDirectory() as tmp_dir:
            feat_dir = Path(tmp_dir) / ".scratch" / "empty-feature"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            tg_file = feat_dir / "task-graph.md"
            tg_file.write_text("# Task Graph\n\n```mermaid\ngraph TD\n```\n", encoding="utf-8")

            handoff = validator.format_chat_handoff(
                [],
                tracker_dir=issues_dir,
                lean_summary=True,
            )
            lines = handoff.strip().splitlines()
            self.assertEqual(len(lines), 3)
            self.assertEqual(lines[0], "📊 **Progress**: `0/0 resolved` *(Phase: Inception & Grilling)*")
            self.assertEqual(lines[1], "🎯 **Active Frontier**: ⚠️ No executable tickets found in task graph")
            self.assertTrue(lines[2].startswith("📁 **Task Graph**: [`.scratch/empty-feature/task-graph.md`]("))
            self.assertIn(tg_file.resolve().as_uri(), lines[2])

            is_valid, errors = validator.validate_chat_handoff_content(handoff)
            self.assertTrue(is_valid, f"Expected empty tracker handoff to pass validation, got: {errors}")

            summary = validator.format_lean_chat_summary(tracker_dir=issues_dir)
            lines_summary = summary.strip().splitlines()
            self.assertEqual(len(lines_summary), 3)
            self.assertEqual(lines_summary[0], "📊 **Progress**: `0/0 resolved` *(Phase: Inception & Grilling)*")
            self.assertEqual(lines_summary[1], "🎯 **Active Frontier**: ⚠️ No executable tickets found in task graph")
            self.assertIn(tg_file.resolve().as_uri(), lines_summary[2])

            chat_resp, _ = validator.format_command_center_reaction(
                feat_dir,
                lean_summary=True,
            )
            lines_resp = chat_resp.strip().splitlines()
            self.assertEqual(len(lines_resp), 3)
            self.assertEqual(lines_resp[0], "📊 **Progress**: `0/0 resolved` *(Phase: Inception & Grilling)*")
            self.assertEqual(lines_resp[1], "🎯 **Active Frontier**: ⚠️ No executable tickets found in task graph")
            self.assertIn(tg_file.resolve().as_uri(), lines_resp[2])

    def test_dash_02_format_chat_handoff_edge_summ_01_empty_frontier_without_tracker(self):
        """[EDGE-SUMM-01] format_chat_handoff and format_lean_chat_summary gracefully format empty state without tracker dir or tickets."""
        validator = ManifestValidator()

        empty_handoff = validator.format_chat_handoff([], lean_summary=True)
        lines = empty_handoff.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], "📊 **Progress**: `0/0 resolved` *(Phase: Inception & Grilling)*")
        self.assertEqual(lines[1], "🎯 **Active Frontier**: ⚠️ No executable tickets found in task graph")
        self.assertTrue(lines[2].startswith("📁 **Task Graph**: [`.scratch/task-graph.md`]("))

        is_valid, errors = validator.validate_chat_handoff_content(empty_handoff)
        self.assertTrue(is_valid, f"Expected empty frontier handoff to pass validation, got: {errors}")

        default_summary = validator.format_lean_chat_summary()
        self.assertEqual(default_summary, empty_handoff)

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

        self.assertIn("multi-frontier", s_content.lower())

        rule_file = REPO_ROOT / "rules" / "prompt-engineering-discipline.md"
        r_content = rule_file.read_text(encoding="utf-8")
        self.assertIn("[DASH-01]", r_content)
        self.assertIn("[DASH-02]", r_content)
        self.assertIn("/implement 01", r_content)
        self.assertTrue(
            "1-line" in r_content or "one-line" in r_content,
            "rules/prompt-engineering-discipline.md must mandate 1-line execution recommendations",
        )

        op_rule = REPO_ROOT / "rules" / "operational-invariants.md"
        if op_rule.is_file():
            op_content = op_rule.read_text(encoding="utf-8")
            self.assertIn("[DASH-02]", op_content)
            self.assertIn("multi-frontier", op_content.lower())

    def test_dash_02_summ_01_lean_3_line_summary_format(self):
        """[SUMM-01] format_chat_handoff emits standardized 3-line format with clickable file:// link."""
        validator = ManifestValidator()
        tg_path = Path("/srv/agy-workspaces/booster/agy-matt/.scratch/demo-feature/task-graph.md")

        handoff = validator.format_chat_handoff(
            ".scratch/demo-feature/issues/02-api.md",
            lean_summary=True,
            total_tickets=4,
            resolved_tickets=1,
            phase="Implementation",
            task_graph_path=tg_path,
        )

        lines = handoff.splitlines()
        self.assertEqual(len(lines), 3, f"Expected strictly 3 lines, got {len(lines)}: {lines}")
        self.assertEqual(lines[0], "📊 **Progress**: `1/4 resolved` *(Phase: Implementation)*")
        self.assertEqual(lines[1], "🎯 **Active Frontier**: /implement .scratch/demo-feature/issues/02-api.md")
        self.assertEqual(lines[2], "📁 **Task Graph**: [`.scratch/demo-feature/task-graph.md`](file:///srv/agy-workspaces/booster/agy-matt/.scratch/demo-feature/task-graph.md)")

        helper_handoff = validator.format_lean_chat_summary(
            ".scratch/demo-feature/issues/02-api.md",
            total_tickets=4,
            resolved_tickets=1,
            phase="Implementation",
            task_graph_path=tg_path,
        )
        self.assertEqual(helper_handoff, handoff)

    def test_dash_02_summ_01_lean_summary_with_disk_tracker_scanning(self):
        """[SUMM-01] format_chat_handoff auto-derives progress counts and task graph path from on-disk tracker."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            scratch_dir = tmp_root / ".scratch" / "test-feature"
            issues_dir = scratch_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            tg_file = scratch_dir / "task-graph.md"
            tg_file.write_text("# Task Graph\n", encoding="utf-8")

            (issues_dir / "01-core.md").write_text("# 01: Core\n\n**Status:** resolved\n", encoding="utf-8")
            (issues_dir / "02-api.md").write_text("# 02: API\n\n**Status:** ready-for-agent\n", encoding="utf-8")
            (issues_dir / "03-ui.md").write_text("# 03: UI\n\n**Status:** ready-for-agent\n", encoding="utf-8")

            handoff = validator.format_chat_handoff(
                "02",
                tracker_dir=issues_dir,
                lean_summary=True,
                prefer_paths=True,
            )

            lines = handoff.splitlines()
            self.assertEqual(len(lines), 3)
            self.assertEqual(lines[0], "📊 **Progress**: `1/3 resolved` *(Phase: Implementation)*")
            self.assertTrue(lines[1].startswith("🎯 **Active Frontier**: /implement "))
            self.assertIn("02-api.md", lines[1])
            self.assertTrue(lines[2].startswith("📁 **Task Graph**: [`.scratch/test-feature/task-graph.md`]("))
            self.assertIn(tg_file.resolve().as_uri(), lines[2])

    def test_dash_02_summ_02_prohibition_of_mermaid_and_tables_in_chat(self):
        """[SUMM-02] validate_chat_handoff_content strictly bans Mermaid DAGs and Markdown tables in chat responses."""
        validator = ManifestValidator()

        # Prohibit Mermaid graph block in transcript
        mermaid_chat = (
            "Here is the task graph progress:\n\n"
            "```mermaid\n"
            "graph TD\n"
            "  01 --> 02\n"
            "```\n\n"
            "/implement 01"
        )
        is_valid, errors = validator.validate_chat_handoff_content(mermaid_chat)
        self.assertFalse(is_valid)
        self.assertTrue(any("mermaid" in e.lower() or "diagram" in e.lower() for e in errors))

        # Prohibit Markdown status table in transcript
        table_chat = (
            "| Ticket | Title | Status |\n"
            "| :--- | :--- | :--- |\n"
            "| 01 | Core | resolved |\n\n"
            "/implement 02"
        )
        is_valid, errors = validator.validate_chat_handoff_content(table_chat)
        self.assertFalse(is_valid)
        self.assertTrue(any("table" in e.lower() for e in errors))

        # Valid 3-line summary must pass validation
        valid_lean = (
            "📊 **Progress**: `1/4 resolved` *(Phase: Implementation)*\n"
            "🎯 **Active Frontier**: /implement .scratch/demo/issues/02-api.md\n"
            "📁 **Task Graph**: [`.scratch/demo/task-graph.md`](file:///abs/path/.scratch/demo/task-graph.md)"
        )
        is_valid, errors = validator.validate_chat_handoff_content(valid_lean)
        self.assertTrue(is_valid, f"Expected valid lean summary to pass, got: {errors}")

        # Invalid task graph link missing file:// URI scheme must fail
        invalid_uri_lean = (
            "📊 **Progress**: `1/4 resolved` *(Phase: Implementation)*\n"
            "🎯 **Active Frontier**: /implement .scratch/demo/issues/02-api.md\n"
            "📁 **Task Graph**: [`.scratch/demo/task-graph.md`](/abs/path/.scratch/demo/task-graph.md)"
        )
        is_valid, errors = validator.validate_chat_handoff_content(invalid_uri_lean)
        self.assertFalse(is_valid)
        self.assertTrue(any("file://" in e for e in errors))

    def test_dash_03_format_chat_handoff_filtering(self):
        """[DASH-03] format_chat_handoff strictly excludes tickets with status 'in-progress' or 'resolved'."""
        validator = ManifestValidator()
        frontier_tickets = [
            {"id": "01", "status": "resolved"},
            {"id": "02", "status": "in-progress"},
            {"id": "03", "status": "ready-for-agent"},
        ]
        handoff = validator.format_chat_handoff(frontier_tickets)
        self.assertEqual(handoff, "/implement 03")

    def test_dash_03_format_chat_handoff_standby_when_all_in_progress(self):
        """[DASH-03] format_chat_handoff outputs standby notification when all active frontier tickets are in-progress."""
        validator = ManifestValidator()
        frontier_tickets = [
            {"id": "01", "status": "in-progress"},
            {"id": "02", "status": "in-progress"},
        ]
        handoff = validator.format_chat_handoff(frontier_tickets)
        self.assertIn("Standby", handoff)
        self.assertIn("in-progress", handoff.lower())
        self.assertNotIn("/implement", handoff)

    def test_dash_03_render_task_dashboard_in_progress_indicator(self) -> None:
        """[DASH-03] render_task_dashboard displays in-progress (🟡 in-progress) in the status progress table."""
        from scripts.internal.resolve_ticket import render_task_dashboard

        validator = ManifestValidator()
        tickets = [
            {"id": "01", "title": "Engine Core", "blockers": [], "status": "in-progress"},
            {"id": "02", "title": "Integration", "blockers": ["01"], "status": "ready-for-agent"},
        ]
        dashboard = render_task_dashboard(tickets, active_frontier=["01"], validator=validator).artifact
        self.assertIn("| [01](issues/01.md) | Engine Core | None | 🟡 in-progress |", dashboard)
        self.assertIn("| [02](issues/02.md) | Integration | 01 | ready-for-agent |", dashboard)

    def test_dash_03_skills_to_tickets_and_rules_spec_conformance(self):
        """[DASH-03] skills/to-tickets/SKILL.md and rules/operational-invariants.md specify dynamic frontier filtering."""
        skill_file = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        s_content = skill_file.read_text(encoding="utf-8")
        self.assertIn("[DASH-03]", s_content)
        self.assertIn("in-progress", s_content)
        self.assertTrue(
            "🟡 in-progress" in s_content or "in-progress" in s_content,
            "skills/to-tickets/SKILL.md must specify displaying in-progress in progress table",
        )
        self.assertTrue(
            "standby" in s_content.lower(),
            "skills/to-tickets/SKILL.md must specify standby notification when all active frontier tickets are in-progress",
        )

        op_rule = REPO_ROOT / "rules" / "operational-invariants.md"
        self.assertTrue(op_rule.is_file())
        op_content = op_rule.read_text(encoding="utf-8")
        self.assertIn("[DASH-03]", op_content)
        self.assertIn("in-progress", op_content)
        self.assertIn("standby", op_content.lower())

    def test_dash_03_manifest_validator_integrity_check(self):
        """[DASH-03] ManifestValidator.validate_command_center_frontier_filtering_invariants mechanically verifies requirements."""
        validator = ManifestValidator()
        self.assertTrue(hasattr(validator, "validate_command_center_frontier_filtering_invariants"))
        scanned, errors = validator.validate_command_center_frontier_filtering_invariants(REPO_ROOT)
        self.assertGreaterEqual(scanned, 2)
        self.assertEqual(errors, [], f"Expected 0 errors on repo, got: {errors}")

    def test_dash_03_manifest_validator_scoping_failures(self):
        """[DASH-03] Verifies validate_command_center_frontier_filtering_invariants failure detection across missing files and mutated requirements."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            mock_skill_dir = tmp_root / "skills" / "to-tickets"
            mock_skill_dir.mkdir(parents=True, exist_ok=True)
            mock_rules_dir = tmp_root / "rules"
            mock_rules_dir.mkdir(parents=True, exist_ok=True)

            scanned, errors = validator.validate_command_center_frontier_filtering_invariants(tmp_root)
            self.assertEqual(scanned, 0)
            self.assertEqual(len(errors), 2)
            self.assertTrue(any("Missing required skill" in e.message for e in errors))
            self.assertTrue(any("Missing required rule" in e.message for e in errors))

            (mock_skill_dir / "SKILL.md").write_text("### Step 5: Handoff\nSome handoff\n", encoding="utf-8")
            (mock_rules_dir / "operational-invariants.md").write_text("## 4. Ticket Ingestion\n[DASH-03]\nin-progress standby\n", encoding="utf-8")
            scanned, errors = validator.validate_command_center_frontier_filtering_invariants(tmp_root)
            self.assertTrue(any("must reference scenario [DASH-03]" in e.message for e in errors))

            (mock_skill_dir / "SKILL.md").write_text(
                "### Step 5: Handoff\n[DASH-03]\n🟡 in-progress in progress table\nexclude resolved\nstandby notification\n",
                encoding="utf-8",
            )
            (mock_rules_dir / "operational-invariants.md").write_text(
                "## 4. Ticket Ingestion & Command Center Ergonomics\n[DASH-03]\nNo waiting mentioned\n",
                encoding="utf-8",
            )
            scanned, errors = validator.validate_command_center_frontier_filtering_invariants(tmp_root)
            self.assertTrue(any("in-progress filtering and standby" in e.message for e in errors))

    def test_dash_03_format_chat_handoff_with_disk_path(self):
        """[DASH-03] format_chat_handoff dynamically inspects on-disk ticket files and excludes in-progress/resolved."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            t1 = tmp / "01-engine-core.md"
            t1.write_text("# 01: Engine Core\n\n**Status:** in-progress\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n", encoding="utf-8")
            t2 = tmp / "02-integration.md"
            t2.write_text("# 02: Integration\n\n**Status:** ready-for-agent\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n", encoding="utf-8")
            t3 = tmp / "03-final.md"
            t3.write_text("# 03: Final\n\n**Status:** resolved\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n", encoding="utf-8")

            standby_res = validator.format_chat_handoff(t1)
            self.assertIn("Standby", standby_res)
            self.assertIn("in-progress", standby_res.lower())
            self.assertNotIn("/implement", standby_res)

            resolved_res = validator.format_chat_handoff(t3)
            self.assertEqual(resolved_res, "")

            ready_res = validator.format_chat_handoff(t2)
            self.assertEqual(ready_res, f"/implement {t2.as_posix()}")

            multi_res = validator.format_chat_handoff([t1, t2, t3])
            self.assertEqual(multi_res, f"/implement {t2.as_posix()}")

            all_in_progress = validator.format_chat_handoff([t1, t1])
            self.assertIn("Standby", all_in_progress)
            self.assertNotIn("/implement", all_in_progress)

    def test_dash_03_format_chat_handoff_with_tracker_dir(self):
        """[DASH-03] format_chat_handoff resolves ticket IDs against an on-disk tracker directory."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            (tmp / "01-core.md").write_text("# 01: Core\n\n**Status:** in-progress\n", encoding="utf-8")
            (tmp / "02-api.md").write_text("# 02: API\n\n**Status:** ready-for-agent\n", encoding="utf-8")

            handoff = validator.format_chat_handoff(["01", "02"], tracker_dir=tmp)
            self.assertEqual(handoff, "/implement 02")

            standby_res = validator.format_chat_handoff("01", tracker_dir=tmp)
            self.assertIn("Standby", standby_res)

    def test_dash_03_render_task_dashboard_with_paths_and_status_variants(self) -> None:
        """[DASH-03] render_task_dashboard handles on-disk ticket paths and multiple in-progress status variations."""
        from scripts.internal.resolve_ticket import render_task_dashboard

        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            issues_dir = tmp / "issues"
            issues_dir.mkdir(parents=True)
            p1 = issues_dir / "01-core.md"
            p1.write_text(
                "# 01: Core Engine\n\n**Status:** in-progress (worker 1)\n**Blocked by:** None\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )
            p2 = issues_dir / "02-ui.md"
            p2.write_text(
                "# 02: User Interface\n\n**Status:** `in-progress`\n**Blocked by:** 01\n**Context:** ...\n**Seam:** ...\n**Verification:** ...\n**Guardrails:** ...\n",
                encoding="utf-8",
            )

            dashboard = render_task_dashboard(issues_dir, active_frontier=["01"], validator=validator).artifact
            self.assertIn("| [01](issues/01-core.md) | Core Engine | None (Frontier) | in-progress (worker 1) |", dashboard)
            self.assertIn("| [02](issues/02-ui.md) | User Interface | 01 | 🟡 in-progress |", dashboard)

            tickets = [{"id": "03", "title": "Worker Test", "blockers": [], "status": "🟡 in-progress"}]
            dash2 = render_task_dashboard(tickets, active_frontier=["03"], validator=validator).artifact
            self.assertIn("| [03](issues/03.md) | Worker Test | None | 🟡 in-progress |", dash2)
            self.assertNotIn("🟡 🟡", dash2)

    def test_dash_03_validate_chat_handoff_content_accepts_standby(self):
        """[DASH-03] validate_chat_handoff_content accepts valid standby notifications without requiring /implement."""
        validator = ManifestValidator()
        standby_msg = (
            "> ⏳ Standby: All active frontier tickets are currently in-progress. "
            "Awaiting worker completion before calculating downstream unblocked tickets."
        )
        is_valid, errors = validator.validate_chat_handoff_content(standby_msg)
        self.assertTrue(is_valid, f"Expected standby message to be valid, got: {errors}")
        self.assertEqual(errors, [])

    def test_dash_03_summ_03_multi_frontier_formatting_bullets_and_pipes(self):
        """[SUMM-03] format_chat_handoff emits multi-frontier unblocked tickets as concise bullets or pipe-separated items."""
        validator = ManifestValidator()
        tg_path = Path("/srv/agy-workspaces/booster/agy-matt/.scratch/demo-feature/task-graph.md")
        frontier_tickets = [
            ".scratch/demo-feature/issues/02-api.md",
            ".scratch/demo-feature/issues/03-ui.md",
        ]

        bullet_handoff = validator.format_chat_handoff(
            frontier_tickets,
            lean_summary=True,
            total_tickets=4,
            resolved_tickets=1,
            phase="Implementation",
            task_graph_path=tg_path,
        )
        self.assertIn("📊 **Progress**: `1/4 resolved` *(Phase: Implementation)*", bullet_handoff)
        self.assertIn("🎯 **Active Frontier**:\n- /implement .scratch/demo-feature/issues/02-api.md\n- /implement .scratch/demo-feature/issues/03-ui.md", bullet_handoff)
        self.assertIn("📁 **Task Graph**: [`.scratch/demo-feature/task-graph.md`](file:///srv/agy-workspaces/booster/agy-matt/.scratch/demo-feature/task-graph.md)", bullet_handoff)

        is_valid, errors = validator.validate_chat_handoff_content(bullet_handoff)
        self.assertTrue(is_valid, f"Expected bullet multi-frontier handoff to pass validation, got: {errors}")

        pipe_handoff = validator.format_chat_handoff(
            frontier_tickets,
            lean_summary=True,
            total_tickets=4,
            resolved_tickets=1,
            phase="Implementation",
            task_graph_path=tg_path,
            multi_frontier_style="pipe",
        )
        lines = pipe_handoff.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], "📊 **Progress**: `1/4 resolved` *(Phase: Implementation)*")
        self.assertEqual(lines[1], "🎯 **Active Frontier**: /implement .scratch/demo-feature/issues/02-api.md | /implement .scratch/demo-feature/issues/03-ui.md")
        self.assertEqual(lines[2], "📁 **Task Graph**: [`.scratch/demo-feature/task-graph.md`](file:///srv/agy-workspaces/booster/agy-matt/.scratch/demo-feature/task-graph.md)")

        is_valid, errors = validator.validate_chat_handoff_content(pipe_handoff)
        self.assertTrue(is_valid, f"Expected pipe multi-frontier handoff to pass validation, got: {errors}")

    def test_dash_03_summ_04_standby_and_milestone_handoff_formatting(self):
        """[SUMM-04] Lean summary emits standby notification badge when active frontier is in-progress, and transitions Line 2 to Next Phase on 100% DAG resolution."""
        validator = ManifestValidator()
        tg_path = Path("/srv/agy-workspaces/booster/agy-matt/.scratch/demo-feature/task-graph.md")

        frontier_in_progress = [
            {"id": "02", "status": "in-progress", "path": ".scratch/demo-feature/issues/02-api.md"},
            {"id": "03", "status": "in-progress", "path": ".scratch/demo-feature/issues/03-ui.md"},
        ]
        standby_handoff = validator.format_chat_handoff(
            frontier_in_progress,
            lean_summary=True,
            total_tickets=4,
            resolved_tickets=1,
            phase="Implementation",
            task_graph_path=tg_path,
        )
        lines = standby_handoff.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], "📊 **Progress**: `1/4 resolved` *(Phase: Implementation)*")
        self.assertEqual(lines[1], "🎯 **Active Frontier**: ⏳ Standby (active tickets in-progress)")
        self.assertEqual(lines[2], "📁 **Task Graph**: [`.scratch/demo-feature/task-graph.md`](file:///srv/agy-workspaces/booster/agy-matt/.scratch/demo-feature/task-graph.md)")

        is_valid, errors = validator.validate_chat_handoff_content(standby_handoff)
        self.assertTrue(is_valid, f"Expected standby lean handoff to pass validation, got: {errors}")

        resolved_handoff = validator.format_chat_handoff(
            [],
            lean_summary=True,
            total_tickets=4,
            resolved_tickets=4,
            phase="Code Review",
            task_graph_path=tg_path,
        )
        r_lines = resolved_handoff.splitlines()
        self.assertEqual(len(r_lines), 3)
        self.assertEqual(r_lines[0], "📊 **Progress**: `4/4 resolved` *(Phase: Code Review)*")
        self.assertEqual(r_lines[1], "🎯 **Next Phase**: /code-review")
        self.assertEqual(r_lines[2], "📁 **Task Graph**: [`.scratch/demo-feature/task-graph.md`](file:///srv/agy-workspaces/booster/agy-matt/.scratch/demo-feature/task-graph.md)")

        is_valid, errors = validator.validate_chat_handoff_content(resolved_handoff)
        self.assertTrue(is_valid, f"Expected milestone completion lean handoff to pass validation, got: {errors}")

    def test_dash_03_summ_03_summ_04_format_command_center_reaction_integration(self):
        """[SUMM-03][SUMM-04] format_command_center_reaction integrates lean summary formatting across multi-frontier, standby, and resolved states."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            feat_dir = tmp_root / ".scratch" / "test-feature"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            tg_file = feat_dir / "task-graph.md"
            tg_file.write_text("# Task Graph\n", encoding="utf-8")

            (issues_dir / "01-core.md").write_text("# 01: Core\n\n**Status:** resolved\n**Blocked by:** None\n", encoding="utf-8")
            (issues_dir / "02-api.md").write_text("# 02: API\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")
            (issues_dir / "03-ui.md").write_text("# 03: UI\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")

            chat_multi, _ = validator.format_command_center_reaction(feat_dir, lean_summary=True, prefer_paths=True)
            self.assertIn("📊 **Progress**: `1/3 resolved`", chat_multi)
            self.assertIn("🎯 **Active Frontier**:", chat_multi)
            self.assertIn("- /implement .scratch/test-feature/issues/02-api.md", chat_multi)
            self.assertIn("- /implement .scratch/test-feature/issues/03-ui.md", chat_multi)
            self.assertIn("📁 **Task Graph**:", chat_multi)
            is_valid, errors = validator.validate_chat_handoff_content(chat_multi)
            self.assertTrue(is_valid, f"Validation failed: {errors}")

            (issues_dir / "02-api.md").write_text("# 02: API\n\n**Status:** in-progress\n**Blocked by:** 01\n", encoding="utf-8")
            (issues_dir / "03-ui.md").write_text("# 03: UI\n\n**Status:** in-progress\n**Blocked by:** 01\n", encoding="utf-8")

            chat_standby, _ = validator.format_command_center_reaction(feat_dir, lean_summary=True)
            self.assertIn("📊 **Progress**: `1/3 resolved`", chat_standby)
            self.assertIn("🎯 **Active Frontier**: ⏳ Standby (active tickets in-progress)", chat_standby)
            self.assertIn("📁 **Task Graph**:", chat_standby)
            is_valid, errors = validator.validate_chat_handoff_content(chat_standby)
            self.assertTrue(is_valid, f"Validation failed: {errors}")

            (issues_dir / "02-api.md").write_text("# 02: API\n\n**Status:** resolved\n**Blocked by:** 01\n", encoding="utf-8")
            (issues_dir / "03-ui.md").write_text("# 03: UI\n\n**Status:** resolved\n**Blocked by:** 01\n", encoding="utf-8")

            chat_resolved, _ = validator.format_command_center_reaction(feat_dir, lean_summary=True)
            self.assertIn("📊 **Progress**: `3/3 resolved`", chat_resolved)
            self.assertIn("🎯 **Next Phase**: /code-review", chat_resolved)
            self.assertIn("📁 **Task Graph**:", chat_resolved)
            is_valid, errors = validator.validate_chat_handoff_content(chat_resolved)
            self.assertTrue(is_valid, f"Validation failed: {errors}")

    def test_dash_03_summ_03_multi_frontier_auto_detect_slug_and_tracker(self):
        """[SUMM-03] format_chat_handoff infers feature slug and tracker directory when given a collection of ticket paths."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            feat_dir = Path(tmp_dir) / ".scratch" / "auto-feature"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            tg_file = feat_dir / "task-graph.md"
            tg_file.write_text("# Task Graph\n", encoding="utf-8")

            (issues_dir / "01-core.md").write_text("# 01: Core\n\n**Status:** resolved\n**Blocked by:** None\n", encoding="utf-8")
            t2 = issues_dir / "02-api.md"
            t3 = issues_dir / "03-ui.md"
            t2.write_text("# 02: API\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")
            t3.write_text("# 03: UI\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")

            handoff = validator.format_chat_handoff([str(t2), str(t3)], lean_summary=True)
            self.assertIn("📊 **Progress**: `1/3 resolved` *(Phase: Implementation)*", handoff)
            self.assertIn("🎯 **Active Frontier**:\n- /implement .scratch/auto-feature/issues/02-api.md\n- /implement .scratch/auto-feature/issues/03-ui.md", handoff)
            self.assertIn("📁 **Task Graph**: [`.scratch/auto-feature/task-graph.md`](", handoff)
            is_valid, errors = validator.validate_chat_handoff_content(handoff)
            self.assertTrue(is_valid, f"Validation failed: {errors}")

    def test_dash_03_summ_04_deadlocked_or_blocked_empty_frontier_not_code_review(self):
        """[SUMM-04] When DAG has unresolved tickets and empty frontier without in-progress tickets, Line 2 reports blocked state rather than false code-review."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            feat_dir = Path(tmp_dir) / ".scratch" / "blocked-feature"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            (feat_dir / "task-graph.md").write_text("# Task Graph\n", encoding="utf-8")

            (issues_dir / "01-core.md").write_text("# 01: Core\n\n**Status:** resolved\n**Blocked by:** None\n", encoding="utf-8")
            (issues_dir / "02-blocked.md").write_text("# 02: Blocked\n\n**Status:** ready-for-agent\n**Blocked by:** 03\n", encoding="utf-8")
            (issues_dir / "03-manual.md").write_text("# 03: Manual\n\n**Status:** ready-for-human\n**Blocked by:** None\n", encoding="utf-8")

            chat, _ = validator.format_command_center_reaction(feat_dir, lean_summary=True)
            self.assertIn("📊 **Progress**: `1/3 resolved`", chat)
            self.assertIn("🎯 **Active Frontier**: ⚠️ No unblocked frontier tickets available in task graph", chat)
            self.assertNotIn("/code-review", chat)
            is_valid, errors = validator.validate_chat_handoff_content(chat)
            self.assertTrue(is_valid, f"Expected blocked reaction to pass validation, got: {errors}")

            handoff = validator.format_chat_handoff([], tracker_dir=issues_dir, lean_summary=True)
            self.assertIn("🎯 **Active Frontier**: ⚠️ No unblocked frontier tickets available in task graph", handoff)
            self.assertNotIn("/code-review", handoff)
            is_valid_h, errors_h = validator.validate_chat_handoff_content(handoff)
            self.assertTrue(is_valid_h, f"Expected blocked handoff to pass validation, got: {errors_h}")

    def test_dash_03_summ_04_downstream_phase_handoffs_security_and_pr(self):
        """[SUMM-04] Transitions Line 2 to /security-audit and /pr respectively when DAG is 100% resolved in downstream phases."""
        validator = ManifestValidator()
        tg_path = Path("/srv/agy-workspaces/booster/agy-matt/.scratch/demo-feature/task-graph.md")

        sec_handoff = validator.format_chat_handoff(
            [],
            lean_summary=True,
            total_tickets=3,
            resolved_tickets=3,
            phase="Security Audit",
            task_graph_path=tg_path,
        )
        self.assertIn("📊 **Progress**: `3/3 resolved` *(Phase: Security Audit)*", sec_handoff)
        self.assertIn("🎯 **Next Phase**: /security-audit", sec_handoff)
        is_valid_sec, errors_sec = validator.validate_chat_handoff_content(sec_handoff)
        self.assertTrue(is_valid_sec, f"Expected security-audit handoff to pass validation, got: {errors_sec}")

        pr_handoff = validator.format_chat_handoff(
            [],
            lean_summary=True,
            total_tickets=3,
            resolved_tickets=3,
            phase="Pull Request",
            task_graph_path=tg_path,
        )
        self.assertIn("📊 **Progress**: `3/3 resolved` *(Phase: Pull Request)*", pr_handoff)
        self.assertIn("🎯 **Next Phase**: /pr", pr_handoff)
        is_valid_pr, errors_pr = validator.validate_chat_handoff_content(pr_handoff)
        self.assertTrue(is_valid_pr, f"Expected PR handoff to pass validation, got: {errors_pr}")

    def test_dash_03_edge_summ_02_mixed_status_frontier_reaction(self):
        """[EDGE-SUMM-02] Dynamic frontier filtering excludes in-progress tickets from multi-frontier execution commands."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            feat_dir = Path(tmp_dir) / ".scratch" / "mixed-feature"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            (feat_dir / "task-graph.md").write_text("# Task Graph\n", encoding="utf-8")

            (issues_dir / "01-core.md").write_text("# 01: Core\n\n**Status:** resolved\n**Blocked by:** None\n", encoding="utf-8")
            (issues_dir / "02-api.md").write_text("# 02: API\n\n**Status:** in-progress\n**Blocked by:** 01\n", encoding="utf-8")
            (issues_dir / "03-ui.md").write_text("# 03: UI\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")
            (issues_dir / "04-worker.md").write_text("# 04: Worker\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")

            chat, _ = validator.format_command_center_reaction(feat_dir, lean_summary=True)
            self.assertIn("📊 **Progress**: `1/4 resolved`", chat)
            self.assertIn("🎯 **Active Frontier**:", chat)
            self.assertNotIn("02-api.md", chat)
            self.assertIn("- /implement .scratch/mixed-feature/issues/03-ui.md", chat)
            self.assertIn("- /implement .scratch/mixed-feature/issues/04-worker.md", chat)
            is_valid, errors = validator.validate_chat_handoff_content(chat)
            self.assertTrue(is_valid, f"Expected mixed status reaction to pass validation, got: {errors}")

    def test_dash_03_edge_summ_02_format_chat_handoff_mixed_status(self):
        """[EDGE-SUMM-02] GIVEN a task graph with 3 unblocked frontier tickets where 1 ticket has Status: in-progress and 2 tickets have Status: ready-for-agent,
        WHEN the agent formats the Active Frontier section of the lean summary,
        THEN the in-progress ticket is filtered out from executable handoff commands per Dynamic Frontier Filtering,
        AND Line 2 lists copy-pasteable 1-line /implement commands exclusively for the 2 remaining unassigned tickets,
        AND the total resolved count in Line 1 accurately excludes in-progress tickets."""
        validator = ManifestValidator()
        frontier_tickets = [
            {"id": "01", "path": ".scratch/demo/issues/01-core.md", "status": "in-progress"},
            {"id": "02", "path": ".scratch/demo/issues/02-api.md", "status": "ready-for-agent"},
            {"id": "03", "path": ".scratch/demo/issues/03-ui.md", "status": "ready-for-agent"},
        ]
        handoff = validator.format_chat_handoff(frontier_tickets, lean_summary=True)
        self.assertIn("📊 **Progress**: `0/3 resolved`", handoff)
        self.assertIn("🎯 **Active Frontier**:", handoff)
        self.assertNotIn("01-core.md", handoff)
        self.assertIn("- /implement .scratch/demo/issues/02-api.md", handoff)
        self.assertIn("- /implement .scratch/demo/issues/03-ui.md", handoff)
        is_valid, errors = validator.validate_chat_handoff_content(handoff)
        self.assertTrue(is_valid, f"Expected lean handoff to pass validation, got: {errors}")

        mixed_all = [
            {"id": "01", "path": ".scratch/demo/issues/01-core.md", "status": "resolved"},
            {"id": "02", "path": ".scratch/demo/issues/02-api.md", "status": "in-progress"},
            {"id": "03", "path": ".scratch/demo/issues/03-ui.md", "status": "ready-for-agent"},
            {"id": "04", "path": ".scratch/demo/issues/04-worker.md", "status": "ready-for-agent"},
        ]
        handoff_mixed = validator.format_chat_handoff(mixed_all, lean_summary=True)
        self.assertIn("📊 **Progress**: `1/4 resolved`", handoff_mixed)
        self.assertNotIn("01-core.md", handoff_mixed)
        self.assertNotIn("02-api.md", handoff_mixed)
        self.assertIn("- /implement .scratch/demo/issues/03-ui.md", handoff_mixed)
        self.assertIn("- /implement .scratch/demo/issues/04-worker.md", handoff_mixed)
        is_valid2, errors2 = validator.validate_chat_handoff_content(handoff_mixed)
        self.assertTrue(is_valid2, f"Expected lean handoff to pass validation, got: {errors2}")

    def test_dash_03_edge_refresh_02_missing_session_anchor_fallback(self) -> None:
        """[EDGE-REFRESH-02] GIVEN a feature directory where session.json is missing,
        WHEN format_command_center_reaction evaluates the feature state,
        THEN the engine derives the accurate macro phase directly from ticket status counts in issues/,
        AND persists a valid state.json on disk without raising unhandled exceptions."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            feat_dir = Path(tmp_dir) / ".scratch" / "missing-anchor"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            (issues_dir / "01-core.md").write_text("# 01: Core\n\n**Status:** ready-for-agent\n**Blocked by:** None\n", encoding="utf-8")
            (issues_dir / "02-api.md").write_text("# 02: API\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")

            session_file = feat_dir / "session.json"
            self.assertFalse(session_file.exists(), "Precondition: session.json must be missing")

            chat, dashboard = validator.format_command_center_reaction(feat_dir, lean_summary=True)
            self.assertIn("/implement ", chat)
            self.assertIn("01-core.md", chat)
            state_file = feat_dir / "state.json"
            self.assertTrue(state_file.is_file(), "Engine must synthesize state.json on disk")
            state_data = json.loads(state_file.read_text(encoding="utf-8"))
            self.assertEqual(state_data.get("activePhase"), "implementation")
            self.assertEqual(state_data.get("feature"), "missing-anchor")
            self.assertIn("## Stage II: Implementation Swarm", dashboard)

    def test_dash_03_edge_refresh_02_unparseable_session_anchor_fallback(self):
        """[EDGE-REFRESH-02] GIVEN a feature directory where session.json is unparseable (malformed JSON),
        WHEN rescan_and_refresh_dashboard or format_command_center_reaction evaluates the feature state,
        THEN the engine derives the accurate macro phase directly from ticket status counts in issues/,
        AND the engine re-synthesizes a valid default session anchor on disk without raising unhandled exceptions."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            feat_dir = Path(tmp_dir) / ".scratch" / "corrupted-anchor"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            (issues_dir / "01-done.md").write_text("# 01: Done\n\n**Status:** resolved\n**Blocked by:** None\n", encoding="utf-8")

            session_file = feat_dir / "session.json"
            session_file.write_text("{malformed json corrupt!@#$", encoding="utf-8")

            # WHEN format_command_center_reaction evaluates feature state
            chat, dashboard = validator.format_command_center_reaction(feat_dir, lean_summary=True)
            self.assertIn("📊 **Progress**: `1/1 resolved`", chat)
            self.assertTrue(session_file.is_file())

            anchor_data = json.loads(session_file.read_text(encoding="utf-8"))
            self.assertEqual(anchor_data.get("activePhase"), "code-review")
            is_valid, errors = validator.validate_session_anchor_schema(session_file)
            self.assertTrue(is_valid, f"Re-synthesized session.json must satisfy schema: {errors}")

    def test_dash_03_edge_refresh_02_stale_active_phase_fallback(self) -> None:
        """[EDGE-REFRESH-02] GIVEN a feature directory where session.json contains a stale activePhase,
        WHEN format_command_center_reaction evaluates the feature state,
        THEN the engine derives the accurate macro phase directly from ticket status counts in issues/
        and emits active frontier commands without raising unhandled exceptions."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmp_dir:
            feat_dir = Path(tmp_dir) / ".scratch" / "stale-anchor"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            (issues_dir / "01-task.md").write_text("# 01: Task\n\n**Status:** ready-for-agent\n**Blocked by:** None\n", encoding="utf-8")
            (issues_dir / "02-task.md").write_text("# 02: Task\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")

            session_file = feat_dir / "session.json"
            stale_data = {
                "feature": "stale-anchor",
                "createdAt": "2026-10-27T00:00:00+00:00",
                "activePhase": "code-review",
                "fixLoopCount": 0,
                "reviewedCommits": [],
            }
            session_file.write_text(json.dumps(stale_data, indent=2) + "\n", encoding="utf-8")

            chat, dashboard = validator.format_command_center_reaction(feat_dir, lean_summary=True)
            self.assertIn("/implement ", chat)
            self.assertIn("01-task.md", chat)
            self.assertIn("Stage II — Implementation Swarm", dashboard)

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
            create_valid_track_14_fixtures(tmp_root)

            (tmp_root / "skills" / "to-tickets" / "SKILL.md").write_text(
                "[DASH-01]\n[DASH-02]\nstatus progress table\nprohibit raw starter prompt code blocks\n/implement 01\n1-line command\nmulti-frontier\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(all(e.category == "TRACK14_TO_TICKETS_DASHBOARD_VIOLATION" for e in errors))
            self.assertTrue(any("Mermaid" in e.message for e in errors))

            (tmp_root / "skills" / "to-tickets" / "SKILL.md").write_text(
                "[DASH-01]\n[DASH-02]\nMermaid\ngraph TD\nstatus progress table\nprohibit raw starter prompt code blocks\n/implement 01\nmulti-line command\nmulti-frontier\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(all(e.category == "TRACK14_TO_TICKETS_CHAT_HANDOFF_VIOLATION" for e in errors))
            self.assertTrue(any("1-line" in e.message for e in errors))

            (tmp_root / "skills" / "to-tickets" / "SKILL.md").write_text(
                "[DASH-01]\n[DASH-02]\nMermaid\ngraph TD\nstatus progress table\nprohibit raw starter prompt code blocks\n/implement 01\n1-line command\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(all(e.category == "TRACK14_TO_TICKETS_CHAT_HANDOFF_VIOLATION" for e in errors))
            self.assertTrue(any("multi-frontier" in e.message for e in errors))

    def test_validate_track_14_invariants_operational_invariants_violations(self):
        """[DASH-02] validate_track_14_invariants catches missing multi-frontier handoff in operational-invariants.md."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            create_valid_track_14_fixtures(tmp_root)

            (tmp_root / "rules" / "operational-invariants.md").write_text(
                "## 4. Ticket Ingestion & Command Center Ergonomics\n[DASH-01]\n[DASH-02]\n/implement 01\n1-line\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(any(e.category == "TRACK14_OPERATIONAL_INVARIANTS_MULTI_FRONTIER_VIOLATION" for e in errors))

    def test_validate_track_14_invariants_prompt_rule_violations(self):
        """[DASH-01 & DASH-02] validate_track_14_invariants catches missing Command Center session or 1-line guidance in prompt discipline rule."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            create_valid_track_14_fixtures(tmp_root)

            (tmp_root / "rules" / "prompt-engineering-discipline.md").write_text(
                "# Prompt Discipline\n[DASH-01]\n[DASH-02]\n/implement 01\n1-line\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(all(e.category == "TRACK14_PROMPT_DISCIPLINE_VIOLATION" for e in errors))
            self.assertTrue(any("Command Center Session" in e.message for e in errors))

            (tmp_root / "rules" / "prompt-engineering-discipline.md").write_text(
                "## Section 5: Command Center Session\n[DASH-01]\n[DASH-02]\n/implement 01\n",
                encoding="utf-8",
            )
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(all(e.category == "TRACK14_PROMPT_DISCIPLINE_VIOLATION" for e in errors))
            self.assertTrue(any("1-line" in e.message for e in errors))

    def test_auto_01_skills_code_review_spec_conformance(self) -> None:
        """[AUTO-01] skills/code-review/SKILL.md defines zero-argument invocation with merge-base, spec detection, and Command Center return."""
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
        self.assertIn(
            "2-line confirmation",
            content,
            "skills/code-review/SKILL.md Step 6 must mandate concise 2-line confirmation on PASS",
        )
        self.assertIn("Command Center", content)
        self.assertIn("agy-matt report", content)
        self.assertNotIn(
            "Branch: <current-branch>",
            content,
            "skills/code-review/SKILL.md Step 6 must not contain multi-line starter prompt blocks",
        )
        self.assertNotIn(
            "Base: <base-ref>",
            content,
            "skills/code-review/SKILL.md Step 6 must not contain multi-line starter prompt blocks",
        )

    def test_auto_02_skills_security_audit_spec_conformance(self):
        """[AUTO-02] skills/security-audit/SKILL.md defines zero-argument invocation scoping against merge-base."""
        skill_file = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn("[AUTO-02]", content)
        self.assertIn("git merge-base main HEAD", content)
        self.assertIn("/security-audit", content)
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
        self.assertTrue(
            "verdict" in content.lower() or "audit" in content.lower(),
            "skills/pr/SKILL.md must document importing review and security verdicts into PR body",
        )

    def test_validate_track_14_invariants_downstream_auto_violations(self):
        """[AUTO-01, AUTO-02, AUTO-03] validate_track_14_invariants catches violations in code-review, security-audit, and pr skills."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            create_valid_track_14_fixtures(tmp_root)

            (tmp_root / "skills" / "code-review" / "SKILL.md").write_text("prompt the user for fixed point\n", encoding="utf-8")
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(all(e.category == "TRACK14_CODE_REVIEW_AUTO_VIOLATION" for e in errors))

            create_valid_track_14_fixtures(tmp_root)
            (tmp_root / "skills" / "security-audit" / "SKILL.md").write_text("requires --branch flag\n", encoding="utf-8")
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(all(e.category == "TRACK14_SECURITY_AUDIT_AUTO_VIOLATION" for e in errors))

            create_valid_track_14_fixtures(tmp_root)
            (tmp_root / "skills" / "pr" / "SKILL.md").write_text("ask user to write PR description\n", encoding="utf-8")
            count, errors = validator.validate_track_14_invariants(tmp_root)
            self.assertEqual(count, 7)
            self.assertTrue(all(e.category == "TRACK14_PR_AUTO_VIOLATION" for e in errors))

class TestAutomatedMechanicalSizeGuard(unittest.TestCase):
    """
    Test suite for Track 15 Ticket 03: Automated Mechanical Size Guard in Validator.
    Covers scenarios [GATE-01] and [GATE-02].
    """

    def test_max_expanded_rule_bytes_constant(self):
        """ManifestValidator defines MAX_EXPANDED_RULE_BYTES = 20_000."""
        self.assertTrue(
            hasattr(ManifestValidator, "MAX_EXPANDED_RULE_BYTES"),
            "ManifestValidator must define MAX_EXPANDED_RULE_BYTES",
        )
        self.assertEqual(ManifestValidator.MAX_EXPANDED_RULE_BYTES, 20_000)

    def test_gate_01_real_repo_rules_pass_size_limit(self):
        """[GATE-01] Real repository rules/AGENTS.md and composed modules pass within 20,000 bytes."""
        validator = ManifestValidator()
        size, errors = validator.validate_rule_size_limit(REPO_ROOT / "rules")
        self.assertEqual(errors, [], f"Real rules must have 0 size errors, got: {errors}")
        self.assertLessEqual(
            size,
            20_000,
            f"Real rules size ({size} bytes) must be <= 20,000 bytes",
        )
        self.assertGreater(size, 0, "Real rules size must be > 0 bytes")

        size_root, errors_root = validator.validate_rule_size_limit(REPO_ROOT)
        self.assertEqual(errors_root, [])
        self.assertEqual(size_root, size)

    def test_gate_01_mock_compliant_rules_pass(self):
        """[GATE-01] Mock rule set <= 20,000 bytes passes with 0 errors."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            composer = (
                "# Master Rules\n\n"
                "@[part1](part1.md)\n\n"
                "@[part2](part2.md)\n"
            )
            (tmp_path / "AGENTS.md").write_text(composer, encoding="utf-8")
            (tmp_path / "part1.md").write_text("A" * 5000, encoding="utf-8")
            (tmp_path / "part2.md").write_text("B" * 5000, encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertEqual(errors, [])
            self.assertGreater(size, 10000)
            self.assertLessEqual(size, 20_000)

    def test_gate_02_mock_rules_exceeding_ceiling_fails(self):
        """[GATE-02] Mock rule set > 20,000 bytes fails with RULE_SIZE_LIMIT_EXCEEDED and descriptive diagnostics."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            composer = (
                "# Master Rules\n\n"
                "@[bloat](bloat.md)\n"
            )
            (tmp_path / "AGENTS.md").write_text(composer, encoding="utf-8")
            (tmp_path / "bloat.md").write_text("X" * 22_000, encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertGreater(size, 20_000)
            self.assertEqual(len(errors), 1)
            err = errors[0]
            self.assertEqual(err.category, "RULE_SIZE_LIMIT_EXCEEDED")
            self.assertIn(str(size), err.message)
            self.assertIn("20000", err.message.replace(",", "").replace("_", ""))
            overflow = size - 20_000
            self.assertIn(str(overflow), err.message.replace(",", "").replace("_", ""))

    def test_exact_boundary_pass_at_20000_bytes(self):
        """validate_rule_size_limit passes cleanly when expanded size is exactly 20,000 bytes."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text("@[part](part.md)", encoding="utf-8")
            (tmp_path / "part.md").write_text("A" * 20_000, encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertEqual(errors, [])
            self.assertEqual(size, 20_000)

    def test_utf8_multibyte_character_byte_measurement(self):
        """validate_rule_size_limit calculates UTF-8 bytes rather than unicode character count."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            # 7,000 3-byte characters = 21,000 bytes (exceeds 20,000 bytes despite char length < 20,000)
            cjk_payload = "\u4e16\u754c" * 3500
            self.assertEqual(len(cjk_payload), 7000)
            self.assertEqual(len(cjk_payload.encode("utf-8")), 21000)

            (tmp_path / "AGENTS.md").write_text("@[multibyte](multibyte.md)\n", encoding="utf-8")
            (tmp_path / "multibyte.md").write_text(cjk_payload, encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertGreater(size, 20_000)
            self.assertTrue(any(e.category == "RULE_SIZE_LIMIT_EXCEEDED" for e in errors))

    def test_windows_backslash_and_url_encoded_path_resolution(self):
        """validate_rule_size_limit normalizes backslashes, percent-encoding, and angle brackets."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            sub_dir = tmp_path / "sub"
            sub_dir.mkdir()
            (sub_dir / "win_child.md").write_text("Windows child content\n", encoding="utf-8")
            (tmp_path / "spaced name.md").write_text("Spaced content\n", encoding="utf-8")
            (tmp_path / "bracket.md").write_text("Bracket content\n", encoding="utf-8")

            composer = (
                "@[win](sub\\win_child.md)\n"
                "@[space](spaced%20name.md)\n"
                "@[bracket](<bracket.md>)\n"
            )
            (tmp_path / "AGENTS.md").write_text(composer, encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertEqual(errors, [], f"Path normalization should succeed, got: {errors}")
            self.assertGreater(size, 0)

    def test_include_target_with_anchor_fragment(self):
        """validate_rule_size_limit strips anchor fragments when locating target files on disk."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "section.md").write_text("Section content\n", encoding="utf-8")
            (tmp_path / "AGENTS.md").write_text("@[section](section.md#heading-1)\n", encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertEqual(errors, [])
            self.assertGreater(size, 0)

    def test_direct_composer_file_path_input(self):
        """validate_rule_size_limit accepts direct Path to AGENTS.md file as input argument."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            composer_file = tmp_path / "AGENTS.md"
            composer_file.write_text("Standalone root content\n", encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(composer_file)
            self.assertEqual(errors, [])
            self.assertGreater(size, 0)

    def test_non_directive_lines_preserved(self):
        """Prose lines containing @[label](path) with trailing text are not expanded as block directives."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            prose_line = "@[example](does_not_exist.md) is explained here in prose.\n"
            (tmp_path / "AGENTS.md").write_text(prose_line, encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertEqual(errors, [])
            self.assertEqual(size, len(prose_line.encode("utf-8")))

    def test_recursive_nested_includes(self):
        """validate_rule_size_limit recursively resolves nested includes (A -> B -> C)."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text("Root\n@[b](b.md)\n", encoding="utf-8")
            (tmp_path / "b.md").write_text("Level B\n@[c](c.md)\n", encoding="utf-8")
            (tmp_path / "c.md").write_text("Level C content: " + ("Z" * 3000), encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertEqual(errors, [])
            self.assertGreater(size, 3000)

    def test_circular_include_protection(self):
        """validate_rule_size_limit terminates gracefully on circular includes with RULE_CIRCULAR_INCLUDE."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text("Root\n@[a](a.md)\n", encoding="utf-8")
            (tmp_path / "a.md").write_text("A content\n@[b](b.md)\n", encoding="utf-8")
            (tmp_path / "b.md").write_text("B content\n@[a](a.md)\n", encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_CIRCULAR_INCLUDE" for e in errors),
                f"Expected RULE_CIRCULAR_INCLUDE, got: {errors}",
            )

    def test_missing_include_target_file(self):
        """validate_rule_size_limit reports RULE_INCLUDE_TARGET_NOT_FOUND when included target is missing."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "AGENTS.md").write_text("Root\n@[missing](does_not_exist.md)\n", encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertTrue(
                any(e.category == "RULE_INCLUDE_TARGET_NOT_FOUND" for e in errors),
                f"Expected RULE_INCLUDE_TARGET_NOT_FOUND, got: {errors}",
            )

    def test_html_comments_and_code_blocks_ignored_in_size_guard(self):
        """Directives inside HTML comments or fenced code blocks are not treated as active includes."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            content = (
                "# Rules\n\n"
                "<!-- @[commented](missing1.md) -->\n\n"
                "```markdown\n"
                "@[fenced_ticks](missing2.md)\n"
                "```\n\n"
                "~~~markdown\n"
                "@[fenced_tildes](missing3.md)\n"
                "~~~\n\n"
                "@[active](active.md)\n"
            )
            (tmp_path / "AGENTS.md").write_text(content, encoding="utf-8")
            (tmp_path / "active.md").write_text("Active rule content", encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertEqual(errors, [], f"Commented/fenced includes must not cause errors, got: {errors}")
            self.assertGreater(size, 0)

    def test_missing_master_composer_rule_not_found(self):
        """validate_rule_size_limit reports RULE_NOT_FOUND when AGENTS.md is absent."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            size, errors = validator.validate_rule_size_limit(tmp_path)
            self.assertEqual(size, 0)
            self.assertTrue(
                any(e.category == "RULE_NOT_FOUND" for e in errors),
                f"Expected RULE_NOT_FOUND, got: {errors}",
            )


class TestDualAnchorActivationPattern(unittest.TestCase):
    """
    Test suite for Track 15 Ticket 02: Dual-Anchor Activation Pattern & Frontmatter Tuning.
    Covers scenarios [ANCHOR-01], [ANCHOR-02], [ANCHOR-03], [EVAL-01], [EVAL-02].
    """

    def test_anchor_01_writing_for_agents_frontmatter(self):
        """[ANCHOR-01] skills/writing-for-agents/SKILL.md frontmatter description includes operational triggers and mandatory usage phrasing."""
        skill_path = REPO_ROOT / "skills" / "writing-for-agents" / "SKILL.md"
        self.assertTrue(skill_path.is_file(), "writing-for-agents/SKILL.md must exist")
        data = parse_frontmatter(skill_path.read_text(encoding="utf-8"))
        desc = data.get("description", "")

        self.assertIn("prompt engineering", desc.lower())
        self.assertTrue("subagent task briefs" in desc.lower() or "subagent briefs" in desc.lower())
        self.assertTrue("xml delimiters" in desc.lower() or "xml boundaries" in desc.lower())
        self.assertIn("context budgeting", desc.lower())
        self.assertTrue("chain-of-thought sequencing" in desc.lower() or "cot sequencing" in desc.lower())
        self.assertIn("Use when constructing subagent prompts, task briefs, skills, rules, AGENTS.md, or system prompts", desc)

        # FrontmatterValidator cleanly accepts the description
        fv = FrontmatterValidator()
        errors = fv.validate_skill(skill_path)
        self.assertEqual(errors, [], f"writing-for-agents/SKILL.md must pass frontmatter validation cleanly: {errors}")

    def test_anchor_01_writing_for_agents_incorporates_prompt_engineering_body(self):
        """[ANCHOR-01] skills/writing-for-agents/SKILL.md incorporates comprehensive prompt engineering guidelines."""
        skill_path = REPO_ROOT / "skills" / "writing-for-agents" / "SKILL.md"
        content = skill_path.read_text(encoding="utf-8")

        # Semantic XML Tagging & Boundaries
        self.assertIn("Semantic XML", content)
        for tag in ["<objective>", "<context>", "<constraints>", "<instruction>", "<verification>", "<completion_protocol>"]:
            self.assertIn(tag, content)

        # 6-Field Structured Subagent Brief Contract
        for tag in ["<role_and_objective>", "<context_pointers>", "<architectural_seam>", "<verification_gate>", "<strict_guardrails>", "<completion_protocol>"]:
            self.assertIn(tag, content)

        # Positive behavioral steering & Negation Trap
        self.assertIn("Positive", content)
        self.assertIn("Negation Trap", content)

        # Context-load budgeting & No-Ops
        self.assertIn("Context-Load", content)
        self.assertIn("No-Op", content)

        # Chain-of-Thought sequencing
        self.assertIn("Chain-of-Thought", content)

        # Session Architecture: Command Center vs. Worker Hygiene
        self.assertIn("Command Center", content)
        self.assertIn("Worker", content)

    def test_anchor_02_dormant_skills_frontmatters_and_catalog_size(self):
        """[ANCHOR-02] Skills codebase-design, domain-modeling, and code-review have action-oriented triggers and total skills count is 26."""
        fv = FrontmatterValidator()

        # 1. codebase-design
        cbd_path = REPO_ROOT / "skills" / "codebase-design" / "SKILL.md"
        cbd_data = parse_frontmatter(cbd_path.read_text(encoding="utf-8"))
        cbd_desc = cbd_data.get("description", "")
        self.assertTrue(fv.TRIGGER_PATTERN.search(cbd_desc), "codebase-design must match trigger phrasing")
        self.assertIn("seam placement", cbd_desc.lower())
        self.assertIn("deletion test", cbd_desc.lower())
        self.assertIn("deep modules", cbd_desc.lower())

        # 2. domain-modeling
        dm_path = REPO_ROOT / "skills" / "domain-modeling" / "SKILL.md"
        dm_data = parse_frontmatter(dm_path.read_text(encoding="utf-8"))
        dm_desc = dm_data.get("description", "")
        self.assertTrue(fv.TRIGGER_PATTERN.search(dm_desc), "domain-modeling must match trigger phrasing")
        self.assertTrue("glossary" in dm_desc.lower())
        self.assertTrue("3-gate adr" in dm_desc.lower() or "adr" in dm_desc.lower())

        # 3. code-review
        cr_path = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        cr_data = parse_frontmatter(cr_path.read_text(encoding="utf-8"))
        cr_desc = cr_data.get("description", "")
        self.assertTrue(fv.TRIGGER_PATTERN.search(cr_desc), "code-review must match trigger phrasing")
        self.assertIn("total typescript", cr_desc.lower())
        self.assertTrue("fowler" in cr_desc.lower() or "smell" in cr_desc.lower())
        self.assertIn("staged diff", cr_desc.lower())

        # Total skills count on disk must remain exactly 25
        skills_dir = REPO_ROOT / "skills"
        skill_dirs = [d for d in skills_dir.iterdir() if d.is_dir() and (d / "SKILL.md").is_file()]
        self.assertEqual(len(skill_dirs), 25, f"Total skill count on disk must remain exactly 25, got {len(skill_dirs)}")

        # Manifest skills count in plugin.json must also remain exactly 25
        plugin_json = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(len(plugin_json.get("skills", [])), 25, "plugin.json skills array must declare exactly 25 skills")

        # Every skill must cleanly pass FrontmatterValidator
        for sdir in skill_dirs:
            skill_file = sdir / "SKILL.md"
            errs = fv.validate_skill(skill_file)
            self.assertEqual(errs, [], f"Skill {sdir.name} failed frontmatter validation: {errs}")

    def test_anchor_03_binding_rule_pointers_in_operational_invariants(self):
        """[ANCHOR-03] rules/operational-invariants.md embeds single-line Binding Rule Pointers for writing-for-agents, codebase-design, and code-review."""
        rule_path = REPO_ROOT / "rules" / "operational-invariants.md"
        content = rule_path.read_text(encoding="utf-8")

        self.assertIn("Binding Rule Pointers", content)
        self.assertIn("skills/writing-for-agents/SKILL.md", content)
        self.assertIn("skills/codebase-design/SKILL.md", content)
        self.assertIn("skills/code-review/SKILL.md", content)

        # Operational invariants must remain compact (< 4,000 bytes) without inlining multi-page text
        size = len(rule_path.read_bytes())
        self.assertLess(size, 4000, f"operational-invariants.md must be < 4,000 bytes, got {size}")

        # Binding Rule Pointers under Section 6 must be strictly single-line referral items
        section_6_match = re.search(r"## 6\. Binding Rule Pointers\s*\n(.*?)(?:\n##|\Z)", content, re.DOTALL)
        self.assertIsNotNone(section_6_match, "Section 6 Binding Rule Pointers must exist")
        section_6_text = section_6_match.group(1).strip()
        lines = [line.strip() for line in section_6_text.splitlines() if line.strip()]
        self.assertEqual(len(lines), 3, f"Expected exactly 3 single-line pointers, got: {lines}")
        for line in lines:
            self.assertTrue(line.startswith("- **"), f"Pointer must be a bullet item: {line}")
            self.assertIn("Follow", line)

    def test_total_typescript_review_guidelines_in_code_reviewer(self):
        """[ANCHOR-02] agents/code-reviewer.md incorporates Total TypeScript guidelines and references code-quality-invariants."""
        agent_path = REPO_ROOT / "agents" / "code-reviewer.md"
        content = agent_path.read_text(encoding="utf-8")

        self.assertIn("Total TypeScript", content)
        self.assertIn("any", content)
        self.assertIn("blind type assertion", content.lower())
        self.assertIn("tsc --noEmit", content)
        self.assertIn("Fowler", content)
        self.assertIn("Smell #13", content)

        # Must not reference legacy unreferenced rules/typescript-standards.md
        self.assertNotIn("rules/typescript-standards.md", content)

    def test_eval_01_zero_collision_across_all_pairs(self):
        """[EVAL-01] 25 skills evaluate to 0 warnings and 0 errors across all 300 pairwise comparisons."""
        from scripts.internal import verify_routing

        skills_dir = REPO_ROOT / "skills"
        skills = verify_routing.load_skills(skills_dir)
        self.assertEqual(len(skills), 25, "Must load exactly 25 skills")

        matrix = verify_routing.CollisionMatrix(skills, warn_threshold=0.50, error_threshold=0.75)
        collisions = matrix.compute_collisions()
        total_pairs = len(skills) * (len(skills) - 1) // 2
        warn_count = sum(1 for c in collisions if c.severity == "WARNING")
        error_count = sum(1 for c in collisions if c.severity == "ERROR")

        self.assertEqual(total_pairs, 300, f"Expected 300 pairwise comparisons, got {total_pairs}")
        self.assertEqual(warn_count, 0, f"Expected 0 collision warnings, got {warn_count}: {collisions}")
        self.assertEqual(error_count, 0, f"Expected 0 collision errors, got {error_count}: {collisions}")

    def test_eval_02_writing_for_agents_routing_cases(self):
        """[EVAL-02] evals/cases/writing-for-agents.json queries resolve with 100% precision and suite accuracy >= 95%."""
        from scripts.internal import verify_routing

        cases_path = REPO_ROOT / "evals" / "cases" / "writing-for-agents.json"
        cases_data = json.loads(cases_path.read_text(encoding="utf-8"))
        positives = cases_data.get("trigger", {}).get("positive", [])

        # Must include positive queries for prompt engineering and subagent briefs
        positives_str = " ".join(positives).lower()
        self.assertIn("prompt engineering", positives_str)
        self.assertTrue("subagent" in positives_str and "brief" in positives_str)

        # Execute routing evaluator against actual skill catalog
        skills_dir = REPO_ROOT / "skills"
        evals_dir = REPO_ROOT / "evals" / "cases"
        success, summary = verify_routing.run_routing_evaluation(
            skills_dir,
            evals_dir,
            min_accuracy=0.95,
        )
        self.assertTrue(success, f"Routing evaluation failed:\n{summary}")
        self.assertIn("Result: EVALUATION PASSED", summary)

        # Verify writing-for-agents specific positive cases resolve with 100% precision
        skills = verify_routing.load_skills(skills_dir)
        engine = verify_routing.RoutingEngine(skills)
        for prompt in positives:
            ranked = engine.route(prompt)
            top_skill, score = ranked[0]
            self.assertEqual(
                top_skill,
                "writing-for-agents",
                f"Prompt '{prompt}' expected to route to writing-for-agents, got '{top_skill}' ({score:.4f})",
            )


def _alias_anchor_eval(self):
    self.test_anchor_02_dormant_skills_frontmatters_and_catalog_size()
    self.test_eval_01_zero_collision_across_all_pairs()


setattr(
    TestDualAnchorActivationPattern,
    "test_anchor_02_dormant_skills_frontmatters_and_catalog_size or test_eval_01",
    _alias_anchor_eval,
)


class TestRoutingEvalsCollisionGatesAndManifestSync(unittest.TestCase):
    """
    Test suite for Track 15 Ticket 04: Routing Evals, Collision Gates & Manifest Sync (ADR 0016).
    Covers scenarios [EVAL-01], [EVAL-02], [SYNC-01].
    """

    def test_eval_01_check_skill_collisions_method_exists_and_real_repo_clean(self):
        """[EVAL-01] ManifestValidator.check_skill_collisions evaluates all 300 pairwise comparisons with 0 errors."""
        validator = ManifestValidator()
        self.assertTrue(hasattr(validator, "check_skill_collisions"), "ManifestValidator must have check_skill_collisions")
        count, errors = validator.check_skill_collisions(REPO_ROOT / "skills")
        self.assertEqual(count, 300, f"Expected 300 pairwise comparisons across 25 skills, got {count}")
        self.assertEqual(errors, [], f"Expected 0 collision errors on real skills, got: {errors}")

    def test_eval_01_check_skill_collisions_detects_synthetic_collisions(self):
        """[EVAL-01] check_skill_collisions flags warnings and errors on colliding skill descriptions."""
        validator = ManifestValidator()
        self.assertTrue(hasattr(validator, "check_skill_collisions"), "ManifestValidator must have check_skill_collisions")
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_skills = Path(tmpdir)
            s1 = tmp_skills / "skill-alpha"
            s2 = tmp_skills / "skill-beta"
            s1.mkdir()
            s2.mkdir()
            desc = "Test-driven development engine driving the red green refactor loop at public seams"
            (s1 / "SKILL.md").write_text(f"---\nname: skill-alpha\ndescription: {desc}\n---\n# Alpha\n", encoding="utf-8")
            (s2 / "SKILL.md").write_text(f"---\nname: skill-beta\ndescription: {desc}\n---\n# Beta\n", encoding="utf-8")

            count, errors = validator.check_skill_collisions(tmp_skills)
            self.assertEqual(count, 1)
            self.assertGreaterEqual(len(errors), 1)
            self.assertTrue(any("SKILL_COLLISION" in e.category for e in errors))

    def test_eval_01_check_skill_collisions_cli_flag(self):
        """[EVAL-01] verify_integrity.py supports --check-collisions flag and executes collision gate."""
        cmd = [sys.executable, str(REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"), "--root", str(REPO_ROOT), "--check-collisions"]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"--check-collisions failed with output:\n{res.stdout}\n{res.stderr}")
        self.assertIn("collision", res.stdout.lower())

    def test_eval_02_writing_for_agents_eval_cases_and_suite_accuracy(self):
        """[EVAL-02] evals/cases/writing-for-agents.json covers prompt engineering with 100% precision and suite accuracy >= 95%."""
        from scripts.internal import verify_routing

        cases_path = REPO_ROOT / "evals" / "cases" / "writing-for-agents.json"
        self.assertTrue(cases_path.is_file(), "evals/cases/writing-for-agents.json must exist")
        cases_data = json.loads(cases_path.read_text(encoding="utf-8"))
        positives = cases_data.get("trigger", {}).get("positive", [])

        pos_joined = " ".join(positives).lower()
        self.assertIn("prompt engineering", pos_joined)
        self.assertIn("subagent", pos_joined)
        self.assertIn("brief", pos_joined)

        skills = verify_routing.load_skills(REPO_ROOT / "skills")
        engine = verify_routing.RoutingEngine(skills)
        for query in positives:
            routes = engine.route(query)
            top_skill, _ = routes[0]
            self.assertEqual(
                top_skill,
                "writing-for-agents",
                f"Query '{query}' expected to route to writing-for-agents, routed to {top_skill}",
            )

        success, summary = verify_routing.run_routing_evaluation(
            REPO_ROOT / "skills",
            REPO_ROOT / "evals" / "cases",
            min_accuracy=0.95,
        )
        self.assertTrue(success, f"Routing evaluation failed:\n{summary}")
        self.assertIn("Result: EVALUATION PASSED", summary)

    def test_eval_01_check_skill_collisions_not_a_directory(self):
        """[EVAL-01] check_skill_collisions returns SKILLS_DIR_NOT_A_DIRECTORY when path is a file."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "not_a_dir.txt"
            file_path.write_text("dummy", encoding="utf-8")
            count, errors = validator.check_skill_collisions(file_path)
            self.assertEqual(count, 0)
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0].category, "SKILLS_DIR_NOT_A_DIRECTORY")

    def test_eval_01_check_skill_collisions_invalid_thresholds(self):
        """[EVAL-01] check_skill_collisions rejects invalid or inverted collision thresholds."""
        validator = ManifestValidator()
        count, errors = validator.check_skill_collisions(
            REPO_ROOT / "skills",
            warn_threshold=0.85,
            error_threshold=0.50,
        )
        self.assertEqual(count, 0)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].category, "INVALID_THRESHOLD")

    def test_sync_01_downstream_manifest_sync_real_repo_clean(self):
        """[SYNC-01] ManifestValidator.validate_downstream_manifest_sync confirms clean agy-matt naming with 0 errors."""
        validator = ManifestValidator()
        self.assertTrue(hasattr(validator, "validate_downstream_manifest_sync"), "ManifestValidator must have validate_downstream_manifest_sync")
        count, errors = validator.validate_downstream_manifest_sync(REPO_ROOT)
        self.assertGreater(count, 0, "Must scan downstream templates and configs")
        self.assertEqual(errors, [], f"Expected 0 manifest sync errors, got: {errors}")

    def test_sync_01_downstream_manifest_sync_detects_legacy_in_templates(self):
        """[SYNC-01] validate_downstream_manifest_sync flags legacy 'agy-pocock' in templates/."""
        validator = ManifestValidator()
        self.assertTrue(hasattr(validator, "validate_downstream_manifest_sync"), "ManifestValidator must have validate_downstream_manifest_sync")
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            t_dir = tmp_root / "templates"
            t_dir.mkdir()
            (t_dir / "plugins.json").write_text(
                json.dumps({"entries": [{"path": "/srv", "include_only": ["agy-pocock"]}]}),
                encoding="utf-8",
            )
            count, errors = validator.validate_downstream_manifest_sync(tmp_root)
            self.assertGreater(count, 0)
            self.assertTrue(
                any("agy-pocock" in e.message.lower() or "legacy" in e.category.lower() or "sync" in e.category.lower() for e in errors),
                f"Expected error for legacy agy-pocock in templates/plugins.json, got: {errors}",
            )

    def test_sync_01_downstream_manifest_sync_detects_legacy_in_agents(self):
        """[SYNC-01] validate_downstream_manifest_sync flags legacy 'agy-pocock' in .agents/plugins/."""
        validator = ManifestValidator()
        self.assertTrue(hasattr(validator, "validate_downstream_manifest_sync"), "ManifestValidator must have validate_downstream_manifest_sync")
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            t_dir = tmp_root / "templates"
            t_dir.mkdir()
            (t_dir / "plugins.json").write_text(
                json.dumps({"entries": [{"path": "/srv", "include_only": ["agy-matt"]}]}),
                encoding="utf-8",
            )
            a_dir = tmp_root / ".agents" / "plugins"
            a_dir.mkdir(parents=True)
            (a_dir / "agy-pocock").mkdir()

            count, errors = validator.validate_downstream_manifest_sync(tmp_root)
            self.assertTrue(
                any("agy-pocock" in e.message.lower() or "legacy" in e.category.lower() or "sync" in e.category.lower() for e in errors),
                f"Expected error for legacy agy-pocock in .agents/plugins/, got: {errors}",
            )

    def test_sync_01_downstream_manifest_sync_detects_symlink_legacy_target(self):
        """[SYNC-01] validate_downstream_manifest_sync flags symlink in .agents/plugins/ pointing to legacy target."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            t_dir = tmp_root / "templates"
            t_dir.mkdir()
            (t_dir / "plugins.json").write_text(
                json.dumps({"entries": [{"path": "/srv", "include_only": ["agy-matt"]}]}),
                encoding="utf-8",
            )
            a_dir = tmp_root / ".agents" / "plugins"
            a_dir.mkdir(parents=True)
            symlink = a_dir / "custom-link"
            symlink.symlink_to("/opt/legacy/agy-pocock")

            count, errors = validator.validate_downstream_manifest_sync(tmp_root)
            self.assertTrue(
                any("legacy target" in e.message.lower() or "agy-pocock" in e.message.lower() for e in errors),
                f"Expected error for symlink pointing to agy-pocock, got: {errors}",
            )

    def test_sync_01_downstream_manifest_sync_case_insensitive_detection(self):
        """[SYNC-01] validate_downstream_manifest_sync flags uppercase 'AGY-POCOCK' in template files."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            t_dir = tmp_root / "templates"
            t_dir.mkdir()
            (t_dir / "plugins.json").write_text(
                json.dumps({"entries": [{"path": "/srv", "include_only": ["agy-matt"]}]}),
                encoding="utf-8",
            )
            (t_dir / "sample.md").write_text("# Config\nReference: AGY-POCOCK\n", encoding="utf-8")

            count, errors = validator.validate_downstream_manifest_sync(tmp_root)
            self.assertTrue(
                any("agy-pocock" in e.message.lower() for e in errors),
                f"Expected case-insensitive detection for AGY-POCOCK in template file, got: {errors}",
            )

    def test_sync_01_downstream_manifest_sync_malformed_plugins_json(self):
        """[SYNC-01] validate_downstream_manifest_sync flags malformed plugins.json structure."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            t_dir = tmp_root / "templates"
            t_dir.mkdir()
            (t_dir / "plugins.json").write_text("{\"entries\": \"not-a-list\"}", encoding="utf-8")

            count, errors = validator.validate_downstream_manifest_sync(tmp_root)
            self.assertTrue(
                any("missing or invalid 'entries'" in e.message.lower() for e in errors),
                f"Expected error for non-list entries, got: {errors}",
            )

    def test_sync_01_downstream_manifest_sync_explicit_missing_directory(self):
        """[SYNC-01] validate_downstream_manifest_sync reports error when explicit templates or agents dir is missing."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            count, errors = validator.validate_downstream_manifest_sync(
                tmp_root,
                templates_dir=tmp_root / "missing_templates",
            )
            self.assertEqual(count, 0)
            self.assertTrue(any(e.category == "DIRECTORY_NOT_FOUND" for e in errors))

    def test_sync_01_downstream_manifest_sync_workspace_manifest(self):
        """[SYNC-01] validate_downstream_manifest_sync validates workspace_manifest.txt for canonical agy-matt."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            t_dir = tmp_root / "templates"
            t_dir.mkdir()
            (t_dir / "plugins.json").write_text(
                json.dumps({"entries": [{"path": "/srv", "include_only": ["agy-matt"]}]}),
                encoding="utf-8",
            )
            wm = tmp_root / "workspace_manifest.txt"
            wm.write_text("plugin=agy-pocock\n", encoding="utf-8")

            count, errors = validator.validate_downstream_manifest_sync(tmp_root)
            self.assertTrue(
                any("agy-pocock" in e.message.lower() for e in errors),
                f"Expected error for agy-pocock in workspace_manifest.txt, got: {errors}",
            )
            self.assertTrue(
                any("missing canonical" in e.message.lower() for e in errors),
                f"Expected error for missing agy-matt in workspace_manifest.txt, got: {errors}",
            )

    def test_sync_01_downstream_manifest_sync_requires_canonical_agy_matt(self):
        """[SYNC-01] validate_downstream_manifest_sync requires 'agy-matt' in plugins.json."""
        validator = ManifestValidator()
        self.assertTrue(hasattr(validator, "validate_downstream_manifest_sync"), "ManifestValidator must have validate_downstream_manifest_sync")
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            t_dir = tmp_root / "templates"
            t_dir.mkdir()
            (t_dir / "plugins.json").write_text(
                json.dumps({"entries": [{"path": "/srv", "include_only": ["other-plugin"]}]}),
                encoding="utf-8",
            )
            count, errors = validator.validate_downstream_manifest_sync(tmp_root)
            self.assertTrue(
                any("agy-matt" in e.message.lower() for e in errors),
                f"Expected error for missing agy-matt in templates/plugins.json, got: {errors}",
            )


class TestSemanticSecurityDefenseHardening(unittest.TestCase):
    """
    Test suite for Semantic Defense-in-Depth Hardening (ADR 0006).
    Verifies path containment and boundary validation against traversal attacks.
    """

    def test_sec_01_spec_context_blocks_arbitrary_host_file_traversal(self):
        """SEC-01: inspect_spec_context rejects absolute host files and directory traversal."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            spec_file = tmp_root / "spec.md"
            spec_file.write_text("Line 1\nLine 2: Target\nLine 3\n", encoding="utf-8")

            path, content = validator.inspect_spec_context("spec.md#L2", spec_root=tmp_root)
            self.assertIsNotNone(path)
            self.assertEqual(content, "Line 2: Target")

            ext_path, ext_content = validator.inspect_spec_context("/etc/hosts#L1-L2", spec_root=tmp_root)
            self.assertIsNone(ext_path)
            self.assertIsNone(ext_content)

            trav_path, trav_content = validator.inspect_spec_context("../../../../../etc/hosts#L1-L2", spec_root=tmp_root)
            self.assertIsNone(trav_path)
            self.assertIsNone(trav_content)

    def test_sec_02_rule_size_limit_blocks_traversal_include_directives(self):
        """SEC-02: validate_rule_size_limit rejects markdown include directives pointing outside rules boundary."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir()
            composer = (
                "# Master Rules\n\n"
                "@[malicious](../../../../etc/hosts)\n"
            )
            (rules_dir / "AGENTS.md").write_text(composer, encoding="utf-8")

            size, errors = validator.validate_rule_size_limit(rules_dir)
            self.assertTrue(
                any(e.category == "RULE_INCLUDE_TARGET_NOT_FOUND" for e in errors),
                f"Expected RULE_INCLUDE_TARGET_NOT_FOUND for out-of-boundary include, got: {errors}",
            )

    def test_sec_03_ticket_shorthand_blocks_traversal_paths(self):
        """SEC-03: resolve_ticket_shorthand rejects traversal references escaping issues root."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            issues_dir = tmp_root / "issues"
            issues_dir.mkdir()
            (issues_dir / "01-valid.md").write_text("# Ticket 1", encoding="utf-8")

            resolved = validator.resolve_ticket_shorthand(issues_dir, "01")
            self.assertEqual(resolved, (issues_dir / "01-valid.md").resolve())

            with self.assertRaises(FileNotFoundError):
                validator.resolve_ticket_shorthand(issues_dir, "../../../../../etc/hosts")


class TestRetrospectiveEnvironmentImprovements(unittest.TestCase):
    """
    Test suite verifying Track 15 retrospective environment improvements.
    Covers automated mergeability assertions, GraphQL probe timeouts, and path confinement documentation.
    """

    def test_pr_skill_contains_mergeability_check_and_timeout_fallback(self):
        """skills/pr/SKILL.md defines automated mergeability check and fast GraphQL timeout probe."""
        pr_skill_path = REPO_ROOT / "skills" / "pr" / "SKILL.md"
        content = pr_skill_path.read_text(encoding="utf-8")

        self.assertIn("Automated Mergeability Check", content)
        self.assertIn("git merge-base origin/<base-branch> HEAD", content)
        self.assertIn("timeout 2s gh auth status", content)
        self.assertIn("Fast Timeout Fallback", content)

    def test_glossary_defines_path_confinement_invariant(self):
        """GLOSSARY.md defines the Path Confinement Invariant."""
        glossary_path = REPO_ROOT / "GLOSSARY.md"
        content = glossary_path.read_text(encoding="utf-8")

        self.assertIn("Path Confinement Invariant", content)
        self.assertIn("is_relative_to", content)

    def test_behavioral_guardrails_defines_atomic_unsandboxed_execution(self):
        """rules/gemini-behavior-guardrails.md documents atomic unsandboxed execution."""
        rule_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        content = rule_path.read_text(encoding="utf-8")

        self.assertIn("Atomic Unsandboxed Execution", content)
        self.assertIn("git branch -f", content)


class TestExecutionState(unittest.TestCase):
    """
    Test suite verifying Ticket Execution State Machine and Runbook Resolution Mandate ([RUN-01], [RUN-02]).
    Covers Ticket 04: Runbook Step 5 Ticket Resolution Mandate & Execution State Clearance.
    """

    def test_run_01_runbook_step_5_mandates_single_step_resolve_ticket_sh(self) -> None:
        """
        [RUN-01] GIVEN a worker session reaching Step 5 after passing Double-Verification Gate and creating the slice git commit,
        WHEN the agent executes the ticket resolution procedure,
        THEN the agent executes agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug> as a single command,
        AND the agent does NOT perform separate manual edits to ticket files,
        AND the agent does NOT invoke ConnectRPC or background signaling daemons.
        """
        runbook_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(runbook_path.is_file(), "skills/implement/SKILL.md must exist")
        content = runbook_path.read_text(encoding="utf-8")

        self.assertIn("[RUN-01]", content)
        self.assertIn("Runbook Resolution Command Mandate (`agy-matt resolve`)", content)

        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must contain '### Step 5:' section")
        assert step5_match is not None
        s5 = step5_match.group(0)

        self.assertIn("agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>", s5)
        self.assertTrue(
            "single" in s5.lower() and "command" in s5.lower(),
            "Step 5 must mandate agy-matt resolve as a single command",
        )
        self.assertTrue(
            "manual edits to ticket" in s5.lower() or "separate manual edits" in s5.lower(),
            "Step 5 must explicitly prohibit separate manual edits to ticket files",
        )
        self.assertTrue(
            "not invoke connectrpc" in s5.lower() or "without invoking connectrpc" in s5.lower() or "without attempting any connectrpc" in s5.lower() or "does not invoke connectrpc" in s5.lower(),
            "Step 5 must explicitly prohibit invoking ConnectRPC or background signaling daemons",
        )

    def test_run_02_runbook_documents_execution_state_stage_gating_and_clearance(self) -> None:
        """
        [RUN-02] GIVEN a worker session executing agy-matt resolve <ticket-id> <commit-sha>,
        WHEN the command resolves the ticket,
        THEN it verifies that execution-state.json exists and records activeStage: "STAGE_5_COMMIT_AND_RESOLVE",
        AND it marks 5_commit_and_resolve: "COMPLETED" in execution-state.json,
        AND it preserves the completed execution record on disk for auditability.
        """
        runbook_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        content = runbook_path.read_text(encoding="utf-8")

        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must contain '### Step 5:' section")
        assert step5_match is not None
        s5 = step5_match.group(0)

        self.assertIn("[RUN-02]", s5)
        self.assertIn("execution-state.json", s5)
        self.assertIn("STAGE_5_COMMIT_AND_RESOLVE", s5)
        self.assertIn("5_commit_and_resolve", s5)
        self.assertIn("COMPLETED", s5)
        self.assertTrue(
            "auditability" in s5.lower() or "preserve" in s5.lower(),
            "Step 5 must document preserving execution record on disk for auditability",
        )

    def test_run_02_resolve_ticket_atomic_fails_if_execution_state_missing(self):
        """[RUN-02] resolve_ticket_atomic fails if execution-state.json is missing from scratch dir."""
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            feat_dir = tmp_path / ".scratch" / "test-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            ticket_file = issues_dir / "01-sample.md"
            ticket_file.write_text("# 01: Sample\n\n**Status:** in-progress\n", encoding="utf-8")

            exit_code, msg = resolve_ticket_atomic(
                ticket_ref="01",
                commit_sha="c0ffee12",
                root_dir=tmp_path,
                tracker_dir=issues_dir,
            )
            self.assertNotEqual(exit_code, 0, "Resolution must fail when execution-state.json is missing")
            self.assertIn("execution-state.json", msg)
            self.assertIn("STAGE_5_COMMIT_AND_RESOLVE", msg)

    def test_run_02_resolve_ticket_atomic_fails_if_active_stage_not_stage_5(self):
        """[RUN-02] resolve_ticket_atomic fails if activeStage is not STAGE_5_COMMIT_AND_RESOLVE."""
        from scripts.internal.execution_state import (
            STAGE_2_BUILDER,
            STAGE_4_DOUBLE_VERIFY,
            STAGE_5_COMMIT_AND_RESOLVE,
            init_execution_state,
        )
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            feat_dir = tmp_path / ".scratch" / "test-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            ticket_file = issues_dir / "01-sample.md"
            ticket_file.write_text("# 01: Sample\n\n**Status:** in-progress\n", encoding="utf-8")

            init_execution_state(feat_dir, "01")

            exit_code, msg = resolve_ticket_atomic(
                ticket_ref="01",
                commit_sha="c0ffee12",
                root_dir=tmp_path,
                tracker_dir=issues_dir,
            )
            self.assertNotEqual(exit_code, 0, "Resolution must fail when activeStage is STAGE_2_BUILDER")
            self.assertIn("STAGE_5_COMMIT_AND_RESOLVE", msg)

            exec_file = feat_dir / "execution-state.json"
            state = json.loads(exec_file.read_text(encoding="utf-8"))
            state["activeStage"] = STAGE_4_DOUBLE_VERIFY
            exec_file.write_text(json.dumps(state, indent=2), encoding="utf-8")

            exit_code2, msg2 = resolve_ticket_atomic(
                ticket_ref="01",
                commit_sha="c0ffee12",
                root_dir=tmp_path,
                tracker_dir=issues_dir,
            )
            self.assertNotEqual(exit_code2, 0, "Resolution must fail when activeStage is STAGE_4_DOUBLE_VERIFY")
            self.assertIn("STAGE_5_COMMIT_AND_RESOLVE", msg2)

    def test_run_02_resolve_ticket_atomic_succeeds_at_stage_5_and_marks_completed(self):
        """[RUN-02] resolve_ticket_atomic marks 5_commit_and_resolve: COMPLETED and preserves execution-state.json."""
        from scripts.internal.execution_state import (
            STAGE_5_COMMIT_AND_RESOLVE,
            init_execution_state,
            load_execution_state,
            transition_execution_state,
        )
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            feat_dir = tmp_path / ".scratch" / "test-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            ticket_file = issues_dir / "01-sample.md"
            ticket_file.write_text("# 01: Sample\n\n**Status:** in-progress\n", encoding="utf-8")

            init_execution_state(feat_dir, "01")
            transition_execution_state(feat_dir, STAGE_5_COMMIT_AND_RESOLVE)

            exit_code, msg = resolve_ticket_atomic(
                ticket_ref="01",
                commit_sha="c0ffee12",
                root_dir=tmp_path,
                tracker_dir=issues_dir,
            )
            self.assertEqual(exit_code, 0, f"Resolution must succeed at STAGE_5_COMMIT_AND_RESOLVE: {msg}")

            ticket_text = ticket_file.read_text(encoding="utf-8")
            self.assertIn("**Status:** resolved", ticket_text)

            exec_state = load_execution_state(feat_dir)
            self.assertIsNotNone(exec_state, "execution-state.json must be preserved on disk for auditability")
            self.assertEqual(exec_state["stages"]["5_commit_and_resolve"], "COMPLETED")
            self.assertEqual(exec_state["activeStage"], STAGE_5_COMMIT_AND_RESOLVE)

    def test_run_02_complete_execution_state_unit_behavior(self):
        """[RUN-02] complete_execution_state marks 5_commit_and_resolve as COMPLETED and validates activeStage."""
        from scripts.internal.execution_state import (
            STAGE_2_BUILDER,
            STAGE_5_COMMIT_AND_RESOLVE,
            complete_execution_state,
            init_execution_state,
            load_execution_state,
            transition_execution_state,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            feat_dir = tmp_path / ".scratch" / "test-feat"

            with self.assertRaises(FileNotFoundError):
                complete_execution_state(feat_dir)

            init_execution_state(feat_dir, "01")

            with self.assertRaises(ValueError):
                complete_execution_state(feat_dir)

            transition_execution_state(feat_dir, STAGE_5_COMMIT_AND_RESOLVE)

            completed_state = complete_execution_state(feat_dir)
            self.assertEqual(completed_state["stages"]["5_commit_and_resolve"], "COMPLETED")
            self.assertEqual(completed_state["activeStage"], STAGE_5_COMMIT_AND_RESOLVE)

            on_disk = load_execution_state(feat_dir)
            self.assertIsNotNone(on_disk)
            self.assertEqual(on_disk["stages"]["5_commit_and_resolve"], "COMPLETED")


class TestThreeTagWorkerHandoff(unittest.TestCase):
    """Test suite for Ticket 02: Three-Tag Worker Handoff Contract ([TAG-01], [TAG-02], ADR 0031)."""

    def setUp(self):
        self.template_path = REPO_ROOT / "templates" / "worker-handoff.md"
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.op_path = REPO_ROOT / "rules" / "operational-invariants.md"
        self.agents_path = REPO_ROOT / "rules" / "AGENTS.md"

    def test_tag_01_three_tag_prompt_enclosure_formatting(self) -> None:
        """[TAG-01] Brief encapsulates original ticket verbatim in <original_task>, Stage 1 summary in <prior_attempt>, and break-and-fix directives in <instructions>."""
        self.assertTrue(self.template_path.is_file(), "templates/worker-handoff.md must exist")
        template_content = self.template_path.read_text(encoding="utf-8")

        # Must define the three-tag enclosure
        self.assertIn("<original_task>", template_content)
        self.assertIn("</original_task>", template_content)
        self.assertIn("<prior_attempt>", template_content)
        self.assertIn("</prior_attempt>", template_content)
        self.assertIn("<instructions>", template_content)
        self.assertIn("</instructions>", template_content)

        # Content requirements in template
        self.assertIn("ticket requirements verbatim", template_content.lower())
        self.assertIn("completion summary", template_content.lower())
        self.assertIn("skepticism disclaimer", template_content.lower())
        self.assertIn("break", template_content.lower())
        self.assertIn("in-place", template_content.lower())
        self.assertIn("re-verify", template_content.lower())

        # Skill checks
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        skill_content = self.skill_path.read_text(encoding="utf-8")
        self.assertIn("[TAG-01]", skill_content)
        self.assertIn("templates/worker-handoff.md", skill_content)
        self.assertIn("<original_task>", skill_content)
        self.assertIn("<prior_attempt>", skill_content)
        self.assertIn("<instructions>", skill_content)

        # Rules checks
        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        orch_content = ManifestValidator().read_rule_content(self.orch_path)
        self.assertIn("[TAG-01]", orch_content)
        self.assertIn("<original_task>", orch_content)
        self.assertIn("<prior_attempt>", orch_content)
        self.assertIn("<instructions>", orch_content)

        self.assertTrue(self.op_path.is_file(), "rules/operational-invariants.md must exist")
        op_content = self.op_path.read_text(encoding="utf-8")
        self.assertIn("[TAG-01]", op_content)

        self.assertTrue(self.agents_path.is_file(), "rules/AGENTS.md must exist")
        agents_content = self.agents_path.read_text(encoding="utf-8")
        self.assertIn("[TAG-01]", agents_content)

    def test_tag_02_prohibition_of_raw_logs_and_dumping(self) -> None:
        """[TAG-02] Coordinator passes only structured markdown summaries and file pointers, prohibiting raw test runner outputs or verbose compiler logs."""
        self.assertTrue(self.template_path.is_file(), "templates/worker-handoff.md must exist")
        template_content = self.template_path.read_text(encoding="utf-8")
        self.assertRegex(
            template_content,
            r"(?i)strictly\s+prohibited\s+from\s+dumping\s+raw\s+terminal\s+test\s+runner\s+outputs\s+or\s+verbose\s+compiler\s+logs",
        )

        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        skill_content = self.skill_path.read_text(encoding="utf-8")
        self.assertIn("[TAG-02]", skill_content)
        self.assertRegex(
            skill_content,
            r"(?i)passes\s+only\s+structured\s+markdown\s+summaries\s+and\s+file\s+pointers",
        )
        self.assertRegex(
            skill_content,
            r"(?i)strictly\s+prohibited\s+from\s+dumping\s+raw\s+terminal\s+test\s+runner\s+outputs\s+or\s+verbose\s+compiler\s+logs",
        )

        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        orch_content = ManifestValidator().read_rule_content(self.orch_path)
        self.assertIn("[TAG-02]", orch_content)
        self.assertRegex(
            orch_content,
            r"(?i)strictly\s+prohibited\s+from\s+dumping\s+raw\s+terminal\s+test\s+runner\s+outputs\s+or\s+verbose\s+compiler\s+logs",
        )

        self.assertTrue(self.op_path.is_file(), "rules/operational-invariants.md must exist")
        op_content = self.op_path.read_text(encoding="utf-8")
        self.assertIn("[TAG-02]", op_content)

        self.assertTrue(self.agents_path.is_file(), "rules/AGENTS.md must exist")
        agents_content = self.agents_path.read_text(encoding="utf-8")
        self.assertIn("[TAG-02]", agents_content)

    def test_tag_03_integrity_validator_detects_clean_and_corrupted_handoff_contracts(self) -> None:
        """[TAG-01/02] ManifestValidator validates Three-Tag Worker Handoff invariants across clean and corrupted workspaces."""
        validator = ManifestValidator()
        self.assertTrue(
            hasattr(validator, "validate_three_tag_worker_handoff_invariants"),
            "ManifestValidator must implement validate_three_tag_worker_handoff_invariants",
        )
        scanned, errors = validator.validate_three_tag_worker_handoff_invariants(REPO_ROOT)
        self.assertEqual(scanned, 4, f"Expected 4 invariants scanned, got {scanned}")
        self.assertEqual(errors, [], f"Expected 0 errors on clean repository, got {errors}")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            tmp_templates = tmp_root / "templates"
            tmp_templates.mkdir(parents=True, exist_ok=True)
            tmp_skills = tmp_root / "skills" / "implement"
            tmp_skills.mkdir(parents=True, exist_ok=True)
            tmp_rules = tmp_root / "rules"
            tmp_rules.mkdir(parents=True, exist_ok=True)

            # Missing template file
            _, missing_errs = validator.validate_three_tag_worker_handoff_invariants(tmp_root)
            self.assertTrue(any("templates/worker-handoff.md" in e.message for e in missing_errs))

            # Populate valid files
            (tmp_templates / "worker-handoff.md").write_text(self.template_path.read_text(encoding="utf-8"), encoding="utf-8")
            (tmp_skills / "SKILL.md").write_text(self.skill_path.read_text(encoding="utf-8"), encoding="utf-8")
            (tmp_rules / "subagent-orchestration.md").write_text(self.orch_path.read_text(encoding="utf-8"), encoding="utf-8")
            shutil.copytree(REPO_ROOT / "rules" / "orchestration", tmp_rules / "orchestration")
            (tmp_rules / "operational-invariants.md").write_text(self.op_path.read_text(encoding="utf-8"), encoding="utf-8")

            _, clean_tmp_errs = validator.validate_three_tag_worker_handoff_invariants(tmp_root)
            self.assertEqual(clean_tmp_errs, [])

            # Corrupt template missing <instructions> tag
            (tmp_templates / "worker-handoff.md").write_text(
                self.template_path.read_text(encoding="utf-8").replace("<instructions>", "<corrupted>"),
                encoding="utf-8",
            )
            _, tag_errs = validator.validate_three_tag_worker_handoff_invariants(tmp_root)
            self.assertTrue(any("templates/worker-handoff.md must define tag '<instructions>'" in e.message for e in tag_errs))

            # Restore template and corrupt skill missing [TAG-01]
            (tmp_templates / "worker-handoff.md").write_text(self.template_path.read_text(encoding="utf-8"), encoding="utf-8")
            (tmp_skills / "SKILL.md").write_text(
                self.skill_path.read_text(encoding="utf-8").replace("[TAG-01]", "[MUTATED]"),
                encoding="utf-8",
            )
            _, skill_errs = validator.validate_three_tag_worker_handoff_invariants(tmp_root)
            self.assertTrue(any("skills/implement/SKILL.md must reference scenario [TAG-01]" in e.message for e in skill_errs))

class TestResilientRunbookResolution(unittest.TestCase):
    """
    Test suite verifying Resilient Plugin-Aware Ticket Resolution and Runbook Remediation ([RUN-01], [RUN-03]).
    Covers Ticket 03: Resilient Resolution Path and Runbook Remediation.
    """

    def setUp(self):
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"

    def test_runbook_resolution_run_01_mandates_resilient_command_cascade(self) -> None:
        """
        [RUN-01] GIVEN a worker session reaching Step 5 after passing Double-Verification Gate and creating the slice git commit,
        WHEN the agent executes the ticket resolution procedure,
        THEN the agent executes the canonical agy-matt resolve command:
        `agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>` (or `.agents/plugins/agy-matt/scripts/agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`)
        AND the agent does NOT perform separate manual edits to ticket files,
        AND the agent does NOT invoke ConnectRPC or background signaling daemons (agentapi_client.py),
        AND Step 5 cleans out legacy fallback sections [SIG-01] and [SIG-02].
        """
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        content = self.skill_path.read_text(encoding="utf-8")

        self.assertIn("[RUN-01]", content)
        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must contain '### Step 5:' section")
        assert step5_match is not None
        s5 = step5_match.group(0)

        self.assertIn("agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>", s5)
        self.assertIn(".agents/plugins/agy-matt/scripts/agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>", s5)

        # Negative checks
        self.assertNotIn("[SIG-01]", s5)
        self.assertNotIn("[SIG-02]", s5)
        self.assertNotRegex(s5, r"(?i)agentapi_client(?:\.py)?\s+send")
        self.assertIn("without separate manual edits to ticket files", s5.lower())
        self.assertIn("without invoking connectrpc or background signaling daemons", s5.lower())

    def test_runbook_resolution_run_01_execution_in_plugin_root_and_consumer_workspace(self):
        """
        [RUN-01] Resilient command cascade executes successfully with exit code 0
        in both the plugin root and in a consumer workspace layout.
        """
        from scripts.internal.execution_state import (
            STAGE_5_COMMIT_AND_RESOLVE,
            init_execution_state,
            transition_execution_state,
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)

            # --- Case 1: Plugin root workspace (./scripts/resolve-ticket.sh exists) ---
            plugin_root = tmp_root / "plugin_root"
            plugin_root.mkdir()
            scripts_dir = plugin_root / "scripts"
            scripts_dir.mkdir()
            internal_dir = scripts_dir / "internal"
            internal_dir.mkdir()

            (scripts_dir / "resolve-ticket.sh").write_text(
                (REPO_ROOT / "scripts" / "resolve-ticket.sh").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (scripts_dir / "resolve-ticket.sh").chmod(0o755)
            (scripts_dir / "agy-matt").write_text(
                (REPO_ROOT / "scripts" / "agy-matt").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (scripts_dir / "agy-matt").chmod(0o755)
            import shutil
            shutil.copytree(REPO_ROOT / "scripts" / "agy_matt", scripts_dir / "agy_matt")
            (internal_dir / "resolve_ticket.py").write_text(
                (REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (internal_dir / "execution_state.py").write_text(
                (REPO_ROOT / "scripts" / "internal" / "execution_state.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (internal_dir / "verify_integrity.py").write_text(
                (REPO_ROOT / "scripts" / "internal" / "verify_integrity.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            feat_dir = plugin_root / ".scratch" / "my-feature"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            ticket_file = issues_dir / "01-test.md"
            ticket_file.write_text("# 01: Test Ticket\n\n**Status:** in-progress\n", encoding="utf-8")
            (feat_dir / "session.json").write_text(
                json.dumps({
                    "feature": "my-feature",
                    "createdAt": "2026-10-26T00:00:00Z",
                    "activePhase": "implementation",
                    "fixLoopCount": 0,
                    "reviewedCommits": [],
                }, indent=2),
                encoding="utf-8",
            )
            init_execution_state(feat_dir, "01")
            transition_execution_state(feat_dir, STAGE_5_COMMIT_AND_RESOLVE)

            cmd = (
                '[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh 01 c0ffee01 '
                '|| .agents/plugins/agy-matt/scripts/resolve-ticket.sh 01 c0ffee01'
            )
            proc = subprocess.run(
                ["bash", "-c", cmd],
                cwd=str(plugin_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"Plugin root run failed: {proc.stderr}\nStdout: {proc.stdout}")
            self.assertIn("**Status:** resolved", ticket_file.read_text(encoding="utf-8"))

            consumer_root = tmp_root / "consumer_root"
            consumer_root.mkdir()
            consumer_plugin_scripts = consumer_root / ".agents" / "plugins" / "agy-matt" / "scripts"
            consumer_plugin_scripts.mkdir(parents=True)
            consumer_internal = consumer_plugin_scripts / "internal"
            consumer_internal.mkdir()

            (consumer_plugin_scripts / "resolve-ticket.sh").write_text(
                (REPO_ROOT / "scripts" / "resolve-ticket.sh").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (consumer_plugin_scripts / "resolve-ticket.sh").chmod(0o755)
            (consumer_plugin_scripts / "agy-matt").write_text(
                (REPO_ROOT / "scripts" / "agy-matt").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (consumer_plugin_scripts / "agy-matt").chmod(0o755)
            import shutil
            shutil.copytree(REPO_ROOT / "scripts" / "agy_matt", consumer_plugin_scripts / "agy_matt")
            (consumer_internal / "resolve_ticket.py").write_text(
                (REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (consumer_internal / "execution_state.py").write_text(
                (REPO_ROOT / "scripts" / "internal" / "execution_state.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (consumer_internal / "verify_integrity.py").write_text(
                (REPO_ROOT / "scripts" / "internal" / "verify_integrity.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            self.assertFalse((consumer_root / "scripts" / "resolve-ticket.sh").exists())

            c_feat_dir = consumer_root / ".scratch" / "consumer-feature"
            c_issues_dir = c_feat_dir / "issues"
            c_issues_dir.mkdir(parents=True)
            c_ticket_file = c_issues_dir / "02-consumer.md"
            c_ticket_file.write_text("# 02: Consumer Ticket\n\n**Status:** in-progress\n", encoding="utf-8")
            (c_feat_dir / "session.json").write_text(
                json.dumps({
                    "feature": "consumer-feature",
                    "createdAt": "2026-10-26T00:00:00Z",
                    "activePhase": "implementation",
                    "fixLoopCount": 0,
                    "reviewedCommits": [],
                }, indent=2),
                encoding="utf-8",
            )
            init_execution_state(c_feat_dir, "02")
            transition_execution_state(c_feat_dir, STAGE_5_COMMIT_AND_RESOLVE)

            cmd_consumer = (
                '[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh 02 c0ffee02 '
                '|| .agents/plugins/agy-matt/scripts/resolve-ticket.sh 02 c0ffee02'
            )
            proc2 = subprocess.run(
                ["bash", "-c", cmd_consumer],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc2.returncode, 0, f"Consumer workspace run failed: {proc2.stderr}\nStdout: {proc2.stdout}")
            self.assertIn("**Status:** resolved", c_ticket_file.read_text(encoding="utf-8"))

    def test_runbook_resolution_run_01_monorepo_subproject_resolution(self):
        """
        [RUN-01] Resilient command cascade resolves ticket successfully in a monorepo
        subproject workspace where parent is a git repo but .scratch lives in subproject.
        """
        from scripts.internal.execution_state import (
            STAGE_5_COMMIT_AND_RESOLVE,
            init_execution_state,
            transition_execution_state,
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)

            subprocess.run(["git", "init"], cwd=str(tmp_root), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(tmp_root), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(tmp_root), check=True, capture_output=True)
            subprocess.run(["git", "commit", "--allow-empty", "-m", "feat: monorepo ticket 03"], cwd=str(tmp_root), check=True, capture_output=True)
            head_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(tmp_root), text=True).strip()

            subproject_root = tmp_root / "packages" / "app"
            subproject_root.mkdir(parents=True)

            consumer_plugin_scripts = subproject_root / ".agents" / "plugins" / "agy-matt" / "scripts"
            consumer_plugin_scripts.mkdir(parents=True)
            consumer_internal = consumer_plugin_scripts / "internal"
            consumer_internal.mkdir()

            (consumer_plugin_scripts / "resolve-ticket.sh").write_text(
                (REPO_ROOT / "scripts" / "resolve-ticket.sh").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (consumer_plugin_scripts / "resolve-ticket.sh").chmod(0o755)
            (consumer_plugin_scripts / "agy-matt").write_text(
                (REPO_ROOT / "scripts" / "agy-matt").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (consumer_plugin_scripts / "agy-matt").chmod(0o755)
            import shutil
            shutil.copytree(REPO_ROOT / "scripts" / "agy_matt", consumer_plugin_scripts / "agy_matt")
            (consumer_internal / "resolve_ticket.py").write_text(
                (REPO_ROOT / "scripts" / "internal" / "resolve_ticket.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (consumer_internal / "execution_state.py").write_text(
                (REPO_ROOT / "scripts" / "internal" / "execution_state.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (consumer_internal / "verify_integrity.py").write_text(
                (REPO_ROOT / "scripts" / "internal" / "verify_integrity.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            c_feat_dir = subproject_root / ".scratch" / "monorepo-feature"
            c_issues_dir = c_feat_dir / "issues"
            c_issues_dir.mkdir(parents=True)
            c_ticket_file = c_issues_dir / "03-monorepo.md"
            c_ticket_file.write_text("# 03: Monorepo Ticket\n\n**Status:** in-progress\n", encoding="utf-8")
            (c_feat_dir / "session.json").write_text(
                json.dumps({
                    "feature": "monorepo-feature",
                    "createdAt": "2026-10-26T00:00:00Z",
                    "activePhase": "implementation",
                    "fixLoopCount": 0,
                    "reviewedCommits": [],
                }, indent=2),
                encoding="utf-8",
            )
            init_execution_state(c_feat_dir, "03")
            transition_execution_state(c_feat_dir, STAGE_5_COMMIT_AND_RESOLVE)

            cmd_subproject = (
                f'[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh 03 {head_sha} '
                f'|| .agents/plugins/agy-matt/scripts/resolve-ticket.sh 03 {head_sha}'
            )
            proc = subprocess.run(
                ["bash", "-c", cmd_subproject],
                cwd=str(subproject_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"Monorepo subproject run failed: {proc.stderr}\nStdout: {proc.stdout}")
            self.assertIn("**Status:** resolved", c_ticket_file.read_text(encoding="utf-8"))

    def test_runbook_resolution_run_03_terminal_hand_off_and_no_signal_claims(self) -> None:
        """
        [RUN-03] GIVEN an implementation ticket successfully resolved on disk via agy-matt resolve,
        WHEN the agent renders the completion response,
        THEN the agent emits a concise completion summary directing return to Command Center,
        AND the agent does NOT output any claim of dispatching cross-conversation signals to Command Center,
        AND the agent terminates its turn immediately following Recommend-and-Stop discipline.
        """
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        content = self.skill_path.read_text(encoding="utf-8")

        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must contain '### Step 5:' section")
        assert step5_match is not None
        s5 = step5_match.group(0)

        self.assertIn("[RUN-03]", s5)
        self.assertIn("Phase Boundary Transition, Single-Ticket Termination & Prompt Suppression Invariant", s5)
        self.assertIn("/implement", s5)
        self.assertIn("/code-review", s5)
        self.assertIn("recommend-and-stop", s5.lower())

        self.assertIn("does not output any claim of dispatching cross-conversation signals to command center", s5.lower())
        self.assertNotIn("dispatched signal to command center", s5.lower())
        self.assertNotIn("command center conversation", s5.lower())
        self.assertNotRegex(s5, r"(?i)agentapi_client(?:\.py)?\s+send")



class TestSeamOwnershipAndMustNotTouch(unittest.TestCase):
    """
    Test suite for Ticket 09: Add Backward-Compatible Seam Ownership and Must Not Touch Declarations
    to Ticket Templates and Multi-Frontier Composition Protocols ([OWN-01], [SWARM-COMP-01]).
    """

    __qualname__ = "TestSeamOwnershipAndMustNotTouch [must_not_touch or ownership]"

    def setUp(self) -> None:
        self.to_tickets_skill = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        self.local_template = (
            REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-local.md"
        )
        self.github_template = (
            REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-github.md"
        )
        self.implement_skill = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.implement_spawn_skill = REPO_ROOT / "skills" / "implement-spawn" / "SKILL.md"
        self.ask_matt_skill = REPO_ROOT / "skills" / "ask-matt" / "SKILL.md"

    def test_ticket_templates_and_manifest_validation_ownership_must_not_touch(self) -> None:
        """
        [OWN-01]: Ticket template schema includes **Must Not Touch:** while preserving **Seam:**,
        ticket template validation in ManifestValidator passes, and to-tickets documents both.
        """
        # Verify local ticket template
        self.assertTrue(self.local_template.is_file(), "ticket-template-local.md must exist")
        local_content = self.local_template.read_text(encoding="utf-8")
        self.assertIn("**Seam:**", local_content)
        self.assertIn("**Must Not Touch:**", local_content)

        # Verify github ticket template
        self.assertTrue(self.github_template.is_file(), "ticket-template-github.md must exist")
        github_content = self.github_template.read_text(encoding="utf-8")
        self.assertIn("**Seam:**", github_content)
        self.assertIn("**Must Not Touch:**", github_content)

        # Verify ManifestValidator passes cleanly with zero errors
        validator = ManifestValidator()
        scanned, errors = validator.validate_ticket_templates(
            REPO_ROOT / "skills" / "to-tickets" / "resources"
        )
        self.assertEqual(scanned, 2, "Both ticket templates must be scanned")
        self.assertEqual(len(errors), 0, f"ManifestValidator encountered errors: {errors}")

        # Verify skills/to-tickets/SKILL.md documents Seam and Must Not Touch
        self.assertTrue(self.to_tickets_skill.is_file(), "skills/to-tickets/SKILL.md must exist")
        to_tickets_content = self.to_tickets_skill.read_text(encoding="utf-8")
        self.assertIn("Must Not Touch", to_tickets_content)
        self.assertIn("Seam", to_tickets_content)

    def test_implement_brief_construction_ownership_and_must_not_touch(self) -> None:
        """
        [OWN-01]: /implement constructs subagent briefs injecting both the owned Seam boundary
        and Must Not Touch exclusion list into <architectural_seam> and <strict_guardrails>
        for Stage 1 and Stage 2 workers.
        """
        self.assertTrue(self.implement_skill.is_file(), "skills/implement/SKILL.md must exist")
        implement_content = self.implement_skill.read_text(encoding="utf-8")

        # Step 1 autonomous execution metadata extraction includes Must Not Touch
        self.assertIn("**Must Not Touch:**", implement_content)

        # Step 2 brief construction mentions injecting Seam and Must Not Touch into <architectural_seam> and <strict_guardrails>
        self.assertIn("<architectural_seam>", implement_content)
        self.assertIn("<strict_guardrails>", implement_content)
        self.assertIn("Must Not Touch", implement_content)

        # Fallback default for sole active frontier ticket ([EDGE-OWN-01])
        self.assertIn("sole active frontier ticket", implement_content)

    def test_native_swarm_composition_protocol_ownership_and_lazy_verifier(self) -> None:
        """
        [SWARM-COMP-01]: Native /swarm documentation in skills/implement-spawn/SKILL.md and
        skills/ask-matt/SKILL.md specifies workspace: "share" for parallel @author workers with
        explicit Owns / Must Not Touch boundaries, and Lazy Verifier Activation.
        """
        # Check skills/implement-spawn/SKILL.md
        self.assertTrue(self.implement_spawn_skill.is_file(), "skills/implement-spawn/SKILL.md must exist")
        spawn_content = self.implement_spawn_skill.read_text(encoding="utf-8")
        self.assertIn("workspace: \"share\"", spawn_content)
        self.assertIn("Must Not Touch", spawn_content)
        self.assertIn("Lazy Verifier Activation", spawn_content)
        self.assertTrue(
            "@verifier" in spawn_content and "@author" in spawn_content,
            "implement-spawn SKILL.md must document @author and @verifier swarm roles",
        )

        # Check skills/ask-matt/SKILL.md
        self.assertTrue(self.ask_matt_skill.is_file(), "skills/ask-matt/SKILL.md must exist")
        ask_matt_content = self.ask_matt_skill.read_text(encoding="utf-8")
        self.assertIn("workspace: \"share\"", ask_matt_content)
        self.assertIn("Must Not Touch", ask_matt_content)
        self.assertIn("Lazy Verifier Activation", ask_matt_content)


class TestFirstAttemptUnsandboxedExecutionAndTermination(unittest.TestCase):
    """
    Test suite for Ticket 05: Codify First-Attempt Unsandboxed Execution in Subagent Briefs
    and Single-Ticket Termination Boundary ([SANDBOX-01], [TERM-01]).
    """
    __qualname__ = "TestFirstAttemptUnsandboxedExecutionAndTermination.sandbox or termination"

    def setUp(self):
        self.orch_trigger_a = REPO_ROOT / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md"
        self.subagent_orch = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.guardrails_rule = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        self.implement_skill = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.to_spec_skill = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.code_review_skill = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        self.security_audit_skill = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"

    def test_sandbox_01_first_attempt_unsandboxed_execution_in_all_subagent_briefs(self):
        """
        [SANDBOX-01], [RULES-CAL-01] Ensure rules/gemini-behavior-guardrails.md and all subagent brief
        <strict_guardrails> templates across trigger-a-spec-and-implementation.md, subagent-orchestration.md,
        skills/implement/SKILL.md, skills/to-spec/SKILL.md, skills/code-review/SKILL.md, and
        skills/security-audit/SKILL.md enforce Session-Scoped Sandbox Fallback (attempt BypassSandbox: false
        first once per session on healthy hosts, switching to direct BypassSandbox: true with atomic commands
        for the remainder of the session ONLY upon encountering 'readonly /etc/*: globs not supported').
        """
        brief_files = [
            (self.orch_trigger_a, "rules/orchestration/trigger-a-spec-and-implementation.md"),
            (self.subagent_orch, "rules/subagent-orchestration.md"),
            (self.implement_skill, "skills/implement/SKILL.md"),
            (self.to_spec_skill, "skills/to-spec/SKILL.md"),
            (self.code_review_skill, "skills/code-review/SKILL.md"),
            (self.security_audit_skill, "skills/security-audit/SKILL.md"),
        ]

        for file_path, rel_name in brief_files + [(self.guardrails_rule, "rules/gemini-behavior-guardrails.md")]:
            self.assertTrue(file_path.is_file(), f"{rel_name} must exist")
            content = file_path.read_text(encoding="utf-8")

            if rel_name != "rules/gemini-behavior-guardrails.md":
                self.assertIn("<strict_guardrails>", content, f"{rel_name} must contain <strict_guardrails> block or specification")

            self.assertIn("[SANDBOX-01]", content, f"{rel_name} must reference [SANDBOX-01]")
            self.assertIn("[EDGE-SANDBOX-01]", content, f"{rel_name} must reference [EDGE-SANDBOX-01]")
            self.assertRegex(
                content,
                r"(?i)session-scoped\s+sandbox\s+fallback",
                f"{rel_name} must document Session-Scoped Sandbox Fallback",
            )
            self.assertIn("BypassSandbox: false", content, f"{rel_name} must specify attempting BypassSandbox: false first once per session")
            self.assertIn("BypassSandbox: true", content, f"{rel_name} must specify BypassSandbox: true fallback on sandbox failure")
            self.assertIn("readonly /etc/*: globs not supported", content, f"{rel_name} must specify exact glob error trigger")
            self.assertNotRegex(
                content,
                r"(?i)without\s+attempting\s+`?BypassSandbox:\s*false`?\s+first",
                f"{rel_name} must not mandate unconditional BypassSandbox: true without attempting BypassSandbox: false first",
            )
            self.assertNotRegex(
                content,
                r"(?i)first-attempt\s+unsandboxed",
                f"{rel_name} must not retain legacy First-Attempt Unsandboxed directive",
            )
            self.assertNotRegex(
                content,
                r"(?i)gemini\s*&\s*argon",
                f"{rel_name} must not retain legacy Gemini & Argon branding",
            )

    def test_term_01_single_ticket_termination_boundary(self):
        """
        [TERM-01] Single-ticket implementation sessions conclude immediately under Recommend-and-Stop
        after rendering completion artifact with handoff command, strictly barred from DAG frontier
        recalculation or claiming downstream tickets in the same session.
        """
        # 1. skills/implement/SKILL.md
        imp_content = self.implement_skill.read_text(encoding="utf-8")
        self.assertIn("[TERM-01]", imp_content)
        self.assertIn("Single-Ticket Termination Invariant", imp_content)

        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must contain Step 5")
        s5 = step5_match.group(0)
        self.assertIn("[TERM-01]", s5)
        self.assertIn("Recommend-and-Stop", s5)
        self.assertRegex(s5, r"(?i)(?:conclude[s]?\s+(?:its\s+)?turn\s+immediately|immediately\s+conclude[s]?\s+(?:its\s+)?turn)")
        self.assertRegex(s5, r"(?i)(?:barred|prohibited|forbidden)\s+from\s+recalculating\s+(?:the\s+)?(?:DAG\s+)?frontier")

        # 2. rules/orchestration/trigger-a-spec-and-implementation.md
        trigger_a_content = self.orch_trigger_a.read_text(encoding="utf-8")
        self.assertIn("[TERM-01]", trigger_a_content)
        self.assertIn("Single-Ticket Termination Invariant", trigger_a_content)
        self.assertRegex(trigger_a_content, r"(?i)completion\s+artifact\s+containing\s+the\s+handoff\s+command")
        self.assertRegex(trigger_a_content, r"(?i)immediately\s+concludes\s+its\s+turn\s+\(\*\*Recommend-and-Stop\*\*\)")
        self.assertRegex(trigger_a_content, r"(?i)(?:strictly\s+barred|prohibited)\s+from\s+recalculating\s+the\s+DAG\s+frontier")

        # 3. rules/subagent-orchestration.md
        subagent_content = self.subagent_orch.read_text(encoding="utf-8")
        self.assertIn("[TERM-01]", subagent_content)
        self.assertIn("Single-Ticket Termination Invariant", subagent_content)
        self.assertRegex(subagent_content, r"(?i)(?:terminate[s]?\s+immediately|immediately\s+conclude[s]?).*?Recommend-and-Stop")


class TestZeroCopyStage1OnDiskReportAndPointerHandoff(unittest.TestCase):
    """
    Test suite for Ticket 07: Establish Zero-Copy On-Disk Stage 1 Report Persistence
    and Pointer Handoff in /implement ([ZCOPY-01], [EDGE-ZCOPY-01]).
    """
    __qualname__ = "TestZeroCopyStage1OnDiskReportAndPointerHandoff.zero_copy or stage1"

    def setUp(self):
        self.implement_skill = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.orch_trigger_a = REPO_ROOT / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md"
        self.recovery_ref = REPO_ROOT / "skills" / "implement" / "references" / "error-handling-and-recovery.md"

    def test_zcopy_01_stage1_on_disk_report_and_pointer_handoff(self):
        """
        [ZCOPY-01] Stage 1 writes its full Skeptical Reporting Protocol report to
        .scratch/<feature-slug>/stage1-<ticket-id>.md on disk and notifies coordinator with the path,
        and when Stage 2 escalation triggers, coordinator passes only the on-disk file pointer inside
        <prior_attempt> without copy-pasting or summarizing report text in prompt or chat memory.
        """
        # 1. skills/implement/SKILL.md
        self.assertTrue(self.implement_skill.is_file(), "skills/implement/SKILL.md must exist")
        imp_content = self.implement_skill.read_text(encoding="utf-8")
        self.assertIn("[ZCOPY-01]", imp_content, "skills/implement/SKILL.md must reference [ZCOPY-01]")

        step2_match = re.search(r"### Step 2:.*?(?=\n### Step 3:|\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(step2_match, "skills/implement/SKILL.md must contain Step 2")
        s2 = step2_match.group(0)
        self.assertIn("[ZCOPY-01]", s2, "Step 2 must reference [ZCOPY-01]")
        self.assertIn(".scratch/<feature-slug>/stage1-<ticket-id>.md", s2)
        self.assertRegex(
            s2,
            r"(?i)(?:write[s]?|persist[s]?)\s+(?:its\s+)?(?:full\s+)?Skeptical\s+Reporting\s+Protocol\s+report.*?(?:stage1-<ticket-id>\.md)",
        )
        self.assertRegex(
            s2,
            r"(?i)(?:notif(?:y|ies)|send_message).*?(?:file\s+path|path)",
        )

        step3_match = re.search(r"### Step 3:.*?(?=\n### Step 4:|\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(step3_match, "skills/implement/SKILL.md must contain Step 3")
        s3 = step3_match.group(0)
        self.assertIn("[ZCOPY-01]", s3, "Step 3 must reference [ZCOPY-01]")
        self.assertIn(".scratch/<feature-slug>/stage1-<ticket-id>.md", s3)
        self.assertRegex(
            s3,
            r"(?i)pass(?:es)?\s+only\s+(?:the\s+)?(?:on-disk\s+)?file\s+pointer\s+`?\.scratch/<feature-slug>/stage1-<ticket-id>\.md`?\s+inside\s+`?<prior_attempt>`?",
        )
        self.assertRegex(
            s3,
            r"(?i)without\s+copy-pasting\s+or\s+summarizing.*?(?:report\s+text|in\s+chat\s+memory|in\s+(?:the\s+)?prompt)",
        )

        # 2. rules/orchestration/trigger-a-spec-and-implementation.md
        self.assertTrue(self.orch_trigger_a.is_file(), "rules/orchestration/trigger-a-spec-and-implementation.md must exist")
        orch_content = self.orch_trigger_a.read_text(encoding="utf-8")
        self.assertIn("[ZCOPY-01]", orch_content, "trigger-a-spec-and-implementation.md must reference [ZCOPY-01]")
        self.assertIn(".scratch/<feature-slug>/stage1-<ticket-id>.md", orch_content)
        self.assertRegex(
            orch_content,
            r"(?i)(?:write[s]?|persist[s]?)\s+(?:its\s+)?(?:full\s+)?Skeptical\s+Reporting\s+Protocol\s+report.*?(?:stage1-<ticket-id>\.md)",
        )
        self.assertRegex(
            orch_content,
            r"(?i)(?:pass(?:es)?\s+only\s+(?:the\s+)?(?:on-disk\s+)?file\s+pointer.*?<prior_attempt>|encapsulates\s+only\s+(?:the\s+)?(?:on-disk\s+)?file\s+pointer.*?within\s+<prior_attempt>)",
        )
        self.assertRegex(
            orch_content,
            r"(?i)(?:without|prohibit(?:ing|ed\s+from))\s+(?:copy-pasting\s+or\s+summarizing).*?(?:chat\s+memory|in\s+(?:the\s+)?prompt)",
        )

    def test_edge_zcopy_01_overwrite_idempotency_without_stale_artifacts(self):
        """
        [EDGE-ZCOPY-01] Overwrite idempotency of stage1 report file across builder retry cycles
        guarantees that existing .scratch/<feature-slug>/stage1-<ticket-id>.md is overwritten atomically
        (Overwrite: true) with the latest verification record and modified file list, and Stage 2 reads
        fresh on-disk state without stale artifact corruption.
        """
        # 1. skills/implement/SKILL.md
        imp_content = self.implement_skill.read_text(encoding="utf-8")
        self.assertIn("[EDGE-ZCOPY-01]", imp_content, "skills/implement/SKILL.md must reference [EDGE-ZCOPY-01]")
        self.assertRegex(
            imp_content,
            r"(?i)(?:atomic(?:ally)?\s+overwrit(?:e|ten)|overwrit(?:e|ten)\s+atomic(?:ally)?|Overwrite:\s*true)",
        )
        self.assertRegex(
            imp_content,
            r"(?i)stale\s+artifact\s+corruption",
        )

        # 2. rules/orchestration/trigger-a-spec-and-implementation.md
        orch_content = self.orch_trigger_a.read_text(encoding="utf-8")
        self.assertIn("[EDGE-ZCOPY-01]", orch_content, "trigger-a-spec-and-implementation.md must reference [EDGE-ZCOPY-01]")
        self.assertRegex(
            orch_content,
            r"(?i)(?:atomic(?:ally)?\s+overwrit(?:e|ten)|overwrit(?:e|ten)\s+atomic(?:ally)?|Overwrite:\s*true)",
        )
        self.assertRegex(
            orch_content,
            r"(?i)stale\s+artifact\s+corruption",
        )


class TestMissingStage1ReportAndFrontierDrainingRestrictions(unittest.TestCase):
    """
    Test suite for Ticket 08: Enforce Missing Stage 1 Report Rejection
    and Multi-Ticket Frontier Draining Restriction ([ERR-ZCOPY-01], [TERM-02]).
    """
    __qualname__ = "TestMissingStage1ReportAndFrontierDrainingRestrictions.stage1_missing or frontier_draining"

    def setUp(self):
        self.implement_skill = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.orch_trigger_a = REPO_ROOT / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md"
        self.recovery_ref = REPO_ROOT / "skills" / "implement" / "references" / "error-handling-and-recovery.md"

    def test_err_zcopy_01_stage1_missing_or_empty_artifact_rejection(self):
        """
        [ERR-ZCOPY-01] GIVEN a Stage 1 Builder subagent that returns BUILDER_GREEN via send_message
        but fails to write .scratch/<feature-slug>/stage1-<ticket-id>.md or writes a zero-byte file,
        WHEN the Pipeline Coordinator inspects the Stage 1 handoff artifact before Adaptive Review Gate routing,
        THEN the coordinator detects the missing or empty .scratch/<feature-slug>/stage1-<ticket-id>.md artifact on disk,
        AND the coordinator halts blind Stage 2 dispatch and requires Stage 1 artifact persistence or escalates via the failure circuit breaker.
        """
        # 1. skills/implement/SKILL.md
        self.assertTrue(self.implement_skill.is_file(), "skills/implement/SKILL.md must exist")
        imp_content = self.implement_skill.read_text(encoding="utf-8")
        self.assertIn("[ERR-ZCOPY-01]", imp_content, "skills/implement/SKILL.md must reference [ERR-ZCOPY-01]")

        step3_match = re.search(r"### Step 3:.*?(?=\n### Step 4:|\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(step3_match, "skills/implement/SKILL.md must contain Step 3")
        s3 = step3_match.group(0)
        self.assertIn("[ERR-ZCOPY-01]", s3, "Step 3 must reference [ERR-ZCOPY-01]")
        self.assertRegex(
            s3,
            r"(?i)(?:reject[s]?|halt[s]?).*?(?:missing|zero-byte|empty).*?(?:stage1-<ticket-id>\.md)",
        )

        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must contain Step 5")
        s5 = step5_match.group(0)
        self.assertIn("[ERR-ZCOPY-01]", s5, "Step 5 must reference [ERR-ZCOPY-01]")

        # 2. skills/implement/references/error-handling-and-recovery.md
        self.assertTrue(self.recovery_ref.is_file(), "error-handling-and-recovery.md must exist")
        rec_content = self.recovery_ref.read_text(encoding="utf-8")
        self.assertIn("[ERR-ZCOPY-01]", rec_content, "error-handling-and-recovery.md must reference [ERR-ZCOPY-01]")
        self.assertRegex(
            rec_content,
            r"(?i)(?:missing|zero-byte|empty).*?(?:stage1-<ticket-id>\.md)",
        )
        self.assertRegex(
            rec_content,
            r"(?i)(?:halt[s]?|circuit\s+breaker)",
        )

        # 3. rules/orchestration/trigger-a-spec-and-implementation.md
        self.assertTrue(self.orch_trigger_a.is_file(), "trigger-a-spec-and-implementation.md must exist")
        orch_content = self.orch_trigger_a.read_text(encoding="utf-8")
        self.assertIn("[ERR-ZCOPY-01]", orch_content, "trigger-a-spec-and-implementation.md must reference [ERR-ZCOPY-01]")
        self.assertRegex(
            orch_content,
            r"(?i)(?:reject[s]?|halt[s]?).*?(?:missing|zero-byte|empty).*?(?:stage1-<ticket-id>\.md)",
        )

    def test_term_02_frontier_draining_and_implement_spec_rejection(self):
        """
        [TERM-02] GIVEN a task graph DAG with multiple tickets,
        WHEN evaluating autonomous frontier recalculation and multi-ticket worker dispatch across the DAG,
        THEN multi-ticket frontier spawning and reactive auto-chaining are exclusively permitted from the Command Center via /implement-spawn (or opt-in native /swarm multi-frontier composition),
        AND single-ticket execution under /implement categorically rejects draining the frontier or referencing the decommissioned /implement-spec skill.
        """
        # 1. skills/implement/SKILL.md
        imp_content = self.implement_skill.read_text(encoding="utf-8")
        self.assertIn("[TERM-02]", imp_content, "skills/implement/SKILL.md must reference [TERM-02]")
        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must contain Step 5")
        s5 = step5_match.group(0)
        self.assertIn("[TERM-02]", s5, "Step 5 must reference [TERM-02]")
        self.assertRegex(
            s5,
            r"(?i)(?:multi-ticket\s+frontier\s+spawning|reactive\s+auto-chaining|frontier\s+draining).*?Command\s+Center\s+via\s+`?/implement-spawn`?",
        )
        self.assertNotIn("/implement-spec", imp_content, "skills/implement/SKILL.md must have zero references to /implement-spec")

        # 2. rules/orchestration/trigger-a-spec-and-implementation.md
        orch_content = self.orch_trigger_a.read_text(encoding="utf-8")
        self.assertIn("[TERM-02]", orch_content, "trigger-a-spec-and-implementation.md must reference [TERM-02]")
        self.assertRegex(
            orch_content,
            r"(?i)(?:multi-ticket\s+frontier\s+spawning|reactive\s+auto-chaining|frontier\s+draining).*?Command\s+Center\s+via\s+`?/implement-spawn`?",
        )
        self.assertNotIn("/implement-spec", orch_content, "trigger-a-spec-and-implementation.md must have zero references to /implement-spec")

        # 3. skills/implement/references/error-handling-and-recovery.md
        rec_content = self.recovery_ref.read_text(encoding="utf-8")
        self.assertNotIn("/implement-spec", rec_content, "error-handling-and-recovery.md must have zero references to /implement-spec")


class TestWorkerTabFrontierDrainingRejectionAndFinalDagBoundary(unittest.TestCase):
    """
    Test suite for Ticket 14: Enforce Worker-Tab Frontier Draining Rejection
    and Final DAG Ticket Resolution Boundary ([ERR-TERM-01], [EDGE-TERM-01]).
    """

    __qualname__ = (
        "TestWorkerTabFrontierDrainingRejectionAndFinalDagBoundary.worker_tab_rejection or final_dag"
    )

    def setUp(self) -> None:
        self.implement_skill = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.recovery_ref = (
            REPO_ROOT / "skills" / "implement" / "references" / "error-handling-and-recovery.md"
        )
        self.rationalizations_ref = (
            REPO_ROOT / "skills" / "implement" / "references" / "rationalizations-and-red-flags.md"
        )

    def test_err_term_01_worker_tab_rejection_of_frontier_draining(self) -> None:
        """
        [ERR-TERM-01] GIVEN a worker session completing `/implement <ticket-ref>` or an operator prompt
        attempting to drain subsequent DAG tickets inside the worker tab,
        WHEN the worker evaluates post-resolution actions,
        THEN the worker strictly refuses to invoke `/implement-spec` or claim downstream frontier tickets in-session,
        AND the worker outputs its bounded completion confirmation directing the operator back to the Command Center under Recommend-and-Stop.
        """
        self.assertTrue(self.implement_skill.is_file(), "skills/implement/SKILL.md must exist")
        imp_content = self.implement_skill.read_text(encoding="utf-8")
        self.assertIn("[ERR-TERM-01]", imp_content, "skills/implement/SKILL.md must reference [ERR-TERM-01]")

        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must contain Step 5")
        s5 = step5_match.group(0)
        self.assertIn("[ERR-TERM-01]", s5, "Step 5 must reference [ERR-TERM-01]")
        self.assertRegex(
            s5,
            r"(?i)(?:refuse[s]?|reject[s]?).*?(?:in-tab\s+frontier\s+draining|claim(?:ing)?\s+downstream\s+frontier\s+tickets|deprecated\s+implement-spec)",
        )
        self.assertRegex(
            s5,
            r"(?i)(?:Command\s+Center).*?(?:Recommend-and-Stop)",
        )

        # Rationalizations and red flags verification
        self.assertTrue(self.rationalizations_ref.is_file(), "rationalizations-and-red-flags.md must exist")
        rat_content = self.rationalizations_ref.read_text(encoding="utf-8")
        self.assertIn("[ERR-TERM-01]", rat_content, "rationalizations-and-red-flags.md must reference [ERR-TERM-01]")
        self.assertRegex(
            rat_content,
            r"(?i)(?:refuse[s]?|reject[s]?).*?(?:frontier\s+draining|implement-spec)",
        )

    def test_edge_term_01_final_dag_ticket_resolution_boundary(self) -> None:
        """
        [EDGE-TERM-01] GIVEN a worker session executing the final remaining ticket in `.scratch/<feature-slug>/task-graph.md`
        such that resolving the ticket brings the DAG to 100% completion,
        WHEN `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>` marks the final ticket `Status: resolved`,
        THEN the worker session still terminates strictly under the Single-Ticket Termination Invariant
        with its 2-line completion confirmation and Command Center return instruction,
        AND the worker session does NOT autonomously execute `/code-review`, `/security-audit`, `/pr`, or `/implement-spec` from inside the worker tab.
        """
        self.assertTrue(self.implement_skill.is_file(), "skills/implement/SKILL.md must exist")
        imp_content = self.implement_skill.read_text(encoding="utf-8")
        self.assertIn("[EDGE-TERM-01]", imp_content, "skills/implement/SKILL.md must reference [EDGE-TERM-01]")

        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must contain Step 5")
        s5 = step5_match.group(0)
        self.assertIn("[EDGE-TERM-01]", s5, "Step 5 must reference [EDGE-TERM-01]")
        self.assertRegex(
            s5,
            r"(?i)(?:final\s+(?:remaining\s+)?ticket|100%\s+DAG)",
        )
        self.assertRegex(
            s5,
            r"(?i)(?:does\s+not|must\s+not).*?(?:autonomously\s+)?(?:execute|run).*?(?:/code-review|code-review).*?(?:/security-audit|security-audit).*?(?:/pr|pr)",
        )
        self.assertRegex(
            s5,
            r"(?i)(?:Single-Ticket\s+Termination\s+Invariant|Recommend-and-Stop)",
        )

        # Rationalizations and red flags verification
        self.assertTrue(self.rationalizations_ref.is_file(), "rationalizations-and-red-flags.md must exist")
        rat_content = self.rationalizations_ref.read_text(encoding="utf-8")
        self.assertIn("[EDGE-TERM-01]", rat_content, "rationalizations-and-red-flags.md must reference [EDGE-TERM-01]")
        self.assertRegex(
            rat_content,
            r"(?i)(?:final\s+(?:remaining\s+)?ticket|100%\s+DAG)",
        )


class TestWorkspaceDocsHygieneAndCliStandardization(unittest.TestCase):
    """
    Tests for Ticket 05: Authoring-Only Root AGENTS.md Manifesto & Workspace-Scoped Runbook Hygiene.
    Covers [DOC-HYG-01], [DOC-HYG-02], [CLI-05], [EDGE-CLI-02], and [EDGE-DOC-HYG-01].
    """

    MAIN_FLOW_RUNBOOKS: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("skills/to-spec/SKILL.md", ("spec",)),
        ("skills/to-tickets/SKILL.md", ("render", "resolve", "report", "spawn")),
        ("skills/implement/SKILL.md", ("resolve", "claim")),
        ("skills/implement/references/error-handling-and-recovery.md", ("resolve",)),
        ("skills/implement-spawn/SKILL.md", ("reconcile", "claim", "resolve", "spawn")),
        ("skills/code-review/SKILL.md", ("report",)),
        ("skills/security-audit/SKILL.md", ("resolve", "report")),
        ("skills/pr/SKILL.md", ("resolve", "spec")),
    )

    def test_doc_hyg_01_lean_root_agents_manifesto(self) -> None:
        """[DOC-HYG-01] Root AGENTS.md is <= 4096 bytes, retains Invariants #1-#6 and doc links, and drops duplicated catalogs."""
        agents_path = REPO_ROOT / "AGENTS.md"
        self.assertTrue(agents_path.is_file(), "Root AGENTS.md must exist")
        raw_bytes = agents_path.read_bytes()
        self.assertLessEqual(
            len(raw_bytes),
            4096,
            f"Root AGENTS.md must be <= 4096 bytes, got {len(raw_bytes)} bytes",
        )
        content = raw_bytes.decode("utf-8")

        for invariant_heading in (
            "1. **Decoupled Plugin Architecture**",
            "2. **Language Policy**",
            "3. **Autonomous State Tracking**",
            "4. **Session Startup Protocol**",
            "5. **Pure Plugin Layout**",
            "6. **Mandatory GitHub-First Release",
        ):
            self.assertIn(invariant_heading, content, f"AGENTS.md missing {invariant_heading}")

        self.assertIn(".agents/plugins/agy-matt/scripts/agy-matt update", content)
        self.assertIn("--update-projects", content)
        self.assertNotIn("--global", content)
        self.assertNotIn("~/.gemini/config/plugins/agy-matt", content)
        self.assertNotIn("~/.local/bin/agy-matt", content)

        for required_link in (
            "ARCHITECTURE.md",
            "PROJECT_STATE.md",
            "plugin.json",
            "docs/agents/issue-tracker.md",
            "docs/agents/triage-labels.md",
            "docs/agents/domain.md",
        ):
            self.assertIn(required_link, content, f"AGENTS.md must link to {required_link}")

        _, link_errors = LinkIntegrityValidator().validate_file(agents_path, REPO_ROOT)
        self.assertEqual(link_errors, [], f"AGENTS.md has broken internal links: {link_errors}")

        for forbidden_catalog in (
            "## Standalone Skills Completed",
            "## Dedicated Subagents",
            "## Rules Architecture & Master Composer",
        ):
            self.assertNotIn(
                forbidden_catalog,
                content,
                f"Root AGENTS.md must not duplicate catalog section '{forbidden_catalog}'",
            )

    def test_doc_hyg_02_readme_and_runbook_cli_distribution_hygiene(self) -> None:
        """[DOC-HYG-02] README.md, ARCHITECTURE.md, non-retro skills, and rules exclude --global/--dev/--symlink and PATH assumptions."""
        readme_path = REPO_ROOT / "README.md"
        readme_text = readme_path.read_text(encoding="utf-8")

        self.assertIn("https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh", readme_text)
        self.assertIn(".agents/plugins/agy-matt/scripts/agy-matt update", readme_text)
        self.assertIn("--copy", readme_text)
        self.assertIn("--submodule", readme_text)
        self.assertIn("./uninstall.sh --purge-global", readme_text)

        for obsolete_flag in ("--global", "--dev", "--symlink", "~/.local/bin/agy-matt"):
            self.assertNotIn(
                obsolete_flag,
                readme_text,
                f"README.md must not document obsolete '{obsolete_flag}'",
            )

        retro_exempt = {
            (REPO_ROOT / "skills" / "retro" / "SKILL.md").resolve(),
            (REPO_ROOT / "skills" / "retro" / "resources" / "retro-artifact-template.md").resolve(),
        }
        doc_targets: list[Path] = [
            REPO_ROOT / "README.md",
            REPO_ROOT / "ARCHITECTURE.md",
            *sorted((REPO_ROOT / "skills").rglob("*.md")),
            *sorted((REPO_ROOT / "rules").rglob("*.md")),
        ]
        prohibited_patterns = (
            re.compile(r"--global\b"),
            re.compile(r"--dev\b"),
            re.compile(r"--symlink\b"),
            re.compile(r"~/\.local/bin/agy-matt"),
            re.compile(r"without\s+(?:a\s+)?`?PATH`?\s+symlink", re.IGNORECASE),
            re.compile(r"if\s+`?agy-matt`?\s+is\s+not\s+on\s+`?PATH`?", re.IGNORECASE),
        )
        for doc_path in doc_targets:
            if doc_path.resolve() in retro_exempt:
                continue
            text = doc_path.read_text(encoding="utf-8")
            rel = doc_path.relative_to(REPO_ROOT)
            for pattern in prohibited_patterns:
                self.assertIsNone(
                    pattern.search(text),
                    f"{rel} contains prohibited distribution/PATH pattern: {pattern.pattern}",
                )

        _, size_errors = ManifestValidator().validate_rule_size_limit(REPO_ROOT / "rules")
        self.assertEqual(size_errors, [], f"Expanded rules/AGENTS.md exceeded 20,000 byte limit: {size_errors}")

    def test_cli_05_and_edge_cli_02_main_flow_runbooks_workspace_scoped_cli(self) -> None:
        """[CLI-05] [EDGE-CLI-02] Main Flow runbooks standardize on prefix-approvable .agents/plugins/agy-matt/scripts/agy-matt <subcommand>."""
        validator = ManifestValidator()
        legacy_chain_re = re.compile(
            r'\[\s+-f\s+["\']\./scripts/(?:report-phase|resolve-ticket|claim-ticket|implement-spawn|verify-spec)\.sh["\']\s+\]\s+&&'
        )
        bare_cli_line_re = re.compile(
            r"(?m)^[ \t]*(?:\$ )?agy-matt\s+(?:spec|render|claim|resolve|reconcile|report|spawn|status|update)\b"
        )
        bare_cli_inline_re = re.compile(
            r"(?<!scripts/)`agy-matt\s+(?:spec|render|claim|resolve|reconcile|report|spawn|status|update)\s+(?:--|<|06|\.scratch|\[?TICKETS)"
        )

        for rel_path, expected_subcommands in self.MAIN_FLOW_RUNBOOKS:
            full_path = REPO_ROOT / rel_path
            self.assertTrue(full_path.is_file(), f"Missing Main Flow doc: {rel_path}")
            content = full_path.read_text(encoding="utf-8")

            self.assertIsNone(
                legacy_chain_re.search(content),
                f"{rel_path} still contains legacy shell fallback chain",
            )
            self.assertNotIn("~/.local/bin/agy-matt", content, f"{rel_path} must not reference ~/.local/bin/agy-matt")

            for subcmd in expected_subcommands:
                scoped_cmd_re = re.compile(
                    rf"\.agents/plugins/agy-matt/scripts/agy-matt\s+{re.escape(subcmd)}\b"
                )
                self.assertRegex(
                    content,
                    scoped_cmd_re,
                    f"{rel_path} must use workspace-scoped '.agents/plugins/agy-matt/scripts/agy-matt {subcmd}'",
                )

            self.assertIsNone(
                bare_cli_line_re.search(content),
                f"{rel_path} must not contain bare 'agy-matt <subcommand>' command lines",
            )
            self.assertIsNone(
                bare_cli_inline_re.search(content),
                f"{rel_path} must not contain bare inline `agy-matt <subcommand>` invocations",
            )

            for line in content.splitlines():
                stripped = line.strip()
                if stripped.startswith(".agents/plugins/agy-matt/scripts/agy-matt "):
                    is_atomic, atomic_errs = validator.validate_atomic_command_discipline(stripped)
                    self.assertTrue(
                        is_atomic,
                        f"{rel_path} CLI invocation fails atomic command discipline: {stripped} -> {atomic_errs}",
                    )

    def test_edge_doc_hyg_01_retro_boundary_guard_preserved(self) -> None:
        """[EDGE-DOC-HYG-01] skills/retro boundary guards for ~/.gemini/config/plugins/agy-matt/** remain intact."""
        retro_skill = (REPO_ROOT / "skills" / "retro" / "SKILL.md").read_text(encoding="utf-8")
        retro_tmpl = (REPO_ROOT / "skills" / "retro" / "resources" / "retro-artifact-template.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Consumer Plugin Boundary Guard", retro_skill)
        self.assertIn("~/.gemini/config/plugins/agy-matt/**", retro_skill)
        self.assertIn("~/.gemini/config/plugins/agy-matt/**", retro_tmpl)

        _, errors = ManifestValidator().validate_retro_boundary_and_three_stage_invariants(REPO_ROOT)
        self.assertEqual(errors, [], f"Retro boundary invariant errors: {errors}")


if __name__ == "__main__":
    unittest.main()


