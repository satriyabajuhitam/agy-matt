"""
Tests for Ticket 05: Full-Stack Integration & Verification (Track 5).
Validates end-to-end integration across all Track 5 components:
- skills/implement-spec/SKILL.md Step 3 worktree provisioner invocation
- skills/implement-spec/references/WORKTREE-SWARM.md worktree creation protocol
- End-to-end fulfillment of all 10 user stories in .scratch/track-5-fullstack-adaptations/spec.md
"""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestFullstackIntegration(unittest.TestCase):
    def test_implement_spec_step3_invokes_provisioner(self):
        """
        User Story 2 & Acceptance Criteria 1:
        skills/implement-spec/SKILL.md Step 3 must invoke scripts/setup-worktree-env.sh
        during the worktree creation loop before dispatching subagents.
        """
        implement_spec_file = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.assertTrue(implement_spec_file.is_file(), "skills/implement-spec/SKILL.md must exist")
        content = implement_spec_file.read_text(encoding="utf-8")

        self.assertIn("setup-worktree-env.sh", content, "SKILL.md must reference setup-worktree-env.sh")
        
        # Verify that setup-worktree-env.sh is invoked in Step 3
        step3_idx = content.find("### Step 3: Compute Frontier & Dispatch Worker Swarm")
        self.assertNotEqual(step3_idx, -1, "Step 3 heading must exist in SKILL.md")
        step4_idx = content.find("### Step 4:", step3_idx)
        self.assertNotEqual(step4_idx, -1, "Step 4 heading must exist after Step 3")
        step3_section = content[step3_idx:step4_idx]

        self.assertIn(
            "setup-worktree-env.sh",
            step3_section,
            "skills/implement-spec/SKILL.md Step 3 must invoke setup-worktree-env.sh before dispatching subagents",
        )

    def test_worktree_swarm_creation_protocol_references_provisioner(self):
        """
        skills/implement-spec/references/WORKTREE-SWARM.md Section 4 must document
        invoking setup-worktree-env.sh after creating the worktree.
        """
        swarm_file = REPO_ROOT / "skills" / "implement-spec" / "references" / "WORKTREE-SWARM.md"
        self.assertTrue(swarm_file.is_file(), "WORKTREE-SWARM.md must exist")
        content = swarm_file.read_text(encoding="utf-8")

        self.assertIn(
            "setup-worktree-env.sh",
            content,
            "WORKTREE-SWARM.md must reference setup-worktree-env.sh in Creation Protocol",
        )

    def test_user_stories_cross_component_verification(self):
        """
        Verifies that all 10 user stories from .scratch/track-5-fullstack-adaptations/spec.md
        have their corresponding implementations and invariants intact.
        """
        # Story 1: Foundation-First Slicing in to-tickets
        to_tickets_file = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        to_tickets_content = to_tickets_file.read_text(encoding="utf-8")
        self.assertIn("Foundation-First Slicing", to_tickets_content)

        # Story 2: Worktree provisioner script exists & is executable
        provisioner_file = REPO_ROOT / "scripts" / "setup-worktree-env.sh"
        self.assertTrue(provisioner_file.is_file())
        self.assertTrue(provisioner_file.stat().st_mode & 0o111 != 0, "Provisioner must be executable")

        # Story 3: Database isolation (PGlite / SQLite)
        prov_content = provisioner_file.read_text(encoding="utf-8")
        self.assertIn("PGLITE_DATA_DIR", prov_content)
        self.assertIn("TEST_DB_NAME", prov_content)

        # Story 4, 5, 6, 7: Adaptive gate upgrades (Monorepo, Prisma, Test chaining, 180s)
        gate_file = REPO_ROOT / "scripts" / "internal" / "adaptive_gate.py"
        gate_content = gate_file.read_text(encoding="utf-8")
        self.assertIn("pnpm-workspace.yaml", gate_content)
        self.assertIn("turbo.json", gate_content)
        self.assertIn("schema.prisma", gate_content)
        self.assertIn("prisma generate", gate_content)
        self.assertIn("DEFAULT_TIMEOUT = 180", gate_content)

        # Story 8 & 9: Code Reviewer full-stack exemptions
        reviewer_file = REPO_ROOT / "agents" / "code-reviewer.md"
        reviewer_content = reviewer_file.read_text(encoding="utf-8")
        self.assertIn("Middle Man", reviewer_content)
        self.assertIn("Shotgun Surgery", reviewer_content)

        # Story 10: Scoped DOM assertions exemption
        ts_standards_file = REPO_ROOT / "rules" / "typescript-standards.md"
        ts_content = ts_standards_file.read_text(encoding="utf-8")
        self.assertIn("HTMLInputElement", ts_content)


if __name__ == "__main__":
    unittest.main()
