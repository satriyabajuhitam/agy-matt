"""
scripts/agy_matt/cli.py

Unified Plugin CLI entrypoint (`main(argv)`) for agy-matt.
Exposes the 9 canonical subcommands:
  claim, resolve, report, render, reconcile, spec, status, spawn, update

Operates strictly within the plugin-private scripts/agy_matt/ namespace,
persisting state atomically via state.json v2 and rendering task-graph.md
unidirectionally without ever importing consumer workspace scripts/internal/.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
from types import ModuleType

from . import PLUGIN_ROOT, bootstrap_plugin_runtime
from .dag import DagCycleError, compute_active_frontier, parse_ticket_blockers
from .phase import (
    _normalize_eval_phase,
    reconcile_feature,
    report_phase,
    start_phase,
)
from .renderer import ScaffoldEmptyError, render_task_graph, write_task_graph
from .state import (
    FeatureState,
    PathConfinementError,
    PhaseState,
    StateConflictError,
    StateError,
    StatePersistenceError,
    StateValidationError,
    TicketState,
    claim_ticket,
    is_legacy_retro_phase,
    load_state,
    normalize_commit_sha,
    resolve_confined_path,
    resolve_feature_dir,
    resolve_ticket,
    resolve_workspace_root,
    save_state,
    unclaim_ticket,
)
from .updater import (
    DEFAULT_BASE_URL,
    DEFAULT_BRANCH,
    DEFAULT_REPO,
    UpdateConfig,
    UpdateError,
    UpdateValidationError,
    run_self_update,
)

__all__ = ["build_parser", "main"]

_NON_TICKET_FILES: frozenset[str] = frozenset(
    {"readme.md", "index.md", "task-graph.md", "spec.md"}
)
_HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_TICKET_STEM_RE = re.compile(r"^([0-9]{1,3})(?:[-_.]|$)")
_H1_TITLE_RE = re.compile(r"(?m)^#+\s+(.+)$")
_FENCE_RE = re.compile(r"^[ \t]*`{3,}")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->")
_STATUS_LINE_RE = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*Status:\*\*|Status:)[ \t]*([^\n\r]+)$"
)
_BLOCKED_BY_LINE_RE = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*Blocked\s+by:\*\*|Blocked\s+by:)[ \t]*(.*)$"
)
_SEAM_LINE_RE = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*Seam:\*\*|Seam:)[ \t]*([^\n\r]+)$"
)
_COMMIT_LINE_RE = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*(?:Verified Commit|Verified Commit SHA|Commit SHA|Commit):\*\*|(?:Verified Commit|Verified Commit SHA|Commit SHA|Commit):)[ \t]*([^\n\r]+)$"
)
_STATUS_EMOJIS: tuple[str, ...] = ("✅", "🟡", "⏳", "⬜", "⚠️", "🔄", "⏭️")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _ticket_sort_key(tid: str) -> tuple[int, int, str]:
    if tid.isdigit():
        return (0, int(tid), tid)
    return (1, 0, tid)


def _strip_status(raw: str) -> str:
    no_comments = _HTML_COMMENT_RE.sub("", raw)
    cleaned = no_comments.strip().strip("`*").strip()
    for emoji in _STATUS_EMOJIS:
        if cleaned.startswith(emoji):
            cleaned = cleaned[len(emoji) :].strip()
    return cleaned.split()[0].lower() if cleaned else "ready-for-agent"


def _strip_fenced_blocks(content: str) -> str:
    kept: list[str] = []
    in_fence = False
    for line in content.splitlines():
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            kept.append(line)
    return "\n".join(kept)


def _extract_blockers_from_markdown(non_fenced: str) -> list[str]:
    m_blockers = _BLOCKED_BY_LINE_RE.search(non_fenced)
    if not m_blockers:
        return []
    inline_val = _HTML_COMMENT_RE.sub("", m_blockers.group(1)).strip()
    if inline_val:
        return parse_ticket_blockers(inline_val)
    bullets: list[str] = []
    for tail in non_fenced[m_blockers.end() :].splitlines():
        stripped_tail = _HTML_COMMENT_RE.sub("", tail).strip()
        if not stripped_tail and not bullets:
            continue
        if stripped_tail.startswith(("- ", "* ")):
            bullets.append(stripped_tail)
        else:
            break
    return parse_ticket_blockers("\n".join(bullets)) if bullets else []


def _parse_bootstrap_ticket(md_path: Path, workspace_root: Path) -> tuple[str, TicketState]:
    raw_text = md_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    non_fenced = _strip_fenced_blocks(raw_text)

    m_stem = _TICKET_STEM_RE.match(md_path.stem)
    tid = f"{int(m_stem.group(1)):02d}" if m_stem else md_path.stem

    m_title = _H1_TITLE_RE.search(non_fenced)
    title = m_title.group(1).strip() if m_title else md_path.stem

    m_status = _STATUS_LINE_RE.search(non_fenced)
    status = _strip_status(m_status.group(1)) if m_status else "ready-for-agent"

    blockers = _extract_blockers_from_markdown(non_fenced)

    m_seam = _SEAM_LINE_RE.search(non_fenced)
    seam = _HTML_COMMENT_RE.sub("", m_seam.group(1)).strip() if m_seam else ""

    commit_sha: str | None = None
    m_commit = _COMMIT_LINE_RE.search(non_fenced)
    if m_commit:
        raw_commit = _HTML_COMMENT_RE.sub("", m_commit.group(1)).strip("`*_ \t")
        if raw_commit and raw_commit != "-" and _HEX_SHA_RE.fullmatch(raw_commit):
            try:
                commit_sha = normalize_commit_sha(raw_commit, repo_dir=workspace_root)
            except StateValidationError:
                commit_sha = raw_commit.lower()

    return tid, TicketState(
        file=md_path.name,
        title=title,
        blockers=blockers,
        seam=seam,
        status=status,
        commitSha=commit_sha,
    )


def _read_spec_title(feature_dir: Path, fallback: str) -> str:
    spec_path = feature_dir / "spec.md"
    if not spec_path.is_file():
        return fallback
    try:
        for line in spec_path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^#\s+(?:Spec(?:\s+Delta)?:\s*)?(.+)$", line.strip())
            if m:
                return m.group(1).strip()
    except OSError:
        pass
    return fallback


def _detect_branch(workspace_root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(workspace_root),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0:
            br = proc.stdout.strip()
            if br and br != "HEAD":
                return br
    except (OSError, subprocess.SubprocessError):
        pass
    return "main"


def _bootstrap_feature_state(feature_dir: Path, workspace_root: Path) -> FeatureState:
    issues_dir = feature_dir / "issues"
    if issues_dir.is_symlink():
        raise PathConfinementError(f"Symlinked issues directory rejected: '{issues_dir}'")
    if not issues_dir.is_dir():
        raise FileNotFoundError(
            f"State file not found and no issues/ directory exists in '{feature_dir}'"
        )
    confined_issues = resolve_confined_path(
        feature_dir, issues_dir, must_exist=True, allow_equal=False, check_readable=True
    )

    tickets: dict[str, TicketState] = {}
    for md_path in sorted(confined_issues.glob("*.md")):
        if md_path.name.lower() in _NON_TICKET_FILES:
            continue
        if md_path.is_symlink():
            raise PathConfinementError(f"Symlinked ticket file rejected: '{md_path}'")
        if not md_path.is_file():
            continue
        confined_md = resolve_confined_path(
            confined_issues, md_path, must_exist=True, allow_equal=False, check_readable=True
        )
        tid, t_state = _parse_bootstrap_ticket(confined_md, workspace_root)
        tickets[tid] = t_state

    if not tickets:
        raise ScaffoldEmptyError(
            f"[ERR-SCAFFOLD-EMPTY] No ticket files found in '{issues_dir}'."
        )

    total = len(tickets)
    resolved_count = sum(1 for t in tickets.values() if t.status.lower() == "resolved")
    all_resolved = total > 0 and resolved_count == total
    slug = feature_dir.name
    title = _read_spec_title(feature_dir, fallback=slug.replace("-", " ").title())
    now = _utc_now_iso()
    reviewed = [
        t.commitSha
        for t in tickets.values()
        if t.commitSha is not None
    ]

    state = FeatureState(
        schemaVersion=2,
        feature=slug,
        title=title,
        mission=f"Deliver {title}.",
        branch=_detect_branch(workspace_root),
        createdAt=now,
        updatedAt=now,
        activePhase="code-review" if all_resolved else "implementation",
        phases={
            "1": PhaseState(status="✅ completed", deliverable="`GLOSSARY.md`, `docs/adr/`"),
            "2": PhaseState(status="✅ completed", deliverable=f"`.scratch/{slug}/spec.md`"),
            "3": PhaseState(status="✅ completed", deliverable=f"`.scratch/{slug}/issues/*.md`"),
            "4": PhaseState(
                status=(
                    f"✅ completed ({resolved_count}/{total} resolved)"
                    if all_resolved
                    else f"🟡 in-progress ({resolved_count}/{total} resolved)"
                ),
                deliverable="Verified Commits on HEAD",
            ),
            "5": PhaseState(
                status="⏳ ready-for-review" if all_resolved else "⬜ pending",
                deliverable=f"`.scratch/{slug}/code-review.md`",
            ),
            "6": PhaseState(status="⬜ pending", deliverable=f"`.scratch/{slug}/security-audit.md`"),
            "7": PhaseState(status="⬜ pending", deliverable="Draft PR & Spec Reconciliation"),
        },
        tickets=tickets,
        reviewedCommits=list(dict.fromkeys(reviewed)),
    )
    save_state(feature_dir, state)
    return state


def _load_or_bootstrap_state(feature_dir: Path, workspace_root: Path) -> FeatureState:
    try:
        return load_state(feature_dir)
    except FileNotFoundError:
        return _bootstrap_feature_state(feature_dir, workspace_root)


def _resolve_feature_context(
    *,
    root: str | None = None,
    feature: str | None = None,
    feature_dir: str | None = None,
    tracker_dir: str | None = None,
) -> tuple[Path, Path]:
    workspace_root = resolve_workspace_root(root)
    resolved_feat = resolve_feature_dir(
        workspace_root,
        feature=feature,
        feature_dir=feature_dir,
        tracker_dir=tracker_dir,
    )
    return workspace_root, resolved_feat


def _is_resolved_status(status: str) -> bool:
    return status.strip().lower() in ("resolved", "closed", "completed", "done")


def _normalize_ticket_key(state: FeatureState, raw_ref: str) -> str:
    cleaned = raw_ref.strip()
    if cleaned.lower().startswith("ticket-"):
        cleaned = cleaned[7:]
    elif cleaned.lower().startswith("issue-"):
        cleaned = cleaned[6:]
    cleaned = cleaned.lstrip("#").strip()
    if cleaned.endswith(".md"):
        m = _TICKET_STEM_RE.match(Path(cleaned).stem)
        if m:
            cleaned = m.group(1)
        else:
            cleaned = Path(cleaned).stem
    if cleaned.isdigit():
        cleaned = f"{int(cleaned):02d}"
    if cleaned in state.tickets:
        return cleaned
    for tid, t_obj in state.tickets.items():
        if t_obj.file == raw_ref.strip() or Path(t_obj.file).stem == raw_ref.strip():
            return tid
    return cleaned


def _validate_flag_exclusivity(auto: bool, step: bool) -> tuple[bool, str]:
    if auto and step:
        return (
            False,
            "🛑 [ERR-CHECK-01] Mutually exclusive flags: '--auto' (full lifecycle cruise control) "
            "and '--step' (single-ticket pause) cannot be used together. "
            "Select either '--auto' for automated progression or '--step' for single-ticket step execution.",
        )
    if auto:
        return True, "🚀 [CHECK-02] Autonomous advancement mode (--auto) active."
    if step:
        return True, "🛑 [CHECK-03] Single-step execution mode (--step) active."
    return True, "Default sequential execution mode active."


def _format_sanitized_resolve_output(
    *,
    tid: str,
    commit_sha: str,
    already_resolved: bool,
    task_graph_path: Path,
) -> str:
    if already_resolved:
        return (
            f"ℹ️ Ticket '{tid}' is already resolved with commit {commit_sha}.\n"
            f"Task graph synchronized at {task_graph_path}.\n"
            "Return to the Command Center to report completion and conclude your turn with Recommend-and-Stop."
        )
    return (
        f"✅ Ticket '{tid}' resolved (commit: {commit_sha}).\n"
        f"Task graph synchronized at {task_graph_path}.\n"
        "Return to the Command Center to report completion and conclude your turn with Recommend-and-Stop."
    )


def _cmd_claim(args: argparse.Namespace) -> int:
    ticket_id: str = str(getattr(args, "ticket_id", "") or "").strip()
    if not ticket_id:
        sys.stderr.write("Error: <ticket-id> is required for 'claim'.\n")
        return 2

    workspace_root, feature_dir = _resolve_feature_context(
        root=args.root,
        feature=args.feature,
        feature_dir=args.feature_dir,
        tracker_dir=args.tracker_dir,
    )
    _load_or_bootstrap_state(feature_dir, workspace_root)

    if getattr(args, "unclaim", False):
        state = unclaim_ticket(feature_dir, ticket_id)
        tg_path = write_task_graph(feature_dir, state=state)
        norm_tid = _normalize_ticket_key(state, ticket_id)
        sys.stdout.write(
            f"✅ Ticket '{norm_tid}' unclaimed and reset to 'ready-for-agent'.\n"
            f"Task graph synchronized at {tg_path}.\n"
        )
        return 0

    claimed_by = str(getattr(args, "claimed_by", "") or "worker").strip() or "worker"
    state = claim_ticket(feature_dir, ticket_id, claimed_by=claimed_by)
    tg_path = write_task_graph(feature_dir, state=state)
    norm_tid = _normalize_ticket_key(state, ticket_id)
    sys.stdout.write(
        f"✅ Ticket '{norm_tid}' claimed (status: 'in-progress').\n"
        f"Task graph synchronized at {tg_path}.\n"
    )
    return 0


def _normalize_render_targets(
    target: object,
    feature_arg: str | None,
    feature_dir_arg: str | None,
    tracker_dir_arg: str | None,
) -> tuple[str | None, str | None, str | None]:
    if target and feature_arg is None and not feature_dir_arg and not tracker_dir_arg:
        t_str = str(target).strip()
        if "/" in t_str or "\\" in t_str or t_str.startswith("."):
            feature_dir_arg = t_str
        else:
            feature_arg = t_str

    if feature_dir_arg and not tracker_dir_arg:
        f_name = Path(feature_dir_arg).name
        if f_name == "issues":
            tracker_dir_arg = feature_dir_arg
            feature_dir_arg = None
        elif f_name == "state.json":
            feature_dir_arg = str(Path(feature_dir_arg).parent)

    return feature_arg, feature_dir_arg, tracker_dir_arg


def _cmd_render(args: argparse.Namespace) -> int:
    feature_arg, feature_dir_arg, tracker_dir_arg = _normalize_render_targets(
        getattr(args, "target", None),
        args.feature,
        args.feature_dir,
        args.tracker_dir,
    )

    workspace_root, feature_dir = _resolve_feature_context(
        root=args.root,
        feature=feature_arg,
        feature_dir=feature_dir_arg,
        tracker_dir=tracker_dir_arg,
    )
    state = _load_or_bootstrap_state(feature_dir, workspace_root)
    include_mermaid = bool(getattr(args, "mermaid", False))
    write_task_graph(feature_dir, state=state, include_mermaid=include_mermaid)
    rendered = render_task_graph(feature_dir, state=state, include_mermaid=include_mermaid)
    sys.stdout.write(rendered)
    if not rendered.endswith("\n"):
        sys.stdout.write("\n")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    workspace_root, feature_dir = _resolve_feature_context(
        root=args.root,
        feature=args.feature,
        feature_dir=args.feature_dir,
        tracker_dir=args.tracker_dir,
    )
    state = _load_or_bootstrap_state(feature_dir, workspace_root)

    sorted_tids = sorted(state.tickets.keys(), key=_ticket_sort_key)
    resolved_ids = [tid for tid in sorted_tids if _is_resolved_status(state.tickets[tid].status)]
    in_progress_ids = [
        tid
        for tid in sorted_tids
        if state.tickets[tid].status.strip().lower() in ("in-progress", "in_progress")
    ]
    dag_input: list[dict[str, object]] = [
        {
            "id": tid,
            "status": state.tickets[tid].status,
            "blockers": list(state.tickets[tid].blockers),
        }
        for tid in sorted_tids
    ]
    try:
        frontier = compute_active_frontier(dag_input, exclude_in_progress=False)
    except DagCycleError:
        frontier = []

    phases_summary: dict[str, dict[str, object]] = {
        k: {
            "status": p.status,
            "verdict": p.verdict,
            "fixLoopCount": p.fixLoopCount,
            "deliverable": p.deliverable,
        }
        for k, p in sorted(state.phases.items(), key=lambda kv: int(kv[0]))
    }

    payload: dict[str, object] = {
        "feature": state.feature,
        "title": state.title,
        "branch": state.branch,
        "featureDir": str(feature_dir),
        "workspaceRoot": str(workspace_root),
        "activePhase": state.activePhase,
        "progress": {
            "resolved": len(resolved_ids),
            "inProgress": len(in_progress_ids),
            "total": len(sorted_tids),
        },
        "frontier": frontier,
        "phases": phases_summary,
        "reviewedCommits": list(state.reviewedCommits),
    }

    if getattr(args, "json", False):
        sys.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        return 0

    frontier_str = ", ".join(frontier) if frontier else "none"
    lines = [
        f"Feature: {state.feature} ({state.title})",
        f"Branch: {state.branch}",
        f"Active Phase: {state.activePhase}",
        f"Progress: {len(resolved_ids)}/{len(sorted_tids)} resolved ({len(in_progress_ids)} in-progress)",
        f"Active Frontier: {frontier_str}",
    ]
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def _cmd_reconcile(args: argparse.Namespace) -> int:
    raw_items: list[str] = list(getattr(args, "tickets", []) or [])
    tracker_arg = args.tracker_dir
    feature_dir_arg = args.feature_dir

    ticket_ids: list[str] = []
    for item in raw_items:
        stripped = item.strip()
        if not stripped:
            continue
        if (
            not tracker_arg
            and not feature_dir_arg
            and ("/" in stripped or "\\" in stripped or ".scratch" in stripped or Path(stripped).is_dir())
        ):
            if Path(stripped).name == "issues" or "issues" in stripped:
                tracker_arg = stripped
            else:
                feature_dir_arg = stripped
        else:
            for tok in re.split(r"[\s,]+", stripped):
                clean_tok = tok.strip()
                if clean_tok:
                    ticket_ids.append(clean_tok)

    workspace_root, feature_dir = _resolve_feature_context(
        root=args.root,
        feature=args.feature,
        feature_dir=feature_dir_arg,
        tracker_dir=tracker_arg,
    )
    _load_or_bootstrap_state(feature_dir, workspace_root)
    summary = reconcile_feature(
        feature_dir,
        ticket_ids=ticket_ids if ticket_ids else None,
        repo_dir=workspace_root,
        base_branch=getattr(args, "base_branch", None),
        render=True,
    )

    frontier_str = ", ".join(summary.unblocked_frontier) if summary.unblocked_frontier else "none"
    rec_str = ", ".join(summary.reconciled_tickets) if summary.reconciled_tickets else "none"
    sys.stdout.write(
        f"✅ Reconciliation complete for '{summary.state.feature}'.\n"
        f"Reconciled: {rec_str} | Resolved total: {len(summary.resolved_ticket_ids)}/{len(summary.state.tickets)} | "
        f"Frontier: {frontier_str}\n"
    )
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    phase_arg: str = str(getattr(args, "phase", "") or "").strip()
    verdict_arg: str = str(getattr(args, "verdict", "") or "").strip()
    is_start = bool(getattr(args, "start", False))

    if not phase_arg:
        sys.stderr.write("Error: <phase> is required for 'report'.\n")
        return 2

    try:
        _normalize_eval_phase(phase_arg)
    except StateValidationError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2

    if not is_start:
        if not verdict_arg:
            sys.stderr.write("Error: Both <phase> and <verdict> ('PASS' or 'FAIL') are required.\n")
            return 2
        if verdict_arg.upper() not in ("PASS", "FAIL"):
            sys.stderr.write(
                f"Error: Invalid verdict {verdict_arg!r}. Permitted verdicts: 'PASS', 'FAIL'.\n"
            )
            return 2

    workspace_root, feature_dir = _resolve_feature_context(
        root=args.root,
        feature=args.feature,
        feature_dir=args.feature_dir,
        tracker_dir=args.tracker_dir,
    )
    _load_or_bootstrap_state(feature_dir, workspace_root)

    if is_start:
        res = start_phase(
            feature_dir,
            phase_arg,
            active_phase=getattr(args, "active_phase", None),
            repo_dir=workspace_root,
            render=True,
        )
        sys.stdout.write(res.message + "\n")
        return 0

    res = report_phase(
        feature_dir,
        phase_arg,
        verdict_arg,
        summary=str(getattr(args, "summary", "") or ""),
        findings=str(getattr(args, "findings", "") or ""),
        axis_standards=str(getattr(args, "axis_standards", "") or ""),
        axis_spec=str(getattr(args, "axis_spec", "") or ""),
        critical_findings=getattr(args, "critical_findings", None),
        high_findings=getattr(args, "high_findings", None),
        commits=str(getattr(args, "commits", "") or ""),
        deliverable=getattr(args, "deliverable", None),
        active_phase=getattr(args, "active_phase", None),
        remediated=bool(getattr(args, "remediated", False)),
        commit_sha=str(getattr(args, "commit_sha", "") or ""),
        bypassed=bool(getattr(args, "bypassed", False)),
        bypass_reason=str(getattr(args, "bypass_reason", "") or ""),
        repo_dir=workspace_root,
        render=True,
    )
    sys.stdout.write(res.payload + "\n\n" + res.message + "\n")
    return 0


def _phase_completed(state: FeatureState, key: str) -> bool:
    p = state.phases.get(key)
    if p is None:
        return False
    st = p.status.lower()
    return (
        "✅" in p.status
        or "completed" in st
        or "bypassed" in st
        or "⏭️" in p.status
        or (p.verdict or "").strip().upper() == "PASS"
    )


def _cmd_validate_phase_prerequisites(args: argparse.Namespace, raw_phase: str) -> int:
    if is_legacy_retro_phase(raw_phase):
        sys.stderr.write(
            "Error: /retro is an on-demand Engineering Operation outside task-graph.md. "
            "Permitted phases: 'code-review', 'security-audit', 'pr'.\n"
        )
        return 2
    clean = raw_phase.strip().lstrip("/").strip().lower().replace("_", "-") or "security-audit"

    workspace_root, feature_dir = _resolve_feature_context(
        root=args.root,
        feature=args.feature,
        feature_dir=args.feature_dir,
        tracker_dir=args.tracker_dir,
    )
    state = _load_or_bootstrap_state(feature_dir, workspace_root)

    p4_ok = bool(state.tickets) and all(_is_resolved_status(t.status) for t in state.tickets.values())
    p5_ok = _phase_completed(state, "5")
    p6_ok = _phase_completed(state, "6")

    missing: list[str] = []
    if clean in ("code-review", "review"):
        if not p4_ok:
            missing.append("Phase 4: Implementation Swarm")
    elif clean in ("security-audit", "security", "audit"):
        if not p4_ok:
            missing.append("Phase 4: Implementation Swarm")
        if not p5_ok:
            missing.append("Phase 5: Two-Axis Code Review")
    elif clean in ("pr", "pull-request", "ship"):
        if not p4_ok:
            missing.append("Phase 4: Implementation Swarm")
        if not p5_ok:
            missing.append("Phase 5: Two-Axis Code Review")
        if not p6_ok:
            missing.append("Phase 6: Semantic Security Audit")
    else:
        sys.stderr.write(
            f"Error: Unknown evaluation phase {raw_phase!r}. "
            "Permitted phases: 'code-review', 'security-audit', 'pr'.\n"
        )
        return 2

    if missing:
        sys.stderr.write(
            f"❌ [ERR-EXCL-02] Prerequisite phase clearance missing for '/{clean}': "
            f"Prior phase completion ({', '.join(missing)}) not recorded. "
            "Out-of-sequence invocation blocked. Return to Command Center.\n"
        )
        return 1

    sys.stdout.write(f"✅ Prerequisite phase clearance verified for '/{clean}'.\n")
    return 0


def _cmd_validate_concurrency(args: argparse.Namespace, target_ref: str) -> int:
    if not target_ref.strip():
        sys.stderr.write("Error: <ticket-id> is required for --validate-concurrency.\n")
        return 2

    workspace_root, feature_dir = _resolve_feature_context(
        root=args.root,
        feature=args.feature,
        feature_dir=args.feature_dir,
        tracker_dir=args.tracker_dir,
    )
    state = _load_or_bootstrap_state(feature_dir, workspace_root)
    tid = _normalize_ticket_key(state, target_ref)
    ticket = state.tickets.get(tid)
    if ticket is None:
        sys.stderr.write(f"Error: Ticket '{tid}' not found in '{feature_dir}'.\n")
        return 1

    cur = ticket.status.strip().lower()
    if cur in ("in-progress", "in_progress"):
        spawn_token = feature_dir / f".spawn_claim_{tid}"
        if spawn_token.is_file():
            try:
                spawn_token.unlink(missing_ok=True)
            except OSError:
                pass
            sys.stdout.write(
                f"✅ Ticket '{tid}' claimed by Command Center tab spawner. Worker execution authorized.\n"
            )
            return 0
        sys.stderr.write(
            f"⚠️ [ERR-EXCL-03] Concurrency Advisory: Ticket '{tid}' is already 'in-progress'. "
            "Return to the Command Center or run './scripts/claim-ticket.sh "
            f"{tid} --unclaim'.\n"
        )
        return 1

    if _is_resolved_status(cur):
        sys.stderr.write(
            f"⚠️ [ERR-EXCL-03] Concurrency Advisory: Ticket '{tid}' is already 'resolved'. "
            "Return to the Command Center to refresh the active frontier.\n"
        )
        return 1

    sys.stdout.write(f"✅ Ticket '{tid}' is available for implementation (status: '{ticket.status}').\n")
    return 0


def _cmd_resolve(args: argparse.Namespace) -> int:
    is_valid_flags, flag_diag = _validate_flag_exclusivity(
        bool(getattr(args, "auto", False)),
        bool(getattr(args, "step", False)),
    )
    if not is_valid_flags:
        sys.stderr.write(flag_diag + "\n")
        return 1

    if getattr(args, "validate_flags_only", False):
        sys.stdout.write(flag_diag + "\n")
        return 0

    if getattr(args, "claim", False):
        return _cmd_claim(args)
    if getattr(args, "unclaim", False):
        args.unclaim = True
        return _cmd_claim(args)

    if getattr(args, "render_dashboard", False) or getattr(args, "recover_dashboard", False):
        render_ns = argparse.Namespace(
            target=getattr(args, "ticket_id", None) or None,
            root=args.root,
            feature=args.feature,
            feature_dir=args.feature_dir,
            tracker_dir=args.tracker_dir,
            mermaid=bool(getattr(args, "mermaid", False)),
        )
        return _cmd_render(render_ns)

    if getattr(args, "reconcile", False) or getattr(args, "batch", False):
        rec_items: list[str] = []
        if getattr(args, "ticket_id", ""):
            rec_items.append(str(args.ticket_id))
        sha_cand = str(getattr(args, "commit_sha", "") or "").strip()
        if sha_cand:
            is_ticket_or_path = bool(
                getattr(args, "extra_tickets", [])
                or "/" in sha_cand
                or "\\" in sha_cand
                or "," in sha_cand
                or ".scratch" in sha_cand
                or re.match(
                    r"^(?:ticket-|issue-|#)?[0-9]{1,3}(?:[-_.].*)?$",
                    sha_cand,
                    re.IGNORECASE,
                )
            )
            if is_ticket_or_path:
                rec_items.append(sha_cand)
        rec_items.extend(str(x) for x in (getattr(args, "extra_tickets", []) or []))
        rec_ns = argparse.Namespace(
            tickets=rec_items,
            root=args.root,
            feature=args.feature,
            feature_dir=args.feature_dir,
            tracker_dir=args.tracker_dir,
            base_branch=getattr(args, "base_branch", None),
        )
        return _cmd_reconcile(rec_ns)

    if getattr(args, "check_dag_only", False):
        workspace_root, feature_dir = _resolve_feature_context(
            root=args.root,
            feature=args.feature,
            feature_dir=args.feature_dir,
            tracker_dir=args.tracker_dir,
        )
        state = _load_or_bootstrap_state(feature_dir, workspace_root)
        all_done = bool(state.tickets) and all(
            _is_resolved_status(t.status) for t in state.tickets.values()
        )
        sys.stdout.write(
            f"DAG Status: {'all_resolved' if all_done else 'unresolved_tickets_remain'}\n"
        )
        return 0 if all_done else 1

    if getattr(args, "validate_phase", None) is not None:
        raw_phase = str(args.validate_phase or getattr(args, "ticket_id", "") or "security-audit")
        return _cmd_validate_phase_prerequisites(args, raw_phase)

    if getattr(args, "validate_concurrency", None) is not None:
        target_ref = str(args.validate_concurrency or getattr(args, "ticket_id", "") or "")
        return _cmd_validate_concurrency(args, target_ref)

    ticket_id = str(getattr(args, "ticket_id", "") or "").strip()
    commit_sha = str(getattr(args, "commit_sha", "") or "").strip()
    if not ticket_id or not commit_sha:
        sys.stderr.write(
            "Error: Both <ticket-id> and <commit-sha> are required arguments.\n"
            "Usage: agy-matt resolve <ticket-id> <commit-sha> [OPTIONS]\n"
        )
        return 2

    workspace_root, feature_dir = _resolve_feature_context(
        root=args.root,
        feature=args.feature,
        feature_dir=args.feature_dir,
        tracker_dir=args.tracker_dir,
    )
    prior_state = _load_or_bootstrap_state(feature_dir, workspace_root)
    norm_tid = _normalize_ticket_key(prior_state, ticket_id)
    prior_ticket = prior_state.tickets.get(norm_tid)
    already_resolved = prior_ticket is not None and _is_resolved_status(prior_ticket.status)

    stage_arg = getattr(args, "stage", None)
    updated_state = resolve_ticket(
        feature_dir,
        ticket_id,
        commit_sha,
        repo_dir=workspace_root,
        stage=stage_arg,
    )
    tg_path = write_task_graph(feature_dir, state=updated_state)
    resolved_sha = updated_state.tickets[norm_tid].commitSha or commit_sha
    sys.stdout.write(
        _format_sanitized_resolve_output(
            tid=norm_tid,
            commit_sha=resolved_sha,
            already_resolved=already_resolved,
            task_graph_path=tg_path,
        )
        + "\n"
    )
    return 0


def _load_plugin_internal_module(module_filename: str, module_alias: str) -> ModuleType:
    """
    Load an internal plugin Python file strictly from PLUGIN_ROOT/scripts/internal/
    while isolating sys.path and purging any consumer-shadowed `scripts` modules.
    """
    bootstrap_plugin_runtime()
    plugin_root_str = str(PLUGIN_ROOT)
    if not sys.path or sys.path[0] != plugin_root_str:
        if plugin_root_str in sys.path:
            sys.path.remove(plugin_root_str)
        sys.path.insert(0, plugin_root_str)

    # Pin `scripts` and `scripts.internal` package namespaces strictly to PLUGIN_ROOT
    # so a consumer repo's `scripts/__init__.py` can never shadow plugin internals,
    # without evicting already-pinned plugin modules in the same Python process.
    expected_scripts_dir = str((PLUGIN_ROOT / "scripts").resolve())
    expected_internal_dir = str((PLUGIN_ROOT / "scripts" / "internal").resolve())
    existing_scripts = sys.modules.get("scripts")
    existing_internal = sys.modules.get("scripts.internal")
    scripts_paths = [
        str(Path(p).resolve())
        for p in (getattr(existing_scripts, "__path__", None) or [])
    ]
    internal_paths = [
        str(Path(p).resolve())
        for p in (getattr(existing_internal, "__path__", None) or [])
    ]
    scripts_pinned = existing_scripts is not None and expected_scripts_dir in scripts_paths
    internal_pinned = existing_internal is None or expected_internal_dir in internal_paths
    if not (scripts_pinned and internal_pinned):
        for mod_name in list(sys.modules):
            if mod_name == "scripts" or mod_name.startswith("scripts.internal"):
                sys.modules.pop(mod_name, None)

        scripts_pkg = ModuleType("scripts")
        scripts_pkg.__path__ = [str(PLUGIN_ROOT / "scripts")]
        scripts_pkg.__package__ = "scripts"
        sys.modules["scripts"] = scripts_pkg

        internal_pkg = ModuleType("scripts.internal")
        internal_pkg.__path__ = [str(PLUGIN_ROOT / "scripts" / "internal")]
        internal_pkg.__package__ = "scripts.internal"
        internal_init = PLUGIN_ROOT / "scripts" / "internal" / "__init__.py"
        if internal_init.is_file():
            internal_pkg.__file__ = str(internal_init)
        sys.modules["scripts.internal"] = internal_pkg

    target_path = resolve_confined_path(
        PLUGIN_ROOT,
        Path("scripts") / "internal" / module_filename,
        must_exist=True,
        check_readable=True,
    )
    spec = importlib.util.spec_from_file_location(module_alias, target_path)
    if spec is None or spec.loader is None:
        raise StatePersistenceError(f"Unable to load plugin internal module '{target_path}'")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_alias] = module
    spec.loader.exec_module(module)
    return module


def _cmd_update(args: argparse.Namespace) -> int:
    config = UpdateConfig(
        root=getattr(args, "root", None),
        repo=str(getattr(args, "repo", DEFAULT_REPO)),
        branch=str(getattr(args, "branch", DEFAULT_BRANCH)),
        base_url=str(getattr(args, "base_url", DEFAULT_BASE_URL)),
        release_url=getattr(args, "release_url", None),
        branch_url=getattr(args, "branch_url", None),
        dry_run=bool(getattr(args, "dry_run", False)),
        json_output=bool(getattr(args, "json_output", False)),
    )
    result = run_self_update(config)
    if config.json_output:
        sys.stdout.write(json.dumps(result.to_dict(), indent=2) + "\n")
    else:
        mode_label = "Dry-run validated" if result.dry_run else "Updated"
        sys.stdout.write(
            f"{mode_label} agy-matt plugin bundle:\n"
            f"  Target:    {result.plugin_target}\n"
            f"  Strategy:  {result.strategy}\n"
            f"  Version:   {result.version or 'unknown'}\n"
            f"  Assets:    {result.asset_count}/{result.asset_count} canonical runtime assets "
            f"({result.skills_count} Skills, {result.agents_count} Subagents, {result.rules_count} Rules)\n"
        )
        if result.migrated_symlink:
            sys.stdout.write("  Migration: Replaced legacy symlink with standalone physical directory\n")
        sys.stdout.write(f"  Status:    {'DRY_RUN_SUCCESS' if result.dry_run else 'SUCCESS'}\n")
    return 0


def _run_spec(argv: Sequence[str]) -> int:
    mod = _load_plugin_internal_module("verify_spec.py", "agy_matt._internal_verify_spec")
    entry: object = getattr(mod, "main", None)
    if not callable(entry):
        sys.stderr.write("Error: verify_spec.py missing main() entrypoint.\n")
        return 1
    result: object = entry(list(argv))
    return int(result) if isinstance(result, int) else 0


def _run_spawn(argv: Sequence[str]) -> int:
    mod = _load_plugin_internal_module("implement_spawn.py", "agy_matt._internal_implement_spawn")
    entry: object = getattr(mod, "main", None)
    if not callable(entry):
        sys.stderr.write("Error: implement_spawn.py missing main() entrypoint.\n")
        return 1
    result: object = entry(list(argv))
    return int(result) if isinstance(result, int) else 0


def _add_legacy_suppressed_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--app-data-dir", dest="app_data_dir", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--client-path", dest="client_path", default="", help=argparse.SUPPRESS)
    parser.add_argument("--timeout", type=float, default=None, help=argparse.SUPPRESS)
    parser.add_argument(
        "--current-conversation-id",
        dest="current_conversation_id",
        default=None,
        help=argparse.SUPPRESS,
    )


def _add_workspace_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", default=None, help="Consumer or repository workspace root")
    parser.add_argument(
        "--feature",
        "--feature-slug",
        dest="feature",
        default=None,
        help="Active feature slug under .scratch/",
    )
    parser.add_argument(
        "--feature-dir",
        dest="feature_dir",
        default=None,
        help="Explicit path to .scratch/<feature-slug> directory",
    )
    parser.add_argument(
        "--tracker-dir",
        dest="tracker_dir",
        default=None,
        help="Explicit path to feature issues directory",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agy-matt",
        description="Unified Plugin CLI for agy-matt JSON-First State Engine & Orchestration.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Canonical subcommand")

    p_claim = subparsers.add_parser("claim", help="Atomically claim or unclaim a ticket")
    p_claim.add_argument("ticket_id", nargs="?", default="", help="Ticket identifier (e.g. 01)")
    p_claim.add_argument("--unclaim", "--reset", dest="unclaim", action="store_true", help="Release claim")
    p_claim.add_argument("--claimed-by", dest="claimed_by", default="worker", help="Claimant identifier")
    p_claim.add_argument("--branch", default="", help="Active git branch")
    _add_workspace_flags(p_claim)

    p_resolve = subparsers.add_parser("resolve", help="Atomically resolve a ticket with verified commit SHA")
    p_resolve.add_argument("ticket_id", nargs="?", default="", help="Ticket identifier (e.g. 01)")
    p_resolve.add_argument("commit_sha", nargs="?", default="", help="Commit SHA or ref")
    p_resolve.add_argument("extra_tickets", nargs="*", default=[], help="Extra ticket IDs for batch reconcile")
    p_resolve.add_argument("--summary", default="", help="Optional summary")
    p_resolve.add_argument("--branch", default="", help="Active git branch")
    p_resolve.add_argument("--stage", default=None, help="Optional stage tag")
    p_resolve.add_argument("--auto", action="store_true", help="Autonomous progression mode")
    p_resolve.add_argument("--step", action="store_true", help="Single-step progression mode")
    p_resolve.add_argument("--lean", "--lean-summary", dest="lean_summary", action="store_true", help=argparse.SUPPRESS)
    p_resolve.add_argument("--stream", "--lean-stream", dest="lean_stream", action="store_true", help=argparse.SUPPRESS)
    p_resolve.add_argument("--emit-briefs", dest="emit_briefs", action="store_true", help=argparse.SUPPRESS)
    p_resolve.add_argument("--command-center-conv-id", "--cc-conv-id", dest="cc_conv_id", default=None, help=argparse.SUPPRESS)
    p_resolve.add_argument("--claim", action="store_true", help="Claim ticket")
    p_resolve.add_argument("--unclaim", "--reset", dest="unclaim", action="store_true", help="Unclaim ticket")
    p_resolve.add_argument("--reconcile", action="store_true", help="Reconcile tickets against Git HEAD")
    p_resolve.add_argument("--batch", action="store_true", help="Batch reconciliation")
    p_resolve.add_argument("--base-branch", dest="base_branch", default=None, help="Base branch for git log scope")
    p_resolve.add_argument("--dashboard", "--render-dashboard", dest="render_dashboard", action="store_true", help="Render task-graph.md")
    p_resolve.add_argument("--recover-dashboard", "--heal-dashboard", dest="recover_dashboard", action="store_true", help="Regenerate task-graph.md")
    p_resolve.add_argument("--mermaid", action="store_true", help="Include Mermaid DAG")
    p_resolve.add_argument("--check-dag-only", dest="check_dag_only", action="store_true", help="Check if all tickets are resolved")
    p_resolve.add_argument("--validate-flags-only", dest="validate_flags_only", action="store_true", help="Validate flag exclusivity")
    p_resolve.add_argument(
        "--validate-phase-prerequisites",
        "--check-phase",
        dest="validate_phase",
        nargs="?",
        const="security-audit",
        default=None,
        help="Validate evaluation phase prerequisites",
    )
    p_resolve.add_argument(
        "--validate-concurrency",
        "--check-concurrency",
        dest="validate_concurrency",
        nargs="?",
        const="",
        default=None,
        help="Validate ticket concurrency status",
    )
    p_resolve.add_argument("--artifact-path", dest="artifact_path", default=None, help=argparse.SUPPRESS)
    _add_legacy_suppressed_flags(p_resolve)
    _add_workspace_flags(p_resolve)

    p_report = subparsers.add_parser("report", help="Report evaluation phase start or PASS/FAIL verdict")
    p_report.add_argument("phase", nargs="?", default="", help="Evaluation phase (code-review, security-audit, pr)")
    p_report.add_argument("verdict", nargs="?", default="", help="Evaluation verdict (PASS or FAIL)")
    p_report.add_argument("--start", action="store_true", help="Claim phase start and transition to in-progress")
    p_report.add_argument("--summary", default="", help="Summary of evaluation outcome")
    p_report.add_argument("--findings", default="", help="Detailed findings")
    p_report.add_argument("--axis-standards", dest="axis_standards", default="", help="Standards axis verdict")
    p_report.add_argument("--axis-spec", dest="axis_spec", default="", help="Spec axis verdict")
    p_report.add_argument("--critical-findings", dest="critical_findings", type=int, default=None, help="Critical finding count")
    p_report.add_argument("--high-findings", dest="high_findings", type=int, default=None, help="High finding count")
    p_report.add_argument("--commits", default="", help="Reviewed commit SHA(s)")
    p_report.add_argument("--deliverable", default=None, help="Explicit phase deliverable path")
    p_report.add_argument("--branch", default="", help="Active git branch")
    p_report.add_argument("--active-phase", dest="active_phase", default=None, help="Explicit activePhase override")
    p_report.add_argument("--remediated", action="store_true", help="Record remediation completion")
    p_report.add_argument("--commit-sha", dest="commit_sha", default="", help="Remediation commit SHA")
    p_report.add_argument("--bypassed", action="store_true", help="Record bypassed phase status")
    p_report.add_argument("--bypass-reason", dest="bypass_reason", default="", help="Reason for bypass")
    _add_legacy_suppressed_flags(p_report)
    _add_workspace_flags(p_report)

    p_render = subparsers.add_parser("render", help="Render task-graph.md unidirectionally from state.json")
    p_render.add_argument("target", nargs="?", default=None, help="Optional feature slug or directory")
    p_render.add_argument("--mermaid", action="store_true", help="Include Mermaid dependency DAG")
    p_render.add_argument("--lean", action="store_true", help=argparse.SUPPRESS)
    _add_workspace_flags(p_render)

    p_reconcile = subparsers.add_parser("reconcile", help="Reconcile ticket states against Git commit history")
    p_reconcile.add_argument("tickets", nargs="*", default=[], help="Optional ticket IDs or feature/tracker directory")
    p_reconcile.add_argument("--base-branch", dest="base_branch", default=None, help="Base branch for git log scope")
    p_reconcile.add_argument("--branch", default="", help=argparse.SUPPRESS)
    p_reconcile.add_argument("--batch", action="store_true", help=argparse.SUPPRESS)
    p_reconcile.add_argument("--emit-briefs", action="store_true", help=argparse.SUPPRESS)
    p_reconcile.add_argument("--lean", action="store_true", help=argparse.SUPPRESS)
    p_reconcile.add_argument("--stream", action="store_true", help=argparse.SUPPRESS)
    _add_workspace_flags(p_reconcile)

    p_status = subparsers.add_parser("status", help="Display active phase, progress, and frontier state")
    p_status.add_argument("--json", action="store_true", help="Emit machine-readable JSON status")
    _add_workspace_flags(p_status)

    p_update = subparsers.add_parser("update", help="Atomically update workspace plugin bundle from GitHub")
    p_update.add_argument("--root", default=None, help="Consumer or repository workspace root")
    p_update.add_argument("--branch", default=DEFAULT_BRANCH, help=f"GitHub branch for archive fallback (default: {DEFAULT_BRANCH})")
    p_update.add_argument("--repo", default=DEFAULT_REPO, help=f"GitHub repository owner/name (default: {DEFAULT_REPO})")
    p_update.add_argument("--base-url", dest="base_url", default=DEFAULT_BASE_URL, help=f"Base GitHub URL (default: {DEFAULT_BASE_URL})")
    p_update.add_argument("--release-url", dest="release_url", default=None, help="Direct override URL for release tarball")
    p_update.add_argument("--branch-url", dest="branch_url", default=None, help="Direct override URL for branch archive")
    p_update.add_argument("--dry-run", dest="dry_run", action="store_true", help="Stage and validate bundle without modifying target")
    p_update.add_argument("--json", dest="json_output", action="store_true", help="Emit machine-readable JSON output")

    # Dispatched directly in main() before argparse; registered here for --help.
    subparsers.add_parser("spec", add_help=False, help="Run living specification validator & delta reconciler")
    p_spawn = subparsers.add_parser("spawn", add_help=False, help="Run multi-wave Command Center tab spawner")
    p_spawn.add_argument("tickets", nargs="*", default=[], help="Target ticket IDs")
    p_spawn.add_argument("--frontier", action="store_true", help="Spawn unblocked frontier tickets")
    p_spawn.add_argument("--limit", "--batch-size", dest="limit", type=int, default=None, help="Limit frontier batch size")
    p_spawn.add_argument("--force", action="store_true", help="Override concurrency ceiling (>5 tabs)")
    p_spawn.add_argument("--allow-shared-tree", dest="allow_shared_tree", action="store_true", help="Opt in to spawning >1 concurrent worker tabs on a shared working tree")
    p_spawn.add_argument("--single-wave", dest="single_wave", action="store_true", help="Exit after first spawned wave resolves")
    p_spawn.add_argument("--auto", action="store_true", help="Enable autonomous reactive auto-chaining")
    p_spawn.add_argument("--native-watch", dest="native_watch", action="store_true", help="Run in-process multi-wave watch loop")
    p_spawn.add_argument("--stall-timeout", dest="stall_timeout", type=int, default=600, help="Worker stall timeout in seconds (default: 600)")
    _add_workspace_flags(p_spawn)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Primary CLI entrypoint for scripts/agy-matt."""
    bootstrap_plugin_runtime()
    arg_list = list(sys.argv[1:] if argv is None else argv)

    if not arg_list:
        build_parser().print_help(sys.stderr)
        return 2

    if arg_list[0] == "spec":
        try:
            return _run_spec(arg_list[1:])
        except SystemExit as exc:
            return exc.code if isinstance(exc.code, int) else 2
        except (StateError, OSError, ValueError) as exc:
            sys.stderr.write(f"Error: {exc}\n")
            return 1

    if arg_list[0] == "spawn":
        try:
            return _run_spawn(arg_list[1:])
        except SystemExit as exc:
            return exc.code if isinstance(exc.code, int) else 2
        except (StateError, OSError, ValueError) as exc:
            sys.stderr.write(f"Error: {exc}\n")
            return 1

    parser = build_parser()
    try:
        args = parser.parse_args(arg_list)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2

    cmd = str(getattr(args, "command", "") or "")
    try:
        if cmd == "claim":
            return _cmd_claim(args)
        if cmd == "resolve":
            return _cmd_resolve(args)
        if cmd == "report":
            return _cmd_report(args)
        if cmd == "render":
            return _cmd_render(args)
        if cmd == "reconcile":
            return _cmd_reconcile(args)
        if cmd == "status":
            return _cmd_status(args)
        if cmd == "update":
            return _cmd_update(args)
    except (StateValidationError, PathConfinementError, UpdateValidationError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2
    except (StateConflictError, StatePersistenceError, StateError, DagCycleError, UpdateError, FileNotFoundError, OSError, ValueError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    parser.print_help(sys.stderr)
    return 2
