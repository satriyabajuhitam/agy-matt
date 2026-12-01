#!/usr/bin/env python3
"""scripts/internal/verify_architecture_workspace.py — Architecture Workspace Contract validator (< 400 lines)."""

from __future__ import annotations

import argparse
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import errno
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import TypedDict

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
ROUTE_BROWNFIELD_DELTA = "brownfield_delta"
ROUTE_GREENFIELD_SPEC = "greenfield_spec"
ROUTE_STANDALONE_IMPLEMENT = "standalone_implement"


@dataclass(frozen=True)
class DownstreamRouteRecommendation:
    route_type: str
    command: str
    starter_prompt: str
    domain_slug: str | None
    suggested_glossary_terms: list[str]
    rationale: str


class WorkspaceLockData(TypedDict, total=False):
    pid: int
    timestamp: float
    created_at: str
    module_slug: str
    ttl_seconds: float


class WorkspaceConcurrencyResult(TypedDict, total=False):
    locked: bool
    active: bool
    lock_file: Path
    stale_reclaimed: bool
    owned_by_current: bool
    pid: int | None


class WorkspaceInitResult(TypedDict):
    workspace: Path
    proposals: Path
    critiques: Path
    debate_matrix: Path
    migration_assessment: Path
    report_html: Path
    lock_file: Path
    evicted_files: list[Path]


class ArchitectureWorkspaceError(RuntimeError, ValueError):
    def __init__(self, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class ArchitectureWorkspaceResult(tuple[bool, list[str]]):
    is_valid: bool
    errors: list[str]
    workspace: Path | None
    proposals_dir: Path | None
    critiques_dir: Path | None

    def __new__(
        cls, is_valid: bool, errors: list[str], workspace: Path | None = None,
        proposals_dir: Path | None = None, critiques_dir: Path | None = None,
    ) -> ArchitectureWorkspaceResult:
        inst = super().__new__(cls, (is_valid, errors))
        inst.is_valid, inst.errors, inst.workspace, inst.proposals_dir, inst.critiques_dir = (
            is_valid, errors, workspace, proposals_dir, critiques_dir
        )
        return inst


@dataclass
class DoubleVerificationResult:
    is_valid: bool
    exit_code: int
    tier1_passed: bool
    tier2_passed: bool
    tier3_passed: bool
    errors: list[str]
    report_path: Path | None = None
    lean_summary: str = ""


def validate_module_slug(module_slug: str) -> str:
    cleaned = module_slug.strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or ".." in cleaned or not SLUG_PATTERN.match(cleaned):
        raise ArchitectureWorkspaceError(f"Invalid module slug '{module_slug}'. Must be lowercase kebab-case without traversal.")
    return cleaned


def get_architecture_workspace_dir(repo_root: Path | str, module_slug: str, base_dir: Path | None = None) -> Path:
    cleaned_slug = validate_module_slug(module_slug)
    return (Path(base_dir).resolve() / cleaned_slug).resolve() if base_dir is not None else (Path(repo_root).resolve() / ".scratch" / "architecture" / cleaned_slug).resolve()


def is_process_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError as err:
        return err.errno == errno.EPERM


def get_workspace_lock_path(repo_root: Path | str, module_slug: str, base_dir: Path | None = None) -> Path:
    return get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir) / ".lock"


def validate_workspace_concurrency(
    repo_root: Path | str, module_slug: str, base_dir: Path | None = None,
    current_pid: int | None = None, lock_timeout_seconds: float = 3600.0, reclaim_stale: bool = True,
) -> WorkspaceConcurrencyResult:
    cleaned_slug = validate_module_slug(module_slug)
    lock_path = get_workspace_lock_path(repo_root, cleaned_slug, base_dir=base_dir)
    if not lock_path.is_file():
        return {"locked": False, "active": False, "lock_file": lock_path, "stale_reclaimed": False}
    try:
        raw_text = lock_path.read_text(encoding="utf-8")
        lock_data: WorkspaceLockData = json.loads(raw_text) if raw_text.strip() else {}
    except (OSError, json.JSONDecodeError):
        lock_data = {}

    lock_pid, lock_ts = lock_data.get("pid"), lock_data.get("timestamp")
    lock_ttl = float(lock_data.get("ttl_seconds", lock_timeout_seconds))
    this_pid = os.getpid() if current_pid is None else current_pid
    if lock_pid is not None and lock_pid == this_pid:
        return {"locked": True, "active": True, "owned_by_current": True, "lock_file": lock_path, "pid": lock_pid, "stale_reclaimed": False}

    pid_active = is_process_running(lock_pid) if isinstance(lock_pid, int) else False
    unexpired = isinstance(lock_ts, (int, float)) and (time.time() - float(lock_ts)) < lock_ttl
    if not unexpired and isinstance(lock_data.get("created_at"), str):
        try:
            unexpired = (datetime.now(timezone.utc) - datetime.fromisoformat(lock_data["created_at"])).total_seconds() < lock_ttl
        except (ValueError, TypeError):
            unexpired = False
    if pid_active or unexpired:
        raise ArchitectureWorkspaceError(f"Concurrency conflict: active swarm for '{cleaned_slug}' (PID {lock_pid}) [ERR-DISK-03].")
    if reclaim_stale:
        lock_path.unlink(missing_ok=True)
        return {"locked": False, "active": False, "lock_file": lock_path, "stale_reclaimed": True}
    return {"locked": True, "active": False, "lock_file": lock_path, "stale_reclaimed": False}


def acquire_workspace_lock(
    repo_root: Path | str, module_slug: str, base_dir: Path | None = None,
    ttl_seconds: float = 3600.0, current_pid: int | None = None,
) -> Path:
    cleaned_slug = validate_module_slug(module_slug)
    ws_dir = get_architecture_workspace_dir(repo_root, cleaned_slug, base_dir=base_dir)
    ws_dir.mkdir(parents=True, exist_ok=True)
    lock_path = ws_dir / ".lock"
    this_pid = os.getpid() if current_pid is None else current_pid
    validate_workspace_concurrency(repo_root, cleaned_slug, base_dir=base_dir, current_pid=this_pid, lock_timeout_seconds=ttl_seconds)
    payload = {"pid": this_pid, "timestamp": time.time(), "created_at": datetime.now(timezone.utc).isoformat(), "module_slug": cleaned_slug, "ttl_seconds": ttl_seconds}
    temp_lock = ws_dir / f".lock.tmp.{os.getpid()}.{time.time_ns()}"
    try:
        temp_lock.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temp_lock.replace(lock_path)
    except OSError as exc:
        temp_lock.unlink(missing_ok=True)
        raise ArchitectureWorkspaceError(f"Failed to write workspace lock '{lock_path}': {exc}") from exc
    return lock_path


def release_workspace_lock(repo_root: Path | str, module_slug: str, base_dir: Path | None = None) -> bool:
    lock_path = get_workspace_lock_path(repo_root, validate_module_slug(module_slug), base_dir=base_dir)
    if lock_path.is_file():
        lock_path.unlink(missing_ok=True)
        return True
    return False


@contextmanager
def workspace_lock(
    repo_root: Path | str, module_slug: str, base_dir: Path | None = None,
    ttl_seconds: float = 3600.0, current_pid: int | None = None,
) -> Generator[Path, None, None]:
    lock_path = acquire_workspace_lock(repo_root, module_slug, base_dir=base_dir, ttl_seconds=ttl_seconds, current_pid=current_pid)
    try:
        yield lock_path
    finally:
        release_workspace_lock(repo_root, module_slug, base_dir=base_dir)


def evict_stale_workspace(repo_root: Path | str, module_slug: str, base_dir: Path | None = None) -> list[Path]:
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    if not ws_dir.is_dir():
        return []
    evicted: list[Path] = []
    for sub in (ws_dir / "proposals", ws_dir / "critiques"):
        if sub.is_dir():
            for child in sub.iterdir():
                if child.is_file():
                    child.unlink()
                    evicted.append(child)
    for child in ws_dir.iterdir():
        if child.is_file() and child.name != ".lock" and not child.name.startswith(".lock.tmp"):
            child.unlink()
            evicted.append(child)
    return evicted


def init_architecture_workspace(
    repo_root: Path | str, module_slug: str, base_dir: Path | None = None,
    evict_stale: bool = True, acquire_lock: bool = False, current_pid: int | None = None,
) -> WorkspaceInitResult:
    cleaned_slug = validate_module_slug(module_slug)
    ws_dir = get_architecture_workspace_dir(repo_root, cleaned_slug, base_dir=base_dir)
    validate_workspace_concurrency(repo_root, cleaned_slug, base_dir=base_dir, current_pid=current_pid)
    evicted_files = evict_stale_workspace(repo_root, cleaned_slug, base_dir=base_dir) if (evict_stale and ws_dir.is_dir()) else []
    (ws_dir / "proposals").mkdir(parents=True, exist_ok=True)
    (ws_dir / "critiques").mkdir(parents=True, exist_ok=True)
    lock_file = acquire_workspace_lock(repo_root, cleaned_slug, base_dir=base_dir, current_pid=current_pid) if acquire_lock else (ws_dir / ".lock")
    return {
        "workspace": ws_dir, "proposals": ws_dir / "proposals", "critiques": ws_dir / "critiques",
        "debate_matrix": ws_dir / "debate-matrix.md", "migration_assessment": ws_dir / "migration-assessment.md",
        "report_html": ws_dir / "report.html", "lock_file": lock_file, "evicted_files": evicted_files,
    }


def validate_workspace_paths(repo_root: Path | str, module_slug: str, paths: Sequence[Path | str], base_dir: Path | None = None) -> bool:
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    for item in paths:
        path = Path(item).resolve()
        if not path.is_relative_to(ws_dir):
            raise ArchitectureWorkspaceError(f"Prohibited outside write '{path}'; must reside within '{ws_dir}' [DISK-01].")
    return True


def validate_workspace_contract(
    repo_root: Path | str, module_slug: str, paths_or_artifacts: Sequence[Path | str] | None = None, base_dir: Path | None = None,
) -> ArchitectureWorkspaceResult:
    errors: list[str] = []
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    proposals_dir, critiques_dir = ws_dir / "proposals", ws_dir / "critiques"
    for label, d in (("Workspace", ws_dir), ("Proposals subdirectory", proposals_dir), ("Critiques subdirectory", critiques_dir)):
        if not d.is_dir():
            errors.append(f"{label} does not exist: {d}")
    if paths_or_artifacts is not None:
        for item in paths_or_artifacts:
            if not Path(item).resolve().is_relative_to(ws_dir):
                errors.append(f"Prohibited outside artifact: {item}")
    return ArchitectureWorkspaceResult(not errors, errors, ws_dir if ws_dir.is_dir() else None, proposals_dir if proposals_dir.is_dir() else None, critiques_dir if critiques_dir.is_dir() else None)


def write_workspace_artifact(
    repo_root: Path | str, module_slug: str, relative_path: Path | str, content: str, base_dir: Path | None = None,
) -> Path:
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    target = (ws_dir / relative_path).resolve()
    if not target.is_relative_to(ws_dir):
        raise ArchitectureWorkspaceError(f"Path traversal detected in '{relative_path}'.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def check_typescript_syntax(ts_code: str) -> tuple[bool, str | None]:
    cleaned = re.sub(r"/\*.*?\*/", "", ts_code, flags=re.DOTALL)
    cleaned = re.sub(r"//.*$", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`', '""', cleaned)
    stack: list[str] = []
    pairs = {"{": "}", "(": ")", "[": "]"}
    for ch in cleaned:
        if ch in pairs:
            stack.append(ch)
        elif ch in pairs.values():
            if not stack or pairs[stack.pop()] != ch:
                return False, f"Mismatched or unexpected bracket '{ch}'"
    return (False, f"Unclosed bracket '{stack[-1]}'") if stack else (True, None)


def verify_tier1_artifacts(repo_root: Path | str, module_slug: str, base_dir: Path | None = None) -> tuple[bool, list[str]]:
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    if not ws_dir.is_dir():
        return False, [f"[ERR-GATE-02] Workspace directory does not exist: {ws_dir}"]
    errors: list[str] = []
    for rel in ("proposals/variant-a.md", "proposals/variant-b.md", "proposals/variant-c.md", "debate-matrix.md", "migration-assessment.md"):
        p = ws_dir / rel
        if not p.is_file() or p.stat().st_size == 0:
            errors.append(f"[ERR-GATE-02] Missing or empty workspace artifact: '{rel}'.")
    if not ((ws_dir / "critiques").is_dir() and any(f.is_file() and f.stat().st_size > 0 for f in (ws_dir / "critiques").glob("*.md"))):
        errors.append("[ERR-GATE-02] Missing non-empty critique files in 'critiques/'.")
    return not errors, errors


def verify_tier2_interfaces(repo_root: Path | str, module_slug: str, base_dir: Path | None = None) -> tuple[bool, list[str]]:
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    proposal_files = sorted((ws_dir / "proposals").glob("variant-*.md")) if (ws_dir / "proposals").is_dir() else []
    if not proposal_files:
        return False, ["[ERR-GATE-01] No proposal files found in proposals/."]
    errors: list[str] = []
    for p in proposal_files:
        for block in re.findall(r"```(?:ts|typescript)\s*\n(.*?)```", p.read_text(encoding="utf-8"), re.DOTALL):
            ok_syn, syn_msg = check_typescript_syntax(block)
            if not ok_syn:
                errors.append(f"[ERR-GATE-01] Invalid TS syntax in '{p.name}': {syn_msg}")
            if re.search(r"(?::\s*any\b|\bas\s+any\b|\bas\s+unknown\s+as\b)", block):
                errors.append(f"[ERR-GATE-01] Forbidden 'any' or 'as unknown as' in '{p.name}'.")
    return not errors, errors


def verify_tier3_depth_and_deletion(repo_root: Path | str, module_slug: str, base_dir: Path | None = None) -> tuple[bool, list[str]]:
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    proposal_files = sorted((ws_dir / "proposals").glob("variant-*.md")) if (ws_dir / "proposals").is_dir() else []
    if not proposal_files:
        return False, ["[ERR-GATE-01] No proposal files found in proposals/."]
    errors: list[str] = []
    for p in proposal_files:
        text = p.read_text(encoding="utf-8")
        if not re.search(r"(?i)(?:ousterhout\s+)?depth\s+ratio|deep\s+module\s+ratio", text):
            errors.append(f"[ERR-GATE-01] Missing depth ratio in '{p.name}'.")
        if not re.search(r"(?i)deletion\s+test", text):
            errors.append(f"[ERR-GATE-01] Missing Deletion Test in '{p.name}'.")
    return not errors, errors


def execute_double_verification_gate(repo_root: Path | str, module_slug: str, base_dir: Path | None = None) -> DoubleVerificationResult:
    for tier_name, fn in (("Tier 1", verify_tier1_artifacts), ("Tier 2", verify_tier2_interfaces), ("Tier 3", verify_tier3_depth_and_deletion)):
        ok, errs = fn(repo_root, module_slug, base_dir=base_dir)
        if not ok:
            raise ArchitectureWorkspaceError(f"Double-Verification Gate failed at {tier_name}:\n" + "\n".join(f"  - {e}" for e in errs))
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    summary = f"✓ Architecture Double-Verification Gate cleared for '{module_slug}' (workspace: file://{ws_dir})."
    return DoubleVerificationResult(True, 0, True, True, True, [], ws_dir / "report.html", summary)


def resolve_downstream_route(repo_root: Path | str, module_slug: str, is_standalone_ticket: bool = False, ticket_path: str | None = None) -> DownstreamRouteRecommendation:
    cleaned = validate_module_slug(module_slug)
    if is_standalone_ticket or ticket_path is not None:
        actual = ticket_path or f".scratch/issues/{cleaned}.md"
        return DownstreamRouteRecommendation(ROUTE_STANDALONE_IMPLEMENT, f"/implement {actual}", f"/implement {actual}", None, [], "Standalone ticket.")
    specs_dir = Path(repo_root) / "docs" / "specs"
    domain = next((d.name for d in specs_dir.iterdir() if d.is_dir() and (d.name == cleaned or d.name in cleaned)), None) if specs_dir.is_dir() else None
    if domain:
        return DownstreamRouteRecommendation(ROUTE_BROWNFIELD_DELTA, f"/to-spec --delta {domain}", f"/to-spec --delta {domain}", domain, [], f"Brownfield domain '{domain}'.")
    return DownstreamRouteRecommendation(ROUTE_GREENFIELD_SPEC, "/to-spec", "/to-spec", None, [], "Greenfield capability.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Architecture Workspace Contract ([DISK-01]).")
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--module-slug", required=True)
    parser.add_argument("--check-concurrency", action="store_true")
    parser.add_argument("--acquire-lock", action="store_true")
    parser.add_argument("--release-lock", action="store_true")
    parser.add_argument("--verify-gate", action="store_true")
    parser.add_argument("--recommend-route", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.release_lock:
            release_workspace_lock(args.root, args.module_slug)
            return 0
        if args.acquire_lock:
            acquire_workspace_lock(args.root, args.module_slug)
            return 0
        if args.check_concurrency:
            validate_workspace_concurrency(args.root, args.module_slug)
            return 0
        if args.verify_gate:
            print(execute_double_verification_gate(args.root, args.module_slug).lean_summary)
            return 0
        if args.recommend_route:
            print(resolve_downstream_route(args.root, args.module_slug).command)
            return 0
        res = validate_workspace_contract(args.root, args.module_slug)
        if not res.is_valid:
            for err in res.errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        print(f"✓ Architecture workspace verified: {res.workspace}")
        return 0
    except ArchitectureWorkspaceError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":
    sys.exit(main())
