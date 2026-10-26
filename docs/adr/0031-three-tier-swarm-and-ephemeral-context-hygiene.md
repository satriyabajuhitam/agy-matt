# ADR 0031: Three-Tier Swarm Architecture, Ephemeral Worker Context & Break-and-Fix Handoff

## Status
Accepted

## Context
During ticket execution under the `/implement` skill, operators experienced degradation when subagent or primary sessions exceeded context limits, triggering platform truncation warnings:
> *"This conversation grew too large, so the history before this point may be missing or incomplete."*

Root-cause analysis revealed that this context bloat stems from three compounding architectural antipatterns:
1. **Intra-Session Token Accumulation**: Reusing the same conversation ID across multiple iterative stages (e.g., attempting implementation, error debugging, and adversarial code review in a single continuous conversation) causes raw compiler outputs, test execution dumps, and extensive `read_file` payloads to accumulate indefinitely.
2. **Unstructured Context Bleed**: Passing multi-megabyte conversational transcripts or raw tool traces between pipeline phases rather than bounded, semantic summaries.
3. **Passive Review Degradation**: Reviewers operating inside a polluted context window suffer from context distraction, overlooking subtle edge-case deadlocks, timer leaks, and unhandled promise rejections.

Reverse-engineering Antigravity's native `/boost` engine demonstrated an authoritative, battle-tested solution: an orchestrated **Three-Tier Swarm** governed by **Ephemeral Worker Contexts** and a structured **Break-and-Fix Handoff Protocol**.

---

## Decision

We formally decide to adopt the `/boost` swarm topology and context hygiene standards into `agy-matt`'s execution engine (`skills/implement/` and `rules/subagent-orchestration.md`):

```mermaid
flowchart TD
    Coord["Pipeline Coordinator (Primary Session)<br/>- Zero Pre-Work Invariant<br/>- Dispatches Isolated Workers"]
    
    Coord -->|Stage 1: invoke_subagent| WorkerL0["Stage 1: Builder Worker (spec-implementer)<br/>- Fresh Context (0 Prior Tokens)<br/>- Workspace: inherit (Physical Disk)<br/>- Implements nominal slice & TDD tests"]
    
    WorkerL0 -->|Compact Skeptical Report| Coord
    
    Coord -->|Stage 2: invoke_subagent (NEW CONTEXT)| WorkerImp["Stage 2: Active Improvement Worker (code-reviewer)<br/>- Fresh Context (0 Prior Tokens)<br/>- Standardized 3-Tag Enclosure<br/>- Active Break-and-Fix Loop"]
    
    WorkerImp -->|Comprehensive Improvement Report| Coord
    
    Coord --> Gate["Stage 4: Double-Verification Gate<br/>- Bounded Terminal Output<br/>- Exit Code 0 Verification"]
    Gate --> Commit["Stage 5: Coordinator Commit & Ticket Resolution"]
```

### 1. Mandatory Ephemeral Worker Context (Ban on Cross-Stage Session Reuse)
- Sequential worker stages (Stage 1 Builder and Stage 2 Active Improvement Worker) **MUST ALWAYS be spawned as distinct subagents via `invoke_subagent` with fresh conversation IDs**.
- The coordinator is **strictly prohibited** from reusing the Stage 1 subagent session via `send_message` for Stage 2 review or improvement tasks.
- Stage 2 starts with a pristine, 100% clean context window, completely insulated from the tool calls, compilation retries, and voluminous test logs of Stage 1.

### 2. Standardized Three-Tag Worker Handoff Contract
State handoff from Stage 1 to Stage 2 must strictly adhere to the 3-tag prompt enclosure:
```xml
<original_task>
[The assigned ticket or specification requirements, verbatim]
</original_task>

<prior_attempt>
[The structured summary report from Stage 1: files modified, test cases verified, Skepticism Disclaimer]
</prior_attempt>

<instructions>
A prior worker attempted this task. Its code changes are already present on disk, and its report is provided in the <prior_attempt> tag. Follow your Step 1–4 workflow: understand the task independently FIRST, then break the prior attempt with adversarial edge-case tests, fix all defects in-place, and re-verify.
</instructions>
```

### 3. Active Break-and-Fix Protocol
- Stage 2 (`code-reviewer` / improvement worker) is not a passive auditor. It is an **active adversarial worker**.
- The worker MUST:
  1. Independently understand the problem from `<original_task>`.
  2. Formulate falsifiable failure vectors and write reproduction test cases that actively break the Stage 1 implementation.
  3. Patch the production codebase in-place to resolve all broken tests.
  4. Expand the automated test suite and confirm clean compiler/test exit code 0.
  5. Structure the report back to the coordinator with:
     - **Skepticism Disclaimer**
     - **What the prior attempt got wrong** (Input, Expected, Actual, Root Cause per issue)
     - **What I changed** (File diffs and test additions)
     - **Verification Record** (Deterministic terminal commands)

### 4. Bounded Output at Double-Verification Gate
- In Stage 4, the primary Pipeline Coordinator verifies terminal exit code 0.
- Terminal outputs displayed in the primary chat are bounded to summary statistics (e.g. `46 passed, 0 failed, exit code 0`) rather than streaming verbose traces, keeping the primary coordinator context lean (< 15,000 tokens) across multiple ticket runs.

---

## Consequences

### Positive
- **Elimination of Context Truncation**: Both Stage 1 and Stage 2 workers operate well below token limits, completely preventing *"This conversation grew too large"* warnings.
- **Superior Bug Detection**: The adversarial Break-and-Fix protocol uncovers deep concurrency, timeout, and lifecycle bugs that superficial diff reviews miss.
- **Auditable Failure Lineage**: The structured *"What the prior attempt got wrong"* report provides a transparent audit trail of what was fixed between drafts.

### Trade-offs & Mitigations
- **Subagent Cold Start**: Stage 2 starts with no prior tool history and must inspect relevant files with `read_file`.
  - *Mitigation*: Because `Workspace: "inherit"` is used, all physical files and npm packages already reside on disk; Stage 2 reads only targeted files referenced in `<prior_attempt>`.
