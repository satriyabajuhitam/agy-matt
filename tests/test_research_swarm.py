"""
tests/test_research_swarm.py

Behavior-level tests for the ResearchNoteValidator.
Tests exercise real on-disk fixtures via tempfile — no internal mocking.
"""
import os
import shutil
import sys
import tempfile
import textwrap
import unittest

# Ensure repo root is importable when run via `python3 -m unittest`
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.internal.verify_research import ResearchNoteValidator  # noqa: E402


# ---------------------------------------------------------------------------
# Shared fixture helpers
# ---------------------------------------------------------------------------

VALID_NOTE = textwrap.dedent("""\
    # My Research Note

    ## Executive Summary
    This note covers X. It is a short summary.

    ## Citation & Evidence Table

    | # | Source | URL | Tier | Notes |
    | --- | --- | --- | --- | --- |
    | 1 | Python Docs | https://docs.python.org/3/ | Tier 1 | Official docs |
    | 2 | RFC 9110 | https://www.rfc-editor.org/rfc/rfc9110 | Tier 1 | HTTP semantics |

    ## Invalidation & Antithesis Audit

    No invalidating evidence found. [GROUNDED]
""")

MALFORMED_CITATION_TABLE_NOTE = textwrap.dedent("""\
    # Bad Note

    ## Citation & Evidence Table

    not a table at all — just free text with no pipe delimiters

    ## Invalidation & Antithesis Audit

    Present. [GROUNDED]
""")

MISSING_SECTION_NOTE = textwrap.dedent("""\
    # Incomplete Note

    ## Citation & Evidence Table

    | # | Source | URL |
    | --- | --- | --- |
    | 1 | Python | https://docs.python.org/3/ |
""")


class TestResearchValidatorBase(unittest.TestCase):
    """Base validator acceptance-criteria tests (tagged test_validator_base_*)."""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.validator = ResearchNoteValidator()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _write_note(self, filename: str, content: str) -> str:
        path = os.path.join(self.tmp, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    # ------------------------------------------------------------------
    # [CLI-01] Valid note exits success
    # ------------------------------------------------------------------

    def test_validator_base_valid_note_exits_success(self) -> None:
        """CLI-01: A fully-compliant research note must produce valid=True."""
        path = self._write_note("valid.md", VALID_NOTE)
        result = self.validator.validate(path)

        self.assertTrue(
            result.valid,
            f"Expected valid=True but got errors: {result.errors}",
        )
        self.assertEqual(
            result.errors,
            [],
            f"Expected no errors but got: {result.errors}",
        )

    # ------------------------------------------------------------------
    # [ERR-CLI-03] Malformed citation table is rejected
    # ------------------------------------------------------------------

    def test_validator_base_malformed_citation_table_exits_error(self) -> None:
        """ERR-CLI-03: A note with no valid pipe-delimited table must be rejected."""
        path = self._write_note("malformed.md", MALFORMED_CITATION_TABLE_NOTE)
        result = self.validator.validate(path)

        self.assertFalse(
            result.valid,
            "Expected valid=False for malformed citation table",
        )
        error_codes = [e.code for e in result.errors]
        self.assertIn(
            "MALFORMED_CITATION_TABLE",
            error_codes,
            f"Expected MALFORMED_CITATION_TABLE in {error_codes}",
        )

    # ------------------------------------------------------------------
    # Missing required section → rejected
    # ------------------------------------------------------------------

    def test_validator_base_missing_invalidation_section_rejected(self) -> None:
        """Note missing Invalidation & Antithesis Audit must be rejected."""
        path = self._write_note("missing_section.md", MISSING_SECTION_NOTE)
        result = self.validator.validate(path)

        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MISSING_REQUIRED_HEADER", error_codes)

    # ------------------------------------------------------------------
    # At-least-one citation check
    # ------------------------------------------------------------------

    def test_validator_base_empty_citation_table_rejected(self) -> None:
        """A citation table with no data rows must be rejected."""
        note = textwrap.dedent("""\
            # Empty Table Note

            ## Citation & Evidence Table

            | # | Source | URL |
            | --- | --- | --- |

            ## Invalidation & Antithesis Audit

            [GROUNDED]
        """)
        path = self._write_note("empty_table.md", note)
        result = self.validator.validate(path)

        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("NO_CITATIONS", error_codes)


if __name__ == "__main__":
    unittest.main()
