#!/usr/bin/env python3
"""
tests/test_architecture_swarm.py
Unit test suite for Track 39 / Ticket 01: Greenfield Test Suite & Architecture Workspace Validator.
Validates scenarios [DISK-01] and [DISK-03] in .scratch/boost-swarm-architecture/spec.md,
ADR 0039, and scripts/internal/verify_architecture_workspace.py.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_architecture_workspace import (
    ARCHETYPE_VARIANT_A,
    ARCHETYPE_VARIANT_B,
    ARCHETYPE_VARIANT_C,
    ArchitectureWorkspaceError,
    ArchitectureWorkspaceResult,
    build_stage1_design_explorer_brief,
    init_architecture_workspace,
    validate_ephemeral_conversation_isolation,
    validate_workspace_contract,
    validate_workspace_paths,
    write_workspace_artifact,
)


class TestSWARMThreeStageArchitecturePipeline(unittest.TestCase):
    """
    Test suite validating the Three-Stage Ephemeral Architecture Swarm Pipeline ([SWARM-01], [SWARM-02]).
    Enforces parallel multi-archetype exploration (Stage 1), ephemeral context isolation ([EPHM-02]),
    and end-to-end swarm pipeline seam verification.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_swarm_pipeline_")
        self.repo_root = Path(self.temp_dir).resolve()
        self.skill_path = REPO_ROOT / "skills" / "improve-codebase-architecture" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/improve-codebase-architecture/SKILL.md must exist")
        self.skill_content = self.skill_path.read_text(encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_SWARM_01_multi_archetype_parallel_generation(self) -> None:
        """
        [SWARM-01]: GIVEN a module boundary selected for architectural deepening,
        WHEN the coordinator initiates Stage 1 of the Design It Twice swarm,
        THEN the coordinator dispatches 2 to 3 ephemeral design-explorer subagents concurrently (Workspace: 'inherit', Model: 'pro'),
        AND each subagent receives an explicit, contrasting Archetypal Design Brief (Variant A, B, C),
        AND each worker independently explores the problem space without seeing rival briefs,
        AND each worker persists a complete self-contained interface proposal to .scratch/architecture/<module-slug>/proposals/variant-[a|b|c].md.
        """
        content = self.skill_content

        # Verifies skill markdown contains [SWARM-01] and required invariants
        self.assertIn("[SWARM-01]", content)
        self.assertIn("Pipeline Coordinator", content)
        self.assertRegex(content, r"(?i)zero\s+monolithic\s+architecture|monolithic\s+interface\s+drafting.*?prohibited")
        self.assertIn("design-explorer", content)
        self.assertRegex(content, r'(?:\*\*)?Model(?:\*\*)?:\s*[`"]*pro[`"]*')
        self.assertRegex(content, r'(?:\*\*)?Workspace(?:\*\*)?:\s*[`"]*inherit[`"]*')

        # Multi-archetype contrasting briefs
        self.assertIn("Variant A", content)
        self.assertRegex(content, r"(?i)minimalist\s+deep\s+module")
        self.assertIn("Variant B", content)
        self.assertRegex(content, r"(?i)extensible\s+builder|composable\s+pipeline")
        self.assertIn("Variant C", content)
        self.assertRegex(content, r"(?i)common-path\s+zero-config")

        # Independent exploration and output file path
        self.assertRegex(content, r"(?i)without\s+seeing\s+rival\s+briefs|independently\s+explores")
        self.assertRegex(content, r"\.scratch/architecture/<module-slug>/proposals/variant-\[a\|b\|c\]\.md|\.scratch/architecture/.*?/proposals/variant-")

        # Programmatic helper verification: build_stage1_design_explorer_brief
        module_slug = "auth-session-manager"
        init_architecture_workspace(self.repo_root, module_slug)

        brief_a = build_stage1_design_explorer_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
            archetype=ARCHETYPE_VARIANT_A,
            module_path="src/auth/session.ts",
        )
        brief_b = build_stage1_design_explorer_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
            archetype=ARCHETYPE_VARIANT_B,
            module_path="src/auth/session.ts",
        )
        brief_c = build_stage1_design_explorer_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
            archetype=ARCHETYPE_VARIANT_C,
            module_path="src/auth/session.ts",
        )

        # Invocations must target design-explorer with pro model and inherit workspace
        for brief in [brief_a, brief_b, brief_c]:
            self.assertEqual(brief["TypeName"], "design-explorer")
            self.assertEqual(brief["Model"], "pro")
            self.assertEqual(brief["Workspace"], "inherit")
            self.assertEqual(brief["Role"], "Architectural Design Explorer")
            self.assertIn("<role_and_objective>", brief["prompt"])
            self.assertIn("<context_pointers>", brief["prompt"])
            self.assertIn("<architectural_seam>", brief["prompt"])
            self.assertIn("<verification_gate>", brief["prompt"])
            self.assertIn("<strict_guardrails>", brief["prompt"])
            self.assertIn("<completion_protocol>", brief["prompt"])

        # Targeted output paths
        self.assertTrue(brief_a["target_proposal_path"].endswith("variant-a.md"))
        self.assertTrue(brief_b["target_proposal_path"].endswith("variant-b.md"))
        self.assertTrue(brief_c["target_proposal_path"].endswith("variant-c.md"))

        # Contrasting archetypes without rival brief contamination
        self.assertIn("Minimalist Deep Module", brief_a["prompt"])
        self.assertNotIn("Extensible Builder", brief_a["prompt"])
        self.assertIn("Extensible Builder", brief_b["prompt"])
        self.assertNotIn("Minimalist Deep Module", brief_b["prompt"])
        self.assertIn("Common-Path Zero-Config", brief_c["prompt"])

        # Invalid archetype rejection
        with self.assertRaises(ArchitectureWorkspaceError):
            build_stage1_design_explorer_brief(
                repo_root=self.repo_root,
                module_slug=module_slug,
                archetype="unknown-variant",
            )

    def test_SWARM_02_ephemeral_context_isolation_and_clean_conversation_boundaries(self) -> None:
        """
        [SWARM-02]: GIVEN Stage 1 workers have completed their proposal writes,
        WHEN the coordinator advances to Stage 2 (Adversarial Cross-Examination) and Stage 3 (Synthesis),
        THEN each stage dispatches fresh subagent instances with clean context windows (0 prior tokens),
        AND subagent conversation IDs from Stage 1 are strictly prohibited from being reused via send_message in subsequent stages ([EPHM-02]),
        AND the primary coordinator chat context remains lean (< 15,000 tokens), preventing Antigravity auto-compaction amnesia.
        """
        content = self.skill_content

        # Verifies skill markdown contains [SWARM-02] and isolation invariants
        self.assertIn("[SWARM-02]", content)
        self.assertIn("[EPHM-02]", content)
        self.assertRegex(content, r"(?i)fresh\s+subagent\s+instances|clean\s+context\s+windows|0\s+prior\s+tokens")
        self.assertRegex(content, r"(?i)strictly\s+prohibited\s+from\s+being\s+reused|conversation\s+id\s+reuse\s+prohibited")
        self.assertRegex(content, r"(?i)15,?000\s+tokens|lean\s+context\s+window")

        # Programmatic helper verification: validate_ephemeral_conversation_isolation
        # Clean execution across 3 stages
        valid_stages = {
            1: ["conv-stage1-worker-a", "conv-stage1-worker-b", "conv-stage1-worker-c"],
            2: ["conv-stage2-critique-ab", "conv-stage2-critique-bc"],
            3: ["conv-stage3-synthesis"],
        }
        self.assertTrue(validate_ephemeral_conversation_isolation(valid_stages))

        # Reusing a Stage 1 conversation ID in Stage 2 must be rejected with ArchitectureWorkspaceError
        reused_in_stage2 = {
            1: ["conv-worker-alpha", "conv-worker-beta"],
            2: ["conv-worker-alpha", "conv-worker-gamma"],  # Reused conv-worker-alpha
            3: ["conv-worker-delta"],
        }
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_stage2:
            validate_ephemeral_conversation_isolation(reused_in_stage2)
        self.assertIn("[EPHM-02]", str(ctx_stage2.exception))
        self.assertIn("conv-worker-alpha", str(ctx_stage2.exception))

        # Reusing a Stage 1 conversation ID in Stage 3 must be rejected with ArchitectureWorkspaceError
        reused_in_stage3 = {
            1: ["conv-worker-1", "conv-worker-2"],
            2: ["conv-worker-3"],
            3: ["conv-worker-1"],  # Reused conv-worker-1
        }
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_stage3:
            validate_ephemeral_conversation_isolation(reused_in_stage3)
        self.assertIn("[EPHM-02]", str(ctx_stage3.exception))
        self.assertIn("conv-worker-1", str(ctx_stage3.exception))

        # Reusing a Stage 2 conversation ID in Stage 3 must also be rejected
        reused_stage2_in_3 = {
            1: ["conv-w1", "conv-w2"],
            2: ["conv-w3"],
            3: ["conv-w3"],  # Reused conv-w3
        }
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_stage23:
            validate_ephemeral_conversation_isolation(reused_stage2_in_3)
        self.assertIn("[EPHM-02]", str(ctx_stage23.exception))

    def test_three_stage_swarm_pipeline(self) -> None:
        """
        Target Seam Seam-Binding: tests/test_architecture_swarm.py#test_three_stage_swarm_pipeline.
        Exercises the Three-Stage Ephemeral Architecture Swarm Pipeline end-to-end across [SWARM-01] and [SWARM-02].
        """
        module_slug = "order-intake-pipeline"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Stage 1: Generate briefs and persist proposals to disk
        brief_a = build_stage1_design_explorer_brief(self.repo_root, module_slug, ARCHETYPE_VARIANT_A)
        brief_b = build_stage1_design_explorer_brief(self.repo_root, module_slug, ARCHETYPE_VARIANT_B)
        brief_c = build_stage1_design_explorer_brief(self.repo_root, module_slug, ARCHETYPE_VARIANT_C)

        write_workspace_artifact(self.repo_root, module_slug, "proposals/variant-a.md", "# Variant A Proposal")
        write_workspace_artifact(self.repo_root, module_slug, "proposals/variant-b.md", "# Variant B Proposal")
        write_workspace_artifact(self.repo_root, module_slug, "proposals/variant-c.md", "# Variant C Proposal")

        # Stage 2: Cross-examination critiques written to disk
        write_workspace_artifact(self.repo_root, module_slug, "critiques/critique-variant-a-vs-b.md", "# Critique A vs B")
        write_workspace_artifact(self.repo_root, module_slug, "critiques/critique-variant-b-vs-c.md", "# Critique B vs C")

        # Stage 3: Synthesis artifacts written to disk
        write_workspace_artifact(self.repo_root, module_slug, "debate-matrix.md", "# Debate Matrix")
        write_workspace_artifact(self.repo_root, module_slug, "migration-assessment.md", "# Migration Assessment")
        write_workspace_artifact(self.repo_root, module_slug, "report.html", "<html>Report</html>")

        # Verify ephemeral conversation isolation across 3 distinct stages
        conversation_topology = {
            1: ["conv-stage1-a", "conv-stage1-b", "conv-stage1-c"],
            2: ["conv-stage2-critique-ab", "conv-stage2-critique-bc"],
            3: ["conv-stage3-synth"],
        }
        self.assertTrue(validate_ephemeral_conversation_isolation(conversation_topology))

        # Verify workspace contract holds
        contract_result = validate_workspace_contract(self.repo_root, module_slug)
        self.assertTrue(contract_result.is_valid, f"Contract should be valid, got errors: {contract_result.errors}")


class TestDISKArchitectureWorkspaceContract(unittest.TestCase):
    """
    Test cases validating the Architecture Workspace Contract on disk ([DISK-01], [DISK-03]).
    Ensures directory encapsulation under .scratch/architecture/<module-slug>/,
    prohibits repository root or source tree contamination, and enforces Brain UI write deprecation.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_arch_ws_")
        self.repo_root = Path(self.temp_dir).resolve()
        (self.repo_root / "src").mkdir(parents=True, exist_ok=True)
        self.app_data_dir = self.repo_root / "app_data"
        (self.app_data_dir / "brain" / "conv-arch-01").mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_disk_01_workspace_initialization_directory_structure(self) -> None:
        """
        [DISK-01]: GIVEN a module identified by slug <module-slug>,
        WHEN the Design It Twice swarm initializes,
        THEN the engine creates directory .scratch/architecture/<module-slug>/ with subdirectories proposals/ and critiques/.
        """
        module_slug = "auth-session-manager"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)

        expected_ws = self.repo_root / ".scratch" / "architecture" / module_slug
        self.assertTrue(expected_ws.is_dir(), "Workspace directory must be created")
        self.assertEqual(ws_paths["workspace"], expected_ws)

        proposals_dir = expected_ws / "proposals"
        critiques_dir = expected_ws / "critiques"
        self.assertTrue(proposals_dir.is_dir(), "proposals/ subdirectory must exist")
        self.assertTrue(critiques_dir.is_dir(), "critiques/ subdirectory must exist")
        self.assertEqual(ws_paths["proposals"], proposals_dir)
        self.assertEqual(ws_paths["critiques"], critiques_dir)

    def test_disk_01_stage_artifacts_contract_and_paths(self) -> None:
        """
        [DISK-01]: Stage 1 variant proposals write to proposals/variant-[a|b|c].md,
        Stage 2 cross-critiques write to critiques/critique-[rival-pair].md,
        Stage 3 outputs debate-matrix.md, migration-assessment.md, and report.html within the workspace.
        """
        module_slug = "order-intake-pipeline"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Write Stage 1 variant proposals
        stage1_files = [
            ws_dir / "proposals" / "variant-a.md",
            ws_dir / "proposals" / "variant-b.md",
            ws_dir / "proposals" / "variant-c.md",
        ]
        for f in stage1_files:
            f.write_text(f"# Proposal {f.name}\nInterface definition.", encoding="utf-8")

        # Write Stage 2 critiques
        stage2_files = [
            ws_dir / "critiques" / "critique-variant-a-vs-b.md",
            ws_dir / "critiques" / "critique-variant-b-vs-c.md",
        ]
        for f in stage2_files:
            f.write_text(f"# Critique {f.name}\nAdversarial evaluation.", encoding="utf-8")

        # Write Stage 3 synthesis artifacts
        stage3_files = [
            ws_dir / "debate-matrix.md",
            ws_dir / "migration-assessment.md",
            ws_dir / "report.html",
        ]
        for f in stage3_files:
            f.write_text(f"<!-- {f.name} -->\nContent", encoding="utf-8")

        all_artifacts = stage1_files + stage2_files + stage3_files
        result = validate_workspace_contract(self.repo_root, module_slug, paths_or_artifacts=all_artifacts)
        self.assertTrue(result.is_valid, f"Workspace contract should be valid, errors: {result.errors}")
        self.assertEqual(len(result.errors), 0)

    def test_disk_01_prohibits_repository_root_or_source_tree_writes(self) -> None:
        """
        [DISK-01]: Prohibits intermediate scratch files, raw AST dumps, or architecture notes
        from being written to the repository root or source tree.
        """
        module_slug = "payment-gateway"
        init_architecture_workspace(self.repo_root, module_slug)

        # Attempt to validate a file in repo root
        root_leak = self.repo_root / "temp_dump.ast"
        root_leak.write_text("ast dump", encoding="utf-8")

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_root:
            validate_workspace_paths(self.repo_root, module_slug, [root_leak])
        self.assertIn("root", str(ctx_root.exception).lower())

        # Attempt to validate a file in source tree (src/)
        src_leak = self.repo_root / "src" / "scratch_notes.md"
        src_leak.write_text("notes", encoding="utf-8")

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_src:
            validate_workspace_paths(self.repo_root, module_slug, [src_leak])
        self.assertIn("source", str(ctx_src.exception).lower())

    def test_disk_01_validate_workspace_contract_fails_when_leaks_exist(self) -> None:
        """
        [DISK-01]: validate_workspace_contract reports invalid status if any path leaks outside workspace.
        """
        module_slug = "notification-hub"
        init_architecture_workspace(self.repo_root, module_slug)

        leak_path = self.repo_root / "src" / "leaked_variant.md"
        leak_path.write_text("leaked", encoding="utf-8")

        result = validate_workspace_contract(self.repo_root, module_slug, paths_or_artifacts=[leak_path])
        self.assertFalse(result.is_valid)
        self.assertTrue(any("source" in err.lower() or "outside" in err.lower() for err in result.errors))

    def test_disk_03_brain_ui_artifact_write_deprecation(self) -> None:
        """
        [DISK-03]: GIVEN the execution of Stage 1, Stage 2, or Stage 3 workers,
        WHEN architecture proposals, debate matrices, or HTML reports are authored,
        THEN the engine strictly avoids writing UI markdown artifacts to <appDataDir>/brain/
        conforming to ADR 0035 deprecation rules, AND the filesystem on disk serves as the sole authoritative source of truth.
        """
        module_slug = "telemetry-collector"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Write valid workspace files
        (ws_dir / "debate-matrix.md").write_text("# Matrix", encoding="utf-8")

        # Simulate empty brain dir - contract must pass
        conv_brain_dir = self.app_data_dir / "brain" / "conv-arch-01"
        self.assertEqual(list(conv_brain_dir.iterdir()), [])

        result = validate_workspace_contract(
            self.repo_root,
            module_slug,
            app_data_dir=self.app_data_dir,
        )
        self.assertTrue(result.is_valid)

        # Now simulate an illegal Brain UI markdown artifact write
        illegal_brain_artifact = conv_brain_dir / "debate-matrix.md"
        illegal_brain_artifact.write_text("# Leaked into Brain UI", encoding="utf-8")

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_brain:
            validate_workspace_contract(
                self.repo_root,
                module_slug,
                app_data_dir=self.app_data_dir,
            )
        self.assertIn("brain", str(ctx_brain.exception).lower())
        self.assertIn("adr 0035", str(ctx_brain.exception).lower())

    def test_disk_03_write_workspace_artifact_helper_enforces_disk_only(self) -> None:
        """
        [DISK-03]: write_workspace_artifact safely writes to .scratch/architecture/<module-slug>/
        and asserts zero leakage to <appDataDir>/brain/.
        """
        module_slug = "auth-router"
        init_architecture_workspace(self.repo_root, module_slug)

        conv_brain_dir = self.app_data_dir / "brain" / "conv-arch-01"

        # Author an artifact via helper
        written_path = write_workspace_artifact(
            self.repo_root,
            module_slug,
            relative_path="proposals/variant-a.md",
            content="# Variant A Interface\nexport interface Router {}",
            app_data_dir=self.app_data_dir,
        )

        expected_path = self.repo_root / ".scratch" / "architecture" / module_slug / "proposals" / "variant-a.md"
        self.assertEqual(written_path, expected_path)
        self.assertTrue(expected_path.is_file())
        self.assertIn("Variant A", expected_path.read_text(encoding="utf-8"))

        # Confirm zero writes to Brain directory
        self.assertEqual(list(conv_brain_dir.iterdir()), [], "Brain directory must remain completely empty")

    def test_disk_01_invalid_slug_path_traversal_rejection(self) -> None:
        """
        [DISK-01]: Path traversal attacks or invalid module slugs must be rejected with ArchitectureWorkspaceError.
        """
        invalid_slugs = [
            "../../escape",
            "../bad",
            "/absolute/path",
            "",
            "   ",
            "module/with/subdirs",
        ]
        for bad_slug in invalid_slugs:
            with self.assertRaises(ArchitectureWorkspaceError, msg=f"Should reject slug: {bad_slug!r}"):
                init_architecture_workspace(self.repo_root, bad_slug)

            with self.assertRaises(ArchitectureWorkspaceError, msg=f"Should reject slug: {bad_slug!r}"):
                validate_workspace_contract(self.repo_root, bad_slug)

    def test_workspace_initialization(self) -> None:
        """
        Target Seam Seam-Binding: tests/test_architecture_swarm.py#test_workspace_initialization.
        Exercises public initialization seam directly.
        """
        module_slug = "seam-test-module"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        self.assertTrue(ws_paths["workspace"].is_dir())
        self.assertTrue(ws_paths["proposals"].is_dir())
        self.assertTrue(ws_paths["critiques"].is_dir())

    def test_disk_01_cli_runner_success_and_failure(self) -> None:
        """
        [DISK-01]: CLI main() validates workspace contract from command line.
        """
        from scripts.internal.verify_architecture_workspace import main

        module_slug = "cli-test-module"
        init_architecture_workspace(self.repo_root, module_slug)

        # Successful CLI verification
        exit_code_ok = main(["--root", str(self.repo_root), "--module-slug", module_slug])
        self.assertEqual(exit_code_ok, 0)

        # Failure on non-existent workspace
        exit_code_err = main(["--root", str(self.repo_root), "--module-slug", "non-existent-module"])
        self.assertEqual(exit_code_err, 1)

    def test_disk_01_and_disk_03_in_spec_and_adr(self) -> None:
        """
        Verifies [DISK-01] and [DISK-03] requirements are documented in spec and ADR 0039.
        """
        spec_path = REPO_ROOT / ".scratch" / "boost-swarm-architecture" / "spec.md"
        self.assertTrue(spec_path.is_file())
        spec_text = spec_path.read_text(encoding="utf-8")
        self.assertIn("[DISK-01]", spec_text)
        self.assertIn("[DISK-03]", spec_text)
        self.assertIn(".scratch/architecture/<module-slug>/", spec_text)

        adr_path = REPO_ROOT / "docs" / "adr" / "0039-multi-perspective-design-it-twice-architecture-swarm.md"
        self.assertTrue(adr_path.is_file())
        adr_text = adr_path.read_text(encoding="utf-8")
        self.assertIn("Architecture Workspace Contract", adr_text)
        self.assertIn(".scratch/architecture/<module-slug>/", adr_text)


if __name__ == "__main__":
    unittest.main()
