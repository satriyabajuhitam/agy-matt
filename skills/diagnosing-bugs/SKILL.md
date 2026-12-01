---
name: diagnosing-bugs
description: >-
  Diagnosis loop for hard bugs, flakiness, and performance regressions. Builds a tight pass/fail
  feedback loop before hypothesizing, reproduces and minimizes to load-bearing elements,
  tests falsifiable predictions, and verifies regression tests at correct seams. Use when
  diagnosing hard bugs, intermittent flakiness, or performance regressions with a tight feedback loop.
---

# Diagnosing Bugs (Antigravity Edition)

A rigorous, disciplined engineering engine for hard bugs, non-deterministic flakiness, and performance regressions.

Instead of diagnosing and repairing bugs monolithically within a single, degrading chat session, `/diagnosing-bugs` transitions the primary session into a **Pipeline Coordinator** (Three-Stage Ephemeral Swarm): dispatching an isolated Stage 1 Ephemeral Isolator Worker (`bug-diagnoser`, `Role: "Bug Isolator"`, `Workspace: "inherit"`) to construct a fast (< 5s), deterministic reproduction signal directly on disk at `.scratch/diagnostics/<bug-id>/repro.sh`, dispatching a Stage 2 Adversarial Hypothesis & Falsification Worker with a pristine context window (0 prior tokens) using the Three-Tag Contract (`<original_symptom>`, `<repro_command>`, `<instructions>`) to formulate 3 to 5 ranked falsifiable predictions and record findings to `.scratch/diagnostics/<bug-id>/diagnosis.md`, dispatching an opt-in Stage 3 Regression & Fix Worker (`spec-implementer`, `Role: "Regression & Fix Worker"`, `Workspace: "inherit"`), and executing a physical Double-Verification Gate in the primary terminal while preserving a lean chat context window (< 15,000 tokens).

Skip phases only when explicitly justified. Inspect `GLOSSARY.md` and `docs/adr/` in the touched subsystem.

---

## The Iron Invariant: Build the Feedback Loop First

> **"This is the skill. Everything else is mechanical.** If you have a **tight** pass/fail signal for the bug (one that goes red on *this* specific bug), you will find the cause; bisection, hypothesis-testing, and instrumentation all just consume it. If you don't have one, no amount of staring at code will save you."

If you catch yourself reading source code to form theories before a red-capable command exists: **STOP IMMEDIATELY.** Jumping straight to code hypothesizing is the exact cognitive trap this skill is engineered to eliminate.

---

## Three-Stage Ephemeral Swarm Execution Runbook

### Step 1: Transition to Pipeline Coordinator Persona ([SWARM-01])
1. Primary session transitions to the **Pipeline Coordinator** persona.
2. **Zero Monolithic Debugging Invariant**: Monolithic debugging, speculative patching, and inline probes in primary session are strictly barred. Chat context remains lean (< 15,000 tokens).

### Step 2: Stage 1 — Ephemeral Isolator Worker Dispatch ([SWARM-01])
1. Dispatch Stage 1 Isolator Worker (`bug-diagnoser`, `Role: "Bug Isolator"`, `Workspace: "inherit"`).
2. Worker operates in pristine context (0 prior tokens). Builds fast (< 5s), deterministic reproduction signal at `.scratch/diagnostics/<bug-id>/repro.sh`.
3. Minimizes to load-bearing elements. For flaky concurrency bugs, amplifies flake rate to >= 50% ([EDGE-SWARM-01]).

### Step 3: Stage 2 — Adversarial Hypothesis & Falsification Worker Dispatch ([SWARM-01], [SWARM-02])
1. Dispatch Stage 2 Worker (`Role: "Adversarial Hypothesis & Falsification Worker"`, `Workspace: "inherit"`) with brand-new subagent instance (0 prior tokens) ([EPHM-02]). Reusing prior worker ID is strictly barred.
2. Structured handoff adhering to Three-Tag Contract (`<original_symptom>`, `<repro_command>`, `<instructions>`) without raw terminal log dumps ([SWARM-02], [ERR-SWARM-02]).
3. Formulates 3 to 5 ranked falsifiable predictions in `.scratch/diagnostics/<bug-id>/diagnosis.md`.
4. Injects uniquely tagged probes (`[DEBUG-xxxx]`), logs to `probes.json`, runs `repro.sh`, and validates observed runtime evidence.
5. If two consecutive attempts fail, the Attack the Premise Circuit Breaker trips immediately. See [Probe Catalogue and Falsification](references/probe-catalogue-and-falsification.md) for full circuit breaker schemas and probe protocols.
6. Purges all injected probes before concluding stage execution.

### Step 4: Stage 3 — Opt-in Regression & Fix Worker Dispatch
1. Dispatch Stage 3 Worker (`spec-implementer`, `Role: "Regression & Fix Worker"`, `Workspace: "inherit"`).
2. Writes permanent regression test at verified public seam ([SEAM-01]). Internal private mocking is strictly rejected ([ERR-SEAM-01]).
3. Applies minimal code fix in-place and verifies clean exit code 0.

### Step 5: Double-Verification Gate & Bounded Summary ([GATE-01], [GATE-02])
1. Primary coordinator executes `.scratch/diagnostics/<bug-id>/repro.sh` in primary terminal, asserting exit code 0.
2. Verifies the repository's polyglot static analysis and test suite pass cleanly (`./scripts/verify-build.sh`, `./scripts/verify-plugin-integrity.sh`, or ecosystem checks: `tsc --noEmit`, `python3 -m mypy`, `go vet ./...`, `cargo check`), and asserts `git grep '[DEBUG-'` returns zero results.
3. Bounded chat summary: strictly bounded to <= 15 lines displaying bug ID, confirmed root cause, verified seam, and artifact pointers. Concludes with **Recommend-and-Stop**.

---

## Execution Scopes

1. **Default Lifecycle: Three-Stage Ephemeral Swarm**: Stage 1 (Reproduction) -> Stage 2 (Hypothesis & Falsification) -> Stage 3 (Fix) -> Double-Verification Gate.
2. **Observational Scope: `--diagnose-only` ([SCOPE-01])**: Executes Stage 1 and Stage 2 only. Delivers `repro.sh` and `diagnosis.md` without modifying source files or creating commits. Concludes turn with Recommend-and-Stop.
3. **Direct Mode Bypass: `--direct` ([SCOPE-02])**: For obvious 1-line regressions or typos. Executes directly in primary session under 2-failure circuit breaker.
4. **Mutually Exclusive Flag Validation ([ERR-SCOPE-01])**: `--diagnose-only` and `--direct` are mutually exclusive.

---

## Diagnostic Phases Overview

- **Phase 1: Build a Feedback Loop**: Construct a fast, deterministic, red-capable command. See [FEEDBACK-LOOPS.md](references/FEEDBACK-LOOPS.md) for the 10 loop archetypes.
- **Phase 2: Reproduce + Minimise**: Strip inputs one at a time until only load-bearing elements remain.
- **Phase 3: Hypothesise**: Formulate 3 to 5 ranked falsifiable predictions. Enforce 2-failure circuit breaker. Details in [Probe Catalogue and Falsification](references/probe-catalogue-and-falsification.md).
- **Phase 4: Instrument**: Use tagged debug probes (`[DEBUG-xxxx]`), register in `probes.json`, and isolate in `.scratch/diagnostics/<bug-id>/`. Details in [Probe Catalogue and Falsification](references/probe-catalogue-and-falsification.md).
- **Phase 5: Fix + Regression Test**: Author regression test before fix at public module seam ([SEAM-01]). If defect requires private mocks, author Architectural Seam Finding ([SEAM-02]) and escalate to [`improve-codebase-architecture`](../improve-codebase-architecture/SKILL.md).
- **Phase 6: Cleanup & Document**: Purge all `[DEBUG-xxxx]` probes, verify working tree, emit bounded summary (<= 15 lines), and provide downstream recommendations (/code-review, /security-audit, /pr).

---

## Common Rationalizations

Bug diagnosis is the phase most susceptible to cognitive shortcuts. Rebuff these rationalizations immediately:

- *"I can see the bug in the code; I don't need a reproducible loop."* — Stop immediately. Build the feedback loop first.
- *"The bug is flaky, so writing a deterministic test is impossible."* — Flakiness can be bounded. Amplify flake rate to >= 50%.
- *"I can leave `[DEBUG-xxxx]` logs in place for observability."* — Zero probe pollution. All debug probes must be purged.
- *"The fix is obvious, so I'll apply it now and test later."* — Premature fix fallacy. Write regression test at public seam first.
- *"Attempt 2 failed, but I have another quick tweak to try for Attempt 3."* — Circuit breaker tripped. 3rd patch attempt strictly barred.
- *"The worker subagent reported the fix passed, so I don't need to re-run repro.sh."* — Double-Verification Gate violation ([GATE-01]).
- *"Dumping the full test output and stack trace into chat is helpful."* — Chat pollution violation. Keep chat summary <= 15 lines ([GATE-02]).

---

## Red Flags

Halt diagnosis and re-examine state if any of these red flags are observed:
- Hypothesizing root causes or proposing code modifications before executing a command that fails on the bug.
- Executing feedback loop commands that take minutes rather than seconds.
- Leaving `[DEBUG-xxxx]` probe strings in repository source files (`git grep '[DEBUG-'` must return zero results).
- Claiming a bug is resolved without verifying that the original Phase 1 feedback loop command passes cleanly (green).
- Attempting a third bug patch after two consecutive test failures on the same command without `<shared_premise>` and `<falsification_test>`.
- Declaring bug resolved without independently executing `repro.sh`, targeted test suite, and the ecosystem static/compiler gate (`tsc --noEmit`, `python3 -m mypy`, `go vet`, `cargo check`, or `./scripts/verify-plugin-integrity.sh`) on repository HEAD in primary terminal ([GATE-01]).
- Dumping raw stack traces, compiler output, or terminal progress logs exceeding 15 lines into primary chat session ([GATE-02]).
- Leaving untracked probe files or scratch logs outside `.scratch/diagnostics/` when verifying working tree status ([EDGE-GATE-02]).
