"""
scripts/internal/verify_research.py

Zero-dependency research note validation engine.

Validates on-disk research notes for:
  - Presence of required section headers
  - Well-formed pipe-delimited Citation & Evidence Table (>= 1 row, valid URLs)
  - Presence of at least one snippet grounding marker ([VERIFIED] / [GROUNDED])

CLI usage:
  python3 scripts/internal/verify_research.py <path-to-note.md>
  Exits 0 on success, 1 on validation failure.
"""
from __future__ import annotations

import argparse
import ast
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_INTERNAL_DIR = Path(__file__).resolve().parent
if str(_INTERNAL_DIR) not in sys.path:
    sys.path.insert(0, str(_INTERNAL_DIR))

try:
    import tomllib  # Python 3.11+
except ImportError:
    tomllib = None  # type: ignore[assignment]
import urllib.parse
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Domain types
# ---------------------------------------------------------------------------


@dataclass
class ValidationError:
    """A single structured validation error with optional line number."""

    code: str  # e.g. "MALFORMED_CITATION_TABLE", "MISSING_REQUIRED_HEADER"
    message: str
    line_number: int | None = None


@dataclass
class ValidationResult:
    """Aggregated result of validating one research note."""

    valid: bool
    errors: list[ValidationError] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    escalation_recommended: bool = False


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

REQUIRED_HEADERS: list[str] = [
    "## Citation & Evidence Table",
    "## Invalidation & Antithesis Audit",
]

# Full set of mandatory section headers for the Bounded Citation Note schema.
# These are checked by validate_schema() (the strict seam introduced in ticket 02).
SCHEMA_REQUIRED_HEADERS: list[str] = [
    "## Executive Summary",
    "## Technical Findings & Verified Behavior",
    "## Citation & Evidence Table",
    "## Invalidation & Antithesis Audit",
    "## Caveats, Constraints & Breaking Changes",
    "## Recommended Next Step",
]

# Mandatory column headers that every Citation & Evidence Table row header must contain.
REQUIRED_CITATION_COLUMNS: tuple[str, ...] = (
    "Claim",
    "Primary Source",
    "Exact URL Anchor",
    "Source Tier",
)

# Frontmatter metadata keys that must appear after the top-level # header.
REQUIRED_FRONTMATTER_KEYS: tuple[str, ...] = ("Date", "Target Framework", "Status")

_GROUNDING_MARKERS: tuple[str, ...] = ("[VERIFIED]", "[GROUNDED]", "[UNVERIFIED_SNIPPET]", "[THEORETICAL]")



# ---------------------------------------------------------------------------
# Internal parsing helpers
# ---------------------------------------------------------------------------


def _is_separator_row(row: str) -> bool:
    """Return True if *row* is a markdown table separator (e.g. `| --- | --- |`)."""
    stripped = row.strip().strip("|").strip()
    if not stripped:
        return False
    return all(cell.strip().replace("-", "").replace(" ", "") == "" for cell in stripped.split("|"))


def _is_valid_url(text: str) -> bool:
    """Return True when *text* is an absolute http/https URL parseable by stdlib."""
    try:
        result = urllib.parse.urlparse(text.strip())
        return result.scheme in ("http", "https") and bool(result.netloc)
    except ValueError:
        return False


def _extract_section_body(lines: list[str], header: str) -> list[tuple[int, str]]:
    """
    Return lines (1-indexed line_number, content) belonging to the section
    that starts with *header*, up to (but not including) the next ``## `` heading.
    """
    in_section = False
    body: list[tuple[int, str]] = []
    for lineno, line in enumerate(lines, start=1):
        if line.startswith(header):
            in_section = True
            continue
        if in_section:
            if line.startswith("## ") and not line.startswith(header):
                break
            body.append((lineno, line))
    return body


# ---------------------------------------------------------------------------
# Core validator
# ---------------------------------------------------------------------------


class ResearchNoteValidator:
    """Validates a research note markdown file against schema rules."""

    def validate(self, file_path: str) -> ValidationResult:
        """Read *file_path* from disk and return a :class:`ValidationResult`."""
        try:
            with open(file_path, encoding="utf-8") as fh:
                raw = fh.read()
        except OSError as exc:
            return ValidationResult(
                valid=False,
                errors=[
                    ValidationError(
                        code="FILE_READ_ERROR",
                        message=f"Cannot read file: {exc}",
                    )
                ],
            )

        lines = raw.splitlines()
        errors: list[ValidationError] = []
        warnings: list[str] = []

        self._check_required_headers(lines, errors)
        self._check_citation_table(lines, errors, warnings)

        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    # ------------------------------------------------------------------
    # Private checks
    # ------------------------------------------------------------------

    def _check_required_headers(
        self, lines: list[str], errors: list[ValidationError]
    ) -> None:
        """Verify every entry in REQUIRED_HEADERS is present in the note."""
        present = {line.strip() for line in lines}
        for header in REQUIRED_HEADERS:
            if header not in present:
                errors.append(
                    ValidationError(
                        code="MISSING_REQUIRED_HEADER",
                        message=f"Required section not found: '{header}'",
                    )
                )

    def _check_citation_table(
        self,
        lines: list[str],
        errors: list[ValidationError],
        warnings: list[str],
    ) -> None:
        """
        Parse the Citation & Evidence Table section.

        Rules:
          1. Must contain at least one pipe-delimited header row.
          2. Must contain a separator row (| --- | --- |).
          3. Must contain at least one data row with a valid URL.
        If the section header itself is absent, skip (already caught by
        _check_required_headers).
        """
        citation_header = "## Citation & Evidence Table"
        # Locate the section header line number
        header_lineno: int | None = None
        for idx, line in enumerate(lines, start=1):
            if line.strip() == citation_header:
                header_lineno = idx
                break

        if header_lineno is None:
            # Already reported as MISSING_REQUIRED_HEADER; nothing more to do.
            return

        body = _extract_section_body(lines, citation_header)

        # Collect only pipe-delimited rows
        pipe_rows: list[tuple[int, str]] = [
            (lineno, line) for lineno, line in body if "|" in line
        ]

        if not pipe_rows:
            errors.append(
                ValidationError(
                    code="MALFORMED_CITATION_TABLE",
                    message=(
                        "Citation & Evidence Table contains no pipe-delimited rows. "
                        "Expected format: | # | Source | URL | Tier | Notes |"
                    ),
                    line_number=header_lineno,
                )
            )
            return

        # Expect at least: header row, separator row, 1+ data rows
        has_separator = any(_is_separator_row(row) for _, row in pipe_rows)
        if not has_separator:
            errors.append(
                ValidationError(
                    code="MALFORMED_CITATION_TABLE",
                    message=(
                        "Citation & Evidence Table is missing separator row. "
                        "Expected a row like: | --- | --- | --- |"
                    ),
                    line_number=header_lineno,
                )
            )
            return

        # Data rows = pipe rows that are not separator rows and not the header
        # (heuristic: skip the first pipe row as the header, skip separator rows)
        non_separator_rows = [
            (lineno, row)
            for lineno, row in pipe_rows
            if not _is_separator_row(row)
        ]
        # The first non-separator row is the header; data rows follow
        data_rows = non_separator_rows[1:]

        if not data_rows:
            errors.append(
                ValidationError(
                    code="NO_CITATIONS",
                    message="Citation & Evidence Table has no data rows (at least 1 required).",
                    line_number=header_lineno,
                )
            )
            return

        # Validate that at least one data row contains a valid URL
        valid_url_found = False
        for lineno, row in data_rows:
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            for cell in cells:
                if _is_valid_url(cell):
                    valid_url_found = True
                    break
            if valid_url_found:
                break

        if not valid_url_found:
            errors.append(
                ValidationError(
                    code="MALFORMED_CITATION_TABLE",
                    message=(
                        "No valid http/https URL found in Citation & Evidence Table data rows."
                    ),
                    line_number=header_lineno,
                )
            )

    # ------------------------------------------------------------------
    # Schema validator (Ticket 02 seam) — validate_schema
    # ------------------------------------------------------------------

    def validate_schema(self, file_path: str) -> ValidationResult:
        """
        Strict Bounded Citation Note schema validation.

        Checks all mandatory structural invariants beyond the base validator:
          - Top-level ``# Research Note: <Topic>`` header (MISSING_RESEARCH_NOTE_HEADER)
          - Frontmatter metadata block with Date, Target Framework, Status keys (INVALID_FRONTMATTER)
          - Executive Summary capped at <= 3 sentences (EXECUTIVE_SUMMARY_TOO_LONG)
          - All SCHEMA_REQUIRED_HEADERS present and non-empty (MISSING_REQUIRED_HEADER / EMPTY_REQUIRED_SECTION)
          - Citation & Evidence Table structure, data rows and URLs (MALFORMED_CITATION_TABLE / NO_CITATIONS)
          - Citation & Evidence Table contains all mandatory column headers (SCHEMA_VIOLATION_MISSING_COLUMNS)
          - Citation & Evidence Table contains at least one Tier 1 or Tier 2 source (NO_TIER1_OR_TIER2_CITATIONS)
        """
        try:
            with open(file_path, encoding="utf-8") as fh:
                raw = fh.read()
        except OSError as exc:
            return ValidationResult(
                valid=False,
                errors=[
                    ValidationError(
                        code="FILE_READ_ERROR",
                        message=f"Cannot read file: {exc}",
                    )
                ],
            )

        lines = raw.splitlines()
        errors: list[ValidationError] = []
        warnings: list[str] = []

        self._check_research_note_header(lines, errors)
        self._check_frontmatter(lines, errors)
        self._check_executive_summary_cap(lines, errors)
        self._check_schema_required_headers(lines, errors)
        self._check_citation_table(lines, errors, warnings)
        self._check_citation_table_columns(lines, errors)
        self._check_tier1_or_tier2_citations(lines, errors)

        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    def _check_research_note_header(
        self, lines: list[str], errors: list[ValidationError]
    ) -> None:
        """Verify the first non-empty line is '# Research Note: <Topic>'."""
        for lineno, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("# Research Note:"):
                topic = stripped[len("# Research Note:"):].strip()
                if topic:
                    return  # Valid top-level header found
            # First non-empty line is NOT the expected header
            errors.append(
                ValidationError(
                    code="MISSING_RESEARCH_NOTE_HEADER",
                    message=(
                        f"Top-level header must be '# Research Note: <Topic>' "
                        f"but found: '{stripped}'"
                    ),
                    line_number=lineno,
                )
            )
            return
        # File is empty or has no non-empty lines
        errors.append(
            ValidationError(
                code="MISSING_RESEARCH_NOTE_HEADER",
                message="Document is empty or has no top-level '# Research Note: <Topic>' header.",
                line_number=1,
            )
        )

    def _check_frontmatter(
        self, lines: list[str], errors: list[ValidationError]
    ) -> None:
        """
        Verify that frontmatter metadata keys (Date, Target Framework, Status) appear
        as bold key-value lines (``**Key:** value``) in the lines immediately after
        the top-level header, before the first ``## `` section heading.
        """
        # Collect lines between the # header and the first ## heading
        in_preamble = False
        header_lineno: int | None = None
        preamble_lines: list[tuple[int, str]] = []
        for lineno, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not in_preamble:
                if stripped.startswith("# "):
                    in_preamble = True
                    header_lineno = lineno
                continue
            if stripped.startswith("## "):
                break
            if stripped:
                preamble_lines.append((lineno, stripped))

        found_valid_keys: set[str] = set()
        for lineno, text in preamble_lines:
            clean = text.lstrip(">").strip()
            key: str | None = None
            val: str = ""
            if clean.startswith("**"):
                if ":**" in clean:
                    key = clean[2:clean.index(":**")].strip()
                    val = clean[clean.index(":**") + 3:].strip()
                elif "**:" in clean:
                    key = clean[2:clean.index("**:")].strip()
                    val = clean[clean.index("**:") + 3:].strip()
            elif ":" in clean:
                parts = clean.split(":", 1)
                key = parts[0].strip()
                val = parts[1].strip()

            if key is not None:
                # Canonicalize key if it starts with "Target Framework"
                if key.lower().startswith("target framework"):
                    key = "Target Framework"
                for req_key in REQUIRED_FRONTMATTER_KEYS:
                    if key.lower() == req_key.lower():
                        key = req_key
                        break

                if key in REQUIRED_FRONTMATTER_KEYS:
                    if not val:
                        errors.append(
                            ValidationError(
                                code="INVALID_FRONTMATTER",
                                message=f"Frontmatter key '{key}' has an empty value.",
                                line_number=lineno,
                            )
                        )
                    else:
                        found_valid_keys.add(key)

        missing = [k for k in REQUIRED_FRONTMATTER_KEYS if k not in found_valid_keys]
        if missing:
            first_preamble_lineno = (
                preamble_lines[0][0]
                if preamble_lines
                else ((header_lineno + 1) if header_lineno is not None else 1)
            )
            errors.append(
                ValidationError(
                    code="INVALID_FRONTMATTER",
                    message=(
                        f"Frontmatter metadata block is missing required keys: {missing}. "
                        f"Expected bold key-value lines like '**Date:** 2026-01-01' "
                        f"between the top-level header and first ## section."
                    ),
                    line_number=first_preamble_lineno,
                )
            )

    def _check_executive_summary_cap(
        self, lines: list[str], errors: list[ValidationError]
    ) -> None:
        """Reject the note if the Executive Summary section exceeds 3 sentences."""
        body = _extract_section_body(lines, "## Executive Summary")
        # Collect non-empty text lines in the summary body (exclude blank lines)
        text_content = " ".join(
            line for _, line in body if line.strip() and not line.startswith("## ")
        )
        if not text_content:
            return  # Empty summary is caught by _check_schema_required_headers

        # Count sentence-terminating punctuation: ., !, ?
        import re as _re
        sentences = _re.split(r"(?<=[.!?])\s+", text_content.strip())
        # Filter out empty strings from split artifacts
        sentences = [s for s in sentences if s.strip()]
        if len(sentences) > 3:
            # Find the line number of the ## Executive Summary header
            header_lineno: int | None = None
            for lineno, line in enumerate(lines, start=1):
                if line.strip() == "## Executive Summary":
                    header_lineno = lineno
                    break
            errors.append(
                ValidationError(
                    code="EXECUTIVE_SUMMARY_TOO_LONG",
                    message=(
                        f"Executive Summary must be <= 3 sentences but found {len(sentences)}. "
                        f"Condense to 3 or fewer concise sentences."
                    ),
                    line_number=header_lineno,
                )
            )

    def _check_schema_required_headers(
        self, lines: list[str], errors: list[ValidationError]
    ) -> None:
        """Verify every entry in SCHEMA_REQUIRED_HEADERS is present and non-empty in the note."""
        present_headers: dict[str, int] = {}
        for lineno, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped in SCHEMA_REQUIRED_HEADERS and stripped not in present_headers:
                present_headers[stripped] = lineno

        for header in SCHEMA_REQUIRED_HEADERS:
            if header not in present_headers:
                errors.append(
                    ValidationError(
                        code="MISSING_REQUIRED_HEADER",
                        message=f"Required section not found: '{header}'",
                    )
                )
            else:
                body = _extract_section_body(lines, header)
                content_lines = [
                    line.strip()
                    for _, line in body
                    if line.strip() and not line.strip().startswith("## ")
                ]
                if not content_lines:
                    errors.append(
                        ValidationError(
                            code="EMPTY_REQUIRED_SECTION",
                            message=f"Required section '{header}' is present but empty. Content is required.",
                            line_number=present_headers[header],
                        )
                    )

    def _check_citation_table_columns(
        self,
        lines: list[str],
        errors: list[ValidationError],
    ) -> None:
        """
        Verify that the Citation & Evidence Table header row contains all
        mandatory column names defined in REQUIRED_CITATION_COLUMNS.
        """
        citation_header = "## Citation & Evidence Table"
        header_lineno: int | None = None
        for idx, line in enumerate(lines, start=1):
            if line.strip() == citation_header:
                header_lineno = idx
                break

        if header_lineno is None:
            # Already caught by _check_schema_required_headers; skip redundant error.
            return

        body = _extract_section_body(lines, citation_header)
        # Find the first pipe-delimited row — that is the column header row.
        for lineno, row in body:
            if "|" not in row or _is_separator_row(row):
                continue
            # This is the header row; check column names.
            columns_text = row.lower()
            missing_columns = [
                col for col in REQUIRED_CITATION_COLUMNS
                if col.lower() not in columns_text
            ]
            if missing_columns:
                errors.append(
                    ValidationError(
                        code="SCHEMA_VIOLATION_MISSING_COLUMNS",
                        message=(
                            f"Citation & Evidence Table is missing mandatory column(s): "
                            f"{missing_columns}. "
                            f"Required columns: {list(REQUIRED_CITATION_COLUMNS)}"
                        ),
                        line_number=lineno,
                    )
                )
            return  # Only check the first (header) row

    def _check_tier1_or_tier2_citations(
        self, lines: list[str], errors: list[ValidationError]
    ) -> None:
        """Verify that Citation & Evidence Table has at least one Tier 1 or Tier 2 citation."""
        citation_header = "## Citation & Evidence Table"
        header_lineno: int | None = None
        for idx, line in enumerate(lines, start=1):
            if line.strip() == citation_header:
                header_lineno = idx
                break

        if header_lineno is None:
            return

        body = _extract_section_body(lines, citation_header)
        pipe_rows = [(lineno, line) for lineno, line in body if "|" in line]
        non_separator_rows = [
            (lineno, row) for lineno, row in pipe_rows if not _is_separator_row(row)
        ]
        data_rows = non_separator_rows[1:]
        if not data_rows:
            return  # Handled by _check_citation_table

        has_tier1_or_tier2 = False
        for lineno, row in data_rows:
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            for cell in cells:
                c_lower = cell.lower()
                if (
                    "tier 3" in c_lower
                    or "tier3" in c_lower
                ):
                    errors.append(
                        ValidationError(
                            code="UNTRUSTED_TIER3_CITATION",
                            message=(
                                "Tier 3 secondary source cited in Citation & Evidence Table without authoritative "
                                "Tier 1/Tier 2 proof ([ERR-NOTE-01]). Untrusted claims must be downgraded and documented under Caveats."
                            ),
                            line_number=lineno,
                        )
                    )
                if (
                    "tier 1" in c_lower
                    or "tier 2" in c_lower
                    or "tier1" in c_lower
                    or "tier2" in c_lower
                ):
                    has_tier1_or_tier2 = True
                if _is_valid_url(cell):
                    try:
                        from scripts.internal.search_provider import _classify_url
                        if _classify_url(cell) in (1, 2):
                            has_tier1_or_tier2 = True
                    except ImportError:
                        pass

        if not has_tier1_or_tier2:
            errors.append(
                ValidationError(
                    code="NO_TIER1_OR_TIER2_CITATIONS",
                    message="Citation & Evidence Table must contain at least one Tier 1 or Tier 2 citation.",
                    line_number=header_lineno,
                )
            )

    # ------------------------------------------------------------------
    # Snippet validation gate (Ticket 03 seam) — validate_snippets
    # ------------------------------------------------------------------

    def validate_snippets(self, file_path: str) -> ValidationResult:
        """
        Validate code snippets within a research note markdown file.

        Enforces:
          - Valid markdown code fence delimiters (ERR-SNIP-02, MALFORMED_CODE_FENCE)
          - Supported languages (python, typescript, javascript, go, rust) checked for syntax (SNIP-01)
          - Unverified or theoretical snippets must have [UNVERIFIED_SNIPPET] or [THEORETICAL] tag (SNIP-02)
        """
        try:
            with open(file_path, encoding="utf-8") as fh:
                raw = fh.read()
        except OSError as exc:
            return ValidationResult(
                valid=False,
                errors=[
                    ValidationError(
                        code="FILE_READ_ERROR",
                        message=f"Cannot read file: {exc}",
                    )
                ],
            )

        lines = raw.splitlines()
        errors: list[ValidationError] = []
        warnings: list[str] = []

        # First extract code blocks
        blocks, fence_errors = self._extract_code_blocks(lines)
        errors.extend(fence_errors)

        # Check citation table claims to see if verified APIs are backed by Tier 1 citations
        has_tier1_citations = self._has_tier1_citations(lines)

        for block in blocks:
            self._validate_single_block(
                block=block,
                lines=lines,
                errors=errors,
                has_tier1_citations=has_tier1_citations,
            )

        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    def _has_tier1_citations(self, lines: list[str]) -> bool:
        """Return True if Citation & Evidence Table has at least one Tier 1 source."""
        citation_header = "## Citation & Evidence Table"
        body = _extract_section_body(lines, citation_header)
        pipe_rows = [(lineno, line) for lineno, line in body if "|" in line]
        non_separator_rows = [
            (lineno, row) for lineno, row in pipe_rows if not _is_separator_row(row)
        ]
        data_rows = non_separator_rows[1:]
        for _, row in data_rows:
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            for cell in cells:
                c_lower = cell.lower()
                if "tier 1" in c_lower or "tier1" in c_lower:
                    return True
        return False

    def _extract_code_blocks(
        self, lines: list[str]
    ) -> tuple[list[dict[str, object]], list[ValidationError]]:
        """
        Extract code blocks from markdown lines.
        Returns extracted blocks and any MALFORMED_CODE_FENCE errors.
        """
        blocks: list[dict[str, object]] = []
        errors: list[ValidationError] = []

        in_block = False
        start_lineno: int = 0
        lang: str = ""
        fence_char: str = ""
        fence_len: int = 0
        code_lines: list[str] = []
        current_section: str = ""

        for lineno, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("## "):
                current_section = stripped

            if not in_block:
                short_match = re.match(r"^`{1,2}([a-zA-Z0-9_-]+)\s*$", stripped)
                if short_match:
                    errors.append(
                        ValidationError(
                            code="MALFORMED_CODE_FENCE",
                            message=f"Malformed code fence at line {lineno}: expected at least 3 backticks, found fewer.",
                            line_number=lineno,
                        )
                    )
                    continue

                if stripped == "``":
                    errors.append(
                        ValidationError(
                            code="MALFORMED_CODE_FENCE",
                            message=f"Malformed code fence at line {lineno}: expected at least 3 backticks, found 2.",
                            line_number=lineno,
                        )
                    )
                    continue

                fence_match = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
                if fence_match:
                    fence_seq = fence_match.group(1)
                    char = fence_seq[0]
                    seq_len = len(fence_seq)
                    info_str = fence_match.group(2).strip()

                    # CommonMark: info string of backtick fence cannot contain backticks
                    if char == "`" and "`" in info_str:
                        errors.append(
                            ValidationError(
                                code="MALFORMED_CODE_FENCE",
                                message=f"Malformed code fence at line {lineno}: info string cannot contain backticks.",
                                line_number=lineno,
                            )
                        )
                        # Detect single-line malformed fence e.g. ```python``` or ```inline```
                        if info_str.endswith("```") or stripped.endswith("```"):
                            continue

                    fence_char = char
                    fence_len = seq_len
                    lang = info_str.lower()
                    in_block = True
                    start_lineno = lineno
                    code_lines = []
            elif in_block:
                closing_match = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
                if closing_match and closing_match.group(1)[0] == fence_char:
                    seq_len = len(closing_match.group(1))
                    trailing = closing_match.group(2).strip()

                    # Only candidates with at least as many characters as opening fence qualify as close attempts
                    if seq_len >= fence_len:
                        if not trailing:
                            blocks.append(
                                {
                                    "lang": lang,
                                    "start_line": start_lineno,
                                    "end_line": lineno,
                                    "code": "\n".join(code_lines),
                                    "raw_lines": list(code_lines),
                                    "section": current_section,
                                }
                            )
                            in_block = False
                            start_lineno = 0
                            lang = ""
                            fence_char = ""
                            fence_len = 0
                            code_lines = []
                        else:
                            # CommonMark: closing fence cannot have info string or trailing characters
                            errors.append(
                                ValidationError(
                                    code="MALFORMED_CODE_FENCE",
                                    message=f"Malformed closing code fence at line {lineno}: closing fence cannot have trailing characters.",
                                    line_number=lineno,
                                )
                            )
                            code_lines.append(line)
                    else:
                        # Nested code fence inside an outer fence (e.g. 3 backticks inside 4-backtick block)
                        code_lines.append(line)
                elif stripped == "``" and fence_char == "`" and fence_len == 3:
                    errors.append(
                        ValidationError(
                            code="MALFORMED_CODE_FENCE",
                            message=f"Malformed closing code fence at line {lineno}: expected at least {fence_len} '{fence_char}', found 2.",
                            line_number=lineno,
                        )
                    )
                    code_lines.append(line)
                else:
                    code_lines.append(line)

        if in_block:
            errors.append(
                ValidationError(
                    code="MALFORMED_CODE_FENCE",
                    message=f"Unclosed code fence starting at line {start_lineno}.",
                    line_number=start_lineno,
                )
            )

        return blocks, errors

    def _validate_single_block(
        self,
        block: dict[str, object],
        lines: list[str],
        errors: list[ValidationError],
        has_tier1_citations: bool,
    ) -> None:
        """Validate syntax and tag requirements for a single extracted code block."""
        if block.get("section") == "## Invalidation & Antithesis Audit":
            return

        lang = str(block.get("lang", ""))
        start_line = int(str(block.get("start_line", 0)))
        code = str(block.get("code", ""))

        supported_langs = {
            "python", "py",
            "typescript", "ts",
            "javascript", "js",
            "go", "golang",
            "rust", "rs",
        }

        # Check for mandatory tag prefix: inspect preceding 5 lines before the code block
        prefix_lines = lines[max(0, start_line - 6): start_line - 1]
        prefix_text = " ".join(prefix_lines)
        code_comments = "\n".join(
            line for line in code.splitlines()
            if line.strip().startswith(("#", "//", "/*", "*"))
        )
        has_unverified_tag = (
            "[UNVERIFIED_SNIPPET]" in prefix_text
            or "[THEORETICAL]" in prefix_text
            or "[UNVERIFIED_SNIPPET]" in code_comments
            or "[THEORETICAL]" in code_comments
        )

        # Syntax validation
        norm_lang = lang.split()[0] if lang else ""
        if norm_lang in ("python", "py"):
            try:
                ast.parse(code)
            except SyntaxError as exc:
                errors.append(
                    ValidationError(
                        code="SNIPPET_SYNTAX_ERROR",
                        message=f"Python syntax error at line {start_line + (exc.lineno or 1) - 1}: {exc.msg}",
                        line_number=start_line + (exc.lineno or 1) - 1,
                    )
                )
        elif norm_lang in ("typescript", "ts", "javascript", "js", "go", "golang", "rust", "rs"):
            bracket_err = self._check_bracket_balance(code)
            if bracket_err is not None:
                errors.append(
                    ValidationError(
                        code="SNIPPET_SYNTAX_ERROR",
                        message=f"{norm_lang} bracket/syntax balance error in block at line {start_line}: {bracket_err}",
                        line_number=start_line,
                    )
                )

        # Verification / Mandatory tagging requirement (SNIP-02)
        # If the snippet is not explicitly tagged, check if it can be verified
        # A snippet is verified if:
        # 1. Note has Tier 1 citations AND is marked [VERIFIED] or [GROUNDED]
        # 2. Or note has Tier 1 citations AND does not import/use unverified third-party symbols
        if not has_unverified_tag:
            has_verified_marker = (
                "[VERIFIED]" in prefix_text
                or "[GROUNDED]" in prefix_text
                or "[VERIFIED]" in code_comments
                or "[GROUNDED]" in code_comments
            )
            is_verified = (has_verified_marker and has_tier1_citations) or self._is_snippet_verified(code, norm_lang, has_tier1_citations)
            if not is_verified:
                errors.append(
                    ValidationError(
                        code="UNTAGGED_UNVERIFIED_SNIPPET",
                        message=(
                            f"Code block starting at line {start_line} is not verified against "
                            "authoritative Tier 1 citations or host manifests and must be prefixed with "
                            "[UNVERIFIED_SNIPPET] or [THEORETICAL]."
                        ),
                        line_number=start_line,
                    )
                )

    def _check_bracket_balance(self, code: str) -> str | None:
        """
        Check that brackets, braces, and parentheses are balanced in polyglot snippet code.
        Ignores brackets inside strings or comments where feasible.
        """
        stack: list[tuple[str, int]] = []
        matching = {")": "(", "}": "{", "]": "["}
        lines = code.splitlines()

        for lineno, line in enumerate(lines, start=1):
            # Strip comments for simple polyglot languages
            clean_line = line
            if "//" in clean_line:
                clean_line = clean_line[:clean_line.index("//")]
            elif "#" in clean_line:
                clean_line = clean_line[:clean_line.index("#")]

            # Scan characters outside quotes
            in_quote: str | None = None
            escaped = False
            for ch in clean_line:
                if escaped:
                    escaped = False
                    continue
                if ch == "\\":
                    escaped = True
                    continue
                if in_quote:
                    if ch == in_quote:
                        in_quote = None
                    continue
                else:
                    if ch in ('"', "'", "`"):
                        in_quote = ch
                        continue

                if ch in ("(", "{", "["):
                    stack.append((ch, lineno))
                elif ch in (")", "}", "]"):
                    if not stack:
                        return f"Unmatched closing bracket '{ch}' at line {lineno}"
                    top, top_line = stack.pop()
                    if top != matching[ch]:
                        return f"Mismatched bracket: expected closing for '{top}' (from line {top_line}) but found '{ch}' at line {lineno}"

        if stack:
            top, top_line = stack[-1]
            return f"Unclosed bracket '{top}' opened at line {top_line}"
        return None

    def _is_snippet_verified(self, code: str, lang: str, has_tier1_citations: bool) -> bool:
        """
        Determine if snippet is verified.
        A snippet is verified if:
          1. Tier 1 citations are present in the note
          2. It does not reference unknown/unverified libraries (e.g. hypothetical_*, draft_*, or ungrounded external imports)
        """
        if not has_tier1_citations:
            return False

        # In Python, standard library imports are verified if note has Tier 1 citations
        stdlib_python = {
            "os", "sys", "re", "json", "ast", "urllib", "time", "dataclasses",
            "typing", "hashlib", "subprocess", "logging", "pathlib", "math",
            "collections", "itertools", "functools", "shutil", "tempfile", "unittest",
            "argparse",
        }

        if lang in ("python", "py"):
            try:
                tree = ast.parse(code)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            root_pkg = alias.name.split(".")[0]
                            if root_pkg not in stdlib_python:
                                return False
                    elif isinstance(node, ast.ImportFrom):
                        if node.module:
                            root_pkg = node.module.split(".")[0]
                            if root_pkg not in stdlib_python:
                                return False
                return True
            except SyntaxError:
                # Syntax errors will be reported separately by _validate_single_block
                return True

        # For polyglot snippets, if not explicitly tagged and not pure stdlib/standard syntax,
        # require verification or tags.
        return False



    def verify_manifest_grounding(
        self, file_path: str, repo_root: str | None = None
    ) -> ValidationResult:
        """Physical dependency manifest grounding check for *file_path*."""
        return verify_manifest_grounding(file_path, repo_root=repo_root)

    def detect_runtime_and_lockfile_conflicts(
        self, file_path: str, repo_root: str | None = None
    ) -> ValidationResult:
        """Runtime incompatibility and lockfile collision quarantine check for *file_path*."""
        return detect_runtime_and_lockfile_conflicts(file_path, repo_root=repo_root)

    def audit_snippet_invalidation(
        self, file_path: str, stage1_note_path: str | None = None
    ) -> ValidationResult:
        """Audit snippet invalidation and code fence sanitization for *file_path*."""
        return audit_snippet_invalidation(file_path, stage1_note_path=stage1_note_path)

    def validate_stage1_buffer(self, file_path: str | Path | None) -> ValidationResult:
        """Validate existence and non-zero byte size of Stage 1 research buffer ([ERR-SWARM-02])."""
        return validate_stage1_buffer(file_path)

    def validate_direct_note(
        self,
        file_path: str | Path,
        strict: bool = True,
        repo_root: str | None = None,
    ) -> ValidationResult:
        """Validate research note under direct mode rules (--direct escape hatch) ([DIRECT-01], [DIRECT-02])."""
        return validate_direct_note(file_path, strict=strict, repo_root=repo_root)

    def validate_note(
        self,
        file_path: str,
        strict: bool = False,
        repo_root: str | None = None,
    ) -> ValidationResult:
        """
        Unified mechanical research note validation engine (Ticket 09 seam).

        Validates on-disk research notes across:
          - Bounded Citation Note schema completeness
          - Required section headers and Executive Summary sentence cap
          - Citation & Evidence Table syntax and Tier 1/2 compliance
          - Code snippet compilation, syntax validity, and mandatory tagging
        """
        try:
            with open(file_path, encoding="utf-8") as fh:
                raw = fh.read()
        except OSError as exc:
            return ValidationResult(
                valid=False,
                errors=[
                    ValidationError(
                        code="FILE_READ_ERROR",
                        message=f"Cannot read file: {exc}",
                    )
                ],
            )

        lines = raw.splitlines()
        errors: list[ValidationError] = []
        warnings: list[str] = []

        if strict:
            schema_res = self.validate_schema(file_path)
            errors.extend(schema_res.errors)
            warnings.extend(schema_res.warnings)

            snippet_res = self.validate_snippets(file_path)
            errors.extend(snippet_res.errors)
            warnings.extend(snippet_res.warnings)
        else:
            self._check_required_headers(lines, errors)
            self._check_executive_summary_cap(lines, errors)
            self._check_citation_table(lines, errors, warnings)
            self._check_tier1_or_tier2_citations(lines, errors)

            blocks, fence_errors = self._extract_code_blocks(lines)
            errors.extend(fence_errors)
            has_tier1 = self._has_tier1_citations(lines)
            for block in blocks:
                code = str(block.get("code", ""))
                lang = str(block.get("lang", ""))
                norm_lang = lang.split()[0].lower() if lang else ""
                start_line = int(str(block.get("start_line", 1)))
                if norm_lang in ("python", "py"):
                    try:
                        ast.parse(code)
                    except SyntaxError as exc:
                        errors.append(
                            ValidationError(
                                code="SNIPPET_SYNTAX_ERROR",
                                message=f"Python syntax error at line {start_line + (exc.lineno or 1) - 1}: {exc.msg}",
                                line_number=start_line + (exc.lineno or 1) - 1,
                            )
                        )
                elif norm_lang in ("typescript", "ts", "javascript", "js", "go", "golang", "rust", "rs"):
                    bracket_err = self._check_bracket_balance(code)
                    if bracket_err is not None:
                        errors.append(
                            ValidationError(
                                code="SNIPPET_SYNTAX_ERROR",
                                message=f"{norm_lang} bracket/syntax balance error in block at line {start_line}: {bracket_err}",
                                line_number=start_line,
                            )
                        )
                has_tag = bool(block.get("has_unverified_tag", False))
                if not has_tag and not self._is_snippet_verified(code, norm_lang, has_tier1):
                    warnings.append(
                        f"Untagged snippet at line {start_line} is not verified against Tier 1 source"
                    )

        dedup_errors: list[ValidationError] = []
        seen_keys: set[tuple[str, str, int | None]] = set()
        for err in errors:
            key = (err.code, err.message, err.line_number)
            if key not in seen_keys:
                seen_keys.add(key)
                dedup_errors.append(err)

        return ValidationResult(
            valid=len(dedup_errors) == 0,
            errors=dedup_errors,
            warnings=warnings,
        )


# ---------------------------------------------------------------------------
# Physical dependency grounding engine (Ticket 05 seam)
# ---------------------------------------------------------------------------

# Canonical duplicate capability equivalency clusters
# Key: canonical primitive category name
# Value: set of lowercase package/library names offering overlapping capability
DUPLICATE_CAPABILITY_CLUSTERS: list[set[str]] = [
    # Schema validation
    {"zod", "valibot", "yup", "joi", "arktype", "typebox", "superstruct"},
    # State management
    {"zustand", "redux", "@reduxjs/toolkit", "mobx", "recoil", "jotai", "xstate"},
    # HTTP client
    {"axios", "got", "node-fetch", "ky", "superagent"},
    # Python validation
    {"pydantic", "marshmallow", "attrs", "cattrs", "msgspec"},
    # Python HTTP client
    {"requests", "httpx", "aiohttp", "urllib3"},
    # Python testing
    {"pytest", "unittest", "nose2"},
    # Python CLI
    {"click", "typer", "argparse"},
    # Rust serialization
    {"serde", "miniserde", "nanoserde"},
    # Rust async runtime
    {"tokio", "async-std", "smol"},
    # Go HTTP router
    {"gin", "echo", "chi", "fiber", "gorilla/mux"},
]


def _extract_manifest_packages(file_path: Path) -> set[str]:
    """Inspect a manifest file and extract declared dependency / package names."""
    packages: set[str] = set()
    filename = file_path.name

    try:
        content = file_path.read_text(encoding="utf-8")
    except OSError:
        return packages

    if filename == "package.json":
        try:
            data = json.loads(content)
            for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                deps = data.get(section, {})
                if isinstance(deps, dict):
                    packages.update(k.lower() for k in deps.keys())
        except Exception:
            pass

    elif filename == "pyproject.toml":
        if tomllib is not None:
            try:
                data = tomllib.loads(content)
                # [project.dependencies]
                proj_deps = data.get("project", {}).get("dependencies", [])
                if isinstance(proj_deps, list):
                    for dep in proj_deps:
                        name = re.split(r"[=<>!~; \[]", dep)[0].strip()
                        if name:
                            packages.add(name.lower())
                # [project.optional-dependencies]
                opt_deps = data.get("project", {}).get("optional-dependencies", {})
                if isinstance(opt_deps, dict):
                    for group_deps in opt_deps.values():
                        if isinstance(group_deps, list):
                            for dep in group_deps:
                                name = re.split(r"[=<>!~; \[]", dep)[0].strip()
                                if name:
                                    packages.add(name.lower())
                # [tool.poetry.dependencies]
                poetry_deps = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
                if isinstance(poetry_deps, dict):
                    packages.update(k.lower() for k in poetry_deps.keys())
            except Exception:
                pass
        else:
            # Fallback regex parsing if tomllib not available
            for line in content.splitlines():
                m = re.match(r'^\s*"?([a-zA-Z0-9_-]+)"?\s*=', line)
                if m:
                    packages.add(m.group(1).lower())

    elif filename == "Cargo.toml":
        if tomllib is not None:
            try:
                data = tomllib.loads(content)
                for section in ("dependencies", "dev-dependencies", "build-dependencies"):
                    deps = data.get(section, {})
                    if isinstance(deps, dict):
                        packages.update(k.lower() for k in deps.keys())
            except Exception:
                pass
        else:
            # Simple line parsing fallback
            in_deps = False
            for line in content.splitlines():
                stripped = line.strip()
                if stripped.startswith("[") and "dependencies" in stripped:
                    in_deps = True
                    continue
                elif stripped.startswith("["):
                    in_deps = False
                    continue
                if in_deps and "=" in stripped:
                    pkg_name = stripped.split("=")[0].strip().strip('"').strip("'")
                    if pkg_name:
                        packages.add(pkg_name.lower())

    elif filename == "go.mod":
        in_require = False
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("require ("):
                in_require = True
                continue
            elif in_require and stripped == ")":
                in_require = False
                continue
            elif stripped.startswith("require "):
                parts = stripped.split()
                if len(parts) >= 2:
                    mod_path = parts[1].split("/")[-1].lower()
                    packages.add(mod_path)
            elif in_require and stripped:
                parts = stripped.split()
                if parts:
                    mod_path = parts[0].split("/")[-1].lower()
                    packages.add(mod_path)

    return packages


def verify_manifest_grounding(note_path: str, repo_root: str | None = None) -> ValidationResult:
    """
    Physical inspection of host repository dependency manifests and duplicate capability check.

    Verifies:
      [GROUND-01]
        - Physically inspects host package manifests (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`).
        - Verifies compatibility status is documented in `## Invalidation & Antithesis Audit`
          and `## Caveats, Constraints & Breaking Changes`.
        - If no manifest is discovered, verifies `NO_LOCAL_MANIFEST_DETECTED` is recorded.
      [GROUND-02]
        - Detects conflicting dependency primitives or duplicate capabilities between declared
          manifest dependencies and recommended libraries in the research note.
        - Verifies that a duplicate capability warning and architectural trade-off analysis
          are recorded in the research note when an overlap exists.
    """
    errors: list[ValidationError] = []
    warnings: list[str] = []

    try:
        with open(note_path, encoding="utf-8") as fh:
            raw_note = fh.read()
    except OSError as exc:
        return ValidationResult(
            valid=False,
            errors=[ValidationError(code="FILE_READ_ERROR", message=f"Cannot read note: {exc}")],
        )

    lines = raw_note.splitlines()

    # Determine repo root
    root_path = Path(repo_root) if repo_root else Path(os.getcwd())

    # Discover manifests
    manifest_names = ("package.json", "pyproject.toml", "Cargo.toml", "go.mod")
    discovered_manifests: list[Path] = []

    for name in manifest_names:
        p = root_path / name
        if p.is_file():
            discovered_manifests.append(p)

    # If none at root, search subdirectories (up to depth 2)
    if not discovered_manifests:
        for p in root_path.rglob("*"):
            if p.name in manifest_names and p.is_file():
                # Avoid hidden directories or build caches like node_modules, target, .git
                parts = p.relative_to(root_path).parts
                if not any(part.startswith(".") or part in ("node_modules", "target", "vendor") for part in parts[:-1]):
                    discovered_manifests.append(p)

    # Extract sections
    invalidation_body_lines = [line for _, line in _extract_section_body(lines, "## Invalidation & Antithesis Audit")]
    invalidation_text = "\n".join(invalidation_body_lines)

    caveats_body_lines = [line for _, line in _extract_section_body(lines, "## Caveats, Constraints & Breaking Changes")]
    caveats_text = "\n".join(caveats_body_lines)

    combined_audit_text = f"{invalidation_text}\n{caveats_text}"

    # [EDGE-GROUND-01] No local manifest detected
    if not discovered_manifests:
        if "NO_LOCAL_MANIFEST_DETECTED" not in invalidation_text and "ungrounded" not in combined_audit_text.lower():
            errors.append(
                ValidationError(
                    code="NO_LOCAL_MANIFEST_UNACKNOWLEDGED",
                    message=(
                        "No package manifest detected in repository, but note does not record "
                        "NO_LOCAL_MANIFEST_DETECTED or state that version compatibility is ungrounded."
                    ),
                )
            )
        return ValidationResult(valid=len(errors) == 0, errors=errors, warnings=warnings)

    # [GROUND-01] Manifests exist: verify compatibility status is documented
    # Must mention compatibility in both Invalidation & Antithesis Audit AND Caveats, Constraints & Breaking Changes
    compat_keywords = ("compatib", "environment", "runtime", "manifest", "node", "python", "rust", "go", "version")
    
    invalidation_has_compat = any(kw in invalidation_text.lower() for kw in compat_keywords)
    caveats_has_compat = any(kw in caveats_text.lower() for kw in compat_keywords)

    if not invalidation_has_compat or not caveats_has_compat:
        errors.append(
            ValidationError(
                code="MISSING_MANIFEST_COMPATIBILITY_AUDIT",
                message=(
                    "Host dependency manifest(s) detected, but compatibility status is not documented in "
                    "both '## Invalidation & Antithesis Audit' and '## Caveats, Constraints & Breaking Changes'."
                ),
            )
        )

    # [GROUND-02] Conflicting dependency primitive & duplicate capability detection
    manifest_packages: set[str] = set()
    for manifest_path in discovered_manifests:
        manifest_packages.update(_extract_manifest_packages(manifest_path))

    # Check for overlapping clusters
    note_lower = raw_note.lower()
    for cluster in DUPLICATE_CAPABILITY_CLUSTERS:
        installed_in_manifest = cluster.intersection(manifest_packages)
        if installed_in_manifest:
            # Check if note mentions any OTHER package from the same cluster
            recommended_in_note = {pkg for pkg in cluster if pkg not in installed_in_manifest and re.search(r'\b' + re.escape(pkg) + r'\b', note_lower)}
            if recommended_in_note:
                # Note recommends an overlapping library while manifest has an existing primitive
                # Must record duplicate capability warning and architectural trade-off analysis
                has_duplicate_warning = (
                    "duplicate capability" in note_lower
                    or "redundant" in note_lower
                    or "overlapping" in note_lower
                )
                has_tradeoff_analysis = (
                    "trade-off" in note_lower
                    or "tradeoff" in note_lower
                    or "architectural trade-off" in note_lower
                )

                if not (has_duplicate_warning and has_tradeoff_analysis):
                    errors.append(
                        ValidationError(
                            code="DUPLICATE_CAPABILITY_UNADDRESSED",
                            message=(
                                f"Host manifest declares existing primitive(s) {sorted(installed_in_manifest)} while "
                                f"note recommends overlapping library {sorted(recommended_in_note)}, but note fails to "
                                "document a 'duplicate capability' warning and 'architectural trade-off' analysis."
                            ),
                        )
                    )

    # [ERR-GROUND-01] & [ERR-GROUND-02] Runtime incompatibility & lockfile collision check
    runtime_lock_result = detect_runtime_and_lockfile_conflicts(note_path, repo_root=repo_root)
    errors.extend(runtime_lock_result.errors)
    warnings.extend(runtime_lock_result.warnings)

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# Runtime Incompatibility & Lockfile Collision Quarantine (Ticket 06 seam)
# ---------------------------------------------------------------------------

KNOWN_PEER_DEPENDENCIES: dict[str, dict[str, str]] = {
    "@tanstack/react-query": {"react": "18.0.0"},
    "react-query": {"react": "16.8.0"},
    "next": {"react": "18.2.0"},
    "@reduxjs/toolkit": {"react": "16.8.0"},
    "pydantic-settings": {"pydantic": "2.0.0"},
    "fastapi": {"pydantic": "1.7.4"},
    "tokio-util": {"tokio": "1.0.0"},
}


def _parse_version_tuple(ver_str: str) -> tuple[int, ...]:
    """Parse version string into numeric tuple for semantic comparison."""
    clean = ver_str.strip()
    py_match = re.match(r"^py3(\d+)$", clean, re.IGNORECASE)
    if py_match:
        return (3, int(py_match.group(1)))
    nums = [int(x) for x in re.findall(r"\d+", clean)]
    return tuple(nums) if nums else (0,)


def _normalize_version_tuple(tup: tuple[int, ...], length: int = 3) -> tuple[int, ...]:
    """Normalize numeric version tuple to standard length (default 3) with trailing zeroes."""
    sliced = tup[:length]
    if len(sliced) < length:
        return sliced + (0,) * (length - len(sliced))
    return sliced


def _extract_runtime_constraints(repo_root: Path) -> dict[str, tuple[int, ...]]:
    """Extract declared runtime engine constraints from manifests in repo_root."""
    constraints: dict[str, tuple[int, ...]] = {}
    manifest_names = ("package.json", "pyproject.toml", "Cargo.toml", "go.mod")
    discovered: list[Path] = []

    for name in manifest_names:
        p = repo_root / name
        if p.is_file():
            discovered.append(p)

    if not discovered:
        for p in repo_root.rglob("*"):
            if p.name in manifest_names and p.is_file():
                parts = p.relative_to(repo_root).parts
                if not any(part.startswith(".") or part in ("node_modules", "target", "vendor") for part in parts[:-1]):
                    discovered.append(p)

    for manifest_path in discovered:
        filename = manifest_path.name
        try:
            content = manifest_path.read_text(encoding="utf-8")
        except OSError:
            continue

        if filename == "package.json":
            try:
                data = json.loads(content)
                engines = data.get("engines", {})
                if isinstance(engines, dict) and "node" in engines:
                    node_spec = str(engines["node"]).strip()
                    # Check upper bound specifications
                    lt_match = re.search(r"<\s*(\d+)", node_spec)
                    lte_match = re.search(r"<=\s*(\d+)", node_spec)
                    if lt_match:
                        constraints["node"] = (int(lt_match.group(1)) - 1,)
                    elif lte_match:
                        constraints["node"] = (int(lte_match.group(1)),)
                    elif not re.search(r">=", node_spec):
                        # Bounded exact, caret, tilde, or .x (e.g. "18.x", "^18", "~18", "=18")
                        m = re.search(r"(\d+)", node_spec)
                        if m:
                            constraints["node"] = (int(m.group(1)),)
                    # Note: Open-ended `>=18` with no upper bound imposes no maximum constraint
            except Exception:
                pass

        elif filename == "pyproject.toml":
            parsed_py: tuple[int, ...] | None = None
            if tomllib is not None:
                try:
                    data = tomllib.loads(content)
                    for tool_name in ("ruff", "black", "mypy"):
                        tool_cfg = data.get("tool", {}).get(tool_name, {})
                        if isinstance(tool_cfg, dict):
                            if "target-version" in tool_cfg:
                                tv = tool_cfg["target-version"]
                                if isinstance(tv, list) and tv:
                                    tv = tv[0]
                                if isinstance(tv, str):
                                    parsed_py = _parse_version_tuple(tv)
                                    break
                            elif "python_version" in tool_cfg:
                                pv = tool_cfg["python_version"]
                                if isinstance(pv, str):
                                    parsed_py = _parse_version_tuple(pv)
                                    break

                    if not parsed_py:
                        req_py = data.get("project", {}).get("requires-python")
                        if isinstance(req_py, str):
                            lt_m = re.search(r"<\s*3\.(\d+)", req_py)
                            lte_m = re.search(r"<=\s*3\.(\d+)", req_py)
                            tilde_m = re.search(r"~=\s*3\.(\d+)", req_py)
                            eq_m = re.search(r"==\s*3\.(\d+)", req_py)
                            if lt_m:
                                parsed_py = (3, int(lt_m.group(1)) - 1)
                            elif lte_m:
                                parsed_py = (3, int(lte_m.group(1)))
                            elif tilde_m:
                                parsed_py = (3, int(tilde_m.group(1)))
                            elif eq_m:
                                parsed_py = (3, int(eq_m.group(1)))
                            elif not re.search(r">=", req_py):
                                parsed_py = _parse_version_tuple(req_py)

                    if not parsed_py:
                        poetry_py = data.get("tool", {}).get("poetry", {}).get("dependencies", {}).get("python")
                        if isinstance(poetry_py, str):
                            lt_m = re.search(r"<\s*3\.(\d+)", poetry_py)
                            lte_m = re.search(r"<=\s*3\.(\d+)", poetry_py)
                            tilde_m = re.match(r"^[\^~]\s*3\.(\d+)", poetry_py)
                            if lt_m:
                                parsed_py = (3, int(lt_m.group(1)) - 1)
                            elif lte_m:
                                parsed_py = (3, int(lte_m.group(1)))
                            elif tilde_m:
                                parsed_py = (3, int(tilde_m.group(1)))
                            elif not re.search(r">=", poetry_py):
                                parsed_py = _parse_version_tuple(poetry_py)
                except Exception:
                    pass

            if not parsed_py:
                m_tv = re.search(r'target-version\s*=\s*["\']?py3(\d+)', content)
                m_pv = re.search(r'python_version\s*=\s*["\']3\.(\d+)', content)
                if m_tv:
                    parsed_py = (3, int(m_tv.group(1)))
                elif m_pv:
                    parsed_py = (3, int(m_pv.group(1)))
                else:
                    m_req_lt = re.search(r'requires-python\s*=\s*["\'][^"\']*<\s*3\.(\d+)', content)
                    m_req_lte = re.search(r'requires-python\s*=\s*["\'][^"\']*<=\s*3\.(\d+)', content)
                    if m_req_lt:
                        parsed_py = (3, int(m_req_lt.group(1)) - 1)
                    elif m_req_lte:
                        parsed_py = (3, int(m_req_lte.group(1)))

            if parsed_py:
                constraints["python"] = parsed_py

        elif filename == "go.mod":
            m_go = re.search(r"^go\s+(1\.\d+)", content, re.MULTILINE)
            if m_go:
                constraints["go"] = _parse_version_tuple(m_go.group(1))

        elif filename == "Cargo.toml":
            m_rust = re.search(r'rust-version\s*=\s*["\']?(1\.\d+)', content)
            if m_rust:
                constraints["rust"] = _parse_version_tuple(m_rust.group(1))

    return constraints


def _extract_lockfile_packages(repo_root: Path) -> dict[str, str]:
    """Inspect lockfiles (package-lock.json, poetry.lock, Cargo.lock) and extract pinned packages."""
    locked: dict[str, str] = {}
    lockfile_names = ("package-lock.json", "poetry.lock", "Cargo.lock")
    discovered: list[Path] = []

    for name in lockfile_names:
        p = repo_root / name
        if p.is_file():
            discovered.append(p)

    if not discovered:
        for p in repo_root.rglob("*"):
            if p.name in lockfile_names and p.is_file():
                parts = p.relative_to(repo_root).parts
                if not any(part.startswith(".") or part in ("node_modules", "target", "vendor") for part in parts[:-1]):
                    discovered.append(p)

    for lock_path in discovered:
        filename = lock_path.name
        try:
            content = lock_path.read_text(encoding="utf-8")
        except OSError:
            continue

        if filename == "package-lock.json":
            try:
                data = json.loads(content)
                # npm v2 / v3 packages block
                pkgs = data.get("packages", {})
                if isinstance(pkgs, dict):
                    for k, v in pkgs.items():
                        if isinstance(v, dict) and "version" in v:
                            pkg_name = k.split("node_modules/")[-1].strip().lower()
                            if pkg_name and pkg_name not in locked:
                                locked[pkg_name] = str(v["version"])

                # npm v1 / v2 dependencies tree (recursive traversal)
                def _collect_npm_deps(deps_map: object) -> None:
                    if not isinstance(deps_map, dict):
                        return
                    for k, v in deps_map.items():
                        if isinstance(v, dict):
                            name_str = str(k).strip().lower()
                            if "version" in v and name_str and name_str not in locked:
                                locked[name_str] = str(v["version"])
                            nested = v.get("dependencies")
                            if isinstance(nested, dict):
                                _collect_npm_deps(nested)

                _collect_npm_deps(data.get("dependencies", {}))
            except Exception:
                pass

        elif filename in ("poetry.lock", "Cargo.lock"):
            parsed_toml = False
            if tomllib is not None:
                try:
                    data = tomllib.loads(content)
                    pkgs = data.get("package", [])
                    if isinstance(pkgs, list):
                        for pkg in pkgs:
                            if isinstance(pkg, dict):
                                name = str(pkg.get("name", "")).strip().lower()
                                ver = str(pkg.get("version", "")).strip()
                                if name and ver and name not in locked:
                                    locked[name] = ver
                        parsed_toml = True
                except Exception:
                    pass

            if not parsed_toml:
                current_name: str | None = None
                current_ver: str | None = None
                in_subtable = False

                for line in content.splitlines():
                    stripped = line.strip()
                    if stripped == "[[package]]":
                        if current_name and current_ver and current_name not in locked:
                            locked[current_name] = current_ver
                        current_name = None
                        current_ver = None
                        in_subtable = False
                    elif stripped.startswith("[") and not stripped.startswith("[["):
                        in_subtable = True
                    elif not in_subtable:
                        if re.match(r"^name\s*=", stripped):
                            val = stripped.split("=", 1)[1].strip().strip('"').strip("'").lower()
                            if val:
                                current_name = val
                        elif re.match(r"^version\s*=", stripped):
                            val = stripped.split("=", 1)[1].strip().strip('"').strip("'")
                            if val:
                                current_ver = val

                if current_name and current_ver and current_name not in locked:
                    locked[current_name] = current_ver

    return locked


def _has_runtime_incompat_flag(invalidation_text_lower: str, runtime_name: str, req_ver_str: str) -> bool:
    """Check if Invalidation section contains explicit incompatibility flag targeting runtime."""
    has_flag_keyword = bool(
        re.search(
            r"\b(?:incompatible|incompatibility|mismatch|conflict|unsupported|higher\s+runtime|invalid)\b",
            invalidation_text_lower,
        )
    )
    has_target_keyword = bool(
        re.search(
            r"\b(?:" + re.escape(runtime_name) + r"|runtime|engine|version|" + re.escape(req_ver_str) + r")\b",
            invalidation_text_lower,
        )
    )
    return has_flag_keyword and has_target_keyword


def detect_runtime_and_lockfile_conflicts(
    note_path: str, repo_root: str | None = None
) -> ValidationResult:
    """
    Detect runtime incompatibility constraints and pinned lockfile peer dependency collisions.

    Verifies:
      [ERR-GROUND-01]
        - Host repository specifies runtime constraint (e.g. Node 18 in package.json, py310 in pyproject.toml).
        - When note recommends higher runtime API/library, asserts note flags runtime version
        - incompatibility in '## Invalidation & Antithesis Audit' and provides adapted alternative or polyfill.
      [ERR-GROUND-02]
        - Host repository contains lockfile (package-lock.json, poetry.lock, Cargo.lock) with pinned versions.
        - When note evaluates library whose peer dependencies conflict with locked versions, asserts collision
          is documented in '## Invalidation & Antithesis Audit' and migration alternatives are provided.
    """
    errors: list[ValidationError] = []
    warnings: list[str] = []

    try:
        with open(note_path, encoding="utf-8") as fh:
            raw_note = fh.read()
    except OSError as exc:
        return ValidationResult(
            valid=False,
            errors=[ValidationError(code="FILE_READ_ERROR", message=f"Cannot read note: {exc}")],
        )

    root_path = Path(repo_root) if repo_root else Path(os.getcwd())
    lines = raw_note.splitlines()

    invalidation_body_lines = [line for _, line in _extract_section_body(lines, "## Invalidation & Antithesis Audit")]
    invalidation_text = "\n".join(invalidation_body_lines)
    invalidation_lower = invalidation_text.lower()
    note_lower = raw_note.lower()

    # Pre-invalidation text contains the recommendations/findings
    pre_invalidation_text = raw_note.split("## Invalidation & Antithesis Audit")[0]

    # --- [ERR-GROUND-01] Runtime Constraints Check ---
    runtime_constraints = _extract_runtime_constraints(root_path)

    # Check Node constraint
    if "node" in runtime_constraints:
        host_node_max = runtime_constraints["node"]
        node_matches = re.findall(
            r"\b(?:Node(?:\.js|js)?)\s*(?:runtime|engine|version)?\s*(?:>=|>|\^|~|v)?\s*(\d+)",
            pre_invalidation_text,
            re.IGNORECASE,
        )
        node_versions = [int(m) for m in node_matches]
        if node_versions:
            req_node_max = max(node_versions)
            if (req_node_max,) > host_node_max:
                has_incompat_flag = _has_runtime_incompat_flag(invalidation_lower, "node", str(req_node_max))
                if not has_incompat_flag:
                    errors.append(
                        ValidationError(
                            code="RUNTIME_INCOMPATIBILITY_UNQUARANTINED",
                            message=(
                                f"Host repository specifies runtime constraint 'node {host_node_max[0]}', "
                                f"but note recommends higher runtime Node {req_node_max} without flagging "
                                "runtime version incompatibility in '## Invalidation & Antithesis Audit'."
                            ),
                        )
                    )
                has_polyfill_or_alt = any(kw in note_lower for kw in ("alternative", "polyfill", "fallback", "adapted", "shim"))
                if not has_polyfill_or_alt:
                    errors.append(
                        ValidationError(
                            code="MISSING_RUNTIME_POLYFILL_OR_ALTERNATIVE",
                            message=(
                                f"Runtime version incompatibility for Node {req_node_max} flagged, "
                                "but note fails to document an adapted alternative or polyfill."
                            ),
                        )
                    )

    # Check Python constraint
    if "python" in runtime_constraints:
        host_py_max = runtime_constraints["python"]
        py_matches = re.findall(
            r"\bPython\s*(?:runtime|engine|version)?\s*(?:>=|>|\^|~|v)?\s*(3\.\d+)",
            pre_invalidation_text,
            re.IGNORECASE,
        )
        py_versions = [_parse_version_tuple(m) for m in py_matches]
        if py_versions:
            req_py_max = max(py_versions)
            if req_py_max > host_py_max:
                has_incompat_flag = _has_runtime_incompat_flag(invalidation_lower, "python", f"{req_py_max[0]}.{req_py_max[1]}")
                if not has_incompat_flag:
                    errors.append(
                        ValidationError(
                            code="RUNTIME_INCOMPATIBILITY_UNQUARANTINED",
                            message=(
                                f"Host repository specifies runtime constraint 'python {host_py_max[0]}.{host_py_max[1]}', "
                                f"but note recommends higher runtime Python {req_py_max[0]}.{req_py_max[1]} without flagging "
                                "runtime version incompatibility in '## Invalidation & Antithesis Audit'."
                            ),
                        )
                    )
                has_polyfill_or_alt = any(kw in note_lower for kw in ("alternative", "polyfill", "fallback", "adapted", "shim"))
                if not has_polyfill_or_alt:
                    errors.append(
                        ValidationError(
                            code="MISSING_RUNTIME_POLYFILL_OR_ALTERNATIVE",
                            message=(
                                f"Runtime version incompatibility for Python {req_py_max[0]}.{req_py_max[1]} flagged, "
                                "but note fails to document an adapted alternative or polyfill."
                            ),
                        )
                    )

    # Check Go constraint
    if "go" in runtime_constraints:
        host_go_max = runtime_constraints["go"]
        go_matches = re.findall(
            r"\bGo\s*(?:runtime|engine|version)?\s*(?:>=|>|\^|~|v)?\s*(1\.\d+)",
            pre_invalidation_text,
            re.IGNORECASE,
        )
        go_versions = [_parse_version_tuple(m) for m in go_matches]
        if go_versions:
            req_go_max = max(go_versions)
            if req_go_max > host_go_max:
                has_incompat_flag = _has_runtime_incompat_flag(invalidation_lower, "go", f"{req_go_max[0]}.{req_go_max[1]}")
                if not has_incompat_flag:
                    errors.append(
                        ValidationError(
                            code="RUNTIME_INCOMPATIBILITY_UNQUARANTINED",
                            message=(
                                f"Host repository specifies runtime constraint 'go {host_go_max[0]}.{host_go_max[1]}', "
                                f"but note recommends higher runtime Go {req_go_max[0]}.{req_go_max[1]} without flagging "
                                "runtime version incompatibility in '## Invalidation & Antithesis Audit'."
                            ),
                        )
                    )
                has_polyfill_or_alt = any(kw in note_lower for kw in ("alternative", "polyfill", "fallback", "adapted", "shim", "backport"))
                if not has_polyfill_or_alt:
                    errors.append(
                        ValidationError(
                            code="MISSING_RUNTIME_POLYFILL_OR_ALTERNATIVE",
                            message=(
                                f"Runtime version incompatibility for Go {req_go_max[0]}.{req_go_max[1]} flagged, "
                                "but note fails to document an adapted alternative or polyfill."
                            ),
                        )
                    )

    # Check Rust constraint
    if "rust" in runtime_constraints:
        host_rust_max = runtime_constraints["rust"]
        rust_matches = re.findall(
            r"\bRust\s*(?:runtime|engine|edition|version)?\s*(?:>=|>|\^|~|v)?\s*(1\.\d+)",
            pre_invalidation_text,
            re.IGNORECASE,
        )
        rust_versions = [_parse_version_tuple(m) for m in rust_matches]
        if rust_versions:
            req_rust_max = max(rust_versions)
            if req_rust_max > host_rust_max:
                has_incompat_flag = _has_runtime_incompat_flag(invalidation_lower, "rust", f"{req_rust_max[0]}.{req_rust_max[1]}")
                if not has_incompat_flag:
                    errors.append(
                        ValidationError(
                            code="RUNTIME_INCOMPATIBILITY_UNQUARANTINED",
                            message=(
                                f"Host repository specifies runtime constraint 'rust {host_rust_max[0]}.{host_rust_max[1]}', "
                                f"but note recommends higher runtime Rust {req_rust_max[0]}.{req_rust_max[1]} without flagging "
                                "runtime version incompatibility in '## Invalidation & Antithesis Audit'."
                            ),
                        )
                    )
                has_polyfill_or_alt = any(kw in note_lower for kw in ("alternative", "polyfill", "fallback", "adapted", "shim", "backport"))
                if not has_polyfill_or_alt:
                    errors.append(
                        ValidationError(
                            code="MISSING_RUNTIME_POLYFILL_OR_ALTERNATIVE",
                            message=(
                                f"Runtime version incompatibility for Rust {req_rust_max[0]}.{req_rust_max[1]} flagged, "
                                "but note fails to document an adapted alternative or polyfill."
                            ),
                        )
                    )

    # --- [ERR-GROUND-02] Lockfile Collision Check ---
    locked_packages = _extract_lockfile_packages(root_path)

    if locked_packages:
        peer_requirements: dict[str, str] = {}

        peer_patterns = [
            r"(?:peer\s+dependenc(?:y|ies)|requires\s+peer)\s*[:\-]?\s*[`]?([a-zA-Z0-9@/_-]+)[`]?\s*(?:>=|>|\^|~|@|version\s*)*\s*([0-9]+(?:\.[0-9]+)*)",
            r"([a-zA-Z0-9@/_-]+)\s*\(\s*peer\s+dependenc(?:y|ies):\s*[`]?([a-zA-Z0-9@/_-]+)[`]?\s*(?:>=|>|\^|~|@)*\s*([0-9]+(?:\.[0-9]+)*)\s*\)",
        ]
        for pattern in peer_patterns:
            for match in re.findall(pattern, pre_invalidation_text, re.IGNORECASE):
                if len(match) == 2:
                    pkg_raw, ver = match
                else:
                    _, pkg_raw, ver = match
                pkg_clean = pkg_raw.strip("`").rstrip("@").lower()
                if pkg_clean and ver:
                    peer_requirements[pkg_clean] = ver

        for lib_name, peer_dict in KNOWN_PEER_DEPENDENCIES.items():
            matched_lib = False
            if lib_name == "next":
                matched_lib = bool(
                    re.search(
                        r"(?:\bnext\.js\b|\bnextjs\b|`next`|\"next\"|\x27next\x27|\bpackage\s+next\b|\bnext@\d+|\bnext/\w+|\bnext\s+(?:framework|app)\b)",
                        pre_invalidation_text,
                        re.IGNORECASE,
                    )
                )
            elif lib_name.startswith("@"):
                matched_lib = bool(
                    re.search(
                        r"(?:^|[^\w@])" + re.escape(lib_name) + r"\b",
                        pre_invalidation_text,
                        re.IGNORECASE,
                    )
                )
            else:
                matched_lib = bool(
                    re.search(
                        r"\b" + re.escape(lib_name) + r"\b",
                        pre_invalidation_text,
                        re.IGNORECASE,
                    )
                )

            if matched_lib:
                for peer_pkg, min_ver in peer_dict.items():
                    if peer_pkg.lower() not in peer_requirements:
                        peer_requirements[peer_pkg.lower()] = min_ver

        for peer_pkg, req_ver_str in peer_requirements.items():
            if peer_pkg in locked_packages:
                locked_ver_str = locked_packages[peer_pkg]
                locked_tuple = _normalize_version_tuple(_parse_version_tuple(locked_ver_str))
                req_tuple = _normalize_version_tuple(_parse_version_tuple(req_ver_str))

                if locked_tuple < req_tuple:
                    short_name = peer_pkg.split("/")[-1]
                    has_collision_flag = (
                        "peer" in invalidation_lower
                        and any(kw in invalidation_lower for kw in ("collision", "conflict", "incompatib", "mismatch", "breaking"))
                        and (peer_pkg in invalidation_lower or short_name in invalidation_lower)
                    )
                    if not has_collision_flag:
                        errors.append(
                            ValidationError(
                                code="PEER_DEPENDENCY_COLLISION_UNQUARANTINED",
                                message=(
                                    f"Locked package '{peer_pkg}' pinned at {locked_ver_str} conflicts with peer "
                                    f"dependency requirement >={req_ver_str}, but peer dependency collision is "
                                    "not documented in '## Invalidation & Antithesis Audit'."
                                ),
                            )
                        )
                    has_migration = (
                        "migration alternative" in note_lower
                        or "migration" in note_lower
                        or ("alternative" in note_lower and any(kw in note_lower for kw in ("pinned", "locked", "upgrade", "downgrade", "peer", "breaking")))
                    )
                    if not has_migration:
                        errors.append(
                            ValidationError(
                                code="MISSING_MIGRATION_ALTERNATIVE",
                                message=(
                                    f"Peer dependency collision for '{peer_pkg}' documented, but note fails to "
                                    "provide migration alternatives to avoid breaking locked dependencies."
                                ),
                            )
                        )

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )



# ---------------------------------------------------------------------------
# Snippet Invalidation and Fence Sanitization (Ticket 04 seam)
# ---------------------------------------------------------------------------


def audit_snippet_invalidation(
    note_path: str,
    stage1_note_path: str | None = None,
) -> ValidationResult:
    """
    Audit code snippet invalidation and fence sanitization (Ticket 04 seam).

    Enforces:
      - [ERR-SNIP-01]: When Stage 1 produces a broken snippet (invalid syntax,
        hallucinated methods, or deprecated API calls), confirms that the broken
        snippet and root failure reason are recorded in '## Invalidation & Antithesis Audit',
        and asserts that the active code snippet in '## Technical Findings & Verified Behavior'
        contains valid, corrected syntax.
      - [ERR-SNIP-02]: Rejects malformed code fences and unparseable syntax blocks with
        MALFORMED_CODE_FENCE error code.
    """
    try:
        with open(note_path, encoding="utf-8") as fh:
            raw_note = fh.read()
    except OSError as exc:
        return ValidationResult(
            valid=False,
            errors=[ValidationError(code="FILE_READ_ERROR", message=f"Cannot read file: {exc}")],
        )

    lines = raw_note.splitlines()
    errors: list[ValidationError] = []
    warnings: list[str] = []

    validator = ResearchNoteValidator()

    # Step 1: Code fence delimiter and closure verification across the note
    blocks, fence_errors = validator._extract_code_blocks(lines)
    errors.extend(fence_errors)

    # Step 2: Verify required section headers
    invalidation_header = "## Invalidation & Antithesis Audit"
    findings_header = "## Technical Findings & Verified Behavior"

    present_headers = {line.strip() for line in lines}
    if findings_header not in present_headers:
        errors.append(
            ValidationError(
                code="MISSING_REQUIRED_HEADER",
                message=f"Required section not found: '{findings_header}'",
            )
        )
    if invalidation_header not in present_headers:
        errors.append(
            ValidationError(
                code="MISSING_REQUIRED_HEADER",
                message=f"Required section not found: '{invalidation_header}'",
            )
        )

    # Step 3: Validate active code snippets in Technical Findings & Verified Behavior
    active_blocks = [b for b in blocks if b.get("section") == findings_header]
    for block in active_blocks:
        code = str(block.get("code", ""))
        lang_str = str(block.get("lang", ""))
        lang = lang_str.split()[0].lower() if lang_str else ""
        start_line = int(str(block.get("start_line", 0)))

        # [ERR-SNIP-02]: Detect syntactically invalid blocks lacking syntax tags
        if not lang:
            has_syntax_flaw = False
            try:
                ast.parse(code)
            except SyntaxError:
                has_syntax_flaw = True
            if validator._check_bracket_balance(code) is not None:
                has_syntax_flaw = True

            if has_syntax_flaw:
                errors.append(
                    ValidationError(
                        code="MALFORMED_CODE_FENCE",
                        message=(
                            f"Active code block at line {start_line} lacks language identifier syntax tag "
                            "and contains unparseable syntax."
                        ),
                        line_number=start_line,
                    )
                )

        if lang in ("python", "py"):
            try:
                ast.parse(code)
            except SyntaxError as exc:
                errors.append(
                    ValidationError(
                        code="SNIPPET_SYNTAX_ERROR",
                        message=f"Active snippet in '{findings_header}' has syntax error: {exc.msg}",
                        line_number=start_line + (exc.lineno or 1) - 1,
                    )
                )
        elif lang in ("typescript", "ts", "javascript", "js", "go", "golang", "rust", "rs"):
            bracket_err = validator._check_bracket_balance(code)
            if bracket_err is not None:
                errors.append(
                    ValidationError(
                        code="SNIPPET_SYNTAX_ERROR",
                        message=f"Active snippet in '{findings_header}' bracket/syntax error: {bracket_err}",
                        line_number=start_line,
                    )
                )

    # Step 4: Audit invalidation section and Stage 1 comparison
    invalidation_body = _extract_section_body(lines, invalidation_header)
    invalidation_text = "\n".join(line for _, line in invalidation_body)
    invalidation_lower = invalidation_text.lower()
    invalidation_blocks = [b for b in blocks if b.get("section") == invalidation_header]

    failure_reason_indicators = (
        "root failure reason",
        "failure reason",
        "invalidation reason",
        "syntax error",
        "syntaxerror",
        "syntax defect",
        "unexpected eof",
        "deprecated",
        "deprecation",
        "hallucinated",
        "hallucination",
        "compilation error",
        "bracket/syntax",
        "reason:",
    )

    def _is_snippet_recorded_in_audit(snippet_code: str) -> bool:
        clean_code = snippet_code.strip()
        if not clean_code:
            return True

        for inv_block in invalidation_blocks:
            inv_code = str(inv_block.get("code", "")).strip()
            if clean_code in inv_code or inv_code in clean_code:
                return True
            sig_lines = [
                l.strip()
                for l in clean_code.splitlines()
                if len(l.strip()) >= 8
                and not l.strip().startswith(("#", "//", "/*", "*"))
                and l.strip() not in ("pass", "return", "return None", "return True", "return False", "}", "{")
            ]
            if sig_lines and any(sig in inv_code for sig in sig_lines):
                return True

        sig_lines = [
            l.strip()
            for l in clean_code.splitlines()
            if len(l.strip()) >= 8
            and not l.strip().startswith(("#", "//", "/*", "*"))
            and l.strip() not in ("pass", "return", "return None", "return True", "return False", "}", "{")
        ]
        if sig_lines and any(sig in invalidation_text for sig in sig_lines):
            return True

        return False

    if stage1_note_path is not None:
        try:
            with open(stage1_note_path, encoding="utf-8") as fh:
                raw_stage1 = fh.read()
        except OSError as exc:
            return ValidationResult(
                valid=False,
                errors=[
                    ValidationError(
                        code="FILE_READ_ERROR",
                        message=f"Cannot read stage 1 note file: {exc}",
                    )
                ],
            )

        stage1_lines = raw_stage1.splitlines()
        stage1_blocks, _ = validator._extract_code_blocks(stage1_lines)

        for s1_block in stage1_blocks:
            s1_code = str(s1_block.get("code", "")).strip()
            s1_lang = str(s1_block.get("lang", "")).split()[0].lower() if s1_block.get("lang") else ""
            is_broken = False

            if s1_lang in ("python", "py"):
                try:
                    ast.parse(s1_code)
                except SyntaxError:
                    is_broken = True
            elif s1_lang in ("typescript", "ts", "javascript", "js", "go", "golang", "rust", "rs"):
                if validator._check_bracket_balance(s1_code) is not None:
                    is_broken = True

            s1_lower = s1_code.lower()
            if "deprecated" in s1_lower or "hallucinated" in s1_lower or "non_existent" in s1_lower:
                is_broken = True

            if is_broken:
                # [ERR-SNIP-01]: Broken snippet must be recorded in ## Invalidation & Antithesis Audit
                if not _is_snippet_recorded_in_audit(s1_code):
                    errors.append(
                        ValidationError(
                            code="MISSING_SNIPPET_INVALIDATION",
                            message=(
                                f"Stage 1 broken snippet '{s1_code[:40]}...' is not recorded in "
                                f"'{invalidation_header}'."
                            ),
                        )
                    )

                # Root failure reason must be recorded in ## Invalidation & Antithesis Audit
                has_reason = any(indicator in invalidation_lower for indicator in failure_reason_indicators)
                if not has_reason:
                    errors.append(
                        ValidationError(
                            code="MISSING_FAILURE_REASON",
                            message=(
                                f"Root failure reason for Stage 1 broken snippet is not recorded in "
                                f"'{invalidation_header}'."
                            ),
                        )
                    )

                # [ERR-SNIP-01]: Active snippet in ## Technical Findings & Verified Behavior
                # must NOT still be the broken code AND cannot be omitted
                if len(active_blocks) == 0:
                    errors.append(
                        ValidationError(
                            code="MISSING_CORRECTED_SNIPPET",
                            message=(
                                f"Active snippet in '{findings_header}' is missing; Stage 1 broken snippet "
                                "was not replaced with working code."
                            ),
                        )
                    )
                else:
                    for act_block in active_blocks:
                        act_code = str(act_block.get("code", "")).strip()
                        if s1_code and s1_code == act_code:
                            errors.append(
                                ValidationError(
                                    code="UNCORRECTED_BROKEN_SNIPPET",
                                    message=(
                                        f"Active snippet in '{findings_header}' still contains uncorrected "
                                        "broken Stage 1 code."
                                    ),
                                )
                            )
    else:
        has_broken_mention = any(
            kw in invalidation_lower
            for kw in ("broken snippet", "invalid snippet", "stage 1 snippet", "deprecated snippet", "syntax defect", "broken code")
        ) or len(invalidation_blocks) > 0
        if has_broken_mention:
            has_reason = any(indicator in invalidation_lower for indicator in failure_reason_indicators)
            if not has_reason:
                errors.append(
                    ValidationError(
                        code="MISSING_FAILURE_REASON",
                        message=(
                            f"Broken snippet in '{invalidation_header}' is missing root failure reason."
                        ),
                    )
                )

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )



def validate_note(
    file_path: str,
    strict: bool = False,
    repo_root: str | None = None,
) -> ValidationResult:
    """Module-level convenience wrapper for ResearchNoteValidator.validate_note (Ticket 09 seam)."""
    validator = ResearchNoteValidator()
    return validator.validate_note(file_path, strict=strict, repo_root=repo_root)


def extract_citation_stats(lines: list[str]) -> tuple[int, dict[str, int]]:
    """Extract citation count and breakdown across tiers from note lines."""
    citation_header = "## Citation & Evidence Table"
    body = _extract_section_body(lines, citation_header)
    pipe_rows = [(lineno, line) for lineno, line in body if "|" in line]
    non_separator_rows = [
        (lineno, row) for lineno, row in pipe_rows if not _is_separator_row(row)
    ]
    data_rows = non_separator_rows[1:]
    citation_count = len(data_rows)

    tier_1 = 0
    tier_2 = 0
    tier_3 = 0

    for _, row in data_rows:
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        row_tier: int | None = None
        for cell in cells:
            c_lower = cell.lower()
            if "tier 1" in c_lower or "tier1" in c_lower:
                row_tier = 1
                break
            elif "tier 2" in c_lower or "tier2" in c_lower:
                row_tier = 2
                break
            elif "tier 3" in c_lower or "tier3" in c_lower:
                row_tier = 3
                break

        if row_tier is None:
            for cell in cells:
                if _is_valid_url(cell):
                    try:
                        from scripts.internal.search_provider import _classify_url
                        cls_tier = _classify_url(cell)
                        if cls_tier in (1, 2):
                            row_tier = cls_tier
                            break
                    except Exception:
                        pass

        if row_tier == 1:
            tier_1 += 1
        elif row_tier == 2:
            tier_2 += 1
        elif row_tier == 3:
            tier_3 += 1
        else:
            tier_3 += 1

    tier_breakdown: dict[str, int] = {
        "tier_1": tier_1,
        "tier_2": tier_2,
        "tier_3": tier_3,
        "Tier 1": tier_1,
        "Tier 2": tier_2,
        "Tier 3": tier_3,
    }
    return citation_count, tier_breakdown


def check_snippets_verified(validator: ResearchNoteValidator, lines: list[str]) -> bool:
    """Return True if all code snippets in the note are verified or properly tagged."""
    blocks, fence_errors = validator._extract_code_blocks(lines)
    if fence_errors:
        return False
    if not blocks:
        return True
    has_tier1 = validator._has_tier1_citations(lines)
    for block in blocks:
        code = str(block.get("code", ""))
        lang = str(block.get("lang", ""))
        norm_lang = lang.split()[0].lower() if lang else ""
        has_unverified_tag = bool(block.get("has_unverified_tag", False))
        if norm_lang in ("python", "py"):
            try:
                ast.parse(code)
            except SyntaxError:
                return False
        elif norm_lang in ("typescript", "ts", "javascript", "js", "go", "golang", "rust", "rs"):
            if validator._check_bracket_balance(code) is not None:
                return False

        if not has_unverified_tag:
            if not validator._is_snippet_verified(code, norm_lang, has_tier1):
                return False
    return True


def validate_stage1_buffer(file_path: str | Path | None) -> ValidationResult:
    """
    Validate existence, non-zero byte size, and non-empty content of Stage 1 research buffer.

    Enforces scenario [ERR-SWARM-02]:
      If .scratch/research/<slug>.stage1.md is missing, 0 bytes, or whitespace-only,
      intercept the error, record STAGE1_BUFFER_MISSING, and return valid=False.
    """
    if file_path is None or not str(file_path).strip():
        return ValidationResult(
            valid=False,
            errors=[
                ValidationError(
                    code="STAGE1_BUFFER_MISSING",
                    message="Stage 1 buffer path is empty or unspecified",
                )
            ],
        )

    file_path_str = str(file_path)

    if not os.path.exists(file_path_str):
        return ValidationResult(
            valid=False,
            errors=[
                ValidationError(
                    code="STAGE1_BUFFER_MISSING",
                    message=f"Stage 1 buffer does not exist on disk: {file_path_str}",
                )
            ],
        )

    if os.path.isdir(file_path_str):
        return ValidationResult(
            valid=False,
            errors=[
                ValidationError(
                    code="STAGE1_BUFFER_MISSING",
                    message=f"Stage 1 buffer path is a directory, not a file: {file_path_str}",
                )
            ],
        )

    try:
        size = os.path.getsize(file_path_str)
    except OSError as exc:
        return ValidationResult(
            valid=False,
            errors=[
                ValidationError(
                    code="STAGE1_BUFFER_MISSING",
                    message=f"Cannot inspect Stage 1 buffer size for {file_path_str}: {exc}",
                )
            ],
        )

    if size == 0:
        return ValidationResult(
            valid=False,
            errors=[
                ValidationError(
                    code="STAGE1_BUFFER_MISSING",
                    message=f"Stage 1 buffer is empty (0 bytes): {file_path_str}",
                )
            ],
        )

    try:
        has_non_whitespace = False
        with open(file_path_str, "r", encoding="utf-8", errors="replace") as fh:
            while chunk := fh.read(8192):
                if chunk.strip():
                    has_non_whitespace = True
                    break
    except OSError as exc:
        return ValidationResult(
            valid=False,
            errors=[
                ValidationError(
                    code="STAGE1_BUFFER_MISSING",
                    message=f"Cannot read Stage 1 buffer for {file_path_str}: {exc}",
                )
            ],
        )

    if not has_non_whitespace:
        return ValidationResult(
            valid=False,
            errors=[
                ValidationError(
                    code="STAGE1_BUFFER_MISSING",
                    message=f"Stage 1 buffer contains whitespace only ({size} bytes): {file_path_str}",
                )
            ],
        )

    return ValidationResult(valid=True)


def validate_direct_note(
    file_path: str | Path,
    strict: bool = True,
    repo_root: str | None = None,
) -> ValidationResult:
    """
    Validate an on-disk research note produced via the --direct operational escape hatch ([DIRECT-01], [DIRECT-02]).

    In direct mode:
      - The note must pass standard research note validation (schema, citations, snippets).
      - Code snippets must adhere to the Snippet Compilation & Sanity Gate ([DIRECT-02]).
      - The note MUST record that Stage 2 was bypassed under the --direct escape hatch ([DIRECT-01]).
      - If Stage 1 encountered contradictory/divergent sources, Escalation-Recommended: true must be detected ([EDGE-DIRECT-01]).
    """
    file_path_str = str(file_path)
    validator = ResearchNoteValidator()
    base_result = validator.validate_note(file_path_str, strict=strict, repo_root=repo_root)

    try:
        with open(file_path_str, encoding="utf-8") as fh:
            raw = fh.read()
    except OSError as exc:
        return ValidationResult(
            valid=False,
            errors=[
                ValidationError(
                    code="FILE_READ_ERROR",
                    message=f"Cannot read file: {exc}",
                )
            ],
        )

    lines = raw.splitlines()
    errors = list(base_result.errors)
    warnings = list(base_result.warnings)

    # Map UNTAGGED_UNVERIFIED_SNIPPET to SNIPPET_UNTAGGED if present
    for err in base_result.errors:
        if err.code == "UNTAGGED_UNVERIFIED_SNIPPET":
            errors.append(
                ValidationError(
                    code="SNIPPET_UNTAGGED",
                    message=err.message,
                    line_number=err.line_number,
                )
            )

    # Check for Stage 2 bypass recorded ([DIRECT-01])
    bypass_recorded = False

    # Check frontmatter
    in_preamble = False
    for line in lines:
        stripped = line.strip()
        if not in_preamble:
            if stripped.startswith("# "):
                in_preamble = True
            continue
        if stripped.startswith("## "):
            break
        clean = stripped.lstrip(">").strip().lower()
        if ("stage 2" in clean or "stage-2" in clean or "bypass" in clean or "status" in clean) and "direct" in clean:
            bypass_recorded = True
            break

    # Check ## Invalidation & Antithesis Audit section
    if not bypass_recorded:
        audit_body = _extract_section_body(lines, "## Invalidation & Antithesis Audit")
        audit_text = " ".join(text.lower() for _, text in audit_body)
        if ("stage 2" in audit_text or "stage-2" in audit_text or "adversarial" in audit_text) and ("bypass" in audit_text or "bypassed" in audit_text) and "direct" in audit_text:
            bypass_recorded = True

    if not bypass_recorded:
        errors.append(
            ValidationError(
                code="DIRECT_BYPASS_NOT_RECORDED",
                message="Direct note must record that Stage 2 was bypassed under the --direct escape hatch (in frontmatter or Invalidation & Antithesis Audit section).",
            )
        )

    # Check for [EDGE-DIRECT-01] Ambiguous source escalation flag
    escalation_recommended = False
    for line in lines:
        stripped = line.strip().lower()
        if "escalation-recommended" in stripped and "true" in stripped:
            escalation_recommended = True
            break

    dedup_errors: list[ValidationError] = []
    seen_keys: set[tuple[str, str, int | None]] = set()
    for err in errors:
        key = (err.code, err.message, err.line_number)
        if key not in seen_keys:
            seen_keys.add(key)
            dedup_errors.append(err)

    return ValidationResult(
        valid=len(dedup_errors) == 0,
        errors=dedup_errors,
        warnings=warnings,
        escalation_recommended=escalation_recommended,
    )


def validate_chat_summary(summary_text: str) -> ValidationResult:
    """
    Validate a primary session chat transcript summary against the Bounded Citation Output Invariant ([NOTE-02]).

    Invariants:
      - Output strictly bounded to <= 3 high-impact bullet points ([NOTE-02])
      - Output must contain at least 1 bullet point
      - Output must include a clickable file:// link to the on-disk note
      - Output must include a recommended copy-pasteable next-phase command (/to-spec, /prototype, /grilling, etc.)
      - Raw documentation excerpts, HTML tags (<div, <table, <p>, etc.), and unconstrained scraped markdown are barred
    """
    errors: list[ValidationError] = []
    warnings: list[str] = []

    lines = summary_text.splitlines()

    # 1. Bullet points count
    bullet_lines: list[tuple[int, str]] = []
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped in ("---", "***", "___") or set(stripped) <= {"-", "*", "_"}:
            continue
        if re.match(r"^[-*]\s+\S+", stripped):
            bullet_lines.append((lineno, stripped))

    if len(bullet_lines) > 3:
        errors.append(
            ValidationError(
                code="EXCESSIVE_BULLET_POINTS",
                message=f"Chat summary contains {len(bullet_lines)} bullet points, exceeding the limit of 3 [NOTE-02].",
                line_number=bullet_lines[3][0],
            )
        )
    elif len(bullet_lines) == 0:
        errors.append(
            ValidationError(
                code="CHAT_SUMMARY_MISSING_BULLETS",
                message="Chat summary must contain at least 1 bullet point [NOTE-02].",
            )
        )

    # 2. Clickable file:// link
    if not re.search(r"file://\S+", summary_text):
        errors.append(
            ValidationError(
                code="CHAT_SUMMARY_MISSING_FILE_LINK",
                message="Chat summary must contain a clickable file:// link to the on-disk research note [NOTE-02].",
            )
        )

    # 3. Recommended downstream command
    if not re.search(r"/(to-spec|prototype|grill-with-docs|grilling|implement|to-tickets|wayfinder)\b", summary_text):
        errors.append(
            ValidationError(
                code="CHAT_SUMMARY_MISSING_NEXT_COMMAND",
                message="Chat summary must include a recommended next-phase command (e.g. /to-spec, /prototype, /grilling) [NOTE-02].",
            )
        )

    # 4. Raw HTML tags / unconstrained dump check
    raw_html_match = re.search(r"<\s*(div|p|table|script|style|section|article|span)[\s>]", summary_text, re.IGNORECASE)
    if raw_html_match:
        errors.append(
            ValidationError(
                code="CHAT_SUMMARY_UNCONSTRAINED_DUMP",
                message="Chat summary must not contain raw HTML tags or unconstrained scraped text dumps [NOTE-02].",
            )
        )

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


def format_chat_summary(
    note_path: str,
    bullets: list[str],
    next_command: str = "/to-spec",
    title: str | None = None,
) -> str:
    """
    Format a primary session chat transcript summary adhering to the Bounded Citation Output Invariant ([NOTE-02]).

    Raises ValueError if bullets length is 0 or exceeds 3.
    """
    if len(bullets) == 0:
        raise ValueError("Chat summary must have at least 1 bullet point.")
    if len(bullets) > 3:
        raise ValueError(f"Chat summary bullets cannot exceed 3, got {len(bullets)}.")

    resolved_path = os.path.abspath(note_path)
    filename = os.path.basename(resolved_path)
    file_url = f"file://{resolved_path}"

    heading = f"### Research Findings: {title}" if title else f"### Research Complete: {filename}"
    bullet_text = "\n".join(f"- {b.lstrip('-* ')}" for b in bullets)

    return (
        f"{heading}\n"
        f"{bullet_text}\n\n"
        f"Full research note: [{filename}]({file_url})\n"
        f"Recommended next step: Run `{next_command}` to proceed."
    )


# ---------------------------------------------------------------------------
# Swarm conversation isolation & safety helpers ([ERR-SWARM-03], [ERR-SWARM-04])
# ---------------------------------------------------------------------------


def validate_swarm_conversation_isolation(
    stage1_conversation_id: str | None,
    stage2_conversation_id: str | None,
) -> ValidationResult:
    """
    Enforce strict prohibition of cross-stage subagent conversation reuse ([ERR-SWARM-03], [EPHM-02]).
    """
    errors: list[ValidationError] = []
    if not stage1_conversation_id or not str(stage1_conversation_id).strip():
        errors.append(
            ValidationError(
                code="INVALID_SWARM_CONVERSATION_ID",
                message="Stage 1 conversation ID must be a non-empty string",
            )
        )
    if not stage2_conversation_id or not str(stage2_conversation_id).strip():
        errors.append(
            ValidationError(
                code="INVALID_SWARM_CONVERSATION_ID",
                message="Stage 2 conversation ID must be a non-empty string",
            )
        )
    if stage1_conversation_id and stage2_conversation_id:
        if stage1_conversation_id.strip() == stage2_conversation_id.strip():
            errors.append(
                ValidationError(
                    code="EPHM-02_CONVERSATION_REUSE_DETECTED",
                    message=(
                        f"Cross-stage conversation reuse prohibited ([EPHM-02], [ERR-SWARM-03]). "
                        f"Stage 1 and Stage 2 cannot share conversation ID '{stage1_conversation_id}'."
                    ),
                )
            )
    return ValidationResult(valid=len(errors) == 0, errors=errors)


def safe_write_research_buffer(
    path: str | Path,
    content: str,
) -> tuple[bool, str | None]:
    """
    Safely persist research buffer, catching filesystem errors gracefully ([ERR-SWARM-04]).

    Logs SCRATCH_WRITE_ERROR and returns (False, error_message) on failure without crashing.
    """
    p = Path(path)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return True, None
    except (OSError, PermissionError) as exc:
        err_msg = f"SCRATCH_WRITE_ERROR: Failed to write research buffer to {path}: {exc}"
        logger.error(err_msg)
        return False, err_msg


def resolve_stage1_buffer_path(
    slug: str,
    base_dir: str | Path,
    conversation_id: str | None = None,
) -> Path:
    """
    Resolve slug-scoped buffer path for concurrent swarm isolation ([EDGE-SWARM-02]).
    """
    bdir = Path(base_dir)
    clean_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", slug).strip("-").lower()
    if conversation_id:
        clean_id = re.sub(r"[^a-zA-Z0-9_-]+", "", conversation_id)[:32]
        return bdir / f"{clean_slug}-{clean_id}.stage1.md"
    return bdir / f"{clean_slug}.stage1.md"


def atomic_write_research_note(target_path: str | Path, content: str) -> None:
    """
    Atomically write research note using temporary file replacement ([EDGE-SWARM-02]).
    """
    tp = Path(target_path)
    tp.parent.mkdir(parents=True, exist_ok=True)
    temp_file = tp.parent / f".tmp-{tp.name}-{os.getpid()}-{int(time.time() * 1000)}"
    temp_file.write_text(content, encoding="utf-8")
    os.replace(temp_file, tp)


def resolve_incremental_research_note_path(
    slug: str,
    base_dir: str | Path,
    *,
    archive_existing: bool = False,
) -> tuple[Path, Path | None]:
    """
    Resolve target research note path preventing accidental overwrites ([EDGE-NOTE-01]).

    If <slug>.md exists on disk:
      - If archive_existing=True, moves existing note to base_dir/archive/<slug>-<timestamp>.md
        and returns (target_path, archive_path).
      - If archive_existing=False, generates next revision path <base_dir>/<slug>-v{N}.md
        and returns (revision_path, existing_path).
    """
    bdir = Path(base_dir)
    bdir.mkdir(parents=True, exist_ok=True)
    clean_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", slug).strip("-").lower()
    target = bdir / f"{clean_slug}.md"

    if not target.exists():
        return target, None

    if archive_existing:
        archive_dir = bdir / "archive"
        archive_dir.mkdir(parents=True, exist_ok=True)
        timestamp = time.strftime("%Y%m%d-%H%M%S")
        archived = archive_dir / f"{clean_slug}-{timestamp}.md"
        os.replace(target, archived)
        return target, archived

    version = 2
    while True:
        candidate = bdir / f"{clean_slug}-v{version}.md"
        if not candidate.exists():
            return candidate, target
        version += 1


def validate_contradictory_sources_audit(raw_note: str) -> ValidationResult:
    """
    Validate that contradictory source findings annotate divergence and mark confidence as Medium ([EDGE-SWARM-01]).
    """
    errors: list[ValidationError] = []
    lines = raw_note.splitlines()
    note_lower = raw_note.lower()
    has_conflict_terms = any(term in note_lower for term in ("contradict", "conflicting source", "divergen", "discrepan"))
    if has_conflict_terms:
        invalidation_body = _extract_section_body(lines, "## Invalidation & Antithesis Audit")
        invalidation_text = " ".join(line.lower() for _, line in invalidation_body)
        has_invalidation_divergence = any(
            term in invalidation_text for term in ("divergence", "conflict", "contradict", "discrepan")
        )
        has_medium_confidence = (
            "confidence: medium" in note_lower
            or "medium confidence" in note_lower
            or "confidence rating: medium" in note_lower
        )
        if not has_invalidation_divergence:
            errors.append(
                ValidationError(
                    code="CONTRADICTORY_SOURCE_AUDIT_MISSING",
                    message="Conflicting primary sources detected, but divergence is not documented in '## Invalidation & Antithesis Audit' ([EDGE-SWARM-01]).",
                )
            )
        if not has_medium_confidence:
            errors.append(
                ValidationError(
                    code="CONTRADICTORY_SOURCE_MEDIUM_CONFIDENCE_MISSING",
                    message="Conflicting primary sources detected, but finding confidence is not marked as Medium with rationale ([EDGE-SWARM-01]).",
                )
            )
    return ValidationResult(valid=len(errors) == 0, errors=errors)


def run_self_tests() -> bool:

    """
    Self-test verification suite for ResearchNoteValidator.
    Verifies that compliant notes pass and malformed notes fail deterministically.
    Verifies the presence and executable permissions of scripts/verify-research.sh.
    """
    import tempfile
    import shutil
    import textwrap

    tmp_dir = tempfile.mkdtemp(prefix="research_selftest_")
    validator = ResearchNoteValidator()
    try:
        # 1. Compliant note test
        compliant_note = textwrap.dedent("""\
            # Research Note: Self Test Integrity Probe

            **Date:** 2026-11-06
            **Target Framework:** Polyglot
            **Status:** Verified

            ## Executive Summary
            Self-test validation verification note. Demonstrates 100% compliant schema structure. Ready for testing.

            ## Technical Findings & Verified Behavior

            ```python
            import sys
            _ = sys.version_info
            ```

            ## Citation & Evidence Table

            | Claim | Primary Source | Exact URL Anchor | Source Tier |
            | --- | --- | --- | --- |
            | Python sys version | Python Docs | https://docs.python.org/3/library/sys.html | Tier 1 |

            ## Invalidation & Antithesis Audit

            Grounding verified against standard runtime. [GROUNDED]

            ## Caveats, Constraints & Breaking Changes

            None.

            ## Recommended Next Step

            Proceed to spec synthesis.
        """)
        compliant_path = os.path.join(tmp_dir, "compliant.md")
        with open(compliant_path, "w", encoding="utf-8") as fh:
            fh.write(compliant_note)

        res_comp = validator.validate_note(compliant_path, strict=True)
        if not res_comp.valid:
            print(f"Self-test failed: Compliant note reported invalid: {res_comp.errors}", file=sys.stderr)
            return False

        citation_count, tier_bd = extract_citation_stats(compliant_note.splitlines())
        if citation_count < 1 or tier_bd.get("tier_1", 0) < 1:
            print("Self-test failed: Tier breakdown or citation count calculation incorrect", file=sys.stderr)
            return False

        if not check_snippets_verified(validator, compliant_note.splitlines()):
            print("Self-test failed: Snippet verification failed for compliant note", file=sys.stderr)
            return False

        # 2. Malformed note test
        malformed_note = textwrap.dedent("""\
            # Bad Note
            ## Citation & Evidence Table
            malformed table
        """)
        malformed_path = os.path.join(tmp_dir, "malformed.md")
        with open(malformed_path, "w", encoding="utf-8") as fh:
            fh.write(malformed_note)

        res_mal = validator.validate_note(malformed_path, strict=False)
        if res_mal.valid:
            print("Self-test failed: Malformed note reported valid", file=sys.stderr)
            return False

        # 3. Check scripts/verify-research.sh presence and permissions
        repo_root = Path(__file__).resolve().parent.parent.parent
        cli_sh = repo_root / "scripts" / "verify-research.sh"
        if not cli_sh.is_file():
            print(f"Self-test failed: Missing {cli_sh}", file=sys.stderr)
            return False
        if not os.access(cli_sh, os.X_OK):
            print(f"Self-test failed: {cli_sh} is not executable (+x)", file=sys.stderr)
            return False

        # 4. Check Stage 1 buffer validation ([ERR-SWARM-02])
        s1_empty = os.path.join(tmp_dir, "test.stage1.md")
        with open(s1_empty, "w", encoding="utf-8") as fh:
            pass
        if validator.validate_stage1_buffer(s1_empty).valid:
            print("Self-test failed: Empty stage1 buffer reported valid", file=sys.stderr)
            return False
        s1_ws = os.path.join(tmp_dir, "test_ws.stage1.md")
        with open(s1_ws, "w", encoding="utf-8") as fh:
            fh.write("   \n\t  \n")
        if validator.validate_stage1_buffer(s1_ws).valid:
            print("Self-test failed: Whitespace-only stage1 buffer reported valid", file=sys.stderr)
            return False
        s1_dir = os.path.join(tmp_dir, "test_dir.stage1.md")
        os.makedirs(s1_dir, exist_ok=True)
        if validator.validate_stage1_buffer(s1_dir).valid:
            print("Self-test failed: Directory stage1 buffer reported valid", file=sys.stderr)
            return False
        with open(s1_empty, "w", encoding="utf-8") as fh:
            fh.write("# Stage 1 Content\n")
        if not validator.validate_stage1_buffer(s1_empty).valid:
            print("Self-test failed: Valid stage1 buffer reported invalid", file=sys.stderr)
            return False

        # 5. Check direct note validation and chat summary validation ([DIRECT-01], [NOTE-02])
        direct_note = compliant_note.replace(
            "**Status:** Verified\n",
            "**Status:** Verified (Direct)\n**Stage 2:** Bypassed (--direct)\n",
        ).replace(
            "Grounding verified against standard runtime. [GROUNDED]",
            "Stage 2 bypassed under --direct escape hatch. [GROUNDED]",
        )
        direct_path = os.path.join(tmp_dir, "direct.md")
        with open(direct_path, "w", encoding="utf-8") as fh:
            fh.write(direct_note)
        if not validator.validate_direct_note(direct_path).valid:
            print("Self-test failed: Valid direct note reported invalid", file=sys.stderr)
            return False

        summary_text = format_chat_summary(direct_path, ["Point 1", "Point 2"], next_command="/to-spec")
        if not validate_chat_summary(summary_text).valid:
            print("Self-test failed: Formatted chat summary reported invalid", file=sys.stderr)
            return False

        print("✓ Self-test passed: research note validator verified with 100% compliance across assets.")
        return True
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------


def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="verify-research.sh",
        description="Zero-dependency mechanical research note validator CLI.",
    )
    parser.add_argument(
        "--validate",
        "-v",
        dest="note_path",
        default=None,
        help="Path to research note markdown file",
    )
    parser.add_argument(
        "--validate-stage1",
        dest="stage1_path",
        default=None,
        help="Path to Stage 1 thesis buffer (.scratch/research/<slug>.stage1.md) to validate",
    )
    parser.add_argument(
        "--direct",
        action="store_true",
        help="Validate research note under direct mode rules (--direct escape hatch) ([DIRECT-01], [DIRECT-02])",
    )
    parser.add_argument(
        "--validate-summary",
        dest="summary_target",
        metavar="SUMMARY_TEXT_OR_FILE",
        default=None,
        help="Validate primary session chat transcript summary against [NOTE-02]",
    )
    parser.add_argument(
        "positional_path",
        nargs="?",
        default=None,
        help="Path to research note markdown file (positional)",
    )
    parser.add_argument(
        "--strict",
        "-s",
        action="store_true",
        help="Enable strict validation including snippet tags and full schema",
    )
    parser.add_argument(
        "--json",
        "-j",
        action="store_true",
        help="Emit machine-readable JSON output on stdout",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Execute validator self-test suite",
    )

    args = parser.parse_args(argv[1:])

    if args.self_test:
        success = run_self_tests()
        return 0 if success else 1

    if args.summary_target:
        if os.path.exists(args.summary_target):
            try:
                with open(args.summary_target, encoding="utf-8") as fh:
                    summary_content = fh.read()
            except OSError as exc:
                print(f"✗ INVALID: Cannot read summary file: {exc}", file=sys.stderr)
                return 1
        else:
            summary_content = args.summary_target

        result = validate_chat_summary(summary_content)
        if args.json:
            payload = {
                "valid": result.valid,
                "errors": [
                    {
                        "code": error.code,
                        "message": error.message,
                        "line_number": error.line_number,
                    }
                    for error in result.errors
                ],
                "warnings": result.warnings,
            }
            print(json.dumps(payload, indent=2))
            return 0 if result.valid else 1
        else:
            if result.valid:
                print("✓ VALID: Chat summary adheres to Bounded Citation Output Invariant ([NOTE-02])")
                return 0
            else:
                print("✗ INVALID: Chat summary violation", file=sys.stderr)
                for error in result.errors:
                    loc = f" (line {error.line_number})" if error.line_number is not None else ""
                    print(f"  [{error.code}]{loc} {error.message}", file=sys.stderr)
                return 1

    if args.stage1_path:
        validator = ResearchNoteValidator()
        result = validator.validate_stage1_buffer(args.stage1_path)
        if args.json:
            payload = {
                "valid": result.valid,
                "errors": [
                    {
                        "code": error.code,
                        "message": error.message,
                        "line_number": error.line_number,
                    }
                    for error in result.errors
                ],
                "warnings": result.warnings,
            }
            print(json.dumps(payload, indent=2))
            return 0 if result.valid else 1
        else:
            if result.valid:
                size = os.path.getsize(args.stage1_path) if os.path.exists(args.stage1_path) else 0
                print(f"✓ VALID: Stage 1 buffer {args.stage1_path} ({size} bytes)")
                return 0
            else:
                print(f"✗ INVALID: Stage 1 buffer {args.stage1_path}", file=sys.stderr)
                for error in result.errors:
                    print(f"  [{error.code}] {error.message}", file=sys.stderr)
                return 1

    target_path = args.note_path or args.positional_path
    if not target_path:
        parser.print_help(sys.stderr)
        return 1

    validator = ResearchNoteValidator()
    if args.direct:
        result = validator.validate_direct_note(target_path, strict=args.strict)
    else:
        result = validator.validate_note(target_path, strict=args.strict)

    try:
        with open(target_path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        lines = []

    citation_count, tier_breakdown = extract_citation_stats(lines)
    snippets_verified = check_snippets_verified(validator, lines)

    if args.json:
        payload = {
            "valid": result.valid,
            "errors": [
                {
                    "code": error.code,
                    "message": error.message,
                    "line_number": error.line_number,
                }
                for error in result.errors
            ],
            "warnings": result.warnings,
            "citation_count": citation_count,
            "tier_breakdown": tier_breakdown,
            "snippets_verified": snippets_verified,
            "escalation_recommended": getattr(result, "escalation_recommended", False),
        }
        print(json.dumps(payload, indent=2))
        return 0 if result.valid else 1
    else:
        if result.valid:
            mode_desc = "direct mode, " if args.direct else ""
            print(f"✓ VALID: {target_path} ({mode_desc}{citation_count} citations, snippets verified: {snippets_verified})")
            if getattr(result, "escalation_recommended", False):
                print("  ⚠ Escalation recommended: ambiguous or divergent sources detected ([EDGE-DIRECT-01])")
            for warning in result.warnings:
                print(f"  ⚠ {warning}")
            return 0
        else:
            print(f"✗ INVALID: {target_path}", file=sys.stderr)
            for error in result.errors:
                loc = f" (line {error.line_number})" if error.line_number is not None else ""
                print(f"  [{error.code}]{loc} {error.message}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv))


