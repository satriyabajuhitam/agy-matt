# Spec: Three-Stage Ephemeral Bug Isolator & Falsification Engine (diagnosing-bugs)

Domain: diagnosing-bugs
Status: ready-for-agent

## Context & Motivation
Diagnosing hard bugs, non-deterministic race conditions, and performance regressions under the `/diagnosing-bugs` skill is one of the most cognitively vulnerable activities in autonomous agent software engineering. Empirical analysis of autonomous debugging sessions across frontier models revealed four compounding failure modes:

1. **Premise Anchoring & Amnesia**: Language models instinctively anchor to their first intuitive theory (such as adding an isolated null check or try/catch at a leaf call site) rather than identifying the upstream root cause. When a speculative patch fails, the model enters a looping repair cycle, repeatedly generating minor variations of the exact same flawed assumption without examining or falsifying the underlying premise.
2. **Diagnostic Context Saturation**: Executing iterative test runs, injecting ad-hoc debug logs, capturing raw stack traces, and inspecting dozens of files in a single conversation thread rapidly consumes tens of thousands of ephemeral tokens. This triggers premature Antigravity auto-compaction and transcript truncation, wiping out the original symptom, initial user instructions, and prior falsification evidence.
3. **Probe Pollution**: Temporary debug log statements (`console.log`, `print`) inserted during hypothesis testing are frequently forgotten and leaked into candidate commits, staging environments, or pull requests, degrading codebase cleanliness and violating Fowler Smell #13.
4. **Shallow Seam Compromise & Internal Mocking**: When a bug cannot be reproduced at an existing public API or module seam, agents frequently resort to mocking internal private functions or writing tautological unit tests against isolated internal methods. This produces a passing test that provides false confidence while leaving the user-facing defect active in production.

Codified in [ADR 0038](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0038-three-stage-ephemeral-bug-isolator-and-falsification-engine.md) and aligned with the swarm paradigms of [ADR 0031](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md), [ADR 0032](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0032-evaluation-phase-resilience-and-ephemeral-remediation.md), and [ADR 0034](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0034-adversarial-spec-auditor-and-seam-verification.md), this specification establishes the **Three-Stage Ephemeral Bug Isolator Swarm**, **Diagnostic Workspace Contract**, **Attack the Premise Circuit Breaker**, **Probe Registry Protocol**, and **Architectural Seam Finding Protocol** within `/diagnosing-bugs`. The primary conversation thread acts strictly as a lean Pipeline Coordinator delegating heavy diagnostic work across pristine ephemeral subagents, ensuring zero monolithic debugging in the primary session, bounded chat summaries ($\le 15$ lines), and deterministic regression locks.

## User Stories
- **As a Developer facing a critical bug**, I want an autonomous diagnostic swarm to isolate a fast (< 5s), deterministic reproduction script before theorizing about root causes, so that debugging is anchored to empirical signal rather than speculative guessing.
- **As a System Maintainer**, I want diagnostic investigations to execute within isolated, ephemeral subagent contexts and write structured artifacts to disk (`.scratch/diagnostics/<bug-id>/`), so that the primary conversation thread never suffers context saturation or rolling truncation amnesia.
- **As an Architectural Custodian**, I want the agent to halt immediately when two consecutive patches fail against the reproduction command, formulate the underlying shared premise, and run a targeted falsification probe before attempting any further edits, preventing looping repair cycles.
- **As a Quality Engineer**, I want all temporary debug instrumentation probes (`[DEBUG-xxxx]`) mechanically tracked in `probes.json` and purged before resolution, guaranteeing zero debug log pollution in source files.
- **As a Codebase Architect**, I want the agent to refuse shallow internal mocking when no legitimate public seam exists, recording an Architectural Seam Finding and escalating to `/improve-codebase-architecture` for module interface deepening.

## Testing Seams
The following physical seams in the codebase are exercised and verified by this specification:

- `skills/diagnosing-bugs/SKILL.md`: Core skill runbook defining the 6 diagnostic phases, Three-Stage Ephemeral Swarm orchestration, Attack the Premise circuit breaker, and probe cleanup gates.
- `agents/bug-diagnoser.md`: Dedicated Bug Diagnoser subagent manifest and system prompt enforcing the Iron Invariant, 2-failure circuit breaker, and Three-Tag handoff contract.
- `rules/subagent-orchestration.md`: Subagent orchestration rules codifying Trigger C (Tough Bugs, Race Conditions, & Regressions) and ephemeral isolation protocols.
- `scripts/internal/verify_integrity.py`: Zero-dependency mechanical validator asserting presence of swarm invariants, probe cleanup verification, and circuit breaker schemas.
- `tests/test_bug_diagnoser_swarm.py`: Greenfield public test suite interface contract (vertical slice scaffolding, to be created in Ticket 01) validating end-to-end swarm lifecycle, circuit breaker tripping, and probe registry integrity.

## Requirements

### Requirement: Three-Stage Ephemeral Swarm Orchestration
The `/diagnosing-bugs` skill and engine SHALL operate as a Three-Stage Ephemeral Swarm where bug investigation is decoupled into Stage 1 (Ephemeral Isolator Worker - `bug-diagnoser`), Stage 2 (Adversarial Hypothesis & Falsification Worker), and Stage 3 (Opt-in Regression & Fix Worker - `spec-implementer`), coordinated by the primary Pipeline Coordinator without primary context window saturation.

#### Scenario: [SWARM-01] Ephemeral swarm dispatch and context isolation
- GIVEN a bug report or diagnostic command received in the primary session
- WHEN the operator invokes `/diagnosing-bugs` without flags
- THEN the primary session transitions to the Pipeline Coordinator persona
- AND the coordinator dispatches Stage 1 Ephemeral Isolator Worker (`bug-diagnoser`, `Role: "Bug Isolator"`, `Workspace: "inherit"`) in a clean subagent context
- AND the Stage 1 worker constructs a fast (< 5s), deterministic reproduction signal and persists `.scratch/diagnostics/<bug-id>/repro.sh`
- AND upon Stage 1 completion, the coordinator dispatches Stage 2 Adversarial Hypothesis & Falsification Worker as a distinct subagent with a pristine context window (0 prior tokens)
- AND the primary chat session context window remains lean (< 15,000 tokens), preventing Antigravity auto-compaction

#### Scenario: [SWARM-02] Three-tag state handoff across ephemeral stages
- GIVEN Stage 1 has constructed `.scratch/diagnostics/<bug-id>/repro.sh`
- WHEN the coordinator dispatches Stage 2 Adversarial Hypothesis & Falsification Worker
- THEN the coordinator structures the handoff brief using the standardized Three-Tag Contract enclosing `<original_symptom>`, `<repro_command>`, and `<instructions>`
- AND the handoff brief passes explicit disk paths to diagnostic artifacts without dumping raw terminal traces or intermediate stdout into chat
- AND Stage 2 ingests the brief, formulates 3 to 5 ranked falsifiable predictions, and records findings to `.scratch/diagnostics/<bug-id>/diagnosis.md`

#### Scenario: [ERR-SWARM-01] Stage 1 reproduction timeout or unexecutable harness handling
- GIVEN a slow or blocked diagnostic harness where execution exceeds 10 seconds or fails to execute
- WHEN Stage 1 runs the candidate reproduction command
- THEN the worker detects the execution timeout or permission error
- AND the worker refactors the harness to mock out slow external network boundaries and isolates load-bearing elements to achieve an execution time under 5 seconds
- AND if execution remains non-executable after 2 refactor attempts, the worker aborts with an empirical diagnostic report requesting environment credentials rather than guessing

#### Scenario: [EDGE-SWARM-01] Non-deterministic flake amplification loop
- GIVEN an intermittent concurrency bug or flaky race condition reproducing at less than 10% frequency
- WHEN Stage 1 isolates the test loop
- THEN the worker introduces artificial stress concurrency, tight 100-iteration loops, or micro-timing delays
- AND the worker elevates the empirical reproduction rate to at least 50% before declaring the feedback loop verified
- AND the worker records the amplification parameters in `.scratch/diagnostics/<bug-id>/repro.sh`

#### Scenario: [ERR-SWARM-02] Three-Tag handoff schema validation failure and malformed brief rejection
- GIVEN Stage 1 has constructed `.scratch/diagnostics/<bug-id>/repro.sh` and the coordinator prepares Stage 2 dispatch
- WHEN the coordinator generates the Three-Tag brief but omits `<repro_command>` or supplies an empty `<original_symptom>`
- THEN the handoff schema validator intercepts the brief prior to `invoke_subagent`
- AND the coordinator halts dispatch, rejects the incomplete payload with an invalid schema error, and re-extracts the required tags from disk
- AND no subagent is spawned with corrupted or missing context

#### Scenario: [ERR-SWARM-03] Prohibition of cross-stage subagent conversation reuse ([EPHM-02])
- GIVEN Stage 1 (`bug-diagnoser`) has completed and reported its reproduction command
- WHEN the coordinator prepares to advance to Stage 2 (Hypothesis & Falsification Worker)
- THEN the coordinator is strictly barred from sending instructions via `send_message` to the Stage 1 subagent ID
- AND the coordinator spawns a brand-new subagent instance via `invoke_subagent` with a clean conversation ID and 0 prior tokens
- AND if an attempt to message the prior subagent is detected, the runtime halts the operation citing `[EPHM-02]`

---

### Requirement: Execution Scopes & Direct Mode Bypass
The diagnostic engine SHALL support flexible execution scopes, providing a default full lifecycle execution (Stage 1 $\to$ Stage 2 $\to$ Stage 3), an observational `--diagnose-only` scope halting after root cause confirmation, and a `--direct` hotfix escape hatch for trivial deterministic regressions.

#### Scenario: [SCOPE-01] Diagnose-only scope halt without source mutation
- GIVEN an operator who needs root cause analysis without autonomous code modifications
- WHEN the operator invokes `/diagnosing-bugs --diagnose-only`
- THEN the coordinator executes Stage 1 (Reproduction) followed by Stage 2 (Hypothesis & Falsification)
- AND upon Stage 2 completion and probe cleanup, the coordinator halts execution immediately
- AND the coordinator delivers verified `.scratch/diagnostics/<bug-id>/repro.sh` and `diagnosis.md` to the operator without modifying application source files or creating git commits
- AND the coordinator concludes its turn with Recommend-and-Stop

#### Scenario: [SCOPE-02] Direct mode bypass for single-turn hotfixes
- GIVEN an obvious, deterministic 1-line regression or trivial bug
- WHEN the operator invokes `/diagnosing-bugs --direct`
- THEN the coordinator executes the diagnostic and repair cycle directly in the primary session without spawning background subagents
- AND the coordinator enforces the 2-failure circuit breaker on any patch attempt in the primary session
- AND the coordinator verifies the fix against `repro.sh` and compiler checks before concluding

#### Scenario: [ERR-SCOPE-01] Incompatible scope flag combination rejection
- GIVEN an invocation attempting conflicting execution parameters
- WHEN the operator runs `/diagnosing-bugs --diagnose-only --direct`
- THEN the CLI argument validator rejects the command with exit code 2
- AND the validator emits a clear schema validation error stating that `--diagnose-only` (read-only diagnosis) and `--direct` (in-place repair) are mutually exclusive
- AND no diagnostic workspace or subagents are initialized

#### Scenario: [EDGE-SCOPE-02] Direct mode circuit breaker transition on second failure
- GIVEN an operator running under `/diagnosing-bugs --direct`
- WHEN two consecutive patch attempts in the primary session fail against the test command
- THEN the coordinator halts code edits immediately, declaring circuit breaker trip
- AND the coordinator transitions out of direct mode, writing `<shared_premise>` to `.scratch/diagnostics/<bug-id>/diagnosis.md` and prompting the operator via `ask_question`

#### Scenario: [ERR-SCOPE-02] Read-only filesystem failure during diagnose-only workspace initialization
- GIVEN an operator invoking `/diagnosing-bugs --diagnose-only` in a read-only directory or container environment
- WHEN Stage 1 attempts to initialize `.scratch/diagnostics/<bug-id>/` and write `repro.sh`
- THEN the filesystem operation raises an `OSError` or permission denied error (`EACCES`)
- AND the engine catches the write failure and aborts cleanly with exit code 1
- AND the coordinator emits an actionable diagnostic error indicating the target scratch directory is non-writable without crashing or hanging

#### Scenario: [EDGE-SCOPE-03] Concurrent direct mode hotfix and background swarm session lock isolation
- GIVEN a diagnostic session running under `/diagnosing-bugs --direct` in the primary session
- WHEN an external trigger attempts to spawn a parallel background diagnostic swarm on the same workspace
- THEN the execution coordinator enforces a session mutex lock (`.scratch/diagnostics/.lock`)
- AND the second invocation is queued or rejected with a clean concurrency warning preventing conflicting file mutations

---

### Requirement: Diagnostic Workspace & Probe Registry Protocol
All diagnostic artifacts SHALL be encapsulated under `.scratch/diagnostics/<bug-id>/`, and all temporary debug log statements injected into code SHALL be registered in `probes.json` and mechanically purged prior to resolution.

#### Scenario: [DISK-01] Diagnostic workspace directory structure
- GIVEN an active diagnostic investigation for bug identifier `bug-104`
- WHEN Stage 1 and Stage 2 execute
- THEN the engine initializes `.scratch/diagnostics/bug-104/` containing `repro.sh`, `diagnosis.md`, and `probes.json`
- AND all temporary scratch logs, trace captures, and patch diffs are written strictly inside `.scratch/diagnostics/bug-104/`
- AND no scratch files or temporary scripts are placed in repository root or source directories

#### Scenario: [DISK-02] Probe registry tracking and mechanical cleanup
- GIVEN Stage 2 testing hypotheses via runtime instrumentation
- WHEN the worker injects tagged log statements (`[DEBUG-xxxx]`) into application source files
- THEN the worker records each probe tag, file path, and line number in `.scratch/diagnostics/<bug-id>/probes.json`
- AND prior to stage conclusion, the worker removes all registered probes using `replace_file_content`
- AND the worker runs `git grep '[DEBUG-'` confirming zero probe occurrences remaining in the codebase

#### Scenario: [ERR-PROBE-01] Stray unpurged probe detection and gate failure
- GIVEN an instrumentation session where a debug probe was accidentally left in source code
- WHEN the Double-Verification Gate executes `git grep '[DEBUG-'`
- THEN the gate detects the unpurged probe string
- AND the gate rejects stage completion with exit code 1, emitting an error with the offending file and line
- AND the coordinator blocks ticket resolution until the probe is completely purged

#### Scenario: [EDGE-PROBE-01] Multi-file probe injection with non-sequential probe tags
- GIVEN a distributed bug spanning an API controller, middleware, and domain service
- WHEN Stage 2 injects multiple distinct probes across three different source files
- THEN `probes.json` records an array of entries mapping each unique `[DEBUG-xxxx]` tag to its respective file and initial line anchor
- AND during cleanup, the worker purges probes in reverse line order to prevent line-offset corruption across multiple edits in the same file

#### Scenario: [ERR-PROBE-02] Corrupted probe registry schema recovery and fallback purge
- GIVEN an active diagnostic session where `.scratch/diagnostics/<bug-id>/probes.json` is corrupted with malformed JSON or missing required fields (`tag`, `file`, `line`)
- WHEN the probe cleanup routine attempts to parse `probes.json`
- THEN the parser detects the schema validation failure
- AND the engine falls back to a deterministic fallback regex scan (`git grep -n '\[DEBUG-[a-zA-Z0-9_-]\+\]'`) across tracked repository files
- AND the engine purges all discovered probes, restores valid JSON formatting to `probes.json`, and confirms zero remaining probes

#### Scenario: [ERR-DISK-01] Workspace directory disk exhaustion or restricted path handling
- GIVEN an operating environment where disk space is exhausted (`ENOSPC`) during probe trace logging
- WHEN Stage 2 attempts to write extensive debug traces to `.scratch/diagnostics/<bug-id>/diagnosis.md`
- THEN the write operation catches `OSError: [Errno 28] No space left on device`
- AND the worker halts trace streaming, truncates trace logs to the last 10 critical lines, and preserves core diagnostic findings

#### Scenario: [EDGE-PROBE-02] Concurrent worker probe tag collision prevention
- GIVEN two parallel subagent diagnostic workers investigating concurrent race conditions in the same repository
- WHEN both workers generate debug probes simultaneously
- THEN the probe generator derives unique, non-colliding probe IDs using UUID-based or nanosecond-timestamped tags (`[DEBUG-<uuid8>]`)
- AND each worker registers its probes in its respective isolated `.scratch/diagnostics/<bug-id>/probes.json` without cross-worker collision

---

### Requirement: Attack the Premise Circuit Breaker & Human Escalation
When two consecutive fix attempts or hypothesis predictions fail against the deterministic reproduction command, the engine MUST trip the Attack the Premise Circuit Breaker, strictly barring a third patch attempt until the shared underlying premise is explicitly isolated and empirically falsified.

#### Scenario: [CB-01] Two-failure circuit breaker trigger on consecutive failures
- GIVEN Stage 2 or Stage 3 attempting to resolve a bug against `repro.sh`
- WHEN Attempt 1 fails (`exit code != 0`) and a subsequent Attempt 2 on the same test command also fails (`exit code != 0`)
- THEN the circuit breaker trips immediately
- AND the worker is strictly barred from writing, modifying, or iterating on code fixes
- AND the worker halts all code edits and extracts the underlying assumption into a `<shared_premise>` block

#### Scenario: [CB-02] Premise falsification and human escalation on deadlock
- GIVEN a tripped circuit breaker with an isolated `<shared_premise>`
- WHEN the worker formulates and executes a targeted `<falsification_test>`
- THEN if the falsification probe proves the shared premise is FALSIFIED, the worker discards prior hypotheses and pivots to fresh hypotheses based on empirical evidence
- AND if the premise deadlocks or all ranked hypotheses are exhausted, the worker yields to the coordinator
- AND the coordinator escalates to the operator via `ask_question` presenting the empirical findings and asking for architectural clarification

#### Scenario: [ERR-CB-01] Third speculative patch attempt prohibition and hard abort
- GIVEN a worker session where two consecutive patch attempts have failed
- WHEN an agent attempts to edit source code for a third patch without outputting `<shared_premise>` and executing `<falsification_test>`
- THEN the execution runtime aborts the modification tool call
- AND the coordinator emits an invariant violation alert citing [ADR 0038] and terminates the rogue worker

#### Scenario: [EDGE-CB-01] Confirmed premise with persistent concurrency deadlock
- GIVEN a circuit breaker trip where `<falsification_test>` yields CONFIRMED for the shared premise
- WHEN the underlying failure is driven by an unmanaged environmental race condition or database lock
- THEN the worker notes that the premise is valid but execution fails due to environmental state concurrency
- AND the worker isolates the concurrency lock in `diagnosis.md` and generates an environment-isolated test harness rather than altering business domain logic

#### Scenario: [ERR-CB-02] Malformed circuit breaker XML payload rejection
- GIVEN a worker attempting to report a tripped circuit breaker
- WHEN the worker outputs an unclosed `<shared_premise>` tag or omits the mandatory `<falsification_test>` block with `Verdict:`
- THEN the coordinator schema validator rejects the completion report
- AND the coordinator instructs the worker to reformat the circuit breaker payload strictly adhering to the schema before proceeding

#### Scenario: [ERR-CB-03] Falsification probe execution timeout or unhandled exception
- GIVEN a tripped circuit breaker executing `<falsification_test>`
- WHEN the falsification probe command hangs, exceeds a 10-second timeout, or encounters an uncaught runtime exception
- THEN the execution harness catches the timeout or crash signal
- AND the worker records `Verdict: UNRESOLVED_ERROR` in `diagnosis.md`, documenting the process failure rather than hanging indefinitely

#### Scenario: [EDGE-CB-02] Multiple component circuit breaker trigger across distributed boundaries
- GIVEN a multi-service defect where fix attempts fail sequentially across both an API gateway and an event worker
- WHEN Attempt 1 fails in the gateway and Attempt 2 fails in the worker on the same reproduction command
- THEN the coordinator aggregates the failure counter across both component attempts
- AND the circuit breaker trips immediately, barring a third attempt across any component until the shared distributed premise is falsified

---

### Requirement: Architectural Seam Finding & Module Deepening Escalation
The diagnostic engine SHALL validate that regression tests exercise defects at legitimate public module seams; if no clean public seam exists without mocking internal private implementation details, the engine MUST record an Architectural Seam Finding and escalate to `/improve-codebase-architecture`.

#### Scenario: [SEAM-01] Legitimate public module seam validation
- GIVEN a diagnosed bug with a confirmed root cause
- WHEN Stage 3 authors a permanent regression test
- THEN the test imports only public module entrypoints and public exports
- AND the test verifies the regression against user-observable inputs and outputs without mocking internal private functions or classes

#### Scenario: [SEAM-02] Architectural seam finding escalation and module deepening handoff
- GIVEN a defect that cannot be reproduced or guarded without accessing private functions or mocking internal implementation details
- WHEN Stage 3 evaluates the testing seam
- THEN the worker refuses to author a shallow internal unit test
- AND the worker writes an Architectural Seam Finding to `.scratch/diagnostics/<bug-id>/seam-finding.md` detailing the shallow module interface and proposed deep module seam
- AND the coordinator recommends handoff to `/improve-codebase-architecture` and concludes with Recommend-and-Stop

#### Scenario: [ERR-SEAM-01] Shallow private function mocking detection and rejection
- GIVEN a candidate regression test attempting to monkey-patch or mock unexported private module methods
- WHEN the seam validator inspects the test file
- THEN the validator flags the internal mock as a violation of Total TypeScript and architectural standards
- AND the validator rejects the test, requiring the worker to elevate the seam to the nearest public module boundary

#### Scenario: [EDGE-SEAM-01] Greenfield module seam discovery with contract declaration
- GIVEN a bug occurring in an area of the codebase lacking existing automated test infrastructure
- WHEN Stage 3 designs the regression test
- THEN the worker identifies the nearest public interface contract and scaffolds the test file in `tests/`
- AND the worker documents the new public seam in `diagnosis.md` before applying the minimal production fix

#### Scenario: [ERR-SEAM-02] Malformed architectural seam finding schema rejection
- GIVEN Stage 3 creating an Architectural Seam Finding in `.scratch/diagnostics/<bug-id>/seam-finding.md`
- WHEN the artifact omits the mandatory shallow module analysis, private mock justification, or proposed deep module interface contract
- THEN the seam validation gate rejects the artifact as incomplete
- AND the worker is required to supply the complete architectural analysis before recommending handoff

#### Scenario: [ERR-SEAM-03] Unresolvable circular dependency at public interface seam
- GIVEN a candidate regression test importing a public module entrypoint
- WHEN the test fails to compile due to an upstream circular import or missing barrel export (`index.ts`)
- THEN the seam validator isolates the circular module graph
- AND the worker documents the import blockage in `seam-finding.md` as an architectural hazard rather than introducing a private relative mock

#### Scenario: [EDGE-SEAM-02] Multi-module boundary conflict during seam elevation
- GIVEN a defect spanning two interdependent packages with conflicting boundary entrypoints
- WHEN Stage 3 determines the appropriate public test seam
- THEN the worker selects the highest consumer-facing boundary encompassing both packages
- AND the worker documents why lower-level isolated unit tests are insufficient to prevent regression

---

### Requirement: Double-Verification Gate & Bounded Output
The primary Pipeline Coordinator MUST independently execute the reproduction script and test suite on HEAD in the primary session, verify zero remaining debug probes, and constrain chat output to a lean summary of 15 lines or fewer before concluding with Recommend-and-Stop.

#### Scenario: [GATE-01] Primary coordinator double-verification execution
- GIVEN Stage 3 has completed the fix and authored the permanent regression test
- WHEN the coordinator commences the Double-Verification Gate
- THEN the coordinator executes `.scratch/diagnostics/<bug-id>/repro.sh` in the primary terminal and asserts clean exit code 0
- AND the coordinator executes the targeted test runner command and typechecker (`tsc --noEmit`), asserting exit code 0
- AND the coordinator executes `git grep '[DEBUG-'`, asserting zero probe occurrences in tracked files

#### Scenario: [GATE-02] Bounded chat transcript summary and Recommend-and-Stop
- GIVEN successful completion of the Double-Verification Gate
- WHEN the coordinator renders the completion message in the primary chat
- THEN the chat summary MUST NOT dump raw stack traces, terminal test logs, or full diagnosis reports
- AND the summary is strictly bounded to $\le 15$ lines displaying bug ID, confirmed root cause, verified seam, and artifact pointers
- AND the coordinator concludes its turn with Recommend-and-Stop

#### Scenario: [ERR-GATE-01] Double-verification regression rejection on non-zero exit
- GIVEN a candidate fix that passed within the worker context but fails when re-run on repository HEAD
- WHEN the coordinator executes `repro.sh` during double-verification
- THEN the command exits with non-zero status
- AND the coordinator rejects the resolution, flags the discrepancy between worker report and HEAD reality, and dispatches a remediation worker

#### Scenario: [EDGE-GATE-01] High-volume terminal output truncation to bounded summary
- GIVEN a test runner execution emitting hundreds of lines of compiler warnings or test progress indicators
- WHEN the coordinator formats the chat response
- THEN all terminal standard output and error streams are suppressed from the chat transcript
- AND only the final exit code and a 3-line status card are presented to the operator

#### Scenario: [ERR-GATE-02] Prohibited chat dump and raw trace suppression
- GIVEN a coordinator formatting the completion message after successful double-verification
- WHEN the output formatter attempts to include raw stack traces, verbose test runner stdout, or a summary exceeding 15 lines into chat
- THEN the chat formatting gate intercepts and truncates the transcript
- AND the output is compressed strictly to $\le 15$ lines displaying only bug ID, confirmed root cause, verified seam, and artifact pointers

#### Scenario: [ERR-GATE-03] Reproduction script missing execute permission auto-remediation
- GIVEN a completed Stage 3 fix where `.scratch/diagnostics/<bug-id>/repro.sh` was written without execute permissions (`+x`)
- WHEN the coordinator attempts to run `repro.sh` during the Double-Verification Gate
- THEN the runner detects `PermissionError: [Errno 13] Permission denied`
- AND the coordinator executes `chmod +x` on `repro.sh` and re-runs the verification command rather than failing prematurely

#### Scenario: [EDGE-GATE-02] Working tree state verification and untracked artifact cleanup
- GIVEN uncommitted modifications or unstaged temporary debug files present when entering Stage 3
- WHEN the Double-Verification Gate executes `git status --porcelain` and `git grep '[DEBUG-'`
- THEN the gate asserts that only legitimate fix files and regression tests are modified
- AND if untracked probe files or stray scratch logs exist outside `.scratch/diagnostics/`, the gate halts resolution until the tree is sanitized

---

### Requirement: Mechanical Integrity Evaluator & Plugin Test Suite Verification
The mechanical integrity validator (`scripts/internal/verify_integrity.py`) and pytest suite (`tests/test_bug_diagnoser_swarm.py`) SHALL verify that `/diagnosing-bugs` runbooks, subagent definitions, and orchestration rules strictly enforce the Three-Stage Ephemeral Swarm, Diagnostic Workspace, Attack the Premise, and Probe Registry protocols.

#### Scenario: [EVAL-01] Manifest and integrity validator rule verification
- GIVEN the plugin repository source files
- WHEN `./scripts/verify-plugin-integrity.sh` is executed
- THEN `ManifestValidator` verifies that `skills/diagnosing-bugs/SKILL.md` documents the Three-Stage Ephemeral Swarm, Diagnostic Workspace, Attack the Premise circuit breaker, and probe cleanup gates
- AND `ManifestValidator` verifies that `agents/bug-diagnoser.md` defines the subagent manifest and Attack the Premise circuit breaker schemas
- AND `ManifestValidator` verifies that `rules/subagent-orchestration.md` Trigger C specifies ephemeral subagent dispatch and Three-Tag handoffs

#### Scenario: [EVAL-02] End-to-end bug diagnoser swarm pytest execution
- GIVEN the test suite in `tests/test_bug_diagnoser_swarm.py`
- WHEN pytest executes the bug diagnoser swarm test cases
- THEN all tests pass with 100% clean exit code 0
- AND the tests verify ephemeral worker dispatch, Three-Tag brief generation, circuit breaker halting on 2 failures, and probe registry purge verification

#### Scenario: [ERR-EVAL-01] Manifest validator detection of missing circuit breaker tags
- GIVEN a modification to `skills/diagnosing-bugs/SKILL.md` that accidentally deletes `<shared_premise>` or `<falsification_test>`
- WHEN `verify_integrity.py` executes `validate_track_10_invariants`
- THEN the validator detects the missing schema tags
- AND the validator emits a `TRACK10_CIRCUIT_BREAKER_VIOLATION` error and halts CI with exit code 1

#### Scenario: [EDGE-EVAL-01] Dynamic workspace path resolution and isolation validation
- GIVEN multiple concurrent or sequential bug diagnoses using different bug IDs
- WHEN the integrity suite tests workspace creation
- THEN each diagnostic workspace under `.scratch/diagnostics/<bug-id>/` is verified to be completely isolated
- AND no cross-talk or shared state occurs between distinct bug directories

#### Scenario: [ERR-EVAL-02] Manifest validator detection of missing Three-Stage Swarm rules in Trigger C
- GIVEN a modification to `rules/subagent-orchestration.md` Trigger C that removes references to the Three-Stage Ephemeral Swarm, Stage 1 Isolator, or Three-Tag handoffs
- WHEN `verify_integrity.py` executes `validate_track_34_invariants`
- THEN the validator detects the missing swarm orchestration definitions
- AND the validator emits a `TRACK34_SWARM_ORCHESTRATION_VIOLATION` error and halts CI with exit code 1

#### Scenario: [ERR-EVAL-03] Pytest test execution timeout and hanging process termination
- GIVEN an environment where pytest hangs due to a deadlock in a mock subagent loop
- WHEN `pytest tests/test_bug_diagnoser_swarm.py` executes with a 30-second timeout
- THEN the test runner catches the timeout, terminates hanging subagent processes, and emits a structured failure report with thread stack dumps

#### Scenario: [EDGE-EVAL-02] Concurrent test suite execution state isolation across workers
- GIVEN parallel test execution (`pytest -n auto`) running multiple test cases in `test_bug_diagnoser_swarm.py`
- WHEN tests concurrently create `.scratch/diagnostics/<bug-id>/` workspaces
- THEN each test utilizes unique temporary directories with isolated process environments
- AND no file lock contention or state leakage occurs between concurrent test threads
