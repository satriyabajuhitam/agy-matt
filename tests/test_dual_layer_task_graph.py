"""
Behavioral and invariant test suite for the Dual-Layer Task Graph Cockpit.
Validates [COCKPIT-01] and [COCKPIT-02] in scripts/internal/verify_integrity.py.
"""

import unittest
from pathlib import Path

from scripts.internal.verify_integrity import ManifestValidator


class TestCOCKPITDualLayerTaskGraph(unittest.TestCase):
    """
    Covers scenarios [COCKPIT-01] and [COCKPIT-02].
    """

    def setUp(self):
        self.validator = ManifestValidator()

    def test_cockpit_01_macro_main_flow_lifecycle_table_structure(self):
        """[COCKPIT-01] Macro Main Flow Lifecycle Table Structure with 8 SDLC phases and real-time resolved counter."""
        tickets = [
            {"id": "01", "title": "Core Parser", "blockers": [], "status": "resolved", "commit": "a1b2c3d"},
            {"id": "02", "title": "AST Transformer", "blockers": ["01"], "status": "resolved", "commit": "e4f5g6h"},
            {"id": "03", "title": "CLI Integration", "blockers": ["02"], "status": "ready-for-agent"},
            {"id": "04", "title": "Documentation", "blockers": ["03"], "status": "ready-for-agent"},
        ]
        frontier = ["03"]

        dashboard = self.validator.render_task_dashboard(tickets, frontier, feature_slug="test-feature")

        self.assertIn("## 🧭 Main Flow Lifecycle", dashboard)
        self.assertIn("| # | Phase | Status | Command | Deliverable |", dashboard)

        phases = [
            "1 | Inception & Grilling",
            "2 | Living / Delta Spec",
            "3 | Ticket Decomposition",
            "4 | Implementation Swarm",
            "5 | Two-Axis Code Review",
            "6 | Semantic Security Audit",
            "7 | Pull Request & Sync",
            "8 | Retrospective",
        ]
        for phase in phases:
            self.assertIn(phase, dashboard)

        commands = [
            "`/grill-with-docs`",
            "`/to-spec`",
            "`/to-tickets`",
            "`/implement <NN>`",
            "`/code-review`",
            "`/security-audit`",
            "`/pr`",
            "`/retro`",
        ]
        for cmd in commands:
            self.assertIn(cmd, dashboard)

        # Implementation Swarm must reflect real-time count: 2 of 4 resolved
        self.assertIn("🟡 in-progress (2/4 resolved)", dashboard)

        # Preceding phases marked completed
        self.assertIn("| 1 | Inception & Grilling | ✅ completed |", dashboard)
        self.assertIn("| 2 | Living / Delta Spec | ✅ completed |", dashboard)
        self.assertIn("| 3 | Ticket Decomposition | ✅ completed |", dashboard)

        # Downstream phases marked pending
        self.assertIn("| 5 | Two-Axis Code Review | ⬜ pending |", dashboard)
        self.assertIn("| 6 | Semantic Security Audit | ⬜ pending |", dashboard)
        self.assertIn("| 7 | Pull Request & Sync | ⬜ pending |", dashboard)
        self.assertIn("| 8 | Retrospective | ⬜ pending |", dashboard)

        # Deliverable paths check
        self.assertIn(".scratch/test-feature/spec.md", dashboard)
        self.assertIn(".scratch/test-feature/issues/*.md", dashboard)

    def test_cockpit_01_macro_lifecycle_real_time_counts_and_overrides(self):
        """[COCKPIT-01] Real-time counts for 0/N, all resolved, and explicit phase status overrides."""
        tickets_none_resolved = [
            {"id": "01", "title": "Ticket One", "blockers": [], "status": "ready-for-agent"},
            {"id": "02", "title": "Ticket Two", "blockers": ["01"], "status": "blocked"},
        ]
        dash_zero = self.validator.render_task_dashboard(tickets_none_resolved, ["01"])
        self.assertIn("🟡 in-progress (0/2 resolved)", dash_zero)

        tickets_all_resolved = [
            {"id": "01", "title": "Ticket One", "blockers": [], "status": "resolved", "commit": "1111111"},
            {"id": "02", "title": "Ticket Two", "blockers": ["01"], "status": "resolved", "commit": "2222222"},
        ]
        dash_all = self.validator.render_task_dashboard(tickets_all_resolved, [])
        self.assertTrue("✅ completed" in dash_all and ("(2/2 resolved)" in dash_all or "| 4 | Implementation Swarm | ✅ completed |" in dash_all))

        # Test phase status overrides
        overrides = {
            6: "⏭️ bypassed (0 attack surface files detected)",
            5: "🔄 fix-loop (attempt 1/2)",
        }
        dash_override = self.validator.render_task_dashboard(tickets_none_resolved, ["01"], phase_overrides=overrides)
        self.assertIn("⏭️ bypassed (0 attack surface files detected)", dash_override)
        self.assertIn("🔄 fix-loop (attempt 1/2)", dash_override)

    def test_cockpit_02_micro_ticket_dependency_dag_and_status_table(self):
        """[COCKPIT-02] Layer 2 renders Mermaid DAG with (Resolved)/(Frontier) nodes, uncluttered table with Verified Commit SHA, and zero prompt code blocks."""
        tickets = [
            {"id": "01", "title": "Build Base Architecture", "blockers": [], "status": "resolved", "commit": "abcdef1"},
            {"id": "02", "title": "Integrate Security Layer", "blockers": ["01"], "status": "ready-for-agent"},
            {"id": "03", "title": "Finalize CLI Polish", "blockers": ["02"], "status": "blocked"},
        ]
        frontier = ["02"]

        dashboard = self.validator.render_task_dashboard(tickets, frontier)

        # Mermaid DAG assertions
        self.assertIn("```mermaid", dashboard)
        self.assertIn("graph TD", dashboard)
        self.assertIn('T01["01: Build Base Architecture (Resolved)"]', dashboard)
        self.assertIn('T02["02: Integrate Security Layer (Frontier)"]', dashboard)
        self.assertIn('T03["03: Finalize CLI Polish"]', dashboard)
        self.assertIn("T01 --> T02", dashboard)
        self.assertIn("T02 --> T03", dashboard)

        # Markdown Status Table assertions
        self.assertIn("| Ticket | Title | Blockers | Status | Verified Commit |", dashboard)
        self.assertIn("| 01 | Build Base Architecture | None | ✅ resolved | abcdef1 |", dashboard)
        self.assertIn("| 02 | Integrate Security Layer | 01 | ready-for-agent | - |", dashboard)
        self.assertIn("| 03 | Finalize CLI Polish | 02 | blocked | - |", dashboard)

        # Anti-prompt-pollution assertions
        self.assertNotIn("## Ready-to-Run Starter Prompt", dashboard)
        self.assertNotIn("```markdown\n/implement", dashboard)
        self.assertNotIn("```bash\n/implement", dashboard)

        # Validator conformance
        is_valid, errors = self.validator.validate_task_dashboard_content(dashboard)
        self.assertTrue(is_valid, f"Expected dashboard content to be valid, got: {errors}")


if __name__ == "__main__":
    unittest.main()
