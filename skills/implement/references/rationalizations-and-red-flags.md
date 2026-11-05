# Implement: Rationalizations and Red Flags Reference

[← Back to implement SKILL.md](../SKILL.md)

This reference document catalogs common model rationalizations and critical red flags during `/implement` execution.

---

## Complete Rationalizations Catalogue

| Rationalization | Rebuttal / Hard Invariant |
| :--- | :--- |
| *"I'll use `as any` temporarily to unblock implementation and fix types later."* | **Zero tolerance on `any`.** Temporary `any` annotations are forgotten debt. Use `unknown` with runtime type narrowing, schema parsing, or generic constraints immediately. |
| *"The plan in the spec is sub-optimal; I should redesign the architecture now."* | **The plan is sealed.** `/implement` exists to deliver settled decisions. Reopening architectural debates mid-ticket destabilizes multi-ticket DAG execution. Deliver the agreed seam or report a blocker. |
| *"Running compiler checks after every change is slow; I'll run `tsc` at the end."* | **Compound error cascade.** Delaying compiler checks accumulates compounding type mismatches that become exponentially harder to isolate. Check types frequently (`tsc --noEmit`). |
| *"This ticket touches sensitive security boundaries, but it is minor so we can skip the code review."* | **Escalated review on risk boundaries is mandatory.** Two-axis review on attack surfaces ensures both Standards and Spec conformance. |
| *"I don't need to run the full test suite since my new test passes."* | **Cross-module regression risk.** Local green does not guarantee global green. Always verify the full test suite before committing changes to the branch. |
| *"I should ask the operator which API return shape or component style they prefer before writing code."* | **Empirical Question Gate.** Strictly prohibited from using `ask_question` for observable technical forks. Resolve empirical ambiguity through rapid prototyping (`/prototype`), test spikes, or benchmarks. Reserve user questioning solely for genuine business/product preferences. |
| *"I can just leave obsolete wrappers and dead code in place while adding new module layers to save time."* | **Subtract-Before-Add Invariant.** Never pile new abstractions over dead code. When executing a `[PRUNE]` or refactoring ticket, eliminating unreferenced exports and obsolete wrappers first prevents cognitive bloat, eliminates downstream confusion, and ensures a clean, verifiable baseline. |
| *"I can invent my own unit test cases rather than binding directly to the Given/When/Then scenarios in the spec."* | **Direct Scenario Binding.** Specification scenarios represent negotiated behavioral contracts. Inventing disconnected unit tests leaves public seam guarantees unverified and causes spec drift. Bind each scenario 1:1 to a failing behavior test first. |
| *"Since the Stage 1 builder reported green, I can skip Stage 2 review and commit immediately even though there are unverified warnings."* | **Adaptive review escalation is mandatory.** While clean leaf tickets bypass Stage 2 review, tickets with unverified warnings, fragile mocks, or attack surface changes must be escalated to the Stage 2 active improvement worker before commit. |
| *"I don't need to run the double-verification terminal command myself if the subagents reported passing tests."* | **Anti-False-Green Invariant & Double-Verification Gate.** Subagents may run in stubs or report false greens. The primary orchestrator must physically execute `./scripts/verify-build.sh` in the primary session and observe exit code 0. |
| *"I'll just write the code directly in this primary session instead of dispatching a subagent because it feels faster."* | **Anti-Monolithic Invariant.** Implementing code directly in the primary session floods the context window with raw traces and file edits, triggering rolling window amnesia. Always delegate to `spec-implementer` unless the user explicitly passed `--direct`. |
| *"The subagent failed twice; I'll let it retry in a loop until it passes."* | **Circuit Breaker Protocol.** 2 consecutive failing cycles means the fundamental premise or seam is flawed. Halt, attack the premise, and report the diagnostic to the developer. |
| *"I should announce that I'm dispatching the subagent before calling the tool, and then send an update once started."* | **Single-Notification Stream Invariant ([ADR 0017](../../../docs/adr/0017-swarm-ux-and-single-notification-stream.md)).** Emitting pre-call chat announcements produces duplicate bubbles and UI stutter. Turn 1 executes silently, relying on Antigravity's native background task card, followed by strictly one verified milestone blockquote in Turn 2. Conversational preambles are strictly banned. |
| *"I should run the tests or check the compiler in the primary session before dispatching the subagent to see if the baseline passes."* | **Zero Primary Session Pre-Execution Invariant ([PRE-01]).** Running test runners, compilers, or build scripts in the primary session before dispatch pollutes the context window with heavy terminal traces and wastes orchestrator budget. All test execution across Red, Green, and Refactor phases belongs strictly in the background subagent. |
| *"I should inspect multiple source files and grep the codebase in the primary session to prepare a deeper prompt."* | **Bounded Pre-Flight File Reading & Fast Turn Dispatch ([PRE-02]).** The primary orchestrator is restricted to reading at most two files (the ticket Markdown file and the anchored spec section) and must invoke `invoke_subagent` on Turn 1 or Turn 2. The background worker in `Workspace: "inherit"` performs deep code exploration. |
| *"Now that this ticket is done and unblocks downstream tickets, I should just recalculate the DAG frontier and implement the next ticket in this same session."* | **Single-Ticket Termination Invariant & Anti-Frontier-Draining ([TERM-01], [TERM-02]).** Execution under `/implement` is strictly bounded to the assigned ticket. Recalculating the DAG frontier and claiming downstream tickets in the same session is categorically forbidden; multi-ticket frontier draining is exclusively reserved for `/implement-spec`. Conclude turn immediately under Recommend-and-Stop and instruct the operator to return to Command Center. |
| *"I should tell the operator what command or ticket to run next."* | **Command Center Prompt Exclusivity ([EXCL-01], [EXCL-02]).** The Command Center session retains exclusive ownership of phase routing decisions and generating execution briefs. Worker sessions must suppress all downstream commands (`/implement <next-ticket>`, `/code-review`, `/security-audit`, `/pr`, `/retro`) and direct the operator to return to the Command Center to report completion. |
| *"I should check peer dependencies or draft prompts for next tickets."* | **Single-Ticket Frontier Boundary Protection ([ERR-EXCL-01]).** Worker agent execution policy blocks downstream prompt generation or peer dependency inspection as a boundary violation. Suppress all speculative downstream commands from chat output and enforce single-ticket scope by restricting completion output exclusively to local ticket resolution. |
| *"Since this is the final ticket in the DAG, I should synthesize the `/code-review` brief or prompt."* | **Final DAG Ticket Resolution Worker Completion ([EDGE-EXCL-01]).** Rejection of downstream phase hopping. When executing the final remaining ticket in a task graph DAG where all peer tickets are resolved, the worker MUST emit its ultra-lean status confirmation directing the operator to report final completion (`"semua tiket selesai"`) to CC, and MUST NOT synthesize `/code-review` briefs or initiate review workflows within the worker tab. |
| *"I can mark the ticket resolved or run `resolve-ticket.sh` as soon as the Stage 1 builder reports green."* | **Stage-Gated Single-Dispatch Invariant ([GATE-01]).** Subagents and intermediate stages are intermediate workers. Premature disk resolution corrupts the feature DAG before independent double-verification passes. Ticket resolution on disk is strictly reserved for Step 5 after Step 4 double-verification exits code 0. |
| *"Stage 2 review dispatch timed out or hit a quota limit; I'll retry in a loop or downgrade to a cheaper model (`flash`)."* | **Fail-Safe Escalation Degradation ([ESC-01], [ADR 0025](../../../docs/adr/0025-dual-mode-improvement-worker-and-graceful-degradation.md)).** Looping retries or downgrading to low-reasoning models causes pipeline deadlocks or hallucinated reviews. Mark `ESCALATION_BYPASSED_TIMEOUT`, append an explicit risk advisory to the ticket completion summary, and advance directly to the Stage 3 Double-Verification Gate in the primary terminal. |

---

## Complete Red Flags Catalogue

Halt implementation immediately if any of these red flags are detected:
- Introducing `any`, double-casting (`as unknown as T`), or blind assertions to silence the TypeScript compiler.
- Unilaterally altering settled schemas, domain terms, or architectural patterns defined in `spec.md` or `GLOSSARY.md`.
- Failing to bind Given/When/Then specification scenarios into TDD Red-phase tests at the public seam, or inventing arbitrary disconnected test cases.
- Staging code without executing both the focused test command and the full project verification suite.
- Committing code while `tsc --noEmit` reports diagnostic warnings or compiler errors.
- Attempting to stage files inside `.scratch/` (ephemeral local state must remain git-ignored).
- Generating downstream ticket prompts or continuing to subsequent unassigned tickets prematurely.
- Invoking `ask_question` for technical, behavioral, or performance decisions that could be resolved empirically through prototyping or test execution.
- Introducing new abstractions, feature logic, or speculative wrappers during a `[PRUNE]` or `[SUBTRACT]` ticket before achieving a verified, green reduced baseline.
- Declaring ticket completion without physically executing `./scripts/verify-build.sh` or `tsc --noEmit && npm test` with exit code 0 in the primary session (Double-Verification Gate).
- Implementing code directly in the primary session without the explicit `--direct` flag (Anti-Monolithic Invariant).
- Skipping the Stage 2 Active Improvement Worker when risk signals or unverified edge cases are detected, or treating Stage 2 as passive read-only commentary instead of in-place remediation.
- Looping retries or downgrading to low-reasoning models (`flash`) upon Stage 2 review dispatch timeout, rate limit, or token quota exhaustion instead of marking `ESCALATION_BYPASSED_TIMEOUT` and advancing to Stage 3 (violates Fail-Safe Escalation Degradation [ESC-01]).
- Allowing subagent retry loops after 2 consecutive failing test cycles instead of tripping the circuit breaker.
- Polling in a loop instead of relying on reactive wakeup via `send_message`.
- Emitting pre-call chat chatter or speculative progress text before tool execution, or adding conversational preambles to milestone blockquotes for Stage 1 (`🚀`), Stage 2 (`🔍`), or Stage 3 (`🛡️`) (violates the Single-Notification Stream Invariant).
- Calling `run_command` with terminal test runners, compilers, linters, or build scripts in the primary session prior to subagent dispatch (violates the Zero Primary Session Pre-Execution Invariant [PRE-01]).
- Reading more than two files (the ticket Markdown file and the anchored specification section) in the primary session before subagent dispatch, or delaying subagent dispatch beyond Turn 2 (violates Bounded Pre-Flight File Reading and Fast Turn Dispatch [PRE-02]).
- Recalculating the DAG frontier or autonomously claiming and executing downstream tickets after completing an assigned ticket in `/implement` (violates the Single-Ticket Termination Invariant and Anti-Frontier-Draining Invariant [TERM-01], [TERM-02]).
- Updating ticket status to `resolved` on disk or invoking `./scripts/resolve-ticket.sh` during Stage 1 or Stage 2 before the Double-Verification Gate exits code 0 (violates the Stage-Gated Single-Dispatch Invariant [GATE-01]).
- Reusing subagent conversation IDs across pipeline stages or sending review instructions via `send_message` to the Stage 1 subagent ID instead of spawning a brand-new subagent instance via `invoke_subagent` with a clean conversation ID and zero token history (violates Mandatory Ephemeral Worker Context & Session Isolation [EPHM-01], [EPHM-02]).
- Subagents declaring ticket completion (`status: "COMPLETED"`) or attempting to resolve tickets on disk instead of reporting stage completion (`stage_status: "BUILDER_GREEN"`).
- Dumping raw terminal test runner outputs, verbose compiler logs, or unconstrained conversational transcripts into Stage 2 handoff briefs instead of structured summaries within the Three-Tag Markdown enclosure (`<original_task>`, `<prior_attempt>`, `<instructions>`) (violates Three-Tag Worker Handoff Contract [TAG-01], [TAG-02]).
- Outputting `/implement <next-ticket>`, `/code-review`, or any subsequent phase commands from a worker session instead of directing operator return to Command Center (violates Command Center Prompt Exclusivity and Worker Downstream Prompt Suppression [EXCL-01], [EXCL-02]).
- Inspecting peer ticket dependencies or drafting downstream starter prompts for unassigned tickets (violates Single-Ticket Frontier Boundary Protection [ERR-EXCL-01]).
- Synthesizing `/code-review` briefs or initiating review workflows within the worker tab upon final DAG ticket resolution instead of directing operator to report `"semua tiket selesai"` to CC (violates Final DAG Ticket Resolution Directive [EDGE-EXCL-01]).

---

[← Back to implement SKILL.md](../SKILL.md)
