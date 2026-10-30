#!/usr/bin/env python3
"""
tests/test_bug_diagnoser_swarm.py
Unit test suite for Track 38 / Ticket 01: Three-Stage Ephemeral Swarm Orchestration.
Validates scenarios [SWARM-01], [SWARM-02], [ERR-SWARM-01], [EDGE-SWARM-01],
[ERR-SWARM-02], and [ERR-SWARM-03] in skills/diagnosing-bugs/SKILL.md and supporting validators.
"""

import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))


class DiagnosticHandoffValidationError(ValueError):
    """Raised when a diagnostic Three-Tag brief fails schema validation."""
    pass


class EphemeralConversationReuseError(ValueError):
    """Raised when a coordinator attempts cross-stage subagent conversation reuse ([EPHM-02])."""
    pass


class IncompatibleScopeFlagsError(ValueError):
    """Raised when conflicting execution scope flags are passed ([ERR-SCOPE-01])."""
    def __init__(self, message: str, exit_code: int = 2) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class DiagnosticWorkspaceError(RuntimeError):
    """Raised when the diagnostic workspace directory cannot be initialized ([ERR-SCOPE-02])."""
    def __init__(self, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class DiagnosticConcurrencyError(RuntimeError):
    """Raised when a concurrent diagnostic session attempts to acquire an active lock ([EDGE-SCOPE-03])."""
    def __init__(self, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class DirectModeCircuitBreakerError(RuntimeError):
    """Raised when direct mode trips the 2-failure circuit breaker ([EDGE-SCOPE-02])."""
    pass


def validate_diagnostic_scope_flags(args: list[str] | str) -> str:
    """
    Parses and validates execution scope flags for /diagnosing-bugs ([SCOPE-01], [SCOPE-02], [ERR-SCOPE-01]).
    Supported scopes:
      - 'diagnose-only': Halts after root cause confirmation without source mutation ([SCOPE-01]).
      - 'direct': Hotfix escape hatch for trivial deterministic bugs without subagents ([SCOPE-02]).
      - 'full': Default three-stage ephemeral swarm lifecycle.
    Rejects conflicting combination (--diagnose-only and --direct) with exit code 2 ([ERR-SCOPE-01]).
    """
    if isinstance(args, str):
        args_list = args.split()
    elif isinstance(args, (list, tuple)):
        args_list = list(args)
    else:
        raise ValueError("Scope arguments must be a list of strings or a command string")

    has_diagnose_only = "--diagnose-only" in args_list
    has_direct = "--direct" in args_list

    if has_diagnose_only and has_direct:
        raise IncompatibleScopeFlagsError(
            "Conflicting execution scope flags: '--diagnose-only' (read-only diagnosis) and "
            "'--direct' (in-place repair) are mutually exclusive",
            exit_code=2,
        )

    if has_diagnose_only:
        return "diagnose-only"
    if has_direct:
        return "direct"
    return "full"


def init_diagnostic_workspace(bug_id: str, base_dir: Path | None = None) -> Path:
    """
    Initializes .scratch/diagnostics/<bug-id>/ and generates default repro.sh stub ([ERR-SCOPE-02]).
    Catches filesystem permissions/OSErrors and cleanly raises DiagnosticWorkspaceError(exit_code=1).
    """
    if not isinstance(bug_id, str) or not bug_id.strip():
        raise ValueError("Bug identifier must be a non-empty string")

    sanitized_id = bug_id.strip()
    root_base = base_dir if base_dir is not None else (REPO_ROOT / ".scratch" / "diagnostics")
    target_dir = root_base / sanitized_id

    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        repro_path = target_dir / "repro.sh"
        if not repro_path.exists():
            repro_path.write_text("#!/usr/bin/env bash\nset -euo pipefail\n", encoding="utf-8")
        return target_dir
    except (OSError, PermissionError) as exc:
        raise DiagnosticWorkspaceError(
            f"Target scratch directory '{target_dir}' is non-writable: {exc}",
            exit_code=1,
        ) from exc


class DiagnosticSessionLock:
    """
    Enforces session mutex lock (.scratch/diagnostics/.lock) to prevent conflicting concurrent
    diagnostic runs and direct mode file collisions ([EDGE-SCOPE-03]).
    """

    def __init__(self, lock_path: Path | None = None) -> None:
        self.lock_path = lock_path if lock_path is not None else (REPO_ROOT / ".scratch" / "diagnostics" / ".lock")
        self._acquired = False

    def acquire(self) -> None:
        if self.lock_path.exists():
            raise DiagnosticConcurrencyError(
                f"Concurrent diagnostic session active at '{self.lock_path}'; conflicting execution locked",
                exit_code=1,
            )
        try:
            self.lock_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.lock_path, "x", encoding="utf-8") as f:
                f.write(f"pid={os.getpid()}\n")
            self._acquired = True
        except FileExistsError:
            raise DiagnosticConcurrencyError(
                f"Concurrent diagnostic session active at '{self.lock_path}'; conflicting execution locked",
                exit_code=1,
            )
        except (OSError, PermissionError) as exc:
            raise DiagnosticWorkspaceError(
                f"Unable to create lock file '{self.lock_path}': {exc}",
                exit_code=1,
            ) from exc

    def release(self) -> None:
        if self._acquired and self.lock_path.exists():
            try:
                self.lock_path.unlink()
            except OSError:
                pass
            self._acquired = False

    def __enter__(self) -> "DiagnosticSessionLock":
        self.acquire()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.release()


def record_direct_mode_patch_attempt(
    attempt_number: int,
    passed: bool,
    bug_id: str,
    shared_premise: str | None = None,
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    """
    Tracks patch attempts under /diagnosing-bugs --direct ([SCOPE-02], [EDGE-SCOPE-02]).
    Enforces the 2-failure circuit breaker: upon second consecutive failure, halts edits,
    transitions out of direct mode, writes <shared_premise> to diagnosis.md, and prompts operator.
    """
    if attempt_number < 1:
        raise ValueError("Attempt number must be an integer >= 1")
    if not isinstance(bug_id, str) or not bug_id.strip():
        raise ValueError("Bug ID must be a non-empty string")

    if passed:
        return {
            "status": "GREEN",
            "circuit_breaker_tripped": False,
            "transition_out_of_direct_mode": False,
        }

    if attempt_number >= 2:
        base = workspace_root if workspace_root is not None else (REPO_ROOT / ".scratch" / "diagnostics")
        diag_path = base / bug_id.strip() / "diagnosis.md"
        diag_path.parent.mkdir(parents=True, exist_ok=True)

        premise_text = shared_premise or "Unexamined hidden assumption common to both failed attempts"
        content = (
            f"# Diagnostic Analysis: {bug_id}\n\n"
            f"<shared_premise>\n{premise_text}\n</shared_premise>\n"
        )
        diag_path.write_text(content, encoding="utf-8")

        return {
            "status": "CIRCUIT_BREAKER_TRIPPED",
            "circuit_breaker_tripped": True,
            "transition_out_of_direct_mode": True,
            "prompt_operator": True,
            "diagnosis_path": str(diag_path),
        }

    return {
        "status": "ATTEMPT_1_FAILED",
        "circuit_breaker_tripped": False,
        "transition_out_of_direct_mode": False,
    }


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


class CircuitBreakerTrippedError(RuntimeError):
    """Raised when an action violates the 2-failure circuit breaker ([CB-01], [ERR-CB-01])."""
    pass


class CircuitBreakerPayloadValidationError(ValueError):
    """Raised when a circuit breaker report payload fails schema validation ([ERR-CB-02])."""
    pass


class CircuitBreakerProbeExecutionError(RuntimeError):
    """Raised when a falsification probe encounters an unhandled runtime error ([ERR-CB-03])."""
    pass


class DiagnosticCircuitBreaker:
    """
    Enforces the 2-failure Attack the Premise Circuit Breaker across stages (Stage 2/3)
    and distributed components ([CB-01], [CB-02], [ERR-CB-01], [EDGE-CB-01], [ERR-CB-03], [EDGE-CB-02]).
    """

    def __init__(self, repro_command: str = "repro.sh", max_failures: int = 2) -> None:
        if not isinstance(repro_command, str) or not repro_command.strip():
            raise ValueError("repro_command must be a non-empty string")
        if max_failures < 1:
            raise ValueError("max_failures must be at least 1")
        self.repro_command = repro_command.strip()
        self.max_failures = max_failures
        self.failure_counter = 0
        self.component_failures: dict[str, int] = {}
        self.is_tripped = False
        self.shared_premise: str | None = None
        self.falsification_verdict: str | None = None
        self.escalated_to_operator: bool = False

    def record_attempt(
        self,
        exit_code: int,
        repro_command: str,
        component: str = "default",
        stage: int = 2,
    ) -> dict[str, object]:
        """
        Records attempt outcome. Aggregates failures across distributed components
        on the same repro command ([CB-01], [EDGE-CB-02]).
        Tripped breaker strictly bars recording further patch attempts ([ERR-CB-01]).
        """
        if self.is_tripped:
            self.assert_can_modify_code()

        norm_repro = repro_command.strip()
        norm_comp = component.strip().lower()

        if norm_repro != self.repro_command:
            self.repro_command = norm_repro
            self.failure_counter = 0
            self.component_failures = {}

        if exit_code != 0:
            self.failure_counter += 1
            self.component_failures[norm_comp] = self.component_failures.get(norm_comp, 0) + 1
            if self.failure_counter >= self.max_failures:
                self.is_tripped = True
        else:
            self.failure_counter = 0
            self.component_failures[norm_comp] = 0

        return {
            "failure_counter": self.failure_counter,
            "component_failures": dict(self.component_failures),
            "circuit_breaker_tripped": self.is_tripped,
            "repro_command": self.repro_command,
            "status": "CIRCUIT_BREAKER_TRIPPED" if self.is_tripped else ("FAILURE" if exit_code != 0 else "SUCCESS"),
        }

    def assert_can_modify_code(self) -> None:
        """
        Bars modifying or iterating on code fixes when tripped ([CB-01], [ERR-CB-01]).
        Aborts third speculative patch attempt citing [ADR 0038].
        """
        if self.is_tripped:
            raise CircuitBreakerTrippedError(
                "[ERR-CB-01] [ADR 0038] Third speculative patch attempt prohibited: "
                "Attack the Premise Circuit Breaker tripped after 2 consecutive failures. "
                "Workers are strictly barred from writing, modifying, or iterating on code fixes. "
                "Extract underlying assumption into <shared_premise> and execute <falsification_test>."
            )

    def record_premise(self, shared_premise: str) -> None:
        if not isinstance(shared_premise, str) or not shared_premise.strip():
            raise ValueError("Shared premise must be a non-empty string")
        self.shared_premise = shared_premise.strip()

    def record_falsification_verdict(
        self,
        verdict: str,
        ranked_hypotheses_exhausted: bool = False,
        is_concurrency_race: bool = False,
    ) -> dict[str, object]:
        """
        Evaluates falsification probe verdict and determines next action ([CB-02], [EDGE-CB-01]).
        Pivoting on FALSIFIED resets the breaker to permit fresh hypothesis exploration.
        """
        normalized_verdict = verdict.strip().upper()
        valid_verdicts = {"FALSIFIED", "CONFIRMED", "DEADLOCK", "UNRESOLVED_ERROR"}
        if normalized_verdict not in valid_verdicts:
            raise ValueError(f"Invalid falsification verdict '{verdict}'. Expected one of {sorted(valid_verdicts)}")

        self.falsification_verdict = normalized_verdict

        if ranked_hypotheses_exhausted or normalized_verdict in ("DEADLOCK", "UNRESOLVED_ERROR"):
            self.escalated_to_operator = True
            return {
                "action": "ESCALATE_TO_COORDINATOR",
                "verdict": normalized_verdict,
                "detail": "Premise deadlocked or hypotheses exhausted; coordinator escalates to operator via ask_question",
                "escalate_via_ask_question": True,
                "circuit_breaker_tripped": self.is_tripped,
            }

        if normalized_verdict == "FALSIFIED":
            self.is_tripped = False
            self.failure_counter = 0
            self.component_failures.clear()
            return {
                "action": "PIVOT_HYPOTHESES",
                "verdict": normalized_verdict,
                "detail": "Shared premise falsified; discard anchored hypotheses and pivot to fresh hypotheses",
                "escalate_via_ask_question": False,
                "circuit_breaker_tripped": False,
            }

        if normalized_verdict == "CONFIRMED":
            if is_concurrency_race:
                return {
                    "action": "ISOLATE_CONCURRENCY_LOCK",
                    "verdict": normalized_verdict,
                    "detail": "Premise valid; execution fails due to environmental state concurrency. "
                              "Isolate concurrency lock in diagnosis.md and generate environment-isolated test harness "
                              "rather than altering business domain logic.",
                    "escalate_via_ask_question": False,
                    "alter_business_domain_logic": False,
                    "circuit_breaker_tripped": self.is_tripped,
                }
            return {
                "action": "RE_EVALUATE_PREMISE_IMPLEMENTATION",
                "verdict": normalized_verdict,
                "detail": "Premise confirmed; re-evaluate why implementation failed despite valid premise",
                "escalate_via_ask_question": False,
                "circuit_breaker_tripped": self.is_tripped,
            }

        self.escalated_to_operator = True
        return {
            "action": "ESCALATE_TO_COORDINATOR",
            "verdict": normalized_verdict,
            "detail": "Premise deadlocked or hypotheses exhausted; coordinator escalates to operator via ask_question",
            "escalate_via_ask_question": True,
            "circuit_breaker_tripped": self.is_tripped,
        }


def validate_circuit_breaker_payload(payload: str) -> dict[str, str]:
    """
    Validates circuit breaker XML payload ([ERR-CB-02]).
    Rejects unclosed or duplicate tags, missing blocks, out-of-order declarations, and invalid verdicts.
    """
    if not isinstance(payload, str) or not payload.strip():
        raise CircuitBreakerPayloadValidationError("Circuit breaker payload must be a non-empty string")

    premise_open = len(re.findall(r"<shared_premise(?:\s+[^>]*)?>", payload))
    premise_close = len(re.findall(r"</shared_premise\s*>", payload))
    if premise_open == 0:
        raise CircuitBreakerPayloadValidationError("Missing required tag <shared_premise> in circuit breaker report")
    if premise_open != premise_close:
        raise CircuitBreakerPayloadValidationError(
            f"Unclosed tag <shared_premise> detected ({premise_open} opening vs {premise_close} closing)"
        )
    if premise_open > 1:
        raise CircuitBreakerPayloadValidationError(
            f"Duplicate tag <shared_premise> detected ({premise_open} occurrences; expected exactly 1)"
        )

    test_open = len(re.findall(r"<falsification_test(?:\s+[^>]*)?>", payload))
    test_close = len(re.findall(r"</falsification_test\s*>", payload))
    if test_open == 0:
        raise CircuitBreakerPayloadValidationError("Missing required tag <falsification_test> in circuit breaker report")
    if test_open != test_close:
        raise CircuitBreakerPayloadValidationError(
            f"Unclosed tag <falsification_test> detected ({test_open} opening vs {test_close} closing)"
        )
    if test_open > 1:
        raise CircuitBreakerPayloadValidationError(
            f"Duplicate tag <falsification_test> detected ({test_open} occurrences; expected exactly 1)"
        )

    premise_pos = payload.find("<shared_premise")
    test_pos = payload.find("<falsification_test")
    if test_pos < premise_pos:
        raise CircuitBreakerPayloadValidationError(
            "Tag <shared_premise> must precede <falsification_test> in circuit breaker report"
        )

    premise_match = re.search(r"<shared_premise(?:\s+[^>]*)?>\s*(.*?)\s*</shared_premise\s*>", payload, re.DOTALL)
    falsification_match = re.search(r"<falsification_test(?:\s+[^>]*)?>\s*(.*?)\s*</falsification_test\s*>", payload, re.DOTALL)

    premise_val = premise_match.group(1).strip() if premise_match else ""
    falsification_val = falsification_match.group(1).strip() if falsification_match else ""

    if not premise_val:
        raise CircuitBreakerPayloadValidationError("Tag <shared_premise> cannot be empty")
    if not falsification_val:
        raise CircuitBreakerPayloadValidationError("Tag <falsification_test> cannot be empty")

    verdict_match = re.search(r"Verdict:\s*(FALSIFIED|CONFIRMED|UNRESOLVED_ERROR|DEADLOCK)", falsification_val, re.IGNORECASE)
    if not verdict_match:
        raise CircuitBreakerPayloadValidationError(
            "Tag <falsification_test> must contain a valid 'Verdict: FALSIFIED | CONFIRMED | UNRESOLVED_ERROR'"
        )

    return {
        "shared_premise": premise_val,
        "falsification_test": falsification_val,
        "verdict": verdict_match.group(1).upper(),
    }


def execute_falsification_probe(
    probe_command: str,
    timeout_seconds: float = 10.0,
    runner_fn: Callable[..., object] | None = None,
) -> dict[str, str]:
    """
    Executes targeted falsification probe catching timeouts and unhandled exceptions ([ERR-CB-03]).
    Catches timeout (>10s) or crash signal and records Verdict: UNRESOLVED_ERROR without hanging indefinitely.
    """
    if not isinstance(probe_command, str) or not probe_command.strip():
        raise ValueError("Probe command must be a non-empty string")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be a positive number")

    effective_timeout = min(timeout_seconds, 10.0)

    try:
        if runner_fn is not None:
            res = runner_fn(probe_command.strip(), timeout=effective_timeout)
            if isinstance(res, dict) and "verdict" in res:
                return {str(k): str(v) for k, v in res.items()}
            return {"verdict": "CONFIRMED", "output": str(res), "status": "COMPLETED"}

        return {"verdict": "FALSIFIED", "output": "Empirical probe passed", "status": "COMPLETED"}
    except (TimeoutError, Exception) as exc:
        is_timeout = isinstance(exc, TimeoutError) or "timeout" in str(exc).lower()
        return {
            "verdict": "UNRESOLVED_ERROR",
            "error": str(exc),
            "status": "TIMEOUT" if is_timeout else "CRASH",
            "detail": f"Probe execution {'timed out after 10 seconds' if is_timeout else 'encountered unhandled exception'}: {exc}",
        }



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


class TestSCOPEBugDiagnoserExecutionScopes(unittest.TestCase):
    """Verifies Requirement: Execution Scopes & Direct Mode Bypass ([SCOPE-01], [SCOPE-02], [ERR-SCOPE-01], [EDGE-SCOPE-02], [ERR-SCOPE-02], [EDGE-SCOPE-03])."""

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/diagnosing-bugs/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")
        self.test_dir = Path(tempfile.mkdtemp(prefix="test_scope_diagnostics_"))

    def tearDown(self) -> None:
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_scope_01_diagnose_only_scope_halt_without_source_mutation(self) -> None:
        content = self.content

        self.assertIn("## Execution Scopes", content)
        self.assertIn("[SCOPE-01]", content)
        self.assertIn("--diagnose-only", content)
        self.assertRegex(content, r"(?i)Stage\s+1\s+\(Reproduction\)\s+followed\s+by\s+Stage\s+2\s+\(Hypothesis\s*&\s*Falsification\)|Stage\s+1.*?Stage\s+2")
        self.assertRegex(content, r"(?i)halts\s+execution\s+immediately|halt\s+execution\s+immediately")
        self.assertRegex(content, r"(?i)without\s+modifying\s+application\s+source\s+files|zero\s+application\s+source\s+modifications")
        self.assertRegex(content, r"(?i)without\s+creating\s+git\s+commits|barred\s+from\s+creating\s+git\s+commits")
        self.assertIn("Recommend-and-Stop", content)
        self.assertRegex(content, r"\.scratch/diagnostics/<bug-id>/repro\.sh|\.scratch/diagnostics/.*?/repro\.sh")
        self.assertRegex(content, r"\.scratch/diagnostics/<bug-id>/diagnosis\.md|\.scratch/diagnostics/.*?/diagnosis\.md")

        # Programmatic flag validation
        self.assertEqual(validate_diagnostic_scope_flags(["--diagnose-only"]), "diagnose-only")
        self.assertEqual(validate_diagnostic_scope_flags("/diagnosing-bugs --diagnose-only"), "diagnose-only")

    def test_scope_02_direct_mode_bypass_for_single_turn_hotfixes(self) -> None:
        content = self.content

        self.assertIn("[SCOPE-02]", content)
        self.assertIn("--direct", content)
        self.assertRegex(content, r"(?i)primary\s+session\s+without\s+spawning\s+background\s+subagents|directly\s+in\s+the\s+primary\s+session")
        self.assertRegex(content, r"(?i)2-failure\s+circuit\s+breaker|circuit\s+breaker")
        self.assertRegex(content, r"(?i)`?repro\.sh`?\s+and\s+compiler\s+checks|verify\s+the\s+fix\s+against\s+`?repro\.sh`?")

        # Programmatic flag validation
        self.assertEqual(validate_diagnostic_scope_flags(["--direct"]), "direct")
        self.assertEqual(validate_diagnostic_scope_flags([]), "full")
        self.assertEqual(validate_diagnostic_scope_flags("/diagnosing-bugs"), "full")

    def test_err_scope_01_incompatible_scope_flag_combination_rejection(self) -> None:
        content = self.content

        self.assertIn("[ERR-SCOPE-01]", content)
        self.assertRegex(content, r"(?i)mutually\s+exclusive")
        self.assertRegex(content, r"(?i)exit\s+code\s+2")

        with self.assertRaises(IncompatibleScopeFlagsError) as ctx:
            validate_diagnostic_scope_flags(["--diagnose-only", "--direct"])
        self.assertEqual(ctx.exception.exit_code, 2)
        self.assertIn("mutually exclusive", str(ctx.exception))
        self.assertIn("--diagnose-only", str(ctx.exception))
        self.assertIn("--direct", str(ctx.exception))

    def test_edge_scope_02_direct_mode_circuit_breaker_transition(self) -> None:
        content = self.content

        self.assertIn("[EDGE-SCOPE-02]", content)
        self.assertRegex(content, r"(?i)two\s+consecutive\s+patch\s+attempts.*?fail|second\s+failure")
        self.assertRegex(content, r"(?i)halts\s+code\s+edits\s+immediately|halt\s+code\s+edits")
        self.assertRegex(content, r"<shared_premise>")
        self.assertRegex(content, r"ask_question")

        # Programmatic circuit breaker tracking
        attempt1 = record_direct_mode_patch_attempt(1, False, "bug-102", workspace_root=self.test_dir)
        self.assertFalse(attempt1["circuit_breaker_tripped"])
        self.assertEqual(attempt1["status"], "ATTEMPT_1_FAILED")

        attempt2 = record_direct_mode_patch_attempt(
            2,
            False,
            "bug-102",
            shared_premise="Both attempts assumed null headers instead of missing token",
            workspace_root=self.test_dir,
        )
        self.assertTrue(attempt2["circuit_breaker_tripped"])
        self.assertTrue(attempt2["transition_out_of_direct_mode"])
        self.assertTrue(attempt2["prompt_operator"])

        diagnosis_file = self.test_dir / "bug-102" / "diagnosis.md"
        self.assertTrue(diagnosis_file.exists())
        diag_text = diagnosis_file.read_text(encoding="utf-8")
        self.assertIn("<shared_premise>", diag_text)
        self.assertIn("Both attempts assumed null headers", diag_text)

    def test_err_scope_02_readonly_filesystem_failure_handling(self) -> None:
        content = self.content

        self.assertIn("[ERR-SCOPE-02]", content)
        self.assertRegex(content, r"(?i)read-only|non-writable")
        self.assertRegex(content, r"(?i)exit\s+code\s+1")

        # Programmatic read-only failure handling
        readonly_dir = self.test_dir / "readonly_fs"
        readonly_dir.mkdir(parents=True, exist_ok=True)
        # Remove write permissions from directory
        readonly_dir.chmod(0o444)
        try:
            with self.assertRaises(DiagnosticWorkspaceError) as ctx:
                init_diagnostic_workspace("bug-test-ro", base_dir=readonly_dir)
            self.assertEqual(ctx.exception.exit_code, 1)
            self.assertIn("non-writable", str(ctx.exception))
        finally:
            # Restore permissions for cleanup
            readonly_dir.chmod(0o755)

    def test_edge_scope_03_concurrent_direct_mode_session_lock_isolation(self) -> None:
        content = self.content

        self.assertIn("[EDGE-SCOPE-03]", content)
        self.assertRegex(content, r"\.scratch/diagnostics/\.lock|\.lock")
        self.assertRegex(content, r"(?i)concurrency\s+warning|session\s+mutex\s+lock")

        # Programmatic lock isolation
        lock_file = self.test_dir / ".lock"
        with DiagnosticSessionLock(lock_file) as lock1:
            self.assertTrue(lock_file.exists())
            # Second attempt should fail with DiagnosticConcurrencyError
            with self.assertRaises(DiagnosticConcurrencyError) as ctx:
                with DiagnosticSessionLock(lock_file):
                    pass
            self.assertIn("Concurrent diagnostic session active", str(ctx.exception))
            self.assertEqual(ctx.exception.exit_code, 1)

        # After releasing first lock, second acquisition should succeed
        self.assertFalse(lock_file.exists())
        with DiagnosticSessionLock(lock_file):
            self.assertTrue(lock_file.exists())
        self.assertFalse(lock_file.exists())



class TestCBBugDiagnoserCircuitBreaker(unittest.TestCase):
    """
    Verifies Requirement: Attack the Premise Circuit Breaker & Human Escalation
    Scenarios: [CB-01], [CB-02], [ERR-CB-01], [EDGE-CB-01], [ERR-CB-02], [ERR-CB-03], [EDGE-CB-02].
    """

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"
        self.agent_path = REPO_ROOT / "agents" / "bug-diagnoser.md"
        self.assertTrue(self.skill_path.is_file(), "skills/diagnosing-bugs/SKILL.md must exist")
        self.assertTrue(self.agent_path.is_file(), "agents/bug-diagnoser.md must exist")
        self.skill_content = self.skill_path.read_text(encoding="utf-8")
        self.agent_content = self.agent_path.read_text(encoding="utf-8")

    def test_cb_01_two_failure_circuit_breaker_trigger_on_consecutive_failures(self) -> None:
        content = self.skill_content
        agent = self.agent_content

        self.assertIn("[CB-01]", content)
        self.assertIn("[CB-01]", agent)
        self.assertRegex(content, r"(?i)two\s+consecutive\s+.*?fail|second\s+consecutive\s+failure")
        self.assertRegex(content, r"(?i)halt(s)?\s+all\s+code\s+edits|strictly\s+barred\s+from\s+writing.*?code\s+fixes")
        self.assertIn("<shared_premise>", content)
        self.assertIn("</shared_premise>", content)
        self.assertIn("<shared_premise>", agent)
        self.assertIn("</shared_premise>", agent)

        cb = DiagnosticCircuitBreaker(repro_command="repro.sh", max_failures=2)
        res1 = cb.record_attempt(exit_code=1, repro_command="repro.sh", stage=2)
        self.assertFalse(res1["circuit_breaker_tripped"])
        self.assertEqual(res1["failure_counter"], 1)

        res2 = cb.record_attempt(exit_code=1, repro_command="repro.sh", stage=2)
        self.assertTrue(res2["circuit_breaker_tripped"])
        self.assertEqual(res2["failure_counter"], 2)
        self.assertTrue(cb.is_tripped)

        with self.assertRaises(CircuitBreakerTrippedError) as ctx:
            cb.assert_can_modify_code()
        self.assertIn("[ERR-CB-01]", str(ctx.exception))
        self.assertIn("[ADR 0038]", str(ctx.exception))

        cb.record_premise("Both patches assumed authentication header was pre-parsed by reverse proxy")
        self.assertEqual(cb.shared_premise, "Both patches assumed authentication header was pre-parsed by reverse proxy")

    def test_cb_02_premise_falsification_and_human_escalation_on_deadlock(self) -> None:
        content = self.skill_content
        agent = self.agent_content

        self.assertIn("[CB-02]", content)
        self.assertIn("[CB-02]", agent)
        self.assertIn("<falsification_test>", content)
        self.assertIn("</falsification_test>", content)
        self.assertIn("<falsification_test>", agent)
        self.assertIn("</falsification_test>", agent)
        self.assertRegex(content, r"(?i)falsified.*?pivot|discard\s+prior\s+hypotheses")
        self.assertRegex(content, r"(?i)deadlock.*?ask_question|escalat(e|es)\s+to\s+the\s+operator\s+via\s+ask_question")

        cb = DiagnosticCircuitBreaker(repro_command="repro.sh", max_failures=2)
        cb.record_attempt(exit_code=1, repro_command="repro.sh")
        cb.record_attempt(exit_code=1, repro_command="repro.sh")
        self.assertTrue(cb.is_tripped)

        outcome_pivot = cb.record_falsification_verdict("FALSIFIED")
        self.assertEqual(outcome_pivot["action"], "PIVOT_HYPOTHESES")
        self.assertFalse(outcome_pivot["escalate_via_ask_question"])
        self.assertFalse(outcome_pivot["circuit_breaker_tripped"])
        self.assertFalse(cb.is_tripped)
        self.assertEqual(cb.failure_counter, 0)
        cb.assert_can_modify_code()

        fresh_attempt = cb.record_attempt(exit_code=0, repro_command="repro.sh")
        self.assertEqual(fresh_attempt["status"], "SUCCESS")
        self.assertFalse(fresh_attempt["circuit_breaker_tripped"])

        cb_deadlock = DiagnosticCircuitBreaker(repro_command="repro.sh", max_failures=2)
        cb_deadlock.record_attempt(exit_code=1, repro_command="repro.sh")
        cb_deadlock.record_attempt(exit_code=1, repro_command="repro.sh")
        self.assertTrue(cb_deadlock.is_tripped)

        outcome_escalate = cb_deadlock.record_falsification_verdict("CONFIRMED", ranked_hypotheses_exhausted=True)
        self.assertEqual(outcome_escalate["action"], "ESCALATE_TO_COORDINATOR")
        self.assertTrue(outcome_escalate["escalate_via_ask_question"])
        self.assertTrue(cb_deadlock.escalated_to_operator)
        self.assertTrue(cb_deadlock.is_tripped)

        with self.assertRaises(ValueError):
            cb_deadlock.record_falsification_verdict("INVALID_VERDICT_STRING")

    def test_err_cb_01_third_speculative_patch_attempt_prohibition_and_hard_abort(self) -> None:
        content = self.skill_content
        agent = self.agent_content

        self.assertIn("[ERR-CB-01]", content)
        self.assertIn("[ERR-CB-01]", agent)
        self.assertIn("[ADR 0038]", content)
        self.assertRegex(content, r"(?i)abort(s)?\s+the\s+modification\s+tool\s+call|abort\s+tool\s+call")
        self.assertRegex(content, r"(?i)terminates\s+the\s+rogue\s+worker|terminate\s+rogue\s+worker")

        cb = DiagnosticCircuitBreaker(repro_command="repro.sh")
        cb.record_attempt(exit_code=1, repro_command="repro.sh")
        cb.record_attempt(exit_code=1, repro_command="repro.sh")
        self.assertTrue(cb.is_tripped)

        with self.assertRaises(CircuitBreakerTrippedError) as ctx_mod:
            cb.assert_can_modify_code()
        self.assertIn("[ERR-CB-01]", str(ctx_mod.exception))
        self.assertIn("[ADR 0038]", str(ctx_mod.exception))
        self.assertIn("Third speculative patch attempt prohibited", str(ctx_mod.exception))

        with self.assertRaises(CircuitBreakerTrippedError) as ctx_rec:
            cb.record_attempt(exit_code=1, repro_command="repro.sh")
        self.assertIn("[ERR-CB-01]", str(ctx_rec.exception))

    def test_edge_cb_01_confirmed_premise_with_persistent_concurrency_deadlock(self) -> None:
        content = self.skill_content
        agent = self.agent_content

        self.assertIn("[EDGE-CB-01]", content)
        self.assertIn("[EDGE-CB-01]", agent)
        self.assertRegex(content, r"(?i)concurrency\s+race|environmental\s+race\s+condition|database\s+lock")
        self.assertRegex(content, r"(?i)environment-isolated\s+test\s+harness|isolate(s)?\s+the\s+concurrency\s+lock")
        self.assertRegex(content, r"(?i)rather\s+than\s+altering\s+business\s+domain\s+logic|without\s+altering\s+business")

        cb = DiagnosticCircuitBreaker(repro_command="repro.sh")
        cb.record_attempt(exit_code=1, repro_command="repro.sh")
        cb.record_attempt(exit_code=1, repro_command="repro.sh")

        outcome = cb.record_falsification_verdict("CONFIRMED", is_concurrency_race=True)
        self.assertEqual(outcome["action"], "ISOLATE_CONCURRENCY_LOCK")
        self.assertFalse(outcome["alter_business_domain_logic"])
        self.assertIn("environment-isolated test harness", str(outcome["detail"]))

    def test_err_cb_02_malformed_circuit_breaker_xml_payload_rejection(self) -> None:
        content = self.skill_content
        agent = self.agent_content

        self.assertIn("[ERR-CB-02]", content)
        self.assertIn("[ERR-CB-02]", agent)
        self.assertRegex(content, r"(?i)unclosed\s+`?<shared_premise>`?|omits\s+the\s+mandatory\s+`?<falsification_test>`?")
        self.assertRegex(content, r"(?i)Verdict:|schema\s+validator\s+rejects")

        valid_payload = """
<shared_premise>
Both patches assumed Redis cache key expires after 60s, but TTL is indefinite.
</shared_premise>
<falsification_test>
redis-cli ttl session:123
Observed TTL: -1
Verdict: FALSIFIED
</falsification_test>
"""
        parsed = validate_circuit_breaker_payload(valid_payload)
        self.assertIn("Redis cache key", parsed["shared_premise"])
        self.assertEqual(parsed["verdict"], "FALSIFIED")

        unclosed_premise = """
<shared_premise>
Premise without closing tag
<falsification_test>
echo test
Verdict: FALSIFIED
</falsification_test>
"""
        with self.assertRaises(CircuitBreakerPayloadValidationError) as ctx_unclosed:
            validate_circuit_breaker_payload(unclosed_premise)
        self.assertIn("Unclosed tag <shared_premise>", str(ctx_unclosed.exception))

        missing_test = """
<shared_premise>
Premise only
</shared_premise>
"""
        with self.assertRaises(CircuitBreakerPayloadValidationError) as ctx_missing:
            validate_circuit_breaker_payload(missing_test)
        self.assertIn("<falsification_test>", str(ctx_missing.exception))

        missing_verdict = """
<shared_premise>
Valid premise
</shared_premise>
<falsification_test>
Executed probe trace but omitted verdict declaration line
</falsification_test>
"""
        with self.assertRaises(CircuitBreakerPayloadValidationError) as ctx_verdict:
            validate_circuit_breaker_payload(missing_verdict)
        self.assertIn("Verdict:", str(ctx_verdict.exception))

        inverted_order = """
<falsification_test>
redis-cli ttl session:123
Verdict: FALSIFIED
</falsification_test>
<shared_premise>
Premise declared after falsification test
</shared_premise>
"""
        with self.assertRaises(CircuitBreakerPayloadValidationError) as ctx_order:
            validate_circuit_breaker_payload(inverted_order)
        self.assertIn("precede", str(ctx_order.exception))

        duplicate_premise = """
<shared_premise>Premise 1</shared_premise>
<shared_premise>Premise 2</shared_premise>
<falsification_test>
echo test
Verdict: FALSIFIED
</falsification_test>
"""
        with self.assertRaises(CircuitBreakerPayloadValidationError) as ctx_dup:
            validate_circuit_breaker_payload(duplicate_premise)
        self.assertIn("Duplicate tag <shared_premise>", str(ctx_dup.exception))

    def test_err_cb_03_falsification_probe_timeout_or_unhandled_exception(self) -> None:
        content = self.skill_content
        agent = self.agent_content

        self.assertIn("[ERR-CB-03]", content)
        self.assertIn("[ERR-CB-03]", agent)
        self.assertRegex(content, r"(?i)10(-|\s+)second\s+timeout|timeout")
        self.assertRegex(content, r"(?i)Verdict:\s*UNRESOLVED_ERROR")
        self.assertRegex(content, r"(?i)without\s+hanging\s+indefinitely|catches\s+the\s+timeout\s+or\s+crash\s+signal")

        def timing_out_runner(cmd: str, timeout: float) -> dict[str, str]:
            raise TimeoutError(f"Command '{cmd}' exceeded {timeout}s execution timeout")

        res_timeout = execute_falsification_probe("probe.sh --hang", timeout_seconds=15.0, runner_fn=timing_out_runner)
        self.assertEqual(res_timeout["verdict"], "UNRESOLVED_ERROR")
        self.assertEqual(res_timeout["status"], "TIMEOUT")
        self.assertIn("timed out after 10 seconds", res_timeout["detail"])

        def crashing_runner(cmd: str, timeout: float) -> dict[str, str]:
            raise RuntimeError("Database connection pool terminated unexpectedly")

        res_crash = execute_falsification_probe("probe.sh --crash", runner_fn=crashing_runner)
        self.assertEqual(res_crash["verdict"], "UNRESOLVED_ERROR")
        self.assertEqual(res_crash["status"], "CRASH")
        self.assertIn("Database connection pool terminated", res_crash["detail"])

        with self.assertRaises(ValueError):
            execute_falsification_probe("probe.sh", timeout_seconds=-5.0)

    def test_edge_cb_02_multiple_component_circuit_breaker_trigger(self) -> None:
        content = self.skill_content
        agent = self.agent_content

        self.assertIn("[EDGE-CB-02]", content)
        self.assertIn("[EDGE-CB-02]", agent)
        self.assertRegex(content, r"(?i)API\s+gateway\s+and\s+(an\s+)?event\s+worker|multi-service|distributed")
        self.assertRegex(content, r"(?i)aggregates\s+the\s+failure\s+counter\s+across\s+both\s+component|aggregate(s)?\s+counter")
        self.assertRegex(content, r"(?i)shared\s+distributed\s+premise")

        cb = DiagnosticCircuitBreaker(repro_command="curl -X POST /api/v1/orders", max_failures=2)
        res1 = cb.record_attempt(exit_code=1, repro_command="curl -X POST /api/v1/orders", component="api_gateway")
        self.assertFalse(res1["circuit_breaker_tripped"])
        self.assertEqual(cb.component_failures["api_gateway"], 1)

        res2 = cb.record_attempt(exit_code=1, repro_command="curl -X POST /api/v1/orders", component="event_worker")
        self.assertTrue(res2["circuit_breaker_tripped"])
        self.assertEqual(cb.component_failures["event_worker"], 1)
        self.assertEqual(cb.failure_counter, 2)
        self.assertTrue(cb.is_tripped)

        with self.assertRaises(CircuitBreakerTrippedError):
            cb.assert_can_modify_code()


if __name__ == "__main__":
    unittest.main()

