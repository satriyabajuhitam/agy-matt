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

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

try:
    from scripts.internal.adaptive_gate import (
        DEFAULT_TIMEOUT,
        format_gate_response,
        parse_hook_input,
        resolve_verification_runner,
        run_adaptive_gate,
        should_bypass,
    )
except ImportError:
    DEFAULT_TIMEOUT = 60
    format_gate_response = None
    parse_hook_input = None
    resolve_verification_runner = None
    run_adaptive_gate = None
    should_bypass = None


class TestAdaptiveGateUnit(unittest.TestCase):
    def setUp(self):
        if parse_hook_input is None or resolve_verification_runner is None:
            self.fail("scripts.internal.adaptive_gate could not be imported (RED phase)")

    def test_termination_reason_filtering(self):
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

    def test_tier1_explicit_scripts(self):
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

    def test_tier2_declarative_config(self):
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

    def test_tier3_toolchain_heuristics(self):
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

    def test_default_timeout_is_180(self):
        self.assertEqual(DEFAULT_TIMEOUT, 180)

    def test_tier3_monorepo_composite_typecheck(self):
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

    def test_tier3_schema_generation_chaining(self):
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

    def test_tier3_package_test_runner_chaining_with_tsconfig(self):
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

    def test_tier4_graceful_fallback(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            cmd, _ = resolve_verification_runner(tmppath)
            self.assertIsNone(cmd)

            # run_adaptive_gate on unrecognized repo must return {}
            result = run_adaptive_gate(tmppath, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(result, {})

    def test_bypass_execution(self):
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

    def test_successful_command_execution(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            pass_sh = scripts_dir / "verify-build.sh"
            pass_sh.write_text("#!/bin/bash\necho 'All checks passed'\nexit 0\n")
            pass_sh.chmod(pass_sh.stat().st_mode | stat.S_IEXEC)

            result = run_adaptive_gate(tmppath, '{"terminationReason": "NO_TOOL_CALL"}')
            self.assertEqual(result, {})

    def test_failing_command_execution(self):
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

    def test_timeout_command_execution(self):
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


    def test_large_output_truncation(self):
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

    def test_format_gate_response_helper(self):
        self.assertEqual(format_gate_response("continue", "test reason"), '{"decision": "continue", "reason": "test reason"}')
        self.assertEqual(format_gate_response("other", "test reason"), "{}")
        self.assertEqual(format_gate_response(None, None), "{}")


class TestAdaptiveGateCLI(unittest.TestCase):
    def test_cli_entrypoint_with_stdin(self):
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

    def test_cli_entrypoint_with_no_tool_call_in_empty_dir(self):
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

    def test_cli_entrypoint_with_failing_command(self):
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

    def test_cli_entrypoint_error_reason(self):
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

    def test_cli_entrypoint_from_subdirectory(self):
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

            proc = subprocess.run(
                [str(cli_path)],
                input='{"terminationReason": "NO_TOOL_CALL"}',
                text=True,
                capture_output=True,
                cwd=str(sub_dir),
            )
            self.assertEqual(proc.returncode, 0)
            data = json.loads(proc.stdout.strip())
            self.assertEqual(data.get("decision"), "continue")
            self.assertIn("Verification from root", data.get("reason", ""))


if __name__ == "__main__":
    unittest.main()


