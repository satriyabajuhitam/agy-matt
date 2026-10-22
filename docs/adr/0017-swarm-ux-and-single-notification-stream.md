# ADR 0017: Swarm UX Ergonomics & Single-Notification Stream Invariant

## Status
Accepted

## Context
In Antigravity multi-agent orchestration (such as the Two-Stage Micro-Swarm pattern established in [ADR 0014](0014-single-ticket-micro-swarm-orchestration.md)), the primary session acts as a **Pipeline Coordinator**, dispatching background worker subagents (`spec-implementer` and `code-reviewer`) via `invoke_subagent`.

Under Antigravity's tool-calling execution lifecycle, invoking a subagent spans two consecutive conversational turns:
1. **Turn 1 (Pre-Call / Dispatch Initiation)**: The model produces tool invocation arguments (`invoke_subagent`). When the model simultaneously generates conversational text (e.g., `> 🚀 **Stage 1 (Builder)**: Dispatching spec-implementer in background...`), Antigravity renders this text immediately into the chat UI along with the runtime's native background task card (`Started Single-Ticket Implementer (01)`).
2. **Turn 2 (Post-Call / Tool Response Acknowledgment)**: Once the runtime allocates the workspace and creates the subagent, it returns the tool result containing `conversationId`. The model is re-invoked to process this result. In current practice, models feel compelled to acknowledge the tool output, producing a second conversational message (e.g., `I have initiated Stage 1 of the implementation pipeline: > 🚀 **Stage 1 (Builder)**: Subagent spec-implementer dispatched... Standing by...`).

### The Friction (UX Degradation & Token Bloat)
This execution pattern introduces tangible developer friction:
1. **Chat Clutter & Notification Duplication**: Each stage emits two nearly identical notification bubbles in immediate succession. In a standard two-stage micro-swarm, the developer sees four chat bubbles where two were expected.
2. **Indecisive Ergonomics**: Emitting a "Dispatching..." bubble followed seconds later by a "Dispatched..." bubble produces conversational stutter, reducing perceived agent competence.
3. **Conversational Boilerplate**: Conversational preambles (e.g., *"I have initiated Stage 1 of the implementation pipeline:"*) waste tokens, clutter context history, and dilute the visual scanability of progress milestones.

## Decision

We establish the **Single-Notification Stream Invariant** as a mandatory UX standard across all subagent-spawning workflows in the `agy-matt` plugin:

### 1. Silent Pre-Call Dispatch
When invoking `invoke_subagent`, the primary orchestrator **MUST NOT emit pre-call chat announcements or speculative progress text**.
- Turn 1 must execute the tool call silently (or contain internal reasoning strictly within `<thinking>` blocks).
- Immediate dispatch feedback is provided exclusively by Antigravity's native UI task card widget.

### 2. Post-Dispatch Single Milestone Blockquote
Exactly **one concise, single-line blockquote notification** is emitted during Turn 2, immediately after `invoke_subagent` returns the confirmed subagent ID:
```markdown
> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background. Standing by for completion...
```
```markdown
> 🔍 **Stage 2 (Improvement)**: Subagent `code-reviewer` active in background. Standing by for audit...
```
```markdown
> 🛡️ **Stage 3 (Verification Gate)**: Running physical double-verification in primary terminal...
```

### 3. Absolute Prohibition of Conversational Preamble
Conversational introductions, polite status narration, and conversational lead-ins (e.g., *"I have dispatched Stage 2...", "Here is the current status..."*) are **strictly prohibited** in milestone notifications. The message must consist exclusively of the single blockquote line.

### 4. Turn Conclusion & Reactive Standby
Immediately following the emission of the post-dispatch milestone line, the orchestrator MUST conclude its turn without invoking further tools, polling subagent status, or creating synthetic timers. The session remains in standby until reactively awoken by incoming `send_message` events or user input.

### 5. Universal Swarm Ergonomics Scope
This invariant is globally binding across all skills and rules that coordinate subagents:
- `/implement` (Single-Ticket Two-Stage Micro-Swarm)
- `/implement-spec` (Multi-Ticket Parallel Worktree Swarm)
- `/code-review` (Two-Axis Parallel Subagent Review)
- `/diagnosing-bugs` (Isolated Bug Diagnoser Dispatch)
- `/wayfinder` & `/research` (Background Researcher & Prototype Builder Spikes)

## Consequences

### Positive
- **Pristine Chat Stream**: Eliminates duplicate messages, guaranteeing a clean 1:1 correspondence between milestone transitions and chat notifications.
- **Token Preservation**: Cuts notification token footprint by over 60%, removing conversational boilerplate from the context budget.
- **Visual Predictability**: Developers can instantly scan pipeline progress via consistent, emoji-tagged single-line blockquotes.

### Negative
- None. Developers retain full visibility via Antigravity's native background task cards during dispatch, followed immediately by the single verified milestone update.
