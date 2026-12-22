"""
tests/test_brownfield_workflow_contracts.py

Behavioral contract and runtime integration tests for Ticket 04:
- [STATE-BOOT-01]: CLI-exclusive state.json bootstrapping via `agy-matt render`,
  reordered to-tickets Steps 3-4, explicit ban on manual state.json authoring,
  zero legacy v1 manual snippets, and strictly 10 canonical CLI subcommands.
- [SERIAL-COAL-01]: Single-File Serial Coalescing in `skills/to-tickets/SKILL.md`
  and Intermediate Serial Fast Path in `skills/implement/SKILL.md` + reference.
- [ERR-SERIAL-COAL-01]: Genuine risk triggers still mandate Stage 2 review on
  intermediate serial slices; skill line/byte ceilings, backlinks, relative
  links, and lexical routing evaluator remain green.
- [EDGE-SERIAL-COAL-01]: Final serial slice stays outside intermediate-slice
  Fast Path exemption and multi-file parallel features preserve 4-6 sizing.
- [CCBYP-01]: Command Center skill & routing reference mandate `--from-cc`
  atomic bypass persistence alongside Security Gate blockquote and forbid direct
  `activePhase: "pr"` edits.
- [CCBYP-02]: Direct `/security-audit` Step 1.4 Lean Bypass mandates atomic
  worker-tab bypass persistence strictly WITHOUT `--from-cc` (preserving
  `STOP TURN`) prior to emitting the skip message.
- [ERR-CCBYP-01]: Every documented bypass command is standalone atomic (zero
  shell chaining) and all three files preserve manual override and Domain B
  non-bypassability.
- [EDGE-CCBYP-01]: Fresh-tab `/pr` precondition gate and `report pr --start`
  exit 0 with zero `[ERR-EXCL-02]` errors after either CC `--from-cc` bypass
  or worker-tab Lean Bypass.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.agy_matt.cli import build_parser
from scripts.internal.verify_routing import run_routing_evaluation

REPO_ROOT = Path(__file__).resolve().parent.parent
AGY_MATT_BIN = REPO_ROOT / "scripts" / "agy-matt"

TO_TICKETS_SKILL = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
CC_ROUTING_REF = (
    REPO_ROOT / "skills" / "to-tickets" / "references" / "command-center-routing-and-cockpit.md"
)
IMPLEMENT_SKILL = REPO_ROOT / "skills" / "implement" / "SKILL.md"
IMPLEMENT_ERR_REF = (
    REPO_ROOT / "skills" / "implement" / "references" / "error-handling-and-recovery.md"
)
SECURITY_AUDIT_SKILL = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"

CANONICAL_SUBCOMMANDS = frozenset(
    {
        "claim",
        "resolve",
        "report",
        "render",
        "reconcile",
        "spec",
        "status",
        "spawn",
        "update",
        "research",
    }
)

WORKER_BYPASS_CMD = (
    ".agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS "
    '--bypassed --bypass-reason "0 attack surface files detected" '
    "--active-phase pr --feature <feature-slug>"
)
CC_BYPASS_CMD = f"{WORKER_BYPASS_CMD} --from-cc"

MARKDOWN_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]*)?\)")
CC_CONTINUATION_NOTICE = (
    "ℹ️ Recorded in Command Center context. Continue active CC orchestration."
)


def _run_cli(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(AGY_MATT_BIN), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )


def _init_git_repo(repo: Path, branch: str = "feat/demo") -> str:
    def _git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=str(repo),
            capture_output=True,
            text=True,
            check=True,
        )

    _git("init", "-b", "main")
    _git("config", "user.name", "Test User")
    _git("config", "user.email", "test@example.com")
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    _git("add", "README.md")
    _git("commit", "-m", "chore: initial commit")
    if branch != "main":
        _git("checkout", "-b", branch)
    (repo / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    _git("add", "app.py")
    _git("commit", "-m", "feat(demo): implement ticket [01]")
    return _git("rev-parse", "HEAD").stdout.strip()


def _write_ticket(
    workspace: Path,
    feature_slug: str,
    filename: str = "01-task.md",
    *,
    status: str = "ready-for-agent",
    commit_sha: str | None = None,
) -> Path:
    issues_dir = workspace / ".scratch" / feature_slug / "issues"
    issues_dir.mkdir(parents=True, exist_ok=True)
    ticket_path = issues_dir / filename
    lines = [
        "# 01: Bootstrap Demo Task",
        "",
        f"**Status:** {status}",
        "**Blocked by:** None",
        f"**Context:** .scratch/{feature_slug}/spec.md#L1-L20",
        "**Seam:** app.py#VALUE",
        "**Must Not Touch:** None",
        "**Verification:** python3 -m unittest tests/test_demo.py -v",
        "**Guardrails:** Keep minimal.",
    ]
    if commit_sha is not None:
        lines.append(f"**Verified Commit:** `{commit_sha}`")
    lines.extend(
        [
            "",
            "## Acceptance Criteria",
            "- [ ] **[DEMO-01]**: GIVEN a workspace WHEN run THEN exits 0.",
            "",
            "## Completion Protocol",
            "1. Verify and commit.",
        ]
    )
    ticket_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ticket_path


def _extract_section(markdown: str, heading: str) -> str:
    match = re.search(rf"^(#{{1,4}})\s+{re.escape(heading)}.*$", markdown, re.MULTILINE)
    if match is None:
        return ""
    level = len(match.group(1))
    start = match.end()
    next_heading = re.search(rf"^#{{1,{level}}}\s+", markdown[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading is not None else len(markdown)
    return markdown[match.start() : end]


def _extract_bypass_fences(markdown: str) -> list[str]:
    pattern = re.compile(
        r"^[ \t]*(`{3,})(?:bash|sh)[ \t]*\n(.*?)^[ \t]*\1[ \t]*$",
        re.MULTILINE | re.DOTALL,
    )
    return [
        match.group(2).strip()
        for match in pattern.finditer(markdown)
        if "agy-matt report security-audit PASS --bypassed" in match.group(2)
    ]


class TestStateBootstrappingContracts(unittest.TestCase):
    """[STATE-BOOT-01]: CLI-exclusive state.json bootstrapping and runbook hygiene."""

    def test_state_boot_01_render_bootstraps_schema_v2_without_existing_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _init_git_repo(ws, branch="feat/boot-demo")
            _write_ticket(ws, "boot-demo", "01-task.md", status="ready-for-agent")
            state_path = ws / ".scratch" / "boot-demo" / "state.json"
            graph_path = ws / ".scratch" / "boot-demo" / "task-graph.md"
            self.assertFalse(state_path.exists())

            proc = _run_cli("render", "--feature", "boot-demo", "--root", str(ws), cwd=ws)
            self.assertEqual(proc.returncode, 0, msg=f"stderr: {proc.stderr}\nstdout: {proc.stdout}")
            self.assertTrue(state_path.is_file(), "render must bootstrap state.json")
            self.assertTrue(graph_path.is_file(), "render must project task-graph.md")

            state: dict[str, Any] = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state.get("schemaVersion"), 2)
            self.assertEqual(set(state.get("phases", {}).keys()), {"1", "2", "3", "4", "5", "6", "7"})
            self.assertIn("01", state.get("tickets", {}))
            self.assertIsInstance(state.get("reviewedCommits"), list)
            graph_text = graph_path.read_text(encoding="utf-8")
            self.assertIn("01-task.md", graph_text)

    def test_state_boot_01_cli_exposes_strictly_10_canonical_subcommands(self) -> None:
        parser = build_parser()
        sub_action = next(
            a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
        )
        choices = set(sub_action.choices.keys())
        self.assertEqual(choices, CANONICAL_SUBCOMMANDS)
        self.assertEqual(len(choices), 10)
        self.assertNotIn("init", choices)

    def test_state_boot_01_to_tickets_orders_step3_publish_before_step4_render(self) -> None:
        content = TO_TICKETS_SKILL.read_text(encoding="utf-8")
        step3_match = re.search(r"^### Step 3: (.+)$", content, re.MULTILINE)
        step4_match = re.search(r"^### Step 4: (.+)$", content, re.MULTILINE)
        self.assertIsNotNone(step3_match, "skills/to-tickets/SKILL.md must define Step 3")
        self.assertIsNotNone(step4_match, "skills/to-tickets/SKILL.md must define Step 4")
        assert step3_match is not None and step4_match is not None

        self.assertLess(
            step3_match.start(),
            step4_match.start(),
            "Step 3 must appear before Step 4 in skills/to-tickets/SKILL.md",
        )
        self.assertIn("Publish", step3_match.group(1), "Step 3 must publish tickets first")
        self.assertRegex(
            step4_match.group(1),
            r"(?i)(bootstrap|render|cockpit|scaffolding)",
            "Step 4 must perform CLI state bootstrapping and cockpit rendering",
        )
        step3_body = _extract_section(content, "Step 3:")
        step4_body = _extract_section(content, "Step 4:")
        self.assertIn("issues/<NN>-<slug>.md", step3_body)
        self.assertNotIn("agy-matt render", step3_body)
        self.assertNotIn("state.json", step3_body)
        self.assertIn("agy-matt render --feature <feature-slug>", step4_body)
        self.assertIn("[STATE-BOOT-01]", step4_body)
        self.assertRegex(step4_body, r"(?i)schema v2.{0,40}state\.json")

    def test_state_boot_01_both_to_tickets_runbooks_ban_manual_state_json_and_legacy_v1_snippets(
        self,
    ) -> None:
        legacy_patterns = (
            r'"feature"\s*:',
            r'"createdAt"\s*:',
            r'"activePhase"\s*:\s*"implementation"',
            r'"fixLoopCount"\s*:\s*0',
            r"`createdAt`",
            r'activePhase:\s*"implementation"',
            r"fixLoopCount:\s*0",
            r"reviewedCommits:\s*\[\]",
        )
        coupled_ban_re = re.compile(
            r"(?i)(?:never|prohibit|ban|do not)[^\n]{0,60}"
            r"(?:hand-author|manual(?:ly)?\s+(?:author|creat|draft|writ|edit))[^\n]{0,80}state\.json"
        )
        for label, path in (
            ("skills/to-tickets/SKILL.md", TO_TICKETS_SKILL),
            ("command-center-routing-and-cockpit.md", CC_ROUTING_REF),
        ):
            text = path.read_text(encoding="utf-8")
            self.assertRegex(
                text,
                coupled_ban_re,
                msg=f"{label} must explicitly prohibit manual/hand-authoring of state.json in one clause",
            )
            for pattern in legacy_patterns:
                self.assertNotRegex(
                    text,
                    pattern,
                    msg=f"{label} must not retain legacy v1 manual state.json snippet matching {pattern!r}",
                )

    def test_state_boot_01_preserves_required_to_tickets_markers(self) -> None:
        text = TO_TICKETS_SKILL.read_text(encoding="utf-8")
        for marker in (
            "[CLONE-01]",
            "[UP-01]",
            "[UP-02]",
            "[UP-03]",
            "[OWN-01]",
            "[SEAM-MUTEX-01]",
            "[DISK-01]",
            "[DISK-02]",
            "[BAN-01]",
            "[ANCH-01]",
            "[STATE-01]",
            "[SYNC-01]",
            "[ERR-SCAFFOLD-EMPTY]",
            "**Model Tier:**",
        ):
            self.assertIn(marker, text, msg=f"skills/to-tickets/SKILL.md must preserve {marker}")


class TestSerialCoalescingContracts(unittest.TestCase):
    """[SERIAL-COAL-01], [ERR-SERIAL-COAL-01], [EDGE-SERIAL-COAL-01]."""

    def test_serial_coal_01_to_tickets_codifies_single_file_serial_coalescing(self) -> None:
        text = TO_TICKETS_SKILL.read_text(encoding="utf-8")
        inv5 = _extract_section(text, "5. Execution Contracts & Cohesive Slice Sizing")
        self.assertIn("Single-File Serial Coalescing", inv5)
        self.assertIn("4–6", inv5)
        self.assertIn("<= 8", inv5)
        self.assertIn("2–3", inv5)
        self.assertIn("5+", inv5)
        self.assertIn("[SEAM-MUTEX-01]", inv5)
        self.assertRegex(
            inv5,
            r"(?i)single physical source file.{0,180}(1.{0,20}cohesive ticket|coalesce).{0,180}2–3.{0,120}5\+",
        )

    def test_serial_coal_01_implement_runbooks_authorize_intermediate_serial_fast_path(self) -> None:
        impl_text = IMPLEMENT_SKILL.read_text(encoding="utf-8")
        step3 = _extract_section(impl_text, "Step 3: Adaptive Review Gate")
        self.assertIn("Intermediate Serial Fast Path", step3)
        self.assertIn("[ADAPT-01]", step3)
        self.assertRegex(step3, r"(?i)non-final.{0,80}intermediate")
        self.assertIn("[SEAM-MUTEX-01]", step3)
        self.assertIn("<= 1", step3)
        self.assertIn("100% Deep Verification", step3)
        self.assertRegex(step3, r"(?i)defer.{0,80}final slice.{0,40}Phase 5")

        err_text = IMPLEMENT_ERR_REF.read_text(encoding="utf-8")
        sec2 = _extract_section(err_text, "2. Adaptive Review Escalation Matrix")
        self.assertIn("Intermediate Serial Fast Path", sec2)
        self.assertRegex(sec2, r"(?i)non-final.{0,80}intermediate")
        self.assertIn("[ADAPT-01]", sec2)
        self.assertRegex(sec2, r"(?i)defer.{0,80}final slice.{0,40}Phase 5")

    def test_err_serial_coal_01_risk_triggers_still_mandate_stage_2_escalation(self) -> None:
        impl_step3 = _extract_section(
            IMPLEMENT_SKILL.read_text(encoding="utf-8"), "Step 3: Adaptive Review Gate"
        )
        esc_match = re.search(r"^\s*-\s*\*\*Escalation Path.*$", impl_step3, re.MULTILINE)
        self.assertIsNotNone(esc_match, "Step 3 must define an Escalation Path bullet")
        assert esc_match is not None
        impl_escalation = esc_match.group(0)

        err_sec2 = _extract_section(
            IMPLEMENT_ERR_REF.read_text(encoding="utf-8"),
            "2. Adaptive Review Escalation Matrix",
        )
        floor_match = re.search(r"^>\s*\*\*Strict Risk-Trigger Floor.*$", err_sec2, re.MULTILINE)
        self.assertIsNotNone(floor_match, "Section 2 must define Strict Risk-Trigger Floor")
        assert floor_match is not None
        err_escalation = floor_match.group(0)

        for label, content in (
            ("skills/implement/SKILL.md Escalation Path", impl_escalation),
            ("error-handling-and-recovery.md Strict Risk-Trigger Floor", err_escalation),
        ):
            for required_token in (
                ">= 2",
                "Unverified",
                "mock boundaries",
                "intermediate",
                "auth/tenancy",
                "**/api/**",
                "**/routes/**",
                "'use server'",
                "auth.ts",
                "schema mutations/migrations",
                "[ADAPT-02]",
            ):
                self.assertIn(
                    required_token,
                    content,
                    msg=f"{label} must retain mandatory Stage 2 trigger {required_token!r}",
                )

    def test_edge_serial_coal_01_final_slice_and_multifile_defaults_preserved(self) -> None:
        to_tickets_text = TO_TICKETS_SKILL.read_text(encoding="utf-8")
        self.assertIn("4–6 related Given/When/Then scenarios", to_tickets_text)
        self.assertRegex(to_tickets_text, r"(?i)multi-file")
        self.assertIn("/swarm", to_tickets_text)

        impl_step3 = _extract_section(
            IMPLEMENT_SKILL.read_text(encoding="utf-8"), "Step 3: Adaptive Review Gate"
        )
        err_sec2 = _extract_section(
            IMPLEMENT_ERR_REF.read_text(encoding="utf-8"),
            "2. Adaptive Review Escalation Matrix",
        )
        for label, section in (("implement/SKILL.md", impl_step3), ("error-handling-and-recovery.md", err_sec2)):
            self.assertRegex(
                section,
                r"(?i)final slice.{0,120}(Stage 2|\[ADAPT-02\]|holistic)",
                msg=f"{label} must keep final serial slice outside the intermediate-slice exemption",
            )

    def test_err_serial_coal_01_structural_ceilings_links_and_routing_accuracy(self) -> None:
        impl_lines = IMPLEMENT_SKILL.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(
            len(impl_lines),
            250,
            msg=f"skills/implement/SKILL.md exceeds 250 physical lines: {len(impl_lines)}",
        )
        for skill_path in (TO_TICKETS_SKILL, IMPLEMENT_SKILL, SECURITY_AUDIT_SKILL):
            raw = skill_path.read_bytes()
            self.assertLessEqual(
                len(raw),
                24000,
                msg=f"{skill_path} exceeds 24,000 bytes: {len(raw)}",
            )

        err_text = IMPLEMENT_ERR_REF.read_text(encoding="utf-8")
        self.assertIn("../SKILL.md", err_text)

        for md_path in (
            TO_TICKETS_SKILL,
            CC_ROUTING_REF,
            IMPLEMENT_SKILL,
            IMPLEMENT_ERR_REF,
            SECURITY_AUDIT_SKILL,
        ):
            content = md_path.read_text(encoding="utf-8")
            for target in MARKDOWN_LINK_RE.findall(content):
                if target.startswith(("http://", "https://", "mailto:", "file://", "conversation://")):
                    continue
                if target.startswith((".", "..")):
                    resolved = (md_path.parent / target).resolve()
                    self.assertTrue(
                        resolved.exists(),
                        msg=f"Broken relative link {target!r} in {md_path} -> {resolved}",
                    )

        ok, summary = run_routing_evaluation(
            skills_dir=REPO_ROOT / "skills",
            evals_dir=REPO_ROOT / "evals" / "cases",
        )
        self.assertTrue(ok, msg=f"Routing evaluation failed:\n{summary}")


class TestSecurityBypassContracts(unittest.TestCase):
    """[CCBYP-01], [CCBYP-02], [ERR-CCBYP-01], [EDGE-CCBYP-01]."""

    def test_ccbyp_01_cc_runbooks_mandate_from_cc_bypass_and_forbid_direct_active_phase_edit(
        self,
    ) -> None:
        for label, path in (
            ("skills/to-tickets/SKILL.md", TO_TICKETS_SKILL),
            ("command-center-routing-and-cockpit.md", CC_ROUTING_REF),
        ):
            text = path.read_text(encoding="utf-8")
            self.assertIn(CC_BYPASS_CMD, text, msg=f"{label} must mandate --from-cc bypass command")
            self.assertIn("> 🛡️ Security Gate: Bypassed", text)
            self.assertLess(
                text.index("> 🛡️ Security Gate: Bypassed"),
                text.index(CC_BYPASS_CMD),
                msg=f"{label} must emit Security Gate Bypassed blockquote alongside/before bypass CLI",
            )
            self.assertIn('activePhase: "pr"', text)
            self.assertRegex(
                text,
                r'(?i)(never|forbid|prohibit).{0,60}activePhase:\s*"pr"',
                msg=f"{label} must explicitly forbid direct activePhase: \"pr\" edits",
            )
            self.assertRegex(
                text,
                r"(?i)(?:before emitting|only after[^\n]{0,40}exits\s*`?0`?,\s*emit)[^\n]{0,60}/pr\b",
                msg=f"{label} must require CC --from-cc bypass persistence prior to /pr handoff",
            )

    def test_ccbyp_02_security_audit_step_1_4_preserves_worker_tab_bypass_without_from_cc(
        self,
    ) -> None:
        text = SECURITY_AUDIT_SKILL.read_text(encoding="utf-8")
        step1 = _extract_section(text, "Step 1: Scoping")
        step14_match = re.search(r"^4\.\s+\*\*Dual-Domain Scoping & Lean Bypass.*$", step1, re.MULTILINE)
        self.assertIsNotNone(step14_match, "Step 1 must define item 4 Dual-Domain Scoping & Lean Bypass")
        assert step14_match is not None
        step14 = step1[step14_match.start() :]
        self.assertIn(WORKER_BYPASS_CMD, step14)
        fences = _extract_bypass_fences(step14)
        self.assertEqual(len(fences), 1, msg="Step 1.4 must contain exactly one bypass command fence")
        self.assertNotIn(
            "--from-cc",
            fences[0],
            msg="Step 1.4 Lean Bypass fence must NOT append --from-cc (preserves STOP TURN)",
        )
        bypass_idx = step14.index(WORKER_BYPASS_CMD)
        skip_msg = "No public attack surface modifications detected; audit skipped."
        self.assertIn(skip_msg, step14)
        self.assertLess(bypass_idx, step14.index(skip_msg))
        self.assertRegex(step14, r"(?i)without\s+`?--from-cc`?")
        self.assertIn("STOP TURN", step14)
        self.assertIn("Recommend-and-Stop", step14)

    def test_err_ccbyp_01_atomic_commands_and_non_bypassable_overrides(self) -> None:
        for label, path in (
            ("skills/to-tickets/SKILL.md", TO_TICKETS_SKILL),
            ("command-center-routing-and-cockpit.md", CC_ROUTING_REF),
            ("skills/security-audit/SKILL.md", SECURITY_AUDIT_SKILL),
        ):
            text = path.read_text(encoding="utf-8")
            fences = _extract_bypass_fences(text)
            self.assertTrue(fences, msg=f"{label} must document the bypass command in a fenced block")
            for block in fences:
                non_comment_lines = [
                    ln for ln in block.splitlines() if ln.strip() and not ln.strip().startswith("#")
                ]
                self.assertEqual(
                    len(non_comment_lines),
                    1,
                    msg=f"{label} bypass fence must be a single standalone command: {block!r}",
                )
                cmd = non_comment_lines[0]
                self.assertFalse(
                    cmd.rstrip().endswith("\\"),
                    msg=f"{label} bypass command must not use line continuation: {cmd!r}",
                )
                for op in ("&&", "||", ";", "|"):
                    self.assertNotIn(op, cmd, msg=f"{label} chains shell operator {op!r}: {cmd}")
            for token in (
                "audit_required: true",
                "--audit",
                "--force-audit",
                "--all",
                "*.sh",
                "subprocess",
                "sqlite3",
                "tempfile",
                "hooks.json",
            ):
                self.assertIn(token, text, msg=f"{label} must preserve non-bypass token {token!r}")

    def test_edge_ccbyp_01_pr_precondition_gate_passes_after_cc_and_worker_bypass(self) -> None:
        for mode in ("cc_from_cc", "worker_lean_bypass"):
            with self.subTest(mode=mode):
                with tempfile.TemporaryDirectory() as tmp:
                    ws = Path(tmp)
                    slug = "bypass-demo"
                    sha = _init_git_repo(ws, branch=f"feat/{slug}")
                    _write_ticket(ws, slug, "01-task.md", status="resolved", commit_sha=sha)

                    render = _run_cli("render", "--feature", slug, "--root", str(ws), cwd=ws)
                    self.assertEqual(render.returncode, 0, msg=render.stderr)

                    cr_start = _run_cli(
                        "report", "code-review", "--start", "--feature", slug, "--root", str(ws), cwd=ws
                    )
                    self.assertEqual(cr_start.returncode, 0, msg=cr_start.stderr)

                    cr_pass = _run_cli(
                        "report",
                        "code-review",
                        "PASS",
                        "--summary",
                        "Clean review",
                        "--feature",
                        slug,
                        "--root",
                        str(ws),
                        cwd=ws,
                    )
                    self.assertEqual(cr_pass.returncode, 0, msg=cr_pass.stderr)

                    if mode == "cc_from_cc":
                        bypass = _run_cli(
                            "report",
                            "security-audit",
                            "PASS",
                            "--bypassed",
                            "--bypass-reason",
                            "0 attack surface files detected",
                            "--active-phase",
                            "pr",
                            "--feature",
                            slug,
                            "--from-cc",
                            "--root",
                            str(ws),
                            cwd=ws,
                        )
                        self.assertEqual(bypass.returncode, 0, msg=bypass.stderr)
                        self.assertNotIn("STOP TURN", bypass.stdout)
                        self.assertNotIn("Return to the Command Center", bypass.stdout)
                        self.assertIn(CC_CONTINUATION_NOTICE, bypass.stdout)
                    else:
                        sec_start = _run_cli(
                            "report",
                            "security-audit",
                            "--start",
                            "--feature",
                            slug,
                            "--root",
                            str(ws),
                            cwd=ws,
                        )
                        self.assertEqual(sec_start.returncode, 0, msg=sec_start.stderr)
                        bypass = _run_cli(
                            "report",
                            "security-audit",
                            "PASS",
                            "--bypassed",
                            "--bypass-reason",
                            "0 attack surface files detected",
                            "--active-phase",
                            "pr",
                            "--feature",
                            slug,
                            "--root",
                            str(ws),
                            cwd=ws,
                        )
                        self.assertEqual(bypass.returncode, 0, msg=bypass.stderr)
                        self.assertIn("STOP TURN", bypass.stdout)
                        self.assertNotIn(CC_CONTINUATION_NOTICE, bypass.stdout)

                    validate = _run_cli(
                        "resolve",
                        "--validate-phase-prerequisites",
                        "pr",
                        "--feature",
                        slug,
                        "--root",
                        str(ws),
                        cwd=ws,
                    )
                    self.assertEqual(
                        validate.returncode,
                        0,
                        msg=f"stderr={validate.stderr}\nstdout={validate.stdout}",
                    )
                    self.assertNotIn("[ERR-EXCL-02]", validate.stderr + validate.stdout)

                    pr_start = _run_cli(
                        "report", "pr", "--start", "--feature", slug, "--root", str(ws), cwd=ws
                    )
                    self.assertEqual(
                        pr_start.returncode,
                        0,
                        msg=f"stderr={pr_start.stderr}\nstdout={pr_start.stdout}",
                    )
                    self.assertNotIn("[ERR-EXCL-02]", pr_start.stderr + pr_start.stdout)

                    state: dict[str, Any] = json.loads(
                        (ws / ".scratch" / slug / "state.json").read_text(encoding="utf-8")
                    )
                    self.assertEqual(
                        state["phases"]["6"]["status"],
                        "⏭️ bypassed (0 attack surface files detected)",
                    )
                    self.assertEqual(state["phases"]["7"]["status"], "🟡 in-progress")
                    self.assertEqual(state["activePhase"], "pr")


if __name__ == "__main__":
    unittest.main()
