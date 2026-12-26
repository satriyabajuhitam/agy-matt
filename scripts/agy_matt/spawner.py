"""
scripts/agy_matt/spawner.py

Greenfield Python 3 stdlib Multi-Wave Auto-Chaining and Inactivity-Based
Progress Observability engine for agy-matt.
"""

from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time
from typing import TextIO

from .dag import (
    NON_TICKET_FILES,
    SEAM_LINE_RE,
    TICKET_STEM_RE,
    DagCycleError,
    compute_active_frontier,
    parse_ticket_markdown,
    strip_fenced_code_blocks,
    strip_status_decorations,
    validate_dag,
)
from .phase import (
    ReconciliationSummary,
    _find_git_lock,
    _find_git_root,
    _ticket_sort_key,
    reconcile_feature,
)
from .renderer import ScaffoldEmptyError, write_task_graph
from .spec import _parse_porcelain_z
from .state import (
    FeatureState,
    GitLockError,
    PathConfinementError,
    PhaseState,
    StateConflictError,
    StateError,
    StatePersistenceError,
    TicketState,
    _normalize_ticket_id as _state_normalize_ticket_id,
    claim_ticket,
    load_state,
    resolve_confined_path,
    resolve_feature_dir,
    resolve_workspace_root,
    save_state,
    unclaim_ticket,
)

__all__ = [
    "DEFAULT_GIT_LOCK_GRACE_SECONDS",
    "DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS",
    "DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS",
    "DEFAULT_HEARTBEAT_INTERVAL_SECONDS",
    "DEFAULT_MAX_CONCURRENCY",
    "DEFAULT_POLL_INTERVAL_SECONDS",
    "DEFAULT_PREFLIGHT_GIT_LOCK_GRACE_SECONDS",
    "DEFAULT_PREFLIGHT_GIT_LOCK_SLEEP_SECONDS",
    "DEFAULT_SAFE_CONCURRENCY",
    "DEFAULT_SEAM_SIBLING_SCAN_LIMIT",
    "DEFAULT_STALL_TIMEOUT_SECONDS",
    "DEFAULT_SUBAGENT_MAX_DEPTH",
    "DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES",
    "ActivityProbeResult",
    "SpawnTabResult",
    "WaveLoopOutcome",
    "build_spawn_parser",
    "build_worker_prompt",
    "collect_git_lock_forensics",
    "enforce_one_way_contract",
    "extract_conversation_id_from_payload",
    "format_progress_heartbeat",
    "is_worker_quiescent",
    "probe_worker_activity",
    "resolve_transcript_path",
    "resolve_worker_model",
    "run_multi_wave_loop",
    "spawn_conversation_tab",
    "spawn_main",
    "validate_worker_model",
]

DEFAULT_STALL_TIMEOUT_SECONDS: int = 600
DEFAULT_HEARTBEAT_INTERVAL_SECONDS: float = 60.0
DEFAULT_POLL_INTERVAL_SECONDS: float = 2.0
DEFAULT_GIT_LOCK_GRACE_SECONDS: float = 60.0
DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS: float = 10.0
DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS: float = 15.0
DEFAULT_PREFLIGHT_GIT_LOCK_GRACE_SECONDS: float = 10.0
DEFAULT_PREFLIGHT_GIT_LOCK_SLEEP_SECONDS: float = 0.5
DEFAULT_MAX_CONCURRENCY: int = 5
DEFAULT_SAFE_CONCURRENCY: int = 1
DEFAULT_SUBAGENT_MAX_DEPTH: int = 2
DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES: int = 10 * 1024 * 1024
DEFAULT_SEAM_SIBLING_SCAN_LIMIT: int = 200

_SUBAGENT_SPAWN_MARKER: str = "Created the following subagent:"
_CONV_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\Z")
_MARKDOWN_LINK_RE = re.compile(r"^\[([^\]]+)\]\(([^)]+)\)")
_RESOLVED_STATUSES: frozenset[str] = frozenset(
    {"resolved", "closed", "completed", "done"}
)
_IN_PROGRESS_STATUSES: frozenset[str] = frozenset({"in-progress", "in_progress"})
_NON_SPAWNABLE_STATUSES: frozenset[str] = frozenset(
    {"wontfix", "escalated-to-human", "escalated", "needs-info", "ready-for-human"}
)
_SOURCE_PRIORITY: dict[str, int] = {
    "transcript.jsonl": 8,
    "subagent_transcript": 7,
    "execution-state.json": 6,
    "state.json": 5,
    "stage1": 4,
    "ticket": 3,
    "seam": 2,
    "git": 1,
    "started_at": 0,
}
_MID_PIPELINE_STAGES: frozenset[str] = frozenset(
    {
        "STAGE_1_PREFLIGHT",
        "STAGE_2_BUILDER",
        "STAGE_3_ADAPTIVE_REVIEW",
        "STAGE_4_DOUBLE_VERIFY",
    }
)


@dataclass(frozen=True, slots=True)
class ActivityProbeResult:
    """Inactivity and stage telemetry snapshot for an active spawned worker ticket."""

    ticket_id: str
    stage: str
    last_activity_ts: float
    inactivity_seconds: float
    elapsed_seconds: float
    source: str
    transcript_path: Path | None


@dataclass(frozen=True, slots=True)
class WaveLoopOutcome:
    """Deterministic terminal outcome returned by run_multi_wave_loop()."""

    status: str
    exit_code: int
    waves_completed: int
    resolved_tickets: list[str]
    spawned_conversations: dict[str, str]
    diagnostic: str


def _resolve_feature_base(feature_dir: Path | str) -> Path:
    p = Path(feature_dir)
    if p.name == "state.json":
        return p.parent
    return p


def _normalize_ticket_id(ticket_id: str) -> str:
    clean = ticket_id.strip().lstrip("#")
    if not clean:
        return clean
    try:
        return _state_normalize_ticket_id(clean)
    except StateError:
        return clean


def _strip_status(raw_status: str) -> str:
    return strip_status_decorations(raw_status).lower().replace(" ", "-")


def _is_resolved(raw_status: str) -> bool:
    return _strip_status(raw_status) in _RESOLVED_STATUSES


def _is_in_progress(raw_status: str) -> bool:
    return _strip_status(raw_status) in _IN_PROGRESS_STATUSES


def _is_non_spawnable(raw_status: str) -> bool:
    norm = _strip_status(raw_status)
    return norm in _NON_SPAWNABLE_STATUSES or "escalated" in norm


def resolve_transcript_path(
    conversation_id: str | None,
    app_data_dir: Path | str | None = None,
) -> Path | None:
    """
    Resolve `<app_data_dir>/brain/<conv-id>/.system_generated/logs/transcript.jsonl`
    enforcing the Path Confinement Invariant on `<conv-id>` and rejecting traversal,
    separators, NUL bytes, and escaping symlinks by returning `None`.
    """
    if not isinstance(conversation_id, str):
        return None
    if "\x00" in conversation_id:
        return None
    clean_id = conversation_id.strip()
    if (
        not clean_id
        or "/" in clean_id
        or "\\" in clean_id
        or ".." in clean_id
        or clean_id in (".", "..")
        or not _CONV_ID_RE.fullmatch(clean_id)
    ):
        return None

    if app_data_dir is None:
        env_dir = os.environ.get("AGY_APP_DATA_DIR", "").strip()
        if env_dir:
            if "\x00" in env_dir:
                return None
            base_app = Path(env_dir).expanduser()
        else:
            base_app = Path.home() / ".gemini" / "antigravity"
    else:
        raw_str = str(app_data_dir)
        if not raw_str.strip() or "\x00" in raw_str:
            return None
        base_app = Path(app_data_dir).expanduser()

    try:
        app_resolved = base_app.resolve()
        brain_dir = base_app / "brain"
        brain_resolved = brain_dir.resolve()
        if not brain_resolved.is_relative_to(app_resolved):
            return None

        conv_dir = brain_dir / clean_id
        conv_resolved = conv_dir.resolve()
        if not conv_resolved.is_relative_to(brain_resolved) or conv_resolved == brain_resolved:
            return None

        transcript_raw = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
        transcript_resolved = transcript_raw.resolve()
        if not transcript_resolved.is_relative_to(conv_resolved):
            return None
    except (OSError, RuntimeError):
        return None

    return transcript_resolved


def _safe_file_mtime(path: Path) -> float | None:
    try:
        if path.is_file():
            return float(path.stat().st_mtime)
    except (PermissionError, OSError):
        return None
    return None


def _load_owned_execution_state(
    exec_state_path: Path,
    tid: str | None = None,
) -> tuple[dict[object, object] | None, bool]:
    """
    Load `execution-state.json` if valid and owned by `tid` (or omitting ticket fields).
    Returns `(payload, belongs_to_other_ticket)`.
    """
    try:
        if not exec_state_path.is_file():
            return None, False
        raw_obj: object = json.loads(exec_state_path.read_text(encoding="utf-8"))
    except (PermissionError, OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        return None, False

    if not isinstance(raw_obj, dict):
        return None, False

    if tid is not None:
        raw_ticket: object = raw_obj.get("ticket")
        if raw_ticket is None or (isinstance(raw_ticket, str) and not raw_ticket.strip()):
            raw_ticket = raw_obj.get("ticketId")
        if isinstance(raw_ticket, int) and not isinstance(raw_ticket, bool):
            raw_ticket = str(raw_ticket)
        if isinstance(raw_ticket, str) and raw_ticket.strip():
            if _normalize_ticket_id(raw_ticket) != tid:
                return None, True

    return raw_obj, False


def _read_execution_stage(
    exec_state_path: Path,
    tid: str | None = None,
) -> tuple[str, bool]:
    """Read active stage from execution-state.json, flagging mismatched ticket ownership."""
    raw_obj, belongs_to_other = _load_owned_execution_state(exec_state_path, tid=tid)
    if raw_obj is None:
        return "unknown", belongs_to_other
    raw_stage: object = raw_obj.get("activeStage")
    if not isinstance(raw_stage, str) or not raw_stage.strip():
        raw_stage = raw_obj.get("stage")
    if isinstance(raw_stage, str) and raw_stage.strip():
        return raw_stage.strip(), False
    return "unknown", False


def _inspect_transcript_quiescence(transcript_path: Path | None) -> bool | None:
    """
    Inspect the last non-empty JSON record of `transcript.jsonl`.
    Returns True on final MODEL/PLANNER_RESPONSE/DONE with no tool_calls,
    False on any other readable JSON object record, or None when absent/corrupt/unreadable.
    """
    if transcript_path is None:
        return None
    try:
        if not transcript_path.is_file():
            return None
        lines = transcript_path.read_text(encoding="utf-8").splitlines()
    except (PermissionError, OSError, UnicodeDecodeError):
        return None

    last_line = ""
    for line in reversed(lines):
        stripped = line.strip()
        if stripped:
            last_line = stripped
            break
    if not last_line:
        return None

    try:
        record: object = json.loads(last_line)
    except (ValueError, json.JSONDecodeError):
        return None

    if not isinstance(record, dict):
        return None

    source = record.get("source")
    rec_type = record.get("type")
    status = record.get("status")
    tool_calls: object = record.get("tool_calls")

    has_tool_calls = False
    if tool_calls is not None:
        if isinstance(tool_calls, (list, tuple, dict, set, str)):
            has_tool_calls = len(tool_calls) > 0
        else:
            has_tool_calls = bool(tool_calls)

    if (
        source == "MODEL"
        and rec_type == "PLANNER_RESPONSE"
        and status == "DONE"
        and not has_tool_calls
    ):
        return True
    return False


def _is_execution_state_mid_pipeline(exec_state_path: Path, tid: str) -> bool:
    """
    Return True when `execution-state.json` exists, is valid JSON, belongs to `tid`
    (matching "ticket" / "ticketId", or omitting ticket fields), and indicates the
    pipeline has not yet completed stage 5.
    """
    raw_obj, _ = _load_owned_execution_state(exec_state_path, tid=tid)
    if raw_obj is None:
        return False

    raw_stage5: object = raw_obj.get("5_commit_and_resolve")
    if raw_stage5 is None:
        stages_obj: object = raw_obj.get("stages")
        if isinstance(stages_obj, dict):
            raw_stage5 = stages_obj.get("5_commit_and_resolve")
    stage5_norm = raw_stage5.strip().upper() if isinstance(raw_stage5, str) else ""
    if stage5_norm == "COMPLETED":
        return False

    raw_active: object = raw_obj.get("activeStage")
    active_stage = raw_active.strip() if isinstance(raw_active, str) else ""

    return active_stage in _MID_PIPELINE_STAGES or stage5_norm == "IN_PROGRESS"


def is_worker_quiescent(
    feature_dir: Path | str,
    ticket_id: str,
    conversation_id: str | None = None,
    *,
    app_data_dir: Path | str | None = None,
) -> bool:
    """
    Return True when a spawned worker tab has genuinely stopped its active turn,
    or degrade cleanly to True when neither transcript.jsonl nor an owned mid-stage
    execution-state.json exists.
    """
    base_dir = _resolve_feature_base(feature_dir)
    tid = _normalize_ticket_id(ticket_id)
    transcript_path = resolve_transcript_path(conversation_id, app_data_dir=app_data_dir)
    transcript_state = _inspect_transcript_quiescence(transcript_path)
    if transcript_state is not None:
        return transcript_state

    return not _is_execution_state_mid_pipeline(base_dir / "execution-state.json", tid)


def _find_ticket_mtime(base_dir: Path, tid: str) -> float | None:
    issues_dir = base_dir / "issues"
    try:
        if not issues_dir.is_dir():
            return None
        best: float | None = None
        candidates = [issues_dir / f"{tid}.md", *sorted(issues_dir.glob(f"{tid}-*.md"))]
        if tid.isdigit():
            unpadded = str(int(tid))
            if unpadded != tid:
                candidates.extend(
                    [issues_dir / f"{unpadded}.md", *sorted(issues_dir.glob(f"{unpadded}-*.md"))]
                )
        for cand in candidates:
            mtime = _safe_file_mtime(cand)
            if mtime is not None and (best is None or mtime > best):
                best = mtime
        return best
    except (PermissionError, OSError):
        return None


def _find_stage1_mtime(base_dir: Path, tid: str) -> float | None:
    candidates: list[Path] = [base_dir / f"stage1-{tid}.md"]
    if tid.isdigit():
        num = int(tid)
        candidates.append(base_dir / f"stage1-{num}.md")
        candidates.append(base_dir / f"stage1-{num:02d}.md")
    best: float | None = None
    for cand in candidates:
        mtime = _safe_file_mtime(cand)
        if mtime is not None and (best is None or mtime > best):
            best = mtime
    return best


def _infer_workspace_root(base_dir: Path, workspace_root: Path | str | None) -> Path:
    if workspace_root is not None:
        return Path(workspace_root)
    if base_dir.parent.name == ".scratch":
        return base_dir.parent.parent
    return base_dir


def _lock_free_git_env() -> dict[str, str]:
    return {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def _is_git_executable_name(name: str) -> bool:
    lower = name.strip().lower()
    return lower == "git" or lower.startswith("git-")


def _count_local_git_pids(proc_dir: Path | None = None) -> int | None:
    proc_root = Path("/proc") if proc_dir is None else proc_dir
    try:
        if not proc_root.is_dir():
            return None
        entries = list(proc_root.iterdir())
    except (FileNotFoundError, PermissionError, OSError):
        return None

    count = 0
    for entry in entries:
        if not (entry.name.isascii() and entry.name.isdigit()):
            continue
        exe_name = ""
        try:
            comm_text = (
                (entry / "comm")
                .read_text(encoding="utf-8", errors="ignore")
                .replace("\x00", "")
                .strip()
            )
            if comm_text:
                exe_name = comm_text
        except (FileNotFoundError, PermissionError, OSError):
            exe_name = ""

        if not exe_name:
            try:
                raw_cmd = (entry / "cmdline").read_bytes()
                parts = raw_cmd.split(b"\x00")
                if parts and parts[0]:
                    argv0 = parts[0].decode("utf-8", errors="ignore").strip()
                    if argv0:
                        exe_name = Path(argv0).name
            except (FileNotFoundError, PermissionError, OSError):
                continue

        if exe_name and _is_git_executable_name(exe_name):
            count += 1
    return count


def collect_git_lock_forensics(
    ws_root: Path,
    *,
    now: float | None = None,
    proc_dir: Path | None = None,
) -> str:
    """
    Collect non-destructive contention telemetry for `.git/index.lock` (size, age,
    and active local git PID count) without ever deleting or modifying the lockfile.
    """
    ref_now = time.time() if now is None else float(now)
    lock_size: int | None = None
    lock_age: int | None = None
    try:
        git_root = _find_git_root(ws_root)
        lock_file = _find_git_lock(git_root)
        if lock_file is not None:
            st = lock_file.stat()
            lock_size = int(st.st_size)
            lock_age = int(max(0.0, ref_now - float(st.st_mtime)))
    except (FileNotFoundError, PermissionError, OSError, RuntimeError):
        lock_size = None
        lock_age = None

    local_git_pids = _count_local_git_pids(proc_dir=proc_dir)

    size_str = f"{lock_size}B" if lock_size is not None else "unavailable"
    age_str = f"{lock_age}s" if lock_age is not None else "unavailable"
    pids_str = str(local_git_pids) if local_git_pids is not None else "unavailable"
    summary = f"lock_forensics(size={size_str}, age={age_str}, local_git_pids={pids_str})"
    if lock_size == 0 and local_git_pids == 0:
        summary += (
            " Advisory: 0-byte .git/index.lock with 0 local git PIDs — "
            "confirm no host/Windows/IDE Git process is active before removing .git/index.lock."
        )
    return summary


def _collect_git_activity_mtimes(
    ws_root: Path,
    *,
    now: float,
    excluded_dir: Path | None = None,
) -> float | None:
    latest: float | None = None
    try:
        git_entry = ws_root / ".git"
        has_git = git_entry.exists()
    except (PermissionError, OSError):
        return None

    if has_git:
        git_env = _lock_free_git_env()
        try:
            res_log = subprocess.run(
                ["git", "--no-optional-locks", "log", "-1", "--format=%ct"],
                cwd=str(ws_root),
                env=git_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="surrogateescape",
                timeout=DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS,
                check=False,
            )
            if res_log.returncode == 0 and res_log.stdout.strip().isdigit():
                commit_ts = float(res_log.stdout.strip())
                if commit_ts <= now + 1.0:
                    clipped = min(commit_ts, now)
                    if latest is None or clipped > latest:
                        latest = clipped
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            pass

        try:
            ws_resolved: Path | None = ws_root.resolve()
        except (OSError, RuntimeError):
            ws_resolved = None

        try:
            res_status = subprocess.run(
                ["git", "--no-optional-locks", "status", "--porcelain", "-z", "-uall"],
                cwd=str(ws_root),
                env=git_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="surrogateescape",
                timeout=DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS,
                check=False,
            )
            if res_status.returncode == 0:
                for xy, rel_path, _orig_path in _parse_porcelain_z(res_status.stdout):
                    if xy == "D " or (len(xy) == 2 and xy[1] == "D"):
                        continue
                    if (
                        not rel_path
                        or rel_path == ".scratch"
                        or rel_path.startswith(".scratch/")
                    ):
                        continue
                    try:
                        target = resolve_confined_path(
                            ws_root,
                            rel_path,
                            must_exist=False,
                            allow_equal=False,
                        )
                    except (PathConfinementError, StateError, OSError):
                        continue
                    if ws_resolved is not None:
                        try:
                            if target.relative_to(ws_resolved).parts[:1] == (".scratch",):
                                continue
                        except ValueError:
                            continue
                    mtime = _safe_file_mtime(target)
                    if mtime is not None and mtime <= now + 1.0:
                        clipped = min(mtime, now)
                        if latest is None or clipped > latest:
                            latest = clipped
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            pass
        return latest

    excluded_resolved: Path | None = None
    if excluded_dir is not None:
        try:
            excluded_resolved = excluded_dir.resolve()
        except (OSError, RuntimeError):
            excluded_resolved = None

    try:
        for dirpath, dirnames, filenames in os.walk(ws_root):
            cur_dir = Path(dirpath)
            pruned: list[str] = []
            for dname in dirnames:
                if dname in (".scratch", ".git"):
                    continue
                cand_dir = cur_dir / dname
                if excluded_resolved is not None:
                    try:
                        if cand_dir.resolve() == excluded_resolved:
                            continue
                    except (OSError, RuntimeError):
                        pass
                pruned.append(dname)
            dirnames[:] = pruned
            for fname in filenames:
                mtime = _safe_file_mtime(cur_dir / fname)
                if mtime is not None and mtime <= now + 1.0:
                    clipped = min(mtime, now)
                    if latest is None or clipped > latest:
                        latest = clipped
    except (PermissionError, OSError):
        pass
    return latest


def _safe_regular_file_mtime(path: Path) -> float | None:
    try:
        st = path.stat()
    except (PermissionError, OSError):
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    return float(st.st_mtime)


def _extract_subagent_ids_from_transcript(
    transcript_path: Path,
    *,
    max_bytes: int = DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES,
) -> list[str]:
    if max_bytes <= 0:
        return []
    # Guard against blocking open() on FIFOs/devices or non-regular files.
    if _safe_regular_file_mtime(transcript_path) is None:
        return []
    try:
        with transcript_path.open("rb") as fh:
            raw = fh.read(max_bytes)
            file_size: int | None = None
            if len(raw) == max_bytes:
                try:
                    file_size = int(os.fstat(fh.fileno()).st_size)
                except (OSError, ValueError, AttributeError):
                    file_size = None
    except (PermissionError, OSError):
        return []

    if not raw:
        return []

    exceeded_cap = (
        len(raw) == max_bytes and (file_size is None or file_size > max_bytes)
    )
    if exceeded_cap and not raw.endswith(b"\n"):
        # Discard trailing partial line when the bounded head read cuts mid-line.
        last_nl = raw.rfind(b"\n")
        raw = raw[:last_nl] if last_nl != -1 else b""
    if not raw:
        return []

    text = raw.decode("utf-8", errors="replace")
    decoder = json.JSONDecoder()
    child_ids: list[str] = []
    # Split strictly on '\n' so legal unescaped JSON U+2028/U+2029 chars never split a record.
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        if _SUBAGENT_SPAWN_MARKER not in stripped and "\\u" not in stripped:
            continue
        try:
            record: object = json.loads(stripped)
        except (ValueError, json.JSONDecodeError):
            continue
        if not isinstance(record, dict) or record.get("type") != "GENERIC":
            continue
        content: object = record.get("content")
        if not isinstance(content, str):
            continue
        search_pos = 0
        while True:
            marker_idx = content.find(_SUBAGENT_SPAWN_MARKER, search_pos)
            if marker_idx == -1:
                break
            after_marker = marker_idx + len(_SUBAGENT_SPAWN_MARKER)
            brace_idx = content.find("{", after_marker)
            if brace_idx == -1:
                break
            try:
                payload, end_idx = decoder.raw_decode(content, brace_idx)
            except (ValueError, json.JSONDecodeError):
                search_pos = after_marker
                continue
            if isinstance(payload, dict):
                raw_cid: object = payload.get("conversationId")
                if isinstance(raw_cid, str) and raw_cid.strip():
                    child_ids.append(raw_cid)
            search_pos = end_idx
    return child_ids


def _collect_subagent_activity_mtime(
    parent_conversation_id: str | None,
    parent_transcript_path: Path | None,
    *,
    now: float,
    app_data_dir: Path | str | None,
    max_depth: int = DEFAULT_SUBAGENT_MAX_DEPTH,
    max_bytes: int = DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES,
) -> float | None:
    if parent_transcript_path is None or max_depth <= 0:
        return None

    visited_ids: set[str] = set()
    if isinstance(parent_conversation_id, str) and parent_conversation_id.strip():
        visited_ids.add(parent_conversation_id.strip())
    visited_paths: set[Path] = {parent_transcript_path}

    queue: deque[tuple[Path, int]] = deque([(parent_transcript_path, 0)])
    latest: float | None = None

    while queue:
        cur_path, depth = queue.popleft()
        if depth >= max_depth:
            continue
        next_depth = depth + 1
        for child_cid in _extract_subagent_ids_from_transcript(cur_path, max_bytes=max_bytes):
            norm_cid = child_cid.strip()
            if not norm_cid or norm_cid in visited_ids:
                continue
            child_path = resolve_transcript_path(child_cid, app_data_dir=app_data_dir)
            if child_path is None or child_path in visited_paths:
                continue
            visited_ids.add(norm_cid)
            visited_paths.add(child_path)

            mtime = _safe_regular_file_mtime(child_path)
            if mtime is None:
                continue
            if mtime <= now + 1.0:
                clipped = min(mtime, now)
                if latest is None or clipped > latest:
                    latest = clipped

            if next_depth < max_depth:
                queue.append((child_path, next_depth))

    return latest


def _resolve_ticket_seam_rel(base_dir: Path, tid: str, ws_root: Path) -> str:
    seam_rel = ""
    state: FeatureState | None = None
    try:
        state = load_state(base_dir)
    except (StateError, FileNotFoundError, OSError):
        state = None

    if state is not None and tid in state.tickets:
        seam_rel = _get_ticket_seam_file(base_dir, state, tid, ws_root)

    if not seam_rel:
        ticket_path = _resolve_ticket_file(base_dir, tid)
        if ticket_path is not None:
            try:
                non_fenced = strip_fenced_code_blocks(
                    ticket_path.read_text(encoding="utf-8")
                )
                m = SEAM_LINE_RE.search(non_fenced)
                if m:
                    seam_rel = _extract_seam_file_path(m.group(1).strip(), ws_root)
            except (PermissionError, OSError, UnicodeDecodeError):
                seam_rel = ""

    return seam_rel


def _collect_seam_activity_mtime(
    base_dir: Path,
    tid: str,
    ws_root: Path,
    *,
    now: float,
    sibling_limit: int = DEFAULT_SEAM_SIBLING_SCAN_LIMIT,
) -> float | None:
    seam_rel = _resolve_ticket_seam_rel(base_dir, tid, ws_root)
    if not seam_rel:
        return None

    try:
        ws_resolved = ws_root.resolve()
        seam_path = resolve_confined_path(
            ws_root,
            seam_rel,
            must_exist=False,
            allow_equal=False,
        )
        rel_seam_parts = seam_path.relative_to(ws_resolved).parts
    except (PathConfinementError, StateError, OSError, RuntimeError, ValueError):
        return None

    if any(part in (".git", ".scratch") for part in rel_seam_parts):
        return None

    latest: float | None = None

    def _record(mtime: float | None) -> None:
        nonlocal latest
        if mtime is None or mtime > now + 1.0:
            return
        clipped = min(mtime, now)
        if latest is None or clipped > latest:
            latest = clipped

    # Always stat the seam target independently so sibling caps never hide edits to it.
    _record(_safe_regular_file_mtime(seam_path))

    if sibling_limit <= 0:
        return latest

    try:
        parent_raw = seam_path.parent
        if not parent_raw.is_dir():
            return latest
        parent_resolved = parent_raw.resolve()
        if not parent_resolved.is_relative_to(ws_resolved):
            return latest
        rel_parent_parts = parent_resolved.relative_to(ws_resolved).parts
    except (PermissionError, OSError, RuntimeError, ValueError):
        return latest

    if any(part in (".git", ".scratch") for part in rel_parent_parts):
        return latest

    try:
        with os.scandir(parent_resolved) as it:
            entries = sorted(it, key=lambda entry: entry.name)
    except (PermissionError, OSError):
        return latest

    scanned_siblings = 0
    for entry in entries:
        if scanned_siblings >= sibling_limit:
            break
        if entry.name.startswith("."):
            continue
        try:
            is_sym = entry.is_symlink()
        except (PermissionError, OSError):
            continue

        if is_sym:
            try:
                resolved_entry = Path(entry.path).resolve()
                if not resolved_entry.is_relative_to(ws_resolved):
                    continue
                if any(
                    part in (".git", ".scratch")
                    for part in resolved_entry.relative_to(ws_resolved).parts
                ):
                    continue
            except (PermissionError, OSError, RuntimeError, ValueError):
                continue
            if resolved_entry == seam_path:
                continue
            mtime = _safe_regular_file_mtime(resolved_entry)
            if mtime is None:
                continue
            scanned_siblings += 1
            _record(mtime)
            continue

        try:
            if entry.is_dir(follow_symlinks=False):
                continue
        except (PermissionError, OSError):
            continue

        entry_path = parent_resolved / entry.name
        if entry_path == seam_path:
            continue
        try:
            st = entry.stat(follow_symlinks=False)
        except (PermissionError, OSError):
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        scanned_siblings += 1
        _record(float(st.st_mtime))

    return latest


def probe_worker_activity(
    feature_dir: Path | str,
    ticket_id: str,
    conversation_id: str | None = None,
    *,
    started_at: float,
    now: float,
    app_data_dir: Path | str | None = None,
    workspace_root: Path | str | None = None,
    include_git: bool = True,
) -> ActivityProbeResult:
    """
    Compute `last_activity_ts` as the freshest valid mtime across `transcript.jsonl`,
    confined child `subagent_transcript` files (BFS up to depth 2), `execution-state.json`
    (also extracting active stage), `state.json`, `stage1-<NN>.md`, active ticket file,
    confined `seam` target & direct siblings, and Git HEAD/working tree activity (when
    `include_git=True`). Degrades silently on PermissionError, OSError, and JSONDecodeError.
    """
    base_dir = _resolve_feature_base(feature_dir)
    tid = _normalize_ticket_id(ticket_id)
    now_f = float(now)
    started_f = float(started_at)

    transcript_path = resolve_transcript_path(conversation_id, app_data_dir=app_data_dir)
    exec_state_path = base_dir / "execution-state.json"
    stage, belongs_to_other_ticket = _read_execution_stage(exec_state_path, tid=tid)

    ws_root = _infer_workspace_root(base_dir, workspace_root)
    excluded_app_dir: Path | None = None
    if app_data_dir is not None:
        excluded_app_dir = Path(app_data_dir).expanduser()

    subagent_mtime = _collect_subagent_activity_mtime(
        conversation_id,
        transcript_path,
        now=now_f,
        app_data_dir=app_data_dir,
    )
    seam_mtime = _collect_seam_activity_mtime(
        base_dir,
        tid,
        ws_root,
        now=now_f,
    )
    git_mtime = (
        _collect_git_activity_mtimes(
            ws_root,
            now=now_f,
            excluded_dir=excluded_app_dir,
        )
        if include_git
        else None
    )

    raw_candidates: list[tuple[str, float | None]] = [
        ("state.json", _safe_file_mtime(base_dir / "state.json")),
        (
            "execution-state.json",
            None if belongs_to_other_ticket else _safe_file_mtime(exec_state_path),
        ),
        ("ticket", _find_ticket_mtime(base_dir, tid)),
        ("stage1", _find_stage1_mtime(base_dir, tid)),
        ("seam", seam_mtime),
        ("git", git_mtime),
        ("transcript.jsonl", _safe_file_mtime(transcript_path) if transcript_path is not None else None),
        ("subagent_transcript", subagent_mtime),
    ]

    best_ts: float | None = None
    best_source = "started_at"
    for source_name, mtime in raw_candidates:
        if mtime is None or mtime > now_f + 1.0:
            continue
        clipped = min(mtime, now_f)
        if best_ts is None or clipped > best_ts:
            best_ts = clipped
            best_source = source_name
        elif clipped == best_ts and _SOURCE_PRIORITY[source_name] > _SOURCE_PRIORITY[best_source]:
            best_source = source_name

    if best_ts is None:
        best_ts = min(started_f, now_f)
        best_source = "started_at"

    inactivity_seconds = max(0.0, now_f - best_ts)
    elapsed_seconds = max(0.0, now_f - started_f)

    return ActivityProbeResult(
        ticket_id=tid,
        stage=stage,
        last_activity_ts=best_ts,
        inactivity_seconds=inactivity_seconds,
        elapsed_seconds=elapsed_seconds,
        source=best_source,
        transcript_path=transcript_path,
    )


def format_progress_heartbeat(probe: ActivityProbeResult) -> str:
    """Format `[PROGRESS] Ticket <NN> | stage=<stage> | last_tool=<N>s ago | elapsed=<M>m`."""
    stage = probe.stage.strip() if probe.stage.strip() else "unknown"
    last_tool_s = int(max(0.0, probe.inactivity_seconds))
    elapsed_m = int(max(0.0, probe.elapsed_seconds) // 60)
    return (
        f"[PROGRESS] Ticket {probe.ticket_id} | stage={stage} | "
        f"last_tool={last_tool_s}s ago | elapsed={elapsed_m}m"
    )


def _extract_seam_file_path(raw_seam: str, ws_root: Path) -> str:
    val = raw_seam.strip()
    if not val or val.lower() in ("none", "null", "n/a", "na", "-", "[]"):
        return ""
    m_link = _MARKDOWN_LINK_RE.match(val)
    if m_link:
        val = m_link.group(1).strip()
    val = val.strip("`'\" \t\r\n")
    if val.startswith("file://"):
        val = val[len("file://") :]
    if "#" in val:
        val = val.split("#", 1)[0].strip()
    if ":" in val:
        parts = val.split(":")
        if len(parts) == 2 and len(parts[0]) > 1:
            val = parts[0].strip()
    val = val.strip("`'\" \t\r\n").replace("\\", "/")
    if not val:
        return ""
    try:
        r_path = ws_root.resolve()
        p_obj = Path(val)
        if p_obj.is_absolute() and p_obj.is_relative_to(r_path):
            val = str(p_obj.relative_to(r_path)).replace("\\", "/")
    except (OSError, RuntimeError, ValueError):
        pass
    norm = os.path.normpath(val).replace("\\", "/")
    return "" if norm == "." else norm


def _get_ticket_seam_file(
    base_dir: Path,
    state: FeatureState,
    tid: str,
    ws_root: Path,
) -> str:
    ticket = state.tickets.get(tid)
    raw_seam = ticket.seam.strip() if ticket is not None else ""
    if not raw_seam and ticket is not None and ticket.file:
        ticket_path = base_dir / "issues" / ticket.file
        try:
            if ticket_path.is_file():
                non_fenced = strip_fenced_code_blocks(ticket_path.read_text(encoding="utf-8"))
                m = SEAM_LINE_RE.search(non_fenced)
                if m:
                    raw_seam = m.group(1).strip()
        except (PermissionError, OSError, UnicodeDecodeError):
            pass
    return _extract_seam_file_path(raw_seam, ws_root)


def _write_spawn_claim_token(base_dir: Path, tid: str) -> None:
    """Write single-use .spawn_claim_<tid> authorization token for spawned worker tabs."""
    token_path = base_dir / f".spawn_claim_{tid}"
    try:
        token_path.write_text(
            json.dumps(
                {
                    "ticketId": tid,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
            + "\n",
            encoding="utf-8",
        )
    except OSError:
        pass


def _unlink_spawn_claim_token(base_dir: Path, tid: str) -> None:
    """Remove .spawn_claim_<tid> authorization token during claim rollback."""
    token_path = base_dir / f".spawn_claim_{tid}"
    try:
        token_path.unlink(missing_ok=True)
    except OSError:
        pass


def _rollback_claims(base_dir: Path, ticket_ids: list[str]) -> None:
    for tid in ticket_ids:
        _unlink_spawn_claim_token(base_dir, tid)
        try:
            unclaim_ticket(base_dir, tid, target_status="ready-for-agent")
        except (StateError, OSError):
            pass
    try:
        if (base_dir / "issues").is_dir():
            write_task_graph(base_dir)
    except (StateError, OSError):
        pass


def _emit(out: TextIO, message: str) -> None:
    out.write(message.rstrip("\n") + "\n")
    out.flush()


def _build_dag_payload(state: FeatureState) -> list[dict[str, object]]:
    return [
        {
            "id": tid,
            "status": t.status,
            "blockers": list(t.blockers),
        }
        for tid, t in sorted(state.tickets.items(), key=lambda kv: _ticket_sort_key(kv[0]))
    ]


def _select_wave_candidates(
    base_dir: Path,
    state: FeatureState,
    ws_root: Path,
    in_progress_tids: list[str],
    frontier_candidates: list[str],
    available_slots: int,
    out: TextIO,
) -> list[str]:
    if available_slots <= 0 or not frontier_candidates:
        return []

    occupied_seams: set[str] = set()
    for active_tid in in_progress_tids:
        active_seam = _get_ticket_seam_file(base_dir, state, active_tid, ws_root)
        if active_seam:
            occupied_seams.add(active_seam)

    selected: list[str] = []
    for cand_tid in frontier_candidates:
        if len(selected) >= available_slots:
            break
        cand_seam = _get_ticket_seam_file(base_dir, state, cand_tid, ws_root)
        if cand_seam and cand_seam in occupied_seams:
            _emit(
                out,
                f"🛑 [ERR-SEAM-COLLISION] Deferring ticket {cand_tid}: "
                f"physical seam '{cand_seam}' is currently occupied.",
            )
            continue
        selected.append(cand_tid)
        if cand_seam:
            occupied_seams.add(cand_seam)
    return selected


def _persist_spawned_conversations(
    base_dir: Path,
    conv_map: Mapping[str, str],
) -> None:
    """Reload fresh state.json, persist spawned conversationIds, and sync task-graph.md."""
    if not conv_map:
        return
    fresh_state = load_state(base_dir)
    updated = False
    for tid, cid in conv_map.items():
        clean_cid = str(cid).strip()
        ticket = fresh_state.tickets.get(tid)
        if ticket is not None and clean_cid:
            ticket.conversationId = clean_cid
            updated = True
    if not updated:
        return
    fresh_state.updatedAt = (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
    save_state(base_dir, fresh_state)
    if (base_dir / "issues").is_dir():
        try:
            write_task_graph(base_dir, state=fresh_state)
        except ScaffoldEmptyError:
            pass


def _execute_wave_spawn(
    base_dir: Path,
    to_spawn: list[str],
    spawn_wave_fn: Callable[[list[str]], Mapping[str, str]] | None,
    spawned_convs: dict[str, str],
) -> tuple[list[str], str | None]:
    if spawn_wave_fn is None:
        return [], (
            f"🛑 [ERR-SPAWN-FAILED] Cannot spawn frontier ticket(s) "
            f"{', '.join(to_spawn)}: no spawn_wave_fn configured."
        )

    newly_claimed: list[str] = []
    try:
        for tid in to_spawn:
            claim_ticket(base_dir, tid, claimed_by="spawner")
            _write_spawn_claim_token(base_dir, tid)
            newly_claimed.append(tid)
        if (base_dir / "issues").is_dir():
            write_task_graph(base_dir)
    except (StateError, OSError) as exc:
        _rollback_claims(base_dir, newly_claimed)
        return [], f"🛑 [ERR-SPAWN-FAILED] Failed to claim wave {to_spawn}: {exc}"

    try:
        wave_result = spawn_wave_fn(list(to_spawn))
    except Exception as exc:
        _rollback_claims(base_dir, newly_claimed)
        return [], f"🛑 [ERR-SPAWN-FAILED] Wave spawn failed for {to_spawn}: {exc}"

    norm_wave_map: dict[str, str] = {
        _normalize_ticket_id(k): str(v).strip()
        for k, v in wave_result.items()
    }
    succeeded_tids: list[str] = []
    failed_tids: list[str] = []
    for tid in to_spawn:
        cid = norm_wave_map.get(tid, "")
        if cid:
            succeeded_tids.append(tid)
            spawned_convs[tid] = cid
        else:
            failed_tids.append(tid)

    if failed_tids:
        _rollback_claims(base_dir, failed_tids)
        if not succeeded_tids:
            return [], (
                f"🛑 [ERR-SPAWN-FAILED] Spawn callback returned no conversation ID "
                f"for {failed_tids}."
            )

    try:
        _persist_spawned_conversations(
            base_dir,
            {tid: spawned_convs[tid] for tid in succeeded_tids},
        )
    except (StateError, OSError) as exc:
        return [], f"🛑 [ERR-SPAWN-FAILED] Failed to persist conversationId for {succeeded_tids}: {exc}"

    return succeeded_tids, None


def _monitor_active_tickets(
    base_dir: Path,
    ws_root: Path,
    in_progress_tids: list[str],
    spawned_convs: dict[str, str],
    active_started_at: dict[str, float],
    last_heartbeat_at: dict[str, float],
    last_git_probe_at: dict[str, float],
    *,
    now_mon: float,
    stall_timeout: float,
    heartbeat_interval: float,
    app_data_dir: Path | str | None,
    out: TextIO,
    allow_git_probe: bool = True,
) -> str | None:
    slug = base_dir.name
    for tid in in_progress_tids:
        probe = probe_worker_activity(
            base_dir,
            tid,
            spawned_convs.get(tid),
            started_at=active_started_at[tid],
            now=now_mon,
            app_data_dir=app_data_dir,
            workspace_root=ws_root,
            include_git=False,
        )
        if (
            allow_git_probe
            and probe.inactivity_seconds >= DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS
            and (
                tid not in last_git_probe_at
                or (now_mon - last_git_probe_at[tid]) >= DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS
            )
        ):
            last_git_probe_at[tid] = now_mon
            probe = probe_worker_activity(
                base_dir,
                tid,
                spawned_convs.get(tid),
                started_at=active_started_at[tid],
                now=now_mon,
                app_data_dir=app_data_dir,
                workspace_root=ws_root,
                include_git=True,
            )
        if probe.inactivity_seconds >= stall_timeout:
            return (
                f"[STALL_DETECTED] Worker for ticket {tid} stalled: "
                f"no activity for {int(probe.inactivity_seconds)}s "
                f"(threshold: {int(stall_timeout)}s). "
                f"Recovery: agy-matt claim {tid} --unclaim --feature {slug}"
            )
        if (now_mon - last_heartbeat_at[tid]) >= heartbeat_interval:
            _emit(out, format_progress_heartbeat(probe))
            last_heartbeat_at[tid] = now_mon
    return None


def run_multi_wave_loop(
    feature_dir: Path | str,
    spawn_wave_fn: Callable[[list[str]], Mapping[str, str]] | None = None,
    reconcile_fn: Callable[[Path], ReconciliationSummary] | None = None,
    clock_fn: Callable[[], float] | None = None,
    sleep_fn: Callable[[float], None] | None = None,
    stream: TextIO | None = None,
    app_data_dir: Path | str | None = None,
    stall_timeout: float = DEFAULT_STALL_TIMEOUT_SECONDS,
    heartbeat_interval: float = DEFAULT_HEARTBEAT_INTERVAL_SECONDS,
    poll_interval: float = DEFAULT_POLL_INTERVAL_SECONDS,
    single_wave: bool = False,
    allow_shared_tree: bool = False,
    max_concurrency: int = 1,
    max_wall_timeout: float | None = None,
    initial_spawned_conversations: Mapping[str, str] | None = None,
    workspace_root: Path | str | None = None,
    base_branch: str | None = None,
    git_lock_grace_seconds: float = DEFAULT_GIT_LOCK_GRACE_SECONDS,
    watch_attached: bool = False,
) -> WaveLoopOutcome:
    """
    Execute the in-process multi-wave auto-chaining and inactivity observability loop:
      reconcile -> render -> validate DAG -> check 100% completion -> spawn wave
      (honoring concurrency cap & seam collision deferral) -> monitor with
      probe_worker_activity() & [PROGRESS] heartbeats -> repeat.
    """
    out: TextIO = stream if stream is not None else sys.stdout
    clock: Callable[[], float] = clock_fn if clock_fn is not None else time.time
    sleeper: Callable[[float], None] = sleep_fn if sleep_fn is not None else time.sleep

    spawned_convs: dict[str, str] = {}
    if initial_spawned_conversations:
        for raw_tid, cid in initial_spawned_conversations.items():
            spawned_convs[_normalize_ticket_id(raw_tid)] = str(cid)

    if stall_timeout <= 0:
        msg = (
            f"🛑 [ERR-CONFIG-FAILED] Invalid stall_timeout value ({stall_timeout}): "
            "must be greater than 0 seconds."
        )
        _emit(out, msg)
        return WaveLoopOutcome(
            status="ERROR",
            exit_code=1,
            waves_completed=0,
            resolved_tickets=[],
            spawned_conversations=spawned_convs,
            diagnostic=msg,
        )

    if max_wall_timeout is not None and max_wall_timeout <= 0:
        msg = (
            f"🛑 [ERR-CONFIG-FAILED] Invalid max_wall_timeout value ({max_wall_timeout}): "
            "must be greater than 0 seconds when provided."
        )
        _emit(out, msg)
        return WaveLoopOutcome(
            status="ERROR",
            exit_code=1,
            waves_completed=0,
            resolved_tickets=[],
            spawned_conversations=spawned_convs,
            diagnostic=msg,
        )

    if (
        isinstance(git_lock_grace_seconds, bool)
        or not math.isfinite(git_lock_grace_seconds)
        or git_lock_grace_seconds <= 0
    ):
        msg = (
            f"🛑 [ERR-CONFIG-FAILED] Invalid git_lock_grace_seconds value "
            f"({git_lock_grace_seconds}): must be greater than 0 seconds."
        )
        _emit(out, msg)
        return WaveLoopOutcome(
            status="ERROR",
            exit_code=1,
            waves_completed=0,
            resolved_tickets=[],
            spawned_conversations=spawned_convs,
            diagnostic=msg,
        )

    if poll_interval < 0 or heartbeat_interval < 0 or max_concurrency < 1:
        msg = (
            f"🛑 [ERR-CONFIG-FAILED] Invalid loop configuration "
            f"(poll_interval={poll_interval}, heartbeat_interval={heartbeat_interval}, "
            f"max_concurrency={max_concurrency})."
        )
        _emit(out, msg)
        return WaveLoopOutcome(
            status="ERROR",
            exit_code=1,
            waves_completed=0,
            resolved_tickets=[],
            spawned_conversations=spawned_convs,
            diagnostic=msg,
        )

    base_dir = _resolve_feature_base(feature_dir)
    if not base_dir.is_dir():
        msg = f"🛑 [ERR-CONFIG-FAILED] Feature directory does not exist: '{base_dir}'."
        _emit(out, msg)
        return WaveLoopOutcome(
            status="ERROR",
            exit_code=1,
            waves_completed=0,
            resolved_tickets=[],
            spawned_conversations=spawned_convs,
            diagnostic=msg,
        )

    ws_root = _infer_workspace_root(base_dir, workspace_root)
    effective_concurrency = max_concurrency if allow_shared_tree else 1

    def _default_reconcile(fdir: Path) -> ReconciliationSummary:
        return reconcile_feature(
            fdir,
            repo_dir=ws_root,
            base_branch=base_branch,
            render=True,
        )

    reconciler = reconcile_fn if reconcile_fn is not None else _default_reconcile

    loop_started_at = float(clock())
    waves_dispatched = 1 if (spawned_convs or (watch_attached and single_wave)) else 0
    waves_completed = 0
    active_started_at: dict[str, float] = {}
    last_heartbeat_at: dict[str, float] = {}
    last_git_probe_at: dict[str, float] = {}
    pending_quiescence: set[str] = set(spawned_convs.keys())
    tracked_active: set[str] = set(spawned_convs.keys())
    emitted_resolved: set[str] = set()
    if spawned_convs:
        for tid in spawned_convs:
            active_started_at[tid] = loop_started_at
            last_heartbeat_at[tid] = loop_started_at

    git_lock_started_at: float | None = None
    last_lock_advisory_at: float | None = None

    while True:
        try:
            summary = reconciler(base_dir)
        except DagCycleError as exc:
            msg = f"🛑 [ERR-DAG-CYCLE] [ERR-WAVE-DEADLOCK] {exc}"
            _emit(out, msg)
            return WaveLoopOutcome(
                status="DEADLOCK",
                exit_code=1,
                waves_completed=waves_completed,
                resolved_tickets=[],
                spawned_conversations=dict(spawned_convs),
                diagnostic=msg,
            )
        except GitLockError as exc:
            lock_now = float(clock())
            if git_lock_started_at is None:
                git_lock_started_at = lock_now
            lock_elapsed = max(0.0, lock_now - git_lock_started_at)
            if lock_elapsed >= git_lock_grace_seconds:
                forensics = collect_git_lock_forensics(ws_root, now=lock_now)
                msg = (
                    "🛑 [ERR-RECONCILE-FAILED] Persistent Git lock contention exceeded "
                    f"grace window ({int(git_lock_grace_seconds)}s): {exc} | {forensics}"
                )
                _emit(out, msg)
                return WaveLoopOutcome(
                    status="ERROR",
                    exit_code=1,
                    waves_completed=waves_completed,
                    resolved_tickets=[],
                    spawned_conversations=dict(spawned_convs),
                    diagnostic=msg,
                )
            if (
                last_lock_advisory_at is None
                or (lock_now - last_lock_advisory_at) >= heartbeat_interval
            ):
                _emit(
                    out,
                    "[GIT_LOCK_WAIT] Deferring reconciliation due to transient "
                    f".git/index.lock (waited={int(lock_elapsed)}s/{int(git_lock_grace_seconds)}s)",
                )
                last_lock_advisory_at = lock_now
            try:
                fallback_state = load_state(base_dir)
            except (StateError, FileNotFoundError, OSError) as load_exc:
                msg = f"🛑 [ERR-RECONCILE-FAILED] {load_exc}"
                _emit(out, msg)
                return WaveLoopOutcome(
                    status="ERROR",
                    exit_code=1,
                    waves_completed=waves_completed,
                    resolved_tickets=[],
                    spawned_conversations=dict(spawned_convs),
                    diagnostic=msg,
                )
            fallback_all_ids = sorted(fallback_state.tickets.keys(), key=_ticket_sort_key)
            fallback_resolved_ids = sorted(
                (
                    tid
                    for tid in fallback_all_ids
                    if _is_resolved(fallback_state.tickets[tid].status)
                ),
                key=_ticket_sort_key,
            )
            fallback_in_progress_set = {
                tid
                for tid in fallback_all_ids
                if _is_in_progress(fallback_state.tickets[tid].status)
            }
            tracked_active.update(fallback_in_progress_set)
            fallback_active_wait_tids = sorted(
                fallback_in_progress_set | pending_quiescence,
                key=_ticket_sort_key,
            )
            for tid in fallback_active_wait_tids:
                active_started_at.setdefault(tid, lock_now)
                last_heartbeat_at.setdefault(tid, lock_now)
            if max_wall_timeout is not None and (lock_now - loop_started_at) >= max_wall_timeout:
                msg = (
                    f"WATCH_TIMEOUT: Maximum wall-clock horizon of {max_wall_timeout}s reached "
                    "without DAG completion."
                )
                _emit(out, msg)
                return WaveLoopOutcome(
                    status="WATCH_TIMEOUT",
                    exit_code=0,
                    waves_completed=waves_completed,
                    resolved_tickets=fallback_resolved_ids,
                    spawned_conversations=dict(spawned_convs),
                    diagnostic=msg,
                )
            stall_msg = _monitor_active_tickets(
                base_dir,
                ws_root,
                fallback_active_wait_tids,
                spawned_convs,
                active_started_at,
                last_heartbeat_at,
                last_git_probe_at,
                now_mon=lock_now,
                stall_timeout=stall_timeout,
                heartbeat_interval=heartbeat_interval,
                app_data_dir=app_data_dir,
                out=out,
                allow_git_probe=False,
            )
            if stall_msg is not None:
                _emit(out, stall_msg)
                return WaveLoopOutcome(
                    status="STALL_DETECTED",
                    exit_code=0,
                    waves_completed=waves_completed,
                    resolved_tickets=fallback_resolved_ids,
                    spawned_conversations=dict(spawned_convs),
                    diagnostic=stall_msg,
                )
            sleeper(poll_interval)
            continue
        except (StateError, FileNotFoundError, OSError) as exc:
            msg = f"🛑 [ERR-RECONCILE-FAILED] {exc}"
            _emit(out, msg)
            return WaveLoopOutcome(
                status="ERROR",
                exit_code=1,
                waves_completed=waves_completed,
                resolved_tickets=[],
                spawned_conversations=dict(spawned_convs),
                diagnostic=msg,
            )

        git_lock_started_at = None
        last_lock_advisory_at = None

        state = summary.state
        if summary.task_graph_path is None and (base_dir / "issues").is_dir():
            try:
                write_task_graph(base_dir, state=state)
            except ScaffoldEmptyError:
                pass

        all_ids = sorted(state.tickets.keys(), key=_ticket_sort_key)
        if not all_ids:
            msg = f"🛑 [ERR-SCAFFOLD-EMPTY] No tickets found in '{base_dir}'."
            _emit(out, msg)
            return WaveLoopOutcome(
                status="ERROR",
                exit_code=1,
                waves_completed=waves_completed,
                resolved_tickets=[],
                spawned_conversations=dict(spawned_convs),
                diagnostic=msg,
            )

        resolved_ids = sorted(
            (tid for tid in all_ids if _is_resolved(state.tickets[tid].status)),
            key=_ticket_sort_key,
        )
        resolved_set = set(resolved_ids)

        in_progress_tids = [
            tid for tid in all_ids if _is_in_progress(state.tickets[tid].status)
        ]
        in_progress_set = set(in_progress_tids)
        tracked_active.update(in_progress_tids)

        total_tickets = len(all_ids)
        resolved_count = len(resolved_ids)
        for tid in resolved_ids:
            if tid in tracked_active and tid not in emitted_resolved:
                _emit(
                    out,
                    f"[TICKET_RESOLVED] Ticket {tid} | progress={resolved_count}/{total_tickets} resolved",
                )
                emitted_resolved.add(tid)

        for pq_tid in list(pending_quiescence):
            if pq_tid not in state.tickets:
                pending_quiescence.discard(pq_tid)
                continue
            if pq_tid in in_progress_set:
                continue
            if is_worker_quiescent(
                base_dir,
                pq_tid,
                spawned_convs.get(pq_tid),
                app_data_dir=app_data_dir,
            ):
                pending_quiescence.discard(pq_tid)

        active_wait_tids = sorted(in_progress_set | pending_quiescence, key=_ticket_sort_key)
        active_wait_set = set(active_wait_tids)

        for tracked_tid in list(active_started_at.keys() | last_git_probe_at.keys()):
            if tracked_tid not in active_wait_set:
                active_started_at.pop(tracked_tid, None)
                last_heartbeat_at.pop(tracked_tid, None)
                last_git_probe_at.pop(tracked_tid, None)

        if waves_dispatched > waves_completed and not active_wait_tids:
            waves_completed = waves_dispatched

        if len(resolved_ids) == len(all_ids) and not pending_quiescence:
            msg = (
                f"DAG_COMPLETE: All {len(resolved_ids)} ticket(s) resolved "
                f"({', '.join(resolved_ids)})."
            )
            _emit(out, msg)
            return WaveLoopOutcome(
                status="DAG_COMPLETE",
                exit_code=0,
                waves_completed=waves_completed,
                resolved_tickets=resolved_ids,
                spawned_conversations=dict(spawned_convs),
                diagnostic=msg,
            )

        if single_wave and waves_dispatched >= 1 and not active_wait_tids:
            msg = (
                f"SINGLE_WAVE_COMPLETE: Wave 1 completed; resolved ticket(s): "
                f"{', '.join(resolved_ids) if resolved_ids else 'none'}."
            )
            _emit(out, msg)
            return WaveLoopOutcome(
                status="SINGLE_WAVE_COMPLETE",
                exit_code=0,
                waves_completed=max(1, waves_completed),
                resolved_tickets=resolved_ids,
                spawned_conversations=dict(spawned_convs),
                diagnostic=msg,
            )

        dag_payload = _build_dag_payload(state)
        dag_check = validate_dag(dag_payload, raise_on_cycle=False)
        if not dag_check.is_valid:
            msg = f"🛑 [ERR-DAG-CYCLE] [ERR-WAVE-DEADLOCK] {dag_check.diagnostic}"
            _emit(out, msg)
            return WaveLoopOutcome(
                status="DEADLOCK",
                exit_code=1,
                waves_completed=waves_completed,
                resolved_tickets=resolved_ids,
                spawned_conversations=dict(spawned_convs),
                diagnostic=msg,
            )

        now_ts = float(clock())
        for tid in active_wait_tids:
            if tid not in active_started_at:
                active_started_at[tid] = now_ts
                last_heartbeat_at[tid] = now_ts

        try:
            raw_frontier = compute_active_frontier(dag_payload, exclude_in_progress=True)
        except DagCycleError as exc:
            msg = f"🛑 [ERR-DAG-CYCLE] [ERR-WAVE-DEADLOCK] {exc}"
            _emit(out, msg)
            return WaveLoopOutcome(
                status="DEADLOCK",
                exit_code=1,
                waves_completed=waves_completed,
                resolved_tickets=resolved_ids,
                spawned_conversations=dict(spawned_convs),
                diagnostic=msg,
            )

        frontier_candidates = [
            tid for tid in raw_frontier if not _is_non_spawnable(state.tickets[tid].status)
        ]

        has_resolved_pending_quiescence = bool(pending_quiescence & resolved_set)
        allow_spawning = (
            not (single_wave and waves_dispatched >= 1)
            and not has_resolved_pending_quiescence
        )
        available_slots = effective_concurrency - len(active_wait_tids)
        to_spawn = (
            _select_wave_candidates(
                base_dir,
                state,
                ws_root,
                active_wait_tids,
                frontier_candidates,
                available_slots,
                out,
            )
            if allow_spawning
            else []
        )

        if to_spawn:
            succeeded_tids, spawn_err = _execute_wave_spawn(
                base_dir,
                to_spawn,
                spawn_wave_fn,
                spawned_convs,
            )
            if spawn_err is not None:
                _emit(out, spawn_err)
                return WaveLoopOutcome(
                    status="ERROR",
                    exit_code=1,
                    waves_completed=waves_completed,
                    resolved_tickets=resolved_ids,
                    spawned_conversations=dict(spawned_convs),
                    diagnostic=spawn_err,
                )

            spawn_ts = float(clock())
            for tid in succeeded_tids:
                active_started_at[tid] = spawn_ts
                last_heartbeat_at[tid] = spawn_ts
                last_git_probe_at.pop(tid, None)
                pending_quiescence.add(tid)
            tracked_active.update(succeeded_tids)
            waves_dispatched += 1
            for tid in succeeded_tids:
                _emit(
                    out,
                    f"[WAVE_SPAWNED] Wave {waves_dispatched} | Ticket {tid} | "
                    f"conv={spawned_convs[tid]} | progress={resolved_count}/{total_tickets} resolved",
                )
            continue

        if not active_wait_tids:
            unresolved = [tid for tid in all_ids if tid not in resolved_set]
            msg = (
                f"🛑 [ERR-WAVE-DEADLOCK] Unresolvable DAG deadlock: active frontier and "
                f"in-progress sets are empty while {len(unresolved)} ticket(s) remain "
                f"unresolved ({', '.join(unresolved)})."
            )
            _emit(out, msg)
            return WaveLoopOutcome(
                status="DEADLOCK",
                exit_code=1,
                waves_completed=waves_completed,
                resolved_tickets=resolved_ids,
                spawned_conversations=dict(spawned_convs),
                diagnostic=msg,
            )

        now_mon = float(clock())
        if max_wall_timeout is not None and (now_mon - loop_started_at) >= max_wall_timeout:
            msg = (
                f"WATCH_TIMEOUT: Maximum wall-clock horizon of {max_wall_timeout}s reached "
                "without DAG completion."
            )
            _emit(out, msg)
            return WaveLoopOutcome(
                status="WATCH_TIMEOUT",
                exit_code=0,
                waves_completed=waves_completed,
                resolved_tickets=resolved_ids,
                spawned_conversations=dict(spawned_convs),
                diagnostic=msg,
            )

        stall_msg = _monitor_active_tickets(
            base_dir,
            ws_root,
            active_wait_tids,
            spawned_convs,
            active_started_at,
            last_heartbeat_at,
            last_git_probe_at,
            now_mon=now_mon,
            stall_timeout=stall_timeout,
            heartbeat_interval=heartbeat_interval,
            app_data_dir=app_data_dir,
            out=out,
            allow_git_probe=True,
        )
        if stall_msg is not None:
            _emit(out, stall_msg)
            return WaveLoopOutcome(
                status="STALL_DETECTED",
                exit_code=0,
                waves_completed=waves_completed,
                resolved_tickets=resolved_ids,
                spawned_conversations=dict(spawned_convs),
                diagnostic=stall_msg,
            )

        sleeper(poll_interval)


_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_CANONICAL_TICKET_CMD_RE = re.compile(
    r"^/implement\s+(\.scratch/[A-Za-z0-9][A-Za-z0-9._-]*/issues/[A-Za-z0-9][A-Za-z0-9._-]*\.md)(?=\s|$)"
)
_ONE_WAY_IPC_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\bagentapi\s+send(?:-message|_message)?\b"), "agentapi send-message directive"),
    (re.compile(r"(?i)\bagentapi_client(?:\.py)?(?:\s+send\b|\b)"), "agentapi_client IPC instruction"),
    (re.compile(r"(?i)\bconnectrpc\b"), "connectrpc cross-conversation channel"),
    (re.compile(r"(?i)\bcommandCenterConversationId\b"), "commandCenterConversationId pointer"),
    (re.compile(r"(?i)\b--callback(?:=|\s+)"), "--callback return parameter"),
    (re.compile(r"(?i)\bcallback(?:_url)?\s*="), "callback_url return hook"),
    (re.compile(r"(?i)\bwebhook\b"), "webhook callback directive"),
    (re.compile(r"(?i)\bnotify[-_]parent\b"), "notify-parent return directive"),
    (re.compile(r"(?i)\breport[-_]back\s*:\s*agentapi\b"), "report-back agentapi directive"),
    (re.compile(r"(?i)\breturn[-_]signal\b"), "return-signal directive"),
    (re.compile(r"(?i)\bipc[-_]channel\b"), "ipc-channel directive"),
)


@dataclass(frozen=True, slots=True)
class SpawnTabResult:
    """Outcome of spawning one isolated worker conversation tab via agentapi."""

    success: bool
    ticket_id: str
    conversation_id: str | None
    fallback_command: str | None
    prompt: str
    model: str
    title: str
    diagnostic: str


def validate_worker_model(model: str | None) -> str:
    """Validate that a worker model parameter is a non-empty string."""
    if model is None or not str(model).strip():
        raise ValueError("Model argument cannot be empty string.")
    return str(model).strip()


def resolve_worker_model(
    model_override: str | None = None,
    env: Mapping[str, str] | None = None,
    default_model: str = "inherit",
) -> str:
    """Resolve worker model tier following CLI override > AGY_WORKER_MODEL > 'inherit'."""
    if model_override is not None and model_override.strip():
        return model_override.strip()
    active_env = os.environ if env is None else env
    env_val = active_env.get("AGY_WORKER_MODEL")
    if env_val is not None and env_val.strip():
        return env_val.strip()
    if default_model.strip():
        return default_model.strip()
    raise ValueError("Resolved worker model cannot be empty string.")


def enforce_one_way_contract(prompt: str | None) -> list[str]:
    """Return list of forbidden cross-conversation IPC directives in worker prompt."""
    raw_prompt = "" if prompt is None else str(prompt)
    scan_text = raw_prompt
    m_ticket = _CANONICAL_TICKET_CMD_RE.match(raw_prompt)
    if m_ticket and ".." not in m_ticket.group(1):
        scan_text = raw_prompt[m_ticket.end() :]

    violations: list[str] = []
    for pattern, label in _ONE_WAY_IPC_PATTERNS:
        match = pattern.search(scan_text)
        if match:
            violations.append(f"{label} ('{match.group(0)}')")
    return violations


def _validate_extracted_conv_id(cid: str) -> str | None:
    cleaned = cid.strip()
    if not cleaned or ".." in cleaned or not _CONV_ID_RE.fullmatch(cleaned):
        return None
    return cleaned


def extract_conversation_id_from_payload(payload: object) -> str | None:
    """Extract conversation UUID from agentapi stdout or JSON object payload."""
    if not payload:
        return None

    data: object = None
    if isinstance(payload, str):
        raw_str = payload.strip()
        try:
            data = json.loads(raw_str)
        except ValueError:
            start = raw_str.find("{")
            end = raw_str.rfind("}")
            if start != -1 and end > start:
                try:
                    data = json.loads(raw_str[start : end + 1])
                except ValueError:
                    data = None
        if data is None:
            uuid_match = _UUID_RE.search(raw_str)
            return _validate_extracted_conv_id(uuid_match.group(0)) if uuid_match else None
    elif isinstance(payload, dict):
        data = payload

    if isinstance(data, dict):
        resp = data.get("response")
        if isinstance(resp, dict):
            new_conv = resp.get("newConversation") or resp.get("new_conversation")
            if isinstance(new_conv, dict):
                cid = new_conv.get("conversationId") or new_conv.get("conversation_id")
                if isinstance(cid, str) and cid.strip():
                    return _validate_extracted_conv_id(cid)
            cid = resp.get("conversationId") or resp.get("conversation_id")
            if isinstance(cid, str) and cid.strip():
                return _validate_extracted_conv_id(cid)

        new_conv = data.get("newConversation") or data.get("new_conversation")
        if isinstance(new_conv, dict):
            cid = new_conv.get("conversationId") or new_conv.get("conversation_id")
            if isinstance(cid, str) and cid.strip():
                return _validate_extracted_conv_id(cid)

        cid = data.get("conversationId") or data.get("conversation_id")
        if isinstance(cid, str) and cid.strip():
            return _validate_extracted_conv_id(cid)

    if isinstance(payload, str):
        uuid_match = _UUID_RE.search(payload)
        if uuid_match:
            return _validate_extracted_conv_id(uuid_match.group(0))
    return None


def _resolve_ticket_file(feature_dir: Path, raw_ticket: str) -> Path | None:
    issues_dir = feature_dir / "issues"
    if not issues_dir.is_dir():
        return None
    norm = _normalize_ticket_id(raw_ticket)
    cand = issues_dir / Path(raw_ticket).name
    if cand.is_file():
        return cand
    matches = sorted(issues_dir.glob(f"{norm}.md")) or sorted(issues_dir.glob(f"{norm}-*.md"))
    if not matches and norm.isdigit():
        unpadded = str(int(norm))
        matches = sorted(issues_dir.glob(f"{unpadded}.md")) or sorted(issues_dir.glob(f"{unpadded}-*.md"))
    return matches[0] if matches else None


def build_worker_prompt(
    ticket_path: str | Path,
    *,
    feature_dir: Path | str | None = None,
    root_dir: Path | str | None = None,
) -> str:
    """Synthesize the 1-line starter prompt '/implement .scratch/<slug>/issues/<NN>-<slug>.md'."""
    raw = str(ticket_path).strip()
    if not raw:
        raise ValueError("Ticket path cannot be empty.")

    if "\n" in raw:
        m_cmd = re.search(r"/implement\s+([^\s`'\"]+)", raw)
        if m_cmd:
            raw = m_cmd.group(1).strip()
        else:
            m_path = re.search(r"(\.scratch/[^\s`'\"]+issues/[0-9]{1,3}[^\s`'\"]*\.md)", raw)
            if m_path:
                raw = m_path.group(1).strip()
            else:
                raise ValueError("Unable to extract ticket path from prompt sediment.")

    raw = raw.strip().strip("'\"`").strip()
    if raw.startswith("/implement "):
        raw = raw[len("/implement ") :].strip().strip("'\"`").strip()

    p = Path(raw)
    if ".scratch" in p.parts:
        idx = p.parts.index(".scratch")
        return f"/implement {Path(*p.parts[idx:]).as_posix()}"

    resolved_feature: Path | None = None
    if feature_dir is not None:
        resolved_feature = Path(feature_dir).resolve()
    elif root_dir is not None:
        try:
            resolved_feature = resolve_feature_dir(Path(root_dir))
        except StateError:
            resolved_feature = None

    if resolved_feature is not None:
        ticket_file = _resolve_ticket_file(resolved_feature, raw)
        if ticket_file is not None:
            if ".scratch" in ticket_file.parts:
                idx = ticket_file.parts.index(".scratch")
                return f"/implement {Path(*ticket_file.parts[idx:]).as_posix()}"
            return f"/implement .scratch/{resolved_feature.name}/issues/{ticket_file.name}"
        return f"/implement .scratch/{resolved_feature.name}/issues/{Path(raw).name}"

    clean_path = p.as_posix().lstrip("./")
    if not clean_path.startswith(".scratch/"):
        clean_path = f".scratch/feature/issues/{clean_path}"
    return f"/implement {clean_path}"


def _extract_ticket_title(ticket_path: Path) -> str:
    try:
        for line in ticket_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                m = re.match(
                    r"^#+\s*(?:(?:Ticket|Tiket)\s*[-:]?\s*)?(?:\d+)?[:\-\s]*(.*)$",
                    stripped,
                    re.IGNORECASE,
                )
                if m and m.group(1).strip():
                    return m.group(1).strip()
                return stripped.lstrip("#").strip()
    except OSError:
        pass
    return ""


@dataclass(frozen=True, slots=True)
class _SpawnExecutionMode:
    is_live_test_dry_run: bool
    should_spawn: bool


def _resolve_agentapi_executable(
    executable: str | Sequence[str] | None,
    active_env: Mapping[str, str],
) -> tuple[str | Sequence[str], bool]:
    """
    Resolve agentapi command in strict precedence order:
    executable -> AGENTAPI_PATH -> AGENTAPI_BIN -> shutil.which("agentapi", path=PATH) -> "agentapi".
    Returns `(resolved_exec, is_live_host_agentapi)`.
    """
    if executable is not None:
        if isinstance(executable, str):
            if executable.strip():
                return executable.strip(), False
        elif len(executable) > 0:
            return executable, False

    env_path_bin = (active_env.get("AGENTAPI_PATH") or "").strip()
    if env_path_bin:
        return env_path_bin, False

    env_bin = (active_env.get("AGENTAPI_BIN") or "").strip()
    if env_bin:
        return env_bin, False

    discovered = shutil.which("agentapi", path=active_env.get("PATH", ""))
    return (discovered or "agentapi"), True


def _resolve_spawn_execution_mode(
    active_env: Mapping[str, str],
    *,
    is_live_host_agentapi: bool,
) -> _SpawnExecutionMode:
    """
    Evaluate the 4-mode spawn execution precedence matrix consistently across
    `spawn_main()` and `spawn_conversation_tab()`.
    """
    spawn_tabs = active_env.get("AGY_SPAWN_TABS")
    if spawn_tabs == "0":
        return _SpawnExecutionMode(is_live_test_dry_run=False, should_spawn=False)
    if spawn_tabs == "1":
        return _SpawnExecutionMode(is_live_test_dry_run=False, should_spawn=True)
    if active_env.get("AGY_TEST_MODE") == "1" and is_live_host_agentapi:
        return _SpawnExecutionMode(is_live_test_dry_run=True, should_spawn=False)
    return _SpawnExecutionMode(is_live_test_dry_run=False, should_spawn=True)


def _format_spawn_failure(res: SpawnTabResult) -> str:
    if res.fallback_command and res.fallback_command not in res.diagnostic:
        return f"{res.diagnostic}\n{res.fallback_command}"
    return res.diagnostic


def _resolve_watch_concurrency(
    *,
    allow_shared_tree: bool,
    limit: int | None,
    force: bool,
) -> int:
    if not allow_shared_tree:
        return DEFAULT_SAFE_CONCURRENCY
    if limit is not None and limit > 0:
        return int(limit) if force else min(int(limit), DEFAULT_MAX_CONCURRENCY)
    return DEFAULT_MAX_CONCURRENCY


def spawn_conversation_tab(
    ticket_id: str,
    *,
    model: str = "inherit",
    root_dir: Path,
    feature_dir: Path,
    executable: str | Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    timeout: float = 30.0,
) -> SpawnTabResult:
    """Spawn a fresh one-way worker conversation tab via `agentapi new-conversation`."""
    tid = _normalize_ticket_id(ticket_id)
    resolved_model = validate_worker_model(model)
    ticket_file = _resolve_ticket_file(feature_dir, tid)
    prompt_val = build_worker_prompt(
        ticket_file if ticket_file is not None else tid,
        feature_dir=feature_dir,
        root_dir=root_dir,
    )
    raw_title = _extract_ticket_title(ticket_file) if ticket_file is not None else ""
    title_val = f"Tiket-{tid}: {raw_title}" if raw_title else f"Tiket-{tid}"

    active_env = dict(os.environ) if env is None else dict(env)
    active_exec, is_live_host_agentapi = _resolve_agentapi_executable(executable, active_env)
    mode = _resolve_spawn_execution_mode(active_env, is_live_host_agentapi=is_live_host_agentapi)
    if not mode.should_spawn:
        fallback_block = f"````bash\n{prompt_val}\n````"
        return SpawnTabResult(
            success=False,
            ticket_id=tid,
            conversation_id=None,
            fallback_command=fallback_block,
            prompt=prompt_val,
            model=resolved_model,
            title=title_val,
            diagnostic=f"Tab spawning skipped by environment safeguard.\n{fallback_block}",
        )

    violations = enforce_one_way_contract(prompt_val)
    if violations:
        return SpawnTabResult(
            success=False,
            ticket_id=tid,
            conversation_id=None,
            fallback_command=f"````bash\n{prompt_val}\n````",
            prompt=prompt_val,
            model=resolved_model,
            title=title_val,
            diagnostic=f"🛑 [ERR-ONE-WAY-CONTRACT] Forbidden IPC directives: {', '.join(violations)}",
        )

    base_cmd: list[str]
    if isinstance(active_exec, str):
        if " " in active_exec and not Path(active_exec).is_file():
            base_cmd = shlex.split(active_exec)
        else:
            base_cmd = [active_exec]
    else:
        base_cmd = [str(part) for part in active_exec]

    model_flags = [f"--model={resolved_model}"] if resolved_model != "inherit" else []
    cmd = base_cmd + ["new-conversation", f"--title={title_val}"] + model_flags + [prompt_val]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=active_env,
            cwd=str(root_dir),
        )
        if proc.returncode != 0:
            err_txt = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
            return SpawnTabResult(
                success=False,
                ticket_id=tid,
                conversation_id=None,
                fallback_command=f"````bash\n{prompt_val}\n````",
                prompt=prompt_val,
                model=resolved_model,
                title=title_val,
                diagnostic=f"🛑 [ERR-SPAWN-FAILED] agentapi exited with code {proc.returncode}: {err_txt}",
            )
        conv_id = extract_conversation_id_from_payload(proc.stdout)
        if not conv_id:
            return SpawnTabResult(
                success=False,
                ticket_id=tid,
                conversation_id=None,
                fallback_command=f"````bash\n{prompt_val}\n````",
                prompt=prompt_val,
                model=resolved_model,
                title=title_val,
                diagnostic=f"🛑 [ERR-SPAWN-FAILED] No conversationId in agentapi output: {proc.stdout.strip()}",
            )
        return SpawnTabResult(
            success=True,
            ticket_id=tid,
            conversation_id=conv_id,
            fallback_command=None,
            prompt=prompt_val,
            model=resolved_model,
            title=title_val,
            diagnostic=f"Conversation tab spawned for ticket {tid} (conversationId: {conv_id}).",
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return SpawnTabResult(
            success=False,
            ticket_id=tid,
            conversation_id=None,
            fallback_command=f"````bash\n{prompt_val}\n````",
            prompt=prompt_val,
            model=resolved_model,
            title=title_val,
            diagnostic=f"🛑 [ERR-SPAWN-FAILED] Failed executing agentapi: {exc}",
        )


def _bootstrap_spawn_state(
    feature_dir: Path,
    workspace_root: Path,
    *,
    persist: bool = True,
) -> FeatureState:
    try:
        return load_state(feature_dir)
    except FileNotFoundError:
        pass

    issues_dir = feature_dir / "issues"
    if issues_dir.is_symlink():
        raise PathConfinementError(f"Symlinked issues directory rejected: '{issues_dir}'")
    if not issues_dir.is_dir():
        raise FileNotFoundError(
            f"State file not found and no issues/ directory exists in '{feature_dir}'"
        )
    confined_issues = resolve_confined_path(
        feature_dir, issues_dir, must_exist=True, allow_equal=False, check_readable=True
    )

    tickets: dict[str, TicketState] = {}
    for md_path in sorted(confined_issues.glob("*.md")):
        if md_path.name.lower() in NON_TICKET_FILES:
            continue
        if md_path.is_symlink():
            raise PathConfinementError(f"Symlinked ticket file rejected: '{md_path}'")
        if not md_path.is_file():
            continue
        meta = parse_ticket_markdown(md_path)
        status = _strip_status(meta.status) or "ready-for-agent"
        tickets[meta.tid] = TicketState(
            file=md_path.name,
            title=meta.title,
            blockers=list(meta.blockers),
            seam=meta.seam,
            status=status,
            commitSha=None,
        )

    if not tickets:
        raise ScaffoldEmptyError(f"[ERR-SCAFFOLD-EMPTY] No ticket files found in '{issues_dir}'.")

    slug = feature_dir.name
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    total = len(tickets)
    resolved_cnt = sum(1 for t in tickets.values() if _is_resolved(t.status))
    state = FeatureState(
        schemaVersion=2,
        feature=slug,
        title=slug.replace("-", " ").title(),
        mission=f"Deliver {slug}.",
        branch="main",
        createdAt=now,
        updatedAt=now,
        activePhase="implementation",
        phases={
            "1": PhaseState(status="✅ completed", deliverable="`GLOSSARY.md`"),
            "2": PhaseState(status="✅ completed", deliverable=f"`.scratch/{slug}/spec.md`"),
            "3": PhaseState(status="✅ completed", deliverable=f"`.scratch/{slug}/issues/*.md`"),
            "4": PhaseState(
                status=f"🟡 in-progress ({resolved_cnt}/{total} resolved)",
                deliverable="Verified Commits on HEAD",
            ),
            "5": PhaseState(status="⬜ pending", deliverable=f"`.scratch/{slug}/code-review.md`"),
            "6": PhaseState(status="⬜ pending", deliverable=f"`.scratch/{slug}/security-audit.md`"),
            "7": PhaseState(status="⬜ pending", deliverable="Draft PR & Spec Reconciliation"),
        },
        tickets=tickets,
        reviewedCommits=[],
    )
    if persist:
        save_state(feature_dir, state)
    return state


def _parse_explicit_targets(raw_items: Sequence[str]) -> list[str]:
    targets: list[str] = []
    for item in raw_items:
        for tok in re.split(r"[\s,]+", str(item).strip()):
            clean = tok.strip().lstrip("#")
            if not clean:
                continue
            if clean.lower().startswith(("ticket-", "tiket-")):
                clean = clean.split("-", 1)[1].strip()
            if clean.endswith(".md"):
                m_stem = TICKET_STEM_RE.match(Path(clean).stem)
                clean = f"{int(m_stem.group(1)):02d}" if m_stem else Path(clean).stem
            elif clean.isdigit():
                clean = f"{int(clean):02d}"
            if clean and clean not in targets:
                targets.append(clean)
    return targets


def build_spawn_parser(discovered_root: Path | None = None) -> argparse.ArgumentParser:
    """Build the canonical CLI argument parser for `agy-matt spawn`."""
    root_default = str(discovered_root) if discovered_root is not None else None
    parser = argparse.ArgumentParser(
        prog="agy-matt spawn",
        description="Command Center Tab Spawner & Multi-Wave Ticket Orchestration CLI.",
    )
    parser.add_argument("tickets", nargs="*", default=[], help="Target ticket IDs")
    parser.add_argument("--feature", "--feature-slug", dest="feature", default=None, help="Active feature slug under .scratch/")
    parser.add_argument("--feature-dir", dest="feature_dir", default=None, help="Explicit path to .scratch/<feature-slug>")
    parser.add_argument("--tracker-dir", dest="tracker_dir", default=None, help="Explicit path to feature issues directory")
    parser.add_argument("--root", default=root_default, help="Workspace or repository root directory")
    parser.add_argument("--frontier", action="store_true", help="Spawn unblocked frontier tickets")
    parser.add_argument("--limit", "--batch-size", dest="limit", type=int, default=None, help="Limit frontier batch size")
    parser.add_argument("--allow-shared-tree", dest="allow_shared_tree", action="store_true", help="Opt in to >1 concurrent worker tabs on a shared working tree")
    parser.add_argument("--single-wave", dest="single_wave", action="store_true", help="Exit native watch loop after first spawned wave resolves")
    parser.add_argument("--force", action="store_true", help="Override concurrency ceiling (>5 tabs)")
    parser.add_argument("--unclaim", "--reset", dest="unclaim", nargs="?", const=True, default=None, help="Release ticket claim")
    parser.add_argument("--auto", action="store_true", help="Enable autonomous reactive auto-chaining")
    parser.add_argument("--watch", "--watcher", dest="watch", action="store_true", help="Run in-process wave watcher")
    parser.add_argument("--native-watch", dest="native_watch", action="store_true", help="Run in-process multi-wave watch loop")
    parser.add_argument("--timeout", type=int, default=3600, help="Watcher timeout in seconds (default: 3600)")
    parser.add_argument(
        "--stall-timeout",
        dest="stall_timeout",
        type=int,
        default=DEFAULT_STALL_TIMEOUT_SECONDS,
        help=f"Worker stall timeout in seconds (default: {DEFAULT_STALL_TIMEOUT_SECONDS})",
    )
    parser.add_argument("--model", default=None, help="LLM model name (default: inherit)")
    parser.add_argument("--app-data-dir", dest="app_data_dir", default=None, help=argparse.SUPPRESS)
    return parser


def spawn_main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    executable: str | Sequence[str] | None = None,
    clock_fn: Callable[[], float] | None = None,
    sleep_fn: Callable[[float], None] | None = None,
) -> int:
    """Native stdlib entrypoint for `agy-matt spawn`."""
    clock: Callable[[], float] = clock_fn if clock_fn is not None else time.time
    sleeper: Callable[[float], None] = sleep_fn if sleep_fn is not None else time.sleep
    arg_list = list(sys.argv[1:] if argv is None else argv)
    parser = build_spawn_parser()
    if any(arg in ("-h", "--help") for arg in arg_list):
        parser.print_help(sys.stdout)
        return 0

    try:
        args = parser.parse_args(arg_list)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2

    active_env = dict(os.environ) if env is None else dict(env)
    try:
        if args.model is not None:
            validate_worker_model(args.model)
        resolved_model = resolve_worker_model(args.model, env=active_env)
    except ValueError as exc:
        sys.stderr.write(f"🛑 [ERR-CONFIG-FAILED] Invalid model configuration: {exc}\n")
        return 1

    if args.stall_timeout <= 0:
        sys.stderr.write(
            f"🛑 [ERR-CONFIG-FAILED] Invalid --stall-timeout value ({args.stall_timeout}): "
            "must be greater than 0 seconds.\n"
        )
        return 1

    has_explicit_timeout = any(a == "--timeout" or a.startswith("--timeout=") for a in arg_list)
    if has_explicit_timeout and args.timeout <= 0:
        sys.stderr.write(
            f"🛑 [ERR-CONFIG-FAILED] Invalid --timeout value ({args.timeout}): "
            "must be greater than 0 seconds.\n"
        )
        return 1

    try:
        ws_root = resolve_workspace_root(args.root)
        feature_dir = resolve_feature_dir(
            ws_root,
            feature=args.feature,
            feature_dir=args.feature_dir,
            tracker_dir=args.tracker_dir,
        )
    except PathConfinementError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2
    except (StateError, OSError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    is_unclaim = args.unclaim is not None
    is_frontier = bool(args.frontier)
    allow_shared_tree = bool(args.allow_shared_tree)
    explicit_targets = [] if is_unclaim else _parse_explicit_targets(args.tickets)

    if len(explicit_targets) > DEFAULT_SAFE_CONCURRENCY and not allow_shared_tree:
        sys.stderr.write(
            f"🛑 [ERR-SHARED-TREE-CONC] Refusing to spawn {len(explicit_targets)} concurrent worker tabs "
            f"({', '.join(explicit_targets)}) on a shared working tree without '--allow-shared-tree'.\n"
        )
        return 1

    if is_unclaim:
        unclaim_raw: list[str] = []
        if isinstance(args.unclaim, str) and args.unclaim:
            unclaim_raw.append(args.unclaim)
        unclaim_raw.extend(args.tickets)
        to_unclaim = _parse_explicit_targets(unclaim_raw)
        if not to_unclaim:
            sys.stderr.write("🛑 [ERR-UNCLAIM-FAILED] Ticket identifier is required for --unclaim.\n")
            return 1
        try:
            _bootstrap_spawn_state(feature_dir, ws_root)
            for tid in to_unclaim:
                unclaim_ticket(feature_dir, tid, target_status="ready-for-agent")
                _unlink_spawn_claim_token(feature_dir, tid)
            if (feature_dir / "issues").is_dir():
                write_task_graph(feature_dir)
            sys.stdout.write(f"✓ Unclaimed ticket(s): {', '.join(to_unclaim)}\n")
            return 0
        except (StateError, OSError, ScaffoldEmptyError) as exc:
            sys.stderr.write(f"🛑 [ERR-UNCLAIM-FAILED] {exc}\n")
            return 1

    if not is_frontier and not explicit_targets and not args.watch:
        sys.stderr.write("🛑 [ERR-PARSE-EMPTY] Unable to resolve target ticket from arguments.\n")
        return 1

    _, is_live_host_agentapi = _resolve_agentapi_executable(executable, active_env)
    exec_mode = _resolve_spawn_execution_mode(
        active_env,
        is_live_host_agentapi=is_live_host_agentapi,
    )
    is_live_test_dry_run = exec_mode.is_live_test_dry_run
    should_spawn = exec_mode.should_spawn
    is_standalone_watch = bool(args.watch) and not is_frontier and not explicit_targets

    try:
        state = _bootstrap_spawn_state(feature_dir, ws_root, persist=not is_live_test_dry_run)
        if not is_live_test_dry_run:
            if is_standalone_watch:
                try:
                    summary = reconcile_feature(feature_dir, repo_dir=ws_root, render=True)
                    state = summary.state
                except GitLockError:
                    pass
            else:
                preflight_started_at = float(clock())
                while True:
                    try:
                        summary = reconcile_feature(feature_dir, repo_dir=ws_root, render=True)
                        state = summary.state
                        break
                    except GitLockError:
                        elapsed = max(0.0, float(clock()) - preflight_started_at)
                        if elapsed >= DEFAULT_PREFLIGHT_GIT_LOCK_GRACE_SECONDS:
                            raise
                        sleeper(DEFAULT_PREFLIGHT_GIT_LOCK_SLEEP_SECONDS)
    except (StateError, DagCycleError, ScaffoldEmptyError, FileNotFoundError, OSError) as exc:
        sys.stderr.write(f"🛑 [ERR-CLAIM-FAILED] {exc}\n")
        return 1

    dag_payload = _build_dag_payload(state)
    dag_check = validate_dag(dag_payload, raise_on_cycle=False)
    if not dag_check.is_valid:
        sys.stderr.write(f"🛑 [ERR-DAG-CYCLE] {dag_check.diagnostic}\n")
        return 1

    if is_standalone_watch:
        max_wall = float(args.timeout) if has_explicit_timeout else None
        max_conc = _resolve_watch_concurrency(
            allow_shared_tree=allow_shared_tree,
            limit=args.limit,
            force=bool(args.force),
        )
        hydrated_convs: dict[str, str] = {
            tid: t.conversationId
            for tid, t in state.tickets.items()
            if _is_in_progress(t.status) and t.conversationId
        }
        outcome = run_multi_wave_loop(
            feature_dir,
            clock_fn=clock_fn,
            sleep_fn=sleep_fn,
            stall_timeout=float(args.stall_timeout),
            single_wave=bool(args.single_wave),
            allow_shared_tree=allow_shared_tree,
            max_concurrency=max_conc,
            max_wall_timeout=max_wall,
            initial_spawned_conversations=hydrated_convs,
            watch_attached=True,
            app_data_dir=args.app_data_dir or active_env.get("AGY_APP_DATA_DIR"),
            workspace_root=ws_root,
        )
        return outcome.exit_code

    target_tickets: list[str] = []
    if is_frontier:
        frontier_ids = compute_active_frontier(dag_payload, exclude_in_progress=True)
        for tid in frontier_ids:
            if not _is_non_spawnable(state.tickets[tid].status) and tid not in target_tickets:
                target_tickets.append(tid)
    for tid in explicit_targets:
        if tid not in target_tickets:
            target_tickets.append(tid)

    advisories: list[str] = []
    if is_frontier and not allow_shared_tree and len(target_tickets) > DEFAULT_SAFE_CONCURRENCY:
        total_frontier = len(target_tickets)
        target_tickets = target_tickets[:DEFAULT_SAFE_CONCURRENCY]
        advisories.append(
            f"ℹ️ [CONC-SAFE-01] Shared-tree safe concurrency capped wave to {target_tickets[0]} "
            f"({total_frontier} frontier ticket(s) available)."
        )
    elif args.limit is not None and args.limit > 0:
        target_tickets = target_tickets[: args.limit]

    if not target_tickets and not is_frontier:
        sys.stderr.write("🛑 [ERR-PARSE-EMPTY] Unable to resolve target ticket from arguments.\n")
        return 1

    if len(target_tickets) > DEFAULT_MAX_CONCURRENCY and not args.force:
        sys.stderr.write(
            f"🛑 [ERR-CONC-01] Refusing to spawn {len(target_tickets)} tabs exceeding "
            f"max concurrency ({DEFAULT_MAX_CONCURRENCY}) without --force.\n"
        )
        return 1

    if len(target_tickets) > 1:
        selected = _select_wave_candidates(
            feature_dir,
            state,
            ws_root,
            [tid for tid, t in state.tickets.items() if _is_in_progress(t.status)],
            target_tickets,
            len(target_tickets),
            sys.stdout,
        )
        if len(selected) < len(target_tickets):
            target_tickets = selected

    for tid in target_tickets:
        t_obj = state.tickets.get(tid)
        if t_obj is None:
            sys.stderr.write(f"🛑 [ERR-CLAIM-FAILED] Ticket '{tid}' not found in '{feature_dir}'.\n")
            return 1
        if _is_resolved(t_obj.status) or _is_in_progress(t_obj.status):
            sys.stderr.write(
                f"🛑 [ERR-CLAIM-FAILED] Ticket '{tid}' is already '{t_obj.status}'.\n"
            )
            return 1

    if target_tickets and not is_live_test_dry_run:
        claimed: list[str] = []
        try:
            for tid in target_tickets:
                claim_ticket(feature_dir, tid, claimed_by="spawner")
                _write_spawn_claim_token(feature_dir, tid)
                claimed.append(tid)
            if (feature_dir / "issues").is_dir():
                write_task_graph(feature_dir)
        except (StateConflictError, StatePersistenceError, StateError, OSError, ScaffoldEmptyError) as exc:
            _rollback_claims(feature_dir, claimed)
            sys.stderr.write(f"🛑 [ERR-CLAIM-FAILED] {exc}\n")
            return 1

    spawned_convs: dict[str, str] = {}
    if should_spawn and target_tickets:
        failed_tids: list[str] = []
        success_diags: list[str] = []
        error_diags: list[str] = []
        for tid in target_tickets:
            res = spawn_conversation_tab(
                tid,
                model=resolved_model,
                root_dir=ws_root,
                feature_dir=feature_dir,
                executable=executable,
                env=active_env,
            )
            if res.success and res.conversation_id:
                spawned_convs[tid] = res.conversation_id
                success_diags.append(res.diagnostic)
            else:
                failed_tids.append(tid)
                error_diags.append(_format_spawn_failure(res))
        if failed_tids:
            _rollback_claims(feature_dir, failed_tids)
        if error_diags:
            sys.stderr.write("\n".join(error_diags) + "\n")
            sys.stderr.flush()
        if not spawned_convs:
            return 1

        try:
            _persist_spawned_conversations(feature_dir, spawned_convs)
        except (StateError, OSError) as exc:
            sys.stderr.write(f"🛑 [ERR-CLAIM-FAILED] Failed to persist conversationId: {exc}\n")
            sys.stderr.flush()
            return 1

        if args.auto or args.native_watch or args.watch:
            for line in advisories + success_diags:
                sys.stdout.write(line + "\n")
            sys.stdout.flush()
            max_wall = float(args.timeout) if has_explicit_timeout else None
            max_conc = _resolve_watch_concurrency(
                allow_shared_tree=allow_shared_tree,
                limit=args.limit,
                force=bool(args.force),
            )

            def _spawn_wave(wave_tids: list[str]) -> dict[str, str]:
                wave_convs: dict[str, str] = {}
                wave_errors: list[str] = []
                for w_tid in wave_tids:
                    w_res = spawn_conversation_tab(
                        w_tid,
                        model=resolved_model,
                        root_dir=ws_root,
                        feature_dir=feature_dir,
                        executable=executable,
                        env=active_env,
                    )
                    if w_res.success and w_res.conversation_id:
                        wave_convs[w_tid] = w_res.conversation_id
                    else:
                        wave_errors.append(_format_spawn_failure(w_res))
                if wave_errors:
                    sys.stderr.write("\n".join(wave_errors) + "\n")
                    sys.stderr.flush()
                if not wave_convs:
                    raise RuntimeError(wave_errors[0] if wave_errors else "Failed spawning wave conversation tab(s)")
                return wave_convs

            if clock_fn is not None or sleep_fn is not None:
                outcome = run_multi_wave_loop(
                    feature_dir,
                    spawn_wave_fn=_spawn_wave if is_frontier else None,
                    clock_fn=clock_fn,
                    sleep_fn=sleep_fn,
                    stall_timeout=float(args.stall_timeout),
                    single_wave=bool(args.single_wave) or (not is_frontier),
                    allow_shared_tree=allow_shared_tree,
                    max_concurrency=max_conc,
                    max_wall_timeout=max_wall,
                    initial_spawned_conversations=spawned_convs,
                    app_data_dir=args.app_data_dir or active_env.get("AGY_APP_DATA_DIR"),
                    workspace_root=ws_root,
                )
            else:
                outcome = run_multi_wave_loop(
                    feature_dir,
                    spawn_wave_fn=_spawn_wave if is_frontier else None,
                    stall_timeout=float(args.stall_timeout),
                    single_wave=bool(args.single_wave) or (not is_frontier),
                    allow_shared_tree=allow_shared_tree,
                    max_concurrency=max_conc,
                    max_wall_timeout=max_wall,
                    initial_spawned_conversations=spawned_convs,
                    app_data_dir=args.app_data_dir or active_env.get("AGY_APP_DATA_DIR"),
                    workspace_root=ws_root,
                )
            return outcome.exit_code

        for line in advisories + success_diags:
            sys.stdout.write(line + "\n")
        sys.stdout.flush()
        return 0

    if is_frontier and not target_tickets:
        sys.stdout.write("⏳ Standby: No unblocked frontier tickets ready for execution.\n")
        return 0

    out_parts = list(advisories)
    if target_tickets:
        out_parts.append(f"agy-matt spawn initialized at {ws_root} (targets: {', '.join(target_tickets)})")
    else:
        out_parts.append(f"agy-matt spawn initialized at {ws_root}")
    sys.stdout.write("\n".join(out_parts) + "\n")
    return 0

