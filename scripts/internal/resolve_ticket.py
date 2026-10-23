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
    [RES-01] [RES-02] Atomically updates ticket status to resolved on disk and dispatches
    a ConnectRPC completion signal to the Command Center session anchor.
    Gracefully degrades if session.json is missing or the client fails.
    """
    if not ticket_ref or not str(ticket_ref).strip():
        return 1, "Error: ticket-id must be a non-empty string."

    if not commit_sha or not str(commit_sha).strip():
        return 1, "Error: commit-sha must be a non-empty string."

    clean_ref = str(ticket_ref).strip()
    clean_sha = str(commit_sha).strip()

    validator = ManifestValidator()

    # Determine base search directory
    if tracker_dir and str(tracker_dir).strip():
        search_dir = Path(tracker_dir).resolve()
    elif root_dir and str(root_dir).strip():
        search_dir = Path(root_dir).resolve()
    else:
        search_dir = Path.cwd().resolve()

    if not search_dir.exists():
        return 1, f"Error: Search directory does not exist: {search_dir}"

    # 1. Resolve ticket file path on disk
    try:
        ticket_path = validator.resolve_ticket_shorthand(search_dir, clean_ref)
    except FileNotFoundError as fnf_err:
        return 1, f"Error: Ticket '{clean_ref}' not found in {search_dir}: {fnf_err}"
    except Exception as exc:
        return 1, f"Error resolving ticket shorthand '{clean_ref}': {exc}"

    # Extract canonical 2-digit ticket id if numeric
    m = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", ticket_path.stem)
    canonical_id = f"{int(m.group(1)):02d}" if m else ticket_path.stem

    # 2. Persist Status: resolved on disk while preserving metadata formatting
    try:
        validator.update_ticket_status(ticket_path, "resolved")
    except Exception as exc:
        return 1, f"Error updating ticket status on disk for '{ticket_path}': {exc}"

    # 3. Locate session anchor (.scratch/<feature-slug>/session.json)
    issues_dir = ticket_path.parent
    feature_dir = issues_dir.parent if issues_dir.name == "issues" else issues_dir

    try:
        anchor_data = validator.read_session_anchor(feature_dir)
    except Exception as exc:
        anchor_data = None

    # [RES-02] Graceful degradation: Missing session anchor
    if not anchor_data:
        msg = (
            f"⚠️ Cross-conversation signal dispatch skipped: Session anchor (.scratch/{feature_dir.name}/session.json) not found.\n"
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

    # 4. Dispatch ConnectRPC completion signal
    success, dispatch_msg = validator.dispatch_completion_signal(
        tracker_dir_or_feature_dir=feature_dir,
        ticket_ref=canonical_id,
        commit_sha=clean_sha,
        summary=summary,
        client_path=client_path,
        timeout_seconds=timeout_seconds,
    )

    if success:
        # [RES-01] Successful dispatch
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

    if not args.ticket_id or not args.commit_sha:
        parser.print_usage(sys.stderr)
        sys.stderr.write("Error: Both <ticket-id> and <commit-sha> are required arguments.\n")
        return 1

    client_path_arg = Path(args.client_path) if args.client_path else None
    root_arg = Path(args.root) if args.root else None
    tracker_arg = Path(args.tracker_dir) if args.tracker_dir else None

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
