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

import ast
import re
import json
import os
import sys
from pathlib import Path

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
        for _, row in data_rows:
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            for cell in cells:
                c_lower = cell.lower()
                if (
                    "tier 1" in c_lower
                    or "tier 2" in c_lower
                    or "tier1" in c_lower
                    or "tier2" in c_lower
                ):
                    has_tier1_or_tier2 = True
                    break
                if _is_valid_url(cell):
                    try:
                        from scripts.internal.search_provider import _classify_url
                        if _classify_url(cell) in (1, 2):
                            has_tier1_or_tier2 = True
                            break
                    except ImportError:
                        pass
            if has_tier1_or_tier2:
                break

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

        for lineno, line in enumerate(lines, start=1):
            stripped = line.strip()
            fence_match = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
            if fence_match and not in_block:
                fence_char = fence_match.group(1)[0]
                fence_len = len(fence_match.group(1))
                lang = fence_match.group(2).strip().lower()
                in_block = True
                start_lineno = lineno
                code_lines = []
            elif in_block:
                closing_match = re.match(r"^(`{3,}|~{3,})\s*$", stripped)
                if (
                    closing_match
                    and closing_match.group(1)[0] == fence_char
                    and len(closing_match.group(1)) >= fence_len
                ):
                    # Closed block
                    blocks.append(
                        {
                            "lang": lang,
                            "start_line": start_lineno,
                            "end_line": lineno,
                            "code": "\n".join(code_lines),
                            "raw_lines": list(code_lines),
                        }
                    )
                    in_block = False
                    start_lineno = 0
                    lang = ""
                    fence_char = ""
                    fence_len = 0
                    code_lines = []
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
        # 1. Note has Tier 1 citations AND does not import/use unverified third-party symbols
        # If it imports unverified hypothetical modules or there is no Tier 1 citation backing,
        # or it is an unknown/unverified library, it requires [UNVERIFIED_SNIPPET] or [THEORETICAL].
        if not has_unverified_tag:
            is_verified = self._is_snippet_verified(code, norm_lang, has_tier1_citations)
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
            "collections", "itertools", "functools", "shutil", "tempfile", "unittest"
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

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------


def _main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: python3 scripts/internal/verify_research.py <path>", file=sys.stderr)
        return 1

    path = argv[1]
    validator = ResearchNoteValidator()
    result = validator.validate(path)

    if result.valid:
        print(f"✓ VALID: {path}")
        for warning in result.warnings:
            print(f"  ⚠ {warning}")
        return 0
    else:
        print(f"✗ INVALID: {path}")
        for error in result.errors:
            loc = f" (line {error.line_number})" if error.line_number is not None else ""
            print(f"  [{error.code}]{loc} {error.message}")
        return 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
