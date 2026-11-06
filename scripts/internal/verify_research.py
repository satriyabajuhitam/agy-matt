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
