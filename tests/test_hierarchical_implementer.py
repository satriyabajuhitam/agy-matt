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


class TestPhaseBoundarySpecificationRouting(unittest.TestCase):
    """Verifies Requirement: Phase Boundary Specification Routing ([ROUT-01])."""

    def setUp(self):
        self.skill_path = REPO_ROOT / "skills" / "grill-with-docs" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/grill-with-docs/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")
        self.phase_boundaries_path = REPO_ROOT / "skills" / "ask-matt" / "references" / "PHASE-BOUNDARIES.md"
        self.assertTrue(self.phase_boundaries_path.is_file(), "skills/ask-matt/references/PHASE-BOUNDARIES.md must exist")
        self.phase_content = self.phase_boundaries_path.read_text(encoding="utf-8")

    def test_rout_01_grill_with_docs_mandates_delta_spec_for_living_specs(self):
        """[ROUT-01] Post-grilling outcomes for brownfield domains with living specs strictly mandate /to-spec --delta."""
        self.assertIn(
            "[ROUT-01]",
            self.content,
            "skills/grill-with-docs/SKILL.md must reference scenario [ROUT-01]",
        )
        self.assertIn(
            "/to-spec --delta",
            self.content,
            "skills/grill-with-docs/SKILL.md must mandate '/to-spec --delta <domain>' for living specifications",
        )
        self.assertTrue(
            "docs/specs/" in self.content or "living spec" in self.content.lower(),
            "skills/grill-with-docs/SKILL.md must reference living specifications in docs/specs/<domain>/spec.md",
        )

    def test_rout_01_grill_with_docs_prohibits_direct_shortcuts_to_implement_or_tickets(self):
        """[ROUT-01] Explicitly prohibits shortcuts directly to /implement or /to-tickets without delta spec reconciliation."""
        self.assertTrue(
            ("prohibit" in self.content.lower() or "bar" in self.content.lower() or "never" in self.content.lower())
            and ("/implement" in self.content or "/to-tickets" in self.content),
            "skills/grill-with-docs/SKILL.md must explicitly prohibit shortcuts to /implement or /to-tickets without delta spec reconciliation",
        )

    def test_rout_01_phase_boundaries_guide_reflects_delta_spec_routing(self):
        """[ROUT-01] PHASE-BOUNDARIES.md distinguishes living spec domains and directs to /to-spec --delta."""
        self.assertIn(
            "/to-spec --delta",
            self.phase_content,
            "skills/ask-matt/references/PHASE-BOUNDARIES.md must reference /to-spec --delta for living spec domains",
        )


class TestSubTriggerA3AndAdaptiveOrchestrationRules(unittest.TestCase):
    """Verifies Sub-Trigger A2 Adaptive Pipeline and Sub-Trigger A3 Hierarchical Worker Delegation."""

    def setUp(self):
        self.orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        self.orch_content = self.orch_path.read_text(encoding="utf-8")
        self.invariants_path = REPO_ROOT / "rules" / "operational-invariants.md"
        self.assertTrue(self.invariants_path.is_file(), "rules/operational-invariants.md must exist")
        self.invariants_content = self.invariants_path.read_text(encoding="utf-8")
        self.agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(self.agents_path.is_file(), "rules/AGENTS.md must exist")
        self.agents_content = self.agents_path.read_text(encoding="utf-8")

    def test_subtrigger_a2_documents_adaptive_pipeline_thresholds(self):
        """Sub-Trigger A2 documents Single-Hop Subagent Builder & Direct Execution ([ORCH-01], [ORCH-02])."""
        self.assertIn("[ORCH-01]", self.orch_content, "rules/subagent-orchestration.md must reference [ORCH-01]")
        self.assertIn("[ORCH-02]", self.orch_content, "rules/subagent-orchestration.md must reference [ORCH-02]")
        self.assertNotIn("[ORCH-03]", self.orch_content, "rules/subagent-orchestration.md must not reference [ORCH-03]")
        self.assertNotIn("--split", self.orch_content, "rules/subagent-orchestration.md must not document --split flag")
        self.assertNotIn("Stage 1A", self.orch_content, "rules/subagent-orchestration.md must not document Stage 1A")
        self.assertNotIn("Stage 1B", self.orch_content, "rules/subagent-orchestration.md must not document Stage 1B")

    def test_subtrigger_a3_documents_hierarchical_worker_delegation(self):
        """Sub-Trigger A3 documents hierarchical worker delegation to bug-diagnoser ([HIER-01])."""
        self.assertIn("Sub-Trigger A3", self.orch_content, "rules/subagent-orchestration.md must define Sub-Trigger A3")
        self.assertIn("[HIER-01]", self.orch_content, "rules/subagent-orchestration.md must reference [HIER-01]")
        self.assertIn("bug-diagnoser", self.orch_content, "rules/subagent-orchestration.md must authorize bug-diagnoser")
        self.assertIn("primary-researcher", self.orch_content, "rules/subagent-orchestration.md must authorize primary-researcher")

    def test_subtrigger_a3_documents_strict_level_2_depth_limit(self):
        """Sub-Trigger A3 documents strict Level-2 depth limit ([DEPTH-01])."""
        self.assertIn("[DEPTH-01]", self.orch_content, "rules/subagent-orchestration.md must reference [DEPTH-01]")
        self.assertIn("Level-2", self.orch_content, "rules/subagent-orchestration.md must document Level-2 depth limit")
        self.assertTrue(
            ("prohibit" in self.orch_content.lower() or "barred" in self.orch_content.lower())
            and "spec-implementer" in self.orch_content,
            "rules/subagent-orchestration.md must prohibit spawning another spec-implementer",
        )

    def test_subtrigger_a3_documents_terminal_output_hygiene(self):
        """Sub-Trigger A3 documents terminal output hygiene ([HYG-01], [HYG-02])."""
        self.assertIn("[HYG-01]", self.orch_content, "rules/subagent-orchestration.md must reference [HYG-01]")
        self.assertIn("[HYG-02]", self.orch_content, "rules/subagent-orchestration.md must reference [HYG-02]")
        self.assertIn("--bail", self.orch_content, "rules/subagent-orchestration.md must document --bail 1")
        self.assertIn("StartLine", self.orch_content, "rules/subagent-orchestration.md must document StartLine/EndLine")

    def test_operational_invariants_and_agents_md_summary_integrity(self):
        """rules/operational-invariants.md and rules/AGENTS.md reflect Sub-Trigger A3 and Adaptive Pipeline."""
        self.assertIn("Sub-Trigger A3", self.invariants_content, "rules/operational-invariants.md must reference Sub-Trigger A3")
        self.assertIn("Sub-Trigger A3", self.agents_content, "rules/AGENTS.md must reference Sub-Trigger A3")

    def test_rules_agents_md_expanded_size_limit_under_20k_bytes(self):
        """Expanded rules/AGENTS.md must remain strictly <= 20,000 bytes."""
        validator = ManifestValidator()
        size, errors = validator.validate_rule_size_limit(self.agents_path)
        self.assertLessEqual(size, 20000, f"Expanded rules size {size} bytes exceeds 20,000 bytes limit")
        self.assertEqual(len(errors), 0, f"Expected 0 rule size errors, got: {[e.message for e in errors]}")


class TestIntegrityValidatorOrchestrationRouting(unittest.TestCase):
    """Verifies ManifestValidator.validate_orchestration_routing_invariants across valid and invalid states."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_validate_orchestration_routing_invariants_method_exists(self):
        """ManifestValidator must provide validate_orchestration_routing_invariants."""
        self.assertTrue(
            hasattr(self.validator, "validate_orchestration_routing_invariants"),
            "ManifestValidator must implement validate_orchestration_routing_invariants",
        )

    def test_validate_orchestration_routing_invariants_pass_on_current_repo(self):
        """validate_orchestration_routing_invariants returns zero errors on current valid repo."""
        scanned, errors = self.validator.validate_orchestration_routing_invariants(REPO_ROOT)
        self.assertGreater(scanned, 0)
        self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {[e.message for e in errors]}")

    def test_validate_orchestration_routing_missing_grill_skill(self):
        """Validator reports error when skills/grill-with-docs/SKILL.md is missing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scanned, errors = self.validator.validate_orchestration_routing_invariants(tmppath)
            self.assertTrue(any("ROUTING_VIOLATION" in e.category and "skills/grill-with-docs/SKILL.md" in e.message for e in errors))

    def test_validate_orchestration_routing_missing_rout_01(self):
        """Validator reports error when [ROUT-01] or /to-spec --delta is missing in grill-with-docs."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "grill-with-docs"
            skill_dir.mkdir(parents=True)
            dummy_skill = """---
name: grill-with-docs
description: test
---
# Grill
Step 4: Completion
Recommend /to-spec or /to-tickets.
"""
            (skill_dir / "SKILL.md").write_text(dummy_skill, encoding="utf-8")
            scanned, errors = self.validator.validate_orchestration_routing_invariants(tmppath)
            self.assertTrue(any("ROUTING_VIOLATION" in e.category for e in errors))
            self.assertTrue(any("[ROUT-01]" in e.message for e in errors))

    def test_validate_orchestration_routing_missing_shortcut_prohibition(self):
        """Validator reports error when shortcuts to /implement or /to-tickets are not prohibited."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "grill-with-docs"
            skill_dir.mkdir(parents=True)
            dummy_skill = """---
name: grill-with-docs
description: test
---
# Grill
[ROUT-01] Recommend /to-spec --delta <domain> for docs/specs/<domain>/spec.md.
You can jump directly to /implement or /to-tickets if you wish.
"""
            (skill_dir / "SKILL.md").write_text(dummy_skill, encoding="utf-8")
            scanned, errors = self.validator.validate_orchestration_routing_invariants(tmppath)
            self.assertTrue(any("prohibit direct shortcuts" in e.message for e in errors))

    def test_validate_orchestration_routing_missing_subtrigger_a3(self):
        """Validator reports error when Sub-Trigger A3 is missing from subagent-orchestration.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "grill-with-docs"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "[ROUT-01] docs/specs/<domain>/spec.md strictly recommend /to-spec --delta <domain>. Prohibit shortcuts to /implement or /to-tickets.",
                encoding="utf-8",
            )
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            dummy_rules = """# Rules
#### Sub-Trigger A2: Single-Ticket
[ORCH-01] [ORCH-02] [ORCH-03] --split Stage 1A Stage 1B
"""
            (rules_dir / "subagent-orchestration.md").write_text(dummy_rules, encoding="utf-8")
            scanned, errors = self.validator.validate_orchestration_routing_invariants(tmppath)
            self.assertTrue(any("Sub-Trigger A3" in e.message for e in errors))

    def test_validate_orchestration_routing_missing_level2_depth_limit(self):
        """Validator reports error when Level-2 or [DEPTH-01] is omitted in subagent-orchestration.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "grill-with-docs"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "[ROUT-01] docs/specs/<domain>/spec.md strictly recommend /to-spec --delta <domain>. Prohibit shortcuts to /implement or /to-tickets.",
                encoding="utf-8",
            )
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            dummy_rules = """# Rules
#### Sub-Trigger A2: Single-Ticket
[ORCH-01] [ORCH-02] [ORCH-03] --split Stage 1A Stage 1B
#### Sub-Trigger A3: Hierarchical Worker Delegation
[HIER-01] bug-diagnoser
prohibit spawning another spec-implementer
[HYG-01] --bail 1
[HYG-02] StartLine EndLine
"""
            (rules_dir / "subagent-orchestration.md").write_text(dummy_rules, encoding="utf-8")
            scanned, errors = self.validator.validate_orchestration_routing_invariants(tmppath)
            self.assertTrue(any("DEPTH_LIMIT_VIOLATION" in e.category for e in errors))
            self.assertTrue(any("Level-2" in e.message or "[DEPTH-01]" in e.message for e in errors))

    def test_validate_orchestration_routing_missing_prohibit_spec_implementer(self):
        """Validator reports error when prohibiting spawning another spec-implementer is omitted."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "grill-with-docs"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "[ROUT-01] docs/specs/<domain>/spec.md strictly recommend /to-spec --delta <domain>. Prohibit shortcuts to /implement or /to-tickets.",
                encoding="utf-8",
            )
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            dummy_rules = """# Rules
#### Sub-Trigger A2: Single-Ticket
[ORCH-01] [ORCH-02]
#### Sub-Trigger A3: Hierarchical Worker Delegation
[HIER-01] bug-diagnoser
[DEPTH-01] Level-2 depth limit allows child specialists.
[HYG-01] --bail 1
[HYG-02] StartLine EndLine
"""
            (rules_dir / "subagent-orchestration.md").write_text(dummy_rules, encoding="utf-8")
            scanned, errors = self.validator.validate_orchestration_routing_invariants(tmppath)
            self.assertTrue(any("prohibit spawning another spec-implementer" in e.message for e in errors))

    def test_validate_orchestration_routing_missing_subtrigger_a3_in_op_invariants(self):
        """Validator reports error when operational-invariants.md lacks Sub-Trigger A3."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "grill-with-docs"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "[ROUT-01] docs/specs/<domain>/spec.md strictly recommend /to-spec --delta <domain>. Prohibit shortcuts to /implement or /to-tickets.",
                encoding="utf-8",
            )
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            valid_rules = """# Rules
#### Sub-Trigger A2: Single-Ticket
[ORCH-01] [ORCH-02]
#### Sub-Trigger A3: Hierarchical Worker Delegation
[HIER-01] bug-diagnoser
[DEPTH-01] Level-2 depth limit strictly prohibits spawning another spec-implementer.
[HYG-01] --bail 1
[HYG-02] StartLine EndLine
"""
            (rules_dir / "subagent-orchestration.md").write_text(valid_rules, encoding="utf-8")
            (rules_dir / "operational-invariants.md").write_text("# Operational Invariants\nNo subtrigger reference\n", encoding="utf-8")
            scanned, errors = self.validator.validate_orchestration_routing_invariants(tmppath)
            self.assertTrue(any("operational-invariants.md" in e.message and "Sub-Trigger A3" in e.message for e in errors))

    def test_validate_orchestration_routing_missing_subtrigger_a3_in_agents_composer(self):
        """Validator reports error when AGENTS.md lacks Sub-Trigger A3 summary."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "grill-with-docs"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "[ROUT-01] docs/specs/<domain>/spec.md strictly recommend /to-spec --delta <domain>. Prohibit shortcuts to /implement or /to-tickets.",
                encoding="utf-8",
            )
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            valid_rules = """# Rules
#### Sub-Trigger A2: Single-Ticket
[ORCH-01] [ORCH-02]
#### Sub-Trigger A3: Hierarchical Worker Delegation
[HIER-01] bug-diagnoser
[DEPTH-01] Level-2 depth limit strictly prohibits spawning another spec-implementer.
[HYG-01] --bail 1
[HYG-02] StartLine EndLine
"""
            (rules_dir / "subagent-orchestration.md").write_text(valid_rules, encoding="utf-8")
            (rules_dir / "AGENTS.md").write_text("# Master Composer\nLegacy summary\n", encoding="utf-8")
            scanned, errors = self.validator.validate_orchestration_routing_invariants(tmppath)
            self.assertTrue(any("AGENTS.md" in e.message and "Sub-Trigger A3" in e.message for e in errors))

    def test_validate_orchestration_routing_detects_obsolete_stage_1a(self):
        """Validator reports error when obsolete Stage 1A is present in subagent-orchestration.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "grill-with-docs"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "[ROUT-01] docs/specs/<domain>/spec.md strictly recommend /to-spec --delta <domain>. Prohibit shortcuts to /implement or /to-tickets.",
                encoding="utf-8",
            )
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            obsolete_rules = """# Rules
#### Sub-Trigger A2: Single-Ticket
[ORCH-01] [ORCH-02]
Stage 1A Red Worker
#### Sub-Trigger A3: Hierarchical Worker Delegation
[HIER-01] bug-diagnoser
[DEPTH-01] Level-2 depth limit strictly prohibits spawning another spec-implementer.
[HYG-01] --bail 1
[HYG-02] StartLine EndLine
"""
            (rules_dir / "subagent-orchestration.md").write_text(obsolete_rules, encoding="utf-8")
            (rules_dir / "operational-invariants.md").write_text("# Operational Invariants\nSub-Trigger A3\n", encoding="utf-8")
            (rules_dir / "AGENTS.md").write_text("# Master Composer\nSub-Trigger A3\n", encoding="utf-8")
            scanned, errors = self.validator.validate_orchestration_routing_invariants(tmppath)
            self.assertTrue(any("obsolete Stage 1A" in e.message for e in errors))

    def test_validate_orchestration_routing_detects_obsolete_split_flag(self):
        """Validator reports error when obsolete --split flag is present in subagent-orchestration.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "grill-with-docs"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "[ROUT-01] docs/specs/<domain>/spec.md strictly recommend /to-spec --delta <domain>. Prohibit shortcuts to /implement or /to-tickets.",
                encoding="utf-8",
            )
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            obsolete_rules = """# Rules
#### Sub-Trigger A2: Single-Ticket
[ORCH-01] [ORCH-02]
--split flag
#### Sub-Trigger A3: Hierarchical Worker Delegation
[HIER-01] bug-diagnoser
[DEPTH-01] Level-2 depth limit strictly prohibits spawning another spec-implementer.
[HYG-01] --bail 1
[HYG-02] StartLine EndLine
"""
            (rules_dir / "subagent-orchestration.md").write_text(obsolete_rules, encoding="utf-8")
            (rules_dir / "operational-invariants.md").write_text("# Operational Invariants\nSub-Trigger A3\n", encoding="utf-8")
            (rules_dir / "AGENTS.md").write_text("# Master Composer\nSub-Trigger A3\n", encoding="utf-8")
            scanned, errors = self.validator.validate_orchestration_routing_invariants(tmppath)
            self.assertTrue(any("obsolete --split flag" in e.message for e in errors))


if __name__ == "__main__":
    unittest.main()


