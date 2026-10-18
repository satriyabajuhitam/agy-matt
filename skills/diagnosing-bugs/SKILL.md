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

Skip phases only when explicitly justified. When exploring the codebase, inspect `GLOSSARY.md` (if present) to anchor mental models of relevant modules, and check `docs/adr/` in the subsystem being touched.

---

## The Iron Invariant: Build the Feedback Loop First

> **"This is the skill. Everything else is mechanical.** If you have a **tight** pass/fail signal for the bug (one that goes red on *this* specific bug), you will find the cause; bisection, hypothesis-testing, and instrumentation all just consume it. If you don't have one, no amount of staring at code will save you."

If you catch yourself reading source code to form theories before a red-capable command exists: **STOP IMMEDIATELY.** Jumping straight to code hypothesizing is the exact cognitive trap this skill is engineered to eliminate.

---

## High-Level Execution Workflow

```mermaid
flowchart TD
    START["Bug Reported / Diagnostic Triggered"] --> REDACT["Redaction Protocol<br/>(Sanitize tokens, use env vars, quote signal only)"]
    REDACT --> P1["Phase 1: Build a Feedback Loop<br/>(Failing test, curl, CLI snapshot, trace replay, or HITL)"]
    P1 -->|Loop Red & Tight| P2["Phase 2: Reproduce + Minimise<br/>(Shrink to load-bearing elements only)"]
    P1 -->|Cannot Build Loop| P1_BLOCKED["Escalate to User via ask_question<br/>(Env access, HAR/dump, or telemetry probes)"]
    P2 --> P3["Phase 3: Hypothesise<br/>(Draft 3-5 ranked falsifiable predictions)"]
    P3 --> P3_GATE["Interactive Checkpoint via ask_question<br/>(Developer confirms or re-ranks hypotheses)"]
    P3_GATE --> P4["Phase 4: Instrument<br/>(Tagged probes [DEBUG-xxxx], test one variable at a time)"]
    P4 --> P5["Phase 5: Fix + Regression Test<br/>(Write test at correct seam -> Apply fix -> Verify green)"]
    P5 -->|2 Consecutive Failures| CB["Attack the Premise Circuit Breaker<br/>(Isolate &lt;shared_premise&gt; &amp; run &lt;falsification_test&gt;)"]
    CB --> P3
    P5 -->|No Correct Seam Exists| P5_SEAM["Log Architectural Finding<br/>(Route to /improve-codebase-architecture)"]
    P5 --> P6["Phase 6: Cleanup & Document<br/>(Verify original loop green, purge [DEBUG-xxxx], record fix)"]
```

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
1. **Halt Patching**: Immediately stop applying code fixes or editing implementation files.
2. **Isolate the Shared Premise**: Extract and document the hidden assumption that was common to both failed attempts using the `<shared_premise>` block:
   ```markdown
   <shared_premise>
   [Explicit statement of the underlying assumption or mental model common to both failed attempts.
   What did both patches assume to be true about data flow, execution order, state mutation, or API contracts?]
   </shared_premise>
   ```
3. **Execute Falsification Probe**: Formulate and run a targeted probe (tagged log probe `[DEBUG-xxxx]`, standalone assertion spike, or runtime inspection) specifically designed to test whether the shared premise holds:
   ```markdown
   <falsification_test>
   [Command, tagged probe [DEBUG-xxxx], or targeted assertion executed to directly prove or disprove this premise]
   [Observed empirical output / runtime trace]
   [Verdict: FALSIFIED | CONFIRMED]
   </falsification_test>
   ```
4. **Pivot Hypotheses**:
   - If the premise is **FALSIFIED**: Discard all hypotheses anchored to that premise. Formulate 2–3 fresh hypotheses addressing the true observed reality.
   - If the premise is **CONFIRMED**: Re-examine why both implementations failed despite a valid premise, checking for secondary failure modes or environmental side-effects.

---

## Phase 4: Instrument

Execute probes mapped directly to the predictions established in Phase 3. **Change only one variable at a time.**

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

### Seam Validation:
A correct seam exercises the bug pattern as it occurs at the real call site. If the only available seam is too shallow (e.g. an isolated unit test that cannot reproduce the multi-step caller chain), a passing test provides false confidence.

> **Crucial Finding**: If no correct seam exists, **that is an architectural finding**. Document it, flag the need for interface deepening via [`improve-codebase-architecture`](../improve-codebase-architecture/SKILL.md), and proceed with the nearest available integration seam.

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

- [ ] **Original Loop Green**: The initial Phase 1 feedback loop passes cleanly without errors.
- [ ] **Regression Test Passing**: Permanent test committed at the validated seam (or absence of seam documented).
- [ ] **Probes Purged**: All `[DEBUG-...]` instrumentation lines removed (`git grep '[DEBUG-'` returns zero results).
- [ ] **Scratch Harnesses Cleaned**: Any throwaway scripts in `.scratch/` removed or archived.
- [ ] **Root Cause Documented**: The validated hypothesis and rationale recorded clearly in the commit message or PR description for future maintainers.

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

---

## Red Flags

Halt diagnosis and re-examine state if any of these red flags are observed:

- Hypothesizing root causes or proposing code modifications before executing a command that fails on the bug.
- Executing feedback loop commands that take minutes rather than seconds, slowing diagnostic iteration.
- Testing multiple variables simultaneously during probe instrumentation rather than isolating single variables.
- Leaving `[DEBUG-xxxx]` probe strings in repository source files (`git grep '[DEBUG-'` must return zero results).
- Claiming a bug is resolved without verifying that the original Phase 1 feedback loop command now passes cleanly (green).
- Attempting a third bug patch after two consecutive test failures on the same command without writing down the `<shared_premise>` and executing a `<falsification_test>`.

