"""
scripts/agy_matt/spawner.py

Greenfield Python 3 stdlib Multi-Wave Auto-Chaining and Inactivity-Based
Progress Observability engine for agy-matt.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import TextIO

from .dag import (
    DagCycleError,
    compute_active_frontier,
    strip_fenced_code_blocks,
    validate_dag,
)
from .phase import ReconciliationSummary, _ticket_sort_key, reconcile_feature
from .renderer import ScaffoldEmptyError, write_task_graph
from .state import (
    FeatureState,
    StateError,
    _normalize_ticket_id as _state_normalize_ticket_id,
    claim_ticket,
    unclaim_ticket,
)

__all__ = [
    "DEFAULT_HEARTBEAT_INTERVAL_SECONDS",
    "DEFAULT_POLL_INTERVAL_SECONDS",
    "DEFAULT_STALL_TIMEOUT_SECONDS",
    "ActivityProbeResult",
    "WaveLoopOutcome",
    "format_progress_heartbeat",
    "is_worker_quiescent",
    "probe_worker_activity",
    "resolve_transcript_path",
    "run_multi_wave_loop",
]

DEFAULT_STALL_TIMEOUT_SECONDS: int = 600
DEFAULT_HEARTBEAT_INTERVAL_SECONDS: float = 60.0
DEFAULT_POLL_INTERVAL_SECONDS: float = 2.0

_CONV_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\Z")
_SEAM_LINE_RE = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?(?:\*\*Seam:\*\*|Seam:)[ \t]*([^\n\r]+)$",
    re.MULTILINE | re.IGNORECASE,
)
_MARKDOWN_LINK_RE = re.compile(r"^\[([^\]]+)\]\(([^)]+)\)")
_RESOLVED_STATUSES: frozenset[str] = frozenset(
    {"resolved", "closed", "completed", "done"}
)
_IN_PROGRESS_STATUSES: frozenset[str] = frozenset({"in-progress", "in_progress"})
_NON_SPAWNABLE_STATUSES: frozenset[str] = frozenset(
    {"wontfix", "escalated-to-human", "escalated", "needs-info", "ready-for-human"}
)
_STATUS_EMOJIS: tuple[str, ...] = ("✅", "🟡", "⏳", "⬜", "⚠️", "🔄", "⏭️")
_SOURCE_PRIORITY: dict[str, int] = {
    "transcript.jsonl": 6,
    "execution-state.json": 5,
    "state.json": 4,
    "stage1": 3,
    "ticket": 2,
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
    cleaned = raw_status.strip().strip("`*_ ")
    for prefix in _STATUS_EMOJIS:
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip("`*_ ")
    return cleaned.lower().replace(" ", "-")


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
        try:
            res_log = subprocess.run(
                ["git", "log", "-1", "--format=%ct"],
                cwd=str(ws_root),
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
            if res_log.returncode == 0 and res_log.stdout.strip().isdigit():
                commit_ts = float(res_log.stdout.strip())
                if commit_ts <= now + 1.0:
                    clipped = min(commit_ts, now)
                    if latest is None or clipped > latest:
                        latest = clipped
        except (OSError, subprocess.SubprocessError):
            pass

        try:
            res_status = subprocess.run(
                ["git", "status", "--porcelain", "-uall"],
                cwd=str(ws_root),
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
            if res_status.returncode == 0:
                for line in res_status.stdout.splitlines():
                    if len(line) < 4:
                        continue
                    rel_part = line[3:].strip()
                    if " -> " in rel_part:
                        rel_part = rel_part.split(" -> ", 1)[1].strip()
                    if rel_part == ".scratch" or rel_part.startswith(".scratch/"):
                        continue
                    target = ws_root / rel_part
                    mtime = _safe_file_mtime(target)
                    if mtime is not None and mtime <= now + 1.0:
                        clipped = min(mtime, now)
                        if latest is None or clipped > latest:
                            latest = clipped
        except (OSError, subprocess.SubprocessError):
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


def probe_worker_activity(
    feature_dir: Path | str,
    ticket_id: str,
    conversation_id: str | None = None,
    *,
    started_at: float,
    now: float,
    app_data_dir: Path | str | None = None,
    workspace_root: Path | str | None = None,
) -> ActivityProbeResult:
    """
    Compute `last_activity_ts` as the freshest valid mtime across `state.json`,
    `execution-state.json` (also extracting active stage), active ticket file,
    `stage1-<NN>.md`, Git HEAD/working tree activity, and `transcript.jsonl`.
    Degrades silently on PermissionError, OSError, and JSONDecodeError.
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

    raw_candidates: list[tuple[str, float | None]] = [
        ("state.json", _safe_file_mtime(base_dir / "state.json")),
        (
            "execution-state.json",
            None if belongs_to_other_ticket else _safe_file_mtime(exec_state_path),
        ),
        ("ticket", _find_ticket_mtime(base_dir, tid)),
        ("stage1", _find_stage1_mtime(base_dir, tid)),
        (
            "git",
            _collect_git_activity_mtimes(
                ws_root,
                now=now_f,
                excluded_dir=excluded_app_dir,
            ),
        ),
        ("transcript.jsonl", _safe_file_mtime(transcript_path) if transcript_path is not None else None),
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
                m = _SEAM_LINE_RE.search(non_fenced)
                if m:
                    raw_seam = m.group(1).strip()
        except (PermissionError, OSError):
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

    return succeeded_tids, None


def _monitor_active_tickets(
    base_dir: Path,
    ws_root: Path,
    in_progress_tids: list[str],
    spawned_convs: dict[str, str],
    active_started_at: dict[str, float],
    last_heartbeat_at: dict[str, float],
    *,
    now_mon: float,
    stall_timeout: float,
    heartbeat_interval: float,
    app_data_dir: Path | str | None,
    out: TextIO,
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
    waves_dispatched = 1 if spawned_convs else 0
    waves_completed = 0
    active_started_at: dict[str, float] = {}
    last_heartbeat_at: dict[str, float] = {}
    pending_quiescence: set[str] = set(spawned_convs.keys())
    if spawned_convs:
        for tid in spawned_convs:
            active_started_at[tid] = loop_started_at
            last_heartbeat_at[tid] = loop_started_at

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

        for tracked_tid in list(active_started_at.keys()):
            if tracked_tid not in active_wait_set:
                active_started_at.pop(tracked_tid, None)
                last_heartbeat_at.pop(tracked_tid, None)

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
                pending_quiescence.add(tid)
            waves_dispatched += 1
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
            now_mon=now_mon,
            stall_timeout=stall_timeout,
            heartbeat_interval=heartbeat_interval,
            app_data_dir=app_data_dir,
            out=out,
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
