"""
tests/test_agy_matt_renderer.py

Public-seam behavior tests for the Pure Unidirectional Three-Stage Dashboard Renderer
(`scripts/agy_matt/renderer.py`):
- [RENDER-01] Pure unidirectional three-stage cockpit rendering from state.json and ticket frontmatter
- [RENDER-02] Unidirectional overwrite immunity against corrupted or manually edited task-graph.md
- [RENDER-03] Terminal Stage III — Completed & Shipped header when all tickets are resolved and Phase 7 passes
- [ERR-RENDER-01] Empty ticket directory rejection (ScaffoldEmptyError) and atomic write IO failure safety
- [EDGE-RENDER-01] Byte-identical idempotent rendering and Markdown pipe escaping in titles/deliverables
- [EDGE-RENDER-02] Repeated phase reports/renders preserve Status and Deliverable column integrity without swap/reset
- [EDGE-RENDER-03] Legacy state loaded with stripped Phase 8 renders clean three-stage cockpit
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.agy_matt.renderer import (
    ScaffoldEmptyError,
    render_task_graph,
    write_task_graph,
)
from scripts.agy_matt.state import (
    FeatureState,
    PathConfinementError,
    PhaseState,
    TicketState,
    save_state,
)


def _split_unescaped_cells(row: str) -> list[str]:
    """Split a Markdown table row on unescaped '|' characters and return inner cells."""
    stripped = row.strip()
    assert stripped.startswith("|") and stripped.endswith("|"), f"Malformed row boundaries: {row!r}"
    # Replace escaped pipes temporarily so splitting only targets structural column delimiters
    sentinel = "\x00PIPE\x00"
    normalized = stripped.replace(r"\|", sentinel)
    raw_parts = normalized.split("|")[1:-1]
    return [part.replace(sentinel, r"\|").strip() for part in raw_parts]


def _make_phases(
    *,
    p4_status: str = "🟡 in-progress (1/4 resolved)",
    p5: PhaseState | None = None,
    p6: PhaseState | None = None,
    p7: PhaseState | None = None,
) -> dict[str, PhaseState]:
    return {
        "1": PhaseState(status="✅ completed", deliverable="`GLOSSARY.md`, `docs/adr/`"),
        "2": PhaseState(status="✅ completed", deliverable="`.scratch/demo-feat/spec.md`"),
        "3": PhaseState(status="✅ completed", deliverable="`.scratch/demo-feat/issues/*.md`"),
        "4": PhaseState(status=p4_status, deliverable="Verified Commits on HEAD"),
        "5": p5
        or PhaseState(
            status="⬜ pending",
            deliverable="`.scratch/demo-feat/code-review.md`",
            verdict=None,
            fixLoopCount=0,
        ),
        "6": p6
        or PhaseState(
            status="⬜ pending",
            deliverable="`.scratch/demo-feat/security-audit.md`",
            verdict=None,
            fixLoopCount=0,
        ),
        "7": p7
        or PhaseState(
            status="⬜ pending",
            deliverable="Draft PR & Spec Reconciliation",
            verdict=None,
            fixLoopCount=0,
        ),
    }


def _write_ticket_md(
    issues_dir: Path,
    filename: str,
    tid: str,
    title: str,
    status: str,
    blockers: str = "None",
    verified_commit: str | None = None,
) -> Path:
    lines = [
        f"# {tid}: {title}",
        "",
        f"**Status:** {status}",
    ]
    if verified_commit:
        lines.append(f"**Verified Commit:** {verified_commit}")
    lines.extend(
        [
            f"**Blocked by:** {blockers}",
            f"**Seam:** scripts/agy_matt/example.py#fn_{tid}",
            "",
            "## What to build:",
            "Implement vertical slice.",
            "",
        ]
    )
    path = issues_dir / filename
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


class TestDashboardRenderer(unittest.TestCase):
    def test_render_01_three_stage_cockpit_column_counts_titles_and_short_shas(self) -> None:
        """[RENDER-01] Renders 3-stage cockpit with exact 5-column alignment, intact titles, 7-char SHAs, and issues/ links."""
        sha_full = "a480929f1234567890abcdef1234567890abcdef"
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "demo-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            _write_ticket_md(
                issues_dir,
                "01-core-store.md",
                "01",
                "Feature State Store",
                "resolved",
                "None",
                verified_commit=sha_full,
            )
            _write_ticket_md(
                issues_dir,
                "02-dag-parser.md",
                "02",
                "Comma-Safe DAG Parser",
                "in-progress",
                "01",
            )
            _write_ticket_md(
                issues_dir,
                "03-pure-renderer.md",
                "03",
                "Pure Unidirectional Renderer",
                "ready-for-agent",
                "01",
            )
            _write_ticket_md(
                issues_dir,
                "04-cli-shims.md",
                "04",
                "Unified CLI and Thin Shims",
                "blocked",
                "02, 03",
            )

            state = FeatureState(
                schemaVersion=2,
                feature="demo-feat",
                title="Demo Modular Runtime",
                mission="Deliver pure unidirectional rendering.",
                branch="feat/demo-feat",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:15:00Z",
                activePhase="implementation",
                phases=_make_phases(p4_status="🟡 in-progress (1/4 resolved)"),
                tickets={
                    "01": TicketState(
                        file="01-core-store.md",
                        title="Feature State Store",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#load_state",
                        status="resolved",
                        commitSha=sha_full,
                        resolvedAt="2026-11-26T12:05:00Z",
                    ),
                    "02": TicketState(
                        file="02-dag-parser.md",
                        title="Comma-Safe DAG Parser",
                        blockers=["01"],
                        seam="scripts/agy_matt/dag.py#validate_dag",
                        status="in-progress",
                        claimedBy="worker-2",
                        claimedAt="2026-11-26T12:10:00Z",
                    ),
                    "03": TicketState(
                        file="03-pure-renderer.md",
                        title="Pure Unidirectional Renderer",
                        blockers=["01"],
                        seam="scripts/agy_matt/renderer.py#render_task_graph",
                        status="ready-for-agent",
                    ),
                    "04": TicketState(
                        file="04-cli-shims.md",
                        title="Unified CLI and Thin Shims",
                        blockers=["02", "03"],
                        seam="scripts/agy_matt/cli.py#main",
                        status="blocked",
                    ),
                },
                reviewedCommits=[sha_full],
            )
            save_state(feat_dir, state)

            rendered = render_task_graph(feat_dir)

            self.assertIn("# 🧭 Task Graph: Demo Modular Runtime", rendered)
            self.assertIn("> **Mission**: Deliver pure unidirectional rendering.", rendered)
            self.assertIn("> **Current Stage**: Stage II — Implementation Swarm (1/4 resolved)", rendered)
            self.assertIn("## Stage I: Inception & Architecture (Command Center)", rendered)
            self.assertIn("## Stage II: Implementation Swarm", rendered)
            self.assertIn("*Progress: 🟡 1 dari 4 tiket selesai*", rendered)
            self.assertIn("## Stage III: Verification & Delivery (Evaluation Pipeline)", rendered)
            self.assertNotIn("## Stage IV", rendered)
            self.assertNotIn("`/retro`", rendered)
            self.assertIn("| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |", rendered)
            # Default pruned output omits Mermaid DAG block
            self.assertNotIn("```mermaid", rendered)

            # Verify every table row across the entire cockpit has exactly 5 columns
            table_rows = [line for line in rendered.splitlines() if line.lstrip().startswith("|")]
            self.assertGreaterEqual(len(table_rows), 15)
            for row in table_rows:
                cells = _split_unescaped_cells(row)
                self.assertEqual(len(cells), 5, f"Expected 5 columns in row: {row!r}")

            # Verify Ticket 01 (resolved), 02 (in-progress), 03 (frontier), 04 (blocked)
            row_by_ticket = {}
            for row in table_rows:
                cells = _split_unescaped_cells(row)
                if cells[0].startswith("["):
                    row_by_ticket[cells[0]] = cells

            r01 = row_by_ticket["[01](issues/01-core-store.md)"]
            self.assertEqual(r01[1], "Feature State Store")
            self.assertEqual(r01[3], "✅ resolved")
            self.assertEqual(r01[4], "a480929")
            self.assertNotEqual(r01[4], "-")
            self.assertNotEqual(r01[4], sha_full)

            # Falsify Title-overwrite regression for in-progress ticket
            r02 = row_by_ticket["[02](issues/02-dag-parser.md)"]
            self.assertEqual(r02[1], "Comma-Safe DAG Parser")
            self.assertNotIn("in-progress", r02[1].lower())
            self.assertEqual(r02[2], "01")
            self.assertEqual(r02[3], "🟡 in-progress")
            self.assertEqual(r02[4], "-")

            r03 = row_by_ticket["[03](issues/03-pure-renderer.md)"]
            self.assertEqual(r03[1], "Pure Unidirectional Renderer")
            self.assertEqual(r03[3], "ready-for-agent")
            self.assertEqual(r03[4], "-")

            r04 = row_by_ticket["[04](issues/04-cli-shims.md)"]
            self.assertEqual(r04[1], "Unified CLI and Thin Shims")
            self.assertEqual(r04[2], "02, 03")
            self.assertEqual(r04[3], "blocked")
            self.assertEqual(r04[4], "-")

            # Verify Active Frontier relative issues/ links
            frontier_section = rendered.split("### 🎯 Active Frontier")[1].split("### Status Progress Table")[0]
            self.assertIn("[02: Comma-Safe DAG Parser](issues/02-dag-parser.md)", frontier_section)
            self.assertIn("[03: Pure Unidirectional Renderer](issues/03-pure-renderer.md)", frontier_section)
            self.assertNotIn("04-cli-shims.md", frontier_section)

            # Optional include_mermaid=True renders valid closed Mermaid graph TD block
            with_mermaid = render_task_graph(feat_dir, include_mermaid=True)
            self.assertIn("```mermaid", with_mermaid)
            self.assertIn("graph TD", with_mermaid)
            self.assertIn("T01 --> T02", with_mermaid)
            self.assertIn("T02 --> T04", with_mermaid)
            self.assertIn("T03 --> T04", with_mermaid)
            self.assertEqual(with_mermaid.count("subgraph "), with_mermaid.count("\n  end"))

    def test_render_02_unidirectional_ignores_corrupted_prior_task_graph(self) -> None:
        """[RENDER-02] Corrupted 9-col Phase 7, overwritten Title, and stale manual edits are ignored and atomically replaced."""
        sha_full = "95ac9ed1234567890abcdef1234567890abcdef0"
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "corrupt-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            _write_ticket_md(
                issues_dir,
                "01-first.md",
                "01",
                "First Authoritative Slice",
                "resolved",
                "None",
                verified_commit=sha_full,
            )
            _write_ticket_md(
                issues_dir,
                "02-second.md",
                "02",
                "Second Authoritative Slice",
                "in-progress",
                "01",
            )

            state = FeatureState(
                schemaVersion=2,
                feature="corrupt-feat",
                title="Corrupt Recovery Test",
                mission="Prove unidirectional override.",
                branch="feat/corrupt-feat",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:20:00Z",
                activePhase="implementation",
                phases=_make_phases(
                    p4_status="🟡 in-progress (1/2 resolved)",
                    p5=PhaseState(status="⬜ pending", deliverable="`.scratch/corrupt-feat/code-review.md`"),
                    p7=PhaseState(status="⬜ pending", deliverable="Draft PR & Spec Reconciliation"),
                ),
                tickets={
                    "01": TicketState(
                        file="01-first.md",
                        title="First Authoritative Slice",
                        blockers=[],
                        seam="scripts/agy_matt/a.py#a",
                        status="resolved",
                        commitSha=sha_full,
                    ),
                    "02": TicketState(
                        file="02-second.md",
                        title="Second Authoritative Slice",
                        blockers=["01"],
                        seam="scripts/agy_matt/b.py#b",
                        status="in-progress",
                        claimedBy="worker-b",
                    ),
                },
                reviewedCommits=[sha_full],
            )
            state_path = save_state(feat_dir, state)
            state_bytes_before = state_path.read_bytes()

            # Write a heavily corrupted task-graph.md simulating vault-authoritative-sync failures
            tg_path = feat_dir / "task-graph.md"
            tg_path.write_text(
                "# Broken Title\n"
                "| [01](issues/01-first.md) | Wrong Title | None | ⬜ pending | - |\n"
                "| [02](issues/02-second.md) | 🟡 in-progress | 01 | ✅ resolved | badsha |\n"
                "| 5 | Two-Axis Code Review | `.scratch/corrupt-feat/code-review.md` | `/code-review` | ✅ completed |\n"
                "| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR | extra6 | extra7 | extra8 | extra9 |\n",
                encoding="utf-8",
            )
            # Even with chmod 000 on task-graph.md (unreadable!), write_task_graph must NOT read it and succeeds via os.replace
            if os.geteuid() != 0:
                os.chmod(tg_path, 0o000)

            try:
                written_path = write_task_graph(feat_dir)
            finally:
                if tg_path.exists() and os.geteuid() != 0:
                    os.chmod(tg_path, 0o644)

            self.assertEqual(written_path, tg_path)
            self.assertEqual(state_path.read_bytes(), state_bytes_before)
            self.assertEqual([p.name for p in feat_dir.iterdir() if ".tmp" in p.name], [])

            regenerated = tg_path.read_text(encoding="utf-8")
            self.assertNotIn("extra6", regenerated)
            self.assertNotIn("Wrong Title", regenerated)
            self.assertIn("| [01](issues/01-first.md) | First Authoritative Slice | None | ✅ resolved | 95ac9ed |", regenerated)
            self.assertIn("| [02](issues/02-second.md) | Second Authoritative Slice | 01 | 🟡 in-progress | - |", regenerated)
            self.assertIn("| 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |", regenerated)

            for row in [l for l in regenerated.splitlines() if l.lstrip().startswith("|")]:
                self.assertEqual(len(_split_unescaped_cells(row)), 5, f"Row column mismatch: {row!r}")

    def test_err_render_01_empty_issues_and_readonly_directory_safety(self) -> None:
        """[ERR-RENDER-01] Empty issues/ raises ScaffoldEmptyError; chmod 555 / OSError fails cleanly preserving prior task-graph.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "empty-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            # Non-ticket README.md should not count as a ticket
            (issues_dir / "README.md").write_text("# Notes\n", encoding="utf-8")

            state = FeatureState(
                schemaVersion=2,
                feature="empty-feat",
                title="Empty Feat",
                mission="Test empty scaffold rejection.",
                branch="feat/empty-feat",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:00:00Z",
                activePhase="tickets",
                phases=_make_phases(p4_status="🟡 in-progress (0/0 resolved)"),
                tickets={},
                reviewedCommits=[],
            )
            state_path = save_state(feat_dir, state)
            state_bytes_before = state_path.read_bytes()

            prior_tg = feat_dir / "task-graph.md"
            prior_tg.write_text("# Existing Sentinel\n", encoding="utf-8")

            with self.assertRaises(ScaffoldEmptyError) as ctx_empty:
                render_task_graph(feat_dir)
            self.assertIn("[ERR-SCAFFOLD-EMPTY]", str(ctx_empty.exception))

            with self.assertRaises(ScaffoldEmptyError):
                write_task_graph(feat_dir)
            self.assertEqual(prior_tg.read_text(encoding="utf-8"), "# Existing Sentinel\n")
            self.assertEqual(state_path.read_bytes(), state_bytes_before)

            # Now populate a valid ticket and test read-only directory OSError safety
            _write_ticket_md(issues_dir, "01-seed.md", "01", "Seed Ticket", "ready-for-agent")
            sentinel_content = "# Pre-Existing Valid Cockpit\n"
            prior_tg.write_text(sentinel_content, encoding="utf-8")

            if os.geteuid() != 0:
                os.chmod(feat_dir, 0o555)
                try:
                    with self.assertRaises(OSError):
                        write_task_graph(feat_dir)
                finally:
                    os.chmod(feat_dir, 0o755)

                self.assertEqual(prior_tg.read_text(encoding="utf-8"), sentinel_content)
                self.assertEqual([p.name for p in feat_dir.iterdir() if ".tmp" in p.name], [])

            # Also verify atomic cleanup when os.replace raises OSError
            with patch("scripts.agy_matt.renderer.os.replace", side_effect=OSError("simulated replace failure")):
                with self.assertRaises(OSError):
                    write_task_graph(feat_dir)
            self.assertEqual(prior_tg.read_text(encoding="utf-8"), sentinel_content)
            self.assertEqual([p.name for p in feat_dir.iterdir() if ".tmp" in p.name], [])

    def test_edge_render_01_pipe_escaping_and_byte_identical_idempotency(self) -> None:
        """[EDGE-RENDER-01] Escapes pipes in titles/deliverables preserving 5 columns and produces byte-identical consecutive renders."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "pipe-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            tricky_title = "Auth | Token, `v2` | Edge"
            tricky_deliverable = "`.scratch/pipe-feat/review | v1.md`, `notes`"
            _write_ticket_md(issues_dir, "01-auth.md", "01", tricky_title, "in-progress", "None")

            state = FeatureState(
                schemaVersion=2,
                feature="pipe-feat",
                title="Pipe & Backtick Test",
                mission="Test escaping & determinism.",
                branch="feat/pipe-feat",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:00:00Z",
                activePhase="implementation",
                phases=_make_phases(
                    p4_status="🟡 in-progress (0/1 resolved)",
                    p5=PhaseState(status="⬜ pending", deliverable=tricky_deliverable),
                ),
                tickets={
                    "01": TicketState(
                        file="01-auth.md",
                        title=tricky_title,
                        blockers=[],
                        seam="scripts/agy_matt/auth.py#verify",
                        status="in-progress",
                        claimedBy="worker-1",
                    ),
                },
                reviewedCommits=[],
            )
            save_state(feat_dir, state)

            first = render_task_graph(feat_dir)
            second = render_task_graph(feat_dir)
            self.assertEqual(first.encode("utf-8"), second.encode("utf-8"))

            first_m = render_task_graph(feat_dir, include_mermaid=True)
            second_m = render_task_graph(feat_dir, include_mermaid=True)
            self.assertEqual(first_m.encode("utf-8"), second_m.encode("utf-8"))

            self.assertIn(r"Auth \| Token, `v2` \| Edge", first)
            self.assertIn(r"`.scratch/pipe-feat/review \| v1.md`, `notes`", first)

            for row in [l for l in first.splitlines() if l.lstrip().startswith("|")]:
                self.assertEqual(len(_split_unescaped_cells(row)), 5, f"Unescaped pipe broke columns: {row!r}")

    def test_edge_render_02_repeated_renders_preserve_stage_iii_columns_without_swap_or_reset(self) -> None:
        """[EDGE-RENDER-02] Repeated renders preserve Phase 5 Status/Deliverable columns and Phase 6/7 states without swap or reset."""
        sha_full = "204a1ac9876543210fedcba9876543210fedcba9"
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "eval-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            _write_ticket_md(
                issues_dir,
                "01-done.md",
                "01",
                "Completed Slice",
                "resolved",
                "None",
                verified_commit=sha_full,
            )

            state = FeatureState(
                schemaVersion=2,
                feature="eval-feat",
                title="Evaluation Pipeline Integrity",
                mission="Preserve Stage III statuses and deliverables.",
                branch="feat/eval-feat",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T13:00:00Z",
                activePhase="security-audit",
                phases=_make_phases(
                    p4_status="✅ completed (1/1 resolved)",
                    p5=PhaseState(
                        status="✅ completed",
                        deliverable="`.scratch/eval-feat/code-review.md`",
                        verdict="PASS",
                        fixLoopCount=0,
                    ),
                    p6=PhaseState(
                        status="⏳ ready-for-audit",
                        deliverable="`.scratch/eval-feat/security-audit.md`",
                        verdict=None,
                        fixLoopCount=0,
                    ),
                    p7=PhaseState(
                        status="⬜ pending",
                        deliverable="Draft PR & Spec Reconciliation",
                        verdict=None,
                        fixLoopCount=0,
                    ),
                ),
                tickets={
                    "01": TicketState(
                        file="01-done.md",
                        title="Completed Slice",
                        blockers=[],
                        seam="scripts/agy_matt/done.py#ok",
                        status="resolved",
                        commitSha=sha_full,
                    ),
                },
                reviewedCommits=[sha_full],
            )
            save_state(feat_dir, state)

            outputs: list[str] = []
            for _ in range(3):
                write_task_graph(feat_dir)
                outputs.append((feat_dir / "task-graph.md").read_text(encoding="utf-8"))

            self.assertEqual(outputs[0], outputs[1])
            self.assertEqual(outputs[1], outputs[2])

            rendered = outputs[0]
            self.assertIn("> **Current Stage**: Stage III — Verification & Delivery (1/1 resolved)", rendered)
            self.assertIn("*(None — all tickets resolved)*", rendered)

            phase_rows: dict[str, list[str]] = {}
            for line in rendered.splitlines():
                if line.lstrip().startswith("|"):
                    cells = _split_unescaped_cells(line)
                    if cells[0] in {"5", "6", "7", "8"}:
                        phase_rows[cells[0]] = cells

            self.assertEqual(
                phase_rows["5"],
                ["5", "Two-Axis Code Review", "✅ completed", "`/code-review`", "`.scratch/eval-feat/code-review.md`"],
            )
            self.assertEqual(
                phase_rows["6"],
                [
                    "6",
                    "Semantic Security Audit (optional / attack-surface dependent)",
                    "⏳ ready-for-audit",
                    "`/security-audit`",
                    "`.scratch/eval-feat/security-audit.md`",
                ],
            )
            self.assertEqual(
                phase_rows["7"],
                ["7", "Pull Request & Sync", "⬜ pending", "`/pr`", "Draft PR & Spec Reconciliation"],
            )

    def test_edge_render_legacy_titled_blockers_fix_loop_and_mermaid_brackets(self) -> None:
        """Handles legacy comma-titled blockers, fix-loop subrow, Stage III Completed & Shipped header, and brackets in Mermaid labels."""
        sha_full = "69b4ba90123456789abcdef0123456789abcdef0"
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "edge-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            _write_ticket_md(
                issues_dir,
                "01-prune.md",
                "01",
                "[PRUNE] Excise Legacy Shims",
                "resolved",
                "None",
                verified_commit=sha_full,
            )
            _write_ticket_md(
                issues_dir,
                "02-combo.md",
                "02",
                "Downstream Engine",
                "ready-for-agent",
                "01: [PRUNE] Excise, Legacy, and Shims",
            )

            state = FeatureState(
                schemaVersion=2,
                feature="edge-feat",
                title="Edge Features",
                mission="Verify fix-loop and legacy blocker resilience.",
                branch="feat/edge-feat",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T13:10:00Z",
                activePhase="fix",
                phases=_make_phases(
                    p4_status="🟡 in-progress (1/2 resolved)",
                    p5=PhaseState(
                        status="🔄 fix-loop (attempt 1/2)",
                        deliverable="`.scratch/edge-feat/code-review.md`",
                        verdict="FAIL",
                        fixLoopCount=1,
                    ),
                ),
                tickets={
                    "01": TicketState(
                        file="01-prune.md",
                        title="[PRUNE] Excise Legacy Shims",
                        blockers=[],
                        seam="scripts/agy_matt/a.py#a",
                        status="resolved",
                        commitSha=sha_full,
                    ),
                    # Ticket 02 intentionally has empty blockers in state.json to verify fallback to comma-safe disk frontmatter
                    "02": TicketState(
                        file="02-combo.md",
                        title="Downstream Engine",
                        blockers=[],
                        seam="scripts/agy_matt/b.py#b",
                        status="ready-for-agent",
                    ),
                },
                reviewedCommits=[sha_full],
            )
            save_state(feat_dir, state)

            rendered = render_task_graph(feat_dir, include_mermaid=True)
            self.assertIn("| [02](issues/02-combo.md) | Downstream Engine | 01 | ready-for-agent | - |", rendered)
            self.assertIn("| | ↳ Remediation Fix | 🟡 in-progress | `/implement fix` | Target fix scope |", rendered)
            self.assertIn('T01["01: (PRUNE) Excise Legacy Shims (Resolved)"]', rendered)
            self.assertIn("T01 --> T02", rendered)

            for row in [l for l in rendered.splitlines() if l.lstrip().startswith("|")]:
                self.assertEqual(len(_split_unescaped_cells(row)), 5, f"Row column mismatch: {row!r}")

            # Verify Stage III Completed & Shipped header when all tickets resolved and phase 7 completed
            state.tickets["02"].status = "resolved"
            state.tickets["02"].commitSha = sha_full
            state.activePhase = "pr"
            state.phases["5"] = PhaseState(status="✅ completed", deliverable="`.scratch/edge-feat/code-review.md`", verdict="PASS")
            state.phases["6"] = PhaseState(status="✅ completed", deliverable="`.scratch/edge-feat/security-audit.md`", verdict="PASS")
            state.phases["7"] = PhaseState(status="✅ completed", deliverable="Draft PR & Spec Reconciliation", verdict="PASS")
            save_state(feat_dir, state)

            shipped_rendered = render_task_graph(feat_dir)
            self.assertIn("> **Current Stage**: Stage III — Completed & Shipped (2/2 resolved)", shipped_rendered)
            self.assertNotIn("## Stage IV", shipped_rendered)
            self.assertNotIn("↳ Remediation Fix", shipped_rendered)

    def test_render_03_terminal_stage_iii_completed_and_shipped_header(self) -> None:
        """[RENDER-03] Renders Stage III — Completed & Shipped when all tickets are resolved and Phase 7 passes."""
        sha_full = "a480929f1234567890abcdef1234567890abcdef"
        for p7_case in (
            PhaseState(status="✅ completed", deliverable="Draft PR & Spec Reconciliation", verdict=None),
            PhaseState(status="🟡 in-progress", deliverable="Draft PR & Spec Reconciliation", verdict="PASS"),
        ):
            with self.subTest(p7_status=p7_case.status, p7_verdict=p7_case.verdict):
                with tempfile.TemporaryDirectory() as tmpdir:
                    feat_dir = Path(tmpdir) / ".scratch" / "shipped-feat"
                    issues_dir = feat_dir / "issues"
                    issues_dir.mkdir(parents=True)
                    _write_ticket_md(issues_dir, "01-a.md", "01", "Slice A", "resolved", verified_commit=sha_full)
                    _write_ticket_md(issues_dir, "02-b.md", "02", "Slice B", "resolved", "01", verified_commit=sha_full)
                    state = FeatureState(
                        schemaVersion=2,
                        feature="shipped-feat",
                        title="Shipped Feature",
                        mission="Ship cleanly.",
                        branch="feat/shipped-feat",
                        createdAt="2026-11-26T12:00:00Z",
                        updatedAt="2026-11-26T12:15:00Z",
                        activePhase="pr",
                        phases=_make_phases(
                            p4_status="✅ completed (2/2 resolved)",
                            p5=PhaseState(status="✅ completed", deliverable="`.scratch/shipped-feat/code-review.md`", verdict="PASS"),
                            p6=PhaseState(status="⏭️ bypassed (0 attack surface files)", deliverable="`.scratch/shipped-feat/security-audit.md`", verdict="PASS"),
                            p7=p7_case,
                        ),
                        tickets={
                            "01": TicketState(file="01-a.md", title="Slice A", blockers=[], seam="a.py#a", status="resolved", commitSha=sha_full),
                            "02": TicketState(file="02-b.md", title="Slice B", blockers=["01"], seam="b.py#b", status="resolved", commitSha=sha_full),
                        },
                        reviewedCommits=[sha_full],
                    )
                    save_state(feat_dir, state)
                    rendered = render_task_graph(feat_dir)
                    self.assertIn("> **Current Stage**: Stage III — Completed & Shipped (2/2 resolved)", rendered)
                    self.assertNotIn("## Stage IV", rendered)
                    self.assertNotIn("ready-for-retro", rendered)
                    self.assertNotIn("`/retro`", rendered)

    def test_edge_render_03_legacy_phase8_stripped_renders_clean_three_stage_cockpit(self) -> None:
        """[EDGE-RENDER-03] Legacy state.json with stripped Phase 8 renders clean 3-stage cockpit for both completed and pending Phase 7."""
        sha_full = "a480929f1234567890abcdef1234567890abcdef"
        for p7_status, expected_header in (
            ("✅ completed", "> **Current Stage**: Stage III — Completed & Shipped (1/1 resolved)"),
            ("⬜ pending", "> **Current Stage**: Stage III — Verification & Delivery (1/1 resolved)"),
        ):
            with self.subTest(p7_status=p7_status):
                with tempfile.TemporaryDirectory() as tmpdir:
                    feat_dir = Path(tmpdir) / ".scratch" / "legacy-render"
                    issues_dir = feat_dir / "issues"
                    issues_dir.mkdir(parents=True)
                    _write_ticket_md(issues_dir, "01-a.md", "01", "Slice A", "resolved", verified_commit=sha_full)
                    legacy_payload = {
                        "schemaVersion": 2,
                        "feature": "legacy-render",
                        "title": "Legacy Render",
                        "mission": "Render legacy stripped state.",
                        "branch": "feat/legacy-render",
                        "createdAt": "2026-11-26T12:00:00Z",
                        "updatedAt": "2026-11-26T12:15:00Z",
                        "activePhase": "retro",
                        "phases": {
                            "1": {"status": "✅ completed", "deliverable": "`GLOSSARY.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
                            "2": {"status": "✅ completed", "deliverable": "`.scratch/legacy-render/spec.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
                            "3": {"status": "✅ completed", "deliverable": "`.scratch/legacy-render/issues/*.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
                            "4": {"status": "✅ completed (1/1 resolved)", "deliverable": "Verified Commits on HEAD", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
                            "5": {"status": "✅ completed", "deliverable": "`.scratch/legacy-render/code-review.md`", "verdict": "PASS", "fixLoopCount": 0, "updatedAt": None},
                            "6": {"status": "✅ completed", "deliverable": "`.scratch/legacy-render/security-audit.md`", "verdict": "PASS", "fixLoopCount": 0, "updatedAt": None},
                            "7": {"status": p7_status, "deliverable": "Draft PR & Spec Reconciliation", "verdict": "PASS" if "✅" in p7_status else None, "fixLoopCount": 0, "updatedAt": None},
                            "8": {"status": "⏳ ready-for-retro", "deliverable": "Automated Checks & Hooks", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
                        },
                        "tickets": {
                            "01": {
                                "file": "01-a.md",
                                "title": "Slice A",
                                "blockers": [],
                                "seam": "a.py#a",
                                "status": "resolved",
                                "commitSha": sha_full,
                                "claimedBy": None,
                                "claimedAt": None,
                                "resolvedAt": "2026-11-26T12:05:00Z",
                                "stage": None,
                            }
                        },
                        "reviewedCommits": [sha_full],
                    }
                    (feat_dir / "state.json").write_text(json.dumps(legacy_payload, indent=2) + "\n", encoding="utf-8")

                    rendered = render_task_graph(feat_dir)
                    self.assertIn(expected_header, rendered)
                    self.assertNotIn("## Stage IV", rendered)
                    self.assertNotIn("`/retro`", rendered)
                    self.assertNotIn("ready-for-retro", rendered)

    def test_in_memory_feature_state_branch_and_state_json_path_resolution(self) -> None:
        """Exercises render_task_graph(FeatureState) convenience branch and state.json path resolution."""
        empty_state = FeatureState(
            schemaVersion=2,
            feature="mem-empty",
            title="Memory Empty",
            mission="Verify empty in-memory rejection.",
            branch="feat/mem-empty",
            createdAt="2026-11-26T12:00:00Z",
            updatedAt="2026-11-26T12:00:00Z",
            activePhase="tickets",
            phases=_make_phases(p4_status="🟡 in-progress (0/0 resolved)"),
            tickets={},
            reviewedCommits=[],
        )
        with self.assertRaises(ScaffoldEmptyError) as ctx:
            render_task_graph(empty_state)
        self.assertIn("[ERR-SCAFFOLD-EMPTY]", str(ctx.exception))

        sha_upper = "ABCDEF1234567890ABCDEF1234567890ABCDEF12"
        in_mem_state = FeatureState(
            schemaVersion=2,
            feature="mem-feat",
            title="In Memory Cockpit",
            mission="Render directly from FeatureState.",
            branch="feat/mem-feat",
            createdAt="2026-11-26T12:00:00Z",
            updatedAt="2026-11-26T12:10:00Z",
            activePhase="implementation",
            phases={
                **_make_phases(
                    p4_status="🟡 in-progress (1/3 resolved)",
                    p6=PhaseState(status="   ", deliverable="   "),
                ),
            },
            tickets={
                "01": TicketState(
                    file="issues/01-prefixed.md",
                    title="Prefixed File Normalization",
                    blockers=[],
                    seam="scripts/agy_matt/a.py#a",
                    status="resolved",
                    commitSha=sha_upper,
                ),
                "02": TicketState(
                    file="   ",
                    title="Blank File Fallback",
                    blockers=["01"],
                    seam="scripts/agy_matt/b.py#b",
                    status="in-progress",
                    claimedBy="worker-2",
                ),
                "03": TicketState(
                    file="03-ready.md",
                    title="Ready Slice",
                    blockers=["02"],
                    seam="scripts/agy_matt/c.py#c",
                    status="blocked",
                ),
            },
            reviewedCommits=[sha_upper.lower()],
        )

        rendered = render_task_graph(in_mem_state, include_mermaid=True)
        self.assertIn("| [01](issues/01-prefixed.md) | Prefixed File Normalization | None | ✅ resolved | abcdef1 |", rendered)
        self.assertNotIn("issues/issues/", rendered)
        self.assertIn("| [02](issues/02.md) | Blank File Fallback | 01 | 🟡 in-progress | - |", rendered)
        self.assertIn("- [02: Blank File Fallback](issues/02.md) (🟡 in-progress)", rendered)
        self.assertIn("| 6 | Semantic Security Audit (optional / attack-surface dependent) | ⬜ pending | `/security-audit` | `.scratch/mem-feat/security-audit.md` |", rendered)
        self.assertIn("```mermaid", rendered)
        for row in [l for l in rendered.splitlines() if l.lstrip().startswith("|")]:
            self.assertEqual(len(_split_unescaped_cells(row)), 5, f"Row column mismatch: {row!r}")

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "path-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            _write_ticket_md(issues_dir, "01-only.md", "01", "Only Slice", "resolved", "None", verified_commit=sha_upper.lower())
            disk_state = FeatureState(
                schemaVersion=2,
                feature="path-feat",
                title="Path Resolution",
                mission="Accept state.json file path.",
                branch="feat/path-feat",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:10:00Z",
                activePhase="code-review",
                phases=_make_phases(p4_status="✅ completed (1/1 resolved)"),
                tickets={
                    "01": TicketState(
                        file="01-only.md",
                        title="Only Slice",
                        blockers=[],
                        seam="scripts/agy_matt/only.py#run",
                        status="resolved",
                        commitSha=sha_upper.lower(),
                    ),
                },
                reviewedCommits=[sha_upper.lower()],
            )
            state_path = save_state(feat_dir, disk_state)
            from_state_file = render_task_graph(state_path)
            self.assertIn("| [01](issues/01-only.md) | Only Slice | None | ✅ resolved | abcdef1 |", from_state_file)

    def test_fenced_plain_status_ignored_and_backslash_pipe_multiline_escaping(self) -> None:
        """Plain Status: inside fenced code blocks is ignored; even-backslash pipes and newlines preserve 5 columns."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "fence-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            # Ticket without **Status:** outside fence, but with `Status: resolved` inside a fenced snippet
            (issues_dir / "01-fenced.md").write_text(
                "# 01: Fenced Snippet Ticket\n\n"
                "**Blocked by:** None\n\n"
                "## Example\n"
                "```markdown\n"
                "Status: resolved\n"
                "```\n",
                encoding="utf-8",
            )
            _write_ticket_md(
                issues_dir,
                "02-tricky.md",
                "02",
                "Line1\r\nLine2 \\\\| Escaped\\|Pipe | Raw",
                "in-progress",
                "01",
            )

            state = FeatureState(
                schemaVersion=2,
                feature="fence-feat",
                title="Fence & Backslash Pipe",
                mission="Test fenced status isolation and backslash pipe escaping.",
                branch="feat/fence-feat",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:10:00Z",
                activePhase="fix",
                phases=_make_phases(
                    p4_status="🟡 in-progress (0/2 resolved)",
                    p5=PhaseState(status="⚠️ escalated-to-human", deliverable="Escalated\nReview", verdict="FAIL", fixLoopCount=3),
                    p6=PhaseState(status="🔄 fix-loop (attempt 1/2)", deliverable="Audit \\\\| Report\nLine2", verdict="FAIL", fixLoopCount=1),
                ),
                tickets={
                    "02": TicketState(
                        file="02-tricky.md",
                        title="Line1\r\nLine2 \\\\| Escaped\\|Pipe | Raw",
                        blockers=["01"],
                        seam="scripts/agy_matt/x.py#x",
                        status="in-progress",
                    ),
                },
                reviewedCommits=[],
            )
            save_state(feat_dir, state)

            rendered = render_task_graph(feat_dir)
            # Ticket 01 came purely from disk scan and must NOT be fooled by fenced `Status: resolved`
            self.assertIn("| [01](issues/01-fenced.md) | Fenced Snippet Ticket | None (Frontier) | ready-for-agent | - |", rendered)
            self.assertIn(r"Line1 Line2 \\\| Escaped\|Pipe \| Raw", rendered)
            self.assertIn(r"Audit \\\| Report Line2", rendered)
            # Only Phase 6 (fix-loop) renders remediation subrow; Phase 5 (escalated) does not
            self.assertEqual(rendered.count("↳ Remediation Fix"), 1)

            for row in [l for l in rendered.splitlines() if l.lstrip().startswith("|")]:
                self.assertEqual(len(_split_unescaped_cells(row)), 5, f"Row column mismatch: {row!r}")

    def test_sec01_renderer_rejects_symlinked_issues_and_tickets(self) -> None:
        """[SEC-01] render_task_graph and write_task_graph reject symlinked issues/ dir and ticket files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            outside_dir = root / "outside"
            outside_dir.mkdir()
            outside_secret = outside_dir / "01-secret.md"
            outside_secret.write_text("# 01: TOP_SECRET_EXFIL_TITLE\n**Status:** ready-for-agent\n", encoding="utf-8")

            # Case 1: Symlinked ticket file inside issues/
            feat1 = root / "ws1" / ".scratch" / "render-sec-file"
            (feat1 / "issues").mkdir(parents=True)
            (feat1 / "issues" / "01-secret.md").symlink_to(outside_secret)
            save_state(
                feat1,
                FeatureState(
                    schemaVersion=2,
                    feature="render-sec-file",
                    title="Render Sec File",
                    mission="Test",
                    branch="feat/sec",
                    createdAt="2026-11-26T12:00:00Z",
                    updatedAt="2026-11-26T12:00:00Z",
                    activePhase="implementation",
                    phases=_make_phases(),
                    tickets={"01": TicketState(file="01-secret.md", title="Placeholder")},
                    reviewedCommits=[],
                ),
            )
            with self.assertRaises(PathConfinementError):
                render_task_graph(feat1)
            with self.assertRaises(PathConfinementError):
                write_task_graph(feat1)
            self.assertFalse((feat1 / "task-graph.md").exists())

            # Case 2: Symlinked issues/ directory
            feat2 = root / "ws2" / ".scratch" / "render-sec-dir"
            feat2.mkdir(parents=True)
            (feat2 / "issues").symlink_to(outside_dir)
            save_state(
                feat2,
                FeatureState(
                    schemaVersion=2,
                    feature="render-sec-dir",
                    title="Render Sec Dir",
                    mission="Test",
                    branch="feat/sec",
                    createdAt="2026-11-26T12:00:00Z",
                    updatedAt="2026-11-26T12:00:00Z",
                    activePhase="implementation",
                    phases=_make_phases(),
                    tickets={"01": TicketState(file="01-secret.md", title="Placeholder")},
                    reviewedCommits=[],
                ),
            )
            with self.assertRaises(PathConfinementError):
                render_task_graph(feat2)
            with self.assertRaises(PathConfinementError):
                write_task_graph(feat2)
            self.assertFalse((feat2 / "task-graph.md").exists())


if __name__ == "__main__":
    unittest.main()
