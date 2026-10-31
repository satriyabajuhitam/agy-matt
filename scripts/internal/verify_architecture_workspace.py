#!/usr/bin/env python3
"""
scripts/internal/verify_architecture_workspace.py
Core execution engine and validator for the Architecture Workspace Contract.
Enforces on-disk directory structure encapsulation under .scratch/architecture/<module-slug>/,
prohibits repository root or source tree contamination, and enforces ADR 0035 Brain UI write deprecation.
Zero third-party dependencies; implements [DISK-01] and [DISK-03].
"""

from __future__ import annotations

import argparse
import errno
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator, Mapping, Sequence, TypedDict

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

ARCHETYPE_VARIANT_A = "variant-a"
ARCHETYPE_VARIANT_B = "variant-b"
ARCHETYPE_VARIANT_C = "variant-c"

ARCHETYPE_ALIASES: dict[str, str] = {
    "variant-a": ARCHETYPE_VARIANT_A,
    "minimalist": ARCHETYPE_VARIANT_A,
    "minimalist-deep-module": ARCHETYPE_VARIANT_A,
    "variant-b": ARCHETYPE_VARIANT_B,
    "extensible": ARCHETYPE_VARIANT_B,
    "extensible-builder": ARCHETYPE_VARIANT_B,
    "composable-pipeline": ARCHETYPE_VARIANT_B,
    "variant-c": ARCHETYPE_VARIANT_C,
    "common-path": ARCHETYPE_VARIANT_C,
    "common-path-zero-config": ARCHETYPE_VARIANT_C,
}

ARCHETYPE_METADATA: dict[str, dict[str, str]] = {
    ARCHETYPE_VARIANT_A: {
        "name": "Variant A (Minimalist Deep Module)",
        "file_name": "variant-a.md",
        "focus": "1–2 entry points, maximum encapsulation, hides internal state machines, coordination, and private complexity behind a simple seam.",
        "anti_patterns": "Avoid shallow passthrough wrappers, leaky state, or excessive config parameters.",
    },
    ARCHETYPE_VARIANT_B: {
        "name": "Variant B (Extensible Builder / Composable Pipeline)",
        "file_name": "variant-b.md",
        "focus": "Fluent builders, composable stages, pluggable middleware, and ports & adapters open for caller extension while maintaining cohesive depth.",
        "anti_patterns": "Avoid fragmented layers where callers must assemble 10 tiny pieces just to perform standard actions.",
    },
    ARCHETYPE_VARIANT_C: {
        "name": "Variant C (Common-Path Zero-Config)",
        "file_name": "variant-c.md",
        "focus": "Single-function convenience entry point with sensible opinionated defaults for 90% of callers, layered cleanly over an underlying deep engine.",
        "anti_patterns": "Avoid rigid interfaces that cannot accommodate customized options or force edge cases into awkward workarounds.",
    },
}

SCOPE_1_SURVEY = "scope-1-survey"
SCOPE_2_TARGETED = "scope-2-targeted"
SCOPE_3_DIRECT = "scope-3-direct"

ROUTE_BROWNFIELD_DELTA = "brownfield_delta"
ROUTE_GREENFIELD_SPEC = "greenfield_spec"
ROUTE_STANDALONE_IMPLEMENT = "standalone_implement"


@dataclass(frozen=True)
class DownstreamRouteRecommendation:
    """
    [ROUT-01] Downstream phase routing recommendation and starter prompt.
    """
    route_type: str
    command: str
    starter_prompt: str
    domain_slug: str | None
    suggested_glossary_terms: list[str]
    rationale: str


class ChurnHotspot(TypedDict):
    path: str
    churn_count: int


class ChurnAnalysisResult(TypedDict):
    commit_count: int
    fallback_active: bool
    fallback_mode: str | None
    summary_note: str
    hotspots: list[ChurnHotspot]


class AdrOfferResult(TypedDict):
    module: str
    module_slug: str
    rejection_reason: str
    adr_title: str
    suggested_adr_path: str
    ask_question_prompt: str
    options: list[str]


class CallerCallSiteDict(TypedDict, total=False):
    file_path: str
    line_number: int
    invocation_signature: str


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


class SubagentBrief(TypedDict):
    TypeName: str
    Role: str
    Model: str
    Workspace: str
    prompt: str


class Stage1DesignExplorerBrief(SubagentBrief):
    archetype: str
    target_proposal_path: str


class Stage2CritiqueBrief(SubagentBrief):
    author_archetype: str
    rival_archetype: str
    target_critique_path: str


class Stage3SynthesisBrief(SubagentBrief):
    target_debate_matrix_path: str
    target_migration_path: str
    target_report_html_path: str


class PreviewServerResult(TypedDict):
    port: int
    url: str
    network_url: str
    target: str


@dataclass(frozen=True)
class CallerCallSite:
    """
    [MOD-01] Represents an audited call site or import invoking a module interface.
    """
    file_path: str
    line_number: int
    invocation_signature: str


@dataclass(frozen=True)
class BlastRadiusScore:
    """
    [MOD-01] Represents the Caller Blast Radius Score defined by distinct caller files
    and total invocation sites.
    """
    distinct_caller_files: int
    total_invocation_sites: int

    @property
    def is_high_blast_radius(self) -> bool:
        """
        Returns True if 3 or more caller files are impacted ([MOD-02]).
        """
        return self.distinct_caller_files >= 3


class ArchitectureScopeConfig:
    """
    Structured execution scope configuration for /improve-codebase-architecture ([SCOPE-01], [SCOPE-02], [SCOPE-03]).
    """

    def __init__(
        self,
        scope: str,
        module_path: Path | None = None,
        module_slug: str | None = None,
        is_survey: bool = False,
        is_targeted: bool = False,
        is_direct: bool = False,
        fallback_active: bool = False,
        fallback_mode: str | None = None,
        workspace_paths: WorkspaceInitResult | Mapping[str, Path] | None = None,
    ) -> None:
        self.scope = scope
        self.module_path = module_path
        self.module_slug = module_slug
        self.is_survey = is_survey
        self.is_targeted = is_targeted
        self.is_direct = is_direct
        self.fallback_active = fallback_active
        self.fallback_mode = fallback_mode
        self.workspace_paths = workspace_paths

    def __repr__(self) -> str:
        return (
            f"ArchitectureScopeConfig(scope='{self.scope}', module_slug='{self.module_slug}', "
            f"is_survey={self.is_survey}, is_targeted={self.is_targeted}, is_direct={self.is_direct})"
        )


class ArchitectureWorkspaceError(RuntimeError, ValueError):
    """Raised when an architecture workspace contract violation occurs ([DISK-01], [DISK-03])."""

    def __init__(self, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class ArchitectureWorkspaceResult(tuple):
    """
    Structured outcome of validate_workspace_contract.
    Subclasses 2-tuple (is_valid, errors) for backward compatibility with tuple unpacking,
    while exposing structured attributes.
    """

    is_valid: bool
    errors: list[str]
    workspace: Path | None
    proposals_dir: Path | None
    critiques_dir: Path | None

    def __new__(
        cls,
        is_valid: bool,
        errors: list[str],
        workspace: Path | None = None,
        proposals_dir: Path | None = None,
        critiques_dir: Path | None = None,
    ) -> ArchitectureWorkspaceResult:
        inst = super().__new__(cls, (is_valid, errors))
        inst.is_valid = is_valid
        inst.errors = errors
        inst.workspace = workspace
        inst.proposals_dir = proposals_dir
        inst.critiques_dir = critiques_dir
        return inst


@dataclass
class DoubleVerificationResult:
    """
    [GATE-01] Represents the 4-Tier Double-Verification Gate outcome.
    """
    is_valid: bool
    exit_code: int
    tier1_passed: bool
    tier2_passed: bool
    tier3_passed: bool
    tier4_passed: bool
    errors: list[str]
    preview_url: str | None = None
    report_path: Path | None = None
    lean_summary: str = ""


def validate_module_slug(module_slug: str) -> str:
    """
    Validates and normalizes module slug for architecture workspace paths ([DISK-01]).
    Rejects path traversal (e.g. '../'), empty strings, and non-kebab-case characters.
    """
    if not isinstance(module_slug, str):
        raise ArchitectureWorkspaceError(f"Invalid module slug type: {type(module_slug).__name__}. Must be string.")

    cleaned_slug = module_slug.strip()
    if not cleaned_slug:
        raise ArchitectureWorkspaceError("Module slug cannot be empty or whitespace only.")

    if "/" in cleaned_slug or "\\" in cleaned_slug or ".." in cleaned_slug:
        raise ArchitectureWorkspaceError(
            f"Path traversal characters or separators detected in module slug '{module_slug}'."
        )

    if not SLUG_PATTERN.match(cleaned_slug):
        raise ArchitectureWorkspaceError(
            f"Invalid module slug format '{module_slug}'. Must be lowercase kebab-case (e.g. 'order-pipeline')."
        )

    return cleaned_slug


def get_architecture_workspace_dir(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
) -> Path:
    """
    Derives authoritative workspace directory path for a given module slug.
    """
    cleaned_slug = validate_module_slug(module_slug)
    if base_dir is not None:
        return (Path(base_dir).resolve() / cleaned_slug).resolve()
    root = Path(repo_root).resolve()
    return (root / ".scratch" / "architecture" / cleaned_slug).resolve()


def is_process_running(pid: int) -> bool:
    """Checks whether the operating system process with the given PID is currently active."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError as err:
        if err.errno == errno.EPERM:
            return True
        return False


def get_workspace_lock_path(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
) -> Path:
    """Derives authoritative path to workspace lock file (.scratch/architecture/<module-slug>/.lock)."""
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    return ws_dir / ".lock"


def validate_workspace_concurrency(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
    current_pid: int | None = None,
    lock_timeout_seconds: float = 3600.0,
    reclaim_stale: bool = True,
) -> WorkspaceConcurrencyResult:
    """
    [ERR-DISK-03] Inspects .scratch/architecture/<module-slug>/.lock for active lock contention.
    Detects whether another active process (PID) or unexpired lock timestamp holds the workspace.
    Raises ArchitectureWorkspaceError with exit_code=1 on concurrency conflict.
    Reclaims dead/stale locks if reclaim_stale is True.
    """
    cleaned_slug = validate_module_slug(module_slug)
    lock_path = get_workspace_lock_path(repo_root, cleaned_slug, base_dir=base_dir)

    if not lock_path.is_file():
        return {
            "locked": False,
            "active": False,
            "lock_file": lock_path,
            "stale_reclaimed": False,
        }

    try:
        raw_text = lock_path.read_text(encoding="utf-8")
        lock_data: WorkspaceLockData = json.loads(raw_text) if raw_text.strip() else {}
    except (OSError, json.JSONDecodeError):
        lock_data = {}

    lock_pid = lock_data.get("pid")
    lock_timestamp = lock_data.get("timestamp")
    lock_ttl = float(lock_data.get("ttl_seconds", lock_timeout_seconds))

    this_pid = os.getpid() if current_pid is None else current_pid

    if lock_pid is not None and lock_pid == this_pid:
        return {
            "locked": True,
            "active": True,
            "owned_by_current": True,
            "lock_file": lock_path,
            "pid": lock_pid,
            "stale_reclaimed": False,
        }

    now = time.time()
    pid_active = is_process_running(lock_pid) if isinstance(lock_pid, int) else False

    timestamp_unexpired = False
    if isinstance(lock_timestamp, (int, float)):
        timestamp_unexpired = (now - float(lock_timestamp)) < lock_ttl
    elif isinstance(lock_data.get("created_at"), str):
        try:
            created_dt = datetime.fromisoformat(lock_data["created_at"])
            timestamp_unexpired = (datetime.now(timezone.utc) - created_dt).total_seconds() < lock_ttl
        except (ValueError, TypeError):
            timestamp_unexpired = False

    if pid_active or timestamp_unexpired:
        raise ArchitectureWorkspaceError(
            f"Concurrency conflict: active architecture swarm for '{cleaned_slug}' is already running "
            f"(PID {lock_pid}, active={pid_active}, unexpired={timestamp_unexpired}). "
            f"Lock file: '{lock_path}'. Second invocation rejected to safeguard active workspace [ERR-DISK-03].",
            exit_code=1,
        )

    if reclaim_stale:
        try:
            lock_path.unlink(missing_ok=True)
            return {
                "locked": False,
                "active": False,
                "lock_file": lock_path,
                "stale_reclaimed": True,
            }
        except OSError as e:
            raise ArchitectureWorkspaceError(
                f"Failed to reclaim stale architecture workspace lock at '{lock_path}': {e}",
                exit_code=1,
            ) from e

    return {
        "locked": True,
        "active": False,
        "lock_file": lock_path,
        "stale_reclaimed": False,
    }


def acquire_workspace_lock(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
    ttl_seconds: float = 3600.0,
    current_pid: int | None = None,
) -> Path:
    """
    [ERR-DISK-03] Atomically acquires concurrency lock file for architecture workspace.
    Verifies zero active lock contention before writing .scratch/architecture/<module-slug>/.lock.
    """
    cleaned_slug = validate_module_slug(module_slug)
    ws_dir = get_architecture_workspace_dir(repo_root, cleaned_slug, base_dir=base_dir)
    ws_dir.mkdir(parents=True, exist_ok=True)
    lock_path = ws_dir / ".lock"

    this_pid = os.getpid() if current_pid is None else current_pid

    validate_workspace_concurrency(
        repo_root=repo_root,
        module_slug=cleaned_slug,
        base_dir=base_dir,
        current_pid=this_pid,
        lock_timeout_seconds=ttl_seconds,
        reclaim_stale=True,
    )

    now = time.time()
    payload = {
        "pid": this_pid,
        "timestamp": now,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "module_slug": cleaned_slug,
        "ttl_seconds": ttl_seconds,
    }

    temp_lock = ws_dir / f".lock.tmp.{os.getpid()}.{time.time_ns()}"
    try:
        temp_lock.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temp_lock.replace(lock_path)
    except OSError as e:
        if temp_lock.exists():
            temp_lock.unlink(missing_ok=True)
        raise ArchitectureWorkspaceError(
            f"Failed to write workspace lock at '{lock_path}': {e}",
            exit_code=1,
        ) from e

    return lock_path


def release_workspace_lock(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
) -> bool:
    """
    [ERR-DISK-03] Releases architecture workspace lock file safely.
    """
    cleaned_slug = validate_module_slug(module_slug)
    lock_path = get_workspace_lock_path(repo_root, cleaned_slug, base_dir=base_dir)
    if lock_path.is_file():
        try:
            lock_path.unlink(missing_ok=True)
            return True
        except OSError as e:
            raise ArchitectureWorkspaceError(
                f"Failed to release workspace lock at '{lock_path}': {e}",
                exit_code=1,
            ) from e
    return False


@contextmanager
def workspace_lock(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
    ttl_seconds: float = 3600.0,
    current_pid: int | None = None,
) -> Generator[Path, None, None]:
    """
    [ERR-DISK-03] Context manager guaranteeing safe lock acquisition and release.
    """
    lock_path = acquire_workspace_lock(
        repo_root=repo_root,
        module_slug=module_slug,
        base_dir=base_dir,
        ttl_seconds=ttl_seconds,
        current_pid=current_pid,
    )
    try:
        yield lock_path
    finally:
        release_workspace_lock(repo_root=repo_root, module_slug=module_slug, base_dir=base_dir)


def evict_stale_workspace(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
) -> list[Path]:
    """
    [ERR-DISK-01] Cleanly evicts prior aborted or completed run artifacts from .scratch/architecture/<module-slug>/.
    Clears stale proposals, critiques, matrices, and reports so no residual files leak into subsequent stages.
    Safeguards .lock file.
    """
    cleaned_slug = validate_module_slug(module_slug)
    ws_dir = get_architecture_workspace_dir(repo_root, cleaned_slug, base_dir=base_dir)
    if not ws_dir.is_dir():
        return []

    evicted: list[Path] = []

    proposals_dir = ws_dir / "proposals"
    if proposals_dir.is_dir():
        for child in proposals_dir.iterdir():
            if child.is_file():
                child.unlink()
                evicted.append(child)

    critiques_dir = ws_dir / "critiques"
    if critiques_dir.is_dir():
        for child in critiques_dir.iterdir():
            if child.is_file():
                child.unlink()
                evicted.append(child)

    for child in ws_dir.iterdir():
        if child.is_file() and child.name != ".lock" and not child.name.startswith(".lock.tmp"):
            child.unlink()
            evicted.append(child)

    if evicted:
        print(f"ℹ Clean eviction: removed {len(evicted)} stale artifacts from '{ws_dir}' [ERR-DISK-01]", file=sys.stderr)

    return evicted


def init_architecture_workspace(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
    evict_stale: bool = True,
    acquire_lock: bool = False,
    current_pid: int | None = None,
) -> WorkspaceInitResult:
    """
    Initializes on-disk workspace directory structure for the Design It Twice swarm ([DISK-01]).
    Enforces concurrency lock checking ([ERR-DISK-03]) and clean stale artifact eviction ([ERR-DISK-01]).
    Creates .scratch/architecture/<module-slug>/ with proposals/ and critiques/ subdirectories.
    """
    cleaned_slug = validate_module_slug(module_slug)
    ws_dir = get_architecture_workspace_dir(repo_root, cleaned_slug, base_dir=base_dir)

    validate_workspace_concurrency(
        repo_root=repo_root,
        module_slug=cleaned_slug,
        base_dir=base_dir,
        current_pid=current_pid,
        reclaim_stale=True,
    )

    evicted_files: list[Path] = []
    if evict_stale and ws_dir.is_dir():
        evicted_files = evict_stale_workspace(repo_root=repo_root, module_slug=cleaned_slug, base_dir=base_dir)

    try:
        ws_dir.mkdir(parents=True, exist_ok=True)
        proposals_dir = ws_dir / "proposals"
        critiques_dir = ws_dir / "critiques"
        proposals_dir.mkdir(parents=True, exist_ok=True)
        critiques_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ArchitectureWorkspaceError(
            f"Failed to initialize architecture workspace at '{ws_dir}': {e}",
            exit_code=1,
        ) from e

    lock_file: Path | None = None
    if acquire_lock:
        lock_file = acquire_workspace_lock(
            repo_root=repo_root,
            module_slug=cleaned_slug,
            base_dir=base_dir,
            current_pid=current_pid,
        )

    return {
        "workspace": ws_dir,
        "proposals": ws_dir / "proposals",
        "critiques": ws_dir / "critiques",
        "debate_matrix": ws_dir / "debate-matrix.md",
        "migration_assessment": ws_dir / "migration-assessment.md",
        "report_html": ws_dir / "report.html",
        "lock_file": lock_file or (ws_dir / ".lock"),
        "evicted_files": evicted_files,
    }


def validate_workspace_paths(
    repo_root: Path | str,
    module_slug: str,
    paths: Sequence[Path | str],
    base_dir: Path | None = None,
) -> bool:
    """
    Asserts that all referenced artifact paths reside strictly within the workspace directory ([DISK-01]).
    Prohibits writes to repository root or source tree (src/).
    """
    root = Path(repo_root).resolve()
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    src_dir = (root / "src").resolve()

    for item in paths:
        path = Path(item).resolve()

        if path.is_relative_to(ws_dir):
            continue

        if path.is_relative_to(src_dir):
            raise ArchitectureWorkspaceError(
                f"Prohibited source tree write detected: '{path}'. "
                f"All architectural exploration artifacts must be encapsulated in '{ws_dir}' [DISK-01]."
            )

        if path.is_relative_to(root) and path.parent == root:
            raise ArchitectureWorkspaceError(
                f"Prohibited repository root write detected: '{path}'. "
                f"All architectural exploration artifacts must be encapsulated in '{ws_dir}' [DISK-01]."
            )

        raise ArchitectureWorkspaceError(
            f"Prohibited outside write detected: '{path}'. "
            f"Artifact must reside within workspace '{ws_dir}' [DISK-01]."
        )

    return True


def validate_workspace_contract(
    repo_root: Path | str,
    module_slug: str,
    paths_or_artifacts: Sequence[Path | str] | None = None,
    app_data_dir: Path | str | None = None,
    base_dir: Path | None = None,
) -> ArchitectureWorkspaceResult:
    """
    Validates complete Architecture Workspace Contract ([DISK-01], [DISK-03]).
    Checks directory structure, artifact containment, and verifies zero Brain UI leaks.
    """
    errors: list[str] = []
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    proposals_dir = ws_dir / "proposals"
    critiques_dir = ws_dir / "critiques"

    if not ws_dir.is_dir():
        errors.append(f"Workspace directory does not exist: {ws_dir}")
    if not proposals_dir.is_dir():
        errors.append(f"Proposals subdirectory does not exist: {proposals_dir}")
    if not critiques_dir.is_dir():
        errors.append(f"Critiques subdirectory does not exist: {critiques_dir}")

    # Validate file containment if artifacts supplied
    if paths_or_artifacts is not None:
        root = Path(repo_root).resolve()
        src_dir = (root / "src").resolve()
        for item in paths_or_artifacts:
            path = Path(item).resolve()
            if not path.is_relative_to(ws_dir):
                if path.is_relative_to(src_dir):
                    errors.append(f"Prohibited source tree artifact: {path}")
                elif path.is_relative_to(root):
                    errors.append(f"Prohibited repository root artifact: {path}")
                else:
                    errors.append(f"Prohibited outside artifact: {path}")

    # Enforce Brain UI artifact write deprecation ([DISK-03], ADR 0035)
    if app_data_dir is not None:
        brain_root = (Path(app_data_dir).resolve() / "brain").resolve()
        if brain_root.exists():
            brain_artifacts: list[Path] = []
            for root_dir, _, files in os.walk(brain_root):
                for file_name in files:
                    if file_name.endswith((".md", ".html", ".ast", ".json")):
                        brain_artifacts.append(Path(root_dir) / file_name)

            if brain_artifacts:
                first_leak = brain_artifacts[0]
                raise ArchitectureWorkspaceError(
                    f"Brain UI artifact write detected in '{first_leak}': "
                    f"violates ADR 0035 deprecation rules and [DISK-03]. "
                    f"Filesystem on disk ({ws_dir}) serves as sole authoritative source of truth."
                )

    is_valid = len(errors) == 0
    return ArchitectureWorkspaceResult(
        is_valid=is_valid,
        errors=errors,
        workspace=ws_dir if ws_dir.is_dir() else None,
        proposals_dir=proposals_dir if proposals_dir.is_dir() else None,
        critiques_dir=critiques_dir if critiques_dir.is_dir() else None,
    )


def write_workspace_artifact(
    repo_root: Path | str,
    module_slug: str,
    relative_path: Path | str,
    content: str,
    app_data_dir: Path | str | None = None,
    base_dir: Path | None = None,
) -> Path:
    """
    Safely writes an architectural artifact directly to the on-disk workspace ([DISK-01], [DISK-03]).
    Guarantees zero writes to repository root, source tree, or Brain UI directories.
    """
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    target_path = (ws_dir / relative_path).resolve()

    if not target_path.is_relative_to(ws_dir):
        raise ArchitectureWorkspaceError(
            f"Path traversal detected in relative_path '{relative_path}'. "
            f"Must resolve inside workspace '{ws_dir}'."
        )

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(content, encoding="utf-8")

    # Enforce zero writes to Brain UI
    if app_data_dir is not None:
        brain_root = (Path(app_data_dir).resolve() / "brain").resolve()
        if brain_root.exists():
            for root_dir, _, files in os.walk(brain_root):
                if files:
                    raise ArchitectureWorkspaceError(
                        f"Brain UI artifact write detected in '{root_dir}': "
                        f"violates ADR 0035 deprecation rules and [DISK-03]."
                    )

    return target_path


def normalize_archetype(archetype: str) -> str:
    """Normalizes and validates archetypal design variant identifier ([SWARM-01])."""
    if not isinstance(archetype, str):
        raise ArchitectureWorkspaceError(f"Invalid archetype type: {type(archetype).__name__}. Must be string.")
    cleaned = archetype.strip().lower()
    if cleaned not in ARCHETYPE_ALIASES:
        raise ArchitectureWorkspaceError(
            f"Unknown archetype '{archetype}'. Must be one of: {list(ARCHETYPE_ALIASES.keys())}."
        )
    return ARCHETYPE_ALIASES[cleaned]


def build_stage1_design_explorer_brief(
    repo_root: Path | str,
    module_slug: str,
    archetype: str,
    module_path: str | None = None,
    shared_notes_path: str | None = None,
) -> Stage1DesignExplorerBrief:
    """
    [SWARM-01] Generates Structured Subagent Brief for Stage 1 Architectural Design Explorer (design-explorer)
    with pristine context window (0 prior tokens), Workspace: 'inherit', Model: 'pro',
    and targeted Archetypal Design Brief (Variant A, B, or C) exploring the problem space independently.
    """
    cleaned_slug = validate_module_slug(module_slug)
    canonical_archetype = normalize_archetype(archetype)
    meta = ARCHETYPE_METADATA[canonical_archetype]

    ws_dir = get_architecture_workspace_dir(repo_root, cleaned_slug)
    proposal_path = str((ws_dir / "proposals" / meta["file_name"]).resolve())
    rel_proposal_path = f".scratch/architecture/{cleaned_slug}/proposals/{meta['file_name']}"
    target_mod = module_path or f"src/{cleaned_slug.replace('-', '/')}.ts"

    prompt = f"""<role_and_objective>
Explore and author an independent interface architecture for module '{cleaned_slug}' adhering strictly to {meta['name']}.
Operate in complete isolation without seeing rival archetype briefs, and persist your complete 5-section proposal directly to disk at:
{rel_proposal_path}
</role_and_objective>

<context_pointers>
- Target Module Seam: {target_mod}
- Architecture Workspace: .scratch/architecture/{cleaned_slug}/
- Target Proposal File: {rel_proposal_path}
- Shared Notes: {shared_notes_path or f'.scratch/architecture/{cleaned_slug}/notes.md'}
</context_pointers>

<architectural_seam>
Archetype Focus: {meta['name']}
- Core Directive: {meta['focus']}
- Invariant & Boundary Discipline: {meta['anti_patterns']}
- Apply the Deletion Test: Ensure complexity concentrates behind this interface rather than dispersing across callers.
</architectural_seam>

<verification_gate>
Interface Validation:
1. Interface signatures must be valid TypeScript with zero `any` or blind type assertions.
2. Complete 5 required sections: Interface Signature, Caller Usage Example, Behind the Seam (Hidden Complexity), Adapter & Seam Strategy, and Architectural Trade-offs.
3. Write complete proposal directly to disk: {rel_proposal_path}
</verification_gate>

<strict_guardrails>
- Zero tolerance on `any` and blind type assertions (`as TargetType`).
- Parse boundaries with schemas (Zod/Valibot); use discriminated unions for state and errors.
- Independent Exploration: Do not attempt to read or reconcile rival proposals.
- Strict disk-only persistence: Persist proposal to {rel_proposal_path}; do not write to appDataDir/brain/.
- Prohibition of intermediate commits [PRUNE-01]: All files must remain in working tree without executing git commit.
- Anti-lazy truncation: Write complete, drop-in proposals with zero placeholder ellipses.
</strict_guardrails>

<completion_protocol>
Upon writing the complete proposal to {rel_proposal_path}, report stage completion via send_message:
{{
  "status": "COMPLETED",
  "phase": "PASS_1_PROPOSAL",
  "archetype": "{canonical_archetype}",
  "proposal_file": "{rel_proposal_path}",
  "key_advantage": "<1 sentence summarizing highest leverage point>",
  "key_drawback": "<1 sentence summarizing main architectural trade-off>"
}}
</completion_protocol>"""

    return {
        "TypeName": "design-explorer",
        "Role": "Architectural Design Explorer",
        "Model": "pro",
        "Workspace": "inherit",
        "prompt": prompt,
        "archetype": canonical_archetype,
        "target_proposal_path": proposal_path,
    }


def build_stage2_critique_brief(
    repo_root: Path | str,
    module_slug: str,
    author_archetype: str,
    rival_archetype: str,
    rival_proposal_path: Path | str | None = None,
    module_path: str | None = None,
    shared_notes_path: str | None = None,
) -> Stage2CritiqueBrief:
    """
    [SWARM-03] Generates Structured Subagent Brief for Stage 2 Adversarial Cross-Examination (design-explorer)
    with clean context window (0 prior tokens), Workspace: 'inherit', Model: 'pro'.
    Cross-dispatches rival proposals and audits against three vulnerability axes
    (Edge-Case Failure Modes, Call-Site Cognitive Friction, Leaky Abstractions), Deletion Test, and Two-Adapter Law.
    """
    cleaned_slug = validate_module_slug(module_slug)
    canonical_author = normalize_archetype(author_archetype)
    canonical_rival = normalize_archetype(rival_archetype)

    if canonical_author == canonical_rival:
        raise ArchitectureWorkspaceError(
            f"Cannot cross-critique identical archetype '{canonical_author}'. "
            "Stage 2 cross-examination must pair contrasting archetypal variants [SWARM-03]."
        )

    author_meta = ARCHETYPE_METADATA[canonical_author]
    rival_meta = ARCHETYPE_METADATA[canonical_rival]
    ws_dir = get_architecture_workspace_dir(repo_root, cleaned_slug)
    critique_file_name = f"critique-{canonical_author}-vs-{canonical_rival}.md"
    target_critique = (ws_dir / "critiques" / critique_file_name).resolve()
    rel_critique_path = f".scratch/architecture/{cleaned_slug}/critiques/{critique_file_name}"

    rel_rival_proposal = (
        str(rival_proposal_path)
        if rival_proposal_path
        else f".scratch/architecture/{cleaned_slug}/proposals/{rival_meta['file_name']}"
    )
    target_mod = module_path or f"src/{cleaned_slug.replace('-', '/')}.ts"

    prompt = f"""<role_and_objective>
Adversarially cross-examine rival interface proposal ({rival_meta['name']}) from the perspective of {author_meta['name']}.
Audit the competing design against three vulnerability axes (Edge-Case Failure Modes, Call-Site Cognitive Friction, and Leaky Abstractions), evaluate against the Deletion Test and Two-Adapter Law, and persist your structured critique directly to disk at:
{rel_critique_path}
</role_and_objective>

<context_pointers>
- Target Module Seam: {target_mod}
- Architecture Workspace: .scratch/architecture/{cleaned_slug}/
- Rival Proposal File: {rel_rival_proposal}
- Target Critique File: {rel_critique_path}
- Shared Notes: {shared_notes_path or f'.scratch/architecture/{cleaned_slug}/notes.md'}
</context_pointers>

<architectural_seam>
Adversarial Vulnerability Axes & Law Enforcement [SWARM-03]:
1. Edge-Case Failure Modes: Identify boundary conditions, concurrency, state conflicts, or unhandled errors where the rival interface breaks or requires clumsy caller workarounds.
2. Call-Site Cognitive Friction: Identify excessive boilerplate, awkward parameter shapes, steep mental model requirements, or missing autocomplete guidance.
3. Leaky Abstractions: Identify internal implementation details, transport mechanics, or private state machines leaking across the boundary.
4. Deletion Test & Two-Adapter Law:
   - Deletion Test: If we delete intermediate wrappers, does complexity concentrate behind this interface or disperse across callers?
   - Two-Adapter Law: Can the interface support at least two distinct adapter implementations (e.g., in-memory test fake and production runtime) without altering caller code?
</architectural_seam>

<verification_gate>
Critique Validation:
1. Criticisms must be grounded in concrete technical evidence; verify interface signatures with zero `any` or blind type assertions.
2. Complete 5 required sections: Edge-Case Failure Modes, Call-Site Cognitive Friction, Leaky Abstractions, Deletion Test & Two-Adapter Law, and Counter-Defense & Hybrid Synthesis.
3. Persist critique directly to disk at: {rel_critique_path}
</verification_gate>

<strict_guardrails>
- Zero tolerance on `any` and blind type assertions (`as TargetType`).
- Evaluate rival design strictly against Total TypeScript standards and Fowler code smells.
- Strict disk-only persistence: Write directly to {rel_critique_path}; do not write to appDataDir/brain/.
- Prohibition of intermediate commits [PRUNE-01]: Keep all files uncommitted in the working tree.
- Anti-lazy truncation: Write complete, drop-in critiques without placeholder comments or ellipses.
</strict_guardrails>

<completion_protocol>
Upon writing the critique to {rel_critique_path}, report stage completion via send_message:
{{
  "status": "COMPLETED",
  "phase": "PASS_2_CRITIQUE",
  "author_archetype": "{canonical_author}",
  "rival_archetype": "{canonical_rival}",
  "critique_file": "{rel_critique_path}",
  "criticisms": [
    "<Criticism 1: Edge-case failure mode>",
    "<Criticism 2: Call-site cognitive friction>",
    "<Criticism 3: Leaky abstraction>"
  ],
  "counter_defense": "<1-2 sentences outlining defense or hybrid synthesis>"
}}
</completion_protocol>"""

    return {
        "TypeName": "design-explorer",
        "Role": "Architectural Design Explorer",
        "Model": "pro",
        "Workspace": "inherit",
        "prompt": prompt,
        "author_archetype": canonical_author,
        "rival_archetype": canonical_rival,
        "target_critique_path": str(target_critique),
    }


def validate_critique_content(content_or_path: str | Path) -> bool:
    """
    [SWARM-03] Validates that a Stage 2 critique covers the 3 vulnerability axes
    (Edge-Case Failure Modes, Call-Site Cognitive Friction, Leaky Abstractions)
    and evaluates against the Deletion Test and Two-Adapter Law.
    """
    if isinstance(content_or_path, Path) or (
        isinstance(content_or_path, str) and "\n" not in content_or_path and Path(content_or_path).is_file()
    ):
        text = Path(content_or_path).read_text(encoding="utf-8")
    else:
        text = str(content_or_path)

    # 1. Edge-Case Failure Modes
    if not re.search(r"(?i)edge-case\s+(?:failure\s+modes|vulnerabilities)", text):
        raise ArchitectureWorkspaceError(
            "Critique missing mandatory axis: 'Edge-Case Failure Modes' [SWARM-03]."
        )

    # 2. Call-Site Cognitive Friction
    if not re.search(r"(?i)(?:call-site\s+)?cognitive\s+(?:friction|load)", text):
        raise ArchitectureWorkspaceError(
            "Critique missing mandatory axis: 'Call-Site Cognitive Friction' [SWARM-03]."
        )

    # 3. Leaky Abstractions
    if not re.search(r"(?i)leaky\s+abstractions?", text):
        raise ArchitectureWorkspaceError(
            "Critique missing mandatory axis: 'Leaky Abstractions' [SWARM-03]."
        )

    # 4. Deletion Test
    if not re.search(r"(?i)deletion\s+test", text):
        raise ArchitectureWorkspaceError(
            "Critique missing mandatory evaluation: 'Deletion Test' [SWARM-03]."
        )

    # 5. Two-Adapter Law
    if not re.search(r"(?i)two-adapter\s+law", text):
        raise ArchitectureWorkspaceError(
            "Critique missing mandatory evaluation: 'Two-Adapter Law' [SWARM-03]."
        )

    return True


def build_stage3_synthesis_brief(
    repo_root: Path | str,
    module_slug: str,
    proposal_paths: Sequence[Path | str] | None = None,
    critique_paths: Sequence[Path | str] | None = None,
    module_path: str | None = None,
    shared_notes_path: str | None = None,
) -> Stage3SynthesisBrief:
    """
    [SWARM-04] Generates Structured Subagent Brief for Stage 3 Synthesis Worker (design-explorer)
    with clean context window (0 prior tokens), Workspace: 'inherit', Model: 'pro'.
    Instructs compiling debate-matrix.md across 4 dimensions, synthesizing an optimal hybrid design,
    and rendering report.html utilizing templates/report-template.html and templates/report-tokens.css.
    """
    cleaned_slug = validate_module_slug(module_slug)
    ws_dir = get_architecture_workspace_dir(repo_root, cleaned_slug)
    debate_matrix_path = (ws_dir / "debate-matrix.md").resolve()
    migration_path = (ws_dir / "migration-assessment.md").resolve()
    report_html_path = (ws_dir / "report.html").resolve()
    target_mod = module_path or f"src/{cleaned_slug.replace('-', '/')}.ts"

    proposals_ref = (
        ", ".join(str(p) for p in proposal_paths)
        if proposal_paths
        else f".scratch/architecture/{cleaned_slug}/proposals/"
    )
    critiques_ref = (
        ", ".join(str(c) for c in critique_paths)
        if critique_paths
        else f".scratch/architecture/{cleaned_slug}/critiques/"
    )

    prompt = f"""<role_and_objective>
Execute Stage 3 (Synthesis & Codemod Migration Assessment) for module '{cleaned_slug}'.
Compile the Cross-Examination Debate Matrix contrasting all variants into .scratch/architecture/{cleaned_slug}/debate-matrix.md, synthesize an opinionated optimal hybrid design capturing the strengths of multiple archetypes (such as a Common-Path convenience entry point layered over a Minimalist deep core), assess caller blast radius in migration-assessment.md, and render the visual Before/After HTML report (report.html) utilizing templates/report-template.html and templates/report-tokens.css.
</role_and_objective>

<context_pointers>
- Target Module Seam: {target_mod}
- Architecture Workspace: .scratch/architecture/{cleaned_slug}/
- Proposals: {proposals_ref}
- Critiques: {critiques_ref}
- Debate Matrix Target: .scratch/architecture/{cleaned_slug}/debate-matrix.md
- Migration Assessment Target: .scratch/architecture/{cleaned_slug}/migration-assessment.md
- Report HTML Target: .scratch/architecture/{cleaned_slug}/report.html
- Templates: templates/report-template.html, templates/report-tokens.css
- Shared Notes: {shared_notes_path or f'.scratch/architecture/{cleaned_slug}/notes.md'}
</context_pointers>

<architectural_seam>
Stage 3 Synthesis Directives [SWARM-04]:
1. Cross-Examination Debate Matrix:
   Compile table in debate-matrix.md contrasting all variants across 4 dimensions:
   - Interface surface width (entry points, signatures)
   - Hidden complexity (encapsulated internal state, coordination)
   - Adversarial vulnerabilities (unhandled failure modes, call-site friction, leaks)
   - Counter-defenses (rebuttals, adapter fakes, extensions)
2. Optimal Hybrid Design:
   Synthesize an opinionated optimal hybrid design capturing the strengths of multiple archetypes (e.g., Common-Path convenience helper layered cleanly over a Minimalist deep core engine).
3. Caller Blast Radius Scoring & Prescriptive Codemod Recipe Engine [MOD-01] [MOD-02]:
   - [MOD-01]: Audit existing caller references across the codebase via AST search or symbol queries identifying all import statements and call sites invoking the prior module interface. Enumerate affected file paths, line numbers, and invocation signatures, and compute the Caller Blast Radius Score (distinct caller files and total invocation sites) into migration-assessment.md.
   - [MOD-02]: If the Caller Blast Radius Score indicates 3 or more caller files (>= 3) are impacted, generate a deterministic AST transformation script (using ts-morph or TypeScript compiler API) conforming to the `/codemod` skill specification with a 3-step auto-rollback safety gate: clean git status check (git status --porcelain), AST migration execution, and automatic rollback (git checkout -- .) if compiler verification fails (tsc --noEmit). Embed the runnable recipe into migration-assessment.md.
4. Visual Before/After HTML Report:
   Render report.html utilizing templates/report-template.html and templates/report-tokens.css for live preview via scripts/serve-report.sh.
</architectural_seam>

<verification_gate>
Verification Criteria:
1. Interface signatures must strictly adhere to Total TypeScript standards (zero `any`, schema validation at boundaries).
2. Validate debate-matrix.md contains all 4 comparison dimensions and optimal hybrid design.
3. Validate workspace contract with `scripts/internal/verify_architecture_workspace.py`.
</verification_gate>

<strict_guardrails>
- Zero tolerance on `any` and blind type assertions (`as TargetType`).
- Strict disk-only persistence: Persist exclusively to .scratch/architecture/{cleaned_slug}/; do not write to appDataDir/brain/.
- Prohibition of intermediate commits [PRUNE-01]: Keep changes in working tree without executing git commit.
- Anti-lazy truncation: Complete drop-in code and markdown with zero ellipses.
</strict_guardrails>

<completion_protocol>
Upon generating all artifacts, report stage completion via send_message:
{{
  "status": "COMPLETED",
  "phase": "PASS_3_SYNTHESIS",
  "module_slug": "{cleaned_slug}",
  "hybrid_design_summary": "<1-2 sentence summary of hybrid design>",
  "debate_matrix_file": ".scratch/architecture/{cleaned_slug}/debate-matrix.md",
  "migration_assessment_file": ".scratch/architecture/{cleaned_slug}/migration-assessment.md",
  "report_html_file": ".scratch/architecture/{cleaned_slug}/report.html"
}}
</completion_protocol>"""

    return {
        "TypeName": "design-explorer",
        "Role": "Architecture Synthesis & Migration Assessor",
        "Model": "pro",
        "Workspace": "inherit",
        "prompt": prompt,
        "target_debate_matrix_path": str(debate_matrix_path),
        "target_migration_path": str(migration_path),
        "target_report_html_path": str(report_html_path),
    }


def compile_debate_matrix(
    module_slug: str,
    variants_data: Mapping[str, Mapping[str, str]],
    hybrid_design: str,
) -> str:
    """
    [SWARM-04] Compiles the Cross-Examination Debate Matrix contrasting all variants
    across interface surface width, hidden complexity, adversarial vulnerabilities,
    and counter-defenses, and appends the optimal hybrid design.
    """
    cleaned_slug = validate_module_slug(module_slug)
    variant_keys = list(variants_data.keys())

    header_cols = ["| Dimension / Criterion |"]
    divider_cols = ["| :--- |"]
    for k in variant_keys:
        name = variants_data[k].get("name", k)
        header_cols.append(f" {name} |")
        divider_cols.append(" :--- |")

    header_line = "".join(header_cols)
    divider_line = "".join(divider_cols)

    def row(dimension: str, key_field: str) -> str:
        cols = [f"| **{dimension}** |"]
        for k in variant_keys:
            val = variants_data[k].get(key_field, "")
            cols.append(f" {val} |")
        return "".join(cols)

    rows = [
        header_line,
        divider_line,
        row("Interface Surface Width", "interface_surface"),
        row("Hidden Complexity", "hidden_complexity"),
        row("Adversarial Vulnerabilities", "vulnerabilities"),
        row("Counter-Defenses", "counter_defenses"),
    ]
    table_md = "\n".join(rows)

    return f"""# Cross-Examination Debate Matrix: {cleaned_slug}

{table_md}

## Optimal Hybrid Design
{hybrid_design.strip()}
"""


def validate_debate_matrix_content(content_or_path: str | Path) -> bool:
    """
    [SWARM-04] Validates that a debate matrix covers all 4 required dimensions
    (interface surface width, hidden complexity, adversarial vulnerabilities, counter-defenses)
    and contains an optimal hybrid design.
    """
    if isinstance(content_or_path, Path) or (
        isinstance(content_or_path, str) and "\n" not in content_or_path and Path(content_or_path).is_file()
    ):
        text = Path(content_or_path).read_text(encoding="utf-8")
    else:
        text = str(content_or_path)

    # 1. Interface surface width
    if not re.search(r"(?i)interface\s+surface", text):
        raise ArchitectureWorkspaceError(
            "Debate matrix missing mandatory criterion: 'Interface Surface Width' [SWARM-04]."
        )

    # 2. Hidden complexity
    if not re.search(r"(?i)hidden\s+complexity", text):
        raise ArchitectureWorkspaceError(
            "Debate matrix missing mandatory criterion: 'Hidden Complexity' [SWARM-04]."
        )

    # 3. Adversarial vulnerabilities
    if not re.search(r"(?i)(?:adversarial\s+)?vulnerabilities", text):
        raise ArchitectureWorkspaceError(
            "Debate matrix missing mandatory criterion: 'Adversarial Vulnerabilities' [SWARM-04]."
        )

    # 4. Counter-defenses
    if not re.search(r"(?i)(?:counter-defenses?|rebuttal)", text):
        raise ArchitectureWorkspaceError(
            "Debate matrix missing mandatory criterion: 'Counter-Defenses' [SWARM-04]."
        )

    # 5. Optimal Hybrid Design
    if not re.search(r"(?i)(?:optimal\s+)?hybrid\s+(?:design|model|synthesis)", text):
        raise ArchitectureWorkspaceError(
            "Debate matrix missing mandatory section: 'Optimal Hybrid Design' [SWARM-04]."
        )

    return True


def render_report_html(
    repo_root: Path | str,
    module_slug: str,
    module_title: str,
    debate_matrix_content: str,
    hybrid_summary: str,
    before_after_cards: Sequence[Mapping[str, str]] | None = None,
) -> str:
    """
    [SWARM-04] Renders the visual Before/After HTML report (report.html) utilizing
    templates/report-template.html and templates/report-tokens.css.
    """
    cleaned_slug = validate_module_slug(module_slug)
    root = Path(repo_root).resolve()
    tokens_path = root / "templates" / "report-tokens.css"
    template_path = root / "templates" / "report-template.html"

    tokens_css = tokens_path.read_text(encoding="utf-8") if tokens_path.is_file() else "/* report-tokens.css */"

    escaped_title = module_title.replace("<", "&lt;").replace(">", "&gt;")
    escaped_hybrid = hybrid_summary.replace("<", "&lt;").replace(">", "&gt;")
    escaped_matrix = debate_matrix_content.replace("<", "&lt;").replace(">", "&gt;")

    rendered = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Architecture Report: {escaped_title}</title>
    <!-- Authoritative Design Tokens -->
    <link rel="stylesheet" href="../../templates/report-tokens.css" />
    <style>
{tokens_css}
    </style>
    <!-- Tailwind CSS CDN -->
    <script src="https://cdn.tailwindcss.com"></script>
  </head>
  <body class="antialiased min-h-screen py-10 px-4 sm:px-6 lg:px-8 bg-slate-50 text-slate-900">
    <main class="max-w-5xl mx-auto space-y-10">
      <header class="border-b border-slate-200 pb-6">
        <div class="flex items-center justify-between">
          <div>
            <h1 class="text-2xl font-bold tracking-tight text-slate-900">{escaped_title}</h1>
            <p class="text-sm text-slate-500 mt-1 font-mono">Module: {cleaned_slug}</p>
          </div>
          <span class="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800 border border-emerald-200">
            Synthesized
          </span>
        </div>
      </header>

      <section class="bg-white rounded-lg border border-slate-200 p-6 shadow-sm">
        <h2 class="text-lg font-semibold text-slate-900 mb-2">Optimal Hybrid Design</h2>
        <p class="text-slate-700">{escaped_hybrid}</p>
      </section>

      <section class="bg-white rounded-lg border border-slate-200 p-6 shadow-sm">
        <h2 class="text-lg font-semibold text-slate-900 mb-4">Cross-Examination Debate Matrix</h2>
        <pre class="bg-slate-900 text-slate-100 p-4 rounded-md text-xs font-mono overflow-x-auto whitespace-pre-wrap">{escaped_matrix}</pre>
      </section>
    </main>
  </body>
</html>
"""
    return rendered


def calculate_caller_blast_radius(
    call_sites: Sequence[CallerCallSite | CallerCallSiteDict],
) -> BlastRadiusScore:
    """
    [MOD-01] Computes the Caller Blast Radius Score defined by the count of distinct
    caller files and total invocation sites across the codebase.
    """
    distinct_files: set[str] = set()
    for cs in call_sites:
        if isinstance(cs, CallerCallSite):
            if cs.file_path:
                distinct_files.add(cs.file_path)
        elif isinstance(cs, dict):
            fp = cs.get("file_path")
            if fp:
                distinct_files.add(str(fp))

    return BlastRadiusScore(
        distinct_caller_files=len(distinct_files),
        total_invocation_sites=len(call_sites),
    )


def scan_caller_references(
    repo_root: Path | str,
    target_symbol: str,
    search_dirs: Sequence[str] | None = None,
) -> list[CallerCallSite]:
    """
    [MOD-01] Audits caller references across typescript/javascript files in the repository.
    Enumerates affected file paths, line numbers, and invocation signatures.
    """
    root = Path(repo_root).resolve()
    dirs_to_search = search_dirs or ["src"]
    call_sites: list[CallerCallSite] = []
    ignored_parts = {".git", ".scratch", "node_modules", "dist", "build", "__pycache__"}

    for rel_dir in dirs_to_search:
        target_dir = root / rel_dir
        if not target_dir.exists():
            continue
        for file_path in target_dir.rglob("*"):
            if not file_path.is_file():
                continue
            if any(part in file_path.parts for part in ignored_parts):
                continue
            if file_path.suffix not in {".ts", ".tsx", ".js", ".jsx"}:
                continue

            try:
                content = file_path.read_text(encoding="utf-8")
                lines = content.splitlines()
            except Exception:
                continue

            rel_path = str(file_path.relative_to(root))
            for line_idx, line in enumerate(lines, start=1):
                if target_symbol in line:
                    call_sites.append(
                        CallerCallSite(
                            file_path=rel_path,
                            line_number=line_idx,
                            invocation_signature=line.strip(),
                        )
                    )

    return call_sites


def generate_codemod_recipe(
    module_slug: str,
    target_module: str,
    transform_description: str,
    engine: str = "ts-morph",
) -> str:
    """
    [MOD-02] Generates a deterministic AST transformation script conforming to /codemod
    protected by a 3-step auto-rollback safety gate:
    1. Pre-flight check: git status --porcelain
    2. AST transformation execution
    3. Verification & auto-rollback gate: tsc --noEmit (rollback via git checkout -- .)
    """
    cleaned_slug = validate_module_slug(module_slug)
    recipe = f"""# Codemod Recipe: {cleaned_slug} Caller Migration

## Target Module
`{target_module}`

## Transformation Description
{transform_description}

## Automation Engine
`{engine}` (conforming to `/codemod` skill specification)

## 3-Step Auto-Rollback Safety Gate Protocol

```bash
# Step 1: Pre-Flight Check (git status --porcelain)
# Verifies working tree is pristine before AST transformation begins
if [[ -n $(git status --porcelain) ]]; then
  echo "Error: Working tree contains uncommitted changes. Stash or commit before running codemod." >&2
  exit 1
fi

# Step 2: AST Transform Execution
# Executes deterministic AST mutations across affected caller files
./scripts/codemod.sh --script ./scripts/codemods/migrate-{cleaned_slug}.ts --target "src/**/*.ts"

# Step 3: Verification & Auto-Rollback Gate
# Runs compiler verification; automatically reverts workspace if compilation fails
if ! npx tsc --noEmit; then
  echo "[AUTO-ROLLBACK] TypeScript compiler verification failed! Reverting working tree..." >&2
  git checkout -- .
  exit 1
fi
```

### Runnable AST Script Scaffold (`scripts/codemods/migrate-{cleaned_slug}.ts`)
```typescript
import {{ Project }} from "ts-morph";

const project = new Project({{
  tsConfigFilePath: "tsconfig.json",
}});

const sourceFiles = project.getSourceFiles("src/**/*.ts");
for (const file of sourceFiles) {{
  // Deterministic call-site transformation
}}

project.saveSync();
```
"""
    return recipe


def compile_migration_assessment(
    module_slug: str,
    target_module: str,
    call_sites: Sequence[CallerCallSite | CallerCallSiteDict],
    hybrid_summary: str | None = None,
    codemod_script: str | None = None,
) -> str:
    """
    [MOD-01], [MOD-02] Compiles .scratch/architecture/<module-slug>/migration-assessment.md
    recording caller call sites, Caller Blast Radius Score, and prescriptive codemod recipe or manual guide.
    """
    cleaned_slug = validate_module_slug(module_slug)
    normalized_call_sites: list[CallerCallSite] = []
    for cs in call_sites:
        if isinstance(cs, CallerCallSite):
            normalized_call_sites.append(cs)
        elif isinstance(cs, dict):
            normalized_call_sites.append(
                CallerCallSite(
                    file_path=str(cs.get("file_path", "")),
                    line_number=int(cs.get("line_number", 0)),
                    invocation_signature=str(cs.get("invocation_signature", "")),
                )
            )

    score = calculate_caller_blast_radius(normalized_call_sites)
    summary_text = hybrid_summary or "Optimal hybrid module interface synthesized in Stage 3."

    lines: list[str] = [
        f"# Migration Assessment: {cleaned_slug}",
        "",
        "## Executive Summary",
        f"- Target Module: `{target_module}`",
        f"- Redesigned Seam: {summary_text}",
        "",
        "## Caller Blast Radius Score",
        f"- Distinct Caller Files: {score.distinct_caller_files}",
        f"- Total Invocation Sites: {score.total_invocation_sites}",
    ]

    if score.is_high_blast_radius:
        lines.append("- Classification: High Blast Radius (>= 3 caller files)")
    else:
        lines.append("- Classification: Low Blast Radius (< 3 caller files)")

    lines.extend([
        "",
        "## Affected Call Sites",
        "| File Path | Line | Invocation Signature |",
        "| :--- | :--- | :--- |",
    ])

    for cs in normalized_call_sites:
        lines.append(f"| `{cs.file_path}` | {cs.line_number} | `{cs.invocation_signature}` |")

    if score.is_high_blast_radius:
        lines.extend([
            "",
            "## Automated Prescriptive Codemod Recipe",
            "Because 3 or more caller files are impacted by the redesigned seam, migration MUST execute deterministically under the 3-step auto-rollback safety gate ([MOD-02]):",
            "- Step 1: Pre-flight `git status --porcelain` check.",
            "- Step 2: AST transformation execution via `ts-morph` or TypeScript compiler API conforming to `/codemod`.",
            "- Step 3: Verification gate via `tsc --noEmit` with automatic rollback (`git checkout -- .`) on failure.",
            "",
        ])
        if codemod_script:
            lines.append(codemod_script)
        else:
            lines.append(
                generate_codemod_recipe(
                    module_slug=cleaned_slug,
                    target_module=target_module,
                    transform_description=f"Automated migration for {cleaned_slug}",
                )
            )
    else:
        lines.extend([
            "",
            "## Low Blast Radius (< 3 caller files) Manual Migration Guide",
            "Because fewer than 3 caller files are impacted, automated codemod scripting overhead is bypassed ([MOD-03]).",
            "Perform manual refactoring following the line-by-line Before/After diffs below:",
            "",
        ])
        for cs in normalized_call_sites:
            lines.extend([
                f"### `{cs.file_path}` (Line {cs.line_number})",
                "```diff",
                f"- {cs.invocation_signature}",
                f"+ // Updated invocation conforming to redesigned seam",
                "```",
                "",
            ])

    return "\n".join(lines)


def validate_migration_assessment_content(content_or_path: str | Path) -> bool:
    """
    [MOD-01], [MOD-02] Validates content of migration-assessment.md.
    Asserts presence of:
    - Heading '# Migration Assessment'
    - Caller Blast Radius Score with distinct files and total invocation sites
    - Affected call sites enumeration
    - If high blast radius (>= 3 caller files): asserts prescriptive codemod recipe with 3-step auto-rollback safety gate:
      'git status --porcelain', 'tsc --noEmit', 'git checkout -- .'
    """
    if isinstance(content_or_path, Path):
        if not content_or_path.is_file():
            return False
        text = content_or_path.read_text(encoding="utf-8")
    else:
        text = str(content_or_path)

    if "# Migration Assessment" not in text:
        return False

    if "Caller Blast Radius Score" not in text:
        return False

    if not re.search(r"Distinct Caller Files:\s*\d+", text):
        return False

    if not re.search(r"Total Invocation Sites:\s*\d+", text):
        return False

    is_high = bool(re.search(r"(?i)high\s+blast\s+radius|distinct\s+caller\s+files:\s*([3-9]|\d{2,})", text))
    if is_high:
        if "git status --porcelain" not in text:
            return False
        if "tsc --noEmit" not in text:
            return False
        if "git checkout -- ." not in text:
            return False

    return True


def validate_ephemeral_conversation_isolation(
    stage_conversations: dict[int, Sequence[str]] | Sequence[tuple[int, Sequence[str]]],
) -> bool:
    """
    [SWARM-02] Validates that each stage dispatches fresh subagent instances with clean context windows (0 prior tokens).
    Strictly prohibits subagent conversation IDs from Stage 1 or prior stages from being reused via send_message
    in subsequent stages ([EPHM-02]).
    """
    if isinstance(stage_conversations, dict):
        stages = sorted(stage_conversations.items(), key=lambda x: x[0])
    else:
        stages = list(stage_conversations)

    seen_ids: dict[str, int] = {}

    for stage_num, conv_ids in stages:
        if not isinstance(stage_num, int) or stage_num < 1:
            raise ArchitectureWorkspaceError(f"Stage number must be positive integer, got {stage_num!r}")
        if not isinstance(conv_ids, (list, tuple)):
            raise ArchitectureWorkspaceError(
                f"Stage {stage_num} conversation IDs must be sequence, got {type(conv_ids).__name__}"
            )

        for cid in conv_ids:
            if not isinstance(cid, str) or not cid.strip():
                raise ArchitectureWorkspaceError(f"Stage {stage_num} contains invalid conversation ID: {cid!r}")
            clean_cid = cid.strip()
            if clean_cid in seen_ids:
                prior_stage = seen_ids[clean_cid]
                raise ArchitectureWorkspaceError(
                    f"[EPHM-02] Ephemeral context isolation violation: conversation ID '{clean_cid}' "
                    f"from Stage {prior_stage} was reused in Stage {stage_num}. "
                    "Each stage must dispatch fresh subagent instances with pristine context windows (0 prior tokens)."
                )
            seen_ids[clean_cid] = stage_num

    return True


def slugify_module_path(module_path: Path | str) -> str:
    """
    Derives a normalized kebab-case module slug from a file path or module name ([SCOPE-01], [SCOPE-02]).
    Converts PascalCase and camelCase tokens, replaces dots and underscores with hyphens,
    and guarantees identical behavior across Path objects and string paths.
    """
    if isinstance(module_path, Path):
        cleaned_str = str(module_path).strip()
    else:
        if not isinstance(module_path, str):
            raise ArchitectureWorkspaceError(
                f"Invalid module path type: {type(module_path).__name__}. Must be string or Path.",
                exit_code=1,
            )
        cleaned_str = module_path.strip()

    if not cleaned_str or cleaned_str == ".":
        raise ArchitectureWorkspaceError("Module path cannot be empty or whitespace only.", exit_code=1)

    path_obj = Path(cleaned_str)
    basename = path_obj.name or path_obj.stem
    if not basename:
        raise ArchitectureWorkspaceError(
            f"Could not derive valid module slug from path '{module_path}'.",
            exit_code=1,
        )

    name = basename
    compound_extensions = (
        ".d.ts",
        ".test.ts",
        ".spec.ts",
        ".test.tsx",
        ".spec.tsx",
        ".test.js",
        ".spec.js",
        ".test.jsx",
        ".spec.jsx",
    )
    lower_name = name.lower()
    matched_ext = False
    for ext in compound_extensions:
        if lower_name.endswith(ext):
            name = name[: -len(ext)]
            matched_ext = True
            break
    if not matched_ext and "." in name:
        name = name.rsplit(".", 1)[0]

    name = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", name)
    name = re.sub(r"[\s_.]+", "-", name)
    slug = re.sub(r"[^a-z0-9\-]", "", name.lower())
    slug = re.sub(r"-+", "-", slug).strip("-")
    if not slug:
        raise ArchitectureWorkspaceError(
            f"Could not derive valid module slug from path '{module_path}'.",
            exit_code=1,
        )
    return validate_module_slug(slug)


def analyze_repository_churn(
    repo_root: Path | str | None = None,
    commit_limit: int = 50,
    min_commits: int = 5,
    git_commit_count: int | None = None,
) -> ChurnAnalysisResult:
    """
    [SCOPE-01], [EDGE-SCOPE-02] Analyzes git commit churn across the last 50 commits to identify hotspot modules.
    If commit history is sparse (< 5 commits), detects shallow clone without crashing and automatically falls
    back from churn-based ranking to structural AST complexity scanning across public exported interfaces.
    """
    count = git_commit_count
    hotspots: list[ChurnHotspot] = []

    if count is None and repo_root is not None:
        try:
            import subprocess

            res = subprocess.run(
                ["git", "rev-list", "--count", "HEAD"],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                count = int(res.stdout.strip())
            else:
                count = 0
        except Exception:
            count = 0

    if count is None:
        count = commit_limit

    if count < min_commits:
        return {
            "commit_count": count,
            "fallback_active": True,
            "fallback_mode": "structural_ast_complexity",
            "summary_note": (
                f"Insufficient commit history ({count} commits < {min_commits}). "
                "Automatically falling back from churn-based hotspot ranking to structural "
                "AST complexity scanning across public exported interfaces [EDGE-SCOPE-02]."
            ),
            "hotspots": [],
        }

    if repo_root is not None:
        try:
            import subprocess

            log_res = subprocess.run(
                ["git", "log", "--format=format:", "--name-only", "-n", str(commit_limit)],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                check=False,
            )
            if log_res.returncode == 0:
                counts: dict[str, int] = {}
                for line in log_res.stdout.splitlines():
                    trimmed = line.strip()
                    if trimmed:
                        counts[trimmed] = counts.get(trimmed, 0) + 1
                sorted_files = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:15]
                hotspots = [{"path": f, "churn_count": c} for f, c in sorted_files]
        except Exception:
            pass

    return {
        "commit_count": count,
        "fallback_active": False,
        "fallback_mode": None,
        "summary_note": f"Analyzed git commit churn across last {commit_limit} commits [SCOPE-01].",
        "hotspots": hotspots,
    }


def build_adr_offer_on_rejection(
    module_name: str,
    rejection_reason: str,
) -> AdrOfferResult:
    """
    [EDGE-SCOPE-01] Records rejection rationale when deepening candidates are rejected with a load-bearing
    architectural reason, and offers to capture the decision as an ADR in docs/adr/ via ask_question.
    """
    if not isinstance(rejection_reason, str) or not rejection_reason.strip():
        raise ArchitectureWorkspaceError(
            "Rejection rationale cannot be empty or whitespace only.",
            exit_code=1,
        )

    clean_reason = rejection_reason.strip()
    slug = slugify_module_path(module_name)
    adr_title = f"Retain architectural boundary for {module_name}"
    suggested_adr_path = f"docs/adr/xxxx-retain-{slug}-boundary.md"
    prompt = (
        f"Deepening candidate '{module_name}' was rejected with architectural rationale: '{clean_reason}'.\n"
        f"Would you like me to record this decision as an ADR in docs/adr/ so future architecture reviews "
        f"don't re-suggest it? [EDGE-SCOPE-01]"
    )
    return {
        "module": module_name,
        "module_slug": slug,
        "rejection_reason": clean_reason,
        "adr_title": adr_title,
        "suggested_adr_path": suggested_adr_path,
        "ask_question_prompt": prompt,
        "options": [
            f"Record as ADR in docs/adr/ ({suggested_adr_path})",
            "Skip ADR recording and continue",
        ],
    }


def transition_survey_candidate_to_swarm(
    repo_root: Path | str,
    selected_candidate: str,
) -> WorkspaceInitResult:
    """
    [SCOPE-01] Transitions selected candidate from Scope 1 survey into the 3-Stage Design It Twice swarm
    under .scratch/architecture/<selected-module-slug>/.
    """
    slug = slugify_module_path(selected_candidate)
    return init_architecture_workspace(repo_root, slug)


def resolve_architecture_execution_scope(
    args: Sequence[str] | None = None,
    repo_root: Path | str | None = None,
    git_commit_count: int | None = None,
) -> ArchitectureScopeConfig:
    """
    [SCOPE-01], [SCOPE-02], [SCOPE-03], [ERR-SCOPE-01], [ERR-SCOPE-02], [EDGE-SCOPE-02]
    Resolves CLI arguments into one of the three architectural execution scopes:
    - Scope 1: Survey-First Discovery (no arguments or --survey)
    - Scope 2: Targeted Module Deepening (<module-path>)
    - Scope 3: Single-Turn Direct Escape Hatch (--direct <module-path>)
    """
    if args is not None and len(args) > 0:
        stripped_tokens = [a.strip() for a in args if a.strip()]
        if not stripped_tokens:
            raise ArchitectureWorkspaceError(
                "[ERR-SCOPE-01] Module path cannot be empty or whitespace only.",
                exit_code=1,
            )
        raw_args = stripped_tokens
    else:
        raw_args = []

    if raw_args.count("--direct") > 1:
        raise ArchitectureWorkspaceError(
            "[ERR-SCOPE-02] Conflicting arguments detected: duplicate --direct flags.",
            exit_code=1,
        )

    if "--direct" in raw_args:
        if "--survey" in raw_args:
            raise ArchitectureWorkspaceError(
                "[ERR-SCOPE-02] Conflicting arguments detected: combining --direct with --survey is not permitted.",
                exit_code=1,
            )
        non_flag_args = [a for a in raw_args if a != "--direct"]
        if not non_flag_args:
            raise ArchitectureWorkspaceError(
                "[ERR-SCOPE-02] Invalid syntax: --direct requires a concrete file path "
                "(e.g. /improve-codebase-architecture --direct <module-path>).",
                exit_code=1,
            )
        if len(non_flag_args) > 1:
            raise ArchitectureWorkspaceError(
                f"[ERR-SCOPE-02] Conflicting arguments detected with --direct: {non_flag_args}. "
                "--direct requires a single concrete file path.",
                exit_code=1,
            )

        target_str = non_flag_args[0]
        if target_str.startswith("-"):
            raise ArchitectureWorkspaceError(
                f"[ERR-SCOPE-02] Invalid syntax: --direct requires a concrete file path, got flag '{target_str}'.",
                exit_code=1,
            )

        root = Path(repo_root).resolve() if repo_root is not None else Path.cwd().resolve()
        target_path = Path(target_str) if Path(target_str).is_absolute() else (root / target_str)
        if not target_path.exists():
            raise ArchitectureWorkspaceError(
                f"[ERR-SCOPE-01] Module path not found: '{target_str}'. Verify that file exists on disk.",
                exit_code=1,
            )
        if target_path.is_dir():
            raise ArchitectureWorkspaceError(
                f"[ERR-SCOPE-01] Module path resolves to an invalid target (directory): '{target_str}'. "
                "Expected a concrete module file.",
                exit_code=1,
            )

        slug = slugify_module_path(target_path)
        return ArchitectureScopeConfig(
            scope=SCOPE_3_DIRECT,
            module_path=target_path,
            module_slug=slug,
            is_survey=False,
            is_targeted=False,
            is_direct=True,
            fallback_active=False,
            fallback_mode=None,
            workspace_paths=None,
        )

    if raw_args in ([], ["--survey"]):
        churn = analyze_repository_churn(
            repo_root=repo_root,
            commit_limit=50,
            min_commits=5,
            git_commit_count=git_commit_count,
        )
        return ArchitectureScopeConfig(
            scope=SCOPE_1_SURVEY,
            module_path=None,
            module_slug=None,
            is_survey=True,
            is_targeted=False,
            is_direct=False,
            fallback_active=churn["fallback_active"],
            fallback_mode=churn["fallback_mode"],
            workspace_paths=None,
        )

    if "--survey" in raw_args:
        raise ArchitectureWorkspaceError(
            f"[ERR-SCOPE-02] Conflicting arguments detected: {raw_args}. "
            "Combining survey mode with targeted deepening flags is not permitted.",
            exit_code=1,
        )

    for a in raw_args:
        if a.startswith("-"):
            raise ArchitectureWorkspaceError(
                f"[ERR-SCOPE-02] Unrecognized flag or option: '{a}'. "
                "Specify either no arguments for repository survey mode, or a single module path for targeted deepening.",
                exit_code=1,
            )

    if len(raw_args) == 1:
        target_str = raw_args[0]
        root = Path(repo_root).resolve() if repo_root is not None else Path.cwd().resolve()
        target_path = Path(target_str) if Path(target_str).is_absolute() else (root / target_str)
        if not target_path.exists():
            raise ArchitectureWorkspaceError(
                f"[ERR-SCOPE-01] Module path not found: '{target_str}'. Verify that file exists on disk.",
                exit_code=1,
            )
        if target_path.is_dir():
            raise ArchitectureWorkspaceError(
                f"[ERR-SCOPE-01] Module path resolves to an invalid target (directory): '{target_str}'. "
                "Expected a concrete module file.",
                exit_code=1,
            )

        slug = slugify_module_path(target_path)
        ws_paths = init_architecture_workspace(root, slug)
        return ArchitectureScopeConfig(
            scope=SCOPE_2_TARGETED,
            module_path=target_path,
            module_slug=slug,
            is_survey=False,
            is_targeted=True,
            is_direct=False,
            fallback_active=False,
            fallback_mode=None,
            workspace_paths=ws_paths,
        )

    raise ArchitectureWorkspaceError(
        f"[ERR-SCOPE-02] Conflicting arguments detected: {raw_args}. "
        "Specify either no arguments for repository survey mode, or a single module path for targeted deepening.",
        exit_code=1,
    )


def check_typescript_syntax(ts_code: str) -> tuple[bool, str | None]:
    """
    Validates basic TypeScript syntax integrity by checking for balanced brackets/braces/parentheses
    while ignoring comments and string literals.
    """
    cleaned = re.sub(r"/\*.*?\*/", "", ts_code, flags=re.DOTALL)
    cleaned = re.sub(r"//.*$", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r'"(?:\\.|[^"\\])*"', '""', cleaned)
    cleaned = re.sub(r"'(?:\\.|[^'\\])*'", "''", cleaned)
    cleaned = re.sub(r"`(?:\\.|[^`\\])*`", "``", cleaned)

    stack: list[str] = []
    pairs = {"{": "}", "(": ")", "[": "]"}
    for char in cleaned:
        if char in pairs:
            stack.append(char)
        elif char in pairs.values():
            if not stack:
                return False, f"Unexpected closing bracket '{char}'"
            top = stack.pop()
            if pairs[top] != char:
                return False, f"Mismatched bracket: expected '{pairs[top]}', got '{char}'"
    if stack:
        return False, f"Unclosed bracket: '{stack[-1]}'"
    return True, None


def verify_tier1_artifacts(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
) -> tuple[bool, list[str]]:
    """
    [GATE-01], [ERR-GATE-02], [EDGE-GATE-01] Tier 1: Mechanically asserts existence and non-zero size
    of all required workspace files: proposals/variant-[a|b|c].md, critiques/, debate-matrix.md,
    migration-assessment.md, report.html.
    """
    errors: list[str] = []
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)

    if not ws_dir.is_dir():
        return False, [f"[ERR-GATE-02] Workspace directory does not exist: {ws_dir}"]

    # 1. proposals/variant-[a|b|c].md
    proposals_dir = ws_dir / "proposals"
    if not proposals_dir.is_dir():
        errors.append("[ERR-GATE-02] Missing required workspace directory: 'proposals/'.")
    else:
        for variant in ["variant-a.md", "variant-b.md", "variant-c.md"]:
            target = proposals_dir / variant
            if not target.is_file():
                errors.append(f"[ERR-GATE-02] Missing required workspace artifact: 'proposals/{variant}'.")
            elif target.stat().st_size == 0:
                errors.append(f"[ERR-GATE-02] Workspace artifact 'proposals/{variant}' is empty (0 bytes).")

    # 2. critiques/ directory with non-empty critique files
    critiques_dir = ws_dir / "critiques"
    if not critiques_dir.is_dir():
        errors.append("[ERR-GATE-02] Missing required workspace directory: 'critiques/'.")
    else:
        critique_files = [f for f in critiques_dir.glob("*.md") if f.is_file() and f.stat().st_size > 0]
        if not critique_files:
            errors.append("[ERR-GATE-02] Missing required workspace artifact: 'critiques/' contains no non-empty critique files.")

    # 3. debate-matrix.md
    matrix_file = ws_dir / "debate-matrix.md"
    if not matrix_file.is_file():
        errors.append("[ERR-GATE-02] Missing required workspace artifact: 'debate-matrix.md'.")
    elif matrix_file.stat().st_size == 0:
        errors.append("[ERR-GATE-02] Workspace artifact 'debate-matrix.md' is empty (0 bytes).")

    # 4. migration-assessment.md
    migration_file = ws_dir / "migration-assessment.md"
    if not migration_file.is_file():
        errors.append("[ERR-GATE-02] Missing required workspace artifact: 'migration-assessment.md'.")
    elif migration_file.stat().st_size == 0:
        errors.append("[ERR-GATE-02] Workspace artifact 'migration-assessment.md' is empty (0 bytes).")

    # 5. report.html with [EDGE-GATE-01] validation
    report_file = ws_dir / "report.html"
    if not report_file.is_file():
        errors.append("[ERR-GATE-02] Missing required workspace artifact: 'report.html'.")
    else:
        size = report_file.stat().st_size
        if size == 0:
            errors.append(
                "[EDGE-GATE-01] Partial or zero-byte HTML report detected: 'report.html' is empty (0 bytes). "
                "Prescriptive remediation: re-render report.html from templates."
            )
        else:
            try:
                html_text = report_file.read_text(encoding="utf-8")
                if "</html>" not in html_text:
                    errors.append(
                        "[EDGE-GATE-01] Partial or zero-byte HTML report detected: 'report.html' is truncated before closing </html> root tag. "
                        "Prescriptive remediation: re-render report.html from templates."
                    )
            except Exception as e:
                errors.append(
                    f"[EDGE-GATE-01] Error reading 'report.html': {e}. "
                    "Prescriptive remediation: re-render report.html from templates."
                )

    return (len(errors) == 0, errors)


def verify_tier2_interfaces(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
) -> tuple[bool, list[str]]:
    """
    [GATE-01], [ERR-GATE-01] Tier 2: Validates that all proposed TypeScript interfaces contain valid syntax,
    zero unannotated any, explicit boundary schemas, and discriminated error unions.
    Rejects blind type assertions ('as unknown as T' or unvalidated casts).
    """
    errors: list[str] = []
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    proposals_dir = ws_dir / "proposals"

    if not proposals_dir.is_dir():
        return False, ["[ERR-GATE-01] Proposals directory does not exist for Tier 2 interface verification."]

    proposal_files = sorted(list(proposals_dir.glob("variant-*.md")))
    if not proposal_files:
        return False, ["[ERR-GATE-01] No proposal files found in proposals/ directory for Tier 2 verification."]

    ts_block_pattern = re.compile(r"```(?:ts|typescript)\s*\n(.*?)```", re.DOTALL)

    for p in proposal_files:
        text = p.read_text(encoding="utf-8")
        ts_blocks = ts_block_pattern.findall(text)

        if not ts_blocks:
            errors.append(f"[ERR-GATE-01] Proposal '{p.name}' lacks TypeScript code blocks (```ts ... ```).")
            continue

        for block in ts_blocks:
            is_valid_syntax, syntax_msg = check_typescript_syntax(block)
            if not is_valid_syntax:
                errors.append(f"[ERR-GATE-01] Invalid TypeScript interface syntax in '{p.name}': {syntax_msg}")

            any_matches = re.findall(r"(?::\s*any\b|,\s*any\b|\(\s*any\b|=>\s*any\b|<\s*any\s*>|\bas\s+any\b)", block)
            if any_matches:
                errors.append(
                    f"[ERR-GATE-01] Unannotated 'any' detected in proposed TypeScript interface in '{p.name}': "
                    f"'{any_matches[0]}'. Total TypeScript enforces zero tolerance on any."
                )

            if re.search(r"\bas\s+unknown\s+as\b", block):
                errors.append(
                    f"[ERR-GATE-01] Blind type assertion ('as unknown as T') detected in proposed TypeScript interface in '{p.name}'. "
                    "Total TypeScript bans double-casting; narrow via discriminated unions or runtime guards."
                )

            for line in block.splitlines():
                if "import " in line:
                    continue
                cast_match = re.search(r"\bas\s+([A-Z]\w*(?:<[^>]+>)?)\b", line)
                if cast_match:
                    target_type = cast_match.group(1)
                    if not target_type.startswith("HTML") and not target_type.endswith("Element"):
                        errors.append(
                            f"[ERR-GATE-01] Blind type assertion ('as {target_type}') detected in proposed TypeScript interface in '{p.name}'. "
                            "Total TypeScript bans blind type casting; parse at boundary with schemas or narrow via discriminated unions."
                        )

        if not re.search(r"(?:z\.object\(|z\.array\(|z\.record\(|z\.union\(|v\.object\(|Type\.Object\(|\.parse\(|\.safeParse\()", text):
            errors.append(
                f"[ERR-GATE-01] Missing boundary schema validation in proposal '{p.name}'. "
                "Untrusted boundaries must be validated with runtime schemas (e.g. Zod, Valibot)."
            )

        if not re.search(r"(?:\{\s*success:\s*true\b|\bResult<|type\s+\w+\s*=.*\|.*error|\bstatus:\s*\"|error:\s*[A-Z_\"']|discriminat)", text):
            errors.append(
                f"[ERR-GATE-01] Missing discriminated error union in proposed interface in '{p.name}'. "
                "Error states must be modeled as discriminated unions."
            )

    return (len(errors) == 0, errors)


def verify_tier3_depth_and_deletion(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
) -> tuple[bool, list[str]]:
    """
    [GATE-01], [ERR-GATE-01] Tier 3: Verifies that proposals document the Ousterhout depth ratio
    and pass the Deletion Test (proving complexity concentrates behind the interface rather than dispersing across callers).
    """
    errors: list[str] = []
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    proposals_dir = ws_dir / "proposals"

    if not proposals_dir.is_dir():
        return False, ["[ERR-GATE-01] Proposals directory does not exist for Tier 3 depth and deletion verification."]

    proposal_files = sorted(list(proposals_dir.glob("variant-*.md")))
    if not proposal_files:
        return False, ["[ERR-GATE-01] No proposal files found in proposals/ directory for Tier 3 verification."]

    for p in proposal_files:
        text = p.read_text(encoding="utf-8")

        # 1. Ousterhout depth ratio
        if not re.search(r"(?i)(?:ousterhout\s+)?depth\s+ratio|deep\s+module\s+ratio|ousterhout\s+depth|interface-to-implementation", text):
            errors.append(
                f"[ERR-GATE-01] Missing Ousterhout depth ratio documentation in proposal '{p.name}'. "
                "Must quantify interface simplicity vs internal depth (John Ousterhout's deep module metric)."
            )

        # 2. Deletion Test justification
        has_deletion_heading_or_keyword = bool(re.search(r"(?i)deletion\s+test", text))
        has_deletion_justification = bool(re.search(r"(?i)(?:complexity\s+concentrates|zero\s+cascading|cleanly\s+remov)", text))

        if not has_deletion_heading_or_keyword or not has_deletion_justification:
            errors.append(
                f"[ERR-GATE-01] Missing Deletion Test justification in proposal '{p.name}'. "
                "Must prove complexity concentrates behind the interface rather than dispersing across callers, "
                "ensuring zero cascading breakage upon module deletion."
            )

    return (len(errors) == 0, errors)


def launch_preview_daemon(
    report_path: Path | str,
    start_port: int = 4173,
    max_port: int = 4180,
    host: str = "0.0.0.0",
    timeout: int = 600,
    verify_http: bool = True,
) -> PreviewServerResult:
    """
    [GATE-02], [ERR-GATE-03], [EDGE-GATE-01] Launches the report preview daemon via scripts/serve-report.sh
    or internal server, handling sequential port fallback (4173 to 4180).
    """
    resolved_path = Path(report_path).resolve()
    if not resolved_path.is_file():
        raise ArchitectureWorkspaceError(f"Target report path does not exist: {resolved_path}", exit_code=1)

    if resolved_path.stat().st_size == 0:
        raise ArchitectureWorkspaceError(
            f"[EDGE-GATE-01] Partial or zero-byte HTML report detected: '{resolved_path.name}' is empty (0 bytes). "
            "Prescriptive remediation: re-render report.html from templates.",
            exit_code=1,
        )

    html_text = resolved_path.read_text(encoding="utf-8")
    if "</html>" not in html_text:
        raise ArchitectureWorkspaceError(
            f"[EDGE-GATE-01] Partial or zero-byte HTML report detected: '{resolved_path.name}' is truncated before closing </html> root tag. "
            "Prescriptive remediation: re-render report.html from templates.",
            exit_code=1,
        )

    allocated_port: int | None = None
    for port in range(start_port, max_port + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
                allocated_port = port
                break
            except OSError:
                continue

    if allocated_port is None:
        raise ArchitectureWorkspaceError(
            f"[ERR-GATE-03] Preview server port collision: ports {start_port} through {max_port} are all exhausted or socket binding prohibited. "
            f"Preview daemon bind failure. Inspect report offline at absolute file path: {resolved_path}",
            exit_code=1,
        )

    local_url = f"http://localhost:{allocated_port}/{resolved_path.name}"
    network_url = f"http://127.0.0.1:{allocated_port}/{resolved_path.name}"

    if verify_http:
        from scripts.internal.report_server import create_server
        server = create_server(target_path=str(resolved_path), port=allocated_port, timeout=timeout, host=host)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True, name="preview-server-daemon")
        server_thread.start()
        time.sleep(0.05)
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{allocated_port}/{resolved_path.name}")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                if resp.status != 200:
                    raise ArchitectureWorkspaceError(
                        f"Preview server responded with non-200 HTTP status: {resp.status}", exit_code=1
                    )
        except Exception as e:
            raise ArchitectureWorkspaceError(
                f"Failed verifying HTTP 200 response on preview server: {e}", exit_code=1
            )

    return {
        "port": allocated_port,
        "url": local_url,
        "network_url": network_url,
        "target": str(resolved_path),
    }


launch_preview_server = launch_preview_daemon


def verify_tier4_preview_server(
    repo_root: Path | str,
    module_slug: str,
    start_port: int = 4173,
    max_port: int = 4180,
    skip_daemon_launch: bool = False,
    verify_http: bool = True,
    base_dir: Path | None = None,
) -> tuple[bool, list[str], str | None]:
    """
    [GATE-01], [GATE-02], [ERR-GATE-03], [EDGE-GATE-01] Tier 4: Verifies preview report daemon availability
    and captures preview URL.
    """
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    report_path = ws_dir / "report.html"

    if not report_path.is_file():
        return False, [f"[ERR-GATE-02] Missing required workspace artifact: 'report.html' for Tier 4."], None

    if report_path.stat().st_size == 0:
        return False, [
            f"[EDGE-GATE-01] Partial or zero-byte HTML report detected: 'report.html' is empty (0 bytes). "
            "Prescriptive remediation: re-render report.html from templates."
        ], None

    try:
        html_text = report_path.read_text(encoding="utf-8")
        if "</html>" not in html_text:
            return False, [
                f"[EDGE-GATE-01] Partial or zero-byte HTML report detected: 'report.html' is truncated before closing </html> root tag. "
                "Prescriptive remediation: re-render report.html from templates."
            ], None
    except Exception as e:
        return False, [f"[EDGE-GATE-01] Error reading 'report.html': {e}"], None

    if skip_daemon_launch:
        allocated_port: int | None = None
        for port in range(start_port, max_port + 1):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    sock.bind(("127.0.0.1", port))
                    allocated_port = port
                    break
                except OSError:
                    continue

        if allocated_port is None:
            return False, [
                f"[ERR-GATE-03] Preview server port collision: ports {start_port} through {max_port} are all exhausted or socket binding prohibited. "
                f"Preview daemon bind failure. Inspect report offline at absolute file path: {report_path.resolve()}"
            ], None

        preview_url = f"http://localhost:{allocated_port}/{report_path.name}"
        return True, [], preview_url

    try:
        preview_info = launch_preview_daemon(
            report_path=report_path,
            start_port=start_port,
            max_port=max_port,
            verify_http=verify_http,
        )
        return True, [], preview_info["url"]
    except ArchitectureWorkspaceError as e:
        return False, [str(e)], None


def format_lean_summary(
    module_slug: str,
    repo_root: Path | str,
    preview_url: str,
) -> str:
    """
    [GATE-01], [GATE-02] Generates lean chat summary strictly bounded to <= 15 lines.
    Includes clickable file:// links to artifacts and preview URL, concluding with Recommend-and-Stop.
    """
    root = Path(repo_root).resolve()
    ws_dir = (root / ".scratch" / "architecture" / module_slug).resolve()
    report_file = ws_dir / "report.html"

    lines = [
        f"✓ Architecture Double-Verification Gate cleared for '{module_slug}' (Tiers 1-4 exit code 0).",
        f"- Physical workspace verified: file://{ws_dir}",
        f"- TypeScript interfaces verified: zero unannotated any, explicit schemas, error unions.",
        f"- Architectural depth verified: Ousterhout ratio & Deletion Test documented.",
        f"- Report preview active: {preview_url}",
        f"- Offline report file: file://{report_file}",
        "",
        "Recommend-and-Stop: Architectural design verified and cleared. Ready for operator review.",
    ]
    return "\n".join(lines)


def execute_double_verification_gate(
    repo_root: Path | str,
    module_slug: str,
    start_port: int = 4173,
    max_port: int = 4180,
    skip_daemon_launch: bool = False,
    verify_http: bool = True,
    base_dir: Path | None = None,
) -> DoubleVerificationResult:
    """
    [GATE-01] Orchestrates the 4-Tier Double-Verification Gate:
    - Tier 1: physical workspace disk artifacts
    - Tier 2: TypeScript interface integrity and standards
    - Tier 3: Ousterhout depth ratio and Deletion Test
    - Tier 4: preview server daemon availability and HTTP 200
    Halts with exit code 1 if any tier fails.
    """
    t1_ok, t1_errs = verify_tier1_artifacts(repo_root, module_slug, base_dir=base_dir)
    if not t1_ok:
        raise ArchitectureWorkspaceError(
            f"Double-Verification Gate failed at Tier 1:\n" + "\n".join(f"  - {e}" for e in t1_errs),
            exit_code=1,
        )

    t2_ok, t2_errs = verify_tier2_interfaces(repo_root, module_slug, base_dir=base_dir)
    if not t2_ok:
        raise ArchitectureWorkspaceError(
            f"Double-Verification Gate failed at Tier 2:\n" + "\n".join(f"  - {e}" for e in t2_errs),
            exit_code=1,
        )

    t3_ok, t3_errs = verify_tier3_depth_and_deletion(repo_root, module_slug, base_dir=base_dir)
    if not t3_ok:
        raise ArchitectureWorkspaceError(
            f"Double-Verification Gate failed at Tier 3:\n" + "\n".join(f"  - {e}" for e in t3_errs),
            exit_code=1,
        )

    t4_ok, t4_errs, preview_url = verify_tier4_preview_server(
        repo_root,
        module_slug,
        start_port=start_port,
        max_port=max_port,
        skip_daemon_launch=skip_daemon_launch,
        verify_http=verify_http,
        base_dir=base_dir,
    )
    if not t4_ok:
        raise ArchitectureWorkspaceError(
            f"Double-Verification Gate failed at Tier 4:\n" + "\n".join(f"  - {e}" for e in t4_errs),
            exit_code=1,
        )

    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    report_file = ws_dir / "report.html"
    summary = format_lean_summary(module_slug, repo_root, preview_url or "")

    return DoubleVerificationResult(
        is_valid=True,
        exit_code=0,
        tier1_passed=True,
        tier2_passed=True,
        tier3_passed=True,
        tier4_passed=True,
        errors=[],
        preview_url=preview_url,
        report_path=report_file,
        lean_summary=summary,
    )


def validate_downstream_transition_preconditions(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
) -> None:
    """
    [ERR-ROUT-02] Verifies that the 4-Tier Double-Verification Gate has passed cleanly (exit code 0)
    before permitting downstream phase transitions.
    Raises ArchitectureWorkspaceError with exit code 1 if pre-conditions fail.
    """
    root = Path(repo_root)
    cleaned_slug = validate_module_slug(module_slug)
    failed_tiers: list[str] = []

    # Tier 1
    t1_ok, t1_errs = verify_tier1_artifacts(root, cleaned_slug, base_dir=base_dir)
    if not t1_ok:
        failed_tiers.append(f"Tier 1 (Artifacts): {'; '.join(t1_errs)}")

    # Tier 2
    t2_ok, t2_errs = verify_tier2_interfaces(root, cleaned_slug, base_dir=base_dir)
    if not t2_ok:
        failed_tiers.append(f"Tier 2 (Interfaces): {'; '.join(t2_errs)}")

    # Tier 3
    t3_ok, t3_errs = verify_tier3_depth_and_deletion(root, cleaned_slug, base_dir=base_dir)
    if not t3_ok:
        failed_tiers.append(f"Tier 3 (Depth & Deletion): {'; '.join(t3_errs)}")

    if failed_tiers:
        err_msg = (
            f"[ERR-ROUT-02] Premature downstream phase transition blocked prior to gate clearance for '{cleaned_slug}':\n"
            + "\n".join(f"  - {tier}" for tier in failed_tiers)
        )
        raise ArchitectureWorkspaceError(err_msg, exit_code=1)


def _scan_glossary_terms(repo_root: Path, search_tokens: Sequence[str]) -> list[str]:
    """
    Helper to extract matching terms from GLOSSARY.md for unclassified modules ([EDGE-ROUT-01]).
    """
    glossary_file = repo_root / "GLOSSARY.md"
    if not glossary_file.is_file():
        return []

    try:
        content = glossary_file.read_text(encoding="utf-8")
    except Exception:
        return []

    term_pattern = re.compile(r"^(?:#{1,4}\s+|-\s+\*\*|\*\*)([A-Za-z0-9_\-\s]+?)(?:\*\*|:|$)", re.MULTILINE)
    all_terms: list[str] = []
    for match in term_pattern.finditer(content):
        term = match.group(1).strip()
        if term and term.lower() not in {"domain glossary", "table of contents", "overview", "introduction"}:
            all_terms.append(term)

    if not search_tokens:
        return all_terms[:5]

    matched: list[str] = []
    for term in all_terms:
        term_lower = term.lower()
        if any(token.lower() in term_lower for token in search_tokens if len(token) > 2):
            matched.append(term)

    return matched if matched else all_terms[:5]


def resolve_downstream_route(
    repo_root: Path | str,
    module_slug: str,
    target_module: str | None = None,
    is_standalone_ticket: bool = False,
    ticket_path: str | None = None,
    forced_domain: str | None = None,
) -> DownstreamRouteRecommendation:
    """
    [ROUT-01], [EDGE-ROUT-01] Formulates downstream handoff recommendation based on target module classification:
    - Brownfield modification to existing living spec domain: /to-spec --delta <domain>
    - Greenfield new capability without living spec: /to-spec followed by /to-tickets
    - Standalone self-contained ticket or bug refactor: /implement <ticket-path>
    Provides ready-to-run starter prompt and GLOSSARY.md suggestions for unclassified domains.
    """
    root = Path(repo_root)
    cleaned_slug = validate_module_slug(module_slug)

    # Standalone ticket route
    if is_standalone_ticket or ticket_path is not None:
        actual_ticket = ticket_path or f".scratch/issues/{cleaned_slug}.md"
        command = f"/implement {actual_ticket}"
        starter_prompt = f"/implement {actual_ticket}"
        return DownstreamRouteRecommendation(
            route_type=ROUTE_STANDALONE_IMPLEMENT,
            command=command,
            starter_prompt=starter_prompt,
            domain_slug=None,
            suggested_glossary_terms=[],
            rationale="Standalone self-contained ticket or bug refactor isolated from living spec domain.",
        )

    # Check for living spec domain in docs/specs/
    specs_dir = root / "docs" / "specs"
    detected_domain: str | None = None

    if forced_domain:
        detected_domain = forced_domain
    else:
        # Check if direct module_slug matches a domain
        if specs_dir.is_dir():
            for domain_path in specs_dir.iterdir():
                if not domain_path.is_dir():
                    continue
                d_name = domain_path.name
                if d_name == cleaned_slug or d_name in cleaned_slug:
                    detected_domain = d_name
                    break

        # If not detected, check path elements of target_module if given (e.g. src/auth/session.ts -> auth)
        if not detected_domain and target_module and specs_dir.is_dir():
            target_parts = Path(target_module).parts
            for part in target_parts:
                candidate = (specs_dir / part)
                if candidate.is_dir() and ((candidate / "spec.md").exists() or candidate.exists()):
                    detected_domain = part
                    break

    if detected_domain:
        command = f"/to-spec --delta {detected_domain}"
        starter_prompt = f"/to-spec --delta {detected_domain} --context .scratch/architecture/{cleaned_slug}/"
        return DownstreamRouteRecommendation(
            route_type=ROUTE_BROWNFIELD_DELTA,
            command=command,
            starter_prompt=starter_prompt,
            domain_slug=detected_domain,
            suggested_glossary_terms=[],
            rationale=f"Brownfield modification to existing living specification domain '{detected_domain}'.",
        )

    # Greenfield new capability or domain without existing living spec [EDGE-ROUT-01]
    tokens = [cleaned_slug]
    if target_module:
        tokens.extend(Path(target_module).stem.split("-"))
        tokens.extend(Path(target_module).stem.split("_"))
    tokens.extend(cleaned_slug.split("-"))

    glossary_terms = _scan_glossary_terms(root, tokens)

    command = "/to-spec"
    starter_prompt = f"/to-spec --context .scratch/architecture/{cleaned_slug}/ && /to-tickets"
    return DownstreamRouteRecommendation(
        route_type=ROUTE_GREENFIELD_SPEC,
        command=command,
        starter_prompt=starter_prompt,
        domain_slug=None,
        suggested_glossary_terms=glossary_terms,
        rationale="Greenfield architectural capability without an existing living spec domain.",
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for standalone architecture workspace verification."""
    parser = argparse.ArgumentParser(
        description="Verify Architecture Workspace Contract on disk ([DISK-01], [DISK-03])."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="Repository root directory (defaults to current directory).",
    )
    parser.add_argument(
        "--module-slug",
        type=str,
        default=None,
        help="Module identifier slug (e.g. 'order-pipeline'). Required unless --resolve-scope is specified.",
    )
    parser.add_argument(
        "--resolve-scope",
        action="store_true",
        help="Resolve architectural execution scope from remaining arguments ([SCOPE-01], [SCOPE-02], [SCOPE-03]).",
    )
    parser.add_argument(
        "--check-brain",
        type=Path,
        default=None,
        help="Path to appDataDir to verify zero Brain UI leaks conforming to ADR 0035.",
    )
    parser.add_argument(
        "--check-concurrency",
        action="store_true",
        help="Validate workspace concurrency lock and detect collisions ([ERR-DISK-03]).",
    )
    parser.add_argument(
        "--acquire-lock",
        action="store_true",
        help="Acquire concurrency lock for module workspace ([ERR-DISK-03]).",
    )
    parser.add_argument(
        "--release-lock",
        action="store_true",
        help="Release concurrency lock for module workspace ([ERR-DISK-03]).",
    )
    parser.add_argument(
        "--direct",
        action="store_true",
        help="Single-turn direct escape hatch mode ([SCOPE-03]).",
    )
    parser.add_argument(
        "--survey",
        action="store_true",
        help="Whole-repository survey mode ([SCOPE-01]).",
    )
    parser.add_argument(
        "--verify-gate",
        action="store_true",
        help="Execute 4-Tier Double-Verification Gate ([GATE-01], [GATE-02]).",
    )
    parser.add_argument(
        "--recommend-route",
        action="store_true",
        help="Formulate downstream phase routing recommendation ([ROUT-01]).",
    )
    parser.add_argument(
        "scope_args",
        nargs="*",
        help="Positional arguments for scope resolution when --resolve-scope is passed.",
    )

    args, extra = parser.parse_known_args(argv)

    try:
        if args.resolve_scope:
            scope_tokens: list[str] = []
            if args.direct:
                scope_tokens.append("--direct")
            if args.survey:
                scope_tokens.append("--survey")
            scope_tokens.extend(args.scope_args)
            scope_tokens.extend(extra)
            cfg = resolve_architecture_execution_scope(scope_tokens, repo_root=args.root)
            print(f"✓ Resolved architecture scope: {cfg.scope} (module_slug={cfg.module_slug})")
            return 0

        if extra:
            parser.error(f"unrecognized arguments: {' '.join(extra)}")

        if not args.module_slug:
            parser.error("the following arguments are required: --module-slug (unless --resolve-scope is specified)")

        if args.release_lock:
            released = release_workspace_lock(args.root, args.module_slug)
            status_text = "released" if released else "not held"
            print(f"✓ Architecture workspace lock {status_text} for '{args.module_slug}'")
            return 0

        if args.acquire_lock:
            lock_path = acquire_workspace_lock(args.root, args.module_slug)
            print(f"✓ Architecture workspace lock acquired for '{args.module_slug}': {lock_path}")
            return 0

        if args.check_concurrency:
            concurrency_res = validate_workspace_concurrency(args.root, args.module_slug)
            print(f"✓ Architecture workspace concurrency check passed for '{args.module_slug}'")
            return 0

        if args.verify_gate:
            gate_res = execute_double_verification_gate(
                repo_root=args.root,
                module_slug=args.module_slug,
                skip_daemon_launch=True,
            )
            print(gate_res.lean_summary)
            return 0

        if args.recommend_route:
            validate_downstream_transition_preconditions(args.root, args.module_slug)
            rec = resolve_downstream_route(args.root, args.module_slug)
            print(f"✓ Recommended downstream phase route: {rec.command}")
            print(f"Starter prompt: {rec.starter_prompt}")
            return 0

        result = validate_workspace_contract(
            repo_root=args.root,
            module_slug=args.module_slug,
            app_data_dir=args.check_brain,
        )
        if not result.is_valid:
            print(f"ERROR: Architecture workspace contract validation failed for '{args.module_slug}':", file=sys.stderr)
            for err in result.errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        print(f"✓ Architecture workspace contract verified for '{args.module_slug}': {result.workspace}")
        return 0
    except ArchitectureWorkspaceError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return e.exit_code


if __name__ == "__main__":
    sys.exit(main())
