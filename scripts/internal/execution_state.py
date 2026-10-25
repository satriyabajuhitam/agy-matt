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


if __name__ == "__main__":
    main()
