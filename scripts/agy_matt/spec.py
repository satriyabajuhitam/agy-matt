"""
scripts/agy_matt/spec.py

Zero-dependency specification engine, brownfield delta reconciler, and
deterministic feature branch preflight gate for agy-matt.
Implements SpecASTParser, SpecValidator, SpecReconciler (Additive Scenario
Merging), SpecBaselineDiffChecker, SpecCoverageChecker, SpecSeamVerifier,
and `spec --preflight <slug>` using Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import ast
from collections.abc import Sequence
from contextlib import redirect_stderr
from dataclasses import dataclass, field
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Literal, TypedDict

__all__ = [
    "DriftFinding",
    "Requirement",
    "Scenario",
    "SpecAST",
    "SpecASTParser",
    "SpecBaselineDiffChecker",
    "SpecCoverageChecker",
    "SpecDriftChecker",
    "SpecDriftReport",
    "SpecPreflightError",
    "SpecPreflightResult",
    "SpecReconciler",
    "SpecSeamVerifier",
    "SpecValidationReport",
    "SpecValidationStats",
    "SpecValidator",
    "auto_discover_spec_and_issues",
    "build_spec_parser",
    "main",
    "parse_spec_cli_args",
    "run_spec_preflight",
]

_SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_CUSTOM_DOMAIN_TOKEN_SPLIT_RE = re.compile(r"""[\s`"'\(\)\[\]]+""")
_EXCLUDED_INCEPTION_SEGMENTS: frozenset[str] = frozenset(
    {".scratch", ".worktrees", ".agents", "node_modules", ".git"}
)
_CANONICAL_INCEPTION_FILENAMES: frozenset[str] = frozenset(
    {"GLOSSARY.md", "GLOSSARY-MAP.md", "CONTEXT.md"}
)
_PLACEHOLDER_TOKEN_RE = re.compile(r"<[A-Za-z0-9_.-]+>")
_PLACEHOLDER_SPLIT_RE = re.compile(r"(<[A-Za-z0-9_.-]+>)")
_PLACEHOLDER_SEGMENT_PATTERN = r"(?![.]{1,2}(?:/|\Z))[A-Za-z0-9._-]+"
_LITERAL_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_TEMPLATE_SEGMENT_RE = re.compile(r"^(?:[A-Za-z0-9_.-]|<[A-Za-z0-9_.-]+>)+$")
_GREENFIELD_CONTRACT_RE = re.compile(
    r"(?i)\b(?:greenfield|new\s+(?:public\s+)?interface\s+contract|vertical\s+slice\s+scaffolding|to\s+be\s+created|scaffold(?:ed)?\s+in\s+ticket)\b"
)
_FENCE_OPEN_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
_BLANK_LINE_RE = re.compile(r"\r?\n[ \t]*\r?\n")
_UNVERIFIED_TAG_RE = re.compile(r"\[\s*\u26a0\ufe0f?\s*UNVERIFIED\s*\]")
_ACK_TAG_RE = re.compile(r"\[\s*\u23f3\s*ACK\s*\]")
_ASSUMPTION_TAG_RE = re.compile(r"\[\s*(?:\u26a0\ufe0f?\s*UNVERIFIED|\u23f3\s*ACK)\s*\]")
_SCHEDULED_TEST_COMMITMENT_RE = re.compile(
    r"(?i)(?:\btest\s*:|\bverify\s*:|\bscheduled\s+test\b|\bempirical\s+test\b"
    r"|\bpytest\b|\bunittest\b|\bvitest\b|\bjest\b|\bgo\s+test\b|\bcargo\s+test\b"
    r"|(?<![A-Za-z0-9_])tests/)"
)


_LINE_BREAK_CHARS = frozenset("\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")


def _mask_preserving_newlines(segment: str) -> str:
    # Preserve every str.splitlines() boundary so masked and unmasked line indices stay aligned.
    return "".join(ch if ch in _LINE_BREAK_CHARS else " " for ch in segment)


def _mask_fenced_blocks(content: str) -> str:
    """Replace fenced code block lines with spaces while preserving line endings."""
    out: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    for line in content.splitlines(keepends=True):
        eol = ""
        body = line
        if line.endswith("\r\n"):
            body, eol = line[:-2], "\r\n"
        elif line and line[-1] in _LINE_BREAK_CHARS:
            body, eol = line[:-1], line[-1]

        if not in_fence:
            m_open = _FENCE_OPEN_RE.match(body)
            if m_open:
                marker = m_open.group(1)
                info = m_open.group(2)
                if marker[0] == "~" or "`" not in info:
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    out.append((" " * len(body)) + eol)
                    continue
            out.append(line)
        else:
            out.append((" " * len(body)) + eol)
            close_re = re.compile(rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}[ \t]*$")
            if close_re.match(body):
                in_fence = False

    return "".join(out)


def _mask_markdown_exemptions(
    content: str,
    *,
    mask_inline_code: bool = True,
    mask_html_comments: bool = True,
) -> str:
    """Mask fenced code blocks, optional HTML comments, and optional inline code spans while preserving newlines."""
    text = _mask_fenced_blocks(content)
    out: list[str] = []
    n = len(text)
    i = 0

    while i < n:
        if text[i] == "`":
            run_end = i
            while run_end < n and text[run_end] == "`":
                run_end += 1
            tick_len = run_end - i

            # Find matching closing run of exact tick_len within the same paragraph (cannot cross blank lines).
            search_pos = run_end
            close_start = -1
            while search_pos < n:
                idx = text.find("`", search_pos)
                if idx == -1 or _BLANK_LINE_RE.search(text, run_end, idx):
                    break
                c_end = idx
                while c_end < n and text[c_end] == "`":
                    c_end += 1
                if c_end - idx == tick_len:
                    close_start = idx
                    close_end = c_end
                    break
                search_pos = c_end

            if close_start != -1:
                span = text[i:close_end]
                out.append(_mask_preserving_newlines(span) if mask_inline_code else span)
                i = close_end
                continue

            out.append(text[i:run_end])
            i = run_end
            continue

        if text.startswith("<!--", i):
            end_comment = text.find("-->", i + 4)
            if end_comment != -1:
                end_pos = end_comment + 3
                comment = text[i:end_pos]
                out.append(_mask_preserving_newlines(comment) if mask_html_comments else comment)
                i = end_pos
                continue

        out.append(text[i])
        i += 1

    return "".join(out)


def _confine_workspace_target(raw_target: str, workspace_root: Path | str | None) -> Path:
    cleaned = raw_target.strip()
    if not cleaned or "\x00" in cleaned:
        raise ValueError(f"Invalid target specification path: {raw_target!r}")
    norm = cleaned.replace("\\", "/")
    rel = Path(norm)
    if (
        rel.is_absolute()
        or cleaned.startswith(("/", "\\"))
        or (len(cleaned) >= 2 and cleaned[1] == ":" and cleaned[0].isalpha())
        or ".." in rel.parts
        or ".." in norm.split("/")
    ):
        raise ValueError(f"Path traversal or absolute path rejected in target spec header: {raw_target!r}")
    root = (Path(workspace_root) if workspace_root is not None else Path.cwd()).resolve()
    resolved = (root / rel).resolve()
    if resolved == root or not resolved.is_relative_to(root):
        raise ValueError(f"Target specification path escapes workspace root '{root}': {raw_target!r}")
    return resolved


def _resolve_workspace_domain_target(domain: str, workspace_root: Path | str | None) -> Path:
    cleaned = domain.strip()
    norm = cleaned.replace("\\", "/")
    parts = norm.split("/")
    if (
        not cleaned
        or "\x00" in cleaned
        or cleaned.startswith(("/", "\\"))
        or (len(cleaned) >= 2 and cleaned[1] == ":" and cleaned[0].isalpha())
        or ".." in parts
        or "." in parts
    ):
        raise ValueError(f"Invalid target domain in specification header: {domain!r}")
    return _confine_workspace_target(f"docs/specs/{cleaned}/spec.md", workspace_root)


def _resolve_workspace_target(raw_target: str, workspace_root: Path | str | None) -> Path:
    return _confine_workspace_target(raw_target, workspace_root)


class SpecValidationStats(TypedDict, total=False):
    domain: str
    total_scenarios: int
    added_requirements: int
    modified_requirements: int
    removed_requirements: int
    requirements: int
    unverified_assumptions: int
    acked_assumptions: int


class SpecValidationReport(TypedDict):
    valid: bool
    errors: list[str]
    warnings: list[str]
    stats: SpecValidationStats


class BaselineScenarioEntry(TypedDict):
    requirement: str
    tag: str
    name: str
    raw_title: str
    steps: list[str]
    raw_text: str


class DiffCheckReport(TypedDict, total=False):
    valid: bool
    omitted_scenarios: list[BaselineScenarioEntry]
    intact_scenarios: list[BaselineScenarioEntry]
    total_baseline: int
    removed_requirements: list[str]
    delta_file: str
    target_file: str
    restored: bool
    advisory_notices: list[str]


class CoverageMapped(TypedDict):
    requirements: dict[str, list[str]]
    scenarios: dict[str, list[str]]


class CoverageReport(TypedDict, total=False):
    covered: bool
    coverage_percent: float
    total_requirements: int
    covered_requirements: list[str]
    uncovered_requirements: list[str]
    total_scenarios: int
    covered_scenarios: list[str]
    uncovered_scenarios: list[str]
    anatomy_errors: list[str]
    mapped: CoverageMapped
    errors: list[str]
    auto_discovered: dict[str, str]


class SeamVerificationReport(TypedDict):
    valid: bool
    spec_file: str
    verified_seams: list[str]
    greenfield_contracts: list[str]
    errors: list[str]


class DriftFinding(TypedDict):
    spec_file: str
    category: Literal["missing_path", "missing_symbol", "lingering_assumption_tag"]
    requirement: str
    target: str
    line: int
    message: str


class SpecDriftReport(TypedDict):
    status: Literal["CLEAN", "DRIFT_DETECTED", "ERROR"]
    exit_code: int
    checked_specs: list[str]
    drift_count: int
    findings: list[DriftFinding]
    errors: list[str]


@dataclass(frozen=True, slots=True)
class SpecPreflightResult:
    """Structured outcome returned by run_spec_preflight()."""

    ok: bool
    slug: str
    branch: str
    action: str
    committed_inception_docs: list[str]
    message: str

    def to_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "slug": self.slug,
            "branch": self.branch,
            "action": self.action,
            "committed_inception_docs": list(self.committed_inception_docs),
            "status": "PREFLIGHT_OK" if self.ok else "PREFLIGHT_FAILED",
            "message": self.message,
        }


class SpecPreflightError(RuntimeError):
    """Raised when the feature branch inception gate rejects execution."""

    def __init__(self, code: str, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code


@dataclass
class Scenario:
    """Represents a Given/When/Then behavioral scenario in a specification."""

    name: str
    tag: str | None = None
    steps: list[str] = field(default_factory=list)
    raw_text: str = ""

    @property
    def raw_title(self) -> str:
        if self.tag:
            return f"[{self.tag}] {self.name}"
        return self.name


@dataclass
class Requirement:
    """Represents a modular behavioral requirement containing one or more scenarios."""

    name: str
    description: str = ""
    scenarios: list[Scenario] = field(default_factory=list)
    raw_text: str = ""


@dataclass
class SpecAST:
    """Abstract Syntax Tree representing a Living or Delta Specification."""

    spec_type: str  # "delta" or "living"
    title: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    context: str = ""
    added_requirements: list[Requirement] = field(default_factory=list)
    modified_requirements: list[Requirement] = field(default_factory=list)
    removed_requirements: list[Requirement] = field(default_factory=list)
    requirements: list[Requirement] = field(default_factory=list)
    raw_content: str = ""


class SpecASTParser:
    """Parses markdown specifications into structured SpecAST representations."""

    SCENARIO_HEADING_RE = re.compile(
        r"^####\s+Scenario:\s*(?:\[([A-Za-z0-9_-]+)\])?\s*(.+)$",
        re.IGNORECASE,
    )
    REQUIREMENT_HEADING_RE = re.compile(r"^###\s+Requirement:\s*(.+)$", re.IGNORECASE)
    SECTION_HEADING_RE = re.compile(r"^##\s+(.+)$")
    HEADER_LINE_RE = re.compile(r"^([A-Za-z0-9 _-]+):\s*(.+)$")

    def parse_file(self, file_path: Path | str) -> SpecAST:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Specification file not found: {path}")
        return self.parse_string(path.read_text(encoding="utf-8"))

    def parse_string(self, content: str) -> SpecAST:
        lines = content.splitlines()
        spec_type = "living"
        title = ""
        headers: dict[str, str] = {}
        context_lines: list[str] = []

        added_requirements: list[Requirement] = []
        modified_requirements: list[Requirement] = []
        removed_requirements: list[Requirement] = []
        living_requirements: list[Requirement] = []

        for line in lines:
            line_s = line.strip()
            if line_s.startswith("# Spec Delta:"):
                spec_type = "delta"
                title = line_s[len("# Spec Delta:") :].strip()
                break
            if line_s.startswith("# Spec:"):
                spec_type = "living"
                title = line_s[len("# Spec:") :].strip()
                break

        for line in lines:
            if re.match(
                r"^##\s+(?:ADDED|MODIFIED|REMOVED)\s+Requirements",
                line.strip(),
                re.IGNORECASE,
            ):
                spec_type = "delta"
                break

        current_section: str | None = None
        current_req: Requirement | None = None
        current_scenario: Scenario | None = None
        req_desc_lines: list[str] = []
        req_list_ref: list[Requirement] | None = None
        in_header_block = True

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("# ") and not stripped.startswith("## "):
                continue

            if in_header_block:
                if stripped.startswith("## "):
                    in_header_block = False
                else:
                    m_hdr = self.HEADER_LINE_RE.match(stripped)
                    if m_hdr:
                        headers[m_hdr.group(1).strip()] = m_hdr.group(2).strip()
                        continue

            m_sec = self.SECTION_HEADING_RE.match(stripped)
            if m_sec:
                if current_scenario is not None and current_req is not None:
                    current_req.scenarios.append(current_scenario)
                    current_scenario = None
                if current_req is not None and req_list_ref is not None:
                    if req_desc_lines:
                        current_req.description = "\n".join(req_desc_lines).strip()
                    req_list_ref.append(current_req)
                    current_req = None
                    req_desc_lines = []

                sec_upper = m_sec.group(1).strip().upper()
                if "ADDED REQUIREMENTS" in sec_upper:
                    current_section = "ADDED"
                    req_list_ref = added_requirements
                elif "MODIFIED REQUIREMENTS" in sec_upper:
                    current_section = "MODIFIED"
                    req_list_ref = modified_requirements
                elif "REMOVED REQUIREMENTS" in sec_upper:
                    current_section = "REMOVED"
                    req_list_ref = removed_requirements
                elif "REQUIREMENTS" in sec_upper:
                    current_section = "REQUIREMENTS"
                    req_list_ref = living_requirements
                elif any(k in sec_upper for k in ("CONTEXT", "MOTIVATION", "OVERVIEW")):
                    current_section = "CONTEXT"
                    req_list_ref = None
                else:
                    current_section = "OTHER"
                    req_list_ref = None
                continue

            if current_section == "CONTEXT":
                context_lines.append(line)
                continue

            m_req = self.REQUIREMENT_HEADING_RE.match(stripped)
            if m_req:
                if current_scenario is not None and current_req is not None:
                    current_req.scenarios.append(current_scenario)
                    current_scenario = None
                if current_req is not None and req_list_ref is not None:
                    if req_desc_lines:
                        current_req.description = "\n".join(req_desc_lines).strip()
                    req_list_ref.append(current_req)
                current_req = Requirement(name=m_req.group(1).strip())
                req_desc_lines = []
                continue

            m_sc = self.SCENARIO_HEADING_RE.match(stripped)
            if m_sc and current_req is not None:
                if current_scenario is not None:
                    current_req.scenarios.append(current_scenario)
                tag = m_sc.group(1).strip() if m_sc.group(1) else None
                current_scenario = Scenario(name=m_sc.group(2).strip(), tag=tag)
                continue

            if current_scenario is not None:
                step_match = re.match(
                    r"^(?:[-*]\s+)?(GIVEN|WHEN|THEN|AND|BUT)\b\s*(.*)$",
                    stripped,
                    re.IGNORECASE,
                )
                if step_match:
                    keyword = step_match.group(1).upper()
                    rest = step_match.group(2).strip()
                    current_scenario.steps.append(f"{keyword} {rest}")
                    continue

            if current_req is not None and current_scenario is None:
                req_desc_lines.append(line)

        if current_scenario is not None and current_req is not None:
            current_req.scenarios.append(current_scenario)
        if current_req is not None and req_list_ref is not None:
            if req_desc_lines:
                current_req.description = "\n".join(req_desc_lines).strip()
            req_list_ref.append(current_req)

        return SpecAST(
            spec_type=spec_type,
            title=title,
            headers=headers,
            context="\n".join(context_lines).strip(),
            added_requirements=added_requirements,
            modified_requirements=modified_requirements,
            removed_requirements=removed_requirements,
            requirements=living_requirements,
            raw_content=content,
        )


class SpecValidator:
    """Validates specification grammar, headers, and scenario completeness."""

    def __init__(self) -> None:
        self.parser = SpecASTParser()

    def validate_file(
        self,
        file_path: Path | str,
        strict: bool = False,
        workspace_root: Path | str | None = None,
    ) -> SpecValidationReport:
        path = Path(file_path)
        if path.is_dir() and (path / "spec.md").is_file():
            path = path / "spec.md"
        if not path.exists():
            return {
                "valid": False,
                "errors": [f"File not found: {path}"],
                "warnings": [],
                "stats": {},
            }
        content = path.read_text(encoding="utf-8")
        res = self.validate_string(content, strict=strict)

        ast_obj = self.parser.parse_string(content)
        spec_target_header = ast_obj.headers.get("Target Spec")
        if spec_target_header:
            _resolve_workspace_target(spec_target_header, workspace_root)
        domain = ast_obj.headers.get("Target Domain") or ast_obj.headers.get("Domain")
        living_spec: Path | None = None
        if domain:
            living_spec = _resolve_workspace_domain_target(domain, workspace_root)

        if res["valid"] and strict and ast_obj.spec_type != "delta" and domain and living_spec is not None:
            try:
                if living_spec.is_file():
                    try:
                        is_same_file = path.resolve() == living_spec.resolve()
                    except OSError:
                        is_same_file = False
                    if not is_same_file:
                        res["valid"] = False
                        res["errors"].append(
                            f"Living specification for domain '{domain}' already exists at "
                            f"docs/specs/{domain}/spec.md. Brownfield modifications must use Delta Specification format "
                            f"('# Spec Delta: <title>', 'Target Domain: {domain}', and 'Target Spec: docs/specs/{domain}/spec.md') "
                            f"via '/to-spec --delta {domain}' to preserve baseline scenarios ([ROUT-01])."
                        )
            except OSError:
                pass

        return res

    def validate_string(self, content: str, strict: bool = False) -> SpecValidationReport:
        errors: list[str] = []
        warnings: list[str] = []
        ast_obj = self.parser.parse_string(content)

        if not ast_obj.title:
            errors.append("Missing specification title heading ('# Spec Delta: <title>' or '# Spec: <title>')")

        domain = ast_obj.headers.get("Target Domain") or ast_obj.headers.get("Domain")
        if not domain:
            errors.append("Missing domain metadata header ('Target Domain: <domain>' or 'Domain: <domain>')")

        if ast_obj.spec_type == "delta":
            if (
                not ast_obj.added_requirements
                and not ast_obj.modified_requirements
                and not ast_obj.removed_requirements
            ):
                errors.append(
                    "Delta specification must define at least one of '## ADDED Requirements', "
                    "'## MODIFIED Requirements', or '## REMOVED Requirements'"
                )
        elif not ast_obj.requirements:
            errors.append(
                "Living specification must contain a '## Requirements' section with at least one requirement"
            )

        req_groups: list[tuple[str, list[Requirement]]] = (
            [
                ("ADDED", ast_obj.added_requirements),
                ("MODIFIED", ast_obj.modified_requirements),
                ("REMOVED", ast_obj.removed_requirements),
            ]
            if ast_obj.spec_type == "delta"
            else [("LIVING", ast_obj.requirements)]
        )

        total_scenarios = 0
        seen_req_names: set[str] = set()

        for group_name, reqs in req_groups:
            for req in reqs:
                norm_name = req.name.strip().lower()
                if not req.name.strip():
                    errors.append(f"[{group_name}] Requirement has an empty name")

                if strict:
                    if norm_name in seen_req_names:
                        errors.append(f"[{group_name}] Duplicate requirement name: '{req.name}'")
                    seen_req_names.add(norm_name)
                    if not req.description.strip() and group_name != "REMOVED":
                        errors.append(f"[{group_name}] Requirement '{req.name}' is missing behavioral description")

                if group_name in ("ADDED", "MODIFIED", "LIVING"):
                    if not req.scenarios:
                        errors.append(
                            f"[{group_name}] Requirement '{req.name}' must define at least one scenario"
                        )

                    seen_scenario_tags: set[str] = set()
                    for sc in req.scenarios:
                        total_scenarios += 1
                        if not sc.name.strip():
                            errors.append(
                                f"[{group_name}] Requirement '{req.name}' contains a scenario with an empty title"
                            )

                        has_given = any(s.startswith("GIVEN") for s in sc.steps)
                        has_when = any(s.startswith("WHEN") for s in sc.steps)
                        has_then = any(s.startswith("THEN") for s in sc.steps)
                        if not has_given:
                            errors.append(
                                f"[{group_name}] Requirement '{req.name}' Scenario '{sc.raw_title}' missing GIVEN step"
                            )
                        if not has_when:
                            errors.append(
                                f"[{group_name}] Requirement '{req.name}' Scenario '{sc.raw_title}' missing WHEN step"
                            )
                        if not has_then:
                            errors.append(
                                f"[{group_name}] Requirement '{req.name}' Scenario '{sc.raw_title}' missing THEN step"
                            )

                        if strict:
                            if not sc.tag:
                                errors.append(
                                    f"[{group_name}] Strict mode requires scenario tag ID (e.g. '[AUTH-01]'): '{sc.name}'"
                                )
                            elif not re.match(r"^[A-Za-z0-9_-]+$", sc.tag):
                                errors.append(f"[{group_name}] Invalid scenario tag format '[{sc.tag}]'")
                            else:
                                if sc.tag in seen_scenario_tags:
                                    errors.append(
                                        f"[{group_name}] Duplicate scenario tag '[{sc.tag}]' in requirement '{req.name}'"
                                    )
                                seen_scenario_tags.add(sc.tag)

                            given_idx = next((i for i, s in enumerate(sc.steps) if s.startswith("GIVEN")), -1)
                            when_idx = next((i for i, s in enumerate(sc.steps) if s.startswith("WHEN")), -1)
                            then_idx = next((i for i, s in enumerate(sc.steps) if s.startswith("THEN")), -1)
                            if given_idx != -1 and when_idx != -1 and given_idx > when_idx:
                                errors.append(
                                    f"[{group_name}] Scenario '{sc.raw_title}' step ordering violation: GIVEN must precede WHEN"
                                )
                            if when_idx != -1 and then_idx != -1 and when_idx > then_idx:
                                errors.append(
                                    f"[{group_name}] Scenario '{sc.raw_title}' step ordering violation: WHEN must precede THEN"
                                )

        unverified_assumptions, acked_assumptions = self._validate_assumption_lifecycle(
            content,
            strict=strict,
            errors=errors,
            warnings=warnings,
        )

        stats: SpecValidationStats = {
            "domain": domain or "",
            "total_scenarios": total_scenarios,
            "unverified_assumptions": unverified_assumptions,
            "acked_assumptions": acked_assumptions,
        }
        if ast_obj.spec_type == "delta":
            stats["added_requirements"] = len(ast_obj.added_requirements)
            stats["modified_requirements"] = len(ast_obj.modified_requirements)
            stats["removed_requirements"] = len(ast_obj.removed_requirements)
        else:
            stats["requirements"] = len(ast_obj.requirements)

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "stats": stats,
        }

    def _validate_assumption_lifecycle(
        self,
        content: str,
        *,
        strict: bool,
        errors: list[str],
        warnings: list[str],
    ) -> tuple[int, int]:
        """Scan non-exempt lines for bare [⚠️ UNVERIFIED] and [⏳ ACK] assumption tags."""
        tag_lines = _mask_markdown_exemptions(content, mask_inline_code=True).splitlines()
        prose_lines = _mask_markdown_exemptions(content, mask_inline_code=False).splitlines()
        unverified_count = 0
        acked_count = 0
        target_bucket = errors if strict else warnings

        for idx, tag_line in enumerate(tag_lines):
            line_no = idx + 1
            for match in _UNVERIFIED_TAG_RE.finditer(tag_line):
                unverified_count += 1
                target_bucket.append(
                    f"Line {line_no}: Bare active assumption tag '{match.group(0)}' requires empirical "
                    f"verification (remove tag after verifying) or explicit downgrade to '[⏳ ACK]' "
                    f"with a scheduled empirical test plan."
                )

            for match in _ACK_TAG_RE.finditer(tag_line):
                acked_count += 1
                window_lines = [prose_lines[idx]] if idx < len(prose_lines) else []
                non_empty_seen = 0
                for next_idx in range(idx + 1, len(prose_lines)):
                    candidate = prose_lines[next_idx]
                    if candidate.strip():
                        window_lines.append(candidate)
                        non_empty_seen += 1
                        if non_empty_seen >= 2:
                            break
                if not any(_SCHEDULED_TEST_COMMITMENT_RE.search(line) for line in window_lines):
                    target_bucket.append(
                        f"Line {line_no}: Bare acknowledged assumption tag '{match.group(0)}' is missing "
                        f"a scheduled empirical test plan on the same line or within the next 2 non-empty "
                        f"lines (e.g., 'Scheduled empirical test: tests/...')."
                    )

        return unverified_count, acked_count


class SpecReconciler:
    """
    Implements Additive Scenario Merging and idempotent reconciliation
    between Delta Specifications and Living System Specifications.
    """

    def __init__(self) -> None:
        self.parser = SpecASTParser()

    def reconcile_files(
        self,
        delta_path: Path | str,
        target_path: Path | str | None = None,
        dry_run: bool = False,
        workspace_root: Path | str | None = None,
    ) -> str:
        d_path = Path(delta_path)
        if not d_path.exists() and not d_path.is_absolute() and workspace_root is not None:
            d_path = Path(workspace_root) / d_path
        if d_path.is_dir() and (d_path / "spec.md").is_file():
            d_path = d_path / "spec.md"
        if not d_path.exists():
            raise FileNotFoundError(f"Delta specification file not found: {d_path}")

        delta_content = d_path.read_text(encoding="utf-8")
        delta_ast = self.parser.parse_string(delta_content)

        t_path: Path | None = None
        if target_path:
            t_path = Path(target_path)
            if not t_path.exists() and not t_path.is_absolute() and workspace_root is not None:
                t_path = Path(workspace_root) / t_path
            if t_path.is_dir() and (t_path / "spec.md").is_file():
                t_path = t_path / "spec.md"
        else:
            spec_target_header = delta_ast.headers.get("Target Spec")
            if spec_target_header:
                t_path = _resolve_workspace_target(spec_target_header, workspace_root)
            else:
                domain = delta_ast.headers.get("Target Domain") or delta_ast.headers.get("Domain") or "general"
                t_path = _resolve_workspace_domain_target(domain, workspace_root)

        living_content = t_path.read_text(encoding="utf-8") if t_path and t_path.exists() else ""
        reconciled_md = self.reconcile_strings(delta_content, living_content)

        if not dry_run and t_path:
            t_path.parent.mkdir(parents=True, exist_ok=True)
            t_path.write_text(reconciled_md, encoding="utf-8")

        return reconciled_md

    @staticmethod
    def _merge_scenarios(
        existing_scenarios: list[Scenario],
        incoming_scenarios: list[Scenario],
    ) -> list[Scenario]:
        merged = list(existing_scenarios)
        for delta_sc in incoming_scenarios:
            match_idx = -1
            for idx, esc in enumerate(merged):
                if (delta_sc.tag and esc.tag and delta_sc.tag.lower() == esc.tag.lower()) or (
                    delta_sc.name.strip().lower() == esc.name.strip().lower()
                ):
                    match_idx = idx
                    break
            if match_idx >= 0:
                merged[match_idx] = delta_sc
            else:
                merged.append(delta_sc)
        return merged

    def reconcile_strings(self, delta_content: str, living_content: str = "") -> str:
        delta_ast = self.parser.parse_string(delta_content)
        domain = delta_ast.headers.get("Target Domain") or delta_ast.headers.get("Domain") or "general"

        if not living_content.strip():
            living_title = delta_ast.title
            if living_title.startswith("Delta:"):
                living_title = living_title[len("Delta:") :].strip()

            out_lines: list[str] = [
                f"# Spec: {living_title}",
                "",
                f"Domain: {domain}",
                "Status: ready-for-agent",
                "",
            ]
            if delta_ast.context:
                out_lines.extend(["## Context & Motivation", delta_ast.context, ""])

            out_lines.append("## Requirements")
            greenfield_reqs: list[Requirement] = []
            seen_req_names: set[str] = set()

            for req in delta_ast.requirements + delta_ast.added_requirements + delta_ast.modified_requirements:
                norm = req.name.strip().lower()
                if norm not in seen_req_names:
                    seen_req_names.add(norm)
                    greenfield_reqs.append(req)
                else:
                    existing = next(r for r in greenfield_reqs if r.name.strip().lower() == norm)
                    if req.description.strip():
                        existing.description = req.description.strip()
                    existing.scenarios = self._merge_scenarios(existing.scenarios, req.scenarios)

            for req in greenfield_reqs:
                out_lines.append(f"### Requirement: {req.name}")
                if req.description:
                    out_lines.append(req.description)
                out_lines.append("")
                for sc in req.scenarios:
                    out_lines.append(f"#### Scenario: {sc.raw_title}")
                    for step in sc.steps:
                        out_lines.append(f"- {step}")
                    out_lines.append("")

            return "\n".join(out_lines).strip() + "\n"

        living_ast = self.parser.parse_string(living_content)
        removed_names = {r.name.strip().lower() for r in delta_ast.removed_requirements}
        retained_reqs: list[Requirement] = [
            r for r in living_ast.requirements if r.name.strip().lower() not in removed_names
        ]

        for mod_req in delta_ast.modified_requirements:
            mod_norm = mod_req.name.strip().lower()
            existing_req = next((r for r in retained_reqs if r.name.strip().lower() == mod_norm), None)

            if existing_req is None:
                incoming_tags = {sc.tag.lower() for sc in mod_req.scenarios if sc.tag}
                if incoming_tags:
                    for req_item in retained_reqs:
                        r_tags = {sc.tag.lower() for sc in req_item.scenarios if sc.tag}
                        if incoming_tags & r_tags:
                            existing_req = req_item
                            break

            if existing_req is not None:
                if mod_req.description.strip():
                    existing_req.description = mod_req.description.strip()
                existing_req.scenarios = self._merge_scenarios(existing_req.scenarios, mod_req.scenarios)
            else:
                retained_reqs.append(mod_req)

        for incoming_req in delta_ast.requirements + delta_ast.added_requirements:
            inc_norm = incoming_req.name.strip().lower()
            if inc_norm in removed_names:
                continue
            existing_req = next((r for r in retained_reqs if r.name.strip().lower() == inc_norm), None)
            if existing_req is None:
                retained_reqs.append(incoming_req)
            else:
                if incoming_req.description.strip():
                    existing_req.description = incoming_req.description.strip()
                existing_req.scenarios = self._merge_scenarios(existing_req.scenarios, incoming_req.scenarios)

        spec_title = living_ast.title or delta_ast.title
        living_domain = living_ast.headers.get("Domain") or domain
        status = living_ast.headers.get("Status") or "ready-for-agent"

        out_lines = [
            f"# Spec: {spec_title}",
            "",
            f"Domain: {living_domain}",
            f"Status: {status}",
            "",
        ]
        context_body = living_ast.context or delta_ast.context
        if context_body:
            out_lines.extend(["## Context & Motivation", context_body, ""])

        out_lines.append("## Requirements")
        for req in retained_reqs:
            out_lines.append(f"### Requirement: {req.name}")
            if req.description:
                out_lines.append(req.description)
            out_lines.append("")
            for sc in req.scenarios:
                out_lines.append(f"#### Scenario: {sc.raw_title}")
                for step in sc.steps:
                    out_lines.append(f"- {step}")
                out_lines.append("")

        return "\n".join(out_lines).strip() + "\n"


class SpecBaselineDiffChecker:
    """
    Compares a brownfield delta specification against a living system specification.
    Enforces Additive Scenario Discipline ([DIFF-01], [DIFF-02]) and optionally restores omitted scenarios.
    """

    def __init__(self) -> None:
        self.parser = SpecASTParser()

    def diff_check(self, delta_content: str, living_content: str) -> DiffCheckReport:
        delta_ast = self.parser.parse_string(delta_content)
        living_ast = self.parser.parse_string(living_content)

        removed_req_names: set[str] = set()
        removed_sc_tags: set[str] = set()
        removed_sc_names: set[str] = set()

        for rem in delta_ast.removed_requirements:
            r_norm = rem.name.strip().lower()
            if not rem.scenarios:
                removed_req_names.add(r_norm)
            else:
                for sc in rem.scenarios:
                    if sc.tag:
                        removed_sc_tags.add(sc.tag.strip().lower())
                    if sc.name:
                        removed_sc_names.add(sc.name.strip().lower())

        baseline_scenarios: list[BaselineScenarioEntry] = []
        for l_req in living_ast.requirements:
            if l_req.name.strip().lower() in removed_req_names:
                continue
            for sc in l_req.scenarios:
                sc_tag_norm = sc.tag.strip().lower() if sc.tag else ""
                sc_name_norm = sc.name.strip().lower()
                if sc_tag_norm and sc_tag_norm in removed_sc_tags:
                    continue
                if not sc_tag_norm and sc_name_norm in removed_sc_names:
                    continue
                baseline_scenarios.append(
                    {
                        "requirement": l_req.name.strip(),
                        "tag": sc.tag or "",
                        "name": sc.name.strip(),
                        "raw_title": sc.raw_title,
                        "steps": list(sc.steps),
                        "raw_text": sc.raw_text,
                    }
                )

        omitted_scenarios: list[BaselineScenarioEntry] = []
        intact_scenarios: list[BaselineScenarioEntry] = []
        candidate_reqs = (
            delta_ast.modified_requirements
            + delta_ast.added_requirements
            + delta_ast.requirements
        )

        for base_sc in baseline_scenarios:
            req_name = base_sc["requirement"]
            base_tag = base_sc["tag"].lower() if base_sc["tag"] else ""
            base_name = base_sc["name"].lower()

            mod_req = next(
                (r for r in candidate_reqs if r.name.strip().lower() == req_name.lower()),
                None,
            )
            if mod_req is None and base_tag:
                mod_req = next(
                    (
                        r
                        for r in candidate_reqs
                        if any(sc.tag and sc.tag.lower() == base_tag for sc in r.scenarios)
                    ),
                    None,
                )

            if mod_req is not None:
                matched = False
                for delta_sc in mod_req.scenarios:
                    delta_tag = delta_sc.tag.lower() if delta_sc.tag else ""
                    delta_name = delta_sc.name.lower()
                    if base_tag and delta_tag:
                        if base_tag == delta_tag:
                            matched = True
                            break
                    elif not (base_tag and delta_tag) and base_name == delta_name:
                        matched = True
                        break
                if not matched:
                    omitted_scenarios.append(base_sc)
                else:
                    intact_scenarios.append(base_sc)
            else:
                intact_scenarios.append(base_sc)

        return {
            "valid": len(omitted_scenarios) == 0,
            "omitted_scenarios": omitted_scenarios,
            "intact_scenarios": intact_scenarios,
            "total_baseline": len(baseline_scenarios),
            "removed_requirements": list(removed_req_names),
        }

    def restore_omitted_scenarios(
        self, delta_content: str, living_content: str
    ) -> tuple[str, list[str]]:
        diff_res = self.diff_check(delta_content, living_content)
        omitted = diff_res.get("omitted_scenarios", [])
        if not omitted:
            return delta_content, []

        advisory_notices: list[str] = []
        lines = delta_content.splitlines()

        for om in omitted:
            req_name = om["requirement"]
            tag_desc = f"[{om['tag']}] {om['name']}" if om["tag"] else om["name"]

            req_idx = -1
            in_modified = False
            for idx, line in enumerate(lines):
                line_s = line.strip()
                if re.match(r"^##\s+MODIFIED\s+Requirements", line_s, re.IGNORECASE):
                    in_modified = True
                elif in_modified and re.match(r"^##\s+", line_s):
                    in_modified = False
                elif in_modified:
                    m_req = SpecASTParser.REQUIREMENT_HEADING_RE.match(line_s)
                    if m_req and m_req.group(1).strip().lower() == req_name.lower():
                        req_idx = idx
                        break

            if req_idx < 0:
                for idx, line in enumerate(lines):
                    m_req = SpecASTParser.REQUIREMENT_HEADING_RE.match(line.strip())
                    if m_req and m_req.group(1).strip().lower() == req_name.lower():
                        req_idx = idx
                        break

            if req_idx < 0:
                mod_sec_idx = -1
                for idx, line in enumerate(lines):
                    if re.match(r"^##\s+MODIFIED\s+Requirements", line.strip(), re.IGNORECASE):
                        mod_sec_idx = idx
                        break
                if mod_sec_idx >= 0:
                    lines.insert(mod_sec_idx + 1, "")
                    lines.insert(mod_sec_idx + 2, f"### Requirement: {req_name}")
                    req_idx = mod_sec_idx + 2
                else:
                    rem_sec_idx = -1
                    for idx, line in enumerate(lines):
                        if re.match(r"^##\s+REMOVED\s+Requirements", line.strip(), re.IGNORECASE):
                            rem_sec_idx = idx
                            break
                    new_sec = ["", "## MODIFIED Requirements", "", f"### Requirement: {req_name}"]
                    if rem_sec_idx >= 0:
                        lines[rem_sec_idx:rem_sec_idx] = new_sec
                        req_idx = rem_sec_idx + 3
                    else:
                        req_idx = len(lines) + 3
                        lines.extend(new_sec)

            end_idx = len(lines)
            for idx in range(req_idx + 1, len(lines)):
                l_s = lines[idx].strip()
                if SpecASTParser.REQUIREMENT_HEADING_RE.match(l_s) or re.match(r"^##\s+", l_s):
                    end_idx = idx
                    break

            sc_lines = ["", f"#### Scenario: {tag_desc}"]
            for st in om["steps"]:
                sc_lines.append(f"- {st}")
            sc_lines.append("")
            lines[end_idx:end_idx] = sc_lines
            advisory_notices.append(
                f"[ADVISORY] Restored omitted baseline scenario '{tag_desc}' to requirement '{req_name}' in-place."
            )

        return "\n".join(lines).rstrip() + "\n", advisory_notices

    def diff_check_files(
        self,
        delta_path: Path | str,
        target_path: Path | str | None = None,
        restore: bool = False,
        workspace_root: Path | str | None = None,
    ) -> DiffCheckReport:
        d_path = Path(delta_path)
        if not d_path.exists() and not d_path.is_absolute() and workspace_root is not None:
            d_path = Path(workspace_root) / d_path
        if d_path.is_dir() and (d_path / "spec.md").is_file():
            d_path = d_path / "spec.md"
        if not d_path.exists():
            raise FileNotFoundError(f"Delta specification file not found: {d_path}")

        delta_content = d_path.read_text(encoding="utf-8")
        delta_ast = self.parser.parse_string(delta_content)

        t_path: Path | None = None
        if target_path:
            t_path = Path(target_path)
            if not t_path.exists() and not t_path.is_absolute() and workspace_root is not None:
                t_path = Path(workspace_root) / t_path
            if t_path.is_dir() and (t_path / "spec.md").is_file():
                t_path = t_path / "spec.md"
        else:
            spec_target_header = delta_ast.headers.get("Target Spec")
            if spec_target_header:
                t_path = _resolve_workspace_target(spec_target_header, workspace_root)
            else:
                domain = delta_ast.headers.get("Target Domain") or delta_ast.headers.get("Domain")
                if domain:
                    t_path = _resolve_workspace_domain_target(domain, workspace_root)

        if not t_path or not t_path.exists():
            raise FileNotFoundError(
                f"Target living specification not found: {t_path or 'unspecified domain'}"
            )

        living_content = t_path.read_text(encoding="utf-8")
        result = self.diff_check(delta_content, living_content)
        result["delta_file"] = str(d_path)
        result["target_file"] = str(t_path)
        result["restored"] = False

        if restore and not result.get("valid", False) and result.get("omitted_scenarios"):
            restored_content, notices = self.restore_omitted_scenarios(delta_content, living_content)
            d_path.write_text(restored_content, encoding="utf-8")
            recheck = self.diff_check(restored_content, living_content)
            result["restored"] = len(notices) > 0 and bool(recheck.get("valid", False))
            result["advisory_notices"] = notices
            result["valid"] = recheck.get("valid", False)
            result["omitted_scenarios"] = recheck.get("omitted_scenarios", [])
            result["intact_scenarios"] = recheck.get("intact_scenarios", [])

        return result


class SpecCoverageChecker:
    """Verifies that all Delta Specification requirements and scenarios are mapped to issues."""

    def __init__(self) -> None:
        self.parser = SpecASTParser()

    def check_coverage_file(
        self,
        delta_path: Path | str,
        issues_dir: Path | str,
        target_spec: Path | str | None = None,
        workspace_root: Path | str | None = None,
    ) -> CoverageReport:
        d_path = Path(delta_path)
        if not d_path.exists() and not d_path.is_absolute() and workspace_root is not None:
            d_path = Path(workspace_root) / d_path
        if d_path.is_dir() and (d_path / "spec.md").is_file():
            d_path = d_path / "spec.md"
        if not d_path.exists():
            raise FileNotFoundError(f"Delta spec file not found: {d_path}")
        content = d_path.read_text(encoding="utf-8")
        i_path = Path(issues_dir)
        if not i_path.exists() and not i_path.is_absolute() and workspace_root is not None:
            i_path = Path(workspace_root) / i_path
        if i_path.is_dir() and (i_path / "issues").is_dir():
            i_path = i_path / "issues"
        return self.check_coverage_string(
            content,
            i_path,
            target_spec=target_spec,
            workspace_root=workspace_root,
        )

    def check_coverage_string(
        self,
        delta_content: str,
        issues_dir: Path | str,
        target_spec: Path | str | None = None,
        workspace_root: Path | str | None = None,
    ) -> CoverageReport:
        ast_obj = self.parser.parse_string(delta_content)
        issues_path = Path(issues_dir)

        if not issues_path.exists() or not issues_path.is_dir():
            return {
                "covered": False,
                "coverage_percent": 0.0,
                "total_requirements": 0,
                "covered_requirements": [],
                "uncovered_requirements": [],
                "total_scenarios": 0,
                "covered_scenarios": [],
                "uncovered_scenarios": [],
                "mapped": {"requirements": {}, "scenarios": {}},
                "errors": [f"Issues directory not found: {issues_path}"],
            }

        issue_texts: dict[str, str] = {
            f.name: f.read_text(encoding="utf-8") for f in sorted(issues_path.glob("*.md"))
        }

        baseline_scenarios_by_key: dict[str, Scenario] = {}
        if ast_obj.spec_type == "delta" or ast_obj.headers.get("Target Spec"):
            t_path: Path | None = None
            if target_spec:
                t_path = Path(target_spec)
                if not t_path.exists() and not t_path.is_absolute() and workspace_root is not None:
                    t_path = Path(workspace_root) / t_path
                if t_path.is_dir() and (t_path / "spec.md").is_file():
                    t_path = t_path / "spec.md"
            else:
                spec_target_header = ast_obj.headers.get("Target Spec")
                if spec_target_header:
                    t_path = _resolve_workspace_target(spec_target_header, workspace_root)
                else:
                    domain = ast_obj.headers.get("Target Domain") or ast_obj.headers.get("Domain")
                    if domain:
                        t_path = _resolve_workspace_domain_target(domain, workspace_root)

            if t_path and t_path.is_file():
                try:
                    living_ast = self.parser.parse_string(t_path.read_text(encoding="utf-8"))
                    all_delta_sc_tags = {
                        sc.tag.lower()
                        for r in (ast_obj.added_requirements + ast_obj.modified_requirements)
                        for sc in r.scenarios
                        if sc.tag
                    }
                    living_sc_tags = {
                        sc.tag.lower()
                        for r in living_ast.requirements
                        for sc in r.scenarios
                        if sc.tag
                    }
                    if all_delta_sc_tags and all_delta_sc_tags.issubset(living_sc_tags):
                        try:
                            effective_root = (
                                Path(workspace_root).resolve() if workspace_root is not None else Path.cwd().resolve()
                            )
                            rel_path = (
                                t_path.resolve().relative_to(effective_root)
                                if t_path.is_absolute()
                                else t_path
                            )
                            res = _run_git(
                                effective_root,
                                "show",
                                f"HEAD~1:{rel_path}",
                                read_only=True,
                            )
                            if res.returncode == 0 and res.stdout.strip():
                                git_living_ast = self.parser.parse_string(res.stdout)
                                git_living_tags = {
                                    sc.tag.lower()
                                    for r in git_living_ast.requirements
                                    for sc in r.scenarios
                                    if sc.tag
                                }
                                if not all_delta_sc_tags.issubset(git_living_tags):
                                    living_ast = git_living_ast
                        except (OSError, ValueError, subprocess.SubprocessError):
                            pass

                    for r in living_ast.requirements:
                        for sc in r.scenarios:
                            sc_key = (sc.tag.lower() if sc.tag else "") + "::" + sc.name.strip().lower()
                            baseline_scenarios_by_key[sc_key] = sc
                            if sc.tag:
                                baseline_scenarios_by_key[sc.tag.strip().lower()] = sc
                except OSError:
                    pass

        if baseline_scenarios_by_key:
            all_reqs_raw: list[Requirement] = list(ast_obj.added_requirements) + list(
                ast_obj.removed_requirements
            )
            all_scenarios_raw: list[Scenario] = []
            for r in ast_obj.added_requirements:
                all_scenarios_raw.extend(r.scenarios)
            for r in ast_obj.modified_requirements:
                req_delta_scenarios: list[Scenario] = []
                for sc in r.scenarios:
                    sc_key = (sc.tag.lower() if sc.tag else "") + "::" + sc.name.strip().lower()
                    base_match = baseline_scenarios_by_key.get(sc_key)
                    if not base_match and sc.tag:
                        base_match = baseline_scenarios_by_key.get(sc.tag.strip().lower())
                    is_unchanged = bool(
                        base_match and (sc.steps == base_match.steps or not sc.steps)
                    )
                    if not is_unchanged:
                        req_delta_scenarios.append(sc)
                if req_delta_scenarios:
                    all_reqs_raw.append(
                        Requirement(
                            name=r.name,
                            description=r.description,
                            scenarios=req_delta_scenarios,
                            raw_text=r.raw_text,
                        )
                    )
                    all_scenarios_raw.extend(req_delta_scenarios)
        else:
            all_reqs_raw = (
                ast_obj.requirements
                + ast_obj.added_requirements
                + ast_obj.modified_requirements
                + ast_obj.removed_requirements
            )
            all_scenarios_raw = []
            for r in ast_obj.requirements + ast_obj.added_requirements + ast_obj.modified_requirements:
                all_scenarios_raw.extend(r.scenarios)

        seen_reqs: set[str] = set()
        all_reqs: list[Requirement] = []
        for r in all_reqs_raw:
            r_norm = r.name.strip().lower()
            if r_norm not in seen_reqs:
                seen_reqs.add(r_norm)
                all_reqs.append(r)

        seen_scenarios: set[str] = set()
        all_scenarios: list[Scenario] = []
        for sc in all_scenarios_raw:
            sc_key = (sc.tag.lower() if sc.tag else "") + "::" + sc.name.strip().lower()
            if sc_key not in seen_scenarios:
                seen_scenarios.add(sc_key)
                all_scenarios.append(sc)

        req_mapping: dict[str, list[str]] = {}
        uncovered_reqs: list[str] = []
        for req in all_reqs:
            matched_files = [
                fname for fname, text in issue_texts.items() if req.name.lower() in text.lower()
            ]
            if not matched_files and req.scenarios:
                all_scenarios_mapped = True
                covering_files: set[str] = set()
                for sc in req.scenarios:
                    sc_terms = [sc.name.lower()]
                    if sc.tag:
                        sc_terms.extend([sc.tag.lower(), f"[{sc.tag.lower()}]"])
                    sc_matched = [
                        fname
                        for fname, text in issue_texts.items()
                        if any(term in text.lower() for term in sc_terms)
                    ]
                    if not sc_matched:
                        all_scenarios_mapped = False
                        break
                    covering_files.update(sc_matched)
                if all_scenarios_mapped:
                    matched_files = sorted(covering_files)
            if matched_files:
                req_mapping[req.name] = matched_files
            else:
                uncovered_reqs.append(req.name)

        scenario_mapping: dict[str, list[str]] = {}
        uncovered_scenarios: list[str] = []
        for sc in all_scenarios:
            search_terms = [sc.name.lower()]
            if sc.tag:
                search_terms.extend([sc.tag.lower(), f"[{sc.tag.lower()}]"])
            matched_files = [
                fname
                for fname, text in issue_texts.items()
                if any(term in text.lower() for term in search_terms)
            ]
            key = sc.tag or sc.name
            if matched_files:
                scenario_mapping[key] = matched_files
            else:
                uncovered_scenarios.append(key)

        anatomy_errors: list[str] = [
            f"Ticket '{fname}' is missing mandatory '## Completion Protocol' (Invariant [UP-03])."
            for fname, text in issue_texts.items()
            if "## acceptance criteria" in text.lower() and "## completion protocol" not in text.lower()
        ]

        total_items = len(all_reqs) + len(all_scenarios)
        covered_items = len(req_mapping) + len(scenario_mapping)
        coverage_pct = 100.0 if total_items == 0 else round((covered_items / total_items) * 100.0, 1)
        is_covered = (
            len(uncovered_reqs) == 0
            and len(uncovered_scenarios) == 0
            and len(anatomy_errors) == 0
        )

        return {
            "covered": is_covered,
            "coverage_percent": coverage_pct,
            "total_requirements": len(all_reqs),
            "covered_requirements": list(req_mapping.keys()),
            "uncovered_requirements": uncovered_reqs,
            "total_scenarios": len(all_scenarios),
            "covered_scenarios": list(scenario_mapping.keys()),
            "uncovered_scenarios": uncovered_scenarios,
            "anatomy_errors": anatomy_errors,
            "mapped": {"requirements": req_mapping, "scenarios": scenario_mapping},
        }


class SpecSeamVerifier:
    """Physically verifies testing seams declared in specifications exist on disk."""

    @staticmethod
    def _clean_seam_path(raw_path: str) -> str:
        p = raw_path.strip().strip("`'\"")
        if p.startswith(("http://", "https://", "#")):
            return ""
        p = p.split("#", 1)[0].strip().strip("`'\"")
        return re.sub(r"(\.[a-zA-Z0-9]+):.*$", r"\1", p).strip().strip("`'\"")

    def verify_seams_file(
        self, spec_path: Path | str, repo_root: Path | str = "."
    ) -> SeamVerificationReport:
        s_path = Path(spec_path)
        if s_path.is_dir() and (s_path / "spec.md").is_file():
            s_path = s_path / "spec.md"
        if not s_path.exists():
            raise FileNotFoundError(f"Specification file not found: {s_path}")
        return self.verify_seams_string(
            s_path.read_text(encoding="utf-8"),
            repo_root=repo_root,
            spec_file=str(s_path),
        )

    def verify_seams_string(
        self, spec_content: str, repo_root: Path | str = ".", spec_file: str = ""
    ) -> SeamVerificationReport:
        root = Path(repo_root)
        errors: list[str] = []
        verified_seams: list[str] = []
        greenfield_contracts: list[str] = []

        if not spec_content.strip():
            return {
                "valid": False,
                "spec_file": spec_file,
                "verified_seams": [],
                "greenfield_contracts": [],
                "errors": ["Specification content is empty"],
            }

        found_paths: set[str] = set()
        seams_section_match = re.search(
            r"(?is)##\s*(?:User Stories\s*&\s*)?Testing Seams.*?(?=\n##(?!#)|\Z)",
            spec_content,
        )
        if seams_section_match:
            for m in re.finditer(
                r"[`'\"]([a-zA-Z0-9_\-./]+\.[a-zA-Z0-9]+(?:[#:].*?)?)[`'\"]",
                seams_section_match.group(0),
            ):
                cleaned = self._clean_seam_path(m.group(1))
                if cleaned and "." in cleaned:
                    found_paths.add(cleaned)

        seam_patterns = (
            r"(?i)(?:Primary|Target|Testing)?\s*Seam(?:s)?\s*:\s*[`'\"]([^`'\"]+)[`'\"]",
            r"(?i)(?:Primary|Target|Testing)?\s*Seam(?:s)?\s*:\s*([^\s\n,;]+)",
            r"(?i)\b(?:seam\s+file|testing\s+seam)\s+[`'\"]([^`'\"]+)[`'\"]",
        )
        for pattern in seam_patterns:
            for match in re.finditer(pattern, spec_content):
                cleaned = self._clean_seam_path(match.group(1))
                if cleaned and "." in cleaned:
                    found_paths.add(cleaned)

        lines = spec_content.splitlines()
        for path_str in sorted(found_paths):
            if (root / path_str).exists():
                verified_seams.append(path_str)
                continue

            is_greenfield = False
            for idx, line in enumerate(lines):
                if path_str in line:
                    ctx_win = "\n".join(lines[max(0, idx - 2) : min(len(lines), idx + 3)])
                    if _GREENFIELD_CONTRACT_RE.search(ctx_win):
                        is_greenfield = True
                        break

            if is_greenfield:
                greenfield_contracts.append(path_str)
            else:
                errors.append(f"Referenced testing seam does not exist on disk: '{path_str}'")

        return {
            "valid": len(errors) == 0,
            "spec_file": spec_file,
            "verified_seams": verified_seams,
            "greenfield_contracts": greenfield_contracts,
            "errors": errors,
        }


class SpecDriftChecker:
    """Deterministic mechanical drift checker for Tier 3 Living Specifications."""

    MAX_SPEC_BYTES: int = 2 * 1024 * 1024
    MAX_SEAM_SOURCE_BYTES: int = 5 * 1024 * 1024

    _CODE_SEAM_EXTS = (".py", ".ts", ".tsx", ".js", ".jsx")
    _EPHEMERAL_SEGMENTS = frozenset({".scratch", ".worktrees", ".agents"})
    _DRIFT_IGNORE_RE = re.compile(r"<!--\s*drift-ignore\s*-->", re.IGNORECASE)
    _DECLARED_SEAM_LINE_RE = re.compile(
        r"^\s*(?:[-*]\s*)?(?:\*\*)?(?:(?:Physical|Primary|Target|Testing)\s+)*Seam(?:s)?(?:\*\*)?\s*:(?:\*\*)?",
        re.IGNORECASE,
    )
    _URL_RE = re.compile(r"(?:https?|file)://[^\s`'\"<>)\]]+", re.IGNORECASE)
    _PATH_CANDIDATE_RE = re.compile(
        r"(?<![A-Za-z0-9_.:/@-])([A-Za-z0-9_.*<>{}-]+(?:/[A-Za-z0-9_.*<>{}-]+)+\."
        r"(?:py|ts|tsx|js|jsx|sh|md|json|yml|yaml|go|rs|html|css)"
        r"(?:[#][A-Za-z0-9_.$()-]*|[:][0-9A-Za-z_-]*)?)(?=$|[\s`'\",;\)\]>?!]|\.(?=\s|$))"
    )
    _SEAM_PARENS_RE = re.compile(
        r"[`'\"]?([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.(?:py|ts|tsx|js|jsx))[`'\"]?\s*"
        r"\(([^()]*(?:\([^()]*\)[^()]*)*)\)"
    )
    _SEAM_GROUP_EXPOSING_RE = re.compile(
        r"\(\s*[`'\"]?([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.(?:py|ts|tsx|js|jsx))[`'\"]?"
        r"\s*,\s*(?:exposing|exporting|defining|including)\b([^()]*(?:\([^()]*\)[^()]*)*)\)"
    )
    _SEAM_ANCHOR_RE = re.compile(
        r"(?<![A-Za-z0-9_.:/@-])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.(?:py|ts|tsx|js|jsx))"
        r"#([A-Za-z_$][A-Za-z0-9_.$]*(?:\(\))?)"
    )
    _LINE_ANCHOR_RE = re.compile(r"^L\d+(?:-L\d+)?$")
    _SYMBOL_TOKEN_RE = re.compile(
        r"^[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)?$"
    )
    _CONNECTOR_WORDS = frozenset(
        {
            "exposing",
            "exporting",
            "defining",
            "including",
            "via",
            "with",
            "and",
            "or",
            "etc",
            "typed",
            "public",
            "seams",
            "seam",
            "symbols",
            "symbol",
            "functions",
            "classes",
            "methods",
        }
    )
    _ASSUMPTION_TAG_RE = _ASSUMPTION_TAG_RE
    _TS_EXPORT_DECL_RE = re.compile(
        r"\bexport\s+(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
        r"(?:function\*?|class|const|let|var|type|interface|enum)\s+([A-Za-z_$][A-Za-z0-9_$]*)"
    )
    _TS_EXPORT_BRACE_RE = re.compile(r"\bexport\s+(?:type\s+)?\{([^}]+)\}")
    _TS_EXPORT_ALIAS_RE = re.compile(
        r"^([A-Za-z_$][A-Za-z0-9_$]*)\s+as\s+([A-Za-z_$][A-Za-z0-9_$]*)$"
    )
    _TS_IDENT_RE = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")
    _WHITESPACE_RE = re.compile(r"\s+")
    _TARGET_PATH_TRIGGER_CHARS = ("/", "\\", ":", "\x00", "..")

    @staticmethod
    def _build_report(
        checked_specs: list[str],
        findings: list[DriftFinding],
        errors: list[str],
    ) -> SpecDriftReport:
        if errors:
            status: Literal["CLEAN", "DRIFT_DETECTED", "ERROR"] = "ERROR"
            exit_code = 1
        elif findings:
            status = "DRIFT_DETECTED"
            exit_code = 2
        else:
            status = "CLEAN"
            exit_code = 0
        return {
            "status": status,
            "exit_code": exit_code,
            "checked_specs": sorted(checked_specs),
            "drift_count": len(findings),
            "findings": findings,
            "errors": errors,
        }

    @classmethod
    def _resolve_root(cls, workspace_root: Path | str | None) -> Path:
        return (Path(workspace_root) if workspace_root is not None else Path.cwd()).resolve()

    @classmethod
    def _normalize_candidate_path(cls, raw_candidate: str) -> str:
        cleaned = SpecSeamVerifier._clean_seam_path(raw_candidate)
        if not cleaned or cleaned.startswith("/"):
            return ""
        parts = Path(cleaned).parts
        if ".." in parts:
            return ""
        if any(ch in cleaned for ch in ("<", ">", "*", "{", "}")):
            return ""
        if any(part in cls._EPHEMERAL_SEGMENTS for part in parts):
            return ""
        normalized = Path(cleaned).as_posix()
        if not normalized or "/" not in normalized or normalized.startswith("/"):
            return ""
        return normalized

    @classmethod
    def _extract_path_candidates(cls, line: str) -> list[str]:
        scrubbed = cls._URL_RE.sub(" ", line)
        seen: set[str] = set()
        results: list[str] = []
        for match in cls._PATH_CANDIDATE_RE.finditer(scrubbed):
            normalized = cls._normalize_candidate_path(match.group(1))
            if normalized and normalized not in seen:
                seen.add(normalized)
                results.append(normalized)
        return results

    @classmethod
    def _clean_symbol_token(cls, raw_token: str) -> str:
        token = raw_token.strip().strip("`'\"")
        if token.endswith("()"):
            token = token[:-2].strip()
        if cls._SYMBOL_TOKEN_RE.match(token):
            return token
        return ""

    @classmethod
    def _extract_symbols_from_group(cls, group_text: str) -> list[str]:
        backtick_tokens = re.findall(r"`([^`]+)`", group_text)
        symbols: list[str] = []
        if backtick_tokens:
            outside_backticks = re.sub(r"`[^`]+`", " ", group_text)
            prose_words = [
                w
                for w in re.split(r"[\s,;]+", outside_backticks.strip())
                if w and w.lower() not in cls._CONNECTOR_WORDS
            ]
            if prose_words:
                return []
            for item in backtick_tokens:
                sym = cls._clean_symbol_token(item)
                if sym:
                    symbols.append(sym)
            return symbols

        for chunk in group_text.split(","):
            words = [w for w in chunk.strip().split() if w.lower() not in cls._CONNECTOR_WORDS]
            if len(words) != 1:
                continue
            sym = cls._clean_symbol_token(words[0])
            if sym:
                symbols.append(sym)
        return symbols

    @classmethod
    def _extract_symbol_refs(cls, line: str) -> list[tuple[str, str]]:
        scrubbed = cls._URL_RE.sub(" ", line)
        refs: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()

        for match in cls._SEAM_ANCHOR_RE.finditer(scrubbed):
            path_norm = cls._normalize_candidate_path(match.group(1))
            raw_anchor = match.group(2)
            if not path_norm or cls._LINE_ANCHOR_RE.match(raw_anchor):
                continue
            sym = cls._clean_symbol_token(raw_anchor)
            if sym and (path_norm, sym) not in seen:
                seen.add((path_norm, sym))
                refs.append((path_norm, sym))

        for pattern in (cls._SEAM_PARENS_RE, cls._SEAM_GROUP_EXPOSING_RE):
            for match in pattern.finditer(scrubbed):
                path_norm = cls._normalize_candidate_path(match.group(1))
                if not path_norm:
                    continue
                for sym in cls._extract_symbols_from_group(match.group(2)):
                    if (path_norm, sym) not in seen:
                        seen.add((path_norm, sym))
                        refs.append((path_norm, sym))

        return refs

    @staticmethod
    def _collect_assign_targets(target: ast.expr, symbols: set[str]) -> None:
        if isinstance(target, ast.Name):
            symbols.add(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                SpecDriftChecker._collect_assign_targets(elt, symbols)

    @staticmethod
    def _collect_all_literals(value: ast.expr | None, symbols: set[str]) -> None:
        if isinstance(value, (ast.List, ast.Tuple)):
            for elt in value.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    symbols.add(elt.value)

    @classmethod
    def _read_bounded_utf8(
        cls,
        file_path: Path,
        display_path: str,
        max_bytes: int,
        label: str,
    ) -> str:
        size = file_path.stat().st_size
        if size > max_bytes:
            raise ValueError(
                f"{label} '{display_path}' exceeds maximum allowed size "
                f"({size} bytes > {max_bytes} bytes limit)."
            )
        with file_path.open("rb") as fh:
            raw = fh.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise ValueError(
                f"{label} '{display_path}' exceeds maximum allowed size "
                f"(>{max_bytes} bytes limit)."
            )
        return raw.decode("utf-8")

    @classmethod
    def _extract_python_symbols(cls, seam_path: Path, seam_rel: str) -> set[str]:
        source = cls._read_bounded_utf8(
            seam_path, seam_rel, cls.MAX_SEAM_SOURCE_BYTES, "Seam source"
        )
        tree = ast.parse(source, filename=seam_rel)
        symbols: set[str] = set()

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.add(node.name)
            elif isinstance(node, ast.ClassDef):
                symbols.add(node.name)
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        symbols.add(f"{node.name}.{child.name}")
                    elif isinstance(child, ast.Assign):
                        for t in child.targets:
                            if isinstance(t, ast.Name):
                                symbols.add(f"{node.name}.{t.id}")
                    elif isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
                        symbols.add(f"{node.name}.{child.target.id}")
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    cls._collect_assign_targets(t, symbols)
                    if isinstance(t, ast.Name) and t.id == "__all__":
                        cls._collect_all_literals(node.value, symbols)
            elif isinstance(node, ast.AugAssign):
                if isinstance(node.target, ast.Name) and node.target.id == "__all__":
                    cls._collect_all_literals(node.value, symbols)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                symbols.add(node.target.id)
                if node.target.id == "__all__":
                    cls._collect_all_literals(node.value, symbols)

        return symbols

    @classmethod
    def _extract_ts_js_exported_symbols(
        cls, seam_path: Path, seam_rel: str | None = None
    ) -> set[str]:
        source = cls._read_bounded_utf8(
            seam_path,
            seam_rel or seam_path.name,
            cls.MAX_SEAM_SOURCE_BYTES,
            "Seam source",
        )
        symbols: set[str] = set()

        for match in cls._TS_EXPORT_DECL_RE.finditer(source):
            symbols.add(match.group(1))

        for match in cls._TS_EXPORT_BRACE_RE.finditer(source):
            for part in match.group(1).split(","):
                cleaned = cls._WHITESPACE_RE.sub(" ", part).strip()
                if not cleaned:
                    continue
                if cleaned.startswith("type "):
                    cleaned = cleaned[5:].strip()
                as_match = cls._TS_EXPORT_ALIAS_RE.match(cleaned)
                if as_match:
                    symbols.add(as_match.group(2))
                elif cls._TS_IDENT_RE.match(cleaned):
                    symbols.add(cleaned)

        return symbols

    def _load_seam_symbols(
        self,
        seam_rel: str,
        root: Path,
        cache: dict[str, set[str] | None],
        errors: list[str],
    ) -> set[str] | None:
        if seam_rel in cache:
            return cache[seam_rel]

        try:
            seam_abs = _confine_workspace_target(seam_rel, root)
        except ValueError:
            return None

        if not seam_abs.is_file():
            return None

        try:
            if seam_rel.endswith(".py"):
                symbols = self._extract_python_symbols(seam_abs, seam_rel)
            else:
                symbols = self._extract_ts_js_exported_symbols(seam_abs, seam_rel)
        except (OSError, UnicodeDecodeError, SyntaxError, ValueError) as exc:
            errors.append(f"Failed to inspect seam '{seam_rel}': {exc}")
            cache[seam_rel] = None
            return None

        cache[seam_rel] = symbols
        return symbols

    def _scan_spec_content(
        self,
        spec_rel: str,
        content: str,
        root: Path,
        symbol_cache: dict[str, set[str] | None],
        findings: list[DriftFinding],
        errors: list[str],
    ) -> None:
        fences_masked = _mask_markdown_exemptions(content, mask_inline_code=False)
        fully_masked = _mask_markdown_exemptions(content, mask_inline_code=True)
        directive_masked = _mask_markdown_exemptions(
            content, mask_inline_code=True, mask_html_comments=False
        )
        fence_lines = fences_masked.splitlines()
        tag_lines = fully_masked.splitlines()
        directive_lines = directive_masked.splitlines()

        in_testing_seams = False
        current_req = ""
        in_scenario = False

        for line_no, line in enumerate(fence_lines, start=1):
            stripped = line.strip()
            directive_line = (
                directive_lines[line_no - 1] if line_no - 1 < len(directive_lines) else ""
            )
            is_drift_ignored = bool(self._DRIFT_IGNORE_RE.search(directive_line))

            m_sec = SpecASTParser.SECTION_HEADING_RE.match(stripped)
            if m_sec:
                sec_upper = m_sec.group(1).strip().upper()
                in_testing_seams = "TESTING SEAM" in sec_upper
                current_req = ""
                in_scenario = False
            else:
                m_req = SpecASTParser.REQUIREMENT_HEADING_RE.match(stripped)
                if m_req:
                    current_req = m_req.group(1).strip()
                    in_scenario = False
                elif SpecASTParser.SCENARIO_HEADING_RE.match(stripped):
                    in_scenario = True
                elif (
                    (in_testing_seams or (bool(current_req) and not in_scenario) or bool(self._DECLARED_SEAM_LINE_RE.match(line)))
                    and not _GREENFIELD_CONTRACT_RE.search(line)
                    and not is_drift_ignored
                ):
                    for candidate in self._extract_path_candidates(line):
                        try:
                            resolved_candidate = _confine_workspace_target(candidate, root)
                            exists = resolved_candidate.exists()
                        except ValueError:
                            exists = False
                        if not exists:
                            findings.append(
                                {
                                    "spec_file": spec_rel,
                                    "category": "missing_path",
                                    "requirement": current_req,
                                    "target": candidate,
                                    "line": line_no,
                                    "message": f"Referenced path '{candidate}' does not exist in workspace.",
                                }
                            )

                    for seam_rel, symbol in self._extract_symbol_refs(line):
                        symbols = self._load_seam_symbols(seam_rel, root, symbol_cache, errors)
                        if symbols is None:
                            continue
                        if symbol not in symbols:
                            findings.append(
                                {
                                    "spec_file": spec_rel,
                                    "category": "missing_symbol",
                                    "requirement": current_req,
                                    "target": f"{seam_rel}#{symbol}",
                                    "line": line_no,
                                    "message": f"Symbol '{symbol}' not found in '{seam_rel}'.",
                                }
                            )

            tag_line = tag_lines[line_no - 1] if line_no - 1 < len(tag_lines) else ""
            for tag_match in self._ASSUMPTION_TAG_RE.finditer(tag_line):
                tag_text = tag_match.group(0)
                findings.append(
                    {
                        "spec_file": spec_rel,
                        "category": "lingering_assumption_tag",
                        "requirement": current_req,
                        "target": tag_text,
                        "line": line_no,
                        "message": f"Bare active assumption tag '{tag_text}' remains in Living Spec.",
                    }
                )

    def _resolve_single_spec(
        self, spec_path: Path | str, root: Path
    ) -> tuple[str, Path]:
        if isinstance(spec_path, Path) and spec_path.is_absolute():
            resolved = spec_path.resolve()
            if resolved == root or not resolved.is_relative_to(root):
                raise ValueError(
                    f"Target specification path escapes workspace root '{root}': {str(spec_path)!r}"
                )
            rel_posix = resolved.relative_to(root).as_posix()
            confined = _confine_workspace_target(rel_posix, root)
        else:
            raw = str(spec_path)
            confined = _confine_workspace_target(raw, root)
            rel_posix = confined.relative_to(root).as_posix()

        if confined.is_dir():
            candidate = confined / "spec.md"
            confined = _confine_workspace_target(candidate.relative_to(root).as_posix(), root)
            rel_posix = confined.relative_to(root).as_posix()

        if not confined.is_file():
            raise FileNotFoundError(f"Specification file not found: {rel_posix}")
        return rel_posix, confined

    def check_spec_file(
        self, spec_path: Path | str, workspace_root: Path | str | None = None
    ) -> SpecDriftReport:
        root = self._resolve_root(workspace_root)
        checked_specs: list[str] = []
        findings: list[DriftFinding] = []
        errors: list[str] = []

        try:
            rel_posix, confined = self._resolve_single_spec(spec_path, root)
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
            return self._build_report(checked_specs, findings, errors)

        try:
            content = self._read_bounded_utf8(
                confined, rel_posix, self.MAX_SPEC_BYTES, "Specification"
            )
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            errors.append(f"Unable to read specification '{rel_posix}': {exc}")
            return self._build_report(checked_specs, findings, errors)

        checked_specs.append(rel_posix)
        symbol_cache: dict[str, set[str] | None] = {}
        self._scan_spec_content(rel_posix, content, root, symbol_cache, findings, errors)
        return self._build_report(checked_specs, findings, errors)

    def check_all(self, workspace_root: Path | str | None = None) -> SpecDriftReport:
        root = self._resolve_root(workspace_root)
        specs_dir = root / "docs" / "specs"
        if not specs_dir.exists():
            return self._build_report(
                [], [], ["No living specifications found: 'docs/specs' directory does not exist."]
            )
        resolved_specs_dir = specs_dir.resolve()
        if resolved_specs_dir == root or not resolved_specs_dir.is_relative_to(root):
            return self._build_report(
                [], [], [f"Directory 'docs/specs' escapes workspace root '{root}'."]
            )

        candidates = sorted(specs_dir.glob("*/spec.md"), key=lambda p: p.as_posix())
        if not candidates:
            return self._build_report(
                [], [], ["No living specifications found under 'docs/specs/*/spec.md'."]
            )

        checked_specs: list[str] = []
        findings: list[DriftFinding] = []
        errors: list[str] = []
        symbol_cache: dict[str, set[str] | None] = {}

        for candidate in candidates:
            rel_raw = candidate.relative_to(root).as_posix()
            try:
                confined = _confine_workspace_target(rel_raw, root)
                rel_posix = confined.relative_to(root).as_posix()
                content = self._read_bounded_utf8(
                    confined, rel_posix, self.MAX_SPEC_BYTES, "Specification"
                )
            except (OSError, UnicodeDecodeError, ValueError) as exc:
                errors.append(f"Unable to read specification '{rel_raw}': {exc}")
                continue
            checked_specs.append(rel_posix)
            self._scan_spec_content(rel_posix, content, root, symbol_cache, findings, errors)

        return self._build_report(checked_specs, findings, errors)

    def check_target(
        self,
        target: str | None = None,
        *,
        check_all: bool = False,
        workspace_root: Path | str | None = None,
    ) -> SpecDriftReport:
        if check_all and target is not None:
            return self._build_report(
                [], [], ["Usage error: specify either a target or --all, not both."]
            )
        if not check_all and target is None:
            return self._build_report(
                [], [], ["Usage error: provide a domain/path target or --all."]
            )
        if check_all:
            return self.check_all(workspace_root=workspace_root)

        assert target is not None
        root = self._resolve_root(workspace_root)
        cleaned = target.strip()
        if any(tok in target for tok in self._TARGET_PATH_TRIGGER_CHARS) or cleaned.endswith(".md"):
            return self.check_spec_file(target, workspace_root=root)

        if not _SLUG_RE.match(cleaned):
            return self._build_report(
                [],
                [],
                [
                    f"Invalid domain slug {target!r}: expected lowercase kebab-case matching '^[a-z0-9]+(-[a-z0-9]+)*$'."
                ],
            )

        try:
            resolved_domain_spec = _resolve_workspace_domain_target(cleaned, root)
        except ValueError as exc:
            return self._build_report([], [], [str(exc)])

        return self.check_spec_file(resolved_domain_spec, workspace_root=root)


def auto_discover_spec_and_issues(
    delta_file: Path | str | None = None,
    issues_dir: Path | str | None = None,
    workspace_root: Path | str | None = None,
) -> tuple[Path | None, Path | None]:
    """Auto-discovers specification file and issues directory under .scratch/<slug>/."""
    root = Path(workspace_root) if workspace_root else Path.cwd()

    if delta_file:
        d_path = Path(delta_file)
        if not d_path.is_absolute():
            d_path = root / d_path
        if d_path.is_dir():
            cand_spec = d_path / "spec.md"
            cand_issues = Path(issues_dir) if issues_dir else (d_path / "issues")
            if not cand_issues.is_absolute():
                cand_issues = root / cand_issues
            if cand_spec.is_file() and cand_issues.is_dir():
                return cand_spec, cand_issues
        if not d_path.is_file():
            return None, None
        if issues_dir:
            i_path = Path(issues_dir)
            if not i_path.is_absolute():
                i_path = root / i_path
            return (d_path, i_path) if i_path.is_dir() else (d_path, None)
        candidate_issues = d_path.parent / "issues"
        if candidate_issues.is_dir():
            return d_path, candidate_issues
        candidate_sibling = root / "issues"
        if candidate_sibling.is_dir():
            return d_path, candidate_sibling
        return d_path, None

    scratch_dir = root / ".scratch"
    if scratch_dir.is_dir():
        candidates: list[tuple[float, Path, Path]] = []
        for p in scratch_dir.iterdir():
            if p.is_dir():
                s_file = p / "spec.md"
                i_dir = p / "issues"
                if s_file.is_file() and i_dir.is_dir():
                    mtime = max(s_file.stat().st_mtime, i_dir.stat().st_mtime)
                    candidates.append((mtime, s_file, i_dir))
        if candidates:
            candidates.sort(key=lambda c: c[0], reverse=True)
            return candidates[0][1], candidates[0][2]

    root_spec = root / "spec.md"
    root_issues = root / "issues"
    if root_spec.is_file() and root_issues.is_dir():
        return root_spec, root_issues
    return None, None


_READ_ONLY_GIT_SUBCOMMANDS: frozenset[str] = frozenset(
    {
        "status",
        "log",
        "rev-parse",
        "symbolic-ref",
        "show",
        "show-ref",
        "for-each-ref",
        "diff",
    }
)


def _run_git(
    repo_root: Path,
    *args: str,
    read_only: bool | None = None,
) -> subprocess.CompletedProcess[str]:
    if read_only is None:
        is_read_only = bool(args) and (
            args[0] in _READ_ONLY_GIT_SUBCOMMANDS
            or args[:2] == ("branch", "--show-current")
        )
    else:
        is_read_only = read_only

    if is_read_only:
        cmd = ["git", "--no-optional-locks", *args]
        env: dict[str, str] | None = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    else:
        cmd = ["git", *args]
        env = None

    return subprocess.run(
        cmd,
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def _has_windows_drive_prefix(path: str) -> bool:
    return len(path) >= 2 and path[1] == ":" and path[0].isalpha()


def _has_excluded_inception_segment(parts: Sequence[str]) -> bool:
    lower_parts = tuple(seg.lower() for seg in parts)
    if any(seg in ("", ".", "..") or seg in _EXCLUDED_INCEPTION_SEGMENTS for seg in lower_parts):
        return True
    return any(
        lower_parts[idx] == "docs" and lower_parts[idx + 1] == "specs"
        for idx in range(len(lower_parts) - 1)
    )


def _normalize_inception_path(rel_path: str) -> tuple[str, tuple[str, ...]] | None:
    if not rel_path or "\x00" in rel_path:
        return None
    norm = rel_path.replace("\\", "/")
    if norm.startswith("/") or _has_windows_drive_prefix(norm):
        return None
    parts = tuple(norm.split("/"))
    if _has_excluded_inception_segment(parts):
        return None
    return (norm, parts)


def _compile_template_segment(segment: str) -> str:
    pieces: list[str] = []
    for piece in _PLACEHOLDER_SPLIT_RE.split(segment):
        if not piece:
            continue
        if _PLACEHOLDER_TOKEN_RE.fullmatch(piece):
            pieces.append(_PLACEHOLDER_SEGMENT_PATTERN)
        else:
            pieces.append(re.escape(piece))
    return "".join(pieces)


def _compile_custom_domain_pattern(pattern: str) -> re.Pattern[str] | None:
    if not pattern or "\x00" in pattern:
        return None
    if pattern.startswith(("http://", "https://", "/", "\\")):
        return None
    norm = pattern.replace("\\", "/")
    if norm.startswith("/") or _has_windows_drive_prefix(norm):
        return None
    is_dir = norm.endswith("/")
    body = norm[:-1] if is_dir else norm
    if not body:
        return None
    parts = body.split("/")
    if _has_excluded_inception_segment(parts):
        return None
    if any(_TEMPLATE_SEGMENT_RE.match(seg) is None for seg in parts):
        return None
    if any("><" in seg for seg in parts):
        return None

    compiled_segments = [_compile_template_segment(seg) for seg in parts]
    if is_dir:
        # Require >= 2 segments and a concrete literal segment so tokens like `src/` or `<any-dir>/`
        # never whitelist arbitrary Markdown files across the repository.
        if len(parts) < 2:
            return None
        if not any(_LITERAL_SEGMENT_RE.match(seg) is not None for seg in parts):
            return None
        prefix_re = "/".join(compiled_segments)
        return re.compile(rf"^{prefix_re}/(?:[^/]+/)*[^/]+\.md\Z")

    if not parts[-1].endswith(".md") or len(parts[-1]) <= 3:
        return None
    file_re = "/".join(compiled_segments)
    return re.compile(rf"^{file_re}\Z")


def _extract_custom_domain_paths(repo_root: Path) -> list[str]:
    domain_doc = repo_root / "docs" / "agents" / "domain.md"
    if not domain_doc.is_file():
        return []
    try:
        raw = domain_doc.read_text(encoding="utf-8")
    except OSError:
        return []

    paths: set[str] = set()
    for token in _CUSTOM_DOMAIN_TOKEN_SPLIT_RE.split(raw):
        cleaned = token.rstrip(",;:")
        while (
            cleaned.endswith(".")
            and cleaned not in (".", "..")
            and not cleaned.endswith(("/.", "/.."))
        ):
            cleaned = cleaned[:-1]
        cleaned = cleaned.replace("\\", "/")
        if (
            not cleaned
            or cleaned.startswith(("http://", "https://", "/"))
            or _has_windows_drive_prefix(cleaned)
        ):
            continue
        # Strip only exact `./` prefixes; `lstrip("./")` would turn `../` traversal into a valid path.
        while cleaned.startswith("./"):
            cleaned = cleaned[2:]
        if _compile_custom_domain_pattern(cleaned) is not None:
            paths.add(cleaned)
    return sorted(paths)


def _is_inception_doc(rel_path: str, custom_domain_paths: Sequence[str]) -> bool:
    normalized = _normalize_inception_path(rel_path)
    if normalized is None:
        return False
    norm, parts = normalized
    if parts[-1] in _CANONICAL_INCEPTION_FILENAMES:
        return True
    if len(parts) >= 3 and parts[-3] == "docs" and parts[-2] == "adr" and parts[-1].endswith(".md"):
        return True
    for custom in custom_domain_paths:
        compiled = _compile_custom_domain_pattern(custom)
        if compiled is not None and compiled.match(norm):
            return True
    return False


def _parse_porcelain_z(raw_output: str) -> list[tuple[str, str, str | None]]:
    """Parse `git status --porcelain -z -uall` into (xy, path, orig_path_for_rename_copy)."""
    entries: list[tuple[str, str, str | None]] = []
    tokens = raw_output.split("\0")
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        idx += 1
        if not tok or len(tok) < 4:
            continue
        xy = tok[:2]
        path = tok[3:]
        orig: str | None = None
        if ("R" in xy or "C" in xy) and idx < len(tokens):
            orig = tokens[idx]
            idx += 1
        entries.append((xy, path, orig))
    return entries


def run_spec_preflight(
    slug: str,
    *,
    root_dir: Path | str | None = None,
) -> SpecPreflightResult:
    """
    Execute the deterministic Feature Branch Inception & Integrity Gate
    ([BRANCH-01], [ERR-BRANCH-SLUG], [ERR-BRANCH-NESTED], [ERR-BRANCH-DIRTY],
    [ERR-BRANCH-LOCK], [EDGE-BRANCH-EXISTS]).
    """
    clean_slug = slug.strip()
    if not clean_slug or not _SLUG_RE.match(clean_slug):
        raise SpecPreflightError(
            "ERR-BRANCH-SLUG",
            f"🛑 [ERR-BRANCH-SLUG] Malformed or empty feature slug: '{slug}'.\n"
            "A lowercase kebab-case slug matching '^[a-z0-9]+(-[a-z0-9]+)*$' is required (e.g. 'auth-token-refresh').",
            exit_code=1,
        )

    repo_root = Path(root_dir).resolve() if root_dir else Path.cwd().resolve()
    branch_proc = _run_git(repo_root, "branch", "--show-current")
    if branch_proc.returncode != 0:
        raise SpecPreflightError(
            "ERR-BRANCH-LOCK",
            f"🛑 [ERR-BRANCH-LOCK] Failed to inspect current git branch in '{repo_root}': {branch_proc.stderr.strip()}",
            exit_code=1,
        )
    current_branch = branch_proc.stdout.strip()
    target_branch = f"feat/{clean_slug}"

    if current_branch not in ("main", "master", target_branch):
        raise SpecPreflightError(
            "ERR-BRANCH-NESTED",
            f"🛑 [ERR-BRANCH-NESTED] Active git branch '{current_branch}' is an unrelated non-base branch.\n"
            "To prevent nested feature branching and base branch pollution, switch to 'main' or 'master' before invoking /to-spec:\n"
            "  git checkout main && git pull origin main",
            exit_code=1,
        )

    custom_domain_paths = _extract_custom_domain_paths(repo_root)
    status_proc = _run_git(repo_root, "status", "--porcelain", "-z", "-uall")
    if status_proc.returncode != 0:
        raise SpecPreflightError(
            "ERR-BRANCH-LOCK",
            f"🛑 [ERR-BRANCH-LOCK] Failed to inspect working tree status: {status_proc.stderr.strip()}",
            exit_code=1,
        )

    has_inception_changes = False
    unstaged_inception_docs: list[str] = []
    dirty_non_docs: list[str] = []

    for xy, path, orig in _parse_porcelain_z(status_proc.stdout):
        if orig is not None:
            if _is_inception_doc(orig, custom_domain_paths) and _is_inception_doc(
                path, custom_domain_paths
            ):
                has_inception_changes = True
                if xy[1] != " ":
                    unstaged_inception_docs.append(path)
            else:
                dirty_non_docs.append(f"{orig} -> {path}")
        else:
            if _is_inception_doc(path, custom_domain_paths):
                has_inception_changes = True
                if xy == "??" or xy[1] != " ":
                    unstaged_inception_docs.append(path)
            else:
                dirty_non_docs.append(path)

    if dirty_non_docs:
        raise SpecPreflightError(
            "ERR-BRANCH-DIRTY",
            "🛑 [ERR-BRANCH-DIRTY] Uncommitted non-inception modifications detected in working tree "
            f"({', '.join(dirty_non_docs[:5])}).\n"
            "Please commit or stash changes before invoking /to-spec:\n"
            "  git stash push -m 'wip: pre-/to-spec stash'",
            exit_code=1,
        )

    git_dir_proc = _run_git(repo_root, "rev-parse", "--git-dir")
    raw_git_dir = git_dir_proc.stdout.strip() if git_dir_proc.returncode == 0 else ".git"
    git_dir_path = Path(raw_git_dir)
    if not git_dir_path.is_absolute():
        git_dir_path = (repo_root / git_dir_path).resolve()

    common_dir_proc = _run_git(repo_root, "rev-parse", "--git-common-dir")
    raw_common_dir = common_dir_proc.stdout.strip() if common_dir_proc.returncode == 0 else raw_git_dir
    git_common_path = Path(raw_common_dir)
    if not git_common_path.is_absolute():
        git_common_path = (repo_root / git_common_path).resolve()

    lock_candidates = (
        git_dir_path / "index.lock",
        git_dir_path / "HEAD.lock",
        git_dir_path / "refs" / "heads" / f"{target_branch}.lock",
        git_common_path / "refs" / "heads" / f"{target_branch}.lock",
    )
    if any(lock.exists() for lock in lock_candidates):
        raise SpecPreflightError(
            "ERR-BRANCH-LOCK",
            f"🛑 [ERR-BRANCH-LOCK] Git lock contention detected in '{git_dir_path}'.\n"
            "A stale lockfile (.git/index.lock, .git/HEAD.lock, or ref lock) is present, preventing branch inception.",
            exit_code=1,
        )

    action = "already-on-branch"
    if current_branch != target_branch:
        local_ref = _run_git(repo_root, "show-ref", "--verify", "--quiet", f"refs/heads/{target_branch}")
        if local_ref.returncode == 0:
            co_proc = _run_git(repo_root, "checkout", target_branch)
            if co_proc.returncode != 0:
                raise SpecPreflightError(
                    "ERR-BRANCH-LOCK",
                    f"🛑 [ERR-BRANCH-LOCK] Failed to checkout branch '{target_branch}': {co_proc.stderr.strip()}",
                    exit_code=1,
                )
            action = "checked-out"
        else:
            remote_proc = _run_git(
                repo_root,
                "for-each-ref",
                "--format=%(refname:short)",
                f"refs/remotes/origin/{target_branch}",
                f"refs/remotes/*/{target_branch}",
            )
            remote_ref = next(
                (line.strip() for line in remote_proc.stdout.splitlines() if line.strip()),
                "",
            )
            if remote_ref:
                co_proc = _run_git(repo_root, "checkout", target_branch)
                if co_proc.returncode != 0:
                    co_proc = _run_git(repo_root, "checkout", "--track", remote_ref)
                if co_proc.returncode != 0:
                    raise SpecPreflightError(
                        "ERR-BRANCH-LOCK",
                        f"🛑 [ERR-BRANCH-LOCK] Failed to checkout remote branch '{target_branch}' tracking '{remote_ref}': {co_proc.stderr.strip()}",
                        exit_code=1,
                    )
                action = "checked-out-remote"
            else:
                co_proc = _run_git(repo_root, "checkout", "-b", target_branch)
                if co_proc.returncode != 0:
                    raise SpecPreflightError(
                        "ERR-BRANCH-LOCK",
                        f"🛑 [ERR-BRANCH-LOCK] Failed to create branch '{target_branch}': {co_proc.stderr.strip()}",
                        exit_code=1,
                    )
                action = "created"

    confirmed_proc = _run_git(repo_root, "branch", "--show-current")
    confirmed_branch = confirmed_proc.stdout.strip()
    if confirmed_branch != target_branch:
        raise SpecPreflightError(
            "ERR-BRANCH-NESTED",
            f"🛑 [ERR-BRANCH-NESTED] Refusing inception commit on '{confirmed_branch}'; expected '{target_branch}'.",
            exit_code=1,
        )

    committed_docs: list[str] = []
    if has_inception_changes:
        if unstaged_inception_docs:
            add_proc = _run_git(repo_root, "add", "--", *unstaged_inception_docs)
            if add_proc.returncode != 0:
                raise SpecPreflightError(
                    "ERR-BRANCH-LOCK",
                    f"🛑 [ERR-BRANCH-LOCK] Failed to stage inception docs: {add_proc.stderr.strip()}",
                    exit_code=1,
                )
        staged_diff = _run_git(repo_root, "diff", "--cached", "--name-only", "-z")
        staged_names = [tok for tok in staged_diff.stdout.split("\0") if tok]
        if staged_names:
            commit_proc = _run_git(
                repo_root,
                "commit",
                "-m",
                "docs(inception): record settled decisions from /grill-with-docs",
            )
            if commit_proc.returncode != 0:
                raise SpecPreflightError(
                    "ERR-BRANCH-LOCK",
                    f"🛑 [ERR-BRANCH-LOCK] Failed to commit inception docs: {commit_proc.stderr.strip()}",
                    exit_code=1,
                )
            committed_docs = staged_names

    prefix = "ℹ️ [EDGE-BRANCH-EXISTS]" if action in ("checked-out", "checked-out-remote", "already-on-branch") else "✓ [BRANCH-01]"
    msg = (
        f"{prefix} Preflight verified on branch '{target_branch}' "
        f"(action: {action}, committed_inception_docs: {len(committed_docs)})."
    )
    return SpecPreflightResult(
        ok=True,
        slug=clean_slug,
        branch=target_branch,
        action=action,
        committed_inception_docs=committed_docs,
        message=msg,
    )


def build_spec_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agy-matt spec",
        description="Unified specification validator, delta reconciler, and branch preflight gate.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Operational mode")

    p_pre = subparsers.add_parser("preflight", help="Validate branch inception gate and checkout feat/<slug>")
    p_pre.add_argument("slug", nargs="?", default="", help="Lowercase kebab-case feature slug")
    p_pre.add_argument("--root", default=None, help="Repository root directory")
    p_pre.add_argument("--json", action="store_true", help="Emit JSON output")

    p_val = subparsers.add_parser("validate", help="Validate specification grammar, headers, and scenarios")
    p_val.add_argument("spec_file", help="Path to specification file (Delta or Living)")
    p_val.add_argument("--strict", action="store_true", help="Enforce strict tagging and step ordering")
    p_val.add_argument("--root", default=None, help="Workspace root directory")
    p_val.add_argument("--json", action="store_true", help="Output structured JSON payload")

    p_rec = subparsers.add_parser("reconcile", help="Reconcile delta spec into living spec")
    p_rec.add_argument("delta_file", nargs="?", default=None, help="Path to Delta Specification")
    p_rec.add_argument("--target", help="Explicit target Living Specification")
    p_rec.add_argument("--dry-run", action="store_true", help="Output reconciled spec without mutating disk")
    p_rec.add_argument("--root", default=None, help="Workspace root directory")

    p_cov = subparsers.add_parser("check-coverage", help="Verify delta spec requirements and scenarios map to issues")
    p_cov.add_argument("delta_file", nargs="?", default=None, help="Path to Delta Specification file")
    p_cov.add_argument("issues_dir", nargs="?", default=None, help="Directory containing issue markdown files")
    p_cov.add_argument("--target", help="Explicit target living specification")
    p_cov.add_argument("--root", default=None, help="Workspace root directory")
    p_cov.add_argument("--json", action="store_true", help="Output structured JSON coverage report")

    p_diff = subparsers.add_parser("diff-check", help="Mechanical baseline diff check between delta and living spec")
    p_diff.add_argument("delta_file", nargs="?", default=None, help="Path to delta specification file")
    p_diff.add_argument("--target", help="Explicit target living specification")
    p_diff.add_argument("--restore", action="store_true", help="Restore omitted baseline scenarios in-place")
    p_diff.add_argument("--root", default=None, help="Workspace root directory")
    p_diff.add_argument("--json", action="store_true", help="Output structured JSON diff report")

    p_seam = subparsers.add_parser("verify-seams", help="Physically verify testing seams declared in specification")
    p_seam.add_argument("spec_file", nargs="?", default=None, help="Path to specification file")
    p_seam.add_argument("--repo-root", default=".", help="Root directory of repository")
    p_seam.add_argument("--strict", action="store_true", help="Fail if zero testing seams verified")
    p_seam.add_argument("--json", action="store_true", help="Output structured JSON report")

    p_drift = subparsers.add_parser("drift", help="Check Tier 3 Living Specifications for mechanical drift")
    p_drift.add_argument("target", nargs="?", default=None, help="Domain slug or workspace-relative spec path")
    p_drift.add_argument("--all", dest="all_specs", action="store_true", help="Scan all docs/specs/*/spec.md files")
    p_drift.add_argument("--root", default=None, help="Workspace root directory")
    p_drift.add_argument("--json", action="store_true", help="Emit structured JSON drift report")

    return parser


def parse_spec_cli_args(argv: Sequence[str]) -> argparse.Namespace:
    flag_to_cmd = {
        "--preflight": "preflight",
        "--validate": "validate",
        "--reconcile": "reconcile",
        "--check-coverage": "check-coverage",
        "--diff-check": "diff-check",
        "--verify-seams": "verify-seams",
        "--drift": "drift",
    }
    normalized = [flag_to_cmd.get(arg, arg) for arg in argv]
    return build_spec_parser().parse_args(normalized)


def main(argv: Sequence[str] | None = None) -> int:
    arg_list = list(sys.argv[1:] if argv is None else argv)
    parser = build_spec_parser()
    if not arg_list:
        parser.print_help(sys.stderr)
        return 1
    if arg_list[0] in ("-h", "--help"):
        parser.print_help(sys.stdout)
        return 0

    is_drift = arg_list[0] in ("drift", "--drift")
    if is_drift:
        err_buf = io.StringIO()
        try:
            with redirect_stderr(err_buf):
                args = parse_spec_cli_args(arg_list)
        except SystemExit as exc:
            if exc.code == 0:
                return 0
            err_msg = err_buf.getvalue().strip() or "Invalid usage for 'agy-matt spec drift'."
            if "--json" in arg_list:
                err_report: SpecDriftReport = {
                    "status": "ERROR",
                    "exit_code": 1,
                    "checked_specs": [],
                    "drift_count": 0,
                    "findings": [],
                    "errors": [err_msg],
                }
                sys.stdout.write(json.dumps(err_report, indent=2) + "\n")
            else:
                sys.stderr.write(f"{err_msg}\n")
            return 1
    else:
        try:
            args = parse_spec_cli_args(arg_list)
        except SystemExit as exc:
            return exc.code if isinstance(exc.code, int) else 2

    cmd = str(getattr(args, "command", "") or "")

    if cmd == "preflight":
        try:
            res = run_spec_preflight(str(args.slug), root_dir=getattr(args, "root", None))
        except SpecPreflightError as exc:
            sys.stderr.write(f"{exc}\n")
            return exc.exit_code
        if getattr(args, "json", False):
            sys.stdout.write(json.dumps(res.to_dict(), indent=2, sort_keys=True) + "\n")
        else:
            sys.stdout.write(res.message + "\n")
        return 0

    if cmd == "validate":
        validator = SpecValidator()
        try:
            val_report = validator.validate_file(
                args.spec_file,
                strict=bool(args.strict),
                workspace_root=getattr(args, "root", None),
            )
        except (OSError, ValueError) as exc:
            val_report = {
                "valid": False,
                "errors": [str(exc)],
                "warnings": [],
                "stats": {},
            }
        if args.json:
            sys.stdout.write(json.dumps(val_report, indent=2) + "\n")
        elif val_report["valid"]:
            stats = val_report["stats"]
            stats_str = ", ".join(f"{k}: {v}" for k, v in stats.items() if k != "domain")
            sys.stdout.write(
                f"✓ Valid Specification: {args.spec_file} (Domain: {stats.get('domain', 'n/a')}, {stats_str})\n"
            )
        else:
            sys.stderr.write(f"✗ Invalid Specification: {args.spec_file}\n")
            for err in val_report["errors"]:
                sys.stderr.write(f"  - {err}\n")
        return 0 if val_report["valid"] else 1

    if cmd == "reconcile":
        reconciler = SpecReconciler()
        delta_arg: str | None = args.delta_file
        if not delta_arg:
            disc_spec, _ = auto_discover_spec_and_issues(None, None, workspace_root=args.root)
            if not disc_spec:
                sys.stderr.write("Error: Delta spec not provided and auto-discovery found no .scratch/*/spec.md\n")
                return 1
            delta_arg = str(disc_spec)
        try:
            output = reconciler.reconcile_files(
                delta_path=delta_arg,
                target_path=args.target,
                dry_run=bool(args.dry_run),
                workspace_root=args.root,
            )
            if args.dry_run:
                sys.stdout.write(output)
            else:
                target_desc = args.target or "inferred living spec target"
                sys.stdout.write(f"✓ Successfully reconciled {delta_arg} into {target_desc}\n")
            return 0
        except (OSError, ValueError) as exc:
            sys.stderr.write(f"Error during reconciliation: {exc}\n")
            return 1

    if cmd == "check-coverage":
        checker = SpecCoverageChecker()
        delta_arg = args.delta_file
        issues_arg = args.issues_dir
        ws_root = Path(args.root).resolve() if args.root else Path.cwd()
        delta_path, issues_path = auto_discover_spec_and_issues(
            delta_arg, issues_arg, workspace_root=ws_root
        )
        if not delta_path or not issues_path:
            err_msg = (
                "Specification or issues directory not found. "
                f"(delta_file: {delta_arg or 'auto-discover'}, issues_dir: {issues_arg or 'auto-discover'})"
            )
            if args.json:
                sys.stdout.write(
                    json.dumps({"covered": False, "coverage_percent": 0.0, "errors": [err_msg]}) + "\n"
                )
            else:
                sys.stderr.write(f"✗ {err_msg}\n")
            return 1

        try:
            rel_delta = delta_path.relative_to(ws_root)
        except ValueError:
            rel_delta = delta_path
        try:
            rel_issues = issues_path.relative_to(ws_root)
        except ValueError:
            rel_issues = issues_path

        try:
            cov_report = checker.check_coverage_file(
                delta_path,
                issues_path,
                target_spec=args.target,
                workspace_root=args.root,
            )
        except (OSError, ValueError) as exc:
            if args.json:
                sys.stdout.write(
                    json.dumps({"covered": False, "coverage_percent": 0.0, "errors": [str(exc)]}) + "\n"
                )
            else:
                sys.stderr.write(f"✗ {exc}\n")
            return 1
        if not delta_arg or not issues_arg:
            cov_report["auto_discovered"] = {
                "delta_file": str(rel_delta),
                "issues_dir": str(rel_issues),
            }
        if args.json:
            sys.stdout.write(json.dumps(cov_report, indent=2) + "\n")
        else:
            if not delta_arg or not issues_arg:
                sys.stdout.write(f"Auto-discovered: {rel_delta} (issues: {rel_issues})\n")
            if cov_report["covered"]:
                sys.stdout.write(
                    f"✓ 100% Spec Coverage: All {cov_report['total_requirements']} requirements and "
                    f"{cov_report['total_scenarios']} scenarios mapped across issues.\n"
                )
            else:
                sys.stderr.write(
                    f"✗ Incomplete Spec Coverage or Ticket Anatomy Failure ({cov_report['coverage_percent']}%):\n"
                )
                for a_err in cov_report.get("anatomy_errors", []):
                    sys.stderr.write(f"  {a_err}\n")
                if cov_report.get("uncovered_requirements"):
                    sys.stderr.write(
                        f"  Uncovered Requirements: {', '.join(cov_report['uncovered_requirements'])}\n"
                    )
                if cov_report.get("uncovered_scenarios"):
                    sys.stderr.write(
                        f"  Uncovered Scenarios: {', '.join(cov_report['uncovered_scenarios'])}\n"
                    )
        return 0 if cov_report["covered"] else 1

    if cmd == "diff-check":
        diff_checker = SpecBaselineDiffChecker()
        delta_arg = args.delta_file
        if not delta_arg:
            disc_spec, _ = auto_discover_spec_and_issues(None, None, workspace_root=args.root)
            if not disc_spec:
                sys.stderr.write("Error: Delta spec not provided and auto-discovery found no .scratch/*/spec.md\n")
                return 1
            delta_arg = str(disc_spec)
        try:
            diff_rep = diff_checker.diff_check_files(
                delta_arg,
                target_path=args.target,
                restore=bool(args.restore),
                workspace_root=args.root,
            )
            if args.json:
                sys.stdout.write(json.dumps(diff_rep, indent=2) + "\n")
            elif diff_rep.get("restored"):
                notices = diff_rep.get("advisory_notices", [])
                sys.stdout.write(
                    f"✓ Baseline Diff Check: Restored {len(notices)} omitted baseline scenario(s) in-place.\n"
                )
                for notice in notices:
                    sys.stdout.write(f"  {notice}\n")
            elif diff_rep["valid"]:
                sys.stdout.write(
                    f"✓ Baseline Diff Check passed: All {diff_rep['total_baseline']} baseline scenarios intact.\n"
                )
            else:
                omitted = diff_rep.get("omitted_scenarios", [])
                sys.stderr.write(
                    f"✗ Baseline Diff Check failed: {len(omitted)} baseline scenario(s) silently omitted:\n"
                )
                for om in omitted:
                    tag_str = f"[{om['tag']}] " if om.get("tag") else ""
                    sys.stderr.write(f"  - Requirement '{om['requirement']}': Scenario {tag_str}{om['name']}\n")
            return 0 if diff_rep["valid"] or (args.restore and diff_rep.get("restored")) else 1
        except (OSError, ValueError) as exc:
            if args.json:
                sys.stdout.write(json.dumps({"valid": False, "errors": [str(exc)]}, indent=2) + "\n")
            else:
                sys.stderr.write(f"Error during baseline diff check: {exc}\n")
            return 1

    if cmd == "verify-seams":
        seam_verifier = SpecSeamVerifier()
        spec_arg: str | None = args.spec_file
        if not spec_arg:
            disc_spec, _ = auto_discover_spec_and_issues(None, None, workspace_root=args.repo_root)
            if not disc_spec:
                err_msg = "Spec file not provided and auto-discovery found no .scratch/*/spec.md"
                if args.json:
                    sys.stdout.write(json.dumps({"valid": False, "errors": [err_msg]}, indent=2) + "\n")
                else:
                    sys.stderr.write(f"Error: {err_msg}\n")
                return 1
            spec_arg = str(disc_spec)
        try:
            seam_rep = seam_verifier.verify_seams_file(spec_arg, repo_root=args.repo_root)
            if args.strict and not seam_rep["verified_seams"] and not seam_rep["greenfield_contracts"]:
                seam_rep["valid"] = False
                seam_rep["errors"].append(
                    "Strict mode: No testing seams or greenfield contracts verified in specification"
                )
            if args.json:
                sys.stdout.write(json.dumps(seam_rep, indent=2) + "\n")
            elif seam_rep["valid"]:
                seams_str = ", ".join(seam_rep["verified_seams"]) if seam_rep["verified_seams"] else "none detected"
                sys.stdout.write(
                    f"✓ Physical Seams Verified: {spec_arg} ({len(seam_rep['verified_seams'])} physical seams: {seams_str})\n"
                )
                for gf in seam_rep["greenfield_contracts"]:
                    sys.stdout.write(f"  [GREENFIELD CONTRACT] {gf}\n")
            else:
                sys.stderr.write(f"✗ Physical Seam Verification failed: {spec_arg}\n")
                for err in seam_rep["errors"]:
                    sys.stderr.write(f"  - {err}\n")
            return 0 if seam_rep["valid"] else 1
        except (OSError, ValueError) as exc:
            if args.json:
                sys.stdout.write(
                    json.dumps({"valid": False, "spec_file": spec_arg, "errors": [str(exc)]}, indent=2) + "\n"
                )
            else:
                sys.stderr.write(f"Error during seam verification: {exc}\n")
            return 1

    if cmd == "drift":
        drift_checker = SpecDriftChecker()
        drift_report = drift_checker.check_target(
            getattr(args, "target", None),
            check_all=bool(getattr(args, "all_specs", False)),
            workspace_root=getattr(args, "root", None),
        )
        if getattr(args, "json", False):
            sys.stdout.write(json.dumps(drift_report, indent=2) + "\n")
        elif drift_report["status"] == "CLEAN":
            sys.stdout.write(
                f"✓ Spec Drift Check CLEAN: {len(drift_report['checked_specs'])} spec(s) checked, 0 drift findings.\n"
            )
        elif drift_report["status"] == "DRIFT_DETECTED":
            sys.stderr.write(
                f"✗ Spec Drift Detected ({drift_report['drift_count']} finding(s)):\n"
            )
            for finding in drift_report["findings"]:
                req_label = finding["requirement"] or "spec"
                sys.stderr.write(
                    f"  - [{finding['category']}] {finding['spec_file']}:{finding['line']} ({req_label}): {finding['message']}\n"
                )
        else:
            sys.stderr.write("✗ Spec Drift Check Error:\n")
            for err in drift_report["errors"]:
                sys.stderr.write(f"  - {err}\n")
        return drift_report["exit_code"]

    parser.print_help(sys.stderr)
    return 1
