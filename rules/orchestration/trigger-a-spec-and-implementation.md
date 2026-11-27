### Trigger A: Multi-Ticket Implementation & Single-Ticket Micro-Swarms $\to$ Auto-Dispatch `spec-implementer`
- **Detection**: A technical specification (`docs/specs/*.md`), multi-ticket implementation DAG (`docs/tickets/` or issue tracker), or an assigned single ticket (`/implement <ticket-ref>`).
- **The Pipeline Coordinator Invariant**:
  - The primary orchestrator must strictly delegate implementation and never modify application code files directly (except when the operator explicitly passes the `--direct` escape hatch).
  - The primary session acts as coordinator: dispatching background workers, relaying structured briefs, receiving verification reports, enforcing double-verification, and reporting milestone progress to the developer without polluting the context window with raw test runner traces or intermediate edits.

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
    - For small self-contained cohesive slices (`<= 2` files), trivial maintenance tasks, simple docstrings, or minor typos where subagent dispatch introduces unnecessary overhead, the developer supplies `--direct` (`/implement <ticket-ref> --direct`).
    - The primary agent executes the change directly within the primary session with strict TDD and compiler verification, bypassing subagent spawning, and jumps to the Double-Verification Gate.
  - **Single-Hop Subagent Builder Delegation ([ORCH-01])**:
    - The primary orchestrator transitions to the **Pipeline Coordinator** persona. Inline code editing in the primary session is prohibited (**Anti-Monolithic Invariant**).
    - Dispatches a single `spec-implementer` (`TypeName: "self"` or `spec-implementer`, `Workspace: "inherit"`) with the 6-field Structured Subagent Brief.
    - The builder subagent executes the complete vertical slice TDD loop (Red $\to$ Green $\to$ Refactor) in the background, keeping heavy test runner traces and intermediate file modifications encapsulated away from the primary context window, preventing Antigravity auto-compaction.
    - **Subagent Brief `<strict_guardrails>` & Session-Scoped Sandbox Fallback ([SANDBOX-01], [EDGE-SANDBOX-01], [GATE-01], [PRUNE-01])**: The brief template `<strict_guardrails>` strictly mandates Session-Scoped Sandbox Fallback (attempt `BypassSandbox: false` first once per session on healthy hosts, and ONLY upon observing `readonly /etc/*: globs not supported`, immediately retry with `BypassSandbox: true` preserving identical `toolSummary` and switch to direct `BypassSandbox: true` for the remainder of that session), Atomic Unsandboxed Command Discipline ([EDGE-SANDBOX-01]): under `BypassSandbox: true`, construct focused, atomic commands without wrapping them in shell wrappers (`env`, `sudo`, `eval`) or multi-stage pipelines, Ticket Mutation Prohibition: NEVER edit ticket files in `.scratch/` or set `Status: resolved`, Prohibition of Intermediate Commits ([PRUNE-01]): subagents report completion via `send_message` with changes staged or in the working tree without committing to HEAD, and NEVER attempt cross-conversation ConnectRPC signaling (`agentapi_client`).
    - Emits Milestone 1 Notification:
      `> 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background. Standing by for completion...`

- **Skeptical Reporting Protocol & Zero-Copy On-Disk Stage Handoff Protocol ([ZCOPY-01], [EDGE-ZCOPY-01], [ERR-ZCOPY-01])**:
  1. **The Skeptical Reporting Protocol & On-Disk Report Persistence ([ZCOPY-01], [EDGE-ZCOPY-01], [ERR-ZCOPY-01])**:
     - The builder subagent (Stage 1) MUST write its full Skeptical Reporting Protocol report (Skepticism Disclaimer, 3-Tier Verification Record, retry iteration count, and modified files) directly to `.scratch/<feature-slug>/stage1-<ticket-id>.md` on disk atomically (`Overwrite: true`), ensuring fresh on-disk state without stale artifact corruption across retry cycles ([EDGE-ZCOPY-01]). Stage 1 notifies the coordinator via `send_message` with the file path ([ZCOPY-01]).
     - **Rejection of Missing or Empty Stage 1 Report ([ERR-ZCOPY-01])**: Prior to Stage 2 escalation or Adaptive Review Gate routing, the Pipeline Coordinator validates the presence and non-zero byte size of `.scratch/<feature-slug>/stage1-<ticket-id>.md` on disk. If the Stage 1 Builder returns `BUILDER_GREEN` via `send_message` but fails to write the file or writes a zero-byte file, the coordinator detects the anomaly, rejects the missing or empty report (`[ERR-ZCOPY-01]`), halts blind Stage 2 dispatch, and requires Stage 1 artifact persistence or trips the failure circuit breaker.
     - Skepticism Disclaimer template:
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
     | **Attack Surface Exposure** | Diff touches **NO** public attack surfaces or schema changes (zero modifications to `**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, or schema mutations/migrations). | Diff touches **any** public attack surface (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, schema mutations/migrations). |
     | **Verification Integrity** | 100% Deep Verification in 3-Tier Verification Record with **zero** Unverified warnings or gaps. | Builder report contains **Unverified** edge cases, mock boundaries, or third-party gaps. |
     | **Builder Fragility** | Builder achieved green within **<= 1 retry cycle** (at most 1 retry cycle). | Builder required **>= 2 retry cycles** (2 or more retry cycles) before green. |
     | **Pipeline Action** | **Fast Path**: Automatically skip Stage 2 review; advance directly to Stage 3 Double-Verification Gate (2–3 minute turnaround). | **Escalation Path**: Automatically dispatch Stage 2 Active Improvement Worker (`TypeName: "self"`, `Workspace: "inherit"`) to break, patch in-place, and re-verify. |

  3. **Stage 2: Adversarial Improvement Phase & Dual-Mode Reviewer Invariant ([ADAPT-02], ADR 0025, [ADR 0031](../../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
     - **Mandatory Ephemeral Worker Context & Clean Conversation Isolation ([EPHM-01], [EPHM-02], [ADR 0031](../../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
       - **Distinct Subagent Spawn for Stage 2 Worker ([EPHM-01])**: GIVEN Stage 1 Builder execution has completed and produced staged changes, WHEN the coordinator advances to Stage 2, THEN the coordinator spawns a brand-new subagent instance via `invoke_subagent` with a clean conversation ID. The new worker starts with zero token history from Stage 1 tool calls, compiler traces, or file reads, completely insulated from prior session bloat.
       - **Prohibition of Cross-Stage Session Reuse ([EPHM-02])**: GIVEN the primary Pipeline Coordinator in `/implement`, WHEN transitioning between Stage 1 Builder and Stage 2 Active Improvement Worker, THEN the coordinator is strictly prohibited from sending review instructions via `send_message` to the Stage 1 subagent ID. Reusing subagent conversation IDs across pipeline stages is categorically forbidden; all cross-stage communication is mediated exclusively by spawning fresh subagents with structured summaries.
     - **Dual-Mode Reviewer Invariant (ADR 0025)**: When Stage 2 Active Review escalation occurs, the Pipeline Coordinator dispatches the improvement worker using `TypeName: "self"` with `Role: "Active Improvement Worker (<ticket-id>)"` and `Workspace: "inherit"`. This ensures the subagent inherits file mutation tools to patch defects in-place on the active workspace, while `agents/code-reviewer.md` remains strictly read-only for passive diff audits.
     - **Standardized Three-Tag Worker Handoff Contract ([TAG-01], [TAG-02], [ZCOPY-01], [EDGE-ZCOPY-01], [ADR 0031](../../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
       - **Structured Three-Tag Prompt Enclosure ([TAG-01], [ZCOPY-01])**: State transitions between sequential subagents are encapsulated in a standardized Three-Tag Markdown enclosure (`<original_task>`, `<prior_attempt>`, `<instructions>`). The coordinator encapsulates the original ticket requirements verbatim within `<original_task>`, encapsulates only the on-disk file pointer `.scratch/<feature-slug>/stage1-<ticket-id>.md` within `<prior_attempt>` without copy-pasting or summarizing Stage 1 report text in chat memory or the prompt ([ZCOPY-01]), and encapsulates active break-and-fix directives within `<instructions>`.
       - **Zero-Copy Pointer Handoff & Overwrite Idempotency ([ZCOPY-01], [EDGE-ZCOPY-01])**: The coordinator passes only the on-disk file pointer `.scratch/<feature-slug>/stage1-<ticket-id>.md` inside `<prior_attempt>`. Stage 2 reads the fresh on-disk state directly without stale artifact corruption ([EDGE-ZCOPY-01]).
       - **Active Improvement Worker `<strict_guardrails>` ([SANDBOX-01], [EDGE-SANDBOX-01], [GATE-01], [PRUNE-01])**: The Stage 2 improvement worker brief includes `<strict_guardrails>` strictly mandating Session-Scoped Sandbox Fallback (attempt `BypassSandbox: false` first once per session on healthy hosts, and ONLY upon observing `readonly /etc/*: globs not supported`, immediately retry with `BypassSandbox: true` preserving identical `toolSummary` and switch to direct `BypassSandbox: true` for the remainder of that session), Atomic Unsandboxed Command Discipline ([EDGE-SANDBOX-01]) invoking focused atomic commands without wrapping in shell wrappers (`env`, `sudo`, `eval`) or multi-stage pipelines, Ticket Mutation Prohibition: NEVER edit ticket files in `.scratch/` or set `Status: resolved`, and Prohibition of Intermediate Commits ([PRUNE-01]): report stage completion without committing to HEAD.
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
     - **Fail-Safe Escalation Degradation ([ESC-01], [ADR 0025](../../docs/adr/0025-dual-mode-improvement-worker-and-graceful-degradation.md))**: When Stage 2 Active Review dispatch encounters an IPC timeout, rate limit error, or model quota exhaustion, the Pipeline Coordinator catches the error, marks the escalation status as `ESCALATION_BYPASSED_TIMEOUT`, appends an explicit risk advisory to the ticket completion record and summary, and advances directly to the Stage 3 Double-Verification Gate in the primary terminal without looping retries and without downgrading to low-reasoning models.
  4. **Stage 3: Double-Verification Gate (Anti-False-Green Invariant)**:
     - **Coordinator Continuation Mandate & Pipeline Coordinator Exclusivity**: Receiving `send_message` from a worker subagent (Stage 1 Builder or Stage 2 Active Improvement Worker) is an intermediate milestone, NOT a termination trigger. The primary Pipeline Coordinator is **strictly prohibited from concluding its turn upon receiving `send_message`**; it must independently execute the physical double-verification command in the primary terminal session and advance directly to Step 5 (`resolve-ticket.sh`). Intermediate subagents report stage completion without ticket-level resolution status, and are strictly barred from mutating ticket files in `.scratch/` or setting `Status: resolved`.
     - The primary orchestrator MUST independently execute the physical project verification command (`./scripts/verify-build.sh` or `tsc --noEmit && npm test`) via terminal command in the primary session after the worker pipeline finishes and before declaring the ticket resolved.
     - Emits Milestone 3 Notification:
       `> 🛡️ **Stage 3 (Verification Gate)**: Running physical double-verification in primary terminal...`
     - **Bounded Verification Output Invariant ([BND-01], [BND-02], [ADR 0031](../../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
       - **Compressed Summary on Clean Exit Code 0 ([BND-01])**: When double-verification commands exit with code 0, the coordinator emits only a concise summary notification indicating test counts and clean exit status to the chat transcript, and does NOT dump hundreds of lines of passing test traces into the primary context.
       - **Verbose Diagnostic Restriction to Failures ([BND-02])**: When any double-verification command fails with non-zero exit status, the coordinator prints the relevant error diagnostics and failing assertions to the chat transcript to facilitate immediate root-cause diagnosis.
     - Only when this physical command exits with status code 0 and clean output may the orchestrator declare the ticket resolved, commit changes, and present the completion artifact to the developer.
  5. **Token-Preserving Milestone Notification Stream & Single-Notification Stream Invariant**:
     - Governed by the **Single-Notification Stream Invariant** ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md)).
     - The orchestrator invokes `invoke_subagent` silently without pre-call chat announcements or speculative progress text (Turn 1).
     - Exactly one concise, single-line blockquote notification is emitted post-dispatch once the confirmed subagent ID is returned (Turn 2).
     - **Absolute Ban on Conversational Preambles**: Conversational introductions, polite status narration, and conversational preambles (e.g., *"I have initiated Stage 1..."*, *"Here is the current status..."*) are strictly prohibited. The message consists exclusively of the single blockquote line.
  6. **Single-Ticket Termination Invariant (Anti-Frontier-Draining Invariant) ([TERM-01], [TERM-02])**:
     - Governed by [ADR 0020](../../docs/adr/0020-decentralized-ticket-lifecycle-and-anti-frontier-draining.md).
     - In `/implement <ticket-ref>` (Sub-Trigger A2), execution is strictly locked to the assigned ticket.
     - Upon marking the ticket `Status: resolved` after Stage 3 Double-Verification clearance and commit creation, the primary orchestrator renders the completion artifact containing the handoff command for the next unblocked ticket, and immediately concludes its turn (**Recommend-and-Stop**).
     - The orchestrator is **strictly barred from recalculating the DAG frontier or claiming downstream tickets in the same session**.
     - **Multi-Ticket Orchestration Exclusivity ([TERM-02])**: Autonomous DAG frontier recalculation, multi-ticket frontier spawning, and reactive auto-chaining are **exclusively permitted from the Command Center via `/implement-spawn` (and opt-in native `/swarm` multi-frontier composition)**. Single-ticket execution under `/implement` categorically rejects draining the frontier.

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
       - **Prompt**: Encapsulates design decisions, target domain, active glossary, ADR constraints, canonical template (Greenfield Living System Spec or Brownfield Delta Spec), and `<strict_guardrails>` explicitly mandating Session-Scoped Sandbox Fallback ([SANDBOX-01]) (attempt `BypassSandbox: false` first once per session on healthy hosts, switching to direct `BypassSandbox: true` preserving identical `toolSummary` ONLY upon observing `readonly /etc/*: globs not supported`) and Atomic Unsandboxed Command Discipline ([EDGE-SANDBOX-01]) (invoking focused atomic commands without wrapping in shell wrappers `env`, `sudo`, `eval`, or pipelines).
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

         <strict_guardrails>
         Session-Scoped Sandbox Fallback [SANDBOX-01]: Attempt sandboxed execution (BypassSandbox: false) first once per session on healthy hosts; ONLY upon encountering "readonly /etc/*: globs not supported", immediately retry with BypassSandbox: true (preserving identical toolSummary) and switch to direct BypassSandbox: true for the remainder of that session.
         Atomic Unsandboxed Command Discipline [EDGE-SANDBOX-01]: Under BypassSandbox: true, invoke focused, atomic commands without wrapping them in env, sudo, eval, or multi-stage shell pipelines.
         </strict_guardrails>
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
