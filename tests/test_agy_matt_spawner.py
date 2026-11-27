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

import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.agy_matt import is_worker_quiescent as pkg_is_worker_quiescent
from scripts.agy_matt.phase import ReconciliationSummary, reconcile_feature
from scripts.agy_matt.spawner import (
    DEFAULT_HEARTBEAT_INTERVAL_SECONDS,
    DEFAULT_POLL_INTERVAL_SECONDS,
    DEFAULT_STALL_TIMEOUT_SECONDS,
    ActivityProbeResult,
    WaveLoopOutcome,
    format_progress_heartbeat,
    is_worker_quiescent,
    probe_worker_activity,
    resolve_transcript_path,
    run_multi_wave_loop,
)
from scripts.agy_matt.state import (
    FeatureState,
    PhaseState,
    TicketState,
    load_state,
    save_state,
)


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
                [("01", "01-git.md", "Git", [], "src/git.py#run", "in-progress")],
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


if __name__ == "__main__":
    unittest.main()
