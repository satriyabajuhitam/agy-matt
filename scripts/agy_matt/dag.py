"""
scripts/agy_matt/dag.py

Standalone, strictly typed DAG blocker parser, topological validator, and frontier engine.
Uses Python 3 standard library only with zero runtime dependencies on legacy scripts.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence, Set as AbstractSet
from dataclasses import dataclass, field
import heapq
from pathlib import Path
import re
import sys

__all__ = [
    "BLOCKED_BY_LINE_RE",
    "COMMIT_LINE_RE",
    "DagCycleError",
    "DagValidationResult",
    "H1_ID_RE",
    "H1_STRIPPED_TITLE_RE",
    "H1_TITLE_RE",
    "HEX_SHA_RE",
    "HTML_COMMENT_RE",
    "NON_TICKET_FILES",
    "SEAM_LINE_RE",
    "STATUS_EMOJIS",
    "STATUS_LINE_RE",
    "TICKET_STEM_RE",
    "TicketMarkdownMetadata",
    "compute_active_frontier",
    "extract_blockers_from_markdown",
    "parse_ticket_blockers",
    "parse_ticket_markdown",
    "strip_fenced_code_blocks",
    "strip_status_decorations",
    "topological_sort_tickets",
    "validate_dag",
]

NON_TICKET_FILES: frozenset[str] = frozenset(
    {"readme.md", "index.md", "task-graph.md", "spec.md"}
)
HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
TICKET_STEM_RE = re.compile(r"^([0-9]{1,3})(?:[-_.]|$)")
H1_ID_RE = re.compile(r"(?m)^#+\s+([0-9]{1,3})\s*:")
H1_TITLE_RE = re.compile(r"(?m)^#+\s+(.+)$")
H1_STRIPPED_TITLE_RE = re.compile(r"(?m)^#+\s+(?:[0-9]{1,3}\s*:\s*)?(.+)$")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->")
STATUS_LINE_RE = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*Status:\*\*|Status:)[ \t]*([^\n\r]+)$"
)
BLOCKED_BY_LINE_RE = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*Blocked\s+by:\*\*|Blocked\s+by:)[ \t]*(.*)$"
)
SEAM_LINE_RE = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*Seam:\*\*|Seam:)[ \t]*([^\n\r]+)$"
)
COMMIT_LINE_RE = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*(?:Verified Commit|Verified Commit SHA|Commit SHA|Commit):\*\*|(?:Verified Commit|Verified Commit SHA|Commit SHA|Commit):)[ \t]*([^\n\r]+)$"
)
STATUS_EMOJIS: tuple[str, ...] = ("✅", "🟡", "⏳", "⬜", "⚠️", "🔄", "⏭️")

_SENTINEL_WORDS: frozenset[str] = frozenset(
    {
        "none",
        "null",
        "n/a",
        "na",
        "unblocked",
        "frontier",
        "[]",
        "-",
    }
)
_WHOLE_SENTINEL_PHRASE_RE = re.compile(
    r"^(?:none|null|n/a|na|unblocked|frontier)(?:\s+(?:[\(\[:\-—].*|\S.*)|\s*[\(\[:].*)$",
    re.IGNORECASE,
)
_BLOCKED_BY_PREFIX_RE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*\*Blocked\s+by:\*\*|Blocked\s+by:)\s*",
    re.IGNORECASE,
)
_MARKDOWN_LINK_RE = re.compile(r"\[([^\[\]]+)\]\([^)]+\)")
_PARENS_RE = re.compile(r"\([^()]*\)")
_TITLED_CHUNK_RE = re.compile(
    r"^(?:[-*]\s+)?[`*'\"]*(?:ticket[-_\s]?)?#?([A-Za-z0-9_-]+)[`*'\"]*\s*:",
    re.IGNORECASE,
)
_NUMERIC_TOKEN_RE = re.compile(r"^(?:ticket[-_\s]?)?#?([0-9]{1,4})$", re.IGNORECASE)
_SLUG_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_TICKET_FILENAME_ID_RE = re.compile(r"^(?:ticket[-_]?)?#?([0-9]{1,4})\b", re.IGNORECASE)
_TICKET_HEADING_ID_RE = re.compile(r"^#\s+(?:ticket[-_]?)?#?([A-Za-z0-9_-]+)\s*:", re.MULTILINE | re.IGNORECASE)
_STATUS_LINE_RE = STATUS_LINE_RE
_BLOCKED_BY_LINE_RE = BLOCKED_BY_LINE_RE
_BULLET_CONT_RE = re.compile(r"^[ \t]*[-*][ \t]+\S")
_METADATA_KEY_RE = re.compile(r"^[ \t]*\*\*[A-Za-z][A-Za-z0-9 _-]*:\*\*")
_FENCE_LINE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})")


@dataclass(frozen=True, slots=True)
class TicketMarkdownMetadata:
    """Parsed markdown metadata fields for a ticket file."""

    tid: str
    path: Path
    title: str
    status: str
    blockers: tuple[str, ...]
    seam: str
    commit_sha: str | None


def strip_status_decorations(raw_status: str) -> str:
    """Strip HTML comments, markdown formatting, and status emojis from a status field."""
    cleaned = HTML_COMMENT_RE.sub("", raw_status).strip().strip("`*_ ")
    for prefix in STATUS_EMOJIS:
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip("`*_ ")
    return cleaned


def extract_blockers_from_markdown(non_fenced: str) -> list[str]:
    """Extract blocker ticket IDs from inline or bullet-list 'Blocked by:' metadata."""
    m_blockers = BLOCKED_BY_LINE_RE.search(non_fenced)
    if not m_blockers:
        return []
    inline_val = HTML_COMMENT_RE.sub("", m_blockers.group(1)).strip()
    if inline_val:
        return parse_ticket_blockers(inline_val)
    bullets: list[str] = []
    for tail in non_fenced[m_blockers.end() :].splitlines():
        stripped_tail = HTML_COMMENT_RE.sub("", tail).strip()
        if not stripped_tail and not bullets:
            continue
        if stripped_tail.startswith(("- ", "* ")):
            bullets.append(stripped_tail)
        else:
            break
    return parse_ticket_blockers("\n".join(bullets)) if bullets else []


def parse_ticket_markdown(
    ticket_path: Path,
    *,
    strip_title_prefix: bool = False,
    fallback_h1_id: bool = False,
) -> TicketMarkdownMetadata:
    """Parse canonical ticket markdown metadata from a non-fenced issue file."""
    raw_text = ticket_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    non_fenced = strip_fenced_code_blocks(raw_text)

    m_stem = TICKET_STEM_RE.match(ticket_path.stem)
    if m_stem:
        tid = f"{int(m_stem.group(1)):02d}"
    elif fallback_h1_id:
        m_h1 = H1_ID_RE.search(non_fenced)
        tid = f"{int(m_h1.group(1)):02d}" if m_h1 else ticket_path.stem
    else:
        tid = ticket_path.stem

    title_re = H1_STRIPPED_TITLE_RE if strip_title_prefix else H1_TITLE_RE
    m_title = title_re.search(non_fenced)
    title = m_title.group(1).strip() if m_title else ticket_path.stem

    m_status = STATUS_LINE_RE.search(non_fenced)
    status = strip_status_decorations(m_status.group(1)) if m_status else "ready-for-agent"
    if not status:
        status = "ready-for-agent"

    blockers = tuple(extract_blockers_from_markdown(non_fenced))

    m_seam = SEAM_LINE_RE.search(non_fenced)
    seam = HTML_COMMENT_RE.sub("", m_seam.group(1)).strip() if m_seam else ""

    commit_sha: str | None = None
    m_commit = COMMIT_LINE_RE.search(non_fenced)
    if m_commit:
        raw_commit = HTML_COMMENT_RE.sub("", m_commit.group(1)).strip("`*_ \t")
        if raw_commit and raw_commit != "-" and HEX_SHA_RE.fullmatch(raw_commit):
            commit_sha = raw_commit.lower()

    return TicketMarkdownMetadata(
        tid=tid,
        path=ticket_path,
        title=title,
        status=status,
        blockers=blockers,
        seam=seam,
        commit_sha=commit_sha,
    )


def strip_fenced_code_blocks(content: str) -> str:
    """Remove markdown fenced code blocks so anchored metadata regexes ignore example prose."""
    out_lines: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for line in content.replace("\r\n", "\n").splitlines():
        m = _FENCE_LINE_RE.match(line)
        if m:
            marker = m.group(1)
            if fence_char is None:
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and not line[m.end() :].strip():
                fence_char = None
                fence_len = 0
                continue
        if fence_char is None:
            out_lines.append(line)
    return "\n".join(out_lines)
_RESOLVED_STATUSES: frozenset[str] = frozenset(
    {"resolved", "closed", "completed", "done", "status:-resolved"}
)


class DagCycleError(ValueError):
    """[ERR-DAG-CYCLE] Raised when a circular dependency or self-reference is detected in the DAG."""

    cycle_tickets: list[str]
    message: str

    def __init__(self, message: str, cycle_tickets: Sequence[str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.cycle_tickets = list(cycle_tickets) if cycle_tickets else []


@dataclass
class DagValidationResult:
    """Structured outcome of ticket DAG validation, cycle detection, and orphan checking."""

    is_valid: bool
    cycle_tickets: list[str] = field(default_factory=list)
    self_referential_tickets: list[str] = field(default_factory=list)
    orphan_blockers: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    topological_order: list[str] = field(default_factory=list)
    diagnostic: str = ""

    @property
    def ok(self) -> bool:
        return self.is_valid

    @property
    def has_cycle(self) -> bool:
        return bool(self.cycle_tickets)

    @property
    def has_orphans(self) -> bool:
        return bool(self.orphan_blockers)

    @property
    def has_self_ref(self) -> bool:
        return bool(self.self_referential_tickets)

    def __bool__(self) -> bool:
        return self.is_valid


def _canon_id(raw_id: str) -> str:
    """Return canonical lowercase/zero-padded comparison key for a ticket identifier."""
    s = raw_id.strip().lstrip("#")
    m = _NUMERIC_TOKEN_RE.match(s)
    if m:
        return f"{int(m.group(1)):02d}"
    return s.lower()


def _normalize_id_token(token: str) -> str | None:
    """Normalize a single extracted token into padded numeric ID or preserved slug, or None if invalid/sentinel."""
    cleaned = token.strip().strip("`'\"* \t")
    if not cleaned:
        return None
    stripped_hash = cleaned.lstrip("#")
    lowered = stripped_hash.lower()
    if lowered in _SENTINEL_WORDS or stripped_hash.strip("[] \t") == "":
        return None

    m_num = _NUMERIC_TOKEN_RE.match(stripped_hash)
    if m_num:
        return f"{int(m_num.group(1)):02d}"

    if _SLUG_TOKEN_RE.match(stripped_hash):
        return stripped_hash
    return None


def _is_whole_string_sentinel(text: str) -> bool:
    stripped = text.strip().strip("`* \t")
    if not stripped:
        return True
    lowered = stripped.lower()
    if lowered in _SENTINEL_WORDS:
        return True
    if "," not in lowered and ";" not in lowered and "\n" not in lowered:
        if _WHOLE_SENTINEL_PHRASE_RE.match(lowered):
            return True
    return False


def _strip_parenthesized_annotations(text: str) -> str:
    """Strip balanced parenthesized notes (e.g., '(ADR 0054)') so commas inside prose do not split."""
    prev = text
    while True:
        updated = _PARENS_RE.sub(" ", prev)
        if updated == prev:
            return updated
        prev = updated


def _parse_blocker_string(raw_str: str) -> list[str]:
    text = _BLOCKED_BY_PREFIX_RE.sub("", raw_str.strip())
    if _is_whole_string_sentinel(text):
        return []

    text = _MARKDOWN_LINK_RE.sub(r"\1", text)
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip()
        if _is_whole_string_sentinel(text):
            return []

    result: list[str] = []
    seen_canon: set[str] = set()

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = line.lstrip("-* \t")
        if _is_whole_string_sentinel(line):
            continue

        clean_line = _strip_parenthesized_annotations(line)
        in_title = False
        for raw_chunk in re.split(r"[,;]+", clean_line):
            chunk = raw_chunk.strip().lstrip("-* \t").strip("`'\"* \t")
            if not chunk:
                continue

            m_titled = _TITLED_CHUNK_RE.match(chunk)
            if m_titled:
                raw_prefix_id = m_titled.group(1)
                if raw_prefix_id.lower() in _SENTINEL_WORDS:
                    in_title = False
                    continue
                norm_id = _normalize_id_token(raw_prefix_id)
                if norm_id is not None:
                    c_key = _canon_id(norm_id)
                    if c_key not in seen_canon:
                        seen_canon.add(c_key)
                        result.append(norm_id)
                in_title = True
                continue

            if in_title:
                continue

            norm_id = _normalize_id_token(chunk)
            if norm_id is not None:
                c_key = _canon_id(norm_id)
                if c_key not in seen_canon:
                    seen_canon.add(c_key)
                    result.append(norm_id)

    return result


def parse_ticket_blockers(blocked_by_raw: object) -> list[str]:
    """
    Parse blocker ticket IDs from raw 'Blocked by' strings, lists, or numbers.

    Performs comma-safe structured ID extraction tolerant of legacy `NN: Title, with comma`
    entries and multi-line bullet lists, normalizes empty sentinels (`none`, `null`, `n/a`,
    `na`, `unblocked`, `frontier`, `[]`, `-`) to `[]`, deduplicates equivalent notations
    (`01, #1, ticket-01`) preserving first-seen order, and preserves single-token slugs.
    """
    if blocked_by_raw is None or isinstance(blocked_by_raw, bool):
        return []

    if isinstance(blocked_by_raw, (int, float)):
        return [f"{int(blocked_by_raw):02d}"]

    if isinstance(blocked_by_raw, str):
        return _parse_blocker_string(blocked_by_raw)

    if isinstance(blocked_by_raw, (Sequence, AbstractSet)):
        result: list[str] = []
        seen_canon: set[str] = set()
        for item in blocked_by_raw:
            for tid in parse_ticket_blockers(item):
                c_key = _canon_id(tid)
                if c_key not in seen_canon:
                    seen_canon.add(c_key)
                    result.append(tid)
        return result

    return []


def _node_sort_key(node_id: str) -> tuple[int, int, str]:
    clean = node_id.strip().lstrip("#")
    m = _NUMERIC_TOKEN_RE.match(clean)
    if m:
        return (0, int(m.group(1)), node_id)
    return (1, 0, node_id.lower())


def _is_ticket_resolved(status: str) -> bool:
    normalized = status.strip().lower().strip("`* \t").replace(" ", "-")
    return normalized in _RESOLVED_STATUSES


def _read_ticket_file(path: Path) -> dict[str, object] | None:
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return None

    unfenced = strip_fenced_code_blocks(content)

    m_file_id = _TICKET_FILENAME_ID_RE.match(path.stem)
    if m_file_id:
        ticket_id = f"{int(m_file_id.group(1)):02d}"
    else:
        m_head = _TICKET_HEADING_ID_RE.search(unfenced)
        if m_head:
            norm = _normalize_id_token(m_head.group(1))
            ticket_id = norm if norm is not None else path.stem
        else:
            ticket_id = path.stem

    status = ""
    m_status = _STATUS_LINE_RE.search(unfenced)
    if m_status:
        status = m_status.group(1).strip()

    blockers: list[str] = []
    m_block = _BLOCKED_BY_LINE_RE.search(unfenced)
    if m_block:
        parts: list[str] = []
        inline_val = m_block.group(1).strip()
        if inline_val:
            parts.append(inline_val)
        tail_lines = unfenced[m_block.end() :].splitlines()
        for extra in tail_lines:
            if not extra.strip():
                if parts:
                    break
                continue
            if _METADATA_KEY_RE.match(extra) or extra.lstrip().startswith("#"):
                break
            if _BULLET_CONT_RE.match(extra):
                parts.append(extra)
            else:
                break
        blockers = parse_ticket_blockers("\n".join(parts))

    return {
        "id": ticket_id,
        "status": status,
        "blockers": blockers,
        "path": str(path),
    }


def _extract_ticket_id_from_mapping(ticket: Mapping[str, object]) -> str:
    for key in ("id", "number", "ticket"):
        val = ticket.get(key)
        if val is not None:
            if isinstance(val, int) and not isinstance(val, bool):
                return f"{val:02d}"
            norm = _normalize_id_token(str(val))
            if norm is not None:
                return norm
            raw_s = str(val).strip()
            if raw_s:
                return raw_s

    path_val = ticket.get("path")
    if isinstance(path_val, (str, Path)):
        stem = Path(path_val).stem
        m = _TICKET_FILENAME_ID_RE.match(stem)
        return f"{int(m.group(1)):02d}" if m else stem

    title_val = str(ticket.get("title", "")).strip()
    m_title = _TICKET_FILENAME_ID_RE.match(title_val)
    return f"{int(m_title.group(1)):02d}" if m_title else title_val


def _extract_raw_blockers_from_mapping(ticket: Mapping[str, object]) -> object:
    for key in ("blockers", "blocked_by", "Blocked by", "blockedBy"):
        if key in ticket and ticket[key] is not None:
            return ticket[key]
    return []


def _normalize_ticket_inputs(
    tickets_or_path: Path | str | Sequence[Mapping[str, object] | Path | str] | Mapping[str, object],
) -> list[dict[str, object]]:
    normalized: list[dict[str, object]] = []

    if isinstance(tickets_or_path, (Path, str)):
        target = Path(tickets_or_path)
        if target.is_dir():
            issues_dir = target / "issues" if (target / "issues").is_dir() else target
            for md_file in sorted(issues_dir.glob("*.md")):
                if md_file.is_file():
                    parsed = _read_ticket_file(md_file)
                    if parsed is not None:
                        normalized.append(parsed)
        elif target.is_file():
            if target.name.lower() in {"task-graph.md", "task-graph.markdown"}:
                issues_dir = target.parent / "issues" if (target.parent / "issues").is_dir() else target.parent
                for md_file in sorted(issues_dir.glob("*.md")):
                    if md_file.is_file() and md_file.resolve() != target.resolve():
                        parsed = _read_ticket_file(md_file)
                        if parsed is not None:
                            normalized.append(parsed)
            else:
                parsed = _read_ticket_file(target)
                if parsed is not None:
                    normalized.append(parsed)
        return normalized

    if isinstance(tickets_or_path, Mapping):
        ticket_keys = {"id", "number", "ticket", "blockers", "blocked_by", "Blocked by", "blockedBy", "status", "Status"}
        if any(k in tickets_or_path for k in ticket_keys):
            return [dict(tickets_or_path)]
        for tid_key, val in tickets_or_path.items():
            if isinstance(val, Mapping):
                entry = dict(val)
                if "id" not in entry:
                    entry["id"] = tid_key
                normalized.append(entry)
        return normalized

    for item in tickets_or_path:
        if isinstance(item, Mapping):
            normalized.append(dict(item))
        elif isinstance(item, (Path, str)):
            p = Path(item)
            if p.is_dir():
                normalized.extend(_normalize_ticket_inputs(p))
            elif p.is_file():
                parsed = _read_ticket_file(p)
                if parsed is not None:
                    normalized.append(parsed)

    return normalized


def _find_exact_cycle_nodes(
    unresolved_ids: set[str],
    dependents_map: dict[str, list[str]],
    self_ref_set: set[str],
) -> set[str]:
    """Extract exact nodes belonging to cycles (SCC size > 1 or self-reference) via Tarjan's SCC."""
    idx = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: dict[str, bool] = {u: False for u in unresolved_ids}
    stack: list[str] = []
    sccs: list[list[str]] = []

    def strongconnect(u: str) -> None:
        nonlocal idx
        indices[u] = idx
        lowlink[u] = idx
        idx += 1
        stack.append(u)
        on_stack[u] = True

        for v in dependents_map.get(u, []):
            if v not in unresolved_ids:
                continue
            if v not in indices:
                strongconnect(v)
                lowlink[u] = min(lowlink[u], lowlink[v])
            elif on_stack[v]:
                lowlink[u] = min(lowlink[u], indices[v])

        if lowlink[u] == indices[u]:
            component: list[str] = []
            while True:
                w = stack.pop()
                on_stack[w] = False
                component.append(w)
                if w == u:
                    break
            sccs.append(component)

    for node in sorted(unresolved_ids, key=_node_sort_key):
        if node not in indices:
            strongconnect(node)

    cycle_nodes: set[str] = set()
    for scc in sccs:
        if len(scc) > 1:
            cycle_nodes.update(scc)
        elif len(scc) == 1 and scc[0] in self_ref_set:
            cycle_nodes.add(scc[0])

    return cycle_nodes


def validate_dag(
    tickets: Path | str | Sequence[Mapping[str, object] | Path | str] | Mapping[str, object],
    *,
    raise_on_cycle: bool = False,
    emit_warnings: bool = False,
) -> DagValidationResult:
    """
    Validate ticket dependency DAG using Kahn's topological sort and Tarjan SCC cycle isolation.

    Detects multi-ticket cycles and case-insensitive numeric/slug self-references (`[ERR-DAG-CYCLE]`),
    and emits non-fatal `[ERR-DAG-ORPHAN]` warnings for missing blocker references while keeping
    `is_valid = True` for acyclic graphs.
    """
    scanned = _normalize_ticket_inputs(tickets)
    if not scanned:
        return DagValidationResult(is_valid=True)

    blockers_map: dict[str, list[str]] = {}
    canon_to_tid: dict[str, str] = {}
    ordered_tids: list[str] = []

    for item in scanned:
        tid = _extract_ticket_id_from_mapping(item)
        if not tid:
            continue
        c_tid = _canon_id(tid)
        if c_tid not in canon_to_tid:
            canon_to_tid[c_tid] = tid
            ordered_tids.append(tid)
        else:
            tid = canon_to_tid[c_tid]
        raw_b = _extract_raw_blockers_from_mapping(item)
        blockers_map[tid] = parse_ticket_blockers(raw_b)

    all_tids = sorted(ordered_tids, key=_node_sort_key)

    self_ref_tickets: list[str] = []
    self_ref_set: set[str] = set()
    orphan_blockers: list[tuple[str, str]] = []
    errors: list[str] = []
    warnings: list[str] = []

    in_degree: dict[str, int] = {tid: 0 for tid in all_tids}
    dependents: dict[str, list[str]] = {tid: [] for tid in all_tids}

    for tid in all_tids:
        c_tid = _canon_id(tid)
        seen_edges: set[str] = set()
        for blocker in blockers_map.get(tid, []):
            c_b = _canon_id(blocker)
            if c_b == c_tid:
                if tid not in self_ref_set:
                    self_ref_set.add(tid)
                    self_ref_tickets.append(tid)
                    errors.append(
                        f"[ERR-DAG-CYCLE] Deadlock detected: Self-referential blocker loop "
                        f"detected for ticket {tid}. A ticket cannot block itself."
                    )
                continue

            if c_b not in canon_to_tid:
                orphan_blockers.append((tid, blocker))
                warnings.append(
                    f"[ERR-DAG-ORPHAN] Warning: Ticket {tid} references non-existent "
                    f"blocker ticket '{blocker}'. Blocker reference ignored."
                )
                continue

            src_tid = canon_to_tid[c_b]
            if src_tid not in seen_edges:
                seen_edges.add(src_tid)
                dependents[src_tid].append(tid)
                in_degree[tid] += 1

    for tid in self_ref_tickets:
        in_degree[tid] += 1

    if emit_warnings and warnings:
        for warn in warnings:
            sys.stderr.write(warn + "\n")

    heap: list[tuple[tuple[int, int, str], str]] = [
        (_node_sort_key(tid), tid) for tid in all_tids if in_degree[tid] == 0
    ]
    heapq.heapify(heap)

    topological_order: list[str] = []
    while heap:
        _, curr = heapq.heappop(heap)
        topological_order.append(curr)
        for dep in dependents[curr]:
            in_degree[dep] -= 1
            if in_degree[dep] == 0:
                heapq.heappush(heap, (_node_sort_key(dep), dep))

    cycle_tickets: list[str] = []
    if len(topological_order) < len(all_tids):
        unresolved = set(all_tids) - set(topological_order)
        exact_cycle_nodes = _find_exact_cycle_nodes(unresolved, dependents, self_ref_set)
        if not exact_cycle_nodes:
            exact_cycle_nodes = unresolved
        cycle_tickets = sorted(exact_cycle_nodes, key=_node_sort_key)

        non_self_cycle = [t for t in cycle_tickets if t not in self_ref_set]
        if non_self_cycle:
            cycle_str = ", ".join(cycle_tickets)
            errors.append(
                f"[ERR-DAG-CYCLE] Deadlock detected: Circular dependency detected "
                f"involving ticket(s): {cycle_str}. Please resolve blockers."
            )

    if cycle_tickets and raise_on_cycle:
        cycle_str = ", ".join(cycle_tickets)
        msg = (
            f"[ERR-DAG-CYCLE] Deadlock detected: Circular dependency detected "
            f"involving ticket(s): {cycle_str}. Please resolve blockers."
        )
        raise DagCycleError(msg, cycle_tickets=cycle_tickets)

    is_valid = len(errors) == 0
    diagnostic = "\n".join(errors + warnings)
    return DagValidationResult(
        is_valid=is_valid,
        cycle_tickets=cycle_tickets,
        self_referential_tickets=self_ref_tickets,
        orphan_blockers=orphan_blockers,
        warnings=warnings,
        errors=errors,
        topological_order=topological_order,
        diagnostic=diagnostic,
    )


def topological_sort_tickets(
    tickets: Path | str | Sequence[Mapping[str, object] | Path | str] | Mapping[str, object],
    *,
    raise_on_cycle: bool = True,
    emit_warnings: bool = False,
) -> list[str]:
    """
    Compute deterministic topological order of tickets using Kahn's algorithm.

    Raises `DagCycleError` tagged `[ERR-DAG-CYCLE]` listing exact cyclic IDs when
    `raise_on_cycle=True` and a cycle or self-reference is present.
    """
    result = validate_dag(
        tickets,
        raise_on_cycle=raise_on_cycle,
        emit_warnings=emit_warnings,
    )
    return result.topological_order


def compute_active_frontier(
    tickets: Path | str | Sequence[Mapping[str, object] | Path | str] | Mapping[str, object],
    *,
    exclude_in_progress: bool = False,
) -> list[str]:
    """
    Compute unblocked active frontier ticket IDs in deterministic topological order.

    Validates the DAG first (raising `DagCycleError` on cycles or self-references) and
    treats non-existent orphan blockers as ignored non-fatal references.
    """
    scanned = _normalize_ticket_inputs(tickets)
    if not scanned:
        return []

    topo_order = topological_sort_tickets(scanned, raise_on_cycle=True)

    status_by_tid: dict[str, str] = {}
    blockers_by_tid: dict[str, list[str]] = {}
    canon_to_tid: dict[str, str] = {}

    for item in scanned:
        tid = _extract_ticket_id_from_mapping(item)
        if not tid:
            continue
        c_tid = _canon_id(tid)
        if c_tid not in canon_to_tid:
            canon_to_tid[c_tid] = tid
        else:
            tid = canon_to_tid[c_tid]
        status_val = item.get("status") if "status" in item else item.get("Status", "")
        status_by_tid[tid] = str(status_val or "")
        blockers_by_tid[tid] = parse_ticket_blockers(_extract_raw_blockers_from_mapping(item))

    resolved_canon: set[str] = {
        _canon_id(tid) for tid, status in status_by_tid.items() if _is_ticket_resolved(status)
    }

    frontier: list[str] = []
    for tid in topo_order:
        status = status_by_tid.get(tid, "")
        if _is_ticket_resolved(status):
            continue
        if exclude_in_progress and status.strip().lower().strip("`* \t").startswith("in-progress"):
            continue
        existing_blockers = [
            b
            for b in blockers_by_tid.get(tid, [])
            if _canon_id(b) in canon_to_tid and _canon_id(b) != _canon_id(tid)
        ]
        if all(_canon_id(b) in resolved_canon for b in existing_blockers):
            frontier.append(tid)

    return frontier
