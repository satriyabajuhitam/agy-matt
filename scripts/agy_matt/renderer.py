"""
scripts/agy_matt/renderer.py

Pure, unidirectional, idempotent Four-Stage Task Graph Cockpit renderer.
Projects exclusively from FeatureState (state.json) and on-disk ticket
frontmatter (issues/*.md) without ever reading, regex-patching, or
reverse-parsing any pre-existing task-graph.md.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import tempfile

from .dag import DagCycleError, compute_active_frontier, parse_ticket_blockers
from .state import (
    FeatureState,
    PathConfinementError,
    PhaseState,
    StateError,
    StatePersistenceError,
    TicketState,
    load_state,
    resolve_confined_path,
    short_commit_sha,
)

__all__ = [
    "ScaffoldEmptyError",
    "render_task_graph",
    "write_task_graph",
]

_NON_TICKET_FILES: frozenset[str] = frozenset(
    {"readme.md", "index.md", "task-graph.md", "spec.md"}
)
_HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_TICKET_STEM_ID_RE = re.compile(r"^([0-9]{1,3})(?:[-_.]|$)")
_H1_ID_RE = re.compile(r"^#+\s+([0-9]{1,3})\s*:", re.MULTILINE)
_H1_TITLE_RE = re.compile(r"^#+\s+(?:[0-9]{1,3}\s*:\s*)?(.+)$", re.MULTILINE)
_FENCE_RE = re.compile(r"^[ \t]*`{3,}")
_META_LINE_RE = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?\*\*([A-Za-z0-9_\s-]+?)\s*(?::\*\*|\*\*\s*:)[ \t]*(.*?)$"
)
_PLAIN_STATUS_RE = re.compile(r"(?im)^[ \t]*Status:[ \t]*(.+)$")
_RESOLVED_STATUSES: frozenset[str] = frozenset(
    {"resolved", "closed", "completed", "done"}
)
_IN_PROGRESS_STATUSES: frozenset[str] = frozenset({"in-progress", "in_progress"})
_STATUS_EMOJIS: tuple[str, ...] = ("✅", "🟡", "⏳", "⬜", "⚠️")


class ScaffoldEmptyError(StateError, ValueError):
    """[ERR-SCAFFOLD-EMPTY] Raised when rendering a dashboard for a feature with zero ticket files."""


@dataclass(frozen=True, slots=True)
class _DiskTicket:
    tid: str
    file: str
    title: str
    blockers: tuple[str, ...]
    status: str
    commit_sha: str | None


@dataclass(frozen=True, slots=True)
class _RenderedTicket:
    tid: str
    file: str
    title: str
    blockers: tuple[str, ...]
    status: str
    commit_sha: str | None


def _resolve_feature_base(feature_dir: Path | str) -> Path:
    p = Path(feature_dir)
    if p.name == "state.json":
        return p.parent
    return p


def _ticket_sort_key(tid: str) -> tuple[int, int, str]:
    cleaned = tid.strip().lstrip("#")
    if cleaned.isdigit():
        return (0, int(cleaned), tid)
    return (1, 0, tid.lower())


def _strip_status_prefix(raw_status: str) -> str:
    cleaned = raw_status.strip().strip("`*_ ")
    for prefix in _STATUS_EMOJIS:
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip("`*_ ")
    return cleaned


def _is_resolved_status(raw_status: str) -> bool:
    return _strip_status_prefix(raw_status).lower().replace(" ", "-") in _RESOLVED_STATUSES


def _is_in_progress_status(raw_status: str) -> bool:
    return _strip_status_prefix(raw_status).lower().replace(" ", "-") in _IN_PROGRESS_STATUSES


def _format_ticket_status(raw_status: str) -> str:
    stripped = _strip_status_prefix(raw_status)
    if _is_resolved_status(raw_status):
        return "✅ resolved"
    if _is_in_progress_status(raw_status):
        return "🟡 in-progress"
    return stripped or "ready-for-agent"


def _escape_cell(text: str) -> str:
    collapsed = re.sub(r"[\r\n]+", " ", text).strip()
    return re.sub(
        r"(\\*)\|",
        lambda m: m.group(1) + (r"\|" if len(m.group(1)) % 2 == 0 else "|"),
        collapsed,
    )


def _clean_frontier_title(tid: str, title: str) -> str:
    cleaned = re.sub(r"[\r\n]+", " ", title).strip()
    if cleaned.startswith(f"{tid}:"):
        cleaned = cleaned[len(tid) + 1 :].strip()
    return re.sub(
        r"\s*\((?:Resolved|In Progress|Frontier)\)$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()


def _parse_single_ticket_md(ticket_path: Path) -> _DiskTicket:
    content = ticket_path.read_text(encoding="utf-8").replace("\r\n", "\n")

    m_id = _TICKET_STEM_ID_RE.match(ticket_path.stem)
    if m_id:
        tid = f"{int(m_id.group(1)):02d}"
    else:
        m_h1_id = _H1_ID_RE.search(content)
        tid = f"{int(m_h1_id.group(1)):02d}" if m_h1_id else ticket_path.stem

    m_title = _H1_TITLE_RE.search(content)
    title = m_title.group(1).strip() if m_title else ticket_path.stem

    meta: dict[str, str] = {}
    plain_status: str | None = None
    lines = content.splitlines()
    idx = 0
    in_fence = False
    while idx < len(lines):
        line = lines[idx]
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            idx += 1
            continue
        if in_fence:
            idx += 1
            continue

        m = _META_LINE_RE.match(line)
        if m:
            key = m.group(1).strip().lower()
            val = re.sub(r"<!--.*?-->", "", m.group(2)).strip()
            if not val:
                continuation: list[str] = []
                j = idx + 1
                while j < len(lines):
                    next_line = lines[j]
                    if re.match(r"^[ \t]*(?:[-*][ \t]+)?\*\*", next_line) or re.match(
                        r"^[ \t]*#", next_line
                    ):
                        break
                    stripped = next_line.strip()
                    if (
                        stripped.startswith("- ")
                        or stripped.startswith("* ")
                        or (continuation and stripped)
                    ):
                        continuation.append(stripped)
                        j += 1
                    elif not stripped and not continuation:
                        j += 1
                    else:
                        break
                if continuation:
                    val = "\n".join(continuation)
                    idx = j - 1
            if key not in meta:
                meta[key] = val
        elif plain_status is None:
            m_plain = _PLAIN_STATUS_RE.match(line)
            if m_plain:
                plain_status = re.sub(r"<!--.*?-->", "", m_plain.group(1)).strip()
        idx += 1

    if "status" not in meta and plain_status is not None:
        meta["status"] = plain_status

    raw_blockers = meta.get("blocked by", meta.get("blocked_by", ""))
    blockers = tuple(parse_ticket_blockers(raw_blockers))
    status = _strip_status_prefix(meta.get("status", "ready-for-agent")) or "ready-for-agent"

    raw_commit = meta.get(
        "verified commit",
        meta.get("verified commit sha", meta.get("commit sha", meta.get("commit", ""))),
    ).strip("`*_ \t")
    commit_sha: str | None = None
    if raw_commit and raw_commit != "-" and _HEX_SHA_RE.fullmatch(raw_commit):
        commit_sha = raw_commit.lower()

    return _DiskTicket(
        tid=tid,
        file=ticket_path.name,
        title=title,
        blockers=blockers,
        status=status,
        commit_sha=commit_sha,
    )


def _scan_issue_tickets(base_dir: Path) -> dict[str, _DiskTicket]:
    issues_dir = base_dir / "issues"
    if issues_dir.is_symlink():
        raise PathConfinementError(f"Symlinked issues directory rejected: '{issues_dir}'")
    if not issues_dir.is_dir():
        raise ScaffoldEmptyError(
            f"[ERR-SCAFFOLD-EMPTY] No ticket files found in .scratch/{base_dir.name}/issues/. "
            "Deconstruct spec before rendering dashboard."
        )
    confined_issues = resolve_confined_path(
        base_dir, issues_dir, must_exist=True, allow_equal=False, check_readable=True
    )

    ticket_files: list[Path] = []
    for p in sorted(confined_issues.glob("*.md")):
        if p.name.lower() in _NON_TICKET_FILES:
            continue
        if p.is_symlink():
            raise PathConfinementError(f"Symlinked ticket file rejected: '{p}'")
        if not p.is_file():
            continue
        ticket_files.append(
            resolve_confined_path(
                confined_issues, p, must_exist=True, allow_equal=False, check_readable=True
            )
        )
    if not ticket_files:
        raise ScaffoldEmptyError(
            f"[ERR-SCAFFOLD-EMPTY] No ticket files found in .scratch/{base_dir.name}/issues/. "
            "Deconstruct spec before rendering dashboard."
        )

    disk_tickets: dict[str, _DiskTicket] = {}
    for ticket_path in ticket_files:
        parsed = _parse_single_ticket_md(ticket_path)
        disk_tickets[parsed.tid] = parsed
    return disk_tickets


def _merge_tickets(
    state_tickets: dict[str, TicketState],
    disk_tickets: dict[str, _DiskTicket],
) -> list[_RenderedTicket]:
    all_ids = sorted(set(state_tickets.keys()) | set(disk_tickets.keys()), key=_ticket_sort_key)
    merged: list[_RenderedTicket] = []
    for tid in all_ids:
        s_ticket = state_tickets.get(tid)
        d_ticket = disk_tickets.get(tid)

        raw_file = (
            d_ticket.file
            if d_ticket is not None
            else (
                s_ticket.file.strip()
                if s_ticket is not None and s_ticket.file.strip()
                else f"{tid}.md"
            )
        )
        file_name = Path(raw_file.replace("\\", "/")).name or f"{tid}.md"
        if s_ticket is not None and s_ticket.title.strip():
            title = s_ticket.title.strip()
        elif d_ticket is not None and d_ticket.title.strip():
            title = d_ticket.title.strip()
        else:
            title = Path(file_name).stem

        if s_ticket is not None and s_ticket.blockers:
            blockers = tuple(parse_ticket_blockers(s_ticket.blockers))
        elif d_ticket is not None:
            blockers = d_ticket.blockers
        else:
            blockers = ()

        if s_ticket is not None and s_ticket.status.strip():
            status = s_ticket.status.strip()
        elif d_ticket is not None:
            status = d_ticket.status
        else:
            status = "ready-for-agent"

        if s_ticket is not None and s_ticket.commitSha:
            commit_sha: str | None = s_ticket.commitSha
        elif d_ticket is not None:
            commit_sha = d_ticket.commit_sha
        else:
            commit_sha = None

        merged.append(
            _RenderedTicket(
                tid=tid,
                file=file_name,
                title=title,
                blockers=blockers,
                status=status,
                commit_sha=commit_sha,
            )
        )
    return merged


def _compute_frontier_ids(tickets: list[_RenderedTicket]) -> list[str]:
    dag_payload: list[dict[str, object]] = [
        {
            "id": t.tid,
            "status": t.status,
            "blockers": list(t.blockers),
        }
        for t in tickets
    ]
    try:
        return compute_active_frontier(dag_payload, exclude_in_progress=False)
    except DagCycleError:
        known_ids = {t.tid for t in tickets}
        resolved_ids = {t.tid for t in tickets if _is_resolved_status(t.status)}
        fallback: list[str] = []
        for t in tickets:
            if _is_resolved_status(t.status):
                continue
            relevant_blockers = [b for b in t.blockers if b in known_ids and b != t.tid]
            if all(b in resolved_ids for b in relevant_blockers):
                fallback.append(t.tid)
        return fallback


def _safe_mermaid_label(text: str) -> str:
    collapsed = re.sub(r"[\r\n]+", " ", text).strip()
    return collapsed.replace('"', "#quot;").replace("[", "(").replace("]", ")")


def _render_mermaid_dag(
    tickets: list[_RenderedTicket],
    frontier_set: set[str],
) -> str:
    known_ids = {t.tid for t in tickets}
    resolved_nodes: list[str] = []
    in_progress_nodes: list[str] = []
    frontier_nodes: list[str] = []
    blocked_nodes: list[str] = []
    link_lines: list[str] = []

    for t in tickets:
        safe_id = re.sub(r"[^a-zA-Z0-9_]", "_", t.tid) or "unknown"
        node_var = f"T{safe_id}"
        clean_title = _safe_mermaid_label(_clean_frontier_title(t.tid, t.title))

        if _is_resolved_status(t.status):
            resolved_nodes.append(f'    {node_var}["{t.tid}: {clean_title} (Resolved)"]')
        elif _is_in_progress_status(t.status):
            in_progress_nodes.append(f'    {node_var}["{t.tid}: {clean_title} (In Progress)"]')
        elif t.tid in frontier_set:
            frontier_nodes.append(f'    {node_var}["{t.tid}: {clean_title} (Frontier)"]')
        else:
            blocked_nodes.append(f'    {node_var}["{t.tid}: {clean_title}"]')

        for blocker in t.blockers:
            if blocker in known_ids and blocker != t.tid:
                safe_b = re.sub(r"[^a-zA-Z0-9_]", "_", blocker) or "unknown"
                link_lines.append(f"  T{safe_b} --> {node_var}")

    subgraphs = [
        ('subgraph S_RESOLVED["✅ Completed & Verified"]', resolved_nodes, "empty_resolved"),
        ('subgraph S_IN_PROGRESS["🟡 In Progress"]', in_progress_nodes, "empty_in_progress"),
        ('subgraph S_FRONTIER["🎯 Active Frontier (Ready to Start)"]', frontier_nodes, "empty_frontier"),
        ('subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]', blocked_nodes, "empty_blocked"),
    ]

    lines: list[str] = ["```mermaid", "graph TD"]
    cluster_reps: list[tuple[str, bool]] = []

    for header, nodes, empty_var in subgraphs:
        lines.append(f"  {header}")
        if nodes:
            lines.extend(nodes)
            rep_var = nodes[0].strip().split("[", 1)[0].strip()
            cluster_reps.append((rep_var, False))
        else:
            lines.append("    %% None")
            lines.append(f'    {empty_var}["(None)"]')
            cluster_reps.append((empty_var, True))
        lines.append("  end")
        lines.append("")

    hierarchy_links: list[str] = []
    for idx in range(len(cluster_reps) - 1):
        curr_rep, curr_empty = cluster_reps[idx]
        next_rep, next_empty = cluster_reps[idx + 1]
        if curr_empty or next_empty:
            hierarchy_links.append(f"  {curr_rep} ~~~ {next_rep}")

    lines.extend(link_lines)
    lines.extend(hierarchy_links)
    while lines and lines[-1] == "":
        lines.pop()
    lines.append("```")
    return "\n".join(lines)


def _render_phase_row(
    phase_num: str,
    phase_name: str,
    command: str,
    default_deliverable: str,
    phase_state: PhaseState | None,
) -> str:
    status_val = (
        phase_state.status.strip()
        if phase_state is not None and phase_state.status.strip()
        else "⬜ pending"
    )
    deliv_val = (
        phase_state.deliverable.strip()
        if phase_state is not None and phase_state.deliverable.strip()
        else default_deliverable
    )
    return (
        f"| {phase_num} | {_escape_cell(phase_name)} | {_escape_cell(status_val)} "
        f"| {_escape_cell(command)} | {_escape_cell(deliv_val)} |"
    )


def _is_fix_loop_active(phase_state: PhaseState | None) -> bool:
    if phase_state is None:
        return False
    lower = phase_state.status.lower()
    return "fix-loop" in lower and "escalated" not in lower


def _render_from_state(
    state: FeatureState,
    tickets: list[_RenderedTicket],
    *,
    include_mermaid: bool = False,
) -> str:
    slug = state.feature.strip() or "<slug>"
    title = re.sub(r"[\r\n]+", " ", state.title).strip() or slug
    mission = re.sub(r"[\r\n]+", " ", state.mission).strip() or f"Deliver {title}."

    total_tickets = len(tickets)
    resolved_count = sum(1 for t in tickets if _is_resolved_status(t.status))
    all_resolved = total_tickets > 0 and resolved_count == total_tickets

    p8 = state.phases.get("8")
    p8_status_lower = p8.status.lower() if p8 is not None else ""
    active_phase_lower = state.activePhase.strip().lower()

    if total_tickets == 0:
        current_stage_text = "Stage I — Inception & Architecture"
    elif not all_resolved:
        current_stage_text = (
            f"Stage II — Implementation Swarm ({resolved_count}/{total_tickets} resolved)"
        )
    elif (
        active_phase_lower in ("retro", "retrospective", "8")
        or "in-progress" in p8_status_lower
        or "completed" in p8_status_lower
        or (p8 is not None and "✅" in p8.status)
    ):
        current_stage_text = (
            f"Stage IV — Retrospective ({resolved_count}/{total_tickets} resolved)"
        )
    else:
        current_stage_text = (
            f"Stage III — Verification & Delivery ({resolved_count}/{total_tickets} resolved)"
        )

    stage_1_lines = [
        "## Stage I: Inception & Architecture (Command Center)",
        "| # | Phase | Status | Command | Deliverable |",
        "| :-: | :--- | :---: | :--- | :--- |",
        _render_phase_row(
            "1",
            "Inception & Grilling",
            "`/grill-with-docs`",
            "`GLOSSARY.md`, `docs/adr/`",
            state.phases.get("1"),
        ),
        _render_phase_row(
            "2",
            "Living / Delta Spec",
            "`/to-spec`",
            f"`.scratch/{slug}/spec.md`",
            state.phases.get("2"),
        ),
        _render_phase_row(
            "3",
            "Ticket Decomposition",
            "`/to-tickets`",
            f"`.scratch/{slug}/issues/*.md`",
            state.phases.get("3"),
        ),
    ]

    frontier_ids = _compute_frontier_ids(tickets)
    frontier_set = set(frontier_ids)
    tickets_by_id = {t.tid: t for t in tickets}
    known_ids = set(tickets_by_id.keys())

    frontier_lines: list[str] = []
    for fid in frontier_ids:
        t = tickets_by_id.get(fid)
        if t is None:
            continue
        clean_title = _clean_frontier_title(t.tid, t.title)
        suffix = " (🟡 in-progress)" if _is_in_progress_status(t.status) else ""
        frontier_lines.append(f"- [{t.tid}: {clean_title}](issues/{t.file}){suffix}")

    if not frontier_lines:
        if all_resolved:
            frontier_lines.append("*(None — all tickets resolved)*")
        else:
            frontier_lines.append("*(None)*")

    progress_emoji = "✅" if all_resolved else "🟡"
    progress_line = f"*Progress: {progress_emoji} {resolved_count} dari {total_tickets} tiket selesai*"

    ticket_table_lines = [
        "| Ticket | Title | Blockers | Status | Verified Commit |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for t in tickets:
        ticket_link = f"[{_escape_cell(t.tid)}](issues/{_escape_cell(t.file)})"
        relevant_blockers = [b for b in t.blockers if b in known_ids and b != t.tid]
        if relevant_blockers:
            blockers_cell = ", ".join(relevant_blockers)
        elif t.tid in frontier_set and not _is_in_progress_status(t.status):
            blockers_cell = "None (Frontier)"
        else:
            blockers_cell = "None"
        status_cell = _format_ticket_status(t.status)
        commit_cell = short_commit_sha(t.commit_sha)
        ticket_table_lines.append(
            f"| {ticket_link} | {_escape_cell(t.title)} | {_escape_cell(blockers_cell)} "
            f"| {_escape_cell(status_cell)} | {_escape_cell(commit_cell)} |"
        )

    stage_2_lines = [
        "## Stage II: Implementation Swarm",
        progress_line,
        "",
        "### 🎯 Active Frontier (Ready to Start)",
        *frontier_lines,
        "",
        "### Status Progress Table",
        *ticket_table_lines,
    ]

    p5 = state.phases.get("5")
    p6 = state.phases.get("6")
    p7 = state.phases.get("7")
    remediation_subrow = "| | ↳ Remediation Fix | 🟡 in-progress | `/implement fix` | Target fix scope |"

    stage_3_lines = [
        "## Stage III: Verification & Delivery (Evaluation Pipeline)",
        "| # | Phase | Status | Command | Deliverable |",
        "| :-: | :--- | :---: | :--- | :--- |",
        _render_phase_row(
            "5",
            "Two-Axis Code Review",
            "`/code-review`",
            f"`.scratch/{slug}/code-review.md`",
            p5,
        ),
    ]
    if _is_fix_loop_active(p5):
        stage_3_lines.append(remediation_subrow)

    stage_3_lines.append(
        _render_phase_row(
            "6",
            "Semantic Security Audit (optional / attack-surface dependent)",
            "`/security-audit`",
            f"`.scratch/{slug}/security-audit.md`",
            p6,
        )
    )
    if _is_fix_loop_active(p6):
        stage_3_lines.append(remediation_subrow)

    stage_3_lines.append(
        _render_phase_row(
            "7",
            "Pull Request & Sync",
            "`/pr`",
            "Draft PR & Spec Reconciliation",
            p7,
        )
    )

    stage_4_lines = [
        "## Stage IV: Retrospective",
        "| # | Phase | Status | Command | Deliverable |",
        "| :-: | :--- | :---: | :--- | :--- |",
        _render_phase_row(
            "8",
            "Retrospective",
            "`/retro`",
            "Automated Checks & Hooks",
            p8,
        ),
    ]

    sections = [
        f"# 🧭 Task Graph: {title}\n\n> **Mission**: {mission}\n> **Current Stage**: {current_stage_text}",
        "\n".join(stage_1_lines),
        "\n".join(stage_2_lines),
        "\n".join(stage_3_lines),
        "\n".join(stage_4_lines),
    ]
    artifact = "\n\n".join(sections) + "\n"
    if include_mermaid:
        mermaid_block = _render_mermaid_dag(tickets, frontier_set)
        artifact += f"\n## Dependency DAG\n{mermaid_block}\n"
    return artifact


def render_task_graph(
    feature_dir: Path | str | FeatureState,
    state: FeatureState | None = None,
    *,
    include_mermaid: bool = False,
) -> str:
    """
    Pure, unidirectional, idempotent renderer for `.scratch/<feature-slug>/task-graph.md`.

    Reads exclusively from `FeatureState` (`state.json`) and on-disk ticket frontmatter
    (`issues/*.md`), never reading or reverse-parsing any pre-existing `task-graph.md`.
    Raises `ScaffoldEmptyError` if `issues/` contains zero ticket markdown files.
    """
    if isinstance(feature_dir, FeatureState):
        if not feature_dir.tickets:
            raise ScaffoldEmptyError(
                f"[ERR-SCAFFOLD-EMPTY] No ticket files found in .scratch/{feature_dir.feature}/issues/. "
                "Deconstruct spec before rendering dashboard."
            )
        merged = _merge_tickets(feature_dir.tickets, {})
        return _render_from_state(feature_dir, merged, include_mermaid=include_mermaid)

    base_dir = _resolve_feature_base(feature_dir)
    disk_tickets = _scan_issue_tickets(base_dir)
    effective_state = state if state is not None else load_state(base_dir)
    merged = _merge_tickets(effective_state.tickets, disk_tickets)
    return _render_from_state(effective_state, merged, include_mermaid=include_mermaid)


def write_task_graph(
    feature_dir: Path | str,
    state: FeatureState | None = None,
    *,
    include_mermaid: bool = False,
    output_path: Path | str | None = None,
) -> Path:
    """
    Atomically render and write `.scratch/<feature-slug>/task-graph.md` using a
    same-directory temporary file and `os.replace()`.

    Raises `ScaffoldEmptyError` when `issues/` has zero ticket files without
    touching disk, and raises `StatePersistenceError` (an `OSError` subclass) on
    unwritable directories or IO errors after cleaning up temporary files.
    """
    base_dir = _resolve_feature_base(feature_dir)
    target_path = Path(output_path) if output_path is not None else (base_dir / "task-graph.md")

    rendered = render_task_graph(base_dir, state=state, include_mermaid=include_mermaid)

    tmp_path: str | None = None
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target_path.parent,
            prefix=f".{target_path.stem}.",
            suffix=".tmp",
            delete=False,
            newline="",
        ) as handle:
            tmp_path = handle.name
            handle.write(rendered)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target_path)
        tmp_path = None
    except OSError as exc:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise StatePersistenceError(
            f"Failed to write task graph atomically to '{target_path}': {exc}"
        ) from exc

    return target_path
