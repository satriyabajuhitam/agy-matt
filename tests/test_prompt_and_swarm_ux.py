"""
Tests for Track 8: Agent Prompting & Swarm UX Ergonomics.
Covers Ticket 01 (Starter Prompt Templates & Runbook Handoffs),
Ticket 02 (Structured Subagent Brief), Ticket 03 (Prompt Engineering Discipline),
and Ticket 04 (Verification & Integrity).
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestStarterPromptTemplates(unittest.TestCase):
    """Test suite for Ticket 01: Starter Prompt Templates & Runbook Handoffs."""

    def test_ticket_template_local_starter_prompt(self):
        template_file = (
            REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-local.md"
        )
        self.assertTrue(
            template_file.is_file(),
            "skills/to-tickets/resources/ticket-template-local.md must exist",
        )
        content = template_file.read_text(encoding="utf-8")

        self.assertIn(
            "## Ready-to-Run Starter Prompt",
            content,
            "ticket-template-local.md must include '## Ready-to-Run Starter Prompt' heading",
        )
        self.assertIn(
            "/implement",
            content,
            "ticket-template-local.md starter prompt must invoke /implement",
        )
        self.assertIn("Context:", content)
        self.assertIn("Seam:", content)
        self.assertIn("Verification:", content)
        self.assertIn("Guardrails:", content)

    def test_ticket_template_github_starter_prompt(self):
        template_file = (
            REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-github.md"
        )
        self.assertTrue(
            template_file.is_file(),
            "skills/to-tickets/resources/ticket-template-github.md must exist",
        )
        content = template_file.read_text(encoding="utf-8")

        self.assertIn(
            "## Ready-to-Run Starter Prompt",
            content,
            "ticket-template-github.md must include '## Ready-to-Run Starter Prompt' heading",
        )
        self.assertIn(
            "/implement",
            content,
            "ticket-template-github.md starter prompt must invoke /implement",
        )
        self.assertIn("Context:", content)
        self.assertIn("Seam:", content)
        self.assertIn("Verification:", content)
        self.assertIn("Guardrails:", content)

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


if __name__ == "__main__":
    unittest.main()

