"""
tests/test_skill_runbook_contracts.py

Contract tests for Ticket 03 (spawner-lock-free-subagent-observability):
- [PYVERIFY-01]: Sandbox-native Python verification preference over bare `uv run pytest`
- [ERR-PYVERIFY-01]: Integrity validators pass on updated files and reject regressions
- [EDGE-PYVERIFY-01]: `UV_CACHE_DIR=/tmp/uv-cache` escape hatch preserves targeted `-k` selectors
- [CCOPTIN-01]: `implement-spawn/SKILL.md` retains `--single-wave` default and documents 1-call hands-off opt-in <= 20,000 B
- [ERR-CCOPTIN-01]: `implement-spawn/SKILL.md` preserves mandatory markers with zero retired daemon/legacy tokens
- [EDGE-CCOPTIN-01]: Hands-off opt-in documents terminal-only sync trade-off while preserving Always-Live State Rule
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.internal.verify_integrity import (
    FrontmatterValidator,
    LinkIntegrityValidator,
    ManifestValidator,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
TO_TICKETS_SKILL = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
TO_TICKETS_RESOURCES = REPO_ROOT / "skills" / "to-tickets" / "resources"
LOCAL_TICKET_TEMPLATE = TO_TICKETS_RESOURCES / "ticket-template-local.md"
GITHUB_TICKET_TEMPLATE = TO_TICKETS_RESOURCES / "ticket-template-github.md"
IMPLEMENT_SPAWN_SKILL = REPO_ROOT / "skills" / "implement-spawn" / "SKILL.md"


def _markdown_body_bytes(text: str) -> int:
    parts = text.split("---", 2)
    if len(parts) != 3:
        raise AssertionError("Missing YAML frontmatter delimiters")
    return len(parts[2].lstrip("\r\n").encode("utf-8"))


def _extract_section(text: str, heading: str, stop_heading: str) -> str:
    start = text.find(heading)
    if start == -1:
        raise AssertionError(f"Heading {heading!r} not found")
    end = text.find(stop_heading, start + len(heading))
    if end == -1:
        raise AssertionError(f"Stop heading {stop_heading!r} not found after {heading!r}")
    return text[start:end]


def _extract_verification_line(text: str, label: str) -> str:
    for line in text.splitlines():
        if "**Verification:**" in line:
            return line
    raise AssertionError(f"{label} is missing a '**Verification:**' line")


class TestPythonSandboxVerificationContracts(unittest.TestCase):
    """[PYVERIFY-01], [ERR-PYVERIFY-01], [EDGE-PYVERIFY-01]."""

    def test_pyverify_01_to_tickets_and_templates_prefer_sandbox_native_python_runners(self) -> None:
        """[PYVERIFY-01] to-tickets SKILL.md and both ticket templates prefer sandbox-native Python verification over bare uv run pytest."""
        targets: tuple[tuple[str, Path], ...] = (
            ("skills/to-tickets/SKILL.md", TO_TICKETS_SKILL),
            ("skills/to-tickets/resources/ticket-template-local.md", LOCAL_TICKET_TEMPLATE),
            ("skills/to-tickets/resources/ticket-template-github.md", GITHUB_TICKET_TEMPLATE),
        )

        for label, path in targets:
            text = path.read_text(encoding="utf-8")
            ver_line = _extract_verification_line(text, label)
            for token in (
                "python3 -m unittest",
                ".venv/bin/pytest",
                "python3 -m pytest",
                "-k",
                "uv run pytest",
                "UV_CACHE_DIR=/tmp/uv-cache",
            ):
                self.assertIn(token, ver_line, msg=f"{label} **Verification:** must mention {token!r}")

            self.assertRegex(
                ver_line,
                r"(?i)(?:avoid|never|do not|don't|prohibit|ban)[^.\n]*bare\s+`?uv run pytest`?",
                msg=f"{label} must explicitly advise against bare 'uv run pytest'",
            )

        skill_ver_line = _extract_verification_line(
            TO_TICKETS_SKILL.read_text(encoding="utf-8"),
            "skills/to-tickets/SKILL.md",
        )
        self.assertIn("~/.local/share/uv/", skill_ver_line)
        self.assertIn("BypassSandbox: false", skill_ver_line)

    def test_err_pyverify_01_integrity_validators_pass_and_reject_regressions(self) -> None:
        """[ERR-PYVERIFY-01] Real validators pass with zero errors, keep to-tickets <= 24,000 B & markers intact, and reject regressions."""
        skill_text = TO_TICKETS_SKILL.read_text(encoding="utf-8")
        body_bytes = _markdown_body_bytes(skill_text)
        self.assertLessEqual(body_bytes, 24000, msg=f"skills/to-tickets/SKILL.md body {body_bytes} > 24000 bytes")

        for marker in (
            "[UP-01]",
            "[UP-02]",
            "[UP-03]",
            "[OWN-01]",
            "[SEAM-MUTEX-01]",
            "[CLONE-01]",
            "Cohesive Slice Sizing",
            "#symbol",
            "Model Tier",
            "## Completion Protocol",
        ):
            self.assertIn(marker, skill_text, msg=f"skills/to-tickets/SKILL.md missing required marker {marker!r}")

        for label, tmpl_path in (
            ("ticket-template-local.md", LOCAL_TICKET_TEMPLATE),
            ("ticket-template-github.md", GITHUB_TICKET_TEMPLATE),
        ):
            tmpl_text = tmpl_path.read_text(encoding="utf-8")
            for marker in ("#symbol", "**Model Tier:**", "Cohesive Slice Sizing", "## Completion Protocol"):
                self.assertIn(marker, tmpl_text, msg=f"{label} missing required marker {marker!r}")

        fm_errors = FrontmatterValidator().validate_skill(TO_TICKETS_SKILL)
        self.assertEqual(fm_errors, [], msg=f"FrontmatterValidator failed on to-tickets: {fm_errors}")

        scanned, tmpl_errors = ManifestValidator().validate_ticket_templates(TO_TICKETS_RESOURCES)
        self.assertEqual(scanned, 2)
        self.assertEqual(tmpl_errors, [], msg=f"ManifestValidator failed on ticket templates: {tmpl_errors}")

        _, _, link_errors = LinkIntegrityValidator().validate_all(REPO_ROOT)
        self.assertEqual(link_errors, [], msg=f"LinkIntegrityValidator reported errors: {link_errors}")

        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "internal" / "verify_integrity.py")],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"verify_integrity.py failed:\n{proc.stdout}\n{proc.stderr}")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            oversized_skill = tmp_root / "to-tickets" / "SKILL.md"
            oversized_skill.parent.mkdir(parents=True, exist_ok=True)
            oversized_skill.write_text(skill_text + ("\n" + ("x" * 12000)), encoding="utf-8")
            size_errs = FrontmatterValidator().validate_skill(oversized_skill)
            self.assertTrue(
                any(err.category == "SKILL_BODY_SIZE_EXCEEDED" for err in size_errs),
                msg=f"Expected SKILL_BODY_SIZE_EXCEEDED for oversized skill, got {size_errs}",
            )

            bad_res = tmp_root / "resources"
            bad_res.mkdir(parents=True, exist_ok=True)
            broken_local = LOCAL_TICKET_TEMPLATE.read_text(encoding="utf-8").replace("**Verification:**", "Verification:")
            (bad_res / "ticket-template-local.md").write_text(broken_local, encoding="utf-8")
            (bad_res / "ticket-template-github.md").write_text(
                GITHUB_TICKET_TEMPLATE.read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            _, bad_tmpl_errs = ManifestValidator().validate_ticket_templates(bad_res)
            self.assertTrue(
                any(err.category == "TEMPLATE_MISSING_METADATA" for err in bad_tmpl_errs),
                msg=f"Expected TEMPLATE_MISSING_METADATA for unbolded Verification key, got {bad_tmpl_errs}",
            )

    def test_edge_pyverify_01_uv_cache_dir_escape_hatch_requires_targeted_selector_and_bans_whole_suite(self) -> None:
        """[EDGE-PYVERIFY-01] UV_CACHE_DIR=/tmp/uv-cache escape hatch requires targeted -k selector and --maxfail=1 while banning whole-suite runners."""
        targets: tuple[tuple[str, Path], ...] = (
            ("skills/to-tickets/SKILL.md", TO_TICKETS_SKILL),
            ("skills/to-tickets/resources/ticket-template-local.md", LOCAL_TICKET_TEMPLATE),
            ("skills/to-tickets/resources/ticket-template-github.md", GITHUB_TICKET_TEMPLATE),
        )

        uv_targeted_pattern = re.compile(
            r"UV_CACHE_DIR=/tmp/uv-cache\s+uv run pytest\s+<file>\s+-k\s+\"<tag>\"\s+--maxfail=1"
        )
        whole_suite_ban_pattern = re.compile(
            r"(?i)broad repository(?:-wide)? test suites?(?:/global scripts)?(?:\s+are)?\s+(?:strictly\s+)?prohibited"
        )

        for label, path in targets:
            ver_line = _extract_verification_line(path.read_text(encoding="utf-8"), label)
            self.assertRegex(
                ver_line,
                uv_targeted_pattern,
                msg=f"{label} must pair UV_CACHE_DIR=/tmp/uv-cache with targeted '-k \"<tag>\" --maxfail=1'",
            )
            self.assertRegex(
                ver_line,
                whole_suite_ban_pattern,
                msg=f"{label} must continue prohibiting broad repository test suites",
            )


class TestImplementSpawnHandsOffOptInContracts(unittest.TestCase):
    """[CCOPTIN-01], [ERR-CCOPTIN-01], [EDGE-CCOPTIN-01]."""

    def test_ccoptin_01_per_wave_default_and_hands_off_serial_opt_in_within_20kb_budget(self) -> None:
        """[CCOPTIN-01] implement-spawn/SKILL.md keeps --single-wave default, documents 1-call hands-off opt-in, and stays <= 20,000 B."""
        text = IMPLEMENT_SPAWN_SKILL.read_text(encoding="utf-8")
        body_bytes = _markdown_body_bytes(text)
        self.assertLessEqual(
            body_bytes,
            20000,
            msg=f"skills/implement-spawn/SKILL.md body {body_bytes} > 20,000 bytes",
        )

        cc_sync_section = _extract_section(
            text,
            "### Per-Wave Command Center Sync",
            "### Unified In-Process Auto-Watch Protocol",
        )
        self.assertIn(
            ".agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --single-wave --feature <slug>",
            cc_sync_section,
        )
        self.assertIn(
            ".agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>",
            cc_sync_section,
        )
        self.assertRegex(
            cc_sync_section,
            r"(?is)default[^.\n]*--single-wave|--single-wave[^.\n]*default",
            msg="Per-Wave Command Center Sync must designate --single-wave as the default CC invocation",
        )
        self.assertRegex(
            cc_sync_section,
            r"(?is)opt-?in[^.\n]*(?:1-call\s+)?hands-off\s+serial|hands-off\s+serial[^.\n]*opt-?in",
            msg="Per-Wave Command Center Sync must explicitly document the opt-in 1-call hands-off serial mode",
        )
        self.assertRegex(
            cc_sync_section,
            r"(?is)omit(?:ting)?\s+`?--single-wave`?[^.\n]*DAG_COMPLETE",
            msg="Hands-off opt-in must explain omitting --single-wave until DAG_COMPLETE",
        )

    def test_err_ccoptin_01_preserves_mandatory_markers_and_forbids_retired_tokens(self) -> None:
        """[ERR-CCOPTIN-01] implement-spawn/SKILL.md retains all mandatory markers with zero retired daemon or legacy model tokens."""
        text = IMPLEMENT_SPAWN_SKILL.read_text(encoding="utf-8")
        lowered = text.lower()

        for marker in (
            "Unified In-Process Auto-Watch",
            "Per-Wave Command Center Sync",
            "Maintenance-Only Fallback",
            'workspace: "share"',
            "Lazy Verifier Activation",
            "@author",
            "@verifier",
            "Must Not Touch",
            "Canonical CC Progress Card",
            "Always-Live State Rule",
            "SINGLE_WAVE_COMPLETE",
            "DAG_COMPLETE",
            "update_steps",
            "update_focus",
            "WaitMsBeforeAsync: 5000",
            "BypassSandbox: true",
            "> 8",
            "run_workflow",
            "parallel()",
            ".agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>",
            ".agents/plugins/agy-matt/scripts/agy-matt spawn --watch --single-wave --feature <slug>",
            ".agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>",
            ".agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --single-wave --feature <slug>",
            ".agents/plugins/agy-matt/scripts/agy-matt reconcile",
            ".agents/plugins/agy-matt/scripts/agy-matt claim",
            ".agents/plugins/agy-matt/scripts/agy-matt resolve",
            "- 📊 **Progress**: `X/N resolved` · `Y in-progress`",
            "- 🛠️ **Active**: [`<NN>: <Title>`](conversation://<uuid>)",
            "- 📁 **Task Graph**: [`.scratch/<slug>/task-graph.md`](file:///<abs-path>/.scratch/<slug>/task-graph.md)",
        ):
            self.assertIn(marker, text, msg=f"skills/implement-spawn/SKILL.md missing required marker {marker!r}")

        for phrase in ("maintenance-only fallback", "bugfixes only", "zero new parallel-orchestration features"):
            self.assertIn(phrase, lowered, msg=f"skills/implement-spawn/SKILL.md missing required phrase {phrase!r}")

        for retired in (
            "detached OS",
            "OS-detached",
            "[AUTO-SPAWN-BG-01]",
            "AGY_DETACH_WATCHER",
            "watch_for_signals",
            "_run_native_watch_after_spawn",
            "--model=flash",
        ):
            self.assertNotIn(retired, text, msg=f"skills/implement-spawn/SKILL.md contains retired token {retired!r}")

        self.assertNotRegex(text, r"(?i)default:\s*`?flash`?")
        self.assertEqual(FrontmatterValidator().validate_skill(IMPLEMENT_SPAWN_SKILL), [])

    def test_edge_ccoptin_01_hands_off_terminal_sync_tradeoff_preserves_always_live_state_rule(self) -> None:
        """[EDGE-CCOPTIN-01] Hands-off opt-in states terminal DAG_COMPLETE sync trade-off while preserving Always-Live State Rule."""
        text = IMPLEMENT_SPAWN_SKILL.read_text(encoding="utf-8")
        cc_sync_section = _extract_section(
            text,
            "### Per-Wave Command Center Sync",
            "### Unified In-Process Auto-Watch Protocol",
        )

        self.assertRegex(
            cc_sync_section,
            r"(?is)update_steps[^.\n]*Canonical CC Progress Card[^.\n]*(?:terminal\s+`?DAG_COMPLETE`?|`?DAG_COMPLETE`?\s+wakeup)[^.\n]*(?:rather than|instead of)\s+per\s+wave",
            msg="Hands-off opt-in must state update_steps / Canonical CC Progress Card sync occurs at terminal DAG_COMPLETE rather than per wave",
        )

        always_live_idx = cc_sync_section.find("#### Always-Live State Rule")
        self.assertNotEqual(always_live_idx, -1, msg="Always-Live State Rule heading missing")
        always_live_block = cc_sync_section[always_live_idx:]
        self.assertIn(
            ".agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>",
            always_live_block,
        )
        self.assertRegex(
            always_live_block,
            r"(?i)MUST run\s+`\.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>`\s+first",
            msg="Always-Live State Rule must continue requiring agy-matt status --json before rendering progress",
        )
        self.assertRegex(
            always_live_block,
            r"(?is)prohibited from recycling[^.\n]*conversation://",
            msg="Always-Live State Rule must continue prohibiting recycling stale conversation:// links",
        )


if __name__ == "__main__":
    unittest.main()
