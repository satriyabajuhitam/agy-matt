"""
tests/test_research_swarm.py

Behavior-level tests for the ResearchNoteValidator and NativeSearchProvider.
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
from dataclasses import dataclass
from pathlib import Path

# Ensure repo root is importable when run via `python3 -m unittest`
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.internal.verify_research import (
    ResearchNoteValidator,
    atomic_write_research_note,
    audit_snippet_invalidation,
    detect_runtime_and_lockfile_conflicts,
    resolve_incremental_research_note_path,
    resolve_stage1_buffer_path,
    safe_write_research_buffer,
    validate_contradictory_sources_audit,
    validate_stage1_buffer,
    validate_swarm_conversation_isolation,
    verify_manifest_grounding,
)  # noqa: E402
try:
    from scripts.internal.verify_research import (
        format_chat_summary,
        validate_chat_summary,
        validate_direct_note,
    )
except ImportError:
    format_chat_summary = None  # type: ignore[assignment]
    validate_chat_summary = None  # type: ignore[assignment]
    validate_direct_note = None  # type: ignore[assignment]

from scripts.internal.search_provider import (  # noqa: E402
    NativeSearchProvider,
    NeuralSearchProvider,
    SearchResult,
    execute_with_network_retry,
    filter_by_tier,
    resolve_search_provider,
)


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
        self.assertIsNotNone(fm_errors[0].line_number)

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
        self.assertIsNotNone(fm_errors[0].line_number)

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




class TestNativeSearchProvider(unittest.TestCase):
    """
    Acceptance tests for NativeSearchProvider.

    Tagged test_native_search_provider_* for targeted runner execution.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.cache_dir = os.path.join(self.tmp, "cache")
        os.makedirs(self.cache_dir, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    # ------------------------------------------------------------------
    # [PROV-01] Cache hit returns without network calls
    # ------------------------------------------------------------------

    def test_native_search_provider_cache_hit(self) -> None:
        """
        [PROV-01] When a query cache entry already exists with a valid ETag,
        NativeSearchProvider must return cached results without invoking the
        native search callable (zero network calls).
        """
        import hashlib

        query = "python asyncio documentation"
        q_hash = hashlib.sha256(query.encode()).hexdigest()
        cache_file = os.path.join(self.cache_dir, f"{q_hash}.json")

        # Pre-populate cache with a Tier 1 result
        cached_results = [
            {
                "url": "https://docs.python.org/3/library/asyncio.html",
                "title": "asyncio — Python 3 Docs",
                "content": "Asyncio is a library to write concurrent code.",
                "tier": 1,
            }
        ]
        cache_payload = {
            "url": f"query:{query}",
            "hash": q_hash,
            "etag": f"query-hash-{q_hash}",
            "body": json.dumps(cached_results),
            "cached_at": 9999999999,
        }
        with open(cache_file, "w", encoding="utf-8") as fh:
            json.dump(cache_payload, fh)

        # Sentinel: if native_search is called the test fails
        network_calls: list[str] = []

        def sentinel_search(q: str) -> list[SearchResult]:
            network_calls.append(q)
            return []

        provider = NativeSearchProvider(
            cache_dir=self.cache_dir,
            native_search=sentinel_search,
        )
        results = provider.search(query)

        self.assertEqual(
            network_calls,
            [],
            "Expected zero network calls on cache hit but sentinel was invoked",
        )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].url, "https://docs.python.org/3/library/asyncio.html")
        self.assertEqual(results[0].tier, 1)

    # ------------------------------------------------------------------
    # [EDGE-PROV-01] Tier 3 URLs filtered out; Tier 1/2 preserved
    # ------------------------------------------------------------------

    def test_native_search_provider_tier_filtering(self) -> None:
        """
        [EDGE-PROV-01] NativeSearchProvider must pass candidate results through
        the strict source hierarchy gate: Tier 3 (Medium, blog farms) are
        rejected; Tier 1 and Tier 2 canonical sources are preserved.
        """
        raw_candidates = [
            # Tier 1 — canonical Python docs
            SearchResult(
                url="https://docs.python.org/3/library/hashlib.html",
                title="hashlib docs",
                content="...",
                tier=0,
            ),
            # Tier 2 — authoritative npm registry
            SearchResult(
                url="https://www.npmjs.com/package/zod",
                title="zod on npm",
                content="...",
                tier=0,
            ),
            # Tier 3 — Medium blog farm: must be rejected
            SearchResult(
                url="https://medium.com/some-author/python-tips-9999",
                title="Python Tips",
                content="...",
                tier=0,
            ),
            # Tier 3 — generic blog: must be rejected
            SearchResult(
                url="https://randomblogfarm.io/post/asyncio",
                title="Asyncio tutorial",
                content="...",
                tier=0,
            ),
        ]

        def mock_search(q: str) -> list[SearchResult]:
            return list(raw_candidates)

        provider = NativeSearchProvider(
            cache_dir=self.cache_dir,
            native_search=mock_search,
        )
        results = provider.search("hashlib sha256")

        urls = [r.url for r in results]
        tiers = {r.url: r.tier for r in results}

        # Tier 1 and Tier 2 sources must be retained
        self.assertIn(
            "https://docs.python.org/3/library/hashlib.html",
            urls,
            "Tier 1 URL must be preserved after filtering",
        )
        self.assertIn(
            "https://www.npmjs.com/package/zod",
            urls,
            "Tier 2 URL must be preserved after filtering",
        )

        # Tier 3 sources must be rejected
        self.assertNotIn(
            "https://medium.com/some-author/python-tips-9999",
            urls,
            "Tier 3 Medium URL must be filtered out",
        )
        self.assertNotIn(
            "https://randomblogfarm.io/post/asyncio",
            urls,
            "Tier 3 blog farm URL must be filtered out",
        )

        # Tier values must be correctly assigned
        self.assertEqual(
            tiers.get("https://docs.python.org/3/library/hashlib.html"),
            1,
        )
        self.assertEqual(
            tiers.get("https://www.npmjs.com/package/zod"),
            2,
        )

    # ------------------------------------------------------------------
    # [PROV-01] Cache miss delegates to native search and persists
    # ------------------------------------------------------------------

    def test_native_search_provider_cache_miss_populates_cache(self) -> None:
        """
        [PROV-01] On cache miss, NativeSearchProvider delegates to native search,
        filters candidates, and stores the tiered results into the cache.
        """
        query = "python pattern matching"
        raw_candidates = [
            SearchResult(
                url="https://docs.python.org/3/whatsnew/3.10.html",
                title="Python 3.10 Release",
                content="Pattern matching syntax.",
                tier=0,
            ),
            SearchResult(
                url="https://spam-farm.io/pattern-matching",
                title="Spam",
                content="...",
                tier=0,
            ),
        ]
        calls: list[str] = []

        def tracked_search(q: str) -> list[SearchResult]:
            calls.append(q)
            return list(raw_candidates)

        provider = NativeSearchProvider(
            cache_dir=self.cache_dir,
            native_search=tracked_search,
        )

        first_results = provider.search(query)
        self.assertEqual(calls, [query])
        self.assertEqual(len(first_results), 1)
        self.assertEqual(first_results[0].tier, 1)

        second_results = provider.search(query)
        self.assertEqual(calls, [query])
        self.assertEqual(len(second_results), 1)
        self.assertEqual(second_results[0].url, first_results[0].url)

    # ------------------------------------------------------------------
    # [EDGE-PROV-02] Corrupted cache entry recovery
    # ------------------------------------------------------------------

    def test_native_search_provider_corrupted_cache_recovery(self) -> None:
        """
        [EDGE-PROV-02] Corrupted or truncated cache entry is gracefully recovered
        without raising an unhandled exception, re-querying native search.
        """
        import hashlib

        query = "rust ownership borrow checker"
        q_hash = hashlib.sha256(query.encode()).hexdigest()
        cache_file = os.path.join(self.cache_dir, f"{q_hash}.json")

        with open(cache_file, "w", encoding="utf-8") as fh:
            fh.write("corrupted JSON content {{{ missing quotes")

        calls: list[str] = []

        def fallback_search(q: str) -> list[SearchResult]:
            calls.append(q)
            return [
                SearchResult(
                    url="https://docs.rust-lang.org/book/ch04-00-understanding-ownership.html",
                    title="Ownership",
                    content="Ownership rules in Rust.",
                    tier=1,
                )
            ]

        provider = NativeSearchProvider(
            cache_dir=self.cache_dir,
            native_search=fallback_search,
        )
        results = provider.search(query)

        self.assertEqual(calls, [query])
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].tier, 1)

    # ------------------------------------------------------------------
    # [PROV-01] Cache hook invocation (HTTP 304 simulation)
    # ------------------------------------------------------------------

    def test_native_search_provider_invoke_cache_hook(self) -> None:
        """
        [PROV-01] invoke_cache_hook runs hooks/research-cache.sh and returns
        the exit code (2 for 304 Not Modified, 0 for miss, 0 if missing).
        """
        hooks_dir = os.path.join(self.tmp, "hooks")
        os.makedirs(hooks_dir, exist_ok=True)
        hook_script = os.path.join(hooks_dir, "research-cache.sh")

        with open(hook_script, "w", encoding="utf-8") as fh:
            fh.write("#!/usr/bin/env bash\nexit 2\n")
        os.chmod(hook_script, 0o755)

        provider = NativeSearchProvider(
            cache_dir=self.cache_dir,
            hooks_dir=hooks_dir,
        )
        code_304 = provider.invoke_cache_hook("https://docs.python.org/3/")
        self.assertEqual(code_304, 2)

        missing_provider = NativeSearchProvider(
            cache_dir=self.cache_dir,
            hooks_dir=os.path.join(self.tmp, "nonexistent"),
        )
        code_missing = missing_provider.invoke_cache_hook("https://docs.python.org/3/")
        self.assertEqual(code_missing, 0)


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


class TestNeuralSearchFallback(unittest.TestCase):
    """
    Acceptance tests for NeuralSearchProvider and graceful fallback degradation.
    Tagged for execution via -k 'test_neural_search_fallback'.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.cache_dir = os.path.join(self.tmp, "cache")
        os.makedirs(self.cache_dir, exist_ok=True)
        self._orig_env = os.environ.copy()

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._orig_env)
        shutil.rmtree(self.tmp)

    def test_neural_search_fallback_opt_in_activation(self) -> None:
        """
        [PROV-02] When EXA_API_KEY or CONTEXT7_TOKEN is present,
        resolve_search_provider returns a NeuralSearchProvider instance.
        When executed, it returns candidate Tier 1/2 URLs.
        """
        os.environ["EXA_API_KEY"] = "test-exa-key"

        def mock_neural_backend(query: str) -> list[SearchResult]:
            return [
                SearchResult(
                    url="https://docs.python.org/3/library/typing.html",
                    title="typing — Support for type hints",
                    content="# typing module docs",
                    tier=0,
                ),
                SearchResult(
                    url="https://seo-spam-content-farm.com/python-typing",
                    title="SEO Content Farm",
                    content="Ads and spam",
                    tier=0,
                ),
            ]

        provider = resolve_search_provider(
            cache_dir=self.cache_dir,
            neural_search=mock_neural_backend,
        )
        self.assertIsInstance(provider, NeuralSearchProvider)

        results = provider.search("python typing")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].url, "https://docs.python.org/3/library/typing.html")
        self.assertEqual(results[0].tier, 1)

    def test_neural_search_fallback_degrades_to_native_on_error(self) -> None:
        """
        [ERR-PROV-01] When external endpoint raises an error (HTTP 401/429/timeout),
        NeuralSearchProvider intercepts it, logs NEURAL_DISCOVERY_FALLBACK,
        and seamlessly falls back to NativeSearchProvider.
        """
        os.environ["CONTEXT7_TOKEN"] = "test-c7-token"

        def failing_neural_backend(query: str) -> list[SearchResult]:
            raise TimeoutError("Connection to neural search timed out (10s)")

        native_called: list[str] = []

        def fallback_native(query: str) -> list[SearchResult]:
            native_called.append(query)
            return [
                SearchResult(
                    url="https://peps.python.org/pep-0484/",
                    title="PEP 484 – Type Hints",
                    content="PEP 484 specification",
                    tier=1,
                )
            ]

        provider = resolve_search_provider(
            cache_dir=self.cache_dir,
            neural_search=failing_neural_backend,
            native_search=fallback_native,
        )
        self.assertIsInstance(provider, NeuralSearchProvider)

        with self.assertLogs("scripts.internal.search_provider", level="WARNING") as log_ctx:
            results = provider.search("PEP 484")

        self.assertTrue(
            any("NEURAL_DISCOVERY_FALLBACK" in output for output in log_ctx.output),
            f"Expected NEURAL_DISCOVERY_FALLBACK in logs, got: {log_ctx.output}",
        )
        self.assertEqual(native_called, ["PEP 484"])
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].url, "https://peps.python.org/pep-0484/")
        self.assertEqual(results[0].tier, 1)




class TestManifestGrounding(unittest.TestCase):
    """
    BDD Scenarios for Physical Dependency Grounding Engine:
      [GROUND-01] Physical inspection of host package manifests and version compatibility validation
      [GROUND-02] Conflicting dependency primitive and duplicate capability detection
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.repo_dir = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo_dir, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def _write_file(self, base_dir: str, rel_path: str, content: str) -> str:
        full_path = os.path.join(base_dir, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return full_path

    def _create_base_note(
        self,
        invalidation_extra: str = "",
        caveats_extra: str = "",
        findings_extra: str = "",
    ) -> str:
        lines = [
            "# Research Note: State Management Evaluation",
            "",
            "**Date:** 2026-11-06",
            "**Target Framework:** TypeScript Node",
            "**Status:** Verified",
            "",
            "## Executive Summary",
            "Evaluating modern state management libraries. Focus is on bundle size and ergonomics. Ready for integration.",
            "",
            "## Technical Findings & Verified Behavior",
            "",
            "Recommending valibot schema validation and zustand state management.",
        ]
        if findings_extra:
            lines.append(findings_extra)
        lines.extend([
            "",
            "## Citation & Evidence Table",
            "",
            "| Claim | Primary Source | Exact URL Anchor | Source Tier |",
            "| --- | --- | --- | --- |",
            "| zustand is lightweight | Zustand Docs | https://docs.pmnd.rs/zustand | Tier 1 |",
            "",
            "## Invalidation & Antithesis Audit",
            "",
            "No direct invalidations identified. [GROUNDED]",
        ])
        if invalidation_extra:
            lines.append(invalidation_extra)
        lines.extend([
            "",
            "## Caveats, Constraints & Breaking Changes",
            "",
            "Requires Node 18 or above.",
        ])
        if caveats_extra:
            lines.append(caveats_extra)
        lines.extend([
            "",
            "## Recommended Next Step",
            "",
            "Proceed with /to-spec.",
            "",
        ])
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # [GROUND-01] Physical inspection of manifests & version compatibility
    # ------------------------------------------------------------------

    def test_manifest_grounding_ground01_package_json_compatibility_documented(self) -> None:
        """
        [GROUND-01] When host repo has package.json and note documents compatibility
        in both Invalidation & Antithesis Audit and Caveats sections, validation succeeds.
        """
        self._write_file(
            self.repo_dir,
            "package.json",
            json.dumps({"dependencies": {"react": "^18.2.0"}, "engines": {"node": ">=18.0.0"}}),
        )

        note_content = self._create_base_note(
            invalidation_extra="Host environment compatibility verified: Node runtime >=18.0.0 satisfies target environment.",
            caveats_extra="Compatibility confirmed with host package.json engines constraint (node >=18.0.0).",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = verify_manifest_grounding(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected valid grounding, got errors: {result.errors}")

    def test_manifest_grounding_ground01_pyproject_toml_compatibility(self) -> None:
        """
        [GROUND-01] When host repo has pyproject.toml, compatibility with declared
        dependencies/runtime must be documented in required sections.
        """
        pyproject = textwrap.dedent("""\
            [project]
            name = "my-app"
            version = "0.1.0"
            dependencies = ["requests>=2.28.0"]
            requires-python = ">=3.10"
        """)
        self._write_file(self.repo_dir, "pyproject.toml", pyproject)

        note_content = self._create_base_note(
            invalidation_extra="Host dependency compatibility verified: requires-python >=3.10 aligns with Python 3.11 features.",
            caveats_extra="Host pyproject.toml compatibility verified.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = verify_manifest_grounding(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected valid grounding, got errors: {result.errors}")

    def test_manifest_grounding_ground01_cargo_toml_compatibility(self) -> None:
        """
        [GROUND-01] When host repo has Cargo.toml, manifests are detected and verified.
        """
        cargo = textwrap.dedent("""\
            [package]
            name = "my-crate"
            version = "0.1.0"
            edition = "2021"

            [dependencies]
            serde = "1.0"
        """)
        self._write_file(self.repo_dir, "Cargo.toml", cargo)

        note_content = self._create_base_note(
            invalidation_extra="Host compatibility verified against Cargo.toml.",
            caveats_extra="Rust 2021 edition compatible.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = verify_manifest_grounding(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected valid grounding, got errors: {result.errors}")

    def test_manifest_grounding_ground01_missing_compatibility_documentation_fails(self) -> None:
        """
        [GROUND-01] When manifests exist but compatibility status is NOT documented
        in Invalidation & Antithesis Audit, validation fails.
        """
        self._write_file(
            self.repo_dir,
            "package.json",
            json.dumps({"dependencies": {"typescript": "^5.0.0"}}),
        )

        note_content = self._create_base_note()  # omits compatibility documentation
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = verify_manifest_grounding(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MISSING_MANIFEST_COMPATIBILITY_AUDIT", error_codes)

    # ------------------------------------------------------------------
    # [GROUND-02] Duplicate capability detection & trade-off analysis
    # ------------------------------------------------------------------

    def test_manifest_grounding_ground02_duplicate_primitive_detected_and_warned(self) -> None:
        """
        [GROUND-02] When manifest already declares zod, and note recommends valibot,
        the validator confirms duplicate capability warning and architectural trade-off analysis.
        """
        self._write_file(
            self.repo_dir,
            "package.json",
            json.dumps({"dependencies": {"zod": "^3.22.0"}}),
        )

        # Note mentions valibot and provides duplicate capability warning & architectural trade-off analysis
        note_content = self._create_base_note(
            findings_extra="Recommending valibot as a lightweight schema validator.",
            invalidation_extra=(
                "Host environment compatibility verified: Node 18+.\n"
                "Duplicate capability warning: Host manifest declares existing zod primitive. "
                "Architectural trade-off analysis: valibot offers 90% smaller bundle footprint "
                "at the cost of migrating existing zod schemas."
            ),
            caveats_extra="Compatibility confirmed with host package.json.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = verify_manifest_grounding(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected valid duplicate trade-off, got: {result.errors}")

    def test_manifest_grounding_ground02_duplicate_primitive_missing_tradeoff_fails(self) -> None:
        """
        [GROUND-02] When manifest declares zod, and note recommends valibot without
        recording duplicate capability warning / architectural trade-off analysis, validation fails.
        """
        self._write_file(
            self.repo_dir,
            "package.json",
            json.dumps({"dependencies": {"zod": "^3.22.0"}}),
        )

        note_content = self._create_base_note(
            findings_extra="Recommending valibot as schema validator.",
            invalidation_extra="Host environment compatibility verified.",
            caveats_extra="Host package.json verified.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = verify_manifest_grounding(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("DUPLICATE_CAPABILITY_UNADDRESSED", error_codes)


    def test_manifest_grounding_ground01_go_mod_compatibility(self) -> None:
        """
        [GROUND-01] When host repo has go.mod, manifests are detected and verified.
        """
        go_mod = textwrap.dedent("""\
            module github.com/example/myapp

            go 1.21

            require (
                github.com/gin-gonic/gin v1.9.1
            )
        """)
        self._write_file(self.repo_dir, "go.mod", go_mod)

        note_content = self._create_base_note(
            invalidation_extra="Host environment compatibility verified against go.mod Go 1.21.",
            caveats_extra="Host go.mod compatibility verified.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = verify_manifest_grounding(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected valid grounding, got errors: {result.errors}")

    def test_manifest_grounding_edge_greenfield_no_manifest_detected(self) -> None:
        """
        [EDGE-GROUND-01] When no manifest is discovered in repo, note must record
        NO_LOCAL_MANIFEST_DETECTED or state that compatibility is ungrounded.
        """
        note_content = self._create_base_note(
            invalidation_extra="NO_LOCAL_MANIFEST_DETECTED: Target project has no root manifest.",
            caveats_extra="Version compatibility is ungrounded until project manifests are initialized.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = verify_manifest_grounding(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected valid ungrounded handling, got errors: {result.errors}")

    def test_manifest_grounding_validator_class_method(self) -> None:
        """
        Verify ResearchNoteValidator has verify_manifest_grounding method delegating properly.
        """
        validator = ResearchNoteValidator()
        self.assertTrue(hasattr(validator, "verify_manifest_grounding"))
        self._write_file(
            self.repo_dir,
            "package.json",
            json.dumps({"dependencies": {"react": "^18.2.0"}}),
        )
        note_content = self._create_base_note(
            invalidation_extra="Host environment compatibility verified: Node 18+.",
            caveats_extra="Compatibility confirmed with host package.json.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)
        result = validator.verify_manifest_grounding(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid)


class TestSnippetInvalidation(unittest.TestCase):
    """
    Acceptance tests for Snippet Invalidation and Fence Sanitization (Ticket 04).

    Scenarios:
      - [ERR-SNIP-01]: Invalidation and correction of Stage 1 broken snippets in Stage 2 audit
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

    def test_snippet_invalidation_stage1_broken_syntax_recorded_and_corrected(self) -> None:
        """
        [ERR-SNIP-01]: When Stage 1 produces a snippet with invalid syntax,
        finalized note must record the broken snippet and root failure reason
        in '## Invalidation & Antithesis Audit', and active snippet in
        '## Technical Findings & Verified Behavior' must contain valid corrected syntax.
        """
        stage1_note = textwrap.dedent('''\
            # Research Note: Draft Calculation Engine

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Draft

            ## Executive Summary
            Draft calculation notes.

            ## Technical Findings & Verified Behavior

            ```python
            def compute_metrics(x: int, y: int
                return x + y
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python syntax | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next step.
        ''')
        stage1_path = self._write_note("stage1_broken.md", stage1_note)

        finalized_note = textwrap.dedent('''\
            # Research Note: Draft Calculation Engine

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Verified

            ## Executive Summary
            Finalized calculation engine.

            ## Technical Findings & Verified Behavior

            ```python
            def compute_metrics(x: int, y: int) -> int:
                return x + y
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python syntax | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            Stage 1 produced a broken code snippet with a syntax defect:
            ```python
            def compute_metrics(x: int, y: int
                return x + y
            ```
            Root failure reason: SyntaxError: unexpected EOF while parsing (unclosed parameter list).
            Corrected implementation verified against Python 3.11+ grammar.

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next step.
        ''')
        finalized_path = self._write_note("finalized_valid.md", finalized_note)

        result = self.validator.audit_snippet_invalidation(finalized_path, stage1_note_path=stage1_path)
        self.assertTrue(result.valid, f"Expected valid=True, got errors: {result.errors}")
        self.assertEqual(len(result.errors), 0)

    def test_snippet_invalidation_stage1_broken_syntax_missing_audit_rejected(self) -> None:
        """
        [ERR-SNIP-01]: When Stage 1 produces a broken snippet, but finalized note
        omits recording the broken snippet or root failure reason in
        '## Invalidation & Antithesis Audit', validation fails.
        """
        stage1_note = textwrap.dedent('''\
            # Research Note: Draft Broken Snippet

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Draft

            ## Executive Summary
            Draft.

            ## Technical Findings & Verified Behavior

            ```python
            def compute_broken(:
                pass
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
        stage1_path = self._write_note("stage1_syntax_err.md", stage1_note)

        finalized_note = textwrap.dedent('''\
            # Research Note: Draft Broken Snippet

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python
            def compute_broken() -> None:
                pass
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            No invalidations found. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        finalized_path = self._write_note("finalized_omitted_audit.md", finalized_note)

        result = self.validator.audit_snippet_invalidation(finalized_path, stage1_note_path=stage1_path)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertTrue(
            "MISSING_SNIPPET_INVALIDATION" in error_codes or "MISSING_FAILURE_REASON" in error_codes,
            f"Expected MISSING_SNIPPET_INVALIDATION or MISSING_FAILURE_REASON in {error_codes}",
        )

    def test_snippet_invalidation_stage1_deprecated_api_audit_and_correction(self) -> None:
        """
        [ERR-SNIP-01]: When Stage 1 produces a snippet using a deprecated API or hallucinated method,
        Stage 2 must record the broken snippet and failure reason in the audit, and provide
        corrected active code in Technical Findings.
        """
        stage1_note = textwrap.dedent('''\
            # Research Note: Deprecated Method Usage

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Draft

            ## Executive Summary
            Draft.

            ## Technical Findings & Verified Behavior

            ```python
            import urllib.request
            resp = urllib.request.urlopen("https://example.com")
            header = resp.getheader_deprecated("Content-Type")
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python urllib | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        stage1_path = self._write_note("stage1_deprecated.md", stage1_note)

        finalized_note = textwrap.dedent('''\
            # Research Note: Deprecated Method Usage

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python
            import urllib.request
            resp = urllib.request.urlopen("https://example.com")
            header = resp.headers.get("Content-Type")
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python urllib | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            Stage 1 snippet used deprecated invocation:
            ```python
            header = resp.getheader_deprecated("Content-Type")
            ```
            Root failure reason: Deprecated API call 'getheader_deprecated' removed from runtime; replaced with 'headers.get'.

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        finalized_path = self._write_note("finalized_deprecated.md", finalized_note)

        result = self.validator.audit_snippet_invalidation(finalized_path, stage1_note_path=stage1_path)
        self.assertTrue(result.valid, f"Expected valid=True, got errors: {result.errors}")

    def test_snippet_invalidation_active_snippet_syntax_error_rejected(self) -> None:
        """
        [ERR-SNIP-01]: When finalized note active snippet in '## Technical Findings & Verified Behavior'
        has a syntax error, validation fails with SNIPPET_SYNTAX_ERROR.
        """
        note = textwrap.dedent('''\
            # Research Note: Active Syntax Error

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python
            def active_broken(:
                return 42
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
        path = self._write_note("active_syntax_err.md", note)
        result = self.validator.audit_snippet_invalidation(path)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("SNIPPET_SYNTAX_ERROR", error_codes)

    def test_snippet_invalidation_active_snippet_still_contains_stage1_broken_code(self) -> None:
        """
        [ERR-SNIP-01]: When Stage 1 broken snippet is audited, but active code in
        '## Technical Findings & Verified Behavior' still contains the uncorrected broken code,
        validation fails.
        """
        stage1_note = textwrap.dedent('''\
            # Research Note: Uncorrected Code

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Draft

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python
            def compute_stuff(x
                return x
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
        stage1_path = self._write_note("stage1_uncorrected.md", stage1_note)

        finalized_note = textwrap.dedent('''\
            # Research Note: Uncorrected Code

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python
            def compute_stuff(x
                return x
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            Stage 1 broke:
            ```python
            def compute_stuff(x
            ```
            Root failure reason: Syntax error.

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        finalized_path = self._write_note("finalized_still_broken.md", finalized_note)

        result = self.validator.audit_snippet_invalidation(finalized_path, stage1_note_path=stage1_path)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertTrue(
            "SNIPPET_SYNTAX_ERROR" in error_codes or "UNCORRECTED_BROKEN_SNIPPET" in error_codes,
            f"Expected SNIPPET_SYNTAX_ERROR or UNCORRECTED_BROKEN_SNIPPET in {error_codes}",
        )

    def test_snippet_invalidation_active_snippet_missing_corrected_code_rejected(self) -> None:
        """
        [ERR-SNIP-01]: When Stage 1 had a broken code snippet, but finalized note
        omits any active code in '## Technical Findings & Verified Behavior',
        validation rejects with MISSING_CORRECTED_SNIPPET.
        """
        stage1_note = textwrap.dedent('''\
            # Research Note: Missing Replacement

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Draft

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python
            def compute_broken(:
                return 42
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
        stage1_path = self._write_note("stage1_missing_repl.md", stage1_note)

        # Finalized note has audit, but no code blocks in Technical Findings
        finalized_note = textwrap.dedent('''\
            # Research Note: Missing Replacement

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            No code snippet provided here.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            Stage 1 broke:
            ```python
            def compute_broken(:
                return 42
            ```
            Root failure reason: Syntax error unclosed parenthesis.

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        finalized_path = self._write_note("finalized_no_active_code.md", finalized_note)

        result = self.validator.audit_snippet_invalidation(finalized_path, stage1_note_path=stage1_path)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MISSING_CORRECTED_SNIPPET", error_codes)

    def test_snippet_invalidation_trivial_keyword_audit_evasion_rejected(self) -> None:
        """
        [ERR-SNIP-01]: Trivial keywords (such as 'pass' or 'return') in prose text
        must not falsely satisfy the recording of a Stage 1 broken snippet.
        """
        stage1_note = textwrap.dedent('''\
            # Research Note: Trivial Keyword Test

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Draft

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python
            def complex_calc(x
                pass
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
        stage1_path = self._write_note("stage1_trivial.md", stage1_note)

        # Finalized note writes "all tests pass" and mentions "syntax error", but omits the actual broken function
        finalized_note = textwrap.dedent('''\
            # Research Note: Trivial Keyword Test

            **Date:** 2026-11-06
            **Target Framework:** Python 3.11+
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python
            def complex_calc(x: int) -> int:
                return x + 1
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            All tests pass. Root failure reason: syntax error in prior draft.

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        finalized_path = self._write_note("finalized_evasion.md", finalized_note)

        result = self.validator.audit_snippet_invalidation(finalized_path, stage1_note_path=stage1_path)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MISSING_SNIPPET_INVALIDATION", error_codes)

    def test_snippet_invalidation_malformed_code_fence_unclosed_rejected(self) -> None:
        """
        [ERR-SNIP-02]: Unclosed code fence must be rejected with MALFORMED_CODE_FENCE.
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
            def unclosed():
                return True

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
        path = self._write_note("unclosed_fence_note.md", note)
        result = self.validator.audit_snippet_invalidation(path)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MALFORMED_CODE_FENCE", error_codes)

    def test_snippet_invalidation_malformed_code_fence_delimiter_rejected(self) -> None:
        """
        [ERR-SNIP-02]: Malformed triple-backtick delimiter (e.g. ``python or ```python```)
        must be rejected with MALFORMED_CODE_FENCE.
        """
        note = textwrap.dedent('''\
            # Research Note: Malformed Delimiter

            **Date:** 2026-11-06
            **Target Framework:** Python
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ``python
            def malformed_delimiter():
                return True
            ``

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
        path = self._write_note("malformed_delimiter_note.md", note)
        result = self.validator.audit_snippet_invalidation(path)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MALFORMED_CODE_FENCE", error_codes)

    def test_snippet_invalidation_nested_multilevel_fences_enclosing_backticks_passes(self) -> None:
        """
        [ERR-SNIP-02]: Nested code fences where an outer 4-backtick enclosure wraps an inner
        3-backtick code block (CommonMark standard) must NOT trigger false positive MALFORMED_CODE_FENCE errors.
        """
        note = textwrap.dedent('''\
            # Research Note: Nested Fences

            **Date:** 2026-11-06
            **Target Framework:** Markdown / TypeScript
            **Status:** Verified

            ## Executive Summary
            Demonstrating nested fenced blocks.

            ## Technical Findings & Verified Behavior

            ````markdown
            Here is an embedded example of TypeScript code:
            ```typescript
            const greeting: string = "hello world";
            ```
            ````

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Markdown spec | CommonMark | https://spec.commonmark.org/0.30/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        path = self._write_note("nested_fences_note.md", note)
        result = self.validator.audit_snippet_invalidation(path)
        self.assertTrue(result.valid, f"Expected nested 4-backtick fence to pass cleanly, got errors: {result.errors}")

    def test_snippet_invalidation_nested_five_backticks_enclosing_four_passes(self) -> None:
        """
        [ERR-SNIP-02]: Outer 5-backtick block enclosing 4-backtick and 3-backtick blocks
        must parse cleanly with zero false positive errors.
        """
        note = textwrap.dedent('''\
            # Research Note: Deep Nested Fences

            **Date:** 2026-11-06
            **Target Framework:** Markdown
            **Status:** Verified

            ## Executive Summary
            Deep nesting demo.

            ## Technical Findings & Verified Behavior

            `````markdown
            Outer documentation:
            ````markdown
            Inner documentation:
            ```python
            x = 42
            ```
            ````
            `````

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | CommonMark | CommonMark | https://spec.commonmark.org/0.30/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Next.
        ''')
        path = self._write_note("deep_nested_fences.md", note)
        result = self.validator.audit_snippet_invalidation(path)
        self.assertTrue(result.valid, f"Expected deep nested fences to pass, got errors: {result.errors}")

    def test_snippet_invalidation_single_line_malformed_delimiter_rejected(self) -> None:
        """
        [ERR-SNIP-02]: A single-line fence with backticks in the info string (e.g. ```python```)
        must be rejected with MALFORMED_CODE_FENCE and must not corrupt subsequent document parsing.
        """
        note = textwrap.dedent('''\
            # Research Note: Single Line Delimiter

            **Date:** 2026-11-06
            **Target Framework:** Python
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python```
            def compute() -> int:
                return 42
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
        path = self._write_note("single_line_malformed.md", note)
        result = self.validator.audit_snippet_invalidation(path)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MALFORMED_CODE_FENCE", error_codes)

    def test_snippet_invalidation_standalone_function_delegation(self) -> None:
        """
        Verify that audit_snippet_invalidation is available as a top-level function
        and behaves identically to validator.audit_snippet_invalidation.
        """
        note = textwrap.dedent('''\
            # Research Note: Standalone Verification

            **Date:** 2026-11-06
            **Target Framework:** Python
            **Status:** Verified

            ## Executive Summary
            Summary.

            ## Technical Findings & Verified Behavior

            ```python
            def working() -> None:
                pass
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
        path = self._write_note("standalone_test.md", note)
        result_func = audit_snippet_invalidation(path)
        result_method = self.validator.audit_snippet_invalidation(path)
        self.assertEqual(result_func.valid, result_method.valid)
        self.assertEqual(len(result_func.errors), len(result_method.errors))


class TestLockfileConflicts(unittest.TestCase):
    """
    BDD Scenarios for Runtime Incompatibility and Lockfile Collision Quarantine:
      [ERR-GROUND-01] Detection and quarantine of incompatible language runtime constraints
      [ERR-GROUND-02] Incompatible peer dependency collision and pinned lockfile conflict detection
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.repo_dir = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo_dir, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def _write_file(self, base_dir: str, rel_path: str, content: str) -> str:
        full_path = os.path.join(base_dir, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return full_path

    def _create_base_note(
        self,
        invalidation_extra: str = "",
        caveats_extra: str = "",
        findings_extra: str = "",
    ) -> str:
        lines = [
            "# Research Note: Evaluation of API and Runtime Libraries",
            "",
            "**Date:** 2026-11-06",
            "**Target Framework:** TypeScript Node",
            "**Status:** Verified",
            "",
            "## Executive Summary",
            "Evaluating modern APIs and dependencies for system architecture. Ready for integration.",
            "",
            "## Technical Findings & Verified Behavior",
            "",
            "Recommending core patterns and libraries.",
        ]
        if findings_extra:
            lines.append(findings_extra)
        lines.extend([
            "",
            "## Citation & Evidence Table",
            "",
            "| Claim | Primary Source | Exact URL Anchor | Source Tier |",
            "| --- | --- | --- | --- |",
            "| Modern API standard | Official Docs | https://example.com/docs | Tier 1 |",
            "",
            "## Invalidation & Antithesis Audit",
            "",
            "No direct invalidations identified. [GROUNDED]",
        ])
        if invalidation_extra:
            lines.append(invalidation_extra)
        lines.extend([
            "",
            "## Caveats, Constraints & Breaking Changes",
            "",
            "Standard production constraints apply.",
        ])
        if caveats_extra:
            lines.append(caveats_extra)
        lines.extend([
            "",
            "## Recommended Next Step",
            "",
            "Proceed with /to-spec.",
            "",
        ])
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # [ERR-GROUND-01] Language runtime constraint incompatibility & quarantine
    # ------------------------------------------------------------------

    def test_lockfile_conflicts_err_ground01_node_runtime_incompatible_unquarantined_fails(self) -> None:
        """
        [ERR-GROUND-01] When host package.json specifies node <=18, and note recommends
        Node 22 native fetch without flagging runtime incompatibility in Invalidation section,
        validation fails.
        """
        self._write_file(
            self.repo_dir,
            "package.json",
            json.dumps({"name": "app", "engines": {"node": ">=18.0.0 <19.0.0"}}),
        )
        note_content = self._create_base_note(
            findings_extra="Recommends leveraging Node 22 native fetch features for HTTP transport.",
            invalidation_extra="All external claims grounded.",
            caveats_extra="Host package.json verified.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("RUNTIME_INCOMPATIBILITY_UNQUARANTINED", error_codes)

    def test_lockfile_conflicts_err_ground01_node_runtime_quarantined_with_polyfill_passes(self) -> None:
        """
        [ERR-GROUND-01] When host specifies Node 18 constraint, and note recommends Node 22
        features, but flags runtime version incompatibility in Invalidation & Antithesis Audit
        and provides adapted alternative or polyfill, validation succeeds.
        """
        self._write_file(
            self.repo_dir,
            "package.json",
            json.dumps({"name": "app", "engines": {"node": ">=18.0.0 <19.0.0"}}),
        )
        note_content = self._create_base_note(
            findings_extra="Recommends leveraging Node 22 native fetch features for HTTP transport.",
            invalidation_extra=(
                "Runtime version incompatibility: Recommended feature requires Node 22, "
                "which is incompatible with the host environment constrained to Node 18 in package.json.\n"
                "Adapted alternative: Use undici or node-fetch polyfill to maintain compatibility with Node 18."
            ),
            caveats_extra="Node 18 host constraint observed with polyfill fallback.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected quarantined note to pass, got: {result.errors}")

    def test_lockfile_conflicts_err_ground01_python_runtime_incompatible_fails_when_unquarantined(self) -> None:
        """
        [ERR-GROUND-01] When host pyproject.toml specifies target-version = 'py310',
        and note recommends Python 3.12 type parameter syntax without audit flag, validation fails.
        """
        pyproject = textwrap.dedent("""\
            [project]
            name = "my-service"
            version = "0.1.0"
            requires-python = ">=3.10,<3.11"

            [tool.ruff]
            target-version = "py310"
        """)
        self._write_file(self.repo_dir, "pyproject.toml", pyproject)

        note_content = self._create_base_note(
            findings_extra="Recommending Python 3.12 type parameter syntax for generic classes.",
            invalidation_extra="Type definitions verified.",
            caveats_extra="Host pyproject verified.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("RUNTIME_INCOMPATIBILITY_UNQUARANTINED", error_codes)

    def test_lockfile_conflicts_err_ground01_python_runtime_quarantined_passes(self) -> None:
        """
        [ERR-GROUND-01] When host specifies Python 3.10, and note recommends Python 3.12 syntax,
        flags version incompatibility and provides typing.TypeVar fallback alternative, validation succeeds.
        """
        pyproject = textwrap.dedent("""\
            [tool.ruff]
            target-version = "py310"
        """)
        self._write_file(self.repo_dir, "pyproject.toml", pyproject)

        note_content = self._create_base_note(
            findings_extra="Recommending Python 3.12 type parameter syntax for generic classes.",
            invalidation_extra=(
                "Runtime version incompatibility: Python 3.12 syntax cannot run on host target Python 3.10.\n"
                "Adapted alternative: Use typing.TypeVar or typing_extensions as a polyfill fallback for Python 3.10."
            ),
            caveats_extra="Python 3.10 target compatibility preserved.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected valid note, got: {result.errors}")

    def test_lockfile_conflicts_err_ground01_missing_alternative_or_polyfill_fails(self) -> None:
        """
        [ERR-GROUND-01] When runtime incompatibility is flagged, but note fails to document
        an adapted alternative or polyfill, validation fails.
        """
        self._write_file(
            self.repo_dir,
            "package.json",
            json.dumps({"name": "app", "engines": {"node": "18.x"}}),
        )
        note_content = self._create_base_note(
            findings_extra="Recommends leveraging Node 22 native fetch.",
            invalidation_extra="Runtime version incompatibility: Node 22 is incompatible with host Node 18.",
            caveats_extra="Host node 18 constraint.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MISSING_RUNTIME_POLYFILL_OR_ALTERNATIVE", error_codes)

    # ------------------------------------------------------------------
    # [ERR-GROUND-02] Peer dependency collision & pinned lockfile conflict detection
    # ------------------------------------------------------------------

    def test_lockfile_conflicts_err_ground02_package_lock_peer_collision_unquarantined_fails(self) -> None:
        """
        [ERR-GROUND-02] When package-lock.json pins react at 17.0.2, and note evaluates
        @tanstack/react-query requiring peer react >= 18.0.0 without documenting collision in audit,
        validation fails.
        """
        lock_data = {
            "name": "my-app",
            "lockfileVersion": 2,
            "packages": {
                "": {"name": "my-app"},
                "node_modules/react": {"version": "17.0.2"},
            },
        }
        self._write_file(self.repo_dir, "package-lock.json", json.dumps(lock_data))

        note_content = self._create_base_note(
            findings_extra="Recommending @tanstack/react-query (peer dependency: react >= 18.0.0).",
            invalidation_extra="No issues found.",
            caveats_extra="Requires modern client setup.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("PEER_DEPENDENCY_COLLISION_UNQUARANTINED", error_codes)

    def test_lockfile_conflicts_err_ground02_package_lock_peer_collision_quarantined_with_migration_passes(self) -> None:
        """
        [ERR-GROUND-02] When package-lock.json pins react at 17.0.2 and evaluated library requires
        react >= 18.0.0, but note flags peer dependency collision in audit and provides migration
        alternatives, validation succeeds.
        """
        lock_data = {
            "name": "my-app",
            "lockfileVersion": 2,
            "packages": {
                "": {"name": "my-app"},
                "node_modules/react": {"version": "17.0.2"},
            },
        }
        self._write_file(self.repo_dir, "package-lock.json", json.dumps(lock_data))

        note_content = self._create_base_note(
            findings_extra="Recommending @tanstack/react-query (peer dependency: react >= 18.0.0).",
            invalidation_extra=(
                "Peer dependency collision: @tanstack/react-query requires peer react >= 18.0.0, "
                "which conflicts with locked react 17.0.2 in package-lock.json.\n"
                "Migration alternatives: Pin react-query v3 to prevent breaking locked dependencies, "
                "or execute an atomic migration upgrading react to 18.2.0."
            ),
            caveats_extra="Compatibility with locked react 17.0.2 addressed via migration alternative.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected quarantined collision to pass, got: {result.errors}")

    def test_lockfile_conflicts_err_ground02_poetry_lock_peer_collision_fails_when_unquarantined(self) -> None:
        """
        [ERR-GROUND-02] When poetry.lock pins pydantic at 1.10.8, and note recommends
        pydantic-settings requiring peer pydantic >= 2.0.0 without documenting collision,
        validation fails.
        """
        poetry_lock = textwrap.dedent("""\
            [[package]]
            name = "pydantic"
            version = "1.10.8"

            [[package]]
            name = "urllib3"
            version = "2.0.0"
        """)
        self._write_file(self.repo_dir, "poetry.lock", poetry_lock)

        note_content = self._create_base_note(
            findings_extra="Recommending pydantic-settings (peer dependency: pydantic >= 2.0.0).",
            invalidation_extra="All sources verified.",
            caveats_extra="Host poetry environment.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("PEER_DEPENDENCY_COLLISION_UNQUARANTINED", error_codes)

    def test_lockfile_conflicts_err_ground02_cargo_lock_peer_collision_fails_when_unquarantined(self) -> None:
        """
        [ERR-GROUND-02] When Cargo.lock pins tokio at 0.2.25, and note recommends
        tokio-util requiring peer tokio >= 1.0.0 without documenting collision in audit,
        validation fails.
        """
        cargo_lock = textwrap.dedent("""\
            [[package]]
            name = "tokio"
            version = "0.2.25"
        """)
        self._write_file(self.repo_dir, "Cargo.lock", cargo_lock)

        note_content = self._create_base_note(
            findings_extra="Recommending tokio-util (peer dependency: tokio >= 1.0.0).",
            invalidation_extra="Rust async patterns verified.",
            caveats_extra="Cargo environment.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("PEER_DEPENDENCY_COLLISION_UNQUARANTINED", error_codes)

    def test_lockfile_conflicts_err_ground02_missing_migration_alternative_fails(self) -> None:
        """
        [ERR-GROUND-02] When peer collision is documented in audit, but note fails to provide
        migration alternatives, validation fails.
        """
        lock_data = {
            "packages": {
                "node_modules/react": {"version": "17.0.2"},
            },
        }
        self._write_file(self.repo_dir, "package-lock.json", json.dumps(lock_data))

        note_content = self._create_base_note(
            findings_extra="Recommending @tanstack/react-query (peer dependency: react >= 18.0.0).",
            invalidation_extra="Peer dependency collision: react >= 18.0.0 conflicts with locked react 17.0.2.",
            caveats_extra="Locked react version.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        error_codes = [e.code for e in result.errors]
        self.assertIn("MISSING_MIGRATION_ALTERNATIVE", error_codes)

    def test_lockfile_conflicts_compatible_lockfile_passes(self) -> None:
        """
        When locked package version satisfies peer dependency requirement, validation succeeds.
        """
        lock_data = {
            "packages": {
                "node_modules/react": {"version": "18.2.0"},
            },
        }
        self._write_file(self.repo_dir, "package-lock.json", json.dumps(lock_data))

        note_content = self._create_base_note(
            findings_extra="Recommending @tanstack/react-query (peer dependency: react >= 18.0.0).",
            invalidation_extra="All dependencies compatible with host environment.",
            caveats_extra="Compatible with package-lock.json.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected compatible peer dep to pass, got: {result.errors}")

    def test_lockfile_conflicts_err_ground01_node_open_ended_min_runtime_passes(self) -> None:
        """
        [ERR-GROUND-01] When host package.json specifies an open-ended minimum constraint
        like 'node': '>=18.0.0' without upper bound, higher runtime Node 20 is compatible and passes.
        """
        self._write_file(
            self.repo_dir,
            "package.json",
            json.dumps({"name": "app", "engines": {"node": ">=18.0.0"}}),
        )
        note_content = self._create_base_note(
            findings_extra="Recommends leveraging Node 20 features for streaming responses.",
            invalidation_extra="All external claims grounded.",
            caveats_extra="Open-ended Node engine constraint.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected open-ended runtime to pass, got: {result.errors}")

    def test_lockfile_conflicts_err_ground01_node_syntax_variants_quarantined(self) -> None:
        """
        [ERR-GROUND-01] Node version mentions with diverse syntax (Node.js 22, NodeJS 22, Node v22)
        are properly detected and quarantined when host specifies upper constraint.
        """
        self._write_file(
            self.repo_dir,
            "package.json",
            json.dumps({"name": "app", "engines": {"node": "<19"}}),
        )
        # Unquarantined note with 'Node.js 22'
        unquarantined_content = self._create_base_note(
            findings_extra="Recommends adopting Node.js 22 native features for HTTP transport.",
            invalidation_extra="All external claims grounded.",
            caveats_extra="Host package.json verified.",
        )
        unquarantined_path = self._write_file(self.tmp, "unquarantined.md", unquarantined_content)
        res_fail = detect_runtime_and_lockfile_conflicts(unquarantined_path, repo_root=self.repo_dir)
        self.assertFalse(res_fail.valid)
        self.assertIn("RUNTIME_INCOMPATIBILITY_UNQUARANTINED", [e.code for e in res_fail.errors])

        # Quarantined note with 'Node.js 22' and polyfill
        quarantined_content = self._create_base_note(
            findings_extra="Recommends adopting Node.js 22 native features for HTTP transport.",
            invalidation_extra=(
                "Runtime version incompatibility: Node.js 22 is incompatible with host Node <19.\n"
                "Adapted alternative: Use undici polyfill to maintain compatibility with Node 18."
            ),
            caveats_extra="Host node <19 observed.",
        )
        quarantined_path = self._write_file(self.tmp, "quarantined.md", quarantined_content)
        res_pass = detect_runtime_and_lockfile_conflicts(quarantined_path, repo_root=self.repo_dir)
        self.assertTrue(res_pass.valid, f"Expected quarantined Node.js 22 to pass, got: {res_pass.errors}")

    def test_lockfile_conflicts_err_ground01_go_runtime_incompatible_fails_when_unquarantined(self) -> None:
        """
        [ERR-GROUND-01] When host go.mod specifies go 1.20, and note recommends Go 1.22
        without flagging runtime incompatibility in audit, validation fails.
        """
        go_mod = "module example.com/app\n\ngo 1.20\n"
        self._write_file(self.repo_dir, "go.mod", go_mod)

        note_content = self._create_base_note(
            findings_extra="Recommends leveraging Go 1.22 enhanced routing primitives.",
            invalidation_extra="Go patterns grounded.",
            caveats_extra="Host go.mod verified.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        self.assertIn("RUNTIME_INCOMPATIBILITY_UNQUARANTINED", [e.code for e in result.errors])

    def test_lockfile_conflicts_err_ground01_go_runtime_quarantined_passes(self) -> None:
        """
        [ERR-GROUND-01] When host go.mod specifies go 1.20, and note recommends Go 1.22,
        flags version incompatibility and provides net/http routing alternative, validation succeeds.
        """
        go_mod = "module example.com/app\n\ngo 1.20\n"
        self._write_file(self.repo_dir, "go.mod", go_mod)

        note_content = self._create_base_note(
            findings_extra="Recommends leveraging Go 1.22 enhanced routing primitives.",
            invalidation_extra=(
                "Runtime version incompatibility: Go 1.22 routing cannot run on host target Go 1.20.\n"
                "Adapted alternative: Use gorilla/mux or chi routing library as a fallback alternative for Go 1.20."
            ),
            caveats_extra="Go 1.20 compatibility preserved.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected quarantined Go note to pass, got: {result.errors}")

    def test_lockfile_conflicts_err_ground01_rust_runtime_incompatible_fails_when_unquarantined(self) -> None:
        """
        [ERR-GROUND-01] When host Cargo.toml specifies rust-version = '1.70', and note recommends
        Rust 1.78 without audit flag, validation fails.
        """
        cargo_toml = textwrap.dedent("""\
            [package]
            name = "my-crate"
            version = "0.1.0"
            rust-version = "1.70"
        """)
        self._write_file(self.repo_dir, "Cargo.toml", cargo_toml)

        note_content = self._create_base_note(
            findings_extra="Recommending Rust 1.78 standard library async fn in trait features.",
            invalidation_extra="Rust async patterns verified.",
            caveats_extra="Host Cargo.toml verified.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        self.assertIn("RUNTIME_INCOMPATIBILITY_UNQUARANTINED", [e.code for e in result.errors])

    def test_lockfile_conflicts_err_ground01_rust_runtime_quarantined_passes(self) -> None:
        """
        [ERR-GROUND-01] When host specifies rust-version = '1.70', and note recommends Rust 1.78,
        flags version incompatibility and provides async-trait macro fallback alternative, validation succeeds.
        """
        cargo_toml = textwrap.dedent("""\
            [package]
            name = "my-crate"
            version = "0.1.0"
            rust-version = "1.70"
        """)
        self._write_file(self.repo_dir, "Cargo.toml", cargo_toml)

        note_content = self._create_base_note(
            findings_extra="Recommending Rust 1.78 standard library async fn in trait features.",
            invalidation_extra=(
                "Runtime version incompatibility: Rust 1.78 features cannot compile on host rust-version 1.70.\n"
                "Adapted alternative: Use async-trait proc-macro crate as a polyfill fallback alternative for 1.70."
            ),
            caveats_extra="Rust 1.70 target compatibility preserved.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected quarantined Rust note to pass, got: {result.errors}")

    def test_lockfile_conflicts_err_ground02_package_lock_v1_nested_dependency(self) -> None:
        """
        [ERR-GROUND-02] package-lock.json v1 format with nested dependencies tree is recursively
        traversed and pinned versions are quarantined if conflicting with peer requirements.
        """
        v1_lock = {
            "name": "my-app",
            "version": "1.0.0",
            "lockfileVersion": 1,
            "dependencies": {
                "intermediate-pkg": {
                    "version": "1.0.0",
                    "dependencies": {
                        "react": {
                            "version": "17.0.2"
                        }
                    }
                }
            }
        }
        self._write_file(self.repo_dir, "package-lock.json", json.dumps(v1_lock))

        note_content = self._create_base_note(
            findings_extra="Recommending @tanstack/react-query (peer dependency: react >= 18.0.0).",
            invalidation_extra="No issues found.",
            caveats_extra="Modern setup.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        self.assertIn("PEER_DEPENDENCY_COLLISION_UNQUARANTINED", [e.code for e in result.errors])

    def test_lockfile_conflicts_err_ground02_package_lock_v3_format(self) -> None:
        """
        [ERR-GROUND-02] package-lock.json v3 format (packages dict only, no dependencies key)
        is correctly inspected and pinned versions quarantined on collision.
        """
        v3_lock = {
            "name": "my-app",
            "version": "1.0.0",
            "lockfileVersion": 3,
            "packages": {
                "": {"name": "my-app", "version": "1.0.0"},
                "node_modules/react": {"version": "17.0.2"},
            }
        }
        self._write_file(self.repo_dir, "package-lock.json", json.dumps(v3_lock))

        note_content = self._create_base_note(
            findings_extra="Recommending @tanstack/react-query (peer dependency: react >= 18.0.0).",
            invalidation_extra="No issues found.",
            caveats_extra="Modern setup.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        self.assertIn("PEER_DEPENDENCY_COLLISION_UNQUARANTINED", [e.code for e in result.errors])

    def test_lockfile_conflicts_err_ground02_poetry_lock_reverse_key_order(self) -> None:
        """
        [ERR-GROUND-02] poetry.lock with 'version' declared before 'name' inside [[package]]
        is correctly parsed and quarantined on peer conflict.
        """
        poetry_lock = textwrap.dedent("""\
            [[package]]
            version = "1.10.8"
            name = "pydantic"
            description = "Data validation"

            [package.dependencies]
            typing-extensions = ">=4.2.0"
        """)
        self._write_file(self.repo_dir, "poetry.lock", poetry_lock)

        note_content = self._create_base_note(
            findings_extra="Recommending pydantic-settings (peer dependency: pydantic >= 2.0.0).",
            invalidation_extra="All sources verified.",
            caveats_extra="Host poetry environment.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertFalse(result.valid)
        self.assertIn("PEER_DEPENDENCY_COLLISION_UNQUARANTINED", [e.code for e in result.errors])

    def test_lockfile_conflicts_err_ground02_peer_syntax_variants(self) -> None:
        """
        [ERR-GROUND-02] Peer dependencies declared with backticks (`react`), trailing `@` (react@>=18.0.0),
        or plural syntax ('peer dependencies:') are correctly parsed and checked.
        """
        lock_data = {
            "packages": {
                "node_modules/react": {"version": "17.0.2"},
            },
        }
        self._write_file(self.repo_dir, "package-lock.json", json.dumps(lock_data))

        # Variant 1: backtick package name
        note_backticks = self._create_base_note(
            findings_extra="Recommending @tanstack/react-query (peer dependencies: `react` >= 18.0.0).",
            invalidation_extra="No issues found.",
            caveats_extra="Requires modern client setup.",
        )
        p1 = self._write_file(self.tmp, "note1.md", note_backticks)
        r1 = detect_runtime_and_lockfile_conflicts(p1, repo_root=self.repo_dir)
        self.assertFalse(r1.valid)
        self.assertIn("PEER_DEPENDENCY_COLLISION_UNQUARANTINED", [e.code for e in r1.errors])

        # Variant 2: trailing @ syntax
        note_at = self._create_base_note(
            findings_extra="Requires peer: react@>=18.0.0 for client state hydration.",
            invalidation_extra="No issues found.",
            caveats_extra="Requires modern client setup.",
        )
        p2 = self._write_file(self.tmp, "note2.md", note_at)
        r2 = detect_runtime_and_lockfile_conflicts(p2, repo_root=self.repo_dir)
        self.assertFalse(r2.valid)
        self.assertIn("PEER_DEPENDENCY_COLLISION_UNQUARANTINED", [e.code for e in r2.errors])

    def test_lockfile_conflicts_err_ground02_next_word_false_positive_prevented(self) -> None:
        """
        [ERR-GROUND-02] Prose containing the standard English word 'next' (e.g. 'In the next phase')
        does NOT falsely trigger a peer dependency collision for Next.js when locked react is 17.0.2.
        """
        lock_data = {
            "packages": {
                "node_modules/react": {"version": "17.0.2"},
            },
        }
        self._write_file(self.repo_dir, "package-lock.json", json.dumps(lock_data))

        note_content = self._create_base_note(
            findings_extra="In the next phase we will optimize Postgres database indexing and pooling.",
            invalidation_extra="Postgres configuration validated against engine specifications.",
            caveats_extra="Standard database constraints.",
        )
        note_path = self._write_file(self.tmp, "note.md", note_content)

        result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid, f"Expected no false positive for English word 'next', got: {result.errors}")

    def test_lockfile_conflicts_validator_class_method(self) -> None:
        """
        Verify ResearchNoteValidator has detect_runtime_and_lockfile_conflicts method.
        """
        validator = ResearchNoteValidator()
        self.assertTrue(hasattr(validator, "detect_runtime_and_lockfile_conflicts"))
        note_content = self._create_base_note()
        note_path = self._write_file(self.tmp, "note.md", note_content)
        result = validator.detect_runtime_and_lockfile_conflicts(note_path, repo_root=self.repo_dir)
        self.assertTrue(result.valid)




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
        self.cli_script = os.path.join(self.repo_root, "scripts", "verify-research.sh")
        self.internal_script = os.path.join(self.repo_root, "scripts", "internal", "verify_research.py")
        self.integrity_script = os.path.join(self.repo_root, "scripts", "verify-plugin-integrity.sh")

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
            [self.cli_script, "--validate", note_path, "--json"],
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

        for required_key in ("valid", "errors", "warnings", "citation_count", "tier_breakdown", "snippets_verified"):
            self.assertIn(required_key, data, f"Missing required key '{required_key}' in JSON output")

        self.assertTrue(data["valid"])
        self.assertEqual(data["errors"], [])
        self.assertEqual(data["citation_count"], 1)
        self.assertTrue(
            data["tier_breakdown"].get("tier_1") == 1 or data["tier_breakdown"].get("Tier 1") == 1,
            f"Expected 1 Tier 1 citation, got: {data['tier_breakdown']}",
        )
        self.assertTrue(data["snippets_verified"])

    def test_cli_json_and_integrity_invalid_note_json_output(self) -> None:
        """
        [EDGE-CLI-01] & [ERR-CLI-01]: CLI outputs structured JSON on stdout with errors and exits 1.
        """
        note_path = self._write_file("invalid_note.md", self._create_invalid_note_missing_section())
        proc = subprocess.run(
            [self.cli_script, "--validate", note_path, "--json"],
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

    def test_cli_json_and_integrity_executable_permissions(self) -> None:
        """
        [CLI-02]: Verify scripts/verify-research.sh exists and is marked executable (+x).
        """
        self.assertTrue(
            os.path.isfile(self.cli_script),
            f"Expected {self.cli_script} to exist on disk",
        )
        self.assertTrue(
            os.access(self.cli_script, os.X_OK),
            f"Expected {self.cli_script} to be executable (+x)",
        )
        mode = os.stat(self.cli_script).st_mode & 0o777
        self.assertEqual(
            mode,
            0o755,
            f"Expected {self.cli_script} mode to be 0755, got {oct(mode)}",
        )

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
            [self.cli_script, "--validate", note_path, "--strict"],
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

    def test_cli_json_and_integrity_plugin_integrity_suite(self) -> None:
        """
        [CLI-02]: Running ./scripts/verify-plugin-integrity.sh passes with 100% compliance.
        """
        proc = subprocess.run(
            [self.integrity_script],
            capture_output=True,
            text=True,
            cwd=self.repo_root,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Plugin integrity suite failed with code {proc.returncode}:\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}",
        )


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
            "read_url_content",
            content,
            "SKILL.md must mention read_url_content in the primary browsing prohibition",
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
        self.assertIn("whitespace only", result.errors[0].message)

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
        [ERR-SWARM-02]: ResearchNoteValidator must also expose validate_stage1_buffer
        with identical behavior.
        """
        empty_path = os.path.join(self.tmp, "empty2.stage1.md")
        with open(empty_path, "w", encoding="utf-8") as fh:
            pass

        result = self.validator.validate_stage1_buffer(empty_path)
        self.assertFalse(result.valid)
        self.assertIn("STAGE1_BUFFER_MISSING", [e.code for e in result.errors])

        valid_path = os.path.join(self.tmp, "valid2.stage1.md")
        with open(valid_path, "w", encoding="utf-8") as fh:
            fh.write("# Content\n")

        valid_result = self.validator.validate_stage1_buffer(valid_path)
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
            "Primary Fact-Finder",
            content,
            "SKILL.md must specify Stage 1 Primary Fact-Finder dispatch parameters",
        )
        self.assertIn(
            "file://",
            content,
            "SKILL.md must specify clickable file:// link requirement in chat summary",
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
        self.assertIn("SNIPPET_UNTAGGED", [e.code for e in result_untagged.errors])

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
        self.assertTrue(getattr(result, "escalation_recommended", False), "Expected escalation_recommended=True")

    # ------------------------------------------------------------------
    # 4. Chat Summary Validation
    # ------------------------------------------------------------------

    def test_direct_mode_and_bounded_output_chat_summary_validation(self) -> None:
        """
        [NOTE-02]: validate_chat_summary must strictly enforce <= 3 bullet points,
        a clickable file:// link, and a recommended downstream command, while banning raw dumps.
        """
        self.assertIsNotNone(validate_chat_summary, "validate_chat_summary must be implemented")

        # Compliant chat summary
        compliant = textwrap.dedent("""\
            ### Research Findings: CLI Arguments
            - The `--direct` option bypasses Stage 2 for low-risk lookups.
            - Notes are written directly to `.scratch/research/<slug>.md`.
            - Full snippet tagging and Tier 1 citation integrity are preserved.

            Full research note: [cli-args.md](file:///srv/agy-workspaces/booster/agy-matt/.scratch/research/cli-args.md)
            Recommended next step: Run `/to-spec` to proceed with specification.
        """)
        res = validate_chat_summary(compliant)
        self.assertTrue(res.valid, f"Expected valid=True, got errors: {[e.message for e in res.errors]}")

        # Excessive bullets (> 3)
        excessive = textwrap.dedent("""\
            ### Research Findings
            - Bullet 1
            - Bullet 2
            - Bullet 3
            - Bullet 4

            Full research note: [note.md](file:///path/to/note.md)
            Recommended next step: Run `/to-spec`.
        """)
        res_excessive = validate_chat_summary(excessive)
        self.assertFalse(res_excessive.valid)
        self.assertIn("EXCESSIVE_BULLET_POINTS", [e.code for e in res_excessive.errors])

        # Missing bullets (0 bullets)
        no_bullets = textwrap.dedent("""\
            ### Research Findings
            Everything is fine and working as expected.

            Full research note: [note.md](file:///path/to/note.md)
            Recommended next step: Run `/to-spec`.
        """)
        res_no_bullets = validate_chat_summary(no_bullets)
        self.assertFalse(res_no_bullets.valid)
        self.assertIn("CHAT_SUMMARY_MISSING_BULLETS", [e.code for e in res_no_bullets.errors])

        # Missing file:// link
        no_link = textwrap.dedent("""\
            ### Research Findings
            - Bullet 1
            - Bullet 2

            Recommended next step: Run `/to-spec`.
        """)
        res_no_link = validate_chat_summary(no_link)
        self.assertFalse(res_no_link.valid)
        self.assertIn("CHAT_SUMMARY_MISSING_FILE_LINK", [e.code for e in res_no_link.errors])

        # Missing next command
        no_cmd = textwrap.dedent("""\
            ### Research Findings
            - Bullet 1
            - Bullet 2

            Full research note: [note.md](file:///path/to/note.md)
        """)
        res_no_cmd = validate_chat_summary(no_cmd)
        self.assertFalse(res_no_cmd.valid)
        self.assertIn("CHAT_SUMMARY_MISSING_NEXT_COMMAND", [e.code for e in res_no_cmd.errors])

        # Raw HTML / dumped text
        raw_dump = textwrap.dedent("""\
            ### Research Findings
            - Bullet 1
            <div class="scraped-content">
            <p>Raw unconstrained documentation scrape dump...</p>
            </div>

            Full research note: [note.md](file:///path/to/note.md)
            Recommended next step: Run `/to-spec`.
        """)
        res_dump = validate_chat_summary(raw_dump)
        self.assertFalse(res_dump.valid)
        self.assertIn("CHAT_SUMMARY_UNCONSTRAINED_DUMP", [e.code for e in res_dump.errors])

    # ------------------------------------------------------------------
    # 5. Chat Summary Formatting
    # ------------------------------------------------------------------

    def test_direct_mode_and_bounded_output_chat_summary_formatting(self) -> None:
        """
        [NOTE-02]: format_chat_summary must generate a strictly compliant summary string,
        and reject attempts to provide > 3 bullets.
        """
        self.assertIsNotNone(format_chat_summary, "format_chat_summary must be implemented")

        bullets = [
            "Argparse is included in standard Python 3.10+ library.",
            "Flags --direct and --validate-summary are supported.",
        ]
        note_path = "/srv/agy-workspaces/booster/agy-matt/.scratch/research/cli-args.md"
        summary = format_chat_summary(note_path, bullets, next_command="/to-spec")

        self.assertIn("- Argparse is included", summary)
        self.assertIn("file:///srv/agy-workspaces/booster/agy-matt/.scratch/research/cli-args.md", summary)
        self.assertIn("/to-spec", summary)

        # Validate that the formatted summary passes validation
        res = validate_chat_summary(summary)
        self.assertTrue(res.valid)

        # > 3 bullets raises ValueError
        too_many = ["B1", "B2", "B3", "B4"]
        with self.assertRaises(ValueError):
            format_chat_summary(note_path, too_many, next_command="/to-spec")

    # ------------------------------------------------------------------
    # 6. CLI Integration: --direct and --validate-summary
    # ------------------------------------------------------------------

    def test_direct_mode_and_bounded_output_cli_direct_and_summary_flags(self) -> None:
        """
        CLI invocation with --direct and --validate-summary must exit 0 for compliant inputs
        and exit 1 with descriptive errors for non-compliant inputs.
        """
        script_path = os.path.join(self.REPO_ROOT, "scripts", "internal", "verify_research.py")

        # Create valid direct note
        valid_direct = textwrap.dedent("""\
            # Direct Note

            **Date:** 2026-11-06
            **Target Framework:** Python
            **Status:** Verified (Direct)
            **Stage 2:** Bypassed (--direct)

            ## Executive Summary
            Summary text.

            ## Technical Findings & Verified Behavior

            ```python
            # [VERIFIED]
            x = 1
            ```

            ## Citation & Evidence Table

            | # | Claim | Primary Source | Exact URL Anchor | Source Tier | Notes |
            | --- | --- | --- | --- | --- | --- |
            | 1 | Python | Python Docs | https://docs.python.org/3/ | Tier 1 | Docs |

            ## Invalidation & Antithesis Audit

            Stage 2 bypassed under --direct. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Run `/to-spec`.
        """)
        direct_path = os.path.join(self.tmp, "cli_direct.md")
        with open(direct_path, "w", encoding="utf-8") as fh:
            fh.write(valid_direct)

        proc = subprocess.run(
            [sys.executable, script_path, "--direct", direct_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"Expected 0, stderr: {proc.stderr}")
        self.assertIn("VALID", proc.stdout)

        # Create summary file
        summary_content = textwrap.dedent("""\
            ### Summary
            - Point 1
            - Point 2

            Full note: [cli_direct.md](file:///srv/agy-workspaces/booster/agy-matt/.scratch/research/cli_direct.md)
            Recommended next step: Run `/to-spec`.
        """)
        summary_path = os.path.join(self.tmp, "cli_summary.md")
        with open(summary_path, "w", encoding="utf-8") as fh:
            fh.write(summary_content)

        proc_sum = subprocess.run(
            [sys.executable, script_path, "--validate-summary", summary_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_sum.returncode, 0, f"Expected 0, stderr: {proc_sum.stderr}")
        self.assertIn("VALID", proc_sum.stdout)


# ---------------------------------------------------------------------------
# Coordinator Double-Verification Gate evaluation helper ([GATE-01], [ERR-GATE-02])
# ---------------------------------------------------------------------------


@dataclass
class CoordinatorGateResult:
    """Outcome of coordinator Double-Verification Gate evaluation."""

    valid: bool
    exit_code: int
    circuit_breaker_tripped: bool = False
    status_code: str = ""  # "PASS", "RESEARCH_NOTE_VERIFICATION_FAILED", "RESEARCH_CIRCUIT_BREAKER_TRIGGERED"
    action: str = ""  # "RECOMMEND_AND_STOP", "RETRY_STAGE2", "HALT_CIRCUIT_BREAKER"
    stdout: str = ""
    stderr: str = ""
    fix_loop_count: int = 0


def evaluate_double_verification_gate(
    note_path: str | Path,
    fix_loop_count: int = 0,
    script_path: str | Path | None = None,
    strict: bool = False,
) -> CoordinatorGateResult:
    """
    Simulates Pipeline Coordinator Double-Verification Gate execution ([GATE-01], [ERR-GATE-02]).
    Executes ./scripts/verify-research.sh --validate <note_path>.
    If exit_code == 0:
        Returns valid=True, status_code="PASS", action="RECOMMEND_AND_STOP".
    If exit_code != 0:
        If fix_loop_count >= 2:
            Trips circuit breaker: circuit_breaker_tripped=True,
            status_code="RESEARCH_CIRCUIT_BREAKER_TRIGGERED", action="HALT_CIRCUIT_BREAKER".
        Else:
            status_code="RESEARCH_NOTE_VERIFICATION_FAILED", action="RETRY_STAGE2".
    """
    repo_root = Path(__file__).resolve().parent.parent
    if script_path is None:
        script = str(repo_root / "scripts" / "verify-research.sh")
    else:
        script = str(script_path)

    cmd = [script, "--validate", str(note_path)]
    if strict:
        cmd.append("--strict")

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode == 0:
        return CoordinatorGateResult(
            valid=True,
            exit_code=0,
            circuit_breaker_tripped=False,
            status_code="PASS",
            action="RECOMMEND_AND_STOP",
            stdout=proc.stdout,
            stderr=proc.stderr,
            fix_loop_count=fix_loop_count,
        )

    # Verification failed
    if fix_loop_count >= 2:
        return CoordinatorGateResult(
            valid=False,
            exit_code=proc.returncode,
            circuit_breaker_tripped=True,
            status_code="RESEARCH_CIRCUIT_BREAKER_TRIGGERED",
            action="HALT_CIRCUIT_BREAKER",
            stdout=proc.stdout,
            stderr=proc.stderr,
            fix_loop_count=fix_loop_count,
        )

    return CoordinatorGateResult(
        valid=False,
        exit_code=proc.returncode,
        circuit_breaker_tripped=False,
        status_code="RESEARCH_NOTE_VERIFICATION_FAILED",
        action="RETRY_STAGE2",
        stdout=proc.stdout,
        stderr=proc.stderr,
        fix_loop_count=fix_loop_count,
    )


class TestDoubleVerificationGate(unittest.TestCase):
    """
    [GATE-01] / [ERR-GATE-02] acceptance tests for Pipeline Coordinator Double-Verification Gate
    and Remediation Circuit Breaker.
    """

    REPO_ROOT = os.path.join(os.path.dirname(__file__), "..")
    SKILL_PATH = os.path.join(REPO_ROOT, "skills", "research", "SKILL.md")
    VERIFY_SCRIPT = os.path.join(REPO_ROOT, "scripts", "verify-research.sh")

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.validator = ResearchNoteValidator()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def _read_skill(self) -> str:
        with open(self.SKILL_PATH, encoding="utf-8") as fh:
            return fh.read()

    def _create_valid_research_note(self, filename: str = "valid_note.md") -> str:
        content = textwrap.dedent("""\
            # Authentication Architecture Research Note

            **Date:** 2026-11-06
            **Target Framework:** TypeScript / Python
            **Status:** Verified

            ## Executive Summary

            This note establishes multi-tenant organization scoping patterns. All claims
            are empirically verified against official runtime specifications.

            ## Technical Findings & Verified Behavior

            ```python
            # [VERIFIED]
            tenant_id = "org_123"
            assert tenant_id.startswith("org_")
            ```

            ## Citation & Evidence Table

            | # | Claim | Primary Source | Exact URL Anchor | Source Tier | Notes |
            | --- | --- | --- | --- | --- | --- |
            | 1 | Python docs | Python Software Foundation | https://docs.python.org/3/ | Tier 1 | Official Python documentation |

            ## Invalidation & Antithesis Audit

            No deprecations or incompatible constraints detected across verified manifests. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            Ensure network sandboxing permits HTTPS calls to authoritative endpoints.

            ## Recommended Next Step

            Execute `/to-spec` to synthesize the architectural specification.
        """)
        path = os.path.join(self.tmp, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def _create_invalid_research_note(self, filename: str = "invalid_note.md") -> str:
        content = textwrap.dedent("""\
            # Broken Research Note

            Missing citation table and invalidation section entirely.
        """)
        path = os.path.join(self.tmp, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    # ------------------------------------------------------------------
    # 1. Codified Seam & Contract in skills/research/SKILL.md
    # ------------------------------------------------------------------

    def test_double_verification_gate_codified_in_skill_md(self) -> None:
        """
        [GATE-01] / [ERR-GATE-02]: skills/research/SKILL.md must define the
        #double_verification_gate seam anchor, specifying autonomous on-disk verification
        via ./scripts/verify-research.sh --validate, the 2-failure circuit breaker
        (fixLoopCount >= 2 / RESEARCH_CIRCUIT_BREAKER_TRIGGERED), and Recommend-and-Stop.
        """
        content = self._read_skill()

        # Seam anchor check
        self.assertIn(
            "double_verification_gate",
            content,
            "SKILL.md must define the #double_verification_gate seam anchor",
        )

        # Scenarios
        self.assertIn(
            "[GATE-01]",
            content,
            "SKILL.md must codify scenario [GATE-01]",
        )
        self.assertIn(
            "[ERR-GATE-02]",
            content,
            "SKILL.md must codify scenario [ERR-GATE-02]",
        )
        self.assertIn(
            "[GATE-02]",
            content,
            "SKILL.md must codify scenario [GATE-02]",
        )
        self.assertIn(
            "[ERR-GATE-01]",
            content,
            "SKILL.md must codify scenario [ERR-GATE-01]",
        )
        self.assertIn(
            "[EDGE-GATE-01]",
            content,
            "SKILL.md must codify scenario [EDGE-GATE-01]",
        )

        # Commands and Error Codes
        self.assertIn(
            "verify-research.sh --validate",
            content,
            "SKILL.md must specify ./scripts/verify-research.sh --validate command",
        )
        self.assertIn(
            "RESEARCH_CIRCUIT_BREAKER_TRIGGERED",
            content,
            "SKILL.md must document RESEARCH_CIRCUIT_BREAKER_TRIGGERED error code",
        )
        self.assertIn(
            "fixLoopCount",
            content,
            "SKILL.md must reference fixLoopCount threshold",
        )
        self.assertIn(
            "RESEARCH_NOTE_VERIFICATION_FAILED",
            content,
            "SKILL.md must document RESEARCH_NOTE_VERIFICATION_FAILED error code",
        )
        self.assertIn(
            "Recommend-and-Stop",
            content,
            "SKILL.md must mandate Recommend-and-Stop invariant",
        )

    # ------------------------------------------------------------------
    # 2. [GATE-01] Autonomous on-disk research note verification (Exit code 0)
    # ------------------------------------------------------------------

    def test_double_verification_gate_gate_01_autonomous_verification_exit_code_zero(self) -> None:
        """
        [GATE-01]: When Stage 2 reports completion, coordinator executes
        ./scripts/verify-research.sh --validate <note_path>, asserting exit code 0
        before presenting findings to the operator.
        """
        note_path = self._create_valid_research_note("auth_note.md")

        # Direct CLI execution
        proc = subprocess.run(
            [self.VERIFY_SCRIPT, "--validate", note_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"Expected exit code 0, stderr: {proc.stderr}")
        self.assertIn("VALID", proc.stdout)

        # Coordinator gate evaluation simulation
        gate_res = evaluate_double_verification_gate(note_path)
        self.assertTrue(gate_res.valid)
        self.assertEqual(gate_res.exit_code, 0)
        self.assertFalse(gate_res.circuit_breaker_tripped)
        self.assertEqual(gate_res.status_code, "PASS")
        self.assertEqual(gate_res.action, "RECOMMEND_AND_STOP")

    # ------------------------------------------------------------------
    # 3. [ERR-GATE-01] Double-Verification Gate rejection on invalid note
    # ------------------------------------------------------------------

    def test_double_verification_gate_err_gate_01_rejection_on_invalid_note(self) -> None:
        """
        [ERR-GATE-01]: When the note fails verification, gate returns exit code 1,
        logs RESEARCH_NOTE_VERIFICATION_FAILED, and initiates Stage 2 remediation
        when fixLoopCount < 2.
        """
        note_path = self._create_invalid_research_note("broken_note.md")

        # Direct CLI execution
        proc = subprocess.run(
            [self.VERIFY_SCRIPT, "--validate", note_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1, "Expected exit code 1 for invalid note")
        self.assertIn("INVALID", proc.stderr)

        # First failure (fix_loop_count = 0)
        gate_res_0 = evaluate_double_verification_gate(note_path, fix_loop_count=0)
        self.assertFalse(gate_res_0.valid)
        self.assertEqual(gate_res_0.exit_code, 1)
        self.assertFalse(gate_res_0.circuit_breaker_tripped)
        self.assertEqual(gate_res_0.status_code, "RESEARCH_NOTE_VERIFICATION_FAILED")
        self.assertEqual(gate_res_0.action, "RETRY_STAGE2")

        # Second attempt before circuit breaker (fix_loop_count = 1)
        gate_res_1 = evaluate_double_verification_gate(note_path, fix_loop_count=1)
        self.assertFalse(gate_res_1.valid)
        self.assertFalse(gate_res_1.circuit_breaker_tripped)
        self.assertEqual(gate_res_1.status_code, "RESEARCH_NOTE_VERIFICATION_FAILED")
        self.assertEqual(gate_res_1.action, "RETRY_STAGE2")

    # ------------------------------------------------------------------
    # 4. [ERR-GATE-02] Remediation circuit breaker on repeated failure
    # ------------------------------------------------------------------

    def test_double_verification_gate_err_gate_02_circuit_breaker_on_repeated_failure(self) -> None:
        """
        [ERR-GATE-02]: When verification fails a second consecutive time (fixLoopCount >= 2),
        coordinator activates the circuit breaker, halts automated retries, logs
        RESEARCH_CIRCUIT_BREAKER_TRIGGERED, and requests operator guidance under Recommend-and-Stop.
        """
        note_path = self._create_invalid_research_note("circuit_breaker_note.md")

        # Consecutive failure threshold met: fix_loop_count = 2
        gate_res_2 = evaluate_double_verification_gate(note_path, fix_loop_count=2)
        self.assertFalse(gate_res_2.valid)
        self.assertEqual(gate_res_2.exit_code, 1)
        self.assertTrue(
            gate_res_2.circuit_breaker_tripped,
            "Expected circuit breaker to trip when fixLoopCount >= 2",
        )
        self.assertEqual(
            gate_res_2.status_code,
            "RESEARCH_CIRCUIT_BREAKER_TRIGGERED",
            "Expected status RESEARCH_CIRCUIT_BREAKER_TRIGGERED",
        )
        self.assertEqual(
            gate_res_2.action,
            "HALT_CIRCUIT_BREAKER",
            "Expected action HALT_CIRCUIT_BREAKER",
        )

        # Consecutive failure threshold exceeded: fix_loop_count = 3
        gate_res_3 = evaluate_double_verification_gate(note_path, fix_loop_count=3)
        self.assertTrue(gate_res_3.circuit_breaker_tripped)
        self.assertEqual(gate_res_3.status_code, "RESEARCH_CIRCUIT_BREAKER_TRIGGERED")
        self.assertEqual(gate_res_3.action, "HALT_CIRCUIT_BREAKER")

    # ------------------------------------------------------------------
    # 5. [EDGE-GATE-01] Idempotent Double-Verification Gate re-execution
    # ------------------------------------------------------------------

    def test_double_verification_gate_edge_gate_01_idempotent_reexecution(self) -> None:
        """
        [EDGE-GATE-01]: When a previously failing or updated note is repaired in-place,
        re-running the Double-Verification Gate re-evaluates disk HEAD idempotently
        without stale cache interference and exits 0.
        """
        note_path = os.path.join(self.tmp, "idempotent_note.md")

        # Initial broken state
        with open(note_path, "w", encoding="utf-8") as fh:
            fh.write("# Broken\n\nNo required headers.\n")

        res_fail = evaluate_double_verification_gate(note_path, fix_loop_count=0)
        self.assertFalse(res_fail.valid)
        self.assertEqual(res_fail.exit_code, 1)

        # Repaired in-place by Stage 2 remediation
        valid_content = textwrap.dedent("""\
            # Repaired Note

            **Date:** 2026-11-06
            **Target Framework:** Python
            **Status:** Verified

            ## Executive Summary
            Repaired summary.

            ## Technical Findings & Verified Behavior

            ```python
            # [VERIFIED]
            val = 42
            ```

            ## Citation & Evidence Table

            | # | Claim | Primary Source | Exact URL Anchor | Source Tier | Notes |
            | --- | --- | --- | --- | --- | --- |
            | 1 | Python | Python Docs | https://docs.python.org/3/ | Tier 1 | Docs |

            ## Invalidation & Antithesis Audit

            Audited and verified. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Proceed to `/to-spec`.
        """)
        with open(note_path, "w", encoding="utf-8") as fh:
            fh.write(valid_content)

        # Re-run gate idempotently
        res_pass = evaluate_double_verification_gate(note_path, fix_loop_count=1)
        self.assertTrue(res_pass.valid)
        self.assertEqual(res_pass.exit_code, 0)
        self.assertFalse(res_pass.circuit_breaker_tripped)
        self.assertEqual(res_pass.status_code, "PASS")
        self.assertEqual(res_pass.action, "RECOMMEND_AND_STOP")

    # ------------------------------------------------------------------
    # 6. Rejection of missing note path
    # ------------------------------------------------------------------

    def test_double_verification_gate_missing_file_rejection(self) -> None:
        """
        When the note path reported does not exist on disk, Double-Verification Gate
        fails with exit code 1 and cannot pass.
        """
        missing_path = os.path.join(self.tmp, "nonexistent_research_note.md")
        gate_res = evaluate_double_verification_gate(missing_path, fix_loop_count=0)

        self.assertFalse(gate_res.valid)
        self.assertEqual(gate_res.exit_code, 1)
        self.assertIn("FILE_READ_ERROR", gate_res.stderr)


class TestTriggerDGovernance(unittest.TestCase):
    """
    [ORCH-01] / [ORCH-02] / [ERR-ORCH-01] / [EDGE-ORCH-01] acceptance tests for
    Subagent Orchestration Integration and Trigger D Governance.
    """

    REPO_ROOT = Path(__file__).resolve().parent.parent
    TRIGGER_DF_PATH = REPO_ROOT / "rules" / "orchestration" / "trigger-d-f-research-and-spikes.md"
    ORCH_MASTER_PATH = REPO_ROOT / "rules" / "subagent-orchestration.md"
    AGENT_PATH = REPO_ROOT / "agents" / "primary-researcher.md"

    def test_orch_01_trigger_d_activation_and_workflow_resumption(self) -> None:
        """
        [ORCH-01] When an ambiguous external dependency/API decision point is encountered,
        Trigger D automatically pauses discussion, dispatches the two-stage research swarm,
        and resumes the parent workflow with cited empirical findings.
        """
        self.assertTrue(self.TRIGGER_DF_PATH.is_file())
        content = self.TRIGGER_DF_PATH.read_text(encoding="utf-8")
        self.assertIn("[ORCH-01]", content)
        self.assertIn("Two-Stage Ephemeral Boost Swarm", content)
        self.assertIn("Stage 1", content)
        self.assertIn("Thesis Builder", content)
        self.assertIn("Stage 2", content)
        self.assertIn("Adversarial Fact-Checker", content)
        self.assertIn("Three-Tag", content)
        self.assertIn("cited empirical findings", content)

    def test_orch_02_tool_confinement_and_anti_nesting(self) -> None:
        """
        [ORCH-02] Research subagents are provisioned strictly with read-only tools,
        deprived of invoke_subagent, define_subagent, and general production write access.
        """
        self.assertTrue(self.TRIGGER_DF_PATH.is_file())
        content = self.TRIGGER_DF_PATH.read_text(encoding="utf-8")
        self.assertIn("[ORCH-02]", content)
        self.assertIn("read-only", content.lower())
        self.assertIn("recursive", content.lower())

        self.assertTrue(self.AGENT_PATH.is_file())
        agent_text = self.AGENT_PATH.read_text(encoding="utf-8")
        import re
        tools_block = re.search(r"tools:\s*\n((?:\s*-\s*\S+\n)+)", agent_text)
        self.assertIsNotNone(tools_block)
        assert tools_block is not None
        tools = [t.strip("- \n") for t in tools_block.group(1).splitlines() if t.strip()]
        self.assertNotIn("invoke_subagent", tools)
        self.assertNotIn("define_subagent", tools)
        self.assertNotIn("run_command", tools)

    def test_err_orch_01_violation_detection_recursive_subagent(self) -> None:
        """
        [ERR-ORCH-01] Attempting recursive subagent invocation or unauthorized tool access
        is documented and treated as a permission violation.
        """
        content = self.TRIGGER_DF_PATH.read_text(encoding="utf-8")
        self.assertIn("[ERR-ORCH-01]", content)
        self.assertIn("permission violation", content.lower())

    def test_edge_orch_01_timeout_handling_and_teardown(self) -> None:
        """
        [EDGE-ORCH-01] Subagent timeout triggers clean task termination, checks for partial
        buffer in .scratch/research/, and preserves gathered citations.
        """
        content = self.TRIGGER_DF_PATH.read_text(encoding="utf-8")
        self.assertIn("[EDGE-ORCH-01]", content)
        self.assertIn("timeout", content.lower())
        self.assertIn(".scratch/research/", content)


class TestResearchSwarmIntegration(unittest.TestCase):
    """
    [ERR-CLI-01] / [ERR-CLI-02] Comprehensive Swarm Verification and Regression Suite (Ticket 15).

    Verifies end-to-end integration of the mechanical research note validator CLI
    and plugin integrity suite:
      - [ERR-CLI-01]: CLI detection and diagnostic error reporting for missing sections or uncited claims.
      - [ERR-CLI-02]: CLI rejection of unverified untagged code snippets (--strict).
      - [ERR-CLI-03]: CLI rejection on malformed citation table markdown.
      - Malformed frontmatter detection and diagnostic errors.
      - Integrity suite zero regressions across all 25 skills, 8 agents, and plugin rules.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.cli_script = os.path.join(self.repo_root, "scripts", "verify-research.sh")
        self.internal_script = os.path.join(self.repo_root, "scripts", "internal", "verify_research.py")
        self.integrity_script = os.path.join(self.repo_root, "scripts", "verify-plugin-integrity.sh")
        self.validator = ResearchNoteValidator()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_file(self, filename: str, content: str) -> str:
        path = os.path.join(self.tmp, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def test_err_cli_01_missing_invalidation_audit_section(self) -> None:
        """
        [ERR-CLI-01] GIVEN a research note missing '## Invalidation & Antithesis Audit'
        WHEN ./scripts/verify-research.sh --validate <path> is executed
        THEN the validator detects the violation and exits with non-zero exit code 1 with actionable diagnostic messages.
        """
        note = textwrap.dedent("""\
            # Research Note: Missing Audit

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Draft

            ## Executive Summary
            Summary sentence one. Summary sentence two.

            ## Technical Findings & Verified Behavior

            Findings content.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python sys | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Proceed.
        """)
        note_path = self._write_file("missing_audit.md", note)
        proc = subprocess.run(
            [self.cli_script, "--validate", note_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        combined = proc.stderr + proc.stdout
        self.assertTrue(
            "MISSING_REQUIRED_HEADER" in combined or "Invalidation & Antithesis Audit" in combined,
            f"Expected diagnostic error identifying missing Invalidation & Antithesis Audit section, got: {combined}",
        )

    def test_err_cli_01_executive_summary_exceeding_three_sentences(self) -> None:
        """
        [ERR-CLI-01] GIVEN a research note containing an '## Executive Summary' exceeding 3 sentences
        WHEN ./scripts/verify-research.sh --validate <path> is executed
        THEN the validator detects the sentence cap violation and exits with code 1 and actionable diagnostic messages.
        """
        note = textwrap.dedent("""\
            # Research Note: Summary Too Long

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Draft

            ## Executive Summary
            First sentence here. Second sentence follows. Third sentence comes next. Fourth sentence violates the cap!

            ## Technical Findings & Verified Behavior

            Findings content.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python Docs | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            Audit verified. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Proceed.
        """)
        note_path = self._write_file("summary_too_long.md", note)
        proc = subprocess.run(
            [self.cli_script, "--validate", note_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        combined = proc.stderr + proc.stdout
        self.assertTrue(
            "EXECUTIVE_SUMMARY_TOO_LONG" in combined or "<= 3 sentences" in combined,
            f"Expected diagnostic error for Executive Summary exceeding 3 sentences, got: {combined}",
        )

    def test_err_cli_01_uncited_claims_rejection(self) -> None:
        """
        [ERR-CLI-01] GIVEN a research note lacking Tier 1 or Tier 2 citations
        WHEN ./scripts/verify-research.sh --validate <path> is executed
        THEN the validator rejects the note with non-zero exit code 1.
        """
        note = textwrap.dedent("""\
            # Research Note: No Tier 1 or Tier 2 Citations

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Draft

            ## Executive Summary
            Summary sentence one. Summary sentence two.

            ## Technical Findings & Verified Behavior

            Findings content.

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Random blog | Blog Post | https://example.com/blog | Tier 3 |

            ## Invalidation & Antithesis Audit

            Audit notes. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Proceed.
        """)
        note_path = self._write_file("uncited_claims.md", note)
        proc = subprocess.run(
            [self.cli_script, "--validate", note_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        combined = proc.stderr + proc.stdout
        self.assertTrue(
            "NO_TIER1_OR_TIER2_CITATIONS" in combined or "Tier 1 or Tier 2" in combined,
            f"Expected diagnostic error for uncited claims / missing Tier 1/2 citations, got: {combined}",
        )

    def test_err_cli_02_rejection_of_unverified_untagged_code_snippets_strict(self) -> None:
        """
        [ERR-CLI-02] GIVEN a research note containing code blocks without either verified API references
        or mandatory [UNVERIFIED_SNIPPET] / [THEORETICAL] tags
        WHEN ./scripts/verify-research.sh --validate <path> --strict is executed
        THEN the validator rejects the note with exit code 1, reporting UNTAGGED_UNVERIFIED_SNIPPET.
        """
        note = textwrap.dedent("""\
            # Research Note: Untagged Snippet Under Strict

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Draft

            ## Executive Summary
            Summary sentence one. Summary sentence two.

            ## Technical Findings & Verified Behavior

            Untagged unverified third-party snippet:
            ```python
            import unverified_third_party_lib
            unverified_third_party_lib.do_magic()
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            Audit done. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Proceed.
        """)
        note_path = self._write_file("untagged_snippet.md", note)
        proc = subprocess.run(
            [self.cli_script, "--validate", note_path, "--strict"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        combined = proc.stderr + proc.stdout
        self.assertIn(
            "UNTAGGED_UNVERIFIED_SNIPPET",
            combined,
            f"Expected UNTAGGED_UNVERIFIED_SNIPPET error under --strict, got: {combined}",
        )

    def test_err_cli_02_acceptance_of_properly_tagged_snippets_strict(self) -> None:
        """
        [ERR-CLI-02] GIVEN a research note containing code blocks prefixed with [UNVERIFIED_SNIPPET]
        or [THEORETICAL] tags
        WHEN ./scripts/verify-research.sh --validate <path> --strict is executed
        THEN the validator accepts the note and exits with code 0.
        """
        note = textwrap.dedent("""\
            # Research Note: Tagged Snippets Under Strict

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Verified

            ## Executive Summary
            Summary sentence one. Summary sentence two.

            ## Technical Findings & Verified Behavior

            [UNVERIFIED_SNIPPET]
            ```python
            import unverified_third_party_lib
            unverified_third_party_lib.do_magic()
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            Audit done. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Proceed.
        """)
        note_path = self._write_file("tagged_snippet.md", note)
        proc = subprocess.run(
            [self.cli_script, "--validate", note_path, "--strict"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Expected properly tagged snippet to pass --strict with code 0, got {proc.returncode}. stderr: {proc.stderr}",
        )

    def test_malformed_frontmatter_rejection(self) -> None:
        """
        Verify that research notes with missing or malformed frontmatter metadata
        are detected and rejected with actionable diagnostic errors.
        """
        note_missing_keys = textwrap.dedent("""\
            # Research Note: Missing Frontmatter

            ## Executive Summary
            Summary sentence one. Summary sentence two.

            ## Technical Findings & Verified Behavior

            Verified Python code:
            ```python
            import sys
            _ = sys.version
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python | Python Docs | https://docs.python.org/3/ | Tier 1 |

            ## Invalidation & Antithesis Audit

            Audit done. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Proceed.
        """)
        note_path = self._write_file("missing_frontmatter.md", note_missing_keys)
        res = self.validator.validate_schema(note_path)
        self.assertFalse(res.valid)
        error_codes = [e.code for e in res.errors]
        self.assertIn("INVALID_FRONTMATTER", error_codes)

    def test_err_cli_03_malformed_citation_table_rejection(self) -> None:
        """
        [ERR-CLI-03] GIVEN a research note with invalid table syntax (missing pipe delimiters or separator row)
        WHEN ./scripts/verify-research.sh --validate <path> is executed
        THEN the CLI exits with non-zero exit code 1, reporting MALFORMED_CITATION_TABLE.
        """
        note = textwrap.dedent("""\
            # Research Note: Broken Table

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Draft

            ## Executive Summary
            Summary sentence one. Summary sentence two.

            ## Technical Findings & Verified Behavior

            Findings content.

            ## Citation & Evidence Table

            not a valid markdown table at all

            ## Invalidation & Antithesis Audit

            Audit done. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Proceed.
        """)
        note_path = self._write_file("broken_table.md", note)
        proc = subprocess.run(
            [self.cli_script, "--validate", note_path],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        combined = proc.stderr + proc.stdout
        self.assertIn("MALFORMED_CITATION_TABLE", combined)

    def test_plugin_integrity_suite_integration(self) -> None:
        """
        [CLI-02] Verify that ./scripts/verify-plugin-integrity.sh passes with exit code 0,
        confirming 100% compliance across all 25 skills, 8 agents, and plugin rules.
        """
        proc = subprocess.run(
            [self.integrity_script, "--skip-routing"],
            capture_output=True,
            text=True,
            cwd=self.repo_root,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Plugin integrity validator failed with exit code {proc.returncode}.\nstdout: {proc.stdout}\nstderr: {proc.stderr}",
        )
        self.assertIn("CLEAN — All integrity invariants passed", proc.stdout)


class TestSpecConformanceRemediation(unittest.TestCase):
    """
    Automated regression tests covering the 7 reviewed Tripartite Spec Conformance scenarios:
      - [ERR-SWARM-03] Cross-stage subagent conversation reuse prohibition ([EPHM-02])
      - [EDGE-SWARM-01] Stage 1 contradictory source deadlock escalation
      - [ERR-SWARM-04] Graceful disk write failure handling on protected scratch partition
      - [EDGE-SWARM-02] Concurrent swarm isolation and unique staging buffer locking
      - [ERR-NOTE-01] Strict ban on untrusted Tier 3 secondary sources without Tier 1 verification
      - [EDGE-NOTE-01] Slug collision prevention and incremental research note versioning
      - [ERR-PROV-02] Discovery provider network timeout and transient retry backoff
    """

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="test_remediation_")
        self.repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.skill_path = os.path.join(self.repo_root, "skills", "research", "SKILL.md")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_err_swarm_03_cross_stage_conversation_reuse_prohibited(self) -> None:
        """[ERR-SWARM-03] Enforce strict prohibition of cross-stage conversation reuse ([EPHM-02])."""
        # Same conversation ID across stages is rejected
        res = validate_swarm_conversation_isolation("conv-stage1-xyz", "conv-stage1-xyz")
        self.assertFalse(res.valid)
        error_codes = [e.code for e in res.errors]
        self.assertIn("EPHM-02_CONVERSATION_REUSE_DETECTED", error_codes)

        # Distinct conversation IDs pass
        res_ok = validate_swarm_conversation_isolation("conv-stage1-xyz", "conv-stage2-abc")
        self.assertTrue(res_ok.valid)

        # Empty conversation IDs are rejected
        res_empty = validate_swarm_conversation_isolation("", "conv-stage2-abc")
        self.assertFalse(res_empty.valid)

        # Invariant codified in skills/research/SKILL.md
        with open(self.skill_path, encoding="utf-8") as fh:
            skill_text = fh.read()
        self.assertIn("EPHM-02", skill_text)
        self.assertIn("send_message", skill_text)

    def test_edge_swarm_01_contradictory_sources_deadlock_and_medium_confidence(self) -> None:
        """[EDGE-SWARM-01] Assert targeted adversarial cross-check and Medium confidence annotation on conflicting primary sources."""
        # Note with conflicting sources but lacking divergence documentation
        note_missing_divergence = textwrap.dedent("""\
            # Research Note: Contradictory API Probe
            **Date:** 2026-11-06
            **Target Framework:** Node.js
            **Status:** Verified
            ## Executive Summary
            Contradictory findings observed between official docs.
            ## Technical Findings & Verified Behavior
            Conflicting source behavior observed across v18 and v20.
            ## Citation & Evidence Table
            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | API behavior | Node Docs | https://nodejs.org/api/fs.html | Tier 1 |
            ## Invalidation & Antithesis Audit
            Standard checks run cleanly. [GROUNDED]
            ## Caveats, Constraints & Breaking Changes
            Confidence: Medium
            ## Recommended Next Step
            Proceed to prototype.
        """)
        res_missing_div = validate_contradictory_sources_audit(note_missing_divergence)
        self.assertFalse(res_missing_div.valid)
        self.assertIn("CONTRADICTORY_SOURCE_AUDIT_MISSING", [e.code for e in res_missing_div.errors])

        # Note with conflicting sources and divergence documented but missing Medium confidence
        note_missing_conf = textwrap.dedent("""\
            # Research Note: Contradictory API Probe
            **Date:** 2026-11-06
            **Target Framework:** Node.js
            **Status:** Verified
            ## Executive Summary
            Contradictory findings observed between official docs.
            ## Technical Findings & Verified Behavior
            Conflicting source behavior observed across v18 and v20.
            ## Citation & Evidence Table
            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | API behavior | Node Docs | https://nodejs.org/api/fs.html | Tier 1 |
            ## Invalidation & Antithesis Audit
            Divergence between vendor docs and GitHub issue tracker identified.
            ## Caveats, Constraints & Breaking Changes
            High confidence.
            ## Recommended Next Step
            Proceed to prototype.
        """)
        res_missing_conf = validate_contradictory_sources_audit(note_missing_conf)
        self.assertFalse(res_missing_conf.valid)
        self.assertIn("CONTRADICTORY_SOURCE_MEDIUM_CONFIDENCE_MISSING", [e.code for e in res_missing_conf.errors])

        # Note with both divergence and Medium confidence passes
        note_valid_divergence = textwrap.dedent("""\
            # Research Note: Contradictory API Probe
            **Date:** 2026-11-06
            **Target Framework:** Node.js
            **Status:** Verified
            ## Executive Summary
            Contradictory findings observed between official docs.
            ## Technical Findings & Verified Behavior
            Conflicting source behavior observed across v18 and v20.
            ## Citation & Evidence Table
            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | API behavior | Node Docs | https://nodejs.org/api/fs.html | Tier 1 |
            ## Invalidation & Antithesis Audit
            Divergence between vendor docs and GitHub issue tracker identified.
            ## Caveats, Constraints & Breaking Changes
            Confidence: Medium (requires verification in isolated prototype).
            ## Recommended Next Step
            Proceed to prototype.
        """)
        res_ok = validate_contradictory_sources_audit(note_valid_divergence)
        self.assertTrue(res_ok.valid)

    def test_err_swarm_04_graceful_disk_write_failure_handling(self) -> None:
        """[ERR-SWARM-04] Catch filesystem write failures gracefully, logging SCRATCH_WRITE_ERROR without crashing."""
        # Test normal write succeeds
        valid_path = os.path.join(self.tmp, "sub", "buffer.stage1.md")
        ok, err = safe_write_research_buffer(valid_path, "sample thesis content")
        self.assertTrue(ok)
        self.assertIsNone(err)
        self.assertTrue(os.path.isfile(valid_path))

        # Test write to invalid destination (directory existing as file path)
        conflict_dir = os.path.join(self.tmp, "conflict")
        os.makedirs(conflict_dir, exist_ok=True)
        ok_fail, err_fail = safe_write_research_buffer(conflict_dir, "content")
        self.assertFalse(ok_fail)
        self.assertIsNotNone(err_fail)
        assert err_fail is not None
        self.assertIn("SCRATCH_WRITE_ERROR", err_fail)

    def test_edge_swarm_02_concurrent_swarm_isolation_and_atomic_locking(self) -> None:
        """[EDGE-SWARM-02] Assert slug-scoped buffer names and atomic replacement for concurrent swarm execution."""
        slug = "cache-revalidation"
        buf1 = resolve_stage1_buffer_path(slug, self.tmp, conversation_id="conv-session-1")
        buf2 = resolve_stage1_buffer_path(slug, self.tmp, conversation_id="conv-session-2")
        buf_default = resolve_stage1_buffer_path(slug, self.tmp)

        self.assertNotEqual(buf1, buf2)
        self.assertTrue(str(buf1).endswith("cache-revalidation-conv-session-1.stage1.md"))
        self.assertTrue(str(buf2).endswith("cache-revalidation-conv-session-2.stage1.md"))
        self.assertTrue(str(buf_default).endswith("cache-revalidation.stage1.md"))

        # Atomic replacement writes cleanly
        target_file = os.path.join(self.tmp, "note.md")
        atomic_write_research_note(target_file, "final content line")
        self.assertTrue(os.path.isfile(target_file))
        with open(target_file, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "final content line")

    def test_err_note_01_tier3_secondary_sources_quarantined_under_caveats(self) -> None:
        """[ERR-NOTE-01] Reject untrusted Tier 3 secondary sources cited as authoritative proof."""
        validator = ResearchNoteValidator()
        note_with_tier3 = textwrap.dedent("""\
            # Research Note: Redis Pipeline Performance
            **Date:** 2026-11-06
            **Target Framework:** Redis
            **Status:** Verified
            ## Executive Summary
            Pipelining commands reduces roundtrip latency. Verified via official documentation.
            ## Technical Findings & Verified Behavior
            Pipelining buffers client requests before flushing.
            ## Citation & Evidence Table
            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Pipelining latency | Redis Tutorial | https://medium.com/some-blog | Tier 3 |
            ## Invalidation & Antithesis Audit
            Evaluated against official Redis specification. [GROUNDED]
            ## Caveats, Constraints & Breaking Changes
            None.
            ## Recommended Next Step
            Run /to-spec.
        """)
        note_path = os.path.join(self.tmp, "tier3_note.md")
        with open(note_path, "w", encoding="utf-8") as fh:
            fh.write(note_with_tier3)

        res = validator.validate_schema(note_path)
        self.assertFalse(res.valid)
        error_codes = [e.code for e in res.errors]
        self.assertIn("UNTRUSTED_TIER3_CITATION", error_codes)

    def test_edge_note_01_slug_collision_prevention_and_incremental_versioning(self) -> None:
        """[EDGE-NOTE-01] Slug collision resolution creates incremental revisions or archives existing note."""
        slug = "auth-tokens"
        base_dir = Path(self.tmp) / "research"
        base_dir.mkdir(parents=True, exist_ok=True)
        orig_file = base_dir / f"{slug}.md"
        orig_file.write_text("v1 content", encoding="utf-8")

        # Incremental versioning generates -v2.md
        cand_path, orig_ref = resolve_incremental_research_note_path(slug, base_dir, archive_existing=False)
        self.assertEqual(cand_path, base_dir / f"{slug}-v2.md")
        self.assertEqual(orig_ref, orig_file)
        self.assertTrue(orig_file.is_file(), "Original file must not be modified or overwritten")

        # Archive mode archives existing file to archive/
        target_path, archived_ref = resolve_incremental_research_note_path(slug, base_dir, archive_existing=True)
        self.assertEqual(target_path, orig_file)
        self.assertIsNotNone(archived_ref)
        assert archived_ref is not None
        self.assertTrue(archived_ref.is_file(), "Archived file must exist on disk")
        self.assertIn("archive", str(archived_ref))

    def test_err_prov_02_network_timeout_and_exponential_backoff(self) -> None:
        """[ERR-PROV-02] Execute network retry with exponential backoff on transient connection failures."""
        call_count = 0
        sleep_delays: list[float] = []

        def mock_sleep(delay: float) -> None:
            sleep_delays.append(delay)

        def failing_search(query: str) -> list[SearchResult]:
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise TimeoutError("Simulated connection timeout (10s)")
            return [SearchResult(url="https://docs.python.org/3/", title="Python Docs", content="Docs", tier=1)]

        # Fails twice, succeeds on 3rd attempt (after 2 retries)
        results = execute_with_network_retry(
            failing_search,
            "python sys",
            max_retries=2,
            backoff_delays=(0.01, 0.02),
            sleep_fn=mock_sleep,
        )
        self.assertEqual(len(results), 1)
        self.assertEqual(call_count, 3)
        self.assertEqual(sleep_delays, [0.01, 0.02])

        # Persistent failure: retries 2 times and returns empty list without crashing
        call_count_persistent = 0

        def persistent_failing_search(query: str) -> list[SearchResult]:
            nonlocal call_count_persistent
            call_count_persistent += 1
            raise TimeoutError("Persistent connection failure")

        with self.assertLogs("scripts.internal.search_provider", level="ERROR") as log_cm:
            results_fail = execute_with_network_retry(
                persistent_failing_search,
                "unreachable query",
                max_retries=2,
                backoff_delays=(0.01, 0.02),
                sleep_fn=mock_sleep,
            )
        self.assertEqual(results_fail, [])
        self.assertEqual(call_count_persistent, 3)
        self.assertTrue(any("NETWORK_DISCOVERY_TIMEOUT" in msg for msg in log_cm.output))

        # NativeSearchProvider integrates retry seamlessly
        native = NativeSearchProvider(
            cache_dir=self.tmp,
            native_search=failing_search,
            sleep_fn=mock_sleep,
        )
        call_count = 2  # Will succeed on first call inside NativeSearchProvider
        res_native = native.search("test retry query")
        self.assertEqual(len(res_native), 1)


if __name__ == "__main__":
    unittest.main()




