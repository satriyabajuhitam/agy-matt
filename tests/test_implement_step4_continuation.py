#!/usr/bin/env python3
"""
Contract tests for Ticket 05: Prevent Narration-Only Turn Exits in /implement Step 4
and Bind ticketId in execution-state.json.

Covers scenarios:
- [CONT-01]: Step 4 Milestone 3 blockquote paired in same tool-call turn with execution-state.json
  update (STAGE_4_DOUBLE_VERIFY) and physical Double-Verification run_command; bans narration-only turns.
- [CONT-02]: Step 3 item 3 Milestone 2 blockquote paired in same tool-call turn with invoke_subagent
  (or Fast Path transition to Step 4 with execution-state.json + run_command); bans standalone
  narration-only milestone turns.
- [STATE-TICKET-01]: Step 1 item 5 State Initialization binds "ticketId": "<NN>" alongside
  "feature" and "activeStage" in execution-state.json for spawner.py telemetry filtering.
- [ERR-CONT-01]: Retains [GATE-01], [STATE-01], [STATE-02], [PRE-01], [PRE-02], [TERM-01], and
  canonical agy-matt CLI contracts alongside same-turn tool-call pairing on Milestone 2 and Milestone 3.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
import time
import unittest

from scripts.agy_matt.spawner import probe_worker_activity

REPO_ROOT = Path(__file__).resolve().parent.parent
IMPLEMENT_SKILL_PATH = REPO_ROOT / "skills" / "implement" / "SKILL.md"


def _extract_section(
    markdown: str,
    heading_prefix: str,
    next_heading_prefix: str | None = None,
) -> str:
    """Extract a bounded markdown section; return empty string if either boundary is missing."""
    start = markdown.find(heading_prefix)
    if start == -1:
        return ""
    if next_heading_prefix is None:
        return markdown[start:]
    end = markdown.find(next_heading_prefix, start + len(heading_prefix))
    if end == -1:
        return ""
    return markdown[start:end]


def validate_step4_continuation_contracts(skill_text: str) -> list[str]:
    """Validate [CONT-01], [CONT-02], [STATE-TICKET-01], and [ERR-CONT-01] against SKILL.md."""
    errors: list[str] = []

    step1 = _extract_section(skill_text, "### Step 1:", "### Step 2:")
    state_init = _extract_section(
        step1,
        "5. **State Initialization ([STATE-01])**:",
        "6. **Branch Check",
    )
    if not state_init:
        errors.append("[STATE-TICKET-01] Missing Step 1 item 5 State Initialization section")
    else:
        for required_snippet in (
            ".scratch/<feature-slug>/execution-state.json",
            '"feature": "<feature-slug>"',
            '"ticketId": "<NN>"',
            '"activeStage": "STAGE_2_BUILDER"',
            "spawner.py",
        ):
            if required_snippet not in state_init:
                errors.append(
                    f"[STATE-TICKET-01] Step 1 item 5 missing required token: {required_snippet}"
                )

    step3 = _extract_section(skill_text, "### Step 3: Adaptive Review Gate", "### Step 4:")
    milestone2 = _extract_section(
        step3,
        "3. **Milestone 2 Notification",
        "4. **Dispatch Active Improvement Worker",
    )
    if not milestone2:
        errors.append("[CONT-02] Missing Step 3 item 3 Milestone 2 Notification section")
    else:
        positive_m2 = re.search(
            r"(?is)on\s+escalation,\s+emit\s+the\s+blockquote\s+`?> 🔍 \*\*Stage 2 \(Improvement\)\*\*.*?`?"
            r"\s+\*\*in\s+the\s+same\s+tool-call\s+turn\*\*\s+alongside\s+dispatching\s+Stage\s+2\s+`?invoke_subagent`?",
            milestone2,
        )
        if not positive_m2:
            errors.append(
                "[CONT-02] Step 3 item 3 must positively mandate emitting Stage 2 blockquote "
                "in the same tool-call turn alongside invoke_subagent"
            )
        fast_path_m2 = re.search(
            r"(?is)on\s+fast\s+path,\s+skip\s+stage\s+2\s+and\s+advance\s+directly\s+to\s+step\s+4"
            r"\s+in\s+the\s+same\s+tool-call\s+turn\s+alongside\s+updating\s+`?execution-state\.json`?\s+and\s+invoking\s+`?run_command`?",
            milestone2,
        )
        if not fast_path_m2:
            errors.append(
                "[CONT-02] Step 3 item 3 must direct Fast Path directly to Step 4 in the same "
                "tool-call turn without emitting Stage 2 blockquote"
            )
        ban_m2 = re.search(
            r"(?is)\*\*MUST NOT\*\*\s+emit\s+the\s+`?> 🔍 \*\*Stage 2 \(Improvement\)\*\*`?"
            r"\s+milestone\s+blockquote\s+as\s+a\s+standalone\s+narration-only\s+turn\s+with\s+zero\s+tool\s+calls",
            milestone2,
        )
        if not ban_m2:
            errors.append(
                "[CONT-02] Step 3 item 3 must explicitly prohibit standalone narration-only turns "
                "with zero tool calls"
            )

    step4 = _extract_section(
        skill_text,
        "### Step 4: Milestone 3 Notification & Double-Verification Gate",
        "### Step 5:",
    )
    milestone3 = _extract_section(
        step4,
        "1. **Milestone 3 Notification",
        "2. **Coordinator Continuation Mandate",
    )
    double_verify = _extract_section(
        step4,
        "3. **Double-Verification Execution**:",
        "4. **Bounded Verification Output Invariant",
    )
    if not milestone3 or not double_verify:
        errors.append("[CONT-01] Missing Step 4 Milestone 3 or Double-Verification Execution section")
    else:
        for state_token in (
            ".scratch/<feature-slug>/execution-state.json",
            '"activeStage": "STAGE_4_DOUBLE_VERIFY"',
            '"3_adaptive_review": "COMPLETED"',
            '"4_double_verification": "IN_PROGRESS"',
        ):
            if state_token not in milestone3:
                errors.append(f"[CONT-01] Step 4 item 1 missing state token: {state_token}")

        positive_m3 = re.search(
            r"(?is)emit\s+the\s+blockquote\s+`?> 🛡️ \*\*Stage 3 \(Verification Gate\)\*\*.*?`?"
            r"\s+\*\*in\s+the\s+same\s+tool-call\s+turn\*\*\s+alongside\s+updating\s+`?\.scratch/<feature-slug>/execution-state\.json`?"
            r".*?AND\s+invoking\s+the\s+physical\s+Double-Verification\s+`?run_command`?",
            milestone3,
        )
        if not positive_m3:
            errors.append(
                "[CONT-01] Step 4 item 1 must positively mandate emitting Stage 3 blockquote in the "
                "same tool-call turn alongside execution-state.json update and run_command"
            )

        ban_m3 = re.search(
            r"(?is)\*\*MUST NOT\*\*\s+emit\s+the\s+`?> 🛡️ \*\*Stage 3 \(Verification Gate\)\*\*`?"
            r"\s+blockquote\s+as\s+a\s+standalone\s+narration-only\s+turn\s+with\s+zero\s+tool\s+calls",
            milestone3,
        )
        if not ban_m3:
            errors.append(
                "[CONT-01] Step 4 item 1 must explicitly prohibit standalone narration-only turns "
                "with zero tool calls"
            )

        if "run_command" not in double_verify or "exit code 0" not in double_verify:
            errors.append(
                "[CONT-01] Step 4 item 3 must require physical run_command execution with exit code 0"
            )

    for marker in ("[GATE-01]", "[STATE-01]", "[STATE-02]", "[PRE-01]", "[PRE-02]", "[TERM-01]"):
        if marker not in skill_text:
            errors.append(f"[ERR-CONT-01] Missing core invariant marker: {marker}")

    for cli_cmd in (
        "agy-matt resolve --validate-concurrency",
        "agy-matt claim",
        "agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>",
    ):
        if cli_cmd not in skill_text:
            errors.append(f"[ERR-CONT-01] Missing canonical CLI contract: {cli_cmd}")

    return errors


class TestImplementStep4ContinuationContracts(unittest.TestCase):
    """Contract assertions for skills/implement/SKILL.md anti-narration-only & ticketId bindings."""

    skill_text: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.skill_text = IMPLEMENT_SKILL_PATH.read_text(encoding="utf-8")

    def test_live_skill_satisfies_all_continuation_and_state_contracts(self) -> None:
        """[CONT-01][CONT-02][STATE-TICKET-01][ERR-CONT-01] Live SKILL.md satisfies all contract gates."""
        errors = validate_step4_continuation_contracts(self.skill_text)
        self.assertEqual(errors, [], "Unexpected contract violations:\n" + "\n".join(errors))

    def test_contract_validator_rejects_inverted_narration_only_and_missing_ticket_id(self) -> None:
        """[ERR-CONT-01] Negative falsification: rejects narration-only permission and omitted ticketId."""
        # 1. Inverted Step 4 mandate ("MUST NOT emit ... in the same tool-call turn") must fail
        inverted_step4 = self.skill_text.replace(
            "**in the same tool-call turn** alongside updating",
            "NEVER in the same tool-call turn alongside updating",
        )
        errors_step4 = validate_step4_continuation_contracts(inverted_step4)
        self.assertTrue(
            any("[CONT-01]" in e for e in errors_step4),
            f"Expected [CONT-01] failure on inverted Step 4 pairing, got: {errors_step4}",
        )

        # 2. Removing Step 4 zero-tool-calls prohibition must fail
        unbanned_m3 = self.skill_text.replace(
            "**MUST NOT** emit the `> 🛡️ **Stage 3 (Verification Gate)**` blockquote as a standalone narration-only turn with zero tool calls",
            "MAY emit the `> 🛡️ **Stage 3 (Verification Gate)**` blockquote as a standalone narration-only turn with zero tool calls",
        )
        errors_unbanned = validate_step4_continuation_contracts(unbanned_m3)
        self.assertTrue(
            any("[CONT-01]" in e for e in errors_unbanned),
            f"Expected [CONT-01] failure when narration-only ban is removed, got: {errors_unbanned}",
        )

        # 3. Missing ticketId in Step 1 item 5 must fail
        no_ticket_id = self.skill_text.replace('`"ticketId": "<NN>"`, ', "")
        self.assertNotEqual(no_ticket_id, self.skill_text, "Mutation must remove ticketId token")
        errors_ticket = validate_step4_continuation_contracts(no_ticket_id)
        self.assertTrue(
            any("[STATE-TICKET-01]" in e for e in errors_ticket),
            f"Expected [STATE-TICKET-01] failure when ticketId is omitted, got: {errors_ticket}",
        )

    def test_spawner_filters_stage_telemetry_by_ticket_id_from_execution_state(self) -> None:
        """[STATE-TICKET-01] spawner.probe_worker_activity reads STAGE_4_DOUBLE_VERIFY only for matching ticketId."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feature_dir = Path(tmpdir) / ".scratch" / "retro-boundary-and-three-stage-flow"
            feature_dir.mkdir(parents=True, exist_ok=True)
            (feature_dir / "execution-state.json").write_text(
                json.dumps(
                    {
                        "feature": "retro-boundary-and-three-stage-flow",
                        "ticketId": "05",
                        "activeStage": "STAGE_4_DOUBLE_VERIFY",
                        "3_adaptive_review": "COMPLETED",
                        "4_double_verification": "IN_PROGRESS",
                    }
                ),
                encoding="utf-8",
            )

            now_ts = time.time() + 10.0
            started_ts = now_ts - 120.0
            matching = probe_worker_activity(
                feature_dir=feature_dir,
                ticket_id="05",
                conversation_id=None,
                started_at=started_ts,
                now=now_ts,
            )
            self.assertEqual(matching.stage, "STAGE_4_DOUBLE_VERIFY")
            self.assertEqual(matching.source, "execution-state.json")

            mismatched = probe_worker_activity(
                feature_dir=feature_dir,
                ticket_id="06",
                conversation_id=None,
                started_at=started_ts,
                now=now_ts,
            )
            self.assertEqual(mismatched.stage, "unknown")
            self.assertNotEqual(mismatched.source, "execution-state.json")


if __name__ == "__main__":
    unittest.main()
