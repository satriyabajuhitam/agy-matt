"""
Tests for Ticket 04: Code Reviewer & TypeScript Pragmatic Exemptions.
Validates full-stack exemptions in agents/code-reviewer.md,
skills/code-review/resources/fowler-smells.md, rules/typescript-standards.md,
and rules/AGENTS.md.
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestCodeReviewerAndDomExemptions(unittest.TestCase):
    def test_code_reviewer_prompt_exemptions(self):
        reviewer_file = REPO_ROOT / "agents" / "code-reviewer.md"
        self.assertTrue(reviewer_file.is_file(), "agents/code-reviewer.md must exist")
        content = reviewer_file.read_text(encoding="utf-8")

        # Must mention Middle Man exemption for controllers/route handlers/server actions
        self.assertIn("Middle Man", content)
        self.assertTrue(
            any(
                term in content
                for term in [
                    "Route Handler",
                    "route handler",
                    "Server Action",
                    "server action",
                    "controller",
                ]
            ),
            "agents/code-reviewer.md must exempt thin full-stack controllers/route handlers/server actions from Middle Man",
        )

        # Must mention Shotgun Surgery exemption for schema/migration/form modifications
        self.assertIn("Shotgun Surgery", content)
        self.assertTrue(
            any(
                term in content
                for term in [
                    "migration",
                    "schema",
                    "database column",
                    "column modification",
                ]
            ),
            "agents/code-reviewer.md must exempt cross-layer database column/schema modifications from Shotgun Surgery",
        )

    def test_fowler_smells_fullstack_exemptions(self):
        fowler_file = (
            REPO_ROOT / "skills" / "code-review" / "resources" / "fowler-smells.md"
        )
        self.assertTrue(
            fowler_file.is_file(),
            "skills/code-review/resources/fowler-smells.md must exist",
        )
        content = fowler_file.read_text(encoding="utf-8")

        # Smell #7 Shotgun Surgery exemption note
        self.assertIn("Shotgun Surgery", content)
        self.assertTrue(
            "migration" in content.lower() or "schema" in content.lower(),
            "Smell #7 must note schema/migration exemptions for relational full-stack apps",
        )

        # Smell #11 Middle Man exemption note
        self.assertIn("Middle Man", content)
        self.assertTrue(
            "controller" in content.lower()
            or "route handler" in content.lower()
            or "server action" in content.lower(),
            "Smell #11 must note controller/route handler/server action exemptions for full-stack apps",
        )

    def test_typescript_standards_dom_exception(self):
        ts_standards_file = REPO_ROOT / "rules" / "typescript-standards.md"
        self.assertTrue(
            ts_standards_file.is_file(), "rules/typescript-standards.md must exist"
        )
        content = ts_standards_file.read_text(encoding="utf-8")

        # Scoped type assertions on browser DOM event targets
        self.assertIn("HTMLInputElement", content)
        self.assertTrue(
            "DOM" in content or "event" in content.lower(),
            "rules/typescript-standards.md must explicitly permit scoped browser DOM event assertions",
        )

    def test_agents_rule_dom_exception(self):
        agents_rule_file = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(agents_rule_file.is_file(), "rules/AGENTS.md must exist")
        content = agents_rule_file.read_text(encoding="utf-8")

        # Resolve Antigravity @[label](path) includes if present
        for match in re.finditer(r"@\[[^\]]*\]\(([^)]+)\)", content):
            inc_file = (REPO_ROOT / "rules" / match.group(1)).resolve()
            if inc_file.is_file():
                content += "\n" + inc_file.read_text(encoding="utf-8")

        # Consolidated rules section 2 must permit scoped DOM event assertions
        self.assertIn("HTMLInputElement", content)
        self.assertTrue(
            "DOM" in content or "event" in content.lower(),
            "rules/AGENTS.md section 2 must explicitly document scoped DOM event target assertion exemption",
        )


if __name__ == "__main__":
    unittest.main()
