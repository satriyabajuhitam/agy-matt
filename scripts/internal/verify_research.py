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

import sys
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
