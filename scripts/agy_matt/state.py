"""
scripts/agy_matt/state.py

Schema-validated Feature State Store (state.json v2) with atomic persistence,
strict boundary validation, safe one-time lazy migration from legacy session.json,
and deterministic commit SHA normalization/projection.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

SCHEMA_VERSION: int = 2
PHASE_KEYS: tuple[str, ...] = ("1", "2", "3", "4", "5", "6", "7", "8")

_HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_TICKET_ID_RE = re.compile(r"^[0-9]{2}$")
_REQUIRED_TOP_LEVEL_FIELDS: tuple[str, ...] = (
    "schemaVersion",
    "feature",
    "title",
    "mission",
    "branch",
    "createdAt",
    "updatedAt",
    "activePhase",
    "phases",
    "tickets",
    "reviewedCommits",
)
_SENTINEL_BLOCKERS: frozenset[str] = frozenset(
    {"", "none", "null", "n/a", "na", "unblocked", "frontier", "[]", "-"}
)
_PHASE_NAME_TO_KEY: dict[str, str] = {
    "1": "1",
    "2": "2",
    "3": "3",
    "4": "4",
    "5": "5",
    "6": "6",
    "7": "7",
    "8": "8",
    "grilling": "1",
    "inception": "1",
    "spec": "2",
    "to-spec": "2",
    "tickets": "3",
    "to-tickets": "3",
    "implementation": "4",
    "implement": "4",
    "code-review": "5",
    "code_review": "5",
    "review": "5",
    "security-audit": "6",
    "security_audit": "6",
    "security": "6",
    "audit": "6",
    "pr": "7",
    "pull-request": "7",
    "pull_request": "7",
    "retro": "8",
    "retrospective": "8",
}


class StateError(Exception):
    """Base exception for Feature State Store failures."""


class StateValidationError(StateError, ValueError):
    """Raised when state.json or legacy session.json fails schema validation."""


class StatePersistenceError(StateError, OSError):
    """Raised when atomic state persistence fails due to filesystem or IO errors."""


class StateConflictError(StateError, RuntimeError):
    """Raised on concurrent ticket claim/resolve state conflicts."""


@dataclass(slots=True)
class PhaseState:
    """Persisted lifecycle state for a single orchestration phase ('1'..'8')."""

    status: str
    deliverable: str
    verdict: str | None = None
    fixLoopCount: int = 0
    updatedAt: str | None = None


@dataclass(slots=True)
class TicketState:
    """Persisted orchestration state for a single ticket keyed by canonical ID."""

    file: str
    title: str
    blockers: list[str] = field(default_factory=list)
    seam: str = ""
    status: str = "ready-for-agent"
    commitSha: str | None = None
    claimedBy: str | None = None
    claimedAt: str | None = None
    resolvedAt: str | None = None
    stage: str | None = None


@dataclass(slots=True)
class FeatureState:
    """Root schema v2 model persisted to .scratch/<feature-slug>/state.json."""

    schemaVersion: int
    feature: str
    title: str
    mission: str
    branch: str
    createdAt: str
    updatedAt: str
    activePhase: str
    phases: dict[str, PhaseState]
    tickets: dict[str, TicketState]
    reviewedCommits: list[str] = field(default_factory=list)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _resolve_state_target(feature_dir: Path | str) -> tuple[Path, Path]:
    p = Path(feature_dir)
    if p.name == "state.json":
        return p.parent, p
    return p, p / "state.json"


def _require_mapping(val: object, source: Path, field_name: str) -> dict[str, object]:
    if not isinstance(val, dict):
        raise StateValidationError(
            f"{source}: field '{field_name}' must be a JSON object, got {type(val).__name__}"
        )
    out: dict[str, object] = {}
    for k, v in val.items():
        if not isinstance(k, str):
            raise StateValidationError(
                f"{source}: field '{field_name}' must have string keys, got {type(k).__name__}"
            )
        out[k] = v
    return out


def _require_str(
    val: object,
    source: Path,
    field_name: str,
    *,
    allow_empty: bool = False,
) -> str:
    if not isinstance(val, str):
        raise StateValidationError(
            f"{source}: field '{field_name}' must be a string, got {type(val).__name__}"
        )
    if not allow_empty and not val.strip():
        raise StateValidationError(
            f"{source}: field '{field_name}' must be a non-empty string"
        )
    return val


def _optional_str(val: object, source: Path, field_name: str) -> str | None:
    if val is None:
        return None
    if not isinstance(val, str):
        raise StateValidationError(
            f"{source}: field '{field_name}' must be a string or null, got {type(val).__name__}"
        )
    return val


def _require_non_neg_int(val: object, source: Path, field_name: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise StateValidationError(
            f"{source}: field '{field_name}' must be an integer, got {type(val).__name__}"
        )
    if val < 0:
        raise StateValidationError(
            f"{source}: field '{field_name}' must be non-negative, got {val}"
        )
    return val


def _require_str_list(val: object, source: Path, field_name: str) -> list[str]:
    if not isinstance(val, list):
        raise StateValidationError(
            f"{source}: field '{field_name}' must be a list of strings, got {type(val).__name__}"
        )
    items: list[str] = []
    for idx, item in enumerate(val):
        if not isinstance(item, str):
            raise StateValidationError(
                f"{source}: field '{field_name}[{idx}]' must be a string, got {type(item).__name__}"
            )
        items.append(item)
    return items


def _validate_commit_sha(val: object, source: Path, field_name: str) -> str | None:
    if val is None:
        return None
    if not isinstance(val, str):
        raise StateValidationError(
            f"{source}: field '{field_name}' must be a hexadecimal SHA string or null, got {type(val).__name__}"
        )
    if val == "":
        return None
    if not _HEX_SHA_RE.fullmatch(val):
        raise StateValidationError(
            f"{source}: field '{field_name}' must be a 7-40 character hexadecimal commit SHA, got {val!r}"
        )
    return val


def _validate_reviewed_commits(val: object, source: Path, field_name: str) -> list[str]:
    entries = _require_str_list(val, source, field_name)
    for idx, sha in enumerate(entries):
        if not _HEX_SHA_RE.fullmatch(sha):
            raise StateValidationError(
                f"{source}: field '{field_name}[{idx}]' must be a 7-40 character hexadecimal commit SHA, got {sha!r}"
            )
    return entries


def _validate_iso_timestamp(val: object, source: Path, field_name: str) -> str:
    text = _require_str(val, source, field_name)
    try:
        datetime.fromisoformat(text)
    except ValueError as exc:
        raise StateValidationError(
            f"{source}: field '{field_name}' must be a valid ISO-8601 timestamp, got {text!r}: {exc}"
        ) from exc
    return text


def _is_git_repo(cwd: Path) -> bool:
    if not cwd.is_dir():
        return False
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        return res.returncode == 0 and res.stdout.strip().lower() == "true"
    except (OSError, subprocess.SubprocessError):
        return False


def normalize_commit_sha(ref: str, repo_dir: Path | str | None = None) -> str:
    """
    Resolve a commit reference to a canonical lowercase 40-char SHA inside a Git repo,
    or validate and lowercase 7-40 char hexadecimal SHAs outside Git repositories.
    """
    if not isinstance(ref, str) or not ref.strip():
        raise StateValidationError("Commit reference must be a non-empty string")
    clean_ref = ref.strip()
    if clean_ref.startswith("-") or any(ch.isspace() for ch in clean_ref):
        raise StateValidationError(f"Invalid commit reference {ref!r}")

    target_dir = Path(repo_dir) if repo_dir is not None else Path.cwd()
    if _is_git_repo(target_dir):
        try:
            res = subprocess.run(
                ["git", "rev-parse", "--verify", f"{clean_ref}^{{commit}}"],
                cwd=str(target_dir),
                capture_output=True,
                text=True,
                timeout=5.0,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise StateValidationError(
                f"Failed to verify Git commit reference {clean_ref!r}: {exc}"
            ) from exc

        resolved = res.stdout.strip().lower()
        if res.returncode != 0 or not _FULL_SHA_RE.fullmatch(resolved):
            raise StateValidationError(
                f"Invalid or non-commit Git reference {clean_ref!r}"
            )
        return resolved

    if not _HEX_SHA_RE.fullmatch(clean_ref):
        raise StateValidationError(
            f"Invalid commit SHA {clean_ref!r}: expected 7-40 hexadecimal characters"
        )
    return clean_ref.lower()


def short_commit_sha(sha: str | None) -> str:
    """Project a commit SHA uniformly to a 7-char lowercase prefix, or '-' when empty."""
    if sha is None:
        return "-"
    if not isinstance(sha, str):
        raise StateValidationError(
            f"Invalid commit SHA {sha!r}: expected string or null"
        )
    cleaned = sha.strip()
    if not cleaned or cleaned == "-":
        return "-"
    if not _HEX_SHA_RE.fullmatch(cleaned):
        raise StateValidationError(
            f"Invalid commit SHA {sha!r}: expected 7-40 hexadecimal characters"
        )
    return cleaned[:7].lower()


def _parse_phase_state(raw_phase: object, source: Path, key: str) -> PhaseState:
    obj = _require_mapping(raw_phase, source, f"phases.{key}")
    status = _require_str(obj.get("status"), source, f"phases.{key}.status")
    deliverable = _require_str(
        obj.get("deliverable"), source, f"phases.{key}.deliverable", allow_empty=True
    )
    verdict = _optional_str(obj.get("verdict"), source, f"phases.{key}.verdict")
    fix_loop_raw = obj.get("fixLoopCount", 0)
    fix_loop = _require_non_neg_int(fix_loop_raw, source, f"phases.{key}.fixLoopCount")
    updated_at = _optional_str(obj.get("updatedAt"), source, f"phases.{key}.updatedAt")
    return PhaseState(
        status=status,
        deliverable=deliverable,
        verdict=verdict,
        fixLoopCount=fix_loop,
        updatedAt=updated_at,
    )


def _validate_ticket_key_and_file(tid: str, file_name: str, source: Path) -> None:
    if not _TICKET_ID_RE.fullmatch(tid):
        raise StateValidationError(
            f"{source}: field 'tickets' has invalid ticket ID {tid!r} (expected canonical 2-digit ID)"
        )
    stem_match = re.match(r"^([0-9]{1,3})(?:[-_.]|$)", Path(file_name).stem)
    if stem_match:
        file_tid = f"{int(stem_match.group(1)):02d}"
        if file_tid != tid:
            raise StateValidationError(
                f"{source}: field 'tickets.{tid}.file' ({file_name!r}) mismatches ticket ID {tid!r}"
            )


def _parse_ticket_state(raw_ticket: object, source: Path, tid: str) -> TicketState:
    obj = _require_mapping(raw_ticket, source, f"tickets.{tid}")
    file_name = _require_str(obj.get("file"), source, f"tickets.{tid}.file")
    _validate_ticket_key_and_file(tid, file_name, source)
    title = _require_str(obj.get("title"), source, f"tickets.{tid}.title", allow_empty=True)
    blockers = _require_str_list(obj.get("blockers"), source, f"tickets.{tid}.blockers")
    seam = _require_str(obj.get("seam", ""), source, f"tickets.{tid}.seam", allow_empty=True)
    status = _require_str(obj.get("status"), source, f"tickets.{tid}.status")
    commit_sha = _validate_commit_sha(obj.get("commitSha"), source, f"tickets.{tid}.commitSha")
    claimed_by = _optional_str(obj.get("claimedBy"), source, f"tickets.{tid}.claimedBy")
    claimed_at = _optional_str(obj.get("claimedAt"), source, f"tickets.{tid}.claimedAt")
    resolved_at = _optional_str(obj.get("resolvedAt"), source, f"tickets.{tid}.resolvedAt")
    stage = _optional_str(obj.get("stage"), source, f"tickets.{tid}.stage")
    return TicketState(
        file=file_name,
        title=title,
        blockers=blockers,
        seam=seam,
        status=status,
        commitSha=commit_sha,
        claimedBy=claimed_by,
        claimedAt=claimed_at,
        resolvedAt=resolved_at,
        stage=stage,
    )


def _validate_and_build_state(raw: object, source: Path) -> FeatureState:
    root = _require_mapping(raw, source, "root")

    for req_field in _REQUIRED_TOP_LEVEL_FIELDS:
        if req_field not in root:
            raise StateValidationError(
                f"{source}: missing required top-level field '{req_field}'"
            )

    raw_ver = root.get("schemaVersion")
    if isinstance(raw_ver, bool) or not isinstance(raw_ver, int) or raw_ver != SCHEMA_VERSION:
        raise StateValidationError(
            f"{source}: field 'schemaVersion' must be integer {SCHEMA_VERSION}, got {raw_ver!r}"
        )

    feature = _require_str(root.get("feature"), source, "feature")
    title = _require_str(root.get("title"), source, "title", allow_empty=True)
    mission = _require_str(root.get("mission"), source, "mission", allow_empty=True)
    branch = _require_str(root.get("branch"), source, "branch", allow_empty=True)
    created_at = _validate_iso_timestamp(root.get("createdAt"), source, "createdAt")
    updated_at = _validate_iso_timestamp(root.get("updatedAt"), source, "updatedAt")
    active_phase = _require_str(root.get("activePhase"), source, "activePhase")

    raw_phases = _require_mapping(root.get("phases"), source, "phases")
    extra_keys = [k for k in raw_phases if k not in PHASE_KEYS]
    if extra_keys:
        raise StateValidationError(
            f"{source}: field 'phases' contains invalid phase key(s) outside '1'..'8': {', '.join(sorted(extra_keys))}"
        )
    missing_keys = [k for k in PHASE_KEYS if k not in raw_phases]
    if missing_keys:
        raise StateValidationError(
            f"{source}: field 'phases' is missing required phase key(s): {', '.join(missing_keys)}"
        )

    phases: dict[str, PhaseState] = {}
    for k in PHASE_KEYS:
        phases[k] = _parse_phase_state(raw_phases[k], source, k)

    raw_tickets = _require_mapping(root.get("tickets"), source, "tickets")
    tickets: dict[str, TicketState] = {}
    for tid, t_val in raw_tickets.items():
        tickets[tid] = _parse_ticket_state(t_val, source, tid)

    reviewed_commits = _validate_reviewed_commits(
        root.get("reviewedCommits"), source, "reviewedCommits"
    )

    return FeatureState(
        schemaVersion=SCHEMA_VERSION,
        feature=feature,
        title=title,
        mission=mission,
        branch=branch,
        createdAt=created_at,
        updatedAt=updated_at,
        activePhase=active_phase,
        phases=phases,
        tickets=tickets,
        reviewedCommits=reviewed_commits,
    )


def _validate_state_model(state: FeatureState, target_path: Path) -> None:
    if isinstance(state.schemaVersion, bool) or state.schemaVersion != SCHEMA_VERSION:
        raise StateValidationError(
            f"{target_path}: field 'schemaVersion' must be integer {SCHEMA_VERSION}, got {state.schemaVersion!r}"
        )
    _require_str(state.feature, target_path, "feature")
    _require_str(state.title, target_path, "title", allow_empty=True)
    _require_str(state.mission, target_path, "mission", allow_empty=True)
    _require_str(state.branch, target_path, "branch", allow_empty=True)
    _validate_iso_timestamp(state.createdAt, target_path, "createdAt")
    _validate_iso_timestamp(state.updatedAt, target_path, "updatedAt")
    _require_str(state.activePhase, target_path, "activePhase")

    extra_keys = [k for k in state.phases if k not in PHASE_KEYS]
    if extra_keys:
        raise StateValidationError(
            f"{target_path}: field 'phases' contains invalid phase key(s): {', '.join(sorted(extra_keys))}"
        )
    missing_keys = [k for k in PHASE_KEYS if k not in state.phases]
    if missing_keys:
        raise StateValidationError(
            f"{target_path}: field 'phases' is missing required phase key(s): {', '.join(missing_keys)}"
        )
    for k in PHASE_KEYS:
        p = state.phases[k]
        _require_str(p.status, target_path, f"phases.{k}.status")
        _require_str(p.deliverable, target_path, f"phases.{k}.deliverable", allow_empty=True)
        _optional_str(p.verdict, target_path, f"phases.{k}.verdict")
        _require_non_neg_int(p.fixLoopCount, target_path, f"phases.{k}.fixLoopCount")
        _optional_str(p.updatedAt, target_path, f"phases.{k}.updatedAt")

    for tid, t in state.tickets.items():
        _require_str(t.file, target_path, f"tickets.{tid}.file")
        _validate_ticket_key_and_file(tid, t.file, target_path)
        _require_str(t.title, target_path, f"tickets.{tid}.title", allow_empty=True)
        _require_str_list(t.blockers, target_path, f"tickets.{tid}.blockers")
        _require_str(t.seam, target_path, f"tickets.{tid}.seam", allow_empty=True)
        _require_str(t.status, target_path, f"tickets.{tid}.status")
        _validate_commit_sha(t.commitSha, target_path, f"tickets.{tid}.commitSha")
        _optional_str(t.claimedBy, target_path, f"tickets.{tid}.claimedBy")
        _optional_str(t.claimedAt, target_path, f"tickets.{tid}.claimedAt")
        _optional_str(t.resolvedAt, target_path, f"tickets.{tid}.resolvedAt")
        _optional_str(t.stage, target_path, f"tickets.{tid}.stage")

    _validate_reviewed_commits(state.reviewedCommits, target_path, "reviewedCommits")


def _serialize_feature_state(state: FeatureState) -> dict[str, object]:
    ordered_phases: dict[str, dict[str, object]] = {
        k: asdict(state.phases[k]) for k in PHASE_KEYS
    }
    ordered_tickets: dict[str, dict[str, object]] = {
        tid: asdict(state.tickets[tid]) for tid in sorted(state.tickets.keys())
    }
    return {
        "schemaVersion": state.schemaVersion,
        "feature": state.feature,
        "title": state.title,
        "mission": state.mission,
        "branch": state.branch,
        "createdAt": state.createdAt,
        "updatedAt": state.updatedAt,
        "activePhase": state.activePhase,
        "phases": ordered_phases,
        "tickets": ordered_tickets,
        "reviewedCommits": list(state.reviewedCommits),
    }


def save_state(feature_dir: Path | str, state: FeatureState) -> Path:
    """
    Validate and atomically persist FeatureState to <feature_dir>/state.json
    using a same-directory temporary file + os.replace().
    """
    base_dir, state_path = _resolve_state_target(feature_dir)
    _validate_state_model(state, state_path)
    payload_text = json.dumps(_serialize_feature_state(state), indent=2, ensure_ascii=False) + "\n"

    tmp_path: str | None = None
    try:
        base_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=base_dir,
            prefix=".state.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = handle.name
            handle.write(payload_text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, state_path)
        tmp_path = None
    except OSError as exc:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise StatePersistenceError(
            f"Failed to persist state atomically to '{state_path}': {exc}"
        ) from exc

    return state_path


def _parse_blocker_tokens(raw_blockers: str) -> list[str]:
    """Parse legacy or ID-only blocker strings cleanly into canonical IDs."""
    cleaned = raw_blockers.strip()
    if cleaned.lower() in _SENTINEL_BLOCKERS:
        return []

    tokens: list[str] = []
    seen: set[str] = set()

    # Check multi-line or titled items first (`- 01: Title` or `01: Title, 02: Title`)
    titled_matches = re.findall(
        r"(?:^|[,;\n])\s*(?:[-*]\s+)?(?:#|ticket-)?([0-9]{1,3}|[A-Za-z0-9_-]+)\s*:",
        cleaned,
        flags=re.IGNORECASE,
    )
    if titled_matches:
        candidates = titled_matches
    else:
        candidates = re.split(r"[\s,;]+", cleaned)

    for raw_tok in candidates:
        tok = raw_tok.strip().lstrip("#")
        if tok.lower().startswith("ticket-"):
            tok = tok[7:].strip()
        if not tok or tok.lower() in _SENTINEL_BLOCKERS:
            continue
        if tok.isdigit():
            tok = f"{int(tok):02d}"
        if tok not in seen:
            seen.add(tok)
            tokens.append(tok)
    return tokens


def _normalize_ticket_status(raw_status: str) -> str:
    cleaned = raw_status.strip().strip("`*_ ")
    for prefix in ("✅", "🟡", "⏳", "⬜", "⚠️"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip("`*_ ")
    return cleaned or "ready-for-agent"


def _scan_issues_dir(issues_dir: Path) -> dict[str, TicketState]:
    tickets: dict[str, TicketState] = {}
    if not issues_dir.is_dir():
        return tickets

    for ticket_path in sorted(issues_dir.glob("*.md")):
        if ticket_path.name.lower() in ("readme.md", "index.md", "task-graph.md", "spec.md"):
            continue
        content = ticket_path.read_text(encoding="utf-8").replace("\r\n", "\n")

        m_id = re.match(r"^([0-9]{1,3})", ticket_path.stem)
        if m_id:
            tid = f"{int(m_id.group(1)):02d}"
        else:
            h1_id = re.search(r"^#+\s+([0-9]{1,3})\s*:", content, re.MULTILINE)
            tid = f"{int(h1_id.group(1)):02d}" if h1_id else ticket_path.stem

        title_m = re.search(r"^#+\s+(?:[0-9]{1,3}\s*:\s*)?(.+)$", content, re.MULTILINE)
        title = title_m.group(1).strip() if title_m else ticket_path.stem

        meta: dict[str, str] = {}
        lines = content.splitlines()
        idx = 0
        in_fence = False
        while idx < len(lines):
            line = lines[idx]
            if re.match(r"^[ \t]*`{3,}", line):
                in_fence = not in_fence
                idx += 1
                continue
            if in_fence:
                idx += 1
                continue
            m = re.match(
                r"^[ \t]*(?:[-*][ \t]+)?\*\*([A-Za-z0-9_\s-]+?)\s*(?::\*\*|\*\*\s*:)[ \t]*(.*?)$",
                line,
            )
            if m:
                k = m.group(1).strip().lower()
                v = re.sub(r"<!--.*?-->", "", m.group(2)).strip()
                if not v:
                    continuation: list[str] = []
                    j = idx + 1
                    while j < len(lines):
                        next_line = lines[j]
                        if re.match(r"^[ \t]*(?:[-*][ \t]+)?\*\*", next_line) or re.match(r"^[ \t]*#", next_line):
                            break
                        stripped = next_line.strip()
                        if stripped.startswith("- ") or stripped.startswith("* ") or (continuation and stripped):
                            continuation.append(stripped)
                            j += 1
                        elif not stripped and not continuation:
                            j += 1
                        else:
                            break
                    if continuation:
                        v = "\n".join(continuation)
                        idx = j - 1
                if k not in meta:
                    meta[k] = v
            idx += 1

        if "status" not in meta:
            m_plain_status = re.search(r"(?im)^[ \t]*Status:[ \t]*(.+)$", content)
            if m_plain_status:
                meta["status"] = re.sub(r"<!--.*?-->", "", m_plain_status.group(1)).strip()

        raw_blockers = meta.get("blocked by", meta.get("blocked_by", ""))
        blockers = _parse_blocker_tokens(raw_blockers)
        seam = meta.get("seam", "")
        status = _normalize_ticket_status(meta.get("status", "ready-for-agent"))

        raw_commit = meta.get(
            "verified commit",
            meta.get("verified commit sha", meta.get("commit sha", meta.get("commit", ""))),
        ).strip("`*_ \t")
        commit_sha: str | None = None
        if raw_commit and raw_commit != "-" and _HEX_SHA_RE.fullmatch(raw_commit):
            commit_sha = raw_commit.lower()

        tickets[tid] = TicketState(
            file=ticket_path.name,
            title=title,
            blockers=blockers,
            seam=seam,
            status=status,
            commitSha=commit_sha,
        )
    return tickets


def _detect_git_branch(cwd: Path) -> str:
    if not _is_git_repo(cwd):
        return ""
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def _read_spec_title(spec_path: Path, fallback: str) -> str:
    if not spec_path.is_file():
        return fallback
    try:
        for line in spec_path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^#\s+(.+)$", line.strip())
            if m:
                return m.group(1).strip()
    except OSError:
        pass
    return fallback


def _map_phase_override_key(raw_key: str, source: Path) -> str:
    clean = raw_key.strip().lower()
    if clean in _PHASE_NAME_TO_KEY:
        return _PHASE_NAME_TO_KEY[clean]
    m_num = re.fullmatch(r"(?:phase[-_\s]*)?([1-8])", clean)
    if m_num:
        return m_num.group(1)
    raise StateValidationError(
        f"{source}: unrecognized phase key {raw_key!r} in 'phaseOverrides'"
    )


def _build_migrated_phases(
    feature: str,
    active_phase: str,
    fix_loop_count: int,
    failing_phase: str | None,
    audit_bypassed: bool,
    remediated: bool,
    phase_overrides: dict[str, str],
    tickets: dict[str, TicketState],
    session_path: Path,
) -> dict[str, PhaseState]:
    total_tickets = len(tickets)
    resolved_count = sum(1 for t in tickets.values() if t.status.lower() == "resolved")
    all_resolved = total_tickets > 0 and resolved_count == total_tickets

    p4_status = (
        f"✅ completed ({resolved_count}/{total_tickets} resolved)"
        if all_resolved
        else f"🟡 in-progress ({resolved_count}/{total_tickets} resolved)"
    )
    p5_default = "⏳ ready-for-review" if all_resolved else "⬜ pending"

    phases: dict[str, PhaseState] = {
        "1": PhaseState(status="✅ completed", deliverable="`GLOSSARY.md`, `docs/adr/`"),
        "2": PhaseState(status="✅ completed", deliverable=f"`.scratch/{feature}/spec.md`"),
        "3": PhaseState(status="✅ completed", deliverable=f"`.scratch/{feature}/issues/*.md`"),
        "4": PhaseState(status=p4_status, deliverable="Verified Commits on HEAD"),
        "5": PhaseState(status=p5_default, deliverable=f"`.scratch/{feature}/code-review.md`"),
        "6": PhaseState(status="⬜ pending", deliverable=f"`.scratch/{feature}/security-audit.md`"),
        "7": PhaseState(status="⬜ pending", deliverable="Draft PR & Spec Reconciliation"),
        "8": PhaseState(status="⬜ pending", deliverable="Automated Checks & Hooks"),
    }

    active_lower = active_phase.strip().lower()
    failing_lower = (failing_phase or "").strip().lower()
    failing_key = "6" if any(t in failing_lower for t in ("6", "security", "audit")) else "5"
    if not failing_lower and any(t in active_lower for t in ("6", "security", "audit")):
        failing_key = "6"

    if audit_bypassed:
        phases["6"].status = "⏭️ bypassed (0 attack surface files detected)"

    if fix_loop_count > 2 or active_lower == "escalation":
        phases[failing_key].status = "⚠️ escalated-to-human"
        phases[failing_key].fixLoopCount = fix_loop_count
        phases[failing_key].verdict = "FAIL"
    elif active_lower == "fix":
        phases[failing_key].status = f"🔄 fix-loop (attempt {max(1, fix_loop_count)}/2)"
        phases[failing_key].fixLoopCount = fix_loop_count
        phases[failing_key].verdict = "FAIL"
    else:
        if fix_loop_count > 0:
            phases[failing_key].fixLoopCount = fix_loop_count
        if active_lower in ("code-review", "code_review", "review"):
            phases["5"].status = "🟡 in-progress"
        elif active_lower in ("security-audit", "security_audit", "security", "audit"):
            phases["5"].status = "✅ completed"
            phases["6"].status = "🟡 in-progress"
        elif active_lower == "pr":
            phases["5"].status = "✅ completed"
            if not audit_bypassed:
                phases["6"].status = "✅ completed"
            phases["7"].status = "🟡 in-progress"
        elif active_lower in ("retro", "retrospective"):
            phases["5"].status = "✅ completed"
            if not audit_bypassed:
                phases["6"].status = "✅ completed"
            phases["7"].status = "✅ completed"
            phases["8"].status = "⏳ ready-for-retro"
        if remediated and failing_key in phases and phases[failing_key].verdict is None:
            phases[failing_key].status = "✅ completed"
            phases[failing_key].verdict = "PASS"

    for raw_k, raw_status in phase_overrides.items():
        mapped_k = _map_phase_override_key(raw_k, session_path)
        cleaned_status = raw_status.strip()
        if cleaned_status:
            phases[mapped_k].status = cleaned_status
            if "✅" in cleaned_status or "completed" in cleaned_status.lower():
                if mapped_k in ("5", "6", "7", "8") and phases[mapped_k].verdict is None:
                    phases[mapped_k].verdict = "PASS"
            elif "fix-loop" in cleaned_status.lower() or "escalated" in cleaned_status.lower():
                phases[mapped_k].verdict = "FAIL"

    return phases


def migrate_legacy_session(feature_dir: Path | str) -> FeatureState:
    """
    Safely migrate legacy <feature_dir>/session.json into <feature_dir>/state.json v2
    once without mutating session.json. If state.json already exists, returns load_state().
    """
    base_dir, state_path = _resolve_state_target(feature_dir)
    if state_path.exists() or state_path.is_symlink():
        return load_state(base_dir)

    session_path = base_dir / "session.json"
    if not session_path.is_file():
        raise FileNotFoundError(f"Legacy session file not found at '{session_path}'")

    try:
        raw_text = session_path.read_text(encoding="utf-8")
        raw_json: object = json.loads(raw_text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StateValidationError(
            f"{session_path}: invalid JSON in legacy session file: {exc}"
        ) from exc
    except OSError as exc:
        raise StatePersistenceError(
            f"Failed to read legacy session file '{session_path}': {exc}"
        ) from exc

    raw = _require_mapping(raw_json, session_path, "root")

    raw_feature = raw.get("feature") if raw.get("feature") is not None else raw.get("featureSlug")
    if raw_feature is None:
        feature = base_dir.name or "feature"
    else:
        feature = _require_str(raw_feature, session_path, "feature")

    raw_created = raw.get("createdAt")
    created_at = (
        _validate_iso_timestamp(raw_created, session_path, "createdAt")
        if raw_created is not None
        else _utc_now_iso()
    )
    raw_updated = raw.get("updatedAt")
    updated_at = (
        _validate_iso_timestamp(raw_updated, session_path, "updatedAt")
        if raw_updated is not None
        else _utc_now_iso()
    )

    raw_active = raw.get("activePhase") if raw.get("activePhase") is not None else raw.get("active_phase")
    active_phase = (
        _require_str(raw_active, session_path, "activePhase")
        if raw_active is not None
        else "implementation"
    )

    raw_fix = raw.get("fixLoopCount") if raw.get("fixLoopCount") is not None else raw.get("fix_loop_count", 0)
    fix_loop_count = _require_non_neg_int(raw_fix, session_path, "fixLoopCount")

    raw_commits = raw.get("reviewedCommits", [])
    raw_commit_list = _require_str_list(raw_commits, session_path, "reviewedCommits")
    reviewed_commits: list[str] = []
    for idx, c in enumerate(raw_commit_list):
        if not c.strip():
            continue
        try:
            norm_c = normalize_commit_sha(c, repo_dir=base_dir)
        except StateValidationError as exc:
            raise StateValidationError(
                f"{session_path}: invalid SHA in 'reviewedCommits[{idx}]': {exc}"
            ) from exc
        if norm_c not in reviewed_commits:
            reviewed_commits.append(norm_c)

    raw_commit_sha = raw.get("commitSha")
    if raw_commit_sha is not None:
        opt_sha = _optional_str(raw_commit_sha, session_path, "commitSha")
        if opt_sha and opt_sha.strip():
            try:
                norm_rem = normalize_commit_sha(opt_sha, repo_dir=base_dir)
            except StateValidationError as exc:
                raise StateValidationError(
                    f"{session_path}: invalid SHA in 'commitSha': {exc}"
                ) from exc
            if norm_rem not in reviewed_commits:
                reviewed_commits.append(norm_rem)

    raw_branch = raw.get("branch")
    branch = (
        _require_str(raw_branch, session_path, "branch", allow_empty=True)
        if raw_branch is not None
        else _detect_git_branch(base_dir)
    )

    raw_failing = raw.get("failingPhase")
    failing_phase = _optional_str(raw_failing, session_path, "failingPhase")

    raw_audit_bypassed = raw.get("auditBypassed", False)
    if raw_audit_bypassed is None:
        raw_audit_bypassed = False
    if not isinstance(raw_audit_bypassed, bool):
        raise StateValidationError(
            f"{session_path}: field 'auditBypassed' must be a boolean, got {type(raw_audit_bypassed).__name__}"
        )

    raw_remediated = raw.get("remediated", False)
    if raw_remediated is None:
        raw_remediated = False
    if not isinstance(raw_remediated, bool):
        raise StateValidationError(
            f"{session_path}: field 'remediated' must be a boolean, got {type(raw_remediated).__name__}"
        )

    raw_overrides = raw.get("phaseOverrides")
    if raw_overrides is None:
        raw_overrides = raw.get("phase_overrides")
    phase_overrides: dict[str, str] = {}
    if raw_overrides is not None:
        ov_map = _require_mapping(raw_overrides, session_path, "phaseOverrides")
        for ov_k, ov_v in ov_map.items():
            phase_overrides[ov_k] = _require_str(
                ov_v, session_path, f"phaseOverrides.{ov_k}"
            )

    tickets = _scan_issues_dir(base_dir / "issues")
    phases = _build_migrated_phases(
        feature=feature,
        active_phase=active_phase,
        fix_loop_count=fix_loop_count,
        failing_phase=failing_phase,
        audit_bypassed=raw_audit_bypassed,
        remediated=raw_remediated,
        phase_overrides=phase_overrides,
        tickets=tickets,
        session_path=session_path,
    )

    title = _read_spec_title(base_dir / "spec.md", fallback=feature)
    mission = f"Deliver {title}."

    state = FeatureState(
        schemaVersion=SCHEMA_VERSION,
        feature=feature,
        title=title,
        mission=mission,
        branch=branch,
        createdAt=created_at,
        updatedAt=updated_at,
        activePhase=active_phase,
        phases=phases,
        tickets=tickets,
        reviewedCommits=reviewed_commits,
    )
    save_state(base_dir, state)
    return state


def load_state(feature_dir: Path | str) -> FeatureState:
    """
    Load and strictly validate <feature_dir>/state.json v2.
    When state.json is absent and legacy session.json exists, triggers lazy
    one-time migration without mutating session.json. When state.json exists,
    session.json is never consulted or merged.
    """
    base_dir, state_path = _resolve_state_target(feature_dir)
    if state_path.exists() or state_path.is_symlink():
        try:
            raw_text = state_path.read_text(encoding="utf-8")
            raw_json: object = json.loads(raw_text)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise StateValidationError(
                f"{state_path}: invalid JSON or UTF-8 in state file: {exc}"
            ) from exc
        except OSError as exc:
            raise StatePersistenceError(
                f"Failed to read state file '{state_path}': {exc}"
            ) from exc

        return _validate_and_build_state(raw_json, state_path)

    session_path = base_dir / "session.json"
    if session_path.is_file():
        return migrate_legacy_session(base_dir)

    raise FileNotFoundError(
        f"State file not found in '{base_dir}': expected '{state_path}' or legacy '{session_path}'"
    )
