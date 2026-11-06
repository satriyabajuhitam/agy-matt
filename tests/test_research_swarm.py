"""
tests/test_research_swarm.py

Behavior-level tests for the ResearchNoteValidator and NativeSearchProvider.
Tests exercise real on-disk fixtures via tempfile — no internal mocking.
"""
import json
import os
import shutil
import sys
import tempfile
import textwrap
import unittest

# Ensure repo root is importable when run via `python3 -m unittest`
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.internal.verify_research import ResearchNoteValidator  # noqa: E402
from scripts.internal.search_provider import (  # noqa: E402
    NativeSearchProvider,
    SearchResult,
    filter_by_tier,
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


if __name__ == "__main__":
    unittest.main()
