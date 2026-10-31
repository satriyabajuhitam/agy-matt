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
    ArchitectureWorkspaceError,
    ArchitectureWorkspaceResult,
    init_architecture_workspace,
    validate_workspace_contract,
    validate_workspace_paths,
    write_workspace_artifact,
)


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
