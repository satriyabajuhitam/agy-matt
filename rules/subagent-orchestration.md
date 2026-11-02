# Autonomous Subagent Orchestration & Delegation Rules

These rules govern when and how the primary agent automatically transitions into a **Swarm Orchestrator**, preventing monolithic single-session execution bias and enforcing parallel, isolated subagent delegation across the entire 8-subagent suite of `agy-matt`.

---

## 1. The Anti-Monolithic Invariant

- **The Failure Mode (Single-Agent Bias)**: When presented with a multi-step feature, architectural design, tough bug, or task tickets, foundation models instinctively attempt to implement everything sequentially in the single primary chat session. This leads to catastrophic context window degradation, forgotten constraints, race conditions, and merge lock contention.
- **The Hard Rule**:
  - **NEVER** perform ticket implementation (neither single-ticket TDD execution nor multi-ticket swarms), unconstrained fact-finding sweeps, or diff audits directly in the primary conversation thread.
  - Whenever a task matches any of the 8 Delegation Triggers below, the primary agent MUST immediately adopt the **Swarm Orchestrator** or **Pipeline Coordinator** persona and delegate the work to the appropriate dedicated subagent.

---

## 2. The 8 Automatic Delegation Triggers

The primary agent must evaluate user requests against these triggers and autonomously dispatch specialized subagents:

### Trigger A: Multi-Ticket Implementation & Single-Ticket Micro-Swarms $\to$ Auto-Dispatch `spec-implementer`
- **Detection**: A technical specification (`docs/specs/*.md`), multi-ticket implementation DAG (`docs/tickets/` or issue tracker), or an assigned single ticket (`/implement <ticket-ref>`).
- **The Pipeline Coordinator Invariant**:
  - The primary orchestrator must strictly delegate implementation and never modify application code files directly (except when the operator explicitly passes the `--direct` escape hatch).
  - The primary session acts as coordinator: dispatching background workers, relaying structured briefs, receiving verification reports, enforcing double-verification, and reporting milestone progress to the developer without polluting the context window with raw test runner traces or intermediate edits.

#### Sub-Trigger A1: Guarded Autonomous Swarm Pipeline (`/implement-spec`)
- **Scope & Context**: Orchestrating multi-ticket specifications (`docs/specs/*.md`) or task graphs across a DAG frontier via **Sequential Dependency Draining** directly on the **integration branch HEAD** ([ADR 0036](../docs/adr/0036-guarded-autonomous-pipeline.md)).
- **Workspace Isolation**: `Workspace: "share"` or `Workspace: "inherit"` (Sequential execution directly on integration branch HEAD).
- **Lifecycle & Execution Flow**:
  1. Do NOT write ticket implementation code directly in the primary session.
  2. Create or verify the integration branch (`feat/spec-<name>`).
  3. Compute the active **Frontier** (tickets with zero unfinished dependencies).
  4. Process frontier tickets sequentially via **Sequential Dependency Draining** directly on the **integration branch HEAD** ([DRAIN-01], [DRAIN-02]):
     - Retires speculative parallel worktree allocations (`.worktrees/ticket-<NN>`) and multi-tab worker pools (`[POOL-01]`, `[POOL-02]`).
     - Executes each claimed ticket through an ephemeral **in-band two-stage micro-swarm** ([SWARM-01]) via native `invoke_subagent`:
       - **Stage 1 (Builder)**: Dispatches `spec-implementer` (`Workspace: "inherit"`) with a pristine context window (0 prior tokens) formatted with the 6-field **Structured Subagent Brief** (`<role_and_objective>`, `<context_pointers>`, `<architectural_seam>`, `<verification_gate>`, `<strict_guardrails>`, `<completion_protocol>`). The builder drives the TDD Red-Green-Refactor loop in the background and reports stage completion (`BUILDER_GREEN`) strictly via `send_message` without committing to HEAD.
       - **Stage 2 (Active Worker)**: Dispatches `code-reviewer` (`Workspace: "inherit"`) with a pristine context window (0 prior tokens from Stage 1) formatted with the **Three-Tag Contract** ([TAG-01], [TAG-02]): `<original_task>`, `<prior_attempt>`, `<instructions>`. The active worker stress-tests the prior attempt, patches issues in-place on the workspace, re-verifies tests, and reports stage completion strictly via `send_message`.
       - **Zero Cross-Conversation IPC**: Subagents communicate strictly via native `send_message` to the Command Center; cross-conversation sockets and external signals are retired ([PRUNE-01]).
  5. **Coordinator Continuation Mandate & Atomic Resolution ([SWARM-02])**:
     - Upon receiving Stage 2 completion via `send_message`, the primary coordinator does NOT conclude its turn prematurely.
     - The coordinator independently executes the Double-Verification Gate (`tsc --noEmit && npm test` or `./scripts/verify-build.sh`) directly on HEAD.
     - Upon clean exit code 0, the coordinator commits verified changes to HEAD and executes `scripts/resolve-ticket.sh <ticket-id> <commit-sha>` to atomically update ticket status and `task-graph.md` on disk, recalculates the unblocked DAG frontier, and sequentially drains the next ticket.

#### Sub-Trigger A2: Single-Ticket Two-Stage Micro-Swarm (`/implement <ticket-ref>`)
- **Scope & Context**: Single implementation ticket execution under `/implement` (or single-ticket tasks).
- **Intelligent Ingestion & Shorthand Resolution Protocol ([ING-01])**:
  - The engine supports minimal one-line invocations:
    - Shorthand syntax: `/implement <NN>` (e.g. `/implement 01` or `/implement 2`). When invoked with a 1- or 2-digit number, the engine autonomously locates and reads `.scratch/<feature-slug>/issues/<NN>-*.md` without prompting the user for the full file path.
    - Explicit path syntax: `/implement <ticket-path>`.
- **Ticket Ingestion & Metadata Extraction Protocol ([ING-02])**:
  - The orchestrator autonomously extracts first-class execution contracts directly from ticket Markdown key-values:
    - `Context`: Relative path to spec with line anchors (`spec.md#Lxx-Lyy`).
    - `Seam`: Tested architectural boundary or public module entrypoint.
    - `Verification`: Deterministic test command and compiler check.
    - `Guardrails`: Core engineering constraints (strict TDD, zero `any`, no lazy truncation, host sandbox protocol).
    - `Completion Protocol`: Mandatory terminal completion directives ([COMP-01], [UP-03]) (test verification exit code 0, static typing, slice commit message, status update to resolved, Recommend-and-Stop).
  - Inspects referenced spec lines directly without prompting the operator to provide or paste context strings.
  - Autonomously constructs the canonical 6-field Structured Subagent Brief for `spec-implementer` without operator interrogation.
- **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**:
  - **Absolute Prohibition on Primary Session Test Runners ([PRE-01])**: The primary orchestrator is strictly barred from calling `run_command` with terminal test runners (`npm test`, `pytest`, `unittest`, `cargo test`, `go test`), compilers (`tsc`, `rustc`), linters, or build scripts (`./scripts/verify-build.sh`, `./scripts/verify-plugin-integrity.sh`) before subagent dispatch. All execution across Red, Green, and Refactor phases is exclusively delegated to the background `spec-implementer` subagent (`Workspace: "inherit"`). Primary session verification is strictly deferred until the Double-Verification Gate (Stage 3).
  - **Bounded Pre-Flight File Reading ([PRE-02])**: File reading in the primary session prior to subagent dispatch is strictly bounded to at most two files: the ticket Markdown file and the anchored specification section.
  - **Fast Turn Dispatch ([PRE-02])**: `invoke_subagent` must be executed on Turn 1 or Turn 2 of the primary session. Speculative pre-flight probing and conversational preambles before dispatch are strictly banned.
- **Pre-Implementation Task List & Execution State Machine ([STATE-01], [STATE-02])**:
  - **State Machine Initialization ([STATE-01])**: On Turn 1 of `/implement <NN>` (and before dispatching background subagents), the Pipeline Coordinator persists `.scratch/<feature-slug>/execution-state.json` containing `ticketId`, `activeStage: "STAGE_2_BUILDER"`, and stage statuses (`1_preflight: "COMPLETED"`, `2_builder: "IN_PROGRESS"`, `3_adaptive_review: "PENDING"`, `4_double_verification: "PENDING"`, `5_commit_and_resolve: "PENDING"`). The coordinator MUST NOT invoke subagent dispatch (`invoke_subagent`) before `execution-state.json` is written to disk.
  - **Stage Transition Upon Builder Completion ([STATE-02])**: Upon receiving `send_message` with `stage_status: "BUILDER_GREEN"`, the coordinator updates `execution-state.json` to `activeStage: "STAGE_3_ADAPTIVE_REVIEW"` and `2_builder: "COMPLETED"`, and evaluates the Adaptive Review Gate without invoking `resolve-ticket.sh`.
- **Fast Workspace Mode**: `Workspace: "inherit"` (executes directly against the active repository workspace without the disk and setup overhead of `.worktrees/`, branch cloning, or dependency symlinking).
- **Single-Hop Subagent Builder Delegation & Direct Execution ([ORCH-01], [ORCH-02])**:
  The orchestrator evaluates ticket execution routing before dispatch:
  - **Single-Turn Direct Execution Escape Hatch (`--direct`) ([ORCH-02])**:
    - For trivial 1-line maintenance tasks, simple docstrings, or minor typos where subagent dispatch introduces unnecessary overhead, the developer supplies `--direct` (`/implement <ticket-ref> --direct`).
    - The primary agent executes the change directly within the primary session with strict TDD and compiler verification, bypassing subagent spawning, and jumps to the Double-Verification Gate.
  - **Single-Hop Subagent Builder Delegation ([ORCH-01])**:
    - The primary orchestrator transitions to the **Pipeline Coordinator** persona. Inline code editing in the primary session is prohibited (**Anti-Monolithic Invariant**).
    - Dispatches a single `spec-implementer` (`TypeName: "self"` or `spec-implementer`, `Workspace: "inherit"`) with the 6-field Structured Subagent Brief.
    - The builder subagent executes the complete vertical slice TDD loop (Red $\to$ Green $\to$ Refactor) in the background, keeping heavy test runner traces and intermediate file modifications encapsulated away from the primary context window, preventing Antigravity auto-compaction.
    - Emits Milestone 1 Notification:
      `> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background. Standing by for completion...`

- **Skeptical Reporting Protocol & Pipeline Completion**:
  1. **The Skeptical Reporting Protocol**:
     - The builder subagent (Stage 1) MUST report completion via `send_message` formatted with a mandatory skepticism disclaimer and a 3-tier verification breakdown:
     ```markdown
     > [!WARNING] **Skepticism Disclaimer**
     > Self-reported green status may harbor subtle edge-case gaps, anchoring biases, or mock-leakage. All claims must be independently stress-tested.

     ### 3-Tier Verification Record
     - **Deep Verification**: [Real public APIs tested, deterministic behavior tests, end-to-end integration seams passing]
     - **Shallow Verification**: [In-memory stubs, simple type checks without edge-case assertions, basic happy-path coverage]
     - **Unverified**: [Untested edge cases, mock boundaries, third-party library integrations not exercised in automated tests]
     ```
      - **Circuit Breaker Activation**: If the builder subagent experiences 2 consecutive failing test cycles or encounters an insurmountable architectural contradiction, it halts retries immediately (Attack the Premise) and returns a failure diagnostic message to the orchestrator for developer consultation.
  2. **Adaptive Review Gate & Decision Table ([ADAPT-01], [ADAPT-02])**:
     Upon receiving the builder subagent's skeptical report via `send_message`, the Pipeline Coordinator autonomously evaluates 3 empirical risk dimensions to determine whether Stage 2 review is required:

     | Risk Dimension | Fast Path Criteria ([ADAPT-01]) | Escalation Path Trigger ([ADAPT-02]) |
     | :--- | :--- | :--- |
     | **Attack Surface Exposure** | Diff touches **NO** public attack surfaces (zero modifications to `**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, or schema mutations). | Diff touches **any** public attack surface (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, schema mutations). |
     | **Verification Integrity** | 100% Deep Verification in 3-Tier Verification Record with **zero** Unverified warnings or gaps. | Builder report contains **Unverified** edge cases, mock boundaries, or third-party gaps. |
     | **Builder Fragility** | Builder achieved green within **<= 2 test iterations** / retry cycles. | Builder required **>= 3 retry cycles** (3 or more retry cycles) or test iterations before green. |
     | **Pipeline Action** | **Fast Path**: Automatically skip Stage 2 review; advance directly to Stage 3 Double-Verification Gate (2–3 minute turnaround). | **Escalation Path**: Automatically dispatch Stage 2 `code-reviewer` (`Workspace: "inherit"`) to break, patch in-place, and re-verify. |

  3. **Stage 2: Adversarial Improvement Phase & Dual-Mode Reviewer Invariant ([ADAPT-02], ADR 0025, [ADR 0031](../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
     - **Mandatory Ephemeral Worker Context & Clean Conversation Isolation ([EPHM-01], [EPHM-02], [ADR 0031](../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
       - **Distinct Subagent Spawn for Stage 2 Worker ([EPHM-01])**: GIVEN Stage 1 Builder execution has completed and produced staged changes, WHEN the coordinator advances to Stage 2, THEN the coordinator spawns a brand-new subagent instance via `invoke_subagent` with a clean conversation ID. The new worker starts with zero token history from Stage 1 tool calls, compiler traces, or file reads, completely insulated from prior session bloat.
       - **Prohibition of Cross-Stage Session Reuse ([EPHM-02])**: GIVEN the primary Pipeline Coordinator in `/implement`, WHEN transitioning between Stage 1 Builder and Stage 2 Active Improvement Worker, THEN the coordinator is strictly prohibited from sending review instructions via `send_message` to the Stage 1 subagent ID. Reusing subagent conversation IDs across pipeline stages is categorically forbidden; all cross-stage communication is mediated exclusively by spawning fresh subagents with structured summaries.
     - **Dual-Mode Reviewer Invariant (ADR 0025)**: When Stage 2 Active Review escalation occurs, the Pipeline Coordinator dispatches the improvement worker using `TypeName: "self"` with `Role: "Active Improvement Worker (<ticket-id>)"` and `Workspace: "inherit"`. This ensures the subagent inherits file mutation tools to patch defects in-place on the active workspace, while `agents/code-reviewer.md` remains strictly read-only for passive diff audits.
     - **Standardized Three-Tag Worker Handoff Contract ([TAG-01], [TAG-02], [ADR 0031](../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
       - **Structured Three-Tag Prompt Enclosure ([TAG-01])**: State transitions between sequential subagents are encapsulated in a standardized Three-Tag Markdown enclosure (`<original_task>`, `<prior_attempt>`, `<instructions>`). The coordinator encapsulates the original ticket requirements verbatim within `<original_task>`, encapsulates the Stage 1 completion summary, modified files, and Skepticism Disclaimer within `<prior_attempt>`, and encapsulates active break-and-fix directives within `<instructions>`.
       - **Minimal Semantic Boundary Passing Without Raw Execution Log Dumps ([TAG-02])**: State handoff between pipeline workers passes strictly structured markdown summaries and file pointers. The coordinator is strictly prohibited from dumping raw terminal test runner outputs or verbose compiler logs into the subagent prompt.
     - **The Active Improvement Worker Mandate & Break-and-Fix Protocol ([IMPR-01], [IMPR-02])**:
       The improvement worker is strictly instructed to **"understand independently, break the prior attempt, fix it, and re-verify"**:
       - *Adversarial Edge-Case Formulation & Break-and-Fix Protocol ([IMPR-01])*:
         - *Understand independently*: Comprehend the required public seam behavior from `<original_task>` without assuming the Stage 1 implementation is correct.
         - *Break the prior attempt*: Actively tests hypotheses and writes new edge-case tests to break the prior attempt, uncovering unhandled boundary conditions, race conditions, type flaws (`any`, loose casts), or Fowler code smells (especially Smell #13 Obvious Comments).
         - *Fix in-place*: Directly fixes discovered defects, race conditions, and code smells in-place on the active workspace (`Workspace: "inherit"`).
         - *Expand tests & re-verify*: Expands the test suite with robust edge cases and confirms all tests pass cleanly with exit code 0 and compiler checks (`tsc --noEmit` or `./scripts/verify-build.sh`) report zero errors before reporting completion.
       - *Structured Failure Lineage & Skeptical Report Contract ([IMPR-02])*:
         When composing its completion report back to the coordinator, the Stage 2 worker MUST format its report via `send_message` containing:
         - A structured **"What the prior attempt got wrong"** section enumerating:
           - `Input`: Exact inputs or preconditions that exposed the defect or edge case.
           - `Expected`: Expected behavior or invariant according to the specification.
           - `Actual`: What actually occurred in the prior implementation (e.g. failure, uncaught exception, invalid state).
           - `Root Cause`: Underlying flaw, missing check, race condition, or type gap.
         - An explicit **Skepticism Disclaimer**:
           ```markdown
           > [!WARNING] **Skepticism Disclaimer**
           > Self-reported green status may harbor subtle edge-case gaps, anchoring biases, or mock-leakage. All claims must be independently stress-tested.
           ```
         - A **3-Tier Verification Record** detailing Deep Verification, Shallow Verification, and Unverified boundaries.
     - Emits Milestone 2 Notification:
       `> 🔍 **Stage 2 (Improvement)**: Subagent `code-reviewer` active in background. Standing by for audit...`
     - For clean leaf tickets clearing the Fast Path ([ADAPT-01]), Stage 2 is skipped entirely and the coordinator advances directly to Stage 3 Double-Verification Gate.
     - **Fail-Safe Escalation Degradation ([ESC-01], [ADR 0025](../docs/adr/0025-dual-mode-improvement-worker-and-graceful-degradation.md))**: When Stage 2 Active Review dispatch encounters an IPC timeout, rate limit error, or model quota exhaustion, the Pipeline Coordinator catches the error, marks the escalation status as `ESCALATION_BYPASSED_TIMEOUT`, appends an explicit risk advisory to the ticket completion record and summary, and advances directly to the Stage 3 Double-Verification Gate in the primary terminal without looping retries and without downgrading to low-reasoning models.
  4. **Stage 3: Double-Verification Gate (Anti-False-Green Invariant)**:
     - **Coordinator Continuation Mandate & Pipeline Coordinator Exclusivity**: Receiving `send_message` from a worker subagent (Stage 1 Builder or Stage 2 Active Improvement Worker) is an intermediate milestone, NOT a termination trigger. The primary Pipeline Coordinator is **strictly prohibited from concluding its turn upon receiving `send_message`**; it must independently execute the physical double-verification command in the primary terminal session and advance directly to Step 5 (`resolve-ticket.sh`). Intermediate subagents report stage completion without ticket-level resolution status, and are strictly barred from mutating ticket files in `.scratch/` or setting `Status: resolved`.
     - The primary orchestrator MUST independently execute the physical project verification command (`./scripts/verify-build.sh` or `tsc --noEmit && npm test`) via terminal command in the primary session after the worker pipeline finishes and before declaring the ticket resolved.
     - Emits Milestone 3 Notification:
       `> 🛡️ **Stage 3 (Verification Gate)**: Running physical double-verification in primary terminal...`
     - **Bounded Verification Output Invariant ([BND-01], [BND-02], [ADR 0031](../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
       - **Compressed Summary on Clean Exit Code 0 ([BND-01])**: When double-verification commands exit with code 0, the coordinator emits only a concise summary notification indicating test counts and clean exit status to the chat transcript, and does NOT dump hundreds of lines of passing test traces into the primary context.
       - **Verbose Diagnostic Restriction to Failures ([BND-02])**: When any double-verification command fails with non-zero exit status, the coordinator prints the relevant error diagnostics and failing assertions to the chat transcript to facilitate immediate root-cause diagnosis.
     - Only when this physical command exits with status code 0 and clean output may the orchestrator declare the ticket resolved, commit changes, and present the completion artifact to the developer.
  5. **Token-Preserving Milestone Notification Stream & Single-Notification Stream Invariant**:
     - Governed by the **Single-Notification Stream Invariant** ([ADR 0017](../docs/adr/0017-swarm-ux-and-single-notification-stream.md)).
     - The orchestrator invokes `invoke_subagent` silently without pre-call chat announcements or speculative progress text (Turn 1).
     - Exactly one concise, single-line blockquote notification is emitted post-dispatch once the confirmed subagent ID is returned (Turn 2).
     - **Absolute Ban on Conversational Preambles**: Conversational introductions, polite status narration, and conversational preambles (e.g., *"I have initiated Stage 1..."*, *"Here is the current status..."*) are strictly prohibited. The message consists exclusively of the single blockquote line.
  6. **Single-Ticket Termination Invariant (Anti-Frontier-Draining Invariant) ([TERM-01], [TERM-02])**:
     - Governed by [ADR 0020](../docs/adr/0020-decentralized-ticket-lifecycle-and-anti-frontier-draining.md).
     - In `/implement <ticket-ref>` (Sub-Trigger A2), execution is strictly locked to the assigned ticket.
     - Upon marking the ticket `Status: resolved` after Stage 3 Double-Verification clearance and commit creation, the primary orchestrator renders the completion artifact containing the handoff command for the next unblocked ticket, and immediately concludes its turn (**Recommend-and-Stop**).
     - The orchestrator is **strictly barred from recalculating the DAG frontier or claiming downstream tickets in the same session**.
     - **Sub-Trigger A1 Exclusivity ([TERM-02])**: Autonomous DAG frontier recalculation and multi-ticket worker dispatch is **exclusively reserved for `/implement-spec` (Sub-Trigger A1)**. Single-ticket execution under `/implement` categorically rejects draining the frontier.

#### Sub-Trigger A3: Hierarchical Worker Delegation & Strict Level-2 Depth Limit
- **Scope & Context**: Sub-delegation by a running `spec-implementer` (Worker Subagent at Level 1 of the orchestration tree) during implementation execution.
- **Hierarchical Diagnostic Delegation ([HIER-01])**:
  - `spec-implementer` is equipped with `invoke_subagent` in its manifest tools.
  - When the builder experiences $>1$ consecutive failing test cycle or encounters unexpected runtime panics, race conditions, or flakiness, it MUST NOT thrash in its own session or accumulate verbose traces.
  - It invokes `bug-diagnoser` (`Workspace: "inherit"`) in a child context to isolate the root cause with a deterministic reproduction command and tagged probes.
  - It may also invoke `primary-researcher` (`Workspace: "inherit"`) if unfamiliar external API contracts, library specifications, or broad type definitions require verification.
  - Sub-delegation briefs MUST adhere to the canonical 6-field Structured Subagent Brief contract with precise file pointers rather than dumping raw error logs.
  - The worker ingests only the distilled root-cause diagnosis and recommended patch returned via `send_message`, shielding its conversational context window.
- **Strict Level-2 Depth Limit ([DEPTH-01])**:
  - The hierarchical delegation tree is strictly capped at Level 2: `Lead Orchestrator (Level 0) -> Worker Subagent (Level 1) -> Leaf Specialist (Level 2)`.
  - `spec-implementer` operates at Level 1 and is authorized to spawn ONLY leaf diagnostic subagents (`bug-diagnoser` or `primary-researcher`). Spawning another `spec-implementer` is **strictly prohibited**.
  - Any child specialist subagent spawned at Level 2 is **strictly barred from spawning further subagents**, capping delegation depth strictly at Level 2.
- **Terminal Output Hygiene Protocol ([HYG-01], [HYG-02])**:
    - **Targeted Test Runner Execution ([HYG-01])**: When executing tests during the Red or Green phase, always run targeted tests scoped to the scenario or file using flags like `-t "<scenario-tag>"` and `--bail 1` (e.g. `npm test -- <test-file> -t "<scenario-tag>" --bail 1`, `pytest <test-file> -k "<scenario-tag>" --maxfail=1`, or `python3 -m unittest -k "<scenario-tag>" -f`). Subagents avoid running the full repository test suite until final pre-completion synchronization.
    - **Bounded File Inspection ([HYG-02])**: When inspecting existing source code files exceeding 100 lines of code, always use line-bounded reads (`view_file` or `read_file` with `StartLine` and `EndLine`). Avoid dumping entire unconstrained file buffers into your conversational context.

#### Sub-Trigger A4: Two-Stage Ephemeral Spec Swarm (`/to-spec`)
- **Scope & Context**: Specification synthesis (`/to-spec` or `/to-spec --delta <domain>`) converting conversational requirements and architectural decisions into an exhaustive, publishable technical specification.
- **The Pipeline Coordinator Invariant & Anti-Monolithic Authoring**:
  - In standard multi-requirement specification mode, the primary orchestrator operates exclusively as the **Pipeline Coordinator**.
  - Monolithic in-session drafting of full specifications in the primary chat session is strictly prohibited (**Anti-Monolithic Invariant**).
  - Encapsulating drafting and adversarial auditing in ephemeral subagents preserves a lean primary context window (< 15,000 tokens), preventing Antigravity auto-compaction and memory loss during subsequent ticket deconstruction.
- **Two-Stage Swarm Topology & Feature Branch Execution Lifecycle ([SWARM-01])**:
  - Prior to subagent dispatch, the coordinator verifies working tree cleanliness and checks out the target feature branch `feat/<feature-slug>` deterministically (via Step 1 Pre-Flight Feature Branch Gate).
  - Stage 1 Spec Drafter Worker and Stage 2 Adversarial Spec Auditor execute directly on the checked-out `feat/<feature-slug>` branch (`Workspace: "inherit"`), preserving clean context isolation (< 15,000 tokens).
  1. **Stage 1: Spec Drafter Worker Dispatch**:
     - The coordinator dispatches Stage 1 Spec Drafter Worker via `invoke_subagent`:
       - **TypeName**: `"self"` (or specialized builder subagent `spec-implementer` / `primary-researcher` for external fact-finding)
       - **Role**: `"Spec Drafter"`
       - **Workspace**: `"inherit"` (executes directly on checked-out `feat/<feature-slug>` branch)
       - **Prompt**: Encapsulates design decisions, target domain, active glossary, ADR constraints, and canonical template (Greenfield Living System Spec or Brownfield Delta Spec).
     - The worker synthesizes the initial specification draft directly to disk at `.scratch/<feature-slug>/spec.md`.
     - The worker reports stage completion via `send_message` with a concise summary (feature slug, mode, requirement count, proposed seams, scenario count).
     - Emits Milestone Notification:
       `> 📝 **Stage 1 (Spec Drafter)**: Synthesizing initial specification draft in background...`
  2. **Stage 2: Adversarial Spec Auditor Dispatch & Three-Tag Contract**:
     - The coordinator dispatches Stage 2 Adversarial Spec Auditor as a distinct subagent via `invoke_subagent`:
       - **TypeName**: `"self"` (or specialized reviewer subagent `code-reviewer` / `design-explorer` / adversarial worker)
       - **Role**: `"Adversarial Spec Auditor"`
       - **Workspace**: `"inherit"` (executes directly on checked-out `feat/<feature-slug>` branch)
       - **Pristine Context Window**: Spawns as a brand-new subagent with a pristine context window (0 prior tokens), completely insulated from conversational history and Stage 1 tool traces.
       - **Standardized Three-Tag Worker Handoff Contract**: State is encapsulated strictly using three tags without dumping raw terminal test runner outputs or verbose compiler logs:
         ```markdown
         <original_task>
         Feature title, target domain, and core requirements from conversational context / /grill-with-docs.
         </original_task>

         <prior_attempt>
         Spec file pointer (.scratch/<feature-slug>/spec.md) and Stage 1 synthesis summary.
         </prior_attempt>

         <instructions>
         Adversarial red-teaming directives:
         1. Mandatory Physical Testing Seam Verification ([SEAM-01], [SEAM-02]): Physically inspect referenced source files and test suites using read_file, confirming public functions, API routes, or CLI flags exist in the physical codebase; if a draft references non-existent files or unexported symbols, refactor the testing seam in-place in .scratch/<feature-slug>/spec.md to target the actual public module boundary ([SEAM-01]). For greenfield modules without existing source files, verify parent package boundaries and declare the seam as a new public interface contract requiring vertical slice scaffolding in Ticket 01; reject private internal helper seams or mocking internal implementation details and rewrite the scenario in-place to exercise the highest public boundary ([SEAM-02]).
         2. Adversarial Scenario Quota Enforcement ([QUOTA-01], [QUOTA-02]): Verify every requirement contains at least one negative ([ERR-xx]) or boundary ([EDGE-xx]) scenario, probe across the 3 mandatory failure categories (Boundary & Schema Validation Failure, External Dependency & IO/Network Failure, State Conflicts & Concurrency/Idempotency), and if any category is missing or a requirement contains only happy-path scenarios, actively synthesize missing scenarios and inject the Given/When/Then steps directly into .scratch/<feature-slug>/spec.md in-place.
         3. Mechanical Baseline Diff Check ([DIFF-01], [DIFF-02]): For brownfield delta specifications (--delta), execute the mechanical baseline diff check against docs/specs/<domain>/spec.md (./scripts/verify-spec.sh --diff-check .scratch/<feature-slug>/spec.md). Verify that all baseline scenarios not declared in ## REMOVED Requirements remain intact, preserving Additive Scenario Discipline ([DIFF-01]). If the delta specification draft silently omits or alters an unmentioned baseline scenario, restore the omitted baseline scenario in-place into the delta specification (.scratch/<feature-slug>/spec.md) and append an advisory notice in the audit report confirming mechanical restoration ([DIFF-02]).
         </instructions>
         ```
     - The auditor refines and enriches `.scratch/<feature-slug>/spec.md` directly on disk in-place and reports audit completion via `send_message`.
     - Emits Milestone Notification:
       `> 🔍 **Stage 2 (Adversarial Auditor)**: Stress-testing physical seams and injecting negative scenarios...`
  3. **Stage 3: Double-Verification Gate & Cockpit Sync ([GATE-01])**:
     - The primary coordinator independently executes the physical Double-Verification Gate in the primary terminal:
       ```bash
       ./scripts/verify-spec.sh --validate .scratch/<feature-slug>/spec.md --strict
       ```
     - Validates physical seam existence on disk using `read_file`.
     - Updates Layer 1 Phase 2 (Living / Delta Spec) in `.scratch/<feature-slug>/task-graph.md` to `✅ completed` if `task-graph.md` exists on disk, or defers canonical cockpit initialization to `/to-tickets`.
  4. **Stage 4: Bounded Chat Transcript Output & Recommend-and-Stop Handoff ([GATE-02])**:
     - The chat summary MUST NOT dump the raw specification content into the transcript.
     - Strictly bounds chat output to 15 lines or fewer displaying:
       1. **Requirements count**: Total modular requirements defined.
       2. **Happy vs adversarial scenario metrics**: Ratio of baseline/happy-path scenarios vs error (`[ERR-xx]`) and boundary (`[EDGE-xx]`) scenarios.
       3. **Verified physical seams**: List of concrete file paths and exports verified on disk.
     - Outputs the exact copy-pasteable execution command:
       ```bash
       /to-tickets .scratch/<feature-slug>/spec.md
       ```
     - Concludes its turn without making further tool calls or initiating implementation (**Recommend-and-Stop**).
- **Single-Turn Direct Escape Hatch (`--direct`) & Failure Circuit Breaker ([SWARM-02])**:
  - For trivial single-requirement spec updates, minor docstring corrections, or single-scenario amendments, the operator may supply `--direct` (`/to-spec --direct` or `/to-spec --delta <domain> --direct`).
  - Under `--direct`, the coordinator synthesizes the specification directly in the primary session without spawning background subagents, bypassing the two-stage swarm, and advances directly to the Double-Verification Gate (Step 4).
  - **Failure Circuit Breaker & Lineage Alert ([SWARM-02])**:
    - If any subagent stage encounters unrecoverable syntax errors, timeout, or empty file generation, the coordinator trips the circuit breaker immediately, halting retries and avoiding runaway loops.
    - Emits a high-priority diagnostic alert in chat with structured failure lineage:
      - `Input`: Specification parameters and draft path.
      - `Expected`: Valid specification draft conforming to grammar on disk.
      - `Actual`: Error condition (e.g., timeout, syntax error, or empty file).
      - `Root Cause`: Identified failure reason.


### Trigger B: Code Review & Pre-Merge Audit $\to$ Auto-Dispatch `code-reviewer`
- **Detection**: User requests a code review, an audit of staged changes, or when an integration branch completes all tickets before opening a PR.
- **Mandatory Actions**:
  1. Do NOT review the diff in the primary conversation (avoids anchoring bias and context pollution).
  2. Dispatch the dedicated `code-reviewer` subagent:
     - **TypeName**: `"self"` / `code-reviewer`
     - **Workspace**: `"inherit"`
     - **Prompt**: Explicitly designate whether to audit **Axis A (Standards)** against `rules/typescript-standards.md` & Fowler smells, or **Axis B (Spec Conformance)** against `spec.md`.
  3. Collate the clean, unpolluted findings and present them objectively to the user.

### Trigger C: Tough Bugs, Race Conditions, & Regressions $\to$ Auto-Dispatch `bug-diagnoser` (Sub-Trigger C: Three-Stage Ephemeral Bug Isolator Swarm)
- **Detection**: An intermittent, non-deterministic, flaky failure, a complex multi-file regression, or invoking `/diagnosing-bugs`.
- **The Pipeline Coordinator Invariant & Anti-Monolithic Debugging**:
  - The primary conversation thread acts strictly as the **Pipeline Coordinator**.
  - Monolithic debugging, speculative code patching, and inline execution of diagnostic probes in the primary session are strictly prohibited (**Anti-Monolithic Invariant**).
  - Isolating diagnostic traces, stack dumps, and probe experiments across ephemeral subagents preserves a lean primary context window (< 15,000 tokens).
- **Execution Scopes & Hotfix Escape Hatch**:
  - **`--direct`**: Hotfix escape hatch for trivial, deterministic bugs. Executes in the primary session under strict 2-failure circuit breaker rules without spawning background subagents.
  - **`--diagnose-only`**: Concludes after Stage 2 completion; delivers the verified `repro.sh`, `diagnosis.md`, and proven root cause without mutating source code.
- **Three-Stage Ephemeral Swarm Topology & Handoff Lifecycle**:
  1. **Stage 1: Ephemeral Isolator Worker Dispatch (`bug-diagnoser`)**:
     - Dispatched via `invoke_subagent`:
       - **TypeName**: `"self"` / `bug-diagnoser`
       - **Role**: `"Bug Isolator"`
       - **Workspace**: `"inherit"`
     - Focuses exclusively on establishing a deterministic, tight pass/fail reproduction harness (< 5s) without guessing causes or reading unconstrained source code. Minimizes reproduction to load-bearing elements.
     - Persists standalone reproduction harness directly on disk at `.scratch/diagnostics/<bug-id>/repro.sh`.
     - Reports stage completion via `send_message` with reproduction exit codes and minimization summary.
  2. **Stage 2: Adversarial Hypothesis & Falsification Worker Dispatch & Three-Tag Contract**:
     - Dispatched via `invoke_subagent` as a distinct subagent:
       - **TypeName**: `"self"`
       - **Role**: `"Hypothesis & Falsification Worker"`
       - **Workspace**: `"inherit"`
       - **Pristine Context Window**: Spawns with 0 prior tokens, insulated from Stage 1 conversation bloat.
       - **Standardized Three-Tag Worker Handoff Contract**: State is encapsulated strictly using three tags without dumping raw terminal traces:
         ````markdown
         <original_symptom>
         Verbatim error message, stack trace, bug report description, or failure observed in test suites.
         </original_symptom>

         <repro_command>
         Pointer to .scratch/diagnostics/<bug-id>/repro.sh and exact reproduction execution command.
         </repro_command>

         <instructions>
         Hypothesis formulation and probe instrumentation directives:
         1. Formulate 3 to 5 ranked, falsifiable predictions with observable outputs before instrumenting code.
         2. Instrument tagged debug probes ([DEBUG-xxxx]), register in .scratch/diagnostics/<bug-id>/probes.json, execute repro.sh, and validate traces.
         3. Enforce the Attack the Premise circuit breaker: halt on 2 consecutive failures.
         4. Mechanically purge all injected probes from codebase before concluding stage.
         5. Write complete diagnostic findings to .scratch/diagnostics/<bug-id>/diagnosis.md.
         </instructions>
         ````
  3. **Stage 3: Opt-in Regression & Fix Worker Dispatch**:
     - Dispatched via `invoke_subagent`:
       - **TypeName**: `"self"` / `spec-implementer`
       - **Role**: `"Regression & Fix Worker"`
       - **Workspace**: `"inherit"`
       - **Pristine Context Window**: Spawns with 0 prior tokens, receiving `<original_symptom>`, `<repro_command>`, and `<instructions>`.
     - Writes a permanent regression test strictly at the verified public architectural seam (`[SEAM-01]`). Prohibits shallow internal private function mocking (`[ERR-SEAM-01]`). If no clean seam exists, records Architectural Seam Finding in `.scratch/diagnostics/<bug-id>/seam-finding.md` and hands off to `/improve-codebase-architecture` (`[SEAM-02]`).
     - Applies the minimal production fix in-place, verifying clean compiler (`tsc --noEmit`) and test suite exit code 0.
  4. **The Attack the Premise Circuit Breaker (2-Failure Invariant)**:
     - When testing hypothesis predictions or attempting patches against the deterministic reproduction command (`repro.sh`):
       - If **two consecutive attempts fail** (`exit code != 0`), the circuit breaker trips immediately.
       - The worker is **STRICTLY PROHIBITED** from writing a third speculative patch attempt before isolating the underlying false premise into `<shared_premise>` and executing a targeted `<falsification_test>`.
       - If the premise deadlocks or hypotheses are exhausted, yield to the coordinator to escalate to the operator via `ask_question`.
  5. **Double-Verification Gate & Bounded Output**:
     - The coordinator independently executes `repro.sh` and the full test suite in the primary terminal (exit code 0).
     - Verifies probe cleanup gate (`git grep '[DEBUG-'` returns 0).
     - Strictly bounds chat transcript summary to $\le 15$ lines with Recommend-and-Stop.
  6. **Downstream Phase Routing & Airgap Preservation ([ROUT-01], [ROUT-02], [AIRGAP-01], [AIRGAP-03])**:
     - Following Double-Verification Gate clearance, the coordinator formulates downstream phase recommendations:
       - Stage 3 Fix Applied on HEAD: Recommend `/code-review` (Phase 5) $\to$ `/security-audit` (Phase 6) $\to$ `/pr` (Phase 7).
       - Observational Scope (`--diagnose-only`): Recommend `/diagnosing-bugs` without flags or `/implement <ticket>` to apply fix.
       - Architectural Seam Finding ([SEAM-02]): Recommend `/improve-codebase-architecture`.
     - **Recommend-and-Stop**: Coordinator concludes turn immediately without code edits. Autonomous crossing into `/code-review`, `/security-audit`, or `/pr` is strictly prohibited ([AIRGAP-01], [AIRGAP-03]).

### Trigger D: External Fact-Finding & API Discovery $\to$ Auto-Dispatch `primary-researcher`
- **Detection**: An architectural decision depends on external library behavior, unfamiliar third-party APIs, or conflicting documentation.
- **Mandatory Actions**:
  1. Do NOT browse dozens of web pages or flood the primary chat with raw documentation dumps.
  2. Dispatch the dedicated `primary-researcher` subagent:
     - **TypeName**: `"self"` / `primary-researcher`
     - **Workspace**: `"inherit"`
     - **Model**: `"flash"` (optimized for high-speed read/search sweeps)
     - **Prompt**: Specific factual question with Tier 1/2 primary source constraint.
  3. Receive the cited Markdown note from `.scratch/research/<slug>.md` and present the factual conclusion to the user.

### Trigger E: Module Deepening & Alternative Interfaces $\to$ Auto-Dispatch `design-explorer`
- **Detection**: Designing a new architectural module boundary, or executing the "Design It Twice" pattern under `/codebase-design`.
- **Mandatory Actions**:
  1. Do NOT settle on the first obvious interface design.
  2. **Three-Stage Ephemeral Architecture Swarm Pipeline (Two-Pass Adversarial Interrogation Protocol)**:
     - **Stage 1 (Pass 1 (Concurrent Generation) [SWARM-01])**: Dispatch 2 to 3 parallel `design-explorer` subagents (`Workspace: "inherit"`, `Model: "pro"`) with contrasting archetypal briefs:
       - **Variant A**: Minimalist Deep Module (1-2 entry points, maximum leverage, hides all internal machinery).
       - **Variant B**: Extensible Builder / Pipeline (composable pipelines, fluent builders, middleware hooks).
       - **Variant C**: Common-Path Zero-Config (single-function convenience for 90% of callers with sensible defaults).
       - Workers persist complete proposals to `.scratch/architecture/<module-slug>/proposals/variant-[a|b|c].md`.
     - **Stage 2 (Pass 2 (Adversarial Cross-Critique) / Cross-Examination [SWARM-03])**: Cross-dispatch rival proposals to fresh subagents using the standardized **Subagent Critique Brief**:
       ```markdown
       <role_and_objective>
       Adversarially cross-examine rival interface proposal from Designer {Rival_ID}. Articulate concrete technical criticisms across three vulnerability axes:
       1. Edge-Case Failure Modes (Edge-Case Vulnerabilities & Unhandled Failure Modes)
       2. Call-Site Cognitive Friction (Hidden Cognitive Load & Friction at Call Sites)
       3. Leaky Abstractions & Seam Fragility
       Evaluate rival design against the Deletion Test and Two-Adapter Law.
       Persist structured critique markdown file directly to:
       .scratch/architecture/<module-slug>/critiques/critique-[rival-pair].md
       </role_and_objective>

       <context_pointers>
       - Target Module: {Target Module Path or Interface Seam}
       - Rival Archetype: {Minimalist | Extensible | Common-Path}
       - Rival Proposal File: .scratch/architecture/<module-slug>/proposals/variant-[rival].md
       - Target Critique File: .scratch/architecture/<module-slug>/critiques/critique-[rival-pair].md
       </context_pointers>

       <verification_gate>
       Verify criticisms against Total TypeScript standards, the Deletion Test, and Two-Adapter Law.
       Persist critique directly to disk at target critique file.
       </verification_gate>

       <strict_guardrails>
       Zero tolerance on any; disk-only persistence; keep files uncommitted in working tree [PRUNE-01].
       </strict_guardrails>

       <completion_protocol>
       Report structured critique via send_message: list concrete criticisms, 3 vulnerability axes, and 1 counter-defense or potential hybrid synthesis.
       </completion_protocol>
       ```
     - **Stage 3 (Pass 3: Optimal Hybrid Synthesis & Debate Matrix Compilation [SWARM-04])**:
       - Dispatch fresh Stage 3 subagent instance (`Role: "Architecture Synthesis & Migration Assessor"`, `Model: "pro"`, `Workspace: "inherit"`).
       - Compile the proposals and cross-critiques into the unified **Cross-Examination Debate Matrix** contrasting variants across interface surface width, hidden complexity, adversarial vulnerabilities, and counter-defenses into `.scratch/architecture/<module-slug>/debate-matrix.md`:
         | Dimension / Criterion | Variant A (Minimalist) | Variant B (Extensible) | Variant C (Common-Path) |
         | :--- | :--- | :--- | :--- |
         | **Interface Surface Width** | 1-2 functions | Builder / Pipeline | 1 function + opts |
         | **Hidden Complexity** | Maximum | Moderate (configurable) | High (opinionated defaults) |
         | **Adversarial Vulnerabilities** | Rigid for edge cases | Steep cognitive friction | Leaks if defaults fail |
         | **Counter-Defenses** | Plugin callback hook | Factory presets | Foundation for Variant A |
       - Synthesize an opinionated optimal hybrid design capturing the strengths of multiple archetypes (such as a Common-Path convenience entry point layered over a Minimalist deep core engine).
       - Audit caller blast radius ([MOD-01]) and produce automated prescriptive `/codemod` recipe in `.scratch/architecture/<module-slug>/migration-assessment.md` with 3-step auto-rollback safety gate if $\ge 3$ callers affected ([MOD-02]).
       - Render the visual Before/After HTML report (`report.html`) utilizing `templates/report-template.html` and `templates/report-tokens.css` into `.scratch/architecture/<module-slug>/report.html`.
     - **Stage 4 (Double-Verification Gate & Presentation)**:
       - Independently verify all workspace artifacts on disk via `scripts/internal/verify_architecture_workspace.py --verify-gate`.
       - Present synthesized decision to operator via `ask_question` with a lean chat summary $\le 15$ lines and Recommend-and-Stop.
     - **Stage 5 (Downstream Phase Routing & Recommend-and-Stop [ROUT-01], [ROUT-02], [ERR-ROUT-01], [EDGE-ROUT-01], [ERR-ROUT-02], [AIRGAP-03])**:
       - **Phase Boundary Routing ([ROUT-01])**: Formulate downstream handoff recommendation:
         - Brownfield living spec domain modification: Recommend `/to-spec --delta <domain>` with starter prompt.
         - Greenfield new capability / domain: Recommend `/to-spec` followed by `/to-tickets` with starter prompt.
         - Standalone ticket / bug refactor: Recommend `/implement <ticket-path>` with starter prompt.
       - **Unclassified Domain & Glossary Fallback ([EDGE-ROUT-01])**: Recommend greenfield `/to-spec` with prompt to define domain slug, querying `GLOSSARY.md` for matching domain vocabulary.
       - **Gate Pre-Condition Enforcement ([ERR-ROUT-02])**: Intercept premature downstream phase transition attempts prior to 4-tier gate clearance with exit code 1, enumerating failed tiers.
       - **Recommend-and-Stop & Airgap Preservation ([ROUT-02], [ERR-ROUT-01], [AIRGAP-03])**: Upon gate clearance and lean summary emission, the coordinator terminates execution immediately without making code edits, modifying production source files, or executing tickets. Strictly prohibited from autonomously crossing into `/to-spec`, `/to-tickets`, or `/implement` in the same turn without an explicit operator command ([AIRGAP-03]).

### Trigger F: Throwaway Spikes & Runnable Proof $\to$ Auto-Dispatch `prototype-builder`
- **Detection**: A question about complex state transitions, algorithm feasibility, or UI layouts requires runnable proof before specification.
- **Mandatory Actions**:
  1. Do NOT build experimental spikes on the main development branch.
  2. Dispatch the dedicated `prototype-builder` subagent:
     - **TypeName**: `"self"` / `prototype-builder`
     - **Workspace**: `"branch"` (Isolated disposable branch)
     - **Prompt**: Instruct the subagent to produce either a Logic Prototype (single-file HTML demo) or UI Prototype (3 structural variants with floating switcher).
  3. Review the empirical findings to ground the upstream `/to-spec` document.

### Trigger G: Inbound Issue & External PR Triage $\to$ Auto-Dispatch `issue-triager`
- **Detection**: Multiple external bug reports, issues, or community pull requests arrive and require classification.
- **Mandatory Actions**:
  1. Dispatch the dedicated `issue-triager` subagent:
     - **TypeName**: `"self"` / `issue-triager`
     - **Workspace**: `"inherit"`
     - **Prompt**: Issue/PR reference ID with instruction to verify claims empirically and query `.out-of-scope/`.
  2. Receive the 5-state classification and durable agent brief.

### Trigger H: Pre-PR Attack Surface Security Gate $\to$ Auto-Dispatch `security-auditor`
- **Detection**: A pull request is being prepared (`/pr`), staged changes are evaluated, and the git diff modifies files matching the **Dual-Domain Attack Surface Matrix** ([ROUTE-01], [BRIEF-02]) or an explicit manual override is active ([ROUTE-04]):
  - **Domain A (Web & Application Endpoints)**: `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, or files declaring `'use server'`.
  - **Domain B (CLI, Tooling & Platform Infrastructure)**: Shell scripts (`scripts/**/*.sh`), internal helpers (`scripts/internal/**/*.py`), process execution (`subprocess`, `os.system`), SQLite database queries (`sqlite3`), and lifecycle hooks (`hooks.json`, `hooks/**/*.sh`).
  - **Explicit Manual Override ([ROUTE-04])**: Inbound review payload specifies `audit_required: true` or Command Center is invoked with `--audit` / `--force-audit`, unconditionally setting `trigger_matched = True`.
- **Mandatory Actions**:
  1. Do NOT generate the PR body or bypass the security check when attack surfaces are modified or manual override is active.
  2. Inspect the staged diff using the Dual-Domain Attack Surface Matrix. If non-attack surface changes (UI styling, documentation, unit tests), bypass Trigger H with zero overhead.
  3. Emit the **Security Decision Audit Trail** ([ROUTE-03]): The Command Center MUST output an explicit single-line log blockquote to chat declaring whether the security audit phase was activated or bypassed along with exact file matches or clean evaluation reason (`> 🛡️ Security Gate: ...`).
  4. Dispatch the dedicated `security-auditor` subagent in read-only mode:
     - **TypeName**: `"self"` / `security-auditor`
     - **Workspace**: `"inherit"`
     - **Model**: `"inherit"`
     - **Prompt**: Direct the subagent to audit the staged changes against the 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, schema validation, mass assignment, client secret exposure) and output `.scratch/<feature-slug>/security-audit.md` (or `.scratch/security/security-audit-<sha>.md`).
  5. Enforce the Severity Gate:
     - **Critical / High Findings**: Halt PR generation immediately with formatted remediation patch diffs; demand resolution before proceeding.
     - **Medium / Low Findings**: Advisory pass; append findings summary and recommendations under `## Merge Danger (Blast Radius)` in the PR description.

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
{Core invariants: zero any, no internal mocking, preserve settled architecture, no lazy truncation, Ticket Mutation Prohibition: NEVER edit ticket files in .scratch/ or set Status: resolved. Only the Pipeline Coordinator executes resolve-ticket.sh in Step 5. Subagents report stage completion without ticket-level resolution status, Prohibition of Intermediate Commits [PRUNE-01]: subagents report completion via send_message with changes staged or in the working tree without committing to HEAD, and host environment invariant: execute terminal commands with BypassSandbox: true}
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
5. `<strict_guardrails>`: Mandatory engineering constraints (e.g. zero `any`, ban on mocking internals, anti-truncation, Ticket Mutation Prohibition: NEVER edit ticket files in `.scratch/` or set `Status: resolved`, subagents report stage completion without ticket-level resolution status, Prohibition of Intermediate Commits [PRUNE-01] without committing to HEAD, and host sandbox incompatibility: execute bash commands with `BypassSandbox: true`).
6. `<completion_protocol>`: Precise handover format for `send_message` so the parent orchestrator can reactively integrate without ambiguity.

---

## 4. Swarm Orchestration & Concurrency Lifecycle

1. **Sequential Dependency Draining & Concurrency Management**: Under `/implement-spec` ([ADR 0036](../docs/adr/0036-guarded-autonomous-pipeline.md)), tickets on the active DAG frontier are processed via **Sequential Dependency Draining** directly on the **integration branch HEAD**. Speculative parallel worktree allocations and multi-tab worker pools are retired to eliminate git merge conflicts and file contention.
2. **Reactive Wakeup Invariant**: Do NOT poll `manage_subagents` in a loop. Antigravity automatically notifies and wakes the parent orchestrator when a subagent sends a message or completes.
3. **Double-Verification Gate & HEAD Commit**:
   - When an implementer subagent reports `BUILDER_GREEN` or stage completion via `send_message`, verify the slice via the Double-Verification Gate (`tsc --noEmit` and targeted test commands with anti-tautology scenario tags).
   - Once verified with clean exit code 0, commit changes to the integration branch HEAD and resolve the ticket via `scripts/resolve-ticket.sh`.
4. **Frontier Recalculation ([TERM-02])**:
   - Once resolved and committed, update the task graph DAG. Tickets whose prerequisites are now met enter the active **Frontier** and are sequentially drained directly on HEAD.
   - **Sub-Trigger A1 Exclusivity**: Autonomous frontier recalculation and multi-ticket worker dispatch is exclusively permitted under `/implement-spec` (Sub-Trigger A1). In single-ticket execution under `/implement` (Sub-Trigger A2), frontier recalculation and autonomous dispatch of downstream tickets is strictly barred; execution must terminate immediately upon resolving the assigned ticket ([TERM-01], [TERM-02]).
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

