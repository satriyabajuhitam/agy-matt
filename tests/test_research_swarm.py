"""
tests/test_research_swarm.py

Behavior-level tests for the ResearchNoteValidator and unified agy-matt research CLI.
Tests exercise real on-disk fixtures via tempfile — no internal mocking.
"""
import json
import os
import shutil
import sys
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.internal.verify_research import (
    ResearchNoteValidator,
    validate_direct_note,
    validate_note,
    validate_stage1_buffer,
)  # noqa: E402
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


class TestSchemaValidation(unittest.TestCase):
    """
    BDD scenarios for the full Bounded Citation Note schema validator.

    Covers:
      [NOTE-01] Complete schema structure — all mandatory sections present and non-empty.
      [ERR-NOTE-02] Rejection of malformed frontmatter and missing citation table columns.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.validator = ResearchNoteValidator()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def _write_note(self, filename: str, content: str) -> str:
        path = os.path.join(self.tmp, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    # ------------------------------------------------------------------
    # [NOTE-01] Complete schema passes validation
    # ------------------------------------------------------------------

    def test_schema_validation_complete_note_passes(self) -> None:
        """[NOTE-01]: A fully-compliant Bounded Citation Note schema must pass."""
        note = textwrap.dedent("""\
            # Research Note: Python asyncio Event Loop Internals

            **Date:** 2026-11-06
            **Target Framework:** Python 3.12 asyncio
            **Status:** Verified

            ## Executive Summary
            Python asyncio uses a single-threaded event loop. Tasks are cooperative and yield control via await. This is distinct from OS-level threading.

            ## Technical Findings & Verified Behavior

            The event loop schedules coroutines using a ready queue.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | asyncio uses single-threaded loop | Python Docs | https://docs.python.org/3/library/asyncio-eventloop.html | Tier 1 |

            ## Invalidation & Antithesis Audit

            No invalidating evidence found. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None identified.

            ## Recommended Next Step

            Proceed with `/to-spec` to encode findings.
        """)
        path = self._write_note("complete_schema.md", note)
        result = self.validator.validate_schema(path)

        self.assertTrue(
            result.valid,
            f"Expected valid=True for complete schema note, got errors: {result.errors}",
        )
        self.assertEqual(result.errors, [])

    def test_schema_validation_executive_summary_capped_at_3_sentences(self) -> None:
        """[NOTE-01]: Executive Summary exceeding 3 sentences must be rejected."""
        note = textwrap.dedent("""\
            # Research Note: Too Long Summary

            **Date:** 2026-11-06
            **Target Framework:** Python 3.12
            **Status:** Verified

            ## Executive Summary
            First sentence here. Second sentence here. Third sentence here. Fourth sentence here — this exceeds the cap.

            ## Technical Findings & Verified Behavior

            Some findings.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Fact | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Use /to-spec.
        """)
        path = self._write_note("long_summary.md", note)
        result = self.validator.validate_schema(path)

        self.assertFalse(result.valid, "Expected valid=False when Executive Summary > 3 sentences")
        error_codes = [e.code for e in result.errors]
        self.assertIn("EXECUTIVE_SUMMARY_TOO_LONG", error_codes)

    def test_schema_validation_missing_top_level_research_note_header(self) -> None:
        """[NOTE-01]: Missing '# Research Note: <Topic>' top-level header must be rejected."""
        note = textwrap.dedent("""\
            # Wrong Title Format

            **Date:** 2026-11-06
            **Target Framework:** Python 3.12
            **Status:** Verified

            ## Executive Summary
            One sentence only.

            ## Technical Findings & Verified Behavior

            Stuff.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Fact | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Use /to-spec.
        """)
        path = self._write_note("bad_header.md", note)
        result = self.validator.validate_schema(path)

        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MISSING_RESEARCH_NOTE_HEADER", error_codes)

    def test_schema_validation_all_mandatory_sections_required(self) -> None:
        """[NOTE-01]: Each mandatory section must be present; missing any causes rejection."""
        # Missing ## Caveats, Constraints & Breaking Changes and ## Recommended Next Step
        note = textwrap.dedent("""\
            # Research Note: Incomplete Sections

            **Date:** 2026-11-06
            **Target Framework:** Python 3.12
            **Status:** Verified

            ## Executive Summary
            One sentence only.

            ## Technical Findings & Verified Behavior

            Stuff.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Fact | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]
        """)
        path = self._write_note("incomplete_sections.md", note)
        result = self.validator.validate_schema(path)

        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MISSING_REQUIRED_HEADER", error_codes)

    # ------------------------------------------------------------------
    # [ERR-NOTE-02] Malformed frontmatter and missing citation columns
    # ------------------------------------------------------------------

    def test_schema_validation_missing_citation_table_columns_rejected(self) -> None:
        """[ERR-NOTE-02]: Citation table omitting mandatory columns must produce SCHEMA_VIOLATION_MISSING_COLUMNS."""
        note = textwrap.dedent("""\
            # Research Note: Missing Columns

            **Date:** 2026-11-06
            **Target Framework:** Python 3.12
            **Status:** Verified

            ## Executive Summary
            One sentence only.

            ## Technical Findings & Verified Behavior

            Findings.

            ## Citation & Evidence Table

            | # | Source | URL |
            | --- | --- | --- |
            | 1 | Python Docs | https://docs.python.org/3/ |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Use /to-spec.
        """)
        path = self._write_note("missing_columns.md", note)
        result = self.validator.validate_schema(path)

        self.assertFalse(result.valid, "Expected valid=False for missing mandatory columns")
        error_codes = [e.code for e in result.errors]
        self.assertIn(
            "SCHEMA_VIOLATION_MISSING_COLUMNS",
            error_codes,
            f"Expected SCHEMA_VIOLATION_MISSING_COLUMNS in {error_codes}",
        )

    def test_schema_validation_invalid_frontmatter_rejected(self) -> None:
        """[ERR-NOTE-02]: Note with unparseable/missing frontmatter metadata must produce INVALID_FRONTMATTER."""
        note = textwrap.dedent("""\
            # Research Note: No Frontmatter

            ## Executive Summary
            One sentence only.

            ## Technical Findings & Verified Behavior

            Findings.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Fact | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Use /to-spec.
        """)
        path = self._write_note("no_frontmatter.md", note)
        result = self.validator.validate_schema(path)

        self.assertFalse(result.valid, "Expected valid=False for missing frontmatter metadata")
        error_codes = [e.code for e in result.errors]
        self.assertIn(
            "INVALID_FRONTMATTER",
            error_codes,
            f"Expected INVALID_FRONTMATTER in {error_codes}",
        )
        fm_errors = [e for e in result.errors if e.code == "INVALID_FRONTMATTER"]
        self.assertTrue(len(fm_errors) >= 1)

    def test_schema_validation_empty_required_section_rejected(self) -> None:
        """[NOTE-01]: Required section present but empty must be rejected with line number."""
        note = textwrap.dedent("""\
            # Research Note: Empty Findings Section

            **Date:** 2026-11-06
            **Target Framework:** Python 3.12
            **Status:** Verified

            ## Executive Summary
            One sentence only.

            ## Technical Findings & Verified Behavior

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Fact | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Use /to-spec.
        """)
        path = self._write_note("empty_findings.md", note)
        result = self.validator.validate_schema(path)

        self.assertFalse(result.valid, "Expected valid=False when required section is empty")
        error_codes = [e.code for e in result.errors]
        self.assertIn("EMPTY_REQUIRED_SECTION", error_codes)
        matching_errors = [e for e in result.errors if e.code == "EMPTY_REQUIRED_SECTION"]
        self.assertTrue(len(matching_errors) >= 1)
        self.assertIsNotNone(matching_errors[0].line_number)

    def test_schema_validation_missing_claim_column_rejected(self) -> None:
        """[ERR-NOTE-02]: Citation table omitting mandatory Claim column must produce SCHEMA_VIOLATION_MISSING_COLUMNS."""
        note = textwrap.dedent("""\
            # Research Note: Missing Claim Column

            **Date:** 2026-11-06
            **Target Framework:** Python 3.12
            **Status:** Verified

            ## Executive Summary
            One sentence only.

            ## Technical Findings & Verified Behavior

            Findings details here.

            ## Citation & Evidence Table

            | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- |
            | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Use /to-spec.
        """)
        path = self._write_note("missing_claim.md", note)
        result = self.validator.validate_schema(path)

        self.assertFalse(result.valid, "Expected valid=False when Claim column is missing")
        error_codes = [e.code for e in result.errors]
        self.assertIn(
            "SCHEMA_VIOLATION_MISSING_COLUMNS",
            error_codes,
            f"Expected SCHEMA_VIOLATION_MISSING_COLUMNS in {error_codes}",
        )
        col_errors = [e for e in result.errors if e.code == "SCHEMA_VIOLATION_MISSING_COLUMNS"]
        self.assertTrue(len(col_errors) >= 1)
        self.assertIsNotNone(col_errors[0].line_number)

    def test_schema_validation_invalid_frontmatter_empty_value_rejected(self) -> None:
        """[ERR-NOTE-02]: Frontmatter with empty key value must produce INVALID_FRONTMATTER with line number."""
        note = textwrap.dedent("""\
            # Research Note: Empty Date Value

            **Date:**
            **Target Framework:** Python 3.12
            **Status:** Verified

            ## Executive Summary
            One sentence only.

            ## Technical Findings & Verified Behavior

            Findings details here.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Fact | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Use /to-spec.
        """)
        path = self._write_note("empty_date.md", note)
        result = self.validator.validate_schema(path)

        self.assertFalse(result.valid, "Expected valid=False when frontmatter key has empty value")
        error_codes = [e.code for e in result.errors]
        self.assertIn(
            "INVALID_FRONTMATTER",
            error_codes,
            f"Expected INVALID_FRONTMATTER in {error_codes}",
        )
        fm_errors = [e for e in result.errors if e.code == "INVALID_FRONTMATTER"]
        self.assertTrue(len(fm_errors) >= 1)

    def test_schema_validation_no_tier1_or_tier2_citations_rejected(self) -> None:
        """[NOTE-01]: Citation table with only Tier 3 citations must be rejected."""
        note = textwrap.dedent("""\
            # Research Note: Only Tier 3 Sources

            **Date:** 2026-11-06
            **Target Framework:** Python 3.12
            **Status:** Verified

            ## Executive Summary
            One sentence only.

            ## Technical Findings & Verified Behavior

            Findings details here.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Rumor | Random Blog | https://randomblogfarm.io/tips | Tier 3 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Use /to-spec.
        """)
        path = self._write_note("tier3_only.md", note)
        result = self.validator.validate_schema(path)

        self.assertFalse(result.valid, "Expected valid=False when citation table lacks Tier 1/2 sources")
        error_codes = [e.code for e in result.errors]
        self.assertIn("NO_TIER1_OR_TIER2_CITATIONS", error_codes)

    def test_schema_validation_citation_table_empty_rejected(self) -> None:
        """[NOTE-01]: Citation table with no data rows must be rejected by schema validator."""
        note = textwrap.dedent("""\
            # Research Note: Empty Table

            **Date:** 2026-11-06
            **Target Framework:** Python 3.12
            **Status:** Verified

            ## Executive Summary
            One sentence only.

            ## Technical Findings & Verified Behavior

            Findings details here.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Use /to-spec.
        """)
        path = self._write_note("empty_table_schema.md", note)
        result = self.validator.validate_schema(path)

        self.assertFalse(result.valid, "Expected valid=False when citation table has no data rows")
        error_codes = [e.code for e in result.errors]
        self.assertIn("NO_CITATIONS", error_codes)




class TestSnippetValidation(unittest.TestCase):
    """
    Acceptance tests for Code Snippet Compilation & Sanity Gate Validator (Ticket 03).

    Scenarios:
      - [SNIP-01]: Syntax verification and typing validation for supported polyglot snippets
      - [SNIP-02]: Explicit mandatory tagging for unverified and theoretical snippets
      - [EDGE-SNIP-01]: Multi-language polyglot snippet blocks in single research note
      - [ERR-SNIP-02]: Rejection of malformed code fences and unparseable syntax blocks
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.validator = ResearchNoteValidator()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def _write_note(self, filename: str, content: str) -> str:
        path = os.path.join(self.tmp, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def test_snippet_validation_valid_python_and_tagged_theoretical(self) -> None:
        """
        [SNIP-01] & [SNIP-02]: Valid Python syntax and tagged theoretical snippet pass validation.
        """
        note = textwrap.dedent('''\
            # Research Note: Polyglot Snippet Testing

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Verified

            ## Executive Summary
            Executive summary of snippets.

            ## Technical Findings & Verified Behavior

            Python snippet verified by Tier 1 standard:
            ```python
            import os

            def get_path(name: str) -> str:
                return os.path.join("/tmp", name)
            ```

            Theoretical upcoming draft syntax:
            [THEORETICAL]
            ```python
            # Theoretical draft feature syntax
            def draft_feature() -> None:
                pass
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python os.path | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Proceed to implement.
        ''')
        path = self._write_note("valid_snippets.md", note)
        result = self.validator.validate_snippets(path)
        self.assertTrue(result.valid, f"Expected valid=True but got errors: {result.errors}")
        self.assertEqual(len(result.errors), 0)

    def test_snippet_validation_unverified_snippet_missing_tag_rejected(self) -> None:
        """
        [SNIP-02]: Code snippet that cannot be verified and lacks [UNVERIFIED_SNIPPET]
        or [THEORETICAL] prefix tag must be rejected with UNTAGGED_UNVERIFIED_SNIPPET.
        """
        note = textwrap.dedent('''\
            # Research Note: Untagged Snippet

            **Date:** 2026-11-06
            **Target Framework:** Custom Lib
            **Status:** Draft

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            Here is an example using an unverified third party library without citations:
            ```python
            import hypothetical_future_lib

            client = hypothetical_future_lib.connect()
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Basic claim | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next steps.
        ''')
        path = self._write_note("untagged_snippet.md", note)
        result = self.validator.validate_snippets(path)
        self.assertFalse(result.valid, "Expected valid=False when unverified snippet lacks mandatory tag")
        error_codes = [e.code for e in result.errors]
        self.assertIn("UNTAGGED_UNVERIFIED_SNIPPET", error_codes)

    def test_snippet_validation_syntax_error_in_code_block_rejected(self) -> None:
        """
        [SNIP-01] & [ERR-SNIP-01]: Snippet with invalid syntax must be rejected with SNIPPET_SYNTAX_ERROR.
        """
        note = textwrap.dedent('''\
            # Research Note: Syntax Error

            **Date:** 2026-11-06
            **Target Framework:** Python
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            Broken python snippet:
            ```python
            def invalid_syntax(
                # Missing closing parenthesis and colon
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        path = self._write_note("syntax_error.md", note)
        result = self.validator.validate_snippets(path)
        self.assertFalse(result.valid, "Expected valid=False when snippet has syntax error")
        error_codes = [e.code for e in result.errors]
        self.assertIn("SNIPPET_SYNTAX_ERROR", error_codes)

    def test_snippet_validation_polyglot_languages_balanced_delimiters(self) -> None:
        """
        [EDGE-SNIP-01] & [SNIP-01]: Supported polyglot languages (typescript, javascript, go, rust)
        are checked for bracket/token balance.
        """
        note = textwrap.dedent('''\
            # Research Note: Polyglot Support

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            Valid TS snippet:
            [UNVERIFIED_SNIPPET]
            ```typescript
            interface Config {
                port: number;
                host: string;
            }
            ```

            Valid Go snippet:
            [UNVERIFIED_SNIPPET]
            ```go
            package main

            func Add(a, b int) int {
                return a + b
            }
            ```

            Valid Rust snippet:
            [UNVERIFIED_SNIPPET]
            ```rust
            fn calculate_sum(val: u32) -> u32 {
                val + 10
            }
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Basic claim | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        path = self._write_note("polyglot.md", note)
        result = self.validator.validate_snippets(path)
        self.assertTrue(result.valid, f"Expected valid=True but got: {result.errors}")

    def test_snippet_validation_polyglot_unbalanced_brackets_rejected(self) -> None:
        """
        [EDGE-SNIP-01] & [SNIP-01]: Polyglot snippet with unbalanced brackets must be rejected.
        """
        note = textwrap.dedent('''\
            # Research Note: Unbalanced TS

            **Date:** 2026-11-06
            **Target Framework:** TypeScript
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            [THEORETICAL]
            ```typescript
            function test() {
                if (true) {
                    console.log("unclosed");
            }
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | TS claim | TypeScript Docs | https://www.typescriptlang.org/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        path = self._write_note("unbalanced_ts.md", note)
        result = self.validator.validate_snippets(path)
        self.assertFalse(result.valid, "Expected valid=False for unbalanced TS brackets")
        error_codes = [e.code for e in result.errors]
        self.assertIn("SNIPPET_SYNTAX_ERROR", error_codes)

    def test_snippet_validation_unclosed_code_fence_rejected(self) -> None:
        """
        [ERR-SNIP-02]: Unclosed code fence must produce MALFORMED_CODE_FENCE error.
        """
        note = textwrap.dedent('''\
            # Research Note: Unclosed Fence

            **Date:** 2026-11-06
            **Target Framework:** Python
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python
            import sys
            # missing closing fence

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        path = self._write_note("unclosed_fence.md", note)
        result = self.validator.validate_snippets(path)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MALFORMED_CODE_FENCE", error_codes)



class TestCliJsonAndIntegrity(unittest.TestCase):
    """
    Acceptance tests for Validator CLI JSON and Integrity Integration (Ticket 09).

    Scenarios:
      - [CLI-01]: CLI verification of compliant research note exiting with code 0.
      - [CLI-02]: Integration of research note verification into plugin integrity suite.
      - [ERR-CLI-01]: CLI detection and diagnostic error reporting for missing sections.
      - [ERR-CLI-02]: CLI rejection of unverified untagged code snippets with --strict.
      - [ERR-CLI-03]: CLI rejection on malformed citation table markdown.
      - [EDGE-CLI-01]: Idempotent CLI re-validation with structured JSON output flag.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.cli_cmd = [sys.executable, os.path.join(self.repo_root, "scripts", "agy-matt"), "research"]
        self.internal_script = os.path.join(self.repo_root, "scripts", "internal", "verify_research.py")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def _write_file(self, filename: str, content: str) -> str:
        path = os.path.join(self.tmp, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def _create_valid_note(self) -> str:
        return textwrap.dedent("""\
            # Research Note: Memory Management in Go and Python

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Verified

            ## Executive Summary
            Memory models differ between GC and manual systems. Go uses an escape analysis compiler. Python relies on reference counting and cyclic GC.

            ## Technical Findings & Verified Behavior

            Verified Python memory inspect snippet:
            ```python
            import sys
            size = sys.getsizeof(42)
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python sys.getsizeof | Python Docs | https://docs.python.org/3/library/sys.html | Tier 1 |

            ## Invalidation & Antithesis Audit

            No invalidating evidence discovered. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            Standard interpreter limits apply.

            ## Recommended Next Step

            Proceed to spec synthesis.
        """)

    def _create_invalid_note_missing_section(self) -> str:
        return textwrap.dedent("""\
            # Research Note: Incomplete

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Draft

            ## Executive Summary
            Incomplete note without audit section.

            ## Technical Findings & Verified Behavior
            Findings.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python Docs | Python Docs | https://docs.python.org/3/ | Tier 1 |
        """)

    def test_cli_json_and_integrity_valid_note_json_output(self) -> None:
        """
        [EDGE-CLI-01] & [CLI-01]: CLI outputs valid structured JSON on stdout and exits 0.
        """
        note_path = self._write_file("valid_note.md", self._create_valid_note())
        proc = subprocess.run(
            [*self.cli_cmd, "--validate", note_path, "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Expected exit code 0 for valid note, got {proc.returncode}. stderr: {proc.stderr}, stdout: {proc.stdout}",
        )
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            self.fail(f"CLI stdout was not valid JSON: {exc}\nstdout:\n{proc.stdout}")

        for required_key in ("valid", "errors", "warnings", "citation_count", "tier_breakdown"):
            self.assertIn(required_key, data, f"Missing required key '{required_key}' in JSON output")

        self.assertTrue(data["valid"])
        self.assertEqual(data["errors"], [])
        self.assertEqual(data["citation_count"], 1)
        self.assertTrue(
            data["tier_breakdown"].get("tier_1") == 1 or data["tier_breakdown"].get("Tier 1") == 1,
            f"Expected 1 Tier 1 citation, got: {data['tier_breakdown']}",
        )

    def test_cli_json_and_integrity_invalid_note_json_output(self) -> None:
        """
        [EDGE-CLI-01] & [ERR-CLI-01]: CLI outputs structured JSON on stdout with errors and exits 1.
        """
        note_path = self._write_file("invalid_note.md", self._create_invalid_note_missing_section())
        proc = subprocess.run(
            [*self.cli_cmd, "--validate", note_path, "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.returncode,
            1,
            f"Expected exit code 1 for invalid note, got {proc.returncode}. stdout: {proc.stdout}",
        )
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            self.fail(f"CLI stdout was not valid JSON: {exc}\nstdout:\n{proc.stdout}")

        self.assertFalse(data["valid"])
        self.assertGreater(len(data["errors"]), 0)

    def test_cli_json_and_integrity_self_test_mode(self) -> None:
        """
        [CLI-02]: scripts/internal/verify_research.py in --self-test mode exits 0 with confirmation.
        """
        proc = subprocess.run(
            [sys.executable, self.internal_script, "--self-test"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Expected self-test to exit 0, got {proc.returncode}. stderr: {proc.stderr}\nstdout: {proc.stdout}",
        )
        self.assertIn("self-test", proc.stdout.lower())

    def test_cli_json_and_integrity_strict_flag(self) -> None:
        """
        [ERR-CLI-02]: CLI with --strict rejects untagged unverified code snippets with exit code 1.
        """
        note_content = textwrap.dedent("""\
            # Research Note: Untagged Snippet Test

            **Date:** 2026-11-06
            **Target Framework:** Python
            **Status:** Draft

            ## Executive Summary
            Note with untagged unverified snippet.

            ## Technical Findings & Verified Behavior

            ```python
            import hypothetical_package
            hypothetical_package.execute()
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Base claim | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            None.
        """)
        note_path = self._write_file("strict_untagged.md", note_content)
        proc = subprocess.run(
            [*self.cli_cmd, "--validate", note_path, "--strict"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("UNTAGGED_UNVERIFIED_SNIPPET", proc.stderr + proc.stdout)

    def test_cli_json_and_integrity_seam_method(self) -> None:
        """
        Verify validate_note seam on ResearchNoteValidator and in verify_research module.
        """
        from scripts.internal.verify_research import ResearchNoteValidator, validate_note
        validator = ResearchNoteValidator()
        self.assertTrue(hasattr(validator, "validate_note"))
        self.assertTrue(callable(validate_note))

        valid_note = self._write_file("seam_valid.md", self._create_valid_note())
        result = validator.validate_note(valid_note)
        self.assertTrue(result.valid, f"Expected valid note to pass validate_note: {result.errors}")

        invalid_note = self._write_file("seam_invalid.md", self._create_invalid_note_missing_section())
        result = validator.validate_note(invalid_note)
        self.assertFalse(result.valid, "Expected invalid note to fail validate_note")


class TestSwarmOrchestration(unittest.TestCase):
    """
    [SWARM-01] / [SWARM-02] acceptance tests for the Two-Stage Ephemeral Boost Swarm.

    These tests inspect the authoritative skill and agent markdown documents to
    confirm that the two-stage orchestration lifecycle and Three-Tag Handoff Contract
    are formally defined at their canonical seams.
    """

    REPO_ROOT = os.path.join(os.path.dirname(__file__), "..")
    SKILL_PATH = os.path.join(REPO_ROOT, "skills", "research", "SKILL.md")
    AGENT_PATH = os.path.join(REPO_ROOT, "agents", "primary-researcher.md")

    def _read(self, path: str) -> str:
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    # ------------------------------------------------------------------
    # [SWARM-01] Stage 1 output path definition
    # ------------------------------------------------------------------

    def test_swarm_orchestration_stage1_output_path(self) -> None:
        """
        [SWARM-01]: skills/research/SKILL.md must define Stage 1 writing
        the thesis buffer to .scratch/research/<slug>.stage1.md.
        """
        content = self._read(self.SKILL_PATH)

        self.assertIn(
            ".stage1.md",
            content,
            "SKILL.md must reference the Stage 1 buffer path ending in .stage1.md",
        )
        self.assertIn(
            ".scratch/research/",
            content,
            "SKILL.md must reference the .scratch/research/ directory for Stage 1 output",
        )
        self.assertIn(
            "Stage 1",
            content,
            "SKILL.md must explicitly define a 'Stage 1' phase in the Two-Stage Swarm section",
        )
        self.assertIn(
            "Stage 2",
            content,
            "SKILL.md must explicitly define a 'Stage 2' phase in the Two-Stage Swarm section",
        )

    # ------------------------------------------------------------------
    # [SWARM-02] Three-Tag Handoff Contract definition
    # ------------------------------------------------------------------

    def test_swarm_orchestration_three_tag_contract(self) -> None:
        """
        [SWARM-02]: skills/research/SKILL.md must define the Three-Tag Contract
        with <original_task>, <prior_attempt>, and <instructions> XML tags
        for the Stage 2 dispatch prompt.
        """
        content = self._read(self.SKILL_PATH)

        self.assertIn(
            "<original_task>",
            content,
            "SKILL.md must include the <original_task> XML tag in the Three-Tag Contract",
        )
        self.assertIn(
            "<prior_attempt>",
            content,
            "SKILL.md must include the <prior_attempt> XML tag in the Three-Tag Contract",
        )
        self.assertIn(
            "<instructions>",
            content,
            "SKILL.md must include the <instructions> XML tag in the Three-Tag Contract",
        )
        self.assertIn(
            "Three-Tag",
            content,
            "SKILL.md must name the 'Three-Tag' Handoff Contract for Stage 2 dispatch",
        )


class TestSwarmContextIsolation(unittest.TestCase):
    """
    [ERR-SWARM-01] / [ERR-SWARM-02] acceptance tests for context isolation and buffer validation.

    Covers:
      [ERR-SWARM-01] Prohibition of primary session monolithic browsing and context saturation.
      [ERR-SWARM-02] Malformed handoff payload rejection and missing stage 1 buffer handling.
    """

    REPO_ROOT = os.path.join(os.path.dirname(__file__), "..")
    SKILL_PATH = os.path.join(REPO_ROOT, "skills", "research", "SKILL.md")

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.validator = ResearchNoteValidator()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def _read(self, path: str) -> str:
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    # ------------------------------------------------------------------
    # [ERR-SWARM-01] Primary browsing ban & context isolation codified
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_primary_browsing_prohibited(self) -> None:
        """
        [ERR-SWARM-01]: skills/research/SKILL.md must define the #buffer_validation seam,
        explicitly barring the coordinator from calling search_web or read_url_content
        directly in the primary session, and requiring delegation to ephemeral subagents.
        """
        content = self._read(self.SKILL_PATH)

        self.assertIn(
            "buffer_validation",
            content,
            "SKILL.md must contain the #buffer_validation seam anchor",
        )
        self.assertIn(
            "ERR-SWARM-01",
            content,
            "SKILL.md must explicitly reference invariant [ERR-SWARM-01]",
        )
        self.assertIn(
            "search_web",
            content,
            "SKILL.md must mention search_web in the primary browsing prohibition",
        )
        self.assertIn(
            "Anti-Monolithic Invariant",
            content,
            "SKILL.md must cite the Anti-Monolithic Invariant for context isolation",
        )

    # ------------------------------------------------------------------
    # [ERR-SWARM-02] Stage 1 buffer validation codified in SKILL.md
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_buffer_validation_codified(self) -> None:
        """
        [ERR-SWARM-02]: skills/research/SKILL.md must define pre-dispatch validation
        of the Stage 1 buffer, enforcing non-zero byte size check on
        .scratch/research/<slug>.stage1.md, catching missing buffers, and logging
        STAGE1_BUFFER_MISSING.
        """
        content = self._read(self.SKILL_PATH)

        self.assertIn(
            "ERR-SWARM-02",
            content,
            "SKILL.md must explicitly reference invariant [ERR-SWARM-02]",
        )
        self.assertIn(
            "STAGE1_BUFFER_MISSING",
            content,
            "SKILL.md must document STAGE1_BUFFER_MISSING as the logged error code",
        )
        self.assertIn(
            ".stage1.md",
            content,
            "SKILL.md must specify .stage1.md as the buffer path pattern",
        )

    # ------------------------------------------------------------------
    # [ERR-SWARM-02] Behavioral: Missing buffer rejected
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_missing_buffer_rejected(self) -> None:
        """
        [ERR-SWARM-02]: If the Stage 1 buffer file does not exist on disk,
        validate_stage1_buffer must return valid=False with STAGE1_BUFFER_MISSING.
        """
        missing_path = os.path.join(self.tmp, "nonexistent.stage1.md")
        result = validate_stage1_buffer(missing_path)

        self.assertFalse(result.valid, "Expected valid=False when stage1 buffer is missing")
        error_codes = [e.code for e in result.errors]
        self.assertIn(
            "STAGE1_BUFFER_MISSING",
            error_codes,
            f"Expected STAGE1_BUFFER_MISSING in {error_codes}",
        )

    # ------------------------------------------------------------------
    # [ERR-SWARM-02] Behavioral: Zero-byte buffer rejected
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_zero_byte_buffer_rejected(self) -> None:
        """
        [ERR-SWARM-02]: If the Stage 1 buffer file exists but has 0 bytes,
        validate_stage1_buffer must return valid=False with STAGE1_BUFFER_MISSING.
        """
        empty_path = os.path.join(self.tmp, "empty.stage1.md")
        with open(empty_path, "w", encoding="utf-8") as fh:
            pass  # 0 bytes

        self.assertEqual(os.path.getsize(empty_path), 0)
        result = validate_stage1_buffer(empty_path)

        self.assertFalse(result.valid, "Expected valid=False when stage1 buffer has 0 bytes")
        error_codes = [e.code for e in result.errors]
        self.assertIn(
            "STAGE1_BUFFER_MISSING",
            error_codes,
            f"Expected STAGE1_BUFFER_MISSING in {error_codes}",
        )

    # ------------------------------------------------------------------
    # [ERR-SWARM-02] Behavioral: Whitespace-only buffer rejected
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_whitespace_only_buffer_rejected(self) -> None:
        """
        [ERR-SWARM-02]: If the Stage 1 buffer file contains only whitespace
        characters (spaces, tabs, newlines), validate_stage1_buffer must return
        valid=False with STAGE1_BUFFER_MISSING.
        """
        ws_path = os.path.join(self.tmp, "whitespace.stage1.md")
        with open(ws_path, "w", encoding="utf-8") as fh:
            fh.write("   \n\t  \r\n \n")

        self.assertGreater(os.path.getsize(ws_path), 0)
        result = validate_stage1_buffer(ws_path)

        self.assertFalse(result.valid, "Expected valid=False when stage1 buffer contains only whitespace")
        error_codes = [e.code for e in result.errors]
        self.assertIn(
            "STAGE1_BUFFER_MISSING",
            error_codes,
            f"Expected STAGE1_BUFFER_MISSING in {error_codes}",
        )
        self.assertIn("Missing or empty Stage 1 buffer", result.errors[0].message)

    # ------------------------------------------------------------------
    # [ERR-SWARM-02] Behavioral: Directory path rejected
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_directory_path_rejected(self) -> None:
        """
        [ERR-SWARM-02]: If the Stage 1 buffer path points to a directory rather than a file,
        validate_stage1_buffer must return valid=False with STAGE1_BUFFER_MISSING.
        """
        dir_path = os.path.join(self.tmp, "directory.stage1.md")
        os.makedirs(dir_path, exist_ok=True)

        result = validate_stage1_buffer(dir_path)

        self.assertFalse(result.valid, "Expected valid=False when stage1 buffer is a directory")
        error_codes = [e.code for e in result.errors]
        self.assertIn(
            "STAGE1_BUFFER_MISSING",
            error_codes,
            f"Expected STAGE1_BUFFER_MISSING in {error_codes}",
        )
        self.assertIn("directory", result.errors[0].message)

    # ------------------------------------------------------------------
    # [ERR-SWARM-02] Behavioral: None or empty path rejected gracefully
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_none_or_empty_path_rejected(self) -> None:
        """
        [ERR-SWARM-02]: If None, empty string, or whitespace string is passed,
        validate_stage1_buffer must return valid=False with STAGE1_BUFFER_MISSING
        without raising unhandled exceptions (such as TypeError).
        """
        for bad_path in [None, "", "   "]:
            with self.subTest(bad_path=bad_path):
                result = validate_stage1_buffer(bad_path)
                self.assertFalse(result.valid)
                self.assertIn(
                    "STAGE1_BUFFER_MISSING",
                    [e.code for e in result.errors],
                )

    # ------------------------------------------------------------------
    # [ERR-SWARM-02] Behavioral: pathlib.Path object supported
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_pathlib_path_supported(self) -> None:
        """
        [ERR-SWARM-02]: validate_stage1_buffer must accept pathlib.Path instances seamlessly.
        """
        valid_path = Path(self.tmp) / "pathlib_valid.stage1.md"
        valid_path.write_text("# Valid Content\n", encoding="utf-8")

        result_valid = validate_stage1_buffer(valid_path)
        self.assertTrue(result_valid.valid)

        missing_path = Path(self.tmp) / "pathlib_missing.stage1.md"
        result_missing = validate_stage1_buffer(missing_path)
        self.assertFalse(result_missing.valid)
        self.assertIn("STAGE1_BUFFER_MISSING", [e.code for e in result_missing.errors])

    # ------------------------------------------------------------------
    # [ERR-SWARM-02] Behavioral: Non-empty buffer accepted
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_valid_buffer_passes(self) -> None:
        """
        [ERR-SWARM-02]: If the Stage 1 buffer file exists and contains content (>0 bytes),
        validate_stage1_buffer must return valid=True with no errors.
        """
        valid_path = os.path.join(self.tmp, "valid.stage1.md")
        with open(valid_path, "w", encoding="utf-8") as fh:
            fh.write("# Thesis Buffer\n\nSubstantive content here.\n")

        result = validate_stage1_buffer(valid_path)

        self.assertTrue(result.valid, f"Expected valid=True for non-empty buffer, got: {result.errors}")
        self.assertEqual(result.errors, [])

    # ------------------------------------------------------------------
    # [ERR-SWARM-02] Behavioral: ResearchNoteValidator instance method parity
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_validator_instance_method(self) -> None:
        """
        [ERR-SWARM-02]: validate_stage1_buffer rejects empty files and accepts valid buffers.
        """
        empty_path = os.path.join(self.tmp, "empty2.stage1.md")
        with open(empty_path, "w", encoding="utf-8") as fh:
            pass

        result = validate_stage1_buffer(empty_path)
        self.assertFalse(result.valid)
        self.assertIn("STAGE1_BUFFER_MISSING", [e.code for e in result.errors])

        valid_path = os.path.join(self.tmp, "valid2.stage1.md")
        with open(valid_path, "w", encoding="utf-8") as fh:
            fh.write("# Content\n")

        valid_result = validate_stage1_buffer(valid_path)
        self.assertTrue(valid_result.valid)

    # ------------------------------------------------------------------
    # [ERR-SWARM-02] CLI: --validate-stage1 integration
    # ------------------------------------------------------------------

    def test_swarm_context_isolation_cli_stage1_validation(self) -> None:
        """
        [ERR-SWARM-02]: CLI invocation with --validate-stage1 must exit 0 for valid
        buffer, and exit 1 with STAGE1_BUFFER_MISSING for missing or empty buffers.
        """
        script_path = os.path.join(self.REPO_ROOT, "scripts", "internal", "verify_research.py")

        # Missing buffer -> exit 1
        missing_path = os.path.join(self.tmp, "cli_missing.stage1.md")
        proc_missing = subprocess.run(
            [sys.executable, script_path, "--validate-stage1", missing_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_missing.returncode, 1)
        self.assertIn("STAGE1_BUFFER_MISSING", proc_missing.stderr)

        # Empty buffer -> exit 1
        empty_path = os.path.join(self.tmp, "cli_empty.stage1.md")
        with open(empty_path, "w", encoding="utf-8") as fh:
            pass
        proc_empty = subprocess.run(
            [sys.executable, script_path, "--validate-stage1", empty_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_empty.returncode, 1)
        self.assertIn("STAGE1_BUFFER_MISSING", proc_empty.stderr)

        # Whitespace-only buffer -> exit 1
        ws_path = os.path.join(self.tmp, "cli_ws.stage1.md")
        with open(ws_path, "w", encoding="utf-8") as fh:
            fh.write("   \n\t  \n")
        proc_ws = subprocess.run(
            [sys.executable, script_path, "--validate-stage1", ws_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_ws.returncode, 1)
        self.assertIn("STAGE1_BUFFER_MISSING", proc_ws.stderr)

        # Directory path -> exit 1
        dir_path = os.path.join(self.tmp, "cli_dir.stage1.md")
        os.makedirs(dir_path, exist_ok=True)
        proc_dir = subprocess.run(
            [sys.executable, script_path, "--validate-stage1", dir_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_dir.returncode, 1)
        self.assertIn("STAGE1_BUFFER_MISSING", proc_dir.stderr)

        # Valid buffer -> exit 0
        valid_path = os.path.join(self.tmp, "cli_valid.stage1.md")
        with open(valid_path, "w", encoding="utf-8") as fh:
            fh.write("# Stage 1 Thesis\n\nContent.\n")
        proc_valid = subprocess.run(
            [sys.executable, script_path, "--validate-stage1", valid_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_valid.returncode, 0)
        self.assertIn("VALID", proc_valid.stdout)


class TestDirectModeAndBoundedOutput(unittest.TestCase):
    """
    [DIRECT-01], [DIRECT-02], [ERR-DIRECT-01], [EDGE-DIRECT-01], [NOTE-02]:
    Acceptance tests for Direct Research Escape Hatch (--direct) and Bounded Chat Output.
    """

    REPO_ROOT = os.path.join(os.path.dirname(__file__), "..")
    SKILL_PATH = os.path.join(REPO_ROOT, "skills", "research", "SKILL.md")

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.validator = ResearchNoteValidator()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def _read(self, path: str) -> str:
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    # ------------------------------------------------------------------
    # 1. Seam and Invariants Codified in SKILL.md
    # ------------------------------------------------------------------

    def test_direct_mode_and_bounded_output_seam_and_invariants_codified(self) -> None:
        """
        [DIRECT-01] / [NOTE-02]: skills/research/SKILL.md must define the #direct_mode seam,
        codify --direct single-stage execution, and enforce bounded chat summary output (<= 3 bullets).
        """
        content = self._read(self.SKILL_PATH)

        self.assertIn(
            "direct_mode",
            content,
            "SKILL.md must contain the #direct_mode seam anchor",
        )
        self.assertIn(
            "DIRECT-01",
            content,
            "SKILL.md must explicitly reference invariant [DIRECT-01]",
        )
        self.assertIn(
            "DIRECT-02",
            content,
            "SKILL.md must explicitly reference invariant [DIRECT-02]",
        )
        self.assertIn(
            "ERR-DIRECT-01",
            content,
            "SKILL.md must explicitly reference invariant [ERR-DIRECT-01]",
        )
        self.assertIn(
            "EDGE-DIRECT-01",
            content,
            "SKILL.md must explicitly reference invariant [EDGE-DIRECT-01]",
        )
        self.assertIn(
            "NOTE-02",
            content,
            "SKILL.md must explicitly reference invariant [NOTE-02]",
        )
        self.assertIn(
            "--direct",
            content,
            "SKILL.md must document the --direct command line flag",
        )
        self.assertIn(
            "primary-researcher",
            content,
            "SKILL.md must specify Stage 1 primary-researcher dispatch parameters",
        )
        self.assertIn(
            ".scratch/research/",
            content,
            "SKILL.md must specify clickable .scratch/research/ link requirement in chat summary",
        )

    # ------------------------------------------------------------------
    # 2. Direct Note Validation
    # ------------------------------------------------------------------

    def test_direct_mode_and_bounded_output_direct_note_validation(self) -> None:
        """
        [DIRECT-01] / [DIRECT-02]: validate_direct_note must verify that Stage 2 bypass
        is recorded in the note, while still enforcing snippet tagging and Tier 1 citations.
        """
        self.assertIsNotNone(validate_direct_note, "validate_direct_note must be implemented")

        # Valid direct note
        valid_direct_note = textwrap.dedent("""\
            # Research Note: CLI Flags Lookup

            **Date:** 2026-11-06
            **Target Framework:** Python
            **Status:** Verified (Direct)
            **Stage 2:** Bypassed (--direct)

            ## Executive Summary
            Direct research lookup for CLI flags.

            ## Technical Findings & Verified Behavior

            ```python
            # [VERIFIED]
            import argparse
            parser = argparse.ArgumentParser()
            ```

            ## Citation & Evidence Table

            | # | Claim | Primary Source | Exact URL Anchor | Source Tier | Notes |
            | --- | --- | --- | --- | --- | --- |
            | 1 | Argparse is in stdlib | Python Docs | https://docs.python.org/3/library/argparse.html | Tier 1 | Stdlib docs |

            ## Invalidation & Antithesis Audit

            Stage 2 Adversarial Fact-Checker bypassed under --direct operational escape hatch. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Run `/to-spec` to proceed.
        """)
        note_path = os.path.join(self.tmp, "valid_direct.md")
        with open(note_path, "w", encoding="utf-8") as fh:
            fh.write(valid_direct_note)

        result = validate_direct_note(note_path)
        self.assertTrue(result.valid, f"Expected valid=True, got errors: {[e.message for e in result.errors]}")

        # Note missing Stage 2 bypass record
        missing_bypass_note = textwrap.dedent("""\
            # Research Note: CLI Flags Lookup

            **Date:** 2026-11-06
            **Target Framework:** Python
            **Status:** Verified

            ## Executive Summary
            Lookup without bypass noted.

            ## Technical Findings & Verified Behavior

            ```python
            # [VERIFIED]
            import argparse
            ```

            ## Citation & Evidence Table

            | # | Claim | Primary Source | Exact URL Anchor | Source Tier | Notes |
            | --- | --- | --- | --- | --- | --- |
            | 1 | Argparse is in stdlib | Python Docs | https://docs.python.org/3/library/argparse.html | Tier 1 | Stdlib docs |

            ## Invalidation & Antithesis Audit

            Standard audit performed. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Run `/to-spec`.
        """)
        missing_path = os.path.join(self.tmp, "missing_bypass.md")
        with open(missing_path, "w", encoding="utf-8") as fh:
            fh.write(missing_bypass_note)

        result_missing = validate_direct_note(missing_path)
        self.assertFalse(result_missing.valid)
        self.assertIn("DIRECT_BYPASS_NOT_RECORDED", [e.code for e in result_missing.errors])

        # Direct note with untagged snippet -> fails [DIRECT-02]
        untagged_snippet_note = valid_direct_note.replace(
            "# [VERIFIED]\nimport argparse\nparser = argparse.ArgumentParser()",
            "import ungrounded_external_lib\nungrounded_external_lib.run()",
        )
        untagged_path = os.path.join(self.tmp, "untagged_snippet.md")
        with open(untagged_path, "w", encoding="utf-8") as fh:
            fh.write(untagged_snippet_note)

        result_untagged = validate_direct_note(untagged_path)
        self.assertFalse(result_untagged.valid)
        self.assertIn("UNTAGGED_UNVERIFIED_SNIPPET", [e.code for e in result_untagged.errors])

    # ------------------------------------------------------------------
    # 3. Ambiguous Source Escalation Detection
    # ------------------------------------------------------------------

    def test_direct_mode_and_bounded_output_ambiguous_escalation_detection(self) -> None:
        """
        [EDGE-DIRECT-01]: When Stage 1 discovers ambiguous or contradictory sources,
        Escalation-Recommended: true must be detected in note metadata.
        """
        self.assertIsNotNone(validate_direct_note, "validate_direct_note must be implemented")

        escalation_note = textwrap.dedent("""\
            # Research Note: Ambiguous Library Spec

            **Date:** 2026-11-06
            **Target Framework:** Node.js
            **Status:** Escalation Recommended
            **Stage 2:** Bypassed (--direct)
            **Escalation-Recommended:** true

            ## Executive Summary
            Contradictory behavior discovered between versions.

            ## Technical Findings & Verified Behavior

            ```javascript
            // [THEORETICAL]
            const lib = require('ambiguous-pkg');
            ```

            ## Citation & Evidence Table

            | # | Claim | Primary Source | Exact URL Anchor | Source Tier | Notes |
            | --- | --- | --- | --- | --- | --- |
            | 1 | V1 behavior | GitHub Release | https://github.com/org/repo/releases/tag/v1 | Tier 1 | Release note |

            ## Invalidation & Antithesis Audit

            Stage 2 bypassed under --direct, but ambiguity requires full swarm escalation. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            Divergent behaviors between v1 and v2.

            ## Recommended Next Step

            Re-run `/research` with full Two-Stage Swarm.
        """)
        esc_path = os.path.join(self.tmp, "escalation.md")
        with open(esc_path, "w", encoding="utf-8") as fh:
            fh.write(escalation_note)

        result = validate_direct_note(esc_path)
        self.assertTrue(result.valid)
        self.assertIn("Escalation-Recommended", escalation_note)


if __name__ == "__main__":
    unittest.main()
