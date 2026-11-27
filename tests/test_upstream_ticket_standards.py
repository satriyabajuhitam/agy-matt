"""
Unit and integration tests for Upstream Ticket Standards ([UP-01], [UP-02], [UP-03], [CLONE-01]),
Cohesive Slice Sizing ([SLICE-COH-01], [ERR-SLICE-COH-01]), and Template Contracts ([DAG-PARSE-03], [ERR-DAG-PARSE-02]).
"""

import subprocess
import sys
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
        "### Upstream Ticket Generation Standards ([UP-01], [UP-02], [UP-03], [CLONE-01])\n"
        "- Concrete Seams ([UP-01]): path/to/file.ts#symbol_or_handler (broad directories prohibited)\n"
        "- Targeted Verification ([UP-01]): targeted test commands required (broad repository test suites prohibited)\n"
        "- Cohesive Slice Sizing ([UP-02]): target 4–6 related Given/When/Then scenarios per single seam/domain slice fitting 1 clean session; split only across distinct seams, conflicting physical files, or context bounds\n"
        "- Completion Protocol ([UP-03]): ## Completion Protocol with `agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`\n"
        "- Prohibition on Legacy Ticket Cloning ([CLONE-01]): always use canonical templates\n"
    )
    default_template = (
        "# Ticket\n\n"
        "**Context:** spec.md#L1-L20\n"
        "**Seam:** <path/to/file.ts#symbol (broad directories prohibited)>\n"
        "**Verification:** <npm test -- tests/target.test.ts -t \"scenario\" --bail 1 (broad test suites prohibited)>\n"
        "**Guardrails:** TDD\n\n"
        "## Acceptance Criteria\n"
        "- [ ] **[SCENARIO-01]**: Given/When/Then 1\n"
        "- [ ] **[SCENARIO-02]**: Given/When/Then 2 (Cohesive Slice Sizing: target 4–6 related scenarios per single-seam slice)\n\n"
        "## Execution Notes\n"
        "- Sizing: Target 4–6 related scenarios per cohesive single-seam slice fitting one clean context window\n\n"
        "## Completion Protocol\n"
        "1. Resolve ticket on disk: `agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`\n"
    )

    if not omit_skill:
        (skill_dir / "SKILL.md").write_text(skill_content if skill_content is not None else default_skill, encoding="utf-8")
    if not omit_local_template:
        (resources_dir / "ticket-template-local.md").write_text(local_template if local_template is not None else default_template, encoding="utf-8")
    if not omit_github_template:
        (resources_dir / "ticket-template-github.md").write_text(github_template if github_template is not None else default_template, encoding="utf-8")

    return root


class TestUpstreamTicketStandards(unittest.TestCase):
    """Verifies Upstream Ticket Generation Standards & Cohesive Slice Sizing ([UP-01], [UP-02], [UP-03], [SLICE-COH-01], [DAG-PARSE-03])."""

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

    def test_to_tickets_skill_cohesive_slice_sizing_up02(self) -> None:
        """[SLICE-COH-01] [UP-02] skills/to-tickets/SKILL.md enforces Cohesive Slice Sizing (4-6 scenarios per single seam) and canonical agy-matt resolve."""
        content = self.to_tickets_skill.read_text(encoding="utf-8")
        self.assertIn("[UP-02]", content, "skills/to-tickets/SKILL.md must reference scenario [UP-02]")
        self.assertIn("[UP-03]", content, "skills/to-tickets/SKILL.md must reference scenario [UP-03]")
        self.assertIn("[CLONE-01]", content, "skills/to-tickets/SKILL.md must reference scenario [CLONE-01]")
        self.assertIn("cohesive slice sizing", content.lower(), "skills/to-tickets/SKILL.md must codify Cohesive Slice Sizing")
        self.assertTrue(
            "4–6" in content or "4-6" in content,
            "skills/to-tickets/SKILL.md must target 4–6 related Given/When/Then scenarios per single seam slice",
        )
        self.assertTrue(
            "distinct seam" in content.lower() or "split" in content.lower(),
            "skills/to-tickets/SKILL.md must specify splitting only across distinct seams, conflicting files, or context bounds",
        )
        self.assertIn("agy-matt resolve", content, "skills/to-tickets/SKILL.md must specify canonical agy-matt resolve in Completion Protocol")
        self.assertNotIn("maximum of 2", content.lower(), "skills/to-tickets/SKILL.md must not contain legacy 'maximum of 2' micro-slicing")
        self.assertNotIn("<= 2 scenarios", content.lower(), "skills/to-tickets/SKILL.md must not contain legacy '<= 2 scenarios' cap")
        self.assertNotIn("at most 2 given/when/then", content.lower(), "skills/to-tickets/SKILL.md must not contain legacy 'at most 2 Given/When/Then' cap")
        self.assertNotIn('[ -f "./scripts/resolve-ticket.sh" ] &&', content, "skills/to-tickets/SKILL.md must retire legacy resolve-ticket.sh shell fallback chain")

    def test_ticket_template_local_execution_contracts(self):
        """[DAG-PARSE-03] [SLICE-COH-01] ticket-template-local.md enforces concrete seam, targeted test, Cohesive Slice Sizing (4-6), and canonical agy-matt resolve."""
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
            "4–6" in content or "4-6" in content,
            "ticket-template-local.md must specify Cohesive Slice Sizing (4–6 scenarios)",
        )
        self.assertIn("## Completion Protocol", content)
        self.assertIn("agy-matt resolve", content, "ticket-template-local.md must specify canonical agy-matt resolve")
        self.assertNotIn('[ -f "./scripts/resolve-ticket.sh" ] &&', content, "ticket-template-local.md must not use legacy resolve-ticket.sh fallback chain")
        self.assertNotIn("max 2 scenarios", content.lower())
        self.assertNotIn("<= 2 scenarios", content.lower())

    def test_ticket_template_github_execution_contracts(self):
        """[DAG-PARSE-03] [SLICE-COH-01] ticket-template-github.md enforces concrete seam, targeted test, Cohesive Slice Sizing (4-6), and canonical agy-matt resolve."""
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
            "4–6" in content or "4-6" in content,
            "ticket-template-github.md must specify Cohesive Slice Sizing (4–6 scenarios)",
        )
        self.assertIn("## Completion Protocol", content)
        self.assertIn("agy-matt resolve", content, "ticket-template-github.md must specify canonical agy-matt resolve")
        self.assertNotIn('[ -f "./scripts/resolve-ticket.sh" ] &&', content, "ticket-template-github.md must not use legacy resolve-ticket.sh fallback chain")
        self.assertNotIn("max 2 scenarios", content.lower())
        self.assertNotIn("<= 2 scenarios", content.lower())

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
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "Missing required skill" in e.message for e in errors))

    def test_validator_catches_missing_up01_tag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n"
                "path/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] Cohesive Slice Sizing 4–6 scenarios, split\n"
                "[UP-03] ## Completion Protocol agy-matt resolve [CLONE-01]\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "[UP-01]" in e.message for e in errors))

    def test_validator_catches_missing_concrete_seam_rule(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] Cohesive Slice Sizing 4–6 scenarios, split\n"
                "[UP-03] ## Completion Protocol agy-matt resolve [CLONE-01]\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "path/to/file.ts#symbol_or_handler" in e.message for e in errors))

    def test_validator_catches_missing_seam_broad_directory_prohibition(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] Cohesive Slice Sizing 4–6 scenarios, split\n"
                "[UP-03] ## Completion Protocol agy-matt resolve [CLONE-01]\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "broad directories" in e.message for e in errors))

    def test_validator_catches_missing_targeted_test_rule(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "broad repository test prohibited\n"
                "[UP-02] Cohesive Slice Sizing 4–6 scenarios, split\n"
                "[UP-03] ## Completion Protocol agy-matt resolve [CLONE-01]\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "targeted test commands" in e.message for e in errors))

    def test_validator_catches_missing_broad_test_prohibition(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\n"
                "[UP-02] Cohesive Slice Sizing 4–6 scenarios, split\n"
                "[UP-03] ## Completion Protocol agy-matt resolve [CLONE-01]\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "broad repository test suites" in e.message for e in errors))

    def test_validator_catches_missing_up02_tag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "Cohesive Slice Sizing 4–6 scenarios, split\n"
                "[UP-03] ## Completion Protocol agy-matt resolve [CLONE-01]\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "[UP-02]" in e.message for e in errors))

    def test_validator_catches_missing_cohesive_sizing_rule(self) -> None:
        """[ERR-SLICE-COH-01] Rejects skill omitting Cohesive Slice Sizing (4-6 scenarios)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] unbound scenarios, split\n"
                "[UP-03] ## Completion Protocol agy-matt resolve [CLONE-01]\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "4–6" in e.message for e in errors))

    def test_validator_catches_legacy_max_2_regression_in_skill(self) -> None:
        """[ERR-SLICE-COH-01] Rejects regression to rigid 'maximum of 2' or '<= 2 scenarios' ceiling in skills/to-tickets/SKILL.md."""
        for bad_phrase in ("maximum of 2 scenarios", "<= 2 scenarios"):
            with self.subTest(bad_phrase=bad_phrase):
                with tempfile.TemporaryDirectory() as tmpdir:
                    regressed_skill = (
                        "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                        "targeted test\nbroad repository test prohibited\n"
                        f"[UP-02] Cohesive Slice Sizing 4–6 scenarios, split ({bad_phrase})\n"
                        "[UP-03] ## Completion Protocol agy-matt resolve [CLONE-01]\n"
                    )
                    tmppath = _setup_mock_repo(Path(tmpdir), skill_content=regressed_skill)
                    _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
                    self.assertTrue(
                        any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" for e in errors),
                        f"Expected UPSTREAM_TICKET_STANDARDS_VIOLATION for '{bad_phrase}', got: {errors}",
                    )

    def test_validator_catches_legacy_resolve_ticket_chain_in_skill(self) -> None:
        """[ERR-SLICE-COH-01] Rejects legacy resolve-ticket.sh shell fallback chain regression in skills/to-tickets/SKILL.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            regressed_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] Cohesive Slice Sizing 4–6 scenarios, split\n"
                '[UP-03] ## Completion Protocol [ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh 01 sha [CLONE-01]\n'
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=regressed_skill)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" for e in errors))

    def test_validator_catches_missing_slicing_split_mandate(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            invalid_skill = (
                "# to-tickets\n[UP-01]\npath/to/file.ts#symbol_or_handler\nbroad directories prohibited\n"
                "targeted test\nbroad repository test prohibited\n"
                "[UP-02] Cohesive Slice Sizing 4–6 scenarios\n"
                "[UP-03] ## Completion Protocol agy-matt resolve [CLONE-01]\n"
            )
            tmppath = _setup_mock_repo(Path(tmpdir), skill_content=invalid_skill)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "splitting" in e.message.lower() for e in errors))

    def test_validator_catches_missing_local_template(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = _setup_mock_repo(Path(tmpdir), omit_local_template=True)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "ticket-template-local.md" in e.message for e in errors))

    def test_validator_catches_missing_github_template(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = _setup_mock_repo(Path(tmpdir), omit_github_template=True)
            _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" and "ticket-template-github.md" in e.message for e in errors))

    def test_validator_catches_template_defect_variations(self):
        """[ERR-SLICE-COH-01] [ERR-DAG-PARSE-02] Rejects missing #symbol, missing -t/-k, missing 4-6 sizing, missing Completion Protocol/agy-matt resolve, or legacy <= 2 / resolve-ticket.sh regressions."""
        defect_cases = [
            (
                "missing_symbol",
                (
                    "# Ticket\n"
                    "**Seam:** src/auth/ (broad directories prohibited)\n"
                    "**Verification:** -t foo (broad test suite prohibited)\n"
                    "Cohesive Slice Sizing: 4–6 scenarios\n"
                    "## Completion Protocol\n`agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`\n"
                ),
                "Seam key must specify concrete file#symbol anchor",
            ),
            (
                "missing_runner_flags",
                (
                    "# Ticket\n"
                    "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                    "**Verification:** npm test (broad test suite prohibited)\n"
                    "Cohesive Slice Sizing: 4–6 scenarios\n"
                    "## Completion Protocol\n`agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`\n"
                ),
                "runner flags",
            ),
            (
                "missing_cohesive_sizing",
                (
                    "# Ticket\n"
                    "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                    "**Verification:** npm test -t foo (broad test suite prohibited)\n"
                    "Unbounded scenarios\n"
                    "## Completion Protocol\n`agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`\n"
                ),
                "4–6",
            ),
            (
                "missing_completion_protocol",
                (
                    "# Ticket\n"
                    "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                    "**Verification:** npm test -t foo (broad test suite prohibited)\n"
                    "Cohesive Slice Sizing: 4–6 scenarios\n"
                ),
                "Completion Protocol",
            ),
            (
                "missing_agy_matt_resolve",
                (
                    "# Ticket\n"
                    "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                    "**Verification:** npm test -t foo (broad test suite prohibited)\n"
                    "Cohesive Slice Sizing: 4–6 scenarios\n"
                    "## Completion Protocol\nDone\n"
                ),
                "agy-matt resolve",
            ),
            (
                "legacy_max_2_scenarios",
                (
                    "# Ticket\n"
                    "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                    "**Verification:** npm test -t foo (broad test suite prohibited)\n"
                    "Max 2 scenarios per ticket (4–6 scenarios)\n"
                    "## Completion Protocol\n`agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`\n"
                ),
                "legacy",
            ),
            (
                "legacy_strictly_le_2_scenarios",
                (
                    "# Ticket\n"
                    "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                    "**Verification:** npm test -t foo (broad test suite prohibited)\n"
                    "Sizing: strictly <= 2 scenarios (4–6 scenarios)\n"
                    "## Completion Protocol\n`agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`\n"
                ),
                "legacy",
            ),
            (
                "legacy_resolve_ticket_sh_chain",
                (
                    "# Ticket\n"
                    "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                    "**Verification:** npm test -t foo (broad test suite prohibited)\n"
                    "Cohesive Slice Sizing: 4–6 scenarios\n"
                    "## Completion Protocol\n"
                    '`[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh <ticket-id> <commit-sha>`\n'
                ),
                "resolve-ticket.sh",
            ),
        ]
        for template_kind in ("local", "github"):
            for defect_name, content, expected_msg in defect_cases:
                with self.subTest(template_kind=template_kind, defect=defect_name):
                    with tempfile.TemporaryDirectory() as tmpdir:
                        kwargs = {f"{template_kind}_template": content}
                        tmppath = _setup_mock_repo(Path(tmpdir), **kwargs)
                        _, errors = self.validator.validate_upstream_ticket_standards(tmppath)
                        template_file = f"ticket-template-{template_kind}.md"
                        self.assertTrue(
                            any(
                                e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION"
                                and template_file in e.message
                                and expected_msg.lower() in e.message.lower()
                                for e in errors
                            ),
                            f"Expected error matching '{expected_msg}' for {template_file}, got: {[e.message for e in errors]}",
                        )

    def test_verify_integrity_cli_exits_1_on_slice_regression(self) -> None:
        """[ERR-SLICE-COH-01] [ERR-DAG-PARSE-02] verify_integrity.py exits 1 with UPSTREAM_TICKET_STANDARDS_VIOLATION on template regression."""
        with tempfile.TemporaryDirectory() as tmpdir:
            regressed_local = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** spec.md#L1-L20\n"
                "**Seam:** path/to/file.ts#symbol (broad directories prohibited)\n"
                "**Must Not Touch:** None\n"
                "**Verification:** npm test -t foo (broad test suite prohibited)\n"
                "**Guardrails:** TDD\n"
                "Max 2 scenarios per ticket\n"
                "## Completion Protocol\n"
                '`[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh 01 sha`\n'
            )
            tmppath = _setup_mock_repo(Path(tmpdir), local_template=regressed_local)
            proc = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"), "--root", str(tmppath)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            combined = proc.stdout + proc.stderr
            self.assertIn("UPSTREAM_TICKET_STANDARDS_VIOLATION", combined)
            self.assertIn("ticket-template-local.md", combined)


if __name__ == "__main__":
    unittest.main()
