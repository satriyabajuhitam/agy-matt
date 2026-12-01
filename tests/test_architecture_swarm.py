#!/usr/bin/env python3
"""
tests/test_architecture_swarm.py
Behavioral and contract tests for scripts/internal/verify_architecture_workspace.py.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import get_type_hints

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_architecture_workspace import (
    ArchitectureWorkspaceError,
    ArchitectureWorkspaceResult,
    DoubleVerificationResult,
    DownstreamRouteRecommendation,
    ROUTE_BROWNFIELD_DELTA,
    ROUTE_GREENFIELD_SPEC,
    ROUTE_STANDALONE_IMPLEMENT,
    WorkspaceConcurrencyResult,
    WorkspaceInitResult,
    acquire_workspace_lock,
    check_typescript_syntax,
    evict_stale_workspace,
    execute_double_verification_gate,
    init_architecture_workspace,
    main,
    release_workspace_lock,
    resolve_downstream_route,
    validate_workspace_concurrency,
    validate_workspace_contract,
    validate_workspace_paths,
    verify_tier1_artifacts,
    verify_tier2_interfaces,
    verify_tier3_depth_and_deletion,
    workspace_lock,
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
        self.assertIn("outside", str(ctx_root.exception).lower())

        # Attempt to validate a file in source tree (src/)
        src_leak = self.repo_root / "src" / "scratch_notes.md"
        src_leak.write_text("notes", encoding="utf-8")

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_src:
            validate_workspace_paths(self.repo_root, module_slug, [src_leak])
        self.assertIn("outside", str(ctx_src.exception).lower())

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

    def test_disk_03_write_workspace_artifact_helper_enforces_disk_only(self) -> None:
        """[DISK-03]: write_workspace_artifact safely writes inside .scratch/architecture/<module-slug>/ and rejects traversal."""
        module_slug = "auth-router"
        init_architecture_workspace(self.repo_root, module_slug)

        written_path = write_workspace_artifact(
            self.repo_root,
            module_slug,
            relative_path="proposals/variant-a.md",
            content="# Variant A Interface\nexport interface Router {}",
        )

        expected_path = self.repo_root / ".scratch" / "architecture" / module_slug / "proposals" / "variant-a.md"
        self.assertEqual(written_path, expected_path)
        self.assertTrue(expected_path.is_file())
        self.assertIn("Variant A", expected_path.read_text(encoding="utf-8"))

        with self.assertRaises(ArchitectureWorkspaceError):
            write_workspace_artifact(self.repo_root, module_slug, relative_path="../../escape.md", content="bad")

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


class TestERR_DISKArchitectureWorkspaceConcurrency(unittest.TestCase):
    """
    Test suite validating Architecture Workspace Contract & Lock Concurrency Protection
    ([ERR-DISK-01], [ERR-DISK-03]).
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_arch_concurrency_")
        self.repo_root = Path(self.temp_dir).resolve()
        (self.repo_root / "src").mkdir(parents=True, exist_ok=True)
        self.skill_path = REPO_ROOT / "skills" / "improve-codebase-architecture" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file())
        self.skill_content = self.skill_path.read_text(encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_workspace_concurrency_and_locks(self) -> None:
        """
        Target Seam Seam-Binding: tests/test_architecture_swarm.py#test_workspace_concurrency_and_locks.
        Validates [ERR-DISK-03] concurrency contention detection, active lock rejection with exit code 1,
        and lock release / lifecycle.
        """
        module_slug = "order-processing-engine"
        init_architecture_workspace(self.repo_root, module_slug)

        # 1. Acquire workspace lock
        lock_file = acquire_workspace_lock(self.repo_root, module_slug)
        self.assertTrue(lock_file.is_file(), ".lock file must exist after acquisition")

        lock_data = json.loads(lock_file.read_text(encoding="utf-8"))
        self.assertIn("pid", lock_data)
        self.assertIn("timestamp", lock_data)
        self.assertEqual(lock_data["module_slug"], module_slug)

        # 2. Concurrency collision: A second process/caller attempts validation/initiation
        simulated_other_pid = os.getpid() + 9999
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_conflict:
            validate_workspace_concurrency(
                self.repo_root,
                module_slug,
                current_pid=simulated_other_pid,
            )
        self.assertEqual(ctx_conflict.exception.exit_code, 1)
        self.assertIn("concurrency conflict", str(ctx_conflict.exception).lower())
        self.assertIn(str(lock_data["pid"]), str(ctx_conflict.exception))

        # 3. Concurrent initialization is also rejected with exit code 1
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_init:
            init_architecture_workspace(
                self.repo_root,
                module_slug,
                current_pid=simulated_other_pid,
            )
        self.assertEqual(ctx_init.exception.exit_code, 1)

        # 4. Release lock cleanly
        released = release_workspace_lock(self.repo_root, module_slug)
        self.assertTrue(released)
        self.assertFalse(lock_file.is_file())

        # 5. Subsequent concurrency check passes after release
        status = validate_workspace_concurrency(self.repo_root, module_slug)
        self.assertFalse(status["active"])

    def test_ERR_DISK_01_stale_workspace_cache_eviction(self) -> None:
        """
        [ERR-DISK-01]: GIVEN an existing directory .scratch/architecture/<module-slug>/ from a previous aborted or completed run,
        WHEN a new architecture swarm is launched for the same <module-slug>,
        THEN the engine archives or evicts stale workspace contents cleanly prior to Stage 1 dispatch,
        AND no residual proposal files from prior runs leak into current cross-examination critiques,
        AND the initialization logs clean eviction of prior artifacts.
        """
        module_slug = "auth-session-cache"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Populate with stale artifacts from a prior run
        stale_proposal_1 = ws_dir / "proposals" / "variant-old.md"
        stale_proposal_2 = ws_dir / "proposals" / "variant-a.md"
        stale_critique = ws_dir / "critiques" / "critique-stale.md"
        stale_matrix = ws_dir / "debate-matrix.md"
        stale_report = ws_dir / "report.html"
        stale_notes = ws_dir / "stale_notes.txt"

        for f in [stale_proposal_1, stale_proposal_2, stale_critique, stale_matrix, stale_report, stale_notes]:
            f.write_text("prior aborted run data", encoding="utf-8")

        # Re-initialize workspace (simulating new swarm launch for same module slug)
        new_ws = init_architecture_workspace(self.repo_root, module_slug, evict_stale=True)
        self.assertIn("evicted_files", new_ws)
        evicted_names = [p.name for p in new_ws["evicted_files"]]
        self.assertIn("variant-old.md", evicted_names)
        self.assertIn("critique-stale.md", evicted_names)
        self.assertIn("debate-matrix.md", evicted_names)
        self.assertIn("report.html", evicted_names)

        # Proposals and critiques directories must now be clean
        self.assertEqual(list((ws_dir / "proposals").iterdir()), [])
        self.assertEqual(list((ws_dir / "critiques").iterdir()), [])
        self.assertFalse(stale_matrix.exists())
        self.assertFalse(stale_report.exists())

    def test_ERR_DISK_03_active_pid_concurrency_collision_rejection(self) -> None:
        """
        [ERR-DISK-03]: Active PID in .lock file must trigger concurrency collision error with exit code 1.
        """
        module_slug = "payment-router"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Write active lock with current active PID
        active_lock_path = ws_dir / ".lock"
        active_lock_path.write_text(
            json.dumps({
                "pid": os.getpid(),
                "timestamp": time.time(),
                "created_at": datetime.now(timezone.utc).isoformat(),
                "module_slug": module_slug,
                "ttl_seconds": 3600,
            }),
            encoding="utf-8",
        )

        simulated_second_caller_pid = os.getpid() + 12345
        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            validate_workspace_concurrency(
                self.repo_root,
                module_slug,
                current_pid=simulated_second_caller_pid,
            )
        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn("concurrency conflict", str(ctx.exception).lower())

    def test_ERR_DISK_03_unexpired_timestamp_concurrency_collision_rejection(self) -> None:
        """
        [ERR-DISK-03]: Unexpired lock timestamp triggers collision rejection even if PID is not active.
        """
        module_slug = "user-profile-sync"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Write lock with simulated non-existent PID but unexpired timestamp (created 5 seconds ago)
        dead_pid = 99999999
        active_lock_path = ws_dir / ".lock"
        active_lock_path.write_text(
            json.dumps({
                "pid": dead_pid,
                "timestamp": time.time() - 5.0,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "module_slug": module_slug,
                "ttl_seconds": 3600,
            }),
            encoding="utf-8",
        )

        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            validate_workspace_concurrency(
                self.repo_root,
                module_slug,
                current_pid=os.getpid(),
                lock_timeout_seconds=3600.0,
            )
        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn("concurrency conflict", str(ctx.exception).lower())

    def test_ERR_DISK_03_stale_lock_reclamation(self) -> None:
        """
        [ERR-DISK-03]: Dead PID AND expired timestamp constitutes a stale lock that is safely reclaimed.
        """
        module_slug = "inventory-ledger"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Write stale lock: dead PID and expired timestamp (created 7200 seconds ago, ttl=3600)
        dead_pid = 99999999
        stale_lock_path = ws_dir / ".lock"
        stale_lock_path.write_text(
            json.dumps({
                "pid": dead_pid,
                "timestamp": time.time() - 7200.0,
                "created_at": (datetime.now(timezone.utc) - timedelta(seconds=7200)).isoformat(),
                "module_slug": module_slug,
                "ttl_seconds": 3600,
            }),
            encoding="utf-8",
        )

        status = validate_workspace_concurrency(
            self.repo_root,
            module_slug,
            current_pid=os.getpid(),
            lock_timeout_seconds=3600.0,
            reclaim_stale=True,
        )
        self.assertTrue(status.get("stale_reclaimed", False))
        self.assertFalse(stale_lock_path.exists())

    def test_ERR_DISK_03_workspace_lock_context_manager(self) -> None:
        """
        [ERR-DISK-03]: workspace_lock context manager guarantees safe acquisition and release.
        """
        module_slug = "checkout-flow"
        init_architecture_workspace(self.repo_root, module_slug)

        lock_path = self.repo_root / ".scratch" / "architecture" / module_slug / ".lock"
        self.assertFalse(lock_path.exists())

        with workspace_lock(self.repo_root, module_slug) as acquired_lock:
            self.assertTrue(acquired_lock.is_file())
            self.assertEqual(acquired_lock, lock_path)

        self.assertFalse(lock_path.exists(), "Lock must be released upon exiting context")

    def test_ERR_DISK_01_and_03_in_skill_markdown(self) -> None:
        """Verifies [ERR-DISK-01] and [ERR-DISK-03] requirements are codified in SKILL.md and SWARM-PIPELINE.md."""
        pipeline_ref = (REPO_ROOT / "skills" / "improve-codebase-architecture" / "references" / "SWARM-PIPELINE.md").read_text(encoding="utf-8")
        combined = self.skill_content + "\n" + pipeline_ref
        self.assertIn("[ERR-DISK-01]", combined)
        self.assertIn("[ERR-DISK-03]", combined)
        self.assertIn("evict", combined.lower())
        self.assertIn(".lock", combined)

    def test_ERR_DISK_03_cli_concurrency_and_lock_operations(self) -> None:
        """
        [ERR-DISK-03]: CLI handles --acquire-lock, --check-concurrency, and --release-lock.
        """
        from scripts.internal.verify_architecture_workspace import main

        module_slug = "cli-lock-module"
        init_architecture_workspace(self.repo_root, module_slug)

        # Acquire lock via CLI
        code_acquire = main(["--root", str(self.repo_root), "--module-slug", module_slug, "--acquire-lock"])
        self.assertEqual(code_acquire, 0)
        lock_file = self.repo_root / ".scratch" / "architecture" / module_slug / ".lock"
        self.assertTrue(lock_file.is_file())

        # Check concurrency passes for owning process
        code_check = main(["--root", str(self.repo_root), "--module-slug", module_slug, "--check-concurrency"])
        self.assertEqual(code_check, 0)

        # Release lock via CLI
        code_release = main(["--root", str(self.repo_root), "--module-slug", module_slug, "--release-lock"])
        self.assertEqual(code_release, 0)
        self.assertFalse(lock_file.is_file())



class TestArchitectureGateAndRouting(unittest.TestCase):
    """Behavioral tests for Double-Verification Gate, downstream routing, and TypedDict contracts."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_arch_gate_")
        self.repo_root = Path(self.temp_dir).resolve()

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_valid_gate_workspace(self, module_slug: str) -> Path:
        ws = init_architecture_workspace(self.repo_root, module_slug)["workspace"]
        proposal_tpl = (
            "# Proposal\n\n"
            "## 2. Public Interface\n"
            "```ts\n"
            "export interface ItemProcessor { process(id: string): Promise<boolean>; }\n"
            "```\n\n"
            "## 3. Ousterhout Depth Ratio\n"
            "Ousterhout depth ratio: 8.5.\n\n"
            "## 4. Deletion Test\n"
            "Passes the Deletion Test with clean module boundaries.\n"
        )
        for v in ("variant-a.md", "variant-b.md", "variant-c.md"):
            (ws / "proposals" / v).write_text(proposal_tpl, encoding="utf-8")
        (ws / "critiques" / "critique-a-vs-b.md").write_text("# Critique\nFindings.\n", encoding="utf-8")
        (ws / "debate-matrix.md").write_text("# Debate Matrix\n", encoding="utf-8")
        (ws / "migration-assessment.md").write_text("# Migration Assessment\n", encoding="utf-8")
        (ws / "report.html").write_text("<html><body>Report</body></html>", encoding="utf-8")
        return ws

    def test_gate_execution_and_tier_rejections(self) -> None:
        ws = self._create_valid_gate_workspace("order-pipeline")
        res = execute_double_verification_gate(self.repo_root, "order-pipeline")
        self.assertIsInstance(res, DoubleVerificationResult)
        self.assertTrue(res.is_valid)
        self.assertEqual(res.exit_code, 0)
        self.assertEqual(main(["--root", str(self.repo_root), "--module-slug", "order-pipeline", "--verify-gate"]), 0)

        # Tier 2 rejection: unannotated any
        prop_a = ws / "proposals" / "variant-a.md"
        original_prop = prop_a.read_text(encoding="utf-8")
        prop_a.write_text(original_prop.replace("id: string", "id: any"), encoding="utf-8")
        ok_t2, errs_t2 = verify_tier2_interfaces(self.repo_root, "order-pipeline")
        self.assertFalse(ok_t2)
        self.assertTrue(any("any" in e.lower() for e in errs_t2))
        prop_a.write_text(original_prop, encoding="utf-8")

        # Tier 3 rejection: missing Deletion Test
        prop_a.write_text(original_prop.replace("Deletion Test", "Skipped"), encoding="utf-8")
        ok_t3, errs_t3 = verify_tier3_depth_and_deletion(self.repo_root, "order-pipeline")
        self.assertFalse(ok_t3)
        self.assertTrue(any("deletion test" in e.lower() for e in errs_t3))
        prop_a.write_text(original_prop, encoding="utf-8")

        # Tier 1 rejection: missing debate-matrix.md
        (ws / "debate-matrix.md").unlink()
        ok_t1, errs_t1 = verify_tier1_artifacts(self.repo_root, "order-pipeline")
        self.assertFalse(ok_t1)
        self.assertTrue(any("debate-matrix.md" in e for e in errs_t1))
        with self.assertRaises(ArchitectureWorkspaceError):
            execute_double_verification_gate(self.repo_root, "order-pipeline")

    def test_downstream_route_resolution(self) -> None:
        (self.repo_root / "docs" / "specs" / "auth").mkdir(parents=True, exist_ok=True)
        (self.repo_root / "docs" / "specs" / "auth" / "spec.md").write_text("# Auth Spec\n", encoding="utf-8")

        rec_brownfield = resolve_downstream_route(self.repo_root, "auth-session")
        self.assertEqual(rec_brownfield.route_type, ROUTE_BROWNFIELD_DELTA)
        self.assertIn("/to-spec --delta auth", rec_brownfield.command)

        rec_greenfield = resolve_downstream_route(self.repo_root, "payment-split")
        self.assertEqual(rec_greenfield.route_type, ROUTE_GREENFIELD_SPEC)
        self.assertEqual(rec_greenfield.command, "/to-spec")

        rec_standalone = resolve_downstream_route(self.repo_root, "fix-bug", is_standalone_ticket=True, ticket_path=".scratch/issues/01.md")
        self.assertEqual(rec_standalone.route_type, ROUTE_STANDALONE_IMPLEMENT)
        self.assertEqual(rec_standalone.command, "/implement .scratch/issues/01.md")
        self.assertEqual(main(["--root", str(self.repo_root), "--module-slug", "payment-split", "--recommend-route"]), 0)

    def test_typed_dict_contracts_and_ts_syntax_checker(self) -> None:
        self.assertEqual(
            set(get_type_hints(WorkspaceInitResult).keys()),
            {"workspace", "proposals", "critiques", "debate_matrix", "migration_assessment", "report_html", "lock_file", "evicted_files"},
        )
        self.assertEqual(
            set(get_type_hints(WorkspaceConcurrencyResult).keys()),
            {"locked", "active", "lock_file", "stale_reclaimed", "owned_by_current", "pid"},
        )
        self.assertTrue(check_typescript_syntax("export const x = { a: [1, 2] };")[0])
        self.assertFalse(check_typescript_syntax("export const x = { a: [1, 2 ;")[0])

    def test_skill_uses_native_generative_ui_without_serve_report(self) -> None:
        skill_text = (REPO_ROOT / "skills" / "improve-codebase-architecture" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("generative_ui", skill_text)
        self.assertNotIn("serve-report.sh", skill_text)


class TestOptInTrizArchitectureCatalyst(unittest.TestCase):
    """[TRIZ-01] & [EDGE-TRIZ-01] contract and structural tests for opt-in TRIZ False-Compromise Lens."""

    CANONICAL_PATTERNS = (
        "Separation in Time",
        "Separation in Space",
        "Separation on Condition",
        "Prior Action / Precomputation",
        "Local Quality",
        "Asymmetry",
        "Dynamicity",
        "Intermediary / Indirection",
        "Self-Service / Push-Down",
        "Copying / Immutable Projection",
    )

    REQUIRED_PATTERN_FIELDS = (
        "Pattern Name",
        "Contradiction Dissolved",
        "Software Example",
        "Typical Secondary Operational Liabilities",
        "Anti-Inflation Gate",
    )

    def setUp(self) -> None:
        self.skill_dir = REPO_ROOT / "skills" / "improve-codebase-architecture"
        self.skill_file = self.skill_dir / "SKILL.md"
        self.swarm_ref = self.skill_dir / "references" / "SWARM-PIPELINE.md"
        self.triz_catalog = self.skill_dir / "references" / "triz-patterns.md"
        self.agent_file = REPO_ROOT / "agents" / "design-explorer.md"

    def test_triz_01_catalog_backlink_and_ten_canonical_patterns(self) -> None:
        self.assertTrue(
            self.triz_catalog.is_file(),
            f"Missing greenfield TRIZ catalog: {self.triz_catalog} [TRIZ-01]",
        )
        catalog_text = self.triz_catalog.read_text(encoding="utf-8")
        self.assertIn(
            "[← Back to improve-codebase-architecture SKILL.md](../SKILL.md)",
            catalog_text,
            "triz-patterns.md must contain canonical backlink to ../SKILL.md [TRIZ-01]",
        )

        # Split into numbered pattern sections and verify all 10 patterns + required fields
        for idx, pattern_name in enumerate(self.CANONICAL_PATTERNS, start=1):
            self.assertIn(
                pattern_name,
                catalog_text,
                f"triz-patterns.md missing canonical pattern {idx}: {pattern_name} [TRIZ-01]",
            )

        sections = re.split(r"(?m)^##+\s+(?:Pattern\s+)?\d+[\.\:\s]", catalog_text)
        pattern_blocks = sections[1:]
        self.assertEqual(
            len(pattern_blocks),
            10,
            f"Expected 10 numbered pattern sections in triz-patterns.md, found {len(pattern_blocks)} [TRIZ-01]",
        )
        for idx, (pattern_name, block) in enumerate(zip(self.CANONICAL_PATTERNS, pattern_blocks), start=1):
            self.assertIn(pattern_name, block, f"Pattern section {idx} must cover '{pattern_name}'")
            for field in self.REQUIRED_PATTERN_FIELDS:
                self.assertIn(
                    field,
                    block,
                    f"Pattern {idx} ({pattern_name}) missing required section/field '{field}' [TRIZ-01]",
                )

        # SKILL.md link + byte caps + reference navigation integrity
        skill_bytes = self.skill_file.read_bytes()
        self.assertLess(
            len(skill_bytes),
            24000,
            f"skills/improve-codebase-architecture/SKILL.md must be strictly < 24,000 bytes (got {len(skill_bytes)}) [TRIZ-01]",
        )
        self.assertLessEqual(
            len(self.agent_file.read_bytes()),
            24000,
            "agents/design-explorer.md must be <= 24,000 bytes",
        )
        skill_text = skill_bytes.decode("utf-8")
        self.assertIn("references/triz-patterns.md", skill_text)

        from scripts.internal.verify_integrity import FrontmatterValidator, LinkIntegrityValidator

        nav_errors = [
            e for e in FrontmatterValidator().validate_skill_reference_navigation(self.skill_file)
            if e.file_path == self.triz_catalog
        ]
        self.assertEqual(nav_errors, [], f"Reference navigation errors for triz-patterns.md: {[e.format() for e in nav_errors]}")
        _, link_errors = LinkIntegrityValidator().validate_file(self.triz_catalog, REPO_ROOT)
        self.assertEqual(link_errors, [], f"Link integrity errors in triz-patterns.md: {[e.format() for e in link_errors]}")

    def test_triz_01_stage2_opt_in_and_secondary_operational_liabilities(self) -> None:
        skill_text = self.skill_file.read_text(encoding="utf-8")
        swarm_text = self.swarm_ref.read_text(encoding="utf-8")
        agent_text = self.agent_file.read_text(encoding="utf-8")

        for name, text in (
            ("improve-codebase-architecture/SKILL.md", skill_text),
            ("SWARM-PIPELINE.md", swarm_text),
            ("agents/design-explorer.md", agent_text),
        ):
            self.assertIn("--triz", text, f"{name} must document opt-in --triz flag [TRIZ-01]")
            self.assertIn(
                "Secondary Operational Liabilities",
                text,
                f"{name} must require mandatory Secondary Operational Liabilities section [TRIZ-01]",
            )
            self.assertIn(
                "triz-patterns.md",
                text,
                f"{name} must reference triz-patterns.md [TRIZ-01]",
            )

    def test_edge_triz_01_balanced_exit_and_zero_default_overhead(self) -> None:
        skill_text = self.skill_file.read_text(encoding="utf-8")
        swarm_text = self.swarm_ref.read_text(encoding="utf-8")
        agent_text = self.agent_file.read_text(encoding="utf-8")
        triz_text = self.triz_catalog.read_text(encoding="utf-8")

        for name, text in (
            ("improve-codebase-architecture/SKILL.md", skill_text),
            ("SWARM-PIPELINE.md", swarm_text),
            ("agents/design-explorer.md", agent_text),
            ("triz-patterns.md", triz_text),
        ):
            self.assertIn(
                "No false compromise detected",
                text,
                f"{name} must enforce verbatim 'No false compromise detected' exit for balanced designs [EDGE-TRIZ-01]",
            )

        for name, text in (
            ("improve-codebase-architecture/SKILL.md", skill_text),
            ("SWARM-PIPELINE.md", swarm_text),
            ("agents/design-explorer.md", agent_text),
        ):
            self.assertRegex(
                text,
                r"(?is)without\s+`?--triz`?.*(?:skip|omit|zero)|opt-in\s+only|skipped\s+by\s+default",
                f"{name} must skip TRIZ completely on default runs without --triz [EDGE-TRIZ-01]",
            )
        self.assertRegex(
            agent_text,
            r"(?is)critique-\[rival-pair\]\.md.*--triz.*Secondary Operational Liabilities",
            "design-explorer.md Step 7 must persist TRIZ seam + Secondary Operational Liabilities or balanced exit to critique-[rival-pair].md when --triz is enabled [TRIZ-01]",
        )


if __name__ == "__main__":
    unittest.main()
