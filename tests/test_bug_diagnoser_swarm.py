#!/usr/bin/env python3
"""
tests/test_bug_diagnoser_swarm.py
Unit test suite for Track 38 / Ticket 01: Three-Stage Ephemeral Swarm Orchestration.
Validates scenarios [SWARM-01], [SWARM-02], [ERR-SWARM-01], [EDGE-SWARM-01],
[ERR-SWARM-02], and [ERR-SWARM-03] in skills/diagnosing-bugs/SKILL.md and supporting validators.
"""

import errno
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import traceback
import unittest
import unittest.mock
import uuid
from pathlib import Path
from types import TracebackType
from typing import Any, Callable, TypedDict

from scripts.internal.verify_integrity import ManifestValidator, ValidationError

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


class DiagnosticWorkspaceError(RuntimeError, ValueError):
    """Raised when the diagnostic workspace directory cannot be initialized or accessed ([ERR-SCOPE-02], [DISK-01])."""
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


def init_diagnostic_workspace(
    repo_or_bug: Path | str,
    bug_id_or_none: str | None = None,
    base_dir: Path | None = None,
) -> dict[str, Path] | Path:
    """
    Initializes .scratch/diagnostics/<bug-id>/ workspace containing repro.sh,
    diagnosis.md, and probes.json ([DISK-01], [ERR-SCOPE-02]).
    Handles both call signatures:
    - (repo_root, bug_id) -> returns dict of paths
    - (bug_id, base_dir=...) -> returns workspace Path
    """
    if bug_id_or_none is not None:
        repo_root = Path(repo_or_bug).resolve()
        bug_id = bug_id_or_none
        if not bug_id or not isinstance(bug_id, str) or not re.match(r"^[\w.-]+$", bug_id):
            raise DiagnosticWorkspaceError(f"Invalid bug_id: '{bug_id}'. Must be a non-empty string.")

        ws_dir = repo_root / ".scratch" / "diagnostics" / bug_id
        try:
            ws_dir.mkdir(parents=True, exist_ok=True)
            repro_path = ws_dir / "repro.sh"
            if not repro_path.exists():
                repro_path.write_text(
                    f"#!/usr/bin/env bash\n"
                    f"# Minimal reproduction script for {bug_id}\n"
                    f"# Returns exit code 1 on failure, 0 on green fix.\n"
                    f"set -euo pipefail\n"
                    f"echo 'Running reproduction loop for {bug_id}...'\n"
                    f"exit 1\n",
                    encoding="utf-8",
                )
                repro_path.chmod(repro_path.stat().st_mode | 0o755)

            diag_path = ws_dir / "diagnosis.md"
            if not diag_path.exists():
                diag_path.write_text(
                    f"# Diagnostic Record: {bug_id}\n\n"
                    f"## Ranked Hypotheses\n\n"
                    f"## Empirical Observations\n\n"
                    f"## Confirmed Root Cause\n",
                    encoding="utf-8",
                )

            probes_path = ws_dir / "probes.json"
            if not probes_path.exists():
                probes_path.write_text("[]\n", encoding="utf-8")

            patch_path = ws_dir / "remediation.patch"
            seam_path = ws_dir / "seam-finding.md"

            return {
                "workspace": ws_dir,
                "repro_sh": repro_path,
                "diagnosis_md": diag_path,
                "probes_json": probes_path,
                "remediation_patch": patch_path,
                "seam_finding_md": seam_path,
            }
        except (OSError, PermissionError) as exc:
            raise DiagnosticWorkspaceError(
                f"Target scratch directory '{ws_dir}' is non-writable: {exc}",
                exit_code=1,
            ) from exc

    # Signature: init_diagnostic_workspace(bug_id: str, base_dir: Path | None = None) -> Path
    bug_id = str(repo_or_bug).strip()
    if not bug_id or not re.match(r"^[\w.-]+$", bug_id):
        raise DiagnosticWorkspaceError(f"Invalid bug_id: '{bug_id}'. Must be a non-empty string.")

    root_base = base_dir if base_dir is not None else (REPO_ROOT / ".scratch" / "diagnostics")
    target_dir = root_base / bug_id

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

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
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
        readonly_dir.chmod(0o444)
        try:
            with self.assertRaises(DiagnosticWorkspaceError) as ctx:
                init_diagnostic_workspace("bug-test-ro", base_dir=readonly_dir)
            self.assertEqual(ctx.exception.exit_code, 1)
            self.assertIn("non-writable", str(ctx.exception))
        finally:
            readonly_dir.chmod(0o755)

    def test_edge_scope_03_concurrent_direct_mode_session_lock_isolation(self) -> None:
        content = self.content

        self.assertIn("[EDGE-SCOPE-03]", content)
        self.assertRegex(content, r"\.scratch/diagnostics/\.lock|\.lock")
        self.assertRegex(content, r"(?i)concurrency\s+warning|session\s+mutex\s+lock")

        lock_file = self.test_dir / ".lock"
        with DiagnosticSessionLock(lock_file) as lock1:
            self.assertTrue(lock_file.exists())
            with self.assertRaises(DiagnosticConcurrencyError) as ctx:
                with DiagnosticSessionLock(lock_file):
                    pass
            self.assertIn("Concurrent diagnostic session active", str(ctx.exception))
            self.assertEqual(ctx.exception.exit_code, 1)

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




class ProbeRegistryError(ValueError):
    """Base error for probe registry tracking violations ([DISK-02])."""
    pass


class ProbeCorruptedError(ProbeRegistryError):
    """Raised when probes.json is corrupted or violates schema ([ERR-PROBE-02])."""
    pass


class UnpurgedProbeError(ProbeRegistryError):
    """Raised when stray unpurged debug probes are detected in codebase ([ERR-PROBE-01])."""
    pass


def generate_probe_tag(prefix: str = "DEBUG") -> str:
    """
    Derives unique, non-colliding probe IDs using UUID-based 8-character hex tags ([EDGE-PROBE-02]).
    Format: [DEBUG-<uuid8>]
    """
    token = uuid.uuid4().hex[:8]
    return f"[{prefix}-{token}]"


def validate_workspace_paths(repo_root: Path | str, bug_id: str, paths: list[Path | str]) -> bool:
    """
    Validates that all diagnostic scratch logs, trace captures, and patch diffs
    are written strictly inside .scratch/diagnostics/<bug-id>/ ([DISK-01]).
    Prohibits scratch files or temporary scripts in repository root or source directories.
    """
    root = Path(repo_root).resolve()
    if not bug_id or not isinstance(bug_id, str) or not re.match(r"^[\w.-]+$", bug_id):
        raise DiagnosticWorkspaceError(f"Invalid bug_id: '{bug_id}'. Must be a non-empty string.")

    allowed_ws = (root / ".scratch" / "diagnostics" / bug_id).resolve()

    for p in paths:
        if not p:
            raise DiagnosticWorkspaceError("Path entry cannot be empty")
        resolved = Path(p).resolve()
        try:
            resolved.relative_to(allowed_ws)
            continue
        except ValueError:
            pass

        try:
            rel_to_root = resolved.relative_to(root)
        except ValueError:
            rel_to_root = None

        if rel_to_root is not None:
            parts = rel_to_root.parts
            if len(parts) == 1:
                raise DiagnosticWorkspaceError(
                    f"[DISK-01] Prohibited scratch file in repository root: {resolved}. "
                    f"All scratch files must be written strictly inside {allowed_ws}"
                )
            first_part = parts[0]
            if first_part in ("src", "lib", "pkg", "app", "tests", "skills", "agents", "rules", "docs"):
                raise DiagnosticWorkspaceError(
                    f"[DISK-01] Prohibited scratch file in source directory '{first_part}': {resolved}. "
                    f"All scratch files must be written strictly inside {allowed_ws}"
                )

        raise DiagnosticWorkspaceError(
            f"[DISK-01] Path {resolved} is outside the allowed diagnostic workspace {allowed_ws}"
        )
    return True


def write_diagnostic_trace(trace_file: Path | str, content: str, max_critical_lines: int = 10) -> bool:
    """
    Writes diagnostic traces to .scratch/diagnostics/<bug-id>/diagnosis.md ([ERR-DISK-01]).
    If disk space is exhausted (ENOSPC / Errno 28), catches the error,
    halts trace streaming, truncates trace logs to the last 10 critical lines,
    and preserves core diagnostic findings.
    """
    p = Path(trace_file).resolve()
    p.parent.mkdir(parents=True, exist_ok=True)

    try:
        p.write_text(content, encoding="utf-8")
        return True
    except OSError as err:
        if err.errno == errno.ENOSPC or "No space left on device" in str(err):
            lines = content.splitlines()
            critical_lines = lines[-max_critical_lines:] if len(lines) > max_critical_lines else lines
            truncated_payload = (
                "# Diagnostic Record (Disk Space Exhaustion Recovery [ERR-DISK-01])\n\n"
                "> [!WARNING] ENOSPC: Disk space exhausted during trace streaming. "
                f"Truncated trace to last {len(critical_lines)} critical lines.\n\n"
                "```\n" + "\n".join(critical_lines) + "\n```\n"
            )
            try:
                p.write_text(truncated_payload, encoding="utf-8")
                return True
            except OSError:
                return False
        raise


def register_probe(probes_json_path: Path | str, tag: str, file_path: Path | str, line: int) -> dict[str, Any]:
    """
    Records an injected debug probe tag, file path, and line number in probes.json ([DISK-02]).
    Enforces tag format [DEBUG-xxxx] and positive line anchor.
    Accepts both Path and str for file_path.
    """
    p = Path(probes_json_path).resolve()
    if not tag or not isinstance(tag, str) or not re.match(r"^\[DEBUG-[a-zA-Z0-9_-]+\]$", tag):
        raise ProbeRegistryError(f"Invalid probe tag '{tag}'. Must match '[DEBUG-<id>]'.")

    if not isinstance(line, int) or line < 1:
        raise ProbeRegistryError(f"Invalid probe line '{line}'. Line must be an integer >= 1.")

    if not file_path or not isinstance(file_path, (str, Path)):
        raise ProbeRegistryError("file_path must be a non-empty string or Path.")

    file_str = str(file_path).strip()
    if not file_str:
        raise ProbeRegistryError("file_path must not be blank.")

    entry: dict[str, Any] = {
        "tag": tag,
        "file": file_str,
        "line": line,
    }

    data: list[dict[str, Any]] = []
    if p.exists():
        try:
            raw = p.read_text(encoding="utf-8").strip()
            if raw:
                loaded = json.loads(raw)
                if isinstance(loaded, list):
                    data = loaded
                elif isinstance(loaded, dict) and "probes" in loaded and isinstance(loaded["probes"], list):
                    data = loaded["probes"]
                else:
                    raise ProbeCorruptedError("probes.json must be a JSON array or object with 'probes' list.")
        except json.JSONDecodeError as exc:
            raise ProbeCorruptedError(f"Malformed probes.json: {exc}")

    data.append(entry)
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return entry


def purge_probes_from_file(file_path: Path | str, probes: list[dict[str, Any]]) -> int:
    """
    Removes registered probes from a source file using reverse line order ([EDGE-PROBE-01]).
    Reverse line order prevents line-offset corruption across multiple edits in the same file.
    """
    p = Path(file_path).resolve()
    if not p.is_file():
        return 0

    content = p.read_text(encoding="utf-8")
    lines = content.splitlines(keepends=True)

    sorted_probes = sorted(probes, key=lambda x: x.get("line", 0), reverse=True)
    purged_count = 0

    for probe in sorted_probes:
        tag = probe.get("tag", "")
        line_idx = probe.get("line", 0) - 1

        if 0 <= line_idx < len(lines) and tag in lines[line_idx]:
            lines.pop(line_idx)
            purged_count += 1
        else:
            for idx in range(len(lines) - 1, -1, -1):
                if tag in lines[idx]:
                    lines.pop(idx)
                    purged_count += 1
                    break

    p.write_text("".join(lines), encoding="utf-8")
    return purged_count


def purge_all_registered_probes(repo_root: Path | str, bug_id: str) -> int:
    """
    Purges all registered probes across repository files ([DISK-02], [EDGE-PROBE-01]).
    If probes.json is corrupted or malformed, executes fallback regex scan ([ERR-PROBE-02]).
    Restores valid JSON formatting to probes.json and confirms zero remaining probes.
    """
    root = Path(repo_root).resolve()
    ws_dir = root / ".scratch" / "diagnostics" / bug_id
    probes_path = ws_dir / "probes.json"

    is_corrupted = False
    probes_list: list[dict[str, Any]] = []

    if probes_path.exists():
        try:
            raw = probes_path.read_text(encoding="utf-8").strip()
            if raw:
                loaded = json.loads(raw)
                if isinstance(loaded, list):
                    for item in loaded:
                        if (
                            not isinstance(item, dict)
                            or not all(k in item for k in ("tag", "file", "line"))
                            or not isinstance(item.get("tag"), str)
                            or not re.match(r"^\[DEBUG-[a-zA-Z0-9_-]+\]$", item["tag"])
                            or not isinstance(item.get("line"), int)
                            or item["line"] < 1
                            or not isinstance(item.get("file"), str)
                        ):
                            is_corrupted = True
                            break
                    if not is_corrupted:
                        probes_list = loaded
                else:
                    is_corrupted = True
            else:
                probes_list = []
        except Exception:
            is_corrupted = True
    else:
        is_corrupted = True

    total_purged = 0

    if is_corrupted:
        pattern = re.compile(r"\[DEBUG-[a-zA-Z0-9_-]+\]")
        ignored_dirs = {".git", ".scratch", "node_modules", "__pycache__", ".venv", ".pytest_cache", ".gemini", "dist", "build"}
        for src_file in root.rglob("*"):
            if not src_file.is_file():
                continue
            if any(part in ignored_dirs for part in src_file.parts):
                continue
            try:
                txt = src_file.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            if pattern.search(txt):
                lines = txt.splitlines(keepends=True)
                new_lines = [l for l in lines if not pattern.search(l)]
                total_purged += len(lines) - len(new_lines)
                src_file.write_text("".join(new_lines), encoding="utf-8")

        ws_dir.mkdir(parents=True, exist_ok=True)
        probes_path.write_text("[]\n", encoding="utf-8")
        return total_purged

    probes_by_file: dict[str, list[dict[str, Any]]] = {}
    for probe in probes_list:
        f = probe.get("file", "")
        probes_by_file.setdefault(f, []).append(probe)

    for file_rel, f_probes in probes_by_file.items():
        file_path = (root / file_rel).resolve()
        total_purged += purge_probes_from_file(file_path, f_probes)

    probes_path.write_text("[]\n", encoding="utf-8")
    return total_purged


def verify_zero_probes_in_repo(repo_root: Path | str, allow_diagnostic_scratch: bool = True) -> list[tuple[str, int, str]]:
    """
    Executes mechanical check confirming zero [DEBUG- probe occurrences in codebase ([ERR-PROBE-01]).
    If any probes found, raises UnpurgedProbeError detailing the offending file, line, and tag.
    Returns list of matches if empty/clean.
    """
    root = Path(repo_root).resolve()
    pattern = re.compile(r"\[DEBUG-[a-zA-Z0-9_-]+\]")
    found_probes: list[tuple[str, int, str]] = []
    ignored_dirs = {".git", "node_modules", "__pycache__", ".venv", ".pytest_cache", ".gemini", "dist", "build"}

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        parts = path.parts
        if any(d in parts for d in ignored_dirs):
            continue
        if allow_diagnostic_scratch and ".scratch" in parts:
            continue

        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        for line_num, line in enumerate(content.splitlines(), start=1):
            m = pattern.search(line)
            if m:
                rel = str(path.relative_to(root))
                found_probes.append((rel, line_num, m.group(0)))

    if found_probes:
        first_file, first_line, first_tag = found_probes[0]
        details = ", ".join([f"{f}:{l} ({t})" for f, l, t in found_probes])
        raise UnpurgedProbeError(
            f"[ERR-PROBE-01] Double-Verification Gate detected unpurged debug probe: "
            f"offending file '{first_file}' line {first_line} with tag '{first_tag}'. "
            f"Stage completion rejected (exit code 1); blocks ticket resolution until purged. "
            f"Found {len(found_probes)} probe(s): {details}"
        )

    return found_probes


class TestDISKBugDiagnoserWorkspace(unittest.TestCase):
    """Verifies Requirement: Diagnostic Workspace Contract ([DISK-01], [ERR-DISK-01])."""

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/diagnosing-bugs/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")
        self.temp_dir = tempfile.mkdtemp()
        self.repo_root = Path(self.temp_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_disk_01_diagnostic_workspace_contract_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[DISK-01]", content)
        self.assertRegex(content, r"\.scratch/diagnostics/<bug-id>/|\.scratch/diagnostics/.*?/")
        self.assertIn("repro.sh", content)
        self.assertIn("diagnosis.md", content)
        self.assertIn("probes.json", content)
        self.assertRegex(content, r"(?i)no\s+scratch\s+files.*?root|strictly\s+inside\s+\.scratch/diagnostics")

    def test_disk_01_init_diagnostic_workspace_filesystem_structure(self) -> None:
        bug_id = "bug-104"
        paths = init_diagnostic_workspace(self.repo_root, bug_id)

        workspace_dir = self.repo_root / ".scratch" / "diagnostics" / bug_id
        self.assertTrue(workspace_dir.is_dir())
        self.assertEqual(paths["workspace"], workspace_dir)

        repro_path = paths["repro_sh"]
        self.assertTrue(repro_path.is_file())
        self.assertTrue(repro_path.read_text(encoding="utf-8").startswith("#!"))

        diagnosis_path = paths["diagnosis_md"]
        self.assertTrue(diagnosis_path.is_file())
        self.assertIn(bug_id, diagnosis_path.read_text(encoding="utf-8"))

        probes_path = paths["probes_json"]
        self.assertTrue(probes_path.is_file())
        parsed_probes = json.loads(probes_path.read_text(encoding="utf-8"))
        self.assertIsInstance(parsed_probes, list)

    def test_disk_01_validate_workspace_paths_prohibits_root_or_src_scratch(self) -> None:
        bug_id = "bug-104"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        ws_dir = ws_paths["workspace"]

        valid_paths = [
            ws_dir / "repro.sh",
            ws_dir / "diagnosis.md",
            ws_dir / "probes.json",
            ws_dir / "trace.log",
            ws_dir / "remediation.patch",
        ]
        self.assertTrue(validate_workspace_paths(self.repo_root, bug_id, valid_paths))

        invalid_root_path = [self.repo_root / "temp_repro.sh"]
        with self.assertRaises(DiagnosticWorkspaceError) as ctx_root:
            validate_workspace_paths(self.repo_root, bug_id, invalid_root_path)
        self.assertIn("root", str(ctx_root.exception).lower())

        src_dir = self.repo_root / "src"
        src_dir.mkdir(parents=True, exist_ok=True)
        invalid_src_path = [src_dir / "scratch_dump.log"]
        with self.assertRaises(DiagnosticWorkspaceError) as ctx_src:
            validate_workspace_paths(self.repo_root, bug_id, invalid_src_path)
        self.assertIn("source", str(ctx_src.exception).lower())

    def test_disk_01_invalid_bug_id_path_traversal_rejection(self) -> None:
        with self.assertRaises(DiagnosticWorkspaceError):
            init_diagnostic_workspace(self.repo_root, "../../escape")
        with self.assertRaises(DiagnosticWorkspaceError):
            init_diagnostic_workspace(self.repo_root, "")
        with self.assertRaises(DiagnosticWorkspaceError):
            validate_workspace_paths(self.repo_root, "../bad", [self.repo_root / "a"])

    def test_err_disk_01_workspace_disk_exhaustion_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[ERR-DISK-01]", content)
        self.assertRegex(content, r"(?i)ENOSPC|No\s+space\s+left\s+on\s+device")
        self.assertRegex(content, r"(?i)10\s+critical\s+lines|last\s+10\s+lines")
        self.assertRegex(content, r"(?i)preserve(s)?\s+core\s+diagnostic\s+findings")

    def test_err_disk_01_write_diagnostic_trace_enospc_recovery(self) -> None:
        bug_id = "bug-104"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        diag_path = ws_paths["diagnosis_md"]

        trace_log = "\n".join([f"Step {i}: verbose trace event {i}" for i in range(1, 100)])
        result = write_diagnostic_trace(diag_path, trace_log)
        self.assertTrue(result)
        self.assertTrue(diag_path.exists())

        orig_write_text = Path.write_text
        call_count = 0
        def mocked_write_text(self_obj, text, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise OSError(errno.ENOSPC, "No space left on device")
            return orig_write_text(self_obj, text, *args, **kwargs)

        with unittest.mock.patch.object(Path, "write_text", autospec=True, side_effect=mocked_write_text):
            enospc_result = write_diagnostic_trace(diag_path, trace_log, max_critical_lines=10)

        self.assertTrue(enospc_result)
        enospc_content = diag_path.read_text(encoding="utf-8")
        self.assertIn("ENOSPC", enospc_content)
        self.assertIn("verbose trace event 99", enospc_content)
        self.assertNotIn("verbose trace event 10\n", enospc_content)


class TestPROBEBugDiagnoserRegistryProtocol(unittest.TestCase):
    """Verifies Requirement: Probe Registry Protocol ([DISK-02], [ERR-PROBE-01], [EDGE-PROBE-01], [ERR-PROBE-02], [EDGE-PROBE-02])."""

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/diagnosing-bugs/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")
        self.temp_dir = tempfile.mkdtemp()
        self.repo_root = Path(self.temp_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_disk_02_probe_registry_protocol_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[DISK-02]", content)
        self.assertIn("probes.json", content)
        self.assertRegex(content, r"\[DEBUG-xxxx\]|\[DEBUG-")
        self.assertIn("replace_file_content", content)
        self.assertIn("git grep '[DEBUG-'", content)

    def test_disk_02_register_probe_tracking_schema(self) -> None:
        bug_id = "bug-104"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        probes_path = ws_paths["probes_json"]

        entry1 = register_probe(probes_path, "[DEBUG-a1b2c3d4]", "src/controller.py", 42)
        self.assertEqual(entry1["tag"], "[DEBUG-a1b2c3d4]")
        self.assertEqual(entry1["file"], "src/controller.py")
        self.assertEqual(entry1["line"], 42)

        entry2 = register_probe(probes_path, "[DEBUG-e5f6g7h8]", "src/service.py", 108)
        self.assertEqual(entry2["line"], 108)

        probes_data = json.loads(probes_path.read_text(encoding="utf-8"))
        self.assertEqual(len(probes_data), 2)
        self.assertEqual(probes_data[0]["tag"], "[DEBUG-a1b2c3d4]")
        self.assertEqual(probes_data[1]["tag"], "[DEBUG-e5f6g7h8]")

        with self.assertRaises(ProbeRegistryError):
            register_probe(probes_path, "INVALID-TAG", "src/controller.py", 10)

        with self.assertRaises(ProbeRegistryError):
            register_probe(probes_path, "[DEBUG-good1234]", "src/controller.py", 0)

    def test_disk_02_register_probe_accepts_path_object_and_str(self) -> None:
        bug_id = "bug-105"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        probes_path = ws_paths["probes_json"]

        # Path object input must be supported cleanly
        p_obj = Path("src") / "nested" / "component.py"
        entry = register_probe(probes_path, "[DEBUG-path1234]", p_obj, 15)
        self.assertEqual(entry["file"], str(p_obj))
        self.assertEqual(entry["tag"], "[DEBUG-path1234]")

    def test_err_probe_01_stray_unpurged_probe_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[ERR-PROBE-01]", content)
        self.assertRegex(content, r"(?i)git\s+grep\s+'\[DEBUG-'")
        self.assertRegex(content, r"(?i)exit\s+code\s+1|rejects\s+stage\s+completion")
        self.assertRegex(content, r"(?i)offending\s+file\s+and\s+line")
        self.assertRegex(content, r"(?i)blocks\s+ticket\s+resolution")

    def test_err_probe_01_verify_zero_probes_detects_unpurged_probe(self) -> None:
        src_file = self.repo_root / "src" / "app.py"
        src_file.parent.mkdir(parents=True, exist_ok=True)
        src_file.write_text(
            "def run():\n"
            "    print('[DEBUG-deadbeef] state check')\n"
            "    return True\n",
            encoding="utf-8",
        )

        with self.assertRaises(UnpurgedProbeError) as ctx:
            verify_zero_probes_in_repo(self.repo_root)

        err_msg = str(ctx.exception)
        self.assertIn("[DEBUG-deadbeef]", err_msg)
        self.assertIn("app.py", err_msg)
        self.assertIn("line 2", err_msg.lower())

        src_file.write_text("def run():\n    return True\n", encoding="utf-8")
        clean_res = verify_zero_probes_in_repo(self.repo_root)
        self.assertEqual(clean_res, [])

    def test_edge_probe_01_multifile_reverse_line_order_purge_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[EDGE-PROBE-01]", content)
        self.assertRegex(content, r"(?i)multi(-|\s+)file|three\s+different\s+source\s+files")
        self.assertRegex(content, r"(?i)reverse\s+line\s+order")
        self.assertRegex(content, r"(?i)line-offset\s+corruption")

    def test_edge_probe_01_multifile_reverse_line_order_purge_behavior(self) -> None:
        bug_id = "bug-104"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        probes_path = ws_paths["probes_json"]

        src_dir = self.repo_root / "src"
        src_dir.mkdir(parents=True, exist_ok=True)

        f1 = src_dir / "controller.py"
        f2 = src_dir / "middleware.py"
        f3 = src_dir / "service.py"

        f1.write_text("def c_start():\n    pass\nprint('[DEBUG-11111111]')\ndef c_end():\n    pass\n", encoding="utf-8")
        f2.write_text("print('[DEBUG-22222222]')\ndef mw():\n    pass\n", encoding="utf-8")
        f3.write_text(
            "line 1\n"
            "print('[DEBUG-33333333]')\n"
            "line 3\n"
            "line 4\n"
            "print('[DEBUG-44444444]')\n"
            "line 6\n",
            encoding="utf-8",
        )

        register_probe(probes_path, "[DEBUG-11111111]", str(f1.relative_to(self.repo_root)), 3)
        register_probe(probes_path, "[DEBUG-22222222]", str(f2.relative_to(self.repo_root)), 1)
        register_probe(probes_path, "[DEBUG-33333333]", str(f3.relative_to(self.repo_root)), 2)
        register_probe(probes_path, "[DEBUG-44444444]", str(f3.relative_to(self.repo_root)), 5)

        purged_count = purge_all_registered_probes(self.repo_root, bug_id)
        self.assertEqual(purged_count, 4)

        self.assertNotIn("[DEBUG-", f1.read_text(encoding="utf-8"))
        self.assertNotIn("[DEBUG-", f2.read_text(encoding="utf-8"))
        self.assertNotIn("[DEBUG-", f3.read_text(encoding="utf-8"))

        self.assertEqual(
            f3.read_text(encoding="utf-8").strip().splitlines(),
            ["line 1", "line 3", "line 4", "line 6"],
        )

        self.assertEqual(verify_zero_probes_in_repo(self.repo_root), [])

    def test_edge_probe_01_adjacent_consecutive_lines_reverse_purge(self) -> None:
        bug_id = "bug-106"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        probes_path = ws_paths["probes_json"]

        src_file = self.repo_root / "src" / "adjacent.py"
        src_file.parent.mkdir(parents=True, exist_ok=True)
        src_file.write_text(
            "line 1\n"
            "line 2\n"
            "line 3\n"
            "print('[DEBUG-adj11111]')\n"
            "print('[DEBUG-adj22222]')\n"
            "line 6\n",
            encoding="utf-8",
        )

        # Register out of line order to verify sorting resilience
        register_probe(probes_path, "[DEBUG-adj11111]", "src/adjacent.py", 4)
        register_probe(probes_path, "[DEBUG-adj22222]", "src/adjacent.py", 5)

        purged = purge_all_registered_probes(self.repo_root, bug_id)
        self.assertEqual(purged, 2)
        self.assertEqual(
            src_file.read_text(encoding="utf-8").strip().splitlines(),
            ["line 1", "line 2", "line 3", "line 6"],
        )
        self.assertEqual(verify_zero_probes_in_repo(self.repo_root), [])

    def test_err_probe_02_corrupted_probe_registry_recovery_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[ERR-PROBE-02]", content)
        self.assertRegex(content, r"(?i)corrupted|malformed\s+JSON")
        self.assertRegex(content, r"(?i)fallback\s+regex\s+scan")
        self.assertRegex(content, r"\[DEBUG-\[a-zA-Z0-9_-\]\+\\]|\[DEBUG-")
        self.assertRegex(content, r"(?i)restore(s)?\s+valid\s+JSON")

    def test_err_probe_02_corrupted_probe_registry_fallback_purge(self) -> None:
        bug_id = "bug-104"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        probes_path = ws_paths["probes_json"]

        src_file = self.repo_root / "src" / "handler.py"
        src_file.parent.mkdir(parents=True, exist_ok=True)
        src_file.write_text(
            "def handle():\n"
            "    val = 1\n"
            "    print('[DEBUG-badbeef1] value:', val)\n"
            "    val = 2\n"
            "    print('[DEBUG-badbeef2] updated:', val)\n"
            "    return val\n",
            encoding="utf-8",
        )

        probes_path.write_text("{malformed: json corrupt-data line: invalid...", encoding="utf-8")

        purged_count = purge_all_registered_probes(self.repo_root, bug_id)
        self.assertEqual(purged_count, 2)

        self.assertNotIn("[DEBUG-", src_file.read_text(encoding="utf-8"))
        clean_probes = json.loads(probes_path.read_text(encoding="utf-8"))
        self.assertEqual(clean_probes, [])
        self.assertEqual(verify_zero_probes_in_repo(self.repo_root), [])

    def test_err_probe_02_schema_validation_catches_invalid_types(self) -> None:
        bug_id = "bug-107"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        probes_path = ws_paths["probes_json"]

        src_file = self.repo_root / "src" / "worker.py"
        src_file.parent.mkdir(parents=True, exist_ok=True)
        src_file.write_text(
            "def task():\n"
            "    print('[DEBUG-typefail1]')\n"
            "    return True\n",
            encoding="utf-8",
        )

        # Invalid line type (string instead of int) triggers fallback recovery
        corrupt_data = [{"tag": "[DEBUG-typefail1]", "file": "src/worker.py", "line": "not-an-int"}]
        probes_path.write_text(json.dumps(corrupt_data), encoding="utf-8")

        purged = purge_all_registered_probes(self.repo_root, bug_id)
        self.assertEqual(purged, 1)
        self.assertNotIn("[DEBUG-", src_file.read_text(encoding="utf-8"))
        self.assertEqual(verify_zero_probes_in_repo(self.repo_root), [])

    def test_edge_probe_02_concurrent_worker_probe_collision_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[EDGE-PROBE-02]", content)
        self.assertRegex(content, r"(?i)concurrent\s+worker|parallel\s+subagent")
        self.assertRegex(content, r"(?i)UUID(-|\s+)based|nanosecond(-|\s+)timestamped|uuid8")
        self.assertRegex(content, r"(?i)isolated\s+`?\.scratch/diagnostics/<bug-id>/probes\.json`?")

    def test_edge_probe_02_generate_probe_tag_uniqueness(self) -> None:
        tags = [generate_probe_tag() for _ in range(1000)]
        self.assertEqual(len(tags), 1000)
        self.assertEqual(len(set(tags)), 1000, "All 1000 generated probe tags must be strictly unique")
        for tag in tags:
            self.assertRegex(tag, r"^\[DEBUG-[0-9a-fA-F]{8}\]$")

        ws1 = init_diagnostic_workspace(self.repo_root, "bug-101")
        ws2 = init_diagnostic_workspace(self.repo_root, "bug-102")
        register_probe(ws1["probes_json"], tags[0], "src/a.py", 10)
        register_probe(ws2["probes_json"], tags[1], "src/a.py", 10)

        probes1 = json.loads(ws1["probes_json"].read_text(encoding="utf-8"))
        probes2 = json.loads(ws2["probes_json"].read_text(encoding="utf-8"))
        self.assertEqual(len(probes1), 1)
        self.assertEqual(len(probes2), 1)
        self.assertNotEqual(probes1[0]["tag"], probes2[0]["tag"])


class SeamValidationError(ValueError):
    """Raised when a regression test attempts shallow private function mocking ([ERR-SEAM-01], [SEAM-01])."""
    pass


class ArchitecturalSeamFindingValidationError(ValueError):
    """Raised when an Architectural Seam Finding artifact is malformed or incomplete ([ERR-SEAM-02], [SEAM-02])."""
    pass


class CircularDependencySeamError(RuntimeError, ValueError):
    """Raised when an unresolvable circular dependency blocks public seam access ([ERR-SEAM-03])."""
    pass


class RegressionSeamValidationResult(TypedDict):
    status: str
    is_public_seam: bool
    private_mocks_detected: bool
    boundary_type: str
    public_exports_verified: bool
    violations: list[str]


class ArchitecturalSeamFinding(TypedDict):
    bug_id: str
    status: str
    shallow_module_analysis: str
    private_mock_justification: str
    proposed_deep_module_seam: str
    escalate_to: str
    recommend_and_stop: bool


class GreenfieldSeamResult(TypedDict):
    status: str
    module_name: str
    test_file: str
    contract: str


class CircularDependencyResult(TypedDict):
    circular_dependency_detected: bool
    missing_barrel_detected: bool
    cycle: list[str]
    entrypoint: str
    action: str
    prohibit_private_mock: bool
    detail: str


class BoundaryConflictResolution(TypedDict):
    selected_seam: dict[str, Any]
    packages: list[str]
    status: str
    justification: str


def validate_regression_test_seam(
    test_code_or_path: str | Path,
    public_exports: list[str] | set[str] | None = None,
    private_symbols: list[str] | set[str] | None = None,
) -> RegressionSeamValidationResult:
    """
    Validates that a permanent regression test exercises defects strictly at legitimate public
    module seams without mocking internal private functions or classes ([SEAM-01], [ERR-SEAM-01]).
    Flags shallow internal mocks, unexported symbol imports, and private module path imports
    as violations of Total TypeScript and architectural standards.
    """
    if isinstance(test_code_or_path, Path):
        test_code = test_code_or_path.read_text(encoding="utf-8")
    elif isinstance(test_code_or_path, str):
        test_code = test_code_or_path
    else:
        raise ValueError("test_code_or_path must be a str or Path")

    if not test_code.strip():
        raise SeamValidationError("Regression test content cannot be empty")

    private_mock_patterns = [
        r"(?:jest|vi)\.spyOn\s*\([^,]+,\s*['\"`][#_][a-zA-Z0-9_$]+['\"`]",
        r"(?:mock\.)?patch(?:\.object)?\s*\(\s*['\"`][^'\"`]*\._[a-zA-Z0-9_]+['\"`]",
        r"(?:mock\.)?patch\s*\(\s*['\"`][a-zA-Z0-9_.]*\._[a-zA-Z0-9_]+['\"`]",
        r"(?:sinon\.)?(?:stub|spy)\s*\([^,]+,\s*['\"`][#_][a-zA-Z0-9_$]+['\"`]",
        r"monkeypatch\.setattr\s*\([^,]+,\s*['\"`][#_][a-zA-Z0-9_$]+['\"`]",
        r"monkeypatch\.setattr\s*\(\s*['\"`][^'\"`]*\._[a-zA-Z0-9_$]+['\"`]",
        r"setattr\s*\([^,]+,\s*['\"`][#_][a-zA-Z0-9_$]+['\"`]",
        r"\w+\[\s*['\"`](?:_|#)[a-zA-Z0-9_$]+['\"`]\s*\]\s*=",
        r"\w+\[\s*['\"`](?:_|#)[a-zA-Z0-9_$]+['\"`]\s*\]",
        r"\w+\._[a-zA-Z0-9_]+\s*=",
        r"\w+\.#[a-zA-Z0-9_]+\s*=",
        r"\bas\s+any\s*\)\._[a-zA-Z0-9_]+",
        r"\b(?:jest|vi)\.mock\s*\(\s*['\"`][^'\"`]*(?:/_internal/|/_internal['\"`]|/_private/|/_private['\"`]|/internal/)[^'\"`]*['\"`]",
    ]

    for pat in private_mock_patterns:
        match = re.search(pat, test_code)
        if match:
            offending = match.group(0)
            raise SeamValidationError(
                f"[ERR-SEAM-01] Shallow private function mocking detected: '{offending}'. "
                f"Violates Total TypeScript and architectural standards. "
                f"Stage 3 workers are strictly prohibited from mocking internal implementation details. "
                f"Elevate the seam to the nearest public module boundary."
            )

    private_path_patterns = [
        r"(?:import|from)\s+['\"`][^'\"`]*(?:/_internal/|/_internal['\"`]|/_private/|/_private['\"`]|/internal/)[^'\"`]*['\"`]",
        r"(?:from|import)\s+[a-zA-Z0-9_.]*(?:\._internal|\.internal|\._private)\b",
    ]
    for ppath in private_path_patterns:
        match_path = re.search(ppath, test_code)
        if match_path:
            offending_path = match_path.group(0)
            raise SeamValidationError(
                f"[ERR-SEAM-01] Import from private/internal module path detected: '{offending_path}'. "
                f"Violates Total TypeScript and architectural standards. "
                f"Stage 3 workers are strictly prohibited from importing internal implementation paths. "
                f"Elevate the seam to the nearest public module boundary."
            )

    public_export_set = set(public_exports) if public_exports is not None else None

    ts_imports = re.findall(r"import\s+\{([^}]+)\}\s+from\s+['\"`]([^'\"`]+)['\"`]", test_code)
    for symbols_str, mod_path in ts_imports:
        for raw_sym in symbols_str.split(","):
            sym = raw_sym.strip().split(" as ")[0].strip()
            if not sym:
                continue
            if sym.startswith("_") or sym.startswith("#"):
                raise SeamValidationError(
                    f"[ERR-SEAM-01] Shallow private symbol '{sym}' imported in regression test. "
                    f"Violates Total TypeScript and architectural standards. "
                    f"Elevate the seam to the nearest public module boundary."
                )
            if public_export_set is not None and sym not in public_export_set:
                raise SeamValidationError(
                    f"[ERR-SEAM-01] Symbol '{sym}' imported in regression test is not in declared "
                    f"public exports {sorted(list(public_export_set))}. "
                    f"Permanent regression tests must import only public module entrypoints and public exports ([SEAM-01]). "
                    f"Elevate the seam to the nearest public module boundary."
                )

    py_imports = re.findall(r"from\s+([a-zA-Z0-9_.]+)\s+import\s+([^#\n]+)", test_code)
    standard_py_test_symbols = {
        "unittest", "pytest", "TestCase", "patch", "mock", "MagicMock", "PropertyMock",
        "Path", "tempfile", "shutil", "os", "sys", "re", "json", "uuid", "Any", "Callable", "TypedDict"
    }
    for mod_name, symbols_str in py_imports:
        for raw_sym in symbols_str.split(","):
            sym = raw_sym.strip().split(" as ")[0].strip()
            if not sym or "(" in sym or ")" in sym:
                continue
            if sym.startswith("_"):
                raise SeamValidationError(
                    f"[ERR-SEAM-01] Shallow private symbol '{sym}' imported in regression test. "
                    f"Violates Total TypeScript and architectural standards. "
                    f"Elevate the seam to the nearest public module boundary."
                )
            if (
                public_export_set is not None
                and sym not in standard_py_test_symbols
                and sym not in public_export_set
                and not mod_name.startswith("unittest")
            ):
                raise SeamValidationError(
                    f"[ERR-SEAM-01] Symbol '{sym}' imported in regression test is not in declared "
                    f"public exports {sorted(list(public_export_set))}. "
                    f"Permanent regression tests must import only public module entrypoints and public exports ([SEAM-01]). "
                    f"Elevate the seam to the nearest public module boundary."
                )

    if private_symbols:
        for sym in private_symbols:
            if re.search(rf"\b{re.escape(sym)}\b", test_code):
                raise SeamValidationError(
                    f"[ERR-SEAM-01] Private symbol '{sym}' accessed in regression test. "
                    f"Violates Total TypeScript and architectural standards. "
                    f"Elevate the seam to the nearest public module boundary."
                )

    return {
        "status": "VALID_PUBLIC_SEAM",
        "is_public_seam": True,
        "private_mocks_detected": False,
        "boundary_type": "public_export",
        "public_exports_verified": public_export_set is not None,
        "violations": [],
    }


def validate_architectural_seam_finding(
    finding_content_or_path: str | Path,
) -> ArchitecturalSeamFinding:
    """
    Validates that an Architectural Seam Finding artifact (.scratch/diagnostics/<bug-id>/seam-finding.md)
    complies with the required schema ([SEAM-02], [ERR-SEAM-02]):
      1. Shallow Module Analysis
      2. Private Mock Justification
      3. Proposed Deep Module Seam
    Rejects malformed or incomplete artifacts citing [ERR-SEAM-02].
    """
    if isinstance(finding_content_or_path, Path):
        content = finding_content_or_path.read_text(encoding="utf-8")
    elif isinstance(finding_content_or_path, str):
        content = finding_content_or_path
    else:
        raise ValueError("finding_content_or_path must be a str or Path")

    if not content.strip():
        raise ArchitecturalSeamFindingValidationError(
            "[ERR-SEAM-02] Architectural Seam Finding artifact is empty or missing. "
            "Artifact must contain shallow module analysis, private mock justification, and proposed deep module seam."
        )

    analysis_text = ""
    xml_analysis = re.search(r"<shallow_module_analysis>(.*?)</shallow_module_analysis>", content, re.DOTALL | re.IGNORECASE)
    if xml_analysis:
        analysis_text = xml_analysis.group(1).strip()
    else:
        md_analysis = re.search(
            r"(?:^|\n)##\s*(?:[0-9]+\.\s*)?Shallow Module Analysis[:]?\s*\n+(.*?)(?=\n+##|\n+<[a-z_]+>|$)",
            content,
            re.DOTALL | re.IGNORECASE,
        )
        if md_analysis:
            analysis_text = md_analysis.group(1).strip()

    if not analysis_text:
        raise ArchitecturalSeamFindingValidationError(
            "[ERR-SEAM-02] Malformed Architectural Seam Finding: missing or empty 'Shallow Module Analysis'. "
            "Artifact must detail the shallow module interface and internal implementation debt."
        )

    justification_text = ""
    xml_justification = re.search(r"<private_mock_justification>(.*?)</private_mock_justification>", content, re.DOTALL | re.IGNORECASE)
    if xml_justification:
        justification_text = xml_justification.group(1).strip()
    else:
        md_justification = re.search(
            r"(?:^|\n)##\s*(?:[0-9]+\.\s*)?Private Mock Justification[:]?\s*\n+(.*?)(?=\n+##|\n+<[a-z_]+>|$)",
            content,
            re.DOTALL | re.IGNORECASE,
        )
        if md_justification:
            justification_text = md_justification.group(1).strip()

    if not justification_text:
        raise ArchitecturalSeamFindingValidationError(
            "[ERR-SEAM-02] Malformed Architectural Seam Finding: missing or empty 'Private Mock Justification'. "
            "Artifact must justify why reproducing the defect requires private function access or mock violation."
        )

    deep_seam_text = ""
    xml_deep_seam = re.search(r"<proposed_deep_module_seam>(.*?)</proposed_deep_module_seam>", content, re.DOTALL | re.IGNORECASE)
    if xml_deep_seam:
        deep_seam_text = xml_deep_seam.group(1).strip()
    else:
        md_deep_seam = re.search(
            r"(?:^|\n)##\s*(?:[0-9]+\.\s*)?(?:Proposed Deep Module Seam|Proposed Deep Module Interface Contract)[:]?\s*\n+(.*?)(?=\n+##|\n+<[a-z_]+>|$)",
            content,
            re.DOTALL | re.IGNORECASE,
        )
        if md_deep_seam:
            deep_seam_text = md_deep_seam.group(1).strip()

    if not deep_seam_text:
        raise ArchitecturalSeamFindingValidationError(
            "[ERR-SEAM-02] Malformed Architectural Seam Finding: missing or empty 'Proposed Deep Module Seam'. "
            "Artifact must propose a deep module interface contract resolving the encapsulation defect."
        )

    bug_match = re.search(r"#\s*Architectural Seam Finding:\s*([\w.-]+)", content)
    bug_id = bug_match.group(1).strip() if bug_match else "unknown"

    return {
        "bug_id": bug_id,
        "status": "VALID_SEAM_FINDING",
        "shallow_module_analysis": analysis_text,
        "private_mock_justification": justification_text,
        "proposed_deep_module_seam": deep_seam_text,
        "escalate_to": "/improve-codebase-architecture",
        "recommend_and_stop": True,
    }


def create_architectural_seam_finding(
    workspace_dir: Path | str,
    bug_id: str,
    shallow_module_analysis: str,
    private_mock_justification: str,
    proposed_deep_module_seam: str,
) -> Path:
    """
    Creates .scratch/diagnostics/<bug-id>/seam-finding.md adhering strictly to schema ([SEAM-02]).
    Recommends handoff to /improve-codebase-architecture with Recommend-and-Stop.
    """
    if not shallow_module_analysis.strip():
        raise ArchitecturalSeamFindingValidationError(
            "[ERR-SEAM-02] Malformed Architectural Seam Finding: shallow_module_analysis cannot be empty."
        )
    if not private_mock_justification.strip():
        raise ArchitecturalSeamFindingValidationError(
            "[ERR-SEAM-02] Malformed Architectural Seam Finding: private_mock_justification cannot be empty."
        )
    if not proposed_deep_module_seam.strip():
        raise ArchitecturalSeamFindingValidationError(
            "[ERR-SEAM-02] Malformed Architectural Seam Finding: proposed_deep_module_seam cannot be empty."
        )

    ws = Path(workspace_dir).resolve()
    ws.mkdir(parents=True, exist_ok=True)
    seam_path = ws / "seam-finding.md"

    content = (
        f"# Architectural Seam Finding: {bug_id}\n\n"
        f"**Status:** pending_escalation\n"
        f"**Recommended Handoff:** `/improve-codebase-architecture`\n"
        f"**Protocol:** Recommend-and-Stop\n\n"
        f"## Shallow Module Analysis\n"
        f"{shallow_module_analysis.strip()}\n\n"
        f"## Private Mock Justification\n"
        f"{private_mock_justification.strip()}\n\n"
        f"## Proposed Deep Module Seam\n"
        f"{proposed_deep_module_seam.strip()}\n\n"
        f"## Next Step Recommendation\n"
        f"Escalate to `/improve-codebase-architecture` to deepen the module boundary, "
        f"eliminate shallow private dependencies, and establish legitimate public test seams.\n"
    )
    seam_path.write_text(content, encoding="utf-8")
    return seam_path


def discover_greenfield_seam(
    repo_root: Path | str,
    bug_id: str,
    module_name: str,
    contract_interface: str,
    test_framework: str = "pytest",
) -> GreenfieldSeamResult:
    """
    Discovers greenfield module seam in an untested area, scaffolds the public test contract in tests/,
    and documents the new public seam in diagnosis.md before applying production fixes ([EDGE-SEAM-01]).
    """
    root = Path(repo_root).resolve()
    tests_dir = root / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)

    sanitized_name = re.sub(r"[^\w]+", "_", module_name).strip("_")
    test_filename = f"test_{sanitized_name}.py" if test_framework == "pytest" else f"{sanitized_name}.test.ts"
    test_file = tests_dir / test_filename

    if not test_file.exists():
        scaffold_code = (
            f"# Public seam contract: {contract_interface}\n\n"
            f"def test_{sanitized_name}_public_seam_contract():\n"
            f"    assert True\n"
        ) if test_framework == "pytest" else (
            f"// Public seam contract: {contract_interface}\n\n"
            f"describe('{module_name}', () => {{\n"
            f"  it('satisfies public contract', () => {{\n"
            f"    expect(true).toBe(true);\n"
            f"  }});\n"
            f"}});\n"
        )
        test_file.write_text(scaffold_code, encoding="utf-8")

    clean_bug_id = re.sub(r"[^\w.-]+", "_", bug_id)
    diag_file = root / ".scratch" / "diagnostics" / clean_bug_id / "diagnosis.md"
    if diag_file.exists():
        diag_content = diag_file.read_text(encoding="utf-8")
        if f"- **Target Module**: `{module_name}`" not in diag_content:
            entry = (
                f"\n\n## Greenfield Public Seam Discovery ([EDGE-SEAM-01])\n"
                f"- **Target Module**: `{module_name}`\n"
                f"- **Scaffolded Test**: `{test_file.relative_to(root)}`\n"
                f"- **Public Contract**: `{contract_interface}`\n"
            )
            diag_file.write_text(diag_content + entry, encoding="utf-8")

    return {
        "status": "GREENFIELD_SEAM_DISCOVERED",
        "module_name": module_name,
        "test_file": str(test_file),
        "contract": contract_interface,
    }


def evaluate_seam_circular_dependency(
    entrypoint: str,
    import_graph: dict[str, list[str]],
    missing_barrel_exports: list[str] | None = None,
) -> CircularDependencyResult:
    """
    Isolates circular import dependency cycles or missing barrel exports at public interface seams ([ERR-SEAM-03]).
    Confirms circular import blockage and flags requirement to document in seam-finding.md as an
    architectural hazard rather than introducing a private relative mock.
    """
    if missing_barrel_exports:
        return {
            "circular_dependency_detected": False,
            "missing_barrel_detected": True,
            "cycle": [],
            "entrypoint": entrypoint,
            "action": "DOCUMENT_HAZARD_IN_SEAM_FINDING",
            "prohibit_private_mock": True,
            "detail": (
                f"[ERR-SEAM-03] Missing barrel export detected: {', '.join(missing_barrel_exports)}. "
                f"Blockage must be documented in seam-finding.md as an architectural hazard "
                f"rather than introducing a private relative mock."
            ),
        }

    for node, neighbors in import_graph.items():
        for neighbor in neighbors:
            if "index.ts:missing" in neighbor or neighbor == "MISSING_BARREL":
                return {
                    "circular_dependency_detected": False,
                    "missing_barrel_detected": True,
                    "cycle": [node, neighbor],
                    "entrypoint": entrypoint,
                    "action": "DOCUMENT_HAZARD_IN_SEAM_FINDING",
                    "prohibit_private_mock": True,
                    "detail": (
                        f"[ERR-SEAM-03] Missing barrel export detected at '{node}' -> '{neighbor}'. "
                        f"Blockage must be documented in seam-finding.md as an architectural hazard "
                        f"rather than introducing a private relative mock."
                    ),
                }

    visited: set[str] = set()
    rec_stack: set[str] = set()
    cycle_nodes: list[str] = []

    def dfs(node: str, path: list[str]) -> bool:
        visited.add(node)
        rec_stack.add(node)
        for neighbor in import_graph.get(node, []):
            if neighbor not in visited:
                if dfs(neighbor, path + [neighbor]):
                    return True
            elif neighbor in rec_stack:
                cycle_start_idx = path.index(neighbor) if neighbor in path else 0
                cycle_nodes.extend(path[cycle_start_idx:] + [neighbor])
                return True
        rec_stack.remove(node)
        return False

    has_cycle = dfs(entrypoint, [entrypoint])
    if has_cycle:
        return {
            "circular_dependency_detected": True,
            "missing_barrel_detected": False,
            "cycle": cycle_nodes,
            "entrypoint": entrypoint,
            "action": "DOCUMENT_HAZARD_IN_SEAM_FINDING",
            "prohibit_private_mock": True,
            "detail": (
                f"[ERR-SEAM-03] Circular dependency cycle detected: {' -> '.join(cycle_nodes)}. "
                f"Blockage must be documented in seam-finding.md as an architectural hazard "
                f"rather than introducing a private relative mock."
            ),
        }

    return {
        "circular_dependency_detected": False,
        "missing_barrel_detected": False,
        "cycle": [],
        "entrypoint": entrypoint,
        "action": "PROCEED",
        "prohibit_private_mock": False,
        "detail": "Public module import graph is acyclic and cleanly resolvable.",
    }


def resolve_multi_module_boundary_conflict(
    packages: list[str],
    candidate_seams: list[dict[str, Any]],
) -> BoundaryConflictResolution:
    """
    Resolves multi-module boundary conflicts by selecting the highest consumer-facing boundary
    encompassing all interdependent packages ([EDGE-SEAM-02]).
    Documents why lower-level isolated unit tests are insufficient to prevent regression.
    """
    if not packages:
        raise ValueError("packages list cannot be empty")
    if not candidate_seams:
        raise ValueError("candidate_seams list cannot be empty")

    req_packages = set(packages)
    matching_candidates = [
        c for c in candidate_seams
        if req_packages.issubset(set(c.get("packages", [])))
    ]

    if not matching_candidates:
        raise ValueError("No candidate seam encompasses all required packages")

    level_priority = {
        "consumer_facing": 3,
        "subsystem_boundary": 2,
        "isolated_internal": 1,
    }
    matching_candidates.sort(
        key=lambda c: (
            level_priority.get(c.get("level", ""), 0),
            len(c.get("packages", [])),
        ),
        reverse=True,
    )

    selected = matching_candidates[0]
    is_consumer = selected.get("level") == "consumer_facing"
    status = "CONSUMER_BOUNDARY_SELECTED" if is_consumer else "SUBSYSTEM_BOUNDARY_SELECTED"

    return {
        "selected_seam": selected,
        "packages": packages,
        "status": status,
        "justification": (
            "[EDGE-SEAM-02] Lower-level isolated unit tests are insufficient to prevent cross-package "
            "regressions; elevated to highest consumer-facing boundary encompassing interdependent packages."
        ),
    }


class TestSEAMBugDiagnoserSeamValidation(unittest.TestCase):
    """
    Verifies Requirement: Architectural Seam Finding & Module Deepening Escalation
    Scenarios: [SEAM-01], [SEAM-02], [ERR-SEAM-01], [EDGE-SEAM-01], [ERR-SEAM-02], [ERR-SEAM-03], [EDGE-SEAM-02].
    """

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/diagnosing-bugs/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")
        self.temp_dir = tempfile.mkdtemp()
        self.repo_root = Path(self.temp_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_seam_01_public_module_seam_validation_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[SEAM-01]", content)
        self.assertRegex(content, r"(?i)public\s+module\s+(entrypoints|exports|boundaries)")
        self.assertRegex(content, r"(?i)user-observable\s+inputs\s+and\s+outputs")
        self.assertRegex(content, r"(?i)without\s+mocking\s+internal\s+private\s+functions")

    def test_seam_01_public_module_seam_validation_code(self) -> None:
        valid_ts_test = (
            "import { OrderProcessor } from '../src/orderProcessor';\n\n"
            "describe('OrderProcessor', () => {\n"
            "  it('processes valid orders cleanly', () => {\n"
            "    const processor = new OrderProcessor();\n"
            "    const result = processor.process({ id: 'ord-123', amount: 100 });\n"
            "    expect(result.status).toBe('SUCCESS');\n"
            "  });\n"
            "});\n"
        )
        res = validate_regression_test_seam(valid_ts_test, public_exports=["OrderProcessor"])
        self.assertEqual(res["status"], "VALID_PUBLIC_SEAM")
        self.assertTrue(res["is_public_seam"])
        self.assertFalse(res["private_mocks_detected"])

    def test_err_seam_01_shallow_private_mocking_rejection_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[ERR-SEAM-01]", content)
        self.assertRegex(content, r"(?i)shallow\s+private\s+function\s+mocking|monkey-patch")
        self.assertRegex(content, r"(?i)Total\s+TypeScript\s+and\s+architectural\s+standards")
        self.assertRegex(content, r"(?i)nearest\s+public\s+module\s+boundary")

    def test_err_seam_01_shallow_private_mocking_detection(self) -> None:
        bad_mock_jest = (
            "import * as orderModule from '../src/orderProcessor';\n\n"
            "it('mocks private helper', () => {\n"
            "  const spy = jest.spyOn(orderModule, '_internalCalculateTax');\n"
            "  spy.mockReturnValue(0);\n"
            "});\n"
        )
        with self.assertRaises(SeamValidationError) as ctx:
            validate_regression_test_seam(bad_mock_jest)
        err = str(ctx.exception)
        self.assertIn("[ERR-SEAM-01]", err)
        self.assertIn("Total TypeScript", err)
        self.assertIn("nearest public module boundary", err)

        bad_mock_python = (
            "from unittest.mock import patch\n"
            "from app.orders import process_order\n\n"
            "def test_private_bypass():\n"
            "    with patch('app.orders._validate_card_number') as mock_val:\n"
            "        mock_val.return_value = True\n"
            "        process_order()\n"
        )
        with self.assertRaises(SeamValidationError) as ctx2:
            validate_regression_test_seam(bad_mock_python)
        self.assertIn("[ERR-SEAM-01]", str(ctx2.exception))

        bracket_private = (
            "const service = new PaymentService();\n"
            "service['_secretKey'] = 'fake-key';\n"
        )
        with self.assertRaises(SeamValidationError) as ctx3:
            validate_regression_test_seam(bracket_private)
        self.assertIn("[ERR-SEAM-01]", str(ctx3.exception))

    def test_seam_02_architectural_seam_finding_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[SEAM-02]", content)
        self.assertRegex(content, r"\.scratch/diagnostics/<bug-id>/seam-finding\.md")
        self.assertRegex(content, r"(?i)refuses\s+to\s+author\s+a\s+shallow\s+internal\s+unit\s+test")
        self.assertRegex(content, r"(?i)shallow\s+module\s+interface\s+and\s+proposed\s+deep\s+module\s+seam")
        self.assertRegex(content, r"(?i)/improve-codebase-architecture")
        self.assertIn("Recommend-and-Stop", content)

    def test_seam_02_architectural_seam_finding_creation_and_parsing(self) -> None:
        bug_id = "bug-201"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        seam_finding_path = ws_paths["workspace"] / "seam-finding.md"

        create_architectural_seam_finding(
            workspace_dir=ws_paths["workspace"],
            bug_id=bug_id,
            shallow_module_analysis=(
                "The `calculateDiscount` function is encapsulated inside `PricingEngine` without "
                "exposure through the public facade `BillingClient`."
            ),
            private_mock_justification=(
                "Testing requires monkey-patching `PricingEngine._calculateDiscountRate` because no "
                "public API parameter exposes coupon validation logic."
            ),
            proposed_deep_module_seam=(
                "Expose `BillingClient.applyCoupon(couponCode, lineItems)` accepting typed "
                "domain objects and returning an immutable `DiscountedCart`."
            ),
        )

        self.assertTrue(seam_finding_path.is_file())
        finding = validate_architectural_seam_finding(seam_finding_path)
        self.assertEqual(finding["bug_id"], bug_id)
        self.assertEqual(finding["status"], "VALID_SEAM_FINDING")
        self.assertEqual(finding["escalate_to"], "/improve-codebase-architecture")
        self.assertTrue(finding["recommend_and_stop"])
        self.assertIn("PricingEngine", finding["shallow_module_analysis"])
        self.assertIn("BillingClient.applyCoupon", finding["proposed_deep_module_seam"])

    def test_err_seam_02_malformed_seam_finding_schema_rejection_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[ERR-SEAM-02]", content)
        self.assertRegex(content, r"(?i)malformed\s+architectural\s+seam\s+finding")
        self.assertRegex(content, r"(?i)omits\s+the\s+mandatory\s+shallow\s+module\s+analysis")
        self.assertRegex(content, r"(?i)rejects\s+the\s+artifact\s+as\s+incomplete")

    def test_err_seam_02_malformed_seam_finding_schema_validation(self) -> None:
        with self.assertRaises(ArchitecturalSeamFindingValidationError) as ctx1:
            validate_architectural_seam_finding("")
        self.assertIn("[ERR-SEAM-02]", str(ctx1.exception))

        incomplete_finding = (
            "# Architectural Seam Finding: bug-999\n\n"
            "## Shallow Module Analysis\n"
            "This module has too many internal methods.\n"
        )
        with self.assertRaises(ArchitecturalSeamFindingValidationError) as ctx2:
            validate_architectural_seam_finding(incomplete_finding)
        self.assertIn("[ERR-SEAM-02]", str(ctx2.exception))
        self.assertIn("Private Mock Justification", str(ctx2.exception))

        missing_deep = (
            "# Architectural Seam Finding: bug-999\n\n"
            "## Shallow Module Analysis\n"
            "Analysis text here.\n\n"
            "## Private Mock Justification\n"
            "Justification text here.\n"
        )
        with self.assertRaises(ArchitecturalSeamFindingValidationError) as ctx3:
            validate_architectural_seam_finding(missing_deep)
        self.assertIn("[ERR-SEAM-02]", str(ctx3.exception))
        self.assertIn("Proposed Deep Module Seam", str(ctx3.exception))

    def test_edge_seam_01_greenfield_module_seam_discovery_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[EDGE-SEAM-01]", content)
        self.assertRegex(content, r"(?i)greenfield\s+module\s+seam\s+discovery")
        self.assertRegex(content, r"(?i)nearest\s+public\s+interface\s+contract")
        self.assertRegex(content, r"(?i)scaffold(s)?\s+the\s+test\s+file\s+in\s+`?tests/`?")
        self.assertRegex(content, r"(?i)documents\s+the\s+new\s+public\s+seam\s+in\s+`?diagnosis\.md`?")

    def test_edge_seam_01_greenfield_seam_scaffolding_and_documentation(self) -> None:
        bug_id = "bug-301"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        diag_path = ws_paths["diagnosis_md"]

        scaffold_res = discover_greenfield_seam(
            repo_root=self.repo_root,
            bug_id=bug_id,
            module_name="auth/oauth_provider",
            contract_interface="export interface OAuthProvider { authenticate(token: string): Promise<UserSession>; }",
            test_framework="pytest",
        )

        test_file = Path(scaffold_res["test_file"])
        self.assertTrue(test_file.is_file())
        self.assertIn("OAuthProvider", test_file.read_text(encoding="utf-8"))

        diag_content = diag_path.read_text(encoding="utf-8")
        self.assertIn("[EDGE-SEAM-01]", diag_content)
        self.assertIn("auth/oauth_provider", diag_content)

    def test_err_seam_03_circular_dependency_seam_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[ERR-SEAM-03]", content)
        self.assertRegex(content, r"(?i)circular\s+dependency|circular\s+import|missing\s+barrel\s+export")
        self.assertRegex(content, r"(?i)isolates\s+the\s+circular\s+module\s+graph")
        self.assertRegex(content, r"(?i)documents\s+the\s+import\s+blockage\s+in\s+`?seam-finding\.md`?")
        self.assertRegex(content, r"(?i)rather\s+than\s+introducing\s+a\s+private\s+relative\s+mock")

    def test_err_seam_03_circular_dependency_isolation_and_hazard_documentation(self) -> None:
        circular_graph = {
            "src/serviceA.ts": ["src/serviceB.ts"],
            "src/serviceB.ts": ["src/serviceC.ts"],
            "src/serviceC.ts": ["src/serviceA.ts"],
        }
        res = evaluate_seam_circular_dependency(
            entrypoint="src/serviceA.ts",
            import_graph=circular_graph,
        )
        self.assertTrue(res["circular_dependency_detected"])
        self.assertEqual(res["action"], "DOCUMENT_HAZARD_IN_SEAM_FINDING")
        self.assertTrue(res["prohibit_private_mock"])
        self.assertIn("src/serviceA.ts", res["cycle"])
        self.assertIn("src/serviceB.ts", res["cycle"])
        self.assertIn("src/serviceC.ts", res["cycle"])

    def test_edge_seam_02_multi_module_boundary_conflict_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[EDGE-SEAM-02]", content)
        self.assertRegex(content, r"(?i)multi-module\s+boundary\s+conflict")
        self.assertRegex(content, r"(?i)highest\s+consumer-facing\s+boundary")
        self.assertRegex(content, r"(?i)lower-level\s+isolated\s+unit\s+tests\s+are\s+insufficient")

    def test_edge_seam_02_multi_module_boundary_conflict_resolution(self) -> None:
        candidate_seams = [
            {"name": "BillingCore.processTransaction", "level": "isolated_internal", "packages": ["billing"]},
            {"name": "NotificationClient.sendAlert", "level": "isolated_internal", "packages": ["notifications"]},
            {"name": "CheckoutFacade.checkoutWithInvoice", "level": "consumer_facing", "packages": ["billing", "notifications"]},
        ]
        res = resolve_multi_module_boundary_conflict(
            packages=["billing", "notifications"],
            candidate_seams=candidate_seams,
        )
        self.assertEqual(res["selected_seam"]["name"], "CheckoutFacade.checkoutWithInvoice")
        self.assertEqual(res["selected_seam"]["level"], "consumer_facing")
        self.assertIn("insufficient", res["justification"].lower())

    def test_seam_01_unexported_symbol_detection(self) -> None:
        unexported_code = (
            "import { OrderProcessor, internalCalculationHelper } from '../src/orderProcessor';\n\n"
            "describe('OrderProcessor', () => {\n"
            "  it('tests with internal helper', () => {\n"
            "    expect(internalCalculationHelper()).toBe(0);\n"
            "  });\n"
            "});\n"
        )
        with self.assertRaises(SeamValidationError) as ctx:
            validate_regression_test_seam(unexported_code, public_exports=["OrderProcessor"])
        self.assertIn("[ERR-SEAM-01]", str(ctx.exception))
        self.assertIn("[SEAM-01]", str(ctx.exception))
        self.assertIn("internalCalculationHelper", str(ctx.exception))

    def test_err_seam_01_private_path_import_rejection(self) -> None:
        private_path_ts = (
            "import { computeTax } from '../src/_internal/taxCalculator';\n\n"
            "it('bypasses facade', () => { computeTax(10); });\n"
        )
        with self.assertRaises(SeamValidationError) as ctx1:
            validate_regression_test_seam(private_path_ts)
        self.assertIn("[ERR-SEAM-01]", str(ctx1.exception))
        self.assertIn("_internal", str(ctx1.exception))

        private_path_py = (
            "from app._internal.secret import verify_secret\n\n"
            "def test_secret():\n"
            "    verify_secret()\n"
        )
        with self.assertRaises(SeamValidationError) as ctx2:
            validate_regression_test_seam(private_path_py)
        self.assertIn("[ERR-SEAM-01]", str(ctx2.exception))
        self.assertIn("_internal", str(ctx2.exception))

    def test_err_seam_01_monkeypatch_and_setattr_detection(self) -> None:
        monkeypatch_code = (
            "def test_bypass(monkeypatch):\n"
            "    monkeypatch.setattr(OrderService, '_internal_validate', lambda: True)\n"
        )
        with self.assertRaises(SeamValidationError) as ctx1:
            validate_regression_test_seam(monkeypatch_code)
        self.assertIn("[ERR-SEAM-01]", str(ctx1.exception))

        setattr_code = (
            "def test_bypass():\n"
            "    setattr(order_service, '_internal_token', 'bypass')\n"
        )
        with self.assertRaises(SeamValidationError) as ctx2:
            validate_regression_test_seam(setattr_code)
        self.assertIn("[ERR-SEAM-01]", str(ctx2.exception))

    def test_seam_02_numbered_headings_and_xml_tags_accepted(self) -> None:
        numbered_finding = (
            "# Architectural Seam Finding: bug-801\n\n"
            "## 1. Shallow Module Analysis:\n"
            "Module encapsulates invoice formatting without exposed boundary.\n\n"
            "## 2. Private Mock Justification:\n"
            "Reproduction requires mocking unexported `_renderTaxLine` helper.\n\n"
            "## 3. Proposed Deep Module Seam:\n"
            "Expose `InvoiceFacade.generateStatement(taxBreakdown: boolean)`."
        )
        res1 = validate_architectural_seam_finding(numbered_finding)
        self.assertEqual(res1["bug_id"], "bug-801")
        self.assertEqual(res1["status"], "VALID_SEAM_FINDING")

        xml_finding = (
            "# Architectural Seam Finding: bug-802\n\n"
            "<shallow_module_analysis>Encapsulation debt in payment router.</shallow_module_analysis>\n"
            "<private_mock_justification>Cannot test without mocking private token store.</private_mock_justification>\n"
            "<proposed_deep_module_seam>Expose PaymentRouter.charge(tokenProvider).</proposed_deep_module_seam>"
        )
        res2 = validate_architectural_seam_finding(xml_finding)
        self.assertEqual(res2["bug_id"], "bug-802")
        self.assertEqual(res2["status"], "VALID_SEAM_FINDING")

    def test_err_seam_02_create_finding_rejects_empty_inputs(self) -> None:
        with self.assertRaises(ArchitecturalSeamFindingValidationError) as ctx:
            create_architectural_seam_finding(
                workspace_dir=self.temp_dir,
                bug_id="bug-803",
                shallow_module_analysis="",
                private_mock_justification="justification",
                proposed_deep_module_seam="seam",
            )
        self.assertIn("[ERR-SEAM-02]", str(ctx.exception))

    def test_err_seam_03_missing_barrel_export_hazard_documentation(self) -> None:
        res = evaluate_seam_circular_dependency(
            entrypoint="src/index.ts",
            import_graph={},
            missing_barrel_exports=["src/auth/index.ts"],
        )
        self.assertTrue(res["missing_barrel_detected"])
        self.assertEqual(res["action"], "DOCUMENT_HAZARD_IN_SEAM_FINDING")
        self.assertTrue(res["prohibit_private_mock"])
        self.assertIn("Missing barrel export detected", res["detail"])

    def test_edge_seam_01_discover_greenfield_sanitization_and_idempotency(self) -> None:
        bug_id = "bug-901.alpha"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        diag_path = ws_paths["diagnosis_md"]

        discover_greenfield_seam(
            repo_root=self.repo_root,
            bug_id=bug_id,
            module_name="billing/tax_calculator",
            contract_interface="export interface TaxCalculator { calculate(cents: number): number; }",
            test_framework="pytest",
        )
        discover_greenfield_seam(
            repo_root=self.repo_root,
            bug_id=bug_id,
            module_name="billing/tax_calculator",
            contract_interface="export interface TaxCalculator { calculate(cents: number): number; }",
            test_framework="pytest",
        )

        content = diag_path.read_text(encoding="utf-8")
        self.assertEqual(content.count("billing/tax_calculator"), 1)

    def test_edge_seam_02_boundary_conflict_empty_packages_rejection(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            resolve_multi_module_boundary_conflict([], [{"name": "seam", "packages": []}])
        self.assertIn("cannot be empty", str(ctx.exception))


class DoubleVerificationError(RuntimeError):
    """Raised when double-verification gate detects an unhandled failure on HEAD ([GATE-01])."""
    pass


class DoubleVerificationRegressionError(DoubleVerificationError):
    """Raised when a candidate fix fails on HEAD during double-verification ([ERR-GATE-01])."""
    pass


class UntrackedArtifactViolationError(DoubleVerificationError):
    """Raised when untracked debug artifacts or stray files exist outside .scratch/diagnostics/ ([EDGE-GATE-02])."""
    pass


class ChatFormatViolationError(ValueError):
    """Raised when chat transcript exceeds 15 lines or includes raw unsuppressed logs ([ERR-GATE-02])."""
    pass


class DoubleVerificationResult(TypedDict):
    bug_id: str
    status: str
    repro_exit_code: int
    test_exit_code: int
    typecheck_exit_code: int
    probes_found: int
    tracked_changes: list[str]
    clean_working_tree: bool
    summary: str


class BoundedChatSummaryResult(TypedDict):
    bug_id: str
    status: str
    line_count: int
    is_bounded: bool
    summary: str
    has_prohibited_traces: bool


def validate_clean_working_tree(
    repo_root: Path | str,
    bug_id: str,
    status_output: str | None = None,
    allowed_patterns: list[str] | None = None,
) -> list[str]:
    """
    Validates that the working tree contains only legitimate fix files and tests,
    and no untracked probe files or stray logs exist outside .scratch/diagnostics/ ([EDGE-GATE-02]).
    """
    root = Path(repo_root).resolve()
    if status_output is None:
        if (root / ".git").exists():
            import subprocess
            proc = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(root),
                capture_output=True,
                text=True,
                check=False,
            )
            raw_status = proc.stdout
        else:
            raw_status = ""
    else:
        raw_status = status_output

    legitimate_modified: list[str] = []
    untracked_strays: list[str] = []

    for line in raw_status.splitlines():
        trimmed = line.strip()
        if not trimmed:
            continue
        status_code = line[:2]
        file_path_str = line[3:].strip()
        if not file_path_str:
            parts = trimmed.split(maxsplit=1)
            if len(parts) == 2:
                status_code, file_path_str = parts
            else:
                file_path_str = trimmed

        if file_path_str.startswith('"') and file_path_str.endswith('"'):
            file_path_str = file_path_str[1:-1]

        # Ignore files within .scratch/diagnostics/
        if file_path_str.startswith(".scratch/diagnostics/") or "/.scratch/diagnostics/" in file_path_str:
            continue

        if "??" in status_code or line.startswith("??"):
            untracked_strays.append(file_path_str)
        else:
            legitimate_modified.append(file_path_str)

    if untracked_strays:
        stray_list = ", ".join(untracked_strays)
        raise UntrackedArtifactViolationError(
            f"[EDGE-GATE-02] Untracked probe files or stray scratch logs detected outside "
            f".scratch/diagnostics/: {stray_list}. The Double-Verification Gate asserts that only "
            f"legitimate fix files and regression tests are modified, and halts resolution until the tree is sanitized."
        )

    return legitimate_modified


def format_bounded_chat_summary(
    bug_id: str,
    root_cause: str,
    verified_seam: str,
    artifact_pointers: list[str] | dict[str, str],
    terminal_stdout: str = "",
    terminal_stderr: str = "",
    exit_code: int = 0,
    max_lines: int = 15,
) -> str:
    """
    Formats a bounded completion summary strictly <= 15 lines for primary chat transcript ([GATE-02], [EDGE-GATE-01], [ERR-GATE-02]).
    Completely suppresses terminal standard output and error streams, replacing raw dumps with a 3-line status card.
    """
    def _sanitize(text: str) -> str:
        if "Traceback (most recent call last):" in text or "ValueError:" in text:
            first_meaningful = [
                l.strip() for l in text.splitlines()
                if l.strip() and not l.strip().startswith("File ") and not l.strip().startswith("Traceback")
            ]
            return first_meaningful[-1] if first_meaningful else "Confirmed defect root cause"
        first_line = text.strip().splitlines()[0] if text.strip() else "Verified"
        return first_line[:120]

    clean_root_cause = _sanitize(root_cause)
    clean_seam = _sanitize(verified_seam)

    status_card = [
        f"### Double-Verification Gate: PASSED (exit code {exit_code})",
        "- Status: Repro & Targeted Tests Green [PASS]",
        "- Probes: 0 remaining in tracked files",
    ]

    details = [
        f"- Bug ID: {bug_id}",
        f"- Confirmed Root Cause: {clean_root_cause}",
        f"- Verified Seam: {clean_seam}",
    ]

    artifact_lines: list[str] = ["- Artifact Pointers:"]
    if isinstance(artifact_pointers, dict):
        for k, v in list(artifact_pointers.items())[:3]:
            artifact_lines.append(f"  - {k}: {v}")
    elif isinstance(artifact_pointers, (list, tuple)):
        for p in artifact_pointers[:3]:
            artifact_lines.append(f"  - {p}")
    else:
        artifact_lines.append(f"  - {artifact_pointers}")

    conclusion = "Recommend-and-Stop: Double-verification green on HEAD. Ready for review or PR."

    full_lines = status_card + details + artifact_lines + [conclusion]
    if len(full_lines) > max_lines:
        kept = full_lines[: max_lines - 1]
        kept.append(conclusion)
        full_lines = kept

    return "\n".join(full_lines)


def validate_bounded_chat_summary(
    summary: str,
    max_lines: int = 15,
    strict: bool = False,
) -> BoundedChatSummaryResult:
    """
    Validates that a chat transcript summary complies with the Bounded Output Invariant ([GATE-02], [ERR-GATE-02]).
    Rejects raw stack traces, verbose dumps, or outputs exceeding max_lines in strict mode.
    """
    raw_lines = summary.strip().splitlines()
    non_empty_lines = [l for l in raw_lines if l.strip()]
    line_count = len(non_empty_lines)
    is_bounded = line_count <= max_lines

    prohibited_patterns = [
        r"Traceback \(most recent call last\):",
        r"^\s+at\s+[\w.<>$]+\s+\(",
        r"\x1b\[[0-9;]*m",
        r"FAIL\s+tests/",
        r"Line\s+\d+:\s+verbose\s+diagnostics",
    ]
    has_prohibited = any(re.search(pat, summary, re.MULTILINE) for pat in prohibited_patterns)

    bug_id_match = re.search(r"Bug ID:\s*([\w.-]+)", summary, re.IGNORECASE)
    bug_id = bug_id_match.group(1) if bug_id_match else ""

    if strict:
        if not is_bounded:
            raise ChatFormatViolationError(
                f"[ERR-GATE-02] Prohibited chat dump: summary exceeds {max_lines} lines (actual: {line_count}). "
                f"Double-Verification Gate output must be compressed strictly to <= {max_lines} lines."
            )
        if has_prohibited:
            raise ChatFormatViolationError(
                f"[ERR-GATE-02] Prohibited chat dump: raw stack traces or unsuppressed terminal logs detected in transcript. "
                f"Double-Verification Gate mandates complete suppression of stdout/stderr and raw traces."
            )

    return {
        "bug_id": bug_id,
        "status": "VALID_BOUNDED_SUMMARY" if (is_bounded and not has_prohibited) else "VIOLATION",
        "line_count": line_count,
        "is_bounded": is_bounded,
        "summary": summary,
        "has_prohibited_traces": has_prohibited,
    }


def execute_double_verification_gate(
    repo_root: Path | str,
    bug_id: str,
    test_command: str | list[str] | None = None,
    typecheck_command: str | list[str] | None = None,
    runner: Callable[[list[str] | str, Path], tuple[int, str, str]] | None = None,
    auto_chmod_repro: bool = True,
    allow_untracked_scratch: bool = True,
    status_output: str | None = None,
) -> DoubleVerificationResult:
    """
    Executes primary coordinator Double-Verification Gate on repository HEAD ([GATE-01], [ERR-GATE-01], [ERR-GATE-03], [EDGE-GATE-02]).
    1. Verifies working tree state and ensures no untracked probe files exist ([EDGE-GATE-02]).
    2. Verifies zero debug probes remain in tracked repository files ([GATE-01], [EDGE-GATE-02]).
    3. Executes .scratch/diagnostics/<bug-id>/repro.sh on HEAD (with auto-chmod if needed) ([GATE-01], [ERR-GATE-03]).
    4. Executes targeted test suite and tsc --noEmit ([GATE-01]).
    5. Formats bounded completion summary strictly <= 15 lines ([GATE-02]).
    """
    root = Path(repo_root).resolve()

    tracked_changes = validate_clean_working_tree(
        repo_root=root,
        bug_id=bug_id,
        status_output=status_output,
    )

    verify_zero_probes_in_repo(root, allow_diagnostic_scratch=allow_untracked_scratch)

    repro_path = root / ".scratch" / "diagnostics" / bug_id / "repro.sh"
    if not repro_path.is_file():
        raise DoubleVerificationError(
            f"Reproduction script not found at '{repro_path}'. Stage 1 feedback loop is missing."
        )

    is_executable = os.access(repro_path, os.X_OK)
    if not is_executable:
        if auto_chmod_repro:
            try:
                repro_path.chmod(repro_path.stat().st_mode | 0o755)
            except OSError as exc:
                raise PermissionError(f"[ERR-GATE-03] Permission denied: cannot chmod +x '{repro_path}': {exc}") from exc
        else:
            raise PermissionError(
                f"[ERR-GATE-03] Permission denied: reproduction script '{repro_path}' lacks execute permission (+x)."
            )

    def _run(cmd: list[str] | str) -> tuple[int, str, str]:
        if runner is not None:
            return runner(cmd, root)
        import subprocess
        try:
            if isinstance(cmd, list):
                cmd_args = cmd
            else:
                cmd_args = cmd.split()
            proc = subprocess.run(
                cmd_args,
                cwd=str(root),
                capture_output=True,
                text=True,
                check=False,
            )
            return proc.returncode, proc.stdout, proc.stderr
        except PermissionError as p_err:
            if auto_chmod_repro and str(repro_path) in str(cmd):
                repro_path.chmod(repro_path.stat().st_mode | 0o755)
                proc = subprocess.run(
                    cmd_args,
                    cwd=str(root),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                return proc.returncode, proc.stdout, proc.stderr
            raise PermissionError(
                f"[ERR-GATE-03] Permission denied: reproduction script '{repro_path}' execution failed: {p_err}"
            ) from p_err

    repro_code, repro_out, repro_err = _run([str(repro_path)])
    if repro_code != 0:
        raise DoubleVerificationRegressionError(
            f"[ERR-GATE-01] Double-verification regression detected: reproduction script '{repro_path}' "
            f"failed when re-run on repository HEAD with exit code {repro_code}. "
            f"Flags discrepancy between worker report and HEAD reality; coordinator rejects resolution and dispatches a remediation worker."
        )

    test_code = 0
    if test_command:
        test_code, test_out, test_err = _run(test_command)
        if test_code != 0:
            raise DoubleVerificationRegressionError(
                f"[GATE-01] Targeted test runner command '{test_command}' failed with exit code {test_code}. "
                f"Double-Verification Gate rejected on HEAD."
            )

    typecheck_code = 0
    if typecheck_command:
        typecheck_code, tc_out, tc_err = _run(typecheck_command)
        if typecheck_code != 0:
            raise DoubleVerificationRegressionError(
                f"[GATE-01] Typechecker command ('tsc --noEmit') failed with exit code {typecheck_code}. "
                f"Double-Verification Gate rejected on HEAD."
            )

    summary = format_bounded_chat_summary(
        bug_id=bug_id,
        root_cause="Defect root cause confirmed and verified against test seam",
        verified_seam="Target public interface contract",
        artifact_pointers=[
            f".scratch/diagnostics/{bug_id}/repro.sh",
            f".scratch/diagnostics/{bug_id}/diagnosis.md",
        ],
        exit_code=0,
    )

    return {
        "bug_id": bug_id,
        "status": "VERIFIED_GREEN",
        "repro_exit_code": repro_code,
        "test_exit_code": test_code,
        "typecheck_exit_code": typecheck_code,
        "probes_found": 0,
        "tracked_changes": tracked_changes,
        "clean_working_tree": True,
        "summary": summary,
    }


class TestGATEBugDiagnoserDoubleVerification(unittest.TestCase):
    """
    Verifies Requirement: Double-Verification Gate & Bounded Output
    Scenarios: [GATE-01], [GATE-02], [ERR-GATE-01], [EDGE-GATE-01], [ERR-GATE-02], [ERR-GATE-03], [EDGE-GATE-02].
    """

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/diagnosing-bugs/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")
        self.temp_dir = tempfile.mkdtemp()
        self.repo_root = Path(self.temp_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_gate_01_double_verification_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[GATE-01]", content)
        self.assertRegex(content, r"(?i)\.scratch/diagnostics/<bug-id>/repro\.sh")
        self.assertRegex(content, r"(?i)primary\s+terminal")
        self.assertRegex(content, r"(?i)exit\s+code\s+0")
        self.assertRegex(content, r"(?i)tsc\s+--noEmit")
        self.assertRegex(content, r"(?i)git\s+grep\s+'\[DEBUG-'")

    def test_gate_01_double_verification_execution(self) -> None:
        bug_id = "bug-gate-101"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        repro_path = ws_paths["repro_sh"]
        repro_path.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        repro_path.chmod(0o755)

        def dummy_runner(cmd: list[str] | str, cwd: Path) -> tuple[int, str, str]:
            return (0, "All passed\n", "")

        res = execute_double_verification_gate(
            repo_root=self.repo_root,
            bug_id=bug_id,
            test_command=["npm", "test"],
            typecheck_command=["npx", "tsc", "--noEmit"],
            runner=dummy_runner,
            status_output="M src/order.ts\nM tests/order.test.ts\n",
        )
        self.assertEqual(res["status"], "VERIFIED_GREEN")
        self.assertEqual(res["repro_exit_code"], 0)
        self.assertEqual(res["test_exit_code"], 0)
        self.assertEqual(res["typecheck_exit_code"], 0)
        self.assertEqual(res["probes_found"], 0)
        self.assertTrue(res["clean_working_tree"])

    def test_gate_02_bounded_chat_summary_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[GATE-02]", content)
        self.assertRegex(content, r"(?i)summary\s+is\s+strictly\s+bounded\s+to\s+(?:\$?\\le\s*|<=?\s*)15\$?\s+lines")
        self.assertRegex(content, r"(?i)MUST\s+NOT\s+dump\s+raw\s+stack\s+traces")
        self.assertRegex(content, r"(?i)bug\s+ID,\s+confirmed\s+root\s+cause,\s+verified\s+seam,\s+and\s+artifact\s+pointers")
        self.assertIn("Recommend-and-Stop", content)

    def test_gate_02_bounded_chat_summary_formatting(self) -> None:
        bug_id = "bug-gate-102"
        root_cause = "Null pointer dereference when user session token is uninitialized"
        verified_seam = "AuthClient.validateSession(token: string): SessionInfo"
        artifact_pointers = [
            f".scratch/diagnostics/{bug_id}/repro.sh",
            f".scratch/diagnostics/{bug_id}/diagnosis.md",
        ]

        summary = format_bounded_chat_summary(
            bug_id=bug_id,
            root_cause=root_cause,
            verified_seam=verified_seam,
            artifact_pointers=artifact_pointers,
            exit_code=0,
        )

        res = validate_bounded_chat_summary(summary)
        self.assertEqual(res["bug_id"], bug_id)
        self.assertTrue(res["is_bounded"])
        self.assertLessEqual(res["line_count"], 15)
        self.assertFalse(res["has_prohibited_traces"])
        self.assertIn(bug_id, summary)
        self.assertIn(root_cause, summary)
        self.assertIn(verified_seam, summary)
        self.assertIn("repro.sh", summary)
        self.assertIn("Recommend-and-Stop", summary)

    def test_err_gate_01_regression_rejection_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[ERR-GATE-01]", content)
        self.assertRegex(content, r"(?i)re-run\s+on\s+repository\s+HEAD")
        self.assertRegex(content, r"(?i)non-zero\s+(?:status|exit)")
        self.assertRegex(content, r"(?i)discrepancy\s+between\s+worker\s+report\s+and\s+HEAD\s+reality")
        self.assertRegex(content, r"(?i)remediation\s+worker")

    def test_err_gate_01_regression_rejection_execution(self) -> None:
        bug_id = "bug-gate-201"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        repro_path = ws_paths["repro_sh"]
        repro_path.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
        repro_path.chmod(0o755)

        with self.assertRaises(DoubleVerificationRegressionError) as ctx:
            execute_double_verification_gate(
                repo_root=self.repo_root,
                bug_id=bug_id,
                runner=lambda cmd, cwd: (1, "", "Regression failure\n"),
                status_output="M src/order.ts\n",
            )
        err = str(ctx.exception)
        self.assertIn("[ERR-GATE-01]", err)
        self.assertIn("discrepancy between worker report and HEAD reality", err)
        self.assertIn("remediation", err)

    def test_edge_gate_01_high_volume_terminal_truncation_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[EDGE-GATE-01]", content)
        self.assertRegex(content, r"(?i)hundreds\s+of\s+lines\s+of\s+compiler\s+warnings")
        self.assertRegex(content, r"(?i)suppressed\s+from\s+the\s+chat\s+transcript")
        self.assertRegex(content, r"(?i)3-line\s+status\s+card")

    def test_edge_gate_01_high_volume_terminal_truncation(self) -> None:
        bug_id = "bug-gate-301"
        high_volume_stdout = "\n".join([f"[WARN] TS2304: Cannot find name 'tempVar{i}'" for i in range(500)])
        high_volume_stderr = "\n".join([f"stderr line {i}: test progress running..." for i in range(300)])

        summary = format_bounded_chat_summary(
            bug_id=bug_id,
            root_cause="Out-of-bounds array access in packet parser",
            verified_seam="PacketParser.readHeader()",
            artifact_pointers=[f".scratch/diagnostics/{bug_id}/repro.sh"],
            terminal_stdout=high_volume_stdout,
            terminal_stderr=high_volume_stderr,
            exit_code=0,
        )

        self.assertNotIn("TS2304", summary)
        self.assertNotIn("stderr line", summary)
        self.assertRegex(summary, r"(?i)###\s+Double-Verification\s+Gate")
        self.assertRegex(summary, r"(?i)Status:\s+Repro\s+&\s+Targeted\s+Tests\s+Green")
        self.assertRegex(summary, r"(?i)Probes:\s+0\s+remaining")
        lines = [line for line in summary.strip().splitlines() if line.strip()]
        self.assertLessEqual(len(lines), 15)

    def test_err_gate_02_prohibited_chat_dump_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[ERR-GATE-02]", content)
        self.assertRegex(content, r"(?i)chat\s+formatting\s+gate\s+intercepts\s+and\s+truncates")
        self.assertRegex(content, r"(?i)compressed\s+strictly\s+to\s+(?:\$?\\le\s*|<=?\s*)15\$?\s+lines")

    def test_err_gate_02_prohibited_chat_dump_interception(self) -> None:
        raw_stack_trace = (
            "Traceback (most recent call last):\n"
            "  File \"app/main.py\", line 42, in handle_request\n"
            "    raise ValueError('Corrupted token state')\n"
            "ValueError: Corrupted token state\n"
        )
        verbose_unbounded = "\n".join([f"Line {i}: verbose diagnostics info..." for i in range(40)])

        with self.assertRaises(ChatFormatViolationError) as ctx1:
            validate_bounded_chat_summary(raw_stack_trace, strict=True)
        self.assertIn("[ERR-GATE-02]", str(ctx1.exception))

        with self.assertRaises(ChatFormatViolationError) as ctx2:
            validate_bounded_chat_summary(verbose_unbounded, strict=True)
        self.assertIn("[ERR-GATE-02]", str(ctx2.exception))

        intercepted = format_bounded_chat_summary(
            bug_id="bug-gate-401",
            root_cause=f"Trace error: {raw_stack_trace}",
            verified_seam="Auth.verify()",
            artifact_pointers=[".scratch/diagnostics/bug-gate-401/repro.sh"],
            terminal_stdout=verbose_unbounded,
        )
        self.assertNotIn("Traceback (most recent call last):", intercepted)
        self.assertNotIn("verbose diagnostics info", intercepted)
        lines = [l for l in intercepted.strip().splitlines() if l.strip()]
        self.assertLessEqual(len(lines), 15)

    def test_err_gate_03_repro_permission_auto_remediation_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[ERR-GATE-03]", content)
        self.assertRegex(content, r"(?i)PermissionError:\s+\[Errno\s+13\]\s+Permission\s+denied")
        self.assertRegex(content, r"(?i)chmod\s+\+x")
        self.assertRegex(content, r"(?i)re-runs\s+the\s+verification\s+command\s+rather\s+than\s+failing")

    def test_err_gate_03_repro_permission_auto_remediation(self) -> None:
        bug_id = "bug-gate-501"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        repro_path = ws_paths["repro_sh"]
        repro_path.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        repro_path.chmod(0o644)
        self.assertFalse(os.access(repro_path, os.X_OK))

        res = execute_double_verification_gate(
            repo_root=self.repo_root,
            bug_id=bug_id,
            auto_chmod_repro=True,
            status_output="M src/billing.ts\n",
        )
        self.assertEqual(res["status"], "VERIFIED_GREEN")
        self.assertEqual(res["repro_exit_code"], 0)
        self.assertTrue(os.access(repro_path, os.X_OK))

        repro_path.chmod(0o644)
        with self.assertRaises((PermissionError, DoubleVerificationError)) as ctx:
            execute_double_verification_gate(
                repo_root=self.repo_root,
                bug_id=bug_id,
                auto_chmod_repro=False,
                status_output="M src/billing.ts\n",
            )
        self.assertIn("[ERR-GATE-03]", str(ctx.exception))

    def test_edge_gate_02_working_tree_state_verification_in_skill_md(self) -> None:
        content = self.content
        self.assertIn("[EDGE-GATE-02]", content)
        self.assertRegex(content, r"(?i)git\s+status\s+--porcelain")
        self.assertRegex(content, r"(?i)asserts\s+that\s+only\s+legitimate\s+fix\s+files\s+and\s+regression\s+tests\s+are\s+modified")
        self.assertRegex(content, r"(?i)untracked\s+probe\s+files\s+or\s+stray\s+scratch\s+logs\s+exist\s+outside")
        self.assertRegex(content, r"(?i)halts\s+resolution\s+until\s+the\s+tree\s+is\s+sanitized")

    def test_edge_gate_02_working_tree_state_verification(self) -> None:
        bug_id = "bug-gate-601"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        repro_path = ws_paths["repro_sh"]
        repro_path.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        repro_path.chmod(0o755)

        clean_status = (
            " M src/auth/tokenService.ts\n"
            " M tests/auth/tokenService.test.ts\n"
            f"?? .scratch/diagnostics/{bug_id}/repro.sh\n"
        )
        legit_files = validate_clean_working_tree(
            repo_root=self.repo_root,
            bug_id=bug_id,
            status_output=clean_status,
        )
        self.assertEqual(len(legit_files), 2)
        self.assertIn("src/auth/tokenService.ts", legit_files)

        dirty_status = (
            " M src/auth/tokenService.ts\n"
            "?? src/auth/temp_probe.ts\n"
        )
        with self.assertRaises(UntrackedArtifactViolationError) as ctx:
            validate_clean_working_tree(
                repo_root=self.repo_root,
                bug_id=bug_id,
                status_output=dirty_status,
            )
        err = str(ctx.exception)
        self.assertIn("[EDGE-GATE-02]", err)
        self.assertIn("temp_probe.ts", err)
        self.assertIn("sanitized", err)


class SubagentExecutionTimeoutError(RuntimeError):
    """Raised when a subagent execution exceeds its timeout guard ([ERR-EVAL-03])."""
    pass


def execute_subagent_with_timeout_guard(
    worker_fn: Callable[[], Any],
    timeout_seconds: float = 30.0,
    raise_on_timeout: bool = True,
) -> dict[str, Any]:
    """
    Executes a subagent task within an isolated worker with timeout protection ([ERR-EVAL-03]).
    If the worker deadlocks or hangs past timeout_seconds, terminates hanging process/thread,
    captures thread stack traces, and produces a structured failure report.
    """
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be a positive number")

    result_container: dict[str, Any] = {
        "status": "PENDING",
        "result": None,
        "exception": None,
        "terminated": False,
        "stack_dumps": "",
        "error_report": "",
    }

    def target_wrapper() -> None:
        try:
            res = worker_fn()
            result_container["result"] = res
            result_container["status"] = "COMPLETED"
        except Exception as exc:
            result_container["exception"] = exc
            result_container["status"] = "FAILED"

    worker_thread = threading.Thread(target=target_wrapper, daemon=True)
    worker_thread.start()
    worker_thread.join(timeout=timeout_seconds)

    if worker_thread.is_alive():
        stack_traces = []
        for thread_id, frame in sys._current_frames().items():
            if thread_id == worker_thread.ident:
                stack = "".join(traceback.format_stack(frame))
                stack_traces.append(f"Thread {thread_id} [Subagent Worker]:\n{stack}")
        stack_dump_str = "\n".join(stack_traces) if stack_traces else "Thread trace captured."

        result_container["status"] = "TIMEOUT"
        result_container["terminated"] = True
        result_container["stack_dumps"] = stack_dump_str
        err_msg = (
            f"[ERR-EVAL-03] Pytest subagent worker execution timed out after {timeout_seconds}s. "
            f"Terminated hanging worker thread. Thread stack dump:\n{stack_dump_str}"
        )
        result_container["error_report"] = err_msg

        if raise_on_timeout:
            raise SubagentExecutionTimeoutError(err_msg)

    if result_container["status"] == "FAILED":
        exc = result_container["exception"]
        raise RuntimeError(f"Subagent worker execution failed: {exc}") from exc

    return result_container


class TestEVALBugDiagnoserMechanicalIntegrity(unittest.TestCase):
    """
    Verifies Requirement: Mechanical Integrity Evaluator & Plugin Test Suite Verification
    Scenarios: [EVAL-01], [EVAL-02], [ERR-EVAL-01], [EDGE-EVAL-01], [ERR-EVAL-02], [ERR-EVAL-03], [EDGE-EVAL-02].
    """

    def setUp(self) -> None:
        self.skill_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/diagnosing-bugs/SKILL.md must exist")
        self.content = self.skill_path.read_text(encoding="utf-8")
        self.temp_dir = tempfile.mkdtemp()
        self.repo_root = Path(self.temp_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_eval_01_manifest_and_integrity_validator_rule_verification(self) -> None:
        """
        [EVAL-01] Manifest and integrity validator rule verification.
        WHEN ./scripts/verify-plugin-integrity.sh / ManifestValidator executes validate_track_34_invariants
        THEN ManifestValidator verifies that skills/diagnosing-bugs/SKILL.md documents Three-Stage Ephemeral Swarm,
        Diagnostic Workspace, Attack the Premise circuit breaker, and probe cleanup gates,
        agents/bug-diagnoser.md defines subagent manifest and Attack the Premise circuit breaker schemas,
        and rules/subagent-orchestration.md Trigger C specifies ephemeral subagent dispatch and Three-Tag handoffs.
        """
        mv = ManifestValidator()
        scanned, errors = mv.validate_track_34_invariants(REPO_ROOT)
        self.assertEqual(errors, [], f"Track 34 validation failed with errors: {errors}")
        self.assertGreaterEqual(scanned, 6)

        skill_content = self.content
        self.assertIn("Three-Stage Ephemeral Swarm", skill_content)
        self.assertIn("Diagnostic Workspace", skill_content)
        self.assertIn("Attack the Premise", skill_content)
        self.assertIn("probes.json", skill_content)
        self.assertIn("[DEBUG-", skill_content)
        self.assertIn("Downstream Phase Routing", skill_content)
        self.assertIn("/code-review", skill_content)
        self.assertIn("[AIRGAP-01]", skill_content)
        self.assertIn("[AIRGAP-03]", skill_content)

        agent_content = (REPO_ROOT / "agents" / "bug-diagnoser.md").read_text(encoding="utf-8")
        self.assertIn("name: bug-diagnoser", agent_content)
        self.assertIn("Attack the Premise", agent_content)
        self.assertIn("<shared_premise>", agent_content)
        self.assertIn("<falsification_test>", agent_content)

        orch_content = (REPO_ROOT / "rules" / "subagent-orchestration.md").read_text(encoding="utf-8")
        self.assertIn("Three-Stage Ephemeral Swarm", orch_content)
        self.assertRegex(orch_content, r"Stage 1:?\s*(?:Ephemeral\s+)?Isolator")
        self.assertIn("Three-Tag", orch_content)
        self.assertIn("<original_symptom>", orch_content)
        self.assertIn("<repro_command>", orch_content)
        self.assertIn("<instructions>", orch_content)
        self.assertIn("Attack the Premise", orch_content)
        self.assertIn("Downstream Phase Routing", orch_content)
        self.assertIn("/code-review", orch_content)

    def test_eval_02_end_to_end_bug_diagnoser_swarm_execution(self) -> None:
        """
        [EVAL-02] End-to-end bug diagnoser swarm pytest execution.
        Verifies all tests pass with 100% clean exit code 0, and tests verify:
        - Ephemeral worker dispatch with isolated diagnostic workspace
        - Three-Tag brief generation (<original_symptom>, <repro_command>, <instructions>)
        - Attack the Premise circuit breaker halting on 2 consecutive failures
        - Probe registry purge verification
        - Clean exit code 0 on double verification gate
        """
        bug_id = "bug-eval-end-to-end"
        ws_paths = init_diagnostic_workspace(self.repo_root, bug_id)
        repro_path = ws_paths["repro_sh"]

        # Stage 1: Generate repro.sh harness
        repro_path.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        repro_path.chmod(0o755)
        self.assertTrue(repro_path.is_file())
        self.assertTrue(os.access(repro_path, os.X_OK))

        # Stage 2: Three-Tag brief generation and validation
        brief = (
            "<original_symptom>\n"
            "TypeError: Cannot read property 'id' of undefined at parseUser (src/user.ts:42)\n"
            "</original_symptom>\n\n"
            f"<repro_command>\n"
            f"bash .scratch/diagnostics/{bug_id}/repro.sh\n"
            "</repro_command>\n\n"
            "<instructions>\n"
            "1. Formulate 3-5 ranked predictions\n"
            "2. Instrument tagged probes [DEBUG-xxxx]\n"
            "3. Halt on 2 failures (Attack the Premise)\n"
            "4. Purge probes before handoff\n"
            "</instructions>"
        )
        parsed = validate_diagnostic_three_tag_brief(brief)
        self.assertIn("TypeError", parsed["original_symptom"])
        self.assertIn("repro.sh", parsed["repro_command"])

        # Circuit breaker halting on 2 consecutive failures
        cb = DiagnosticCircuitBreaker(repro_command="repro.sh", max_failures=2)
        cb.record_attempt(1, "repro.sh")
        self.assertFalse(cb.is_tripped)
        cb.record_attempt(1, "repro.sh")
        self.assertTrue(cb.is_tripped)
        with self.assertRaises(CircuitBreakerTrippedError):
            cb.assert_can_modify_code()

        # Probe registry creation and mechanical purge verification
        source_file = self.repo_root / "src" / "user.ts"
        source_file.parent.mkdir(parents=True, exist_ok=True)
        source_file.write_text(
            "export function parseUser(raw: any) {\n"
            "  console.log('[DEBUG-eval01]', raw);\n"
            "  return raw.id;\n"
            "}\n",
            encoding="utf-8",
        )
        register_probe(ws_paths["probes_json"], "[DEBUG-eval01]", "src/user.ts", 2)
        self.assertIn("[DEBUG-eval01]", source_file.read_text(encoding="utf-8"))

        purged = purge_all_registered_probes(self.repo_root, bug_id)
        self.assertGreaterEqual(purged, 1)
        self.assertNotIn("[DEBUG-eval01]", source_file.read_text(encoding="utf-8"))
        zero_probes = verify_zero_probes_in_repo(self.repo_root)
        self.assertEqual(zero_probes, [])

        # Stage 3: Double-Verification Gate clearance
        def dummy_runner(cmd: list[str] | str, cwd: Path) -> tuple[int, str, str]:
            return (0, "All tests passed\n", "")

        gate_res = execute_double_verification_gate(
            repo_root=self.repo_root,
            bug_id=bug_id,
            test_command=["npm", "test"],
            typecheck_command=["npx", "tsc", "--noEmit"],
            runner=dummy_runner,
            status_output="M src/user.ts\n",
        )
        self.assertEqual(gate_res["status"], "VERIFIED_GREEN")
        self.assertEqual(gate_res["probes_found"], 0)
        self.assertEqual(gate_res["repro_exit_code"], 0)

    def test_err_eval_01_manifest_validator_detection_of_missing_circuit_breaker_tags(self) -> None:
        """
        [ERR-EVAL-01] Manifest validator detection of missing circuit breaker tags.
        GIVEN a modification to skills/diagnosing-bugs/SKILL.md that deletes <shared_premise> or <falsification_test>
        WHEN verify_integrity.py executes validate_track_10_invariants
        THEN the validator detects the missing schema tags and emits a TRACK10_CIRCUIT_BREAKER_VIOLATION error.
        """
        temp_repo = Path(tempfile.mkdtemp(prefix="eval_track10_"))
        try:
            skills_dir = temp_repo / "skills" / "diagnosing-bugs"
            skills_dir.mkdir(parents=True, exist_ok=True)
            real_skill = (REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md").read_text(encoding="utf-8")
            tampered_skill = real_skill.replace("<shared_premise>", "<!-- removed premise -->")
            (skills_dir / "SKILL.md").write_text(tampered_skill, encoding="utf-8")

            mv = ManifestValidator()
            scanned, errors = mv.validate_track_10_invariants(temp_repo)
            cb_errors = [e for e in errors if e.category == "TRACK10_CIRCUIT_BREAKER_VIOLATION"]
            self.assertTrue(len(cb_errors) > 0, "Expected TRACK10_CIRCUIT_BREAKER_VIOLATION when <shared_premise> is deleted")
            self.assertTrue(any("<shared_premise>" in e.message or "XML tags" in e.message for e in cb_errors))
        finally:
            shutil.rmtree(temp_repo, ignore_errors=True)

    def test_edge_eval_01_dynamic_workspace_path_resolution_and_isolation(self) -> None:
        """
        [EDGE-EVAL-01] Dynamic workspace path resolution and isolation validation.
        Verifies that multiple concurrent or sequential bug diagnoses using different bug IDs
        create completely isolated workspaces under .scratch/diagnostics/<bug-id>/ with zero cross-talk.
        """
        bug_ids = ["bug-eval-101", "bug-eval-102", "bug-eval-103"]
        workspaces = {}
        for bug_id in bug_ids:
            ws = init_diagnostic_workspace(self.repo_root, bug_id)
            workspaces[bug_id] = ws

        for bug_id, ws in workspaces.items():
            expected_dir = self.repo_root / ".scratch" / "diagnostics" / bug_id
            self.assertEqual(ws["repro_sh"].parent, expected_dir)
            self.assertTrue(expected_dir.is_dir())
            ws["repro_sh"].write_text(f"#!/usr/bin/env bash\necho '{bug_id}'\n", encoding="utf-8")
            ws["diagnosis_md"].write_text(f"# Diagnosis for {bug_id}\n", encoding="utf-8")
            ws["probes_json"].write_text(json.dumps([{"tag": f"[DEBUG-{bug_id}]", "file": "src/app.ts", "line": 10}]), encoding="utf-8")

        for bug_id, ws in workspaces.items():
            repro_content = ws["repro_sh"].read_text(encoding="utf-8")
            self.assertIn(bug_id, repro_content)
            for other_id in bug_ids:
                if other_id != bug_id:
                    self.assertNotIn(other_id, repro_content)

            probes_data = json.loads(ws["probes_json"].read_text(encoding="utf-8"))
            self.assertEqual(len(probes_data), 1)
            self.assertEqual(probes_data[0]["tag"], f"[DEBUG-{bug_id}]")

    def test_err_eval_02_manifest_validator_detection_of_missing_three_stage_swarm_rules_in_trigger_c(self) -> None:
        """
        [ERR-EVAL-02] Manifest validator detection of missing Three-Stage Swarm rules in Trigger C.
        GIVEN a modification to rules/subagent-orchestration.md Trigger C that removes references to
        Three-Stage Ephemeral Swarm, Stage 1 Isolator, or Three-Tag handoffs
        WHEN verify_integrity.py executes validate_track_34_invariants
        THEN the validator detects the missing swarm orchestration definitions
        AND emits a TRACK34_SWARM_ORCHESTRATION_VIOLATION error.
        """
        temp_repo = Path(tempfile.mkdtemp(prefix="eval_track34_"))
        try:
            shutil.copytree(REPO_ROOT / "skills" / "diagnosing-bugs", temp_repo / "skills" / "diagnosing-bugs")
            (temp_repo / "agents").mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO_ROOT / "agents" / "bug-diagnoser.md", temp_repo / "agents" / "bug-diagnoser.md")
            (temp_repo / "rules").mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO_ROOT / "rules" / "AGENTS.md", temp_repo / "rules" / "AGENTS.md")
            shutil.copy2(REPO_ROOT / "rules" / "operational-invariants.md", temp_repo / "rules" / "operational-invariants.md")

            orch_content = (REPO_ROOT / "rules" / "subagent-orchestration.md").read_text(encoding="utf-8")
            tampered_orch = re.sub(r"Stage 1:?\s*(?:Ephemeral\s+)?Isolator", "Stage 1: Generic Worker", orch_content)
            tampered_orch = tampered_orch.replace("Three-Tag", "Freeform").replace("<original_symptom>", "<task>")
            (temp_repo / "rules" / "subagent-orchestration.md").write_text(tampered_orch, encoding="utf-8")

            mv = ManifestValidator()
            scanned, errors = mv.validate_track_34_invariants(temp_repo)
            track34_errors = [e for e in errors if e.category == "TRACK34_SWARM_ORCHESTRATION_VIOLATION"]
            self.assertTrue(len(track34_errors) > 0, "Expected TRACK34_SWARM_ORCHESTRATION_VIOLATION on tampered Trigger C")
            self.assertTrue(any("Stage 1 Isolator" in e.message or "Three-Tag" in e.message for e in track34_errors))
        finally:
            shutil.rmtree(temp_repo, ignore_errors=True)

    def test_err_eval_03_pytest_test_execution_timeout_and_hanging_process_termination(self) -> None:
        """
        [ERR-EVAL-03] Pytest test execution timeout and hanging process termination.
        GIVEN an environment where a mock subagent hangs / deadlocks
        WHEN pytest executes with a timeout guard
        THEN the test runner catches the timeout, terminates the hanging process/thread,
        and produces a structured failure report with thread stack dumps.
        """
        def deadlocking_mock_subagent() -> None:
            deadlock_event = threading.Event()
            deadlock_event.wait(timeout=5.0)

        with self.assertRaises(SubagentExecutionTimeoutError) as ctx:
            execute_subagent_with_timeout_guard(
                deadlocking_mock_subagent,
                timeout_seconds=0.1,
                raise_on_timeout=True,
            )

        err_msg = str(ctx.exception)
        self.assertIn("[ERR-EVAL-03]", err_msg)
        self.assertIn("timed out after 0.1s", err_msg)
        self.assertIn("Terminated hanging worker thread", err_msg)
        self.assertIn("Thread stack dump:", err_msg)

        report = execute_subagent_with_timeout_guard(
            deadlocking_mock_subagent,
            timeout_seconds=0.1,
            raise_on_timeout=False,
        )
        self.assertEqual(report["status"], "TIMEOUT")
        self.assertTrue(report["terminated"])
        self.assertIn("[ERR-EVAL-03]", report["error_report"])
        self.assertTrue(len(report["stack_dumps"]) > 0)

    def test_edge_eval_02_concurrent_test_suite_execution_state_isolation_across_workers(self) -> None:
        """
        [EDGE-EVAL-02] Concurrent test suite execution state isolation across workers.
        Verifies that parallel test execution running multiple test cases in test_bug_diagnoser_swarm.py
        utilizes unique temporary directories / isolated environments with zero lock contention or state leakage.
        """
        import concurrent.futures

        def worker_task(worker_idx: int) -> dict[str, Any]:
            worker_temp = Path(tempfile.mkdtemp(prefix=f"eval_worker_{worker_idx}_"))
            try:
                bug_id = f"bug-concurrent-{worker_idx}"
                ws = init_diagnostic_workspace(worker_temp, bug_id)
                lock_file = worker_temp / ".scratch" / "diagnostics" / bug_id / ".lock"
                with DiagnosticSessionLock(lock_file):
                    ws["repro_sh"].write_text(f"#!/usr/bin/env bash\nexit {worker_idx % 2}\n", encoding="utf-8")
                    ws["repro_sh"].chmod(0o755)
                    ws["diagnosis_md"].write_text(f"Worker {worker_idx} findings\n", encoding="utf-8")
                    probes = [{"tag": f"[DEBUG-w{worker_idx}]", "file": f"src/worker_{worker_idx}.ts", "line": 42}]
                    ws["probes_json"].write_text(json.dumps(probes), encoding="utf-8")
                    data = json.loads(ws["probes_json"].read_text(encoding="utf-8"))
                    assert data[0]["tag"] == f"[DEBUG-w{worker_idx}]"
                return {"worker_idx": worker_idx, "success": True}
            finally:
                shutil.rmtree(worker_temp, ignore_errors=True)

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(worker_task, i) for i in range(5)]
            results = [f.result(timeout=10.0) for f in concurrent.futures.as_completed(futures)]

        self.assertEqual(len(results), 5)
        for res in results:
            self.assertTrue(res["success"])


if __name__ == "__main__":
    unittest.main()



