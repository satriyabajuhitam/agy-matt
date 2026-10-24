#!/usr/bin/env python3
"""
scripts/internal/report_phase.py
Core execution engine for Dedicated Phase Reporting CLI and Strict PR Airgap.
Zero third-party dependencies; implements [REPT-01] and [AIRGAP-01].
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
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


class PhaseReportResult(tuple):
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
    [REPT-01] Formats conspicuous STOP TURN banner directing the agent
    to conclude turn immediately with Recommend-and-Stop.
    """
    border = "=" * 80
    return (
        f"{border}\n"
        f"🛑 STOP TURN: Phase evaluation complete and reported to Command Center.\n"
        f"Phase: {phase} | Verdict: {verdict}\n"
        f"Do NOT proceed with code modifications or author pull requests.\n"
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
    [REPT-01] Formats standardized Key-Value ConnectRPC payload for post-implementation phases.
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

    # Default to CODE_REVIEW_RESULT for code-review and other review phases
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
        # Try resolving via validator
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
        # If cwd is directly inside a feature dir under .scratch
        if base.parent.name == ".scratch" and (base / "session.json").is_file():
            return base

    return None


def report_phase_atomic(
    phase: str,
    verdict: str,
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
) -> PhaseReportResult:
    """
    [REPT-01] [AIRGAP-01] Atomically formats phase signal, dispatches ConnectRPC notification
    to Command Center, updates activePhase in session.json, and returns STOP TURN banner.
    """
    if not phase or not str(phase).strip():
        return PhaseReportResult(1, "Error: <phase> is required and must not be empty.")

    clean_phase = phase.lstrip("/").strip().lower()
    if clean_phase not in ("code-review", "security-audit"):
        return PhaseReportResult(
            1,
            f"Error: Invalid phase '{phase}'. Permitted phases: 'code-review', 'security-audit'.",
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
            f"Error: session.json not found in {target_display}. Cannot discover Command Center conversation ID.",
        )

    try:
        anchor_data = validator.read_session_anchor(resolved_feat_dir, feature_slug=feature_slug)
    except Exception as exc:
        return PhaseReportResult(1, f"Error: Malformed session.json in {resolved_feat_dir}: {exc}")

    if not anchor_data:
        return PhaseReportResult(1, f"Error: Failed to read session.json in {resolved_feat_dir}.")

    target_cid = str(anchor_data.get("commandCenterConversationId") or "").strip()
    if not target_cid:
        discovered_cid = validator.discover_command_center(
            feature_dir=resolved_feat_dir,
            workspace_root=root_dir or REPO_ROOT,
            app_data_dir=app_data_dir,
        )
        if discovered_cid:
            try:
                validator.persist_session_anchor(resolved_feat_dir, conversation_id=discovered_cid)
                target_cid = discovered_cid
            except Exception:
                pass

    if not target_cid:
        return PhaseReportResult(
            1,
            f"Error: session.json in {resolved_feat_dir} missing commandCenterConversationId.",
        )

    # Resolve commits to include in payload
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
        except Exception:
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

    # Self-Conversation Guard: Single-Tab ConnectRPC Bypass
    current_cid = (
        str(current_conversation_id).strip()
        if current_conversation_id is not None
        else os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
    )

    # Update activePhase in session.json
    phase_to_record = active_phase or clean_phase
    try:
        validator.update_session_anchor(resolved_feat_dir, active_phase=phase_to_record)
    except Exception as exc:
        return PhaseReportResult(1, f"Error updating activePhase in session.json: {exc}")

    if target_cid and current_cid and target_cid == current_cid:
        msg = (
            f"ℹ️ Single-tab execution detected (commandCenterConversationId matches current session: '{target_cid}').\n"
            f"ConnectRPC completion signal dispatch bypassed.\n"
            f"Phase '{clean_phase}' recorded with verdict '{clean_verdict}'.\n\n"
            f"{stop_banner}"
        )
        return PhaseReportResult(0, msg, dispatched=False, payload=signal_payload, phase=clean_phase, verdict=clean_verdict)

    # Resolve agentapi_client executable
    discovered_client = validator.find_agentapi_client(client_path)
    if not discovered_client:
        if client_path and str(client_path).strip():
            discovered_client = Path(str(client_path).strip()).expanduser()
        elif os.environ.get("AGENTAPI_CLIENT_PATH") and os.environ["AGENTAPI_CLIENT_PATH"].strip():
            discovered_client = Path(os.environ["AGENTAPI_CLIENT_PATH"].strip()).expanduser()
        else:
            try:
                discovered_client = Path.home() / ".gemini" / "config" / "skills" / "agentapi-orchestration" / "scripts" / "agentapi_client.py"
            except (RuntimeError, KeyError):
                discovered_client = Path("/home/agyuser/.gemini/config/skills/agentapi-orchestration/scripts/agentapi_client.py")

    cmd = [sys.executable, str(discovered_client), "send", target_cid, signal_payload]
    effective_timeout = timeout_seconds if (timeout_seconds is not None and timeout_seconds > 0) else 15.0

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=effective_timeout,
        )
        if proc.returncode == 0:
            msg = (
                f"✅ Phase '{clean_phase}' result ({clean_verdict}) successfully dispatched to Command Center ({target_cid}).\n"
                f"Active phase in session.json updated to '{phase_to_record}'.\n\n"
                f"{stop_banner}"
            )
            return PhaseReportResult(0, msg, dispatched=True, payload=signal_payload, phase=clean_phase, verdict=clean_verdict)

        err_msg = (proc.stderr or proc.stdout or "(no output)").strip()
        msg = (
            f"⚠️ ConnectRPC dispatch failed with exit code {proc.returncode}: {err_msg}\n"
            f"Phase '{clean_phase}' recorded in session.json.\n\n"
            f"{stop_banner}"
        )
        return PhaseReportResult(0, msg, dispatched=False, payload=signal_payload, phase=clean_phase, verdict=clean_verdict)

    except subprocess.TimeoutExpired:
        msg = (
            f"⚠️ ConnectRPC dispatch timed out after {effective_timeout}s.\n"
            f"Phase '{clean_phase}' recorded in session.json.\n\n"
            f"{stop_banner}"
        )
        return PhaseReportResult(0, msg, dispatched=False, payload=signal_payload, phase=clean_phase, verdict=clean_verdict)
    except Exception as exc:
        msg = (
            f"⚠️ ConnectRPC dispatch error: {exc}\n"
            f"Phase '{clean_phase}' recorded in session.json.\n\n"
            f"{stop_banner}"
        )
        return PhaseReportResult(0, msg, dispatched=False, payload=signal_payload, phase=clean_phase, verdict=clean_verdict)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="report-phase.sh",
        description="Dedicated Phase Reporting CLI Helper & Strict PR Airgap Enforcer.",
    )
    parser.add_argument("phase", nargs="?", help="Evaluation phase ('code-review', 'security-audit')")
    parser.add_argument("verdict", nargs="?", help="Evaluation verdict ('PASS', 'FAIL')")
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
    parser.add_argument("--client-path", default="", help="Explicit path to agentapi_client.py")
    parser.add_argument("--timeout", type=float, default=15.0, help="ConnectRPC timeout in seconds")
    parser.add_argument("--current-conversation-id", default=None, help="Active conversation ID")
    parser.add_argument("--app-data-dir", default=None, help="App data directory for discovery")
    parser.add_argument("--active-phase", default=None, help="Explicit activePhase to set in session.json")

    args = parser.parse_args(argv)

    if not args.phase or not args.verdict:
        parser.print_usage(sys.stderr)
        sys.stderr.write("Error: Both <phase> and <verdict> are required positional arguments.\n")
        return 1

    root_arg = Path(args.root) if args.root else None
    feat_arg = Path(args.feature_dir) if args.feature_dir else None
    client_arg = Path(args.client_path) if args.client_path else None
    app_data_arg = Path(args.app_data_dir) if args.app_data_dir else None

    exit_code, msg = report_phase_atomic(
        phase=args.phase,
        verdict=args.verdict,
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
        client_path=client_arg,
        timeout_seconds=args.timeout,
        current_conversation_id=args.current_conversation_id,
        app_data_dir=app_data_arg,
        active_phase=args.active_phase,
    )

    if exit_code == 0:
        sys.stdout.write(msg + "\n")
    else:
        sys.stderr.write(msg + "\n")

    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
