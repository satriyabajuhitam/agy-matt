"""
Unit and integration tests for Track 17 Upstream Ticket Standards ([UP-01], [UP-02]).
Validates concrete seam anchors, targeted verification commands, and tracer-bullet scenario budget.
"""

import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

from scripts.internal.verify_integrity import ManifestValidator, ValidationError


class TestUpstreamTicketStandards(unittest.TestCase):
    """Verifies Upstream Ticket Generation Standards & Tracer-Bullet Slicing Ceiling ([UP-01], [UP-02])."""

    def setUp(self):
        self.validator = ManifestValidator()
        self.to_tickets_skill = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        self.template_local = REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-local.md"
        self.template_github = REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-github.md"

    def test_to_tickets_skill_exists(self):
        self.assertTrue(self.to_tickets_skill.is_file(), "skills/to-tickets/SKILL.md must exist")
        self.assertTrue(self.template_local.is_file(), "ticket-template-local.md must exist")
        self.assertTrue(self.template_github.is_file(), "ticket-template-github.md must exist")

    def test_to_tickets_skill_concrete_seam_and_targeted_tests_up01(self):
        """[UP-01] skills/to-tickets/SKILL.md enforces concrete seam anchors and targeted test commands."""
        content = self.to_tickets_skill.read_text(encoding="utf-8")
        self.assertIn("[UP-01]", content, "skills/to-tickets/SKILL.md must reference scenario [UP-01]")
        self.assertIn("path/to/file.ts#symbol_or_handler", content, "skills/to-tickets/SKILL.md must specify concrete seam anchor syntax")
        self.assertTrue(
            "broad director" in content.lower() or "broad module" in content.lower(),
            "skills/to-tickets/SKILL.md must strictly prohibit broad directories or ambiguous module paths in seams",
        )
        self.assertTrue(
            "targeted test" in content.lower() or "targeted verification" in content.lower(),
            "skills/to-tickets/SKILL.md must require targeted test commands in Verification",
        )
        self.assertTrue(
            "broad repository test" in content.lower() or "global test" in content.lower() or "broad test suite" in content.lower(),
            "skills/to-tickets/SKILL.md must strictly prohibit broad repository test suites in ticket contracts",
        )

    def test_to_tickets_skill_slicing_ceiling_up02(self):
        """[UP-02] skills/to-tickets/SKILL.md strictly caps ticket sizing at <= 2 Given/When/Then scenarios."""
        content = self.to_tickets_skill.read_text(encoding="utf-8")
        self.assertIn("[UP-02]", content, "skills/to-tickets/SKILL.md must reference scenario [UP-02]")
        self.assertTrue(
            "maximum of 2" in content.lower() or "<= 2" in content or "1–2" in content or "1-2" in content,
            "skills/to-tickets/SKILL.md must strictly bound ticket slicing to a maximum of 2 scenarios",
        )
        self.assertTrue(
            "partition" in content.lower() or "split" in content.lower(),
            "skills/to-tickets/SKILL.md must mandate splitting or partitioning slices with 3 or more scenarios",
        )

    def test_ticket_template_local_execution_contracts(self):
        """[UP-01, UP-02] ticket-template-local.md enforces concrete seam, targeted test, and scenario ceiling."""
        content = self.template_local.read_text(encoding="utf-8")
        self.assertIn("#symbol", content, "ticket-template-local.md Seam key must specify concrete file#symbol anchor")
        self.assertTrue(
            "-t " in content or "-k " in content,
            "ticket-template-local.md Verification key must demonstrate targeted test runner flags (-t or -k)",
        )
        self.assertTrue(
            "2" in content and ("max" in content.lower() or "scenario" in content.lower()),
            "ticket-template-local.md must specify <= 2 scenarios ceiling in Acceptance Criteria or Sizing",
        )

    def test_ticket_template_github_execution_contracts(self):
        """[UP-01, UP-02] ticket-template-github.md enforces concrete seam, targeted test, and scenario ceiling."""
        content = self.template_github.read_text(encoding="utf-8")
        self.assertIn("#symbol", content, "ticket-template-github.md Seam key must specify concrete file#symbol anchor")
        self.assertTrue(
            "-t " in content or "-k " in content,
            "ticket-template-github.md Verification key must demonstrate targeted test runner flags (-t or -k)",
        )
        self.assertTrue(
            "2" in content and ("max" in content.lower() or "scenario" in content.lower()),
            "ticket-template-github.md must specify <= 2 scenarios ceiling in Acceptance Criteria or Sizing",
        )

    def test_validator_upstream_ticket_standards_live(self):
        """Verifies ManifestValidator.validate_upstream_ticket_standards passes on the workspace."""
        self.assertTrue(
            hasattr(self.validator, "validate_upstream_ticket_standards"),
            "ManifestValidator must implement validate_upstream_ticket_standards",
        )
        scanned, errors = self.validator.validate_upstream_ticket_standards(REPO_ROOT)
        self.assertGreaterEqual(scanned, 2, "Must scan to-tickets skill and ticket template resources")
        self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {[e.message for e in errors]}")

    def test_validator_catches_missing_to_tickets_skill(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "Missing required skill" in e.message for e in errors))

    def test_validator_catches_missing_up01_tag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "to-tickets"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("# to-tickets\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\ntargeted test\nbroad repository test prohibited\n[UP-02] maximum of 2 scenarios, split", encoding="utf-8")
            (skill_dir / "resources").mkdir()
            (skill_dir / "resources" / "ticket-template-local.md").write_text("# Ticket\n**Seam:** #symbol (broad directories prohibited)\n**Verification:** -t 'foo' (broad test suite prohibited)\nMax 2 scenarios\n", encoding="utf-8")
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "[UP-01]" in e.message for e in errors))

    def test_validator_catches_missing_concrete_seam_rule(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "to-tickets"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("# to-tickets\n[UP-01]\ntargeted test\nbroad repository test prohibited\n[UP-02] maximum of 2 scenarios, split", encoding="utf-8")
            (skill_dir / "resources").mkdir()
            (skill_dir / "resources" / "ticket-template-local.md").write_text("# Ticket\n**Seam:** #symbol (broad directories prohibited)\n**Verification:** -t 'foo' (broad test suite prohibited)\nMax 2 scenarios\n", encoding="utf-8")
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "path/to/file.ts#symbol_or_handler" in e.message for e in errors))

    def test_validator_catches_missing_slicing_ceiling_rule(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "to-tickets"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\ntargeted test\nbroad repository test prohibited\n[UP-02] unbound scenarios", encoding="utf-8")
            (skill_dir / "resources").mkdir()
            (skill_dir / "resources" / "ticket-template-local.md").write_text("# Ticket\n**Seam:** #symbol (broad directories prohibited)\n**Verification:** -t 'foo' (broad test suite prohibited)\nMax 2 scenarios\n", encoding="utf-8")
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "maximum of 2" in e.message for e in errors))

    def test_validator_catches_template_violations(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "to-tickets"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\ntargeted test\nbroad repository test prohibited\n[UP-02] maximum of 2 scenarios, split", encoding="utf-8")
            (skill_dir / "resources").mkdir()
            # Missing #symbol in template
            (skill_dir / "resources" / "ticket-template-local.md").write_text("# Ticket\n**Seam:** src/auth/\n**Verification:** -t 'foo' (broad test suite prohibited)\nMax 2 scenarios\n", encoding="utf-8")
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "file#symbol" in e.message for e in errors))


if __name__ == "__main__":
    unittest.main()
