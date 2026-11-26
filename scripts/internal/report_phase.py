#!/usr/bin/env python3
"""
scripts/internal/report_phase.py
Core execution engine for Dedicated Phase Reporting CLI and Strict PR Airgap.
Zero third-party dependencies; implements [REPT-01], [AIRGAP-01], [PRUNE-01], [SNTZ-02], [ERR-SNTZ-02], [PHASE-START-01], and [EDGE-REPT-LOCK].
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Optional, Sequence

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
    PLUGIN_SCRIPTS_DIR so consumer workspace `scripts/` directories cannot shadow plugin modules.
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
    scripts_paths = [str(Path(p).resolve()) for p in getattr(existing_scripts, "__path__", [])] if existing_scripts is not None else []
    internal_paths = [str(Path(p).resolve()) for p in getattr(existing_internal, "__path__", [])] if existing_internal is not None else []
    if (
        (existing_scripts is not None and (not scripts_paths or scripts_paths[0] != expected_scripts))
        or (existing_internal is not None and (not internal_paths or internal_paths[0] != expected_internal))
    ):
        for mod_name in list(sys.modules):
            if mod_name == "scripts" or mod_name.startswith("scripts.internal"):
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


_pin_plugin_scripts_namespace()

from agy_matt.renderer import ScaffoldEmptyError, write_task_graph as agy_write_task_graph
from agy_matt.state import (
    StateError,
    load_state as agy_load_state,
    normalize_commit_sha as agy_normalize_commit_sha,
    save_state as agy_save_state,
)

try:
    from scripts.internal.verify_integrity import ManifestValidator
except ImportError:
    from verify_integrity import ManifestValidator  # type: ignore[no-redef,import-not-found]


class PhaseReportResult(tuple[int, str]):
    """
    Structured outcome of report_phase_atomic.
    Subclasses 2-tuple (exit_code, message) for backward compatibility with tuple unpacking,
    while exposing structured attributes.
    """
    exit_code: int
    message: str
    dispatched: bool
    payload: str
    phase: str
    verdict: str

    def __new__(
        cls,
        exit_code: int,
        message: str,
        dispatched: bool = False,
        payload: str = "",
        phase: str = "",
        verdict: str = "",
    ) -> PhaseReportResult:
        inst = super().__new__(cls, (exit_code, message))
        inst.exit_code = exit_code
        inst.message = message
        inst.dispatched = dispatched
        inst.payload = payload
        inst.phase = phase
        inst.verdict = verdict
        return inst


def format_stop_turn_banner(phase: str, verdict: str) -> str:
    """
    [REPT-01] [SNTZ-02] Formats conspicuous STOP TURN banner directing the agent
    to return to the Command Center session to report the evaluation verdict and
    conclude turn immediately with Recommend-and-Stop.
    """
    border = "=" * 80
    return (
        f"{border}\n"
        f"🛑 STOP TURN: Phase evaluation complete.\n"
        f"Phase: {phase} | Verdict: {verdict}\n"
        f"Return to the Command Center (CC) session to report this result.\n"
        f"Do NOT generate prompts or commands for the next phase in this tab.\n"
        f"Conclude your turn immediately with Recommend-and-Stop.\n"
        f"{border}"
    )


def format_phase_signal(
    phase: str,
    verdict: str,
    summary: str = "",
    findings: str = "",
    axis_standards: str = "",
    axis_spec: str = "",
    critical_findings: int = 0,
    high_findings: int = 0,
    commits: str = "",
) -> str:
    """
    [REPT-01] Formats standardized summary payload for post-implementation evaluation phases.
    Produces CODE_REVIEW_RESULT or SECURITY_AUDIT_RESULT.
    """
    clean_phase = phase.lstrip("/").strip().lower()
    clean_verdict = verdict.strip().upper()
    clean_commits = " ".join(commits.strip().split()) if commits else ""

    if "security-audit" in clean_phase:
        f_text = findings.strip() or summary.strip() or ("none" if clean_verdict == "PASS" else "Security vulnerabilities detected")
        c_count = critical_findings if critical_findings is not None else (0 if clean_verdict == "PASS" else 1)
        h_count = high_findings if high_findings is not None else 0
        lines = [
            "SECURITY_AUDIT_RESULT",
            f"verdict: {clean_verdict}",
            f"critical_findings: {c_count}",
            f"high_findings: {h_count}",
            f"findings: {f_text}",
        ]
        if clean_commits:
            lines.append(f"commits_reviewed: {clean_commits}")
        return "\n".join(lines)
    elif clean_phase == "pr":
        f_text = findings.strip() or summary.strip() or ("none" if clean_verdict == "PASS" else "PR checks failed")
        lines = [
            "PR_RESULT",
            f"verdict: {clean_verdict}",
            f"findings: {f_text}",
        ]
        if clean_commits:
            lines.append(f"commits_reviewed: {clean_commits}")
        return "\n".join(lines)

    std_axis = axis_standards.strip().upper() or clean_verdict
    spec_axis = axis_spec.strip().upper() or clean_verdict
    f_text = findings.strip() or summary.strip() or ("none" if clean_verdict == "PASS" else "Review findings identified")
    lines = [
        "CODE_REVIEW_RESULT",
        f"verdict: {clean_verdict}",
        f"axis_standards: {std_axis}",
        f"axis_spec: {spec_axis}",
        f"findings: {f_text}",
    ]
    if clean_commits:
        lines.append(f"commits_reviewed: {clean_commits}")
    return "\n".join(lines)


def _discover_feature_dir(
    root_dir: Path | str | None = None,
    feature_dir: Path | str | None = None,
    feature_slug: str | None = None,
    validator: ManifestValidator | None = None,
) -> Path | None:
    """Discovers target feature directory containing session.json anchor."""
    v = validator or ManifestValidator()

    if feature_dir and str(feature_dir).strip():
        p = Path(feature_dir).resolve()
        if (p / "session.json").is_file():
            return p
        if p.name == "session.json" and p.is_file():
            return p.parent
        res = v._resolve_session_anchor_path(p, feature_slug=feature_slug)
        if res and res.is_file():
            return res.parent
        return p

    search_roots = []
    if root_dir and str(root_dir).strip():
        search_roots.append(Path(root_dir).resolve())
    cwd = Path.cwd().resolve()
    search_roots.append(cwd)
    if REPO_ROOT not in search_roots:
        search_roots.append(REPO_ROOT)

    for base in search_roots:
        scratch = base / ".scratch" if (base / ".scratch").is_dir() else (base if base.name == ".scratch" else None)
        if scratch and scratch.is_dir():
            anchors = sorted(scratch.glob("*/session.json"))
            if len(anchors) == 1:
                return anchors[0].parent
            if len(anchors) > 1:
                if feature_slug:
                    for a in anchors:
                        if a.parent.name == feature_slug:
                            return a.parent
                active_branch = v._detect_active_branch(base)
                if active_branch:
                    matched = [a.parent for a in anchors if a.parent.name in active_branch]
                    if len(matched) == 1:
                        return matched[0]
                return anchors[0].parent
        if base.parent.name == ".scratch" and (base / "session.json").is_file():
            return base

    return None


def _detect_git_lock(search_dir: Path | str | None) -> Path | None:
    """
    [ERR-REMED-03] [EDGE-PHASE-START-LOCK]
    Detects active .git/index.lock file in search_dir or ancestor git repository.
    Returns path to existing index.lock file if detected, or None.
    """
    if not search_dir:
        return None
    try:
        curr = Path(search_dir).resolve()
    except (OSError, RuntimeError):
        return None
    for p in [curr] + list(curr.parents):
        git_entry = p / ".git"
        if git_entry.is_file():
            try:
                gd_text = git_entry.read_text(encoding="utf-8").strip()
                if gd_text.startswith("gitdir:"):
                    gd_raw = gd_text.split(":", 1)[1].strip()
                    gd_path = Path(gd_raw)
                    if not gd_path.is_absolute():
                        gd_path = (p / gd_path).resolve()
                    cand = gd_path / "index.lock"
                    if cand.is_file():
                        return cand
            except (OSError, ValueError):
                pass
        elif git_entry.is_dir():
            cand = git_entry / "index.lock"
            if cand.is_file():
                return cand
    return None


def _find_active_git_lock(
    feat_dir: Path,
    root_dir: Optional[str | Path] = None,
) -> Optional[Path]:
    """
    [EDGE-PHASE-START-LOCK] [EDGE-REPT-LOCK]
    Resolves active Git lock across feature directory, root directory, and current working directory.
    """
    return (
        _detect_git_lock(feat_dir)
        or (_detect_git_lock(Path(root_dir)) if root_dir else None)
        or _detect_git_lock(Path.cwd())
    )


def _load_phase_statuses_from_state(
    resolved_feat_dir: Path,
) -> tuple[dict[str, str], dict[str, object]]:
    """
    [RECON-JSON-01] Read phase statuses strictly from state.json / session.json
    without ever scraping or reverse-parsing task-graph.md.
    """
    statuses: dict[str, str] = {}
    raw_anchor: dict[str, object] = {}

    session_file = resolved_feat_dir / "session.json"
    if session_file.is_file():
        try:
            loaded = json.loads(session_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                raw_anchor = loaded
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    state_file = resolved_feat_dir / "state.json"
    if state_file.is_file() or session_file.is_file():
        try:
            state = agy_load_state(resolved_feat_dir)
            phase_aliases = {
                "4": "implementation",
                "5": "code-review",
                "6": "security-audit",
                "7": "pr",
                "8": "retro",
            }
            for k, p_state in state.phases.items():
                statuses[k] = p_state.status
                if k in phase_aliases:
                    statuses[phase_aliases[k]] = p_state.status
        except (StateError, OSError, ValueError):
            pass

    overrides = raw_anchor.get("phaseOverrides") or {}
    if isinstance(overrides, dict):
        for ok, ov in overrides.items():
            ov_s = str(ov).strip()
            if ov_s:
                statuses[str(ok)] = ov_s

    return statuses, raw_anchor


def _sync_phase_state_and_dashboard(
    resolved_feat_dir: Path,
    *,
    active_phase: str,
    phase_updates: dict[str, str],
    verdict: str | None = None,
    remediation_sha: str = "",
) -> None:
    """
    Update state.json phase entries (when state.json or issues/ exists) and
    unidirectionally re-render task-graph.md via scripts/agy_matt/renderer.py.
    """
    tg_file = resolved_feat_dir / "task-graph.md"
    if tg_file.is_file() and not os.access(tg_file, os.W_OK):
        raise PermissionError(13, f"Permission denied: '{tg_file}'")

    state_obj = None
    if (resolved_feat_dir / "state.json").is_file() or (resolved_feat_dir / "session.json").is_file():
        try:
            state_obj = agy_load_state(resolved_feat_dir)
            state_obj.activePhase = active_phase
            for pk, p_status in phase_updates.items():
                if pk in state_obj.phases:
                    state_obj.phases[pk].status = p_status
                    if verdict is not None:
                        state_obj.phases[pk].verdict = verdict
            if remediation_sha:
                try:
                    norm_rem_sha = agy_normalize_commit_sha(remediation_sha, repo_dir=resolved_feat_dir)
                except StateError:
                    norm_rem_sha = remediation_sha.strip().lower()
                if norm_rem_sha and norm_rem_sha not in state_obj.reviewedCommits:
                    state_obj.reviewedCommits.append(norm_rem_sha)
            agy_save_state(resolved_feat_dir, state_obj)
        except (StateError, ValueError, FileNotFoundError):
            state_obj = None

    if (resolved_feat_dir / "issues").is_dir():
        try:
            if state_obj is None:
                from agy_matt.cli import _bootstrap_feature_state

                ws_root = resolved_feat_dir.parent.parent if resolved_feat_dir.parent.name == ".scratch" else resolved_feat_dir.parent
                state_obj = _bootstrap_feature_state(resolved_feat_dir, ws_root)
                state_obj.activePhase = active_phase
                for pk, p_status in phase_updates.items():
                    if pk in state_obj.phases:
                        state_obj.phases[pk].status = p_status
                        if verdict is not None:
                            state_obj.phases[pk].verdict = verdict
                agy_save_state(resolved_feat_dir, state_obj)
            agy_write_task_graph(resolved_feat_dir, state=state_obj)
        except (ScaffoldEmptyError, StateError, ValueError):
            pass


def _validate_phase_start_prerequisites(
    clean_phase: str,
    resolved_feat_dir: Path,
    validator: ManifestValidator,
) -> tuple[bool, str]:
    """
    [ERR-PHASE-START-01]
    Validates upstream phase prerequisites before allowing a phase start claim:
    - For 'code-review': Prerequisite is Phase 4 completion (all issues in
      .scratch/<feature-slug>/issues/ resolved). If unresolved tickets exist,
      rejects with exit code 1 and stderr message explaining Phase 4 tickets remain unresolved.
    - For 'security-audit': Prerequisite is 'code-review' completed with PASS.
      If 'code-review' is not passed/completed, rejects with exit code 1.
    - For 'pr': Prerequisite is 'security-audit' completed with PASS or bypassed.
      If not, rejects with exit code 1.
    """
    state_statuses, raw_anchor = _load_phase_statuses_from_state(resolved_feat_dir)

    target_num_map = {"code-review": "5", "security-audit": "6", "pr": "7", "retro": "8", "retrospective": "8"}
    target_num = target_num_map.get(clean_phase, "")
    current_target_status = state_statuses.get(clean_phase) or state_statuses.get(target_num, "")

    # [EDGE-PHASE-START-01] If phase is already in-progress, allow idempotent handling
    if "in-progress" in current_target_status.lower() or "🟡" in current_target_status:
        return True, ""

    overrides = raw_anchor.get("phaseOverrides") or {}
    if not isinstance(overrides, dict):
        overrides = {}

    if clean_phase == "code-review":
        issues_dir = resolved_feat_dir / "issues"
        if not issues_dir.is_dir():
            return False, "Error: Upstream prerequisite not satisfied for 'code-review': no tickets found in Phase 4."
        ticket_files = [
            p for p in sorted(issues_dir.glob("*.md"))
            if p.name.lower() not in ("task-graph.md", "spec.md", "session.json", "index.md", "readme.md")
        ]
        if not ticket_files:
            return False, "Error: Upstream prerequisite not satisfied for 'code-review': no tickets found in Phase 4."

        unresolved: list[str] = []
        for tf in ticket_files:
            try:
                content = tf.read_text(encoding="utf-8")
                meta = validator._parse_ticket_markdown(content, tf.stem)
                stat = meta.get("Status", meta.get("status", "")).strip()
                if not validator._is_status_resolved(stat):
                    unresolved.append(f"{tf.stem} ({stat or 'unresolved'})")
            except (OSError, json.JSONDecodeError, ValueError):
                unresolved.append(tf.stem)
        if unresolved:
            return False, (
                f"Error: Upstream prerequisite not satisfied for 'code-review': Phase 4 tickets remain unresolved "
                f"[{', '.join(unresolved)}]. All Phase 4 tickets must be resolved before starting code review."
            )

        return True, ""

    elif clean_phase == "security-audit":
        p5_stat = state_statuses.get("5", "") or state_statuses.get("code-review", "")
        p5_override = str(overrides.get("5") or overrides.get("code-review") or "")

        p5_passed = (
            ("completed" in p5_stat.lower() or "✅" in p5_stat)
            or ("completed" in p5_override.lower() or "✅" in p5_override)
        )
        if not p5_passed:
            return False, (
                "Error: Upstream prerequisite not satisfied for 'security-audit': 'code-review' has not cleared with PASS. "
                "Phase 5 must be completed with PASS before starting security audit."
            )

        return True, ""

    elif clean_phase == "pr":
        p6_stat = state_statuses.get("6", "") or state_statuses.get("security-audit", "")
        p6_override = str(overrides.get("6") or overrides.get("security-audit") or "")
        audit_bypassed = bool(raw_anchor.get("auditBypassed") or raw_anchor.get("audit_bypassed") or False)

        p6_cleared = (
            audit_bypassed
            or ("completed" in p6_stat.lower() or "✅" in p6_stat)
            or ("bypassed" in p6_stat.lower() or "⏭️" in p6_stat)
            or ("completed" in p6_override.lower() or "✅" in p6_override)
            or ("bypassed" in p6_override.lower() or "⏭️" in p6_override)
        )
        if not p6_cleared:
            return False, (
                "Error: Upstream prerequisite not satisfied for 'pr': 'security-audit' has not cleared with PASS or bypassed. "
                "Phase 6 must be completed with PASS or bypassed before starting PR."
            )

        return True, ""

    elif clean_phase in ("retro", "retrospective"):
        p7_stat = state_statuses.get("7", "") or state_statuses.get("pr", "")
        p7_override = str(overrides.get("7") or overrides.get("pr") or "")

        p7_cleared = (
            ("completed" in p7_stat.lower() or "✅" in p7_stat)
            or ("completed" in p7_override.lower() or "✅" in p7_override)
        )
        if not p7_cleared:
            return False, (
                "Error: Upstream prerequisite not satisfied for 'retro': 'pr' has not cleared with PASS or completed. "
                "Phase 7 must be completed before starting retrospective."
            )

        return True, ""

    return True, ""


def report_phase_atomic(
    phase: str,
    verdict: str = "",
    root_dir: Path | str | None = None,
    feature_dir: Path | str | None = None,
    feature_slug: str | None = None,
    summary: str = "",
    findings: str = "",
    axis_standards: str = "",
    axis_spec: str = "",
    critical_findings: int | None = None,
    high_findings: int | None = None,
    commits: str = "",
    branch: str = "",
    client_path: Path | str | None = None,
    timeout_seconds: float = 15.0,
    current_conversation_id: str | None = None,
    app_data_dir: Path | str | None = None,
    active_phase: str | None = None,
    remediated: bool = False,
    commit_sha: str = "",
    start: bool = False,
) -> PhaseReportResult:
    """
    [REPT-01] [AIRGAP-01] [PRUNE-01] [REMD-02] [PHASE-START-01] [EDGE-PHASE-START-01]
    Local phase reporting helper.
    When start=True, atomically transitions <phase> in task-graph.md from readiness to '🟡 in-progress'
    and updates activePhase in session.json.
    When start=False, records phase completion in session.json, formats evaluation summary and findings,
    persists remediation metadata when --remediated is set,
    and returns prominent STOP TURN banner without network IPC or ConnectRPC signal dispatch.
    """
    if not phase or not str(phase).strip():
        return PhaseReportResult(1, "Error: <phase> is required and must not be empty.")

    clean_phase = phase.lstrip("/").strip().lower()

    if start:
        if clean_phase not in ("code-review", "security-audit", "pr", "retro", "retrospective"):
            return PhaseReportResult(
                1,
                f"Error: Invalid phase '{phase}'. Permitted phases for --start: 'code-review', 'security-audit', 'pr', 'retro'.",
            )

        validator = ManifestValidator()
        resolved_feat_dir = _discover_feature_dir(
            root_dir=root_dir,
            feature_dir=feature_dir,
            feature_slug=feature_slug,
            validator=validator,
        )

        if not resolved_feat_dir or not (resolved_feat_dir / "session.json").is_file():
            target_display = feature_dir or root_dir or Path.cwd()
            return PhaseReportResult(
                1,
                f"Error: session.json not found in {target_display}.",
            )

        # [EDGE-PHASE-START-LOCK] Detect Git lock contention before writing
        detected_lock = _find_active_git_lock(resolved_feat_dir, root_dir)
        if detected_lock and detected_lock.exists():
            log_msg = (
                f"🚨 [EDGE-PHASE-START-LOCK] PHASE_START_LOCK_CONTENTION: Active Git lock (.git/index.lock) detected at '{detected_lock}' "
                f"during phase start for '{clean_phase}'.\n"
                f"Repository state preserved without forcing lock removal.\n"
                f"Action Required: Please resolve the Git lock (.git/index.lock) or IO condition manually in the workspace."
            )
            return PhaseReportResult(1, log_msg, dispatched=False, phase=clean_phase)

        # [ERR-PHASE-START-01] Validate upstream prerequisites before modifying on-disk state
        prereq_ok, prereq_msg = _validate_phase_start_prerequisites(
            clean_phase=clean_phase,
            resolved_feat_dir=resolved_feat_dir,
            validator=validator,
        )
        if not prereq_ok:
            return PhaseReportResult(1, prereq_msg)

        session_file = resolved_feat_dir / "session.json"
        phase_to_record = active_phase or clean_phase

        phase_num_map = {
            "code-review": "5",
            "security-audit": "6",
            "pr": "7",
            "retro": "8",
            "retrospective": "8",
        }
        phase_num = phase_num_map.get(clean_phase, "5")

        try:
            raw_anchor = json.loads(session_file.read_text(encoding="utf-8"))
            if not isinstance(raw_anchor, dict):
                raw_anchor = {}
        except (OSError, json.JSONDecodeError, ValueError):
            raw_anchor = {}

        prior_overrides = raw_anchor.get("phaseOverrides") or {}
        prior_val = str(prior_overrides.get(phase_num, "")) if isinstance(prior_overrides, dict) else ""
        already_active = "in-progress" in prior_val.lower() or "🟡" in prior_val

        existing_overrides = dict(prior_overrides) if isinstance(prior_overrides, dict) else {}
        existing_overrides[phase_num] = "🟡 in-progress"

        try:
            validator.update_session_anchor(
                resolved_feat_dir,
                active_phase=phase_to_record,
                feature_slug=feature_slug,
                phase_overrides=existing_overrides,
            )
        except (OSError, json.JSONDecodeError, ValueError):
            raw_anchor["activePhase"] = phase_to_record
            raw_anchor["phaseOverrides"] = existing_overrides
            try:
                session_file.write_text(json.dumps(raw_anchor, indent=2) + "\n", encoding="utf-8")
            except OSError as io_exc:
                log_msg = (
                    f"🚨 [EDGE-PHASE-START-LOCK] Filesystem IO error encountered during phase start for '{clean_phase}': {io_exc}.\n"
                    f"Target task-graph.md preserved without corruption.\n"
                    f"Action Required: Please verify filesystem write permissions in {resolved_feat_dir}."
                )
                return PhaseReportResult(1, log_msg, dispatched=False, phase=clean_phase)

        try:
            _sync_phase_state_and_dashboard(
                resolved_feat_dir,
                active_phase=phase_to_record,
                phase_updates={phase_num: "🟡 in-progress"},
            )
        except OSError as io_exc:
            log_msg = (
                f"🚨 [EDGE-PHASE-START-LOCK] Filesystem IO error encountered during phase start for '{clean_phase}': {io_exc}.\n"
                f"Target task-graph.md preserved without corruption.\n"
                f"Action Required: Please verify filesystem write permissions in {resolved_feat_dir}."
            )
            return PhaseReportResult(1, log_msg, dispatched=False, phase=clean_phase)

        if already_active:
            msg = (
                f"ℹ️ Phase '{clean_phase}' is already in-progress.\n"
                f"Active phase in session.json is '{phase_to_record}'."
            )
        else:
            msg = (
                f"✅ Phase '{clean_phase}' transitioned to '🟡 in-progress'.\n"
                f"Active phase in session.json updated to '{phase_to_record}'."
            )

        return PhaseReportResult(
            0,
            msg,
            dispatched=False,
            phase=clean_phase,
            verdict="",
        )

    if clean_phase not in ("code-review", "security-audit", "pr"):
        return PhaseReportResult(
            1,
            f"Error: Invalid phase '{phase}'. Permitted phases: 'code-review', 'security-audit', 'pr'.",
        )

    if not verdict or not str(verdict).strip():
        return PhaseReportResult(1, "Error: <verdict> is required and must not be empty.")

    clean_verdict = verdict.strip().upper()
    if clean_verdict not in ("PASS", "FAIL"):
        return PhaseReportResult(
            1,
            f"Error: Invalid verdict '{verdict}'. Permitted verdicts: 'PASS', 'FAIL'.",
        )

    validator = ManifestValidator()
    resolved_feat_dir = _discover_feature_dir(
        root_dir=root_dir,
        feature_dir=feature_dir,
        feature_slug=feature_slug,
        validator=validator,
    )

    if not resolved_feat_dir or not (resolved_feat_dir / "session.json").is_file():
        target_display = feature_dir or root_dir or Path.cwd()
        return PhaseReportResult(
            1,
            f"Error: session.json not found in {target_display}.",
        )

    # [EDGE-PHASE-START-LOCK] [ERR-REMED-03] [EDGE-REPT-LOCK] Detect Git lock contention
    detected_lock = _find_active_git_lock(resolved_feat_dir, root_dir)
    if detected_lock and detected_lock.exists():
        if remediated:
            log_msg = (
                f"🚨 [EDGE-REPT-LOCK] [ERR-REMED-03] REMEDIATION_COMMIT_FAILED: Active Git lock (.git/index.lock) detected at '{detected_lock}' "
                f"during remediation commit for '{clean_phase}'.\n"
                f"Repository state preserved without forcing lock removal.\n"
                f"Phase '{clean_phase}' will NOT be marked as PASS.\n"
                f"Action Required: Please resolve the Git lock (.git/index.lock) or IO condition manually in the workspace."
            )
        else:
            log_msg = (
                f"🚨 [EDGE-PHASE-START-LOCK] [EDGE-REPT-LOCK] PHASE_REPORT_LOCK_CONTENTION: Active Git lock (.git/index.lock) detected at '{detected_lock}' "
                f"during phase reporting for '{clean_phase}'.\n"
                f"Repository state preserved without forcing lock removal.\n"
                f"Phase '{clean_phase}' will NOT be marked as PASS.\n"
                f"Action Required: Please resolve the Git lock (.git/index.lock) or IO condition manually in the workspace."
            )
        return PhaseReportResult(1, log_msg, dispatched=False, phase=clean_phase, verdict="FAIL")

    session_file = resolved_feat_dir / "session.json"
    try:
        anchor_data = validator.read_session_anchor(resolved_feat_dir, feature_slug=feature_slug)
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        try:
            raw_data = json.loads(session_file.read_text(encoding="utf-8"))
            if not isinstance(raw_data, dict):
                return PhaseReportResult(1, f"Error: Malformed session.json in {resolved_feat_dir}: {exc}")
            anchor_data = raw_data
        except (json.JSONDecodeError, OSError, ValueError):
            return PhaseReportResult(1, f"Error: Malformed session.json in {resolved_feat_dir}: {exc}")

    if not anchor_data:
        return PhaseReportResult(1, f"Error: Failed to read session.json in {resolved_feat_dir}.")

    clean_commits = commits.strip()
    if not clean_commits:
        reviewed = anchor_data.get("reviewedCommits", [])
        if isinstance(reviewed, list) and reviewed:
            clean_commits = " ".join(str(c).strip() for c in reviewed if str(c).strip())
        elif isinstance(reviewed, str) and reviewed:
            clean_commits = reviewed.strip()

    if not clean_commits:
        try:
            res = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=2.0,
                cwd=str(resolved_feat_dir),
            )
            if res.returncode == 0 and res.stdout.strip():
                clean_commits = res.stdout.strip()[:7]
        except (subprocess.SubprocessError, OSError):
            pass

    signal_payload = format_phase_signal(
        phase=clean_phase,
        verdict=clean_verdict,
        summary=summary,
        findings=findings,
        axis_standards=axis_standards,
        axis_spec=axis_spec,
        critical_findings=critical_findings if critical_findings is not None else (0 if clean_verdict == "PASS" else 1),
        high_findings=high_findings if high_findings is not None else 0,
        commits=clean_commits,
    )

    stop_banner = format_stop_turn_banner(clean_phase, clean_verdict)

    phase_to_record = active_phase or clean_phase
    clean_remediation_sha = commit_sha.strip() or (clean_commits.split()[0] if (remediated and clean_commits) else "")

    raw_anchor = dict(anchor_data)
    existing_overrides = dict(raw_anchor.get("phaseOverrides") or {})
    if clean_verdict == "PASS":
        if clean_phase == "code-review":
            existing_overrides["5"] = "✅ completed"
            existing_overrides["6"] = "⏳ ready-for-audit"
        elif clean_phase == "security-audit":
            existing_overrides["6"] = "✅ completed"
            existing_overrides["7"] = "⏳ ready-for-pr"
        elif clean_phase == "pr":
            existing_overrides["7"] = "✅ completed"
            existing_overrides["8"] = "⏳ ready-for-retro"
        elif clean_phase in ("retro", "retrospective"):
            existing_overrides["8"] = "✅ completed"

    try:
        validator.update_session_anchor(
            resolved_feat_dir,
            active_phase=phase_to_record,
            feature_slug=feature_slug,
            remediated=remediated if remediated else None,
            commit_sha=clean_remediation_sha if clean_remediation_sha else None,
            phase_overrides=existing_overrides,
        )
    except OSError as exc:
        if remediated:
            log_msg = (
                f"🚨 [EDGE-REPT-LOCK] [ERR-REMED-03] REMEDIATION_COMMIT_FAILED: Filesystem IO failure encountered during remediation commit "
                f"for '{clean_phase}': {exc}.\n"
                f"Repository state preserved without corruption.\n"
                f"Phase '{clean_phase}' will NOT be marked as PASS.\n"
                f"Action Required: Please resolve the Git lock or IO condition manually in the workspace."
            )
            return PhaseReportResult(1, log_msg, dispatched=False, phase=clean_phase, verdict="FAIL")
        try:
            curr_data = json.loads(session_file.read_text(encoding="utf-8"))
            if isinstance(curr_data, dict):
                curr_data["activePhase"] = phase_to_record
                curr_data["phaseOverrides"] = existing_overrides
                if remediated:
                    curr_data["remediated"] = True
                if clean_remediation_sha:
                    curr_data["commitSha"] = clean_remediation_sha
                    curr_data["remediationCommit"] = clean_remediation_sha
                    if "reviewedCommits" in curr_data and isinstance(curr_data["reviewedCommits"], list):
                        if clean_remediation_sha not in curr_data["reviewedCommits"]:
                            curr_data["reviewedCommits"].append(clean_remediation_sha)
                session_file.write_text(json.dumps(curr_data, indent=2) + "\n", encoding="utf-8")
            else:
                return PhaseReportResult(1, f"Error updating activePhase in session.json: {exc}")
        except (json.JSONDecodeError, OSError, ValueError) as inner_err:
            return PhaseReportResult(1, f"Error updating activePhase in session.json: {inner_err}")

    if resolved_feat_dir:
        phase_updates: dict[str, str] = {}
        if clean_verdict == "PASS":
            if clean_phase == "code-review":
                phase_updates = {"5": "✅ completed", "6": "⏳ ready-for-audit"}
            elif clean_phase == "security-audit":
                phase_updates = {"6": "✅ completed", "7": "⏳ ready-for-pr"}
            elif clean_phase == "pr":
                phase_updates = {"7": "✅ completed", "8": "⏳ ready-for-retro"}
            elif clean_phase in ("retro", "retrospective"):
                phase_updates = {"8": "✅ completed"}
        try:
            _sync_phase_state_and_dashboard(
                resolved_feat_dir,
                active_phase=phase_to_record,
                phase_updates=phase_updates,
                verdict=clean_verdict,
                remediation_sha=clean_remediation_sha,
            )
        except OSError:
            pass

    summary_clean = summary.strip()
    findings_clean = findings.strip()

    details_lines = []
    if summary_clean:
        details_lines.append(f"Summary: {summary_clean}")
    if findings_clean:
        details_lines.append(f"Findings: {findings_clean}")
    elif not summary_clean:
        details_lines.append("Findings: All checks completed.")
    else:
        details_lines.append(f"Findings: {summary_clean}")
    if remediated:
        rem_detail = "Remediation: Completed (remediated: true)"
        if clean_remediation_sha:
            rem_detail += f" (commit: {clean_remediation_sha})"
        details_lines.append(rem_detail)

    details_block = "\n".join(details_lines)
    msg = (
        f"✅ Phase '{clean_phase}' completed with verdict '{clean_verdict}'.\n"
        f"{details_block}\n"
        f"Active phase in session.json updated to '{phase_to_record}'.\n\n"
        f"{stop_banner}"
    )
    return PhaseReportResult(0, msg, dispatched=False, payload=signal_payload, phase=clean_phase, verdict=clean_verdict)


# Canonical public alias for report_phase_atomic
report_phase = report_phase_atomic


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="report-phase.sh",
        description="Dedicated Phase Reporting CLI Helper & Strict PR Airgap Enforcer.",
    )
    parser.add_argument("phase", nargs="?", help="Evaluation phase ('code-review', 'security-audit', 'pr')")
    parser.add_argument("verdict", nargs="?", help="Evaluation verdict ('PASS', 'FAIL')")
    parser.add_argument("--start", action="store_true", default=False, help="Atomically claim phase start and transition to in-progress")
    parser.add_argument("--summary", default="", help="Summary of evaluation outcome")
    parser.add_argument("--findings", default="", help="Detailed findings or bulleted summary")
    parser.add_argument("--axis-standards", default="", help="Standards review axis verdict (PASS/FAIL)")
    parser.add_argument("--axis-spec", default="", help="Spec conformance review axis verdict (PASS/FAIL)")
    parser.add_argument("--critical-findings", type=int, default=None, help="Count of critical findings")
    parser.add_argument("--high-findings", type=int, default=None, help="Count of high findings")
    parser.add_argument("--commits", default="", help="Commit SHA(s) reviewed")
    parser.add_argument("--branch", default="", help="Active git branch name")
    parser.add_argument("--root", default="", help="Workspace or repository root directory")
    parser.add_argument("--feature-dir", default="", help="Explicit path to feature scratch directory")
    parser.add_argument("--feature-slug", default="", help="Explicit feature slug identifier")
    parser.add_argument("--active-phase", default=None, help="Explicit activePhase to set in session.json")
    parser.add_argument("--remediated", action="store_true", default=False, help="Record remediation completion in session.json")
    parser.add_argument("--commit-sha", default="", help="Commit SHA of remediation commit to record in session.json")
    parser.add_argument("--app-data-dir", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--client-path", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--timeout", type=float, default=None, help=argparse.SUPPRESS)
    parser.add_argument("--current-conversation-id", default=None, help=argparse.SUPPRESS)

    args = parser.parse_args(argv)

    if args.start:
        if not args.phase:
            parser.print_usage(sys.stderr)
            sys.stderr.write("Error: <phase> is required with --start.\n")
            return 1
    else:
        if not args.phase or not args.verdict:
            parser.print_usage(sys.stderr)
            sys.stderr.write("Error: Both <phase> and <verdict> are required positional arguments.\n")
            return 1

    root_arg = Path(args.root) if args.root else None
    feat_arg = Path(args.feature_dir) if args.feature_dir else None
    app_data_arg = Path(args.app_data_dir) if args.app_data_dir else None

    exit_code, msg = report_phase_atomic(
        phase=args.phase,
        verdict=args.verdict or "",
        root_dir=root_arg,
        feature_dir=feat_arg,
        feature_slug=args.feature_slug,
        summary=args.summary,
        findings=args.findings,
        axis_standards=args.axis_standards,
        axis_spec=args.axis_spec,
        critical_findings=args.critical_findings,
        high_findings=args.high_findings,
        commits=args.commits,
        branch=args.branch,
        app_data_dir=app_data_arg,
        active_phase=args.active_phase,
        remediated=args.remediated,
        commit_sha=args.commit_sha,
        start=args.start,
    )

    if exit_code == 0:
        sys.stdout.write(msg + "\n")
    else:
        sys.stderr.write(msg + "\n")

    return int(exit_code)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
