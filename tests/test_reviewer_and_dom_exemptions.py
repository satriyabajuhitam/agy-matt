"""
Tests for Ticket 04: Code Reviewer & TypeScript Pragmatic Exemptions.
Validates full-stack exemptions in agents/code-reviewer.md,
skills/code-review/resources/fowler-smells.md, rules/typescript-standards.md,
and rules/AGENTS.md.
"""

import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.agy_matt.phase import StateValidationError, report_phase, validate_report_inputs
from scripts.agy_matt.state import FeatureState, PhaseState, TicketState, save_state


class TestCodeReviewerAndDomExemptions(unittest.TestCase):
    def test_code_reviewer_prompt_exemptions(self) -> None:
        reviewer_file = REPO_ROOT / "agents" / "code-reviewer.md"
        self.assertTrue(reviewer_file.is_file(), "agents/code-reviewer.md must exist")
        content = reviewer_file.read_text(encoding="utf-8")

        # Must mention Middle Man exemption for controllers/route handlers/server actions
        self.assertIn("Middle Man", content)
        self.assertTrue(
            any(
                term in content
                for term in [
                    "Route Handler",
                    "route handler",
                    "Server Action",
                    "server action",
                    "controller",
                ]
            ),
            "agents/code-reviewer.md must exempt thin full-stack controllers/route handlers/server actions from Middle Man",
        )

        # Must mention Shotgun Surgery exemption for schema/migration/form modifications
        self.assertIn("Shotgun Surgery", content)
        self.assertTrue(
            any(
                term in content
                for term in [
                    "migration",
                    "schema",
                    "database column",
                    "column modification",
                ]
            ),
            "agents/code-reviewer.md must exempt cross-layer database column/schema modifications from Shotgun Surgery",
        )

    def test_fowler_smells_fullstack_exemptions(self) -> None:
        fowler_file = (
            REPO_ROOT / "skills" / "code-review" / "resources" / "fowler-smells.md"
        )
        self.assertTrue(
            fowler_file.is_file(),
            "skills/code-review/resources/fowler-smells.md must exist",
        )
        content = fowler_file.read_text(encoding="utf-8")

        # Smell #7 Shotgun Surgery exemption note
        self.assertIn("Shotgun Surgery", content)
        self.assertTrue(
            "migration" in content.lower() or "schema" in content.lower(),
            "Smell #7 must note schema/migration exemptions for relational full-stack apps",
        )

        # Smell #11 Middle Man exemption note
        self.assertIn("Middle Man", content)
        self.assertTrue(
            "controller" in content.lower()
            or "route handler" in content.lower()
            or "server action" in content.lower(),
            "Smell #11 must note controller/route handler/server action exemptions for full-stack apps",
        )

    def test_typescript_standards_dom_exception(self) -> None:
        ts_standards_file = REPO_ROOT / "rules" / "typescript-standards.md"
        self.assertTrue(
            ts_standards_file.is_file(), "rules/typescript-standards.md must exist"
        )
        content = ts_standards_file.read_text(encoding="utf-8")

        # Scoped type assertions on browser DOM event targets
        self.assertIn("HTMLInputElement", content)
        self.assertTrue(
            "DOM" in content or "event" in content.lower(),
            "rules/typescript-standards.md must explicitly permit scoped browser DOM event assertions",
        )

    def test_agents_rule_dom_exception(self) -> None:
        agents_rule_file = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(agents_rule_file.is_file(), "rules/AGENTS.md must exist")
        content = agents_rule_file.read_text(encoding="utf-8")

        # Resolve Antigravity @[label](path) includes if present
        for match in re.finditer(r"@\[[^\]]*\]\(([^)]+)\)", content):
            inc_file = (REPO_ROOT / "rules" / match.group(1)).resolve()
            if inc_file.is_file():
                content += "\n" + inc_file.read_text(encoding="utf-8")

        # Consolidated rules section 2 must permit scoped DOM event assertions
        self.assertIn("HTMLInputElement", content)
        self.assertTrue(
            "DOM" in content or "event" in content.lower(),
            "rules/AGENTS.md section 2 must explicitly document scoped DOM event target assertion exemption",
        )


class TestCodeReviewTriageFailedGuardAndAckAudit(unittest.TestCase):
    """[TRIAGE-01], [ERR-TRIAGE-01], [EDGE-TRIAGE-01] contracts for /code-review and agents/code-reviewer.md."""

    def setUp(self) -> None:
        self.skill_file = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        self.ref_file = (
            REPO_ROOT
            / "skills"
            / "code-review"
            / "references"
            / "subagent-prompts-and-rationalizations.md"
        )
        self.template_file = (
            REPO_ROOT / "skills" / "code-review" / "resources" / "review-artifact-template.md"
        )
        self.agent_file = REPO_ROOT / "agents" / "code-reviewer.md"

    def test_triage_01_four_category_triage_and_ack_audit(self) -> None:
        files = {
            "skills/code-review/SKILL.md": self.skill_file.read_text(encoding="utf-8"),
            "subagent-prompts-and-rationalizations.md": self.ref_file.read_text(encoding="utf-8"),
            "review-artifact-template.md": self.template_file.read_text(encoding="utf-8"),
            "agents/code-reviewer.md": self.agent_file.read_text(encoding="utf-8"),
        }
        for name, text in files.items():
            for category in ("PROPOSE FIX", "CONTEST", "ESCALATE", "DECLINE"):
                self.assertIn(
                    category,
                    text,
                    f"{name} must codify triage category '{category}' [TRIAGE-01]",
                )
            self.assertRegex(
                text,
                r"(?is)CONTEST.*(?:file|symbol|line|terminal|evidence)",
                f"{name} must require checkable file/symbol/terminal evidence for CONTEST [TRIAGE-01]",
            )
            self.assertRegex(
                text,
                r"(?is)ESCALATE.*(?:PASS|auto-clearance|human)",
                f"{name} must specify ESCALATE blocks PASS auto-clearance for human decision [TRIAGE-01]",
            )

        for name in ("skills/code-review/SKILL.md", "subagent-prompts-and-rationalizations.md", "agents/code-reviewer.md"):
            text = files[name]
            self.assertIn(
                "[⏳ ACK]",
                text,
                f"{name} must enforce lingering [⏳ ACK] diff auditing [TRIAGE-01]",
            )
            self.assertRegex(
                text,
                r"(?is)\[⏳ ACK\].*(?:empirical test|scheduled.*test)",
                f"{name} must flag lingering bare [⏳ ACK] until scheduled empirical test passes [TRIAGE-01]",
            )

    def test_err_triage_01_failed_reviewer_guard_not_run(self) -> None:
        skill_text = self.skill_file.read_text(encoding="utf-8")
        ref_text = self.ref_file.read_text(encoding="utf-8")
        tpl_text = self.template_file.read_text(encoding="utf-8")

        for name, text in (
            ("skills/code-review/SKILL.md", skill_text),
            ("subagent-prompts-and-rationalizations.md", ref_text),
            ("review-artifact-template.md", tpl_text),
        ):
            self.assertIn(
                "NOT_RUN",
                text,
                f"{name} must explicitly record failed reviewer axes as NOT_RUN [ERR-TRIAGE-01]",
            )

        self.assertRegex(
            skill_text + "\n" + ref_text,
            r"(?is)max_retries\s*=\s*1|retry\s+at\s+most\s+once",
            "Code review must cap failed reviewer retries at max_retries = 1 [ERR-TRIAGE-01]",
        )
        self.assertIn(
            "--reviewer-status NOT_RUN",
            skill_text + "\n" + ref_text,
            "Code review must document exact CLI flag '--reviewer-status NOT_RUN' for agy-matt report [ERR-TRIAGE-01]",
        )
        self.assertTrue(
            "--axis-standards NOT_RUN" in skill_text + "\n" + ref_text
            and "--axis-spec NOT_RUN" in skill_text + "\n" + ref_text,
            "Code review must document exact axis CLI flags '--axis-standards NOT_RUN' and '--axis-spec NOT_RUN' [ERR-TRIAGE-01]",
        )
        self.assertIn("Four-Category Review Triage", ref_text)

        # Behavioral verification against live scripts/agy_matt/phase.py guard
        with self.assertRaises(StateValidationError) as ctx_rev:
            validate_report_inputs("PASS", reviewer_status="NOT_RUN")
        self.assertIn("[ERR-REV-NOTRUN]", str(ctx_rev.exception))

        with self.assertRaises(StateValidationError) as ctx_std:
            validate_report_inputs("PASS", axis_standards="NOT_RUN")
        self.assertIn("[ERR-REV-NOTRUN]", str(ctx_std.exception))

        with self.assertRaises(StateValidationError) as ctx_spec:
            validate_report_inputs("PASS", axis_spec="NOT_RUN")
        self.assertIn("[ERR-REV-NOTRUN]", str(ctx_spec.exception))

    def test_behavioral_not_run_and_circuit_breaker_escalation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            feat_dir = Path(tmp) / ".scratch" / "triage-demo"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True, exist_ok=True)
            (issues_dir / "01-ticket.md").write_text(
                "---\ntitle: Ticket 01\nstatus: resolved\n---\n# 01: Ticket 01\n",
                encoding="utf-8",
            )
            state = FeatureState(
                schemaVersion=2,
                feature="triage-demo",
                title="Triage Demo",
                mission="Verify NOT_RUN and churn circuit breaker.",
                branch="feat/triage-demo",
                createdAt="2026-12-01T00:00:00Z",
                updatedAt="2026-12-01T00:00:00Z",
                activePhase="code-review",
                phases={
                    "1": PhaseState(status="✅ completed", deliverable="`GLOSSARY.md`"),
                    "2": PhaseState(status="✅ completed", deliverable="`.scratch/triage-demo/spec.md`"),
                    "3": PhaseState(status="✅ completed", deliverable="`.scratch/triage-demo/issues/*.md`"),
                    "4": PhaseState(status="✅ completed (1/1 resolved)", deliverable="Commits"),
                    "5": PhaseState(status="🟡 in-progress", deliverable="`.scratch/triage-demo/code-review.md`"),
                    "6": PhaseState(status="⬜ pending", deliverable="`.scratch/triage-demo/security-audit.md`"),
                    "7": PhaseState(status="⬜ pending", deliverable="Draft PR"),
                },
                tickets={"01": TicketState(file="01-ticket.md", title="Ticket 01", status="resolved")},
            )
            save_state(feat_dir, state)

            res1 = report_phase(
                feat_dir,
                "code-review",
                "FAIL",
                reviewer_status="NOT_RUN",
                axis_standards="NOT_RUN",
                summary="Standards subagent failed after retry",
                render=True,
            )
            self.assertEqual(res1.fix_loop_count, 1)
            self.assertIn("axis_standards: NOT_RUN", res1.payload)
            self.assertIn("reviewer_status: NOT_RUN", res1.payload)
            self.assertNotIn("✅ completed", res1.status)

            res2 = report_phase(
                feat_dir,
                "code-review",
                "FAIL",
                summary="ESCALATION_CIRCUIT_BREAKER_TRIGGERED",
                render=True,
            )
            self.assertEqual(res2.fix_loop_count, 2)
            self.assertEqual(res2.active_phase, "escalation")
            self.assertEqual(res2.status, "⚠️ escalated-to-human")
            self.assertIsNotNone(res2.task_graph_path)
            assert res2.task_graph_path is not None
            self.assertIn("⚠️ escalated-to-human", res2.task_graph_path.read_text(encoding="utf-8"))

    def test_edge_triage_01_settled_vs_fixed_churn_and_core_integrity(self) -> None:
        skill_text = self.skill_file.read_text(encoding="utf-8")
        ref_text = self.ref_file.read_text(encoding="utf-8")
        combined = skill_text + "\n" + ref_text

        self.assertRegex(
            combined,
            r"(?is)settled.{0,20}fixed|previously\s+(?:settled|fixed)",
            "Code review must track settled-vs-fixed findings across --fix loops [EDGE-TRIAGE-01]",
        )
        self.assertRegex(
            combined,
            r"(?is)oscillat|churn",
            "Code review must detect churn / oscillating edits across --fix loops [EDGE-TRIAGE-01]",
        )
        self.assertIn("fixLoopCount >= 2", skill_text)
        self.assertIn("ESCALATION_CIRCUIT_BREAKER_TRIGGERED", skill_text)
        self.assertIn("⚠️ escalated-to-human", skill_text)
        self.assertIn("Command Center", skill_text)

        # CORE_OPERATIONAL_SKILLS and <= 24,000 byte invariants
        self.assertRegex(skill_text, r"(?m)^## Common Rationalizations\b")
        self.assertRegex(skill_text, r"(?m)^## Red Flags\b")
        self.assertLessEqual(len(self.skill_file.read_bytes()), 24000)
        self.assertLessEqual(len(self.agent_file.read_bytes()), 24000)


if __name__ == "__main__":
    unittest.main()
