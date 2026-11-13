#!/usr/bin/env python3
"""
Unit and behavioral tests for Command Center Tab Spawner & One-Way Ticket Orchestration.
Ticket 01: [FOUNDATION] Greenfield CLI Scaffolding & Dispatcher Contract.
Validates [FOUNDATION-01] and [FOUNDATION-02].
"""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.implement_spawn import (
    SpawnExitStatus,
    implement_spawn_entrypoint,
    main as implement_spawn_main,
    parse_targets,
)


class TestImplementSpawnScaffolding(unittest.TestCase):
    """
    Validates [FOUNDATION-01] and [FOUNDATION-02] CLI scaffolding and entrypoint contracts.
    """

    def setUp(self) -> None:
        self.script_path = REPO_ROOT / "scripts" / "implement-spawn.sh"
        self.py_path = REPO_ROOT / "scripts" / "internal" / "implement_spawn.py"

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
        status = implement_spawn_entrypoint(["01", "02", "--root", str(REPO_ROOT)])
        self.assertEqual(status.exit_code, 0)
        self.assertEqual(status.target_tickets, ["01", "02"])

    def test_entrypoint_with_frontier_flag(self) -> None:
        """Asserts implement_spawn_entrypoint accepts --frontier flag."""
        status = implement_spawn_entrypoint(["--frontier", "--root", str(REPO_ROOT)])
        self.assertEqual(status.exit_code, 0)

    def test_cli_forwarding_via_bash_wrapper(self) -> None:
        """Asserts ./scripts/implement-spawn.sh passes arguments cleanly to python backend."""
        proc = subprocess.run(
            [str(self.script_path), "01", "--root", str(REPO_ROOT)],
            capture_output=True,
            text=True,
            timeout=5.0,
            cwd=str(REPO_ROOT),
        )
        self.assertEqual(proc.returncode, 0, f"Expected 0, stderr: {proc.stderr}")
        self.assertIn("implement-spawn initialized", proc.stdout)


class TestNumericAndEdgeTargetIngestion(unittest.TestCase):
    """
    Validates [ING-01] and [EDGE-ING-01] numeric and formatted target ingestion.
    """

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
            ["kerjakan", "tiket", "06", "dan", "10", "--root", str(REPO_ROOT)]
        )
        self.assertEqual(status_conv.exit_code, 0)
        self.assertEqual(status_conv.target_tickets, ["06", "10"])

        status_prefixes = implement_spawn_entrypoint(
            ["#06", "ticket-10", "007-slug.md", "--root", str(REPO_ROOT)]
        )
        self.assertEqual(status_prefixes.exit_code, 0)
        self.assertEqual(status_prefixes.target_tickets, ["06", "10", "07"])


if __name__ == "__main__":
    unittest.main()
