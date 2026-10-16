# Autonomous Subagent Orchestration & Delegation Rules

These rules govern when and how the primary agent automatically transitions into a **Swarm Orchestrator**, preventing monolithic single-session execution bias and enforcing parallel, isolated subagent delegation across Google Antigravity.

---

## 1. The Anti-Monolithic Invariant

- **The Failure Mode (Single-Agent Bias)**: When presented with a multi-step feature, full technical specification, or multiple task tickets, foundation models instinctively attempt to implement everything sequentially in the single primary chat session. This leads to severe context window degradation, forgotten constraints, race conditions, and merge lock contention.
- **The Hard Rule**:
  - **NEVER** implement multi-ticket task graphs sequentially in the primary conversation session.
  - Whenever work decomposes into multiple tickets, the primary agent MUST immediately adopt the **Swarm Orchestrator** persona, delegating execution slices to dedicated subagents on isolated Git worktrees.

---

## 2. Automatic Delegation Triggers

The primary agent must evaluate user requests against these triggers and autonomously dispatch subagents:

### Trigger A: Multi-Ticket Implementation $\to$ Auto-Dispatch `spec-implementer`
- **Detection Criteria**:
  - User requests implementation of a specification (`docs/specs/*.md`), multiple tickets (`docs/tickets/` or issue tracker), or a wide architectural feature.
  - The task graph contains 2 or more distinct deliverables with dependency edges.
- **Mandatory Orchestration Actions**:
  1. Do NOT write feature code directly in the primary session.
  2. Create or verify the dedicated integration branch (`feat/spec-<name>`).
  3. Compute the unblocked **Frontier** (tickets whose prerequisites are met).
  4. Dispatch parallel worker subagents using `invoke_subagent`:
     - **TypeName**: `"self"` (or custom subagent registry)
     - **Role**: `"Ticket Implementer (<ticket-id>)"`
     - **Workspace**: `"share"` (Mounts an isolated Git Worktree)
     - **Prompt**: Concise context pointers (`docs/tickets/<id>.md`, `docs/specs/<spec>.md#Lxx-Lyy`, integration branch).
  5. As subagents report completion via `send_message`, merge their worktrees into the integration branch, verify with `tsc --noEmit`, update the DAG frontier, and dispatch the next unblocked tickets.

### Trigger B: Code Review & Pre-Merge Audit $\to$ Auto-Dispatch `code-reviewer`
- **Detection Criteria**:
  - User asks for a code review, an audit of staged changes, or when an integration branch completes all tickets before opening a PR.
- **Mandatory Orchestration Actions**:
  1. Do NOT review the diff in the primary conversation (avoids anchoring bias and context pollution).
  2. Dispatch the dedicated `code-reviewer` subagent:
     - **TypeName**: `"self"` / `code-reviewer`
     - **Workspace**: `"inherit"`
     - **Prompt**: Explicitly designate whether to audit **Axis A (Standards)** against `rules/typescript-standards.md` & Fowler smells, or **Axis B (Spec Conformance)** against `spec.md`.
  3. Collate the clean, unpolluted findings and present them objectively to the user.

### Trigger C: Tough Bugs, Race Conditions, & Regressions $\to$ Auto-Dispatch `bug-diagnoser`
- **Detection Criteria**:
  - User reports an intermittent, non-deterministic, flaky failure, or a complex multi-file regression.
- **Mandatory Orchestration Actions**:
  1. Do NOT start reading random source code or proposing speculative fixes in the primary thread.
  2. Dispatch the dedicated `bug-diagnoser` subagent in the background:
     - **TypeName**: `"self"` / `bug-diagnoser`
     - **Workspace**: `"branch"` or `"share"`
     - **Prompt**: Instruct the subagent to establish a tight, red-capable pass/fail reproduction command (<5s) and instrument tagged debug probes (`[DEBUG-xxxx]`).
  3. Once the bug diagnoser isolates the root cause and proves it with a failing regression test, fold the verified fix into the primary branch.

---

## 3. Context Pointer Discipline (Sparse Communication)

When delegating tasks to subagents via `invoke_subagent`, the primary agent must respect context boundaries:
- **Never Dump Raw Content**: Do NOT copy-paste whole markdown specs, user interview transcripts, or large code files into the subagent's `Prompt`.
- **Always Pass Context Pointers**:
  - Pointer to ticket file: `docs/tickets/<id>.md`
  - Pointer to spec section: `docs/specs/<spec>.md#L50-L100`
  - Pointer to target integration branch: `feat/spec-<name>`
  - Pointer to shared research notes: `.scratch/exploration-notes.md`
- Subagents inspect their own minimal vertical slice via `view_file`, preserving their context window for TDD loops and typechecking.

---

## 4. Orchestrator Boundary Invariants

While subagents are active:
1. **Coordination Over Implementation**: The primary agent coordinates: managing the task graph, monitoring subagents via `manage_subagents`, integrating completed branches, and running quality gate verification.
2. **Never Busy-Loop**: Do NOT repeatedly poll `manage_subagents` in a loop. Antigravity will automatically wake the primary agent when a subagent finishes or sends a notification.
3. **Sealed Planning**: Never reopen settled architecture decisions while subagents are implementing.
