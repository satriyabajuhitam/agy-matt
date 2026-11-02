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

Skip phases only when explicitly justified. When exploring the codebase, inspect `GLOSSARY.md` (if present) to anchor mental models of relevant modules, and check `docs/adr/` in the subsystem being touched.

---

## The Iron Invariant: Build the Feedback Loop First

> **"This is the skill. Everything else is mechanical.** If you have a **tight** pass/fail signal for the bug (one that goes red on *this* specific bug), you will find the cause; bisection, hypothesis-testing, and instrumentation all just consume it. If you don't have one, no amount of staring at code will save you."

If you catch yourself reading source code to form theories before a red-capable command exists: **STOP IMMEDIATELY.** Jumping straight to code hypothesizing is the exact cognitive trap this skill is engineered to eliminate.

---

## High-Level Execution Workflow

```mermaid
flowchart TD
    Coord["Pipeline Coordinator (Primary Session)<br/>- Zero Monolithic Debugging Invariant<br/>- Preserves Lean Context Window (< 15k tokens)"]

    Coord -->|Stage 1: invoke_subagent| Isolator["Stage 1: Ephemeral Isolator Worker (bug-diagnoser)<br/>- Fresh Context (0 Prior Tokens)<br/>- Workspace: inherit (Physical Disk)<br/>- Builds tight pass/fail loop (< 5s)<br/>- Minimizes to load-bearing elements<br/>- Writes .scratch/diagnostics/<bug-id>/repro.sh"]

    Isolator -->|repro.sh & Minimization Report| Coord

    Coord -->|Stage 2: invoke_subagent (NEW CONTEXT)| Falsifier["Stage 2: Adversarial Hypothesis & Falsification Worker<br/>- Fresh Context (Three-Tag Contract)<br/>- Formulates 3-5 falsifiable predictions<br/>- Injects tagged probes [DEBUG-xxxx] & records in probes.json<br/>- Executes Attack the Premise Circuit Breaker<br/>- Writes .scratch/diagnostics/<bug-id>/diagnosis.md"]

    Falsifier -->|diagnosis.md & Purged Probes| Coord

    Coord -->|Stage 3: invoke_subagent (Opt-in Fix)| Fixer["Stage 3: Opt-in Regression & Fix Worker<br/>- Fresh Context (Three-Tag Contract)<br/>- Writes permanent regression test at verified public seam<br/>- Applies minimal code fix in-place<br/>- Verifies clean test suite exit code 0"]

    Fixer -->|remediation.patch & Test Commit| Coord

    Coord --> Gate["Double-Verification Gate<br/>- Runs repro.sh & full test suite on HEAD<br/>- Verifies git grep '[DEBUG-' is 0<br/>- Bounded Output (<= 15 lines in chat)"]

    Gate --> Done["Resolution / Handoff Summary"]
```

---

## Three-Stage Ephemeral Swarm Execution Runbook

When invoked without flags, `/diagnosing-bugs` operates as a **Three-Stage Ephemeral Swarm**, decoupling the diagnostic burden across isolated subagents to preserve primary conversation context and prevent cognitive bias.

### Step 1: Transition to Pipeline Coordinator Persona ([SWARM-01])
1. When the operator invokes `/diagnosing-bugs` without flags, the primary session transitions to the **Pipeline Coordinator** persona.
2. **Zero Monolithic Debugging Invariant**: Monolithic debugging, speculative code patching, and inline execution of diagnostic probes in the primary session are strictly prohibited.
3. The primary chat session context window remains lean (< 15,000 tokens), preventing Antigravity auto-compaction and memory loss during extended investigations.

### Step 2: Stage 1 — Ephemeral Isolator Worker Dispatch ([SWARM-01])
1. The coordinator dispatches Stage 1 Ephemeral Isolator Worker via `invoke_subagent`:
   - **TypeName**: `"bug-diagnoser"` (or `"self"`)
   - **Role**: `"Bug Isolator"`
   - **Workspace**: `"inherit"`
2. The Stage 1 worker operates in a pristine context window (0 prior tokens). It executes Phase 1 (Build a Feedback Loop) and Phase 2 (Reproduce + Minimise):
   - Constructs a fast (< 5s), deterministic reproduction signal and persists the standalone runner to `.scratch/diagnostics/<bug-id>/repro.sh`.
   - Minimizes the reproduction scenario to load-bearing elements only.
3. **Reproduction Timeout & Harness Handling ([ERR-SWARM-01])**:
   - If candidate diagnostic harness execution exceeds 10 seconds or encounters permission/environment errors, the worker detects the execution timeout.
   - The worker refactors the harness to mock out slow external network boundaries and isolates load-bearing elements to achieve an execution time under 5 seconds.
   - If execution remains non-executable after 2 refactor attempts, the worker halts and returns an empirical diagnostic report requesting environment credentials rather than guessing.
4. **Non-Deterministic Flake Amplification Loop ([EDGE-SWARM-01])**:
   - For intermittent concurrency bugs or flaky race conditions reproducing at less than 10% frequency, the worker applies flake amplification techniques: artificial stress concurrency, tight 100-iteration loops, or micro-timing delays.
   - The worker elevates the empirical reproduction rate to at least 50% before declaring the feedback loop verified.
   - The amplification parameters and loop settings are persisted directly in `.scratch/diagnostics/<bug-id>/repro.sh`.

### Step 3: Stage 2 — Adversarial Hypothesis & Falsification Worker Dispatch ([SWARM-01], [SWARM-02])
1. Upon Stage 1 completion, the coordinator dispatches Stage 2 Adversarial Hypothesis & Falsification Worker via `invoke_subagent`:
   - **TypeName**: `"self"`
   - **Role**: `"Adversarial Hypothesis & Falsification Worker"`
   - **Workspace**: `"inherit"`
   - Operates in a distinct subagent with a pristine context window (0 prior tokens).
2. **Prohibition of Cross-Stage Subagent Conversation Reuse ([ERR-SWARM-03], [EPHM-02])**:
   - The coordinator is strictly barred from sending instructions via `send_message` to the Stage 1 subagent ID.
   - The coordinator MUST spawn a brand-new subagent instance via `invoke_subagent` with a clean conversation ID and 0 prior tokens.
   - If an attempt to message a prior subagent across stages is detected, the runtime halts the operation citing `[EPHM-02]`.
3. **Three-Tag State Handoff Contract ([SWARM-02])**:
   - The coordinator structures the handoff brief using the standardized Three-Tag Contract enclosing `<original_symptom>`, `<repro_command>`, and `<instructions>`:
     ````markdown
     <original_symptom>
     [Symptom, error payload, or user report without dumping raw terminal traces]
     </original_symptom>

     <repro_command>
     [Deterministic reproduction command or .scratch/diagnostics/<bug-id>/repro.sh]
     </repro_command>

     <instructions>
     [Formulate 3 to 5 ranked falsifiable predictions, inject tagged probes [DEBUG-xxxx], and record findings to .scratch/diagnostics/<bug-id>/diagnosis.md]
     </instructions>
     ````
   - The handoff brief passes explicit disk paths to diagnostic artifacts without dumping raw terminal traces or intermediate stdout into chat.
4. **Three-Tag Handoff Schema Validation ([ERR-SWARM-02])**:
   - Prior to `invoke_subagent`, the handoff schema validator intercepts the brief.
   - If `<repro_command>` is omitted, `<original_symptom>` is empty, or if the brief contains raw terminal traces (e.g. ANSI escape codes, stack traces, failure dumps) or raw session prompts in `<repro_command>`, the coordinator halts dispatch, rejects the incomplete payload with an invalid schema error, and re-extracts the required tags from disk, ensuring no subagent is spawned with corrupted or missing context.
5. **Hypothesis Formulation & Falsification (Phase 3 & 4)**:
   - Stage 2 ingests the brief, formulates 3 to 5 ranked falsifiable predictions, and records findings to `.scratch/diagnostics/<bug-id>/diagnosis.md`.
   - Injects uniquely tagged debug probes (`[DEBUG-xxxx]`), records them in `probes.json`, runs `repro.sh`, and validates observed runtime evidence against predictions.
   - If two consecutive attempts fail, the Attack the Premise Circuit Breaker trips immediately.
   - Purges all injected probes before concluding stage execution.

### Step 4: Stage 3 — Opt-in Regression & Fix Worker Dispatch
1. The coordinator dispatches Stage 3 Opt-in Regression & Fix Worker (`spec-implementer`, `Role: "Regression & Fix Worker"`, `Workspace: "inherit"`) with fresh context.
2. The worker executes Phase 5 (Fix + Regression Test):
   - Writes a permanent regression test at the verified public architectural seam.
   - Applies the minimal production code fix in-place.
   - Verifies clean test suite exit code 0 and compiler checks (`tsc --noEmit`).

### Step 5: Double-Verification Gate & Bounded Summary ([GATE-01], [GATE-02])
1. **Primary Coordinator Double-Verification Execution ([GATE-01])**:
   - The coordinator executes `.scratch/diagnostics/<bug-id>/repro.sh` in the primary terminal and asserts clean exit code 0.
   - The coordinator executes the targeted test runner command and typechecker (`tsc --noEmit`), asserting exit code 0.
   - The coordinator executes `git grep '[DEBUG-'`, asserting zero probe occurrences in tracked files.
2. **Double-Verification Regression Rejection on Non-Zero Exit ([ERR-GATE-01])**:
   - If a candidate fix that passed within the worker context fails when re-run on repository HEAD, `repro.sh` exits with non-zero status.
   - The coordinator rejects the resolution, flags the discrepancy between worker report and HEAD reality, and dispatches a remediation worker.
3. **Reproduction Script Permission Auto-Remediation ([ERR-GATE-03])**:
   - If `repro.sh` was written without execute permissions (`+x`), the runner detects `PermissionError: [Errno 13] Permission denied`.
   - The coordinator executes `chmod +x` on `repro.sh` and re-runs the verification command rather than failing prematurely.
4. **Working Tree State Verification & Stray Artifact Cleanup ([EDGE-GATE-02])**:
   - The coordinator executes `git status --porcelain` and `git grep '[DEBUG-'`.
   - The gate asserts that only legitimate fix files and regression tests are modified.
   - If untracked probe files or stray scratch logs exist outside `.scratch/diagnostics/`, the gate halts resolution until the tree is sanitized.
5. **Bounded Chat Transcript Summary & Recommend-and-Stop ([GATE-02])**:
   - When the coordinator renders the completion message in the primary chat, the chat summary MUST NOT dump raw stack traces, terminal test logs, or full diagnosis reports.
   - The summary is strictly bounded to $\le 15$ lines displaying bug ID, confirmed root cause, verified seam, and artifact pointers.
   - The coordinator concludes its turn with Recommend-and-Stop.
6. **High-Volume Terminal Output Truncation to Bounded Summary ([EDGE-GATE-01])**:
   - When a test runner execution emits hundreds of lines of compiler warnings or test progress indicators, all terminal standard output and error streams are suppressed from the chat transcript.
   - Only the final exit code and a 3-line status card are presented to the operator.
7. **Prohibited Chat Dump & Raw Trace Suppression ([ERR-GATE-02])**:
   - If the output formatter attempts to include raw stack traces, verbose test runner stdout, or a summary exceeding 15 lines into chat, the chat formatting gate intercepts and truncates the transcript.
   - The output is compressed strictly to $\le 15$ lines displaying only bug ID, confirmed root cause, verified seam, and artifact pointers.
8. **Downstream Phase Routing ([ROUT-01])**:
   - Following Double-Verification Gate clearance, the Pipeline Coordinator formulates the authoritative downstream handoff recommendation:
     - **Stage 3 Fix Applied on HEAD**: When production source files and regression tests have been modified and verified on HEAD, recommend downstream code review:
       ```bash
       /code-review
       ```
       Providing a ready-to-run starter prompt referencing the diagnostic context: `/code-review --context .scratch/diagnostics/<bug-id>/`. Followed by `/security-audit` (Phase 6) and `/pr` (Phase 7).
     - **Observational Scope (`--diagnose-only`)**: When root cause is isolated without source code modifications, recommend implementation:
       ```bash
       /diagnosing-bugs <symptom> # without --diagnose-only to apply fix
       # or
       /implement <ticket-path>
       ```
     - **Architectural Seam Finding ([SEAM-02])**: When defect cannot be cleanly guarded without private mocks and `seam-finding.md` was authored, recommend module deepening:
       ```bash
       /improve-codebase-architecture --context .scratch/diagnostics/<bug-id>/seam-finding.md
       ```
9. **Recommend-and-Stop & Airgap Preservation ([ROUT-02], [AIRGAP-01], [AIRGAP-03])**:
   - Upon gate clearance and emission of the bounded summary card, the coordinator halts execution immediately under **Recommend-and-Stop**.
   - The coordinator is **strictly prohibited from autonomously crossing into `/code-review`, `/security-audit`, or `/pr` without explicit operator instruction** ([AIRGAP-01], [AIRGAP-03]).
   - Roadmaps or downstream steps in diagnostic findings are informational only; crossing any phase boundary requires explicit operator commands.


---

## Execution Scopes

`/diagnosing-bugs` provides three distinct execution scopes to balance diagnostic rigor with operational agility:

### 1. Default Lifecycle: Three-Stage Ephemeral Swarm
When invoked without scope flags (`/diagnosing-bugs <symptom>`), the skill executes the full 3-stage lifecycle: Stage 1 (Reproduction) $\to$ Stage 2 (Hypothesis & Falsification) $\to$ Stage 3 (Opt-in Regression & Fix) $\to$ Double-Verification Gate.

### 2. Observational Scope: `--diagnose-only` ([SCOPE-01])
For scenarios where the operator requires deep root cause analysis and a validated reproduction harness without permitting autonomous source code modifications:
1. **Invocation**: Operator invokes `/diagnosing-bugs --diagnose-only`.
2. **Execution Flow**: The coordinator executes Stage 1 (Reproduction) followed by Stage 2 (Hypothesis & Falsification).
3. **Immediate Halt**: Upon Stage 2 completion and probe cleanup, the coordinator halts execution immediately.
4. **Zero Source Mutation**: The coordinator delivers verified `.scratch/diagnostics/<bug-id>/repro.sh` and `diagnosis.md` to the operator without modifying application source files and is barred from creating git commits.
5. **Phase Conclusion**: The coordinator concludes its turn with **Recommend-and-Stop**.
6. **Read-Only Filesystem Handling ([ERR-SCOPE-02])**:
   - If an operator invokes `/diagnosing-bugs --diagnose-only` in a read-only directory or non-writable container environment, attempts by Stage 1 to initialize `.scratch/diagnostics/<bug-id>/` and write `repro.sh` raise an `OSError` or permission denied error (`EACCES`).
   - The diagnostic engine catches the write failure and aborts cleanly with exit code 1.
   - The coordinator emits an actionable diagnostic error indicating the target scratch directory is non-writable without crashing or hanging.

### 3. Direct Mode Bypass: `--direct` ([SCOPE-02])
For obvious, deterministic 1-line regressions, trivial syntax errors, or simple typos:
1. **Invocation**: Operator invokes `/diagnosing-bugs --direct`.
2. **Primary Session Execution**: The coordinator executes the diagnostic and repair cycle directly in the primary session without spawning background subagents.
3. **Circuit Breaker Enforcement ([EDGE-SCOPE-02])**:
   - The coordinator enforces the 2-failure circuit breaker on any patch attempt in the primary session.
   - If two consecutive patch attempts in the primary session fail against the test command, the coordinator halts code edits immediately, declaring circuit breaker trip.
   - The coordinator transitions out of direct mode, writes the underlying hidden assumption to `<shared_premise>` in `.scratch/diagnostics/<bug-id>/diagnosis.md`, and prompts the operator via `ask_question`.
4. **Verification**: The coordinator verifies the fix against `repro.sh` and compiler checks (`tsc --noEmit` / test suites) before concluding.
5. **Session Lock Isolation ([EDGE-SCOPE-03])**:
   - When a diagnostic session is running under `/diagnosing-bugs --direct` in the primary session, the coordinator enforces a session mutex lock (`.scratch/diagnostics/.lock`).
   - If an external trigger attempts to spawn a parallel background diagnostic swarm on the same workspace, the second invocation is queued or rejected with a clean concurrency warning preventing conflicting file mutations.

### 4. Mutually Exclusive Flag Validation ([ERR-SCOPE-01])
- The CLI argument validator strictly enforces mutual exclusivity: `--diagnose-only` (read-only diagnosis) and `--direct` (in-place repair) are mutually exclusive.
- If an operator runs `/diagnosing-bugs --diagnose-only --direct`, the validator rejects the command with exit code 2 and emits a clear schema validation error.
- No diagnostic workspace or subagents are initialized upon rejection.

---

## Redaction Protocol

This skill requires executing commands, inspecting outputs, and generating artifacts. **Redact every secret before outputting**:
1. Replace private tokens, keys, passwords, and authorization headers with `<REDACTED>`.
2. Anchor feedback loops against environment variables (e.g. `$API_SECRET`, `$AUTH_TOKEN`) so credentials remain in the shell environment rather than in transcripts or logs.
3. For network traces and payloads, quote only the lines that carry diagnostic signal.
4. If redacted output lacks sufficient context to diagnose the problem, explain why and request explicit developer clarification.

---

## Phase 1: Build a Feedback Loop

Spend disproportionate effort here. Refuse to guess. Construct a feedback loop using one of the 10 archetypes detailed in [FEEDBACK-LOOPS.md](references/FEEDBACK-LOOPS.md), prioritized in roughly this order:

1. **Failing Test at Nearest Seam**: Unit, integration, or contract test exercising the exact symptom.
2. **Curl / HTTP Script**: Targeted request against running local development server.
3. **CLI Invocation with Fixture**: Running binary/script with sample input, diffing stdout against known good snapshot.
4. **Headless Browser Script**: Playwright/Puppeteer script asserting on DOM state, console errors, or network responses.
5. **Replay Captured Trace**: Replaying saved JSON payload, webhook body, or event trace in isolation.
6. **Throwaway Minimal Harness**: Isolated runner script in `.scratch/` mocking external services.
7. **Property / Fuzzing Loop**: Generating 100–1000 randomized inputs to expose state boundary failures.
8. **Automated Bisection Harness**: `git bisect run <script>` between known good and bad commits.
9. **Differential Loop**: Executing identical inputs across old vs new versions and diffing outputs.
10. **HITL Bash Script**: When human physical interaction or authentication is unavoidable, drive the developer systematically using [hitl-loop.template.sh](scripts/hitl-loop.template.sh).

### Tighten the Loop
Treat the feedback loop as an engineering product:
- **Make it fast**: Seconds, not minutes. Skip unrelated initialization, mock network boundaries, narrow test scope.
- **Make the signal sharp**: Assert on the precise symptom or error payload, not a generic "didn't crash" exit code.
- **Make it deterministic**: Freeze time (`vi.useFakeTimers()`), seed pseudorandom generators, isolate filesystem state.

### Non-Deterministic & Flaky Bugs
The objective is not an elusive 100% clean reproduction, but a **high reproduction rate** (≥ 50%).
- Loop the trigger 100 times in parallel.
- Apply concurrency stress.
- Narrow timing windows or inject artificial sleep delays around suspected race conditions.
- A 50% flake rate is systematically debuggable; a 1% flake rate is not. Keep increasing the rate until it is debuggable.

### When You Genuinely Cannot Build a Loop
Stop immediately. Never proceed to hypothesizing without a loop. Present what was attempted and trigger an interactive modal (`ask_question`) requesting:
- Access to an environment where the bug reliably occurs.
- A sanitized, redacted trace artifact (HAR file, memory dump, network log with timestamps).
- Permission to add temporary production/staging telemetry probes.

### Phase 1 Completion Gate
Phase 1 is complete only when you can name **one command** that you have **already executed at least once** (showing redacted invocation and output) that is:
- [ ] **Red-capable**: Fails on the exact symptom described by the developer, and will go green once resolved.
- [ ] **Deterministic**: Consistent pass/fail verdict (or pinned high reproduction rate for concurrency bugs).
- [ ] **Fast**: Runs in seconds, not minutes.
- [ ] **Agent-runnable**: Unattended execution (or structured via `hitl-loop.template.sh`).

---

## Phase 2: Reproduce + Minimise

Run the loop and verify it fails with the exact failure mode reported by the developer:
1. **Confirm the Symptom**: Ensure the failure matches the user's report, not an adjacent or unrelated error.
2. **Minimise to Load-Bearing Elements**:
   - Strip away inputs, caller parameters, configuration flags, and data payloads **one at a time**.
   - Re-run the loop after each cut.
   - Retain only what is strictly necessary to trigger the failure.
3. **Premise Examination During Minimisation**:
   - Every cut tests an implicit premise regarding which inputs, configurations, or modules are load-bearing.
   - If repeated cuts produce contradictory failures or fail to reproduce, immediately inspect the baseline assumptions about which component is failing.
4. **Phase 2 Completion Gate**:
   - Every remaining element in the scenario is **load-bearing** (removing any one element causes the loop to pass).

---

## Phase 3: Hypothesise

Generate **3 to 5 ranked hypotheses** before testing any of them. Formulating only one hypothesis anchors thinking on the first plausible idea.

### Falsifiable Hypothesis Template
Every hypothesis must make an explicit, testable prediction:
> *"If `<root-cause-X>` is the cause, then `<changing variable Y>` will make the bug disappear / `<changing variable Z>` will make it worse."*

If you cannot articulate the prediction, it is mere speculation—discard or sharpen it.

### Interactive Checkpoint
Surface the ranked hypothesis list to the developer via `ask_question`:
```markdown
Ranked Diagnostic Hypotheses:
1. [Recommended] State cache invalidation race condition in queue poller.
2. Unhandled null payload in nested filter parser.
3. Database connection pool exhaustion during concurrent sync calls.
```
Developers frequently possess domain context that re-ranks hypotheses immediately. If the developer is away, proceed testing in ranked order.

### The Attack the Premise Circuit Breaker (2-Failure Invariant)

Debugging agents frequently enter looping repair cycles because multiple sequential patches share the same unexamined false premise (e.g., assuming an object is null at call site A when it was dropped at boundary B, or assuming an asynchronous event completed when it was swallowed silently).

> **The 2-Failure Circuit Breaker**:
> If **two consecutive fix attempts or hypothesis predictions fail** against the same deterministic regression test command (`exit code != 0`), the circuit breaker trips immediately.
>
> **A third patch attempt is STRICTLY PROHIBITED.** The agent is forbidden from writing, modifying, or iterating on code fixes until the underlying premise is explicitly isolated and empirically falsified.

#### The Circuit Breaker Protocol:
1. **Two-Failure Trigger ([CB-01])**:
   - When Attempt 1 fails (`exit code != 0`) and a subsequent Attempt 2 on the same test command also fails (`exit code != 0`), the circuit breaker trips immediately.
   - The worker is strictly barred from writing, modifying, or iterating on code fixes.
   - The worker halts all code edits and extracts the underlying assumption into a `<shared_premise>` block:
     ````markdown
     <shared_premise>
     [Explicit statement of the underlying assumption or mental model common to both failed attempts.
     What did both patches assume to be true about data flow, execution order, state mutation, or API contracts?]
     </shared_premise>
     ````
2. **Premise Falsification & Human Escalation on Deadlock ([CB-02])**:
   - The worker formulates and executes a targeted `<falsification_test>`:
     ````markdown
     <falsification_test>
     [Command, tagged probe [DEBUG-xxxx], or targeted assertion executed to directly prove or disprove this premise]
     [Observed empirical output / runtime trace]
     [Verdict: FALSIFIED | CONFIRMED | UNRESOLVED_ERROR]
     </falsification_test>
     ````
   - If the falsification probe proves the shared premise is **FALSIFIED**: The worker discards prior hypotheses anchored to that premise and pivots to fresh hypotheses based on empirical evidence.
   - If the premise deadlocks or all ranked hypotheses are exhausted: The worker yields to the coordinator, and the coordinator escalates to the operator via `ask_question` presenting the empirical findings and asking for architectural clarification.
3. **Third Speculative Patch Attempt Prohibition & Hard Abort ([ERR-CB-01])**:
   - When an agent attempts to edit source code for a third patch without outputting `<shared_premise>` and executing `<falsification_test>`, the execution runtime aborts the modification tool call.
   - The coordinator emits an invariant violation alert citing [ADR 0038] and terminates the rogue worker.
4. **Confirmed Premise with Persistent Concurrency Deadlock ([EDGE-CB-01])**:
   - When `<falsification_test>` yields CONFIRMED for the shared premise, but the underlying failure is driven by an unmanaged environmental race condition or database lock, the worker notes that the premise is valid but execution fails due to environmental state concurrency.
   - The worker isolates the concurrency lock in `diagnosis.md` and generates an environment-isolated test harness rather than altering business domain logic.
5. **Malformed Circuit Breaker XML Payload Rejection ([ERR-CB-02])**:
   - If a worker outputs an unclosed `<shared_premise>` tag or omits the mandatory `<falsification_test>` block with `Verdict:`, the coordinator schema validator rejects the completion report.
   - The coordinator instructs the worker to reformat the circuit breaker payload strictly adhering to the schema before proceeding.
6. **Falsification Probe Timeout or Unhandled Exception ([ERR-CB-03])**:
   - When a falsification probe command hangs, exceeds a 10-second timeout, or encounters an uncaught runtime exception, the execution harness catches the timeout or crash signal.
   - The worker records `Verdict: UNRESOLVED_ERROR` in `diagnosis.md`, documenting the process failure without hanging indefinitely.
7. **Multiple Component Circuit Breaker Trigger Across Distributed Boundaries ([EDGE-CB-02])**:
   - In a multi-service defect where fix attempts fail sequentially across both an API gateway and an event worker on the same reproduction command, the coordinator aggregates the failure counter across both component attempts.
   - The circuit breaker trips immediately, barring a third attempt across any component until the shared distributed premise is falsified.

---

## Phase 4: Instrument

Execute probes mapped directly to the predictions established in Phase 3. **Change only one variable at a time.**

### Diagnostic Workspace Contract ([DISK-01])
All diagnostic artifacts SHALL be encapsulated under `.scratch/diagnostics/<bug-id>/`:
- The engine initializes `.scratch/diagnostics/<bug-id>/` containing `repro.sh`, `diagnosis.md`, and `probes.json` (and `remediation.patch` during fix stages).
- All temporary scratch logs, trace captures, and patch diffs are written strictly inside `.scratch/diagnostics/<bug-id>/`.
- No scratch files or temporary scripts are placed in repository root or source directories (`src/`, `lib/`, etc.).
- **Workspace Disk Exhaustion Recovery ([ERR-DISK-01])**: If disk space is exhausted (`ENOSPC`) during probe trace logging, the write operation catches `OSError: [Errno 28] No space left on device`. The worker halts trace streaming, truncates trace logs to the last 10 critical lines, and preserves core diagnostic findings.

### Probe Registry Protocol ([DISK-02])
All temporary debug log statements injected into code SHALL be registered in `probes.json` and mechanically purged prior to resolution:
- When Stage 2 tests hypotheses via runtime instrumentation, the worker injects tagged log statements (`[DEBUG-xxxx]`) into application source files.
- The worker records each probe tag, file path, and line number in `.scratch/diagnostics/<bug-id>/probes.json`.
- **Non-Colliding Probe Tag Generation ([EDGE-PROBE-02])**: Parallel subagent workers or concurrent investigations derive unique, non-colliding probe IDs using UUID-based or nanosecond-timestamped tags (`[DEBUG-<uuid8>]`). Each worker registers its probes in its isolated `.scratch/diagnostics/<bug-id>/probes.json` without cross-worker collision.
- **Multi-File Reverse-Line Order Purge ([EDGE-PROBE-01])**: When injecting multiple distinct probes across three different source files (or multiple probes in the same file), `probes.json` records an array of entries mapping each unique tag to its file and initial line anchor. During cleanup, the worker purges probes using `replace_file_content` in reverse line order to prevent line-offset corruption across multiple edits in the same file.
- **Corrupted Registry Fallback Scan ([ERR-PROBE-02])**: If `.scratch/diagnostics/<bug-id>/probes.json` is corrupted with malformed JSON or missing required fields (`tag`, `file`, `line`), the parser detects the schema validation failure. The engine falls back to a deterministic fallback regex scan (`git grep -n '\[DEBUG-[a-zA-Z0-9_-]\+\]'`) across tracked repository files, purges all discovered probes, restores valid JSON formatting to `probes.json`, and confirms zero remaining probes.
- **Double-Verification Purge Gate ([ERR-PROBE-01])**: Prior to stage conclusion, the worker removes all registered probes and the gate executes `git grep '[DEBUG-'`. If an unpurged probe is detected, the gate rejects stage completion with exit code 1, emitting an error with the offending file and line. The coordinator blocks ticket resolution until the probe is completely purged.

### Tool Hierarchy:
1. **Targeted Unit / Function Breakpoints**: REPL inspection where available.
2. **Targeted Tagged Logs**: Place logs strictly at the boundaries that differentiate hypotheses. Never log everything indiscriminately.
3. **Unique Log Tagging**: Tag every temporary probe with a unique prefix, e.g.:
   ```typescript
   console.log('[DEBUG-e8a1] Poller state before lock:', state);
   ```
   Tagged logs enable clean, single-command cleanup in Phase 6.

### Performance Regressions:
Do not rely on print logs for performance investigations. Establish baseline metrics (timing harness, `performance.now()`, query execution plan, profiler), bisect the offending commit or function, and measure empirically.

---

## Phase 5: Fix + Regression Test

Write the regression test **before the fix**, but only at a **correct seam**.

### Public Architectural Seam Validation Protocol ([SEAM-01])
A correct seam exercises the bug pattern as it occurs at the real call site. Permanent regression tests must exercise defects strictly at legitimate public module entrypoints and public exports:
- **Legitimate Public Module Seam Validation ([SEAM-01])**: The regression test imports only public module entrypoints and public exports, verifying the defect against user-observable inputs and outputs without mocking internal private functions or classes. Regression tests are prohibited from importing unexported symbols or importing from internal/private directories (e.g. `_internal`, `internal/`).
- **Shallow Private Function Mocking Detection and Rejection ([ERR-SEAM-01])**: When a candidate regression test attempts monkey-patching or shallow private function mocking of unexported private methods or properties (e.g. `jest.spyOn(module, '_private')`, `mock.patch('module._private')`, `monkeypatch.setattr(mod, '_private')`, `setattr(obj, '_private')`, bracket private accesses `obj['_secret']`, `#privateField`, type cast bypasses `(obj as any)._private`), the seam validator flags the internal mock as a violation of Total TypeScript and architectural standards. The validator rejects the test, requiring the worker to elevate the seam to the nearest public module boundary.
- **Greenfield Module Seam Discovery ([EDGE-SEAM-01])**: When a bug occurs in an area of the codebase lacking existing automated test infrastructure, Stage 3 identifies the nearest public interface contract, scaffolds the test file in `tests/`, and documents the new public seam in `diagnosis.md` before applying the minimal production fix.
- **Circular Dependency at Public Interface Seam ([ERR-SEAM-03])**: If a candidate regression test fails to compile due to an upstream circular dependency, circular import, or missing barrel export (`index.ts`), the seam validator isolates the circular module graph. The worker documents the import blockage in `seam-finding.md` as an architectural hazard rather than introducing a private relative mock.
- **Multi-Module Boundary Conflict Resolution ([EDGE-SEAM-02])**: When a defect spans interdependent packages with conflicting entrypoints, Stage 3 selects the highest consumer-facing boundary encompassing both packages, documenting why lower-level isolated unit tests are insufficient to prevent cross-package regressions.

### Architectural Seam Finding & Module Deepening Escalation ([SEAM-02])
If an agent discovers that a defect cannot be reproduced or guarded without accessing private functions or mocking internal implementation details:
- **Refuse Shallow Mocks**: The worker refuses to author a shallow internal unit test that provides false confidence.
- **Record Architectural Seam Finding ([SEAM-02])**: The worker writes an Architectural Seam Finding to `.scratch/diagnostics/<bug-id>/seam-finding.md` detailing the shallow module interface and proposed deep module seam.
- **Malformed Architectural Seam Finding Rejection ([ERR-SEAM-02])**: If the artifact omits the mandatory shallow module analysis, private mock justification, or proposed deep module interface contract, the seam validation gate rejects the artifact as incomplete. The worker must supply the complete architectural analysis before proceeding.
- **Handoff Escalation**: The coordinator recommends handoff to [`improve-codebase-architecture`](../improve-codebase-architecture/SKILL.md) and concludes the turn with **Recommend-and-Stop**.

### Execution Cycle & Circuit Breaker Gate:
1. Convert the minimised repro into a permanent regression test at the verified seam.
2. Run the test and confirm it fails (red).
3. Apply targeted code fix (Attempt 1).
4. Run the test command:
   - If green: proceed to Step 5.
   - If red (Attempt 1 fails): Analyze failure output, refine fix, and apply Attempt 2.
   - If red again (Attempt 2 fails on the same test command):
     **CIRCUIT BREAKER TRIPPED.** Stop editing code immediately. A third patch attempt is STRICTLY PROHIBITED.
     Halt execution, invoke the Attack the Premise protocol in Phase 3, record `<shared_premise>`, and execute a `<falsification_test>` before modifying any more code.
5. Re-run the original Phase 1 feedback loop against the un-minimised scenario to confirm the end-to-end fix.

---

## Phase 6: Cleanup & Document

Verify all checklist items before declaring diagnosis complete:

- [ ] **Original Loop Green ([GATE-01])**: The reproduction script `.scratch/diagnostics/<bug-id>/repro.sh` re-executed on repository HEAD passes cleanly in the primary terminal with exit code 0.
- [ ] **Regression Test & Typechecking Passing ([GATE-01])**: Permanent regression test committed at the validated seam and `tsc --noEmit` exits code 0.
- [ ] **Probes Purged ([GATE-01], [EDGE-GATE-02])**: `git grep '[DEBUG-'` returns zero results in tracked files.
- [ ] **Working Tree Sanitized ([EDGE-GATE-02])**: `git status --porcelain` confirms only legitimate fix files and regression tests are modified; no untracked probe files or stray scratch logs exist outside `.scratch/diagnostics/`.
- [ ] **Scratch Harnesses Cleaned**: Any throwaway scripts outside `.scratch/diagnostics/` removed.
- [ ] **Bounded Chat Summary ([GATE-02], [EDGE-GATE-01], [ERR-GATE-02])**: Chat transcript summary is strictly bounded to $\le 15$ lines displaying bug ID, confirmed root cause, verified seam, artifact pointers, and concluding with Recommend-and-Stop, with all raw terminal stdout/stderr suppressed.
- [ ] **Downstream Phase Routing & Airgap Preservation ([ROUT-01], [ROUT-02], [AIRGAP-01], [AIRGAP-03])**: Output bounded summary card with downstream recommendation (/code-review -> /security-audit -> /pr for fix, /diagnosing-bugs or /implement for diagnose-only, /improve-codebase-architecture for seam findings) and conclude under Recommend-and-Stop without autonomous phase transitions.

---

## Common Rationalizations

Bug diagnosis is the phase most susceptible to cognitive shortcuts and premature hypothesizing. Rebuff these rationalizations immediately:

| Rationalization | Rebuttal / Hard Invariant |
| :--- | :--- |
| *"I can see the bug in the code; I don't need to build a reproducible feedback loop."* | **Stop immediately.** Reading code to guess causes without a red-capable command is the primary failure mode of automated debugging. You must establish a reproducible pass/fail command first. |
| *"The bug is flaky, so writing a deterministic test is impossible."* | **Flakiness can be bounded.** Increase iterations (e.g. 100 runs), inject concurrency stress, or freeze timing windows (`vi.useFakeTimers()`). A 50% reproduction rate is debuggable; guessing is not. |
| *"I can leave `[DEBUG-xxxx]` log statements in place for future observability."* | **Zero probe pollution.** Debug probes are temporary diagnostic instruments. All `[DEBUG-xxxx]` logs must be completely purged before declaring the ticket resolved. |
| *"The fix is obvious, so I'll apply it now and write a regression test afterwards."* | **Premature fix fallacy.** Applying fixes before locking in a failing regression test risks fixing the symptom rather than the root cause and provides no proof that the regression is prevented. |
| *"No existing test file covers this module, so I'll skip adding a regression test."* | **Every bug fix requires an automated regression guard.** If no test seam exists, log an architectural finding for interface deepening, but construct an integration test at the nearest public boundary. |
| *"Attempt 2 failed, but I have another quick tweak to try for Attempt 3."* | **Attack the Premise circuit breaker tripped.** Two consecutive failures on the same test command indicate both attempts share an unexamined false premise. Writing a third patch attempt is strictly forbidden. Isolate the `<shared_premise>` and execute a targeted `<falsification_test>` probe before proceeding. |
| *"The worker subagent reported the fix passed, so I don't need to re-run repro.sh on HEAD."* | **Double-Verification Gate violation ([GATE-01], [ERR-GATE-01]).** Never trust worker reports blindly. The primary coordinator must independently re-run `repro.sh` and targeted test suites on repository HEAD in the primary terminal to prevent phantom resolutions. |
| *"Dumping the full test output and stack trace into chat is helpful for debugging context."* | **Chat context pollution & bounded output violation ([GATE-02], [ERR-GATE-02]).** Chat transcripts must remain lean (< 15,000 tokens). Raw stdout, stderr, and stack traces must be suppressed; summary is strictly bounded to $\le 15$ lines with artifact pointers. |

---

## Red Flags

Halt diagnosis and re-examine state if any of these red flags are observed:

- Hypothesizing root causes or proposing code modifications before executing a command that fails on the bug.
- Executing feedback loop commands that take minutes rather than seconds, slowing diagnostic iteration.
- Testing multiple variables simultaneously during probe instrumentation rather than isolating single variables.
- Leaving `[DEBUG-xxxx]` probe strings in repository source files (`git grep '[DEBUG-'` must return zero results).
- Claiming a bug is resolved without verifying that the original Phase 1 feedback loop command now passes cleanly (green).
- Attempting a third bug patch after two consecutive test failures on the same command without writing down the `<shared_premise>` and executing a `<falsification_test>`.
- Declaring bug resolved without independently executing `repro.sh`, targeted test suite, and `tsc --noEmit` on repository HEAD in the primary terminal ([GATE-01]).
- Dumping raw stack traces, compiler output, or terminal progress logs exceeding 15 lines into the primary chat session ([GATE-02], [ERR-GATE-02]).
- Leaving untracked probe files or scratch logs outside `.scratch/diagnostics/` when verifying working tree status ([EDGE-GATE-02]).


