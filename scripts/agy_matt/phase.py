"""
scripts/agy_matt/phase.py

Evaluation Phase Reporting Engine (Phases 5-7) and JSON-First Strict Commit Reconciler.
Operates exclusively against state.json v2, multiline-anchored issues/*.md frontmatter
([ANCHOR-RULE-01]), and Strict Commit Reconciliation on scoped Git HEAD without ever
scraping or reverse-parsing task-graph.md.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess

from .dag import (
    NON_TICKET_FILES,
    DagCycleError,
    TicketMarkdownMetadata,
    compute_active_frontier,
    parse_ticket_blockers,
    parse_ticket_markdown,
    strip_status_decorations,
)
from .renderer import ScaffoldEmptyError, write_task_graph
from .state import (
    FeatureState,
    GitLockError,
    PathConfinementError,
    PhaseState,
    StateConflictError,
    StateValidationError,
    TicketState,
    _normalize_ticket_id,
    _sha_matches,
    _update_ticket_frontmatter,
    _utc_now_iso,
    is_legacy_retro_phase,
    load_state,
    normalize_commit_sha,
    resolve_confined_path,
    resolve_ticket,
    save_state,
)

__all__ = [
    "CC_REPORT_CONTINUATION_NOTICE",
    "GitLockError",
    "PhaseTransitionResult",
    "ReconciliationSummary",
    "StateValidationError",
    "format_phase_signal",
    "format_stop_turn_banner",
    "matches_ticket_commit",
    "reconcile_feature",
    "report_phase",
    "scan_resolved_ticket_ids",
    "start_phase",
    "validate_report_inputs",
]

CC_REPORT_CONTINUATION_NOTICE: str = (
    "ℹ️ Recorded in Command Center context. Continue active CC orchestration."
)

_RESOLVED_STATUSES: frozenset[str] = frozenset(
    {"resolved", "closed", "completed", "done"}
)
_ALLOWED_REVIEWER_STATUSES: frozenset[str] = frozenset(
    {"COMPLETED", "PASS", "FAIL", "NOT_RUN", "SKIPPED"}
)
_NOT_RUN_TOKEN_RE = re.compile(r"\bNOT_RUN\b", re.IGNORECASE)
_FULL_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_PR_PREFIX_RE = re.compile(
    r"(?i)\b(?:pull\s*request|pull-request|pr|gh|pull)\s*[:#-]?\s*[\(\[]?\s*$"
)

_EVAL_PHASE_ALIASES: dict[str, tuple[str, str]] = {
    "5": ("5", "code-review"),
    "code-review": ("5", "code-review"),
    "code_review": ("5", "code-review"),
    "review": ("5", "code-review"),
    "6": ("6", "security-audit"),
    "security-audit": ("6", "security-audit"),
    "security_audit": ("6", "security-audit"),
    "security": ("6", "security-audit"),
    "audit": ("6", "security-audit"),
    "7": ("7", "pr"),
    "pr": ("7", "pr"),
    "pull-request": ("7", "pr"),
    "pull_request": ("7", "pr"),
}


@dataclass(frozen=True, slots=True)
class PhaseTransitionResult:
    """Typed outcome of an evaluation phase start or verdict transition."""

    state: FeatureState
    phase_key: str
    phase_name: str
    status: str
    verdict: str | None
    fix_loop_count: int
    active_phase: str
    banner: str
    payload: str
    message: str
    task_graph_path: Path | None = None


@dataclass(frozen=True, slots=True)
class ReconciliationSummary:
    """Typed outcome of JSON-first Strict Commit Reconciliation."""

    feature_dir: Path
    state: FeatureState
    reconciled_tickets: list[str]
    already_resolved: list[str]
    resolved_ticket_ids: set[str]
    unresolved_tickets: list[str]
    verified_commits: dict[str, str]
    unblocked_frontier: list[str]
    task_graph_path: Path | None = None


def _resolve_base_feature_dir(feature_dir: Path | str) -> Path:
    p = Path(feature_dir)
    if p.name in ("state.json", "session.json", "task-graph.md", "issues"):
        return p.parent
    return p


def _normalize_eval_phase(phase: str) -> tuple[str, str]:
    if not isinstance(phase, str) or not phase.strip():
        raise StateValidationError("Evaluation phase must be a non-empty string")
    if is_legacy_retro_phase(phase):
        raise StateValidationError(
            "/retro is an on-demand Engineering Operation outside task-graph.md. "
            "Permitted phases: 'code-review', 'security-audit', 'pr'."
        )
    cleaned = phase.strip().lstrip("/").strip().lower()
    mapped = _EVAL_PHASE_ALIASES.get(cleaned)
    if mapped is None:
        raise StateValidationError(
            f"Invalid evaluation phase {phase!r}. Permitted phases: "
            "'code-review', 'security-audit', 'pr'."
        )
    return mapped


def _default_phase_deliverable(feature: str, phase_key: str) -> str:
    slug = feature.strip() or "<slug>"
    if phase_key == "5":
        return f"`.scratch/{slug}/code-review.md`"
    if phase_key == "6":
        return f"`.scratch/{slug}/security-audit.md`"
    return "Draft PR & Spec Reconciliation"


def _is_resolved_status(raw_status: str) -> bool:
    norm = strip_status_decorations(raw_status).lower().replace(" ", "-")
    return norm in _RESOLVED_STATUSES


def _is_phase_uncleared_or_failed(p: PhaseState) -> bool:
    verdict = (p.verdict or "").strip().upper()
    if verdict == "FAIL":
        return True
    low = p.status.lower()
    return any(
        tok in low
        for tok in ("fix-loop", "escalated", "pending", "ready-for-", "in-progress")
    ) or any(icon in p.status for icon in ("⚠️", "🔄", "⬜", "⏳", "🟡"))


def _is_phase_completed_or_passed(phase_state: FeatureState, phase_key: str) -> bool:
    p = phase_state.phases.get(phase_key)
    if p is None or _is_phase_uncleared_or_failed(p):
        return False
    low = p.status.lower()
    if "⏭️" in p.status or "bypassed" in low:
        return False
    verdict = (p.verdict or "").strip().upper()
    return (verdict == "PASS") or ("✅" in p.status) or ("completed" in low)


def _is_phase_bypassed(phase_state: FeatureState, phase_key: str) -> bool:
    p = phase_state.phases.get(phase_key)
    if p is None or _is_phase_uncleared_or_failed(p):
        return False
    return ("⏭️" in p.status) or ("bypassed" in p.status.lower())


def _ticket_sort_key(tid: str) -> tuple[int, int, str]:
    cleaned = tid.strip().lstrip("#")
    if cleaned.isdigit():
        return (0, int(cleaned), tid)
    return (1, 0, tid.lower())


def _lock_free_git_env() -> dict[str, str]:
    return {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def _find_git_root(start_dir: Path) -> Path | None:
    if not start_dir.exists():
        return None
    curr = start_dir.resolve()
    for cand in (curr, *curr.parents):
        if (cand / ".git").exists():
            return cand
    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "rev-parse", "--show-toplevel"],
            cwd=str(curr),
            capture_output=True,
            text=True,
            timeout=5.0,
            env=_lock_free_git_env(),
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return Path(proc.stdout.strip()).resolve()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _find_git_lock(git_root: Path | None) -> Path | None:
    if git_root is None:
        return None
    git_entry = git_root / ".git"
    if git_entry.is_dir():
        cand = git_entry / "index.lock"
        return cand if cand.exists() else None
    if git_entry.is_file():
        try:
            text = git_entry.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        if text.startswith("gitdir:"):
            raw_gd = text.split(":", 1)[1].strip()
            gd_path = Path(raw_gd)
            if not gd_path.is_absolute():
                gd_path = (git_root / gd_path).resolve()
            cand = gd_path / "index.lock"
            return cand if cand.exists() else None
    return None


def _require_no_git_lock(base_dir: Path, repo_dir: Path | str | None, context_label: str) -> Path | None:
    search_root = Path(repo_dir).resolve() if repo_dir is not None else base_dir.resolve()
    git_root = _find_git_root(search_root) or _find_git_root(base_dir.resolve())
    lock_file = _find_git_lock(git_root)
    if lock_file is not None:
        raise GitLockError(
            f"Active Git lock (.git/index.lock) detected at '{lock_file}' during {context_label}. "
            "Repository state preserved without forcing lock removal."
        )
    return git_root


def _has_git_head(git_root: Path) -> bool:
    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "rev-parse", "--verify", "HEAD^{commit}"],
            cwd=str(git_root),
            capture_output=True,
            text=True,
            timeout=5.0,
            env=_lock_free_git_env(),
        )
        return proc.returncode == 0 and bool(proc.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return False


def _is_detached_head(git_root: Path) -> bool:
    if not _has_git_head(git_root):
        return False
    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "symbolic-ref", "-q", "HEAD"],
            cwd=str(git_root),
            capture_output=True,
            text=True,
            timeout=5.0,
            env=_lock_free_git_env(),
        )
        return proc.returncode != 0
    except (OSError, subprocess.SubprocessError):
        return False


def _current_git_branch(git_root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(git_root),
            capture_output=True,
            text=True,
            timeout=5.0,
            env=_lock_free_git_env(),
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def _resolve_base_branch(git_root: Path, explicit_base: str | None = None) -> str | None:
    if explicit_base is not None:
        clean_base = explicit_base.strip()
        if not clean_base or clean_base.startswith("-") or any(ch.isspace() for ch in clean_base):
            raise StateValidationError(f"Invalid base branch reference {explicit_base!r}")
        try:
            proc = subprocess.run(
                ["git", "--no-optional-locks", "rev-parse", "--verify", f"{clean_base}^{{commit}}"],
                cwd=str(git_root),
                capture_output=True,
                text=True,
                timeout=5.0,
                env=_lock_free_git_env(),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise StateValidationError(
                f"Failed to verify base branch {explicit_base!r} in '{git_root}': {exc}"
            ) from exc
        if proc.returncode != 0:
            raise StateValidationError(
                f"Base branch {explicit_base!r} does not exist in '{git_root}'"
            )
        return clean_base

    for cand in ("main", "master", "origin/main", "origin/master"):
        try:
            proc = subprocess.run(
                ["git", "--no-optional-locks", "rev-parse", "--verify", f"{cand}^{{commit}}"],
                cwd=str(git_root),
                capture_output=True,
                text=True,
                timeout=5.0,
                env=_lock_free_git_env(),
            )
            if proc.returncode == 0:
                return cand
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def _get_scoped_commits(
    git_root: Path,
    *,
    base_branch: str | None = None,
) -> list[tuple[str, str]]:
    """
    Retrieve Git commits newest-first scoped to `<base_branch>..HEAD` whenever on a
    feature branch (`HEAD != base_branch`), preventing pre-branch main commits from
    falsely resolving new feature tickets.
    """
    if not _has_git_head(git_root):
        return []

    current_branch = _current_git_branch(git_root)
    resolved_base = _resolve_base_branch(git_root, explicit_base=base_branch)

    if resolved_base is not None and current_branch and current_branch != resolved_base:
        rev_args = [f"{resolved_base}..HEAD"]
    else:
        rev_args = ["-n", "50", "HEAD"]

    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "log", *rev_args, "--format=%H%x1f%s%x1f%b%x1e"],
            cwd=str(git_root),
            capture_output=True,
            text=True,
            timeout=5.0,
            env=_lock_free_git_env(),
        )
    except (OSError, subprocess.SubprocessError):
        return []

    if proc.returncode != 0 or not proc.stdout.strip():
        return []

    commits: list[tuple[str, str]] = []
    for rec in proc.stdout.strip().split("\x1e"):
        if not rec.strip():
            continue
        parts = rec.split("\x1f")
        c_hash = parts[0].strip().lower()
        c_subject = parts[1].strip() if len(parts) > 1 else ""
        c_body = parts[2].strip() if len(parts) > 2 else ""
        c_text = f"{c_subject}\n{c_body}" if c_body else c_subject
        if c_hash:
            commits.append((c_hash, c_text))
    return commits


def _parse_ticket_frontmatter(ticket_path: Path) -> TicketMarkdownMetadata:
    return parse_ticket_markdown(ticket_path, strip_title_prefix=True, fallback_h1_id=True)


def _scan_issues_frontmatter(issues_dir: Path) -> dict[str, TicketMarkdownMetadata]:
    records: dict[str, TicketMarkdownMetadata] = {}
    if issues_dir.is_symlink():
        raise PathConfinementError(f"Symlinked issues directory rejected: '{issues_dir}'")
    if not issues_dir.is_dir():
        return records
    confined_issues = resolve_confined_path(
        issues_dir.parent, issues_dir, must_exist=True, allow_equal=False, check_readable=True
    )
    for path in sorted(confined_issues.glob("*.md")):
        if path.name.lower() in NON_TICKET_FILES:
            continue
        if path.is_symlink():
            raise PathConfinementError(f"Symlinked ticket file rejected: '{path}'")
        if not path.is_file():
            continue
        confined_path = resolve_confined_path(
            confined_issues, path, must_exist=True, allow_equal=False, check_readable=True
        )
        parsed = _parse_ticket_frontmatter(confined_path)
        records[parsed.tid] = parsed
    return records


def _normalize_single_line(value: str) -> str:
    """[SEC-02] Collapse line breaks, Unicode separators, and whitespace runs into single ASCII spaces."""
    return " ".join(value.split())


def format_stop_turn_banner(phase: str, verdict: str = "") -> str:
    """
    [REPT-01] [SNTZ-02] [BIFUR-02] [SEC-02] Format the conspicuous STOP TURN banner directing
    return to the Command Center session with Recommend-and-Stop.
    """
    border = "=" * 80
    clean_phase = _normalize_single_line(phase).lstrip("/").strip().lower() or "evaluation"
    clean_verdict = _normalize_single_line(verdict).upper() or "COMPLETE"
    return (
        f"{border}\n"
        f"🛑 STOP TURN: Phase evaluation complete.\n"
        f"Phase: {clean_phase} | Verdict: {clean_verdict}\n"
        f"Return to the Command Center (CC) session to report this result.\n"
        f"Do NOT generate prompts or commands for the next phase in this tab.\n"
        f"Conclude your turn immediately with Recommend-and-Stop.\n"
        f"{border}"
    )


def format_phase_signal(
    phase: str,
    verdict: str,
    *,
    summary: str = "",
    findings: str = "",
    axis_standards: str = "",
    axis_spec: str = "",
    critical_findings: int | None = None,
    high_findings: int | None = None,
    commits: str = "",
    reviewer_status: str = "",
) -> str:
    """Format standardized machine-readable evaluation result payload with SEC-02 single-line hygiene."""
    clean_phase = _normalize_single_line(phase).lstrip("/").strip().lower()
    clean_verdict = _normalize_single_line(verdict).upper()
    clean_findings = _normalize_single_line(findings)
    clean_summary = _normalize_single_line(summary)
    clean_commits = _normalize_single_line(commits)
    clean_reviewer_status = _normalize_single_line(reviewer_status).upper()

    if clean_phase == "security-audit":
        f_text = (
            clean_findings
            or clean_summary
            or ("none" if clean_verdict == "PASS" else "Security vulnerabilities detected")
        )
        c_count = critical_findings if critical_findings is not None else (0 if clean_verdict == "PASS" else 1)
        h_count = high_findings if high_findings is not None else 0
        lines = [
            "SECURITY_AUDIT_RESULT",
            f"verdict: {clean_verdict}",
            f"critical_findings: {c_count}",
            f"high_findings: {h_count}",
            f"findings: {f_text}",
        ]
    elif clean_phase == "pr":
        f_text = (
            clean_findings
            or clean_summary
            or ("none" if clean_verdict == "PASS" else "PR checks failed")
        )
        lines = [
            "PR_RESULT",
            f"verdict: {clean_verdict}",
            f"findings: {f_text}",
        ]
    else:
        std_axis = _normalize_single_line(axis_standards).upper() or clean_verdict
        spec_axis = _normalize_single_line(axis_spec).upper() or clean_verdict
        f_text = (
            clean_findings
            or clean_summary
            or ("none" if clean_verdict == "PASS" else "Review findings identified")
        )
        lines = [
            "CODE_REVIEW_RESULT",
            f"verdict: {clean_verdict}",
            f"axis_standards: {std_axis}",
            f"axis_spec: {spec_axis}",
            f"findings: {f_text}",
        ]

    if clean_reviewer_status:
        lines.append(f"reviewer_status: {clean_reviewer_status}")
    if clean_commits:
        lines.append(f"commits_reviewed: {clean_commits}")
    return "\n".join(lines)


def validate_report_inputs(
    verdict: str,
    *,
    phase: str = "",
    bypassed: bool = False,
    bypass_reason: str = "",
    reviewer_status: str = "",
    axis_standards: str = "",
    axis_spec: str = "",
    summary: str = "",
    findings: str = "",
) -> str:
    """Validate evaluation verdict, bypass scope/pairing, reviewer_status allowlist, and NOT_RUN != PASS guard."""
    if not isinstance(verdict, str) or not verdict.strip():
        raise StateValidationError("Evaluation verdict must be a non-empty string ('PASS' or 'FAIL')")
    clean_verdict = verdict.strip().upper()
    if clean_verdict not in ("PASS", "FAIL"):
        raise StateValidationError(
            f"Invalid verdict {verdict!r}. Permitted verdicts: 'PASS', 'FAIL'."
        )

    clean_reason = bypass_reason.strip() if isinstance(bypass_reason, str) else ""
    if clean_reason and not bypassed:
        raise StateValidationError(
            "'--bypass-reason' requires '--bypassed' (cannot record a bypass reason without bypassed=True)."
        )

    if bypassed:
        if clean_verdict != "PASS":
            raise StateValidationError(
                "Security gate bypass ('--bypassed') is only permitted with verdict 'PASS', never 'FAIL'."
            )
        if not isinstance(phase, str) or not phase.strip():
            raise StateValidationError(
                "Security gate bypass ('--bypassed') requires phase 'security-audit' (Phase 6)."
            )
        phase_key, phase_name = _normalize_eval_phase(phase)
        if phase_key != "6":
            raise StateValidationError(
                f"Security gate bypass ('--bypassed') is only permitted for 'security-audit' (Phase 6), "
                f"not {phase_name!r}."
            )
    elif isinstance(phase, str) and phase.strip():
        _normalize_eval_phase(phase)

    clean_reviewer_status = reviewer_status.strip().upper() if isinstance(reviewer_status, str) else ""
    if clean_reviewer_status and clean_reviewer_status not in _ALLOWED_REVIEWER_STATUSES:
        raise StateValidationError(
            f"Invalid reviewer_status {reviewer_status!r}. Permitted values: "
            "COMPLETED, PASS, FAIL, NOT_RUN, SKIPPED."
        )

    if clean_verdict == "PASS":
        not_run_fields = [
            field_name
            for field_name, field_val in (
                ("reviewer_status", clean_reviewer_status),
                ("axis_standards", axis_standards),
                ("axis_spec", axis_spec),
                ("summary", summary),
                ("findings", findings),
            )
            if isinstance(field_val, str) and field_val and _NOT_RUN_TOKEN_RE.search(field_val)
        ]
        if not_run_fields:
            raise StateValidationError(
                f"[ERR-REV-NOTRUN] Verdict 'PASS' is forbidden when NOT_RUN appears in "
                f"{', '.join(not_run_fields)}. Report 'FAIL' instead (NOT_RUN != PASS)."
            )

    return clean_verdict


def _validate_phase4_resolved(state: FeatureState, base_dir: Path, phase_name: str) -> None:
    unresolved: list[str] = []
    for tid in sorted(state.tickets.keys(), key=_ticket_sort_key):
        if not _is_resolved_status(state.tickets[tid].status):
            unresolved.append(tid)
    disk_tickets = _scan_issues_frontmatter(base_dir / "issues")
    for tid in sorted(disk_tickets.keys(), key=_ticket_sort_key):
        if not _is_resolved_status(disk_tickets[tid].status) and tid not in unresolved:
            unresolved.append(tid)
    if not state.tickets and not disk_tickets:
        raise StateConflictError(
            f"Upstream prerequisite not satisfied for '{phase_name}': no tickets found in Phase 4."
        )
    if unresolved:
        raise StateConflictError(
            f"Upstream prerequisite not satisfied for '{phase_name}': Phase 4 tickets remain "
            f"unresolved [{', '.join(unresolved)}]."
        )


def _validate_upstream_prerequisites(
    state: FeatureState,
    base_dir: Path,
    phase_key: str,
    phase_name: str,
) -> None:
    if phase_key == "5":
        _validate_phase4_resolved(state, base_dir, phase_name)
        return

    if phase_key == "6":
        _validate_phase4_resolved(state, base_dir, phase_name)
        if not _is_phase_completed_or_passed(state, "5"):
            raise StateConflictError(
                "Upstream prerequisite not satisfied for 'security-audit': "
                "'code-review' has not cleared with PASS."
            )
        return

    if phase_key == "7":
        _validate_phase4_resolved(state, base_dir, phase_name)
        if not _is_phase_completed_or_passed(state, "5"):
            raise StateConflictError(
                "Upstream prerequisite not satisfied for 'pr': "
                "'code-review' must complete with PASS before starting PR."
            )
        p6_ok = _is_phase_completed_or_passed(state, "6") or _is_phase_bypassed(state, "6")
        if not p6_ok:
            raise StateConflictError(
                "Upstream prerequisite not satisfied for 'pr': "
                "'security-audit' must complete with PASS or explicit bypass before starting PR."
            )
        return


def _validate_start_prerequisites(
    state: FeatureState,
    base_dir: Path,
    phase_key: str,
    phase_name: str,
) -> None:
    current = state.phases.get(phase_key)
    if current is not None and (
        "in-progress" in current.status.lower() or "🟡" in current.status
    ):
        return
    _validate_upstream_prerequisites(state, base_dir, phase_key, phase_name)


def _render_dashboard_if_available(base_dir: Path, state: FeatureState) -> Path | None:
    issues_dir = base_dir / "issues"
    if issues_dir.is_symlink():
        raise PathConfinementError(f"Symlinked issues directory rejected: '{issues_dir}'")
    if not issues_dir.is_dir():
        return None
    try:
        return write_task_graph(base_dir, state=state)
    except ScaffoldEmptyError:
        return None


def _append_reviewed_commit(state: FeatureState, norm_sha: str) -> None:
    for idx, existing in enumerate(state.reviewedCommits):
        if _sha_matches(existing, norm_sha):
            if len(norm_sha) > len(existing):
                state.reviewedCommits[idx] = norm_sha
            return
    state.reviewedCommits.append(norm_sha)


def start_phase(
    feature_dir: Path | str,
    phase: str,
    *,
    active_phase: str | None = None,
    repo_dir: Path | str | None = None,
    render: bool = True,
) -> PhaseTransitionResult:
    """
    Atomically claim start of evaluation phase ('code-review', 'security-audit', 'pr')
    in state.json and unidirectionally re-render task-graph.md.
    """
    phase_key, phase_name = _normalize_eval_phase(phase)
    base_dir = _resolve_base_feature_dir(feature_dir)
    if not base_dir.exists() or not base_dir.is_dir():
        raise FileNotFoundError(f"Feature directory does not exist: '{base_dir}'")

    _require_no_git_lock(base_dir, repo_dir, f"phase start for '{phase_name}'")
    state = load_state(base_dir)
    _validate_start_prerequisites(state, base_dir, phase_key, phase_name)

    now = _utc_now_iso()
    target_phase = state.phases[phase_key]
    already_active = (
        "in-progress" in target_phase.status.lower() or "🟡" in target_phase.status
    )
    if not target_phase.deliverable.strip():
        target_phase.deliverable = _default_phase_deliverable(state.feature, phase_key)
    if not already_active:
        target_phase.verdict = None
    target_phase.status = "🟡 in-progress"
    target_phase.updatedAt = now

    chosen_active = active_phase.strip() if active_phase and active_phase.strip() else phase_name
    state.activePhase = chosen_active
    state.updatedAt = now

    save_state(base_dir, state)
    tg_path = _render_dashboard_if_available(base_dir, state) if render else None

    msg = (
        f"ℹ️ Phase '{phase_name}' is already in-progress.\nActive phase in state.json: '{chosen_active}'."
        if already_active
        else f"✅ Phase '{phase_name}' transitioned to '🟡 in-progress'.\nActive phase in state.json updated to '{chosen_active}'."
    )
    return PhaseTransitionResult(
        state=state,
        phase_key=phase_key,
        phase_name=phase_name,
        status=target_phase.status,
        verdict=target_phase.verdict,
        fix_loop_count=target_phase.fixLoopCount,
        active_phase=state.activePhase,
        banner="",
        payload="",
        message=msg,
        task_graph_path=tg_path,
    )


def report_phase(
    feature_dir: Path | str,
    phase: str,
    verdict: str,
    *,
    summary: str = "",
    findings: str = "",
    axis_standards: str = "",
    axis_spec: str = "",
    critical_findings: int | None = None,
    high_findings: int | None = None,
    commits: str | Sequence[str] = "",
    deliverable: str | None = None,
    active_phase: str | None = None,
    remediated: bool = False,
    commit_sha: str = "",
    bypassed: bool = False,
    bypass_reason: str = "",
    reviewer_status: str = "",
    repo_dir: Path | str | None = None,
    render: bool = True,
    from_cc: bool = False,
) -> PhaseTransitionResult:
    """
    Atomically record an evaluation phase verdict ('PASS' or 'FAIL') in state.json,
    propagate downstream phase readiness, enforce circuit breaker (fixLoopCount >= 2),
    unidirectionally re-render task-graph.md, and emit the STOP TURN banner (or
    CC_REPORT_CONTINUATION_NOTICE when from_cc=True).
    """
    phase_key, phase_name = _normalize_eval_phase(phase)
    clean_verdict = validate_report_inputs(
        verdict,
        phase=phase,
        bypassed=bypassed,
        bypass_reason=bypass_reason,
        reviewer_status=reviewer_status,
        axis_standards=axis_standards,
        axis_spec=axis_spec,
        summary=summary,
        findings=findings,
    )

    base_dir = _resolve_base_feature_dir(feature_dir)
    if not base_dir.exists() or not base_dir.is_dir():
        raise FileNotFoundError(f"Feature directory does not exist: '{base_dir}'")

    git_root = _require_no_git_lock(base_dir, repo_dir, f"phase report for '{phase_name}'")
    effective_repo = Path(repo_dir).resolve() if repo_dir is not None else (git_root or base_dir)
    state = load_state(base_dir)
    if clean_verdict == "PASS":
        _validate_upstream_prerequisites(state, base_dir, phase_key, phase_name)

    raw_commit_refs: list[str] = []
    if commit_sha.strip():
        raw_commit_refs.append(commit_sha.strip())
    if isinstance(commits, str):
        for tok in re.split(r"[\s,]+", commits.strip()):
            if tok:
                raw_commit_refs.append(tok)
    else:
        for tok in commits:
            cleaned_tok = tok.strip()
            if cleaned_tok:
                raw_commit_refs.append(cleaned_tok)

    normalized_refs: list[str] = []
    for ref in raw_commit_refs:
        norm = normalize_commit_sha(ref, repo_dir=effective_repo)
        normalized_refs.append(norm)
        _append_reviewed_commit(state, norm)

    now = _utc_now_iso()
    p_state = state.phases[phase_key]
    explicit_deliverable = deliverable.strip() if deliverable is not None else ""
    if explicit_deliverable:
        p_state.deliverable = explicit_deliverable
    elif phase_key == "6" and bypassed:
        p_state.deliverable = "N/A (bypassed)"
    elif not p_state.deliverable.strip() or (
        phase_key == "6" and p_state.deliverable.strip() == "N/A (bypassed)"
    ):
        p_state.deliverable = _default_phase_deliverable(state.feature, phase_key)

    p_state.verdict = clean_verdict
    p_state.updatedAt = now

    if clean_verdict == "FAIL":
        p_state.fixLoopCount += 1
        if p_state.fixLoopCount >= 2:
            p_state.status = "⚠️ escalated-to-human"
        else:
            p_state.status = f"🔄 fix-loop (attempt {p_state.fixLoopCount}/2)"
    else:
        if bypassed and phase_key == "6":
            reason = _normalize_single_line(bypass_reason) or "0 attack surface files detected"
            p_state.status = f"⏭️ bypassed ({reason})"
        else:
            p_state.status = "✅ completed"

        if phase_key == "5":
            if state.phases["6"].status.strip() in ("⬜ pending", ""):
                state.phases["6"].status = "⏳ ready-for-audit"
                state.phases["6"].updatedAt = now
        elif phase_key == "6":
            if state.phases["7"].status.strip() in ("⬜ pending", "⏳ ready-for-audit", ""):
                state.phases["7"].status = "⏳ ready-for-pr"
                state.phases["7"].updatedAt = now

    if active_phase and active_phase.strip():
        state.activePhase = active_phase.strip()
    elif clean_verdict == "FAIL" and p_state.fixLoopCount >= 2:
        state.activePhase = "escalation"
    elif clean_verdict == "FAIL":
        state.activePhase = "fix"
    elif bypassed and phase_key == "6":
        state.activePhase = "pr"
    else:
        state.activePhase = phase_name

    state.updatedAt = now
    save_state(base_dir, state)
    tg_path = _render_dashboard_if_available(base_dir, state) if render else None

    signal_commits = " ".join(normalized_refs) if normalized_refs else " ".join(state.reviewedCommits)
    payload = format_phase_signal(
        phase_name,
        clean_verdict,
        summary=summary,
        findings=findings,
        axis_standards=axis_standards,
        axis_spec=axis_spec,
        critical_findings=critical_findings,
        high_findings=high_findings,
        commits=signal_commits,
        reviewer_status=reviewer_status,
    )
    banner = "" if from_cc else format_stop_turn_banner(phase_name, clean_verdict)
    footer = CC_REPORT_CONTINUATION_NOTICE if from_cc else banner

    detail_lines: list[str] = []
    if summary.strip():
        detail_lines.append(f"Summary: {summary.strip()}")
    if findings.strip():
        detail_lines.append(f"Findings: {findings.strip()}")
    elif not summary.strip():
        detail_lines.append("Findings: All checks completed.")
    if remediated:
        rem_sha = normalized_refs[0] if normalized_refs else ""
        rem_line = "Remediation: Completed (remediated: true)"
        if rem_sha:
            rem_line += f" (commit: {rem_sha})"
        detail_lines.append(rem_line)

    detail_block = "\n".join(detail_lines)
    msg = (
        f"✅ Phase '{phase_name}' completed with verdict '{clean_verdict}'.\n"
        f"{detail_block}\n"
        f"Active phase in state.json updated to '{state.activePhase}'.\n\n"
        f"{footer}"
    )
    return PhaseTransitionResult(
        state=state,
        phase_key=phase_key,
        phase_name=phase_name,
        status=p_state.status,
        verdict=p_state.verdict,
        fix_loop_count=p_state.fixLoopCount,
        active_phase=state.activePhase,
        banner=banner,
        payload=payload,
        message=msg,
        task_graph_path=tg_path,
    )


def matches_ticket_commit(commit_text: str, ticket_id: str) -> bool:
    """
    [RECON-STRICT-01] Strict Commit Reconciliation matcher enforcing explicit ticket
    identifiers in commit subject or body. Rejects bare numbers, PR merges, and seam-only inference.
    """
    if not commit_text or not ticket_id.strip():
        return False

    clean_id = ticket_id.strip()
    clean_id = re.sub(r"(?i)^(?:ticket|issue|tiket)\s*[:#-]?\s*#?", "", clean_id).strip()
    clean_id = clean_id.lstrip("#").strip()
    if not clean_id:
        return False

    if not re.match(r"^[a-zA-Z0-9]+(?:[_-][a-zA-Z0-9]+)*$", clean_id):
        return False

    if clean_id.isdigit():
        num_id = int(clean_id)
        canonical_id = f"{num_id:02d}"
        id_pattern = rf"(?:0*{num_id}|{re.escape(canonical_id)})"
    else:
        id_pattern = re.escape(clean_id)

    kw_pat = rf"(?i)\b(?:ticket(?:-id)?|issue(?:-id)?|tiket)\s*[:#/-]?\s*#?\s*{id_pattern}\b(?![-./]\d)"
    if re.search(kw_pat, commit_text):
        return True

    bracket_pat = rf"(?i)\[\s*(?:(?P<kw>ticket(?:-id)?|issue(?:-id)?|tiket)\s*[:#/-]?\s*)?#?{id_pattern}\s*\]"
    for m in re.finditer(bracket_pat, commit_text):
        if m.group("kw"):
            return True
        if not _PR_PREFIX_RE.search(commit_text[: m.start()]):
            return True

    paren_pat = rf"(?i)\(\s*(?:(?P<kw>ticket(?:-id)?|issue(?:-id)?|tiket)\s*[:#/-]?\s*)?#?{id_pattern}\s*\)"
    for m in re.finditer(paren_pat, commit_text):
        if m.group("kw"):
            return True
        if not _PR_PREFIX_RE.search(commit_text[: m.start()]):
            return True

    conv_pat = rf"(?i)\b[a-zA-Z_-]+\(\s*(?:(?:ticket|issue|tiket)\s*[:#/-]?\s*)?#?{id_pattern}\s*\)\s*!?\s*:"
    if re.search(conv_pat, commit_text):
        return True

    hash_pat = rf"(?i)#\s*{id_pattern}\b(?![-./]\d)"
    for m in re.finditer(hash_pat, commit_text):
        if not _PR_PREFIX_RE.search(commit_text[: m.start()]):
            return True

    return False


def scan_resolved_ticket_ids(
    feature_dir: Path | str,
    *,
    include_git: bool = False,
    repo_dir: Path | str | None = None,
    base_branch: str | None = None,
) -> set[str]:
    """
    [RECON-JSON-01] Derive resolved canonical ticket IDs exclusively from state.json,
    multiline-anchored issues/*.md frontmatter ([ANCHOR-RULE-01]), and optionally
    Strict Commit Reconciliation on scoped Git HEAD. Never reads or scrapes task-graph.md.
    """
    base_dir = _resolve_base_feature_dir(feature_dir)
    if not base_dir.exists() or not base_dir.is_dir():
        raise FileNotFoundError(f"Feature directory does not exist: '{base_dir}'")

    resolved: set[str] = set()
    known_ids: set[str] = set()

    state_file = base_dir / "state.json"
    session_file = base_dir / "session.json"
    if state_file.exists() or state_file.is_symlink() or session_file.is_file():
        state = load_state(base_dir)
        for tid, t_state in state.tickets.items():
            known_ids.add(tid)
            if _is_resolved_status(t_state.status):
                resolved.add(tid)
    elif (base_dir / "issues").is_symlink():
        raise PathConfinementError(f"Symlinked issues directory rejected: '{base_dir / 'issues'}'")
    elif not (base_dir / "issues").is_dir():
        raise FileNotFoundError(
            f"Neither state.json nor issues/ directory found in '{base_dir}'"
        )

    disk_tickets = _scan_issues_frontmatter(base_dir / "issues")
    for tid, d_ticket in disk_tickets.items():
        known_ids.add(tid)
        if _is_resolved_status(d_ticket.status):
            resolved.add(tid)

    if include_git and known_ids:
        search_root = Path(repo_dir).resolve() if repo_dir is not None else base_dir.resolve()
        git_root = _find_git_root(search_root) or _find_git_root(base_dir.resolve())
        if git_root is not None:
            for _, c_text in _get_scoped_commits(git_root, base_branch=base_branch):
                for tid in known_ids:
                    if tid not in resolved and matches_ticket_commit(c_text, tid):
                        resolved.add(tid)

    return resolved


def _compute_unblocked_frontier(state: FeatureState) -> list[str]:
    dag_payload: list[dict[str, object]] = [
        {
            "id": tid,
            "status": t.status,
            "blockers": list(t.blockers),
        }
        for tid, t in sorted(state.tickets.items(), key=lambda kv: _ticket_sort_key(kv[0]))
    ]
    if not dag_payload:
        return []
    try:
        return compute_active_frontier(dag_payload, exclude_in_progress=False)
    except DagCycleError:
        return []


def reconcile_feature(
    feature_dir: Path | str,
    *,
    ticket_ids: Sequence[str] | None = None,
    repo_dir: Path | str | None = None,
    base_branch: str | None = None,
    render: bool = True,
) -> ReconciliationSummary:
    """
    [RECON-JSON-01] [ERR-RECON-JSON-01] [EDGE-RECON-JSON-01]
    JSON-First Strict Commit Reconciler:
    - Fails fast with FileNotFoundError / StateValidationError without task-graph.md fallback.
    - Scopes Git log to <base_branch>..HEAD when on a feature branch.
    - Repairs stale tickets in lockstep across issues/*.md frontmatter, state.json (40-char SHA),
      and unidirectional task-graph.md (uniform 7-char SHA).
    """
    base_dir = _resolve_base_feature_dir(feature_dir)
    if not base_dir.exists() or not base_dir.is_dir():
        raise FileNotFoundError(f"Feature directory does not exist: '{base_dir}'")

    state = load_state(base_dir)
    disk_tickets = _scan_issues_frontmatter(base_dir / "issues")

    search_root = Path(repo_dir).resolve() if repo_dir is not None else base_dir.resolve()
    git_root = _find_git_root(search_root) or _find_git_root(base_dir.resolve())
    lock_file = _find_git_lock(git_root)
    if lock_file is not None:
        raise GitLockError(
            f"Active Git lock (.git/index.lock) detected at '{lock_file}' during reconciliation. "
            "Ticket status remains unmutated."
        )
    if git_root is not None and _is_detached_head(git_root):
        raise StateConflictError(
            f"Detached HEAD detected in Git repository '{git_root}'. "
            "Switch to an active branch before reconciling."
        )

    effective_repo = git_root or search_root

    # Ensure any on-disk ticket not yet registered in state.json is tracked
    state_added = False
    for tid, d_ticket in disk_tickets.items():
        if tid not in state.tickets:
            state.tickets[tid] = TicketState(
                file=d_ticket.path.name,
                title=d_ticket.title,
                blockers=list(d_ticket.blockers),
                seam="",
                status=d_ticket.status,
                commitSha=d_ticket.commit_sha,
            )
            state_added = True
    if state_added:
        state.updatedAt = _utc_now_iso()
        save_state(base_dir, state)

    all_ids = sorted(set(state.tickets.keys()) | set(disk_tickets.keys()), key=_ticket_sort_key)
    if ticket_ids is not None:
        target_ids: list[str] = []
        for raw_tid in ticket_ids:
            norm_tid = _normalize_ticket_id(raw_tid)
            if norm_tid not in state.tickets and norm_tid not in disk_tickets:
                raise StateValidationError(f"Ticket '{norm_tid}' not found in '{base_dir}'")
            if norm_tid not in target_ids:
                target_ids.append(norm_tid)
    else:
        target_ids = all_ids

    scoped_commits = _get_scoped_commits(git_root, base_branch=base_branch) if git_root is not None else []

    reconciled_tickets: list[str] = []
    already_resolved: list[str] = []
    unresolved_tickets: list[str] = []
    verified_commits: dict[str, str] = {}

    for tid in target_ids:
        state_t = state.tickets.get(tid)
        disk_t = disk_tickets.get(tid)
        state_resolved = state_t is not None and _is_resolved_status(state_t.status)
        disk_resolved = disk_t is not None and _is_resolved_status(disk_t.status)

        matched_git_sha: str | None = None
        for c_hash, c_text in scoped_commits:
            if matches_ticket_commit(c_text, tid):
                matched_git_sha = c_hash
                break

        existing_sha = (
            (state_t.commitSha if state_t is not None and state_t.commitSha else None)
            or (disk_t.commit_sha if disk_t is not None and disk_t.commit_sha else None)
        )

        if state_resolved and disk_resolved:
            sha_to_store: str | None = None
            if existing_sha:
                clean_existing = existing_sha.strip()
                if _FULL_SHA_RE.fullmatch(clean_existing):
                    sha_to_store = clean_existing.lower()
                else:
                    sha_to_store = normalize_commit_sha(clean_existing, repo_dir=effective_repo)
            elif matched_git_sha:
                sha_to_store = normalize_commit_sha(matched_git_sha, repo_dir=effective_repo)

            if sha_to_store is not None and state_t is not None:
                if state_t.commitSha != sha_to_store:
                    state_t.commitSha = sha_to_store
                    _append_reviewed_commit(state, sha_to_store)
                    state.updatedAt = _utc_now_iso()
                    save_state(base_dir, state)
                if disk_t is not None and disk_t.commit_sha is None:
                    _update_ticket_frontmatter(disk_t.path, "resolved", commit_sha=sha_to_store)
                verified_commits[tid] = sha_to_store
            already_resolved.append(tid)
            continue

        # At least one side is unresolved (e.g., stale in-progress or state/disk drift)
        verified_sha: str | None = None
        if matched_git_sha is not None:
            verified_sha = normalize_commit_sha(matched_git_sha, repo_dir=effective_repo)
        elif (state_resolved or disk_resolved) and existing_sha is not None:
            verified_sha = normalize_commit_sha(existing_sha, repo_dir=effective_repo)

        if verified_sha is None:
            unresolved_tickets.append(tid)
            continue

        state = resolve_ticket(base_dir, tid, verified_sha, repo_dir=effective_repo)
        if disk_t is not None and not disk_resolved:
            _update_ticket_frontmatter(disk_t.path, "resolved", commit_sha=verified_sha)

        verified_commits[tid] = verified_sha
        reconciled_tickets.append(tid)

    final_state = load_state(base_dir)
    tg_path = _render_dashboard_if_available(base_dir, final_state) if render else None
    resolved_ids = {
        tid for tid, t_obj in final_state.tickets.items() if _is_resolved_status(t_obj.status)
    }
    frontier = _compute_unblocked_frontier(final_state)

    return ReconciliationSummary(
        feature_dir=base_dir,
        state=final_state,
        reconciled_tickets=reconciled_tickets,
        already_resolved=already_resolved,
        resolved_ticket_ids=resolved_ids,
        unresolved_tickets=unresolved_tickets,
        verified_commits=verified_commits,
        unblocked_frontier=frontier,
        task_graph_path=tg_path,
    )
