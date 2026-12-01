"""
Unit and integration tests for the Adaptive Quality Gate Engine.
Zero third-party dependencies; uses Python standard library unittest.
"""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

try:
    from scripts.internal.adaptive_gate import (
        DEFAULT_TIMEOUT,
        check_unsignaled_ticket_commits,
        format_gate_response,
        handle_stop,
        is_qualified_workspace,
        load_constraints,
        parse_constraints,
        parse_hook_input,
        resolve_target_repo,
        resolve_verification_runner,
        run_adaptive_gate,
        should_bypass,
    )
except ImportError:
    DEFAULT_TIMEOUT = 60
    check_unsignaled_ticket_commits = None  # type: ignore[assignment]
    format_gate_response = None  # type: ignore[assignment]
    handle_stop = None  # type: ignore[assignment]
    is_qualified_workspace = None  # type: ignore[assignment]
    load_constraints = None  # type: ignore[assignment]
    parse_constraints = None  # type: ignore[assignment]
    parse_hook_input = None  # type: ignore[assignment]
    resolve_target_repo = None  # type: ignore[assignment]
    resolve_verification_runner = None  # type: ignore[assignment]
STAGE_1_PREFLIGHT = "STAGE_1_PREFLIGHT"
STAGE_2_BUILDER = "STAGE_2_BUILDER"
STAGE_3_ADAPTIVE_REVIEW = "STAGE_3_ADAPTIVE_REVIEW"
STAGE_4_DOUBLE_VERIFY = "STAGE_4_DOUBLE_VERIFY"
STAGE_5_COMMIT_AND_RESOLVE = "STAGE_5_COMMIT_AND_RESOLVE"


class TestAdaptiveGateUnit(unittest.TestCase):
    def setUp(self) -> None:
        if parse_hook_input is None or resolve_verification_runner is None:
            self.fail("scripts.internal.adaptive_gate could not be imported (RED phase)")

    def test_termination_reason_filtering(self) -> None:
        # USER_CANCELED, ERROR, and non-natural reasons must bypass
        canceled = parse_hook_input('{"terminationReason": "USER_CANCELED"}')
        self.assertTrue(should_bypass(canceled))

        error = parse_hook_input('{"terminationReason": "ERROR"}')
        self.assertTrue(should_bypass(error))

        other = parse_hook_input('{"terminationReason": "MAX_TURNS"}')
        self.assertTrue(should_bypass(other))

        # NO_TOOL_CALL must NOT bypass (must run gate)
        no_tool = parse_hook_input('{"terminationReason": "NO_TOOL_CALL"}')
        self.assertFalse(should_bypass(no_tool))

        # Invalid JSON or empty string must bypass safely (not NO_TOOL_CALL)
        empty = parse_hook_input("")
        self.assertTrue(should_bypass(empty))

        malformed = parse_hook_input("invalid json")
        self.assertTrue(should_bypass(malformed))

    def test_emergency_gate_bypass(self) -> None:
        payload = parse_hook_input('{"terminationReason": "NO_TOOL_CALL"}')
        try:
            os.environ["AGY_MATT_SKIP_GATE"] = "1"
            self.assertTrue(should_bypass(payload))
            os.environ["AGY_MATT_SKIP_GATE"] = "true"
            self.assertTrue(should_bypass(payload))
            os.environ["AGY_MATT_SKIP_GATE"] = "0"
            self.assertFalse(should_bypass(payload))
        finally:
            os.environ.pop("AGY_MATT_SKIP_GATE", None)

    def test_workspace_paths_target_ingestion(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            build_sh = scripts_dir / "verify-build.sh"
            build_sh.write_text("#!/bin/bash\nexit 0\n")
            build_sh.chmod(build_sh.stat().st_mode | stat.S_IEXEC)

            # Stdin payload containing workspacePaths from Antigravity
            payload_str = json.dumps({
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(tmppath)]
            })

            # When repo_dir is None (not explicitly forced), it must resolve from workspacePaths
            res = run_adaptive_gate(None, payload_str)
            self.assertEqual(res, {})

    def test_tier1_explicit_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)

            # verify-build.sh priority
            build_sh = scripts_dir / "verify-build.sh"
            build_sh.write_text("#!/bin/bash\nexit 0\n")
            build_sh.chmod(build_sh.stat().st_mode | stat.S_IEXEC)

            cmd, timeout = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "./scripts/verify-build.sh")
            self.assertEqual(timeout, DEFAULT_TIMEOUT)

            # verify-plugin-integrity.sh fallback when verify-build.sh is absent
            build_sh.unlink()
            integrity_sh = scripts_dir / "verify-plugin-integrity.sh"
            integrity_sh.write_text("#!/bin/bash\nexit 0\n")
            integrity_sh.chmod(integrity_sh.stat().st_mode | stat.S_IEXEC)

            cmd, timeout = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "./scripts/verify-plugin-integrity.sh")

    def test_tier2_declarative_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_dir = tmppath / ".agents"
            agents_dir.mkdir(parents=True)
            gate_config = agents_dir / "matt-gate.json"

            gate_config.write_text(json.dumps({
                "command": "python3 -m unittest discover tests",
                "timeout": 45,
                "enabled": True
            }))

            cmd, timeout = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "python3 -m unittest discover tests")
            self.assertEqual(timeout, 45)

            # Non-positive timeout values (<= 0) must clamp to DEFAULT_TIMEOUT
            gate_config.write_text(json.dumps({
                "command": "python3 -m unittest discover tests",
                "timeout": 0,
                "enabled": True
            }))
            cmd, timeout = resolve_verification_runner(tmppath)
            self.assertEqual(timeout, DEFAULT_TIMEOUT)

            gate_config.write_text(json.dumps({
                "command": "python3 -m unittest discover tests",
                "timeout": -15,
                "enabled": True
            }))
            cmd, timeout = resolve_verification_runner(tmppath)
            self.assertEqual(timeout, DEFAULT_TIMEOUT)

            # Disabled gate in config
            gate_config.write_text(json.dumps({
                "command": "python3 -m unittest discover tests",
                "enabled": False
            }))
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertIsNone(cmd)

    def test_tier3_toolchain_heuristics(self) -> None:
        # 1. tsconfig.json -> tsc --noEmit
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "tsconfig.json").write_text("{}")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "tsc --noEmit")

        # 2. package.json variants
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "package.json").write_text("{}")
            (tmppath / "pnpm-lock.yaml").write_text("")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "pnpm test")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "package.json").write_text("{}")
            (tmppath / "bun.lockb").write_text("")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "bun test")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "package.json").write_text("{}")
            (tmppath / "package-lock.json").write_text("")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "npm test")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "package.json").write_text("{}")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "npm test")

        # 3. Cargo.toml -> cargo test --quiet
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "Cargo.toml").write_text("")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "cargo test --quiet")

        # 4. go.mod -> go test ./...
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "go.mod").write_text("")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "go test ./...")

        # 5. pytest.ini / pyproject.toml -> pytest
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "pytest.ini").write_text("")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "pytest")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "pyproject.toml").write_text("")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "pytest")

    def test_default_timeout_is_180(self) -> None:
        self.assertEqual(DEFAULT_TIMEOUT, 180)

    def test_hook_bound_02_model_stop_and_fully_idle_and_hooks_json_timeout(self) -> None:
        """[HOOK-BOUND-02] [EDGE-HOOK-BOUND-02] should_bypass handles model_stop/NO_TOOL_CALL and fullyIdle; hooks.json sets 180s timeout and drops research-cache; adaptive_gate decouples from legacy monoliths."""
        import ast

        # should_bypass behavior on model_stop & NO_TOOL_CALL with fullyIdle variants
        self.assertFalse(should_bypass({"terminationReason": "model_stop", "fullyIdle": True}))
        self.assertFalse(should_bypass({"terminationReason": "model_stop"}))
        self.assertFalse(should_bypass({"terminationReason": "model_stop", "fullyIdle": None}))
        self.assertFalse(should_bypass({"terminationReason": "NO_TOOL_CALL", "fullyIdle": True}))
        self.assertFalse(should_bypass({"terminationReason": "NO_TOOL_CALL"}))

        self.assertTrue(should_bypass({"terminationReason": "model_stop", "fullyIdle": False}))
        self.assertTrue(should_bypass({"terminationReason": "NO_TOOL_CALL", "fullyIdle": False}))

        # hooks.json alignment: 180s Stop timeout and zero matt-research-cache entries
        hooks_data = json.loads((REPO_ROOT / "hooks.json").read_text(encoding="utf-8"))
        self.assertNotIn("matt-research-cache", hooks_data)
        stop_entries = hooks_data["matt-quality-gate"]["Stop"]
        self.assertTrue(len(stop_entries) >= 1)
        self.assertEqual(stop_entries[0]["timeout"], 180)

        # Decoupling AST check: zero imports from scripts.internal.{execution_state,resolve_ticket,verify_integrity}
        gate_src = (REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py").read_text(encoding="utf-8")
        tree = ast.parse(gate_src)
        forbidden_modules = {
            "scripts.internal.execution_state",
            "scripts.internal.resolve_ticket",
            "scripts.internal.verify_integrity",
            "execution_state",
            "resolve_ticket",
            "verify_integrity",
        }
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    imported_modules.add(alias.name)
        self.assertEqual(
            imported_modules & forbidden_modules,
            set(),
            f"adaptive_gate.py still imports legacy monoliths: {imported_modules & forbidden_modules}",
        )
        self.assertTrue(
            any(m.startswith("scripts.agy_matt") or m.startswith("agy_matt") for m in imported_modules),
            f"adaptive_gate.py must import from scripts.agy_matt, got {imported_modules}",
        )

    def test_err_hook_bound_02_disarms_cleanly_on_cancel_error_missing_and_unreadable_state(self) -> None:
        """[ERR-HOOK-BOUND-02] Stop hook disarms cleanly with {} and exit 0 on USER_CANCELED, ERROR, unknown, missing fields, AGY_MATT_SKIP_GATE=1, or missing/unreadable state."""
        for bad_payload in (
            {"terminationReason": "USER_CANCELED"},
            {"terminationReason": "ERROR"},
            {"terminationReason": "unknown"},
            {},
            {"fullyIdle": True},
        ):
            self.assertTrue(should_bypass(bad_payload), f"Expected bypass for {bad_payload}")

        self.assertTrue(should_bypass(None))  # type: ignore[arg-type]
        self.assertTrue(should_bypass("invalid"))  # type: ignore[arg-type]
        self.assertFalse(should_bypass({"terminationReason": "model_stop", "fullyIdle": 0}))
        self.assertFalse(should_bypass({"terminationReason": "model_stop", "fullyIdle": "false"}))

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "CONSTRAINTS.md").write_text(
                "# Constraints\n\n## Numerical Thresholds\n| Dimension | Target | Command |\n| :--- | :--- | :--- |\n| Check | 0 | exit 1 |\n",
                encoding="utf-8",
            )
            for raw_stdin in (
                '{"terminationReason": "USER_CANCELED"}',
                '{"terminationReason": "ERROR"}',
                '{"terminationReason": "unknown"}',
                "{}",
            ):
                self.assertEqual(run_adaptive_gate(ws, raw_stdin), {})

            try:
                os.environ["AGY_MATT_SKIP_GATE"] = "1"
                self.assertTrue(should_bypass({"terminationReason": "model_stop", "fullyIdle": True}))
                self.assertEqual(run_adaptive_gate(ws, '{"terminationReason": "model_stop", "fullyIdle": true}'), {})
            finally:
                os.environ.pop("AGY_MATT_SKIP_GATE", None)

            # Unreadable .scratch/ directory must fail safe with {} / disarmed=True
            subprocess.run(["git", "init", "-q"], cwd=str(ws), check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(ws), check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=str(ws), check=True)
            (ws / "README.md").write_text("hi\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=str(ws), check=True)
            subprocess.run(["git", "commit", "-q", "-m", "feat(test): init (#01)"], cwd=str(ws), check=True)

            scratch_dir = ws / ".scratch"
            scratch_dir.mkdir()
            feat_dir = scratch_dir / "feat-test"
            (feat_dir / "issues").mkdir(parents=True)
            (feat_dir / "issues" / "01-task.md").write_text("# 01: Task\n**Status:** in-progress\n", encoding="utf-8")
            try:
                scratch_dir.chmod(0o000)
                if not os.access(scratch_dir, os.R_OK | os.X_OK):
                    res = run_adaptive_gate(ws, json.dumps({"terminationReason": "model_stop", "fullyIdle": True}))
                    self.assertEqual(res, {})
                    heal_res = check_unsignaled_ticket_commits(repo_dir=ws)
                    self.assertFalse(heal_res.get("healed"))
                    self.assertTrue(heal_res.get("disarmed"))
            finally:
                scratch_dir.chmod(0o755)

            # Unreadable feature directory under readable .scratch/ must also disarm cleanly
            try:
                feat_dir.chmod(0o000)
                if not os.access(feat_dir, os.R_OK | os.X_OK):
                    self.assertEqual(
                        run_adaptive_gate(ws, json.dumps({"terminationReason": "model_stop", "fullyIdle": True})),
                        {},
                    )
            finally:
                feat_dir.chmod(0o755)

            # Read-only check_unsignaled_ticket_commits must not create state.json from legacy session.json
            (feat_dir / "session.json").write_text(
                json.dumps({
                    "feature": "feat-test",
                    "createdAt": "2026-10-24T12:00:00Z",
                    "activePhase": "implementation",
                    "reviewedCommits": [],
                }),
                encoding="utf-8",
            )
            heal_readonly = check_unsignaled_ticket_commits(repo_dir=ws)
            self.assertFalse(heal_readonly.get("healed"))
            self.assertFalse((feat_dir / "state.json").exists())

            # Embedded NUL byte in repo_dir must disarm cleanly without ValueError
            nul_res = check_unsignaled_ticket_commits(repo_dir="/tmp/bad\x00path")
            self.assertFalse(nul_res.get("healed"))
            self.assertTrue(nul_res.get("disarmed"))

            # Missing agy_matt helpers must fail safe without ImportError
            import scripts.internal.adaptive_gate as gate_mod
            orig_load_state = getattr(gate_mod, "load_state", None)
            orig_load_exec = getattr(gate_mod, "_load_owned_execution_state", None)
            try:
                setattr(gate_mod, "load_state", None)
                setattr(gate_mod, "_load_owned_execution_state", None)
                heal_res_no_mod = check_unsignaled_ticket_commits(repo_dir=ws)
                self.assertFalse(heal_res_no_mod.get("healed"))
            finally:
                setattr(gate_mod, "load_state", orig_load_state)
                setattr(gate_mod, "_load_owned_execution_state", orig_load_exec)

        # CLI subprocess exit 0 and {} stdout
        gate_py = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"
        proc = subprocess.run(
            [sys.executable, str(gate_py)],
            input='{"terminationReason": "USER_CANCELED"}',
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "{}")

    def test_tier3_monorepo_composite_typecheck(self) -> None:
        # pnpm-workspace.yaml + tsconfig.json -> tsc -b
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "pnpm-workspace.yaml").write_text("")
            (tmppath / "tsconfig.json").write_text("{}")
            cmd, timeout = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "tsc -b")
            self.assertEqual(timeout, 180)

        # turbo.json + tsconfig.json -> tsc -b
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "turbo.json").write_text("{}")
            (tmppath / "tsconfig.json").write_text("{}")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "tsc -b")

        # lerna.json + tsconfig.json -> tsc -b
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "lerna.json").write_text("{}")
            (tmppath / "tsconfig.json").write_text("{}")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "tsc -b")

        # pnpm-workspace.yaml alone (without tsconfig.json) -> pnpm test
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "pnpm-workspace.yaml").write_text("")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "pnpm test")

    def test_tier3_schema_generation_chaining(self) -> None:
        # prisma/schema.prisma present without git repo -> chains npx prisma generate
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            prisma_dir = tmppath / "prisma"
            prisma_dir.mkdir(parents=True)
            (prisma_dir / "schema.prisma").write_text("model User { id Int @id }")
            (tmppath / "tsconfig.json").write_text("{}")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "npx prisma generate && tsc --noEmit")

        # In git repo with clean/committed schema -> does NOT chain npx prisma generate
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            subprocess.run(["git", "init"], cwd=str(tmppath), capture_output=True, check=True)
            subprocess.run(["git", "config", "user.email", "bot@example.com"], cwd=str(tmppath), check=True)
            subprocess.run(["git", "config", "user.name", "Test Bot"], cwd=str(tmppath), check=True)
            prisma_dir = tmppath / "prisma"
            prisma_dir.mkdir(parents=True)
            schema_file = prisma_dir / "schema.prisma"
            schema_file.write_text("model User { id Int @id }")
            (tmppath / "tsconfig.json").write_text("{}")
            subprocess.run(["git", "add", "."], cwd=str(tmppath), check=True)
            subprocess.run(["git", "commit", "-m", "initial commit"], cwd=str(tmppath), capture_output=True, check=True)

            # Clean repo: schema is not modified
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "tsc --noEmit")

            # Modify schema: git status shows modification -> chains npx prisma generate
            schema_file.write_text("model User { id Int @id\n email String }")
            cmd_mod, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd_mod, "npx prisma generate && tsc --noEmit")

    def test_tier3_package_test_runner_chaining_with_tsconfig(self) -> None:
        # tsconfig.json + package.json with test script -> tsc --noEmit && npm test
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "tsconfig.json").write_text("{}")
            (tmppath / "package.json").write_text(json.dumps({
                "scripts": {"test": "vitest run"}
            }))
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "tsc --noEmit && npm test")

        # tsconfig.json + package.json with test script + pnpm-lock.yaml -> tsc --noEmit && pnpm test
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "tsconfig.json").write_text("{}")
            (tmppath / "package.json").write_text(json.dumps({
                "scripts": {"test": "vitest run"}
            }))
            (tmppath / "pnpm-lock.yaml").write_text("")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "tsc --noEmit && pnpm test")

        # tsconfig.json + package.json with test script + bun.lock -> tsc --noEmit && bun test
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "tsconfig.json").write_text("{}")
            (tmppath / "package.json").write_text(json.dumps({
                "scripts": {"test": "bun test"}
            }))
            (tmppath / "bun.lock").write_text("")
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "tsc --noEmit && bun test")

        # Monorepo + tsconfig.json + package.json with test script -> tsc -b && pnpm test
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "pnpm-workspace.yaml").write_text("")
            (tmppath / "tsconfig.json").write_text("{}")
            (tmppath / "package.json").write_text(json.dumps({
                "scripts": {"test": "pnpm -r test"}
            }))
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "tsc -b && pnpm test")

        # Schema + Monorepo + tsconfig.json + package.json with test script -> npx prisma generate && tsc -b && pnpm test
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            prisma_dir = tmppath / "prisma"
            prisma_dir.mkdir(parents=True)
            (prisma_dir / "schema.prisma").write_text("model User { id Int @id }")
            (tmppath / "pnpm-workspace.yaml").write_text("")
            (tmppath / "tsconfig.json").write_text("{}")
            (tmppath / "package.json").write_text(json.dumps({
                "scripts": {"test": "pnpm -r test"}
            }))
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "npx prisma generate && tsc -b && pnpm test")

        # tsconfig.json + package.json WITHOUT test script -> tsc --noEmit (no test chained)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "tsconfig.json").write_text("{}")
            (tmppath / "package.json").write_text(json.dumps({
                "scripts": {"build": "tsc"}
            }))
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, "tsc --noEmit")

    def test_tier4_graceful_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertIsNone(cmd)

            # run_adaptive_gate on unrecognized repo must return {}
            result = run_adaptive_gate(tmppath, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(result, {})

    def test_bypass_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            # Even if a failing test script exists, cancellation bypasses it
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            fail_sh.write_text("#!/bin/bash\nexit 1\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            result = run_adaptive_gate(tmppath, '{"terminationReason": "USER_CANCELED"}')
            self.assertEqual(result, {})

            result_err = run_adaptive_gate(tmppath, '{"terminationReason": "ERROR"}')
            self.assertEqual(result_err, {})

    def test_successful_command_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            pass_sh = scripts_dir / "verify-build.sh"
            pass_sh.write_text("#!/bin/bash\necho 'All checks passed'\nexit 0\n")
            pass_sh.chmod(pass_sh.stat().st_mode | stat.S_IEXEC)

            result = run_adaptive_gate(tmppath, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(result, {})

    def test_failing_command_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            fail_sh.write_text("#!/bin/bash\necho 'Compilation error on line 42' >&2\nexit 1\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            result = run_adaptive_gate(tmppath, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(result.get("decision"), "continue")
            reason = result.get("reason", "")
            self.assertIn("Adaptive Quality Gate: Command './scripts/verify-build.sh' failed with exit code 1", reason)
            self.assertIn("Compilation error on line 42", reason)

    def test_timeout_command_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_dir = tmppath / ".agents"
            agents_dir.mkdir(parents=True)
            gate_config = agents_dir / "matt-gate.json"

            # 1 second timeout with 5 second sleep
            gate_config.write_text(json.dumps({
                "command": "python3 -c 'import time; time.sleep(5)'",
                "timeout": 1,
                "enabled": True
            }))

            result = run_adaptive_gate(tmppath, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(result.get("decision"), "continue")
            reason = result.get("reason", "")
            self.assertIn("Adaptive Quality Gate: Command", reason)
            self.assertIn("timed out after 1s", reason)


    def test_large_output_truncation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            # Generate 6000 chars of errors
            fail_sh.write_text("#!/bin/bash\npython3 -c 'print(\"A\" * 6000)' >&2\nexit 1\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            result = run_adaptive_gate(tmppath, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(result.get("decision"), "continue")
            reason = result.get("reason", "")
            self.assertIn("...[truncated]...", reason)
            self.assertLess(len(reason), 5000)

    def test_format_gate_response_helper(self) -> None:
        self.assertEqual(format_gate_response("continue", "test reason"), '{"decision": "continue", "reason": "test reason"}')
        self.assertEqual(format_gate_response("other", "test reason"), "{}")
        self.assertEqual(format_gate_response(None, None), "{}")


class TestAdaptiveGateCLI(unittest.TestCase):
    def test_cli_entrypoint_with_stdin(self) -> None:
        cli_path = REPO_ROOT / "scripts" / "adaptive-gate.sh"
        if not cli_path.exists():
            self.fail("scripts/adaptive-gate.sh does not exist")

        # Piped cancellation into CLI returns {} with exit code 0
        proc = subprocess.run(
            [str(cli_path)],
            input='{"terminationReason": "USER_CANCELED"}',
            text=True,
            capture_output=True,
            cwd=str(REPO_ROOT),
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "{}")

    def test_cli_entrypoint_with_no_tool_call_in_empty_dir(self) -> None:
        cli_path = REPO_ROOT / "scripts" / "adaptive-gate.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir],
                input='{"terminationReason": "NO_TOOL_CALL"}',
                text=True,
                capture_output=True,
                cwd=str(REPO_ROOT),
            )
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout.strip(), "{}")

    def test_cli_entrypoint_with_failing_command(self) -> None:
        cli_path = REPO_ROOT / "scripts" / "adaptive-gate.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            fail_sh.write_text("#!/bin/bash\necho 'Verification failed explicitly' >&2\nexit 2\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir],
                input='{"terminationReason": "NO_TOOL_CALL"}',
                text=True,
                capture_output=True,
                cwd=str(REPO_ROOT),
            )
            self.assertEqual(proc.returncode, 0)
            data = json.loads(proc.stdout.strip())
            self.assertEqual(data.get("decision"), "continue")
            self.assertIn("Verification failed explicitly", data.get("reason", ""))

    def test_cli_entrypoint_error_reason(self) -> None:
        cli_path = REPO_ROOT / "scripts" / "adaptive-gate.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            fail_sh.write_text("#!/bin/bash\nexit 1\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir],
                input='{"terminationReason": "ERROR"}',
                text=True,
                capture_output=True,
                cwd=str(REPO_ROOT),
            )
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout.strip(), "{}")

    def test_cli_entrypoint_from_subdirectory(self) -> None:
        cli_path = REPO_ROOT / "scripts" / "adaptive-gate.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            subprocess.run(["git", "init"], cwd=str(tmppath), capture_output=True, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(tmppath), check=True)
            subprocess.run(["git", "config", "user.name", "Test Bot"], cwd=str(tmppath), check=True)

            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            fail_sh.write_text("#!/bin/bash\necho 'Verification from root' >&2\nexit 1\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            sub_dir = tmppath / "packages" / "submodule"
            sub_dir.mkdir(parents=True)

            # Without --root or workspacePaths, piped stdin must disarm to {}
            proc = subprocess.run(
                [str(cli_path)],
                input='{"terminationReason": "NO_TOOL_CALL"}',
                text=True,
                capture_output=True,
                cwd=str(sub_dir),
            )
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout.strip(), "{}")
            self.assertEqual(list(tmppath.glob(".pending_signal_*.json")), [])
            self.assertEqual(list(sub_dir.glob(".pending_signal_*.json")), [])
            self.assertFalse((tmppath / ".scratch").exists())
            self.assertFalse((sub_dir / ".scratch").exists())

            # Sequential invocation confirms idempotent disarming with zero mutations
            proc_seq = subprocess.run(
                [str(cli_path)],
                input='{"terminationReason": "NO_TOOL_CALL"}',
                text=True,
                capture_output=True,
                cwd=str(sub_dir),
            )
            self.assertEqual(proc_seq.returncode, 0)
            self.assertEqual(proc_seq.stdout.strip(), "{}")
            self.assertEqual(list(tmppath.glob(".pending_signal_*.json")), [])

            # With explicit --root, verification from root runs and fails with continue
            proc_root = subprocess.run(
                [str(cli_path), "--root", str(tmppath)],
                input='{"terminationReason": "NO_TOOL_CALL"}',
                text=True,
                capture_output=True,
                cwd=str(sub_dir),
            )
            self.assertEqual(proc_root.returncode, 0)
            data = json.loads(proc_root.stdout.strip())
            self.assertEqual(data.get("decision"), "continue")
            self.assertIn("Verification from root", data.get("reason", ""))


class TestConstraintsQualityGate(unittest.TestCase):
    def setUp(self) -> None:
        if parse_constraints is None or load_constraints is None:
            self.fail("parse_constraints or load_constraints could not be imported (RED phase)")

    def test_parse_constraints_thresholds_and_commands(self) -> None:
        sample_md = """# Repository Constraints

## Floor Rules
- Ban on new `@ts-ignore` and `@ts-nocheck` comments.
- Ban on new `eslint-disable` comments.
- Ban on empty stubs or unfinished mock handlers.
- Ban on deleted or skipped tests.

## Numerical Thresholds

| Dimension | Target Value | Verification Command | Notes |
| :--- | :--- | :--- | :--- |
| Type Safety | 0 errors | `tsc --noEmit` | Strict typechecking |
| Lint & Hygiene | 0 errors | `npm run lint` | Linter rules |
| Secret Scanning | 0 leaks | `gitleaks detect --redact` | Secrets detection |
| Test Coverage | >= 80% | `npm run test:coverage` | Branch coverage |
| Security | 0 high | - | Manual audit |

## Expiring Exceptions

| ID | Dimension | Rationale | Expiration Date | Owner |
| :--- | :--- | :--- | :--- | :--- |
| EXP-001 | Test Coverage | Legacy reporting module pending refactor | 2026-12-31 | @core-team |
"""
        parsed = parse_constraints(sample_md)
        self.assertIn("floor_rules", parsed)
        self.assertEqual(len(parsed["floor_rules"]), 4)

        self.assertIn("thresholds", parsed)
        self.assertEqual(len(parsed["thresholds"]), 5)
        self.assertEqual(parsed["thresholds"][0]["dimension"], "Type Safety")
        self.assertEqual(parsed["thresholds"][0]["target"], "0 errors")
        self.assertEqual(parsed["thresholds"][0]["command"], "tsc --noEmit")

        # Commands list must strip backticks and ignore empty / '-'
        self.assertEqual(
            parsed["commands"],
            ["tsc --noEmit", "npm run lint", "gitleaks detect --redact", "npm run test:coverage"]
        )

    def test_parse_constraints_expiring_exceptions(self) -> None:
        import datetime
        sample_md = """# Constraints

## Numerical Thresholds
| Dimension | Target | Command |
| :--- | :--- | :--- |
| Types | 0 | `tsc --noEmit` |

## Expiring Exceptions
| ID | Dimension | Rationale | Expiration Date | Owner |
| :--- | :--- | :--- | :--- | :--- |
| EXP-001 | Coverage | Active exemption | 2026-12-31 | @dev1 |
| EXP-002 | Lint | Expired exemption | 2026-01-01 | @dev2 |
| EXP-003 | Security | Expired with ISO time | 2025-06-01T00:00:00Z | @sec |
"""
        ref_date = datetime.date(2026, 10, 18)
        parsed = parse_constraints(sample_md, current_date=ref_date)

        self.assertEqual(len(parsed["exceptions"]), 3)
        self.assertFalse(parsed["exceptions"][0]["is_expired"])
        self.assertTrue(parsed["exceptions"][1]["is_expired"])
        self.assertTrue(parsed["exceptions"][2]["is_expired"])

        expired_ids = [e["id"] for e in parsed["expired_exceptions"]]
        self.assertEqual(expired_ids, ["EXP-002", "EXP-003"])

    def test_adaptive_gate_rejects_expired_exception(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            constraints_file = tmppath / "CONSTRAINTS.md"
            constraints_file.write_text("""# Project Constraints

## Numerical Thresholds
| Dimension | Target | Command |
| :--- | :--- | :--- |
| Build | 0 | echo "all ok" |

## Expiring Exceptions
| ID | Dimension | Rationale | Expiration Date | Owner |
| :--- | :--- | :--- | :--- | :--- |
| EXP-999 | Build | Old technical debt | 2020-01-01 | @legacy |
""")

            res = run_adaptive_gate(tmppath, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(res.get("decision"), "continue")
            self.assertIn("expired exception", res.get("reason", "").lower())
            self.assertIn("EXP-999", res.get("reason", ""))
            self.assertIn("2020-01-01", res.get("reason", ""))

    def test_adaptive_gate_allows_valid_exception_and_executes_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            constraints_file = tmppath / "CONSTRAINTS.md"
            constraints_file.write_text("""# Project Constraints

## Numerical Thresholds
| Dimension | Target | Command |
| :--- | :--- | :--- |
| Build | 0 | echo "gate ok" |

## Expiring Exceptions
| ID | Dimension | Rationale | Expiration Date | Owner |
| :--- | :--- | :--- | :--- | :--- |
| EXP-FUTURE | Build | Future exemption | 2099-12-31 | @future |
""")

            # Should resolve verification runner command from CONSTRAINTS.md
            cmd, timeout = resolve_verification_runner(tmppath)
            self.assertEqual(cmd, 'echo "gate ok"')

            # Gate execution passes
            res = run_adaptive_gate(tmppath, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(res, {})

    def test_adaptive_gate_fails_when_threshold_command_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            constraints_file = tmppath / "CONSTRAINTS.md"
            constraints_file.write_text("""# Project Constraints

## Numerical Thresholds
| Dimension | Target | Command |
| :--- | :--- | :--- |
| Check | 0 | exit 42 |

## Expiring Exceptions
| ID | Dimension | Rationale | Expiration Date | Owner |
| :--- | :--- | :--- | :--- | :--- |
""")

            res = run_adaptive_gate(tmppath, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(res.get("decision"), "continue")
            self.assertIn("42", res.get("reason", ""))

    def test_adaptive_gate_bypasses_constraints_on_user_canceled(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            constraints_file = tmppath / "CONSTRAINTS.md"
            constraints_file.write_text("""# Project Constraints

## Expiring Exceptions
| ID | Dimension | Rationale | Expiration Date | Owner |
| :--- | :--- | :--- | :--- | :--- |
| EXP-999 | Build | Old debt | 2020-01-01 | @legacy |
""")

            res = run_adaptive_gate(tmppath, '{"terminationReason": "USER_CANCELED"}')
            self.assertEqual(res, {})


def _init_test_execution_state(feature_dir: Path, ticket_id: str = "01") -> None:
    exec_file = feature_dir / "execution-state.json"
    data = {
        "ticketId": ticket_id,
        "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
        "stages": {
            "1_preflight": "COMPLETED",
            "2_builder": "COMPLETED",
            "3_adaptive_review": "COMPLETED",
            "4_double_verification": "COMPLETED",
            "5_commit_and_resolve": "IN_PROGRESS",
        },
        "updatedAt": "2026-10-24T17:00:00Z",
    }
    exec_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


class BaseStopGateTestCase(unittest.TestCase):
    """
    Base test fixture for Stop Gate tests.
    Provides git repo setup, mock ConnectRPC client fixtures, and ticket helpers.
    """

    def setUp(self) -> None:
        if check_unsignaled_ticket_commits is None:
            self.fail("check_unsignaled_ticket_commits is not available in scripts.internal.adaptive_gate (RED phase)")

        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_root = Path(self.tmp_dir.name)

        # Initialize real git repository for rev-parse and commit testing
        subprocess.run(["git", "init"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Agent"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "agent@example.com"], cwd=str(self.test_root), capture_output=True, check=True)

        self.feature_slug = "unified-swarm-signal"
        self.feature_dir = self.test_root / ".scratch" / self.feature_slug
        self.issues_dir = self.feature_dir / "issues"
        self.issues_dir.mkdir(parents=True, exist_ok=True)
        _init_test_execution_state(self.feature_dir)

        self.bin_dir = self.test_root / "bin"
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        self.mock_client_path = self.bin_dir / "mock_agentapi_client.py"
        self.invocation_log = self.test_root / "mock_client_invocations.json"

        self._write_mock_client(exit_code=0)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _write_mock_client(self, exit_code: int = 0, stderr_msg: str = "") -> None:
        code = f"""#!/usr/bin/env python3
import json
import sys
from pathlib import Path

log_path = Path({repr(str(self.invocation_log))})
invocations = []
if log_path.exists():
    try:
        invocations = json.loads(log_path.read_text(encoding="utf-8"))
    except Exception:
        invocations = []

invocations.append({{
    "argv": sys.argv[1:],
    "cwd": str(Path.cwd()),
}})
log_path.write_text(json.dumps(invocations, indent=2), encoding="utf-8")

if {exit_code} != 0:
    sys.stderr.write({repr(stderr_msg)} or "ConnectRPC error occurred\\n")
    sys.exit({exit_code})

sys.stdout.write('{{"status": "ok"}}\\n')
sys.exit(0)
"""
        self.mock_client_path.write_text(code, encoding="utf-8")
        self.mock_client_path.chmod(0o755)

    def _git_commit(self, message: str) -> str:
        dummy = self.test_root / "work.txt"
        content = dummy.read_text(encoding="utf-8") if dummy.exists() else ""
        dummy.write_text(content + f"Commit: {message}\n", encoding="utf-8")
        subprocess.run(["git", "add", "work.txt"], cwd=str(self.test_root), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", message], cwd=str(self.test_root), capture_output=True, check=True)
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(self.test_root), capture_output=True, text=True, check=True)
        return proc.stdout.strip()

    def _create_sample_ticket(
        self,
        ticket_filename: str,
        title: str,
        status: str = "in-progress",
        blocked_by: str = "None",
    ) -> Path:
        content = f"""# {title}

**Status:** {status}
**Blocked by:** {blocked_by}
**Context:** .scratch/unified-swarm-signal/spec.md
**Seam:** scripts/internal/adaptive_gate.py#check_unsignaled_ticket_commits
**Verification:** python3 -m unittest tests/test_adaptive_gate.py -k "TestStopGateSignalFallback"
**Guardrails:** Follow strict TDD, zero any.

## What to build:
Ticket details here.

## Acceptance Criteria
- [ ] Criterion 1
"""
        p = self.issues_dir / ticket_filename
        p.write_text(content, encoding="utf-8")
        return p

    def _create_session_anchor(self, conversation_id: str = "conv-cc-heal-test", active_phase: str = "implementation") -> Path:
        data = {
            "feature": self.feature_slug,
            "commandCenterConversationId": conversation_id,
            "createdAt": "2026-10-24T12:00:00Z",
            "activePhase": active_phase,
            "fixLoopCount": 0,
            "reviewedCommits": [],
        }
        anchor_path = self.feature_dir / "session.json"
        anchor_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return anchor_path


class TestStopGateSignalFallback(BaseStopGateTestCase):
    """
    [HEAL-01] [SYNC-01] Auto-Healing Stop Gate Signal Fallback & Macro Phase Synchronization.
    Verifies that the Antigravity Stop lifecycle gate detects unsignaled ticket commits in git HEAD,
    evaluates DAG completion status, dispatches standardized TICKET_RESOLVED_SIGNAL Key-Value blocks
    (dag_complete: false if downstream tickets remain, dag_complete: true if all tickets resolved),
    and enforces macro phase synchronization without mass status mutations on ticket files.
    """

    def test_heal_01_auto_healing_signal_fallback_downstream_remain(self) -> None:
        """
        [PRUNE-02] When an unsignaled ticket commit exists in git HEAD,
        synthetic ConnectRPC signal dispatch is decommissioned; check_unsignaled_ticket_commits
        does not invoke any client and returns healed=False.
        """
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        ticket2 = self._create_sample_ticket("02-task.md", "02: Task Two", status="ready-for-agent", blocked_by="01: Task One")
        anchor_path = self._create_session_anchor(conversation_id="conv-cc-heal-downstream")

        commit_sha = self._git_commit("feat(signal): Task One implementation (#01)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"), "Expected healed=False on pruned baseline [PRUNE-02]")
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertEqual(res.get("commit_sha"), commit_sha)
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC client must NOT be invoked [PRUNE-02]")

    def test_heal_01_auto_healing_signal_fallback_all_tickets_resolved_wakeup(self) -> None:
        """
        [PRUNE-02] When an unsignaled ticket commit exists for the final ticket in the DAG,
        synthetic ConnectRPC signal dispatch is decommissioned; check_unsignaled_ticket_commits
        does not invoke any client and returns healed=False.
        """
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        ticket2 = self._create_sample_ticket("02-task.md", "02: Task Two", status="in-progress")
        anchor_path = self._create_session_anchor(conversation_id="conv-cc-heal-final")

        commit_sha = self._git_commit("feat(signal): Task Two final (#02)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"), "Expected healed=False on pruned baseline [PRUNE-02]")
        self.assertEqual(res.get("ticket_id"), "02")
        self.assertEqual(res.get("commit_sha"), commit_sha)
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC client must NOT be invoked [PRUNE-02]")

    def test_heal_01_auto_healing_skips_when_commit_already_reviewed(self) -> None:
        """
        [HEAL-01] When git HEAD commit is already recorded in session.json reviewedCommits,
        check_unsignaled_ticket_commits detects it has already been processed and skips dispatch.
        """
        self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        commit_sha = self._git_commit("feat(scope): Task One (#01)")

        anchor_path = self._create_session_anchor(conversation_id="conv-cc-heal-skip")
        anchor_data = json.loads(anchor_path.read_text(encoding="utf-8"))
        anchor_data["reviewedCommits"] = [commit_sha]
        anchor_path.write_text(json.dumps(anchor_data, indent=2) + "\n", encoding="utf-8")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertIn("already recorded in session anchor", res.get("reason", ""))
        self.assertFalse(self.invocation_log.exists(), "No ConnectRPC invocation when already recorded")

    def test_sync_01_macro_phase_synchronization_preserves_ticket_status(self) -> None:
        """
        [SYNC-01] GIVEN a feature workflow progressing across implementation, review, audit, and PR phases,
        WHEN a phase transition occurs in the Command Center, THEN individual ticket markdown files remain
        locked at Status: resolved without mass status mutation, and activePhase in state.json reflects the active phase.
        """
        from scripts.agy_matt.phase import report_phase, start_phase
        from scripts.agy_matt.state import load_state

        t1 = self._create_sample_ticket("01-task.md", "01: Task One", status="resolved")
        t2 = self._create_sample_ticket("02-task.md", "02: Task Two", status="resolved")
        self._create_session_anchor(conversation_id="conv-cc-sync", active_phase="implementation")

        start_phase(self.feature_dir, "code-review", render=False)
        s1 = load_state(self.feature_dir)
        self.assertEqual(s1.activePhase, "code-review")
        self.assertIn("**Status:** resolved", t1.read_text(encoding="utf-8"))
        self.assertIn("**Status:** resolved", t2.read_text(encoding="utf-8"))

        report_phase(self.feature_dir, "code-review", "PASS", render=False)
        start_phase(self.feature_dir, "security-audit", render=False)
        s2 = load_state(self.feature_dir)
        self.assertEqual(s2.activePhase, "security-audit")
        self.assertIn("**Status:** resolved", t1.read_text(encoding="utf-8"))
        self.assertIn("**Status:** resolved", t2.read_text(encoding="utf-8"))

        report_phase(self.feature_dir, "security-audit", "PASS", render=False)
        start_phase(self.feature_dir, "pr", render=False)
        s3 = load_state(self.feature_dir)
        self.assertEqual(s3.activePhase, "pr")
        self.assertIn("**Status:** resolved", t1.read_text(encoding="utf-8"))
        self.assertIn("**Status:** resolved", t2.read_text(encoding="utf-8"))

    def test_sync_01_runbooks_formalize_macro_phase_synchronization(self) -> None:
        """
        [SYNC-01] Runbooks in skills/to-tickets/SKILL.md and skills/implement/SKILL.md must
        reference scenario tag [SYNC-01] and document Macro Phase Synchronization.
        """
        to_tickets = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        implement = REPO_ROOT / "skills" / "implement" / "SKILL.md"

        self.assertTrue(to_tickets.is_file())
        self.assertTrue(implement.is_file())

        to_tickets_txt = to_tickets.read_text(encoding="utf-8")
        implement_txt = implement.read_text(encoding="utf-8")

        self.assertIn("[SYNC-01]", to_tickets_txt, "skills/to-tickets/SKILL.md must reference [SYNC-01]")
        self.assertIn("[SYNC-01]", implement_txt, "skills/implement/SKILL.md must reference [SYNC-01]")
        self.assertIn("state.json", to_tickets_txt)
        self.assertIn("state.json", implement_txt)

    def test_heal_01_auto_healing_self_conversation_guard_bypasses_signal(self) -> None:
        """
        [PRUNE-02] When worker session payload provides conversationId, ConnectRPC signal dispatch
        is decommissioned and no client is invoked.
        """
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        anchor_path = self._create_session_anchor(conversation_id="conv-cc-heal-self")

        commit_sha = self._git_commit("feat(signal): Task One self-tab (#01)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            payload={"conversationId": "conv-cc-heal-self"},
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertEqual(res.get("commit_sha"), commit_sha)
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC invocation must not occur")

    def test_heal_01_auto_healing_disambiguates_conflicting_ticket_ids_across_features(self) -> None:
        """
        [PRUNE-02] When multiple features in .scratch/ have overlapping ticket numeric identifiers,
        check_unsignaled_ticket_commits identifies the active ticket without attempting ConnectRPC dispatch.
        """
        feature_a = self.test_root / ".scratch" / "feature-alpha"
        (feature_a / "issues").mkdir(parents=True, exist_ok=True)
        ticket_a = feature_a / "issues" / "01-alpha.md"
        ticket_a.write_text("# 01: Alpha Task\n\n**Status:** resolved\n", encoding="utf-8")
        anchor_a = feature_a / "session.json"
        anchor_a.write_text(json.dumps({
            "feature": "feature-alpha",
            "commandCenterConversationId": "conv-cc-alpha",
            "createdAt": "2026-10-24T12:00:00Z",
            "activePhase": "code-review",
            "fixLoopCount": 0,
            "reviewedCommits": ["abc1234"],
        }, indent=2) + "\n", encoding="utf-8")

        ticket_b = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        anchor_b = self._create_session_anchor(conversation_id="conv-cc-beta-heal")

        commit_sha = self._git_commit("feat(signal): Task One in beta feature (#01)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertFalse(self.invocation_log.exists())

    def test_heal_01_auto_healing_handles_refactor_and_test_commit_types(self) -> None:
        """
        [PRUNE-02] Conventional commit scopes with types like refactor(01): or test(01):
        are correctly parsed to identify the corresponding active ticket without signal dispatch.
        """
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-refactor-type")

        commit_sha = self._git_commit("refactor(01): clean architectural seams for ticket")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertFalse(self.invocation_log.exists())

    def test_heal_01_cli_check_unsignaled_ticket_commits_flag(self) -> None:
        """
        [PRUNE-02] Running scripts/internal/adaptive_gate.py with --check-unsignaled-ticket-commits
        outputs JSON status with exit code 0 without attempting ConnectRPC dispatch.
        """
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-cli-check")
        commit_sha = self._git_commit("feat(signal): CLI Check Task (#01)")

        gate_script = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"
        proc = subprocess.run(
            [sys.executable, str(gate_script), "--root", str(self.test_root), "--check-unsignaled-ticket-commits"],
            capture_output=True,
            text=True,
            timeout=10,
        )

        self.assertEqual(proc.returncode, 0, f"CLI exited non-zero: {proc.stderr}")
        data = json.loads(proc.stdout.strip())
        self.assertFalse(data.get("healed"))
        self.assertEqual(data.get("ticket_id"), "01")
        self.assertEqual(data.get("commit_sha"), commit_sha)
        self.assertFalse(self.invocation_log.exists())

    def test_prune_02_session_termination_performs_verification_without_synthetic_signal(self) -> None:
        """
        [PRUNE-02] GIVEN scripts/internal/adaptive_gate.py, WHEN evaluating session termination,
        THEN the gate performs local verification without attempting synthetic cross-conversation signal dispatch.
        """
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-term-verify")
        commit_sha = self._git_commit("feat(test): Task One verified (#01)")

        stdin_input = json.dumps({"terminationReason": "NO_TOOL_CALL"})
        res = run_adaptive_gate(self.test_root, stdin_input)

        self.assertEqual(res, {})
        self.assertFalse(self.invocation_log.exists(), "No synthetic signal dispatch on session termination [PRUNE-02]")

class TestStateAwareStopGateDisarm(BaseStopGateTestCase):
    """
    [DISARM-01] State-Aware Stop Gate Disarm & [ORCH-03] Coordinator Commit Authority.
    Verifies that check_unsignaled_ticket_commits actively disarms auto-healing when
    activeStage != STAGE_5_COMMIT_AND_RESOLVE, preventing premature Command Center wakeup,
    and confirms Coordinator Commit Authority is codified in skills/implement/SKILL.md.
    """

    def _create_execution_state(self, active_stage: str, ticket_id: str = "01") -> Path:
        data = {
            "ticketId": ticket_id,
            "activeStage": active_stage,
            "stages": {
                "1_preflight": "COMPLETED",
                "2_builder": "IN_PROGRESS" if active_stage == STAGE_2_BUILDER else "COMPLETED",
                "3_adaptive_review": "IN_PROGRESS" if active_stage == STAGE_3_ADAPTIVE_REVIEW else "PENDING",
                "4_double_verification": "IN_PROGRESS" if active_stage == STAGE_4_DOUBLE_VERIFY else "PENDING",
                "5_commit_and_resolve": "IN_PROGRESS" if active_stage == STAGE_5_COMMIT_AND_RESOLVE else "PENDING",
            },
            "updatedAt": "2026-10-24T12:00:00Z",
        }
        state_file = self.feature_dir / "execution-state.json"
        state_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return state_file

    def test_disarm_01_builder_stage_disarms_auto_healing(self) -> None:
        """[DISARM-01] Stop gate disarms auto-healing when activeStage is STAGE_2_BUILDER."""
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-disarm-builder")
        self._create_execution_state(active_stage=STAGE_2_BUILDER, ticket_id="01")
        self._git_commit("feat(signal): Task One slice (#01)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"), "Expected healed=False when stage is STAGE_2_BUILDER")
        self.assertTrue(res.get("disarmed"), "Expected disarmed=True")
        self.assertEqual(res.get("reason"), "Ticket execution pipeline actively in progress")
        self.assertIn("**Status:** in-progress", ticket1.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC client must not be invoked when disarmed")

    def test_disarm_01_adaptive_review_stage_disarms_auto_healing(self) -> None:
        """[DISARM-01] Stop gate disarms auto-healing when activeStage is STAGE_3_ADAPTIVE_REVIEW."""
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-disarm-review")
        self._create_execution_state(active_stage=STAGE_3_ADAPTIVE_REVIEW, ticket_id="01")
        self._git_commit("refactor(01): clean review changes")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertTrue(res.get("disarmed"))
        self.assertEqual(res.get("reason"), "Ticket execution pipeline actively in progress")
        self.assertIn("**Status:** in-progress", ticket1.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists())

    def test_disarm_01_double_verify_stage_disarms_auto_healing(self) -> None:
        """[DISARM-01] Stop gate disarms auto-healing when activeStage is STAGE_4_DOUBLE_VERIFY."""
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-disarm-verify")
        self._create_execution_state(active_stage=STAGE_4_DOUBLE_VERIFY, ticket_id="01")
        self._git_commit("feat(signal): Task One slice (#01)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertTrue(res.get("disarmed"))
        self.assertEqual(res.get("reason"), "Ticket execution pipeline actively in progress")
        self.assertIn("**Status:** in-progress", ticket1.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists())

    def test_disarm_01_commit_and_resolve_stage_permits_auto_healing(self) -> None:
        """[DISARM-01] [PRUNE-02] Stop gate checks STAGE_5_COMMIT_AND_RESOLVE and does not disarm, without synthetic signal dispatch."""
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-heal-stage5")
        self._create_execution_state(active_stage=STAGE_5_COMMIT_AND_RESOLVE, ticket_id="01")
        commit_sha = self._git_commit("feat(signal): Task One finalized (#01)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertFalse(res.get("disarmed", False))
        self.assertEqual(res.get("ticket_id"), "01")
        self.assertFalse(self.invocation_log.exists(), "ConnectRPC invocation must NOT occur [PRUNE-02]")

    def test_disarm_01_malformed_execution_state_disarms_auto_healing(self) -> None:
        """[DISARM-01] Stop gate disarms auto-healing when execution-state.json is malformed."""
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-disarm-malformed")
        state_file = self.feature_dir / "execution-state.json"
        state_file.write_text("{corrupt: json content", encoding="utf-8")
        self._git_commit("feat(signal): Task One slice (#01)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertTrue(res.get("disarmed"))
        self.assertEqual(res.get("reason"), "Ticket execution pipeline actively in progress")
        self.assertIn("**Status:** in-progress", ticket1.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists())

    def test_disarm_01_missing_active_stage_disarms_auto_healing(self) -> None:
        """[DISARM-01] Stop gate disarms auto-healing when activeStage key is missing."""
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-disarm-missing-stage")
        state_file = self.feature_dir / "execution-state.json"
        state_file.write_text(json.dumps({"ticketId": "01", "stages": {}}), encoding="utf-8")
        self._git_commit("feat(signal): Task One slice (#01)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertTrue(res.get("disarmed"))
        self.assertEqual(res.get("reason"), "Ticket execution pipeline actively in progress")
        self.assertIn("**Status:** in-progress", ticket1.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists())

    def test_disarm_01_empty_active_stage_disarms_auto_healing(self) -> None:
        """[DISARM-01] Stop gate disarms auto-healing when activeStage is empty string or whitespace."""
        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-disarm-empty-stage")
        state_file = self.feature_dir / "execution-state.json"
        state_file.write_text(json.dumps({"ticketId": "01", "activeStage": "   "}), encoding="utf-8")
        self._git_commit("feat(signal): Task One slice (#01)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertTrue(res.get("disarmed"))
        self.assertEqual(res.get("reason"), "Ticket execution pipeline actively in progress")
        self.assertIn("**Status:** in-progress", ticket1.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists())

    def test_disarm_01_multiple_feature_folders_disarms_auto_healing(self) -> None:
        """[DISARM-01] Stop gate disarms when another feature folder has an active execution pipeline."""
        other_feature = self.feature_dir.parent / "00-prior-feature"
        other_issues = other_feature / "issues"
        other_issues.mkdir(parents=True, exist_ok=True)
        other_ticket = other_issues / "01-task.md"
        other_ticket.write_text("# 01: Prior Task\n**Status:** in-progress\n", encoding="utf-8")

        ticket1 = self._create_sample_ticket("01-task.md", "01: Task One", status="in-progress")
        self._create_session_anchor(conversation_id="conv-cc-disarm-multi")
        self._create_execution_state(active_stage=STAGE_2_BUILDER, ticket_id="01")
        self._git_commit("feat(signal): Task One slice (#01)")

        res = check_unsignaled_ticket_commits(
            repo_dir=self.test_root,
            client_path=self.mock_client_path,
        )

        self.assertFalse(res.get("healed"))
        self.assertTrue(res.get("disarmed"))
        self.assertEqual(res.get("reason"), "Ticket execution pipeline actively in progress")
        self.assertIn("**Status:** in-progress", ticket1.read_text(encoding="utf-8"))
        self.assertFalse(self.invocation_log.exists())

    def test_orch_03_skills_implement_step4_and_step5_coordinator_commit_authority(self) -> None:
        """[ORCH-03] skills/implement/SKILL.md Step 4 and Step 5 codify Coordinator Commit Authority."""
        import re
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(implement_path.is_file(), "skills/implement/SKILL.md must exist")
        content = implement_path.read_text(encoding="utf-8")
        self.assertIn("[ORCH-03]", content, "skills/implement/SKILL.md must reference [ORCH-03]")
        self.assertIn("Coordinator Commit", content, "skills/implement/SKILL.md must document Coordinator Commit")
        step4_match = re.search(r"### Step 4:.*?(?=### Step 5:)", content, re.DOTALL)
        self.assertIsNotNone(step4_match, "skills/implement/SKILL.md must define Step 4")
        assert step4_match is not None
        step4_text = step4_match.group(0)
        self.assertIn("git commit -m", step4_text, "Step 4 must contain git commit -m for Coordinator Commit Authority")

    def test_fix_01_ast_no_broad_exceptions_in_state_inspection_blocks(self) -> None:
        """[FIX-01] adaptive_gate.py execution state blocks must not catch broad Exception."""
        import ast

        gate_path = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"
        self.assertTrue(gate_path.is_file(), "scripts/internal/adaptive_gate.py must exist")
        tree = ast.parse(gate_path.read_text(encoding="utf-8"))

        broad_handlers = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Try):
                code = ast.unparse(node)
                if any(x in code for x in ["execution-state", "load_execution_state", "state_file.read_text", "sf.read_text"]):
                    for handler in node.handlers:
                        if handler.type is None:
                            broad_handlers.append(f"Line {handler.lineno}: bare except:")
                        elif isinstance(handler.type, ast.Name) and handler.type.id == "Exception":
                            broad_handlers.append(f"Line {handler.lineno}: except Exception")
                        elif isinstance(handler.type, ast.Tuple):
                            names = [
                                elt.id if isinstance(elt, ast.Name) else getattr(elt, "attr", "")
                                for elt in handler.type.elts
                            ]
                            if "Exception" in names:
                                broad_handlers.append(f"Line {handler.lineno}: except (..., Exception, ...)")

        self.assertEqual(
            broad_handlers,
            [],
            f"scripts/internal/adaptive_gate.py contains broad exception handlers in execution state blocks: {broad_handlers}",
        )


class TestCommandCenterSpawnDisarm(BaseStopGateTestCase):
    """
    [DISARM-02] Command Center Spawn Disarm Protocol.
    Verifies that run_adaptive_gate disarms the Stop quality gate when:
    1. execution-state.json has activeStage in ['SPAWNED_STANDBY', 'COMMAND_CENTER_STANDBY'] or commandCenterStandby=True.
    2. .spawn_disarm token file exists in feature directory, even if active in-progress ticket has failing verification command.
    """

    def test_spawned_standby_disarms_stop_gate(self) -> None:
        """[DISARM-02] Stop gate disarms when activeStage is SPAWNED_STANDBY."""
        t_path = self._create_sample_ticket("07-task.md", "07: Task Seven", status="in-progress")
        t_path.write_text(
            t_path.read_text(encoding="utf-8").replace(
                'python3 -m unittest tests/test_adaptive_gate.py -k "TestStopGateSignalFallback"',
                'python3 -c "import sys; sys.exit(1)"',
            ),
            encoding="utf-8",
        )

        state_data = {
            "activeStage": "SPAWNED_STANDBY",
            "commandCenterStandby": True,
            "spawnedTickets": ["07"],
        }
        (self.feature_dir / "execution-state.json").write_text(json.dumps(state_data) + "\n", encoding="utf-8")

        stdin_input = json.dumps({"terminationReason": "NO_TOOL_CALL"})
        res = run_adaptive_gate(self.test_root, stdin_input)
        self.assertEqual(res, {}, "Stop gate must disarm and return {} on SPAWNED_STANDBY")

    def test_spawn_disarm_token_disarms_stop_gate(self) -> None:
        """[DISARM-02] Stop gate disarms when .spawn_disarm token file exists in feature directory."""
        t_path = self._create_sample_ticket("07-task.md", "07: Task Seven", status="in-progress")
        t_path.write_text(
            t_path.read_text(encoding="utf-8").replace(
                'python3 -m unittest tests/test_adaptive_gate.py -k "TestStopGateSignalFallback"',
                'python3 -c "import sys; sys.exit(1)"',
            ),
            encoding="utf-8",
        )

        (self.feature_dir / ".spawn_disarm").write_text(json.dumps({"commandCenterStandby": True}) + "\n", encoding="utf-8")

        stdin_input = json.dumps({"terminationReason": "NO_TOOL_CALL"})
        res = run_adaptive_gate(self.test_root, stdin_input)
        self.assertEqual(res, {}, "Stop gate must disarm and return {} when .spawn_disarm exists")



class TestNoProjectGateBypass(unittest.TestCase):
    """
    Acceptance tests for Ticket 01:
    - [GATE-NOPROJ-01]: No-Project Gate Bypass and Empty workspacePaths Guard.
    - [ERR-GATE-BOUNDARY-01]: Malformed JSON stdin, invalid workspacePaths schema, and non-existent/inaccessible target path handling.
    """

    def setUp(self) -> None:
        if resolve_target_repo is None or run_adaptive_gate is None:
            self.fail("resolve_target_repo or run_adaptive_gate could not be imported")

    def test_gate_noproj_omitted_workspace_paths_disarms(self) -> None:
        """[GATE-NOPROJ-01] Omitted workspacePaths returns None and disarms to {}."""
        payload = {"terminationReason": "NO_TOOL_CALL"}
        target = resolve_target_repo(None, payload)
        self.assertIsNone(target, "resolve_target_repo must return None when workspacePaths is omitted")

        res = run_adaptive_gate(None, json.dumps(payload))
        self.assertEqual(res, {}, "run_adaptive_gate must disarm to {} when workspacePaths is omitted")

    def test_gate_noproj_empty_workspace_paths_disarms(self) -> None:
        """[GATE-NOPROJ-01] Empty workspacePaths [] returns None and disarms to {}."""
        payload = {"terminationReason": "NO_TOOL_CALL", "workspacePaths": []}
        target = resolve_target_repo(None, payload)
        self.assertIsNone(target, "resolve_target_repo must return None when workspacePaths is empty list")

        res = run_adaptive_gate(None, json.dumps(payload))
        self.assertEqual(res, {}, "run_adaptive_gate must disarm to {} when workspacePaths is empty list")

    def test_gate_noproj_blank_or_whitespace_workspace_paths_disarms(self) -> None:
        """[GATE-NOPROJ-01] Blank or whitespace workspacePaths returns None and disarms to {}."""
        for blank_path in ["", "   ", "\t\n  "]:
            payload = {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [blank_path]}
            target = resolve_target_repo(None, payload)
            self.assertIsNone(target, f"resolve_target_repo must return None for blank path {blank_path!r}")

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res, {}, f"run_adaptive_gate must disarm to {{}} for blank path {blank_path!r}")

    def test_err_boundary_non_list_workspace_paths_schema(self) -> None:
        """[ERR-GATE-BOUNDARY-01] Non-list workspacePaths schema fails safe to None and {}."""
        non_list_values = [
            "/tmp/foo",
            123,
            None,
            {},
            True,
            3.14,
        ]
        for val in non_list_values:
            payload = {"terminationReason": "NO_TOOL_CALL", "workspacePaths": val}
            target = resolve_target_repo(None, payload)
            self.assertIsNone(target, f"resolve_target_repo must return None for non-list schema {val!r}")

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res, {}, f"run_adaptive_gate must disarm to {{}} for non-list schema {val!r}")

    def test_err_boundary_non_string_elements_no_coercion(self) -> None:
        """[ERR-GATE-BOUNDARY-01] Non-string elements in workspacePaths must not be coerced via str()."""
        non_string_elements = [
            [None],
            [123],
            [{}],
            [[]],
            [True],
            [False],
        ]
        for elem_list in non_string_elements:
            payload = {"terminationReason": "NO_TOOL_CALL", "workspacePaths": elem_list}
            target = resolve_target_repo(None, payload)
            self.assertIsNone(target, f"Non-string element {elem_list!r} must not be coerced via str()")

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res, {}, f"Non-string element {elem_list!r} must disarm to {{}}")

    def test_err_boundary_malformed_json_fails_safe(self) -> None:
        """[ERR-GATE-BOUNDARY-01] Malformed JSON fails safe without raising unhandled exceptions."""
        malformed_inputs = [
            "",
            "   ",
            "{",
            "not a json",
            "null",
            "123",
            '{"terminationReason":',
        ]
        for bad_input in malformed_inputs:
            res = run_adaptive_gate(None, bad_input)
            self.assertEqual(res, {}, f"Malformed input {bad_input!r} must fail safe to {{}}")

    def test_err_boundary_non_existent_target_path(self) -> None:
        """[ERR-GATE-BOUNDARY-01] Non-existent target directory fails safe to None and {}."""
        payload = {
            "terminationReason": "NO_TOOL_CALL",
            "workspacePaths": ["/path/does/not/exist/ever/agy_matt_test_12345"],
        }
        target = resolve_target_repo(None, payload)
        self.assertIsNone(target, "Non-existent path must resolve to None")

        res = run_adaptive_gate(None, json.dumps(payload))
        self.assertEqual(res, {}, "Non-existent path must disarm to {}")

    def test_err_boundary_regular_file_target(self) -> None:
        """[ERR-GATE-BOUNDARY-01] Target pointing to regular file fails safe to None and {}."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "regular_file.txt"
            file_path.write_text("hello world\n", encoding="utf-8")

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(file_path)],
            }
            target = resolve_target_repo(None, payload)
            self.assertIsNone(target, "Regular file target must resolve to None")

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res, {}, "Regular file target must disarm to {}")

    def test_err_boundary_dangling_symlink_target(self) -> None:
        """[ERR-GATE-BOUNDARY-01] Target pointing to dangling symlink fails safe to None and {}."""
        with tempfile.TemporaryDirectory() as tmpdir:
            dangling = Path(tmpdir) / "dangling_link"
            dangling.symlink_to(Path(tmpdir) / "does_not_exist")

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(dangling)],
            }
            target = resolve_target_repo(None, payload)
            self.assertIsNone(target, "Dangling symlink target must resolve to None")

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res, {}, "Dangling symlink target must disarm to {}")

    def test_err_boundary_permission_revoked_directory(self) -> None:
        """[ERR-GATE-BOUNDARY-01] Target pointing to permission-revoked (chmod 000) dir fails safe."""
        with tempfile.TemporaryDirectory() as tmpdir:
            unreadable = Path(tmpdir) / "unreadable_dir"
            unreadable.mkdir()
            try:
                os.chmod(unreadable, 0)
                payload = {
                    "terminationReason": "NO_TOOL_CALL",
                    "workspacePaths": [str(unreadable)],
                }
                target = resolve_target_repo(None, payload)
                self.assertIsNone(target, "Permission-revoked directory must resolve to None")

                res = run_adaptive_gate(None, json.dumps(payload))
                self.assertEqual(res, {}, "Permission-revoked directory must disarm to {}")
            finally:
                os.chmod(unreadable, 0o755)

    def test_valid_project_workspace_preserved(self) -> None:
        """Active project workspace in workspacePaths resolves to directory without disarming."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir).resolve()
            (tmppath / "CONSTRAINTS.md").write_text("# Constraints\n")
            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(tmppath)],
            }
            target = resolve_target_repo(None, payload)
            self.assertEqual(target, tmppath, "Valid workspace directory must resolve to target path")

    def test_explicit_root_cli_preserved(self) -> None:
        """Explicit repo_dir (--root) argument is preserved regardless of payload."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir).resolve()
            target = resolve_target_repo(tmppath, {})
            self.assertEqual(target, tmppath, "Explicit repo_dir must resolve to target path")


class TestPluginSelfTargetGuard(unittest.TestCase):
    """
    Acceptance tests for Ticket 03:
    - [GATE-SELF-01]: Defense-in-depth Plugin Self-Target Guard disarms on global and workspace plugin install paths.
    - [GATE-DEV-01]: Active source repository development, real project workspaces, and explicit --root CLI invocations execute Tier 1-4 normally.
    """

    def setUp(self) -> None:
        if resolve_target_repo is None or run_adaptive_gate is None:
            self.fail("resolve_target_repo or run_adaptive_gate could not be imported")

    def test_gate_self_global_plugin_physical_dir_disarms(self) -> None:
        """[GATE-SELF-01] Target in ~/.gemini/config/plugins/agy-matt disarms to None and {}."""
        with tempfile.TemporaryDirectory() as tmpdir:
            plugin_dir = Path(tmpdir) / ".gemini" / "config" / "plugins" / "agy-matt"
            plugin_dir.mkdir(parents=True)
            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(plugin_dir)],
            }
            target = resolve_target_repo(None, payload)
            self.assertIsNone(target, "Global installed plugin directory must resolve to None")

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res, {}, "Global installed plugin directory must disarm to {}")

    def test_gate_self_project_plugin_physical_dir_disarms(self) -> None:
        """[GATE-SELF-01] Target in <project>/.agents/plugins/agy-matt disarms to None and {}."""
        with tempfile.TemporaryDirectory() as tmpdir:
            plugin_dir = Path(tmpdir) / "consumer-repo" / ".agents" / "plugins" / "agy-matt"
            plugin_dir.mkdir(parents=True)
            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(plugin_dir)],
            }
            target = resolve_target_repo(None, payload)
            self.assertIsNone(target, "Project-level installed plugin directory must resolve to None")

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res, {}, "Project-level installed plugin directory must disarm to {}")

    def test_gate_self_symlink_inside_plugin_root_pointing_to_source_checkout_disarms(self) -> None:
        """[GATE-SELF-01] Symlink inside plugin install root pointing to external source checkout disarms."""
        with tempfile.TemporaryDirectory() as tmpdir:
            source_checkout = Path(tmpdir) / "source-checkout"
            source_checkout.mkdir()
            plugin_parent = Path(tmpdir) / ".gemini" / "config" / "plugins"
            plugin_parent.mkdir(parents=True)
            plugin_symlink = plugin_parent / "agy-matt"
            plugin_symlink.symlink_to(source_checkout)

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(plugin_symlink)],
            }
            target = resolve_target_repo(None, payload)
            self.assertIsNone(
                target,
                "Symlink whose normalized path is inside plugin install root must resolve to None",
            )

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(
                res,
                {},
                "Symlink whose normalized path is inside plugin install root must disarm to {}",
            )

    def test_gate_self_external_symlink_pointing_to_plugin_root_disarms(self) -> None:
        """[GATE-SELF-01] External symlink pointing into plugin install root disarms."""
        with tempfile.TemporaryDirectory() as tmpdir:
            real_plugin = Path(tmpdir) / ".gemini" / "config" / "plugins" / "agy-matt"
            real_plugin.mkdir(parents=True)
            external_symlink = Path(tmpdir) / "external-link"
            external_symlink.symlink_to(real_plugin)

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(external_symlink)],
            }
            target = resolve_target_repo(None, payload)
            self.assertIsNone(
                target,
                "External symlink resolving to plugin install root must resolve to None",
            )

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(
                res,
                {},
                "External symlink resolving to plugin install root must disarm to {}",
            )

    def test_gate_self_repo_root_inside_plugin_dir_disarms(self) -> None:
        """[GATE-SELF-01] Matching REPO_ROOT when REPO_ROOT resides in plugin install root disarms."""
        from scripts.internal import adaptive_gate as ag_mod

        with tempfile.TemporaryDirectory() as tmpdir:
            plugin_root = Path(tmpdir) / ".agents" / "plugins" / "agy-matt"
            plugin_root.mkdir(parents=True)
            external_symlink = Path(tmpdir) / "worktree-symlink"
            external_symlink.symlink_to(plugin_root)

            original_repo_root = ag_mod.REPO_ROOT
            try:
                ag_mod.REPO_ROOT = plugin_root.resolve()
                payload = {
                    "terminationReason": "NO_TOOL_CALL",
                    "workspacePaths": [str(external_symlink)],
                }
                target = resolve_target_repo(None, payload)
                self.assertIsNone(
                    target,
                    "Target matching REPO_ROOT when REPO_ROOT is in plugin root must resolve to None",
                )

                res = run_adaptive_gate(None, json.dumps(payload))
                self.assertEqual(
                    res,
                    {},
                    "Target matching REPO_ROOT when REPO_ROOT is in plugin root must disarm to {}",
                )
            finally:
                ag_mod.REPO_ROOT = original_repo_root

    def test_gate_self_check_unsignaled_ticket_commits_disarms(self) -> None:
        """[GATE-SELF-01] check_unsignaled_ticket_commits disarms cleanly when target is plugin directory."""
        if check_unsignaled_ticket_commits is None:
            self.skipTest("check_unsignaled_ticket_commits is unavailable")

        with tempfile.TemporaryDirectory() as tmpdir:
            plugin_dir = Path(tmpdir) / ".gemini" / "config" / "plugins" / "agy-matt"
            plugin_dir.mkdir(parents=True)
            payload: Dict[str, Any] = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(plugin_dir)],
            }
            res = check_unsignaled_ticket_commits(None, payload)
            self.assertEqual(
                res,
                {"healed": False, "disarmed": True, "reason": "No target repository resolved"},
            )

    def test_gate_dev_active_source_checkout_outside_plugin_root_preserved(self) -> None:
        """[GATE-DEV-01] Active agy-matt source repository outside plugin roots is preserved and not disarmed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            dev_root = Path(tmpdir) / "agy-matt-source"
            dev_root.mkdir()
            scripts_dir = dev_root / "scripts"
            scripts_dir.mkdir(parents=True)
            (scripts_dir / "adaptive-gate.sh").write_text("#!/bin/bash\nexit 0\n")
            (dev_root / "plugin.json").write_text(json.dumps({"name": "agy-matt"}))
            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(dev_root)],
            }
            target = resolve_target_repo(None, payload)
            self.assertEqual(target, dev_root.resolve(), "Active dev source checkout must not resolve to None")

    def test_gate_dev_consumer_project_workspace_preserved(self) -> None:
        """[GATE-DEV-01] Consumer project workspace with plugin inside .agents/plugins is preserved."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project_dir = Path(tmpdir) / "consumer-app"
            plugin_dir = project_dir / ".agents" / "plugins" / "agy-matt"
            plugin_dir.mkdir(parents=True)

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(project_dir)],
            }
            target = resolve_target_repo(None, payload)
            self.assertEqual(
                target,
                project_dir.resolve(),
                "Consumer project root must resolve to project path, not None",
            )

    def test_gate_dev_explicit_root_cli_preserved(self) -> None:
        """[GATE-DEV-01] Explicit repo_dir (--root) override is preserved even if in plugin root."""
        with tempfile.TemporaryDirectory() as tmpdir:
            plugin_dir = Path(tmpdir) / ".gemini" / "config" / "plugins" / "agy-matt"
            plugin_dir.mkdir(parents=True)

            target = resolve_target_repo(plugin_dir, {})
            self.assertEqual(
                target,
                plugin_dir.resolve(),
                "Explicit repo_dir CLI override must be preserved",
            )


class TestIdempotentDisarmAndCliAlignment(unittest.TestCase):
    """
    Acceptance tests for Ticket 05 / Scenario [EDGE-GATE-IDEMP-01]:
    - Repeated hook runs without --root carrying empty workspacePaths disarm idempotently with zero mutations.
    - Repeated hook runs pointing to installed plugin directory disarm idempotently with zero mutations.
    - Repeated check_unsignaled_ticket_commits returns {"healed": False, "disarmed": True, ...} with zero mutations.
    - Subdirectory CLI entrypoint with piped stdin without --root returns {} repeatedly with zero mutations.
    - Manual sys.stdin.isatty() CLI invocation without --root disarms to {} with zero mutations.
    - Manual sys.stdin.isatty() CLI invocation with --root preserves explicit repository resolution.
    - CLI --handle-stop without --root disarms to {"healed": False, "disarmed": True, ...} with zero mutations.
    - CLI --handle-stop with --root preserves explicit repository resolution.
    """

    def test_edge_gate_idemp_repeated_hook_runs_empty_workspace_paths(self) -> None:
        """[EDGE-GATE-IDEMP-01] Repeated hook invocations with empty workspacePaths return {} with zero mutations."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            payload_str = json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": []})

            for _ in range(3):
                res = run_adaptive_gate(None, payload_str)
                self.assertEqual(res, {}, "Disarmed hook invocation must return empty dict {}")
                self.assertEqual(list(tmppath.glob(".pending_signal_*.json")), [])
                self.assertFalse((tmppath / ".scratch").exists())

    def test_edge_gate_idemp_repeated_hook_runs_self_targeted_plugin_dir(self) -> None:
        """[EDGE-GATE-IDEMP-01] Repeated hook invocations for installed plugin dir return {} with zero mutations."""
        with tempfile.TemporaryDirectory() as tmpdir:
            plugin_dir = Path(tmpdir) / ".gemini" / "config" / "plugins" / "agy-matt"
            plugin_dir.mkdir(parents=True)
            payload_str = json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(plugin_dir)]})

            for _ in range(3):
                res = run_adaptive_gate(None, payload_str)
                self.assertEqual(res, {}, "Self-targeted hook invocation must disarm to {}")
                self.assertEqual(list(plugin_dir.glob(".pending_signal_*.json")), [])
                self.assertFalse((plugin_dir / ".scratch").exists())

    def test_edge_gate_idemp_repeated_check_unsignaled_ticket_commits_disarm(self) -> None:
        """[EDGE-GATE-IDEMP-01] Repeated check_unsignaled_ticket_commits returns disarmed status with zero mutations."""
        if check_unsignaled_ticket_commits is None:
            self.skipTest("check_unsignaled_ticket_commits unavailable")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            plugin_dir = tmppath / ".gemini" / "config" / "plugins" / "agy-matt"
            plugin_dir.mkdir(parents=True)

            expected = {"healed": False, "disarmed": True, "reason": "No target repository resolved"}

            # Sequential calls without repo_dir and empty workspacePaths
            for _ in range(3):
                res = check_unsignaled_ticket_commits(None, {"workspacePaths": []})
                self.assertEqual(res, expected)
                self.assertEqual(list(tmppath.glob(".pending_signal_*.json")), [])
                self.assertFalse((tmppath / ".scratch").exists())

            # Sequential calls with self-targeted plugin directory
            for _ in range(3):
                res = check_unsignaled_ticket_commits(None, {"workspacePaths": [str(plugin_dir)]})
                self.assertEqual(res, expected)
                self.assertEqual(list(plugin_dir.glob(".pending_signal_*.json")), [])
                self.assertFalse((plugin_dir / ".scratch").exists())

    def test_edge_gate_idemp_piped_stdin_from_subdirectory_without_root(self) -> None:
        """[EDGE-GATE-IDEMP-01] Piped stdin from git subdirectory without --root disarms to {} repeatedly with zero mutations."""
        cli_path = REPO_ROOT / "scripts" / "adaptive-gate.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            subprocess.run(["git", "init"], cwd=str(tmppath), capture_output=True, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(tmppath), check=True)
            subprocess.run(["git", "config", "user.name", "Test Bot"], cwd=str(tmppath), check=True)

            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            fail_sh.write_text("#!/bin/bash\necho 'Fail' >&2\nexit 1\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            sub_dir = tmppath / "packages" / "submodule"
            sub_dir.mkdir(parents=True)

            for _ in range(3):
                proc = subprocess.run(
                    [str(cli_path)],
                    input='{"terminationReason": "NO_TOOL_CALL"}',
                    text=True,
                    capture_output=True,
                    cwd=str(sub_dir),
                )
                self.assertEqual(proc.returncode, 0)
                self.assertEqual(proc.stdout.strip(), "{}")
                self.assertEqual(list(tmppath.glob(".pending_signal_*.json")), [])
                self.assertEqual(list(sub_dir.glob(".pending_signal_*.json")), [])
                self.assertFalse((tmppath / ".scratch").exists())
                self.assertFalse((sub_dir / ".scratch").exists())

    def test_edge_gate_idemp_tty_invocation_without_root_disarms(self) -> None:
        """[EDGE-GATE-IDEMP-01] Manual sys.stdin.isatty() CLI invocation without --root disarms to {} with zero mutations."""
        import pty
        gate_script = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            for _ in range(2):
                master, slave = pty.openpty()
                try:
                    proc = subprocess.run(
                        [sys.executable, str(gate_script)],
                        stdin=slave,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        cwd=str(tmppath),
                        timeout=10,
                    )
                finally:
                    os.close(slave)
                    os.close(master)

                self.assertEqual(proc.returncode, 0)
                self.assertEqual(proc.stdout.strip(), "{}")
                self.assertEqual(list(tmppath.glob(".pending_signal_*.json")), [])
                self.assertFalse((tmppath / ".scratch").exists())

    def test_edge_gate_idemp_tty_invocation_with_explicit_root_preserves_resolution(self) -> None:
        """[EDGE-GATE-IDEMP-01] sys.stdin.isatty() CLI invocation with --root preserves explicit repository resolution."""
        import pty
        gate_script = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            fail_sh.write_text("#!/bin/bash\necho 'Verification from root' >&2\nexit 1\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            sub_dir = tmppath / "packages" / "sub"
            sub_dir.mkdir(parents=True)

            master, slave = pty.openpty()
            try:
                proc = subprocess.run(
                    [sys.executable, str(gate_script), "--root", str(tmppath)],
                    stdin=slave,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    cwd=str(sub_dir),
                    timeout=10,
                )
            finally:
                os.close(slave)
                os.close(master)

            self.assertEqual(proc.returncode, 0)
            data = json.loads(proc.stdout.strip())
            self.assertEqual(data.get("decision"), "continue")
            self.assertIn("Verification from root", data.get("reason", ""))

    def test_edge_gate_idemp_handle_stop_without_root_disarms(self) -> None:
        """[EDGE-GATE-IDEMP-01] adaptive_gate.py --handle-stop without --root disarms with zero mutations."""
        import pty
        gate_script = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)

            # Test 1: with TTY stdin
            master, slave = pty.openpty()
            try:
                proc = subprocess.run(
                    [sys.executable, str(gate_script), "--handle-stop"],
                    stdin=slave,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    cwd=str(tmppath),
                    timeout=10,
                )
            finally:
                os.close(slave)
                os.close(master)

            self.assertEqual(proc.returncode, 0)
            data = json.loads(proc.stdout.strip())
            self.assertFalse(data.get("healed"))
            self.assertTrue(data.get("disarmed"))
            self.assertEqual(list(tmppath.glob(".pending_signal_*.json")), [])
            self.assertFalse((tmppath / ".scratch").exists())

            # Test 2: with piped stdin carrying empty workspacePaths
            proc_pipe = subprocess.run(
                [sys.executable, str(gate_script), "--handle-stop"],
                input='{"terminationReason": "NO_TOOL_CALL", "workspacePaths": []}',
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=str(tmppath),
                timeout=10,
            )
            self.assertEqual(proc_pipe.returncode, 0)
            data_pipe = json.loads(proc_pipe.stdout.strip())
            self.assertFalse(data_pipe.get("healed"))
            self.assertTrue(data_pipe.get("disarmed"))
            self.assertEqual(list(tmppath.glob(".pending_signal_*.json")), [])
            self.assertFalse((tmppath / ".scratch").exists())

    def test_edge_gate_idemp_handle_stop_with_explicit_root_preserves_resolution(self) -> None:
        """[EDGE-GATE-IDEMP-01] adaptive_gate.py --handle-stop --root <path> preserves explicit repository resolution."""
        gate_script = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            subprocess.run(["git", "init"], cwd=str(tmppath), capture_output=True, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(tmppath), check=True)
            subprocess.run(["git", "config", "user.name", "Test Bot"], cwd=str(tmppath), check=True)

            feat_dir = tmppath / ".scratch" / "feature-test"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            ticket_file = issues_dir / "01-test.md"
            ticket_file.write_text("# 01: Test Task\n**Status:** in-progress\n")

            (tmppath / "foo.txt").write_text("hello")
            subprocess.run(["git", "add", "."], cwd=str(tmppath), check=True)
            subprocess.run(["git", "commit", "-m", "feat(test): task (#01)"], cwd=str(tmppath), check=True)

            sub_dir = tmppath / "packages" / "sub"
            sub_dir.mkdir(parents=True)

            proc = subprocess.run(
                [sys.executable, str(gate_script), "--handle-stop", "--root", str(tmppath)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=str(sub_dir),
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0)
            data = json.loads(proc.stdout.strip())
            self.assertEqual(data.get("ticket_id"), "01")
            self.assertFalse(data.get("disarmed", False))

    def test_edge_gate_idemp_handle_stop_with_piped_workspace_paths_preserves_resolution(self) -> None:
        """[EDGE-GATE-IDEMP-01] adaptive_gate.py --handle-stop with piped workspacePaths preserves repo resolution."""
        gate_script = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            subprocess.run(["git", "init"], cwd=str(tmppath), capture_output=True, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(tmppath), check=True)
            subprocess.run(["git", "config", "user.name", "Test Bot"], cwd=str(tmppath), check=True)

            feat_dir = tmppath / ".scratch" / "feature-piped"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            ticket_file = issues_dir / "02-test.md"
            ticket_file.write_text("# 02: Piped Task\n**Status:** in-progress\n")

            (tmppath / "bar.txt").write_text("hello")
            (tmppath / "CONSTRAINTS.md").write_text("# Constraints\n")
            subprocess.run(["git", "add", "."], cwd=str(tmppath), check=True)
            subprocess.run(["git", "commit", "-m", "feat(test): task (#02)"], cwd=str(tmppath), check=True)

            sub_dir = tmppath / "packages" / "sub"
            sub_dir.mkdir(parents=True)

            # Invocation without --root, but with valid workspacePaths in piped stdin
            proc = subprocess.run(
                [sys.executable, str(gate_script), "--handle-stop"],
                input=json.dumps({"workspacePaths": [str(tmppath)]}),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=str(sub_dir),
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0)
            data = json.loads(proc.stdout.strip())
            self.assertEqual(data.get("ticket_id"), "02")
            self.assertFalse(data.get("disarmed", False))


class TestWorkspaceQualification(unittest.TestCase):
    """
    Acceptance tests for Ticket 04:
    - [GATE-QUAL-01]: Qualified candidate workspace with at least one marker resolves and executes normally.
    - [GATE-UNQUAL-01]: Unqualified foreign project workspace lacking all 3 markers returns None and disarms to {}.
    - [ERR-GATE-UNQUAL-BOUNDARY-01]: Corrupted marker file or unreadable directory fails safe without uncaught exceptions.
    - [EDGE-GATE-QUAL-OVERRIDE-01]: Explicit --root CLI override bypasses qualification heuristic.
    - [ERR-GATE-FOREIGN-PLUGIN-01]: Foreign plugin or non-agy-matt plugin.json is rejected.
    - [EDGE-GATE-SYMLINK-TRAILING-01]: Candidate path with trailing slashes or symlinks resolves and qualifies deterministically.
    """

    def setUp(self) -> None:
        if is_qualified_workspace is None:
            self.fail("is_qualified_workspace could not be imported from scripts.internal.adaptive_gate")
        if resolve_target_repo is None or run_adaptive_gate is None:
            self.fail("resolve_target_repo or run_adaptive_gate could not be imported")

    def test_workspace_qualification_marker1_source_repo(self) -> None:
        """[GATE-QUAL-01] Marker 1: agy-matt source checkout (adaptive-gate.sh + plugin.json with name: agy-matt)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_path = Path(tmpdir).resolve()
            scripts_dir = repo_path / "scripts"
            scripts_dir.mkdir(parents=True)
            (scripts_dir / "adaptive-gate.sh").write_text("#!/bin/bash\nexit 0\n")
            (repo_path / "plugin.json").write_text(json.dumps({"name": "agy-matt", "version": "1.0.0"}))

            self.assertTrue(is_qualified_workspace(repo_path))

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(repo_path)],
            }
            target = resolve_target_repo(None, payload)
            self.assertEqual(target, repo_path)

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res, {})

    def test_workspace_qualification_marker2_workspace_plugin(self) -> None:
        """[GATE-QUAL-01] Marker 2: project containing .agents/plugins/agy-matt/."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_path = Path(tmpdir).resolve()
            plugin_dir = repo_path / ".agents" / "plugins" / "agy-matt"
            plugin_dir.mkdir(parents=True)

            self.assertTrue(is_qualified_workspace(repo_path))

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(repo_path)],
            }
            target = resolve_target_repo(None, payload)
            self.assertEqual(target, repo_path)

    def test_workspace_qualification_marker3_constraints_md(self) -> None:
        """[GATE-QUAL-01] Marker 3a: project containing readable CONSTRAINTS.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_path = Path(tmpdir).resolve()
            (repo_path / "CONSTRAINTS.md").write_text("# Project Constraints\n* Rule 1\n")

            self.assertTrue(is_qualified_workspace(repo_path))

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(repo_path)],
            }
            target = resolve_target_repo(None, payload)
            self.assertEqual(target, repo_path)

    def test_workspace_qualification_marker3_matt_gate_json(self) -> None:
        """[GATE-QUAL-01] Marker 3b: project containing valid .agents/matt-gate.json."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_path = Path(tmpdir).resolve()
            agents_dir = repo_path / ".agents"
            agents_dir.mkdir(parents=True)
            (agents_dir / "matt-gate.json").write_text(json.dumps({"command": "echo test"}))

            self.assertTrue(is_qualified_workspace(repo_path))

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(repo_path)],
            }
            target = resolve_target_repo(None, payload)
            self.assertEqual(target, repo_path)

    def test_workspace_qualification_unqualified_foreign_project_disarms(self) -> None:
        """[GATE-UNQUAL-01] Foreign project lacking all 3 markers with failing verification disarms to {} and exits 0."""
        with tempfile.TemporaryDirectory() as tmpdir:
            foreign_dir = Path(tmpdir).resolve()
            scripts_dir = foreign_dir / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            fail_sh.write_text("#!/bin/bash\necho 'foreign build failure' >&2\nexit 1\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            self.assertFalse(is_qualified_workspace(foreign_dir))

            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(foreign_dir)],
            }
            target = resolve_target_repo(None, payload)
            self.assertIsNone(target, "resolve_target_repo must return None for unqualified foreign project")

            res = run_adaptive_gate(None, json.dumps(payload))
            self.assertEqual(res, {}, "run_adaptive_gate must disarm immediately to {} without running failing checks")

    def test_workspace_qualification_corrupted_marker_fails_safe(self) -> None:
        """[ERR-GATE-UNQUAL-BOUNDARY-01] Corrupted marker files and unreadable directories fail safe without exceptions."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir).resolve()

            # Corrupted plugin.json
            corrupt_plugin_dir = base_dir / "corrupt_plugin"
            corrupt_plugin_dir.mkdir()
            (corrupt_plugin_dir / "scripts").mkdir()
            (corrupt_plugin_dir / "scripts" / "adaptive-gate.sh").write_text("#!/bin/bash\n")
            (corrupt_plugin_dir / "plugin.json").write_text("NOT_VALID_JSON{:::}")

            self.assertFalse(is_qualified_workspace(corrupt_plugin_dir))
            target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(corrupt_plugin_dir)]})
            self.assertIsNone(target)

            # Corrupted matt-gate.json
            corrupt_gate_dir = base_dir / "corrupt_gate"
            (corrupt_gate_dir / ".agents").mkdir(parents=True)
            (corrupt_gate_dir / ".agents" / "matt-gate.json").write_text("{malformed json")

            self.assertFalse(is_qualified_workspace(corrupt_gate_dir))
            target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(corrupt_gate_dir)]})
            self.assertIsNone(target)

            # Unreadable CONSTRAINTS.md (chmod 000)
            unreadable_dir = base_dir / "unreadable_constraints"
            unreadable_dir.mkdir()
            constraints_file = unreadable_dir / "CONSTRAINTS.md"
            constraints_file.write_text("# Hidden")
            try:
                constraints_file.chmod(000)
                if not os.access(constraints_file, os.R_OK):
                    self.assertFalse(is_qualified_workspace(unreadable_dir))
                    target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(unreadable_dir)]})
                    self.assertIsNone(target)
            finally:
                constraints_file.chmod(stat.S_IRUSR | stat.S_IWUSR)

    def test_workspace_qualification_explicit_root_cli_override(self) -> None:
        """[EDGE-GATE-QUAL-OVERRIDE-01] Explicit --root CLI override bypasses qualification heuristic."""
        with tempfile.TemporaryDirectory() as tmpdir:
            foreign_dir = Path(tmpdir).resolve()
            scripts_dir = foreign_dir / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            fail_sh.write_text("#!/bin/bash\necho 'explicit failure' >&2\nexit 1\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            # Qualification check should report False for this bare foreign dir
            self.assertFalse(is_qualified_workspace(foreign_dir))

            # But explicit repo_dir passes through
            target = resolve_target_repo(foreign_dir, {})
            self.assertEqual(target, foreign_dir)

            # And run_adaptive_gate evaluates the check rather than disarming
            res = run_adaptive_gate(foreign_dir, json.dumps({"terminationReason": "NO_TOOL_CALL"}))
            self.assertEqual(res.get("decision"), "continue")
            self.assertIn("explicit failure", str(res.get("reason", "")))

    def test_explicit_root_bypasses_qualification_heuristic(self) -> None:
        """[EDGE-GATE-QUAL-OVERRIDE-01] Explicit --root CLI override bypasses qualification heuristic and runs checks."""
        if resolve_target_repo is None or run_adaptive_gate is None:
            self.fail("resolve_target_repo or run_adaptive_gate could not be imported")

        with tempfile.TemporaryDirectory() as tmpdir:
            foreign_dir = Path(tmpdir).resolve()
            scripts_dir = foreign_dir / "scripts"
            scripts_dir.mkdir(parents=True)
            fail_sh = scripts_dir / "verify-build.sh"
            fail_sh.write_text("#!/bin/bash\necho 'explicit failure' >&2\nexit 1\n")
            fail_sh.chmod(fail_sh.stat().st_mode | stat.S_IEXEC)

            # Qualification check must report False for unqualified foreign dir
            self.assertFalse(is_qualified_workspace(foreign_dir))

            # Both Path and str representations of explicit repo_dir pass through
            target_path = resolve_target_repo(foreign_dir, {})
            self.assertEqual(target_path, foreign_dir)
            target_str = resolve_target_repo(str(foreign_dir), {})
            self.assertEqual(target_str, foreign_dir)

            # run_adaptive_gate evaluates the check rather than disarming to {}
            res = run_adaptive_gate(foreign_dir, json.dumps({"terminationReason": "NO_TOOL_CALL"}))
            self.assertEqual(res.get("decision"), "continue")
            self.assertIn("explicit failure", str(res.get("reason", "")))

            # CLI execution via adaptive_gate.py --root <foreign_dir> respects root and executes verification
            gate_py = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"
            proc = subprocess.run(
                [sys.executable, str(gate_py), "--root", str(foreign_dir)],
                input=json.dumps({"terminationReason": "NO_TOOL_CALL"}),
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0)
            cli_data = json.loads(proc.stdout)
            self.assertEqual(cli_data.get("decision"), "continue")
            self.assertIn("explicit failure", cli_data.get("reason", ""))

    def test_explicit_root_symlink_and_trailing_slash_canonicalization(self) -> None:
        """[EDGE-GATE-SYMLINK-TRAILING-01] Trailing slashes and symlinks canonicalize and evaluate deterministically."""
        if resolve_target_repo is None or run_adaptive_gate is None:
            self.fail("resolve_target_repo or run_adaptive_gate could not be imported")

        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir).resolve()
            real_project = base_dir / "real_project"
            real_project.mkdir()
            (real_project / "CONSTRAINTS.md").write_text("# Real Project Constraints\n")

            symlink_project = base_dir / "symlink_project"
            symlink_project.symlink_to(real_project)

            # 1. Trailing slashes in workspacePaths[0] (single and multiple)
            target_trailing1 = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [f"{real_project}/"]})
            self.assertEqual(target_trailing1, real_project)
            target_trailing2 = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [f"{real_project}///"]})
            self.assertEqual(target_trailing2, real_project)

            # 2. Symlink in workspacePaths[0] (with and without trailing slash)
            target_symlink = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(symlink_project)]})
            self.assertEqual(target_symlink, real_project)
            target_symlink_slash = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [f"{symlink_project}/"]})
            self.assertEqual(target_symlink_slash, real_project)

            # 3. is_qualified_workspace evaluates canonical target
            self.assertTrue(is_qualified_workspace(f"{real_project}/"))
            self.assertTrue(is_qualified_workspace(str(symlink_project)))
            self.assertTrue(is_qualified_workspace(symlink_project))

            # 4. Symlink to unqualified directory is rejected by marker detection
            unqualified_dir = base_dir / "unqualified"
            unqualified_dir.mkdir()
            symlink_unqualified = base_dir / "symlink_unqualified"
            symlink_unqualified.symlink_to(unqualified_dir)

            self.assertFalse(is_qualified_workspace(symlink_unqualified))
            self.assertFalse(is_qualified_workspace(f"{symlink_unqualified}/"))
            target_unqual = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(symlink_unqualified)]})
            self.assertIsNone(target_unqual)

            # 5. Explicit repo_dir with symlinks and trailing slashes resolves to canonical target
            target_repo_trailing = resolve_target_repo(f"{real_project}/", {})
            self.assertEqual(target_repo_trailing, real_project)
            target_repo_symlink = resolve_target_repo(symlink_project, {})
            self.assertEqual(target_repo_symlink, real_project)
            target_repo_symlink_str = resolve_target_repo(str(symlink_project), {})
            self.assertEqual(target_repo_symlink_str, real_project)

    def test_explicit_root_empty_or_whitespace_returns_none(self) -> None:
        """[EDGE-GATE-QUAL-OVERRIDE-01] Empty or whitespace explicit repo_dir returns None instead of resolving to cwd."""
        if resolve_target_repo is None:
            self.fail("resolve_target_repo could not be imported")

        self.assertIsNone(resolve_target_repo("", {}))
        self.assertIsNone(resolve_target_repo("   ", {}))
        self.assertIsNone(resolve_target_repo("\t\n", {}))

    def test_workspace_qualification_foreign_plugin_rejected(self) -> None:
        """[ERR-GATE-FOREIGN-PLUGIN-01] Foreign plugin with non-agy-matt plugin.json is rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            foreign_plugin = Path(tmpdir).resolve()
            scripts_dir = foreign_plugin / "scripts"
            scripts_dir.mkdir(parents=True)
            (scripts_dir / "adaptive-gate.sh").write_text("#!/bin/bash\nexit 0\n")
            (foreign_plugin / "plugin.json").write_text(json.dumps({"name": "other-vendor-plugin"}))

            self.assertFalse(is_qualified_workspace(foreign_plugin))
            target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(foreign_plugin)]})
            self.assertIsNone(target)

    def test_workspace_qualification_trailing_slash_and_symlink_resolves(self) -> None:
        """[EDGE-GATE-SYMLINK-TRAILING-01] Trailing slashes and symlinks resolve and qualify deterministically."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir).resolve()
            real_project = base_dir / "real_project"
            real_project.mkdir()
            (real_project / "CONSTRAINTS.md").write_text("# Real Project Constraints\n")

            symlink_project = base_dir / "symlink_project"
            symlink_project.symlink_to(real_project)

            # Test trailing slash
            target_trailing = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [f"{real_project}/"]})
            self.assertEqual(target_trailing, real_project)

            # Test symlink
            target_symlink = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(symlink_project)]})
            self.assertEqual(target_symlink, real_project)

    def test_unqualified_marker_corrupted_json(self) -> None:
        """[ERR-GATE-UNQUAL-BOUNDARY-01] Corrupted JSON in plugin.json or matt-gate.json fails safe."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir).resolve()

            # Corrupted plugin.json (invalid JSON syntax)
            corrupt_plugin_syntax = base_dir / "corrupt_plugin_syntax"
            corrupt_plugin_syntax.mkdir()
            (corrupt_plugin_syntax / "scripts").mkdir()
            (corrupt_plugin_syntax / "scripts" / "adaptive-gate.sh").write_text("#!/bin/bash\nexit 0\n")
            (corrupt_plugin_syntax / "plugin.json").write_text("{malformed: json:::not_valid")

            self.assertFalse(is_qualified_workspace(corrupt_plugin_syntax))
            target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(corrupt_plugin_syntax)]})
            self.assertIsNone(target)
            res = run_adaptive_gate(None, json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(corrupt_plugin_syntax)]}))
            self.assertEqual(res, {})

            # Corrupted plugin.json (non-dict JSON e.g. list, string, number)
            for non_dict_val in [["agy-matt"], "agy-matt", 42, None]:
                non_dict_dir = base_dir / f"plugin_non_dict_{type(non_dict_val).__name__}"
                non_dict_dir.mkdir()
                (non_dict_dir / "scripts").mkdir()
                (non_dict_dir / "scripts" / "adaptive-gate.sh").write_text("#!/bin/bash\nexit 0\n")
                (non_dict_dir / "plugin.json").write_text(json.dumps(non_dict_val))

                self.assertFalse(is_qualified_workspace(non_dict_dir))
                target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(non_dict_dir)]})
                self.assertIsNone(target)

            # Corrupted matt-gate.json (invalid JSON syntax)
            corrupt_gate_syntax = base_dir / "corrupt_gate_syntax"
            (corrupt_gate_syntax / ".agents").mkdir(parents=True)
            (corrupt_gate_syntax / ".agents" / "matt-gate.json").write_text("NOT_JSON{{{")

            self.assertFalse(is_qualified_workspace(corrupt_gate_syntax))
            target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(corrupt_gate_syntax)]})
            self.assertIsNone(target)
            res = run_adaptive_gate(None, json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(corrupt_gate_syntax)]}))
            self.assertEqual(res, {})

            # Corrupted matt-gate.json (non-dict JSON)
            for non_dict_gate in [["command"], "echo 1", 100]:
                non_dict_gate_dir = base_dir / f"gate_non_dict_{type(non_dict_gate).__name__}"
                (non_dict_gate_dir / ".agents").mkdir(parents=True)
                (non_dict_gate_dir / ".agents" / "matt-gate.json").write_text(json.dumps(non_dict_gate))

                self.assertFalse(is_qualified_workspace(non_dict_gate_dir))
                target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(non_dict_gate_dir)]})
                self.assertIsNone(target)

    def test_unqualified_marker_unreadable_file_and_permission_denied(self) -> None:
        """[ERR-GATE-UNQUAL-BOUNDARY-01] Permission-denied files or directory traversal fail safe without exceptions."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir).resolve()

            # Unreadable CONSTRAINTS.md (chmod 000)
            unreadable_constraints_dir = base_dir / "unreadable_constraints"
            unreadable_constraints_dir.mkdir()
            cf = unreadable_constraints_dir / "CONSTRAINTS.md"
            cf.write_text("# Sensitive Constraints")
            try:
                cf.chmod(0)
                if not os.access(cf, os.R_OK):
                    self.assertFalse(is_qualified_workspace(unreadable_constraints_dir))
                    target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(unreadable_constraints_dir)]})
                    self.assertIsNone(target)
                    res = run_adaptive_gate(None, json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(unreadable_constraints_dir)]}))
                    self.assertEqual(res, {})
            finally:
                cf.chmod(stat.S_IRUSR | stat.S_IWUSR)

            # Unreadable plugin.json (chmod 000)
            unreadable_plugin_dir = base_dir / "unreadable_plugin"
            unreadable_plugin_dir.mkdir()
            (unreadable_plugin_dir / "scripts").mkdir()
            (unreadable_plugin_dir / "scripts" / "adaptive-gate.sh").write_text("#!/bin/bash\nexit 0\n")
            pf = unreadable_plugin_dir / "plugin.json"
            pf.write_text(json.dumps({"name": "agy-matt"}))
            try:
                pf.chmod(0)
                if not os.access(pf, os.R_OK):
                    self.assertFalse(is_qualified_workspace(unreadable_plugin_dir))
                    target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(unreadable_plugin_dir)]})
                    self.assertIsNone(target)
            finally:
                pf.chmod(stat.S_IRUSR | stat.S_IWUSR)

            # Unreadable .agents/matt-gate.json (chmod 000)
            unreadable_gate_dir = base_dir / "unreadable_gate"
            (unreadable_gate_dir / ".agents").mkdir(parents=True)
            gf = unreadable_gate_dir / ".agents" / "matt-gate.json"
            gf.write_text(json.dumps({"command": "echo test"}))
            try:
                gf.chmod(0)
                if not os.access(gf, os.R_OK):
                    self.assertFalse(is_qualified_workspace(unreadable_gate_dir))
                    target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(unreadable_gate_dir)]})
                    self.assertIsNone(target)
            finally:
                gf.chmod(stat.S_IRUSR | stat.S_IWUSR)

            # Unreadable directory traversal (candidate workspace directory chmod 000)
            unreadable_workspace = base_dir / "unreadable_ws"
            unreadable_workspace.mkdir()
            (unreadable_workspace / "CONSTRAINTS.md").write_text("# Rule")
            try:
                unreadable_workspace.chmod(0)
                if not os.access(unreadable_workspace, os.R_OK | os.X_OK):
                    self.assertFalse(is_qualified_workspace(unreadable_workspace))
                    target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(unreadable_workspace)]})
                    self.assertIsNone(target)
                    res = run_adaptive_gate(None, json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(unreadable_workspace)]}))
                    self.assertEqual(res, {})
            finally:
                unreadable_workspace.chmod(stat.S_IRWXU)

    def test_unqualified_marker_foreign_plugin_rejected(self) -> None:
        """[ERR-GATE-FOREIGN-PLUGIN-01] Foreign plugin with non-agy-matt plugin.json evaluates Marker 1 to false."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir).resolve()

            # Name is third-party-plugin
            foreign_plugin1 = base_dir / "foreign1"
            foreign_plugin1.mkdir()
            (foreign_plugin1 / "scripts").mkdir()
            (foreign_plugin1 / "scripts" / "adaptive-gate.sh").write_text("#!/bin/bash\nexit 0\n")
            (foreign_plugin1 / "plugin.json").write_text(json.dumps({"name": "third-party-plugin"}))

            self.assertFalse(is_qualified_workspace(foreign_plugin1))
            target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(foreign_plugin1)]})
            self.assertIsNone(target)
            res = run_adaptive_gate(None, json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(foreign_plugin1)]}))
            self.assertEqual(res, {})

            # Name is empty string
            foreign_plugin2 = base_dir / "foreign2"
            foreign_plugin2.mkdir()
            (foreign_plugin2 / "scripts").mkdir()
            (foreign_plugin2 / "scripts" / "adaptive-gate.sh").write_text("#!/bin/bash\nexit 0\n")
            (foreign_plugin2 / "plugin.json").write_text(json.dumps({"name": ""}))

            self.assertFalse(is_qualified_workspace(foreign_plugin2))
            target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(foreign_plugin2)]})
            self.assertIsNone(target)

            # Name key is completely missing
            foreign_plugin3 = base_dir / "foreign3"
            foreign_plugin3.mkdir()
            (foreign_plugin3 / "scripts").mkdir()
            (foreign_plugin3 / "scripts" / "adaptive-gate.sh").write_text("#!/bin/bash\nexit 0\n")
            (foreign_plugin3 / "plugin.json").write_text(json.dumps({"description": "no name declared"}))

            self.assertFalse(is_qualified_workspace(foreign_plugin3))
            target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(foreign_plugin3)]})
            self.assertIsNone(target)

    def test_unqualified_marker_missing_plugin_json(self) -> None:
        """[ERR-GATE-FOREIGN-PLUGIN-01] Workspace with adaptive-gate.sh but lacking plugin.json evaluates Marker 1 to false."""
        with tempfile.TemporaryDirectory() as tmpdir:
            no_plugin = Path(tmpdir).resolve()
            (no_plugin / "scripts").mkdir()
            (no_plugin / "scripts" / "adaptive-gate.sh").write_text("#!/bin/bash\nexit 0\n")

            self.assertFalse(is_qualified_workspace(no_plugin))
            target = resolve_target_repo(None, {"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(no_plugin)]})
            self.assertIsNone(target)
            res = run_adaptive_gate(None, json.dumps({"terminationReason": "NO_TOOL_CALL", "workspacePaths": [str(no_plugin)]}))
            self.assertEqual(res, {})

    def test_unqualified_marker_none_and_invalid_types(self) -> None:
        """[ERR-GATE-UNQUAL-BOUNDARY-01] Passing None, non-path, or non-existent path returns False without crashing."""
        self.assertFalse(is_qualified_workspace(None))
        self.assertFalse(is_qualified_workspace(12345))  # type: ignore[arg-type]
        self.assertFalse(is_qualified_workspace(""))
        self.assertFalse(is_qualified_workspace(Path("/non/existent/path/for/workspace/qualification")))

    def test_anchor_rule_01_ignores_midline_status_prose_and_matches_anchored_metadata(self) -> None:
        """[ANCHOR-RULE-01] Mid-line prose mentioning Status: in-progress must not trigger active-ticket detection."""
        from scripts.internal.adaptive_gate import _discover_active_ticket_verification, _find_active_ticket

        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir).resolve()
            issues_dir = repo / ".scratch" / "demo-feat" / "issues"
            issues_dir.mkdir(parents=True)
            (repo / "run_check.py").write_text("print('ok')\n", encoding="utf-8")

            # Ticket 01 has ready-for-agent metadata and only mentions Status: in-progress mid-line in prose
            (issues_dir / "01-prose-only.md").write_text(
                "# 01: Prose Mention\n"
                "**Status:** ready-for-agent\n"
                "**Verification:** `python3 run_check.py`\n\n"
                "Note: Do not treat prose saying Status: in-progress or **Status:** in-progress as active.\n",
                encoding="utf-8",
            )
            self.assertIsNone(_discover_active_ticket_verification(repo))
            fdir, tid = _find_active_ticket([repo / ".scratch" / "demo-feat"], "feat: unrelated commit", "main")
            self.assertIsNone(fdir)
            self.assertIsNone(tid)

            # Ticket 02 has start-of-line Status: in-progress metadata -> must be detected
            (issues_dir / "02-anchored-active.md").write_text(
                "# 02: Anchored Active\n"
                "- **Status:** in-progress\n"
                "**Verification:** `python3 run_check.py`\n",
                encoding="utf-8",
            )
            self.assertEqual(_discover_active_ticket_verification(repo), "python3 run_check.py")
            fdir2, tid2 = _find_active_ticket([repo / ".scratch" / "demo-feat"], "feat: anchored active work", "main")
            self.assertEqual(fdir2, repo / ".scratch" / "demo-feat")
            self.assertEqual(tid2, "02")


if __name__ == "__main__":
    unittest.main()




