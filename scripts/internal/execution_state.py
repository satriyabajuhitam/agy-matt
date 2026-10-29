#!/usr/bin/env python3
"""
scripts/internal/execution_state.py
Zero-dependency Ticket Execution State Machine engine for Track 28 ([STATE-01], [STATE-02]).

Manages persistent stage progression within .scratch/<feature-slug>/execution-state.json:
STAGE_1_PREFLIGHT -> STAGE_2_BUILDER -> STAGE_3_ADAPTIVE_REVIEW -> STAGE_4_DOUBLE_VERIFY -> STAGE_5_COMMIT_AND_RESOLVE
"""

import argparse
import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Dict, Optional


STAGE_1_PREFLIGHT = "STAGE_1_PREFLIGHT"
STAGE_2_BUILDER = "STAGE_2_BUILDER"
STAGE_3_ADAPTIVE_REVIEW = "STAGE_3_ADAPTIVE_REVIEW"
STAGE_4_DOUBLE_VERIFY = "STAGE_4_DOUBLE_VERIFY"
STAGE_5_COMMIT_AND_RESOLVE = "STAGE_5_COMMIT_AND_RESOLVE"

VALID_STAGES = (
    STAGE_1_PREFLIGHT,
    STAGE_2_BUILDER,
    STAGE_3_ADAPTIVE_REVIEW,
    STAGE_4_DOUBLE_VERIFY,
    STAGE_5_COMMIT_AND_RESOLVE,
)

DEFAULT_STAGE_STATUSES = {
    "1_preflight": "COMPLETED",
    "2_builder": "IN_PROGRESS",
    "3_adaptive_review": "PENDING",
    "4_double_verification": "PENDING",
    "5_commit_and_resolve": "PENDING",
}


def _get_utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def init_execution_state(scratch_dir: Path | str, ticket_id: str) -> Dict[str, Any]:
    """Initialize persistent execution state file on Turn 1 prior to subagent dispatch."""
    scratch_path = Path(scratch_dir).resolve()
    scratch_path.mkdir(parents=True, exist_ok=True)
    state_file = scratch_path / "execution-state.json"

    state_data: Dict[str, Any] = {
        "ticketId": str(ticket_id).strip(),
        "activeStage": STAGE_2_BUILDER,
        "stages": dict(DEFAULT_STAGE_STATUSES),
        "updatedAt": _get_utc_now_iso(),
    }

    temp_file = scratch_path / "execution-state.json.tmp"
    temp_file.write_text(json.dumps(state_data, indent=2) + "\n", encoding="utf-8")
    os.replace(temp_file, state_file)
    return state_data


def load_execution_state(scratch_dir: Path | str) -> Optional[Dict[str, Any]]:
    """Read and deserialize execution-state.json if present on disk."""
    state_file = Path(scratch_dir).resolve() / "execution-state.json"
    if not state_file.is_file():
        return None
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (json.JSONDecodeError, OSError):
        return None
    return None


def transition_execution_state(
    scratch_dir: Path | str,
    next_stage: str,
    stage_updates: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Transition state machine to next active stage and update stage statuses."""
    scratch_path = Path(scratch_dir).resolve()
    state_file = scratch_path / "execution-state.json"
    current_state = load_execution_state(scratch_path)
    if not current_state:
        raise FileNotFoundError(f"execution-state.json not found in {scratch_path}")

    current_state["activeStage"] = next_stage
    stages = current_state.setdefault("stages", {})

    if next_stage == STAGE_3_ADAPTIVE_REVIEW:
        stages["2_builder"] = "COMPLETED"
        if stages.get("3_adaptive_review") == "PENDING":
            stages["3_adaptive_review"] = "IN_PROGRESS"
    elif next_stage == STAGE_4_DOUBLE_VERIFY:
        if stages.get("3_adaptive_review") in ("PENDING", "IN_PROGRESS"):
            stages["3_adaptive_review"] = "COMPLETED"
        stages["4_double_verification"] = "IN_PROGRESS"
    elif next_stage == STAGE_5_COMMIT_AND_RESOLVE:
        stages["4_double_verification"] = "COMPLETED"
        stages["5_commit_and_resolve"] = "IN_PROGRESS"

    if stage_updates:
        stages.update(stage_updates)

    current_state["updatedAt"] = _get_utc_now_iso()

    temp_file = scratch_path / "execution-state.json.tmp"
    temp_file.write_text(json.dumps(current_state, indent=2) + "\n", encoding="utf-8")
    os.replace(temp_file, state_file)
    return current_state


def complete_execution_state(
    scratch_dir: Path | str,
    require_stage_5: bool = True,
) -> Dict[str, Any]:
    """[RUN-02] Marks 5_commit_and_resolve as COMPLETED and preserves the completed execution record for auditability."""
    scratch_path = Path(scratch_dir).resolve()
    state_file = scratch_path / "execution-state.json"
    current_state = load_execution_state(scratch_path)
    if not current_state:
        raise FileNotFoundError(f"execution-state.json not found in {scratch_path}")

    active_stage = str(current_state.get("activeStage") or "").strip()
    if require_stage_5 and active_stage != STAGE_5_COMMIT_AND_RESOLVE:
        raise ValueError(
            f"Cannot complete execution state: activeStage is '{active_stage}', expected '{STAGE_5_COMMIT_AND_RESOLVE}' [RUN-02]"
        )

    stages = current_state.setdefault("stages", {})
    stages["5_commit_and_resolve"] = "COMPLETED"
    current_state["updatedAt"] = _get_utc_now_iso()

    temp_file = scratch_path / "execution-state.json.tmp"
    temp_file.write_text(json.dumps(current_state, indent=2) + "\n", encoding="utf-8")
    os.replace(temp_file, state_file)
    return current_state


def init_guarded_pipeline(
    scratch_dir: Path | str,
    git_root: Optional[Path | str] = None,
    allow_dirty: bool = False,
) -> tuple[bool, Dict[str, Any], list[str]]:
    """
    Validates active Command Center task graph existence, checks working tree hygiene,
    and initializes the guarded autonomous pipeline recording executionMode: 'guarded-pipeline'.
    Implements [INGEST-01], [INGEST-02], and [ERR-INGEST-01] per ADR 0036.
    """
    scratch_path = Path(scratch_dir).resolve()
    feature_slug = scratch_path.name

    root_to_check: Optional[Path] = Path(git_root).resolve() if git_root else None
    if not root_to_check:
        cur = scratch_path
        while cur != cur.parent:
            if (cur / ".git").exists():
                root_to_check = cur
                break
            cur = cur.parent

    # Enforce preflight working tree hygiene gate unless explicitly bypassed
    if not allow_dirty and root_to_check and (root_to_check / ".git").exists():
        try:
            status_res = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=root_to_check,
                capture_output=True,
                text=True,
                check=False,
            )
            if status_res.returncode == 0 and status_res.stdout.strip():
                return (
                    False,
                    {},
                    [
                        "[INGEST-02] Dirty git working tree detected: uncommitted changes are present in the workspace. "
                        "Commit or stash uncommitted changes before launching the guarded autonomous pipeline."
                    ],
                )
        except OSError:
            pass

    issues_dir = scratch_path / "issues"
    if not issues_dir.is_dir():
        return (
            False,
            {},
            [
                f"[INGEST-02] No active task graph or issues directory found in '{scratch_path}'. "
                "Direct execution on uninspected specifications is barred. "
                "Run /to-tickets first to deconstruct the specification into tickets before launching /implement-spec."
            ],
        )

    valid, session_data, diags = validate_session_anchor(scratch_path)
    if not valid:
        return False, {}, diags

    session_file = scratch_path / "session.json"
    feature_name = str(session_data.get("feature") or feature_slug).strip()
    integration_branch = f"feat/spec-{feature_name}"

    session_data["executionMode"] = "guarded-pipeline"
    session_data["integrationBranch"] = integration_branch
    session_data["updatedAt"] = _get_utc_now_iso()

    # Atomically persist updated session anchor
    temp_file = scratch_path / "session.json.tmp"
    temp_file.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")
    os.replace(temp_file, session_file)

    return (
        True,
        session_data,
        [f"[INGEST-01] Guarded pipeline initialized for '{feature_name}' on branch '{integration_branch}'."],
    )


def validate_session_anchor(
    scratch_dir_or_session_file: Path | str,
    task_graph_path: Optional[Path | str] = None,
) -> tuple[bool, Dict[str, Any], list[str]]:
    """
    Validates session anchor (.scratch/<feature-slug>/session.json) and
    task graph (.scratch/<feature-slug>/task-graph.md) schema integrity.
    Implements [ERR-INGEST-01] per ADR 0036 and Track 40 Guarded Pipeline.
    """
    target = Path(scratch_dir_or_session_file).resolve()
    if target.is_file() and target.name == "session.json":
        session_file = target
        scratch_path = target.parent
    elif target.is_dir():
        scratch_path = target
        session_file = scratch_path / "session.json"
    else:
        if target.name == "session.json":
            session_file = target
            scratch_path = target.parent
        else:
            scratch_path = target
            session_file = scratch_path / "session.json"

    if task_graph_path:
        task_graph_file = Path(task_graph_path).resolve()
    else:
        task_graph_file = scratch_path / "task-graph.md"

    if not session_file.is_file():
        return (
            False,
            {},
            [
                f"[INGEST-02] Missing session anchor '{session_file}'. "
                "Run /to-tickets first to initialize the Command Center session."
            ],
        )

    try:
        raw_content = session_file.read_text(encoding="utf-8")
    except OSError as exc:
        return (
            False,
            {},
            [
                f"[ERR-INGEST-01] Corrupted session anchor in '{session_file}': {exc}. Aborting execution."
            ],
        )

    if not raw_content.strip():
        return (
            False,
            {},
            [
                f"[ERR-INGEST-01] Malformed session anchor JSON in '{session_file}': file is empty. "
                "Schema validation diagnostic: empty session anchor file at line 1, column 1. Aborting execution."
            ],
        )

    try:
        session_data = json.loads(raw_content)
    except json.JSONDecodeError as exc:
        return (
            False,
            {},
            [
                f"[ERR-INGEST-01] Malformed session anchor JSON in '{session_file}' at line {exc.lineno}, column {exc.colno}: {exc.msg}. "
                f"Schema validation diagnostic: invalid JSON syntax pinpointed at line {exc.lineno}, column {exc.colno}. Aborting execution."
            ],
        )

    if not isinstance(session_data, dict):
        return (
            False,
            {},
            [
                f"[ERR-INGEST-01] Session anchor in '{session_file}' must be a JSON dictionary object, got {type(session_data).__name__}. "
                "Schema validation diagnostic: root is not an object. Aborting execution."
            ],
        )

    required_keys = ("feature", "createdAt")
    for req in required_keys:
        if req not in session_data:
            return (
                False,
                {},
                [
                    f"[ERR-INGEST-01] Malformed session anchor schema in '{session_file}': missing required key '{req}'. "
                    f"Schema validation diagnostic: required anchor field '{req}' omitted. Aborting execution."
                ],
            )
        val = session_data[req]
        if not isinstance(val, str) or not val.strip():
            return (
                False,
                {},
                [
                    f"[ERR-INGEST-01] Malformed session anchor schema in '{session_file}': field '{req}' must be a non-empty string. "
                    f"Schema validation diagnostic: required anchor field '{req}' is empty or invalid. Aborting execution."
                ],
            )

    if "commandCenterConversationId" in session_data:
        return (
            False,
            {},
            [
                f"[ERR-INGEST-01] Malformed session anchor schema in '{session_file}': legacy key 'commandCenterConversationId' is forbidden. "
                "Schema validation diagnostic: obsolete ConnectRPC signaling key present per ADR 0036. Aborting execution."
            ],
        )

    if not task_graph_file.is_file():
        return (
            False,
            {},
            [
                f"[INGEST-02] No active task graph found at '{task_graph_file}'. "
                "Direct execution on uninspected specifications is barred. "
                "Run /to-tickets first to deconstruct the specification into tickets before launching /implement-spec."
            ],
        )

    try:
        tg_content = task_graph_file.read_text(encoding="utf-8")
    except OSError as exc:
        return (
            False,
            {},
            [
                f"[ERR-INGEST-01] Corrupted task graph in '{task_graph_file}': {exc}. Aborting execution."
            ],
        )

    if not tg_content.strip():
        return (
            False,
            {},
            [
                f"[ERR-INGEST-01] Corrupted task graph in '{task_graph_file}': file is empty. "
                "Schema validation diagnostic: empty task graph at line 1. Aborting execution."
            ],
        )

    lines = tg_content.splitlines()
    in_fence = False
    fence_start_line: Optional[int] = None
    fence_pattern = ""
    mermaid_block_lines: list[tuple[int, str]] = []
    in_mermaid = False

    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            m = re.match(r"^(`{3,})", stripped)
            if m:
                backticks = m.group(1)
                tag = stripped[len(backticks):].strip().lower()
                if not in_fence:
                    in_fence = True
                    fence_start_line = idx
                    fence_pattern = backticks
                    if tag == "mermaid":
                        in_mermaid = True
                        mermaid_block_lines = []
                elif stripped.startswith(fence_pattern):
                    in_fence = False
                    fence_start_line = None
                    if in_mermaid:
                        in_mermaid = False
                        non_empty_m_lines = [l.strip() for _, l in mermaid_block_lines if l.strip()]
                        if not non_empty_m_lines:
                            return (
                                False,
                                {},
                                [
                                    f"[ERR-INGEST-01] Corrupted task graph in '{task_graph_file}': empty mermaid diagram block. "
                                    f"Schema validation diagnostic: mermaid block opened at line {idx - len(mermaid_block_lines) - 1} contains no diagram definition. Aborting execution."
                                ],
                            )
        elif in_mermaid:
            mermaid_block_lines.append((idx, line))

    if in_fence and fence_start_line is not None:
        return (
            False,
            {},
            [
                f"[ERR-INGEST-01] Corrupted task graph in '{task_graph_file}' at line {fence_start_line}: unclosed code fence block. "
                f"Schema validation diagnostic: unclosed markdown code fence opened at line {fence_start_line} without terminating fence. Aborting execution."
            ],
        )

    return True, session_data, [f"[INGEST-01] Session anchor and task graph verified in '{scratch_path}'."]



def main() -> None:
    parser = argparse.ArgumentParser(description="Ticket Execution State Machine Helper")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Initialize execution-state.json")
    init_parser.add_argument("scratch_dir", help="Path to feature scratch directory")
    init_parser.add_argument("ticket_id", help="Ticket ID (e.g. 02)")

    trans_parser = subparsers.add_parser("transition", help="Transition activeStage")
    trans_parser.add_argument("scratch_dir", help="Path to feature scratch directory")
    trans_parser.add_argument("next_stage", choices=VALID_STAGES, help="Target active stage")

    complete_parser = subparsers.add_parser("complete", help="Mark 5_commit_and_resolve as COMPLETED")
    complete_parser.add_argument("scratch_dir", help="Path to feature scratch directory")

    show_parser = subparsers.add_parser("show", help="Display current execution state")
    show_parser.add_argument("scratch_dir", help="Path to feature scratch directory")

    ingest_parser = subparsers.add_parser("ingest", help="Ingest session and initialize guarded pipeline")
    ingest_parser.add_argument("scratch_dir", help="Path to feature scratch directory")
    ingest_parser.add_argument("--allow-dirty", action="store_true", help="Allow dirty working tree")

    validate_parser = subparsers.add_parser("validate", help="Validate session anchor and task graph schema")
    validate_parser.add_argument("scratch_dir", help="Path to feature scratch directory")

    args = parser.parse_args()

    if args.command == "init":
        state = init_execution_state(args.scratch_dir, args.ticket_id)
        print(json.dumps(state, indent=2))
    elif args.command == "transition":
        state = transition_execution_state(args.scratch_dir, args.next_stage)
        print(json.dumps(state, indent=2))
    elif args.command == "complete":
        state = complete_execution_state(args.scratch_dir)
        print(json.dumps(state, indent=2))
    elif args.command == "show":
        state = load_execution_state(args.scratch_dir)
        if not state:
            sys.exit(1)
        print(json.dumps(state, indent=2))
    elif args.command == "ingest":
        success, state, diag = init_guarded_pipeline(args.scratch_dir, allow_dirty=args.allow_dirty)
        if not success:
            for d in diag:
                print(d, file=sys.stderr)
            sys.exit(1)
        print(json.dumps(state, indent=2))
    elif args.command == "validate":
        success, state, diag = validate_session_anchor(args.scratch_dir)
        if not success:
            for d in diag:
                print(d, file=sys.stderr)
            sys.exit(1)
        print(json.dumps(state, indent=2))


if __name__ == "__main__":
    main()

