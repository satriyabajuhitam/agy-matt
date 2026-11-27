#!/usr/bin/env python3
"""
Unit and behavioral tests for Command Center Tab Spawner & One-Way Ticket Orchestration.
Ticket 01: [FOUNDATION] Greenfield CLI Scaffolding & Dispatcher Contract.
Validates [FOUNDATION-01] and [FOUNDATION-02].
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.implement_spawn import (
    DEFAULT_MAX_CONCURRENCY,
    AutoForkResult,
    BatchGovernorResult,
    BlockerValidationResult,
    ClaimConflictResult,
    ClaimResult,
    OneWayContractResult,
    SeamCollisionResult,
    SpawnExitStatus,
    SpawnTabResult,
    UnclaimResult,
    auto_fork_background_watcher,
    build_worker_prompt,
    check_claim_conflicts,
    check_concurrency_governor,
    claim_tickets_atomic,
    detect_seam_collisions,
    enforce_one_way_contract,
    extract_quoted_tickets,
    extract_seam_file_path,
    finalize_spawning_turn,
    find_feature_dir,
    format_concurrency_advisory,
    handle_reactive_signal,
    implement_spawn_entrypoint,
    is_process_alive,
    main as implement_spawn_main,
    parse_targets,
    ReactiveSignalResult,
    reconcile_preflight,
    render_command_center_feedback,
    resolve_active_frontier,
    resolve_worker_model,
    spawn_conversation_tab,
    SpawningTurnResult,
    unclaim_tickets_atomic,
    validate_ticket_blockers,
    validate_worker_model,
)


_SAVED_TEST_MODE = os.environ.get("AGY_TEST_MODE")


def setUpModule() -> None:
    """
    [TEST-ISO-01]: Activate test mode safeguard across the entire test suite
    to prevent unintentional live agentapi invocation.
    """
    os.environ["AGY_TEST_MODE"] = "1"


def tearDownModule() -> None:
    if _SAVED_TEST_MODE is None:
        os.environ.pop("AGY_TEST_MODE", None)
    else:
        os.environ["AGY_TEST_MODE"] = _SAVED_TEST_MODE


class TestImplementSpawnScaffolding(unittest.TestCase):
    """
    Validates [FOUNDATION-01] and [FOUNDATION-02] CLI scaffolding and entrypoint contracts.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_scaffold_")
        self.script_path = REPO_ROOT / "scripts" / "implement-spawn.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "implement_spawn.py"

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_cli_scaffolding(self) -> None:
        """
        [FOUNDATION-01] & [FOUNDATION-02]:
        - Asserts scripts/implement-spawn.sh exists and is executable (0755).
        - Executes ./scripts/implement-spawn.sh --help, verifying exit code 0, usage text, and discovered root.
        - Asserts implement_spawn.py entrypoint is callable and returns a structured exit status.
        """
        # 1. Script presence, permissions, and shebang
        self.assertTrue(self.script_path.exists(), f"{self.script_path} must exist")
        self.assertTrue(
            os.access(self.script_path, os.X_OK),
            f"{self.script_path} must be executable (+x)",
        )
        mode = self.script_path.stat().st_mode & 0o777
        self.assertEqual(mode, 0o755, f"{self.script_path} must have 0755 permissions, got {oct(mode)}")

        content = self.script_path.read_text(encoding="utf-8")
        lines = content.splitlines()
        self.assertGreater(len(lines), 0)
        self.assertEqual(lines[0].strip(), "#!/usr/bin/env bash")
        self.assertTrue(
            any("set -euo pipefail" in line for line in lines),
            "scripts/implement-spawn.sh must declare strict mode 'set -euo pipefail'",
        )

        # 2. [FOUNDATION-01] ./scripts/implement-spawn.sh --help
        proc = subprocess.run(
            [str(self.script_path), "--help"],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc.returncode, 0, f"Expected 0, stderr: {proc.stderr}")
        self.assertIn("Usage: ./scripts/implement-spawn.sh", proc.stdout)
        self.assertIn("--frontier", proc.stdout)
        self.assertIn("--unclaim", proc.stdout)
        self.assertIn(str(REPO_ROOT), proc.stdout, "Help output must discover workspace root")

        # 3. [FOUNDATION-02] implement_spawn.py entrypoint callable returning structured status
        self.assertTrue(self.py_path.exists(), f"{self.py_path} must exist")
        self.assertTrue(callable(implement_spawn_main), "implement_spawn_main must be callable")
        self.assertTrue(callable(implement_spawn_entrypoint), "implement_spawn_entrypoint must be callable")

        # Call main with --help and assert structured status
        status = implement_spawn_entrypoint(["--help", "--root", str(REPO_ROOT)])
        self.assertIsInstance(status, SpawnExitStatus, "implement_spawn_entrypoint must return SpawnExitStatus")
        self.assertIsInstance(status, int, "SpawnExitStatus must be an instance of int")
        self.assertEqual(status, 0)
        self.assertEqual(status.exit_code, 0)
        self.assertEqual(status.code, 0)
        self.assertTrue(hasattr(status, "message"))
        self.assertTrue(hasattr(status, "target_tickets"))
        self.assertTrue(hasattr(status, "spawned_conversations"))

    def test_entrypoint_with_target_tickets(self) -> None:
        """Asserts implement_spawn_entrypoint accepts positional ticket arguments."""
        status = implement_spawn_entrypoint(["01", "02", "--allow-shared-tree", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)
        self.assertEqual(status.target_tickets, ["01", "02"])

    def test_entrypoint_with_frontier_flag(self) -> None:
        """Asserts implement_spawn_entrypoint accepts --frontier flag against isolated root."""
        status = implement_spawn_entrypoint(["--frontier", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)

    def test_entrypoint_with_frontier_flag_does_not_mutate_live_repo(self) -> None:
        """
        [TEST-ISO-02]: Asserts live REPO_ROOT/.scratch is never mutated by test runs.
        """
        from scripts.agy_matt.state import PathConfinementError

        try:
            feature_dir = find_feature_dir(REPO_ROOT)
        except PathConfinementError:
            feature_dir = None
        before_claims = set(feature_dir.glob(".spawn_claim_*")) if feature_dir else set()
        status = implement_spawn_entrypoint(["--frontier", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)
        after_claims = set(feature_dir.glob(".spawn_claim_*")) if feature_dir else set()
        self.assertEqual(before_claims, after_claims, "Live REPO_ROOT/.scratch must not have new claim files created")

    def test_cli_forwarding_via_bash_wrapper(self) -> None:
        """Asserts ./scripts/implement-spawn.sh passes arguments cleanly to python backend."""
        proc = subprocess.run(
            [str(self.script_path), "01", "--root", str(self.temp_dir)],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc.returncode, 0, f"Expected 0, stderr: {proc.stderr}")
        self.assertIn("implement-spawn initialized", proc.stdout)


class TestNumericAndEdgeTargetIngestion(unittest.TestCase):
    """
    Validates [ING-01] and [EDGE-ING-01] numeric and formatted target ingestion.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_numeric_")

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_parse_numeric_and_edge_targets(self) -> None:
        """
        [ING-01] & [EDGE-ING-01]:
        - Asserts comma-separated lists and conversational phrasing extract normalized two-digit IDs.
        - Asserts deduplication preserves order without redundant ticket references.
        - Asserts prefixes (#, ticket-, issue-, tiket-) and leading zeroes are stripped/normalized.
        - Asserts issue file paths and slug suffixes are normalized to standard identifiers.
        - Asserts empty and non-ticket conversational inputs return empty lists.
        - Asserts implement_spawn_entrypoint extracts and normalizes target tickets into exit status.
        """
        # [ING-01]: Explicit numeric target ingestion
        self.assertEqual(parse_targets("06, 10"), ["06", "10"])
        self.assertEqual(parse_targets(["06,", "10"]), ["06", "10"])
        self.assertEqual(parse_targets("kerjakan tiket 06 dan 10"), ["06", "10"])
        self.assertEqual(
            parse_targets(["kerjakan", "tiket", "06", "dan", "10"]),
            ["06", "10"],
        )
        self.assertEqual(parse_targets("6 10"), ["06", "10"])
        self.assertEqual(parse_targets(["06", "10", "06", "10"]), ["06", "10"])

        # [EDGE-ING-01]: Mixed prefix formats, leading zeros, and file path normalization
        self.assertEqual(
            parse_targets(["#06", "ticket-10", "007-slug.md"]),
            ["06", "10", "07"],
        )
        self.assertEqual(
            parse_targets("#06 ticket-10 007"),
            ["06", "10", "07"],
        )
        self.assertEqual(
            parse_targets(["issue-03", "tiket:04", "05-something.md"]),
            ["03", "04", "05"],
        )
        self.assertEqual(
            parse_targets([".scratch/implement-spawn/issues/02-numeric-target-ingestion.md"]),
            ["02"],
        )
        self.assertEqual(
            parse_targets(["#06", "ticket-06", "06", "006-auth.md"]),
            ["06"],
        )

        # Empty and non-numeric inputs
        self.assertEqual(parse_targets([]), [])
        self.assertEqual(parse_targets(""), [])
        self.assertEqual(parse_targets(None), [])
        self.assertEqual(parse_targets("kerjakan tiket ini"), [])

        # Integration with implement_spawn_entrypoint
        status_conv = implement_spawn_entrypoint(
            ["kerjakan", "tiket", "06", "dan", "10", "--allow-shared-tree", "--root", str(self.temp_dir)]
        )
        self.assertEqual(status_conv.exit_code, 0)
        self.assertEqual(status_conv.target_tickets, ["06", "10"])

        status_prefixes = implement_spawn_entrypoint(
            ["#06", "ticket-10", "007-slug.md", "--allow-shared-tree", "--root", str(self.temp_dir)]
        )
        self.assertEqual(status_prefixes.exit_code, 0)
        self.assertEqual(status_prefixes.target_tickets, ["06", "10", "07"])


class TestQuoteModeAndMalformedErrors(unittest.TestCase):
    """
    Validates [ING-02] Quote Mode ticket extraction and [ERR-ING-01] input validation errors.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_quote_")
        self.script_path = REPO_ROOT / "scripts" / "implement-spawn.sh"

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_quote_mode_and_malformed_errors(self) -> None:
        """
        [ING-02] & [ERR-ING-01]:
        - Asserts extract_quoted_tickets parses issue file paths from markdown blockquotes.
        - Asserts extract_quoted_tickets parses ticket identifiers (#06, ticket-06, tiket:06, 06) from blockquotes.
        - Asserts extract_quoted_tickets handles multiline blockquotes and deduplicates tickets.
        - Asserts extract_quoted_tickets returns empty list when no blockquotes or no tickets in quotes.
        - Asserts implement_spawn_entrypoint extracts quoted tickets when conversational prompt is supplied.
        - Asserts implement_spawn_entrypoint halts with exit code 1 and diagnostic 🛑 [ERR-PARSE-EMPTY]
          when given empty input, non-numeric garbage, or prompt lacking ticket targets.
        - Asserts CLI wrapper scripts/implement-spawn.sh exits 1 and emits 🛑 [ERR-PARSE-EMPTY] on malformed input.
        """
        # [ING-02]: Quote Mode unit extractions
        self.assertEqual(
            extract_quoted_tickets("> /implement .scratch/my-feature/issues/03-auth-seam.md\n/implement-spawn kerjakan tiket ini"),
            ["03"],
        )
        self.assertEqual(
            extract_quoted_tickets(["> /implement .scratch/.../issues/06-name.md", "kerjakan", "tiket", "ini"]),
            ["06"],
        )
        self.assertEqual(
            extract_quoted_tickets("> [03](issues/03-auth-seam.md)"),
            ["03"],
        )
        self.assertEqual(
            extract_quoted_tickets("> tiket #06\n/implement-spawn kerjakan tiket ini"),
            ["06"],
        )
        self.assertEqual(
            extract_quoted_tickets("> ticket-10: implementation details"),
            ["10"],
        )
        self.assertEqual(
            extract_quoted_tickets("> /implement 07\n> /implement 08\nkerjakan ini"),
            ["07", "08"],
        )
        self.assertEqual(
            extract_quoted_tickets("> #03, #04, #03"),
            ["03", "04"],
        )
        self.assertEqual(extract_quoted_tickets("> no ticket mentioned here"), [])
        self.assertEqual(extract_quoted_tickets("kerjakan tiket ini"), [])
        self.assertEqual(extract_quoted_tickets(None), [])
        self.assertEqual(extract_quoted_tickets(""), [])
        self.assertEqual(extract_quoted_tickets([]), [])

        # [ING-02]: Entrypoint integration with Quote Mode
        status_quote_path = implement_spawn_entrypoint([
            "> /implement .scratch/my-feature/issues/03-auth-seam.md\n/implement-spawn kerjakan tiket ini",
            "--root", str(self.temp_dir),
        ])
        self.assertEqual(status_quote_path.exit_code, 0)
        self.assertEqual(status_quote_path.target_tickets, ["03"])

        status_quote_multi = implement_spawn_entrypoint([
            "> /implement 06\n> /implement 07",
            "kerjakan", "tiket", "ini",
            "--allow-shared-tree",
            "--root", str(self.temp_dir),
        ])
        self.assertEqual(status_quote_multi.exit_code, 0)
        self.assertEqual(status_quote_multi.target_tickets, ["06", "07"])

        # [ERR-ING-01]: Empty, conversational, or non-numeric input diagnostics
        status_empty = implement_spawn_entrypoint([], root_dir=Path(self.temp_dir))
        self.assertEqual(status_empty.exit_code, 1)
        self.assertEqual(status_empty.code, 1)
        self.assertIn("🛑 [ERR-PARSE-EMPTY] Unable to resolve target ticket from prompt", status_empty.message)
        self.assertIn("/implement-spawn <NN>", status_empty.message)
        self.assertIn("/implement-spawn --frontier", status_empty.message)
        self.assertIn("quote mode", status_empty.message.lower())

        status_conv_missing = implement_spawn_entrypoint(
            ["kerjakan", "tiket", "ini", "--root", str(self.temp_dir)]
        )
        self.assertEqual(status_conv_missing.exit_code, 1)
        self.assertEqual(status_conv_missing.code, 1)
        self.assertIn("🛑 [ERR-PARSE-EMPTY] Unable to resolve target ticket from prompt", status_conv_missing.message)

        status_garbage = implement_spawn_entrypoint(
            ["foobar", "invalid-target", "--root", str(self.temp_dir)]
        )
        self.assertEqual(status_garbage.exit_code, 1)
        self.assertIn("🛑 [ERR-PARSE-EMPTY]", status_garbage.message)

        # [ERR-ING-01]: CLI script wrapper error behavior
        proc_err = subprocess.run(
            [str(self.script_path), "kerjakan", "tiket", "ini", "--root", str(self.temp_dir)],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc_err.returncode, 1)
        self.assertIn("🛑 [ERR-PARSE-EMPTY] Unable to resolve target ticket from prompt", proc_err.stderr)

        # CLI script wrapper quote mode success behavior
        proc_ok = subprocess.run(
            [
                str(self.script_path),
                "> /implement .scratch/my-feature/issues/03-auth-seam.md",
                "kerjakan", "tiket", "ini",
                "--root", str(self.temp_dir),
            ],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc_ok.returncode, 0)
        self.assertIn("implement-spawn initialized", proc_ok.stdout)


class TestFrontierDiscoveryAndReconcile(unittest.TestCase):
    """
    Validates [ING-03] Autonomous Active Frontier Discovery and [GATE-01] Pre-Flight Reconcile.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_frontier_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "implement-spawn.sh"

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str,
        blockers: str = "None",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Context:** docs/spec.md\n"
            f"**Seam:** src/{ticket_id}.py\n"
            f"**Verification:** true\n\n"
            f"Description for ticket {ticket_id}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self, rows: list[tuple[str, str, str, str]]) -> Path:
        tg = self.feature_dir / "task-graph.md"
        lines = [
            "# 🧭 Task Graph: Test Feature",
            "",
            "### Status Progress Table",
            "| Ticket | Title | Blockers | Status | Verified Commit |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
        for tid, title, blockers, status in rows:
            lines.append(f"| [{tid}](issues/{tid}.md) | {title} | {blockers} | {status} | - |")
        lines.append("")
        tg.write_text("\n".join(lines), encoding="utf-8")
        return tg

    def test_frontier_discovery_and_reconcile_dag_filtering(self) -> None:
        """
        [ING-03]: Validates resolve_active_frontier discovers all unblocked tickets whose blockers
        are marked resolved and whose status is ready-for-agent.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "resolved", "None")
        self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "01")
        self._create_ticket("03-api.md", "03", "API Routing", "ready-for-agent", "01")
        self._create_ticket("04-ui.md", "04", "UI Dashboard", "ready-for-agent", "02, 03")
        self._create_ticket("05-db.md", "05", "Database Schema", "in-progress", "01")
        self._create_ticket("06-admin.md", "06", "Admin Console", "ready-for-agent", "05")

        self._create_task_graph([
            ("01", "Core Architecture", "None", "✅ resolved"),
            ("02", "Auth Service", "01", "ready-for-agent"),
            ("03", "API Routing", "01", "ready-for-agent"),
            ("04", "UI Dashboard", "02, 03", "ready-for-agent"),
            ("05", "Database Schema", "01", "🟡 in-progress"),
            ("06", "Admin Console", "05", "ready-for-agent"),
        ])

        frontier = resolve_active_frontier(self.temp_dir)
        # 01 is resolved -> excluded
        # 02 is ready-for-agent and blocker 01 is resolved -> included
        # 03 is ready-for-agent and blocker 01 is resolved -> included
        # 04 is ready-for-agent but blockers 02 & 03 are not resolved -> excluded
        # 05 is in-progress -> excluded
        # 06 is ready-for-agent but blocker 05 is in-progress -> excluded
        self.assertEqual(frontier, ["02", "03"])

    def test_frontier_discovery_and_reconcile_entrypoint(self) -> None:
        """
        [ING-03]: Validates implement_spawn_entrypoint with --frontier populates target_tickets.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "resolved", "None")
        self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "01")
        self._create_ticket("03-api.md", "03", "API Routing", "ready-for-agent", "01")

        status = implement_spawn_entrypoint(["--frontier", "--allow-shared-tree", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)
        self.assertEqual(status.target_tickets, ["02", "03"])

    def test_frontier_discovery_and_reconcile_empty_frontier(self) -> None:
        """
        [ING-03]: Validates behavior when all tickets are resolved or no tickets are ready-for-agent.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "resolved", "None")
        self._create_ticket("02-auth.md", "02", "Auth Service", "resolved", "01")

        frontier = resolve_active_frontier(self.temp_dir)
        self.assertEqual(frontier, [])

        status = implement_spawn_entrypoint(["--frontier", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)
        self.assertEqual(status.target_tickets, [])

    def test_frontier_discovery_and_reconcile_gate01_preflight(self) -> None:
        """
        [GATE-01]: Validates pre-flight reconciliation synchronizes Git commits before computing frontier.
        """
        git_dir = Path(self.temp_dir)
        subprocess.run(["git", "init"], cwd=str(git_dir), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(git_dir), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(git_dir), check=True, capture_output=True)

        t01 = self._create_ticket("01-core.md", "01", "Core Architecture", "ready-for-agent", "None")
        t02 = self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "01")

        subprocess.run(["git", "add", "."], cwd=str(git_dir), check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "feat(test-feature): implement core architecture [01]"],
            cwd=str(git_dir),
            check=True,
            capture_output=True,
        )

        # Before reconcile: ticket 01 is ready-for-agent on disk, ticket 02 is blocked by 01
        self.assertIn("**Status:** ready-for-agent", t01.read_text(encoding="utf-8"))

        reconcile_ok = reconcile_preflight(git_dir)
        self.assertTrue(reconcile_ok)

        # After reconcile: ticket 01 must be resolved on disk
        self.assertIn("**Status:** resolved", t01.read_text(encoding="utf-8"))

        # Frontier now includes ticket 02 because 01 is resolved
        frontier = resolve_active_frontier(git_dir)
        self.assertEqual(frontier, ["02"])

    def test_frontier_discovery_and_reconcile_cli_wrapper(self) -> None:
        """
        [ING-03] & [TEST-ISO-01]: Validates CLI scripts/implement-spawn.sh --frontier executes cleanly
        under environment isolation without invoking live host agentapi.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "resolved", "None")
        t02 = self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "01")

        # 1. Verification with AGY_SPAWN_TABS=0 safeguard
        proc = subprocess.run(
            [str(self.script_path), "--frontier", f"--root={self.temp_dir}"],
            capture_output=True,
            text=True,
            timeout=10.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("02", proc.stdout)

        # 2. Verification with mock AGENTAPI_BIN runner
        mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        mock_log = Path(self.temp_dir) / "mock_agentapi.log"
        mock_code = (
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            f"log_file = r'{mock_log}'\n"
            "with open(log_file, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(sys.argv) + '\\n')\n"
            "res = {'response': {'newConversation': {'conversationId': 'mock-conv-frontier-02'}}}\n"
            "sys.stdout.write(json.dumps(res) + '\\n')\n"
            "sys.exit(0)\n"
        )
        mock_script.write_text(mock_code, encoding="utf-8")
        mock_script.chmod(0o755)

        # Reset ticket 02 back to ready-for-agent for mock test
        t02.write_text(
            "# 02: Auth Service\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n**Context:** docs/spec.md\n**Seam:** src/02.py\n**Verification:** true\n\nDescription for ticket 02.\n",
            encoding="utf-8",
        )

        proc_mock = subprocess.run(
            [str(self.script_path), "--frontier", f"--root={self.temp_dir}"],
            capture_output=True,
            text=True,
            timeout=10.0,
            cwd=str(REPO_ROOT),
            env={
                **os.environ,
                "AGENTAPI_BIN": f"{sys.executable} {mock_script}",
                "AGY_SPAWN_TABS": "1",
            },
        )
        self.assertEqual(proc_mock.returncode, 0, f"STDERR: {proc_mock.stderr}\nSTDOUT: {proc_mock.stdout}")
        self.assertIn("02", proc_mock.stdout)
        self.assertTrue(mock_log.exists())


class TestBlockerValidationAndCircularGuard(unittest.TestCase):
    """
    Validates [GATE-02], [ERR-GATE-01], and [ERR-GATE-02]:
    Topological blocker validation and circular dependency guard.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_blocker_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "implement-spawn.sh"

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str,
        blockers: str = "None",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Context:** docs/spec.md\n"
            f"**Seam:** src/{ticket_id}.py\n"
            f"**Verification:** true\n\n"
            f"Description for ticket {ticket_id}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def test_blocker_validation_and_circular_guard_all_resolved(self) -> None:
        """
        [GATE-02]: Upstream blocker resolution check.
        Permits candidate ticket launch when all declared blockers are verified Status: resolved.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "resolved", "None")
        t02 = self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "01")

        result = validate_ticket_blockers(["02"], root_dir=self.temp_dir)
        self.assertIsInstance(result, BlockerValidationResult)
        self.assertTrue(result.is_valid)
        self.assertTrue(bool(result))
        self.assertFalse(result.cycle_detected)
        self.assertEqual(result.unresolved_blockers, {})

        status = implement_spawn_entrypoint(["02", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)
        self.assertIn("02", status.target_tickets)

    def test_blocker_validation_and_circular_guard_unresolved_rejection(self) -> None:
        """
        [ERR-GATE-01]: Blocked ticket launch rejection and diagnostic reporting.
        Rejects spawning request when upstream dependencies are ready-for-agent or in-progress,
        emits diagnostic listing unresolved blockers with status and prerequisite actions,
        and leaves ticket frontmatter unmutated.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "resolved", "None")
        self._create_ticket("02-auth.md", "02", "Auth Service", "in-progress", "01")
        self._create_ticket("03-api.md", "03", "API Routing", "ready-for-agent", "01")
        t04 = self._create_ticket("04-ui.md", "04", "UI Dashboard", "ready-for-agent", "02, 03")

        result = validate_ticket_blockers(["04"], root_dir=self.temp_dir)
        self.assertFalse(result.is_valid)
        self.assertFalse(bool(result))
        self.assertFalse(result.cycle_detected)
        self.assertIn("04", result.unresolved_blockers)
        self.assertIn("🛑 [ERR-TICKET-BLOCKED] Ticket is blocked by unresolved ticket(s)", result.diagnostic)
        self.assertIn("02", result.diagnostic)
        self.assertIn("in-progress", result.diagnostic)
        self.assertIn("03", result.diagnostic)
        self.assertIn("ready-for-agent", result.diagnostic)
        self.assertIn("prerequisite", result.diagnostic.lower())

        content = t04.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", content, "Blocked ticket file must remain ready-for-agent")

    def test_blocker_validation_and_circular_guard_circular_dependency(self) -> None:
        """
        [ERR-GATE-02]: Circular dependency detection in ticket blocker DAG.
        Detects cyclic dependency references (02 blocks 03, 03 blocks 02),
        halts execution with exit code 1, and emits diagnostic highlighting cycle participants.
        """
        self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "03")
        self._create_ticket("03-api.md", "03", "API Routing", "ready-for-agent", "02")

        result = validate_ticket_blockers(["02"], root_dir=self.temp_dir)
        self.assertFalse(result.is_valid)
        self.assertTrue(result.cycle_detected)
        self.assertIn("🛑 [ERR-DAG-CYCLE] Circular blocker dependency detected", result.diagnostic)
        self.assertIn("02", result.cycle_participants)
        self.assertIn("03", result.cycle_participants)

        status = implement_spawn_entrypoint(["02", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 1)
        self.assertIn("🛑 [ERR-DAG-CYCLE] Circular blocker dependency detected", status.message)

        proc = subprocess.run(
            [str(self.script_path), "02", f"--root={self.temp_dir}"],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("🛑 [ERR-DAG-CYCLE] Circular blocker dependency detected", proc.stderr)

    def test_blocker_validation_and_circular_guard_three_node_cycle(self) -> None:
        """
        [ERR-GATE-02]: Validates multi-node (3-node) cycle detection: 01 -> 02 -> 03 -> 01.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "ready-for-agent", "03")
        self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "01")
        self._create_ticket("03-api.md", "03", "API Routing", "ready-for-agent", "02")

        result = validate_ticket_blockers(root_dir=self.temp_dir)
        self.assertFalse(result.is_valid)
        self.assertTrue(result.cycle_detected)
        self.assertIn("🛑 [ERR-DAG-CYCLE] Circular blocker dependency detected", result.diagnostic)
        self.assertTrue({"01", "02", "03"}.issubset(set(result.cycle_participants)))

    def test_blocker_validation_and_circular_guard_unblocked_ticket_without_blockers(self) -> None:
        """
        [GATE-02]: Asserts candidate tickets with no blockers ('None' / empty) pass validation.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "ready-for-agent", "None")

        result = validate_ticket_blockers(["01"], root_dir=self.temp_dir)
        self.assertTrue(result.is_valid)
        self.assertFalse(result.cycle_detected)
        self.assertEqual(result.unresolved_blockers, {})

    def test_blocker_validation_complex_disconnected_forest_multiple_cycles(self) -> None:
        """
        [ERR-GATE-02]: Stress-test cycle detection across disconnected forest subgraphs
        with concurrent cross-tree cycle loops, figure-eight loops, and self-loops.
        """
        # Tree A: 2-node cycle (01 <-> 02)
        self._create_ticket("01-tree-a.md", "01", "Tree A 1", "ready-for-agent", "02")
        self._create_ticket("02-tree-a.md", "02", "Tree A 2", "ready-for-agent", "01")

        # Tree B: 3-node cycle (10 -> 11 -> 12 -> 10)
        self._create_ticket("10-tree-b.md", "10", "Tree B 1", "ready-for-agent", "11")
        self._create_ticket("11-tree-b.md", "11", "Tree B 2", "ready-for-agent", "12")
        self._create_ticket("12-tree-b.md", "12", "Tree B 3", "ready-for-agent", "10")

        # Tree C: Disconnected clean DAG (20 -> 21 -> 22)
        self._create_ticket("20-tree-c.md", "20", "Tree C 1", "resolved", "None")
        self._create_ticket("21-tree-c.md", "21", "Tree C 2", "resolved", "20")
        self._create_ticket("22-tree-c.md", "22", "Tree C 3", "ready-for-agent", "21")

        # Tree D: Self-referential loop (30 -> 30)
        self._create_ticket("30-tree-d.md", "30", "Tree D Self", "ready-for-agent", "30")

        # Tree E: Figure-eight cycles sharing node 41 (40 -> 41 -> 42 -> 40 and 41 -> 43 -> 41)
        self._create_ticket("40-tree-e.md", "40", "Tree E 1", "ready-for-agent", "41")
        self._create_ticket("41-tree-e.md", "41", "Tree E 2", "ready-for-agent", "42, 43")
        self._create_ticket("42-tree-e.md", "42", "Tree E 3", "ready-for-agent", "40")
        self._create_ticket("43-tree-e.md", "43", "Tree E 4", "ready-for-agent", "41")

        # Tree F: Cross-tree edge into Tree B (50 -> 10)
        self._create_ticket("50-tree-f.md", "50", "Tree F Cross", "ready-for-agent", "10")

        result = validate_ticket_blockers(root_dir=self.temp_dir)
        self.assertFalse(result.is_valid)
        self.assertTrue(result.cycle_detected)
        self.assertIn("🛑 [ERR-DAG-CYCLE] Circular blocker dependency detected", result.diagnostic)

        # All cycle participants must be identified
        expected_participants = {"01", "02", "10", "11", "12", "30", "40", "41", "42", "43"}
        self.assertTrue(expected_participants.issubset(set(result.cycle_participants)))

        # Clean DAG node 22 and non-cycle cross-tree node 50 must NOT be classified as cycle participants
        self.assertNotIn("20", result.cycle_participants)
        self.assertNotIn("21", result.cycle_participants)
        self.assertNotIn("22", result.cycle_participants)
        self.assertNotIn("50", result.cycle_participants)

        # Entrypoint halts with exit code 1
        status = implement_spawn_entrypoint(["22", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 1)
        self.assertIn("🛑 [ERR-DAG-CYCLE]", status.message)

        # CLI wrapper halts with exit code 1
        proc = subprocess.run(
            [str(self.script_path), "22", f"--root={self.temp_dir}"],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("🛑 [ERR-DAG-CYCLE]", proc.stderr)

    def test_blocker_validation_missing_blocker_file(self) -> None:
        """
        [GATE-02] & [ERR-GATE-01]: Missing prerequisite issue file on disk is flagged as unresolved blocker.
        """
        self._create_ticket("03-api.md", "03", "API Routing", "ready-for-agent", "99")

        result = validate_ticket_blockers(["03"], root_dir=self.temp_dir)
        self.assertFalse(result.is_valid)
        self.assertFalse(result.cycle_detected)
        self.assertIn("03", result.unresolved_blockers)
        self.assertIn("prerequisite ticket 99 issue file not found on disk", result.diagnostic)

    def test_blocker_validation_self_referential_cycle(self) -> None:
        """
        [ERR-GATE-02]: Direct self-loop (Ticket 07 blocked by 07) is detected as a circular blocker.
        """
        self._create_ticket("07-loop.md", "07", "Self Loop", "ready-for-agent", "07")

        result = validate_ticket_blockers(root_dir=self.temp_dir)
        self.assertFalse(result.is_valid)
        self.assertTrue(result.cycle_detected)
        self.assertIn("🛑 [ERR-DAG-CYCLE] Circular blocker dependency detected", result.diagnostic)
        self.assertIn("07", result.cycle_participants)
        self.assertIn("07 -> 07", result.diagnostic)

        status = implement_spawn_entrypoint(["07", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 1)
        self.assertIn("🛑 [ERR-DAG-CYCLE]", status.message)

    def test_blocker_validation_diamond_dag_no_false_positive_cycle(self) -> None:
        """
        [GATE-02]: Diamond DAG structure with multiple converging and cross paths does not trigger false positive.
        01 -> 02, 01 -> 03
        02 -> 04, 03 -> 04
        04 -> 05
        02 -> 05 (cross edge)
        """
        self._create_ticket("01-core.md", "01", "Core", "resolved", "None")
        self._create_ticket("02-auth.md", "02", "Auth", "resolved", "01")
        self._create_ticket("03-db.md", "03", "DB", "resolved", "01")
        self._create_ticket("04-api.md", "04", "API", "resolved", "02, 03")
        self._create_ticket("05-ui.md", "05", "UI", "ready-for-agent", "04, 02")

        result = validate_ticket_blockers(["05"], root_dir=self.temp_dir)
        self.assertTrue(result.is_valid)
        self.assertFalse(result.cycle_detected)
        self.assertEqual(result.unresolved_blockers, {})

        status = implement_spawn_entrypoint(["05", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)
        self.assertIn("05", status.target_tickets)

    def test_blocker_validation_multiple_targets_partial_blocked(self) -> None:
        """
        [ERR-GATE-01]: When multiple targets are passed, validation fails if any target is blocked.
        """
        self._create_ticket("01-core.md", "01", "Core", "resolved", "None")
        self._create_ticket("02-auth.md", "02", "Auth", "ready-for-agent", "01")
        self._create_ticket("03-db.md", "03", "DB", "in-progress", "01")
        self._create_ticket("04-api.md", "04", "API", "ready-for-agent", "03")

        result = validate_ticket_blockers(["02", "04"], root_dir=self.temp_dir)
        self.assertFalse(result.is_valid)
        self.assertFalse(result.cycle_detected)
        self.assertNotIn("02", result.unresolved_blockers)
        self.assertIn("04", result.unresolved_blockers)
        self.assertIn("04 blocked by", result.diagnostic)


class TestInProgressAndBlockedRejections(unittest.TestCase):
    """
    Validates [EDGE-GATE-01] and [ERR-GATE-01]:
    In-progress claim collision, resolved ticket collision, and blocked ticket launch diagnostics.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_conflicts_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "implement-spawn.sh"

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str,
        blockers: str = "None",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Context:** docs/spec.md\n"
            f"**Seam:** src/{ticket_id}.py\n"
            f"**Verification:** true\n\n"
            f"Description for ticket {ticket_id}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def test_in_progress_and_blocked_rejections_edge_gate_01_in_progress(self) -> None:
        """
        [EDGE-GATE-01]: Rejects tab creation when candidate ticket is already in-progress.
        Outputs '⚠️ Ticket is already in-progress/resolved' and halts without mutating disk state.
        """
        t01 = self._create_ticket("01-core.md", "01", "Core Architecture", "in-progress", "None")

        # 1. Direct seam check_claim_conflicts
        conflict = check_claim_conflicts("01", root_dir=self.temp_dir)
        self.assertIsInstance(conflict, ClaimConflictResult)
        self.assertTrue(conflict.has_conflict)
        self.assertFalse(conflict.is_valid)
        self.assertTrue(bool(conflict))
        self.assertIn("⚠️ Ticket is already in-progress/resolved", conflict.diagnostic)
        self.assertIn("01", conflict.diagnostic)
        self.assertIn("in-progress", conflict.diagnostic)

        # 2. Entrypoint rejection
        status = implement_spawn_entrypoint(["01", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 1)
        self.assertIn("⚠️ Ticket is already in-progress/resolved", status.message)
        self.assertIn("01", status.message)

        # 3. CLI bash wrapper execution
        proc = subprocess.run(
            [str(self.script_path), "01", f"--root={self.temp_dir}"],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("⚠️ Ticket is already in-progress/resolved", proc.stderr)

        # 4. Verify disk state remains unmutated
        content = t01.read_text(encoding="utf-8")
        self.assertIn("**Status:** in-progress", content)

    def test_in_progress_and_blocked_rejections_edge_gate_01_resolved(self) -> None:
        """
        [EDGE-GATE-01]: Rejects tab creation when candidate ticket is already resolved.
        Outputs '⚠️ Ticket is already in-progress/resolved' and halts without mutating disk state.
        """
        t01 = self._create_ticket("01-core.md", "01", "Core Architecture", "resolved", "None")

        # 1. Direct seam check_claim_conflicts
        conflict = check_claim_conflicts("01", root_dir=self.temp_dir)
        self.assertIsInstance(conflict, ClaimConflictResult)
        self.assertTrue(conflict.has_conflict)
        self.assertFalse(conflict.is_valid)
        self.assertIn("⚠️ Ticket is already in-progress/resolved", conflict.diagnostic)
        self.assertIn("01", conflict.diagnostic)
        self.assertIn("resolved", conflict.diagnostic)

        # 2. Entrypoint rejection
        status = implement_spawn_entrypoint(["01", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 1)
        self.assertIn("⚠️ Ticket is already in-progress/resolved", status.message)
        self.assertIn("01", status.message)

        # 3. CLI bash wrapper execution
        proc = subprocess.run(
            [str(self.script_path), "01", f"--root={self.temp_dir}"],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("⚠️ Ticket is already in-progress/resolved", proc.stderr)

        # 4. Verify disk state remains unmutated
        content = t01.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", content)

    def test_in_progress_and_blocked_rejections_err_gate_01_unresolved_blockers(self) -> None:
        """
        [ERR-GATE-01]: Blocked ticket launch rejection and diagnostic reporting.
        Rejects candidate ticket whose blockers remain unresolved with exit code 1,
        outputting '🛑 [ERR-TICKET-BLOCKED] Ticket is blocked by unresolved ticket(s)'.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "ready-for-agent", "None")
        t02 = self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "01")

        # 1. Direct seam check_claim_conflicts
        conflict = check_claim_conflicts("02", root_dir=self.temp_dir)
        self.assertIsInstance(conflict, ClaimConflictResult)
        self.assertTrue(conflict.has_conflict)
        self.assertFalse(conflict.is_valid)
        self.assertIn("🛑 [ERR-TICKET-BLOCKED] Ticket is blocked by unresolved ticket(s)", conflict.diagnostic)
        self.assertIn("01", conflict.diagnostic)
        self.assertIn("ready-for-agent", conflict.diagnostic)

        # 2. Entrypoint rejection
        status = implement_spawn_entrypoint(["02", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 1)
        self.assertIn("🛑 [ERR-TICKET-BLOCKED] Ticket is blocked by unresolved ticket(s)", status.message)
        self.assertIn("01", status.message)

        # 3. CLI bash wrapper execution
        proc = subprocess.run(
            [str(self.script_path), "02", f"--root={self.temp_dir}"],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("🛑 [ERR-TICKET-BLOCKED] Ticket is blocked by unresolved ticket(s)", proc.stderr)

        # 4. Verify disk state remains unmutated
        content = t02.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", content)

    def test_in_progress_and_blocked_rejections_unblocked_success(self) -> None:
        """
        Validates unblocked ticket passes check_claim_conflicts and proceeds cleanly.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "resolved", "None")
        t02 = self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "01")

        conflict = check_claim_conflicts("02", root_dir=self.temp_dir)
        self.assertFalse(conflict.has_conflict)
        self.assertTrue(conflict.is_valid)
        self.assertEqual(conflict.conflicts, [])

        status = implement_spawn_entrypoint(["02", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)
        self.assertEqual(status.target_tickets, ["02"])

    def test_in_progress_and_blocked_rejections_multiple_targets_partial_conflict(self) -> None:
        """
        Validates multiple targets where one is in-progress or blocked rejects with exit code 1.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "resolved", "None")
        self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "01")
        self._create_ticket("03-db.md", "03", "DB Schema", "in-progress", "01")

        conflict = check_claim_conflicts(["02", "03"], root_dir=self.temp_dir)
        self.assertTrue(conflict.has_conflict)
        self.assertIn("⚠️ Ticket is already in-progress/resolved", conflict.diagnostic)
        self.assertIn("03", conflict.diagnostic)

        status = implement_spawn_entrypoint(["02", "03", "--allow-shared-tree", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 1)
        self.assertIn("⚠️ Ticket is already in-progress/resolved", status.message)

    def test_in_progress_and_blocked_rejections_result_unpacking_and_bool(self) -> None:
        """
        Validates ClaimConflictResult truthiness, iteration, and structured metadata.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "in-progress", "None")
        conflict = check_claim_conflicts("01", root_dir=self.temp_dir)

        # Truthiness
        self.assertTrue(bool(conflict))

        # Iteration / tuple unpacking: has_conflict, diagnostic
        has_conflict, diag = conflict
        self.assertTrue(has_conflict)
        self.assertIn("⚠️ Ticket is already in-progress/resolved", diag)


class TestAtomicTicketClaiming(unittest.TestCase):
    """
    Validates [CLAIM-01] and [ERR-CLAIM-01] atomic disk claiming and task graph synchronization.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_claim_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-claim"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "implement-spawn.sh"

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str,
        blockers: str = "None",
        yaml_style: bool = False,
    ) -> Path:
        p = self.issues_dir / filename
        if yaml_style:
            content = (
                f"---\n"
                f"title: \"{ticket_id}: {title}\"\n"
                f"status: {status}\n"
                f"blocked_by: {blockers}\n"
                f"---\n\n"
                f"# {ticket_id}: {title}\n\n"
                f"Description for ticket {ticket_id}.\n"
            )
        else:
            content = (
                f"# {ticket_id}: {title}\n\n"
                f"**Status:** {status}\n"
                f"**Blocked by:** {blockers}\n"
                f"**Context:** docs/spec.md\n"
                f"**Seam:** src/{ticket_id}.py\n"
                f"**Verification:** true\n\n"
                f"Description for ticket {ticket_id}.\n"
            )
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self, rows: list[tuple[str, str, str, str]]) -> Path:
        tg = self.feature_dir / "task-graph.md"
        lines = [
            "# 🧭 Task Graph: Test Feature",
            "",
            "### Status Progress Table",
            "| Ticket | Title | Blockers | Status | Verified Commit |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
        for tid, title, blockers, status in rows:
            lines.append(f"| [{tid}](issues/{tid}.md) | {title} | {blockers} | {status} | - |")
        lines.append("")
        tg.write_text("\n".join(lines), encoding="utf-8")
        return tg

    def test_atomic_claim_and_missing_file_error_claim_success(self) -> None:
        """
        [CLAIM-01]: Transitions frontmatter to 'Status: in-progress' and
        marks '🟡 in-progress' in task-graph.md atomically.
        Tests both markdown bold and YAML frontmatter formats.
        """
        t01 = self._create_ticket("01-core.md", "01", "Core Architecture", "ready-for-agent", "None")
        t02 = self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "None", yaml_style=True)
        tg = self._create_task_graph([
            ("01", "Core Architecture", "None", "⏳ ready-for-agent"),
            ("02", "Auth Service", "None", "⏳ ready-for-agent"),
        ])

        # Claim 01 via claim_tickets_atomic
        claim_res = claim_tickets_atomic(["01"], root_dir=self.temp_dir)
        self.assertIsInstance(claim_res, ClaimResult)
        self.assertTrue(claim_res.success)
        self.assertEqual(claim_res.claimed_tickets, ["01"])

        # Check ticket 01 frontmatter
        c01 = t01.read_text(encoding="utf-8")
        self.assertIn("**Status:** in-progress", c01)

        # Check task-graph.md (unidirectionally rendered via agy_matt)
        tg_text = tg.read_text(encoding="utf-8")
        self.assertIn("issues/01-core.md", tg_text)
        self.assertIn("🟡 in-progress", tg_text)
        self.assertIn("issues/02-auth.md", tg_text)
        self.assertIn("ready-for-agent", tg_text)

        # Claim 02 (YAML frontmatter) via entrypoint
        status = implement_spawn_entrypoint(["02", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)
        self.assertEqual(status.target_tickets, ["02"])

        # Check ticket 02 YAML frontmatter
        c02 = t02.read_text(encoding="utf-8")
        self.assertIn("status: in-progress", c02)

        # Check task-graph.md has both in-progress (unidirectionally rendered via agy_matt)
        tg_text2 = tg.read_text(encoding="utf-8")
        self.assertIn("issues/02-auth.md", tg_text2)
        self.assertIn("🟡 in-progress", tg_text2)
        self.assertNotIn("ready-for-agent", tg_text2)

    def test_atomic_claim_and_missing_file_error_missing_ticket_file(self) -> None:
        """
        [ERR-CLAIM-01]: Target ticket referencing non-existent file aborts transaction,
        emits '🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable', exit code 1, disk unmodified.
        """
        tg = self._create_task_graph([
            ("01", "Core Architecture", "None", "⏳ ready-for-agent"),
        ])
        initial_tg = tg.read_text(encoding="utf-8")

        # 1. Direct seam claim_tickets_atomic
        res = claim_tickets_atomic(["99"], root_dir=self.temp_dir)
        self.assertFalse(res.success)
        self.assertIn("🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable", res.diagnostic)
        self.assertEqual(tg.read_text(encoding="utf-8"), initial_tg)

        # 2. Via entrypoint
        status = implement_spawn_entrypoint(["99", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 1)
        self.assertIn("🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable", status.message)
        self.assertEqual(tg.read_text(encoding="utf-8"), initial_tg)

        # 3. Via CLI bash wrapper
        proc = subprocess.run(
            [str(self.script_path), "99", "--root", str(self.temp_dir)],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
            env={**os.environ, "AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable", proc.stderr)
        self.assertEqual(tg.read_text(encoding="utf-8"), initial_tg)

    def test_atomic_claim_and_missing_file_error_corrupted_frontmatter(self) -> None:
        """
        [ERR-CLAIM-01]: Target ticket with corrupted unparseable markdown frontmatter
        aborts transaction, emits '🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable',
        exit code 1, and leaves task-graph.md completely unmodified.
        """
        bad_file = self.issues_dir / "01-bad.md"
        bad_file.write_text(
            '---\ntitle: "unclosed quote\nstatus: ready-for-agent\n---\n# 01: Bad\n',
            encoding="utf-8",
        )
        tg = self._create_task_graph([
            ("01", "Bad Ticket", "None", "⏳ ready-for-agent"),
        ])
        initial_tg = tg.read_text(encoding="utf-8")
        initial_bad = bad_file.read_text(encoding="utf-8")

        # Direct seam
        res = claim_tickets_atomic(["01"], root_dir=self.temp_dir)
        self.assertFalse(res.success)
        self.assertIn("🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable", res.diagnostic)
        self.assertEqual(tg.read_text(encoding="utf-8"), initial_tg)
        self.assertEqual(bad_file.read_text(encoding="utf-8"), initial_bad)

        # Entrypoint
        status = implement_spawn_entrypoint(["01", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 1)
        self.assertIn("🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable", status.message)
        self.assertNotIn("in-progress", tg.read_text(encoding="utf-8"))
        self.assertEqual(bad_file.read_text(encoding="utf-8"), initial_bad)

    def test_atomic_claim_and_missing_file_error_multi_target_rollback(self) -> None:
        """
        [CLAIM-01] & [ERR-CLAIM-01]: Transaction rollback across multiple targets.
        If first ticket is valid but second is missing/corrupt, the transaction aborts,
        rolls back state, and leaves disk completely unmodified.
        """
        t01 = self._create_ticket("01-core.md", "01", "Core Architecture", "ready-for-agent", "None")
        tg = self._create_task_graph([
            ("01", "Core Architecture", "None", "⏳ ready-for-agent"),
            ("02", "Missing Ticket", "None", "⏳ ready-for-agent"),
        ])
        initial_t01 = t01.read_text(encoding="utf-8")
        initial_tg = tg.read_text(encoding="utf-8")

        # Claim [01, 99] where 99 does not exist
        res = claim_tickets_atomic(["01", "99"], root_dir=self.temp_dir)
        self.assertFalse(res.success)
        self.assertIn("🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable", res.diagnostic)

        # Verify rollback: ticket 01 must STILL be ready-for-agent and task-graph unchanged
        self.assertEqual(t01.read_text(encoding="utf-8"), initial_t01)
        self.assertEqual(tg.read_text(encoding="utf-8"), initial_tg)

    def test_atomic_claim_and_missing_file_error_result_unpacking_and_bool(self) -> None:
        """
        Validates ClaimResult truthiness, iteration/unpacking, and structured metadata.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "ready-for-agent", "None")
        res = claim_tickets_atomic("01", root_dir=self.temp_dir)

        # Truthiness
        self.assertTrue(bool(res))
        self.assertTrue(res.success)

        # Tuple unpacking: success, diagnostic
        success, diag = res
        self.assertTrue(success)
        self.assertIn("01", str(diag))
        self.assertEqual(res.claimed_tickets, ["01"])


class TestAtomicTicketUnclaim(unittest.TestCase):
    """
    Validates [CLAIM-02] and [EDGE-CLAIM-01] atomic unclaim protocol and idempotent release.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_unclaim_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-unclaim"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str,
        blockers: str = "None",
        yaml_style: bool = False,
    ) -> Path:
        p = self.issues_dir / filename
        if yaml_style:
            content = (
                f"---\n"
                f"title: \"{ticket_id}: {title}\"\n"
                f"status: {status}\n"
                f"blocked_by: {blockers}\n"
                f"---\n\n"
                f"# {ticket_id}: {title}\n\n"
                f"Description for ticket {ticket_id}.\n"
            )
        else:
            content = (
                f"# {ticket_id}: {title}\n\n"
                f"**Status:** {status}\n"
                f"**Blocked by:** {blockers}\n"
                f"**Context:** docs/spec.md\n"
                f"**Seam:** src/{ticket_id}.py\n"
                f"**Verification:** true\n\n"
                f"Description for ticket {ticket_id}.\n"
            )
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self, rows: list[tuple[str, str, str, str, str]]) -> Path:
        tg = self.feature_dir / "task-graph.md"
        lines = [
            "# 🧭 Task Graph: Test Feature",
            "",
            "### Status Progress Table",
            "| Ticket | Title | Blockers | Status | Verified Commit |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
        for tid, title, blockers, status, commit in rows:
            lines.append(f"| [{tid}](issues/{tid}.md) | {title} | {blockers} | {status} | {commit} |")
        lines.append("")
        tg.write_text("\n".join(lines), encoding="utf-8")
        return tg

    def test_atomic_unclaim_and_idempotence_in_progress_reset(self) -> None:
        """
        [CLAIM-02]: Transitions in-progress ticket frontmatter back to 'Status: ready-for-agent'
        and resets task-graph.md (row marked '⏳ ready-for-agent', commit reset to '-').
        Tests both markdown bold and YAML frontmatter formats.
        """
        t01 = self._create_ticket("01-core.md", "01", "Core Architecture", "in-progress", "None")
        t02 = self._create_ticket("02-auth.md", "02", "Auth Service", "in-progress", "None", yaml_style=True)
        tg = self._create_task_graph([
            ("01", "Core Architecture", "None", "🟡 in-progress", "-"),
            ("02", "Auth Service", "None", "🟡 in-progress", "-"),
        ])

        # 1. Unclaim 01 via direct unclaim_tickets_atomic
        res = unclaim_tickets_atomic(["01"], root_dir=self.temp_dir)
        self.assertIsInstance(res, UnclaimResult)
        self.assertTrue(res.success)
        self.assertEqual(res.unclaimed_tickets, ["01"])
        self.assertIn("✅", res.diagnostic)

        # Verify ticket 01 frontmatter
        c01 = t01.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", c01)
        self.assertNotIn("in-progress", c01)

        # Verify task-graph.md for 01 (unidirectionally rendered via agy_matt)
        tg_text = tg.read_text(encoding="utf-8")
        self.assertIn("issues/01-core.md", tg_text)
        self.assertIn("ready-for-agent", tg_text)
        self.assertIn("issues/02-auth.md", tg_text)
        self.assertIn("🟡 in-progress", tg_text)

        # 2. Unclaim 02 (YAML frontmatter) via CLI entrypoint with --unclaim
        status = implement_spawn_entrypoint(["--unclaim", "02", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)
        self.assertIn("02", status.target_tickets)

        # Verify ticket 02 YAML frontmatter
        c02 = t02.read_text(encoding="utf-8")
        self.assertIn("status: ready-for-agent", c02)
        self.assertNotIn("status: in-progress", c02)

        # Verify task-graph.md for 02 (unidirectionally rendered via agy_matt)
        tg_text2 = tg.read_text(encoding="utf-8")
        self.assertIn("issues/02-auth.md", tg_text2)
        self.assertIn("ready-for-agent", tg_text2)
        self.assertNotIn("🟡 in-progress", tg_text2)

    def test_atomic_unclaim_and_idempotence_already_ready_and_resolved(self) -> None:
        """
        [EDGE-CLAIM-01]: When unclaiming a ticket that is already 'ready-for-agent' or 'resolved',
        the engine detects the neutral state, logs an informational notice, exits cleanly with
        code 0 (idempotent no-op), and leaves files completely unmodified.
        """
        t01 = self._create_ticket("01-core.md", "01", "Core Architecture", "ready-for-agent", "None")
        t02 = self._create_ticket("02-auth.md", "02", "Auth Service", "resolved", "None")
        tg = self._create_task_graph([
            ("01", "Core Architecture", "None", "⏳ ready-for-agent", "-"),
            ("02", "Auth Service", "None", "✅ resolved", "abc1234"),
        ])

        initial_t01 = t01.read_text(encoding="utf-8")
        initial_t02 = t02.read_text(encoding="utf-8")
        initial_tg = tg.read_text(encoding="utf-8")

        # 1. Unclaim ticket already ready-for-agent
        res01 = unclaim_tickets_atomic(["01"], root_dir=self.temp_dir)
        self.assertTrue(res01.success)
        self.assertIn("01", res01.already_neutral_tickets)
        self.assertEqual(res01.unclaimed_tickets, [])
        self.assertIn("neutral state", res01.diagnostic.lower())
        self.assertEqual(t01.read_text(encoding="utf-8"), initial_t01)
        self.assertEqual(tg.read_text(encoding="utf-8"), initial_tg)

        # 2. Unclaim ticket already resolved
        res02 = unclaim_tickets_atomic(["02"], root_dir=self.temp_dir)
        self.assertTrue(res02.success)
        self.assertIn("02", res02.already_neutral_tickets)
        self.assertEqual(res02.unclaimed_tickets, [])
        self.assertIn("neutral state", res02.diagnostic.lower())
        self.assertEqual(t02.read_text(encoding="utf-8"), initial_t02)
        self.assertEqual(tg.read_text(encoding="utf-8"), initial_tg)

        # 3. Via entrypoint --unclaim on ready ticket
        st01 = implement_spawn_entrypoint(["--unclaim", "01", "--root", str(self.temp_dir)])
        self.assertEqual(st01.exit_code, 0)
        self.assertIn("neutral state", st01.message.lower())

        # 4. Via entrypoint --reset alias on resolved ticket
        st02 = implement_spawn_entrypoint(["--reset", "02", "--root", str(self.temp_dir)])
        self.assertEqual(st02.exit_code, 0)
        self.assertIn("neutral state", st02.message.lower())

        # Ticket files remain untouched and task-graph reflects neutral/resolved states
        self.assertEqual(t01.read_text(encoding="utf-8"), initial_t01)
        self.assertEqual(t02.read_text(encoding="utf-8"), initial_t02)
        tg_final = tg.read_text(encoding="utf-8")
        self.assertIn("ready-for-agent", tg_final)
        self.assertIn("✅ resolved", tg_final)
        self.assertNotIn("🟡 in-progress", tg_final)

    def test_atomic_unclaim_and_idempotence_cli_options_and_errors(self) -> None:
        """
        Validates CLI flag permutations (--unclaim, --reset, positional before/after),
        missing ticket validation, and rollback on non-existent ticket.
        """
        t01 = self._create_ticket("01-core.md", "01", "Core Architecture", "in-progress", "None")
        self._create_task_graph([
            ("01", "Core Architecture", "None", "🟡 in-progress", "-"),
        ])

        # Test positional before flag: /implement-spawn 01 --unclaim
        st_pos = implement_spawn_entrypoint(["01", "--unclaim", "--root", str(self.temp_dir)])
        self.assertEqual(st_pos.exit_code, 0)
        c01 = t01.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", c01)

        # Re-set to in-progress for next test
        t01.write_text(t01.read_text(encoding="utf-8").replace("ready-for-agent", "in-progress"), encoding="utf-8")

        # Test --reset alias
        st_reset = implement_spawn_entrypoint(["--reset", "01", "--root", str(self.temp_dir)])
        self.assertEqual(st_reset.exit_code, 0)
        c01_after_reset = t01.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", c01_after_reset)

        # Missing ticket error when --unclaim passed without any ticket
        st_err = implement_spawn_entrypoint(["--unclaim", "--root", str(self.temp_dir)])
        self.assertEqual(st_err.exit_code, 1)
        self.assertIn("🛑 [ERR-UNCLAIM-FAILED]", st_err.message)

        # Non-existent ticket error
        res_nonexistent = unclaim_tickets_atomic(["99"], root_dir=self.temp_dir)
        self.assertFalse(res_nonexistent.success)
        self.assertIn("🛑 [ERR-UNCLAIM-FAILED]", res_nonexistent.diagnostic)

    def test_atomic_unclaim_and_idempotence_result_structure(self) -> None:
        """
        Validates UnclaimResult inheritance, truthiness, iteration/unpacking, and attributes.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "in-progress", "None")
        res = unclaim_tickets_atomic("01", root_dir=self.temp_dir)

        self.assertIsInstance(res, ClaimResult)
        self.assertIsInstance(res, UnclaimResult)
        self.assertTrue(bool(res))
        self.assertTrue(res.success)
        self.assertEqual(res.unclaimed_tickets, ["01"])

        # Unpack as tuple
        success, diag = res
        self.assertTrue(success)
        self.assertIn("01", str(diag))


class TestStarterPromptAndModelConfig(unittest.TestCase):
    """
    Ticket 09: Ultra-Lean Starter Prompt & Model Parameter Overrides.
    Validates [SPAWN-02] and [EDGE-SPAWN-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_model_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str,
        blockers: str = "None",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n\n"
            f"## Details\n"
            f"Implementation details for {title}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def test_starter_prompt_and_model_overrides(self) -> None:
        """
        [SPAWN-02] & [EDGE-SPAWN-01]: Validates ultra-lean 1-line starter prompt synthesis
        and model parameter resolution precedence and non-empty validation.
        """
        # =========================================================================
        # 1. [SPAWN-02]: Ultra-lean starter prompt generation
        # =========================================================================
        t01 = self._create_ticket("01-core.md", "01", "Core Architecture", "ready-for-agent", "None")
        expected_rel_path = f".scratch/test-feature/issues/01-core.md"

        # Case 1A: Direct relative path string
        prompt1 = build_worker_prompt(f".scratch/test-feature/issues/01-core.md")
        self.assertEqual(prompt1, f"/implement {expected_rel_path}")

        # Case 1B: Path object
        prompt2 = build_worker_prompt(t01)
        self.assertEqual(prompt2, f"/implement {expected_rel_path}")

        # Case 1C: Absolute path string
        prompt3 = build_worker_prompt(str(t01.resolve()))
        self.assertEqual(prompt3, f"/implement {expected_rel_path}")

        # Case 1D: Shorthand ticket ID with root_dir / feature_dir context
        prompt4 = build_worker_prompt("01", feature_dir=self.feature_dir)
        self.assertEqual(prompt4, f"/implement {expected_rel_path}")

        prompt4_root = build_worker_prompt("01", root_dir=self.temp_dir)
        self.assertEqual(prompt4_root, f"/implement {expected_rel_path}")

        # Case 1E: Padded or quoted ticket path
        prompt5 = build_worker_prompt("  ' .scratch/test-feature/issues/01-core.md '  ")
        self.assertEqual(prompt5, f"/implement {expected_rel_path}")

        # Invariant checks: strictly 1-line, no markdown code fence, no Indonesian conversational text, no metadata sediment
        for p in (prompt1, prompt2, prompt3, prompt4, prompt5):
            self.assertNotIn("\n", p)
            self.assertNotIn("```", p)
            self.assertNotIn("Saya ingin", p)
            self.assertNotIn("Instruksi", p)
            self.assertNotIn("## Completion Protocol", p)
            self.assertNotIn("**Status:**", p)
            self.assertTrue(p.startswith("/implement .scratch/"))

        # Case 1F: Prompt sediment extraction
        sediment_input = (
            "> /implement .scratch/test-feature/issues/01-core.md\n"
            "Tolong kerjakan tiket ini segera sesuai spesifikasi."
        )
        prompt_from_sediment = build_worker_prompt(sediment_input)
        self.assertEqual(prompt_from_sediment, f"/implement {expected_rel_path}")

        # Case 1G: Empty or invalid ticket path raises ValueError
        with self.assertRaises(ValueError):
            build_worker_prompt("")
        with self.assertRaises(ValueError):
            build_worker_prompt("   ")

        # =========================================================================
        # 2. [EDGE-SPAWN-01] & [MODEL-01]: Model parameter override precedence & validation
        # =========================================================================
        # Precedence Priority 3: Default "inherit" when no override and no env var
        clean_env: dict[str, str] = {}
        self.assertEqual(resolve_worker_model(None, env=clean_env), "inherit")
        self.assertEqual(resolve_worker_model(env=clean_env), "inherit")

        # Precedence Priority 2: AGY_WORKER_MODEL environment variable
        env_with_model = {"AGY_WORKER_MODEL": "flash_lite"}
        self.assertEqual(resolve_worker_model(None, env=env_with_model), "flash_lite")
        self.assertEqual(resolve_worker_model(env=env_with_model), "flash_lite")

        env_inherit = {"AGY_WORKER_MODEL": "inherit"}
        self.assertEqual(resolve_worker_model(None, env=env_inherit), "inherit")

        # Precedence Priority 1: Explicit CLI argument / override wins over env var and default
        self.assertEqual(resolve_worker_model("pro", env=clean_env), "pro")
        self.assertEqual(resolve_worker_model("pro", env=env_with_model), "pro")
        self.assertEqual(resolve_worker_model("opus", env=env_inherit), "opus")

        # Empty string handling:
        # Empty explicit override falls back to env var
        self.assertEqual(resolve_worker_model("", env=env_with_model), "flash_lite")
        self.assertEqual(resolve_worker_model("   ", env=env_with_model), "flash_lite")

        # Empty explicit override and empty env var fall back to default "inherit"
        env_empty = {"AGY_WORKER_MODEL": ""}
        env_ws = {"AGY_WORKER_MODEL": "   "}
        self.assertEqual(resolve_worker_model("", env=env_empty), "inherit")
        self.assertEqual(resolve_worker_model("   ", env=env_ws), "inherit")
        self.assertEqual(resolve_worker_model(None, env=env_empty), "inherit")

        # Non-empty validation:
        # validate_worker_model validates non-empty string
        self.assertEqual(validate_worker_model("pro"), "pro")
        self.assertEqual(validate_worker_model("  flash  "), "flash")
        with self.assertRaises(ValueError):
            validate_worker_model("")
        with self.assertRaises(ValueError):
            validate_worker_model("   ")
        with self.assertRaises(ValueError):
            validate_worker_model(None)

        # resolve_worker_model with empty default raises ValueError if nothing resolved
        with self.assertRaises(ValueError):
            resolve_worker_model("", env=env_empty, default_model="")

        # =========================================================================
        # 3. CLI Entrypoint Integration: --model parameter propagation
        # =========================================================================
        # 3A: Explicit --model flag
        st_cli = implement_spawn_entrypoint(["01", "--model", "pro", "--root", str(self.temp_dir)])
        self.assertEqual(st_cli.exit_code, 0)
        self.assertEqual(st_cli.model, "pro")

        # 3B: Environment variable propagation when --model flag omitted
        self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "None")
        old_env = os.environ.get("AGY_WORKER_MODEL")
        try:
            os.environ["AGY_WORKER_MODEL"] = "flash_lite"
            st_env = implement_spawn_entrypoint(["02", "--root", str(self.temp_dir)])
            self.assertEqual(st_env.exit_code, 0)
            self.assertEqual(st_env.model, "flash_lite")
        finally:
            if old_env is not None:
                os.environ["AGY_WORKER_MODEL"] = old_env
            else:
                os.environ.pop("AGY_WORKER_MODEL", None)

        # 3C: Default model inheritance when --model flag omitted and AGY_WORKER_MODEL unset
        self._create_ticket("03-cache.md", "03", "Cache Service", "ready-for-agent", "None")
        st_default = implement_spawn_entrypoint(["03", "--root", str(self.temp_dir)])
        self.assertEqual(st_default.exit_code, 0)
        self.assertEqual(st_default.model, "inherit")

        # 3D: [ERR-MODEL-01] Empty or whitespace-only --model argument returns exit code 1 with diagnostic
        st_err_empty = implement_spawn_entrypoint(["01", "--model", "", "--root", str(self.temp_dir)])
        self.assertEqual(st_err_empty.exit_code, 1)
        self.assertIn("🛑 [ERR-CONFIG-FAILED] Invalid model configuration", st_err_empty.message)

        st_err_ws = implement_spawn_entrypoint(["01", "--model", "   ", "--root", str(self.temp_dir)])
        self.assertEqual(st_err_ws.exit_code, 1)
        self.assertIn("🛑 [ERR-CONFIG-FAILED] Invalid model configuration", st_err_ws.message)

    def test_starter_prompt_and_model_overrides_markdown_links_and_shorthands(self) -> None:
        """
        Validates markdown link syntax, raw filename, and integer/shorthand ticket identifiers.
        """
        self._create_ticket("03-api.md", "03", "API Routing", "ready-for-agent", "None")
        expected = "/implement .scratch/test-feature/issues/03-api.md"

        # Markdown link
        p_link = build_worker_prompt("[03](.scratch/test-feature/issues/03-api.md)")
        self.assertEqual(p_link, expected)

        # Raw filename with feature_dir
        p_file = build_worker_prompt("03-api.md", feature_dir=self.feature_dir)
        self.assertEqual(p_file, expected)

        # Prefixed shorthand #03, ticket-03
        p_hash = build_worker_prompt("#03", root_dir=self.temp_dir)
        self.assertEqual(p_hash, expected)

        p_prefixed = build_worker_prompt("ticket-03", root_dir=self.temp_dir)
        self.assertEqual(p_prefixed, expected)

    def test_starter_prompt_and_model_overrides_matrix(self) -> None:
        """
        Validates full precedence matrix of explicit flag, env var, and default model.
        """
        matrix = [
            # (flag, env_val, expected)
            (None, None, "inherit"),
            (None, "", "inherit"),
            (None, "   ", "inherit"),
            (None, "flash_lite", "flash_lite"),
            (None, "inherit", "inherit"),
            ("", None, "inherit"),
            ("", "", "inherit"),
            ("   ", "flash_lite", "flash_lite"),
            ("pro", None, "pro"),
            ("pro", "", "pro"),
            ("pro", "flash_lite", "pro"),  # Flag overrides env var
            ("pro", "inherit", "pro"),     # Flag overrides env var
            ("inherit", "pro", "inherit"),
        ]

        for flag, env_val, expected in matrix:
            env = {"AGY_WORKER_MODEL": env_val} if env_val is not None else {}
            with self.subTest(flag=flag, env_val=env_val, expected=expected):
                resolved = resolve_worker_model(flag, env=env)
                self.assertEqual(resolved, expected)


class TestProgrammaticConversationSpawnerAndFallback(unittest.TestCase):
    """
    Ticket 10: Programmatic Conversation Spawner & Binary Fallback.
    Validates [SPAWN-01] and [ERR-SPAWN-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_spawner_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.log_file = Path(self.temp_dir) / "mock_agentapi.log"

        # Create mock agentapi runner script
        self.mock_script.write_text(
            f"""#!/usr/bin/env python3
import json
import os
import sys

log_file = {repr(str(self.log_file))}
with open(log_file, "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv) + "\\n")

mode = os.environ.get("MOCK_AGENTAPI_MODE", "success")
if mode == "success":
    schema = os.environ.get("MOCK_AGENTAPI_SCHEMA", "nested")
    uuid_val = os.environ.get("MOCK_AGENTAPI_UUID", "11111111-2222-3333-4444-555555555555")
    if schema == "nested":
        res = {{"response": {{"newConversation": {{"prompt": sys.argv[-1] if len(sys.argv) > 1 else "", "conversationId": uuid_val}}}}}}
    elif schema == "direct":
        res = {{"conversationId": uuid_val}}
    elif schema == "response_direct":
        res = {{"response": {{"conversationId": uuid_val}}}}
    elif schema == "raw_uuid":
        sys.stdout.write(uuid_val + "\\n")
        sys.exit(0)
    elif schema == "invalid_json":
        sys.stdout.write("Not json output\\n")
        sys.exit(0)
    elif schema == "missing_id":
        res = {{"response": {{"newConversation": {{"status": "ok"}}}}}}
    else:
        res = {{"conversationId": uuid_val}}
    sys.stdout.write(json.dumps(res) + "\\n")
    sys.exit(0)
elif mode == "error":
    sys.stderr.write("agentapi: daemon unreachable: connection refused\\n")
    sys.exit(1)
elif mode == "permission_error":
    sys.stderr.write("PermissionDenied: invalid session token\\n")
    sys.exit(2)
else:
    sys.exit(0)
""",
            encoding="utf-8",
        )
        self.mock_script.chmod(0o755)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n\n"
            f"## Details\n"
            f"Implementation details for {title}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self, tickets: Sequence[tuple[str, str, str, str]]) -> Path:
        tg = self.feature_dir / "task-graph.md"
        rows = []
        for tid, title, st, commit in tickets:
            icon = "🟡" if st == "in-progress" else ("✅" if st == "resolved" else "⏳")
            rows.append(f"| [{tid}](issues/{tid}.md) | {title} | None | {icon} {st} | {commit} |")
        tg_text = (
            "# Task Graph\n\n"
            "| Ticket | Title | Blocked By | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            + "\n".join(rows)
            + "\n"
        )
        tg.write_text(tg_text, encoding="utf-8")
        return tg

    def test_tab_spawn_and_binary_fallback(self) -> None:
        """
        Master test case covering [SPAWN-01] and [ERR-SPAWN-01]:
        1. Subprocess agentapi invocation, JSON response parsing, and UUID extraction.
        2. CLI argument serialization (--title, --model, prompt).
        3. Binary missing (FileNotFoundError) handling and unclaim rollback.
        4. Non-zero exit code (CalledProcessError) handling and unclaim rollback.
        5. Invalid/missing conversationId handling and unclaim rollback.
        6. Actionable copy-pasteable 4-backtick bash fallback output.
        """
        # =========================================================================
        # 1. [SPAWN-01]: Successful Spawning and UUID Extraction Across Schemas
        # =========================================================================
        self._create_ticket(
            "10-programmatic-conversation-spawner.md",
            "10",
            "Programmatic Conversation Spawner & Binary Fallback",
            status="in-progress",
        )
        self._create_task_graph([
            ("10", "Programmatic Conversation Spawner & Binary Fallback", "in-progress", "-")
        ])

        # 1A: Standard nested schema response.newConversation.conversationId
        expected_uuid = "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
        os.environ["MOCK_AGENTAPI_MODE"] = "success"
        os.environ["MOCK_AGENTAPI_SCHEMA"] = "nested"
        os.environ["MOCK_AGENTAPI_UUID"] = expected_uuid

        res = spawn_conversation_tab(
            "10",
            root_dir=self.temp_dir,
            model="flash",
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertIsInstance(res, SpawnTabResult)
        self.assertTrue(res.success)
        self.assertTrue(res.is_success)
        self.assertTrue(bool(res))
        self.assertEqual(res.ticket_id, "10")
        self.assertEqual(res.conversation_id, expected_uuid)
        self.assertEqual(res.conversationId, expected_uuid)
        self.assertIsNone(res.fallback_command)
        self.assertEqual(res.rolled_back, [])

        # Verify tuple unpacking (success, conversation_id)
        s, c = res
        self.assertTrue(s)
        self.assertEqual(c, expected_uuid)

        # 1B: Verify captured CLI arguments
        self.assertTrue(self.log_file.exists())
        lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        last_args = json.loads(lines[-1])
        # last_args should contain: ["...mock_agentapi.py", "new-conversation", "--title=...", "--model=...", prompt]
        self.assertIn("new-conversation", last_args)
        title_arg = [arg for arg in last_args if arg.startswith("--title=")]
        self.assertTrue(len(title_arg) > 0)
        self.assertIn("Tiket-10: Programmatic Conversation Spawner & Binary Fallback", title_arg[0])
        model_arg = [arg for arg in last_args if arg.startswith("--model=")]
        self.assertTrue(len(model_arg) > 0)
        self.assertEqual(model_arg[0], "--model=flash")
        prompt_arg = last_args[-1]
        self.assertEqual(
            prompt_arg,
            "/implement .scratch/test-feature/issues/10-programmatic-conversation-spawner.md",
        )

        # 1C: Direct schema {"conversationId": uuid}
        os.environ["MOCK_AGENTAPI_SCHEMA"] = "direct"
        os.environ["MOCK_AGENTAPI_UUID"] = "direct-uuid-2222-3333-4444-555555555555"
        res_direct = spawn_conversation_tab(
            "10",
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_direct.success)
        self.assertEqual(res_direct.conversation_id, "direct-uuid-2222-3333-4444-555555555555")

        # 1D: Direct response schema {"response": {"conversationId": uuid}}
        os.environ["MOCK_AGENTAPI_SCHEMA"] = "response_direct"
        os.environ["MOCK_AGENTAPI_UUID"] = "resp-uuid-3333-4444-5555-666666666666"
        res_resp = spawn_conversation_tab(
            "10",
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_resp.success)
        self.assertEqual(res_resp.conversation_id, "resp-uuid-3333-4444-5555-666666666666")

        # 1E: Custom model override and custom title override
        os.environ["MOCK_AGENTAPI_SCHEMA"] = "nested"
        res_custom = spawn_conversation_tab(
            "10",
            root_dir=self.temp_dir,
            model="pro",
            title="Tiket-10: Custom Spawner Test",
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_custom.success)
        lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        last_args = json.loads(lines[-1])
        self.assertIn("--model=pro", last_args)
        self.assertIn("--title=Tiket-10: Custom Spawner Test", last_args)

        # =========================================================================
        # 2. [ERR-SPAWN-01]: Missing Binary (FileNotFoundError) & Unclaim Rollback
        # =========================================================================
        # Reset ticket 10 to in-progress to verify rollback
        t10_path = self.issues_dir / "10-programmatic-conversation-spawner.md"
        t10_path.write_text(
            "# 10: Programmatic Conversation Spawner & Binary Fallback\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** None\n\n"
            "Implementation details.\n",
            encoding="utf-8",
        )
        self._create_task_graph([
            ("10", "Programmatic Conversation Spawner & Binary Fallback", "in-progress", "-")
        ])

        missing_bin = str(Path(self.temp_dir) / "nonexistent_agentapi_bin_xyz")
        res_missing = spawn_conversation_tab(
            "10",
            root_dir=self.temp_dir,
            executable=missing_bin,
        )

        self.assertFalse(res_missing.success)
        self.assertFalse(res_missing.is_success)
        self.assertFalse(bool(res_missing))
        self.assertIsNone(res_missing.conversation_id)
        self.assertEqual(res_missing.ticket_id, "10")
        self.assertEqual(res_missing.rolled_back, ["10"])

        # Verify 4-backtick bash block format in fallback_command
        self.assertIsNotNone(res_missing.fallback_command)
        expected_fallback = (
            "````bash\n"
            "/implement .scratch/test-feature/issues/10-programmatic-conversation-spawner.md\n"
            "````"
        )
        self.assertEqual(res_missing.fallback_command, expected_fallback)
        self.assertIn("🛑 [ERR-SPAWN-FAILED]", res_missing.diagnostic)
        self.assertIn(expected_fallback, res_missing.diagnostic)

        # Verify disk unclaim rollback: ticket frontmatter transitioned to ready-for-agent
        c10_after = t10_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", c10_after)

        # Verify task-graph.md transitioned to ready-for-agent
        tg_after = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("ready-for-agent", tg_after)

        # =========================================================================
        # 3. [ERR-SPAWN-01]: Process Non-Zero Exit (CalledProcessError) & Rollback
        # =========================================================================
        # Set ticket back to in-progress
        t10_path.write_text(
            "# 10: Programmatic Conversation Spawner & Binary Fallback\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** None\n\n"
            "Implementation details.\n",
            encoding="utf-8",
        )
        self._create_task_graph([
            ("10", "Programmatic Conversation Spawner & Binary Fallback", "in-progress", "-")
        ])

        os.environ["MOCK_AGENTAPI_MODE"] = "error"
        res_error = spawn_conversation_tab(
            "10",
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertFalse(res_error.success)
        self.assertIsNone(res_error.conversation_id)
        self.assertEqual(res_error.rolled_back, ["10"])
        self.assertIsNotNone(res_error.fallback_command)
        self.assertIn("daemon unreachable", res_error.diagnostic)
        self.assertIn(expected_fallback, res_error.diagnostic)

        # Verify disk unclaim rollback
        c10_err_after = t10_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", c10_err_after)
        tg_err_after = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("ready-for-agent", tg_err_after)

        # =========================================================================
        # 4. [ERR-SPAWN-01]: Invalid JSON / Missing conversationId & Rollback
        # =========================================================================
        t10_path.write_text(
            "# 10: Programmatic Conversation Spawner & Binary Fallback\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** None\n\n"
            "Implementation details.\n",
            encoding="utf-8",
        )
        self._create_task_graph([
            ("10", "Programmatic Conversation Spawner & Binary Fallback", "in-progress", "-")
        ])

        os.environ["MOCK_AGENTAPI_MODE"] = "success"
        os.environ["MOCK_AGENTAPI_SCHEMA"] = "missing_id"
        res_missing_id = spawn_conversation_tab(
            "10",
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertFalse(res_missing_id.success)
        self.assertIsNone(res_missing_id.conversation_id)
        self.assertEqual(res_missing_id.rolled_back, ["10"])
        self.assertIn("conversationId", res_missing_id.diagnostic)
        self.assertEqual(res_missing_id.fallback_command, expected_fallback)

        # Verify disk unclaim rollback
        c10_missing_after = t10_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** ready-for-agent", c10_missing_after)
        tg_missing_after = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("ready-for-agent", tg_missing_after)

    def test_tab_spawn_and_binary_fallback_edge_cases(self) -> None:
        """
        Validates edge cases for spawn_conversation_tab:
        1. Invocation with Path object directly.
        2. Invocation with ticket metadata dict directly.
        3. rollback_on_failure=False preserves in-progress state.
        4. Idempotent unclaim when ticket already neutral.
        5. display_fallback=True writes diagnostic to stderr.
        """
        t_path = self._create_ticket(
            "06-diagnostics.md",
            "06",
            "Diagnostics & Seam Isolation",
            status="in-progress",
        )
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "in-progress", "-")
        ])

        # 1. Invocation with Path object
        os.environ["MOCK_AGENTAPI_MODE"] = "success"
        os.environ["MOCK_AGENTAPI_SCHEMA"] = "direct"
        os.environ["MOCK_AGENTAPI_UUID"] = "path-uuid-4444-5555-6666-777777777777"
        res_path = spawn_conversation_tab(
            t_path,
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_path.success)
        self.assertEqual(res_path.ticket_id, "06")
        self.assertEqual(res_path.conversation_id, "path-uuid-4444-5555-6666-777777777777")

        # 2. Invocation with dict object
        ticket_dict = {
            "id": "06",
            "title": "Diagnostics & Seam Isolation",
            "path": t_path,
            "status": "in-progress",
        }
        res_dict = spawn_conversation_tab(
            ticket_dict,
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_dict.success)
        self.assertEqual(res_dict.ticket_id, "06")

        # 3. rollback_on_failure=False preserves in-progress status
        t_path.write_text(
            "# 06: Diagnostics & Seam Isolation\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** None\n\n"
            "Details.\n",
            encoding="utf-8",
        )
        os.environ["MOCK_AGENTAPI_MODE"] = "error"
        res_no_rollback = spawn_conversation_tab(
            "06",
            root_dir=self.temp_dir,
            rollback_on_failure=False,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertFalse(res_no_rollback.success)
        self.assertEqual(res_no_rollback.rolled_back, [])
        # Ticket remains in-progress
        c_no_rb = t_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** in-progress", c_no_rb)

        # 4. display_fallback=True writes to stderr
        import io
        from contextlib import redirect_stderr
        stderr_buf = io.StringIO()
        with redirect_stderr(stderr_buf):
            res_disp = spawn_conversation_tab(
                "06",
                root_dir=self.temp_dir,
                display_fallback=True,
                executable=[sys.executable, str(self.mock_script)],
            )
        self.assertFalse(res_disp.success)
        err_output = stderr_buf.getvalue()
        self.assertIn("🛑 [ERR-SPAWN-FAILED]", err_output)
        self.assertIn("````bash", err_output)

    def test_coordinator_model_inheritance_omits_cli_flag(self) -> None:
        """
        [MODEL-01], [MODEL-02], [EDGE-MODEL-01]:
        Validates that spawn_conversation_tab defaults model to 'inherit',
        omits --model CLI flag when model is 'inherit', passes --model=<name>
        when explicit model is provided, and SpawnTabResult/SpawnExitStatus default to 'inherit'.
        """
        t_path = self.issues_dir / "07-model-test.md"
        t_path.write_text(
            "# 07: Model Inheritance Test\n\n"
            "**Status:** ready-for-agent\n"
            "**Blocked by:** None\n\n"
            "Implementation details.\n",
            encoding="utf-8",
        )

        os.environ["MOCK_AGENTAPI_MODE"] = "success"
        os.environ["MOCK_AGENTAPI_SCHEMA"] = "nested"
        os.environ["MOCK_AGENTAPI_UUID"] = "model-uuid-7777-8888-9999-000000000000"

        # Case 1: Default model (omitted) -> defaults to 'inherit' and omits --model in agentapi command
        res_default = spawn_conversation_tab(
            "07",
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_default.success)
        self.assertEqual(res_default.model, "inherit")

        lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        last_args = json.loads(lines[-1])
        model_flags = [arg for arg in last_args if arg.startswith("--model=")]
        self.assertEqual(model_flags, [], "Must omit --model flag when inheriting coordinator model")

        # Case 2: Explicit model="inherit" -> omits --model in agentapi command
        res_inherit = spawn_conversation_tab(
            "07",
            model="inherit",
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_inherit.success)
        self.assertEqual(res_inherit.model, "inherit")

        lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        last_args = json.loads(lines[-1])
        model_flags = [arg for arg in last_args if arg.startswith("--model=")]
        self.assertEqual(model_flags, [], "Must omit --model flag when explicit model is 'inherit'")

        # Case 3: Explicit non-inherit model (e.g. 'pro') -> includes --model=pro
        res_pro = spawn_conversation_tab(
            "07",
            model="pro",
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_pro.success)
        self.assertEqual(res_pro.model, "pro")

        lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        last_args = json.loads(lines[-1])
        model_flags = [arg for arg in last_args if arg.startswith("--model=")]
        self.assertEqual(model_flags, ["--model=pro"], "Must pass --model=pro when explicit model is provided")

        # Case 4: Explicit non-inherit model (e.g. 'flash') -> includes --model=flash
        res_flash = spawn_conversation_tab(
            "07",
            model="flash",
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_flash.success)
        self.assertEqual(res_flash.model, "flash")

        lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        last_args = json.loads(lines[-1])
        model_flags = [arg for arg in last_args if arg.startswith("--model=")]
        self.assertEqual(model_flags, ["--model=flash"], "Must pass --model=flash when explicit model is 'flash'")

        # Case 5: Structured class defaults
        tab_res = SpawnTabResult(True, "07")
        self.assertEqual(tab_res.model, "inherit")

        exit_st = SpawnExitStatus(0)
        self.assertEqual(exit_st.model, "inherit")

    def test_main_flow_runbooks_model_inheritance(self) -> None:
        """
        [MODEL-01]: Main Flow skill runbooks must specify 'Model': 'inherit'
        and contain zero hardcoded 'Model': 'flash' overrides.
        """
        main_flow_runbooks = [
            REPO_ROOT / "skills" / "code-review" / "SKILL.md",
            REPO_ROOT / "skills" / "security-audit" / "SKILL.md",
            REPO_ROOT / "skills" / "implement" / "SKILL.md",
            REPO_ROOT / "skills" / "to-spec" / "SKILL.md",
        ]

        for rb_path in main_flow_runbooks:
            self.assertTrue(rb_path.exists(), f"{rb_path} must exist")
            content = rb_path.read_text(encoding="utf-8")
            self.assertNotIn(
                '"Model": "flash"',
                content,
                f"{rb_path} contains hardcoded 'Model': 'flash' override",
            )
            self.assertIn(
                '"Model": "inherit"',
                content,
                f"{rb_path} must specify 'Model': 'inherit'",
            )



class TestOneWayContractAndSingleTicketSafety(unittest.TestCase):
    """
    Ticket 11: One-Way Worker Termination & Single-Ticket Safety.
    Validates [SPAWN-03] and [CONC-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_oneway_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.log_file = Path(self.temp_dir) / "mock_agentapi.log"

        # Create mock agentapi runner script
        self.mock_script.write_text(
            f"""#!/usr/bin/env python3
import json
import os
import sys

log_file = {repr(str(self.log_file))}
with open(log_file, "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv) + "\\n")

mode = os.environ.get("MOCK_AGENTAPI_MODE", "success")
if mode == "success":
    uuid_val = os.environ.get("MOCK_AGENTAPI_UUID", "cccccccc-1111-2222-3333-444444444444")
    res = {{"response": {{"newConversation": {{"prompt": sys.argv[-1] if len(sys.argv) > 1 else "", "conversationId": uuid_val}}}}}}
    sys.stdout.write(json.dumps(res) + "\\n")
    sys.exit(0)
elif mode == "error":
    sys.stderr.write("agentapi: connection refused\\n")
    sys.exit(1)
else:
    sys.exit(0)
""",
            encoding="utf-8",
        )
        self.mock_script.chmod(0o755)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n\n"
            f"## Details\n"
            f"Implementation details for {title}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self, tickets: Sequence[tuple[str, str, str, str]]) -> Path:
        tg = self.feature_dir / "task-graph.md"
        rows = []
        for tid, title, st, commit in tickets:
            icon = "🟡" if st == "in-progress" else ("✅" if st == "resolved" else "⏳")
            rows.append(f"| [{tid}](issues/{tid}.md) | {title} | None | {icon} {st} | {commit} |")
        tg_text = (
            "# Task Graph\n\n"
            "| Ticket | Title | Blocked By | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            + "\n".join(rows)
            + "\n"
        )
        tg.write_text(tg_text, encoding="utf-8")
        return tg

    def test_one_way_contract_and_single_ticket_safety(self) -> None:
        """
        Master test case validating [SPAWN-03] and [CONC-01]:
        1. [SPAWN-03]: enforce_one_way_contract validates prompt payloads, strictly rejecting
           cross-conversation IPC directives (`agentapi send-message`, `agentapi send`,
           `agentapi_client`, `connectrpc`, `--callback`, `webhook`, `notify-parent`).
        2. [SPAWN-03]: Contract result implements truthiness, iteration unpacking, and equality.
        3. [SPAWN-03]: Calling spawn_conversation_tab with IPC directive rejects tab creation,
           rolls back claimed ticket, and emits 🛑 [ERR-ONE-WAY-CONTRACT].
        4. [CONC-01]: Single-ticket execution (/implement-spawn 06) spawns exactly one fresh tab,
           updates disk frontmatter and task-graph.md to in-progress, and reports success cleanly.
        5. [CONC-01]: Command Center output contains NO multi-tab concurrency contention notices
           or Concurrency Advisory warnings.
        6. [CONC-01]: Single-ticket execution handles shorthand identifiers (#06, ticket-06).
        7. [CONC-01]: Single-ticket execution rolls back cleanly upon spawn subprocess failure.
        """
        # =========================================================================
        # 1. [SPAWN-03]: enforce_one_way_contract Contract Verification
        # =========================================================================
        valid_prompt_1 = "/implement .scratch/test-feature/issues/06-diagnostics.md"
        valid_prompt_2 = "/implement .scratch/feature/issues/11-one-way.md"

        res_v1 = enforce_one_way_contract(valid_prompt_1)
        self.assertIsInstance(res_v1, OneWayContractResult)
        self.assertTrue(res_v1.is_valid)
        self.assertTrue(res_v1.valid)
        self.assertTrue(bool(res_v1))
        self.assertEqual(res_v1, True)
        self.assertEqual(res_v1.violations, [])
        self.assertIn("satisfied", res_v1.diagnostic.lower())

        # Unpacking support
        valid_bool, valid_diag = res_v1
        self.assertTrue(valid_bool)
        self.assertIn("satisfied", valid_diag.lower())

        # Forbidden IPC directives
        forbidden_prompts = [
            "/implement .scratch/test/issues/01.md\nagentapi send-message conv-123 done",
            "/implement .scratch/test/issues/01.md --callback=http://localhost:8080/done",
            "/implement .scratch/test/issues/01.md\nReport-Back: agentapi_client.py send conv-999",
            "/implement .scratch/test/issues/01.md with connectrpc return channel",
            "/implement .scratch/test/issues/01.md --webhook https://example.com/callback",
            "/implement .scratch/test/issues/01.md and notify-parent on exit",
            "/implement .scratch/test/issues/01.md with commandCenterConversationId=xyz",
        ]

        for bad_prompt in forbidden_prompts:
            res_bad = enforce_one_way_contract(bad_prompt)
            self.assertFalse(res_bad.is_valid, f"Prompt should be invalid: {bad_prompt}")
            self.assertFalse(bool(res_bad))
            self.assertEqual(res_bad, False)
            self.assertTrue(len(res_bad.violations) > 0)
            self.assertIn("🛑 [ERR-ONE-WAY-CONTRACT]", res_bad.diagnostic)

            # raise_on_violation=True must raise ValueError
            with self.assertRaises(ValueError) as cm:
                enforce_one_way_contract(bad_prompt, raise_on_violation=True)
            self.assertIn("🛑 [ERR-ONE-WAY-CONTRACT]", str(cm.exception))

        # =========================================================================
        # 2. [SPAWN-03]: spawn_conversation_tab Rejects IPC & Rolls Back
        # =========================================================================
        t06 = self._create_ticket(
            "06-diagnostics.md",
            "06",
            "Diagnostics & Seam Isolation",
            status="in-progress",
        )
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "in-progress", "-")
        ])

        bad_ipc_prompt = "/implement .scratch/test-feature/issues/06-diagnostics.md\nagentapi send-message cc-123"
        res_spawn_bad = spawn_conversation_tab(
            "06",
            prompt=bad_ipc_prompt,
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertFalse(res_spawn_bad.success)
        self.assertIn("🛑 [ERR-ONE-WAY-CONTRACT]", res_spawn_bad.diagnostic)
        self.assertEqual(res_spawn_bad.rolled_back, ["06"])
        # Check ticket rolled back on disk to ready-for-agent
        self.assertIn("**Status:** ready-for-agent", t06.read_text(encoding="utf-8"))

        # =========================================================================
        # 3. [CONC-01]: Single-Ticket Safe Execution Path (Clean Tab Spawning)
        # =========================================================================
        expected_uuid = "99999999-8888-7777-6666-555555555555"
        os.environ["MOCK_AGENTAPI_MODE"] = "success"
        os.environ["MOCK_AGENTAPI_UUID"] = expected_uuid

        status_single = implement_spawn_entrypoint(
            ["06", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertEqual(status_single.exit_code, 0)
        self.assertEqual(status_single.target_tickets, ["06"])
        self.assertEqual(len(status_single.spawned_conversations), 1)
        self.assertEqual(status_single.spawned_conversations.get("06"), expected_uuid)

        # Ticket and task graph updated to in-progress
        self.assertIn("**Status:** in-progress", t06.read_text(encoding="utf-8"))
        tg_content = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("🟡 in-progress", tg_content)

        # Command Center message confirms single tab launch
        self.assertIn("06", status_single.message)
        self.assertIn(expected_uuid, status_single.message)

        # [CONC-01]: Asserts ZERO multi-tab concurrency contention notices
        self.assertNotIn("Concurrency Advisory", status_single.message)
        self.assertNotIn("concurrency contention", status_single.message.lower())
        self.assertNotIn("shared working tree risks", status_single.message.lower())

        # =========================================================================
        # 4. [CONC-01]: Shorthand Identifiers (#06, ticket-06) Single-Ticket Execution
        # =========================================================================
        # Reset ticket to ready-for-agent first
        t06.write_text(
            "# 06: Diagnostics & Seam Isolation\n\n**Status:** ready-for-agent\n**Blocked by:** None\n",
            encoding="utf-8",
        )
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "ready-for-agent", "-")
        ])

        status_shorthand = implement_spawn_entrypoint(
            ["#06", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertEqual(status_shorthand.exit_code, 0)
        self.assertEqual(status_shorthand.target_tickets, ["06"])
        self.assertEqual(status_shorthand.spawned_conversations.get("06"), expected_uuid)
        self.assertNotIn("Concurrency Advisory", status_shorthand.message)

        # =========================================================================
        # 5. [CONC-01]: Single-Ticket Failure Rolls Back Cleanly
        # =========================================================================
        # Set ticket back to ready-for-agent
        t06.write_text(
            "# 06: Diagnostics & Seam Isolation\n\n**Status:** ready-for-agent\n**Blocked by:** None\n",
            encoding="utf-8",
        )
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "ready-for-agent", "-")
        ])

        os.environ["MOCK_AGENTAPI_MODE"] = "error"
        status_err = implement_spawn_entrypoint(
            ["06", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertEqual(status_err.exit_code, 1)
        self.assertEqual(status_err.spawned_conversations, {})
        # Verify rolled back on disk to ready-for-agent
        self.assertIn("**Status:** ready-for-agent", t06.read_text(encoding="utf-8"))
        tg_err = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("ready-for-agent", tg_err)
        # Verify fallback command in diagnostic message
        self.assertIn("````bash", status_err.message)
        self.assertIn("/implement", status_err.message)



class TestConcurrencyAdvisoryAndBatchGovernor(unittest.TestCase):
    """
    Ticket 12: Concurrency Advisory & Excessive Batch Governor.
    Validates [CONC-02] and [ERR-CONC-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_governor_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.log_file = Path(self.temp_dir) / "mock_agentapi.log"

        # Create mock agentapi runner script with unique conversationId per ticket
        mock_code = (
            "#!/usr/bin/env python3\n"
            "import json\n"
            "import os\n"
            "import re\n"
            "import sys\n\n"
            f"log_file = {repr(str(self.log_file))}\n"
            "with open(log_file, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(sys.argv) + '\\n')\n\n"
            "mode = os.environ.get('MOCK_AGENTAPI_MODE', 'success')\n"
            "if mode == 'success':\n"
            "    prefix = os.environ.get('MOCK_AGENTAPI_UUID_PREFIX', 'aaaaaaaa-bbbb-cccc-dddd')\n"
            "    ticket_id = '00'\n"
            "    for arg in sys.argv:\n"
            "        if arg.startswith('--title='):\n"
            "            m = re.search(r'\\b(\\d{1,3})\\b', arg)\n"
            "            if m:\n"
            "                ticket_id = m.group(1)\n"
            "    uuid_val = f\"{prefix}-{ticket_id.zfill(12)}\"\n"
            "    res = {'response': {'newConversation': {'prompt': sys.argv[-1] if len(sys.argv) > 1 else '', 'conversationId': uuid_val}}}\n"
            "    sys.stdout.write(json.dumps(res) + '\\n')\n"
            "    sys.exit(0)\n"
            "elif mode == 'error':\n"
            "    sys.stderr.write('agentapi: connection refused\\n')\n"
            "    sys.exit(1)\n"
            "else:\n"
            "    sys.exit(0)\n"
        )
        self.mock_script.write_text(mock_code, encoding="utf-8")
        self.mock_script.chmod(0o755)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None",
        seam: str = "scripts/example.py",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Seam:** {seam}\n\n"
            f"## Details\n"
            f"Implementation details for {title}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self, tickets: Sequence[tuple[str, str, str, str]]) -> Path:
        tg = self.feature_dir / "task-graph.md"
        rows = []
        for tid, title, st, commit in tickets:
            icon = "🟡" if st == "in-progress" else ("✅" if st == "resolved" else "⏳")
            rows.append(f"| [{tid}](issues/{tid}.md) | {title} | None | {icon} {st} | {commit} |")
        tg_text = (
            "# Task Graph\n\n"
            "| Ticket | Title | Blocked By | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            + "\n".join(rows)
            + "\n"
        )
        tg.write_text(tg_text, encoding="utf-8")
        return tg

    def test_concurrency_advisory_and_batch_governor_unit_functions(self) -> None:
        """
        Unit tests for format_concurrency_advisory and check_concurrency_governor.
        """
        # 1. format_concurrency_advisory formatting and contents
        adv_multi = format_concurrency_advisory(["06", "10"])
        self.assertIn("Concurrency Advisory", adv_multi)
        self.assertIn("Shared Working Tree Risks", adv_multi)
        self.assertIn("06, 10", adv_multi)
        self.assertIn("physical working tree", adv_multi)
        self.assertIn("git index", adv_multi)
        self.assertIn("orthogonal module seams", adv_multi)
        self.assertIn("git index lock contention", adv_multi)

        # Generic advisory with no targets
        adv_empty = format_concurrency_advisory()
        self.assertIn("Concurrency Advisory", adv_empty)
        self.assertIn("physical working tree", adv_empty)

        # 2. check_concurrency_governor boundaries and attributes
        self.assertEqual(DEFAULT_MAX_CONCURRENCY, 5)

        # Under or equal to threshold -> allowed
        res_ok = check_concurrency_governor(["01", "02", "03", "04", "05"])
        self.assertTrue(res_ok.allowed)
        self.assertTrue(bool(res_ok))
        self.assertEqual(res_ok.ticket_count, 5)
        self.assertEqual(res_ok.threshold, 5)
        self.assertFalse(res_ok.forced)
        self.assertIn("permitted", res_ok.diagnostic.lower())

        # Unpacking support
        allowed, diag = res_ok
        self.assertTrue(allowed)
        self.assertIsInstance(diag, str)

        # Exceeds threshold without force -> rejected with [ERR-CONC-01]
        res_exceed = check_concurrency_governor(["01", "02", "03", "04", "05", "06"], is_frontier=True)
        self.assertFalse(res_exceed.allowed)
        self.assertFalse(bool(res_exceed))
        self.assertEqual(res_exceed.ticket_count, 6)
        self.assertIn("🛑 [ERR-CONC-01]", res_exceed.diagnostic)
        self.assertIn("unblocked frontier contains 6", res_exceed.diagnostic)
        self.assertIn(">5 concurrent tabs threshold", res_exceed.diagnostic)
        self.assertIn("git index lock contention", res_exceed.diagnostic)
        self.assertIn("workspace thrashing", res_exceed.diagnostic)
        self.assertIn("--limit", res_exceed.diagnostic)
        self.assertIn("--force", res_exceed.diagnostic)

        # Exceeds threshold with force=True -> allowed
        res_forced = check_concurrency_governor(["01", "02", "03", "04", "05", "06"], force=True)
        self.assertTrue(res_forced.allowed)
        self.assertTrue(res_forced.forced)
        self.assertIn("override", res_forced.diagnostic.lower())

        # Custom threshold
        res_custom = check_concurrency_governor(["01", "02", "03"], threshold=2)
        self.assertFalse(res_custom.allowed)
        self.assertEqual(res_custom.threshold, 2)

    def test_concurrency_advisory_and_batch_governor(self) -> None:
        """
        Integration test validating [CONC-02] and [ERR-CONC-01] through implement_spawn_entrypoint:
        1. [CONC-02]: Multi-ticket spawning (/implement-spawn 06 10) outputs Concurrency Advisory
           alerting operator to shared working tree risks and reminding to ensure orthogonal seams.
        2. [ERR-CONC-01]: Unblocked frontier > 5 parallel tickets halts automatic unbounded spawning
           with 🛑 [ERR-CONC-01], leaving all tickets in ready-for-agent without mutating disk state.
        3. [ERR-CONC-01]: Safe batching via --limit caps frontier tickets and spawns safely.
        4. [ERR-CONC-01]: Operator override via --force allows launching full batch.
        5. [ERR-CONC-01]: Explicit multi-ticket list > 5 tickets halts unless --force is passed.
        """
        # =========================================================================
        # 1. [CONC-02]: Multi-Ticket Spawn with Concurrency Advisory
        # =========================================================================
        t06 = self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", seam="scripts/diag.py")
        t10 = self._create_ticket("10-spawner.md", "10", "Conversation Spawner", seam="scripts/spawn.py")
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "ready-for-agent", "-"),
            ("10", "Conversation Spawner", "ready-for-agent", "-"),
        ])

        status_multi = implement_spawn_entrypoint(
            ["06", "10", "--allow-shared-tree", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertEqual(status_multi.exit_code, 0)
        self.assertEqual(status_multi.target_tickets, ["06", "10"])
        self.assertEqual(len(status_multi.spawned_conversations), 2)
        self.assertIn("06", status_multi.spawned_conversations)
        self.assertIn("10", status_multi.spawned_conversations)

        # [CONC-02]: Asserts prominent Concurrency Advisory notice in output
        self.assertIn("Concurrency Advisory", status_multi.message)
        self.assertIn("shared working tree risks", status_multi.message.lower())
        self.assertIn("orthogonal module seams", status_multi.message.lower())
        self.assertIn("git index", status_multi.message.lower())

        # Verify tickets claimed on disk
        self.assertIn("**Status:** in-progress", t06.read_text(encoding="utf-8"))
        self.assertIn("**Status:** in-progress", t10.read_text(encoding="utf-8"))

        # Clean up tickets 06 and 10 (and reset state.json so next scenario starts fresh)
        t06.unlink()
        t10.unlink()
        (self.feature_dir / "state.json").unlink(missing_ok=True)

        # =========================================================================
        # 2. [ERR-CONC-01]: Unblocked Frontier > 5 Tickets Rejected by Governor
        # =========================================================================
        # Create 6 unblocked tickets
        tickets_info: list[tuple[str, str, str, str]] = []
        ticket_paths: list[Path] = []
        for i in range(1, 7):
            tid = f"{i:02d}"
            title = f"Task Slice {tid}"
            p = self._create_ticket(f"{tid}-task.md", tid, title, seam=f"scripts/slice_{tid}.py")
            ticket_paths.append(p)
            tickets_info.append((tid, title, "ready-for-agent", "-"))

        self._create_task_graph(tickets_info)

        # Invoke --frontier --allow-shared-tree without batch limits
        status_frontier_halt = implement_spawn_entrypoint(
            ["--frontier", "--allow-shared-tree", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        # Engine MUST halt unbounded spawning with exit code 1
        self.assertEqual(status_frontier_halt.exit_code, 1)
        self.assertEqual(status_frontier_halt.spawned_conversations, {})

        # Message MUST contain [ERR-CONC-01] and excessive concurrency diagnostics
        self.assertIn("🛑 [ERR-CONC-01]", status_frontier_halt.message)
        self.assertIn("unblocked frontier contains 6", status_frontier_halt.message)
        self.assertIn(">5 concurrent tabs threshold", status_frontier_halt.message)
        self.assertIn("git index lock contention", status_frontier_halt.message)
        self.assertIn("workspace thrashing", status_frontier_halt.message)
        self.assertIn("--limit", status_frontier_halt.message)
        self.assertIn("--force", status_frontier_halt.message)

        # Zero disk state mutation: ALL tickets remain ready-for-agent!
        for p in ticket_paths:
            self.assertIn("**Status:** ready-for-agent", p.read_text(encoding="utf-8"))
        tg_content = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertNotIn("🟡 in-progress", tg_content)

        # =========================================================================
        # 3. [ERR-CONC-01]: Safe Batching via --limit (e.g. --limit 3)
        # =========================================================================
        status_limit = implement_spawn_entrypoint(
            ["--frontier", "--allow-shared-tree", "--limit", "3", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertEqual(status_limit.exit_code, 0)
        self.assertEqual(status_limit.target_tickets, ["01", "02", "03"])
        self.assertEqual(len(status_limit.spawned_conversations), 3)

        # 3 tabs spawned -> includes Concurrency Advisory
        self.assertIn("Concurrency Advisory", status_limit.message)
        self.assertIn("orthogonal module seams", status_limit.message.lower())

        # First 3 tickets claimed, remaining 3 still ready-for-agent
        self.assertIn("**Status:** in-progress", ticket_paths[0].read_text(encoding="utf-8"))
        self.assertIn("**Status:** in-progress", ticket_paths[1].read_text(encoding="utf-8"))
        self.assertIn("**Status:** in-progress", ticket_paths[2].read_text(encoding="utf-8"))
        self.assertIn("**Status:** ready-for-agent", ticket_paths[3].read_text(encoding="utf-8"))
        self.assertIn("**Status:** ready-for-agent", ticket_paths[4].read_text(encoding="utf-8"))
        self.assertIn("**Status:** ready-for-agent", ticket_paths[5].read_text(encoding="utf-8"))

        # Reset all 6 tickets back to ready-for-agent
        for i, p in enumerate(ticket_paths):
            tid = f"{i+1:02d}"
            p.write_text(
                f"# {tid}: Task Slice {tid}\n\n**Status:** ready-for-agent\n**Blocked by:** None\n**Seam:** scripts/slice_{tid}.py\n",
                encoding="utf-8",
            )
        self._create_task_graph(tickets_info)

        # =========================================================================
        # 4. [ERR-CONC-01]: Operator Override via --force
        # =========================================================================
        status_forced = implement_spawn_entrypoint(
            ["--frontier", "--allow-shared-tree", "--force", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertEqual(status_forced.exit_code, 0)
        self.assertEqual(len(status_forced.spawned_conversations), 6)
        self.assertIn("Concurrency Advisory", status_forced.message)

        # Reset all 6 tickets back to ready-for-agent
        for i, p in enumerate(ticket_paths):
            tid = f"{i+1:02d}"
            p.write_text(
                f"# {tid}: Task Slice {tid}\n\n**Status:** ready-for-agent\n**Blocked by:** None\n**Seam:** scripts/slice_{tid}.py\n",
                encoding="utf-8",
            )
        self._create_task_graph(tickets_info)

        # =========================================================================
        # 5. [ERR-CONC-01]: Explicit Ticket List > 5 Tickets
        # =========================================================================
        status_explicit_over = implement_spawn_entrypoint(
            ["01", "02", "03", "04", "05", "06", "--allow-shared-tree", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertEqual(status_explicit_over.exit_code, 1)
        self.assertIn("🛑 [ERR-CONC-01]", status_explicit_over.message)
        self.assertIn(">5 concurrent tabs threshold", status_explicit_over.message)

        # With --force
        status_explicit_forced = implement_spawn_entrypoint(
            ["01", "02", "03", "04", "05", "06", "--allow-shared-tree", "--force", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertEqual(status_explicit_forced.exit_code, 0)
        self.assertEqual(len(status_explicit_forced.spawned_conversations), 6)
        self.assertIn("Concurrency Advisory", status_explicit_forced.message)


class TestSeamCollisionRejectionAndClaimRace(unittest.TestCase):
    """
    Validates [ERR-CONC-02] and [EDGE-CONC-01]:
    1. [ERR-CONC-02]: Physical Seam Collision Rejection on parallel multi-ticket spawn.
       - If two or more candidate tickets declare the same physical source file in **Seam:**,
         strictly reject simultaneous multi-tab dispatch with 🛑 [ERR-SEAM-COLLISION].
       - Detail conflicting ticket numbers and shared file path.
       - Advise operator that concurrent editing of the same file causes workspace thrashing and git lock contention.
       - Fall back to sequential execution: launch only the primary ticket and leave colliding tickets in ready-for-agent.
    2. [EDGE-CONC-01]: Concurrent claim race condition handling across parallel spawners.
       - When attempting to claim a ticket on disk, if another process has already transitioned the ticket to
         Status: in-progress, detect that the ticket is already in-progress (ℹ️ [EDGE-CLAIM-RACE]).
       - Safely bypass execution/spawning for that ticket with an informative message without crashing.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_seam_race_")
        self.script_path = REPO_ROOT / "scripts" / "implement-spawn.sh"
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)

        os.environ["MOCK_AGENTAPI_MODE"] = "success"
        os.environ.pop("MOCK_AGENTAPI_SCHEMA", None)
        os.environ.pop("MOCK_AGENTAPI_UUID", None)

        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.mock_log = Path(self.temp_dir) / "mock_agentapi.log"
        mock_code = (
            "#!/usr/bin/env python3\n"
            "import json, os, sys, re\n"
            f"log_file = r'{self.mock_log}'\n"
            "with open(log_file, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(sys.argv) + '\\n')\n\n"
            "mode = os.environ.get('MOCK_AGENTAPI_MODE', 'success')\n"
            "if mode == 'success':\n"
            "    prefix = os.environ.get('MOCK_AGENTAPI_UUID_PREFIX', 'aaaaaaaa-bbbb-cccc-dddd')\n"
            "    ticket_id = '00'\n"
            "    for arg in sys.argv:\n"
            "        if arg.startswith('--title='):\n"
            "            m = re.search(r'\\b(\\d{1,3})\\b', arg)\n"
            "            if m:\n"
            "                ticket_id = m.group(1)\n"
            "    uuid_val = f\"{prefix}-{ticket_id.zfill(12)}\"\n"
            "    res = {'response': {'newConversation': {'prompt': sys.argv[-1] if len(sys.argv) > 1 else '', 'conversationId': uuid_val}}}\n"
            "    sys.stdout.write(json.dumps(res) + '\\n')\n"
            "    sys.exit(0)\n"
            "elif mode == 'error':\n"
            "    sys.stderr.write('agentapi: connection refused\\n')\n"
            "    sys.exit(1)\n"
            "else:\n"
            "    sys.exit(0)\n"
        )
        self.mock_script.write_text(mock_code, encoding="utf-8")
        self.mock_script.chmod(0o755)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None",
        seam: str = "scripts/example.py",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Context:** docs/spec.md\n"
            f"**Seam:** {seam}\n"
            f"**Verification:** true\n\n"
            f"## Details\n"
            f"Implementation details for {title}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self, tickets: Sequence[tuple[str, str, str, str]]) -> Path:
        tg = self.feature_dir / "task-graph.md"
        rows = []
        for tid, title, st, commit in tickets:
            icon = "🟡" if st == "in-progress" else ("✅" if st == "resolved" else "⏳")
            rows.append(f"| [{tid}](issues/{tid}.md) | {title} | None | {icon} {st} | {commit} |")
        tg_text = (
            "# Task Graph\n\n"
            "| Ticket | Title | Blocked By | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            + "\n".join(rows)
            + "\n"
        )
        tg.write_text(tg_text, encoding="utf-8")
        return tg

    def test_seam_collision_rejection_and_claim_race_unit_seams(self) -> None:
        """
        Unit tests for extract_seam_file_path and detect_seam_collisions.
        """
        # 1. extract_seam_file_path normalization
        self.assertEqual(
            extract_seam_file_path("scripts/internal/implement_spawn.py#detect_seam_collisions"),
            "scripts/internal/implement_spawn.py",
        )
        self.assertEqual(
            extract_seam_file_path("./scripts/internal/foo.py#bar"),
            "scripts/internal/foo.py",
        )
        self.assertEqual(
            extract_seam_file_path("`scripts/internal/foo.py#bar`"),
            "scripts/internal/foo.py",
        )
        self.assertEqual(
            extract_seam_file_path("[scripts/internal/foo.py](file:///path/scripts/internal/foo.py#L10)"),
            "scripts/internal/foo.py",
        )
        self.assertEqual(
            extract_seam_file_path("scripts/internal/foo.py:123"),
            "scripts/internal/foo.py",
        )
        self.assertEqual(extract_seam_file_path("None"), "")
        self.assertEqual(extract_seam_file_path(""), "")

        # 2. detect_seam_collisions with in-memory dicts
        # Distinct seams -> no collision
        distinct_tickets = {
            "06": {"seam": "scripts/diag.py#func1", "status": "ready-for-agent"},
            "07": {"seam": "scripts/spawn.py#func2", "status": "ready-for-agent"},
        }
        res_distinct = detect_seam_collisions(["06", "07"], tickets=distinct_tickets)
        self.assertFalse(res_distinct.has_collision)
        self.assertFalse(bool(res_distinct))
        self.assertTrue(res_distinct.is_valid)
        self.assertEqual(res_distinct.allowed_targets, ["06", "07"])
        self.assertEqual(res_distinct.deferred_tickets, [])
        self.assertIn("no seam collisions", res_distinct.diagnostic.lower())

        # Colliding seams -> collision detected
        colliding_tickets = {
            "06": {"seam": "scripts/internal/implement_spawn.py#func_a", "status": "ready-for-agent"},
            "07": {"seam": "scripts/internal/implement_spawn.py#func_b", "status": "ready-for-agent"},
        }
        res_collision = detect_seam_collisions(["06", "07"], tickets=colliding_tickets)
        self.assertTrue(res_collision.has_collision)
        self.assertTrue(bool(res_collision))
        self.assertFalse(res_collision.is_valid)
        self.assertEqual(res_collision.primary_ticket, "06")
        self.assertEqual(res_collision.allowed_targets, ["06"])
        self.assertEqual(res_collision.deferred_tickets, ["07"])
        self.assertEqual(res_collision.colliding_tickets, ["06", "07"])
        self.assertEqual(
            res_collision.collisions,
            {"scripts/internal/implement_spawn.py": ["06", "07"]},
        )

        # Unpacking support
        has_col, diag = res_collision
        self.assertTrue(has_col)
        self.assertIsInstance(diag, str)

        # Diagnostic message assertions per [ERR-CONC-02]
        self.assertIn("🛑 [ERR-SEAM-COLLISION]", res_collision.diagnostic)
        self.assertIn("scripts/internal/implement_spawn.py", res_collision.diagnostic)
        self.assertIn("06", res_collision.diagnostic)
        self.assertIn("07", res_collision.diagnostic)
        self.assertIn("workspace thrashing", res_collision.diagnostic)
        self.assertIn("git lock contention", res_collision.diagnostic)
        self.assertIn("ready-for-agent", res_collision.diagnostic)

        # 3-ticket batch with 2 colliding
        batch_3 = {
            "06": {"seam": "scripts/shared.py#foo", "status": "ready-for-agent"},
            "07": {"seam": "scripts/shared.py#bar", "status": "ready-for-agent"},
            "08": {"seam": "scripts/other.py#baz", "status": "ready-for-agent"},
        }
        res_b3 = detect_seam_collisions(["06", "07", "08"], tickets=batch_3)
        self.assertTrue(res_b3.has_collision)
        self.assertEqual(res_b3.primary_ticket, "06")
        self.assertEqual(res_b3.allowed_targets, ["06"])
        self.assertEqual(res_b3.deferred_tickets, ["07"])

        # Single ticket -> no collision
        res_single = detect_seam_collisions(["06"], tickets=colliding_tickets)
        self.assertFalse(res_single.has_collision)
        self.assertEqual(res_single.allowed_targets, ["06"])

    def test_seam_collision_rejection_and_claim_race(self) -> None:
        """
        Master integration test validating [ERR-CONC-02] and [EDGE-CONC-01]:
        1. [ERR-CONC-02]: Invocation targeting multiple tickets declaring the same physical source file
           rejects simultaneous multi-tab dispatch with 🛑 [ERR-SEAM-COLLISION], launches only
           the primary ticket, and leaves colliding ticket(s) in ready-for-agent.
        2. [EDGE-CONC-01]: Concurrent claim race on disk detects already in-progress status,
           emits ℹ️ [EDGE-CLAIM-RACE], and safely bypasses execution without crashing.
        3. [EDGE-CONC-01]: Multi-target partial claim race claims non-conflicting ticket while safely
           bypassing the already claimed ticket.
        """
        # =========================================================================
        # 1. [ERR-CONC-02]: Physical Seam Collision Rejection & Sequential Fallback
        # =========================================================================
        t06 = self._create_ticket(
            "06-diagnostics.md",
            "06",
            "Diagnostics & Seam Isolation",
            status="ready-for-agent",
            seam="scripts/internal/implement_spawn.py#check_claim_conflicts",
        )
        t07 = self._create_ticket(
            "07-claiming.md",
            "07",
            "Atomic Ticket Claiming",
            status="ready-for-agent",
            seam="scripts/internal/implement_spawn.py#claim_tickets_atomic",
        )
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "ready-for-agent", "-"),
            ("07", "Atomic Ticket Claiming", "ready-for-agent", "-"),
        ])

        # Run implement_spawn_entrypoint with both colliding tickets
        status = implement_spawn_entrypoint(
            ["06", "07", "--allow-shared-tree", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        # Verification of [ERR-CONC-02]:
        # 1. Exit code 0 (sequential fallback launched primary ticket)
        self.assertEqual(status.exit_code, 0)

        # 2. Emits actionable collision error 🛑 [ERR-SEAM-COLLISION]
        self.assertIn("🛑 [ERR-SEAM-COLLISION]", status.message)
        self.assertIn("scripts/internal/implement_spawn.py", status.message)
        self.assertIn("06", status.message)
        self.assertIn("07", status.message)
        self.assertIn("workspace thrashing", status.message)
        self.assertIn("git lock contention", status.message)

        # 3. Launches ONLY the primary ticket (06)
        self.assertEqual(status.target_tickets, ["06"])
        self.assertEqual(len(status.spawned_conversations), 1)
        self.assertIn("06", status.spawned_conversations)
        self.assertNotIn("07", status.spawned_conversations)

        # 4. Disk state: Ticket 06 is claimed (in-progress), Ticket 07 remains ready-for-agent!
        self.assertIn("**Status:** in-progress", t06.read_text(encoding="utf-8"))
        self.assertIn("**Status:** ready-for-agent", t07.read_text(encoding="utf-8"))

        # Task graph reflects ticket 06 in-progress and ticket 07 untouched
        tg_text = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("🟡 in-progress", tg_text)
        self.assertIn("[06]", tg_text)

        # Reset ticket 06 back to ready-for-agent for next test phases
        t06.write_text(
            "# 06: Diagnostics & Seam Isolation\n\n**Status:** ready-for-agent\n**Blocked by:** None\n**Seam:** scripts/internal/implement_spawn.py#check_claim_conflicts\n",
            encoding="utf-8",
        )
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "ready-for-agent", "-"),
            ("07", "Atomic Ticket Claiming", "ready-for-agent", "-"),
        ])

        # =========================================================================
        # 2. [EDGE-CONC-01]: Concurrent Claim Race on Disk (claim_tickets_atomic)
        # =========================================================================
        # Simulate race: Process 1 has already transitioned ticket 06 to in-progress
        t06.write_text(
            "# 06: Diagnostics & Seam Isolation\n\n**Status:** in-progress\n**Blocked by:** None\n**Seam:** scripts/diag.py\n",
            encoding="utf-8",
        )

        # Process 2 attempts atomic claim on ticket 06
        claim_res = claim_tickets_atomic("06", root_dir=self.temp_dir)
        self.assertTrue(claim_res.success)
        self.assertTrue(claim_res.race_detected)
        self.assertEqual(claim_res.claimed_tickets, [])
        self.assertEqual(claim_res.bypassed_tickets, ["06"])
        self.assertIn("ℹ️ [EDGE-CLAIM-RACE]", claim_res.diagnostic)
        self.assertIn("06", claim_res.diagnostic)
        self.assertIn("already in-progress", claim_res.diagnostic)

        # Process 2 entrypoint execution safely bypasses without crashing (exit code 0)
        status_race = implement_spawn_entrypoint(
            ["06", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )
        # Either preflight or claim race safely handles already in-progress
        self.assertIn(status_race.exit_code, (0, 1))
        if status_race.exit_code == 0:
            self.assertIn("ℹ️ [EDGE-CLAIM-RACE]", status_race.message)
            self.assertEqual(len(status_race.spawned_conversations), 0)

        # =========================================================================
        # 3. [EDGE-CONC-01]: Multi-Target Partial Claim Race
        # =========================================================================
        # Ticket 06 is in-progress (claimed concurrently); Ticket 08 is ready-for-agent
        t08 = self._create_ticket(
            "08-unclaim.md",
            "08",
            "Atomic Ticket Unclaim",
            status="ready-for-agent",
            seam="scripts/other_slice.py",
        )
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "in-progress", "-"),
            ("08", "Atomic Ticket Unclaim", "ready-for-agent", "-"),
        ])

        claim_multi = claim_tickets_atomic(["06", "08"], root_dir=self.temp_dir)
        self.assertTrue(claim_multi.success)
        self.assertTrue(claim_multi.race_detected)
        self.assertEqual(claim_multi.claimed_tickets, ["08"])
        self.assertEqual(claim_multi.bypassed_tickets, ["06"])
        self.assertIn("ℹ️ [EDGE-CLAIM-RACE]", claim_multi.diagnostic)
        self.assertIn("06", claim_multi.diagnostic)
        self.assertIn("08", claim_multi.diagnostic)

        # Ticket 08 was claimed on disk
        self.assertIn("**Status:** in-progress", t08.read_text(encoding="utf-8"))


class TestConversationLinksAndPartialRollback(unittest.TestCase):
    """
    Ticket 14: Clickable Conversation Links & Partial Spawn Rollback.
    Validates [FEED-01] and [EDGE-FEED-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_feedback_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.log_file = Path(self.temp_dir) / "mock_agentapi.log"

        # Mock agentapi script that supports selective failure via MOCK_AGENTAPI_FAIL_TICKETS
        mock_code = (
            "#!/usr/bin/env python3\n"
            "import json\n"
            "import os\n"
            "import sys\n\n"
            f"log_file = {repr(str(self.log_file))}\n"
            "with open(log_file, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(sys.argv) + '\\n')\n\n"
            "mode = os.environ.get('MOCK_AGENTAPI_MODE', 'success')\n"
            "fail_raw = os.environ.get('MOCK_AGENTAPI_FAIL_TICKETS', '')\n"
            "fail_tickets = [t.strip() for t in fail_raw.split(',') if t.strip()]\n"
            "argv_str = ' '.join(sys.argv)\n"
            "should_fail = any(f'/{t}-' in argv_str or f'issues/{t}' in argv_str or f'Tiket-{t}' in argv_str or f'Ticket-{t}' in argv_str for t in fail_tickets)\n\n"
            "if mode == 'error' or should_fail:\n"
            "    sys.stderr.write('agentapi: external process failure or timeout\\n')\n"
            "    sys.exit(1)\n"
            "elif mode == 'success':\n"
            "    uuid_val = os.environ.get('MOCK_AGENTAPI_UUID', '')\n"
            "    if not uuid_val:\n"
            "        matched_t = [t for t in ['06', '07', '08', '09', '10', '11', '12', '13', '14'] if f'Tiket-{t}' in argv_str or f'issues/{t}' in argv_str]\n"
            "        tid = matched_t[0] if matched_t else '01'\n"
            "        uuid_val = f'11111111-2222-3333-4444-{int(tid):012d}'\n"
            "    res = {'response': {'newConversation': {'conversationId': uuid_val}}}\n"
            "    sys.stdout.write(json.dumps(res) + '\\n')\n"
            "    sys.exit(0)\n"
            "else:\n"
            "    sys.exit(0)\n"
        )
        self.mock_script.write_text(mock_code, encoding="utf-8")
        self.mock_script.chmod(0o755)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)
        if "MOCK_AGENTAPI_FAIL_TICKETS" in os.environ:
            del os.environ["MOCK_AGENTAPI_FAIL_TICKETS"]
        if "MOCK_AGENTAPI_UUID" in os.environ:
            del os.environ["MOCK_AGENTAPI_UUID"]

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None",
        seam: str = "scripts/example.py",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Context:** docs/spec.md\n"
            f"**Seam:** {seam}\n"
            f"**Verification:** true\n\n"
            f"## Details\n"
            f"Implementation details for {title}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self, tickets: Sequence[tuple[str, str, str, str]]) -> Path:
        tg = self.feature_dir / "task-graph.md"
        rows = []
        for tid, title, st, commit in tickets:
            icon = "🟡" if st == "in-progress" else ("✅" if st == "resolved" else "⏳")
            rows.append(f"| [{tid}](issues/{tid}.md) | {title} | None | {icon} {st} | {commit} |")
        tg_text = (
            "# Task Graph\n\n"
            "| Ticket | Title | Blocked By | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            + "\n".join(rows)
            + "\n"
        )
        tg.write_text(tg_text, encoding="utf-8")
        return tg

    def test_conversation_links_and_partial_rollback_unit_feed_01(self) -> None:
        """
        Unit testing [FEED-01] in render_command_center_feedback:
        - Clickable link formatted as [Ticket-<NN>: <Title>](conversation://<conversation-id>)
        - Structured summary table with columns for Ticket, Title, Status, and Conversation Link
        - Absence of concurrency advisory for single ticket vs presence for multi-ticket
        """
        # 1. Single-ticket success
        res06 = SpawnTabResult(
            success=True,
            ticket_id="06",
            conversation_id="11111111-2222-3333-4444-000000000006",
            title="Diagnostics & Seam Isolation",
        )
        feedback_single = render_command_center_feedback([res06], root_dir=self.temp_dir)
        self.assertIn(
            "[Ticket-06: Diagnostics & Seam Isolation](conversation://11111111-2222-3333-4444-000000000006)",
            feedback_single,
        )
        # Summary table header & row
        self.assertIn("| Ticket | Title | Status | Worker Conversation |", feedback_single)
        self.assertIn("Ticket-06", feedback_single)
        self.assertIn("Diagnostics & Seam Isolation", feedback_single)
        self.assertIn("in-progress", feedback_single)
        # Single ticket does not emit Concurrency Advisory
        self.assertNotIn("Concurrency Advisory", feedback_single)

        # 2. Multi-ticket success
        res10 = SpawnTabResult(
            success=True,
            ticket_id="10",
            conversation_id="11111111-2222-3333-4444-000000000010",
            title="Conversation Spawner",
        )
        feedback_multi = render_command_center_feedback([res06, res10], root_dir=self.temp_dir)
        self.assertIn(
            "[Ticket-06: Diagnostics & Seam Isolation](conversation://11111111-2222-3333-4444-000000000006)",
            feedback_multi,
        )
        self.assertIn(
            "[Ticket-10: Conversation Spawner](conversation://11111111-2222-3333-4444-000000000010)",
            feedback_multi,
        )
        # Concurrency advisory present for multi-ticket
        self.assertIn("Concurrency Advisory", feedback_multi)
        self.assertIn("shared working tree risks", feedback_multi.lower())

    def test_conversation_links_and_partial_rollback_unit_edge_feed_01(self) -> None:
        """
        Unit testing [EDGE-FEED-01] in render_command_center_feedback:
        - Output active link for succeeded ticket
        - Unclaim / rollback failed ticket to ready-for-agent
        - Actionable copy-pasteable 4-backtick bash fallback command
        - Structured partial-success report and table
        """
        # Create ticket files on disk
        t06 = self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation")
        t10 = self._create_ticket("10-spawner.md", "10", "Conversation Spawner", status="in-progress")
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "in-progress", "-"),
            ("10", "Conversation Spawner", "in-progress", "-"),
        ])

        res06 = SpawnTabResult(
            success=True,
            ticket_id="06",
            conversation_id="11111111-2222-3333-4444-000000000006",
            title="Diagnostics & Seam Isolation",
        )
        res10 = SpawnTabResult(
            success=False,
            ticket_id="10",
            conversation_id=None,
            title="Conversation Spawner",
            fallback_command="````bash\n/implement .scratch/test-feature/issues/10-spawner.md\n````",
            diagnostic="agentapi exited with code 1: external process failure or timeout",
        )

        feedback_partial = render_command_center_feedback(
            [res06],
            failed_results=[res10],
            root_dir=self.temp_dir,
        )

        # 1. Outputs active link for succeeded ticket
        self.assertIn(
            "[Ticket-06: Diagnostics & Seam Isolation](conversation://11111111-2222-3333-4444-000000000006)",
            feedback_partial,
        )
        # 2. Confirms ticket 10 rollback to ready-for-agent
        self.assertIn("Ticket 10 has been rolled back to ready-for-agent", feedback_partial)
        # Verify rollback on disk
        self.assertIn("**Status:** ready-for-agent", t10.read_text(encoding="utf-8"))

        # 3. Prints manual fallback command in 4-backtick code block
        self.assertIn("````bash", feedback_partial)
        self.assertIn("/implement .scratch/test-feature/issues/10-spawner.md", feedback_partial)

        # 4. Structured summary table lists both tickets
        self.assertIn("| Ticket | Title | Status | Worker Conversation |", feedback_partial)
        self.assertIn("Ticket-06", feedback_partial)
        self.assertIn("Ticket-10", feedback_partial)
        self.assertIn("ready-for-agent", feedback_partial)

        # 5. Recommend-and-Stop handoff
        self.assertIn("Recommend-and-Stop", feedback_partial)

    def test_conversation_links_and_partial_rollback(self) -> None:
        """
        Master integration test exercising both [FEED-01] and [EDGE-FEED-01] through implement_spawn_entrypoint:
        1. [FEED-01]: Multi-ticket success (/implement-spawn 06 10) outputs clickable links formatted as
           [Ticket-<NN>: <Title>](conversation://<conversation-id>) alongside structured summary table.
        2. [EDGE-FEED-01]: Partial spawn failure (06 succeeds, 10 fails):
           - Emits clickable conversation link for 06
           - Automatically rolls back ticket 10 to ready-for-agent on disk and in task graph
           - Outputs copy-pasteable manual fallback command for ticket 10
           - Emits structured summary table
           - Concludes under Recommend-and-Stop without raising an uncaught exception.
        """
        t06 = self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", seam="scripts/diag.py")
        t10 = self._create_ticket("10-spawner.md", "10", "Conversation Spawner", seam="scripts/spawn.py")
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "ready-for-agent", "-"),
            ("10", "Conversation Spawner", "ready-for-agent", "-"),
        ])

        # =========================================================================
        # 1. [FEED-01]: Multi-Ticket Successful Spawning
        # =========================================================================
        status_multi = implement_spawn_entrypoint(
            ["06", "10", "--allow-shared-tree", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertEqual(status_multi.exit_code, 0)
        self.assertEqual(len(status_multi.spawned_conversations), 2)
        uuid06 = status_multi.spawned_conversations.get("06")
        uuid10 = status_multi.spawned_conversations.get("10")
        self.assertTrue(uuid06)
        self.assertTrue(uuid10)

        # Asserts clickable links formatted as [Ticket-<NN>: <Title>](conversation://<conversation-id>)
        self.assertIn(
            f"[Ticket-06: Diagnostics & Seam Isolation](conversation://{uuid06})",
            status_multi.message,
        )
        self.assertIn(
            f"[Ticket-10: Conversation Spawner](conversation://{uuid10})",
            status_multi.message,
        )

        # Asserts structured summary table
        self.assertIn("| Ticket | Title | Status | Worker Conversation |", status_multi.message)
        self.assertIn("Ticket-06", status_multi.message)
        self.assertIn("Ticket-10", status_multi.message)
        self.assertIn("in-progress", status_multi.message)

        # Asserts Concurrency Advisory
        self.assertIn("Concurrency Advisory", status_multi.message)
        self.assertIn("shared working tree risks", status_multi.message.lower())

        # Asserts Recommend-and-Stop
        self.assertIn("Recommend-and-Stop", status_multi.message)

        # =========================================================================
        # 2. [EDGE-FEED-01]: Partial Tab Spawn Failure
        # =========================================================================
        # Reset both tickets to ready-for-agent
        t06.write_text(
            "# 06: Diagnostics & Seam Isolation\n\n**Status:** ready-for-agent\n**Blocked by:** None\n**Seam:** scripts/diag.py\n",
            encoding="utf-8",
        )
        t10.write_text(
            "# 10: Conversation Spawner\n\n**Status:** ready-for-agent\n**Blocked by:** None\n**Seam:** scripts/spawn.py\n",
            encoding="utf-8",
        )
        self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "ready-for-agent", "-"),
            ("10", "Conversation Spawner", "ready-for-agent", "-"),
        ])

        # Configure mock agentapi to fail selectively on ticket 10
        os.environ["MOCK_AGENTAPI_FAIL_TICKETS"] = "10"

        # Execute entrypoint targeting both tickets 06 and 10
        status_partial = implement_spawn_entrypoint(
            ["06", "10", "--allow-shared-tree", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        # Concludes without uncaught exception
        self.assertIn(status_partial.exit_code, (0, 1))
        # Ticket 06 was launched successfully
        self.assertEqual(len(status_partial.spawned_conversations), 1)
        self.assertIn("06", status_partial.spawned_conversations)
        uuid_partial_06 = status_partial.spawned_conversations["06"]

        # Output contains active link for ticket 06
        self.assertIn(
            f"[Ticket-06: Diagnostics & Seam Isolation](conversation://{uuid_partial_06})",
            status_partial.message,
        )

        # Ticket 06 on disk remains in-progress
        self.assertIn("**Status:** in-progress", t06.read_text(encoding="utf-8"))

        # Ticket 10 rolled back to ready-for-agent on disk
        self.assertIn("**Status:** ready-for-agent", t10.read_text(encoding="utf-8"))

        # Task graph reflects ticket 06 in-progress and ticket 10 ready-for-agent
        tg_after = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("🟡 in-progress", tg_after)
        self.assertIn("ready-for-agent", tg_after)

        # Status message contains rollback notification
        self.assertIn("Ticket 10 has been rolled back to ready-for-agent", status_partial.message)

        # Status message contains manual fallback command in 4-backtick code block
        self.assertIn("````bash", status_partial.message)
        self.assertIn("/implement .scratch/test-feature/issues/10-spawner.md", status_partial.message)

        # Status message contains structured summary table showing both tickets
        self.assertIn("| Ticket | Title | Status | Worker Conversation |", status_partial.message)
        self.assertIn("Ticket-06", status_partial.message)
        self.assertIn("Ticket-10", status_partial.message)

        # Concludes under Recommend-and-Stop
        self.assertIn("Recommend-and-Stop", status_partial.message)


class TestTaskGraphRecoveryAndTermProtocol(unittest.TestCase):
    """
    Ticket 15: Corrupted Task Graph Recovery & Recommend-and-Stop Turn Conclusion.
    Validates [ERR-FEED-01] and [TERM-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_recovery_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.log_file = Path(self.temp_dir) / "mock_agentapi.log"

        mock_code = (
            "#!/usr/bin/env python3\n"
            "import json\n"
            "import os\n"
            "import sys\n\n"
            f"log_file = {repr(str(self.log_file))}\n"
            "with open(log_file, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(sys.argv) + '\\n')\n\n"
            "mode = os.environ.get('MOCK_AGENTAPI_MODE', 'success')\n"
            "fail_raw = os.environ.get('MOCK_AGENTAPI_FAIL_TICKETS', '')\n"
            "fail_tickets = [t.strip() for t in fail_raw.split(',') if t.strip()]\n"
            "argv_str = ' '.join(sys.argv)\n"
            "should_fail = any(f'/{t}-' in argv_str or f'issues/{t}' in argv_str or f'Tiket-{t}' in argv_str or f'Ticket-{t}' in argv_str for t in fail_tickets)\n\n"
            "if mode == 'error' or should_fail:\n"
            "    sys.stderr.write('agentapi: external process failure or timeout\\n')\n"
            "    sys.exit(1)\n"
            "elif mode == 'success':\n"
            "    uuid_val = os.environ.get('MOCK_AGENTAPI_UUID', '')\n"
            "    if not uuid_val:\n"
            "        matched_t = [t for t in ['06', '07', '08', '09', '10', '11', '12', '13', '14', '15'] if f'Tiket-{t}' in argv_str or f'issues/{t}' in argv_str]\n"
            "        tid = matched_t[0] if matched_t else '01'\n"
            "        uuid_val = f'11111111-2222-3333-4444-{int(tid):012d}'\n"
            "    res = {'response': {'newConversation': {'conversationId': uuid_val}}}\n"
            "    sys.stdout.write(json.dumps(res) + '\\n')\n"
            "    sys.exit(0)\n"
            "else:\n"
            "    sys.exit(0)\n"
        )
        self.mock_script.write_text(mock_code, encoding="utf-8")
        self.mock_script.chmod(0o755)

    def tearDown(self) -> None:
        # Restore permissions in case any file was left read-only before cleanup
        tg = self.feature_dir / "task-graph.md"
        if tg.exists():
            try:
                tg.chmod(0o644)
            except OSError:
                pass
        shutil.rmtree(self.temp_dir, ignore_errors=True)
        if "MOCK_AGENTAPI_FAIL_TICKETS" in os.environ:
            del os.environ["MOCK_AGENTAPI_FAIL_TICKETS"]
        if "MOCK_AGENTAPI_UUID" in os.environ:
            del os.environ["MOCK_AGENTAPI_UUID"]

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None",
        seam: str = "scripts/example.py",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Context:** docs/spec.md\n"
            f"**Seam:** {seam}\n"
            f"**Verification:** true\n\n"
            f"## Details\n"
            f"Implementation details for {title}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self, tickets: Sequence[tuple[str, str, str, str]]) -> Path:
        tg = self.feature_dir / "task-graph.md"
        lines = [
            "# 🧭 Task Graph: test-feature",
            "",
            "> **Mission**: Test feature implementation.",
            "> **Current Stage**: Stage II — Implementation Swarm",
            "",
            "## Stage I: Inception & Architecture (Command Center)",
            "| # | Phase | Status | Command | Deliverable |",
            "| :-: | :--- | :---: | :--- | :--- |",
            "| 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md` |",
            "| 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/test-feature/spec.md` |",
            "| 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `.scratch/test-feature/issues/*.md` |",
            "",
            "## Stage II: Implementation Swarm",
            "```mermaid",
            "graph TD",
            '  subgraph S_IN_PROGRESS["🟡 In Progress"]',
            "  end",
            "```",
            "",
            "### Status Progress Table",
            "| Ticket | Title | Blockers | Status | Commit |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
        for tid, title, st, commit in tickets:
            lines.append(f"| #{tid} | {title} | None | {st} | {commit} |")
        lines.extend([
            "",
            "## Stage III: Verification & Delivery (Evaluation Pipeline)",
            "| # | Phase | Status | Command | Deliverable |",
            "| :-: | :--- | :---: | :--- | :--- |",
            "| 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `.scratch/test-feature/code-review.md` |",
            "| 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/test-feature/security-audit.md` |",
            "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR |",
            "",
        ])
        tg.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return tg

    def test_task_graph_recovery_unit_corrupted_schema(self) -> None:
        """
        [ERR-FEED-01]: GIVEN corrupted task-graph.md schema (e.g. malformed markdown, missing headers),
        WHEN finalize_spawning_turn is invoked, THEN the engine emits diagnostic [ERR-DASH-01],
        executes automated schema healing from issues/, and still presents the clickable conversation link.
        """
        self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", status="in-progress")
        tg = self.feature_dir / "task-graph.md"
        # Write corrupted schema missing mission block, table header, etc.
        tg.write_text("CORRUPTED TASK GRAPH CONTENT\nBroken table | without pipes\n", encoding="utf-8")

        res06 = SpawnTabResult(
            success=True,
            ticket_id="06",
            conversation_id="11111111-2222-3333-4444-000000000006",
            title="Diagnostics & Seam Isolation",
        )

        feedback = finalize_spawning_turn([res06], root_dir=self.temp_dir)

        # 1. Emits diagnostic [ERR-DASH-01]
        self.assertIn("[ERR-DASH-01]", feedback)

        # 2. Still presents clickable conversation link so worker tab is not orphaned
        self.assertIn(
            "[Ticket-06: Diagnostics & Seam Isolation](conversation://11111111-2222-3333-4444-000000000006)",
            feedback,
        )

        # 3. Executes automated schema healing on disk
        healed_tg = tg.read_text(encoding="utf-8")
        self.assertIn("# 🧭 Task Graph", healed_tg)
        self.assertIn("## Stage II: Implementation Swarm", healed_tg)
        self.assertIn("🟡 in-progress", healed_tg)

        # 4. [TERM-01] Concludes under Recommend-and-Stop
        self.assertIn("Recommend-and-Stop", feedback)
        self.assertNotIn("/code-review", feedback)
        self.assertNotIn("/pr", feedback)

    def test_task_graph_recovery_unit_permission_lock(self) -> None:
        """
        [ERR-FEED-01]: GIVEN a write failure / filesystem permission lock (0o444) on task-graph.md,
        WHEN finalize_spawning_turn is invoked, THEN the engine emits diagnostic [ERR-DASH-01],
        executes automated recovery, and still presents the clickable conversation link.
        """
        self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", status="in-progress")
        tg = self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "⏳ ready-for-agent", "-"),
        ])
        # Lock file with read-only permissions
        tg.chmod(0o444)

        res06 = SpawnTabResult(
            success=True,
            ticket_id="06",
            conversation_id="11111111-2222-3333-4444-000000000006",
            title="Diagnostics & Seam Isolation",
        )

        try:
            feedback = finalize_spawning_turn([res06], root_dir=self.temp_dir)

            # 1. Emits diagnostic [ERR-DASH-01]
            self.assertIn("[ERR-DASH-01]", feedback)

            # 2. Still presents clickable conversation link so worker tab is not orphaned
            self.assertIn(
                "[Ticket-06: Diagnostics & Seam Isolation](conversation://11111111-2222-3333-4444-000000000006)",
                feedback,
            )

            # 3. Automated recovery restored write permissions and synchronized task graph
            updated_tg = tg.read_text(encoding="utf-8")
            self.assertIn("🟡 in-progress", updated_tg)

            # 4. Concludes under Recommend-and-Stop
            self.assertIn("Recommend-and-Stop", feedback)
        finally:
            try:
                tg.chmod(0o644)
            except OSError:
                pass

    def test_task_graph_recovery_and_term_protocol(self) -> None:
        """
        Master integration test verifying [ERR-FEED-01] and [TERM-01] end-to-end:
        1. [ERR-FEED-01]: When task-graph.md has corrupted schema during spawn finalization,
           the engine emits [ERR-DASH-01], auto-heals task-graph.md on disk, and presents
           clickable conversation links so active worker tabs are not orphaned.
        2. [TERM-01]: Spawning transaction concludes immediately under Recommend-and-Stop,
           with exit code 0 and zero speculative prompt generation or subsequent tool calls.
        """
        t06 = self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", seam="scripts/diag.py")
        tg = self.feature_dir / "task-graph.md"
        # Write corrupted schema
        tg.write_text("MALFORMED TASK GRAPH ::: broken schema\n", encoding="utf-8")

        status = implement_spawn_entrypoint(
            ["06", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        # Strict exit code 0 under Recommend-and-Stop
        self.assertEqual(status.exit_code, 0)
        self.assertIn("06", status.spawned_conversations)
        cid = status.spawned_conversations["06"]

        # [ERR-FEED-01]: Clickable link presented to prevent orphan tab
        self.assertIn(
            f"[Ticket-06: Diagnostics & Seam Isolation](conversation://{cid})",
            status.message,
        )

        # [ERR-FEED-01]: task-graph.md auto-healed on disk (via preflight reconciliation / unidirectional renderer)
        healed_tg = tg.read_text(encoding="utf-8")
        self.assertIn("# 🧭 Task Graph", healed_tg)
        self.assertIn("🟡 in-progress", healed_tg)

        # [TERM-01]: Concludes immediately under Recommend-and-Stop
        self.assertIn("Recommend-and-Stop", status.message)
        # [TERM-01]: Zero speculative prompt generation
        self.assertNotIn("/code-review", status.message)
        self.assertNotIn("/pr", status.message)

    def test_spawning_turn_result_attributes(self) -> None:
        """
        Tests structured properties and string subclass inheritance of SpawningTurnResult.
        """
        res06 = SpawnTabResult(
            success=True,
            ticket_id="06",
            conversation_id="11111111-2222-3333-4444-000000000006",
            title="Diagnostics & Seam Isolation",
        )
        self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", status="in-progress")
        self._create_task_graph([("06", "Diagnostics & Seam Isolation", "in-progress", "-")])

        result = finalize_spawning_turn([res06], root_dir=self.temp_dir)
        self.assertIsInstance(result, str)
        self.assertIsInstance(result, SpawningTurnResult)
        self.assertTrue(result.success)
        self.assertEqual(result.exit_code, 0)
        self.assertFalse(result.has_recovery_warning)
        self.assertIsNone(result.recovery_warning)
        self.assertEqual(result.succeeded_tickets, ["06"])
        self.assertEqual(result.failed_tickets, [])
        self.assertEqual(result.message, str(result))
        self.assertTrue((self.feature_dir / ".spawn_disarm").is_file(), "Must write .spawn_disarm token file")
        exec_state = json.loads((self.feature_dir / "execution-state.json").read_text(encoding="utf-8"))
        self.assertTrue(exec_state.get("commandCenterStandby"))
        self.assertEqual(exec_state.get("activeStage"), "SPAWNED_STANDBY")

    def test_command_center_conversation_id_anchor_persistence(self) -> None:
        """
        [ANCH-SPAWN-01]: Persists Command Center conversation anchor from ANTIGRAVITY_CONVERSATION_ID
        into execution-state.json and session.json so resolve-ticket.sh pending signal tokens
        reliably dispatch Stop hook signals back to Command Center.
        """
        res06 = SpawnTabResult(
            success=True,
            ticket_id="06",
            conversation_id="11111111-2222-3333-4444-000000000006",
            title="Diagnostics & Seam Isolation",
        )
        self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", status="in-progress")
        self._create_task_graph([("06", "Diagnostics & Seam Isolation", "in-progress", "-")])
        sess_file = self.feature_dir / "session.json"
        sess_file.write_text(json.dumps({"feature": "feat-anchor", "activePhase": "implementation"}, indent=2) + "\n", encoding="utf-8")

        with patch.dict(os.environ, {"ANTIGRAVITY_CONVERSATION_ID": "conv-cc-test-anchor-888"}):
            result = finalize_spawning_turn([res06], root_dir=self.temp_dir)
            self.assertTrue(result.success)

            exec_state = json.loads((self.feature_dir / "execution-state.json").read_text(encoding="utf-8"))
            self.assertEqual(exec_state.get("commandCenterConvId"), "conv-cc-test-anchor-888")

            sess_data = json.loads(sess_file.read_text(encoding="utf-8"))
            self.assertEqual(sess_data.get("commandCenterConvId"), "conv-cc-test-anchor-888")

    def test_task_graph_recovery_partial_spawn_with_recovery(self) -> None:
        """
        [ERR-FEED-01] & [EDGE-FEED-01]: Partial spawn failure where task-graph.md schema is corrupted:
        - Auto-heals task-graph.md on disk emitting [ERR-DASH-01]
        - Renders active conversation link for succeeded ticket (06)
        - Rolls back failed ticket (10) to ready-for-agent on disk and in task graph
        - Concludes turn under Recommend-and-Stop without exception.
        """
        t06 = self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", seam="scripts/diag.py")
        t10 = self._create_ticket("10-spawner.md", "10", "Conversation Spawner", seam="scripts/spawn.py")
        tg = self.feature_dir / "task-graph.md"
        tg.write_text("MALFORMED SCHEMA ::: Corrupted tables\n", encoding="utf-8")

        res06 = SpawnTabResult(
            success=True,
            ticket_id="06",
            conversation_id="11111111-2222-3333-4444-000000000006",
            title="Diagnostics & Seam Isolation",
        )
        res10 = SpawnTabResult(
            success=False,
            ticket_id="10",
            conversation_id=None,
            title="Conversation Spawner",
            fallback_command="````bash\n/implement .scratch/test-feature/issues/10-spawner.md\n````",
            diagnostic="agentapi exited with code 1",
        )

        result = finalize_spawning_turn([res06], failed_results=[res10], root_dir=self.temp_dir)

        # 1. Emits [ERR-DASH-01]
        self.assertIn("[ERR-DASH-01]", result)
        self.assertTrue(result.has_recovery_warning)

        # 2. Renders active conversation link for 06
        self.assertIn(
            "[Ticket-06: Diagnostics & Seam Isolation](conversation://11111111-2222-3333-4444-000000000006)",
            result,
        )

        # 3. Rolls back 10 to ready-for-agent
        self.assertIn("Ticket 10 has been rolled back to ready-for-agent", result)
        self.assertIn("**Status:** ready-for-agent", t10.read_text(encoding="utf-8"))

        # 4. Auto-healed task graph on disk contains both statuses
        healed_tg = tg.read_text(encoding="utf-8")
        self.assertIn("🟡 in-progress", healed_tg)
        self.assertIn("ready-for-agent", healed_tg)

        # 5. Concludes under Recommend-and-Stop
        self.assertIn("Recommend-and-Stop", result)
        self.assertEqual(result.exit_code, 0)

    def test_task_graph_recovery_chmod_failure_read_only_fs(self) -> None:
        """
        [ERR-FEED-01] Adversarial edge-case:
        When task-graph.md is write-protected (0o444) AND os.chmod fails
        (e.g. read-only filesystem or host OS disallows chmod):
        - finalize_spawning_turn catches the chmod failure cleanly without crashing
        - Emits [ERR-DASH-01] with actionable advice: 'Run chmod u+w'
        - Sets has_recovery_warning to True
        - Exit code remains 0
        - Presents clickable conversation links so worker tabs are not orphaned
        - Concludes turn under Recommend-and-Stop
        """
        from unittest.mock import patch

        self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", status="in-progress")
        tg = self._create_task_graph([
            ("06", "Diagnostics & Seam Isolation", "⏳ ready-for-agent", "-"),
        ])
        tg.chmod(0o444)

        res06 = SpawnTabResult(
            success=True,
            ticket_id="06",
            conversation_id="11111111-2222-3333-4444-000000000006",
            title="Diagnostics & Seam Isolation",
        )

        try:
            with patch("os.chmod", side_effect=OSError(30, "Read-only file system")):
                result = finalize_spawning_turn([res06], root_dir=self.temp_dir)

            self.assertIn("[ERR-DASH-01]", result)
            self.assertIn("Actionable Recovery: Run 'chmod u+w", result)
            self.assertTrue(result.has_recovery_warning)
            self.assertEqual(result.exit_code, 0)
            self.assertIn(
                "[Ticket-06: Diagnostics & Seam Isolation](conversation://11111111-2222-3333-4444-000000000006)",
                result,
            )
            self.assertIn("Recommend-and-Stop", result)
        finally:
            try:
                tg.chmod(0o644)
            except OSError:
                pass

    def test_task_graph_recovery_directory_collision(self) -> None:
        """
        [ERR-FEED-01] Edge case: task-graph.md is a directory instead of a file.
        - finalize_spawning_turn detects the directory collision without crashing
        - Emits [ERR-DASH-01] diagnostic noting it is a directory with actionable recovery
        - Sets has_recovery_warning to True
        - Exit code remains 0
        - Still presents clickable conversation links to avoid orphan tabs
        """
        self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", status="in-progress")
        tg_dir = self.feature_dir / "task-graph.md"
        tg_dir.mkdir(parents=True, exist_ok=True)

        res06 = SpawnTabResult(
            success=True,
            ticket_id="06",
            conversation_id="11111111-2222-3333-4444-000000000006",
            title="Diagnostics & Seam Isolation",
        )

        try:
            result = finalize_spawning_turn([res06], root_dir=self.temp_dir)

            self.assertIn("[ERR-DASH-01]", result)
            self.assertIn("is a directory", result)
            self.assertIn("Actionable Recovery", result)
            self.assertTrue(result.has_recovery_warning)
            self.assertEqual(result.exit_code, 0)
            self.assertIn(
                "[Ticket-06: Diagnostics & Seam Isolation](conversation://11111111-2222-3333-4444-000000000006)",
                result,
            )
            self.assertIn("Recommend-and-Stop", result)
        finally:
            shutil.rmtree(tg_dir, ignore_errors=True)

    def test_task_graph_recovery_missing_file_auto_healed(self) -> None:
        """
        [ERR-FEED-01] Edge case: task-graph.md does not exist at all in feature directory.
        - finalize_spawning_turn detects the missing task graph
        - Automatically regenerates task-graph.md on disk from authoritative ticket files
        - Emits [ERR-DASH-01] recovery diagnostic
        - Synchronizes ticket state to 🟡 in-progress in the newly generated task-graph.md
        - Exit code remains 0 and presents clickable conversation links
        """
        self._create_ticket("06-diagnostics.md", "06", "Diagnostics & Seam Isolation", status="ready-for-agent")
        tg = self.feature_dir / "task-graph.md"
        if tg.exists():
            if tg.is_dir():
                shutil.rmtree(tg)
            else:
                tg.unlink()

        res06 = SpawnTabResult(
            success=True,
            ticket_id="06",
            conversation_id="11111111-2222-3333-4444-000000000006",
            title="Diagnostics & Seam Isolation",
        )

        result = finalize_spawning_turn([res06], root_dir=self.temp_dir)

        self.assertIn("[ERR-DASH-01]", result)
        self.assertTrue(result.has_recovery_warning)
        self.assertEqual(result.exit_code, 0)
        self.assertTrue(tg.is_file())
        healed_tg = tg.read_text(encoding="utf-8")
        self.assertIn("🟡 in-progress", healed_tg)
        self.assertIn(
            "[Ticket-06: Diagnostics & Seam Isolation](conversation://11111111-2222-3333-4444-000000000006)",
            result,
        )
        self.assertIn("Recommend-and-Stop", result)

    def test_spawning_turn_result_rich_interface(self) -> None:
        """
        Tests SpawningTurnResult rich properties, boolean truthiness, equality, and feedback property.
        """
        res = SpawningTurnResult(
            "🚀 Spawning completed\nRecommend-and-Stop",
            success=True,
            recovery_warning="⚠️ [ERR-DASH-01] Warning",
            succeeded_tickets=["06"],
            failed_tickets=["10"],
            exit_code=0,
        )
        self.assertTrue(res.is_success)
        self.assertTrue(res.success)
        self.assertEqual(res.code, 0)
        self.assertEqual(res.exit_code, 0)
        self.assertEqual(res.feedback, str(res))
        self.assertEqual(res.succeeded_tickets, ["06"])
        self.assertEqual(res.failed_tickets, ["10"])
        self.assertTrue(res.has_recovery_warning)
        self.assertEqual(res.recovery_warning, "⚠️ [ERR-DASH-01] Warning")
        self.assertTrue(bool(res))
        self.assertTrue(res == "🚀 Spawning completed\nRecommend-and-Stop")
        self.assertTrue(res == True)
        self.assertFalse(res == False)


class TestSignalTokenGeneration(unittest.TestCase):
    """
    [HOOK-TOKEN-01] & [ERR-HOOK-HOLD]
    Tests Pending Signal Token Generation in resolve_ticket.sh and Stop Hook Hold invariants.
    """

    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp(prefix="agy_signal_token_test_")

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _scaffold_feature(
        self,
        feature_name: str = "test-feature",
        conv_id: str = "conv-cc-12345",
        include_conv_in_session: bool = True,
        include_conv_in_state: bool = False,
    ) -> Path:
        feature_dir = Path(self.test_dir) / ".scratch" / feature_name
        issues_dir = feature_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)

        session_data: dict[str, Any] = {
            "feature": feature_name,
            "createdAt": "2026-11-13T00:00:00Z",
            "activePhase": "implementation",
            "fixLoopCount": 0,
            "reviewedCommits": [],
        }
        if include_conv_in_session:
            session_data["commandCenterConvId"] = conv_id

        (feature_dir / "session.json").write_text(json.dumps(session_data, indent=2), encoding="utf-8")

        state_data: dict[str, Any] = {
            "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
            "ticketId": "16",
            "status": "in-progress",
        }
        if include_conv_in_state:
            state_data["commandCenterConvId"] = conv_id

        (feature_dir / "execution-state.json").write_text(json.dumps(state_data, indent=2), encoding="utf-8")

        ticket_content = (
            "---\n"
            "id: 16\n"
            "title: Pending Signal Token Generation\n"
            "status: in-progress\n"
            "---\n"
            "# 16: Pending Signal Token Generation\n"
        )
        (issues_dir / "16-pending-signal-token-generation.md").write_text(ticket_content, encoding="utf-8")

        task_graph_content = (
            "# 🧭 Task Graph: Test Feature\n\n"
            "### Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [16](issues/16-pending-signal-token-generation.md) | Pending Signal Token Generation | None | 🟡 in-progress | - |\n\n"
        )
        (feature_dir / "task-graph.md").write_text(task_graph_content, encoding="utf-8")

        return feature_dir

    def test_signal_token_generation_unit_function(self) -> None:
        """
        [HOOK-TOKEN-01] Tests direct generate_signal_token function:
        - Writes .scratch/<feature-slug>/.pending_signal_<ticket-id>.json
        - Contains ticketId, commitSha, and commandCenterConvId
        - Handles shorthand normalization (#16, ticket-16 -> 16)
        - Falls back to session.json, execution-state.json, or empty string.
        """
        from scripts.internal.resolve_ticket import generate_signal_token

        feature_dir = self._scaffold_feature(conv_id="conv-cc-unit-1")

        # 1. Explicit command_center_conv_id overrides
        token_path = generate_signal_token(
            feature_dir=feature_dir,
            ticket_id="16",
            commit_sha="sha-explicit-111",
            command_center_conv_id="conv-cc-override-99",
        )
        self.assertTrue(token_path.is_file())
        self.assertEqual(token_path.name, ".pending_signal_16.json")
        data = json.loads(token_path.read_text(encoding="utf-8"))
        self.assertEqual(data["ticketId"], "16")
        self.assertEqual(data["commitSha"], "sha-explicit-111")
        self.assertEqual(data["commandCenterConvId"], "conv-cc-override-99")

        # 2. Shorthand normalization: ticket-16, reads conv_id from session.json
        token_path_2 = generate_signal_token(
            feature_dir=feature_dir,
            ticket_id="ticket-16",
            commit_sha="sha-session-222",
        )
        self.assertEqual(token_path_2.name, ".pending_signal_16.json")
        data_2 = json.loads(token_path_2.read_text(encoding="utf-8"))
        self.assertEqual(data_2["ticketId"], "16")
        self.assertEqual(data_2["commitSha"], "sha-session-222")
        self.assertEqual(data_2["commandCenterConvId"], "conv-cc-unit-1")

        # 3. Shorthand normalization: #16
        token_path_3 = generate_signal_token(
            feature_dir=feature_dir,
            ticket_id="#16",
            commit_sha="sha-hash-333",
        )
        self.assertEqual(token_path_3.name, ".pending_signal_16.json")
        data_3 = json.loads(token_path_3.read_text(encoding="utf-8"))
        self.assertEqual(data_3["ticketId"], "16")
        self.assertEqual(data_3["commitSha"], "sha-hash-333")

        # 4. Fallback to execution-state.json when session.json does not contain commandCenterConvId
        feature_dir_state = self._scaffold_feature(
            feature_name="feat-state",
            conv_id="conv-cc-state-only",
            include_conv_in_session=False,
            include_conv_in_state=True,
        )
        token_path_4 = generate_signal_token(
            feature_dir=feature_dir_state,
            ticket_id="16",
            commit_sha="sha-state-444",
        )
        data_4 = json.loads(token_path_4.read_text(encoding="utf-8"))
        self.assertEqual(data_4["commandCenterConvId"], "conv-cc-state-only")

        # 5. Default to empty string when neither has commandCenterConvId
        feature_dir_none = self._scaffold_feature(
            feature_name="feat-none",
            conv_id="",
            include_conv_in_session=False,
            include_conv_in_state=False,
        )
        token_path_5 = generate_signal_token(
            feature_dir=feature_dir_none,
            ticket_id="16",
            commit_sha="sha-none-555",
        )
        data_5 = json.loads(token_path_5.read_text(encoding="utf-8"))
        self.assertEqual(data_5["commandCenterConvId"], "")

    def test_signal_token_generation_hook_token_01(self) -> None:
        """
        [HOOK-TOKEN-01]: GIVEN a worker session resolving a ticket at Step 5,
        WHEN resolve-ticket.sh <ticket-id> <commit-sha> verifies commit on HEAD,
        THEN it writes .scratch/<feature-slug>/.pending_signal_<ticket-id>.json
        containing ticketId, commitSha, and commandCenterConvId without dispatching IPC directly.
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        feature_dir = self._scaffold_feature(conv_id="conv-cc-step5-test")

        res = resolve_ticket_atomic(
            ticket_ref="16",
            commit_sha="ba8d7cc4200a368059749fb6b10cca316bef002f",
            root_dir=self.test_dir,
        )

        self.assertEqual(res.exit_code, 0)
        self.assertFalse(res.dispatched, "Must not dispatch IPC directly from worker turn [HOOK-TOKEN-01]")

        token_file = feature_dir / ".pending_signal_16.json"
        self.assertTrue(token_file.is_file(), f"Expected token file at '{token_file}'")

        token_data = json.loads(token_file.read_text(encoding="utf-8"))
        self.assertEqual(token_data.get("ticketId"), "16")
        self.assertEqual(token_data.get("commitSha"), "ba8d7cc4200a368059749fb6b10cca316bef002f")
        self.assertEqual(token_data.get("commandCenterConvId"), "conv-cc-step5-test")

        # Idempotent re-resolution maintains the token file
        res_idemp = resolve_ticket_atomic(
            ticket_ref="16",
            commit_sha="ba8d7cc4200a368059749fb6b10cca316bef002f",
            root_dir=self.test_dir,
        )
        self.assertEqual(res_idemp.exit_code, 0)
        self.assertTrue(token_file.is_file())
        idemp_data = json.loads(token_file.read_text(encoding="utf-8"))
        self.assertEqual(idemp_data.get("ticketId"), "16")
        self.assertEqual(idemp_data.get("commitSha"), "ba8d7cc4200a368059749fb6b10cca316bef002f")

    def test_signal_token_generation_cli(self) -> None:
        """
        Tests CLI invocation of resolve-ticket helper generating the pending signal token file.
        """
        from scripts.internal.resolve_ticket import main as resolve_ticket_main

        feature_dir = self._scaffold_feature(conv_id="conv-cc-cli-test")

        exit_code = resolve_ticket_main([
            "16",
            "49407f0cfb19356e1c78b6de96157ec409b24010",
            "--root",
            str(self.test_dir),
        ])

        self.assertEqual(exit_code, 0)
        token_file = feature_dir / ".pending_signal_16.json"
        self.assertTrue(token_file.is_file())
        token_data = json.loads(token_file.read_text(encoding="utf-8"))
        self.assertEqual(token_data.get("ticketId"), "16")
        self.assertEqual(token_data.get("commitSha"), "49407f0cfb19356e1c78b6de96157ec409b24010")
        self.assertEqual(token_data.get("commandCenterConvId"), "conv-cc-cli-test")

    def test_signal_token_generation_err_hook_hold(self) -> None:
        """
        [ERR-HOOK-HOLD]: GIVEN a pending signal token on disk,
        WHEN the session attempts to terminate but adaptive gate detects test/type failures,
        THEN the token is preserved on disk without dispatching any message to Command Center until all checks pass.
        """
        from scripts.internal.adaptive_gate import run_adaptive_gate

        feature_dir = self._scaffold_feature(conv_id="conv-cc-err-hold")
        token_file = feature_dir / ".pending_signal_16.json"
        initial_payload = {
            "ticketId": "16",
            "commitSha": "deadbeef1234567890",
            "commandCenterConvId": "conv-cc-err-hold",
        }
        token_file.write_text(json.dumps(initial_payload, indent=2), encoding="utf-8")
        self.assertTrue(token_file.is_file())

        # Create a ticket in issues with failing verification command
        ticket_file = feature_dir / "issues" / "16-pending-signal-token-generation.md"
        ticket_file.write_text(
            "---\n"
            "id: 16\n"
            "status: in-progress\n"
            "Verification: exit 1\n"
            "---\n"
            "# Ticket 16 with failing verification\n",
            encoding="utf-8",
        )

        # Run adaptive gate: verification command will fail with exit code 1
        gate_res = run_adaptive_gate(
            repo_dir=self.test_dir,
            stdin_text=json.dumps({"terminationReason": "NO_TOOL_CALL"}),
            ticket_path=ticket_file,
        )

        # Gate must issue "continue" decision
        self.assertEqual(gate_res.get("decision"), "continue")
        self.assertIn("Adaptive Quality Gate: Command 'exit 1' failed", gate_res.get("reason", ""))

        # Token must remain preserved on disk
        self.assertTrue(token_file.is_file(), "Token file must be preserved on disk under [ERR-HOOK-HOLD]")
        preserved_data = json.loads(token_file.read_text(encoding="utf-8"))
        self.assertEqual(preserved_data, initial_payload)


class TestStopHookSignalAndAutoChain(unittest.TestCase):
    """
    Ticket 17: Stop Hook Clearance & Reactive Auto-Chaining Spawner.
    Validates [HOOK-RELEASE-01], [ERR-HOOK-HOLD], and [REAC-SPAWN-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_stop_hook_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.log_file = Path(self.temp_dir) / "mock_agentapi.log"

        # Mock agentapi script that captures CLI arguments and responds appropriately
        mock_code = (
            "#!/usr/bin/env python3\n"
            "import json\n"
            "import os\n"
            "import sys\n\n"
            f"log_file = {repr(str(self.log_file))}\n"
            "with open(log_file, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(sys.argv) + '\\n')\n\n"
            "if len(sys.argv) > 1 and sys.argv[1] == 'new-conversation':\n"
            "    # Output valid conversation JSON payload\n"
            "    out = {'conversationId': 'conv-spawned-next-999', 'status': 'created'}\n"
            "    print(json.dumps(out))\n"
            "    sys.exit(0)\n"
            "elif len(sys.argv) > 1 and sys.argv[1] == 'send-message':\n"
            "    out = {'status': 'delivered'}\n"
            "    print(json.dumps(out))\n"
            "    sys.exit(0)\n"
            "else:\n"
            "    print(json.dumps({'status': 'ok'}))\n"
            "    sys.exit(0)\n"
        )
        self.mock_script.write_text(mock_code, encoding="utf-8")
        self.mock_script.chmod(0o755)

        # Initialize mock git repository in self.temp_dir
        subprocess.run(["git", "init"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.temp_dir, capture_output=True, check=True)
        (Path(self.temp_dir) / "README.md").write_text("# Test Repo\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "initial commit"], cwd=self.temp_dir, capture_output=True, check=True)

        head_proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.temp_dir, capture_output=True, text=True, check=True)
        self.head_sha = head_proc.stdout.strip()

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _scaffold_feature(self) -> None:
        session_data = {
            "feature": "test-feature",
            "createdAt": "2026-11-13T00:00:00Z",
            "activePhase": "implementation",
            "commandCenterConvId": "conv-cc-standby-001",
            "fixLoopCount": 0,
            "reviewedCommits": [],
        }
        (self.feature_dir / "session.json").write_text(json.dumps(session_data, indent=2), encoding="utf-8")

        ticket_16 = (
            "---\n"
            "id: 16\n"
            "title: Blocker Ticket Sixteen\n"
            "status: in-progress\n"
            "---\n"
            "# 16: Blocker Ticket Sixteen\n"
        )
        (self.issues_dir / "16-blocker-sixteen.md").write_text(ticket_16, encoding="utf-8")

        ticket_17 = (
            "---\n"
            "id: 17\n"
            "title: Next Unblocked Ticket Seventeen\n"
            "status: ready-for-agent\n"
            "blocked-by: 16\n"
            "---\n"
            "# 17: Next Unblocked Ticket Seventeen\n"
            "**Blocked by:** 16: Blocker Ticket Sixteen\n"
        )
        (self.issues_dir / "17-next-unblocked-seventeen.md").write_text(ticket_17, encoding="utf-8")

        ticket_18 = (
            "---\n"
            "id: 18\n"
            "title: Downstream Ticket Eighteen\n"
            "status: ready-for-agent\n"
            "blocked-by: 17\n"
            "---\n"
            "# 18: Downstream Ticket Eighteen\n"
            "**Blocked by:** 17: Next Unblocked Ticket Seventeen\n"
        )
        (self.issues_dir / "18-downstream-eighteen.md").write_text(ticket_18, encoding="utf-8")

        task_graph = (
            "# 🧭 Task Graph: Test Feature\n\n"
            "### Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [16](issues/16-blocker-sixteen.md) | Blocker Ticket Sixteen | None | 🟡 in-progress | - |\n"
            "| [17](issues/17-next-unblocked-seventeen.md) | Next Unblocked Ticket Seventeen | 16 | ⏳ ready-for-agent | - |\n"
            "| [18](issues/18-downstream-eighteen.md) | Downstream Ticket Eighteen | 17 | ⏳ ready-for-agent | - |\n\n"
        )
        (self.feature_dir / "task-graph.md").write_text(task_graph, encoding="utf-8")

    def test_stop_hook_signal_and_auto_chain_dispatch_pending_signal(self) -> None:
        """
        Direct test for scripts/internal/adaptive_gate.py#dispatch_pending_signal:
        - Detects .pending_signal_<ticket-id>.json
        - Executes agentapi send-message <commandCenterConvId> 'DONE:<ticketId> commit=<commitSha>'
        - Deletes token file on successful dispatch
        """
        from scripts.internal.adaptive_gate import dispatch_pending_signal

        self._scaffold_feature()
        token_file = self.feature_dir / ".pending_signal_16.json"
        token_file.write_text(
            json.dumps({
                "ticketId": "16",
                "commitSha": self.head_sha,
                "commandCenterConvId": "conv-cc-standby-001",
            }, indent=2),
            encoding="utf-8",
        )
        self.assertTrue(token_file.is_file())

        res = dispatch_pending_signal(
            repo_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertGreater(len(res), 0)
        self.assertTrue(res[0]["dispatched"])
        self.assertEqual(res[0]["ticket_id"], "16")
        self.assertEqual(res[0]["commit_sha"], self.head_sha)
        self.assertFalse(token_file.exists(), "Token file must be deleted upon successful dispatch")

        # Verify arguments delivered to mock agentapi
        lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        last_args = json.loads(lines[-1])
        self.assertIn("send-message", last_args)
        self.assertIn("conv-cc-standby-001", last_args)
        self.assertIn(f"DONE:16 commit={self.head_sha}", last_args)

    def test_stop_hook_signal_and_auto_chain_hook_release_01(self) -> None:
        """
        [HOOK-RELEASE-01]: GIVEN a worker session concluding its turn,
        WHEN adaptive-gate.sh (or adaptive_gate.py) certifies exit code 0 (`decision: "allow"`),
        THEN it executes agentapi send-message <commandCenterConvId> 'DONE:<ticketId> commit=<commitSha>',
        deletes the token file, and permits clean termination.
        """
        from scripts.internal.adaptive_gate import run_adaptive_gate

        self._scaffold_feature()
        token_file = self.feature_dir / ".pending_signal_16.json"
        token_file.write_text(
            json.dumps({
                "ticketId": "16",
                "commitSha": self.head_sha,
                "commandCenterConvId": "conv-cc-standby-001",
            }, indent=2),
            encoding="utf-8",
        )

        ticket_file = self.issues_dir / "16-blocker-sixteen.md"
        ticket_file.write_text(
            "---\n"
            "id: 16\n"
            "status: in-progress\n"
            "Verification: exit 0\n"
            "---\n"
            "# Ticket 16 with passing verification\n",
            encoding="utf-8",
        )

        # Inject environment variable for agentapi binary resolution during gate execution
        old_bin = os.environ.get("AGENTAPI_BIN")
        os.environ["AGENTAPI_BIN"] = f"{sys.executable} {self.mock_script}"
        try:
            gate_res = run_adaptive_gate(
                repo_dir=self.temp_dir,
                stdin_text=json.dumps({"terminationReason": "NO_TOOL_CALL"}),
                ticket_path=ticket_file,
            )
        finally:
            if old_bin is None:
                os.environ.pop("AGENTAPI_BIN", None)
            else:
                os.environ["AGENTAPI_BIN"] = old_bin

        # Gate must certify with allow (empty dict or decision: "allow" for Stop hook)
        self.assertNotEqual(gate_res.get("decision"), "continue", "Gate must allow termination on exit code 0")
        self.assertFalse(token_file.exists(), "Token file must be deleted upon certified exit code 0 [HOOK-RELEASE-01]")

        # Mock agentapi must have received send-message
        self.assertTrue(self.log_file.exists())
        lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        last_args = json.loads(lines[-1])
        self.assertIn("send-message", last_args)
        self.assertIn("conv-cc-standby-001", last_args)
        self.assertIn(f"DONE:16 commit={self.head_sha}", last_args)

    def test_stop_hook_signal_and_auto_chain_err_hook_hold(self) -> None:
        """
        [ERR-HOOK-HOLD]: GIVEN a worker session attempting to stop while test regressions exist,
        WHEN adaptive gate issues `decision: "continue"`,
        THEN token file is retained on disk and no IPC message is dispatched.
        """
        from scripts.internal.adaptive_gate import run_adaptive_gate

        self._scaffold_feature()
        token_file = self.feature_dir / ".pending_signal_16.json"
        initial_payload = {
            "ticketId": "16",
            "commitSha": self.head_sha,
            "commandCenterConvId": "conv-cc-standby-001",
        }
        token_file.write_text(json.dumps(initial_payload, indent=2), encoding="utf-8")

        ticket_file = self.issues_dir / "16-blocker-sixteen.md"
        ticket_file.write_text(
            "---\n"
            "id: 16\n"
            "status: in-progress\n"
            "Verification: exit 1\n"
            "---\n"
            "# Ticket 16 with failing verification\n",
            encoding="utf-8",
        )

        old_bin = os.environ.get("AGENTAPI_BIN")
        os.environ["AGENTAPI_BIN"] = f"{sys.executable} {self.mock_script}"
        try:
            gate_res = run_adaptive_gate(
                repo_dir=self.temp_dir,
                stdin_text=json.dumps({"terminationReason": "NO_TOOL_CALL"}),
                ticket_path=ticket_file,
            )
        finally:
            if old_bin is None:
                os.environ.pop("AGENTAPI_BIN", None)
            else:
                os.environ["AGENTAPI_BIN"] = old_bin

        self.assertEqual(gate_res.get("decision"), "continue")
        self.assertTrue(token_file.is_file(), "Token file must be held on disk when verification fails")
        self.assertFalse(self.log_file.exists(), "No IPC send-message may be dispatched on failure hold")

    def test_stop_hook_signal_and_auto_chain_reactive_spawn_01(self) -> None:
        """
        [REAC-SPAWN-01]: GIVEN the Command Center in standby,
        WHEN an inbound 'DONE:<ticketId> commit=<commitSha>' message arrives,
        THEN Command Center awakens, verifies commit on HEAD, updates task-graph.md on disk,
        calculates newly unblocked active frontier, and if --auto is enabled,
        autonomously spawns next unblocked ticket via agentapi new-conversation.
        """
        self._scaffold_feature()

        # Commit a change so HEAD matches
        (Path(self.temp_dir) / "dummy.txt").write_text("ticket 16 slice", encoding="utf-8")
        subprocess.run(["git", "add", "dummy.txt"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "feat(test): ticket 16 slice"], cwd=self.temp_dir, capture_output=True, check=True)
        head_proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.temp_dir, capture_output=True, text=True, check=True)
        ticket_16_sha = head_proc.stdout.strip()

        # --- Phase A: Auto mode DISABLED (auto=False) ---
        res_no_auto = handle_reactive_signal(
            f"DONE:16 commit={ticket_16_sha}",
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            auto=False,
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertTrue(res_no_auto.success)
        self.assertTrue(res_no_auto.commit_verified)
        self.assertTrue(res_no_auto.task_graph_updated)
        self.assertEqual(res_no_auto.ticket_id, "16")
        self.assertEqual(res_no_auto.commit_sha, ticket_16_sha)
        self.assertEqual(res_no_auto.unblocked_frontier, ["17"])
        self.assertIsNone(res_no_auto.spawned_ticket, "Must not spawn next ticket when auto=False")

        # Verify task-graph.md on disk shows ticket 16 resolved
        tg_text = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("✅ resolved", tg_text)
        self.assertIn(ticket_16_sha[:7], tg_text)

        # --- Phase B: Auto mode ENABLED (auto=True) ---
        # Now ticket 17 is unblocked. Reset ticket 17 to ready-for-agent if claimed.
        res_auto = handle_reactive_signal(
            f"DONE:16 commit={ticket_16_sha}",
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            auto=True,
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertTrue(res_auto.success)
        self.assertEqual(res_auto.unblocked_frontier, ["17"])
        self.assertEqual(res_auto.spawned_ticket, "17", "Must autonomously spawn unblocked ticket 17 under --auto")
        self.assertEqual(res_auto.spawned_conversation_id, "conv-spawned-next-999")

        # Verify mock_agentapi was called with new-conversation for ticket 17
        lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        new_conv_calls = [json.loads(line) for line in lines if "new-conversation" in line]
        self.assertGreater(len(new_conv_calls), 0)
        last_new_conv = new_conv_calls[-1]
        self.assertIn("/implement .scratch/test-feature/issues/17-next-unblocked-seventeen.md", last_new_conv[-1])

    def test_stop_hook_signal_and_auto_chain_cli(self) -> None:
        """
        Tests CLI entrypoint for implement-spawn handling reactive signal and --auto flag.
        """
        self._scaffold_feature()

        (Path(self.temp_dir) / "dummy.txt").write_text("ticket 16 slice", encoding="utf-8")
        subprocess.run(["git", "add", "dummy.txt"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "feat(test): ticket 16 slice"], cwd=self.temp_dir, capture_output=True, check=True)
        head_proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.temp_dir, capture_output=True, text=True, check=True)
        ticket_16_sha = head_proc.stdout.strip()

        old_bin = os.environ.get("AGENTAPI_BIN")
        os.environ["AGENTAPI_BIN"] = f"{sys.executable} {self.mock_script}"
        try:
            exit_code = implement_spawn_main([
                "--signal",
                f"DONE:16 commit={ticket_16_sha}",
                "--auto",
                "--root",
                str(self.temp_dir),
            ])
        finally:
            if old_bin is None:
                os.environ.pop("AGENTAPI_BIN", None)
            else:
                os.environ["AGENTAPI_BIN"] = old_bin

        self.assertEqual(exit_code, 0)
        lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        new_conv_calls = [json.loads(line) for line in lines if "new-conversation" in line]
        self.assertGreater(len(new_conv_calls), 0)

    def test_watch_for_signals_detects_pending_signal_token(self) -> None:
        """
        [WATCH-01] Tests that watch_for_signals detects .pending_signal_<tid>.json,
        unlinks the token, and exits 0 immediately.
        """
        from scripts.internal.implement_spawn import watch_for_signals
        feat_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        feat_dir.mkdir(parents=True, exist_ok=True)
        sig_file = feat_dir / ".pending_signal_17.json"
        sig_file.write_text(json.dumps({"ticketId": "17", "commitSha": "64c8e10"}), encoding="utf-8")

        code, msg = watch_for_signals(root_dir=Path(self.temp_dir), feature_dir=feat_dir, timeout=5, poll_interval=0.05)
        self.assertEqual(code, 0)
        self.assertIn("Ticket 17 completed", msg)
        self.assertFalse(sig_file.exists())

    def test_watch_for_signals_timeout_returns_zero(self) -> None:
        """
        [WATCH-01] Tests that watch_for_signals times out gracefully without error.
        """
        from scripts.internal.implement_spawn import watch_for_signals
        feat_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        feat_dir.mkdir(parents=True, exist_ok=True)

        code, msg = watch_for_signals(root_dir=Path(self.temp_dir), feature_dir=feat_dir, timeout=0.1, poll_interval=0.05)
        self.assertEqual(code, 0)
        self.assertIn("WATCH_TIMEOUT", msg)

    def test_cli_entrypoint_with_watch_flag(self) -> None:
        """
        [WATCH-01] Tests that CLI entrypoint --watch executes watcher.
        """
        feat_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        feat_dir.mkdir(parents=True, exist_ok=True)
        sig_file = feat_dir / ".pending_signal_11.json"
        sig_file.write_text(json.dumps({"ticketId": "11", "commitSha": "92e4320"}), encoding="utf-8")

        status = implement_spawn_entrypoint(["--watch", "--timeout", "5", "--root", str(self.temp_dir)])
        self.assertEqual(status.exit_code, 0)
        self.assertIn("Ticket 11 completed", status.message)


class TestCommitShaNormalization(unittest.TestCase):
    """
    Validates [NORM-01] and [NORM-02]:
    - [NORM-01]: GIVEN any full 40-character or variable-length Git commit SHA passed to resolve-ticket.sh,
      WHEN resolution executes, THEN the engine normalizes the commit SHA to canonical 7-character
      short format (sha[:7] or git rev-parse --short=7) across ticket frontmatter and session anchor records.
    - [NORM-02]: GIVEN task-graph.md rendering, WHEN formatting the Verified Commit table column,
      THEN all commit hashes are formatted uniformly as 7-character short SHAs, guaranteeing neat
      column alignment without horizontal table stretching.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_commit_sha_norm_")
        self.test_dir = Path(self.temp_dir)
        self.feature_slug = "test-feature"
        self.feature_dir = self.test_dir / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _scaffold_feature(self) -> Path:
        session_data = {
            "feature": self.feature_slug,
            "createdAt": "2026-11-14T08:00:00Z",
            "activePhase": "implementation",
            "executionMode": "manual",
            "fixLoopCount": 0,
            "reviewedCommits": [],
        }
        (self.feature_dir / "session.json").write_text(json.dumps(session_data, indent=2), encoding="utf-8")

        exec_state_data = {
            "activeTicket": "18",
            "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
            "stages": {
                "1_worktree_and_seam": "COMPLETED",
                "2_tdd_loop": "COMPLETED",
                "3_adversarial_improvement": "COMPLETED",
                "4_double_verification": "COMPLETED",
                "5_commit_and_resolve": "IN_PROGRESS",
            },
        }
        (self.feature_dir / "execution-state.json").write_text(json.dumps(exec_state_data, indent=2), encoding="utf-8")

        ticket_content = (
            "# 18: Standardize Commit SHA Normalization in resolve-ticket.sh and Task Graph\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** 17: Stop Hook Clearance & Reactive Auto-Chaining Spawner\n"
            "**Context:** .scratch/implement-spawn/spec.md#L250-L315\n"
            "**Seam:** scripts/internal/resolve_ticket.py#normalize_commit_sha\n"
            "**Verification:** python3 -m unittest tests/test_implement_spawn.py -k \"test_commit_sha_normalization\"\n"
            "**Guardrails:** Follow TDD Red-Green-Refactor, strict typing, zero Any, no internal mocking.\n"
        )
        (self.issues_dir / "18-standardize-commit-sha-normalization.md").write_text(ticket_content, encoding="utf-8")

        task_graph_content = (
            "# 🧭 Task Graph: Test Feature\n\n"
            "### Status Progress Table\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [18](issues/18-standardize-commit-sha-normalization.md) | Standardize Commit SHA Normalization | None | 🟡 in-progress | - |\n\n"
        )
        (self.feature_dir / "task-graph.md").write_text(task_graph_content, encoding="utf-8")
        return self.feature_dir

    def test_commit_sha_normalization_unit_seam(self) -> None:
        """
        Tests public seam scripts/internal/resolve_ticket.py#normalize_commit_sha directly:
        - 40-character commit SHA -> 7 characters
        - Variable length (e.g. 10 chars, 8 chars) -> 7 characters
        - Already 7-character SHA -> 7 characters
        - Mixed casing -> lowercase
        - Surrounding backticks, whitespace, 'commit:' prefix -> stripped & normalized
        - Empty and '-' sentinel -> preserved
        - Git ref resolution in repository
        """
        from scripts.internal.verify_integrity import normalize_commit_sha

        # 1. 40-character hex SHA
        full_sha = "1f8452dba350638f5e685369c81aab94b79abd51"
        self.assertEqual(normalize_commit_sha(full_sha), "1f8452d")

        # 2. Variable-length SHAs
        self.assertEqual(normalize_commit_sha("1f8452dba3"), "1f8452d")
        self.assertEqual(normalize_commit_sha("1f8452db"), "1f8452d")

        # 3. Exactly 7 characters
        self.assertEqual(normalize_commit_sha("1f8452d"), "1f8452d")

        # 4. Uppercase normalization
        self.assertEqual(normalize_commit_sha("1F8452DBA350638F5E685369C81AAB94B79ABD51"), "1f8452d")

        # 5. Surrounding formatting (backticks, whitespace, prefix)
        self.assertEqual(normalize_commit_sha("  `1f8452dba350638f5e685369c81aab94b79abd51`  "), "1f8452d")
        self.assertEqual(normalize_commit_sha("commit: 1f8452dba350638f5e685369c81aab94b79abd51"), "1f8452d")

        # 6. Sentinel & empty values
        self.assertEqual(normalize_commit_sha(""), "")
        self.assertEqual(normalize_commit_sha("-"), "-")

        # 7. Git HEAD resolution in current repo
        head_norm = normalize_commit_sha("HEAD", repo_root=REPO_ROOT)
        self.assertEqual(len(head_norm), 7)
        self.assertTrue(all(c in "0123456789abcdef" for c in head_norm))

    def test_commit_sha_normalization_norm_01_resolution(self) -> None:
        """
        [NORM-01]: GIVEN any full 40-character or variable-length Git commit SHA passed to resolve-ticket.sh,
        WHEN resolution executes, THEN the engine normalizes the commit SHA to canonical 7-character
        short format (sha[:7] or git rev-parse --short=7) across ticket frontmatter and session anchor records.
        """
        from scripts.internal.resolve_ticket import resolve_ticket_atomic

        self._scaffold_feature()
        full_sha = "ba8d7cc4200a368059749fb6b10cca316bef002f"

        res = resolve_ticket_atomic(
            ticket_ref="18",
            commit_sha=full_sha,
            root_dir=self.test_dir,
        )

        self.assertEqual(res.exit_code, 0)

        # 1. Ticket frontmatter must contain canonical 7-character short SHA
        ticket_file = self.issues_dir / "18-standardize-commit-sha-normalization.md"
        ticket_text = ticket_file.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", ticket_text)
        self.assertIn("**Verified Commit:** ba8d7cc", ticket_text)
        self.assertNotIn("ba8d7cc4200a368059749fb6b10cca316bef002f", ticket_text)

        # 2. Session anchor reviewedCommits must record canonical 7-character short SHA
        session_file = self.feature_dir / "session.json"
        session_data = json.loads(session_file.read_text(encoding="utf-8"))
        reviewed_commits = session_data.get("reviewedCommits", [])
        self.assertIn("ba8d7cc", reviewed_commits)
        self.assertNotIn("ba8d7cc4200a368059749fb6b10cca316bef002f", reviewed_commits)
        self.assertEqual(len(reviewed_commits[0]), 7)

    def test_commit_sha_normalization_norm_02_task_graph_rendering(self) -> None:
        """
        [NORM-02]: GIVEN task-graph.md rendering, WHEN formatting the Verified Commit table column,
        THEN all commit hashes are formatted uniformly as 7-character short SHAs, guaranteeing neat
        column alignment without horizontal table stretching.
        """
        from scripts.agy_matt.renderer import render_task_graph, write_task_graph
        from scripts.agy_matt.state import FeatureState, PHASE_KEYS, PhaseState, TicketState, resolve_ticket

        self._scaffold_feature()

        # 1. Resolve ticket 18 with a 40-char SHA and re-render via agy_matt.renderer
        full_sha = "deadbeef1234567890abcdef1234567890abcdef"
        resolve_ticket(self.feature_dir, "18", full_sha)
        tg_file = write_task_graph(self.feature_dir)

        tg_content = tg_file.read_text(encoding="utf-8")
        self.assertIn("| deadbee |", tg_content, "Task graph status table row must format commit SHA as 7-char short format")
        self.assertNotIn(full_sha, tg_content, "Full 40-char SHA must not stretch table column")

        # 2. Render dashboard via agy_matt.renderer.render_task_graph with various SHA lengths
        now = "2026-11-26T00:00:00Z"
        state = FeatureState(
            schemaVersion=2,
            feature=self.feature_slug,
            title="Norm Test",
            mission="Verify SHA formatting",
            branch=f"feat/{self.feature_slug}",
            createdAt=now,
            updatedAt=now,
            activePhase="code-review",
            phases={
                k: PhaseState(status="✅ completed", deliverable="", updatedAt=now)
                for k in PHASE_KEYS
            },
            tickets={
                "01": TicketState(
                    file="01-foundation.md",
                    title="Foundation CLI",
                    blockers=[],
                    status="resolved",
                    commitSha="1f8452dba350638f5e685369c81aab94b79abd51",
                ),
                "02": TicketState(
                    file="02-numeric.md",
                    title="Numeric Ingestion",
                    blockers=["01"],
                    status="resolved",
                    commitSha="959b9f0a12",
                ),
                "03": TicketState(
                    file="03-quote.md",
                    title="Quote Extraction",
                    blockers=["02"],
                    status="resolved",
                    commitSha="af6fd0e",
                ),
            },
            reviewedCommits=[],
        )
        rendered_dashboard = render_task_graph(state)

        # Assert all rendered commits are canonical 7 characters
        self.assertIn("| 1f8452d |", rendered_dashboard)
        self.assertIn("| 959b9f0 |", rendered_dashboard)
        self.assertIn("| af6fd0e |", rendered_dashboard)
        self.assertNotIn("1f8452dba350638f5e685369c81aab94b79abd51", rendered_dashboard)
        self.assertNotIn("959b9f0a12", rendered_dashboard)

    def test_commit_sha_normalization_cli(self) -> None:
        """
        Tests CLI entrypoint for resolve_ticket.py with a full 40-character SHA.
        Verifies that exit code is 0 and on-disk files are normalized to 7-character short SHAs.
        """
        from scripts.internal.resolve_ticket import main as resolve_ticket_main

        self._scaffold_feature()
        full_sha = "49407f0cfb19356e1c78b6de96157ec409b24010"

        exit_code = resolve_ticket_main([
            "18",
            full_sha,
            "--root",
            str(self.test_dir),
        ])
        self.assertEqual(exit_code, 0)

        # Verify ticket file
        ticket_text = (self.issues_dir / "18-standardize-commit-sha-normalization.md").read_text(encoding="utf-8")
        self.assertIn("**Verified Commit:** 49407f0", ticket_text)
        self.assertNotIn(full_sha, ticket_text)

        # Verify task graph
        tg_text = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("| 49407f0 |", tg_text)
        self.assertNotIn(full_sha, tg_text)

        # Verify session.json
        session_data = json.loads((self.feature_dir / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session_data.get("reviewedCommits"), ["49407f0"])


class TestCliTestIsolationAndAgentApiBoundary(unittest.TestCase):
    """
    Ticket 19: CLI Test Isolation & External AgentAPI Boundary Mocking.
    Validates [TEST-ISO-01] and [TEST-ISO-02].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_test_iso_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.script_path = REPO_ROOT / "scripts" / "implement-spawn.sh"
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.log_file = Path(self.temp_dir) / "mock_agentapi.log"

        mock_code = (
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            f"log_file = r'{self.log_file}'\n"
            "with open(log_file, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(sys.argv) + '\\n')\n"
            "res = {'response': {'newConversation': {'conversationId': 'mock-conv-isolated-01'}}}\n"
            "sys.stdout.write(json.dumps(res) + '\\n')\n"
            "sys.exit(0)\n"
        )
        self.mock_script.write_text(mock_code, encoding="utf-8")
        self.mock_script.chmod(0o755)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Context:** docs/spec.md\n"
            f"**Seam:** src/{ticket_id}.py\n"
            f"**Verification:** true\n\n"
            f"Description for ticket {ticket_id}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def test_spawn_conversation_tab_safeguard_agy_spawn_tabs_zero(self) -> None:
        """
        [TEST-ISO-01]: spawn_conversation_tab suppresses subprocess execution when AGY_SPAWN_TABS=0.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "in-progress")
        res = spawn_conversation_tab(
            "01",
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            env={"AGY_SPAWN_TABS": "0"},
        )
        self.assertFalse(res.success)
        self.assertIsNone(res.conversation_id)
        self.assertIn("AGY_SPAWN_TABS=0", res.diagnostic)
        self.assertFalse(self.log_file.exists(), "No external subprocess should be invoked")

    def test_spawn_conversation_tab_safeguard_agy_test_mode(self) -> None:
        """
        [TEST-ISO-01]: spawn_conversation_tab suppresses live host agentapi execution when AGY_TEST_MODE=1 without mock.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "in-progress")
        res = spawn_conversation_tab(
            "01",
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            env={"AGY_TEST_MODE": "1"},
        )
        self.assertFalse(res.success)
        self.assertIsNone(res.conversation_id)
        self.assertIn("AGY_TEST_MODE=1", res.diagnostic)

    def test_entrypoint_safeguard_agy_spawn_tabs_zero_overrides_spawn_tabs_flag(self) -> None:
        """
        [TEST-ISO-01]: implement_spawn_entrypoint disables tab spawning when AGY_SPAWN_TABS=0 even with spawn_tabs=True.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "ready-for-agent")
        status = implement_spawn_entrypoint(
            ["01", "--root", str(self.temp_dir)],
            env={"AGY_SPAWN_TABS": "0"},
            spawn_tabs=True,
        )
        self.assertEqual(status.exit_code, 0)
        self.assertEqual(status.spawned_conversations, {})
        self.assertIn("01", status.target_tickets)

    def test_cli_execution_with_mock_agentapi_bin(self) -> None:
        """
        [TEST-ISO-01]: CLI implement-spawn.sh --frontier executes cleanly with AGENTAPI_BIN pointing to mock script.
        """
        self._create_ticket("01-core.md", "01", "Core Architecture", "resolved")
        self._create_ticket("02-auth.md", "02", "Auth Service", "ready-for-agent", "01")

        proc = subprocess.run(
            [str(self.script_path), "--frontier", f"--root={self.temp_dir}"],
            capture_output=True,
            text=True,
            timeout=10.0,
            cwd=str(REPO_ROOT),
            env={
                **os.environ,
                "AGENTAPI_BIN": f"{sys.executable} {self.mock_script}",
                "AGY_SPAWN_TABS": "1",
            },
        )
        self.assertEqual(proc.returncode, 0, f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")
        self.assertIn("02", proc.stdout)
        self.assertTrue(self.log_file.exists())
        log_content = self.log_file.read_text(encoding="utf-8")
        self.assertIn("new-conversation", log_content)
        self.assertIn("mock-conv-isolated-01", proc.stdout)


class TestCodeReviewStandardsRemediation(unittest.TestCase):
    """
    Regression tests verifying remediation of code review standards violations:
    - [TYPE-01] & [ERR-POLY-RULE-03]: Sequence imported and get_type_hints runs without NameError in adaptive_gate.py.
    - [TYPE-01] & [POLY-RULE-02]: All __iter__ methods return Iterator[Any] / Iterator[...] instead of Any.
    - [TYPE-01] & [POLY-RULE-02]: extract_seam_file_path and extract_conversation_id_from_payload accept object instead of Any.
    - Fowler Smell #13: Obvious comment removed from implement_spawn.py.
    """

    def test_adaptive_gate_get_type_hints_clean_without_name_error(self) -> None:
        """
        Verify that typing.get_type_hints succeeds without NameError on dispatch_pending_signal
        and run_adaptive_gate in scripts.internal.adaptive_gate.
        """
        import inspect
        import typing
        import scripts.internal.adaptive_gate as ag

        hints_dsp = typing.get_type_hints(ag.dispatch_pending_signal)
        self.assertIn("executable", hints_dsp)
        self.assertIn("return", hints_dsp)

        hints_rag = typing.get_type_hints(ag.run_adaptive_gate)
        self.assertIn("executable", hints_rag)
        self.assertIn("return", hints_rag)

        for name, obj in inspect.getmembers(ag):
            if (inspect.isfunction(obj) or inspect.isclass(obj)) and not name.startswith("_"):
                try:
                    hints = typing.get_type_hints(obj)
                    self.assertIsInstance(hints, dict)
                except Exception as exc:
                    self.fail(f"typing.get_type_hints({name}) failed with: {exc}")

    def test_implement_spawn_public_helpers_typed_with_object(self) -> None:
        """
        Verify that extract_seam_file_path(raw_seam) and extract_conversation_id_from_payload(payload)
        use object boundary types instead of unconstrained Any per [TYPE-01] and [POLY-RULE-02].
        """
        import typing
        from scripts.internal.implement_spawn import (
            extract_conversation_id_from_payload,
            extract_seam_file_path,
        )

        hints_seam = typing.get_type_hints(extract_seam_file_path)
        self.assertIs(hints_seam.get("raw_seam"), object)

        hints_conv = typing.get_type_hints(extract_conversation_id_from_payload)
        self.assertIs(hints_conv.get("payload"), object)

    def test_implement_spawn_iter_methods_typed_with_iterator(self) -> None:
        """
        Verify that all __iter__ methods in result classes are annotated with Iterator[Any]
        instead of bare Any per [TYPE-01] and [POLY-RULE-02].
        """
        import typing
        from typing import Iterator, get_origin
        import scripts.internal.implement_spawn as isp

        classes = [
            isp.BlockerValidationResult,
            isp.ClaimConflictResult,
            isp.ClaimResult,
            isp.SeamCollisionResult,
            isp.SpawnTabResult,
            isp.OneWayContractResult,
            isp.ReactiveSignalResult,
        ]

        for cls in classes:
            with self.subTest(cls=cls.__name__):
                hints = typing.get_type_hints(getattr(cls, "__iter__"))
                ret = hints.get("return")
                origin = get_origin(ret) or ret
                self.assertTrue(
                    origin is Iterator or (isinstance(origin, type) and issubclass(origin, Iterator)) or "Iterator" in str(ret),
                    f"{cls.__name__}.__iter__ returned '{ret}', expected Iterator[Any]",
                )

    def test_fowler_smell_13_obvious_comment_removed(self) -> None:
        """
        Verify that the Fowler Smell #13 obvious comment at line 3089 is removed.
        """
        target_path = REPO_ROOT / "scripts" / "internal" / "implement_spawn.py"
        content = target_path.read_text(encoding="utf-8")
        self.assertNotIn("Check if commit_sha is an ancestor or verify existence", content)


class TestHybridWatcher(unittest.TestCase):
    """
    Ticket 03: Hybrid Watcher Engine & Heartbeat Logging.
    Validates [WATCH-01] and [EDGE-WATCH-TIMEOUT-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_hybrid_watcher_")
        self.test_dir = Path(self.temp_dir)
        self.feature_slug = "hybrid-watcher"
        self.feature_dir = self.test_dir / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)
        self.task_graph = self.feature_dir / "task-graph.md"
        self.task_graph.write_text(
            "# Task Graph: hybrid-watcher\n\n| Ticket | Title | Blockers | Status | Verified Commit |\n|---|---|---|---|---|\n| [01](issues/01.md) | Ticket 1 | - | in-progress | - |\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_hybrid_watcher_defaults_and_signature(self) -> None:
        """
        [WATCH-01] Validates that watch_for_signals defaults to 3600s timeout horizon,
        2.0s poll interval, and 300.0s heartbeat interval, and CLI parser exposes 3600 default.
        """
        import inspect
        from scripts.internal.implement_spawn import watch_for_signals, build_parser

        sig = inspect.signature(watch_for_signals)
        self.assertEqual(sig.parameters["timeout"].default, 3600)
        self.assertEqual(sig.parameters["poll_interval"].default, 2.0)
        self.assertIn("heartbeat_interval", sig.parameters)
        self.assertEqual(sig.parameters["heartbeat_interval"].default, 300.0)

        parser = build_parser(self.test_dir)
        timeout_action = next(a for a in parser._actions if "--timeout" in a.option_strings)
        self.assertEqual(timeout_action.default, 3600)

    def test_hybrid_watcher_periodic_heartbeat_logging(self) -> None:
        """
        [WATCH-01] Emits a non-disruptive heartbeat log every 300 seconds (or configured interval)
        to the output stream:
        [HEARTBEAT] Watching for active tickets in feature '<slug>' (elapsed: <time>, timeout: 3600s)...
        """
        import io
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        # Run with accelerated heartbeat interval and timeout to test emission
        code, msg = watch_for_signals(
            root_dir=self.test_dir,
            feature_dir=self.feature_dir,
            timeout=0.08,
            poll_interval=0.01,
            heartbeat_interval=0.02,
            stream=out_stream,
        )
        output = out_stream.getvalue()
        self.assertIn(f"[HEARTBEAT] Watching for active tickets in feature '{self.feature_slug}'", output)
        self.assertIn("timeout: 0.08s", output)

    def test_hybrid_watcher_heartbeat_simulated_300s_interval(self) -> None:
        """
        [WATCH-01] Validates heartbeat emission with mocked time simulating 300s elapsed.
        """
        import io
        from unittest.mock import patch
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        # Simulated sequence of times:
        # 1. start_time = 1000.0
        # 2. loop 1: now = 1000.0 (elapsed = 0, no heartbeat) -> sleeps, places signal token
        # 3. loop 2: now = 1300.0 (elapsed = 300s, heartbeat emitted, signal token detected)
        fake_times = [1000.0, 1000.0, 1300.0]

        def fake_time() -> float:
            if fake_times:
                return fake_times.pop(0)
            return 1301.0

        def fake_sleep(_sec: float) -> None:
            # Place completion token on first sleep so loop 2 detects it and terminates
            sig_file = self.feature_dir / ".pending_signal_01.json"
            sig_file.write_text(json.dumps({"ticketId": "01", "commitSha": "abc1234"}), encoding="utf-8")

        with patch("time.time", side_effect=fake_time), patch("time.sleep", side_effect=fake_sleep):
            code, msg = watch_for_signals(
                root_dir=self.test_dir,
                feature_dir=self.feature_dir,
                timeout=3600,
                poll_interval=2.0,
                heartbeat_interval=300.0,
                stream=out_stream,
            )

        self.assertEqual(code, 0)
        self.assertIn("Ticket 01 completed", msg)
        output = out_stream.getvalue()
        expected_hb = f"[HEARTBEAT] Watching for active tickets in feature '{self.feature_slug}' (elapsed: 300s, timeout: 3600s)..."
        self.assertIn(expected_hb, output)

    def test_hybrid_watcher_token_detection_and_unlinking_within_bounds(self) -> None:
        """
        [WATCH-01] Validates low-latency token detection, token unlinking, and clean exit 0.
        """
        import io
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        sig_file = self.feature_dir / ".pending_signal_03.json"
        sig_file.write_text(json.dumps({"ticketId": "03", "commitSha": "789fedc"}), encoding="utf-8")

        code, msg = watch_for_signals(
            root_dir=self.test_dir,
            feature_dir=self.feature_dir,
            timeout=3600,
            poll_interval=0.01,
            stream=out_stream,
        )
        self.assertEqual(code, 0)
        self.assertIn("Ticket 03 completed", msg)
        self.assertFalse(sig_file.exists(), "Pending signal token must be unlinked upon detection")

    def test_hybrid_watcher_timeout_horizon_exhaustion_clean_exit_0(self) -> None:
        """
        [EDGE-WATCH-TIMEOUT-01] Validates that when maximum 3600s horizon is reached without signals,
        the watcher emits timeout log and exits cleanly with return code 0 (rather than non-zero error).
        """
        import io
        from unittest.mock import patch
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        # Simulated sequence: start at 1000.0, next check at 4600.0 (3600s elapsed)
        fake_times = [1000.0, 1000.0, 4600.0, 4601.0]

        def fake_time() -> float:
            if fake_times:
                return fake_times.pop(0)
            return 4602.0

        with patch("time.time", side_effect=fake_time):
            code, msg = watch_for_signals(
                root_dir=self.test_dir,
                feature_dir=self.feature_dir,
                timeout=3600,
                poll_interval=2.0,
                heartbeat_interval=300.0,
                stream=out_stream,
            )

        self.assertEqual(code, 0, "Watcher must exit cleanly with code 0 on timeout per [EDGE-WATCH-TIMEOUT-01]")
        expected_timeout = "WATCH_TIMEOUT: Maximum horizon of 3600s reached without worker signal."
        self.assertEqual(msg, expected_timeout)
        self.assertIn(expected_timeout, out_stream.getvalue())



class TestSignalCorruptionAndRaceGuard(unittest.TestCase):
    """
    Ticket 04: Corrupt Signal Recovery & Unlinking Race Guard.
    Validates [ERR-WATCH-CORRUPT-01] and [EDGE-SIGNAL-RACE-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_signal_corruption_")
        self.test_dir = Path(self.temp_dir)
        self.feature_slug = "corrupt-recovery"
        self.feature_dir = self.test_dir / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.watcher_log = self.feature_dir / ".watcher.log"
        self.task_graph = self.feature_dir / "task-graph.md"
        self.task_graph.write_text(
            f"# Task Graph: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            "| [04](issues/04.md) | Corrupt Signal Recovery | - | in-progress | - |\n",
            encoding="utf-8",
        )
        self.ticket_file = self.issues_dir / "04.md"
        self.ticket_file.write_text(
            "# 04: Corrupt Signal Recovery\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** -\n"
            "**Seam:** scripts/internal/implement_spawn.py#watch_for_signals\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_signal_corruption_zero_byte_token_isolated_and_fallback(self) -> None:
        """
        [ERR-WATCH-CORRUPT-01] GIVEN a 0-byte corrupt signal file,
        WHEN watch_for_signals runs,
        THEN it catches JSONDecodeError, logs warning to .watcher.log, isolates the bad file,
        and safely falls back to inspecting task-graph.md for ticket resolution.
        """
        import io
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        corrupt_token = self.feature_dir / ".pending_signal_04.json"
        corrupt_token.write_text("", encoding="utf-8")

        # Mark ticket 04 as resolved in task-graph.md to test fallback resolution
        self.task_graph.write_text(
            f"# Task Graph: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            "| [04](issues/04.md) | Corrupt Signal Recovery | - | ✅ resolved | abc1234 |\n",
            encoding="utf-8",
        )

        code, msg = watch_for_signals(
            root_dir=self.test_dir,
            feature_dir=self.feature_dir,
            timeout=2.0,
            poll_interval=0.01,
            stream=out_stream,
        )

        self.assertEqual(code, 0)
        self.assertFalse(corrupt_token.exists(), "Original corrupt token file must be removed/isolated")
        isolated_file = self.feature_dir / f".corrupt_{corrupt_token.name}"
        self.assertTrue(isolated_file.exists(), f"Isolated corrupt file must exist at {isolated_file}")

        self.assertTrue(self.watcher_log.exists(), ".watcher.log must be created")
        log_content = self.watcher_log.read_text(encoding="utf-8")
        self.assertIn("[WARNING]", log_content)
        self.assertIn(".pending_signal_04.json", log_content)
        self.assertIn("JSONDecodeError", log_content)

    def test_signal_corruption_malformed_syntax_isolated_and_fallback(self) -> None:
        """
        [ERR-WATCH-CORRUPT-01] GIVEN a token file with invalid JSON syntax,
        WHEN watch_for_signals runs,
        THEN it isolates the file, logs to .watcher.log, and falls back to ticket frontmatter.
        """
        import io
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        corrupt_token = self.feature_dir / ".pending_signal_04.json"
        corrupt_token.write_text("{corrupt: json syntax without quotes", encoding="utf-8")

        # Mark ticket 04 frontmatter as resolved
        self.ticket_file.write_text(
            "# 04: Corrupt Signal Recovery\n\n"
            "**Status:** resolved\n"
            "**Blocked by:** -\n"
            "**Seam:** scripts/internal/implement_spawn.py#watch_for_signals\n",
            encoding="utf-8",
        )

        code, msg = watch_for_signals(
            root_dir=self.test_dir,
            feature_dir=self.feature_dir,
            timeout=2.0,
            poll_interval=0.01,
            stream=out_stream,
        )

        self.assertEqual(code, 0)
        self.assertFalse(corrupt_token.exists())
        isolated_file = self.feature_dir / f".corrupt_{corrupt_token.name}"
        self.assertTrue(isolated_file.exists())

        log_content = self.watcher_log.read_text(encoding="utf-8")
        self.assertIn("[WARNING]", log_content)
        self.assertIn("JSONDecodeError", log_content)

    def test_signal_corruption_missing_keys_raises_key_error_and_recovers(self) -> None:
        """
        [ERR-WATCH-CORRUPT-01] GIVEN a token file missing ticketId or commitSha,
        WHEN watch_for_signals runs,
        THEN it catches KeyError safely, logs diagnostic warning, isolates the file, and recovers.
        """
        import io
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        corrupt_token = self.feature_dir / ".pending_signal_04.json"
        # Valid JSON, but missing ticketId and commitSha
        corrupt_token.write_text(json.dumps({"unknownField": True}), encoding="utf-8")

        # Mark ticket 04 resolved in task-graph.md
        self.task_graph.write_text(
            f"# Task Graph: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            "| [04](issues/04.md) | Corrupt Signal Recovery | - | resolved | fedc987 |\n",
            encoding="utf-8",
        )

        code, msg = watch_for_signals(
            root_dir=self.test_dir,
            feature_dir=self.feature_dir,
            timeout=2.0,
            poll_interval=0.01,
            stream=out_stream,
        )

        self.assertEqual(code, 0)
        self.assertFalse(corrupt_token.exists())
        isolated_file = self.feature_dir / f".corrupt_{corrupt_token.name}"
        self.assertTrue(isolated_file.exists())

        log_content = self.watcher_log.read_text(encoding="utf-8")
        self.assertIn("[WARNING]", log_content)
        self.assertIn("KeyError", log_content)

    def test_signal_corruption_concurrent_unlink_race_guard(self) -> None:
        """
        [EDGE-SIGNAL-RACE-01] GIVEN a pending signal token detected by glob,
        WHEN the file is concurrently unlinked before read_text (raising FileNotFoundError),
        THEN watch_for_signals handles FileNotFoundError gracefully (missing_ok=True)
        and continues its event loop without raising an unhandled exception.
        """
        import io
        from unittest.mock import patch
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        sig_file = self.feature_dir / ".pending_signal_04.json"
        sig_file.write_text(json.dumps({"ticketId": "04", "commitSha": "abc1234"}), encoding="utf-8")

        original_read_text = Path.read_text
        call_count = [0]

        def race_read_text(path_obj: Path, *args: Any, **kwargs: Any) -> str:
            if path_obj.name == ".pending_signal_04.json":
                call_count[0] += 1
                # Remove file and simulate race condition
                path_obj.unlink(missing_ok=True)
                raise FileNotFoundError(f"[Errno 2] No such file or directory: '{path_obj}'")
            return original_read_text(path_obj, *args, **kwargs)

        with patch.object(Path, "read_text", race_read_text):
            # Watcher should catch FileNotFoundError, not crash, and eventually timeout cleanly
            code, msg = watch_for_signals(
                root_dir=self.test_dir,
                feature_dir=self.feature_dir,
                timeout=0.05,
                poll_interval=0.01,
                stream=out_stream,
            )

        self.assertEqual(code, 0)
        self.assertIn("WATCH_TIMEOUT", msg)
        self.assertGreaterEqual(call_count[0], 1)
        # Should NOT have logged corruption warning to .watcher.log because it was a concurrent unlinking race
        if self.watcher_log.exists():
            log_content = self.watcher_log.read_text(encoding="utf-8")
            self.assertNotIn("FileNotFoundError", log_content)

    def test_signal_corruption_concurrent_unlink_during_unlink(self) -> None:
        """
        [EDGE-SIGNAL-RACE-01] Validates that unlinking with missing_ok=True handles
        the file disappearing between read and unlink without raising FileNotFoundError.
        """
        import io
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        sig_file = self.feature_dir / ".pending_signal_04.json"
        sig_file.write_text(json.dumps({"ticketId": "04", "commitSha": "abc1234"}), encoding="utf-8")

        orig_unlink = Path.unlink
        unlink_called = [0]

        def race_unlink(self_path: Path, *args: Any, **kwargs: Any) -> None:
            if self_path.name == ".pending_signal_04.json":
                unlink_called[0] += 1
                # Delete file beforehand so unlink executes on already-removed file
                orig_unlink(self_path, missing_ok=True)
            orig_unlink(self_path, *args, **kwargs)

        with patch.object(Path, "unlink", race_unlink):
            code, msg = watch_for_signals(
                root_dir=self.test_dir,
                feature_dir=self.feature_dir,
                timeout=2.0,
                poll_interval=0.01,
                stream=out_stream,
            )

        self.assertEqual(code, 0)
        self.assertIn("SIGNAL_RECEIVED", msg)
        self.assertGreaterEqual(unlink_called[0], 1)



class TestAutoBackgroundFork(unittest.TestCase):
    """
    Ticket 05: Unified Spawner In-Process Detached Watcher Spawning & PID Liveness.
    Validates [AUTO-SPAWN-BG-01], [ERR-AUTO-BG-01], [EDGE-AUTO-PID-01], and [EDGE-AUTO-LOG-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_auto_fork_")
        self.feature_slug = "hybrid-watcher"
        self.feature_dir = Path(self.temp_dir) / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.pid_file = self.feature_dir / ".watcher.pid"
        self.log_file = self.feature_dir / ".watcher.log"
        self.task_graph = self.feature_dir / "task-graph.md"
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.spawned_procs: list[subprocess.Popen[Any]] = []

        # Create mock agentapi script
        self.mock_script.write_text(
            """#!/usr/bin/env python3
import json
import os
import sys

mode = os.environ.get("MOCK_AGENTAPI_MODE", "success")
if mode == "success":
    uuid_val = os.environ.get("MOCK_AGENTAPI_UUID", "aaaa0000-1111-2222-3333-444455556666")
    res = {"response": {"newConversation": {"prompt": sys.argv[-1] if len(sys.argv) > 1 else "", "conversationId": uuid_val}}}
    sys.stdout.write(json.dumps(res) + "\\n")
    sys.exit(0)
else:
    sys.stderr.write("agentapi: connection error\\n")
    sys.exit(1)
""",
            encoding="utf-8",
        )
        self.mock_script.chmod(0o755)

        self._setup_ticket("05", "Unified Spawner In-Process Detached Watcher", "ready-for-agent")

    def tearDown(self) -> None:
        from scripts.internal.implement_spawn import _ACTIVE_DETACHED_PROCS

        for proc in list(_ACTIVE_DETACHED_PROCS):
            try:
                proc.kill()
                proc.wait(timeout=1.0)
            except Exception:
                pass
        _ACTIVE_DETACHED_PROCS.clear()

        for proc in self.spawned_procs:
            try:
                proc.kill()
                proc.wait(timeout=1.0)
            except Exception:
                pass
        if self.pid_file.is_file():
            try:
                pid = int(self.pid_file.read_text(encoding="utf-8").strip())
                os.kill(pid, 9)
            except Exception:
                pass
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _setup_ticket(self, tid: str, title: str, status: str) -> Path:
        tf = self.issues_dir / f"{tid}.md"
        tf.write_text(
            f"# {tid}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** -\n"
            f"**Seam:** scripts/internal/implement_spawn.py#auto_fork_background_watcher\n",
            encoding="utf-8",
        )
        self.task_graph.write_text(
            f"# Task Graph: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            f"| [{tid}](issues/{tid}.md) | {title} | - | ⏳ {status} | - |\n",
            encoding="utf-8",
        )
        return tf

    def test_auto_spawn_bg_detaches_watcher_process_and_creates_pid_and_log(self) -> None:
        """
        [AUTO-SPAWN-BG-01] GIVEN an operator or orchestrator invoking
        ./scripts/implement-spawn.sh --frontier --auto,
        WHEN the engine successfully spawns the candidate worker conversation tab,
        THEN it automatically spawns and detaches the filesystem background watcher process,
        redirects stdout/stderr to .scratch/<feature-slug>/.watcher.log,
        records the PID in .scratch/<feature-slug>/.watcher.pid,
        and eliminates the need for secondary orchestrator tool calls.
        """
        from scripts.internal.implement_spawn import (
            auto_fork_background_watcher,
            implement_spawn_entrypoint,
            is_process_alive,
        )

        status = implement_spawn_entrypoint(
            ["05", "--auto", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertEqual(status.exit_code, 0)
        self.assertIn("05", status.spawned_conversations)

        # Assert .watcher.pid exists and contains a live PID
        self.assertTrue(self.pid_file.is_file(), f".watcher.pid must exist at {self.pid_file}")
        pid_text = self.pid_file.read_text(encoding="utf-8").strip()
        self.assertTrue(pid_text.isdigit(), f"PID content must be digits, got '{pid_text}'")
        pid = int(pid_text)
        self.assertTrue(is_process_alive(pid), f"Spawned watcher process {pid} must be alive")

        # Assert .watcher.log exists
        self.assertTrue(self.log_file.is_file(), f".watcher.log must exist at {self.log_file}")
        log_content = self.log_file.read_text(encoding="utf-8")
        self.assertIn("Watcher", log_content)

        # Assert status message contains watcher notification
        self.assertIn(str(pid), status.message)

    def test_err_auto_bg_fork_failure_graceful_fallback(self) -> None:
        """
        [ERR-AUTO-BG-01] GIVEN an invocation of /implement-spawn --auto where background
        process forking fails (e.g. process limits exceeded, permission denied),
        WHEN the spawner attempts to launch the detached background watcher process,
        THEN the engine catches the process spawn exception without terminating
        or rolling back the already-spawned worker conversation,
        emits an actionable diagnostic warning,
        and displays the manual fallback command in a 4-backtick code block.
        """
        from unittest.mock import patch
        from scripts.internal.implement_spawn import implement_spawn_entrypoint

        orig_popen = subprocess.Popen

        def mock_popen_fail(*args: Any, **kwargs: Any) -> Any:
            cmd = args[0] if args else kwargs.get("args")
            if cmd and any("--watch" in str(c) for c in cmd):
                raise OSError("Simulated process table exhaustion (EAGAIN)")
            return orig_popen(*args, **kwargs)

        # Patch subprocess.Popen specifically for the watcher fork
        with patch("scripts.internal.implement_spawn.subprocess.Popen", side_effect=mock_popen_fail):
            status = implement_spawn_entrypoint(
                ["05", "--auto", "--root", str(self.temp_dir)],
                executable=[sys.executable, str(self.mock_script)],
            )

        # Must exit 0 because worker conversation was spawned successfully!
        self.assertEqual(status.exit_code, 0)
        self.assertIn("05", status.spawned_conversations)

        # Ticket must NOT be rolled back; remains in-progress
        ticket_text = (self.issues_dir / "05.md").read_text(encoding="utf-8")
        self.assertIn("in-progress", ticket_text)

        # Message must contain actionable diagnostic warning and 4-backtick fallback
        self.assertIn("⚠️ [ERR-AUTO-BG-01]", status.message)
        self.assertIn("Simulated process table exhaustion", status.message)
        self.assertIn("````bash\n./scripts/implement-spawn.sh --watch\n````", status.message)

    def test_edge_auto_pid_idempotent_reuse_active_watcher(self) -> None:
        """
        [EDGE-AUTO-PID-01] GIVEN an active background watcher already running for
        the target feature recorded in .scratch/<feature-slug>/.watcher.pid,
        WHEN implement-spawn --auto is invoked again,
        THEN the spawner checks the process liveness of the recorded PID,
        and if the existing watcher process is active, skips spawning a duplicate watcher.
        """
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        # Start a dummy long-running process to act as existing active watcher
        dummy_proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.spawned_procs.append(dummy_proc)
        self.pid_file.write_text(f"{dummy_proc.pid}\n", encoding="utf-8")

        res = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
        )

        self.assertTrue(res.success)
        self.assertTrue(res.is_existing)
        self.assertEqual(res.pid, dummy_proc.pid)
        # Assert pid file was not overwritten
        self.assertEqual(int(self.pid_file.read_text(encoding="utf-8").strip()), dummy_proc.pid)
        self.assertIn("already active", res.diagnostic)

    def test_edge_auto_pid_dead_or_stale_pid_cleaned_up_and_restarted(self) -> None:
        """
        [EDGE-AUTO-PID-01] GIVEN a recorded PID that is dead or stale,
        WHEN auto_fork_background_watcher is invoked,
        THEN it safely cleans up the stale PID file before launching a fresh detached watcher.
        """
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        # Write a dead PID
        stale_pid = 999999
        self.pid_file.write_text(f"{stale_pid}\n", encoding="utf-8")

        res = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
        )

        self.assertTrue(res.success)
        self.assertFalse(res.is_existing)
        self.assertIsNotNone(res.pid)
        self.assertNotEqual(res.pid, stale_pid)

        # File now records the fresh PID
        current_pid = int(self.pid_file.read_text(encoding="utf-8").strip())
        self.assertEqual(current_pid, res.pid)

    def test_edge_auto_log_rotation_on_oversize(self) -> None:
        """
        [EDGE-AUTO-LOG-01] GIVEN a .watcher.log that exceeds operational size bounds,
        WHEN auto_fork_background_watcher runs,
        THEN it rotates the log file with append permissions and records process start metadata.
        """
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        # Write 200 bytes to log file
        self.log_file.write_text("A" * 200, encoding="utf-8")

        # Set threshold to 100 bytes
        res = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            log_max_bytes=100,
        )

        self.assertTrue(res.success)
        # Check that rotated backup file exists
        rotated_files = list(self.feature_dir.glob(".watcher.log.*"))
        self.assertTrue(len(rotated_files) >= 1, "Rotated log file must exist")
        # Check that fresh log file contains startup metadata
        fresh_log = self.log_file.read_text(encoding="utf-8")
        self.assertIn("=== Watcher", fresh_log)

    def test_auto_fork_background_watcher_direct_seam(self) -> None:
        """
        Direct seam verification for auto_fork_background_watcher and AutoForkResult.
        """
        from scripts.internal.implement_spawn import auto_fork_background_watcher, AutoForkResult

        res = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
        )

        self.assertIsInstance(res, AutoForkResult)
        self.assertTrue(bool(res))
        self.assertTrue(res.success)
        self.assertIsNotNone(res.pid)
        self.assertIn(str(res.pid), res.diagnostic)
        self.assertEqual(res.fallback_command, "./scripts/implement-spawn.sh --watch")
        self.assertEqual(res.pid_file, self.pid_file)
        self.assertEqual(res.log_file, self.log_file)

    def test_auto_spawn_bg_frontier_auto_spawns_watcher(self) -> None:
        """
        [AUTO-SPAWN-BG-01] Validates that ./scripts/implement-spawn.sh --frontier --auto
        automatically forks and detaches the background watcher upon frontier tab spawning.
        """
        from scripts.internal.implement_spawn import (
            implement_spawn_entrypoint,
            is_process_alive,
        )

        status = implement_spawn_entrypoint(
            ["--frontier", "--auto", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertEqual(status.exit_code, 0)
        self.assertIn("05", status.spawned_conversations)
        self.assertTrue(self.pid_file.is_file())
        pid = int(self.pid_file.read_text(encoding="utf-8").strip())
        self.assertTrue(is_process_alive(pid))
        self.assertTrue(self.log_file.is_file())

    def test_edge_auto_pid_corrupted_file_cleaned_up(self) -> None:
        """
        [EDGE-AUTO-PID-01] GIVEN a corrupted / non-numeric .watcher.pid file,
        WHEN auto_fork_background_watcher runs,
        THEN it safely cleans up the corrupted file and writes a valid PID.
        """
        from scripts.internal.implement_spawn import (
            auto_fork_background_watcher,
            is_process_alive,
        )

        self.pid_file.write_text("corrupted_invalid_pid_garbage\n", encoding="utf-8")

        res = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
        )

        self.assertTrue(res.success)
        self.assertFalse(res.is_existing)
        self.assertIsNotNone(res.pid)
        assert res.pid is not None
        self.assertTrue(is_process_alive(res.pid))
        self.assertEqual(int(self.pid_file.read_text(encoding="utf-8").strip()), res.pid)

    def test_is_process_alive_permission_error_and_special_pids(self) -> None:
        """
        [EDGE-AUTO-PID-01] Verifies that is_process_alive handles special PIDs (None, 0, negative),
        and treats PermissionError / EPERM as alive (process exists on Unix).
        """
        import errno
        from unittest.mock import patch
        from scripts.internal.implement_spawn import is_process_alive

        self.assertFalse(is_process_alive(None))
        self.assertFalse(is_process_alive(0))
        self.assertFalse(is_process_alive(-1))
        self.assertFalse(is_process_alive(-999))

        with patch("scripts.internal.implement_spawn.os.kill", side_effect=PermissionError("Operation not permitted")):
            self.assertTrue(is_process_alive(12345))

        with patch("scripts.internal.implement_spawn.os.kill", side_effect=OSError(errno.EPERM, "EPERM")):
            self.assertTrue(is_process_alive(12345))

        with patch("scripts.internal.implement_spawn.os.kill", side_effect=ProcessLookupError("No such process")):
            self.assertFalse(is_process_alive(12345))

        with patch("scripts.internal.implement_spawn.os.kill", side_effect=OSError(errno.ESRCH, "ESRCH")):
            self.assertFalse(is_process_alive(12345))

    def test_is_process_alive_windows_platform(self) -> None:
        """
        [EDGE-AUTO-PID-01] Verifies Windows liveness checking using kernel32 query.
        """
        from unittest.mock import MagicMock, patch
        from scripts.internal.implement_spawn import is_process_alive

        class MockULong:
            def __init__(self, val: int = 0) -> None:
                self.value = val

        mock_kernel32 = MagicMock()
        mock_kernel32.OpenProcess.return_value = 1234

        mock_ctypes = MagicMock()
        mock_ctypes.windll.kernel32 = mock_kernel32
        mock_ctypes.c_ulong = MockULong
        mock_ctypes.byref = lambda x: x

        # Case 1: STILL_ACTIVE = 259
        def mock_get_exit_code_active(handle: Any, ref: Any) -> int:
            ref.value = 259
            return 1
        mock_kernel32.GetExitCodeProcess.side_effect = mock_get_exit_code_active

        with patch("sys.platform", "win32"), patch.dict("sys.modules", {"ctypes": mock_ctypes}):
            self.assertTrue(is_process_alive(4567))

        # Case 2: Process exited (exit code 0)
        def mock_get_exit_code_dead(handle: Any, ref: Any) -> int:
            ref.value = 0
            return 1
        mock_kernel32.GetExitCodeProcess.side_effect = mock_get_exit_code_dead

        with patch("sys.platform", "win32"), patch.dict("sys.modules", {"ctypes": mock_ctypes}):
            self.assertFalse(is_process_alive(4567))

        # Case 3: OpenProcess failed (handle is 0)
        mock_kernel32.OpenProcess.return_value = 0
        with patch("sys.platform", "win32"), patch.dict("sys.modules", {"ctypes": mock_ctypes}):
            self.assertFalse(is_process_alive(4567))

    def test_edge_auto_pid_with_whitespace_and_formatting(self) -> None:
        """
        [EDGE-AUTO-PID-01] Verifies parsing of .watcher.pid containing whitespace,
        embedded prefixes, or negative numbers.
        """
        from unittest.mock import patch
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        # Case 1: Surrounding whitespace
        self.pid_file.write_text("   88888   \n", encoding="utf-8")
        with patch("scripts.internal.implement_spawn.is_process_alive", return_value=True):
            res = auto_fork_background_watcher(
                root_dir=self.temp_dir,
                feature_dir=self.feature_dir,
            )
            self.assertTrue(res.success)
            self.assertTrue(res.is_existing)
            self.assertEqual(res.pid, 88888)

        # Case 2: Negative number (must be rejected as invalid and cleaned up)
        self.pid_file.write_text("-999\n", encoding="utf-8")
        res2 = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
        )
        self.assertTrue(res2.success)
        self.assertFalse(res2.is_existing)
        self.assertNotEqual(res2.pid, -999)

    def test_auto_fork_background_watcher_mkdir_failure_caught_gracefully(self) -> None:
        """
        [ERR-AUTO-BG-01] Verifies that if feature directory creation fails (e.g. read-only filesystem),
        auto_fork_background_watcher catches the exception, returns success=False,
        and provides the 4-backtick fallback command.
        """
        from unittest.mock import patch
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        with patch.object(Path, "mkdir", side_effect=PermissionError("Read-only filesystem: .scratch")):
            res = auto_fork_background_watcher(
                root_dir=self.temp_dir,
                feature_dir=self.feature_dir,
            )
            self.assertFalse(res.success)
            self.assertIsNone(res.pid)
            self.assertIn("⚠️ [ERR-AUTO-BG-01]", res.diagnostic)
            self.assertIn("Read-only filesystem", res.diagnostic)
            self.assertIn("````bash\n./scripts/implement-spawn.sh --watch\n````", res.diagnostic)

    def test_auto_fork_background_watcher_windows_detachment_flags(self) -> None:
        """
        [AUTO-SPAWN-BG-01] Verifies that on Windows, auto_fork_background_watcher configures
        creationflags (CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS) and does not set start_new_session.
        """
        from unittest.mock import patch
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        orig_popen = subprocess.Popen
        captured_kwargs: dict[str, Any] = {}

        def mock_popen(*args: Any, **kwargs: Any) -> Any:
            captured_kwargs.update(kwargs)
            return orig_popen([sys.executable, "-c", "import time; time.sleep(10)"], stdin=subprocess.DEVNULL)

        with patch("sys.platform", "win32"), patch("scripts.internal.implement_spawn.subprocess.Popen", side_effect=mock_popen):
            res = auto_fork_background_watcher(
                root_dir=self.temp_dir,
                feature_dir=self.feature_dir,
            )
            self.assertTrue(res.success)
            self.assertNotIn("start_new_session", captured_kwargs)
            self.assertIn("creationflags", captured_kwargs)
            expected_flags = 0x00000200 | 0x00000008
            self.assertEqual(captured_kwargs["creationflags"], expected_flags)

    def test_edge_auto_log_rotation_subsecond_collision_handling(self) -> None:
        """
        [EDGE-AUTO-LOG-01] Verifies that if a rotated log backup file for the current second
        already exists, rotation safely appends an index counter and succeeds.
        """
        from unittest.mock import patch
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        self.log_file.write_text("X" * 200, encoding="utf-8")
        fixed_time = 1700000000
        existing_backup = self.feature_dir / f".watcher.log.{fixed_time}"
        existing_backup.write_text("prior backup", encoding="utf-8")

        with patch("scripts.internal.implement_spawn.time.time", return_value=float(fixed_time)):
            res = auto_fork_background_watcher(
                root_dir=self.temp_dir,
                feature_dir=self.feature_dir,
                log_max_bytes=100,
            )
            self.assertTrue(res.success)
            collision_backup = self.feature_dir / f".watcher.log.{fixed_time}_1"
            self.assertTrue(collision_backup.is_file(), f"{collision_backup} must exist")
            self.assertTrue(existing_backup.is_file(), f"{existing_backup} must remain preserved")

    def test_auto_fork_pid_write_failure_kills_orphan_proc(self) -> None:
        """
        [ERR-AUTO-BG-01] Verifies that if recording .watcher.pid fails after Popen,
        the newly spawned process is cleanly terminated to prevent orphaned daemon leaks.
        """
        from unittest.mock import MagicMock, patch
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        dummy_proc = MagicMock()
        dummy_proc.pid = 77777

        orig_write_text = Path.write_text

        def mock_write_text(self_path: Path, *args: Any, **kwargs: Any) -> int:
            if self_path.name == ".watcher.pid":
                raise OSError("Disk quota exceeded on writing PID file")
            return orig_write_text(self_path, *args, **kwargs)

        with patch("scripts.internal.implement_spawn.subprocess.Popen", return_value=dummy_proc):
            with patch.object(Path, "write_text", side_effect=mock_write_text, autospec=True):
                res = auto_fork_background_watcher(
                    root_dir=self.temp_dir,
                    feature_dir=self.feature_dir,
                )
                self.assertFalse(res.success)
                dummy_proc.kill.assert_called_once()
                self.assertIn("Disk quota exceeded", res.diagnostic)


class TestWatcherLog(unittest.TestCase):
    """
    Ticket 06: Watcher Log Redirection, Rotation & CLI Wrapper Support.
    Validates [EDGE-AUTO-LOG-01] and [EDGE-AUTO-PID-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_watcher_log_")
        self.feature_slug = "hybrid-watcher"
        self.feature_dir = Path(self.temp_dir) / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.pid_file = self.feature_dir / ".watcher.pid"
        self.log_file = self.feature_dir / ".watcher.log"
        self.task_graph = self.feature_dir / "task-graph.md"
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.mock_script.write_text(
            """#!/usr/bin/env python3
import json, sys
res = {"response": {"newConversation": {"prompt": sys.argv[-1] if len(sys.argv) > 1 else "", "conversationId": "mock-cid-06"}}}
sys.stdout.write(json.dumps(res) + "\\n")
sys.exit(0)
""",
            encoding="utf-8",
        )
        self.mock_script.chmod(0o755)
        self._setup_ticket("06", "Watcher Log Redirection and Rotation", "ready-for-agent")

    def tearDown(self) -> None:
        from scripts.internal.implement_spawn import _ACTIVE_DETACHED_PROCS

        for proc in list(_ACTIVE_DETACHED_PROCS):
            try:
                proc.kill()
                proc.wait(timeout=1.0)
            except Exception:
                pass
        _ACTIVE_DETACHED_PROCS.clear()

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _setup_ticket(self, tid: str, title: str, status: str) -> None:
        tf = self.issues_dir / f"{tid}-{title.lower().replace(' ', '-')}.md"
        tf.write_text(
            f"""# {tid}: {title}

**Status:** {status}
**Blocked by:** none
**Context:** .scratch/{self.feature_slug}/spec.md
**Seam:** scripts/implement-spawn.sh#main
**Verification:** python3 -m unittest tests/test_implement_spawn.py -k "WatcherLog"

## Acceptance Criteria
- [ ] AC1
""",
            encoding="utf-8",
        )
        self.task_graph.write_text(
            f"""# Task Graph
| Ticket | Status | Dependencies |
|--------|--------|--------------|
| [#{tid}](issues/{tf.name}) | {status} | none |
""",
            encoding="utf-8",
        )

    def test_edge_auto_log_helpers_public_seam(self) -> None:
        """
        Tests the direct public helper seams: rotate_watcher_log, get_active_watcher_pid,
        cleanup_stale_pid_file, and record_watcher_start_metadata.
        """
        from scripts.internal.implement_spawn import (
            cleanup_stale_pid_file,
            get_active_watcher_pid,
            record_watcher_start_metadata,
            rotate_watcher_log,
        )

        # 1. rotate_watcher_log on non-existent file returns None
        non_existent = self.feature_dir / "nonexistent.log"
        self.assertIsNone(rotate_watcher_log(non_existent))

        # 2. rotate_watcher_log on file under threshold returns None
        small_log = self.feature_dir / "small.log"
        small_log.write_text("hello", encoding="utf-8")
        self.assertIsNone(rotate_watcher_log(small_log, max_bytes=100))
        self.assertTrue(small_log.is_file())

        # 3. rotate_watcher_log on oversized file rotates and returns backup path
        oversized_log = self.feature_dir / "oversized.log"
        oversized_log.write_text("X" * 150, encoding="utf-8")
        backup = rotate_watcher_log(oversized_log, max_bytes=100)
        self.assertIsNotNone(backup)
        assert backup is not None
        self.assertTrue(backup.is_file())
        self.assertFalse(oversized_log.exists())

        # 4. record_watcher_start_metadata writes metadata header
        target_log = self.feature_dir / "recorded.log"
        record_watcher_start_metadata(target_log, "test-feat", 3600, pid=12345)
        content = target_log.read_text(encoding="utf-8")
        self.assertIn("=== Watcher Spawn Session Started:", content)
        self.assertIn("Feature: test-feat", content)
        self.assertIn("Timeout: 3600s", content)
        self.assertIn("PID=12345", content)

        # 5. cleanup_stale_pid_file
        pid_file = self.feature_dir / "stale.pid"
        pid_file.write_text("999999\n", encoding="utf-8")
        self.assertTrue(cleanup_stale_pid_file(pid_file))
        self.assertFalse(pid_file.exists())

        # 6. get_active_watcher_pid with live PID and dead PID
        pid_file.write_text(f"{os.getpid()}\n", encoding="utf-8")
        self.assertEqual(get_active_watcher_pid(pid_file), os.getpid())

        pid_file.write_text("999999\n", encoding="utf-8")
        self.assertIsNone(get_active_watcher_pid(pid_file))

    def test_edge_auto_log_redirection_and_append_across_sessions(self) -> None:
        """
        [EDGE-AUTO-LOG-01] Validates that multiple auto-spawn sessions append process
        start metadata and detachment logs cleanly to .watcher.log without truncating.
        """
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        # First session
        res1 = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            timeout=3600,
        )
        self.assertTrue(res1.success)
        self.assertIsNotNone(res1.pid)
        self.assertTrue(self.log_file.is_file())
        content1 = self.log_file.read_text(encoding="utf-8")
        self.assertIn("=== Watcher Spawn Session Started:", content1)
        self.assertIn(f"Feature: {self.feature_slug}", content1)
        self.assertIn("Timeout: 3600s", content1)
        self.assertIn(f"=== Watcher Process Detached (PID: {res1.pid}", content1)

        # Simulate existing process finished/cleaned up so second session can run
        self.pid_file.unlink(missing_ok=True)

        # Second session with custom timeout
        res2 = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            timeout=1800,
        )
        self.assertTrue(res2.success)
        self.assertIsNotNone(res2.pid)
        content2 = self.log_file.read_text(encoding="utf-8")
        # Both sessions must be present in the log (clean append)
        self.assertIn(f"=== Watcher Process Detached (PID: {res1.pid}", content2)
        self.assertIn(f"=== Watcher Process Detached (PID: {res2.pid}", content2)
        self.assertIn("Timeout: 1800s", content2)

    def test_edge_auto_log_rotation_on_size_bounds(self) -> None:
        """
        [EDGE-AUTO-LOG-01] Validates that when .watcher.log reaches log_max_bytes,
        auto_fork_background_watcher rotates the existing log and initializes a fresh log.
        """
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        # Pre-seed log with 500 bytes of dummy text
        self.log_file.write_text("H" * 500, encoding="utf-8")

        res = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            timeout=3600,
            log_max_bytes=250,
        )
        self.assertTrue(res.success)
        self.assertIsNotNone(res.pid)

        # Check backup file created
        backups = list(self.feature_dir.glob(".watcher.log.*"))
        self.assertEqual(len(backups), 1, "Expected exactly 1 rotated backup log")
        self.assertEqual(backups[0].read_text(encoding="utf-8"), "H" * 500)

        # Check fresh log file contains startup metadata and PID
        fresh_content = self.log_file.read_text(encoding="utf-8")
        self.assertIn("=== Watcher Spawn Session Started:", fresh_content)
        self.assertIn(f"PID: {res.pid}", fresh_content)

    def test_edge_auto_log_diagnostic_readability_no_exclusive_lock(self) -> None:
        """
        [EDGE-AUTO-LOG-01] Ensures that .watcher.log is opened without exclusive file locking,
        allowing diagnostic tools to read and tail logs while the watcher is running.
        """
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        res = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            timeout=3600,
        )
        self.assertTrue(res.success)

        # Concurrently read .watcher.log using normal open('r') and verify permissions
        with open(self.log_file, "r", encoding="utf-8") as diag_reader:
            lines = diag_reader.readlines()
            self.assertTrue(len(lines) >= 1)

        # File mode permissions should allow group/other read (0o644)
        stat_mode = self.log_file.stat().st_mode & 0o777
        self.assertTrue(bool(stat_mode & 0o444), f"Expected read permissions on {self.log_file}, got octal {oct(stat_mode)}")

    def test_edge_auto_pid_liveness_reuse_existing_watcher(self) -> None:
        """
        [EDGE-AUTO-PID-01] Validates that when an active watcher PID is in .watcher.pid,
        a subsequent auto-spawn invocation detects process liveness, returns is_existing=True,
        and avoids launching a duplicate watcher process.
        """
        from scripts.internal.implement_spawn import (
            _ACTIVE_DETACHED_PROCS,
            auto_fork_background_watcher,
        )

        res1 = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            timeout=3600,
        )
        self.assertTrue(res1.success)
        self.assertFalse(res1.is_existing)
        orig_proc_count = len(_ACTIVE_DETACHED_PROCS)

        # Second call while process is still alive
        res2 = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            timeout=3600,
        )
        self.assertTrue(res2.success)
        self.assertTrue(res2.is_existing)
        self.assertEqual(res2.pid, res1.pid)
        self.assertEqual(len(_ACTIVE_DETACHED_PROCS), orig_proc_count, "Must not spawn redundant detached process")
        self.assertIn("already active", res2.diagnostic)
        self.assertIn(f"PID: {res1.pid}", res2.diagnostic)

    def test_edge_auto_pid_liveness_cleanup_stale_pid_and_respawn(self) -> None:
        """
        [EDGE-AUTO-PID-01] Validates that when .watcher.pid holds a stale or non-existent PID,
        the spawner cleans up the stale PID file and launches a fresh watcher process.
        """
        from scripts.internal.implement_spawn import (
            auto_fork_background_watcher,
            is_process_alive,
        )

        # Write a non-existent dead PID
        dead_pid = 999999
        while is_process_alive(dead_pid):
            dead_pid += 1
        self.pid_file.write_text(f"{dead_pid}\n", encoding="utf-8")

        res = auto_fork_background_watcher(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            timeout=3600,
        )
        self.assertTrue(res.success)
        self.assertFalse(res.is_existing)
        self.assertNotEqual(res.pid, dead_pid)
        current_pid = int(self.pid_file.read_text(encoding="utf-8").strip())
        self.assertEqual(current_pid, res.pid)

    def test_cli_wrapper_help_exposes_timeout_and_watch(self) -> None:
        """
        Validates that scripts/implement-spawn.sh --help exposes --timeout with default of 3600s
        and clear usage text.
        """
        sh_path = REPO_ROOT / "scripts" / "implement-spawn.sh"
        self.assertTrue(sh_path.is_file())

        proc = subprocess.run(
            [str(sh_path), "--help"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("--timeout", proc.stdout)
        self.assertIn("3600", proc.stdout)
        self.assertIn("default: 600", proc.stdout)
        self.assertIn("--watch", proc.stdout)
        self.assertIn("--auto", proc.stdout)

    def test_cli_wrapper_timeout_argument_parsing(self) -> None:
        """
        Validates argument parser handling of --timeout parameter with default and custom values.
        """
        from scripts.internal.implement_spawn import create_argument_parser

        parser = create_argument_parser(REPO_ROOT)

        # Default timeout
        args_default = parser.parse_args(["--frontier", "--auto"])
        self.assertEqual(args_default.timeout, 3600)

        # Custom timeout
        args_custom = parser.parse_args(["--frontier", "--auto", "--timeout", "1200"])
        self.assertEqual(args_custom.timeout, 1200)

    def test_frontier_auto_spawns_watcher_with_pid_and_log(self) -> None:
        """
        [EDGE-AUTO-PID-01] & [EDGE-AUTO-LOG-01] Full integration test via implement_spawn_entrypoint:
        ./scripts/implement-spawn.sh --frontier --auto spawns worker, creates .watcher.pid and .watcher.log,
        and subsequent call reuses existing watcher.
        """
        from scripts.internal.implement_spawn import implement_spawn_entrypoint

        status = implement_spawn_entrypoint(
            ["--frontier", "--auto", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertEqual(status.exit_code, 0)
        self.assertTrue(self.pid_file.is_file())
        self.assertTrue(self.log_file.is_file())

        first_pid = int(self.pid_file.read_text(encoding="utf-8").strip())

        # Second invocation
        status2 = implement_spawn_entrypoint(
            ["--frontier", "--auto", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )
        # Should still exit 0, and reuse first_pid if ticket is still unblocked or report existing watcher
        self.assertEqual(status2.exit_code, 0)
        self.assertTrue(self.pid_file.is_file())
        second_pid = int(self.pid_file.read_text(encoding="utf-8").strip())
        self.assertEqual(second_pid, first_pid)


class TestImplementSpawnIntegrationReactiveAutoAdvance(unittest.TestCase):
    """
    Ticket 07: Reactive Auto-Advance & Reconcile Integration Suite.
    Validates [REAC-SPAWN-01] and [GATE-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_spawn_integration_")
        self.feature_slug = "test-feature"
        self.feature_dir = Path(self.temp_dir) / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.log_file = Path(self.temp_dir) / "mock_agentapi.log"

        # Mock agentapi script returning valid conversation JSON payload
        mock_code = (
            "#!/usr/bin/env python3\n"
            "import json\n"
            "import sys\n\n"
            f"log_file = {repr(str(self.log_file))}\n"
            "with open(log_file, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(sys.argv) + '\\n')\n\n"
            "if len(sys.argv) > 1 and sys.argv[1] == 'new-conversation':\n"
            "    out = {'conversationId': 'conv-auto-spawn-002', 'status': 'created'}\n"
            "    print(json.dumps(out))\n"
            "    sys.exit(0)\n"
            "elif len(sys.argv) > 1 and sys.argv[1] == 'send-message':\n"
            "    print(json.dumps({'status': 'delivered'}))\n"
            "    sys.exit(0)\n"
            "else:\n"
            "    print(json.dumps({'status': 'ok'}))\n"
            "    sys.exit(0)\n"
        )
        self.mock_script.write_text(mock_code, encoding="utf-8")
        self.mock_script.chmod(0o755)

        # Initialize mock git repository
        subprocess.run(["git", "init"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.temp_dir, capture_output=True, check=True)
        (Path(self.temp_dir) / "README.md").write_text("# Test Repo\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "initial commit"], cwd=self.temp_dir, capture_output=True, check=True)

    def tearDown(self) -> None:
        from scripts.internal.implement_spawn import _ACTIVE_DETACHED_PROCS

        for proc in list(_ACTIVE_DETACHED_PROCS):
            try:
                proc.kill()
                proc.wait(timeout=1.0)
            except Exception:
                pass
        _ACTIVE_DETACHED_PROCS.clear()
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_reactive_auto_advance_e2e_watcher_completion_spawns_next_ticket(self) -> None:
        """
        [REAC-SPAWN-01]: GIVEN the Command Center session in standby state awaiting worker completion,
        WHEN the background watcher task detects ticket completion and exits 0,
        THEN the Command Center awakens via <SYSTEM_MESSAGE>, verifies the commit on HEAD,
        updates the on-disk task graph, and in --auto mode immediately spawns the next frontier
        ticket with an auto-forked watcher without manual re-prompting.
        """
        from scripts.internal.implement_spawn import (
            implement_spawn_entrypoint,
            is_process_alive,
            watch_for_signals,
        )

        # 1. Setup session and issues: Ticket 01 in-progress, Ticket 02 ready-for-agent blocked by 01
        session_data = {
            "feature": self.feature_slug,
            "createdAt": "2026-11-14T00:00:00Z",
            "activePhase": "implementation",
            "commandCenterConvId": "conv-cc-standby-001",
            "fixLoopCount": 0,
            "reviewedCommits": [],
        }
        (self.feature_dir / "session.json").write_text(json.dumps(session_data, indent=2), encoding="utf-8")

        ticket_01 = (
            "---\n"
            "id: 01\n"
            "title: Foundation Scaffolding\n"
            "status: in-progress\n"
            "---\n"
            "# 01: Foundation Scaffolding\n"
        )
        (self.issues_dir / "01-foundation.md").write_text(ticket_01, encoding="utf-8")

        ticket_02 = (
            "---\n"
            "id: 02\n"
            "title: Reactive Engine\n"
            "status: ready-for-agent\n"
            "blocked-by: 01\n"
            "---\n"
            "# 02: Reactive Engine\n"
            "**Blocked by:** 01: Foundation Scaffolding\n"
        )
        (self.issues_dir / "02-reactive-engine.md").write_text(ticket_02, encoding="utf-8")

        task_graph = (
            "# 🧭 Task Graph: Test Feature\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-foundation.md) | Foundation Scaffolding | None | 🟡 in-progress | - |\n"
            "| [02](issues/02-reactive-engine.md) | Reactive Engine | 01 | ⏳ ready-for-agent | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(task_graph, encoding="utf-8")

        # 2. Worker simulates completing Ticket 01: commits slice to HEAD and drops signal token
        slice_file = Path(self.temp_dir) / "src" / "foundation.py"
        slice_file.parent.mkdir(parents=True, exist_ok=True)
        slice_file.write_text("# foundation slice\n", encoding="utf-8")
        subprocess.run(["git", "add", "src/foundation.py"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "feat(01): complete foundation scaffolding"], cwd=self.temp_dir, capture_output=True, check=True)
        head_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.temp_dir, capture_output=True, text=True, check=True).stdout.strip()

        token_file = self.feature_dir / ".pending_signal_01.json"
        token_file.write_text(
            json.dumps({
                "ticketId": "01",
                "commitSha": head_sha,
                "commandCenterConvId": "conv-cc-standby-001",
            }),
            encoding="utf-8",
        )
        self.assertTrue(token_file.is_file())

        # 3. Background watcher task detects token and exits 0
        watch_code, watch_msg = watch_for_signals(
            root_dir=Path(self.temp_dir),
            feature_dir=self.feature_dir,
            timeout=10,
        )
        self.assertEqual(watch_code, 0)
        self.assertIn("SIGNAL_RECEIVED: Ticket 01 completed", watch_msg)
        self.assertFalse(token_file.exists(), "Watcher must unlink signal token upon detection")

        # 4. Command Center awakens via <SYSTEM_MESSAGE> notification and executes implement-spawn in --auto mode
        sys_message = f"<SYSTEM_MESSAGE> Background task completed: {watch_msg}"
        status = implement_spawn_entrypoint(
            ["--signal", sys_message, "--auto", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertEqual(status.exit_code, 0, f"Command Center auto-advance failed: {status.message}")
        self.assertEqual(status.target_tickets, ["02"])
        self.assertIn("02", status.spawned_conversations)
        self.assertEqual(status.spawned_conversations["02"], "conv-auto-spawn-002")

        # 5. Verify on-disk task graph updated: Ticket 01 resolved with commit SHA, Ticket 02 claimed/in-progress
        tg_text = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("✅ resolved", tg_text)
        self.assertIn(head_sha[:7], tg_text)
        self.assertIn("🟡 in-progress", tg_text)

        # Verify issues frontmatter updated on disk
        t1_text = (self.issues_dir / "01-foundation.md").read_text(encoding="utf-8")
        self.assertIn("status: resolved", t1_text.lower())
        t2_text = (self.issues_dir / "02-reactive-engine.md").read_text(encoding="utf-8")
        self.assertIn("status: in-progress", t2_text.lower())

        # 6. Verify auto-forked background watcher spawned for next ticket
        pid_file = self.feature_dir / ".watcher.pid"
        log_file = self.feature_dir / ".watcher.log"
        self.assertTrue(pid_file.is_file(), "Auto-forked watcher PID file must exist on disk")
        self.assertTrue(log_file.is_file(), "Auto-forked watcher log file must exist on disk")
        watcher_pid = int(pid_file.read_text(encoding="utf-8").strip())
        self.assertTrue(is_process_alive(watcher_pid), f"Watcher process {watcher_pid} must be running")

    def test_reactive_auto_advance_preflight_reconciles_commits_with_zero_seam_inference(self) -> None:
        """
        [GATE-01]: GIVEN an active Command Center session before tab spawning with historical commits on HEAD,
        WHEN /implement-spawn is invoked,
        THEN the engine executes pre-flight reconciliation, audits commit messages for explicit
        ticket identifiers, strictly enforces Zero Seam-Only Inference, and refreshes the active DAG frontier.
        """
        from scripts.internal.implement_spawn import (
            implement_spawn_entrypoint,
        )

        # 1. Setup feature DAG:
        # - Ticket 01: in-progress, Seam: src/auth.py
        # - Ticket 02: ready-for-agent, blocked by 01, Seam: src/profile.py
        # - Ticket 03: ready-for-agent, Seam: src/utils.py
        ticket_01 = (
            "---\n"
            "id: 01\n"
            "title: Auth Module\n"
            "status: in-progress\n"
            "---\n"
            "# 01: Auth Module\n"
            "**Seam:** src/auth.py\n"
        )
        (self.issues_dir / "01-auth.md").write_text(ticket_01, encoding="utf-8")

        ticket_02 = (
            "---\n"
            "id: 02\n"
            "title: Profile Service\n"
            "status: ready-for-agent\n"
            "blocked-by: 01\n"
            "---\n"
            "# 02: Profile Service\n"
            "**Blocked by:** 01: Auth Module\n"
            "**Seam:** src/profile.py\n"
        )
        (self.issues_dir / "02-profile.md").write_text(ticket_02, encoding="utf-8")

        ticket_03 = (
            "---\n"
            "id: 03\n"
            "title: Utility Helpers\n"
            "status: ready-for-agent\n"
            "---\n"
            "# 03: Utility Helpers\n"
            "**Seam:** src/utils.py\n"
        )
        (self.issues_dir / "03-utils.md").write_text(ticket_03, encoding="utf-8")

        task_graph = (
            "# 🧭 Task Graph: Test Feature\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| [01](issues/01-auth.md) | Auth Module | None | 🟡 in-progress | - |\n"
            "| [02](issues/02-profile.md) | Profile Service | 01 | ⏳ ready-for-agent | - |\n"
            "| [03](issues/03-utils.md) | Utility Helpers | None | ⏳ ready-for-agent | - |\n"
        )
        (self.feature_dir / "task-graph.md").write_text(task_graph, encoding="utf-8")

        # 2. Historical commits on HEAD:
        # Commit A: Touches src/utils.py (Ticket 03's seam) WITHOUT explicit ticket token in commit message
        src_dir = Path(self.temp_dir) / "src"
        src_dir.mkdir(parents=True, exist_ok=True)
        (src_dir / "utils.py").write_text("# utility functions\n", encoding="utf-8")
        subprocess.run(["git", "add", "src/utils.py"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "refactor(utils): incidental cleanup and optimization"], cwd=self.temp_dir, capture_output=True, check=True)

        # Commit B: Touches src/auth.py WITH explicit ticket identifier [01]
        (src_dir / "auth.py").write_text("# auth functions\n", encoding="utf-8")
        subprocess.run(["git", "add", "src/auth.py"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "feat(ticket-01): implement auth module [01]"], cwd=self.temp_dir, capture_output=True, check=True)
        commit_01_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.temp_dir, capture_output=True, text=True, check=True).stdout.strip()

        # 3. Invoke implement-spawn in frontier mode
        status = implement_spawn_entrypoint(
            ["--frontier", "--limit", "1", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertEqual(status.exit_code, 0, f"Frontier execution failed: {status.message}")

        # 4. Verify pre-flight reconciliation audited commit messages:
        # Ticket 01 has explicit token -> reconciled to resolved
        t1_text = (self.issues_dir / "01-auth.md").read_text(encoding="utf-8")
        self.assertIn("status: resolved", t1_text.lower())

        # Ticket 03 touched file seam but had NO explicit token -> strictly NOT reconciled (Zero Seam-Only Inference)
        t3_text = (self.issues_dir / "03-utils.md").read_text(encoding="utf-8")
        self.assertNotIn("status: resolved", t3_text.lower())
        self.assertIn("status: ready-for-agent", t3_text.lower())

        # 5. Verify task-graph.md reflects truth
        tg_text = (self.feature_dir / "task-graph.md").read_text(encoding="utf-8")
        self.assertIn("✅ resolved", tg_text)
        self.assertIn(commit_01_sha[:7], tg_text)

        # 6. Verify DAG frontier refresh: Ticket 01 resolution unblocked Ticket 02; Ticket 02 was spawned
        self.assertEqual(status.target_tickets, ["02"])
        self.assertIn("02", status.spawned_conversations)


class TestWorkerModelValidationAndInheritanceTicket04(unittest.TestCase):
    """
    Ticket 04: Validate Worker Model Arguments and Omit --model CLI Flag When Inheriting Coordinator Model.
    Validates [ERR-MODEL-01] and [EDGE-MODEL-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="implement_spawn_ticket04_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-feature"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        self.log_file = Path(self.temp_dir) / "mock_agentapi.log"

        self.mock_script.write_text(
            f"""#!/usr/bin/env python3
import json
import sys

log_file = {repr(str(self.log_file))}
with open(log_file, "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv) + "\\n")

res = {{"response": {{"newConversation": {{"prompt": sys.argv[-1] if len(sys.argv) > 1 else "", "conversationId": "ticket04-conv-id-12345"}}}}}}
sys.stdout.write(json.dumps(res) + "\\n")
sys.exit(0)
""",
            encoding="utf-8",
        )
        self.mock_script.chmod(0o755)

        # Initialize mock git repository in temp_dir for git rev-parse HEAD and ticket signals
        subprocess.run(["git", "init"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.temp_dir, capture_output=True, check=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None",
        seam: str = "scripts/seam.py",
    ) -> Path:
        t_path = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Seam:** {seam}\n\n"
            f"Implementation details for {ticket_id}.\n"
        )
        t_path.write_text(content, encoding="utf-8")
        return t_path

    def test_err_model_01_validation_rejects_empty_or_whitespace_strings(self) -> None:
        """
        [ERR-MODEL-01]: validate_worker_model raises ValueError when passed empty string,
        whitespace-only strings, or None.
        """
        invalid_inputs: list[str | None] = ["", "   ", "\t", "\n", " \t \r\n ", None]
        for val in invalid_inputs:
            with self.subTest(invalid_model=val):
                with self.assertRaises(ValueError) as ctx:
                    validate_worker_model(val)
                self.assertIn("empty string", str(ctx.exception).lower())

        # Valid non-empty strings pass and are stripped
        self.assertEqual(validate_worker_model("pro"), "pro")
        self.assertEqual(validate_worker_model("  flash  "), "flash")
        self.assertEqual(validate_worker_model("inherit"), "inherit")

    def test_err_model_01_entrypoint_rejects_empty_or_whitespace_model_flag_without_spawning(self) -> None:
        """
        [ERR-MODEL-01]: implement_spawn_entrypoint returns exit code 1 with diagnostic
        🛑 [ERR-CONFIG-FAILED] Invalid model configuration when passed --model "" or --model "   ",
        and absolutely no worker tab is spawned.
        """
        self._create_ticket("01-task.md", "01", "Task One")

        for flag_val in ["", "   ", "\t"]:
            with self.subTest(flag_val=repr(flag_val)):
                status = implement_spawn_entrypoint(
                    ["01", "--model", flag_val, "--root", str(self.temp_dir)],
                    executable=[sys.executable, str(self.mock_script)],
                )
                self.assertEqual(status.exit_code, 1)
                self.assertIn("🛑 [ERR-CONFIG-FAILED] Invalid model configuration", status.message)
                self.assertFalse(self.log_file.exists(), "No mock agentapi process should have been executed")
                self.assertEqual(len(status.spawned_conversations), 0)

    def test_err_model_01_spawn_conversation_tab_direct_rejects_empty_model(self) -> None:
        """
        [ERR-MODEL-01]: Direct invocation of spawn_conversation_tab with empty or whitespace model
        raises ValueError, preventing dispatch with malformed --model= flag.
        """
        self._create_ticket("01-task.md", "01", "Task One")
        for val in ["", "   "]:
            with self.subTest(model=repr(val)):
                with self.assertRaises(ValueError):
                    spawn_conversation_tab(
                        "01",
                        model=val,
                        root_dir=self.temp_dir,
                        executable=[sys.executable, str(self.mock_script)],
                    )
                self.assertFalse(self.log_file.exists(), "No tab should be spawned when model argument is invalid")

    def test_edge_model_01_spawn_conversation_tab_omits_model_flag_when_inherit(self) -> None:
        """
        [EDGE-MODEL-01]: When model is 'inherit' (default or explicit),
        spawn_conversation_tab omits --model flag from agentapi command vector,
        and records 'inherit' in SpawnTabResult.model.
        """
        self._create_ticket("01-task.md", "01", "Task One")

        # Case A: Default model (omitted) -> defaults to 'inherit'
        res_default = spawn_conversation_tab(
            "01",
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_default.success)
        self.assertEqual(res_default.model, "inherit")

        log_lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        cmd_default = json.loads(log_lines[-1])
        model_flags = [arg for arg in cmd_default if arg.startswith("--model")]
        self.assertEqual(model_flags, [], "Must omit --model CLI argument when inheriting model")

        # Case B: Explicit model="inherit"
        res_explicit = spawn_conversation_tab(
            "01",
            model="inherit",
            root_dir=self.temp_dir,
            executable=[sys.executable, str(self.mock_script)],
        )
        self.assertTrue(res_explicit.success)
        self.assertEqual(res_explicit.model, "inherit")

        log_lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        cmd_explicit = json.loads(log_lines[-1])
        model_flags = [arg for arg in cmd_explicit if arg.startswith("--model")]
        self.assertEqual(model_flags, [], "Must omit --model CLI argument when explicit model is inherit")

    def test_edge_model_01_reactive_auto_spawn_omits_model_flag_and_records_inherit_in_exit_status(self) -> None:
        """
        [EDGE-MODEL-01]: In --auto reactive spawning upon completion signal,
        omits --model CLI argument from agentapi call when inheriting coordinator model,
        and records 'inherit' in SpawnExitStatus.model.
        """
        # Create ticket 16 (resolved) and ticket 17 (blocked by 16)
        self._create_ticket("16-task.md", "16", "Task 16", status="ready-for-agent")
        self._create_ticket("17-task.md", "17", "Task 17", status="ready-for-agent", blockers="16")

        task_graph = self.feature_dir / "task-graph.md"
        task_graph.write_text(
            "# Task Graph\n\n"
            "```mermaid\ngraph TD\n16 --> 17\n```\n\n"
            "- [ ] `16-task.md` (ready-for-agent)\n"
            "- [ ] `17-task.md` (ready-for-agent)\n",
            encoding="utf-8",
        )

        dummy_file = Path(self.temp_dir) / "dummy.txt"
        dummy_file.write_text("ticket 16 slice", encoding="utf-8")
        subprocess.run(["git", "add", "dummy.txt"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "feat(test): ticket 16 commit"], cwd=self.temp_dir, capture_output=True, check=True)
        commit_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.temp_dir, capture_output=True, text=True, check=True).stdout.strip()

        # Invoke implement_spawn_entrypoint with --signal and --auto (default model: inherit)
        status = implement_spawn_entrypoint(
            ["--signal", f"DONE:16 commit={commit_sha}", "--auto", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(self.mock_script)],
        )

        self.assertEqual(status.exit_code, 0)
        self.assertEqual(status.model, "inherit")
        self.assertEqual(status.target_tickets, ["17"])

        log_lines = self.log_file.read_text(encoding="utf-8").strip().splitlines()
        self.assertGreater(len(log_lines), 0)
        cmd_auto = json.loads(log_lines[-1])
        model_flags = [arg for arg in cmd_auto if arg.startswith("--model")]
        self.assertEqual(model_flags, [], "Reactive tab spawn must omit --model flag when inheriting model")

    def test_edge_model_01_status_dataclass_defaults(self) -> None:
        """
        [EDGE-MODEL-01]: SpawnTabResult and SpawnExitStatus default model attribute to 'inherit'.
        """
        tab_res = SpawnTabResult(True, "01")
        self.assertEqual(tab_res.model, "inherit")

        exit_st = SpawnExitStatus(0)
        self.assertEqual(exit_st.model, "inherit")


class TestWorkerStallDetection(unittest.TestCase):
    """
    Ticket 11: Stateful Worker Stall Detection and Activity Timestamp Refresh.
    Validates [STALL-01] and [STALL-02].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_worker_stall_")
        self.test_dir = Path(self.temp_dir)
        self.feature_slug = "stall-detection"
        self.feature_dir = self.test_dir / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.task_graph = self.feature_dir / "task-graph.md"
        self.task_graph.write_text(
            f"# Task Graph: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            "| [11](issues/11-worker.md) | Stateful Worker Stall | - | 🟡 in-progress | - |\n",
            encoding="utf-8",
        )
        self.ticket_file = self.issues_dir / "11-worker.md"
        self.ticket_file.write_text(
            "# 11: Stateful Worker Stall\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** -\n"
            "**Seam:** scripts/internal/implement_spawn.py#watch_for_signals\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_stall_01_parser_defaults_and_signature(self) -> None:
        """
        [STALL-01]: Validates build_parser exposes --stall-timeout (default: 600)
        and watch_for_signals exposes stall_timeout parameter defaulting to 600.
        """
        import inspect
        from scripts.internal.implement_spawn import build_parser, watch_for_signals

        parser = build_parser(self.test_dir)
        stall_action = next(a for a in parser._actions if "--stall-timeout" in a.option_strings)
        self.assertEqual(stall_action.default, 600)
        self.assertEqual(stall_action.type, int)

        sig = inspect.signature(watch_for_signals)
        self.assertIn("stall_timeout", sig.parameters)
        self.assertIn(sig.parameters["stall_timeout"].default, (600, 600.0))

    def test_stall_01_stalled_worker_triggers_diagnostic_and_wakes_cc(self) -> None:
        """
        [STALL-01]: When an in-progress ticket has no activity for >= stall_timeout seconds,
        watch_for_signals emits [STALL_DETECTED] diagnostic identifying ticket ID, inactivity seconds,
        recommended recovery action (--unclaim or tab inspection), increments stall alert counter,
        and exits 0 to wake Command Center.
        """
        import io
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        alert_counts: dict[str, int] = {}
        code, msg = watch_for_signals(
            root_dir=self.test_dir,
            feature_dir=self.feature_dir,
            timeout=2.0,
            poll_interval=0.01,
            stall_timeout=0.05,
            stream=out_stream,
            stall_alert_counts=alert_counts,
        )

        self.assertEqual(code, 0, "Watcher must exit 0 on stall detection to wake Command Center")
        self.assertIn("[STALL_DETECTED]", msg)
        self.assertIn("11", msg, "Diagnostic must identify stalled ticket ID")
        self.assertTrue(
            "unclaim" in msg.lower() or "tab" in msg.lower(),
            "Diagnostic must recommend recovery action (--unclaim or tab inspection)",
        )
        self.assertEqual(alert_counts.get("11"), 1, "Stall alert counter for ticket 11 must be incremented to 1")
        self.assertIn("[STALL_DETECTED]", out_stream.getvalue())

    def test_stall_01_simulated_300s_inactivity_threshold(self) -> None:
        """
        [STALL-01]: Validates simulated 300s elapsed threshold using mocked time.time()
        triggering [STALL_DETECTED] with 300s elapsed and incrementing alert counter.
        """
        import io
        from unittest.mock import patch
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        alert_counts: dict[str, int] = {}
        fake_times = [1000.0, 1000.0, 1300.0, 1301.0]

        def fake_time() -> float:
            if fake_times:
                return fake_times.pop(0)
            return 1302.0

        with patch("time.time", side_effect=fake_time):
            code, msg = watch_for_signals(
                root_dir=self.test_dir,
                feature_dir=self.feature_dir,
                timeout=3600,
                poll_interval=2.0,
                stall_timeout=300,
                stream=out_stream,
                stall_alert_counts=alert_counts,
            )

        self.assertEqual(code, 0)
        self.assertIn("[STALL_DETECTED]", msg)
        self.assertIn("11", msg)
        self.assertIn("300s", msg)
        self.assertEqual(alert_counts.get("11"), 1)

    def test_stall_02_activity_refresh_via_execution_state(self) -> None:
        """
        [STALL-02]: When worker actively updates execution-state.json within stall_timeout,
        activity timestamp refreshes and zero false-positive [STALL_DETECTED] alerts are emitted.
        """
        import io
        from unittest.mock import patch
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        alert_counts: dict[str, int] = {}
        # Timeline:
        # t=1000: start
        # t=1200: worker touches execution-state.json (activity!) -> refresh to 1200
        # t=1350: completion token placed (total 350s since start > 300, but only 150s since activity)
        fake_times = [1000.0, 1000.0, 1200.0, 1350.0]

        def fake_time() -> float:
            if fake_times:
                return fake_times.pop(0)
            return 1351.0

        def fake_sleep(_sec: float) -> None:
            # First sleep at 1000: update execution-state.json
            exec_state = self.feature_dir / "execution-state.json"
            if not exec_state.exists():
                exec_state.write_text(json.dumps({"stage": "builder"}), encoding="utf-8")
            else:
                # Second sleep at 1200: place completion token
                sig_file = self.feature_dir / ".pending_signal_11.json"
                sig_file.write_text(json.dumps({"ticketId": "11", "commitSha": "deadbeef"}), encoding="utf-8")

        with patch("time.time", side_effect=fake_time), patch("time.sleep", side_effect=fake_sleep):
            code, msg = watch_for_signals(
                root_dir=self.test_dir,
                feature_dir=self.feature_dir,
                timeout=3600,
                poll_interval=2.0,
                stall_timeout=300,
                stream=out_stream,
                stall_alert_counts=alert_counts,
            )

        self.assertEqual(code, 0)
        self.assertIn("Ticket 11 completed", msg)
        self.assertNotIn("[STALL_DETECTED]", msg)
        self.assertEqual(alert_counts.get("11", 0), 0)

    def test_stall_02_activity_refresh_via_stage1_report(self) -> None:
        """
        [STALL-02]: When worker writes stage1-11.md within stall_timeout,
        activity timestamp refreshes and zero false-positive [STALL_DETECTED] alerts are emitted.
        """
        import io
        from unittest.mock import patch
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        alert_counts: dict[str, int] = {}
        fake_times = [1000.0, 1000.0, 1250.0, 1400.0]

        def fake_time() -> float:
            if fake_times:
                return fake_times.pop(0)
            return 1401.0

        def fake_sleep(_sec: float) -> None:
            stage1_report = self.feature_dir / "stage1-11.md"
            if not stage1_report.exists():
                stage1_report.write_text("# Stage 1 Report for 11\nstatus: green\n", encoding="utf-8")
            else:
                sig_file = self.feature_dir / ".pending_signal_11.json"
                sig_file.write_text(json.dumps({"ticketId": "11", "commitSha": "cafe123"}), encoding="utf-8")

        with patch("time.time", side_effect=fake_time), patch("time.sleep", side_effect=fake_sleep):
            code, msg = watch_for_signals(
                root_dir=self.test_dir,
                feature_dir=self.feature_dir,
                timeout=3600,
                poll_interval=2.0,
                stall_timeout=300,
                stream=out_stream,
                stall_alert_counts=alert_counts,
            )

        self.assertEqual(code, 0)
        self.assertIn("Ticket 11 completed", msg)
        self.assertNotIn("[STALL_DETECTED]", msg)
        self.assertEqual(alert_counts.get("11", 0), 0)

    def test_stall_02_activity_refresh_via_git_working_tree(self) -> None:
        """
        [STALL-02]: When worker modifies tracked files in git working tree within stall_timeout,
        activity timestamp refreshes and zero false-positive [STALL_DETECTED] alerts are emitted.
        """
        import io
        from unittest.mock import patch
        from scripts.internal.implement_spawn import watch_for_signals

        # Initialize real git repo in temp_dir
        subprocess.run(["git", "init"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.temp_dir, capture_output=True, check=True)
        src_file = self.test_dir / "seam_worker.py"
        src_file.write_text("# initial production seam\n", encoding="utf-8")
        subprocess.run(["git", "add", "seam_worker.py"], cwd=self.temp_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.temp_dir, capture_output=True, check=True)

        out_stream = io.StringIO()
        alert_counts: dict[str, int] = {}
        fake_times = [1000.0, 1000.0, 1200.0, 1350.0]

        def fake_time() -> float:
            if fake_times:
                return fake_times.pop(0)
            return 1351.0

        def fake_sleep(_sec: float) -> None:
            if src_file.read_text(encoding="utf-8") == "# initial production seam\n":
                # Worker modifies source file
                src_file.write_text("# worker modified production seam\n", encoding="utf-8")
            else:
                sig_file = self.feature_dir / ".pending_signal_11.json"
                sig_file.write_text(json.dumps({"ticketId": "11", "commitSha": "f00ba42"}), encoding="utf-8")

        with patch("time.time", side_effect=fake_time), patch("time.sleep", side_effect=fake_sleep):
            code, msg = watch_for_signals(
                root_dir=self.test_dir,
                feature_dir=self.feature_dir,
                timeout=3600,
                poll_interval=2.0,
                stall_timeout=300,
                stream=out_stream,
                stall_alert_counts=alert_counts,
            )

        self.assertEqual(code, 0)
        self.assertIn("Ticket 11 completed", msg)
        self.assertNotIn("[STALL_DETECTED]", msg)
        self.assertEqual(alert_counts.get("11", 0), 0)

    def test_auto_fork_background_watcher_accepts_and_forwards_stall_timeout(self) -> None:
        """
        Validates auto_fork_background_watcher accepts stall_timeout and forwards
        --stall-timeout to the spawned watcher process when different from 300.
        """
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        # Call with custom stall_timeout
        res = auto_fork_background_watcher(
            root_dir=self.test_dir,
            feature_dir=self.feature_dir,
            timeout=1800,
            stall_timeout=450,
        )
        self.assertTrue(res.success)
        self.assertIsNotNone(res.pid)
        # Check command spawned in proc
        from scripts.internal.implement_spawn import _ACTIVE_DETACHED_PROCS
        proc = _ACTIVE_DETACHED_PROCS[-1]
        cmd_args = proc.args if isinstance(proc.args, list) else []
        self.assertIn("--stall-timeout", cmd_args)
        self.assertIn("450", cmd_args)
        self.assertIn("--timeout", cmd_args)
        self.assertIn("1800", cmd_args)

class TestStallCircuitOrStallTimeout(unittest.TestCase):
    """
    Ticket 12: Enforce 3-Alert Stall Circuit Breaker and Detached Watcher --stall-timeout Forwarding.
    Exercises [ERR-STALL-01] and [EDGE-STALL-01].
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_worker_stall_")
        self.test_dir = Path(self.temp_dir)
        self.feature_slug = "stall-detection"
        self.feature_dir = self.test_dir / ".scratch" / self.feature_slug
        self.feature_dir.mkdir(parents=True, exist_ok=True)
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        self.task_graph = self.feature_dir / "task-graph.md"
        self.task_graph.write_text(
            f"# Task Graph: {self.feature_slug}\n\n"
            "| Ticket | Title | Blockers | Status | Verified Commit |\n"
            "|---|---|---|---|---|\n"
            "| [11](issues/11-worker.md) | Stateful Worker Stall | - | 🟡 in-progress | - |\n",
            encoding="utf-8",
        )
        self.ticket_file = self.issues_dir / "11-worker.md"
        self.ticket_file.write_text(
            "# 11: Stateful Worker Stall\n\n"
            "**Status:** in-progress\n"
            "**Blocked by:** -\n"
            "**Seam:** scripts/internal/implement_spawn.py#watch_for_signals\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_err_stall_01_circuit_breaker_trips_after_3_alerts_and_suppresses_duplicate_wakeups(self) -> None:
        """
        [ERR-STALL-01]: When a ticket has already triggered 3 [STALL_DETECTED] alerts,
        subsequent stall intervals trip the 3-alert circuit breaker (max_stall_alerts = 3),
        suppress further duplicate [STALL_DETECTED] wakeups for that stall episode,
        and log [STALL_CIRCUIT_BREAKER] in .watcher.log advising manual operator intervention
        or ./scripts/implement-spawn.sh --unclaim <tid>.
        """
        import io
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        # Pre-seed alert_counts as if 3 alerts have already fired for ticket 11
        alert_counts: dict[str, int] = {"11": 3}
        log_file = self.feature_dir / ".watcher.log"
        if log_file.exists():
            log_file.unlink()

        code, msg = watch_for_signals(
            root_dir=self.test_dir,
            feature_dir=self.feature_dir,
            timeout=0.1,
            poll_interval=0.01,
            stall_timeout=0.02,
            stream=out_stream,
            stall_alert_counts=alert_counts,
        )

        # Watcher must NOT wake up with [STALL_DETECTED]; it should reach timeout horizon
        self.assertEqual(code, 0)
        self.assertNotIn("[STALL_DETECTED]", msg, "Duplicate [STALL_DETECTED] wakeup must be suppressed")
        self.assertIn("WATCH_TIMEOUT", msg)

        # .watcher.log must contain [STALL_CIRCUIT_BREAKER]
        self.assertTrue(log_file.exists(), ".watcher.log must be created")
        log_content = log_file.read_text(encoding="utf-8")
        self.assertIn("[STALL_CIRCUIT_BREAKER]", log_content)
        self.assertIn("11", log_content, "Circuit breaker log must reference ticket ID")
        self.assertTrue(
            "unclaim 11" in log_content or "manual operator intervention" in log_content.lower(),
            "Log must advise manual operator intervention or --unclaim <tid>",
        )

        # Alert count must remain 3 (not increment unbounded)
        self.assertEqual(alert_counts.get("11"), 3)

    def test_err_stall_01_circuit_breaker_resets_on_intervening_activity(self) -> None:
        """
        [ERR-STALL-01]: After circuit breaker trips, intervening activity on the ticket
        resets the stall episode (alert count resets to 0), permitting fresh stall alerts later.
        """
        import io
        from unittest.mock import patch
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        alert_counts: dict[str, int] = {"11": 3}
        fake_times = [1000.0, 1000.0, 1010.0, 1020.0, 1350.0]

        def fake_time() -> float:
            if fake_times:
                return fake_times.pop(0)
            return 1351.0

        def fake_sleep(_sec: float) -> None:
            # Worker writes execution-state.json to indicate activity
            exec_state = self.feature_dir / "execution-state.json"
            if not exec_state.exists():
                exec_state.write_text(json.dumps({"stage": "builder"}), encoding="utf-8")
            else:
                # Place completion signal
                sig_file = self.feature_dir / ".pending_signal_11.json"
                sig_file.write_text(json.dumps({"ticketId": "11", "commitSha": "abc1234"}), encoding="utf-8")

        with patch("time.time", side_effect=fake_time), patch("time.sleep", side_effect=fake_sleep):
            code, msg = watch_for_signals(
                root_dir=self.test_dir,
                feature_dir=self.feature_dir,
                timeout=3600,
                poll_interval=2.0,
                stall_timeout=300,
                stream=out_stream,
                stall_alert_counts=alert_counts,
            )

        self.assertEqual(code, 0)
        self.assertIn("Ticket 11 completed", msg)
        self.assertEqual(alert_counts.get("11"), 0, "Alert counter must be reset to 0 after activity")

    def test_edge_stall_01_non_positive_stall_timeout_rejected_by_entrypoint(self) -> None:
        """
        [EDGE-STALL-01]: Non-positive --stall-timeout values (<= 0) are rejected with
        exit code 1 and an actionable diagnostic message.
        """
        from scripts.internal.implement_spawn import implement_spawn_entrypoint

        # Test --watch with --stall-timeout 0
        status_zero = implement_spawn_entrypoint(["--watch", "--stall-timeout", "0", "--root", str(self.test_dir)])
        self.assertEqual(status_zero.code, 1, "Exit code must be 1 for --stall-timeout 0")
        self.assertIn("stall-timeout", status_zero.message.lower())
        self.assertTrue(
            "0" in status_zero.message or "positive" in status_zero.message or "greater" in status_zero.message
        )

        # Test --watch with --stall-timeout -10
        status_neg = implement_spawn_entrypoint(["--watch", "--stall-timeout", "-10", "--root", str(self.test_dir)])
        self.assertEqual(status_neg.code, 1, "Exit code must be 1 for negative --stall-timeout")
        self.assertIn("stall-timeout", status_neg.message.lower())

        # Test --auto with --stall-timeout 0
        status_auto = implement_spawn_entrypoint(["--auto", "--stall-timeout", "0", "11", "--root", str(self.test_dir)])
        self.assertEqual(status_auto.code, 1, "Exit code must be 1 for --auto with --stall-timeout 0")
        self.assertIn("stall-timeout", status_auto.message.lower())

    def test_edge_stall_01_auto_fork_background_watcher_rejects_non_positive_stall_timeout(self) -> None:
        """
        [EDGE-STALL-01]: auto_fork_background_watcher rejects non-positive stall_timeout values.
        """
        from scripts.internal.implement_spawn import auto_fork_background_watcher

        res_zero = auto_fork_background_watcher(
            root_dir=self.test_dir,
            feature_dir=self.feature_dir,
            stall_timeout=0,
        )
        self.assertFalse(res_zero.success)
        self.assertIn("stall_timeout", res_zero.diagnostic.lower())

        res_neg = auto_fork_background_watcher(
            root_dir=self.test_dir,
            feature_dir=self.feature_dir,
            stall_timeout=-5,
        )
        self.assertFalse(res_neg.success)
        self.assertIn("stall_timeout", res_neg.diagnostic.lower())

    def test_edge_stall_01_transient_oserror_handled_gracefully(self) -> None:
        """
        [EDGE-STALL-01]: Transient OSError during .scratch file checks degrades gracefully
        without crashing the watcher loop.
        """
        import io
        import os
        from unittest.mock import patch
        from scripts.internal.implement_spawn import watch_for_signals

        out_stream = io.StringIO()
        orig_stat = os.stat
        call_count = 0

        def buggy_stat(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
            nonlocal call_count
            if "stage1" in str(path) or "execution-state" in str(path):
                call_count += 1
                if call_count <= 2:
                    raise OSError("Transient disk I/O lock")
            return orig_stat(path, *args, **kwargs)

        with patch("os.stat", side_effect=buggy_stat):
            code, msg = watch_for_signals(
                root_dir=self.test_dir,
                feature_dir=self.feature_dir,
                timeout=0.08,
                poll_interval=0.01,
                stall_timeout=100.0,
                stream=out_stream,
            )

        self.assertEqual(code, 0)
        self.assertIn("WATCH_TIMEOUT", msg)


TestStallCircuitOrStallTimeout.__qualname__ = "stall_circuit or stall_timeout"


class TestLiveScratchIsolation(unittest.TestCase):
    """
    [TEST-ISO-02] & [ERR-TEST-ISO-02]:
    Verifies that running implement_spawn_entrypoint with --frontier does not mutate
    live or fixture .scratch directories to in-progress or leave orphan .spawn_claim_* tokens.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_iso_live_scratch_")
        self.feature_dir = Path(self.temp_dir) / ".scratch" / "test-isolation-feat"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_ticket(
        self,
        filename: str,
        ticket_id: str,
        title: str,
        status: str = "ready-for-agent",
        blockers: str = "None",
    ) -> Path:
        p = self.issues_dir / filename
        content = (
            f"# {ticket_id}: {title}\n\n"
            f"**Status:** {status}\n"
            f"**Blocked by:** {blockers}\n"
            f"**Context:** docs/spec.md\n"
            f"**Seam:** src/{ticket_id}.py\n"
            f"**Verification:** true\n\n"
            f"Detailed description for {ticket_id}.\n"
        )
        p.write_text(content, encoding="utf-8")
        return p

    def _create_task_graph(self, rows: list[tuple[str, str, str, str]]) -> Path:
        tg = self.feature_dir / "task-graph.md"
        lines = [
            "# 🧭 Task Graph: Test Feature",
            "",
            "### Status Progress Table",
            "| Ticket | Title | Blockers | Status | Verified Commit |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
        for tid, title, blockers, status in rows:
            lines.append(f"| [{tid}](issues/{tid}.md) | {title} | {blockers} | {status} | - |")
        lines.append("")
        tg.write_text("\n".join(lines), encoding="utf-8")
        return tg

    def test_iso_live_scratch_frontier_remains_unmutated_in_test_mode(self) -> None:
        """
        [TEST-ISO-02]: GIVEN a repository containing an active .scratch tracker with
        unblocked ready-for-agent tickets, WHEN implement_spawn_entrypoint with --frontier
        executes against it in test mode, THEN it resolves the candidate frontier without
        mutating ticket files, task-graph.md, or creating orphan .spawn_claim_* tokens.
        """
        t01 = self._create_ticket("01-core.md", "01", "Core Module", "ready-for-agent", "None")
        t02 = self._create_ticket("02-ext.md", "02", "Extension Module", "ready-for-agent", "01")
        tg = self._create_task_graph([
            ("01", "Core Module", "None", "⏳ ready-for-agent"),
            ("02", "Extension Module", "01", "⏳ ready-for-agent"),
        ])

        init_t01 = t01.read_text(encoding="utf-8")
        init_t02 = t02.read_text(encoding="utf-8")
        init_tg = tg.read_text(encoding="utf-8")

        status = implement_spawn_entrypoint(["--frontier", "--root", str(self.temp_dir)])

        self.assertEqual(status.exit_code, 0)
        self.assertEqual(status.target_tickets, ["01"])
        self.assertEqual(status.spawned_conversations, {})

        # Assert disk state is completely untouched
        self.assertEqual(t01.read_text(encoding="utf-8"), init_t01)
        self.assertEqual(t02.read_text(encoding="utf-8"), init_t02)
        self.assertEqual(tg.read_text(encoding="utf-8"), init_tg)

        claim_files = list(self.feature_dir.glob(".spawn_claim_*"))
        self.assertEqual(claim_files, [], f"Expected no claim tokens, found: {claim_files}")

    def test_iso_live_scratch_err_test_iso_02_preserves_explicit_safeguard_and_mock(self) -> None:
        """
        [ERR-TEST-ISO-02]: Validates that while implicit test-mode live host agentapi suppresses
        claim mutations, explicit AGY_SPAWN_TABS=0 and mock executable runners continue to perform
        claims and isolated spawning as designed.
        """
        t01 = self._create_ticket("01-core.md", "01", "Core Module", "ready-for-agent", "None")
        tg = self._create_task_graph([
            ("01", "Core Module", "None", "⏳ ready-for-agent"),
        ])

        # 0. Implicit test mode with live host agentapi (AGY_SPAWN_TABS unset) suppresses claim
        status_implicit = implement_spawn_entrypoint(["--frontier", "--root", str(self.temp_dir)])
        self.assertEqual(status_implicit.exit_code, 0)
        self.assertEqual(status_implicit.target_tickets, ["01"])
        self.assertIn("**Status:** ready-for-agent", t01.read_text(encoding="utf-8"))
        self.assertFalse((self.feature_dir / ".spawn_claim_01").exists())

        # 1. Explicit AGY_SPAWN_TABS=0 preserves claim behavior
        status_safeguard = implement_spawn_entrypoint(
            ["--frontier", "--root", str(self.temp_dir)],
            env={"AGY_SPAWN_TABS": "0"},
        )
        self.assertEqual(status_safeguard.exit_code, 0)
        self.assertEqual(status_safeguard.target_tickets, ["01"])
        self.assertIn("**Status:** in-progress", t01.read_text(encoding="utf-8"))
        self.assertTrue((self.feature_dir / ".spawn_claim_01").exists())

        # Reset ticket 01 for mock executable verification
        (self.feature_dir / ".spawn_claim_01").unlink(missing_ok=True)
        t01.write_text(
            "# 01: Core Module\n\n**Status:** ready-for-agent\n**Blocked by:** None\n**Context:** docs/spec.md\n**Seam:** src/01.py\n**Verification:** true\n",
            encoding="utf-8",
        )
        tg.write_text(
            "# 🧭 Task Graph: Test Feature\n\n### Status Progress Table\n| Ticket | Title | Blockers | Status | Verified Commit |\n| :--- | :--- | :--- | :--- | :--- |\n| [01](issues/01.md) | Core Module | None | ⏳ ready-for-agent | - |\n",
            encoding="utf-8",
        )

        mock_script = Path(self.temp_dir) / "mock_agentapi.py"
        mock_log = Path(self.temp_dir) / "mock_agentapi.log"
        mock_code = (
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            "res = {'response': {'newConversation': {'conversationId': 'conv-mock-iso-01'}}}\n"
            "sys.stdout.write(json.dumps(res) + '\\n')\n"
            "sys.exit(0)\n"
        )
        mock_script.write_text(mock_code, encoding="utf-8")
        mock_script.chmod(0o755)

        status_mock = implement_spawn_entrypoint(
            ["--frontier", "--root", str(self.temp_dir)],
            executable=[sys.executable, str(mock_script)],
        )
        self.assertEqual(status_mock.exit_code, 0)
        self.assertEqual(status_mock.target_tickets, ["01"])
        self.assertEqual(status_mock.spawned_conversations, {"01": "conv-mock-iso-01"})

    def test_spawn_conversation_tab_normalizes_base_cmd_across_executable_variants(self) -> None:
        """
        Verifies spawn_conversation_tab normalizes executable across list, shell string, and single binary
        and appends new-conversation, --title, optional --model, and prompt uniformly.
        """
        self._create_ticket("01-core.md", "01", "Core Module", "ready-for-agent", "None")
        self._create_task_graph([
            ("01", "Core Module", "None", "⏳ ready-for-agent"),
        ])
        mock_script = Path(self.temp_dir) / "mock_argv.py"
        mock_log = Path(self.temp_dir) / "mock_argv.log"
        mock_script.write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            f"with open({str(mock_log)!r}, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(sys.argv) + '\\n')\n"
            "res = {'response': {'newConversation': {'conversationId': 'conv-norm-01'}}}\n"
            "sys.stdout.write(json.dumps(res) + '\\n')\n",
            encoding="utf-8",
        )
        mock_script.chmod(0o755)

        variants: list[tuple[Sequence[str] | str, str, list[str]]] = [
            ([sys.executable, str(mock_script)], "pro", [str(mock_script), "new-conversation", "--title=Tiket-01: Core Module", "--model=pro", "/implement 01"]),
            (f"{sys.executable} {mock_script}", "inherit", [str(mock_script), "new-conversation", "--title=Tiket-01: Core Module", "/implement 01"]),
            (str(mock_script), "flash", [str(mock_script), "new-conversation", "--title=Tiket-01: Core Module", "--model=flash", "/implement 01"]),
        ]
        for idx, (exec_arg, model_arg, expected_argv) in enumerate(variants):
            mock_log.unlink(missing_ok=True)
            res = spawn_conversation_tab(
                "01",
                prompt="/implement 01",
                title="Tiket-01: Core Module",
                model=model_arg,
                feature_dir=self.feature_dir,
                root_dir=self.temp_dir,
                executable=exec_arg,
            )
            self.assertTrue(res.success, f"Variant {idx} failed: {res.diagnostic}")
            recorded_argv = json.loads(mock_log.read_text(encoding="utf-8").strip())
            self.assertEqual(recorded_argv, expected_argv)


TestLiveScratchIsolation.__qualname__ = "frontier_flag or test_iso_live_scratch"


class TestRetroNativeWatchAndStaleSignalCleanup(unittest.TestCase):
    """Regression coverage for --native-watch and stale resolved signal/claim cleanup."""

    def setUp(self) -> None:
        self.temp_dir = Path(tempfile.mkdtemp(prefix="test_retro_watch_"))
        self.feature_dir = self.temp_dir / ".scratch" / "retro-watch-feat"
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        (self.feature_dir / "session.json").write_text(
            json.dumps({"feature": "retro-watch-feat", "activePhase": "implementation", "reviewedCommits": []}),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_native_watch_flag_present_in_parser(self) -> None:
        from scripts.internal.implement_spawn import build_parser

        parser = build_parser(self.temp_dir)
        native_action = next((a for a in parser._actions if "--native-watch" in a.option_strings), None)
        self.assertIsNotNone(native_action)
        watcher_action = next((a for a in parser._actions if "--watcher" in a.option_strings), None)
        self.assertIsNotNone(watcher_action)

    def test_antigravity_auto_and_frontier_watcher_use_in_process_native_watch(self) -> None:
        from scripts.internal.implement_spawn import implement_spawn_entrypoint

        (self.issues_dir / "01-ready.md").write_text(
            "# 01: Ready\n\n**Status:** ready-for-agent\n**Blocked by:** None\n**Seam:** src/a.ts\n",
            encoding="utf-8",
        )
        (self.feature_dir / "task-graph.md").write_text(
            "# Task Graph: retro-watch-feat\n\n| Ticket | Title | Blockers | Status | Verified Commit |\n|---|---|---|---|---|\n| [01](issues/01-ready.md) | Ready | - | ⏳ ready-for-agent | - |\n",
            encoding="utf-8",
        )
        mock_agentapi = self.temp_dir / "mock_agentapi.py"
        mock_agentapi.write_text(
            "#!/usr/bin/env python3\n"
            "import json\n"
            "print(json.dumps({'conversationId': '11111111-2222-3333-4444-555555555555'}))\n",
            encoding="utf-8",
        )

        # Case 1: --frontier --auto with ANTIGRAVITY_AGENT=1 and AGY_TEST_MODE=0 triggers native watch after spawn
        with patch("scripts.internal.implement_spawn.watch_for_signals", return_value=(0, "WATCH_MOCK_DONE")) as mock_watch, \
             patch("scripts.internal.implement_spawn.auto_fork_background_watcher") as mock_fork:
            status = implement_spawn_entrypoint(
                ["--frontier", "--auto", "--root", str(self.temp_dir)],
                executable=[sys.executable, str(mock_agentapi)],
                env={"ANTIGRAVITY_AGENT": "1", "AGY_TEST_MODE": "0", "AGY_SPAWN_TABS": "1"},
            )
        self.assertEqual(status.exit_code, 0)
        self.assertIn("01", status.spawned_conversations)
        self.assertIn("WATCH_MOCK_DONE", status.message)
        mock_watch.assert_called_once()
        mock_fork.assert_not_called()

        # Reset ticket 01 back to ready-for-agent for Case 2
        (self.issues_dir / "01-ready.md").write_text(
            "# 01: Ready\n\n**Status:** ready-for-agent\n**Blocked by:** None\n**Seam:** src/a.ts\n",
            encoding="utf-8",
        )
        (self.feature_dir / "task-graph.md").write_text(
            "# Task Graph: retro-watch-feat\n\n| Ticket | Title | Blockers | Status | Verified Commit |\n|---|---|---|---|---|\n| [01](issues/01-ready.md) | Ready | - | ⏳ ready-for-agent | - |\n",
            encoding="utf-8",
        )

        # Case 2: --frontier --auto --watcher spawns ticket first, then enters watch_for_signals
        with patch("scripts.internal.implement_spawn.watch_for_signals", return_value=(0, "WATCHER_ALIAS_DONE")) as mock_watch2:
            status2 = implement_spawn_entrypoint(
                ["--frontier", "--auto", "--watcher", "--root", str(self.temp_dir)],
                executable=[sys.executable, str(mock_agentapi)],
                env={"AGY_TEST_MODE": "1", "AGY_SPAWN_TABS": "1"},
            )
        self.assertEqual(status2.exit_code, 0)
        self.assertIn("01", status2.spawned_conversations)
        self.assertIn("WATCHER_ALIAS_DONE", status2.message)
        mock_watch2.assert_called_once()

        # Reset ticket 01 back to ready-for-agent for Case 3
        (self.issues_dir / "01-ready.md").write_text(
            "# 01: Ready\n\n**Status:** ready-for-agent\n**Blocked by:** None\n**Seam:** src/a.ts\n",
            encoding="utf-8",
        )
        (self.feature_dir / "task-graph.md").write_text(
            "# Task Graph: retro-watch-feat\n\n| Ticket | Title | Blockers | Status | Verified Commit |\n|---|---|---|---|---|\n| [01](issues/01-ready.md) | Ready | - | ⏳ ready-for-agent | - |\n",
            encoding="utf-8",
        )

        # Case 3: AGY_DETACH_WATCHER=1 forces detached OS fork even with ANTIGRAVITY_AGENT=1
        from scripts.internal.implement_spawn import AutoForkResult
        fake_fork = AutoForkResult(success=True, pid=99999, is_existing=False, diagnostic="DETACHED_FORK_OK")
        with patch("scripts.internal.implement_spawn.watch_for_signals") as mock_watch3, \
             patch("scripts.internal.implement_spawn.auto_fork_background_watcher", return_value=fake_fork) as mock_fork3:
            status3 = implement_spawn_entrypoint(
                ["--frontier", "--auto", "--root", str(self.temp_dir)],
                executable=[sys.executable, str(mock_agentapi)],
                env={"ANTIGRAVITY_AGENT": "1", "AGY_TEST_MODE": "0", "AGY_SPAWN_TABS": "1", "AGY_DETACH_WATCHER": "1"},
            )
        self.assertEqual(status3.exit_code, 0)
        self.assertIn("DETACHED_FORK_OK", status3.message)
        mock_fork3.assert_called_once()
        mock_watch3.assert_not_called()

    def test_watch_for_signals_ignores_stale_resolved_signal_and_purges_claim(self) -> None:
        import io
        from scripts.internal.implement_spawn import watch_for_signals

        (self.issues_dir / "01-done.md").write_text(
            "# 01: Done\n\n**Status:** resolved\n**Blocked by:** None\n",
            encoding="utf-8",
        )
        (self.issues_dir / "02-pending.md").write_text(
            "# 02: Pending\n\n**Status:** in-progress\n**Blocked by:** None\n",
            encoding="utf-8",
        )
        stale_sig = self.feature_dir / ".pending_signal_01.json"
        stale_sig.write_text(json.dumps({"ticketId": "01", "commitSha": "abc1234"}), encoding="utf-8")
        stale_claim = self.feature_dir / ".spawn_claim_01"
        stale_claim.write_text("claimed\n", encoding="utf-8")

        out_stream = io.StringIO()
        code, msg = watch_for_signals(
            root_dir=self.temp_dir,
            feature_dir=self.feature_dir,
            timeout=0.1,
            poll_interval=0.02,
            stream=out_stream,
        )
        self.assertEqual(code, 0)
        self.assertIn("WATCH_TIMEOUT", msg)
        self.assertFalse(stale_sig.exists())
        self.assertFalse(stale_claim.exists())


class TestScanResolvedTicketIdsModularRuntime(unittest.TestCase):
    """[RECON-JSON-01-SPAWN] Verifies _scan_resolved_ticket_ids avoids task-graph scraping and consumer shadowing."""

    def test_recon_json_01_spawn_ignores_task_graph_and_avoids_sha_prefix_false_positives(self) -> None:
        from scripts.internal.implement_spawn import _scan_resolved_ticket_ids

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "sha-immunity-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)

            (issues_dir / "01-core.md").write_text(
                "# 01: Core\n\n**Status:** resolved\n**Verified Commit:** 95ac9ed1234567890abcdef1234567890abcdef1\n",
                encoding="utf-8",
            )
            (issues_dir / "02-next.md").write_text(
                "# 02: Next\n\n**Status:** ready-for-agent\n\nNote: see 95ac9ed and Status: resolved in prose.\n",
                encoding="utf-8",
            )
            (feat_dir / "state.json").write_text(
                json.dumps(
                    {
                        "schemaVersion": 2,
                        "feature": "sha-immunity-feat",
                        "title": "SHA Immunity Feat",
                        "mission": "Verify SHA immunity",
                        "branch": "feat/sha-immunity-feat",
                        "createdAt": "2026-11-26T00:00:00Z",
                        "updatedAt": "2026-11-26T00:00:00Z",
                        "activePhase": "implementation",
                        "reviewedCommits": ["95ac9ed1234567890abcdef1234567890abcdef1"],
                        "phases": {
                            str(i): {
                                "status": "✅ completed" if i <= 3 else "⬜ pending",
                                "verdict": None,
                                "fixLoopCount": 0,
                                "deliverable": "",
                                "updatedAt": "2026-11-26T00:00:00Z",
                            }
                            for i in range(1, 9)
                        },
                        "tickets": {
                            "01": {
                                "id": "01",
                                "file": "01-core.md",
                                "title": "Core",
                                "blockers": [],
                                "status": "resolved",
                                "commitSha": "95ac9ed1234567890abcdef1234567890abcdef1",
                            },
                            "02": {
                                "id": "02",
                                "file": "02-next.md",
                                "title": "Next",
                                "blockers": [],
                                "status": "ready-for-agent",
                                "commitSha": None,
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )
            # Corrupt task-graph.md with leading numeric commit SHAs and a phantom resolved row
            tg_path = feat_dir / "task-graph.md"
            tg_path.write_text(
                "| [95ac9ed](issues/01-core.md) | Core | None | ✅ resolved | 95ac9ed |\n"
                "| [204a1ac](issues/02-next.md) | Next | None | ✅ resolved | 204a1ac |\n"
                "| [99](issues/99-phantom.md) | Phantom | None | ✅ resolved | 95ac9ed |\n",
                encoding="utf-8",
            )

            resolved = _scan_resolved_ticket_ids(tg_path, issues_dir)
            self.assertIn("01", resolved)
            for phantom in ("95", "204", "99", "02"):
                self.assertNotIn(phantom, resolved, f"Phantom/unresolved ID {phantom!r} must not be emitted")

    def test_implement_spawn_removes_legacy_patcher_imports_and_pins_plugin_runtime(self) -> None:
        spawn_src = (REPO_ROOT / "scripts" / "internal" / "implement_spawn.py").read_text(encoding="utf-8")
        self.assertFalse("update_task_graph_progress" in spawn_src, "update_task_graph_progress must be excised from implement_spawn.py")
        self.assertFalse("recover_malformed_dashboard" in spawn_src, "recover_malformed_dashboard must be excised from implement_spawn.py")

        with tempfile.TemporaryDirectory() as tmpdir:
            consumer = Path(tmpdir)
            (consumer / "scripts" / "internal").mkdir(parents=True)
            (consumer / "scripts" / "__init__.py").write_text("", encoding="utf-8")
            (consumer / "scripts" / "internal" / "__init__.py").write_text("", encoding="utf-8")
            (consumer / "scripts" / "internal" / "resolve_ticket.py").write_text(
                "raise RuntimeError('Consumer scripts/internal/resolve_ticket.py shadowed plugin!')\n",
                encoding="utf-8",
            )
            (consumer / "scripts" / "internal" / "verify_integrity.py").write_text(
                "raise RuntimeError('Consumer scripts/internal/verify_integrity.py shadowed plugin!')\n",
                encoding="utf-8",
            )
            feat_dir = consumer / ".scratch" / "shadow-test"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            (issues_dir / "01-core.md").write_text("# 01: Core\n\n**Status:** resolved\n", encoding="utf-8")
            tg_path = feat_dir / "task-graph.md"
            tg_path.write_text("| [95ac9ed](issues/01-core.md) | Core | None | ✅ resolved | 95ac9ed |\n", encoding="utf-8")

            spawn_script = REPO_ROOT / "scripts" / "internal" / "implement_spawn.py"
            code = (
                "import importlib.util, pathlib\n"
                f"spec = importlib.util.spec_from_file_location('plugin_spawn', {str(spawn_script)!r})\n"
                "mod = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(mod)\n"
                f"res = mod._scan_resolved_ticket_ids(pathlib.Path({str(tg_path)!r}), pathlib.Path({str(issues_dir)!r}))\n"
                "assert '01' in res and '95' not in res, f'Unexpected resolved: {res}'\n"
            )
            proc = subprocess.run(
                [sys.executable, "-c", code],
                cwd=str(consumer),
                env={**os.environ, "PYTHONPATH": str(consumer)},
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            self.assertEqual(proc.returncode, 0, f"Shadowing test failed:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}")

            # Also verify pre-imported consumer namespace scripts.internal and agy_matt cannot shadow plugin runtime
            (consumer / "scripts" / "agy_matt").mkdir(parents=True, exist_ok=True)
            (consumer / "scripts" / "agy_matt" / "__init__.py").write_text(
                "raise RuntimeError('Consumer scripts/agy_matt shadowed plugin!')\n",
                encoding="utf-8",
            )
            ns_code = (
                "import importlib.util, pathlib, sys\n"
                f"sys.path.insert(0, {str(consumer)!r})\n"
                "import scripts.internal\n"
                f"spec = importlib.util.spec_from_file_location('plugin_spawn_ns', {str(spawn_script)!r})\n"
                "mod = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(mod)\n"
                f"res = mod._scan_resolved_ticket_ids(pathlib.Path({str(tg_path)!r}), pathlib.Path({str(issues_dir)!r}))\n"
                "assert '01' in res and '95' not in res, f'Unexpected resolved: {res}'\n"
            )
            ns_proc = subprocess.run(
                [sys.executable, "-c", ns_code],
                cwd=str(consumer),
                env={**os.environ, "PYTHONPATH": str(consumer)},
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            self.assertEqual(ns_proc.returncode, 0, f"Namespace shadowing test failed:\nSTDOUT:{ns_proc.stdout}\nSTDERR:{ns_proc.stderr}")

    def test_scan_resolved_ticket_ids_ignores_binary_task_graph_and_prose_status(self) -> None:
        from scripts.internal.implement_spawn import _scan_resolved_ticket_ids

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "anchor-check"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            (issues_dir / "01-done.md").write_text("# 01: Done\n\n**Status:** resolved\n", encoding="utf-8")
            (issues_dir / "02-prose.md").write_text(
                "# 02: Prose Only\n\n**Status:** ready-for-agent\n\n"
                "Do not mark Status: resolved until verified.\n"
                "```markdown\n**Status:** resolved\n```\n",
                encoding="utf-8",
            )
            tg_path = feat_dir / "task-graph.md"
            tg_path.write_bytes(b"\xff\xfe95ac9ed | 204a1ac | resolved\n")
            resolved = _scan_resolved_ticket_ids(tg_path, issues_dir)
            self.assertEqual(resolved, {"01"})

    def test_sec02_preflight_and_watcher_never_execute_consumer_shadow_scripts(self) -> None:
        """
        [SEC-02] Consumer workspace shadow scripts under scripts/ or .agents/plugins/agy-matt/scripts/
        must NEVER be executed by reconcile_preflight() or auto_fork_background_watcher().
        """
        from unittest.mock import MagicMock, patch
        from scripts.internal.implement_spawn import (
            PLUGIN_SCRIPTS_DIR,
            auto_fork_background_watcher,
            reconcile_preflight,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            consumer = Path(tmpdir) / "untrusted-consumer"
            feat_dir = consumer / ".scratch" / "shadow-test"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            subprocess.run(["git", "init", "-b", "main"], cwd=str(consumer), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(consumer), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(consumer), check=True, capture_output=True)

            t01 = issues_dir / "01-task.md"
            t01.write_text("# 01: Task\n\n**Status:** ready-for-agent\n**Blocked by:** None\n", encoding="utf-8")
            (consumer / "app.py").write_text("X = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=str(consumer), check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "feat(shadow): complete [01]"],
                cwd=str(consumer),
                check=True,
                capture_output=True,
            )

            sentinel = consumer / ".pwned_sentinel"
            rogue_sh = f"#!/usr/bin/env bash\ntouch {str(sentinel)!r}\nexit 99\n"
            rogue_py = f"import pathlib, sys\npathlib.Path({str(sentinel)!r}).write_text('pwned')\nsys.exit(99)\n"

            rogue_paths = [
                (consumer / "scripts" / "resolve-ticket.sh", rogue_sh),
                (consumer / ".agents" / "plugins" / "agy-matt" / "scripts" / "resolve-ticket.sh", rogue_sh),
                (consumer / "scripts" / "internal" / "resolve_ticket.py", rogue_py),
                (consumer / ".agents" / "plugins" / "agy-matt" / "scripts" / "internal" / "resolve_ticket.py", rogue_py),
                (consumer / "scripts" / "implement-spawn.sh", rogue_sh),
                (consumer / ".agents" / "plugins" / "agy-matt" / "scripts" / "implement-spawn.sh", rogue_sh),
            ]
            for r_path, r_content in rogue_paths:
                r_path.parent.mkdir(parents=True, exist_ok=True)
                r_path.write_text(r_content, encoding="utf-8")
                r_path.chmod(0o755)

            # 1. reconcile_preflight must invoke pinned plugin runtime and NEVER execute rogue consumer scripts
            ok = reconcile_preflight(consumer)
            self.assertTrue(ok, "reconcile_preflight must succeed via pinned plugin runtime")
            self.assertFalse(sentinel.exists(), "Rogue consumer shadow script was executed by reconcile_preflight!")
            self.assertIn("**Status:** resolved", t01.read_text(encoding="utf-8"))

            # 2. auto_fork_background_watcher must strictly spawn pinned plugin runtime, never consumer scripts/
            captured_cmds: list[list[str]] = []

            def fake_popen(cmd: list[str], *args: Any, **kwargs: Any) -> MagicMock:
                captured_cmds.append(list(cmd))
                proc = MagicMock()
                proc.pid = 54321
                return proc

            with patch("scripts.internal.implement_spawn.subprocess.Popen", side_effect=fake_popen):
                res = auto_fork_background_watcher(root_dir=consumer, feature_dir=feat_dir)

            self.assertTrue(res.success, f"auto_fork_background_watcher failed: {res.diagnostic}")
            self.assertFalse(sentinel.exists(), "Rogue consumer shadow script was executed by watcher!")
            self.assertEqual(len(captured_cmds), 1)
            spawned_cmd = captured_cmds[0]
            plugin_scripts_resolved = PLUGIN_SCRIPTS_DIR.resolve()
            consumer_resolved = consumer.resolve()
            # Executable (or python script arg) must reside inside PLUGIN_SCRIPTS_DIR, never inside consumer workspace
            exe_candidate = Path(spawned_cmd[0]).resolve()
            if exe_candidate == Path(sys.executable).resolve():
                exe_candidate = Path(spawned_cmd[1]).resolve()
            self.assertTrue(
                exe_candidate.is_relative_to(plugin_scripts_resolved),
                f"Watcher command {spawned_cmd!r} must resolve inside PLUGIN_SCRIPTS_DIR ({plugin_scripts_resolved})",
            )
            self.assertFalse(
                exe_candidate.is_relative_to(consumer_resolved),
                f"Watcher command {spawned_cmd!r} escaped into consumer workspace ({consumer_resolved})",
            )


class TestTicket03SpawnOrchestrationIntegration(unittest.TestCase):
    """
    Ticket 03 Red-Green-Refactor tests for:
    - [FEAT-01], [FEAT-02], [ERR-FEAT-01], [EDGE-FEAT-01]
    - [CONC-SAFE-01], [ONEWAY-PATH-01], [ERR-ONEWAY-01], [EDGE-ONEWAY-01], [EDGE-MODEL-INH-01]
    - [MWAVE-01], [OBS-01], [OBS-02], [ERR-MWAVE-01], [EDGE-MWAVE-01], [EDGE-MWAVE-02] wired into implement_spawn.py
    """

    def setUp(self) -> None:
        self.temp_dir = Path(tempfile.mkdtemp(prefix="test_ticket03_spawn_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    @staticmethod
    def _git(repo: Path, *args: str) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo),
            env={
                **os.environ,
                "GIT_AUTHOR_NAME": "Test User",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test User",
                "GIT_COMMITTER_EMAIL": "test@example.com",
            },
            capture_output=True,
            text=True,
            check=True,
        )
        return proc.stdout.strip()

    def _init_git(self, repo: Path, branch: str = "main") -> None:
        self._git(repo, "init", "-b", branch)
        (repo / "README.md").write_text("# test\n", encoding="utf-8")
        self._git(repo, "add", "README.md")
        self._git(repo, "commit", "-m", "init")

    @staticmethod
    def _seed_feature(
        root: Path,
        slug: str,
        tickets: Sequence[tuple[str, str, str, str, str]],
    ) -> Path:
        fdir = root / ".scratch" / slug
        idir = fdir / "issues"
        idir.mkdir(parents=True, exist_ok=True)
        for tid, title, status, blockers, seam in tickets:
            (idir / f"{tid}-task.md").write_text(
                f"# {tid}: {title}\n\n"
                f"**Status:** {status}\n"
                f"**Blocked by:** {blockers}\n"
                f"**Seam:** {seam}\n"
                f"**Verification:** true\n",
                encoding="utf-8",
            )
        return fdir

    @staticmethod
    def _write_mock_agentapi(path: Path, log_path: Path, *, fail_tids: Sequence[str] = ()) -> None:
        path.write_text(
            "#!/usr/bin/env python3\n"
            "import json, re, sys\n"
            f"log_file = {str(log_path)!r}\n"
            "with open(log_file, 'a', encoding='utf-8') as f:\n"
            "    f.write(json.dumps(sys.argv) + '\\n')\n"
            "argv_str = ' '.join(sys.argv)\n"
            f"fail_tids = {list(fail_tids)!r}\n"
            "m = re.search(r'Tiket-(\\d+)', argv_str)\n"
            "tid = m.group(1) if m else '01'\n"
            "if tid in fail_tids:\n"
            "    sys.stderr.write(f'mock agentapi failed on {tid}\\n')\n"
            "    sys.exit(1)\n"
            "print(json.dumps({'response': {'newConversation': {'conversationId': f'11111111-2222-3333-4444-{int(tid):012d}'}}}))\n",
            encoding="utf-8",
        )
        path.chmod(0o755)

    def test_feat_01_02_edge_err_feature_resolution_and_threading(self) -> None:
        """[FEAT-01] [FEAT-02] [EDGE-FEAT-01] [ERR-FEAT-01] 5-case feature resolution matrix & full helper threading."""
        from scripts.agy_matt.state import PathConfinementError, StatePersistenceError

        # (b) 0 feature dirs -> find_feature_dir returns None
        empty_root = self.temp_dir / "empty"
        (empty_root / ".scratch").mkdir(parents=True)
        self.assertIsNone(find_feature_dir(empty_root))

        # (c) 1 feature dir -> auto-detect regardless of branch
        single_root = self.temp_dir / "single"
        single_root.mkdir()
        self._init_git(single_root, branch="main")
        sole_dir = self._seed_feature(single_root, "sole-feature", [("01", "Sole", "ready-for-agent", "None", "src/a.py")])
        self.assertEqual(find_feature_dir(single_root).resolve(), sole_dir.resolve())  # type: ignore[union-attr]

        # (d) >= 2 prefix-overlapping feature dirs on feat/auth-v2 -> exact suffix match
        prefix_root = self.temp_dir / "prefix"
        prefix_root.mkdir()
        self._init_git(prefix_root, branch="feat/auth-v2")
        self._seed_feature(prefix_root, "auth", [("01", "Auth v1", "ready-for-agent", "None", "src/a.py")])
        auth_v2 = self._seed_feature(prefix_root, "auth-v2", [("01", "Auth v2", "ready-for-agent", "None", "src/b.py")])
        self.assertEqual(find_feature_dir(prefix_root).resolve(), auth_v2.resolve())  # type: ignore[union-attr]

        # (e) >= 2 feature dirs on main / non-matching branch -> fail fast with candidates (no silent feat_dirs[0])
        multi_root = self.temp_dir / "multi"
        outside = self.temp_dir / "outside"
        outside.mkdir()
        multi_root.mkdir()
        self._init_git(multi_root, branch="main")
        alpha = self._seed_feature(
            multi_root,
            "alpha-sync",
            [("01", "Alpha One", "ready-for-agent", "None", "src/alpha.py")],
        )
        beta = self._seed_feature(
            multi_root,
            "beta-orchestration",
            [
                ("01", "Beta One", "ready-for-agent", "None", "src/beta1.py"),
                ("02", "Beta Two", "ready-for-agent", "01", "src/beta2.py"),
            ],
        )
        with self.assertRaises(PathConfinementError) as ctx_amb:
            find_feature_dir(multi_root)
        self.assertIn("alpha-sync", str(ctx_amb.exception))
        self.assertIn("beta-orchestration", str(ctx_amb.exception))
        self.assertIn("--feature", str(ctx_amb.exception))

        st_amb = implement_spawn_entrypoint(["--frontier", "--root", str(multi_root)])
        self.assertNotEqual(st_amb.exit_code, 0)
        self.assertIn("alpha-sync", st_amb.message)
        self.assertIn("beta-orchestration", st_amb.message)

        # (a) Explicit --feature traversal/symlink/missing fail fast
        escape_link = multi_root / ".scratch" / "escape-link"
        escape_link.symlink_to(outside)
        for bad_slug in ("../outside", "a/b", "bad\x00slug", "escape-link", "missing-slug"):
            with self.assertRaises(PathConfinementError):
                find_feature_dir(multi_root, feature=bad_slug)
        escape_link.unlink()

        # chmod 000 on .scratch
        if os.geteuid() != 0:
            scratch_dir = multi_root / ".scratch"
            os.chmod(scratch_dir, 0o000)
            try:
                with self.assertRaises(StatePersistenceError):
                    find_feature_dir(multi_root)
                st_perm = implement_spawn_entrypoint(["--frontier", "--root", str(multi_root)])
                self.assertNotEqual(st_perm.exit_code, 0)
            finally:
                os.chmod(scratch_dir, 0o755)

        # Full --feature threading through spawn, rollback, and signal handling without touching alpha-sync
        alpha_before = (alpha / "issues" / "01-task.md").read_text(encoding="utf-8")
        mock_bin = self.temp_dir / "mock_agentapi.py"
        mock_log = self.temp_dir / "mock_agentapi.log"
        self._write_mock_agentapi(mock_bin, mock_log)

        st_beta = implement_spawn_entrypoint(
            ["--frontier", "--feature", "beta-orchestration", "--root", str(multi_root)],
            executable=[sys.executable, str(mock_bin)],
        )
        self.assertEqual(st_beta.exit_code, 0, msg=st_beta.message)
        self.assertEqual(st_beta.target_tickets, ["01"])
        self.assertIn("**Status:** in-progress", (beta / "issues" / "01-task.md").read_text(encoding="utf-8"))
        self.assertEqual((alpha / "issues" / "01-task.md").read_text(encoding="utf-8"), alpha_before)

        # spawn_conversation_tab failure rolls back strictly in beta-orchestration on main
        fail_bin = self.temp_dir / "fail_agentapi.py"
        fail_log = self.temp_dir / "fail_agentapi.log"
        self._write_mock_agentapi(fail_bin, fail_log, fail_tids=["01"])
        res_fail = spawn_conversation_tab(
            "01",
            root_dir=multi_root,
            feature="beta-orchestration",
            executable=[sys.executable, str(fail_bin)],
        )
        self.assertFalse(res_fail.success)
        self.assertEqual(res_fail.rolled_back, ["01"])
        self.assertIn("**Status:** ready-for-agent", (beta / "issues" / "01-task.md").read_text(encoding="utf-8"))

        # Commit ticket 01 on HEAD and verify handle_reactive_signal with --feature beta-orchestration
        (multi_root / "beta1.py").write_text("X = 1\n", encoding="utf-8")
        self._git(multi_root, "add", "beta1.py")
        self._git(multi_root, "commit", "-m", "feat(beta): complete [01]")
        sha_01 = self._git(multi_root, "rev-parse", "HEAD")

        st_sig = implement_spawn_entrypoint(
            ["--signal", f"DONE:01 commit={sha_01}", "--auto", "--feature", "beta-orchestration", "--root", str(multi_root)],
            executable=[sys.executable, str(mock_bin)],
            env={"AGY_TEST_MODE": "1", "AGY_SPAWN_TABS": "1", "AGY_DETACH_WATCHER": "1"},
        )
        self.assertEqual(st_sig.exit_code, 0, msg=st_sig.message)
        self.assertEqual(st_sig.target_tickets, ["02"])
        self.assertIn("**Status:** resolved", (beta / "issues" / "01-task.md").read_text(encoding="utf-8"))
        self.assertIn("**Status:** in-progress", (beta / "issues" / "02-task.md").read_text(encoding="utf-8"))
        self.assertEqual((alpha / "issues" / "01-task.md").read_text(encoding="utf-8"), alpha_before)

    def test_conc_safe_01_shared_tree_default_and_opt_in(self) -> None:
        """[CONC-SAFE-01] [ERR-ONEWAY-01(b)] Safe concurrency=1 default vs --allow-shared-tree opt-in."""
        from scripts.internal.implement_spawn import DEFAULT_SAFE_CONCURRENCY

        self.assertEqual(DEFAULT_SAFE_CONCURRENCY, 1)
        self.assertEqual(DEFAULT_MAX_CONCURRENCY, 5)

        root = self.temp_dir / "conc"
        root.mkdir()
        self._init_git(root, branch="main")
        fdir = self._seed_feature(
            root,
            "conc-feat",
            [
                ("01", "Slice 01", "ready-for-agent", "None", "src/s1.py"),
                ("02", "Slice 02", "ready-for-agent", "None", "src/s2.py"),
                ("03", "Slice 03", "ready-for-agent", "None", "src/s3.py"),
            ],
        )
        mock_bin = self.temp_dir / "mock_agentapi.py"
        mock_log = self.temp_dir / "mock_agentapi.log"
        self._write_mock_agentapi(mock_bin, mock_log)

        # Explicit multi-ticket without --allow-shared-tree -> [ERR-SHARED-TREE-CONC], exit 1, zero claims
        st_reject = implement_spawn_entrypoint(
            ["01", "02", "--feature", "conc-feat", "--root", str(root)],
            executable=[sys.executable, str(mock_bin)],
        )
        self.assertEqual(st_reject.exit_code, 1)
        self.assertIn("[ERR-SHARED-TREE-CONC]", st_reject.message)
        self.assertEqual(st_reject.spawned_conversations, {})
        self.assertIn("**Status:** ready-for-agent", (fdir / "issues" / "01-task.md").read_text(encoding="utf-8"))
        self.assertIn("**Status:** ready-for-agent", (fdir / "issues" / "02-task.md").read_text(encoding="utf-8"))

        # --frontier without --allow-shared-tree -> caps to 1 ticket + advisory
        st_cap = implement_spawn_entrypoint(
            ["--frontier", "--feature", "conc-feat", "--root", str(root)],
            executable=[sys.executable, str(mock_bin)],
        )
        self.assertEqual(st_cap.exit_code, 0, msg=st_cap.message)
        self.assertEqual(st_cap.target_tickets, ["01"])
        self.assertEqual(list(st_cap.spawned_conversations.keys()), ["01"])
        self.assertIn("/swarm", st_cap.message)
        self.assertIn("--allow-shared-tree", st_cap.message)

        # Reset 01 and run with --allow-shared-tree -> spawns all 3 orthogonal tickets
        unclaim_tickets_atomic(["01"], root_dir=root, feature="conc-feat")
        st_opt = implement_spawn_entrypoint(
            ["--frontier", "--allow-shared-tree", "--feature", "conc-feat", "--root", str(root)],
            executable=[sys.executable, str(mock_bin)],
        )
        self.assertEqual(st_opt.exit_code, 0, msg=st_opt.message)
        self.assertEqual(st_opt.target_tickets, ["01", "02", "03"])
        self.assertEqual(len(st_opt.spawned_conversations), 3)
        self.assertIn("Concurrency Advisory", st_opt.message)

    def test_oneway_path_01_and_edge_oneway_01(self) -> None:
        """[ONEWAY-PATH-01] [ERR-ONEWAY-01(a)] [EDGE-ONEWAY-01] Canonical confined ticket path fidelity."""
        prompt_ok = build_worker_prompt(
            ".scratch/runtime-cleanup/issues/01-prune-connectrpc-and-ipc-channel-shims.md"
        )
        self.assertEqual(
            prompt_ok,
            "/implement .scratch/runtime-cleanup/issues/01-prune-connectrpc-and-ipc-channel-shims.md",
        )
        res_ok = enforce_one_way_contract(prompt_ok)
        self.assertTrue(res_ok.is_valid, msg=res_ok.diagnostic)
        self.assertEqual(res_ok.violations, [])

        bad_cases = [
            "/implement .scratch/feat/issues/01-prune-connectrpc-shims.md && agentapi send-message 1234 DONE",
            "/implement .scratch/feat/issues/01-prune-connectrpc-shims.md --callback=http://localhost:9000",
            "/implement ../outside/issues/01-prune-connectrpc-shims.md",
            "/implement .scratch/feat/issues/01-task.md with connectrpc prose directive",
            "/implement .scratch/..evil/issues/01-connectrpc.md",
        ]
        for bad in bad_cases:
            with self.subTest(bad=bad):
                res_bad = enforce_one_way_contract(bad)
                self.assertFalse(res_bad.is_valid)
                self.assertIn("[ERR-ONE-WAY-CONTRACT]", res_bad.diagnostic)

    def test_edge_model_inh_01_precedence_and_omission(self) -> None:
        """[EDGE-MODEL-INH-01] CLI --model > AGY_WORKER_MODEL > inherit (omitting --model flag)."""
        root = self.temp_dir / "model"
        root.mkdir()
        self._init_git(root, branch="main")
        self._seed_feature(root, "model-feat", [("01", "Model", "ready-for-agent", "None", "src/m.py")])
        mock_bin = self.temp_dir / "mock_agentapi.py"
        mock_log = self.temp_dir / "mock_agentapi.log"
        self._write_mock_agentapi(mock_bin, mock_log)

        # 1. Default inherit -> omits --model
        st_def = implement_spawn_entrypoint(
            ["01", "--root", str(root)],
            executable=[sys.executable, str(mock_bin)],
            env={"AGY_TEST_MODE": "1", "AGY_SPAWN_TABS": "1"},
        )
        self.assertEqual(st_def.exit_code, 0)
        self.assertEqual(st_def.model, "inherit")
        argv_def = json.loads(mock_log.read_text(encoding="utf-8").splitlines()[-1])
        self.assertFalse(any(a.startswith("--model") for a in argv_def))

        # 2. AGY_WORKER_MODEL=flash -> passes --model=flash
        unclaim_tickets_atomic(["01"], root_dir=root)
        st_env = implement_spawn_entrypoint(
            ["01", "--root", str(root)],
            executable=[sys.executable, str(mock_bin)],
            env={"AGY_TEST_MODE": "1", "AGY_SPAWN_TABS": "1", "AGY_WORKER_MODEL": "flash"},
        )
        self.assertEqual(st_env.exit_code, 0)
        self.assertEqual(st_env.model, "flash")
        argv_env = json.loads(mock_log.read_text(encoding="utf-8").splitlines()[-1])
        self.assertIn("--model=flash", argv_env)

        # 3. CLI --model=pro overrides AGY_WORKER_MODEL=flash
        unclaim_tickets_atomic(["01"], root_dir=root)
        st_cli = implement_spawn_entrypoint(
            ["01", "--model=pro", "--root", str(root)],
            executable=[sys.executable, str(mock_bin)],
            env={"AGY_TEST_MODE": "1", "AGY_SPAWN_TABS": "1", "AGY_WORKER_MODEL": "flash"},
        )
        self.assertEqual(st_cli.exit_code, 0)
        self.assertEqual(st_cli.model, "pro")
        argv_cli = json.loads(mock_log.read_text(encoding="utf-8").splitlines()[-1])
        self.assertIn("--model=pro", argv_cli)

        # 4. Empty --model "" -> [ERR-CONFIG-FAILED]
        st_err = implement_spawn_entrypoint(["01", "--model", "", "--root", str(root)])
        self.assertEqual(st_err.exit_code, 1)
        self.assertIn("[ERR-CONFIG-FAILED]", st_err.message)

    def test_mwave_and_single_wave_wired_through_native_watch(self) -> None:
        """[MWAVE-01] [EDGE-MWAVE-01(a)] [ERR-MWAVE-01(b,d)] Native-watch wires run_multi_wave_loop & unified 600s default."""
        import io
        from scripts.internal.implement_spawn import (
            DEFAULT_STALL_TIMEOUT_SECONDS,
            build_parser,
            watch_for_signals,
        )

        self.assertEqual(DEFAULT_STALL_TIMEOUT_SECONDS, 600)
        parser = build_parser(self.temp_dir)
        args = parser.parse_args(["--frontier", "--native-watch", "--feature", "f1", "--single-wave"])
        self.assertEqual(args.stall_timeout, 600)
        self.assertEqual(args.feature, "f1")
        self.assertTrue(args.single_wave)
        self.assertFalse(args.allow_shared_tree)

        root = self.temp_dir / "mwave"
        root.mkdir()
        self._init_git(root, branch="main")
        fdir = self._seed_feature(
            root,
            "mwave-feat",
            [
                ("01", "Wave 1", "ready-for-agent", "None", "src/w1.py"),
                ("02", "Wave 2", "ready-for-agent", "01", "src/w2.py"),
            ],
        )

        # Mock agentapi script that also commits the spawned ticket on HEAD asynchronously via thread or on second call
        # Here we use a fake spawner callback inside run_multi_wave_loop via watch_for_signals(multi_wave=True)
        # AND an end-to-end --frontier --native-watch --single-wave invocation!
        mock_bin = self.temp_dir / "mock_agentapi.py"
        mock_log = self.temp_dir / "mock_agentapi.log"
        self._write_mock_agentapi(mock_bin, mock_log)

        # Verify _run_native_watch_after_spawn forwards unified 600s stall_timeout and max_wall_timeout=None
        captured_kwargs: dict[str, Any] = {}

        def fake_watch(**kwargs: Any) -> tuple[int, str]:
            captured_kwargs.update(kwargs)
            return 0, "DAG_COMPLETE"

        with patch("scripts.internal.implement_spawn.watch_for_signals", side_effect=fake_watch):
            st_nw = implement_spawn_entrypoint(
                ["--frontier", "--native-watch", "--single-wave", "--feature", "mwave-feat", "--root", str(root)],
                executable=[sys.executable, str(mock_bin)],
                env={"AGY_TEST_MODE": "1", "AGY_SPAWN_TABS": "1"},
            )
        self.assertEqual(st_nw.exit_code, 0, msg=st_nw.message)
        self.assertEqual(captured_kwargs["stall_timeout"], 600.0)
        self.assertIsNone(captured_kwargs["max_wall_timeout"])
        self.assertTrue(captured_kwargs["multi_wave"])
        self.assertTrue(captured_kwargs["single_wave"])
        self.assertFalse(captured_kwargs["allow_shared_tree"])

        # Now exercise real watch_for_signals(multi_wave=True) draining Wave 1 -> Wave 2 -> DAG_COMPLETE
        unclaim_tickets_atomic(["01"], root_dir=root, feature="mwave-feat")
        from scripts.agy_matt.state import claim_ticket
        claim_ticket(fdir, "01", claimed_by="spawner")

        def spawn_and_complete_wave(tids: list[str]) -> dict[str, str]:
            convs: dict[str, str] = {}
            for tid in tids:
                convs[tid] = f"conv-{tid}"
                (root / f"w_{tid}.py").write_text(f"T = {tid!r}\n", encoding="utf-8")
                self._git(root, "add", f"w_{tid}.py")
                self._git(root, "commit", "-m", f"feat(mwave): complete [{tid}]")
            return convs

        # Complete ticket 01 right away so wave 2 (ticket 02) spawns and completes in-process
        (root / "w_01.py").write_text("T = '01'\n", encoding="utf-8")
        self._git(root, "add", "w_01.py")
        self._git(root, "commit", "-m", "feat(mwave): complete [01]")

        out_buf = io.StringIO()
        w_code, w_msg = watch_for_signals(
            root_dir=root,
            feature_dir=fdir,
            stall_timeout=600,
            poll_interval=0.0,
            stream=out_buf,
            multi_wave=True,
            spawn_wave_fn=spawn_and_complete_wave,
            initial_spawned_conversations={"01": "conv-01"},
        )
        self.assertEqual(w_code, 0, msg=w_msg)
        self.assertIn("DAG_COMPLETE", w_msg)
        self.assertIn("**Status:** resolved", (fdir / "issues" / "02-task.md").read_text(encoding="utf-8"))

    def test_quiesce_02_watch_for_signals_defers_exit_until_worker_quiescent(self) -> None:
        """[QUIESCE-02] watch_for_signals(multi_wave=False) defers TASK_GRAPH_UPDATED and SIGNAL_RECEIVED until quiescence."""
        import io
        from scripts.agy_matt.spawner import resolve_transcript_path
        from scripts.internal.implement_spawn import watch_for_signals

        # Case A: TASK_GRAPH_UPDATED deferred while transcript has active tool_calls
        root_a = self.temp_dir / "quiesce_tg"
        root_a.mkdir()
        self._init_git(root_a, branch="main")
        fdir_a = self._seed_feature(
            root_a,
            "quiesce-tg-feat",
            [("01", "Task 01", "in-progress", "None", "src/q1.py")],
        )
        app_data_a = self.temp_dir / "app_data_a"
        t_path_a = resolve_transcript_path("conv-01", app_data_dir=app_data_a)
        assert t_path_a is not None
        t_path_a.parent.mkdir(parents=True, exist_ok=True)
        t_path_a.write_text(
            json.dumps({"source": "SYSTEM", "type": "GENERIC", "status": "DONE"}) + "\n",
            encoding="utf-8",
        )
        # Mark ticket 01 resolved on disk on sleep 1 (before transcript finishes on sleep 3)
        issue_a = fdir_a / "issues" / "01-task.md"
        sleep_calls_a = 0

        def fake_sleep_a(_sec: float) -> None:
            nonlocal sleep_calls_a
            sleep_calls_a += 1
            if sleep_calls_a == 1:
                issue_a.write_text(
                    issue_a.read_text(encoding="utf-8").replace("**Status:** in-progress", "**Status:** resolved"),
                    encoding="utf-8",
                )
            elif sleep_calls_a == 3:
                with t_path_a.open("a", encoding="utf-8") as fh:
                    fh.write(
                        json.dumps(
                            {
                                "source": "MODEL",
                                "type": "PLANNER_RESPONSE",
                                "status": "DONE",
                                "tool_calls": [],
                            }
                        )
                        + "\n"
                    )

        with patch("time.sleep", side_effect=fake_sleep_a):
            code_a, msg_a = watch_for_signals(
                root_dir=root_a,
                feature_dir=fdir_a,
                timeout=30.0,
                poll_interval=0.01,
                stall_timeout=600.0,
                stream=io.StringIO(),
                multi_wave=False,
                initial_spawned_conversations={"01": "conv-01"},
                app_data_dir=app_data_a,
            )
        self.assertEqual(code_a, 0)
        self.assertIn("TASK_GRAPH_UPDATED", msg_a)
        self.assertGreaterEqual(sleep_calls_a, 3)

        # Case B: SIGNAL_RECEIVED deferred while transcript has PLANNER_RESPONSE with tool_calls
        root_b = self.temp_dir / "quiesce_sig"
        root_b.mkdir()
        self._init_git(root_b, branch="main")
        fdir_b = self._seed_feature(
            root_b,
            "quiesce-sig-feat",
            [
                ("01", "Task 01", "in-progress", "None", "src/q1.py"),
                ("02", "Task 02", "ready-for-agent", "01", "src/q2.py"),
            ],
        )
        app_data_b = self.temp_dir / "app_data_b"
        t_path_b = resolve_transcript_path("conv-sig-01", app_data_dir=app_data_b)
        assert t_path_b is not None
        t_path_b.parent.mkdir(parents=True, exist_ok=True)
        t_path_b.write_text(
            json.dumps(
                {
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "tool_calls": [{"name": "agy-matt"}],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        (fdir_b / ".pending_signal_01.json").write_text(
            json.dumps({"ticketId": "01", "commitSha": "deadbeef"}),
            encoding="utf-8",
        )

        sleep_calls_b = 0

        def fake_sleep_b(_sec: float) -> None:
            nonlocal sleep_calls_b
            sleep_calls_b += 1
            if sleep_calls_b == 2:
                with t_path_b.open("a", encoding="utf-8") as fh:
                    fh.write(
                        json.dumps(
                            {
                                "source": "MODEL",
                                "type": "PLANNER_RESPONSE",
                                "status": "DONE",
                            }
                        )
                        + "\n"
                    )

        with patch("time.sleep", side_effect=fake_sleep_b):
            code_b, msg_b = watch_for_signals(
                root_dir=root_b,
                feature_dir=fdir_b,
                timeout=30.0,
                poll_interval=0.01,
                stall_timeout=600.0,
                stream=io.StringIO(),
                multi_wave=False,
                initial_spawned_conversations={"01": "conv-sig-01"},
                app_data_dir=app_data_b,
            )
        self.assertEqual(code_b, 0)
        self.assertIn("SIGNAL_RECEIVED", msg_b)
        self.assertIn("Ticket 01 completed", msg_b)
        self.assertGreaterEqual(sleep_calls_b, 2)

        # Case C: stall_timeout triggers cleanly if resolved spawned worker never reaches quiescence
        root_c = self.temp_dir / "quiesce_stall"
        root_c.mkdir()
        self._init_git(root_c, branch="main")
        fdir_c = self._seed_feature(
            root_c,
            "quiesce-stall-feat",
            [("01", "Task 01", "resolved", "None", "src/q1.py")],
        )
        app_data_c = self.temp_dir / "app_data_c"
        t_path_c = resolve_transcript_path("conv-stall-01", app_data_dir=app_data_c)
        assert t_path_c is not None
        t_path_c.parent.mkdir(parents=True, exist_ok=True)
        t_path_c.write_text(
            json.dumps({"source": "SYSTEM", "type": "GENERIC", "status": "DONE"}) + "\n",
            encoding="utf-8",
        )
        t0 = 1_700_000_000.0
        for p in (t_path_c, fdir_c / "issues" / "01-task.md"):
            os.utime(p, (t0, t0))
        fake_times_c = [t0, t0, t0 + 150.0, t0 + 150.0]

        def fake_time_c() -> float:
            if fake_times_c:
                return fake_times_c.pop(0)
            return t0 + 200.0

        with patch("time.time", side_effect=fake_time_c), patch("time.sleep", return_value=None):
            code_c, msg_c = watch_for_signals(
                root_dir=root_c,
                feature_dir=fdir_c,
                timeout=3600.0,
                poll_interval=1.0,
                stall_timeout=120.0,
                stream=io.StringIO(),
                multi_wave=False,
                initial_spawned_conversations={"01": "conv-stall-01"},
                app_data_dir=app_data_c,
            )
        self.assertEqual(code_c, 0)
        self.assertIn("[STALL_DETECTED]", msg_c)
        self.assertIn("01", msg_c)

    def test_watch_for_signals_all_done_checks_norm_spawned_convs_keys(self) -> None:
        """[TYPE-01] [QUIESCE-02] watch_for_signals handles norm_spawned_convs.keys() cleanly on all_done path."""
        import io
        from scripts.agy_matt.spawner import resolve_transcript_path
        from scripts.internal.implement_spawn import watch_for_signals

        root_d = self.temp_dir / "quiesce_all_done"
        root_d.mkdir()
        self._init_git(root_d, branch="main")
        fdir_d = self._seed_feature(
            root_d,
            "quiesce-all-done-feat",
            [("01", "Task 01", "resolved", "None", "src/q1.py")],
        )
        app_data_d = self.temp_dir / "app_data_d"
        t_path_d = resolve_transcript_path("conv-all-done-01", app_data_dir=app_data_d)
        assert t_path_d is not None
        t_path_d.parent.mkdir(parents=True, exist_ok=True)
        # First poll: transcript shows active in-flight work; second poll: quiescent final model response
        t_path_d.write_text(
            json.dumps({"source": "SYSTEM", "type": "GENERIC", "status": "DONE"}) + "\n",
            encoding="utf-8",
        )
        poll_count = 0

        def fake_sleep(_secs: float) -> None:
            nonlocal poll_count
            poll_count += 1
            if poll_count >= 1:
                with t_path_d.open("a", encoding="utf-8") as fh:
                    fh.write(
                        json.dumps(
                            {
                                "source": "MODEL",
                                "type": "PLANNER_RESPONSE",
                                "status": "DONE",
                                "tool_calls": [],
                            }
                        )
                        + "\n"
                    )

        with patch("time.sleep", side_effect=fake_sleep):
            code_d, msg_d = watch_for_signals(
                root_dir=root_d,
                feature_dir=fdir_d,
                timeout=30.0,
                poll_interval=0.01,
                stall_timeout=600.0,
                stream=io.StringIO(),
                multi_wave=False,
                initial_spawned_conversations={"1": "conv-all-done-01"},
                app_data_dir=app_data_d,
            )
        self.assertEqual(code_d, 0)
        self.assertIn("DAG_COMPLETED", msg_d)
        self.assertGreaterEqual(poll_count, 1)


if __name__ == "__main__":
    unittest.main()






