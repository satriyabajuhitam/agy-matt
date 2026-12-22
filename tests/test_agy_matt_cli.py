"""
tests/test_agy_matt_cli.py

Public-seam behavioral tests for Ticket 07: Unified Plugin CLI (`scripts/agy-matt` +
`scripts/agy_matt/cli.py`) and Thin Delegating Shell Shims:
- [CLI-01] Unified scripts/agy-matt dispatch across all 8 canonical subcommands
- [CLI-02] Thin backward-compatible shell shims preserve flags, sanitized output, STOP TURN, and full 40-char SHA fidelity
- [ERR-CLI-01] Invalid subcommands, phases, verdicts, missing args, and mutually exclusive flags fail fast without disk mutations
- [EDGE-CLI-01] Workspace-scoped .agents/plugins/agy-matt/scripts/agy-matt from nested consumer subdir resolves plugin package & consumer workspace cleanly
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

REPO_ROOT = Path(__file__).resolve().parent.parent
AGY_MATT_BIN = REPO_ROOT / "scripts" / "agy-matt"
RETIRED_SHIMS = (
    "resolve-ticket.sh",
    "claim-ticket.sh",
    "report-phase.sh",
    "implement-spawn.sh",
    "verify-spec.sh",
    "serve-report.sh",
    "verify-research.sh",
)
RETIRED_INTERNAL_MODULES = (
    "resolve_ticket.py",
    "implement_spawn.py",
    "execution_state.py",
    "report_phase.py",
    "search_provider.py",
    "report_server.py",
    "verify_spec.py",
    "generate_icon.py",
)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=True,
    )


def _init_git_repo(repo: Path, branch: str = "feat/demo-feature") -> str:
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "user.email", "test@example.com")
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "chore: initial commit")
    if branch != "main":
        _git(repo, "checkout", "-b", branch)
    (repo / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    _git(repo, "add", "app.py")
    _git(repo, "commit", "-m", "feat(demo): implement ticket [01]")
    sha_proc = _git(repo, "rev-parse", "HEAD")
    return sha_proc.stdout.strip()


def _create_ticket(
    issues_dir: Path,
    filename: str,
    title: str,
    *,
    status: str = "ready-for-agent",
    blocked_by: str = "None",
    seam: str = "src/core.py#run",
) -> Path:
    path = issues_dir / filename
    content = (
        f"# {title}\n\n"
        f"**Status:** {status}\n"
        f"**Blocked by:** {blocked_by}\n"
        f"**Context:** .scratch/demo-feature/spec.md\n"
        f"**Seam:** {seam}\n"
        f"**Verification:** python3 -m unittest tests/test_demo.py -k test_ok\n\n"
        f"## What to build:\nSample ticket body.\n"
    )
    path.write_text(content, encoding="utf-8")
    return path


def _create_valid_delta_spec(spec_path: Path, target_spec_rel: str = "docs/specs/demo/spec.md") -> None:
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    spec_path.write_text(
        "# Spec Delta: Demo Feature\n\n"
        "Target Domain: demo\n"
        f"Target Spec: {target_spec_rel}\n"
        "Status: ready-for-agent\n\n"
        "## Context & Motivation\n"
        "Demo delta specification for CLI validation.\n\n"
        "## ADDED Requirements\n\n"
        "### Requirement: Demo Behavior\n"
        "The system MUST behave deterministically.\n\n"
        "#### Scenario: [DEMO-01] Deterministic execution\n"
        "- GIVEN a clean feature workspace\n"
        "- WHEN the demo command executes\n"
        "- THEN the output is deterministic\n\n"
        "## Testing Seams\n"
        "- `scripts/agy_matt/cli.py#main`\n",
        encoding="utf-8",
    )


def _create_living_spec(living_path: Path) -> None:
    living_path.parent.mkdir(parents=True, exist_ok=True)
    living_path.write_text(
        "# Spec: Demo Domain\n\n"
        "Domain: demo\n"
        "Status: ready-for-agent\n\n"
        "## Context & Motivation\n"
        "Baseline living specification.\n\n"
        "## Requirements\n\n"
        "### Requirement: Baseline Behavior\n"
        "Baseline capability.\n\n"
        "#### Scenario: [DEMO-BASE-01] Baseline stays intact\n"
        "- GIVEN an existing baseline\n"
        "- WHEN a delta is merged\n"
        "- THEN the baseline scenario remains preserved\n",
        encoding="utf-8",
    )


def _install_plugin_copy(dest_plugin_root: Path) -> Path:
    """Copy scripts/agy-matt, scripts/agy_matt/, and active internal validators into a consumer bundle."""
    dest_scripts = dest_plugin_root / "scripts"
    dest_pkg = dest_scripts / "agy_matt"
    dest_internal = dest_scripts / "internal"
    dest_pkg.mkdir(parents=True, exist_ok=True)
    dest_internal.mkdir(parents=True, exist_ok=True)

    for py_file in (REPO_ROOT / "scripts" / "agy_matt").glob("*.py"):
        shutil.copy2(py_file, dest_pkg / py_file.name)

    for internal_name in ("__init__.py", "verify_research.py", "verify_integrity.py"):
        src_internal = REPO_ROOT / "scripts" / "internal" / internal_name
        if src_internal.is_file():
            shutil.copy2(src_internal, dest_internal / internal_name)

    if AGY_MATT_BIN.is_file():
        shutil.copy2(AGY_MATT_BIN, dest_scripts / "agy-matt")
        os.chmod(dest_scripts / "agy-matt", 0o755)

    for util_name in ("codemod.sh", "setup-worktree-env.sh", "adaptive-gate.sh", "prune-worktrees.sh"):
        src_util = REPO_ROOT / "scripts" / util_name
        if src_util.is_file():
            shutil.copy2(src_util, dest_scripts / util_name)
            os.chmod(dest_scripts / util_name, 0o755)

    (dest_plugin_root / "plugin.json").write_text(
        json.dumps({"name": "agy-matt", "version": "1.0.0"}),
        encoding="utf-8",
    )
    return dest_plugin_root


def _seed_feature_workspace(
    root: Path,
    slug: str = "demo-feature",
    *,
    with_git: bool = True,
    with_initial_state: bool = True,
) -> tuple[Path, str]:
    feat_dir = root / ".scratch" / slug
    issues_dir = feat_dir / "issues"
    issues_dir.mkdir(parents=True, exist_ok=True)
    _create_living_spec(root / "docs" / "specs" / "demo" / "spec.md")
    _create_valid_delta_spec(feat_dir / "spec.md")
    _create_ticket(issues_dir, "01-core.md", "01: Core Runtime", status="ready-for-agent")
    _create_ticket(issues_dir, "02-cli.md", "02: CLI Surface", status="ready-for-agent", blocked_by="01")

    commit_sha = ""
    if with_git:
        commit_sha = _init_git_repo(root, branch=f"feat/{slug}")

    if with_initial_state:
        from scripts.agy_matt.state import FeatureState, PhaseState, TicketState, save_state

        state = FeatureState(
            schemaVersion=2,
            feature=slug,
            title="Demo Feature",
            mission="Test unified CLI",
            branch=f"feat/{slug}",
            createdAt="2026-11-26T00:00:00Z",
            updatedAt="2026-11-26T00:00:00Z",
            activePhase="implementation",
            phases={
                "1": PhaseState(status="✅ completed", deliverable="`GLOSSARY.md`"),
                "2": PhaseState(status="✅ completed", deliverable=f"`.scratch/{slug}/spec.md`"),
                "3": PhaseState(status="✅ completed", deliverable=f"`.scratch/{slug}/issues/*.md`"),
                "4": PhaseState(status="🟡 in-progress (0/2 resolved)", deliverable="Verified Commits on HEAD"),
                "5": PhaseState(status="⬜ pending", deliverable=f"`.scratch/{slug}/code-review.md`"),
                "6": PhaseState(status="⬜ pending", deliverable=f"`.scratch/{slug}/security-audit.md`"),
                "7": PhaseState(status="⬜ pending", deliverable="Draft PR & Spec Reconciliation"),
            },
            tickets={
                "01": TicketState(
                    file="01-core.md",
                    title="01: Core Runtime",
                    blockers=[],
                    seam="src/core.py#run",
                    status="ready-for-agent",
                ),
                "02": TicketState(
                    file="02-cli.md",
                    title="02: CLI Surface",
                    blockers=["01"],
                    seam="scripts/agy_matt/cli.py#main",
                    status="ready-for-agent",
                ),
            },
            reviewedCommits=[],
        )
        save_state(feat_dir, state)

    return feat_dir, commit_sha


class TestUnifiedCli(unittest.TestCase):
    def test_cli_01_all_eight_subcommands_execute_cleanly(self) -> None:
        """
        [CLI-01]: Unified scripts/agy-matt executes all 8 canonical subcommands
        (claim, resolve, report, render, reconcile, spec, status --json, spawn --help)
        with exit code 0, atomic state.json/frontmatter updates, and pure task-graph.md rendering.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            consumer_root = Path(tmpdir) / "consumer-repo"
            consumer_root.mkdir()
            feat_dir, sha_01 = _seed_feature_workspace(consumer_root, with_git=True, with_initial_state=True)
            plugin_root = _install_plugin_copy(consumer_root / ".agents" / "plugins" / "agy-matt")
            cli_bin = plugin_root / "scripts" / "agy-matt"

            self.assertTrue(cli_bin.is_file(), "scripts/agy-matt must exist")
            self.assertEqual(cli_bin.stat().st_mode & 0o777, 0o755, "scripts/agy-matt must be 0755")

            # 1. claim
            proc_claim = subprocess.run(
                [str(cli_bin), "claim", "01", "--root", str(consumer_root)],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_claim.returncode, 0, msg=proc_claim.stderr)
            state_after_claim = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state_after_claim["tickets"]["01"]["status"], "in-progress")
            self.assertIn("**Status:** in-progress", (feat_dir / "issues" / "01-core.md").read_text(encoding="utf-8"))
            self.assertTrue((feat_dir / "task-graph.md").is_file())

            # 2. status --json (and human status)
            proc_status_json = subprocess.run(
                [str(cli_bin), "status", "--json", "--root", str(consumer_root)],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_status_json.returncode, 0, msg=proc_status_json.stderr)
            status_data = json.loads(proc_status_json.stdout)
            self.assertEqual(status_data["feature"], "demo-feature")
            self.assertEqual(status_data["activePhase"], "implementation")
            self.assertEqual(status_data["progress"]["resolved"], 0)
            self.assertEqual(status_data["progress"]["total"], 2)
            self.assertEqual(status_data["frontier"], ["01"])

            proc_status_human = subprocess.run(
                [str(cli_bin), "status", "--root", str(consumer_root)],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_status_human.returncode, 0, msg=proc_status_human.stderr)
            self.assertIn("demo-feature", proc_status_human.stdout)
            self.assertIn("0/2", proc_status_human.stdout)

            # 3. resolve (using 7-char prefix, verifying 40-char canonical storage in state.json)
            proc_resolve = subprocess.run(
                [str(cli_bin), "resolve", "01", sha_01[:7], "--root", str(consumer_root)],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_resolve.returncode, 0, msg=proc_resolve.stderr)
            self.assertNotIn("/implement", proc_resolve.stdout)
            self.assertNotIn("/code-review", proc_resolve.stdout)
            state_after_resolve = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state_after_resolve["tickets"]["01"]["status"], "resolved")
            self.assertEqual(state_after_resolve["tickets"]["01"]["commitSha"], sha_01)
            self.assertEqual(len(sha_01), 40)

            # 4. render (overwrites corrupted task-graph.md unidirectionally)
            (feat_dir / "task-graph.md").write_text("| broken | 9 | cols | x | y | z |\n", encoding="utf-8")
            proc_render = subprocess.run(
                [str(cli_bin), "render", "--root", str(consumer_root)],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_render.returncode, 0, msg=proc_render.stderr)
            tg_text = (feat_dir / "task-graph.md").read_text(encoding="utf-8")
            self.assertIn("01: Core Runtime", tg_text)
            self.assertIn(sha_01[:7], tg_text)
            self.assertNotIn("| broken | 9 |", tg_text)

            # 5. reconcile (commit ticket 02 on git HEAD and reconcile automatically)
            (consumer_root / "cli.py").write_text("def main(): return 0\n", encoding="utf-8")
            _git(consumer_root, "add", "cli.py")
            _git(consumer_root, "commit", "-m", "feat(demo): implement CLI [02]")
            sha_02 = _git(consumer_root, "rev-parse", "HEAD").stdout.strip()

            proc_reconcile = subprocess.run(
                [str(cli_bin), "reconcile", "--root", str(consumer_root)],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_reconcile.returncode, 0, msg=proc_reconcile.stderr)
            state_after_reconcile = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state_after_reconcile["tickets"]["02"]["status"], "resolved")
            self.assertEqual(state_after_reconcile["tickets"]["02"]["commitSha"], sha_02)

            # 6. report (code-review --start then code-review PASS)
            proc_rep_start = subprocess.run(
                [str(cli_bin), "report", "code-review", "--start", "--root", str(consumer_root)],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_rep_start.returncode, 0, msg=proc_rep_start.stderr)
            proc_rep_pass = subprocess.run(
                [str(cli_bin), "report", "code-review", "PASS", "--summary", "Clean review", "--root", str(consumer_root)],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_rep_pass.returncode, 0, msg=proc_rep_pass.stderr)
            self.assertIn("🛑 STOP TURN", proc_rep_pass.stdout)
            state_after_report = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state_after_report["phases"]["5"]["verdict"], "PASS")
            self.assertEqual(state_after_report["phases"]["5"]["status"], "✅ completed")

            # 7. spec --validate <spec> --strict
            proc_spec = subprocess.run(
                [str(cli_bin), "spec", "--validate", str(feat_dir / "spec.md"), "--strict"],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_spec.returncode, 0, msg=proc_spec.stderr)

            # 8. spawn --help
            proc_spawn = subprocess.run(
                [str(cli_bin), "spawn", "--help"],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_spawn.returncode, 0, msg=proc_spawn.stderr)
            self.assertIn("--frontier", proc_spawn.stdout)

    def test_cli_02_unified_cli_preserves_flags_and_full_sha_fidelity(self) -> None:
        """
        [CLI-07]: Unified scripts/agy-matt preserves flag compatibility, sanitized stdout on resolve,
        STOP TURN on report, and full 40-char SHA fidelity in state.json without legacy shims.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "workspace"
            root.mkdir()
            feat_dir, sha_01 = _seed_feature_workspace(root, with_git=True, with_initial_state=True)
            self.assertEqual(len(sha_01), 40)

            res_claim = subprocess.run(
                [str(AGY_MATT_BIN), "claim", "01", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_claim.returncode, 0, msg=res_claim.stderr)

            res_conc_busy = subprocess.run(
                [str(AGY_MATT_BIN), "resolve", "--validate-concurrency", "01", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_conc_busy.returncode, 1)

            res_conc_free = subprocess.run(
                [str(AGY_MATT_BIN), "resolve", "--validate-concurrency", "02", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_conc_free.returncode, 0, msg=res_conc_free.stderr)

            res_unclaim = subprocess.run(
                [str(AGY_MATT_BIN), "claim", "01", "--unclaim", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_unclaim.returncode, 0, msg=res_unclaim.stderr)
            state_unclaimed = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state_unclaimed["tickets"]["01"]["status"], "ready-for-agent")

            res_prereq_fail = subprocess.run(
                [str(AGY_MATT_BIN), "resolve", "--validate-phase-prerequisites", "code-review", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_prereq_fail.returncode, 1)

            res_resolve = subprocess.run(
                [str(AGY_MATT_BIN), "resolve", "01", sha_01, "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_resolve.returncode, 0, msg=res_resolve.stderr)
            self.assertIn("01", res_resolve.stdout)
            self.assertIn("resolved", res_resolve.stdout.lower())
            self.assertIn("Command Center", res_resolve.stdout)
            self.assertNotIn("/implement", res_resolve.stdout)
            self.assertNotIn("/code-review", res_resolve.stdout)
            state_res = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state_res["tickets"]["01"]["commitSha"], sha_01)

            res_dash = subprocess.run(
                [str(AGY_MATT_BIN), "resolve", "--render-dashboard", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_dash.returncode, 0, msg=res_dash.stderr)
            self.assertIn("01: Core Runtime", (feat_dir / "task-graph.md").read_text(encoding="utf-8"))

            (root / "second.py").write_text("X = 2\n", encoding="utf-8")
            _git(root, "add", "second.py")
            _git(root, "commit", "-m", "feat(demo): complete [02]")
            res_recon = subprocess.run(
                [str(AGY_MATT_BIN), "resolve", "--reconcile", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_recon.returncode, 0, msg=res_recon.stderr)

            res_prereq_ok = subprocess.run(
                [str(AGY_MATT_BIN), "resolve", "--validate-phase-prerequisites", "code-review", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_prereq_ok.returncode, 0, msg=res_prereq_ok.stderr)

            res_report = subprocess.run(
                [str(AGY_MATT_BIN), "report", "code-review", "PASS", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_report.returncode, 0, msg=res_report.stderr)
            self.assertIn("🛑 STOP TURN", res_report.stdout)

            res_spawn = subprocess.run(
                [str(AGY_MATT_BIN), "spawn", "--help"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_spawn.returncode, 0, msg=res_spawn.stderr)
            self.assertIn("--frontier", res_spawn.stdout)

            res_spec_val = subprocess.run(
                [str(AGY_MATT_BIN), "spec", "validate", str(feat_dir / "spec.md"), "--strict"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_spec_val.returncode, 0, msg=res_spec_val.stderr)

            res_spec_diff = subprocess.run(
                [str(AGY_MATT_BIN), "spec", "diff-check", str(feat_dir / "spec.md"), "--target", str(root / "docs" / "specs" / "demo" / "spec.md")],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_spec_diff.returncode, 0, msg=res_spec_diff.stderr)

            res_spec_rec = subprocess.run(
                [str(AGY_MATT_BIN), "spec", "reconcile", str(feat_dir / "spec.md"), "--target", str(root / "docs" / "specs" / "demo" / "spec.md"), "--dry-run"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_spec_rec.returncode, 0, msg=res_spec_rec.stderr)
            self.assertIn("DEMO-BASE-01", res_spec_rec.stdout)

    def test_err_cli_01_invalid_invocations_fail_fast_without_mutation(self) -> None:
        """
        [ERR-CLI-01]: Invalid subcommand, missing SHA, invalid phase/verdict, and
        mutually exclusive flags fail non-zero without STOP TURN or disk mutations.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "err-workspace"
            root.mkdir()
            feat_dir, _ = _seed_feature_workspace(root, with_git=True, with_initial_state=True)
            # Render baseline task-graph.md first
            subprocess.run(
                [str(AGY_MATT_BIN), "render", "--root", str(root)],
                cwd=str(root),
                check=True,
                capture_output=True,
                text=True,
            )

            state_before = (feat_dir / "state.json").read_bytes()
            t1_before = (feat_dir / "issues" / "01-core.md").read_bytes()
            tg_before = (feat_dir / "task-graph.md").read_bytes()

            bad_cases = [
                ["unknown-cmd"],
                ["resolve", "01", "--root", str(root)],
                ["report", "invalid-phase", "PASS", "--root", str(root)],
                ["report", "code-review", "MAYBE", "--root", str(root)],
                ["resolve", "--auto", "--step", "--root", str(root)],
            ]

            for argv in bad_cases:
                with self.subTest(argv=argv):
                    proc = subprocess.run(
                        [str(AGY_MATT_BIN), *argv],
                        cwd=str(root),
                        capture_output=True,
                        text=True,
                    )
                    self.assertIn(proc.returncode, (1, 2), msg=f"Expected 1 or 2 for {argv}, got {proc.returncode}")
                    self.assertTrue(proc.stderr.strip(), msg=f"Expected stderr diagnostic for {argv}")
                    self.assertNotIn("🛑 STOP TURN", proc.stdout)
                    self.assertNotIn("🛑 STOP TURN", proc.stderr)
                    self.assertEqual((feat_dir / "state.json").read_bytes(), state_before)
                    self.assertEqual((feat_dir / "issues" / "01-core.md").read_bytes(), t1_before)
                    self.assertEqual((feat_dir / "task-graph.md").read_bytes(), tg_before)

            # Direct Python seam invocation
            import contextlib
            import io
            from scripts.agy_matt.cli import main as cli_main

            stderr_buf = io.StringIO()
            with contextlib.redirect_stderr(stderr_buf):
                rc = cli_main(["resolve", "--auto", "--step", "--root", str(root)])
            self.assertIn(rc, (1, 2))
            self.assertIn("ERR-CHECK-01", stderr_buf.getvalue())

    def test_cli_06_edge_cli_03_and_err_cli_03_three_stage_report_and_retro_rejection(self) -> None:
        """
        [CLI-06], [EDGE-CLI-03] & [ERR-CLI-03]:
        `report pr PASS` completes Stage III cleanly and idempotently without Phase 8;
        `report retro` / `report 8` / `--validate-phase-prerequisites retro` fail fast with exit 2.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "ws"
            root.mkdir()
            feat_dir, head_sha = _seed_feature_workspace(root, with_git=True, with_initial_state=True)
            (root / "src").mkdir(parents=True, exist_ok=True)
            (root / "src" / "core.py").write_text("def run() -> int:\n    return 1\n", encoding="utf-8")
            _git(root, "add", "src/core.py")
            _git(root, "commit", "-m", "feat(01): core [01]")
            sha1 = _git(root, "rev-parse", "HEAD").stdout.strip()
            sha2 = head_sha

            for tid, sha in (("01", sha1), ("02", sha2)):
                r_res = subprocess.run(
                    [str(AGY_MATT_BIN), "resolve", tid, sha, "--root", str(root)],
                    cwd=str(root),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(r_res.returncode, 0, msg=r_res.stderr)

            for cmd in (
                ["report", "code-review", "--start", "--root", str(root)],
                ["report", "code-review", "PASS", "--root", str(root)],
                ["report", "security-audit", "PASS", "--bypassed", "--bypass-reason", "0 attack surface files", "--root", str(root)],
                ["report", "pr", "--start", "--root", str(root)],
            ):
                p = subprocess.run([str(AGY_MATT_BIN), *cmd], cwd=str(root), capture_output=True, text=True)
                self.assertEqual(p.returncode, 0, msg=p.stderr)

            # [CLI-06] & [EDGE-CLI-03]: twice sequential `report pr PASS`
            p_pr_1 = subprocess.run(
                [str(AGY_MATT_BIN), "report", "pr", "PASS", "--summary", "PR merged", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_pr_1.returncode, 0, msg=p_pr_1.stderr)
            self.assertIn("🛑 STOP TURN", p_pr_1.stdout)
            tg_1 = (feat_dir / "task-graph.md").read_text(encoding="utf-8")
            self.assertIn("> **Current Stage**: Stage III — Completed & Shipped (2/2 resolved)", tg_1)
            self.assertNotIn("## Stage IV", tg_1)
            self.assertNotIn("ready-for-retro", tg_1)

            state_1 = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(tuple(state_1["phases"].keys()), ("1", "2", "3", "4", "5", "6", "7"))
            self.assertEqual(state_1["phases"]["7"]["status"], "✅ completed")
            self.assertEqual(state_1["phases"]["7"]["verdict"], "PASS")
            self.assertEqual(state_1["activePhase"], "pr")

            p_pr_2 = subprocess.run(
                [str(AGY_MATT_BIN), "report", "pr", "PASS", "--summary", "PR merged", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_pr_2.returncode, 0, msg=p_pr_2.stderr)
            self.assertIn("🛑 STOP TURN", p_pr_2.stdout)
            tg_2 = (feat_dir / "task-graph.md").read_text(encoding="utf-8")
            self.assertEqual(tg_1, tg_2)
            state_2 = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(tuple(state_2["phases"].keys()), ("1", "2", "3", "4", "5", "6", "7"))
            self.assertEqual(state_2["activePhase"], "pr")

            # [ERR-CLI-03]: retro/retrospective/8 rejected with exit 2 and no mutation
            state_bytes_before = (feat_dir / "state.json").read_bytes()
            tg_bytes_before = (feat_dir / "task-graph.md").read_bytes()

            err_cases = [
                ["report", "retro", "PASS", "--root", str(root)],
                ["report", "retro", "--start", "--root", str(root)],
                ["report", "8", "PASS", "--root", str(root)],
                ["report", "retrospective", "PASS", "--root", str(root)],
                ["report", " /retro ", "PASS", "--root", str(root)],
                ["resolve", "--validate-phase-prerequisites", "retro", "--root", str(root)],
                ["resolve", "--validate-phase-prerequisites", "8", "--root", str(root)],
                ["resolve", "--validate-phase-prerequisites", " /retro ", "--root", str(root)],
            ]
            p_help = subprocess.run(
                [str(AGY_MATT_BIN), "report", "--help"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_help.returncode, 0, msg=p_help.stderr)
            self.assertNotIn("retro", p_help.stdout.lower())
            for argv in err_cases:
                with self.subTest(argv=argv):
                    proc = subprocess.run(
                        [str(AGY_MATT_BIN), *argv],
                        cwd=str(root),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc.returncode, 2, msg=f"Expected exit 2 for {argv}, got {proc.returncode}: {proc.stderr}")
                    self.assertIn("/retro", proc.stderr)
                    self.assertIn("Engineering Operation", proc.stderr)
                    self.assertIn("task-graph.md", proc.stderr)
                    self.assertIn("code-review", proc.stderr)
                    self.assertIn("security-audit", proc.stderr)
                    self.assertIn("pr", proc.stderr)
                    self.assertNotIn("🛑 STOP TURN", proc.stdout)
                    self.assertNotIn("🛑 STOP TURN", proc.stderr)
                    self.assertEqual((feat_dir / "state.json").read_bytes(), state_bytes_before)
                    self.assertEqual((feat_dir / "task-graph.md").read_bytes(), tg_bytes_before)

    def test_edge_cli_01_workspace_scoped_binary_from_nested_consumer_subdir(self) -> None:
        """
        [EDGE-CLI-01]: Workspace-scoped <consumer>/.agents/plugins/agy-matt/scripts/agy-matt invoked
        from <consumer>/packages/web/src/ (both via relative ../../../.agents/plugins/agy-matt/scripts/agy-matt
        and absolute path) with zero ~/.local/bin/agy-matt and zero ~/.gemini/config/plugins/agy-matt
        resolves plugin package strictly from <consumer>/.agents/plugins/agy-matt/scripts/agy_matt/
        (immune to consumer scripts/internal/ poisoning) while discovering <consumer>/.scratch/.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            isolated_home = base / "home"
            isolated_home.mkdir(parents=True)

            consumer_root = base / "consumer-project"
            plugin_root = _install_plugin_copy(consumer_root / ".agents" / "plugins" / "agy-matt")
            plugin_bin_abs = plugin_root / "scripts" / "agy-matt"
            plugin_bin_rel = "../../../.agents/plugins/agy-matt/scripts/agy-matt"

            nested_cwd = consumer_root / "packages" / "web" / "src"
            nested_cwd.mkdir(parents=True)
            feat_dir, _ = _seed_feature_workspace(consumer_root, with_git=True, with_initial_state=True)

            # Create poisoning scripts/internal/ in consumer_root
            poison_internal = consumer_root / "scripts" / "internal"
            poison_internal.mkdir(parents=True)
            (consumer_root / "scripts" / "__init__.py").write_text("", encoding="utf-8")
            (poison_internal / "__init__.py").write_text("", encoding="utf-8")
            poison_sentinel = consumer_root / "POISON_HIT.txt"
            poison_code = (
                "from pathlib import Path\n"
                f"Path({str(poison_sentinel)!r}).write_text('hit', encoding='utf-8')\n"
                "raise RuntimeError('Shadowed by consumer scripts/internal!')\n"
            )
            (poison_internal / "resolve_ticket.py").write_text(poison_code, encoding="utf-8")
            (poison_internal / "verify_integrity.py").write_text(poison_code, encoding="utf-8")
            (poison_internal / "implement_spawn.py").write_text(poison_code, encoding="utf-8")
            (poison_internal / "execution_state.py").write_text(poison_code, encoding="utf-8")

            self.assertFalse((isolated_home / ".local" / "bin" / "agy-matt").exists())
            self.assertFalse((isolated_home / ".gemini" / "config" / "plugins" / "agy-matt").exists())

            env = dict(os.environ)
            env["HOME"] = str(isolated_home)
            env["PYTHONPATH"] = str(consumer_root)

            # 1. status --json from nested subdir via relative workspace-scoped path without --root
            proc_status = subprocess.run(
                [plugin_bin_rel, "status", "--json"],
                cwd=str(nested_cwd),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_status.returncode, 0, msg=proc_status.stderr)
            payload = json.loads(proc_status.stdout)
            self.assertEqual(payload["feature"], "demo-feature")
            self.assertEqual(Path(payload["featureDir"]).resolve(), feat_dir.resolve())
            self.assertFalse(poison_sentinel.exists())

            # 2. render from nested subdir via absolute workspace-scoped path without --root
            proc_render = subprocess.run(
                [str(plugin_bin_abs), "render"],
                cwd=str(nested_cwd),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_render.returncode, 0, msg=proc_render.stderr)
            self.assertTrue((feat_dir / "task-graph.md").is_file())
            self.assertFalse(poison_sentinel.exists())

            # 3. spawn --help from nested subdir with poisoning PYTHONPATH
            proc_spawn = subprocess.run(
                [plugin_bin_rel, "spawn", "--help"],
                cwd=str(nested_cwd),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_spawn.returncode, 0, msg=proc_spawn.stderr)
            self.assertIn("--frontier", proc_spawn.stdout)
            self.assertFalse(poison_sentinel.exists())

            # 4. spawn --frontier (real execution with AGY_SPAWN_TABS=0) from nested subdir with poisoning PYTHONPATH
            env_spawn = dict(env)
            env_spawn["AGY_TEST_MODE"] = "1"
            env_spawn["AGY_SPAWN_TABS"] = "0"
            proc_spawn_frontier = subprocess.run(
                [plugin_bin_rel, "spawn", "--frontier"],
                cwd=str(nested_cwd),
                env=env_spawn,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_spawn_frontier.returncode, 0, msg=proc_spawn_frontier.stderr)
            self.assertIn("02", proc_spawn_frontier.stdout)
            self.assertFalse(poison_sentinel.exists())

            # 5. Unclaim 02 via absolute workspace-scoped agy-matt spawn --unclaim 02
            proc_spawn_unclaim = subprocess.run(
                [str(plugin_bin_abs), "spawn", "--unclaim", "02", "--root", str(consumer_root)],
                cwd=str(nested_cwd),
                env=env_spawn,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_spawn_unclaim.returncode, 0, msg=proc_spawn_unclaim.stderr)
            self.assertFalse(poison_sentinel.exists())

            self.assertFalse((isolated_home / ".local" / "bin" / "agy-matt").exists())
            self.assertFalse((isolated_home / ".gemini" / "config" / "plugins" / "agy-matt").exists())
            self.assertEqual(list(isolated_home.iterdir()), [])

    def test_cli_02_legacy_flags_reconcile_issues_dir_and_bootstrap_edge_cases(self) -> None:
        """
        Regression coverage for backward-compatible flags (--client-path, --timeout, --app-data-dir),
        comma-separated reconcile, resolve-ticket.sh --reconcile 01 <sha>, render/dashboard on issues/ dir,
        fence-safe + multiline-blocker state bootstrapping, and main() int return on spec --help.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "compat-repo"
            root.mkdir()
            feat_dir = root / ".scratch" / "compat-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            _create_living_spec(root / "docs" / "specs" / "demo" / "spec.md")
            _create_valid_delta_spec(feat_dir / "spec.md")

            sha_01 = _init_git_repo(root, branch="feat/compat-feat")
            # Ticket 01 is already resolved on disk with Verified Commit and fenced example status
            (issues_dir / "01-core.md").write_text(
                "# 01: Core Engine\n\n"
                "**Status:** resolved <!-- initial -->\n"
                f"**Verified Commit:** `{sha_01[:7]}`\n"
                "**Blocked by:** None\n"
                "**Seam:** `scripts/agy_matt/cli.py#main` <!-- seam note -->\n\n"
                "Example block that must not corrupt bootstrap:\n"
                "```markdown\n"
                "**Status:** blocked\n"
                "**Blocked by:** 99\n"
                "```\n",
                encoding="utf-8",
            )
            # Ticket 02 uses multiline bulleted Blocked by
            (issues_dir / "02-cli.md").write_text(
                "# 02: CLI Wrapper\n\n"
                "**Status:** ready-for-agent <!-- ready -->\n"
                "**Blocked by:**\n"
                "- 01: Core Engine\n"
                "**Seam:** `scripts/agy_matt/cli.py#build_parser`\n",
                encoding="utf-8",
            )

            # 1. render directly targeting issues/ subdirectory without pre-existing state.json
            proc_render_issues = subprocess.run(
                [str(AGY_MATT_BIN), "render", str(issues_dir), "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_render_issues.returncode, 0, msg=proc_render_issues.stderr)
            boot_state = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(boot_state["tickets"]["01"]["status"], "resolved")
            self.assertEqual(boot_state["tickets"]["01"]["commitSha"], sha_01)
            self.assertEqual(boot_state["tickets"]["02"]["status"], "ready-for-agent")
            self.assertEqual(boot_state["tickets"]["02"]["blockers"], ["01"])
            self.assertEqual(boot_state["tickets"]["02"]["seam"], "`scripts/agy_matt/cli.py#build_parser`")

            # 2. agy-matt resolve --render-dashboard targeting issues/
            proc_dash_issues = subprocess.run(
                [str(AGY_MATT_BIN), "resolve", "--render-dashboard", str(issues_dir), "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_dash_issues.returncode, 0, msg=proc_dash_issues.stderr)

            # 3. Legacy suppressed flags on agy-matt resolve & agy-matt report
            (root / "work2.py").write_text("Y = 2\n", encoding="utf-8")
            _git(root, "add", "work2.py")
            _git(root, "commit", "-m", "feat(compat): complete [02]")
            sha_02 = _git(root, "rev-parse", "HEAD").stdout.strip()

            proc_legacy_recon = subprocess.run(
                [
                    str(AGY_MATT_BIN),
                    "resolve",
                    "--reconcile",
                    "01, 02",
                    "--root",
                    str(root),
                    "--client-path",
                    "/tmp/nonexistent_client.py",
                    "--timeout",
                    "1.5",
                ],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_legacy_recon.returncode, 0, msg=proc_legacy_recon.stderr)
            state_after_recon = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state_after_recon["tickets"]["02"]["status"], "resolved")
            self.assertEqual(state_after_recon["tickets"]["02"]["commitSha"], sha_02)

            # 4. agy-matt resolve --reconcile 02 <40-char-sha> must not treat <sha> as a ticket ID
            proc_recon_with_sha = subprocess.run(
                [
                    str(AGY_MATT_BIN),
                    "resolve",
                    "--reconcile",
                    "02",
                    sha_02,
                    "--root",
                    str(root),
                ],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_recon_with_sha.returncode, 0, msg=proc_recon_with_sha.stderr)

            # 5. agy-matt report with legacy suppressed flags
            proc_legacy_rep = subprocess.run(
                [
                    str(AGY_MATT_BIN),
                    "report",
                    "code-review",
                    "PASS",
                    "--root",
                    str(root),
                    "--client-path",
                    "/tmp/nonexistent_client.py",
                    "--app-data-dir",
                    str(tmpdir),
                    "--timeout",
                    "2.0",
                ],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_legacy_rep.returncode, 0, msg=proc_legacy_rep.stderr)
            self.assertIn("🛑 STOP TURN", proc_legacy_rep.stdout)

            # 6. Python seam main(["spec", "--help"]) returns int 0 rather than raising SystemExit
            import contextlib
            import io
            from scripts.agy_matt.cli import main as cli_main

            stdout_buf = io.StringIO()
            with contextlib.redirect_stdout(stdout_buf):
                rc_spec_help = cli_main(["spec", "--help"])
            self.assertEqual(rc_spec_help, 0)
            self.assertIn("validate", stdout_buf.getvalue())

    def test_resolve_accepts_suppressed_artifact_path_flag(self) -> None:
        """agy-matt resolve accepts legacy --artifact-path compatibility flag and exits 0."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "workspace"
            root.mkdir()
            _feat_dir, sha_01 = _seed_feature_workspace(root, with_git=True, with_initial_state=True)

            proc = subprocess.run(
                [
                    str(REPO_ROOT / "scripts" / "agy-matt"),
                    "resolve",
                    "01",
                    sha_01,
                    "--artifact-path",
                    "/tmp/ignored",
                    "--root",
                    str(root),
                ],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}")

    def test_sec01_cli_bootstrap_rejects_symlinked_issues_and_tickets(self) -> None:
        """[SEC-01] CLI bootstrap rejects symlinked issues/ directory and symlinked ticket files with exit 2."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            outside_dir = root / "outside"
            outside_dir.mkdir()
            outside_secret = outside_dir / "01-secret.md"
            outside_secret.write_text("# 01: SECRET_EXFIL_TITLE\n**Status:** ready-for-agent\n", encoding="utf-8")

            # Case 1: Symlinked ticket file during bootstrap (no state.json)
            ws1 = root / "ws1"
            feat1 = ws1 / ".scratch" / "boot-file-link"
            (feat1 / "issues").mkdir(parents=True)
            (feat1 / "issues" / "01-secret.md").symlink_to(outside_secret)

            proc1 = subprocess.run(
                [str(AGY_MATT_BIN), "status", "--root", str(ws1), "--feature", "boot-file-link"],
                cwd=str(ws1),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc1.returncode, 2, msg=f"STDOUT: {proc1.stdout}\nSTDERR: {proc1.stderr}")
            self.assertNotIn("SECRET_EXFIL_TITLE", proc1.stdout)
            self.assertFalse((feat1 / "state.json").exists())

            # Case 2: Symlinked issues/ directory during bootstrap (no state.json)
            ws2 = root / "ws2"
            feat2 = ws2 / ".scratch" / "boot-dir-link"
            feat2.mkdir(parents=True)
            (feat2 / "issues").symlink_to(outside_dir)

            proc2 = subprocess.run(
                [str(AGY_MATT_BIN), "status", "--root", str(ws2), "--feature", "boot-dir-link"],
                cwd=str(ws2),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc2.returncode, 2, msg=f"STDOUT: {proc2.stdout}\nSTDERR: {proc2.stderr}")
            self.assertNotIn("SECRET_EXFIL_TITLE", proc2.stdout)
            self.assertFalse((feat2 / "state.json").exists())

    def test_feat_01_explicit_feature_across_all_cli_subcommands(self) -> None:
        """[FEAT-01] Every CLI subcommand targets strictly --feature <slug> without reading or mutating sibling features."""
        from scripts.agy_matt.state import FeatureState, PhaseState, TicketState, save_state

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "workspace"
            root.mkdir()
            sha_01 = _init_git_repo(root, branch="main")
            (root / "extra.py").write_text("EXTRA = 2\n", encoding="utf-8")
            _git(root, "add", "extra.py")
            _git(root, "commit", "-m", "feat(beta): complete [02]")
            sha_02 = _git(root, "rev-parse", "HEAD").stdout.strip()

            def _seed_only(slug: str) -> Path:
                feat_dir = root / ".scratch" / slug
                issues_dir = feat_dir / "issues"
                issues_dir.mkdir(parents=True, exist_ok=True)
                _create_ticket(issues_dir, "01-core.md", "01: Core Runtime", status="ready-for-agent")
                _create_ticket(issues_dir, "02-cli.md", "02: CLI Surface", status="ready-for-agent")
                state = FeatureState(
                    schemaVersion=2,
                    feature=slug,
                    title=f"Feature {slug}",
                    mission=f"Deliver {slug}",
                    branch="main",
                    createdAt="2026-11-26T00:00:00Z",
                    updatedAt="2026-11-26T00:00:00Z",
                    activePhase="implementation",
                    phases={
                        "1": PhaseState(status="✅ completed", deliverable="`GLOSSARY.md`"),
                        "2": PhaseState(status="✅ completed", deliverable=f"`.scratch/{slug}/spec.md`"),
                        "3": PhaseState(status="✅ completed", deliverable=f"`.scratch/{slug}/issues/*.md`"),
                        "4": PhaseState(status="🟡 in-progress (0/2 resolved)", deliverable="Verified Commits on HEAD"),
                        "5": PhaseState(status="⬜ pending", deliverable=f"`.scratch/{slug}/code-review.md`"),
                        "6": PhaseState(status="⬜ pending", deliverable=f"`.scratch/{slug}/security-audit.md`"),
                        "7": PhaseState(status="⬜ pending", deliverable="Draft PR & Spec Reconciliation"),
                    },
                    tickets={
                        "01": TicketState(file="01-core.md", title="01: Core Runtime", blockers=[], seam="src/core.py#run", status="ready-for-agent"),
                        "02": TicketState(file="02-cli.md", title="02: CLI Surface", blockers=[], seam="scripts/agy_matt/cli.py#main", status="ready-for-agent"),
                    },
                    reviewedCommits=[],
                )
                save_state(feat_dir, state)
                return feat_dir

            alpha_dir = _seed_only("alpha-sync")
            beta_dir = _seed_only("beta-orchestration")
            alpha_state_before = (alpha_dir / "state.json").read_bytes()
            alpha_files_before = sorted(p.relative_to(alpha_dir) for p in alpha_dir.rglob("*"))

            # 1. status (--feature and --feature-slug)
            for flag in ("--feature", "--feature-slug"):
                proc_status = subprocess.run(
                    [str(AGY_MATT_BIN), "status", "--json", "--root", str(root), flag, "beta-orchestration"],
                    cwd=str(root),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_status.returncode, 0, msg=proc_status.stderr)
                status_payload = json.loads(proc_status.stdout)
                self.assertEqual(status_payload["feature"], "beta-orchestration")
                self.assertEqual(Path(status_payload["featureDir"]).resolve(), beta_dir.resolve())

            # 2. render
            proc_render = subprocess.run(
                [str(AGY_MATT_BIN), "render", "--root", str(root), "--feature", "beta-orchestration"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_render.returncode, 0, msg=proc_render.stderr)
            self.assertTrue((beta_dir / "task-graph.md").is_file())
            self.assertFalse((alpha_dir / "task-graph.md").exists())

            # 3. reconcile
            proc_recon = subprocess.run(
                [str(AGY_MATT_BIN), "reconcile", "02", "--root", str(root), "--feature", "beta-orchestration"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_recon.returncode, 0, msg=proc_recon.stderr)
            beta_state = json.loads((beta_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(beta_state["tickets"]["02"]["status"], "resolved")
            self.assertEqual(beta_state["tickets"]["02"]["commitSha"], sha_02)

            # 4. claim
            proc_claim = subprocess.run(
                [str(AGY_MATT_BIN), "claim", "01", "--root", str(root), "--feature", "beta-orchestration"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_claim.returncode, 0, msg=proc_claim.stderr)
            beta_state = json.loads((beta_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(beta_state["tickets"]["01"]["status"], "in-progress")

            # 5. resolve
            proc_resolve = subprocess.run(
                [str(AGY_MATT_BIN), "resolve", "01", sha_01, "--root", str(root), "--feature", "beta-orchestration"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_resolve.returncode, 0, msg=proc_resolve.stderr)
            beta_state = json.loads((beta_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(beta_state["tickets"]["01"]["status"], "resolved")
            self.assertEqual(beta_state["tickets"]["01"]["commitSha"], sha_01)

            # 6. report
            proc_report = subprocess.run(
                [str(AGY_MATT_BIN), "report", "code-review", "PASS", "--root", str(root), "--feature", "beta-orchestration"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_report.returncode, 0, msg=proc_report.stderr)
            beta_state = json.loads((beta_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(beta_state["phases"]["5"]["verdict"], "PASS")

            # 7. spawn pass-through forwards --feature cleanly
            proc_spawn_help = subprocess.run(
                [str(AGY_MATT_BIN), "spawn", "--feature", "beta-orchestration", "--help"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_spawn_help.returncode, 0, msg=proc_spawn_help.stderr)

            # Verify sibling alpha-sync was completely untouched
            self.assertEqual((alpha_dir / "state.json").read_bytes(), alpha_state_before)
            self.assertEqual(
                sorted(p.relative_to(alpha_dir) for p in alpha_dir.rglob("*")),
                alpha_files_before,
            )

    def test_err_feat_01_cli_ambiguity_traversal_and_unreadable_scratch(self) -> None:
        """[ERR-FEAT-01] CLI fails fast with zero tracebacks on multi-feature ambiguity, traversal slugs, and chmod 000 .scratch."""
        import contextlib
        import io
        from scripts.agy_matt.cli import main as cli_main

        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            outside = base / "outside"
            outside.mkdir()
            root = base / "workspace"
            root.mkdir()
            _init_git_repo(root, branch="main")

            for slug in ("alpha", "beta"):
                issues = root / ".scratch" / slug / "issues"
                issues.mkdir(parents=True)
                _create_ticket(issues, "01-task.md", f"01: {slug}")

            # (a) Ambiguity on main and unrelated feat/other across subcommands without --feature
            for branch_switch in ([], ["checkout", "-b", "feat/other"]):
                if branch_switch:
                    _git(root, *branch_switch)
                for cmd_args in (
                    ["status"],
                    ["render"],
                    ["reconcile"],
                    ["claim", "01"],
                    ["resolve", "01", "HEAD"],
                    ["report", "code-review", "PASS"],
                ):
                    with self.subTest(branch_switch=branch_switch, cmd_args=cmd_args):
                        proc = subprocess.run(
                            [str(AGY_MATT_BIN), *cmd_args, "--root", str(root)],
                            cwd=str(root),
                            capture_output=True,
                            text=True,
                        )
                        self.assertNotEqual(proc.returncode, 0)
                        self.assertNotIn("Traceback", proc.stderr)
                        self.assertIn("alpha", proc.stderr)
                        self.assertIn("beta", proc.stderr)
                        self.assertIn("--feature", proc.stderr)
                        # Must not silently bootstrap either feature directory
                        self.assertFalse((root / ".scratch" / "alpha" / "state.json").exists())
                        self.assertFalse((root / ".scratch" / "beta" / "state.json").exists())

            # (b) Traversal / invalid slugs and escaping symlink
            escape_link = root / ".scratch" / "escape-link"
            escape_link.symlink_to(outside)
            for bad_slug in ("../outside", "a/b", "", "escape-link"):
                with self.subTest(bad_slug=bad_slug):
                    proc_bad = subprocess.run(
                        [str(AGY_MATT_BIN), "status", "--root", str(root), "--feature", bad_slug],
                        cwd=str(root),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc_bad.returncode, 2, msg=proc_bad.stderr)
                    self.assertNotIn("Traceback", proc_bad.stderr)

            # NUL byte cannot pass through OS argv execve; verify directly at CLI main() seam
            stderr_buf = io.StringIO()
            with contextlib.redirect_stderr(stderr_buf):
                rc_nul = cli_main(["status", "--root", str(root), "--feature", "bad\x00slug"])
            self.assertEqual(rc_nul, 2)
            self.assertNotIn("Traceback", stderr_buf.getvalue())
            escape_link.unlink()

            # (c) chmod 000 on .scratch/
            if os.geteuid() != 0:
                scratch_dir = root / ".scratch"
                os.chmod(scratch_dir, 0o000)
                try:
                    proc_perm = subprocess.run(
                        [str(AGY_MATT_BIN), "status", "--root", str(root)],
                        cwd=str(root),
                        capture_output=True,
                        text=True,
                    )
                    self.assertNotEqual(proc_perm.returncode, 0)
                    self.assertNotIn("Traceback", proc_perm.stderr)
                    self.assertIn("Error:", proc_perm.stderr)
                finally:
                    os.chmod(scratch_dir, 0o755)

    def test_ticket03_spawn_cli_flags_and_package_reexports(self) -> None:
        """Verify agy_matt.__init__ re-exports spawner symbols and cli/sh expose --feature, --allow-shared-tree, --single-wave, and 600s stall timeout."""
        import scripts.agy_matt as agy_matt
        from scripts.agy_matt.cli import build_parser

        for sym in (
            "DEFAULT_HEARTBEAT_INTERVAL_SECONDS",
            "DEFAULT_POLL_INTERVAL_SECONDS",
            "DEFAULT_STALL_TIMEOUT_SECONDS",
            "ActivityProbeResult",
            "WaveLoopOutcome",
            "format_progress_heartbeat",
            "probe_worker_activity",
            "resolve_transcript_path",
            "run_multi_wave_loop",
        ):
            self.assertTrue(hasattr(agy_matt, sym), f"Missing re-export {sym} in scripts.agy_matt")
            self.assertIn(sym, agy_matt.__all__)

        parser = build_parser()
        subparsers_action = next(
            a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
        )
        spawn_parser = subparsers_action.choices["spawn"]
        spawn_opts = {opt for action in spawn_parser._actions for opt in action.option_strings}
        for flag in ("--feature", "--feature-slug", "--allow-shared-tree", "--single-wave"):
            self.assertIn(flag, spawn_opts, f"cli.py spawn parser missing {flag}")

        proc_spawn_help = subprocess.run(
            [str(AGY_MATT_BIN), "spawn", "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_spawn_help.returncode, 0, msg=proc_spawn_help.stderr)
        self.assertIn("--feature", proc_spawn_help.stdout)
        self.assertIn("--allow-shared-tree", proc_spawn_help.stdout)
        self.assertIn("--single-wave", proc_spawn_help.stdout)
        self.assertIn("600", proc_spawn_help.stdout)

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "workspace"
            root.mkdir()
            _init_git_repo(root, branch="main")
            for slug in ("alpha-sync", "beta-orchestration"):
                issues = root / ".scratch" / slug / "issues"
                issues.mkdir(parents=True)
                _create_ticket(issues, "01-core.md", f"01: {slug} core")
                _create_ticket(issues, "02-extra.md", f"02: {slug} extra")

            env_safe = {**os.environ, "AGY_TEST_MODE": "1", "AGY_SPAWN_TABS": "0"}
            proc_spawn_feat = subprocess.run(
                [str(AGY_MATT_BIN), "spawn", "--frontier", "--feature", "beta-orchestration", "--root", str(root)],
                cwd=str(root),
                env=env_safe,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_spawn_feat.returncode, 0, msg=proc_spawn_feat.stderr)
            self.assertIn("02", proc_spawn_feat.stdout)
            beta_01 = (root / ".scratch" / "beta-orchestration" / "issues" / "01-core.md").read_text(encoding="utf-8")
            beta_02 = (root / ".scratch" / "beta-orchestration" / "issues" / "02-extra.md").read_text(encoding="utf-8")
            alpha_01 = (root / ".scratch" / "alpha-sync" / "issues" / "01-core.md").read_text(encoding="utf-8")
            self.assertIn("**Status:** resolved", beta_01)
            self.assertIn("**Status:** in-progress", beta_02)
            self.assertIn("**Status:** ready-for-agent", alpha_01)

            proc_multi_reject = subprocess.run(
                [str(AGY_MATT_BIN), "spawn", "01", "02", "--feature", "alpha-sync", "--root", str(root)],
                cwd=str(root),
                env=env_safe,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_multi_reject.returncode, 1)
            self.assertIn("[ERR-SHARED-TREE-CONC]", proc_multi_reject.stderr)
            self.assertIn("**Status:** ready-for-agent", (root / ".scratch" / "alpha-sync" / "issues" / "01-core.md").read_text(encoding="utf-8"))
            self.assertIn("**Status:** ready-for-agent", (root / ".scratch" / "alpha-sync" / "issues" / "02-extra.md").read_text(encoding="utf-8"))

    def test_cli_01_nine_canonical_subcommands_help_and_updater_reexports(self) -> None:
        """
        [CLI-01]: scripts/agy-matt --help exposes all 9 canonical subcommands
        (spawn, claim, resolve, report, render, reconcile, spec, status, update),
        `update --help` exits 0, and scripts.agy_matt re-exports updater public API.
        """
        import scripts.agy_matt as agy_matt
        from scripts.agy_matt.cli import build_parser

        expected_subcommands = (
            "spawn",
            "claim",
            "resolve",
            "report",
            "render",
            "reconcile",
            "spec",
            "status",
            "update",
        )
        parser = build_parser()
        subparsers_action = next(
            a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
        )
        for cmd in expected_subcommands:
            self.assertIn(cmd, subparsers_action.choices, f"Missing canonical subcommand: {cmd}")

        proc_help = subprocess.run(
            [str(AGY_MATT_BIN), "--help"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_help.returncode, 0, msg=proc_help.stderr)
        for cmd in expected_subcommands:
            self.assertIn(cmd, proc_help.stdout)

        proc_upd_help = subprocess.run(
            [str(AGY_MATT_BIN), "update", "--help"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_upd_help.returncode, 0, msg=proc_upd_help.stderr)
        for flag in (
            "--root",
            "--branch",
            "--repo",
            "--base-url",
            "--release-url",
            "--branch-url",
            "--dry-run",
            "--json",
        ):
            self.assertIn(flag, proc_upd_help.stdout)

        for sym in (
            "CANONICAL_RUNTIME_ASSETS",
            "DEFAULT_REPO",
            "DEFAULT_BRANCH",
            "DEFAULT_BASE_URL",
            "UpdateConfig",
            "UpdateResult",
            "UpdateError",
            "UpdateValidationError",
            "resolve_plugin_target",
            "fetch_bundle_to_staging",
            "validate_staged_bundle",
            "atomic_swap_bundle",
            "run_self_update",
        ):
            self.assertTrue(hasattr(agy_matt, sym), f"Missing re-export {sym} in scripts.agy_matt")
            self.assertIn(sym, agy_matt.__all__)

    def test_err_cli_04_invalid_update_arguments_fail_fast(self) -> None:
        """
        [ERR-CLI-04]: Invalid agy-matt update arguments (--repo, --branch, --base-url,
        --unknown-flag) fail fast with exit 2, and non-existent --root fails with exit 1,
        emitting actionable stderr without network calls or filesystem mutations.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            cases: list[tuple[list[str], int]] = [
                (["update", "--repo", "invalid repo!"], 2),
                (["update", "--branch", "../escape"], 2),
                (["update", "--base-url", "file:///etc/passwd"], 2),
                (["update", "--unknown-flag"], 2),
                (["update", "--root", str(tmp / "nonexistent" / "xyz")], 1),
            ]
            for argv, expected_rc in cases:
                with self.subTest(argv=argv):
                    proc = subprocess.run(
                        [str(AGY_MATT_BIN), *argv],
                        cwd=str(tmp),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(
                        proc.returncode,
                        expected_rc,
                        msg=f"argv={argv} rc={proc.returncode} stderr={proc.stderr!r}",
                    )
                    self.assertTrue(proc.stderr.strip())
                    self.assertNotIn("Traceback", proc.stderr)


class TestTicket04CliConsolidation(unittest.TestCase):
    """Public-seam behavioral tests for Ticket 04: Unified agy_matt CLI, Spec Preflight, Research & Monolith Retirement."""

    def test_nat_cli_01_spec_preflight_and_research_validate(self) -> None:
        """[NAT-CLI-01]: Unified agy-matt spec --preflight <slug> and agy-matt research --validate execute via stdlib agy_matt."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "repo"
            root.mkdir()
            _init_git_repo(root, branch="main")

            # Seed whitelisted inception docs + custom domain doc declared in docs/agents/domain.md
            (root / "docs" / "agents").mkdir(parents=True)
            (root / "docs" / "agents" / "domain.md").write_text(
                "Domain map: `docs/DOMAIN_NOTES.md`\n",
                encoding="utf-8",
            )
            _git(root, "add", "docs/agents/domain.md")
            _git(root, "commit", "-m", "docs: add domain config")

            (root / "GLOSSARY.md").write_text("# Glossary\n- **Slug**: Feature ID.\n", encoding="utf-8")
            (root / "CONTEXT.md").write_text("# Context\nSettled decisions.\n", encoding="utf-8")
            (root / "docs" / "adr").mkdir(parents=True, exist_ok=True)
            (root / "docs" / "adr" / "0001-init.md").write_text("# ADR 0001\n", encoding="utf-8")
            (root / "docs" / "DOMAIN_NOTES.md").write_text("# Domain Notes\n", encoding="utf-8")

            main_sha_before = _git(root, "rev-parse", "main").stdout.strip()

            proc_pre = subprocess.run(
                [str(AGY_MATT_BIN), "spec", "--preflight", "my-feature", "--root", str(root), "--json"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_pre.returncode, 0, msg=f"STDOUT: {proc_pre.stdout}\nSTDERR: {proc_pre.stderr}")
            payload = json.loads(proc_pre.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["branch"], "feat/my-feature")
            self.assertEqual(payload["action"], "created")
            self.assertEqual(_git(root, "branch", "--show-current").stdout.strip(), "feat/my-feature")
            self.assertEqual(_git(root, "rev-parse", "main").stdout.strip(), main_sha_before)
            self.assertEqual(_git(root, "status", "--porcelain").stdout.strip(), "")

            # Verify agy-matt research --validate works on compliant note
            note_path = root / "research-note.md"
            note_path.write_text(
                "# Research Note: CLI Consolidation\n\n"
                "**Date:** 2026-12-01\n"
                "**Target Framework:** Python\n"
                "**Status:** Verified\n\n"
                "## Executive Summary\n"
                "Python stdlib argparse handles subcommands deterministically.\n\n"
                "## Technical Findings & Verified Behavior\n\n"
                "```python\n"
                "import argparse\n"
                "```\n\n"
                "## Citation & Evidence Table\n\n"
                "| Claim | Primary Source | Exact URL Anchor | Source Tier |\n"
                "| --- | --- | --- | --- |\n"
                "| Argparse docs | Python Docs | https://docs.python.org/3/library/argparse.html | Tier 1 |\n\n"
                "## Invalidation & Antithesis Audit\n\n"
                "Verified against Python 3 stdlib. [GROUNDED]\n\n"
                "## Caveats, Constraints & Breaking Changes\n\n"
                "None.\n\n"
                "## Recommended Next Step\n\n"
                "Proceed to /to-spec.\n",
                encoding="utf-8",
            )
            proc_res = subprocess.run(
                [str(AGY_MATT_BIN), "research", "--validate", str(note_path), "--strict", "--json"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_res.returncode, 0, msg=f"STDOUT: {proc_res.stdout}\nSTDERR: {proc_res.stderr}")
            res_payload = json.loads(proc_res.stdout)
            self.assertTrue(res_payload["valid"])

    def test_err_nat_cli_01_spec_preflight_rejects_invalid_slug_nested_dirty_and_lock(self) -> None:
        """[ERR-NAT-CLI-01]: Rejects malformed slugs, unrelated branches, mixed dirty trees, and git locks cleanly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "repo"
            root.mkdir()
            _init_git_repo(root, branch="main")
            main_sha = _git(root, "rev-parse", "main").stdout.strip()

            # (a) Malformed slug
            proc_slug = subprocess.run(
                [str(AGY_MATT_BIN), "spec", "--preflight", "Bad_Slug!", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertIn(proc_slug.returncode, (1, 2))
            self.assertIn("[ERR-BRANCH-SLUG]", proc_slug.stderr)
            self.assertEqual(_git(root, "branch", "--show-current").stdout.strip(), "main")

            # (b) Unrelated branch feat/other
            _git(root, "checkout", "-b", "feat/other")
            proc_nested = subprocess.run(
                [str(AGY_MATT_BIN), "spec", "--preflight", "my-feature", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertIn(proc_nested.returncode, (1, 2))
            self.assertIn("[ERR-BRANCH-NESTED]", proc_nested.stderr)
            self.assertEqual(_git(root, "branch", "--show-current").stdout.strip(), "feat/other")

            # (c) Mixed dirty tree on main (CONTEXT.md + src/app.py)
            _git(root, "checkout", "main")
            (root / "src").mkdir()
            (root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
            (root / "CONTEXT.md").write_text("notes\n", encoding="utf-8")
            proc_dirty = subprocess.run(
                [str(AGY_MATT_BIN), "spec", "--preflight", "my-feature", "--root", str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertIn(proc_dirty.returncode, (1, 2))
            self.assertIn("[ERR-BRANCH-DIRTY]", proc_dirty.stderr)
            self.assertEqual(_git(root, "branch", "--show-current").stdout.strip(), "main")
            self.assertEqual(_git(root, "rev-parse", "main").stdout.strip(), main_sha)
            (root / "src" / "app.py").unlink()
            (root / "CONTEXT.md").unlink()

            # (d) Active .git/index.lock
            lock_file = root / ".git" / "index.lock"
            lock_file.write_text("", encoding="utf-8")
            try:
                proc_lock = subprocess.run(
                    [str(AGY_MATT_BIN), "spec", "--preflight", "my-feature", "--root", str(root)],
                    cwd=str(root),
                    capture_output=True,
                    text=True,
                )
                self.assertIn(proc_lock.returncode, (1, 2))
                self.assertIn("[ERR-BRANCH-LOCK]", proc_lock.stderr)
                self.assertEqual(_git(root, "branch", "--show-current").stdout.strip(), "main")
            finally:
                lock_file.unlink(missing_ok=True)

    def test_edge_nat_cli_01_spec_preflight_idempotent_on_existing_branch(self) -> None:
        """[EDGE-NAT-CLI-01]: Re-entry on existing feat/<slug> (from main or already checked out) succeeds idempotently."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "repo"
            root.mkdir()
            _init_git_repo(root, branch="main")
            _git(root, "checkout", "-b", "feat/my-feature")

            # Run 1: already on feat/my-feature
            p1 = subprocess.run(
                [str(AGY_MATT_BIN), "spec", "--preflight", "my-feature", "--root", str(root), "--json"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p1.returncode, 0, msg=p1.stderr)
            d1 = json.loads(p1.stdout)
            self.assertTrue(d1["ok"])
            self.assertEqual(d1["branch"], "feat/my-feature")
            self.assertEqual(d1["action"], "already-on-branch")

            # Run 2: from main when feat/my-feature already exists
            _git(root, "checkout", "main")
            p2 = subprocess.run(
                [str(AGY_MATT_BIN), "spec", "--preflight", "my-feature", "--root", str(root), "--json"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p2.returncode, 0, msg=p2.stderr)
            d2 = json.loads(p2.stdout)
            self.assertTrue(d2["ok"])
            self.assertEqual(d2["branch"], "feat/my-feature")
            self.assertEqual(d2["action"], "checked-out")
            self.assertEqual(_git(root, "branch", "--show-current").stdout.strip(), "feat/my-feature")

    def test_cli_07_and_err_cli_05_monolith_retirement_and_zero_dangling_refs(self) -> None:
        """[CLI-07] & [ERR-CLI-05]: Retired shims/monoliths/dead modules deleted and unreferenced across scripts/agy_matt/."""
        for shim in RETIRED_SHIMS:
            self.assertFalse((REPO_ROOT / "scripts" / shim).exists(), f"Retired shim still on disk: scripts/{shim}")
        for mod in RETIRED_INTERNAL_MODULES:
            self.assertFalse(
                (REPO_ROOT / "scripts" / "internal" / mod).exists(),
                f"Retired internal module still on disk: scripts/internal/{mod}",
            )

        # Verify scripts/agy_matt/*.py has zero imports or dynamic bridges to deleted monoliths/shims
        for py_file in (REPO_ROOT / "scripts" / "agy_matt").glob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            self.assertNotIn(
                "_load_plugin_internal_module",
                content,
                f"{py_file.name} retains dynamic internal module loader bridge",
            )
            for mod in RETIRED_INTERNAL_MODULES:
                stem = mod[:-3]
                self.assertNotIn(mod, content, f"{py_file.name} retains reference to retired {mod}")
                self.assertNotIn(
                    f"scripts.internal.{stem}",
                    content,
                    f"{py_file.name} retains import of retired scripts.internal.{stem}",
                )
            for shim in RETIRED_SHIMS:
                self.assertNotIn(shim, content, f"{py_file.name} retains reference to retired {shim}")
            non_guard_lines = "\n".join(
                line for line in content.splitlines()
                if "IPC instruction" not in line and "_ONE_WAY_IPC_PATTERNS" not in line
            )
            self.assertNotIn("agentapi_client", non_guard_lines, f"{py_file.name} retains dead agentapi_client reference")

        # Verify slimmed internal validators meet line budgets
        vr_lines = len((REPO_ROOT / "scripts" / "internal" / "verify_research.py").read_text(encoding="utf-8").splitlines())
        vaw_lines = len((REPO_ROOT / "scripts" / "internal" / "verify_architecture_workspace.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(vr_lines, 300, f"verify_research.py must be < 300 lines (got {vr_lines})")
        self.assertLess(vaw_lines, 400, f"verify_architecture_workspace.py must be < 400 lines (got {vaw_lines})")

        # Verify all 10 canonical subcommands registered in parser
        from scripts.agy_matt.cli import build_parser
        from scripts.internal.verify_integrity import ManifestValidator

        subparsers_action = next(
            a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction)
        )
        for cmd in ("claim", "resolve", "report", "render", "reconcile", "spec", "status", "spawn", "update", "research"):
            self.assertIn(cmd, subparsers_action.choices)

        # [ERR-CLI-05]: Verify ManifestValidator rejects dangling retired references in runtime Python scripts
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_scripts = Path(tmpdir) / "scripts"
            (fake_scripts / "agy_matt").mkdir(parents=True)
            (fake_scripts / "internal").mkdir(parents=True)
            (fake_scripts / "agy_matt" / "bad.py").write_text(
                "CMD = './scripts/verify-spec.sh'\n", encoding="utf-8"
            )
            (fake_scripts / "internal" / "stale.py").write_text(
                "from scripts.internal.resolve_ticket import main\n", encoding="utf-8"
            )
            _, val_errors = ManifestValidator().validate_scripts(fake_scripts)
            ret_errors = [e for e in val_errors if e.category == "RETIRED_ASSET_REFERENCE"]
            self.assertEqual(len(ret_errors), 2, msg=[e.message for e in val_errors])

    def test_nat_cli_01_custom_domain_doc_newline_delimited_preflight(self) -> None:
        """[NAT-CLI-01]: _extract_custom_domain_paths splits across newlines cleanly without dropping or corrupting paths."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "repo"
            root.mkdir()
            _init_git_repo(root, branch="main")
            (root / "docs" / "agents").mkdir(parents=True)
            (root / "docs" / "agents" / "domain.md").write_text(
                "See\ndocs/DOMAIN_NOTES.md\nfor domain context.\n",
                encoding="utf-8",
            )
            _git(root, "add", "docs/agents/domain.md")
            _git(root, "commit", "-m", "docs: add domain config")
            (root / "docs" / "DOMAIN_NOTES.md").write_text("# Domain Notes\n", encoding="utf-8")

            proc = subprocess.run(
                [str(AGY_MATT_BIN), "spec", "--preflight", "newline-domain", "--root", str(root), "--json"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["committed_inception_docs"], ["docs/DOMAIN_NOTES.md"])

    def test_edge_cli_04_consumer_codemod_and_setup_worktree_from_bundle(self) -> None:
        """[EDGE-CLI-04]: Consumer .agents/plugins/agy-matt/scripts/{codemod.sh,setup-worktree-env.sh} operate cleanly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            consumer_root = base / "consumer-polyglot"
            consumer_root.mkdir()
            _init_git_repo(consumer_root, branch="main")
            plugin_root = _install_plugin_copy(consumer_root / ".agents" / "plugins" / "agy-matt")

            # Add a plugin-local script resource inside consumer bundle to test bundle-relative resolution
            bundle_script = plugin_root / "scripts" / "_sample_transform.py"
            bundle_script.write_text("from pathlib import Path\nPath('app.py').write_text('VALUE = 2\\n')\n", encoding="utf-8")
            (consumer_root / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")
            _git(consumer_root, "add", ".")
            _git(consumer_root, "commit", "-m", "chore: seed consumer")

            # Run codemod.sh from consumer root with bundle-relative script path and --compiler-check true
            proc_cm = subprocess.run(
                [
                    str(plugin_root / "scripts" / "codemod.sh"),
                    "--script",
                    "scripts/_sample_transform.py",
                    "--compiler-check",
                    "true",
                    "--dry-run",
                ],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_cm.returncode, 0, msg=f"STDOUT: {proc_cm.stdout}\nSTDERR: {proc_cm.stderr}")
            self.assertIn("[DRY-RUN]", proc_cm.stdout)

            # Run setup-worktree-env.sh from consumer bundle for a worktree
            wt_dir = base / "wt-04-demo"
            wt_dir.mkdir()
            (consumer_root / ".env.test").write_text("DATABASE_URL=sqlite://test.db\n", encoding="utf-8")
            proc_wt = subprocess.run(
                [
                    str(plugin_root / "scripts" / "setup-worktree-env.sh"),
                    "--worktree-dir",
                    str(wt_dir),
                    "--parent-dir",
                    str(consumer_root),
                ],
                cwd=str(consumer_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_wt.returncode, 0, msg=f"STDOUT: {proc_wt.stdout}\nSTDERR: {proc_wt.stderr}")
            self.assertTrue((wt_dir / ".env").is_file())
            self.assertIn("test_wt_04_demo", (wt_dir / ".env").read_text(encoding="utf-8"))

    def test_notrun_01_and_err_notrun_01_cli_report_guard(self) -> None:
        """[NOTRUN-01] & [ERR-NOTRUN-01]: agy-matt report enforces NOT_RUN != PASS and --reviewer-status allowlist with exit 2."""
        def _run_cli(repo_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [str(AGY_MATT_BIN), *args],
                cwd=str(repo_path),
                capture_output=True,
                text=True,
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "repo"
            repo.mkdir()
            sha1 = _init_git_repo(repo, branch="feat/notrun-guard")
            feat_dir = repo / ".scratch" / "notrun-guard"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            (issues_dir / "01-core.md").write_text(
                f"# 01: Core\n\n**Status:** resolved\n**Verified Commit:** {sha1}\n**Seam:** src/core.py#run\n",
                encoding="utf-8",
            )
            _run_cli(repo, "render", "--root", str(repo), "--feature", "notrun-guard")
            proc_start = _run_cli(repo, "report", "code-review", "--start", "--root", str(repo), "--feature", "notrun-guard")
            self.assertEqual(proc_start.returncode, 0, msg=proc_start.stderr)

            state_before = (feat_dir / "state.json").read_text(encoding="utf-8")
            tg_before = (feat_dir / "task-graph.md").read_text(encoding="utf-8")

            # [ERR-NOTRUN-01] case (a): PASS with --axis-spec NOT_RUN -> exit 2, unmutated
            proc_a = _run_cli(
                repo,
                "report",
                "code-review",
                "PASS",
                "--axis-standards",
                "PASS",
                "--axis-spec",
                "NOT_RUN",
                "--root",
                str(repo),
                "--feature",
                "notrun-guard",
            )
            self.assertEqual(proc_a.returncode, 2, msg=f"STDOUT: {proc_a.stdout}\nSTDERR: {proc_a.stderr}")
            self.assertIn("[ERR-REV-NOTRUN]", proc_a.stderr)
            self.assertEqual((feat_dir / "state.json").read_text(encoding="utf-8"), state_before)
            self.assertEqual((feat_dir / "task-graph.md").read_text(encoding="utf-8"), tg_before)

            # [ERR-NOTRUN-01] case (c): invalid --reviewer-status -> exit 2, unmutated
            proc_c = _run_cli(
                repo,
                "report",
                "code-review",
                "PASS",
                "--reviewer-status",
                "UNKNOWN_STATE",
                "--root",
                str(repo),
                "--feature",
                "notrun-guard",
            )
            self.assertEqual(proc_c.returncode, 2, msg=f"STDOUT: {proc_c.stdout}\nSTDERR: {proc_c.stderr}")
            self.assertEqual((feat_dir / "state.json").read_text(encoding="utf-8"), state_before)
            self.assertEqual((feat_dir / "task-graph.md").read_text(encoding="utf-8"), tg_before)

            # [NOTRUN-01]: FAIL with --axis-spec NOT_RUN and --reviewer-status NOT_RUN -> exit 0, fixLoopCount=1
            proc_fail = _run_cli(
                repo,
                "report",
                "code-review",
                "FAIL",
                "--axis-standards",
                "PASS",
                "--axis-spec",
                "NOT_RUN",
                "--reviewer-status",
                "NOT_RUN",
                "--summary",
                "Spec reviewer timed out after retry",
                "--root",
                str(repo),
                "--feature",
                "notrun-guard",
            )
            self.assertEqual(proc_fail.returncode, 0, msg=f"STDOUT: {proc_fail.stdout}\nSTDERR: {proc_fail.stderr}")
            self.assertIn("CODE_REVIEW_RESULT", proc_fail.stdout)
            self.assertIn("verdict: FAIL", proc_fail.stdout)
            self.assertIn("axis_spec: NOT_RUN", proc_fail.stdout)
            self.assertIn("reviewer_status: NOT_RUN", proc_fail.stdout)
            state_after_fail = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state_after_fail["phases"]["5"]["fixLoopCount"], 1)

            # Advance code-review to PASS, start security-audit, and verify [ERR-NOTRUN-01] case (b)
            self.assertEqual(
                _run_cli(
                    repo,
                    "report",
                    "code-review",
                    "PASS",
                    "--axis-standards",
                    "PASS",
                    "--axis-spec",
                    "PASS",
                    "--reviewer-status",
                    "COMPLETED",
                    "--root",
                    str(repo),
                    "--feature",
                    "notrun-guard",
                ).returncode,
                0,
            )
            self.assertEqual(
                _run_cli(repo, "report", "security-audit", "--start", "--root", str(repo), "--feature", "notrun-guard").returncode,
                0,
            )
            sec_state_before = (feat_dir / "state.json").read_text(encoding="utf-8")
            sec_tg_before = (feat_dir / "task-graph.md").read_text(encoding="utf-8")
            proc_b = _run_cli(
                repo,
                "report",
                "security-audit",
                "PASS",
                "--reviewer-status",
                "NOT_RUN",
                "--root",
                str(repo),
                "--feature",
                "notrun-guard",
            )
            self.assertEqual(proc_b.returncode, 2, msg=f"STDOUT: {proc_b.stdout}\nSTDERR: {proc_b.stderr}")
            self.assertIn("[ERR-REV-NOTRUN]", proc_b.stderr)
            self.assertEqual((feat_dir / "state.json").read_text(encoding="utf-8"), sec_state_before)
            self.assertEqual((feat_dir / "task-graph.md").read_text(encoding="utf-8"), sec_tg_before)


class TestStrictPhase6GateAndBypassCli(unittest.TestCase):
    def _run_cli(self, repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(AGY_MATT_BIN), *args],
            cwd=str(repo),
            capture_output=True,
            text=True,
        )

    def _seed_cleared_p4_cli_repo(self, repo: Path, slug: str = "demo-feature") -> tuple[Path, str]:
        feat_dir, sha2 = _seed_feature_workspace(repo, slug=slug, with_git=True, with_initial_state=True)
        (repo / "src").mkdir(parents=True, exist_ok=True)
        (repo / "src" / "core.py").write_text("def run() -> int:\n    return 1\n", encoding="utf-8")
        _git(repo, "add", "src/core.py")
        _git(repo, "commit", "-m", "feat(01): core [01]")
        sha1 = _git(repo, "rev-parse", "HEAD").stdout.strip()
        for tid, sha in (("01", sha1), ("02", sha2)):
            p_res = self._run_cli(repo, "resolve", tid, sha, "--root", str(repo), "--feature", slug)
            self.assertEqual(p_res.returncode, 0, msg=p_res.stderr)
        return feat_dir, sha1

    def test_secgate_01_02_and_err_secgate_01_02_cli_pr_prerequisites_and_gate(self) -> None:
        """[SECGATE-01], [SECGATE-02], [ERR-SECGATE-01], [ERR-SECGATE-02] Symmetric CLI Phase 6 -> Phase 7 gate."""
        from scripts.agy_matt.renderer import write_task_graph
        from scripts.agy_matt.state import load_state, save_state

        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "ws"
            repo.mkdir()
            slug = "demo-feature"
            feat_dir, _ = self._seed_cleared_p4_cli_repo(repo, slug=slug)

            # [SECGATE-01]: code-review --start & PASS leaves Phase 6 ready-for-audit and Phase 7 pending
            self.assertEqual(
                self._run_cli(repo, "report", "code-review", "--start", "--root", str(repo), "--feature", slug).returncode,
                0,
            )
            p_cr = self._run_cli(repo, "report", "code-review", "PASS", "--root", str(repo), "--feature", slug)
            self.assertEqual(p_cr.returncode, 0, msg=p_cr.stderr)
            st = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(st["phases"]["5"]["status"], "✅ completed")
            self.assertEqual(st["phases"]["6"]["status"], "⏳ ready-for-audit")
            self.assertEqual(st["phases"]["7"]["status"], "⬜ pending")
            tg_text = (feat_dir / "task-graph.md").read_text(encoding="utf-8")
            self.assertNotIn("⏳ ready-for-pr", tg_text)

            # [ERR-SECGATE-01]: All uncleared Phase 6 states (including stale verdict='PASS') block both gates
            uncleared = [
                ("⬜ pending", None),
                ("⬜ pending", "PASS"),
                ("⏳ ready-for-audit", None),
                ("⏳ ready-for-audit", "PASS"),
                ("🟡 in-progress", None),
                ("🟡 in-progress", "PASS"),
                ("🔄 fix-loop (attempt 1/2)", "FAIL"),
                ("⚠️ escalated-to-human", "FAIL"),
                ("✅ completed", "FAIL"),
            ]
            for p6_status, p6_verdict in uncleared:
                with self.subTest(p6_status=p6_status, p6_verdict=p6_verdict):
                    s = load_state(feat_dir)
                    s.phases["6"].status = p6_status
                    s.phases["6"].verdict = p6_verdict
                    save_state(feat_dir, s)
                    write_task_graph(feat_dir, state=s)
                    state_before = (feat_dir / "state.json").read_bytes()
                    tg_before = (feat_dir / "task-graph.md").read_bytes()

                    p_val = self._run_cli(
                        repo, "resolve", "--validate-phase-prerequisites", "pr", "--root", str(repo), "--feature", slug
                    )
                    self.assertEqual(p_val.returncode, 1, msg=p_val.stdout + p_val.stderr)
                    self.assertIn("❌ [ERR-EXCL-02]", p_val.stderr)
                    self.assertIn("Phase 6: Semantic Security Audit", p_val.stderr)
                    self.assertEqual((feat_dir / "state.json").read_bytes(), state_before)
                    self.assertEqual((feat_dir / "task-graph.md").read_bytes(), tg_before)

                    p_pr_start = self._run_cli(
                        repo, "report", "pr", "--start", "--root", str(repo), "--feature", slug
                    )
                    self.assertEqual(p_pr_start.returncode, 1, msg=p_pr_start.stdout + p_pr_start.stderr)
                    self.assertEqual((feat_dir / "state.json").read_bytes(), state_before)
                    self.assertEqual((feat_dir / "task-graph.md").read_bytes(), tg_before)

            # Phase 5 uncleared/bypassed/FAIL must also be rejected symmetrically by both PR gates
            for p5_status, p5_verdict in (
                ("⬜ pending", None),
                ("🟡 in-progress", "PASS"),
                ("⏭️ bypassed (bad)", "PASS"),
                ("✅ completed", "FAIL"),
            ):
                with self.subTest(p5_status=p5_status, p5_verdict=p5_verdict):
                    s = load_state(feat_dir)
                    s.phases["5"].status = p5_status
                    s.phases["5"].verdict = p5_verdict
                    s.phases["6"].status = "✅ completed"
                    s.phases["6"].verdict = "PASS"
                    save_state(feat_dir, s)
                    p_p5_val = self._run_cli(
                        repo, "resolve", "--validate-phase-prerequisites", "pr", "--root", str(repo), "--feature", slug
                    )
                    self.assertEqual(p_p5_val.returncode, 1)
                    self.assertIn("Phase 5: Two-Axis Code Review", p_p5_val.stderr)
                    self.assertEqual(
                        self._run_cli(
                            repo, "report", "pr", "--start", "--root", str(repo), "--feature", slug
                        ).returncode,
                        1,
                    )

            # Phase 4 on-disk unresolved ticket drift must also reject symmetrically
            s = load_state(feat_dir)
            s.phases["5"].status = "✅ completed"
            s.phases["5"].verdict = "PASS"
            save_state(feat_dir, s)
            extra_ticket = feat_dir / "issues" / "03-extra.md"
            extra_ticket.write_text("# 03: Extra\n**Status:** ready-for-agent\n", encoding="utf-8")
            p_p4_val = self._run_cli(
                repo, "resolve", "--validate-phase-prerequisites", "pr", "--root", str(repo), "--feature", slug
            )
            self.assertEqual(p_p4_val.returncode, 1)
            self.assertIn("Phase 4: Implementation Swarm", p_p4_val.stderr)
            self.assertEqual(
                self._run_cli(repo, "report", "pr", "--start", "--root", str(repo), "--feature", slug).returncode,
                1,
            )
            extra_ticket.unlink()

            # Restore Phase 5 PASS and Phase 6 ready-for-audit, then clear via --bypassed [SECGATE-02]
            s = load_state(feat_dir)
            s.phases["5"].status = "✅ completed"
            s.phases["5"].verdict = "PASS"
            s.phases["6"].status = "⏳ ready-for-audit"
            s.phases["6"].verdict = None
            save_state(feat_dir, s)

            p_bypass = self._run_cli(
                repo, "report", "security-audit", "PASS", "--bypassed", "--root", str(repo), "--feature", slug
            )
            self.assertEqual(p_bypass.returncode, 0, msg=p_bypass.stderr)
            self.assertEqual(
                self._run_cli(
                    repo, "resolve", "--validate-phase-prerequisites", "pr", "--root", str(repo), "--feature", slug
                ).returncode,
                0,
            )

            # Trigger-H re-audit after bypass: security-audit --start clears verdict and blocks both PR gates until PASS
            self.assertEqual(
                self._run_cli(
                    repo, "report", "security-audit", "--start", "--root", str(repo), "--feature", slug
                ).returncode,
                0,
            )
            self.assertEqual(
                self._run_cli(
                    repo, "resolve", "--validate-phase-prerequisites", "pr", "--root", str(repo), "--feature", slug
                ).returncode,
                1,
            )
            self.assertEqual(
                self._run_cli(repo, "report", "pr", "--start", "--root", str(repo), "--feature", slug).returncode,
                1,
            )
            self.assertEqual(
                self._run_cli(
                    repo, "report", "security-audit", "PASS", "--root", str(repo), "--feature", slug
                ).returncode,
                0,
            )
            self.assertEqual(
                self._run_cli(
                    repo, "resolve", "--validate-phase-prerequisites", "pr", "--root", str(repo), "--feature", slug
                ).returncode,
                0,
            )

            # [ERR-SECGATE-02] (c) .git/index.lock blocks report pr --start with exit 1
            lock_path = repo / ".git" / "index.lock"
            lock_path.write_text("lock", encoding="utf-8")
            state_before = (feat_dir / "state.json").read_bytes()
            p_lock = self._run_cli(repo, "report", "pr", "--start", "--root", str(repo), "--feature", slug)
            self.assertEqual(p_lock.returncode, 1)
            self.assertTrue(lock_path.exists())
            self.assertEqual((feat_dir / "state.json").read_bytes(), state_before)
            lock_path.unlink()

            # Now PR start succeeds cleanly
            p_ok = self._run_cli(repo, "report", "pr", "--start", "--root", str(repo), "--feature", slug)
            self.assertEqual(p_ok.returncode, 0, msg=p_ok.stderr)
            st_ok = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(st_ok["phases"]["7"]["status"], "🟡 in-progress")

            # [ERR-SECGATE-02] (b) missing feature dir fails fast non-zero
            p_missing = self._run_cli(
                repo, "report", "pr", "--start", "--root", str(repo), "--feature", "nonexistent-feature"
            )
            self.assertNotEqual(p_missing.returncode, 0)

            # [ERR-SECGATE-02] (a) malformed JSON fails fast with exit 2
            bad_bytes = b"{malformed-json"
            (feat_dir / "state.json").write_bytes(bad_bytes)
            p_bad = self._run_cli(repo, "report", "pr", "--start", "--root", str(repo), "--feature", slug)
            self.assertEqual(p_bad.returncode, 2)
            self.assertEqual((feat_dir / "state.json").read_bytes(), bad_bytes)

    def test_bypass_01_02_and_edge_bypass_01_cli_defaults_overrides_and_idempotency(self) -> None:
        """[BYPASS-01], [BYPASS-02], [EDGE-BYPASS-01] CLI canonical defaults, overrides, repeat idempotency, and restoration."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "ws"
            repo.mkdir()
            slug = "demo-feature"
            feat_dir, sha1 = self._seed_cleared_p4_cli_repo(repo, slug=slug)

            self.assertEqual(
                self._run_cli(repo, "report", "code-review", "--start", "--root", str(repo), "--feature", slug).returncode,
                0,
            )
            self.assertEqual(
                self._run_cli(repo, "report", "code-review", "PASS", "--root", str(repo), "--feature", slug).returncode,
                0,
            )
            self.assertEqual(
                self._run_cli(repo, "report", "security-audit", "--start", "--root", str(repo), "--feature", slug).returncode,
                0,
            )

            # [BYPASS-01] Canonical default bypass
            p_def = self._run_cli(
                repo,
                "report",
                "security-audit",
                "PASS",
                "--bypassed",
                "--commits",
                sha1[:7],
                "--root",
                str(repo),
                "--feature",
                slug,
            )
            self.assertEqual(p_def.returncode, 0, msg=p_def.stderr)
            self.assertIn("SECURITY_AUDIT_RESULT", p_def.stdout)
            self.assertIn("verdict: PASS", p_def.stdout)
            self.assertIn("🛑 STOP TURN", p_def.stdout)
            st1 = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(st1["phases"]["6"]["status"], "⏭️ bypassed (0 attack surface files detected)")
            self.assertEqual(st1["phases"]["6"]["verdict"], "PASS")
            self.assertEqual(st1["phases"]["6"]["deliverable"], "N/A (bypassed)")
            self.assertEqual(st1["phases"]["7"]["status"], "⏳ ready-for-pr")
            self.assertEqual(st1["activePhase"], "pr")
            tg1 = (feat_dir / "task-graph.md").read_text(encoding="utf-8")
            self.assertIn("⏭️ bypassed (0 attack surface files detected)", tg1)
            self.assertIn("N/A (bypassed)", tg1)
            self.assertNotIn(f".scratch/{slug}/security-audit.md", tg1)

            # [EDGE-BYPASS-01] Repeat bypass is idempotent
            p_rep = self._run_cli(
                repo,
                "report",
                "security-audit",
                "PASS",
                "--bypassed",
                "--bypass-reason",
                "0 attack surface files detected",
                "--active-phase",
                "pr",
                "--commits",
                sha1[:7],
                "--root",
                str(repo),
                "--feature",
                slug,
            )
            self.assertEqual(p_rep.returncode, 0, msg=p_rep.stderr)
            st2 = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(st2["reviewedCommits"], st1["reviewedCommits"])
            self.assertEqual((feat_dir / "task-graph.md").read_text(encoding="utf-8"), tg1)

            # [EDGE-BYPASS-01] Subsequent non-bypassed report restores default deliverable
            p_full = self._run_cli(
                repo, "report", "security-audit", "PASS", "--root", str(repo), "--feature", slug
            )
            self.assertEqual(p_full.returncode, 0, msg=p_full.stderr)
            st3 = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(st3["phases"]["6"]["status"], "✅ completed")
            self.assertEqual(st3["phases"]["6"]["deliverable"], f"`.scratch/{slug}/security-audit.md`")

            # [BYPASS-02] Explicit overrides + single-line whitespace normalization
            p_ovr = self._run_cli(
                repo,
                "report",
                "security-audit",
                "PASS",
                "--bypassed",
                "--bypass-reason",
                "Docs-only   change\nzero routes",
                "--deliverable",
                "Exempt (ADR 0062)",
                "--active-phase",
                "pr",
                "--root",
                str(repo),
                "--feature",
                slug,
            )
            self.assertEqual(p_ovr.returncode, 0, msg=p_ovr.stderr)
            st4 = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(st4["phases"]["6"]["status"], "⏭️ bypassed (Docs-only change zero routes)")
            self.assertEqual(st4["phases"]["6"]["deliverable"], "Exempt (ADR 0062)")
            self.assertEqual(st4["activePhase"], "pr")

    def test_err_bypass_01_and_err_bypass_02_cli_rejections_and_atomic_failures(self) -> None:
        """[ERR-BYPASS-01] & [ERR-BYPASS-02] Invalid bypass CLI args exit 2 without mutation; git lock and read-only dir exit 1 cleanly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "ws"
            repo.mkdir()
            slug = "demo-feature"
            feat_dir, _ = self._seed_cleared_p4_cli_repo(repo, slug=slug)
            self.assertEqual(
                self._run_cli(repo, "report", "code-review", "PASS", "--root", str(repo), "--feature", slug).returncode,
                0,
            )
            state_before = (feat_dir / "state.json").read_bytes()
            tg_before = (feat_dir / "task-graph.md").read_bytes()

            bad_invocations = [
                ["report", "security-audit", "FAIL", "--bypassed"],
                ["report", "code-review", "PASS", "--bypassed"],
                ["report", "5", "PASS", "--bypassed"],
                ["report", "pr", "PASS", "--bypassed"],
                ["report", "7", "PASS", "--bypassed"],
                ["report", "security-audit", "--start", "--bypassed"],
                ["report", "security-audit", "--start", "--bypass-reason", "0 files"],
                ["report", "security-audit", "PASS", "--bypass-reason", "0 attack surface files"],
                ["report", "security-audit", "PASS", "--bypassed", "--reviewer-status", "NOT_RUN"],
                ["report", "security-audit", "PASS", "--bypassed", "--summary", "Audit NOT_RUN"],
                ["report", "security-audit", "PASS", "--bypassed", "--findings", "Axis: NOT_RUN"],
            ]
            for argv in bad_invocations:
                with self.subTest(argv=argv):
                    proc = self._run_cli(repo, *argv, "--root", str(repo), "--feature", slug)
                    self.assertEqual(proc.returncode, 2, msg=f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
                    self.assertTrue(proc.stderr.strip())
                    self.assertNotIn("🛑 STOP TURN", proc.stdout)
                    self.assertNotIn("🛑 STOP TURN", proc.stderr)
                    if "NOT_RUN" in " ".join(argv):
                        self.assertIn("[ERR-REV-NOTRUN]", proc.stderr)
                    self.assertEqual((feat_dir / "state.json").read_bytes(), state_before)
                    self.assertEqual((feat_dir / "task-graph.md").read_bytes(), tg_before)

            # [ERR-BYPASS-02] (a) .git/index.lock -> exit 1, lock & files preserved
            lock_path = repo / ".git" / "index.lock"
            lock_path.write_text("lock", encoding="utf-8")
            p_lock = self._run_cli(
                repo, "report", "security-audit", "PASS", "--bypassed", "--root", str(repo), "--feature", slug
            )
            self.assertEqual(p_lock.returncode, 1)
            self.assertTrue(lock_path.exists())
            self.assertEqual((feat_dir / "state.json").read_bytes(), state_before)
            self.assertEqual((feat_dir / "task-graph.md").read_bytes(), tg_before)
            lock_path.unlink()

            # [ERR-BYPASS-02] (b) Read-only feature dir (chmod 555) -> exit 1, no temp leftovers, uncorrupted files
            if os.geteuid() != 0:
                os.chmod(feat_dir, 0o555)
                try:
                    p_ro = self._run_cli(
                        repo, "report", "security-audit", "PASS", "--bypassed", "--root", str(repo), "--feature", slug
                    )
                    self.assertEqual(p_ro.returncode, 1, msg=p_ro.stdout + p_ro.stderr)
                    leftover_tmps = [p for p in feat_dir.iterdir() if p.name.endswith(".tmp")]
                    self.assertEqual(leftover_tmps, [])
                    self.assertEqual((feat_dir / "state.json").read_bytes(), state_before)
                    self.assertEqual((feat_dir / "task-graph.md").read_bytes(), tg_before)
                finally:
                    os.chmod(feat_dir, 0o755)

    def test_edge_ccbyp_01_end_to_end_command_center_and_lean_bypass_to_pr_start(self) -> None:
        """[EDGE-CCBYP-01] Fresh-tab /pr precondition gate and report pr --start pass after Command Center or Lean Bypass."""
        for mode in ("command-center-bypass", "lean-bypass-after-start"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmpdir:
                repo = Path(tmpdir) / "ws"
                repo.mkdir()
                slug = "demo-feature"
                feat_dir, sha1 = self._seed_cleared_p4_cli_repo(repo, slug=slug)

                self.assertEqual(
                    self._run_cli(repo, "report", "code-review", "--start", "--root", str(repo), "--feature", slug).returncode,
                    0,
                )
                self.assertEqual(
                    self._run_cli(repo, "report", "code-review", "PASS", "--root", str(repo), "--feature", slug).returncode,
                    0,
                )

                if mode == "lean-bypass-after-start":
                    p_sa_start = self._run_cli(
                        repo, "report", "security-audit", "--start", "--root", str(repo), "--feature", slug
                    )
                    self.assertEqual(p_sa_start.returncode, 0, msg=p_sa_start.stderr)
                    # While in-progress, fresh-tab /pr gate must block
                    p_blocked = self._run_cli(
                        repo, "resolve", "--validate-phase-prerequisites", "pr", "--root", str(repo), "--feature", slug
                    )
                    self.assertEqual(p_blocked.returncode, 1)

                p_bypass = self._run_cli(
                    repo,
                    "report",
                    "security-audit",
                    "PASS",
                    "--bypassed",
                    "--bypass-reason",
                    "0 attack surface files detected",
                    "--active-phase",
                    "pr",
                    "--commits",
                    sha1[:7],
                    "--root",
                    str(repo),
                    "--feature",
                    slug,
                )
                self.assertEqual(p_bypass.returncode, 0, msg=p_bypass.stderr)

                p_val = self._run_cli(
                    repo, "resolve", "--validate-phase-prerequisites", "pr", "--root", str(repo), "--feature", slug
                )
                self.assertEqual(p_val.returncode, 0, msg=p_val.stdout + p_val.stderr)
                self.assertNotIn("[ERR-EXCL-02]", p_val.stderr)

                p_pr_start = self._run_cli(
                    repo, "report", "pr", "--start", "--root", str(repo), "--feature", slug
                )
                self.assertEqual(p_pr_start.returncode, 0, msg=p_pr_start.stdout + p_pr_start.stderr)
                state = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
                self.assertEqual(state["phases"]["6"]["status"], "⏭️ bypassed (0 attack surface files detected)")
                self.assertEqual(state["phases"]["7"]["status"], "🟡 in-progress")
                self.assertEqual(state["activePhase"], "pr")

    def test_ccbyp_01_02_prbyp_01_02_and_err_skill_bypass_and_stale_guard_contracts(self) -> None:
        """[CCBYP-01], [CCBYP-02], [ERR-CCBYP-01], [PRBYP-01], [PRBYP-02], [ERR-PRBYP-01], [EDGE-PRBYP-01] Skill contracts."""
        bypass_cmd = (
            '.agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS '
            '--bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug>'
        )
        to_tickets_skill = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        cc_ref = REPO_ROOT / "skills" / "to-tickets" / "references" / "command-center-routing-and-cockpit.md"
        sec_skill = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"
        pr_skill = REPO_ROOT / "skills" / "pr" / "SKILL.md"
        pr_ref = REPO_ROOT / "skills" / "pr" / "references" / "pr-template-and-publishing.md"

        for skill_path in (to_tickets_skill, sec_skill, pr_skill):
            self.assertLessEqual(len(skill_path.read_bytes()), 24000, msg=f"{skill_path} exceeds 24,000 bytes")

        to_tickets_txt = to_tickets_skill.read_text(encoding="utf-8")
        cc_ref_txt = cc_ref.read_text(encoding="utf-8")
        sec_txt = sec_skill.read_text(encoding="utf-8")
        pr_txt = pr_skill.read_text(encoding="utf-8")
        pr_ref_txt = pr_ref.read_text(encoding="utf-8")

        # [CCBYP-01] & [ERR-CCBYP-01]: Command Center & to-tickets
        for label, doc in (("to-tickets/SKILL.md", to_tickets_txt), ("command-center-routing-and-cockpit.md", cc_ref_txt)):
            self.assertIn(bypass_cmd, doc, msg=f"{label} missing canonical atomic bypass command")
            self.assertIn("Security Gate: Bypassed", doc, msg=f"{label} missing Security Gate: Bypassed blockquote")
            self.assertIn('activePhase: "pr"', doc, msg=f"{label} must explicitly forbid manual activePhase: \"pr\" edits")
            for token in ("audit_required: true", "--audit", "--force-audit", "*.sh", "hooks.json"):
                self.assertIn(token, doc, msg=f"{label} must preserve override/Domain B token {token!r}")
            for line in doc.splitlines():
                if "agy-matt report security-audit PASS --bypassed" in line:
                    for chain in ("&&", "||", ";", "|"):
                        self.assertNotIn(chain, line, msg=f"{label} chained bypass command: {line}")

        # [CCBYP-02] & [ERR-CCBYP-01]: security-audit Step 1.4 Lean Bypass
        self.assertIn(bypass_cmd, sec_txt)
        bypass_idx = sec_txt.index(bypass_cmd)
        skip_msg = "No public attack surface modifications detected; audit skipped."
        self.assertIn(skip_msg, sec_txt)
        self.assertLess(bypass_idx, sec_txt.index(skip_msg))
        for token in ("--all", "audit_required: true", "--audit", "--force-audit", "subprocess", "sqlite3", "tempfile", "hooks.json"):
            self.assertIn(token, sec_txt)
        for line in sec_txt.splitlines():
            if "agy-matt report security-audit PASS --bypassed" in line:
                for chain in ("&&", "||", ";", "|"):
                    self.assertNotIn(chain, line, msg=f"security-audit chained bypass command: {line}")

        # [PRBYP-01] & [PRBYP-02]: PR skill and template bypass consumption
        self.assertIn("state.json", pr_txt)
        self.assertIn("⏭️ bypassed", pr_txt)
        self.assertIn("security-audit.md", pr_txt)
        self.assertIn("BYPASSED (<reason from state.json>)", pr_txt)
        self.assertIn("0 attack surface files detected", pr_txt)
        self.assertIn("BYPASSED (<reason from state.json>)", pr_ref_txt)
        for vector in (
            "IDOR / Tenancy",
            "Server Actions Authentication",
            "Boundary Input Validation",
            "Mass Assignment Prevention",
            "Client Secret Exposure",
        ):
            self.assertIn(vector, pr_txt)
            self.assertIn(vector, pr_ref_txt)

        # [ERR-PRBYP-01] & [EDGE-PRBYP-01]: Stale-Bypass Trigger H Guard
        for token in (
            "Stale-Bypass Trigger H Guard",
            "reviewedCommits",
            "git merge-base --is-ancestor",
            "git merge-base",
            "origin/main",
            "origin/master",
            "`*.sh`, `scripts/**/*.sh`",
            "scripts/**/*.py",
            "os.system",
            "hooks.json",
            "hooks/**/*.sh",
            "security-auditor",
            'phases["6"].verdict != "FAIL"',
        ):
            self.assertIn(token, pr_txt, msg=f"skills/pr/SKILL.md missing Stale-Bypass Guard token {token!r}")

    def test_sec_01_cli_report_rejects_uncleared_upstream_phases(self) -> None:
        """[SEC-01] CLI agy-matt report exits 1 without mutating disk when upstream prerequisites are uncleared."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            slug = "sec01-cli"
            feat_dir, _ = self._seed_cleared_p4_cli_repo(repo, slug=slug)
            state_before = (feat_dir / "state.json").read_bytes()
            tg_before = (feat_dir / "task-graph.md").read_bytes()

            for cmd_args in (
                ("report", "security-audit", "PASS", "--bypassed", "--active-phase", "pr"),
                ("report", "security-audit", "PASS"),
                ("report", "pr", "PASS"),
            ):
                p = self._run_cli(repo, *cmd_args, "--root", str(repo), "--feature", slug)
                self.assertEqual(p.returncode, 1, msg=f"args={cmd_args} stdout={p.stdout} stderr={p.stderr}")
                self.assertEqual((feat_dir / "state.json").read_bytes(), state_before)
                self.assertEqual((feat_dir / "task-graph.md").read_bytes(), tg_before)


class TestLiveStatusTelemetryAndCCSync(unittest.TestCase):
    """Public-seam behavioral tests for Ticket 06: [CCSYNC-02], [ERR-CCSYNC-01], [EDGE-CCSYNC-01]."""

    def _run_cli(self, repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(AGY_MATT_BIN), *args],
            cwd=str(repo),
            capture_output=True,
            text=True,
        )

    def _seed_feature(
        self,
        repo: Path,
        slug: str = "ccsync-demo",
        tickets: dict[str, dict[str, object]] | None = None,
    ) -> Path:
        _init_git_repo(repo, branch=f"feat/{slug}")
        feat_dir = repo / ".scratch" / slug
        issues_dir = feat_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)
        (feat_dir / "spec.md").write_text("# Spec: CCSync Demo\n", encoding="utf-8")

        if tickets is None:
            tickets = {
                "01": {
                    "file": "01-core.md",
                    "title": "01: Core Setup",
                    "blockers": [],
                    "seam": "src/core.py#run",
                    "status": "resolved",
                    "commitSha": "a" * 40,
                    "conversationId": "00000000-0000-4000-8000-000000000001",
                },
                "02": {
                    "file": "02-cli.md",
                    "title": "02: CLI Surface",
                    "blockers": ["01"],
                    "seam": "scripts/agy_matt/cli.py#main",
                    "status": "in-progress",
                    "claimedBy": "worker-tab-02",
                    "claimedAt": "2026-12-03T10:00:00Z",
                    "stage": "STAGE_1_BUILDER",
                    "conversationId": "11111111-2222-3333-4444-555555555555",
                },
                "03": {
                    "file": "03-ready.md",
                    "title": "03: Ready Work",
                    "blockers": ["01"],
                    "seam": "src/ready.py#run",
                    "status": "ready-for-agent",
                    "conversationId": None,
                },
                "04": {
                    "file": "04-blocked.md",
                    "title": "04: Blocked Downstream",
                    "blockers": ["02"],
                    "seam": "src/blocked.py#run",
                    "status": "ready-for-agent",
                    "conversationId": None,
                },
            }

        for tid, info in tickets.items():
            blockers_list = info.get("blockers", [])
            blockers_str = ", ".join(str(b) for b in blockers_list) if isinstance(blockers_list, list) and blockers_list else "None"
            _create_ticket(
                issues_dir,
                str(info["file"]),
                str(info["title"]),
                status=str(info["status"]),
                blocked_by=blockers_str,
                seam=str(info.get("seam", f"src/t_{tid}.py#run")),
            )

        state_obj = {
            "schemaVersion": 2,
            "feature": slug,
            "title": "CCSync Demo",
            "mission": "Test CCSync telemetry",
            "branch": f"feat/{slug}",
            "createdAt": "2026-12-03T09:00:00Z",
            "updatedAt": "2026-12-03T10:00:00Z",
            "activePhase": "implementation",
            "fixLoopCount": 0,
            "reviewedCommits": [],
            "phases": {
                "1": {"status": "✅ completed", "deliverable": "`GLOSSARY.md`"},
                "2": {"status": "✅ completed", "deliverable": f"`.scratch/{slug}/spec.md`"},
                "3": {"status": "✅ completed", "deliverable": f"`.scratch/{slug}/issues/*.md`"},
                "4": {"status": "🟡 in-progress", "deliverable": "Verified Commits on HEAD"},
                "5": {"status": "⬜ pending", "deliverable": f"`.scratch/{slug}/code-review.md`"},
                "6": {"status": "⬜ pending", "deliverable": f"`.scratch/{slug}/security-audit.md`"},
                "7": {"status": "⬜ pending", "deliverable": "Draft PR"},
            },
            "tickets": tickets,
        }
        (feat_dir / "state.json").write_text(json.dumps(state_obj, indent=2) + "\n", encoding="utf-8")
        return feat_dir

    def test_ccsync_02_status_json_and_plain_text_telemetry(self) -> None:
        """[CCSYNC-02] agy-matt status exposes inProgress, readyFrontier, tickets in JSON and Active In-Progress / Ready Frontier in plain text."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "ws"
            repo.mkdir()
            slug = "ccsync-demo"
            self._seed_feature(repo, slug=slug)

            proc_json = self._run_cli(repo, "status", "--json", "--root", str(repo), "--feature", slug)
            self.assertEqual(proc_json.returncode, 0, msg=proc_json.stderr)
            payload = json.loads(proc_json.stdout)

            expected_preexisting = {
                "feature",
                "title",
                "branch",
                "featureDir",
                "workspaceRoot",
                "activePhase",
                "progress",
                "frontier",
                "phases",
                "reviewedCommits",
            }
            self.assertTrue(expected_preexisting.issubset(payload.keys()))
            self.assertEqual(payload["progress"], {"resolved": 1, "inProgress": 1, "total": 4})
            self.assertEqual(payload["frontier"], ["02", "03"])
            self.assertEqual(
                payload["inProgress"],
                [
                    {
                        "id": "02",
                        "title": "02: CLI Surface",
                        "conversationId": "11111111-2222-3333-4444-555555555555",
                    }
                ],
            )
            self.assertEqual(len(payload["inProgress"]), payload["progress"]["inProgress"])
            self.assertEqual(payload["readyFrontier"], ["03"])
            self.assertEqual(
                payload["tickets"],
                [
                    {
                        "id": "01",
                        "title": "01: Core Setup",
                        "status": "resolved",
                        "conversationId": "00000000-0000-4000-8000-000000000001",
                    },
                    {
                        "id": "02",
                        "title": "02: CLI Surface",
                        "status": "in-progress",
                        "conversationId": "11111111-2222-3333-4444-555555555555",
                    },
                    {
                        "id": "03",
                        "title": "03: Ready Work",
                        "status": "ready-for-agent",
                        "conversationId": None,
                    },
                    {
                        "id": "04",
                        "title": "04: Blocked Downstream",
                        "status": "ready-for-agent",
                        "conversationId": None,
                    },
                ],
            )

            proc_txt = self._run_cli(repo, "status", "--root", str(repo), "--feature", slug)
            self.assertEqual(proc_txt.returncode, 0, msg=proc_txt.stderr)
            lines = proc_txt.stdout.splitlines()
            self.assertEqual(lines[0], f"Feature: {slug} (CCSync Demo)")
            self.assertEqual(lines[1], f"Branch: feat/{slug}")
            self.assertEqual(lines[2], "Active Phase: implementation")
            self.assertEqual(lines[3], "Progress: 1/4 resolved (1 in-progress)")
            self.assertEqual(lines[4], "Active Frontier: 02, 03")
            self.assertEqual(
                lines[5],
                "Active In-Progress: 02: CLI Surface (conversation://11111111-2222-3333-4444-555555555555)",
            )
            self.assertEqual(lines[6], "Ready Frontier: 03")
            self.assertNotIn("02: 02:", lines[5])

        # Edge cases: multiple in-progress (one with None conversationId, numeric sort 10 > 02) & DagCycleError -> readyFrontier == []
        with tempfile.TemporaryDirectory() as tmpdir:
            repo2 = Path(tmpdir) / "ws2"
            repo2.mkdir()
            self._seed_feature(
                repo2,
                slug="multi-ip",
                tickets={
                    "10": {
                        "file": "10-late.md",
                        "title": "10: Late Task",
                        "blockers": [],
                        "seam": "src/late.py#run",
                        "status": "in-progress",
                        "conversationId": None,
                    },
                    "02": {
                        "file": "02-early.md",
                        "title": "Early Task",
                        "blockers": [],
                        "seam": "src/early.py#run",
                        "status": "in-progress",
                        "conversationId": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
                    },
                },
            )
            p2_json = self._run_cli(repo2, "status", "--json", "--root", str(repo2), "--feature", "multi-ip")
            self.assertEqual(p2_json.returncode, 0, msg=p2_json.stderr)
            d2 = json.loads(p2_json.stdout)
            self.assertEqual([x["id"] for x in d2["inProgress"]], ["02", "10"])
            self.assertEqual(d2["readyFrontier"], [])

            p2_txt = self._run_cli(repo2, "status", "--root", str(repo2), "--feature", "multi-ip")
            self.assertEqual(p2_txt.returncode, 0, msg=p2_txt.stderr)
            lines2 = p2_txt.stdout.splitlines()
            self.assertEqual(
                lines2[5],
                "Active In-Progress: 02: Early Task (conversation://aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee), 10: Late Task",
            )
            self.assertEqual(lines2[6], "Ready Frontier: none")

        with tempfile.TemporaryDirectory() as tmpdir:
            repo3 = Path(tmpdir) / "ws3"
            repo3.mkdir()
            self._seed_feature(
                repo3,
                slug="cycle-demo",
                tickets={
                    "01": {
                        "file": "01-a.md",
                        "title": "01: A",
                        "blockers": ["02"],
                        "seam": "src/a.py#run",
                        "status": "ready-for-agent",
                        "conversationId": None,
                    },
                    "02": {
                        "file": "02-b.md",
                        "title": "02: B",
                        "blockers": ["01"],
                        "seam": "src/b.py#run",
                        "status": "ready-for-agent",
                        "conversationId": None,
                    },
                },
            )
            p3_json = self._run_cli(repo3, "status", "--json", "--root", str(repo3), "--feature", "cycle-demo")
            self.assertEqual(p3_json.returncode, 0, msg=p3_json.stderr)
            d3 = json.loads(p3_json.stdout)
            self.assertEqual(d3["readyFrontier"], [])
            p3_txt = self._run_cli(repo3, "status", "--root", str(repo3), "--feature", "cycle-demo")
            self.assertIn("Active In-Progress: none", p3_txt.stdout.splitlines())
            self.assertIn("Ready Frontier: none", p3_txt.stdout.splitlines())

    def test_err_ccsync_01_status_malformed_conversation_id_and_unclaim_cleanup(self) -> None:
        """[ERR-CCSYNC-01] agy-matt status exits 2 on malformed non-string conversationId and hides cleared conversationId after spawn --unclaim."""
        for bad_val in (12345, True, ["uuid"]):
            with self.subTest(bad_val=bad_val), tempfile.TemporaryDirectory() as tmpdir:
                repo = Path(tmpdir) / "ws"
                repo.mkdir()
                feat_dir = self._seed_feature(repo, slug="bad-cid")
                state_path = feat_dir / "state.json"
                raw = json.loads(state_path.read_text(encoding="utf-8"))
                raw["tickets"]["02"]["conversationId"] = bad_val
                raw_bytes = (json.dumps(raw, indent=2) + "\n").encode("utf-8")
                state_path.write_bytes(raw_bytes)

                p_txt = self._run_cli(repo, "status", "--root", str(repo), "--feature", "bad-cid")
                p_json = self._run_cli(repo, "status", "--json", "--root", str(repo), "--feature", "bad-cid")
                self.assertEqual(p_txt.returncode, 2, msg=p_txt.stdout + p_txt.stderr)
                self.assertEqual(p_json.returncode, 2, msg=p_json.stdout + p_json.stderr)
                self.assertEqual(state_path.read_bytes(), raw_bytes)

        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "ws_unclaim"
            repo.mkdir()
            slug = "unclaim-demo"
            self._seed_feature(
                repo,
                slug=slug,
                tickets={
                    "02": {
                        "file": "02-cli.md",
                        "title": "02: CLI Surface",
                        "blockers": [],
                        "seam": "scripts/agy_matt/cli.py#main",
                        "status": "in-progress",
                        "claimedBy": "worker-tab-02",
                        "claimedAt": "2026-12-03T10:00:00Z",
                        "stage": "STAGE_1_BUILDER",
                        "conversationId": "dead-tab-uuid",
                    },
                },
            )
            p_unclaim = self._run_cli(repo, "spawn", "--unclaim", "02", "--root", str(repo), "--feature", slug)
            self.assertEqual(p_unclaim.returncode, 0, msg=p_unclaim.stdout + p_unclaim.stderr)

            p_json = self._run_cli(repo, "status", "--json", "--root", str(repo), "--feature", slug)
            self.assertEqual(p_json.returncode, 0, msg=p_json.stderr)
            data = json.loads(p_json.stdout)
            self.assertEqual(data["inProgress"], [])
            self.assertEqual(data["readyFrontier"], ["02"])
            self.assertEqual(data["tickets"][0]["status"], "ready-for-agent")
            self.assertIsNone(data["tickets"][0]["conversationId"])

            p_txt = self._run_cli(repo, "status", "--root", str(repo), "--feature", slug)
            self.assertEqual(p_txt.returncode, 0, msg=p_txt.stderr)
            self.assertNotIn("dead-tab-uuid", p_txt.stdout)
            self.assertIn("Active In-Progress: none", p_txt.stdout.splitlines())
            self.assertIn("Ready Frontier: 02", p_txt.stdout.splitlines())

    def test_ccsync_02_runbook_contracts_per_wave_sync_and_3_bullet_progress_card(self) -> None:
        """[CCSYNC-02] & [EDGE-CCSYNC-01] implement-spawn/SKILL.md and command-center-routing-and-cockpit.md codify per-wave sync, always-live rule, and 3-bullet card."""
        impl_spawn_path = REPO_ROOT / "skills" / "implement-spawn" / "SKILL.md"
        cc_ref_path = REPO_ROOT / "skills" / "to-tickets" / "references" / "command-center-routing-and-cockpit.md"

        impl_text = impl_spawn_path.read_text(encoding="utf-8")
        cc_ref_text = cc_ref_path.read_text(encoding="utf-8")

        parts = impl_text.split("---", 2)
        self.assertEqual(len(parts), 3, msg="implement-spawn/SKILL.md missing YAML frontmatter delimiters")
        body_bytes = len(parts[2].lstrip("\r\n").encode("utf-8"))
        self.assertLessEqual(body_bytes, 24000, msg=f"implement-spawn/SKILL.md body {body_bytes} > 24000 bytes")
        self.assertLessEqual(body_bytes, 20000, msg=f"implement-spawn/SKILL.md body {body_bytes} > 20000 byte target")

        required_shared = (
            ".agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --single-wave --feature <slug>",
            ".agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>",
            "update_steps",
            "update_focus",
            "- 📊 **Progress**: `X/N resolved` · `Y in-progress`",
            "- 🛠️ **Active**: [`<NN>: <Title>`](conversation://<uuid>)",
            "- 📁 **Task Graph**: [`.scratch/<slug>/task-graph.md`](file:///<abs-path>/.scratch/<slug>/task-graph.md)",
        )
        for token in required_shared:
            self.assertIn(token, impl_text, msg=f"implement-spawn/SKILL.md missing {token!r}")
            self.assertIn(token, cc_ref_text, msg=f"command-center-routing-and-cockpit.md missing {token!r}")

        for token in (
            "Per-Wave Command Center Sync",
            "Always-Live State Rule",
            "SINGLE_WAVE_COMPLETE",
            "DAG_COMPLETE",
            "/code-review --fix",
            "WaitMsBeforeAsync: 5000",
            "BypassSandbox: true",
            "Unified In-Process Auto-Watch",
            ".agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>",
            'workspace: "share"',
            "Must Not Touch",
            "Lazy Verifier Activation",
            "@author",
            "@verifier",
            ".agents/plugins/agy-matt/scripts/agy-matt reconcile",
            ".agents/plugins/agy-matt/scripts/agy-matt claim",
            ".agents/plugins/agy-matt/scripts/agy-matt resolve",
        ):
            self.assertIn(token, impl_text, msg=f"implement-spawn/SKILL.md missing required marker {token!r}")

        for retired in (
            "detached OS",
            "OS-detached",
            "[AUTO-SPAWN-BG-01]",
            "AGY_DETACH_WATCHER",
            "watch_for_signals",
            "_run_native_watch_after_spawn",
            "--model=flash",
        ):
            self.assertNotIn(retired, impl_text, msg=f"implement-spawn/SKILL.md contains retired token {retired!r}")

        for ref_token in (
            "[← Back to to-tickets SKILL.md](../SKILL.md)",
            ".agents/plugins/agy-matt/scripts/agy-matt render",
            ".agents/plugins/agy-matt/scripts/agy-matt spawn",
            "Always-Live State Rule",
        ):
            self.assertIn(ref_token, cc_ref_text, msg=f"command-center-routing-and-cockpit.md missing {ref_token!r}")


class TestBrownfieldRuntimeCli(unittest.TestCase):
    def _run_cli(self, repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(AGY_MATT_BIN), *args],
            cwd=str(repo),
            capture_output=True,
            text=True,
        )

    def _seed_cleared_p4_cli_repo(self, repo: Path, slug: str = "demo-feature") -> Path:
        feat_dir, sha2 = _seed_feature_workspace(repo, slug=slug, with_git=True, with_initial_state=True)
        (repo / "src").mkdir(parents=True, exist_ok=True)
        (repo / "src" / "core.py").write_text("def run() -> int:\n    return 1\n", encoding="utf-8")
        _git(repo, "add", "src/core.py")
        _git(repo, "commit", "-m", "feat(01): core [01]")
        sha1 = _git(repo, "rev-parse", "HEAD").stdout.strip()
        for tid, sha in (("01", sha1), ("02", sha2)):
            p_res = self._run_cli(repo, "resolve", tid, sha, "--root", str(repo), "--feature", slug)
            self.assertEqual(p_res.returncode, 0, msg=p_res.stderr)
        return feat_dir

    def test_err_and_edge_state_boot_01_and_10_subcommands(self) -> None:
        """[ERR-STATE-BOOT-01], [EDGE-STATE-BOOT-01] Incomplete v1 state.json recovery hint + clean render bootstrap + 10 subcommands."""
        from scripts.agy_matt.cli import build_parser
        from scripts.agy_matt.state import load_state

        parser = build_parser()
        subparsers_actions = [
            action for action in parser._actions if isinstance(action, argparse._SubParsersAction)
        ]
        self.assertEqual(len(subparsers_actions), 1)
        subcommands = set(subparsers_actions[0].choices.keys())
        self.assertEqual(
            subcommands,
            {"claim", "resolve", "report", "render", "reconcile", "spec", "status", "spawn", "update", "research"},
        )
        self.assertEqual(len(subcommands), 10)
        self.assertNotIn("init", subcommands)

        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "ws"
            feat_dir = repo / ".scratch" / "manual-v1"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            ticket_path = issues_dir / "01-task.md"
            ticket_content = (
                "# 01: Task One\n\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Seam:** src/task.py#run\n"
            )
            ticket_path.write_text(ticket_content, encoding="utf-8")
            ticket_before = ticket_path.read_bytes()

            state_path = feat_dir / "state.json"
            incomplete_bytes = (
                json.dumps(
                    {
                        "feature": "manual-v1",
                        "createdAt": "2026-12-22T00:00:00Z",
                        "activePhase": "implementation",
                        "fixLoopCount": 0,
                        "reviewedCommits": [],
                    },
                    indent=2,
                )
                + "\n"
            ).encode("utf-8")
            state_path.write_bytes(incomplete_bytes)

            # [ERR-STATE-BOOT-01]
            proc_err = self._run_cli(repo, "render", "--feature", "manual-v1", "--root", str(repo))
            self.assertEqual(proc_err.returncode, 2, msg=proc_err.stderr)
            self.assertIn(
                f"{state_path.resolve()}: missing required top-level field 'schemaVersion'",
                proc_err.stderr,
            )
            self.assertIn(
                ".agents/plugins/agy-matt/scripts/agy-matt render --feature manual-v1",
                proc_err.stderr,
            )
            self.assertEqual(state_path.read_bytes(), incomplete_bytes)

            # [EDGE-STATE-BOOT-01]
            state_path.unlink()
            proc_ok = self._run_cli(repo, "render", "--feature", "manual-v1", "--root", str(repo))
            self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stderr)
            bootstrapped = load_state(feat_dir)
            self.assertEqual(bootstrapped.schemaVersion, 2)
            self.assertEqual(bootstrapped.feature, "manual-v1")
            self.assertTrue((feat_dir / "task-graph.md").is_file())
            self.assertEqual(ticket_path.read_bytes(), ticket_before)

    def test_fromcc_01_02_err_01_edge_01_cli_and_gitlock_exit_codes(self) -> None:
        """[FROMCC-01], [FROMCC-02], [ERR-FROMCC-01], [EDGE-FROMCC-01] CLI --from-cc and GitLockError exit code parity."""
        notice = "ℹ️ Recorded in Command Center context. Continue active CC orchestration."

        # [FROMCC-01] vs [FROMCC-02]
        with tempfile.TemporaryDirectory() as tmp_cc, tempfile.TemporaryDirectory() as tmp_def:
            repo_cc = Path(tmp_cc) / "ws"
            repo_def = Path(tmp_def) / "ws"
            repo_cc.mkdir()
            repo_def.mkdir()
            feat_cc = self._seed_cleared_p4_cli_repo(repo_cc, slug="demo-feature")
            feat_def = self._seed_cleared_p4_cli_repo(repo_def, slug="demo-feature")

            for repo in (repo_cc, repo_def):
                self.assertEqual(
                    self._run_cli(repo, "report", "code-review", "--start", "--root", str(repo), "--feature", "demo-feature").returncode,
                    0,
                )
                self.assertEqual(
                    self._run_cli(repo, "report", "code-review", "PASS", "--root", str(repo), "--feature", "demo-feature").returncode,
                    0,
                )

            p_cc = self._run_cli(
                repo_cc,
                "report",
                "security-audit",
                "PASS",
                "--bypassed",
                "--bypass-reason",
                "0 attack surface files detected",
                "--active-phase",
                "pr",
                "--feature",
                "demo-feature",
                "--from-cc",
                "--root",
                str(repo_cc),
            )
            self.assertEqual(p_cc.returncode, 0, msg=p_cc.stderr)
            self.assertIn("SECURITY_AUDIT_RESULT", p_cc.stdout)
            self.assertIn("verdict: PASS", p_cc.stdout)
            self.assertIn(notice, p_cc.stdout)
            for forbidden in ("🛑 STOP TURN", "STOP TURN", "Return to the Command Center"):
                self.assertNotIn(forbidden, p_cc.stdout)

            p_def = self._run_cli(
                repo_def,
                "report",
                "security-audit",
                "PASS",
                "--bypassed",
                "--feature",
                "demo-feature",
                "--root",
                str(repo_def),
            )
            self.assertEqual(p_def.returncode, 0, msg=p_def.stderr)
            self.assertIn("🛑 STOP TURN: Phase evaluation complete.", p_def.stdout)
            self.assertIn("Return to the Command Center (CC) session to report this result.", p_def.stdout)
            self.assertNotIn(notice, p_def.stdout)

            st_cc = json.loads((feat_cc / "state.json").read_text(encoding="utf-8"))
            st_def = json.loads((feat_def / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(st_cc["phases"]["6"]["status"], "⏭️ bypassed (0 attack surface files detected)")
            self.assertEqual(st_cc["phases"]["7"]["status"], "⏳ ready-for-pr")
            self.assertEqual(st_cc["activePhase"], "pr")
            self.assertEqual(st_cc["phases"]["6"]["status"], st_def["phases"]["6"]["status"])
            self.assertEqual(st_cc["phases"]["7"]["status"], st_def["phases"]["7"]["status"])
            self.assertEqual(st_cc["activePhase"], st_def["activePhase"])
            tg_cc = (feat_cc / "task-graph.md").read_text(encoding="utf-8")
            tg_def = (feat_def / "task-graph.md").read_text(encoding="utf-8")
            for tid in ("01", "02"):
                tg_cc = tg_cc.replace(st_cc["tickets"][tid]["commitSha"][:7], f"<SHA_{tid}>")
                tg_def = tg_def.replace(st_def["tickets"][tid]["commitSha"][:7], f"<SHA_{tid}>")
            self.assertEqual(tg_cc, tg_def)

            p_pr_def = self._run_cli(
                repo_def,
                "report",
                "pr",
                "PASS",
                "--feature",
                "demo-feature",
                "--root",
                str(repo_def),
            )
            self.assertEqual(p_pr_def.returncode, 0, msg=p_pr_def.stderr)
            self.assertIn("🛑 STOP TURN: Phase evaluation complete.", p_pr_def.stdout)
            self.assertIn("Return to the Command Center (CC) session to report this result.", p_pr_def.stdout)
            self.assertNotIn(notice, p_pr_def.stdout)

        # [ERR-FROMCC-01] + standalone reconcile GitLockError exit 1
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "ws"
            repo.mkdir()
            feat_dir = self._seed_cleared_p4_cli_repo(repo, slug="demo-feature")
            state_path = feat_dir / "state.json"
            state_before = state_path.read_bytes()

            invalid_cases: list[tuple[list[str], int, str | None]] = [
                (["report", "code-review", "MAYBE", "--from-cc", "--feature", "demo-feature", "--root", str(repo)], 2, None),
                (["report", "code-review", "PASS", "--bypassed", "--from-cc", "--feature", "demo-feature", "--root", str(repo)], 2, None),
                (["report", "code-review", "PASS", "--reviewer-status", "NOT_RUN", "--from-cc", "--feature", "demo-feature", "--root", str(repo)], 2, "ERR-REV-NOTRUN"),
                (["report", "pr", "PASS", "--from-cc", "--feature", "demo-feature", "--root", str(repo)], 1, None),
                (["report", "security-audit", "--start", "--bypassed", "--from-cc", "--feature", "demo-feature", "--root", str(repo)], 2, None),
                (["report", "security-audit", "PASS", "--bypass-reason", "orphan", "--from-cc", "--feature", "demo-feature", "--root", str(repo)], 2, None),
            ]
            for argv, expected_rc, expected_token in invalid_cases:
                with self.subTest(argv=argv):
                    proc = self._run_cli(repo, *argv)
                    self.assertEqual(proc.returncode, expected_rc, msg=proc.stderr)
                    if expected_token is not None:
                        self.assertIn(expected_token, proc.stderr)
                    combined = proc.stdout + proc.stderr
                    self.assertNotIn("🛑 STOP TURN", combined)
                    self.assertNotIn("ℹ️ Recorded in Command Center context.", combined)
                    self.assertEqual(state_path.read_bytes(), state_before)

            lock_path = repo / ".git" / "index.lock"
            lock_path.write_text("locked", encoding="utf-8")
            p_lock = self._run_cli(repo, "report", "code-review", "PASS", "--from-cc", "--feature", "demo-feature", "--root", str(repo))
            self.assertEqual(p_lock.returncode, 1, msg=p_lock.stderr)
            self.assertNotIn("🛑 STOP TURN", p_lock.stdout + p_lock.stderr)
            self.assertNotIn("ℹ️ Recorded in Command Center context.", p_lock.stdout + p_lock.stderr)
            self.assertTrue(lock_path.exists())
            self.assertEqual(state_path.read_bytes(), state_before)

            p_rec_lock = self._run_cli(repo, "reconcile", "--feature", "demo-feature", "--root", str(repo))
            self.assertEqual(p_rec_lock.returncode, 1, msg=p_rec_lock.stderr)
            self.assertTrue(lock_path.exists())
            self.assertEqual(state_path.read_bytes(), state_before)
            lock_path.unlink()

        # [EDGE-FROMCC-01]: --start --from-cc and full code-review/security-audit/pr sequence
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir) / "ws"
            repo.mkdir()
            feat_dir = self._seed_cleared_p4_cli_repo(repo, slug="demo-feature")

            p_start = self._run_cli(repo, "report", "code-review", "--start", "--from-cc", "--feature", "demo-feature", "--root", str(repo))
            self.assertEqual(p_start.returncode, 0, msg=p_start.stderr)
            self.assertNotIn("STOP TURN", p_start.stdout)

            p_fail = self._run_cli(
                repo, "report", "code-review", "FAIL", "--findings", "Missing test", "--from-cc", "--feature", "demo-feature", "--root", str(repo)
            )
            self.assertEqual(p_fail.returncode, 0, msg=p_fail.stderr)
            self.assertIn("CODE_REVIEW_RESULT", p_fail.stdout)
            self.assertIn(notice, p_fail.stdout)
            self.assertNotIn("STOP TURN", p_fail.stdout)
            st_fail = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(st_fail["phases"]["5"]["fixLoopCount"], 1)

            for phase_name, expected_payload in (
                ("code-review", "CODE_REVIEW_RESULT"),
                ("security-audit", "SECURITY_AUDIT_RESULT"),
                ("pr", "PR_RESULT"),
            ):
                proc = self._run_cli(repo, "report", phase_name, "PASS", "--from-cc", "--feature", "demo-feature", "--root", str(repo))
                self.assertEqual(proc.returncode, 0, msg=proc.stderr)
                self.assertIn(expected_payload, proc.stdout)
                self.assertIn(notice, proc.stdout)
                self.assertNotIn("STOP TURN", proc.stdout)


if __name__ == "__main__":
    unittest.main()
