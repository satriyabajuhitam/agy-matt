#!/usr/bin/env python3
"""
scripts/internal/verify_integrity.py
Core zero-dependency verification engine for Antigravity Plugins.
Validates YAML frontmatter, strict naming invariants, schema conformance,
and internal integrity using Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class FrontmatterParseError(Exception):
    """Raised when YAML frontmatter is missing, unclosed, or invalid."""


@dataclass
class ValidationError:
    """Represents a single validation violation."""
    file_path: Path
    category: str
    message: str
    line: int | None = None

    def format(self, repo_root: Path | None = None) -> str:
        display_path = self.file_path
        if repo_root:
            try:
                display_path = self.file_path.relative_to(repo_root)
            except ValueError:
                pass
        line_str = f":{self.line}" if self.line is not None else ""
        return f"[{self.category}] {display_path}{line_str} -> {self.message}"


def parse_frontmatter(content: str) -> dict[str, Any]:
    """
    Extracts and parses YAML frontmatter delimited by initial `---` lines.
    Zero-dependency stdlib parser supporting:
      - key: scalar (unquoted, single/double quoted, boolean, integer)
      - key: >- or key: | (folded / multiline text blocks)
      - key: list items (  - item)
    """
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        raise FrontmatterParseError("Missing opening '---' delimiter at start of file.")

    closing_idx = -1
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            closing_idx = idx
            break

    if closing_idx == -1:
        raise FrontmatterParseError("Unclosed frontmatter: missing closing '---' delimiter.")

    yaml_lines = lines[1:closing_idx]
    data: dict[str, Any] = {}

    current_key: str | None = None
    multiline_mode: str | None = None  # ">-", "|", ">"
    multiline_buffer: list[str] = []
    current_list: list[str] | None = None

    def flush_multiline():
        nonlocal current_key, multiline_mode, multiline_buffer
        if current_key and multiline_mode:
            if multiline_mode in (">-", ">"):
                # Folded block: join words with spaces, preserve paragraphs if any
                combined = " ".join(line.strip() for line in multiline_buffer if line.strip())
                data[current_key] = combined
            elif multiline_mode in ("|", "|-"):
                data[current_key] = "\n".join(multiline_buffer).rstrip()
            multiline_mode = None
            multiline_buffer = []

    def flush_list():
        nonlocal current_key, current_list
        if current_key and current_list is not None:
            data[current_key] = current_list
            current_list = None

    for raw_line in yaml_lines:
        line = raw_line.rstrip()
        stripped = line.strip()

        # In multiline string mode, indented lines belong to the current key
        if multiline_mode:
            if line.startswith("  ") or (not stripped and multiline_buffer):
                # Continuation of multiline string
                multiline_buffer.append(line.lstrip() if multiline_mode.startswith(">") else line[2:])
                continue
            else:
                flush_multiline()

        # In list mode, indented list items belong to the current key
        if current_list is not None:
            if stripped.startswith("- "):
                item = stripped[2:].strip().strip("\"'")
                current_list.append(item)
                continue
            elif not stripped:
                continue
            else:
                flush_list()

        # Ignore empty lines or comment-only lines outside multiline mode
        if not stripped or stripped.startswith("#"):
            continue

        # Look for top-level key: value
        if ":" in line:
            parts = line.split(":", 1)
            key = parts[0].strip()
            val = parts[1].strip()

            if val in (">-", ">", "|", "|-"):
                current_key = key
                multiline_mode = val
                multiline_buffer = []
            elif val == "":
                # Could be start of a list or empty dictionary
                current_key = key
                current_list = []
            else:
                # Direct scalar value
                val_lower = val.lower()
                if val_lower == "true":
                    data[key] = True
                elif val_lower == "false":
                    data[key] = False
                elif val.isdigit():
                    data[key] = int(val)
                elif (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                    data[key] = val[1:-1]
                else:
                    data[key] = val
                current_key = None

    flush_multiline()
    flush_list()

    return data


class FrontmatterValidator:
    """Validates frontmatter and strict naming invariants for skills and agents."""

    def validate_skill(self, skill_path: Path) -> list[ValidationError]:
        errors: list[ValidationError] = []
        try:
            content = skill_path.read_text(encoding="utf-8")
        except Exception as exc:
            return [ValidationError(skill_path, "FILE_READ_ERROR", f"Could not read skill file: {exc}")]

        try:
            data = parse_frontmatter(content)
        except FrontmatterParseError as fpe:
            return [ValidationError(skill_path, "FRONTMATTER_MALFORMED", str(fpe))]

        # Validate name
        name = data.get("name")
        expected_name = skill_path.parent.name
        if not name or not isinstance(name, str):
            errors.append(ValidationError(skill_path, "MISSING_FIELD", "Missing or empty required field 'name'"))
        elif name != expected_name:
            errors.append(
                ValidationError(
                    skill_path,
                    "STRICT_NAMING_INVARIANT",
                    f"Strict Naming Invariant violation: declared name '{name}' does not match parent directory slug '{expected_name}'",
                )
            )

        # Validate description
        description = data.get("description")
        if not description or not isinstance(description, str) or not description.strip():
            errors.append(ValidationError(skill_path, "MISSING_FIELD", "Missing or empty required field 'description'"))

        return errors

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

        # Validate name
        name = data.get("name")
        expected_name = agent_path.stem
        if not name or not isinstance(name, str):
            errors.append(ValidationError(agent_path, "MISSING_FIELD", "Missing or empty required field 'name'"))
        elif name != expected_name:
            errors.append(
                ValidationError(
                    agent_path,
                    "STRICT_NAMING_INVARIANT",
                    f"Strict Naming Invariant violation: declared name '{name}' does not match filename slug '{expected_name}'",
                )
            )

        # Validate description
        description = data.get("description")
        if not description or not isinstance(description, str) or not description.strip():
            errors.append(ValidationError(agent_path, "MISSING_FIELD", "Missing or empty required field 'description'"))

        # Validate tools
        tools = data.get("tools")
        if not tools or not isinstance(tools, list) or len(tools) == 0:
            errors.append(ValidationError(agent_path, "MISSING_FIELD", "Missing or empty required field 'tools' (must be a non-empty list)"))

        return errors

    def validate_all(self, root_dir: Path) -> tuple[int, int, list[ValidationError]]:
        all_errors: list[ValidationError] = []

        # Discover all skills/*/SKILL.md
        skills_dir = root_dir / "skills"
        skill_files: list[Path] = []
        if skills_dir.exists():
            for p in sorted(skills_dir.glob("*/SKILL.md")):
                skill_files.append(p)

        for skill_file in skill_files:
            all_errors.extend(self.validate_skill(skill_file))

        # Discover all agents/*.md
        agents_dir = root_dir / "agents"
        agent_files: list[Path] = []
        if agents_dir.exists():
            for p in sorted(agents_dir.glob("*.md")):
                agent_files.append(p)

        for agent_file in agent_files:
            all_errors.extend(self.validate_agent(agent_file))

        return len(skill_files), len(agent_files), all_errors


PERMITTED_MANIFEST_KEYS: set[str] = {
    "name",
    "displayName",
    "description",
    "version",
    "suggestedPrompts",
    "disabled",
    "logo",
}


class ManifestValidator:
    """Validates plugin.json manifest conformance and hooks.json lifecycle definitions."""

    def validate_manifest(self, manifest_path: Path, skills_dir: Path) -> list[ValidationError]:
        errors: list[ValidationError] = []
        if not manifest_path.exists():
            return [ValidationError(manifest_path, "MANIFEST_NOT_FOUND", "Missing required manifest 'plugin.json' at workspace root")]

        try:
            content = manifest_path.read_text(encoding="utf-8")
        except Exception as exc:
            return [ValidationError(manifest_path, "FILE_READ_ERROR", f"Could not read manifest file: {exc}")]

        try:
            data = json.loads(content)
        except Exception as exc:
            return [ValidationError(manifest_path, "MANIFEST_MALFORMED", f"Invalid JSON in plugin.json: {exc}")]

        if not isinstance(data, dict):
            return [ValidationError(manifest_path, "MANIFEST_MALFORMED", "Root of plugin.json must be a JSON object")]

        # Validate top-level keys
        for key in data.keys():
            if key not in PERMITTED_MANIFEST_KEYS:
                errors.append(
                    ValidationError(
                        manifest_path,
                        "ILLEGAL_MANIFEST_FIELD",
                        f"Unrecognized top-level field '{key}' in plugin.json (permitted: {sorted(PERMITTED_MANIFEST_KEYS)})",
                    )
                )

        # Validate name
        name = data.get("name")
        if not name or not isinstance(name, str):
            errors.append(ValidationError(manifest_path, "MISSING_FIELD", "Missing or empty required field 'name' in plugin.json"))
        elif name != "agy-matt":
            errors.append(
                ValidationError(
                    manifest_path,
                    "MANIFEST_NAME_MISMATCH",
                    f"Declared plugin name '{name}' does not match expected name 'agy-matt'",
                )
            )

        # Validate suggestedPrompts cross-references
        suggested_prompts = data.get("suggestedPrompts")
        if suggested_prompts is not None:
            if not isinstance(suggested_prompts, list):
                errors.append(ValidationError(manifest_path, "MALFORMED_FIELD", "Field 'suggestedPrompts' must be an array of strings"))
            else:
                for idx, item in enumerate(suggested_prompts):
                    if not isinstance(item, str):
                        errors.append(ValidationError(manifest_path, "MALFORMED_FIELD", f"Entry {idx} in 'suggestedPrompts' must be a string"))
                        continue
                    commands = re.findall(r"\(/([a-zA-Z0-9_-]+)\)", item)
                    for cmd in commands:
                        target_skill = skills_dir / cmd / "SKILL.md"
                        if not target_skill.exists():
                            errors.append(
                                ValidationError(
                                    manifest_path,
                                    "ORPHANED_SUGGESTED_PROMPT",
                                    f"Suggested prompt references non-existent skill '/{cmd}' (expected at skills/{cmd}/SKILL.md)",
                                )
                            )

        return errors

    def validate_hooks(self, hooks_path: Path) -> list[ValidationError]:
        errors: list[ValidationError] = []
        if not hooks_path.exists():
            return [ValidationError(hooks_path, "HOOKS_NOT_FOUND", "hooks.json file not found")]

        try:
            content = hooks_path.read_text(encoding="utf-8")
        except Exception as exc:
            return [ValidationError(hooks_path, "FILE_READ_ERROR", f"Could not read hooks file: {exc}")]

        try:
            data = json.loads(content)
        except Exception as exc:
            return [ValidationError(hooks_path, "HOOKS_MALFORMED", f"Invalid JSON in hooks.json: {exc}")]

        if not isinstance(data, dict):
            return [ValidationError(hooks_path, "HOOKS_MALFORMED", "Root of hooks.json must be a JSON object")]

        def check_hook_item(item: Any, scope: str):
            if not isinstance(item, dict):
                errors.append(ValidationError(hooks_path, "HOOKS_MALFORMED_COMMAND", f"Hook entry in '{scope}' must be an object"))
                return
            command = item.get("command")
            if not command or not isinstance(command, str) or not command.strip():
                errors.append(
                    ValidationError(
                        hooks_path,
                        "HOOKS_MALFORMED_COMMAND",
                        f"Hook declaration in '{scope}' has missing, empty, or non-string 'command'",
                    )
                )

        for bundle_key, bundle_val in data.items():
            if isinstance(bundle_val, dict):
                for event_key, event_val in bundle_val.items():
                    if event_key == "enabled":
                        continue
                    if isinstance(event_val, list):
                        for hook in event_val:
                            check_hook_item(hook, f"{bundle_key}.{event_key}")
                    elif isinstance(event_val, dict):
                        check_hook_item(event_val, f"{bundle_key}.{event_key}")
            elif isinstance(bundle_val, list):
                for hook in bundle_val:
                    check_hook_item(hook, bundle_key)

        return errors


class DiagnosticReporter:
    """Formats and prints colored, structured integrity reports."""

    def __init__(self, no_color: bool = False):
        self.no_color = no_color or not sys.stdout.isatty()
        self.GREEN = "" if self.no_color else "\033[92m"
        self.RED = "" if self.no_color else "\033[91m"
        self.YELLOW = "" if self.no_color else "\033[93m"
        self.CYAN = "" if self.no_color else "\033[96m"
        self.BOLD = "" if self.no_color else "\033[1m"
        self.RESET = "" if self.no_color else "\033[0m"

    def banner(self):
        print(f"{self.BOLD}{self.CYAN}=== Antigravity Plugin Integrity Validator ==={self.RESET}")

    def report_success(self, category: str, count: int):
        print(f"{self.GREEN}✓{self.RESET} Verified {count} {category} (100% conformant)")

    def report_errors(self, errors: list[ValidationError], repo_root: Path):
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
    ):
        extra = []
        if manifest_count:
            extra.append(f"{manifest_count} manifest")
        if hooks_count:
            extra.append(f"{hooks_count} hooks")
        extra_str = f", {', '.join(extra)}" if extra else ""
        print(f"\n{self.BOLD}Summary:{self.RESET} {skill_count} skills, {agent_count} agents{extra_str} scanned.")
        if not errors:
            print(f"{self.BOLD}{self.GREEN}Status: CLEAN — All integrity invariants passed.{self.RESET}\n")
        else:
            print(f"{self.BOLD}{self.RED}Status: FAILED — {len(errors)} violation(s) found.{self.RESET}\n")


def run_integrity_check(root_dir: Path, verbose: bool = False, no_color: bool = False) -> int:
    reporter = DiagnosticReporter(no_color=no_color)
    reporter.banner()

    all_errors: list[ValidationError] = []

    # 1. Frontmatter validation (skills & agents)
    frontmatter_validator = FrontmatterValidator()
    skill_count, agent_count, fm_errors = frontmatter_validator.validate_all(root_dir)
    all_errors.extend(fm_errors)

    if verbose or not fm_errors:
        reporter.report_success("skills frontmatter & strict naming invariants", skill_count)
        reporter.report_success("agents frontmatter, tools & naming invariants", agent_count)

    # 2. Manifest & hooks validation
    manifest_validator = ManifestValidator()
    manifest_path = root_dir / "plugin.json"
    skills_dir = root_dir / "skills"
    hooks_path = root_dir / "hooks.json"

    manifest_scanned = 0
    hooks_scanned = 0

    if manifest_path.exists():
        manifest_scanned = 1
        m_errors = manifest_validator.validate_manifest(manifest_path, skills_dir)
        all_errors.extend(m_errors)
        if verbose or not m_errors:
            reporter.report_success("plugin.json schema & suggestedPrompts synchronization", 1)
    else:
        all_errors.append(ValidationError(manifest_path, "MANIFEST_NOT_FOUND", "Missing required manifest 'plugin.json' at workspace root"))

    if hooks_path.exists():
        hooks_scanned = 1
        h_errors = manifest_validator.validate_hooks(hooks_path)
        all_errors.extend(h_errors)
        if verbose or not h_errors:
            reporter.report_success("hooks.json schema & lifecycle command declarations", 1)

    if all_errors:
        reporter.report_errors(all_errors, root_dir)

    reporter.report_summary(
        skill_count=skill_count,
        agent_count=agent_count,
        errors=all_errors,
        manifest_count=manifest_scanned,
        hooks_count=hooks_scanned,
    )
    return 0 if not all_errors else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Antigravity Plugin Mechanical Integrity Validator")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Root directory of the plugin workspace")
    parser.add_argument("--verbose", "-v", action="store_true", help="Display verbose validation logging")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI color output")

    args = parser.parse_args(argv)
    root_dir = args.root.resolve()
    return run_integrity_check(root_dir, verbose=args.verbose, no_color=args.no_color)


if __name__ == "__main__":
    sys.exit(main())
