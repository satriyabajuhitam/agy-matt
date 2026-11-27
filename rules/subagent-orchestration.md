# Autonomous Subagent Orchestration & Delegation Rules

These rules govern when and how the primary agent automatically transitions into a **Swarm Orchestrator**, preventing monolithic single-session execution bias and enforcing parallel, isolated subagent delegation across the entire 8-subagent suite of `agy-matt`.

---

## 1. The Anti-Monolithic Invariant

- **The Failure Mode (Single-Agent Bias)**: When presented with a multi-step feature, architectural design, tough bug, or task tickets, foundation models instinctively attempt to implement everything sequentially in the single primary chat session. This leads to catastrophic context window degradation, forgotten constraints, race conditions, and merge lock contention.
- **The Hard Rule**:
  - **NEVER** perform ticket implementation (neither single-ticket TDD execution nor multi-ticket swarms), unconstrained fact-finding sweeps, or diff audits directly in the primary conversation thread.
  - Whenever a task matches any of the 8 Delegation Triggers below, the primary agent MUST immediately adopt the **Swarm Orchestrator** or **Pipeline Coordinator** persona and delegate the work to the appropriate dedicated subagent.

---

## 2. The 8 Automatic Delegation Triggers {#triggers}
<a id="triggers"></a>

The primary agent must evaluate user requests against these triggers and autonomously dispatch specialized subagents:

@[trigger-a](orchestration/trigger-a-spec-and-implementation.md)

@[trigger-b](orchestration/trigger-b-code-review.md)

@[trigger-c](orchestration/trigger-c-bug-diagnosis.md)

@[trigger-d-f](orchestration/trigger-d-f-research-and-spikes.md)

@[trigger-e](orchestration/trigger-e-design-swarm.md)

@[trigger-g-h](orchestration/trigger-g-h-triage-and-security.md)

---

## 3. Context Pointer Discipline & The Structured Subagent Brief

When delegating tasks to any subagent via `invoke_subagent`, the primary orchestrator must strictly adhere to the **Structured Subagent Brief Contract**:

- **Strict Ban on Raw Context Dumping**: NEVER copy-paste entire markdown specifications, conversation logs, or large source files into a subagent's `Prompt`. Passing raw context floods the subagent's context window, causing severe performance degradation and attention dilution.
- **Always Pass Precise Context Pointers**: Pass concise file paths, line anchors (`#Lxx-Lyy`), and branch targets. Subagents inspect their own vertical slice via `view_file`, preserving their context window for TDD execution, compiler checks, and clean diff generation.
- **Mandatory 6-Field Brief Schema**: Every subagent dispatch prompt MUST follow the canonical 6-field brief schema using explicit XML semantic delimiters:

```markdown
<role_and_objective>
{Single-responsibility job description and primary deliverable}
</role_and_objective>

<context_pointers>
- Ticket: {Relative path to ticket file}
- Spec Section: {Relative path to spec with line anchors #Lxx-Lyy}
- Branch: {Git branch or worktree target}
- Relevant Files: {List of specific file paths with line numbers}
</context_pointers>

<architectural_seam>
{The public interface, route handler, or module entrypoint being modified or tested}
</architectural_seam>

<verification_gate>
{Deterministic terminal command proving correctness: test command and/or compiler check}
</verification_gate>

<strict_guardrails>
{Core invariants: zero any, no internal mocking, preserve settled architecture, no lazy truncation, Ticket Mutation Prohibition: NEVER edit ticket files in .scratch/ or set Status: resolved. Only the Pipeline Coordinator executes resolve-ticket.sh in Step 5. Subagents report stage completion without ticket-level resolution status, Prohibition of Intermediate Commits [PRUNE-01]: subagents report completion via send_message with changes staged or in the working tree without committing to HEAD, Session-Scoped Sandbox Fallback [SANDBOX-01]: attempt sandboxed execution (BypassSandbox: false) first once per session on healthy hosts, and ONLY upon encountering "readonly /etc/*: globs not supported", immediately retry with BypassSandbox: true (preserving identical toolSummary) and switch to direct BypassSandbox: true for the remainder of that session, and Atomic Unsandboxed Command Discipline [EDGE-SANDBOX-01]: under BypassSandbox: true, invoke focused atomic commands without wrapping in shell wrappers (env, sudo, eval) or multi-stage pipelines}
</strict_guardrails>

<completion_protocol>
{Reporting instructions via send_message: status, diff summary, and verification output (without committing to HEAD)}
</completion_protocol>
```

### The 6 Core Fields Explained:
1. `<role_and_objective>`: Clear, bounded definition of the subagent's identity and exact single deliverable.
2. `<context_pointers>`: High-signal pointers (`file.ts#L10-L50`) identifying relevant files without pasting file bodies.
3. `<architectural_seam>`: The highest public boundary or seam where behavior is observed and verified.
4. `<verification_gate>`: Deterministic shell command (`npm test`, `tsc --noEmit`, `./scripts/verify-plugin-integrity.sh`) providing indisputable proof.
5. `<strict_guardrails>`: Mandatory engineering constraints (e.g. zero `any`, ban on mocking internals, anti-truncation, Ticket Mutation Prohibition: NEVER edit ticket files in `.scratch/` or set `Status: resolved`, subagents report stage completion without ticket-level resolution status, Prohibition of Intermediate Commits [PRUNE-01] without committing to HEAD, Session-Scoped Sandbox Fallback [SANDBOX-01]: attempt `BypassSandbox: false` first once per session on healthy hosts and ONLY upon encountering `readonly /etc/*: globs not supported`, immediately retry with `BypassSandbox: true` preserving identical `toolSummary` and switch to direct `BypassSandbox: true` for the remainder of that session, and Atomic Unsandboxed Command Discipline [EDGE-SANDBOX-01]: under `BypassSandbox: true`, invoke focused atomic commands without wrapping in shell wrappers `env`, `sudo`, `eval` or multi-stage pipelines).
6. `<completion_protocol>`: Precise handover format for `send_message` so the parent orchestrator can reactively integrate without ambiguity.

---

## 4. Swarm Orchestration & Concurrency Lifecycle

1. **Multi-Ticket DAG Orchestration & Concurrency Management**: Under Command Center orchestration (`/implement-spawn` or opt-in native `/swarm`), tickets on the active DAG frontier are dispatched via isolated worker tabs or conflict-free parallel seams. Speculative cross-conversation ConnectRPC signaling is retired in favor of filesystem watchers and native messaging.
2. **Reactive Wakeup Invariant**: Do NOT poll `manage_subagents` in a loop. Antigravity automatically notifies and wakes the parent orchestrator when a subagent sends a message or completes.
3. **Double-Verification Gate & HEAD Commit**:
   - When an implementer subagent reports `BUILDER_GREEN` or stage completion via `send_message`, verify the slice via the Double-Verification Gate (`tsc --noEmit` and targeted test commands with anti-tautology scenario tags).
   - Once verified with clean exit code 0, commit changes to the integration branch HEAD and resolve the ticket via `scripts/resolve-ticket.sh`.
4. **Frontier Recalculation ([TERM-02])**:
   - Once resolved and committed, update the task graph DAG. Tickets whose prerequisites are now met enter the active **Frontier** for Command Center dispatch.
   - **Multi-Ticket Orchestration Exclusivity**: Autonomous frontier recalculation and multi-ticket worker dispatch is exclusively reserved for `/implement-spawn` and opt-in native `/swarm`. In single-ticket execution under `/implement` (Sub-Trigger A2), frontier recalculation and autonomous dispatch of downstream tickets is strictly barred; execution must terminate immediately upon resolving the assigned ticket ([TERM-01], [TERM-02]).
5. **Clean Teardown**: Upon completing the entire flow, prune temporary branches using `scripts/prune-worktrees.sh`.
6. **Single-Ticket Micro-Swarm Lifecycle**:
   - In Sub-Trigger A2 (`Workspace: "inherit"`), execution is serial (Stage 1 Builder followed by Stage 2 Active Improvement Worker).
   - Because code modifications occur directly in the active working tree, no git worktree creation or branch merging is needed.
   - The primary orchestrator verifies exit code 0 via the Double-Verification Gate, formats the completion artifact, and commits directly to the branch.
   - **Single-Ticket Termination Invariant ([TERM-01], [TERM-02])**: Once the ticket is marked `Status: resolved` on disk, execution terminates immediately with Recommend-and-Stop. Draining the DAG frontier or claiming downstream tickets within the same session is categorically forbidden.
7. **Single-Notification Stream Invariant ([ADR 0017](../docs/adr/0017-swarm-ux-and-single-notification-stream.md))**:
   - **Silent Pre-Call Dispatch**: When invoking `invoke_subagent`, the primary orchestrator MUST execute the tool invocation silently without pre-call chat announcements or speculative progress text during Turn 1. Antigravity's native background task card provides immediate dispatch feedback in the UI.
   - **Post-Dispatch Single Milestone Blockquote**: Exactly one concise, single-line blockquote notification is emitted during Turn 2, immediately after `invoke_subagent` returns the confirmed subagent ID:
     - ``> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background. Standing by for completion...``
     - ``> 🔍 **Stage 2 (Improvement)**: Subagent `code-reviewer` active in background. Standing by for audit...``
     - `> 🛡️ **Stage 3 (Verification Gate)**: Running physical double-verification in primary terminal...`
   - **Absolute Ban on Conversational Preambles**: Conversational introductions, polite status narration, and conversational preambles (e.g., *"I have initiated Stage 1 of the implementation pipeline..."*, *"Here is the current status..."*) are strictly prohibited. The notification message must consist exclusively of the single blockquote line.
   - **Turn Conclusion & Reactive Standby**: Immediately after emitting the milestone blockquote line, the orchestrator MUST conclude its turn without invoking further tools, polling status, or creating synthetic timers. The session remains in standby until reactively awoken by incoming `send_message` events or user input.
8. **Research Boost Swarm Lifecycle (Trigger D)**:
   - When an ambiguous decision point depends on external library behavior or third-party APIs during planning, specification, or implementation, Trigger D automatically activates the Two-Stage Ephemeral Boost Swarm (Stage 1 Thesis Builder + Stage 2 Adversarial Fact-Checker with Three-Tag Contract) ([ORCH-01]).
   - Research subagents operate under strict read-only tool confinement (`view_file`, `read_url_content`, `search_web`, `write_to_file` confined to `.scratch/research/`, and `send_message`), completely deprived of `invoke_subagent` and `define_subagent` to physically prevent recursive subagent spawning ([ORCH-02], [DEPTH-01]).
   - The coordinator validates the Stage 1 buffer on disk (`.scratch/research/<slug>.stage1.md`), dispatches Stage 2 with a pristine context window via the Three-Tag Contract (`<original_task>`, `<prior_attempt>`, `<instructions>`), runs the physical Double-Verification Gate on `.scratch/research/<slug>.md`, and resumes the parent workflow with cited empirical findings ([ORCH-01], [GATE-01]).

