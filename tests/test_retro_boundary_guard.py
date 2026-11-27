"""
Contract tests for Ticket 02: /retro Consumer Plugin Boundary Guard, Mode Detection,
Two-Bucket Chat Proposals, and Clean Templates.

Covers scenarios:
- [RETRO-MODE-01]: Deterministic Authoring vs. Consumer Mode Detection & target maps
- [RETRO-GUARD-01]: Universal Consumer Plugin Boundary Guard across both modes
- [RETRO-BUCKET-01]: Two-bucket chat proposals & opt-in .scratch/retro-upstream-agy-matt.md
- [ERR-RETRO-01]: Fail-closed mode detection & hook-proposal-template.json validity
- [ERR-RETRO-02]: Canonical path resolution blocking symlinked plugin.json & traversals
- [EDGE-RETRO-01]: Unrelated plugin repos & sessions rooted inside plugin install dirs
- [EDGE-RETRO-02]: Opt-in rejection, unwritable .scratch/ IO safety, GitHub-first sync
"""

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import LinkIntegrityValidator


SKILL_PATH = REPO_ROOT / "skills" / "retro" / "SKILL.md"
ARTIFACT_TEMPLATE_PATH = REPO_ROOT / "skills" / "retro" / "resources" / "retro-artifact-template.md"
HOOK_TEMPLATE_PATH = REPO_ROOT / "skills" / "retro" / "resources" / "hook-proposal-template.json"


class TestRetroBoundaryGuardContracts(unittest.TestCase):
    """Verifies /retro runbook, artifact template, and hook template contracts."""

    skill_text: str
    artifact_text: str
    hook_text: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.skill_text = SKILL_PATH.read_text(encoding="utf-8")
        cls.artifact_text = ARTIFACT_TEMPLATE_PATH.read_text(encoding="utf-8")
        cls.hook_text = HOOK_TEMPLATE_PATH.read_text(encoding="utf-8")

    def test_retro_mode_detection_and_target_maps_retro_mode_01(self) -> None:
        """[RETRO-MODE-01] Step 1 defines deterministic Authoring vs. Consumer Mode Detection and mode-scoped target maps."""
        skill = self.skill_text

        self.assertIn("Authoring vs. Consumer Mode Detection", skill)
        self.assertIn("Authoring Mode", skill)
        self.assertIn("Consumer Mode", skill)
        self.assertIn("plugin.json", skill)
        self.assertIn('"name": "agy-matt"', skill)
        self.assertIn(".agents/plugins/", skill)
        self.assertIn("~/.gemini/config/plugins/", skill)

        # Authoring Mode canonical root targets
        for target in ("rules/*.md", "hooks.json", "skills/**", "scripts/**", "CODING_STANDARDS.md", "AGENTS.md"):
            self.assertIn(target, skill, f"Authoring Mode target map must include {target}")

        # Consumer Mode workspace-owned targets
        for target in (
            "AGENTS.md",
            "GLOSSARY.md",
            "CODING_STANDARDS.md",
            ".agents/rules/*.md",
            ".agents/hooks.json",
        ):
            self.assertIn(target, skill, f"Consumer Mode target map must include {target}")

    def test_universal_consumer_plugin_boundary_guard_retro_guard_01(self) -> None:
        """[RETRO-GUARD-01] Prohibits vendor bundle mutations in both modes and bans unqualified Consumer Mode rules/AGENTS.md guidance."""
        skill = self.skill_text

        self.assertIn("Consumer Plugin Boundary Guard", skill)
        self.assertIn(".agents/plugins/agy-matt/**", skill)
        self.assertIn("~/.gemini/config/plugins/agy-matt/**", skill)
        self.assertIn("write_file", skill)
        self.assertIn("edit_file", skill)

        # Explicitly enforced across BOTH modes (including dogfooding copies)
        lowered = skill.lower()
        self.assertTrue(
            "both consumer mode and authoring mode" in lowered or "both modes" in lowered,
            "Boundary guard must explicitly apply across both Consumer Mode and Authoring Mode",
        )

        # Legacy unqualified Consumer Mode directive must be removed
        self.assertNotIn(
            "Direct coding standards to `rules/AGENTS.md`",
            skill,
            "SKILL.md must not direct general coding standards to unqualified rules/AGENTS.md",
        )
        self.assertNotIn(
            "Antigravity Hook (`hooks.json`)",
            skill,
            "SKILL.md audit categories table must not direct hooks to unqualified hooks.json",
        )
        self.assertIn(".agents/hooks.json", skill)
        self.assertIn(".agents/rules/*.md", skill)

    def test_two_bucket_chat_proposals_and_opt_in_upstream_report_retro_bucket_01(self) -> None:
        """[RETRO-BUCKET-01] Step 3/4 and retro-artifact-template.md present Two-Bucket chat proposals without mandatory Brain UI Artifact."""
        skill = self.skill_text
        template = self.artifact_text

        # Direct chat presentation (no mandatory Brain UI Artifact)
        self.assertNotIn("Present Proposals via Antigravity Artifact", skill)
        self.assertIn("Two-Bucket", skill)
        self.assertIn("directly in chat", skill.lower())

        for doc_name, content in (("SKILL.md", skill), ("retro-artifact-template.md", template)):
            self.assertIn("Project Environment Fixes", content, f"{doc_name} must define Project Environment Fixes bucket")
            self.assertIn("Upstream `agy-matt` Friction", content, f"{doc_name} must define Upstream `agy-matt` Friction bucket")
            self.assertIn("read-only", content.lower(), f"{doc_name} must mark upstream friction as read-only triage")
            self.assertIn(".scratch/retro-upstream-agy-matt.md", content, f"{doc_name} must reference .scratch/retro-upstream-agy-matt.md")

        # Explicit ask_question sign-off before any file writes, opt-in upstream report
        self.assertIn("ask_question", skill)
        self.assertIn("opt-in", skill.lower())
        self.assertIn("ask_question", template)

    def test_fail_closed_parsing_and_clean_templates_err_retro_01(self) -> None:
        """[ERR-RETRO-01] Fail-closed Consumer Mode fallback on bad plugin.json; hook-proposal-template.json valid JSON without legacy script."""
        skill = self.skill_text
        template = self.artifact_text

        lowered = skill.lower()
        for condition in ("malformed", "missing", "unreadable"):
            self.assertIn(condition, lowered, f"SKILL.md must specify fail-closed handling for {condition} plugin.json")
        self.assertIn("fail closed", lowered.replace("-", " "))

        # hook-proposal-template.json must parse as valid JSON and exclude legacy verify-build.sh
        parsed = json.loads(self.hook_text)
        self.assertIsInstance(parsed, dict)
        self.assertNotIn(
            "./skills/implement/scripts/verify-build.sh",
            self.hook_text,
            "hook-proposal-template.json must not reference legacy ./skills/implement/scripts/verify-build.sh",
        )
        self.assertIn(".agents/hooks.json", self.hook_text)

        # retro-artifact-template.md must not instruct writing to rules/AGENTS.md or unqualified hooks.json
        self.assertNotIn("rules/AGENTS.md", template)
        self.assertNotIn("{hooks.json |", template)
        self.assertIn(".agents/hooks.json", template)

    def test_canonical_symlink_and_path_traversal_guard_err_retro_02(self) -> None:
        """[ERR-RETRO-02] Canonical path resolution blocks symlinked plugin.json and relative path traversals into vendor bundles."""
        skill = self.skill_text
        lowered = skill.lower()

        self.assertIn("symlink", lowered)
        self.assertTrue(
            "realpath" in lowered or "canonical" in lowered,
            "SKILL.md must require canonical path / symlink resolution",
        )
        self.assertTrue(
            "../.agents/plugins/agy-matt" in skill or "traversal" in lowered,
            "SKILL.md must explicitly reject relative path traversals into vendor plugin bundles",
        )

    def test_unrelated_plugin_and_install_dir_workspace_edge_retro_01(self) -> None:
        """[EDGE-RETRO-01] Unrelated plugin names (e.g. acme-devtools) and sessions inside install dirs fail closed to Consumer Mode."""
        skill = self.skill_text

        self.assertTrue(
            "acme-devtools" in skill or "unrelated" in skill.lower(),
            "SKILL.md must explicitly address repositories authoring an unrelated plugin",
        )
        self.assertTrue(
            "rooted inside" in skill.lower() or "located inside" in skill.lower() or "inside `.agents/plugins/`" in skill.lower(),
            "SKILL.md must explicitly address sessions rooted inside plugin install directories",
        )

    def test_opt_in_rejection_unwritable_scratch_and_github_sync_edge_retro_02(self) -> None:
        """[EDGE-RETRO-02] Declining upstream items skips .scratch write, unwritable .scratch/ fails safely, Authoring Mode syncs via install.sh."""
        skill = self.skill_text
        lowered = skill.lower()

        self.assertTrue(
            "declin" in lowered or "skips" in lowered or "only when" in lowered,
            "SKILL.md must state declining upstream friction items never writes .scratch/retro-upstream-agy-matt.md",
        )
        self.assertTrue(
            "unwritable" in lowered or "io error" in lowered,
            "SKILL.md must specify explicit IO error handling for unwritable .scratch/ without partial files or vendor mutations",
        )
        self.assertIn("install.sh", skill)
        self.assertTrue(
            "github-first" in lowered or "origin/main" in lowered,
            "SKILL.md must reference GitHub-first install.sh sync for Authoring Mode",
        )

    def test_retro_markdown_links_resolve_cleanly(self) -> None:
        """All internal markdown links in skills/retro/SKILL.md and retro-artifact-template.md must resolve cleanly."""
        validator = LinkIntegrityValidator()
        errors: list[object] = []
        for path in (SKILL_PATH, ARTIFACT_TEMPLATE_PATH):
            _, file_errors = validator.validate_file(path, REPO_ROOT)
            errors.extend(file_errors)
        self.assertEqual(errors, [], f"Internal markdown link errors in skills/retro: {errors}")


if __name__ == "__main__":
    unittest.main()
