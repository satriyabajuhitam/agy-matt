"""
Tests for Agent Prompting, Ticket Metadata Contracts, Seam Ownership, and Workspace Docs Hygiene.
"""

import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import (
    LinkIntegrityValidator,
    ManifestValidator,
)


class TestStarterPromptTemplates(unittest.TestCase):
    """Test suite for Ticket 01: Ticket-Centric Metadata & Excision of Legacy Starter Prompts (ADR 0015)."""

    def test_ticket_template_local_metadata_contracts(self) -> None:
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

    def test_ticket_template_local_excision_of_starter_prompt(self) -> None:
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

    def test_ticket_template_github_metadata_contracts(self) -> None:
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

    def test_ticket_template_github_excision_of_starter_prompt(self) -> None:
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

    def test_to_tickets_skill_zero_click_push(self) -> None:
        skill_file = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        self.assertTrue(skill_file.is_file(), "skills/to-tickets/SKILL.md must exist")
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn(
            "Zero-Click Push",
            content,
            "skills/to-tickets/SKILL.md must mandate the Zero-Click Push Invariant",
        )
        self.assertIn("/implement", content)
        # Check Step 3 and Step 5 inclusion
        self.assertIn("Step 3:", content)
        self.assertIn("Step 5:", content)

    def test_implement_skill_frontier_handoff(self) -> None:
        skill_file = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(skill_file.is_file(), "skills/implement/SKILL.md must exist")
        content = skill_file.read_text(encoding="utf-8")

        self.assertIn(
            "Command Center",
            content,
            "skills/implement/SKILL.md completion steps must direct developer back to Command Center",
        )
        self.assertIn(
            "Prompt Suppression",
            content,
            "skills/implement/SKILL.md must prohibit generating downstream prompts in worker session",
        )
        self.assertIn(
            "Recommend-and-Stop",
            content,
            "skills/implement/SKILL.md must specify Recommend-and-Stop termination",
        )

    def test_code_review_skill_completion_handoff(self) -> None:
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




class TestWorkspaceDocsHygieneAndCliStandardization(unittest.TestCase):
    """
    Tests for Ticket 05: Authoring-Only Root AGENTS.md Manifesto & Workspace-Scoped Runbook Hygiene.
    Covers [DOC-HYG-01], [DOC-HYG-02], [CLI-05], [EDGE-CLI-02], and [EDGE-DOC-HYG-01].
    """

    MAIN_FLOW_RUNBOOKS: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("skills/to-spec/SKILL.md", ("spec",)),
        ("skills/to-tickets/SKILL.md", ("render", "spawn")),
        ("skills/to-tickets/references/command-center-routing-and-cockpit.md", ("render", "spawn")),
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
                    self.assertNotIn("&&", stripped, f"Non-atomic CLI line in {rel_path}: {stripped}")
                    self.assertNotIn(";", stripped, f"Non-atomic CLI line in {rel_path}: {stripped}")

    def test_edge_doc_hyg_01_retro_boundary_guard_preserved(self) -> None:
        """[EDGE-DOC-HYG-01] skills/retro boundary guards for ~/.gemini/config/plugins/agy-matt/** remain intact."""
        retro_skill = (REPO_ROOT / "skills" / "retro" / "SKILL.md").read_text(encoding="utf-8")
        retro_tmpl = (REPO_ROOT / "skills" / "retro" / "resources" / "retro-artifact-template.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Consumer Plugin Boundary Guard", retro_skill)
        self.assertIn("~/.gemini/config/plugins/agy-matt/**", retro_skill)
        self.assertIn("~/.gemini/config/plugins/agy-matt/**", retro_tmpl)

        _, errors = ManifestValidator().validate_workspace_docs_hygiene(REPO_ROOT)
        self.assertEqual(errors, [], f"Workspace docs hygiene errors: {errors}")


if __name__ == "__main__":
    unittest.main()


