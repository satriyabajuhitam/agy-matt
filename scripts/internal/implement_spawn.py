#!/usr/bin/env python3
"""
scripts/internal/implement_spawn.py
Core execution engine for Command Center Tab Spawner & One-Way Ticket Orchestration.
Zero third-party dependencies; implements [FOUNDATION-01], [FOUNDATION-02], [ING-01], [ING-02],
[GATE-01], [GATE-02], [CLAIM-01], [SPAWN-01], [SPAWN-02], [CONC-01], [CONC-02], and [FEED-01].
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence, TextIO

PLUGIN_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = PLUGIN_SCRIPTS_DIR.parent
REPO_ROOT = PLUGIN_ROOT

for _pin_dir in (str(PLUGIN_ROOT), str(PLUGIN_SCRIPTS_DIR)):
    if not sys.path or sys.path[0] != _pin_dir:
        if _pin_dir in sys.path:
            sys.path.remove(_pin_dir)
        sys.path.insert(0, _pin_dir)


def _pin_plugin_scripts_namespace() -> None:
    """
    Pin `scripts`, `scripts.internal`, and `agy_matt` package paths strictly to
    PLUGIN_SCRIPTS_DIR so a consumer workspace's `scripts/` can never shadow plugin runtime modules.
    """
    import types

    expected_scripts = str(PLUGIN_SCRIPTS_DIR.resolve())
    expected_internal = str((PLUGIN_SCRIPTS_DIR / "internal").resolve())
    expected_agy = str((PLUGIN_SCRIPTS_DIR / "agy_matt").resolve())

    existing_agy = sys.modules.get("agy_matt")
    if existing_agy is not None:
        agy_paths = [str(Path(p).resolve()) for p in getattr(existing_agy, "__path__", [])]
        if not agy_paths or agy_paths[0] != expected_agy:
            for mod_name in list(sys.modules):
                if mod_name == "agy_matt" or mod_name.startswith("agy_matt."):
                    sys.modules.pop(mod_name, None)

    existing_scripts = sys.modules.get("scripts")
    existing_internal = sys.modules.get("scripts.internal")
    existing_scripts_agy = sys.modules.get("scripts.agy_matt")
    scripts_paths = [str(Path(p).resolve()) for p in getattr(existing_scripts, "__path__", [])] if existing_scripts is not None else []
    internal_paths = [str(Path(p).resolve()) for p in getattr(existing_internal, "__path__", [])] if existing_internal is not None else []
    scripts_agy_paths = [str(Path(p).resolve()) for p in getattr(existing_scripts_agy, "__path__", [])] if existing_scripts_agy is not None else []
    if (
        (existing_scripts is not None and (not scripts_paths or scripts_paths[0] != expected_scripts))
        or (existing_internal is not None and (not internal_paths or internal_paths[0] != expected_internal))
        or (existing_scripts_agy is not None and (not scripts_agy_paths or scripts_agy_paths[0] != expected_agy))
    ):
        for mod_name in list(sys.modules):
            if mod_name == "scripts" or mod_name.startswith("scripts.internal") or mod_name.startswith("scripts.agy_matt"):
                sys.modules.pop(mod_name, None)

    if "scripts" not in sys.modules:
        scripts_pkg = types.ModuleType("scripts")
        scripts_pkg.__path__ = [str(PLUGIN_SCRIPTS_DIR)]
        scripts_pkg.__package__ = "scripts"
        sys.modules["scripts"] = scripts_pkg

    if "scripts.internal" not in sys.modules:
        internal_pkg = types.ModuleType("scripts.internal")
        internal_pkg.__path__ = [str(PLUGIN_SCRIPTS_DIR / "internal")]
        internal_pkg.__package__ = "scripts.internal"
        internal_init = PLUGIN_SCRIPTS_DIR / "internal" / "__init__.py"
        if internal_init.is_file():
            internal_pkg.__file__ = str(internal_init)
        sys.modules["scripts.internal"] = internal_pkg

    valid_agy = sys.modules.get("agy_matt")
    if valid_agy is not None and "scripts.agy_matt" not in sys.modules:
        sys.modules["scripts.agy_matt"] = valid_agy
        for mod_name, mod_obj in list(sys.modules.items()):
            if mod_name.startswith("agy_matt."):
                sys.modules[f"scripts.{mod_name}"] = mod_obj


_pin_plugin_scripts_namespace()

from scripts.agy_matt.phase import scan_resolved_ticket_ids as agy_scan_resolved_ticket_ids
from scripts.agy_matt.renderer import ScaffoldEmptyError, write_task_graph as agy_write_task_graph
from scripts.agy_matt.spawner import (
    DEFAULT_HEARTBEAT_INTERVAL_SECONDS,
    DEFAULT_POLL_INTERVAL_SECONDS,
    DEFAULT_STALL_TIMEOUT_SECONDS,
    is_worker_quiescent,
    probe_worker_activity,
    resolve_transcript_path,
    run_multi_wave_loop,
)
from scripts.agy_matt.state import (
    PathConfinementError,
    StateError,
    StatePersistenceError,
    load_state as agy_load_state,
    normalize_commit_sha as agy_normalize_commit_sha,
    resolve_feature_dir as agy_resolve_feature_dir,
    save_state as agy_save_state,
)

_state_normalize_ticket_id: Callable[[str], str] | None
try:
    from scripts.agy_matt.state import normalize_ticket_id as _state_normalize_ticket_id
except ImportError:
    _state_normalize_ticket_id = None

for _agy_name, _agy_mod in list(sys.modules.items()):
    if _agy_name == "scripts.agy_matt" or _agy_name.startswith("scripts.agy_matt."):
        _bare_name = _agy_name[len("scripts.") :]
        if _bare_name not in sys.modules:
            sys.modules[_bare_name] = _agy_mod

try:
    from scripts.internal.execution_state import parse_ticket_blockers
except ImportError:
    try:
        from execution_state import parse_ticket_blockers  # type: ignore[no-redef,import-not-found]
    except ImportError:
        def parse_ticket_blockers(blocked_by_raw: Any) -> list[str]:
            if not blocked_by_raw:
                return []
            raw = str(blocked_by_raw).strip()
            if raw.lower() in ("none", "null", "n/a", "na", "unblocked", "frontier", "[]", "-"):
                return []
            nums = re.findall(r"\b\d{1,3}\b", raw)
            return [f"{int(n):02d}" for n in nums]

try:
    from scripts.internal.verify_integrity import (
        ManifestValidator,
        parse_frontmatter,
    )
except ImportError:
    try:
        from verify_integrity import (  # type: ignore[no-redef,import-not-found]
            ManifestValidator,
            parse_frontmatter,
        )
    except ImportError:
        pass

try:
    from scripts.internal.resolve_ticket import validate_task_graph_schema
except ImportError:
    try:
        from resolve_ticket import validate_task_graph_schema  # type: ignore[no-redef,import-not-found]
    except ImportError:
        pass


class SpawnExitStatus(int):
    """
    Structured exit status for implement_spawn entrypoint.
    Inherits from int so that sys.exit(status) and integer comparisons (status == 0) work seamlessly,
    while carrying structured metadata attributes.
    """
    code: int
    exit_code: int
    message: str
    target_tickets: list[str]
    spawned_conversations: dict[str, str]
    model: str

    def __new__(
        cls,
        code: int,
        message: str = "",
        target_tickets: Sequence[str] | None = None,
        spawned_conversations: dict[str, str] | None = None,
        model: str | None = None,
    ) -> SpawnExitStatus:
        inst = super().__new__(cls, code)
        inst.code = code
        inst.exit_code = code
        inst.message = message
        inst.target_tickets = list(target_tickets or [])
        inst.spawned_conversations = dict(spawned_conversations or {})
        inst.model = model or "inherit"
        return inst


class BlockerValidationResult:
    """
    Structured outcome of blocker and dependency graph validation.
    Carries validation pass/fail status, actionable diagnostics, cycle detection
    traces and participants, and unresolved blocker metadata per target ticket.
    """
    is_valid: bool
    diagnostic: str
    cycle_detected: bool
    cycle_participants: list[str]
    cycle_path: list[str]
    unresolved_blockers: dict[str, list[dict[str, str]]]

    def __init__(
        self,
        is_valid: bool,
        diagnostic: str = "",
        cycle_detected: bool = False,
        cycle_participants: Sequence[str] | None = None,
        cycle_path: Sequence[str] | None = None,
        unresolved_blockers: dict[str, list[dict[str, str]]] | None = None,
    ) -> None:
        self.is_valid = is_valid
        self.diagnostic = diagnostic
        self.cycle_detected = cycle_detected
        self.cycle_participants = list(cycle_participants or [])
        self.cycle_path = list(cycle_path or [])
        self.unresolved_blockers = dict(unresolved_blockers or {})

    def __bool__(self) -> bool:
        return self.is_valid

    def __iter__(self) -> Iterator[Any]:
        return iter((self.is_valid, self.diagnostic))


class ClaimConflictResult:
    """
    [EDGE-GATE-01] & [ERR-GATE-01]:
    Structured outcome of ticket claim conflict and blocker validation.
    """
    has_conflict: bool
    is_valid: bool
    diagnostic: str
    conflicts: list[dict[str, str]]
    unresolved_blockers: dict[str, list[dict[str, str]]]

    def __init__(
        self,
        has_conflict: bool = False,
        diagnostic: str = "",
        conflicts: Sequence[dict[str, str]] | None = None,
        unresolved_blockers: dict[str, list[dict[str, str]]] | None = None,
    ) -> None:
        self.has_conflict = has_conflict
        self.is_valid = not has_conflict
        self.diagnostic = diagnostic
        self.conflicts = list(conflicts or [])
        self.unresolved_blockers = dict(unresolved_blockers or {})

    def __bool__(self) -> bool:
        return self.has_conflict

    def __iter__(self) -> Iterator[Any]:
        return iter((self.has_conflict, self.diagnostic))


class ClaimResult:
    """
    [CLAIM-01] & [ERR-CLAIM-01]:
    Structured outcome of atomic ticket claiming transaction.
    Carries transaction pass/fail status, actionable diagnostics,
    claimed ticket identifiers, failed ticket (if any), rolled back tickets,
    and bypassed ticket identifiers in case of concurrent claim races ([EDGE-CONC-01]).
    """
    success: bool
    is_success: bool
    diagnostic: str
    message: str
    claimed_tickets: list[str]
    failed_ticket: str | None
    rolled_back: list[str]
    bypassed_tickets: list[str]
    race_detected: bool

    def __init__(
        self,
        success: bool,
        diagnostic: str = "",
        claimed_tickets: Sequence[str] | None = None,
        failed_ticket: str | None = None,
        rolled_back: Sequence[str] | None = None,
        bypassed_tickets: Sequence[str] | None = None,
        race_detected: bool = False,
    ) -> None:
        self.success = success
        self.is_success = success
        self.diagnostic = diagnostic
        self.message = diagnostic
        self.claimed_tickets = list(claimed_tickets or [])
        self.failed_ticket = failed_ticket
        self.rolled_back = list(rolled_back or [])
        self.bypassed_tickets = list(bypassed_tickets or [])
        self.race_detected = race_detected

    def __bool__(self) -> bool:
        return self.success

    def __iter__(self) -> Iterator[bool | str]:
        return iter((self.success, self.diagnostic))


class SeamCollisionResult:
    """
    [ERR-CONC-02]: Structured outcome of Physical Seam Collision Detection.
    Carries collision detection status, shared physical files, colliding ticket identifiers,
    primary allowed ticket(s), deferred tickets, and actionable diagnostic message.
    """
    has_collision: bool
    diagnostic: str
    collisions: dict[str, list[str]]
    colliding_tickets: list[str]
    deferred_tickets: list[str]
    allowed_targets: list[str]
    primary_ticket: str | None

    def __init__(
        self,
        has_collision: bool = False,
        diagnostic: str = "",
        collisions: dict[str, list[str]] | None = None,
        colliding_tickets: Sequence[str] | None = None,
        deferred_tickets: Sequence[str] | None = None,
        allowed_targets: Sequence[str] | None = None,
        primary_ticket: str | None = None,
    ) -> None:
        self.has_collision = has_collision
        self.diagnostic = diagnostic
        self.collisions = dict(collisions or {})
        self.colliding_tickets = list(colliding_tickets or [])
        self.deferred_tickets = list(deferred_tickets or [])
        self.allowed_targets = list(allowed_targets or [])
        self.primary_ticket = primary_ticket

    @property
    def allowed_tickets(self) -> list[str]:
        return self.allowed_targets

    @property
    def primary_tickets(self) -> list[str]:
        return [self.primary_ticket] if self.primary_ticket else []

    @property
    def is_valid(self) -> bool:
        return not self.has_collision

    @property
    def has_conflict(self) -> bool:
        return self.has_collision

    def __bool__(self) -> bool:
        return self.has_collision

    def __iter__(self) -> Iterator[Any]:
        return iter((self.has_collision, self.diagnostic))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, SeamCollisionResult):
            return (
                self.has_collision == other.has_collision
                and self.collisions == other.collisions
                and self.allowed_targets == other.allowed_targets
            )
        if isinstance(other, bool):
            return self.has_collision == other
        return False


class UnclaimResult(ClaimResult):
    """
    [CLAIM-02] & [EDGE-CLAIM-01]:
    Structured outcome of atomic ticket unclaiming transaction.
    Carries transaction pass/fail status, actionable diagnostics,
    unclaimed ticket identifiers, already-neutral ticket identifiers,
    failed ticket (if any), and rolled back tickets.
    """
    unclaimed_tickets: list[str]
    already_neutral_tickets: list[str]

    def __init__(
        self,
        success: bool,
        diagnostic: str = "",
        unclaimed_tickets: Sequence[str] | None = None,
        already_neutral_tickets: Sequence[str] | None = None,
        failed_ticket: str | None = None,
        rolled_back: Sequence[str] | None = None,
    ) -> None:
        super().__init__(
            success=success,
            diagnostic=diagnostic,
            claimed_tickets=unclaimed_tickets,
            failed_ticket=failed_ticket,
            rolled_back=rolled_back,
        )
        self.unclaimed_tickets = list(unclaimed_tickets or [])
        self.already_neutral_tickets = list(already_neutral_tickets or [])


class SpawnTabResult:
    """
    [SPAWN-01] & [ERR-SPAWN-01]:
    Structured outcome of programmatic conversation tab spawning.
    Carries execution pass/fail status, ticket identifier, conversation ID UUID,
    fallback command in 4-backtick bash block, starter prompt, resolved model,
    title, diagnostic messages, and rolled back ticket identifiers.
    """
    success: bool
    is_success: bool
    ticket_id: str
    conversation_id: str | None
    fallback_command: str | None
    raw_command: str
    prompt: str
    model: str
    title: str
    diagnostic: str
    message: str
    rolled_back: list[str]

    def __init__(
        self,
        success: bool,
        ticket_id: str,
        conversation_id: str | None = None,
        fallback_command: str | None = None,
        prompt: str = "",
        model: str = "inherit",
        title: str = "",
        diagnostic: str = "",
        rolled_back: Sequence[str] | None = None,
    ) -> None:
        self.success = success
        self.is_success = success
        self.ticket_id = ticket_id
        self.conversation_id = conversation_id
        self.fallback_command = fallback_command
        self.raw_command = prompt
        self.prompt = prompt
        self.model = model
        self.title = title
        self.diagnostic = diagnostic
        self.message = diagnostic
        self.rolled_back = list(rolled_back or [])

    @property
    def conversationId(self) -> str | None:
        return self.conversation_id

    def __bool__(self) -> bool:
        return self.success

    def __iter__(self) -> Iterator[Any]:
        return iter((self.success, self.conversation_id))

    def __str__(self) -> str:
        return self.diagnostic


class OneWayContractResult:
    """
    [SPAWN-03]: Structured outcome of One-Way Tab Spawning contract validation.
    Enforces that worker prompt payloads contain zero cross-conversation IPC directives
    or callback hooks per ADR 0049.
    """
    is_valid: bool
    valid: bool
    diagnostic: str
    message: str
    violations: list[str]
    clean_prompt: str
    prompt: str

    def __init__(
        self,
        is_valid: bool,
        violations: Sequence[str] | None = None,
        diagnostic: str = "",
        prompt: str = "",
        clean_prompt: str = "",
    ) -> None:
        self.is_valid = is_valid
        self.valid = is_valid
        self.violations = list(violations or [])
        self.diagnostic = diagnostic
        self.message = diagnostic
        self.prompt = prompt
        self.clean_prompt = clean_prompt or prompt

    def __bool__(self) -> bool:
        return self.is_valid

    def __iter__(self) -> Iterator[Any]:
        return iter((self.is_valid, self.diagnostic))

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, bool):
            return self.is_valid == other
        return super().__eq__(other)

    def __str__(self) -> str:
        return self.diagnostic


class ReactiveSignalResult:
    """
    [REAC-SPAWN-01]: Structured outcome of handle_reactive_signal.
    """
    success: bool
    ticket_id: str
    commit_sha: str
    commit_verified: bool
    task_graph_updated: bool
    unblocked_frontier: list[str]
    spawned_ticket: str | None
    spawned_conversation_id: str | None
    diagnostic: str

    def __init__(
        self,
        success: bool,
        ticket_id: str = "",
        commit_sha: str = "",
        commit_verified: bool = False,
        task_graph_updated: bool = False,
        unblocked_frontier: Sequence[str] | None = None,
        spawned_ticket: str | None = None,
        spawned_conversation_id: str | None = None,
        diagnostic: str = "",
    ) -> None:
        self.success = success
        self.ticket_id = ticket_id
        self.commit_sha = commit_sha
        self.commit_verified = commit_verified
        self.task_graph_updated = task_graph_updated
        self.unblocked_frontier = list(unblocked_frontier or [])
        self.spawned_ticket = spawned_ticket
        self.spawned_conversation_id = spawned_conversation_id
        self.diagnostic = diagnostic

    def __bool__(self) -> bool:
        return self.success

    def __iter__(self) -> Iterator[bool | str]:
        return iter((self.success, self.diagnostic))

    def __str__(self) -> str:
        return self.diagnostic

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "ticket_id": self.ticket_id,
            "commit_sha": self.commit_sha,
            "commit_verified": self.commit_verified,
            "task_graph_updated": self.task_graph_updated,
            "unblocked_frontier": self.unblocked_frontier,
            "spawned_ticket": self.spawned_ticket,
            "spawned_conversation_id": self.spawned_conversation_id,
            "diagnostic": self.diagnostic,
        }


class AutoForkResult:
    """
    [AUTO-SPAWN-BG-01] & [ERR-AUTO-BG-01]: Structured outcome of auto_fork_background_watcher.
    """
    success: bool
    pid: int | None
    is_existing: bool
    diagnostic: str
    fallback_command: str
    log_file: Path | None
    pid_file: Path | None

    def __init__(
        self,
        success: bool,
        *,
        pid: int | None = None,
        is_existing: bool = False,
        diagnostic: str = "",
        fallback_command: str = "./scripts/implement-spawn.sh --watch",
        log_file: Path | None = None,
        pid_file: Path | None = None,
    ) -> None:
        self.success = success
        self.pid = pid
        self.is_existing = is_existing
        self.diagnostic = diagnostic
        self.fallback_command = fallback_command
        self.log_file = log_file
        self.pid_file = pid_file

    def __bool__(self) -> bool:
        return self.success

    def __iter__(self) -> Iterator[bool | str]:
        return iter((self.success, self.diagnostic))

    def __str__(self) -> str:
        return self.diagnostic

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "pid": self.pid,
            "is_existing": self.is_existing,
            "diagnostic": self.diagnostic,
            "fallback_command": self.fallback_command,
            "log_file": str(self.log_file) if self.log_file else None,
            "pid_file": str(self.pid_file) if self.pid_file else None,
        }


def is_status_resolved(status: str) -> bool:
    """Returns True if status string represents a resolved/completed ticket."""
    clean = status.strip().lower()
    return any(term in clean for term in ("resolved", "closed", "completed", "done", "✅"))


def is_status_in_progress(status: str) -> bool:
    """Returns True if status string represents an actively claimed/in-progress ticket."""
    clean = status.strip().lower().replace("_", "-")
    return "in-progress" in clean or "in progress" in clean or "claimed" in clean or "🟡" in clean


def extract_seam_file_path(raw_seam: object, root_dir: Path | str | None = None) -> str:
    """
    Extracts and normalizes the physical source file path from a ticket's Seam metadata.
    Strips symbol anchors (#func, #L10), line numbers (:123), quotes, backticks, and markdown links.
    Normalizes path separators and strips ./ prefixes.
    """
    if not raw_seam:
        return ""
    val = str(raw_seam).strip()
    if val.lower() in ("none", "null", "n/a", "na", "-", "[]", ""):
        return ""

    # If markdown link: [label](url)
    m_link = re.match(r"^\[([^\]]+)\]\(([^)]+)\)", val)
    if m_link:
        val = m_link.group(1).strip()

    # Strip surrounding backticks, quotes, brackets
    val = val.strip("`'\" \t\r\n")

    # If file URI: file:///...
    if val.startswith("file://"):
        val = val[len("file://"):]

    # Remove symbol anchor after #
    if "#" in val:
        val = val.split("#", 1)[0].strip()

    # Remove trailing colon + symbol or line number if looks like path:123 or path:func
    if ":" in val:
        parts = val.split(":")
        if len(parts) == 2 and len(parts[0]) > 1:
            val = parts[0].strip()

    val = val.strip("`'\" \t\r\n")
    if not val:
        return ""

    val = val.replace("\\", "/")

    if root_dir:
        try:
            r_path = Path(root_dir).resolve()
            p_obj = Path(val)
            if p_obj.is_absolute() and p_obj.is_relative_to(r_path):
                val = str(p_obj.relative_to(r_path)).replace("\\", "/")
        except Exception:
            pass

    norm = os.path.normpath(val).replace("\\", "/")
    if norm == ".":
        return ""
    return norm


TICKET_PATTERN = re.compile(
    r"^(?:#|(?:ticket|issue|tiket)[-_:]?#?)?(\d+)(?:[-_].*)?$",
    re.IGNORECASE,
)

QUOTE_BLOCK_LINE = re.compile(r"^\s*>+\s*(.*)$")

# Matches issue file paths e.g. .scratch/feat/issues/03-auth.md, issues/06-name.md, 03.md
ISSUE_FILE_PATH_RE = re.compile(
    r"(?:^|[\s/(\[`'\"])?(?:[\w.-]+/)?(?:issues/)?(\d{1,3})(?:[-_][\w-]*)?\.md\b",
    re.IGNORECASE,
)

# Matches ticket identifiers e.g. #06, ticket-06, tiket:06, issue#03
TICKET_IDENTIFIER_RE = re.compile(
    r"(?:^|[\s/(\[`'\"])(?:tiket|ticket|issue|#)\s*[-_:#]?\s*(\d{1,3})\b",
    re.IGNORECASE,
)

# Matches /implement or /implement-spawn commands in quote
IMPLEMENT_CMD_RE = re.compile(
    r"(?:/implement(?:-spawn)?)\s+(?:#|(?:ticket|issue|tiket)[-_:]?#?)?(\d{1,3})\b",
    re.IGNORECASE,
)

# Matches markdown link e.g. [03](...) or [03: Name](...)
MARKDOWN_LINK_RE = re.compile(
    r"\[\s*(\d{1,3})\s*(?::|\])",
    re.IGNORECASE,
)


def extract_quoted_tickets(inputs: Sequence[str] | str | None = None) -> list[str]:
    """
    Extracts and normalizes ticket identifiers from markdown blockquotes (Quote Mode).

    Scans natural language prompt payloads for lines starting with '>',
    matching issue file paths (.scratch/.../issues/<NN>-*.md), ticket mentions
    (tiket 06, #06, ticket-10), markdown links ([03](...)), and explicit
    /implement invocations, returning deduplicated two-digit ticket identifiers.
    """
    if inputs is None:
        return []

    raw_items: list[str] = [inputs] if isinstance(inputs, str) else list(inputs)
    if not raw_items:
        return []

    # Gather quoted lines from raw inputs (supporting multiline strings)
    quoted_lines: list[str] = []
    lines: list[str] = []
    for item in raw_items:
        if not item:
            continue
        lines.extend(item.splitlines())

    for line in lines:
        line_clean = line.strip()
        m = QUOTE_BLOCK_LINE.match(line_clean)
        if m:
            body = m.group(1).strip()
            if body:
                quoted_lines.append(body)

    # Fallback if '>' was provided as a standalone token or token prefix without newline
    if not quoted_lines:
        for i, item in enumerate(raw_items):
            stripped = item.strip()
            if stripped == ">":
                rest = " ".join(raw_items[i + 1:]).strip()
                if rest:
                    quoted_lines.append(rest)
                break
            elif stripped.startswith(">"):
                body = re.sub(r"^>+\s*", "", stripped).strip()
                if body:
                    quoted_lines.append(body)

    if not quoted_lines:
        return []

    found: list[str] = []
    for qline in quoted_lines:
        line_matches: list[str] = []

        # 1. Check issue file paths (.scratch/.../issues/03-name.md)
        for match in ISSUE_FILE_PATH_RE.finditer(qline):
            num = int(match.group(1))
            line_matches.append(f"{num:02d}")

        # 2. Check /implement commands (/implement 03)
        for match in IMPLEMENT_CMD_RE.finditer(qline):
            num = int(match.group(1))
            line_matches.append(f"{num:02d}")

        # 3. Check markdown links ([03](...))
        for match in MARKDOWN_LINK_RE.finditer(qline):
            num = int(match.group(1))
            line_matches.append(f"{num:02d}")

        # 4. Check prefixed ticket mentions (#06, ticket-10, tiket:03)
        for match in TICKET_IDENTIFIER_RE.finditer(qline):
            num = int(match.group(1))
            line_matches.append(f"{num:02d}")

        # 5. If no specific patterns matched, fallback to parse_targets for standalone numbers
        if not line_matches:
            fallback = parse_targets(qline)
            line_matches.extend(fallback)

        found.extend(line_matches)

    return list(dict.fromkeys(found))


def parse_targets(inputs: Sequence[str] | str | None = None) -> list[str]:
    """
    Parses and normalizes target ticket identifiers from raw operator input.

    Handles explicit numbers, comma-separated lists, varied prefixes
    (#06, ticket-10, 007-slug.md, issue-03), natural language phrasing,
    and deduplicates targets while preserving appearance order.
    """
    if inputs is None:
        return []

    raw_items: list[str] = [inputs] if isinstance(inputs, str) else list(inputs)
    tokens: list[str] = []
    for item in raw_items:
        if not item:
            continue
        tokens.extend(tok for tok in re.split(r"[\s,;]+", item) if tok)

    normalized: list[str] = []
    for raw_token in tokens:
        token = raw_token.strip(" \t\r\n,;()[]{}<>\"'")
        if not token:
            continue

        token = Path(token).name
        if token.lower().endswith((".md", ".markdown")):
            token = token.rsplit(".", 1)[0]

        match = TICKET_PATTERN.match(token)
        if match:
            num = int(match.group(1))
            normalized.append(f"{num:02d}")

    return list(dict.fromkeys(normalized))


def find_workspace_root(start_path: Path | None = None) -> Path:
    """
    Locates the workspace root directory containing .scratch or Git metadata.
    """
    current = (start_path or Path.cwd()).resolve()
    for parent in [current, *current.parents]:
        if (parent / ".scratch").is_dir() or (parent / ".git").is_dir() or (parent / "plugin.json").is_file():
            return parent
    return REPO_ROOT


def find_feature_dir(
    root_dir: Path | str | None = None,
    *,
    feature: str | None = None,
) -> Path | None:
    """
    Discovers the active feature directory under .scratch or repository root,
    enforcing the deterministic 5-case feature resolution matrix.
    """
    root_path = Path(root_dir).resolve() if root_dir else find_workspace_root()

    if feature is not None:
        return agy_resolve_feature_dir(root_path, feature=feature)

    if (root_path / "issues").is_dir():
        return root_path
    if root_path.name == "issues" and root_path.parent.is_dir():
        return root_path.parent

    scratch_raw = root_path / ".scratch"
    if scratch_raw.exists() or scratch_raw.is_symlink():
        try:
            return agy_resolve_feature_dir(root_path, feature=None)
        except PathConfinementError as exc:
            if "No active feature directory found under" not in str(exc):
                raise

    if (root_path / "task-graph.md").is_file():
        return root_path
    return None


def _resolve_target_feature_dir(
    root_dir: Path | str | None = None,
    *,
    feature: str | None = None,
    feature_dir: Path | str | None = None,
) -> tuple[Path, Path | None]:
    root_path = Path(root_dir).resolve() if root_dir else find_workspace_root()
    if feature_dir is not None:
        return root_path, Path(feature_dir).resolve()
    return root_path, find_feature_dir(root_path, feature=feature)


def scan_feature_tickets(feature_dir: Path) -> dict[str, dict[str, Any]]:
    """
    Scans feature issue markdown files and parses structured ticket metadata.
    """
    issues_dir = feature_dir / "issues"
    if not issues_dir.is_dir():
        return {}

    scanned: dict[str, dict[str, Any]] = {}
    for f in sorted(issues_dir.glob("*.md")):
        if not f.is_file():
            continue
        try:
            content = f.read_text(encoding="utf-8")
        except OSError:
            continue

        m_id = re.match(r"^(\d+)", f.name)
        ticket_id = f"{int(m_id.group(1)):02d}" if m_id else f.stem

        status = "ready-for-agent"
        m_status = re.search(r"\*\*Status:\*\*\s*([^\n\r]+)", content, re.IGNORECASE)
        if not m_status:
            m_status = re.search(r"^status:\s*([^\n\r]+)", content, re.IGNORECASE | re.MULTILINE)
        if m_status:
            status = m_status.group(1).strip()

        raw_blockers: str = "None"
        m_block = re.search(r"\*\*Blocked by:\*\*\s*([^\n\r]+)", content, re.IGNORECASE)
        if not m_block:
            m_block = re.search(r"^(?:blocked[-_]by|blockers):\s*([^\n\r]+)", content, re.IGNORECASE | re.MULTILINE)
        if m_block:
            raw_blockers = m_block.group(1).strip()

        blockers = parse_ticket_blockers(raw_blockers)

        raw_seam: str = ""
        m_seam = re.search(r"\*\*Seam:\*\*\s*([^\n\r]+)", content, re.IGNORECASE)
        if not m_seam:
            m_seam = re.search(r"^(?:seam|target[-_]seam):\s*([^\n\r]+)", content, re.IGNORECASE | re.MULTILINE)
        if m_seam:
            raw_seam = m_seam.group(1).strip()
        seam_file = extract_seam_file_path(raw_seam)

        scanned[ticket_id] = {
            "id": ticket_id,
            "filename": f.name,
            "path": f,
            "status": status,
            "blockers": blockers,
            "seam": raw_seam,
            "seam_file": seam_file,
        }

    tg_path = feature_dir / "task-graph.md"
    if tg_path.is_file():
        try:
            tg_text = tg_path.read_text(encoding="utf-8")
            for line in tg_text.splitlines():
                if "|" in line and ("resolved" in line.lower() or "✅" in line):
                    m = re.search(r"\[(\d{1,3})\]", line)
                    if m:
                        tid = f"{int(m.group(1)):02d}"
                        if tid in scanned:
                            st = scanned[tid]["status"].strip().lower()
                            if not any(term in st for term in ("resolved", "closed", "completed", "done")):
                                scanned[tid]["status"] = "resolved"
        except Exception:
            pass

    return scanned


def detect_circular_dependencies(
    tickets: dict[str, dict[str, Any]],
) -> tuple[bool, list[str], list[str], str]:
    """
    [ERR-GATE-02] Topological cycle detection for ticket dependencies.
    Identifies cycles in the blocker graph using depth-first search traversal.
    Returns (has_cycle, cycle_path, cycle_participants, diagnostic).
    """
    graph: dict[str, list[str]] = {}
    for tid, tdata in tickets.items():
        graph[tid] = list(tdata.get("blockers") or [])

    for node, edges in list(graph.items()):
        for target_node in edges:
            if target_node not in graph:
                graph[target_node] = []

    visited: set[str] = set()
    rec_stack: list[str] = []
    rec_set: set[str] = set()
    detected_cycles: list[list[str]] = []
    seen_sigs: set[frozenset[str]] = set()

    def dfs(node: str) -> None:
        visited.add(node)
        rec_stack.append(node)
        rec_set.add(node)

        for neighbor in sorted(graph.get(node, [])):
            if neighbor in rec_set:
                cycle_start = rec_stack.index(neighbor)
                cycle_path = rec_stack[cycle_start:] + [neighbor]
                sig = frozenset(rec_stack[cycle_start:])
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    detected_cycles.append(cycle_path)
            elif neighbor not in visited:
                dfs(neighbor)

        rec_stack.pop()
        rec_set.remove(node)

    for start_node in sorted(graph.keys()):
        if start_node not in visited:
            dfs(start_node)

    if detected_cycles:
        primary_cycle = detected_cycles[0]
        participants = sorted({node for c in detected_cycles for node in c})
        traces = [" -> ".join(c) for c in detected_cycles]
        trace_str = "; ".join(traces)
        diag = (
            f"🛑 [ERR-DAG-CYCLE] Circular blocker dependency detected: {trace_str} "
            f"(participants: {', '.join(participants)})."
        )
        return True, primary_cycle, participants, diag

    return False, [], [], ""


def validate_ticket_blockers(
    targets: Sequence[str] | str | None = None,
    root_dir: Path | str | None = None,
    *,
    feature: str | None = None,
    feature_dir: Path | str | None = None,
) -> BlockerValidationResult:
    """
    [GATE-02], [ERR-GATE-01], and [ERR-GATE-02]:
    Topological blocker validation and circular dependency guard.
    """
    _, resolved_feature = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )

    if not resolved_feature or not (resolved_feature / "issues").is_dir():
        return BlockerValidationResult(is_valid=True)

    tickets = scan_feature_tickets(resolved_feature)

    # 1. Topological cycle detection across task graph
    has_cycle, cycle_path, cycle_participants, cycle_diag = detect_circular_dependencies(tickets)
    if has_cycle:
        return BlockerValidationResult(
            is_valid=False,
            diagnostic=cycle_diag,
            cycle_detected=True,
            cycle_participants=cycle_participants,
            cycle_path=cycle_path,
        )

    # 2. Candidate ticket upstream blocker validation
    if targets is None:
        return BlockerValidationResult(is_valid=True)

    target_list = [targets] if isinstance(targets, str) else list(targets)
    if not target_list:
        return BlockerValidationResult(is_valid=True)

    normalized_targets = parse_targets(target_list)
    if not normalized_targets:
        for t in target_list:
            clean = str(t).strip().lstrip("#")
            if clean:
                normalized_targets.append(f"{int(clean):02d}" if clean.isdigit() else clean)

    def is_ticket_resolved(tdata: dict[str, Any]) -> bool:
        st = str(tdata.get("status", "")).strip().lower()
        return any(term in st for term in ("resolved", "closed", "completed", "done"))

    unresolved: dict[str, list[dict[str, str]]] = {}
    for tid in normalized_targets:
        tdata = tickets.get(tid)
        if not tdata:
            continue

        blockers = list(tdata.get("blockers") or [])
        for bid in blockers:
            bdata = tickets.get(bid)
            if not bdata:
                unresolved.setdefault(tid, []).append({
                    "id": bid,
                    "status": "missing",
                    "reason": f"prerequisite ticket {bid} issue file not found on disk",
                })
            elif not is_ticket_resolved(bdata):
                b_status = bdata.get("status", "unknown")
                unresolved.setdefault(tid, []).append({
                    "id": bid,
                    "status": b_status,
                    "reason": f"prerequisite ticket {bid} is currently {b_status}; must be resolved before launching ticket {tid}",
                })

    if unresolved:
        diag_lines = ["🛑 [ERR-TICKET-BLOCKED] Ticket is blocked by unresolved ticket(s):"]
        for tid, blocker_list in sorted(unresolved.items()):
            diag_lines.append(f"  - Target Ticket {tid} blocked by:")
            for b in blocker_list:
                diag_lines.append(
                    f"    * Blocker Ticket {b['id']} (Status: {b['status']}) - Prerequisite action: {b['reason']}"
                )
        return BlockerValidationResult(
            is_valid=False,
            diagnostic="\n".join(diag_lines),
            cycle_detected=False,
            unresolved_blockers=unresolved,
        )

    return BlockerValidationResult(
        is_valid=True,
        diagnostic="All blocker dependencies satisfied.",
        cycle_detected=False,
        cycle_participants=[],
        unresolved_blockers={},
    )


def check_claim_conflicts(
    targets: Sequence[str] | str | None = None,
    root_dir: Path | str | None = None,
    check_blockers: bool = True,
    tickets: dict[str, dict[str, Any]] | None = None,
    *,
    feature: str | None = None,
    feature_dir: Path | str | None = None,
) -> ClaimConflictResult:
    """
    [EDGE-GATE-01] & [ERR-GATE-01]:
    Validates ticket claim conflicts (in-progress or resolved) and unresolved upstream blockers.
    Halts execution and reports diagnostics to Command Center without modifying disk state.
    """
    root_path, resolved_feature = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )

    if not resolved_feature or not (resolved_feature / "issues").is_dir():
        return ClaimConflictResult(
            has_conflict=False,
            diagnostic="No feature issues directory found.",
            conflicts=[],
            unresolved_blockers={},
        )

    if tickets is None:
        tickets = scan_feature_tickets(resolved_feature)

    target_list = [targets] if isinstance(targets, str) else list(targets or [])
    if not target_list:
        return ClaimConflictResult(
            has_conflict=False,
            diagnostic="No target tickets specified.",
            conflicts=[],
            unresolved_blockers={},
        )

    normalized_targets = parse_targets(target_list)
    if not normalized_targets and target_list:
        for t in target_list:
            clean = str(t).strip().lstrip("#")
            if clean:
                normalized_targets.append(f"{int(clean):02d}" if clean.isdigit() else clean)

    # 1. [EDGE-GATE-01]: Check if candidate ticket is already in-progress or resolved
    conflicts: list[dict[str, str]] = []
    for tid in normalized_targets:
        tdata = tickets.get(tid)
        if not tdata:
            continue
        raw_status = str(tdata.get("status", "")).strip()
        if is_status_in_progress(raw_status):
            conflicts.append({
                "id": tid,
                "status": raw_status,
                "reason": f"Ticket {tid} is currently '{raw_status}'. Cannot allocate duplicate worker tab.",
            })
        elif is_status_resolved(raw_status):
            conflicts.append({
                "id": tid,
                "status": raw_status,
                "reason": f"Ticket {tid} is currently '{raw_status}'. Spawning halted without modifying disk state.",
            })

    if conflicts:
        if len(conflicts) == 1:
            diag = (
                f"⚠️ Ticket is already in-progress/resolved: "
                f"Ticket {conflicts[0]['id']} is currently '{conflicts[0]['status']}'. "
                f"Spawning halted without modifying disk state."
            )
        else:
            lines = ["⚠️ Ticket is already in-progress/resolved:"]
            for c in conflicts:
                lines.append(f"  - Ticket {c['id']} is currently '{c['status']}'")
            lines.append("Spawning halted without modifying disk state.")
            diag = "\n".join(lines)
        return ClaimConflictResult(
            has_conflict=True,
            diagnostic=diag,
            conflicts=conflicts,
            unresolved_blockers={},
        )

    # 2. [ERR-GATE-01]: Check if candidate ticket blockers remain unresolved
    if check_blockers:
        blocker_res = validate_ticket_blockers(
            targets=normalized_targets,
            root_dir=root_path,
            feature=feature,
            feature_dir=resolved_feature,
        )
        if not blocker_res.is_valid:
            return ClaimConflictResult(
                has_conflict=True,
                diagnostic=blocker_res.diagnostic,
                conflicts=[],
                unresolved_blockers=blocker_res.unresolved_blockers,
            )

    return ClaimConflictResult(
        has_conflict=False,
        diagnostic="All blocker dependencies satisfied.",
        conflicts=[],
        unresolved_blockers={},
    )


def claim_tickets_atomic(
    targets: Sequence[str] | str,
    root_dir: Path | str | None = None,
    *,
    feature: str | None = None,
    feature_dir: Path | str | None = None,
) -> ClaimResult:
    """
    [CLAIM-01] & [ERR-CLAIM-01]:
    Executes atomic ticket claiming on disk for target tickets.
    Transitions target ticket frontmatter to 'Status: in-progress' and
    synchronizes .scratch/<feature-slug>/task-graph.md to reflect '🟡 in-progress'
    atomically prior to spawning tabs.
    If any target ticket file is missing or contains unparseable frontmatter,
    aborts the transaction, rolls back state, and emits 🛑 [ERR-CLAIM-FAILED].
    """
    target_list = [targets] if isinstance(targets, str) else list(targets or [])
    if not target_list:
        return ClaimResult(
            success=True,
            diagnostic="No target tickets specified.",
            claimed_tickets=[],
        )

    normalized_targets = parse_targets(target_list)
    if not normalized_targets and target_list:
        for t in target_list:
            clean = str(t).strip().lstrip("#")
            if clean:
                normalized_targets.append(f"{int(clean):02d}" if clean.isdigit() else clean)

    if not normalized_targets:
        return ClaimResult(
            success=True,
            diagnostic="No target tickets specified.",
            claimed_tickets=[],
        )

    root_path, resolved_feature = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )
    feature_dir = resolved_feature

    if not feature_dir or not (feature_dir / "issues").is_dir():
        return ClaimResult(
            success=False,
            diagnostic=(
                f"🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable: "
                f"Issues directory not found in '{root_path}'."
            ),
            failed_ticket=normalized_targets[0] if normalized_targets else None,
        )

    issues_dir = feature_dir / "issues"
    validator = ManifestValidator()
    resolved_tickets: list[tuple[str, Path]] = []
    already_in_progress: list[str] = []

    # 1. Pre-validate all target tickets before mutating anything
    for tid in normalized_targets:
        try:
            ticket_path = validator.resolve_ticket_shorthand(issues_dir, tid)
        except (FileNotFoundError, ValueError) as exc:
            return ClaimResult(
                success=False,
                diagnostic=(
                    f"🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable: "
                    f"Ticket '{tid}' not found in {issues_dir}: {exc}"
                ),
                failed_ticket=tid,
            )
        except Exception as exc:
            return ClaimResult(
                success=False,
                diagnostic=(
                    f"🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable: "
                    f"Error resolving ticket '{tid}': {exc}"
                ),
                failed_ticket=tid,
            )

        if not ticket_path.is_file():
            return ClaimResult(
                success=False,
                diagnostic=(
                    f"🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable: "
                    f"Ticket path '{ticket_path}' does not exist on disk."
                ),
                failed_ticket=tid,
            )

        # Validate ticket content and YAML frontmatter
        try:
            content = ticket_path.read_text(encoding="utf-8")
        except OSError as exc:
            return ClaimResult(
                success=False,
                diagnostic=(
                    f"🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable: "
                    f"Cannot read ticket file '{ticket_path.name}': {exc}"
                ),
                failed_ticket=tid,
            )

        if not content.strip():
            return ClaimResult(
                success=False,
                diagnostic=(
                    f"🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable: "
                    f"Ticket file '{ticket_path.name}' is empty."
                ),
                failed_ticket=tid,
            )

        if content.strip().startswith("---"):
            try:
                parse_frontmatter(content.strip())
            except Exception as exc:
                return ClaimResult(
                    success=False,
                    diagnostic=(
                        f"🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable: "
                        f"Malformed YAML frontmatter in '{ticket_path.name}': {exc}"
                    ),
                    failed_ticket=tid,
                )

        # [EDGE-CONC-01]: Check if ticket is already in-progress on disk due to concurrent claim
        m_status = re.search(r"\*\*Status:\*\*\s*([^\n\r]+)", content, re.IGNORECASE)
        if not m_status:
            m_status = re.search(r"^status:\s*([^\n\r]+)", content, re.IGNORECASE | re.MULTILINE)
        status_val = m_status.group(1).strip() if m_status else ""
        if is_status_in_progress(status_val):
            already_in_progress.append(tid)
            continue

        resolved_tickets.append((tid, ticket_path))

    # If all candidate tickets are already claimed by a concurrent process
    if already_in_progress and not resolved_tickets:
        diag = (
            f"ℹ️ [EDGE-CLAIM-RACE] Ticket {', '.join(already_in_progress)} is already in-progress "
            f"(claimed by concurrent process). Safely bypassing claim and tab execution."
        )
        return ClaimResult(
            success=True,
            diagnostic=diag,
            claimed_tickets=[],
            bypassed_tickets=already_in_progress,
            race_detected=True,
        )

    # 2. Capture state snapshot for atomic rollback
    original_ticket_contents: dict[Path, str] = {}
    for tid, ticket_path in resolved_tickets:
        try:
            original_ticket_contents[ticket_path] = ticket_path.read_text(encoding="utf-8")
        except OSError:
            pass

    tg_candidates = [
        feature_dir / "task-graph.md",
        issues_dir / "task-graph.md",
        root_path / "task-graph.md",
        root_path / ".scratch" / feature_dir.name / "task-graph.md",
    ]
    tg_path: Path | None = next((c for c in tg_candidates if c.is_file()), None)
    original_tg_content: str | None = None
    if tg_path:
        try:
            original_tg_content = tg_path.read_text(encoding="utf-8")
        except OSError:
            original_tg_content = None

    # 3. Apply claim updates in transaction
    claimed_tickets: list[str] = []
    try:
        for tid, ticket_path in resolved_tickets:
            curr_content = ticket_path.read_text(encoding="utf-8")
            m_st = re.search(r"\*\*Status:\*\*\s*([^\n\r]+)", curr_content, re.IGNORECASE)
            if not m_st:
                m_st = re.search(r"^status:\s*([^\n\r]+)", curr_content, re.IGNORECASE | re.MULTILINE)
            curr_st = m_st.group(1).strip() if m_st else ""
            if is_status_in_progress(curr_st):
                already_in_progress.append(tid)
                continue

            validator.update_ticket_status(ticket_path, "in-progress")

            # [CLAIM-AUTH-01]: Write single-use spawn authorization token so worker avoids false-positive ERR-EXCL-03
            claim_token_file = feature_dir / f".spawn_claim_{tid}"
            try:
                claim_token_file.write_text(
                    json.dumps({
                        "ticketId": tid,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }) + "\n",
                    encoding="utf-8",
                )
            except OSError:
                pass

            if tg_path and tg_path.is_file():
                try:
                    _sync_dashboard_via_agy_matt(
                        feature_dir,
                        tg_path=tg_path,
                        ticket_updates={tid: ("in-progress", None)},
                        raise_on_error=True,
                    )
                except (PermissionError, OSError):
                    try:
                        os.chmod(tg_path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
                        _sync_dashboard_via_agy_matt(
                            feature_dir,
                            tg_path=tg_path,
                            ticket_updates={tid: ("in-progress", None)},
                            raise_on_error=False,
                        )
                    except Exception:
                        pass
            claimed_tickets.append(tid)

        if not claimed_tickets and already_in_progress:
            diag = (
                f"ℹ️ [EDGE-CLAIM-RACE] Ticket {', '.join(already_in_progress)} is already in-progress "
                f"(claimed by concurrent process). Safely bypassing claim and tab execution."
            )
            return ClaimResult(
                success=True,
                diagnostic=diag,
                claimed_tickets=[],
                bypassed_tickets=already_in_progress,
                race_detected=True,
            )

        race_diag = ""
        if already_in_progress:
            race_diag = (
                f"\nℹ️ [EDGE-CLAIM-RACE] Ticket {', '.join(already_in_progress)} is already in-progress "
                f"(claimed by concurrent process). Safely bypassing claim and tab execution."
            )

        return ClaimResult(
            success=True,
            diagnostic=f"✅ Claimed {len(claimed_tickets)} ticket(s) on disk (status: 'in-progress'): {', '.join(claimed_tickets)}{race_diag}",
            claimed_tickets=claimed_tickets,
            bypassed_tickets=already_in_progress,
            race_detected=bool(already_in_progress),
        )
    except Exception as exc:
        # Atomic rollback on transaction failure
        for tpath, orig_text in original_ticket_contents.items():
            try:
                tpath.write_text(orig_text, encoding="utf-8")
            except Exception:
                pass
        if tg_path and tg_path.is_file() and original_tg_content is not None:
            try:
                tg_path.write_text(original_tg_content, encoding="utf-8")
            except Exception:
                pass
        return ClaimResult(
            success=False,
            diagnostic=(
                f"🛑 [ERR-CLAIM-FAILED] Ticket file missing or unparseable: "
                f"Transaction aborted during claim update: {exc}"
            ),
            failed_ticket=claimed_tickets[-1] if claimed_tickets else (normalized_targets[0] if normalized_targets else None),
            rolled_back=claimed_tickets,
        )


def unclaim_tickets_atomic(
    targets: Sequence[str] | str,
    root_dir: Path | str | None = None,
    target_status: str = "ready-for-agent",
    *,
    feature: str | None = None,
    feature_dir: Path | str | None = None,
) -> UnclaimResult:
    """
    [CLAIM-02] & [EDGE-CLAIM-01]:
    Executes atomic ticket unclaiming on disk for target tickets.
    Transitions target ticket frontmatter back to 'Status: ready-for-agent' and
    synchronizes .scratch/<feature-slug>/task-graph.md to reflect '⏳ ready-for-agent'
    (and clears verified commit column to '-').

    If target tickets are already in a neutral state ('ready-for-agent' or 'resolved'),
    detects the neutral state, logs an informational notice, and returns clean success
    without mutating files (idempotent no-op).

    If any target ticket file is missing or contains unparseable frontmatter,
    aborts the transaction, rolls back state, and emits 🛑 [ERR-UNCLAIM-FAILED].
    """
    target_list = [targets] if isinstance(targets, str) else list(targets or [])
    if not target_list:
        return UnclaimResult(
            success=True,
            diagnostic="No target tickets specified.",
            unclaimed_tickets=[],
        )

    normalized_targets = parse_targets(target_list)
    if not normalized_targets and target_list:
        for t in target_list:
            clean = str(t).strip().lstrip("#")
            if clean:
                normalized_targets.append(f"{int(clean):02d}" if clean.isdigit() else clean)

    if not normalized_targets:
        return UnclaimResult(
            success=True,
            diagnostic="No target tickets specified.",
            unclaimed_tickets=[],
        )

    root_path, resolved_feature = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )
    feature_dir = resolved_feature

    if not feature_dir or not (feature_dir / "issues").is_dir():
        return UnclaimResult(
            success=False,
            diagnostic=(
                f"🛑 [ERR-UNCLAIM-FAILED] Ticket file missing or unparseable: "
                f"Issues directory not found in '{root_path}'."
            ),
            failed_ticket=normalized_targets[0] if normalized_targets else None,
        )

    issues_dir = feature_dir / "issues"
    validator = ManifestValidator()

    resolved_tickets: list[tuple[str, Path, str]] = []
    already_neutral: list[tuple[str, str]] = []

    # 1. Pre-validate all target tickets before mutating anything
    for tid in normalized_targets:
        try:
            ticket_path = validator.resolve_ticket_shorthand(issues_dir, tid)
        except (FileNotFoundError, ValueError) as exc:
            return UnclaimResult(
                success=False,
                diagnostic=(
                    f"🛑 [ERR-UNCLAIM-FAILED] Ticket file missing or unparseable: "
                    f"Ticket '{tid}' not found in {issues_dir}: {exc}"
                ),
                failed_ticket=tid,
            )
        except Exception as exc:
            return UnclaimResult(
                success=False,
                diagnostic=(
                    f"🛑 [ERR-UNCLAIM-FAILED] Ticket file missing or unparseable: "
                    f"Error resolving ticket '{tid}': {exc}"
                ),
                failed_ticket=tid,
            )

        if not ticket_path.is_file():
            return UnclaimResult(
                success=False,
                diagnostic=(
                    f"🛑 [ERR-UNCLAIM-FAILED] Ticket file missing or unparseable: "
                    f"Ticket path '{ticket_path}' does not exist on disk."
                ),
                failed_ticket=tid,
            )

        # Validate ticket content and YAML frontmatter
        try:
            content = ticket_path.read_text(encoding="utf-8")
        except OSError as exc:
            return UnclaimResult(
                success=False,
                diagnostic=(
                    f"🛑 [ERR-UNCLAIM-FAILED] Ticket file missing or unparseable: "
                    f"Cannot read ticket file '{ticket_path.name}': {exc}"
                ),
                failed_ticket=tid,
            )

        if not content.strip():
            return UnclaimResult(
                success=False,
                diagnostic=(
                    f"🛑 [ERR-UNCLAIM-FAILED] Ticket file missing or unparseable: "
                    f"Ticket file '{ticket_path.name}' is empty."
                ),
                failed_ticket=tid,
            )

        if content.strip().startswith("---"):
            try:
                parse_frontmatter(content.strip())
            except Exception as exc:
                return UnclaimResult(
                    success=False,
                    diagnostic=(
                        f"🛑 [ERR-UNCLAIM-FAILED] Ticket file missing or unparseable: "
                        f"Malformed YAML frontmatter in '{ticket_path.name}': {exc}"
                    ),
                    failed_ticket=tid,
                )

        try:
            meta = validator._parse_ticket_markdown(content, ticket_path.stem)
            existing_status = str(meta.get("Status", meta.get("status", ""))).strip()
        except Exception:
            existing_status = ""

        # [EDGE-CLAIM-01]: Check neutral states (ready-for-agent or resolved)
        if is_status_resolved(existing_status) or validator._is_status_resolved(existing_status):
            already_neutral.append((tid, existing_status or "resolved"))
        elif not is_status_in_progress(existing_status) and not validator._is_status_in_progress(existing_status):
            already_neutral.append((tid, existing_status or "ready-for-agent"))
        else:
            resolved_tickets.append((tid, ticket_path, existing_status))

    # If all targets are already in neutral state, return idempotent success immediately
    if not resolved_tickets:
        neutral_notices = [
            f"Ticket '{t_id}' is already in neutral state (status: '{st}'). Unclaim is an idempotent no-op."
            for t_id, st in already_neutral
        ]
        return UnclaimResult(
            success=True,
            diagnostic="ℹ️ " + " ".join(neutral_notices),
            unclaimed_tickets=[],
            already_neutral_tickets=[t_id for t_id, _ in already_neutral],
        )

    # 2. Capture state snapshot for atomic rollback
    original_ticket_contents: dict[Path, str] = {}
    for tid, ticket_path, _ in resolved_tickets:
        try:
            original_ticket_contents[ticket_path] = ticket_path.read_text(encoding="utf-8")
        except OSError:
            pass

    tg_candidates = [
        feature_dir / "task-graph.md",
        issues_dir / "task-graph.md",
        root_path / "task-graph.md",
        root_path / ".scratch" / feature_dir.name / "task-graph.md",
    ]
    tg_paths: list[Path] = []
    original_tg_contents: dict[Path, str] = {}
    for cand in tg_candidates:
        if cand.is_file() and cand not in tg_paths:
            tg_paths.append(cand)
            try:
                original_tg_contents[cand] = cand.read_text(encoding="utf-8")
            except OSError:
                pass

    # 3. Apply unclaim updates in transaction
    unclaimed_tickets: list[str] = []
    try:
        for tid, ticket_path, _ in resolved_tickets:
            validator.update_ticket_status(ticket_path, target_status)

            # Clean up any spawn claim token on unclaim
            claim_token_file = feature_dir / f".spawn_claim_{tid}"
            if claim_token_file.is_file():
                try:
                    claim_token_file.unlink(missing_ok=True)
                except OSError:
                    pass

            for tg_file in tg_paths:
                try:
                    _sync_dashboard_via_agy_matt(
                        feature_dir,
                        tg_path=tg_file,
                        ticket_updates={tid: (target_status, None)},
                        raise_on_error=True,
                    )
                except (PermissionError, OSError):
                    try:
                        os.chmod(tg_file, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
                        _sync_dashboard_via_agy_matt(
                            feature_dir,
                            tg_path=tg_file,
                            ticket_updates={tid: (target_status, None)},
                            raise_on_error=False,
                        )
                    except Exception:
                        pass
            unclaimed_tickets.append(tid)

        diag_parts: list[str] = [
            f"✅ Unclaimed {len(unclaimed_tickets)} ticket(s) on disk (status reset to '{target_status}'): {', '.join(unclaimed_tickets)}"
        ]
        if already_neutral:
            neutral_notices = [
                f"Ticket '{t_id}' was already in neutral state (status: '{st}')."
                for t_id, st in already_neutral
            ]
            diag_parts.append("ℹ️ " + " ".join(neutral_notices))

        return UnclaimResult(
            success=True,
            diagnostic="\n".join(diag_parts),
            unclaimed_tickets=unclaimed_tickets,
            already_neutral_tickets=[t_id for t_id, _ in already_neutral],
        )
    except Exception as exc:
        # Atomic rollback on transaction failure
        for tpath, orig_text in original_ticket_contents.items():
            try:
                tpath.write_text(orig_text, encoding="utf-8")
            except Exception:
                pass
        for tg_file, orig_text in original_tg_contents.items():
            try:
                tg_file.write_text(orig_text, encoding="utf-8")
            except Exception:
                pass
        return UnclaimResult(
            success=False,
            diagnostic=(
                f"🛑 [ERR-UNCLAIM-FAILED] Ticket file missing or unparseable: "
                f"Transaction aborted during unclaim update: {exc}"
            ),
            failed_ticket=unclaimed_tickets[-1] if unclaimed_tickets else (normalized_targets[0] if normalized_targets else None),
            rolled_back=unclaimed_tickets,
        )


def reconcile_preflight(
    root_dir: Path | str | None = None,
    tracker_dir: Path | str | None = None,
    *,
    feature: str | None = None,
    feature_dir: Path | str | None = None,
) -> bool:
    """
    [GATE-01] Autonomous commit and disk state reconciliation pre-flight gate.
    Strictly invokes the pinned plugin runtime entrypoint to synchronize Git commits
    without ever executing scripts from an untrusted consumer workspace.
    """
    root_path = Path(root_dir).resolve() if root_dir else find_workspace_root()

    cmd: list[str] = []
    plugin_cli = PLUGIN_SCRIPTS_DIR / "agy-matt"
    plugin_resolve_sh = PLUGIN_SCRIPTS_DIR / "resolve-ticket.sh"
    plugin_resolve_py = PLUGIN_SCRIPTS_DIR / "internal" / "resolve_ticket.py"

    if plugin_cli.is_file() and os.access(plugin_cli, os.X_OK):
        cmd = [str(plugin_cli), "reconcile", "--root", str(root_path)]
        if feature:
            cmd.extend(["--feature", str(feature)])
        elif feature_dir:
            cmd.extend(["--feature-dir", str(Path(feature_dir).resolve())])
        if tracker_dir:
            cmd.extend(["--tracker-dir", str(tracker_dir)])
    elif plugin_resolve_sh.is_file() and os.access(plugin_resolve_sh, os.X_OK):
        cmd = [str(plugin_resolve_sh), "--reconcile", f"--root={root_path}"]
        if feature_dir:
            cmd.append(f"--feature-dir={Path(feature_dir).resolve()}")
        if tracker_dir:
            cmd.append(f"--tracker-dir={tracker_dir}")
    elif plugin_resolve_py.is_file():
        cmd = [sys.executable, str(plugin_resolve_py), "--reconcile", f"--root={root_path}"]
        if feature_dir:
            cmd.append(f"--feature-dir={Path(feature_dir).resolve()}")
        if tracker_dir:
            cmd.append(f"--tracker-dir={tracker_dir}")

    if not cmd:
        return False

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=15.0,
            cwd=str(root_path),
        )
        return proc.returncode == 0
    except Exception:
        return False


def resolve_active_frontier(
    root_dir: Path | str | None = None,
    *,
    feature: str | None = None,
    feature_dir: Path | str | None = None,
) -> list[str]:
    """
    [ING-03] Autonomous active frontier resolution.
    Queries the task graph DAG and issue files on disk to discover all unblocked tickets
    currently ready for execution whose upstream blocker dependencies are fully resolved
    and whose status is 'ready-for-agent'.
    """
    _, resolved_feature = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )
    if not resolved_feature or not (resolved_feature / "issues").is_dir():
        return []

    tickets = scan_feature_tickets(resolved_feature)

    resolved_ids: set[str] = set()
    for tid, tdata in tickets.items():
        st_clean = tdata["status"].strip().lower()
        if any(term in st_clean for term in ("resolved", "closed", "completed", "done")):
            resolved_ids.add(tid)

    frontier: list[str] = []
    for tid, tdata in tickets.items():
        st_clean = tdata["status"].strip().lower().replace(" ", "-").replace("_", "-")
        if not (st_clean == "ready-for-agent" or st_clean.startswith("ready-for-agent") or st_clean == "ready"):
            continue

        blockers = tdata["blockers"]
        if all(b in resolved_ids for b in blockers):
            frontier.append(tid)

    return sorted(frontier, key=lambda x: int(x) if x.isdigit() else x)


def validate_worker_model(model: str | None) -> str:
    """
    [EDGE-SPAWN-01]: Validates that a worker model parameter is a non-empty string.
    Raises ValueError if None, empty, or whitespace-only.
    """
    if model is None or not str(model).strip():
        raise ValueError("Model argument cannot be empty string.")
    return str(model).strip()


def resolve_worker_model(
    model_override: str | None = None,
    env: Mapping[str, str] | None = None,
    default_model: str = "inherit",
) -> str:
    """
    [EDGE-SPAWN-01] & [MODEL-01]: Resolves the worker LLM model tier following strict precedence:
    1. Explicit model_override CLI flag/argument (if provided and non-empty)
    2. AGY_WORKER_MODEL environment variable (if set and non-empty)
    3. Default model ('inherit')

    Validates that the resolved model string is non-empty.
    """
    resolved: str | None = None

    if model_override is not None and model_override.strip():
        resolved = model_override.strip()
    else:
        active_env = os.environ if env is None else env
        env_val = active_env.get("AGY_WORKER_MODEL")
        if env_val is not None and env_val.strip():
            resolved = env_val.strip()
        elif default_model and default_model.strip():
            resolved = default_model.strip()

    if not resolved or not resolved.strip():
        raise ValueError("Resolved worker model cannot be empty string.")

    return resolved


def build_worker_prompt(
    ticket_path: str | Path,
    *,
    feature_dir: Path | str | None = None,
    root_dir: Path | str | None = None,
) -> str:
    """
    [SPAWN-02]: Synthesizes the ultra-lean 1-line starter prompt for agentapi new-conversation:
    '/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md'
    Excludes all narrative prompt sediment, conversational text, and duplicated metadata blocks per ADR 0047.
    """
    if ticket_path is None:
        raise ValueError("Ticket path cannot be empty.")

    raw = str(ticket_path).strip()
    if not raw:
        raise ValueError("Ticket path cannot be empty.")

    # [SPAWN-02]: Extract target issue path if wrapped in natural language prompt sediment
    if "\n" in raw:
        m_cmd = re.search(r"/implement\s+([^\s`'\"]+)", raw)
        if m_cmd:
            raw = m_cmd.group(1).strip()
        else:
            m_path = re.search(r"(\.scratch/[^\s`'\"]+issues/[0-9]{1,3}[^\s`'\"]*\.md)", raw)
            if m_path:
                raw = m_path.group(1).strip()
            else:
                m_issue = ISSUE_FILE_PATH_RE.search(raw)
                if m_issue:
                    raw = m_issue.group(0).strip()
                else:
                    raise ValueError("Unable to extract ticket path from prompt sediment.")

    raw = raw.strip().strip("'\"`").strip()
    if raw.startswith("/implement "):
        raw = raw[len("/implement "):].strip().strip("'\"`").strip()

    m_link = re.match(r"^\[.*?\]\((.*?)\)$", raw)
    if m_link:
        raw = m_link.group(1).strip().strip("'\"`").strip()

    # 1. Direct path containing .scratch
    p = Path(raw)
    parts = p.parts
    if ".scratch" in parts:
        idx = parts.index(".scratch")
        rel_path = Path(*parts[idx:]).as_posix()
        return f"/implement {rel_path}"

    # 2. Resolving shorthand or relative path against feature_dir or root_dir
    resolved_feature_dir: Path | None = None
    if feature_dir:
        resolved_feature_dir = Path(feature_dir).resolve()
    else:
        resolved_feature_dir = find_feature_dir(root_dir)

    if resolved_feature_dir:
        issues_dir = resolved_feature_dir / "issues" if (resolved_feature_dir / "issues").is_dir() else resolved_feature_dir
        ticket_file: Path | None = None
        cand = issues_dir / Path(raw).name
        if cand.is_file():
            ticket_file = cand
        else:
            try:
                validator = ManifestValidator()
                ticket_file = validator.resolve_ticket_shorthand(issues_dir, raw)
            except Exception:
                clean_id = raw.lstrip("#")
                if clean_id.lower().startswith("ticket-"):
                    clean_id = clean_id[7:].strip()
                if clean_id.isdigit():
                    clean_id = f"{int(clean_id):02d}"
                matches = sorted(issues_dir.glob(f"{clean_id}-*.md")) or sorted(issues_dir.glob(f"*{clean_id}*.md"))
                if matches:
                    ticket_file = matches[0]

        if ticket_file and ".scratch" in ticket_file.parts:
            idx = ticket_file.parts.index(".scratch")
            rel_path = Path(*ticket_file.parts[idx:]).as_posix()
            return f"/implement {rel_path}"
        elif ticket_file:
            feat_name = resolved_feature_dir.name
            return f"/implement .scratch/{feat_name}/issues/{ticket_file.name}"
        else:
            feat_name = resolved_feature_dir.name
            filename = Path(raw).name
            if ".scratch" in resolved_feature_dir.parts:
                idx = resolved_feature_dir.parts.index(".scratch")
                rel_base = Path(*resolved_feature_dir.parts[idx:]).as_posix()
                return f"/implement {rel_base}/issues/{filename}"
            return f"/implement .scratch/{feat_name}/issues/{filename}"

    # 3. Fallback normalization
    clean_path = p.as_posix().lstrip("./")
    if not clean_path.startswith(".scratch/"):
        if "issues/" in clean_path:
            idx_iss = clean_path.index("issues/")
            before = clean_path[:idx_iss].strip("/")
            slug = before.split("/")[-1] if before else "feature"
            after = clean_path[idx_iss:]
            clean_path = f".scratch/{slug}/{after}"
        else:
            clean_path = f".scratch/feature/issues/{clean_path}"

    return f"/implement {clean_path}"


ONE_WAY_IPC_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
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


_CANONICAL_TICKET_CMD_RE = re.compile(
    r"^/implement\s+(\.scratch/[A-Za-z0-9][A-Za-z0-9._-]*/issues/[A-Za-z0-9][A-Za-z0-9._-]*\.md)(?=\s|$)"
)


def enforce_one_way_contract(
    prompt: str | None,
    *,
    raise_on_violation: bool = False,
) -> OneWayContractResult:
    """
    [SPAWN-03]: Enforces the One-Way Tab Spawning Contract (ADR 0049).
    Verifies that worker prompt payloads contain zero cross-conversation IPC directives
    (`agentapi send-message`), client modules (`agentapi_client`), or callback return hooks.
    Exempts only a single leading canonical confined `.scratch/<slug>/issues/<file>.md` path token.
    """
    if prompt is None:
        raw_prompt = ""
    else:
        raw_prompt = str(prompt)

    scan_text = raw_prompt
    m_ticket = _CANONICAL_TICKET_CMD_RE.match(raw_prompt)
    if m_ticket and ".." not in m_ticket.group(1):
        scan_text = raw_prompt[m_ticket.end() :]

    violations: list[str] = []
    for pattern, label in ONE_WAY_IPC_PATTERNS:
        match = pattern.search(scan_text)
        if match:
            violations.append(f"{label} ('{match.group(0)}')")

    if violations:
        diagnostic = (
            "🛑 [ERR-ONE-WAY-CONTRACT] Worker prompt violates One-Way Tab Spawning Contract (ADR 0049).\n"
            f"Detected forbidden cross-conversation IPC directive(s): {', '.join(violations)}.\n"
            "Worker tabs operate strictly in fire-and-forget mode and conclude under Recommend-and-Stop "
            "without IPC return signaling."
        )
        if raise_on_violation:
            raise ValueError(diagnostic)
        return OneWayContractResult(
            is_valid=False,
            violations=violations,
            diagnostic=diagnostic,
            prompt=raw_prompt,
        )

    diagnostic = "One-way contract satisfied: prompt contains zero cross-conversation IPC directives."
    return OneWayContractResult(
        is_valid=True,
        violations=[],
        diagnostic=diagnostic,
        prompt=raw_prompt,
        clean_prompt=raw_prompt,
    )



def extract_conversation_id_from_payload(payload: object) -> str | None:
    """
    [SPAWN-01]: Extracts the conversation UUID from agentapi stdout or JSON payload.
    Supports nested schema (response.newConversation.conversationId), flat schemas,
    and plain text UUIDs.
    """
    if not payload:
        return None

    data: Any = None
    if isinstance(payload, str):
        raw_str = payload.strip()
        uuid_match = re.search(
            r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",
            raw_str,
        )
        try:
            data = json.loads(raw_str)
        except Exception:
            start = raw_str.find("{")
            end = raw_str.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    data = json.loads(raw_str[start : end + 1])
                except Exception:
                    data = None

        if data is None and uuid_match:
            return uuid_match.group(0)
    elif isinstance(payload, dict):
        data = payload

    if isinstance(data, dict):
        # 1. response.newConversation.conversationId / response.conversationId
        resp = data.get("response")
        if isinstance(resp, dict):
            new_conv = resp.get("newConversation") or resp.get("new_conversation")
            if isinstance(new_conv, dict):
                cid = new_conv.get("conversationId") or new_conv.get("conversation_id")
                if cid and isinstance(cid, str):
                    return cid.strip()
            cid = resp.get("conversationId") or resp.get("conversation_id")
            if cid and isinstance(cid, str):
                return cid.strip()

        # 2. newConversation.conversationId
        new_conv = data.get("newConversation") or data.get("new_conversation")
        if isinstance(new_conv, dict):
            cid = new_conv.get("conversationId") or new_conv.get("conversation_id")
            if cid and isinstance(cid, str):
                return cid.strip()

        # 3. Direct conversationId or conversation_id
        cid = data.get("conversationId") or data.get("conversation_id")
        if cid and isinstance(cid, str):
            return cid.strip()

    if isinstance(payload, str):
        uuid_match = re.search(
            r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",
            payload,
        )
        if uuid_match:
            return uuid_match.group(0)

    return None


def extract_title_from_file(path: Path) -> str:
    """
    Extracts human-readable ticket title from the first Markdown heading of an issue file.
    """
    try:
        content = path.read_text(encoding="utf-8")
        for line in content.splitlines():
            line = line.strip()
            if line.startswith("#"):
                m = re.match(r"^#+\s*(?:(?:Ticket|Tiket)\s*[-:]?\s*)?(?:\d+)?[:\-\s]*(.*)$", line, re.IGNORECASE)
                if m and m.group(1).strip():
                    return m.group(1).strip()
                title_clean = line.lstrip("#").strip()
                return title_clean
    except Exception:
        pass
    return ""


def resolve_ticket_metadata_for_spawn(
    ticket: str | Path | dict[str, Any] | Sequence[Any],
    root_dir: Path | None = None,
    feature_dir: Path | None = None,
) -> tuple[str, str, Path | None]:
    """
    Resolves (ticket_id, ticket_title, ticket_path) from various ticket representations:
    numeric ID shorthand ('10', '#10'), file Path, or dictionary.
    """
    if isinstance(ticket, (list, tuple)):
        if not ticket:
            raise ValueError("Target ticket cannot be empty.")
        ticket = ticket[0]

    if isinstance(ticket, dict):
        ticket_id = str(ticket.get("id", "")).strip()
        ticket_path_val = ticket.get("path")
        ticket_path = Path(ticket_path_val) if ticket_path_val else None
        ticket_title = str(ticket.get("title", "")).strip()
        if not ticket_id and ticket_path:
            m = re.match(r"^(\d+)", ticket_path.name)
            ticket_id = f"{int(m.group(1)):02d}" if m else ticket_path.stem
        if not ticket_title and ticket_path and ticket_path.is_file():
            ticket_title = extract_title_from_file(ticket_path)
        return ticket_id, ticket_title, ticket_path

    if isinstance(ticket, Path):
        ticket_path = ticket
        m = re.match(r"^(\d+)", ticket.name)
        ticket_id = f"{int(m.group(1)):02d}" if m else ticket.stem
        ticket_title = extract_title_from_file(ticket_path) if ticket_path.is_file() else ""
        return ticket_id, ticket_title, ticket_path

    raw = str(ticket).strip()
    if "/" in raw or "\\" in raw or raw.endswith(".md"):
        p = Path(raw)
        if not p.is_absolute() and root_dir:
            cand = root_dir / p
            if cand.exists():
                p = cand
        return resolve_ticket_metadata_for_spawn(p, root_dir=root_dir, feature_dir=feature_dir)

    clean = raw.lstrip("#").strip()
    if clean.lower().startswith("ticket-"):
        clean = clean[len("ticket-"):].strip()
    elif clean.lower().startswith("tiket-"):
        clean = clean[len("tiket-"):].strip()

    ticket_id = f"{int(clean):02d}" if clean.isdigit() else clean
    ticket_path = None
    ticket_title = ""

    f_dir = feature_dir or (find_feature_dir(root_dir) if root_dir else None)
    if f_dir:
        issues_dir = f_dir / "issues"
        if issues_dir.is_dir():
            matches = sorted(issues_dir.glob(f"{ticket_id}*.md"))
            if not matches and clean.isdigit():
                matches = sorted(issues_dir.glob(f"{int(clean)}*.md"))
            if matches:
                ticket_path = matches[0]
                ticket_title = extract_title_from_file(ticket_path)

    return ticket_id, ticket_title, ticket_path


def spawn_conversation_tab(
    ticket: str | Path | dict[str, Any] | Sequence[Any],
    *,
    prompt: str | None = None,
    model: str = "inherit",
    title: str | None = None,
    root_dir: Path | str | None = None,
    feature_dir: Path | str | None = None,
    feature: str | None = None,
    executable: str | Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    timeout: float = 30.0,
    rollback_on_failure: bool = True,
    display_fallback: bool = False,
) -> SpawnTabResult:
    """
    [SPAWN-01] & [ERR-SPAWN-01]:
    Spawns a fresh conversation tab for the specified ticket using 'agentapi new-conversation'.
    Captures stdout JSON and extracts conversationId UUID.
    If agentapi execution fails, missing on PATH, exits non-zero, or returns invalid payload:
    catches error, rolls back claimed tickets via unclaim protocol, and formats manual
    copy-pasteable 4-backtick bash fallback command.
    """
    resolved_root, resolved_feature = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )

    ticket_id, ticket_title, ticket_path = resolve_ticket_metadata_for_spawn(
        ticket,
        root_dir=resolved_root,
        feature_dir=resolved_feature,
    )

    resolved_model = validate_worker_model(model)

    if prompt is not None and str(prompt).strip():
        prompt_val = str(prompt).strip()
    else:
        target_for_prompt: str | Path = ticket_path if ticket_path else ticket_id
        prompt_val = build_worker_prompt(
            target_for_prompt,
            feature_dir=resolved_feature,
            root_dir=resolved_root,
        )

    if title is not None and str(title).strip():
        title_val = str(title).strip()
    else:
        if ticket_title:
            clean_title = ticket_title.strip()
            m_prefix = re.match(r"^(?:Tiket|Ticket)[-_ ]*(\d+)?[:\- ]*(.*)$", clean_title, re.IGNORECASE)
            if m_prefix and m_prefix.group(2).strip():
                clean_title = m_prefix.group(2).strip()
            title_val = f"Tiket-{ticket_id}: {clean_title}"
        else:
            title_val = f"Tiket-{ticket_id}"

    active_env = dict(os.environ) if env is None else dict(env)

    active_exec = executable
    if active_exec is None:
        active_exec = active_env.get("AGENTAPI_PATH") or active_env.get("AGENTAPI_BIN") or "agentapi"

    # [TEST-ISO-01]: Environment safeguard for test isolation.
    # Prevent executing live host agentapi binary when AGY_SPAWN_TABS=0 or when in AGY_TEST_MODE=1
    # without an explicit mock executable or AGENTAPI_BIN.
    is_live_host_agentapi = (
        executable is None
        and not active_env.get("AGENTAPI_PATH")
        and not active_env.get("AGENTAPI_BIN")
    )
    if active_env.get("AGY_SPAWN_TABS") == "0" or (active_env.get("AGY_TEST_MODE") == "1" and is_live_host_agentapi):
        fallback_block = f"````bash\n{prompt_val}\n````"
        diag_reason = (
            "AGY_SPAWN_TABS=0 environment safeguard active"
            if active_env.get("AGY_SPAWN_TABS") == "0"
            else "AGY_TEST_MODE=1 safeguard active without mock AGENTAPI_BIN"
        )
        return SpawnTabResult(
            success=False,
            ticket_id=ticket_id,
            conversation_id=None,
            fallback_command=fallback_block,
            prompt=prompt_val,
            model=resolved_model,
            title=title_val,
            diagnostic=f"Tab spawning skipped: {diag_reason}.\n{fallback_block}",
            rolled_back=[],
        )

    model_flags: list[str] = [f"--model={resolved_model}"] if resolved_model != "inherit" else []

    if isinstance(active_exec, (list, tuple)):
        base_cmd: list[str] = [str(part) for part in active_exec]
    elif isinstance(active_exec, str) and " " in active_exec:
        base_cmd = shlex.split(active_exec)
    else:
        base_cmd = [str(active_exec)]

    cmd: list[str] = base_cmd + ["new-conversation", f"--title={title_val}"] + model_flags + [prompt_val]

    try:
        # [SPAWN-03]: Enforce One-Way Tab Spawning Contract (ADR 0049) before dispatching agentapi
        enforce_one_way_contract(prompt_val, raise_on_violation=True)

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=active_env,
            cwd=str(resolved_root),
        )
        if proc.returncode != 0:
            err_txt = proc.stderr.strip() or proc.stdout.strip()
            raise subprocess.CalledProcessError(
                proc.returncode,
                cmd,
                output=proc.stdout,
                stderr=proc.stderr,
            )

        conv_id = extract_conversation_id_from_payload(proc.stdout)
        if not conv_id:
            raise ValueError(f"No conversationId found in agentapi response: {proc.stdout.strip()}")

        diagnostic = f"Conversation tab spawned successfully for ticket {ticket_id} (conversationId: {conv_id})."
        return SpawnTabResult(
            success=True,
            ticket_id=ticket_id,
            conversation_id=conv_id,
            fallback_command=None,
            prompt=prompt_val,
            model=resolved_model,
            title=title_val,
            diagnostic=diagnostic,
            rolled_back=[],
        )
    except Exception as exc:
        if isinstance(exc, FileNotFoundError):
            reason = f"agentapi executable not found: {cmd[0]}"
        elif isinstance(exc, subprocess.CalledProcessError):
            err_txt = (exc.stderr or "").strip() or (exc.output or "").strip() or f"exit code {exc.returncode}"
            reason = f"agentapi exited with code {exc.returncode}: {err_txt}"
        elif isinstance(exc, subprocess.TimeoutExpired):
            reason = f"agentapi timed out after {exc.timeout}s"
        elif isinstance(exc, ValueError):
            reason = str(exc)
        else:
            reason = f"{type(exc).__name__}: {exc}"

        rolled_back: list[str] = []
        if rollback_on_failure:
            unclaim_res = unclaim_tickets_atomic(
                [ticket_id],
                root_dir=resolved_root,
                feature=feature,
                feature_dir=resolved_feature,
            )
            rolled_back = unclaim_res.unclaimed_tickets if unclaim_res.unclaimed_tickets else [ticket_id]

        fallback_block = f"````bash\n{prompt_val}\n````"
        diagnostic = (
            f"🛑 [ERR-SPAWN-FAILED] Failed to spawn conversation tab for ticket {ticket_id}: {reason}\n"
            f"Ticket {ticket_id} has been rolled back to ready-for-agent.\n"
            f"Execute the following manual command in a new tab:\n\n"
            f"{fallback_block}"
        )
        if display_fallback:
            sys.stderr.write(diagnostic + "\n")

        return SpawnTabResult(
            success=False,
            ticket_id=ticket_id,
            conversation_id=None,
            fallback_command=fallback_block,
            prompt=prompt_val,
            model=resolved_model,
            title=title_val,
            diagnostic=diagnostic,
            rolled_back=rolled_back,
        )


DEFAULT_SAFE_CONCURRENCY: int = 1
DEFAULT_MAX_CONCURRENCY: int = 5


def _clean_ticket_title(raw_title: str, ticket_id: str) -> str:
    """
    Cleans raw ticket title by stripping redundant Ticket-NN prefixes, markdown headers, and symbols.
    """
    clean = raw_title.strip()
    if clean.startswith("#"):
        clean = clean.lstrip("#").strip()
    prefix_match = re.match(
        r"^(?:ticket|tiket)[-_ ]*\d+[:\- ]*(.*)$", clean, re.IGNORECASE
    )
    if prefix_match and prefix_match.group(1).strip():
        clean = prefix_match.group(1).strip()
    numeric_match = re.match(r"^\d+[:\- ]*(.*)$", clean)
    if numeric_match and numeric_match.group(1).strip():
        clean = numeric_match.group(1).strip()
    if not clean or clean.lower() in (f"ticket-{ticket_id.lower()}", f"tiket-{ticket_id.lower()}"):
        clean = f"Ticket {ticket_id}"
    return clean


def render_command_center_feedback(
    results: Sequence[SpawnTabResult] | Mapping[str, str] | SpawnTabResult,
    *,
    failed_results: Sequence[SpawnTabResult] | None = None,
    root_dir: Path | str | None = None,
    feature_dir: Path | str | None = None,
    feature: str | None = None,
    include_advisory: bool | None = None,
    advisory_text: str | None = None,
) -> str:
    """
    [FEED-01] & [EDGE-FEED-01]:
    Renders Command Center feedback output for spawned conversation worker tabs.
    - Formats clickable conversation links as [Ticket-<NN>: <Title>](conversation://<conversation-id>)
    - Synthesizes a structured Markdown status table of worker tabs
    - Includes multi-tab Concurrency Advisory when >1 worker tabs are active
    - Handles partial spawn failures gracefully: emits active links for succeeded tickets,
      rolls back failed tickets to ready-for-agent, and outputs copy-pasteable 4-backtick manual fallbacks.
    - Concludes turn under Recommend-and-Stop.
    """
    resolved_root, resolved_feature = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )

    succeeded: list[SpawnTabResult] = []
    failed: list[SpawnTabResult] = []

    if isinstance(results, SpawnTabResult):
        if results.success:
            succeeded.append(results)
        else:
            failed.append(results)
    elif isinstance(results, Mapping):
        for tid, cid in results.items():
            tid_clean, t_title, _ = resolve_ticket_metadata_for_spawn(
                str(tid), root_dir=resolved_root, feature_dir=resolved_feature
            )
            succeeded.append(
                SpawnTabResult(
                    success=True,
                    ticket_id=tid_clean,
                    conversation_id=str(cid),
                    title=t_title or f"Ticket-{tid_clean}",
                )
            )
    elif isinstance(results, Sequence):
        for item in results:
            if isinstance(item, SpawnTabResult):
                if item.success:
                    succeeded.append(item)
                else:
                    failed.append(item)
            elif isinstance(item, tuple) and len(item) == 2:
                tid, cid = item
                tid_clean, t_title, _ = resolve_ticket_metadata_for_spawn(
                    str(tid), root_dir=resolved_root, feature_dir=resolved_feature
                )
                succeeded.append(
                    SpawnTabResult(
                        success=True,
                        ticket_id=tid_clean,
                        conversation_id=str(cid),
                        title=t_title or f"Ticket-{tid_clean}",
                    )
                )

    if failed_results:
        for f in failed_results:
            if isinstance(f, SpawnTabResult):
                failed.append(f)

    # [EDGE-FEED-01]: Ensure failed tickets are rolled back to ready-for-agent
    for f in failed:
        if not f.rolled_back:
            unclaim_res = unclaim_tickets_atomic([f.ticket_id], root_dir=resolved_root)
            f.rolled_back = unclaim_res.unclaimed_tickets if unclaim_res.unclaimed_tickets else [f.ticket_id]
        if not f.fallback_command:
            prompt_val = f.prompt
            if not prompt_val:
                tid_clean, _, t_path = resolve_ticket_metadata_for_spawn(
                    f.ticket_id, root_dir=resolved_root, feature_dir=resolved_feature
                )
                prompt_val = build_worker_prompt(
                    t_path or tid_clean,
                    feature_dir=resolved_feature,
                    root_dir=resolved_root,
                )
            f.fallback_command = f"````bash\n{prompt_val}\n````"

    lines: list[str] = []

    # Section 1: Outcome header
    if succeeded and not failed:
        if len(succeeded) == 1:
            s = succeeded[0]
            lines.append(
                f"🚀 Successfully spawned worker tab for ticket {s.ticket_id} (conversationId: {s.conversation_id})."
            )
        else:
            spawned_ids = ", ".join(s.ticket_id for s in succeeded)
            lines.append(f"🚀 Successfully spawned {len(succeeded)} worker tabs: {spawned_ids}")
    elif succeeded and failed:
        lines.append(
            f"⚠️ [WARN-PARTIAL-SPAWN] Partial tab spawn completed with {len(succeeded)} worker launched and {len(failed)} failure."
        )
    elif failed and not succeeded:
        lines.append(
            f"🛑 [ERR-SPAWN-FAILED] Failed to spawn worker tabs ({len(failed)} failures)."
        )
    else:
        lines.append("ℹ️ No worker tabs spawned.")

    # Section 2: Active Worker Links
    succeeded_links: list[tuple[str, str, str]] = []
    for s in succeeded:
        nn = f"{int(s.ticket_id):02d}" if s.ticket_id.isdigit() else s.ticket_id
        raw_title = s.title
        if not raw_title:
            _, raw_title, _ = resolve_ticket_metadata_for_spawn(
                s.ticket_id, root_dir=resolved_root, feature_dir=resolved_feature
            )
        clean_title = _clean_ticket_title(raw_title, nn)
        link = f"[Ticket-{nn}: {clean_title}](conversation://{s.conversation_id})"
        succeeded_links.append((f"Ticket-{nn}", clean_title, link))

    if succeeded_links:
        lines.append("\n**Active Worker Conversations:**")
        for _, _, link in succeeded_links:
            lines.append(f"- {link}")

    # Section 3: Structured Summary Table
    lines.append("\n### Worker Tabs Summary")
    lines.append("| Ticket | Title | Status | Worker Conversation |")
    lines.append("| :--- | :--- | :--- | :--- |")

    for tag, ctitle, link in succeeded_links:
        lines.append(f"| {tag} | {ctitle} | 🟡 in-progress | {link} |")

    for f in failed:
        f_nn = f"{int(f.ticket_id):02d}" if f.ticket_id.isdigit() else f.ticket_id
        f_raw_title = f.title
        if not f_raw_title:
            _, f_raw_title, _ = resolve_ticket_metadata_for_spawn(
                f.ticket_id, root_dir=resolved_root, feature_dir=resolved_feature
            )
        f_clean_title = _clean_ticket_title(f_raw_title, f_nn)
        lines.append(
            f"| Ticket-{f_nn} | {f_clean_title} | ⏳ ready-for-agent | ❌ Spawn Failed (Rolled Back) |"
        )

    # Section 4: Concurrency Advisory (if multi-ticket)
    should_include_advisory = (
        include_advisory if include_advisory is not None else (len(succeeded) > 1)
    )
    if should_include_advisory and len(succeeded) > 1:
        advisory = advisory_text or format_concurrency_advisory([s.ticket_id for s in succeeded])
        lines.append(f"\n{advisory}")

    # Section 5: Failed Tickets Rollback Notice & Manual Fallback Command
    if failed:
        for f in failed:
            f_nn = f"{int(f.ticket_id):02d}" if f.ticket_id.isdigit() else f.ticket_id
            lines.append(
                f"\n🛑 Ticket {f_nn} has been rolled back to ready-for-agent due to spawn failure."
            )
            lines.append(
                f"Execute the following manual command in a new tab:\n\n{f.fallback_command}"
            )

    # Section 6: Recommend-and-Stop Turn Conclusion
    lines.append(
        "\nExecution running in isolated tab under One-Way Contract (ADR 0049).\n"
        "Recommend-and-Stop: Worker tabs launched. Await operator inspection before subsequent actions."
    )

    return "\n".join(lines)


def format_concurrency_advisory(
    targets: Sequence[str] | None = None,
    *,
    count: int | None = None,
) -> str:
    """
    [CONC-02]: Formats a prominent Concurrency Advisory notice for multi-ticket worker tab spawns.
    Alerts the operator that concurrent workers share the physical working tree and git index,
    and advises ensuring orthogonal module seams to prevent git index lock contention and workspace thrashing.
    """
    tickets_list = [str(t).strip() for t in (targets or []) if str(t).strip()]
    n = count if count is not None else len(tickets_list)
    targets_str = f" for tickets: {', '.join(tickets_list)}" if tickets_list else ""
    return (
        "> [!WARNING] **Concurrency Advisory: Shared Working Tree Risks**\n"
        f"> Concurrent worker tabs{targets_str} share the physical working tree and git index.\n"
        "> Ensure parallel tickets touch orthogonal module seams to prevent git index lock contention and workspace thrashing."
    )


class SpawningTurnResult(str):
    """
    [ERR-FEED-01] & [TERM-01]:
    Structured outcome of the Command Center spawn turn finalization.
    Inherits from str for complete backwards compatibility (string slicing, assertion, printing),
    while exposing structured metadata attributes: success, is_success, exit_code, code,
    recovery_warning, has_recovery_warning, succeeded_tickets, failed_tickets, message, and feedback.
    """
    success: bool
    is_success: bool
    recovery_warning: str | None
    has_recovery_warning: bool
    succeeded_tickets: list[str]
    failed_tickets: list[str]
    exit_code: int
    code: int
    message: str

    def __new__(
        cls,
        feedback: str,
        *,
        success: bool = True,
        recovery_warning: str | None = None,
        has_recovery_warning: bool = False,
        succeeded_tickets: Sequence[str] | None = None,
        failed_tickets: Sequence[str] | None = None,
        exit_code: int = 0,
    ) -> SpawningTurnResult:
        obj = super().__new__(cls, feedback)
        obj.success = success
        obj.is_success = success
        obj.recovery_warning = recovery_warning
        obj.has_recovery_warning = has_recovery_warning or bool(recovery_warning)
        obj.succeeded_tickets = list(succeeded_tickets or [])
        obj.failed_tickets = list(failed_tickets or [])
        obj.exit_code = exit_code
        obj.code = exit_code
        obj.message = feedback
        return obj

    @property
    def feedback(self) -> str:
        return str(self)

    def __bool__(self) -> bool:
        return self.success and bool(str(self).strip())

    def __eq__(self, other: object) -> bool:
        if isinstance(other, bool):
            return self.success == other
        res = super().__eq__(other)
        if res is NotImplemented:
            return False
        return bool(res)


def finalize_spawning_turn(
    results: Sequence[SpawnTabResult] | Mapping[str, str] | SpawnTabResult,
    *,
    failed_results: Sequence[SpawnTabResult] | None = None,
    root_dir: Path | str | None = None,
    feature_dir: Path | str | None = None,
    feature: str | None = None,
    include_advisory: bool | None = None,
    advisory_text: str | None = None,
    sync_task_graph: bool = True,
    validator: ManifestValidator | None = None,
) -> SpawningTurnResult:
    """
    [ERR-FEED-01] & [TERM-01]:
    Finalizes the Command Center spawning turn under Recommend-and-Stop:
    - Synchronizes .scratch/<feature-slug>/task-graph.md to reflect claimed ticket states.
    - Catches task-graph write corruptions, permission locks, and schema damage ([ERR-DASH-01]).
    - Executes automated schema healing directly from authoritative issues/ tickets.
    - Attempts permission restoration (chmod) on filesystem write locks without crashing.
    - Renders active clickable conversation links ([Ticket-<NN>: <Title>](conversation://<conversation-id>))
      so that spawned worker tabs are never orphaned.
    - Concludes turn strictly under Recommend-and-Stop with zero subsequent tool calls
      or speculative downstream prompt generation.
    """
    resolved_root, resolved_feature = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )

    succeeded: list[SpawnTabResult] = []
    failed: list[SpawnTabResult] = []

    if isinstance(results, SpawnTabResult):
        if results.success:
            succeeded.append(results)
        else:
            failed.append(results)
    elif isinstance(results, Mapping):
        for tid, cid in results.items():
            tid_clean, t_title, _ = resolve_ticket_metadata_for_spawn(
                str(tid), root_dir=resolved_root, feature_dir=resolved_feature
            )
            succeeded.append(
                SpawnTabResult(
                    success=True,
                    ticket_id=tid_clean,
                    conversation_id=str(cid),
                    title=t_title or f"Ticket-{tid_clean}",
                )
            )
    elif isinstance(results, Sequence):
        for item in results:
            if isinstance(item, SpawnTabResult):
                if item.success:
                    succeeded.append(item)
                else:
                    failed.append(item)
            elif isinstance(item, tuple) and len(item) == 2:
                tid, cid = item
                tid_clean, t_title, _ = resolve_ticket_metadata_for_spawn(
                    str(tid), root_dir=resolved_root, feature_dir=resolved_feature
                )
                succeeded.append(
                    SpawnTabResult(
                        success=True,
                        ticket_id=tid_clean,
                        conversation_id=str(cid),
                        title=t_title or f"Ticket-{tid_clean}",
                    )
                )

    if failed_results:
        for f in failed_results:
            if isinstance(f, SpawnTabResult):
                failed.append(f)

    recovery_warnings: list[str] = []
    has_recovery_warning = False
    v = validator or ManifestValidator()

    # [ERR-FEED-01]: Task graph synchronization and automated corruption/permission recovery
    if sync_task_graph and resolved_feature:
        tg_candidates = [
            resolved_feature / "task-graph.md",
            resolved_feature.parent / "task-graph.md" if resolved_feature.name == "issues" else None,
            resolved_root / "task-graph.md",
            resolved_root / ".scratch" / resolved_feature.name / "task-graph.md",
        ]
        tg_path: Path | None = next((c for c in tg_candidates if c and c.is_file()), None)
        if not tg_path and resolved_feature:
            tg_path = resolved_feature / "task-graph.md"

        if tg_path and tg_path.is_dir():
            has_recovery_warning = True
            recovery_warnings.append(
                f"⚠️ [ERR-DASH-01] Task graph path '{tg_path.name}' is a directory, not a regular file. "
                f"Actionable Recovery: Remove directory '{tg_path}' and recreate task-graph.md."
            )
        elif tg_path and not tg_path.exists():
            has_recovery_warning = True
            recovery_warnings.append(
                f"⚠️ [ERR-DASH-01] Missing task graph '{tg_path.name}' detected in feature directory. "
                f"Initiating automatic on-disk recovery from authoritative ticket files."
            )
            try:
                _sync_dashboard_via_agy_matt(resolved_feature, tg_path=tg_path, raise_on_error=True)
            except Exception as exc:
                recovery_warnings.append(
                    f"⚠️ [ERR-DASH-01] Filesystem write failure encountered when creating task graph '{tg_path.name}': {exc}. "
                    f"Actionable Recovery: Ensure parent directory '{tg_path.parent}' is writable."
                )

        if tg_path and tg_path.is_file():
            # Step 1: Detect schema corruption and execute automatic schema healing
            tg_content: str | None = None
            try:
                tg_content = tg_path.read_text(encoding="utf-8")
            except Exception as exc:
                has_recovery_warning = True
                try:
                    os.chmod(tg_path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
                    tg_content = tg_path.read_text(encoding="utf-8")
                except Exception as chmod_exc:
                    recovery_warnings.append(
                        f"⚠️ [ERR-DASH-01] Filesystem permission lock encountered when accessing task graph '{tg_path.name}': {exc}. "
                        f"Automated recovery attempted (chmod failed: {chmod_exc}). "
                        f"Actionable Recovery: Run 'chmod u+rw {tg_path}' to restore permissions."
                    )

            if tg_content is not None:
                is_valid = True
                schema_errors: list[str] = []
                if "validate_task_graph_schema" in globals() and callable(globals()["validate_task_graph_schema"]):
                    is_valid, schema_errors = validate_task_graph_schema(tg_content, validator=v)
                else:
                    if not tg_content.strip() or "## Stage II" not in tg_content:
                        is_valid = False
                        schema_errors = ["Missing Stage II header or empty content"]

                if not is_valid:
                    has_recovery_warning = True
                    err_summary = "; ".join(schema_errors) if schema_errors else "malformed schema"
                    diag = (
                        f"⚠️ [ERR-DASH-01] Corrupted task-graph schema detected, initiating automatic on-disk recovery. "
                        f"Malformed task graph schema rejected in {tg_path.name}: {err_summary}. "
                        f"Actionable Recovery: Regenerated Dual-Layer Clustered Subgraph Cockpit from authoritative ticket files."
                    )
                    recovery_warnings.append(diag)
                    try:
                        _sync_dashboard_via_agy_matt(resolved_feature, tg_path=tg_path, raise_on_error=True)
                    except Exception:
                        try:
                            os.chmod(tg_path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
                            _sync_dashboard_via_agy_matt(resolved_feature, tg_path=tg_path, raise_on_error=True)
                        except Exception as inner_exc:
                            recovery_warnings.append(
                                f"⚠️ [ERR-DASH-01] Filesystem write failure encountered when updating task graph '{tg_path.name}': {inner_exc}. "
                                f"Actionable Recovery: Run 'chmod u+w {tg_path}' to restore write permissions."
                            )

            # Step 2: Synchronize ticket states into task-graph.md with permission recovery
            for s in succeeded:
                try:
                    _sync_dashboard_via_agy_matt(
                        resolved_feature,
                        tg_path=tg_path,
                        ticket_updates={s.ticket_id: ("in-progress", None)},
                        raise_on_error=True,
                    )
                except Exception as exc:
                    has_recovery_warning = True
                    recovered = False
                    try:
                        os.chmod(tg_path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
                        _sync_dashboard_via_agy_matt(
                            resolved_feature,
                            tg_path=tg_path,
                            ticket_updates={s.ticket_id: ("in-progress", None)},
                            raise_on_error=True,
                        )
                        recovered = True
                    except Exception:
                        recovered = False

                    if recovered:
                        recovery_warnings.append(
                            f"⚠️ [ERR-DASH-01] Filesystem write failure / permission lock encountered on '{tg_path.name}'. "
                            f"Automated recovery executed (write permissions restored and task graph synchronized)."
                        )
                    else:
                        recovery_warnings.append(
                            f"⚠️ [ERR-DASH-01] Filesystem write failure encountered when updating task graph '{tg_path.name}' for ticket {s.ticket_id}: {exc}. "
                            f"Automated recovery attempted. Actionable Recovery: Run 'chmod u+w {tg_path}' to restore write permissions."
                        )

            for f in failed:
                try:
                    _sync_dashboard_via_agy_matt(
                        resolved_feature,
                        tg_path=tg_path,
                        ticket_updates={f.ticket_id: ("ready-for-agent", None)},
                        raise_on_error=True,
                    )
                except Exception as exc:
                    has_recovery_warning = True
                    recovered = False
                    try:
                        os.chmod(tg_path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
                        _sync_dashboard_via_agy_matt(
                            resolved_feature,
                            tg_path=tg_path,
                            ticket_updates={f.ticket_id: ("ready-for-agent", None)},
                            raise_on_error=True,
                        )
                        recovered = True
                    except Exception:
                        recovered = False

                    if recovered:
                        recovery_warnings.append(
                            f"⚠️ [ERR-DASH-01] Filesystem write failure / permission lock encountered on '{tg_path.name}'. "
                            f"Automated recovery executed (write permissions restored and task graph synchronized)."
                        )
                    else:
                        recovery_warnings.append(
                            f"⚠️ [ERR-DASH-01] Filesystem write failure encountered when updating task graph '{tg_path.name}' for ticket {f.ticket_id}: {exc}. "
                            f"Automated recovery attempted. Actionable Recovery: Run 'chmod u+w {tg_path}' to restore write permissions."
                        )

    # [DISARM-02]: Record Command Center standby disarm state and token so Stop hook does not block turn conclusion
    if resolved_feature and succeeded:
        cc_conv_id = (
            os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
            or os.environ.get("COMMAND_CENTER_CONV_ID")
            or os.environ.get("COMMAND_CENTER_CONVERSATION_ID")
            or os.environ.get("ANTIGRAVITY_COMMAND_CENTER_CONV_ID")
            or ""
        ).strip()
        exec_state_path = resolved_feature / "execution-state.json"
        state_payload: dict[str, Any] = {
            "activeStage": "SPAWNED_STANDBY",
            "commandCenterStandby": True,
            "spawnedTickets": [s.ticket_id for s in succeeded],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if cc_conv_id:
            state_payload["commandCenterConvId"] = cc_conv_id

        if exec_state_path.is_file():
            try:
                existing_state = json.loads(exec_state_path.read_text(encoding="utf-8"))
                if isinstance(existing_state, dict):
                    existing_state.update(state_payload)
                    state_payload = existing_state
            except Exception:
                pass
        try:
            exec_state_path.write_text(json.dumps(state_payload, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass

        if cc_conv_id:
            session_file = resolved_feature / "session.json"
            if session_file.is_file():
                try:
                    s_data = json.loads(session_file.read_text(encoding="utf-8"))
                    if isinstance(s_data, dict):
                        s_data["commandCenterConvId"] = cc_conv_id
                        session_file.write_text(json.dumps(s_data, indent=2) + "\n", encoding="utf-8")
                except Exception:
                    pass

        try:
            disarm_file = resolved_feature / ".spawn_disarm"
            disarm_file.write_text(
                json.dumps({
                    "spawnedTickets": [s.ticket_id for s in succeeded],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "commandCenterStandby": True,
                }) + "\n",
                encoding="utf-8",
            )
        except OSError:
            pass

    # Render base Command Center feedback (links, table, advisory, rollback, Recommend-and-Stop)
    feedback = render_command_center_feedback(
        succeeded,
        failed_results=failed,
        root_dir=resolved_root,
        feature_dir=resolved_feature,
        include_advisory=include_advisory,
        advisory_text=advisory_text,
    )

    warn_block = ""
    if recovery_warnings:
        unique_warnings: list[str] = []
        for w in recovery_warnings:
            if w not in unique_warnings:
                unique_warnings.append(w)
        warn_block = "\n\n".join(unique_warnings)
        feedback = f"{warn_block}\n\n{feedback}"

    return SpawningTurnResult(
        feedback,
        success=True,
        recovery_warning=warn_block if recovery_warnings else None,
        has_recovery_warning=has_recovery_warning or bool(recovery_warnings),
        succeeded_tickets=[s.ticket_id for s in succeeded],
        failed_tickets=[f.ticket_id for f in failed],
        exit_code=0,
    )


class BatchGovernorResult:
    """
    Structured outcome of the Concurrency Batch Governor ([ERR-CONC-01]).
    Carries allowed status, candidate ticket count, threshold, diagnostic message, and force flag.
    """
    allowed: bool
    ticket_count: int
    threshold: int
    diagnostic: str
    forced: bool

    def __init__(
        self,
        allowed: bool,
        ticket_count: int,
        threshold: int,
        diagnostic: str = "",
        forced: bool = False,
    ) -> None:
        self.allowed = allowed
        self.ticket_count = ticket_count
        self.threshold = threshold
        self.diagnostic = diagnostic
        self.forced = forced

    def __bool__(self) -> bool:
        return self.allowed

    def __iter__(self) -> Iterator[bool | str]:
        return iter((self.allowed, self.diagnostic))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, BatchGovernorResult):
            return self.allowed == other.allowed and self.ticket_count == other.ticket_count
        if isinstance(other, bool):
            return self.allowed == other
        return False


def check_concurrency_governor(
    targets: Sequence[str],
    *,
    is_frontier: bool = False,
    threshold: int = DEFAULT_MAX_CONCURRENCY,
    force: bool = False,
) -> BatchGovernorResult:
    """
    [ERR-CONC-01]: Evaluates candidate ticket batch size against safe concurrency limit.
    Caps simultaneous tab spawning at 5 tickets to prevent git index locking and CPU/memory thrashing.
    If ticket count exceeds safe concurrency threshold (>5 tabs) without explicit operator override (--force),
    halts unbounded spawning to prevent git index lock contention and workspace thrashing.
    """
    tickets_list = list(targets)
    count = len(tickets_list)

    if count <= threshold:
        diag = f"Concurrency governor permitted: batch size {count} within safe threshold ({threshold})."
        return BatchGovernorResult(
            allowed=True,
            ticket_count=count,
            threshold=threshold,
            diagnostic=diag,
            forced=False,
        )

    if force:
        diag = (
            f"Concurrency governor permitted via operator override (--force): "
            f"batch size {count} exceeds safe threshold ({threshold})."
        )
        return BatchGovernorResult(
            allowed=True,
            ticket_count=count,
            threshold=threshold,
            diagnostic=diag,
            forced=True,
        )

    source_desc = "unblocked frontier" if is_frontier else "requested batch"
    batching_hint = (
        "Safe execution requires explicit batching (e.g. '--limit 5' or explicit ticket IDs) "
        "or operator override ('--force')."
        if is_frontier
        else "Safe execution requires explicit batching (e.g. up to 5 tickets) or operator override ('--force')."
    )
    diagnostic = (
        f"🛑 [ERR-CONC-01] Excessive concurrency risk: {source_desc} contains {count} parallel tickets "
        f"(>5 concurrent tabs threshold: {threshold}).\n"
        "Automatic unbounded spawning halted to prevent git index lock contention and workspace thrashing.\n"
        f"{batching_hint}"
    )
    return BatchGovernorResult(
        allowed=False,
        ticket_count=count,
        threshold=threshold,
        diagnostic=diagnostic,
        forced=False,
    )


def detect_seam_collisions(
    targets: Sequence[str] | str,
    root_dir: Path | str | None = None,
    tickets: dict[str, dict[str, Any]] | None = None,
    feature_dir: Path | None = None,
    *,
    feature: str | None = None,
) -> SeamCollisionResult:
    """
    [ERR-CONC-02]: Inspects the **Seam:** metadata of all candidate tickets.
    If two or more candidate tickets declare the same physical source file, detects seam collision,
    strictly rejects simultaneous multi-tab dispatch with 🛑 [ERR-SEAM-COLLISION], and
    automatically falls back to sequential execution by launching only the primary (first) ticket
    and leaving colliding tickets in 'ready-for-agent'.
    """
    target_list = [targets] if isinstance(targets, str) else list(targets or [])
    if not target_list:
        return SeamCollisionResult(
            has_collision=False,
            diagnostic="No target tickets specified.",
            collisions={},
            colliding_tickets=[],
            deferred_tickets=[],
            allowed_targets=[],
            primary_ticket=None,
        )

    normalized_targets = parse_targets(target_list)
    if not normalized_targets and target_list:
        for t in target_list:
            clean = str(t).strip().lstrip("#")
            if clean:
                normalized_targets.append(f"{int(clean):02d}" if clean.isdigit() else clean)

    if len(normalized_targets) <= 1:
        primary = normalized_targets[0] if normalized_targets else None
        return SeamCollisionResult(
            has_collision=False,
            diagnostic="Single ticket execution; no seam collisions possible.",
            collisions={},
            colliding_tickets=[],
            deferred_tickets=[],
            allowed_targets=list(normalized_targets),
            primary_ticket=primary,
        )

    root_path, feat_dir = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )

    if tickets is None and feat_dir and (feat_dir / "issues").is_dir():
        tickets = scan_feature_tickets(feat_dir)

    ticket_seam_files: dict[str, str] = {}
    for tid in normalized_targets:
        seam_file = ""
        # 1. Check pre-scanned tickets dictionary if available
        if tickets and tid in tickets:
            tdata = tickets[tid]
            seam_file = tdata.get("seam_file", "")
            if not seam_file and "seam" in tdata:
                seam_file = extract_seam_file_path(tdata["seam"], root_dir=root_path)

        # 2. If not found in tickets, read from file on disk
        if not seam_file:
            try:
                _, _, tpath = resolve_ticket_metadata_for_spawn(tid, root_dir=root_path, feature_dir=feat_dir)
                if tpath and tpath.is_file():
                    content = tpath.read_text(encoding="utf-8")
                    m_seam = re.search(r"\*\*Seam:\*\*\s*([^\n\r]+)", content, re.IGNORECASE)
                    if not m_seam:
                        m_seam = re.search(r"^(?:seam|target[-_]seam):\s*([^\n\r]+)", content, re.IGNORECASE | re.MULTILINE)
                    if m_seam:
                        seam_file = extract_seam_file_path(m_seam.group(1), root_dir=root_path)
            except Exception:
                pass

        if seam_file:
            ticket_seam_files[tid] = seam_file

    # Group tickets by physical seam file
    seam_to_tickets: dict[str, list[str]] = {}
    for tid, sfile in ticket_seam_files.items():
        seam_to_tickets.setdefault(sfile, []).append(tid)

    # Detect collisions: any seam file declared by 2 or more tickets
    collisions: dict[str, list[str]] = {
        sfile: tids for sfile, tids in seam_to_tickets.items() if len(tids) > 1
    }

    if not collisions:
        return SeamCollisionResult(
            has_collision=False,
            diagnostic="No seam collisions detected across candidate tickets.",
            collisions={},
            colliding_tickets=[],
            deferred_tickets=[],
            allowed_targets=list(normalized_targets),
            primary_ticket=normalized_targets[0] if normalized_targets else None,
        )

    # Collect colliding tickets and determine primary vs deferred
    colliding_tickets: list[str] = []
    all_colliding_set: set[str] = set()
    for tids in collisions.values():
        for t in tids:
            if t not in all_colliding_set:
                all_colliding_set.add(t)
                colliding_tickets.append(t)

    # Primary ticket is the first ticket in the candidate list
    primary_ticket = normalized_targets[0]
    # Deferred tickets are any colliding tickets other than primary
    deferred_tickets = [t for t in normalized_targets if t != primary_ticket and t in all_colliding_set]
    # Sequential fallback: launch only the primary ticket
    allowed_targets = [primary_ticket]

    # Format actionable collision error [ERR-SEAM-COLLISION]
    lines = [
        "🛑 [ERR-SEAM-COLLISION] Physical seam file collision detected across candidate tickets:",
    ]
    for sfile, tids in collisions.items():
        lines.append(f"  - Shared physical file: '{sfile}' declared by tickets: {', '.join(tids)}")
    lines.append(
        "Concurrent editing of the same physical file causes workspace thrashing and git lock contention."
    )
    lines.append(
        f"Simultaneous multi-tab dispatch rejected; falling back to sequential execution: "
        f"launching only primary ticket {primary_ticket}, leaving colliding ticket(s) {', '.join(deferred_tickets)} in 'ready-for-agent'."
    )
    diagnostic = "\n".join(lines)

    return SeamCollisionResult(
        has_collision=True,
        diagnostic=diagnostic,
        collisions=collisions,
        colliding_tickets=colliding_tickets,
        deferred_tickets=deferred_tickets,
        allowed_targets=allowed_targets,
        primary_ticket=primary_ticket,
    )


def handle_reactive_signal(
    signal_message: str,
    *,
    root_dir: Path | str | None = None,
    feature_dir: Path | str | None = None,
    feature: str | None = None,
    auto: bool = False,
    executable: str | Sequence[str] | None = None,
    model: str | None = None,
    verify_head: bool = True,
) -> ReactiveSignalResult:
    """
    [REAC-SPAWN-01]: Handles inbound reactive system message:
    'DONE:<ticketId> commit=<commitSha>'
    1. Verifies commit on HEAD (or via git rev-parse).
    2. Updates task-graph.md on disk (Status: resolved) and updates ticket frontmatter in issues/.
    3. Calculates newly unblocked active frontier.
    4. If auto=True and active frontier is not empty:
       Autonomously claims and spawns the next unblocked ticket via agentapi new-conversation.
    """
    clean_msg = signal_message.strip().strip("'\"").strip()
    m = re.search(
        r"DONE:(?:ticket-|issue-|#)?([0-9]{1,3}|[a-zA-Z0-9_-]+)\s+commit=([0-9a-fA-F]+)",
        clean_msg,
        re.IGNORECASE,
    )
    if not m:
        m = re.search(
            r"SIGNAL_RECEIVED:\s*Ticket\s*(?:ticket-|issue-|#)?([0-9]{1,3}|[a-zA-Z0-9_-]+)\s+completed\s*\(commit:\s*([0-9a-fA-F]+)\)",
            clean_msg,
            re.IGNORECASE,
        )
    if not m:
        return ReactiveSignalResult(
            success=False,
            diagnostic=f"Invalid signal message format: '{signal_message}'. Expected 'DONE:<ticketId> commit=<commitSha>' or 'SIGNAL_RECEIVED: Ticket <ticketId> completed (commit: <commitSha>)'.",
        )

    raw_id = m.group(1).strip()
    raw_sha = m.group(2).strip()

    m_id = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", raw_id)
    canonical_id = f"{int(m_id.group(1)):02d}" if m_id else raw_id
    commit_sha = raw_sha

    resolved_root, resolved_feature = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )

    # 1. Verify commit on HEAD
    commit_verified = False
    head_sha = ""
    if verify_head:
        try:
            head_proc = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(resolved_root),
                capture_output=True,
                text=True,
                timeout=5,
            )
            if head_proc.returncode == 0:
                head_sha = head_proc.stdout.strip()
                if (
                    head_sha.lower().startswith(commit_sha.lower())
                    or commit_sha.lower().startswith(head_sha.lower())
                ):
                    commit_verified = True
                else:
                    check_proc = subprocess.run(
                        ["git", "merge-base", "--is-ancestor", commit_sha, "HEAD"],
                        cwd=str(resolved_root),
                        capture_output=True,
                        text=True,
                        timeout=5,
                    )
                    if check_proc.returncode == 0:
                        commit_verified = True
                    else:
                        v_proc = subprocess.run(
                            ["git", "rev-parse", "--verify", f"{commit_sha}^{{commit}}"],
                            cwd=str(resolved_root),
                            capture_output=True,
                            text=True,
                            timeout=5,
                        )
                        if v_proc.returncode == 0:
                            commit_verified = True
        except Exception:
            pass

        if not commit_verified:
            diag = (
                f"Commit '{commit_sha}' verification failed on HEAD "
                f"(HEAD is '{head_sha}' in {resolved_root})."
            )
            return ReactiveSignalResult(
                success=False,
                ticket_id=canonical_id,
                commit_sha=commit_sha,
                commit_verified=False,
                diagnostic=diag,
            )
    else:
        commit_verified = True

    # 2. Update task-graph.md on disk and ticket frontmatter in issues/
    tg_updated = False
    if resolved_feature:
        tg_candidates = [
            resolved_feature / "task-graph.md",
            resolved_root / "task-graph.md",
            resolved_root / ".scratch" / resolved_feature.name / "task-graph.md",
        ]
        tg_path = next((c for c in tg_candidates if c.is_file()), None)
        if not tg_path:
            tg_path = resolved_feature / "task-graph.md"

        # Update ticket frontmatter in issues/ first, then re-render task-graph.md via agy_matt
        issues_dir = resolved_feature / "issues"
        if issues_dir.is_dir():
            for ticket_file in issues_dir.glob("*.md"):
                m_tf = re.match(r"^(?:ticket-|issue-|#)?([0-9]{1,3})", ticket_file.name)
                if m_tf and f"{int(m_tf.group(1)):02d}" == canonical_id:
                    try:
                        v = ManifestValidator()
                        v.update_ticket_status(ticket_file, "resolved", commit_sha=commit_sha)
                    except Exception:
                        try:
                            tf_text = ticket_file.read_text(encoding="utf-8")
                            new_tf_text = re.sub(
                                r"(?m)^(status\s*:\s*).*$",
                                r"\g<1>resolved",
                                tf_text,
                                count=1,
                                flags=re.IGNORECASE,
                            )
                            if new_tf_text != tf_text:
                                ticket_file.write_text(new_tf_text, encoding="utf-8")
                        except Exception:
                            pass

        try:
            tg_updated = _sync_dashboard_via_agy_matt(
                resolved_feature,
                tg_path=tg_path,
                ticket_updates={canonical_id: ("resolved", commit_sha or None)},
                raise_on_error=False,
            )
        except Exception:
            tg_updated = False

    # 3. Calculate newly unblocked active frontier
    unblocked_frontier = resolve_active_frontier(
        root_dir=resolved_root,
        feature=feature,
        feature_dir=resolved_feature,
    )

    # 4. If auto=True, autonomously claim and spawn next ticket
    spawned_ticket: str | None = None
    spawned_conv_id: str | None = None

    active_env = dict(os.environ)

    if auto:
        is_live_host_agentapi = (
            executable is None
            and not active_env.get("AGENTAPI_PATH")
            and not active_env.get("AGENTAPI_BIN")
        )
        should_auto_spawn = (
            active_env.get("AGY_SPAWN_TABS") != "0"
            and not (active_env.get("AGY_TEST_MODE") == "1" and is_live_host_agentapi)
        )

        if should_auto_spawn and unblocked_frontier:
            next_ticket = unblocked_frontier[0]
            claim_res = claim_tickets_atomic(
                targets=[next_ticket],
                root_dir=resolved_root,
                feature=feature,
                feature_dir=resolved_feature,
            )
            if claim_res.success:
                try:
                    resolved_worker_model = resolve_worker_model(model)
                except Exception:
                    resolved_worker_model = "inherit"

                spawn_res = spawn_conversation_tab(
                    next_ticket,
                    model=resolved_worker_model,
                    root_dir=resolved_root,
                    feature_dir=resolved_feature,
                    executable=executable,
                    env=active_env,
                )
                if spawn_res.success:
                    spawned_ticket = next_ticket
                    spawned_conv_id = spawn_res.conversation_id
                    finalize_spawning_turn(
                        [spawn_res],
                        root_dir=resolved_root,
                        feature_dir=resolved_feature,
                    )
                    diag = (
                        f"Reactive signal received for ticket {canonical_id} (commit {commit_sha[:7] if len(commit_sha) >= 7 else commit_sha}). "
                        f"Task graph updated to ✅ resolved. "
                        f"Autonomously spawned next unblocked frontier ticket {spawned_ticket} (conversation: {spawned_conv_id})."
                    )
                    w_res = auto_fork_background_watcher(
                        root_dir=resolved_root,
                        feature_dir=resolved_feature,
                        env=active_env,
                    )
                    if w_res.diagnostic:
                        diag = f"{diag}\n\n{w_res.diagnostic}"
                else:
                    diag = (
                        f"Reactive signal processed for ticket {canonical_id}. "
                        f"Failed to spawn next ticket {next_ticket}: {spawn_res.diagnostic}"
                    )
            else:
                diag = (
                    f"Reactive signal processed for ticket {canonical_id}. "
                    f"Failed to claim next ticket {next_ticket}: {claim_res.diagnostic}"
                )
        elif not should_auto_spawn and unblocked_frontier:
            diag = (
                f"Reactive signal received for ticket {canonical_id} (commit {commit_sha[:7] if len(commit_sha) >= 7 else commit_sha}). "
                f"Task graph updated to ✅ resolved. "
                f"Autonomous tab spawning suppressed via environment safeguard."
            )
        else:
            diag = (
                f"Reactive signal received for ticket {canonical_id} (commit {commit_sha[:7] if len(commit_sha) >= 7 else commit_sha}). "
                f"Task graph updated to ✅ resolved. "
                f"Active frontier is empty; no further unblocked tickets to spawn."
            )
    else:
        diag = (
            f"Reactive signal received for ticket {canonical_id} (commit {commit_sha[:7] if len(commit_sha) >= 7 else commit_sha}). "
            f"Task graph updated to ✅ resolved. "
            f"Newly unblocked frontier: {unblocked_frontier} (auto-spawn disabled)."
        )

    return ReactiveSignalResult(
        success=True,
        ticket_id=canonical_id,
        commit_sha=commit_sha,
        commit_verified=commit_verified,
        task_graph_updated=tg_updated,
        unblocked_frontier=unblocked_frontier,
        spawned_ticket=spawned_ticket,
        spawned_conversation_id=spawned_conv_id,
        diagnostic=diag,
    )


def _isolate_corrupt_signal_file(sf: Path) -> Path | None:
    """
    [ERR-WATCH-CORRUPT-01] Quarantines a corrupted or malformed signal token file.
    Renames sf to .corrupt_<sf.name> to prevent repeated scanning in the watcher poll loop.
    """
    try:
        corrupt_dest = sf.parent / f".corrupt_{sf.name}"
        sf.replace(corrupt_dest)
        return corrupt_dest
    except FileNotFoundError:
        return None
    except Exception:
        try:
            sf.unlink(missing_ok=True)
        except Exception:
            pass
        return None


def _sync_dashboard_via_agy_matt(
    feature_dir: Path,
    *,
    tg_path: Path | None = None,
    ticket_updates: dict[str, tuple[str, str | None]] | None = None,
    raise_on_error: bool = False,
) -> bool:
    """
    Unidirectionally synchronize state.json (when present or issues/ exists) and
    re-render task-graph.md via scripts/agy_matt/ without regex table patching.
    """
    target_tg = tg_path or (feature_dir / "task-graph.md")
    if target_tg.is_file() and not os.access(target_tg, os.W_OK):
        exc = PermissionError(13, f"Permission denied: '{target_tg}'")
        if raise_on_error:
            raise exc
        return False

    issues_dir = feature_dir / "issues"
    if not issues_dir.is_dir():
        return False

    try:
        if ticket_updates:
            try:
                try:
                    state = agy_load_state(feature_dir)
                except FileNotFoundError:
                    from scripts.agy_matt.cli import _bootstrap_feature_state

                    ws_root = feature_dir.parent.parent if feature_dir.parent.name == ".scratch" else feature_dir.parent
                    state = _bootstrap_feature_state(feature_dir, ws_root)
                changed = False
                for tid, (new_st, commit_sha) in ticket_updates.items():
                    t_obj = state.tickets.get(tid)
                    if t_obj is not None:
                        t_obj.status = new_st
                        if commit_sha is not None:
                            t_obj.commitSha = commit_sha
                        changed = True
                if changed:
                    agy_save_state(feature_dir, state)
            except (StateError, OSError, ValueError):
                pass
        try:
            agy_write_task_graph(feature_dir, output_path=target_tg)
        except FileNotFoundError:
            from scripts.agy_matt.cli import _bootstrap_feature_state

            ws_root = feature_dir.parent.parent if feature_dir.parent.name == ".scratch" else feature_dir.parent
            boot_state = _bootstrap_feature_state(feature_dir, ws_root)
            agy_write_task_graph(feature_dir, state=boot_state, output_path=target_tg)
        return True
    except ScaffoldEmptyError:
        return False
    except OSError:
        if raise_on_error:
            raise
        return False


def _scan_resolved_ticket_ids(task_graph: Path, issues_dir: Path) -> set[str]:
    """
    [RECON-JSON-01] Derive resolved canonical ticket IDs exclusively from state.json
    and multiline-anchored issues/*.md frontmatter via scripts/agy_matt/.
    Never reads or regex-scrapes task-graph.md.
    """
    if issues_dir.name == "issues":
        feature_dir = issues_dir.parent
    elif task_graph:
        feature_dir = task_graph.parent
    else:
        feature_dir = issues_dir

    try:
        return agy_scan_resolved_ticket_ids(feature_dir)
    except (FileNotFoundError, StateError, OSError):
        return set()


def get_git_activity_timestamp(root_dir: Path) -> float | None:
    """
    [STALL-02]: Inspects git working tree and HEAD for recent modifications.
    Returns the maximum observed modification/commit timestamp, or None if git is unavailable.
    """
    git_dir = root_dir / ".git"
    latest_mtime: float = 0.0

    if git_dir.exists():
        try:
            res = subprocess.run(
                ["git", "log", "-1", "--format=%ct"],
                cwd=str(root_dir),
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip().isdigit():
                latest_mtime = max(latest_mtime, float(res.stdout.strip()))
        except (subprocess.SubprocessError, OSError):
            pass

        try:
            res_status = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(root_dir),
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
            if res_status.returncode == 0:
                for line in res_status.stdout.splitlines():
                    if len(line) < 4:
                        continue
                    path_str = line[3:].strip()
                    if " -> " in path_str:
                        path_str = path_str.split(" -> ", 1)[1].strip()
                    target_path = root_dir / path_str
                    try:
                        if target_path.is_file():
                            latest_mtime = max(latest_mtime, target_path.stat().st_mtime)
                    except OSError:
                        pass
        except (subprocess.SubprocessError, OSError):
            pass
    else:
        # Fallback for non-git test directories: check non-.scratch files
        try:
            for p in root_dir.rglob("*"):
                if ".scratch" in p.parts or ".git" in p.parts:
                    continue
                if p.is_file():
                    latest_mtime = max(latest_mtime, p.stat().st_mtime)
        except OSError:
            pass

    return latest_mtime if latest_mtime > 0.0 else None


def _scan_in_progress_tickets(task_graph: Path, issues_dir: Path) -> dict[str, Path | None]:
    """
    [STALL-01]: Scans issues/*.md frontmatter and task-graph.md to discover active in-progress tickets.
    Returns mapping of ticket ID to ticket file Path (or None if only discovered from task graph).
    """
    in_progress: dict[str, Path | None] = {}
    if issues_dir.is_dir():
        for tf in sorted(issues_dir.glob("*.md")):
            try:
                txt = tf.read_text(encoding="utf-8")
                status_match = re.search(r"(?im)^\s*(?:\*\*Status:\*\*|Status:)\s*([^\n\r]+)", txt)
                if status_match:
                    st_val = status_match.group(1).strip()
                    if is_status_in_progress(st_val) and not is_status_resolved(st_val):
                        m = re.match(r"^0*(\d+)", tf.name)
                        tid = f"{int(m.group(1)):02d}" if m else tf.stem
                        in_progress[tid] = tf
            except Exception:
                pass

    if task_graph.is_file():
        try:
            tg_text = task_graph.read_text(encoding="utf-8")
            for line in tg_text.splitlines():
                if "|" in line and is_status_in_progress(line) and not is_status_resolved(line):
                    m = re.search(r"\[0*(\d+)\]", line)
                    if m:
                        tid = f"{int(m.group(1)):02d}"
                        if tid not in in_progress:
                            cand_path = issues_dir / f"{tid}.md"
                            resolved_cand: Path | None = None
                            if cand_path.is_file():
                                resolved_cand = cand_path
                            else:
                                matches = list(issues_dir.glob(f"{tid}-*.md"))
                                if matches and matches[0].is_file():
                                    resolved_cand = matches[0]
                            in_progress[tid] = resolved_cand
        except Exception:
            pass

    return in_progress


def watch_for_signals(
    root_dir: Path,
    feature_dir: Path | None = None,
    timeout: float = 3600,
    poll_interval: float = 2.0,
    heartbeat_interval: float = 300.0,
    stream: TextIO | None = None,
    stall_timeout: float = float(DEFAULT_STALL_TIMEOUT_SECONDS),
    stall_alert_counts: dict[str, int] | None = None,
    last_activity_times: dict[str, float] | None = None,
    max_stall_alerts: int = 3,
    circuit_breaker_tripped: set[str] | None = None,
    *,
    feature: str | None = None,
    multi_wave: bool = False,
    spawn_wave_fn: Callable[[list[str]], Mapping[str, str]] | None = None,
    single_wave: bool = False,
    allow_shared_tree: bool = False,
    max_concurrency: int = DEFAULT_SAFE_CONCURRENCY,
    max_wall_timeout: float | None = None,
    initial_spawned_conversations: Mapping[str, str] | None = None,
    app_data_dir: Path | str | None = None,
) -> tuple[int, str]:
    """
    [WATCH-01] Filesystem background watcher for worker completion signals and
    in-process multi-wave auto-chaining via scripts/agy_matt/spawner.py.
    """
    out = stream if stream is not None else sys.stdout

    # [EDGE-STALL-01]: Validate stall_timeout
    if stall_timeout <= 0:
        msg = f"🛑 [ERR-CONFIG-FAILED] Invalid stall_timeout value ({stall_timeout}): value must be greater than 0 seconds to avoid infinite stall alert loop."
        sys.stderr.write(f"{msg}\n")
        return 1, msg

    try:
        resolved_root, resolved_feature = _resolve_target_feature_dir(
            root_dir, feature=feature, feature_dir=feature_dir
        )
    except (PathConfinementError, StatePersistenceError, StateError) as exc:
        msg = f"Error: {exc}"
        sys.stderr.write(f"{msg}\n")
        return 1, msg

    if not resolved_feature or not resolved_feature.is_dir():
        msg = f"Error: Feature directory not found under {root_dir}/.scratch"
        sys.stderr.write(f"{msg}\n")
        return 1, msg

    if multi_wave:
        hb_int = (
            DEFAULT_HEARTBEAT_INTERVAL_SECONDS
            if heartbeat_interval == 300.0
            else heartbeat_interval
        )
        outcome = run_multi_wave_loop(
            resolved_feature,
            spawn_wave_fn=spawn_wave_fn,
            stream=out,
            app_data_dir=app_data_dir,
            stall_timeout=stall_timeout,
            heartbeat_interval=hb_int,
            poll_interval=poll_interval,
            single_wave=single_wave,
            allow_shared_tree=allow_shared_tree,
            max_concurrency=max_concurrency,
            max_wall_timeout=max_wall_timeout,
            initial_spawned_conversations=initial_spawned_conversations,
            workspace_root=resolved_root,
        )
        return outcome.exit_code, outcome.diagnostic

    start_time = time.time()
    last_heartbeat = start_time
    task_graph_file = resolved_feature / "task-graph.md"
    issues_dir = resolved_feature / "issues"
    timeout_disp = int(timeout) if timeout == int(timeout) else timeout

    initial_resolved = _scan_resolved_ticket_ids(task_graph_file, issues_dir)
    if initial_resolved:
        try:
            for claim_f in resolved_feature.glob(".spawn_claim_*"):
                claim_tid = claim_f.name[len(".spawn_claim_"):].strip()
                claim_norm = claim_tid.lstrip("0") or "0" if claim_tid.isdigit() else claim_tid
                if claim_tid in initial_resolved or claim_norm in initial_resolved:
                    claim_f.unlink(missing_ok=True)
        except OSError:
            pass

    # Initialize stateful worker stall detection tracking [STALL-01], [STALL-02]
    if stall_alert_counts is None:
        stall_alert_counts = {}
        stall_alert_file = resolved_feature / ".watcher_stall_alerts.json"
        if stall_alert_file.is_file():
            try:
                loaded_counts = json.loads(stall_alert_file.read_text(encoding="utf-8"))
                if isinstance(loaded_counts, dict):
                    for k, v in loaded_counts.items():
                        if isinstance(v, int):
                            stall_alert_counts[k] = v
            except Exception:
                pass

    if last_activity_times is None:
        last_activity_times = {}

    if circuit_breaker_tripped is None:
        circuit_breaker_tripped = set()

    known_snapshots: dict[str, dict[str, float]] = {}

    def _canon_tid(raw_tid: str) -> str:
        clean = raw_tid.strip().lstrip("#")
        if not clean:
            return clean
        if _state_normalize_ticket_id is not None:
            try:
                return _state_normalize_ticket_id(clean)
            except StateError:
                return clean
        if clean.isdigit():
            return f"{int(clean):02d}"
        return clean

    norm_spawned_convs: dict[str, str] = {}
    if initial_spawned_conversations:
        for raw_k, raw_v in initial_spawned_conversations.items():
            c_key = _canon_tid(str(raw_k))
            c_val = str(raw_v).strip()
            if c_key and c_val:
                norm_spawned_convs[c_key] = c_val

    deferred_signals: dict[str, str] = {}
    pending_quiescence_tids: set[str] = set()

    def _non_quiescent_spawned(candidate_tids: Iterable[str]) -> list[str]:
        blocking: list[str] = []
        for raw_t in candidate_tids:
            c_t = _canon_tid(raw_t)
            conv_id = norm_spawned_convs.get(c_t)
            if conv_id is None:
                continue
            if not is_worker_quiescent(
                resolved_feature,
                c_t,
                conv_id,
                app_data_dir=app_data_dir,
            ):
                blocking.append(c_t)
        return blocking

    out.write(f"Watcher started for feature '{resolved_feature.name}' (timeout: {timeout_disp}s)...\n")
    out.flush()

    while True:
        now = time.time()
        elapsed = now - start_time
        if elapsed >= timeout:
            msg = f"WATCH_TIMEOUT: Maximum horizon of {timeout_disp}s reached without worker signal."
            out.write(f"{msg}\n")
            out.flush()
            return 0, msg

        # Non-disruptive periodic heartbeat logging every 300 seconds (or heartbeat_interval)
        if (now - last_heartbeat) >= heartbeat_interval:
            last_heartbeat = now
            hb_msg = f"[HEARTBEAT] Watching for active tickets in feature '{resolved_feature.name}' (elapsed: {int(elapsed)}s, timeout: {timeout_disp}s)..."
            out.write(f"{hb_msg}\n")
            out.flush()

        try:
            signal_files = sorted(resolved_feature.glob(".pending_signal_*.json"))
        except OSError:
            signal_files = []
        corrupt_tids: list[str] = []
        for sf in signal_files:
            try:
                raw_text = sf.read_text(encoding="utf-8")
                data = json.loads(raw_text)
                if not isinstance(data, dict):
                    raise KeyError("Malformed token: root JSON is not an object")
                if "ticketId" not in data or not str(data["ticketId"]).strip():
                    raise KeyError("Missing required field 'ticketId'")
                if "commitSha" not in data or not str(data["commitSha"]).strip():
                    raise KeyError("Missing required field 'commitSha'")
                tid = str(data["ticketId"]).strip()
                commit = str(data["commitSha"]).strip()
                sf.unlink(missing_ok=True)
                tid_norm = tid.lstrip("0") or "0" if tid.isdigit() else tid
                tid_canon = _canon_tid(tid)
                if tid in initial_resolved or tid_norm in initial_resolved or tid_canon in initial_resolved:
                    continue
                msg = f"SIGNAL_RECEIVED: Ticket {tid} completed (commit: {commit})."
                if _non_quiescent_spawned([tid_canon]):
                    deferred_signals[tid_canon] = msg
                    pending_quiescence_tids.add(tid_canon)
                    continue
                out.write(f"{msg}\n")
                out.flush()
                return 0, msg
            except FileNotFoundError:
                # [EDGE-SIGNAL-RACE-01]: Token removed concurrently by another process during read/unlink
                continue
            except (json.JSONDecodeError, KeyError) as err:
                # [ERR-WATCH-CORRUPT-01]: Corrupted, truncated, or invalid JSON token
                log_file = resolved_feature / ".watcher.log"
                warn_msg = f"[WARNING] Corrupt signal token detected in '{sf.name}': {type(err).__name__}: {err}"
                try:
                    with log_file.open("a", encoding="utf-8") as lf:
                        lf.write(f"{warn_msg}\n")
                except Exception:
                    pass
                out.write(f"{warn_msg}\n")
                out.flush()
                _isolate_corrupt_signal_file(sf)
                sm = re.search(r"\.pending_signal_([a-zA-Z0-9_-]+)\.json", sf.name)
                if sm:
                    corrupt_tids.append(sm.group(1))
                continue

        for d_tid in sorted(list(deferred_signals.keys())):
            if not _non_quiescent_spawned([d_tid]):
                d_msg = deferred_signals.pop(d_tid)
                pending_quiescence_tids.discard(d_tid)
                out.write(f"{d_msg}\n")
                out.flush()
                return 0, d_msg

        current_resolved = _scan_resolved_ticket_ids(task_graph_file, issues_dir)

        new_resolved = current_resolved - initial_resolved
        if new_resolved:
            blocking_new = _non_quiescent_spawned(new_resolved)
            if not blocking_new:
                msg = f"TASK_GRAPH_UPDATED: Newly resolved tickets: {sorted(new_resolved)}."
                out.write(f"{msg}\n")
                out.flush()
                return 0, msg
            pending_quiescence_tids.update(blocking_new)

        # [ERR-WATCH-CORRUPT-01] Fallback for corrupt signals if ticket was already resolved in task graph / frontmatter
        if corrupt_tids:
            for c_tid in corrupt_tids:
                c_norm = c_tid.lstrip("0") or "0" if c_tid.isdigit() else c_tid
                c_canon = _canon_tid(c_tid)
                if c_norm in current_resolved or c_tid in current_resolved or c_canon in current_resolved:
                    msg = f"TASK_GRAPH_UPDATED: Ticket {c_tid} verified resolved via task graph / frontmatter inspection."
                    blocking_c = _non_quiescent_spawned([c_canon])
                    if not blocking_c:
                        out.write(f"{msg}\n")
                        out.flush()
                        return 0, msg
                    deferred_signals.setdefault(c_canon, msg)
                    pending_quiescence_tids.update(blocking_c)

        # Check 3: Check if all tickets in issues/ are resolved
        if issues_dir.is_dir():
            try:
                ticket_files = list(issues_dir.glob("*.md"))
            except OSError:
                ticket_files = []
            if ticket_files:
                all_done = True
                for tf in ticket_files:
                    try:
                        txt = tf.read_text(encoding="utf-8")
                        status_match = re.search(r"(?im)^\s*(?:\*\*Status:\*\*|Status:)\s*([^\n\r]+)", txt)
                        if not status_match or not is_status_resolved(status_match.group(1)):
                            all_done = False
                            break
                    except Exception:
                        all_done = False
                        break
                if all_done:
                    blocking_all = _non_quiescent_spawned(norm_spawned_convs.keys())
                    if not blocking_all:
                        msg = "DAG_COMPLETED: All tickets in task graph are resolved."
                        out.write(f"{msg}\n")
                        out.flush()
                        return 0, msg
                    pending_quiescence_tids.update(blocking_all)

        # Check 4: Stateful Worker Stall Detection per [STALL-01] and [STALL-02]
        for pq_tid in list(pending_quiescence_tids):
            if not _non_quiescent_spawned([pq_tid]):
                pending_quiescence_tids.discard(pq_tid)

        in_progress_tickets = _scan_in_progress_tickets(task_graph_file, issues_dir)
        active_tids = set(in_progress_tickets.keys()) | pending_quiescence_tids

        for tracked_tid in list(known_snapshots.keys()):
            if tracked_tid not in active_tids:
                known_snapshots.pop(tracked_tid, None)
                last_activity_times.pop(tracked_tid, None)
                stall_alert_counts.pop(tracked_tid, None)
                circuit_breaker_tripped.discard(tracked_tid)
                stall_alert_file = resolved_feature / ".watcher_stall_alerts.json"
                try:
                    stall_alert_file.write_text(json.dumps(stall_alert_counts, indent=2), encoding="utf-8")
                except Exception:
                    pass

        for tid in sorted(active_tids):
            ticket_file = in_progress_tickets.get(tid)
            t_mtime: float = 0.0
            if ticket_file:
                try:
                    if ticket_file.is_file():
                        t_mtime = ticket_file.stat().st_mtime
                except OSError:
                    pass

            exec_state_file = resolved_feature / "execution-state.json"
            es_mtime: float = 0.0
            try:
                if exec_state_file.is_file():
                    es_mtime = exec_state_file.stat().st_mtime
            except OSError:
                pass

            stage1_mtime: float = 0.0
            stage1_file = resolved_feature / f"stage1-{tid}.md"
            try:
                if not stage1_file.is_file() and tid.isdigit():
                    alt_norm = resolved_feature / f"stage1-{int(tid)}.md"
                    if alt_norm.is_file():
                        stage1_file = alt_norm
                    else:
                        alt_padded = resolved_feature / f"stage1-{int(tid):02d}.md"
                        if alt_padded.is_file():
                            stage1_file = alt_padded
                if stage1_file.is_file():
                    stage1_mtime = stage1_file.stat().st_mtime
            except OSError:
                pass

            try:
                git_mtime = get_git_activity_timestamp(root_dir) or 0.0
            except OSError:
                git_mtime = 0.0

            transcript_mtime: float = 0.0
            conv_id = norm_spawned_convs.get(tid) or (
                initial_spawned_conversations.get(tid) if initial_spawned_conversations else None
            )
            probe = probe_worker_activity(
                resolved_feature,
                tid,
                conv_id,
                started_at=last_activity_times.get(tid, now),
                now=now,
                app_data_dir=app_data_dir,
                workspace_root=resolved_root,
            )
            if probe.transcript_path is not None:
                try:
                    if probe.transcript_path.is_file():
                        transcript_mtime = probe.transcript_path.stat().st_mtime
                except OSError:
                    pass

            curr_snapshot = {
                "ticket_mtime": t_mtime,
                "exec_state_mtime": es_mtime,
                "stage1_mtime": stage1_mtime,
                "git_mtime": git_mtime,
                "transcript_mtime": transcript_mtime,
            }

            if tid not in known_snapshots:
                known_snapshots[tid] = curr_snapshot
                if tid not in last_activity_times:
                    if probe.source != "started_at" and 0.0 <= probe.inactivity_seconds < stall_timeout:
                        last_activity_times[tid] = probe.last_activity_ts
                    else:
                        max_observed = max(t_mtime, es_mtime, stage1_mtime, git_mtime, transcript_mtime)
                        if 0.0 <= (now - max_observed) < stall_timeout:
                            last_activity_times[tid] = max_observed
                        else:
                            last_activity_times[tid] = now
            else:
                prev_snap = known_snapshots[tid]
                activity_detected = False
                latest_mod_time = now

                for snap_key in (
                    "ticket_mtime",
                    "exec_state_mtime",
                    "stage1_mtime",
                    "git_mtime",
                    "transcript_mtime",
                ):
                    if curr_snapshot[snap_key] != prev_snap[snap_key]:
                        activity_detected = True
                        if 0.0 <= (now - curr_snapshot[snap_key]) < stall_timeout:
                            latest_mod_time = max(latest_mod_time, curr_snapshot[snap_key])

                if activity_detected:
                    last_activity_times[tid] = latest_mod_time
                    stall_alert_counts[tid] = 0
                    circuit_breaker_tripped.discard(tid)
                    known_snapshots[tid] = curr_snapshot
                    stall_alert_file = resolved_feature / ".watcher_stall_alerts.json"
                    try:
                        stall_alert_file.write_text(json.dumps(stall_alert_counts, indent=2), encoding="utf-8")
                    except Exception:
                        pass

            inactivity_elapsed = now - last_activity_times.get(tid, now)
            if inactivity_elapsed >= stall_timeout:
                stall_count = stall_alert_counts.get(tid, 0)
                if stall_count >= max_stall_alerts:
                    # [ERR-STALL-01]: Trip 3-alert stall circuit breaker and suppress further duplicate wakeups
                    if tid not in circuit_breaker_tripped:
                        circuit_breaker_tripped.add(tid)
                        cb_msg = (
                            f"[STALL_CIRCUIT_BREAKER] Worker for ticket {tid} has triggered {stall_count} "
                            f"consecutive stall alerts without activity. Circuit breaker tripped: suppressing further duplicate stall alerts. "
                            f"Manual operator intervention or './scripts/implement-spawn.sh --unclaim {tid}' required."
                        )
                        log_file = resolved_feature / ".watcher.log"
                        try:
                            with log_file.open("a", encoding="utf-8") as lf:
                                lf.write(f"{cb_msg}\n")
                        except Exception:
                            pass
                        out.write(f"{cb_msg}\n")
                        out.flush()
                    continue

                stall_alert_counts[tid] = stall_count + 1
                stall_count = stall_alert_counts[tid]
                stall_alert_file = resolved_feature / ".watcher_stall_alerts.json"
                try:
                    stall_alert_file.write_text(json.dumps(stall_alert_counts, indent=2), encoding="utf-8")
                except Exception:
                    pass

                msg = (
                    f"[STALL_DETECTED] Worker for ticket {tid} has stalled: "
                    f"no activity detected for {int(inactivity_elapsed)}s (threshold: {int(stall_timeout)}s). "
                    f"Recommended recovery action: run './scripts/implement-spawn.sh --unclaim {tid}' or inspect worker tab."
                )
                log_file = resolved_feature / ".watcher.log"
                try:
                    with log_file.open("a", encoding="utf-8") as lf:
                        lf.write(f"{msg} (alert #{stall_count})\n")
                except Exception:
                    pass
                out.write(f"{msg}\n")
                out.flush()
                return 0, msg

        time.sleep(poll_interval)


def is_process_alive(pid: int | None) -> bool:
    """
    [EDGE-AUTO-PID-01]: Checks process liveness on the host using os.kill(pid, 0)
    on Unix, and kernel32.OpenProcess query on Windows.
    Returns True if the process exists and is active, False otherwise.
    """
    if pid is None or pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return False
            try:
                exit_code = ctypes.c_ulong()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return bool(exit_code.value == STILL_ACTIVE)
                return False
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        # Process exists but caller lacks permission to signal it
        return True
    except OSError as exc:
        import errno
        if exc.errno == errno.EPERM:
            return True
        return False


_ACTIVE_DETACHED_PROCS: list[subprocess.Popen[bytes]] = []


def rotate_watcher_log(
    log_file: Path | str,
    max_bytes: int = 5 * 1024 * 1024,
) -> Path | None:
    """
    [EDGE-AUTO-LOG-01]: Checks log size bounds and rotates .watcher.log if its size
    meets or exceeds max_bytes.
    Generates a timestamped backup (.watcher.log.<ts> or .watcher.log.<ts>_<counter>),
    renames the existing log file, and returns the Path to the rotated backup file.
    Returns None if no rotation was needed or if log_file does not exist.
    """
    path = Path(log_file)
    if not path.is_file():
        return None
    try:
        if path.stat().st_size >= max_bytes:
            ts = int(time.time())
            backup_log = path.parent / f"{path.name}.{ts}"
            counter = 1
            while backup_log.exists():
                backup_log = path.parent / f"{path.name}.{ts}_{counter}"
                counter += 1
            path.rename(backup_log)
            return backup_log
    except OSError:
        pass
    return None


def _resolve_pid_path(target: Path | str) -> Path:
    """Resolves target to a concrete .watcher.pid Path."""
    path = Path(target)
    if path.is_file():
        return path
    if path.is_dir():
        return path / ".watcher.pid"
    return path if path.suffix else path / ".watcher.pid"


def get_active_watcher_pid(pid_file_or_feature_dir: Path | str) -> int | None:
    """
    [EDGE-AUTO-PID-01]: Checks process liveness of the watcher recorded in .watcher.pid.
    Accepts either a direct Path to .watcher.pid or a feature directory Path.
    Returns the integer PID if the file exists and the recorded process is alive,
    or None if the file does not exist, is invalid, or the process is dead.
    """
    pid_file = _resolve_pid_path(pid_file_or_feature_dir)
    if not pid_file.is_file():
        return None
    try:
        pid_str = pid_file.read_text(encoding="utf-8").strip()
        m = re.search(r"(-?\d+)", pid_str)
        if m:
            val = int(m.group(1))
            if val > 0 and is_process_alive(val):
                return val
    except Exception:
        pass
    return None


def cleanup_stale_pid_file(pid_file_or_feature_dir: Path | str) -> bool:
    """
    [EDGE-AUTO-PID-01]: Safely cleans up stale or corrupt .watcher.pid files.
    Accepts either a direct Path to .watcher.pid or a feature directory Path.
    Returns True if the file was removed or did not exist, False on OSError.
    """
    pid_file = _resolve_pid_path(pid_file_or_feature_dir)
    if not pid_file.is_file():
        return True
    try:
        pid_file.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def record_watcher_start_metadata(
    log_file: Path | str,
    feature_slug: str,
    timeout_horizon: int | float,
    pid: int | None = None,
) -> None:
    """
    [EDGE-AUTO-LOG-01]: Records process start metadata (PID, feature slug, timeout horizon)
    into .watcher.log. Ensures file exists and has permissions readable by diagnostic tools.
    """
    path = Path(log_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat()
    pid_str = str(pid) if pid is not None else "pending"
    header = (
        f"=== Watcher Spawn Session Started: {timestamp} (Feature: {feature_slug}, Timeout: {int(timeout_horizon)}s) ===\n"
        f"Process Metadata: PID={pid_str}, feature_slug={feature_slug}, timeout_horizon={int(timeout_horizon)}s\n"
    )
    with path.open("a", encoding="utf-8") as f:
        f.write(header)
    try:
        os.chmod(path, 0o644)
    except OSError:
        pass


def auto_fork_background_watcher(
    root_dir: Path | str | None = None,
    feature_dir: Path | str | None = None,
    *,
    feature: str | None = None,
    timeout: int | float = 3600,
    stall_timeout: int | float = DEFAULT_STALL_TIMEOUT_SECONDS,
    command: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    log_max_bytes: int = 5 * 1024 * 1024,
) -> AutoForkResult:
    """
    [AUTO-SPAWN-BG-01], [ERR-AUTO-BG-01], [EDGE-AUTO-PID-01], [EDGE-AUTO-LOG-01]:
    In-process detached background watcher spawning and PID liveness engine.
    - Idempotently reuses existing active watcher if PID in .watcher.pid is alive.
    - Cleans up stale/dead PID file if the prior process exited.
    - Rotates .watcher.log if it exceeds log_max_bytes.
    - Detaches background watcher process redirecting stdout/stderr to .watcher.log.
    - Records watcher PID in .watcher.pid.
    - On failure, catches exception and provides 4-backtick fallback command.
    """
    resolved_root, resolved_feature = _resolve_target_feature_dir(
        root_dir, feature=feature, feature_dir=feature_dir
    )
    if not resolved_feature:
        resolved_feature = resolved_root / ".scratch" / "default"

    pid_file = resolved_feature / ".watcher.pid"
    log_file = resolved_feature / ".watcher.log"
    fallback_cmd = "./scripts/implement-spawn.sh --watch"

    try:
        resolved_feature.mkdir(parents=True, exist_ok=True)

        # [EDGE-AUTO-PID-01]: Check if active watcher already exists for target feature
        active_pid = get_active_watcher_pid(pid_file)
        if active_pid is not None:
            return AutoForkResult(
                success=True,
                pid=active_pid,
                is_existing=True,
                diagnostic=(
                    f"Background watcher is already active for feature '{resolved_feature.name}' "
                    f"(PID: {active_pid}). Reusing existing watcher."
                ),
                fallback_command=fallback_cmd,
                log_file=log_file,
                pid_file=pid_file,
            )
        else:
            # Stale PID file; clean it up safely before fresh spawn
            cleanup_stale_pid_file(pid_file)

        # [EDGE-AUTO-LOG-01]: Check log size bounds and rotate if necessary
        rotate_watcher_log(log_file, max_bytes=log_max_bytes)

        # [EDGE-STALL-01]: Validate stall_timeout parameter
        if stall_timeout is not None and stall_timeout <= 0:
            return AutoForkResult(
                success=False,
                pid=None,
                diagnostic=(
                    f"🛑 [ERR-CONFIG-FAILED] Invalid stall_timeout value ({stall_timeout}): "
                    "value must be greater than 0 seconds to avoid infinite stall alert loop."
                ),
                fallback_command=fallback_cmd,
                log_file=log_file,
                pid_file=pid_file,
            )

        safe_timeout = int(timeout) if timeout and timeout > 0 else 3600
        safe_stall_timeout = (
            int(stall_timeout)
            if stall_timeout and stall_timeout > 0
            else DEFAULT_STALL_TIMEOUT_SECONDS
        )
        if command is not None:
            cmd = list(command)
        else:
            # Strictly spawn the pinned plugin runtime watcher; never execute consumer workspace scripts/
            plugin_cli = PLUGIN_SCRIPTS_DIR / "agy-matt"
            plugin_sh = PLUGIN_SCRIPTS_DIR / "implement-spawn.sh"
            plugin_py = PLUGIN_SCRIPTS_DIR / "internal" / "implement_spawn.py"

            if sys.platform != "win32" and plugin_cli.is_file() and os.access(plugin_cli, os.X_OK):
                cmd = [str(plugin_cli), "spawn", "--watch", "--root", str(resolved_root)]
            elif sys.platform != "win32" and plugin_sh.is_file() and os.access(plugin_sh, os.X_OK):
                cmd = [str(plugin_sh), "--watch", "--root", str(resolved_root)]
            else:
                py_impl = plugin_py if plugin_py.is_file() else Path(__file__).resolve()
                cmd = [sys.executable, str(py_impl), "--watch", "--root", str(resolved_root)]

            feat_slug = feature or (
                resolved_feature.name
                if resolved_feature.parent.name == ".scratch"
                else None
            )
            if feat_slug:
                cmd.extend(["--feature", feat_slug])
            if safe_timeout != 3600:
                cmd.extend(["--timeout", str(safe_timeout)])
            if safe_stall_timeout != DEFAULT_STALL_TIMEOUT_SECONDS:
                cmd.extend(["--stall-timeout", str(safe_stall_timeout)])

        # [AUTO-SPAWN-BG-01]: Fork detached background watcher process
        log_fd = open(log_file, "a", encoding="utf-8")
        try:
            os.chmod(log_file, 0o644)
        except OSError:
            pass

        proc: subprocess.Popen[bytes] | None = None
        try:
            timestamp = datetime.now(timezone.utc).isoformat()
            log_fd.write(
                f"=== Watcher Spawn Session Started: {timestamp} (Feature: {resolved_feature.name}, Timeout: {safe_timeout}s) ===\n"
                f"Process Metadata: PID pending, feature={resolved_feature.name}, timeout_horizon={safe_timeout}s\n"
            )
            log_fd.flush()

            popen_kwargs: dict[str, Any] = {
                "stdin": subprocess.DEVNULL,
                "stdout": log_fd,
                "stderr": subprocess.STDOUT,
                "cwd": str(resolved_root),
            }
            if env is not None:
                popen_kwargs["env"] = dict(env)
            if sys.platform == "win32":
                creationflags = (
                    getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                    | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                )
                popen_kwargs["creationflags"] = creationflags
            else:
                popen_kwargs["start_new_session"] = True

            proc = subprocess.Popen(cmd, **popen_kwargs)
            _ACTIVE_DETACHED_PROCS.append(proc)
            pid = proc.pid

            # Record PID in .watcher.pid; if recording fails, kill orphan process
            try:
                pid_file.write_text(f"{pid}\n", encoding="utf-8")
            except Exception as write_err:
                try:
                    proc.kill()
                    proc.wait(timeout=1.0)
                except Exception:
                    pass
                if proc in _ACTIVE_DETACHED_PROCS:
                    _ACTIVE_DETACHED_PROCS.remove(proc)
                raise write_err

            log_fd.write(
                f"=== Watcher Process Detached (PID: {pid}, Feature: {resolved_feature.name}, Timeout Horizon: {safe_timeout}s) ===\n"
            )
            log_fd.flush()
        finally:
            log_fd.close()

        return AutoForkResult(
            success=True,
            pid=pid,
            is_existing=False,
            diagnostic=(
                f"Background watcher process detached (PID: {pid}, log: {log_file.name}). "
                f"Monitoring feature '{resolved_feature.name}'."
            ),
            fallback_command=fallback_cmd,
            log_file=log_file,
            pid_file=pid_file,
        )
    except Exception as exc:
        # [ERR-AUTO-BG-01]: Catch process spawn failure, construct actionable warning and 4-backtick fallback block
        diag = (
            f"⚠️ [ERR-AUTO-BG-01] Background watcher process fork failed: {exc}\n"
            f"Actionable Diagnostic: The filesystem background watcher could not be detached automatically.\n"
            f"The spawned worker conversation is active and has not been rolled back.\n"
            f"To manually monitor worker completion signals, run the following fallback command:\n\n"
            f"````bash\n"
            f"{fallback_cmd}\n"
            f"````"
        )
        return AutoForkResult(
            success=False,
            pid=None,
            is_existing=False,
            diagnostic=diag,
            fallback_command=fallback_cmd,
            log_file=log_file,
            pid_file=pid_file,
        )


def build_parser(discovered_root: Path) -> argparse.ArgumentParser:
    """
    Builds the argument parser for implement-spawn.
    """
    parser = argparse.ArgumentParser(
        prog="./scripts/implement-spawn.sh",
        description="Command Center Tab Spawner & One-Way Ticket Orchestration CLI.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "tickets",
        nargs="*",
        help="One or more ticket identifiers (e.g. 06, 10, #06, ticket-06) or quoted transcript text.",
    )
    parser.add_argument(
        "--feature",
        "--feature-slug",
        dest="feature",
        default=None,
        help="Active feature slug under .scratch/ (required when multiple features exist).",
    )
    parser.add_argument(
        "--frontier",
        action="store_true",
        help="Spawn all unblocked frontier tickets in topological DAG order.",
    )
    parser.add_argument(
        "--limit",
        "--batch-size",
        dest="limit",
        type=int,
        default=None,
        help="Maximum number of frontier tickets to spawn in a single batch (default: None).",
    )
    parser.add_argument(
        "--allow-shared-tree",
        dest="allow_shared_tree",
        action="store_true",
        help="Opt in to spawning >1 concurrent worker tabs (up to 5) on a shared working tree.",
    )
    parser.add_argument(
        "--single-wave",
        dest="single_wave",
        action="store_true",
        help="Exit native watch loop immediately after the first spawned wave resolves.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Override safe concurrency threshold (>5 tabs) and allow unbounded tab spawning.",
    )
    parser.add_argument(
        "--unclaim",
        "--reset",
        dest="unclaim",
        nargs="?",
        const=True,
        default=None,
        metavar="TICKET_ID",
        help="Release ticket claim and reset frontmatter to ready-for-agent.",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Enable autonomous reactive auto-chaining to spawn the next unblocked ticket upon completion signal.",
    )
    parser.add_argument(
        "--signal",
        "--handle-signal",
        dest="signal",
        default=None,
        help="Inbound reactive completion signal string (e.g. 'DONE:16 commit=...').",
    )
    parser.add_argument(
        "--watch",
        "--watcher",
        dest="watch",
        action="store_true",
        help="Run filesystem background watcher (or watch after spawning when paired with --frontier/tickets).",
    )
    parser.add_argument(
        "--native-watch",
        action="store_true",
        help="Spawn frontier/target tabs then immediately enter in-process watch loop for native Antigravity backgrounding.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=3600,
        help="Watcher timeout in seconds (default: 3600).",
    )
    parser.add_argument(
        "--stall-timeout",
        type=int,
        default=DEFAULT_STALL_TIMEOUT_SECONDS,
        help=f"Worker stall timeout in seconds (default: {DEFAULT_STALL_TIMEOUT_SECONDS}).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="LLM model name to supply to agentapi new-conversation (default: inherit).",
    )
    parser.add_argument(
        "--app-data-dir",
        dest="app_data_dir",
        default=None,
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--root",
        default=str(discovered_root),
        help=f"Workspace or repository root directory (discovered: {discovered_root}).",
    )
    return parser


create_argument_parser = build_parser


def _should_use_native_watch(args: argparse.Namespace, active_env: Mapping[str, str]) -> bool:
    """Return True when post-spawn execution should block in-process in watch_for_signals."""
    if getattr(args, "native_watch", False) or getattr(args, "watch", False):
        return True
    if not getattr(args, "auto", False):
        return False
    is_antigravity_agent = bool(
        active_env.get("ANTIGRAVITY_AGENT") == "1"
        or str(active_env.get("ANTIGRAVITY_CONVERSATION_ID") or "").strip()
    )
    in_test_mode = active_env.get("AGY_TEST_MODE") == "1"
    force_detach = active_env.get("AGY_DETACH_WATCHER") == "1"
    return is_antigravity_agent and not in_test_mode and not force_detach


def _finalize_watcher_after_spawn(
    *,
    feedback: str,
    seam_collision_diag: str | None,
    argv: Sequence[str],
    args: argparse.Namespace,
    root_path: Path,
    feature_dir: Path | None,
    target_tickets: list[str],
    spawned_conversations: dict[str, str],
    resolved_model: str,
    active_env: Mapping[str, str],
    executable: str | Sequence[str] | None = None,
    safe_concurrency_advisory: str | None = None,
) -> SpawnExitStatus:
    """Attach native in-process watch or detached OS watcher after spawning tabs."""
    parts: list[str] = []
    if safe_concurrency_advisory:
        parts.append(safe_concurrency_advisory)
    if seam_collision_diag:
        parts.append(seam_collision_diag)
    if feedback:
        parts.append(str(feedback))
    combined_feedback = "\n\n".join(parts)
    if _should_use_native_watch(args, active_env):
        return _run_native_watch_after_spawn(
            feedback=combined_feedback,
            argv=argv,
            args=args,
            root_path=root_path,
            feature_dir=feature_dir,
            target_tickets=target_tickets,
            spawned_conversations=spawned_conversations,
            resolved_model=resolved_model,
            executable=executable,
            active_env=active_env,
        )

    watcher_diag = ""
    if getattr(args, "auto", False):
        w_res = auto_fork_background_watcher(
            root_dir=root_path,
            feature_dir=feature_dir,
            feature=getattr(args, "feature", None),
            timeout=getattr(args, "timeout", 3600) or 3600,
            stall_timeout=getattr(args, "stall_timeout", DEFAULT_STALL_TIMEOUT_SECONDS)
            or DEFAULT_STALL_TIMEOUT_SECONDS,
            env=active_env,
        )
        if w_res.diagnostic:
            watcher_diag = f"\n\n{w_res.diagnostic}"

    if watcher_diag:
        combined_feedback = f"{combined_feedback}{watcher_diag}"
    return SpawnExitStatus(
        0,
        message=combined_feedback,
        target_tickets=target_tickets,
        spawned_conversations=spawned_conversations,
        model=resolved_model,
    )


def _run_native_watch_after_spawn(
    *,
    feedback: str,
    argv: Sequence[str],
    args: argparse.Namespace,
    root_path: Path,
    feature_dir: Path | None,
    target_tickets: list[str],
    spawned_conversations: dict[str, str],
    resolved_model: str,
    executable: str | Sequence[str] | None = None,
    active_env: Mapping[str, str] | None = None,
) -> SpawnExitStatus:
    """Flush spawn output immediately then block in watch_for_signals (multi-wave when --frontier)."""
    if feedback:
        sys.stdout.write(f"{feedback}\n")
        sys.stdout.flush()

    raw_stall = getattr(args, "stall_timeout", DEFAULT_STALL_TIMEOUT_SECONDS)
    native_stall = float(
        raw_stall if raw_stall is not None else DEFAULT_STALL_TIMEOUT_SECONDS
    )
    has_explicit_timeout = any(
        a == "--timeout" or a.startswith("--timeout=") for a in argv
    )
    explicit_timeout: float | None = (
        float(getattr(args, "timeout", 3600) or 3600)
        if has_explicit_timeout
        else None
    )
    is_frontier = bool(getattr(args, "frontier", False))
    allow_shared_tree = bool(getattr(args, "allow_shared_tree", False))
    single_wave = bool(getattr(args, "single_wave", False))
    limit_arg = getattr(args, "limit", None)
    force_arg = bool(getattr(args, "force", False))
    if allow_shared_tree:
        if limit_arg is not None and limit_arg > 0:
            max_conc = int(limit_arg)
        elif force_arg:
            max_conc = max(DEFAULT_MAX_CONCURRENCY, len(target_tickets), 100)
        else:
            max_conc = DEFAULT_MAX_CONCURRENCY
    else:
        max_conc = DEFAULT_SAFE_CONCURRENCY

    feature_arg = getattr(args, "feature", None)
    env_map = active_env if active_env is not None else os.environ
    app_data_dir = getattr(args, "app_data_dir", None) or env_map.get("AGY_APP_DATA_DIR")

    def _spawn_wave(wave_tids: list[str]) -> dict[str, str]:
        wave_convs: dict[str, str] = {}
        failures: list[str] = []
        for tid in wave_tids:
            res = spawn_conversation_tab(
                tid,
                model=resolved_model,
                root_dir=root_path,
                feature_dir=feature_dir,
                feature=feature_arg,
                executable=executable,
                env=env_map,
                rollback_on_failure=False,
            )
            if res.success and res.conversation_id:
                wave_convs[tid] = res.conversation_id
            else:
                failures.append(res.diagnostic)
        if failures and not wave_convs:
            raise RuntimeError("\n".join(failures))
        return wave_convs

    w_code, w_msg = watch_for_signals(
        root_dir=root_path,
        feature_dir=feature_dir,
        timeout=explicit_timeout if explicit_timeout is not None else 3600,
        stall_timeout=native_stall,
        feature=feature_arg,
        multi_wave=is_frontier,
        spawn_wave_fn=_spawn_wave if is_frontier else None,
        single_wave=single_wave,
        allow_shared_tree=allow_shared_tree,
        max_concurrency=max_conc,
        max_wall_timeout=explicit_timeout,
        initial_spawned_conversations=spawned_conversations,
        app_data_dir=app_data_dir,
    )
    combined_msg = f"{feedback}\n\n{w_msg}" if feedback else w_msg
    return SpawnExitStatus(
        w_code,
        message=combined_msg,
        target_tickets=target_tickets,
        spawned_conversations=spawned_conversations,
        model=resolved_model,
    )


def _is_live_test_dry_run(
    is_frontier: bool,
    active_env: Mapping[str, str],
    *,
    is_live_host_agentapi: bool,
) -> bool:
    """Suppress on-disk frontier claims when running tests without a mock agentapi binary."""
    return bool(
        is_frontier
        and active_env.get("AGY_TEST_MODE") == "1"
        and is_live_host_agentapi
        and active_env.get("AGY_SPAWN_TABS") not in ("0", "1")
    )


def implement_spawn_entrypoint(
    argv: Sequence[str] | None = None,
    root_dir: Path | None = None,
    *,
    executable: str | Sequence[str] | None = None,
    spawn_tabs: bool | None = None,
    env: Mapping[str, str] | None = None,
) -> SpawnExitStatus:
    """
    Primary execution seam and entrypoint for implement-spawn.
    Returns structured SpawnExitStatus.
    """
    discovered_root = root_dir or find_workspace_root()
    parser = build_parser(discovered_root)

    active_env = dict(os.environ) if env is None else dict(env)
    is_live_host_agentapi = (
        executable is None
        and not active_env.get("AGENTAPI_PATH")
        and not active_env.get("AGENTAPI_BIN")
    )

    if argv is None:
        argv = sys.argv[1:]

    # Inspect for help flags
    if any(arg in ("-h", "--help") for arg in argv):
        usage_text = parser.format_help()
        return SpawnExitStatus(0, message=usage_text)

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        return SpawnExitStatus(code, message="Argument parsing halted.")

    root_path = Path(args.root).resolve() if args.root else discovered_root
    feature_arg: str | None = getattr(args, "feature", None)

    # [EDGE-SPAWN-01] & [ERR-MODEL-01]: Resolve worker model tier following CLI override > env var > default
    try:
        raw_model_arg = getattr(args, "model", None)
        if raw_model_arg is not None:
            validate_worker_model(raw_model_arg)
        resolved_model = resolve_worker_model(raw_model_arg, env=active_env)
    except ValueError as exc:
        return SpawnExitStatus(1, message=f"🛑 [ERR-CONFIG-FAILED] Invalid model configuration: {exc}")

    # [EDGE-STALL-01]: Validate stall_timeout CLI argument
    raw_stall_timeout = getattr(args, "stall_timeout", None)
    if raw_stall_timeout is not None and raw_stall_timeout <= 0:
        return SpawnExitStatus(
            1,
            message=f"🛑 [ERR-CONFIG-FAILED] Invalid --stall-timeout value ({raw_stall_timeout}): value must be greater than 0 seconds to avoid infinite stall alert loop.",
        )

    # Enforce 5-case feature resolution matrix & path confinement upfront
    try:
        resolved_feature_dir = find_feature_dir(root_path, feature=feature_arg)
    except PathConfinementError as exc:
        return SpawnExitStatus(2, message=f"Error: {exc}", model=resolved_model)
    except (StatePersistenceError, StateError) as exc:
        return SpawnExitStatus(1, message=f"Error: {exc}", model=resolved_model)

    # [ANCH-SPAWN-01]: Persist Command Center conversation anchor if present in environment
    cc_conv_id = (
        active_env.get("ANTIGRAVITY_CONVERSATION_ID")
        or active_env.get("COMMAND_CENTER_CONV_ID")
        or active_env.get("COMMAND_CENTER_CONVERSATION_ID")
        or active_env.get("ANTIGRAVITY_COMMAND_CENTER_CONV_ID")
        or ""
    ).strip()
    if cc_conv_id and resolved_feature_dir is not None:
        sess_f = resolved_feature_dir / "session.json"
        if sess_f.is_file():
            try:
                s_data = json.loads(sess_f.read_text(encoding="utf-8"))
                if isinstance(s_data, dict) and s_data.get("commandCenterConvId") != cc_conv_id:
                    s_data["commandCenterConvId"] = cc_conv_id
                    sess_f.write_text(json.dumps(s_data, indent=2) + "\n", encoding="utf-8")
            except Exception:
                pass
        st_f = resolved_feature_dir / "execution-state.json"
        if st_f.is_file():
            try:
                st_data = json.loads(st_f.read_text(encoding="utf-8"))
                if isinstance(st_data, dict) and st_data.get("commandCenterConvId") != cc_conv_id:
                    st_data["commandCenterConvId"] = cc_conv_id
                    st_f.write_text(json.dumps(st_data, indent=2) + "\n", encoding="utf-8")
            except Exception:
                pass

    # [REAC-SPAWN-01]: Handle inbound reactive completion signal if provided
    if getattr(args, "signal", None):
        sig_res = handle_reactive_signal(
            args.signal,
            root_dir=root_path,
            feature_dir=resolved_feature_dir,
            feature=feature_arg,
            auto=bool(getattr(args, "auto", False)),
            model=resolved_model,
            executable=executable,
        )
        return SpawnExitStatus(
            0 if sig_res.success else 1,
            message=sig_res.diagnostic,
            target_tickets=[sig_res.spawned_ticket] if sig_res.spawned_ticket else [],
            spawned_conversations={sig_res.spawned_ticket: sig_res.spawned_conversation_id} if (sig_res.spawned_ticket and sig_res.spawned_conversation_id) else {},
            model=resolved_model,
        )

    is_frontier = getattr(args, "frontier", False)
    is_unclaim = getattr(args, "unclaim", None) is not None
    has_spawn_targets = bool(is_frontier or getattr(args, "tickets", None))
    allow_shared_tree = bool(getattr(args, "allow_shared_tree", False))

    explicit_targets: list[str] = []
    if args.tickets and not is_unclaim:
        quoted = extract_quoted_tickets(args.tickets)
        if quoted:
            for t in quoted:
                if t not in explicit_targets:
                    explicit_targets.append(t)
        for t in parse_targets(args.tickets):
            if t not in explicit_targets:
                explicit_targets.append(t)

    # [ERR-SHARED-TREE-CONC]: Reject explicit multi-ticket CLI requests before any disk mutation
    if len(explicit_targets) > DEFAULT_SAFE_CONCURRENCY and not allow_shared_tree:
        err_msg = (
            f"🛑 [ERR-SHARED-TREE-CONC] Refusing to spawn {len(explicit_targets)} concurrent worker tabs "
            f"({', '.join(explicit_targets)}) on a shared working tree without '--allow-shared-tree'.\n"
            "Recommended alternatives:\n"
            "  - Parallel worktree isolation: use native `/swarm` (`workspace: \"share\"`)\n"
            "  - Safe serial wave progression: run with `--frontier --auto` (caps to 1 ticket per wave)\n"
            "  - Explicit shared-tree opt-in: pass `--allow-shared-tree` (up to 5 orthogonal tickets)"
        )
        return SpawnExitStatus(
            1,
            message=err_msg,
            target_tickets=[],
            spawned_conversations={},
            model=resolved_model,
        )

    # [WATCH-SPAWN-01]: Standalone filesystem watcher (when no tickets/--frontier/--unclaim given)
    if getattr(args, "watch", False) and not has_spawn_targets and not is_unclaim:
        timeout_val = getattr(args, "timeout", 3600) or 3600
        stall_timeout_val = (
            getattr(args, "stall_timeout", DEFAULT_STALL_TIMEOUT_SECONDS)
            or DEFAULT_STALL_TIMEOUT_SECONDS
        )
        watch_code, watch_msg = watch_for_signals(
            root_dir=root_path,
            feature_dir=resolved_feature_dir,
            feature=feature_arg,
            timeout=timeout_val,
            stall_timeout=stall_timeout_val,
            app_data_dir=getattr(args, "app_data_dir", None) or active_env.get("AGY_APP_DATA_DIR"),
        )
        return SpawnExitStatus(watch_code, message=watch_msg)

    # [GATE-01]: Autonomous pre-flight reconciliation before computing candidate tickets
    if not _is_live_test_dry_run(
        is_frontier,
        active_env,
        is_live_host_agentapi=is_live_host_agentapi,
    ):
        reconcile_preflight(
            root_path,
            feature=feature_arg,
            feature_dir=resolved_feature_dir,
        )

    if is_unclaim:
        unclaim_targets: list[str] = []
        if isinstance(args.unclaim, str) and args.unclaim:
            unclaim_targets.append(args.unclaim)
        if args.tickets:
            quoted = extract_quoted_tickets(args.tickets)
            if quoted:
                unclaim_targets.extend(quoted)
            unclaim_targets.extend(args.tickets)

        targets_to_unclaim = parse_targets(unclaim_targets)
        if not targets_to_unclaim and unclaim_targets:
            for t in unclaim_targets:
                clean = str(t).strip().lstrip("#")
                if clean:
                    targets_to_unclaim.append(f"{int(clean):02d}" if clean.isdigit() else clean)

        if not targets_to_unclaim:
            return SpawnExitStatus(
                1,
                message=(
                    "🛑 [ERR-UNCLAIM-FAILED] Ticket identifier is required for --unclaim/--reset.\n"
                    "Usage: ./scripts/implement-spawn.sh --unclaim <ticket-id> or <ticket-id> --unclaim"
                ),
                model=resolved_model,
            )

        unclaim_res = unclaim_tickets_atomic(
            targets=targets_to_unclaim,
            root_dir=root_path,
            feature=feature_arg,
            feature_dir=resolved_feature_dir,
        )
        if unclaim_res.success and resolved_feature_dir:
            disarm_f = resolved_feature_dir / ".spawn_disarm"
            if disarm_f.is_file():
                try:
                    disarm_f.unlink(missing_ok=True)
                except OSError:
                    pass
        return SpawnExitStatus(
            0 if unclaim_res.success else 1,
            message=unclaim_res.diagnostic,
            target_tickets=unclaim_res.unclaimed_tickets or targets_to_unclaim,
            model=resolved_model,
        )

    # Resolve target tickets from explicit inputs, quote mode, or --frontier
    target_tickets: list[str] = []
    if is_frontier:
        frontier_tickets = resolve_active_frontier(
            root_path,
            feature=feature_arg,
            feature_dir=resolved_feature_dir,
        )
        for t in frontier_tickets:
            if t not in target_tickets:
                target_tickets.append(t)

    if explicit_targets:
        for t in explicit_targets:
            if t not in target_tickets:
                target_tickets.append(t)

    limit = getattr(args, "limit", None)
    force = getattr(args, "force", False)

    safe_concurrency_advisory: str | None = None
    if is_frontier and not allow_shared_tree and len(target_tickets) > DEFAULT_SAFE_CONCURRENCY:
        total_frontier = len(target_tickets)
        target_tickets = target_tickets[:DEFAULT_SAFE_CONCURRENCY]
        safe_concurrency_advisory = (
            f"ℹ️ [CONC-SAFE-01] Shared-tree safe concurrency default capped this wave to "
            f"{DEFAULT_SAFE_CONCURRENCY} ticket ({target_tickets[0]}) out of {total_frontier} unblocked frontier tickets.\n"
            "Use native `/swarm` (`workspace: \"share\"`) for parallel worktree isolation, "
            "or pass `--allow-shared-tree` to opt in to multi-tab shared-tree dispatch."
        )
    elif limit is not None and limit > 0:
        target_tickets = target_tickets[:limit]

    # [ERR-ING-01]: Validate that targets could be resolved if not in autonomous frontier or unclaim mode
    if not target_tickets and not is_frontier:
        err_msg = (
            "🛑 [ERR-PARSE-EMPTY] Unable to resolve target ticket from prompt.\n"
            "No extractable ticket number, issue file path, or quote block detected.\n"
            "Valid invocation patterns:\n"
            "  - Explicit ticket:    /implement-spawn <NN> (e.g. /implement-spawn 06 or #06)\n"
            "  - Frontier mode:      /implement-spawn --frontier\n"
            "  - Quote mode:         /implement-spawn '> /implement .scratch/.../issues/06-name.md\\n/implement-spawn kerjakan tiket ini'"
        )
        return SpawnExitStatus(1, message=err_msg, model=resolved_model)

    # [ERR-GATE-02]: Autonomous circular dependency guard halts execution before ticket processing
    cycle_check = validate_ticket_blockers(
        root_dir=root_path,
        feature=feature_arg,
        feature_dir=resolved_feature_dir,
    )
    if cycle_check.cycle_detected:
        return SpawnExitStatus(1, message=cycle_check.diagnostic, model=resolved_model)

    # [ERR-CONC-01]: Concurrency batch governor halts unbounded parallel spawning (>5 tabs)
    if target_tickets:
        gov_res = check_concurrency_governor(
            target_tickets,
            is_frontier=is_frontier,
            threshold=DEFAULT_MAX_CONCURRENCY,
            force=force,
        )
        if not gov_res.allowed:
            return SpawnExitStatus(
                1,
                message=gov_res.diagnostic,
                target_tickets=target_tickets,
                spawned_conversations={},
                model=resolved_model,
            )

    # [ERR-CONC-02]: Physical seam collision detection across candidate tickets
    seam_collision_diag: str | None = None
    if len(target_tickets) > 1:
        collision_res = detect_seam_collisions(
            target_tickets,
            root_dir=root_path,
            feature_dir=resolved_feature_dir,
            feature=feature_arg,
        )
        if collision_res.has_collision:
            seam_collision_diag = collision_res.diagnostic
            # Fall back to sequential execution: launch only primary ticket
            target_tickets = collision_res.allowed_targets

    should_spawn = False
    if active_env.get("AGY_SPAWN_TABS") == "0":
        should_spawn = False
    elif active_env.get("AGY_SPAWN_TABS") == "1":
        should_spawn = True
    elif active_env.get("AGY_TEST_MODE") == "1":
        if not is_live_host_agentapi:
            should_spawn = (spawn_tabs is not False)
        else:
            should_spawn = False
    elif spawn_tabs is True:
        should_spawn = True
    elif spawn_tabs is False:
        should_spawn = False
    else:
        if not is_live_host_agentapi:
            should_spawn = True

    # [EDGE-GATE-01] & [ERR-GATE-01]: Check claim conflicts and candidate ticket blockers
    if target_tickets:
        conflict = check_claim_conflicts(
            targets=target_tickets,
            root_dir=root_path,
            feature=feature_arg,
            feature_dir=resolved_feature_dir,
        )
        if conflict.has_conflict:
            return SpawnExitStatus(1, message=conflict.diagnostic, model=resolved_model)

        # [CLAIM-01] & [ERR-CLAIM-01]: Atomic disk claiming and task graph synchronization
        feature_dir = resolved_feature_dir
        if feature_dir and (feature_dir / "issues").is_dir():
            # [TEST-ISO-02] & [ERR-TEST-ISO-02]: Test-Mode Live Disk Safeguard
            # When AGY_TEST_MODE=1 is active and execution targets a live host workspace
            # without a mock executable (is_live_host_agentapi=True, so should_spawn=False)
            # and AGY_SPAWN_TABS is unset, suppress claim_tickets_atomic under frontier mode
            # to prevent leaving claimed tickets stuck as in-progress or creating orphan tokens.
            # Explicit AGY_SPAWN_TABS=0 and mock executable runners continue to perform claims.
            is_live_test_dry_run = _is_live_test_dry_run(
                is_frontier,
                active_env,
                is_live_host_agentapi=is_live_host_agentapi,
            )

            if not is_live_test_dry_run:
                claim_res = claim_tickets_atomic(
                    targets=target_tickets,
                    root_dir=root_path,
                    feature=feature_arg,
                    feature_dir=feature_dir,
                )
                if not claim_res.success:
                    return SpawnExitStatus(1, message=claim_res.diagnostic, model=resolved_model)

                # [EDGE-CONC-01]: Concurrent claim race handling across parallel spawners
                if claim_res.race_detected and not claim_res.claimed_tickets:
                    msg = claim_res.diagnostic
                    if seam_collision_diag:
                        msg = f"{seam_collision_diag}\n\n{msg}"
                    return SpawnExitStatus(
                        0,
                        message=msg,
                        target_tickets=[],
                        spawned_conversations={},
                        model=resolved_model,
                    )

                if claim_res.claimed_tickets:
                    target_tickets = claim_res.claimed_tickets

            if should_spawn:
                # [CONC-01]: Single-ticket default safe execution path
                if len(target_tickets) == 1:
                    target = target_tickets[0]
                    spawn_res = spawn_conversation_tab(
                        target,
                        model=resolved_model,
                        root_dir=root_path,
                        feature_dir=feature_dir,
                        feature=feature_arg,
                        executable=executable,
                        env=active_env,
                    )
                    if not spawn_res.success:
                        return SpawnExitStatus(
                            1,
                            message=spawn_res.diagnostic,
                            target_tickets=target_tickets,
                            spawned_conversations={},
                            model=resolved_model,
                        )
                    cid = spawn_res.conversation_id or ""
                    spawned_conversations = {target: cid}
                    turn_result = finalize_spawning_turn(
                        [spawn_res],
                        root_dir=root_path,
                        feature_dir=feature_dir,
                        feature=feature_arg,
                    )
                    return _finalize_watcher_after_spawn(
                        feedback=str(turn_result),
                        seam_collision_diag=seam_collision_diag,
                        argv=argv,
                        args=args,
                        root_path=root_path,
                        feature_dir=feature_dir,
                        target_tickets=target_tickets,
                        spawned_conversations=spawned_conversations,
                        resolved_model=resolved_model,
                        active_env=active_env,
                        executable=executable,
                        safe_concurrency_advisory=safe_concurrency_advisory,
                    )
                else:
                    # Multi-ticket spawning (Ticket 12 handles Concurrency Advisory and batch governor)
                    # Ticket 14: Clickable Conversation Links & Partial Spawn Rollback ([FEED-01], [EDGE-FEED-01])
                    succeeded_results: list[SpawnTabResult] = []
                    failed_results: list[SpawnTabResult] = []
                    multi_spawned: dict[str, str] = {}

                    for target in target_tickets:
                        spawn_res = spawn_conversation_tab(
                            target,
                            model=resolved_model,
                            root_dir=root_path,
                            feature_dir=feature_dir,
                            feature=feature_arg,
                            executable=executable,
                            env=active_env,
                        )
                        if spawn_res.success:
                            succeeded_results.append(spawn_res)
                            multi_spawned[target] = spawn_res.conversation_id or ""
                        else:
                            failed_results.append(spawn_res)

                    if not succeeded_results and failed_results:
                        diag = "\n\n".join(f.diagnostic for f in failed_results)
                        if seam_collision_diag:
                            diag = f"{seam_collision_diag}\n\n{diag}"
                        return SpawnExitStatus(
                            1,
                            message=diag,
                            target_tickets=target_tickets,
                            spawned_conversations={},
                            model=resolved_model,
                        )

                    multi_turn_result = finalize_spawning_turn(
                        succeeded_results,
                        failed_results=failed_results,
                        root_dir=root_path,
                        feature_dir=feature_dir,
                        feature=feature_arg,
                    )
                    return _finalize_watcher_after_spawn(
                        feedback=str(multi_turn_result),
                        seam_collision_diag=seam_collision_diag,
                        argv=argv,
                        args=args,
                        root_path=root_path,
                        feature_dir=feature_dir,
                        target_tickets=target_tickets,
                        spawned_conversations=multi_spawned,
                        resolved_model=resolved_model,
                        active_env=active_env,
                        executable=executable,
                        safe_concurrency_advisory=safe_concurrency_advisory,
                    )

    if (
        is_frontier
        and not target_tickets
        and should_spawn
        and _should_use_native_watch(args, active_env)
        and resolved_feature_dir is not None
        and (resolved_feature_dir / "issues").is_dir()
    ):
        return _finalize_watcher_after_spawn(
            feedback="",
            seam_collision_diag=seam_collision_diag,
            argv=argv,
            args=args,
            root_path=root_path,
            feature_dir=resolved_feature_dir,
            target_tickets=[],
            spawned_conversations={},
            resolved_model=resolved_model,
            active_env=active_env,
            executable=executable,
            safe_concurrency_advisory=safe_concurrency_advisory,
        )

    if is_frontier and not target_tickets:
        msg = "⏳ Standby: No unblocked frontier tickets ready for execution."
    elif target_tickets:
        msg = f"implement-spawn initialized at {root_path} (targets: {', '.join(target_tickets)})"
    else:
        msg = f"implement-spawn initialized at {root_path}"

    msg_parts: list[str] = []
    if safe_concurrency_advisory:
        msg_parts.append(safe_concurrency_advisory)
    if seam_collision_diag:
        msg_parts.append(seam_collision_diag)
    msg_parts.append(msg)
    return SpawnExitStatus(
        0,
        message="\n\n".join(msg_parts),
        target_tickets=target_tickets,
        spawned_conversations={},
        model=resolved_model,
    )


def main(argv: Sequence[str] | None = None) -> SpawnExitStatus:
    """
    Main entrypoint wrapper for CLI execution.
    """
    status = implement_spawn_entrypoint(argv, spawn_tabs=True)
    if status.code == 0:
        if status.message:
            sys.stdout.write(status.message + "\n")
    else:
        if status.message:
            sys.stderr.write(status.message + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
