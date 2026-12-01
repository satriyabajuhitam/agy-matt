#!/usr/bin/env python3
"""
scripts/internal/verify_integrity.py
Core zero-dependency structural verification engine for Antigravity Plugins.
Validates YAML frontmatter, strict naming invariants, body byte ceilings,
native glob-triggered rules, manifest/hooks/template schemas, script hygiene,
and internal markdown link integrity using Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
from dataclasses import dataclass
from urllib.parse import unquote

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

try:
    from scripts.internal import verify_routing
except ImportError:
    try:
        import verify_routing  # type: ignore[import-not-found,no-redef]
    except ImportError:
        _parent = Path(__file__).resolve().parent
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        try:
            import verify_routing  # type: ignore[no-redef]
        except ImportError:
            verify_routing = None  # type: ignore[assignment]

MAX_RULES_AGENTS_BYTES: int = 7_000
MAX_EXPANDED_RULE_BYTES: int = MAX_RULES_AGENTS_BYTES
MAX_COMPONENT_BODY_BYTES: int = 24_000
VALID_RULE_TRIGGERS: frozenset[str] = frozenset({"always_on", "model_decision", "glob", "manual"})

SKIPPED_SCHEMES: tuple[str, ...] = ("http://", "https://", "mailto:", "customization://", "conversation://")
CANONICAL_REPO_PREFIX: str = "/srv/agy-workspaces/booster/agy-matt"
EPHEMERAL_GITIGNORED_DIRS: tuple[str, ...] = (".scratch", ".worktrees", ".agents")
LINK_PATTERN: re.Pattern[str] = re.compile(r"[@!]?\[([^\]]*)\]\((<[^>]+>|[^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")

DEFAULT_TASK_GRAPH_TEMPLATE: str = (
    "# 🧭 Task Graph: <Feature Title>\n\n"
    "> **Mission**: <Feature description / core objective>\n"
    "> **Current Stage**: Stage I — Inception & Architecture\n\n"
    "## Stage I: Inception & Architecture (Command Center)\n"
    "| # | Phase | Status | Command | Deliverable |\n"
    "| :-: | :--- | :---: | :--- | :--- |\n"
    "| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md`, `docs/adr/` |\n"
    "| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/<slug>/spec.md` |\n"
    "| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `.scratch/<slug>/issues/*.md` |\n\n"
    "## Stage II: Implementation Swarm\n"
    "*Progress: 🟡 0 dari N tiket selesai*\n\n"
    "### 🎯 Active Frontier (Ready to Start)\n"
    "- [01: Core Architecture Slice](issues/01-core.md)\n\n"
    "### Status Progress Table\n"
    "| Ticket | Title | Blockers | Status | Verified Commit |\n"
    "| :--- | :--- | :--- | :--- | :--- |\n"
    "| [01](issues/01-core.md) | Core Architecture Slice | None (Frontier) | ready-for-agent | - |\n"
    "| [02](issues/02-dependent-engine.md) | Dependent Engine Slice | 01 | blocked | - |\n\n"
    "## Stage III: Verification & Delivery (Evaluation Pipeline)\n"
    "| # | Phase | Status | Command | Deliverable |\n"
    "| :-: | :--- | :---: | :--- | :--- |\n"
    "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `.scratch/<slug>/code-review.md` |\n"
    "| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⬜ pending | `/security-audit` | `.scratch/<slug>/security-audit.md` |\n"
    "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |\n"
)


class FrontmatterParseError(Exception):
    """Raised when YAML frontmatter is missing, unclosed, or invalid."""


@dataclass
class ValidationError:
    """Represents a single structural validation violation."""

    file_path: Path
    category: str
    message: str
    line: int | None = None

    def __init__(
        self,
        file_path: Path,
        category: str = "",
        message: str = "",
        line: int | None = None,
        *,
        error_code: str | None = None,
        line_number: int | None = None,
    ) -> None:
        self.file_path = file_path
        self.category = error_code if error_code is not None else category
        self.message = message
        self.line = line_number if line_number is not None else line

    @property
    def error_code(self) -> str:
        return self.category

    @property
    def line_number(self) -> int | None:
        return self.line

    def format(self, repo_root: Path | None = None) -> str:
        display_path = self.file_path
        if repo_root:
            try:
                display_path = self.file_path.relative_to(repo_root)
            except ValueError:
                pass
        line_str = f":{self.line}" if self.line is not None else ""
        return f"[{self.category}] {display_path}{line_str} -> {self.message}"


def _extract_markdown_body(content: str) -> str:
    """Return markdown body following closing YAML frontmatter delimiter."""
    lines = content.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return content
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            return "".join(lines[idx + 1 :])
    return content


def parse_frontmatter(content: str) -> dict[str, object]:
    """
    Extracts and parses YAML frontmatter delimited by initial `---` lines.
    Zero-dependency stdlib parser supporting scalars, folded/literal multiline blocks, and lists.
    """
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        raise FrontmatterParseError("Missing opening '---' delimiter at start of file.")

    end_idx = -1
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx == -1:
        raise FrontmatterParseError("Unclosed YAML frontmatter; missing closing '---' delimiter.")

    fm_lines = lines[1:end_idx]
    data: dict[str, object] = {}
    current_key: str | None = None
    multiline_mode: str | None = None
    multiline_buf: list[str] = []
    list_buf: list[str] | None = None

    def flush_multiline() -> None:
        nonlocal current_key, multiline_mode, multiline_buf
        if current_key is not None and multiline_mode is not None:
            joined = " ".join(multiline_buf) if multiline_mode in (">", ">-") else "\n".join(multiline_buf)
            data[current_key] = joined.strip()
        current_key = None
        multiline_mode = None
        multiline_buf = []

    def flush_list() -> None:
        nonlocal current_key, list_buf
        if current_key is not None and list_buf is not None:
            data[current_key] = list_buf
        current_key = None
        list_buf = None

    for raw_line in fm_lines:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if multiline_mode is not None:
            if raw_line.startswith((" ", "\t")):
                multiline_buf.append(stripped)
                continue
            flush_multiline()

        if list_buf is not None:
            if re.match(r"^\s*-\s+(.*)$", raw_line):
                m = re.match(r"^\s*-\s+(.*)$", raw_line)
                if m:
                    val = m.group(1).strip()
                    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                        val = val[1:-1]
                    list_buf.append(val)
                continue
            flush_list()

        key_match = re.match(r"^([a-zA-Z0-9_-]+):\s*(.*)$", raw_line)
        if not key_match:
            raise FrontmatterParseError(f"Malformed YAML syntax in frontmatter line: '{raw_line}'")

        key = key_match.group(1)
        val_raw = key_match.group(2).strip()
        if val_raw in (">-", ">", "|-", "|"):
            current_key = key
            multiline_mode = val_raw
            multiline_buf = []
        elif val_raw == "":
            current_key = key
            list_buf = []
        else:
            if val_raw.lower() == "true":
                data[key] = True
            elif val_raw.lower() == "false":
                data[key] = False
            elif val_raw.isdigit():
                data[key] = int(val_raw)
            else:
                if (val_raw.startswith('"') and val_raw.endswith('"')) or (
                    val_raw.startswith("'") and val_raw.endswith("'")
                ):
                    val_raw = val_raw[1:-1]
                data[key] = val_raw

    if multiline_mode is not None:
        flush_multiline()
    if list_buf is not None:
        flush_list()
    return data


class FrontmatterValidator:
    """Validates frontmatter, body byte caps (<= 24,000 B), and naming invariants for skills and agents."""

    TRIGGER_PATTERN: re.Pattern[str] = re.compile(
        r"\buse (this )?when\b|\buse (before|after|during)\b", re.IGNORECASE
    )
    CORE_OPERATIONAL_SKILLS: set[str] = {"tdd", "implement", "code-review", "diagnosing-bugs"}
    PRIMARY_SKILLS: set[str] = {"implement", "diagnosing-bugs"}
    MAX_PRIMARY_SKILL_LINES: int = 250
    REQUIRED_CORE_SECTIONS: list[str] = ["## Common Rationalizations", "## Red Flags"]
    POLY_HYGIENE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
        (re.compile(r"Bang Ben"), "personal identifier 'Bang Ben'"),
        (re.compile(r"/srv/agy-workspaces/"), "local workstation path '/srv/agy-workspaces/'"),
        (re.compile(r"""\b[Mm]odel:\s*["']?(?:pro|flash)\b["']?"""), "legacy model pin ('pro'/'flash')"),
        (re.compile(r"\bsession\.json\b"), "obsolete 'session.json' reference"),
        (re.compile(r"\bagentapi_client\.py\b"), "dead 'agentapi_client.py' reference"),
        (re.compile(r"\b(?:view_file|replace_file_content|write_to_file|read_url_content)\b"), "legacy tool name"),
    )

    def _validate_component_hygiene(self, file_path: Path, content: str) -> list[ValidationError]:
        errors: list[ValidationError] = []
        for line_no, line in enumerate(content.splitlines(), start=1):
            for pattern, desc in self.POLY_HYGIENE_PATTERNS:
                m = pattern.search(line)
                if m:
                    errors.append(ValidationError(file_path, "POLYGLOT_HYGIENE_VIOLATION", f"[ERR-POLY-02] Prohibited {desc} ({m.group(0)!r}) in '{file_path.name}'", line=line_no))
        return errors

    def validate_skill(self, skill_path: Path, max_lines: int | None = None) -> list[ValidationError]:
        errors: list[ValidationError] = []
        try:
            content = skill_path.read_text(encoding="utf-8")
        except Exception as exc:
            return [ValidationError(skill_path, "FILE_READ_ERROR", f"Could not read skill file: {exc}")]

        line_count = len(content.splitlines())
        try:
            data = parse_frontmatter(content)
        except FrontmatterParseError as fpe:
            return [ValidationError(skill_path, "SKILL_FRONTMATTER_INVALID", f"FRONTMATTER_MALFORMED: {fpe}")]

        name = data.get("name")
        expected_name = skill_path.parent.name
        if not name or not isinstance(name, str):
            errors.append(ValidationError(skill_path, "SKILL_FRONTMATTER_INVALID", "Missing or empty required field 'name' (MISSING_FIELD)"))
        elif name != expected_name:
            errors.append(ValidationError(skill_path, "STRICT_NAMING_INVARIANT", f"Strict Naming Invariant violation: declared name '{name}' does not match parent directory slug '{expected_name}'"))

        description = data.get("description")
        if not description or not isinstance(description, str) or not description.strip():
            errors.append(ValidationError(skill_path, "SKILL_FRONTMATTER_INVALID", "Missing or empty required field 'description' (MISSING_FIELD)"))
        elif not self.TRIGGER_PATTERN.search(description):
            errors.append(ValidationError(skill_path, "TRIGGER_PHRASE_MISSING", f"Skill description lacks explicit trigger phrasing matching '\\buse (this )?when\\b|\\buse (before|after|during)\\b': '{description}'"))

        skill_name = name if isinstance(name, str) and name else expected_name
        effective_max = max_lines if max_lines is not None else (self.MAX_PRIMARY_SKILL_LINES if skill_name in self.PRIMARY_SKILLS else None)
        if effective_max is not None and line_count > effective_max:
            errors.append(ValidationError(skill_path, "SKILL_LINE_COUNT_EXCEEDED", f"Primary skill '{skill_name}' exceeds physical line count ceiling ({line_count} > {effective_max} lines)"))

        body_bytes = len(_extract_markdown_body(content).encode("utf-8"))
        if body_bytes > MAX_COMPONENT_BODY_BYTES:
            errors.append(ValidationError(skill_path, "SKILL_BODY_SIZE_EXCEEDED", f"Skill '{skill_name}' body exceeds 24,000 bytes ({body_bytes} > {MAX_COMPONENT_BODY_BYTES} bytes)"))

        if skill_name in self.CORE_OPERATIONAL_SKILLS:
            for section in self.REQUIRED_CORE_SECTIONS:
                if not re.search(rf"^##\s+{re.escape(section.lstrip('#').strip())}\b", content, re.MULTILINE):
                    errors.append(ValidationError(skill_path, "MISSING_SECTION", f"Core operational skill '{skill_name}' is missing required section '{section}'"))

        if skill_name in self.PRIMARY_SKILLS:
            errors.extend(self.validate_skill_reference_navigation(skill_path))
        errors.extend(self._validate_component_hygiene(skill_path, content))
        return errors

    def validate_skill_reference_navigation(self, skill_path: Path) -> list[ValidationError]:
        """[EDGE-PROG-DISC-02] Validates bidirectional reference navigation and anchor collision avoidance."""
        errors: list[ValidationError] = []
        skill_dir = skill_path if skill_path.is_dir() else skill_path.parent
        skill_file = skill_dir / "SKILL.md" if skill_path.is_dir() else skill_path
        if not skill_file.exists():
            return [ValidationError(skill_file, "FILE_READ_ERROR", f"Skill file not found at '{skill_file}'")]

        refs_dir = skill_dir / "references"
        ref_files = sorted(p for p in refs_dir.glob("*.md") if p.is_file()) if refs_dir.is_dir() else []
        if not ref_files:
            return []

        parent_slugs = {slug: (ln, title) for ln, title, slug in self._extract_markdown_headings(skill_file)}
        seen_ref_slugs: dict[str, tuple[str, int, str]] = {}

        for ref_file in ref_files:
            try:
                ref_content = ref_file.read_text(encoding="utf-8")
            except Exception as exc:
                errors.append(ValidationError(ref_file, "FILE_READ_ERROR", f"Could not read reference file: {exc}"))
                continue

            has_backlink = False
            in_fence = False
            for line in ref_content.splitlines():
                stripped = line.strip()
                if stripped.startswith(("```", "~~~")):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                for m in LINK_PATTERN.finditer(line):
                    if any(s.start() <= m.start() and m.end() <= s.end() for s in re.finditer(r"(`+)(.+?)\1", line)):
                        continue
                    raw_target = m.group(2).strip().strip("<>")
                    clean_url = unquote(raw_target.split("#", 1)[0].strip())
                    if clean_url in ("../SKILL.md", "SKILL.md"):
                        has_backlink = True
                        break
                    if clean_url.endswith("SKILL.md"):
                        try:
                            if (ref_file.parent / clean_url).resolve() == skill_file.resolve():
                                has_backlink = True
                                break
                        except Exception:
                            pass
                if has_backlink:
                    break

            if not has_backlink:
                errors.append(ValidationError(ref_file, "MISSING_BACKLINK", f"Extracted reference document '{ref_file.name}' lacks a verified backlink navigating back to canonical parent SKILL.md"))

            for line_no, raw_title, slug in self._extract_markdown_headings(ref_file):
                if slug in parent_slugs:
                    p_line, p_title = parent_slugs[slug]
                    errors.append(ValidationError(ref_file, "ANCHOR_COLLISION", f"Heading anchor '#{slug}' in '{ref_file.name}' (line {line_no}: '{raw_title}') collides with parent SKILL.md heading '{p_title}' (line {p_line})", line=line_no))
                elif slug in seen_ref_slugs:
                    prev_file, prev_line, prev_title = seen_ref_slugs[slug]
                    if prev_file != ref_file.name:
                        errors.append(ValidationError(ref_file, "ANCHOR_COLLISION", f"Heading anchor '#{slug}' in '{ref_file.name}' (line {line_no}: '{raw_title}') collides with reference document '{prev_file}' heading '{prev_title}' (line {prev_line})", line=line_no))
                else:
                    seen_ref_slugs[slug] = (ref_file.name, line_no, raw_title)
        return errors

    @staticmethod
    def _extract_markdown_headings(file_path: Path) -> list[tuple[int, str, str]]:
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return []
        headings: list[tuple[int, str, str]] = []
        in_fence = False
        for line_no, line in enumerate(content.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith(("```", "~~~")):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            m = re.match(r"^#{1,6}\s+(.*)", stripped)
            if m:
                raw_title = m.group(1).strip()
                custom_id = re.search(r"\{#([^}]+)\}\s*$", raw_title)
                slug = custom_id.group(1).strip() if custom_id else FrontmatterValidator._slugify_heading(raw_title)
                if slug:
                    headings.append((line_no, raw_title, slug))
        return headings

    @staticmethod
    def _slugify_heading(text: str) -> str:
        return slugify_heading(text)

    def validate_agent(self, agent_path: Path) -> list[ValidationError]:
        errors: list[ValidationError] = []
        try:
            content = agent_path.read_text(encoding="utf-8")
        except Exception as exc:
            return [ValidationError(agent_path, "FILE_READ_ERROR", f"Could not read agent file: {exc}")]
        try:
            data = parse_frontmatter(content)
        except FrontmatterParseError as fpe:
            return [ValidationError(agent_path, "FRONTMATTER_MALFORMED", str(fpe))]

        name = data.get("name")
        expected_name = agent_path.stem
        if not name or not isinstance(name, str):
            errors.append(ValidationError(agent_path, "MISSING_FIELD", "Missing or empty required field 'name'"))
        elif name != expected_name:
            errors.append(ValidationError(agent_path, "STRICT_NAMING_INVARIANT", f"Strict Naming Invariant violation: declared name '{name}' does not match filename slug '{expected_name}'"))

        description = data.get("description")
        if not description or not isinstance(description, str) or not description.strip():
            errors.append(ValidationError(agent_path, "MISSING_FIELD", "Missing or empty required field 'description'"))

        tools = data.get("tools")
        if not tools or not isinstance(tools, list) or len(tools) == 0:
            errors.append(ValidationError(agent_path, "MISSING_FIELD", "Missing or empty required field 'tools' (must be a non-empty list)"))

        model = data.get("model")
        if not isinstance(model, str) or model.strip() != "inherit":
            errors.append(ValidationError(agent_path, "AGENT_MODEL_POLICY_VIOLATION", f"Inherit-First Model Policy violation: agent '{expected_name}' must declare 'model: inherit' (got {model!r})"))
        if "role" in data:
            errors.append(ValidationError(agent_path, "AGENT_ILLEGAL_FRONTMATTER_KEY", f"[ERR-POLY-02] Illegal agent frontmatter key 'role:' in '{agent_path.name}'"))
        body_bytes = len(_extract_markdown_body(content).encode("utf-8"))
        if body_bytes > MAX_COMPONENT_BODY_BYTES:
            errors.append(ValidationError(agent_path, "AGENT_BODY_SIZE_EXCEEDED", f"Agent '{expected_name}' body exceeds 24,000 bytes ({body_bytes} > {MAX_COMPONENT_BODY_BYTES} bytes)"))
        errors.extend(self._validate_component_hygiene(agent_path, content))
        return errors

    def validate_all(self, root_dir: Path) -> tuple[int, int, list[ValidationError]]:
        all_errors: list[ValidationError] = []
        skills_root, agents_root = root_dir / "skills", root_dir / "agents"
        skill_files = sorted(skills_root.glob("*/SKILL.md")) if skills_root.exists() else []
        agent_files = sorted(agents_root.glob("*.md")) if agents_root.exists() else []
        for sf in skill_files:
            all_errors.extend(self.validate_skill(sf))
        for af in agent_files:
            all_errors.extend(self.validate_agent(af))
        for dir_root, seen_set, label in ((skills_root, set(skill_files), "skill"), (agents_root, set(agent_files), "agent")):
            if not dir_root.exists():
                continue
            for md_file in sorted(dir_root.rglob("*.md")):
                if md_file not in seen_set and md_file.is_file():
                    try:
                        all_errors.extend(self._validate_component_hygiene(md_file, md_file.read_text(encoding="utf-8")))
                    except Exception as exc:
                        all_errors.append(ValidationError(md_file, "FILE_READ_ERROR", f"Could not read {label} file: {exc}"))
        return len(skill_files), len(agent_files), all_errors


V1_MANIFEST_SCHEMA_URL: str = "https://antigravity.google/schemas/v1/plugin.json"
MAX_SUGGESTED_PROMPTS: int = 3
PERMITTED_MANIFEST_KEYS: set[str] = {
    "$schema", "name", "displayName", "description", "version", "suggestedPrompts",
    "disabled", "logo", "author", "homepage", "repository", "license", "keywords",
}


class ManifestValidator:
    """Validates plugin.json, hooks.json, native glob rules, templates, scripts, parity, and docs hygiene."""

    MAX_EXPANDED_RULE_BYTES: int = MAX_RULES_AGENTS_BYTES

    CORE_TEMPLATE_ASSETS: tuple[str, ...] = ("report-template.html", "report-tokens.css", "prototype-switcher.html", "CONSTRAINTS.md")
    DEPRECATED_TEMPLATE_SUBDIRS: tuple[str, ...] = ("codemod", "scenario")
    CANONICAL_RUNTIME_ASSETS: tuple[str, ...] = ("plugin.json", "hooks.json", "icon.png", "README.md", "skills", "agents", "rules", "scripts", "templates")
    INSTALLER_CHANNELS: tuple[str, ...] = ("install.sh", "scripts/install.sh", "scripts/enable-in-project.sh", "scripts/package-bundle.sh")
    REQUIRED_TICKET_TEMPLATES: tuple[str, ...] = ("ticket-template-local.md", "ticket-template-github.md")
    REQUIRED_TICKET_METADATA_KEYS: tuple[str, ...] = ("**Context:**", "**Seam:**", "**Must Not Touch:**", "**Verification:**", "**Guardrails:**")

    BANNED_SHELL_COMMENT_PATTERNS = [
        (re.compile(r"^\s*#\s*Parse (?:options|args|arguments|flags)\b", re.IGNORECASE), "Parse options/args"),
        (re.compile(r"^\s*#\s*Check for required (?:HTTP download client|tar|curl|wget)\b", re.IGNORECASE), "Check for required HTTP client/tar"),
        (re.compile(r"^\s*#\s*Check for (?:tar|curl|wget)\b", re.IGNORECASE), "Check for tool existence"),
        (re.compile(r"^\s*#\s*(?:Compute|Print) summary metrics\b", re.IGNORECASE), "Compute/Print summary metrics"),
        (re.compile(r"^\s*#\s*Package runtime assets into (?:gzip )?tarball\b", re.IGNORECASE), "Package runtime assets"),
        (re.compile(r"^\s*#\s*Compute SHA256 checksum\b", re.IGNORECASE), "Compute SHA256 checksum"),
    ]

    def validate_skill(self, skill_path: Path, max_lines: int | None = None) -> list[ValidationError]:
        return FrontmatterValidator().validate_skill(skill_path, max_lines=max_lines)

    def validate_skill_reference_navigation(self, skill_path: Path) -> list[ValidationError]:
        return FrontmatterValidator().validate_skill_reference_navigation(skill_path)

    def _validate_manifest_asset_path(
        self, manifest_path: Path, field_name: str, field_val: object
    ) -> tuple[Path | None, list[ValidationError]]:
        if not isinstance(field_val, str) or not field_val.strip():
            return None, [ValidationError(manifest_path, "MALFORMED_FIELD", f"Field '{field_name}' must be a non-empty string in plugin.json")]
        if "\x00" in field_val:
            return None, [ValidationError(manifest_path, "PATH_CONFINEMENT_VIOLATION", f"Field '{field_name}' contains embedded NUL byte")]
        clean_val = field_val.strip()
        normalized_val = clean_val.replace("\\", "/")
        if (
            ".." in Path(normalized_val).parts
            or ".." in normalized_val.split("/")
            or Path(clean_val).is_absolute()
            or clean_val.startswith(("/", "\\"))
            or os.path.isabs(clean_val)
            or bool(re.match(r"^[a-zA-Z]:", clean_val))
        ):
            return None, [ValidationError(manifest_path, "PATH_CONFINEMENT_VIOLATION", f"Field '{field_name}' must be a relative workspace path without parent traversal (got '{field_val}')")]
        rel_token = normalized_val
        while rel_token.startswith("./"):
            rel_token = rel_token[2:]
        target_path = manifest_path.parent / rel_token
        try:
            if not stat.S_ISREG(target_path.stat().st_mode):
                return None, [ValidationError(manifest_path, "FILE_NOT_FOUND", f"Target file for '{field_name}' does not exist (expected at {rel_token})")]
        except FileNotFoundError:
            return None, [ValidationError(manifest_path, "FILE_NOT_FOUND", f"Target file for '{field_name}' does not exist (expected at {rel_token})")]
        except (OSError, ValueError) as exc:
            return None, [ValidationError(manifest_path, "FILE_READ_ERROR", f"Could not inspect target file for '{field_name}' at {rel_token}: {exc}")]
        try:
            target_path.resolve().relative_to(manifest_path.parent.resolve())
        except (ValueError, RuntimeError):
            return None, [ValidationError(manifest_path, "PATH_CONFINEMENT_VIOLATION", f"Field '{field_name}' resolves outside plugin root (got '{field_val}')")]
        except OSError as exc:
            return None, [ValidationError(manifest_path, "FILE_READ_ERROR", f"Could not resolve target path for '{field_name}' at {rel_token}: {exc}")]
        return target_path, []

    def _validate_png_icon(self, manifest_path: Path, img_path: Path) -> list[ValidationError]:
        try:
            icon_bytes = img_path.read_bytes()
        except OSError as exc:
            return [ValidationError(manifest_path, "FILE_READ_ERROR", f"Could not read icon file '{img_path.name}': {exc}")]
        errors: list[ValidationError] = []
        if len(icon_bytes) >= 15360:
            errors.append(ValidationError(manifest_path, "INVALID_ICON_SIZE", f"Icon file size {len(icon_bytes)} bytes exceeds maximum permitted 15360 bytes (15 KB)"))
        if len(icon_bytes) < 26:
            errors.append(ValidationError(manifest_path, "INVALID_ICON_FORMAT", f"Icon file truncated ({len(icon_bytes)} bytes); minimum 26 header bytes required"))
        elif not icon_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            errors.append(ValidationError(manifest_path, "INVALID_ICON_FORMAT", "Icon file does not declare valid 8-byte PNG signature"))
        elif icon_bytes[12:16] != b"IHDR":
            chunk_repr = icon_bytes[12:16].decode("latin1", errors="replace")
            errors.append(ValidationError(manifest_path, "INVALID_ICON_FORMAT", f"First PNG chunk must be 'IHDR', got '{chunk_repr}'"))
        else:
            try:
                width, height, bit_depth, color_type = struct.unpack(">IIBB", icon_bytes[16:26])
                if width != 256 or height != 256:
                    errors.append(ValidationError(manifest_path, "INVALID_ICON_GEOMETRY", f"Icon dimensions must be 256x256, got {width}x{height}"))
                if bit_depth != 8:
                    errors.append(ValidationError(manifest_path, "INVALID_ICON_BIT_DEPTH", f"Icon bit depth must be 8, got {bit_depth}"))
                if color_type != 6:
                    errors.append(ValidationError(manifest_path, "INVALID_ICON_COLOR_TYPE", f"Icon color type must be 6 (RGBA), got {color_type}"))
            except (struct.error, IndexError) as exc:
                errors.append(ValidationError(manifest_path, "INVALID_ICON_FORMAT", f"Failed to unpack PNG IHDR header: {exc}"))
        return errors

    def validate_manifest(self, manifest_path: Path, skills_dir: Path) -> list[ValidationError]:
        errors: list[ValidationError] = []
        try:
            if not stat.S_ISREG(manifest_path.stat().st_mode):
                return [ValidationError(manifest_path, "MANIFEST_NOT_FOUND", "Missing required manifest 'plugin.json' at workspace root")]
        except FileNotFoundError:
            return [ValidationError(manifest_path, "MANIFEST_NOT_FOUND", "Missing required manifest 'plugin.json' at workspace root")]
        except OSError as exc:
            return [ValidationError(manifest_path, "FILE_READ_ERROR", f"Could not inspect manifest file '{manifest_path.name}': {exc}")]

        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except UnicodeDecodeError as exc:
            return [ValidationError(manifest_path, "MANIFEST_MALFORMED", f"Invalid UTF-8 in manifest file: {exc}")]
        except json.JSONDecodeError as exc:
            return [ValidationError(manifest_path, "MANIFEST_MALFORMED", f"Invalid JSON in plugin.json: {exc}")]
        except Exception as exc:
            return [ValidationError(manifest_path, "FILE_READ_ERROR", f"Could not read manifest file: {exc}")]

        if not isinstance(data, dict):
            return [ValidationError(manifest_path, "MANIFEST_MALFORMED", "Root of plugin.json must be a JSON object")]

        for key in data.keys():
            if key not in PERMITTED_MANIFEST_KEYS:
                errors.append(ValidationError(manifest_path, "ILLEGAL_MANIFEST_FIELD", f"Unrecognized top-level field '{key}' in plugin.json (permitted: {sorted(PERMITTED_MANIFEST_KEYS)})"))

        schema = data.get("$schema")
        if schema is None:
            errors.append(ValidationError(manifest_path, "MISSING_FIELD", "Missing required field '$schema' in plugin.json"))
        elif not isinstance(schema, str) or not schema.strip():
            errors.append(ValidationError(manifest_path, "MALFORMED_FIELD", "Field '$schema' must be a non-empty string in plugin.json"))
        elif schema.strip() != V1_MANIFEST_SCHEMA_URL:
            errors.append(ValidationError(manifest_path, "INVALID_MANIFEST_SCHEMA", f"Declared '$schema' ('{schema}') must equal '{V1_MANIFEST_SCHEMA_URL}'"))

        name = data.get("name")
        if not name or not isinstance(name, str):
            errors.append(ValidationError(manifest_path, "MISSING_FIELD", "Missing or empty required field 'name' in plugin.json"))
        elif name != "agy-matt":
            errors.append(ValidationError(manifest_path, "MANIFEST_NAME_MISMATCH", f"Declared plugin name '{name}' does not match expected name 'agy-matt'"))

        suggested_prompts = data.get("suggestedPrompts")
        if suggested_prompts is not None:
            if not isinstance(suggested_prompts, list):
                errors.append(ValidationError(manifest_path, "MALFORMED_FIELD", "Field 'suggestedPrompts' must be an array of strings"))
            else:
                if len(suggested_prompts) > MAX_SUGGESTED_PROMPTS:
                    errors.append(ValidationError(manifest_path, "SUGGESTED_PROMPTS_LIMIT_EXCEEDED", f"Field 'suggestedPrompts' must contain at most {MAX_SUGGESTED_PROMPTS} entries (got {len(suggested_prompts)})"))
                for idx, item in enumerate(suggested_prompts):
                    if not isinstance(item, str) or not item.strip():
                        errors.append(ValidationError(manifest_path, "MALFORMED_FIELD", f"Entry {idx} in 'suggestedPrompts' must be a non-empty string"))
                        continue
                    for cmd in re.findall(r"\(/([a-zA-Z0-9_-]+)\)", item):
                        if not (skills_dir / cmd / "SKILL.md").exists():
                            errors.append(ValidationError(manifest_path, "ORPHANED_SUGGESTED_PROMPT", f"Suggested prompt references non-existent skill '/{cmd}' (expected at skills/{cmd}/SKILL.md)"))

        if "disabled" in data and not isinstance(data["disabled"], bool):
            errors.append(ValidationError(manifest_path, "MALFORMED_FIELD", "Field 'disabled' must be a boolean in plugin.json"))

        if "keywords" in data:
            keywords_val = data["keywords"]
            if not isinstance(keywords_val, list) or any(not isinstance(kw, str) or not kw.strip() for kw in keywords_val):
                errors.append(ValidationError(manifest_path, "MALFORMED_FIELD", "Field 'keywords' must be an array of non-empty strings in plugin.json"))

        logo_val = data.get("logo")
        if logo_val is None:
            errors.append(ValidationError(manifest_path, "MISSING_FIELD", "Missing required field 'logo' in plugin.json"))
        else:
            logo_path, path_errs = self._validate_manifest_asset_path(manifest_path, "logo", logo_val)
            errors.extend(path_errs)
            if logo_path is not None:
                errors.extend(self._validate_png_icon(manifest_path, logo_path))

        hooks_file = manifest_path.parent / "hooks.json"
        if hooks_file.exists() or hooks_file.is_symlink():
            try:
                hooks_file.resolve().relative_to(manifest_path.parent.resolve())
            except (ValueError, RuntimeError):
                errors.append(ValidationError(manifest_path, "PATH_CONFINEMENT_VIOLATION", "Root 'hooks.json' resolves outside plugin root"))
            except OSError as exc:
                errors.append(ValidationError(manifest_path, "FILE_READ_ERROR", f"Could not inspect hooks file '{hooks_file.name}': {exc}"))
            else:
                try:
                    hooks_data = json.loads(hooks_file.read_text(encoding="utf-8"))
                    if not isinstance(hooks_data, dict):
                        errors.append(ValidationError(manifest_path, "HOOKS_MALFORMED", f"Root of hooks file '{hooks_file.name}' must be a JSON object"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    errors.append(ValidationError(manifest_path, "HOOKS_MALFORMED", f"Invalid JSON or UTF-8 in hooks file '{hooks_file.name}': {exc}"))
                except OSError as exc:
                    errors.append(ValidationError(manifest_path, "FILE_READ_ERROR", f"Could not read hooks file '{hooks_file.name}': {exc}"))
        return errors

    def validate_hooks(self, hooks_path: Path) -> list[ValidationError]:
        errors: list[ValidationError] = []
        if not hooks_path.exists():
            return [ValidationError(hooks_path, "HOOKS_NOT_FOUND", "hooks.json file not found")]
        try:
            data = json.loads(hooks_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return [ValidationError(hooks_path, "HOOKS_MALFORMED", f"Invalid JSON in hooks.json: {exc}")]
        except Exception as exc:
            return [ValidationError(hooks_path, "FILE_READ_ERROR", f"Could not read hooks file: {exc}")]

        if not isinstance(data, dict):
            return [ValidationError(hooks_path, "HOOKS_MALFORMED", "Root of hooks.json must be a JSON object")]

        def check_hook_item(item: object, scope: str) -> None:
            if not isinstance(item, dict):
                errors.append(ValidationError(hooks_path, "HOOKS_MALFORMED_COMMAND", f"Hook entry in '{scope}' must be an object"))
                return
            command = item.get("command")
            if not command or not isinstance(command, str) or not command.strip():
                errors.append(ValidationError(hooks_path, "HOOKS_MALFORMED_COMMAND", f"Hook declaration in '{scope}' has missing, empty, or non-string 'command'"))
            hook_type = item.get("type")
            if hook_type is not None and hook_type != "command":
                errors.append(ValidationError(hooks_path, "HOOKS_MALFORMED_TYPE", f"Hook entry in '{scope}' has unsupported type '{hook_type}' (permitted: 'command')"))
            timeout = item.get("timeout")
            if timeout is not None and (not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0):
                errors.append(ValidationError(hooks_path, "HOOKS_MALFORMED_TIMEOUT", f"Hook entry in '{scope}' has invalid timeout '{timeout}' (must be a positive integer)"))
            if isinstance(command, str) and command.strip().startswith("./"):
                script_token = command.strip().split()[0]
                script_rel = script_token[2:]
                target_script = hooks_path.parent / script_rel
                if not target_script.exists():
                    for p_idx in (1, 2):
                        if len(hooks_path.resolve().parents) > p_idx:
                            alt = hooks_path.resolve().parents[p_idx] / script_rel
                            if alt.exists():
                                target_script = alt
                                break
                if not target_script.exists():
                    errors.append(ValidationError(hooks_path, "HOOKS_MISSING_SCRIPT", f"Hook script '{script_token}' in '{scope}' does not exist relative to hooks root"))
                elif not os.access(target_script, os.X_OK):
                    errors.append(ValidationError(hooks_path, "HOOKS_SCRIPT_NOT_EXECUTABLE", f"Hook script '{script_token}' in '{scope}' is not executable (+x)"))

        def check_event_item(item: object, scope: str) -> None:
            if not isinstance(item, dict):
                errors.append(ValidationError(hooks_path, "HOOKS_MALFORMED_COMMAND", f"Hook entry in '{scope}' must be an object"))
                return
            if "matcher" in item or "hooks" in item:
                matcher = item.get("matcher")
                if matcher is None or not isinstance(matcher, str):
                    errors.append(ValidationError(hooks_path, "HOOKS_MALFORMED_MATCHER", f"Grouped hook entry in '{scope}' has missing, empty, or non-string 'matcher'"))
                grouped_hooks = item.get("hooks")
                if not isinstance(grouped_hooks, list) or len(grouped_hooks) == 0:
                    errors.append(ValidationError(hooks_path, "HOOKS_MALFORMED_GROUP", f"Grouped hook entry in '{scope}' must contain a non-empty 'hooks' list"))
                else:
                    for idx, sub_hook in enumerate(grouped_hooks):
                        check_hook_item(sub_hook, f"{scope}[matcher='{matcher}'].hooks[{idx}]")
            else:
                check_hook_item(item, scope)

        for bundle_key, bundle_val in data.items():
            if isinstance(bundle_val, dict):
                for event_key, event_val in bundle_val.items():
                    if event_key == "enabled":
                        continue
                    if isinstance(event_val, list):
                        for hook in event_val:
                            check_event_item(hook, f"{bundle_key}.{event_key}")
                    elif isinstance(event_val, dict):
                        check_event_item(event_val, f"{bundle_key}.{event_key}")
            elif isinstance(bundle_val, list):
                for hook in bundle_val:
                    check_event_item(hook, bundle_key)
        return errors

    def validate_gate_config(self, config_path: Path) -> list[ValidationError]:
        errors: list[ValidationError] = []
        if not config_path.exists():
            return [ValidationError(config_path, "CONFIG_NOT_FOUND", f"Configuration file not found: {config_path.name}")]
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return [ValidationError(config_path, "CONFIG_MALFORMED", f"Invalid JSON in {config_path.name}: {exc}")]
        except Exception as exc:
            return [ValidationError(config_path, "FILE_READ_ERROR", f"Could not read config file: {exc}")]

        if not isinstance(data, dict):
            return [ValidationError(config_path, "CONFIG_MALFORMED", f"Root of {config_path.name} must be a JSON object")]

        permitted_keys = {"$schema", "title", "description", "enabled", "command", "timeout"}
        for k in data.keys():
            if k not in permitted_keys:
                errors.append(ValidationError(config_path, "CONFIG_ILLEGAL_FIELD", f"Unrecognized field '{k}' in {config_path.name} (permitted: {sorted(permitted_keys)})"))
        if "enabled" in data and not isinstance(data["enabled"], bool):
            errors.append(ValidationError(config_path, "CONFIG_MALFORMED_FIELD", f"Field 'enabled' in {config_path.name} must be a boolean"))
        if "command" in data and (not isinstance(data["command"], str) or not data["command"].strip()):
            errors.append(ValidationError(config_path, "CONFIG_MALFORMED_FIELD", f"Field 'command' in {config_path.name} must be a non-empty string"))
        if "timeout" in data:
            t = data["timeout"]
            if not isinstance(t, int) or isinstance(t, bool) or t <= 0:
                errors.append(ValidationError(config_path, "CONFIG_MALFORMED_FIELD", f"Field 'timeout' in {config_path.name} must be a positive integer"))
        return errors

    def validate_ticket_templates(self, resources_dir: Path) -> tuple[int, list[ValidationError]]:
        errors: list[ValidationError] = []
        if not resources_dir.exists():
            return 0, [ValidationError(resources_dir, "TEMPLATE_NOT_FOUND", f"Directory does not exist: {resources_dir}")]

        scanned = 0
        for template_name in self.REQUIRED_TICKET_TEMPLATES:
            target_file = resources_dir / template_name
            if not target_file.is_file():
                errors.append(ValidationError(target_file, "TEMPLATE_NOT_FOUND", f"Required ticket template '{template_name}' not found in {resources_dir.name}/"))
                continue
            scanned += 1
            try:
                content = target_file.read_text(encoding="utf-8")
            except Exception as exc:
                errors.append(ValidationError(target_file, "FILE_READ_ERROR", f"Could not read {template_name}: {exc}"))
                continue
            if not content.strip():
                errors.append(ValidationError(target_file, "TEMPLATE_EMPTY", f"Ticket template '{template_name}' is empty"))
                continue

            for key in self.REQUIRED_TICKET_METADATA_KEYS:
                clean_key = key.replace("*", "").rstrip(":")
                if re.search(rf"^\s*\*\*{re.escape(clean_key)}:\*\*", content, re.MULTILINE):
                    continue
                if re.search(rf"^\s*{re.escape(clean_key)}:", content, re.MULTILINE):
                    errors.append(ValidationError(target_file, "TEMPLATE_MISSING_METADATA", f"Ticket template '{template_name}' has unbolded metadata key '{clean_key}:' (must be formatted as '**{clean_key}:**')"))
                elif re.search(rf"^\s*\*\*{re.escape(clean_key)}\*\*:", content, re.MULTILINE):
                    errors.append(ValidationError(target_file, "TEMPLATE_MISSING_METADATA", f"Ticket template '{template_name}' has misplaced colon in '**{clean_key}**:' (must be formatted as '**{clean_key}:**')"))
                else:
                    errors.append(ValidationError(target_file, "TEMPLATE_MISSING_METADATA", f"Ticket template '{template_name}' is missing required metadata key '{key}'"))

            if re.search(r"^#+\s*Ready-to-Run Starter Prompt", content, re.MULTILINE | re.IGNORECASE):
                errors.append(ValidationError(target_file, "TEMPLATE_LEGACY_STARTER_PROMPT", f"Ticket template '{template_name}' contains deprecated '## Ready-to-Run Starter Prompt' section"))
            code_blocks = re.findall(r"(?:`{3,}|~{3,})[a-zA-Z0-9_-]*\s*\n(.*?)[\s\n]*(?:`{3,}|~{3,})", content, re.DOTALL)
            if any("/implement" in block for block in code_blocks):
                errors.append(ValidationError(target_file, "TEMPLATE_LEGACY_STARTER_PROMPT", f"Ticket template '{template_name}' contains deprecated fenced code block with '/implement'"))
        return scanned, errors

    def validate_rules(self, rules_dir: Path) -> tuple[int, list[ValidationError]]:
        """Validates Antigravity native 1-level rules: AGENTS.md <= 7,000 B, no @[...], no nested dirs, YAML trigger/globs."""
        errors: list[ValidationError] = []
        if not rules_dir.exists():
            return 0, [ValidationError(rules_dir, "RULES_NOT_FOUND", f"Directory does not exist: {rules_dir}")]

        master_agents = rules_dir / "AGENTS.md"
        if not master_agents.is_file():
            errors.append(ValidationError(master_agents, "RULE_NOT_FOUND", "Missing always-on entrypoint 'rules/AGENTS.md'"))
        else:
            try:
                agents_raw = master_agents.read_bytes()
                agents_text = agents_raw.decode("utf-8")
            except Exception as exc:
                errors.append(ValidationError(master_agents, "FILE_READ_ERROR", f"Could not read rules/AGENTS.md: {exc}"))
            else:
                if not agents_text.strip():
                    errors.append(ValidationError(master_agents, "RULE_EMPTY", "Rule entrypoint 'rules/AGENTS.md' is empty"))
                if len(agents_raw) > MAX_RULES_AGENTS_BYTES:
                    errors.append(ValidationError(master_agents, "RULE_SIZE_LIMIT_EXCEEDED", f"Always-on rule 'rules/AGENTS.md' ({len(agents_raw)} bytes) exceeds budget of {MAX_RULES_AGENTS_BYTES} bytes"))
                active = re.sub(r"(?:`{3,}|~{3,}).*?(?:`{3,}|~{3,})", "", re.sub(r"<!--.*?-->", "", agents_text, flags=re.DOTALL), flags=re.DOTALL)
                active_no_inline = re.sub(r"`[^`\n]+`", "", active)
                if re.search(r"@\[[^\]]*\]\([^)]+\)", active_no_inline):
                    errors.append(ValidationError(master_agents, "RULE_INCLUDE_FORBIDDEN", "Consolidated 'rules/AGENTS.md' must not contain legacy '@[...](...)' includes"))

        for entry in sorted(rules_dir.rglob("*")):
            if entry.is_dir():
                errors.append(ValidationError(entry, "RULE_NESTED_SUBDIRECTORY", f"Nested subdirectory '{entry.relative_to(rules_dir)}' is prohibited under 1-level rules/ loader"))
            elif entry.is_file() and entry.parent != rules_dir and entry.suffix == ".md":
                errors.append(ValidationError(entry, "RULE_NESTED_SUBDIRECTORY", f"Nested rule file '{entry.relative_to(rules_dir)}' is ignored by 1-level rules/ loader"))

        rule_files = sorted(p for p in rules_dir.iterdir() if p.is_file() and p.suffix == ".md")
        for rule_file in rule_files:
            if rule_file.name in ("AGENTS.md", "GEMINI.md"):
                continue
            try:
                r_bytes = rule_file.read_bytes()
                r_text = r_bytes.decode("utf-8")
            except Exception as exc:
                errors.append(ValidationError(rule_file, "FILE_READ_ERROR", f"Could not read rule '{rule_file.name}': {exc}"))
                continue
            if not r_text.strip():
                errors.append(ValidationError(rule_file, "RULE_EMPTY", f"Rule file 'rules/{rule_file.name}' is empty"))
                continue
            try:
                fm = parse_frontmatter(r_text)
            except FrontmatterParseError as fpe:
                errors.append(ValidationError(rule_file, "RULE_MISSING_TRIGGER", f"Rule 'rules/{rule_file.name}' requires YAML frontmatter with 'trigger:': {fpe}"))
                continue

            trigger = fm.get("trigger")
            if not isinstance(trigger, str) or not trigger.strip():
                errors.append(ValidationError(rule_file, "RULE_MISSING_TRIGGER", f"Rule 'rules/{rule_file.name}' is missing required YAML 'trigger:' field"))
            elif trigger.strip() not in VALID_RULE_TRIGGERS:
                errors.append(ValidationError(rule_file, "RULE_INVALID_TRIGGER", f"Rule 'rules/{rule_file.name}' declares invalid trigger '{trigger}' (valid: {sorted(VALID_RULE_TRIGGERS)})"))
            elif trigger.strip() == "glob":
                globs_val = fm.get("globs") if fm.get("globs") is not None else fm.get("glob")
                if not isinstance(globs_val, str) or not globs_val.strip():
                    errors.append(ValidationError(rule_file, "RULE_MISSING_GLOBS", f"Glob rule 'rules/{rule_file.name}' must declare non-empty comma-separated 'globs:' string"))
            elif trigger.strip() == "model_decision":
                desc = fm.get("description")
                if not isinstance(desc, str) or not desc.strip():
                    errors.append(ValidationError(rule_file, "RULE_MISSING_DESCRIPTION", f"Model-decision rule 'rules/{rule_file.name}' must declare non-empty 'description:'"))

            if len(r_bytes) > MAX_COMPONENT_BODY_BYTES:
                errors.append(ValidationError(rule_file, "RULE_SIZE_LIMIT_EXCEEDED", f"Rule 'rules/{rule_file.name}' ({len(r_bytes)} bytes) exceeds {MAX_COMPONENT_BODY_BYTES} bytes"))
        return len(rule_files), errors

    def validate_rule_size_limit(self, rules_dir_or_root: Path) -> tuple[int, list[ValidationError]]:
        target = Path(rules_dir_or_root)
        composer_path = target if target.is_file() else (target / "rules" / "AGENTS.md" if (target / "rules" / "AGENTS.md").is_file() else target / "AGENTS.md")
        if not composer_path.is_file():
            return 0, [ValidationError(composer_path, "RULE_NOT_FOUND", "Missing Master Composer entrypoint 'rules/AGENTS.md'")]
        try:
            byte_len = len(composer_path.read_bytes())
        except Exception as exc:
            return 0, [ValidationError(composer_path, "FILE_READ_ERROR", f"Could not read rule file '{composer_path.name}': {exc}")]
        if byte_len > MAX_RULES_AGENTS_BYTES:
            return byte_len, [ValidationError(composer_path, "RULE_SIZE_LIMIT_EXCEEDED", f"rules/AGENTS.md footprint ({byte_len} bytes) exceeds limit of {MAX_RULES_AGENTS_BYTES} bytes")]
        return byte_len, []

    def validate_template_assets(self, templates_dir: Path) -> list[ValidationError]:
        errors: list[ValidationError] = []
        if not templates_dir.exists():
            return [ValidationError(templates_dir, "TEMPLATE_NOT_FOUND", "templates/ directory does not exist")]
        for asset in self.CORE_TEMPLATE_ASSETS:
            target = templates_dir / asset
            if not target.exists():
                errors.append(ValidationError(target, "TEMPLATE_NOT_FOUND", f"Required template asset '{asset}' not found in templates/"))
            else:
                try:
                    if not target.read_text(encoding="utf-8").strip():
                        errors.append(ValidationError(target, "TEMPLATE_EMPTY", f"Required template asset '{asset}' is empty"))
                except Exception as exc:
                    errors.append(ValidationError(target, "FILE_READ_ERROR", f"Could not read template asset '{asset}': {exc}"))
        return errors

    def validate_constraints_template(self, constraints_path: Path) -> list[ValidationError]:
        errors: list[ValidationError] = []
        try:
            content = constraints_path.read_text(encoding="utf-8")
        except Exception as exc:
            return [ValidationError(constraints_path, "FILE_READ_ERROR", f"Could not read {constraints_path.name}: {exc}")]
        if not content.strip():
            return [ValidationError(constraints_path, "TEMPLATE_EMPTY", f"Template '{constraints_path.name}' is empty")]

        if "## Floor Rules" not in content:
            errors.append(ValidationError(constraints_path, "CONSTRAINTS_MISSING_FLOOR_RULES", "Missing '## Floor Rules' section in CONSTRAINTS.md"))
        else:
            floor_content = content.split("## Floor Rules", 1)[1].split("## ", 1)[0]
            for token in ("@ts-ignore", "eslint-disable", "stub", "deleted"):
                if token.lower() not in floor_content.lower():
                    errors.append(ValidationError(constraints_path, "CONSTRAINTS_FLOOR_RULE_MISSING", f"Floor rules in CONSTRAINTS.md missing mandatory invariant regarding '{token}'"))

        if "## Numerical Thresholds" not in content:
            errors.append(ValidationError(constraints_path, "CONSTRAINTS_MISSING_THRESHOLDS", "Missing '## Numerical Thresholds' section in CONSTRAINTS.md"))
        else:
            thresh_content = content.split("## Numerical Thresholds", 1)[1].split("## ", 1)[0]
            if not re.search(r"\|\s*Dimension\s*\|\s*Target\s*(?:Value)?\s*\|\s*Verification Command\s*\|", thresh_content, re.IGNORECASE):
                errors.append(ValidationError(constraints_path, "CONSTRAINTS_MALFORMED_THRESHOLDS_TABLE", "Numerical Thresholds table missing required columns (Dimension, Target Value, Verification Command)"))

        if "## Expiring Exceptions" not in content:
            errors.append(ValidationError(constraints_path, "CONSTRAINTS_MISSING_EXCEPTIONS", "Missing '## Expiring Exceptions' section in CONSTRAINTS.md"))
        else:
            exc_content = content.split("## Expiring Exceptions", 1)[1].split("## ", 1)[0]
            if not re.search(r"\|\s*ID\s*\|\s*Dimension\s*\|\s*Rationale\s*\|\s*Expiration Date\s*\|", exc_content, re.IGNORECASE):
                errors.append(ValidationError(constraints_path, "CONSTRAINTS_MALFORMED_EXCEPTIONS_TABLE", "Expiring Exceptions table missing required columns (ID, Dimension, Rationale, Expiration Date)"))
        return errors

    def validate_templates(
        self,
        templates_dir: Path,
        check_core_assets: bool = False,
        root_dir: Path | None = None,
    ) -> tuple[int, list[ValidationError]]:
        errors: list[ValidationError] = []
        workspace_root = root_dir if root_dir is not None else templates_dir.parent
        skills_dir = workspace_root / "skills"
        if not templates_dir.exists() and not skills_dir.exists():
            return 0, errors

        if templates_dir.exists():
            for dep_name in self.DEPRECATED_TEMPLATE_SUBDIRS:
                dep_path = templates_dir / dep_name
                if not dep_path.exists():
                    continue
                local_resource_dir = skills_dir / dep_name / "resources"
                if dep_path.is_file():
                    errors.append(ValidationError(dep_path, "DEPRECATED_TEMPLATE_PATH", f"Deprecated template file 'templates/{dep_name}' must be pruned; relocate to skills/{dep_name}/resources/"))
                else:
                    dep_files = [p for p in dep_path.rglob("*") if p.is_file()]
                    if not dep_files:
                        errors.append(ValidationError(dep_path, "DEPRECATED_TEMPLATE_PATH", f"Deprecated template directory 'templates/{dep_name}' must be pruned; relocate assets to skills/{dep_name}/resources/"))
                    for f in dep_files:
                        rel_file = f.relative_to(dep_path)
                        local_f = local_resource_dir / rel_file
                        if local_f.exists():
                            errors.append(ValidationError(f, "DUPLICATE_TEMPLATE_ASSET", f"Duplicate template asset detected at deprecated root path '{f}'. Single source of truth must reside in '{local_f}'"))
                        else:
                            errors.append(ValidationError(f, "DEPRECATED_TEMPLATE_PATH", f"Template asset residing in deprecated root directory '{f}'; must be relocated to '{local_f}'"))

        if skills_dir.exists():
            for skill_file in sorted(skills_dir.rglob("*")):
                if not skill_file.is_file() or skill_file.name.startswith(".") or skill_file.suffix in (".pyc", ".png", ".ico", ".svg"):
                    continue
                try:
                    file_content = skill_file.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    continue
                for dep_name in self.DEPRECATED_TEMPLATE_SUBDIRS:
                    stale_patterns = (f"../../templates/{dep_name}", f"templates/{dep_name}/", f"templates/{dep_name}")
                    for line_idx, line in enumerate(file_content.splitlines(), start=1):
                        matched = next((p for p in stale_patterns if p in line), None)
                        if matched:
                            errors.append(ValidationError(skill_file, "DEAD_LINK_ERROR", f"Stale template path reference '{matched}' found in {skill_file.name}:{line_idx}; template has been relocated to skills/{dep_name}/resources/", line=line_idx))

        if check_core_assets and templates_dir.exists():
            errors.extend(self.validate_template_assets(templates_dir))

        template_dirs: list[Path] = []
        if templates_dir.is_dir():
            template_dirs.append(templates_dir)
        if skills_dir.is_dir():
            template_dirs.extend(sorted(d for d in skills_dir.glob("*/resources") if d.is_dir()))

        json_files = sorted({p for d in template_dirs for p in d.rglob("*.json")})
        html_files = sorted({p for d in template_dirs for p in d.rglob("*.html")})
        css_files = sorted({p for d in template_dirs for p in d.rglob("*.css")})
        md_files = sorted({p for d in template_dirs for p in d.rglob("*.md")})
        ts_files = sorted({p for d in template_dirs for p in list(d.rglob("*.ts")) + list(d.rglob("*.tsx"))})
        py_files = sorted({p for d in template_dirs for p in d.rglob("*.py")})

        for t_file in json_files:
            try:
                content = t_file.read_text(encoding="utf-8")
                if not content.strip():
                    errors.append(ValidationError(t_file, "TEMPLATE_EMPTY", f"Template asset '{t_file.name}' is empty"))
                    continue
                data = json.loads(content)
            except json.JSONDecodeError as exc:
                errors.append(ValidationError(t_file, "TEMPLATE_MALFORMED_JSON", f"Invalid JSON in {t_file.name}: {exc}"))
                continue
            except Exception as exc:
                errors.append(ValidationError(t_file, "FILE_READ_ERROR", f"Could not read {t_file.name}: {exc}"))
                continue
            if not isinstance(data, dict):
                errors.append(ValidationError(t_file, "TEMPLATE_MALFORMED_JSON", f"Root of {t_file.name} must be a JSON object"))
                continue
            if t_file.name == "matt-gate.json":
                errors.extend(self.validate_gate_config(t_file))
            elif t_file.parent.name == "hooks" or t_file.name.endswith("-hooks.json"):
                errors.extend(self.validate_hooks(t_file))

        core_asset_paths = {templates_dir / a for a in self.CORE_TEMPLATE_ASSETS} if (check_core_assets and templates_dir.exists()) else set()
        for f in html_files + css_files + [m for m in md_files if m.name != "CONSTRAINTS.md"]:
            if check_core_assets and f in core_asset_paths:
                continue
            try:
                if not f.read_text(encoding="utf-8").strip():
                    errors.append(ValidationError(f, "TEMPLATE_EMPTY", f"Template asset '{f.name}' is empty"))
            except Exception as exc:
                errors.append(ValidationError(f, "FILE_READ_ERROR", f"Could not read {f.name}: {exc}"))
        for md_file in md_files:
            if md_file.name == "CONSTRAINTS.md":
                errors.extend(self.validate_constraints_template(md_file))

        for ts_file in ts_files:
            errors.extend(self.validate_typescript_template(ts_file, check_contracts=check_core_assets))
        for py_file in py_files:
            errors.extend(self.validate_python_template(py_file))

        total_scanned = len(json_files) + len(html_files) + len(css_files) + len(ts_files) + len(md_files) + len(py_files)
        return total_scanned, errors

    def _check_ts_delimiters_and_syntax(self, content: str) -> str | None:
        stack: list[tuple[str, int]] = []
        pairs = {"}": "{", ")": "(", "]": "["}
        i, n, line = 0, len(content), 1

        def scan_template(start_line: int) -> str | None:
            nonlocal i, line
            while i < n:
                ch = content[i]
                if ch == "\n":
                    line += 1
                elif ch == "\\":
                    i += 2
                    continue
                elif ch == "$" and i + 1 < n and content[i + 1] == "{":
                    stack.append(("${", line))
                    i += 2
                    return None
                elif ch == "`":
                    i += 1
                    return None
                i += 1
            return f"Unclosed template literal '`' starting at line {start_line}"

        while i < n:
            c = content[i]
            if c == "\n":
                line += 1
                i += 1
            elif c == "/" and i + 1 < n and content[i + 1] == "/":
                nl = content.find("\n", i + 2)
                i = n if nl == -1 else nl
            elif c == "/" and i + 1 < n and content[i + 1] == "*":
                c_line = line
                end = content.find("*/", i + 2)
                if end == -1:
                    return f"Unclosed block comment '/*' starting at line {c_line}"
                line += content[i + 2 : end].count("\n")
                i = end + 2
            elif c in ("'", '"'):
                q_line = line
                i += 1
                while i < n and content[i] != "\n":
                    if content[i] == "\\":
                        i += 2
                        continue
                    if content[i] == c:
                        i += 1
                        break
                    i += 1
                else:
                    return f"Unclosed string literal starting at line {q_line}"
                if i > n or content[i - 1] != c:
                    return f"Unclosed string literal starting at line {q_line}"
            elif c == "`":
                i += 1
                if err := scan_template(line):
                    return err
            elif c in ("{", "(", "["):
                stack.append((c, line))
                i += 1
            elif c in ("}", ")", "]"):
                if not stack:
                    return f"Unexpected closing delimiter '{c}' at line {line}"
                top, top_line = stack.pop()
                if top == "${" and c == "}":
                    i += 1
                    if err := scan_template(line):
                        return err
                elif top != pairs[c]:
                    return f"Mismatched delimiter: expected closing for '{top}' (from line {top_line}), but found '{c}' at line {line}"
                else:
                    i += 1
            else:
                i += 1
        return f"Unclosed delimiter '{stack[-1][0]}' opened at line {stack[-1][1]}" if stack else None

    def validate_typescript_template(self, ts_file: Path, check_contracts: bool = True) -> list[ValidationError]:
        errors: list[ValidationError] = []
        try:
            content = ts_file.read_text(encoding="utf-8")
        except Exception as exc:
            return [ValidationError(ts_file, "FILE_READ_ERROR", f"Could not read {ts_file.name}: {exc}")]
        if not content.strip():
            return [ValidationError(ts_file, "TEMPLATE_EMPTY", f"Template asset '{ts_file.name}' is empty")]

        for line_idx, line in enumerate(content.splitlines(), start=1):
            if "as unknown as" in line:
                errors.append(ValidationError(ts_file, "TEMPLATE_BANNED_TYPESCRIPT_PATTERN", f"Banned TypeScript pattern 'as unknown as' found in {ts_file.name}:{line_idx}", line=line_idx))
            if "as any as" in line:
                errors.append(ValidationError(ts_file, "TEMPLATE_BANNED_TYPESCRIPT_PATTERN", f"Banned TypeScript pattern 'as any as' found in {ts_file.name}:{line_idx}", line=line_idx))
            if re.search(r"(:\s*any\b|as\s+any\b|<any>|any\[\]|Array<any>)", line):
                errors.append(ValidationError(ts_file, "TEMPLATE_BANNED_TYPESCRIPT_PATTERN", f"Banned TypeScript pattern 'any' found in {ts_file.name}:{line_idx}", line=line_idx))
            if "@ts-ignore" in line or "@ts-nocheck" in line:
                errors.append(ValidationError(ts_file, "TEMPLATE_BANNED_TYPESCRIPT_PATTERN", f"Banned TypeScript compiler suppression found in {ts_file.name}:{line_idx}", line=line_idx))

        syntax_error = self._check_ts_delimiters_and_syntax(content)
        if syntax_error:
            errors.append(ValidationError(ts_file, "TEMPLATE_MALFORMED_SYNTAX", f"TypeScript syntax error in {ts_file.name}: {syntax_error}"))

        if check_contracts:
            contracts = {
                "native-ts-transformer.ts": ("runNativeTransform", "NativeTransformOptions", "NativeTransformResult"),
                "ts-morph-transformer.ts": ("runTransform", "TransformOptions", "TransformResult"),
                "factory-template.ts": ("defineFactory", "createScenario", "sequence", "resetSequences", "Factory", "FactoryConfig"),
            }
            for sym in contracts.get(ts_file.name, ()):
                if sym not in content:
                    errors.append(ValidationError(ts_file, "TEMPLATE_MISSING_CONTRACT", f"TypeScript template missing required export contract '{sym}' in {ts_file.name}"))
        return errors

    def validate_python_template(self, py_file: Path) -> list[ValidationError]:
        errors: list[ValidationError] = []
        try:
            content = py_file.read_text(encoding="utf-8")
        except Exception as exc:
            return [ValidationError(py_file, "FILE_READ_ERROR", f"Could not read {py_file.name}: {exc}")]
        if not content.strip():
            return [ValidationError(py_file, "TEMPLATE_EMPTY", f"Template asset '{py_file.name}' is empty")]

        for line_idx, line in enumerate(content.splitlines(), start=1):
            if re.search(r"#\s*type:\s*ignore\s*(?:$|[^\[\w])", line):
                errors.append(ValidationError(py_file, "TEMPLATE_BARE_TYPE_IGNORE", f"Bare '# type: ignore' without bracketed code prohibited on line {line_idx} in {py_file.name}", line=line_idx))

        try:
            tree = ast.parse(content, filename=str(py_file))
        except SyntaxError as exc:
            line_suffix = f":{exc.lineno}" if exc.lineno is not None else ""
            errors.append(ValidationError(py_file, "TEMPLATE_PYTHON_SYNTAX_ERROR", f"Python syntax error in {py_file.name}{line_suffix}: {exc.msg}", line=exc.lineno))
            return errors

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and (not node.name.startswith("_") or node.name in ("__init__", "__call__")):
                for arg in node.args.args:
                    if arg.arg not in ("self", "cls") and arg.annotation and isinstance(arg.annotation, ast.Name) and arg.annotation.id == "Any":
                        errors.append(ValidationError(py_file, "TEMPLATE_PYTHON_UNCHECKED_ANY", f"Unchecked 'Any' annotation on public parameter '{arg.arg}' of function '{node.name}' in {py_file.name}:{arg.lineno}", line=arg.lineno))
                if node.returns and isinstance(node.returns, ast.Name) and node.returns.id == "Any":
                    errors.append(ValidationError(py_file, "TEMPLATE_PYTHON_UNCHECKED_ANY", f"Unchecked 'Any' return annotation on public function '{node.name}' in {py_file.name}:{node.returns.lineno}", line=node.returns.lineno))
        return errors

    def relocate_skill_templates(self, root_dir: Path) -> list[str]:
        templates_dir = root_dir / "templates"
        skills_dir = root_dir / "skills"
        relocated_files: list[str] = []
        if not templates_dir.exists():
            return relocated_files

        for dep_name in self.DEPRECATED_TEMPLATE_SUBDIRS:
            dep_path = templates_dir / dep_name
            if not dep_path.exists():
                continue
            target_res_dir = skills_dir / dep_name / "resources"
            target_res_dir.mkdir(parents=True, exist_ok=True)
            if dep_path.is_file():
                dest = target_res_dir / dep_path.name
                shutil.copy2(dep_path, dest)
                dep_path.unlink()
                relocated_files.append(str(dest.relative_to(root_dir)))
            elif dep_path.is_dir():
                for f in sorted(dep_path.rglob("*")):
                    if f.is_file():
                        dest = target_res_dir / f.relative_to(dep_path)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(f, dest)
                        relocated_files.append(str(dest.relative_to(root_dir)))
                shutil.rmtree(dep_path, ignore_errors=True)
        return relocated_files

    def validate_shell_network_safety(self, script_path: Path, content: str) -> list[ValidationError]:
        errors: list[ValidationError] = []
        cleaned_content = re.sub(r"\\\s*\n", " ", content)
        in_heredoc = False
        heredoc_delimiter = ""

        for line_idx, line in enumerate(cleaned_content.splitlines(), start=1):
            line_trimmed = line.strip()
            if in_heredoc:
                if line_trimmed == heredoc_delimiter:
                    in_heredoc = False
                    heredoc_delimiter = ""
                continue
            if line_trimmed.startswith("#"):
                continue
            heredoc_match = re.search(r"<<-?\s*['\"]?([A-Za-z0-9_]+)['\"]?", line)
            if heredoc_match:
                in_heredoc = True
                heredoc_delimiter = heredoc_match.group(1)
                continue
            if re.match(r"^\s*(echo|printf)\b", line_trimmed):
                continue

            curl_eff = re.sub(r'("[^"]*"|\'[^\']*\')', '""', re.sub(r"\b(command\s+-v|which|type)\s+curl\b", "", line))
            if re.search(r"\bcurl\b", curl_eff) and not (re.search(r"--connect-timeout\s+\d+", line) and re.search(r"(--max-time|-m)\s+\d+", line)):
                errors.append(ValidationError(script_path, "SCRIPT_UNBOUNDED_NETWORK_CALL", f"Shell script {script_path.name} line {line_idx} invokes 'curl' without both '--connect-timeout <seconds>' and '--max-time <seconds>' bounds", line=line_idx))

            wget_eff = re.sub(r'("[^"]*"|\'[^\']*\')', '""', re.sub(r"\b(command\s+-v|which|type)\s+wget\b", "", line))
            if re.search(r"\bwget\b", wget_eff) and not re.search(r"(--timeout|-T)\s+\d+", line):
                errors.append(ValidationError(script_path, "SCRIPT_UNBOUNDED_NETWORK_CALL", f"Shell script {script_path.name} line {line_idx} invokes 'wget' without explicit timeout bounds ('--timeout <seconds>' or '-T <seconds>')", line=line_idx))
        return errors

    def validate_shell_clean_comments(self, script_path: Path, content: str) -> list[ValidationError]:
        errors: list[ValidationError] = []
        for line_idx, line in enumerate(content.splitlines(), start=1):
            line_trimmed = line.strip()
            if not line_trimmed.startswith("#"):
                continue
            for pattern, pattern_name in self.BANNED_SHELL_COMMENT_PATTERNS:
                if pattern.search(line_trimmed):
                    errors.append(ValidationError(script_path, "SCRIPT_OBVIOUS_COMMENT", f"Shell script {script_path.name} line {line_idx} contains obvious syntax-repeating comment matching '{pattern_name}'. Adhere to Clean Comment Discipline (Fowler Smell #13).", line=line_idx))
                    break
        return errors

    def _validate_shell_file(
        self, script_path: Path, *, require_0755: bool, strict_bash: bool, check_bash_syntax: bool, label: str
    ) -> list[ValidationError]:
        errors: list[ValidationError] = []
        if not os.access(script_path, os.X_OK):
            errors.append(ValidationError(script_path, "SCRIPT_NOT_EXECUTABLE", f"{label} {script_path.name} is missing executable bit (+x)"))
        if require_0755 and (script_path.stat().st_mode & 0o777) != 0o755:
            errors.append(ValidationError(script_path, "SCRIPT_INVALID_PERMISSIONS", f"{label} {script_path.name} must have 0755 permissions, got {oct(script_path.stat().st_mode & 0o777)}"))
        try:
            content = script_path.read_text(encoding="utf-8")
            first_line = content.splitlines()[0].strip() if script_path.stat().st_size > 0 else ""
            if not first_line.startswith("#!"):
                errors.append(ValidationError(script_path, "SCRIPT_MISSING_SHEBANG", f"{label} {script_path.name} is missing shebang line"))
            elif strict_bash and first_line != "#!/usr/bin/env bash":
                errors.append(ValidationError(script_path, "SCRIPT_INVALID_SHEBANG", f"{label} {script_path.name} must declare shebang '#!/usr/bin/env bash', got '{first_line}'"))
            errors.extend(self.validate_shell_network_safety(script_path, content))
            errors.extend(self.validate_shell_clean_comments(script_path, content))
        except Exception as exc:
            errors.append(ValidationError(script_path, "FILE_READ_ERROR", f"Could not read {script_path.name}: {exc}"))
        if check_bash_syntax:
            try:
                res = subprocess.run(["bash", "-n", str(script_path)], capture_output=True, text=True)
                if res.returncode != 0:
                    errors.append(ValidationError(script_path, "SCRIPT_SYNTAX_ERROR", f"{label} {script_path.name} has syntax error: {res.stderr.strip()}"))
            except Exception as exc:
                errors.append(ValidationError(script_path, "SCRIPT_SYNTAX_ERROR", f"Could not verify syntax for {script_path.name}: {exc}"))
        return errors

    def validate_hook_scripts(self, hooks_dir: Path) -> tuple[int, list[ValidationError]]:
        if not hooks_dir.exists():
            return 0, []
        hook_files = sorted(hooks_dir.glob("*.sh"))
        errors = [e for h in hook_files for e in self._validate_shell_file(h, require_0755=True, strict_bash=True, check_bash_syntax=True, label="Hook script")]
        return len(hook_files), errors

    def validate_scripts(self, scripts_dir: Path, hooks_dir: Path | None = None) -> tuple[int, list[ValidationError]]:
        if not scripts_dir.exists():
            return 0, []
        errors: list[ValidationError] = []
        scanned = 0
        strict_bash = {"setup-worktree-env.sh", "codemod.sh"}

        for sh_path in sorted(scripts_dir.glob("*.sh")):
            scanned += 1
            is_strict = sh_path.name in strict_bash
            errors.extend(self._validate_shell_file(sh_path, require_0755=is_strict, strict_bash=is_strict, check_bash_syntax=False, label="Script" if is_strict else "Shell script"))

        agy_matt_cli = scripts_dir / "agy-matt"
        if agy_matt_cli.exists() or agy_matt_cli.is_symlink():
            scanned += 1
            if not os.access(agy_matt_cli, os.X_OK):
                errors.append(ValidationError(agy_matt_cli, "SCRIPT_NOT_EXECUTABLE", "Unified Plugin CLI scripts/agy-matt is missing executable bit (+x)"))
            try:
                cli_lines = agy_matt_cli.read_text(encoding="utf-8").splitlines()
                first_cli_line = cli_lines[0] if cli_lines else ""
                if not first_cli_line.startswith("#!"):
                    errors.append(ValidationError(agy_matt_cli, "SCRIPT_MISSING_SHEBANG", "Unified Plugin CLI scripts/agy-matt is missing shebang line"))
                elif "python" not in first_cli_line.lower():
                    errors.append(ValidationError(agy_matt_cli, "SCRIPT_INVALID_SHEBANG", f"Unified Plugin CLI scripts/agy-matt must declare a Python shebang, got '{first_cli_line.strip()}'"))
            except Exception as exc:
                errors.append(ValidationError(agy_matt_cli, "FILE_READ_ERROR", f"Could not read scripts/agy-matt: {exc}"))

        retired_py_ref_re = re.compile(
            r"(?:(?<![\w-])(?:resolve-ticket|claim-ticket|report-phase|implement-spawn|verify-spec|serve-report|verify-research)\.sh(?![\w-])"
            r"|scripts[/.]internal[/.](?:resolve_ticket|implement_spawn|execution_state|report_phase|search_provider|report_server|generate_icon|verify_spec)(?:\.py)?\b"
            r"|schemas/workflow-schema\.json\b)"
        )
        for py_dir, prefix in ((scripts_dir / "agy_matt", "agy_matt/"), (scripts_dir / "internal", "")):
            if py_dir.is_dir():
                for py_path in sorted(py_dir.glob("*.py")):
                    scanned += 1
                    try:
                        py_source = py_path.read_text(encoding="utf-8")
                        compile(py_source, str(py_path), "exec")
                        if py_path.name != "verify_integrity.py":
                            for line_no, line_text in enumerate(py_source.splitlines(), start=1):
                                m_ret = retired_py_ref_re.search(line_text)
                                if m_ret:
                                    errors.append(ValidationError(py_path, "RETIRED_ASSET_REFERENCE", f"Python script {prefix}{py_path.name} retains dangling reference to retired asset '{m_ret.group(0)}' ([ERR-CLI-05])", line=line_no))
                    except SyntaxError as syn_err:
                        errors.append(ValidationError(py_path, "SCRIPT_SYNTAX_ERROR", f"Python script {prefix}{py_path.name} has syntax error: {syn_err}", line=syn_err.lineno))
                    except Exception as exc:
                        errors.append(ValidationError(py_path, "FILE_READ_ERROR", f"Could not read {prefix}{py_path.name}: {exc}"))

        resolved_hooks_dir = hooks_dir if hooks_dir is not None else (scripts_dir.parent / "hooks" if scripts_dir.parent else None)
        if resolved_hooks_dir and resolved_hooks_dir.exists():
            h_scanned, h_errors = self.validate_hook_scripts(resolved_hooks_dir)
            scanned += h_scanned
            errors.extend(h_errors)
        return scanned, errors

    def validate_installer_asset_parity(self, root_dir: Path | str) -> tuple[int, list[ValidationError]]:
        errors: list[ValidationError] = []
        root = Path(root_dir)
        scanned = 0
        hardcoded_count_patterns = (
            re.compile(r"\b25\s+(?:[A-Za-z-]+\s+){0,4}skills\b", re.IGNORECASE),
            re.compile(r"\b7\s+(?:[A-Za-z-]+\s+){0,4}rules\b", re.IGNORECASE),
        )

        install_helper_path = root / "scripts" / "install.sh"
        install_helper_content = ""
        if install_helper_path.is_file():
            try:
                install_helper_content = install_helper_path.read_text(encoding="utf-8")
            except Exception:
                install_helper_content = ""

        for channel in self.INSTALLER_CHANNELS:
            scanned += 1
            script_path = root / channel
            if not script_path.exists():
                errors.append(ValidationError(script_path, "INSTALLER_NOT_FOUND", f"Installer distribution script '{channel}' not found"))
                continue
            try:
                content = script_path.read_text(encoding="utf-8")
            except Exception as exc:
                errors.append(ValidationError(script_path, "FILE_READ_ERROR", f"Could not read installer script '{channel}': {exc}"))
                continue

            sources_install_helper = (
                channel == "scripts/enable-in-project.sh"
                and bool(re.search(r"""(?m)^\s*(?:AGY_MATT_LIB_ONLY=1\s+)?(?:source|\.)\s+["']?\$\{?SCRIPT_DIR\}?/install\.sh["']?""", content))
                and bool(install_helper_content)
            )
            effective_content = f"{content}\n{install_helper_content}" if sources_install_helper else content

            match = re.search(r"RUNTIME_ASSETS=\s*\((.*?)\)", content, re.DOTALL)
            if not match and not sources_install_helper:
                errors.append(ValidationError(script_path, "INSTALLER_PARITY_VIOLATION", f"Installer distribution script '{channel}' does not declare RUNTIME_ASSETS array"))
            elif match:
                raw_assets_body = re.sub(r"#[^\n]*", "", match.group(1))
                declared = [item.strip("\"'") for item in raw_assets_body.split() if item.strip("\"'")]
                missing = [a for a in self.CANONICAL_RUNTIME_ASSETS if a not in declared]
                extraneous = [a for a in declared if a not in self.CANONICAL_RUNTIME_ASSETS]
                if missing:
                    errors.append(ValidationError(script_path, "INSTALLER_PARITY_VIOLATION", f"Installer distribution script '{channel}' has drifted from canonical 9-asset bundle: missing required runtime asset(s): {', '.join(sorted(missing))}"))
                if extraneous:
                    errors.append(ValidationError(script_path, "INSTALLER_PARITY_VIOLATION", f"Installer distribution script '{channel}' declares extraneous or retired asset(s): {', '.join(sorted(extraneous))}"))

            if not ("__pycache__" in effective_content and ("*.pyc" in effective_content or r"\.pyc" in effective_content)):
                errors.append(ValidationError(script_path, "INSTALLER_PARITY_VIOLATION", f"Installer distribution script '{channel}' is missing bytecode cache purging (__pycache__ or *.pyc)"))
            if not re.search(r"chmod\s+(?:-[a-zA-Z]+\s+)*\+x\s+.*scripts", effective_content):
                errors.append(ValidationError(script_path, "INSTALLER_PARITY_VIOLATION", f"Installer distribution script '{channel}' is missing executable permission (+x) enforcement on scripts/"))

            for line_no, line_text in enumerate(content.splitlines(), start=1):
                for count_pattern in hardcoded_count_patterns:
                    count_match = count_pattern.search(line_text)
                    if count_match:
                        errors.append(ValidationError(script_path, "INSTALLER_PARITY_VIOLATION", f"Installer distribution script '{channel}' contains hardcoded count banner {count_match.group(0)!r}; compute skill/rule counts dynamically ([ERR-PARITY-05])", line=line_no))
                        break

            if channel == "install.sh":
                errors.extend(self._check_forbidden_global_scope(script_path, "Installer 'install.sh'", content))
            if channel in ("install.sh", "scripts/install.sh"):
                link_line = self._find_matching_line(content, re.compile(r"\blink_global_cli\b"))
                if link_line is not None:
                    errors.append(ValidationError(script_path, "INSTALLER_PARITY_VIOLATION", f"Installer '{channel}' must not re-introduce 'link_global_cli' global CLI linking ([ERR-PARITY-04])", line=link_line))
                local_bin_line = self._find_matching_line(content, re.compile(r"\.local/bin/(?:agy-matt|\$\{?PLUGIN_NAME\}?)"))
                if local_bin_line is not None:
                    errors.append(ValidationError(script_path, "INSTALLER_PARITY_VIOLATION", f"Installer '{channel}' must not create '.local/bin/agy-matt' symlinks ([ERR-PARITY-04])", line=local_bin_line))
            if channel == "scripts/enable-in-project.sh":
                self_symlink_line = self._find_matching_line(content, re.compile(r"""\bln\s+(?:-[a-zA-Z]+\s+)*-(?:[a-zA-Z]*s[a-zA-Z]*|-symbolic)\b(?:\s+-[a-zA-Z]+)*(?:\s+--)?\s+["']?\.\./\.\.(?:/|["'\s]|$)"""))
                if self_symlink_line is not None:
                    errors.append(ValidationError(script_path, "INSTALLER_PARITY_VIOLATION", "Installer 'scripts/enable-in-project.sh' must not re-introduce self-hosting 'ln -sfn ../..' symlink creation ([ERR-PARITY-04])", line=self_symlink_line))

        uninstall_sh = root / "uninstall.sh"
        if uninstall_sh.is_file():
            try:
                errors.extend(self._check_forbidden_global_scope(uninstall_sh, "Uninstaller 'uninstall.sh'", uninstall_sh.read_text(encoding="utf-8")))
            except Exception as exc:
                errors.append(ValidationError(uninstall_sh, "FILE_READ_ERROR", f"Could not read uninstaller script 'uninstall.sh': {exc}"))

        updater_py = root / "scripts" / "agy_matt" / "updater.py"
        required_files = [
            (root / "scripts" / "agy-matt", "Unified Plugin CLI entrypoint 'scripts/agy-matt'", "([ERR-PARITY-03])", True),
            (root / "scripts" / "agy_matt" / "__init__.py", "Plugin-Private Runtime Namespace package 'scripts/agy_matt/__init__.py'", "([ERR-PARITY-03])", False),
            (updater_py, "self-update engine module 'scripts/agy_matt/updater.py'", "([ERR-PARITY-04])", False),
            (root / "scripts" / "agy_matt" / "cli.py", "Unified Plugin CLI module 'scripts/agy_matt/cli.py'", "([ERR-PARITY-04])", False),
        ]
        for fpath, desc, tag, need_exec in required_files:
            if not fpath.is_file():
                errors.append(ValidationError(fpath, "INSTALLER_PARITY_VIOLATION", f"Missing required {desc} {tag}"))
            elif need_exec and not os.access(fpath, os.X_OK):
                errors.append(ValidationError(fpath, "INSTALLER_PARITY_VIOLATION", f"{desc} is missing executable permissions (+x) {tag}"))

        if updater_py.is_file():
            try:
                updater_content = updater_py.read_text(encoding="utf-8")
                updater_match = re.search(r"CANONICAL_RUNTIME_ASSETS(?:\s*:\s*[^=]+)?\s*=\s*\((.*?)\)", updater_content, re.DOTALL)
                if updater_match:
                    raw_body = re.sub(r"#[^\n]*", "", updater_match.group(1))
                    declared_updater = [tok.strip("\"'") for tok in re.findall(r"""["']([^"']+)["']""", raw_body)]
                    u_missing = [a for a in self.CANONICAL_RUNTIME_ASSETS if a not in declared_updater]
                    u_extra = [a for a in declared_updater if a not in self.CANONICAL_RUNTIME_ASSETS]
                    if u_missing:
                        errors.append(ValidationError(updater_py, "INSTALLER_PARITY_VIOLATION", f"Updater 'scripts/agy_matt/updater.py' CANONICAL_RUNTIME_ASSETS has drifted from 9-asset bundle: missing {', '.join(sorted(u_missing))} ([ERR-PARITY-05])"))
                    if u_extra:
                        errors.append(ValidationError(updater_py, "INSTALLER_PARITY_VIOLATION", f"Updater 'scripts/agy_matt/updater.py' CANONICAL_RUNTIME_ASSETS retains retired/extraneous asset(s): {', '.join(sorted(u_extra))} ([ERR-PARITY-05])"))
                else:
                    errors.append(ValidationError(updater_py, "INSTALLER_PARITY_VIOLATION", "Updater 'scripts/agy_matt/updater.py' is missing CANONICAL_RUNTIME_ASSETS declaration ([ERR-PARITY-05])"))
            except Exception as exc:
                errors.append(ValidationError(updater_py, "FILE_READ_ERROR", f"Could not read 'scripts/agy_matt/updater.py': {exc}"))

        agy_matt_cli_py = root / "scripts" / "agy_matt" / "cli.py"
        if agy_matt_cli_py.is_file():
            try:
                cli_py_content = agy_matt_cli_py.read_text(encoding="utf-8")
                if not re.search(r"""(?m)^[ \t]*[^#\n]*\badd_parser\(\s*(?:\n[ \t]*)?(?:name\s*=\s*)?["']update["']""", cli_py_content):
                    errors.append(ValidationError(agy_matt_cli_py, "INSTALLER_PARITY_VIOLATION", "Unified Plugin CLI 'scripts/agy_matt/cli.py' is missing 'update' subcommand registration ([ERR-PARITY-04])"))
            except Exception as exc:
                errors.append(ValidationError(agy_matt_cli_py, "FILE_READ_ERROR", f"Could not read 'scripts/agy_matt/cli.py': {exc}"))
        return scanned, errors

    @staticmethod
    def _find_matching_line(content: str, pattern: re.Pattern[str]) -> int | None:
        for line_no, line_text in enumerate(content.splitlines(), start=1):
            if pattern.search(line_text):
                return line_no
        return None

    def _check_forbidden_global_scope(self, script_path: Path, script_label: str, content: str) -> list[ValidationError]:
        scope_line = self._find_matching_line(content, re.compile(r"""^\s*(?:(?:local|export)\s+)?SCOPE\s*=\s*["']?(?:\$\{?SCOPE:-)?global\}?["']?(?=\s|;|#|$)"""))
        if scope_line is None:
            return []
        return [ValidationError(script_path, "INSTALLER_PARITY_VIOLATION", f"{script_label} must not re-introduce default SCOPE=\"global\" ([ERR-PARITY-04])", line=scope_line)]

    def _scan_doc_hygiene_content(self, file_path: Path, rel_label: str, content: str) -> list[ValidationError]:
        errors: list[ValidationError] = []
        prohibited = (
            (re.compile(r"(?<![\w-])--global(?![\w-])"), "prohibited '--global' installation/usage reference"),
            (re.compile(r"git\s+-C\s+\S*\.gemini/config/plugins/agy-matt\S*\s+pull\b"), "prohibited global 'git -C ~/.gemini/config/plugins/agy-matt pull' instruction"),
            (re.compile(r"(?<![\w/])(?:(?:~|\$HOME|\$\{HOME\})/)?\.local/bin/agy-matt(?![\w-])"), "prohibited global CLI path '~/.local/bin/agy-matt'"),
            (re.compile(r"(?<![\w/])(?:(?:~|\$HOME|\$\{HOME\})/)?\.gemini/config/plugins/agy-matt(?![\w-])"), "prohibited global plugin path '~/.gemini/config/plugins/agy-matt'"),
        )
        for line_no, line_text in enumerate(content.splitlines(), start=1):
            for pattern, desc in prohibited:
                if pattern.search(line_text):
                    errors.append(ValidationError(file_path, "DOC_HYGIENE_VIOLATION", f"Workspace-scoped documentation violation in '{rel_label}': {desc} ([ERR-DOC-HYG-01])", line=line_no))
        return errors

    def _scan_doc_hygiene_file(self, file_path: Path, rel_label: str) -> list[ValidationError]:
        try:
            content = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            return [ValidationError(file_path, "FILE_READ_ERROR", f"Could not read '{rel_label}': {exc}")]
        return self._scan_doc_hygiene_content(file_path, rel_label, content)

    def validate_workspace_docs_hygiene(self, root_dir: Path | str = REPO_ROOT) -> tuple[int, list[ValidationError]]:
        root = Path(root_dir)
        errors: list[ValidationError] = []
        scanned = 0
        root_agents_max_bytes = 4096

        agents_md = root / "AGENTS.md"
        if agents_md.is_file():
            scanned += 1
            try:
                raw_bytes = agents_md.read_bytes()
                if len(raw_bytes) > root_agents_max_bytes:
                    errors.append(ValidationError(agents_md, "DOC_HYGIENE_VIOLATION", f"Root 'AGENTS.md' exceeds Authoring-Only Root Manifesto ceiling of {root_agents_max_bytes} bytes (actual: {len(raw_bytes)} bytes) ([ERR-DOC-HYG-01])"))
                errors.extend(self._scan_doc_hygiene_content(agents_md, "AGENTS.md", raw_bytes.decode("utf-8")))
            except (OSError, UnicodeDecodeError) as exc:
                errors.append(ValidationError(agents_md, "FILE_READ_ERROR", f"Could not read 'AGENTS.md': {exc}"))

        readme_md = root / "README.md"
        if readme_md.is_file():
            scanned += 1
            errors.extend(self._scan_doc_hygiene_file(readme_md, "README.md"))

        skills_dir = root / "skills"
        if skills_dir.is_dir():
            for md_file in sorted(skills_dir.rglob("*.md")):
                rel_to_skills = md_file.relative_to(skills_dir)
                if rel_to_skills.parts and rel_to_skills.parts[0] == "retro":
                    continue
                scanned += 1
                errors.extend(self._scan_doc_hygiene_file(md_file, f"skills/{rel_to_skills.as_posix()}"))
        return scanned, errors

    def load_task_graph_template(self, template_path: Path | str | None = None, *, root_dir: Path | str | None = None) -> tuple[str, str | None]:
        base_root = Path(root_dir) if root_dir else REPO_ROOT
        if template_path is None:
            target = base_root / "skills" / "to-tickets" / "resources" / "task-graph-template.md"
            display_str = "skills/to-tickets/resources/task-graph-template.md"
        else:
            target = Path(template_path) if Path(template_path).is_absolute() else base_root / template_path
            try:
                display_str = target.relative_to(base_root).as_posix()
            except ValueError:
                display_str = target.as_posix()
        if not target.is_file():
            return DEFAULT_TASK_GRAPH_TEMPLATE, f"[ERR-TMPL-NOT-FOUND] Canonical task graph template missing at {display_str}"
        try:
            return target.read_text(encoding="utf-8"), None
        except Exception as exc:
            return DEFAULT_TASK_GRAPH_TEMPLATE, f"[ERR-TMPL-NOT-FOUND] Canonical task graph template missing at {display_str}: {exc}"

    def validate_task_graph_template_contract(self, template_or_content: Path | str | None = None, *, root_dir: Path | str | None = None) -> tuple[bool, list[str]]:
        errors: list[str] = []
        base_root = Path(root_dir) if root_dir else REPO_ROOT
        if template_or_content is None or isinstance(template_or_content, Path):
            content, diag = self.load_task_graph_template(template_or_content, root_dir=base_root)
            if diag:
                return False, [diag]
        else:
            s = str(template_or_content)
            if "\n" not in s and len(s) < 1024 and ((base_root / s).is_file() or Path(s).is_file() or s.endswith((".md", ".markdown"))):
                content, diag = self.load_task_graph_template(s, root_dir=base_root)
                if diag:
                    return False, [diag]
            else:
                content = s

        if not content or not content.strip():
            return False, ["[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract (template content is empty)"]

        code_blocks = re.findall(r"(?:`{3,}|~{3,})[a-zA-Z0-9_-]*\s*\n(.*?)[\s\n]*(?:`{3,}|~{3,})", content, re.DOTALL)
        if any("/implement" in b for b in code_blocks) or re.search(r"^#+\s*(?:Layer\s+3|(?:Ready-to-Run\s+)?Starter\s+Prompt)", content, re.MULTILINE | re.IGNORECASE):
            errors.append("[ERR-TMPL-PROMPT-FENCE] task-graph-template.md must remain purely visual and contain zero raw starter prompt code blocks")
        if re.search(r"^#{1,6}\s*Stage\s+IV\b", content, re.MULTILINE | re.IGNORECASE) or re.search(r"^\|\s*(?:\*\*)?8(?:\*\*)?\s*\|\s*(?:Retro\w*|[^\n]*/retro\b)", content, re.MULTILINE | re.IGNORECASE):
            errors.append("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Three-Stage Cockpit schema contract (prohibited Stage IV / Phase 8 Retrospective section present)")

        is_modular = all(re.search(rf"^##\s*Stage\s+{s}\s*:", content, re.MULTILINE | re.IGNORECASE) for s in ("I", "II", "III"))
        has_l1_table = bool(re.search(r"\|\s*#\s*\|\s*Phase\s*\|\s*Status\s*\|\s*Command\s*\|\s*Deliverable\s*\|", content, re.IGNORECASE))
        mermaid_match = re.search(r"(?:`{3,}|~{3,})mermaid\s*\n(.*?)(?:`{3,}|~~~)", content, re.DOTALL | re.IGNORECASE)

        if not is_modular:
            if not has_l1_table:
                errors.append("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract (missing Layer 1 Lifecycle table)")
            if not mermaid_match:
                errors.append("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract (missing or unclosed Layer 2 interactive Mermaid DAG block)")
            else:
                mb = mermaid_match.group(1)
                if not re.search(r"^\s*graph\s+TD\b", mb, re.MULTILINE | re.IGNORECASE) or any(sg not in mb for sg in ("subgraph S_RESOLVED", "subgraph S_IN_PROGRESS", "subgraph S_FRONTIER", "subgraph S_BLOCKED")):
                    errors.append("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract (missing Layer 2 Clustered Subgraphs in Mermaid graph TD)")
                elif len(re.findall(r"\bsubgraph\b", mb)) > len(re.findall(r"\bend\b", mb)):
                    errors.append("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract (unclosed subgraphs in Mermaid graph TD)")
        else:
            if not re.search(r">\s*\*\*Mission\*\*:", content, re.IGNORECASE):
                errors.append("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Modular Cockpit schema contract (missing Mission block)")
            if not has_l1_table:
                errors.append("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract (missing Lifecycle phase table)")
            for req_phase in ("1", "2", "3", "5", "6", "7"):
                if not re.search(rf"^\|\s*{req_phase}\s*\|", content, re.MULTILINE):
                    errors.append(f"[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Three-Stage Cockpit schema contract (missing Phase {req_phase} row)")
            if mermaid_match and not re.search(r"^\s*graph\s+TD\b", mermaid_match.group(1), re.MULTILINE | re.IGNORECASE):
                errors.append("[ERR-TMPL-CORRUPT] task-graph-template.md Mermaid block missing graph TD")

        if not re.search(r"\|\s*Ticket\s*\|\s*Title\s*\|\s*Blockers\s*\|\s*Status\s*\|\s*Verified Commit\s*\|", content, re.IGNORECASE):
            errors.append("[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract (missing 5-column status progress table)")

        section = ""
        for line in content.splitlines():
            ls = line.strip()
            if "Main Flow Lifecycle" in ls or "Stage I:" in ls or "Stage III:" in ls:
                section = "lifecycle"
            elif "Status Progress Table" in ls:
                section = "status"
            elif ls.startswith("#") or "Dependency DAG" in ls or "Active Frontier" in ls:
                section = ""
            elif section and "|" in ls and (not ls.startswith("|") or not ls.endswith("|") or ls.replace(r"\|", "").count("|") != 6):
                errors.append(f"[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract (mangled Markdown table pipes in {'Lifecycle table' if section == 'lifecycle' else 'status progress table'})")
                section = ""
        return len(errors) == 0, errors

    def check_skill_collisions(self, skills_dir: Path, warn_threshold: float = 0.50, error_threshold: float = 0.75) -> tuple[int, list[ValidationError]]:
        if verify_routing is None:
            return 0, [ValidationError(skills_dir, "ROUTING_UNAVAILABLE", "Routing evaluation engine 'verify_routing' is not available")]
        if not skills_dir.exists():
            return 0, [ValidationError(skills_dir, "SKILLS_DIR_NOT_FOUND", f"Skills directory not found: {skills_dir}")]
        if not skills_dir.is_dir():
            return 0, [ValidationError(skills_dir, "SKILLS_DIR_NOT_A_DIRECTORY", f"Skills path is not a directory: {skills_dir}")]
        if not (0.0 <= warn_threshold <= error_threshold <= 1.0):
            return 0, [ValidationError(skills_dir, "INVALID_THRESHOLD", f"Invalid collision thresholds: warn_threshold ({warn_threshold}) must be <= error_threshold ({error_threshold}) within [0.0, 1.0]")]
        try:
            skills = verify_routing.load_skills(skills_dir)
        except Exception as exc:
            return 0, [ValidationError(skills_dir, "SKILL_LOAD_ERROR", f"Failed to load skills for collision check: {exc}")]

        total_pairs = len(skills) * (len(skills) - 1) // 2
        if total_pairs == 0:
            return 0, []
        collisions = verify_routing.CollisionMatrix(skills, warn_threshold=warn_threshold, error_threshold=error_threshold).compute_collisions()
        errors = [
            ValidationError(
                file_path=skills_dir / c.skill_a / "SKILL.md",
                category="SKILL_COLLISION_ERROR" if c.severity == "ERROR" else "SKILL_COLLISION_WARNING",
                message=f"Collision detected between '{c.skill_a}' and '{c.skill_b}' (similarity {c.similarity:.4f} >= {(error_threshold if c.severity == 'ERROR' else warn_threshold):.2f})",
            )
            for c in collisions
        ]
        return total_pairs, errors


def slugify_heading(text: str) -> str:
    cleaned = re.sub(r"`([^`]+)`", r"\1", text)
    cleaned = re.sub(r"[*_~]", "", cleaned)
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = re.sub(r"[^\w\s-]", "", cleaned.lower().strip(), flags=re.UNICODE)
    return re.sub(r"[\s_]+", "-", cleaned).strip("-")


def validate_task_graph_template_contract(
    template_or_content: Path | str | None = None,
    *,
    root_dir: Path | str | None = None,
    validator: ManifestValidator | None = None,
) -> tuple[bool, list[str]]:
    return (validator or ManifestValidator()).validate_task_graph_template_contract(template_or_content, root_dir=root_dir)


def load_task_graph_template(
    template_path: Path | str | None = None,
    *,
    root_dir: Path | str | None = None,
    validator: ManifestValidator | None = None,
) -> tuple[str, str | None]:
    return (validator or ManifestValidator()).load_task_graph_template(template_path=template_path, root_dir=root_dir)


def _matches_path_prefix(raw_path: str, prefix: str) -> bool:
    return raw_path == prefix or raw_path.startswith(prefix + "/")


class LinkIntegrityValidator:
    """Validates offline internal Markdown links and anchors across the plugin."""

    def __init__(self) -> None:
        self._anchor_cache: dict[Path, set[str]] = {}

    def extract_file_anchors(self, file_path: Path) -> set[str]:
        if file_path in self._anchor_cache:
            return self._anchor_cache[file_path]
        anchors: set[str] = set()
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            self._anchor_cache[file_path] = anchors
            return anchors

        in_fence = False
        slug_counts: dict[str, int] = {}
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            m = re.match(r"^#{1,6}\s+(.*)", stripped)
            if m:
                raw_title = m.group(1).strip()
                custom_id = re.search(r"\{#([^}]+)\}\s*$", raw_title)
                if custom_id:
                    anchors.add(custom_id.group(1))
                    raw_title = raw_title[: custom_id.start()].strip()
                base_slug = slugify_heading(raw_title)
                if base_slug:
                    count = slug_counts.get(base_slug, 0)
                    slug_counts[base_slug] = count + 1
                    anchors.add(base_slug if count == 0 else f"{base_slug}-{count}")
                    anchors.add(re.sub(r"-+", "-", base_slug))
            for a_match in re.finditer(r"""(?:id|name)=["']([^"']+)["']""", line):
                anchors.add(a_match.group(1))

        self._anchor_cache[file_path] = anchors
        return anchors

    def is_inside_code_span(self, start: int, end: int, line: str) -> bool:
        return any(span.start() <= start and end <= span.end() for span in re.finditer(r"(`+)(.+?)\1", line))

    def _resolve_link_target(self, file_path: Path, resolved_root: Path, url_part: str) -> tuple[Path, bool, bool]:
        resolved_root_str = resolved_root.as_posix().rstrip("/")
        canonical_prefix_str = CANONICAL_REPO_PREFIX.rstrip("/")
        if url_part.startswith("file://"):
            raw_path = unquote(url_part[7:])
            for prefix in (resolved_root_str, "<root_dir>", canonical_prefix_str):
                if _matches_path_prefix(raw_path, prefix):
                    return (resolved_root / raw_path[len(prefix) :].lstrip("/")).resolve(), True, False
            is_sib = (raw_path.startswith(resolved_root_str) and not _matches_path_prefix(raw_path, resolved_root_str)) or (
                raw_path.startswith(canonical_prefix_str) and not _matches_path_prefix(raw_path, canonical_prefix_str)
            )
            p = Path(raw_path)
            if not p.is_absolute():
                return (resolved_root / raw_path).resolve(), True, is_sib
            return p.resolve(), False, is_sib
        if url_part == "":
            return file_path.resolve(), True, False
        return (file_path.parent / unquote(url_part)).resolve(), True, False

    def validate_file(self, file_path: Path, root_dir: Path) -> tuple[int, list[ValidationError]]:
        errors: list[ValidationError] = []
        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception as exc:
            return 0, [ValidationError(file_path=file_path, category="FILE_READ_ERROR", message=f"Could not read markdown file: {exc}", line=0)]

        in_fence = False
        link_count = 0
        resolved_root = root_dir.resolve()
        for line_no, line in enumerate(content.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith(("```", "~~~")):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for m in LINK_PATTERN.finditer(line):
                if self.is_inside_code_span(m.start(), m.end(), line):
                    continue
                raw_target = m.group(2).strip("<>") if (m.group(2).startswith("<") and m.group(2).endswith(">")) else m.group(2)
                if raw_target.startswith(SKIPPED_SCHEMES):
                    continue
                link_count += 1
                url_part, fragment = raw_target.split("#", 1) if "#" in raw_target else (raw_target, "")
                target_path, is_ws, is_sib = self._resolve_link_target(file_path, resolved_root, url_part)
                try:
                    rel_to_root = target_path.relative_to(resolved_root)
                    is_confined = True
                except ValueError:
                    rel_to_root, is_confined = Path(), False

                if is_sib or (is_ws and not is_confined) or (not is_confined and any(p in EPHEMERAL_GITIGNORED_DIRS for p in target_path.parts)):
                    errors.append(ValidationError(file_path, "BROKEN_INTERNAL_LINK", f"Target file does not exist: '{raw_target}' (resolved to '{target_path}')", line=line_no))
                    continue

                if not target_path.exists():
                    if is_confined and rel_to_root.parts and rel_to_root.parts[0] in EPHEMERAL_GITIGNORED_DIRS:
                        continue
                    if (file_path.name.endswith("-template.md") or "templates" in file_path.parts or "resources" in file_path.parts) and (
                        url_part.startswith(("./issues/", "issues/", ".scratch/", "./.scratch/")) or "<slug>" in url_part or "<feature-slug>" in url_part
                    ):
                        continue
                    errors.append(ValidationError(file_path, "BROKEN_INTERNAL_LINK", f"Target file does not exist: '{raw_target}' (resolved to '{target_path}')", line=line_no))
                    continue

                if fragment:
                    line_match = re.match(r"^L(\d+)(?:-L?(\d+))?$", fragment)
                    if line_match:
                        try:
                            total_lines = len(target_path.read_text(encoding="utf-8", errors="replace").splitlines())
                        except Exception:
                            total_lines = 0
                        if int(line_match.group(1)) > total_lines:
                            errors.append(ValidationError(file_path, "BROKEN_LINE_ANCHOR", f"Line anchor #{fragment} out of range (target {target_path.name} has {total_lines} lines)", line=line_no))
                    else:
                        anchors = self.extract_file_anchors(target_path)
                        frag_unq = unquote(fragment)
                        frag_slug = slugify_heading(frag_unq)
                        if not any(c in anchors for c in (fragment, frag_unq, frag_slug, re.sub(r"-+", "-", frag_slug), fragment.lower())):
                            errors.append(ValidationError(file_path, "BROKEN_ANCHOR", f"Anchor #{fragment} not found in target file: '{target_path.name}'", line=line_no))
        return link_count, errors

    def discover_markdown_files(self, root_dir: Path) -> list[Path]:
        files = {p.resolve() for p in root_dir.glob("*.md") if p.is_file()}
        for subdir in ("skills", "agents", "rules", "docs", "templates", "tests"):
            target_dir = root_dir / subdir
            if target_dir.exists():
                files.update(p.resolve() for p in target_dir.rglob("*.md") if p.is_file())
        return sorted(files)

    def validate_all(self, root_dir: Path) -> tuple[int, int, list[ValidationError]]:
        all_errors: list[ValidationError] = []
        files = self.discover_markdown_files(root_dir)
        total_links = 0
        for f in files:
            link_cnt, errs = self.validate_file(f, root_dir)
            total_links += link_cnt
            all_errors.extend(errs)
        return len(files), total_links, all_errors


class DiagnosticReporter:
    """Formats and prints colored, structured integrity reports."""

    def __init__(self, no_color: bool = False):
        self.no_color = no_color or not sys.stdout.isatty()
        self.GREEN = "" if self.no_color else "\033[92m"
        self.RED = "" if self.no_color else "\033[91m"
        self.CYAN = "" if self.no_color else "\033[96m"
        self.BOLD = "" if self.no_color else "\033[1m"
        self.RESET = "" if self.no_color else "\033[0m"

    def banner(self) -> None:
        print(f"{self.BOLD}{self.CYAN}=== Antigravity Plugin Integrity Validator ==={self.RESET}")

    def report_success(self, category: str, count: int) -> None:
        print(f"{self.GREEN}✓{self.RESET} Verified {count} {category} (100% conformant)")

    def report_errors(self, errors: list[ValidationError], repo_root: Path) -> None:
        print(f"\n{self.BOLD}{self.RED}Integrity Violations Detected ({len(errors)}):{self.RESET}")
        for err in errors:
            print(f"  {self.RED}✗{self.RESET} {err.format(repo_root)}")

    def report_summary(
        self,
        skill_count: int,
        agent_count: int,
        errors: list[ValidationError],
        manifest_count: int = 0,
        hooks_count: int = 0,
        doc_count: int = 0,
        link_count: int = 0,
        rules_count: int = 0,
    ) -> None:
        extra = []
        if manifest_count:
            extra.append(f"{manifest_count} manifest")
        if hooks_count:
            extra.append(f"{hooks_count} hooks")
        if rules_count:
            extra.append(f"{rules_count} rules")
        if doc_count:
            extra.append(f"{doc_count} docs ({link_count} links)")
        extra_str = f", {', '.join(extra)}" if extra else ""
        print(f"\n{self.BOLD}Summary:{self.RESET} {skill_count} skills, {agent_count} agents{extra_str} scanned.")
        if not errors:
            print(f"{self.BOLD}{self.GREEN}Status: CLEAN — All integrity invariants passed.{self.RESET}\n")
        else:
            print(f"{self.BOLD}{self.RED}Status: FAILED — {len(errors)} violation(s) found.{self.RESET}\n")


def run_integrity_check(
    root_dir: Path,
    verbose: bool = False,
    no_color: bool = False,
    check_collisions: bool = False,
) -> int:
    reporter = DiagnosticReporter(no_color=no_color)
    reporter.banner()
    all_errors: list[ValidationError] = []

    def record(label: str, count: int, errs: list[ValidationError]) -> None:
        all_errors.extend(errs)
        if verbose or not errs:
            reporter.report_success(label, count)

    skill_count, agent_count, fm_errors = FrontmatterValidator().validate_all(root_dir)
    all_errors.extend(fm_errors)
    if verbose or not fm_errors:
        reporter.report_success("skills frontmatter, body caps & naming invariants", skill_count)
        reporter.report_success("agents frontmatter, body caps & naming invariants", agent_count)

    mv = ManifestValidator()
    manifest_path, skills_dir, hooks_path = root_dir / "plugin.json", root_dir / "skills", root_dir / "hooks.json"
    manifest_scanned = 1 if manifest_path.exists() else 0
    if manifest_scanned:
        record("plugin.json schema & asset references", 1, mv.validate_manifest(manifest_path, skills_dir))
    else:
        all_errors.append(ValidationError(manifest_path, "MANIFEST_NOT_FOUND", "Missing required manifest 'plugin.json' at workspace root"))

    hooks_scanned = 1 if hooks_path.exists() else 0
    if hooks_scanned:
        record("hooks.json schema & lifecycle declarations", 1, mv.validate_hooks(hooks_path))

    if (root_dir / "templates").exists():
        t_cnt, t_errs = mv.validate_templates(root_dir / "templates", check_core_assets=True, root_dir=root_dir)
        record("templates declarative configurations & syntax", t_cnt, t_errs)

    tt_dir = skills_dir / "to-tickets" / "resources"
    if tt_dir.is_dir():
        tt_cnt, tt_errs = mv.validate_ticket_templates(tt_dir)
        record("ticket templates execution contract metadata", tt_cnt, tt_errs)
        if (tt_dir / "task-graph-template.md").is_file():
            tmpl_ok, tmpl_errs = mv.validate_task_graph_template_contract(root_dir=root_dir)
            record("task graph cockpit template contract", 1, [] if tmpl_ok else [ValidationError(tt_dir / "task-graph-template.md", "TASK_GRAPH_TEMPLATE_CONTRACT_VIOLATION", e) for e in tmpl_errs])

    if (root_dir / ".agents" / "matt-gate.json").exists():
        record(".agents/matt-gate.json project declarative override", 1, mv.validate_gate_config(root_dir / ".agents" / "matt-gate.json"))

    rules_scanned = 0
    if (root_dir / "rules").exists():
        rules_scanned, r_errs = mv.validate_rules(root_dir / "rules")
        record("native 1-level rules architecture & frontmatter", rules_scanned, r_errs)

    if (root_dir / "install.sh").exists() or (root_dir / "scripts" / "install.sh").exists() or (root_dir / "scripts" / "agy-matt").exists():
        p_cnt, p_errs = mv.validate_installer_asset_parity(root_dir)
        record("installer parity & runtime asset declarations", p_cnt, p_errs)

    hyg_cnt, hyg_errs = mv.validate_workspace_docs_hygiene(root_dir)
    record("workspace-scoped docs hygiene & root AGENTS.md ceiling", hyg_cnt, hyg_errs)

    if check_collisions:
        c_cnt, c_errs = mv.check_skill_collisions(skills_dir)
        record("skill descriptions pairwise collision checks", c_cnt, c_errs)

    s_cnt, s_errs = mv.validate_scripts(root_dir / "scripts", hooks_dir=root_dir / "hooks")
    record("scripts permissions, shebangs and syntax", s_cnt, s_errs)

    doc_count, link_count, link_errors = LinkIntegrityValidator().validate_all(root_dir)
    record(f"internal markdown links & anchors across {doc_count} documents", link_count, link_errors)

    if all_errors:
        deduped: list[ValidationError] = []
        seen: set[tuple[Path, str, str]] = set()
        for err in all_errors:
            k = (err.file_path, err.category, err.message)
            if k not in seen:
                seen.add(k)
                deduped.append(err)
        all_errors = deduped
        reporter.report_errors(all_errors, root_dir)

    reporter.report_summary(skill_count, agent_count, all_errors, manifest_scanned, hooks_scanned, doc_count, link_count, rules_scanned)
    return 0 if not all_errors else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Antigravity Plugin Mechanical Integrity Validator")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Root directory of the plugin workspace")
    parser.add_argument("--verbose", "-v", action="store_true", help="Display verbose validation logging")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI color output")
    parser.add_argument("--check-collisions", action="store_true", help="Execute pairwise skill collision gate check")
    parser.add_argument("--validate-template", action="store_true", help="Validate canonical task graph template contract schema integrity")
    parser.add_argument("--relocate-templates", action="store_true", help="Relocate domain-specific template assets to local skill resource directories idempotently")

    args = parser.parse_args(argv)
    root_dir = args.root.resolve()

    if args.relocate_templates:
        relocated = ManifestValidator().relocate_skill_templates(root_dir=root_dir)
        print(f"✅ [SELF-CONT-01] Relocated {len(relocated)} template asset(s) to local skill resources.")
        return 0

    if args.validate_template:
        is_ok, tmpl_errors = ManifestValidator().validate_task_graph_template_contract(root_dir=root_dir)
        if is_ok:
            print("✅ [TMPL-01] Canonical task graph template adheres to Dual-Layer Cockpit contract.")
            return 0
        for err in tmpl_errors:
            print(f"❌ {err}", file=sys.stderr)
        return 1

    return run_integrity_check(root_dir, verbose=args.verbose, no_color=args.no_color, check_collisions=args.check_collisions)


if __name__ == "__main__":
    sys.exit(main())
