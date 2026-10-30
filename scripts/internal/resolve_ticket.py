#!/usr/bin/env python3
"""
scripts/internal/resolve_ticket.py
Core execution engine for Atomic Ticket Resolution CLI Helper.
Zero third-party dependencies; implements [RES-01], [RES-02], and [PRUNE-01].
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any, Iterator, NamedTuple, Sequence

# Ensure repository root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    from scripts.internal.verify_integrity import ManifestValidator
except ImportError:
    from verify_integrity import ManifestValidator  # type: ignore[no-redef]

try:
    from scripts.internal.execution_state import (
        STAGE_5_COMMIT_AND_RESOLVE,
        complete_execution_state,
        load_execution_state,
        parse_ticket_blockers,
        scan_scratch_tickets,
    )
except ImportError:
    try:
        from execution_state import (  # type: ignore[no-redef]
            STAGE_5_COMMIT_AND_RESOLVE,
            complete_execution_state,
            load_execution_state,
            parse_ticket_blockers,
            scan_scratch_tickets,
        )
    except ImportError:
        STAGE_5_COMMIT_AND_RESOLVE = "STAGE_5_COMMIT_AND_RESOLVE"
        load_execution_state = None  # type: ignore[assignment]
        complete_execution_state = None  # type: ignore[assignment]
        parse_ticket_blockers = None  # type: ignore[assignment]
        scan_scratch_tickets = None  # type: ignore[assignment]


class CliFlagValidationResult:
    """
    [ERR-CHECK-01] Structured outcome of CLI flag validation for /implement-spec and resolve-ticket.
    Validates mutually exclusive execution flags (--auto and --step) and provides actionable usage diagnostics.
    """
    is_valid: bool
    exit_code: int
    flags: dict[str, bool]
    diagnostic: str

    def __init__(
        self,
        is_valid: bool,
        exit_code: int,
        flags: dict[str, bool],
        diagnostic: str,
    ) -> None:
        self.is_valid = is_valid
        self.exit_code = exit_code
        self.flags = flags
        self.diagnostic = diagnostic

    @property
    def message(self) -> str:
        return self.diagnostic

    @property
    def ok(self) -> bool:
        return self.is_valid

    def __bool__(self) -> bool:
        return self.is_valid

    def __iter__(self) -> Iterator[bool | dict[str, Any] | str]:
        return iter((self.is_valid, self.flags, self.diagnostic))

    def __getitem__(self, index: int) -> bool | dict[str, Any] | str:
        return (self.is_valid, self.flags, self.diagnostic)[index]

    def __len__(self) -> int:
        return 3

    def __repr__(self) -> str:
        return (
            f"CliFlagValidationResult(is_valid={self.is_valid}, "
            f"exit_code={self.exit_code}, flags={self.flags}, diagnostic={self.diagnostic!r})"
        )


def validate_cli_flags(
    argv_or_args: Sequence[str] | argparse.Namespace | dict[str, Any] | None = None,
    *,
    auto: bool | None = None,
    step: bool | None = None,
    exit_on_error: bool = False,
) -> CliFlagValidationResult:
    """
    [ERR-CHECK-01] Validates CLI execution flags for mutual exclusion.
    Specifically rejects conflicting combinations (e.g. passing both --auto and --step)
    with exit code 1 and actionable usage guidance.
    """
    auto_val: bool = False
    step_val: bool = False

    if auto is not None or step is not None:
        auto_val = bool(auto)
        step_val = bool(step)
    elif argv_or_args is not None:
        if isinstance(argv_or_args, argparse.Namespace):
            auto_val = bool(getattr(argv_or_args, "auto", False))
            step_val = bool(getattr(argv_or_args, "step", False))
        elif isinstance(argv_or_args, dict):
            auto_val = bool(argv_or_args.get("auto", False))
            step_val = bool(argv_or_args.get("step", False))
        elif isinstance(argv_or_args, (list, tuple)):
            for item in argv_or_args:
                if not isinstance(item, str):
                    continue
                if item == "--auto" or item.startswith("--auto="):
                    auto_val = True
                elif item == "--step" or item.startswith("--step="):
                    step_val = True
        elif isinstance(argv_or_args, str):
            tokens = argv_or_args.split()
            auto_val = "--auto" in tokens
            step_val = "--step" in tokens
    else:
        for arg in sys.argv[1:]:
            if arg == "--auto" or arg.startswith("--auto="):
                auto_val = True
            elif arg == "--step" or arg.startswith("--step="):
                step_val = True

    flags: dict[str, bool] = {"auto": auto_val, "step": step_val}

    if auto_val and step_val:
        diagnostic = (
            "🛑 [ERR-CHECK-01] Mutually exclusive flags: '--auto' (full lifecycle cruise control) "
            "and '--step' (single-ticket pause) cannot be used together. "
            "Select either '--auto' for automated progression or '--step' for single-ticket step execution."
        )
        if exit_on_error:
            sys.stderr.write(diagnostic + "\n")
            sys.exit(1)
        return CliFlagValidationResult(
            is_valid=False,
            exit_code=1,
            flags=flags,
            diagnostic=diagnostic,
        )

    if auto_val:
        diagnostic = "🚀 [CHECK-02] Autonomous advancement mode (--auto) active."
        return CliFlagValidationResult(
            is_valid=True,
            exit_code=0,
            flags=flags,
            diagnostic=diagnostic,
        )

    if step_val:
        diagnostic = "🛑 [CHECK-03] Single-step execution mode (--step) active."
        return CliFlagValidationResult(
            is_valid=True,
            exit_code=0,
            flags=flags,
            diagnostic=diagnostic,
        )

    diagnostic = "Default sequential execution mode active."
    return CliFlagValidationResult(
        is_valid=True,
        exit_code=0,
        flags=flags,
        diagnostic=diagnostic,
    )


class DagCycleResult(NamedTuple):
    has_cycle: bool
    cycles: list[list[str]]
    diagnostic: str

    def __bool__(self) -> bool:
        return self.has_cycle


def detect_dag_cycles(
    target: Path | str | Sequence[dict[str, Any]] | None = None,
    ignore_resolved: bool = False,
) -> DagCycleResult:
    """
    [ERR-DRAIN-01] Deterministic DAG cycle detection for task graphs.
    Identifies dependency cycles and returns structured DagCycleResult with actionable
    cycle trace diagnostics.
    """
    tickets: list[dict[str, Any]] = []
    if target is None:
        target = REPO_ROOT

    if isinstance(target, (list, tuple)):
        tickets = [dict(t) for t in target if isinstance(t, dict)]
    else:
        p = Path(target).resolve()
        if p.is_file():
            tg_tickets = parse_task_graph_tickets(p)
            if tg_tickets:
                tickets = tg_tickets
            elif (p.parent / "issues").is_dir() and scan_scratch_tickets is not None:
                tickets = scan_scratch_tickets(p.parent)
        elif p.is_dir():
            if (p / "issues").is_dir() and scan_scratch_tickets is not None:
                tickets = scan_scratch_tickets(p)
            elif p.name == "issues" and scan_scratch_tickets is not None:
                tickets = scan_scratch_tickets(p.parent)
            elif (p / "task-graph.md").is_file():
                tg_tickets = parse_task_graph_tickets(p / "task-graph.md")
                if tg_tickets:
                    tickets = tg_tickets
            elif (p / ".scratch").is_dir() and scan_scratch_tickets is not None:
                for feat_issues in sorted((p / ".scratch").glob("*/issues")):
                    if feat_issues.is_dir():
                        scanned = scan_scratch_tickets(feat_issues.parent)
                        if scanned:
                            tickets.extend(scanned)

    graph: dict[str, list[str]] = {}
    for t in tickets:
        raw_id = str(t.get("id", "")).strip().lstrip("#")
        tid = f"{int(raw_id):02d}" if raw_id.isdigit() else raw_id
        if not tid:
            continue
        status = str(t.get("status", "")).strip().lower().replace(" ", "-")
        if ignore_resolved and ("resolved" in status or "completed" in status):
            continue

        raw_blockers = t.get("blockers")
        if raw_blockers is None:
            raw_blockers = t.get("blocked_by")
        if raw_blockers is None:
            raw_blockers = []

        if parse_ticket_blockers is not None:
            clean_blockers = parse_ticket_blockers(raw_blockers)
        elif isinstance(raw_blockers, list):
            clean_blockers = [str(b).strip() for b in raw_blockers]
        else:
            clean_blockers = [str(raw_blockers).strip()]

        normalized_blockers: list[str] = []
        for b in clean_blockers:
            b_clean = str(b).strip().lstrip("#")
            if b_clean.isdigit():
                b_clean = f"{int(b_clean):02d}"
            if b_clean:
                normalized_blockers.append(b_clean)

        graph[tid] = normalized_blockers

    for node, edges in list(graph.items()):
        for target_node in edges:
            if target_node not in graph:
                graph[target_node] = []

    visited: set[str] = set()
    rec_stack: list[str] = []
    rec_set: set[str] = set()
    detected_cycles: list[list[str]] = []
    seen_cycle_signatures: set[frozenset[str]] = set()

    def dfs(node: str) -> None:
        visited.add(node)
        rec_stack.append(node)
        rec_set.add(node)

        for neighbor in sorted(graph.get(node, [])):
            if neighbor in rec_set:
                cycle_start = rec_stack.index(neighbor)
                cycle_path = rec_stack[cycle_start:] + [neighbor]
                sig = frozenset(rec_stack[cycle_start:])
                if sig not in seen_cycle_signatures:
                    seen_cycle_signatures.add(sig)
                    detected_cycles.append(cycle_path)
            elif neighbor not in visited:
                dfs(neighbor)

        rec_stack.pop()
        rec_set.remove(node)

    for start_node in sorted(graph.keys()):
        if start_node not in visited:
            dfs(start_node)

    if detected_cycles:
        traces = [" -> ".join(c) for c in detected_cycles]
        trace_msg = ", ".join(traces)
        diag = (
            f"[ERR-DRAIN-01] Circular dependency detected in task graph DAG: "
            f"cycle found along path ({trace_msg}). Aborting execution."
        )
        return DagCycleResult(True, detected_cycles, diag)

    return DagCycleResult(False, [], "")


def is_dag_completed(
    tracker_dir_or_feature_dir: Path | str,
    validator: ManifestValidator | None = None,
) -> bool:
    """
    Evaluates whether all tickets in the target tracker directory or feature DAG
    have reached 'Status: resolved'. Returns True if at least one ticket exists and all
    tickets are resolved; returns False if unresolved tickets remain or no tickets exist.
    """
    v = validator or ManifestValidator()
    base_path = Path(tracker_dir_or_feature_dir).resolve()

    tickets: list[dict] = []
    scratch_dir = base_path / ".scratch" if (base_path / ".scratch").is_dir() else (base_path if base_path.name == ".scratch" else None)
    if scratch_dir and scratch_dir.is_dir() and not (base_path / "issues").is_dir() and base_path.name != "issues":
        feature_issue_dirs = [p for p in sorted(scratch_dir.glob("*/issues")) if p.is_dir()]
        active_branch = v._detect_active_branch(base_path)
        if active_branch:
            matched = [d for d in feature_issue_dirs if d.parent.name in active_branch]
            if len(matched) == 1:
                feature_issue_dirs = matched
        for feature_issues in feature_issue_dirs:
            sub_tickets = v.scan_tickets_from_tracker(feature_issues)
            if sub_tickets:
                tickets.extend(sub_tickets)
    else:
        tickets = v.scan_tickets_from_tracker(base_path)

    return len(tickets) > 0 and all(
        v._is_status_resolved(t.get("status", "")) for t in tickets
    )


def _resolve_session_anchor_file(validator: ManifestValidator, feature_dir: Path) -> Path | None:
    try:
        anchor_file = validator._resolve_session_anchor_path(feature_dir)
        if anchor_file:
            return anchor_file
    except Exception:
        pass
    if feature_dir.name == "issues":
        return feature_dir.parent / "session.json"
    return feature_dir / "session.json"


def _read_session_anchor_data(validator: ManifestValidator, feature_dir: Path) -> dict[str, Any] | None:
    """
    [IDEMP-01] Reads session anchor (.scratch/<feature-slug>/session.json).
    Decoupled from commandCenterConversationId to support pure on-disk schema.
    """
    try:
        data = validator.read_session_anchor(feature_dir)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    session_file = _resolve_session_anchor_file(validator, feature_dir)
    if session_file and session_file.is_file():
        try:
            raw = json.loads(session_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    return None


def _atomic_write_file(target_path: Path | str, content: str, raise_on_error: bool = True) -> bool:
    """
    [ERR-LEAN-01] Writes text content atomically via a temporary file with safe rollback.
    Validates write permissions on existing files, replaces atomically without in-place truncation,
    and safely unlinks temporary files on failure.
    """
    path = Path(target_path).resolve()
    if path.is_file() and not os.access(path, os.W_OK):
        exc = PermissionError(13, f"Permission denied: '{path}'")
        if raise_on_error:
            raise exc
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.parent / f".{path.name}.tmp.{os.getpid()}_{uuid.uuid4().hex}"
    try:
        temp_path.write_text(content, encoding="utf-8")
        os.replace(temp_path, path)
        return True
    except OSError as exc:
        if raise_on_error:
            raise exc
        return False
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


def _normalize_failing_path(target_path: Path | str, exc: BaseException | None = None) -> Path:
    """
    [ERR-LEAN-01] Resolves exact failing file path, stripping internal temporary file prefixes.
    """
    fn = getattr(exc, "filename", None) if exc else None
    candidate = Path(fn).resolve() if fn else Path(target_path).resolve()
    if candidate.name.startswith(".") and ".tmp." in candidate.name:
        clean_name = candidate.name.lstrip(".").split(".tmp.")[0]
        return candidate.parent / clean_name
    return candidate


def _record_verified_commit_in_anchor(
    validator: ManifestValidator,
    feature_dir: Path,
    clean_sha: str,
    active_phase: str | None = None,
    raise_on_error: bool = False,
) -> None:
    """
    [STATE-01] [IDEMP-01] [ZERO-02] Records verified slice commit SHA and synchronizes phase in session.json.
    Works purely on disk with zero legacy commandCenterConversationId coupling.
    Propagates OSError when raise_on_error=True for atomic error resilience ([ERR-LEAN-01]).
    """
    try:
        anchor_file = _resolve_session_anchor_file(validator, feature_dir)
        if not anchor_file:
            return

        clean_sha_val = clean_sha.strip()
        now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        if not anchor_file.is_file():
            anchor_data: dict[str, Any] = {
                "feature": feature_dir.name,
                "createdAt": now_utc,
                "activePhase": active_phase or "implementation",
                "executionMode": "manual",
                "fixLoopCount": 0,
                "reviewedCommits": [clean_sha_val] if clean_sha_val else [],
            }
            _atomic_write_file(anchor_file, json.dumps(anchor_data, indent=2) + "\n", raise_on_error=raise_on_error)
            return

        existing_anchor = _read_session_anchor_data(validator, feature_dir) or {}
        existing_commits: list[str] = []
        if isinstance(existing_anchor.get("reviewedCommits"), list):
            existing_commits = [str(c).strip() for c in existing_anchor.get("reviewedCommits", [])]

        needs_update = False
        norm_sha = clean_sha_val.lower()
        existing_norms = [c.lower() for c in existing_commits]
        if norm_sha and norm_sha not in existing_norms:
            existing_commits.append(clean_sha_val)
            needs_update = True

        existing_phase = existing_anchor.get("activePhase")
        can_update_phase = existing_phase in ("implementation", "implement", "", None)

        if can_update_phase and active_phase is not None and existing_phase != active_phase:
            needs_update = True

        # Purge legacy commandCenterConversationId to strictly satisfy [ZERO-02] pure schema
        if "commandCenterConversationId" in existing_anchor:
            needs_update = True

        if needs_update:
            try:
                data = json.loads(anchor_file.read_text(encoding="utf-8")) if anchor_file.is_file() else {}
            except (OSError, json.JSONDecodeError, ValueError):
                data = {}
            if not isinstance(data, dict):
                data = {}

            data.pop("commandCenterConversationId", None)
            if "feature" not in data:
                data["feature"] = feature_dir.name
            if "createdAt" not in data:
                data["createdAt"] = now_utc
            if can_update_phase:
                if active_phase is not None:
                    data["activePhase"] = active_phase
                elif "activePhase" not in data:
                    data["activePhase"] = "implementation"
            if "executionMode" not in data:
                data["executionMode"] = "manual"
            if "fixLoopCount" not in data:
                data["fixLoopCount"] = 0
            data["reviewedCommits"] = existing_commits

            _atomic_write_file(anchor_file, json.dumps(data, indent=2) + "\n", raise_on_error=raise_on_error)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        if raise_on_error and isinstance(exc, OSError):
            raise


def _mark_execution_state_completed(state_dir: Path) -> None:
    """
    [RUN-02] Marks 5_commit_and_resolve: COMPLETED in execution-state.json
    and preserves the completed execution record for auditability.
    """
    try:
        if complete_execution_state:
            complete_execution_state(state_dir)
        else:
            state_file = state_dir / "execution-state.json"
            if state_file.is_file():
                data = json.loads(state_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.setdefault("stages", {})["5_commit_and_resolve"] = "COMPLETED"
                    _atomic_write_file(state_file, json.dumps(data, indent=2) + "\n", raise_on_error=False)
    except (json.JSONDecodeError, OSError, ValueError):
        pass


class ResolutionResult(tuple):
    """
    Structured outcome of resolve_ticket_atomic.
    Subclasses 2-tuple (exit_code, message) for backward compatibility with tuple unpacking,
    while exposing structured status attributes to eliminate string-matching Fowler smells.
    """
    exit_code: int
    message: str
    dispatched: bool
    suppressed: bool

    def __new__(
        cls,
        exit_code: int,
        message: str,
        dispatched: bool = False,
        suppressed: bool = False,
    ) -> ResolutionResult:
        instance = super().__new__(cls, (exit_code, message))
        instance.exit_code = exit_code
        instance.message = message
        instance.dispatched = dispatched
        instance.suppressed = suppressed
        return instance


class ReconciliationResult(tuple):
    """
    [RECON-01] [ERR-RECON-01] Structured outcome of verify_commit_and_reconcile.
    Subclasses 2-tuple (exit_code, message) for backward compatibility with tuple unpacking,
    while exposing structured status attributes to eliminate string-matching Fowler smells.
    """
    exit_code: int
    message: str
    reconciled: bool
    verified_commit: str
    unblocked_frontier: list[str]
    ticket_id: str
    is_rejected: bool

    def __new__(
        cls,
        exit_code: int,
        message: str,
        reconciled: bool = False,
        verified_commit: str = "",
        unblocked_frontier: list[str] | None = None,
        ticket_id: str = "",
        is_rejected: bool = False,
    ) -> ReconciliationResult:
        instance = super().__new__(cls, (exit_code, message))
        instance.exit_code = exit_code
        instance.message = message
        instance.reconciled = reconciled
        instance.verified_commit = verified_commit
        instance.unblocked_frontier = unblocked_frontier if unblocked_frontier is not None else []
        instance.ticket_id = ticket_id
        instance.is_rejected = is_rejected
        return instance

    @property
    def ok(self) -> bool:
        return self.exit_code == 0


class FilesystemIoErrorResult(ResolutionResult):
    """
    [ERR-LEAN-01] Structured outcome of filesystem write failure or permission denial handling.
    Inherits from ResolutionResult (2-tuple (exit_code, message)) for seamless backward compatibility,
    while exposing structured fields: tag, escalation, target_path, system_error, commit_sha, recovery_instructions.
    """
    tag: str
    escalation: str
    target_path: Path
    system_error: str
    commit_sha: str
    ticket_id: str
    recovery_instructions: str

    def __new__(
        cls,
        exit_code: int,
        message: str,
        target_path: Path | str,
        system_error: str,
        commit_sha: str = "",
        ticket_id: str = "",
        recovery_instructions: str = "",
        tag: str = "[ERR-LEAN-01]",
        escalation: str = "ESCALATION_IO_ERROR",
        dispatched: bool = False,
        suppressed: bool = False,
    ) -> FilesystemIoErrorResult:
        instance = super().__new__(cls, exit_code, message, dispatched=dispatched, suppressed=suppressed)
        instance.target_path = Path(target_path)
        instance.system_error = str(system_error)
        instance.commit_sha = str(commit_sha)
        instance.ticket_id = str(ticket_id)
        instance.recovery_instructions = str(recovery_instructions)
        instance.tag = str(tag)
        instance.escalation = str(escalation)
        return instance

    def get(self, key: str, default: object = None) -> object:
        return getattr(self, key, default)

    def __getitem__(self, key: str | int | slice) -> object:
        if isinstance(key, str):
            if hasattr(self, key):
                return getattr(self, key)
            raise KeyError(key)
        return super().__getitem__(key)


class FilesystemSyncError(OSError):
    """
    [ERR-LEAN-01] Raised when synchronizing task graph or session anchor on disk encounters a filesystem error.
    Subclasses OSError for standard exception handling while carrying the structured FilesystemIoErrorResult.
    """
    result: FilesystemIoErrorResult

    def __init__(self, message: str, result: FilesystemIoErrorResult) -> None:
        super().__init__(message)
        self.result = result


def handle_filesystem_io_error(
    target_path: Path | str,
    exc: BaseException | str,
    *,
    ticket_id: str | int | None = None,
    commit_sha: str | None = None,
    feature_dir: Path | str | None = None,
    action: str = "synchronize ticket status",
    app_data_dir: Path | str | None = None,
) -> FilesystemIoErrorResult:
    """
    [ERR-LEAN-01] Handles filesystem write failure, permissions denial (EACCES), or storage exhaustion.
    Immediately halts with exit code 1, logs ESCALATION_IO_ERROR, preserves git commit references,
    and outputs actionable recovery instructions to the operator.
    Zero Brain UI artifact mirroring.
    """
    path = _normalize_failing_path(target_path, exc if isinstance(exc, BaseException) else None)
    clean_sha = str(commit_sha or "").strip()
    if clean_sha.startswith("commit:"):
        clean_sha = clean_sha.split(":", 1)[1].strip()
    clean_sha = clean_sha.strip("'\"")

    raw_id = str(ticket_id or "").strip()
    clean_id = raw_id[:-3].strip() if raw_id.lower().endswith(".md") else raw_id
    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", clean_id, re.IGNORECASE)
    if m:
        clean_id = f"{int(m.group(1)):02d}"

    sys_err_str = str(exc)
    err_lower = sys_err_str.lower()
    is_rofs = getattr(exc, "errno", None) == 30 or "read-only" in err_lower
    is_perm = isinstance(exc, PermissionError) or "permission" in err_lower or getattr(exc, "errno", None) == 13 or is_rofs
    is_nospc = "no space" in err_lower or "disk full" in err_lower or getattr(exc, "errno", None) == 28

    if is_perm:
        diag_cause = "Permission denial (EACCES / read-only filesystem)"
        fix_step = f"chmod u+w \"{path}\" (or chmod -R u+w \"{path.parent}\")"
    elif is_nospc:
        diag_cause = "Storage exhaustion (ENOSPC / disk full)"
        fix_step = f"Free up storage space on the volume hosting \"{path}\" (check df -h)"
    else:
        diag_cause = f"Filesystem I/O failure ({type(exc).__name__ if isinstance(exc, BaseException) else 'Error'})"
        fix_step = f"Verify filesystem accessibility and write permissions for \"{path}\""

    recovery_cmd = (
        f"./scripts/resolve-ticket.sh {clean_id} {clean_sha}"
        if clean_id and clean_sha
        else (f"./scripts/resolve-ticket.sh {clean_id}" if clean_id else "./scripts/resolve-ticket.sh")
    )

    instructions = (
        f"Actionable Recovery Instructions:\n"
        f"1. Diagnose root cause: {diag_cause}.\n"
        f"2. Fix filesystem state: {fix_step}.\n"
        f"3. Verified git commit reference '{clean_sha or '<sha>'}' remains preserved on integration branch HEAD.\n"
        f"4. Re-run ticket resolution to synchronize on-disk state:\n"
        f"   {recovery_cmd}\n"
        f"5. Or resume autonomous draining: /implement-spec"
    )

    log_msg = (
        f"🚨 [ERR-LEAN-01] Filesystem I/O Error: ESCALATION_IO_ERROR\n"
        f"Failed to {action} at target path: '{path}'\n"
        f"System Error: {sys_err_str}\n"
        f"Preserved Git Commit: '{clean_sha}'\n"
        f"Ticket ID: '{clean_id}'\n\n"
        f"{instructions}\n"
        f"(Zero Brain UI artifact mirroring; exit code 1)."
    )

    if feature_dir:
        resolved_feat = Path(feature_dir).resolve()
        session_file = resolved_feat / "session.json"
        if session_file != path:
            try:
                if session_file.is_file():
                    s_data = json.loads(session_file.read_text(encoding="utf-8"))
                else:
                    s_data = {"feature": resolved_feat.name}
                s_data["escalation"] = "ESCALATION_IO_ERROR"
                s_data["lastEscalation"] = "ESCALATION_IO_ERROR"
                _atomic_write_file(session_file, json.dumps(s_data, indent=2) + "\n", raise_on_error=False)
            except Exception:
                pass

    return FilesystemIoErrorResult(
        exit_code=1,
        message=log_msg,
        target_path=path,
        system_error=sys_err_str,
        commit_sha=clean_sha,
        ticket_id=clean_id,
        recovery_instructions=instructions,
        tag="[ERR-LEAN-01]",
        escalation="ESCALATION_IO_ERROR",
    )


def format_dag_completion_notice(dag_complete: bool) -> str:
    """Returns downstream review phase guidance when the entire DAG is complete."""
    if not dag_complete:
        return ""
    border = "=" * 80
    return (
        f"\n{border}\n"
        "🎉 FEATURE MILESTONE COMPLETE: 100% of tickets in the DAG are resolved!\n"
        "All tickets in the feature DAG are resolved (100% complete)!\n"
        f"{border}\n\n"
        "Next Steps:\n"
        "Proceed directly to downstream review phases:\n"
        "  /code-review\n"
        "  /pr"
    )


def parse_task_graph_tickets(task_graph_path: Path | str) -> list[dict[str, Any]]:
    """Parses ticket entries from .scratch/<feature-slug>/task-graph.md progress table."""
    path = Path(task_graph_path).resolve()
    if not path.is_file():
        return []
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return []

    tickets: list[dict[str, Any]] = []
    table_row_regex = re.compile(
        r"^\s*\|\s*\*{0,2}(?:ticket-|issue-|#)?([0-9]{1,3})\*{0,2}\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|",
        re.MULTILINE,
    )
    for match in table_row_regex.finditer(content):
        tid_num = match.group(1).strip()
        tid = f"{int(tid_num):02d}"
        title = match.group(2).strip()
        blockers_raw = match.group(3).strip()
        status_raw = match.group(4).strip()

        blockers: list[str] = []
        if not re.search(r"\bnone\b", blockers_raw, re.IGNORECASE):
            for b_match in re.finditer(r"\b([0-9]{1,3})\b", blockers_raw):
                blockers.append(f"{int(b_match.group(1)):02d}")

        tickets.append({
            "id": tid,
            "title": title,
            "status": status_raw,
            "blockers": blockers,
        })
    return tickets


def is_status_ready_for_agent(status: str) -> bool:
    """
    [CLAIM-02] Evaluates whether ticket status represents an unworked ready-for-agent ticket.
    Filters out non-agent roles (ready-for-human, wontfix, needs-info, needs-triage),
    in-progress states, and resolved states.
    """
    s = status.lower().strip("`* \t")
    if s.startswith("⚪"):
        s = s[1:].strip("`* \t")
    if any(neg in s for neg in ("human", "wontfix", "won't fix", "triage", "info", "blocked", "in-progress", "in_progress", "resolved", "closed", "done")):
        return False
    tokens = set(re.findall(r"[a-z0-9_-]+", s))
    ready_tokens = {"ready-for-agent", "ready_for_agent", "ready"}
    return bool((tokens & ready_tokens) or not s)


def format_operator_handoff(
    tracker_dir_or_feature_dir: Path | str,
    validator: ManifestValidator | None = None,
    dag_complete: bool | None = None,
    task_graph_path: Path | str | None = None,
    prefer_paths: bool = True,
    lean_summary: bool = False,
    artifact_path: Path | str | None = None,
) -> str:
    """
    [HAND-01] [HAND-02] [API-01] [API-02] Formats operator hand-off and terminal execution recommendations:
    - If lean_summary is True, strictly outputs the standardized Lean 3-Line Summary Protocol ([API-02], [SUMM-01]).
    - If uncompleted downstream tickets exist, inspects the feature DAG and prints
      a clean copy-pasteable '/implement <NN>' command for the next unblocked frontier ticket,
      directing the operator to execute it at their discretion ([HAND-01]).
    - When 100% of tickets in the DAG are resolved, prints a milestone completion banner
      directing the operator to proceed to '/code-review' ([HAND-02]).
    The artifact_path parameter is deprecated as a safe no-op for backward compatibility ([API-01]).
    """
    v = validator or ManifestValidator()
    base_path = Path(tracker_dir_or_feature_dir).resolve()

    tg_file: Path | None = None
    if task_graph_path:
        p = Path(task_graph_path).resolve()
        if p.is_file():
            tg_file = p
    elif base_path.is_file() and base_path.name.lower() == "task-graph.md":
        tg_file = base_path
    else:
        for cand in [
            base_path / "task-graph.md",
            base_path.parent / "task-graph.md",
            base_path / "issues" / "task-graph.md",
        ]:
            if cand.is_file():
                tg_file = cand
                break

    tg_tickets: list[dict] | None = None
    if dag_complete is None:
        if base_path.is_file() and base_path.name.lower() == "task-graph.md":
            tg_tickets = parse_task_graph_tickets(base_path)
            dag_complete = len(tg_tickets) > 0 and all(
                ("resolved" in t["status"].lower() or "✅" in t["status"])
                for t in tg_tickets
            )
        else:
            dag_complete = is_dag_completed(base_path, validator=v)

    if base_path.is_file():
        if (base_path.parent / "issues").is_dir():
            target_issues_dir = base_path.parent / "issues"
        else:
            target_issues_dir = base_path.parent
    else:
        if (base_path / "issues").is_dir():
            target_issues_dir = base_path / "issues"
        else:
            target_issues_dir = base_path

    if dag_complete:
        if lean_summary:
            total_t = len(tg_tickets) if tg_tickets else None
            resolved_t = len(tg_tickets) if tg_tickets else None
            return v.format_chat_handoff(
                [],
                tracker_dir=target_issues_dir,
                prefer_paths=prefer_paths,
                lean_summary=True,
                total_tickets=total_t,
                resolved_tickets=resolved_t,
                task_graph_path=tg_file,
                phase="Code Review",
            )
        return format_dag_completion_notice(True)

    scanned_status_map: dict[str, str] = {}
    frontier: list[str] = []
    scan_source = target_issues_dir if target_issues_dir.is_dir() else (base_path if base_path.is_dir() else None)
    if scan_source:
        try:
            tickets = v.scan_tickets_from_tracker(scan_source)
            if tickets:
                scanned_status_map = {
                    str(t.get("id", "")).strip().lstrip("#").zfill(2): str(t.get("status", ""))
                    for t in tickets
                }
                frontier = v.calculate_unblocked_frontier(tickets)
        except Exception:
            frontier = []

    tg_status_map: dict[str, str] = {}
    if tg_file and tg_file.is_file():
        tg_tickets = parse_task_graph_tickets(tg_file)
        if tg_tickets:
            tg_status_map = {
                str(t.get("id", "")).strip().lstrip("#").zfill(2): str(t.get("status", ""))
                for t in tg_tickets
            }
            if not frontier:
                resolved_ids = {
                    t["id"] for t in tg_tickets
                    if ("resolved" in t["status"].lower() or "✅" in t["status"])
                }
                for t in tg_tickets:
                    if t["id"] in resolved_ids:
                        continue
                    if all(b in resolved_ids for b in t["blockers"]):
                        frontier.append(t["id"])

    if lean_summary:
        enriched_frontier: list[dict[str, Any]] = []
        for raw_id in frontier:
            clean_id = str(raw_id).strip().lstrip("#")
            if clean_id.lower().startswith("ticket-"):
                clean_id = clean_id[7:].strip()
            if clean_id.isdigit():
                clean_id = f"{int(clean_id):02d}"

            target_cmd = clean_id
            candidate_file: Path | None = None
            if target_issues_dir.is_dir():
                matches = sorted(target_issues_dir.glob(f"{clean_id}-*.md")) or sorted(target_issues_dir.glob(f"{clean_id}.md"))
                if matches:
                    candidate_file = matches[0]
                    try:
                        target_cmd = candidate_file.resolve().relative_to(Path.cwd().resolve()).as_posix()
                    except Exception:
                        target_cmd = candidate_file.as_posix()

            on_disk_status = ""
            if candidate_file and candidate_file.is_file():
                try:
                    on_disk_status = v._extract_ticket_status_from_text(candidate_file.read_text(encoding="utf-8"))
                except Exception:
                    on_disk_status = ""
            if not on_disk_status and target_issues_dir.is_dir():
                on_disk_status = v._lookup_ticket_status_in_tracker(target_issues_dir, clean_id)
            if not on_disk_status and clean_id in scanned_status_map:
                on_disk_status = scanned_status_map[clean_id]

            tg_status = tg_status_map.get(clean_id, "")
            scanned_status = scanned_status_map.get(clean_id, "")

            if (
                v._is_status_resolved(on_disk_status)
                or v._is_status_resolved(tg_status)
                or v._is_status_resolved(scanned_status)
            ):
                continue

            if (
                v._is_status_in_progress(on_disk_status)
                or v._is_status_in_progress(tg_status)
                or v._is_status_in_progress(scanned_status)
            ):
                item_status = "in-progress"
            else:
                item_status = on_disk_status or tg_status or scanned_status or "ready-for-agent"

            enriched_frontier.append({
                "id": clean_id,
                "path": target_cmd,
                "status": item_status,
            })

        return v.format_chat_handoff(
            enriched_frontier,
            tracker_dir=target_issues_dir,
            prefer_paths=prefer_paths,
            lean_summary=True,
            task_graph_path=tg_file,
        )

    if frontier:
        executable_commands: list[str] = []
        in_progress_count = 0
        for raw_id in frontier:
            clean_id = str(raw_id).strip().lstrip("#")
            if clean_id.lower().startswith("ticket-"):
                clean_id = clean_id[7:].strip()
            if clean_id.isdigit():
                clean_id = f"{int(clean_id):02d}"

            target_cmd = clean_id
            candidate_file: Path | None = None
            if target_issues_dir.is_dir():
                matches = sorted(target_issues_dir.glob(f"{clean_id}-*.md")) or sorted(target_issues_dir.glob(f"{clean_id}.md"))
                if matches:
                    candidate_file = matches[0]
                    try:
                        target_cmd = candidate_file.resolve().relative_to(Path.cwd().resolve()).as_posix()
                    except Exception:
                        target_cmd = candidate_file.as_posix()

            on_disk_status = ""
            if candidate_file and candidate_file.is_file():
                try:
                    on_disk_status = v._extract_ticket_status_from_text(candidate_file.read_text(encoding="utf-8"))
                except Exception:
                    on_disk_status = ""
            if not on_disk_status and target_issues_dir.is_dir():
                on_disk_status = v._lookup_ticket_status_in_tracker(target_issues_dir, clean_id)
            if not on_disk_status and clean_id in scanned_status_map:
                on_disk_status = scanned_status_map[clean_id]

            tg_status = tg_status_map.get(clean_id, "")
            scanned_status = scanned_status_map.get(clean_id, "")

            if (
                v._is_status_resolved(on_disk_status)
                or v._is_status_resolved(tg_status)
                or v._is_status_resolved(scanned_status)
            ):
                continue

            # [CLAIM-02] Filter out tickets in-progress in other sessions to prevent duplicate dispatch.
            if (
                v._is_status_in_progress(on_disk_status)
                or v._is_status_in_progress(tg_status)
                or v._is_status_in_progress(scanned_status)
            ):
                in_progress_count += 1
                continue

            # [CLAIM-02] Emit /implement commands exclusively for unworked tickets (Status: ready-for-agent)
            effective_status = on_disk_status or tg_status or scanned_status
            ready_check = getattr(v, "_is_status_ready_for_agent", is_status_ready_for_agent)
            if not ready_check(effective_status):
                continue

            executable_commands.append(target_cmd)

        if executable_commands:
            next_commands = "\n".join(f"  /implement {tid}" for tid in executable_commands)
            return (
                "\n\nNext Steps:\n"
                "Execute the next unblocked ticket at your discretion:\n"
                f"{next_commands}"
            )

        if in_progress_count > 0:
            return "\n\n> ⏳ Standby: All active frontier tickets are currently in-progress in other sessions."

    return ""


def format_next_step_guidance(
    issues_dir: Path,
    validator: ManifestValidator,
    dag_complete: bool,
    lean_summary: bool = False,
    artifact_path: Path | str | None = None,
) -> str:
    """
    [RES-01] [API-01] [API-02] Formats next-step execution commands.
    Delegates to format_operator_handoff for backward compatibility.
    """
    return format_operator_handoff(
        issues_dir,
        validator=validator,
        dag_complete=dag_complete,
        lean_summary=lean_summary,
        artifact_path=artifact_path,
    )


def extract_ticket_scenario_tags(content: str) -> list[str]:
    """
    Extracts Living Spec scenario tags (e.g. ['BRIEF-01', 'BRIEF-02']) from ticket content.
    Scans acceptance criteria checkboxes, bold scenario markers, and scenario citations.
    """
    tags: list[str] = []
    for match in re.finditer(r"-\s*\[[ xX]\]\s*(?:\*\*)?\[([A-Za-z0-9_\-]+)\](?:\*\*)?", content):
        tag = match.group(1).strip()
        if tag and tag not in tags:
            tags.append(tag)

    if not tags:
        ac_idx = content.find("## Acceptance Criteria")
        search_slice = content[ac_idx:] if ac_idx != -1 else content
        for match in re.finditer(r"\*\*\[([A-Za-z0-9_\-]+)\]\*\*", search_slice):
            tag = match.group(1).strip()
            if tag and tag not in tags:
                tags.append(tag)

    if not tags:
        for match in re.finditer(r"(?://\s*)?Scenario:\s*\[([A-Za-z0-9_\-]+)\]", content, re.IGNORECASE):
            tag = match.group(1).strip()
            if tag and tag not in tags:
                tags.append(tag)

    return tags


def _normalize_ticket_display_path(
    path_val: Path | str,
    root_dir: Path | str | None = None,
) -> str:
    """Normalizes ticket path relative to workspace or .scratch anchor."""
    p = Path(path_val)
    parts = p.parts
    if ".scratch" in parts:
        idx = parts.index(".scratch")
        return "/".join(parts[idx:])

    if root_dir:
        try:
            rel = p.resolve().relative_to(Path(root_dir).resolve())
            return rel.as_posix()
        except ValueError:
            pass

    try:
        rel = p.resolve().relative_to(REPO_ROOT.resolve())
        return rel.as_posix()
    except ValueError:
        pass

    try:
        rel = p.resolve().relative_to(Path.cwd().resolve())
        return rel.as_posix()
    except ValueError:
        pass

    return p.as_posix()


def _parse_ticket_file_metadata(content: str, filename: str = "") -> dict[str, Any]:
    """Parses ticket frontmatter, execution pointers, and scenario tags from markdown text."""
    meta: dict[str, Any] = {}

    title_m = re.search(r"^#+\s+(?:[0-9]{1,3}\s*:\s*)?(.+)$", content, re.MULTILINE)
    meta["title"] = title_m.group(1).strip() if title_m else filename

    m_id = re.match(r"^([0-9]{1,3})", filename)
    if m_id:
        meta["id"] = f"{int(m_id.group(1)):02d}"
    else:
        h1_id = re.search(r"^#+\s+([0-9]{1,3})\s*:", content, re.MULTILINE)
        meta["id"] = f"{int(h1_id.group(1)):02d}" if h1_id else "01"

    for match in re.finditer(
        r"^[ \t]*(?:[-*][ \t]+)?\*\*([A-Za-z0-9_\s-]+?)\s*(?::\*\*|\*\*\s*:)[ \t]*(.*?)$",
        content,
        re.MULTILINE,
    ):
        k = match.group(1).strip().lower()
        v = match.group(2).strip()
        v = re.sub(r"<!--.*?-->", "", v).strip()
        meta[k] = v

    if content.strip().startswith("---"):
        try:
            fm_match = re.search(r"^---\s*\n(.*?)\n---", content.strip(), re.DOTALL)
            if fm_match:
                for line in fm_match.group(1).splitlines():
                    if ":" in line:
                        yk, yv = line.split(":", 1)
                        meta[yk.strip().lower()] = yv.strip().strip('"\'')
        except Exception:
            pass

    return {
        "id": meta.get("id", "01"),
        "title": meta.get("title", ""),
        "seam": meta.get("seam", ""),
        "verification": meta.get("verification", ""),
        "context": meta.get("context", ""),
        "status": meta.get("status", "ready-for-agent"),
        "blocked_by": meta.get("blocked by", meta.get("blocked_by", "")),
        "scenario_tags": extract_ticket_scenario_tags(content),
    }


def format_single_starter_prompt(
    ticket: dict[str, Any],
) -> str:
    """Formats a single self-contained worker starter prompt enclosed in a markdown code fence."""
    target_path = ticket.get("path") or f".scratch/<feature-slug>/issues/{ticket.get('id', 'NN')}.md"
    seam = ticket.get("seam") or "<seam-path-or-public-interface>"
    verification = ticket.get("verification") or "<npm test ... / tsc --noEmit>"

    tags = ticket.get("scenario_tags") or []
    if tags:
        clean_tags = ", ".join(f"[{t.strip('[]')}]" for t in tags)
        scenario_tags_val = f"// Scenario: {clean_tags}"
    else:
        scenario_tags_val = "// Scenario: [TAG-xx]"

    tg_path = ticket.get("task_graph_path") or ".scratch/<feature-slug>/task-graph.md"

    prompt = f"""```markdown
Saya ingin menyelesaikan tiket berikut menggunakan metodologi agy-matt:

Target Ticket: {target_path}
Architectural Seam: {seam}
Spec Scenario Tags: {scenario_tags_val}
Verification Gate: {verification}

Instruksi Pengerjaan:
1. Jalankan /implement {target_path}
2. Terapkan TDD Red-Green-Refactor dan pastikan skenario spec tercakup.
3. Jalankan Double-Verification Gate hingga exit code 0.
4. Lakukan atomic commit to HEAD dan update frontmatter tiket ke Status: resolved serta perbarui {tg_path}.
5. PENTING: Jangan membuat prompt untuk tiket selanjutnya. Selesaikan giliran dengan Recommend-and-Stop: cukup konfirmasi bahwa tiket telah selesai dan rekomendasikan saya untuk melapor kembali ke sesi Command Center (CC).
```"""
    return prompt


def format_worker_brief(
    ticket_input: Path | str | dict[str, Any] | Sequence[Path | str | dict[str, Any]],
    root_dir: Path | str | None = None,
    validator: ManifestValidator | None = None,
    feature_slug: str | None = None,
    include_heading: bool = True,
) -> str:
    """
    [BRIEF-01] [BRIEF-02] Synthesizes structured Self-Contained Worker Starter Brief(s)
    for unblocked tickets on the active DAG frontier.
    Guarantees that briefs include Target Ticket, Architectural Seam, Spec Scenario Tags,
    Verification Gate, and strict completion instructions prohibiting downstream prompt generation.
    Supports multi-frontier presentation for parallel or serial operator execution.
    """
    v = validator or ManifestValidator()
    base_root = Path(root_dir) if root_dir else None

    if isinstance(ticket_input, (str, Path)):
        p = Path(ticket_input)
        if not p.is_file() or p.name.lower() in ("task-graph.md", "task-graph.markdown") or p.is_dir():
            target_search = p
            if not target_search.exists() and base_root:
                cand = base_root / p
                if cand.exists():
                    target_search = cand

            scanned = v.scan_tickets_from_tracker(target_search)
            frontier = v.calculate_unblocked_frontier(scanned)

            if not frontier:
                return "> ⏳ Standby: All active frontier tickets are currently in-progress or no unblocked tickets remain."

            frontier_set = set(frontier)
            unblocked_tickets: list[dict[str, Any]] = []
            for t in scanned:
                tid = str(t.get("id", "")).strip().lstrip("#")
                if tid.lower().startswith("ticket-"):
                    tid = tid[7:].strip()
                if tid.isdigit():
                    tid = f"{int(tid):02d}"
                if tid in frontier_set:
                    unblocked_tickets.append(t)

            return format_worker_brief(
                unblocked_tickets,
                root_dir=base_root,
                validator=v,
                feature_slug=feature_slug,
                include_heading=include_heading,
            )

    items: list[Path | str | dict[str, Any]]
    if isinstance(ticket_input, (list, tuple)):
        items = list(ticket_input)
    else:
        items = [ticket_input]

    normalized_tickets: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, dict):
            t_copy = dict(item)
            p_val = t_copy.get("path", "")
            if p_val:
                t_copy["path"] = _normalize_ticket_display_path(p_val, root_dir=base_root)
                if not t_copy.get("task_graph_path"):
                    parts = Path(p_val).parts
                    if ".scratch" in parts:
                        s_idx = parts.index(".scratch")
                        slug = parts[s_idx + 1] if len(parts) > s_idx + 1 else "feature"
                        t_copy["task_graph_path"] = f".scratch/{slug}/task-graph.md"
                if not t_copy.get("scenario_tags") and Path(p_val).is_file():
                    try:
                        t_copy["scenario_tags"] = extract_ticket_scenario_tags(Path(p_val).read_text(encoding="utf-8"))
                    except Exception:
                        pass
            normalized_tickets.append(t_copy)
            continue

        p_item = Path(item)
        if not p_item.is_file() and base_root:
            cand = base_root / p_item
            if cand.is_file():
                p_item = cand
            else:
                matches = list(base_root.glob(f"**/{p_item.name}"))
                if matches:
                    p_item = matches[0]

        if p_item.is_file():
            content = p_item.read_text(encoding="utf-8")
            meta = _parse_ticket_file_metadata(content, filename=p_item.name)
            meta["path"] = _normalize_ticket_display_path(p_item, root_dir=base_root)
            parts = p_item.parts
            if ".scratch" in parts:
                s_idx = parts.index(".scratch")
                slug = parts[s_idx + 1] if len(parts) > s_idx + 1 else "feature"
                meta["task_graph_path"] = f".scratch/{slug}/task-graph.md"
            elif p_item.parent.name == "issues":
                meta["task_graph_path"] = _normalize_ticket_display_path(p_item.parent.parent / "task-graph.md", root_dir=base_root)
            normalized_tickets.append(meta)

    if not normalized_tickets:
        return "> ⏳ Standby: No valid frontier tickets could be formatted for starter brief emission."

    if len(normalized_tickets) == 1:
        t = normalized_tickets[0]
        prompt = format_single_starter_prompt(t)
        if include_heading:
            tid = t.get("id", "01")
            title = t.get("title", "")
            return f"### 🎯 Starter Brief: Ticket {tid} - {title}\n\n{prompt}"
        return prompt

    brief_blocks: list[str] = []
    for idx, t in enumerate(normalized_tickets, start=1):
        tid = t.get("id", f"{idx:02d}")
        title = t.get("title", f"Ticket {tid}")
        prompt = format_single_starter_prompt(t)
        if include_heading:
            heading = f"### 🎯 Frontier Option {idx}: Ticket {tid} - {title}"
            brief_blocks.append(f"{heading}\n\n{prompt}")
        else:
            brief_blocks.append(prompt)

    return "\n\n".join(brief_blocks)


def update_task_graph_progress(
    task_graph_path: Path | str,
    ticket_ref: str,
    new_status: str = "✅ resolved",
    dag_complete: bool = False,
    commit_sha: str = "",
    validator: ManifestValidator | None = None,
    raise_on_error: bool = False,
) -> bool:
    """
    [RES-01] Refreshes the corresponding ticket entry in .scratch/<feature-slug>/task-graph.md
    with '✅ resolved' and the verified commit SHA, updates Mermaid DAG nodes from [Frontier]/(Frontier)
    to [Resolved]/(Resolved), and advances Layer 1 Phase 4 and Phase 5 lifecycle statuses.
    """
    path = Path(task_graph_path)
    if not path.is_file():
        return False

    raw_id = str(ticket_ref).strip()
    id_without_ext = raw_id[:-3].strip() if raw_id.lower().endswith(".md") else raw_id
    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", id_without_ext, re.IGNORECASE)
    canonical_id = f"{int(m.group(1)):02d}" if m else id_without_ext
    num_val = int(m.group(1)) if m else None

    v = validator or ManifestValidator()
    issues_dir = path.parent / "issues"
    scanned_tickets: list[dict[str, Any]] = []
    if issues_dir.is_dir():
        try:
            scanned_tickets = v.scan_tickets_from_tracker(issues_dir)
        except Exception:
            scanned_tickets = []

    is_in_progress = "in-progress" in new_status.lower()
    if scanned_tickets:
        total_tickets = len(scanned_tickets)
        resolved_count = sum(1 for t in scanned_tickets if v._is_status_resolved(t.get("status", "")))
    else:
        tg_tickets = parse_task_graph_tickets(path)
        total_tickets = len(tg_tickets)
        resolved_count = 0
        for t in tg_tickets:
            t_id = t.get("id", "")
            if not is_in_progress and (t_id == canonical_id or (num_val is not None and t_id == f"{num_val:02d}")):
                resolved_count += 1
            elif v._is_status_resolved(t.get("status", "")):
                resolved_count += 1

    all_resolved = not is_in_progress and (dag_complete or (total_tickets > 0 and resolved_count >= total_tickets))

    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return False

    newline = "\r\n" if "\r\n" in content else "\n"
    lines = content.splitlines()
    updated_lines: list[str] = []
    in_lifecycle_table = False
    in_ticket_table = False
    ticket_table_header_found = False
    ticket_col_idx = 1
    status_col_idx = -2
    commit_col_idx: int | None = None
    table_updated = False
    graph_updated = False
    lifecycle_updated = False

    for line in lines:
        stripped = line.strip()

        if stripped.startswith("##"):
            lower_heading = stripped.lower()
            if "lifecycle" in lower_heading:
                in_lifecycle_table = True
                in_ticket_table = False
            elif any(k in lower_heading for k in ("status", "progress", "table", "ticket")):
                in_ticket_table = True
                in_lifecycle_table = False
            else:
                in_lifecycle_table = False
                in_ticket_table = False

        if stripped.startswith("|"):
            if re.match(r"^\|(?:\s*:?-+:?\s*\|)+$", stripped):
                updated_lines.append(line)
                continue

            cols = line.split("|")
            lower_cols = [c.strip().lower() for c in cols]

            if any("phase" in c for c in lower_cols) and any("status" in c for c in lower_cols):
                in_lifecycle_table = True
                in_ticket_table = False
                updated_lines.append(line)
                continue

            if any(any(k in c for k in ("ticket", "id", "issue", "number")) for c in lower_cols) and any("status" in c for c in lower_cols):
                in_ticket_table = True
                in_lifecycle_table = False
                ticket_table_header_found = True
                for i, col in enumerate(cols):
                    c_low = col.strip().lower()
                    if any(k in c_low for k in ("ticket", "number", "id")):
                        ticket_col_idx = i
                    elif "status" in c_low:
                        status_col_idx = i
                    elif any(k in c_low for k in ("commit", "sha")):
                        commit_col_idx = i
                updated_lines.append(line)
                continue

            if in_lifecycle_table and len(cols) >= 3:
                if len(cols) >= 4 and (cols[1].strip() in ("4", "5") or any(k in cols[2].lower() for k in ("implementation", "code review"))):
                    status_idx = 3
                    phase_ident = (cols[1].strip() + " " + cols[2].strip()).lower()
                else:
                    status_idx = 2
                    phase_ident = cols[1].strip().lower()

                if "4" in phase_ident or "implementation" in phase_ident:
                    if all_resolved:
                        phase_4_status = f"✅ completed ({resolved_count}/{total_tickets} resolved)" if total_tickets > 0 else "✅ completed"
                    else:
                        phase_4_status = f"🟡 in-progress ({resolved_count}/{total_tickets} resolved)" if total_tickets > 0 else "🟡 in-progress"
                    cols[status_idx] = f" {phase_4_status} "
                    line = "|".join(cols)
                    lifecycle_updated = True
                elif "5" in phase_ident or "code review" in phase_ident:
                    if all_resolved:
                        curr_phase_5_status = cols[status_idx].strip()
                        if curr_phase_5_status in ("⬜ pending", "⚪ pending") or "pending" in curr_phase_5_status.lower():
                            cols[status_idx] = " 🟡 in-progress "
                            line = "|".join(cols)
                            lifecycle_updated = True
                    elif is_in_progress:
                        curr_phase_5_status = cols[status_idx].strip()
                        if "in-progress" in curr_phase_5_status.lower():
                            cols[status_idx] = " ⬜ pending "
                            line = "|".join(cols)
                            lifecycle_updated = True
                updated_lines.append(line)
                continue

            if in_ticket_table and ticket_table_header_found:
                effective_status_idx = status_col_idx if status_col_idx >= 0 else len(cols) + status_col_idx
                if len(cols) > ticket_col_idx and len(cols) > effective_status_idx:
                    raw_cell = cols[ticket_col_idx].strip()
                    clean_cell = raw_cell.strip("*`# \t")
                    link_m = re.match(r"^\[(.*?)\](?:\(.*\))?$", clean_cell)
                    if link_m:
                        clean_cell = link_m.group(1).strip("*`# \t")
                    cell_m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", clean_cell, re.IGNORECASE)
                    cell_num = int(cell_m.group(1)) if cell_m else None

                    matches = False
                    if clean_cell.lower() == canonical_id.lower():
                        matches = True
                    elif num_val is not None and cell_num is not None and num_val == cell_num:
                        matches = True
                    elif num_val is not None and re.match(rf"^(?:ticket-|issue-|#)?0*{num_val}\b", clean_cell, re.IGNORECASE):
                        matches = True

                    if matches:
                        curr_status = cols[effective_status_idx].strip()
                        has_backticks = curr_status.startswith("`") and curr_status.endswith("`")
                        clean_new = re.sub(r"[\r\n|]", "", new_status).strip().strip("`")
                        if not clean_new.startswith("✅") and "resolved" in clean_new.lower():
                            clean_new = f"✅ {clean_new}"
                        elif not clean_new.startswith("🟡") and "in-progress" in clean_new.lower():
                            clean_new = f"🟡 {clean_new}"
                        if has_backticks:
                            cols[effective_status_idx] = f" `{clean_new}` "
                        else:
                            cols[effective_status_idx] = f" {clean_new} "

                        if commit_sha and commit_col_idx is not None and len(cols) > commit_col_idx:
                            clean_commit = re.sub(r"[\r\n|]", "", commit_sha).strip()
                            cols[commit_col_idx] = f" {clean_commit} "

                        line = "|".join(cols)
                        table_updated = True
                updated_lines.append(line)
                continue

        if not stripped.startswith("|"):
            target_ids: list[str] = []
            if num_val is not None:
                target_ids.append(rf"T0*{num_val}")
                target_ids.append(rf"ticket-0*{num_val}")
            target_ids.append(rf"{re.escape(canonical_id)}")
            combined_prefix = "|".join(target_ids)
            node_pattern = re.compile(rf'\b((?:{combined_prefix})\s*\[)(["\']?)(.*?)\2(\])', re.IGNORECASE)

            def _replace_node_label(match: re.Match[str]) -> str:
                nonlocal graph_updated
                open_bracket = match.group(1)
                quote = match.group(2)
                label = match.group(3)
                close_bracket = match.group(4)
                clean_label = re.sub(
                    r"\s*[\(\[](?:Frontier|Ready|In[- ]Progress|Resolved|Blocked)[\)\]]\s*$",
                    "",
                    label,
                    flags=re.IGNORECASE,
                ).strip()
                new_label = f"{clean_label} (In Progress)" if is_in_progress else f"{clean_label} (Resolved)"
                if new_label != label:
                    label = new_label
                    graph_updated = True
                return f"{open_bracket}{quote}{label}{quote}{close_bracket}"

            line, sub_count = node_pattern.subn(_replace_node_label, line)
            if sub_count > 0:
                graph_updated = True

        updated_lines.append(line)

    joined_text = newline.join(updated_lines) + newline
    if all_resolved and "100% complete" not in joined_text:
        joined_text = re.sub(
            r"^(#\s+Task\s+(?:Dashboard|Graph)[^\r\n]*)",
            r"\1 (100% complete)",
            joined_text,
            count=1,
            flags=re.MULTILINE,
        )
    elif is_in_progress and "(100% complete)" in joined_text:
        joined_text = re.sub(
            r"^(#\s+Task\s+(?:Dashboard|Graph)[^\r\n]*?)\s*\(100%\s+complete\)",
            r"\1",
            joined_text,
            flags=re.MULTILINE,
        )

    if joined_text != content:
        return _atomic_write_file(path, joined_text, raise_on_error=raise_on_error)

    return False

    return False



def format_ticket_resolved_signal(
    ticket_id: str,
    commit_sha: str,
    branch: str = "",
    dag_complete: bool = False,
    summary: str = "",
) -> str:
    """
    Standardized payload formatting preserved for backward compatibility.
    """
    if ticket_id is None:
        raise ValueError("ticket_id must be a non-empty string")
    raw_id = str(ticket_id).strip()
    if not raw_id or raw_id.lower() in ("none", "null"):
        raise ValueError("ticket_id must be a non-empty string")

    if commit_sha is None:
        raise ValueError("commit_sha must be a non-empty string")
    clean_sha = str(commit_sha).strip()
    if not clean_sha or clean_sha.lower() in ("none", "null"):
        raise ValueError("commit_sha must be a non-empty string")

    id_without_ext = raw_id[:-3].strip() if raw_id.lower().endswith(".md") else raw_id
    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})(?:-.*)?$", id_without_ext, re.IGNORECASE)
    clean_id = f"{int(m.group(1)):02d}" if m else id_without_ext

    clean_branch = " ".join(str(branch).strip().split()) if branch is not None else ""
    clean_summary = " ".join(str(summary).strip().split()) if summary is not None else ""

    if isinstance(dag_complete, str):
        is_complete = dag_complete.strip().lower() in ("true", "1", "yes")
    else:
        is_complete = bool(dag_complete)
    dag_str = "true" if is_complete else "false"

    return (
        "TICKET_RESOLVED_SIGNAL\n"
        f"ticket_id: {clean_id}\n"
        f"commit_sha: {clean_sha}\n"
        f"branch: {clean_branch}\n"
        f"dag_complete: {dag_str}\n"
        f"summary: {clean_summary}"
    )


def format_manual_report_banner(ticket_id: str, commit_sha: str) -> str:
    """
    Formats manual report banner directing operator to return to Command Center.
    Preserved for backward compatibility and manual report notifications.
    """
    border = "=" * 80
    return (
        f"{border}\n"
        f"Ticket {ticket_id} completed (commit: {commit_sha})\n"
        f"{border}"
    )


def sync_task_graph_on_disk(
    feature_dir_or_task_graph: Path | str,
    ticket_id: str | int,
    commit_sha: str = "",
    status: str = "✅ resolved",
    validator: ManifestValidator | None = None,
    app_data_dir: Path | str | None = None,
) -> Path:
    """
    [LEAN-02] [BAN-01] Authoritative on-disk task graph synchronization without brain mirroring.
    Updates .scratch/<feature-slug>/task-graph.md and .scratch/<feature-slug>/session.json directly
    on the local workspace filesystem. Zero Brain UI artifact mirroring.
    """
    p = Path(feature_dir_or_task_graph).resolve()
    if p.is_file() or p.suffix.lower() == ".md" or p.name.lower() == "task-graph.md":
        task_graph_file = p
        feature_dir = p.parent
    else:
        feature_dir = p
        task_graph_file = feature_dir / "task-graph.md"

    v = validator or ManifestValidator()
    raw_id = str(ticket_id).strip()
    id_without_ext = raw_id[:-3].strip() if raw_id.lower().endswith(".md") else raw_id
    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", id_without_ext, re.IGNORECASE)
    canonical_id = f"{int(m.group(1)):02d}" if m else id_without_ext

    clean_sha = str(commit_sha or "").strip()
    if clean_sha.startswith("commit:"):
        clean_sha = clean_sha.split(":", 1)[1].strip()
    clean_sha = clean_sha.strip("'\"")

    issues_dir = feature_dir / "issues"
    dag_complete = False
    if issues_dir.is_dir():
        dag_complete = is_dag_completed(issues_dir, validator=v)

    target_failing = task_graph_file
    try:
        if task_graph_file.is_file():
            target_failing = task_graph_file
            update_task_graph_progress(
                task_graph_path=task_graph_file,
                ticket_ref=canonical_id,
                new_status=status,
                dag_complete=dag_complete,
                commit_sha=clean_sha,
                validator=v,
                raise_on_error=True,
            )

        target_failing = feature_dir / "session.json"
        _record_verified_commit_in_anchor(
            validator=v,
            feature_dir=feature_dir,
            clean_sha=clean_sha,
            active_phase="code-review" if dag_complete else None,
            raise_on_error=True,
        )
    except OSError as exc:
        failing_target = _normalize_failing_path(target_failing, exc)
        err_res = handle_filesystem_io_error(
            target_path=failing_target,
            exc=exc,
            ticket_id=canonical_id,
            commit_sha=clean_sha,
            feature_dir=feature_dir,
            action="synchronize task graph and session anchor on disk",
            app_data_dir=app_data_dir,
        )
        raise FilesystemSyncError(err_res.message, err_res) from exc

    return task_graph_file


def format_lean_progress_stream(
    ticket_id: str | int,
    commit_sha: str | None = "",
    task_graph_path: Path | str | None = None,
    *,
    feature_dir: Path | str | None = None,
    feature_slug: str | None = None,
    total_tickets: int | None = None,
    resolved_tickets: int | None = None,
    status: str = "resolved",
    raw_output: str | None = None,
    raw_trace: str | None = None,
    sync_on_disk: bool = False,
    validator: ManifestValidator | None = None,
    app_data_dir: Path | str | None = None,
) -> str:
    """
    [LEAN-01] [LEAN-02] Emits strictly 2-line bounded chat progress stream notification.
    Line 1: [<resolved>/<total>] ✅ Ticket '<id>' resolved (commit: '<sha>')
    Line 2: 📁 **Task Graph**: [`<rel_path>`](file://<abs_path>)
    Strictly bars raw compiler traces, Markdown task tables, or Mermaid diagrams from transcripts.
    Optionally synchronizes task graph on disk when sync_on_disk=True.
    """
    v = validator or ManifestValidator()
    raw_id = str(ticket_id).strip().replace("\n", "").replace("\r", "")
    id_without_ext = raw_id[:-3].strip() if raw_id.lower().endswith(".md") else raw_id
    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", id_without_ext, re.IGNORECASE)
    canonical_id = f"{int(m.group(1)):02d}" if m else id_without_ext

    clean_sha = str(commit_sha or "").strip().replace("\n", "").replace("\r", "")
    if clean_sha.startswith("commit:"):
        clean_sha = clean_sha.split(":", 1)[1].strip()
    clean_sha = clean_sha.strip("'\"")

    tg_file: Path | None = None
    resolved_feature_dir: Path | None = None

    if feature_dir:
        resolved_feature_dir = Path(feature_dir).resolve()

    if task_graph_path:
        p = Path(task_graph_path).resolve()
        if p.is_file() or p.suffix.lower() == ".md" or p.name.lower() == "task-graph.md":
            tg_file = p
            if resolved_feature_dir is None:
                resolved_feature_dir = p.parent
        elif p.is_dir():
            tg_file = p / "task-graph.md"
            if resolved_feature_dir is None:
                resolved_feature_dir = p
        else:
            tg_file = p
            if resolved_feature_dir is None:
                resolved_feature_dir = p.parent
    elif resolved_feature_dir:
        tg_file = resolved_feature_dir / "task-graph.md"
    elif feature_slug:
        resolved_feature_dir = REPO_ROOT / ".scratch" / feature_slug
        tg_file = resolved_feature_dir / "task-graph.md"
    else:
        for cand in [
            Path(".scratch/task-graph.md"),
            REPO_ROOT / ".scratch/task-graph.md",
        ]:
            if cand.is_file():
                tg_file = cand.resolve()
                resolved_feature_dir = tg_file.parent
                break
        if not tg_file:
            resolved_feature_dir = REPO_ROOT / ".scratch"
            tg_file = resolved_feature_dir / "task-graph.md"

    is_current_resolved = "resolved" in status.lower() or "✅" in status
    sync_status = "✅ resolved" if is_current_resolved else (
        "🟡 in-progress" if ("in-progress" in status.lower() or "🟡" in status) else status
    )

    if sync_on_disk and resolved_feature_dir:
        sync_task_graph_on_disk(
            feature_dir_or_task_graph=tg_file,
            ticket_id=canonical_id,
            commit_sha=clean_sha,
            status=sync_status,
            validator=v,
            app_data_dir=app_data_dir,
        )

    if total_tickets is None or resolved_tickets is None:
        current_num = int(canonical_id) if canonical_id.isdigit() else None
        if tg_file.is_file():
            tg_parsed = parse_task_graph_tickets(tg_file)
            if tg_parsed:
                if total_tickets is None:
                    total_tickets = len(tg_parsed)
                if resolved_tickets is None:
                    count = 0
                    current_matched = False
                    for t in tg_parsed:
                        t_id = str(t.get("id", "")).strip()
                        t_status = str(t.get("status", "")).lower()
                        t_resolved = "resolved" in t_status or "✅" in t_status
                        is_target = (t_id == canonical_id) or (current_num is not None and t_id.isdigit() and int(t_id) == current_num)
                        if is_target:
                            current_matched = True
                            if is_current_resolved or t_resolved:
                                count += 1
                        elif t_resolved:
                            count += 1
                    if not current_matched and is_current_resolved:
                        count += 1
                        total_tickets += 1
                    resolved_tickets = count
        elif resolved_feature_dir and (resolved_feature_dir / "issues").is_dir():
            try:
                scanned = v.scan_tickets_from_tracker(resolved_feature_dir / "issues")
                if scanned:
                    if total_tickets is None:
                        total_tickets = len(scanned)
                    if resolved_tickets is None:
                        count = 0
                        current_matched = False
                        for t in scanned:
                            t_id = str(t.get("id", "")).strip()
                            t_status = str(t.get("status", "")).lower()
                            t_resolved = v._is_status_resolved(t_status)
                            is_target = (t_id == canonical_id) or (current_num is not None and t_id.isdigit() and int(t_id) == current_num)
                            if is_target:
                                current_matched = True
                                if is_current_resolved or t_resolved:
                                    count += 1
                            elif t_resolved:
                                count += 1
                        if not current_matched and is_current_resolved:
                            count += 1
                            total_tickets += 1
                        resolved_tickets = count
            except Exception:
                pass

    if total_tickets is not None and total_tickets > 0 and resolved_tickets is not None:
        resolved_tickets = min(resolved_tickets, total_tickets)
        progress_prefix = f"[{resolved_tickets}/{total_tickets}] "
    else:
        progress_prefix = ""

    if is_current_resolved:
        line1 = f"{progress_prefix}✅ Ticket '{canonical_id}' resolved (commit: '{clean_sha}')"
    elif "in-progress" in status.lower() or "🟡" in status:
        line1 = f"{progress_prefix}🟡 Ticket '{canonical_id}' in-progress" + (f" (commit: '{clean_sha}')" if clean_sha else "")
    else:
        line1 = f"{progress_prefix}{status} Ticket '{canonical_id}'" + (f" (commit: '{clean_sha}')" if clean_sha else "")

    abs_tg = tg_file.resolve()
    abs_uri = abs_tg.as_uri()

    tg_posix = abs_tg.as_posix()
    if "/.scratch/" in tg_posix:
        rel_label = ".scratch/" + tg_posix.split("/.scratch/", 1)[1]
    elif tg_posix.startswith(".scratch/"):
        rel_label = tg_posix
    else:
        try:
            rel_label = abs_tg.relative_to(REPO_ROOT).as_posix()
        except Exception:
            try:
                rel_label = abs_tg.relative_to(Path.cwd().resolve()).as_posix()
            except Exception:
                rel_label = abs_tg.name

    rel_label = rel_label.replace("\n", "").replace("\r", "")
    line2 = f"📁 **Task Graph**: [`{rel_label}`]({abs_uri})"
    return f"{line1}\n{line2}"


def claim_ticket(
    ticket_ref: str,
    root_dir: Path | str | None = None,
    tracker_dir: Path | str | None = None,
    branch: str = "",
) -> ResolutionResult:
    """
    [CLAIM-01] [ERR-CLAIM-01] Atomically claims a ticket on disk.
    Updates ticket markdown frontmatter to '**Status:** in-progress' and
    synchronizes .scratch/<feature-slug>/task-graph.md (row marked '🟡 in-progress',
    Mermaid node marked '(In Progress)'), with safe fallback when task-graph.md is missing.
    """
    if not ticket_ref or not str(ticket_ref).strip():
        return ResolutionResult(1, "Error: ticket-id must be a non-empty string.")

    clean_ref = str(ticket_ref).strip()
    validator = ManifestValidator()

    if tracker_dir and str(tracker_dir).strip():
        search_dir = Path(tracker_dir).resolve()
    elif root_dir and str(root_dir).strip():
        search_dir = Path(root_dir).resolve()
    else:
        cwd = Path.cwd().resolve()
        if (cwd / ".scratch").is_dir() or (cwd / "issues").is_dir() or cwd.name == "issues":
            search_dir = cwd
        elif (REPO_ROOT / ".scratch").is_dir() or (REPO_ROOT / "issues").is_dir():
            search_dir = REPO_ROOT
        else:
            search_dir = cwd

    if not search_dir.exists():
        return ResolutionResult(1, f"Error: Search directory does not exist: {search_dir}")

    try:
        ticket_path = validator.resolve_ticket_shorthand(search_dir, clean_ref)
    except FileNotFoundError as fnf_err:
        return ResolutionResult(1, f"Error: Ticket '{clean_ref}' not found in {search_dir}: {fnf_err}")
    except Exception as exc:
        return ResolutionResult(1, f"Error resolving ticket shorthand '{clean_ref}': {exc}")

    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", ticket_path.stem)
    canonical_id = f"{int(m.group(1)):02d}" if m else ticket_path.stem

    issues_dir = ticket_path.parent
    feature_dir = issues_dir.parent if issues_dir.name == "issues" else issues_dir

    # [ERR-DRAIN-01] Detect circular dependencies in task graph DAG before claiming
    cycle_check = detect_dag_cycles(feature_dir)
    if cycle_check.has_cycle:
        return ResolutionResult(1, cycle_check.diagnostic, dispatched=False, suppressed=False)

    try:
        validator.update_ticket_status(ticket_path, "in-progress")
    except Exception as exc:
        return ResolutionResult(1, f"Error updating ticket status on disk for '{ticket_path}': {exc}")

    task_graph_candidates = [
        feature_dir / "task-graph.md",
        issues_dir / "task-graph.md",
        search_dir / "task-graph.md",
        search_dir / ".scratch" / feature_dir.name / "task-graph.md",
        REPO_ROOT / ".scratch" / feature_dir.name / "task-graph.md",
    ]

    seen_tg_paths: set[Path] = set()
    for tg_candidate in task_graph_candidates:
        try:
            if tg_candidate.is_file():
                resolved_tg = tg_candidate.resolve()
                if resolved_tg not in seen_tg_paths:
                    seen_tg_paths.add(resolved_tg)
                    update_task_graph_progress(
                        resolved_tg,
                        canonical_id,
                        "🟡 in-progress",
                        dag_complete=False,
                        validator=validator,
                    )
        except Exception:
            pass

    confirm_msg = f"✅ Ticket '{canonical_id}' claimed on disk (status: 'in-progress')."
    return ResolutionResult(0, confirm_msg, dispatched=False, suppressed=False)


def resolve_ticket_atomic(
    ticket_ref: str,
    commit_sha: str,
    root_dir: Path | str | None = None,
    tracker_dir: Path | str | None = None,
    client_path: Path | str | None = None,
    timeout_seconds: float = 15.0,
    summary: str = "",
    branch: str = "",
    current_conversation_id: str | None = None,
    app_data_dir: Path | str | None = None,
    lean_summary: bool = False,
    artifact_path: Path | str | None = None,
    lean_stream: bool = False,
) -> ResolutionResult:
    """
    [RES-01] [RES-02] [IDEMP-01] [RUN-02] [PRUNE-01] [API-01] [API-02] Atomically updates ticket status to resolved on disk.
    Executes without referencing socket ports or network timeouts; ConnectRPC signal dispatch
    is decommissioned in favor of localized on-disk state updates and terminal output guidance.
    The artifact_path parameter is deprecated as a safe no-op for backward compatibility ([API-01]).
    """
    if not ticket_ref or not str(ticket_ref).strip():
        return ResolutionResult(1, "Error: ticket-id must be a non-empty string.")

    clean_ref = str(ticket_ref).strip()
    clean_sha = str(commit_sha).strip()

    if not clean_sha or clean_sha.lower() in ("none", "null", "undefined") or re.search(r"[\s|]", clean_sha):
        return ResolutionResult(1, f"Error: Invalid commit-sha '{commit_sha}'. A valid non-empty git commit SHA or reference is required.")

    validator = ManifestValidator()

    if tracker_dir and str(tracker_dir).strip():
        search_dir = Path(tracker_dir).resolve()
    elif root_dir and str(root_dir).strip():
        search_dir = Path(root_dir).resolve()
    else:
        cwd = Path.cwd().resolve()
        if (cwd / ".scratch").is_dir() or (cwd / "issues").is_dir() or cwd.name == "issues":
            search_dir = cwd
        elif (REPO_ROOT / ".scratch").is_dir() or (REPO_ROOT / "issues").is_dir():
            search_dir = REPO_ROOT
        else:
            search_dir = cwd

    if not search_dir.exists():
        return ResolutionResult(1, f"Error: Search directory does not exist: {search_dir}")

    try:
        ticket_path = validator.resolve_ticket_shorthand(search_dir, clean_ref)
    except FileNotFoundError as fnf_err:
        return ResolutionResult(1, f"Error: Ticket '{clean_ref}' not found in {search_dir}: {fnf_err}")
    except Exception as exc:
        return ResolutionResult(1, f"Error resolving ticket shorthand '{clean_ref}': {exc}")

    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", ticket_path.stem)
    canonical_id = f"{int(m.group(1)):02d}" if m else ticket_path.stem

    issues_dir = ticket_path.parent
    feature_dir = issues_dir.parent if issues_dir.name == "issues" else issues_dir

    # [RUN-02] Verify execution state machine presence and stage gating before resolving
    state_dir = feature_dir if (feature_dir / "execution-state.json").is_file() else (
        search_dir if (search_dir / "execution-state.json").is_file() else (
            issues_dir if (issues_dir / "execution-state.json").is_file() else feature_dir
        )
    )
    exec_state: dict[str, Any] | None = None
    if load_execution_state:
        try:
            exec_state = load_execution_state(state_dir)
        except (json.JSONDecodeError, OSError, ValueError):
            exec_state = None
    if not exec_state and (state_dir / "execution-state.json").is_file():
        try:
            raw_s = json.loads((state_dir / "execution-state.json").read_text(encoding="utf-8"))
            if isinstance(raw_s, dict):
                exec_state = raw_s
        except (json.JSONDecodeError, OSError, ValueError):
            exec_state = None

    if not exec_state:
        return ResolutionResult(
            1,
            f"Error: execution-state.json not found in '{state_dir}'. "
            f"Ticket resolution requires active execution state machine at {STAGE_5_COMMIT_AND_RESOLVE} [RUN-02].",
        )

    active_stage = str(exec_state.get("activeStage") or "").strip()
    if active_stage != STAGE_5_COMMIT_AND_RESOLVE:
        return ResolutionResult(
            1,
            f"Error: Invalid activeStage '{active_stage}' in execution-state.json. "
            f"Ticket resolution requires activeStage == '{STAGE_5_COMMIT_AND_RESOLVE}' [RUN-02].",
        )

    # [IDEMP-01] Commit-Based Idempotency Guard (ADR 0027):
    # Idempotency is anchored strictly to verified git commit SHAs in session.json (reviewedCommits),
    # rather than mutable on-disk markdown frontmatter.
    anchor_data = _read_session_anchor_data(validator, feature_dir)

    existing_commits: list[str] = []
    if anchor_data and isinstance(anchor_data.get("reviewedCommits"), list):
        existing_commits = [str(c).strip() for c in anchor_data.get("reviewedCommits", [])]

    clean_sha_norm = clean_sha.lower()
    existing_commits_norm = [c.lower() for c in existing_commits]
    is_commit_recorded = (
        clean_sha_norm in existing_commits_norm
        or any(
            (len(c) >= 7 and len(clean_sha_norm) >= 7 and (clean_sha_norm.startswith(c) or c.startswith(clean_sha_norm)))
            for c in existing_commits_norm
        )
    )

    task_graph_candidates = [
        feature_dir / "task-graph.md",
        issues_dir / "task-graph.md",
        search_dir / "task-graph.md",
        search_dir / ".scratch" / feature_dir.name / "task-graph.md",
    ]

    seen_tg_paths: set[Path] = set()

    if is_commit_recorded:
        try:
            validator.update_ticket_status(ticket_path, "resolved")
        except (OSError, IOError) as exc:
            return handle_filesystem_io_error(
                target_path=ticket_path,
                exc=exc,
                ticket_id=canonical_id,
                commit_sha=clean_sha,
                feature_dir=feature_dir,
                action="update ticket status frontmatter",
                app_data_dir=app_data_dir,
            )
        except Exception:
            pass

        target_failing = next((c for c in task_graph_candidates if c.is_file()), feature_dir / "task-graph.md")
        try:
            dag_complete = is_dag_completed(issues_dir, validator=validator)
            for tg_candidate in task_graph_candidates:
                if tg_candidate.is_file():
                    resolved_tg = tg_candidate.resolve()
                    if resolved_tg not in seen_tg_paths:
                        seen_tg_paths.add(resolved_tg)
                        target_failing = tg_candidate
                        update_task_graph_progress(
                            tg_candidate,
                            canonical_id,
                            "✅ resolved",
                            dag_complete=dag_complete,
                            commit_sha=clean_sha,
                            validator=validator,
                            raise_on_error=True,
                        )
            target_failing = feature_dir / "session.json"
            _record_verified_commit_in_anchor(
                validator,
                feature_dir,
                clean_sha,
                active_phase="code-review" if dag_complete else None,
                raise_on_error=True,
            )
        except OSError as exc:
            failing_target = _normalize_failing_path(target_failing, exc)
            return handle_filesystem_io_error(
                target_path=failing_target,
                exc=exc,
                ticket_id=canonical_id,
                commit_sha=clean_sha,
                feature_dir=feature_dir,
                action="synchronize task graph and session anchor on disk",
                app_data_dir=app_data_dir,
            )

        if lean_stream:
            tg_cand_stream = next((c for c in task_graph_candidates if c.is_file()), feature_dir / "task-graph.md")
            idemp_msg = format_lean_progress_stream(
                ticket_id=canonical_id,
                commit_sha=clean_sha,
                task_graph_path=tg_cand_stream,
                feature_dir=feature_dir,
                validator=validator,
            )
        else:
            completion_extra = format_operator_handoff(
                issues_dir,
                validator=validator,
                dag_complete=dag_complete,
                lean_summary=lean_summary,
                artifact_path=artifact_path,
            )
            sep = "\n\n" if lean_summary else ""
            idemp_msg = (
                f"ℹ️ Commit '{clean_sha}' for ticket '{canonical_id}' is already recorded in session anchor (already marked resolved).\n"
                f"Ticket resolution skipped (idempotent).{sep}{completion_extra}"
            )
        _mark_execution_state_completed(state_dir)
        return ResolutionResult(0, idemp_msg, dispatched=False, suppressed=True)

    try:
        validator.update_ticket_status(ticket_path, "resolved")
    except (OSError, IOError) as exc:
        return handle_filesystem_io_error(
            target_path=ticket_path,
            exc=exc,
            ticket_id=canonical_id,
            commit_sha=clean_sha,
            feature_dir=feature_dir,
            action="update ticket status frontmatter",
            app_data_dir=app_data_dir,
        )
    except Exception as exc:
        return ResolutionResult(1, f"Error updating ticket status on disk for '{ticket_path}': {exc}")

    target_failing = next((c for c in task_graph_candidates if c.is_file()), feature_dir / "task-graph.md")
    try:
        dag_complete = is_dag_completed(issues_dir, validator=validator)
        for tg_candidate in task_graph_candidates:
            if tg_candidate.is_file():
                resolved_tg = tg_candidate.resolve()
                if resolved_tg not in seen_tg_paths:
                    seen_tg_paths.add(resolved_tg)
                    target_failing = tg_candidate
                    update_task_graph_progress(
                        tg_candidate,
                        canonical_id,
                        "✅ resolved",
                        dag_complete=dag_complete,
                        commit_sha=clean_sha,
                        validator=validator,
                        raise_on_error=True,
                    )

        target_failing = feature_dir / "session.json"
        _record_verified_commit_in_anchor(
            validator,
            feature_dir,
            clean_sha,
            active_phase="code-review" if dag_complete else None,
            raise_on_error=True,
        )
    except OSError as exc:
        failing_target = _normalize_failing_path(target_failing, exc)
        return handle_filesystem_io_error(
            target_path=failing_target,
            exc=exc,
            ticket_id=canonical_id,
            commit_sha=clean_sha,
            feature_dir=feature_dir,
            action="synchronize task graph and session anchor on disk",
            app_data_dir=app_data_dir,
        )

    # Structural discovery validation hook: discover_command_center availability check on validator
    _ = getattr(validator, "discover_command_center", None)

    if lean_stream:
        tg_cand_stream = next((c for c in task_graph_candidates if c.is_file()), feature_dir / "task-graph.md")
        confirm_msg = format_lean_progress_stream(
            ticket_id=canonical_id,
            commit_sha=clean_sha,
            task_graph_path=tg_cand_stream,
            feature_dir=feature_dir,
            validator=validator,
        )
    else:
        completion_extra = format_operator_handoff(
            issues_dir,
            validator=validator,
            dag_complete=dag_complete,
            lean_summary=lean_summary,
            artifact_path=artifact_path,
        )
        sep = "\n\n" if lean_summary else ""
        confirm_msg = (
            f"✅ Ticket '{canonical_id}' marked resolved on disk (commit: '{clean_sha}').{sep}{completion_extra}"
        )
    _mark_execution_state_completed(state_dir)
    return ResolutionResult(0, confirm_msg, dispatched=False, suppressed=False)


def verify_commit_and_reconcile(
    ticket_ref: str,
    root_dir: Path | str | None = None,
    tracker_dir: Path | str | None = None,
    commit_sha: str | None = None,
    branch: str = "",
    app_data_dir: Path | str | None = None,
    lean_summary: bool = False,
    git_dir: Path | str | None = None,
    lean_stream: bool = False,
) -> ReconciliationResult:
    """
    [RECON-01] [ERR-RECON-01] [ERR-RECON-02] Verifies physical git commit evidence on HEAD and self-heals task graph state.
    - Inspects Git repository state for active index lock or detached HEAD condition ([ERR-RECON-02]).
    - Inspects Git HEAD (or specified commit SHA) to verify physical git commit evidence.
    - If zero new commits or code modifications associated with the ticket exist on HEAD,
      rejects the claim, returns an explicit rejection alert warning, and keeps ticket status unmutated ([ERR-RECON-01]).
    - If new git commit evidence exists, verifies ticket frontmatter and task-graph.md status;
      if either is un-resolved, repairs on-disk state in-place and re-evaluates the DAG to identify newly unblocked frontier tickets ([RECON-01]).
    """
    if not ticket_ref or not str(ticket_ref).strip():
        return ReconciliationResult(1, "Error: ticket-id must be a non-empty string.", is_rejected=True)

    clean_ref = str(ticket_ref).strip()
    validator = ManifestValidator()

    if tracker_dir and str(tracker_dir).strip():
        search_dir = Path(tracker_dir).resolve()
    elif root_dir and str(root_dir).strip():
        search_dir = Path(root_dir).resolve()
    else:
        cwd = Path.cwd().resolve()
        if (cwd / ".scratch").is_dir() or (cwd / "issues").is_dir() or cwd.name == "issues":
            search_dir = cwd
        elif (REPO_ROOT / ".scratch").is_dir() or (REPO_ROOT / "issues").is_dir():
            search_dir = REPO_ROOT
        else:
            search_dir = cwd

    if not search_dir.exists():
        return ReconciliationResult(
            1,
            f"Error: Search directory does not exist: {search_dir}",
            ticket_id=clean_ref,
            is_rejected=True,
        )

    try:
        ticket_path = validator.resolve_ticket_shorthand(search_dir, clean_ref)
    except FileNotFoundError as fnf_err:
        return ReconciliationResult(
            1,
            f"Error: Ticket '{clean_ref}' not found in {search_dir}: {fnf_err}",
            ticket_id=clean_ref,
            is_rejected=True,
        )
    except Exception as exc:
        return ReconciliationResult(
            1,
            f"Error resolving ticket shorthand '{clean_ref}': {exc}",
            ticket_id=clean_ref,
            is_rejected=True,
        )

    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", ticket_path.stem)
    canonical_id = f"{int(m.group(1)):02d}" if m else ticket_path.stem
    numeric_id = int(m.group(1)) if m else None

    issues_dir = ticket_path.parent
    feature_dir = issues_dir.parent if issues_dir.name == "issues" else issues_dir

    target_repo = Path(git_dir).resolve() if git_dir else (
        Path(root_dir).resolve() if root_dir else feature_dir
    )
    git_root: Path | None = None
    curr = target_repo
    while True:
        if (curr / ".git").exists():
            git_root = curr
            break
        if curr.parent == curr:
            break
        curr = curr.parent

    if not git_root:
        try:
            p = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=str(target_repo),
                capture_output=True,
                text=True,
                timeout=5,
            )
            if p.returncode == 0 and p.stdout.strip():
                git_root = Path(p.stdout.strip())
        except Exception:
            pass

    if not git_root:
        git_root = target_repo

    # [ERR-RECON-02] Active Git lock file check
    git_entry = git_root / ".git"
    lock_file: Path | None = None
    if git_entry.is_file():
        try:
            gd_text = git_entry.read_text(encoding="utf-8").strip()
            if gd_text.startswith("gitdir:"):
                gd_raw = gd_text.split(":", 1)[1].strip()
                gd_path = Path(gd_raw)
                if not gd_path.is_absolute():
                    gd_path = (git_root / gd_path).resolve()
                lock_file = gd_path / "index.lock"
        except Exception:
            pass
    elif git_entry.is_dir():
        lock_file = git_entry / "index.lock"

    if lock_file and lock_file.exists():
        warning_msg = (
            f"⚠️ Repository Lock Alert: An active Git lock file was detected at '{lock_file}'. "
            f"Another Git process may be running, or a stale lock remains. Remove the lock file or "
            f"wait for concurrent processes to complete before reconciling ticket '{canonical_id}'. "
            f"Ticket status remains unmutated."
        )
        return ReconciliationResult(1, warning_msg, ticket_id=canonical_id, is_rejected=True)

    # [ERR-RECON-02] Detached HEAD state check
    sym_proc = subprocess.run(
        ["git", "symbolic-ref", "-q", "HEAD"],
        cwd=str(git_root),
        capture_output=True,
        text=True,
        timeout=5,
    )
    if sym_proc.returncode != 0:
        warning_msg = (
            f"⚠️ Detached HEAD Alert: Git repository is in a detached HEAD state. "
            f"Reconciliation requires an active branch to verify and record commits for ticket '{canonical_id}'. "
            f"Please switch to or create a branch before proceeding. Ticket status remains unmutated."
        )
        return ReconciliationResult(1, warning_msg, ticket_id=canonical_id, is_rejected=True)

    head_proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(git_root),
        capture_output=True,
        text=True,
        timeout=5,
    )
    if head_proc.returncode != 0 or not head_proc.stdout.strip():
        warning_msg = (
            f"⚠️ Rejection Alert: No physical git commit evidence was found on HEAD for ticket '{canonical_id}'. "
            f"The completion claim is rejected; ticket status remains unmutated."
        )
        return ReconciliationResult(1, warning_msg, ticket_id=canonical_id, is_rejected=True)

    head_sha = head_proc.stdout.strip()

    ticket_content = ticket_path.read_text(encoding="utf-8")
    ticket_meta = _parse_ticket_file_metadata(ticket_content, ticket_path.name)
    scenario_tags = ticket_meta.get("scenario_tags", [])

    associated_paths: list[str] = []
    raw_seam = str(ticket_meta.get("seam", "")).strip()
    if raw_seam:
        seam_path = raw_seam.split("#", 1)[0].strip()
        if seam_path:
            associated_paths.append(seam_path.replace("\\", "/"))
    raw_ctx = str(ticket_meta.get("context", "")).strip()
    if raw_ctx:
        ctx_path = raw_ctx.split("#", 1)[0].strip()
        if ctx_path:
            associated_paths.append(ctx_path.replace("\\", "/"))
    raw_ver = str(ticket_meta.get("verification", "")).strip()
    if raw_ver:
        for token in raw_ver.split():
            if ("/" in token or "." in token) and not token.startswith("-"):
                associated_paths.append(token.strip("'\";,").replace("\\", "/"))

    verified_sha: str | None = None
    if commit_sha and str(commit_sha).strip():
        clean_sha = str(commit_sha).strip()
        verify_proc = subprocess.run(
            ["git", "rev-parse", "--verify", f"{clean_sha}^{{commit}}"],
            cwd=str(git_root),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if verify_proc.returncode != 0 or not verify_proc.stdout.strip():
            warning_msg = (
                f"⚠️ Rejection Alert: Specified commit '{clean_sha}' does not exist on Git HEAD or repository history for ticket '{canonical_id}'. "
                f"The completion claim is rejected; ticket status remains unmutated."
            )
            return ReconciliationResult(1, warning_msg, ticket_id=canonical_id, is_rejected=True)
        verified_sha = verify_proc.stdout.strip()
    else:
        anchor_data = _read_session_anchor_data(validator, feature_dir)
        reviewed_commits: set[str] = set()
        if anchor_data and isinstance(anchor_data.get("reviewedCommits"), list):
            for c in anchor_data.get("reviewedCommits", []):
                cs = str(c).strip().lower()
                if cs:
                    reviewed_commits.add(cs)

        task_graph_candidates = [
            feature_dir / "task-graph.md",
            issues_dir / "task-graph.md",
            search_dir / "task-graph.md",
            search_dir / ".scratch" / feature_dir.name / "task-graph.md",
            REPO_ROOT / ".scratch" / feature_dir.name / "task-graph.md",
        ]
        tg_file = next((c for c in task_graph_candidates if c.is_file()), None)
        other_ticket_commits: dict[str, str] = {}
        if tg_file:
            try:
                tg_ticks = parse_task_graph_tickets(tg_file)
                for t in tg_ticks:
                    t_id = str(t.get("id", "")).strip().lstrip("#")
                    if t_id.isdigit():
                        t_id = f"{int(t_id):02d}"
                    c_sha = str(t.get("verified_commit", "")).strip()
                    if c_sha and c_sha != "-":
                        other_ticket_commits[t_id] = c_sha
                        if t_id != canonical_id:
                            reviewed_commits.add(c_sha.lower())
            except Exception:
                pass

        if canonical_id in other_ticket_commits:
            cand_sha = other_ticket_commits[canonical_id]
            check_proc = subprocess.run(
                ["git", "rev-parse", "--verify", f"{cand_sha}^{{commit}}"],
                cwd=str(git_root),
                capture_output=True,
                text=True,
                timeout=5,
            )
            if check_proc.returncode == 0 and check_proc.stdout.strip():
                verified_sha = check_proc.stdout.strip()

        if not verified_sha:
            log_proc = subprocess.run(
                ["git", "log", "-n", "30", "--format=%H|%s"],
                cwd=str(git_root),
                capture_output=True,
                text=True,
                timeout=5,
            )
            if log_proc.returncode == 0 and log_proc.stdout.strip():
                lines = [ln.strip() for ln in log_proc.stdout.strip().splitlines() if ln.strip()]
                for line in lines:
                    parts = line.split("|", 1)
                    c_hash = parts[0].strip()
                    c_subject = parts[1].strip() if len(parts) > 1 else ""

                    if c_hash.lower() in reviewed_commits:
                        continue

                    matches_ticket = False
                    if numeric_id is not None:
                        pat = rf"(?i)\b(?:ticket|issue|feat|fix|refactor|test)?[^a-zA-Z0-9]*(?:0*{numeric_id}|{re.escape(canonical_id)})\b"
                        if re.search(pat, c_subject):
                            matches_ticket = True
                    if not matches_ticket and (f"#{canonical_id}" in c_subject or f"({canonical_id})" in c_subject or canonical_id in c_subject.split()):
                        matches_ticket = True
                    if not matches_ticket and scenario_tags:
                        for tag in scenario_tags:
                            if tag.lower() in c_subject.lower():
                                matches_ticket = True
                                break

                    if not matches_ticket:
                        mentions_other_ticket = False
                        other_m = re.search(r"(?i)\b(?:ticket|issue|feat|fix)[^a-zA-Z0-9]*([0-9]{1,3})\b", c_subject)
                        if other_m:
                            other_id = int(other_m.group(1))
                            if numeric_id is None or other_id != numeric_id:
                                mentions_other_ticket = True

                        if not mentions_other_ticket and associated_paths:
                            diff_proc = subprocess.run(
                                ["git", "show", "--name-only", "--format=", c_hash],
                                cwd=str(git_root),
                                capture_output=True,
                                text=True,
                                timeout=5,
                            )
                            if diff_proc.returncode == 0 and diff_proc.stdout.strip():
                                touched_files = [
                                    tf.strip().replace("\\", "/")
                                    for tf in diff_proc.stdout.strip().splitlines()
                                    if tf.strip()
                                ]
                                for assoc in associated_paths:
                                    if any(assoc in tf or tf in assoc for tf in touched_files):
                                        matches_ticket = True
                                        break

                    if matches_ticket:
                        verified_sha = c_hash
                        break

    if not verified_sha:
        warning_msg = (
            f"⚠️ Rejection Alert: No physical git commit evidence was found on HEAD for ticket '{canonical_id}'. "
            f"The completion claim is rejected; ticket status remains unmutated."
        )
        return ReconciliationResult(1, warning_msg, ticket_id=canonical_id, is_rejected=True)

    curr_status = validator._extract_ticket_status_from_text(ticket_content)
    is_frontmatter_resolved = validator._is_status_resolved(curr_status)

    task_graph_candidates = [
        feature_dir / "task-graph.md",
        issues_dir / "task-graph.md",
        search_dir / "task-graph.md",
        search_dir / ".scratch" / feature_dir.name / "task-graph.md",
        REPO_ROOT / ".scratch" / feature_dir.name / "task-graph.md",
    ]
    tg_file = next((c for c in task_graph_candidates if c.is_file()), None)

    is_tg_resolved = False
    if tg_file:
        try:
            tg_ticks = parse_task_graph_tickets(tg_file)
            for t in tg_ticks:
                t_id = str(t.get("id", "")).strip().lstrip("#")
                if t_id.isdigit():
                    t_id = f"{int(t_id):02d}"
                if t_id == canonical_id:
                    st = str(t.get("status", "")).strip()
                    if validator._is_status_resolved(st):
                        is_tg_resolved = True
                    break
        except Exception:
            pass

    needs_repair = (not is_frontmatter_resolved) or (not is_tg_resolved)

    if needs_repair:
        validator.update_ticket_status(ticket_path, "resolved")
        dag_complete = is_dag_completed(issues_dir, validator=validator)
        seen_tg: set[Path] = set()
        for tg_cand in task_graph_candidates:
            if tg_cand.is_file():
                res_tg = tg_cand.resolve()
                if res_tg not in seen_tg:
                    seen_tg.add(res_tg)
                    update_task_graph_progress(
                        res_tg,
                        canonical_id,
                        "✅ resolved",
                        dag_complete=dag_complete,
                        commit_sha=verified_sha,
                        validator=validator,
                    )

        _record_verified_commit_in_anchor(
            validator,
            feature_dir,
            verified_sha,
            active_phase="code-review" if dag_complete else None,
        )

        state_dir = feature_dir if (feature_dir / "execution-state.json").is_file() else issues_dir
        _mark_execution_state_completed(state_dir)
        reconciled = True
    else:
        dag_complete = is_dag_completed(issues_dir, validator=validator)
        _record_verified_commit_in_anchor(
            validator,
            feature_dir,
            verified_sha,
            active_phase="code-review" if dag_complete else None,
        )
        if dag_complete:
            seen_tg = set()
            for tg_cand in task_graph_candidates:
                if tg_cand.is_file():
                    res_tg = tg_cand.resolve()
                    if res_tg not in seen_tg:
                        seen_tg.add(res_tg)
                        update_task_graph_progress(
                            res_tg,
                            canonical_id,
                            "✅ resolved",
                            dag_complete=True,
                            commit_sha=verified_sha,
                            validator=validator,
                        )
        reconciled = False

    scanned_tickets = validator.scan_tickets_from_tracker(issues_dir)
    unblocked_frontier = validator.calculate_unblocked_frontier(scanned_tickets)

    if lean_stream:
        tg_cand_stream = tg_file or (feature_dir / "task-graph.md")
        msg = format_lean_progress_stream(
            ticket_id=canonical_id,
            commit_sha=verified_sha,
            task_graph_path=tg_cand_stream,
            feature_dir=feature_dir,
            validator=validator,
        )
    else:
        if reconciled:
            msg = (
                f"✅ [RECON-01] Reconciled ticket '{canonical_id}' on disk (commit: '{verified_sha}'). "
                f"DAG re-evaluated: newly unblocked frontier: {unblocked_frontier or 'None (All resolved)'}."
            )
        else:
            msg = (
                f"✅ [RECON-01] Verified ticket '{canonical_id}' on Git HEAD (commit: '{verified_sha}'). "
                f"DAG re-evaluated: active frontier: {unblocked_frontier or 'None (All resolved)'}."
            )

        if lean_summary:
            tg_target = tg_file or (feature_dir / "task-graph.md")
            completion_extra = format_operator_handoff(
                issues_dir,
                validator=validator,
                task_graph_path=tg_target,
                lean_summary=True,
                dag_complete=dag_complete,
            )
            if completion_extra:
                msg = f"{msg}\n\n{completion_extra}"

    return ReconciliationResult(
        0,
        msg,
        reconciled=reconciled,
        verified_commit=verified_sha,
        unblocked_frontier=unblocked_frontier,
        ticket_id=canonical_id,
        is_rejected=False,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="resolve-ticket.sh",
        description="Atomic Ticket Resolution CLI Helper",
    )
    parser.add_argument("ticket_id", nargs="?", default="", help="Ticket identifier (e.g. '01', '#01', '01-name.md')")
    parser.add_argument("commit_sha", nargs="?", default="", help="Git commit SHA of the verified slice")
    parser.add_argument("--summary", default="", help="Optional summary of completed work")
    parser.add_argument("--branch", default="", help="Active git branch (auto-detected if omitted)")
    parser.add_argument("--root", default="", help="Repository or workspace root directory")
    parser.add_argument("--tracker-dir", default="", help="Explicit path to issues tracker directory")
    parser.add_argument("--lean", "--lean-summary", dest="lean_summary", action="store_true", help="Format handoff under Lean 3-Line Summary Protocol")
    parser.add_argument("--stream", "--lean-stream", dest="lean_stream", action="store_true", help="Format handoff under Lean 2-Line Progress Stream Protocol ([LEAN-01])")
    parser.add_argument("--auto", action="store_true", help="Autonomous advancement mode ([CHECK-02])")
    parser.add_argument("--step", action="store_true", help="Single-step ticket execution mode ([CHECK-03])")
    parser.add_argument("--reconcile", action="store_true", help="Reconcile ticket status against Git commit evidence on HEAD ([RECON-01])")
    parser.add_argument("--brief", action="store_true", help="Generate self-contained worker starter brief(s) for active frontier tickets ([BRIEF-01], [BRIEF-02])")
    parser.add_argument("--validate-flags-only", action="store_true", help="Validate CLI flags mutual exclusion and exit")
    parser.add_argument("--artifact-path", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--check-dag-only", action="store_true", help="Inspect DAG completion status without resolving")
    parser.add_argument("--claim", action="store_true", help="Claim a ticket atomically (mark in-progress on disk)")
    parser.add_argument("--client-path", default="", help=argparse.SUPPRESS)
    parser.add_argument("--timeout", type=float, default=15.0, help=argparse.SUPPRESS)
    parser.add_argument("--current-conversation-id", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--app-data-dir", default=None, help=argparse.SUPPRESS)

    args = parser.parse_args(argv)

    flag_res = validate_cli_flags(args)
    if not flag_res.is_valid:
        sys.stderr.write(flag_res.diagnostic + "\n")
        return flag_res.exit_code

    if args.validate_flags_only:
        sys.stdout.write(flag_res.diagnostic + "\n")
        return flag_res.exit_code

    validator = ManifestValidator()
    root_arg = Path(args.root) if args.root else None
    tracker_arg = Path(args.tracker_dir) if args.tracker_dir else None

    if args.check_dag_only:
        search_target = tracker_arg or root_arg or REPO_ROOT
        try:
            all_resolved = is_dag_completed(search_target, validator=validator)
            status_label = "all_resolved" if all_resolved else "unresolved_tickets_remain"
            sys.stdout.write(f"DAG Status: {status_label}\n")
            return 0 if all_resolved else 1
        except Exception as exc:
            sys.stderr.write(f"Error checking DAG completion: {exc}\n")
            return 2

    if getattr(args, "brief", False):
        search_target = args.ticket_id or tracker_arg or root_arg or REPO_ROOT
        brief_output = format_worker_brief(search_target, root_dir=root_arg, validator=validator)
        sys.stdout.write(brief_output + "\n")
        return 0

    if args.claim:
        if not args.ticket_id:
            parser.print_usage(sys.stderr)
            sys.stderr.write("Error: <ticket-id> is required for --claim.\n")
            return 1
        res = claim_ticket(
            ticket_ref=args.ticket_id,
            root_dir=root_arg,
            tracker_dir=tracker_arg,
            branch=args.branch,
        )
        if res.exit_code == 0:
            sys.stdout.write(res.message + "\n")
        else:
            sys.stderr.write(res.message + "\n")
        return res.exit_code

    if args.reconcile:
        if not args.ticket_id:
            parser.print_usage(sys.stderr)
            sys.stderr.write("Error: <ticket-id> is required for --reconcile.\n")
            return 1
        recon_res = verify_commit_and_reconcile(
            ticket_ref=args.ticket_id,
            root_dir=root_arg,
            tracker_dir=tracker_arg,
            commit_sha=args.commit_sha or None,
            branch=args.branch,
            lean_summary=args.lean_summary,
            app_data_dir=args.app_data_dir,
            lean_stream=getattr(args, "lean_stream", False),
        )
        if recon_res.exit_code == 0:
            sys.stdout.write(recon_res.message + "\n")
        else:
            sys.stderr.write(recon_res.message + "\n")
        return recon_res.exit_code

    if not args.ticket_id or not args.commit_sha:
        parser.print_usage(sys.stderr)
        sys.stderr.write("Error: Both <ticket-id> and <commit-sha> are required arguments.\n")
        return 1

    exit_code, output_msg = resolve_ticket_atomic(
        ticket_ref=args.ticket_id,
        commit_sha=args.commit_sha,
        root_dir=root_arg,
        tracker_dir=tracker_arg,
        summary=args.summary,
        branch=args.branch,
        lean_summary=args.lean_summary,
        artifact_path=args.artifact_path,
        lean_stream=args.lean_stream,
        app_data_dir=args.app_data_dir,
    )

    if exit_code == 0:
        sys.stdout.write(output_msg + "\n")
    else:
        sys.stderr.write(output_msg + "\n")

    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
