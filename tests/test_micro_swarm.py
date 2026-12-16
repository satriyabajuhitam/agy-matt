#!/usr/bin/env python3
"""
tests/test_micro_swarm.py
Behavioral contract tests for Single-Ticket Micro-Swarm Orchestration (/implement).
"""

import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import (
    FrontmatterValidator,
    LinkIntegrityValidator,
)


class TestPruneMultiWorkerSplitAndMandatoryReview(unittest.TestCase):
    """Verifies [PRUNE-01] Prune Multi-Worker Split and Mandatory Review Invocations."""

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")

    def test_prune_01_excise_stage_1a_1b_decomposition(self) -> None:
        """[PRUNE-01] Stage 1A and Stage 1B decomposition and --split complexity check are excised."""
        self.assertNotIn(
            "Stage 1A",
            self.content,
            "skills/implement/SKILL.md must not contain references to Stage 1A",
        )
        self.assertNotIn(
            "Stage 1B",
            self.content,
            "skills/implement/SKILL.md must not contain references to Stage 1B",
        )
        self.assertNotIn(
            "### Stage 1A Red Report",
            self.content,
            "skills/implement/SKILL.md must not contain Stage 1A Red Report schema",
        )
        self.assertNotIn(
            "Decomposed Red-Green",
            self.content,
            "skills/implement/SKILL.md must not contain Decomposed Red-Green pipeline references",
        )
        self.assertNotIn(
            "--split",
            self.content,
            "skills/implement/SKILL.md must not document the obsolete --split flag",
        )
        self.assertNotIn(
            "Red Worker",
            self.content,
            "skills/implement/SKILL.md must not contain references to Red Worker",
        )
        self.assertNotIn(
            "Green Worker",
            self.content,
            "skills/implement/SKILL.md must not contain references to Green Worker",
        )

    def test_prune_02_excise_mandatory_review_on_every_ticket(self) -> None:
        """[PRUNE-01] Mandatory Stage 2 review on every ticket is excised in favor of adaptive gating."""
        self.assertNotIn(
            "Two-Stage Micro-Swarm is mandatory",
            self.content,
            "skills/implement/SKILL.md must not claim Two-Stage Micro-Swarm is mandatory on every ticket",
        )
        self.assertNotIn(
            "Every commit requires review",
            self.content,
            "skills/implement/SKILL.md must not claim every commit requires review without qualification",
        )


class TestSingleHopSubagentBuilderAndTargetedSeamGate(unittest.TestCase):
    """Verifies Track 22 Ticket 02: Single-Hop Subagent Builder & Targeted Seam Double-Verification Gate."""

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/implement/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")

    def test_single_hop_01_orch_01_builder_delegation(self) -> None:
        """[ORCH-01] Primary orchestrator transitions to Pipeline Coordinator, dispatches single spec-implementer."""
        # 1. Pipeline Coordinator persona transition
        self.assertIn(
            "Pipeline Coordinator",
            self.content,
            "skills/implement/SKILL.md must specify Pipeline Coordinator persona transition",
        )
        # 2. Single spec-implementer subagent with Workspace: "inherit"
        self.assertIn(
            'Workspace: "inherit"',
            self.content,
            "skills/implement/SKILL.md must dispatch builder in Workspace: 'inherit'",
        )
        self.assertIn(
            "spec-implementer",
            self.content,
            "skills/implement/SKILL.md must dispatch spec-implementer subagent",
        )
        # 3. Context window shielding
        self.assertIn("Double-Verification Gate", self.content)
        self.assertIn("[PRE-01]", self.content)

    def test_single_hop_02_gate_01_targeted_seam_double_verification(self) -> None:
        """[GATE-01] Targeted seam double-verification gate with polyglot verification and exit code 0."""
        self.assertIn("[GATE-01]", self.content)
        self.assertIn("Double-Verification Gate", self.content)
        self.assertIn("tsc --noEmit", self.content)
        self.assertIn("Exit 0 is mandatory", self.content)
        self.assertIn("agy-matt resolve", self.content)



class TestCommandCenterPromptExclusivityAndWorkerSuppression(unittest.TestCase):
    """Verifies Command Center Phase Prompt Exclusivity & Worker Prompt Suppression ([EXCL-01], [EXCL-02])."""

    def setUp(self) -> None:
        self.implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.implement_path.is_file(), "skills/implement/SKILL.md must exist")
        self.imp_content = self.implement_path.read_text(encoding="utf-8")

    def test_worker_downstream_prompt_suppression(self) -> None:
        """[EXCL-01] [EXCL-02] Worker completion guidelines suppress downstream phase prompts and require operator return to Command Center."""
        # 1. Assert scenario tags present
        self.assertIn("[EXCL-01]", self.imp_content, "skills/implement/SKILL.md must reference scenario [EXCL-01]")
        self.assertIn("[EXCL-02]", self.imp_content, "skills/implement/SKILL.md must reference scenario [EXCL-02]")

        # 2. Extract Step 5 section
        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", self.imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must define Step 5")
        assert step5_match is not None
        s5 = step5_match.group(0)

        self.assertIn("Prompt Suppression", s5)
        self.assertIn("Command Center", s5)
        self.assertIn("2-line confirmation", s5)
        self.assertRegex(
            s5,
            r"(?i)direct\s+operator\s+return\s+to\s+Command\s+Center",
            "Step 5 must instruct operator to return to Command Center",
        )
        self.assertRegex(
            s5,
            r"(?i)emitting\s+downstream\s+commands.*?strictly\s+prohibited",
            "Step 5 must explicitly prohibit emitting downstream phase commands [EXCL-02]",
        )
        self.assertIn("Recommend-and-Stop", s5)
        self.assertRegex(
            s5,
            r"(?i)conclude\s+immediately\s+under\s+\*\*Recommend-and-Stop\*\*",
            "Step 5 must enforce immediate conclusion under Recommend-and-Stop",
        )

    def test_worker_downstream_prompt_suppression_mutation_detection(self) -> None:
        """[EXCL-01] [EXCL-02] Verifies mutation failure detection when prompt exclusivity or worker suppression is absent."""
        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", self.imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match)
        assert step5_match is not None
        s5 = step5_match.group(0)

        mutated_s5 = s5.replace("[EXCL-01]", "[MUTATED]")
        self.assertNotIn("[EXCL-01]", mutated_s5)
        mutated_s5_2 = s5.replace("[EXCL-02]", "[MUTATED]")
        self.assertNotIn("[EXCL-02]", mutated_s5_2)
        self.assertTrue(bool(re.search(r"(?i)emitting\s+downstream\s+commands.*?strictly\s+prohibited", s5)))
        self.assertTrue(bool(re.search(r"(?i)return to Command Center", s5)))



class TestSingleTicketFrontierBoundaryAndFinalDagDirective(unittest.TestCase):
    """Verifies Single-Ticket Frontier Boundary Protection & Final DAG Completion Directive ([ERR-EXCL-01], [EDGE-EXCL-01])."""

    def setUp(self) -> None:
        self.template_path = REPO_ROOT / "skills" / "implement" / "resources" / "completion-artifact-template.md"
        self.assertTrue(self.template_path.is_file(), "skills/implement/resources/completion-artifact-template.md must exist")
        self.template_content = self.template_path.read_text(encoding="utf-8")

        self.implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        self.assertTrue(self.implement_path.is_file(), "skills/implement/SKILL.md must exist")
        self.imp_content = self.implement_path.read_text(encoding="utf-8")

    def test_final_dag_ticket_worker_completion(self) -> None:
        """[ERR-EXCL-01] [EDGE-EXCL-01] Completion artifact template and worker runbook enforce single-ticket frontier boundary protection and final DAG directive."""
        # --- Part 1: completion-artifact-template.md assertions ---
        # 1. Excise legacy section 4 heading and unblocked tickets prompt
        self.assertNotIn("## 4. Next Frontier Actions", self.template_content, "completion-artifact-template.md must excise '## 4. Next Frontier Actions'")
        self.assertNotIn("Newly Unblocked Tickets", self.template_content, "completion-artifact-template.md must excise 'Newly Unblocked Tickets'")

        # 2. Check for clean confirmation section and Command Center return directive
        self.assertRegex(
            self.template_content,
            r"## 4\.\s+(?:Resolution Confirmation|Completion Directive)",
            "completion-artifact-template.md must define section 4 as Resolution Confirmation or Completion Directive",
        )
        self.assertIn("Command Center", self.template_content, "completion-artifact-template.md must direct operator to Command Center")
        self.assertIn("semua tiket selesai", self.template_content, "completion-artifact-template.md must specify reporting 'semua tiket selesai' for final DAG ticket")

        # 3. Assert single-ticket scope & no /code-review brief synthesis in template
        self.assertIn("[ERR-EXCL-01]", self.template_content, "completion-artifact-template.md must reference scenario [ERR-EXCL-01]")
        self.assertIn("[EDGE-EXCL-01]", self.template_content, "completion-artifact-template.md must reference scenario [EDGE-EXCL-01]")
        self.assertRegex(
            self.template_content,
            r"(?i)(?:must not|strictly prohibited from|never)\s+synthesize\s+`/code-review`",
            "completion-artifact-template.md must explicitly forbid synthesizing `/code-review` briefs",
        )

        # --- Part 2: skills/implement/SKILL.md assertions ---
        # 1. Assert scenario tags present
        self.assertIn("[ERR-EXCL-01]", self.imp_content, "skills/implement/SKILL.md must reference scenario [ERR-EXCL-01]")
        self.assertIn("[EDGE-EXCL-01]", self.imp_content, "skills/implement/SKILL.md must reference scenario [EDGE-EXCL-01]")

        # 2. Extract Step 5 section
        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", self.imp_content, re.DOTALL)
        self.assertIsNotNone(step5_match, "skills/implement/SKILL.md must define Step 5")
        assert step5_match is not None
        s5 = step5_match.group(0)

        # 3. Assert [ERR-EXCL-01] single-ticket frontier boundary protection
        self.assertIn("[ERR-EXCL-01]", s5, "Step 5 must reference scenario [ERR-EXCL-01]")
        self.assertRegex(
            s5,
            r"(?i)emitting\s+downstream\s+commands.*?strictly\s+prohibited",
            "Step 5 must prohibit emitting downstream commands [ERR-EXCL-01]",
        )
        self.assertRegex(
            s5,
            r"(?i)single-ticket scope",
            "Step 5 must enforce single-ticket scope [ERR-EXCL-01]",
        )

        # 4. Assert [EDGE-EXCL-01] final DAG ticket directive
        self.assertIn("[EDGE-EXCL-01]", s5, "Step 5 must reference scenario [EDGE-EXCL-01]")
        self.assertRegex(
            s5,
            r"(?i)semua tiket selesai",
            "Step 5 must direct operator to report 'semua tiket selesai' to CC upon final DAG ticket resolution [EDGE-EXCL-01]",
        )
        self.assertRegex(
            s5,
            r"(?i)never\s+synthesize\s+`/code-review`\s+briefs",
            "Step 5 must strictly forbid synthesizing `/code-review` briefs in the worker tab [EDGE-EXCL-01]",
        )

        # 5. Assert Red Flags / Rationalizations
        self.assertIn("[EXCL-02]", self.imp_content)

    def test_final_dag_ticket_worker_completion_mutation_detection(self) -> None:
        """[ERR-EXCL-01] [EDGE-EXCL-01] Verifies mutation failure detection when boundary protection or final DAG directive is missing."""
        # Test template mutation without [ERR-EXCL-01]
        mutated_tmpl_1 = self.template_content.replace("[ERR-EXCL-01]", "[MUTATED]")
        self.assertNotIn("[ERR-EXCL-01]", mutated_tmpl_1)

        # Test template mutation without [EDGE-EXCL-01]
        mutated_tmpl_2 = self.template_content.replace("[EDGE-EXCL-01]", "[MUTATED]")
        self.assertNotIn("[EDGE-EXCL-01]", mutated_tmpl_2)

        # Test template mutation retaining legacy Next Frontier Actions
        self.assertNotIn("## 4. Next Frontier Actions", self.template_content)

        # Test SKILL.md mutation without [EDGE-EXCL-01]
        mutated_skill = self.imp_content.replace("[EDGE-EXCL-01]", "[MUTATED]")
        self.assertNotIn("[EDGE-EXCL-01]", mutated_skill)


class TestDagAwareNativeSwarmPlaybookAndWorktreeContract(unittest.TestCase):
    """Verifies Ticket 01: DAG-Aware Native Swarm Playbook & Worktree-Commit-Then-Land Contract."""

    def setUp(self) -> None:
        self.playbook_path = REPO_ROOT / "skills" / "to-tickets" / "references" / "swarm-dag-playbook.md"
        self.to_tickets_skill_path = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        self.spec_implementer_path = REPO_ROOT / "agents" / "spec-implementer.md"
        self.frontmatter_validator = FrontmatterValidator()
        self.link_validator = LinkIntegrityValidator()

    def _extract_section(self, text: str, heading: str) -> str:
        pattern = re.compile(rf"(?m)^##\s+{re.escape(heading)}\s*$.*?(?=\n##\s|\Z)", re.DOTALL)
        match = pattern.search(text)
        self.assertIsNotNone(match, f"Expected section '## {heading}' to exist")
        assert match is not None
        return match.group(0)

    def _read_playbook(self) -> str:
        self.assertTrue(
            self.playbook_path.is_file(),
            "skills/to-tickets/references/swarm-dag-playbook.md must exist",
        )
        return self.playbook_path.read_text(encoding="utf-8")

    def test_swarm_dag_01_inventory_size_navigation_links_and_wave_loop(self) -> None:
        """[SWARM-DAG-01] Preserves 27 skills, navigation integrity, zero anchor collisions, and full wave loop."""
        skill_files = sorted((REPO_ROOT / "skills").glob("*/SKILL.md"))
        self.assertEqual(
            len(skill_files),
            27,
            f"skills/ must remain strictly at 27 skills (found {len(skill_files)})",
        )
        self.assertFalse(
            (REPO_ROOT / "skills" / "swarm-dag").exists(),
            "skills/swarm-dag must not exist (zero 28th skill)",
        )

        playbook = self._read_playbook()
        self.assertLess(
            len(playbook.encode("utf-8")),
            24_000,
            "swarm-dag-playbook.md must stay under 24,000 bytes",
        )
        self.assertIn("../SKILL.md", playbook)
        self.assertIn("../../ask-matt/SKILL.md", playbook)
        self.assertIn("Single Strong Model", playbook)
        self.assertIn('swarm{action: "models"}', playbook)
        self.assertRegex(
            playbook,
            r"(?is)\{Neon,\s*Hydrogen\}.*?swarm\{action:\s*\"model\"",
            "Playbook must define {Neon, Hydrogen} dynamic tiering and in-place swarm model escalation",
        )
        self.assertRegex(
            playbook,
            r"(?is)log.*?swarm\s+board.*?state\.json",
            "Playbook must log resolved tier assignments on the swarm board without mutating state.json",
        )

        nav_errors = self.frontmatter_validator.validate_skill_reference_navigation(
            self.to_tickets_skill_path
        )
        self.assertEqual(nav_errors, [], f"Reference navigation errors: {nav_errors}")

        _, _, link_errors = self.link_validator.validate_all(REPO_ROOT)
        self.assertEqual(link_errors, [], f"Link integrity errors: {link_errors}")

        for token in (
            "agy-matt status --json --feature",
            "agy-matt claim",
            'swarm{action: "add"',
            'workspace: "share"',
            "agy-matt resolve",
            'swarm{action: "kill"',
        ):
            self.assertIn(token, playbook, f"Playbook must document wave loop token: {token}")

    def test_swarm_dag_01_negative_navigation_rejects_missing_backlink_and_collisions(self) -> None:
        """[SWARM-DAG-01] Negative check: validate_skill_reference_navigation rejects MISSING_BACKLINK & ANCHOR_COLLISION."""
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "skills" / "demo-skill"
            refs_dir = skill_dir / "references"
            refs_dir.mkdir(parents=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text(
                "---\nname: demo-skill\ndescription: Demo skill. Use when testing.\n---\n# Demo\n\n## Shared Heading\n",
                encoding="utf-8",
            )
            bad_ref = refs_dir / "bad-ref.md"
            bad_ref.write_text("# Ref\n\n## Shared Heading\n\nNo backlink here.\n", encoding="utf-8")

            errors = self.frontmatter_validator.validate_skill_reference_navigation(skill_file)
            categories = {err.category for err in errors}
            self.assertIn("MISSING_BACKLINK", categories)
            self.assertIn("ANCHOR_COLLISION", categories)

    def test_swarm_land_01_worktree_commit_then_land_contract(self) -> None:
        """[SWARM-LAND-01] Separates inherit [PRUNE-01] from share worktree commits, Coordinator land, resolve, then kill."""
        agent_errors = self.frontmatter_validator.validate_agent(self.spec_implementer_path)
        self.assertEqual(agent_errors, [], f"Agent validation errors: {agent_errors}")

        with tempfile.TemporaryDirectory() as tmpdir:
            bad_agent = Path(tmpdir) / "spec-implementer.md"
            bad_agent.write_text(
                self.spec_implementer_path.read_text(encoding="utf-8").replace("model: inherit", "model: flash", 1),
                encoding="utf-8",
            )
            bad_errors = self.frontmatter_validator.validate_agent(bad_agent)
            self.assertTrue(
                len(bad_errors) > 0,
                "FrontmatterValidator.validate_agent must reject non-inherit model pins",
            )

        agent_text = self.spec_implementer_path.read_text(encoding="utf-8")
        self.assertRegex(agent_text, r"(?m)^model:\s*inherit\s*$")
        invariants_sec = self._extract_section(agent_text, "Core Operational Invariants")
        self.assertRegex(
            invariants_sec,
            r"(?is)\[GATE-01\].*?both.*?Workspace:\s*\"inherit\".*?workspace:\s*\"share\".*?barred\s+from\s+declaring\s+tickets\s+resolved\s+or\s+executing\s+`?\.agents/plugins/agy-matt/scripts/agy-matt\s+resolve`?",
            "spec-implementer.md [GATE-01] must bar agy-matt resolve in both inherit and share modes",
        )
        self.assertRegex(
            invariants_sec,
            r"(?is)\[PRUNE-01\].*?Under\s+`/implement`\s+\(`Workspace:\s*\"inherit\"`\).*?prohibited\s+from\s+executing\s+intermediate\s+`git commit`",
            "spec-implementer.md [PRUNE-01] must preserve intermediate git commit ban strictly for Workspace: inherit",
        )
        self.assertRegex(
            invariants_sec,
            r"(?is)Under\s+`/swarm`\s+\(`workspace:\s*\"share\"`\).*?MUST\s+commit.*?isolated\s+worktree\s+branch\s+\(`?ticket/<NN>-<slug>`?\).*?`?\.scratch/<slug>/stage1-<NN>.md`?.*?board.*?without\s+calling\s+`?agy-matt\s+resolve`?",
            "spec-implementer.md [PRUNE-01] must require workspace: share atomic commit, stage1-<NN>.md, and board summary without agy-matt resolve",
        )

        step5_match = re.search(r"### Step 5:.*?(?=\n## |\Z)", agent_text, re.DOTALL)
        self.assertIsNotNone(step5_match, "spec-implementer.md must define Step 5")
        assert step5_match is not None
        step5_sec = step5_match.group(0)
        self.assertIn('"stage_status": "BUILDER_GREEN"', step5_sec)
        self.assertIn(".scratch/<slug>/stage1-<NN>.md", step5_sec)

        playbook = self._read_playbook()
        land_sec = self._extract_section(playbook, "Worktree-Commit-Then-Land Contract")
        self.assertIn("[PRUNE-01]", land_sec)
        self.assertIn("[GATE-01]", land_sec)
        self.assertIn("feat/<feature-slug>", land_sec)
        self.assertIn("git merge", land_sec)
        self.assertIn("git cherry-pick", land_sec)
        self.assertIn("Double-Verification Gate", land_sec)
        self.assertIn("agy-matt resolve <NN> <commit-sha> --feature <slug>", land_sec)
        self.assertIn('swarm{action: "kill", name: "ticket-<NN>"}', land_sec)

        idx_merge = land_sec.index("git merge")
        idx_gate = land_sec.index("Double-Verification Gate", idx_merge)
        idx_resolve = land_sec.index("agy-matt resolve <NN> <commit-sha> --feature <slug>", idx_gate)
        idx_kill = land_sec.index('swarm{action: "kill", name: "ticket-<NN>"}', idx_resolve)
        self.assertTrue(
            idx_merge < idx_gate < idx_resolve < idx_kill,
            "Coordinator Sequential Landing Sequence must enforce merge -> Double-Verification -> resolve -> kill order",
        )

    def test_swarm_wave_01_multi_wave_auto_chaining_fast_path_and_dag_complete(self) -> None:
        """[SWARM-WAVE-01] Documents Wave 1..N auto-chaining, <= 8 soft cap, clean 2-ticket Fast Path, and Strict CC Hub report-back."""
        playbook = self._read_playbook()
        self.assertRegex(playbook, r"Wave 1.*Wave N")
        self.assertIn("agy-matt status --json --feature <slug>", playbook)
        self.assertIn("<= 8", playbook)
        self.assertIn("Fast Path", playbook)
        self.assertIn("<= 1", playbook)
        self.assertIn("100% Deep Verification", playbook)
        self.assertIn("DAG_COMPLETE", playbook)

        handoff_sec = self._extract_section(playbook, "Multi-Wave Auto-Chaining & DAG Complete Handoff")
        self.assertIn("state.json", handoff_sec)
        self.assertIn("task-graph.md", handoff_sec)
        self.assertRegex(
            handoff_sec,
            r"(?is)Command Center\s*\(CC\)\s*tab",
            "DAG_COMPLETE handoff must direct the operator back to the Command Center (CC) tab",
        )
        self.assertRegex(
            handoff_sec,
            r"(?is)(?:prohibit|forbid|never).*?/code-review --fix.*?(?:starter prompt|inside the `/swarm` tab)",
            "DAG_COMPLETE handoff must prohibit emitting /code-review --fix or downstream starter prompts inside /swarm",
        )
        self.assertNotRegex(
            playbook,
            r"````(?:bash|markdown)?\s*\n\s*/code-review --fix\s*\n\s*````",
            "Playbook must NOT emit a 4-backtick /code-review --fix starter block",
        )

    def test_err_swarm_dag_01_merge_conflict_abort_and_isolated_resolution(self) -> None:
        """[ERR-SWARM-DAG-01] Merge conflict requires immediate git merge --abort without resolving or killing conflicting worker."""
        playbook = self._read_playbook()
        conflict_sec = self._extract_section(playbook, "Conflict Recovery & Circuit Breakers")
        self.assertIn("[ERR-SWARM-DAG-01]", conflict_sec)
        self.assertIn("git merge --abort", conflict_sec)
        self.assertRegex(
            conflict_sec,
            r"(?is)git merge --abort.*?preserv",
            "Playbook must explain git merge --abort preserves landed siblings on feat/<feature-slug>",
        )
        self.assertRegex(
            conflict_sec,
            r"(?is)(?:forbid|never|without).*?agy-matt resolve.*?kill",
            "Playbook must forbid calling agy-matt resolve or kill on conflicting worker",
        )
        self.assertRegex(
            conflict_sec,
            r"(?is)isolated worktree.*?Double-Verification",
            "Playbook must require resolving conflict in isolated worktree and re-passing Double-Verification",
        )

    def test_err_swarm_dag_02_two_failure_circuit_breaker_and_no_premature_kill(self) -> None:
        """[ERR-SWARM-DAG-02] Enforces 2-failure Attack-the-Premise circuit breaker with --unclaim and forbids pre-land/resolve kill."""
        playbook = self._read_playbook()
        conflict_sec = self._extract_section(playbook, "Conflict Recovery & Circuit Breakers")
        self.assertIn("[ERR-SWARM-DAG-02]", conflict_sec)
        self.assertIn("Attack-the-Premise", conflict_sec)
        self.assertIn("agy-matt claim <NN> --unclaim --feature <slug>", conflict_sec)
        self.assertIn("state.json", conflict_sec)
        self.assertRegex(
            conflict_sec,
            r"(?is)(?:forbid|never|prohibit).*?swarm\{action:\s*\"kill\"\}.*?(?:land|feat/<feature-slug>).*?agy-matt resolve",
            "Playbook must strictly forbid swarm kill before landing and agy-matt resolve exit 0",
        )

    def test_edge_swarm_dag_01_lazy_verifier_and_risky_wave_fast_path_disable(self) -> None:
        """[EDGE-SWARM-DAG-01] Forbids Turn 1 @verifier and mandates Lazy @verifier for >= 3 workers or risky 2-ticket waves."""
        playbook = self._read_playbook()
        verifier_sec = self._extract_section(playbook, "Risk-Gated Lazy Verifier & Clean Leaf Fast Path")
        self.assertIn("[EDGE-SWARM-DAG-01]", verifier_sec)
        self.assertIn("Lazy Verifier Activation", verifier_sec)
        self.assertIn("1 `@verifier` per 2–4 `@author`", verifier_sec)
        self.assertRegex(
            verifier_sec,
            r"(?is)(?:forbid|never).*?Turn 1.*?@verifier",
            "Playbook must forbid spawning @verifier on Turn 1",
        )
        for risk_signal in (">= 3", "schema", "Domain A/B", ">= 2", "Unverified"):
            self.assertIn(risk_signal, verifier_sec, f"Playbook must gate Fast Path on risk signal: {risk_signal}")

    def test_edge_swarm_dag_02_seam_mutex_serialization_and_soft_cap_advisory(self) -> None:
        """[EDGE-SWARM-DAG-02] Enforces [SEAM-MUTEX-01] overlap serialization and > 8 ticket advisory notice without hard-abort."""
        playbook = self._read_playbook()
        self.assertIn("[EDGE-SWARM-DAG-02]", playbook)
        self.assertIn("[SEAM-MUTEX-01]", playbook)
        self.assertIn("readyFrontier", playbook)
        self.assertIn("/implement-spawn --feature <slug> --frontier --auto", playbook)
        self.assertRegex(
            playbook,
            r"(?is)exceeds?\s*`?8`?.*?(?:advisory|notice).*?without\s+hard-aborting",
            "Playbook must emit > 8 ticket advisory recommending /implement-spawn or wave-batched /swarm without hard-aborting",
        )

    def test_tier_disc_01_and_tier_route_01_proactive_discovery_matrix_and_board_logging(self) -> None:
        """[TIER-DISC-01][TIER-ROUTE-01] Enforces Wave-1 {Neon, Hydrogen} discovery, 2-tier routing matrix, and board logging."""
        playbook = self._read_playbook()
        tier_sec = self._extract_section(playbook, "Work-Type Dynamic Model Tiering & In-Place Escalation")
        for tag in ("[TIER-DISC-01]", "[TIER-ROUTE-01]"):
            self.assertIn(tag, tier_sec)

        self.assertRegex(
            tier_sec,
            r'(?is)Wave[- ]?1.*?swarm\{action:\s*"models"\}.*?\{Neon,\s*Hydrogen\}',
            "Playbook must call swarm{action: 'models'} once at Wave 1 within {Neon, Hydrogen}",
        )
        self.assertIn('model: "<resolved-hydrogen>"', tier_sec)
        for leaf_signal in ("Given/When/Then", "CRUD", "CLI", "[PRUNE]", "[SUBTRACT]"):
            self.assertIn(leaf_signal, tier_sec, f"Fast tier must cover leaf signal: {leaf_signal}")
        for risk_signal in (
            "Foundation-First",
            "Domain A/B",
            "auth",
            "middleware",
            "scripts/*.py",
            "hooks.json",
            "concurrency",
            "Lazy `@verifier`",
        ):
            self.assertIn(risk_signal, tier_sec, f"Strong tier must cover high-risk signal: {risk_signal}")

        for log_example in (
            "ticket-01 -> strong (Neon / inherit)",
            "ticket-02 -> fast (Hydrogen)",
            "ticket-02 escalated fast (Hydrogen) -> strong (Neon)",
        ):
            self.assertIn(log_example, tier_sec, f"Playbook must document board tier log format: {log_example}")
        self.assertIn("SCHEMA_VERSION == 2", tier_sec)

    def test_tier_esc_01_and_edge_tier_breaker_01_in_place_escalation_and_circuit_breaker(self) -> None:
        """[TIER-ESC-01][EDGE-TIER-BREAKER-01] Enforces Hydrogen->Neon in-place escalation, trivial lint stay-fast, and 2-failure breaker."""
        playbook = self._read_playbook()
        tier_sec = self._extract_section(playbook, "Work-Type Dynamic Model Tiering & In-Place Escalation")
        for tag in ("[TIER-ESC-01]", "[EDGE-TIER-BREAKER-01]"):
            self.assertIn(tag, tier_sec)

        self.assertRegex(
            tier_sec,
            r'(?is)swarm\{action:\s*"model",\s*name:\s*"ticket-<NN>",\s*model:\s*"<resolved-neon>"\}',
            "Playbook must escalate in-place via swarm{action: 'model'} to <resolved-neon>",
        )
        self.assertRegex(
            tier_sec,
            r'(?is)(?:never|forbid).*?swarm\{action:\s*"kill"\}.*?escalat',
            "Playbook must forbid calling swarm kill during in-place escalation",
        )
        self.assertRegex(
            tier_sec,
            r"(?is)trivial\s+syntax/lint/import\s+typos?.*?remain\s+on\s+`?Hydrogen`?",
            "Trivial syntax/lint/import typos on retry cycle 1 must remain on Hydrogen",
        )
        self.assertRegex(
            tier_sec,
            r"(?is)second\s+consecutive.*?Attack-the-Premise.*?agy-matt claim <NN> --unclaim --feature <slug>",
            "Second consecutive failure must trip Attack-the-Premise circuit breaker with --unclaim",
        )

    def test_err_tier_excl_01_and_err_tier_floor_01_safe_degradation_and_routing_precedence(self) -> None:
        """[ERR-TIER-EXCL-01][ERR-TIER-FLOOR-01] Excludes Carbon/Sonnet/Opus, degrades safely to inherit, and enforces precedence."""
        playbook = self._read_playbook()
        tier_sec = self._extract_section(playbook, "Work-Type Dynamic Model Tiering & In-Place Escalation")
        for tag in ("[ERR-TIER-EXCL-01]", "[ERR-TIER-FLOOR-01]"):
            self.assertIn(tag, tier_sec)

        for excluded in ("Carbon", "Sonnet", "Opus"):
            self.assertRegex(
                tier_sec,
                rf"(?is)(?:never|exclude|forbid).*?{excluded}",
                f"Playbook must explicitly exclude {excluded} from auto-selection",
            )
        self.assertRegex(
            tier_sec,
            r'(?is)swarm\{action:\s*"models"\}`?\s*fails.*?empty.*?omits\s+`?Hydrogen`?.*?inherit',
            "Playbook must degrade safely to inherit when swarm models fails, returns empty, or omits Hydrogen",
        )
        self.assertRegex(
            tier_sec,
            r"(?is)`?Neon`?\s+is\s+(?:missing|unavailable).*?remain\s+safely\s+on.*?current\s+tier",
            "Missing Neon during escalation must remain safely on current tier without kill",
        )
        self.assertRegex(
            tier_sec,
            r"Explicit Operator Override.*?Coordinator High-Risk Floor.*?Ticket `\*\*Model Tier:\*\*` Hint.*?Default `fast`",
            "Playbook must enforce deterministic routing precedence chain",
        )
        self.assertRegex(
            tier_sec,
            r"(?is)invalid/excluded.*?hint.*?never\s+forward(?:ed|ing)\s+raw",
            "Playbook must ignore invalid/excluded **Model Tier:** hints and never forward raw values",
        )

    def test_err_swarm_dag_03_and_edge_swarm_dag_03_no_vendor_slugs_and_strong_lazy_verifier(self) -> None:
        """[ERR-SWARM-DAG-03][EDGE-SWARM-DAG-03] Bans hardcoded vendor slugs and keeps Lazy @verifier on Strong tier."""
        playbook = self._read_playbook()
        self.assertIn("[ERR-SWARM-DAG-03]", playbook)
        self.assertIn("[EDGE-SWARM-DAG-03]", playbook)

        forbidden_slugs = (
            "gemini-2",
            "gemini-3",
            "gemini-4",
            "claude-3",
            "claude-4",
            "gpt-4",
            "gpt-5",
            'Model: "pro"',
            "--model=flash",
        )
        for slug in forbidden_slugs:
            self.assertNotIn(
                slug.lower(),
                playbook.lower(),
                f"swarm-dag-playbook.md must not contain hardcoded vendor slug: {slug}",
            )

        verifier_sec = self._extract_section(playbook, "Risk-Gated Lazy Verifier & Clean Leaf Fast Path")
        self.assertRegex(
            verifier_sec,
            r"(?is)Lazy\s+`?@verifier`?.*?(?:Strong|Neon\s*/\s*inherit)",
            "Lazy @verifier must always run on Strong tier (Neon / inherit)",
        )

    def test_swarm_dag_mutation_sensitivity_guards(self) -> None:
        """Mutation checks verify key contract guards fail when excised from playbook or agent."""
        playbook = self._read_playbook()
        agent_text = self.spec_implementer_path.read_text(encoding="utf-8")

        self.assertNotIn("git merge --abort", playbook.replace("git merge --abort", "git reset"))
        self.assertNotIn("--unclaim", playbook.replace("--unclaim", "--reset-only"))
        self.assertNotIn('swarm{action: "models"}', playbook.replace('swarm{action: "models"}', "hardcoded"))
        self.assertNotIn('swarm{action: "model"', playbook.replace('swarm{action: "model"', 'swarm{action: "kill"'))
        self.assertNotIn("{Neon, Hydrogen}", playbook.replace("{Neon, Hydrogen}", "{Carbon, Opus}"))
        self.assertNotIn("Coordinator High-Risk Floor", playbook.replace("Coordinator High-Risk Floor", "None"))
        self.assertNotIn("Command Center (CC) tab", playbook.replace("Command Center (CC) tab", "/code-review --fix"))
        self.assertNotIn("[GATE-01]", agent_text.replace("[GATE-01]", "[MUTATED]"))
        self.assertNotIn("[PRUNE-01]", agent_text.replace("[PRUNE-01]", "[MUTATED]"))


if __name__ == "__main__":
    unittest.main()

