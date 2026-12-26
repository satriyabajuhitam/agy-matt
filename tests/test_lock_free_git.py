#!/usr/bin/env python3
"""
tests/test_lock_free_git.py

Behavioral tests for the Lock-Free Read-Only Git Invariant ([LOCKFREE-01],
[ERR-LOCKFREE-01], [EDGE-LOCKFREE-01]) across agy_matt runtime modules and
adaptive_gate, plus single-source DEFAULT_STALL_TIMEOUT_SECONDS CLI wiring
([SUBPROBE-02-CLI]).

Captures subprocess.run strictly at the external OS boundary without mocking
private helpers.
"""

from __future__ import annotations

import argparse
import io
import os
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any
from unittest.mock import patch
import urllib.error

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.agy_matt import cli as cli_module
from scripts.agy_matt.phase import reconcile_feature
from scripts.agy_matt.spec import (
    SpecCoverageChecker,
    SpecPreflightError,
    _run_git,
    run_spec_preflight,
)
from scripts.agy_matt.spawner import DEFAULT_STALL_TIMEOUT_SECONDS
from scripts.agy_matt.state import (
    FeatureState,
    PathConfinementError,
    PhaseState,
    StateValidationError,
    TicketState,
    normalize_commit_sha,
    resolve_feature_dir,
    save_state,
)
from scripts.agy_matt.updater import UpdateConfig, fetch_bundle_to_staging
from scripts.internal.adaptive_gate import (
    check_unsignaled_ticket_commits,
    handle_stop,
    is_schema_modified,
    resolve_verification_runner,
)

_REAL_SUBPROCESS_RUN = subprocess.run


def _git(repo_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return _REAL_SUBPROCESS_RUN(
        ["git", *args],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=True,
    )


def _init_git_repo(repo_dir: Path, *, initial_commit: bool = True, branch: str = "main") -> None:
    _git(repo_dir, "init", "-b", branch)
    _git(repo_dir, "config", "user.name", "Test User")
    _git(repo_dir, "config", "user.email", "test@example.com")
    _git(repo_dir, "config", "commit.gpgsign", "false")
    if initial_commit:
        (repo_dir / "README.md").write_text("# Demo\n", encoding="utf-8")
        _git(repo_dir, "add", "README.md")
        _git(repo_dir, "commit", "-m", "chore: initial commit")


class _RecordedGitCall:
    def __init__(
        self,
        argv: list[str],
        env: dict[str, str] | None,
        *,
        is_parent_env: bool = False,
    ) -> None:
        self.argv = argv
        self.env = env
        self.is_parent_env = is_parent_env


def _record_call(calls: list[_RecordedGitCall], cmd: object, env: object) -> list[str]:
    argv = (
        [str(x) for x in cmd]
        if isinstance(cmd, (list, tuple))
        else [str(cmd)]
    )
    is_parent = env is os.environ
    env_snapshot = (
        {str(k): str(v) for k, v in env.items()}
        if isinstance(env, Mapping)
        else None
    )
    calls.append(_RecordedGitCall(argv, env_snapshot, is_parent_env=is_parent))
    return argv


def _make_passthrough_spy(
    calls: list[_RecordedGitCall],
) -> Callable[..., subprocess.CompletedProcess[Any]]:
    def _spy(cmd: Any, *args: Any, **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        _record_call(calls, cmd, kwargs.get("env"))
        return _REAL_SUBPROCESS_RUN(cmd, *args, **kwargs)

    return _spy


def _is_git_cmd(argv: list[str]) -> bool:
    if not argv:
        return False
    return Path(argv[0]).name == "git"


def _assert_read_only_lock_free(
    test_case: unittest.TestCase,
    calls: list[_RecordedGitCall],
    *,
    expected_subcommands: set[str] | None = None,
) -> None:
    git_calls = [c for c in calls if _is_git_cmd(c.argv)]
    test_case.assertGreater(len(git_calls), 0, "Expected at least one git subprocess call")
    seen_subcommands: set[str] = set()
    for call in git_calls:
        test_case.assertGreaterEqual(
            len(call.argv),
            3,
            f"Read-only git argv too short: {call.argv!r}",
        )
        test_case.assertEqual(
            call.argv[1],
            "--no-optional-locks",
            f"Missing --no-optional-locks in read-only git call: {call.argv!r}",
        )
        seen_subcommands.add(call.argv[2])
        test_case.assertIsNotNone(
            call.env,
            f"Missing isolated child env in read-only git call: {call.argv!r}",
        )
        assert call.env is not None
        test_case.assertEqual(
            call.env.get("GIT_OPTIONAL_LOCKS"),
            "0",
            f"Expected GIT_OPTIONAL_LOCKS='0' in read-only git call: {call.argv!r}",
        )
        test_case.assertFalse(
            call.is_parent_env,
            "Child env must be a copy of os.environ, never os.environ itself",
        )
    if expected_subcommands is not None:
        missing = expected_subcommands - seen_subcommands
        test_case.assertFalse(
            missing,
            f"Expected git subcommands {sorted(expected_subcommands)}, saw {sorted(seen_subcommands)}",
        )


def _assert_write_not_lock_free(
    test_case: unittest.TestCase,
    call: _RecordedGitCall,
    *,
    require_default_env: bool = True,
) -> None:
    test_case.assertNotIn(
        "--no-optional-locks",
        call.argv,
        f"Write git command must NOT pass --no-optional-locks: {call.argv!r}",
    )
    if require_default_env:
        test_case.assertIsNone(
            call.env,
            f"Write git command must pass default env=None, got {call.env!r} for {call.argv!r}",
        )
    elif call.env is not None:
        test_case.assertNotEqual(
            call.env.get("GIT_OPTIONAL_LOCKS"),
            "0",
            f"Write git command must NOT inject GIT_OPTIONAL_LOCKS=0: {call.argv!r}",
        )


class TestSpecAndUpdaterLockFreeGit(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_env = os.environ.get("GIT_OPTIONAL_LOCKS")
        os.environ.pop("GIT_OPTIONAL_LOCKS", None)

    def tearDown(self) -> None:
        if self._orig_env is None:
            os.environ.pop("GIT_OPTIONAL_LOCKS", None)
        else:
            os.environ["GIT_OPTIONAL_LOCKS"] = self._orig_env

    def test_spec_preflight_read_only_vs_write_commands_and_no_lock_file(self) -> None:
        """[LOCKFREE-01] & [ERR-LOCKFREE-01]: run_spec_preflight enforces lock-free reads while preserving write commands."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            (repo / "GLOSSARY.md").write_text("# Glossary\n- LockFree: no index lock\n", encoding="utf-8")

            calls: list[_RecordedGitCall] = []
            with patch("subprocess.run", side_effect=_make_passthrough_spy(calls)):
                result = run_spec_preflight("demo-lock-free", root_dir=repo)

            self.assertEqual(result.branch, "feat/demo-lock-free")
            self.assertEqual(result.action, "created")
            self.assertEqual(result.committed_inception_docs, ["GLOSSARY.md"])
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            self.assertFalse((repo / ".git" / "index.lock").exists())

            read_calls: list[_RecordedGitCall] = []
            write_calls: list[_RecordedGitCall] = []
            write_subcmds = {"checkout", "add", "commit"}
            for call in calls:
                if not _is_git_cmd(call.argv):
                    continue
                subcmd = call.argv[2] if len(call.argv) > 2 and call.argv[1] == "--no-optional-locks" else (
                    call.argv[1] if len(call.argv) > 1 else ""
                )
                if subcmd in write_subcmds:
                    write_calls.append(call)
                else:
                    read_calls.append(call)

            _assert_read_only_lock_free(
                self,
                read_calls,
                expected_subcommands={
                    "branch",
                    "status",
                    "rev-parse",
                    "show-ref",
                    "for-each-ref",
                    "diff",
                },
            )
            seen_writes = {c.argv[1] for c in write_calls if len(c.argv) > 1}
            self.assertEqual(seen_writes, {"checkout", "add", "commit"})
            for wcall in write_calls:
                _assert_write_not_lock_free(self, wcall)

    def test_spec_coverage_checker_git_show_is_lock_free(self) -> None:
        """[LOCKFREE-01] & [EDGE-LOCKFREE-01]: SpecCoverageChecker.check_coverage_string uses lock-free git show."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            spec_dir = repo / "docs" / "specs" / "auth"
            spec_dir.mkdir(parents=True)
            living_spec = spec_dir / "spec.md"

            living_v1 = (
                "# Spec: Auth\n\n"
                "## Requirements\n\n"
                "### Requirement: Login\n"
                "System MUST authenticate users.\n\n"
                "#### Scenario: [LOGIN-01] Valid credentials\n"
                "- GIVEN a valid user\n"
                "- WHEN login is called\n"
                "- THEN access is granted\n"
            )
            living_spec.write_text(living_v1, encoding="utf-8")
            _git(repo, "add", "docs/specs/auth/spec.md")
            _git(repo, "commit", "-m", "docs: add initial living spec")

            living_v2 = (
                living_v1
                + "\n#### Scenario: [LOGIN-02] New scenario already reconciled\n"
                "- GIVEN a valid user\n"
                "- WHEN MFA is checked\n"
                "- THEN token is issued\n"
            )
            living_spec.write_text(living_v2, encoding="utf-8")
            _git(repo, "add", "docs/specs/auth/spec.md")
            _git(repo, "commit", "-m", "docs: reconcile LOGIN-02 into living spec")

            delta_spec = (
                "# Spec Delta: Auth MFA\n\n"
                "Target Domain: auth\n"
                "Target Spec: docs/specs/auth/spec.md\n\n"
                "## ADDED Requirements\n\n"
                "### Requirement: Login\n"
                "System MUST support MFA.\n\n"
                "#### Scenario: [LOGIN-02] New scenario already reconciled\n"
                "- GIVEN a valid user\n"
                "- WHEN MFA is checked\n"
                "- THEN token is issued\n"
            )

            calls: list[_RecordedGitCall] = []
            issues_dir = repo / ".scratch" / "auth-mfa" / "issues"
            issues_dir.mkdir(parents=True)
            checker = SpecCoverageChecker()
            with patch("subprocess.run", side_effect=_make_passthrough_spy(calls)):
                checker.check_coverage_string(delta_spec, issues_dir, workspace_root=repo)

            _assert_read_only_lock_free(self, calls, expected_subcommands={"show"})
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            self.assertFalse((repo / ".git" / "index.lock").exists())

    def test_spec_run_git_explicit_overrides_and_empty_args(self) -> None:
        """[ERR-LOCKFREE-01]: _run_git honors explicit bool read_only override, auto-classifies all read-only subcommands, and preserves env=None on empty/write args."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)

            calls: list[_RecordedGitCall] = []

            def spy_run(
                cmd: Sequence[str], *_args: object, **kwargs: object
            ) -> subprocess.CompletedProcess[str]:
                _record_call(calls, cmd, kwargs.get("env"))
                return subprocess.CompletedProcess(list(cmd), 0, stdout="", stderr="")

            read_only_matrix: tuple[tuple[str, ...], ...] = (
                ("status", "--porcelain"),
                ("log", "-1", "--format=%ct"),
                ("rev-parse", "HEAD"),
                ("symbolic-ref", "-q", "HEAD"),
                ("show", "HEAD:README.md"),
                ("show-ref", "--verify", "--quiet", "refs/heads/main"),
                ("for-each-ref", "--format=%(refname:short)"),
                ("diff", "--cached", "--name-only", "-z"),
                ("branch", "--show-current"),
            )
            write_or_empty_matrix: tuple[tuple[str, ...], ...] = (
                (),
                ("branch",),
                ("branch", "-D", "old-branch"),
                ("checkout", "-b", "feat/demo"),
                ("add", "--", "GLOSSARY.md"),
                ("commit", "-m", "docs: commit"),
            )

            with patch("subprocess.run", side_effect=spy_run):
                _run_git(repo, "status", "--porcelain", read_only=False)
                _run_git(repo, "checkout", "main", read_only=True)
                for git_args in read_only_matrix:
                    _run_git(repo, *git_args)
                for git_args in write_or_empty_matrix:
                    _run_git(repo, *git_args)

            expected_count = 2 + len(read_only_matrix) + len(write_or_empty_matrix)
            self.assertEqual(len(calls), expected_count)

            _assert_write_not_lock_free(self, calls[0])
            self.assertEqual(calls[0].argv, ["git", "status", "--porcelain"])
            _assert_read_only_lock_free(self, [calls[1]], expected_subcommands={"checkout"})

            ro_slice = calls[2 : 2 + len(read_only_matrix)]
            _assert_read_only_lock_free(
                self,
                ro_slice,
                expected_subcommands={
                    "status",
                    "log",
                    "rev-parse",
                    "symbolic-ref",
                    "show",
                    "show-ref",
                    "for-each-ref",
                    "diff",
                    "branch",
                },
            )

            write_slice = calls[2 + len(read_only_matrix) :]
            for wcall, expected_args in zip(write_slice, write_or_empty_matrix, strict=True):
                _assert_write_not_lock_free(self, wcall)
                self.assertEqual(wcall.argv, ["git", *expected_args])
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)

    def test_spec_non_git_and_unborn_head_degrade_cleanly(self) -> None:
        """[EDGE-LOCKFREE-01]: spec.py read-only Git checks on non-Git dirs and unborn HEAD degrade without uncaught exceptions or os.environ mutation."""
        delta_spec = (
            "# Spec Delta: Auth MFA\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n\n"
            "## ADDED Requirements\n\n"
            "### Requirement: Login\n"
            "System MUST support MFA.\n\n"
            "#### Scenario: [LOGIN-01] Valid credentials\n"
            "- GIVEN a valid user\n"
            "- WHEN login is called\n"
            "- THEN access is granted\n"
        )
        living_spec_text = (
            "# Spec: Auth\n\n"
            "## Requirements\n\n"
            "### Requirement: Login\n"
            "System MUST authenticate users.\n\n"
            "#### Scenario: [LOGIN-01] Valid credentials\n"
            "- GIVEN a valid user\n"
            "- WHEN login is called\n"
            "- THEN access is granted\n"
        )

        with tempfile.TemporaryDirectory() as tmp_non_git, tempfile.TemporaryDirectory() as tmp_unborn:
            non_git = Path(tmp_non_git)
            (non_git / "docs" / "specs" / "auth").mkdir(parents=True)
            (non_git / "docs" / "specs" / "auth" / "spec.md").write_text(
                living_spec_text, encoding="utf-8"
            )
            non_git_issues = non_git / ".scratch" / "auth-mfa" / "issues"
            non_git_issues.mkdir(parents=True)

            unborn = Path(tmp_unborn)
            _init_git_repo(unborn, initial_commit=False, branch="main")
            (unborn / "docs" / "specs" / "auth").mkdir(parents=True)
            (unborn / "docs" / "specs" / "auth" / "spec.md").write_text(
                living_spec_text, encoding="utf-8"
            )
            unborn_issues = unborn / ".scratch" / "auth-mfa" / "issues"
            unborn_issues.mkdir(parents=True)

            calls: list[_RecordedGitCall] = []
            checker = SpecCoverageChecker()
            with patch("subprocess.run", side_effect=_make_passthrough_spy(calls)):
                checker.check_coverage_string(delta_spec, non_git_issues, workspace_root=non_git)
                checker.check_coverage_string(delta_spec, unborn_issues, workspace_root=unborn)
                with self.assertRaises(SpecPreflightError) as preflight_err:
                    run_spec_preflight("demo-non-git", root_dir=non_git)

            self.assertEqual(preflight_err.exception.code, "ERR-BRANCH-LOCK")
            _assert_read_only_lock_free(self, calls, expected_subcommands={"show", "branch"})
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            self.assertFalse((unborn / ".git" / "index.lock").exists())

    def test_updater_git_clone_fallback_remains_untouched_write_command(self) -> None:
        """[ERR-LOCKFREE-01]: updater.fetch_bundle_to_staging git clone fallback must NOT use --no-optional-locks or GIT_OPTIONAL_LOCKS=0."""
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "staging"
            staging.mkdir()
            calls: list[_RecordedGitCall] = []

            def fake_run(
                cmd: Sequence[str], *_args: object, **kwargs: object
            ) -> subprocess.CompletedProcess[object]:
                argv = _record_call(calls, cmd, kwargs.get("env"))
                if _is_git_cmd(argv) and "clone" in argv:
                    clone_target = Path(argv[-1])
                    clone_target.mkdir(parents=True, exist_ok=True)
                    (clone_target / "plugin.json").write_text('{"name": "agy-matt"}\n', encoding="utf-8")
                    return subprocess.CompletedProcess(list(cmd), 0, stdout="", stderr="")
                return subprocess.CompletedProcess(list(cmd), 1, stdout=b"", stderr=b"offline")

            cfg = UpdateConfig(
                repo="satriyabajuhitam/agy-matt",
                branch="main",
                connect_timeout=1,
                max_time=5,
            )
            with (
                patch("urllib.request.OpenerDirector.open", side_effect=urllib.error.URLError("offline")),
                patch("subprocess.run", side_effect=fake_run),
            ):
                strategy = fetch_bundle_to_staging(cfg, staging)

            self.assertEqual(strategy, "git-clone")
            git_calls = [c for c in calls if _is_git_cmd(c.argv)]
            self.assertEqual(len(git_calls), 1)
            self.assertEqual(git_calls[0].argv[1], "clone")
            _assert_write_not_lock_free(self, git_calls[0])
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)


def _create_feature_fixture(
    workspace: Path,
    slug: str = "demo-feat",
    *,
    branch: str = "feat/demo-feat",
    with_state: bool = True,
) -> Path:
    feature_dir = workspace / ".scratch" / slug
    issues_dir = feature_dir / "issues"
    issues_dir.mkdir(parents=True, exist_ok=True)
    ticket_file = issues_dir / "01-demo-slice.md"
    ticket_file.write_text(
        "# 01: Demo Slice\n\n"
        "**Status:** in-progress\n"
        "**Blocked by:** None\n"
        "**Seam:** src/demo.py#run\n"
        "**Verification:** python3 -m unittest\n",
        encoding="utf-8",
    )
    if with_state:
        now = "2026-01-01T00:00:00Z"
        state = FeatureState(
            schemaVersion=2,
            feature=slug,
            title="Demo Feature",
            mission="Verify lock-free git.",
            branch=branch,
            createdAt=now,
            updatedAt=now,
            activePhase="implementation",
            phases={
                "1": PhaseState(status="✅ completed", deliverable="GLOSSARY.md"),
                "2": PhaseState(status="✅ completed", deliverable="spec.md"),
                "3": PhaseState(status="✅ completed", deliverable="issues/*.md"),
                "4": PhaseState(status="🟡 in-progress (0/1 resolved)", deliverable="HEAD"),
                "5": PhaseState(status="⬜ pending", deliverable="Review"),
                "6": PhaseState(status="⬜ pending", deliverable="Audit"),
                "7": PhaseState(status="⬜ pending", deliverable="PR"),
            },
            tickets={
                "01": TicketState(
                    file="01-demo-slice.md",
                    title="Demo Slice",
                    blockers=[],
                    seam="src/demo.py#run",
                    status="in-progress",
                )
            },
            reviewedCommits=[],
        )
        save_state(feature_dir, state)
    return feature_dir


class TestPhaseLockFreeGit(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_env = os.environ.get("GIT_OPTIONAL_LOCKS")
        os.environ.pop("GIT_OPTIONAL_LOCKS", None)

    def tearDown(self) -> None:
        if self._orig_env is None:
            os.environ.pop("GIT_OPTIONAL_LOCKS", None)
        else:
            os.environ["GIT_OPTIONAL_LOCKS"] = self._orig_env

    def test_reconcile_feature_auto_and_explicit_base_are_lock_free(self) -> None:
        """[LOCKFREE-01]: reconcile_feature enforces lock-free read-only git across all phase helpers."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")
            _git(repo, "checkout", "-b", "feat/demo-feat")
            (repo / "demo.txt").write_text("hello\n", encoding="utf-8")
            _git(repo, "add", "demo.txt")
            _git(repo, "commit", "-m", "feat(demo): implement Ticket 01")

            feature_dir = _create_feature_fixture(repo, "demo-feat", branch="feat/demo-feat")

            calls: list[_RecordedGitCall] = []
            with patch("subprocess.run", side_effect=_make_passthrough_spy(calls)):
                summary_auto = reconcile_feature(feature_dir, repo_dir=repo, render=False)
                summary_explicit = reconcile_feature(
                    feature_dir,
                    repo_dir=repo,
                    base_branch="main",
                    render=False,
                )

            self.assertIn("01", summary_auto.reconciled_tickets)
            self.assertEqual(summary_explicit.reconciled_tickets, [])
            _assert_read_only_lock_free(
                self,
                calls,
                expected_subcommands={"rev-parse", "symbolic-ref", "log"},
            )
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            self.assertFalse((repo / ".git" / "index.lock").exists())

    def test_reconcile_feature_non_git_and_unborn_head_degrade_cleanly(self) -> None:
        """[EDGE-LOCKFREE-01]: reconcile_feature on non-Git dir (invoking rev-parse --show-toplevel) and unborn HEAD degrades cleanly without mutating os.environ."""
        with tempfile.TemporaryDirectory() as tmp_non_git, tempfile.TemporaryDirectory() as tmp_unborn:
            non_git = Path(tmp_non_git)
            non_git_feat = _create_feature_fixture(non_git, "non-git-feat")

            unborn = Path(tmp_unborn)
            _init_git_repo(unborn, initial_commit=False, branch="main")
            unborn_feat = _create_feature_fixture(unborn, "unborn-feat", branch="main")

            calls: list[_RecordedGitCall] = []
            with patch("subprocess.run", side_effect=_make_passthrough_spy(calls)):
                non_git_summary = reconcile_feature(non_git_feat, repo_dir=non_git, render=False)
                unborn_summary = reconcile_feature(unborn_feat, repo_dir=unborn, render=False)

            self.assertEqual(non_git_summary.reconciled_tickets, [])
            self.assertEqual(unborn_summary.reconciled_tickets, [])
            _assert_read_only_lock_free(self, calls, expected_subcommands={"rev-parse"})
            self.assertTrue(
                any("--show-toplevel" in c.argv for c in calls),
                "Expected _find_git_root fallback rev-parse --show-toplevel to be executed and verified",
            )
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            self.assertFalse((unborn / ".git" / "index.lock").exists())


class TestStateLockFreeGit(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_env = os.environ.get("GIT_OPTIONAL_LOCKS")
        os.environ.pop("GIT_OPTIONAL_LOCKS", None)

    def tearDown(self) -> None:
        if self._orig_env is None:
            os.environ.pop("GIT_OPTIONAL_LOCKS", None)
        else:
            os.environ["GIT_OPTIONAL_LOCKS"] = self._orig_env

    def test_state_normalize_commit_sha_and_resolve_feature_dir_are_lock_free(self) -> None:
        """[LOCKFREE-01]: state.normalize_commit_sha and state.resolve_feature_dir use lock-free read-only git."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")
            _git(repo, "checkout", "-b", "feat/beta-slug")
            head_sha = _git(repo, "rev-parse", "HEAD").stdout.strip().lower()

            _create_feature_fixture(repo, "alpha-slug", branch="feat/alpha-slug")
            beta_dir = _create_feature_fixture(repo, "beta-slug", branch="feat/beta-slug")

            calls: list[_RecordedGitCall] = []
            with patch("subprocess.run", side_effect=_make_passthrough_spy(calls)):
                normalized = normalize_commit_sha(head_sha[:8], repo_dir=repo)
                resolved_dir = resolve_feature_dir(root=repo)

            self.assertEqual(normalized, head_sha)
            self.assertEqual(resolved_dir, beta_dir.resolve())
            _assert_read_only_lock_free(self, calls, expected_subcommands={"rev-parse"})
            self.assertTrue(
                any("--is-inside-work-tree" in c.argv for c in calls),
                "Expected _is_git_repo call",
            )
            self.assertTrue(
                any("--verify" in c.argv for c in calls),
                "Expected normalize_commit_sha rev-parse --verify call",
            )
            self.assertTrue(
                any("--abbrev-ref" in c.argv for c in calls),
                "Expected _detect_git_branch rev-parse --abbrev-ref call",
            )
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            self.assertFalse((repo / ".git" / "index.lock").exists())

    def test_state_non_git_and_unborn_head_degrade_cleanly(self) -> None:
        """[EDGE-LOCKFREE-01]: state helpers on non-Git dirs and unborn HEAD exercise lock-free Git probes and degrade cleanly without mutating os.environ."""
        with tempfile.TemporaryDirectory() as tmp_non_git, tempfile.TemporaryDirectory() as tmp_unborn:
            non_git = Path(tmp_non_git)
            unborn = Path(tmp_unborn)
            _init_git_repo(unborn, initial_commit=False, branch="main")
            _create_feature_fixture(unborn, "alpha-feat", branch="main")
            _create_feature_fixture(unborn, "beta-feat", branch="main")

            calls: list[_RecordedGitCall] = []
            with patch("subprocess.run", side_effect=_make_passthrough_spy(calls)):
                sha = normalize_commit_sha("ABCDEF1", repo_dir=non_git)
                with self.assertRaises(StateValidationError):
                    normalize_commit_sha("HEAD", repo_dir=unborn)
                with self.assertRaises(PathConfinementError) as ambig_err:
                    resolve_feature_dir(root=unborn)

            self.assertEqual(sha, "abcdef1")
            self.assertIn("(non-git or detached)", str(ambig_err.exception))
            _assert_read_only_lock_free(self, calls, expected_subcommands={"rev-parse"})
            self.assertTrue(
                any("--is-inside-work-tree" in c.argv for c in calls),
                "Expected _is_git_repo probe on non-Git and unborn HEAD directories",
            )
            self.assertTrue(
                any("--verify" in c.argv for c in calls),
                "Expected normalize_commit_sha rev-parse --verify probe on unborn HEAD",
            )
            self.assertTrue(
                any("--abbrev-ref" in c.argv for c in calls),
                "Expected _detect_git_branch rev-parse --abbrev-ref probe on unborn HEAD",
            )
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            self.assertFalse((unborn / ".git" / "index.lock").exists())

    def test_state_preserves_preexisting_parent_git_optional_locks_value(self) -> None:
        """[EDGE-LOCKFREE-01]: Child env overrides GIT_OPTIONAL_LOCKS='0' without mutating a pre-existing parent value."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")
            head_sha = _git(repo, "rev-parse", "HEAD").stdout.strip().lower()

            os.environ["GIT_OPTIONAL_LOCKS"] = "1"
            calls: list[_RecordedGitCall] = []
            with patch("subprocess.run", side_effect=_make_passthrough_spy(calls)):
                normalized = normalize_commit_sha(head_sha[:8], repo_dir=repo)

            self.assertEqual(normalized, head_sha)
            _assert_read_only_lock_free(self, calls, expected_subcommands={"rev-parse"})
            self.assertEqual(os.environ.get("GIT_OPTIONAL_LOCKS"), "1")


class TestCliLockFreeGitAndStallTimeout(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_env = os.environ.get("GIT_OPTIONAL_LOCKS")
        os.environ.pop("GIT_OPTIONAL_LOCKS", None)

    def tearDown(self) -> None:
        if self._orig_env is None:
            os.environ.pop("GIT_OPTIONAL_LOCKS", None)
        else:
            os.environ["GIT_OPTIONAL_LOCKS"] = self._orig_env

    def test_cli_status_bootstrap_detect_branch_is_lock_free(self) -> None:
        """[LOCKFREE-01] & [EDGE-LOCKFREE-01]: cli.main(['status', ...]) bootstrap uses lock-free git rev-parse and degrades cleanly on non-Git dirs and unborn HEAD."""
        with (
            tempfile.TemporaryDirectory() as tmp_git,
            tempfile.TemporaryDirectory() as tmp_non_git,
            tempfile.TemporaryDirectory() as tmp_unborn,
        ):
            repo = Path(tmp_git)
            _init_git_repo(repo, branch="main")
            _git(repo, "checkout", "-b", "feat/demo-cli")
            _create_feature_fixture(repo, "demo-cli", branch="feat/demo-cli", with_state=False)

            non_git = Path(tmp_non_git)
            _create_feature_fixture(non_git, "non-git-cli", branch="main", with_state=False)

            unborn = Path(tmp_unborn)
            _init_git_repo(unborn, initial_commit=False, branch="main")
            _create_feature_fixture(unborn, "unborn-cli", branch="main", with_state=False)

            calls: list[_RecordedGitCall] = []
            stdout_git = io.StringIO()
            stdout_non_git = io.StringIO()
            stdout_unborn = io.StringIO()
            with (
                patch("subprocess.run", side_effect=_make_passthrough_spy(calls)),
                patch("sys.stdout", stdout_git),
            ):
                rc_git = cli_module.main(
                    ["status", "--root", str(repo), "--feature", "demo-cli", "--json"]
                )
            with (
                patch("subprocess.run", side_effect=_make_passthrough_spy(calls)),
                patch("sys.stdout", stdout_non_git),
            ):
                rc_non_git = cli_module.main(
                    ["status", "--root", str(non_git), "--feature", "non-git-cli", "--json"]
                )
            with (
                patch("subprocess.run", side_effect=_make_passthrough_spy(calls)),
                patch("sys.stdout", stdout_unborn),
            ):
                rc_unborn = cli_module.main(
                    ["status", "--root", str(unborn), "--feature", "unborn-cli", "--json"]
                )

            self.assertEqual(rc_git, 0)
            self.assertEqual(rc_non_git, 0)
            self.assertEqual(rc_unborn, 0)
            self.assertIn('"branch": "feat/demo-cli"', stdout_git.getvalue())
            self.assertIn('"branch": "main"', stdout_non_git.getvalue())
            self.assertIn('"branch": "main"', stdout_unborn.getvalue())
            self.assertEqual(len(calls), 3)
            _assert_read_only_lock_free(self, calls, expected_subcommands={"rev-parse"})
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            self.assertFalse((repo / ".git" / "index.lock").exists())
            self.assertFalse((unborn / ".git" / "index.lock").exists())

    def test_cli_build_parser_binds_stall_timeout_to_spawner_constant(self) -> None:
        """[SUBPROBE-02-CLI]: cli.build_parser binds p_spawn --stall-timeout default and help text to DEFAULT_STALL_TIMEOUT_SECONDS."""
        self.assertTrue(
            hasattr(cli_module, "DEFAULT_STALL_TIMEOUT_SECONDS"),
            "cli.py must import DEFAULT_STALL_TIMEOUT_SECONDS from .spawner",
        )
        cli_stall_timeout = getattr(cli_module, "DEFAULT_STALL_TIMEOUT_SECONDS")
        self.assertEqual(cli_stall_timeout, DEFAULT_STALL_TIMEOUT_SECONDS)
        self.assertEqual(DEFAULT_STALL_TIMEOUT_SECONDS, 600)

        parser = cli_module.build_parser()
        parsed = parser.parse_args(["spawn"])
        self.assertEqual(parsed.stall_timeout, DEFAULT_STALL_TIMEOUT_SECONDS)

        with patch.object(cli_module, "DEFAULT_STALL_TIMEOUT_SECONDS", 777):
            patched_parser = cli_module.build_parser()
            patched_args = patched_parser.parse_args(["spawn"])
            self.assertEqual(patched_args.stall_timeout, 777)
            help_text = ""
            for action in patched_parser._actions:
                if isinstance(action, argparse._SubParsersAction):
                    choices = action.choices
                    if isinstance(choices, dict) and "spawn" in choices:
                        spawn_parser = choices["spawn"]
                        if isinstance(spawn_parser, argparse.ArgumentParser):
                            help_text = spawn_parser.format_help()
            self.assertIn("777", help_text)


class TestAdaptiveGateLockFreeGit(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_env = os.environ.get("GIT_OPTIONAL_LOCKS")
        os.environ.pop("GIT_OPTIONAL_LOCKS", None)

    def tearDown(self) -> None:
        if self._orig_env is None:
            os.environ.pop("GIT_OPTIONAL_LOCKS", None)
        else:
            os.environ["GIT_OPTIONAL_LOCKS"] = self._orig_env

    def test_adaptive_gate_read_only_git_calls_are_lock_free(self) -> None:
        """[LOCKFREE-01]: adaptive_gate public seams (is_schema_modified, resolve_verification_runner, check_unsignaled_ticket_commits / handle_stop) enforce lock-free read-only git."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="main")
            _git(repo, "checkout", "-b", "feat/gate-demo")
            (repo / "prisma").mkdir()
            (repo / "prisma" / "schema.prisma").write_text("datasource db {}\n", encoding="utf-8")
            (repo / "src").mkdir()
            (repo / "src" / "demo.py").write_text("def run():\n    return 1\n", encoding="utf-8")
            _create_feature_fixture(repo, "gate-demo", branch="feat/gate-demo")

            calls: list[_RecordedGitCall] = []
            with patch("subprocess.run", side_effect=_make_passthrough_spy(calls)):
                schema_dirty = is_schema_modified(repo)
                runner_cmd, _timeout = resolve_verification_runner(repo)
                stop_res = check_unsignaled_ticket_commits(repo, payload={})
                handle_res = handle_stop(repo, payload={})

            self.assertTrue(schema_dirty)
            self.assertEqual(runner_cmd, "python3 -m unittest")
            self.assertIsInstance(stop_res, dict)
            self.assertIsInstance(handle_res, dict)
            _assert_read_only_lock_free(
                self,
                calls,
                expected_subcommands={"status", "rev-parse", "log"},
            )
            self.assertTrue(
                any(
                    c.argv
                    == [
                        "git",
                        "--no-optional-locks",
                        "status",
                        "--porcelain",
                        "--",
                        "prisma/schema.prisma",
                        "schema.prisma",
                    ]
                    for c in calls
                ),
                "Expected is_schema_modified git status call",
            )
            self.assertTrue(
                any(
                    c.argv == ["git", "--no-optional-locks", "status", "--porcelain"]
                    for c in calls
                ),
                "Expected _has_dirty_source_files git status --porcelain call",
            )
            self.assertTrue(
                any(
                    c.argv == ["git", "--no-optional-locks", "rev-parse", "HEAD"]
                    for c in calls
                ),
                "Expected check_unsignaled_ticket_commits rev-parse HEAD call",
            )
            self.assertTrue(
                any(
                    c.argv == ["git", "--no-optional-locks", "log", "-1", "--format=%B"]
                    for c in calls
                ),
                "Expected check_unsignaled_ticket_commits git log -1 --format=%B call",
            )
            self.assertTrue(
                any(
                    c.argv
                    == ["git", "--no-optional-locks", "rev-parse", "--abbrev-ref", "HEAD"]
                    for c in calls
                ),
                "Expected check_unsignaled_ticket_commits rev-parse --abbrev-ref HEAD call",
            )
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            self.assertFalse((repo / ".git" / "index.lock").exists())

    def test_adaptive_gate_non_git_and_unborn_head_degrade_cleanly(self) -> None:
        """[EDGE-LOCKFREE-01]: adaptive_gate read-only helpers degrade cleanly on non-Git dirs and unborn HEAD without mutating os.environ."""
        with tempfile.TemporaryDirectory() as tmp_non_git, tempfile.TemporaryDirectory() as tmp_unborn:
            non_git = Path(tmp_non_git)
            (non_git / "schema.prisma").write_text("datasource db {}\n", encoding="utf-8")
            _create_feature_fixture(non_git, "non-git-gate")

            unborn = Path(tmp_unborn)
            _init_git_repo(unborn, initial_commit=False, branch="main")
            (unborn / "schema.prisma").write_text("datasource db {}\n", encoding="utf-8")
            _create_feature_fixture(unborn, "unborn-gate", branch="main")

            calls: list[_RecordedGitCall] = []
            with patch("subprocess.run", side_effect=_make_passthrough_spy(calls)):
                self.assertTrue(is_schema_modified(non_git))
                resolve_verification_runner(non_git)
                non_git_stop = check_unsignaled_ticket_commits(non_git, payload={})

                self.assertTrue(is_schema_modified(unborn))
                resolve_verification_runner(unborn)
                unborn_stop = check_unsignaled_ticket_commits(unborn, payload={})

            self.assertFalse(non_git_stop.get("healed"))
            self.assertFalse(unborn_stop.get("healed"))
            _assert_read_only_lock_free(self, calls, expected_subcommands={"status", "rev-parse"})
            self.assertNotIn("GIT_OPTIONAL_LOCKS", os.environ)
            self.assertFalse((unborn / ".git" / "index.lock").exists())


if __name__ == "__main__":
    unittest.main()
