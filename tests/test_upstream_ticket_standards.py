"""
Unit and integration tests for Track 17 Upstream Ticket Standards ([UP-01], [UP-02]).
Validates concrete seam anchors, targeted verification commands, and tracer-bullet scenario budget.
"""

import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

from scripts.internal.verify_integrity import ManifestValidator, ValidationError


def _setup_mock_repo(
    root: Path,
    skill_content: str | None = None,
    local_template: str | None = None,
    github_template: str | None = None,
    omit_skill: bool = False,
    omit_local_template: bool = False,
    omit_github_template: bool = False,
) -> Path:
    skill_dir = root / "skills" / "to-tickets"
    resources_dir = skill_dir / "resources"
    resources_dir.mkdir(parents=True, exist_ok=True)

    default_skill = (
        "# to-tickets\n\n"
        "### Upstream Ticket Generation Standards ([UP-01], [UP-02])\n"
        "- Concrete Seams ([UP-01]): path/to/file.ts#symbol_or_handler (broad directories prohibited)\n"
        "- Targeted Verification ([UP-01]): targeted test commands required (broad repository test suites prohibited)\n"
        "- Slicing Ceiling ([UP-02]): strictly maximum of 2 scenarios per ticket, partition and split larger slices\n"
    )
    default_template = (
        "# Ticket\n\n"
        "**Context:** spec.md#L1-L20\n"
        "**Seam:** <path/to/file.ts#symbol (broad directories prohibited)>\n"
        "**Verification:** <npm test -- tests/target.test.ts -t \"scenario\" --bail 1 (broad test suites prohibited)>\n"
        "**Guardrails:** TDD\n\n"
        "## Acceptance Criteria\n"
        "- [ ] **[SCENARIO-01]**: Given/When/Then 1\n"
        "- [ ] **[SCENARIO-02]**: Given/When/Then 2 (Max 2 scenarios per ticket)\n\n"
        "## Execution Notes\n"
        "- Sizing: strictly <= 2 scenarios\n"
    )

    if not omit_skill:
        (skill_dir / "SKILL.md").write_text(skill_content if skill_content is not None else default_skill, encoding="utf-8")
    if not omit_local_template:
        (resources_dir / "ticket-template-local.md").write_text(local_template if local_template is not None else default_template, encoding="utf-8")
    if not omit_github_template:
        (resources_dir / "ticket-template-github.md").write_text(github_template if github_template is not None else default_template, encoding="utf-8")

    return root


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
            "broad director" in content.lower() or "broad module" in content.lower(),
            "ticket-template-local.md Seam key must prohibit broad directories",
        )
        self.assertTrue(
            "-t " in content or "-k " in content,
            "ticket-template-local.md Verification key must demonstrate targeted test runner flags (-t or -k)",
        )
        self.assertTrue(
            "broad repository test" in content.lower() or "broad test suite" in content.lower(),
            "ticket-template-local.md Verification key must prohibit broad test suites",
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
            "broad director" in content.lower() or "broad module" in content.lower(),
            "ticket-template-github.md Seam key must prohibit broad directories",
        )
        self.assertTrue(
            "-t " in content or "-k " in content,
            "ticket-template-github.md Verification key must demonstrate targeted test runner flags (-t or -k)",
        )
        self.assertTrue(
            "broad repository test" in content.lower() or "broad test suite" in content.lower(),
            "ticket-template-github.md Verification key must prohibit broad test suites",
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
        self.assertGreaterEqual(scanned, 3, "Must scan to-tickets skill and both ticket template resources")
        self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {[e.message for e in errors]}")

    def test_validator_catches_missing_to_tickets_skill(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = _setup_mock_repo(Path(tmpdir), omit_skill=True)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "Missing required skill" in e.message for e in errors))

    def test_validator_catches_missing_up01_tag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n"
                "path/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] maximum of 2 scenarios, split\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "[UP-01]" in e.message for e in errors))

    def test_validator_catches_missing_concrete_seam_rule(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] maximum of 2 scenarios, split\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "path/to/file.ts#symbol_or_handler" in e.message for e in errors))

    def test_validator_catches_missing_seam_broad_directory_prohibition(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] maximum of 2 scenarios, split\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "broad directories" in e.message for e in errors))

    def test_validator_catches_missing_targeted_test_rule(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "broad repository test prohibited\n"
                "[UP-02] maximum of 2 scenarios, split\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "targeted test commands" in e.message for e in errors))

    def test_validator_catches_missing_broad_test_prohibition(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\n"
                "[UP-02] maximum of 2 scenarios, split\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "broad repository test suites" in e.message for e in errors))

    def test_validator_catches_missing_up02_tag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "maximum of 2 scenarios, split\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "[UP-02]" in e.message for e in errors))

    def test_validator_catches_missing_slicing_ceiling_rule(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] unbound scenarios\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "maximum of 2" in e.message for e in errors))

    def test_validator_catches_missing_slicing_split_mandate(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] maximum of 2 scenarios\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "splitting or partitioning" in e.message for e in errors))

    def test_validator_catches_missing_local_template(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = _setup_mock_repo(Path(tmpdir), omit_local_template=True)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "ticket-template-local.md" in e.message for e in errors))

    def test_validator_catches_missing_github_template(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = _setup_mock_repo(Path(tmpdir), omit_github_template=True)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "ticket-template-github.md" in e.message for e in errors))

    def test_validator_catches_local_template_missing_symbol(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_local = (
                "# Ticket\n"
                "**Seam:** src/auth/ (broad directories prohibited)\n"
                "**Verification:** -t foo (broad test suite prohibited)\n"
                "Max 2 scenarios\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), local_template=invalid_local)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "ticket-template-local.md Seam key must specify concrete file#symbol anchor" in e.message for e in errors))

    def test_validator_catches_local_template_missing_runner_flags(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_local = (
                "# Ticket\n"
                "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                "**Verification:** npm test (broad test suite prohibited)\n"
                "Max 2 scenarios\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), local_template=invalid_local)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "runner flags" in e.message for e in errors))

    def test_validator_catches_local_template_missing_scenario_ceiling(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_local = (
                "# Ticket\n"
                "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                "**Verification:** npm test -t foo (broad test suite prohibited)\n"
                "Unbounded scenarios\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), local_template=invalid_local)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "<= 2 scenarios ceiling" in e.message for e in errors))

    def test_validator_catches_github_template_missing_symbol(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_github = (
                "# Ticket\n"
                "**Seam:** src/auth/ (broad directories prohibited)\n"
                "**Verification:** -t foo (broad test suite prohibited)\n"
                "Max 2 scenarios\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), github_template=invalid_github)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "ticket-template-github.md Seam key must specify concrete file#symbol anchor" in e.message for e in errors))

    def test_validator_catches_github_template_missing_runner_flags(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_github = (
                "# Ticket\n"
                "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                "**Verification:** npm test (broad test suite prohibited)\n"
                "Max 2 scenarios\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), github_template=invalid_github)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "runner flags" in e.message for e in errors))

    def test_validator_catches_github_template_missing_scenario_ceiling(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_github = (
                "# Ticket\n"
                "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                "**Verification:** npm test -t foo (broad test suite prohibited)\n"
                "Unbounded scenarios\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), github_template=invalid_github)
            scanned, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "<= 2 scenarios ceiling" in e.message for e in errors))


if __name__ == "__main__":
    unittest.main()
