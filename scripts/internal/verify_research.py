"""scripts/internal/verify_research.py — Zero-dependency research note validator (< 300 lines)."""
from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import urllib.parse

REQUIRED_HEADERS: list[str] = ["## Citation & Evidence Table", "## Invalidation & Antithesis Audit"]
SCHEMA_REQUIRED_HEADERS: list[str] = [
    "## Executive Summary", "## Technical Findings & Verified Behavior", "## Citation & Evidence Table",
    "## Invalidation & Antithesis Audit", "## Caveats, Constraints & Breaking Changes", "## Recommended Next Step",
]
REQUIRED_CITATION_COLUMNS: tuple[str, ...] = ("Claim", "Primary Source", "Exact URL Anchor", "Source Tier")
REQUIRED_FRONTMATTER_KEYS: tuple[str, ...] = ("Date", "Target Framework", "Status")
_STDLIB_PYTHON: frozenset[str] = frozenset({
    "argparse", "ast", "collections", "dataclasses", "functools", "hashlib", "itertools", "json", "logging",
    "math", "os", "pathlib", "re", "shutil", "subprocess", "sys", "tempfile", "time", "typing", "unittest", "urllib",
})


@dataclass
class ValidationError:
    code: str
    message: str
    line_number: int | None = None


@dataclass
class ValidationResult:
    valid: bool
    errors: list[ValidationError] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    escalation_recommended: bool = False


def _is_separator_row(row: str) -> bool:
    s = row.strip().strip("|").strip()
    return bool(s) and all(c.strip().replace("-", "").replace(" ", "") == "" for c in s.split("|"))

def _is_valid_url(text: str) -> bool:
    try:
        res = urllib.parse.urlparse(text.strip())
        return res.scheme in ("http", "https") and bool(res.netloc)
    except ValueError:
        return False

def _extract_section_body(lines: list[str], header: str) -> list[tuple[int, str]]:
    in_sec, body = False, []
    for ln_no, line in enumerate(lines, start=1):
        if line.startswith(header):
            in_sec = True
        elif in_sec:
            if line.startswith("## ") and not line.startswith(header):
                break
            body.append((ln_no, line))
    return body

def _read_lines(file_path: str) -> tuple[list[str] | None, ValidationResult | None]:
    try:
        return Path(file_path).read_text(encoding="utf-8").splitlines(), None
    except OSError as exc:
        return None, ValidationResult(False, [ValidationError("FILE_READ_ERROR", f"Cannot read file: {exc}")])
def _check_bracket_balance(code: str) -> str | None:
    stack: list[tuple[str, int]] = []
    pairs = {")": "(", "}": "{", "]": "["}
    for ln_no, line in enumerate(code.splitlines(), start=1):
        clean, in_q, esc = line.split("//", 1)[0].split("#", 1)[0], None, False
        for ch in clean:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif in_q:
                in_q = None if ch == in_q else in_q
            elif ch in ('"', "'", "`"):
                in_q = ch
            elif ch in ("(", "{", "["):
                stack.append((ch, ln_no))
            elif ch in (")", "}", "]"):
                if not stack or stack[-1][0] != pairs[ch]:
                    return f"Bracket mismatch '{ch}' at line {ln_no}"
                stack.pop()
    return f"Unclosed bracket '{stack[-1][0]}' at line {stack[-1][1]}" if stack else None
def _extract_code_blocks(lines: list[str]) -> tuple[list[dict[str, object]], list[ValidationError]]:
    blocks: list[dict[str, object]] = []
    errors: list[ValidationError] = []
    in_blk, start_ln, lang, f_ch, f_len, sec = False, 0, "", "", 0, ""
    code_lines: list[str] = []
    for ln_no, line in enumerate(lines, start=1):
        s = line.strip()
        sec = s if s.startswith("## ") else sec
        if not in_blk:
            if re.match(r"^`{1,2}[a-zA-Z0-9_-]*\s*$", s):
                errors.append(ValidationError("MALFORMED_CODE_FENCE", f"Malformed fence at line {ln_no}", ln_no))
            elif (m := re.match(r"^(`{3,}|~{3,})(.*)$", s)):
                seq, info = m.group(1), m.group(2).strip()
                if seq[0] == "`" and "`" in info:
                    errors.append(ValidationError("MALFORMED_CODE_FENCE", f"Info string has backticks at line {ln_no}", ln_no))
                    if info.endswith("```") or s.endswith("```"):
                        continue
                f_ch, f_len, lang, in_blk, start_ln, code_lines = seq[0], len(seq), info.lower(), True, ln_no, []
        elif (m := re.match(r"^(`{3,}|~{3,})(.*)$", s)) and m.group(1)[0] == f_ch and len(m.group(1)) >= f_len:
            if not m.group(2).strip():
                blocks.append({"lang": lang, "start_line": start_ln, "code": "\n".join(code_lines), "section": sec})
                in_blk, code_lines = False, []
            else:
                errors.append(ValidationError("MALFORMED_CODE_FENCE", f"Closing fence trailing chars at line {ln_no}", ln_no))
                code_lines.append(line)
        else:
            code_lines.append(line)
    if in_blk:
        errors.append(ValidationError("MALFORMED_CODE_FENCE", f"Unclosed code fence at line {start_ln}", start_ln))
    return blocks, errors


def _is_snippet_verified(code: str, lang: str, has_tier1: bool) -> bool:
    if not has_tier1 or lang not in ("python", "py"):
        return False
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return True
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] not in _STDLIB_PYTHON for a in node.names):
            return False
        if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] not in _STDLIB_PYTHON:
            return False
    return True


class ResearchNoteValidator:
    """Validates a research note markdown file against structural schema and snippet rules."""

    def _check_citations(self, lines: list[str], errors: list[ValidationError], strict_schema: bool) -> None:
        hdr_ln = next((i for i, ln in enumerate(lines, 1) if ln.strip() == "## Citation & Evidence Table"), None)
        if hdr_ln is None:
            return
        pipe_rows = [(ln, r) for ln, r in _extract_section_body(lines, "## Citation & Evidence Table") if "|" in r]
        if not pipe_rows or not any(_is_separator_row(r) for _, r in pipe_rows):
            errors.append(ValidationError("MALFORMED_CITATION_TABLE", "Citation Table missing rows or separator.", hdr_ln))
            return
        if strict_schema and (miss := [c for c in REQUIRED_CITATION_COLUMNS if c.lower() not in pipe_rows[0][1].lower()]):
            errors.append(ValidationError("SCHEMA_VIOLATION_MISSING_COLUMNS", f"Missing columns: {miss}", pipe_rows[0][0]))
        data_rows = [(ln, r) for ln, r in pipe_rows if not _is_separator_row(r)][1:]
        if not data_rows:
            errors.append(ValidationError("NO_CITATIONS", "Citation Table has no data rows.", hdr_ln))
        elif not any(_is_valid_url(c) for _, r in data_rows for c in r.strip().strip("|").split("|")):
            errors.append(ValidationError("MALFORMED_CITATION_TABLE", "No valid http/https URL in Citation Table.", hdr_ln))
        elif strict_schema:
            has_t12 = False
            for ln, row in data_rows:
                low = row.lower()
                if "tier 3" in low or "tier3" in low:
                    errors.append(ValidationError("UNTRUSTED_TIER3_CITATION", "Tier 3 source requires Tier 1/2 proof.", ln))
                if any(t in low for t in ("tier 1", "tier1", "tier 2", "tier2")):
                    has_t12 = True
            if not has_t12:
                errors.append(ValidationError("NO_TIER1_OR_TIER2_CITATIONS", "At least one Tier 1 or Tier 2 citation required."))

    def validate(self, file_path: str) -> ValidationResult:
        lines, err_res = _read_lines(file_path)
        if err_res is not None or lines is None:
            return err_res or ValidationResult(False)
        present = {ln.strip() for ln in lines}
        errors = [ValidationError("MISSING_REQUIRED_HEADER", f"Missing '{h}'") for h in REQUIRED_HEADERS if h not in present]
        self._check_citations(lines, errors, strict_schema=False)
        return ValidationResult(valid=not errors, errors=errors)

    def validate_schema(self, file_path: str) -> ValidationResult:
        lines, err_res = _read_lines(file_path)
        if err_res is not None or lines is None:
            return err_res or ValidationResult(False)
        errors: list[ValidationError] = []
        first_ln = next(((i, ln.strip()) for i, ln in enumerate(lines, 1) if ln.strip()), (1, ""))
        if not first_ln[1].startswith("# Research Note:") or not first_ln[1][16:].strip():
            errors.append(ValidationError("MISSING_RESEARCH_NOTE_HEADER", "Top-level '# Research Note: <Topic>' required.", first_ln[0]))
        in_preamble, found_keys = False, set()
        for lineno, line in enumerate(lines, 1):
            s = line.strip()
            if not in_preamble:
                in_preamble = s.startswith("# ")
                continue
            if s.startswith("## "):
                break
            clean = s.lstrip(">").strip().replace(":**", ":").replace("**", "")
            if ":" in clean:
                k, v = (part.strip() for part in clean.split(":", 1))
                for req in REQUIRED_FRONTMATTER_KEYS:
                    if k.lower() == req.lower() or (req == "Target Framework" and k.lower().startswith("target framework")):
                        found_keys.add(req) if v else errors.append(ValidationError("INVALID_FRONTMATTER", f"Frontmatter '{req}' empty.", lineno))
        if (missing := [k for k in REQUIRED_FRONTMATTER_KEYS if k not in found_keys]):
            errors.append(ValidationError("INVALID_FRONTMATTER", f"Missing frontmatter keys: {missing}"))
        summary_txt = " ".join(ln for _, ln in _extract_section_body(lines, "## Executive Summary") if ln.strip())
        if summary_txt and len([s for s in re.split(r"(?<=[.!?])\s+", summary_txt.strip()) if s.strip()]) > 3:
            errors.append(ValidationError("EXECUTIVE_SUMMARY_TOO_LONG", "Executive Summary exceeds 3 sentences."))
        present_hdrs = {ln.strip(): i for i, ln in enumerate(lines, 1) if ln.strip() in SCHEMA_REQUIRED_HEADERS}
        for hdr in SCHEMA_REQUIRED_HEADERS:
            if hdr not in present_hdrs:
                errors.append(ValidationError("MISSING_REQUIRED_HEADER", f"Missing '{hdr}'"))
            elif not [ln for _, ln in _extract_section_body(lines, hdr) if ln.strip() and not ln.strip().startswith("## ")]:
                errors.append(ValidationError("EMPTY_REQUIRED_SECTION", f"Section '{hdr}' is empty.", present_hdrs[hdr]))
        self._check_citations(lines, errors, strict_schema=True)
        return ValidationResult(valid=not errors, errors=errors)

    def validate_snippets(self, file_path: str) -> ValidationResult:
        lines, err_res = _read_lines(file_path)
        if err_res is not None or lines is None:
            return err_res or ValidationResult(False)
        blocks, errors = _extract_code_blocks(lines)
        has_t1 = any("tier 1" in r.lower() or "tier1" in r.lower() for _, r in _extract_section_body(lines, "## Citation & Evidence Table"))
        for block in blocks:
            if block["section"] == "## Invalidation & Antithesis Audit":
                continue
            code, lang, start_ln = str(block["code"]), str(block["lang"]).split()[0] if str(block["lang"]) else "", int(str(block["start_line"]))
            if lang in ("python", "py"):
                try:
                    ast.parse(code)
                except SyntaxError as exc:
                    errors.append(ValidationError("SNIPPET_SYNTAX_ERROR", f"Python syntax error: {exc.msg}", start_ln + (exc.lineno or 1) - 1))
            elif lang in ("typescript", "ts", "javascript", "js", "go", "golang", "rust", "rs"):
                if (b_err := _check_bracket_balance(code)) is not None:
                    errors.append(ValidationError("SNIPPET_SYNTAX_ERROR", f"{lang} syntax error: {b_err}", start_ln))
            ctx = " ".join(lines[max(0, start_ln - 6) : start_ln - 1]) + "\n" + code
            if "[UNVERIFIED_SNIPPET]" not in ctx and "[THEORETICAL]" not in ctx and not (_is_snippet_verified(code, lang, has_t1) or (has_t1 and ("[VERIFIED]" in ctx or "[GROUNDED]" in ctx))):
                errors.append(ValidationError("UNTAGGED_UNVERIFIED_SNIPPET", f"Snippet at line {start_ln} needs verification or [UNVERIFIED_SNIPPET].", start_ln))
        return ValidationResult(valid=not errors, errors=errors)

    def validate_note(self, file_path: str, strict: bool = False, repo_root: str | None = None) -> ValidationResult:
        if strict:
            errs = self.validate_schema(file_path).errors + self.validate_snippets(file_path).errors
            return ValidationResult(valid=not errs, errors=errs)
        return self.validate(file_path)


def validate_note(file_path: str, strict: bool = False, repo_root: str | None = None) -> ValidationResult:
    return ResearchNoteValidator().validate_note(file_path, strict=strict, repo_root=repo_root)

def extract_citation_stats(lines: list[str]) -> tuple[int, dict[str, int]]:
    rows = [(ln, r) for ln, r in _extract_section_body(lines, "## Citation & Evidence Table") if "|" in r and not _is_separator_row(r)][1:]
    t1 = sum(1 for _, r in rows if "tier 1" in r.lower() or "tier1" in r.lower())
    t2 = sum(1 for _, r in rows if "tier 2" in r.lower() or "tier2" in r.lower())
    return len(rows), {"tier_1": t1, "tier_2": t2, "tier_3": max(0, len(rows) - t1 - t2)}

def validate_stage1_buffer(file_path: str | Path | None) -> ValidationResult:
    if not file_path or not str(file_path).strip() or not os.path.isfile(str(file_path)) or not Path(file_path).read_text(encoding="utf-8", errors="replace").strip():
        return ValidationResult(False, [ValidationError("STAGE1_BUFFER_MISSING", f"Missing or empty Stage 1 buffer: {file_path}")])
    return ValidationResult(True)

def validate_direct_note(file_path: str | Path, strict: bool = True, repo_root: str | None = None) -> ValidationResult:
    res = ResearchNoteValidator().validate_note(str(file_path), strict=strict, repo_root=repo_root)
    raw = Path(file_path).read_text(encoding="utf-8") if os.path.isfile(str(file_path)) else ""
    errors = list(res.errors)
    if "direct" not in raw.lower() or "bypass" not in raw.lower():
        errors.append(ValidationError("DIRECT_BYPASS_NOT_RECORDED", "Direct mode bypass must be recorded."))
    return ValidationResult(valid=not errors, errors=errors, escalation_recommended="escalation-recommended: true" in raw.lower())

def _main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="agy-matt research", description="Zero-dependency research note validator.")
    p.add_argument("--validate", "-v", dest="note_path", default=None)
    p.add_argument("--validate-stage1", dest="stage1_path", default=None)
    p.add_argument("--direct", action="store_true")
    p.add_argument("positional_path", nargs="?", default=None)
    p.add_argument("--strict", "-s", action="store_true")
    p.add_argument("--json", "-j", action="store_true")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args(argv[1:])
    if args.self_test:
        with tempfile.TemporaryDirectory(prefix="research_smoke_") as tmp:
            sp = Path(tmp) / "smoke.md"
            sp.write_text("# Research Note: Smoke\n**Date:** 2026-12-01\n**Target Framework:** Python\n**Status:** Verified\n\n## Executive Summary\nOk.\n\n## Technical Findings & Verified Behavior\n```python\nimport sys\n```\n\n## Citation & Evidence Table\n| Claim | Primary Source | Exact URL Anchor | Source Tier |\n| --- | --- | --- | --- |\n| Py | Docs | https://docs.python.org/3/ | Tier 1 |\n\n## Invalidation & Antithesis Audit\n[GROUNDED]\n\n## Caveats, Constraints & Breaking Changes\nNone.\n\n## Recommended Next Step\n/to-spec\n", encoding="utf-8")
            ok = ResearchNoteValidator().validate_note(str(sp), strict=True).valid
            if ok:
                print("✓ Self-test passed: research note validator verified.")
            return 0 if ok else 1
    target = args.stage1_path or args.note_path or args.positional_path
    if not target:
        p.print_help(sys.stderr)
        return 1
    res = validate_stage1_buffer(args.stage1_path) if args.stage1_path else (validate_direct_note(target, strict=bool(args.strict)) if args.direct else ResearchNoteValidator().validate_note(target, strict=bool(args.strict)))
    c_cnt, t_bd = extract_citation_stats(Path(target).read_text(encoding="utf-8").splitlines() if os.path.isfile(target) else [])
    if args.json:
        print(json.dumps({"valid": res.valid, "errors": [{"code": e.code, "message": e.message, "line_number": e.line_number} for e in res.errors], "warnings": res.warnings, "citation_count": c_cnt, "tier_breakdown": t_bd}, indent=2))
    elif res.valid:
        print(f"✓ VALID: {target} ({c_cnt} citations)")
    else:
        for err in res.errors:
            print(f"  [{err.code}] {err.message}", file=sys.stderr)
    return 0 if res.valid else 1

main = _main
if __name__ == "__main__":
    sys.exit(_main(sys.argv))
