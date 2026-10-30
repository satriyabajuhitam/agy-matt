#!/usr/bin/env python3
"""
tests/test_bug_diagnoser_swarm.py
Unit test suite for Track 38 / Ticket 01: Three-Stage Ephemeral Swarm Orchestration.
Validates scenarios [SWARM-01], [SWARM-02], [ERR-SWARM-01], [EDGE-SWARM-01],
[ERR-SWARM-02], and [ERR-SWARM-03] in skills/diagnosing-bugs/SKILL.md and supporting validators.
"""

import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))


class DiagnosticHandoffValidationError(ValueError):
    """Raised when a diagnostic Three-Tag brief fails schema validation."""
    pass


class EphemeralConversationReuseError(ValueError):
    """Raised when a coordinator attempts cross-stage subagent conversation reuse ([EPHM-02])."""
    pass


def validate_diagnostic_three_tag_brief(brief: str) -> dict[str, str]:
    """
    Validates the standardized Three-Tag Contract for /diagnosing-bugs handoff:
    Encloses <original_symptom>, <repro_command>, and <instructions>.
    Prohibits raw terminal traces or verbose output dumps.
    Returns parsed dictionary of tag contents if valid.
    """
    if not isinstance(brief, str) or not brief.strip():
        raise DiagnosticHandoffValidationError("Diagnostic handoff brief must be a non-empty string")

    if len(brief) > 32000:
        raise DiagnosticHandoffValidationError(
            "Diagnostic handoff brief exceeds maximum allowed length (32,000 characters); "
            "persist large payloads to .scratch/diagnostics/<bug-id>/ and reference via path"
        )

    required_tags = ["original_symptom", "repro_command", "instructions"]
    parsed: dict[str, str] = {}

    for tag in required_tags:
        open_matches = re.findall(rf"<{tag}(?:\s+[^>]*)?>", brief)
        close_matches = re.findall(rf"</{tag}\s*>", brief)

        if len(open_matches) == 0 or len(close_matches) == 0:
            raise DiagnosticHandoffValidationError(
                f"Missing required tag <{tag}> in diagnostic handoff brief"
            )
        if len(open_matches) > 1 or len(close_matches) > 1:
            raise DiagnosticHandoffValidationError(
                f"Duplicate tag <{tag}> detected in diagnostic handoff brief; each tag must appear exactly once"
            )

        pattern = rf"<{tag}(?:\s+[^>]*)?>\s*(.*?)\s*</{tag}\s*>"
        match = re.search(pattern, brief, re.DOTALL)
        if not match:
            raise DiagnosticHandoffValidationError(
                f"Malformed tag <{tag}> in diagnostic handoff brief"
            )

        val = match.group(1).strip()
        if not val:
            raise DiagnosticHandoffValidationError(
                f"Tag <{tag}> cannot be empty in diagnostic handoff brief"
            )

        if len(val) > 12000:
            raise DiagnosticHandoffValidationError(
                f"Tag <{tag}> exceeds maximum character limit (12,000 chars); "
                f"persist large contents to .scratch/diagnostics/<bug-id>/ and pass file path"
            )

        for other_tag in required_tags:
            if re.search(rf"</?{other_tag}(?:\s+[^>]*)?>", val):
                raise DiagnosticHandoffValidationError(
                    f"Tag <{tag}> cannot contain nested tag <{other_tag}>"
                )

        parsed[tag] = val

    banned_trace_indicators = [
        r"(?i)traceback \(most recent call last\):",
        r"(?i)npm ERR!",
        r"(?i)yarn run v\d+",
        r"(?i)=== Raw Terminal Output ===",
        r"(?i)=== Terminal Output ===",
        r"(?i)==+\s*(?:failures|errors)\s*==+",
        r"(?i)==+\s*short test summary info\s*==+",
        r"(?i)FAILED\s+[\w/.-]+::",
        r"(?i)FAIL:\s+test_\w+",
        r"(?i)ERROR:\s+test_\w+",
        r"^\s+at\s+[\w.<>$]+\s+\([^)]+:\d+:\d+\)",
        r"^\s+at\s+async\s+[\w.<>$]+",
        r"(?i)panic:\s+runtime\s+error:",
        r"(?i)thread\s+'.*'\s+panicked\s+at",
        r"(?i)fatal\s+error:\s+out\s+of\s+memory",
        r"\x1b\[[0-9;]*[a-zA-Z]",
    ]
    for banned in banned_trace_indicators:
        if re.search(banned, brief, re.MULTILINE):
            raise DiagnosticHandoffValidationError(
                "Diagnostic handoff brief contains prohibited raw terminal traces; use disk pointers instead"
            )

    repro_cmd = parsed["repro_command"]
    repro_lines = [line.strip() for line in repro_cmd.splitlines() if line.strip()]
    if any(line.startswith(("$ ", "> ", "# ")) for line in repro_lines):
        raise DiagnosticHandoffValidationError(
            "Tag <repro_command> must contain an executable command or script path, not raw terminal session logs"
        )
    if len(repro_lines) > 5:
        raise DiagnosticHandoffValidationError(
            "Tag <repro_command> exceeds 5 lines; persist complex reproduction scripts to "
            ".scratch/diagnostics/<bug-id>/repro.sh instead of dumping inline"
        )

    return parsed


def validate_ephemeral_subagent_dispatch(
    stage: int,
    prior_stage_subagent_ids: list[str],
    target_subagent_id: str,
) -> bool:
    """
    Enforces prohibition of cross-stage subagent conversation reuse ([EPHM-02], [ERR-SWARM-03]).
    Stage 2 or Stage 3 must not reuse prior subagent conversation IDs via send_message.
    """
    if stage < 1:
        raise ValueError("Diagnostic stage must be an integer >= 1")

    if target_subagent_id is None or not isinstance(target_subagent_id, str):
        raise ValueError("Target subagent ID must be a non-empty string")

    normalized_target = target_subagent_id.strip().casefold()
    if not normalized_target:
        raise ValueError("Target subagent ID cannot be empty or whitespace")

    if not isinstance(prior_stage_subagent_ids, (list, tuple, set)):
        raise ValueError("Prior stage subagent IDs must be a list, tuple, or set of strings")

    normalized_priors = {
        s.strip().casefold()
        for s in prior_stage_subagent_ids
        if isinstance(s, str) and s.strip()
    }
    if normalized_target in normalized_priors:
        raise EphemeralConversationReuseError(
            f"[EPHM-02] Cross-stage subagent conversation reuse prohibited: "
            f"Stage {stage} attempted to reuse prior subagent conversation ID '{target_subagent_id}'"
        )
    return True


class TestSWARMBugDiagnoserOrchestration(unittest.TestCase):
    """Verifies Requirement: Three-Stage Ephemeral Swarm Orchestration ([SWARM-01], [SWARM-02])."""

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/diagnosing-bugs/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")

    def test_swarm_01_three_stage_ephemeral_swarm_dispatch(self) -> None:
        content = self.content

        self.assertIn("[SWARM-01]", content)
        self.assertIn("Pipeline Coordinator", content)
        self.assertRegex(content, r"(?i)zero\s+monolithic\s+debugging|monolithic\s+debugging.*?prohibited")

        self.assertIn("bug-diagnoser", content)
        self.assertIn('Role: "Bug Isolator"', content)
        self.assertIn('Workspace: "inherit"', content)
        self.assertRegex(content, r"(?i)<\s*5s|under\s+5\s+seconds|fast\s*\(\s*<\s*5s\s*\)")
        self.assertRegex(content, r"\.scratch/diagnostics/<bug-id>/repro\.sh|\.scratch/diagnostics/.*?/repro\.sh")

        self.assertIn("Adversarial Hypothesis & Falsification Worker", content)
        self.assertRegex(content, r"(?i)pristine\s+context\s+window|0\s+prior\s+tokens|fresh\s+context\s+ID")

        self.assertIn("Regression & Fix Worker", content)
        self.assertRegex(content, r"(?i)15,?000\s+tokens|lean\s+context\s+window")

    def test_swarm_02_three_tag_state_handoff_across_ephemeral_stages(self) -> None:
        content = self.content

        self.assertIn("[SWARM-02]", content)

        self.assertIn("<original_symptom>", content)
        self.assertIn("</original_symptom>", content)
        self.assertIn("<repro_command>", content)
        self.assertIn("</repro_command>", content)
        self.assertIn("<instructions>", content)
        self.assertIn("</instructions>", content)

        self.assertRegex(content, r"(?i)without\s+dumping\s+raw\s+terminal\s+traces|strictly\s+prohibited\s+from\s+dumping\s+raw")
        self.assertRegex(content, r"(?i)3\s+to\s+5\s+ranked\s+falsifiable\s+predictions|3–5\s+ranked\s+hypotheses")
        self.assertRegex(content, r"\.scratch/diagnostics/<bug-id>/diagnosis\.md|\.scratch/diagnostics/.*?/diagnosis\.md")

    def test_err_swarm_01_stage_1_timeout_and_unexecutable_harness(self) -> None:
        content = self.content

        self.assertIn("[ERR-SWARM-01]", content)
        self.assertRegex(content, r"(?i)10\s+seconds|timeout")
        self.assertRegex(content, r"(?i)mock\s+out\s+slow\s+external\s+network|isolate(s)?\s+load-bearing\s+elements")
        self.assertRegex(content, r"(?i)2\s+refactor\s+attempts|after\s+2\s+attempts")

    def test_edge_swarm_01_flake_amplification_loop(self) -> None:
        content = self.content

        self.assertIn("[EDGE-SWARM-01]", content)
        self.assertRegex(content, r"(?i)100(-|\s+)iteration|concurrency\s+stress|micro-timing\s+delays")
        self.assertRegex(content, r"(?i)50%|reproduction\s+rate")

    def test_err_swarm_02_three_tag_handoff_schema_validation(self) -> None:
        content = self.content

        self.assertIn("[ERR-SWARM-02]", content)
        self.assertRegex(content, r"(?i)schema\s+validator|intercepts\s+the\s+brief|rejects\s+the\s+incomplete\s+payload")

        valid_brief = """
<original_symptom>
User reports TypeError: Cannot read properties of undefined (reading 'digest') in webhook worker.
</original_symptom>

<repro_command>
pytest tests/test_webhook_worker.py -k "test_payload_digest_null"
</repro_command>

<instructions>
Formulate 3 to 5 ranked falsifiable predictions, inject tagged probes [DEBUG-xxxx], and record findings to .scratch/diagnostics/bug-101/diagnosis.md.
</instructions>
"""
        parsed = validate_diagnostic_three_tag_brief(valid_brief)
        self.assertIn("TypeError", parsed["original_symptom"])
        self.assertIn("pytest", parsed["repro_command"])
        self.assertIn("3 to 5 ranked", parsed["instructions"])

        missing_repro = """
<original_symptom>
Webhook failure
</original_symptom>
<instructions>
Investigate
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx_missing:
            validate_diagnostic_three_tag_brief(missing_repro)
        self.assertIn("repro_command", str(ctx_missing.exception))

        empty_symptom = """
<original_symptom>
</original_symptom>
<repro_command>
pytest tests/test_bug.py
</repro_command>
<instructions>
Investigate
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx_empty:
            validate_diagnostic_three_tag_brief(empty_symptom)
        self.assertIn("original_symptom", str(ctx_empty.exception))

        traceback_brief = """
<original_symptom>
Traceback (most recent call last):
  File "main.py", line 42, in <module>
    crash()
</original_symptom>
<repro_command>
pytest tests/test_bug.py
</repro_command>
<instructions>
Investigate
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx_tb:
            validate_diagnostic_three_tag_brief(traceback_brief)
        self.assertIn("prohibited raw terminal traces", str(ctx_tb.exception))

    def test_err_swarm_02_duplicate_tags_rejection(self) -> None:
        duplicate_brief = """
<original_symptom>
First symptom description
</original_symptom>
<original_symptom>
Second conflicting symptom description
</original_symptom>
<repro_command>
pytest tests/test_race.py
</repro_command>
<instructions>
Investigate
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx:
            validate_diagnostic_three_tag_brief(duplicate_brief)
        self.assertIn("Duplicate tag <original_symptom>", str(ctx.exception))

    def test_err_swarm_02_nested_tags_rejection(self) -> None:
        nested_brief = """
<original_symptom>
Crash during boot
<repro_command>pytest tests/test_boot.py</repro_command>
</original_symptom>
<instructions>
Investigate
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx:
            validate_diagnostic_three_tag_brief(nested_brief)
        self.assertIn("cannot contain nested tag <repro_command>", str(ctx.exception))

    def test_err_swarm_02_nodejs_v8_stack_trace_rejection(self) -> None:
        node_stack_brief = """
<original_symptom>
Error: Connection refused
    at TCPConnectWrap.afterConnect [as oncomplete] (net.js:1146:16)
    at Protocol._enqueue (/app/node_modules/mysql/lib/protocol/Protocol.js:144:48)
</original_symptom>
<repro_command>
./scripts/test-db.sh
</repro_command>
<instructions>
Analyze root cause
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx:
            validate_diagnostic_three_tag_brief(node_stack_brief)
        self.assertIn("prohibited raw terminal traces", str(ctx.exception))

    def test_err_swarm_02_pytest_raw_failures_block_rejection(self) -> None:
        pytest_block_brief = """
<original_symptom>
Test run failed with unexpected assertion:
=== FAILURES ===
________________ test_token_auth ________________
assert 401 == 200
</original_symptom>
<repro_command>
pytest tests/test_auth.py
</repro_command>
<instructions>
Investigate authentication seam
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx:
            validate_diagnostic_three_tag_brief(pytest_block_brief)
        self.assertIn("prohibited raw terminal traces", str(ctx.exception))

    def test_err_swarm_02_go_and_rust_panic_trace_rejection(self) -> None:
        go_panic_brief = """
<original_symptom>
panic: runtime error: invalid memory address or nil pointer dereference
[signal SIGSEGV: segmentation violation code=0x1]
</original_symptom>
<repro_command>
go test ./pkg/runner
</repro_command>
<instructions>
Investigate nil pointer dereference
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx_go:
            validate_diagnostic_three_tag_brief(go_panic_brief)
        self.assertIn("prohibited raw terminal traces", str(ctx_go.exception))

        rust_panic_brief = """
<original_symptom>
thread 'tokio-runtime-worker' panicked at 'called `Option::unwrap()` on a `None` value', src/lib.rs:88:9
</original_symptom>
<repro_command>
cargo test --test runner
</repro_command>
<instructions>
Investigate unwrap panic
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx_rust:
            validate_diagnostic_three_tag_brief(rust_panic_brief)
        self.assertIn("prohibited raw terminal traces", str(ctx_rust.exception))

    def test_err_swarm_02_repro_command_raw_terminal_dump_rejection(self) -> None:
        multiline_dump_brief = """
<original_symptom>
Job runner deadlocks under load
</original_symptom>
<repro_command>
$ cargo test --test deadlock
running 1 test
test test_deadlock ...
$ ps aux | grep cargo
$ kill -9 12345
Process killed by signal 9
</repro_command>
<instructions>
Investigate concurrency leak
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx:
            validate_diagnostic_three_tag_brief(multiline_dump_brief)
        self.assertIn("raw terminal session logs", str(ctx.exception))

    def test_err_swarm_03_prohibition_of_cross_stage_conversation_reuse(self) -> None:
        content = self.content

        self.assertIn("[ERR-SWARM-03]", content)
        self.assertIn("[EPHM-02]", content)
        self.assertRegex(content, r"(?i)strictly\s+barred\s+from\s+sending\s+instructions\s+via\s+send_message|prohibit(ed)?.*?cross-stage")

        self.assertTrue(validate_ephemeral_subagent_dispatch(2, ["stage1-subagent-abc"], "stage2-subagent-xyz"))
        with self.assertRaises(EphemeralConversationReuseError) as ctx:
            validate_ephemeral_subagent_dispatch(2, ["stage1-subagent-abc"], "stage1-subagent-abc")
        self.assertIn("[EPHM-02]", str(ctx.exception))

        with self.assertRaises(EphemeralConversationReuseError) as ctx_ws:
            validate_ephemeral_subagent_dispatch(2, [" stage1-subagent-abc "], "stage1-subagent-abc")
        self.assertIn("[EPHM-02]", str(ctx_ws.exception))

        with self.assertRaises(ValueError) as ctx_blank:
            validate_ephemeral_subagent_dispatch(2, ["stage1-subagent-abc"], "   ")
        self.assertIn("cannot be empty or whitespace", str(ctx_blank.exception))

        with self.assertRaises(ValueError) as ctx_stage:
            validate_ephemeral_subagent_dispatch(0, ["stage1-subagent-abc"], "stage2-subagent-xyz")
        self.assertIn("Diagnostic stage must be an integer >= 1", str(ctx_stage.exception))

    def test_err_swarm_02_short_repro_command_with_shell_prompt_rejection(self) -> None:
        short_prompt_brief = """
<original_symptom>
Deadlock in worker queue
</original_symptom>
<repro_command>
$ pytest tests/test_queue.py
</repro_command>
<instructions>
Investigate deadlock
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx:
            validate_diagnostic_three_tag_brief(short_prompt_brief)
        self.assertIn("raw terminal session logs", str(ctx.exception))

    def test_err_swarm_02_repro_command_exceeds_five_lines_rejection(self) -> None:
        long_repro_brief = """
<original_symptom>
Database connection pool exhausted
</original_symptom>
<repro_command>
pytest tests/test_pool.py -k step1
pytest tests/test_pool.py -k step2
pytest tests/test_pool.py -k step3
pytest tests/test_pool.py -k step4
pytest tests/test_pool.py -k step5
pytest tests/test_pool.py -k step6
</repro_command>
<instructions>
Investigate connection pool leak
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx:
            validate_diagnostic_three_tag_brief(long_repro_brief)
        self.assertIn("exceeds 5 lines", str(ctx.exception))

    def test_err_swarm_02_ansi_escape_trace_rejection(self) -> None:
        ansi_brief = """
<original_symptom>
\x1b[31mError: Connection timeout\x1b[0m
</original_symptom>
<repro_command>
pytest tests/test_net.py
</repro_command>
<instructions>
Investigate timeout
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx:
            validate_diagnostic_three_tag_brief(ansi_brief)
        self.assertIn("prohibited raw terminal traces", str(ctx.exception))

    def test_err_swarm_02_unittest_error_and_pytest_summary_trace_rejection(self) -> None:
        unittest_error_brief = """
<original_symptom>
ERROR: test_crash (tests.test_app.AppTest)
</original_symptom>
<repro_command>
pytest tests/test_app.py
</repro_command>
<instructions>
Investigate
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx_err:
            validate_diagnostic_three_tag_brief(unittest_error_brief)
        self.assertIn("prohibited raw terminal traces", str(ctx_err.exception))

        pytest_summary_brief = """
<original_symptom>
=== short test summary info ===
</original_symptom>
<repro_command>
pytest tests/test_app.py
</repro_command>
<instructions>
Investigate
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx_sum:
            validate_diagnostic_three_tag_brief(pytest_summary_brief)
        self.assertIn("prohibited raw terminal traces", str(ctx_sum.exception))

    def test_err_swarm_02_nested_tag_with_attribute_or_space_rejection(self) -> None:
        stray_close_brief = """
<original_symptom>
Crash in worker </instructions >
</original_symptom>
<repro_command>
pytest tests/test_worker.py
</repro_command>
<instructions>
Investigate
</instructions>
"""
        with self.assertRaises(DiagnosticHandoffValidationError) as ctx:
            validate_diagnostic_three_tag_brief(stray_close_brief)
        self.assertIn("cannot contain nested tag <instructions>", str(ctx.exception))

    def test_err_swarm_03_case_insensitive_conversation_reuse_rejection(self) -> None:
        with self.assertRaises(EphemeralConversationReuseError) as ctx:
            validate_ephemeral_subagent_dispatch(
                2,
                ["STAGE1-SUBAGENT-ABC"],
                "stage1-subagent-abc",
            )
        self.assertIn("[EPHM-02]", str(ctx.exception))

    def test_err_swarm_03_target_subagent_id_validation(self) -> None:
        with self.assertRaises(ValueError) as ctx_none:
            validate_ephemeral_subagent_dispatch(2, ["stage1-abc"], None)  # type: ignore[arg-type]
        self.assertIn("must be a non-empty string", str(ctx_none.exception))

        with self.assertRaises(ValueError) as ctx_type:
            validate_ephemeral_subagent_dispatch(2, ["stage1-abc"], 12345)  # type: ignore[arg-type]
        self.assertIn("must be a non-empty string", str(ctx_type.exception))

        with self.assertRaises(ValueError) as ctx_priors:
            validate_ephemeral_subagent_dispatch(2, "not-a-list", "stage2-xyz")  # type: ignore[arg-type]
        self.assertIn("must be a list, tuple, or set", str(ctx_priors.exception))


if __name__ == "__main__":
    unittest.main()
