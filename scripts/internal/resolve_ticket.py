#!/usr/bin/env python3
"""
scripts/internal/resolve_ticket.py
Core execution engine for Atomic Ticket Resolution and Auto-Healing Signal Dispatch.
Zero third-party dependencies; implements [RES-01] and [RES-02].
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Sequence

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
    )
except ImportError:
    try:
        from execution_state import (  # type: ignore[no-redef]
            STAGE_5_COMMIT_AND_RESOLVE,
            complete_execution_state,
            load_execution_state,
        )
    except ImportError:
        STAGE_5_COMMIT_AND_RESOLVE = "STAGE_5_COMMIT_AND_RESOLVE"
        load_execution_state = None  # type: ignore[assignment]
        complete_execution_state = None  # type: ignore[assignment]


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
def _record_verified_commit_in_anchor(
    validator: ManifestValidator,
    feature_dir: Path,
    clean_sha: str,
    active_phase: str | None = None,
) -> None:
    """
    [STATE-01] Records verified slice commit SHA and synchronizes phase in session.json.
    Non-fatal if anchor is absent or malformed.
    """
    try:
        anchor_file = validator._resolve_session_anchor_path(feature_dir)
        if not anchor_file or not anchor_file.is_file():
            return
        existing_anchor = validator.read_session_anchor(feature_dir)
        existing_commits: list[str] = []
        if existing_anchor and isinstance(existing_anchor.get("reviewedCommits"), list):
            existing_commits = list(existing_anchor.get("reviewedCommits"))
        needs_update = False
        if clean_sha and clean_sha not in existing_commits:
            existing_commits.append(clean_sha)
            needs_update = True
        if active_phase is not None and (not existing_anchor or existing_anchor.get("activePhase") != active_phase):
            needs_update = True
        if needs_update:
            validator.update_session_anchor(
                feature_dir,
                active_phase=active_phase,
                reviewed_commits=existing_commits,
            )
    except (OSError, json.JSONDecodeError, ValueError):
        pass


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
                    state_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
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


def format_dag_completion_notice(dag_complete: bool) -> str:
    """Returns downstream review phase guidance when the entire DAG is complete."""
    if not dag_complete:
        return ""
    return (
        "\n🎉 All tickets in the feature DAG are resolved (100% complete)!\n\n"
        "Next Steps:\n"
        "Proceed directly to downstream review phases:\n"
        "  /code-review\n"
        "  /pr"
    )


def format_ticket_resolved_signal(
    ticket_id: str,
    commit_sha: str,
    branch: str,
    dag_complete: bool,
    summary: str = "",
) -> str:
    """
    [SIG-01] Formats cross-conversation ticket completion notification strictly
    as a standardized Key-Value block starting with header 'TICKET_RESOLVED_SIGNAL'.
    Guarantees deterministic line-by-line parsing for Command Center automation.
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

    # Normalize ticket ID: strip extension and coerce numeric prefixes to canonical 2-digit format
    id_without_ext = raw_id[:-3].strip() if raw_id.lower().endswith(".md") else raw_id
    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})(?:-.*)?$", id_without_ext, re.IGNORECASE)
    if m:
        clean_id = f"{int(m.group(1)):02d}"
    else:
        if id_without_ext.startswith("#"):
            clean_id = id_without_ext[1:].strip()
        elif id_without_ext.lower().startswith("ticket-"):
            clean_id = id_without_ext[7:].strip()
        elif id_without_ext.lower().startswith("issue-"):
            clean_id = id_without_ext[6:].strip()
        else:
            clean_id = id_without_ext

    # Collapse internal whitespace into single-line tokens to prevent Key-Value line corruption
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
    [DISC-02] Formats Tier 3 conspicuous boxed manual report banner
    when cross-conversation signal dispatch and structural discovery fail.
    """
    border = "=" * 80
    return (
        f"{border}\n"
        f"⚠️  Cross-conversation signal dispatch unreachable.\n"
        f"Return to Command Center and paste:\n"
        f"Ticket {ticket_id} completed (commit: {commit_sha})\n"
        f"{border}"
    )


def find_agentapi_client(
    client_path_arg: str | Path | None = None,
) -> Path | None:
    """
    [DISC-01] Resolves the location of agentapi_client.py using a 3-tier cascade:
      Tier 1: Explicit CLI option / parameter (--client-path) if provided and exists
      Tier 2: AGENTAPI_CLIENT_PATH environment variable if set and exists
      Tier 3: Path.home() / ".gemini/config/skills/agentapi-orchestration/scripts/agentapi_client.py" if exists
    Returns resolved Path if found; None if all tiers fail to locate an existing binary.
    """
    return ManifestValidator.find_agentapi_client(client_path_arg)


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
) -> ResolutionResult:
    """
    [RES-01] [RES-02] [SIG-01] [GUARD-01] [WAKE-01] [DISC-01] [DISC-02] Atomically updates ticket status to resolved
    on disk and dispatches a ConnectRPC completion signal to the Command Center session anchor.
    Features 3-Tier Structural Discovery Cascade and Conspicuous Manual Banner fallback.
    """
    if not ticket_ref or not str(ticket_ref).strip():
        return ResolutionResult(1, "Error: ticket-id must be a non-empty string.")

    clean_ref = str(ticket_ref).strip()
    clean_sha = str(commit_sha).strip()

    # Reject placeholder, undefined, empty, or whitespace-corrupted commit references before disk mutation
    if not clean_sha or clean_sha.lower() in ("none", "null", "undefined") or re.search(r"\s", clean_sha):
        return ResolutionResult(1, f"Error: Invalid commit-sha '{commit_sha}'. A valid non-empty git commit SHA or reference is required.")

    validator = ManifestValidator()

    if tracker_dir and str(tracker_dir).strip():
        search_dir = Path(tracker_dir).resolve()
    elif root_dir and str(root_dir).strip():
        search_dir = Path(root_dir).resolve()
    else:
        # Fall back to REPO_ROOT when current directory does not house tracker artifacts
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
    anchor_data: dict[str, Any] | None = None
    try:
        anchor_data = validator.read_session_anchor(feature_dir)
    except Exception:
        anchor_data = None

    existing_commits: list[str] = []
    if anchor_data and isinstance(anchor_data.get("reviewedCommits"), list):
        existing_commits = [str(c).strip() for c in anchor_data.get("reviewedCommits", [])]

    is_commit_recorded = (
        clean_sha in existing_commits
        or any(
            (len(c) >= 7 and len(clean_sha) >= 7 and (clean_sha.startswith(c) or c.startswith(clean_sha)))
            for c in existing_commits
        )
    )

    if is_commit_recorded:
        dag_complete = is_dag_completed(issues_dir, validator=validator)
        _record_verified_commit_in_anchor(
            validator,
            feature_dir,
            clean_sha,
            active_phase="code-review" if dag_complete else None,
        )
        completion_extra = format_dag_completion_notice(dag_complete)
        idemp_msg = (
            f"ℹ️ Commit '{clean_sha}' for ticket '{canonical_id}' is already recorded in session anchor (already marked resolved).\n"
            f"ConnectRPC completion signal dispatch skipped (idempotent).{completion_extra}"
        )
        _mark_execution_state_completed(state_dir)
        return ResolutionResult(0, idemp_msg, dispatched=False, suppressed=True)

    try:
        validator.update_ticket_status(ticket_path, "resolved")
    except Exception as exc:
        return ResolutionResult(1, f"Error updating ticket status on disk for '{ticket_path}': {exc}")

    dag_complete = is_dag_completed(issues_dir, validator=validator)
    _record_verified_commit_in_anchor(
        validator,
        feature_dir,
        clean_sha,
        active_phase="code-review" if dag_complete else None,
    )

    anchor_file = validator._resolve_session_anchor_path(feature_dir)
    anchor_exists = anchor_file is not None and anchor_file.is_file()
    anchor_err: str | None = None
    try:
        anchor_data = validator.read_session_anchor(feature_dir)
    except Exception as exc:
        anchor_data = None
        anchor_err = str(exc)

    target_cid = str(anchor_data.get("commandCenterConversationId") or "").strip() if anchor_data else ""

    # [DISC-01] [DISC-02] Structural Discovery when target_cid is missing from session.json
    if not target_cid:
        discovered_cid = validator.discover_command_center(
            feature_dir=feature_dir,
            workspace_root=search_dir,
            app_data_dir=app_data_dir,
        )
        if discovered_cid:
            try:
                validator.persist_session_anchor(feature_dir, conversation_id=discovered_cid)
            except Exception:
                pass
            target_cid = discovered_cid
        else:
            banner = format_manual_report_banner(canonical_id, clean_sha)
            reason = (
                f"Session anchor ({anchor_file}) is malformed or invalid: {anchor_err}"
                if anchor_exists and anchor_err
                else f"Session anchor (.scratch/{feature_dir.name}/session.json) missing commandCenterConversationId"
            )
            msg = (
                f"{banner}\n"
                f"⚠️ Cross-conversation signal dispatch skipped: {reason}.\n"
                f"Ticket '{canonical_id}' is safely committed (commit: '{clean_sha}') and resolved on disk.\n"
                f"Please return to your Command Center session (/to-tickets) and report completion manually:\n"
                f"  Ticket {canonical_id} completed"
            )
            _mark_execution_state_completed(state_dir)
            return ResolutionResult(0, msg, dispatched=False, suppressed=True)

    current_cid = (
        str(current_conversation_id).strip()
        if current_conversation_id is not None
        else os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
    )

    # [GUARD-01] Self-Conversation Guard: Single-Tab ConnectRPC Bypass
    # When target_conv_id matches current_conv_id, bypass ConnectRPC invocation to avoid
    # self-injecting external turns into the active session while recording commits on disk locally.
    if target_cid and current_cid and target_cid == current_cid:
        completion_extra = format_dag_completion_notice(dag_complete)
        msg = (
            f"ℹ️ Single-tab execution detected (commandCenterConversationId matches current session: '{target_cid}').\n"
            f"ConnectRPC completion signal dispatch bypassed.\n"
            f"Ticket '{canonical_id}' is safely committed (commit: '{clean_sha}') and resolved on disk.{completion_extra}"
        )
        _mark_execution_state_completed(state_dir)
        return ResolutionResult(0, msg, dispatched=False, suppressed=True)

    signal_summary = summary or (f"Ticket {canonical_id} has been resolved and committed (commit: {clean_sha}). Status: resolved.")

    active_branch = (
        (str(branch).strip() if branch else "")
        or validator._detect_active_branch(feature_dir)
        or validator._detect_active_branch(search_dir)
        or validator._detect_active_branch(REPO_ROOT)
        or validator._detect_active_branch(Path.cwd())
        or ""
    )

    if not active_branch:
        try:
            cwd_target = feature_dir if feature_dir.is_dir() else feature_dir.parent
            res = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True,
                text=True,
                timeout=2.0,
                cwd=str(cwd_target),
            )
            if res.returncode == 0 and res.stdout.strip() and res.stdout.strip() != "HEAD":
                active_branch = res.stdout.strip()
        except (subprocess.SubprocessError, OSError):
            pass

    signal_payload = format_ticket_resolved_signal(
        ticket_id=canonical_id,
        commit_sha=clean_sha,
        branch=active_branch,
        dag_complete=dag_complete,
        summary=signal_summary,
    )

    discovered_client = find_agentapi_client(client_path)
    effective_client = discovered_client or client_path

    success, dispatch_msg = validator.dispatch_completion_signal(
        tracker_dir_or_feature_dir=feature_dir,
        ticket_ref=canonical_id,
        commit_sha=clean_sha,
        summary=signal_summary,
        client_path=effective_client,
        timeout_seconds=timeout_seconds,
        payload=signal_payload,
    )

    # [DISC-01] [DISC-02] Handle HTTP 404 / trajectory not found via Structural Discovery Cascade
    if not success:
        is_not_found = any(marker in dispatch_msg.lower() for marker in ["404", "not found", "trajectory not found", "notfound"])
        if is_not_found:
            discovered_cid = validator.discover_command_center(
                feature_dir=feature_dir,
                workspace_root=search_dir,
                app_data_dir=app_data_dir,
            )
            if discovered_cid and discovered_cid != target_cid:
                try:
                    validator.persist_session_anchor(feature_dir, conversation_id=discovered_cid)
                except Exception:
                    pass
                target_cid = discovered_cid
                success, dispatch_msg = validator.dispatch_completion_signal(
                    tracker_dir_or_feature_dir=feature_dir,
                    ticket_ref=canonical_id,
                    commit_sha=clean_sha,
                    summary=signal_summary,
                    client_path=effective_client,
                    timeout_seconds=timeout_seconds,
                    payload=signal_payload,
                )

    completion_extra = format_dag_completion_notice(dag_complete)

    if success:
        # [SIG-01] [WAKE-01] Successful dispatch to Command Center
        confirm_msg = (
            f"✅ Ticket '{canonical_id}' marked resolved on disk (commit: '{clean_sha}').\n"
            f"Completion signal successfully dispatched to Command Center ({target_cid}).{completion_extra}"
        )
        _mark_execution_state_completed(state_dir)
        return ResolutionResult(0, confirm_msg, dispatched=True, suppressed=False)
    else:
        # [RES-02] [DISC-02] Graceful degradation: Client error, unreachable server, non-zero exit code
        banner = format_manual_report_banner(canonical_id, clean_sha)
        fallback_msg = (
            f"{banner}\n"
            f"⚠️ Cross-conversation signal dispatch unreachable or failed: {dispatch_msg}\n"
            f"Ticket '{canonical_id}' is safely committed (commit: '{clean_sha}') and resolved on disk.\n"
            f"Please return to your Command Center session (/to-tickets) and report completion manually:\n"
            f"  Ticket {canonical_id} completed{completion_extra}"
        )
        _mark_execution_state_completed(state_dir)
        return ResolutionResult(0, fallback_msg, dispatched=False, suppressed=False)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="resolve-ticket.sh",
        description="Atomic Ticket Resolution CLI Helper & Auto-Healing Signal Dispatch",
    )
    parser.add_argument("ticket_id", nargs="?", default="", help="Ticket identifier (e.g. '01', '#01', '01-name.md')")
    parser.add_argument("commit_sha", nargs="?", default="", help="Git commit SHA of the verified slice")
    parser.add_argument("--summary", default="", help="Optional summary of completed work")
    parser.add_argument("--branch", default="", help="Active git branch (auto-detected if omitted)")
    parser.add_argument("--root", default="", help="Repository or workspace root directory")
    parser.add_argument("--tracker-dir", default="", help="Explicit path to issues tracker directory")
    parser.add_argument("--client-path", default="", help="Path to agentapi_client.py executable")
    parser.add_argument("--timeout", type=float, default=15.0, help="ConnectRPC dispatch timeout in seconds")
    parser.add_argument("--current-conversation-id", default=None, help="Current active conversation ID for self-guard evaluation")
    parser.add_argument("--app-data-dir", default=None, help="Custom app data directory for brain artifacts and sqlite index")
    parser.add_argument("--check-dag-only", action="store_true", help="Inspect DAG completion status without resolving")

    args = parser.parse_args(argv)

    validator = ManifestValidator()
    client_path_arg = Path(args.client_path) if args.client_path else None
    root_arg = Path(args.root) if args.root else None
    tracker_arg = Path(args.tracker_dir) if args.tracker_dir else None
    app_data_dir_arg = Path(args.app_data_dir) if args.app_data_dir else None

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

    if not args.ticket_id or not args.commit_sha:
        parser.print_usage(sys.stderr)
        sys.stderr.write("Error: Both <ticket-id> and <commit-sha> are required arguments.\n")
        return 1

    exit_code, output_msg = resolve_ticket_atomic(
        ticket_ref=args.ticket_id,
        commit_sha=args.commit_sha,
        root_dir=root_arg,
        tracker_dir=tracker_arg,
        client_path=client_path_arg,
        timeout_seconds=args.timeout,
        summary=args.summary,
        branch=args.branch,
        current_conversation_id=args.current_conversation_id,
        app_data_dir=app_data_dir_arg,
    )

    if exit_code == 0:
        sys.stdout.write(output_msg + "\n")
    else:
        sys.stderr.write(output_msg + "\n")

    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
