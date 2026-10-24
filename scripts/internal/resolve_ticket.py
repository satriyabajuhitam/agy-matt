#!/usr/bin/env python3
"""
scripts/internal/resolve_ticket.py
Core execution engine for Atomic Ticket Resolution and Auto-Healing Signal Dispatch.
Zero third-party dependencies; implements [RES-01] and [RES-02].
"""

from __future__ import annotations

import argparse
import os
import re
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


def is_dag_completed(
    tracker_dir_or_feature_dir: Path | str,
    validator: ManifestValidator | None = None,
) -> bool:
    """
    [SUPP-01] Evaluates whether all tickets in the target tracker directory or feature DAG
    have reached 'Status: resolved'. Returns True if at least one ticket exists and all
    tickets are resolved; returns False if unresolved tickets remain or no tickets exist.
    """
    v = validator or ManifestValidator()
    base_path = Path(tracker_dir_or_feature_dir).resolve()
    tickets = v.scan_tickets_from_tracker(base_path)

    if not tickets:
        scratch_dir = base_path / ".scratch" if (base_path / ".scratch").is_dir() else (base_path if base_path.name == ".scratch" else None)
        if scratch_dir and scratch_dir.is_dir():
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

    return len(tickets) > 0 and all(
        v._is_status_resolved(t.get("status", "")) for t in tickets
    )


def resolve_ticket_atomic(
    ticket_ref: str,
    commit_sha: str,
    root_dir: Path | str | None = None,
    tracker_dir: Path | str | None = None,
    client_path: Path | str | None = None,
    timeout_seconds: float = 15.0,
    summary: str = "",
) -> tuple[int, str]:
    """
    [RES-01] [RES-02] [SUPP-01] [SIG-01] Atomically updates ticket status to resolved
    on disk and dispatches a ConnectRPC completion signal to the Command Center session anchor
    only when unresolved downstream tickets remain in the feature DAG.
    Suppresses ConnectRPC dispatch when all tickets in the DAG reach resolution.
    Gracefully degrades if session.json is missing or the client fails.
    """
    if not ticket_ref or not str(ticket_ref).strip():
        return 1, "Error: ticket-id must be a non-empty string."

    clean_ref = str(ticket_ref).strip()
    clean_sha = str(commit_sha).strip()

    # Reject placeholder, undefined, empty, or whitespace-corrupted commit references before disk mutation
    if not clean_sha or clean_sha.lower() in ("none", "null", "undefined") or re.search(r"\s", clean_sha):
        return 1, f"Error: Invalid commit-sha '{commit_sha}'. A valid non-empty git commit SHA or reference is required."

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
        return 1, f"Error: Search directory does not exist: {search_dir}"

    try:
        ticket_path = validator.resolve_ticket_shorthand(search_dir, clean_ref)
    except FileNotFoundError as fnf_err:
        return 1, f"Error: Ticket '{clean_ref}' not found in {search_dir}: {fnf_err}"
    except Exception as exc:
        return 1, f"Error resolving ticket shorthand '{clean_ref}': {exc}"

    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", ticket_path.stem)
    canonical_id = f"{int(m.group(1)):02d}" if m else ticket_path.stem

    # [IDEMP-01] Stage-Gated Single-Dispatch Idempotency Guard:
    # Inspect current on-disk ticket status before modifying ticket or dispatching signals.
    # If the ticket is already marked with 'Status: resolved' on disk, skip ConnectRPC
    # completion signal dispatch, output an idempotent confirmation message, and exit with code 0.
    current_status = ""
    try:
        current_content = ticket_path.read_text(encoding="utf-8")
        current_status = validator._extract_ticket_status_from_text(current_content)
    except OSError:
        pass

    if validator._is_status_resolved(current_status):
        issues_dir = ticket_path.parent
        feature_dir = issues_dir.parent if issues_dir.name == "issues" else issues_dir
        dag_complete = is_dag_completed(issues_dir, validator=validator)
        try:
            anchor_file = validator._resolve_session_anchor_path(feature_dir)
            if anchor_file and anchor_file.is_file():
                existing_anchor = validator.read_session_anchor(feature_dir)
                existing_commits: list[str] = []
                if existing_anchor and isinstance(existing_anchor.get("reviewedCommits"), list):
                    existing_commits = list(existing_anchor.get("reviewedCommits"))
                needs_update = False
                if clean_sha and clean_sha not in existing_commits:
                    existing_commits.append(clean_sha)
                    needs_update = True
                target_phase = "code-review" if dag_complete else None
                if dag_complete and existing_anchor.get("activePhase") != "code-review":
                    needs_update = True
                if needs_update:
                    validator.update_session_anchor(
                        feature_dir,
                        active_phase=target_phase,
                        reviewed_commits=existing_commits,
                    )
        except Exception:
            # Session anchor might be absent or malformed in isolated runs; non-fatal for idempotent skip
            pass

        completion_extra = "\n🎉 All tickets in the feature DAG are resolved (100% complete)!" if dag_complete else ""
        idemp_msg = (
            f"ℹ️ Ticket '{canonical_id}' is already marked resolved on disk (commit: '{clean_sha}').\n"
            f"ConnectRPC completion signal dispatch skipped (idempotent).{completion_extra}"
        )
        return 0, idemp_msg

    try:
        validator.update_ticket_status(ticket_path, "resolved")
    except Exception as exc:
        return 1, f"Error updating ticket status on disk for '{ticket_path}': {exc}"

    issues_dir = ticket_path.parent
    feature_dir = issues_dir.parent if issues_dir.name == "issues" else issues_dir

    # [SUPP-01] Last-Ticket Signal Suppression Invariant:
    # Inspect DAG completion immediately after updating ticket status on disk.
    # When zero uncompleted tickets remain in the DAG, autonomously suppress
    # ConnectRPC signal dispatch without waking the dormant Command Center.
    if is_dag_completed(issues_dir, validator=validator):
        try:
            anchor_file = validator._resolve_session_anchor_path(feature_dir)
            if anchor_file and anchor_file.is_file():
                existing_anchor = validator.read_session_anchor(feature_dir)
                existing_commits: list[str] = []
                if existing_anchor and isinstance(existing_anchor.get("reviewedCommits"), list):
                    existing_commits = list(existing_anchor.get("reviewedCommits"))
                if clean_sha and clean_sha not in existing_commits:
                    existing_commits.append(clean_sha)
                validator.update_session_anchor(
                    feature_dir,
                    active_phase="code-review",
                    reviewed_commits=existing_commits,
                )
        except Exception:
            pass

        summary_msg = (
            f"✅ Ticket '{canonical_id}' marked resolved on disk (commit: '{clean_sha}').\n"
            f"🎉 All tickets in the feature DAG are resolved (100% complete)!\n"
            f"ConnectRPC signal dispatch suppressed (Command Center preserved in dormant state).\n\n"
            f"Next Steps:\n"
            f"Proceed directly to downstream review phases:\n"
            f"  /code-review\n"
            f"  /pr"
        )
        return 0, summary_msg

    anchor_file = validator._resolve_session_anchor_path(feature_dir)
    anchor_exists = anchor_file is not None and anchor_file.is_file()
    anchor_err: str | None = None
    try:
        anchor_data = validator.read_session_anchor(feature_dir)
    except Exception as exc:
        anchor_data = None
        anchor_err = str(exc)

    # Accumulate verified commit SHA into session anchor for intermediate tickets
    if anchor_exists and anchor_data:
        try:
            mid_commits: list[str] = []
            if isinstance(anchor_data.get("reviewedCommits"), list):
                mid_commits = list(anchor_data.get("reviewedCommits"))
            if clean_sha and clean_sha not in mid_commits:
                mid_commits.append(clean_sha)
                validator.update_session_anchor(
                    feature_dir,
                    reviewed_commits=mid_commits,
                )
        except Exception:
            pass

    # [RES-02] Graceful degradation: Missing or malformed session anchor
    if not anchor_data:
        reason = (
            f"Session anchor ({anchor_file}) is malformed or invalid: {anchor_err}"
            if anchor_exists and anchor_err
            else f"Session anchor (.scratch/{feature_dir.name}/session.json) not found"
        )
        msg = (
            f"⚠️ Cross-conversation signal dispatch skipped: {reason}.\n"
            f"Ticket '{canonical_id}' is safely committed (commit: '{clean_sha}') and resolved on disk.\n"
            f"Please return to your Command Center session (/to-tickets) and report completion manually:\n"
            f"  Ticket {canonical_id} completed"
        )
        return 0, msg

    target_cid = str(anchor_data.get("commandCenterConversationId") or "").strip()
    if not target_cid:
        msg = (
            f"⚠️ Cross-conversation signal dispatch skipped: Session anchor missing commandCenterConversationId.\n"
            f"Ticket '{canonical_id}' is safely committed (commit: '{clean_sha}') and resolved on disk.\n"
            f"Please return to your Command Center session (/to-tickets) and report completion manually:\n"
            f"  Ticket {canonical_id} completed"
        )
        return 0, msg

    signal_summary = summary or (f"Ticket {canonical_id} has been resolved and committed (commit: {clean_sha}). Status: resolved.")

    success, dispatch_msg = validator.dispatch_completion_signal(
        tracker_dir_or_feature_dir=feature_dir,
        ticket_ref=canonical_id,
        commit_sha=clean_sha,
        summary=signal_summary,
        client_path=client_path,
        timeout_seconds=timeout_seconds,
    )

    if success:
        # [SIG-01] Successful dispatch to Command Center
        confirm_msg = (
            f"✅ Ticket '{canonical_id}' marked resolved on disk (commit: '{clean_sha}').\n"
            f"Completion signal successfully dispatched to Command Center ({target_cid})."
        )
        return 0, confirm_msg
    else:
        # [RES-02] Graceful degradation: Client error, unreachable server, non-zero exit code
        fallback_msg = (
            f"⚠️ Cross-conversation signal dispatch unreachable or failed: {dispatch_msg}\n"
            f"Ticket '{canonical_id}' is safely committed (commit: '{clean_sha}') and resolved on disk.\n"
            f"Please return to your Command Center session (/to-tickets) and report completion manually:\n"
            f"  Ticket {canonical_id} completed"
        )
        return 0, fallback_msg


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="resolve-ticket.sh",
        description="Atomic Ticket Resolution CLI Helper & Auto-Healing Signal Dispatch",
    )
    parser.add_argument("ticket_id", nargs="?", default="", help="Ticket identifier (e.g. '01', '#01', '01-name.md')")
    parser.add_argument("commit_sha", nargs="?", default="", help="Git commit SHA of the verified slice")
    parser.add_argument("--summary", default="", help="Optional summary of completed work")
    parser.add_argument("--root", default="", help="Repository or workspace root directory")
    parser.add_argument("--tracker-dir", default="", help="Explicit path to issues tracker directory")
    parser.add_argument("--client-path", default="", help="Path to agentapi_client.py executable")
    parser.add_argument("--timeout", type=float, default=15.0, help="ConnectRPC dispatch timeout in seconds")
    parser.add_argument("--check-dag-only", action="store_true", help="Inspect DAG completion status without resolving")

    args = parser.parse_args(argv)

    validator = ManifestValidator()
    client_path_arg = Path(args.client_path) if args.client_path else None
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
    )

    if exit_code == 0:
        sys.stdout.write(output_msg + "\n")
    else:
        sys.stderr.write(output_msg + "\n")

    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
