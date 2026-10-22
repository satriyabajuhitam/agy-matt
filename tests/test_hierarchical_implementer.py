#!/usr/bin/env python3
"""
tests/test_hierarchical_implementer.py
Unit test suite for Ticket 01: Subagent Manifest & Context Hygiene.
Validates scenarios [HIER-01], [DEPTH-01], [HYG-01], and [HYG-02] in agents/spec-implementer.md
and verifies ManifestValidator.validate_hierarchical_worker_invariants across valid and invalid states.
"""

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import (
    ManifestValidator,
    ValidationError,
    parse_frontmatter,
)


class TestHierarchicalSubagentDelegation(unittest.TestCase):
    """Verifies Requirement: Hierarchical Subagent Delegation and Depth Limit ([HIER-01], [DEPTH-01])."""

    def setUp(self):
        self.agent_path = REPO_ROOT / "agents" / "spec-implementer.md"
        self.assertTrue(self.agent_path.is_file(), "agents/spec-implementer.md must exist")
        self.content = self.agent_path.read_text(encoding="utf-8")
        self.frontmatter = parse_frontmatter(self.content)

    def test_hier_01_invoke_subagent_in_manifest_tools(self):
        """[HIER-01] Subagent manifest includes invoke_subagent in tools: list."""
        tools = self.frontmatter.get("tools")
        self.assertIsInstance(tools, list, "agents/spec-implementer.md tools must be a list")
        self.assertIn(
            "invoke_subagent",
            tools,
            "agents/spec-implementer.md tools list must include 'invoke_subagent'",
        )

    def test_hier_01_bug_diagnoser_delegation_rules(self):
        """[HIER-01] Delegating complex test failure diagnosis to bug-diagnoser."""
        self.assertIn(
            "[HIER-01]",
            self.content,
            "agents/spec-implementer.md must reference scenario [HIER-01]",
        )
        self.assertIn(
            "bug-diagnoser",
            self.content,
            "agents/spec-implementer.md must document delegation to bug-diagnoser",
        )
        self.assertIn(
            'Workspace: "inherit"',
            self.content,
            "agents/spec-implementer.md must document Workspace: \"inherit\" for child diagnostics",
        )
        self.assertIn(
            "send_message",
            self.content,
            "agents/spec-implementer.md must specify ingesting distilled findings via send_message",
        )

    def test_hier_01_primary_researcher_authorized(self):
        """[HIER-01] Authorizes primary-researcher for bounded external spec verification."""
        self.assertIn(
            "primary-researcher",
            self.content,
            "agents/spec-implementer.md must document primary-researcher as authorized child specialist",
        )

    def test_depth_01_level_2_depth_limit_enforcement(self):
        """[DEPTH-01] Strict Level-2 depth limit enforcement without recursion."""
        self.assertIn(
            "[DEPTH-01]",
            self.content,
            "agents/spec-implementer.md must reference scenario [DEPTH-01]",
        )
        self.assertIn(
            "Level-2",
            self.content,
            "agents/spec-implementer.md must document strict Level-2 depth limit",
        )
        self.assertTrue(
            ("prohibit" in self.content.lower() or "barred" in self.content.lower())
            and "spec-implementer" in self.content,
            "agents/spec-implementer.md must explicitly prohibit spawning another spec-implementer",
        )
        self.assertTrue(
            "further subagents" in self.content.lower()
            or "spawn further" in self.content.lower()
            or "subagent recursion" in self.content.lower(),
            "agents/spec-implementer.md must bar leaf subagents from spawning further subagents",
        )


class TestTerminalOutputHygiene(unittest.TestCase):
    """Verifies Requirement: Terminal Output Hygiene Protocol ([HYG-01], [HYG-02])."""

    def setUp(self):
        self.agent_path = REPO_ROOT / "agents" / "spec-implementer.md"
        self.assertTrue(self.agent_path.is_file(), "agents/spec-implementer.md must exist")
        self.content = self.agent_path.read_text(encoding="utf-8")

    def test_hyg_01_targeted_test_runner_execution(self):
        """[HYG-01] Targeted test runner execution scoping."""
        self.assertIn(
            "[HYG-01]",
            self.content,
            "agents/spec-implementer.md must reference scenario [HYG-01]",
        )
        self.assertIn(
            "--bail",
            self.content,
            "agents/spec-implementer.md must document targeted test runner flags like --bail 1",
        )
        self.assertTrue(
            "-t" in self.content or "--testNamePattern" in self.content,
            "agents/spec-implementer.md must document targeted test runner pattern flag (-t)",
        )

    def test_hyg_02_bounded_file_inspection(self):
        """[HYG-02] Bounded file inspection for large files."""
        self.assertIn(
            "[HYG-02]",
            self.content,
            "agents/spec-implementer.md must reference scenario [HYG-02]",
        )
        self.assertIn(
            "StartLine",
            self.content,
            "agents/spec-implementer.md must mandate StartLine for bounded file inspection",
        )
        self.assertIn(
            "EndLine",
            self.content,
            "agents/spec-implementer.md must mandate EndLine for bounded file inspection",
        )
        self.assertIn(
            "100",
            self.content,
            "agents/spec-implementer.md must reference 100-line threshold for bounded inspection",
        )


class TestIntegrityValidatorHierarchicalInvariants(unittest.TestCase):
    """Verifies ManifestValidator.validate_hierarchical_worker_invariants across valid and invalid states."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_validate_hierarchical_worker_invariants_method_exists(self):
        """ManifestValidator must provide validate_hierarchical_worker_invariants."""
        self.assertTrue(
            hasattr(self.validator, "validate_hierarchical_worker_invariants"),
            "ManifestValidator must implement validate_hierarchical_worker_invariants",
        )

    def test_validate_hierarchical_worker_invariants_pass_on_current_repo(self):
        """validate_hierarchical_worker_invariants returns zero errors on current valid repo."""
        scanned, errors = self.validator.validate_hierarchical_worker_invariants(REPO_ROOT)
        self.assertGreater(scanned, 0)
        self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {[e.message for e in errors]}")

    def test_validate_hierarchical_worker_invariants_accepts_str_root(self):
        """validate_hierarchical_worker_invariants accepts str or Path without TypeError."""
        scanned, errors = self.validator.validate_hierarchical_worker_invariants(str(REPO_ROOT))
        self.assertGreater(scanned, 0)
        self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {[e.message for e in errors]}")

    def test_validate_hierarchical_worker_missing_file(self):
        """Validator reports error when agents/spec-implementer.md does not exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scanned, errors = self.validator.validate_hierarchical_worker_invariants(tmppath)
            self.assertTrue(any("HIERARCHICAL_WORKER_VIOLATION" in e.category for e in errors))

    def test_validate_hierarchical_worker_malformed_frontmatter(self):
        """Validator reports error when frontmatter is malformed YAML (unclosed delimiter)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_dir = tmppath / "agents"
            agents_dir.mkdir(parents=True)
            malformed = """---
name: unclosed frontmatter
no closing delimiter
"""
            (agents_dir / "spec-implementer.md").write_text(malformed, encoding="utf-8")
            scanned, errors = self.validator.validate_hierarchical_worker_invariants(tmppath)
            self.assertTrue(any("FRONTMATTER_MALFORMED" in e.category for e in errors))

    def test_validate_hierarchical_worker_invalid_tools_type(self):
        """Validator reports error when tools is not a list (e.g. string or None)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_dir = tmppath / "agents"
            agents_dir.mkdir(parents=True)
            dummy_content = """---
name: spec-implementer
description: Test implementer
tools: invoke_subagent
---
# System Prompt
[HIER-01] bug-diagnoser Workspace: "inherit" send_message
[DEPTH-01] Level-2 prohibit spec-implementer further subagents
[HYG-01] -t --bail 1
[HYG-02] StartLine EndLine 100 lines
"""
            (agents_dir / "spec-implementer.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_hierarchical_worker_invariants(tmppath)
            self.assertTrue(any("HIERARCHICAL_TOOL_VIOLATION" in e.category for e in errors))

    def test_validate_hierarchical_worker_missing_invoke_subagent(self):
        """Validator reports error when invoke_subagent is missing from tools."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_dir = tmppath / "agents"
            agents_dir.mkdir(parents=True)
            dummy_content = """---
name: spec-implementer
description: Test implementer
tools:
  - view_file
  - run_command
---
# System Prompt
[HIER-01] bug-diagnoser Workspace: "inherit" send_message
[DEPTH-01] Level-2 prohibit spec-implementer further subagents
[HYG-01] -t --bail 1
[HYG-02] StartLine EndLine 100 lines
"""
            (agents_dir / "spec-implementer.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_hierarchical_worker_invariants(tmppath)
            self.assertTrue(any("invoke_subagent" in e.message for e in errors))

    def test_validate_hierarchical_worker_missing_depth_limit(self):
        """Validator reports error when [DEPTH-01] or depth limit is omitted."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_dir = tmppath / "agents"
            agents_dir.mkdir(parents=True)
            dummy_content = """---
name: spec-implementer
description: Test implementer
tools:
  - view_file
  - run_command
  - invoke_subagent
---
# System Prompt
[HIER-01] bug-diagnoser Workspace: "inherit" send_message
[HYG-01] -t --bail 1
[HYG-02] StartLine EndLine 100 lines
"""
            (agents_dir / "spec-implementer.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_hierarchical_worker_invariants(tmppath)
            self.assertTrue(any("DEPTH" in e.category or "Level-2" in e.message for e in errors))

    def test_validate_hierarchical_worker_missing_spec_implementer_prohibition(self):
        """Validator reports error when generic prohibition is present without prohibiting spec-implementer."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_dir = tmppath / "agents"
            agents_dir.mkdir(parents=True)
            dummy_content = """---
name: spec-implementer
description: Test implementer
tools:
  - view_file
  - run_command
  - invoke_subagent
---
# System Prompt
[HIER-01] bug-diagnoser Workspace: "inherit" send_message
[DEPTH-01] Level-2 We prohibit faulty logic. Leaf child subagents cannot spawn further subagents.
[HYG-01] -t --bail 1
[HYG-02] StartLine EndLine 100 lines
"""
            (agents_dir / "spec-implementer.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_hierarchical_worker_invariants(tmppath)
            self.assertTrue(any("prohibit spawning another spec-implementer" in e.message for e in errors))

    def test_validate_hierarchical_worker_missing_hier_delegation(self):
        """Validator reports error when [HIER-01] or bug-diagnoser delegation is omitted."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_dir = tmppath / "agents"
            agents_dir.mkdir(parents=True)
            dummy_content = """---
name: spec-implementer
description: Test implementer
tools:
  - view_file
  - run_command
  - invoke_subagent
---
# System Prompt
[DEPTH-01] Level-2 prohibit spec-implementer further subagents
[HYG-01] -t --bail 1
[HYG-02] StartLine EndLine 100 lines
"""
            (agents_dir / "spec-implementer.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_hierarchical_worker_invariants(tmppath)
            self.assertTrue(any("HIERARCHICAL" in e.category or "bug-diagnoser" in e.message for e in errors))

    def test_validate_hierarchical_worker_missing_hygiene(self):
        """Validator reports error when [HYG-01] or [HYG-02] is omitted."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_dir = tmppath / "agents"
            agents_dir.mkdir(parents=True)
            dummy_content = """---
name: spec-implementer
description: Test implementer
tools:
  - view_file
  - run_command
  - invoke_subagent
---
# System Prompt
[HIER-01] bug-diagnoser Workspace: "inherit" send_message
[DEPTH-01] Level-2 prohibit spec-implementer further subagents
"""
            (agents_dir / "spec-implementer.md").write_text(dummy_content, encoding="utf-8")
            scanned, errors = self.validator.validate_hierarchical_worker_invariants(tmppath)
            self.assertTrue(any("TERMINAL_HYGIENE" in e.category for e in errors))


if __name__ == "__main__":
    unittest.main()
