#!/usr/bin/env python3
"""
scripts/internal/verify_spec.py
Core zero-dependency specification engine & brownfield delta reconciler for Antigravity Plugins.
Implements AST parsing, validation, Additive Scenario Merging, idempotent reconciliation,
coverage mapping, and declarative workflow DAG phase verification using Python 3 stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class Scenario:
    """Represents a Given/When/Then behavioral scenario in a specification."""
    name: str
    tag: Optional[str] = None
    steps: List[str] = field(default_factory=list)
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
    scenarios: List[Scenario] = field(default_factory=list)
    raw_text: str = ""


@dataclass
class SpecAST:
    """Abstract Syntax Tree representing a Living or Delta Specification."""
    spec_type: str  # "delta" or "living"
    title: str = ""
    headers: Dict[str, str] = field(default_factory=dict)
    context: str = ""
    added_requirements: List[Requirement] = field(default_factory=list)
    modified_requirements: List[Requirement] = field(default_factory=list)
    removed_requirements: List[Requirement] = field(default_factory=list)
    requirements: List[Requirement] = field(default_factory=list)  # Living spec baseline
    raw_content: str = ""


class SpecASTParser:
    """Parses markdown specifications into structured SpecAST representations."""

    SCENARIO_HEADING_RE = re.compile(r"^####\s+Scenario:\s*(?:\[([A-Za-z0-9_-]+)\])?\s*(.+)$", re.IGNORECASE)
    REQUIREMENT_HEADING_RE = re.compile(r"^###\s+Requirement:\s*(.+)$", re.IGNORECASE)
    SECTION_HEADING_RE = re.compile(r"^##\s+(.+)$")
    HEADER_LINE_RE = re.compile(r"^([A-Za-z0-9 _-]+):\s*(.+)$")

    def parse_file(self, file_path: Path | str) -> SpecAST:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Specification file not found: {path}")
        content = path.read_text(encoding="utf-8")
        return self.parse_string(content)

    def parse_string(self, content: str) -> SpecAST:
        lines = content.splitlines()
        spec_type = "living"
        title = ""
        headers: Dict[str, str] = {}
        context_lines: List[str] = []

        added_requirements: List[Requirement] = []
        modified_requirements: List[Requirement] = []
        removed_requirements: List[Requirement] = []
        living_requirements: List[Requirement] = []

        # First pass: identify title and determine default spec_type
        for line in lines:
            line_s = line.strip()
            if line_s.startswith("# Spec Delta:"):
                spec_type = "delta"
                title = line_s[len("# Spec Delta:"):].strip()
                break
            elif line_s.startswith("# Spec:"):
                spec_type = "living"
                title = line_s[len("# Spec:"):].strip()
                break

        # Check section headers for delta signals
        for line in lines:
            line_s = line.strip()
            if re.match(r"^##\s+(?:ADDED|MODIFIED|REMOVED)\s+Requirements", line_s, re.IGNORECASE):
                spec_type = "delta"
                break

        current_section: Optional[str] = None
        current_req: Optional[Requirement] = None
        current_scenario: Optional[Scenario] = None
        req_desc_lines: List[str] = []
        req_list_ref: Optional[List[Requirement]] = None
        in_header_block = True

        for line in lines:
            stripped = line.strip()

            # Ignore top-level title
            if stripped.startswith("# ") and not stripped.startswith("## "):
                continue

            # Header metadata (Target Domain, Target Spec, Domain, Status, etc.)
            if in_header_block:
                if stripped.startswith("## "):
                    in_header_block = False
                else:
                    m = self.HEADER_LINE_RE.match(stripped)
                    if m:
                        headers[m.group(1).strip()] = m.group(2).strip()
                        continue

            # Major sections (## ...)
            m_sec = self.SECTION_HEADING_RE.match(stripped)
            if m_sec:
                # Finalize previous requirement and scenario
                if current_scenario and current_req:
                    current_req.scenarios.append(current_scenario)
                    current_scenario = None
                if current_req and req_list_ref is not None:
                    if req_desc_lines:
                        current_req.description = "\n".join(req_desc_lines).strip()
                    req_list_ref.append(current_req)
                    current_req = None
                    req_desc_lines = []

                raw_sec_name = m_sec.group(1).strip()
                sec_upper = raw_sec_name.upper()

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
                elif "CONTEXT" in sec_upper or "MOTIVATION" in sec_upper or "OVERVIEW" in sec_upper:
                    current_section = "CONTEXT"
                    req_list_ref = None
                else:
                    current_section = "OTHER"
                    req_list_ref = None
                continue

            # Collect context text
            if current_section == "CONTEXT":
                context_lines.append(line)
                continue

            # Requirement headings (### Requirement: ...)
            m_req = self.REQUIREMENT_HEADING_RE.match(stripped)
            if m_req:
                # Finalize previous requirement & scenario
                if current_scenario and current_req:
                    current_req.scenarios.append(current_scenario)
                    current_scenario = None
                if current_req and req_list_ref is not None:
                    if req_desc_lines:
                        current_req.description = "\n".join(req_desc_lines).strip()
                    req_list_ref.append(current_req)

                req_name = m_req.group(1).strip()
                current_req = Requirement(name=req_name)
                req_desc_lines = []
                continue

            # Scenario headings (#### Scenario: ...)
            m_sc = self.SCENARIO_HEADING_RE.match(stripped)
            if m_sc and current_req is not None:
                if current_scenario:
                    current_req.scenarios.append(current_scenario)
                tag = m_sc.group(1).strip() if m_sc.group(1) else None
                sc_name = m_sc.group(2).strip()
                current_scenario = Scenario(name=sc_name, tag=tag)
                continue

            # Scenario steps
            if current_scenario is not None:
                step_match = re.match(r"^(?:[-*]\s+)?(GIVEN|WHEN|THEN|AND|BUT)\b\s*(.*)$", stripped, re.IGNORECASE)
                if step_match:
                    keyword = step_match.group(1).upper()
                    rest = step_match.group(2).strip()
                    current_scenario.steps.append(f"{keyword} {rest}")
                    continue

            # Requirement description lines (before any scenario)
            if current_req is not None and current_scenario is None:
                req_desc_lines.append(line)

        # Finalize open scenario and requirement at EOF
        if current_scenario and current_req:
            current_req.scenarios.append(current_scenario)
        if current_req and req_list_ref is not None:
            if req_desc_lines:
                current_req.description = "\n".join(req_desc_lines).strip()
            req_list_ref.append(current_req)

        # Normalize context string
        context_str = "\n".join(context_lines).strip()

        return SpecAST(
            spec_type=spec_type,
            title=title,
            headers=headers,
            context=context_str,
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

    def validate_file(self, file_path: Path | str, strict: bool = False) -> Dict[str, Any]:
        path = Path(file_path)
        if not path.exists():
            return {
                "valid": False,
                "errors": [f"File not found: {path}"],
                "warnings": [],
                "stats": {},
            }
        content = path.read_text(encoding="utf-8")
        return self.validate_string(content, strict=strict)

    def validate_string(self, content: str, strict: bool = False) -> Dict[str, Any]:
        errors: List[str] = []
        warnings: List[str] = []

        try:
            ast = self.parser.parse_string(content)
        except Exception as exc:
            return {
                "valid": False,
                "errors": [f"AST parsing exception: {exc}"],
                "warnings": [],
                "stats": {},
            }

        # 1. Title validation
        if not ast.title:
            errors.append("Missing specification title heading ('# Spec Delta: <title>' or '# Spec: <title>')")

        # 2. Domain header validation
        domain = ast.headers.get("Target Domain") or ast.headers.get("Domain")
        if not domain:
            errors.append("Missing domain metadata header ('Target Domain: <domain>' or 'Domain: <domain>')")

        # 3. Section presence validation
        if ast.spec_type == "delta":
            if not ast.added_requirements and not ast.modified_requirements and not ast.removed_requirements:
                errors.append(
                    "Delta specification must define at least one of '## ADDED Requirements', "
                    "'## MODIFIED Requirements', or '## REMOVED Requirements'"
                )
        else:
            if not ast.requirements:
                errors.append("Living specification must contain a '## Requirements' section with at least one requirement")

        # 4. Requirements & Scenario Completeness validation
        req_groups: List[Tuple[str, List[Requirement]]] = []
        if ast.spec_type == "delta":
            req_groups.append(("ADDED", ast.added_requirements))
            req_groups.append(("MODIFIED", ast.modified_requirements))
            req_groups.append(("REMOVED", ast.removed_requirements))
        else:
            req_groups.append(("LIVING", ast.requirements))

        total_scenarios = 0
        seen_req_names: Set[str] = set()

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

                # Scenarios are mandatory for ADDED, MODIFIED, and LIVING
                if group_name in ("ADDED", "MODIFIED", "LIVING"):
                    if not req.scenarios:
                        errors.append(f"[{group_name}] Requirement '{req.name}' must define at least one scenario")

                    seen_scenario_tags: Set[str] = set()
                    for sc in req.scenarios:
                        total_scenarios += 1
                        if not sc.name.strip():
                            errors.append(f"[{group_name}] Requirement '{req.name}' contains a scenario with an empty title")

                        # Check Given/When/Then steps
                        has_given = any(s.startswith("GIVEN") for s in sc.steps)
                        has_when = any(s.startswith("WHEN") for s in sc.steps)
                        has_then = any(s.startswith("THEN") for s in sc.steps)

                        if not has_given:
                            errors.append(f"[{group_name}] Requirement '{req.name}' Scenario '{sc.raw_title}' missing GIVEN step")
                        if not has_when:
                            errors.append(f"[{group_name}] Requirement '{req.name}' Scenario '{sc.raw_title}' missing WHEN step")
                        if not has_then:
                            errors.append(f"[{group_name}] Requirement '{req.name}' Scenario '{sc.raw_title}' missing THEN step")

                        # Strict mode scenario checks
                        if strict:
                            if not sc.tag:
                                errors.append(
                                    f"[{group_name}] Strict mode requires scenario tag ID (e.g. '[AUTH-01]'): '{sc.name}'"
                                )
                            elif not re.match(r"^[A-Za-z0-9_-]+$", sc.tag):
                                errors.append(f"[{group_name}] Invalid scenario tag format '[{sc.tag}]'")
                            else:
                                if sc.tag in seen_scenario_tags:
                                    errors.append(f"[{group_name}] Duplicate scenario tag '[{sc.tag}]' in requirement '{req.name}'")
                                seen_scenario_tags.add(sc.tag)

                            # Verify step ordering: GIVEN before WHEN before THEN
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

        # Build stats payload
        stats: Dict[str, Any] = {
            "domain": domain or "",
            "total_scenarios": total_scenarios,
        }
        if ast.spec_type == "delta":
            stats["added_requirements"] = len(ast.added_requirements)
            stats["modified_requirements"] = len(ast.modified_requirements)
            stats["removed_requirements"] = len(ast.removed_requirements)
        else:
            stats["requirements"] = len(ast.requirements)

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "stats": stats,
        }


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
        target_path: Optional[Path | str] = None,
        dry_run: bool = False,
    ) -> str:
        d_path = Path(delta_path)
        if not d_path.exists():
            raise FileNotFoundError(f"Delta specification file not found: {d_path}")

        delta_content = d_path.read_text(encoding="utf-8")
        delta_ast = self.parser.parse_string(delta_content)

        # Resolve target living spec path
        t_path: Optional[Path] = None
        if target_path:
            t_path = Path(target_path)
        else:
            spec_target_header = delta_ast.headers.get("Target Spec")
            if spec_target_header:
                t_path = Path(spec_target_header)
            else:
                domain = delta_ast.headers.get("Target Domain") or delta_ast.headers.get("Domain") or "general"
                t_path = Path(f"docs/specs/{domain}/spec.md")

        living_content = ""
        if t_path and t_path.exists():
            living_content = t_path.read_text(encoding="utf-8")

        reconciled_md = self.reconcile_strings(delta_content, living_content)

        if not dry_run and t_path:
            t_path.parent.mkdir(parents=True, exist_ok=True)
            t_path.write_text(reconciled_md, encoding="utf-8")

        return reconciled_md

    def reconcile_strings(self, delta_content: str, living_content: str = "") -> str:
        delta_ast = self.parser.parse_string(delta_content)
        domain = delta_ast.headers.get("Target Domain") or delta_ast.headers.get("Domain") or "general"

        # Greenfield target initialization: if no living spec exists, synthesize baseline
        if not living_content.strip():
            living_title = delta_ast.title
            if living_title.startswith("Delta:"):
                living_title = living_title[len("Delta:"):].strip()

            out_lines: List[str] = [
                f"# Spec: {living_title}",
                "",
                f"Domain: {domain}",
                "Status: ready-for-agent",
                "",
            ]
            if delta_ast.context:
                out_lines.extend(["## Context & Motivation", delta_ast.context, ""])

            out_lines.append("## Requirements")

            for req in delta_ast.added_requirements:
                out_lines.append(f"### Requirement: {req.name}")
                if req.description:
                    out_lines.append(req.description)
                out_lines.append("")
                for sc in req.scenarios:
                    out_lines.append(f"#### Scenario: {sc.raw_title}")
                    for step in sc.steps:
                        out_lines.append(f"- {step}")
                    out_lines.append("")

            # Also include modified requirements if any exist during initial build
            for req in delta_ast.modified_requirements:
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

        # Brownfield reconciliation
        living_ast = self.parser.parse_string(living_content)

        # 1. Process REMOVED requirements
        removed_names = {r.name.strip().lower() for r in delta_ast.removed_requirements}
        retained_reqs: List[Requirement] = [
            r for r in living_ast.requirements if r.name.strip().lower() not in removed_names
        ]

        # 2. Process MODIFIED requirements with Additive Scenario Merging
        for mod_req in delta_ast.modified_requirements:
            mod_norm = mod_req.name.strip().lower()
            existing_req = next((r for r in retained_reqs if r.name.strip().lower() == mod_norm), None)

            if existing_req is not None:
                # Update description if delta provides an updated description
                if mod_req.description.strip():
                    existing_req.description = mod_req.description.strip()

                # Additive Scenario Merging
                scenarios_list = list(existing_req.scenarios)
                for delta_sc in mod_req.scenarios:
                    # Match scenario by tag ID or title
                    match_idx = -1
                    for idx, esc in enumerate(scenarios_list):
                        if (delta_sc.tag and esc.tag and delta_sc.tag.lower() == esc.tag.lower()) or (
                            delta_sc.name.strip().lower() == esc.name.strip().lower()
                        ):
                            match_idx = idx
                            break

                    if match_idx >= 0:
                        # Update scenario in place
                        scenarios_list[match_idx] = delta_sc
                    else:
                        # Append new scenario
                        scenarios_list.append(delta_sc)

                existing_req.scenarios = scenarios_list
            else:
                # If modified req was not found in living spec, append it
                retained_reqs.append(mod_req)

        # 3. Process ADDED requirements (idempotent: append if new, merge scenarios if already present)
        for add_req in delta_ast.added_requirements:
            add_norm = add_req.name.strip().lower()
            existing_req = next((r for r in retained_reqs if r.name.strip().lower() == add_norm), None)

            if existing_req is None:
                retained_reqs.append(add_req)
            else:
                # Already present (idempotent re-run), apply additive merge
                if add_req.description.strip():
                    existing_req.description = add_req.description.strip()
                scenarios_list = list(existing_req.scenarios)
                for delta_sc in add_req.scenarios:
                    match_idx = -1
                    for idx, esc in enumerate(scenarios_list):
                        if (delta_sc.tag and esc.tag and delta_sc.tag.lower() == esc.tag.lower()) or (
                            delta_sc.name.strip().lower() == esc.name.strip().lower()
                        ):
                            match_idx = idx
                            break
                    if match_idx >= 0:
                        scenarios_list[match_idx] = delta_sc
                    else:
                        scenarios_list.append(delta_sc)
                existing_req.scenarios = scenarios_list

        # Serialize living spec to deterministic Markdown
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


class SpecCoverageChecker:
    """Verifies that all Delta Specification requirements and scenarios are mapped to issues."""

    def __init__(self) -> None:
        self.parser = SpecASTParser()

    def check_coverage_file(self, delta_path: Path | str, issues_dir: Path | str) -> Dict[str, Any]:
        d_path = Path(delta_path)
        if not d_path.exists():
            raise FileNotFoundError(f"Delta spec file not found: {d_path}")
        content = d_path.read_text(encoding="utf-8")
        return self.check_coverage_string(content, issues_dir)

    def check_coverage_string(self, delta_content: str, issues_dir: Path | str) -> Dict[str, Any]:
        ast = self.parser.parse_string(delta_content)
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
                "mapped": {},
                "errors": [f"Issues directory not found: {issues_path}"],
            }

        # Collect all Markdown issue files
        issue_files = list(issues_path.glob("*.md"))
        issue_texts: Dict[str, str] = {}
        for f in issue_files:
            issue_texts[f.name] = f.read_text(encoding="utf-8")

        all_reqs: List[Requirement] = (
            ast.added_requirements + ast.modified_requirements + ast.removed_requirements
        )
        all_scenarios: List[Scenario] = []
        for r in ast.added_requirements + ast.modified_requirements:
            all_scenarios.extend(r.scenarios)

        req_mapping: Dict[str, List[str]] = {}
        uncovered_reqs: List[str] = []

        for req in all_reqs:
            matched_files = []
            for fname, text in issue_texts.items():
                if req.name.lower() in text.lower():
                    matched_files.append(fname)
            if matched_files:
                req_mapping[req.name] = matched_files
            else:
                uncovered_reqs.append(req.name)

        scenario_mapping: Dict[str, List[str]] = {}
        uncovered_scenarios: List[str] = []

        for sc in all_scenarios:
            matched_files = []
            search_terms = [sc.name.lower()]
            if sc.tag:
                search_terms.append(sc.tag.lower())
                search_terms.append(f"[{sc.tag.lower()}]")

            for fname, text in issue_texts.items():
                text_lower = text.lower()
                if any(term in text_lower for term in search_terms):
                    matched_files.append(fname)

            key = sc.tag or sc.name
            if matched_files:
                scenario_mapping[key] = matched_files
            else:
                uncovered_scenarios.append(key)

        total_items = len(all_reqs) + len(all_scenarios)
        covered_items = len(req_mapping) + len(scenario_mapping)
        coverage_pct = 100.0 if total_items == 0 else round((covered_items / total_items) * 100.0, 1)
        is_covered = (len(uncovered_reqs) == 0 and len(uncovered_scenarios) == 0)

        return {
            "covered": is_covered,
            "coverage_percent": coverage_pct,
            "total_requirements": len(all_reqs),
            "covered_requirements": list(req_mapping.keys()),
            "uncovered_requirements": uncovered_reqs,
            "total_scenarios": len(all_scenarios),
            "covered_scenarios": list(scenario_mapping.keys()),
            "uncovered_scenarios": uncovered_scenarios,
            "mapped": {
                "requirements": req_mapping,
                "scenarios": scenario_mapping,
            },
        }


class WorkflowDAGChecker:
    """Verifies declarative workflow schema DAGs and prerequisite phase gates."""

    def check_dag(
        self,
        schema_path: Path | str,
        target_phase: str,
        workspace_root: Optional[Path | str] = None,
        context_dir: Optional[Path | str] = None,
    ) -> Dict[str, Any]:
        s_path = Path(schema_path)
        if not s_path.exists():
            return {
                "valid": False,
                "target_phase": target_phase,
                "prerequisites": [],
                "satisfied": False,
                "missing_artifacts": [],
                "errors": [f"Schema file not found: {s_path}"],
            }

        try:
            data = json.loads(s_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return {
                "valid": False,
                "target_phase": target_phase,
                "prerequisites": [],
                "satisfied": False,
                "missing_artifacts": [],
                "errors": [f"Malformed JSON schema: {exc}"],
            }

        phases = data.get("phases", {})
        if not isinstance(phases, dict):
            return {
                "valid": False,
                "target_phase": target_phase,
                "prerequisites": [],
                "satisfied": False,
                "missing_artifacts": [],
                "errors": ["Schema missing 'phases' dictionary"],
            }

        if target_phase not in phases:
            return {
                "valid": False,
                "target_phase": target_phase,
                "prerequisites": [],
                "satisfied": False,
                "missing_artifacts": [],
                "errors": [f"Unknown target phase: '{target_phase}'. Recognized phases: {list(phases.keys())}"],
            }

        # Cycle detection and transitive prerequisite resolution via DFS
        visited: Set[str] = set()
        rec_stack: Set[str] = set()
        errors: List[str] = []
        has_cycle = False

        def detect_cycle(phase_name: str, path: List[str]) -> bool:
            nonlocal has_cycle
            visited.add(phase_name)
            rec_stack.add(phase_name)

            phase_def = phases.get(phase_name, {})
            prereqs = phase_def.get("prerequisites", [])

            for p in prereqs:
                if p not in phases:
                    errors.append(f"Phase '{phase_name}' references undeclared prerequisite phase '{p}'")
                    continue
                if p in rec_stack:
                    errors.append(f"Workflow DAG cycle detected: {' -> '.join(path + [p])}")
                    has_cycle = True
                    return True
                if p not in visited:
                    if detect_cycle(p, path + [p]):
                        return True

            rec_stack.remove(phase_name)
            return False

        detect_cycle(target_phase, [target_phase])

        if has_cycle or errors:
            return {
                "valid": False,
                "target_phase": target_phase,
                "prerequisites": [],
                "satisfied": False,
                "missing_artifacts": [],
                "errors": errors,
            }

        # Compute transitive prerequisites (in topological dependency order)
        all_prereqs: List[str] = []
        visited_prereqs: Set[str] = set()

        def collect_prereqs(p_name: str) -> None:
            phase_def = phases.get(p_name, {})
            for p in phase_def.get("prerequisites", []):
                if p not in visited_prereqs:
                    visited_prereqs.add(p)
                    collect_prereqs(p)
                    all_prereqs.append(p)

        collect_prereqs(target_phase)

        # Check required artifacts for all transitive prerequisites
        root = Path(workspace_root) if workspace_root else Path.cwd()
        missing_artifacts: List[str] = []

        for p_name in all_prereqs:
            phase_def = phases.get(p_name, {})
            req_artifacts = phase_def.get("required_artifacts", [])
            for art_pattern in req_artifacts:
                # Support piped alternative patterns (e.g. '.scratch/*/spec.md | docs/specs/*/spec.md')
                sub_patterns = [p.strip() for p in art_pattern.split("|")]
                matched: List[Path] = []
                for sp in sub_patterns:
                    matched.extend(root.glob(sp))
                    if context_dir:
                        matched.extend(Path(context_dir).glob(sp))
                if not matched:
                    missing_artifacts.append(f"Phase '{p_name}': artifact pattern '{art_pattern}' not found")

        is_satisfied = (len(missing_artifacts) == 0 and len(errors) == 0)

        return {
            "valid": True,
            "target_phase": target_phase,
            "prerequisites": all_prereqs,
            "satisfied": is_satisfied,
            "missing_artifacts": missing_artifacts,
            "errors": errors,
        }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Core zero-dependency specification engine & reconciler for Antigravity Plugins.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", help="Operational mode")

    # Mode 1: --validate <spec_file> [--strict] [--json]
    val_parser = subparsers.add_parser("validate", help="Validate specification grammar, headers, and scenarios")
    val_parser.add_argument("spec_file", help="Path to specification file (Delta or Living)")
    val_parser.add_argument("--strict", action="store_true", help="Enforce strict tagging and step ordering invariants")
    val_parser.add_argument("--json", action="store_true", help="Output structured JSON payload")

    # Mode 2: --reconcile <delta_file> [--target <living_spec>] [--dry-run]
    rec_parser = subparsers.add_parser("reconcile", help="Reconcile delta spec into living spec with Additive Scenario Merging")
    rec_parser.add_argument("delta_file", help="Path to Delta Specification (.scratch/*/spec.md)")
    rec_parser.add_argument("--target", help="Explicit target Living Specification (default: inferred from Target Spec header)")
    rec_parser.add_argument("--dry-run", action="store_true", help="Output reconciled spec to stdout without modifying disk")

    # Mode 3: --check-coverage <delta_file> <issues_dir> [--json]
    cov_parser = subparsers.add_parser("check-coverage", help="Verify delta spec requirements and scenarios map to issue files")
    cov_parser.add_argument("delta_file", help="Path to Delta Specification file")
    cov_parser.add_argument("issues_dir", help="Directory containing implementation issue markdown files")
    cov_parser.add_argument("--json", action="store_true", help="Output structured JSON coverage report")

    # Mode 4: --check-dag <workflow_schema> <target_phase> [--context <dir>] [--json]
    dag_parser = subparsers.add_parser("check-dag", help="Verify declarative workflow DAG prerequisite phase completion")
    dag_parser.add_argument("workflow_schema", help="Path to workflow DAG schema JSON")
    dag_parser.add_argument("target_phase", help="Target development lifecycle phase to verify")
    dag_parser.add_argument("--context", help="Optional feature scratch context directory")
    dag_parser.add_argument("--json", action="store_true", help="Output structured JSON DAG report")

    return parser


def parse_cli_args(argv: List[str]) -> Tuple[str, Dict[str, Any]]:
    """Normalizes both positional subcommands and flag-style commands (--validate, etc.)."""
    normalized: List[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--validate":
            normalized.append("validate")
        elif arg == "--reconcile":
            normalized.append("reconcile")
        elif arg == "--check-coverage":
            normalized.append("check-coverage")
        elif arg == "--check-dag":
            normalized.append("check-dag")
        else:
            normalized.append(arg)
        i += 1

    parser = build_arg_parser()
    parsed = parser.parse_args(normalized)
    return parsed.command, vars(parsed)


def main(argv: Optional[List[str]] = None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    if not argv:
        build_arg_parser().print_help()
        return 1

    try:
        command, args = parse_cli_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1

    if command == "validate":
        validator = SpecValidator()
        result = validator.validate_file(args["spec_file"], strict=args.get("strict", False))
        if args.get("json"):
            print(json.dumps(result, indent=2))
        else:
            if result["valid"]:
                stats = result["stats"]
                stats_str = ", ".join(f"{k}: {v}" for k, v in stats.items() if k != "domain")
                print(f"✓ Valid Specification: {args['spec_file']} (Domain: {stats.get('domain', 'n/a')}, {stats_str})")
            else:
                print(f"✗ Invalid Specification: {args['spec_file']}", file=sys.stderr)
                for err in result["errors"]:
                    print(f"  - {err}", file=sys.stderr)
        return 0 if result["valid"] else 1

    elif command == "reconcile":
        reconciler = SpecReconciler()
        dry_run = args.get("dry_run", False)
        try:
            output = reconciler.reconcile_files(
                delta_path=args["delta_file"],
                target_path=args.get("target"),
                dry_run=dry_run,
            )
            if dry_run:
                sys.stdout.write(output)
            else:
                target_desc = args.get("target") or "inferred living spec target"
                print(f"✓ Successfully reconciled {args['delta_file']} into {target_desc}")
            return 0
        except Exception as exc:
            print(f"Error during reconciliation: {exc}", file=sys.stderr)
            return 1

    elif command == "check-coverage":
        checker = SpecCoverageChecker()
        report = checker.check_coverage_file(args["delta_file"], args["issues_dir"])
        if args.get("json"):
            print(json.dumps(report, indent=2))
        else:
            if report["covered"]:
                print(
                    f"✓ 100% Spec Coverage: All {report['total_requirements']} requirements and "
                    f"{report['total_scenarios']} scenarios mapped across issues."
                )
            else:
                print(f"✗ Incomplete Spec Coverage ({report['coverage_percent']}%):", file=sys.stderr)
                if report["uncovered_requirements"]:
                    print(f"  Uncovered Requirements: {', '.join(report['uncovered_requirements'])}", file=sys.stderr)
                if report["uncovered_scenarios"]:
                    print(f"  Uncovered Scenarios: {', '.join(report['uncovered_scenarios'])}", file=sys.stderr)
        return 0 if report["covered"] else 1

    elif command == "check-dag":
        checker = WorkflowDAGChecker()
        result = checker.check_dag(
            schema_path=args["workflow_schema"],
            target_phase=args["target_phase"],
            context_dir=args.get("context"),
        )
        if args.get("json"):
            print(json.dumps(result, indent=2))
        else:
            if result["valid"] and result["satisfied"]:
                prereqs_str = ", ".join(result["prerequisites"]) if result["prerequisites"] else "none"
                print(f"✓ Workflow DAG check passed for phase: '{args['target_phase']}' (Prerequisites: {prereqs_str})")
            else:
                print(f"✗ Workflow DAG check failed for phase: '{args['target_phase']}'", file=sys.stderr)
                for err in result.get("errors", []):
                    print(f"  - {err}", file=sys.stderr)
                for missing in result.get("missing_artifacts", []):
                    print(f"  - Missing prerequisite artifact: {missing}", file=sys.stderr)
        return 0 if (result["valid"] and result["satisfied"]) else 1

    else:
        print(f"Unknown command: {command}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
