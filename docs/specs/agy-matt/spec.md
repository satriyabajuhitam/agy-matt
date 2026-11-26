# Spec: Ticket-Centric Metadata & Lean Main-Flow Ergonomics

Domain: agy-matt
Status: ready-for-agent

## Context & Motivation
In ADR 0007, the "Zero-Click Push Invariant" introduced full-graph starter prompt generation to ease multi-session handoffs. However, in practice this caused severe metadata sediment and quadruple redundancy: the identical 5-line prompt block was simultaneously duplicated in ticket markdown files, task graph artifacts, conversational chat responses, and the developer's clipboard. Furthermore, tickets were underutilized as execution contracts, and downstream skills (`/code-review`, `/security-audit`, `/pr`, `/retro`) lacked intelligent defaults, frequently interrogating the developer for git references, spec paths, and diff scopes that were already discoverable from session context or Git state.

Codified in ADR 0015, this specification establishes the **Ticket-Centric Metadata & Lean Main-Flow Ergonomics** framework. It elevates technical execution contracts (`Context:`, `Seam:`, `Verification:`, `Guardrails:`) into first-class metadata key-values directly inside ticket markdown files, completely excises internal prompt blocks from tickets, restricts task graph artifacts to clean visual dashboards (Mermaid DAG + status tables), simplifies chat handoffs to minimal 1-line commands (`/implement 01`), and equips downstream skills with zero-interrogation context resolution.

## Requirements
### Requirement: Ticket-Centric Execution Contract Metadata
The ticket generation engine in `/to-tickets` MUST record technical execution contracts as first-class Markdown key-values directly beneath ticket headers, establishing the ticket file as the single source of truth for implementation boundaries.

#### Scenario: [TC-01] First-class ticket metadata key-values
- GIVEN a technical specification being decomposed into issues by `/to-tickets`
- WHEN the agent writes each ticket file to `.scratch/<feature-slug>/issues/<NN>-<slug>.md`
- THEN the ticket MUST contain `**Context:**`, `**Seam:**`, `**Verification:**`, and `**Guardrails:**` as key-values directly below `**Blocked by:**` and `**Status:**`
- AND the `**Context:**` key MUST specify the exact relative spec file path and line anchors (`#Lxx-Lyy`)

#### Scenario: [TC-02] Total excision of internal starter prompt block
- GIVEN a generated ticket file in the issue tracker
- WHEN inspecting the ticket file content
- THEN the ticket file MUST NOT contain a `## Ready-to-Run Starter Prompt` section
- AND the ticket file MUST NOT contain any code block instructing the agent on how to call `/implement` on itself

### Requirement: Intelligent Ticket Ingestion in Implement Engine
The `/implement` execution engine MUST support minimal one-line invocations, autonomously resolving ticket paths, parsing execution metadata from the ticket file, and synthesizing internal subagent briefs without requiring operator copy-pasting.

#### Scenario: [ING-01] Shorthand ticket invocation resolution
- GIVEN an active feature directory under `.scratch/<feature-slug>/issues/`
- WHEN the operator invokes `/implement <NN>` with a 1- or 2-digit number (e.g. `/implement 01`)
- THEN `/implement` MUST autonomously locate and read the corresponding ticket file `.scratch/<feature-slug>/issues/<NN>-*.md`
- AND `/implement` MUST proceed without prompting the user for the full file path

#### Scenario: [ING-02] Autonomous execution metadata extraction from ticket
- GIVEN a valid ticket file containing first-class metadata key-values
- WHEN `/implement` ingests the ticket
- THEN `/implement` MUST extract `Context`, `Seam`, `Verification`, and `Guardrails` directly from the ticket key-values
- AND `/implement` MUST inspect the referenced spec lines via `read_file`
- AND `/implement` MUST construct the 6-field Structured Subagent Brief for `spec-implementer` internally without asking the operator to provide context strings

### Requirement: Clean Visual Task Dashboard and Single-Line Chat Stream
The dashboard rendering engine (`scripts/agy_matt/renderer.py`, exposing `render_task_graph()`, `write_task_graph()`, and `ScaffoldEmptyError`) and Command Center session SHALL maintain `.scratch/<feature-slug>/task-graph.md` strictly as a **Canonical On-Disk Task Graph (Unidirectional Dashboard Projection)** generated exclusively from the **Feature State Store** (`.scratch/<feature-slug>/state.json`) and on-disk ticket frontmatter (`.scratch/<feature-slug>/issues/*.md`). In-place Markdown table regex patching and reverse-parsing of `task-graph.md` back into state are permanently prohibited. Every rendered cockpit MUST preserve well-formed, header-aligned Markdown tables across all 4 modular stages (Stage I Inception & Architecture, Stage II Implementation Swarm, Stage III Verification & Delivery, Stage IV Retrospective), preserve authoritative ticket `Title` values cleanly across all status transitions (preventing `Title` overwrite with `🟡 in-progress`), prevent Phase 7 9-column corruption and Status/Deliverable cell swaps across repeated renders, render canonical 7-character short commit SHAs (never `-` for resolved tickets with recorded commits), and emit clean subfolder ticket links (`issues/<ticket-file>.md`).

#### Scenario: [DASH-01] Task graph artifact restricted to visual Mermaid and status table
- GIVEN a task graph generated by `/to-tickets`
- WHEN the agent renders the Antigravity task graph markdown artifact
- THEN the artifact MUST contain the interactive Mermaid dependency DAG (`graph TD`)
- AND the artifact MUST contain a Markdown progress table mapping Ticket, Title, Blockers, and Status
- AND the artifact MUST NOT contain raw starter prompt code blocks for tickets

#### Scenario: [DASH-02] Contextual worker starter brief emission replacing bare ungrounded commands for fresh sessions
- GIVEN `/to-tickets` has completed task graph synthesis or the Command Center has reconciled completed tickets on the active frontier
- WHEN the agent outputs its chat handoff response for the unblocked frontier
- THEN the agent MUST output Self-Contained Worker Starter Briefs enclosed in markdown code fences containing `Target Ticket`, `Architectural Seam`, `Spec Scenario Tags`, and `Verification Gate`
- AND the agent MUST NOT output bare ungrounded commands (e.g. bare `/implement 01` without context) that leave fresh tabs without architectural seams or verification criteria
- AND the agent MUST maintain lean operational reporting in the Command Center chat stream without dumping repetitive ASCII diagrams or monolithic spec contents

#### Scenario: [ERR-DASH-01] Malformed task graph markdown syntax rejection and self-healing recovery
- GIVEN an existing `task-graph.md` file that has corrupted markdown table formatting or unparseable Mermaid node definitions
- WHEN the Command Center or `/to-tickets` parses the task graph to render the visual dashboard
- THEN the parser MUST reject the malformed schema with an actionable validation diagnostic
- AND the Command Center MUST self-heal by regenerating the status table and Mermaid DAG directly from the authoritative source ticket files under `.scratch/<feature-slug>/issues/` without data loss

#### Scenario: [EDGE-DASH-01] Final frontier transition rendering without empty brief code fences
- GIVEN all implementation tickets in the task graph reach `resolved` status
- WHEN the Command Center renders the updated visual dashboard and chat stream
- THEN the Mermaid diagram in the task graph artifact MUST render all ticket nodes in completed/resolved styling
- AND the Command Center chat stream MUST NOT emit empty starter brief code fences
- AND the Command Center MUST emit a clean phase transition notice announcing full DAG completion along with the recommended downstream evaluation starter brief

#### Scenario: [RENDER-01] Pure unidirectional four-stage cockpit rendering from state.json and ticket frontmatter
- GIVEN a valid `.scratch/<feature-slug>/state.json` containing phases `"1"`..`"8"` (including Phase 5 `code-review`, Phase 6 `security-audit`, and Phase 7 `pr` statuses, deliverables, and fix-loop counts) and ticket files under `.scratch/<feature-slug>/issues/` spanning `resolved` (with 40-char `commitSha`), `in-progress` (after `scripts/agy-matt claim`), `ready-for-agent` (frontier), and `blocked` states
- WHEN `render_task_graph()` / `scripts/agy-matt render` generates `.scratch/<feature-slug>/task-graph.md`
- THEN every table row across Stage I, Stage II, Stage III (including Phase 7 `Pull Request & Sync`), and Stage IV MUST have the exact column count matching its table header with zero Status/Deliverable swaps
- AND every `in-progress` ticket row MUST preserve its exact ticket `Title` intact rather than overwriting `Title` with `🟡 in-progress`, every resolved ticket row MUST display its 7-character short commit SHA (never `-` or 40-char), and every ticket link MUST use `issues/<ticket-file>.md`

#### Scenario: [RENDER-02] Unidirectional overwrite immunity against corrupted or manually edited task-graph.md
- GIVEN an existing `.scratch/<feature-slug>/task-graph.md` corrupted with a 9-column Phase 7 row, overwritten `Title` cells (`🟡 in-progress`), broken Markdown pipes, or stale manual status edits while `state.json` and `issues/*.md` remain authoritative
- WHEN `scripts/agy-matt render` (or `claim`, `resolve`, `report`, `reconcile`) executes
- THEN `renderer.py` MUST completely ignore the prior contents of `task-graph.md`, regenerate the full Markdown cockpit purely from `state.json` and `issues/*.md`, and atomically replace `task-graph.md` via temp file + `os.replace()` without reverse-parsing any Markdown back into `state.json`

#### Scenario: [ERR-RENDER-01] Empty ticket directory rejection and atomic render IO failure safety
- GIVEN a feature directory containing zero ticket markdown files in `issues/` OR an unwritable `.scratch/<feature-slug>/` directory (`chmod 555`) during `write_task_graph()`
- WHEN `scripts/agy-matt render` or `write_task_graph()` executes
- THEN an empty `issues/` directory MUST raise a typed `ScaffoldEmptyError` with an actionable diagnostic without clobbering prior state
- AND an unwritable target directory MUST fail cleanly with `OSError` / `IO_WRITE_ERROR`, cleaning up any temporary file and leaving any pre-existing `task-graph.md` uncorrupted

#### Scenario: [EDGE-RENDER-01] Byte-identical idempotent rendering and Markdown pipe escaping in titles and deliverables
- GIVEN a feature state whose ticket titles or phase deliverables contain Markdown pipe characters (`|`), commas, or inline code backticks
- WHEN `render_task_graph()` executes twice sequentially against unchanged `state.json` and `issues/*.md`
- THEN pipe characters inside cell text MUST be escaped (`\|`) so every rendered Markdown row preserves exact column alignment
- AND both consecutive renders MUST produce byte-for-byte identical output with zero timestamp or ordering jitter

#### Scenario: [EDGE-RENDER-02] Repeated phase reports and render-dashboard calls preserve Status and Deliverable column integrity without swap or reset
- GIVEN a feature workspace where `scripts/agy-matt report code-review PASS` has recorded Phase 5 (`status: "✅ completed"`, `deliverable: ".scratch/<slug>/code-review.md"`) and Phase 6 (`status: "⏳ ready-for-audit"`) in `state.json`
- WHEN `scripts/agy-matt render` and `scripts/resolve-ticket.sh --render-dashboard` execute repeatedly after the phase report
- THEN Phase 5 MUST retain `✅ completed` strictly in the `Status` column and `.scratch/<slug>/code-review.md` strictly in the `Deliverable` column without swapping cells or resetting Phase 5/6/7 back to `⬜ pending`

### Requirement: Zero-Interrogation Downstream Handoff Resolution
The downstream quality, security, delivery, and retrospective skills (`/code-review`, `/security-audit`, `/pr`, `/retro`) MUST resolve their operational context from Git state and session memory when invoked without arguments, forbidding unnecessary operator interrogation.

#### Scenario: [AUTO-01] Zero-argument code review with autonomous base branch and spec detection
- GIVEN all tickets in the active task graph have been implemented and verified
- WHEN the operator invokes `/code-review` without arguments
- THEN the agent MUST autonomously determine the base fixed point using `git merge-base main HEAD`
- AND the agent MUST autonomously resolve the active spec file from `.scratch/<feature-slug>/spec.md` or `docs/specs/`
- AND the agent MUST NOT prompt the operator to specify the base branch or spec file path

#### Scenario: [AUTO-02] Zero-argument security audit scoping against merge base
- GIVEN staged or committed code changes on the active feature branch
- WHEN the operator invokes `/security-audit` without arguments
- THEN the agent MUST autonomously compute the diff against the base branch (`git merge-base main HEAD`)
- AND the agent MUST evaluate the diff against the 5 full-stack threat vectors without prompting for scoping flags

#### Scenario: [AUTO-03] Autonomous evidence-driven pull request body synthesis
- GIVEN completed tickets, clean code review verdicts, and passing security audits in session context
- WHEN the operator invokes `/pr` without arguments
- THEN the agent MUST gather the completed ticket titles and acceptance criteria from `.scratch/<feature-slug>/issues/`
- AND the agent MUST extract the Specification Delta from the active spec file
- AND the agent MUST compile the canonical evidence-driven PR body without requesting manual prose input from the operator

### Requirement: Self-Contained Worker Starter Brief Generation
The Command Center session SHALL synthesize structured, copy-pasteable Self-Contained Worker Starter Briefs for all unblocked tickets on the active DAG frontier, packaging ticket path, architectural seams, spec scenario tags, verification commands, and strict worker termination protocol mandating local commit, task graph update, and immediate turn halt without downstream ticket prompt drafting.

#### Scenario: [BRIEF-01] Structured starter brief emission for active frontier
- GIVEN a task graph DAG with one or more unblocked frontier tickets under `.scratch/<feature-slug>/issues/`
- WHEN the Command Center evaluates the active frontier following ticket decomposition or operator report-back
- THEN the Command Center MUST generate a structured markdown code block for each unblocked frontier ticket
- AND the brief MUST contain explicit key-values for `Target Ticket`, `Architectural Seam`, `Spec Scenario Tags`, and `Verification Gate`
- AND the brief MUST contain explicit execution instructions directing the worker to run `/implement <path>`, apply TDD, satisfy Double-Verification, commit to HEAD, update `task-graph.md`, and conclude with Recommend-and-Stop directing operator return to CC without drafting downstream ticket prompts

#### Scenario: [BRIEF-02] Multi-frontier provisioning for parallel/serial execution
- GIVEN a task graph DAG with multiple independent unblocked frontier tickets (e.g. Ticket 02 and Ticket 03)
- WHEN the Command Center emits the active frontier recommendations
- THEN the Command Center MUST output separate, self-contained starter briefs for each unblocked ticket
- AND the Command Center MUST present them in clear multi-frontier presentation format enabling the operator to copy prompts into parallel fresh tabs or execute them sequentially in a single tab
- AND the Command Center MUST NOT serialize or suppress unblocked tickets prematurely

#### Scenario: [ERR-BRIEF-01] Handling missing seams or unanchored ticket paths
- GIVEN an unblocked ticket file on the frontier that lacks an explicit `Seam:` key or has an invalid/missing file path
- WHEN the Command Center attempts to construct the starter brief
- THEN the Command Center MUST inspect the underlying ticket frontmatter and referenced specification section
- AND if the architectural seam cannot be resolved from the ticket or specification, the Command Center MUST flag the malformed ticket with an actionable diagnostic warning in chat
- AND the Command Center MUST halt prompt generation for that specific ticket until corrected, while continuing to provision valid peer frontier tickets

#### Scenario: [ERR-BRIEF-02] Malformed ticket frontmatter schema rejection
- GIVEN an unblocked ticket file on the frontier with malformed YAML/Markdown frontmatter (such as missing mandatory fields `Blocked by:` or `Status:`, or unparseable metadata lines)
- WHEN the Command Center parses ticket files to construct the worker starter brief
- THEN the Command Center MUST fail boundary schema validation for the malformed ticket
- AND the Command Center MUST emit an explicit diagnostic warning in chat identifying the malformed file and missing fields
- AND the Command Center MUST halt starter brief emission for that specific invalid ticket while safely continuing to process valid peer frontier tickets

#### Scenario: [EDGE-BRIEF-01] Single unblocked ticket remaining on final frontier
- GIVEN a task graph DAG where all tickets are resolved except for a single final frontier ticket (e.g. Ticket N)
- WHEN the Command Center evaluates the frontier state
- THEN the Command Center MUST emit exactly one self-contained starter brief for the final ticket
- AND the brief instructions MUST explicitly remind the worker session that upon completion, the operator should report final DAG completion (`"semua tiket selesai"`) to CC to initiate downstream evaluation phases

#### Scenario: [ERR-BRIEF-03] Worker starter brief omission of downstream next-step fields
- GIVEN the Command Center generating a worker starter brief for an unblocked frontier ticket
- WHEN the starter brief markdown template is populated
- THEN the template MUST NOT contain fields instructing the worker to scan or recommend next frontier tickets
- AND the brief MUST explicitly mandate that downstream frontier calculation is reserved exclusively for the Command Center session

#### Scenario: [ERR-BRIEF-04] Circular dependency or orphaned blocking edges in ticket frontmatter
- GIVEN tickets in `.scratch/<feature-slug>/issues/` containing circular dependencies (such as Ticket 02 blocked by 03, and Ticket 03 blocked by 02) or references to non-existent blocker tickets
- WHEN the Command Center evaluates the active frontier to synthesize worker starter briefs
- THEN the Command Center DAG engine MUST detect the dependency cycle or orphaned blocker
- AND the Command Center MUST emit an actionable diagnostic error identifying the cyclic or orphaned ticket references
- AND the Command Center MUST halt starter brief emission for the affected cycle to prevent deadlock

#### Scenario: [EDGE-DASH-COLLISION] Clustered subgraph empty state layout collision resiliency and positional integrity
- GIVEN a task graph state where one or more clustered subgraphs (`S_RESOLVED`, `S_IN_PROGRESS`, `S_FRONTIER`, `S_BLOCKED`) contain zero tickets
- WHEN `resolve_ticket.py --render-dashboard` or `ManifestValidator.render_task_dashboard()` renders the Mermaid `graph TD` block
- THEN the dashboard engine MUST prevent bounding box collapse (0x0 coordinates) and visual label overlap (`✅ Co🟡phletePdg&eVerified`) between empty subgraphs in Mermaid layout
- AND all rendered subgraphs and ticket nodes MUST maintain proper visual hierarchy and readable positioning across both Light and Dark IDE themes

#### Scenario: [MOD-COCKPIT-01] Modular four-stage task graph cockpit architecture without Mermaid layout dependency
- GIVEN a feature track state in `.scratch/<feature-slug>/`
- WHEN `resolve_ticket.py --render-dashboard` or `ManifestValidator.render_task_dashboard()` renders `task-graph.md`
- THEN the dashboard MUST render a top-level Mission Brief header documenting the feature objective and current active stage
- AND the dashboard MUST partition the lifecycle into 4 modular stages: Stage I (Inception & Architecture), Stage II (Implementation Swarm with Active Frontier and Ticket Table), Stage III (Verification & Delivery with optional Security Audit indication), and Stage IV (Retrospective)
- AND the dashboard MUST prune the fragile Mermaid `graph TD` block, relying on markdown tables and structured text pathways for terminal-friendly, zero-glitch ergonomics across all themes
- AND `validate_task_graph_schema` MUST validate the modular 4-stage cockpit schema cleanly without requiring Mermaid DAG code blocks

#### Scenario: [LINK-COCKPIT-01] Workspace-relative ticket link navigation in task graph cockpit across platforms
- GIVEN a feature track state in `.scratch/<feature-slug>/`
- WHEN `resolve_ticket.py --render-dashboard` or `ManifestValidator.render_task_dashboard()` renders the ticket links in `task-graph.md`
- THEN all generated ticket link URLs in both the Active Frontier section and the Stage II Status Progress Table MUST use workspace-relative paths in the format `.scratch/<feature-slug>/issues/<ticket-file>.md`
- AND the links MUST NOT use fragile `./issues/` prefixes that resolve incorrectly to `\.\issues\` in Windows VS Code environments or fail when clicked from chat panels
- AND clicking ticket links in `task-graph.md` or chat previews MUST navigate reliably to the on-disk ticket markdown file across Windows, Linux, and macOS platforms

#### Scenario: [LINK-COCKPIT-02] Clean subfolder ticket link navigation in task graph cockpit across platforms
- GIVEN a feature track task graph located at `.scratch/<feature-slug>/task-graph.md`
- WHEN `resolve_ticket.py --render-dashboard` or `ManifestValidator.render_task_dashboard()` renders ticket links in `task-graph.md`
- THEN all generated ticket link URLs in both the Active Frontier section and the Stage II Status Progress Table MUST use clean subfolder relative paths in the format `issues/<ticket-file>.md` (without leading `./` or duplicate `.scratch/<slug>/` prefixes)
- AND the links MUST NOT use fragile `./issues/` prefixes that resolve incorrectly to `\.\issues\` in Windows VS Code environments
- AND the links MUST NOT use workspace-relative `.scratch/<slug>/issues/` paths that create broken double-nested directories (`.scratch/<slug>/.scratch/<slug>/issues/`) when resolved from within `task-graph.md`
- AND clicking ticket links in `task-graph.md` in VS Code (editor and Markdown preview) MUST navigate reliably to the on-disk ticket markdown file across Windows, Linux, and macOS platforms

#### Scenario: [LEAN-EVAL-01] Ultra-lean evaluation starter command generation in Command Center and CLI
- GIVEN the Command Center or Resolver CLI generating starter instructions for downstream evaluation phases (`/code-review`, `/security-audit`, `/pr`)
- WHEN `--lean` is specified or when formatting the default Command Center chat stream for human operators
- THEN the Command Center MUST emit an ultra-lean starter command containing only the clean slash command (e.g. `/code-review`, `/security-audit`, `/pr`) enclosed in code blocks
- AND the Command Center MUST NOT emit verbose 20-line boilerplate prompts repeating autonomous skill behaviors
- AND detailed contextual brief generation MUST remain accessible when explicitly requested without breaking existing contract tests

### Requirement: Self-Healing Task Graph Reconciliation
The Command Center session and reconciliation engine (`scripts/agy_matt/state.py`, `scripts/agy_matt/cli.py`, and `scripts/agy-matt reconcile` / thin shim `scripts/resolve-ticket.sh --reconcile`) MUST validate physical filesystem and Git ground truth (**Strict Commit Reconciliation** on HEAD, `.scratch/<feature-slug>/state.json`, and ticket frontmatter in `.scratch/<feature-slug>/issues/*.md` parsed strictly with multiline start-of-line anchors `[ANCHOR-RULE-01]`), permanently prohibiting reverse-parsing or regex-scraping of `task-graph.md` across both the reconciler and watcher helpers (`_scan_resolved_ticket_ids()` in `scripts/internal/implement_spawn.py`), eliminating false ticket IDs harvested from numeric commit SHA prefixes such as `95ac9ed` -> `95` or `204a1ac` -> `204`. Upon reconciliation, the engine MUST persist verified canonical 40-character commit SHAs and ticket statuses atomically into `state.json` and ticket frontmatter, then regenerate `task-graph.md` unidirectionally.

#### Scenario: [RECON-01] Physical git commit verification and automatic task graph synchronization
- GIVEN an operator reports completion of a ticket (e.g., `"tiket 01 selesai"`) in the Command Center session
- WHEN the Command Center processes the report-back turn
- THEN the Command Center MUST verify that new git commits corresponding to the ticket exist on Git HEAD
- AND the Command Center MUST check the frontmatter status of `.scratch/<feature-slug>/issues/<NN>-*.md` and the status table in `.scratch/<feature-slug>/task-graph.md`
- AND if the worker session failed to update the status to `resolved` or omitted `task-graph.md` updates, the Command Center MUST execute `./scripts/resolve-ticket.sh <NN>` to repair the on-disk state in-place
- AND the Command Center MUST re-evaluate the DAG to identify newly unblocked frontier tickets

#### Scenario: [ERR-RECON-01] Rejection and alert when operator reports completion but zero git commits exist on HEAD
- GIVEN an operator reports that a ticket is complete (e.g., `"tiket 02 selesai"`)
- WHEN the Command Center inspects Git HEAD and finds zero new commits or code modifications associated with the ticket
- THEN the Command Center MUST reject the completion claim
- AND the Command Center MUST alert the operator with an explicit warning stating that no physical git commit evidence was found on HEAD
- AND the Command Center MUST keep the ticket in `in-progress` or `ready-for-agent` status without advancing the DAG frontier

#### Scenario: [ERR-RECON-02] Git repository lock or detached HEAD state handling during self-healing reconciliation
- GIVEN an operator reports completion of a ticket (e.g., `"tiket 01 selesai"`)
- WHEN the Command Center inspects Git repository state and detects an active Git lock file (`.git/index.lock`) or a detached HEAD condition
- THEN the Command Center MUST NOT attempt forced automated git commits or silent destructive branch modifications
- AND the Command Center MUST emit an explicit diagnostic alert instructing the operator on how to safely resolve the lock or detached HEAD condition
- AND the Command Center MUST preserve the unmutated ticket state until Git repository consistency is restored

#### Scenario: [ERR-RECON-03] Disk write or permission failure during task graph synchronization
- GIVEN the Command Center validates physical git commit evidence for a reported ticket
- WHEN the Command Center encounters an IO or permissions failure when attempting to update `.scratch/<feature-slug>/task-graph.md` on disk
- THEN the Command Center MUST catch the filesystem failure and log `IO_WRITE_ERROR`
- AND the Command Center MUST NOT mark the ticket reconciliation as successful in memory while on-disk state is desynchronized
- AND the Command Center MUST alert the operator with an actionable error and retry instructions without corrupting existing disk artifacts

#### Scenario: [EDGE-RECON-01] Concurrent multi-ticket report ("tiket 1, 2 selesai") batch reconciliation
- GIVEN an operator executes multiple tickets in parallel fresh tabs and reports them simultaneously (e.g., `"tiket 02 dan 03 selesai"`)
- WHEN the Command Center processes the multi-ticket report turn
- THEN the Command Center MUST iterate through each declared ticket in dependency order
- AND the Command Center MUST independently verify Git commit evidence and frontmatter for each ticket
- AND the Command Center MUST synchronize `task-graph.md` for all verified tickets in a single batched reconciliation turn before emitting downstream frontier briefs

#### Scenario: [EDGE-RECON-02] Idempotent handling of duplicate ticket resolution report-backs
- GIVEN an operator reports completion for a ticket that was already verified and marked as `resolved` (e.g., duplicate `"tiket 01 selesai"`)
- WHEN the Command Center processes the report-back turn
- THEN the Command Center MUST verify that the ticket is already marked `resolved` with existing commit evidence in `task-graph.md`
- AND the Command Center MUST execute an idempotent no-op without creating duplicate audit log entries or resetting downstream frontier progress
- AND the Command Center MUST re-emit the current active unblocked frontier briefs to keep the operator workflow moving forward without error

#### Scenario: [RECON-JSON-01] Reconciliation and watcher ticket scan ignore task-graph.md regex scraping and avoid numeric SHA prefix false positives
- GIVEN a feature workspace where `task-graph.md` contains resolved commits with leading numeric digits (`95ac9ed`, `204a1ac`) or corrupted status rows, while `state.json`, `issues/*.md` frontmatter, and Git HEAD represent authoritative truth
- WHEN `scripts/agy-matt reconcile` executes against the feature directory OR `_scan_resolved_ticket_ids()` scans resolved tickets
- THEN resolved ticket IDs MUST be derived exclusively from `state.json`, multiline-anchored `issues/*.md` frontmatter (`[ANCHOR-RULE-01]`), and **Strict Commit Reconciliation** on Git HEAD
- AND neither the reconciler nor `_scan_resolved_ticket_ids()` MUST scrape `task-graph.md` or emit phantom ticket IDs (`95`, `204`), and `reconcile` MUST unidirectionally re-render `task-graph.md` with uniform 7-character short SHAs backed by full 40-character SHAs in `state.json`

#### Scenario: [ERR-RECON-JSON-01] Reconciliation fails fast on corrupted state.json or missing feature directory without Markdown fallback
- GIVEN a feature workspace whose `.scratch/<feature-slug>/state.json` contains malformed JSON or an explicit `--tracker-dir` / feature path that does not exist on disk
- WHEN `scripts/agy-matt reconcile` executes
- THEN the reconciler MUST fail cleanly with a non-zero exit code and actionable diagnostic identifying the corrupted `state.json` or missing path
- AND the reconciler MUST NOT silently fall back to reverse-parsing `task-graph.md` or mutating unrelated feature directories

#### Scenario: [EDGE-RECON-JSON-01] Lockstep state.json and frontmatter repair when verified Git commit exists for stale in-progress ticket
- GIVEN Ticket `03` (`issues/03-renderer.md`) currently marked `Status: in-progress` in both frontmatter and `state.json` alongside a verified commit on Git HEAD matching strict ticket reconciliation (`feat(runtime): implement pure renderer (ticket 03)`)
- WHEN `scripts/agy-matt reconcile` executes
- THEN the reconciler MUST resolve the commit's full 40-character SHA via `git rev-parse`, atomically update `issues/03-renderer.md` (`Status: resolved`) and `state.json` (`tickets["03"].status = "resolved"`, `commitSha = <40-char>`), and unidirectionally re-render `task-graph.md` showing `✅ resolved` and the 7-character short SHA

### Requirement: Contextual Evaluation Phase Brief Generation
The Command Center session SHALL synthesize enriched, contextual starter briefs for downstream evaluation phases (`/code-review`, `/security-audit`, and `/pr`) in fresh tabs once the task graph reaches 100% resolution, embedding exact specification paths, git diff ranges, attack surface boundaries, and strict directives mandating in-session remediation until PASS and immediate sealing with return to CC upon PASS.

#### Scenario: [EVAL-01] Contextual code review starter brief synthesis with living spec path and git diff range
- GIVEN all implementation tickets in `.scratch/<feature-slug>/task-graph.md` have reached `resolved` status
- WHEN the operator reports DAG completion or the Command Center verifies 100% task graph resolution
- THEN the Command Center MUST emit a copy-pasteable starter brief for a fresh `/code-review` tab
- AND the brief MUST embed the target living specification path (`docs/specs/<domain>/spec.md`), the delta spec path, and the exact git diff range (e.g. `main...HEAD`)
- AND the brief MUST instruct the review session to execute `/code-review --fix` in-session if findings are detected until PASS, update `task-graph.md`, and direct the operator back to CC upon PASS without emitting subsequent phase prompts

#### Scenario: [EVAL-02] Contextual security audit starter brief synthesis with attack surface pointers
- GIVEN a code review phase has achieved `verdict: PASS` and the operator reports review completion to CC
- WHEN the Command Center evaluates the changes against potential security threat vectors
- THEN the Command Center MUST emit a copy-pasteable starter brief for a fresh `/security-audit` tab
- AND the brief MUST identify changed attack surface seams (API routes, authentication handlers, DB schemas, server actions)
- AND the brief MUST instruct the security audit session to execute `/security-audit --fix` if vulnerabilities are detected until PASS, update `task-graph.md`, and direct the operator back to CC upon PASS without advancing to `/pr`

#### Scenario: [ERR-EVAL-01] Review remediation loop and circuit breaker halt on persistent critical findings
- GIVEN a fresh evaluation session (`/code-review` or `/security-audit`) that attempts automated remediation via `--fix`
- WHEN the evaluation findings persist after two successive remediation attempts (`fixLoopCount >= 2`)
- THEN the evaluation session MUST activate the remediation circuit breaker
- AND the evaluation session MUST halt automated remediation, log `ESCALATION_CIRCUIT_BREAKER_TRIGGERED`, mark status as `⚠️ escalated-to-human` in `task-graph.md`, and direct the operator to resolve the defect manually in the Command Center

#### Scenario: [EDGE-EVAL-01] Expedited evaluation brief generation for zero-code-change documentation diffs
- GIVEN all implementation tickets reach `resolved` status for a specification that only modified documentation or markdown artifacts
- WHEN the Command Center evaluates the Git diff (`git diff --name-only main...HEAD`) to construct the evaluation brief
- THEN the Command Center MUST identify that the diff contains zero executable application code or attack surface seams
- AND the Command Center MUST generate the `/code-review` and `/security-audit` starter briefs with an expedited verification notice
- AND the brief MUST instruct the evaluation sessions to perform fast-path verification confirming no unexpected code or credential files were touched

#### Scenario: [ERR-EVAL-02] Evaluation tab prompt emission rejection when review tab attempts PR brief drafting
- GIVEN an evaluation session in `/code-review` or `/security-audit` completing with `verdict: PASS`
- WHEN the evaluation session generates its completion report
- THEN the agent MUST NOT draft or emit the contextual `/pr` starter brief
- AND the agent MUST instruct the operator to return to the Command Center so that CC can evaluate release readiness and synthesize the `/pr` starter brief

#### Scenario: [ERR-EVAL-03] Evaluation brief generation rejection on detached HEAD or missing base branch
- GIVEN the Command Center attempting to synthesize contextual evaluation briefs (`/code-review` or `/security-audit`)
- WHEN the Command Center runs `git diff` and detects that the base branch (e.g. `main`) does not exist or the repository is in a detached HEAD state with zero common ancestors
- THEN the Command Center MUST fail evaluation brief synthesis with an explicit diagnostic error
- AND the Command Center MUST NOT emit incomplete or malformed diff ranges in the brief
- AND the Command Center MUST prompt the operator to fetch the base branch or checkout a valid feature branch before proceeding

### Requirement: Canonical 11-Asset Installer Parity and Mechanical Distribution Gate
All four plugin distribution channels (`install.sh` in `--copy` mode, `scripts/install.sh` branch archive fallback, `scripts/enable-in-project.sh` standalone copy mode, and `scripts/package-bundle.sh`) MUST uphold **Installer Asset Parity** by deploying the exact canonical 11-asset **Runtime Plugin Bundle** (`plugin.json`, `hooks.json`, `icon.png`, `README.md`, `skills`, `agents`, `rules`, `scripts`, `hooks`, `templates`, `schemas`), where the `scripts` runtime asset MUST bundle both the executable `scripts/agy-matt` **Unified Plugin CLI** (granted `+x` permissions) and the complete `scripts/agy_matt/` **Plugin-Private Runtime Namespace** package, recursively stripping all `__pycache__/` directories and `*.pyc` files across both `scripts/agy_matt/` and `scripts/internal/` as well as OS temporary files (`.DS_Store`, `Thumbs.db`, `*.swp`), excluding authoring-only directories and root state files (`evals/`, `tests/`, `docs/`, `.git/`, `.scratch/`, `.agents/`, `PROJECT_STATE.md`, `ARCHITECTURE.md`, `CODING_STANDARDS.md`, `GLOSSARY.md`), aborting with a non-zero exit code if any required source runtime asset is missing or unreadable (including broken/cyclic symlinks), and enforcing executable (`+x`) permissions on `scripts/` and `hooks/`. Root `install.sh` MUST preserve `--global` and `--symlink` (`-s`) as its default execution mode while supporting `--copy` (`-c`) and `--project <dir>`. `ManifestValidator.validate_installer_asset_parity()` in `scripts/internal/verify_integrity.py` (invoked via `./scripts/verify-plugin-integrity.sh`) MUST verify 11-asset parity across all four channels alongside the physical presence and executability of `scripts/agy-matt` and presence of `scripts/agy_matt/__init__.py`.

#### Scenario: [PARITY-01] Complete 11-asset standalone bundle deployment with bytecode sanitization and executable hook permissions
- GIVEN a source plugin workspace containing all 11 canonical runtime assets (`plugin.json`, `hooks.json`, `icon.png`, `README.md`, `skills`, `agents`, `rules`, `scripts`, `hooks`, `templates`, `schemas`) alongside authoring artifacts (`tests/`, `evals/`, `docs/`, `.scratch/`, `.agents/`, `PROJECT_STATE.md`, `ARCHITECTURE.md`) and `__pycache__/*.pyc` or `.DS_Store` files inside `scripts/internal/`
- WHEN the operator executes physical standalone packaging or installation via `install.sh --copy --project <target>`, `scripts/enable-in-project.sh <target> --path <source>`, `scripts/package-bundle.sh --output-dir <dist>`, or `scripts/install.sh` branch archive fallback
- THEN the resulting deployed directory or tarball MUST contain all 11 canonical runtime assets and zero authoring directories or root state files (`evals/`, `tests/`, `docs/`, `.git/`, `.scratch/`, `.agents/`, `PROJECT_STATE.md`, `ARCHITECTURE.md`)
- AND all `__pycache__` directories, `*.pyc` bytecode artifacts, and OS temporary files (`.DS_Store`, `Thumbs.db`, `*.swp`) MUST be stripped recursively from the deployed target across all four channels
- AND `./scripts/adaptive-gate.sh` and `./hooks/research-cache.sh` inside the deployed target MUST carry executable (`+x`) permissions so `hooks.json` lifecycle commands execute without permission errors

#### Scenario: [PARITY-02] Mechanical 11-asset parity gate across all four distribution channels in integrity validator
- GIVEN the workspace installer scripts `install.sh`, `scripts/install.sh`, `scripts/enable-in-project.sh`, and `scripts/package-bundle.sh` on disk
- WHEN `./scripts/verify-plugin-integrity.sh` (or `ManifestValidator` via `run_integrity_check()` in `scripts/internal/verify_integrity.py`) validates distribution integrity
- THEN `ManifestValidator` MUST inspect all four distribution scripts against the canonical 11-asset `Runtime Plugin Bundle` definition
- AND the validator MUST exit with code `0` when all four channels declare and copy the identical 11-asset set, strip bytecode caches, and set executable permissions on `scripts/` and `hooks/`

#### Scenario: [ERR-PARITY-01] Integrity validator rejection of missing or drifted runtime asset declarations in installer scripts
- GIVEN one of the four distribution scripts (`install.sh`, `scripts/install.sh`, `scripts/enable-in-project.sh`, or `scripts/package-bundle.sh`) omits a required asset (such as `schemas` or `icon.png`) or adds an unapproved authoring directory (such as `tests` or `docs`) to its copy list
- WHEN `ManifestValidator` in `scripts/internal/verify_integrity.py` runs against the workspace root
- THEN validation MUST fail with a non-zero exit code (`1`) and emit a `ValidationError` pinpointing the drifted installer script path and the exact missing or extraneous asset names

#### Scenario: [ERR-PARITY-02] Missing mandatory source asset, broken symlink, or unwritable destination IO failure across all four bundle channels
- GIVEN a source workspace missing a required runtime asset (such as `plugin.json`, `icon.png`, or `schemas`), containing a dangling/cyclic symlink for a required asset, or targeting a read-only/unwritable destination directory causing copy or `chmod` failure
- WHEN `install.sh --copy`, `scripts/install.sh` (branch archive fallback), `scripts/enable-in-project.sh`, or `scripts/package-bundle.sh` attempts to stage or deploy the `Runtime Plugin Bundle`
- THEN the script MUST abort immediately with a non-zero exit code rather than silently skipping the missing asset or emitting a non-fatal warning
- AND the script MUST write an actionable diagnostic message to `stderr` identifying the missing source asset or unwritable target path without leaving a false-green completion banner

#### Scenario: [EDGE-PARITY-01] Preservation of default global symlink mode and idempotent copy-mode overwrite with stale bytecode purging
- GIVEN an existing installation (either a legacy symlink or a prior physical copy containing stale `__pycache__/old.pyc` files) at the target plugin path
- WHEN `install.sh` is invoked without mode flags (defaulting to `--global` and `--symlink`) or re-invoked with `--copy`
- THEN default invocation MUST replace the target with a symbolic link to `SOURCE_DIR` without copying or mutating source files
- AND `--copy` invocation MUST cleanly replace the prior symlink or directory with a fresh 11-asset physical bundle free of stale `*.pyc` artifacts

#### Scenario: [PARITY-03] All four distribution channels bundle executable scripts/agy-matt and bytecode-free scripts/agy_matt package
- GIVEN a source plugin workspace containing `scripts/agy-matt`, `scripts/agy_matt/*.py`, and `__pycache__/*.pyc` artifacts inside both `scripts/agy_matt/__pycache__/` and `scripts/internal/__pycache__/`
- WHEN deployed via `install.sh --copy --project <target>`, `scripts/enable-in-project.sh <target> --path <source>`, `scripts/package-bundle.sh --output-dir <dist>`, or `scripts/install.sh` branch archive fallback
- THEN every deployed bundle or archive MUST contain executable `scripts/agy-matt` (`+x`) and all `scripts/agy_matt/*.py` modules under `scripts/`
- AND zero `__pycache__/` directories or `*.pyc` files MUST exist anywhere inside `scripts/agy_matt/` or `scripts/internal/` in the deployed target

#### Scenario: [ERR-PARITY-03] Mechanical integrity gate rejects missing or non-executable scripts/agy-matt or missing scripts/agy_matt package
- GIVEN a plugin repository checkout where `scripts/agy-matt` is missing or lacks executable permission bits (`chmod -x`), or `scripts/agy_matt/__init__.py` is absent
- WHEN `ManifestValidator.validate_installer_asset_parity()` (invoked via `./scripts/verify-plugin-integrity.sh`) evaluates the workspace
- THEN validation MUST fail with exit code `1` and emit a `ValidationError` pinpointing the missing or non-executable `scripts/agy-matt` CLI entrypoint or missing `scripts/agy_matt/` runtime package

#### Scenario: [EDGE-PARITY-02] Idempotent bundle upgrade replaces stale scripts/agy_matt modules and preserves executable CLI permissions
- GIVEN a consumer project previously installed with a bundle containing an obsolete file `.agents/plugins/agy-matt/scripts/agy_matt/obsolete_module.py` and leftover `__pycache__/` artifacts
- WHEN `scripts/enable-in-project.sh <target> --copy` or `scripts/install.sh <target>` re-installs the updated bundle
- THEN the upgraded bundle MUST remove `obsolete_module.py` and all bytecode caches completely while preserving executable (`+x`) permissions on `.agents/plugins/agy-matt/scripts/agy-matt`

### Requirement: Dual-Compatibility Plugin Manifest and Zero-Dependency Icon Validation
`plugin.json` MUST implement the **Dual-Compatibility Plugin Manifest** contract by declaring `"logo": "./icon.png"` (for native Google Antigravity Customizations UI rendering) alongside `"icon": "./icon.png"` and `"hooks": "./hooks.json"` (for cross-ecosystem manifest schema conformance). A greenfield zero-dependency Python 3 stdlib module `scripts/internal/generate_icon.py` (using `zlib` and `struct`, routed for vertical slice scaffolding via public function `generate_icon(output_path: Path | str) -> Path` and CLI entrypoint) MUST deterministically synthesize `/srv/agy-workspaces/booster/agy-matt/icon.png` as a `256x256` 8-bit RGBA PNG (`< 15360` bytes) featuring an approximately 10% transparent outer safe-zone margin. `PERMITTED_MANIFEST_KEYS` and `ManifestValidator.validate_manifest()` in `scripts/internal/verify_integrity.py` MUST whitelist `"logo"`, `"icon"`, and `"hooks"`, enforce non-empty string types and relative workspace path confinement without `..` traversal, verify physical file existence and `"logo"`/`"icon"` parity, validate that PNG payloads contain at least `26` header bytes starting with the 8-byte PNG signature (`\x89PNG\r\n\x1a\n`) followed by an `IHDR` chunk declaring `256x256` dimensions, bit depth `8`, and RGBA color type `6` with total file size `< 15360` bytes, and validate that `"hooks"` resolves to a valid JSON object hook configuration file.

#### Scenario: [MANIFEST-01] Dual-compatibility manifest validation for logo, icon, and hooks declarations
- GIVEN `plugin.json` at the workspace root declaring `"logo": "./icon.png"`, `"icon": "./icon.png"`, and `"hooks": "./hooks.json"`, with valid `./icon.png` and `./hooks.json` files present on disk
- WHEN `ManifestValidator.validate_manifest()` in `scripts/internal/verify_integrity.py` (or `./scripts/verify-plugin-integrity.sh`) evaluates `plugin.json`
- THEN `"logo"`, `"icon"`, and `"hooks"` MUST be accepted as permitted top-level manifest keys in `PERMITTED_MANIFEST_KEYS`
- AND `validate_manifest()` MUST confirm both `"logo"` and `"icon"` resolve identically within the plugin root to a valid `256x256` 8-bit RGBA PNG (`< 15360` bytes) and `"hooks"` resolves to a valid JSON object file containing lifecycle hook definitions, returning zero validation errors

#### Scenario: [MANIFEST-02] Deterministic zero-dependency 256x256 RGBA PNG generation with transparent safe-zone margin
- GIVEN the greenfield public module `scripts/internal/generate_icon.py` using exclusively Python 3 standard library modules (`zlib`, `struct`, `pathlib`, `argparse`)
- WHEN `generate_icon()` or `python3 scripts/internal/generate_icon.py` executes to generate `icon.png`
- THEN the generated `icon.png` file MUST start with the 8-byte PNG signature `\x89PNG\r\n\x1a\n`, declare `IHDR` dimensions `256x256` with bit depth `8` and RGBA color type `6`, and measure strictly less than `15360` bytes (`15 KB`)
- AND pixels within the outer ~10% safe-zone border margin MUST have alpha channel `0` (fully transparent) while interior badge pixels contain non-transparent visual branding

#### Scenario: [ERR-MANIFEST-01] Boundary rejection of path traversal, type mismatches, truncated PNG buffers, invalid IHDR bit-depth or geometry, logo/icon divergence, or malformed hooks JSON
- GIVEN a `plugin.json` manifest where `"logo"`, `"icon"`, or `"hooks"` is omitted, non-string, contains a parent-directory traversal sequence (`../secret.png`) or absolute path (`/etc/passwd`), diverges between `"logo"` and `"icon"`, points to a missing target, points to a non-PNG or truncated PNG payload (`< 26` bytes before `IHDR` bit-depth/color-type fields), declares non-`IHDR` initial chunk, `IHDR` dimensions other than `256x256`, bit depth other than `8`, color type other than `6` (RGBA), file size `>= 15360` bytes, or malformed/non-object JSON in `"hooks"`
- WHEN `ManifestValidator.validate_manifest()` inspects the manifest
- THEN `validate_manifest()` MUST safely reject the manifest without unhandled `struct.error` or `IndexError` exceptions and return explicit `ValidationError` entries pinpointing the exact schema, confinement, binary `IHDR`, size, parity, or hooks JSON violation

#### Scenario: [ERR-MANIFEST-02] Filesystem write permission or unreadable manifest IO failure handling during icon generation and manifest validation
- GIVEN a read-only output directory or locked target path when invoking `scripts/internal/generate_icon.py`, or an unreadable `plugin.json`, `icon.png`, or `hooks.json` file with revoked read permissions during `ManifestValidator.validate_manifest()`
- WHEN icon generation or manifest validation executes
- THEN `generate_icon.py` MUST fail cleanly with a non-zero exit code and emit an actionable `OSError` / permission diagnostic to `stderr` without leaving partial or truncated temporary PNG files behind
- AND `ManifestValidator.validate_manifest()` MUST catch the `OSError` and return a structured `FILE_READ_ERROR` `ValidationError` rather than raising an unhandled traceback

#### Scenario: [EDGE-MANIFEST-01] Deterministic byte-identical idempotent regeneration of icon.png across repeated invocations
- GIVEN an existing `icon.png` generated at `/srv/agy-workspaces/booster/agy-matt/icon.png`
- WHEN `python3 scripts/internal/generate_icon.py` is executed multiple times sequentially against the same output path
- THEN every invocation MUST produce a byte-for-byte identical SHA-256 digest with zero timestamp or non-deterministic header jitter, leaving `git status --porcelain` completely clean on repeat runs

### Requirement: Polyglot Subagent Verification Invariant
Core implementation, diagnostic, and review subagent prompts (`agents/spec-implementer.md` at lines 32, 65, 70, and 85; `agents/bug-diagnoser.md` at line 111; and `agents/code-reviewer.md` at lines 32 and 75) MUST enforce the **Polyglot Verification Invariant** across all six compiler/test instruction sites in place of hardcoded TypeScript-only `tsc --noEmit` and `npm` mandates: subagents MUST execute the active ticket's explicit `Verification:` command contract first, falling back to the repository's 4-tier verification cascade (`./scripts/verify-build.sh`, `./scripts/verify-plugin-integrity.sh`, `.agents/matt-gate.json` / `CONSTRAINTS.md`, or detected ecosystem toolchains such as `tsc --noEmit`, `python3 -m mypy`, `python3 -m unittest` / `pytest`, `cargo check`, `go vet`), while strictly prohibiting blind type-suppression directives across languages (`any`, `@ts-ignore`, `@ts-expect-error` without justification, `@ts-nocheck`, bare `# type: ignore` without specific bracketed error codes, and blind `#[allow(...)]` / `//nolint` suppressions) and preserving existing `[HYG-01]` targeted test runner flags (`-t` / `--bail 1`, `-k` / `-f`), `[IMPR-01]` / `[IMPR-02]` Active Improvement Worker markers, and `[TYPE-01]` static typechecking rigor. `ManifestValidator` in `scripts/internal/verify_integrity.py` MUST mechanically audit all three subagent definitions to prevent regressions back to hardcoded TypeScript-only compiler mandates.

#### Scenario: [POLY-01] Ticket-first dynamic verification contract and cross-language type-suppression ban across all six subagent prompt sites
- GIVEN the bundled subagent definitions `agents/spec-implementer.md`, `agents/bug-diagnoser.md`, and `agents/code-reviewer.md`
- WHEN `./scripts/verify-plugin-integrity.sh` (via `ManifestValidator` in `scripts/internal/verify_integrity.py`) audits subagent operational invariants, hierarchical context hygiene (`[HYG-01]`), and Active Improvement Worker mode (`[IMPR-01]`, `[IMPR-02]`)
- THEN all six verification instruction sites across the three subagent prompts MUST prioritize the active ticket's `Verification:` command contract first with fallback to the 4-tier polyglot verification cascade (`./scripts/verify-build.sh`, `./scripts/verify-plugin-integrity.sh`, `tsc --noEmit`, `python3 -m mypy`, `cargo check`, `go vet`)
- AND `spec-implementer.md` and `code-reviewer.md` MUST explicitly prohibit cross-language blind type-suppression escape hatches (`any`, `@ts-ignore`, `@ts-nocheck`, bare `# type: ignore` without bracketed error code, blind `#[allow(...)]` / `//nolint`) while preserving `[HYG-01]` targeted runner flags (`-t` and `--bail 1`) and `[IMPR-01]` / `[IMPR-02]` invariants

#### Scenario: [ERR-POLY-01] Mechanical integrity gate rejection of hardcoded TypeScript-only compiler mandates in subagent prompts
- GIVEN a modified `agents/spec-implementer.md`, `agents/bug-diagnoser.md`, or `agents/code-reviewer.md` that reverts any verification mandate to an unconditional TypeScript-only compiler command (such as `Always ensure tsc --noEmit passes with 0 errors` or `Run tsc --noEmit to verify zero type regressions` without ticket-first / polyglot verification cascade guidance) or omits polyglot verification cascade references
- WHEN `ManifestValidator` in `scripts/internal/verify_integrity.py` executes against the repository root
- THEN the integrity check MUST fail with exit code `1` and emit an explicit `ValidationError` identifying the offending subagent file and the violated `Polyglot Verification Invariant`

#### Scenario: [EDGE-POLY-01] Polyglot cascade adaptation across pure Python/Bash plugin workspaces and TypeScript workspaces under TYPE-01
- GIVEN either a pure Python 3 stdlib and Bash plugin workspace (such as `agy-matt`, lacking `package.json` and `tsconfig.json`) or a TypeScript workspace containing `tsconfig.json`
- WHEN a subagent or `scripts/adaptive-gate.sh` (`scripts/internal/adaptive_gate.py`) resolves the verification gate for an active ticket
- THEN in the Python/Bash workspace, the cascade MUST resolve cleanly to the ticket's `Verification:` command or Tier 1 repository verification entrypoint (`./scripts/verify-plugin-integrity.sh` / `python3 -m unittest`) without failing on missing `npm` or `tsc` binaries, whereas in the TypeScript workspace `tsc --noEmit` MUST remain strictly enforced per `[TYPE-01]`

### Requirement: Subagent Orchestration Modularization and Include Architecture
The orchestration subsystem in `rules/` MUST modularize the monolithic `rules/subagent-orchestration.md` into thematic, single-responsibility trigger rule documents under `rules/orchestration/` (`trigger-a-spec-and-implementation.md`, `trigger-b-code-review.md`, `trigger-c-bug-diagnosis.md`, `trigger-d-f-research-and-spikes.md`, `trigger-e-design-swarm.md`, and `trigger-g-h-triage-and-security.md`), maintaining `rules/subagent-orchestration.md` as the canonical master entrypoint composing them via Antigravity native include directives (`@[trigger-label](orchestration/<trigger-file>.md)`). The composed rules architecture and all individual and expanded include trees MUST comply with the mechanical size ceiling of `<= 20,000` bytes (`MAX_EXPANDED_RULE_BYTES`), while `ManifestValidator.validate_rules()` and `ManifestValidator.validate_rule_size_limit()` in `scripts/internal/verify_integrity.py` enforce referential integrity and size bounds across all orchestration modules.

#### Scenario: [ORCH-MOD-01] Modular decomposition into rules/orchestration/ and composition via native include directives
- GIVEN the monolithic orchestration rule `rules/subagent-orchestration.md` containing Triggers A through H
- WHEN the orchestration subsystem is refactored into modular subagent rules under `rules/orchestration/`
- THEN `rules/subagent-orchestration.md` MUST retain canonical preamble contracts (Anti-Monolithic Invariant, 6-field Structured Subagent Brief contract, and context hygiene rules) and compose the modular triggers via native Antigravity include directives (`@[trigger-a](orchestration/trigger-a-spec-and-implementation.md)`, `@[trigger-b](orchestration/trigger-b-code-review.md)`, `@[trigger-c](orchestration/trigger-c-bug-diagnosis.md)`, `@[trigger-d-f](orchestration/trigger-d-f-research-and-spikes.md)`, `@[trigger-e](orchestration/trigger-e-design-swarm.md)`, `@[trigger-g-h](orchestration/trigger-g-h-triage-and-security.md)`)
- AND each decomposed trigger module in `rules/orchestration/` MUST be a self-contained, valid Markdown rule preserving all behavioral constraints, sub-trigger invariants, and subagent mappings

#### Scenario: [ERR-ORCH-MOD-01] Missing or malformed trigger include target error rejection
- GIVEN `rules/subagent-orchestration.md` containing an include directive `@\[label\](target)` pointing to a non-existent file or malformed path (such as `orchestration/missing-trigger.md`)
- WHEN `ManifestValidator.validate_rules()` or `ManifestValidator.validate_rule_size_limit()` in `scripts/internal/verify_integrity.py` (via `./scripts/verify-plugin-integrity.sh`) validates rules architecture
- THEN the validator MUST detect the broken include target and emit an explicit `ValidationError` with code `RULE_INCLUDE_TARGET_NOT_FOUND`
- AND the validation process MUST fail with a non-zero exit code (`1`) identifying the referencing file, label, and missing target path

#### Scenario: [EDGE-ORCH-MOD-01] Composed rule size ceiling boundary compliance under 20,000 bytes
- GIVEN the Master Composer `rules/AGENTS.md` and all included modular rules including `rules/subagent-orchestration.md` and its decomposed modules in `rules/orchestration/`
- WHEN `ManifestValidator.validate_rule_size_limit()` recursively expands all `@\[label\](path)` directives across the rules tree
- THEN each recursively expanded top-level rule document MUST measure strictly less than or equal to `20,000` UTF-8 bytes (`MAX_EXPANDED_RULE_BYTES`)
- AND any expanded document exceeding `20,000` bytes MUST be rejected with a `RULE_SIZE_LIMIT_EXCEEDED` `ValidationError` detailing the exact byte count and overflow amount

#### Scenario: [ERR-ORCH-MOD-02] Circular include recursion and unreadable rule permission failure rejection
- GIVEN modular trigger rule documents in `rules/orchestration/` containing a circular include directive (such as `trigger-a-spec-and-implementation.md` referencing `../subagent-orchestration.md` or a cyclic dependency between trigger files) or an unreadable rule file due to filesystem permission failure
- WHEN `ManifestValidator.validate_rule_size_limit()` recursively expands the include graph during integrity verification
- THEN the validator MUST detect the circular reference or unreadable rule file and emit an explicit `ValidationError` with code `RULE_CIRCULAR_INCLUDE` or `FILE_READ_ERROR`
- AND the validation process MUST fail with a non-zero exit code (`1`) identifying the offending file and circular cycle path, preventing unbounded recursion and silent truncation

### Requirement: Progressive Disclosure Ceiling for Primary Skills
The primary engineering skill runbooks (`skills/implement/SKILL.md` and `skills/diagnosing-bugs/SKILL.md`) MUST enforce the **Progressive Disclosure Ceiling** by maintaining concise core operational guidance strictly below or equal to `250` lines, offloading high-volume error recovery cascades, fallback matrices, probe registries, and diagnostic catalogs into dedicated reference documents under `skills/<skill>/references/` (`skills/implement/references/error-handling-and-recovery.md` and `skills/diagnosing-bugs/references/probe-catalogue-and-falsification.md`), connected via verified relative markdown links while preserving core execution step sequences, milestone notifications, and double-verification gates.

#### Scenario: [PROG-DISC-01] Soft ceiling <= 250 lines for primary skills with extraction to references
- GIVEN the primary skill runbooks `skills/implement/SKILL.md` and `skills/diagnosing-bugs/SKILL.md` exceeding 400 lines
- WHEN the progressive disclosure refactoring is applied to both skills
- THEN `skills/implement/SKILL.md` and `skills/diagnosing-bugs/SKILL.md` MUST measure strictly less than or equal to `250` physical lines each
- AND complex error recovery flows, retry matrices, and fallback procedures from `skills/implement/SKILL.md` MUST be extracted into `skills/implement/references/error-handling-and-recovery.md`
- AND probe registries, diagnostic tool hierarchies, and falsifiable prediction templates from `skills/diagnosing-bugs/SKILL.md` MUST be extracted into `skills/diagnosing-bugs/references/probe-catalogue-and-falsification.md`
- AND both `SKILL.md` files MUST maintain explicit relative links pointing to their extracted reference documents

#### Scenario: [ERR-PROG-DISC-01] Broken relative reference link or missing extracted reference file rejection
- GIVEN a primary skill (`skills/implement/SKILL.md` or `skills/diagnosing-bugs/SKILL.md`) containing a relative reference link to a missing or misnamed file in `references/` (e.g., `[Error Recovery](references/missing-file.md)`)
- WHEN internal link verification runs (via `./scripts/verify-plugin-integrity.sh` or `ManifestValidator.validate_all()`)
- THEN the integrity validator MUST flag the dead link with an explicit `ValidationError` or link integrity error
- AND the validation process MUST fail with a non-zero exit code (`1`) identifying the source markdown file, anchor text, and unresolvable target path

#### Scenario: [EDGE-PROG-DISC-01] Runbook sequence and milestone contract preservation across progressive disclosure
- GIVEN `skills/implement/SKILL.md` and `skills/diagnosing-bugs/SKILL.md` after line extraction under the 250-line ceiling
- WHEN a developer or agent inspects the core execution flow within either `SKILL.md`
- THEN `skills/implement/SKILL.md` MUST retain all 5 sequential steps (Step 1 Ingestion, Step 2 Builder Dispatch, Step 3 Review Gate, Step 4 Double-Verification Gate, Step 5 Completion Artifact & Branch Commit), Milestone 1-3 notifications, and the `--direct` escape hatch
- AND `skills/diagnosing-bugs/SKILL.md` MUST retain the 3-stage ephemeral swarm runbook (Step 1 Coordinator Persona, Step 2 Isolator Worker, Step 3 Falsification Worker, Step 4 Fix Worker, Step 5 Double-Verification Gate) and the `--diagnose-only` and `--direct` execution scopes
- AND zero operational milestones, verification criteria, or lifecycle gates may be omitted or broken by the extraction

#### Scenario: [ERR-PROG-DISC-02] Primary skill line count ceiling overflow and YAML frontmatter validation failure
- GIVEN a primary skill runbook (`skills/implement/SKILL.md` or `skills/diagnosing-bugs/SKILL.md`) that exceeds the `250` physical line count ceiling (e.g. 251+ lines) or contains malformed YAML frontmatter (such as missing required `name` or `description` attributes)
- WHEN `./scripts/verify-plugin-integrity.sh` or `ManifestValidator.validate_skill()` validates skill runbooks
- THEN the validation gate MUST reject the skill runbook with an explicit `ValidationError` (such as `SKILL_LINE_COUNT_EXCEEDED` or `SKILL_FRONTMATTER_INVALID`) detailing the line count overflow or YAML syntax violation
- AND the verification process MUST fail with a non-zero exit code (`1`), preventing regression into monolithic runbook sprawl

#### Scenario: [EDGE-PROG-DISC-02] Bidirectional reference navigation and anchor collision avoidance
- GIVEN extracted reference documents `skills/implement/references/error-handling-and-recovery.md` and `skills/diagnosing-bugs/references/probe-catalogue-and-falsification.md`
- WHEN an agent or developer navigates between the primary `SKILL.md` runbook and its extracted reference documents
- THEN each extracted reference document MUST include a verified backlink navigating back to its canonical parent `SKILL.md` runbook
- AND all heading anchors across both parent `SKILL.md` and reference documents MUST be collision-free, ensuring unambiguous intra-skill referencing and idempotent navigation without cyclical dead ends

### Requirement: Skill Self-Containment and Local Resource Harmonization
All domain-specific template assets (`templates/codemod/` and `templates/scenario/`) MUST be relocated from the root `templates/` directory into their canonical skill resource directories (`skills/codemod/resources/` and `skills/scenario/resources/`) upholding **Skill Self-Containment**, all relative asset and documentation references across skill runbooks and tests MUST be updated to point to the canonical local resource locations, and `ManifestValidator.validate_templates()` in `scripts/internal/verify_integrity.py` MUST discover and validate template assets with syntactic, non-empty, and schema parity across both repository root `templates/` and local `skills/<skill>/resources/`.

#### Scenario: [SELF-CONT-01] Skill template relocation to local resources directories and link updates
- GIVEN domain templates `templates/codemod/native-ts-transformer.ts`, `templates/codemod/ts-morph-transformer.ts`, and `templates/scenario/factory-template.ts` located in the root `templates/` directory
- WHEN the template assets are harmonized under Skill Self-Containment
- THEN `templates/codemod/` MUST be relocated to `skills/codemod/resources/` and `templates/scenario/` MUST be relocated to `skills/scenario/resources/`
- AND all references and relative links in `skills/codemod/SKILL.md` and `skills/scenario/SKILL.md` MUST be updated to reference their local `resources/` directories without referencing root `templates/codemod/` or `templates/scenario/`
- AND root `templates/` MUST no longer contain `codemod/` or `scenario/` subdirectories

#### Scenario: [ERR-SELF-CONT-01] Stale template path reference or malformed template syntax rejection
- GIVEN a skill runbook, test file, or script containing a stale relative link to `../../templates/codemod/` or `../../templates/scenario/`, or a relocated template file containing empty contents or invalid TypeScript/JSON syntax
- WHEN `./scripts/verify-plugin-integrity.sh` (via `ManifestValidator`) validates template syntax, asset presence, and link integrity
- THEN `ManifestValidator` MUST detect the stale path or invalid template syntax and emit an actionable `ValidationError` (such as `DEAD_LINK_ERROR` or `TEMPLATE_EMPTY`)
- AND the verification process MUST exit with code `1` pinpointing the exact offending file path and invalid reference

#### Scenario: [EDGE-SELF-CONT-01] ManifestValidator template discovery parity across root and local skill resources
- GIVEN template assets distributed across both repository root `templates/` (e.g. `report-template.html`, `prototype-switcher.html`, `report-tokens.css`, `matt-gate.json`) and local skill resource directories (`skills/codemod/resources/*.ts`, `skills/scenario/resources/*.ts`, `skills/to-tickets/resources/*.md`)
- WHEN `ManifestValidator.validate_templates()` in `scripts/internal/verify_integrity.py` executes during plugin integrity validation or bundle packaging (`scripts/package-bundle.sh`)
- THEN `validate_templates()` MUST validate template assets discovered across root `templates/` and all `skills/*/resources/` subdirectories with full parity
- AND all relocated TypeScript transformer and factory templates in `skills/codemod/resources/` and `skills/scenario/resources/` MUST pass non-empty asset validation, returning zero false-positive errors on clean repositories

#### Scenario: [ERR-SELF-CONT-02] Duplicate template asset collision and deprecated root path residue rejection
- GIVEN a state where template files reside concurrently in both root `templates/` (e.g. residual `templates/codemod/` or `templates/scenario/` files) and local skill resources (`skills/codemod/resources/` or `skills/scenario/resources/`)
- WHEN `ManifestValidator.validate_templates()` audits template asset distribution across the repository
- THEN the validator MUST detect the duplicate asset paths and emit an explicit `ValidationError` (such as `DUPLICATE_TEMPLATE_ASSET` or `DEPRECATED_TEMPLATE_PATH`) requiring complete pruning of deprecated root subdirectories
- AND relocation routines MUST be strictly idempotent, guaranteeing that repeated execution leaves clean single-source local resources without asset corruption

#### Scenario: [EDGE-SELF-CONT-02] TypeScript AST and factory template execution integrity in local resources
- GIVEN relocated template assets `skills/codemod/resources/native-ts-transformer.ts`, `skills/codemod/resources/ts-morph-transformer.ts`, and `skills/scenario/resources/factory-template.ts`
- WHEN the template files are parsed and typechecked by `ManifestValidator.validate_templates()` and TypeScript compiler checks
- THEN each relocated TypeScript template MUST contain zero double-casting assertions (`as unknown as TargetType`), zero unchecked `any` annotations, and valid TypeScript syntax
- AND the templates MUST remain fully executable by their respective parent skills (`skills/codemod` and `skills/scenario`) using updated relative resource paths

### Requirement: Command Center Prompt Exclusivity and Worker Phase Ban
The Command Center session MUST retain exclusive authority over DAG frontier calculation, Git diff attack surface assessment, and execution starter brief synthesis for all downstream phases (`/implement`, `/code-review`, `/security-audit`, `/pr`, `/retro`), and fresh worker sessions (`/implement`) as well as evaluation sessions (`/code-review`, `/security-audit`, `/pr`) SHALL be strictly prohibited from generating downstream phase starter prompts, predicting next-frontier tickets, or calculating subsequent phase routing.

#### Scenario: [EXCL-01] Command Center exclusive emission of downstream phase briefs
- GIVEN an active development workflow in the Command Center session with an unresolved DAG or completed implementation phase
- WHEN the Command Center evaluates the active frontier or verifies DAG completion
- THEN the Command Center MUST generate the authoritative, copy-pasteable execution brief for the target phase
- AND the Command Center MUST retain exclusive ownership of phase routing decisions

#### Scenario: [EXCL-02] Worker session downstream command suppression on ticket resolution
- GIVEN a fresh worker session (`/implement <ticket>`) that has passed the Double-Verification Gate and created a verified slice commit
- WHEN the worker session concludes execution
- THEN the worker MUST emit an ultra-lean status confirmation containing task identity, commit SHA, and report path
- AND the worker MUST instruct the operator to return to the Command Center to report completion
- AND the worker MUST NOT output `/implement <next-ticket>`, `/code-review`, or any subsequent phase commands
- AND the worker MUST conclude immediately under Recommend-and-Stop

#### Scenario: [ERR-EXCL-01] Premature phase hopping rejection when worker attempts downstream frontier calculation
- GIVEN a worker session executing an assigned ticket in an active feature workflow
- WHEN the worker agent attempts to inspect peer ticket dependencies or draft downstream starter prompts for unassigned tickets
- THEN the worker agent execution policy MUST block downstream prompt generation as a boundary violation
- AND the agent MUST suppress all speculative downstream commands from chat output
- AND the agent MUST enforce single-ticket scope by restricting its completion output exclusively to local ticket resolution

#### Scenario: [ERR-EXCL-02] Direct execution block when operator invokes uncoordinated downstream phase without CC starter brief
- GIVEN an operator attempting to invoke `/security-audit` or `/pr` in a fresh session tab without prior phase completion recorded in the task graph
- WHEN the evaluation skill inspects on-disk state (`task-graph.md` and prerequisite phase artifacts)
- THEN the evaluation skill MUST detect the absence of prerequisite phase clearance
- AND the evaluation skill MUST halt execution with an actionable diagnostic notice directing the operator to return to Command Center to obtain a contextual evaluation brief

#### Scenario: [ERR-EXCL-03] Worker rejection of concurrently claimed or already resolved ticket
- GIVEN a worker session invoked with `/implement <ticket>` for a ticket whose frontmatter status is already `in-progress` (claimed by another session) or `resolved`
- WHEN the worker inspects the ticket file and session state on disk
- THEN the worker MUST reject execution with a concurrency advisory
- AND the worker MUST NOT proceed with code modifications or test generation
- AND the worker MUST direct the operator to return to the Command Center to refresh the active frontier

#### Scenario: [EDGE-EXCL-01] Final DAG ticket resolution worker completion without downstream phase recommendation
- GIVEN a fresh worker session executing the final remaining ticket in a task graph DAG where all peer tickets are resolved
- WHEN the worker passes verification, commits code, and completes local resolution
- THEN the worker MUST emit its ultra-lean status confirmation directing the operator to report final completion (`"semua tiket selesai"`) to CC
- AND the worker MUST NOT synthesize `/code-review` briefs or initiate review workflows within the worker tab

### Requirement: Evaluation In-Session Remediation Window and Sealing Protocol
Evaluation sessions (`/code-review` and `/security-audit`) MUST support an active in-session remediation window (`--fix`) if and only if blocking findings or vulnerabilities are detected (`verdict: FAIL`), and MUST immediately seal the remediation window upon achieving `verdict: PASS`, strictly barring phase progression into `/security-audit`, `/pr`, or `/retro` and directing the operator back to Command Center.

#### Scenario: [REMED-01] In-session remediation window activation on FAIL verdict
- GIVEN a fresh evaluation session (`/code-review` or `/security-audit`) that detects blocking findings (`verdict: FAIL`)
- WHEN the evaluation report is generated
- THEN the agent MUST advise the operator to invoke in-session auto-remediation (`/code-review --fix` or `/security-audit --fix`) within the same session tab
- AND the session MUST remain within the remediation loop until clean verification is attained or the circuit breaker triggers

#### Scenario: [REMED-02] Immediate remediation window sealing and return directive on PASS verdict
- GIVEN an evaluation session that has achieved a clean `verdict: PASS` either initially or following `--fix` remediation
- WHEN the agent renders the completion summary
- THEN the evaluation remediation window MUST immediately seal
- AND the agent MUST output a concise 2-line confirmation displaying the phase verdict and report path
- AND the agent MUST explicitly direct the operator to return to the Command Center to report the `PASS` result
- AND the agent MUST NOT evaluate subsequent attack surfaces or emit commands for `/security-audit`, `/pr`, or `/retro`
- AND the agent MUST conclude immediately with Recommend-and-Stop

#### Scenario: [ERR-REMED-01] Rejection of premature phase hopping from sealed review session to security audit or PR
- GIVEN an evaluation session in `/code-review` that has reached `verdict: PASS`
- WHEN the session runbook reaches completion step 6, item 4 (Lean Delivery Handoff & Recommend-and-Stop)
- THEN the agent MUST NOT output execution handoff commands advancing to `/security-audit` or `/pr`
- AND any attempt to autonomously evaluate Domain A/B attack surfaces or draft PR descriptions in the review tab MUST be rejected
- AND the session MUST restrict its chat output to the Command Center return instruction

#### Scenario: [ERR-REMED-02] Circuit breaker escalation upon persistent remediation failure
- GIVEN an evaluation session attempting automated remediation via `--fix`
- WHEN remediation findings persist after two successive remediation cycles (`fixLoopCount >= 2`)
- THEN the session MUST immediately trip the remediation circuit breaker
- AND the session MUST halt automated fixes and record status as `⚠️ escalated-to-human` in `task-graph.md`
- AND the session MUST direct the operator to return to Command Center for manual architectural intervention

#### Scenario: [ERR-REMED-03] Remediation loop Git lock or IO failure handling during atomic commit
- GIVEN an evaluation session executing `--fix` remediation that has successfully applied code patches and passed tests
- WHEN the coordinator attempts to create the remediation commit (`git commit -m "fix(...)"`) and encounters an active `.git/index.lock` or filesystem IO failure
- THEN the coordinator MUST NOT force or corrupt the repository state
- AND the session MUST catch the git/IO error, log `REMEDIATION_COMMIT_FAILED`, and avoid marking the phase as `PASS`
- AND the session MUST direct the operator to resolve the Git lock or IO condition manually in the workspace

#### Scenario: [EDGE-REMED-01] Clean initial evaluation bypassing remediation loop directly to sealed state
- GIVEN a fresh evaluation session where the staged diff produces zero findings on its initial audit (`verdict: PASS`)
- WHEN the evaluation phase completes
- THEN the agent MUST bypass the remediation loop completely
- AND the remediation window MUST be marked as sealed without executing `--fix`
- AND the agent MUST emit the conspicuous STOP TURN banner and direct the operator to return to Command Center

### Requirement: Sanitized CLI Output and Conspicuous STOP TURN Directives
The CLI phase reporting and ticket resolution utilities (`scripts/report-phase.sh` / `scripts/internal/report_phase.py` and `scripts/resolve-ticket.sh` / `scripts/internal/resolve_ticket.py`) MUST sanitize terminal stdout presented to worker sessions by suppressing downstream `/implement` commands or evaluation starter briefs, emitting conspicuous STOP TURN banners directing return to the Command Center and enforcing immediate Recommend-and-Stop.

#### Scenario: [SNTZ-01] Single-ticket resolver stdout sanitization without downstream starter brief bleed
- GIVEN a worker session executing `./scripts/resolve-ticket.sh <id> <sha>` in single-ticket mode
- WHEN `resolve_ticket_atomic` completes atomic status synchronization on disk
- THEN the CLI output MUST display the ticket resolution confirmation and commit SHA
- AND the CLI output MUST emit an explicit directive advising the operator to report completion back to Command Center
- AND the CLI output MUST NOT print `/implement <next-ticket>` commands or `/code-review` starter briefs to stdout

#### Scenario: [SNTZ-02] Conspicuous STOP TURN banner emission in phase reporting CLI
- GIVEN an evaluation session executing `./scripts/report-phase.sh <phase> <verdict>`
- WHEN `report_phase_atomic` formats the terminal completion response
- THEN the CLI output MUST render a conspicuous `🛑 STOP TURN` banner
- AND the banner MUST state: `🛑 STOP TURN: Phase evaluation complete.`
- AND the banner MUST state: `Verdict: <PASS/FAIL>`
- AND the banner MUST state: `Return to the Command Center (CC) session to report this result.`
- AND the banner MUST state: `Do NOT generate prompts or commands for the next phase in this tab.`
- AND the banner MUST state: `Conclude your turn immediately with Recommend-and-Stop.`

#### Scenario: [ERR-SNTZ-01] CLI output contamination prevention when resolve-ticket encounters missing next frontier
- GIVEN `resolve-ticket.sh` executed in a workspace where downstream ticket files are missing, unparseable, or disconnected from the DAG
- WHEN the resolution script synchronizes on-disk state
- THEN the script MUST NOT emit fallback speculative prompts or malformed Markdown fences to stdout
- AND the script MUST restrict terminal output to the confirmed ticket status and Command Center return instruction
- AND the script MUST exit cleanly with code 0 without polluting the worker context window

#### Scenario: [ERR-SNTZ-02] Handling terminal stdout truncation or corrupted phase reporting arguments
- GIVEN `report-phase.sh` invoked with invalid phase identifiers or corrupted verdict arguments
- WHEN the CLI parses input parameters
- THEN the CLI MUST reject invalid parameters with an actionable usage error on stderr
- AND the CLI MUST NOT emit a partial or misleading `🛑 STOP TURN` banner
- AND the CLI MUST exit with a non-zero code to prevent false green signaling

#### Scenario: [EDGE-SNTZ-01] Batch reconciliation CLI output in Command Center preserving full frontier visibility
- GIVEN the Command Center executing `./scripts/resolve-ticket.sh --reconcile` or `--batch`
- WHEN the CLI executes in Command Center mode (`emit_briefs=True`)
- THEN the CLI MUST output full active frontier briefs for the Command Center session
- AND the CLI sanitization suppression MUST apply strictly to single-ticket worker resolution mode

#### Scenario: [EDGE-SNTZ-02] Idempotent ticket resolution stdout sanitization in single-ticket mode
- GIVEN a worker session re-executing `./scripts/resolve-ticket.sh <id> <sha>` for an already resolved ticket with the same commit SHA
- WHEN `resolve_ticket_atomic` detects idempotent execution
- THEN the CLI output MUST emit the idempotent notice confirming the ticket is already resolved
- AND the CLI output MUST direct the operator to report completion to the Command Center
- AND the CLI output MUST suppress downstream `/implement` commands and evaluation starter briefs from stdout just as in initial resolution

### Requirement: Bifurcated Recommend-and-Stop Protocol
The system behavior guardrails and agent orchestration rules (`rules/gemini-behavior-guardrails.md` and `rules/AGENTS.md`) MUST bifurcate the definition of `Recommend-and-Stop` by session type, mandating downstream prompt emission exclusively in Command Center sessions while strictly confining worker and evaluation sessions to local confirmation and operator return directives.

#### Scenario: [BIFUR-01] Command Center Recommend-and-Stop presenting active frontier prompts
- GIVEN a Command Center session completing `/to-tickets`, ticket reconciliation, or DAG evaluation
- WHEN the Command Center concludes its turn
- THEN the agent MUST emit copy-pasteable worker starter briefs for unblocked frontier tickets or contextual evaluation briefs
- AND the agent MUST halt execution immediately under Recommend-and-Stop without executing the generated prompts

#### Scenario: [BIFUR-02] Worker and evaluation session Recommend-and-Stop suppressing downstream phase prompts
- GIVEN a fresh worker session (`/implement`) or evaluation session (`/code-review`, `/security-audit`, `/pr`) completing its assigned task
- WHEN the agent concludes its turn
- THEN the agent MUST output a 2-3 line completion summary with task identity, commit SHA or verdict, and report path
- AND the agent MUST instruct the operator to return to the Command Center
- AND the agent MUST halt execution immediately under Recommend-and-Stop without outputting subsequent phase prompts

#### Scenario: [ERR-BIFUR-01] Behavior guardrail enforcement repealing delivery phase prompt mandate
- GIVEN an evaluation session completing with `verdict: PASS`
- WHEN evaluating against behavioral rules in `rules/gemini-behavior-guardrails.md`
- THEN the rule MUST NOT compel the coordinator to instruct the operator to execute `/pr` in a dedicated clean session
- AND line 44 of `rules/gemini-behavior-guardrails.md` MUST be replaced with the session-scoped termination invariant
- AND any model prompt outputting `/pr` starter instructions from an evaluation tab MUST be flagged as a behavioral invariant violation

#### Scenario: [ERR-BIFUR-02] Worker tab conversational coaxing rejection when operator requests next steps
- GIVEN a worker or evaluation session concluding execution under Recommend-and-Stop
- WHEN the operator enters conversational follow-ups in the worker tab requesting next steps (e.g. "what's next?" or "run next phase")
- THEN the agent MUST NOT draft downstream phase prompts or evaluate next-frontier tickets in the worker tab
- AND the agent MUST enforce the worker termination protocol by directing the operator to return to the Command Center session to obtain the next phase brief

#### Scenario: [EDGE-BIFUR-01] Mixed multi-turn worker session termination hygiene
- GIVEN a worker session that underwent multiple turns during implementation and verification
- WHEN the final verification succeeds and slice commit is created
- THEN the agent MUST NOT synthesize retroactive or predictive summaries of subsequent tickets
- AND the agent MUST conclude the turn strictly with the 2-line status confirmation and Command Center return instruction

#### Scenario: [EDGE-BIFUR-02] Pull request publishing session termination and CC report directive
- GIVEN a delivery session in `/pr` that has published the pull request via `gh pr create` (or direct git push fallback)
- WHEN the session executes post-publish completion
- THEN the agent MUST output the published PR URL and branch name
- AND the agent MUST instruct the operator to return to the Command Center session to report PR publication or proceed with workflow archival
- AND the agent MUST NOT autonomously evaluate or recommend Phase 8 (`/retro`) starter prompts
- AND the agent MUST conclude immediately with Recommend-and-Stop

### Requirement: No-Project Gate Bypass and Plugin Self-Target Guard
The Adaptive Quality Gate (`scripts/internal/adaptive_gate.py`, via `resolve_target_repo()`, `run_adaptive_gate()`, `check_unsignaled_ticket_commits()`, and `main()`) MUST enforce the **No-Project Gate Bypass** and defense-in-depth **Plugin Self-Target Guard** on lifecycle hook invocations (`repo_dir is None`). When `resolve_target_repo(repo_dir=None, payload=...)` evaluates a hook payload without an explicit `repo_dir` (`--root`), it MUST parse `workspacePaths` strictly as a JSON list of non-empty strings (`isinstance(entry, str) and entry.strip()`, rejecting non-string items such as `null` or integers without `str()` coercion) and return `None` if `workspacePaths` is missing, non-list, empty (`[]`), contains no valid non-blank string entry, or points to a non-existent, non-directory, or broken-symlink path—without falling back to `git rev-parse --show-toplevel` or `Path.cwd()`. Furthermore, even when `workspacePaths` is populated without an explicit `--root` override, if either the lexically normalized `os.path.abspath(os.path.expanduser(first_path))` or its `.resolve()`d target resides inside an installed plugin directory (`*/.gemini/config/plugins/*` or `*/.agents/plugins/*` matched by contiguous path segments, or equals `REPO_ROOT` when `REPO_ROOT` itself resides inside an installed plugin directory), `resolve_target_repo()` MUST return `None` and `run_adaptive_gate()` (as well as `check_unsignaled_ticket_commits()`) MUST immediately disarm (`{}` / `{"healed": False, "disarmed": True, ...}`) instead of running `./scripts/verify-plugin-integrity.sh` on the plugin installation itself. Because piped `stdin` (`{"terminationReason": "NO_TOOL_CALL"}`) without `--root` and without `workspacePaths` is identical on the wire to an Antigravity no-project Stop hook payload, `tests/test_adaptive_gate.py::TestAdaptiveGateCLI::test_cli_entrypoint_from_subdirectory` MUST be aligned with this ADR 0052 contract (piped `stdin` without `--root` or `workspacePaths` disarms to `{}` even from a git subdirectory, whereas explicit `--root <repo_root>` or populated `workspacePaths` runs Tier 1–4). Explicit CLI `--root <path>` invocations (including `sys.stdin.isatty()` manual invocations with `--root`), active development directly inside the `agy-matt` source repository (`workspacePaths[0]` outside plugin install roots), and real open project workspaces (`workspacePaths` non-empty outside plugin install roots) MUST continue executing the Tier 1–4 Adaptive Quality Gate normally.

#### Scenario: [GATE-NOPROJ-01] Hook invocation with missing or empty workspacePaths disarms immediately
- GIVEN Antigravity invokes `scripts/adaptive-gate.sh` (`run_adaptive_gate(repo_dir=None, stdin_text=...)`) from an installed plugin directory containing `.git/` and `scripts/verify-plugin-integrity.sh`
- WHEN the `stdin` JSON payload has `"terminationReason": "NO_TOOL_CALL"` and `workspacePaths` is omitted, empty (`[]`), or contains only empty/whitespace entries (`[""]`, `["   "]`)
- THEN `resolve_target_repo()` MUST return `None` and `run_adaptive_gate()` MUST immediately disarm and return `{}`
- AND the gate MUST NOT fall back to `git rev-parse --show-toplevel` or `Path.cwd()` and MUST NOT execute `./scripts/verify-plugin-integrity.sh` or any Tier 1–4 verification command

#### Scenario: [GATE-SELF-01] Defense-in-depth Plugin Self-Target Guard disarms on global and workspace plugin install paths
- GIVEN `run_adaptive_gate()` is invoked with `repo_dir=None` (no CLI `--root` override) and `"terminationReason": "NO_TOOL_CALL"`
- WHEN `workspacePaths[0]` resolves to an installed plugin directory under `*/.gemini/config/plugins/*` (e.g., `/home/user/.gemini/config/plugins/agy-matt`) or `*/.agents/plugins/*` (e.g., `/home/user/.agents/plugins/agy-matt` or `<project>/.agents/plugins/agy-matt`)—whether a physical clone/copy, a symlink pointing to a source repository checkout, or an external symlink whose `.resolve()`d target lies inside a plugin install root or equals `REPO_ROOT` inside a plugin install root
- THEN the Plugin Self-Target Guard MUST return `None` from `resolve_target_repo()` and disarm `run_adaptive_gate()` to `{}`
- AND the gate MUST NOT execute `./scripts/verify-plugin-integrity.sh` or any verification command against the plugin installation bundle

#### Scenario: [GATE-DEV-01] Active source repository development, real project workspaces, and explicit --root CLI invocations execute Tier 1-4 normally
- GIVEN an `agy-matt` source checkout outside plugin install roots (e.g., `/srv/agy-workspaces/booster/agy-matt`, not under `*/.gemini/config/plugins/*` or `*/.agents/plugins/*`) or a consumer project workspace containing Tier 1–3 verification configuration
- WHEN `run_adaptive_gate()` receives `workspacePaths` pointing to `/srv/agy-workspaces/booster/agy-matt` or the project workspace (`repo_dir=None`), or `scripts/adaptive-gate.sh --root <path>` is invoked explicitly via CLI (including manual `sys.stdin.isatty()` invocations with `--root`)
- THEN the No-Project Gate Bypass and Plugin Self-Target Guard MUST NOT disarm the check
- AND the Adaptive Quality Gate MUST execute the normal Tier 1–4 verification cascade (including `./scripts/verify-plugin-integrity.sh` when developing inside the `agy-matt` source repository)

#### Scenario: [ERR-GATE-BOUNDARY-01] Malformed JSON stdin, invalid workspacePaths schema, and non-existent or inaccessible target path handling
- GIVEN a lifecycle hook invocation (`repo_dir=None`) receiving malformed JSON on `stdin`, a non-list `workspacePaths` schema (`"workspacePaths": "/tmp/foo"`, `123`, `null`, `{}`), a `workspacePaths` list containing non-string or blank elements (`[null]`, `[123]`, `[{}]`, `[""]`, `["   "]`), or a path pointing to a non-existent directory, regular file, dangling symlink, or permission-revoked (`chmod 000`) directory
- WHEN `parse_hook_input()`, `resolve_target_repo()`, and `run_adaptive_gate()` process the payload
- THEN non-string elements MUST NOT be coerced via `str()` (e.g., `[null]` MUST NOT resolve as `"None"`), and invalid, missing, non-directory, or inaccessible targets MUST fail cleanly without raising unhandled `TypeError`, `AttributeError`, `json.JSONDecodeError`, or `OSError` exceptions
- AND the gate MUST fail safe by disarming to `{}` (exit code `0` from `scripts/adaptive-gate.sh`) rather than falling back to `REPO_ROOT`, `git rev-parse --show-toplevel`, or `Path.cwd()`

#### Scenario: [EDGE-GATE-IDEMP-01] Idempotent disarm across repeated hook runs, subdirectory contract alignment, TTY calls, and --handle-stop preservation
- GIVEN repeated hook invocations without `--root` carrying empty `workspacePaths`, a piped `stdin` invocation (`{"terminationReason": "NO_TOOL_CALL"}`) from a git repository subdirectory without `--root` or `workspacePaths` (per `TestAdaptiveGateCLI::test_cli_entrypoint_from_subdirectory` contract alignment), a manual `sys.stdin.isatty()` CLI invocation without `--root`, or an explicit `adaptive_gate.py --handle-stop --root <path>` / `adaptive-gate.sh --root <repo_root>` invocation
- WHEN `main()`, `run_adaptive_gate()`, or `check_unsignaled_ticket_commits()` executes sequentially
- THEN repeated no-project or self-targeted hook invocations (including piped `stdin` from a git subdirectory lacking `--root` and `workspacePaths`) MUST deterministically return `{}` with exit code `0` and zero mutations to `.pending_signal_*.json` or `.scratch/` state
- AND a manual `sys.stdin.isatty()` invocation without `--root` MUST safely disarm to `{}`, whereas explicit `--root <repo_root>` from a subdirectory and `--handle-stop --root <path>` MUST preserve explicit repository resolution

### Requirement: Universal Ephemeral Gitignored Link Exemption
`LinkIntegrityValidator.validate_file()` in `scripts/internal/verify_integrity.py` MUST enforce the **Ephemeral Gitignored Link Exemption** universally across all scanned markdown files (`PROJECT_STATE.md`, root `*.md`, `skills/**/*.md`, `agents/**/*.md`, `rules/**/*.md`, `docs/**/*.md`, `templates/**/*.md`, and `tests/**/*.md`). Whenever a markdown link target does not exist on disk (`not target_path.exists()`), `validate_file()` MUST resolve `root_dir.resolve()` and compute `rel_path = target_path.relative_to(root_dir.resolve())`; if and only if `target_path` is strictly confined within `root_dir.resolve()` AND `rel_path.parts[0]` is one of the top-level ephemeral gitignored local runtime directories (`".scratch"`, `".worktrees"`, or `".agents"`), `validate_file()` MUST exempt the link from `BROKEN_INTERNAL_LINK` errors regardless of whether `.scratch/`, `.worktrees/`, or `.agents/` exists on disk and regardless of relative (`./.scratch/...`, `../.scratch/...`) or `file://` URI syntax (including both `file://<root_dir>/.scratch/...` and `CANONICAL_REPO_PREFIX` fallback links `file:///srv/agy-workspaces/booster/agy-matt/.scratch/...` with strict path-segment boundary matching). Naive substring checks (e.g., `".scratch/" in raw_target`) are strictly prohibited so parent-directory escapes (`../../.scratch/../../etc/passwd`) and subdirectory `.scratch` folders (`docs/.scratch/missing.md`) are never exempted. Links targeting tracked repository assets (`skills/`, `agents/`, `docs/`, `scripts/`, `rules/`, `templates/`, `schemas/`, and tracked root markdown documents) MUST continue strict existence and anchor validation (`BROKEN_INTERNAL_LINK`, `BROKEN_ANCHOR`, `BROKEN_LINE_ANCHOR`), and existing template placeholder exemptions (`*-template.md`, `templates/`, `resources/` with `./issues/`, `issues/`, `<slug>`, `<feature-slug>`) MUST remain preserved.

#### Scenario: [LINK-EPHEM-01] Fresh clone without .scratch, .worktrees, or .agents passes internal link validation across PROJECT_STATE.md and tracked docs
- GIVEN a fresh repository checkout (e.g., cloned to `~/.gemini/config/plugins/agy-matt` or `/tmp/ci-clone`) containing `PROJECT_STATE.md` and tracked markdown files with relative links (`./.scratch/foo/spec.md`, `.scratch/bar/task-graph.md`, `../.worktrees/wt-1/README.md`, `.agents/plugins/agy-matt/README.md`) as well as `file://<root_dir>/.scratch/foo/spec.md` and `CANONICAL_REPO_PREFIX` URIs (`file:///srv/agy-workspaces/booster/agy-matt/.scratch/foo/spec.md`)
- WHEN `.scratch/`, `.worktrees/`, and `.agents/` do not exist on disk and `LinkIntegrityValidator.validate_all()` (or `./scripts/verify-plugin-integrity.sh`) scans the repository
- THEN `LinkIntegrityValidator.validate_file()` MUST exempt all missing targets resolving inside `root_dir/.scratch/`, `root_dir/.worktrees/`, or `root_dir/.agents/` from `BROKEN_INTERNAL_LINK` errors
- AND `./scripts/verify-plugin-integrity.sh` MUST exit with code `0` on the fresh clone

#### Scenario: [LINK-EPHEM-02] Strict existence and anchor validation preserved for tracked repository assets
- GIVEN a repository markdown file (`PROJECT_STATE.md`, `README.md`, `docs/adr/*.md`, or `skills/*/SKILL.md`) containing a broken link to a tracked asset directory (`skills/missing/SKILL.md`, `agents/missing.md`, `docs/missing.md`, `scripts/missing.sh`, `rules/missing.md`, `templates/missing.html`, `schemas/missing.json`) or a broken heading/line anchor (`#nonexistent-heading`, `#L9999`) on an existing tracked file
- WHEN `LinkIntegrityValidator.validate_all()` validates the repository
- THEN `validate_file()` MUST emit `BROKEN_INTERNAL_LINK` for the missing tracked asset and `BROKEN_ANCHOR` or `BROKEN_LINE_ANCHOR` for the invalid anchor
- AND `./scripts/verify-plugin-integrity.sh` MUST fail with exit code `1`

#### Scenario: [ERR-LINK-TRAVERSAL-01] Root-escape traversal, subdirectory .scratch rejection, sibling URI prefix safety, and unreadable IO failure
- GIVEN a markdown document containing a parent-escape traversal link (`../../.scratch/outside.md`, `../../.scratch/../../etc/passwd`, `file:///tmp/.scratch/outside.md`, `file://<root_dir>/.scratch/../../etc/passwd`), a link to `.scratch/` or `.agents/` nested inside a tracked subdirectory (`docs/.scratch/missing.md`, `skills/my-skill/.agents/missing.md`), a sibling-prefix URI (`file:///srv/agy-workspaces/booster/agy-matt-evil/.scratch/x.md`), or a scanned markdown file with revoked read permissions (`chmod 000`)
- WHEN `LinkIntegrityValidator.validate_file()` inspects the document
- THEN targets resolving outside `root_dir.resolve()`, targets whose `relative_to(root_dir.resolve()).parts[0]` is not `.scratch`, `.worktrees`, or `.agents`, and sibling-prefix URIs MUST NOT receive the Ephemeral Gitignored Link Exemption and MUST fail with `BROKEN_INTERNAL_LINK`
- AND unreadable markdown files MUST be trapped gracefully and reported as a structured `FILE_READ_ERROR` `ValidationError` without raising an unhandled `PermissionError` traceback

#### Scenario: [EDGE-LINK-IDEMP-01] Idempotent validation during partial .scratch cleanup and preservation of template placeholder exemptions
- GIVEN a workspace where `.scratch/` exists on disk for an active feature while historical `.scratch/<archived-feature>/spec.md` targets referenced in `PROJECT_STATE.md` have been deleted, alongside template files in `templates/` or `skills/*/resources/` referencing `./issues/01-core.md` and `<feature-slug>`
- WHEN `LinkIntegrityValidator.validate_all()` runs repeatedly across cleanup states
- THEN missing targets under `root_dir/.scratch/` MUST remain deterministically exempted even though `.scratch/` itself exists on disk
- AND existing template placeholder exemptions (`*-template.md`, `templates/`, `resources/` with `./issues/`, `issues/`, `<slug>`, `<feature-slug>`) MUST remain 100% preserved

### Requirement: Dual-Scope GitHub Installation Compatibility
The `agy-matt` distribution, integrity validation, and Stop lifecycle gate subsystems (`scripts/internal/adaptive_gate.py`, `scripts/internal/verify_integrity.py`, `install.sh`, `scripts/install.sh`, and `scripts/enable-in-project.sh`) MUST uphold **Dual-Scope GitHub Compatibility** so both global GitHub installations (`~/.gemini/config/plugins/agy-matt`, via direct `git clone` or `./install.sh --global` in symlink or copy mode) and workspace-scoped installations (`.agents/plugins/agy-matt`, via `./install.sh --project`, `./scripts/install.sh`, or `./scripts/enable-in-project.sh`) coexist and execute cleanly with zero false-positive no-project Stop blocks and 100% fresh-clone integrity compliance. When `agy-matt` is installed globally at `~/.gemini/config/plugins/agy-matt`, it SHALL enforce the Adaptive Quality Gate on an open project workspace if and only if that project workspace is qualified as an `agy-matt` project via the 3 canonical markers; unqualified foreign projects MUST disarm immediately to `{}` with exit code `0` without evaluating project verification commands.

#### Scenario: [DUAL-01] Global GitHub clone installation passes integrity verification and bypasses unrelated no-project Stop hooks
- GIVEN `agy-matt` freshly cloned from GitHub into `~/.gemini/config/plugins/agy-matt` with no `.scratch/`, `.worktrees/`, or `.agents/` directory present on disk
- WHEN `./scripts/verify-plugin-integrity.sh` executes against `~/.gemini/config/plugins/agy-matt`, and Antigravity triggers `./scripts/adaptive-gate.sh` in a no-project session (`workspacePaths: []` or omitted)
- THEN `./scripts/verify-plugin-integrity.sh` MUST pass with exit code `0` and zero `BROKEN_INTERNAL_LINK` errors
- AND `./scripts/adaptive-gate.sh` MUST return `{}` with exit code `0` without blocking the no-project session

#### Scenario: [DUAL-02] Global plugin installation gates active workspaces only when qualified as agy-matt projects
- GIVEN `agy-matt` installed globally at `~/.gemini/config/plugins/agy-matt`, workspace-scoped at `<project>/.agents/plugins/agy-matt`, or concurrently in both locations
- WHEN Antigravity triggers `./scripts/adaptive-gate.sh` with `"terminationReason": "NO_TOOL_CALL"` and `"workspacePaths": ["<project>"]`
- THEN `run_adaptive_gate()` MUST gate `<project>` if and only if `<project>` is qualified via the 3 canonical markers (source checkout, `.agents/plugins/agy-matt/`, or declarative `CONSTRAINTS.md` / `.agents/matt-gate.json`)
- AND unqualified foreign projects MUST disarm immediately to `{}` with exit code `0` without evaluating project verification commands

#### Scenario: [ERR-DUAL-01] Corrupt, missing, or dangling-symlink workspacePaths under global plugin installation fails safe without self-gating
- GIVEN `agy-matt` installed globally at `~/.gemini/config/plugins/agy-matt` (via `git clone` or `./install.sh --global --copy`) and invoked via `./scripts/adaptive-gate.sh`
- WHEN the hook `stdin` payload is empty, malformed JSON, omits `workspacePaths`, contains non-string elements (`[null]`), or specifies a missing directory or dangling symlink path alongside `"terminationReason": "NO_TOOL_CALL"`
- THEN `adaptive_gate.py` MUST NOT fall back to `REPO_ROOT` (`~/.gemini/config/plugins/agy-matt`), `git rev-parse --show-toplevel`, or `Path.cwd()`
- AND `./scripts/adaptive-gate.sh` MUST exit with code `0` and print `{}` on `stdout`

#### Scenario: [EDGE-DUAL-01] Symlinked global installation and dual-scope coexistence preserve source and project gating while guarding plugin paths
- GIVEN `./install.sh --global` has symlinked `~/.gemini/config/plugins/agy-matt` to a developer's source checkout `/path/to/src/agy-matt` alongside an open consumer project `<project>` that also contains `<project>/.agents/plugins/agy-matt`
- WHEN Antigravity triggers `./scripts/adaptive-gate.sh` with `workspacePaths: ["/path/to/src/agy-matt"]` or `["<project>"]` versus `workspacePaths: ["~/.gemini/config/plugins/agy-matt"]`, `["<project>/.agents/plugins/agy-matt"]`, or `[]`
- THEN opening the source checkout `/path/to/src/agy-matt` or consumer `<project>` directly MUST execute Tier 1–4 normally
- AND opening `~/.gemini/config/plugins/agy-matt`, `<project>/.agents/plugins/agy-matt`, or a no-project session (`[]`) MUST disarm to `{}`

### Requirement: Workspace Boundary Guard and Shell Pre-Check in Lifecycle Hooks
The `hooks.json` lifecycle hook configuration MUST wrap command invocations in POSIX shell pre-checks:
- `matt-quality-gate`: `bash -c '[ -f "./scripts/adaptive-gate.sh" ] && exec ./scripts/adaptive-gate.sh || exit 0'`
- `matt-research-cache`: `bash -c '[ -f "./hooks/research-cache.sh" ] && exec ./hooks/research-cache.sh || exit 0'`

When executed in an environment where `PWD` is set to a foreign project workspace lacking these relative scripts, the shell wrapper MUST exit with code `0` immediately in under 5 milliseconds without emitting shell error messages or blocking Antigravity lifecycle events. When the target script exists on disk, the shell wrapper MUST `exec` the target script, preserving process replacement, stdin streaming, exit code semantics, and timeout contracts (`60` seconds for `matt-quality-gate` and `30` seconds for `matt-research-cache`).

#### Scenario: [HOOK-PRECHECK-01] Missing local script in foreign workspace PWD exits 0 immediately without error
- GIVEN an active session in a foreign project workspace where `./scripts/adaptive-gate.sh` and `./hooks/research-cache.sh` do not exist in the working directory (`PWD`)
- WHEN Antigravity lifecycle triggers `matt-quality-gate` (`Stop`) or `matt-research-cache` (`PreToolUse`)
- THEN the shell pre-check command wrapper MUST evaluate `[ -f ... ]` to false and exit with code `0` in under 5 milliseconds
- AND zero shell errors (`127: command not found` or `No such file or directory`) MUST be raised to the agent or Antigravity runtime

#### Scenario: [HOOK-PRECHECK-02] Existing local script executes normally and inherits stdin payload
- GIVEN an `agy-matt` authoring repository or workspace where `./scripts/adaptive-gate.sh` or `./hooks/research-cache.sh` exists in `PWD`
- WHEN Antigravity triggers `matt-quality-gate` with a JSON payload on `stdin` or `matt-research-cache` with a tool-call payload
- THEN the shell pre-check command wrapper MUST evaluate `[ -f ... ]` to true and execute the script via `exec`
- AND the underlying script MUST inherit the original `stdin` stream, environment variables, and argument list intact

#### Scenario: [ERR-HOOK-MALFORMED-01] Syntax errors or non-zero script failures pass through or fail safe
- GIVEN an environment where the target script exists in `PWD` but encounters an execution error or exits with a non-zero exit code
- WHEN the shell pre-check executes `exec ./scripts/adaptive-gate.sh` or `exec ./hooks/research-cache.sh`
- THEN the `exec` call MUST transparently replace the subshell and propagate the script's actual exit code and stdout/stderr streams to the caller
- AND the shell wrapper itself MUST NOT mask legitimate script failures or alter exit codes when the script is physically executed

#### Scenario: [EDGE-HOOK-TIMEOUT-01] 60s and 30s timeout contracts preserved in hooks.json
- GIVEN the lifecycle hook manifest `hooks.json` configured with shell pre-check wrappers
- WHEN inspecting the timeout attributes for `matt-quality-gate` and `matt-research-cache`
- THEN `matt-quality-gate` MUST declare a `timeout` of `60` seconds
- AND `matt-research-cache` MUST declare a `timeout` of `30` seconds

#### Scenario: [ERR-HOOK-NONEXEC-01] Non-executable script file in PWD fails safe with exit 0
- GIVEN an active session where `./scripts/adaptive-gate.sh` or `./hooks/research-cache.sh` exists on disk as a regular file but lacks executable permissions (`chmod -x` / `0644`)
- WHEN Antigravity triggers `matt-quality-gate` or `matt-research-cache`
- THEN the `exec` command failure MUST be caught by the `|| exit 0` shell fallback
- AND the subshell wrapper MUST exit with code `0` without throwing uncaught shell exceptions to Antigravity

#### Scenario: [EDGE-HOOK-WHITESPACE-01] Working directory with spaces, special characters, or symlinks evaluates safely
- GIVEN a foreign or qualified workspace whose working directory path (`PWD`) contains spaces, special characters, or symlinks
- WHEN Antigravity invokes the `hooks.json` shell pre-check wrapper in `PWD`
- THEN the test expression `[ -f "./scripts/adaptive-gate.sh" ]` MUST evaluate cleanly without shell quoting or word-splitting errors
- AND the subshell MUST proceed to `exec` the script or exit `0` cleanly

### Requirement: Workspace Qualification Heuristic in Adaptive Quality Gate
The Adaptive Quality Gate engine (`scripts/internal/adaptive_gate.py`, via `resolve_target_repo()`, `is_qualified_workspace()`, `run_adaptive_gate()`, and `check_unsignaled_ticket_commits()`) MUST validate any candidate target workspace against the **3 Canonical Workspace Markers**:
1. **Source Repository Marker**: The candidate workspace contains `scripts/adaptive-gate.sh` and a `plugin.json` declaring `"name": "agy-matt"`.
2. **Workspace-Scoped Plugin Marker**: The candidate workspace contains the `.agents/plugins/agy-matt/` directory.
3. **Declarative Quality Configuration Marker**: The candidate workspace contains `CONSTRAINTS.md` or `.agents/matt-gate.json`.

When `resolve_target_repo(repo_dir=None, payload=...)` processes an Antigravity hook payload, if the resolved candidate path from `workspacePaths[0]` does not satisfy at least one of these 3 canonical markers, `resolve_target_repo()` MUST return `None`. In response, `run_adaptive_gate()` and `check_unsignaled_ticket_commits()` MUST disarm immediately, output `{}` to `stdout`, and exit with code `0`, ensuring unrelated foreign projects are never subjected to test runs, typecheck evaluations, or gate-blocking stops. Explicit `--root <path>` CLI invocations (`repo_dir is not None`) MUST bypass the qualification heuristic to allow manual diagnostics and operator overrides.

#### Scenario: [GATE-QUAL-01] Qualified source checkout, workspace plugin, or declarative constraints execute Tier 1-4 normally
- GIVEN a candidate workspace that satisfies at least one qualification marker: an `agy-matt` source checkout (with `scripts/adaptive-gate.sh` and `plugin.json`), a project containing `.agents/plugins/agy-matt/`, or a project containing `CONSTRAINTS.md` or `.agents/matt-gate.json`
- WHEN `run_adaptive_gate()` is triggered with `workspacePaths` pointing to the qualified workspace
- THEN `resolve_target_repo()` MUST return the resolved `Path` of the workspace
- AND `run_adaptive_gate()` MUST proceed to evaluate Tier 1–4 quality checks normally

#### Scenario: [GATE-UNQUAL-01] Unqualified foreign project workspace disarms to empty JSON object and exits 0
- GIVEN a foreign project workspace lacking all 3 markers (no `plugin.json` declaring `agy-matt`, no `.agents/plugins/agy-matt/`, no `CONSTRAINTS.md`, and no `.agents/matt-gate.json`), containing failing tests or typecheck errors
- WHEN Antigravity triggers `scripts/adaptive-gate.sh` with `"terminationReason": "NO_TOOL_CALL"` and `workspacePaths` pointing to the foreign project
- THEN `resolve_target_repo()` MUST determine the workspace is unqualified and return `None`
- AND `run_adaptive_gate()` MUST immediately disarm, return `{}` on stdout, and exit with code `0` without running any verification suites or blocking session termination

#### Scenario: [ERR-GATE-UNQUAL-BOUNDARY-01] Corrupted marker file or unreadable directory in candidate workspace handled safely
- GIVEN a candidate workspace containing a corrupted `plugin.json` (invalid JSON), an unreadable `CONSTRAINTS.md` (`chmod 000`), or permission-denied directory traversal
- WHEN `is_qualified_workspace()` and `resolve_target_repo()` evaluate the directory
- THEN filesystem and JSON parsing errors MUST be caught gracefully without raising uncaught exceptions
- AND unreadable or malformed marker files MUST NOT qualify the workspace, causing the gate to fail safe and disarm to `{}`

#### Scenario: [EDGE-GATE-QUAL-OVERRIDE-01] Explicit --root CLI override bypasses qualification heuristic for manual diagnosis
- GIVEN an arbitrary directory or unqualified foreign workspace
- WHEN an engineer or test suite explicitly invokes `scripts/adaptive-gate.sh --root <path>` (or `python3 scripts/internal/adaptive_gate.py --root <path>`)
- THEN `resolve_target_repo()` MUST respect the explicit `repo_dir` parameter and bypass the 3-marker qualification check
- AND the Adaptive Quality Gate MUST execute verification checks directly against the specified root directory

#### Scenario: [ERR-GATE-FOREIGN-PLUGIN-01] Foreign plugin or non-agy-matt plugin.json is rejected by source marker check
- GIVEN a candidate workspace containing `scripts/adaptive-gate.sh` but containing a `plugin.json` whose `"name"` field is not `"agy-matt"` (e.g. `"name": "third-party-plugin"`), or lacking `plugin.json` entirely
- WHEN `is_qualified_workspace()` evaluates Marker 1 (Source Repository Marker)
- THEN Marker 1 MUST evaluate to false
- AND if Markers 2 and 3 are also absent, `resolve_target_repo()` MUST return `None` and disarm to `{}` with exit code `0`

#### Scenario: [EDGE-GATE-SYMLINK-TRAILING-01] Candidate workspace path with trailing slashes or symlinked roots resolves and qualifies deterministically
- GIVEN a candidate workspace directory specified via `workspacePaths[0]` with trailing slashes (e.g. `/path/to/project/`) or pointing through a symbolic link
- WHEN `resolve_target_repo()` and `is_qualified_workspace()` evaluate the candidate path
- THEN the path MUST be normalized and canonicalized via `.resolve()`
- AND marker detection MUST inspect the canonical target directory to qualify or disarm the workspace deterministically

### Requirement: Non-Polluting Cache Isolation in Research Cache Hook
The web research cache hook (`hooks/research-cache.sh`) MUST enforce non-polluting cache isolation. Before executing `mkdir -p "${CACHE_DIR}"`, reading cache files, or writing HTTP response payloads to disk, the hook MUST verify that the target repository (`BASE_DIR="${REPO_ROOT:-$(pwd)}"`) is a qualified `agy-matt` workspace (satisfying at least one of the 3 canonical markers or containing an existing `.scratch/` directory). If the active workspace is an unqualified foreign project, the hook MUST immediately exit with code `0` without creating `.scratch/cache` or any filesystem artifacts. When the workspace is qualified, the hook MUST manage the cache directory normally, handling SHA-256 URL hashing, HTTP 304 conditional revalidation with ETag headers (returning exit code 2 on hit), and fresh HTTP 200 payload storage (exiting with code 0).

#### Scenario: [CACHE-ISOL-01] Qualified agy-matt workspace creates cache directory and handles HTTP 304 revalidation
- GIVEN a qualified `agy-matt` workspace (source repo, `.agents/plugins/agy-matt/`, `CONSTRAINTS.md`, or existing `.scratch/`)
- WHEN `hooks/research-cache.sh` is invoked with a valid HTTP/HTTPS URL
- THEN the hook MUST ensure `${BASE_DIR}/.scratch/cache` exists, compute the SHA-256 URL hash, and perform HTTP conditional revalidation
- AND on HTTP 304 Not Modified, it MUST output cached content and exit with code `2`

#### Scenario: [CACHE-NOPOLL-01] Unqualified foreign workspace exits 0 immediately without creating .scratch/cache
- GIVEN an unqualified foreign repository where none of the canonical `agy-matt` markers or `.scratch/` directories exist
- WHEN `hooks/research-cache.sh` is invoked with a tool-call payload for `read_url_content`
- THEN the hook MUST evaluate workspace qualification and exit with code `0` immediately
- AND no `.scratch/` or `.scratch/cache/` directory MUST be created on disk

#### Scenario: [ERR-CACHE-IO-01] Read-only filesystem or permission-denied cache directory fails safe with exit 0
- GIVEN a qualified workspace situated on a read-only filesystem or possessing a `.scratch/` directory with revoked write permissions (`chmod 555`)
- WHEN `hooks/research-cache.sh` attempts cache directory creation or file writing
- THEN any `mkdir` or write failures MUST fail safe without terminating with a fatal script error
- AND the hook MUST exit with code `0`, allowing the web fetch tool to proceed without cache acceleration

#### Scenario: [EDGE-CACHE-MALFORMED-INPUT-01] Malformed stdin JSON, non-HTTP URLs, or missing toolCall arguments exit 0 without cache creation
- GIVEN an active session in a qualified or unqualified workspace where `hooks/research-cache.sh` receives empty input, non-JSON text, truncated JSON, toolCall missing `Url` arguments, or a non-HTTP protocol URI (such as `file:///etc/hosts` or `data:...`)
- WHEN `hooks/research-cache.sh` processes the input
- THEN the script MUST parse the input safely without throwing shell or Python exceptions
- AND the hook MUST exit with code `0` immediately without creating cache directories or writing cache files

#### Scenario: [EDGE-CACHE-EXISTING-SCRATCH-01] Pre-existing .scratch directory in consumer project qualifies workspace for caching
- GIVEN a project workspace that does not contain `plugin.json` or `.agents/plugins/agy-matt/`, but contains an existing `.scratch/` directory from active agent execution
- WHEN `hooks/research-cache.sh` is invoked with a valid HTTP URL
- THEN the hook MUST recognize the existing `.scratch/` directory as an authorized cache root
- AND it MUST create `${BASE_DIR}/.scratch/cache` and store the HTTP response payload without polluting outside `.scratch/`

#### Scenario: [ERR-CACHE-CORRUPT-ENTRY-01] Corrupted existing cache JSON file falls back to fresh HTTP fetch without failing
- GIVEN a qualified workspace where an existing cache entry (`.scratch/cache/<hash>.json`) contains truncated or corrupted JSON data
- WHEN `hooks/research-cache.sh` executes conditional revalidation for the URL
- THEN the hook MUST catch the JSON parsing failure gracefully without exiting with a fatal error
- AND the hook MUST proceed to fetch fresh content or exit `0`, allowing the web fetch tool to complete

### Requirement: Plugin-Private Modular Runtime Namespace and Integrity Decoupling
The Main Flow orchestration runtime MUST reside inside an isolated **Plugin-Private Runtime Namespace** (`scripts/agy_matt/` containing `__init__.py`, `state.py`, `dag.py`, `renderer.py`, `phase.py`, and `cli.py`) implemented exclusively with Python 3 standard library modules and strict package-relative / `__file__`-rooted plugin imports so that host consumer workspaces containing their own `scripts/internal/` directory can NEVER shadow plugin runtime code. Every greenfield module under `scripts/agy_matt/` MUST expose explicit, strictly typed public interfaces (dataclasses, typed exceptions, and public entry functions) testable strictly at public module boundaries without private helper mocking, passing `python3 -m mypy --strict --explicit-package-bases scripts/agy_matt/` with zero unchecked `Any` casts and zero bare `# type: ignore` directives (`[TYPE-01]`, `[POLY-RULE-02]`), and enforcing the **Path Confinement Invariant** (`.resolve().is_relative_to(...)`) on all user-supplied `--root`, `--tracker-dir`, `--feature-dir`, and feature slug inputs.

Plugin authoring and manifest integrity validation in `scripts/internal/verify_integrity.py` (`ManifestValidator`) and `scripts/verify-plugin-integrity.sh` MUST be cleanly decoupled from consumer runtime task-graph rendering and ticket-state orchestration:
1. `scripts/verify-plugin-integrity.sh` MUST include `scripts/agy_matt/` in its automated `python3 -m mypy --strict --explicit-package-bases` gate (`[TYPE-01]`).
2. `ManifestValidator.validate_scripts()` MUST validate executable permissions (`+x`) and valid shebang on `scripts/agy-matt` as well as Python syntax compilation across all `scripts/agy_matt/*.py` modules alongside existing `scripts/*.sh`, `scripts/internal/*.py`, and `hooks/` checks.
3. `ManifestValidator.validate_spec_engine_and_schemas()` MUST accept thin-shim delegation from `scripts/verify-spec.sh` to `agy-matt spec` (in addition to direct `verify_spec.py` invocation) while preserving `0755`, `#!/usr/bin/env bash`, and `set -euo pipefail` enforcement.
4. `ManifestValidator.validate_worker_report_resilience_invariants()`, `ManifestValidator.validate_execution_state_invariants()`, and `ManifestValidator.validate_command_center_refresh_invariants()` MUST be updated to retire obsolete ConnectRPC/Brain discovery checks (`discover_command_center`, `conversations_fts`, Brain artifact lookup) and evaluate `reviewedCommits` idempotency, stage gating, and zero-Brain-mirroring invariants against `scripts/agy_matt/` so Ticket 01 `[PRUNE]` and modular decomposition stay 100% green under `./scripts/verify-plugin-integrity.sh`.

#### Scenario: [MOD-RT-01] Plugin-private imports immune to consumer workspace scripts/internal shadowing
- GIVEN a consumer project workspace containing its own conflicting `scripts/internal/resolve_ticket.py` and `scripts/internal/verify_integrity.py` alongside an installed plugin bundle at `.agents/plugins/agy-matt/scripts/agy_matt/`
- WHEN `scripts/agy-matt` or any module under `.agents/plugins/agy-matt/scripts/agy_matt/` executes with `cwd` set to the consumer workspace root and `PYTHONPATH` containing the consumer root
- THEN all runtime imports MUST resolve strictly from `.agents/plugins/agy-matt/scripts/agy_matt/` via package-relative or `__file__`-pinned plugin root resolution
- AND zero modules from the consumer workspace's `scripts/internal/` directory MUST be imported or executed

#### Scenario: [MOD-RT-02] Decoupled static integrity validator, updated ManifestValidator gates, and mypy strict compliance on scripts/agy_matt
- GIVEN the modular runtime package `scripts/agy_matt/` (`__init__.py`, `state.py`, `dag.py`, `renderer.py`, `phase.py`, `cli.py`), executable `scripts/agy-matt`, thin delegating shell shims (`verify-spec.sh`, `report-phase.sh`, `resolve-ticket.sh`, `claim-ticket.sh`, `implement-spawn.sh`), and the decoupled `scripts/internal/verify_integrity.py` with pruned ConnectRPC/dashboard-patcher symbols
- WHEN `./scripts/verify-plugin-integrity.sh` and `python3 -m mypy --strict --explicit-package-bases scripts/agy_matt/` execute against the repository root
- THEN `mypy --strict` MUST exit with code `0` reporting zero typing errors and zero third-party imports outside the Python 3 standard library
- AND `ManifestValidator.validate_scripts()`, `validate_spec_engine_and_schemas()`, `validate_worker_report_resilience_invariants()`, `validate_execution_state_invariants()`, and `validate_command_center_refresh_invariants()` MUST all pass with exit code `0` while `scripts/internal/verify_integrity.py` contains zero runtime Markdown table regex patchers, zero mutable dashboard rendering engines, and zero dead ConnectRPC shims

#### Scenario: [ERR-MOD-RT-01] Missing workspace root, unreadable .scratch directory, or path traversal escape rejected cleanly without mutating plugin root
- GIVEN an invocation of `scripts/agy_matt/cli.py` (via `scripts/agy-matt`) passing a non-existent `--root /nonexistent/path`, a path traversal escape (`--tracker-dir ../../etc`, `--feature-dir ../outside`, or symlink escaping workspace root), or targeting a `.scratch/` directory with revoked read/write permissions (`chmod 000`)
- WHEN workspace root discovery, **Path Confinement Invariant** checks, and runtime bootstrap execute
- THEN the runtime MUST fail fast with a non-zero exit code and emit an actionable diagnostic message to `stderr` without printing an unhandled Python traceback
- AND the runtime MUST NOT traverse outside the authorized workspace boundary or fall back to reading or writing `.scratch/` inside the installed plugin root directory

#### Scenario: [EDGE-MOD-RT-01] Symlinked plugin installation resolves plugin package and consumer workspace independently
- GIVEN `agy-matt` installed via symlink (`~/.gemini/config/plugins/agy-matt -> /src/agy-matt` or `<consumer>/.agents/plugins/agy-matt -> /src/agy-matt`) and an active feature under `<consumer>/.scratch/<feature-slug>/`
- WHEN `scripts/agy-matt` is invoked from a nested subdirectory `<consumer>/src/app/` through the symlinked plugin path without an explicit `--root` flag
- THEN plugin module imports MUST resolve strictly from the canonical `scripts/agy_matt/` package directory while workspace `.scratch/` discovery resolves strictly to `<consumer>` rather than `/src/agy-matt`

### Requirement: Feature State Store (state.json v2), Lazy Migration, and Commit SHA Normalization
The **Feature State Store** (`scripts/agy_matt/state.py`, exposing typed dataclasses `FeatureState`, `PhaseState`, `TicketState`, typed exceptions `StateValidationError`, `StatePersistenceError`, `StateConflictError`, and public functions `load_state()`, `save_state()`, `migrate_legacy_session()`, `normalize_commit_sha()`, and `short_commit_sha()`) MUST persist all mutable feature orchestration metadata in `.scratch/<feature-slug>/state.json` conforming strictly to schema version `2`:
- Top-level fields: `schemaVersion` (`2`), `feature` (`str`), `title` (`str`), `mission` (`str`), `branch` (`str`), `createdAt` (ISO-8601 UTC `str`), `updatedAt` (ISO-8601 UTC `str`), `activePhase` (`str`), `phases` (`dict[str, PhaseState]` keyed `"1"` through `"8"`), `tickets` (`dict[str, TicketState]` keyed by canonical 2-digit ticket ID), and `reviewedCommits` (`list[str]`).
- Each `PhaseState` entry MUST store `status` (`str`), `deliverable` (`str`), `verdict` (`str | None`), `fixLoopCount` (`int`), and `updatedAt` (`str | None`).
- Each `TicketState` entry MUST store `file` (`str`), `title` (`str`), `blockers` (`list[str]`), `seam` (`str`), `status` (`str`), `commitSha` (`str | None`), `claimedBy` (`str | None`), `claimedAt` (`str | None`), `resolvedAt` (`str | None`), and `stage` (`str | None`).

All writes to `state.json` MUST be atomic (writing UTF-8 JSON to a same-directory temporary file and committing via `os.replace()`, cleaning up temporary files on failure). When `state.json` does not yet exist in `.scratch/<feature-slug>/` but a legacy `session.json` exists, `load_state()` MUST perform a safe, idempotent lazy one-time read-migration into `state.json` v2 without deleting or mutating `session.json`; whenever `state.json` already exists alongside a legacy `session.json`, `load_state()` MUST treat `state.json` as the sole authoritative store and NEVER overwrite or merge stale `session.json` values back into `state.json`. Every recorded commit reference MUST be normalized by `normalize_commit_sha()` via `git rev-parse --verify <ref>^{commit}` to a canonical lowercase 40-character hexadecimal Git SHA stored in `state.json`, while `short_commit_sha()` MUST project recorded SHAs uniformly to their 7-character lowercase prefix for `task-graph.md` rendering (emitting `-` only when `commitSha` is `None` or empty), permanently eliminating `-` on resolved tickets and mixed 7-vs-40-character SHA drift.

#### Scenario: [STATE-01] Schema-validated state.json v2 persistence with atomic temp-file replacement
- GIVEN a feature workspace `.scratch/<feature-slug>/` containing scaffolded tickets under `issues/`
- WHEN `save_state()` writes a `FeatureState` instance to `.scratch/<feature-slug>/state.json`
- THEN the persisted JSON MUST contain `schemaVersion: 2`, all required top-level fields (`feature`, `title`, `mission`, `branch`, `createdAt`, `updatedAt`, `activePhase`, `phases`, `tickets`, `reviewedCommits`), typed phase entries `"1"`..`"8"`, and typed ticket entries keyed by canonical 2-digit IDs with `blockers` as a JSON array of strings
- AND the write MUST use a same-directory temporary file swapped atomically via `os.replace()`, leaving zero leftover `.tmp` files upon completion

#### Scenario: [STATE-02] Safe lazy one-time migration from legacy session.json to state.json v2
- GIVEN a feature directory `.scratch/<feature-slug>/` containing a legacy `session.json` (with canonical legacy fields `feature` or fallback `featureSlug`, `createdAt`, `activePhase`, `fixLoopCount`, `reviewedCommits`, `phaseOverrides`, and optional `branch`, `remediated`, `commitSha`, `failingPhase`, `auditBypassed`) and no `state.json`
- WHEN `load_state()` (or `migrate_legacy_session()`) loads the feature state
- THEN `state.json` v2 MUST be synthesized atomically preserving the legacy `feature`, `createdAt`, `branch`, `activePhase`, `fixLoopCount`, mapped `phaseOverrides` statuses, and normalized `reviewedCommits` alongside current ticket metadata from `issues/*.md`
- AND the original `session.json` MUST remain unmodified on disk
- AND subsequent `load_state()` invocations MUST read `state.json` directly without re-running legacy migration

#### Scenario: [STATE-03] Canonical 40-character commit SHA storage in state.json and uniform 7-character display projection
- GIVEN a Git repository containing a verified commit whose full hash is a 40-character lowercase SHA and whose 7-character short hash is its prefix
- WHEN a ticket is resolved via `scripts/agy-matt resolve 01 <7-char-sha>`, `scripts/agy-matt resolve 01 <40-char-sha>`, or `scripts/agy-matt resolve 01 HEAD`
- THEN `normalize_commit_sha()` MUST resolve the reference via `git rev-parse --verify <ref>^{commit}` and persist the full lowercase 40-character SHA in `state.json` (`tickets["01"].commitSha`)
- AND `short_commit_sha()` MUST format that SHA uniformly as the 7-character lowercase short SHA for `task-graph.md`, never rendering `-` or a 40-character hash in the rendered table

#### Scenario: [ERR-STATE-01] Boundary schema validation rejects corrupted JSON, unsupported schemaVersion, or invalid field types
- GIVEN a `.scratch/<feature-slug>/state.json` containing truncated/invalid JSON, an unsupported `schemaVersion` (such as `99` or `"2"`), non-mapping `phases` or `tickets`, phase keys outside `"1"`..`"8"`, negative `fixLoopCount`, non-list `blockers`, or a malformed non-hexadecimal `commitSha` injection string (such as `"abc; rm -rf /"`)
- WHEN `load_state()` validates the on-disk file at the module boundary
- THEN `load_state()` MUST raise a typed `StateValidationError` naming the offending file path and schema field
- AND `load_state()` MUST NOT silently overwrite, truncate, or discard the corrupted `state.json` file

#### Scenario: [ERR-STATE-02] Atomic write IO or permission failure preserves prior state.json cleanly
- GIVEN an existing valid `.scratch/<feature-slug>/state.json` residing in a read-only directory (`chmod 555`) or encountering an `OSError` during temporary file creation or `os.replace()`
- WHEN `save_state()` attempts to persist an updated `FeatureState`
- THEN `save_state()` MUST fail cleanly with a structured `StatePersistenceError` (or `OSError`), remove any partially written temporary file, and leave the pre-existing `state.json` byte-for-byte intact

#### Scenario: [EDGE-STATE-01] Concurrent claim conflict guard and idempotent re-resolution across short and full SHAs
- GIVEN a feature `state.json` where Ticket `01` is `resolved` with a full 40-character `commitSha` and Ticket `02` is `in-progress` with `claimedBy` populated
- WHEN `resolve` is re-invoked for Ticket `01` using the equivalent 7-character short SHA, AND `claim` is invoked concurrently for Ticket `02` (or Ticket `01`)
- THEN re-resolving Ticket `01` with the matching commit MUST succeed idempotently without modifying `resolvedAt` or appending duplicate entries to `reviewedCommits`
- AND attempting to claim already `in-progress` Ticket `02` or `resolved` Ticket `01` MUST raise a typed `StateConflictError` (exiting non-zero via CLI) without mutating `state.json` or ticket frontmatter

#### Scenario: [EDGE-STATE-02] Deterministic SHA normalization fallback outside Git repositories and rejection of ambiguous or non-commit refs
- GIVEN either (a) a non-Git directory containing a synthetic valid hexadecimal commit SHA (`^[0-9a-fA-F]{7,40}$`, e.g., `a1b2c3d` or `deadbeef0123456789abcdef0123456789abcdef`) where `git rev-parse` exits non-zero, OR (b) a Git repository given a non-hex string (`not-a-sha!`), an overly short/ambiguous hex prefix (`abc`), or a valid Git tree/blob object SHA that fails `git rev-parse --verify <ref>^{commit}`
- WHEN `normalize_commit_sha()` processes the input reference
- THEN in the non-Git directory validated 7–40 character hexadecimal strings MUST normalize to lowercase cleanly without subprocess crashes
- AND in a Git repository non-hexadecimal strings, ambiguous/too-short prefixes, and non-commit object hashes MUST be rejected with a typed `StateValidationError`

#### Scenario: [EDGE-STATE-03] Coexisting state.json takes strict precedence over stale legacy session.json without re-migration
- GIVEN a feature directory `.scratch/<feature-slug>/` where BOTH an up-to-date `state.json` v2 (`activePhase: "code-review"`, Phase 5 `✅ completed`) AND a stale legacy `session.json` (`activePhase: "implementation"`, `phaseOverrides: {"5": "⬜ pending"}`) exist on disk
- WHEN `load_state()` loads the feature state
- THEN `load_state()` MUST read exclusively from `state.json`, preserving `activePhase: "code-review"` and Phase 5 `✅ completed`
- AND `load_state()` MUST NOT merge stale fields from `session.json` or mutate either `session.json` or `state.json`

### Requirement: Comma-Safe Blocker Extraction and ID-Only Ticket Template
The local ticket template `skills/to-tickets/resources/ticket-template-local.md` MUST specify an ID-only `**Blocked by:**` contract (`01, 02` or `None`, prohibiting embedded human-readable ticket titles inside blocker lists) while strictly preserving all existing template integrity metadata keys enforced by `ManifestValidator.validate_ticket_templates()` and `ManifestValidator.validate_upstream_ticket_standards()` (`**Status:**`, `**Context:**`, `**Seam:**` with `#symbol` and prohibiting broad directories, `**Must Not Touch:**`, `**Verification:**` with `-t`/`-k` and prohibiting broad test suites, `**Guardrails:**`, `## Completion Protocol`, and zero `## Ready-to-Run Starter Prompt` sections; the Track B Cohesive Slice Sizing change remains out of scope). The DAG engine (`scripts/agy_matt/dag.py`, exposing `parse_ticket_blockers()`, `validate_dag()`, `topological_sort_tickets()`, `compute_active_frontier()`, and `DagCycleError`) MUST implement comma-safe structured ID extraction so that both canonical ID-only blocker lines AND legacy `NN: Title, with comma` strings parse strictly to their authoritative ticket IDs without splitting prose commas into false `[ERR-DAG-ORPHAN]` tokens. The DAG engine MUST normalize empty sentinels (`none`, `null`, `n/a`, `na`, `unblocked`, `frontier`, `[]`, `-`) to `[]`, preserve single-token non-numeric slug identifiers (`^[A-Za-z0-9_-]+$`), retain non-fatal `[ERR-DAG-ORPHAN]` warnings for genuinely missing blocker references, and enforce Kahn's Algorithm topological cycle detection and case-insensitive self-reference rejection (`DagCycleError` / `[ERR-DAG-CYCLE]`).

#### Scenario: [DAG-PARSE-01] ID-only Blocked by template contract and canonical ID parsing
- GIVEN `skills/to-tickets/resources/ticket-template-local.md` and ticket markdown files declaring `**Blocked by:** 01, 02` and `**Blocked by:** None`
- WHEN inspecting `ticket-template-local.md`, running `ManifestValidator.validate_ticket_templates()` + `validate_upstream_ticket_standards()`, and executing `parse_ticket_blockers()` and `validate_dag()`
- THEN `ticket-template-local.md` MUST instruct authors and agents to write ID-only `**Blocked by:**` values (`01, 02` or `None`) without inline ticket titles while passing all existing `ManifestValidator` template contract checks
- AND `parse_ticket_blockers()` MUST return `["01", "02"]` and `[]` respectively with zero orphan warnings

#### Scenario: [DAG-PARSE-02] Comma-safe structured ID extraction on legacy titled blocker lines containing commas
- GIVEN legacy ticket frontmatter containing `**Blocked by:** 01: State Store, Lazy Migration, and SHA Normalization, 02: Pure Renderer (ADR 0054)` or multi-line bullets `- 01: Core, Alpha\n- 02: Beta, Gamma`
- WHEN `parse_ticket_blockers()` and `validate_dag()` parse the ticket dependencies
- THEN `parse_ticket_blockers()` MUST extract strictly `["01", "02"]` using structured ID boundary parsing rather than naive `.split(",")`
- AND `validate_dag()` MUST emit zero false `[ERR-DAG-ORPHAN]` warnings for prose fragments like `Lazy Migration` or `and SHA Normalization`

#### Scenario: [ERR-DAG-PARSE-01] Kahn topological cycle detection and case-insensitive slug or numeric self-reference rejection
- GIVEN a ticket graph containing either a multi-ticket cycle (`01` blocked by `02`, `02` blocked by `01`) or a direct self-reference (`03` blocked by `03`, or non-numeric slug `CORE` blocked by `core`)
- WHEN `validate_dag()` or `topological_sort_tickets()` evaluates the graph
- THEN Kahn's Algorithm MUST detect the cycle or self-reference, return `is_valid = False` (or raise `DagCycleError` tagged `[ERR-DAG-CYCLE]` when `raise_on_cycle=True`), and list the exact cyclic ticket identifiers without infinite loops

#### Scenario: [EDGE-DAG-PARSE-01] Sentinel normalization, duplicate ID deduplication, and genuine non-fatal orphan warning
- GIVEN blocker inputs containing sentinel strings (`None`, `null`, `n/a`, `na`, `unblocked`, `frontier`, `[]`, `-`), duplicate notations for the same ticket (`01, #1, ticket-01`), and a genuinely non-existent ticket reference (`99`)
- WHEN `parse_ticket_blockers()` and `validate_dag()` process the ticket set
- THEN sentinel inputs MUST normalize to `[]`, duplicate notations MUST deduplicate deterministically in first-seen order to `["01"]`, and genuinely non-existent blocker `99` MUST emit a non-fatal `[ERR-DAG-ORPHAN]` warning while keeping `is_valid = True` when the DAG is acyclic

### Requirement: Unified Plugin CLI and Thin Backward-Compatible Shims
The plugin MUST provide a single executable **Unified Plugin CLI** at `scripts/agy-matt` backed by `scripts/agy_matt/cli.py` (and `scripts/agy_matt/phase.py` for phase evaluation updates) exposing 8 canonical subcommands: `spawn`, `claim`, `resolve`, `report`, `render`, `reconcile`, `spec`, and `status`. All subcommands MUST bootstrap Python imports strictly from the plugin's own `scripts/agy_matt/` namespace regardless of caller working directory, preserve sanitized worker stdout (suppressing downstream `/implement` or `/code-review` starter briefs on single-ticket `resolve` and emitting the conspicuous `🛑 STOP TURN` banner on `report`), and persist state changes atomically through `state.json` followed by pure unidirectional `task-graph.md` rendering. Existing shell entrypoints (`scripts/resolve-ticket.sh`, `scripts/claim-ticket.sh`, `scripts/report-phase.sh`, `scripts/implement-spawn.sh`, and `scripts/verify-spec.sh`) MUST be converted into thin backward-compatible delegating shims (`0755`, `#!/usr/bin/env bash`, `set -euo pipefail`) routing cleanly to `scripts/agy-matt` without pre-truncating commit SHAs in Bash and preserving documented CLI flags and exit code semantics for existing callers (`spawn` routes to the existing single-wave spawn engine without Track B multi-wave/inactivity changes, while decoupling it from pruned regex patchers and consumer `scripts/internal/` shadowing). Furthermore, global installation (`scripts/install.sh --global` and `./install.sh --global`) MUST create or update a `~/.local/bin/agy-matt` symlink pointing to the installed `scripts/agy-matt` executable whenever `~/.local/bin` is writable or creatable, emitting a non-fatal advisory warning rather than failing installation if `~/.local/bin` cannot be written.

#### Scenario: [CLI-01] Unified scripts/agy-matt subcommand dispatch across all eight canonical subcommands
- GIVEN an executable `scripts/agy-matt` in either the `agy-matt` source repository or `<consumer>/.agents/plugins/agy-matt/scripts/agy-matt`
- WHEN invoked for each canonical subcommand (`claim`, `resolve`, `report`, `render`, `reconcile`, `spec`, `status`, and `spawn --help` / dispatch) against a valid `.scratch/<feature-slug>/` feature workspace
- THEN every subcommand MUST execute via `scripts/agy_matt/cli.py` with exit code `0`, perform atomic `state.json` and frontmatter updates where applicable, re-render `task-graph.md` unidirectionally, and `status` MUST output a deterministic summary (supporting `--json`) of active phase, ticket progress, and active frontier

#### Scenario: [CLI-02] Thin backward-compatible shell shims preserve existing CLI flags and full SHA fidelity
- GIVEN legacy caller invocations against `scripts/resolve-ticket.sh 01 <40-char-sha>`, `scripts/resolve-ticket.sh --render-dashboard`, `scripts/claim-ticket.sh 01` / `--unclaim`, `scripts/report-phase.sh code-review PASS`, `scripts/implement-spawn.sh --help`, and `scripts/verify-spec.sh --validate <spec> --strict`
- WHEN each thin shim executes
- THEN each shim MUST retain `0755` permissions, `#!/usr/bin/env bash`, and `set -euo pipefail`, and delegate cleanly to `scripts/agy-matt` preserving existing flag compatibility, exit codes, sanitized single-ticket output, and `🛑 STOP TURN` banners
- AND `scripts/resolve-ticket.sh` MUST forward the un-truncated commit reference so `scripts/agy_matt/state.py` stores the canonical 40-character SHA in `state.json` rather than pre-truncating to 7 characters in Bash

#### Scenario: [CLI-03] Global installer creates ~/.local/bin/agy-matt symlink with non-fatal fallback on unwritable bin directory
- GIVEN an operator executing `scripts/install.sh --global` or `./install.sh --global`
- WHEN `$HOME/.local/bin` is writable (or creatable) versus when `$HOME/.local/bin` is read-only (`chmod 555`) or unwritable
- THEN in the writable case the installer MUST create or refresh the executable symlink `$HOME/.local/bin/agy-matt -> <global-plugin-dir>/scripts/agy-matt` and exit `0`
- AND in the unwritable case the installer MUST emit a non-fatal advisory warning to `stderr` noting how to add `agy-matt` to `PATH` and MUST still complete global plugin installation with exit code `0`

#### Scenario: [CLI-04] Phase evaluation reporting updates state.json atomically and renders clean Phase 5-7 rows with STOP TURN banner
- GIVEN a feature workspace where all implementation tickets are resolved and `scripts/agy-matt report` (backed by `scripts/agy_matt/phase.py`) is invoked with `code-review --start`, `code-review FAIL --findings "Missing guard"`, `code-review PASS --remediated --commit-sha <sha>`, `pr --start`, and `pr PASS`
- WHEN each phase transition executes
- THEN `scripts/agy_matt/phase.py` MUST atomically update `phases["5"|"6"|"7"]` (`status`, `verdict`, `fixLoopCount`, `deliverable`, `updatedAt`) and `activePhase` in `state.json`, re-render `task-graph.md` unidirectionally so every Stage III row (including Phase 7 `Pull Request & Sync`) has exact header-aligned column counts (never 9 columns and never swapped Status/Deliverable cells), and emit the conspicuous `🛑 STOP TURN` banner to `stdout`

#### Scenario: [ERR-CLI-01] Unknown subcommand, invalid phase or verdict, missing required arguments, or mutually exclusive flags fail fast
- GIVEN invocations of `scripts/agy-matt unknown-cmd`, `scripts/agy-matt resolve 01` (missing commit SHA), `scripts/agy-matt report invalid-phase PASS`, `scripts/agy-matt report code-review MAYBE`, or `scripts/agy-matt resolve --auto --step`
- WHEN `scripts/agy_matt/cli.py` validates CLI arguments
- THEN the CLI MUST reject the invocation with a non-zero exit code (`1` or `2`), print an actionable usage diagnostic to `stderr` without printing a `🛑 STOP TURN` banner, and leave `state.json`, ticket files, and `task-graph.md` unmutated

#### Scenario: [EDGE-CLI-01] Symlinked ~/.local/bin/agy-matt invocation from nested consumer subdirectory resolves plugin and workspace roots cleanly
- GIVEN `~/.local/bin/agy-matt` symlinked to `~/.gemini/config/plugins/agy-matt/scripts/agy-matt` and an operator running `agy-matt status` or `agy-matt render` with `cwd` inside `<consumer-project>/packages/web/src/` where `<consumer-project>/.scratch/<feature-slug>/` exists
- WHEN `scripts/agy-matt` resolves its own canonical script path via symlink dereferencing
- THEN it MUST load Python modules strictly from `~/.gemini/config/plugins/agy-matt/scripts/agy_matt/` while discovering `<consumer-project>` as the workspace root containing `.scratch/<feature-slug>/`

### Requirement: Consumer Workspace Script-Drift Detection in Installer and Verifier
Both `scripts/install.sh` (during single-project and `--update-projects` consumer installations) and `scripts/enable-in-project.sh --verify` MUST inspect the target consumer workspace root for stale legacy plugin scripts residing outside `.agents/plugins/agy-matt/`—specifically `<project>/scripts/internal/resolve_ticket.py`, `<project>/scripts/internal/verify_integrity.py`, `<project>/scripts/internal/implement_spawn.py`, and `<project>/scripts/internal/report_phase.py`. This check MUST skip self-hosting authoring checkouts of `agy-matt` itself (identified by root `plugin.json` declaring `"name": "agy-matt"`). Whenever one or more stale legacy script copies exist outside `.agents/plugins/agy-matt/` in a consumer workspace, the installer or verifier MUST emit an explicit, actionable `[DRIFT-WARNING]` diagnostic listing every stale relative path and instructing the operator to remove the shadowed copies and invoke `.agents/plugins/agy-matt/scripts/agy-matt`, without automatically deleting files outside `.agents/plugins/agy-matt/`.

#### Scenario: [DRIFT-01] Actionable drift warning emitted when consumer workspace has stale scripts/internal copies
- GIVEN a consumer project workspace with `.agents/plugins/agy-matt/` installed that also contains stale legacy copies at `<project>/scripts/internal/resolve_ticket.py` and `<project>/scripts/internal/verify_integrity.py` outside `.agents/plugins/agy-matt/`
- WHEN `scripts/enable-in-project.sh <project> --verify` or `scripts/install.sh <project>` executes
- THEN the command MUST detect both stale files and emit a `[DRIFT-WARNING]` diagnostic naming `scripts/internal/resolve_ticket.py` and `scripts/internal/verify_integrity.py` alongside remediation guidance referencing `.agents/plugins/agy-matt/scripts/agy-matt`
- AND the command MUST NOT delete or modify any files residing outside `.agents/plugins/agy-matt/`

#### Scenario: [ERR-DRIFT-01] Broken legacy symlink or unreadable scripts/internal directory handled safely without crashing verification
- GIVEN a consumer project workspace where `<project>/scripts/internal/resolve_ticket.py` is a dangling symlink OR `<project>/scripts/internal/` has revoked read permissions (`chmod 000`)
- WHEN `scripts/enable-in-project.sh <project> --verify` runs consumer script-drift inspection
- THEN dangling symlinks matching stale legacy filenames MUST be flagged in `[DRIFT-WARNING]` and permission-denied directories MUST emit a non-crashing diagnostic advisory without aborting verification with an unhandled shell error

#### Scenario: [EDGE-DRIFT-01] Authoring repository and clean consumer workspaces produce zero false-positive drift warnings
- GIVEN either the `agy-matt` authoring source repository (root `plugin.json` declaring `"name": "agy-matt"` with legitimate `scripts/internal/` files) OR a clean consumer workspace containing only its own unrelated `scripts/internal/app_helper.py` alongside `.agents/plugins/agy-matt/`
- WHEN `scripts/enable-in-project.sh <target> --verify` executes
- THEN the verifier MUST emit zero `[DRIFT-WARNING]` notices and report a healthy plugin installation with exit code `0`
