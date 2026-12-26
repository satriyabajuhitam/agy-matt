"""
tests/test_agy_matt_spawner.py

Public-seam behavioral tests for Ticket 02: Greenfield Multi-Wave Auto-Chaining
and Inactivity-Based Progress Observability (`scripts/agy_matt/spawner.py`):
- [MWAVE-01] In-process multi-wave auto-chaining drains a 3-ticket DAG to DAG_COMPLETE
- [OBS-01] Multi-source inactivity probing and structured [PROGRESS] heartbeat emission
- [OBS-02] Healthy long-running worker exceeding 3600s never triggers false stall timeout
- [ERR-MWAVE-01] Fail-fast wakeup on stall, invalid stall_timeout, deadlock/cycle, or Wave 2 spawn failure
- [ERR-OBS-01] Graceful degradation on missing, chmod 000, traversal, symlink-escape, or corrupt JSON
- [EDGE-MWAVE-01] --single-wave exit and deferred Wave 2 seam collision progression across waves
- [EDGE-MWAVE-02] Partial multi-ticket wave completion preserves active sibling while advancing unblocked ticket
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Mapping
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ParamSpec, TextIO, TypeVar
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

REPO_ROOT = Path(__file__).resolve().parent.parent

import scripts.agy_matt as agy_matt_pkg
import scripts.agy_matt.spawner as spawner_mod
from scripts.agy_matt import (
    DEFAULT_GIT_LOCK_GRACE_SECONDS as pkg_default_git_lock_grace_seconds,
    DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS as pkg_default_git_probe_min_interval_seconds,
    DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS as pkg_default_git_subprocess_timeout_seconds,
    DEFAULT_PREFLIGHT_GIT_LOCK_GRACE_SECONDS as pkg_default_preflight_git_lock_grace_seconds,
    DEFAULT_PREFLIGHT_GIT_LOCK_SLEEP_SECONDS as pkg_default_preflight_git_lock_sleep_seconds,
    collect_git_lock_forensics as pkg_collect_git_lock_forensics,
    is_worker_quiescent as pkg_is_worker_quiescent,
)
from scripts.agy_matt.cli import build_parser as cli_build_parser
from scripts.agy_matt.phase import (
    ReconciliationSummary,
    reconcile_feature,
    report_phase,
    start_phase,
)
from scripts.agy_matt.spawner import (
    DEFAULT_GIT_LOCK_GRACE_SECONDS,
    DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS,
    DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS,
    DEFAULT_HEARTBEAT_INTERVAL_SECONDS,
    DEFAULT_POLL_INTERVAL_SECONDS,
    DEFAULT_PREFLIGHT_GIT_LOCK_GRACE_SECONDS,
    DEFAULT_PREFLIGHT_GIT_LOCK_SLEEP_SECONDS,
    DEFAULT_STALL_TIMEOUT_SECONDS,
    ActivityProbeResult,
    WaveLoopOutcome,
    _execute_wave_spawn,
    build_spawn_parser,
    collect_git_lock_forensics,
    extract_conversation_id_from_payload,
    format_progress_heartbeat,
    is_worker_quiescent,
    probe_worker_activity,
    resolve_transcript_path,
    run_multi_wave_loop,
    spawn_conversation_tab,
    spawn_main,
)
from scripts.agy_matt.state import (
    FeatureState,
    GitLockError,
    PhaseState,
    StateConflictError,
    TicketState,
    claim_ticket,
    load_state,
    save_state,
)


_P = ParamSpec("_P")
_R = TypeVar("_R")


def _wrap_call_spy(
    fn: Callable[_P, _R],
    on_call: Callable[[dict[str, object]], None],
) -> Callable[_P, _R]:
    def _wrapped(*args: _P.args, **kwargs: _P.kwargs) -> _R:
        on_call(dict(kwargs))
        return fn(*args, **kwargs)

    return _wrapped


def _git(repo: Path, *args: str) -> str:
    env = dict(os.environ)
    env["GIT_AUTHOR_NAME"] = "Test User"
    env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    env["GIT_COMMITTER_NAME"] = "Test User"
    env["GIT_COMMITTER_EMAIL"] = "test@example.com"
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _init_git_repo(repo: Path, branch: str = "feat/multi-wave-feat") -> str:
    _git(repo, "init", "-b", "main")
    (repo / "README.md").write_text("# Test Repo\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "chore: initial commit")
    if branch != "main":
        _git(repo, "checkout", "-b", branch)
    return _git(repo, "rev-parse", "HEAD")


def _commit_ticket_change(repo: Path, tid: str, rel_path: str, content: str) -> str:
    target = repo / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    _git(repo, "add", rel_path)
    _git(repo, "commit", "-m", f"feat({tid}): implement ticket [{tid}]")
    return _git(repo, "rev-parse", "HEAD")


def _default_phases(slug: str, total: int) -> dict[str, PhaseState]:
    return {
        "1": PhaseState(status="✅ completed", deliverable="`GLOSSARY.md`, `docs/adr/`"),
        "2": PhaseState(status="✅ completed", deliverable=f"`.scratch/{slug}/spec.md`"),
        "3": PhaseState(status="✅ completed", deliverable=f"`.scratch/{slug}/issues/*.md`"),
        "4": PhaseState(status=f"🟡 in-progress (0/{total} resolved)", deliverable="Verified Commits on HEAD"),
        "5": PhaseState(status="⬜ pending", deliverable=f"`.scratch/{slug}/code-review.md`"),
        "6": PhaseState(status="⬜ pending", deliverable=f"`.scratch/{slug}/security-audit.md`"),
        "7": PhaseState(status="⬜ pending", deliverable="Draft PR & Spec Reconciliation"),
    }


def _write_ticket_md(
    issues_dir: Path,
    filename: str,
    tid: str,
    title: str,
    *,
    status: str = "ready-for-agent",
    blocked_by: str = "None",
    seam: str = "src/core.py#run",
) -> Path:
    path = issues_dir / filename
    path.write_text(
        f"# {tid}: {title}\n\n"
        f"**Status:** {status}\n"
        f"**Blocked by:** {blocked_by}\n"
        f"**Context:** .scratch/demo/spec.md\n"
        f"**Seam:** {seam}\n"
        f"**Verification:** python3 -m unittest tests/test_demo.py\n\n"
        "## What to build:\nImplement slice.\n",
        encoding="utf-8",
    )
    return path


def _setup_feature_workspace(
    root: Path,
    slug: str,
    ticket_specs: list[tuple[str, str, str, list[str], str, str]],
    *,
    with_git: bool = True,
) -> Path:
    """Create a feature workspace with issues/*.md and state.json v2."""
    root.mkdir(parents=True, exist_ok=True)
    if with_git:
        _init_git_repo(root, branch=f"feat/{slug}")

    feature_dir = root / ".scratch" / slug
    issues_dir = feature_dir / "issues"
    issues_dir.mkdir(parents=True, exist_ok=True)

    tickets_state: dict[str, TicketState] = {}
    for tid, filename, title, blockers, seam, status in ticket_specs:
        blocked_by_str = ", ".join(blockers) if blockers else "None"
        _write_ticket_md(
            issues_dir,
            filename,
            tid,
            title,
            status=status,
            blocked_by=blocked_by_str,
            seam=seam,
        )
        tickets_state[tid] = TicketState(
            file=filename,
            title=title,
            blockers=list(blockers),
            seam=seam,
            status=status,
        )

    state = FeatureState(
        schemaVersion=2,
        feature=slug,
        title=slug.replace("-", " ").title(),
        mission=f"Deliver {slug}.",
        branch=f"feat/{slug}",
        createdAt="2026-11-26T12:00:00Z",
        updatedAt="2026-11-26T12:00:00Z",
        activePhase="implementation",
        phases=_default_phases(slug, len(tickets_state)),
        tickets=tickets_state,
        reviewedCommits=[],
    )
    save_state(feature_dir, state)
    return feature_dir


class _FakeClock:
    def __init__(self, initial: float) -> None:
        self.now: float = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class TestSpawnerConstants(unittest.TestCase):
    def test_default_constants_match_contract(self) -> None:
        self.assertEqual(DEFAULT_STALL_TIMEOUT_SECONDS, 600)
        self.assertEqual(DEFAULT_HEARTBEAT_INTERVAL_SECONDS, 60.0)
        self.assertEqual(DEFAULT_POLL_INTERVAL_SECONDS, 2.0)


class TestMultiWaveLoop(unittest.TestCase):
    def test_mwave_01_sequential_three_wave_dag_drains_to_dag_complete(self) -> None:
        """[MWAVE-01] 3-ticket sequential DAG (01 -> 02 -> 03) auto-chains across 3 waves to DAG_COMPLETE."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "multi-wave-feat",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "ready-for-agent"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                    ("03", "03-third.md", "Third", ["02"], "src/third.py#run", "ready-for-agent"),
                ],
            )
            clock = _FakeClock(10_000.0)
            spawn_calls: list[list[str]] = []
            active_wave_polls: dict[str, int] = {}
            stream = io.StringIO()

            def fake_spawn(targets: list[str]) -> dict[str, str]:
                spawn_calls.append(list(targets))
                out: dict[str, str] = {}
                for tid in targets:
                    active_wave_polls[tid] = 0
                    out[tid] = f"conv-{tid}"
                return out

            def fake_sleep(seconds: float) -> None:
                clock.advance(seconds)
                state = load_state(feature_dir)
                for tid, tstate in state.tickets.items():
                    if tstate.status == "in-progress":
                        active_wave_polls[tid] = active_wave_polls.get(tid, 0) + 1
                        if active_wave_polls[tid] >= 2:
                            _commit_ticket_change(
                                root,
                                tid,
                                f"src/ticket_{tid}.py",
                                f"VALUE_{tid} = True\n",
                            )

            outcome: WaveLoopOutcome = run_multi_wave_loop(
                feature_dir,
                spawn_wave_fn=fake_spawn,
                clock_fn=clock,
                sleep_fn=fake_sleep,
                stream=stream,
                app_data_dir=root / "app_data",
            )

            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertEqual(outcome.waves_completed, 3)
            self.assertEqual(outcome.resolved_tickets, ["01", "02", "03"])
            self.assertEqual(spawn_calls, [["01"], ["02"], ["03"]])
            self.assertEqual(
                outcome.spawned_conversations,
                {"01": "conv-01", "02": "conv-02", "03": "conv-03"},
            )
            self.assertIn("DAG_COMPLETE", outcome.diagnostic)
            final_state = load_state(feature_dir)
            self.assertTrue(all(t.status == "resolved" for t in final_state.tickets.values()))
            task_graph = (feature_dir / "task-graph.md").read_text(encoding="utf-8")
            self.assertIn("✅ resolved", task_graph)

    def test_obs_01_multi_source_inactivity_probe_and_progress_heartbeat(self) -> None:
        """[OBS-01] Freshest mtime across sources wins and heartbeat matches exact [PROGRESS] format."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "obs-feat",
                [
                    ("02", "02-worker.md", "Worker", [], "src/worker.py#run", "in-progress"),
                ],
                with_git=False,
            )
            app_data = root / "antigravity"
            transcript = resolve_transcript_path("conv-1234", app_data_dir=app_data)
            self.assertIsNotNone(transcript)
            assert transcript is not None
            transcript.parent.mkdir(parents=True, exist_ok=True)
            transcript.write_text('{"event": "tool_call"}\n', encoding="utf-8")

            exec_state = feature_dir / "execution-state.json"
            exec_state.write_text(
                json.dumps({"activeStage": "STAGE_2_BUILDER"}) + "\n",
                encoding="utf-8",
            )
            stage1_file = feature_dir / "stage1-02.md"
            stage1_file.write_text("# Stage 1\n", encoding="utf-8")

            now = 1_700_000_500.0
            started_at = now - 420.0  # 7 minutes elapsed

            # Older timestamps on state.json, execution-state.json, ticket file, stage1 file
            for path, age in (
                (feature_dir / "state.json", 120.0),
                (exec_state, 90.0),
                (feature_dir / "issues" / "02-worker.md", 150.0),
                (stage1_file, 60.0),
            ):
                ts = now - age
                os.utime(path, (ts, ts))

            # Freshest timestamp (12s ago) on transcript.jsonl
            transcript_ts = now - 12.0
            os.utime(transcript, (transcript_ts, transcript_ts))

            probe: ActivityProbeResult = probe_worker_activity(
                feature_dir,
                "02",
                "conv-1234",
                started_at=started_at,
                now=now,
                app_data_dir=app_data,
                workspace_root=root,
            )
            self.assertEqual(probe.ticket_id, "02")
            self.assertEqual(probe.stage, "STAGE_2_BUILDER")
            self.assertAlmostEqual(probe.last_activity_ts, transcript_ts, places=3)
            self.assertAlmostEqual(probe.inactivity_seconds, 12.0, places=3)
            self.assertAlmostEqual(probe.elapsed_seconds, 420.0, places=3)
            self.assertEqual(probe.source, "transcript.jsonl")
            self.assertEqual(probe.transcript_path, transcript)

            hb = format_progress_heartbeat(probe)
            self.assertEqual(
                hb,
                "[PROGRESS] Ticket 02 | stage=STAGE_2_BUILDER | last_tool=12s ago | elapsed=7m",
            )

            # Verify AGY_APP_DATA_DIR environment override works when app_data_dir=None
            prev_env = os.environ.get("AGY_APP_DATA_DIR")
            try:
                os.environ["AGY_APP_DATA_DIR"] = str(app_data)
                env_resolved = resolve_transcript_path("conv-1234")
                self.assertEqual(env_resolved, transcript)
            finally:
                if prev_env is None:
                    os.environ.pop("AGY_APP_DATA_DIR", None)
                else:
                    os.environ["AGY_APP_DATA_DIR"] = prev_env

    def test_obs_02_healthy_long_running_worker_exceeding_3600s_no_false_stall(self) -> None:
        """[OBS-02] Healthy worker running 4000s (>3600s) with advancing transcript.jsonl never stalls."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "long-worker",
                [
                    ("01", "01-long.md", "Long Task", [], "src/long.py#run", "in-progress"),
                ],
                with_git=False,
            )
            app_data = root / "antigravity"
            transcript = resolve_transcript_path("conv-long-1", app_data_dir=app_data)
            assert transcript is not None
            transcript.parent.mkdir(parents=True, exist_ok=True)
            transcript.write_text('{"init": true}\n', encoding="utf-8")

            (feature_dir / "execution-state.json").write_text(
                json.dumps({"activeStage": "STAGE_2_BUILDER"}) + "\n",
                encoding="utf-8",
            )

            t0 = 1_700_000_000.0
            clock = _FakeClock(t0)
            os.utime(transcript, (t0, t0))
            last_transcript_touch = t0
            stream = io.StringIO()

            def fake_sleep(seconds: float) -> None:
                nonlocal last_transcript_touch
                clock.advance(seconds)
                elapsed = clock.now - t0
                if (clock.now - last_transcript_touch) >= 30.0:
                    last_transcript_touch = clock.now
                    os.utime(transcript, (clock.now, clock.now))
                if elapsed >= 4000.0:
                    st = load_state(feature_dir)
                    st.tickets["01"].status = "resolved"
                    st.tickets["01"].commitSha = "a" * 40
                    save_state(feature_dir, st)
                    _write_ticket_md(
                        feature_dir / "issues",
                        "01-long.md",
                        "01",
                        "Long Task",
                        status="resolved",
                        seam="src/long.py#run",
                    )
                    (feature_dir / "execution-state.json").write_text(
                        json.dumps(
                            {
                                "ticketId": "01",
                                "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
                                "5_commit_and_resolve": "COMPLETED",
                            }
                        )
                        + "\n",
                        encoding="utf-8",
                    )
                    with transcript.open("a", encoding="utf-8") as tf:
                        tf.write(
                            json.dumps(
                                {
                                    "source": "MODEL",
                                    "type": "PLANNER_RESPONSE",
                                    "status": "DONE",
                                    "tool_calls": [],
                                }
                            )
                            + "\n"
                        )

            outcome = run_multi_wave_loop(
                feature_dir,
                clock_fn=clock,
                sleep_fn=fake_sleep,
                stream=stream,
                app_data_dir=app_data,
                stall_timeout=600,
                heartbeat_interval=60.0,
                poll_interval=10.0,
                max_wall_timeout=None,
                initial_spawned_conversations={"01": "conv-long-1"},
            )

            output = stream.getvalue()
            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertNotIn("[STALL_DETECTED]", output)
            self.assertNotIn("WATCH_TIMEOUT", output)
            self.assertIn("[PROGRESS] Ticket 01 | stage=STAGE_2_BUILDER |", output)
            self.assertIn("elapsed=66m", output)

    def test_err_mwave_01_a_genuine_inactivity_stall_wakes_with_recovery(self) -> None:
        """[ERR-MWAVE-01a] Zero activity updates for >= stall_timeout emits [STALL_DETECTED] + unclaim command."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "stall-feat",
                [
                    ("01", "01-stalled.md", "Stalled", [], "src/stall.py#run", "in-progress"),
                ],
                with_git=False,
            )
            t0 = 1_700_000_000.0
            for f in (
                feature_dir / "state.json",
                feature_dir / "issues" / "01-stalled.md",
            ):
                os.utime(f, (t0, t0))

            clock = _FakeClock(t0)
            stream = io.StringIO()

            def fake_sleep(seconds: float) -> None:
                clock.advance(seconds)

            outcome = run_multi_wave_loop(
                feature_dir,
                clock_fn=clock,
                sleep_fn=fake_sleep,
                stream=stream,
                app_data_dir=root / "antigravity",
                stall_timeout=600,
                heartbeat_interval=120.0,
                poll_interval=50.0,
                initial_spawned_conversations={"01": "conv-stall"},
            )

            self.assertEqual(outcome.status, "STALL_DETECTED")
            self.assertEqual(outcome.exit_code, 0)
            self.assertIn("[STALL_DETECTED]", outcome.diagnostic)
            self.assertIn("agy-matt claim 01 --unclaim --feature stall-feat", outcome.diagnostic)
            self.assertIn("[STALL_DETECTED]", stream.getvalue())

    def test_err_mwave_01_b_invalid_stall_timeout_fails_fast(self) -> None:
        """[ERR-MWAVE-01b] stall_timeout <= 0 aborts immediately with exit 1 and [ERR-CONFIG-FAILED]."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "bad-config",
                [("01", "01-task.md", "Task", [], "src/a.py#f", "ready-for-agent")],
                with_git=False,
            )
            for invalid_val in (0, -10):
                with self.subTest(stall_timeout=invalid_val):
                    stream = io.StringIO()
                    outcome = run_multi_wave_loop(
                        feature_dir,
                        stream=stream,
                        stall_timeout=invalid_val,
                    )
                    self.assertEqual(outcome.status, "ERROR")
                    self.assertEqual(outcome.exit_code, 1)
                    self.assertIn("[ERR-CONFIG-FAILED]", outcome.diagnostic)

    def test_err_mwave_01_c_deadlock_and_cycle_fail_fast(self) -> None:
        """[ERR-MWAVE-01c] Cyclic DAG or unresolved deadlock with empty frontier & active sets exits 1."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            cycle_dir = _setup_feature_workspace(
                root / "cycle_ws",
                "cycle-feat",
                [
                    ("01", "01-a.md", "A", ["02"], "src/a.py#a", "ready-for-agent"),
                    ("02", "02-b.md", "B", ["01"], "src/b.py#b", "ready-for-agent"),
                ],
                with_git=False,
            )
            stream_cycle = io.StringIO()
            cycle_outcome = run_multi_wave_loop(cycle_dir, stream=stream_cycle)
            self.assertEqual(cycle_outcome.status, "DEADLOCK")
            self.assertEqual(cycle_outcome.exit_code, 1)
            self.assertTrue(
                "[ERR-DAG-CYCLE]" in cycle_outcome.diagnostic
                or "[ERR-WAVE-DEADLOCK]" in cycle_outcome.diagnostic
            )

            deadlock_dir = _setup_feature_workspace(
                root / "deadlock_ws",
                "deadlock-feat",
                [
                    ("01", "01-esc.md", "Escalated", [], "src/a.py#a", "wontfix"),
                    ("02", "02-dep.md", "Blocked", ["01"], "src/b.py#b", "ready-for-agent"),
                ],
                with_git=False,
            )
            stream_deadlock = io.StringIO()
            deadlock_outcome = run_multi_wave_loop(deadlock_dir, stream=stream_deadlock)
            self.assertEqual(deadlock_outcome.status, "DEADLOCK")
            self.assertEqual(deadlock_outcome.exit_code, 1)
            self.assertIn("[ERR-WAVE-DEADLOCK]", deadlock_outcome.diagnostic)

    def test_err_mwave_01_d_wave2_spawn_failure_rolls_back_claim_preserving_wave1(self) -> None:
        """[ERR-MWAVE-01d] Wave 2 spawn failure aborts with [ERR-SPAWN-FAILED], unclaims 02, preserves 01."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "spawn-fail-feat",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "ready-for-agent"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                ],
            )
            clock = _FakeClock(10_000.0)
            stream = io.StringIO()

            def failing_wave2_spawn(targets: list[str]) -> dict[str, str]:
                if targets == ["01"]:
                    _commit_ticket_change(root, "01", "src/first.py", "DONE = 1\n")
                    return {"01": "conv-01"}
                raise RuntimeError("agentapi connection refused")

            outcome = run_multi_wave_loop(
                feature_dir,
                spawn_wave_fn=failing_wave2_spawn,
                clock_fn=clock,
                sleep_fn=lambda s: clock.advance(s),
                stream=stream,
                app_data_dir=root / "antigravity",
            )

            self.assertEqual(outcome.status, "ERROR")
            self.assertEqual(outcome.exit_code, 1)
            self.assertIn("[ERR-SPAWN-FAILED]", outcome.diagnostic)

            state = load_state(feature_dir)
            self.assertEqual(state.tickets["01"].status, "resolved")
            self.assertEqual(state.tickets["02"].status, "ready-for-agent")
            self.assertIsNone(state.tickets["02"].claimedBy)
            ticket2_md = (feature_dir / "issues" / "02-second.md").read_text(encoding="utf-8")
            self.assertIn("**Status:** ready-for-agent", ticket2_md)

    def test_err_obs_01_graceful_degradation_missing_eacces_traversal_corrupt_json(self) -> None:
        """[ERR-OBS-01] Path traversal, symlink escape, missing/chmod-000 transcript, and corrupt JSON degrade cleanly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            app_data = root / "antigravity"
            brain_dir = app_data / "brain"
            brain_dir.mkdir(parents=True)

            # 1. Path traversal / invalid IDs rejected without touching outside paths
            for bad_id in (
                "../../etc/passwd",
                "../outside",
                "conv/sub",
                "conv\\sub",
                "bad\x00id",
                ".",
                "..",
                "",
                None,
            ):
                self.assertIsNone(resolve_transcript_path(bad_id, app_data_dir=app_data))

            # Escaping symlink rejected
            outside_dir = root / "outside_secret"
            outside_dir.mkdir()
            evil_link = brain_dir / "conv-evil"
            evil_link.symlink_to(outside_dir)
            self.assertIsNone(resolve_transcript_path("conv-evil", app_data_dir=app_data))

            # 2. Missing transcript.jsonl + corrupt execution-state.json -> degrades cleanly to state.json
            feature_dir = _setup_feature_workspace(
                root,
                "degrade-feat",
                [("01", "01-task.md", "Task", [], "src/a.py#run", "in-progress")],
                with_git=False,
            )
            exec_state = feature_dir / "execution-state.json"
            exec_state.write_text("{truncated-invalid-json", encoding="utf-8")

            now = 1_700_000_200.0
            state_ts = now - 25.0
            exec_ts = now - 50.0
            ticket_ts = now - 80.0
            os.utime(feature_dir / "state.json", (state_ts, state_ts))
            os.utime(exec_state, (exec_ts, exec_ts))
            os.utime(feature_dir / "issues" / "01-task.md", (ticket_ts, ticket_ts))

            probe_missing = probe_worker_activity(
                feature_dir,
                "01",
                "conv-missing",
                started_at=now - 180.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=root,
            )
            self.assertEqual(probe_missing.stage, "unknown")
            self.assertEqual(probe_missing.source, "state.json")
            self.assertAlmostEqual(probe_missing.last_activity_ts, state_ts, places=3)
            self.assertAlmostEqual(probe_missing.inactivity_seconds, 25.0, places=3)

            # Traversal conv ID inside probe_worker_activity also degrades cleanly
            probe_traversal = probe_worker_activity(
                feature_dir,
                "01",
                "../../etc/passwd",
                started_at=now - 180.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=root,
            )
            self.assertIsNone(probe_traversal.transcript_path)
            self.assertEqual(probe_traversal.stage, "unknown")
            self.assertAlmostEqual(probe_traversal.last_activity_ts, state_ts, places=3)

            # 3. chmod 000 on logs directory & execution-state.json -> EACCES caught silently
            logs_dir = brain_dir / "conv-eacces" / ".system_generated" / "logs"
            logs_dir.mkdir(parents=True)
            locked_transcript = logs_dir / "transcript.jsonl"
            locked_transcript.write_text('{"x":1}\n', encoding="utf-8")
            os.chmod(locked_transcript, 0)
            os.chmod(logs_dir, 0)
            os.chmod(exec_state, 0)
            try:
                probe_eacces = probe_worker_activity(
                    feature_dir,
                    "01",
                    "conv-eacces",
                    started_at=now - 180.0,
                    now=now,
                    app_data_dir=app_data,
                    workspace_root=root,
                )
                self.assertEqual(probe_eacces.stage, "unknown")
                self.assertAlmostEqual(probe_eacces.inactivity_seconds, 25.0, places=3)
            finally:
                os.chmod(logs_dir, stat.S_IRWXU)
                os.chmod(locked_transcript, stat.S_IRUSR | stat.S_IWUSR)
                os.chmod(exec_state, stat.S_IRUSR | stat.S_IWUSR)

    def test_edge_mwave_01_a_single_wave_exits_after_wave1(self) -> None:
        """[EDGE-MWAVE-01a] single_wave=True exits 0 (SINGLE_WAVE_COMPLETE) after Wave 1 without spawning Wave 2."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "single-wave-feat",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "ready-for-agent"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                ],
            )
            clock = _FakeClock(10_000.0)
            spawn_calls: list[list[str]] = []
            stream = io.StringIO()

            def fake_spawn(targets: list[str]) -> dict[str, str]:
                spawn_calls.append(list(targets))
                for tid in targets:
                    _commit_ticket_change(root, tid, f"src/t_{tid}.py", "OK = 1\n")
                return {tid: f"conv-{tid}" for tid in targets}

            outcome = run_multi_wave_loop(
                feature_dir,
                spawn_wave_fn=fake_spawn,
                clock_fn=clock,
                sleep_fn=lambda s: clock.advance(s),
                stream=stream,
                app_data_dir=root / "antigravity",
                single_wave=True,
            )

            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(outcome.status, "SINGLE_WAVE_COMPLETE")
            self.assertEqual(outcome.waves_completed, 1)
            self.assertEqual(outcome.resolved_tickets, ["01"])
            self.assertEqual(spawn_calls, [["01"]])
            st = load_state(feature_dir)
            self.assertEqual(st.tickets["01"].status, "resolved")
            self.assertEqual(st.tickets["02"].status, "ready-for-agent")

    def test_edge_mwave_01_b_wave2_seam_collision_defers_to_wave3(self) -> None:
        """[EDGE-MWAVE-01b] Colliding Wave 2 tickets 02 & 03 spawn 02 in Wave 2 then 03 in Wave 3."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "collision-waves",
                [
                    ("01", "01-init.md", "Init", [], "src/init.py#setup", "ready-for-agent"),
                    ("02", "02-part-a.md", "Part A", ["01"], "src/shared.py#func_a", "ready-for-agent"),
                    ("03", "03-part-b.md", "Part B", ["01"], "src/shared.py#func_b", "ready-for-agent"),
                ],
            )
            clock = _FakeClock(10_000.0)
            spawn_calls: list[list[str]] = []
            stream = io.StringIO()

            def fake_spawn(targets: list[str]) -> dict[str, str]:
                spawn_calls.append(list(targets))
                return {tid: f"conv-{tid}" for tid in targets}

            def fake_sleep(seconds: float) -> None:
                clock.advance(seconds)
                st = load_state(feature_dir)
                for tid, tstate in st.tickets.items():
                    if tstate.status == "in-progress":
                        _commit_ticket_change(root, tid, f"src/work_{tid}.py", "X = 1\n")

            outcome = run_multi_wave_loop(
                feature_dir,
                spawn_wave_fn=fake_spawn,
                clock_fn=clock,
                sleep_fn=fake_sleep,
                stream=stream,
                app_data_dir=root / "antigravity",
                allow_shared_tree=True,
                max_concurrency=3,
            )

            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertEqual(outcome.waves_completed, 3)
            self.assertEqual(outcome.resolved_tickets, ["01", "02", "03"])
            self.assertEqual(spawn_calls, [["01"], ["02"], ["03"]])

    def test_edge_mwave_02_partial_wave_completion_preserves_sibling_and_advances(self) -> None:
        """[EDGE-MWAVE-02] When 01 resolves while 02 stays in-progress, 02 keeps monitoring and 03 spawns."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "partial-wave",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent"),
                    ("02", "02-beta.md", "Beta", [], "src/beta.py#run", "ready-for-agent"),
                    ("03", "03-gamma.md", "Gamma", ["01"], "src/gamma.py#run", "ready-for-agent"),
                ],
            )
            clock = _FakeClock(10_000.0)
            spawn_calls: list[list[str]] = []
            poll_step = 0
            stream = io.StringIO()

            def fake_spawn(targets: list[str]) -> dict[str, str]:
                spawn_calls.append(list(targets))
                return {tid: f"conv-{tid}" for tid in targets}

            def fake_sleep(seconds: float) -> None:
                nonlocal poll_step
                clock.advance(seconds)
                poll_step += 1
                if poll_step == 1:
                    # Resolve 01 while 02 remains in-progress
                    _commit_ticket_change(root, "01", "src/alpha.py", "A = 1\n")
                elif poll_step == 2:
                    # Now 03 has been spawned alongside active 02; resolve both 02 and 03
                    _commit_ticket_change(root, "02", "src/beta.py", "B = 1\n")
                    _commit_ticket_change(root, "03", "src/gamma.py", "C = 1\n")

            outcome = run_multi_wave_loop(
                feature_dir,
                spawn_wave_fn=fake_spawn,
                clock_fn=clock,
                sleep_fn=fake_sleep,
                stream=stream,
                app_data_dir=root / "antigravity",
                allow_shared_tree=True,
                max_concurrency=2,
            )

            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertEqual(outcome.resolved_tickets, ["01", "02", "03"])
            # 02 was spawned once (never double-claimed), and 03 spawned as soon as 01 freed a slot
            self.assertEqual(spawn_calls, [["01", "02"], ["03"]])
            self.assertEqual(
                outcome.spawned_conversations,
                {"01": "conv-01", "02": "conv-02", "03": "conv-03"},
            )

    def test_safe_concurrency_default_caps_wave_without_allow_shared_tree(self) -> None:
        """Without allow_shared_tree, max_concurrency > 1 still caps each wave to 1 ticket."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "safe-conc",
                [
                    ("01", "01-a.md", "A", [], "src/a.py#a", "ready-for-agent"),
                    ("02", "02-b.md", "B", [], "src/b.py#b", "ready-for-agent"),
                ],
            )
            clock = _FakeClock(10_000.0)
            spawn_calls: list[list[str]] = []
            stream = io.StringIO()

            def fake_spawn(targets: list[str]) -> dict[str, str]:
                spawn_calls.append(list(targets))
                for tid in targets:
                    _commit_ticket_change(root, tid, f"src/f_{tid}.py", "OK = 1\n")
                return {tid: f"conv-{tid}" for tid in targets}

            outcome = run_multi_wave_loop(
                feature_dir,
                spawn_wave_fn=fake_spawn,
                clock_fn=clock,
                sleep_fn=lambda s: clock.advance(s),
                stream=stream,
                app_data_dir=root / "antigravity",
                allow_shared_tree=False,
                max_concurrency=3,
            )

            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertEqual(spawn_calls, [["01"], ["02"]])

    def test_explicit_max_wall_timeout_and_empty_spawn_return_rollback(self) -> None:
        """Explicit max_wall_timeout is honored and empty spawn_wave_fn return rolls back claims."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "wall-timeout",
                [("01", "01-a.md", "A", [], "src/a.py#a", "in-progress")],
                with_git=False,
            )
            t0 = 1_700_000_000.0
            clock = _FakeClock(t0)
            stream = io.StringIO()

            app_data = root / "antigravity"
            transcript = resolve_transcript_path("conv-wt", app_data_dir=app_data)
            assert transcript is not None
            transcript.parent.mkdir(parents=True, exist_ok=True)
            transcript.write_text('{"ok": true}\n', encoding="utf-8")
            os.utime(transcript, (t0, t0))

            def active_sleep(seconds: float) -> None:
                clock.advance(seconds)
                os.utime(transcript, (clock.now, clock.now))

            wt_outcome = run_multi_wave_loop(
                feature_dir,
                clock_fn=clock,
                sleep_fn=active_sleep,
                stream=stream,
                app_data_dir=app_data,
                stall_timeout=600,
                poll_interval=20.0,
                max_wall_timeout=100.0,
                initial_spawned_conversations={"01": "conv-wt"},
            )
            self.assertEqual(wt_outcome.status, "WATCH_TIMEOUT")
            self.assertEqual(wt_outcome.exit_code, 0)
            self.assertIn("WATCH_TIMEOUT", wt_outcome.diagnostic)

            # Empty return from spawn_wave_fn rolls back claim
            feat2 = _setup_feature_workspace(
                root / "empty_spawn_ws",
                "empty-spawn",
                [("01", "01-a.md", "A", [], "src/a.py#a", "ready-for-agent")],
                with_git=False,
            )
            err_outcome = run_multi_wave_loop(
                feat2,
                spawn_wave_fn=lambda _targets: {},
                clock_fn=_FakeClock(t0),
                sleep_fn=lambda s: None,
                stream=io.StringIO(),
            )
            self.assertEqual(err_outcome.status, "ERROR")
            self.assertEqual(err_outcome.exit_code, 1)
            self.assertIn("[ERR-SPAWN-FAILED]", err_outcome.diagnostic)
            self.assertEqual(load_state(feat2).tickets["01"].status, "ready-for-agent")

    def test_symlink_transcript_escape_and_git_stage_fallback_probe(self) -> None:
        """Symlinked transcript.jsonl escaping brain/ returns None; git/stage fallback keys work."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            app_data = root / "antigravity"
            logs_dir = app_data / "brain" / "conv-sym" / ".system_generated" / "logs"
            logs_dir.mkdir(parents=True)
            secret = root / "outside.txt"
            secret.write_text("secret\n", encoding="utf-8")
            (logs_dir / "transcript.jsonl").symlink_to(secret)
            self.assertIsNone(resolve_transcript_path("conv-sym", app_data_dir=app_data))

            feature_dir = _setup_feature_workspace(
                root / "git_probe_ws",
                "git-probe",
                [("01", "01-git.md", "Git", [], "pkg/git.py#run", "in-progress")],
                with_git=True,
            )
            exec_state = feature_dir / "execution-state.json"
            exec_state.write_text(json.dumps({"stage": "STAGE_3_REVIEW"}) + "\n", encoding="utf-8")

            ws = root / "git_probe_ws"
            dirty = ws / "src" / "dirty.py"
            dirty.parent.mkdir(parents=True, exist_ok=True)
            dirty.write_text("X = 42\n", encoding="utf-8")

            now = os.stat(dirty).st_mtime + 5.0
            for old_f in (
                feature_dir / "state.json",
                exec_state,
                feature_dir / "issues" / "01-git.md",
            ):
                os.utime(old_f, (now - 300.0, now - 300.0))

            probe = probe_worker_activity(
                feature_dir,
                "01",
                None,
                started_at=now - 120.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=ws,
            )
            self.assertEqual(probe.stage, "STAGE_3_REVIEW")
            self.assertEqual(probe.source, "git")
            self.assertAlmostEqual(probe.inactivity_seconds, 5.0, places=2)
            self.assertEqual(
                format_progress_heartbeat(probe),
                "[PROGRESS] Ticket 01 | stage=STAGE_3_REVIEW | last_tool=5s ago | elapsed=2m",
            )

    def test_wave2_spawn_writes_claim_token_and_rollback_cleans_it(self) -> None:
        """Wave 2+ claims must emit .spawn_claim_<tid> before spawn and clean it on rollback."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "wave-claim-token",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "ready-for-agent"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                ],
            )
            clock = _FakeClock(20_000.0)
            observed_token_exists_in_wave2 = False

            def spawn_wave(targets: list[str]) -> dict[str, str]:
                nonlocal observed_token_exists_in_wave2
                tid = targets[0]
                if tid == "02":
                    observed_token_exists_in_wave2 = (feature_dir / ".spawn_claim_02").is_file()
                _commit_ticket_change(root, tid, f"src/{tid}.py", f"VAL = {tid!r}\n")
                return {tid: f"conv-{tid}"}

            outcome = run_multi_wave_loop(
                feature_dir,
                spawn_wave_fn=spawn_wave,
                clock_fn=clock,
                sleep_fn=lambda s: clock.advance(s),
                stream=io.StringIO(),
                app_data_dir=root / "antigravity",
            )
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertTrue(
                observed_token_exists_in_wave2,
                "Expected .spawn_claim_02 to exist when Wave 2 worker tab spawns",
            )

            # On spawn failure, rollback must also delete .spawn_claim_<tid>
            fail_root = root / "rollback_ws"
            fail_feat = _setup_feature_workspace(
                fail_root,
                "wave-claim-rollback",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "ready-for-agent"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                ],
            )

            def failing_wave2(targets: list[str]) -> dict[str, str]:
                if targets == ["01"]:
                    _commit_ticket_change(fail_root, "01", "src/first.py", "DONE = 1\n")
                    return {"01": "conv-01"}
                raise RuntimeError("agentapi down")

            fail_outcome = run_multi_wave_loop(
                fail_feat,
                spawn_wave_fn=failing_wave2,
                clock_fn=clock,
                sleep_fn=lambda s: clock.advance(s),
                stream=io.StringIO(),
                app_data_dir=fail_root / "antigravity",
            )
            self.assertEqual(fail_outcome.status, "ERROR")
            self.assertFalse((fail_feat / ".spawn_claim_02").exists())

    def test_probe_ignores_stale_execution_state_for_different_ticket(self) -> None:
        """execution-state.json belonging to another ticket must not leak stage or mtime."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "exec-filter",
                [
                    ("03", "03-prev.md", "Prev", [], "src/prev.py#run", "resolved"),
                    ("04", "04-curr.md", "Curr", ["03"], "src/curr.py#run", "in-progress"),
                ],
                with_git=False,
            )
            exec_state = feature_dir / "execution-state.json"
            exec_state.write_text(
                json.dumps({"ticket": "03", "activeStage": "STAGE_5_COMMIT_AND_RESOLVE"}) + "\n",
                encoding="utf-8",
            )

            now = 1_700_001_000.0
            os.utime(exec_state, (now - 5.0, now - 5.0))
            os.utime(feature_dir / "state.json", (now - 60.0, now - 60.0))
            os.utime(feature_dir / "issues" / "04-curr.md", (now - 120.0, now - 120.0))

            stale_probe = probe_worker_activity(
                feature_dir,
                "04",
                None,
                started_at=now - 90.0,
                now=now,
                app_data_dir=root / "antigravity",
                workspace_root=root,
            )
            self.assertEqual(stale_probe.stage, "unknown")
            self.assertEqual(stale_probe.source, "state.json")
            self.assertAlmostEqual(stale_probe.inactivity_seconds, 60.0, places=3)

            exec_state.write_text(
                json.dumps({"ticketId": "4", "activeStage": "STAGE_2_BUILDER"}) + "\n",
                encoding="utf-8",
            )
            os.utime(exec_state, (now - 5.0, now - 5.0))

            active_probe = probe_worker_activity(
                feature_dir,
                "04",
                None,
                started_at=now - 90.0,
                now=now,
                app_data_dir=root / "antigravity",
                workspace_root=root,
            )
            self.assertEqual(active_probe.stage, "STAGE_2_BUILDER")
            self.assertEqual(active_probe.source, "execution-state.json")
            self.assertAlmostEqual(active_probe.inactivity_seconds, 5.0, places=3)


class TestWorkerQuiescenceGate(unittest.TestCase):
    def test_quiesce_01_is_worker_quiescent_contract_and_reexport(self) -> None:
        """[QUIESCE-01] Validates is_worker_quiescent across transcript.jsonl, execution-state.json, and re-export."""
        self.assertIs(pkg_is_worker_quiescent, is_worker_quiescent)
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "quiesce-unit",
                [("01", "01-task.md", "Task", [], "src/a.py#run", "resolved")],
                with_git=False,
            )
            app_data = root / "antigravity"
            transcript = resolve_transcript_path("conv-q1", app_data_dir=app_data)
            assert transcript is not None
            transcript.parent.mkdir(parents=True, exist_ok=True)

            # 1. Transcript ending in GENERIC tool result -> False
            transcript.write_text(
                json.dumps({"source": "SYSTEM", "type": "GENERIC", "status": "DONE"}) + "\n",
                encoding="utf-8",
            )
            self.assertFalse(is_worker_quiescent(feature_dir, "01", "conv-q1", app_data_dir=app_data))

            # 2. Transcript ending in PLANNER_RESPONSE with non-empty tool_calls -> False
            with transcript.open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {
                            "source": "MODEL",
                            "type": "PLANNER_RESPONSE",
                            "status": "DONE",
                            "tool_calls": [{"name": "run_command"}],
                        }
                    )
                    + "\n"
                )
            self.assertFalse(is_worker_quiescent(feature_dir, "01", "conv-q1", app_data_dir=app_data))

            # 3. Transcript ending in PLANNER_RESPONSE with status != DONE -> False
            with transcript.open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {
                            "source": "MODEL",
                            "type": "PLANNER_RESPONSE",
                            "status": "IN_PROGRESS",
                            "tool_calls": [],
                        }
                    )
                    + "\n"
                )
            self.assertFalse(is_worker_quiescent(feature_dir, "01", "conv-q1", app_data_dir=app_data))

            # 4. Transcript ending in MODEL / PLANNER_RESPONSE / DONE with empty tool_calls -> True
            with transcript.open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {
                            "source": "MODEL",
                            "type": "PLANNER_RESPONSE",
                            "status": "DONE",
                            "tool_calls": [],
                        }
                    )
                    + "\n\n"
                )
            self.assertTrue(is_worker_quiescent(feature_dir, "01", "conv-q1", app_data_dir=app_data))

            # 5. Transcript absent tool_calls key -> True
            transcript.write_text(
                json.dumps({"source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE"}) + "\n",
                encoding="utf-8",
            )
            self.assertTrue(is_worker_quiescent(feature_dir, "01", "conv-q1", app_data_dir=app_data))

            # 6. Readable DONE transcript overrides mid-stage execution-state.json
            exec_state = feature_dir / "execution-state.json"
            exec_state.write_text(
                json.dumps(
                    {
                        "ticketId": "01",
                        "activeStage": "STAGE_4_DOUBLE_VERIFY",
                        "5_commit_and_resolve": "PENDING",
                    }
                ),
                encoding="utf-8",
            )
            self.assertTrue(is_worker_quiescent(feature_dir, "01", "conv-q1", app_data_dir=app_data))

            # 7. Without transcript, mid-stage execution-state.json owned by ticket -> False
            transcript.unlink()
            for active_stage, stage5, expected in (
                ("STAGE_1_PREFLIGHT", "PENDING", False),
                ("STAGE_2_BUILDER", "PENDING", False),
                ("STAGE_3_ADAPTIVE_REVIEW", "PENDING", False),
                ("STAGE_4_DOUBLE_VERIFY", "PENDING", False),
                ("STAGE_5_COMMIT_AND_RESOLVE", "IN_PROGRESS", False),
                ("STAGE_5_COMMIT_AND_RESOLVE", "COMPLETED", True),
            ):
                exec_state.write_text(
                    json.dumps(
                        {
                            "ticketId": "01",
                            "activeStage": active_stage,
                            "stages": {"5_commit_and_resolve": stage5},
                        }
                    ),
                    encoding="utf-8",
                )
                self.assertEqual(
                    is_worker_quiescent(feature_dir, "01", "conv-q1", app_data_dir=app_data),
                    expected,
                    msg=f"Failed for stage={active_stage}, stage5={stage5}",
                )

            # 8. execution-state.json belonging to another ticket does not block
            exec_state.write_text(
                json.dumps({"ticket": "02", "activeStage": "STAGE_2_BUILDER"}),
                encoding="utf-8",
            )
            self.assertTrue(is_worker_quiescent(feature_dir, "01", "conv-q1", app_data_dir=app_data))

    def test_quiesce_01_multi_wave_waits_for_quiescence_before_spawning_wave2_and_dag_complete(self) -> None:
        """[QUIESCE-01] run_multi_wave_loop waits for worker quiescence after commit before spawning Wave 2 or exiting."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "quiesce-wave",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "ready-for-agent"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                ],
            )
            app_data = root / "antigravity"
            clock = _FakeClock(1_700_000_000.0)
            spawn_calls: list[list[str]] = []
            poll_count = 0
            saw_01_resolved_before_wave2 = False

            def fake_spawn(targets: list[str]) -> dict[str, str]:
                spawn_calls.append(list(targets))
                convs: dict[str, str] = {}
                for tid in targets:
                    cid = f"conv-{tid}"
                    convs[tid] = cid
                    t_path = resolve_transcript_path(cid, app_data_dir=app_data)
                    assert t_path is not None
                    t_path.parent.mkdir(parents=True, exist_ok=True)
                    t_path.write_text(
                        json.dumps({"source": "SYSTEM", "type": "GENERIC", "status": "DONE"}) + "\n",
                        encoding="utf-8",
                    )
                    os.utime(t_path, (clock.now, clock.now))
                    _commit_ticket_change(root, tid, f"src/{tid}.py", f"VAL = {tid!r}\n")
                return convs

            def fake_sleep(seconds: float) -> None:
                nonlocal poll_count, saw_01_resolved_before_wave2
                clock.advance(seconds)
                poll_count += 1
                st = load_state(feature_dir)
                if st.tickets["01"].status == "resolved" and len(spawn_calls) == 1:
                    saw_01_resolved_before_wave2 = True

                # Poll 1: ticket 01 still has tool_calls in transcript -> must NOT spawn 02 yet
                if poll_count == 1:
                    t1 = resolve_transcript_path("conv-01", app_data_dir=app_data)
                    assert t1 is not None
                    with t1.open("a", encoding="utf-8") as fh:
                        fh.write(
                            json.dumps(
                                {
                                    "source": "MODEL",
                                    "type": "PLANNER_RESPONSE",
                                    "status": "DONE",
                                    "tool_calls": [{"name": "agy-matt"}],
                                }
                            )
                            + "\n"
                        )
                    os.utime(t1, (clock.now, clock.now))
                # Poll 2: ticket 01 finishes its turn cleanly -> now Wave 2 (02) may spawn
                elif poll_count == 2:
                    t1 = resolve_transcript_path("conv-01", app_data_dir=app_data)
                    assert t1 is not None
                    with t1.open("a", encoding="utf-8") as fh:
                        fh.write(
                            json.dumps(
                                {
                                    "source": "MODEL",
                                    "type": "PLANNER_RESPONSE",
                                    "status": "DONE",
                                    "tool_calls": [],
                                }
                            )
                            + "\n"
                        )
                    os.utime(t1, (clock.now, clock.now))
                # Poll 4: ticket 02 finishes its turn cleanly -> now DAG_COMPLETE may return
                elif poll_count >= 4:
                    t2 = resolve_transcript_path("conv-02", app_data_dir=app_data)
                    assert t2 is not None
                    with t2.open("a", encoding="utf-8") as fh:
                        fh.write(
                            json.dumps(
                                {
                                    "source": "MODEL",
                                    "type": "PLANNER_RESPONSE",
                                    "status": "DONE",
                                }
                            )
                            + "\n"
                        )
                    os.utime(t2, (clock.now, clock.now))

            outcome = run_multi_wave_loop(
                feature_dir,
                spawn_wave_fn=fake_spawn,
                clock_fn=clock,
                sleep_fn=fake_sleep,
                stream=io.StringIO(),
                app_data_dir=app_data,
                poll_interval=2.0,
            )

            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(outcome.waves_completed, 2)
            self.assertEqual(spawn_calls, [["01"], ["02"]])
            self.assertTrue(saw_01_resolved_before_wave2)
            self.assertGreaterEqual(poll_count, 4)

            # Also verify single_wave=True defers SINGLE_WAVE_COMPLETE while execution-state.json is IN_PROGRESS
            sw_root = root / "sw_ws"
            sw_feat = _setup_feature_workspace(
                sw_root,
                "sw-quiesce",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "ready-for-agent"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                ],
            )
            sw_polls = 0

            def sw_spawn(targets: list[str]) -> dict[str, str]:
                (sw_feat / "execution-state.json").write_text(
                    json.dumps(
                        {
                            "ticketId": "01",
                            "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
                            "5_commit_and_resolve": "IN_PROGRESS",
                        }
                    ),
                    encoding="utf-8",
                )
                _commit_ticket_change(sw_root, targets[0], "src/sw1.py", "SW = 1\n")
                return {targets[0]: "conv-sw-01"}

            def sw_sleep(seconds: float) -> None:
                nonlocal sw_polls
                clock.advance(seconds)
                sw_polls += 1
                if sw_polls == 2:
                    (sw_feat / "execution-state.json").write_text(
                        json.dumps(
                            {
                                "ticketId": "01",
                                "activeStage": "STAGE_5_COMMIT_AND_RESOLVE",
                                "5_commit_and_resolve": "COMPLETED",
                            }
                        ),
                        encoding="utf-8",
                    )

            sw_outcome = run_multi_wave_loop(
                sw_feat,
                spawn_wave_fn=sw_spawn,
                clock_fn=clock,
                sleep_fn=sw_sleep,
                stream=io.StringIO(),
                app_data_dir=sw_root / "antigravity",
                single_wave=True,
            )
            self.assertEqual(sw_outcome.status, "SINGLE_WAVE_COMPLETE")
            self.assertEqual(sw_outcome.waves_completed, 1)
            self.assertGreaterEqual(sw_polls, 2)

    def test_err_quiesce_01_post_commit_non_quiescent_stall_triggers_stall_detected(self) -> None:
        """[ERR-QUIESCE-01] Worker stalling after committing without reaching quiescence triggers [STALL_DETECTED]."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "quiesce-stall",
                [("01", "01-stall.md", "Stall", [], "src/stall.py#run", "ready-for-agent")],
                with_git=False,
            )
            app_data = root / "antigravity"
            t0 = 1_700_000_000.0
            clock = _FakeClock(t0)
            stream = io.StringIO()

            def fake_spawn(targets: list[str]) -> dict[str, str]:
                t_path = resolve_transcript_path("conv-01", app_data_dir=app_data)
                assert t_path is not None
                t_path.parent.mkdir(parents=True, exist_ok=True)
                t_path.write_text(
                    json.dumps({"source": "SYSTEM", "type": "GENERIC", "status": "DONE"}) + "\n",
                    encoding="utf-8",
                )
                os.utime(t_path, (t0, t0))
                # Mark ticket resolved while transcript stays non-quiescent and frozen at t0
                st = load_state(feature_dir)
                st.tickets["01"].status = "resolved"
                st.tickets["01"].commitSha = "b" * 40
                save_state(feature_dir, st)
                _write_ticket_md(
                    feature_dir / "issues",
                    "01-stall.md",
                    "01",
                    "Stall",
                    status="resolved",
                    seam="src/stall.py#run",
                )
                os.utime(feature_dir / "state.json", (t0, t0))
                os.utime(feature_dir / "issues" / "01-stall.md", (t0, t0))
                return {"01": "conv-01"}

            outcome = run_multi_wave_loop(
                feature_dir,
                spawn_wave_fn=fake_spawn,
                clock_fn=clock,
                sleep_fn=lambda s: clock.advance(s),
                stream=stream,
                app_data_dir=app_data,
                stall_timeout=120.0,
                poll_interval=30.0,
            )

            self.assertEqual(outcome.status, "STALL_DETECTED")
            self.assertEqual(outcome.exit_code, 0)
            self.assertIn("[STALL_DETECTED]", outcome.diagnostic)
            self.assertIn("01", outcome.diagnostic)

    def test_edge_quiesce_01_corrupt_unreadable_and_absent_files_degrade_cleanly(self) -> None:
        """[EDGE-QUIESCE-01] Corrupt/unreadable/empty transcript.jsonl and absent files degrade cleanly to True."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            feature_dir = _setup_feature_workspace(
                root,
                "quiesce-edge",
                [("01", "01-edge.md", "Edge", [], "src/edge.py#run", "resolved")],
                with_git=False,
            )
            app_data = root / "antigravity"

            # 1. Absent transcript + absent execution-state -> True
            self.assertTrue(is_worker_quiescent(feature_dir, "01", "conv-absent", app_data_dir=app_data))

            # 2. Corrupt JSON transcript -> degrades cleanly to True
            t_corrupt = resolve_transcript_path("conv-corrupt", app_data_dir=app_data)
            assert t_corrupt is not None
            t_corrupt.parent.mkdir(parents=True, exist_ok=True)
            t_corrupt.write_text("{corrupt-json-line\n", encoding="utf-8")
            self.assertTrue(is_worker_quiescent(feature_dir, "01", "conv-corrupt", app_data_dir=app_data))

            # 3. Empty transcript -> degrades cleanly to True
            t_empty = resolve_transcript_path("conv-empty", app_data_dir=app_data)
            assert t_empty is not None
            t_empty.parent.mkdir(parents=True, exist_ok=True)
            t_empty.write_text("\n   \n", encoding="utf-8")
            self.assertTrue(is_worker_quiescent(feature_dir, "01", "conv-empty", app_data_dir=app_data))

            # 4. Unreadable (chmod 000) transcript -> degrades cleanly to True
            t_locked = resolve_transcript_path("conv-locked", app_data_dir=app_data)
            assert t_locked is not None
            t_locked.parent.mkdir(parents=True, exist_ok=True)
            t_locked.write_text(
                json.dumps({"source": "SYSTEM", "type": "GENERIC"}) + "\n",
                encoding="utf-8",
            )
            os.chmod(t_locked, 0)
            try:
                self.assertTrue(is_worker_quiescent(feature_dir, "01", "conv-locked", app_data_dir=app_data))
            finally:
                os.chmod(t_locked, stat.S_IRUSR | stat.S_IWUSR)

            # 5. Corrupt execution-state.json -> degrades cleanly to True
            (feature_dir / "execution-state.json").write_text("{bad", encoding="utf-8")
            self.assertTrue(is_worker_quiescent(feature_dir, "01", "conv-absent", app_data_dir=app_data))


def _write_fake_agentapi(bin_dir: Path, body: str, name: str = "agentapi") -> Path:
    bin_dir.mkdir(parents=True, exist_ok=True)
    script = bin_dir / name
    script.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    os.chmod(script, 0o755)
    return script


class TestSpawnerProductionParityAndAutoWatch(unittest.TestCase):
    """Public-seam tests for [SPAWN-PROD-01], [ERR-SPAWN-PROD-01], [EDGE-SPAWN-MODE-01], [AUTO-WATCH-01], [ERR-AUTO-WATCH-01], [EDGE-AUTO-WATCH-01]."""

    def test_spawn_prod_01_production_default_resolves_agentapi_via_path_and_spawns(self) -> None:
        """[SPAWN-PROD-01] Unset AGY_SPAWN_TABS/AGY_TEST_MODE/AGENTAPI_PATH/AGENTAPI_BIN spawns via PATH-resolved agentapi."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "ws"
            feature_dir = _setup_feature_workspace(
                root,
                "prod-parity",
                [("01", "01-core.md", "Core", [], "src/core.py#run", "ready-for-agent")],
            )
            fake_bin = Path(tmpdir) / "bin"
            log_file = Path(tmpdir) / "agentapi_calls.json"
            conv_uuid = "11111111-2222-3333-4444-555555555555"
            _write_fake_agentapi(
                fake_bin,
                (
                    "import json, sys\n"
                    f"with open({str(log_file)!r}, 'a', encoding='utf-8') as fh:\n"
                    "    fh.write(json.dumps(sys.argv) + '\\n')\n"
                    f"print(json.dumps({{'conversationId': {conv_uuid!r}}}))\n"
                ),
            )

            clean_env = {"PATH": str(fake_bin)}
            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                rc = spawn_main(
                    ["--frontier", "--feature", "prod-parity", "--root", str(root)],
                    env=clean_env,
                )

            self.assertEqual(rc, 0, msg=f"STDOUT={stdout_buf.getvalue()!r} STDERR={stderr_buf.getvalue()!r}")
            self.assertIn(conv_uuid, stdout_buf.getvalue())
            self.assertTrue(log_file.is_file(), "Expected PATH-resolved agentapi to be invoked")
            recorded_argv = json.loads(log_file.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(Path(recorded_argv[0]).resolve(), (fake_bin / "agentapi").resolve())
            self.assertIn("new-conversation", recorded_argv)
            self.assertFalse(any(a.startswith("--model") for a in recorded_argv))

            state = load_state(feature_dir)
            self.assertEqual(state.tickets["01"].status, "in-progress")
            self.assertTrue((feature_dir / ".spawn_claim_01").is_file())

            # Verify resolution precedence: executable > AGENTAPI_PATH > AGENTAPI_BIN > PATH
            bin_exec = _write_fake_agentapi(
                Path(tmpdir) / "prec_exec",
                "import json; print(json.dumps({'conversationId': 'aaaa1111-2222-3333-4444-555555555555'}))\n",
                name="exec_api",
            )
            bin_path = _write_fake_agentapi(
                Path(tmpdir) / "prec_path",
                "import json; print(json.dumps({'conversationId': 'bbbb1111-2222-3333-4444-555555555555'}))\n",
                name="path_api",
            )
            bin_bin = _write_fake_agentapi(
                Path(tmpdir) / "prec_bin",
                "import json; print(json.dumps({'conversationId': 'cccc1111-2222-3333-4444-555555555555'}))\n",
                name="bin_api",
            )

            res_exec = spawn_conversation_tab(
                "01",
                root_dir=root,
                feature_dir=feature_dir,
                executable=str(bin_exec),
                env={"PATH": str(fake_bin), "AGENTAPI_PATH": str(bin_path), "AGENTAPI_BIN": str(bin_bin)},
            )
            self.assertTrue(res_exec.success)
            self.assertEqual(res_exec.conversation_id, "aaaa1111-2222-3333-4444-555555555555")

            res_path = spawn_conversation_tab(
                "01",
                root_dir=root,
                feature_dir=feature_dir,
                env={"PATH": str(fake_bin), "AGENTAPI_PATH": str(bin_path), "AGENTAPI_BIN": str(bin_bin)},
            )
            self.assertTrue(res_path.success)
            self.assertEqual(res_path.conversation_id, "bbbb1111-2222-3333-4444-555555555555")

            res_bin = spawn_conversation_tab(
                "01",
                root_dir=root,
                feature_dir=feature_dir,
                env={"PATH": str(fake_bin), "AGENTAPI_BIN": str(bin_bin)},
            )
            self.assertTrue(res_bin.success)
            self.assertEqual(res_bin.conversation_id, "cccc1111-2222-3333-4444-555555555555")

    def test_err_spawn_prod_01_failure_rolls_back_emits_fallback_and_partial_wave_isolation(self) -> None:
        """[ERR-SPAWN-PROD-01] Missing binary, non-zero exit, or missing conversationId rolls back, emits 4-backtick fallback to stderr, exits 1; partial wave keeps succeeded tabs."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            empty_bin = base / "empty_bin"
            empty_bin.mkdir()
            nonzero_bin = base / "nonzero_bin"
            _write_fake_agentapi(
                nonzero_bin,
                "import sys; sys.stderr.write('daemon unavailable\\n'); sys.exit(1)\n",
            )
            no_cid_bin = base / "no_cid_bin"
            _write_fake_agentapi(
                no_cid_bin,
                "print('{\"ok\": true}')\n",
            )

            cases = (
                ("absent_from_path", empty_bin),
                ("nonzero_exit", nonzero_bin),
                ("missing_conversation_id", no_cid_bin),
            )
            for label, path_dir in cases:
                with self.subTest(case=label):
                    ws = base / f"ws_{label}"
                    feature_dir = _setup_feature_workspace(
                        ws,
                        "fail-feat",
                        [("01", "01-core.md", "Core", [], "src/core.py#run", "ready-for-agent")],
                    )
                    stdout_buf = io.StringIO()
                    stderr_buf = io.StringIO()
                    with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                        rc = spawn_main(
                            ["01", "--feature", "fail-feat", "--root", str(ws)],
                            env={"PATH": str(path_dir)},
                        )

                    self.assertEqual(rc, 1)
                    st = load_state(feature_dir)
                    self.assertEqual(st.tickets["01"].status, "ready-for-agent")
                    self.assertIsNone(st.tickets["01"].claimedBy)
                    self.assertFalse((feature_dir / ".spawn_claim_01").exists())
                    ticket_md = (feature_dir / "issues" / "01-core.md").read_text(encoding="utf-8")
                    self.assertIn("**Status:** ready-for-agent", ticket_md)
                    err_text = stderr_buf.getvalue()
                    self.assertIn("[ERR-SPAWN-FAILED]", err_text)
                    self.assertIn("````bash\n/implement .scratch/fail-feat/issues/01-core.md\n````", err_text)

            # Partial wave failure under --allow-shared-tree: 01 succeeds, 02 fails
            ws_partial = base / "ws_partial"
            partial_feat = _setup_feature_workspace(
                ws_partial,
                "partial-fail",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent"),
                    ("02", "02-beta.md", "Beta", [], "src/beta.py#run", "ready-for-agent"),
                ],
            )
            partial_bin = base / "partial_bin"
            cid_01 = "11111111-aaaa-bbbb-cccc-000000000001"
            _write_fake_agentapi(
                partial_bin,
                (
                    "import json, sys\n"
                    "prompt = sys.argv[-1]\n"
                    "if '01-alpha.md' in prompt:\n"
                    f"    print(json.dumps({{'conversationId': {cid_01!r}}}))\n"
                    "    sys.exit(0)\n"
                    "sys.stderr.write('tab 02 failed\\n')\n"
                    "sys.exit(1)\n"
                ),
            )
            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                rc_partial = spawn_main(
                    ["--frontier", "--allow-shared-tree", "--feature", "partial-fail", "--root", str(ws_partial)],
                    env={"PATH": str(partial_bin)},
                )
            self.assertEqual(rc_partial, 0)
            self.assertIn(cid_01, stdout_buf.getvalue())
            self.assertIn("[ERR-SPAWN-FAILED]", stderr_buf.getvalue())
            self.assertIn(
                "````bash\n/implement .scratch/partial-fail/issues/02-beta.md\n````",
                stderr_buf.getvalue(),
            )
            st_partial = load_state(partial_feat)
            self.assertEqual(st_partial.tickets["01"].status, "in-progress")
            self.assertTrue((partial_feat / ".spawn_claim_01").is_file())
            self.assertEqual(st_partial.tickets["02"].status, "ready-for-agent")
            self.assertFalse((partial_feat / ".spawn_claim_02").exists())

    def test_edge_spawn_mode_01_four_mode_matrix_precedence_and_dry_run_isolation(self) -> None:
        """[EDGE-SPAWN-MODE-01] Mode 1 (AGY_SPAWN_TABS=0), Mode 3 (AGY_TEST_MODE=1 pure dry-run), Mode 2 (AGY_SPAWN_TABS=1+AGY_TEST_MODE=1), and Mode 4 (AGY_TEST_MODE=1+AGENTAPI_PATH)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            sentinel_log = base / "sentinel.log"
            fake_bin = base / "fake_bin"
            cid_mode2 = "22222222-2222-3333-4444-555555555555"
            fake_agentapi = _write_fake_agentapi(
                fake_bin,
                (
                    "import json, sys\n"
                    f"with open({str(sentinel_log)!r}, 'a', encoding='utf-8') as fh:\n"
                    "    fh.write('CALLED\\n')\n"
                    f"print(json.dumps({{'conversationId': {cid_mode2!r}}}))\n"
                ),
            )

            # Mode 1: AGY_SPAWN_TABS=0 has highest precedence (even with AGY_TEST_MODE=1 & AGENTAPI_PATH)
            ws1 = base / "ws_mode1"
            feat1 = _setup_feature_workspace(
                ws1,
                "mode1",
                [("01", "01-core.md", "Core", [], "src/core.py#run", "ready-for-agent")],
            )
            env_mode1 = {
                "PATH": str(fake_bin),
                "AGY_SPAWN_TABS": "0",
                "AGY_TEST_MODE": "1",
                "AGENTAPI_PATH": str(fake_agentapi),
            }
            out1 = io.StringIO()
            with contextlib.redirect_stdout(out1):
                rc1 = spawn_main(["--frontier", "--feature", "mode1", "--root", str(ws1)], env=env_mode1)
            self.assertEqual(rc1, 0)
            self.assertEqual(load_state(feat1).tickets["01"].status, "in-progress")
            self.assertTrue((feat1 / "task-graph.md").is_file())
            self.assertFalse(sentinel_log.exists(), "Mode 1 must never invoke agentapi")
            direct_m1 = spawn_conversation_tab("01", root_dir=ws1, feature_dir=feat1, env=env_mode1)
            self.assertFalse(direct_m1.success)
            self.assertFalse(sentinel_log.exists())

            # Mode 3: Pure Dry-Run (AGY_TEST_MODE=1, AGY_SPAWN_TABS/AGENTAPI_PATH/AGENTAPI_BIN unset)
            # Must skip BOTH disk claims AND agentapi for BOTH --frontier AND explicit 01
            for mode3_args in (
                ["--frontier", "--feature", "mode3", "--root"],
                ["01", "--feature", "mode3", "--root"],
            ):
                with self.subTest(mode3_args=mode3_args[0]):
                    ws3 = base / f"ws_mode3_{mode3_args[0].strip('-')}"
                    feat3 = _setup_feature_workspace(
                        ws3,
                        "mode3",
                        [("01", "01-core.md", "Core", [], "src/core.py#run", "ready-for-agent")],
                    )
                    env_mode3 = {"PATH": str(fake_bin), "AGY_TEST_MODE": "1"}
                    out3 = io.StringIO()
                    with contextlib.redirect_stdout(out3):
                        rc3 = spawn_main([*mode3_args, str(ws3)], env=env_mode3)
                    self.assertEqual(rc3, 0)
                    self.assertEqual(load_state(feat3).tickets["01"].status, "ready-for-agent")
                    self.assertFalse((feat3 / ".spawn_claim_01").exists())
                    self.assertFalse(sentinel_log.exists(), "Mode 3 must never invoke agentapi")

            # Mode 2: AGY_SPAWN_TABS=1 + AGY_TEST_MODE=1 (no AGENTAPI_PATH/BIN) overrides safeguard in BOTH functions
            ws2 = base / "ws_mode2"
            feat2 = _setup_feature_workspace(
                ws2,
                "mode2",
                [("01", "01-core.md", "Core", [], "src/core.py#run", "ready-for-agent")],
            )
            env_mode2 = {"PATH": str(fake_bin), "AGY_SPAWN_TABS": "1", "AGY_TEST_MODE": "1"}
            direct_m2 = spawn_conversation_tab("01", root_dir=ws2, feature_dir=feat2, env=env_mode2)
            self.assertTrue(direct_m2.success, msg=direct_m2.diagnostic)
            self.assertEqual(direct_m2.conversation_id, cid_mode2)

            out2 = io.StringIO()
            err2 = io.StringIO()
            with contextlib.redirect_stdout(out2), contextlib.redirect_stderr(err2):
                rc2 = spawn_main(["01", "--feature", "mode2", "--root", str(ws2)], env=env_mode2)
            self.assertEqual(rc2, 0, msg=err2.getvalue())
            self.assertIn(cid_mode2, out2.getvalue())
            self.assertEqual(load_state(feat2).tickets["01"].status, "in-progress")

            # Mode 4b: AGY_TEST_MODE=1 paired with explicit AGENTAPI_PATH spawns cleanly
            ws4 = base / "ws_mode4b"
            feat4 = _setup_feature_workspace(
                ws4,
                "mode4b",
                [("01", "01-core.md", "Core", [], "src/core.py#run", "ready-for-agent")],
            )
            env_mode4b = {"PATH": "", "AGY_TEST_MODE": "1", "AGENTAPI_PATH": str(fake_agentapi)}
            out4 = io.StringIO()
            with contextlib.redirect_stdout(out4):
                rc4 = spawn_main(["01", "--feature", "mode4b", "--root", str(ws4)], env=env_mode4b)
            self.assertEqual(rc4, 0)
            self.assertIn(cid_mode2, out4.getvalue())
            self.assertEqual(load_state(feat4).tickets["01"].status, "in-progress")

    def test_auto_watch_01_frontier_auto_enters_in_process_loop_across_environments(self) -> None:
        """[AUTO-WATCH-01] --frontier --auto (and --native-watch/--watch) spawns and enters in-process run_multi_wave_loop under both ANTIGRAVITY_AGENT=1 and standalone terminals."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            conv_uuid = "33333333-2222-3333-4444-555555555555"

            for label, extra_env, watch_flag in (
                ("antigravity_auto", {"ANTIGRAVITY_AGENT": "1"}, "--auto"),
                ("standalone_auto", {}, "--auto"),
                ("standalone_native_watch", {}, "--native-watch"),
                ("standalone_watch", {}, "--watch"),
            ):
                with self.subTest(case=label):
                    ws = base / f"ws_{label}"
                    feature_dir = _setup_feature_workspace(
                        ws,
                        "auto-watch",
                        [("01", "01-core.md", "Core", [], "src/core.py#run", "ready-for-agent")],
                    )
                    fake_bin = base / f"bin_{label}"
                    _write_fake_agentapi(
                        fake_bin,
                        (
                            "import json, os, subprocess\n"
                            "from pathlib import Path\n"
                            f"repo = Path({str(ws)!r})\n"
                            "(repo / 'src').mkdir(exist_ok=True)\n"
                            "(repo / 'src' / 'core.py').write_text('OK = True\\n', encoding='utf-8')\n"
                            "env = dict(os.environ)\n"
                            "env['GIT_AUTHOR_NAME'] = 'Test User'\n"
                            "env['GIT_AUTHOR_EMAIL'] = 'test@example.com'\n"
                            "env['GIT_COMMITTER_NAME'] = 'Test User'\n"
                            "env['GIT_COMMITTER_EMAIL'] = 'test@example.com'\n"
                            "subprocess.run(['git', 'add', 'src/core.py'], cwd=str(repo), env=env, check=True)\n"
                            "subprocess.run(['git', 'commit', '-m', 'feat(01): complete [01]'], cwd=str(repo), env=env, check=True, stdout=subprocess.DEVNULL)\n"
                            f"print(json.dumps({{'conversationId': {conv_uuid!r}}}))\n"
                        ),
                    )
                    run_env = {
                        "PATH": f"{fake_bin}:{os.environ.get('PATH', '')}",
                        **extra_env,
                    }
                    stdout_buf = io.StringIO()
                    stderr_buf = io.StringIO()
                    with (
                        mock.patch(
                            "scripts.agy_matt.spawner.run_multi_wave_loop",
                            wraps=run_multi_wave_loop,
                        ) as spy_loop,
                        contextlib.redirect_stdout(stdout_buf),
                        contextlib.redirect_stderr(stderr_buf),
                    ):
                        rc = spawn_main(
                            ["--frontier", watch_flag, "--feature", "auto-watch", "--root", str(ws)],
                            env=run_env,
                        )

                    self.assertEqual(rc, 0, msg=f"STDOUT={stdout_buf.getvalue()!r} STDERR={stderr_buf.getvalue()!r}")
                    self.assertEqual(spy_loop.call_count, 1)
                    self.assertIn(conv_uuid, stdout_buf.getvalue())
                    self.assertIn("DAG_COMPLETE", stdout_buf.getvalue())
                    self.assertEqual(load_state(feature_dir).tickets["01"].status, "resolved")

    def test_err_auto_watch_01_auto_failure_rollback_and_skill_runbook_audit(self) -> None:
        """[ERR-AUTO-WATCH-01] Failing agentapi, --stall-timeout 0, or standalone --auto exits 1 without watch loop; SKILL.md codifies Unified In-Process Auto-Watch with zero retired daemon prose."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)

            # (a) --frontier --auto with failing agentapi rolls back and skips run_multi_wave_loop
            ws_a = base / "ws_fail_api"
            feat_a = _setup_feature_workspace(
                ws_a,
                "auto-fail",
                [("01", "01-core.md", "Core", [], "src/core.py#run", "ready-for-agent")],
            )
            empty_bin = base / "empty_bin"
            empty_bin.mkdir()
            err_a = io.StringIO()
            with (
                mock.patch("scripts.agy_matt.spawner.run_multi_wave_loop", wraps=run_multi_wave_loop) as spy_a,
                contextlib.redirect_stderr(err_a),
            ):
                rc_a = spawn_main(
                    ["--frontier", "--auto", "--feature", "auto-fail", "--root", str(ws_a)],
                    env={"PATH": str(empty_bin)},
                )
            self.assertEqual(rc_a, 1)
            self.assertEqual(spy_a.call_count, 0)
            self.assertEqual(load_state(feat_a).tickets["01"].status, "ready-for-agent")
            self.assertFalse((feat_a / ".spawn_claim_01").exists())
            self.assertIn("[ERR-SPAWN-FAILED]", err_a.getvalue())

            # (b) --frontier --auto --stall-timeout 0 fails fast before claiming or watching
            err_b = io.StringIO()
            with (
                mock.patch("scripts.agy_matt.spawner.run_multi_wave_loop", wraps=run_multi_wave_loop) as spy_b,
                contextlib.redirect_stderr(err_b),
            ):
                rc_b = spawn_main(
                    ["--frontier", "--auto", "--stall-timeout", "0", "--feature", "auto-fail", "--root", str(ws_a)],
                    env={"PATH": str(empty_bin)},
                )
            self.assertEqual(rc_b, 1)
            self.assertEqual(spy_b.call_count, 0)
            self.assertIn("[ERR-CONFIG-FAILED]", err_b.getvalue())
            self.assertEqual(load_state(feat_a).tickets["01"].status, "ready-for-agent")

            # (c) standalone --auto with neither --frontier nor explicit targets fails fast with [ERR-PARSE-EMPTY]
            err_c = io.StringIO()
            with (
                mock.patch("scripts.agy_matt.spawner.run_multi_wave_loop", wraps=run_multi_wave_loop) as spy_c,
                contextlib.redirect_stderr(err_c),
            ):
                rc_c = spawn_main(
                    ["--auto", "--feature", "auto-fail", "--root", str(ws_a)],
                    env={"PATH": str(empty_bin)},
                )
            self.assertEqual(rc_c, 1)
            self.assertEqual(spy_c.call_count, 0)
            self.assertIn("[ERR-PARSE-EMPTY]", err_c.getvalue())

        # (d) skills/implement-spawn/SKILL.md audit
        skill_path = REPO_ROOT / "skills" / "implement-spawn" / "SKILL.md"
        skill_text = skill_path.read_text(encoding="utf-8")
        self.assertIn("Unified In-Process Auto-Watch", skill_text)
        self.assertIn(".agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>", skill_text)
        for retired_token in (
            "detached OS",
            "OS-detached",
            "[AUTO-SPAWN-BG-01]",
            "AGY_DETACH_WATCHER",
            "watch_for_signals",
            "_run_native_watch_after_spawn",
        ):
            self.assertNotIn(
                retired_token,
                skill_text,
                f"skills/implement-spawn/SKILL.md must retire obsolete token: {retired_token!r}",
            )

    def test_edge_auto_watch_01_flag_forwarding_and_explicit_target_single_wave(self) -> None:
        """[EDGE-AUTO-WATCH-01] Watch flags forward into run_multi_wave_loop and explicit 01 --auto runs with spawn_wave_fn=None & single_wave=True."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)

            def _make_committing_agentapi(bin_dir: Path, repo: Path) -> None:
                _write_fake_agentapi(
                    bin_dir,
                    (
                        "import json, os, re, subprocess, sys\n"
                        "from pathlib import Path\n"
                        f"repo = Path({str(repo)!r})\n"
                        "prompt = sys.argv[-1]\n"
                        "m = re.search(r'/issues/(\\d+)-', prompt)\n"
                        "tid = m.group(1) if m else '01'\n"
                        "(repo / 'src').mkdir(exist_ok=True)\n"
                        "(repo / 'src' / f't_{tid}.py').write_text('OK = 1\\n', encoding='utf-8')\n"
                        "env = dict(os.environ)\n"
                        "env['GIT_AUTHOR_NAME'] = 'Test User'\n"
                        "env['GIT_AUTHOR_EMAIL'] = 'test@example.com'\n"
                        "env['GIT_COMMITTER_NAME'] = 'Test User'\n"
                        "env['GIT_COMMITTER_EMAIL'] = 'test@example.com'\n"
                        "subprocess.run(['git', 'add', f'src/t_{tid}.py'], cwd=str(repo), env=env, check=True)\n"
                        "subprocess.run(['git', 'commit', '-m', f'feat({tid}): done [{tid}]'], cwd=str(repo), env=env, check=True, stdout=subprocess.DEVNULL)\n"
                        "print(json.dumps({'conversationId': f'44444444-2222-3333-4444-0000000000{tid}'}))\n"
                    ),
                )

            # (a) --frontier --auto with all watch flags forwarded
            ws_a = base / "ws_flags"
            feat_a = _setup_feature_workspace(
                ws_a,
                "edge-flags",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "ready-for-agent"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                ],
            )
            bin_a = base / "bin_flags"
            _make_committing_agentapi(bin_a, ws_a)
            out_a = io.StringIO()
            err_a = io.StringIO()
            with (
                mock.patch("scripts.agy_matt.spawner.run_multi_wave_loop", wraps=run_multi_wave_loop) as spy_a,
                contextlib.redirect_stdout(out_a),
                contextlib.redirect_stderr(err_a),
            ):
                rc_a = spawn_main(
                    [
                        "--frontier",
                        "--auto",
                        "--single-wave",
                        "--stall-timeout",
                        "120",
                        "--timeout",
                        "900",
                        "--allow-shared-tree",
                        "--limit",
                        "2",
                        "--feature",
                        "edge-flags",
                        "--root",
                        str(ws_a),
                    ],
                    env={"PATH": f"{bin_a}:{os.environ.get('PATH', '')}"},
                )

            self.assertEqual(rc_a, 0, msg=f"STDOUT={out_a.getvalue()!r} STDERR={err_a.getvalue()!r}")
            self.assertEqual(spy_a.call_count, 1)
            _, kwargs_a = spy_a.call_args
            self.assertIsNotNone(kwargs_a["spawn_wave_fn"])
            self.assertTrue(kwargs_a["single_wave"])
            self.assertEqual(kwargs_a["stall_timeout"], 120.0)
            self.assertEqual(kwargs_a["max_wall_timeout"], 900.0)
            self.assertTrue(kwargs_a["allow_shared_tree"])
            self.assertEqual(kwargs_a["max_concurrency"], 2)
            self.assertIn("SINGLE_WAVE_COMPLETE", out_a.getvalue())
            st_a = load_state(feat_a)
            self.assertEqual(st_a.tickets["01"].status, "resolved")
            self.assertEqual(st_a.tickets["02"].status, "ready-for-agent")

            # (b) Explicit target 01 --auto passes spawn_wave_fn=None & single_wave=True and exits 0 cleanly without spawning 02
            ws_b = base / "ws_explicit"
            feat_b = _setup_feature_workspace(
                ws_b,
                "edge-explicit",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "ready-for-agent"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                ],
            )
            bin_b = base / "bin_explicit"
            _make_committing_agentapi(bin_b, ws_b)
            out_b = io.StringIO()
            err_b = io.StringIO()
            with (
                mock.patch("scripts.agy_matt.spawner.run_multi_wave_loop", wraps=run_multi_wave_loop) as spy_b,
                contextlib.redirect_stdout(out_b),
                contextlib.redirect_stderr(err_b),
            ):
                rc_b = spawn_main(
                    ["01", "--auto", "--feature", "edge-explicit", "--root", str(ws_b)],
                    env={"PATH": f"{bin_b}:{os.environ.get('PATH', '')}"},
                )

            self.assertEqual(rc_b, 0, msg=f"STDOUT={out_b.getvalue()!r} STDERR={err_b.getvalue()!r}")
            self.assertEqual(spy_b.call_count, 1)
            _, kwargs_b = spy_b.call_args
            self.assertIsNone(kwargs_b["spawn_wave_fn"])
            self.assertTrue(kwargs_b["single_wave"])
            self.assertIn("SINGLE_WAVE_COMPLETE", out_b.getvalue())
            st_b = load_state(feat_b)
            self.assertEqual(st_b.tickets["01"].status, "resolved")
            self.assertEqual(st_b.tickets["02"].status, "ready-for-agent")


class _SnapshotOnWriteStream(io.StringIO):
    """Stream capturing on-disk state.json conversationIds at each write() call."""

    def __init__(self, feature_dir: Path) -> None:
        super().__init__()
        self._feature_dir = feature_dir
        self.snapshots: list[tuple[str, dict[str, str | None]]] = []

    def write(self, s: str) -> int:
        if s.strip():
            try:
                st = load_state(self._feature_dir)
                snap = {tid: t.conversationId for tid, t in st.tickets.items()}
            except OSError:
                snap = {}
            self.snapshots.append((s, snap))
        return super().write(s)


class TestCommandCenterSyncAndWaveEvents(unittest.TestCase):
    def test_ccsync_01_wave1_persistence_before_stdout_and_loop_handoff(self) -> None:
        """[CCSYNC-01] Wave 1 spawn_main persists conversationId & updatedAt before stdout flush, loop entry, or return 0."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            cid_1 = "11111111-1111-4111-8111-111111111111"
            cid_2 = "22222222-2222-4222-8222-222222222222"

            # (a) Non-watch mode: state.json must already hold conversationId before stdout writes/flushes
            ws_a = base / "ws_nonwatch"
            feat_a = _setup_feature_workspace(
                ws_a,
                "ccsync-w1-a",
                [("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent")],
            )
            state_before_a = load_state(feat_a)
            state_before_a.updatedAt = "2020-01-01T00:00:00Z"
            save_state(feat_a, state_before_a)

            bin_a = base / "bin_a"
            _write_fake_agentapi(
                bin_a,
                f"import json; print(json.dumps({{'conversationId': {cid_1!r}}}))\n",
            )
            snap_out_a = _SnapshotOnWriteStream(feat_a)
            with contextlib.redirect_stdout(snap_out_a):
                rc_a = spawn_main(
                    ["01", "--feature", "ccsync-w1-a", "--root", str(ws_a)],
                    env={"PATH": f"{bin_a}:{os.environ.get('PATH', '')}"},
                )
            self.assertEqual(rc_a, 0)
            self.assertGreaterEqual(len(snap_out_a.snapshots), 1)
            for _, snap in snap_out_a.snapshots:
                self.assertEqual(snap.get("01"), cid_1)
            persisted_a = load_state(feat_a)
            self.assertEqual(persisted_a.tickets["01"].conversationId, cid_1)
            self.assertNotEqual(persisted_a.updatedAt, "2020-01-01T00:00:00Z")

            # (b) Partial Wave 1 failure (--allow-shared-tree): succeeded ticket keeps conversationId, failed rolled back
            ws_b = base / "ws_partial"
            feat_b = _setup_feature_workspace(
                ws_b,
                "ccsync-w1-b",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent"),
                    ("02", "02-beta.md", "Beta", [], "src/beta.py#run", "ready-for-agent"),
                ],
            )
            bin_b = base / "bin_b"
            _write_fake_agentapi(
                bin_b,
                (
                    "import json, sys\n"
                    "prompt = sys.argv[-1]\n"
                    "if '01-alpha.md' in prompt:\n"
                    f"    print(json.dumps({{'conversationId': {cid_1!r}}}))\n"
                    "    sys.exit(0)\n"
                    "sys.stderr.write('tab 02 failed\\n')\n"
                    "sys.exit(1)\n"
                ),
            )
            snap_out_b = _SnapshotOnWriteStream(feat_b)
            err_b = io.StringIO()
            with contextlib.redirect_stdout(snap_out_b), contextlib.redirect_stderr(err_b):
                rc_b = spawn_main(
                    ["--frontier", "--allow-shared-tree", "--feature", "ccsync-w1-b", "--root", str(ws_b)],
                    env={"PATH": f"{bin_b}:{os.environ.get('PATH', '')}"},
                )
            self.assertEqual(rc_b, 0)
            self.assertGreaterEqual(len(snap_out_b.snapshots), 1)
            for _, snap in snap_out_b.snapshots:
                self.assertEqual(snap.get("01"), cid_1)
                self.assertIsNone(snap.get("02"))
            persisted_b = load_state(feat_b)
            self.assertEqual(persisted_b.tickets["01"].conversationId, cid_1)
            self.assertIsNone(persisted_b.tickets["02"].conversationId)
            self.assertEqual(persisted_b.tickets["02"].status, "ready-for-agent")

            # (c) --frontier --auto mode: Wave 1 persisted before stdout flush & before run_multi_wave_loop entry, and preserved after resolve
            ws_c = base / "ws_auto"
            feat_c = _setup_feature_workspace(
                ws_c,
                "ccsync-w1-c",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent"),
                    ("02", "02-beta.md", "Beta", ["01"], "src/beta.py#run", "ready-for-agent"),
                ],
            )
            bin_c = base / "bin_c"
            _write_fake_agentapi(
                bin_c,
                (
                    "import json, os, re, subprocess, sys\n"
                    "from pathlib import Path\n"
                    f"repo = Path({str(ws_c)!r})\n"
                    "prompt = sys.argv[-1]\n"
                    "m = re.search(r'/issues/(\\d+)-', prompt)\n"
                    "tid = m.group(1) if m else '01'\n"
                    "(repo / 'src').mkdir(exist_ok=True)\n"
                    "(repo / 'src' / f't_{tid}.py').write_text('OK = 1\\n', encoding='utf-8')\n"
                    "env = dict(os.environ)\n"
                    "env['GIT_AUTHOR_NAME'] = 'Test User'\n"
                    "env['GIT_AUTHOR_EMAIL'] = 'test@example.com'\n"
                    "env['GIT_COMMITTER_NAME'] = 'Test User'\n"
                    "env['GIT_COMMITTER_EMAIL'] = 'test@example.com'\n"
                    "subprocess.run(['git', 'add', f'src/t_{tid}.py'], cwd=str(repo), env=env, check=True)\n"
                    "subprocess.run(['git', 'commit', '-m', f'feat({tid}): done [{tid}]'], cwd=str(repo), env=env, check=True, stdout=subprocess.DEVNULL)\n"
                    f"cid = {cid_1!r} if tid == '01' else {cid_2!r}\n"
                    "print(json.dumps({'conversationId': cid}))\n"
                ),
            )
            observed_on_loop_entry: list[str | None] = []
            orig_loop = run_multi_wave_loop

            def _checking_loop(
                fdir: Path | str,
                *,
                spawn_wave_fn: Callable[[list[str]], Mapping[str, str]] | None = None,
                stall_timeout: float = DEFAULT_STALL_TIMEOUT_SECONDS,
                single_wave: bool = False,
                allow_shared_tree: bool = False,
                max_concurrency: int = 1,
                max_wall_timeout: float | None = None,
                initial_spawned_conversations: Mapping[str, str] | None = None,
                app_data_dir: Path | str | None = None,
                workspace_root: Path | str | None = None,
            ) -> WaveLoopOutcome:
                observed_on_loop_entry.append(load_state(feat_c).tickets["01"].conversationId)
                return orig_loop(
                    fdir,
                    spawn_wave_fn=spawn_wave_fn,
                    stall_timeout=stall_timeout,
                    single_wave=single_wave,
                    allow_shared_tree=allow_shared_tree,
                    max_concurrency=max_concurrency,
                    max_wall_timeout=max_wall_timeout,
                    initial_spawned_conversations=initial_spawned_conversations,
                    app_data_dir=app_data_dir,
                    workspace_root=workspace_root,
                )

            snap_out_c = _SnapshotOnWriteStream(feat_c)
            with (
                mock.patch("scripts.agy_matt.spawner.run_multi_wave_loop", side_effect=_checking_loop),
                contextlib.redirect_stdout(snap_out_c),
            ):
                rc_c = spawn_main(
                    ["--frontier", "--auto", "--feature", "ccsync-w1-c", "--root", str(ws_c)],
                    env={"PATH": f"{bin_c}:{os.environ.get('PATH', '')}"},
                )
            self.assertEqual(rc_c, 0)
            self.assertEqual(observed_on_loop_entry, [cid_1])
            self.assertEqual(snap_out_c.snapshots[0][1].get("01"), cid_1)
            final_c = load_state(feat_c)
            self.assertEqual(final_c.tickets["01"].status, "resolved")
            self.assertEqual(final_c.tickets["01"].conversationId, cid_1)
            self.assertEqual(final_c.tickets["02"].status, "resolved")
            self.assertEqual(final_c.tickets["02"].conversationId, cid_2)

    def test_ccsync_01_downstream_wave_persistence_before_wave_spawned_emit(self) -> None:
        """[CCSYNC-01] _execute_wave_spawn reloads state.json, persists conversationId & updatedAt before returning, and [WAVE_SPAWNED] fires only after disk persistence."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)

            # (a) Direct _execute_wave_spawn seam with partial failure & fresh state preservation
            ws_a = base / "ws_direct"
            feat_a = _setup_feature_workspace(
                ws_a,
                "ccsync-w2-direct",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "resolved"),
                    ("02", "02-beta.md", "Beta", ["01"], "src/beta.py#run", "ready-for-agent"),
                    ("03", "03-gamma.md", "Gamma", ["01"], "src/gamma.py#run", "ready-for-agent"),
                ],
            )
            st_init = load_state(feat_a)
            st_init.updatedAt = "2020-01-01T00:00:00Z"
            save_state(feat_a, st_init)

            cid_2 = "22222222-aaaa-4bbb-8ccc-222222222222"
            spawned_convs: dict[str, str] = {}

            def _partial_wave_fn(tids: list[str]) -> dict[str, str]:
                # Mutate state.json during spawn_wave_fn (e.g. reviewedCommits) to prove reload preserves fresh state
                cur = load_state(feat_a)
                cur.reviewedCommits.append("abcdef1234567890abcdef1234567890abcdef12")
                save_state(feat_a, cur)
                return {"02": cid_2, "03": ""}

            succeeded, err = _execute_wave_spawn(
                feat_a,
                ["02", "03"],
                _partial_wave_fn,
                spawned_convs,
            )
            self.assertIsNone(err)
            self.assertEqual(succeeded, ["02"])
            st_after = load_state(feat_a)
            self.assertEqual(st_after.tickets["02"].conversationId, cid_2)
            self.assertEqual(st_after.tickets["02"].status, "in-progress")
            self.assertIsNone(st_after.tickets["03"].conversationId)
            self.assertEqual(st_after.tickets["03"].status, "ready-for-agent")
            self.assertIn("abcdef1234567890abcdef1234567890abcdef12", st_after.reviewedCommits)
            self.assertNotEqual(st_after.updatedAt, "2020-01-01T00:00:00Z")

            # (b) Inside run_multi_wave_loop: state.json must already contain Wave 2 conversationId BEFORE [WAVE_SPAWNED] writes to stdout
            ws_b = base / "ws_loop"
            feat_b = _setup_feature_workspace(
                ws_b,
                "ccsync-w2-loop",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent"),
                    ("02", "02-beta.md", "Beta", ["01"], "src/beta.py#run", "ready-for-agent"),
                ],
            )
            claim_ticket(feat_b, "01", claimed_by="spawner", conversation_id="conv-wave1")
            clock = _FakeClock(10_000.0)
            stream = _SnapshotOnWriteStream(feat_b)

            def _wave2_spawn(tids: list[str]) -> dict[str, str]:
                return {tid: f"conv-wave2-{tid}" for tid in tids}

            polls = 0

            def _sleep(seconds: float) -> None:
                nonlocal polls
                clock.advance(seconds)
                polls += 1
                if polls == 1:
                    _commit_ticket_change(ws_b, "01", "src/alpha.py", "A = 1\n")
                elif polls == 2:
                    _commit_ticket_change(ws_b, "02", "src/beta.py", "B = 2\n")

            outcome = run_multi_wave_loop(
                feat_b,
                spawn_wave_fn=_wave2_spawn,
                clock_fn=clock,
                sleep_fn=_sleep,
                stream=stream,
                app_data_dir=ws_b / "app_data",
                initial_spawned_conversations={"01": "conv-wave1"},
            )
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            wave_spawned_snaps = [
                (line, snap)
                for line, snap in stream.snapshots
                if "[WAVE_SPAWNED]" in line
            ]
            self.assertEqual(len(wave_spawned_snaps), 1)
            self.assertEqual(wave_spawned_snaps[0][1].get("02"), "conv-wave2-02")

    def test_ccsync_01_deduplicated_lifecycle_events_and_single_wave_isolation(self) -> None:
        """[CCSYNC-01] Deduplicates [TICKET_RESOLVED] across quiescence ticks, ignores preexisting resolved tickets, and numbers Wave <W> accurately."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)

            # (a) Multi-tick quiescence wait after 01 resolves before Wave 2 (02) spawns
            ws_a = base / "ws_quiesce_events"
            feat_a = _setup_feature_workspace(
                ws_a,
                "ccsync-events-a",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent"),
                    ("02", "02-beta.md", "Beta", ["01"], "src/beta.py#run", "ready-for-agent"),
                ],
            )
            app_data = ws_a / "antigravity"
            t1_path = resolve_transcript_path("conv-wave1", app_data_dir=app_data)
            assert t1_path is not None
            t1_path.parent.mkdir(parents=True, exist_ok=True)
            t1_path.write_text(
                json.dumps(
                    {
                        "source": "MODEL",
                        "type": "PLANNER_RESPONSE",
                        "status": "DONE",
                        "tool_calls": [{"name": "agy-matt"}],
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            claim_ticket(feat_a, "01", claimed_by="spawner", conversation_id="conv-wave1")
            _commit_ticket_change(ws_a, "01", "src/alpha.py", "A = 1\n")

            clock = _FakeClock(1_700_000_000.0)
            os.utime(t1_path, (clock.now, clock.now))
            stream_a = io.StringIO()
            poll_a = 0

            def _spawn_w2(tids: list[str]) -> dict[str, str]:
                t2_path = resolve_transcript_path("conv-wave2", app_data_dir=app_data)
                assert t2_path is not None
                t2_path.parent.mkdir(parents=True, exist_ok=True)
                t2_path.write_text(
                    json.dumps({"source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": []})
                    + "\n",
                    encoding="utf-8",
                )
                os.utime(t2_path, (clock.now, clock.now))
                return {tids[0]: "conv-wave2"}

            def _sleep_a(seconds: float) -> None:
                nonlocal poll_a
                clock.advance(seconds)
                poll_a += 1
                # Poll 1-2: keep 01 non-quiescent so multiple ticks occur while 01 is already resolved
                if poll_a == 3:
                    with t1_path.open("a", encoding="utf-8") as fh:
                        fh.write(
                            json.dumps({"source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": []})
                            + "\n"
                        )
                    os.utime(t1_path, (clock.now, clock.now))
                elif poll_a == 4:
                    _commit_ticket_change(ws_a, "02", "src/beta.py", "B = 2\n")

            outcome_a = run_multi_wave_loop(
                feat_a,
                spawn_wave_fn=_spawn_w2,
                clock_fn=clock,
                sleep_fn=_sleep_a,
                stream=stream_a,
                app_data_dir=app_data,
                initial_spawned_conversations={"01": "conv-wave1"},
            )
            self.assertEqual(outcome_a.status, "DAG_COMPLETE")
            self.assertGreaterEqual(poll_a, 4)

            lines_a = [ln for ln in stream_a.getvalue().splitlines() if ln.strip()]
            res_01 = "[TICKET_RESOLVED] Ticket 01 | progress=1/2 resolved"
            wave_2 = "[WAVE_SPAWNED] Wave 2 | Ticket 02 | conv=conv-wave2 | progress=1/2 resolved"
            res_02 = "[TICKET_RESOLVED] Ticket 02 | progress=2/2 resolved"
            self.assertEqual(lines_a.count(res_01), 1, msg=f"Lines={lines_a}")
            self.assertEqual(lines_a.count(wave_2), 1, msg=f"Lines={lines_a}")
            self.assertEqual(lines_a.count(res_02), 1, msg=f"Lines={lines_a}")
            idx_r1 = lines_a.index(res_01)
            idx_w2 = lines_a.index(wave_2)
            idx_r2 = lines_a.index(res_02)
            idx_done = next(i for i, ln in enumerate(lines_a) if ln.startswith("DAG_COMPLETE:"))
            self.assertLess(idx_r1, idx_w2)
            self.assertLess(idx_w2, idx_r2)
            self.assertLess(idx_r2, idx_done)

            # (b) Subsequent --single-wave run when 01 is ALREADY resolved must NOT re-emit [TICKET_RESOLVED] for 01
            ws_b = base / "ws_subsequent_sw"
            feat_b = _setup_feature_workspace(
                ws_b,
                "ccsync-events-b",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "resolved"),
                    ("02", "02-beta.md", "Beta", ["01"], "src/beta.py#run", "ready-for-agent"),
                    ("03", "03-gamma.md", "Gamma", ["02"], "src/gamma.py#run", "ready-for-agent"),
                ],
            )
            claim_ticket(feat_b, "02", claimed_by="spawner", conversation_id="conv-w2")
            stream_b = io.StringIO()
            poll_b = 0

            def _sleep_b(seconds: float) -> None:
                nonlocal poll_b
                clock.advance(seconds)
                poll_b += 1
                if poll_b == 1:
                    _commit_ticket_change(ws_b, "02", "src/beta.py", "B = 2\n")

            outcome_b = run_multi_wave_loop(
                feat_b,
                spawn_wave_fn=lambda tids: {tids[0]: "conv-w3"},
                clock_fn=clock,
                sleep_fn=_sleep_b,
                stream=stream_b,
                app_data_dir=ws_b / "antigravity",
                single_wave=True,
                initial_spawned_conversations={"02": "conv-w2"},
            )
            self.assertEqual(outcome_b.status, "SINGLE_WAVE_COMPLETE")
            out_b_text = stream_b.getvalue()
            self.assertNotIn("Ticket 01", out_b_text)
            self.assertIn("[TICKET_RESOLVED] Ticket 02 | progress=2/3 resolved", out_b_text)

            # (c) No initial_spawned_conversations: first in-loop wave uses Wave 1, second uses Wave 2
            ws_c = base / "ws_no_init"
            feat_c = _setup_feature_workspace(
                ws_c,
                "ccsync-events-c",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent"),
                    ("02", "02-beta.md", "Beta", ["01"], "src/beta.py#run", "ready-for-agent"),
                ],
            )
            stream_c = io.StringIO()
            poll_c = 0

            def _sleep_c(seconds: float) -> None:
                nonlocal poll_c
                clock.advance(seconds)
                poll_c += 1
                if poll_c == 1:
                    _commit_ticket_change(ws_c, "01", "src/alpha.py", "A = 1\n")
                elif poll_c == 2:
                    _commit_ticket_change(ws_c, "02", "src/beta.py", "B = 2\n")

            outcome_c = run_multi_wave_loop(
                feat_c,
                spawn_wave_fn=lambda tids: {tids[0]: f"conv-{tids[0]}"},
                clock_fn=clock,
                sleep_fn=_sleep_c,
                stream=stream_c,
                app_data_dir=ws_c / "antigravity",
            )
            self.assertEqual(outcome_c.status, "DAG_COMPLETE")
            lines_c = [ln for ln in stream_c.getvalue().splitlines() if ln.strip()]
            self.assertIn("[WAVE_SPAWNED] Wave 1 | Ticket 01 | conv=conv-01 | progress=0/2 resolved", lines_c)
            self.assertIn("[TICKET_RESOLVED] Ticket 01 | progress=1/2 resolved", lines_c)
            self.assertIn("[WAVE_SPAWNED] Wave 2 | Ticket 02 | conv=conv-02 | progress=1/2 resolved", lines_c)
            self.assertIn("[TICKET_RESOLVED] Ticket 02 | progress=2/2 resolved", lines_c)

            # (d) Watch mode without initial_spawned_conversations tracks preexisting in-progress ticket
            ws_d = base / "ws_watch_in_prog"
            feat_d = _setup_feature_workspace(
                ws_d,
                "ccsync-events-d",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent"),
                    ("02", "02-beta.md", "Beta", ["01"], "src/beta.py#run", "ready-for-agent"),
                ],
            )
            claim_ticket(feat_d, "01", claimed_by="spawner", conversation_id="conv-pre-01")
            stream_d = io.StringIO()
            poll_d = 0

            def _sleep_d(seconds: float) -> None:
                nonlocal poll_d
                clock.advance(seconds)
                poll_d += 1
                if poll_d == 1:
                    _commit_ticket_change(ws_d, "01", "src/alpha.py", "A = 1\n")
                elif poll_d == 2:
                    _commit_ticket_change(ws_d, "02", "src/beta.py", "B = 2\n")

            outcome_d = run_multi_wave_loop(
                feat_d,
                spawn_wave_fn=lambda tids: {tids[0]: f"conv-{tids[0]}"},
                clock_fn=clock,
                sleep_fn=_sleep_d,
                stream=stream_d,
                app_data_dir=ws_d / "antigravity",
            )
            self.assertEqual(outcome_d.status, "DAG_COMPLETE")
            lines_d = [ln for ln in stream_d.getvalue().splitlines() if ln.strip()]
            self.assertIn("[TICKET_RESOLVED] Ticket 01 | progress=1/2 resolved", lines_d)
            self.assertIn("[WAVE_SPAWNED] Wave 1 | Ticket 02 | conv=conv-02 | progress=1/2 resolved", lines_d)
            self.assertIn("[TICKET_RESOLVED] Ticket 02 | progress=2/2 resolved", lines_d)

    def test_edge_ccsync_01_heartbeat_preserved_and_standalone_multi_wave_parity(self) -> None:
        """[EDGE-CCSYNC-01] format_progress_heartbeat() stays verbatim and standalone --frontier --auto completes 2-wave DAG to DAG_COMPLETE."""
        probe = ActivityProbeResult(
            ticket_id="02",
            stage="STAGE_2_BUILDER",
            last_activity_ts=900.0,
            inactivity_seconds=45.7,
            elapsed_seconds=185.0,
            source="transcript.jsonl",
            transcript_path=None,
        )
        self.assertEqual(
            format_progress_heartbeat(probe),
            "[PROGRESS] Ticket 02 | stage=STAGE_2_BUILDER | last_tool=45s ago | elapsed=3m",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            ws = base / "ws_standalone"
            feat = _setup_feature_workspace(
                ws,
                "edge-ccsync",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent"),
                    ("02", "02-beta.md", "Beta", ["01"], "src/beta.py#run", "ready-for-agent"),
                ],
            )
            cid_1 = "aaaa1111-1111-4111-8111-111111111111"
            cid_2 = "bbbb2222-2222-4222-8222-222222222222"
            fake_bin = base / "bin_standalone"
            _write_fake_agentapi(
                fake_bin,
                (
                    "import json, os, re, subprocess, sys\n"
                    "from pathlib import Path\n"
                    f"repo = Path({str(ws)!r})\n"
                    "prompt = sys.argv[-1]\n"
                    "m = re.search(r'/issues/(\\d+)-', prompt)\n"
                    "tid = m.group(1) if m else '01'\n"
                    "(repo / 'src').mkdir(exist_ok=True)\n"
                    "(repo / 'src' / f't_{tid}.py').write_text('OK = 1\\n', encoding='utf-8')\n"
                    "env = dict(os.environ)\n"
                    "env['GIT_AUTHOR_NAME'] = 'Test User'\n"
                    "env['GIT_AUTHOR_EMAIL'] = 'test@example.com'\n"
                    "env['GIT_COMMITTER_NAME'] = 'Test User'\n"
                    "env['GIT_COMMITTER_EMAIL'] = 'test@example.com'\n"
                    "subprocess.run(['git', 'add', f'src/t_{tid}.py'], cwd=str(repo), env=env, check=True)\n"
                    "subprocess.run(['git', 'commit', '-m', f'feat({tid}): done [{tid}]'], cwd=str(repo), env=env, check=True, stdout=subprocess.DEVNULL)\n"
                    f"cid = {cid_1!r} if tid == '01' else {cid_2!r}\n"
                    "print(json.dumps({'conversationId': cid}))\n"
                ),
            )
            out_buf = io.StringIO()
            err_buf = io.StringIO()
            with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                rc = spawn_main(
                    ["--frontier", "--auto", "--feature", "edge-ccsync", "--root", str(ws)],
                    env={"PATH": f"{fake_bin}:{os.environ.get('PATH', '')}"},
                )
            self.assertEqual(rc, 0, msg=f"STDOUT={out_buf.getvalue()!r} STDERR={err_buf.getvalue()!r}")
            out_text = out_buf.getvalue()
            self.assertIn("[TICKET_RESOLVED] Ticket 01 | progress=1/2 resolved", out_text)
            self.assertIn(f"[WAVE_SPAWNED] Wave 2 | Ticket 02 | conv={cid_2} | progress=1/2 resolved", out_text)
            self.assertIn("[TICKET_RESOLVED] Ticket 02 | progress=2/2 resolved", out_text)
            self.assertIn("DAG_COMPLETE:", out_text)
            final_st = load_state(feat)
            self.assertEqual(final_st.tickets["01"].status, "resolved")
            self.assertEqual(final_st.tickets["01"].conversationId, cid_1)
            self.assertEqual(final_st.tickets["02"].status, "resolved")
            self.assertEqual(final_st.tickets["02"].conversationId, cid_2)

    def test_ccsync_02_unclaim_via_spawner_clears_status_telemetry(self) -> None:
        """[ERR-CCSYNC-01] & [CCSYNC-02] spawn_main --unclaim clears conversationId from agy-matt status telemetry."""
        from scripts.agy_matt.cli import main as cli_main
        from scripts.agy_matt.state import claim_ticket, load_state

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir) / "ws_unclaim"
            feat = _setup_feature_workspace(
                ws,
                "unclaim-sync",
                [("02", "02-cli.md", "02: CLI Surface", [], "scripts/agy_matt/cli.py#main", "ready-for-agent")],
            )
            claim_ticket(
                feat,
                "02",
                claimed_by="worker-tab-02",
                conversation_id="dead-tab-uuid",
            )
            self.assertEqual(load_state(feat).tickets["02"].conversationId, "dead-tab-uuid")

            out_unclaim = io.StringIO()
            with contextlib.redirect_stdout(out_unclaim):
                rc_unclaim = spawn_main(["--unclaim", "02", "--feature", "unclaim-sync", "--root", str(ws)])
            self.assertEqual(rc_unclaim, 0)

            out_json = io.StringIO()
            with contextlib.redirect_stdout(out_json):
                rc_json = cli_main(["status", "--json", "--feature", "unclaim-sync", "--root", str(ws)])
            self.assertEqual(rc_json, 0)
            payload = json.loads(out_json.getvalue())
            self.assertEqual(payload["inProgress"], [])
            self.assertEqual(payload["readyFrontier"], ["02"])
            self.assertIsNone(payload["tickets"][0]["conversationId"])

            out_txt = io.StringIO()
            with contextlib.redirect_stdout(out_txt):
                rc_txt = cli_main(["status", "--feature", "unclaim-sync", "--root", str(ws)])
            self.assertEqual(rc_txt, 0)
            self.assertNotIn("dead-tab-uuid", out_txt.getvalue())
            self.assertIn("Active In-Progress: none", out_txt.getvalue())

    def test_sec_03_extract_conversation_id_from_payload_rejects_malformed_ids(self) -> None:
        """[SEC-03] extract_conversation_id_from_payload returns None for malformed conversationId payloads."""
        valid_uuid = "11111111-2222-4333-8444-555555555555"
        self.assertEqual(extract_conversation_id_from_payload({"conversationId": valid_uuid}), valid_uuid)
        self.assertEqual(
            extract_conversation_id_from_payload(
                json.dumps({"response": {"newConversation": {"conversationId": f"  {valid_uuid}  "}}})
            ),
            valid_uuid,
        )
        self.assertEqual(
            extract_conversation_id_from_payload({"conversation_id": "conv-01.alpha_1"}),
            "conv-01.alpha_1",
        )

        malformed_ids = (
            "conv 01",
            "conv\n01",
            "conv\r01",
            "conv\t01",
            "conv\x0001",
            "conv\x1b01",
            "..",
            "../evil",
            "conv..01",
            ".hidden",
            "conv/01",
            "conv\\01",
            "foo)[x](y)",
            "[title](https://evil.example)",
            f"../{valid_uuid}",
        )
        for bad_cid in malformed_ids:
            with self.subTest(bad_cid=bad_cid):
                self.assertIsNone(extract_conversation_id_from_payload({"conversationId": bad_cid}))
                self.assertIsNone(extract_conversation_id_from_payload({"conversation_id": bad_cid}))
                self.assertIsNone(
                    extract_conversation_id_from_payload(
                        {"response": {"newConversation": {"conversationId": bad_cid}}}
                    )
                )
                self.assertIsNone(
                    extract_conversation_id_from_payload(
                        json.dumps({"response": {"conversationId": bad_cid}})
                    )
                )


class TestGitLockDeferralAndWatchReattach(unittest.TestCase):
    def test_git_lock_grace_constants_exported_in_spawner_and_package(self) -> None:
        """Grace and pre-flight lock constants are exported with expected defaults in both __all__ lists."""
        self.assertEqual(DEFAULT_GIT_LOCK_GRACE_SECONDS, 60.0)
        self.assertEqual(DEFAULT_PREFLIGHT_GIT_LOCK_GRACE_SECONDS, 10.0)
        self.assertEqual(DEFAULT_PREFLIGHT_GIT_LOCK_SLEEP_SECONDS, 0.5)
        self.assertEqual(pkg_default_git_lock_grace_seconds, 60.0)
        self.assertEqual(pkg_default_preflight_git_lock_grace_seconds, 10.0)
        self.assertEqual(pkg_default_preflight_git_lock_sleep_seconds, 0.5)
        for name in (
            "DEFAULT_GIT_LOCK_GRACE_SECONDS",
            "DEFAULT_PREFLIGHT_GIT_LOCK_GRACE_SECONDS",
            "DEFAULT_PREFLIGHT_GIT_LOCK_SLEEP_SECONDS",
        ):
            self.assertIn(name, spawner_mod.__all__)
            self.assertIn(name, agy_matt_pkg.__all__)

    def test_gitlock_01_transient_lock_deferred_probes_continue_and_resets_on_recovery(self) -> None:
        """[GITLOCK-01] Transient GitLockError defers cleanly, throttles advisories, runs probes, and resets timer on recovery."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            feat = _setup_feature_workspace(
                ws,
                "lock-demo",
                [("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "in-progress")],
            )
            cid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
            st = load_state(feat)
            st.tickets["01"].conversationId = cid
            save_state(feat, st)

            clock = _FakeClock(0.0)
            tick_idx = 0
            tick_times = [0.0, 10.0, 35.0, 40.0, 50.0, 100.0, 105.0]
            lock_ticks = {0, 1, 2, 4, 5}
            probe_times: list[float] = []
            _spy_probe = _wrap_call_spy(
                probe_worker_activity,
                lambda _kw: probe_times.append(clock.now),
            )

            def _fake_reconcile(fdir: Path) -> ReconciliationSummary:
                nonlocal tick_idx
                current = tick_times[min(tick_idx, len(tick_times) - 1)]
                clock.now = current
                idx = tick_idx
                tick_idx += 1
                if idx in lock_ticks:
                    raise GitLockError("Transient .git/index.lock detected")
                loaded = load_state(fdir)
                if idx == 6:
                    loaded.tickets["01"].status = "resolved"
                    loaded.tickets["01"].commitSha = "1111111"
                    save_state(fdir, loaded)
                return ReconciliationSummary(
                    feature_dir=fdir,
                    state=loaded,
                    reconciled_tickets=["01"] if idx == 6 else [],
                    already_resolved=[],
                    resolved_ticket_ids={"01"} if idx == 6 else set(),
                    unresolved_tickets=[] if idx == 6 else ["01"],
                    verified_commits={"01": "1111111"} if idx == 6 else {},
                    unblocked_frontier=[],
                    task_graph_path=None,
                )

            out = io.StringIO()
            with mock.patch("scripts.agy_matt.spawner.probe_worker_activity", side_effect=_spy_probe):
                outcome = run_multi_wave_loop(
                    feat,
                    reconcile_fn=_fake_reconcile,
                    clock_fn=clock,
                    sleep_fn=lambda _s: None,
                    stream=out,
                    stall_timeout=600.0,
                    heartbeat_interval=30.0,
                    poll_interval=2.0,
                    git_lock_grace_seconds=60.0,
                    initial_spawned_conversations={"01": cid},
                    workspace_root=ws,
                )

            text = out.getvalue()
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(outcome.resolved_tickets, ["01"])
            self.assertIn(
                "[GIT_LOCK_WAIT] Deferring reconciliation due to transient .git/index.lock (waited=0s/60s)",
                text,
            )
            self.assertNotIn("waited=10s/60s", text)
            self.assertIn(
                "[GIT_LOCK_WAIT] Deferring reconciliation due to transient .git/index.lock (waited=35s/60s)",
                text,
            )
            # Second lock window at t=50s gets a fresh 60s budget (waited=0s/60s, then waited=50s/60s)
            self.assertEqual(text.count("waited=0s/60s"), 2)
            self.assertIn("waited=50s/60s", text)
            # Probes ran on every lock tick (t=0, 10, 35, 50, 100)
            for lock_t in (0.0, 10.0, 35.0, 50.0, 100.0):
                self.assertIn(lock_t, probe_times)

    def test_watch_reattach_01_single_wave_hydrates_conv_id_and_completes_cleanly(self) -> None:
        """[WATCH-REATTACH-01] --watch --single-wave hydrates persisted conversationId and exits 0 without spawn_wave_fn crash."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            feat = _setup_feature_workspace(
                ws,
                "watch-reattach",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "in-progress"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                ],
            )
            cid = "11111111-2222-3333-4444-555555555555"
            st = load_state(feat)
            st.tickets["01"].conversationId = cid
            save_state(feat, st)

            clock = _FakeClock(1000.0)
            captured_kwargs: dict[str, object] = {}
            sleep_count = 0
            _capture_loop = _wrap_call_spy(run_multi_wave_loop, captured_kwargs.update)

            def _sleep_and_resolve(_sec: float) -> None:
                nonlocal sleep_count
                sleep_count += 1
                clock.advance(2.0)
                if sleep_count == 1:
                    _commit_ticket_change(ws, "01", "src/first.py", "def run() -> int:\n    return 1\n")

            out = io.StringIO()
            with (
                mock.patch("scripts.agy_matt.spawner.run_multi_wave_loop", side_effect=_capture_loop),
                contextlib.redirect_stdout(out),
            ):
                rc = spawn_main(
                    ["--watch", "--single-wave", "--feature", "watch-reattach", "--root", str(ws)],
                    clock_fn=clock,
                    sleep_fn=_sleep_and_resolve,
                )

            text = out.getvalue()
            self.assertEqual(rc, 0)
            self.assertEqual(captured_kwargs.get("initial_spawned_conversations"), {"01": cid})
            self.assertIs(captured_kwargs.get("watch_attached"), True)
            self.assertIs(captured_kwargs.get("single_wave"), True)
            self.assertIn("[TICKET_RESOLVED] Ticket 01 | progress=1/2 resolved", text)
            self.assertIn("SINGLE_WAVE_COMPLETE", text)
            final_state = load_state(feat)
            self.assertEqual(final_state.tickets["01"].status, "resolved")
            self.assertEqual(final_state.tickets["02"].status, "ready-for-agent")

    def test_err_gitlock_01_persistent_lock_invalid_grace_and_standalone_fail_fast(self) -> None:
        """[ERR-GITLOCK-01] Persistent lock aborts after grace, invalid grace fails fast, and standalone phase APIs raise GitLockError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            feat = _setup_feature_workspace(
                ws,
                "lock-err",
                [("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "in-progress")],
            )
            lock_file = ws / ".git" / "index.lock"
            lock_file.write_text("locked", encoding="utf-8")
            state_bytes_before = (feat / "state.json").read_bytes()

            # (a) persistent lock exceeding 60.0s grace
            clock = _FakeClock(500.0)
            out_a = io.StringIO()
            outcome_a = run_multi_wave_loop(
                feat,
                clock_fn=clock,
                sleep_fn=lambda _s: clock.advance(20.0),
                stream=out_a,
                git_lock_grace_seconds=60.0,
                workspace_root=ws,
            )
            self.assertEqual(outcome_a.status, "ERROR")
            self.assertEqual(outcome_a.exit_code, 1)
            self.assertIn("🛑 [ERR-RECONCILE-FAILED]", outcome_a.diagnostic)
            self.assertIn("Persistent Git lock contention exceeded grace window (60s)", outcome_a.diagnostic)
            self.assertTrue(lock_file.exists())
            self.assertEqual((feat / "state.json").read_bytes(), state_bytes_before)

            # (b) invalid git_lock_grace_seconds values
            for bad_grace in (0, -5, True, False, float("nan"), float("inf"), float("-inf")):
                with self.subTest(bad_grace=bad_grace):
                    out_b = io.StringIO()
                    outcome_b = run_multi_wave_loop(
                        feat,
                        git_lock_grace_seconds=bad_grace,
                        stream=out_b,
                        workspace_root=ws,
                    )
                    self.assertEqual(outcome_b.status, "ERROR")
                    self.assertEqual(outcome_b.exit_code, 1)
                    self.assertIn("🛑 [ERR-CONFIG-FAILED]", outcome_b.diagnostic)

            # (c) standalone reconcile_feature / start_phase / report_phase preserve fail-fast GitLockError
            with self.assertRaises(GitLockError) as rec_ctx:
                reconcile_feature(feat, repo_dir=ws, render=True)
            self.assertIsInstance(rec_ctx.exception, StateConflictError)

            with self.assertRaises(GitLockError) as start_ctx:
                start_phase(feat, "code-review", repo_dir=ws, render=True)
            self.assertIsInstance(start_ctx.exception, StateConflictError)

            with self.assertRaises(GitLockError) as rep_ctx:
                report_phase(feat, "code-review", "PASS", repo_dir=ws, render=True)
            self.assertIsInstance(rep_ctx.exception, StateConflictError)

            self.assertTrue(lock_file.exists())
            self.assertEqual((feat / "state.json").read_bytes(), state_bytes_before)

    def test_err_gitlock_02_non_lock_conflict_and_exhausted_preflight_lock(self) -> None:
        """[ERR-GITLOCK-02] Non-lock StateConflictError aborts on tick 1 without [GIT_LOCK_WAIT]; pre-flight wave lock respects 10s grace."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            feat = _setup_feature_workspace(
                ws,
                "lock-nonlock",
                [("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "ready-for-agent")],
            )
            # (a) Detached HEAD raises bare StateConflictError (not GitLockError)
            head_sha = _git(ws, "rev-parse", "HEAD")
            _git(ws, "checkout", "--detach", head_sha)
            out_a = io.StringIO()
            sleep_calls_a: list[float] = []
            outcome_a = run_multi_wave_loop(
                feat,
                sleep_fn=sleep_calls_a.append,
                stream=out_a,
                workspace_root=ws,
            )
            self.assertEqual(outcome_a.status, "ERROR")
            self.assertEqual(outcome_a.exit_code, 1)
            self.assertIn("🛑 [ERR-RECONCILE-FAILED]", outcome_a.diagnostic)
            self.assertNotIn("[GIT_LOCK_WAIT]", out_a.getvalue())
            self.assertEqual(sleep_calls_a, [])

            # Non-lock StateConflictError on wave-spawn pre-flight fails immediately without retrying
            stderr_detached = io.StringIO()
            sleep_calls_detached: list[float] = []
            with contextlib.redirect_stderr(stderr_detached):
                rc_det = spawn_main(
                    ["--frontier", "--feature", "lock-nonlock", "--root", str(ws)],
                    clock_fn=_FakeClock(0.0),
                    sleep_fn=sleep_calls_detached.append,
                )
            self.assertEqual(rc_det, 1)
            self.assertIn("🛑 [ERR-CLAIM-FAILED]", stderr_detached.getvalue())
            self.assertEqual(sleep_calls_detached, [])

            # Return to branch for (b) pre-flight GitLockError test
            _git(ws, "checkout", "feat/lock-nonlock")
            lock_file = ws / ".git" / "index.lock"
            lock_file.write_text("locked", encoding="utf-8")

            clock_b = _FakeClock(100.0)
            sleeps_b: list[float] = []

            def _advance_b(sec: float) -> None:
                sleeps_b.append(sec)
                clock_b.advance(sec)

            stderr_b = io.StringIO()
            with contextlib.redirect_stderr(stderr_b):
                rc_b = spawn_main(
                    ["--frontier", "--feature", "lock-nonlock", "--root", str(ws)],
                    clock_fn=clock_b,
                    sleep_fn=_advance_b,
                )
            self.assertEqual(rc_b, 1)
            self.assertIn("🛑 [ERR-CLAIM-FAILED]", stderr_b.getvalue())
            self.assertTrue(sleeps_b)
            self.assertTrue(all(s == 0.5 for s in sleeps_b))
            self.assertGreaterEqual(clock_b.now - 100.0, 10.0)
            self.assertTrue(lock_file.exists())
            self.assertEqual(load_state(feat).tickets["01"].status, "ready-for-agent")

            # Transient pre-flight lock clearing before 10s succeeds on wave spawn
            clock_c = _FakeClock(200.0)
            sleeps_c: list[float] = []

            def _advance_and_clear(sec: float) -> None:
                sleeps_c.append(sec)
                clock_c.advance(sec)
                if len(sleeps_c) == 2 and lock_file.exists():
                    lock_file.unlink()

            stdout_c = io.StringIO()
            with contextlib.redirect_stdout(stdout_c):
                rc_c = spawn_main(
                    ["--frontier", "--feature", "lock-nonlock", "--root", str(ws)],
                    env={"AGY_SPAWN_TABS": "0"},
                    clock_fn=clock_c,
                    sleep_fn=_advance_and_clear,
                )
            self.assertEqual(rc_c, 0)
            self.assertEqual(len(sleeps_c), 2)

    def test_err_gitlock_03_corrupt_execution_state_degrades_and_corrupt_state_aborts(self) -> None:
        """[ERR-GITLOCK-03] Corrupt execution-state.json degrades to stage=unknown on tick-1 lock; corrupt state.json aborts cleanly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            feat = _setup_feature_workspace(
                ws,
                "lock-io",
                [("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "in-progress")],
            )
            (feat / "execution-state.json").write_text('{"activeStage":', encoding="utf-8")

            # (a) tick-1 GitLockError with initial_spawned_conversations=None and corrupt execution-state.json
            clock = _FakeClock(0.0)
            calls = 0

            def _fake_reconcile(fdir: Path) -> ReconciliationSummary:
                nonlocal calls
                calls += 1
                if calls == 1:
                    raise GitLockError("tick-1 lock")
                st = load_state(fdir)
                st.tickets["01"].status = "resolved"
                st.tickets["01"].commitSha = "abcdef1"
                save_state(fdir, st)
                return ReconciliationSummary(
                    feature_dir=fdir,
                    state=st,
                    reconciled_tickets=["01"],
                    already_resolved=[],
                    resolved_ticket_ids={"01"},
                    unresolved_tickets=[],
                    verified_commits={"01": "abcdef1"},
                    unblocked_frontier=[],
                    task_graph_path=None,
                )

            out_a = io.StringIO()
            outcome_a = run_multi_wave_loop(
                feat,
                reconcile_fn=_fake_reconcile,
                clock_fn=clock,
                sleep_fn=lambda _s: clock.advance(2.0),
                stream=out_a,
                heartbeat_interval=0.0,
                git_lock_grace_seconds=60.0,
                initial_spawned_conversations=None,
                workspace_root=ws,
            )
            self.assertEqual(outcome_a.status, "DAG_COMPLETE")
            self.assertEqual(outcome_a.exit_code, 0)
            text_a = out_a.getvalue()
            self.assertIn("[GIT_LOCK_WAIT]", text_a)
            self.assertIn("stage=unknown", text_a)

            # (b) corrupt state.json during GitLockError fallback read aborts cleanly
            (feat / "state.json").write_text('{"schemaVersion":', encoding="utf-8")

            def _always_lock(_fdir: Path) -> ReconciliationSummary:
                raise GitLockError("still locked")

            out_b = io.StringIO()
            outcome_b = run_multi_wave_loop(
                feat,
                reconcile_fn=_always_lock,
                clock_fn=_FakeClock(0.0),
                sleep_fn=lambda _s: None,
                stream=out_b,
                git_lock_grace_seconds=60.0,
                workspace_root=ws,
            )
            self.assertEqual(outcome_b.status, "ERROR")
            self.assertEqual(outcome_b.exit_code, 1)
            self.assertIn("🛑 [ERR-RECONCILE-FAILED]", outcome_b.diagnostic)

    def test_edge_watch_reattach_01_zero_in_progress_preflight_defer_and_skill_contract(self) -> None:
        """[EDGE-WATCH-REATTACH-01] 0 in-progress watch exits 0, pre-flight lock defers into loop, and SKILL.md stays <= 20,000 body bytes."""
        # (a) 2-ticket DAG: 01 resolved, 02 ready-for-agent (0 in-progress)
        with tempfile.TemporaryDirectory() as tmpdir_a:
            ws_a = Path(tmpdir_a)
            _setup_feature_workspace(
                ws_a,
                "edge-zero-ip",
                [
                    ("01", "01-first.md", "First", [], "src/first.py#run", "resolved"),
                    ("02", "02-second.md", "Second", ["01"], "src/second.py#run", "ready-for-agent"),
                ],
            )
            out_a = io.StringIO()
            with contextlib.redirect_stdout(out_a):
                rc_a = spawn_main(
                    ["--watch", "--single-wave", "--feature", "edge-zero-ip", "--root", str(ws_a)],
                    clock_fn=_FakeClock(0.0),
                    sleep_fn=lambda _s: None,
                )
            self.assertEqual(rc_a, 0)
            self.assertIn("SINGLE_WAVE_COMPLETE", out_a.getvalue())

        # (b) 1-ticket DAG: 01 resolved (0 in-progress) with transient pre-flight .git/index.lock
        with tempfile.TemporaryDirectory() as tmpdir_b:
            ws_b = Path(tmpdir_b)
            _setup_feature_workspace(
                ws_b,
                "edge-preflight-defer",
                [("01", "01-only.md", "Only", [], "src/only.py#run", "resolved")],
            )
            lock_b = ws_b / ".git" / "index.lock"
            lock_b.write_text("locked", encoding="utf-8")

            clock_b = _FakeClock(0.0)

            def _clear_on_sleep(_sec: float) -> None:
                clock_b.advance(2.0)
                if lock_b.exists():
                    lock_b.unlink()

            out_b = io.StringIO()
            with contextlib.redirect_stdout(out_b):
                rc_b = spawn_main(
                    ["--watch", "--single-wave", "--feature", "edge-preflight-defer", "--root", str(ws_b)],
                    clock_fn=clock_b,
                    sleep_fn=_clear_on_sleep,
                )
            self.assertEqual(rc_b, 0)
            text_b = out_b.getvalue()
            self.assertIn("[GIT_LOCK_WAIT]", text_b)
            self.assertIn("DAG_COMPLETE", text_b)

        # (c) skills/implement-spawn/SKILL.md audit
        skill_path = REPO_ROOT / "skills" / "implement-spawn" / "SKILL.md"
        skill_text = skill_path.read_text(encoding="utf-8")
        self.assertIn("agy-matt status --json --feature <slug>", skill_text)
        self.assertIn("agy-matt spawn --watch --single-wave --feature <slug>", skill_text)
        self.assertIn("Maintenance-Only Fallback", skill_text)
        parts = skill_text.split("---", 2)
        self.assertEqual(len(parts), 3)
        body_bytes = len(parts[2].lstrip("\r\n").encode("utf-8"))
        self.assertLessEqual(body_bytes, 20000, msg=f"SKILL.md body {body_bytes} > 20000 bytes")


class TestLockFreeGitProbeAndForensics(unittest.TestCase):
    def test_lockfree_01_spawner_constants_and_read_only_git_flags_and_env(self) -> None:
        """[LOCKFREE-01-SPAWNER] Exported constants and lock-free flags/env/timeout on git log & git status."""
        self.assertEqual(DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS, 10.0)
        self.assertEqual(DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS, 15.0)
        self.assertEqual(pkg_default_git_subprocess_timeout_seconds, 10.0)
        self.assertEqual(pkg_default_git_probe_min_interval_seconds, 15.0)
        self.assertIs(pkg_collect_git_lock_forensics, collect_git_lock_forensics)
        for name in (
            "DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS",
            "DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS",
            "collect_git_lock_forensics",
        ):
            self.assertIn(name, spawner_mod.__all__)
            self.assertIn(name, agy_matt_pkg.__all__)

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            feat = _setup_feature_workspace(
                ws,
                "lockfree-01",
                [("01", "01-alpha.md", "Alpha", [], "pkg/alpha.py#run", "in-progress")],
                with_git=True,
            )
            modified = ws / "src" / "alpha.py"
            modified.parent.mkdir(parents=True, exist_ok=True)
            modified.write_text("VALUE = 1\n", encoding="utf-8")

            captured_calls: list[tuple[list[str], dict[str, str] | None, float | None]] = []
            real_run = subprocess.run

            def _capture_run(
                args: list[str],
                *,
                cwd: str | None = None,
                env: Mapping[str, str] | None = None,
                capture_output: bool = False,
                text: bool = False,
                encoding: str | None = None,
                errors: str | None = None,
                timeout: float | None = None,
                check: bool = False,
            ) -> subprocess.CompletedProcess[str]:
                env_copy = dict(env) if env is not None else None
                captured_calls.append((list(args), env_copy, timeout))
                return real_run(
                    args,
                    cwd=cwd,
                    env=env,
                    capture_output=capture_output,
                    text=text,
                    encoding=encoding,
                    errors=errors,
                    timeout=timeout,
                    check=check,
                )

            now = os.stat(modified).st_mtime + 4.0
            for old_f in (feat / "state.json", feat / "issues" / "01-alpha.md"):
                os.utime(old_f, (now - 300.0, now - 300.0))

            prior_env = os.environ.pop("GIT_OPTIONAL_LOCKS", None)
            try:
                with mock.patch("scripts.agy_matt.spawner.subprocess.run", side_effect=_capture_run):
                    probe = probe_worker_activity(
                        feat,
                        "01",
                        started_at=now - 100.0,
                        now=now,
                        workspace_root=ws,
                        include_git=True,
                    )
                self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            finally:
                if prior_env is not None:
                    os.environ["GIT_OPTIONAL_LOCKS"] = prior_env

            self.assertEqual(probe.source, "git")
            self.assertAlmostEqual(probe.inactivity_seconds, 4.0, places=2)
            self.assertFalse((ws / ".git" / "index.lock").exists())

            self.assertEqual(len(captured_calls), 2)
            cmds = [c[0] for c in captured_calls]
            self.assertEqual(cmds[0], ["git", "--no-optional-locks", "log", "-1", "--format=%ct"])
            self.assertEqual(
                cmds[1],
                ["git", "--no-optional-locks", "status", "--porcelain", "-z", "-uall"],
            )
            for _cmd, call_env, call_timeout in captured_calls:
                self.assertIsNotNone(call_env)
                assert call_env is not None
                self.assertEqual(call_env.get("GIT_OPTIONAL_LOCKS"), "0")
                self.assertEqual(call_timeout, 10.0)

    def test_lockfree_02_porcelain_z_handles_spaced_quoted_non_ascii_rename_copy_untracked_deleted(
        self,
    ) -> None:
        """[LOCKFREE-02] NUL-delimited git status stats spaced/quoted/non-ASCII/rename/copy/untracked and skips deleted."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            feat = _setup_feature_workspace(
                ws,
                "lockfree-02",
                [("01", "01-alpha.md", "Alpha", [], "pkg/alpha.py#run", "in-progress")],
                with_git=True,
            )

            # Commit baseline files so we can exercise modified, renamed, copied, untracked, and deleted entries
            quoted_rel = 'src/my file "quoted" café.py'
            old_rename_rel = "old name.py"
            new_rename_rel = "new name.py"
            orig_copy_rel = "src orig.py"
            dest_copy_rel = "copy name.py"
            gone_rel = "gone.py"
            staged_gone_rel = "staged_gone.py"
            untracked_rel = "nested/new.py"

            for rel, body in (
                (quoted_rel, "v = 1\n"),
                (old_rename_rel, "rename_payload = 1\n" * 10),
                (orig_copy_rel, "copy_payload = 2\n" * 10),
                (gone_rel, "bye = 1\n"),
                (staged_gone_rel, "bye2 = 1\n"),
            ):
                p = ws / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body, encoding="utf-8")
            _git(ws, "add", ".")
            _git(ws, "commit", "-m", "chore: seed special filenames")

            # Mutate files in working tree / index
            (ws / quoted_rel).write_text("v = 2\n", encoding="utf-8")
            _git(ws, "mv", old_rename_rel, new_rename_rel)
            (ws / gone_rel).unlink()
            _git(ws, "rm", staged_gone_rel)
            untracked_path = ws / untracked_rel
            untracked_path.parent.mkdir(parents=True, exist_ok=True)
            untracked_path.write_text("new_file = True\n", encoding="utf-8")

            now = 1_750_000_000.0
            for old_f in (
                feat / "state.json",
                feat / "issues" / "01-alpha.md",
                ws / new_rename_rel,
                untracked_path,
            ):
                os.utime(old_f, (now - 300.0, now - 300.0))
            # Make spaced/quoted/non-ASCII file the freshest real working-tree signal (5s before now)
            os.utime(ws / quoted_rel, (now - 5.0, now - 5.0))

            probe_real = probe_worker_activity(
                feat,
                "01",
                started_at=now - 200.0,
                now=now,
                workspace_root=ws,
                include_git=True,
            )
            self.assertEqual(probe_real.source, "git")
            self.assertAlmostEqual(probe_real.inactivity_seconds, 5.0, places=2)

            # Explicitly test RM (rename+modify), C  (copy where orig_path has newer mtime that MUST be ignored),
            # ?? untracked, and D / D deleted via NUL-delimited porcelain -z payload
            (ws / dest_copy_rel).write_text("copy_payload = 2\n" * 10, encoding="utf-8")
            os.utime(ws / dest_copy_rel, (now - 7.0, now - 7.0))
            # Put a much fresher mtime on orig_copy_rel to prove orig_path is discarded and NOT stat'd
            os.utime(ws / orig_copy_rel, (now - 1.0, now - 1.0))
            os.utime(ws / new_rename_rel, (now - 12.0, now - 12.0))
            os.utime(untracked_path, (now - 15.0, now - 15.0))

            porcelain_z = (
                f"RM {new_rename_rel}\0{old_rename_rel}\0"
                f"C  {dest_copy_rel}\0{orig_copy_rel}\0"
                f"?? {untracked_rel}\0"
                f" D {gone_rel}\0"
                f"D  {staged_gone_rel}\0"
            )

            def _mock_git_run(
                cmd: list[str],
                *_args: object,
                **_kwargs: object,
            ) -> subprocess.CompletedProcess[str]:
                if "log" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, stdout=f"{int(now - 500)}\n", stderr="")
                return subprocess.CompletedProcess(cmd, 0, stdout=porcelain_z, stderr="")

            with mock.patch("scripts.agy_matt.spawner.subprocess.run", side_effect=_mock_git_run):
                probe_copy = probe_worker_activity(
                    feat,
                    "01",
                    started_at=now - 200.0,
                    now=now,
                    workspace_root=ws,
                    include_git=True,
                )
            self.assertEqual(probe_copy.source, "git")
            self.assertAlmostEqual(probe_copy.inactivity_seconds, 7.0, places=2)

    def test_lockfree_03_multi_wave_throttling_eviction_and_direct_include_git_default(self) -> None:
        """[LOCKFREE-03] 15s lazy throttle skips t=0s/t=24s, runs t=20s/t=36s, evicts on resolve, and defaults include_git=True."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            feat = _setup_feature_workspace(
                ws,
                "lockfree-throttle",
                [
                    ("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "in-progress"),
                    ("02", "02-beta.md", "Beta", [], "src/beta.py#run", "in-progress"),
                ],
                with_git=True,
            )
            app_data = ws / "antigravity"
            cid1 = "11111111-1111-1111-1111-111111111111"
            cid2 = "22222222-2222-2222-2222-222222222222"
            t1 = resolve_transcript_path(cid1, app_data_dir=app_data)
            t2 = resolve_transcript_path(cid2, app_data_dir=app_data)
            assert t1 is not None and t2 is not None
            t1.parent.mkdir(parents=True, exist_ok=True)
            t2.parent.mkdir(parents=True, exist_ok=True)
            t1.write_text('{"source":"MODEL","type":"PLANNER_RESPONSE","status":"RUNNING"}\n', encoding="utf-8")
            t2.write_text('{"source":"MODEL","type":"PLANNER_RESPONSE","status":"RUNNING"}\n', encoding="utf-8")

            t0 = 1_750_000_000.0
            for path_f in (
                feat / "state.json",
                feat / "issues" / "01-alpha.md",
                feat / "issues" / "02-beta.md",
                t1,
                t2,
            ):
                os.utime(path_f, (t0, t0))

            clock = _FakeClock(t0)
            tick_offsets = [0.0, 20.0, 24.0, 36.0, 40.0, 42.0]
            tick_idx = 0
            git_probe_offsets_t1: list[float] = []
            seen_throttle_keys_on_t40: set[str] = set()

            real_probe = spawner_mod.probe_worker_activity
            real_monitor = spawner_mod._monitor_active_tickets

            def _spy_probe(
                feature_dir: Path | str,
                ticket_id: str,
                conversation_id: str | None = None,
                *,
                started_at: float,
                now: float,
                app_data_dir: Path | str | None = None,
                workspace_root: Path | str | None = None,
                include_git: bool = True,
            ) -> ActivityProbeResult:
                if ticket_id == "01" and include_git:
                    git_probe_offsets_t1.append(round(now - t0, 3))
                return real_probe(
                    feature_dir,
                    ticket_id,
                    conversation_id,
                    started_at=started_at,
                    now=now,
                    app_data_dir=app_data_dir,
                    workspace_root=workspace_root,
                    include_git=include_git,
                )

            def _spy_monitor(
                base_dir: Path,
                ws_root: Path,
                in_progress_tids: list[str],
                spawned_convs: dict[str, str],
                active_started_at: dict[str, float],
                last_heartbeat_at: dict[str, float],
                last_git_probe_at: dict[str, float],
                *,
                now_mon: float,
                stall_timeout: float,
                heartbeat_interval: float,
                app_data_dir: Path | str | None,
                out: TextIO,
                allow_git_probe: bool = True,
            ) -> str | None:
                if round(clock.now - t0, 3) == 40.0:
                    seen_throttle_keys_on_t40.update(last_git_probe_at.keys())
                return real_monitor(
                    base_dir,
                    ws_root,
                    in_progress_tids,
                    spawned_convs,
                    active_started_at,
                    last_heartbeat_at,
                    last_git_probe_at,
                    now_mon=now_mon,
                    stall_timeout=stall_timeout,
                    heartbeat_interval=heartbeat_interval,
                    app_data_dir=app_data_dir,
                    out=out,
                    allow_git_probe=allow_git_probe,
                )

            def _fake_reconcile(fdir: Path) -> ReconciliationSummary:
                nonlocal tick_idx
                offset = tick_offsets[min(tick_idx, len(tick_offsets) - 1)]
                clock.now = t0 + offset
                idx = tick_idx
                tick_idx += 1
                loaded = load_state(fdir)
                # Keep ticket 02 transcript fresh so only ticket 01 drives git probes
                os.utime(t2, (clock.now, clock.now))
                if idx == 4:
                    # Resolve ticket 01 and mark quiescent at t=40s while ticket 02 stays active
                    loaded.tickets["01"].status = "resolved"
                    loaded.tickets["01"].commitSha = "a" * 40
                    save_state(fdir, loaded)
                    os.utime(fdir / "state.json", (t0, t0))
                    t1.write_text(
                        json.dumps(
                            {
                                "source": "MODEL",
                                "type": "PLANNER_RESPONSE",
                                "status": "DONE",
                                "tool_calls": [],
                            }
                        )
                        + "\n",
                        encoding="utf-8",
                    )
                elif idx >= 5:
                    loaded.tickets["02"].status = "resolved"
                    loaded.tickets["02"].commitSha = "b" * 40
                    save_state(fdir, loaded)
                    t2.write_text(
                        json.dumps(
                            {
                                "source": "MODEL",
                                "type": "PLANNER_RESPONSE",
                                "status": "DONE",
                                "tool_calls": [],
                            }
                        )
                        + "\n",
                        encoding="utf-8",
                    )
                resolved_list = [
                    tid for tid, t in loaded.tickets.items() if t.status == "resolved"
                ]
                return ReconciliationSummary(
                    feature_dir=fdir,
                    state=loaded,
                    reconciled_tickets=resolved_list,
                    already_resolved=[],
                    resolved_ticket_ids=set(resolved_list),
                    unresolved_tickets=[
                        tid for tid in loaded.tickets if tid not in resolved_list
                    ],
                    verified_commits={tid: loaded.tickets[tid].commitSha or "" for tid in resolved_list},
                    unblocked_frontier=[],
                    task_graph_path=None,
                )

            out = io.StringIO()
            with (
                mock.patch("scripts.agy_matt.spawner.probe_worker_activity", side_effect=_spy_probe),
                mock.patch("scripts.agy_matt.spawner._monitor_active_tickets", side_effect=_spy_monitor),
            ):
                outcome = run_multi_wave_loop(
                    feat,
                    reconcile_fn=_fake_reconcile,
                    clock_fn=clock,
                    sleep_fn=lambda _s: None,
                    stream=out,
                    app_data_dir=app_data,
                    stall_timeout=600.0,
                    heartbeat_interval=120.0,
                    poll_interval=2.0,
                    allow_shared_tree=True,
                    max_concurrency=2,
                    initial_spawned_conversations={"01": cid1, "02": cid2},
                    workspace_root=ws,
                )

            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(git_probe_offsets_t1, [20.0, 36.0])
            self.assertNotIn("01", seen_throttle_keys_on_t40)

            # Direct call omitting include_git defaults to include_git=True
            dirty_file = ws / "other" / "direct_git.py"
            dirty_file.parent.mkdir(parents=True, exist_ok=True)
            dirty_file.write_text("DIRECT = 1\n", encoding="utf-8")
            direct_now = t0 + 100.0
            os.utime(dirty_file, (direct_now - 3.0, direct_now - 3.0))
            for old_f in (feat / "state.json", feat / "issues" / "01-alpha.md"):
                os.utime(old_f, (direct_now - 90.0, direct_now - 90.0))

            direct_probe = probe_worker_activity(
                feat,
                "01",
                started_at=direct_now - 100.0,
                now=direct_now,
                workspace_root=ws,
            )
            self.assertEqual(direct_probe.source, "git")
            self.assertAlmostEqual(direct_probe.inactivity_seconds, 3.0, places=2)

            # Explicit include_git=False must never invoke _collect_git_activity_mtimes
            with mock.patch(
                "scripts.agy_matt.spawner._collect_git_activity_mtimes",
                side_effect=AssertionError("git probe must not run when include_git=False"),
            ):
                cheap_probe = probe_worker_activity(
                    feat,
                    "01",
                    started_at=direct_now - 100.0,
                    now=direct_now,
                    workspace_root=ws,
                    include_git=False,
                )
            self.assertNotEqual(cheap_probe.source, "git")

    def test_err_lockfree_01_spawner_unborn_head_and_timeout_respects_cooldown(self) -> None:
        """[ERR-LOCKFREE-01-SPAWNER] Unborn HEAD degrades silently to git status; timed-out probe still records 15s cooldown."""
        # (a) Unborn HEAD (git init without commits -> git log -1 exits 128) + untracked file
        with tempfile.TemporaryDirectory() as tmpdir_a:
            ws_a = Path(tmpdir_a)
            _git(ws_a, "init", "-b", "main")
            feat_a = _setup_feature_workspace(
                ws_a,
                "unborn-head",
                [("01", "01-init.md", "Init", [], "pkg/init.py#run", "in-progress")],
                with_git=False,
            )
            untracked = ws_a / "src" / "unborn_new.py"
            untracked.parent.mkdir(parents=True, exist_ok=True)
            untracked.write_text("UNBORN = True\n", encoding="utf-8")
            now_a = 1_750_000_000.0
            for old_f in (feat_a / "state.json", feat_a / "issues" / "01-init.md"):
                os.utime(old_f, (now_a - 200.0, now_a - 200.0))
            os.utime(untracked, (now_a - 6.0, now_a - 6.0))

            probe_a = probe_worker_activity(
                feat_a,
                "01",
                started_at=now_a - 150.0,
                now=now_a,
                workspace_root=ws_a,
                include_git=True,
            )
            self.assertEqual(probe_a.source, "git")
            self.assertAlmostEqual(probe_a.inactivity_seconds, 6.0, places=2)

        # (b) git status TimeoutExpired at t=20s still records last_git_probe_at["01"] = 20.0 -> t=24s skips retry storm
        with tempfile.TemporaryDirectory() as tmpdir_b:
            ws_b = Path(tmpdir_b)
            feat_b = _setup_feature_workspace(
                ws_b,
                "timeout-cooldown",
                [("01", "01-slow.md", "Slow", [], "src/slow.py#run", "in-progress")],
                with_git=True,
            )
            t0 = 1_750_000_000.0
            for old_f in (feat_b / "state.json", feat_b / "issues" / "01-slow.md"):
                os.utime(old_f, (t0, t0))

            clock = _FakeClock(t0)
            tick_offsets = [20.0, 24.0, 26.0]
            tick_idx = 0
            git_status_call_offsets: list[float] = []

            def _timeout_git_run(
                cmd: list[str],
                *_args: object,
                **_kwargs: object,
            ) -> subprocess.CompletedProcess[str]:
                if "status" in cmd:
                    git_status_call_offsets.append(round(clock.now - t0, 3))
                    raise subprocess.TimeoutExpired(cmd=cmd, timeout=10.0)
                return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="unborn")

            def _fake_reconcile(fdir: Path) -> ReconciliationSummary:
                nonlocal tick_idx
                offset = tick_offsets[min(tick_idx, len(tick_offsets) - 1)]
                clock.now = t0 + offset
                idx = tick_idx
                tick_idx += 1
                loaded = load_state(fdir)
                if idx >= 2:
                    loaded.tickets["01"].status = "resolved"
                    loaded.tickets["01"].commitSha = "c" * 40
                    save_state(fdir, loaded)
                resolved_list = ["01"] if idx >= 2 else []
                return ReconciliationSummary(
                    feature_dir=fdir,
                    state=loaded,
                    reconciled_tickets=resolved_list,
                    already_resolved=[],
                    resolved_ticket_ids=set(resolved_list),
                    unresolved_tickets=[] if idx >= 2 else ["01"],
                    verified_commits={"01": "c" * 40} if idx >= 2 else {},
                    unblocked_frontier=[],
                    task_graph_path=None,
                )

            out_b = io.StringIO()
            with mock.patch("scripts.agy_matt.spawner.subprocess.run", side_effect=_timeout_git_run):
                outcome_b = run_multi_wave_loop(
                    feat_b,
                    reconcile_fn=_fake_reconcile,
                    clock_fn=clock,
                    sleep_fn=lambda _s: None,
                    stream=out_b,
                    stall_timeout=600.0,
                    heartbeat_interval=120.0,
                    poll_interval=2.0,
                    workspace_root=ws_b,
                )

            self.assertEqual(outcome_b.status, "DAG_COMPLETE")
            self.assertEqual(outcome_b.exit_code, 0)
            self.assertEqual(git_status_call_offsets, [20.0])

    def test_edge_lockfree_01_spawner_scratch_exclusion_symlink_escape_and_non_git_fallback(
        self,
    ) -> None:
        """[EDGE-LOCKFREE-01-SPAWNER] .scratch ignored, escaping symlink rejected, non-Git fallback preserves os.environ."""
        prior_env = os.environ.pop("GIT_OPTIONAL_LOCKS", None)
        try:
            # (a) Git workspace with only .scratch/ and escaping symlink in git status -z
            with tempfile.TemporaryDirectory() as tmpdir_a:
                outer = Path(tmpdir_a)
                outside_secret = outer / "outside_fresh.txt"
                outside_secret.write_text("fresh outside\n", encoding="utf-8")

                ws_a = outer / "repo"
                feat_a = _setup_feature_workspace(
                    ws_a,
                    "edge-confinement",
                    [("01", "01-sec.md", "Sec", [], "src/sec.py#run", "in-progress")],
                    with_git=True,
                )
                scratch_temp = feat_a / "temp.txt"
                scratch_temp.write_text("scratch noise\n", encoding="utf-8")
                escape_link = ws_a / "escape_link.txt"
                escape_link.symlink_to(outside_secret)

                now_a = 1_750_000_000.0
                for old_f in (feat_a / "state.json", feat_a / "issues" / "01-sec.md"):
                    os.utime(old_f, (now_a - 200.0, now_a - 200.0))
                os.utime(scratch_temp, (now_a - 2.0, now_a - 2.0))
                os.utime(outside_secret, (now_a - 1.0, now_a - 1.0))

                porcelain_z = f"?? .scratch/edge-confinement/temp.txt\0?? escape_link.txt\0"

                def _mock_git_a(
                    cmd: list[str],
                    *_args: object,
                    **_kwargs: object,
                ) -> subprocess.CompletedProcess[str]:
                    if "log" in cmd:
                        return subprocess.CompletedProcess(cmd, 0, stdout=f"{int(now_a - 500)}\n", stderr="")
                    return subprocess.CompletedProcess(cmd, 0, stdout=porcelain_z, stderr="")

                with mock.patch("scripts.agy_matt.spawner.subprocess.run", side_effect=_mock_git_a):
                    probe_a = probe_worker_activity(
                        feat_a,
                        "01",
                        started_at=now_a - 300.0,
                        now=now_a,
                        workspace_root=ws_a,
                        include_git=True,
                    )
                self.assertNotEqual(probe_a.source, "git")
                self.assertAlmostEqual(probe_a.inactivity_seconds, 200.0, places=2)

            # (b) Non-Git workspace falls back to bounded directory walk without mutating os.environ
            with tempfile.TemporaryDirectory() as tmpdir_b:
                ws_b = Path(tmpdir_b)
                feat_b = _setup_feature_workspace(
                    ws_b,
                    "edge-nongit",
                    [("01", "01-ng.md", "NoGit", [], "pkg/ng.py#run", "in-progress")],
                    with_git=False,
                )
                src_file = ws_b / "src" / "work.py"
                src_file.parent.mkdir(parents=True, exist_ok=True)
                src_file.write_text("WORK = 1\n", encoding="utf-8")
                scratch_noise = feat_b / "noise.txt"
                scratch_noise.write_text("noise\n", encoding="utf-8")

                now_b = 1_750_000_000.0
                for old_f in (feat_b / "state.json", feat_b / "issues" / "01-ng.md"):
                    os.utime(old_f, (now_b - 250.0, now_b - 250.0))
                os.utime(src_file, (now_b - 8.0, now_b - 8.0))
                os.utime(scratch_noise, (now_b - 1.0, now_b - 1.0))

                probe_b = probe_worker_activity(
                    feat_b,
                    "01",
                    started_at=now_b - 300.0,
                    now=now_b,
                    workspace_root=ws_b,
                    include_git=True,
                )
                self.assertEqual(probe_b.source, "git")
                self.assertAlmostEqual(probe_b.inactivity_seconds, 8.0, places=2)
                self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
        finally:
            if prior_env is not None:
                os.environ["GIT_OPTIONAL_LOCKS"] = prior_env

    def test_forensics_01_grace_timeout_emits_lock_forensics_and_advisory_without_deleting_lock(
        self,
    ) -> None:
        """[FORENSICS-01] Grace-window timeout appends lock_forensics(size=0B, age=65s, local_git_pids=0) + advisory without unlinking lock."""
        with tempfile.TemporaryDirectory() as tmpdir:
            outer = Path(tmpdir)
            ws = outer / "repo"
            mock_proc = outer / "mock_proc"
            mock_proc.mkdir(parents=True)
            (mock_proc / "999").mkdir()
            (mock_proc / "999" / "comm").write_text("python3\n", encoding="utf-8")

            feat = _setup_feature_workspace(
                ws,
                "forensics-01",
                [("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "in-progress")],
                with_git=True,
            )
            lock_file = ws / ".git" / "index.lock"
            lock_file.write_bytes(b"")

            t0 = 1_750_000_000.0
            # At t0 + 60.0 (grace timeout), lock mtime at t0 - 5.0 yields age=65s
            os.utime(lock_file, (t0 - 5.0, t0 - 5.0))
            clock = _FakeClock(t0)

            real_forensics = collect_git_lock_forensics

            def _bound_forensics(
                ws_root: Path,
                *,
                now: float | None = None,
                proc_dir: Path | None = None,
            ) -> str:
                return real_forensics(ws_root, now=now, proc_dir=mock_proc)

            out = io.StringIO()
            with mock.patch(
                "scripts.agy_matt.spawner.collect_git_lock_forensics",
                side_effect=_bound_forensics,
            ):
                outcome = run_multi_wave_loop(
                    feat,
                    reconcile_fn=lambda _fdir: (_ for _ in ()).throw(
                        GitLockError("Active Git lock (.git/index.lock)")
                    ),
                    clock_fn=clock,
                    sleep_fn=lambda _s: clock.advance(20.0),
                    stream=out,
                    git_lock_grace_seconds=60.0,
                    workspace_root=ws,
                )

            self.assertEqual(outcome.status, "ERROR")
            self.assertEqual(outcome.exit_code, 1)
            self.assertIn("🛑 [ERR-RECONCILE-FAILED]", outcome.diagnostic)
            self.assertIn(
                "Persistent Git lock contention exceeded grace window (60s):",
                outcome.diagnostic,
            )
            self.assertIn(
                "| lock_forensics(size=0B, age=65s, local_git_pids=0)",
                outcome.diagnostic,
            )
            self.assertIn(
                "Advisory: 0-byte .git/index.lock with 0 local git PIDs — "
                "confirm no host/Windows/IDE Git process is active before removing .git/index.lock.",
                outcome.diagnostic,
            )
            self.assertTrue(lock_file.exists())
            self.assertEqual(lock_file.stat().st_size, 0)

    def test_forensics_02_lock_wait_suppresses_git_probe_without_mutating_throttle_map(
        self,
    ) -> None:
        """[FORENSICS-02] except GitLockError deferral passes allow_git_probe=False, runs zero git subprocesses, and never mutates last_git_probe_at."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            feat = _setup_feature_workspace(
                ws,
                "forensics-02",
                [("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "in-progress")],
                with_git=True,
            )
            app_data = ws / "antigravity"
            cid = "33333333-3333-3333-3333-333333333333"
            transcript = resolve_transcript_path(cid, app_data_dir=app_data)
            assert transcript is not None
            transcript.parent.mkdir(parents=True, exist_ok=True)
            transcript.write_text('{"source":"MODEL","type":"PLANNER_RESPONSE","status":"RUNNING"}\n', encoding="utf-8")
            (feat / "execution-state.json").write_text(
                json.dumps({"ticketId": "01", "activeStage": "STAGE_2_BUILDER"}) + "\n",
                encoding="utf-8",
            )

            t0 = 1_750_000_000.0
            for path_f in (
                feat / "state.json",
                feat / "execution-state.json",
                feat / "issues" / "01-alpha.md",
                transcript,
            ):
                os.utime(path_f, (t0, t0))

            clock = _FakeClock(t0)
            tick_offsets = [0.0, 20.0, 40.0, 45.0]
            tick_idx = 0
            throttle_snapshots_during_lock: list[dict[str, float]] = []
            probed_stages: list[str] = []

            real_probe = spawner_mod.probe_worker_activity
            real_monitor = spawner_mod._monitor_active_tickets

            def _spy_probe(
                feature_dir: Path | str,
                ticket_id: str,
                conversation_id: str | None = None,
                *,
                started_at: float,
                now: float,
                app_data_dir: Path | str | None = None,
                workspace_root: Path | str | None = None,
                include_git: bool = True,
            ) -> ActivityProbeResult:
                res = real_probe(
                    feature_dir,
                    ticket_id,
                    conversation_id,
                    started_at=started_at,
                    now=now,
                    app_data_dir=app_data_dir,
                    workspace_root=workspace_root,
                    include_git=include_git,
                )
                probed_stages.append(res.stage)
                return res

            def _spy_monitor(
                base_dir: Path,
                ws_root: Path,
                in_progress_tids: list[str],
                spawned_convs: dict[str, str],
                active_started_at: dict[str, float],
                last_heartbeat_at: dict[str, float],
                last_git_probe_at: dict[str, float],
                *,
                now_mon: float,
                stall_timeout: float,
                heartbeat_interval: float,
                app_data_dir: Path | str | None,
                out: TextIO,
                allow_git_probe: bool = True,
            ) -> str | None:
                res = real_monitor(
                    base_dir,
                    ws_root,
                    in_progress_tids,
                    spawned_convs,
                    active_started_at,
                    last_heartbeat_at,
                    last_git_probe_at,
                    now_mon=now_mon,
                    stall_timeout=stall_timeout,
                    heartbeat_interval=heartbeat_interval,
                    app_data_dir=app_data_dir,
                    out=out,
                    allow_git_probe=allow_git_probe,
                )
                if not allow_git_probe:
                    throttle_snapshots_during_lock.append(dict(last_git_probe_at))
                return res

            def _fake_reconcile(fdir: Path) -> ReconciliationSummary:
                nonlocal tick_idx
                offset = tick_offsets[min(tick_idx, len(tick_offsets) - 1)]
                clock.now = t0 + offset
                idx = tick_idx
                tick_idx += 1
                if idx < 3:
                    raise GitLockError("Transient .git/index.lock held")
                loaded = load_state(fdir)
                loaded.tickets["01"].status = "resolved"
                loaded.tickets["01"].commitSha = "d" * 40
                save_state(fdir, loaded)
                transcript.write_text(
                    json.dumps(
                        {
                            "source": "MODEL",
                            "type": "PLANNER_RESPONSE",
                            "status": "DONE",
                            "tool_calls": [],
                        }
                    )
                    + "\n",
                    encoding="utf-8",
                )
                return ReconciliationSummary(
                    feature_dir=fdir,
                    state=loaded,
                    reconciled_tickets=["01"],
                    already_resolved=[],
                    resolved_ticket_ids={"01"},
                    unresolved_tickets=[],
                    verified_commits={"01": "d" * 40},
                    unblocked_frontier=[],
                    task_graph_path=None,
                )

            out = io.StringIO()
            with (
                mock.patch(
                    "scripts.agy_matt.spawner.subprocess.run",
                    side_effect=AssertionError("git subprocess must NOT run during GitLockError deferral"),
                ),
                mock.patch("scripts.agy_matt.spawner.probe_worker_activity", side_effect=_spy_probe),
                mock.patch("scripts.agy_matt.spawner._monitor_active_tickets", side_effect=_spy_monitor),
            ):
                outcome = run_multi_wave_loop(
                    feat,
                    reconcile_fn=_fake_reconcile,
                    clock_fn=clock,
                    sleep_fn=lambda _s: None,
                    stream=out,
                    app_data_dir=app_data,
                    stall_timeout=600.0,
                    heartbeat_interval=30.0,
                    poll_interval=2.0,
                    git_lock_grace_seconds=60.0,
                    initial_spawned_conversations={"01": cid},
                    workspace_root=ws,
                )

            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(len(throttle_snapshots_during_lock), 3)
            for snap in throttle_snapshots_during_lock:
                self.assertEqual(snap, {})
            self.assertTrue(all(s == "STAGE_2_BUILDER" for s in probed_stages))

    def test_err_forensics_01_unavailable_degradation_and_rejects_clean_stale_lock_flag(
        self,
    ) -> None:
        """[ERR-FORENSICS-01] Nonexistent proc_dir, PermissionError, vanished lock / non-Git degrade cleanly; --clean-stale-lock rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            outer = Path(tmpdir)
            ws = outer / "repo"
            ws.mkdir()
            _init_git_repo(ws)
            lock_file = ws / ".git" / "index.lock"
            lock_file.write_bytes(b"")
            now = 1_750_000_000.0
            os.utime(lock_file, (now - 12.0, now - 12.0))

            # (a) Nonexistent proc_dir -> local_git_pids=unavailable, no 0-byte advisory
            res_nonexistent = collect_git_lock_forensics(ws, now=now, proc_dir=outer / "no_such_proc")
            self.assertEqual(
                res_nonexistent,
                "lock_forensics(size=0B, age=12s, local_git_pids=unavailable)",
            )
            self.assertNotIn("Advisory:", res_nonexistent)

            # (b) PermissionError listing proc_dir + vanished lockfile -> all unavailable, no advisory
            lock_file.unlink()
            locked_proc = outer / "locked_proc"
            locked_proc.mkdir()
            os.chmod(locked_proc, 0)
            try:
                res_perm = collect_git_lock_forensics(ws, now=now, proc_dir=locked_proc)
            finally:
                os.chmod(locked_proc, stat.S_IRWXU)
            self.assertEqual(
                res_perm,
                "lock_forensics(size=unavailable, age=unavailable, local_git_pids=unavailable)",
            )
            self.assertNotIn("Advisory:", res_perm)

            # (c) Non-Git workspace -> size=unavailable, age=unavailable, no advisory
            non_git_ws = outer / "plain_dir"
            non_git_ws.mkdir()
            empty_proc = outer / "empty_proc"
            empty_proc.mkdir()
            res_nongit = collect_git_lock_forensics(non_git_ws, now=now, proc_dir=empty_proc)
            self.assertEqual(
                res_nongit,
                "lock_forensics(size=unavailable, age=unavailable, local_git_pids=0)",
            )
            self.assertNotIn("Advisory:", res_nongit)

        # (d) build_spawn_parser() rejects --clean-stale-lock
        parser = spawner_mod.build_spawn_parser()
        stderr_buf = io.StringIO()
        with contextlib.redirect_stderr(stderr_buf), self.assertRaises(SystemExit) as exit_ctx:
            parser.parse_args(["--clean-stale-lock"])
        self.assertEqual(exit_ctx.exception.code, 2)
        self.assertIn("--clean-stale-lock", stderr_buf.getvalue())

    def test_edge_forensics_01_proc_cmdline_fallback_non_git_exclusion_and_worktree_lock(
        self,
    ) -> None:
        """[EDGE-FORENSICS-01] comm + cmdline fallback counts git/git-*, excludes digit/python3, and resolves worktree gitdir lock."""
        with tempfile.TemporaryDirectory() as tmpdir:
            outer = Path(tmpdir)
            now = 1_750_000_000.0

            # (a) Standard repo with 0-byte lock + 2 active git PIDs (1 via comm, 1 via cmdline fallback)
            ws_main = outer / "main_repo"
            ws_main.mkdir()
            _init_git_repo(ws_main)
            main_lock = ws_main / ".git" / "index.lock"
            main_lock.write_bytes(b"")
            os.utime(main_lock, (now - 30.0, now - 30.0))

            proc_a = outer / "proc_a"
            proc_a.mkdir()
            # PID 100: comm="git"
            (proc_a / "100").mkdir()
            (proc_a / "100" / "comm").write_text("git\n", encoding="utf-8")
            # PID 101: comm missing/unreadable -> cmdline fallback to /usr/bin/git-receive-pack
            (proc_a / "101").mkdir()
            (proc_a / "101" / "cmdline").write_bytes(b"/usr/bin/git-receive-pack\x00repo\x00")
            # PID 102: comm="digit" (must NOT match)
            (proc_a / "102").mkdir()
            (proc_a / "102" / "comm").write_text("digit\n", encoding="utf-8")
            # PID 103: comm="python3" with git-like args (must NOT match)
            (proc_a / "103").mkdir()
            (proc_a / "103" / "comm").write_text("python3\n", encoding="utf-8")
            (proc_a / "103" / "cmdline").write_bytes(b"python3\x00agy-matt\x00status\x00")
            # Non-numeric proc entry (ignored)
            (proc_a / "self").mkdir()
            (proc_a / "self" / "comm").write_text("git\n", encoding="utf-8")

            res_a = collect_git_lock_forensics(ws_main, now=now, proc_dir=proc_a)
            self.assertEqual(
                res_a,
                "lock_forensics(size=0B, age=30s, local_git_pids=2)",
            )
            self.assertNotIn("Advisory:", res_a)

            # (b) Git worktree .git file with gitdir: pointing to 128-byte index.lock and 0 git PIDs
            wt_gitdir = outer / "wt_gitdir"
            wt_gitdir.mkdir()
            wt_lock = wt_gitdir / "index.lock"
            wt_lock.write_bytes(b"x" * 128)
            os.utime(wt_lock, (now - 45.0, now - 45.0))

            wt_ws = outer / "worktree_ws"
            wt_ws.mkdir()
            (wt_ws / ".git").write_text(f"gitdir: {wt_gitdir}\n", encoding="utf-8")

            proc_empty = outer / "proc_empty"
            proc_empty.mkdir()

            res_b = collect_git_lock_forensics(wt_ws, now=now, proc_dir=proc_empty)
            self.assertEqual(
                res_b,
                "lock_forensics(size=128B, age=45s, local_git_pids=0)",
            )
            self.assertNotIn("Advisory:", res_b)

    def test_edge_lockfree_02_non_utf8_filename_and_composite_deleted_status_survive(
        self,
    ) -> None:
        """[EDGE-LOCKFREE-02] Non-UTF-8 raw filename bytes and RD/MD worktree-deleted statuses never crash git probing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            feat = _setup_feature_workspace(
                ws,
                "lockfree-nonutf8",
                [("01", "01-raw.md", "Raw", [], "src/raw.py#run", "in-progress")],
                with_git=True,
            )
            now = 1_750_000_000.0
            for old_f in (feat / "state.json", feat / "issues" / "01-raw.md"):
                os.utime(old_f, (now - 300.0, now - 300.0))

            raw_path = os.path.join(os.fsencode(ws), b"bad_\xff_file.py")
            with open(raw_path, "wb") as fh:
                fh.write(b"RAW = 1\n")
            os.utime(raw_path, (now - 4.0, now - 4.0))

            probe = probe_worker_activity(
                feat,
                "01",
                started_at=now - 200.0,
                now=now,
                workspace_root=ws,
                include_git=True,
            )
            self.assertEqual(probe.source, "git")
            self.assertAlmostEqual(probe.inactivity_seconds, 4.0, places=2)

            # RD (renamed in index, deleted in worktree) must discard orig_path and skip deleted dest
            orig_f = ws / "orig_fresh.py"
            orig_f.write_text("ORIG = 1\n", encoding="utf-8")
            os.utime(orig_f, (now - 1.0, now - 1.0))
            porcelain_z = "RD gone_dest.py\0orig_fresh.py\0MD also_gone.py\0"

            def _mock_git(
                cmd: list[str],
                *_args: object,
                **_kwargs: object,
            ) -> subprocess.CompletedProcess[str]:
                if "log" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, stdout=f"{int(now - 500)}\n", stderr="")
                return subprocess.CompletedProcess(cmd, 0, stdout=porcelain_z, stderr="")

            with mock.patch("scripts.agy_matt.spawner.subprocess.run", side_effect=_mock_git):
                probe_del = probe_worker_activity(
                    feat,
                    "01",
                    started_at=now - 200.0,
                    now=now,
                    workspace_root=ws,
                    include_git=True,
                )
            self.assertEqual(probe_del.source, "state.json")
            self.assertAlmostEqual(probe_del.inactivity_seconds, 300.0, places=2)

    def test_edge_forensics_02_unicode_pid_exclusion_unreadable_comm_fallback_and_lock_preserves_prior_throttle(
        self,
    ) -> None:
        """[EDGE-FORENSICS-02] Unicode-digit proc dirs ignored; unreadable/empty comm falls back to cmdline; lock-wait preserves pre-existing throttle timestamp."""
        with tempfile.TemporaryDirectory() as tmpdir:
            outer = Path(tmpdir)
            now = 1_750_000_000.0
            ws = outer / "repo"
            ws.mkdir()
            _init_git_repo(ws)
            lock_file = ws / ".git" / "index.lock"
            lock_file.write_bytes(b"")
            os.utime(lock_file, (now - 20.0, now - 20.0))

            proc = outer / "proc"
            proc.mkdir()
            # Unicode superscript digit "\u00b2" MUST NOT be treated as a Linux PID
            uni_dir = proc / "\u00b2"
            uni_dir.mkdir()
            (uni_dir / "comm").write_text("git\n", encoding="utf-8")
            # Unrelated executables containing "git" prefix/substring MUST NOT match
            for pid_str, comm_val in (("201", "gitk"), ("202", "gitea"), ("203", "my-git")):
                d = proc / pid_str
                d.mkdir()
                (d / "comm").write_text(comm_val + "\n", encoding="utf-8")
            # Empty comm -> falls back to cmdline (/usr/lib/git-core/git-upload-pack)
            empty_comm = proc / "204"
            empty_comm.mkdir()
            (empty_comm / "comm").write_text("   \n", encoding="utf-8")
            (empty_comm / "cmdline").write_bytes(b"/usr/lib/git-core/git-upload-pack\x00repo\x00")
            # Unreadable comm (chmod 000) -> falls back to cmdline (GIT uppercase)
            unreadable_comm = proc / "205"
            unreadable_comm.mkdir()
            comm_file = unreadable_comm / "comm"
            comm_file.write_text("ignored\n", encoding="utf-8")
            (unreadable_comm / "cmdline").write_bytes(b"/usr/bin/GIT\x00status\x00")
            os.chmod(comm_file, 0)
            try:
                res = collect_git_lock_forensics(ws, now=now, proc_dir=proc)
            finally:
                os.chmod(comm_file, stat.S_IRUSR | stat.S_IWUSR)
            self.assertEqual(res, "lock_forensics(size=0B, age=20s, local_git_pids=2)")
            self.assertNotIn("Advisory:", res)

            # Relative gitdir worktree pointer resolves lock accurately
            rel_wt_gd = outer / "rel_wt_gitdir"
            rel_wt_gd.mkdir()
            rel_lock = rel_wt_gd / "index.lock"
            rel_lock.write_bytes(b"")
            os.utime(rel_lock, (now - 10.0, now - 10.0))
            rel_wt = outer / "rel_worktree"
            rel_wt.mkdir()
            (rel_wt / ".git").write_text("gitdir: ../rel_wt_gitdir\n", encoding="utf-8")
            empty_proc = outer / "empty_proc"
            empty_proc.mkdir()
            res_rel = collect_git_lock_forensics(rel_wt, now=now, proc_dir=empty_proc)
            self.assertIn("lock_forensics(size=0B, age=10s, local_git_pids=0)", res_rel)
            self.assertIn("Advisory: 0-byte .git/index.lock with 0 local git PIDs", res_rel)

            # Pre-populated last_git_probe_at["01"] must NOT be overwritten during GitLockError ticks
            feat = _setup_feature_workspace(
                ws,
                "lock-preserve-throttle",
                [("01", "01-alpha.md", "Alpha", [], "src/alpha.py#run", "in-progress")],
                with_git=False,
            )
            t0 = 1_750_000_000.0
            for old_f in (feat / "state.json", feat / "issues" / "01-alpha.md"):
                os.utime(old_f, (t0, t0))
            clock = _FakeClock(t0)
            tick_offsets = [20.0, 40.0, 42.0, 44.0]
            tick_idx = 0
            git_probe_times: list[float] = []
            lock_tick_throttle_val: list[float | None] = []
            real_monitor = spawner_mod._monitor_active_tickets

            def _spy_mon(
                base_dir: Path,
                ws_root: Path,
                in_progress_tids: list[str],
                spawned_convs: dict[str, str],
                active_started_at: dict[str, float],
                last_heartbeat_at: dict[str, float],
                last_git_probe_at: dict[str, float],
                *,
                now_mon: float,
                stall_timeout: float,
                heartbeat_interval: float,
                app_data_dir: Path | str | None,
                out: TextIO,
                allow_git_probe: bool = True,
            ) -> str | None:
                res_m = real_monitor(
                    base_dir,
                    ws_root,
                    in_progress_tids,
                    spawned_convs,
                    active_started_at,
                    last_heartbeat_at,
                    last_git_probe_at,
                    now_mon=now_mon,
                    stall_timeout=stall_timeout,
                    heartbeat_interval=heartbeat_interval,
                    app_data_dir=app_data_dir,
                    out=out,
                    allow_git_probe=allow_git_probe,
                )
                if not allow_git_probe:
                    val = last_git_probe_at.get("01")
                    lock_tick_throttle_val.append(None if val is None else round(val - t0, 3))
                return res_m

            def _mock_git_run(
                cmd: list[str],
                *_args: object,
                **_kwargs: object,
            ) -> subprocess.CompletedProcess[str]:
                if "status" in cmd:
                    git_probe_times.append(round(clock.now - t0, 3))
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            def _fake_reconcile(fdir: Path) -> ReconciliationSummary:
                nonlocal tick_idx
                offset = tick_offsets[min(tick_idx, len(tick_offsets) - 1)]
                clock.now = t0 + offset
                idx = tick_idx
                tick_idx += 1
                if idx == 1:
                    raise GitLockError("Transient lock at t=40s")
                loaded = load_state(fdir)
                if idx >= 3:
                    loaded.tickets["01"].status = "resolved"
                    loaded.tickets["01"].commitSha = "e" * 40
                    save_state(fdir, loaded)
                resolved_list = ["01"] if idx >= 3 else []
                return ReconciliationSummary(
                    feature_dir=fdir,
                    state=loaded,
                    reconciled_tickets=resolved_list,
                    already_resolved=[],
                    resolved_ticket_ids=set(resolved_list),
                    unresolved_tickets=[] if idx >= 3 else ["01"],
                    verified_commits={"01": "e" * 40} if idx >= 3 else {},
                    unblocked_frontier=[],
                    task_graph_path=None,
                )

            out_buf = io.StringIO()
            with (
                mock.patch("scripts.agy_matt.spawner.subprocess.run", side_effect=_mock_git_run),
                mock.patch("scripts.agy_matt.spawner._monitor_active_tickets", side_effect=_spy_mon),
            ):
                outcome = run_multi_wave_loop(
                    feat,
                    reconcile_fn=_fake_reconcile,
                    clock_fn=clock,
                    sleep_fn=lambda _s: None,
                    stream=out_buf,
                    stall_timeout=600.0,
                    heartbeat_interval=120.0,
                    poll_interval=2.0,
                    git_lock_grace_seconds=60.0,
                    workspace_root=ws,
                )
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertEqual(lock_tick_throttle_val, [20.0])
            self.assertEqual(git_probe_times, [20.0, 42.0])


def _write_transcript_lines(
    app_data_dir: Path,
    conv_id: str,
    lines: list[str],
    *,
    mtime: float,
) -> Path:
    tpath = app_data_dir / "brain" / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
    tpath.parent.mkdir(parents=True, exist_ok=True)
    tpath.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    os.utime(tpath, (mtime, mtime))
    return tpath


def _generic_subagent_line(child_conv_id: str, *, extra: str = "") -> str:
    payload = json.dumps({"conversationId": child_conv_id})
    content = f"Created the following subagent:\n{payload}{extra}"
    return json.dumps({"type": "GENERIC", "content": content})


class TestSubagentAndSeamActivityProbing(unittest.TestCase):
    def test_subprobe_01_child_subagent_transcript_probing_prevents_false_stall(self) -> None:
        """[SUBPROBE-01] Level-1/Level-2 child transcript activity prevents false STALL_DETECTED while parent transcript is silent > 600s."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            app_data = root / "app_data"
            now = 1_760_000_000.0
            feat = _setup_feature_workspace(
                root / "repo",
                "subprobe-feat",
                [("02", "02-worker.md", "Worker", [], "src/worker.py#run", "in-progress")],
                with_git=False,
            )
            ws = root / "repo"
            for old_f in (feat / "state.json", feat / "issues" / "02-worker.md"):
                os.utime(old_f, (now - 700.0, now - 700.0))

            exec_state = feat / "execution-state.json"
            exec_state.write_text(
                json.dumps({"ticket": "02", "activeStage": "STAGE_2_BUILDER"}),
                encoding="utf-8",
            )
            os.utime(exec_state, (now - 700.0, now - 700.0))

            parent_cid = "parent-worker-uuid"
            lvl1_cid = "child-lvl1-uuid"
            lvl2_cid = "child-lvl2-uuid"

            _write_transcript_lines(
                app_data,
                parent_cid,
                [
                    json.dumps({"type": "USER", "content": "/implement .scratch/subprobe-feat/issues/02-worker.md"}),
                    _generic_subagent_line(lvl1_cid),
                ],
                mtime=now - 700.0,
            )
            _write_transcript_lines(
                app_data,
                lvl1_cid,
                [_generic_subagent_line(lvl2_cid)],
                mtime=now - 500.0,
            )
            _write_transcript_lines(
                app_data,
                lvl2_cid,
                [json.dumps({"type": "GENERIC", "content": "working on tests"})],
                mtime=now - 15.0,
            )

            probe = probe_worker_activity(
                feat,
                "02",
                parent_cid,
                started_at=now - 750.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=ws,
                include_git=False,
            )
            self.assertEqual(probe.source, "subagent_transcript")
            self.assertAlmostEqual(probe.inactivity_seconds, 15.0, places=3)

            # Verify Level-1 fresher activity is also picked up directly
            os.utime(
                app_data / "brain" / lvl1_cid / ".system_generated" / "logs" / "transcript.jsonl",
                (now - 5.0, now - 5.0),
            )
            probe_l1 = probe_worker_activity(
                feat,
                "02",
                parent_cid,
                started_at=now - 750.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=ws,
                include_git=False,
            )
            self.assertEqual(probe_l1.source, "subagent_transcript")
            self.assertAlmostEqual(probe_l1.inactivity_seconds, 5.0, places=3)

            # Reset L1 to older so L2 (15s ago) drives run_multi_wave_loop()
            os.utime(
                app_data / "brain" / lvl1_cid / ".system_generated" / "logs" / "transcript.jsonl",
                (now - 500.0, now - 500.0),
            )

            clock = _FakeClock(now - 120.0)
            tick = 0

            def _fake_reconcile(fdir: Path) -> ReconciliationSummary:
                nonlocal tick
                loaded = load_state(fdir)
                if tick == 0:
                    clock.now = now
                else:
                    clock.now = now + 2.0
                    loaded.tickets["02"].status = "resolved"
                    loaded.tickets["02"].commitSha = "a" * 40
                    save_state(fdir, loaded)
                    # Mark parent transcript quiescent so pending_quiescence clears cleanly
                    _write_transcript_lines(
                        app_data,
                        parent_cid,
                        [
                            json.dumps(
                                {
                                    "source": "MODEL",
                                    "type": "PLANNER_RESPONSE",
                                    "status": "DONE",
                                    "tool_calls": [],
                                }
                            )
                        ],
                        mtime=now - 700.0,
                    )
                tick += 1
                resolved_list = ["02"] if tick > 1 else []
                return ReconciliationSummary(
                    feature_dir=fdir,
                    state=loaded,
                    reconciled_tickets=resolved_list,
                    already_resolved=[],
                    resolved_ticket_ids=set(resolved_list),
                    unresolved_tickets=[] if resolved_list else ["02"],
                    verified_commits={"02": "a" * 40} if resolved_list else {},
                    unblocked_frontier=[],
                    task_graph_path=None,
                )

            out_buf = io.StringIO()
            outcome = run_multi_wave_loop(
                feat,
                reconcile_fn=_fake_reconcile,
                clock_fn=clock,
                sleep_fn=lambda _s: None,
                stream=out_buf,
                app_data_dir=app_data,
                stall_timeout=float(DEFAULT_STALL_TIMEOUT_SECONDS),
                heartbeat_interval=60.0,
                poll_interval=2.0,
                initial_spawned_conversations={"02": parent_cid},
                workspace_root=ws,
            )
            output = out_buf.getvalue()
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertNotIn("[STALL_DETECTED]", output)
            self.assertIn("[PROGRESS] Ticket 02 | stage=STAGE_2_BUILDER | last_tool=15s ago | elapsed=2m", output)
            self.assertNotIn("src=", output)

    def test_seamprobe_01_direct_seam_and_gitignored_sibling_probing_bypasses_git(self) -> None:
        """[SEAMPROBE-01] Direct O(1) seam & gitignored sibling probing returns source='seam' without invoking git."""
        with tempfile.TemporaryDirectory() as tmpdir:
            outer = Path(tmpdir)
            ws = outer / "repo"
            app_data = outer / "app_data"
            now = 1_760_000_000.0
            feat = _setup_feature_workspace(
                ws,
                "seamprobe-feat",
                [
                    (
                        "02",
                        "02-fibo.md",
                        "Fibo Indicator",
                        [],
                        "src/indicators/ind_fibo.mq4#OnCalculate",
                        "in-progress",
                    )
                ],
                with_git=True,
            )
            (ws / ".gitignore").write_text("*.ex4\n", encoding="utf-8")
            _git(ws, "add", ".gitignore")
            _git(ws, "commit", "-m", "chore: ignore ex4 binaries")

            ind_dir = ws / "src" / "indicators"
            ind_dir.mkdir(parents=True, exist_ok=True)
            seam_file = ind_dir / "ind_fibo.mq4"
            seam_file.write_text("// mq4 source\n", encoding="utf-8")
            sibling_ex4 = ind_dir / "ind_fibo.ex4"
            sibling_ex4.write_bytes(b"EX4BIN")

            parent_cid = "seam-parent-uuid"
            _write_transcript_lines(
                app_data,
                parent_cid,
                [json.dumps({"type": "USER", "content": "compile"})],
                mtime=now - 650.0,
            )
            for old_f in (feat / "state.json", feat / "issues" / "02-fibo.md", seam_file):
                os.utime(old_f, (now - 650.0, now - 650.0))
            os.utime(sibling_ex4, (now - 8.0, now - 8.0))

            git_calls: list[list[str]] = []

            def _spy_subprocess(
                cmd: list[str],
                *_args: object,
                **_kwargs: object,
            ) -> subprocess.CompletedProcess[str]:
                git_calls.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with mock.patch("scripts.agy_matt.spawner.subprocess.run", side_effect=_spy_subprocess):
                probe = probe_worker_activity(
                    feat,
                    "02",
                    parent_cid,
                    started_at=now - 700.0,
                    now=now,
                    app_data_dir=app_data,
                    workspace_root=ws,
                    include_git=False,
                )
            self.assertEqual(probe.source, "seam")
            self.assertAlmostEqual(probe.inactivity_seconds, 8.0, places=3)
            self.assertEqual(git_calls, [])

            # Also verify in-place edit on the seam file itself
            os.utime(sibling_ex4, (now - 650.0, now - 650.0))
            os.utime(seam_file, (now - 5.0, now - 5.0))
            with mock.patch("scripts.agy_matt.spawner.subprocess.run", side_effect=_spy_subprocess):
                probe_target = probe_worker_activity(
                    feat,
                    "02",
                    parent_cid,
                    started_at=now - 700.0,
                    now=now,
                    app_data_dir=app_data,
                    workspace_root=ws,
                    include_git=False,
                )
            self.assertEqual(probe_target.source, "seam")
            self.assertAlmostEqual(probe_target.inactivity_seconds, 5.0, places=3)
            self.assertEqual(git_calls, [])

            # Inside run_multi_wave_loop(), fresh < 15s seam signal bypasses redundant git status
            os.utime(seam_file, (now - 650.0, now - 650.0))
            os.utime(sibling_ex4, (now - 8.0, now - 8.0))

            clock = _FakeClock(now - 120.0)
            tick = 0

            def _fake_reconcile(fdir: Path) -> ReconciliationSummary:
                nonlocal tick
                loaded = load_state(fdir)
                if tick == 0:
                    clock.now = now
                else:
                    clock.now = now + 2.0
                    loaded.tickets["02"].status = "resolved"
                    loaded.tickets["02"].commitSha = "b" * 40
                    save_state(fdir, loaded)
                    _write_transcript_lines(
                        app_data,
                        parent_cid,
                        [
                            json.dumps(
                                {
                                    "source": "MODEL",
                                    "type": "PLANNER_RESPONSE",
                                    "status": "DONE",
                                    "tool_calls": [],
                                }
                            )
                        ],
                        mtime=now - 650.0,
                    )
                tick += 1
                resolved_list = ["02"] if tick > 1 else []
                return ReconciliationSummary(
                    feature_dir=fdir,
                    state=loaded,
                    reconciled_tickets=resolved_list,
                    already_resolved=[],
                    resolved_ticket_ids=set(resolved_list),
                    unresolved_tickets=[] if resolved_list else ["02"],
                    verified_commits={"02": "b" * 40} if resolved_list else {},
                    unblocked_frontier=[],
                    task_graph_path=None,
                )

            out_buf = io.StringIO()
            with mock.patch("scripts.agy_matt.spawner.subprocess.run", side_effect=_spy_subprocess):
                outcome = run_multi_wave_loop(
                    feat,
                    reconcile_fn=_fake_reconcile,
                    clock_fn=clock,
                    sleep_fn=lambda _s: None,
                    stream=out_buf,
                    app_data_dir=app_data,
                    stall_timeout=float(DEFAULT_STALL_TIMEOUT_SECONDS),
                    heartbeat_interval=60.0,
                    poll_interval=2.0,
                    initial_spawned_conversations={"02": parent_cid},
                    workspace_root=ws,
                )
            self.assertEqual(outcome.status, "DAG_COMPLETE")
            self.assertEqual(git_calls, [])
            self.assertIn("last_tool=8s ago", out_buf.getvalue())
            self.assertNotIn("[STALL_DETECTED]", out_buf.getvalue())

    def test_subprobe_02_source_priority_tie_breaking_cli_wiring_and_verbatim_heartbeat(self) -> None:
        """[SUBPROBE-02] Strict _SOURCE_PRIORITY tie ladder, cli.py DEFAULT_STALL_TIMEOUT_SECONDS wiring, exported constants, and verbatim heartbeat."""
        # 1. Verify exported constants in both spawner.py and scripts/agy_matt/__init__.py
        expected_constants: dict[str, int] = {
            "DEFAULT_STALL_TIMEOUT_SECONDS": 600,
            "DEFAULT_SUBAGENT_MAX_DEPTH": 2,
            "DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES": 10 * 1024 * 1024,
            "DEFAULT_SEAM_SIBLING_SCAN_LIMIT": 200,
        }
        for const_name, expected_val in expected_constants.items():
            self.assertIn(const_name, spawner_mod.__all__)
            self.assertIn(const_name, agy_matt_pkg.__all__)
            self.assertEqual(getattr(spawner_mod, const_name, None), expected_val)
            self.assertEqual(getattr(agy_matt_pkg, const_name, None), expected_val)

        # 2. Verify cli.py#build_parser() and build_spawn_parser() share DEFAULT_STALL_TIMEOUT_SECONDS
        cli_parser = cli_build_parser()
        cli_args = cli_parser.parse_args(["spawn", "01"])
        self.assertEqual(cli_args.stall_timeout, DEFAULT_STALL_TIMEOUT_SECONDS)
        self.assertEqual(cli_args.stall_timeout, 600)
        spawn_args = build_spawn_parser().parse_args(["01"])
        self.assertEqual(spawn_args.stall_timeout, DEFAULT_STALL_TIMEOUT_SECONDS)

        # 3. Verify format_progress_heartbeat() stays verbatim without appending src=
        for src in ("subagent_transcript", "seam"):
            hb = format_progress_heartbeat(
                ActivityProbeResult(
                    ticket_id="02",
                    stage="STAGE_2_BUILDER",
                    last_activity_ts=1000.0,
                    inactivity_seconds=12.0,
                    elapsed_seconds=180.0,
                    source=src,
                    transcript_path=None,
                )
            )
            self.assertEqual(
                hb,
                "[PROGRESS] Ticket 02 | stage=STAGE_2_BUILDER | last_tool=12s ago | elapsed=3m",
            )
            self.assertNotIn("src=", hb)

        # 4. Pairwise equal-mtime tie breaking down the full priority ladder
        with tempfile.TemporaryDirectory() as tmpdir:
            outer = Path(tmpdir)
            ws = outer / "repo"
            app_data = outer / "app_data"
            tie_ts = 1_760_000_000.0
            now = tie_ts + 20.0
            old_ts = tie_ts - 500.0

            feat = _setup_feature_workspace(
                ws,
                "tie-feat",
                [("02", "02-tie.md", "Tie Test", [], "src/tie.py#run", "in-progress")],
                with_git=True,
            )
            seam_file = ws / "src" / "tie.py"
            seam_file.parent.mkdir(parents=True, exist_ok=True)
            seam_file.write_text("TIE = 1\n", encoding="utf-8")

            exec_state = feat / "execution-state.json"
            exec_state.write_text(
                json.dumps({"ticket": "02", "activeStage": "STAGE_2_BUILDER"}),
                encoding="utf-8",
            )
            stage1_file = feat / "stage1-02.md"
            stage1_file.write_text("# Stage 1\n", encoding="utf-8")
            ticket_file = feat / "issues" / "02-tie.md"
            state_file = feat / "state.json"

            parent_cid = "tie-parent-uuid"
            child_cid = "tie-child-uuid"
            parent_t = _write_transcript_lines(
                app_data,
                parent_cid,
                [_generic_subagent_line(child_cid)],
                mtime=tie_ts,
            )
            child_t = _write_transcript_lines(
                app_data,
                child_cid,
                [json.dumps({"type": "GENERIC", "content": "child"})],
                mtime=tie_ts,
            )

            all_files = (parent_t, child_t, exec_state, state_file, stage1_file, ticket_file, seam_file)
            for f in all_files:
                os.utime(f, (tie_ts, tie_ts))

            def _mock_git_at(git_ts: float) -> Callable[..., subprocess.CompletedProcess[str]]:
                def _runner(
                    cmd: list[str],
                    *_args: object,
                    **_kwargs: object,
                ) -> subprocess.CompletedProcess[str]:
                    if "log" in cmd:
                        return subprocess.CompletedProcess(cmd, 0, stdout=f"{int(git_ts)}\n", stderr="")
                    return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

                return _runner

            ladder: list[tuple[str, Path | None]] = [
                ("transcript.jsonl", parent_t),
                ("subagent_transcript", child_t),
                ("execution-state.json", exec_state),
                ("state.json", state_file),
                ("stage1", stage1_file),
                ("ticket", ticket_file),
                ("seam", seam_file),
                ("git", None),
            ]
            with mock.patch("scripts.agy_matt.spawner.subprocess.run", side_effect=_mock_git_at(tie_ts)):
                for expected_source, file_to_age in ladder:
                    probe = probe_worker_activity(
                        feat,
                        "02",
                        parent_cid,
                        started_at=tie_ts,
                        now=now,
                        app_data_dir=app_data,
                        workspace_root=ws,
                        include_git=True,
                    )
                    self.assertEqual(probe.source, expected_source)
                    self.assertAlmostEqual(probe.inactivity_seconds, 20.0, places=3)
                    if file_to_age is not None:
                        os.utime(file_to_age, (old_ts, old_ts))

            # Finally, when no source exists at all, started_at wins (priority 0)
            empty_feat = outer / "empty_feat"
            empty_feat.mkdir()
            probe_started = probe_worker_activity(
                empty_feat,
                "99",
                None,
                started_at=tie_ts,
                now=now,
                app_data_dir=app_data,
                workspace_root=outer / "empty_ws",
                include_git=False,
            )
            self.assertEqual(probe_started.source, "started_at")
            self.assertAlmostEqual(probe_started.inactivity_seconds, 20.0, places=3)

    def test_err_subprobe_01_traversal_symlinks_decoys_corrupt_cycles_oversized_and_corrupt_state(self) -> None:
        """[ERR-SUBPROBE-01] Traversal, escaping symlinks, non-GENERIC decoys, corrupt JSONL/UTF-8, PermissionError, cycles, >10MiB cap, and corrupt state.json all degrade safely."""
        with tempfile.TemporaryDirectory() as tmpdir:
            outer = Path(tmpdir)
            ws = outer / "repo"
            app_data = outer / "app_data"
            now = 1_760_000_000.0

            feat = _setup_feature_workspace(
                ws,
                "err-subprobe-feat",
                [("02", "02-err.md", "Err Test", [], "src/err.py#run", "in-progress")],
                with_git=False,
            )
            for old_f in (feat / "state.json", feat / "issues" / "02-err.md"):
                os.utime(old_f, (now - 500.0, now - 500.0))

            # Escaping symlink inside brain/ pointing outside brain/
            outside_dir = outer / "outside_brain"
            outside_log = outside_dir / ".system_generated" / "logs" / "transcript.jsonl"
            outside_log.parent.mkdir(parents=True, exist_ok=True)
            outside_log.write_text('{"type": "GENERIC", "content": "outside"}\n', encoding="utf-8")
            os.utime(outside_log, (now - 1.0, now - 1.0))

            brain_dir = app_data / "brain"
            brain_dir.mkdir(parents=True, exist_ok=True)
            (brain_dir / "escaped-symlink-uuid").symlink_to(outside_dir)

            # Decoy child transcript (referenced only in PLANNER_RESPONSE prose)
            _write_transcript_lines(
                app_data,
                "decoy-uuid",
                [json.dumps({"type": "GENERIC", "content": "decoy"})],
                mtime=now - 2.0,
            )

            # Unreadable child transcript (chmod 000 on its logs dir so both stat & open fail cleanly)
            unreadable_cid = "unreadable-child-uuid"
            unreadable_t = _write_transcript_lines(
                app_data,
                unreadable_cid,
                [_generic_subagent_line("after-unreadable-uuid")],
                mtime=now - 3.0,
            )
            _write_transcript_lines(
                app_data,
                "after-unreadable-uuid",
                [json.dumps({"type": "GENERIC", "content": "unreachable"})],
                mtime=now - 1.0,
            )

            # Cyclic child pair: parent -> cycle-a -> parent & cycle-a -> cycle-a
            parent_cid = "err-parent-uuid"
            cycle_a_cid = "cycle-a-uuid"
            _write_transcript_lines(
                app_data,
                cycle_a_cid,
                [
                    _generic_subagent_line(parent_cid),
                    _generic_subagent_line(cycle_a_cid),
                ],
                mtime=now - 40.0,
            )

            # Parent transcript mixing traversal, escaping symlink, PLANNER_RESPONSE decoy,
            # corrupt JSONL, bad UTF-8 bytes, unreadable child, and cyclic child
            parent_t = app_data / "brain" / parent_cid / ".system_generated" / "logs" / "transcript.jsonl"
            parent_t.parent.mkdir(parents=True, exist_ok=True)
            raw_parent = (
                _generic_subagent_line("../../etc/passwd").encode("utf-8")
                + b"\n"
                + _generic_subagent_line("escaped-symlink-uuid").encode("utf-8")
                + b"\n"
                + json.dumps(
                    {
                        "type": "PLANNER_RESPONSE",
                        "content": 'Created the following subagent:\n{"conversationId": "decoy-uuid"}',
                    }
                ).encode("utf-8")
                + b"\n"
                + b"{truncated-corrupt-json-line\n"
                + b"\xff\xfe\xfd invalid utf-8 bytes\n"
                + _generic_subagent_line(unreadable_cid).encode("utf-8")
                + b"\n"
                + _generic_subagent_line(cycle_a_cid).encode("utf-8")
                + b"\n"
            )
            parent_t.write_bytes(raw_parent)
            os.utime(parent_t, (now - 500.0, now - 500.0))

            # Make unreadable_t unreadable (chmod 000 on file and parent logs dir if non-root)
            unreadable_logs_dir = unreadable_t.parent
            os.chmod(unreadable_t, 0)
            os.chmod(unreadable_logs_dir, 0)
            try:
                probe = probe_worker_activity(
                    feat,
                    "02",
                    parent_cid,
                    started_at=now - 600.0,
                    now=now,
                    app_data_dir=app_data,
                    workspace_root=ws,
                    include_git=False,
                )
            finally:
                os.chmod(unreadable_logs_dir, stat.S_IRWXU)
                os.chmod(unreadable_t, stat.S_IRUSR | stat.S_IWUSR)

            # If running as root, chmod 000 doesn't block stat/open; otherwise cycle-a (40s) wins
            if os.geteuid() != 0:
                self.assertEqual(probe.source, "subagent_transcript")
                self.assertAlmostEqual(probe.inactivity_seconds, 40.0, places=3)
            else:
                self.assertEqual(probe.source, "subagent_transcript")

            # Also verify explicit PermissionError on child transcript open degrades cleanly
            os.utime(unreadable_t, (now - 500.0, now - 500.0))
            real_open = Path.open

            def _deny_child_open(
                self_path: Path,
                mode: str = "r",
                buffering: int = -1,
                encoding: str | None = None,
                errors: str | None = None,
                newline: str | None = None,
            ) -> object:
                if self_path == unreadable_t:
                    raise PermissionError("simulated EACCES")
                if "b" in mode:
                    return real_open(self_path, "rb", buffering=buffering)
                return real_open(
                    self_path,
                    "r",
                    buffering=buffering,
                    encoding=encoding,
                    errors=errors,
                    newline=newline,
                )

            with mock.patch.object(Path, "open", _deny_child_open):
                probe_perm = probe_worker_activity(
                    feat,
                    "02",
                    parent_cid,
                    started_at=now - 600.0,
                    now=now,
                    app_data_dir=app_data,
                    workspace_root=ws,
                    include_git=False,
                )
            self.assertEqual(probe_perm.source, "subagent_transcript")
            self.assertAlmostEqual(probe_perm.inactivity_seconds, 40.0, places=3)

            # Oversized (> 10 MiB) transcript: child before cap is found; mid-line straddling 10 MiB
            # and child past 10 MiB cap are ignored
            big_parent_cid = "oversized-parent-uuid"
            before_cap_cid = "before-cap-child-uuid"
            straddle_cid = "straddle-cap-child-uuid"
            past_cap_cid = "past-cap-child-uuid"

            _write_transcript_lines(
                app_data,
                before_cap_cid,
                [json.dumps({"type": "GENERIC", "content": "before"})],
                mtime=now - 55.0,
            )
            _write_transcript_lines(
                app_data,
                straddle_cid,
                [json.dumps({"type": "GENERIC", "content": "straddle"})],
                mtime=now - 3.0,
            )
            _write_transcript_lines(
                app_data,
                past_cap_cid,
                [json.dumps({"type": "GENERIC", "content": "past"})],
                mtime=now - 1.0,
            )

            cap_bytes = 10 * 1024 * 1024
            before_line = (_generic_subagent_line(before_cap_cid) + "\n").encode("utf-8")
            straddle_line = (_generic_subagent_line(straddle_cid) + "\n").encode("utf-8")
            past_line = (_generic_subagent_line(past_cap_cid) + "\n").encode("utf-8")
            # Place straddle_line so it starts before 10 MiB and ends AFTER 10 MiB (mid-line truncation)
            pad_len = cap_bytes - len(before_line) - (len(straddle_line) // 2) - 1
            filler = (b'{"type":"LOG","content":"' + b"x" * (pad_len - 27) + b'"}\n')
            # Adjust filler length to position straddle_line exactly across cap_bytes
            delta = (cap_bytes - (len(straddle_line) // 2)) - (len(before_line) + len(filler))
            if delta > 0:
                filler = b'{"type":"LOG","content":"' + b"x" * (pad_len - 27 + delta) + b'"}\n'

            big_t = app_data / "brain" / big_parent_cid / ".system_generated" / "logs" / "transcript.jsonl"
            big_t.parent.mkdir(parents=True, exist_ok=True)
            big_t.write_bytes(before_line + filler + straddle_line + past_line)
            os.utime(big_t, (now - 500.0, now - 500.0))
            self.assertGreater(big_t.stat().st_size, cap_bytes)

            probe_big = probe_worker_activity(
                feat,
                "02",
                big_parent_cid,
                started_at=now - 600.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=ws,
                include_git=False,
            )
            self.assertEqual(probe_big.source, "subagent_transcript")
            self.assertAlmostEqual(probe_big.inactivity_seconds, 55.0, places=3)

            # Corrupt state.json falls back cleanly to ticket markdown **Seam:**
            (feat / "state.json").write_text("{corrupt json!!!", encoding="utf-8")
            os.utime(feat / "state.json", (now - 500.0, now - 500.0))
            seam_f = ws / "src" / "err.py"
            seam_f.parent.mkdir(parents=True, exist_ok=True)
            seam_f.write_text("FIXED = True\n", encoding="utf-8")
            os.utime(seam_f, (now - 7.0, now - 7.0))

            probe_corrupt_state = probe_worker_activity(
                feat,
                "02",
                None,
                started_at=now - 600.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=ws,
                include_git=False,
            )
            self.assertEqual(probe_corrupt_state.source, "seam")
            self.assertAlmostEqual(probe_corrupt_state.inactivity_seconds, 7.0, places=3)

    def test_edge_subprobe_01_depth_cap_sibling_sort_cap_greenfield_repo_root_and_escaping_seam(self) -> None:
        """[EDGE-SUBPROBE-01] Depth > 2 ignored, sibling sort+200 cap + seam target always statted, greenfield/repo-root seams work, escaping seams rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            outer = Path(tmpdir)
            now = 1_760_000_000.0

            # (a) 3-hop chain: parent (0) -> L1 (1) -> L2 (2) -> L3 (3, updated 2s ago)
            ws_a = outer / "ws_a"
            app_a = outer / "app_a"
            feat_a = _setup_feature_workspace(
                ws_a,
                "depth-cap",
                [("01", "01-depth.md", "Depth", [], "src/missing.py#run", "in-progress")],
                with_git=False,
            )
            for old_f in (feat_a / "state.json", feat_a / "issues" / "01-depth.md"):
                os.utime(old_f, (now - 500.0, now - 500.0))

            _write_transcript_lines(app_a, "p0-uuid", [_generic_subagent_line("l1-uuid")], mtime=now - 500.0)
            _write_transcript_lines(app_a, "l1-uuid", [_generic_subagent_line("l2-uuid")], mtime=now - 400.0)
            _write_transcript_lines(app_a, "l2-uuid", [_generic_subagent_line("l3-uuid")], mtime=now - 300.0)
            _write_transcript_lines(
                app_a,
                "l3-uuid",
                [json.dumps({"type": "GENERIC", "content": "depth 3"})],
                mtime=now - 2.0,
            )

            resolved_ids: list[str | None] = []
            real_resolve = spawner_mod.resolve_transcript_path

            def _spy_resolve(
                conversation_id: str | None,
                app_data_dir: Path | str | None = None,
            ) -> Path | None:
                resolved_ids.append(conversation_id)
                return real_resolve(conversation_id, app_data_dir=app_data_dir)

            with mock.patch("scripts.agy_matt.spawner.resolve_transcript_path", side_effect=_spy_resolve):
                probe_a = probe_worker_activity(
                    feat_a,
                    "01",
                    "p0-uuid",
                    started_at=now - 600.0,
                    now=now,
                    app_data_dir=app_a,
                    workspace_root=ws_a,
                    include_git=False,
                )
            self.assertEqual(probe_a.source, "subagent_transcript")
            self.assertAlmostEqual(probe_a.inactivity_seconds, 300.0, places=3)
            self.assertNotIn("l3-uuid", resolved_ids)

            # (b) 250 siblings + .secret (1s ago) + seam target z_seam.py (4s ago, sorts after s249)
            ws_b = outer / "ws_b"
            feat_b = _setup_feature_workspace(
                ws_b,
                "sibling-cap",
                [("01", "01-cap.md", "Cap", [], "pkg/z_seam.py#run", "in-progress")],
                with_git=False,
            )
            for old_f in (feat_b / "state.json", feat_b / "issues" / "01-cap.md"):
                os.utime(old_f, (now - 500.0, now - 500.0))

            pkg_dir = ws_b / "pkg"
            pkg_dir.mkdir(parents=True, exist_ok=True)
            for idx in range(250):
                sib = pkg_dir / f"s{idx:03d}.txt"
                sib.write_text("sib\n", encoding="utf-8")
                os.utime(sib, (now - 400.0, now - 400.0))
            # s205.txt is past the 200-sibling lexicographical cap
            os.utime(pkg_dir / "s205.txt", (now - 3.0, now - 3.0))
            secret_file = pkg_dir / ".secret"
            secret_file.write_text("hidden\n", encoding="utf-8")
            os.utime(secret_file, (now - 1.0, now - 1.0))
            z_seam = pkg_dir / "z_seam.py"
            z_seam.write_text("SEAM = 1\n", encoding="utf-8")
            os.utime(z_seam, (now - 4.0, now - 4.0))

            probe_b1 = probe_worker_activity(
                feat_b,
                "01",
                None,
                started_at=now - 600.0,
                now=now,
                workspace_root=ws_b,
                include_git=False,
            )
            self.assertEqual(probe_b1.source, "seam")
            self.assertAlmostEqual(probe_b1.inactivity_seconds, 4.0, places=3)

            # Verify exact 200-entry boundary: s199 (10s) included, s200 (2s) excluded
            os.utime(z_seam, (now - 400.0, now - 400.0))
            os.utime(pkg_dir / "s199.txt", (now - 10.0, now - 10.0))
            os.utime(pkg_dir / "s200.txt", (now - 2.0, now - 2.0))
            probe_b2 = probe_worker_activity(
                feat_b,
                "01",
                None,
                started_at=now - 600.0,
                now=now,
                workspace_root=ws_b,
                include_git=False,
            )
            self.assertEqual(probe_b2.source, "seam")
            self.assertAlmostEqual(probe_b2.inactivity_seconds, 10.0, places=3)

            # (c1) Greenfield not-yet-created seam src/new_mod.py detects updated sibling src/helper.py (6s ago)
            ws_c = outer / "ws_c"
            feat_c = _setup_feature_workspace(
                ws_c,
                "greenfield-seam",
                [
                    ("01", "01-gf.md", "Greenfield", [], "src/new_mod.py#init", "in-progress"),
                    ("02", "02-root.md", "Root Seam", [], "app.py#main", "in-progress"),
                ],
                with_git=True,
            )
            for old_f in (
                feat_c / "state.json",
                feat_c / "issues" / "01-gf.md",
                feat_c / "issues" / "02-root.md",
                ws_c / "README.md",
            ):
                os.utime(old_f, (now - 500.0, now - 500.0))

            helper_file = ws_c / "src" / "helper.py"
            helper_file.parent.mkdir(parents=True, exist_ok=True)
            helper_file.write_text("HELP = 1\n", encoding="utf-8")
            os.utime(helper_file, (now - 6.0, now - 6.0))

            probe_gf = probe_worker_activity(
                feat_c,
                "01",
                None,
                started_at=now - 600.0,
                now=now,
                workspace_root=ws_c,
                include_git=False,
            )
            self.assertEqual(probe_gf.source, "seam")
            self.assertAlmostEqual(probe_gf.inactivity_seconds, 6.0, places=3)

            # (c2) Repo-root seam app.py works safely while skipping .git, .scratch, and dotfiles
            app_py = ws_c / "app.py"
            app_py.write_text("APP = 1\n", encoding="utf-8")
            os.utime(app_py, (now - 7.0, now - 7.0))
            dot_root = ws_c / ".env.local"
            dot_root.write_text("SECRET=1\n", encoding="utf-8")
            os.utime(dot_root, (now - 1.0, now - 1.0))
            scratch_fresh = feat_c / "scratch_note.md"
            scratch_fresh.write_text("note\n", encoding="utf-8")
            os.utime(scratch_fresh, (now - 1.0, now - 1.0))

            probe_root = probe_worker_activity(
                feat_c,
                "02",
                None,
                started_at=now - 600.0,
                now=now,
                workspace_root=ws_c,
                include_git=False,
            )
            self.assertEqual(probe_root.source, "seam")
            self.assertAlmostEqual(probe_root.inactivity_seconds, 7.0, places=3)

            # (d) Escaping ../../outside.py, escaping symlinked seam, and missing parent dir
            outside_file = outer / "outside.py"
            outside_file.write_text("OUTSIDE = 1\n", encoding="utf-8")
            os.utime(outside_file, (now - 1.0, now - 1.0))

            ws_d = outer / "ws_d"
            feat_d = _setup_feature_workspace(
                ws_d,
                "escape-seam",
                [
                    ("01", "01-trav.md", "Traversal", [], "../../outside.py#run", "in-progress"),
                    ("02", "02-sym.md", "Symlink", [], "src/link_out.py#run", "in-progress"),
                    ("03", "03-miss.md", "Missing Parent", [], "no_such_dir/mod.py#run", "in-progress"),
                ],
                with_git=False,
            )
            (ws_d / "src").mkdir(parents=True, exist_ok=True)
            (ws_d / "src" / "link_out.py").symlink_to(outside_file)
            for old_f in (
                feat_d / "state.json",
                feat_d / "issues" / "01-trav.md",
                feat_d / "issues" / "02-sym.md",
                feat_d / "issues" / "03-miss.md",
            ):
                os.utime(old_f, (now - 500.0, now - 500.0))

            # Also verify an escaping sibling symlink inside a valid seam's parent dir is ignored
            (ws_c / "src" / "escape_sib.py").symlink_to(outside_file)
            probe_gf_sym = probe_worker_activity(
                feat_c,
                "01",
                None,
                started_at=now - 600.0,
                now=now,
                workspace_root=ws_c,
                include_git=False,
            )
            self.assertEqual(probe_gf_sym.source, "seam")
            self.assertAlmostEqual(probe_gf_sym.inactivity_seconds, 6.0, places=3)

            for tid in ("01", "02", "03"):
                probe_d = probe_worker_activity(
                    feat_d,
                    tid,
                    None,
                    started_at=now - 600.0,
                    now=now,
                    workspace_root=ws_d,
                    include_git=False,
                )
                self.assertEqual(probe_d.source, "state.json")
                self.assertAlmostEqual(probe_d.inactivity_seconds, 500.0, places=3)

    def test_subprobe_adversarial_u2028_exact_cap_utf8_split_and_fifo(self) -> None:
        """Adversarial regression: U+2028/U+2029 in GENERIC JSONL, exact 10 MiB boundary, split UTF-8 at 10 MiB, malformed brace recovery, and non-blocking FIFO child."""
        with tempfile.TemporaryDirectory() as tmpdir:
            outer = Path(tmpdir)
            ws = outer / "repo"
            app_data = outer / "app_data"
            now = 1_760_000_000.0
            feat = _setup_feature_workspace(
                ws,
                "adv-subprobe",
                [("01", "01-adv.md", "Adv", [], "src/none.py#run", "in-progress")],
                with_git=False,
            )
            for old_f in (feat / "state.json", feat / "issues" / "01-adv.md"):
                os.utime(old_f, (now - 500.0, now - 500.0))

            # 1. Unescaped U+2028/U+2029 inside GENERIC JSONL + non-dict JSON lines + malformed brace before valid marker + FIFO child
            u2028_child = "u2028-child-uuid"
            after_malformed_child = "after-malformed-uuid"
            fifo_child = "fifo-child-uuid"
            _write_transcript_lines(
                app_data,
                u2028_child,
                [json.dumps({"type": "GENERIC", "content": "ok"})],
                mtime=now - 18.0,
            )
            _write_transcript_lines(
                app_data,
                after_malformed_child,
                [json.dumps({"type": "GENERIC", "content": "ok2"})],
                mtime=now - 12.0,
            )
            fifo_path = app_data / "brain" / fifo_child / ".system_generated" / "logs" / "transcript.jsonl"
            fifo_path.parent.mkdir(parents=True, exist_ok=True)
            os.mkfifo(fifo_path)

            parent_cid = "adv-parent-uuid"
            u2028_record = (
                '{"type":"GENERIC","content":"prefix\u2028mid\u2029Created the following subagent:\\n'
                '{\\"conversationId\\": \\"' + u2028_child + '\\"}"}'
            )
            malformed_then_valid = json.dumps(
                {
                    "type": "GENERIC",
                    "content": (
                        "Created the following subagent: {not-valid-json "
                        'Created the following subagent:\n{"conversationId": "   "} '
                        'Created the following subagent:\n{"conversationId": 123} '
                        'Created the following subagent:\n{"conversationId": "'
                        + after_malformed_child
                        + '"}'
                    ),
                }
            )
            _write_transcript_lines(
                app_data,
                parent_cid,
                [
                    "[1, 2, 3]",
                    "null",
                    "42",
                    u2028_record,
                    _generic_subagent_line(fifo_child),
                    malformed_then_valid,
                ],
                mtime=now - 500.0,
            )

            probe_u = probe_worker_activity(
                feat,
                "01",
                parent_cid,
                started_at=now - 600.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=ws,
                include_git=False,
            )
            self.assertEqual(probe_u.source, "subagent_transcript")
            self.assertAlmostEqual(probe_u.inactivity_seconds, 12.0, places=3)

            # Age after_malformed_child so u2028_child must specifically win
            os.utime(
                app_data / "brain" / after_malformed_child / ".system_generated" / "logs" / "transcript.jsonl",
                (now - 500.0, now - 500.0),
            )
            probe_u2 = probe_worker_activity(
                feat,
                "01",
                parent_cid,
                started_at=now - 600.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=ws,
                include_git=False,
            )
            self.assertEqual(probe_u2.source, "subagent_transcript")
            self.assertAlmostEqual(probe_u2.inactivity_seconds, 18.0, places=3)

            # 2. Exact 10 MiB file without trailing newline preserves the final line
            cap_bytes = 10 * 1024 * 1024
            exact_cid = "exact-10mib-parent"
            exact_child = "exact-10mib-child"
            _write_transcript_lines(
                app_data,
                exact_child,
                [json.dumps({"type": "GENERIC", "content": "exact"})],
                mtime=now - 9.0,
            )
            final_line = _generic_subagent_line(exact_child).encode("utf-8")
            prefix_template = b'{"type":"LOG","content":"'
            suffix_template = b'"}\n'
            pad_size = cap_bytes - len(final_line) - len(prefix_template) - len(suffix_template)
            exact_bytes = prefix_template + (b"a" * pad_size) + suffix_template + final_line
            self.assertEqual(len(exact_bytes), cap_bytes)

            exact_t = app_data / "brain" / exact_cid / ".system_generated" / "logs" / "transcript.jsonl"
            exact_t.parent.mkdir(parents=True, exist_ok=True)
            exact_t.write_bytes(exact_bytes)
            os.utime(exact_t, (now - 500.0, now - 500.0))

            probe_exact = probe_worker_activity(
                feat,
                "01",
                exact_cid,
                started_at=now - 600.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=ws,
                include_git=False,
            )
            self.assertEqual(probe_exact.source, "subagent_transcript")
            self.assertAlmostEqual(probe_exact.inactivity_seconds, 9.0, places=3)

            # 3. >10 MiB file splitting a multi-byte UTF-8 char right across the 10 MiB byte boundary
            utf8_parent = "utf8-split-parent"
            utf8_before_child = "utf8-before-child"
            _write_transcript_lines(
                app_data,
                utf8_before_child,
                [json.dumps({"type": "GENERIC", "content": "before"})],
                mtime=now - 22.0,
            )
            first_rec = (_generic_subagent_line(utf8_before_child) + "\n").encode("utf-8")
            # Place 'é' (2 bytes: \xc3\xa9) so byte 10MiB-1 is \xc3 and byte 10MiB is \xa9
            lead_prefix = b'{"type":"LOG","content":"'
            fill_len = cap_bytes - len(first_rec) - len(lead_prefix) - 1
            split_bytes = first_rec + lead_prefix + (b"z" * fill_len) + "é".encode("utf-8") + b'"}\n'
            self.assertEqual(split_bytes[cap_bytes - 1 : cap_bytes + 1], b"\xc3\xa9")

            split_t = app_data / "brain" / utf8_parent / ".system_generated" / "logs" / "transcript.jsonl"
            split_t.parent.mkdir(parents=True, exist_ok=True)
            split_t.write_bytes(split_bytes)
            os.utime(split_t, (now - 500.0, now - 500.0))

            probe_split = probe_worker_activity(
                feat,
                "01",
                utf8_parent,
                started_at=now - 600.0,
                now=now,
                app_data_dir=app_data,
                workspace_root=ws,
                include_git=False,
            )
            self.assertEqual(probe_split.source, "subagent_transcript")
            self.assertAlmostEqual(probe_split.inactivity_seconds, 22.0, places=3)

    def test_seamprobe_adversarial_git_scratch_targets_and_corrupt_utf8_ticket(self) -> None:
        """Adversarial regression: .git/.scratch seams (direct, dir, or symlinked) are excluded and corrupt UTF-8 ticket markdown degrades cleanly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            outer = Path(tmpdir)
            ws = outer / "repo"
            now = 1_760_000_000.0
            feat = _setup_feature_workspace(
                ws,
                "adv-seam",
                [
                    ("01", "01-git-file.md", "Git File", [], ".git/HEAD", "in-progress"),
                    ("02", "02-scratch-file.md", "Scratch File", [], ".scratch/adv-seam/spec.md", "in-progress"),
                    ("03", "03-scratch-dir.md", "Scratch Dir", [], ".scratch", "in-progress"),
                    ("04", "04-link-git.md", "Link Git", [], "src/link_git.py", "in-progress"),
                    ("05", "05-corrupt-utf8.md", "Corrupt UTF8", [], "", "in-progress"),
                ],
                with_git=True,
            )
            spec_file = feat / "spec.md"
            spec_file.write_text("# Spec\n", encoding="utf-8")
            root_fresh = ws / "fresh_root.py"
            root_fresh.write_text("ROOT = 1\n", encoding="utf-8")
            (ws / "src").mkdir(parents=True, exist_ok=True)
            (ws / "src" / "link_git.py").symlink_to(ws / ".git" / "HEAD")
            # Write corrupt non-UTF-8 bytes into ticket 05 while state.json seam is ""
            (feat / "issues" / "05-corrupt-utf8.md").write_bytes(b"\xff\xfe\xfd invalid utf8\n")

            for old_f in (
                feat / "state.json",
                feat / "issues" / "01-git-file.md",
                feat / "issues" / "02-scratch-file.md",
                feat / "issues" / "03-scratch-dir.md",
                feat / "issues" / "04-link-git.md",
                feat / "issues" / "05-corrupt-utf8.md",
            ):
                os.utime(old_f, (now - 500.0, now - 500.0))

            # Make .git/HEAD, .scratch/adv-seam/spec.md, and repo-root fresh_root.py very recent
            os.utime(ws / ".git" / "HEAD", (now - 2.0, now - 2.0))
            os.utime(spec_file, (now - 2.0, now - 2.0))
            os.utime(root_fresh, (now - 2.0, now - 2.0))

            for tid in ("01", "02", "03", "04", "05"):
                probe = probe_worker_activity(
                    feat,
                    tid,
                    None,
                    started_at=now - 600.0,
                    now=now,
                    workspace_root=ws,
                    include_git=False,
                )
                self.assertEqual(probe.source, "state.json", f"Ticket {tid} leaked source={probe.source}")
                self.assertAlmostEqual(probe.inactivity_seconds, 500.0, places=3)


if __name__ == "__main__":
    unittest.main()
