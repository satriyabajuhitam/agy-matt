"""
tests/test_agy_matt_dag.py

Public-seam behavior tests for the Comma-Safe DAG Engine (`scripts/agy_matt/dag.py`)
and ID-only local ticket template (`skills/to-tickets/resources/ticket-template-local.md`):
- [DAG-PARSE-01] ID-only Blocked by template contract and canonical ID parsing
- [DAG-PARSE-02] Comma-safe structured ID extraction on legacy titled blocker lines containing commas
- [ERR-DAG-PARSE-01] Kahn topological cycle detection and case-insensitive slug or numeric self-reference rejection
- [EDGE-DAG-PARSE-01] Sentinel normalization, duplicate ID deduplication, and genuine non-fatal orphan warning
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.agy_matt.dag import (  # noqa: E402
    DagCycleError,
    DagValidationResult,
    compute_active_frontier,
    parse_ticket_blockers,
    topological_sort_tickets,
    validate_dag,
)
from scripts.internal.verify_integrity import ManifestValidator  # noqa: E402


class TestCommaSafeDagParserAndTemplate(unittest.TestCase):
    def test_dag_parse_01_id_only_template_and_canonical_parsing(self) -> None:
        """[DAG-PARSE-01] Template mandates ID-only blockers, passes ManifestValidator, and parses canonical IDs cleanly."""
        template_path = REPO_ROOT / "skills" / "to-tickets" / "resources" / "ticket-template-local.md"
        self.assertTrue(template_path.is_file())
        template_text = template_path.read_text(encoding="utf-8")

        m_blocked = re.search(r"^\*\*Blocked by:\*\*\s*(.+)$", template_text, re.MULTILINE)
        self.assertIsNotNone(m_blocked, "ticket-template-local.md must declare **Blocked by:** metadata key")
        assert m_blocked is not None
        blocked_line = m_blocked.group(1)
        self.assertIn("01, 02", blocked_line)
        self.assertIn("None", blocked_line)
        self.assertNotIn("ticket numbers and titles", blocked_line.lower())
        self.assertIn("id-only", blocked_line.lower())

        # Verify ManifestValidator gates remain 100% green
        validator = ManifestValidator()
        scanned_t, errors_t = validator.validate_ticket_templates(template_path.parent)
        self.assertGreaterEqual(scanned_t, 2)
        self.assertEqual(errors_t, [], f"validate_ticket_templates errors: {[e.message for e in errors_t]}")

        scanned_u, errors_u = validator.validate_upstream_ticket_standards(REPO_ROOT)
        self.assertGreaterEqual(scanned_u, 3)
        self.assertEqual(errors_u, [], f"validate_upstream_ticket_standards errors: {[e.message for e in errors_u]}")

        # Verify canonical ID parsing and DAG validation on disk-backed tickets
        self.assertEqual(parse_ticket_blockers("01, 02"), ["01", "02"])
        self.assertEqual(parse_ticket_blockers("None"), [])

        with tempfile.TemporaryDirectory() as tmpdir:
            issues_dir = Path(tmpdir) / ".scratch" / "demo" / "issues"
            issues_dir.mkdir(parents=True)
            (issues_dir / "01-state.md").write_text(
                "# 01: State\n\n**Status:** resolved\n**Blocked by:** None\n",
                encoding="utf-8",
            )
            (issues_dir / "02-dag.md").write_text(
                "# 02: DAG\n\n**Status:** ready-for-agent\n**Blocked by:** 01\n",
                encoding="utf-8",
            )
            (issues_dir / "03-cli.md").write_text(
                "# 03: CLI\n\n**Status:** ready-for-agent\n**Blocked by:** 01, 02\n",
                encoding="utf-8",
            )

            result = validate_dag(issues_dir)
            self.assertIsInstance(result, DagValidationResult)
            self.assertTrue(result.is_valid)
            self.assertEqual(result.orphan_blockers, [])
            self.assertEqual(result.warnings, [])
            self.assertEqual(result.cycle_tickets, [])
            self.assertEqual(result.topological_order, ["01", "02", "03"])
            self.assertEqual(compute_active_frontier(issues_dir), ["02"])

    def test_dag_parse_02_legacy_titled_blocker_lines_with_commas(self) -> None:
        """[DAG-PARSE-02] Legacy titled lines and multi-line bullets extract strictly IDs with zero false orphans."""
        legacy_single_line = "01: State Store, Lazy Migration, and SHA Normalization, 02: Pure Renderer (ADR 0054)"
        self.assertEqual(parse_ticket_blockers(legacy_single_line), ["01", "02"])

        legacy_multiline = textwrap.dedent(
            """\
            - 01: Core, Alpha
            - 02: Beta, Gamma
            """
        )
        self.assertEqual(parse_ticket_blockers(legacy_multiline), ["01", "02"])

        # Also verify slug-titled legacy lines with commas
        slug_titled = "CORE: Core Engine, State, and CLI, API-01: REST, Auth"
        self.assertEqual(parse_ticket_blockers(slug_titled), ["CORE", "API-01"])

        with tempfile.TemporaryDirectory() as tmpdir:
            issues_dir = Path(tmpdir) / ".scratch" / "legacy" / "issues"
            issues_dir.mkdir(parents=True)
            (issues_dir / "01-state.md").write_text(
                "# 01: State\n\n**Status:** resolved\n**Blocked by:** None\n",
                encoding="utf-8",
            )
            (issues_dir / "02-renderer.md").write_text(
                "# 02: Renderer\n\n**Status:** ready-for-agent\n**Blocked by:** 01: State Store, Lazy Migration\n",
                encoding="utf-8",
            )
            (issues_dir / "03-cli.md").write_text(
                "# 03: CLI\n\n**Status:** ready-for-agent\n"
                "**Blocked by:** 01: State Store, Lazy Migration, and SHA Normalization, 02: Pure Renderer (ADR 0054)\n",
                encoding="utf-8",
            )
            (issues_dir / "04-bullets.md").write_text(
                "# 04: Bullets\n\n**Status:** ready-for-agent\n**Blocked by:**\n- 01: Core, Alpha\n- 02: Beta, Gamma\n",
                encoding="utf-8",
            )

            result = validate_dag(issues_dir)
            self.assertTrue(result.is_valid)
            self.assertEqual(result.orphan_blockers, [])
            self.assertEqual(result.warnings, [])
            self.assertEqual(topological_sort_tickets(issues_dir), ["01", "02", "03", "04"])

    def test_err_dag_parse_01_kahn_cycles_and_case_insensitive_self_references(self) -> None:
        """[ERR-DAG-PARSE-01] Multi-ticket cycles and numeric/slug self-references are rejected with exact cyclic IDs."""
        cyclic_graph = [
            {"id": "01", "blockers": ["02"]},
            {"id": "02", "blockers": ["01"]},
            {"id": "03", "blockers": ["02"]},
        ]

        res_cycle = validate_dag(cyclic_graph)
        self.assertFalse(res_cycle.is_valid)
        self.assertEqual(sorted(res_cycle.cycle_tickets), ["01", "02"])
        self.assertTrue(any("[ERR-DAG-CYCLE]" in err for err in res_cycle.errors))

        with self.assertRaises(DagCycleError) as ctx_cycle:
            validate_dag(cyclic_graph, raise_on_cycle=True)
        self.assertIn("[ERR-DAG-CYCLE]", str(ctx_cycle.exception))
        self.assertEqual(sorted(ctx_cycle.exception.cycle_tickets), ["01", "02"])

        with self.assertRaises(DagCycleError) as ctx_topo:
            topological_sort_tickets(cyclic_graph)
        self.assertIn("[ERR-DAG-CYCLE]", str(ctx_topo.exception))
        self.assertEqual(sorted(ctx_topo.exception.cycle_tickets), ["01", "02"])

        # Numeric self-reference
        numeric_self_ref = [
            {"id": "01", "blockers": []},
            {"id": "03", "blockers": ["03"]},
        ]
        res_num_self = validate_dag(numeric_self_ref)
        self.assertFalse(res_num_self.is_valid)
        self.assertEqual(res_num_self.cycle_tickets, ["03"])
        self.assertEqual(res_num_self.self_referential_tickets, ["03"])

        with self.assertRaises(DagCycleError) as ctx_num_self:
            topological_sort_tickets(numeric_self_ref)
        self.assertIn("[ERR-DAG-CYCLE]", str(ctx_num_self.exception))
        self.assertEqual(ctx_num_self.exception.cycle_tickets, ["03"])

        # Case-insensitive non-numeric slug self-reference: CORE blocked by core
        slug_self_ref = [
            {"id": "CORE", "blockers": ["core"]},
            {"id": "API", "blockers": ["CORE"]},
        ]
        res_slug_self = validate_dag(slug_self_ref)
        self.assertFalse(res_slug_self.is_valid)
        self.assertEqual(res_slug_self.cycle_tickets, ["CORE"])
        self.assertEqual(res_slug_self.self_referential_tickets, ["CORE"])

        with self.assertRaises(DagCycleError) as ctx_slug_self:
            topological_sort_tickets(slug_self_ref)
        self.assertIn("[ERR-DAG-CYCLE]", str(ctx_slug_self.exception))
        self.assertEqual(ctx_slug_self.exception.cycle_tickets, ["CORE"])

    def test_edge_dag_parse_01_sentinels_dedup_slugs_and_non_fatal_orphans(self) -> None:
        """[EDGE-DAG-PARSE-01] Sentinels normalize to [], duplicates deduplicate in order, and orphans warn non-fatally."""
        for sentinel in ("None", "none", "null", "n/a", "na", "unblocked", "frontier", "[]", "-", "", None):
            with self.subTest(sentinel=sentinel):
                self.assertEqual(parse_ticket_blockers(sentinel), [])

        self.assertEqual(parse_ticket_blockers("None (Frontier - can start immediately)"), [])
        self.assertEqual(parse_ticket_blockers("01, #1, ticket-01"), ["01"])
        self.assertEqual(parse_ticket_blockers("02, #1, ticket-02, 01"), ["02", "01"])
        self.assertEqual(parse_ticket_blockers("CORE_1, auth-api, core_1"), ["CORE_1", "auth-api"])

        orphan_graph = [
            {"id": "01", "status": "resolved", "blockers": "None"},
            {"id": "02", "status": "ready-for-agent", "blockers": "01, #1, ticket-01, 99"},
        ]
        result = validate_dag(orphan_graph)
        self.assertTrue(result.is_valid)
        self.assertEqual(result.orphan_blockers, [("02", "99")])
        self.assertEqual(len(result.warnings), 1)
        self.assertIn("[ERR-DAG-ORPHAN]", result.warnings[0])
        self.assertIn("99", result.warnings[0])
        self.assertEqual(topological_sort_tickets(orphan_graph), ["01", "02"])
        self.assertEqual(compute_active_frontier(orphan_graph), ["02"])

    def test_fenced_code_block_status_not_misclassified_in_frontier(self) -> None:
        """[ANCHOR-RULE-01] Fenced Status: resolved inside a ticket without **Status:** must not mark it resolved."""
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            issues_dir = Path(tmpdir) / "issues"
            issues_dir.mkdir(parents=True)
            (issues_dir / "01-fenced.md").write_text(
                "# 01: Fenced Example\n"
                "**Blocked by:** None\n\n"
                "```markdown\n"
                "Status: resolved\n"
                "```\n",
                encoding="utf-8",
            )
            (issues_dir / "02-dependent.md").write_text(
                "# 02: Dependent\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** 01\n",
                encoding="utf-8",
            )
            self.assertEqual(compute_active_frontier(issues_dir), ["01"])


if __name__ == "__main__":
    unittest.main()
