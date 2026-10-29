#!/usr/bin/env python3
"""
tests/test_guarded_pipeline.py
Unit test suite for Guarded Autonomous Swarm Pipeline & Anti-Tautology Invariants.
Covers Ticket 01: [PRUNE] Excision of Obsolete ConnectRPC and Parallel Worktree Contracts ([PRUNE-01], [PRUNE-02]).
"""

import os
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestPruneObsoleteContracts(unittest.TestCase):
    """
    Verifies excision of obsolete ConnectRPC signals and parallel worktree contracts
    per ADR 0030 and ADR 0036.
    """

    def setUp(self):
        self.implement_spec_skill = REPO_ROOT / "skills" / "implement-spec" / "SKILL.md"
        self.subagent_rules = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.implement_spec_skill.is_file(), "skills/implement-spec/SKILL.md must exist")
        self.assertTrue(self.subagent_rules.is_file(), "rules/subagent-orchestration.md must exist")
        self.implement_spec_content = self.implement_spec_skill.read_text(encoding="utf-8")
        self.subagent_rules_content = self.subagent_rules.read_text(encoding="utf-8")

    def test_prune_01_excision_of_connectrpc_and_signals(self):
        """
        // Scenario: [PRUNE-01] Excises obsolete agentapi_client.py send, ConnectRPC signal blocks,
        and socket coordination from skills/implement-spec/SKILL.md and orchestration rules per ADR 0030/0036.
        """
        # 1. skills/implement-spec/SKILL.md must not contain obsolete ConnectRPC or socket IPC
        self.assertNotIn(
            "agentapi_client.py send",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must not contain 'agentapi_client.py send'",
        )
        self.assertNotIn(
            "TICKET_RESOLVED_SIGNAL",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must not contain 'TICKET_RESOLVED_SIGNAL'",
        )
        self.assertNotIn(
            "connectrpc",
            self.implement_spec_content.lower(),
            "skills/implement-spec/SKILL.md must not contain 'connectrpc'",
        )

        # 2. In-band native invoke_subagent orchestration
        self.assertIn(
            "invoke_subagent",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must use native invoke_subagent",
        )
        self.assertIn(
            "send_message",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must use native send_message",
        )

        # 3. rules/subagent-orchestration.md Sub-Trigger A1 must not mandate cross-conversation signals
        sub_trigger_a1_match = re.search(
            r"#### Sub-Trigger A1:.*?(?=#### Sub-Trigger A2:|\Z)",
            self.subagent_rules_content,
            re.DOTALL,
        )
        self.assertIsNotNone(sub_trigger_a1_match, "Sub-Trigger A1 must exist in rules/subagent-orchestration.md")
        a1_text = sub_trigger_a1_match.group(0)
        self.assertNotIn(
            "agentapi_client.py send",
            a1_text,
            "Sub-Trigger A1 must not contain 'agentapi_client.py send'",
        )
        self.assertNotIn(
            "TICKET_RESOLVED_SIGNAL",
            a1_text,
            "Sub-Trigger A1 must not contain 'TICKET_RESOLVED_SIGNAL'",
        )

    def test_prune_02_retire_speculative_parallel_worktrees_and_pools(self):
        """
        // Scenario: [PRUNE-02] Retires speculative parallel worktree allocations (.worktrees/ticket-<NN>)
        and multi-tab worker pools ([POOL-01], [POOL-02]) in favor of sequential draining directly on the integration branch HEAD.
        """
        # 1. skills/implement-spec/SKILL.md must not contain speculative parallel worktree allocations (.worktrees/ticket-<NN> or .worktrees/<ticket-id>)
        self.assertNotRegex(
            self.implement_spec_content,
            r"\.worktrees/(?:ticket-|<ticket-id>|\$\{ticket_id\})",
            "skills/implement-spec/SKILL.md must not contain speculative parallel worktree allocations (.worktrees/ticket-<NN>)",
        )

        # 2. skills/implement-spec/SKILL.md must not contain multi-tab worker pools or [POOL-01]/[POOL-02]
        self.assertNotIn(
            "[POOL-01]",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must not reference legacy [POOL-01]",
        )
        self.assertNotIn(
            "[POOL-02]",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must not reference legacy [POOL-02]",
        )

        # 3. skills/implement-spec/SKILL.md must mandate Sequential Dependency Draining directly on integration branch HEAD per ADR 0036
        self.assertIn(
            "Sequential Dependency Draining",
            self.implement_spec_content,
            "skills/implement-spec/SKILL.md must document Sequential Dependency Draining per ADR 0036",
        )
        self.assertRegex(
            self.implement_spec_content,
            r"(?i)integration\s+branch\s+HEAD",
            "skills/implement-spec/SKILL.md must specify draining directly on integration branch HEAD",
        )

        # 4. Mermaid diagram in skills/implement-spec/SKILL.md must not contain parallel isolated worktrees
        self.assertNotIn(
            "Parallel Isolated Worktrees",
            self.implement_spec_content,
            "Mermaid diagram in skills/implement-spec/SKILL.md must retire 'Parallel Isolated Worktrees'",
        )

        # 5. rules/subagent-orchestration.md Sub-Trigger A1 must document sequential dependency draining on integration branch HEAD
        sub_trigger_a1_match = re.search(
            r"#### Sub-Trigger A1:.*?(?=#### Sub-Trigger A2:|\Z)",
            self.subagent_rules_content,
            re.DOTALL,
        )
        self.assertIsNotNone(sub_trigger_a1_match)
        a1_text = sub_trigger_a1_match.group(0)
        self.assertIn(
            "Sequential Dependency Draining",
            a1_text,
            "rules/subagent-orchestration.md Sub-Trigger A1 must document Sequential Dependency Draining",
        )
        self.assertRegex(
            a1_text,
            r"(?i)integration\s+branch\s+HEAD",
            "rules/subagent-orchestration.md Sub-Trigger A1 must specify draining directly on integration branch HEAD",
        )
        self.assertNotIn(
            "Parallel Multi-Ticket Worktree Swarm",
            a1_text,
            "rules/subagent-orchestration.md Sub-Trigger A1 heading must retire 'Parallel Multi-Ticket Worktree Swarm'",
        )


if __name__ == "__main__":
    unittest.main()
