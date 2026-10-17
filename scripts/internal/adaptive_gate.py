#!/usr/bin/env python3
"""
scripts/internal/adaptive_gate.py
Zero-dependency Adaptive Quality Gate Engine for Antigravity Stop hooks.

Evaluates an unyielding 4-tier cascade priority:
- Tier 1: Explicit project verification script (./scripts/verify-build.sh or ./scripts/verify-plugin-integrity.sh)
- Tier 2: Declarative project configuration (.agents/matt-gate.json)
- Tier 3: Toolchain heuristics (tsconfig.json, package.json, Cargo.toml, go.mod, pytest.ini/pyproject.toml)
- Tier 4: Graceful fallback ({}) guaranteeing zero false-positive blocks.

Filters terminationReason so quality gates only execute on natural turn completions (NO_TOOL_CALL),
and bypasses immediately on USER_CANCELED or ERROR.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, Optional, Tuple

DEFAULT_TIMEOUT = 180


def is_monorepo(repo_dir: Path) -> bool:
    """Detect whether repo uses monorepo workspace tooling."""
    if (repo_dir / "pnpm-workspace.yaml").is_file():
        return True
    if (repo_dir / "turbo.json").is_file():
        return True
    if (repo_dir / "lerna.json").is_file():
        return True
    pkg_file = repo_dir / "package.json"
    if pkg_file.is_file():
        try:
            pkg_data = json.loads(pkg_file.read_text(encoding="utf-8"))
            if isinstance(pkg_data, dict) and "workspaces" in pkg_data:
                return True
        except Exception:
            pass
    return False


def is_schema_modified(repo_dir: Path) -> bool:
    """Check if database schema files (e.g. Prisma) exist and are modified/uncommitted."""
    schema_prisma = repo_dir / "prisma" / "schema.prisma"
    root_prisma = repo_dir / "schema.prisma"
    if not schema_prisma.is_file() and not root_prisma.is_file():
        return False

    # Check git status if in a git repository
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain", "--", "prisma/schema.prisma", "schema.prisma"],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0:
            return bool(proc.stdout.strip())
    except Exception:
        pass

    # If git check is unavailable or fails (e.g. non-git directory), default to True when schema exists
    return True


def get_package_test_runner(repo_dir: Path, require_test_script: bool = False) -> Optional[str]:
    """Resolve test runner command for package.json projects."""
    pkg_file = repo_dir / "package.json"
    if not pkg_file.is_file():
        return None

    if require_test_script:
        try:
            pkg_data = json.loads(pkg_file.read_text(encoding="utf-8"))
            if not isinstance(pkg_data, dict):
                return None
            scripts = pkg_data.get("scripts", {})
            if not isinstance(scripts, dict):
                return None
            test_val = str(scripts.get("test", "")).strip()
            if not test_val or "no test specified" in test_val:
                return None
        except Exception:
            return None

    if (repo_dir / "pnpm-workspace.yaml").is_file() or (repo_dir / "pnpm-lock.yaml").is_file():
        return "pnpm test"
    if (repo_dir / "bun.lockb").is_file() or (repo_dir / "bun.lock").is_file():
        return "bun test"
    return "npm test"


def parse_hook_input(raw_input: str) -> Dict[str, Any]:
    """Parse JSON payload received on stdin from Antigravity lifecycle hooks."""
    if not raw_input or not raw_input.strip():
        return {}
    try:
        data = json.loads(raw_input)
        if isinstance(data, dict):
            return data
        return {}
    except Exception:
        return {}


def should_bypass(payload: Dict[str, Any]) -> bool:
    """
    Check if the hook check should be bypassed.
    Enforces quality checks exclusively on natural turn completions (NO_TOOL_CALL).
    Bypasses when terminationReason is USER_CANCELED, ERROR, or any non-natural reason.
    """
    reason = payload.get("terminationReason")
    return reason != "NO_TOOL_CALL"


def resolve_verification_runner(repo_dir: Path) -> Tuple[Optional[str], int]:
    """
    Resolve the verification command and timeout using the 4-tier cascade:
    Tier 1: Explicit scripts (./scripts/verify-build.sh, ./scripts/verify-plugin-integrity.sh)
    Tier 2: Declarative config (.agents/matt-gate.json)
    Tier 3: Toolchain manifests (tsconfig, package.json, Cargo.toml, go.mod, pytest)
    Tier 4: None (Graceful fallback)
    """
    # Tier 1: Explicit project verification scripts
    scripts_dir = repo_dir / "scripts"
    verify_build = scripts_dir / "verify-build.sh"
    if verify_build.is_file():
        return "./scripts/verify-build.sh", DEFAULT_TIMEOUT

    verify_plugin = scripts_dir / "verify-plugin-integrity.sh"
    if verify_plugin.is_file():
        return "./scripts/verify-plugin-integrity.sh", DEFAULT_TIMEOUT

    # Tier 2: Declarative project configuration (.agents/matt-gate.json)
    config_file = repo_dir / ".agents" / "matt-gate.json"
    if config_file.is_file():
        try:
            config_data = json.loads(config_file.read_text(encoding="utf-8"))
            if isinstance(config_data, dict):
                if config_data.get("enabled") is False:
                    return None, DEFAULT_TIMEOUT
                command = config_data.get("command")
                if isinstance(command, str) and command.strip():
                    timeout = config_data.get("timeout", DEFAULT_TIMEOUT)
                    try:
                        timeout = int(timeout)
                        if timeout <= 0:
                            timeout = DEFAULT_TIMEOUT
                    except (ValueError, TypeError):
                        timeout = DEFAULT_TIMEOUT
                    return command.strip(), timeout
        except Exception:
            pass

    # Tier 3: Toolchain heuristics
    monorepo = is_monorepo(repo_dir)
    schema_modified = is_schema_modified(repo_dir)
    has_tsconfig = (repo_dir / "tsconfig.json").is_file()
    has_package = (repo_dir / "package.json").is_file()

    # 1. TypeScript and/or Monorepo / Node ecosystem
    if has_tsconfig or monorepo or has_package:
        steps = []
        if schema_modified:
            steps.append("npx prisma generate")

        if has_tsconfig:
            steps.append("tsc -b" if monorepo else "tsc --noEmit")
            test_cmd = get_package_test_runner(repo_dir, require_test_script=True)
            if test_cmd:
                steps.append(test_cmd)
        elif monorepo:
            test_cmd = get_package_test_runner(repo_dir, require_test_script=False)
            if not test_cmd:
                test_cmd = "pnpm test" if (repo_dir / "pnpm-workspace.yaml").is_file() else "npm test"
            steps.append(test_cmd)
        elif has_package:
            test_cmd = get_package_test_runner(repo_dir, require_test_script=False)
            if test_cmd:
                steps.append(test_cmd)

        if steps:
            return " && ".join(steps), DEFAULT_TIMEOUT

    # 2. Rust
    if (repo_dir / "Cargo.toml").is_file():
        return "cargo test --quiet", DEFAULT_TIMEOUT

    # 3. Go
    if (repo_dir / "go.mod").is_file():
        return "go test ./...", DEFAULT_TIMEOUT

    # 4. Python
    if (repo_dir / "pytest.ini").is_file() or (repo_dir / "pyproject.toml").is_file():
        return "pytest", DEFAULT_TIMEOUT

    # Tier 4: Graceful fallback
    return None, DEFAULT_TIMEOUT


def format_gate_response(decision: Optional[str] = None, reason: Optional[str] = None) -> str:
    """Format standard protojson response for Antigravity Stop hooks."""
    if decision == "continue" and reason:
        return json.dumps({"decision": "continue", "reason": reason})
    return "{}"


def run_adaptive_gate(repo_dir: Path, stdin_text: str) -> Dict[str, Any]:
    """
    Execute the adaptive gate against the specified repository directory.
    Returns dictionary payload conforming to Stop hook schema:
    - {} on pass or bypass
    - {"decision": "continue", "reason": "..."} on failure or timeout
    """
    payload = parse_hook_input(stdin_text)
    if should_bypass(payload):
        return {}

    cmd, timeout = resolve_verification_runner(repo_dir)
    if not cmd:
        return {}

    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(repo_dir),
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        if proc.returncode == 0:
            return {}

        output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        output = output.strip()
        if len(output) > 4000:
            output = output[:2000] + "\n...[truncated]...\n" + output[-2000:]

        reason = f"Adaptive Quality Gate: Command '{cmd}' failed with exit code {proc.returncode}."
        if output:
            reason += f"\n{output}"
        return {"decision": "continue", "reason": reason}

    except subprocess.TimeoutExpired:
        return {
            "decision": "continue",
            "reason": f"Adaptive Quality Gate: Command '{cmd}' timed out after {timeout}s.",
        }
    except Exception as e:
        return {
            "decision": "continue",
            "reason": f"Adaptive Quality Gate: Command '{cmd}' failed to execute: {e}",
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Antigravity Adaptive Quality Gate")
    parser.add_argument("--root", type=str, default=None, help="Repository root path")
    args, _ = parser.parse_known_args()

    repo_dir = Path(args.root).resolve() if args.root else Path.cwd().resolve()

    stdin_text = ""
    try:
        if sys.stdin.isatty():
            # In interactive terminal manual invocation, default to NO_TOOL_CALL to run the gate
            stdin_text = json.dumps({"terminationReason": "NO_TOOL_CALL"})
        else:
            stdin_text = sys.stdin.read()
    except Exception:
        stdin_text = ""

    result = run_adaptive_gate(repo_dir, stdin_text)
    print(format_gate_response(result.get("decision"), result.get("reason")))
    sys.exit(0)


if __name__ == "__main__":
    main()
