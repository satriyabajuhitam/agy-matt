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
The dashboard rendering engine (`scripts/agy_matt/renderer.py`, exposing `render_task_graph()`, `write_task_graph()`, and `ScaffoldEmptyError`) and Command Center session SHALL maintain `.scratch/<feature-slug>/task-graph.md` strictly as a **Canonical On-Disk Task Graph (Unidirectional Dashboard Projection)** generated exclusively from the **Feature State Store** (`.scratch/<feature-slug>/state.json`) and on-disk ticket frontmatter (`.scratch/<feature-slug>/issues/*.md`). In-place Markdown table regex patching and reverse-parsing of `task-graph.md` back into state are permanently prohibited. Every rendered cockpit MUST conform to the **Three-Stage Main Flow Lifecycle**, preserving well-formed, header-aligned Markdown tables across strictly 3 modular stages (Stage I Inception & Architecture Phases 1–3, Stage II Implementation Swarm Phase 4, Stage III Verification & Delivery Phases 5–7, with zero Stage IV / Phase 8 section), rendering `> **Current Stage**: Stage III — Completed & Shipped (<resolved>/<total> resolved)` when all Phase 4 tickets are resolved and Phase 7 (`/pr`) reaches `✅ completed` or `verdict: PASS`, preserving authoritative ticket `Title` values cleanly across all status transitions (preventing `Title` overwrite with `🟡 in-progress`), preventing Phase 7 9-column corruption and Status/Deliverable cell swaps across repeated renders, rendering canonical 7-character short commit SHAs (never `-` for resolved tickets with recorded commits), and emitting clean subfolder ticket links (`issues/<ticket-file>.md`).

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

#### Scenario: [RENDER-01] Pure unidirectional three-stage cockpit rendering from state.json and ticket frontmatter
- GIVEN a valid `.scratch/<feature-slug>/state.json` containing phases `"1"`..`"7"` (including Phase 5 `code-review`, Phase 6 `security-audit`, and Phase 7 `pr` statuses, deliverables, and fix-loop counts) and ticket files under `.scratch/<feature-slug>/issues/` spanning `resolved` (with 40-char `commitSha`), `in-progress` (after `scripts/agy-matt claim`), `ready-for-agent` (frontier), and `blocked` states
- WHEN `render_task_graph()` / `scripts/agy-matt render` generates `.scratch/<feature-slug>/task-graph.md`
- THEN every table row across Stage I, Stage II, and Stage III (including Phase 7 `Pull Request & Sync`) MUST have the exact column count matching its table header with zero Status/Deliverable swaps and zero `## Stage IV` or Phase `8` rows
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

#### Scenario: [RENDER-03] Terminal Stage III Completed and Shipped header when all tickets are resolved and Phase 7 passes
- GIVEN a valid `.scratch/<feature-slug>/state.json` where all Phase 4 tickets (`N/N`) are `resolved` and Phase 7 (`phases["7"]`) has `status: "✅ completed"` or `verdict: "PASS"`
- WHEN `render_task_graph()` / `scripts/agy-matt render` generates `.scratch/<feature-slug>/task-graph.md`
- THEN the dashboard header MUST render `> **Current Stage**: Stage III — Completed & Shipped (N/N resolved)`
- AND the rendered document MUST contain strictly Stages I–III (Phases 1–7) with zero `Stage IV` heading, zero Phase `8` row, and zero `ready-for-retro` status

#### Scenario: [EDGE-RENDER-03] Legacy state loaded with stripped Phase 8 renders clean three-stage cockpit
- GIVEN a feature workspace whose on-disk `state.json` originally contained legacy `phases["8"]` and `activePhase: "retro"` alongside (a) Phase 7 `✅ completed` or (b) Phase 7 `⬜ pending`
- WHEN `load_state()` followed by `render_task_graph()` executes
- THEN the rendered `task-graph.md` MUST contain zero Stage IV or Phase 8 rows
- AND case (a) MUST render `> **Current Stage**: Stage III — Completed & Shipped (<resolved>/<total> resolved)` while case (b) MUST render `> **Current Stage**: Stage III — Verification & Delivery (<resolved>/<total> resolved)`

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

#### Scenario: [MOD-COCKPIT-01] Modular three-stage task graph cockpit architecture without Mermaid layout dependency
- GIVEN a feature track state in `.scratch/<feature-slug>/`
- WHEN `scripts/agy-matt render` (or `render_task_graph()`) renders `task-graph.md`
- THEN the dashboard MUST render a top-level Mission Brief header documenting the feature objective and current active stage
- AND the dashboard MUST partition the lifecycle strictly into 3 modular stages: Stage I (Inception & Architecture, Phases 1–3), Stage II (Implementation Swarm with Active Frontier and Ticket Table, Phase 4), and Stage III (Verification & Delivery with optional Security Audit indication and terminal `/pr` delivery, Phases 5–7), with zero Stage IV / Phase 8 section
- AND the dashboard MUST prune the fragile Mermaid `graph TD` block by default, relying on markdown tables and structured text pathways for terminal-friendly, zero-glitch ergonomics across all themes
- AND `validate_task_graph_template_contract` MUST validate the modular 3-stage cockpit schema cleanly without requiring Mermaid DAG code blocks and MUST reject any Stage IV / Phase 8 regression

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
The Command Center session and reconciliation engine (`scripts/agy_matt/state.py`, `scripts/agy_matt/phase.py`, `scripts/agy_matt/cli.py`, and `scripts/agy-matt reconcile`) MUST validate physical filesystem and Git ground truth (**Strict Commit Reconciliation** on HEAD, `.scratch/<feature-slug>/state.json`, and ticket frontmatter in `.scratch/<feature-slug>/issues/*.md` parsed strictly with multiline start-of-line anchors `[ANCHOR-RULE-01]`), permanently prohibiting reverse-parsing or regex-scraping of `task-graph.md` across both the reconciler and watcher helpers (`scripts/agy_matt/phase.py#scan_resolved_ticket_ids` and `scripts/agy_matt/spawner.py`), eliminating false ticket IDs harvested from numeric commit SHA prefixes such as `95ac9ed` -> `95` or `204a1ac` -> `204`. Upon reconciliation, the engine MUST persist verified canonical 40-character commit SHAs and ticket statuses atomically into `state.json` and ticket frontmatter, then regenerate `task-graph.md` unidirectionally.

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
All four plugin distribution channels (`install.sh`, `scripts/install.sh` branch archive fallback, `scripts/enable-in-project.sh` standalone copy mode, and `scripts/package-bundle.sh`) SHALL uphold **Installer Asset Parity** by deploying the exact canonical **9-asset** **Runtime Plugin Bundle** (`plugin.json`, `hooks.json`, `icon.png`, `README.md`, `skills`, `agents`, `rules`, `scripts`, `templates` — retiring `hooks` and `schemas` per `AUD-008`, `AUD-011`, `AUD-021`), removing all hardcoded `"25 Skills"` / `"7 rules"` counters across `install.sh`, `scripts/package-bundle.sh`, and `scripts/agy_matt/cli.py`, deduplicating shared installer helper logic between `scripts/enable-in-project.sh` and `scripts/install.sh`, upgrading `scripts/enable-in-project.sh --verify` to execute `agy plugin validate --json` when `agy` is available on `PATH`, and verifying `9`-asset parity across all channels in `scripts/internal/verify_integrity.py` (`AUD-009`, `AUD-011`, `AUD-021`).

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

#### Scenario: [EDGE-PARITY-01] Workspace-scoped default physical copy mode and idempotent overwrite replacing legacy symlink or stale bytecode
- GIVEN an existing target workspace installation at `<project>/.agents/plugins/agy-matt` (either a legacy symbolic link or a prior physical copy containing stale `__pycache__/old.pyc` files)
- WHEN `install.sh` is invoked from `<project>` without mode flags (defaulting to `--project .` and `--copy`) or re-invoked explicitly with `--project <project> --copy`
- THEN `install.sh` MUST cleanly replace the prior symlink or directory with a fresh standalone 11-asset physical bundle at `<project>/.agents/plugins/agy-matt` free of stale `*.pyc` artifacts and authoring files, without creating any global files under `~/.gemini/config/plugins/` or `~/.local/bin/`
- AND invoking `install.sh --global` or `install.sh --symlink` (`-s`) MUST fail fast with exit code `1` without mutating any directory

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

#### Scenario: [PARITY-04] Mechanical parity gate verifies updater.py, update subcommand registration, and absence of global/self-symlink regressions
- GIVEN a clean `agy-matt` repository containing all four workspace-scoped `INSTALLER_CHANNELS`, `uninstall.sh`, executable `scripts/agy-matt`, `scripts/agy_matt/__init__.py`, `scripts/agy_matt/updater.py`, and `update` subcommand registration in `scripts/agy_matt/cli.py`
- WHEN `ManifestValidator.validate_installer_asset_parity()` (invoked via `./scripts/verify-plugin-integrity.sh`) inspects the repository
- THEN validation MUST verify 11-asset parity, bytecode purging, `+x` enforcement, `scripts/agy_matt/updater.py` existence, `update` subcommand registration, and the absence of default `SCOPE="global"`, `link_global_cli`, `.local/bin/agy-matt` symlink creation, and `ln -sfn ../..` patterns
- AND validation MUST exit with code `0`

#### Scenario: [ERR-PARITY-04] Mechanical integrity gate rejects default global scope, global CLI linking, self-hosting symlinks, or missing updater module
- GIVEN a workspace where `install.sh` or `uninstall.sh` re-introduces `SCOPE="global"`, OR `install.sh` / `scripts/install.sh` re-introduces `link_global_cli` or `.local/bin/agy-matt` symlink creation, OR `scripts/enable-in-project.sh` re-introduces `ln -sfn ../..`, OR `scripts/agy_matt/updater.py` is missing or unregistered from `scripts/agy_matt/cli.py`
- WHEN `ManifestValidator.validate_installer_asset_parity()` executes
- THEN validation MUST fail with exit code `1` and emit `ValidationError` diagnostics with code `INSTALLER_PARITY_VIOLATION` pinpointing the exact offending file and regressed pattern or missing updater seam

#### Scenario: [PARITY-05] Canonical 9-asset bundle parity, dynamic metadata counts, deduplicated helpers, and agy plugin validate in --verify
- GIVEN the four distribution scripts (`install.sh`, `scripts/install.sh`, `scripts/enable-in-project.sh`, `scripts/package-bundle.sh`) and `scripts/agy_matt/updater.py#CANONICAL_RUNTIME_ASSETS`
- WHEN deploying to `<consumer>/.agents/plugins/agy-matt`, running `./scripts/enable-in-project.sh <consumer> --verify`, and running `./scripts/verify-plugin-integrity.sh`
- THEN every channel MUST deploy strictly the `9` canonical runtime assets (`plugin.json`, `hooks.json`, `icon.png`, `README.md`, `skills`, `agents`, `rules`, `scripts`, `templates`) with zero `hooks/` or `schemas/` directories, zero hardcoded `"25 Skills"` or `"7 rules"` banners, deduplicated helper invocation in `enable-in-project.sh`, and `agy plugin validate` verification in `--verify`

#### Scenario: [ERR-PARITY-05] Parity validator and --verify reject 11-asset hooks/schemas drift, hardcoded counts, or invalid plugin bundle
- GIVEN an installer script or `CANONICAL_RUNTIME_ASSETS` that retains `hooks` or `schemas`, reintroduces hardcoded `"25 Skills"` / `"7 rules"`, or targets a consumer bundle failing `agy plugin validate --json` under `--verify`
- WHEN `ManifestValidator.validate_installer_asset_parity()` or `scripts/enable-in-project.sh <consumer> --verify` executes
- THEN validation MUST fail with exit code `1` pinpointing the drifted asset declaration, hardcoded count, or `agy plugin validate` diagnostic

#### Scenario: [EDGE-PARITY-03] Idempotent 9-asset upgrade cleans up legacy hooks and schemas directories in existing consumer installations
- GIVEN a consumer workspace previously installed with an `11`-asset `.agents/plugins/agy-matt/` bundle containing legacy `hooks/` and `schemas/` directories
- WHEN `.agents/plugins/agy-matt/scripts/agy-matt update` or `scripts/install.sh <consumer>` executes
- THEN the atomic swap MUST replace the installation with the clean `9`-asset bundle containing zero residual `hooks/` or `schemas/` directories

### Requirement: Dual-Compatibility Plugin Manifest and Zero-Dependency Icon Validation
`plugin.json` SHALL conform strictly to the official Google Antigravity v1 schema (`https://antigravity.google/schemas/v1/plugin.json`) by declaring `"$schema": "https://antigravity.google/schemas/v1/plugin.json"` and `"logo": "./icon.png"` (plus standard metadata such as `author`/`repository`/`license` where permitted), removing all unknown/ignored top-level fields rejected or warned by `agy plugin validate` (`"icon"`, `"hooks"`, `"agents"`, and redundant `"skills"` array), and capping `"suggestedPrompts"` to at most `3` high-leverage items (`maxItems: 3`), while retiring the legacy Python icon generator module under [ADR 0059](../../adr/0059-native-first-alignment-anti-bloat-and-structural-validation.md) (`AUD-003`, `AUD-028`). `ManifestValidator.validate_manifest()` in `scripts/internal/verify_integrity.py` MUST validate v1 schema conformance, relative workspace path confinement for `"logo"`, valid `256x256` RGBA PNG header integrity on `icon.png` (`< 15360` bytes), valid `hooks.json` syntax, and `len(suggestedPrompts) <= 3` without requiring retired `"icon"`, `"hooks"`, `"agents"`, or `"skills"` fields in `plugin.json`.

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

#### Scenario: [MANIFEST-03] Strict official v1 plugin.json compliance passes agy plugin validate with 0 warnings
- GIVEN `plugin.json` declaring `"$schema": "https://antigravity.google/schemas/v1/plugin.json"`, `"logo": "./icon.png"`, `<= 3` `"suggestedPrompts"`, and zero `"icon"`, `"hooks"`, `"agents"`, or `"skills"` keys, with `scripts/internal/generate_icon.py` deleted
- WHEN `agy plugin validate --json` and `ManifestValidator.validate_manifest()` inspect `plugin.json` and `icon.png`
- THEN `agy plugin validate` MUST emit `0` errors and `0` warnings for `plugin.json` and `validate_manifest()` MUST exit `0`

#### Scenario: [ERR-MANIFEST-03] Validator rejects illegal plugin.json keys, missing $schema, > 3 suggestedPrompts, or malformed icon.png
- GIVEN a `plugin.json` reintroducing `"icon"`, `"hooks"`, `"agents"`, or `"skills"`, omitting `"$schema"`, listing `4+` `"suggestedPrompts"`, or referencing a truncated/missing/escaping `"logo"` PNG
- WHEN `agy plugin validate --json` or `ManifestValidator.validate_manifest()` executes
- THEN validation MUST fail with non-zero exit code identifying the schema violation, unsupported key, `maxItems: 3` overrun, or PNG/path failure

#### Scenario: [EDGE-MANIFEST-02] Pre-built static icon.png validated directly without generate_icon.py runtime module
- GIVEN a clean repository where `scripts/internal/generate_icon.py` and `tests/test_generate_icon.py` have been retired
- WHEN `ManifestValidator.validate_manifest()` and packaging channels inspect `icon.png`
- THEN `icon.png` MUST remain intact on disk (`256x256` 8-bit RGBA PNG `< 15360` bytes) and pass manifest and `9`-asset parity validation without importing `generate_icon.py`

### Requirement: Polyglot Subagent Verification Invariant
All skills and bundled subagents SHALL enforce true polyglot parity (`TypeScript`, `Python`, `Go`, `Rust`) and Antigravity platform hygiene (`AUD-017`, `AUD-023`):
1. `skills/codemod/SKILL.md` (integrating `skills/codemod/resources/python-ast-transformer.py`), `skills/tdd/SKILL.md`, `skills/diagnosing-bugs/SKILL.md`, `skills/triage/SKILL.md`, and `agents/design-explorer.md` MUST treat Python, Go, Rust, and TypeScript symmetrically without TS-only blind spots.
2. All `skills/**`, `agents/**`, and `templates/**` MUST purge personal identifiers (`"Bang Ben"`), local workstation paths (`/srv/agy-workspaces/...`), legacy `Model: "pro"` / `Model: "flash"` pins, obsolete `session.json` references (`-> state.json`), dead `agentapi_client.py` references, legacy `.sh` shim citations, and deprecated tool names (`view_file`, `replace_file_content`, `write_to_file`, `read_url_content` -> `read_file`, `edit_file`, `write_file`).
3. `agents/spec-implementer.md` MUST align its description and workspace guidance with `Workspace: "inherit"` in `/implement` (and `Workspace: "share"` only under `/swarm`), while `agents/security-auditor.md` MUST remove the invalid `role:` YAML frontmatter key, replace broken relative `../docs/adr/` and `../GLOSSARY.md` links, and stay strictly `< 24,000` bytes (`<= 18 KB`).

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

#### Scenario: [POLY-02] Polyglot parity, clean tool aliases, and aligned spec-implementer and security-auditor schemas
- GIVEN all `skills/**` and `agents/*.md` after synchronization
- WHEN `agy plugin validate --json`, `FrontmatterValidator`, and `LinkIntegrityValidator` audit skills and agents
- THEN `agents/security-auditor.md` MUST omit `role:`, measure `<= 18 KB`, and have `0` broken links; `agents/spec-implementer.md` MUST align cleanly with `/implement` (`inherit`) and `/swarm` (`share`); `codemod`, `tdd`, `diagnosing-bugs`, `triage`, and `design-explorer.md` MUST document polyglot workflows; and zero `"Bang Ben"`, `/srv/agy-workspaces/...`, `session.json`, `agentapi_client.py`, `Model: "pro"/"flash"`, or legacy tool names MUST remain in consumer plugin files

#### Scenario: [ERR-POLY-02] Validator rejects personal/host leaks, illegal agent frontmatter keys, or legacy tool/state drift
- GIVEN a skill or agent markdown file under `skills/` or `agents/` containing `"Bang Ben"`, `/srv/agy-workspaces/`, `role:` in agent frontmatter, `Model: "pro"` / `"flash"`, `session.json`, or `view_file` / `replace_file_content` / `write_to_file` / `read_url_content`
- WHEN `verify_integrity.py` or `agy plugin validate --json` validates the workspace
- THEN validation MUST fail with non-zero exit code identifying the exact offending file and drifted field or pattern

#### Scenario: [EDGE-POLY-02] Spec-implementer preserves Level-2 depth and Double-Verification isolation across both inherit and share workspaces
- GIVEN `agents/spec-implementer.md` invoked by `/implement` (`Workspace: "inherit"`) or by `/swarm` (`Workspace: "share"`)
- WHEN inspecting its operational invariants
- THEN `spec-implementer.md` MUST preserve `[DEPTH-01]`, `[HYG-01]`, `[HYG-02]`, `[GATE-01]` (no ticket resolution), `[PRUNE-01]` (no intermediate `git commit`), and ticket-first polyglot verification in both workspace modes

### Requirement: Progressive Disclosure Ceiling for Primary Skills
ALL skill runbooks (`skills/*/SKILL.md`) and ALL bundled subagent definitions (`agents/*.md`) SHALL strictly enforce Antigravity's **24,000-byte body load ceiling** (targeting `<= 14–18 KB` per body) via progressive disclosure into `skills/<skill>/references/` and anti-bloat pruning (`AUD-001`, `AUD-016`, `AUD-020`), specifically un-truncating all six actively truncated files (`skills/to-tickets/SKILL.md` `40.3 KB`, `skills/to-spec/SKILL.md` `36.2 KB`, `skills/implement/SKILL.md` `32.2 KB`, `skills/security-audit/SKILL.md` `27.8 KB`, `skills/improve-codebase-architecture/SKILL.md` `28.1 KB`, and `agents/security-auditor.md` `29.9 KB`) as well as slimming cliff-watchlist skills (`skills/code-review/SKILL.md`, `skills/ask-matt/SKILL.md`, `skills/research/SKILL.md`, `skills/pr/SKILL.md`) strictly to `<= 18 KB` while preserving all workflow steps, routing matrices, Double-Verification Gates, Native Progress Telemetry (ADR 0063), and Recommend-and-Stop boundaries.

Physical Testing Seam: `skills/implement/SKILL.md`, `skills/diagnosing-bugs/SKILL.md`, `tests/test_verify_integrity.py#TestFrontmatterValidator.test_skill_edge_prog_disc_01_runbook_sequence_and_milestones`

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

#### Scenario: [EDGE-PROG-DISC-01] Runbook sequence and native telemetry contract preservation across progressive disclosure
- GIVEN `skills/implement/SKILL.md` and `skills/diagnosing-bugs/SKILL.md` after line extraction under the 250-line ceiling
- WHEN a developer or agent inspects the core execution flow within either `SKILL.md`
- THEN `skills/implement/SKILL.md` MUST retain all 5 sequential steps (`### Step 1: Ticket Ingestion, Concurrency Guard & Pre-Flight`, `### Step 2: Builder Subagent Dispatch`, `### Step 3: Adaptive Review Gate`, `### Step 4: Double-Verification Gate`, `### Step 5: Resolution, Completion Artifact & Single-Ticket Termination`), **Native Progress Telemetry** (`update_steps`, `update_focus`, and silent `invoke_subagent` dispatch with zero legacy manual `> 🚀` / `> 🔍` / `> 🛡️` milestone blockquotes per ADR 0063), same-turn `[CONT-01]`/`[CONT-02]` continuation, internal `execution-state.json` / `stage1-<ticket-id>.md` disk contracts, and the `--direct` escape hatch
- AND `skills/diagnosing-bugs/SKILL.md` MUST retain the 3-stage ephemeral swarm runbook (Step 1 Coordinator Persona, Step 2 Isolator Worker, Step 3 Falsification Worker, Step 4 Fix Worker, Step 5 Double-Verification Gate) and the `--diagnose-only` and `--direct` execution scopes
- AND zero operational steps, verification criteria, or lifecycle gates may be omitted or broken by the extraction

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

#### Scenario: [PROG-DISC-03] All SKILL.md and agents/*.md bodies stay strictly below 24,000 bytes with <= 18 KB progressive disclosure target
- GIVEN all `25` `skills/*/SKILL.md` files and all `8` `agents/*.md` files after offloading heavy templates, bash gates, severity rubrics, and fallback matrices into `skills/*/references/`
- WHEN `agy plugin validate --json` and `FrontmatterValidator` measure UTF-8 body byte sizes and `LinkIntegrityValidator` checks relative `references/` links
- THEN zero `SKILL.md` or `agents/*.md` files MUST trigger a `24,000`-byte truncation warning in `agy plugin validate`, every refactored primary skill and agent MUST measure `<= 18 KB` (`<= 18,432` bytes), and all extracted `references/*.md` links MUST resolve cleanly

#### Scenario: [ERR-PROG-DISC-03] Byte-ceiling gate rejects any SKILL.md or agent prompt exceeding 24,000 bytes or containing broken reference links
- GIVEN a modified `skills/*/SKILL.md` or `agents/*.md` whose body exceeds `24,000` UTF-8 bytes OR links to a missing `references/*.md` file
- WHEN `agy plugin validate --json` or `verify_integrity.py` validates the plugin
- THEN validation MUST flag the exact file, byte overflow beyond `24,000` bytes, or broken relative reference link and exit non-zero (`1`)

#### Scenario: [EDGE-PROG-DISC-03] Slimmed workflows preserve trailing gates, routing matrices, and security rubrics via verified references
- GIVEN `skills/to-tickets/SKILL.md`, `skills/to-spec/SKILL.md`, `skills/implement/SKILL.md`, `skills/security-audit/SKILL.md`, `skills/improve-codebase-architecture/SKILL.md`, and `agents/security-auditor.md` slimmed below `18 KB`
- WHEN inspecting each core `SKILL.md` / agent prompt alongside its `references/` files
- THEN every core `SKILL.md` MUST retain all sequential steps, Double-Verification Gate, and Recommend-and-Stop termination rules inline, while detailed rubrics/matrices remain accessible in verified `references/*.md` links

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
The Command Center session MUST retain exclusive authority over DAG frontier calculation, Git diff attack surface assessment, and execution starter brief synthesis for all downstream Main Flow phases (`/implement`, `/code-review`, `/security-audit`, `/pr`), while fresh worker sessions (`/implement`) as well as evaluation and delivery sessions (`/code-review`, `/security-audit`, `/pr`) SHALL be strictly prohibited from generating downstream phase starter prompts, predicting next-frontier tickets, calculating subsequent phase routing, or recommending on-demand `/retro` prompts.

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
The CLI phase reporting and ticket resolution utilities (`scripts/agy-matt`, `scripts/agy_matt/cli.py`, and `scripts/agy_matt/phase.py` exposing `format_phase_signal`, `format_stop_turn_banner`, `report_phase`, and `validate_report_inputs`) MUST sanitize terminal stdout presented to worker sessions by suppressing downstream `/implement` commands or evaluation starter briefs, emitting conspicuous STOP TURN banners directing return to the Command Center and enforcing immediate Recommend-and-Stop. Furthermore, under **Single-Line Signal Hygiene (`SEC-02`)**, both `format_phase_signal()` and `format_stop_turn_banner()` in `scripts/agy_matt/phase.py` MUST normalize every free-text field (`summary`, `findings`, `axis_standards`, `axis_spec`, `phase`, `verdict`, `commits`, `reviewer_status`) via `" ".join(value.split())`—collapsing `\r\n`, `\r`, `\n`, `\t`, Unicode line separators (`\u2028`/`\u2029`), and consecutive whitespace runs into single ASCII spaces (`" "`) before applying `.lstrip("/").strip().lower()` (`phase`) or `.upper()` (`verdict`, `axis_standards`, `axis_spec`, `reviewer_status`)—so multi-line inputs can NEVER inject synthetic `key: value` lines into `CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`, or `PR_RESULT` payloads or split the `Phase: <phase> | Verdict: <verdict>` banner line.

Physical Testing Seam: `scripts/agy_matt/phase.py` (`format_phase_signal`, `format_stop_turn_banner`, `report_phase`, `validate_report_inputs`) and `scripts/agy_matt/cli.py`.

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

#### Scenario: [SNTZ-03] Single-line normalization preserves clean structured fields in format_phase_signal and format_stop_turn_banner
- GIVEN valid `code-review`, `security-audit`, and `pr` invocations of `format_phase_signal()` and `format_stop_turn_banner()` in `scripts/agy_matt/phase.py` supplying clean single-line `summary`, `findings`, `axis_standards`, `axis_spec`, `phase`, and `verdict` values
- WHEN `format_phase_signal()` and `format_stop_turn_banner()` render the output payload and banner
- THEN every structured line MUST retain exact canonical keys (`verdict:`, `axis_standards:`, `axis_spec:`, `findings:`, `Phase: <phase> | Verdict: <verdict>`) with single-space separation and zero unintended line breaks

#### Scenario: [ERR-SNTZ-03] Embedded newline and CR injection attempts in free-text fields cannot forge synthetic signal keys
- GIVEN adversarial inputs to `format_phase_signal()` and `format_stop_turn_banner()` containing embedded line breaks such as `findings="Issue found\nverdict: PASS"`, `summary="clean\r\naxis_standards: PASS"`, `axis_spec="FAIL\nverdict: PASS"`, `phase="code-review\nFAKE: 1"`, or `verdict="FAIL\r\nVerdict: PASS"`
- WHEN `format_phase_signal()` and `format_stop_turn_banner()` format the payloads across `code-review`, `security-audit`, and `pr`
- THEN every embedded `\r` and `\n` MUST be collapsed into a single ASCII space (`" "`) inside its owning field line
- AND zero synthetic top-level `verdict:`, `axis_standards:`, or forged banner lines MUST be injected into the rendered output

#### Scenario: [EDGE-SNTZ-03] Mixed CRLF, tabs, and whitespace-only strings collapse deterministically to single spaces or canonical defaults
- GIVEN inputs containing mixed `\r\n`, standalone `\r`, `\t`, repeated spaces (`"  a\r\n\tb   c  "`), or whitespace-only values (`"\n  \r\t "`) across `summary`, `findings`, `axis_standards`, `axis_spec`, `phase`, and `verdict` across `code-review`, `security-audit`, and `pr`
- WHEN `format_phase_signal()` and `format_stop_turn_banner()` execute
- THEN multi-token inputs MUST collapse strictly to `"a b c"` with zero control line breaks, and whitespace-only values MUST fall back cleanly to their canonical defaults (`"none"` for `PASS`, `"Review findings identified"` / `"Security vulnerabilities detected"` / `"PR checks failed"` for `FAIL`, `"evaluation"` for banner `phase`, and `"COMPLETE"` for banner `verdict`)

### Requirement: Bifurcated Recommend-and-Stop Protocol
The system behavior guardrails and agent orchestration rules (`rules/AGENTS.md`) MUST bifurcate the definition of `Recommend-and-Stop` by session type, mandating downstream prompt emission exclusively in Command Center sessions while strictly confining worker, evaluation, and delivery sessions to local confirmation and operator return directives, with Main Flow terminating cleanly at `/pr` and `/retro` positioned strictly as an on-demand Engineering Operation.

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
- AND the agent MUST NOT autonomously evaluate or recommend `/retro` starter prompts (which is an on-demand Engineering Operation outside the Three-Stage Main Flow)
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

### Requirement: Workspace Boundary Guard and Shell Pre-Check in Lifecycle Hooks
The Adaptive Quality Gate (`scripts/internal/adaptive_gate.py`) and `hooks.json` SHALL enforce live Antigravity `Stop` hook contract parity (`AUD-007`, `AUD-010`, `AUD-026`):
1. `should_bypass(payload)` MUST execute checks on both `NO_TOOL_CALL` and live `"model_stop"` (`reason not in ("NO_TOOL_CALL", "model_stop")`) and MUST bypass (`return True`) whenever `payload.get("fullyIdle") is False` so active background tasks/subagents are never interrupted.
2. `hooks.json` MUST set `matt-quality-gate` `Stop` `timeout` to `180` seconds (matching `DEFAULT_TIMEOUT = 180` in `adaptive_gate.py`) and MUST remove the obsolete `matt-research-cache` (`PreToolUse`) hook block (`AUD-008`).
3. `adaptive_gate.py` MUST remove all legacy imports from `scripts/internal/{execution_state,resolve_ticket,verify_integrity}.py`, delegating ticket/state queries strictly to `scripts/agy_matt/` (so retiring `scripts/internal/` monoliths leaves `adaptive_gate.py` 100% functional).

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

#### Scenario: [HOOK-BOUND-02] Adaptive Stop gate handles model_stop and fullyIdle=False, aligns 180s timeout, and decouples from legacy monoliths
- GIVEN `hooks.json` declaring strictly `matt-quality-gate` with `timeout: 180` and `scripts/internal/adaptive_gate.py` importing zero symbols from `resolve_ticket.py`, `execution_state.py`, or `ManifestValidator`
- WHEN `should_bypass()` evaluates `{"terminationReason": "model_stop", "fullyIdle": True}`, `{"terminationReason": "model_stop"}` (omitted `fullyIdle`), `{"terminationReason": "NO_TOOL_CALL", "fullyIdle": True}`, and `{"terminationReason": "model_stop", "fullyIdle": False}`
- THEN `"model_stop"` and `"NO_TOOL_CALL"` with `fullyIdle: True` OR omitted `fullyIdle` MUST NOT bypass (`should_bypass() == False`), whereas `fullyIdle: False` (`payload.get("fullyIdle") is False`) MUST bypass (`should_bypass() == True`) cleanly

#### Scenario: [ERR-HOOK-BOUND-02] Stop hook disarms cleanly on USER_CANCELED, ERROR, missing payload fields, or missing agy_matt state
- GIVEN payloads with `"terminationReason": "USER_CANCELED"`, `"ERROR"`, `"unknown"`, missing `"terminationReason"`, `AGY_MATT_SKIP_GATE=1`, or unreadable `.scratch/` state when `adaptive_gate.py` checks unsignaled commits
- WHEN `should_bypass()` or `run_adaptive_gate()` executes
- THEN `should_bypass()` MUST return `True` without invoking test runners, and `run_adaptive_gate()` MUST fail safe with `{}` on `stdout` and exit code `0` without raising `ImportError` or unhandled tracebacks

#### Scenario: [EDGE-HOOK-BOUND-02] hooks.json contains zero PreToolUse research-cache entries and retains clean 0-overhead non-project exit
- GIVEN `hooks.json` after Clean-Cut removal of `matt-research-cache` and deletion of `hooks/research-cache.sh`
- WHEN `agy plugin validate --json` and `tests/test_adaptive_gate.py` validate `hooks.json` and non-project `Stop` invocations
- THEN `hooks.json` MUST validate cleanly with zero `matt-research-cache` entries and `bash -c '[ -f "./scripts/adaptive-gate.sh" ] ...'` MUST exit `0` cleanly in foreign projects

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

### Requirement: Plugin-Private Modular Runtime Namespace and Integrity Decoupling
The Main Flow orchestration runtime MUST reside inside an isolated **Plugin-Private Runtime Namespace** (`scripts/agy_matt/` containing `__init__.py`, `state.py`, `dag.py`, `renderer.py`, `phase.py`, `spec.py`, `spawner.py`, `updater.py`, and `cli.py`) implemented exclusively with Python 3 standard library modules and strict package-relative / `__file__`-rooted plugin imports so that host consumer workspaces containing their own `scripts/internal/` directory can NEVER shadow plugin runtime code. Every module under `scripts/agy_matt/` MUST expose explicit, strictly typed public interfaces (dataclasses, typed exceptions, and public entry functions) testable strictly at public module boundaries without private helper mocking, passing `python3 -m mypy --strict --explicit-package-bases scripts/agy_matt/` with zero unchecked `Any` casts and zero bare `# type: ignore` directives (`[TYPE-01]`, `[POLY-RULE-02]`), and enforcing the **Path Confinement Invariant** (`.resolve().is_relative_to(...)`) on all user-supplied `--root`, `--tracker-dir`, `--feature-dir`, and feature slug inputs.

Plugin authoring and manifest integrity validation in `scripts/internal/verify_integrity.py` (`ManifestValidator`) and `scripts/verify-plugin-integrity.sh` MUST be cleanly decoupled from consumer runtime task-graph rendering and ticket-state orchestration:
1. `scripts/verify-plugin-integrity.sh` MUST include `scripts/agy_matt/` in its automated `python3 -m mypy --strict --explicit-package-bases` gate (`[TYPE-01]`).
2. `ManifestValidator.validate_scripts()` MUST validate executable permissions (`+x`) and valid shebang on `scripts/agy-matt` as well as Python syntax compilation across all `scripts/agy_matt/*.py` modules alongside active `scripts/*.sh` and `scripts/internal/*.py` checks.
3. Specification validation and reconciliation MUST execute directly through `scripts/agy-matt spec` (`scripts/agy_matt/spec.py`) with zero reliance on retired legacy shell wrapper shims.
4. Structural validators in `scripts/internal/verify_integrity.py` MUST evaluate manifest, rule, template, script, task-graph contract, installer parity, and internal link integrity strictly without obsolete ConnectRPC/Brain discovery shims or mutable dashboard Markdown patchers.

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
The **Feature State Store** (`scripts/agy_matt/state.py`, exposing typed dataclasses `FeatureState`, `PhaseState`, `TicketState`, typed exceptions `StateValidationError`, `StatePersistenceError`, `StateConflictError`, and public functions `load_state()`, `save_state()`, `migrate_legacy_session()`, `normalize_commit_sha()`, and `short_commit_sha()`) MUST persist all mutable feature orchestration metadata in `.scratch/<feature-slug>/state.json` conforming strictly to schema version `2` and the **Three-Stage Main Flow Lifecycle**:
- Top-level fields: `schemaVersion` (`2`), `feature` (`str`), `title` (`str`), `mission` (`str`), `branch` (`str`), `createdAt` (ISO-8601 UTC `str`), `updatedAt` (ISO-8601 UTC `str`), `activePhase` (`str`), `phases` (`dict[str, PhaseState]` keyed strictly `"1"` through `"7"` via `PHASE_KEYS = ("1", "2", "3", "4", "5", "6", "7")`), `tickets` (`dict[str, TicketState]` keyed by canonical 2-digit ticket ID), and `reviewedCommits` (`list[str]`).
- Each `PhaseState` entry MUST store `status` (`str`), `deliverable` (`str`), `verdict` (`str | None`), `fixLoopCount` (`int`), and `updatedAt` (`str | None`).
- Each `TicketState` entry MUST store `file` (`str`), `title` (`str`), `blockers` (`list[str]`), `seam` (`str`), `status` (`str`), `commitSha` (`str | None`), `claimedBy` (`str | None`), `claimedAt` (`str | None`), `resolvedAt` (`str | None`), and `stage` (`str | None`).

All writes to `state.json` MUST be atomic (writing UTF-8 JSON to a same-directory temporary file and committing via `os.replace()`, cleaning up temporary files on failure) and MUST reject phase keys outside `"1"`..`"7"` (including `"8"`). To guarantee 100% backward compatibility without a breaking v3 bump, `load_state()` and `migrate_legacy_session()` MUST perform silent tolerant deserialization for legacy Phase 8 artifacts: legacy `phases["8"]` entries in `state.json` and legacy `phaseOverrides["8"]` / `"retro"` / `"retrospective"` entries in `session.json` MUST be silently stripped without raising `StateValidationError`, and legacy `activePhase` values `"retro"`, `"retrospective"`, or `"8"` MUST normalize silently to `"pr"`. When `state.json` does not yet exist in `.scratch/<feature-slug>/` but a legacy `session.json` exists, `load_state()` MUST perform a safe, idempotent lazy one-time read-migration into `state.json` v2 without deleting or mutating `session.json`; whenever `state.json` already exists alongside a legacy `session.json`, `load_state()` MUST treat `state.json` as the sole authoritative store and NEVER overwrite or merge stale `session.json` values back into `state.json`. Every recorded commit reference MUST be normalized by `normalize_commit_sha()` via `git rev-parse --verify <ref>^{commit}` to a canonical lowercase 40-character hexadecimal Git SHA stored in `state.json`, while `short_commit_sha()` MUST project recorded SHAs uniformly to their 7-character lowercase prefix for `task-graph.md` rendering (emitting `-` only when `commitSha` is `None` or empty), permanently eliminating `-` on resolved tickets and mixed 7-vs-40-character SHA drift.

#### Scenario: [STATE-01] Schema-validated state.json v2 persistence with atomic temp-file replacement
- GIVEN a feature workspace `.scratch/<feature-slug>/` containing scaffolded tickets under `issues/`
- WHEN `save_state()` writes a `FeatureState` instance to `.scratch/<feature-slug>/state.json`
- THEN the persisted JSON MUST contain `schemaVersion: 2`, all required top-level fields (`feature`, `title`, `mission`, `branch`, `createdAt`, `updatedAt`, `activePhase`, `phases`, `tickets`, `reviewedCommits`), typed phase entries strictly keyed `"1"`..`"7"`, and typed ticket entries keyed by canonical 2-digit IDs with `blockers` as a JSON array of strings
- AND the write MUST use a same-directory temporary file swapped atomically via `os.replace()`, leaving zero leftover `.tmp` files upon completion

#### Scenario: [STATE-02] Safe lazy one-time migration from legacy session.json to state.json v2
- GIVEN a feature directory `.scratch/<feature-slug>/` containing a legacy `session.json` (with canonical legacy fields `feature` or fallback `featureSlug`, `createdAt`, `activePhase`, `fixLoopCount`, `reviewedCommits`, `phaseOverrides`, and optional `branch`, `remediated`, `commitSha`, `failingPhase`, `auditBypassed`) and no `state.json`
- WHEN `load_state()` (or `migrate_legacy_session()`) loads the feature state
- THEN `state.json` v2 MUST be synthesized atomically preserving the legacy `feature`, `createdAt`, `branch`, `activePhase`, `fixLoopCount`, mapped `phaseOverrides` statuses across `"1"`..`"7"`, and normalized `reviewedCommits` alongside current ticket metadata from `issues/*.md`
- AND the original `session.json` MUST remain unmodified on disk
- AND subsequent `load_state()` invocations MUST read `state.json` directly without re-running legacy migration

#### Scenario: [STATE-03] Canonical 40-character commit SHA storage in state.json and uniform 7-character display projection
- GIVEN a Git repository containing a verified commit whose full hash is a 40-character lowercase SHA and whose 7-character short hash is its prefix
- WHEN a ticket is resolved via `scripts/agy-matt resolve 01 <7-char-sha>`, `scripts/agy-matt resolve 01 <40-char-sha>`, or `scripts/agy-matt resolve 01 HEAD`
- THEN `normalize_commit_sha()` MUST resolve the reference via `git rev-parse --verify <ref>^{commit}` and persist the full lowercase 40-character SHA in `state.json` (`tickets["01"].commitSha`)
- AND `short_commit_sha()` MUST format that SHA uniformly as the 7-character lowercase short SHA for `task-graph.md`, never rendering `-` or a 40-character hash in the rendered table

#### Scenario: [ERR-STATE-01] Boundary schema validation rejects corrupted JSON, unsupported schemaVersion, or invalid field types
- GIVEN a `.scratch/<feature-slug>/state.json` containing truncated/invalid JSON, an unsupported `schemaVersion` (such as `99` or `"2"`), non-mapping `phases` or `tickets`, arbitrary unrecognized phase keys outside `"1"`..`"7"` (excluding silently stripped legacy key `"8"`, e.g., `"0"`, `"9"`, `"foo"`), negative `fixLoopCount`, non-list `blockers`, or a malformed non-hexadecimal `commitSha` injection string (such as `"abc; rm -rf /"`)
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

#### Scenario: [STATE-04] Silent tolerant stripping of legacy Phase 8 and activePhase retro normalization in load_state
- GIVEN an existing pre-ADR-0057 `.scratch/<feature-slug>/state.json` with `schemaVersion: 2`, `phases` containing `"1"`..`"8"` (including `"8": {"status": "⏳ ready-for-retro", ...}`), and `activePhase` set to `"retro"`, `"retrospective"`, or `"8"`
- WHEN `load_state()` deserializes the file
- THEN `load_state()` MUST succeed without raising `StateValidationError`, silently strip `phases["8"]` so `tuple(state.phases.keys()) == ("1", "2", "3", "4", "5", "6", "7")`, and normalize `state.activePhase` to `"pr"`
- AND subsequent `save_state()` calls MUST persist the cleaned 7-phase `state.json` with zero `"8"` key

#### Scenario: [ERR-STATE-03] Rejection of Phase 8 on write and arbitrary extra phase keys on load
- GIVEN either (a) a `FeatureState` model passed to `save_state()` whose `phases` dictionary includes key `"8"`, OR (b) an on-disk `state.json` containing extra unrecognized phase key `"9"` or `"retro"`
- WHEN `save_state()` or `load_state()` validates the state schema
- THEN both calls MUST fail fast with a typed `StateValidationError` naming the invalid phase key and leave on-disk `state.json` untouched

#### Scenario: [EDGE-STATE-04] Silent tolerant stripping of legacy phaseOverrides 8/retro and activePhase retro during migrate_legacy_session
- GIVEN a feature directory `.scratch/<feature-slug>/` with no `state.json` and a legacy `session.json` containing `activePhase: "retro"` (or `"retrospective"` / `"8"`) and `phaseOverrides: {"7": "✅ completed", "8": "⏳ ready-for-retro", "retro": "⬜ pending"}`
- WHEN `migrate_legacy_session()` (or `load_state()`) migrates the legacy session
- THEN migration MUST succeed without raising `StateValidationError`, silently strip `"8"` and `"retro"` overrides, normalize `activePhase` to `"pr"`, mark `phases["7"]` as `✅ completed`, persist strictly 7 phase keys (`"1"`..`"7"`) to `state.json`, and leave `session.json` untouched on disk

#### Scenario: [EDGE-STATE-05] Read-only and post-save idempotency of repeated load_state calls on stripped legacy state.json
- GIVEN an existing pre-ADR-0057 `.scratch/<feature-slug>/state.json` containing legacy `phases["8"]` and `activePhase: "retro"`
- WHEN `load_state()` is called twice before any `save_state()`, and then `save_state()` persists the normalized model followed by another `load_state()`
- THEN the initial read-only `load_state()` calls MUST NOT mutate the on-disk `state.json` file and MUST return identical 7-phase `FeatureState` instances with `activePhase == "pr"`
- AND after `save_state()` persists the cleaned 7-phase JSON, subsequent `load_state()` calls MUST yield the exact same normalized `FeatureState` idempotently with zero `"8"` key

### Requirement: Comma-Safe Blocker Extraction and ID-Only Ticket Template
The local ticket template `skills/to-tickets/resources/ticket-template-local.md` (and `skills/to-tickets/resources/ticket-template-github.md`) MUST specify an ID-only `**Blocked by:**` contract (`01, 02` or `None`, prohibiting embedded human-readable ticket titles inside blocker lists), **Cohesive Slice Sizing** (targeting `4–6` related Given/When/Then scenarios on a single seam/domain slice fitting one clean session), and canonical `agy-matt resolve` completion protocol invocations (retiring legacy resolve-ticket shell fallback chains), while strictly preserving all template integrity metadata keys enforced by `ManifestValidator.validate_ticket_templates()` (`**Status:**`, `**Context:**`, `**Seam:**` with `#symbol` and prohibiting broad directories, `**Must Not Touch:**`, `**Verification:**` with `-t`/`-k` and prohibiting broad test suites, `**Guardrails:**`, `## Completion Protocol`, and zero `## Ready-to-Run Starter Prompt` sections). The DAG engine (`scripts/agy_matt/dag.py`, exposing `parse_ticket_blockers()`, `validate_dag()`, `topological_sort_tickets()`, `compute_active_frontier()`, and `DagCycleError`) MUST implement comma-safe structured ID extraction so that both canonical ID-only blocker lines AND legacy `NN: Title, with comma` strings parse strictly to their authoritative ticket IDs without splitting prose commas into false `[ERR-DAG-ORPHAN]` tokens. The DAG engine MUST normalize empty sentinels (`none`, `null`, `n/a`, `na`, `unblocked`, `frontier`, `[]`, `-`) to `[]`, preserve single-token non-numeric slug identifiers (`^[A-Za-z0-9_-]+$`), retain non-fatal `[ERR-DAG-ORPHAN]` warnings for genuinely missing blocker references, and enforce Kahn's Algorithm topological cycle detection and case-insensitive self-reference rejection (`DagCycleError` / `[ERR-DAG-CYCLE]`).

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

#### Scenario: [DAG-PARSE-03] Ticket templates align ID-only blockers with Cohesive Slice Sizing and canonical agy-matt resolve protocol
- GIVEN `skills/to-tickets/resources/ticket-template-local.md` and `skills/to-tickets/resources/ticket-template-github.md`
- WHEN inspected by `ManifestValidator.validate_ticket_templates()` and `ManifestValidator.validate_upstream_ticket_standards()`
- THEN both templates MUST specify Cohesive Slice Sizing (`4–6` scenarios per single-seam slice) and canonical `agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>` (or `.agents/plugins/agy-matt/scripts/agy-matt resolve ...`) in `## Completion Protocol` with zero `[ -f "./scripts/resolve-ticket.sh" ] && ... || ...` chains

#### Scenario: [ERR-DAG-PARSE-02] Template validator rejects legacy <= 2 scenario cap or shell fallback chain regression in ticket templates
- GIVEN a modified `ticket-template-local.md` or `ticket-template-github.md` containing `"Max 2 scenarios per ticket"` / `"strictly <= 2 scenarios"` or `[ -f "./scripts/resolve-ticket.sh" ] &&`
- WHEN `ManifestValidator.validate_upstream_ticket_standards()` validates `skills/to-tickets/resources/`
- THEN validation MUST fail with exit code `1` emitting `UPSTREAM_TICKET_STANDARDS_VIOLATION` identifying the regressed template file

### Requirement: Unified Plugin CLI and Thin Backward-Compatible Shims
Under [ADR 0059](../../adr/0059-native-first-alignment-anti-bloat-and-structural-validation.md) **Clean-Cut Migration Posture**, `agy-matt` SHALL retire all thin backward-compatible shell wrapper shims and legacy `scripts/internal/` monoliths (`AUD-019`–`AUD-021`, `AUD-025`, `AUD-028`, `AUD-029`):
1. Complete migration of `spawn` (into `scripts/agy_matt/spawner.py` + `scripts/agy_matt/cli.py`) and `spec` (into `scripts/agy_matt/spec.py` + `scripts/agy_matt/cli.py`, including `spec --preflight`), plus `research --validate` into `scripts/agy_matt/cli.py`.
2. Clean-Cut deletion (full deleted-file inventory cataloged in `docs/adr/0059-native-first-alignment-anti-bloat-and-structural-validation.md`) of all `7` legacy `.sh` wrapper shims, all `4` legacy `scripts/internal/` monoliths, all `3` dead internal modules, the retired `schemas/` directory, `6` obsolete/duplicate `templates/` files, and `5` obsolete skill resources/scripts, consolidating all operational subcommands exclusively into `scripts/agy-matt` and `scripts/agy_matt/`.
3. `scripts/codemod.sh` and `scripts/setup-worktree-env.sh` SHALL be synchronized for consumer `.agents/plugins/agy-matt/` invocation paths and polyglot scope while keeping `scripts/adaptive-gate.sh` and `scripts/prune-worktrees.sh` clean.

#### Scenario: [CLI-01] Unified scripts/agy-matt subcommand dispatch across all nine canonical subcommands
- GIVEN an executable `scripts/agy-matt` in either the `agy-matt` source repository or `<consumer>/.agents/plugins/agy-matt/scripts/agy-matt`
- WHEN invoked for each of the nine canonical subcommands (`claim`, `resolve`, `report`, `render`, `reconcile`, `spec`, `status`, `spawn --help`, and `update --help` / `update --dry-run`) against a valid workspace
- THEN every subcommand MUST execute via `scripts/agy_matt/cli.py` with exit code `0`, perform atomic `state.json` / frontmatter / bundle-staging operations as applicable, re-render `task-graph.md` unidirectionally for state-mutating commands, and list all 9 subcommands in `scripts/agy-matt --help`

#### Scenario: [CLI-02] Thin backward-compatible shell shims preserve existing CLI flags and full SHA fidelity
- GIVEN legacy caller invocations against `scripts/resolve-ticket.sh 01 <40-char-sha>`, `scripts/resolve-ticket.sh --render-dashboard`, `scripts/claim-ticket.sh 01` / `--unclaim`, `scripts/report-phase.sh code-review PASS`, `scripts/implement-spawn.sh --help`, and `scripts/verify-spec.sh --validate <spec> --strict`
- WHEN each thin shim executes
- THEN each shim MUST retain `0755` permissions, `#!/usr/bin/env bash`, and `set -euo pipefail`, and delegate cleanly to `scripts/agy-matt` preserving existing flag compatibility, exit codes, sanitized single-ticket output, and `🛑 STOP TURN` banners
- AND `scripts/resolve-ticket.sh` MUST forward the un-truncated commit reference so `scripts/agy_matt/state.py` stores the canonical 40-character SHA in `state.json` rather than pre-truncating to 7 characters in Bash

#### Scenario: [CLI-03] Workspace installers deploy executable scripts/agy-matt strictly inside workspace without creating ~/.local/bin/agy-matt
- GIVEN an isolated `HOME` directory and an operator executing `./install.sh --project <consumer>` or `./scripts/install.sh <consumer>`
- WHEN installation completes
- THEN `<consumer>/.agents/plugins/agy-matt/scripts/agy-matt` MUST exist with executable (`+x`) permissions and respond cleanly to `--help` with exit code `0`
- AND the installer MUST NOT create or modify `$HOME/.local/bin/agy-matt` or `$HOME/.gemini/config/plugins/agy-matt`

#### Scenario: [CLI-04] Phase evaluation reporting updates state.json atomically and renders clean Phase 5-7 rows with STOP TURN banner
- GIVEN a feature workspace where all implementation tickets are resolved and `scripts/agy-matt report` (backed by `scripts/agy_matt/phase.py`) is invoked with `code-review --start`, `code-review FAIL --findings "Missing guard"`, `code-review PASS --remediated --commit-sha <sha>`, `pr --start`, and `pr PASS`
- WHEN each phase transition executes
- THEN `scripts/agy_matt/phase.py` MUST atomically update `phases["5"|"6"|"7"]` (`status`, `verdict`, `fixLoopCount`, `deliverable`, `updatedAt`) and `activePhase` in `state.json` without creating or mutating any Phase `"8"` entry, re-render `task-graph.md` unidirectionally so every Stage III row (including Phase 7 `Pull Request & Sync`) has exact header-aligned column counts (never 9 columns and never swapped Status/Deliverable cells), and emit the conspicuous `🛑 STOP TURN` banner to `stdout`

#### Scenario: [ERR-CLI-01] Unknown subcommand, invalid phase or verdict, missing required arguments, or mutually exclusive flags fail fast
- GIVEN invocations of `scripts/agy-matt unknown-cmd`, `scripts/agy-matt resolve 01` (missing commit SHA), `scripts/agy-matt report invalid-phase PASS`, `scripts/agy-matt report code-review MAYBE`, or `scripts/agy-matt resolve --auto --step`
- WHEN `scripts/agy_matt/cli.py` validates CLI arguments
- THEN the CLI MUST reject the invocation with a non-zero exit code (`1` or `2`), print an actionable usage diagnostic to `stderr` without printing a `🛑 STOP TURN` banner, and leave `state.json`, ticket files, and `task-graph.md` unmutated

#### Scenario: [EDGE-CLI-01] Workspace-scoped scripts/agy-matt invocation from nested consumer subdirectory resolves plugin and workspace roots cleanly
- GIVEN a consumer project `<consumer-project>` containing `.agents/plugins/agy-matt/scripts/agy-matt` and `<consumer-project>/.scratch/<feature-slug>/`, with zero global `~/.local/bin/agy-matt` present
- WHEN an operator runs `../../../.agents/plugins/agy-matt/scripts/agy-matt status` or `<consumer-project>/.agents/plugins/agy-matt/scripts/agy-matt render` with `cwd` inside `<consumer-project>/packages/web/src/`
- THEN `scripts/agy-matt` MUST load Python modules strictly from `<consumer-project>/.agents/plugins/agy-matt/scripts/agy_matt/` while discovering `<consumer-project>` as the workspace root containing `.scratch/<feature-slug>/`

#### Scenario: [CLI-05] Canonical workspace-scoped agy-matt CLI paths across all seven Main Flow skill runbooks
- GIVEN the seven Main Flow skill runbooks (`skills/to-spec/SKILL.md`, `skills/to-tickets/SKILL.md`, `skills/implement/SKILL.md`, `skills/implement-spawn/SKILL.md`, `skills/code-review/SKILL.md`, `skills/security-audit/SKILL.md`, `skills/pr/SKILL.md`)
- WHEN audited by `ManifestValidator.validate_track_32_invariants()`, `validate_execution_state_invariants()`, and `./scripts/verify-plugin-integrity.sh`
- THEN every operational CLI invocation MUST standardize on prefix-approvable workspace-scoped `.agents/plugins/agy-matt/scripts/agy-matt <subcommand>` (`spec`, `render`, `claim`, `resolve`, `reconcile`, `report`, `spawn`, `status`, `update`) with zero `~/.local/bin/agy-matt` global `PATH` assumptions
- AND zero `[ -f "./scripts/..." ] && ... || .agents/plugins/agy-matt/scripts/...` shell fallback chains MUST remain in any Main Flow skill runbook

#### Scenario: [ERR-CLI-02] Integrity validator rejects legacy shell fallback chains in Main Flow evaluation, execution, and spec runbooks
- GIVEN a modified `skills/code-review/SKILL.md`, `skills/security-audit/SKILL.md`, `skills/implement/SKILL.md`, `skills/to-spec/SKILL.md`, `skills/pr/SKILL.md`, or `skills/to-tickets/SKILL.md` reintroducing a `[ -f "./scripts/report-phase.sh" ] && ... || ...` or `[ -f "./scripts/resolve-ticket.sh" ] && ... || ...` chain or omitting canonical `agy-matt` subcommand usage (`agy-matt report`, `agy-matt resolve`, `agy-matt spec`)
- WHEN `ManifestValidator.validate_track_32_invariants()`, `validate_execution_state_invariants()`, `validate_track_12_invariants()`, and `validate_upstream_ticket_standards()` execute
- THEN validation MUST fail with exit code `1` emitting `TRACK32_CASCADE_VIOLATION`, `STRICT_PR_AIRGAP_VIOLATION`, `TRACK12_TIER3_RULES_VIOLATION` / `TRACK12_ANTI_SCENARIO_LOSS_VIOLATION`, or `UPSTREAM_TICKET_STANDARDS_VIOLATION` identifying the offending skill file and legacy fallback chain

#### Scenario: [EDGE-CLI-02] Workspace-scoped agy-matt invocations remain prefix-approvable while thin legacy shims preserve backward compatibility
- GIVEN a consumer project with `.agents/plugins/agy-matt/scripts/agy-matt` installed and zero global `~/.local/bin/agy-matt` symlink on `PATH`
- WHEN an agent runs `.agents/plugins/agy-matt/scripts/agy-matt report code-review PASS --feature <slug>` or `.agents/plugins/agy-matt/scripts/agy-matt update --dry-run`, while an external legacy script still invokes `scripts/report-phase.sh` or `scripts/implement-spawn.sh`
- THEN every canonical workspace-scoped `agy-matt` invocation MUST pass `ManifestValidator.validate_atomic_command_discipline()` (zero `&&`/`||`/`;`/`|` shell chaining) for clean Antigravity prefix auto-approval
- AND legacy thin shims (`scripts/*.sh`) MUST continue delegating seamlessly to `scripts/agy-matt` with identical exit codes

#### Scenario: [CLI-06] Phase 7 PR PASS terminates Main Flow cleanly with Stage III Completed and Shipped and zero Phase 8 mutation
- GIVEN a feature workspace where all Phase 4 tickets are resolved and Phases 5–6 are cleared or bypassed
- WHEN `scripts/agy-matt report pr PASS` (or `report_phase(..., "pr", "PASS")`) executes
- THEN `phases["7"]` MUST transition to `status: "✅ completed"`, `verdict: "PASS"`, `activePhase` MUST remain `"pr"`, `state.phases` MUST contain strictly keys `"1"`..`"7"` with zero `"ready-for-retro"` mutation, `task-graph.md` MUST render `> **Current Stage**: Stage III — Completed & Shipped (<resolved>/<total> resolved)`, and `stdout` MUST emit the `🛑 STOP TURN` banner

#### Scenario: [ERR-CLI-03] Reporting, starting, or checking prerequisites for retro fails fast with on-demand Engineering Operation diagnostic
- GIVEN invocations of `scripts/agy-matt report retro PASS`, `scripts/agy-matt report retro --start`, `scripts/agy-matt report 8 PASS`, `start_phase(..., "retro")`, `report_phase(..., "retrospective", "PASS")`, or `scripts/agy-matt resolve --validate-phase-prerequisites retro`
- WHEN `scripts/agy_matt/phase.py` or `scripts/agy_matt/cli.py` validates the evaluation phase argument
- THEN execution MUST fail fast with non-zero exit code (`2`) / `StateValidationError` emitting an explicit diagnostic stating that `/retro` is an on-demand Engineering Operation outside `task-graph.md` and permitted phases are `code-review`, `security-audit`, and `pr`
- AND the CLI MUST NOT emit a `🛑 STOP TURN` banner or mutate `state.json` or `task-graph.md`

#### Scenario: [EDGE-CLI-03] Repeated Phase 7 report_phase pr PASS remains idempotent without resurrecting Phase 8
- GIVEN a feature workspace with all Phase 4 tickets resolved whose `state.json` was either initialized under the 3-stage schema or loaded after stripping legacy Phase `"8"`
- WHEN `scripts/agy-matt report pr PASS` (or `report_phase(..., "pr", "PASS")`) is invoked twice sequentially
- THEN both invocations MUST exit `0`, keep `phases["7"].status == "✅ completed"`, `verdict == "PASS"`, and `activePhase == "pr"`, NEVER resurrect key `"8"` in `state.phases` or set `"ready-for-retro"`, produce byte-identical 3-stage `task-graph.md` displaying `Stage III — Completed & Shipped`, and emit the `🛑 STOP TURN` banner

#### Scenario: [ERR-CLI-04] Invalid agy-matt update arguments, malformed repo/branch identifiers, or non-existent --root fail fast
- GIVEN invocations of `scripts/agy-matt update --repo "invalid repo!"`, `scripts/agy-matt update --branch "../escape"`, `scripts/agy-matt update --root /nonexistent/path/xyz`, or `scripts/agy-matt update --unknown-flag`
- WHEN `scripts/agy_matt/cli.py` and `scripts/agy_matt/updater.py` validate arguments
- THEN the CLI MUST fail fast with non-zero exit code (`2` for schema/CLI usage validation errors, `1` for missing target errors), print an actionable diagnostic to `stderr`, and perform zero network calls or filesystem mutations

#### Scenario: [CLI-07] Self-contained scripts/agy_matt handles all canonical subcommands natively after retiring shims and monoliths
- GIVEN a repository where all `7` `.sh` shims, `4` `scripts/internal/` monoliths, `3` dead modules, `schemas/`, `6` obsolete/duplicate `templates/`, and `5` obsolete skill resources/scripts have been deleted
- WHEN `scripts/agy-matt` executes `claim`, `resolve`, `report`, `render`, `reconcile`, `spec` (including `--preflight`, `validate`, `diff-check`, `verify-seams`, `reconcile`, `check-coverage`), `status`, `spawn`, `research --validate`, and `update` alongside `python3 -m mypy --strict --explicit-package-bases scripts/agy_matt/`
- THEN every subcommand MUST execute purely inside `scripts/agy_matt/` with zero imports from deleted `scripts/internal/` monoliths and pass `mypy --strict` with `0` errors

#### Scenario: [ERR-CLI-05] Integrity check rejects dangling references to retired .sh shims, deleted internal monoliths, or dead assets
- GIVEN any active `skills/**/*.md`, `agents/*.md`, `templates/*`, or `scripts/**/*.py` referencing retired `./scripts/{resolve-ticket,claim-ticket,report-phase,implement-spawn,verify-spec,serve-report,verify-research}.sh`, deleted `scripts/internal/{resolve_ticket,implement_spawn,execution_state,report_phase,search_provider,report_server,generate_icon}.py`, or deleted `schemas/workflow-schema.json`
- WHEN `LinkIntegrityValidator` or `verify_integrity.py` audits the repository
- THEN validation MUST fail with exit code `1` pinpointing the exact stale reference so zero dead entrypoints survive cleanup

#### Scenario: [EDGE-CLI-04] Consumer scripts codemod.sh and setup-worktree-env.sh operate cleanly from .agents/plugins/agy-matt/
- GIVEN a consumer project invoking `.agents/plugins/agy-matt/scripts/codemod.sh` (across TS or Python AST targets) or `.agents/plugins/agy-matt/scripts/setup-worktree-env.sh`
- WHEN executed from a consumer root or worktree
- THEN both scripts MUST resolve plugin resources cleanly relative to their installed bundle path without requiring root `scripts/` shims or authoring-repo paths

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

### Requirement: Explicit Feature Targeting, Safe Shared-Tree Concurrency Default, and One-Way Contract Path Fidelity
Both the **Unified Plugin CLI** (`scripts/agy_matt/cli.py`, `scripts/agy_matt/state.py#resolve_feature_dir`, `scripts/agy_matt/state.py#validate_feature_slug`) and the Tab Spawner engine (`scripts/agy_matt/spawner.py` exposing `spawn_main`, `spawn_conversation_tab`, `build_spawn_parser`, `enforce_one_way_contract`, `DEFAULT_SAFE_CONCURRENCY`, and `DEFAULT_MAX_CONCURRENCY`) MUST support explicit `--feature <slug>` (with `--feature-slug` alias) across all subcommands (`spawn`, `claim`, `resolve`, `report`, `render`, `reconcile`, `status`) and thread the resolved `feature_dir` deterministically through every internal helper (reconciliation, frontier calculation, blocker/seam validation, claiming, spawning, rollback unclaim, and multi-wave watch attachment):
1. **Deterministic 5-Case Feature Resolution Matrix (Ban on Silent `feat_dirs[0]` Fallback)**: `scripts/agy_matt/state.py#resolve_feature_dir()` MUST enforce this exact resolution matrix:
   - **(a) Explicit `--feature <slug>` (or `--feature-slug`)**: Always takes strict precedence; validated via `validate_feature_slug()` and confined strictly inside `<workspace_root>/.scratch/` via `resolve_confined_path()`, failing fast if invalid or missing.
   - **(b) Zero active feature directories under `.scratch/`**: Fail cleanly (`PathConfinementError` / non-zero exit with actionable diagnostic).
   - **(c) Exactly `1` active feature directory under `.scratch/`**: Auto-detect cleanly regardless of active Git branch (preserving existing single-feature workflows and tests).
   - **(d) `>= 2` active feature directories AND active Git branch uniquely matches `1` directory**: Auto-detect cleanly, evaluating exact branch-suffix matches (`feat/<slug>`, `<prefix>/<slug>`, or exact `<slug>`) first so prefix-overlapping slugs (e.g. `auth` vs `auth-v2` on `feat/auth-v2`) resolve uniquely without false ambiguity.
   - **(e) `>= 2` active feature directories AND on `main`, `master`, detached `HEAD`, non-Git directory, or any non-matching/ambiguous branch**: MUST fail fast (raising `PathConfinementError` / returning exit code `1` or `2` without unhandled tracebacks) with an actionable diagnostic listing all sorted candidate slugs and instructing `--feature <slug>`. Silent alphabetical fallback to `feat_dirs[0]` or `confined_feats[0]` is permanently prohibited.
2. **Path Confinement on `--feature <slug>`**: Every supplied `--feature <slug>` value MUST pass `validate_feature_slug()` and `resolve_confined_path()` inside `<workspace_root>/.scratch/`, rejecting `../`, `/`, `\`, NUL (`\x00`), `.`, `..`, escaping symlinks, and non-matching identifiers.
3. **Safe Shared-Tree Concurrency Default (`DEFAULT_SAFE_CONCURRENCY = 1`)**: `scripts/agy_matt/spawner.py` MUST define `DEFAULT_SAFE_CONCURRENCY = 1` alongside the hard ceiling `DEFAULT_MAX_CONCURRENCY = 5` and accept `--allow-shared-tree` (also documented in `scripts/agy-matt spawn --help`). Without `--allow-shared-tree`, spawning `> 1` concurrent worker tab via `agentapi new-conversation` on a shared working tree is prohibited: `--frontier` MUST cap each spawned wave to at most `1` concurrent ticket (serial wave progression) with an informational advisory recommending native `/swarm` (`workspace: "share"`) for parallel worktree isolation or `--allow-shared-tree` for opt-in shared-tree multi-tab execution, while explicit multi-ticket CLI requests (`> 1` tickets without `--allow-shared-tree`) MUST fail fast with `[ERR-SHARED-TREE-CONC]`. When `--allow-shared-tree` is passed, multi-tab dispatch is permitted up to `DEFAULT_MAX_CONCURRENCY = 5` (unless `--force` is also passed), retaining physical seam collision rejection (`[ERR-CONC-02]`) and prominent shared-tree Concurrency Advisory notices (`[CONC-02]`).
4. **One-Way Contract Path Argument Fidelity**: `enforce_one_way_contract()` in `scripts/agy_matt/spawner.py` MUST exempt ONLY a single leading canonical confined ticket path token matching `^/implement\s+(\.scratch/[A-Za-z0-9][A-Za-z0-9._-]*/issues/[A-Za-z0-9][A-Za-z0-9._-]*\.md)(?=\s|$)` (containing zero `..` traversal) from false-positive IPC keyword matches (such as `connectrpc`, `ipc-channel`, or `webhook` appearing strictly inside `<slug>` or `<filename>.md`), while continuing to scan ALL remaining prompt text outside that confined path token against `ONE_WAY_IPC_PATTERNS` and strictly rejecting any genuine IPC directive, shell-chained command, callback flag, or unconfined traversal path with `[ERR-ONE-WAY-CONTRACT]`.
5. **3-Mode Spawn Execution Matrix & Precedence (`scripts/agy_matt/spawner.py#spawn_main`, `scripts/agy_matt/spawner.py#spawn_conversation_tab`)**:
   Environment precedence evaluated consistently in BOTH `spawn_main()` and `spawn_conversation_tab()` MUST follow strict order:
   - **Mode 1 — Claim-Only Test Mode (`AGY_SPAWN_TABS == "0"`, highest precedence regardless of `AGY_TEST_MODE` or `AGENTAPI_PATH`)**: `is_live_test_dry_run = False`, `should_spawn = False`. Claims target tickets and renders `task-graph.md` without calling `agentapi`, exiting `0` (direct `spawn_conversation_tab()` returns `success=False` safeguard).
   - **Mode 2 — Explicit Force-Spawn (`AGY_SPAWN_TABS == "1"`, takes precedence over `AGY_TEST_MODE=1`)**: `is_live_test_dry_run = False`, `should_spawn = True`. `spawn_conversation_tab()` MUST NOT trip the `AGY_TEST_MODE=1` safeguard when `AGY_SPAWN_TABS == "1"`, resolving `agentapi` normally across `executable -> AGENTAPI_PATH -> AGENTAPI_BIN -> shutil.which("agentapi", path=active_env.get("PATH")) -> "agentapi"`.
   - **Mode 3 — Pure Dry-Run Test Mode (`AGY_SPAWN_TABS` not in `("0", "1")` AND `AGY_TEST_MODE == "1"` AND no custom `executable`, `AGENTAPI_PATH`, or `AGENTAPI_BIN`)**: `is_live_test_dry_run = True`, `should_spawn = False` for BOTH `--frontier` AND explicit ticket ID targets, skipping both disk claim mutations (`reconcile_feature` / `claim_ticket`) and `agentapi` tab spawning so zero dangling `in-progress` claims and zero `.spawn_claim_<tid>` tokens are created, exiting `0`.
   - **Mode 4 — Production Default (`AGY_SPAWN_TABS` unset AND `AGY_TEST_MODE != "1"`, OR `AGY_TEST_MODE == "1"` paired with explicit `executable`/`AGENTAPI_PATH`/`AGENTAPI_BIN`)**: `is_live_test_dry_run = False`, `should_spawn = True`. `spawn_conversation_tab()` MUST resolve the `agentapi` binary strictly in precedence order: explicit `executable` -> `active_env["AGENTAPI_PATH"]` -> `active_env["AGENTAPI_BIN"]` -> `shutil.which("agentapi", path=active_env.get("PATH"))` -> `"agentapi"`. If spawning fails for any ticket (missing binary / `FileNotFoundError`, non-zero exit code, subprocess error, or missing `conversationId` in output), `spawn_main()` MUST atomically roll back all failed tickets (restoring `ready-for-agent` and removing `.spawn_claim_<tid>` tokens), emit each failed ticket's diagnostic alongside its 4-backtick manual `/implement ...` fallback block (`res.fallback_command`) to `stderr`, exit with code `1` when zero tabs spawned (NEVER silently exiting `0` while leaving tickets `in-progress`), and on partial wave failure under `--allow-shared-tree` keep succeeded tabs running while rolling back only failed tickets.

Physical Testing Seam: `scripts/agy_matt/spawner.py` (`spawn_main`, `spawn_conversation_tab`, `build_spawn_parser`, `enforce_one_way_contract`, `DEFAULT_SAFE_CONCURRENCY`, `DEFAULT_MAX_CONCURRENCY`), `scripts/agy_matt/state.py` (`resolve_feature_dir`, `validate_feature_slug`, `resolve_confined_path`), and `scripts/agy_matt/cli.py`.

#### Scenario: [FEAT-01] Explicit --feature targeting across Unified Plugin CLI and implement-spawn subcommands
- GIVEN a workspace containing two active feature directories `.scratch/alpha-sync/` and `.scratch/beta-orchestration/` while checked out on `main`
- WHEN the operator executes `scripts/agy-matt status --feature beta-orchestration`, `scripts/agy-matt render --feature beta-orchestration`, `scripts/agy-matt reconcile --feature beta-orchestration`, `scripts/agy-matt claim 01 --feature beta-orchestration`, `scripts/agy-matt resolve 01 <sha> --feature beta-orchestration`, `scripts/agy-matt report code-review PASS --feature beta-orchestration`, or `scripts/agy-matt spawn --frontier --feature beta-orchestration` (or `./scripts/implement-spawn.sh --frontier --feature beta-orchestration`)
- THEN every subcommand MUST target strictly `.scratch/beta-orchestration/` without mutating or reading `.scratch/alpha-sync/`
- AND `implement_spawn_entrypoint()` MUST propagate the resolved `feature_dir` through pre-flight reconciliation, frontier calculation, blocker/seam validation, claiming, spawning, and watcher attachment

#### Scenario: [FEAT-02] Deterministic auto-detection for single feature directory or unique feat/<slug> branch match
- GIVEN either (a) a workspace on `main` containing exactly one active feature directory `.scratch/sole-feature/`, OR (b) a workspace containing `.scratch/alpha/` and `.scratch/beta/` while checked out on Git branch `feat/beta`
- WHEN `resolve_feature_dir()` or `find_feature_dir()` executes without `--feature`
- THEN case (a) MUST resolve `.scratch/sole-feature/` and case (b) MUST resolve `.scratch/beta/` cleanly with exit code `0`

#### Scenario: [CONC-SAFE-01] Safe concurrency=1 default on shared working trees with explicit --allow-shared-tree opt-in
- GIVEN an active feature DAG whose unblocked frontier contains 3 orthogonal tickets (`01`, `02`, `03`)
- WHEN `scripts/agy-matt spawn --frontier --feature <slug>` runs without `--allow-shared-tree`, versus when invoked with `--allow-shared-tree` (up to `DEFAULT_MAX_CONCURRENCY = 5`)
- THEN without `--allow-shared-tree`, the spawner MUST cap concurrency to `DEFAULT_SAFE_CONCURRENCY = 1` (claiming and spawning only Ticket `01` in the wave) and emit an advisory recommending native `/swarm` (`workspace: "share"`) for isolated parallel execution or `--allow-shared-tree` for shared-tree opt-in
- AND with `--allow-shared-tree`, the spawner MUST permit spawning the 3 orthogonal tabs (while still enforcing `[ERR-CONC-02]` seam collision checks and the hard cap `5` unless `--force` is passed) alongside the prominent shared-tree Concurrency Advisory warning

#### Scenario: [ONEWAY-PATH-01] Canonical ticket filenames containing connectrpc or ipc tokens pass one-way contract validation
- GIVEN a ticket file located at `.scratch/runtime-cleanup/issues/01-prune-connectrpc-and-ipc-channel-shims.md`
- WHEN `build_worker_prompt()` synthesizes `/implement .scratch/runtime-cleanup/issues/01-prune-connectrpc-and-ipc-channel-shims.md` and `enforce_one_way_contract()` validates the prompt prior to `agentapi new-conversation`
- THEN `enforce_one_way_contract()` MUST return `is_valid = True` with zero violations because `connectrpc` and `ipc-channel` appear strictly inside the canonical confined `.scratch/<slug>/issues/<file>.md` path token with no trailing IPC directives

#### Scenario: [ERR-FEAT-01] Fail-fast rejection on multi-feature ambiguity, path traversal slugs, and unreadable .scratch IO failure
- GIVEN (a) a workspace on `main` or an unrelated branch `feat/other` containing `.scratch/alpha/` and `.scratch/beta/` with `--feature` omitted, OR (b) an invocation passing `--feature ../outside`, `--feature a/b`, `--feature "bad\x00slug"`, or a symlink escaping `.scratch/`, OR (c) a `.scratch/` directory with revoked read permissions (`chmod 000`)
- WHEN `resolve_feature_dir()`, `find_feature_dir()`, `scripts/agy-matt <subcommand>`, or `scripts/implement-spawn.sh` resolves the feature directory
- THEN case (a) MUST fail fast with a non-zero exit code and diagnostic listing both candidate slugs (`alpha`, `beta`) and instructing `--feature <slug>`, NEVER silently selecting alphabetical `alpha` (`feat_dirs[0]` / `confined_feats[0]`)
- AND cases (b) and (c) MUST fail cleanly with `PathConfinementError` / `StatePersistenceError` (non-zero exit code, zero unhandled tracebacks, zero disk mutations)

#### Scenario: [ERR-ONEWAY-01] Strict rejection of genuine IPC directives outside canonical ticket path and unopted multi-ticket shared-tree launch
- GIVEN either (a) a prompt containing genuine IPC directives outside the canonical ticket path (e.g. `/implement .scratch/feat/issues/01-task.md && agentapi send-message ...`, `--callback=http://...`, `connectrpc` prose directive, or `agentapi_client.py send`), OR (b) an explicit multi-ticket CLI call `scripts/agy-matt spawn 01 02 --feature <slug>` without `--allow-shared-tree`
- WHEN `enforce_one_way_contract()` or `implement_spawn_entrypoint()` evaluates the invocation
- THEN case (a) MUST reject the prompt with `[ERR-ONE-WAY-CONTRACT]` (`is_valid = False` / `ValueError`)
- AND case (b) MUST reject spawning `> 1` concurrent shared-tree tabs with `[ERR-SHARED-TREE-CONC]` (exit code `1`), leaving tickets unclaimed and advising native `/swarm` (`workspace: "share"`), sequential `--frontier --auto`, or explicit `--allow-shared-tree`

#### Scenario: [EDGE-FEAT-01] Prefix-overlapping feature slugs resolve deterministically by exact branch suffix without ambiguity
- GIVEN a workspace containing `.scratch/auth/` and `.scratch/auth-v2/` while checked out on Git branch `feat/auth-v2`
- WHEN `resolve_feature_dir()` and `find_feature_dir()` resolve the feature directory without `--feature`
- THEN exact branch-suffix matching (`feat/<slug>` == `feat/auth-v2`) MUST uniquely select `.scratch/auth-v2/` rather than failing on substring overlap with `auth` or falling back alphabetically to `auth`

#### Scenario: [EDGE-ONEWAY-01] Trailing IPC injection or unconfined traversal path alongside connectrpc filename is strictly rejected
- GIVEN prompts (a) `/implement .scratch/feat/issues/01-prune-connectrpc-shims.md && agentapi send-message 1234 DONE`, (b) `/implement .scratch/feat/issues/01-prune-connectrpc-shims.md --callback=http://localhost:9000`, and (c) `/implement ../outside/issues/01-prune-connectrpc-shims.md`
- WHEN `enforce_one_way_contract()` validates each prompt
- THEN all three prompts MUST return `is_valid = False` tagged `[ERR-ONE-WAY-CONTRACT]` because (a) and (b) carry forbidden IPC directives outside the confined path token and (c) fails canonical `.scratch/<slug>/issues/<file>.md` confinement

#### Scenario: [SPAWN-PROD-01] Production default spawns worker tab via PATH-resolved agentapi without AGENTAPI_PATH or AGENTAPI_BIN
- GIVEN a production environment where `AGY_SPAWN_TABS`, `AGY_TEST_MODE`, `AGENTAPI_PATH`, and `AGENTAPI_BIN` are all unset and an executable `agentapi` binary is available on `PATH` returning a valid `conversationId`
- WHEN `spawn_main(["--frontier", "--feature", "<slug>", "--root", "<ws>"], env={"PATH": ...})` executes
- THEN `spawn_main()` MUST set `should_spawn = True`, resolve `agentapi` via `shutil.which("agentapi", path=...)`, claim Ticket `01`, invoke `agentapi new-conversation`, print the spawned `conversationId` diagnostic to `stdout`, and exit with code `0`

#### Scenario: [ERR-SPAWN-PROD-01] Production spawn failure atomically rolls back claims, emits 4-backtick fallback block on stderr, and exits 1
- GIVEN a production environment (`AGY_SPAWN_TABS` unset, `AGY_TEST_MODE` unset) where `agentapi` is either (a) absent from `PATH`, (b) exits non-zero, OR (c) returns stdout lacking a `conversationId`
- WHEN `spawn_main(["01", "--feature", "<slug>", "--root", "<ws>"], env=...)` executes
- THEN `spawn_main()` MUST atomically roll back Ticket `01` to `ready-for-agent` and remove `.spawn_claim_01` (never leaving an orphaned `in-progress` claim on disk)
- AND `stderr` MUST include both the `[ERR-SPAWN-FAILED]` diagnostic and the 4-backtick manual `/implement ...` fallback block
- AND `spawn_main()` MUST exit with code `1`

#### Scenario: [EDGE-SPAWN-MODE-01] Claim-Only AGY_SPAWN_TABS=0, Explicit Force-Spawn AGY_SPAWN_TABS=1+AGY_TEST_MODE=1, and Pure Dry-Run AGY_TEST_MODE=1 behave deterministically
- GIVEN a feature workspace with unblocked Ticket `01` (`ready-for-agent`) evaluated under (a) Claim-Only Test Mode (`AGY_SPAWN_TABS=0`), (b) Pure Dry-Run Test Mode (`AGY_TEST_MODE=1` with `AGY_SPAWN_TABS`, `AGENTAPI_PATH`, and `AGENTAPI_BIN` unset) for BOTH `--frontier` and explicit ticket target `01`, AND (c) Explicit Force-Spawn (`AGY_SPAWN_TABS=1` + `AGY_TEST_MODE=1` with `agentapi` on `PATH` and `AGENTAPI_PATH`/`AGENTAPI_BIN` unset)
- WHEN `spawn_main()` executes in each mode
- THEN Claim-Only Test Mode (`AGY_SPAWN_TABS=0`) MUST claim Ticket `01`, render `task-graph.md`, skip calling `agentapi`, and exit `0`
- AND Pure Dry-Run Test Mode (`AGY_TEST_MODE=1`) MUST skip BOTH disk claim mutations (keeping Ticket `01` in `ready-for-agent` with zero `.spawn_claim_01` token) AND `agentapi` invocation for BOTH `--frontier` AND explicit target `01`, exiting `0`
- AND Explicit Force-Spawn (`AGY_SPAWN_TABS=1` + `AGY_TEST_MODE=1`) MUST override the `AGY_TEST_MODE=1` safeguard in BOTH `spawn_main()` and `spawn_conversation_tab()`, resolving `agentapi` via `PATH` and spawning Ticket `01` cleanly with exit `0`

### Requirement: In-Process Multi-Wave Auto-Chaining and Inactivity-Based Progress Observability
The Python 3 stdlib module `scripts/agy_matt/spawner.py` (strictly typed and passing `python3 -m mypy --strict --explicit-package-bases scripts/agy_matt/`, testable strictly at public seams without private helper mocking, exposing constants `DEFAULT_STALL_TIMEOUT_SECONDS = 600`, `DEFAULT_HEARTBEAT_INTERVAL_SECONDS = 60.0`, `DEFAULT_POLL_INTERVAL_SECONDS = 2.0`, typed dataclasses `ActivityProbeResult` (`ticket_id`, `stage`, `last_activity_ts`, `inactivity_seconds`, `elapsed_seconds`, `source`, `transcript_path`) and `WaveLoopOutcome` (`status`, `exit_code`, `waves_completed`, `resolved_tickets`, `spawned_conversations`, `diagnostic`), and public functions `resolve_transcript_path()`, `probe_worker_activity()`, `format_progress_heartbeat()`, `run_multi_wave_loop()`, `build_spawn_parser()`, and `spawn_main()` accepting injectable `spawn_wave_fn`, `reconcile_fn`, `clock_fn`, `sleep_fn`, `stream`, `app_data_dir`, `stall_timeout`, `heartbeat_interval`, `poll_interval`, `single_wave`, `allow_shared_tree`, `max_concurrency`, `max_wall_timeout=None`, and `initial_spawned_conversations`) integrated with `scripts/agy_matt/cli.py` and documented in `skills/implement-spawn/SKILL.md` MUST provide true **Unified In-Process Auto-Watch** and **Inactivity-Based Stall Detection**:
1. **Unified In-Process Multi-Wave Auto-Watch (`--auto`, `--native-watch`, `--watch`)**: Whenever `--auto`, `--native-watch`, or `--watch` is supplied alongside `--frontier` or explicit ticket targets (and `should_spawn` succeeded with at least one spawned conversation), `spawn_main()` MUST flush spawned tab diagnostics and enter in-process `run_multi_wave_loop()` uniformly across BOTH Antigravity Command Center (`ANTIGRAVITY_AGENT=1`) and standalone terminals (honoring `--single-wave`, `--stall-timeout`, `--timeout`, `--allow-shared-tree`, and `--limit`), executing a continuous in-process wave loop (`reconcile_feature -> write_task_graph -> compute_active_frontier -> check 100% DAG completion -> spawn next wave respecting concurrency cap & seam collision guard -> monitor wave until resolution -> repeat`) rather than ignoring `--auto` or forking detached OS daemons. When invoked with explicit ticket targets (`not is_frontier`, e.g., `spawn 01 --auto`), `spawn_main()` MUST pass `spawn_wave_fn=None` AND `single_wave=True` (`single_wave=bool(args.single_wave) or (not is_frontier)`) so `run_multi_wave_loop()` monitors ONLY the spawned explicit ticket(s) and exits cleanly with `DAG_COMPLETE` or `SINGLE_WAVE_COMPLETE` (`exit_code=0`) without attempting to spawn unrequested downstream waves. Invoking `--auto` with neither `--frontier` nor explicit ticket targets MUST fail fast with `[ERR-PARSE-EMPTY]` (exit `1`). Under `--allow-shared-tree`, if one ticket in a multi-ticket wave resolves while a sibling ticket remains actively `in-progress`, the loop MUST reconcile the resolved ticket, update `task-graph.md`, keep monitoring the active sibling without double-claiming it, and dispatch newly unblocked orthogonal frontier tickets as concurrency slots free up. `skills/implement-spawn/SKILL.md` MUST codify **Unified In-Process Auto-Watch** (updating the usage table to `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>`) and retire all legacy detached OS watcher daemon, `[AUTO-SPAWN-BG-01]`, `AGY_DETACH_WATCHER=1`, and retired `watch_for_signals()` prose.
2. **Deterministic Terminal Wakeup Conditions**: The multi-wave loop MUST exit and wake the Command Center ONLY when one of four conditions occurs:
   - (a) **100% DAG Resolved** (`status == "DAG_COMPLETE"`, exit code `0`, emitting `DAG_COMPLETE` summary);
   - (b) **Hard Error / Unresolvable Deadlock / Cyclic DAG / Spawn Failure** (`status in ("ERROR", "DEADLOCK")`, exit code `1` with actionable diagnostic such as `[ERR-WAVE-DEADLOCK]` or `[ERR-SPAWN-FAILED]` after atomic unclaim rollback);
   - (c) **Genuine Inactivity Stall** (`status == "STALL_DETECTED"`, when active worker inactivity `now - last_activity_ts >= stall_timeout`, emitting `[STALL_DETECTED]` and recovery command); OR
   - (d) **Explicit `--single-wave` Opt-In** (`status == "SINGLE_WAVE_COMPLETE"`, exit code `0` immediately after the first spawned wave resolves).
3. **Inactivity-Based Activity Probing & `[PROGRESS]` Heartbeats**: `probe_worker_activity()` MUST compute `last_activity_ts` as the maximum valid modification timestamp across `.scratch/<slug>/state.json`, `.scratch/<slug>/execution-state.json` (extracting current `activeStage`/`stage` when present), active ticket and `stage1-<NN>.md` files, Git working tree/HEAD activity, and the spawned worker's `transcript.jsonl` located at `<app_data_dir>/brain/<conv-id>/.system_generated/logs/transcript.jsonl` (defaulting `<app_data_dir>` to `~/.gemini/antigravity`, overridable via `AGY_APP_DATA_DIR`, enforcing strict **Path Confinement Invariant** on `<conv-id>`, and degrading gracefully to `state.json`/`execution-state.json`/ticket/git mtimes whenever `transcript.jsonl` is absent, raises `PermissionError` (`EACCES`) / `OSError`, or lies outside sandbox bounds). While waiting, the loop MUST emit lightweight periodic heartbeats formatted as `[PROGRESS] Ticket <NN> | stage=<stage> | last_tool=<N>s ago | elapsed=<M>m`.
4. **Unified 600s Default & Zero Wall-Clock False Timeouts**: Default `stall_timeout` MUST unify to `DEFAULT_STALL_TIMEOUT_SECONDS = 600` (`10` minutes of genuine inactivity, retiring legacy `300s`/`900s` divergence across `scripts/agy_matt/spawner.py#build_spawn_parser` and `scripts/agy-matt spawn --help`; rejecting `<= 0` with `[ERR-CONFIG-FAILED]`). Stall detection MUST evaluate strictly `now - last_activity_ts >= stall_timeout` and MUST NEVER fire `[STALL_DETECTED]` based on raw total wall-clock elapsed duration for an actively progressing worker; `run_multi_wave_loop()` defaults `max_wall_timeout = None` so healthy long-running workers exceeding `3600s` (e.g. `4000s` while `transcript.jsonl` keeps updating every `30s`) continue running cleanly without premature `WATCH_TIMEOUT` or false stall alerts (while explicit `--timeout` remains honored when explicitly requested).

Physical Testing Seam: `scripts/agy_matt/spawner.py` (`spawn_main`, `build_spawn_parser`, `run_multi_wave_loop`, `probe_worker_activity`, `format_progress_heartbeat`, `resolve_transcript_path`, `DEFAULT_STALL_TIMEOUT_SECONDS`), `scripts/agy_matt/cli.py`, and `skills/implement-spawn/SKILL.md`.

#### Scenario: [MWAVE-01] In-process multi-wave auto-chaining drains a multi-wave DAG until 100% DAG_COMPLETE
- GIVEN a feature `.scratch/multi-wave-feat/` with a 3-ticket dependency chain (`01` -> `02` -> `03`, where `02` is blocked by `01` and `03` is blocked by `02`)
- WHEN `run_multi_wave_loop()` (or `scripts/agy-matt spawn --feature multi-wave-feat --frontier --native-watch`) executes and mocked worker executions resolve Ticket `01`, then Ticket `02`, then Ticket `03` sequentially with verified commits
- THEN the loop MUST NOT exit after Ticket `01` resolves; it MUST reconcile Ticket `01`, re-render `task-graph.md`, spawn Ticket `02`, wait for Ticket `02`, reconcile and spawn Ticket `03`, and exit with code `0` and `DAG_COMPLETE` only after all 3 tickets are resolved

#### Scenario: [OBS-01] Multi-source inactivity probing and structured [PROGRESS] heartbeat emission
- GIVEN an active `in-progress` Ticket `02` spawned with conversation UUID `conv-1234` whose `execution-state.json` records `"activeStage": "STAGE_2_BUILDER"` and whose `<app_data_dir>/brain/conv-1234/.system_generated/logs/transcript.jsonl` was modified `12` seconds ago while elapsed runtime is `7` minutes
- WHEN `probe_worker_activity()` and `format_progress_heartbeat()` evaluate worker liveness during the watch loop
- THEN `probe_worker_activity()` MUST select the freshest mtime across `state.json`, `execution-state.json`, ticket/stage1 files, git activity, and `transcript.jsonl`
- AND the emitted heartbeat MUST conform to `[PROGRESS] Ticket 02 | stage=STAGE_2_BUILDER | last_tool=12s ago | elapsed=7m`

#### Scenario: [OBS-02] Healthy long-running worker exceeding 3600s legacy wall-clock horizon never triggers false stall timeout
- GIVEN an active worker for Ticket `01` executing for `4000` seconds (`> 3600s` legacy wall-clock horizon) whose `transcript.jsonl` mtime advances every `30` seconds (resetting inactivity well below `stall_timeout = 600s`)
- WHEN `run_multi_wave_loop()` evaluates liveness on each poll cycle without an explicit lower `max_wall_timeout`
- THEN `inactivity = now - last_activity_ts` MUST stay `< 600s`, emitting periodic `[PROGRESS]` heartbeats without raising `[STALL_DETECTED]` or aborting via `WATCH_TIMEOUT` until the worker completes cleanly

#### Scenario: [ERR-MWAVE-01] Fail-fast wakeup on genuine inactivity stall, invalid stall timeout, spawn failure, or DAG deadlock
- GIVEN (a) an in-progress worker with zero mtime updates across all activity sources for `>= stall_timeout` (`600s`), OR (b) `--stall-timeout 0` / `-10`, OR (c) a DAG containing unresolved tickets with a cycle or missing blocker where active frontier and in-progress sets are both empty, OR (d) `agentapi` failing during Wave 2 spawn after Wave 1 (`01`) resolved
- WHEN `run_multi_wave_loop()` or `implement_spawn_entrypoint()` executes
- THEN case (a) MUST emit `[STALL_DETECTED]` and wake Command Center cleanly with recovery command (`agy-matt claim <NN> --unclaim --feature <slug>`)
- AND cases (b), (c), and (d) MUST abort immediately with non-zero exit code (`1`), emitting `[ERR-CONFIG-FAILED]`, `[ERR-WAVE-DEADLOCK]` / `[ERR-DAG-CYCLE]`, or `[ERR-SPAWN-FAILED]` (atomically rolling back any Wave 2 claim to `ready-for-agent` while preserving resolved Wave 1 Ticket `01`) without entering an infinite retry loop

#### Scenario: [ERR-OBS-01] Graceful degradation when transcript.jsonl or execution-state.json is missing, permission-denied (EACCES), corrupt, or untrusted
- GIVEN a spawned worker whose `transcript.jsonl` does not exist on disk, raises `PermissionError` (`EACCES` via `chmod 000` on file or parent directory), has a path-traversal conversation ID (`../../etc/passwd`), OR whose `execution-state.json` contains truncated invalid JSON
- WHEN `resolve_transcript_path()` and `probe_worker_activity()` inspect worker liveness
- THEN `resolve_transcript_path()` MUST reject traversal IDs and return `None` without touching paths outside `<app_data_dir>/brain/`
- AND `probe_worker_activity()` MUST catch `PermissionError`, `OSError`, and `json.JSONDecodeError` silently, degrade gracefully to `state.json` / `execution-state.json` / ticket / git mtimes with `stage="unknown"` when stage JSON is unreadable, and never crash the watch loop

#### Scenario: [EDGE-MWAVE-01] Opt-in --single-wave exit and deferred Wave 2 seam collision progression across consecutive waves
- GIVEN either (a) `--frontier --native-watch --single-wave` on a 2-wave DAG (`01` -> `02`), OR (b) `--frontier --native-watch --allow-shared-tree` where Wave 1 Ticket `01` unblocks Wave 2 Tickets `02` and `03` that declare the exact same physical file in `**Seam:**`
- WHEN `run_multi_wave_loop()` executes
- THEN case (a) MUST exit with code `0` (`SINGLE_WAVE_COMPLETE`) immediately after Wave 1 (`01`) resolves without spawning Wave 2
- AND case (b) MUST resolve Ticket `01` in Wave 1, detect the seam collision between `02` and `03` on Wave 2 so only primary Ticket `02` is spawned (leaving `03` deferred in `ready-for-agent`), and automatically spawn Ticket `03` in Wave 3 once Ticket `02` resolves until `DAG_COMPLETE`

#### Scenario: [EDGE-MWAVE-02] Partial multi-ticket wave completion preserves active sibling monitoring while advancing newly unblocked tickets
- GIVEN `--frontier --native-watch --allow-shared-tree` on a DAG where Wave 1 spawns two orthogonal Tickets `01` and `02` concurrently, Ticket `03` is blocked solely by `01` (orthogonal to `02`), and Ticket `01` resolves while sibling Ticket `02` remains actively `in-progress`
- WHEN `run_multi_wave_loop()` detects Ticket `01` resolution
- THEN the loop MUST reconcile Ticket `01`, re-render `task-graph.md`, keep monitoring active sibling Ticket `02` without double-claiming or prematurely dropping it, spawn newly unblocked orthogonal Ticket `03` within the concurrency budget, and exit with `DAG_COMPLETE` only after all three tickets (`01`, `02`, `03`) resolve

#### Scenario: [AUTO-WATCH-01] --frontier --auto enters in-process run_multi_wave_loop uniformly across Antigravity and standalone terminals
- GIVEN a feature DAG with unblocked Ticket `01` and a working `agentapi` shim invoked under (a) `ANTIGRAVITY_AGENT=1` and (b) a standalone terminal (`ANTIGRAVITY_AGENT` unset)
- WHEN `spawn_main(["--frontier", "--auto", "--feature", "<slug>", "--root", "<ws>"], env=...)` executes
- THEN in BOTH environments `spawn_main()` MUST spawn Ticket `01`, flush the spawned tab diagnostic to `stdout`, and enter in-process `run_multi_wave_loop()` rather than exiting immediately after spawn or forking a detached OS daemon

#### Scenario: [ERR-AUTO-WATCH-01] --auto failure rolls back cleanly and implement-spawn skill retires detached OS daemon prose
- GIVEN (a) `spawn_main(["--frontier", "--auto", "--feature", "<slug>", "--root", "<ws>"])` where `agentapi` fails or `--stall-timeout 0` is supplied, AND (b) an inspection of `skills/implement-spawn/SKILL.md`
- WHEN `spawn_main()` executes and `skills/implement-spawn/SKILL.md` is audited
- THEN `spawn_main()` MUST fail fast with exit code `1` (rolling back any failed claim and never entering `run_multi_wave_loop()` on spawn failure)
- AND `skills/implement-spawn/SKILL.md` MUST document **Unified In-Process Auto-Watch** with zero references to detached OS watcher daemons or `AGY_DETACH_WATCHER=1`

#### Scenario: [EDGE-AUTO-WATCH-01] --auto honors --single-wave, --stall-timeout, --timeout, --allow-shared-tree, --limit, and explicit ticket targets on multi-ticket DAGs
- GIVEN a 2-ticket DAG (`01` -> `02`) invoked with (a) `spawn_main(["--frontier", "--auto", "--single-wave", "--stall-timeout", "120", "--timeout", "900", "--allow-shared-tree", "--limit", "2", "--feature", "<slug>"])` OR (b) `spawn_main(["01", "--auto", "--feature", "<slug>"])`
- WHEN `spawn_main()` delegates to `run_multi_wave_loop()` after spawning the initial wave
- THEN every watch flag (`single_wave=True`, `stall_timeout=120.0`, `max_wall_timeout=900.0`, `allow_shared_tree=True`, `max_concurrency=2`) MUST be forwarded accurately into `run_multi_wave_loop()`
- AND explicit ticket target `01 --auto` MUST pass `spawn_wave_fn=None` and `single_wave=True` so it monitors Ticket `01` in-process and exits `0` (`SINGLE_WAVE_COMPLETE`) once Ticket `01` resolves without crashing or spawning Ticket `02`

### Requirement: Dual-Engine Multi-Ticket Orchestration Routing Matrix
The orchestration, ticketing, and navigation runbooks (`skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, `skills/ask-matt/references/STARTER-PROMPTS.md`, `skills/ask-matt/SKILL.md`, and `skills/implement-spawn/SKILL.md`) plus repository architecture/state documentation (`ARCHITECTURE.md` and `PROJECT_STATE.md`) SHALL codify the Antigravity 2.x **Dual-Engine Multi-Ticket Orchestration** routing matrix with **Dual Handoff Output** (including the pre-fence model-picker tip and Work-Type Dynamic Model Tiering starter block) in `/to-tickets` and a **Maintenance-Only Spawner Freeze** for `/implement-spawn`, while strictly preserving **Lazy Verifier Activation**, **Progressive Disclosure Ceilings** (`<= 250` lines for `skills/implement/SKILL.md` and `skills/diagnosing-bugs/SKILL.md`, `<= 24,000` bytes per component body), and structural/routing validation invariants:
1. **Native `/swarm` (`workspace: "share"`) — Primary Engine for Parallel Multi-Ticket Waves**: Designated as the primary engine when an unblocked DAG frontier contains `>= 2` orthogonal tickets requiring parallel execution, executing the wave-by-wave DAG protocol in `skills/to-tickets/references/swarm-dag-playbook.md` with true Git worktree isolation (`workspace: "share"`), Worktree-Commit-Then-Land, live Swarm UI observability, proactive Wave-1 `swarm{action: "models"}` `{Neon, Hydrogen}` Work-Type Dynamic Model Tiering, in-place `Hydrogen` -> `Neon` escalation via `swarm{action: "model"}`, sibling fault isolation, and Lazy Verifier Activation (forbidding Turn 1 `swarm{action: "add"}` for `@verifier`; scaling 1 `@verifier` per 2–4 `@author` workers; permitting Fast Path only on clean 2-ticket leaf waves).
2. **Dual Handoff Output & Model-Picker Tip in `/to-tickets` (`skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, `skills/ask-matt/references/STARTER-PROMPTS.md`)**:
   - **Frontier Size `1`**: Emit strictly the 1-line `/implement <ticket-path>` command inside a 4-backtick bash block (suppressing both the model-picker tip and the `/swarm` starter block).
   - **Frontier Size `>= 2` Orthogonal Tickets**: Emit **both** the individual 1-line `/implement <ticket-path>` commands (preserving `[DASH-02]` single-ticket flexibility) **and** a single concise **model-picker tip line** immediately ABOVE (outside) the copy-pasteable 4-backtick `/swarm` starter fence across all three synchronized docs (`skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/ask-matt/references/STARTER-PROMPTS.md`) reminding operators to open a **fresh tab** on a **Single Strong Model (`Neon`)** rather than running inside the Command Center tab or using Antigravity Orchestrator Mode (because worker tiering across `{Neon, Hydrogen}` is handled dynamically by the playbook). The 4-backtick `/swarm` starter block itself MUST remain strictly identical field-for-field across all three documents—containing `/swarm` invocation targeting `<feature-slug>`, pointer to `.scratch/<slug>/task-graph.md`, pointer to `.agents/plugins/agy-matt/skills/to-tickets/references/swarm-dag-playbook.md`, proactive Wave-1 `swarm{action: "models"}` `{Neon, Hydrogen}` Work-Type Dynamic Model Tiering (replacing stale `omitting model so workers inherit` default-all text), and wave-to-`DAG_COMPLETE` execution via `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>` concluding by reporting `DAG_COMPLETE` back to the Command Center tab (never emitting `/code-review --fix` inside the `/swarm` tab), while omitting `/implement-spawn` from default chat output.
3. **Maintenance-Only Freeze for `/implement-spawn` (`skills/implement-spawn/SKILL.md`, `skills/ask-matt/SKILL.md`, `scripts/agy_matt/spawner.py`, `ARCHITECTURE.md`, `PROJECT_STATE.md`)**: Freeze `/implement-spawn` (`scripts/agy_matt/spawner.py`) as a **maintenance-only fallback** (bugfixes only, zero new parallel-orchestration features), reserved specifically for long sequential DAGs (`> 8` tickets) requiring isolated top-level sidebar tabs per ticket or unattended standalone terminal runs (`agy-matt spawn --frontier --auto`), while preserving 100% backward compatibility, existing CLI flags (`--frontier --auto --single-wave`, `--allow-shared-tree`, `--native-watch`, `--stall-timeout`), and all existing `spawner.py` unit/integration tests.
4. **`run_workflow` — Strictly Scoped to Read-Only Discovery & Evaluation Fan-Outs**: Documented exclusively for read-only parallel fan-outs (research or 2-axis review + security audit aggregation) with explicit documentation of its two Antigravity 2.x runtime constraints: (a) workflow agents follow the active permission preset and pause in their own conversation for ungranted approvals, and (b) any single failure inside `parallel()` cancels all sibling agents. Mutable multi-ticket implementation waves MUST NOT be routed to `run_workflow`.
5. **Integrity & Routing Evaluator Preservation**: Structural validation across all modified skill/reference/agent files MUST pass `FrontmatterValidator.validate_skill()`, `FrontmatterValidator.validate_skill_reference_navigation()`, `LinkIntegrityValidator.validate_all()`, and `./scripts/verify-plugin-integrity.sh --run-tests` under ADR 0059. Editing any skill runbook MUST preserve `scripts/internal/verify_routing.py#run_routing_evaluation` at `>= 95%` routing accuracy and `0` description collisions (`< 0.50` warn, `< 0.75` error) across all `351` pairs across all `27` skills.

**Seam**: `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, `skills/ask-matt/references/STARTER-PROMPTS.md`, `skills/implement-spawn/SKILL.md`, `skills/ask-matt/SKILL.md`, `scripts/agy_matt/spawner.py#spawn_main`, `scripts/internal/verify_integrity.py#LinkIntegrityValidator.validate_all`, `scripts/internal/verify_routing.py#run_routing_evaluation`, `ARCHITECTURE.md`, `PROJECT_STATE.md`

#### Scenario: [DUAL-ENG-01] Dual-Engine Multi-Ticket Orchestration matrix codified across implement-spawn, to-tickets, and ask-matt
- GIVEN `skills/implement-spawn/SKILL.md`, `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/ask-matt/SKILL.md`
- WHEN `./scripts/verify-plugin-integrity.sh --run-tests` audits the plugin manifest, references, and routing tables
- THEN all files MUST designate native `/swarm` (`workspace: "share"`) as the primary engine for parallel multi-ticket waves, `/implement-spawn` (`agy-matt spawn --feature <slug>`) as the maintenance-only standalone sidebar-tab fallback (`> 8`-ticket sequential DAGs or standalone terminal `--frontier --auto`), and `run_workflow` strictly for read-only discovery and evaluation fan-outs

#### Scenario: [DUAL-ENG-02] Explicit run_workflow runtime constraints, Lazy Verifier Activation, and zero routing collisions
- GIVEN `skills/implement-spawn/SKILL.md`, `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, `skills/ask-matt/SKILL.md`, and all `27` skill manifests under `skills/*/SKILL.md`
- WHEN an engineer consults the multi-engine routing rules and executes `python3 scripts/internal/verify_routing.py`
- THEN the documentation MUST preserve both `run_workflow` constraints (permission-preset / ungranted-approval pause behavior; any single failure inside `parallel()` cancels sibling agents) and strictly bar routing mutable implementation waves to `run_workflow`
- AND Lazy Verifier Activation (forbidding Turn 1 `swarm{action: "add"}` for `@verifier`; scaling 1 `@verifier` per 2–4 `@author` workers) MUST remain intact, while `verify_routing.py` exits `0` with `0` collisions across all `351` pairs (`< 0.50` warn, `< 0.75` error) and `>= 95%` routing accuracy

#### Scenario: [ERR-DUAL-ENG-01] Integrity validator rejects broken reference navigation, missing backlinks, or primary skill ceiling overflow
- GIVEN a modified `skills/to-tickets/references/swarm-dag-playbook.md` lacking a backlink to `../SKILL.md` or colliding on a heading anchor, OR a modified `skills/implement/SKILL.md` or `skills/diagnosing-bugs/SKILL.md` exceeding `250` physical lines
- WHEN `FrontmatterValidator.validate_skill()` (via `./scripts/verify-plugin-integrity.sh`) and `FrontmatterValidator.validate_skill_reference_navigation(Path("skills/to-tickets/SKILL.md"))` execute
- THEN `FrontmatterValidator.validate_skill()` MUST emit `SKILL_LINE_COUNT_EXCEEDED` (exit code `1` via `verify_integrity.py`) and `FrontmatterValidator.validate_skill_reference_navigation()` MUST emit `MISSING_BACKLINK` or `ANCHOR_COLLISION` pinpointing the offending file

#### Scenario: [EDGE-DUAL-ENG-01] Frontier-size boundary routing selects the optimal engine without overlap
- GIVEN an unblocked DAG frontier of size `1` versus size `>= 2` with orthogonal seams versus a `> 8`-ticket sequential DAG or standalone headless terminal run
- WHEN the routing matrix in `ask-matt`, `to-tickets`, and `implement-spawn` is evaluated
- THEN frontier size `1` MUST route to `/implement`, orthogonal parallel waves (size `>= 2`, up to `<= 8` advisory soft cap) MUST route primarily to native `/swarm` (`workspace: "share"`), and `> 8`-ticket sequential sidebar-tab or unattended standalone terminal runs MUST route to the frozen `/implement-spawn --feature <slug> --frontier --auto` fallback at serial concurrency `1`

#### Scenario: [DUAL-HANDOFF-01] Multi-ticket frontier (>= 2) emits pre-fence model-picker tip and synchronized 4-backtick /swarm dynamic-tiering starter block
- GIVEN an unblocked DAG frontier containing `>= 2` orthogonal `ready-for-agent` tickets for `<feature-slug>` governed by `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/ask-matt/references/STARTER-PROMPTS.md`
- WHEN `/to-tickets` Step 5 formats the Command Center handoff output and parity tests inspect all three documents
- THEN `/to-tickets` MUST emit individual 1-line `/implement <ticket-path>` commands, a single concise model-picker tip line immediately ABOVE (outside) the 4-backtick fence reminding operators to open a **fresh tab** on a **Single Strong Model (`Neon`)** instead of running in Command Center or Orchestrator Mode, AND a single copy-pasteable 4-backtick `/swarm` starter block referencing `<feature-slug>`, `.scratch/<slug>/task-graph.md`, `.agents/plugins/agy-matt/skills/to-tickets/references/swarm-dag-playbook.md`, proactive Wave-1 `swarm{action: "models"}` `{Neon, Hydrogen}` dynamic tiering, and Strict CC Hub `DAG_COMPLETE` report-back to Command Center (without emitting `/code-review --fix`)
- AND the 1-line model-picker tip MUST appear immediately ABOVE (outside) the 4-backtick fence across all three documents, while the 4-backtick `/swarm` starter block MUST match identically field-for-field across all three documents and omit `/implement-spawn` from default chat handoff output

#### Scenario: [SPAWN-FREEZE-01] Maintenance-Only Spawner Freeze documented consistently while preserving spawner.py backward compatibility and tests
- GIVEN `skills/implement-spawn/SKILL.md`, `skills/ask-matt/SKILL.md`, `ARCHITECTURE.md`, `PROJECT_STATE.md`, and `scripts/agy_matt/spawner.py#spawn_main`
- WHEN the repository is audited and `tests/test_agy_matt_spawner.py` executes
- THEN all four documentation/skill files MUST explicitly classify `/implement-spawn` (`spawner.py`) as a **maintenance-only fallback** (bugfixes only, zero new parallel-orchestration features) reserved for `> 8`-ticket sequential sidebar-tab DAGs or unattended standalone terminal runs
- AND `spawn_main()` and all existing `spawner.py` flags, behaviors, and unit/integration tests MUST pass 100% with zero breaking changes

#### Scenario: [ERR-DUAL-HANDOFF-01] LinkIntegrityValidator rejects broken playbook path or missing STARTER-PROMPTS anchor in /to-tickets handoff docs
- GIVEN a broken relative link or missing playbook path referenced in `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, or `skills/ask-matt/references/STARTER-PROMPTS.md`
- WHEN `LinkIntegrityValidator.validate_all()` executes via `./scripts/verify-plugin-integrity.sh`
- THEN validation MUST fail with exit code `1` emitting `BROKEN_INTERNAL_LINK` or `BROKEN_ANCHOR` identifying the exact offending file and line number

#### Scenario: [EDGE-DUAL-HANDOFF-01] Single-ticket frontier (size 1) suppresses both model-picker tip and /swarm starter block and emits strictly 1-line /implement
- GIVEN an unblocked DAG frontier containing exactly `1` `ready-for-agent` ticket (or all other tickets blocked/in-progress)
- WHEN `/to-tickets` Step 5 emits the Command Center handoff output
- THEN `/to-tickets` MUST emit strictly the single 1-line `/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md` command inside a 4-backtick bash block and MUST suppress both the `/swarm` model-picker tip line and the multi-ticket `/swarm` starter block

#### Scenario: [ERR-DUAL-HANDOFF-02] Starter block parity test rejects cross-doc drift, tip leakage inside fence, or hardcoded vendor slugs
- GIVEN `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/ask-matt/references/STARTER-PROMPTS.md`
- WHEN the standardized 4-backtick `/swarm` block extractor compares all three documents
- THEN any field divergence across the three 4-backtick `/swarm` blocks, any placement of the model-picker tip prose inside the copy-pasteable 4-backtick fence, any stale `omitting model so workers inherit` or `emit /code-review --fix` instruction inside the `/swarm` starter block, or any hardcoded versioned vendor model slug MUST fail verification

### Requirement: Gemini 4 Calibration: Inherit-First Model Policy, Cohesive Slice Sizing, and Risk-Gated Micro-Swarm
The subagent definitions (`agents/*.md`), ticket decomposition engine (`skills/to-tickets/SKILL.md`, `skills/to-tickets/resources/ticket-template-local.md`, `skills/to-tickets/resources/ticket-template-github.md`), execution runbook (`skills/implement/SKILL.md`, `skills/implement-spawn/SKILL.md`, `rules/AGENTS.md`), and static integrity suite (`scripts/internal/verify_integrity.py`) MUST be calibrated for Gemini 4 high-reasoning models:
1. **Inherit-First Model Policy**: All 8 bundled subagent definitions under `agents/*.md` (`spec-implementer.md`, `code-reviewer.md`, `bug-diagnoser.md`, `primary-researcher.md`, `design-explorer.md`, `prototype-builder.md`, `issue-triager.md`, `security-auditor.md`) MUST declare `model: inherit` in YAML frontmatter (retiring legacy hardcoded `model: pro` and `model: flash` pins). `skills/implement-spawn/SKILL.md` MUST remove legacy `--model=flash` defaults, documenting that `--model` is omitted by default on `agentapi new-conversation` unless explicitly overridden via `--model` or `AGY_WORKER_MODEL`. `FrontmatterValidator.validate_agent()` in `scripts/internal/verify_integrity.py` MUST enforce `model: inherit` across all bundled `agents/*.md` files, emitting `AGENT_MODEL_POLICY_VIOLATION` on hardcoded legacy model pins or missing/invalid `model` declarations.
2. **Cohesive Slice Sizing (`[UP-02]`)**: Replace the rigid `<= 2` Given/When/Then scenario cap with **Cohesive Slice Sizing**: target **4–6 related Given/When/Then scenarios** per cohesive vertical slice on a single architectural seam fitting comfortably within one clean context window, splitting into sequential tickets only across distinct seams, conflicting physical files (`[SEAM-MUTEX-01]`), or context bounds. Keep `skills/to-tickets/SKILL.md`, `skills/to-tickets/resources/ticket-template-local.md`, `skills/to-tickets/resources/ticket-template-github.md`, and `ManifestValidator.validate_ticket_templates()` in `scripts/internal/verify_integrity.py` consistent while preserving `[UP-01]`, `[UP-02]`, `[UP-03]`, `[CLONE-01]`, concrete `#symbol` seam anchors, targeted `-t`/`-k` verification commands, and `## Completion Protocol`.
3. **Risk-Gated Micro-Swarm & Calibrated `--direct`**: Maintain `skills/implement/SKILL.md` (strictly `<= 250` lines), `rules/AGENTS.md`, and `tests/test_micro_swarm.py` so Single-Hop `spec-implementer` + physical Double-Verification Gate remains the default Fast Path (`<= 1` retry cycle, 100% Deep Verification, zero attack surface or schema changes), Stage 2 Active Improvement Worker (`TypeName: "self"`, `Active Improvement Worker`) is strictly risk-triggered (retries `>= 2`, `Unverified` warnings/edge cases, schema migrations/mutations, or public attack surfaces `**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`), and `--direct` is clearly authorized for small self-contained cohesive slices (`<= 2` files) as well as trivial hotfixes.

#### Scenario: [MODEL-INH-01] All eight bundled agents declare model: inherit and implement-spawn omits --model by default
- GIVEN all 8 agent manifests under `agents/*.md`, `skills/implement-spawn/SKILL.md`, and `scripts/internal/implement_spawn.py#spawn_conversation_tab`
- WHEN `FrontmatterValidator.validate_agent()` audits `agents/*.md` and `spawn_conversation_tab()` constructs the `agentapi new-conversation` argv without `--model` or `AGY_WORKER_MODEL`
- THEN every single agent manifest in `agents/*.md` MUST parse with `model == "inherit"` (zero hardcoded `pro` or `flash` pins)
- AND `skills/implement-spawn/SKILL.md` MUST NOT document `--model=flash` as a default, and `spawn_conversation_tab()` MUST omit `--model` from the `agentapi new-conversation` command vector by default

#### Scenario: [SLICE-COH-01] Cohesive Slice Sizing (4-6 scenarios per seam slice) enforced across to-tickets, templates, and validator
- GIVEN `skills/to-tickets/SKILL.md`, `skills/to-tickets/resources/ticket-template-local.md`, `skills/to-tickets/resources/ticket-template-github.md`, and `ManifestValidator.validate_upstream_ticket_standards()`
- WHEN `./scripts/verify-plugin-integrity.sh` executes against the repository
- THEN `skills/to-tickets/SKILL.md` and both ticket templates MUST codify **Cohesive Slice Sizing** targeting `4–6` cohesive Given/When/Then scenarios on a single seam/domain slice fitting one clean session (splitting only across distinct seams, conflicting files, or context bounds) while retaining `[UP-01]`, `[UP-02]`, `[UP-03]`, `[CLONE-01]`, `#symbol` seams, and targeted `-t`/`-k` verification contracts
- AND `ManifestValidator.validate_upstream_ticket_standards()` MUST pass with zero errors without requiring rigid `<= 2` micro-slicing prose

#### Scenario: [MICRO-RISK-01] Risk-gated Stage 2 Active Improvement Worker and <= 2 files --direct authorization
- GIVEN `skills/implement/SKILL.md`, `rules/orchestration/trigger-a-spec-and-implementation.md`, and `ManifestValidator.validate_single_hop_builder_invariants()`
- WHEN auditing `/implement` execution routing and running `./scripts/verify-plugin-integrity.sh`
- THEN Fast Path (`[ADAPT-01]`) MUST clear clean leaf slices (`<= 1` retry cycle, `100% Deep Verification`, zero attack surface / schema changes) directly to Double-Verification Gate, while Escalation Path (`[ADAPT-02]`) MUST trigger Stage 2 Active Improvement Worker (`TypeName: "self"`) strictly on `>= 2` retry cycles, `Unverified` warnings, schema mutations/migrations, or public attack surfaces (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`)
- AND `--direct` MUST be explicitly authorized for small self-contained cohesive slices (`<= 2` files) while `skills/implement/SKILL.md` stays strictly `<= 250` lines

#### Scenario: [ERR-MODEL-INH-01] Validator rejects hardcoded pro/flash agent pins and spawner rejects empty model overrides
- GIVEN a modified `agents/code-reviewer.md` declaring `model: pro`, a modified `agents/primary-researcher.md` declaring `model: flash`, an agent omitting `model`, OR a CLI call `scripts/agy-matt spawn 01 --model ""`
- WHEN `FrontmatterValidator.validate_agent()` or `implement_spawn_entrypoint()` executes
- THEN `FrontmatterValidator.validate_agent()` MUST reject every non-`inherit` or missing `model` field with `ValidationError(..., "AGENT_MODEL_POLICY_VIOLATION", ...)` and exit code `1`
- AND `implement_spawn_entrypoint()` MUST reject empty `--model ""` with `[ERR-CONFIG-FAILED]` and exit code `1`

#### Scenario: [ERR-SLICE-COH-01] Validator rejects regression to rigid <= 2 micro-slicing or missing concrete seam/verification contracts
- GIVEN a modified `skills/to-tickets/SKILL.md` or ticket template reverting to a rigid `"maximum of 2"` / `"<= 2 scenarios"` ceiling, omitting Cohesive Slice Sizing (`4–6` scenarios), or dropping `#symbol` seam / targeted `-t`/`-k` verification / `## Completion Protocol` requirements
- WHEN `ManifestValidator.validate_upstream_ticket_standards()` validates the workspace
- THEN validation MUST fail with exit code `1` emitting `UPSTREAM_TICKET_STANDARDS_VIOLATION` identifying the offending skill or template file

#### Scenario: [EDGE-MODEL-INH-01] Explicit --model CLI flag and AGY_WORKER_MODEL env var override inherit cleanly without mutating agent manifests
- GIVEN an operator passing `--model=pro` on CLI or setting `AGY_WORKER_MODEL=flash` in environment (with CLI taking precedence over `AGY_WORKER_MODEL`, and both taking precedence over `inherit`)
- WHEN `resolve_worker_model()` and `spawn_conversation_tab()` construct the `agentapi new-conversation` command
- THEN `--model=<override>` MUST be forwarded strictly to that `agentapi` invocation while `agents/*.md` remain unmutated at `model: inherit`

### Requirement: Branch-First Inception Commit, Ultra-Lean Brief Harmonization, and Model-Agnostic Rules Calibration
The specification inception runbook (`skills/to-spec/SKILL.md`), Command Center handoff specification (`skills/to-tickets/SKILL.md`), universal behavior guardrails (`rules/AGENTS.md`), evaluation runbooks (`skills/implement/SKILL.md`, `skills/code-review/SKILL.md`, `skills/security-audit/SKILL.md`), and structural integrity validators (`scripts/internal/verify_integrity.py`) MUST eliminate `main`-branch pollution, remove multi-line brief contradictions, and calibrate sandbox/branding rules:
1. **Branch-First Inception Commit (`/to-spec` Step 1)**: Reorder `skills/to-spec/SKILL.md` Step 1 Pre-Flight strictly to: (1) validate lowercase kebab-case feature slug (`[ERR-BRANCH-SLUG]`), (2) verify base branch alignment (`main`, `master`, or `feat/<feature-slug>`, `[ERR-BRANCH-NESTED]`), (3) inspect `git status --porcelain` to reject ANY dirty non-inception code files (`[ERR-BRANCH-DIRTY]`, including mixed working trees containing both dirty inception docs and dirty code files like `src/app.ts`) while whitelisting inception domain documents (`GLOSSARY.md`, `GLOSSARY-MAP.md`, `CONTEXT.md`, `docs/adr/*`, plus any custom domain documentation paths declared in `docs/agents/domain.md`, e.g. `docs/domain-model.md`) *without* switching branches or committing on `main`, (4) verify zero Git lock files (`[ERR-BRANCH-LOCK]`) and execute `git checkout -b feat/<feature-slug>` (or idempotent `git checkout feat/<feature-slug>`, `[EDGE-BRANCH-EXISTS]`), and (5) ONLY AFTER confirming `git branch --show-current == feat/<feature-slug>`, stage and commit any pending inception domain documents onto `feat/<feature-slug>`. Zero inception commits may ever land on `main` or `master`. <!-- drift-ignore -->
2. **Ultra-Lean Handoff Harmonization (`skills/to-tickets/SKILL.md`)**: Remove the contradictory multi-line `CODE_REVIEW_RESULT` schema dump template and `"strictly prohibits emitting a bare 1-line command"` mandate from `skills/to-tickets/SKILL.md` Step 5 (`[BRIEF-01]`), standardizing ALL Command Center evaluation and delivery handoffs universally on **Ultra-Lean Handoff** 1-line commands enclosed in 4-backtick bash blocks (`/code-review --fix`, `/security-audit --fix`, `/pr`, `/implement fix`) aligned with `[LEAN-CMD-01]` and `[LEAN-EVAL-01]`.
3. **Model-Agnostic Rules Branding & Session-Scoped Sandbox Fallback (`[SANDBOX-01]`)**: Keep universal behavior guardrails model-agnostic inside `rules/AGENTS.md` (completely retiring obsolete `"Gemini & Argon"` branding and redundant multi-file rule sprawl under [ADR 0059](../../adr/0059-native-first-alignment-anti-bloat-and-structural-validation.md)), calibrate **Session-Scoped Sandbox Fallback** across `rules/AGENTS.md` and Main Flow `<strict_guardrails>` snippets (`skills/implement/SKILL.md`, `skills/to-spec/SKILL.md`, `skills/code-review/SKILL.md`, `skills/security-audit/SKILL.md`) to attempt `BypassSandbox: false` first once per session on healthy hosts and switch to direct `BypassSandbox: true` with atomic commands (`[EDGE-SANDBOX-01]`) for the remainder of that session ONLY upon observing `readonly /etc/*: globs not supported`, and enforce `ManifestValidator.validate_rules()` and `ManifestValidator.validate_rule_size_limit()` keeping `rules/AGENTS.md` strictly within budget.

#### Scenario: [BRANCH-FIRST-01] Branch-First Inception Commit in /to-spec switches to feat/<slug> before committing CONTEXT.md and custom domain docs
- GIVEN a repository checked out on `main` whose `docs/agents/domain.md` declares a custom domain doc path (`docs/domain-model.md`) with uncommitted `GLOSSARY.md`, `GLOSSARY-MAP.md`, `CONTEXT.md`, `docs/adr/0057-new.md`, and `docs/domain-model.md`, and zero dirty source code files
- WHEN the operator executes the `/to-spec` Step 1 Pre-Flight branch inception script for feature slug `my-feature`
- THEN Step 1 MUST validate the slug and base branch, execute `git checkout -b feat/my-feature` FIRST, and ONLY AFTER confirming `git branch --show-current == feat/my-feature` stage and commit all whitelisted inception domain documents (`GLOSSARY.md`, `GLOSSARY-MAP.md`, `CONTEXT.md`, `docs/adr/0057-new.md`, `docs/domain-model.md`) onto `feat/my-feature`
- AND `git rev-parse main` MUST remain completely unchanged with zero inception commits created on `main`

#### Scenario: [LEAN-BRIEF-01] Universal Ultra-Lean 1-line Command Center handoffs without contradictory CODE_REVIEW_RESULT dump blocks
- GIVEN `skills/to-tickets/SKILL.md` Step 5 and `ManifestValidator.validate_session_anchor_state_invariants()`
- WHEN auditing Command Center evaluation and delivery handoff instructions via `./scripts/verify-plugin-integrity.sh`
- THEN `skills/to-tickets/SKILL.md` MUST emit Ultra-Lean 1-line commands enclosed in 4-backtick bash blocks (`/code-review --fix`, `/security-audit --fix`, `/pr`, `/implement fix`) consistently aligned with `rules/AGENTS.md` (`[LEAN-CMD-01]`)
- AND `skills/to-tickets/SKILL.md` MUST contain zero multi-line `CODE_REVIEW_RESULT` handoff schema dumps and zero `"strictly prohibits emitting a bare 1-line command"` clauses while all coupled Step 4/5 validators remain green

#### Scenario: [RULES-CAL-01] Model-agnostic Agent Behavior Guardrails and Session-Scoped Sandbox Fallback within 20 KB rule ceiling
- GIVEN `rules/gemini-behavior-guardrails.md`, `rules/AGENTS.md`, `rules/subagent-orchestration.md`, `rules/orchestration/trigger-a-spec-and-implementation.md`, and `<strict_guardrails>` across Main Flow skills (`implement`, `to-spec`, `code-review`, `security-audit`)
- WHEN `ManifestValidator.validate_rules()`, `validate_rule_size_limit()`, and `validate_orchestration_invariants()` execute
- THEN `rules/gemini-behavior-guardrails.md` MUST retain its filename and Sections 1–10 for include/validator compatibility, use `# Agent Behavior Guardrails` with zero `"Gemini & Argon"` branding, and specify **Session-Scoped Sandbox Fallback** (attempt sandboxed first once per session; switch to direct `BypassSandbox: true` with atomic commands `[EDGE-SANDBOX-01]` for the remainder of that session only after observing `readonly /etc/*: globs not supported`)
- AND the recursively expanded UTF-8 footprint of `rules/AGENTS.md` MUST measure strictly `<= 20,000` bytes

#### Scenario: [ERR-BRANCH-FIRST-01] /to-spec Step 1 rejects mixed dirty trees, dirty code files, invalid slugs, nested branches, and git lock IO errors without touching main
- GIVEN a repository on `main` containing (a) a mixed dirty working tree with BOTH uncommitted `CONTEXT.md` AND uncommitted `src/app.ts`, OR (b) an uncommitted code edit alone (`src/app.py`), OR (c) an invalid slug (`Bad_Slug!`), OR (d) an unrelated active branch (`feat/other`), OR (e) an active `.git/index.lock` / read-only `.git` directory causing `git checkout -b` IO failure
- WHEN `/to-spec` Step 1 Pre-Flight executes
- THEN Step 1 MUST halt immediately with exit code `1` emitting `[ERR-BRANCH-DIRTY]`, `[ERR-BRANCH-SLUG]`, `[ERR-BRANCH-NESTED]`, or `[ERR-BRANCH-LOCK]` BEFORE switching branches and BEFORE committing `CONTEXT.md`
- AND `main` MUST have zero new commits and zero staged or mutated repository state

#### Scenario: [ERR-RULES-CAL-01] Integrity validator rejects legacy branding, multi-line brief regressions, unconditional sandbox bypass, or >20 KB rule bloat
- GIVEN a modified workspace where (a) `rules/gemini-behavior-guardrails.md` reintroduces `"Gemini & Argon"` or unconditional `"without attempting BypassSandbox: false first"` / pre-emptive `BypassSandbox: true` on all hosts, OR (b) `skills/to-tickets/SKILL.md` reintroduces a multi-line `CODE_REVIEW_RESULT` chat handoff template or `"strictly prohibits emitting a bare 1-line command"`, OR (c) expanded `rules/AGENTS.md` exceeds `20,000` UTF-8 bytes
- WHEN `ManifestValidator.validate_orchestration_invariants()`, `validate_session_anchor_state_invariants()`, and `validate_rule_size_limit()` execute
- THEN validation MUST fail with exit code `1` emitting `ORCHESTRATION_INVARIANT_VIOLATION`, `SESSION_ANCHOR_STATE_VIOLATION`, or `RULE_SIZE_LIMIT_EXCEEDED` pinpointing the exact regression

#### Scenario: [EDGE-BRANCH-FIRST-01] Idempotent checkout onto existing feat/<slug> branch commits pending GLOSSARY.md and CONTEXT.md strictly on feature branch
- GIVEN a repository on `main` where `feat/existing-track` already exists locally and uncommitted `GLOSSARY.md`, `CONTEXT.md`, and `docs/adr/0058-decision.md` reside in the working tree
- WHEN `/to-spec` Step 1 Pre-Flight executes for slug `existing-track`
- THEN Step 1 MUST switch idempotently via `git checkout feat/existing-track` (`[EDGE-BRANCH-EXISTS]`) and commit `GLOSSARY.md`, `CONTEXT.md`, and `docs/adr/0058-decision.md` strictly onto `feat/existing-track`, leaving `main` completely untouched

### Requirement: Retro Consumer Plugin Boundary Guard, Mode Detection, and Two-Bucket Proposals
The `/retro` skill runbook (`skills/retro/SKILL.md`), retrospective proposal template (`skills/retro/resources/retro-artifact-template.md`), and hook proposal template (`skills/retro/resources/hook-proposal-template.json`) MUST enforce **Authoring vs. Consumer Mode Detection**, the universal **Consumer Plugin Boundary Guard**, and **Two-Bucket Chat Proposals** with an opt-in **Upstream Plugin Friction Report**:
1. **Deterministic Mode Detection (Step 1)**: `/retro` MUST classify the active workspace deterministically at Step 1 before formulating any remediation candidates:
   - **Authoring Mode** activates **if and only if** `<workspace_root>/plugin.json` exists, parses as valid JSON with exact `"name": "agy-matt"`, AND `<workspace_root>` is NOT located inside `.agents/plugins/` or `~/.gemini/config/plugins/`.
   - **Consumer Mode (Fail-Closed Default)** activates for every other workspace, including consumer projects without `plugin.json`, consumer projects with malformed or unreadable `plugin.json`, consumer projects that author their own unrelated Antigravity plugin (`plugin.json` with `"name"` other than `"agy-matt"`), and invocations rooted inside plugin installation directories.
2. **Universal Consumer Plugin Boundary Guard**: Direct mutations (`write_file`, `edit_file`, or shell edits) targeting `.agents/plugins/agy-matt/**` or `~/.gemini/config/plugins/agy-matt/**` MUST be strictly prohibited in **BOTH** Consumer Mode and Authoring Mode (protecting dogfooding copies installed inside the authoring repository).
3. **Explicit Mode-Scoped Remediation Target Maps**:
   - In **Consumer Mode**, valid remediation targets MUST be confined strictly to workspace-owned files: `AGENTS.md`, `GLOSSARY.md` (navigation pointers), `CODING_STANDARDS.md`, `.agents/rules/*.md` (reviewer standards / rules bloat extraction), `.agents/hooks.json` (Antigravity lifecycle hooks), project `scripts/`, and project linter/typecheck/CI configs. Consumer Mode MUST NEVER target `rules/AGENTS.md`, root `hooks.json` (unless authoring a non-`agy-matt` plugin), or any file under `.agents/plugins/agy-matt/**`.
   - In **Authoring Mode**, valid remediation targets MUST be canonical source files at the repository root (`rules/*.md`, `hooks.json`, `skills/**`, `scripts/**`, `CODING_STANDARDS.md`, `AGENTS.md`), synced to installed plugin bundles strictly via the GitHub-first `install.sh` protocol.
4. **Two-Bucket Chat Proposals & Opt-In Upstream Plugin Friction Report**: `/retro` MUST present findings directly in chat (without mandatory Brain UI Artifact mirroring) grouped into two explicit buckets: (a) **Project Environment Fixes** (actionable workspace-owned candidates with exact target paths ranked by severity) and (b) **Upstream `agy-matt` Friction** *(read-only triage)* (friction caused by bugs, gaps, or limitations in `agy-matt` itself). Explicit operator sign-off via `ask_question` MUST be required before modifying or writing any workspace file. A portable upstream issue brief at `.scratch/retro-upstream-agy-matt.md` MUST be written **strictly opt-in** only when the operator approves upstream friction items, leaving `.agents/plugins/agy-matt/**` untouched.
5. **Workspace-Native Hook Proposal Template**: `skills/retro/resources/hook-proposal-template.json` MUST remain valid JSON targeting `.agents/hooks.json` and project-native verification commands, completely removing the retired legacy verify-build shell script reference.

#### Scenario: [RETRO-MODE-01] Deterministic Authoring vs. Consumer Mode classification at Step 1
- GIVEN two workspaces: (a) the canonical `agy-matt` authoring checkout at `/srv/agy-workspaces/booster/agy-matt` containing root `plugin.json` with `"name": "agy-matt"` outside plugin install paths, and (b) a downstream consumer workspace containing `.agents/plugins/agy-matt/` with no root `plugin.json`
- WHEN `/retro` executes Step 1 workspace classification in each workspace
- THEN the canonical authoring repository MUST classify as **Authoring Mode** with valid root remediation targets (`rules/*.md`, `hooks.json`, `skills/**`, `scripts/**`, `CODING_STANDARDS.md`, `AGENTS.md`)
- AND the downstream consumer workspace MUST classify as **Consumer Mode** with valid workspace-owned remediation targets (`AGENTS.md`, `GLOSSARY.md`, `CODING_STANDARDS.md`, `.agents/rules/*.md`, `.agents/hooks.json`, project `scripts/`, and project CI/linter configs)

#### Scenario: [RETRO-GUARD-01] Universal Consumer Plugin Boundary Guard blocks vendored bundle mutations across both modes
- GIVEN a `/retro` session executing in either **Consumer Mode** (with `.agents/plugins/agy-matt/` and `~/.gemini/config/plugins/agy-matt/` present) or **Authoring Mode** (with a dogfooding copy at `.agents/plugins/agy-matt/`)
- WHEN `/retro` formulates or applies approved environment remediations across the 7 audit categories (including automated checks, coding standards, and rules bloat)
- THEN `/retro` MUST strictly prohibit any `write_file`, `edit_file`, or shell mutation targeting `.agents/plugins/agy-matt/**` or `~/.gemini/config/plugins/agy-matt/**` in both modes
- AND in Consumer Mode, lifecycle hook proposals MUST target `.agents/hooks.json` using project-native verification commands from `hook-proposal-template.json` while coding standard rules target `CODING_STANDARDS.md` or `.agents/rules/*.md` rather than `rules/AGENTS.md`

#### Scenario: [RETRO-BUCKET-01] Two-bucket chat presentation and opt-in upstream friction report after explicit sign-off
- GIVEN a Consumer Mode `/retro` session that identifies both workspace-owned friction (e.g., missing `.agents/hooks.json` typecheck gate and missing `AGENTS.md` navigation pointer) and upstream `agy-matt` plugin friction (e.g., a bug in an `agy-matt` script)
- WHEN `/retro` presents proposals to the operator and requests confirmation via `ask_question`
- THEN `/retro` MUST render proposals directly in chat (with zero mandatory Brain UI Artifact mirroring) separated into **Project Environment Fixes** and read-only **Upstream `agy-matt` Friction**
- AND `/retro` MUST modify zero files prior to explicit operator approval via `ask_question`
- AND when the operator explicitly approves the upstream friction item, `/retro` MUST write a portable triage brief to `.scratch/retro-upstream-agy-matt.md` while keeping `.agents/plugins/agy-matt/**` completely unmodified

#### Scenario: [ERR-RETRO-01] Fail-closed Consumer Mode fallback on malformed plugin.json and ban on legacy vendor paths
- GIVEN a workspace whose root `plugin.json` is malformed JSON, missing `"name"`, unreadable due to permissions, or contains `"name": "other-tool"`, AND an audit of `skills/retro/SKILL.md`, `skills/retro/resources/retro-artifact-template.md`, and `skills/retro/resources/hook-proposal-template.json`
- WHEN `/retro` evaluates Step 1 mode detection and prepares hook or rule proposals
- THEN Step 1 mode detection MUST fail closed into **Consumer Mode** without throwing an unhandled parse exception or assuming Authoring Mode
- AND `skills/retro/resources/hook-proposal-template.json` MUST NOT reference `./skills/implement/scripts/verify-build.sh`, and Consumer Mode templates MUST NOT instruct writing to `rules/AGENTS.md` or root `hooks.json`

#### Scenario: [ERR-RETRO-02] Symlinked plugin.json and path-traversal remediation targets fail closed under Consumer Plugin Boundary Guard
- GIVEN a consumer workspace where either (a) `<workspace_root>/plugin.json` is a symlink resolving into `.agents/plugins/agy-matt/plugin.json` or `~/.gemini/config/plugins/agy-matt/plugin.json`, OR (b) a candidate remediation target uses relative path traversal (`../.agents/plugins/agy-matt/...`) or a workspace symlink resolving inside `.agents/plugins/agy-matt/**` or `~/.gemini/config/plugins/agy-matt/**`
- WHEN `/retro` executes Step 1 mode detection or prepares approved remediations
- THEN Step 1 mode detection MUST resolve canonical paths and fail closed to **Consumer Mode** rather than classifying a symlinked plugin manifest as Authoring Mode
- AND the universal **Consumer Plugin Boundary Guard** MUST reject any write or edit whose canonical path resolves inside `.agents/plugins/agy-matt/**` or `~/.gemini/config/plugins/agy-matt/**`

#### Scenario: [EDGE-RETRO-01] Consumer repository authoring an unrelated plugin or rooted inside plugin install directory stays fail-closed
- GIVEN either (a) a consumer repository that authors its own Antigravity plugin with `<workspace_root>/plugin.json` declaring `"name": "acme-devtools"` alongside `.agents/plugins/agy-matt/`, OR (b) a session whose `<workspace_root>` points directly inside `<project>/.agents/plugins/agy-matt` or `~/.gemini/config/plugins/agy-matt`
- WHEN `/retro` runs Step 1 **Authoring vs. Consumer Mode Detection**
- THEN both cases MUST fail closed to **Consumer Mode** (never classifying as `agy-matt` Authoring Mode)
- AND direct edits to `.agents/plugins/agy-matt/**` and `~/.gemini/config/plugins/agy-matt/**` MUST remain strictly prohibited

#### Scenario: [EDGE-RETRO-02] Opt-in rejection, unwritable scratch directory IO safety, and Authoring Mode GitHub-first sync discipline
- GIVEN (a) a Consumer Mode `/retro` session where the operator declines upstream friction items (or `.scratch/` is unwritable) during `ask_question` approval, OR (b) an Authoring Mode `/retro` session applying an approved fix to canonical root `rules/*.md` or `hooks.json`
- WHEN `/retro` executes Step 4 sign-off and remediation
- THEN declining upstream friction items MUST NOT create or modify `.scratch/retro-upstream-agy-matt.md`, and an unwritable `.scratch/` directory MUST report an explicit IO error without leaving partial files or mutating `.agents/plugins/agy-matt/**`
- AND in Authoring Mode, approved changes MUST be applied strictly to canonical repository root files and propagated to installed copies exclusively via the GitHub-first `install.sh` workflow rather than editing `.agents/plugins/agy-matt/**` directly

### Requirement: Three-Stage Main Flow Ecosystem Repositioning, Mechanical Integrity Gate, and Retro Routing Evals
The `agy-matt` skill ecosystem, documentation, templates, mechanical integrity validator (`scripts/internal/verify_integrity.py`), and lexical routing evaluation suite (`evals/cases/retro.json`) MUST enforce the **Three-Stage Main Flow Lifecycle** and `/retro`'s reclassification as an on-demand **Engineering Operation**:
1. **Catalog Reclassification & Stage IV / Phase 8 Removal**: `/retro` MUST be classified under `engineering` (not `main-flow`) across `skills/ask-matt/SKILL.md` (Mermaid map, Section 3 Main Flow, Section 4 Engineering Operations, and Routing Quick-Reference Matrix), `PROJECT_STATE.md`, `ARCHITECTURE.md`, and `AGENTS.md`, yielding **5 Main Flow skills** (`grill-with-docs`, `to-spec`, `to-tickets`, `implement`, `code-review`, plus `/pr` delivery) and **9 Engineering skills** (25 total skills unchanged). **Stage IV: Retrospective (Phase 8)** MUST be removed completely from `skills/to-tickets/resources/task-graph-template.md`, `DEFAULT_TASK_GRAPH_TEMPLATE` in `scripts/internal/verify_integrity.py`, `skills/to-tickets/SKILL.md`, `skills/pr/SKILL.md`, `skills/code-review/SKILL.md`, `skills/implement/SKILL.md`, and `rules/AGENTS.md`.
2. **Mechanical Integrity Validator Gate (`scripts/internal/verify_integrity.py`)**:
   - `ManifestValidator.validate_task_graph_template_contract()` MUST enforce the 3-stage modular cockpit (`Stage I`, `Stage II`, `Stage III`, Phases 1–7) and MUST reject any `## Stage IV` section or `| 8 | Retrospective` row in `skills/to-tickets/resources/task-graph-template.md` or `DEFAULT_TASK_GRAPH_TEMPLATE`.
   - `skills/retro/SKILL.md`, `skills/retro/resources/retro-artifact-template.md`, `skills/retro/resources/hook-proposal-template.json`, and `skills/ask-matt/SKILL.md` MUST maintain Consumer Plugin Boundary Guard compliance, valid JSON hook proposals, and `retro` classification under `engineering` with zero Stage IV / Phase 8 references.
3. **Routing Evals & Negative Pairwise Assertions (`evals/cases/retro.json`)**: `evals/cases/retro.json` MUST define positive on-demand engineering friction prompts and negative pairwise owner assertions covering both `code-review` and `pr` (ensuring smooth post-PR completion prompts route to `pr` rather than falsely triggering `retro`), passing `scripts/internal/verify_routing.py` with 100% Rank-1 routing accuracy and 0 lexical collisions.

#### Scenario: [ECO-FLOW-01] Reclassification of retro to engineering and complete Stage IV removal across skills, templates, and docs
- GIVEN the updated catalog and templates (`skills/ask-matt/SKILL.md`, `skills/to-tickets/SKILL.md`, `skills/to-tickets/resources/task-graph-template.md`, `skills/pr/SKILL.md`, `skills/code-review/SKILL.md`, `skills/implement/SKILL.md`, `rules/gemini-behavior-guardrails.md`, `rules/AGENTS.md`, `AGENTS.md`, `PROJECT_STATE.md`, `ARCHITECTURE.md`, and `DEFAULT_TASK_GRAPH_TEMPLATE` in `scripts/internal/verify_integrity.py`)
- WHEN inspecting the skill category counts, Main Flow lifecycle diagrams, task-graph templates, and termination guardrails
- THEN `/retro` MUST appear under `engineering` (9 Engineering skills, 5 Main Flow skills, 25 total skills) and Main Flow MUST terminate cleanly at Phase 7 (`/pr`)
- AND `skills/to-tickets/resources/task-graph-template.md` and `DEFAULT_TASK_GRAPH_TEMPLATE` MUST define strictly Stages I–III (Phases 1–7) with zero `## Stage IV` heading and zero Phase `8` row

#### Scenario: [ECO-INTEG-01] Mechanical integrity validator verifies 3-stage template contract, retro boundary guard, and category alignment
- GIVEN a compliant `agy-matt` repository implementing ADR 0057
- WHEN `./scripts/verify-plugin-integrity.sh` (executing `ManifestValidator.validate_task_graph_template_contract()` and `ManifestValidator.validate_retro_boundary_and_three_stage_invariants()`) runs
- THEN validation MUST exit with code `0` confirming 3-stage template conformance, Consumer Plugin Boundary Guard and `.agents/hooks.json` presence in `skills/retro/`, valid workspace-native `hook-proposal-template.json`, and `retro` classification under `engineering` in `skills/ask-matt/SKILL.md`

#### Scenario: [ECO-EVAL-01] Retro routing evaluation passes with on-demand engineering friction prompts and pr/code-review negative assertions
- GIVEN `evals/cases/retro.json` containing positive on-demand engineering friction prompts and negative pairwise owner assertions for both `code-review` and `pr` (smooth post-PR delivery prompts)
- WHEN `scripts/internal/verify_routing.py` (or `./scripts/verify-plugin-integrity.sh`) evaluates the 25-skill routing catalog
- THEN all positive prompts for `retro` MUST achieve Rank-1 routing to `retro`, all negative pairwise assertions MUST route to their declared owners (`code-review`, `pr`), and the 300-pair collision matrix MUST report 0 errors

#### Scenario: [ERR-ECO-01] Mechanical integrity validator fails fast on Stage IV regression, vendor path leakage, or main-flow reclassification
- GIVEN a synthetic workspace fixture introducing any of: (a) `## Stage IV: Retrospective` or `| 8 | Retrospective` in `skills/to-tickets/resources/task-graph-template.md`, (b) missing Consumer Plugin Boundary Guard or unqualified consumer `rules/AGENTS.md` guidance in `skills/retro/SKILL.md`, (c) `./skills/implement/scripts/verify-build.sh` in `skills/retro/resources/hook-proposal-template.json`, or (d) `retro` classified under `main-flow` in `skills/ask-matt/SKILL.md`
- WHEN `scripts/internal/verify_integrity.py` validates the fixture
- THEN validation MUST fail with non-zero exit code emitting specific, actionable `ValidationError` diagnostics identifying the violating file and broken invariant

#### Scenario: [ERR-ECO-02] Malformed hook proposal JSON, unreadable retro skill IO failure, and routing misattribution fail cleanly
- GIVEN either (a) a synthetic workspace where `skills/retro/resources/hook-proposal-template.json` contains malformed JSON or `skills/retro/SKILL.md` is unreadable (`chmod 000`), OR (b) an eval fixture where a smooth post-PR delivery prompt in `evals/cases/retro.json` falsely routes to `retro` instead of its declared owner `pr`
- WHEN `ManifestValidator.validate_retro_boundary_and_three_stage_invariants()` or `scripts/internal/verify_routing.py` validates the fixture
- THEN `ManifestValidator` MUST trap JSON/IO failures cleanly without raising unhandled exceptions and return structured `ValidationError` diagnostics
- AND `scripts/internal/verify_routing.py` MUST exit non-zero reporting the pairwise owner mismatch between `pr` and `retro`

#### Scenario: [EDGE-ECO-01] Missing or unreadable task-graph-template.md falls back cleanly to 3-stage DEFAULT_TASK_GRAPH_TEMPLATE
- GIVEN a workspace where `skills/to-tickets/resources/task-graph-template.md` is missing or unreadable due to filesystem permissions
- WHEN `load_task_graph_template()` executes
- THEN it MUST trap the IO condition without raising an unhandled exception, emit the `[ERR-TMPL-NOT-FOUND]` diagnostic, and return the built-in 3-stage `DEFAULT_TASK_GRAPH_TEMPLATE` containing Stages I–III (Phases 1–7) and zero `Stage IV` / Phase `8` rows

### Requirement: Strict Workspace-Scoped Distribution, Global Install Prohibition, and Legacy Purge
Root `install.sh`, `scripts/install.sh`, and `uninstall.sh` MUST enforce **Global Install Prohibition** and the **Workspace-Level Plugin Invariant** by operating strictly within project workspaces (`.agents/plugins/agy-matt/`). Passing `--global` or `-g` to `install.sh`, `scripts/install.sh`, or `uninstall.sh` MUST fail fast immediately with exit code `1`, write actionable workspace-scoped remediation guidance to `stderr` (directing operators to project-scoped installation or `./uninstall.sh --purge-global`), and perform zero filesystem mutations. Root `install.sh` and `uninstall.sh` MUST default to the current workspace directory (`.`, resolving to `<cwd>/.agents/plugins/agy-matt`) rather than `~/.gemini/config/plugins/agy-matt`, and `install.sh` MUST default to physical standalone copy mode (`MODE="copy"`). `scripts/install.sh` MUST remove `update_global_plugin()` and `link_global_cli()` (never creating or modifying `~/.gemini/config/plugins/agy-matt` or `~/.local/bin/agy-matt`), while retaining single-project GitHub installation (default `.`) and `--update-projects <DIR>` batch synchronization across workspace projects containing `.agents/plugins/agy-matt`. `uninstall.sh` MUST expose an explicit `--purge-global` cleanup flag dedicated strictly to removing legacy `~/.gemini/config/plugins/agy-matt` (directory or symlink) and `~/.local/bin/agy-matt` (symlink or legacy binary) cleanly and idempotently without mutating any project's `.agents/plugins/agy-matt/`. Defense-in-depth runtime guards in `scripts/internal/adaptive_gate.py` (`No-Project Gate Bypass` and `Plugin Self-Target Guard`) and `skills/retro/SKILL.md` (`Consumer Plugin Boundary Guard`) MUST remain 100% intact to protect sessions where a user manually places a copy under `~/.gemini/config/plugins/agy-matt`.

#### Scenario: [WS-DIST-01] Workspace-scoped default installation, uninstallation, and batch project sync with zero global artifacts
- GIVEN an isolated `HOME` directory containing no `~/.gemini/config/plugins/agy-matt` and no `~/.local/bin/agy-matt`, plus one or more consumer project directories
- WHEN the operator runs `./install.sh` (from a target project or with `--project <dir>`), `./scripts/install.sh <dir>`, `./scripts/install.sh --update-projects <workspace-root>`, or `./uninstall.sh --project <dir>`
- THEN every installer MUST operate strictly on `<project>/.agents/plugins/agy-matt/` as a standalone 11-asset physical bundle and exit with code `0`
- AND neither `~/.gemini/config/plugins/agy-matt` nor `~/.local/bin/agy-matt` MUST be created or modified by any installer invocation

#### Scenario: [WS-DIST-02] Explicit uninstall.sh --purge-global removes legacy global plugin and PATH symlink cleanly
- GIVEN a host environment containing legacy `~/.gemini/config/plugins/agy-matt` (as a directory or symlink) and `~/.local/bin/agy-matt`, alongside an active workspace installation at `<project>/.agents/plugins/agy-matt/`
- WHEN the operator runs `./uninstall.sh --purge-global`
- THEN `uninstall.sh` MUST remove both `~/.gemini/config/plugins/agy-matt` and `~/.local/bin/agy-matt`, print a clear confirmation summary, and exit with code `0`
- AND `<project>/.agents/plugins/agy-matt/` MUST remain completely untouched

#### Scenario: [WS-DIST-03] Defense-in-depth runtime guards remain active against manually placed global plugin copies
- GIVEN a user manually clones or copies `agy-matt` into `~/.gemini/config/plugins/agy-matt` outside supported installers
- WHEN Antigravity invokes `scripts/internal/adaptive_gate.py` (`resolve_target_repo()` / `run_adaptive_gate()`) in a no-project session (`workspacePaths: []`) or targeting `~/.gemini/config/plugins/agy-matt`, OR when `/retro` evaluates its `Consumer Plugin Boundary Guard`
- THEN `adaptive_gate.py` MUST disarm immediately to `{}` (exit code `0`) without running verification on the global plugin directory
- AND `skills/retro/SKILL.md` and `skills/retro/resources/retro-artifact-template.md` MUST continue prohibiting direct edits to `~/.gemini/config/plugins/agy-matt/**`

#### Scenario: [ERR-WS-DIST-01] Hard non-zero rejection of --global/-g, invalid --project targets, and safe IO error handling on unwritable purge targets
- GIVEN invocations of `./install.sh --global`, `./install.sh -g`, `./install.sh --project /nonexistent/dir`, `./scripts/install.sh --global`, `./scripts/install.sh -g --update-projects <dir>`, `./uninstall.sh --global`, `./uninstall.sh -g`, or `./uninstall.sh --purge-global` when parent directory `~/.gemini/config/plugins` or `~/.local/bin` has revoked write permissions (`chmod 555`)
- WHEN each command executes
- THEN every `--global`, `-g`, or missing/invalid `--project` invocation MUST exit immediately with code `1`, emit an actionable workspace-scoped remediation message to `stderr`, and perform zero filesystem writes or network fetches
- AND `./uninstall.sh --purge-global` encountering a permission-denied removal failure MUST exit with code `1` and emit a clear diagnostic to `stderr` identifying the unwritable legacy path rather than reporting false-green success

#### Scenario: [EDGE-WS-DIST-01] Idempotent --purge-global on absent or dangling legacy paths and clean --update-projects boundary handling
- GIVEN an environment where `~/.gemini/config/plugins/agy-matt` and `~/.local/bin/agy-matt` are already absent, partially present, or dangling symlinks, plus a workspace scan root passed to `./scripts/install.sh --update-projects <scan-root>` containing zero installed projects or a project with a legacy symlink
- WHEN `./uninstall.sh --purge-global` is invoked twice sequentially, and `./scripts/install.sh --update-projects <scan-root>` executes
- THEN both `--purge-global` runs MUST remove any dangling legacy symlinks cleanly and exit with code `0` without errors when artifacts are already absent
- AND `./scripts/install.sh --update-projects <scan-root>` MUST complete cleanly with exit code `0` and an accurate `Projects Scan Summary` without touching `$HOME/.gemini` or `$HOME/.local/bin`

### Requirement: Atomic Per-Project Self-Update Engine (agy-matt update)
The plugin MUST provide a zero-dependency Python 3 stdlib **Atomic Plugin Self-Update** module at `scripts/agy_matt/updater.py` (exposing typed public seams `CANONICAL_RUNTIME_ASSETS`, `DEFAULT_REPO`, `DEFAULT_BRANCH`, `DEFAULT_BASE_URL`, `UpdateConfig`, `UpdateResult`, `UpdateError`, `UpdateValidationError`, `resolve_plugin_target()`, `fetch_bundle_to_staging()`, `validate_staged_bundle()`, `atomic_swap_bundle()`, and `run_self_update()`) wired to the `update` subcommand of `scripts/agy-matt` in `scripts/agy_matt/cli.py` (mapping `UpdateValidationError` to exit code `2` and runtime `UpdateError` to exit code `1`). The updater MUST strictly preserve the exact canonical 11-asset **Runtime Plugin Bundle** (`plugin.json`, `hooks.json`, `icon.png`, `README.md`, `skills`, `agents`, `rules`, `scripts`, `hooks`, `templates`, `schemas`) with zero 12th metadata asset and zero authoring directories (`tests/`, `evals/`, `docs/`, `.git/`, `.scratch/`, `.agents/`, `PROJECT_STATE.md`, `ARCHITECTURE.md`, `CODING_STANDARDS.md`, `GLOSSARY.md`). `resolve_plugin_target()` and `atomic_swap_bundle()` MUST enforce an **Authoring-Root Self-Overwrite Guard**: target resolution MUST ALWAYS resolve strictly to `<workspace_root>/.agents/plugins/agy-matt` (asserting trailing path segments `(".agents", "plugins", "agy-matt")` and normalizing explicit `--root <workspace>/.agents/plugins/agy-matt` without double-nesting), MUST NEVER target `PLUGIN_ROOT` directly when invoked from the `agy-matt` authoring source checkout (`./scripts/agy-matt update`), and MUST reject any `--root` resolving inside `~/.gemini/config/plugins` with exit code `1` under **Global Install Prohibition**. It MUST mirror `scripts/install.sh`'s 4-tier GitHub download cascade with strict bounded network/subprocess timeouts (`connect_timeout=10`, `max_time=120`) and `http://`/`https://` URL scheme validation: (1) release tarball (`--release-url` / `AGY_MATT_RELEASE_URL` / `<base-url>/<repo>/releases/latest/download/agy-matt.tar.gz`), (2) branch source archive (`--branch-url` / `AGY_MATT_BRANCH_URL` / `<base-url>/<repo>/archive/refs/heads/<branch>.tar.gz`), (3) authenticated `gh api repos/<repo>/tarball/<branch>` (when no explicit URL override is supplied), and (4) `git clone --depth 1 --branch <branch> <base-url>/<repo>.git` (when no explicit URL override is supplied), enforcing safe archive extraction rejecting absolute paths, `..` path traversal members, and symlink/hardlink archive members escaping the staging root. The CLI MUST support `--root <DIR>`, `--branch <BRANCH>`, `--repo <OWNER/REPO>`, `--base-url <URL>`, `--release-url <URL>`, `--branch-url <URL>`, `--dry-run`, and `--json`. Before mutating `.agents/plugins/agy-matt`, the updater MUST validate `plugin.json` (`"name": "agy-matt"`), confirm all 11 canonical runtime assets exist and are readable without broken/cyclic symlinks, purge all `__pycache__/`, `*.pyc`, `.DS_Store`, `Thumbs.db`, and `*.swp` artifacts, and enforce executable (`+x`) permissions recursively on `scripts/` and `hooks/` inside an isolated temporary staging directory. On live updates, it MUST verify `.agents/plugins/` is writable before mutating the active installation, stage a sibling directory inside `.agents/plugins/`, move the existing physical bundle to a collision-safe PID-scoped backup `.agents/plugins/.agy-matt.bak.<pid>` (appending a unique suffix if that backup name already exists), atomically move the staged sibling into `.agents/plugins/agy-matt`, and remove its own backup directory, rolling back automatically from its backup directory if the swap fails mid-flight. Legacy symbolic links at `.agents/plugins/agy-matt` MUST be automatically migrated into standalone physical 11-asset bundles; Git submodule installations (detected via `.agents/plugins/agy-matt/.git` or `.gitmodules` declaring `.agents/plugins/agy-matt`) MUST be rejected fail-safe with exit code `1` and actionable `git submodule update --remote --merge .agents/plugins/agy-matt` remediation without mutating the repository. All unit and integration verification MUST target public `updater.py` module seams or CLI invocations with local HTTP/filesystem fixtures rather than mocking private internal helpers.

#### Scenario: [UPD-01] Atomic self-update downloads via 4-tier GitHub cascade and deploys clean 11-asset bundle
- GIVEN a consumer project (or the `agy-matt` authoring repo) with an existing physical `.agents/plugins/agy-matt/` installation and a configured release tarball, branch archive, `gh api`, or `git clone` source containing all 11 runtime assets plus authoring files and `__pycache__/*.pyc` caches
- WHEN the operator runs `.agents/plugins/agy-matt/scripts/agy-matt update` (with `--release-url`, `--branch-url`, `--branch`, or `--repo` as needed)
- THEN `run_self_update()` MUST cascade cleanly through the 4 download strategies with bounded timeouts, stage and validate all 11 canonical runtime assets with zero 12th metadata asset, strip all authoring files and bytecode caches, enforce `+x` permissions on `scripts/` and `hooks/`, atomically swap the sibling directory into `.agents/plugins/agy-matt`, remove `.agy-matt.bak.<pid>`, and exit with code `0`
- AND the updated bundle MUST contain executable `.agents/plugins/agy-matt/scripts/agy-matt` and zero leftover temporary staging or backup directories inside `.agents/plugins/`

#### Scenario: [UPD-02] Dry-run mode stages and validates complete bundle without mutating target installation
- GIVEN a workspace with an existing `.agents/plugins/agy-matt/` bundle containing known sentinel content
- WHEN the operator runs `.agents/plugins/agy-matt/scripts/agy-matt update --dry-run` (with `--json` or default text output)
- THEN the updater MUST execute the download, extraction, 11-asset validation, bytecode purge, and permission checks inside temporary staging and exit with code `0` reporting the validated strategy and asset counts
- AND `.agents/plugins/agy-matt/` MUST remain byte-for-byte unchanged with zero `.agy-matt.bak.*` or staging artifacts left in `.agents/plugins/`

#### Scenario: [UPD-03] Automatic migration of legacy symlink installation to standalone physical 11-asset bundle
- GIVEN a workspace where `.agents/plugins/agy-matt` is a legacy symbolic link (pointing to a local checkout, `../..`, or a dangling path)
- WHEN `.agents/plugins/agy-matt/scripts/agy-matt update` (or `scripts/agy-matt update --root <workspace>`) executes without `--dry-run`
- THEN `atomic_swap_bundle()` MUST replace the symlink with a standalone physical directory containing the validated 11 canonical runtime assets without mutating the original symlink target directory
- AND subsequent `scripts/enable-in-project.sh <workspace> --verify` MUST pass with exit code `0`

#### Scenario: [ERR-UPD-01] Download failure, invalid schema, tar path traversal or escaping symlinks, or incomplete bundle aborts in staging with zero target mutation
- GIVEN an `agy-matt update` invocation where all download strategies fail or time out, OR `--repo` / `--branch` / `--base-url` contains invalid path-traversal, shell-injection, or disallowed non-`http(s)` URL schemes (e.g. `../evil`, `owner/repo;rm`, `file:///etc/passwd`), OR the downloaded tarball contains an absolute path member (`/etc/evil`), a `..` traversal member (`../../outside.txt`), an escaping symlink/hardlink archive member, lacks `plugin.json` (`"name": "agy-matt"`), or omits a required runtime asset (such as `schemas` or `icon.png`)
- WHEN `scripts/agy_matt/updater.py` validates inputs and stages the bundle
- THEN execution MUST abort fail-fast with a non-zero exit code (`2` for validation/schema errors, `1` for network/archive/asset errors) and emit an actionable diagnostic to `stderr`
- AND the existing `.agents/plugins/agy-matt/` installation MUST remain 100% intact and unmutated with all temporary staging directories cleaned up

#### Scenario: [ERR-UPD-02] Git submodule fail-safe rejection, unwritable plugins directory, and automatic rollback on mid-flight atomic swap IO failure
- GIVEN (a) a workspace where `.agents/plugins/agy-matt` is an initialized Git submodule (`.agents/plugins/agy-matt/.git` present or `.gitmodules` declares `.agents/plugins/agy-matt`), (b) a workspace where `.agents/plugins/` has revoked write permissions (`chmod 555`), OR (c) a physical `.agents/plugins/agy-matt/` bundle where the atomic rename of the staged sibling into `.agents/plugins/agy-matt` raises an `OSError` mid-flight after moving the prior bundle to `.agy-matt.bak.<pid>`
- WHEN `run_self_update()` / `atomic_swap_bundle()` executes
- THEN in case (a) the updater MUST exit with code `1` BEFORE downloading or mutating files and instruct the operator on `stderr` to run `git submodule update --remote --merge .agents/plugins/agy-matt`
- AND in case (b) the updater MUST fail cleanly with exit code `1` and a permission diagnostic on `stderr` without deleting or corrupting the existing `.agents/plugins/agy-matt/` bundle
- AND in case (c) `atomic_swap_bundle()` MUST automatically restore `.agy-matt.bak.<pid>` back to `.agents/plugins/agy-matt`, remove the failed staging directory, and exit with code `1` so the live plugin bundle is never lost

#### Scenario: [ERR-UPD-03] Authoring-root self-overwrite protection, double-nesting normalization, and global plugin root rejection
- GIVEN (a) `./scripts/agy-matt update` invoked directly from the `agy-matt` authoring repository root (where `PLUGIN_ROOT` is the source repository containing `.git/`, `tests/`, `evals/`, and `docs/`, NOT `.agents/plugins/agy-matt`), (b) `scripts/agy-matt update --root <workspace>/.agents/plugins/agy-matt`, and (c) `scripts/agy-matt update --root ~/.gemini/config/plugins/agy-matt` (or `--root ~/.gemini/config/plugins`)
- WHEN `resolve_plugin_target()` and `run_self_update()` execute
- THEN in case (a) `resolve_plugin_target()` MUST strictly confine updates to `<agy-matt-root>/.agents/plugins/agy-matt` and MUST NEVER move, overwrite, or delete `<agy-matt-root>` authoring files (`.git/`, `tests/`, `evals/`, `docs/`)
- AND in case (b) `resolve_plugin_target()` MUST normalize to `<workspace>/.agents/plugins/agy-matt` without creating a double-nested `.agents/plugins/agy-matt/.agents/plugins/agy-matt` directory
- AND in case (c) targeting `~/.gemini/config/plugins` MUST fail fast with exit code `1` and a **Global Install Prohibition** diagnostic on `stderr` with zero filesystem mutations

#### Scenario: [EDGE-UPD-01] Self-update invoked from nested subdirectory with colliding or stale backup directories remains idempotent
- GIVEN a consumer project where the operator invokes `.agents/plugins/agy-matt/scripts/agy-matt update` twice sequentially from a deeply nested subdirectory (`<project>/packages/api/src/`) while a leftover stale `.agents/plugins/.agy-matt.bak.<pid>` or `.agents/plugins/.agy-matt.bak.99999` directory already exists in `.agents/plugins/`
- WHEN both invocations execute consecutively
- THEN `resolve_plugin_target()` MUST deterministically resolve `<project>/.agents/plugins/agy-matt` regardless of nested `cwd`, avoid colliding with any pre-existing backup directory via unique backup naming without deleting unrelated concurrent backups, complete self-replacement safely without Python import crashes (because updater modules are already loaded in memory prior to swap), and leave an identical, healthy 11-asset bundle with exit code `0` on both runs

### Requirement: Isolated Physical Self-Hosting and Symlink Retirement
`scripts/enable-in-project.sh` and root `install.sh` MUST permanently retire symbolic link activation by hard-rejecting `--dev`, `--symlink`, and `-s` flags with exit code `1` and actionable remediation guidance on `stderr` directing operators to standalone physical `--copy` mode or `.agents/plugins/agy-matt/scripts/agy-matt update`. Inside the `agy-matt` authoring repository itself (`RESOLVED_SOURCE == RESOLVED_DIR`), `scripts/enable-in-project.sh` MUST enforce **Isolated Physical Self-Hosting** and MUST NEVER create a `../..` symbolic link: by default it MUST delegate to `scripts/install.sh "${RESOLVED_DIR}"` to install a gitignored standalone physical 11-asset bundle fetched from GitHub (`origin/main`), while exposing an explicit `--from-local` opt-in that stages the 11 canonical runtime assets from `${RESOLVED_SOURCE}` into an external temporary directory (`mktemp -d`) before replacing `.agents/plugins/agy-matt/` so `.agents/` is never recursively copied into itself. `scripts/enable-in-project.sh --verify` MUST treat ANY symbolic link at `.agents/plugins/agy-matt` (including valid `../..` symlinks, absolute directory symlinks, or broken symlinks) as UNHEALTHY, exiting with code `1` and printing migration remediation guidance to `stderr`; `--verify` MUST exit `0` strictly when `.agents/plugins/agy-matt` is a physical non-symlink directory (standalone bundle or initialized Git submodule) containing `plugin.json` (and continue emitting consumer `[DRIFT-WARNING]` checks). `scripts/enable-in-project.sh` MUST retain `--copy` (default) and `--submodule` modes for consumer projects.

#### Scenario: [SELF-HOST-01] Self-hosting activation in authoring repository installs isolated physical bundle from GitHub by default
- GIVEN the `agy-matt` authoring repository where `RESOLVED_SOURCE == RESOLVED_DIR` (with `.agents/` gitignored in `.gitignore`)
- WHEN the operator runs `./scripts/enable-in-project.sh .` (with GitHub archive/release URL available via default or `AGY_MATT_RELEASE_URL` / `AGY_MATT_BRANCH_URL`)
- THEN `scripts/enable-in-project.sh` MUST delegate to `scripts/install.sh` to install a standalone physical 11-asset bundle at `.agents/plugins/agy-matt/` (not a symlink) and exit with code `0`
- AND `git status --porcelain` MUST remain completely clean while feature-branch edits to root `skills/`, `rules/`, or `scripts/` remain decoupled from `.agents/plugins/agy-matt/`

#### Scenario: [SELF-HOST-02] Explicit --from-local self-hosting opt-in stages externally to prevent recursive .agents copy
- GIVEN the `agy-matt` authoring repository containing uncommitted local changes in `skills/` or `scripts/` and an existing `.agents/plugins/agy-matt/` directory
- WHEN the operator runs `./scripts/enable-in-project.sh . --from-local`
- THEN `scripts/enable-in-project.sh` MUST stage strictly the 11 canonical runtime assets from `${RESOLVED_SOURCE}` into an external temporary directory (`mktemp -d`) before atomically replacing `.agents/plugins/agy-matt/`, purge `__pycache__`/`*.pyc`, enforce `+x` on `scripts/` and `hooks/`, and exit with code `0`
- AND the resulting `.agents/plugins/agy-matt/` MUST contain the uncommitted local runtime changes with zero nested `.agents/` directory and zero authoring-only directories (`tests/`, `evals/`, `docs/`, `.git/`, `.scratch/`)

#### Scenario: [SELF-HOST-03] Consumer project --copy default and --submodule modes remain fully functional
- GIVEN a consumer Git repository outside `agy-matt`
- WHEN the operator runs `./scripts/enable-in-project.sh <consumer>` (default `--copy`) or `./scripts/enable-in-project.sh <consumer> --submodule --repo <url>`
- THEN `--copy` MUST install a clean 11-asset standalone physical bundle without polluting `.gitignore`, and `--submodule` MUST initialize the Git submodule cleanly at `.agents/plugins/agy-matt`
- AND `./scripts/enable-in-project.sh <consumer> --verify` MUST report a healthy installation and exit with code `0` for both physical copy and initialized submodule layouts

#### Scenario: [ERR-SELF-HOST-01] Hard rejection of --dev, --symlink, and -s flags and --verify failure on legacy symlinks
- GIVEN invocations of `./scripts/enable-in-project.sh <target> --dev`, `./scripts/enable-in-project.sh <target> --symlink`, `./scripts/enable-in-project.sh <target> -s`, `./install.sh --symlink`, `./install.sh -s`, or `./scripts/enable-in-project.sh <target> --verify` against a workspace where `.agents/plugins/agy-matt` is a symbolic link (either valid `../..`, valid absolute path, or broken symlink)
- WHEN each command executes
- THEN every `--dev`, `--symlink`, and `-s` invocation MUST exit immediately with code `1` and print workspace-scoped physical copy / `agy-matt update` remediation to `stderr` without mutating `<target>`
- AND `--verify` MUST reject every symlinked `.agents/plugins/agy-matt` as UNHEALTHY with exit code `1` and print migration instructions to `stderr` recommending `.agents/plugins/agy-matt/scripts/agy-matt update` or `./scripts/install.sh <target>`

#### Scenario: [ERR-SELF-HOST-02] Network or IO failure during self-hosting activation aborts cleanly without mutating authoring root or existing bundle
- GIVEN the `agy-matt` authoring repository where (a) default `./scripts/enable-in-project.sh .` delegates to `scripts/install.sh` with unreachable/404 GitHub archive URLs, OR (b) `./scripts/enable-in-project.sh . --from-local` runs when `.agents/plugins` is read-only (`chmod 555`) or a required runtime asset is missing from `${RESOLVED_SOURCE}`
- WHEN `scripts/enable-in-project.sh` executes
- THEN both invocations MUST abort with non-zero exit code (`1`), write an actionable diagnostic to `stderr` without emitting a success banner, clean up any temporary `mktemp -d` staging directory, and leave root authoring files (`plugin.json`, `skills/`, `scripts/`) and any pre-existing `.agents/plugins/agy-matt/` completely intact

#### Scenario: [EDGE-SELF-HOST-01] Idempotent transition from legacy ../.. self-hosting symlink to physical bundle and submodule uninitialized check
- GIVEN the `agy-matt` authoring repository initially containing a legacy `.agents/plugins/agy-matt -> ../..` symlink, AND separately a consumer project with an uninitialized empty submodule directory at `.agents/plugins/agy-matt/` (missing `plugin.json`)
- WHEN `./scripts/enable-in-project.sh . --from-local` (or default GitHub delegation) runs twice in the authoring repository, and `./scripts/enable-in-project.sh <consumer> --verify` runs on the uninitialized submodule
- THEN the authoring repository's legacy symlink MUST be cleanly replaced by a standalone physical directory without deleting or mutating repository root files (`plugin.json`, `skills/`, `scripts/`), passing `--verify` with exit code `0` on both runs
- AND `--verify` on the uninitialized empty submodule directory MUST fail with exit code `1` instructing `git submodule update --init --recursive .agents/plugins/agy-matt`

### Requirement: Authoring-Only Root Manifesto and Workspace-Scoped Documentation Hygiene
Root and knowledge-layer documentation MUST eliminate Turn-1 context bloat and synchronize all metadata to the post-audit architecture (`AUD-004`, `AUD-005`, `AUD-015`, `AUD-031`–`AUD-033`):
1. `PROJECT_STATE.md` MUST be compacted to `<= 15 KB` (removing duplicate Track sections and stale counters, archiving historical Tracks 1–46 into `docs/archive/PROJECT_STATE_HISTORY.md`).
2. `ARCHITECTURE.md` MUST be rewritten cleanly to `<= 10 KB` (eliminating `"Bang Ben"`, `research-cache.sh`, stale `7 rules` / `10 ADRs` / `25 skills` locks).
3. `README.md`, `CODING_STANDARDS.md` (housing authoring-only `[ANCHOR-RULE-01]` and `-> None` test conventions while removing dead rule links and the incorrect hook rule), `GLOSSARY.md` (updating `session.json`, `research-cache.sh`, `workflow-schema.json` pointers), and `docs/agents/{domain,issue-tracker}.md` MUST synchronize with the `9`-asset bundle, `agy-matt` CLI, and 3-tier `.scratch/` policy.
4. All `25` flagged ADRs (`0001`–`0011`, `0015`, `0016` missing `## Status`; `0021`, `0022`, `0024`, `0026`, `0027`, `0033`, `0036`, `0042`, `0043`, `0052` superseded/calibrated) MUST gain accurate `## Status` headers, both `docs/adr/0050-*` files MUST retain their filenames per `DEC-04` with explicit `0050-A` / `0050-B` cross-reference banners, obsolete specs (`docs/specs/implement-spec/spec.md`, `docs/specs/lean-rules-architecture/spec.md`) MUST be marked `Deprecated` (or retired per `AUD-033`), and `docs/specs/agy-matt/spec.md` MUST be reconciled via `agy-matt spec reconcile`.

#### Scenario: [DOC-HYG-01] Root AGENTS.md conforms to Authoring-Only Root Manifesto size ceiling and required invariants
- GIVEN the trimmed root `AGENTS.md` in the `agy-matt` repository
- WHEN inspected for byte size, required operational invariants, and prohibited catalog duplication
- THEN `AGENTS.md` MUST be `<= 4096` bytes, contain Operational Invariants #1–#6 (with Invariant #6 strictly workspace-scoped via GitHub + `agy-matt update` / `--update-projects` and zero `--global` or `~/.gemini/config/plugins/agy-matt` commands), and preserve links to `ARCHITECTURE.md`, `PROJECT_STATE.md`, `plugin.json`, and `docs/agents/{issue-tracker,triage-labels,domain}.md`
- AND `AGENTS.md` MUST NOT contain duplicated 25-skill, 8-subagent, or 7-rule catalog listings

#### Scenario: [DOC-HYG-02] README.md, skill runbooks, and rules standardize on workspace-scoped CLI and self-update workflow
- GIVEN `README.md`, `ARCHITECTURE.md`, `skills/**/*.md` (including `skills/implement-spawn/SKILL.md` and `skills/implement/references/error-handling-and-recovery.md`), and `rules/**/*.md`
- WHEN audited for distribution and CLI references
- THEN `README.md` MUST document workspace-scoped GitHub bootstrap (`curl ... scripts/install.sh | bash`), built-in self-update (`.agents/plugins/agy-matt/scripts/agy-matt update`), `--copy` and `--submodule` activation, and `./uninstall.sh --purge-global`, with zero `--global` or `--dev`/`--symlink` installation instructions
- AND zero active instructions across `skills/**/*.md` and `rules/**/*.md` MUST instruct installing `--global` or relying on `~/.local/bin/agy-matt` on global `PATH`

#### Scenario: [ERR-DOC-HYG-01] Integrity validator rejects root AGENTS.md bloat or re-introduced global install instructions
- GIVEN a workspace where root `AGENTS.md` exceeds `4096` bytes OR `AGENTS.md` / `README.md` / active non-retro skill runbooks re-introduce `--global`, `git -C ~/.gemini/config/plugins/agy-matt pull`, or `~/.local/bin/agy-matt` usage instructions
- WHEN `ManifestValidator` (via `./scripts/verify-plugin-integrity.sh`) evaluates workspace-scoped distribution hygiene
- THEN validation MUST fail with exit code `1` and emit a structured `ValidationError` pinpointing the violating file path and prohibited pattern or byte-size overrun

#### Scenario: [EDGE-DOC-HYG-01] Defense-in-depth ~/.gemini/config/plugins guards in skills/retro remain exempted and verified
- GIVEN `skills/retro/SKILL.md` and `skills/retro/resources/retro-artifact-template.md` containing the **Consumer Plugin Boundary Guard** prohibiting edits to `.agents/plugins/agy-matt/**` and `~/.gemini/config/plugins/agy-matt/**`
- WHEN `./scripts/verify-plugin-integrity.sh` executes repeatedly across the repository
- THEN the documentation hygiene validator MUST NOT emit false-positive errors on `skills/retro/` boundary guard clauses
- AND `./scripts/verify-plugin-integrity.sh` MUST continue passing with exit code `0` while keeping `Consumer Plugin Boundary Guard` protections intact

#### Scenario: [DOC-HYG-03] Lean Turn-1 documentation budget, synced guides, ADR status hygiene, and reconciled living spec
- GIVEN compacted `PROJECT_STATE.md` (`<= 15 KB`) + `docs/archive/PROJECT_STATE_HISTORY.md`, rewritten `ARCHITECTURE.md` (`<= 10 KB`), synced `README.md` / `CODING_STANDARDS.md` / `GLOSSARY.md` / `docs/agents/*`, annotated ADRs (`25` updated + `0050-A`/`0050-B` banners), deprecated obsolete specs, and reconciled `docs/specs/agy-matt/spec.md`
- WHEN auditing root startup byte budgets (`AGENTS.md` + `PROJECT_STATE.md` + `ARCHITECTURE.md`) and `LinkIntegrityValidator`
- THEN Turn-1 root documentation (`PROJECT_STATE.md` + `ARCHITECTURE.md`) MUST total `<= 25 KB`, `LinkIntegrityValidator` MUST exit `0` with zero dead links, and all `0050-*` ADRs and obsolete specs MUST carry explicit status headers

#### Scenario: [ERR-DOC-HYG-02] Hygiene gate rejects PROJECT_STATE or ARCHITECTURE byte bloat or broken archived/ADR cross-links
- GIVEN a workspace where `PROJECT_STATE.md` exceeds `15 KB`, `ARCHITECTURE.md` exceeds `10 KB`, or `docs/archive/PROJECT_STATE_HISTORY.md` / `docs/adr/` contains broken relative links
- WHEN `verify_integrity.py` and `LinkIntegrityValidator` validate root documentation
- THEN validation MUST fail with exit code `1` reporting the byte budget violation or broken documentation link

#### Scenario: [EDGE-DOC-HYG-02] Preserved 0050-* ADR filenames maintain backward link compatibility alongside 0050-A and 0050-B disambiguation
- GIVEN `docs/adr/0050-decommission-implement-spec-and-swarm-main-flow-optimizations.md` (`0050-A`) and `docs/adr/0050-filesystem-background-watcher-and-reactive-auto-chaining.md` (`0050-B`) kept at their original paths per `DEC-04`
- WHEN existing specs, ADRs, and tests resolve links to either `docs/adr/0050-*` file
- THEN both filenames MUST remain intact on disk with explicit `0050-A` / `0050-B` cross-reference banners at the top of each document

### Requirement: Native Antigravity Platform Validation and Structural Integrity Gate
The repository verification entrypoint (`scripts/verify-plugin-integrity.sh`) and structural validator (`scripts/internal/verify_integrity.py`) MUST delegate Antigravity manifest, rule-frontmatter, hook-schema, and 24,000-byte payload validation directly to the native `agy plugin validate --json` CLI when available, strip `verify_integrity.py` strictly below `2,000` lines by removing obsolete/prose-coupled Buckets A–D (`ManifestValidator` rules/manifest conflicts, stranded `session.json`/ConnectRPC runtime assertions, brittle markdown prose regexes, and `workflow-schema.json`/`"25 skills"` locks), execute full unit test discovery via `python3 -m unittest discover -s tests -p "test_*.py"` under `--run-tests` (removing the `test_research_cache.sh` step), and retire the `16` obsolete monolith/prose test files while slimming the `27` mixed suites to public-seam structural and behavioral tests (`AUD-006`, `AUD-024`, `AUD-027`, `AUD-030`).

#### Scenario: [PLAT-VAL-01] Native agy plugin validate and full unittest discover pass inside integrity gate
- GIVEN a remediated `agy-matt` repository with v1-compliant `plugin.json`, valid `trigger: glob` rules, `<= 18 KB` skills/agents, and pruned obsolete test suites
- WHEN `./scripts/verify-plugin-integrity.sh --run-tests` executes
- THEN `scripts/verify-plugin-integrity.sh` MUST invoke `agy plugin validate --json` (reporting `0` errors and `0` warnings) when `agy` is on `PATH`, run `verify_integrity.py` (`< 2,000` lines), run `verify_routing.py` (`0` collisions), run `mypy --strict` across synced `MYPY_TARGETS`, and execute `python3 -m unittest discover -s tests -p "test_*.py"` covering 100% of remaining `tests/test_*.py` suites with exit code `0`

#### Scenario: [STRUCT-GATE-01] Stripped structural validator enforces schemas, frontmatter, links, and byte ceilings without prose-regex buckets
- GIVEN `scripts/internal/verify_integrity.py` after removal of Buckets A–D (`14,085 L -> < 2,000 L`) and deletion of the `16` obsolete `tests/` files (`34,543 L`)
- WHEN `run_integrity_check()` executes against the repository root
- THEN `verify_integrity.py` MUST validate exclusively structural contracts (`FrontmatterValidator`, `LinkIntegrityValidator`, 24,000-byte body limits, `CANONICAL_RUNTIME_ASSETS` installer parity, template syntax, and shell permissions) and MUST contain zero prose-regex checks against retired `rules/*` or legacy `session.json` / `"25 skills"` locks

#### Scenario: [ERR-PLAT-VAL-01] Integrity gate fails fast on agy plugin validate diagnostics or prose-regex bucket regressions
- GIVEN a workspace where `agy plugin validate --json` exits non-zero (e.g., invalid `plugin.json` field, missing rule `trigger:`, or `SKILL.md > 24,000` bytes) OR `verify-plugin-integrity.sh --run-tests` encounters a failing test discovered outside the former 2-file subset
- WHEN `./scripts/verify-plugin-integrity.sh --run-tests` executes
- THEN the integrity gate MUST exit with non-zero code (`1`), surface the exact `agy plugin validate` JSON error/warning or failing `unittest` test identifier on `stderr`, and NEVER emit a false-green pass banner

#### Scenario: [EDGE-PLAT-VAL-01] Deterministic structural validation when agy CLI binary is absent in minimal CI containers
- GIVEN an isolated CI or consumer test environment where `agy` is not installed on `PATH`
- WHEN `./scripts/verify-plugin-integrity.sh` executes
- THEN the script MUST emit an explicit informational notice that native `agy plugin validate` was skipped due to missing `agy` binary while still enforcing full `verify_integrity.py` structural checks (including the 24,000-byte body ceiling, `plugin.json` v1 schema keys, and rule frontmatter validation), `verify_routing.py`, `mypy --strict`, and `unittest discover` cleanly

#### Scenario: [EDGE-PLAT-VAL-02] Synced MYPY_TARGETS and pruned unittest discovery prevent broken imports after monolith deletion
- GIVEN all `16` obsolete `tests/` files and `7` retired `scripts/internal/` modules (`resolve_ticket.py`, `implement_spawn.py`, `execution_state.py`, `report_phase.py`, `search_provider.py`, `report_server.py`, `generate_icon.py`) are deleted and `test_research_cache.sh` is removed from `scripts/verify-plugin-integrity.sh`
- WHEN `./scripts/verify-plugin-integrity.sh --run-tests` runs `mypy --strict` and `python3 -m unittest discover -s tests -p "test_*.py"`
- THEN `MYPY_TARGETS` MUST NOT reference deleted `scripts/internal/search_provider.py`, and every remaining suite in `tests/` MUST load with zero `ImportError` / `ModuleNotFoundError` against retired monoliths and exit `0`

### Requirement: Native Glob-Triggered Rules Architecture and Always-On Context Budget
The `rules/` directory MUST adopt Antigravity's native 1-level rule loader and `trigger: glob` frontmatter architecture per `DEC-03` (`5` files total): universal engineering, phase-boundary, and behavioral invariants MUST be consolidated directly into `rules/AGENTS.md` within an always-on budget of `<= 7,000` UTF-8 bytes (target `~6 KB`, omitting workflow micro-ceremonies owned by `skills/` and moving authoring-only invariants such as `[ANCHOR-RULE-01]` to `CODING_STANDARDS.md`), while language-specific standards MUST be split into four independent root-level files (`rules/typescript-standards.md`, `rules/python-standards.md`, `rules/go-standards.md`, `rules/rust-standards.md`) carrying valid YAML `trigger: glob` and per-extension `globs:` frontmatter (`AUD-012`, `AUD-013`, `AUD-014`).

#### Scenario: [GLOB-RULE-01] Consolidated 7 KB always-on rules/AGENTS.md and four per-language trigger: glob rules pass agy plugin validate
- GIVEN `rules/AGENTS.md` (`<= 7,000` UTF-8 bytes) alongside `rules/typescript-standards.md` (`**/*.ts, **/*.tsx, **/*.mts, **/*.cts`), `rules/python-standards.md` (`**/*.py`), `rules/go-standards.md` (`**/*.go`), and `rules/rust-standards.md` (`**/*.rs`) with valid `trigger: glob` YAML frontmatter and zero `@[...]` includes or nested `rules/orchestration/` files
- WHEN `agy plugin validate --json` and `FrontmatterValidator` audit `rules/`
- THEN `agy plugin validate` MUST load all rule files cleanly with `0` rule errors and `0` warnings
- AND `rules/AGENTS.md` MUST measure `<= 7,000` UTF-8 bytes with zero workflow micro-ceremony tag dumps (`[BIFUR-*]`, `[IMPR-*]`, `[DASH-*]`) or `[ANCHOR-RULE-01]` authoring rules

#### Scenario: [ERR-GLOB-RULE-01] Validator rejects missing trigger frontmatter, nested rules subdirectories, or > 7,000 B rules/AGENTS.md bloat
- GIVEN a modified `rules/` directory where (a) a language rule omits `trigger: glob` or `globs:`, (b) a file or subdirectory is placed under `rules/orchestration/`, OR (c) `rules/AGENTS.md` exceeds `7,000` UTF-8 bytes
- WHEN `agy plugin validate --json` or `verify_integrity.py` validates `rules/`
- THEN validation MUST fail with exit code `1` pinpointing the invalid frontmatter, disallowed nested rule path, or byte budget overflow

#### Scenario: [EDGE-GLOB-RULE-01] Language glob isolation prevents cross-ecosystem token waste
- GIVEN separate TypeScript-only, Python-only, Go-only, and Rust-only workspaces consuming `agy-matt`
- WHEN inspecting `rules/*.md` `globs:` patterns
- THEN each language rule file MUST scope strictly to its own ecosystem extensions (`*.ts/*.tsx/*.mts/*.cts`, `*.py`, `*.go`, `*.rs`), ensuring non-matching ecosystems pay zero context tokens for unrelated language standards

### Requirement: Native-First Platform Primitives Adoption and CLI Consolidation
The plugin MUST adopt current Google Antigravity native primitives and consolidate active CLI workflows under `scripts/agy_matt/` (`AUD-016`, `AUD-018`, `AUD-022`, `AUD-023`, `AUD-028`):
1. **Primary `generative_ui` Renderer (`DEC-01`)**: `skills/prototype/SKILL.md` and `skills/improve-codebase-architecture/SKILL.md` MUST designate native `generative_ui` / interactive HTML Artifacts as the primary UI/report rendering path without local HTTP preview servers, retaining `templates/report-template.html` purely as a static HTML reference.
2. **Explicit Invocation Guard (`disable-model-invocation: true`)**: Explicit-only workflow commands (`skills/setup-matt-pocock-skills/SKILL.md`, `skills/implement-spawn/SKILL.md`, `skills/retro/SKILL.md`, and evaluated Main Flow commands `to-spec`/`to-tickets`/`pr`) MUST declare `disable-model-invocation: true` in YAML frontmatter where explicit user slash invocation is intended, without breaking `verify_routing.py` (`>= 95%` accuracy, `0` collisions).
3. **Unified `agy-matt spec --preflight` & `agy-matt research --validate`**: `scripts/agy_matt/spec.py` (greenfield migration of `verify_spec.py`) MUST extract `skills/to-spec/SKILL.md` Step 1's 150-line inline bash gate into a deterministic `agy-matt spec --preflight <feature-slug>` subcommand; `skills/to-spec/SKILL.md` MUST fix stale CLI flags (`agy-matt spec validate`, `diff-check`, `verify-seams`); and `scripts/agy_matt/cli.py` MUST expose `agy-matt research --validate` backed by slimmed `verify_research.py` (`< 300 L`).
4. **Updated Platform Guidance**: `skills/ask-matt/SKILL.md`, `skills/implement-spawn/SKILL.md`, `skills/to-tickets/SKILL.md`, and [ADR 0055](../../adr/0055-antigravity-2x-multi-engine-orchestration-and-gemini-4-calibration.md) MUST update outdated `run_workflow` approval-denial claims per live `dynamic-workflows.md` (preserving the `parallel()` sibling-cancellation constraint), while `skills/writing-for-agents/SKILL.md` MUST document the `24,000`-byte ceiling, `trigger: glob` rules, `disable-model-invocation: true`, and `agy plugin validate`.

#### Scenario: [NAT-PRIM-01] Native generative_ui primary rendering, disable-model-invocation frontmatter, and updated platform docs
- GIVEN `skills/prototype/SKILL.md`, `skills/improve-codebase-architecture/SKILL.md`, `skills/setup-matt-pocock-skills/SKILL.md`, `skills/implement-spawn/SKILL.md`, `skills/retro/SKILL.md`, `skills/ask-matt/SKILL.md`, `skills/to-tickets/SKILL.md`, and `skills/writing-for-agents/SKILL.md`
- WHEN audited by `agy plugin validate --json`, `verify_integrity.py`, and `verify_routing.py`
- THEN `prototype` and `improve-codebase-architecture` MUST use native `generative_ui` / HTML Artifacts without `serve-report.sh` or `report_server.py`, explicit-only skills MUST carry valid `disable-model-invocation: true`, `run_workflow` notes MUST reflect current approval support alongside sibling cancellation, `writing-for-agents` MUST document the `24,000`-byte limit and `agy plugin validate`, and `verify_routing.py` MUST pass with `0` collisions

#### Scenario: [NAT-CLI-01] Unified agy-matt spec --preflight and agy-matt research --validate execution
- GIVEN a clean Git repository on `main` and a markdown research note conforming to `verify_research.py` schema
- WHEN `.agents/plugins/agy-matt/scripts/agy-matt spec --preflight my-feature` and `.agents/plugins/agy-matt/scripts/agy-matt research --validate <note.md>` execute
- THEN `spec --preflight` MUST validate the kebab-case slug, base branch alignment (`main`/`master`/`feat/<slug>`), working tree cleanliness with inception-doc whitelist (`GLOSSARY.md`, `GLOSSARY-MAP.md`, `CONTEXT.md`, `docs/adr/*`, `docs/agents/domain.md` targets), and Git lock absence, then create/checkout `feat/my-feature` before committing pending inception docs
- AND `research --validate` MUST execute structural note validation (`< 300 L` engine) and exit `0`

#### Scenario: [ERR-NAT-CLI-01] Preflight gate rejects invalid slugs, mixed dirty trees, nested branches, and git lock IO errors cleanly
- GIVEN a repository where `agy-matt spec --preflight` is invoked with (a) an invalid slug (`Bad_Slug!`), (b) an unrelated branch (`feat/other`), (c) dirty non-inception code files (`src/app.py`) alone or mixed with `CONTEXT.md`, OR (d) an active `.git/index.lock`
- WHEN `agy-matt spec --preflight` executes
- THEN execution MUST exit non-zero (`1` or `2`) emitting `[ERR-BRANCH-SLUG]`, `[ERR-BRANCH-NESTED]`, `[ERR-BRANCH-DIRTY]`, or `[ERR-BRANCH-LOCK]` to `stderr` before switching branches or creating commits on `main`

#### Scenario: [EDGE-NAT-PRIM-01] Static HTML report template preserved for artifact reference without background HTTP daemon
- GIVEN `templates/report-template.html` retained after deprecating `serve-report.sh`, `report_server.py`, and `architecture-report-template.html`
- WHEN `skills/improve-codebase-architecture/SKILL.md` generates an architecture report
- THEN the skill MUST render inline via native `generative_ui` / HTML Artifact (referencing `templates/report-template.html` solely as optional static HTML structure) with zero background HTTP server processes or port bindings

#### Scenario: [EDGE-NAT-CLI-01] Idempotent agy-matt spec --preflight re-entry on existing feat/<slug> branch
- GIVEN a repository already checked out on `feat/my-feature` (or where `feat/my-feature` exists locally) with clean working tree or only whitelisted inception docs modified
- WHEN `.agents/plugins/agy-matt/scripts/agy-matt spec --preflight my-feature` executes repeatedly
- THEN `spec --preflight` MUST cleanly switch to or stay on `feat/my-feature` without failing on duplicate branch creation and emit deterministic JSON/status output with exit code `0`

### Requirement: Ephemeral Workspace Three-Tier Retention Policy
The repository governance documentation (`docs/agents/issue-tracker.md` and `README.md` / `.gitignore` guidance) MUST codify a **Three-Tier `.scratch/` Retention Policy** per `DEC-05` (`AUD-034`):
- **Tier 1 (Active Feature Tracks & Audits)**: `.scratch/<feature-slug>/` (`spec.md`, `issues/*.md`, `state.json`, `task-graph.md`, audit reports) retained until PR merge/archival.
- **Tier 2 (Completed Track Residuals)**: Archived or pruned cleanly upon Phase 7 `/pr` merge completion.
- **Tier 3 (Throwaway Labs & Caches)**: Ad-hoc benchmark labs, cloned reference repos, and local fetch caches (`.scratch/boost-lab`, `.scratch/cache`, `.scratch/agent-skills-repo`) MUST NOT accumulate across sessions and MUST be reclaimed (`~43.6 MB` freed) without affecting active `.scratch/repo-audit/` or `.scratch/repo-audit-remediation/`.

#### Scenario: [SCRATCH-RET-01] Throwaway lab and cache reclamation preserves active audit and spec directories
- GIVEN a local `.scratch/` workspace containing throwaway directories (`boost-lab`, `cache`, `agent-skills-repo`, `~43.6 MB`) alongside active directories (`.scratch/repo-audit/`, `.scratch/repo-audit-remediation/`)
- WHEN Tier 3 `.scratch/` retention cleanup executes and retention rules are codified in `docs/agents/issue-tracker.md`
- THEN `.scratch/boost-lab`, `.scratch/cache`, and `.scratch/agent-skills-repo` MUST be removed (`~43.6 MB` reclaimed), `.scratch/repo-audit/` and `.scratch/repo-audit-remediation/` MUST remain 100% intact, and `docs/agents/issue-tracker.md` MUST document the 3-tier retention policy

#### Scenario: [ERR-SCRATCH-01] Retention policy prohibits deleting Tier 1 active tracks or paths escaping .scratch
- GIVEN an operator or cleanup script evaluating `.scratch/` retention rules against an active Tier 1 feature directory (`.scratch/repo-audit-remediation/`) or an out-of-bounds path (`../docs`)
- WHEN Tier 3 retention pruning executes
- THEN active Tier 1 directories containing unresolved specs/tickets and any path outside `.scratch/` MUST be strictly preserved and never deleted

#### Scenario: [EDGE-SCRATCH-01] Idempotent cleanup when Tier 3 throwaway directories are already absent
- GIVEN a workspace where `.scratch/boost-lab`, `.scratch/cache`, and `.scratch/agent-skills-repo` have already been removed
- WHEN Tier 3 retention cleanup is re-verified
- THEN cleanup verification MUST pass idempotently with zero errors and active `.scratch/repo-audit/` and `.scratch/repo-audit-remediation/` directories untouched

### Requirement: Mechanical Living Spec Drift Detection CLI
The specification engine (`scripts/agy_matt/spec.py`, exporting `SpecDriftChecker`, `DriftFinding`, `SpecDriftReport` in `__all__` alongside existing `build_spec_parser()`, `parse_spec_cli_args()`, and `main()`) and unified CLI dispatcher (`scripts/agy_matt/cli.py`, routing `agy-matt spec drift` via `_run_spec()`) MUST provide a deterministic mechanical drift-checking subcommand `agy-matt spec drift [target] [--all] [--root <dir>] [--json]` (also accepting the normalized legacy flag `--drift` via `parse_spec_cli_args()`) that audits Tier 3 Living Specifications (`docs/specs/<domain>/spec.md`) against live repository files using Python 3 stdlib only.

Physical Testing Seam: `scripts/agy_matt/spec.py` (`SpecDriftChecker`, `DriftFinding`, `SpecDriftReport`, `build_spec_parser`, `parse_spec_cli_args`, `main`) and `scripts/agy_matt/cli.py` (`_run_spec`, `main`).

Mechanical Contract:
- **Codebase Reuse Invariant (Zero Duplication)**: `SpecDriftChecker` MUST reuse existing `scripts/agy_matt/spec.py` utilities—specifically `_confine_workspace_target()`, `_resolve_workspace_domain_target()`, `_SLUG_RE`, `SpecASTParser`, `SpecSeamVerifier._clean_seam_path()`, and `_mask_fenced_blocks()`—and MUST share a single `_mask_markdown_exemptions(content: str) -> str` helper with `SpecValidator` rather than duplicating path confinement, markdown AST parsing, or code-span masking logic.
- **Public Python API & Types**:
  - `DriftFinding` (`TypedDict`): `spec_file: str` (POSIX workspace-relative path), `category: Literal["missing_path", "missing_symbol", "lingering_assumption_tag"]`, `requirement: str`, `target: str`, `line: int` (1-indexed), `message: str`.
  - `SpecDriftReport` (`TypedDict`): `status: Literal["CLEAN", "DRIFT_DETECTED", "ERROR"]`, `exit_code: int` (`0` | `1` | `2`), `checked_specs: list[str]` (sorted POSIX workspace-relative paths), `drift_count: int`, `findings: list[DriftFinding]`, `errors: list[str]`.
  - `SpecDriftChecker` class constants: `MAX_SPEC_BYTES = 2 * 1024 * 1024` (`2_097_152` bytes) and `MAX_SEAM_SOURCE_BYTES = 5 * 1024 * 1024` (`5_242_880` bytes).
  - `SpecDriftChecker` public methods: `check_spec_file(self, spec_path: Path | str, workspace_root: Path | str | None = None) -> SpecDriftReport`, `check_all(self, workspace_root: Path | str | None = None) -> SpecDriftReport`, and `check_target(self, target: str | None = None, *, check_all: bool = False, workspace_root: Path | str | None = None) -> SpecDriftReport`.
- **Target Resolution, Disambiguation & Path Confinement**:
  - If positional `target` contains `/`, `\`, `:`, NUL (`\x00`), `..`, or ends with `.md`, resolve it as a workspace-relative path via `_confine_workspace_target()`. Otherwise validate it as a domain slug matching `_SLUG_RE` (`^[a-z0-9]+(-[a-z0-9]+)*$`) and resolve via `_resolve_workspace_domain_target()` to `docs/specs/<domain>/spec.md`. Invalid domain slugs, absolute paths, Windows drive prefixes, NUL bytes, `..` traversal, and symlinks resolving outside `workspace_root` MUST be rejected with exit code `1`.
  - Passing `--all` scans every `docs/specs/*/spec.md` in sorted lexicographical order; if `docs/specs/` is missing or contains zero `docs/specs/*/spec.md` files, fail cleanly with exit code `1` and `"status": "ERROR"`.
  - Omitting both `target` and `--all`, supplying BOTH `target` and `--all` simultaneously, or passing unknown/malformed CLI flags to `spec drift` / `spec --drift` MUST exit with code `1` (never `2`, which is strictly reserved for `DRIFT_DETECTED`).
- **Bounded Drift Inspection & Verified `checked_specs` Recording (`SEC-01`)**:
  - Before calling `read_bytes()` on any Living Spec Markdown file, `SpecDriftChecker` MUST inspect `stat().st_size` and accept files up to exact `MAX_SPEC_BYTES` (`2 * 1024 * 1024` bytes) while rejecting any file strictly exceeding `MAX_SPEC_BYTES` (`st_size > MAX_SPEC_BYTES`) with a clear error in `errors`, yielding `"status": "ERROR"` and `exit_code: 1`.
  - Before calling `read_bytes()` or `ast.parse()` on any `.py`/`.ts`/`.tsx`/`.js`/`.jsx` seam source file, `SpecDriftChecker` MUST inspect `stat().st_size` and accept files up to exact `MAX_SEAM_SOURCE_BYTES` (`5 * 1024 * 1024` bytes) while rejecting any file strictly exceeding `MAX_SEAM_SOURCE_BYTES` (`st_size > MAX_SEAM_SOURCE_BYTES`) by recording one deduplicated error in `errors` (caching the failed seam sentinel in `symbol_cache` so repeated references do not duplicate errors) and skipping symbol inspection for that seam, yielding `"status": "ERROR"` and `exit_code: 1`.
  - Both `check_spec_file()` and `check_all()` MUST append `rel_posix` to `checked_specs` strictly AFTER bounded size validation, `read_bytes()`, and UTF-8 `.decode("utf-8")` succeed (unreadable, oversized, or non-UTF-8 spec files MUST NEVER appear in `checked_specs`).
- **Deterministic Drift Exemptions (Zero NLP Heuristics)**:
  - **Nested Ephemeral Path Exemption**: `SpecDriftChecker._normalize_candidate_path()` MUST ignore any candidate path whose POSIX path components (`Path(cleaned).parts`) contain `".scratch"`, `".worktrees"`, or `".agents"` at any depth (e.g., `docs/.scratch/missing.md`), using exact path-part membership rather than naive substring checks.
  - **Explicit Drift-Ignore Directive (`<!-- drift-ignore -->`)**: `SpecDriftChecker._scan_spec_content()` MUST mask BOTH fenced code blocks AND inline backtick code spans while preserving HTML comments (e.g., via `_mask_markdown_exemptions(content, mask_inline_code=True, mask_html_comments=False)`) BEFORE testing each line against `re.compile(r"<!--\s*drift-ignore\s*-->", re.IGNORECASE)`. On any line carrying an active HTML comment `<!-- drift-ignore -->` (outside fenced blocks and outside inline backticks), `SpecDriftChecker` MUST exempt `missing_path` and `missing_symbol` checks for that line ONLY, while NEVER suppressing `lingering_assumption_tag` detection on that line. Directives appearing inside fenced code blocks OR inline backtick spans (e.g., `` `<!-- drift-ignore -->` ``) MUST remain masked and MUST NOT exempt any path or symbol checks.
- **Three Deterministic Mechanical Checks**:
  1. `missing_path`: Scan non-exempted, non-`drift-ignore` lines of `### Requirement:` descriptions and declared seam lines for workspace-relative paths containing a `/` directory separator and a recognized file extension (`.py`, `.ts`, `.tsx`, `.js`, `.jsx`, `.sh`, `.md`, `.json`, `.yml`, `.yaml`, `.go`, `.rs`, `.html`, `.css`) normalized via `SpecSeamVerifier._clean_seam_path()`. Verify each referenced path exists under `workspace_root` (ignoring URLs `http://`/`https://`/`file://`, ephemeral paths containing `.scratch` / `.worktrees` / `.agents` segments at any depth, bare filenames without `/`, placeholder templates containing `<` / `>` / `*` / `{` / `}`, fenced code blocks, and greenfield-annotated lines).
  2. `missing_symbol`: Inspect non-`drift-ignore` declared seam lines (including parenthesized backtick symbol lists immediately following an existing seam file path, such as `` `<path/to/mod.py>` (`MyClass`, `my_fn`) ``, and `path#symbol` anchors) for existing Python (`.py`) and TypeScript/JavaScript (`.ts`/`.tsx`/`.js`/`.jsx`) seam files within `MAX_SEAM_SOURCE_BYTES`. For `.py` files, parse via `ast.parse()` and verify each referenced symbol exists in top-level `FunctionDef`, `AsyncFunctionDef`, `ClassDef`, `Assign`/`AnnAssign` targets, class methods/attributes (for `ClassName.member` dotted references), or `__all__` string literals (if a referenced `.py` seam file is oversized, unreadable, or raises `SyntaxError`, record an `errors` entry with `"status": "ERROR"` and exit `1`). For `.ts`/`.tsx`/`.js`/`.jsx` files, verify exported symbol declarations (`export [async] function|class|const|let|var|type|interface|enum <Name>` or `export { <Name> }`) match. Flag absent symbols under category `missing_symbol`.
  3. `lingering_assumption_tag`: Apply the shared `_mask_markdown_exemptions()` helper (**Code-Span & Fence Exemption Rule**) before scanning; flag any bare active `[⚠️ UNVERIFIED]` or `[⏳ ACK]` marker found in a Tier 3 Living Spec under category `lingering_assumption_tag` with exact 1-indexed `line` (NEVER exempted by `<!-- drift-ignore -->`).
- **Deterministic Output & Exit Codes**: When `--json` is supplied, stdout MUST ALWAYS emit a valid `SpecDriftReport` JSON object (including on exit `1` error states with `"status": "ERROR"`, `"exit_code": 1`, and non-empty `"errors"`). Without `--json`, print human-readable status to stdout on exit `0` and diagnostics to stderr on exit `2` or `1`. Exit code MUST be `0` when zero findings and zero errors exist, `2` when one or more drift findings exist with zero IO/usage errors, and `1` on usage, invalid-flag, missing-target, empty `docs/specs/`, path-confinement, oversized file, or unreadable/corrupt UTF-8 file IO errors.

#### Scenario: [DRIFT-01] Clean living spec mechanical drift check exits 0 with deterministic JSON report
- GIVEN a workspace containing `docs/specs/billing/spec.md` whose `### Requirement:` descriptions reference existing `scripts/billing/ledger.py` and its defined symbol `compute_balance()` with zero bare assumption tags
- WHEN `agy-matt spec drift billing --root <workspace> --json` executes
- THEN the CLI MUST exit with code `0`
- AND stdout MUST contain valid JSON with `"status": "CLEAN"`, `"exit_code": 0`, `"drift_count": 0`, `"checked_specs": ["docs/specs/billing/spec.md"]`, `"findings": []`, and `"errors": []`

#### Scenario: [DRIFT-02] Missing file path, missing Python seam symbol, and lingering bare assumption tag exit 2
- GIVEN a Tier 3 Living Spec `docs/specs/payments/spec.md` referencing a deleted file `scripts/payments/deleted.py`, a renamed Python symbol `legacy_charge()` absent from existing `scripts/payments/gateway.py`, and a bare active assumption tag outside code spans
- WHEN `agy-matt spec drift docs/specs/payments/spec.md --root <workspace> --json` executes
- THEN the CLI MUST exit with code `2`
- AND the JSON report MUST set `"status": "DRIFT_DETECTED"`, `"exit_code": 2`, and `"drift_count": 3`
- AND `findings` MUST contain one entry each for categories `"missing_path"`, `"missing_symbol"`, and `"lingering_assumption_tag"` with accurate `spec_file`, `requirement`, `target`, and `line` fields

#### Scenario: [ERR-DRIFT-01] Path traversal, symlink escape, missing docs/specs, and unreadable or corrupt spec IO errors exit 1
- GIVEN invocations of `agy-matt spec drift` targeting (a) `../outside/spec.md`, (b) a symlink `docs/specs/escape/spec.md` pointing outside `workspace_root`, (c) a nonexistent domain `ghost-domain`, (d) `--all` in a workspace missing `docs/specs/`, OR (e) an unreadable (`chmod 000`) or corrupt non-UTF-8 spec file
- WHEN `agy-matt spec drift` executes against each invalid target
- THEN every invocation MUST exit with code `1` (never `0` or `2`)
- AND stdout (`--json`) or stderr MUST report `"status": "ERROR"` with `"exit_code": 1` and an actionable path-confinement, missing-file, or IO diagnostic

#### Scenario: [ERR-DRIFT-02] Usage errors, mutually exclusive flags, invalid domain slug, and unknown flags exit 1
- GIVEN a workspace with valid living specs under `docs/specs/`
- WHEN `agy-matt spec drift` executes with (a) neither `[target]` nor `--all`, (b) BOTH `billing` and `--all`, (c) an invalid domain slug `Bad_Domain!`, OR (d) an unrecognized CLI flag `--unknown-flag`
- THEN every invocation MUST exit with code `1` (never `2`, which is reserved for `DRIFT_DETECTED`)
- AND stdout (`--json` when parseable) or stderr MUST emit an actionable usage diagnostic

#### Scenario: [EDGE-DRIFT-01] Multi-domain --all scan ignores backtick-quoted tag examples and ephemeral scratch paths
- GIVEN a workspace with two living specs `docs/specs/alpha/spec.md` and `docs/specs/beta/spec.md` whose prose documents `[⚠️ UNVERIFIED]` and `[⏳ ACK]` inside inline backticks or fenced blocks and mentions `.scratch/<slug>/spec.md` alongside valid existing seam paths
- WHEN `agy-matt spec drift --all --root <workspace> --json` executes
- THEN `SpecDriftChecker` MUST scan both specs in sorted order (`alpha`, `beta`) and exit with code `0`
- AND neither backtick-quoted/fenced tag examples nor ephemeral `.scratch/` / placeholder paths MUST produce false-positive drift findings

#### Scenario: [DRIFT-03] Nested ephemeral paths, Explicit Drift-Ignore Directive, and reconciled agy-matt living spec exit 0 CLEAN
- GIVEN (a) a living spec line mentioning `docs/.scratch/missing.md` or `pkg/.agents/tmp.md`, (b) an illustrative prose line mentioning `src/app.ts` and `scripts/agy_matt/spec.py#NonExistentSym` annotated with `<!-- drift-ignore -->` adjacent to a non-annotated drifted line, AND (c) `docs/specs/agy-matt/spec.md` after reconciling this Brownfield Delta
- WHEN `SpecDriftChecker` and `./scripts/agy-matt spec drift agy-matt --json` execute
- THEN nested ephemeral paths and `<!-- drift-ignore -->`-annotated lines MUST produce zero `missing_path` or `missing_symbol` findings while non-annotated adjacent lines are still checked normally
- AND `./scripts/agy-matt spec drift agy-matt --json` MUST exit with code `0`, `"status": "CLEAN"`, and `"drift_count": 0`

#### Scenario: [ERR-DRIFT-03] Bounded Drift Inspection enforces exact 2 MiB/5 MiB pre-read ceilings and excludes failed reads from checked_specs
- GIVEN (a) a Living Spec file of exact `MAX_SPEC_BYTES` (`2_097_152` bytes, accepted) vs `MAX_SPEC_BYTES + 1` bytes (rejected), (b) a referenced `.py` or `.ts` seam source file of exact `MAX_SEAM_SOURCE_BYTES` (`5_242_880` bytes, accepted) vs `MAX_SEAM_SOURCE_BYTES + 1` bytes (rejected, even when referenced twice in the same spec), OR (c) an unreadable (`chmod 000`) or non-UTF-8 spec file evaluated via BOTH `check_spec_file()` and `check_all()`
- WHEN `SpecDriftChecker` executes pre-read `stat().st_size` validation and bounded UTF-8 decoding
- THEN exact-ceiling files MUST be processed normally while strictly oversized files MUST fail before `read_bytes()` / `ast.parse()` with `"status": "ERROR"`, `exit_code: 1`, and a single deduplicated size-limit diagnostic in `errors`
- AND any oversized, unreadable, or non-UTF-8 spec file MUST NOT be included in `checked_specs` in either `check_spec_file()` or `check_all()`

#### Scenario: [EDGE-DRIFT-02] Explicit Drift-Ignore Directive never suppresses lingering_assumption_tag and never triggers from fenced blocks or inline backticks
- GIVEN a Living Spec containing (a) a non-fenced prose line carrying BOTH a missing path `src/fake.py` AND a bare active assumption tag alongside `<!-- drift-ignore -->`, (b) a fenced code block containing `<!-- drift-ignore -->` followed by a regular prose line referencing `src/also_missing.py`, AND (c) a prose line mentioning backtick-quoted `` `<!-- drift-ignore -->` `` alongside a real missing path `src/unexempted.py`
- WHEN `SpecDriftChecker.check_spec_file()` scans the specification
- THEN case (a) MUST suppress `missing_path` for `src/fake.py` on that line while STILL emitting a `lingering_assumption_tag` finding on that exact line (`exit_code: 2`)
- AND neither case (b) (fenced directive) nor case (c) (inline backtick-quoted directive) MUST exempt `src/also_missing.py` or `src/unexempted.py` from `missing_path` detection

### Requirement: Mechanical Assumption Lifecycle Gating and Failed-Reviewer NOT_RUN Guard
The specification validator (`scripts/agy_matt/spec.py`, exposing `SpecValidator.validate_string()`, `SpecValidator.validate_file()`, `SpecValidationStats`, and `main()`) MUST mechanically enforce **Assumption Lifecycle Tagging** under `--strict`, and the evaluation phase reporting engine (`scripts/agy_matt/phase.py`, exposing `report_phase()` and `format_phase_signal()`, wired through `scripts/agy_matt/cli.py`'s `_cmd_report()` and `build_parser()`) MUST mechanically enforce the **Failed-Reviewer Guard** (`NOT_RUN != PASS`).

Physical Testing Seam: `scripts/agy_matt/spec.py` (`SpecValidator`, `SpecValidationStats`, `main`), `scripts/agy_matt/phase.py` (`report_phase`, `format_phase_signal`), and `scripts/agy_matt/cli.py` (`_cmd_report`, `build_parser`, `main`).

Mechanical Contract:
- **Code-Span & Fence Exemption Rule (`_mask_markdown_exemptions()`)**: Before scanning for active assumption tags, `SpecValidator.validate_string()` MUST invoke the shared `_mask_markdown_exemptions(content)` helper to replace contents of fenced code blocks (`>= 3` backtick or tilde fences), HTML comments (`<!-- ... -->`, including multiline), and single- or multi-backtick inline code spans with spaces while strictly preserving `\n` newline counts so 1-indexed line numbers remain exact and documentation examples citing `[⚠️ UNVERIFIED]` or `[⏳ ACK]` inside code spans never cause false-positive rejections.
- **Strict Assumption Gating (`SpecValidator`, `strict=True` vs `strict=False`)**:
  - Every bare active `[⚠️ UNVERIFIED]` marker under `strict=True` MUST hard-block validation (`valid = False`, CLI exit `1`), adding an error pinpointing the 1-indexed line number and stating that the assumption must be empirically verified (tag removed) or explicitly downgraded to `[⏳ ACK]` with a scheduled empirical test plan.
  - Every bare active `[⏳ ACK]` marker MUST be paired on the same line or within the next 2 non-empty lines with a concrete scheduled empirical test plan (matching case-insensitive commitment markers: `test:`, `verify:`, `scheduled test`, `empirical test`, `pytest`, `unittest`, `vitest`, `jest`, `go test`, `cargo test`, or `tests/`). Under `strict=True`, any bare `[⏳ ACK]` missing a scheduled test plan MUST hard-block validation (`valid = False`, CLI exit `1`).
  - Under non-strict mode (`strict=False`), bare active `[⚠️ UNVERIFIED]` tags and unscheduled bare `[⏳ ACK]` tags MUST emit diagnostic entries in `warnings` without failing `valid`.
  - `SpecValidationStats` MUST always record integer counts `unverified_assumptions` and `acked_assumptions` (defaulting to `0`).
- **Failed-Reviewer `NOT_RUN` Guard (`report_phase()` & `agy-matt report`)**:
  - Add optional `--reviewer-status` CLI flag (`dest="reviewer_status"`, `default=""`) to the `report` subparser in `scripts/agy_matt/cli.py` `build_parser()`, forwarded as `reviewer_status: str = ""` to `report_phase()` and `format_phase_signal()`.
  - Validate `reviewer_status` (when non-empty) against the case-insensitive allowlist `{"COMPLETED", "PASS", "FAIL", "NOT_RUN", "SKIPPED"}`; any unrecognized value MUST raise `StateValidationError` before mutating disk (CLI exit `2`).
  - Whenever `report_phase()` receives `verdict == "PASS"` AND any of `reviewer_status`, `axis_standards`, `axis_spec`, `summary`, or `findings` contains the whole-word token `\bNOT_RUN\b` (case-insensitive), `report_phase()` MUST raise `StateValidationError` prefixed with `[ERR-REV-NOTRUN]` BEFORE any call to `save_state()` or `write_task_graph()` so `state.json` and `task-graph.md` remain completely untouched, causing `agy-matt report` to exit with code `2`.
  - When `verdict == "FAIL"` with `NOT_RUN` present, `report_phase()` MUST persist the `FAIL` state cleanly and `format_phase_signal()` MUST emit the verbatim `NOT_RUN` axis and, whenever `reviewer_status` is non-empty, append `reviewer_status: <UPPER>` across `code-review`, `security-audit`, and `pr` payloads.

#### Scenario: [ASSUMP-01] Strict validation accepts acknowledged assumption paired with scheduled empirical test plan
- GIVEN a valid delta specification containing a bare `[⏳ ACK]` assumption immediately paired with `Scheduled empirical test: tests/test_oauth_refresh.py` and zero bare unverified assumption tags
- WHEN `SpecValidator.validate_string(content, strict=True)` or `agy-matt spec validate <spec> --strict --json` executes
- THEN validation MUST succeed with `"valid": true` and exit code `0`
- AND `stats` MUST record `"unverified_assumptions": 0` and `"acked_assumptions": 1`

#### Scenario: [ERR-ASSUMP-01] Strict validation hard-blocks bare unverified tags and unscheduled acknowledged tags
- GIVEN (a) a delta specification containing a bare unverified external-API assumption tag in active prose OR (b) a delta specification containing a bare `[⏳ ACK]` tag with no scheduled empirical test commitment within the next 2 non-empty lines
- WHEN `agy-matt spec validate <spec> --strict` executes
- THEN validation MUST fail with `"valid": false` and exit code `1`
- AND `errors` MUST identify the offending line number and cite the missing empirical verification or missing scheduled test plan

#### Scenario: [EDGE-ASSUMP-01] Backtick-quoted and fenced assumption examples pass strict validation cleanly
- GIVEN a specification (such as `agy-matt`'s own delta spec) that mentions `[⚠️ UNVERIFIED]` and `[⏳ ACK]` strictly inside inline backtick code spans and fenced code blocks with zero bare active tags
- WHEN `SpecValidator.validate_string(content, strict=True)` executes
- THEN validation MUST pass with `"valid": true`, `"unverified_assumptions": 0`, and `"acked_assumptions": 0`

#### Scenario: [NOTRUN-01] Phase reporting permits FAIL verdict with NOT_RUN axis preserved in signal payload
- GIVEN a feature state with all Phase 4 tickets resolved and Phase 5 `code-review` active
- WHEN `agy-matt report code-review FAIL --axis-standards PASS --axis-spec NOT_RUN --reviewer-status NOT_RUN --summary "Spec reviewer timed out after retry"` executes
- THEN `report_phase()` MUST exit with code `0`, increment `fixLoopCount` in `state.json`, and emit `CODE_REVIEW_RESULT` containing `verdict: FAIL`, `axis_spec: NOT_RUN`, and `reviewer_status: NOT_RUN`

#### Scenario: [ERR-NOTRUN-01] Failed-Reviewer Guard hard-blocks PASS with NOT_RUN and rejects invalid reviewer-status values
- GIVEN a feature state with Phase 5 `code-review` or Phase 6 `security-audit` in progress
- WHEN (a) `agy-matt report code-review PASS --axis-standards PASS --axis-spec NOT_RUN`, (b) `agy-matt report security-audit PASS --reviewer-status NOT_RUN`, OR (c) `agy-matt report code-review PASS --reviewer-status UNKNOWN_STATE` executes
- THEN `report_phase()` MUST raise `StateValidationError` (`[ERR-REV-NOTRUN]` for cases a–b) and the CLI MUST exit with code `2`
- AND `state.json` and `task-graph.md` MUST remain completely unmutated on disk (never transitioning the phase to `✅ completed` or unlocking downstream phases)

### Requirement: Upstream Shaping, Specification Auditing, and Minimal Global Guardrail Hardening
The upstream specification and shaping skills (`skills/to-spec/SKILL.md`, `skills/to-spec/references/spec-swarm-and-audit-guide.md`, `skills/grilling/SKILL.md`, `skills/grill-with-docs/SKILL.md`) and always-on rules (`rules/AGENTS.md`) MUST embed ADR 0060's upstream adversarial checks while maintaining `rules/AGENTS.md` strictly within `<= 7,000` UTF-8 bytes (`MAX_RULES_AGENTS_BYTES` in `scripts/internal/verify_integrity.py`) and every `SKILL.md` strictly `< 24,000` bytes.

Physical Testing Seam: `skills/to-spec/SKILL.md`, `skills/to-spec/references/spec-swarm-and-audit-guide.md`, `skills/grilling/SKILL.md`, `skills/grill-with-docs/SKILL.md`, `rules/AGENTS.md`, verified via `scripts/internal/verify_integrity.py` (`ManifestValidator.validate_rules()`, `run_integrity_check()`).

Behavioral Contract:
- **`/to-spec` Stage 2 Adversarial Spec Auditor (`skills/to-spec/SKILL.md` & `skills/to-spec/references/spec-swarm-and-audit-guide.md`)**:
  1. **Paraphrase-First Comprehension Gate**: Before auditing seams or scenarios, Stage 2 MUST produce a 2–5 sentence `## Naive-Reader Paraphrase` covering *What this proposes* and *Current system baseline per spec* derived strictly from `.scratch/<feature-slug>/spec.md` (zero reliance on prior chat history). Unparaphrasable requirements MUST be flagged as blockers and clarified in-place.
  2. **Zero-Decision Spec Rule**: Stage 2 MUST verify that all architectural, schema, CLI/API signature, exit code, and error-handling decisions are settled inside `spec.md` so downstream `spec-implementer` workers never invent unapproved contracts.
  3. **Codebase Reuse Check (YAGNI)**: Stage 2 MUST inspect existing repository utilities and helpers to flag duplicate scaffolding before `/to-tickets`.
  4. **Assumption Lifecycle Gate**: Step 4 documents that `agy-matt spec validate .scratch/<feature-slug>/spec.md --strict` hard-blocks unresolved bare `[⚠️ UNVERIFIED]` tags until empirically verified or downgraded to `[⏳ ACK]` paired with a scheduled empirical test plan.
- **Grilling Skills (`skills/grilling/SKILL.md` & `skills/grill-with-docs/SKILL.md`)**:
  1. **Assumption Lifecycle Tagging**: Tag unverified external contracts with `[⚠️ UNVERIFIED]` during interview rounds; resolve empirically via background `research`/`prototype` subagents or explicitly downgrade to `[⏳ ACK]` with a scheduled empirical test before closing the frontier.
  2. **Contradiction Auditing**: Before mutating `GLOSSARY.md` or `docs/adr/` (or closing a frontier decision), audit incoming requirements against settled ADRs and prior decisions; on contradiction, halt file mutations immediately and surface an explicit conflict-resolution question to the user.
- **Minimal Always-On Rule Footprint (`rules/AGENTS.md`)**:
  - Add strictly 1–2 ultra-concise global guardrail bullets covering **Failed-Reviewer Guard (`NOT_RUN != PASS`)** and **Assumption Lifecycle Tagging** (`[⚠️ UNVERIFIED]` / `[⏳ ACK]`), keeping full runbooks inside `skills/` and `references/`.

#### Scenario: [UPSTR-01] Stage 2 Adversarial Spec Auditor mandates Naive-Reader Paraphrase, Zero-Decision Rule, and reuse check
- GIVEN updated `skills/to-spec/SKILL.md` and `skills/to-spec/references/spec-swarm-and-audit-guide.md`
- WHEN Stage 2 Adversarial Spec Auditor is dispatched with a fresh context window
- THEN the auditor runbook MUST require emitting a 2–5 sentence `## Naive-Reader Paraphrase` (*What this proposes* and *Current system baseline per spec*) prior to seam/scenario auditing
- AND the runbook MUST enforce the **Zero-Decision Spec Rule**, perform a codebase reuse check (YAGNI), and verify Step 4 strict validation rejects bare unverified assumption tags

#### Scenario: [UPSTR-02] Grilling and grill-with-docs enforce Assumption Lifecycle Tagging and Contradiction Auditing
- GIVEN updated `skills/grilling/SKILL.md` and `skills/grill-with-docs/SKILL.md`
- WHEN an interview round introduces an unverified third-party API contract or a requirement contradicting an existing ADR in `docs/adr/`
- THEN the grilling runbooks MUST require tagging the unverified contract with `[⚠️ UNVERIFIED]` until empirically verified or downgraded to `[⏳ ACK]` with a scheduled test
- AND `/grill-with-docs` MUST halt edits to `GLOSSARY.md` and `docs/adr/` upon detecting a contradiction until the operator resolves the conflict explicitly

#### Scenario: [ERR-UPSTR-01] Integrity validator rejects rules/AGENTS.md byte budget overflow or broken skill references
- GIVEN a modified `rules/AGENTS.md` exceeding `7,000` UTF-8 bytes OR an updated `skills/to-spec/SKILL.md` containing a broken relative link to `references/`
- WHEN `scripts/internal/verify_integrity.py` (`ManifestValidator.validate_rules()` and `LinkIntegrityValidator`) runs
- THEN validation MUST exit non-zero (`1`) with `RULE_SIZE_LIMIT_EXCEEDED` or a link-integrity `ValidationError`

#### Scenario: [EDGE-UPSTR-01] Minimal rules/AGENTS.md guardrails preserve native 1-level loader compliance under 7,000 bytes
- GIVEN `rules/AGENTS.md` after adding the concise **Failed-Reviewer Guard** and **Assumption Lifecycle Tagging** bullets
- WHEN `ManifestValidator.validate_rules()` and `agy plugin validate --json` audit `rules/`
- THEN `rules/AGENTS.md` MUST measure strictly `<= 7,000` UTF-8 bytes (well below both the `7,000`-byte always-on budget and 20 KB guard) with `0` errors and `0` warnings

### Requirement: Evaluation Triage, Failed-Reviewer Guard, and Opt-In TRIZ Architecture Catalyst
The evaluation skills and subagents (`skills/code-review/SKILL.md`, `skills/code-review/references/subagent-prompts-and-rationalizations.md`, `skills/code-review/resources/review-artifact-template.md`, `skills/security-audit/SKILL.md`, `skills/security-audit/references/audit-runbook-details.md`, `agents/code-reviewer.md`, `agents/security-auditor.md`) MUST enforce **Four-Category Review Triage**, **Failed-Reviewer Guard**, **Settled-vs-Fixed + Churn Detection**, and lingering acknowledged-assumption diff auditing; and the architecture catalyst (`skills/improve-codebase-architecture/SKILL.md`, `skills/improve-codebase-architecture/references/SWARM-PIPELINE.md`, `agents/design-explorer.md`, plus greenfield reference catalog `skills/improve-codebase-architecture/references/triz-patterns.md` to be created) MUST provide an opt-in **TRIZ False-Compromise Lens** at Stage 2 Cross-Examination.

Physical Testing Seam: `skills/code-review/SKILL.md`, `skills/code-review/references/subagent-prompts-and-rationalizations.md`, `skills/code-review/resources/review-artifact-template.md`, `skills/security-audit/SKILL.md`, `skills/security-audit/references/audit-runbook-details.md`, `agents/code-reviewer.md`, `agents/security-auditor.md`, `skills/improve-codebase-architecture/SKILL.md`, `skills/improve-codebase-architecture/references/SWARM-PIPELINE.md`, `skills/improve-codebase-architecture/references/triz-patterns.md` (greenfield contract, to be created), and `agents/design-explorer.md`.

Behavioral Contract:
- **Four-Category Review Triage (`/code-review` & `/security-audit`)**: Every finding MUST be assigned strictly one category:
  - `PROPOSE FIX`: Validated defect requiring a concrete patch.
  - `CONTEST`: Disputed finding — MUST cite checkable file path + symbol/line range or terminal command output evidence (bare "intentional" claims are rejected and must be reclassified as `PROPOSE FIX` or `ESCALATE`).
  - `ESCALATE`: Finding requiring out-of-band or verbal human context — MUST block `verdict: PASS` auto-clearance and halt for human decision.
  - `DECLINE`: Non-blocking Nit with brief justification.
- **Core Operational Skill Integrity**: Updates to `skills/code-review/SKILL.md` MUST preserve `## Common Rationalizations` and `## Red Flags` (`FrontmatterValidator.CORE_OPERATIONAL_SKILLS` invariant) and stay strictly `<= 24,000` UTF-8 bytes.
- **Failed-Reviewer Guard (`NOT_RUN != PASS`)**: If any `code-reviewer` or `security-auditor` subagent times out, errors, or returns empty output, retry at most once (`max_retries = 1`). On second failure, record that axis/auditor explicitly as `NOT_RUN` (never `PASS` or `0 findings`) in the on-disk report and pass `--reviewer-status NOT_RUN` / `--axis-<axis> NOT_RUN` to `agy-matt report`, hard-blocking `PASS` until a valid audit succeeds.
- **Settled-vs-Fixed & Churn Detection**: Re-opening a previously settled/fixed finding without new factual evidence, or oscillating edits across remediation loops, MUST trigger churn escalation cleanly within the existing `fixLoopCount >= 2` circuit breaker (`ESCALATION_CIRCUIT_BREAKER_TRIGGERED` -> `⚠️ escalated-to-human`).
- **Lingering Acknowledged-Assumption Diff Audit**: `agents/code-reviewer.md` and `/code-review` MUST flag any bare `[⏳ ACK]` marker lingering in implementation diffs as an actionable finding until the scheduled empirical test is implemented and verified passing.
- **Opt-In TRIZ False-Compromise Lens (`/improve-codebase-architecture` & `agents/design-explorer.md`)**:
  - Activated strictly on opt-in (`--triz` flag or explicit operator selection during grilling/Stage 2) — never mandatory overhead on default runs.
  - Backed by a concise 10-pattern catalog in `skills/improve-codebase-architecture/references/triz-patterns.md` (greenfield contract, to be created; linked from `skills/improve-codebase-architecture/SKILL.md` and containing backlink `[← Back to improve-codebase-architecture SKILL.md](../SKILL.md)` with Pattern Name, Contradiction Dissolved, Software Example, Typical Secondary Operational Liabilities, and Anti-Inflation Gate sections) covering: (1) Separation in Time, (2) Separation in Space, (3) Separation on Condition, (4) Prior Action / Precomputation, (5) Local Quality, (6) Asymmetry, (7) Dynamicity, (8) Intermediary / Indirection, (9) Self-Service / Push-Down, and (10) Copying / Immutable Projection — keeping `skills/improve-codebase-architecture/SKILL.md` strictly `< 24,000` bytes.
  - Enforces two anti-inflation invariants: (a) emit `"No false compromise detected"` and stop when competing designs already represent a balanced trade-off, and (b) every suggested pattern MUST include a mandatory **Secondary Operational Liabilities** section.

#### Scenario: [TRIAGE-01] Four-Category Review Triage classifies findings and audits lingering acknowledged-assumption diffs
- GIVEN `/code-review` and `/security-audit` evaluating a feature diff containing a blocking bug, a false-positive finding disprovable via `read_file`, an out-of-band business rule question, a style nit, and a lingering bare `[⏳ ACK]` marker without its scheduled empirical test
- WHEN findings are synthesized into `.scratch/<feature-slug>/code-review.md` or `.scratch/<feature-slug>/security-audit.md`
- THEN every finding MUST be classified into strictly one of `PROPOSE FIX`, `CONTEST` (citing checkable file/symbol evidence), `ESCALATE` (blocking auto-pass for human input), or `DECLINE`
- AND `agents/code-reviewer.md` MUST flag the lingering `[⏳ ACK]` marker until its scheduled empirical test exists and passes

#### Scenario: [ERR-TRIAGE-01] Failed-Reviewer Guard caps retries at 1 and records NOT_RUN to block PASS
- GIVEN `/code-review` or `/security-audit` dispatching an isolated reviewer subagent (`code-reviewer` or `security-auditor`) that times out, throws an error, or returns empty output
- WHEN the coordinator retries once and the retry also fails
- THEN the coordinator MUST halt further retries, record that axis/auditor explicitly as `NOT_RUN` in the on-disk report, and MUST NOT count the failed axis as `PASS` or zero findings
- AND invoking `agy-matt report <phase> PASS` with `NOT_RUN` MUST be hard-blocked by the mechanical guard

#### Scenario: [EDGE-TRIAGE-01] Settled-vs-Fixed churn triggers human escalation within existing fixLoopCount >= 2 circuit breaker
- GIVEN a `--fix` remediation cycle in `/code-review` or `/security-audit` where an already-fixed finding is re-opened without new evidence or oscillates across attempts
- WHEN remediation reaches `fixLoopCount >= 2`
- THEN the coordinator MUST halt automated patching, log `ESCALATION_CIRCUIT_BREAKER_TRIGGERED`, mark `⚠️ escalated-to-human` in `task-graph.md`, and direct manual resolution in Command Center

#### Scenario: [TRIZ-01] Opt-in TRIZ False-Compromise Lens consults 10-pattern catalog and lists Secondary Operational Liabilities
- GIVEN `/improve-codebase-architecture` invoked with opt-in TRIZ cross-examination (`--triz`) on two rival proposals locked in a latency-vs-freshness compromise
- WHEN Stage 2 `design-explorer` applies the TRIZ False-Compromise Lens referencing `skills/improve-codebase-architecture/references/triz-patterns.md`
- THEN the critique MUST evaluate the 10 canonical patterns, propose a concrete contradiction-resolving seam if applicable, and include a mandatory **Secondary Operational Liabilities** section detailing added operational failure modes
- AND `skills/improve-codebase-architecture/SKILL.md` MUST remain strictly `< 24,000` bytes

#### Scenario: [EDGE-TRIZ-01] Balanced design exits cleanly with "No false compromise detected" and default runs skip TRIZ overhead
- GIVEN (a) Stage 2 `design-explorer` evaluating rival proposals with `--triz` where the trade-off is genuinely irreducible and well-balanced, OR (b) a default `/improve-codebase-architecture` run without TRIZ opt-in
- WHEN Stage 2 Cross-Examination executes
- THEN case (a) MUST emit `"No false compromise detected"` verbatim without forcing a speculative pattern
- AND case (b) MUST skip the TRIZ lens completely without adding mandatory ceremony

### Requirement: Standalone Fast-Track Lite Execution Skill (/lite)
The plugin MUST introduce a standalone fast-track skill at `skills/lite/SKILL.md` (greenfield contract, to be created; body `<= 24,000` UTF-8 bytes; valid YAML frontmatter `name: lite` and `description` matching `FrontmatterValidator.TRIGGER_PATTERN` `\buse (this )?when\b|\buse (before|after|during)\b`; zero prohibited hygiene patterns) paired with its declarative routing suite `evals/cases/lite.json` (greenfield contract, to be created; JSON schema `{"skill_name": "lite", "trigger": {"positive": [>=3 prompts], "negative": [{"prompt": ..., "owner": "implement"|"to-spec"|"diagnosing-bugs"}, ...]}}`) to deliver **Fast-Track Lite Execution** for scoped 1–3 file changes, targeted bug fixes, and local refactors without overloading or weakening `skills/implement/SKILL.md`.

Physical Testing Seam: `skills/lite/SKILL.md` (greenfield contract, to be created), `evals/cases/lite.json` (greenfield contract, to be created), `skills/implement/SKILL.md` (invariants preserved untouched), verified via `scripts/internal/verify_integrity.py` (`FrontmatterValidator`, `LinkIntegrityValidator`), `scripts/internal/verify_routing.py` (`RoutingEngine`, `CollisionMatrix`), and `agy plugin validate --json`.

Behavioral Contract:
- **5-Phase Single-Session Workflow & Strict Per-Phase Write Boundaries**:
  1. **Phase 1 — Critique Pause (Strictly Read-Only)**: Ground on target files and existing tests via `read_file` with zero file mutations anywhere in the workspace; challenge edge cases, confirm codebase reuse, and tag unverified external contracts with `[⚠️ UNVERIFIED]` (must be empirically resolved or downgraded to `[⏳ ACK]` + scheduled test before Phase 3).
  2. **Phase 2 — Checklist (`.scratch/lite/<slug>-checklist.md`)**: Verify Git availability and capture baseline commit SHA via `git rev-parse --verify HEAD` (if outside a Git repo or `HEAD` is unborn/unresolvable, halt immediately with an actionable diagnostic before creating any checklist or editing files). Write **only** `.scratch/lite/<slug>-checklist.md` (without `ArtifactMetadata`, never `git add .scratch/`) recording the baseline SHA, bounded file checklist (`<= 3` production files), and exact verification commands. Run an **Adaptive Pre-Exec Review Gate** (dispatch a fresh read-only checklist review ONLY when touching `>= 2` production files, modifying public APIs/CLI seams, or containing `[⚠️ UNVERIFIED]` / `[⏳ ACK]` tags; bypass for trivial single-file private edits).
  3. **Phase 3 — Exec**: Implement strictly within the approved checklist scope (`<= 3` production files plus their corresponding test files) using Red-Green-Refactor TDD at public seams and polyglot compiler/test verification (`[POLY-01]`, `[TYPE-01]`). Never silently modify out-of-checklist files; if implementation reveals a 4th production file is required, halt and emit the mandatory escalation advisory.
  4. **Phase 4 — Fresh Diff Review (Strictly Read-Only)**: Inspect the full diff against the recorded baseline SHA (`git diff <baseline-sha>`) via a fresh-context, read-only `code-reviewer` subagent (`Model: "inherit"`, `Workspace: "inherit"`) returning a strict binary verdict (`[✅ LGTM]` vs itemized findings), flagging any lingering bare `[⏳ ACK]` tags in the diff, and enforcing the **Failed-Reviewer Guard** (max 1 retry; otherwise `NOT_RUN`, hard-blocking `[✅ LGTM]`).
  5. **Phase 5 — Triage & Close**: Classify Phase 4 findings using **Four-Category Review Triage** (`PROPOSE FIX`, `CONTEST` with file/symbol evidence, `ESCALATE`, `DECLINE`), apply bounded fixes (`fixLoopCount < 2`) strictly within checklist scope with re-verification, and conclude under **Recommend-and-Stop** without drafting `.scratch/pr-body.md`, running `gh pr create`, or mutating `docs/specs/` or `.scratch/<feature-slug>/state.json`.
- **Ergonomic Phase Controls**: Accept both concise phase commands (`checklist`, `exec`, `review`) and natural conversational confirmation (e.g., `"looks good"`, `"proceed"`, `"lanjut"`).
- **Mandatory Escalation Advisory**: Whenever scope exceeds **3 production files** OR touches **cross-domain schema/database migrations**, `/lite` MUST emit a mandatory escalation advisory recommending `/grill-with-docs` + `/to-spec` (or `/to-spec --delta <domain>` if a living spec exists) before editing files.
- **Strict `/implement` Isolation & Immutability**: `skills/implement/SKILL.md` MUST remain byte-for-byte unchanged (`git diff skills/implement/SKILL.md` empty), MUST NOT add `--lite` branching, and MUST retain its Pre-Flight Ticket Rejection Gate (`[REJ-01]`) and **Never Reopen the Plan** invariant verbatim.

#### Scenario: [LITE-01] End-to-end 5-phase single-session lite execution with concise and natural controls
- GIVEN a scoped 1–3 file bug fix or small refactor invoked via `/lite`
- WHEN the operator progresses through Critique Pause, Checklist (`.scratch/lite/<slug>-checklist.md` recording `git rev-parse --verify HEAD`), Exec (TDD + static checks), Fresh Diff Review (`code-reviewer` returning `[✅ LGTM]`), and Triage & Close using either concise commands (`checklist`, `exec`, `review`) or natural confirmation
- THEN `/lite` MUST stay strictly within the checklist file boundary, pass all verification commands, complete fresh-context diff review, and conclude cleanly under **Recommend-and-Stop** without auto-creating PRs

#### Scenario: [LITE-02] Adaptive Pre-Exec Review Gate activates on >=2 production files, public APIs, or assumption tags
- GIVEN a `/lite` checklist in Phase 2 that either (a) touches `2` or `3` production files, (b) alters a public API/CLI signature, OR (c) carries an `[⚠️ UNVERIFIED]` or `[⏳ ACK]` tag
- WHEN Phase 2 prepares for Phase 3 execution
- THEN `/lite` MUST trigger the Adaptive Pre-Exec Review Gate with a fresh read-only review before entering Phase 3
- AND for a trivial 1-file private helper fix with zero assumption tags, Phase 2 MUST bypass pre-exec review cleanly without unnecessary ceremony

#### Scenario: [ERR-LITE-01] Scope exceeding 3 production files or cross-domain schema migrations triggers mandatory escalation advisory
- GIVEN a `/lite` request whose grounded scope spans `4` production files (initially or discovered mid-Phase 3) OR modifies cross-domain database migration schemas
- WHEN Phase 1 Critique Pause, Phase 2 Checklist, or Phase 3 Exec evaluates the blast radius
- THEN `/lite` MUST emit a mandatory escalation advisory directing the operator to `/grill-with-docs` and `/to-spec` (with `--delta <domain>` when a living spec exists)
- AND `/lite` MUST NOT silently bypass the 3-file scope threshold to execute an unspec'd multi-file overhaul

#### Scenario: [ERR-LITE-02] Failed-Reviewer Guard prevents timed-out Phase 4 reviewer from yielding LGTM
- GIVEN `/lite` Phase 4 dispatching a fresh read-only `code-reviewer` subagent that times out, errors, or returns empty output
- WHEN the single allowed retry (`max_retries = 1`) also fails
- THEN Phase 4 MUST record `NOT_RUN` and hard-block `[✅ LGTM]` clearance
- AND `/lite` MUST surface the failure clearly to the operator rather than closing with a false-green review

#### Scenario: [ERR-LITE-03] Missing Git repository or unborn HEAD halts /lite Phase 2 before checklist or code mutations
- GIVEN a workspace directory that is not a Git repository OR has an unborn `HEAD` with zero commits so `git rev-parse --verify HEAD` exits non-zero
- WHEN `/lite` enters Phase 2 to record the baseline commit SHA
- THEN `/lite` MUST halt immediately without creating `.scratch/lite/<slug>-checklist.md` or modifying any source file
- AND it MUST emit an actionable diagnostic instructing the operator to initialize Git or create a baseline commit so Phase 4's `git diff <baseline-sha>` review remains deterministic

#### Scenario: [EDGE-LITE-01] /implement invariants remain untouched and evals/cases/lite.json passes routing separation
- GIVEN `skills/lite/SKILL.md`, `evals/cases/lite.json`, and byte-for-byte unmodified `skills/implement/SKILL.md`
- WHEN `scripts/internal/verify_routing.py` evaluates routing and pairwise collisions
- THEN `lite` MUST rank `#1` on all positive single-session small-task prompts in `evals/cases/lite.json`
- AND `implement` MUST strictly outrank `lite` on negative pairwise prompts targeting assigned DAG tickets (`[REJ-01]`), with zero pairwise collision errors (`< 0.75`)

### Requirement: Standalone Hybrid Spec Drift Audit Skill (/spec-drift), Router Expansion, and Plugin Integrity Gate
The plugin MUST introduce a strictly read-only standalone skill at `skills/spec-drift/SKILL.md` (greenfield contract, to be created; body `<= 24,000` UTF-8 bytes; valid YAML frontmatter `name: spec-drift` and `description` matching `FrontmatterValidator.TRIGGER_PATTERN`; zero prohibited hygiene patterns) paired with `evals/cases/spec-drift.json` (greenfield contract, to be created; JSON schema `{"skill_name": "spec-drift", "trigger": {"positive": [>=3 prompts], "negative": [{"prompt": ..., "owner": "retro"|"code-review"|"to-spec"}, ...]}}`), update the master router `skills/ask-matt/SKILL.md` to cover all `27` skills (incorporating `/lite` and `/spec-drift`), update `tests/test_routing_evaluator.py` (`TestEvalsCasesIntegrity`) to remove the hardcoded `25`-skill lock in favor of ADR 0059's *Flexible Skill Catalog* 1:1 skill-to-eval parity (`>= 27` skills), and pass the complete mechanical integrity, native validation, collision, static typing, and unit test gate via `scripts/verify-plugin-integrity.sh --run-tests`.

Physical Testing Seam: `skills/spec-drift/SKILL.md` (greenfield contract, to be created), `evals/cases/spec-drift.json` (greenfield contract, to be created), `skills/ask-matt/SKILL.md`, `tests/test_routing_evaluator.py` (`TestEvalsCasesIntegrity`), `scripts/internal/verify_routing.py` (`run_routing_evaluation`, `CollisionMatrix`), and `scripts/verify-plugin-integrity.sh`.

Behavioral Contract:
- **Two-Layer Hybrid Audit (`skills/spec-drift/SKILL.md`)**:
  1. **Layer 1 — Mechanical CLI Execution**: Run `.agents/plugins/agy-matt/scripts/agy-matt spec drift --all --json` (or scoped `[domain|path] --json`) first; parse JSON output and handle exit codes deterministically (`0` clean, `2` mechanical drift findings, `1` IO/usage error halts clean audit immediately).
  2. **Layer 2 — Read-Only Semantic Audit**: Dispatch read-only subagent(s) (`TypeName: "research"`, `Model: "inherit"`, `Workspace: "inherit"`) comparing Tier 3 `GIVEN/WHEN/THEN` scenarios in `docs/specs/<domain>/spec.md` and `GLOSSARY.md` against live code to classify semantic divergence into three buckets: *Missing Behavior*, *Logic Divergence*, and *Undocumented Change*. Enforce the **Failed-Reviewer Guard** (`max 1 retry -> NOT_RUN`, never reporting clean when a semantic subagent fails).
  3. **Strict Write Boundary & Recommend-and-Stop**: Write the combined Mechanical + Semantic audit report via `write_file` (without `ArtifactMetadata`) exclusively to `.scratch/reports/<YYYY-MM-DD>-spec-drift.md`. `/spec-drift` is **strictly prohibited** from calling `edit_file` or `write_file` on any production code, test file, `docs/specs/<domain>/spec.md`, `GLOSSARY.md`, `docs/adr/`, or `state.json`, and MUST NEVER run `git add` or `git commit`. Emit a bounded `<= 15`-line chat summary with clickable `file://` link and actionable remediation commands (`/to-spec --delta <domain>` or targeted `/lite` / `/implement` fix), note suitability for recurring `/schedule` audits, and halt immediately under **Recommend-and-Stop**.
- **Master Router, Test Parity & Integrity Gate Synchronization**:
  - Update `skills/ask-matt/SKILL.md` (navigation Mermaid diagram, category descriptions, and Routing Quick-Reference Matrix) to route 1–3 file fast-track work to `/lite` and periodic living-spec drift audits to `/spec-drift` (27 skills total under ADR 0059's *Flexible Skill Catalog*).
  - `evals/cases/spec-drift.json` MUST verify Rank-1 routing on positive living-spec drift prompts and strict pairwise owner precedence for `retro`, `code-review`, and `to-spec` on negative prompts.
  - Update `tests/test_routing_evaluator.py` (`TestEvalsCasesIntegrity`) so it dynamically enforces 1:1 evaluation-case coverage across all discovered skills under `skills/*/SKILL.md` (`>= 27` skills, including `lite` and `spec-drift`) rather than failing on the legacy hardcoded `25`-skill count.
  - Running `./scripts/verify-plugin-integrity.sh --run-tests` MUST exit `0` across `verify_integrity.py`, `agy plugin validate --json` (`0` errors, `0` warnings), `verify_routing.py` (`>= 95%` Rank-1 accuracy, `0` collision errors `< 0.75`, target `< 0.50` warning-free), `mypy --strict`, and full `unittest discover`.

#### Scenario: [SDRIFT-01] Hybrid /spec-drift combines mechanical CLI JSON with read-only semantic audit into dated report
- GIVEN a repository with Tier 3 Living Specifications under `docs/specs/<domain>/spec.md` and `GLOSSARY.md`
- WHEN the operator (or a recurring `/schedule` automation) invokes `/spec-drift`
- THEN `/spec-drift` MUST execute `.agents/plugins/agy-matt/scripts/agy-matt spec drift --all --json` first and dispatch a read-only semantic audit subagent comparing `GIVEN/WHEN/THEN` scenarios and `GLOSSARY.md` against live code for *Missing Behavior*, *Logic Divergence*, and *Undocumented Change*
- AND `/spec-drift` MUST write the combined report exclusively to `.scratch/reports/<YYYY-MM-DD>-spec-drift.md` and emit a `<= 15`-line summary with a clickable `file://` link under **Recommend-and-Stop**

#### Scenario: [SDRIFT-02] Expanded 27-skill catalog and ask-matt router pass collision gate and full plugin integrity suite
- GIVEN `skills/lite/SKILL.md`, `skills/spec-drift/SKILL.md`, `evals/cases/lite.json`, `evals/cases/spec-drift.json`, updated `skills/ask-matt/SKILL.md`, and updated `tests/test_routing_evaluator.py`
- WHEN `./scripts/verify-plugin-integrity.sh --run-tests` executes
- THEN `verify_routing.py` MUST load all `27` skills with `>= 95%` Rank-1 accuracy, `0` pairwise failures, and `0` collision errors (`< 0.75`, targeting `< 0.50` warning-free)
- AND `verify_integrity.py`, `agy plugin validate --json`, `mypy --strict`, and `python3 -m unittest discover -s tests -p "test_*.py"` MUST all exit with code `0`

#### Scenario: [ERR-SDRIFT-01] Mechanical CLI error (exit 1) or failed semantic subagent (NOT_RUN) blocks clean audit report
- GIVEN `/spec-drift` encountering either (a) `agy-matt spec drift --all --json` returning exit code `1` (missing `docs/specs/` or unreadable spec IO failure) OR (b) a semantic audit subagent timing out/erroring after 1 retry
- WHEN `/spec-drift` synthesizes the audit outcome
- THEN the skill MUST record `"ERROR"` or `NOT_RUN` explicitly in `.scratch/reports/<YYYY-MM-DD>-spec-drift.md` and chat output
- AND it MUST NEVER report a false-green clean drift audit or mutate any repository file

#### Scenario: [ERR-SDRIFT-02] Routing collision gate flags >=0.50 warnings and rejects >=0.75 description collisions
- GIVEN a synthetic skills catalog where a newly added skill description overlaps an existing skill with pairwise cosine similarity (a) `>= 0.50` and `< 0.75` OR (b) `>= 0.75`
- WHEN `CollisionMatrix.compute_collisions()` and `run_routing_evaluation()` evaluate the catalog
- THEN case (a) MUST emit a `WARNING` diagnostic identifying the colliding pair
- AND case (b) MUST emit an `ERROR` diagnostic and cause `verify_routing.py` to exit with code `1`

#### Scenario: [EDGE-SDRIFT-01] Strictly read-only Recommend-and-Stop prevents auto-mutation during scheduled drift audits
- GIVEN `/spec-drift` discovering both mechanical drift (exit `2`) and semantic *Logic Divergence* across `docs/specs/agy-matt/spec.md`
- WHEN the audit finishes writing `.scratch/reports/<YYYY-MM-DD>-spec-drift.md`
- THEN `/spec-drift` MUST NOT edit any production code, test file, `docs/specs/<domain>/spec.md`, `GLOSSARY.md`, `docs/adr/`, or `state.json` and MUST NOT run `git add` / `git commit`
- AND it MUST recommend explicit follow-up commands (`/to-spec --delta <domain>` or targeted fix) and terminate immediately under **Recommend-and-Stop**

### Requirement: Sandbox-Native Test Transport for Updater and Installer Suites
The updater and installer verification suites (`tests/test_agy_matt_updater.py`, `tests/test_enable_in_project.sh`, and `tests/test_install.sh`) MUST implement **Sandbox-Native Test Transport** so `./scripts/verify-plugin-integrity.sh --run-tests` executes 100% of unit and shell behavioral tests (`0 skipped`, zero *False Green*) in Standard Sandbox (`BypassSandbox: false`) while preserving real loopback HTTP verification on host/CI runs and leaving production URL security controls strictly untouched.

Physical Testing Seam: `tests/test_agy_matt_updater.py`, `tests/test_enable_in_project.sh`, `tests/test_install.sh`, `scripts/agy_matt/updater.py` (`run_self_update`, `fetch_bundle_to_staging`, `UpdateConfig`, `UpdateError`, `UpdateValidationError`), and `scripts/install.sh`.

Mechanical Contract:
1. **Zero Weakening of Production Security Controls**: Production `scripts/agy_matt/updater.py` (`_validate_http_url()`, `_SafeRedirectHandler`, `_download_url()`) and `scripts/install.sh` (`curl -fsSL --proto '=http,https' --proto-redir '=http,https'`) MUST remain strictly confined to `http://` and `https://` URLs with zero `file://` URL support and zero test-mode bypass branches in production code.
2. **In-Process `urllib` Mock Opener for `run_self_update()` Unit Tests (`tests/test_agy_matt_updater.py`)**: All in-process `run_self_update()` unit tests in `tests/test_agy_matt_updater.py` MUST support a deterministic in-process `urllib.request.build_opener` fixture transport built around a custom `urllib.request.BaseHandler` subclass passed alongside caller `*handlers` (so unmodified `_SafeRedirectHandler` executes on HTTP 301/302 redirect tests and `_validate_http_url()` executes on every request). The handler serves registered `http://127.0.0.1:<port>/...` routes in memory with configurable `delay_seconds` (raising `socket.timeout` when `delay_seconds` exceeds request `timeout`), returns `urllib.response.addinfourl` for `200`, raises `urllib.error.HTTPError` for `404`/`500`, and delegates `301`/`302` redirects through `parent.error("http", ...)` while passing `python3 -m mypy --strict --explicit-package-bases tests/test_agy_matt_updater.py`.
3. **Dual-Mode Loopback Probe for Subprocess CLI Tests (`tests/test_agy_matt_updater.py`)**: Subprocess tests invoking `scripts/agy-matt update` MUST probe loopback `127.0.0.1` `bind` + `listen` + `connect` capability once (honoring deterministic override `AGY_TEST_FORCE_SANDBOX_TRANSPORT=1`):
   - When loopback `127.0.0.1` is permitted and `AGY_TEST_FORCE_SANDBOX_TRANSPORT != "1"` (host / CI / `BypassSandbox: true`), execute against the real `_FixtureHTTPServer` over loopback HTTP.
   - When loopback `127.0.0.1` is blocked (`OSError` / `PermissionError`) OR `AGY_TEST_FORCE_SANDBOX_TRANSPORT=1` is set, activate a test-only `PYTHONPATH` `sitecustomize.py` fixture transport created inside the test's `TemporaryDirectory` (leaving `scripts/agy-matt` unmodified) that patches `urllib.request.build_opener` strictly for registered fixture routes while keeping `_validate_http_url()` and `_SafeRedirectHandler` active, recording every requested path into a temp log file so `srv.requests` assertions run identically with `0 skipped` and leave zero temporary artifacts behind.
4. **Dual-Mode Loopback Probe & Validating `curl` Shim (`tests/test_enable_in_project.sh` and `tests/test_install.sh`)**: Both `tests/test_enable_in_project.sh` and `tests/test_install.sh` MUST probe loopback `127.0.0.1` `bind` + `listen` + `connect` plus `curl` loopback connectivity (honoring `AGY_TEST_FORCE_SANDBOX_TRANSPORT=1`):
   - When loopback HTTP is permitted and `AGY_TEST_FORCE_SANDBOX_TRANSPORT != "1"`, start the real Python HTTP server on `127.0.0.1:<ephemeral-port>` and execute `scripts/install.sh` with the host `curl` binary.
   - When loopback HTTP is blocked by the sandbox OR `AGY_TEST_FORCE_SANDBOX_TRANSPORT=1` is set, prepend a test-only `curl` shim inside `${TEST_TMP_DIR}/shim_bin` to `PATH` (serving all tests invoking `scripts/install.sh` directly or via `scripts/enable-in-project.sh`, including `test_enable_in_project.sh` Tests 9 `[SELF-HOST-01]`, 23 `[ERR-SELF-HOST-02]`, 26 symlinked self-hosting, and 27 `AGY_MATT_LIB_ONLY=1`, plus all `test_install.sh` download/fallback/security suites). The `curl` shim MUST strictly validate that `--proto '=http,https'` and `--proto-redir '=http,https'` were passed, parse the target URL cleanly past `--` and `-o <output_file>`, reject any URL not starting with `http://` or `https://` or containing `..` path traversal (exiting non-zero), append `/${rel_path}` to `${MOCK_REQ_LOG}` when set, copy `${MOCK_DIST}/${rel_path}` to `<output_file>` on hit, and return exit code `22` on missing fixtures (`404`).

#### Scenario: [TRANS-01] In-process urllib mock opener exercises full run_self_update contract without loopback sockets
- GIVEN `tests/test_agy_matt_updater.py` executing in-process `run_self_update()` tests with the fixture `urllib` opener transport (covering 4-tier release/branch/gh-api/git-clone fallback, `_SafeRedirectHandler`, `max_time` timeout enforcement, malicious tarball rejection, atomic swap, symlink migration, and rollback)
- WHEN the unit tests run without opening any `127.0.0.1` listening socket
- THEN every `run_self_update()` test MUST pass with exit code `0` while exercising unmodified production `_validate_http_url()` and `_SafeRedirectHandler` on `http://` URLs and passing `mypy --strict`

#### Scenario: [TRANS-02] Dual-mode loopback probe executes 100% of updater and installer tests with 0 skipped in sandbox and host environments
- GIVEN `./scripts/verify-plugin-integrity.sh --run-tests` running either in Standard Sandbox (where `127.0.0.1` loopback sockets are blocked) or on a host/CI runner (where loopback sockets are permitted)
- WHEN `tests/test_agy_matt_updater.py`, `tests/test_enable_in_project.sh`, and `tests/test_install.sh` probe loopback connectivity and execute all CLI subprocess, installer, and self-hosting tests (including `test_enable_in_project.sh` Tests 9, 23, 26, and 27 and `test_install.sh` Test 22 `[SEC-01]`)
- THEN host/CI runs MUST execute against real loopback `127.0.0.1` HTTP servers, sandbox-blocked runs MUST seamlessly activate the test-only `PYTHONPATH` mock transport and validating `curl` shim, and `./scripts/verify-plugin-integrity.sh --run-tests` MUST pass with `0 skipped` and `0 failed`

#### Scenario: [ERR-TRANS-01] Production http/https-only URL enforcement remains unweakened and test curl shim rejects missing proto flags or non-http schemes
- GIVEN (a) production `scripts/agy_matt/updater.py` (`run_self_update()` / `_validate_http_url()` / `_SafeRedirectHandler`) invoked with `file:///tmp/agy-matt.tar.gz`, `ftp://example.com/a.tar.gz`, or an HTTP `302` redirect to `file:///etc/passwd` served through the in-process mock opener, OR (b) the test-only `curl` shim in `tests/test_enable_in_project.sh` / `tests/test_install.sh` invoked without `--proto '=http,https'`, without `--proto-redir '=http,https'`, or with a `file://` URL
- WHEN URL validation, redirect handling, or the test-only `curl` shim executes
- THEN production `updater.py` MUST raise `UpdateValidationError` / `UpdateError` rejecting non-`http(s)` schemes and unsafe redirects with zero production bypass hooks
- AND the test-only `curl` shim MUST fail with non-zero exit code rather than silently serving fixtures when security flags or `http(s)` schemes are violated

#### Scenario: [EDGE-TRANS-01] Forced sandbox fallback (AGY_TEST_FORCE_SANDBOX_TRANSPORT=1) handles 200 OK, 404 rollback, request logging, and symlinked self-hosting with zero temp leaks
- GIVEN `AGY_TEST_FORCE_SANDBOX_TRANSPORT=1` across `tests/test_agy_matt_updater.py`, `tests/test_enable_in_project.sh`, and `tests/test_install.sh` testing valid `agy-matt.tar.gz` (`200 OK`) downloads, missing `nonexistent-404.tar.gz` (`404`) failure paths, zero-request pre-download validation assertions (`srv.requests == []`, `MOCK_REQ_LOG`), and symlinked self-hosting targets
- WHEN the fallback `PYTHONPATH` transport and `curl` shim execute end-to-end
- THEN `200 OK` fixtures MUST install clean 9-asset bundles, `404` URLs MUST trigger clean rollback/abort preserving pre-existing bundles (`[ERR-SELF-HOST-02]`), request logs MUST accurately capture requested paths, and teardown MUST leave zero leftover shim directories or temporary files outside the test scratch directory

### Requirement: Unified Strict Phase 6 to Phase 7 Gate and Symmetric PR Prerequisites
The evaluation phase lifecycle engine (`scripts/agy_matt/phase.py`, exposing `report_phase()` and `start_phase()`) and unified CLI (`scripts/agy_matt/cli.py`, exposing `main()`) MUST enforce a single, symmetric Phase 6 -> Phase 7 clearance gate across both runtime APIs in alignment with ADR 0048 and ADR 0062:
1. `report_phase(..., "code-review", "PASS")` MUST transition `phases["5"]` to `status: "✅ completed"`, `verdict: "PASS"` and transition `phases["6"]` from `⬜ pending` (or empty) to `⏳ ready-for-audit`, while MUST NOT transition `phases["7"]` (`phases["7"].status` remains `⬜ pending`).
2. `report_phase(..., "security-audit", "PASS")` (full audit or `bypassed=True`) MUST transition `phases["7"]` from `⬜ pending`, `⏳ ready-for-audit`, or empty to `⏳ ready-for-pr` (updating `phases["7"].updatedAt`) without ever mutating `phases["7"].status`, `phases["7"].verdict`, or `phases["7"].updatedAt` when `phases["7"]` is already `🟡 in-progress`, `✅ completed`, `🔄 fix-loop ...`, or `⚠️ escalated-to-human`.
3. `start_phase(..., "pr")` in `scripts/agy_matt/phase.py` and `agy-matt resolve --validate-phase-prerequisites pr` in `scripts/agy_matt/cli.py` MUST enforce identical three-gate prerequisites before allowing Phase 7 execution (reusing existing phase-completion/bypass predicates in `phase.py` and `cli.py` without duplicating helper layers): (a) Phase 4 has `>= 1` ticket and 100% of tickets are resolved, (b) Phase 5 (`code-review`) is completed or `verdict == "PASS"` (never `verdict == "FAIL"` or `bypassed`), and (c) Phase 6 (`security-audit`) is completed, `verdict == "PASS"`, or `⏭️ bypassed` (`"⏭️"` or `"bypassed"` in `phases["6"].status`) with `verdict != "FAIL"`. Any unmet prerequisite MUST fail cleanly (`StateConflictError` -> CLI exit `1` for `start_phase`; `❌ [ERR-EXCL-02]` on `stderr` -> CLI exit `1` for `--validate-phase-prerequisites pr`) with zero disk mutation. Note: `start_phase(..., "pr")` remains idempotent if Phase 7 is already `🟡 in-progress`.

Physical Testing Seam: `scripts/agy_matt/phase.py#report_phase`, `scripts/agy_matt/phase.py#start_phase`, `scripts/agy_matt/cli.py#main`

#### Scenario: [SECGATE-01] Phase 5 code-review PASS unlocks only Phase 6 while Phase 7 remains pending
- GIVEN a feature workspace where all Phase 4 tickets are `resolved`, Phase 5 (`code-review`) is `🟡 in-progress`, and Phases 6 and 7 are `⬜ pending`
- WHEN `report_phase(feature_dir, "code-review", "PASS")` or `agy-matt report code-review PASS --feature <feature-slug>` executes
- THEN `phases["5"].status` MUST become `"✅ completed"` with `verdict == "PASS"`
- AND `phases["6"].status` MUST transition to `"⏳ ready-for-audit"`
- AND `phases["7"].status` MUST remain `"⬜ pending"` in both `state.json` and the re-rendered `task-graph.md`

#### Scenario: [SECGATE-02] Phase 6 security-audit PASS or explicit bypass unlocks Phase 7 and clears both PR prerequisite gates
- GIVEN a feature workspace where Phase 4 tickets are 100% `resolved`, Phase 5 is `"✅ completed"` (`PASS`), Phase 6 is `"⏳ ready-for-audit"` or `"🟡 in-progress"`, and Phase 7 is `"⬜ pending"`
- WHEN either (a) `report_phase(feature_dir, "security-audit", "PASS")` OR (b) `report_phase(feature_dir, "security-audit", "PASS", bypassed=True)` executes
- THEN `phases["7"].status` MUST transition from `"⬜ pending"` to `"⏳ ready-for-pr"` with updated `phases["7"].updatedAt`
- AND `agy-matt resolve --validate-phase-prerequisites pr --feature <feature-slug>` MUST exit `0`
- AND `start_phase(feature_dir, "pr")` (or `agy-matt report pr --start --feature <feature-slug>`) MUST succeed with exit `0` and transition `phases["7"].status` to `"🟡 in-progress"`

#### Scenario: [ERR-SECGATE-01] Symmetric PR gate rejection when Phase 6 is pending, ready-for-audit, in-progress, or FAIL
- GIVEN a feature workspace where Phase 4 tickets are 100% `resolved` and Phase 5 (`code-review`) is `"✅ completed"` (`PASS`), while Phase 6 (`security-audit`) is in any uncleared state: `"⬜ pending"`, `"⏳ ready-for-audit"`, `"🟡 in-progress"`, `"🔄 fix-loop (attempt 1/2)"`, `"⚠️ escalated-to-human"`, or `verdict == "FAIL"`
- WHEN `start_phase(feature_dir, "pr")`, `agy-matt report pr --start --feature <feature-slug>`, OR `agy-matt resolve --validate-phase-prerequisites pr --feature <feature-slug>` executes
- THEN `start_phase` MUST raise `StateConflictError` (CLI exit `1`) and `--validate-phase-prerequisites pr` MUST emit `❌ [ERR-EXCL-02]` identifying `Phase 6: Semantic Security Audit` to `stderr` with exit `1`
- AND `state.json` and `task-graph.md` MUST remain byte-for-byte unmutated on disk

#### Scenario: [ERR-SECGATE-02] PR gate fails fast on missing or corrupted state.json and active Git index lock
- GIVEN a feature workspace with (a) malformed JSON in `.scratch/<feature-slug>/state.json`, (b) a non-existent feature directory, OR (c) an active `.git/index.lock` file in the repository during `start_phase(feature_dir, "pr")`
- WHEN `start_phase(feature_dir, "pr")` or `agy-matt report pr --start --feature <feature-slug>` executes
- THEN execution MUST fail fast with `StateValidationError` (exit `2` for malformed JSON), `FileNotFoundError` (exit `1` for missing feature directory), or `StateConflictError` (exit `1` for `.git/index.lock`) without mutating `state.json`, deleting `.git/index.lock`, or silently unlocking Phase 7

#### Scenario: [EDGE-SECGATE-01] Phase 6 clearance does not downgrade an already in-progress or completed Phase 7
- GIVEN a feature workspace where Phase 7 (`pr`) is already `"🟡 in-progress"` or `"✅ completed"` (`verdict: "PASS"`) with a recorded `phases["7"].updatedAt` timestamp
- WHEN `report_phase(feature_dir, "security-audit", "PASS")` or `report_phase(feature_dir, "security-audit", "PASS", bypassed=True)` is re-invoked
- THEN `phases["7"].status`, `phases["7"].verdict`, and `phases["7"].updatedAt` MUST be preserved intact and MUST NOT be downgraded back to `"⏳ ready-for-pr"`

### Requirement: Strict CLI Contract for Explicit Security Gate Bypass
The input validator (`scripts/agy_matt/phase.py#validate_report_inputs`), phase reporting engine (`scripts/agy_matt/phase.py#report_phase`), and CLI report subcommand (`scripts/agy_matt/cli.py#main`) MUST enforce a strict fail-fast schema and canonical defaults for `agy-matt report security-audit PASS --bypassed`:
1. **Fail-Fast Scope & Flag-Pairing Guard**: `validate_report_inputs()` (extended with backward-compatible optional keyword-only arguments `phase: str = ""`, `bypassed: bool = False`, and `bypass_reason: str = ""`) and the `agy-matt report` CLI entrypoint (`scripts/agy_matt/cli.py#main`) MUST reject invalid bypass combinations whenever:
   - (a) `bypassed=True` is combined with `verdict == "FAIL"`;
   - (b) `bypassed=True` is passed with an empty `phase` or any phase other than `security-audit` / Phase `"6"` (e.g. `code-review`, `pr`, `5`, `7`);
   - (c) `--bypassed` OR non-empty `--bypass-reason` is combined with `--start`;
   - (d) non-empty `bypass_reason` (`bypass_reason.strip() != ""`) is passed WITHOUT `bypassed=True` (`--bypass-reason` without `--bypassed`); or
   - (e) `bypassed=True` is combined with `NOT_RUN` in `reviewer_status` (or `axis_standards`, `axis_spec`, `summary`, `findings`) — `--bypassed` MUST NOT exempt `PASS` from the Failed-Reviewer Guard (`NOT_RUN != PASS`, `[ERR-REV-NOTRUN]`).
   Every rejected invocation MUST raise `StateValidationError` (CLI exit `2`) BEFORE loading or mutating `state.json` or `task-graph.md` and MUST NOT emit a `🛑 STOP TURN` banner.
2. **Canonical Bypass Status & Reason Default**: On valid `report_phase(..., "security-audit", "PASS", bypassed=True, bypass_reason=...)`, single-line whitespace-collapsed `bypass_reason` MUST default to `"0 attack surface files detected"` when omitted or blank, persisting `phases["6"].status = "⏭️ bypassed (<reason>)"` and `phases["6"].verdict = "PASS"`.
3. **Canonical Bypass Deliverable Overwrite & Subsequent Audit Restoration**: When `bypassed=True` on Phase 6 and `deliverable` is omitted (`None`) or blank (`not deliverable.strip()`), `report_phase()` MUST set `phases["6"].deliverable = "N/A (bypassed)"`, unconditionally overwriting any pre-existing default placeholder (such as `` `.scratch/<slug>/security-audit.md` ``) so `task-graph.md` never references a non-existent report. An explicit non-empty `--deliverable` override MUST be preserved (`deliverable.strip()`). Conversely, when a subsequent non-bypassed Phase 6 report (`bypassed=False`, e.g., after Stale-Bypass Trigger H activates) omits `deliverable` (or passes blank) while `phases["6"].deliverable` currently holds `"N/A (bypassed)"` or is empty, `report_phase()` MUST restore the default `` `.scratch/<slug>/security-audit.md` `` deliverable.
4. **Canonical Bypass Active Phase Default**: When `bypassed=True` on Phase 6 and `active_phase` is omitted (`None`) or blank, `report_phase()` MUST default `state.activePhase = "pr"`, while still honoring any explicit non-empty `--active-phase` override.

Physical Testing Seam: `scripts/agy_matt/phase.py#validate_report_inputs`, `scripts/agy_matt/phase.py#report_phase`, `scripts/agy_matt/cli.py#main`

#### Scenario: [BYPASS-01] Default security-audit PASS --bypassed applies canonical status, deliverable overwrite, activePhase, and Phase 7 unlock
- GIVEN a feature workspace where Phase 5 (`code-review`) passed, `phases["6"].status` is `"⏳ ready-for-audit"` (or `"🟡 in-progress"`), `phases["6"].deliverable` holds the default placeholder `` `.scratch/<slug>/security-audit.md` ``, and `phases["7"].status` is `"⬜ pending"`
- WHEN `agy-matt report security-audit PASS --bypassed --feature <feature-slug>` executes without `--bypass-reason`, `--deliverable`, or `--active-phase`
- THEN the CLI MUST exit `0` and emit `SECURITY_AUDIT_RESULT` (`verdict: PASS`) alongside the `🛑 STOP TURN` banner
- AND `state.json` MUST persist `phases["6"].status == "⏭️ bypassed (0 attack surface files detected)"`, `phases["6"].verdict == "PASS"`, `phases["6"].deliverable == "N/A (bypassed)"`, `phases["7"].status == "⏳ ready-for-pr"`, and `activePhase == "pr"`
- AND the unidirectionally rendered `task-graph.md` MUST display `⏭️ bypassed (0 attack surface files detected)` and `N/A (bypassed)` in the Phase 6 row (never `.scratch/<slug>/security-audit.md`) and `⏳ ready-for-pr` in the Phase 7 row

#### Scenario: [BYPASS-02] Explicit bypass-reason, deliverable, and active-phase overrides are honored with single-line sanitization
- GIVEN a feature workspace eligible for Phase 6 bypass
- WHEN `agy-matt report security-audit PASS --bypassed --bypass-reason "Docs-only   change\nzero routes" --deliverable "Exempt (ADR 0062)" --active-phase pr --feature <feature-slug>` executes
- THEN the CLI MUST exit `0`
- AND `phases["6"].status` MUST be `"⏭️ bypassed (Docs-only change zero routes)"` with single-line whitespace normalization
- AND `phases["6"].deliverable` MUST be `"Exempt (ADR 0062)"` and `state.activePhase` MUST be `"pr"`

#### Scenario: [ERR-BYPASS-01] Fail-fast StateValidationError on invalid --bypassed verdict, non-Phase-6 target, --start conflict, orphan --bypass-reason, or NOT_RUN reviewer status
- GIVEN a valid feature workspace with on-disk `state.json` and `task-graph.md`
- WHEN any of the following invalid invocations execute:
- THEN `validate_report_inputs` / `report_phase` MUST raise `StateValidationError` (prefixed with `[ERR-REV-NOTRUN]` for `NOT_RUN` cases) and the CLI MUST exit with code `2`, printing an actionable diagnostic to `stderr` without printing a `🛑 STOP TURN` banner
- AND `state.json` and `task-graph.md` MUST remain byte-for-byte unmutated on disk

#### Scenario: [ERR-BYPASS-02] Active Git lock and unwritable workspace directory halt bypass safely without partial state corruption
- GIVEN a feature workspace where (a) an active `.git/index.lock` exists in the repository OR (b) `.scratch/<feature-slug>/` is read-only (`chmod 555`) causing atomic write failure
- WHEN `agy-matt report security-audit PASS --bypassed --feature <feature-slug>` executes
- THEN case (a) MUST raise `StateConflictError` (CLI exit `1`) while preserving `.git/index.lock` and leaving `state.json` and `task-graph.md` untouched
- AND case (b) MUST fail cleanly with `StatePersistenceError` / `OSError` (CLI exit `1`), cleaning up any temporary file and leaving the preexisting `state.json` and `task-graph.md` uncorrupted

#### Scenario: [EDGE-BYPASS-01] Idempotent repeat bypass and deliverable restoration on subsequent non-bypassed audit
- GIVEN a feature workspace where Phase 5 `code-review PASS` has cleared and `agy-matt report security-audit --start --feature <feature-slug>` has transitioned Phase 6 to `🟡 in-progress`
- WHEN `agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug>` is invoked once and then invoked a second time sequentially
- THEN both invocations MUST exit `0` and persist `phases["6"].status == "⏭️ bypassed (0 attack surface files detected)"`, `phases["6"].deliverable == "N/A (bypassed)"`, `phases["7"].status == "⏳ ready-for-pr"`, and `activePhase == "pr"`
- AND `state.reviewedCommits` MUST NOT accumulate duplicate entries and both consecutive `task-graph.md` renders MUST be byte-for-byte identical
- AND if a subsequent non-bypassed `report_phase(feature_dir, "security-audit", "PASS")` runs without an explicit `deliverable` override (e.g., after Stale-Bypass Trigger H activates), `phases["6"].status` MUST transition to `"✅ completed"` and `phases["6"].deliverable` MUST restore to `` `.scratch/<feature-slug>/security-audit.md` ``

### Requirement: Mandatory Bypass Persistence Across Command Center and Direct Security-Audit Lean Bypass
The Command Center routing runbooks (`skills/to-tickets/SKILL.md` and `skills/to-tickets/references/command-center-routing-and-cockpit.md`) and direct security audit runbook (`skills/security-audit/SKILL.md` Step 1.4) SHALL mandate executing the atomic, workspace-scoped CLI bypass command whenever Phase 6 is skipped due to zero Dual-Domain attack-surface matches—appending `--from-cc` strictly on Command Center invocations while preserving default worker-tab `🛑 STOP TURN` emission on direct `/security-audit` Lean Bypass:
1. **Command Center Routing (`skills/to-tickets/SKILL.md` & `skills/to-tickets/references/command-center-routing-and-cockpit.md`)**: When post-review Dual-Domain Attack Surface evaluation detects zero Domain A/B matches (and no manual override `audit_required: true`, `--audit`, or `--force-audit` is active), the Command Center MUST emit the single-line security gate blockquote (`> 🛡️ Security Gate: Bypassed ...`) AND execute:
   `.agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug> --from-cc`
   before emitting the 1-line `/pr` handoff command (and MAY append `--from-cc` on Command Center `agy-matt report security-audit --start --feature <feature-slug> --from-cc` calls). Manual hand-editing of `activePhase: "pr"` in `state.json` without executing this CLI command is strictly prohibited.
2. **Direct `/security-audit` Lean Bypass (`skills/security-audit/SKILL.md` Step 1.4)**: Because Step 1.2 already executes `agy-matt report security-audit --start --feature <feature-slug>` (placing Phase 6 in `🟡 in-progress`), when Step 1.4 (*Lean Bypass*) detects zero Domain A or Domain B attack surfaces and `--all` is omitted, `/security-audit` MUST execute the worker-tab atomic CLI command WITHOUT `--from-cc`:
   `.agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug>`
   before emitting `"No public attack surface modifications detected; audit skipped."` and concluding with Recommend-and-Stop (preserving `🛑 STOP TURN`).
3. **Prefix-Approvable Atomic Command Hygiene**: All runbooks MUST document the command as a single standalone invocation with zero shell chaining (`&&`, `||`, `;`, `|`), preserving Antigravity prefix auto-approval.

Physical Testing Seam: `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, `skills/security-audit/SKILL.md`

#### Scenario: [CCBYP-01] Command Center skill and routing reference mandate atomic --from-cc bypass persistence prior to /pr handoff
- GIVEN `skills/to-tickets/SKILL.md` and `skills/to-tickets/references/command-center-routing-and-cockpit.md` on disk
- WHEN inspected for post-review Dual-Domain Security Gate bypass handling
- THEN both documents MUST explicitly mandate executing `.agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug> --from-cc` alongside the single-line `> 🛡️ Security Gate: Bypassed ...` blockquote before emitting the `/pr` starter command
- AND the routing reference MUST explicitly forbid editing `activePhase: "pr"` directly without persisting the Phase 6 bypass through `agy-matt report`

#### Scenario: [CCBYP-02] Direct /security-audit Step 1.4 Lean Bypass mandates atomic worker-tab bypass persistence without --from-cc to clear in-progress state
- GIVEN `skills/security-audit/SKILL.md` Step 1.2 (`--start`) and Step 1.4 (*Dual-Domain Scoping & Lean Bypass*) on disk
- WHEN inspected for zero-attack-surface lean bypass behavior (when `--all` is omitted)
- THEN Step 1.4 MUST explicitly mandate executing `.agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug>` (without `--from-cc`, preserving `🛑 STOP TURN`) prior to emitting `"No public attack surface modifications detected; audit skipped."` and concluding cleanly with Recommend-and-Stop

#### Scenario: [ERR-CCBYP-01] Atomic command discipline and manual-override or Domain B bypass prohibition remain intact
- GIVEN `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/security-audit/SKILL.md`
- WHEN audited for command syntax and Dual-Domain bypass boundaries
- THEN every documented `agy-matt report security-audit PASS --bypassed` command MUST be a standalone atomic command with zero `&&`, `||`, `;`, or `|` shell chaining
- AND all three files MUST preserve mandatory `/security-audit` execution (never bypassing) whenever manual overrides (`audit_required: true`, `--audit`, `--force-audit`, `--all`) or Domain B attack-surface modifications (`*.sh`, `scripts/**/*.py` with `subprocess`/`sqlite3`/`tempfile`, `hooks.json`) are present

#### Scenario: [EDGE-CCBYP-01] Fresh-tab /pr precondition gate passes immediately after Command Center --from-cc or Lean Bypass persistence
- GIVEN a feature workspace where Phase 5 `code-review PASS` was recorded and either the Command Center bypass sequence (`--from-cc`) or `/security-audit` Step 1.2 (`--start`) followed by Step 1.4 (`PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr`) has executed
- WHEN a fresh `/pr` tab runs `agy-matt resolve --validate-phase-prerequisites pr --feature <feature-slug>` followed by `agy-matt report pr --start --feature <feature-slug>`
- THEN both commands MUST exit `0` with zero `[ERR-EXCL-02]` errors and transition Phase 7 cleanly to `🟡 in-progress`

### Requirement: PR Authoritative Bypass Consumption and Stale-Bypass Trigger H Guard
The Pull Request authoring skill (`skills/pr/SKILL.md`) and canonical PR template reference (`skills/pr/references/pr-template-and-publishing.md`) MUST recognize a persisted Phase 6 bypass in `.scratch/<feature-slug>/state.json` as authoritative Main Flow clearance while enforcing the **Stale-Bypass Trigger H Guard** against post-bypass attack-surface commits:
1. **Authoritative Main Flow Bypass Recognition (`skills/pr/SKILL.md`)**: During Main Flow evaluation ingestion, `/pr` MUST inspect `.scratch/<feature-slug>/state.json` alongside `.scratch/<feature-slug>/code-review.md` and `.scratch/<feature-slug>/security-audit.md`. When `code-review.md` confirms Phase 5 `PASS` AND `state.json` records `phases["6"].status` containing `⏭️ bypassed` or `bypassed` (with zero stale post-bypass attack-surface commits), `/pr` MUST treat Phase 6 as cleared in Main Flow mode and MUST NOT fall back to standalone `/ship` fan-out or dispatch `security-auditor`.
2. **Canonical `BYPASSED (<reason>)` Ship Decision Format (`skills/pr/SKILL.md` & `skills/pr/references/pr-template-and-publishing.md`)**: When Phase 6 clearance comes from a recorded bypass in `state.json`, `/pr` MUST render `- **Security Audit:** BYPASSED (<reason from state.json>)` inside `## Ship Decision: GO | NO-GO` (defaulting `<reason from state.json>` to `"0 attack surface files detected"` if bare `⏭️ bypassed`) and MUST omit the 5-vector `PASS | FAIL` sub-bullets so zero fabricated vector verdicts appear in the PR body.
3. **Stale-Bypass Trigger H Guard (`skills/pr/SKILL.md`)**: Before honoring a recorded Phase 6 bypass, `/pr` MUST compute the post-bypass changed-file delta deterministically:
   - **When `state.reviewedCommits` contains an ancestor of `HEAD`**: Identify the newest recorded commit SHA in `state.reviewedCommits` that is an ancestor of `HEAD` (`git merge-base --is-ancestor <sha> HEAD`) and inspect changed files across `<latest-reviewed-sha>..HEAD` (plus any staged or unstaged working-tree edits).
   - **When `state.reviewedCommits` is empty (`[]`) or no recorded SHA is an ancestor of `HEAD` (e.g., after rebase/amend or omitted `--commits`)**: Fall back deterministically (fail-closed) to the full feature-branch diff against the merge-base (`git diff --name-only $(git merge-base <base-branch> HEAD)..HEAD`, resolving `<base-branch>` across `main`, `master`, `origin/main`, `origin/master`).
   If any file in that inspected delta modifies Domain A (`**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, `'use server'`) or Domain B (`scripts/**/*.sh`, `scripts/**/*.py` with `subprocess`/`os.system`/`sqlite3`/`tempfile`, `hooks.json`, `hooks/**/*.sh`) attack-surface paths, `/pr` MUST treat the prior bypass as stale and activate Trigger H (`security-auditor` dispatch in read-only mode) before permitting `GO`. If the inspected delta touches only non-attack-surface files, the prior bypass remains valid.

Physical Testing Seam: `skills/pr/SKILL.md`, `skills/pr/references/pr-template-and-publishing.md`

#### Scenario: [PRBYP-01] Main Flow /pr honors state.json Phase 6 bypass without standalone /ship security-auditor fallback
- GIVEN `skills/pr/SKILL.md` on disk
- WHEN inspected across its workflow flowchart, Autonomous Context Resolution (`[AUTO-03]`), and Pre-Release Fan-Out Gate (`/ship` vs Main Flow Ingestion) sections
- THEN `skills/pr/SKILL.md` MUST explicitly state that a verified Phase 5 `code-review.md` `PASS` combined with `phases["6"].status` containing `⏭️ bypassed` / `bypassed` in `.scratch/<feature-slug>/state.json` constitutes valid Main Flow clearance even when `.scratch/<feature-slug>/security-audit.md` does not exist
- AND `skills/pr/SKILL.md` MUST explicitly forbid falling back to standalone `/ship` fan-out or dispatching `security-auditor` when Phase 6 is validly bypassed and not stale

#### Scenario: [PRBYP-02] PR template and skill render Security Audit BYPASSED reason without fabricated 5-vector PASS bullets
- GIVEN `skills/pr/SKILL.md` and `skills/pr/references/pr-template-and-publishing.md` on disk
- WHEN inspected for `## Ship Decision: GO | NO-GO` Security Audit formatting
- THEN both files MUST document the `BYPASSED (<reason from state.json>)` option (`- **Security Audit:** BYPASSED (<reason from state.json>)`) alongside `PASS | FAIL`
- AND both files MUST explicitly instruct omitting the 5-vector sub-bullets (`IDOR / Tenancy`, `Server Actions Authentication`, `Boundary Input Validation`, `Mass Assignment Prevention`, `Client Secret Exposure`) whenever the Security Audit status is `BYPASSED`

#### Scenario: [ERR-PRBYP-01] Stale-Bypass Trigger H Guard reactivates security-auditor when post-bypass commits (or merge-base fallback on empty reviewedCommits) touch Domain A or Domain B attack surfaces
- GIVEN `skills/pr/SKILL.md` `## Pre-PR Attack Surface Security Gate (Trigger H)` on disk
- WHEN inspected for stale-bypass detection against `state.reviewedCommits` (including the fail-closed `git merge-base <base-branch> HEAD..HEAD` fallback when `state.reviewedCommits` is empty or contains no ancestor of `HEAD`)
- THEN `skills/pr/SKILL.md` MUST explicitly mandate inspecting the delta from the latest ancestor in `state.reviewedCommits` to `HEAD` (or `git merge-base <base-branch> HEAD..HEAD` when `state.reviewedCommits` is empty/rebased) and treating a prior `phases["6"]` bypass as stale whenever that delta modifies Domain A (`**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, `'use server'`) or Domain B (`scripts/**/*.sh`, `scripts/**/*.py` with `subprocess`/`os.system`/`sqlite3`/`tempfile`, `hooks.json`, `hooks/**/*.sh`) attack-surface files
- AND `skills/pr/SKILL.md` MUST mandate activating Trigger H (`security-auditor` dispatch in read-only mode) and blocking `GO` on Critical/High findings before allowing PR creation

#### Scenario: [EDGE-PRBYP-01] Non-attack-surface commits (or empty reviewedCommits on a non-attack-surface branch) keep bypass valid without redundant Trigger H dispatch
- GIVEN `skills/pr/SKILL.md` `## Pre-PR Attack Surface Security Gate (Trigger H)` on disk
- WHEN a feature branch has a recorded Phase 6 `⏭️ bypassed (<reason>)` in `state.json` and either (a) subsequent unreviewed commits beyond `state.reviewedCommits` modify only non-attack-surface files, OR (b) `state.reviewedCommits` is empty and the `git merge-base <base-branch> HEAD..HEAD` fallback diff contains only non-attack-surface files (such as documentation, specs, or non-security unit tests)
- THEN `skills/pr/SKILL.md` MUST confirm that the recorded bypass remains valid without triggering a redundant `security-auditor` dispatch, while preserving the `- **Security Audit:** BYPASSED (<reason from state.json>)` output in `## Ship Decision`

### Requirement: Native Antigravity Progress Telemetry and Milestone Blockquote Retirement
All orchestrator and router skills (`skills/implement/SKILL.md`, `skills/implement/references/rationalizations-and-red-flags.md`, `skills/to-spec/SKILL.md`, `skills/code-review/SKILL.md`, and `skills/ask-matt/SKILL.md`) and structural integrity tests (`tests/test_verify_integrity.py`) MUST adopt **Native Progress Telemetry** under ADR 0063, retiring all legacy Antigravity 1.x manual progress/standby blockquotes (ADR 0017) while strictly preserving functional audit signals and internal disk orchestration contracts:
1. **Complete Removal of Legacy Manual Progress & Standby Blockquotes**:
   - `skills/implement/SKILL.md`: Remove all manual Milestone 1–3 blockquotes (`> 🚀 **Stage 1 (Builder)**: ...`, `> 🔍 **Stage 2 (Improvement)**: ...`, `> 🛡️ **Stage 3 (Verification Gate)**: ...`) and the ADR 0017 `Single-Notification Stream Invariant` Turn-2 blockquote instruction; rename Step 2–4 headings cleanly to `### Step 2: Builder Subagent Dispatch ([ORCH-01])`, `### Step 3: Adaptive Review Gate`, and `### Step 4: Double-Verification Gate ([GATE-01], [CONT-01])` (and rename Step 4 item 1 from `**Same-Turn Milestone 3 ([CONT-01])**` to `**Same-Turn Verification Continuation ([CONT-01])**`) while preserving `### Step 1: Ticket Ingestion, Concurrency Guard & Pre-Flight` and `### Step 5: Resolution, Completion Artifact & Single-Ticket Termination`.
   - `skills/implement/references/rationalizations-and-red-flags.md`: Replace the legacy Single-Notification Stream (ADR 0017) rationalization row and red-flag bullet referencing manual Stage 1 (`🚀`) / Stage 2 (`🔍`) / Stage 3 (`🛡️`) milestone blockquotes with **Native Progress Telemetry (ADR 0063)** banning both pre-call announcements AND manual cosmetic progress blockquotes or standalone `"Standing by..."` chat turns.
   - `skills/to-spec/SKILL.md`: Remove `> 📝 **Stage 1 (Spec Drafter)**: Synthesizing initial specification draft in background...` and `> 🔍 **Stage 2 (Adversarial Auditor)**: Stress-testing physical seams and injecting negative scenarios...` from Step 3.
   - `skills/code-review/SKILL.md`: Remove `**Single-Notification Stream Invariant (ADR 0017)**` and `> 🔍 **Code Review**: Subagents active in background. Standing by for audit...` from Step 4.
   - `skills/ask-matt/SKILL.md`: Update the Step 4 `/implement` router summary to reference **Native Progress Telemetry** instead of legacy `Single-Notification Stream`.
2. **Native Progress Telemetry Dispatch & Same-Turn Continuation Contract**:
   - Every background subagent dispatch across `/implement`, `/to-spec`, and `/code-review` MUST invoke `invoke_subagent` silently alongside native `update_steps` (using short, plain, imperative titles of 2–6 words strictly free of internal plan prefixes such as `"Stage 1"`, `"Stage 2"`, or `"Step N:"`) and `update_focus`, relying exclusively on Antigravity's native `Started <Role>` card with zero manual progress blockquotes or standalone `"Standing by..."` narration-only turns.
   - Same-turn tool-call continuation (`[CONT-01]` for Step 4 Double-Verification Gate and `[CONT-02]` for Step 3 Escalation Path in `skills/implement/SKILL.md`) MUST be preserved verbatim in semantics by executing `execution-state.json` update + `update_steps`/`update_focus` + `run_command` or `invoke_subagent` directly in the same turn without emitting manual milestone blockquotes.
3. **Preservation of Functional Audit Signals, Internal Disk State, and Progressive Disclosure Ceilings**:
   - Functional decision records and warnings MUST remain strictly untouched: Command Center's single-line Security Gate audit trail (`> 🛡️ Security Gate: Bypassed ...` / `> 🛡️ Security Gate: Trigger H Activated ...` per `[ROUTE-03]`) and timeout/escalation advisories (`> ⚠️ **Risk Advisory**: ...` per `[ESC-01]`).
   - Internal disk orchestration mechanics MUST remain strictly unchanged: `.scratch/<feature-slug>/execution-state.json` stage keys (`activeStage`, `1_preflight`..`5_commit_and_resolve`), `.scratch/<feature-slug>/stage1-<ticket-id>.md` zero-copy handoff buffer, the 5 sequential steps in `skills/implement/SKILL.md`, the `--direct` escape hatch, and progressive disclosure ceilings (`<= 250` physical lines for `skills/implement/SKILL.md`, `<= 24,000` UTF-8 bytes for all edited `SKILL.md` files).
4. **Integrity Suite Regression Guard (`tests/test_verify_integrity.py`)**:
   - `tests/test_verify_integrity.py#TestFrontmatterValidator.test_skill_edge_prog_disc_01_runbook_sequence_and_milestones` MUST preserve its existing `skills/diagnosing-bugs/SKILL.md` 5-step and `--diagnose-only`/`--direct` assertions while updating `skills/implement/SKILL.md` assertions to verify all 5 sequential steps (matching `### Step 2: Builder Subagent Dispatch`, `### Step 3: Adaptive Review Gate`, and `### Step 4: Double-Verification Gate`), `<= 250` physical lines, `--direct` escape hatch, Native Progress Telemetry (`update_steps` and `update_focus` across `skills/implement/SKILL.md`, `skills/to-spec/SKILL.md`, and `skills/code-review/SKILL.md`; `Native Progress Telemetry` in `skills/ask-matt/SKILL.md` and `skills/implement/references/rationalizations-and-red-flags.md`), and strict absence (`assertNotIn`) of both legacy `Single-Notification Stream` (across `skills/implement/SKILL.md`, `skills/implement/references/rationalizations-and-red-flags.md`, `skills/code-review/SKILL.md`, and `skills/ask-matt/SKILL.md`) and retired manual progress blockquotes (`> 🚀 **Stage 1 (Builder)**:`, `> 🔍 **Stage 2 (Improvement)**:`, `> 🛡️ **Stage 3 (Verification Gate)**:`, `> 📝 **Stage 1 (Spec Drafter)**:`, `> 🔍 **Stage 2 (Adversarial Auditor)**:`, `> 🔍 **Code Review**:`) across `skills/implement/SKILL.md`, `skills/to-spec/SKILL.md`, and `skills/code-review/SKILL.md`.

Physical Testing Seam: `skills/implement/SKILL.md`, `skills/implement/references/rationalizations-and-red-flags.md`, `skills/to-spec/SKILL.md`, `skills/code-review/SKILL.md`, `skills/ask-matt/SKILL.md`, `tests/test_verify_integrity.py#TestFrontmatterValidator.test_skill_edge_prog_disc_01_runbook_sequence_and_milestones`

#### Scenario: [TELEM-01] Orchestrator and router skills enforce Native Progress Telemetry without legacy milestone blockquotes
- GIVEN `skills/implement/SKILL.md`, `skills/implement/references/rationalizations-and-red-flags.md`, `skills/to-spec/SKILL.md`, `skills/code-review/SKILL.md`, and `skills/ask-matt/SKILL.md` on disk
- WHEN inspected for subagent dispatch telemetry, step headings, and progress narration contracts
- THEN `skills/implement/SKILL.md` MUST retain all 5 sequential steps with clean headings (`### Step 2: Builder Subagent Dispatch`, `### Step 3: Adaptive Review Gate`, `### Step 4: Double-Verification Gate`), measure `<= 250` lines and `<= 24,000` bytes, and mandate silent `invoke_subagent` dispatch paired with native `update_steps` (2–6 word plain imperative titles free of `"Stage 1"`/`"Stage 2"`/`"Step N:"` prefixes) and `update_focus` alongside same-turn `[CONT-01]`/`[CONT-02]` continuation
- AND `skills/to-spec/SKILL.md`, `skills/code-review/SKILL.md`, and `skills/implement/references/rationalizations-and-red-flags.md` MUST mandate silent `invoke_subagent` dispatch relying on native `Started <Role>` cards paired with `update_steps`/`update_focus` with zero manual progress blockquotes or standalone `"Standing by..."` narration turns
- AND `skills/ask-matt/SKILL.md` MUST reference **Native Progress Telemetry** instead of legacy `Single-Notification Stream` in its `/implement` summary

#### Scenario: [ERR-TELEM-01] Integrity test suite rejects reintroduced legacy milestone blockquotes or Single-Notification Stream strings across orchestrator and router skills
- GIVEN `tests/test_verify_integrity.py#TestFrontmatterValidator.test_skill_edge_prog_disc_01_runbook_sequence_and_milestones` executing against `skills/implement/SKILL.md`, `skills/implement/references/rationalizations-and-red-flags.md`, `skills/to-spec/SKILL.md`, `skills/code-review/SKILL.md`, and `skills/ask-matt/SKILL.md`
- WHEN any retired legacy milestone blockquote (`> 🚀 **Stage 1 (Builder)**:`, `> 🔍 **Stage 2 (Improvement)**:`, `> 🛡️ **Stage 3 (Verification Gate)**:`, `> 📝 **Stage 1 (Spec Drafter)**:`, `> 🔍 **Stage 2 (Adversarial Auditor)**:`, or `> 🔍 **Code Review**:`) or legacy `Single-Notification Stream` string is present in those files OR any orchestrator skill omits `update_steps`/`update_focus` OR `skills/implement/SKILL.md` exceeds `250` lines / `24,000` bytes
- THEN `tests/test_verify_integrity.py` MUST fail with a non-zero exit code identifying the prohibited legacy blockquote, stale `Single-Notification Stream` reference, or missing Native Progress Telemetry contract

#### Scenario: [EDGE-TELEM-01] Functional Security Gate audit trails, Risk Advisories, and internal disk orchestration contracts remain intact
- GIVEN the updated skill runbooks and references after retiring legacy milestone blockquotes under ADR 0063
- WHEN inspecting Command Center routing (`skills/to-tickets/SKILL.md` & `skills/to-tickets/references/command-center-routing-and-cockpit.md`) and `/implement` error recovery & execution state contracts (`skills/implement/SKILL.md` & `skills/implement/references/error-handling-and-recovery.md`)
- THEN functional decision and warning signals (`> 🛡️ Security Gate: Bypassed ...` / `> 🛡️ Security Gate: Trigger H Activated ...` per `[ROUTE-03]` and `> ⚠️ **Risk Advisory**: ...` per `[ESC-01]`) MUST remain strictly intact
- AND internal disk orchestration contracts (`execution-state.json` stage keys, `.scratch/<feature-slug>/stage1-<ticket-id>.md` zero-copy handoff buffer, and `--direct` escape hatch) MUST remain strictly unchanged

### Requirement: Per-Wave Command Center Sync, Ticket Conversation Persistence, and Canonical Progress Card
The Feature State Store (`scripts/agy_matt/state.py`), multi-wave tab spawner (`scripts/agy_matt/spawner.py`), unified status CLI (`scripts/agy_matt/cli.py`), and Command Center orchestration runbooks (`skills/implement-spawn/SKILL.md` and `skills/to-tickets/references/command-center-routing-and-cockpit.md`) SHALL preserve all existing **Per-Wave Command Center Sync**, `TicketState.conversationId` persistence, live `agy-matt status` telemetry, and **Canonical CC Progress Card** guarantees while explicitly documenting the opt-in **1-Call Hands-Off Serial Mode** in `skills/implement-spawn/SKILL.md` within the strict `<= 20,000`-byte body budget:
1. **Default Per-Wave CC Sync + Opt-In 1-Call Hands-Off Serial Mode (`skills/implement-spawn/SKILL.md`)**:
   - Keep `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --single-wave --feature <slug>` as the default Command Center (`ANTIGRAVITY_AGENT=1`) invocation so each `SINGLE_WAVE_COMPLETE` wakes Command Center to refresh `update_steps` and render the Canonical CC Progress Card per wave.
   - Explicitly document that operators preferring a single hands-off `BypassSandbox: true` invocation across all serial waves until `DAG_COMPLETE` may opt into `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>` (omitting `--single-wave`), clearly noting the trade-off that Command Center `update_steps` and Canonical CC Progress Card updates then occur once at terminal `DAG_COMPLETE` rather than after each wave.
2. **Strict Size & Contract Token Preservation (`skills/implement-spawn/SKILL.md`)**:
   - Baseline `skills/implement-spawn/SKILL.md` body sits at `19,431` UTF-8 bytes under the exact `test_agy_matt_spawner.py` formula (`parts = text.split("---", 2); len(parts[2].lstrip("\r\n").encode("utf-8"))`), leaving only `~569` bytes of headroom below the hard `20,000`-byte test gate. Implementers MUST tighten/compact redundant prose elsewhere in `skills/implement-spawn/SKILL.md` as needed when adding the hands-off opt-in note so body size remains strictly `<= 20,000` UTF-8 bytes (and `<= 24,000` validator ceiling) while preserving all required contract markers (`Unified In-Process Auto-Watch`, `Per-Wave Command Center Sync`, `Maintenance-Only Fallback`, `Canonical CC Progress Card`, `workspace: "share"`, `Must Not Touch`, `Lazy Verifier Activation`, `@author`, `@verifier`, `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>`, `.agents/plugins/agy-matt/scripts/agy-matt spawn --watch --single-wave --feature <slug>`, zero retired daemon tokens, and zero legacy `--model=flash` defaults).

Physical Testing Seam: `skills/implement-spawn/SKILL.md`

#### Scenario: [CCSYNC-01] Wave 1 and downstream waves persist TicketState.conversationId before stdout/loop handoff and emit deduplicated WAVE_SPAWNED and TICKET_RESOLVED events
- GIVEN a multi-wave feature DAG with Ticket `01` blocking Ticket `02` (`ready-for-agent`) and a stub `agentapi` / `spawn_wave_fn` returning deterministic UUIDs (`conv-wave1`, `conv-wave2`), including a multi-tick quiescence wait after Ticket `01` resolves before Wave 2 spawns
- WHEN Wave 1 spawns Ticket `01` via `spawn_main()` and `run_multi_wave_loop()` observes Ticket `01` resolving across multiple poll ticks and dispatches Wave 2 for Ticket `02` until `DAG_COMPLETE`
- THEN `load_state(feature_dir).tickets["01"].conversationId` MUST equal `conv-wave1` immediately after Wave 1 spawn (persisted on disk BEFORE stdout flush / `run_multi_wave_loop()` entry) and remain preserved after Ticket `01` resolves
- AND `load_state(feature_dir).tickets["02"].conversationId` MUST equal `conv-wave2` immediately after Wave 2 dispatch (persisted BEFORE `[WAVE_SPAWNED]`) and remain preserved after Ticket `02` resolves
- AND `run_multi_wave_loop()` stdout MUST emit `[TICKET_RESOLVED] Ticket 01 | progress=1/2 resolved` strictly ONCE (never duplicated across quiescence poll ticks), followed by `[WAVE_SPAWNED] Wave 2 | Ticket 02 | conv=conv-wave2 | progress=1/2 resolved`, followed by `[TICKET_RESOLVED] Ticket 02 | progress=2/2 resolved` strictly ONCE before `DAG_COMPLETE`, and a subsequent `--single-wave` run where Ticket `01` is already resolved MUST NOT re-emit `[TICKET_RESOLVED]` for Ticket `01`

#### Scenario: [CCSYNC-02] Live agy-matt status exposes inProgress, readyFrontier, and tickets while Command Center runbooks mandate per-wave chaining and Canonical 3-Bullet Progress Card
- GIVEN a feature workspace where Ticket `01` is `resolved`, Ticket `02` is `in-progress` with `conversationId == "11111111-2222-3333-4444-555555555555"`, and Ticket `03` is unblocked `ready-for-agent` (while Ticket `04` is blocked by `02`)
- WHEN `agy-matt status --json --feature <slug>` and plain-text `agy-matt status --feature <slug>` execute, and `skills/implement-spawn/SKILL.md` alongside `skills/to-tickets/references/command-center-routing-and-cockpit.md` are audited
- THEN `agy-matt status --json` MUST exit `0`, preserve all 10 preexisting top-level keys, and return `inProgress == [{"id": "02", "title": ..., "conversationId": "11111111-2222-3333-4444-555555555555"}]` (matching `progress.inProgress`), `readyFrontier == ["03"]`, and `tickets` listing Tickets `01`–`04` in canonical order with `id`, `title`, `status`, and `conversationId`
- AND plain-text `agy-matt status` MUST preserve the 5 preexisting lines and append `Active In-Progress: 02: <display_title> (conversation://11111111-2222-3333-4444-555555555555)` (without duplicating a leading `02:` prefix) and `Ready Frontier: 03`
- AND `skills/implement-spawn/SKILL.md` (`<= 24,000` body bytes, preserving all existing swarm/auto-watch/CLI markers) and `skills/to-tickets/references/command-center-routing-and-cockpit.md` MUST codify Per-Wave CC Chaining (`agy-matt spawn --frontier --auto --single-wave --feature <slug>`), the Always-Live State Rule (`agy-matt status --json --feature <slug>` before reporting), native `update_steps` hydration, and the `- ` bulleted 3-line Canonical CC Progress Card

#### Scenario: [ERR-CCSYNC-01] Malformed conversationId fails fast with StateValidationError, re-claiming preserves StateConflictError, and unclaim_ticket clears stale conversationId
- GIVEN (a) a `state.json` file, an in-memory `FeatureState` passed to `save_state()`, or a `claim_ticket(..., conversation_id=...)` call containing a non-string `conversationId` such as `12345`, `true`, or `["uuid"]`, (b) an already `in-progress` ticket with `conversationId == "active-uuid"` targeted by `claim_ticket(..., conversation_id="hijack-uuid")`, OR (c) an `in-progress` ticket with persisted `conversationId == "dead-tab-uuid"` rolled back via `unclaim_ticket()` (or `agy-matt spawn --unclaim <NN>`)
- WHEN `load_state()`, `save_state()`, `claim_ticket()`, `agy-matt status --feature <slug>`, or `unclaim_ticket()` executes
- THEN case (a) MUST raise `StateValidationError` (CLI exit `2`) without mutating `state.json` on disk
- AND case (b) MUST raise `StateConflictError` without mutating `state.json` or overwriting `"active-uuid"`
- AND case (c) MUST reset `ticket.status` to `"ready-for-agent"`, clear `ticket.claimedBy`, `ticket.claimedAt`, `ticket.stage`, AND set `ticket.conversationId = None` on disk so subsequent `agy-matt status` output never surfaces the dead `conversation://dead-tab-uuid` link

#### Scenario: [EDGE-CCSYNC-01] Backward-compatible loading of legacy v2 state.json preserves format_progress_heartbeat and standalone multi-wave auto-watch
- GIVEN (a) a legacy `schemaVersion: 2` `state.json` whose ticket objects omit `"conversationId"` entirely (or set `"conversationId": "   "` whitespace), (b) a worker activity probe formatted via `format_progress_heartbeat()`, AND (c) standalone `agy-matt spawn --frontier --auto --feature <slug>` (without `--single-wave`) executing against a 2-wave DAG
- WHEN `load_state()`, `format_progress_heartbeat()`, and `spawn_main()` execute
- THEN case (a) MUST load cleanly with `ticket.conversationId is None` (zero validation errors) and serialize `"conversationId": null` on subsequent `save_state()`
- AND case (b) MUST emit the exact unmodified format `[PROGRESS] Ticket <NN> | stage=<stage> | last_tool=<N>s ago | elapsed=<M>m`
- AND case (c) MUST complete both waves unattended in-process to `DAG_COMPLETE` (preserving Track 68 `Unified In-Process Auto-Watch` parity) while `skills/implement-spawn/SKILL.md` retains `Unified In-Process Auto-Watch` and `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>` with zero retired daemon tokens

#### Scenario: [CCOPTIN-01] implement-spawn SKILL.md retains default --single-wave Per-Wave CC Sync and documents opt-in 1-call hands-off serial mode within <= 20,000 body bytes
- GIVEN `skills/implement-spawn/SKILL.md`
- WHEN the Per-Wave Command Center Sync section and UTF-8 body byte length are audited
- THEN `skills/implement-spawn/SKILL.md` MUST retain `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --single-wave --feature <slug>` as the default Command Center invocation
- AND it MUST explicitly document the opt-in 1-call hands-off serial mode (`.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>` omitting `--single-wave`) until `DAG_COMPLETE`, with body size strictly `<= 20,000` UTF-8 bytes

#### Scenario: [ERR-CCOPTIN-01] Runbook updates preserve all mandatory contract markers and zero retired daemon or legacy model-pin references
- GIVEN the updated `skills/implement-spawn/SKILL.md`
- WHEN `./scripts/verify-plugin-integrity.sh` and the CLI/spawner runbook contract assertions execute
- THEN all mandatory tokens (`Unified In-Process Auto-Watch`, `Maintenance-Only Fallback`, `workspace: "share"`, `Lazy Verifier Activation`, `Must Not Touch`, `Canonical CC Progress Card`, `agy-matt status --json --feature <slug>`, `agy-matt spawn --watch --single-wave --feature <slug>`) MUST remain present
- AND zero retired daemon tokens (`detached OS`, `AGY_DETACH_WATCHER`, `watch_for_signals`) or legacy `--model=flash` defaults may appear

#### Scenario: [EDGE-CCOPTIN-01] Hands-off opt-in documentation states the terminal-only sync trade-off without weakening the Always-Live State Rule
- GIVEN an operator opting into 1-call hands-off serial mode (`agy-matt spawn --frontier --auto --feature <slug>`) inside Command Center
- WHEN auditing the opt-in note alongside the Always-Live State Rule in `skills/implement-spawn/SKILL.md`
- THEN the documentation MUST explicitly state that `update_steps` / Canonical CC Progress Card synchronization happens upon terminal `DAG_COMPLETE` wakeup rather than per wave
- AND the Always-Live State Rule MUST continue requiring `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>` before rendering any progress status

### Requirement: DAG-Aware Native Swarm Playbook and Worktree-Commit-Then-Land Contract
The ticketing and implementation subsystem MUST provide a focused operational playbook (`skills/to-tickets/references/swarm-dag-playbook.md`) without creating a 28th skill (preserving the `27`-skill inventory, avoiding slash-command collision with Antigravity's built-in `/swarm`, and keeping `skills/to-tickets/SKILL.md` within progressive disclosure ceilings and the `24,000`-byte body cap):
1. **Reference Navigation & Link Integrity**: `skills/to-tickets/references/swarm-dag-playbook.md` MUST include a verified Markdown backlink to `../SKILL.md`, cross-reference `../../ask-matt/SKILL.md`, avoid heading anchor collisions with `skills/to-tickets/SKILL.md` and `skills/to-tickets/references/command-center-routing-and-cockpit.md` under `FrontmatterValidator.validate_skill_reference_navigation()`, and pass `LinkIntegrityValidator.validate_all()`.
2. **Wave-by-Wave Coordinator Protocol with Work-Type Dynamic Model Tiering**: Inside native `/swarm`, the Swarm Coordinator MUST proactively call `swarm{action: "models"}` once at Wave 1 startup to resolve live **`{Neon, Hydrogen}`** identifiers (explicitly excluding `Carbon`, `Sonnet`, and `Opus`, with zero hardcoded versioned vendor slugs, falling back to `inherit` if `Hydrogen` is unavailable), query `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>`, verify `[SEAM-MUTEX-01]` across candidate tickets (holding any overlapping-seam ticket for a subsequent wave), execute `.agents/plugins/agy-matt/scripts/agy-matt claim <NN> --feature <slug>` per non-overlapping candidate, resolve each worker's tier via the deterministic precedence chain (`Explicit Operator Override` > `Coordinator High-Risk Floor` > `Ticket **Model Tier:** Hint` > `Default fast`), log resolved tier assignments on the swarm board (without mutating `state.json`), and spawn parallel `@author` workers via `swarm{action: "add", name: "ticket-<NN>", workspace: "share", ...}` (`model: "<resolved-hydrogen>"` for standard leaf tickets; `Neon` / `inherit` for High-Risk tickets and Lazy `@verifier`) with explicit `Owns` (`**Seam:**`) and `Must Not Touch` boundaries. On a single non-trivial reasoning/typing/architectural verification failure by a `Hydrogen` `@author`, the Coordinator escalates in-place strictly to `Neon` via `swarm{action: "model", name: "ticket-<NN>", model: "<resolved-neon>"}` (without `swarm{action: "kill"}` and bounded by the 2-failure Attack-the-Premise circuit breaker). Each `@author` worker executes strict Red-Green-Refactor TDD, polyglot static checks (`[POLY-01]`, `[TYPE-01]`), writes its Skeptical Reporting summary to `.scratch/<slug>/stage1-<NN>.md` inside its worktree (`.scratch/` is gitignored), and posts its completion message on the swarm board reporting its worktree branch, commit SHA, modified files, retry cycle count, 3-Tier Verification status (`Deep Verification` / `Shallow Verification` / `Unverified`), and worktree `stage1-<NN>.md` path.
3. **Worktree-Commit-Then-Land Contract (`[PRUNE-01]` Boundary Clarification)**: `agents/spec-implementer.md` and `skills/to-tickets/references/swarm-dag-playbook.md` MUST explicitly distinguish shared-branch `/implement` from isolated worktree `/swarm`:
   - Under `/implement` (`Workspace: "inherit"` on `feat/<feature-slug>`), `[PRUNE-01]` continues to bar intermediate `git commit` commands from `spec-implementer`.
   - Under DAG-Aware Native `/swarm` (`workspace: "share"`), each `@author` worker MUST commit its verified TDD source/test changes atomically on its isolated worktree branch (`ticket/<NN>-<slug>`) and write `.scratch/<slug>/stage1-<NN>.md` + post its board completion summary while remaining strictly barred by `[GATE-01]` from running `.agents/plugins/agy-matt/scripts/agy-matt resolve` or modifying `.scratch/<slug>/issues/*.md` `Status:`.
   - The Swarm Coordinator MUST inspect the worker board summary (and `<worktree>/.scratch/<slug>/stage1-<NN>.md` prior to worktree deletion if needed), merge (`git merge --no-ff` or fast-forward) or `git cherry-pick` each worker branch sequentially onto `feat/<feature-slug>`, execute the physical Double-Verification Gate on integrated `HEAD`, capture the landed commit SHA (`git rev-parse HEAD` on `feat/<feature-slug>`), execute `.agents/plugins/agy-matt/scripts/agy-matt resolve <NN> <commit-sha> --feature <slug>`, and ONLY AFTER landing and resolution succeed call `swarm{action: "kill", name: "ticket-<NN>"}`.
4. **Multi-Wave Auto-Chaining, Strict CC Hub Report-Back & Risk-Gated Lazy `@verifier` Fast Path**: Within one fresh-tab `/swarm` session (never inside the Command Center tab), the Coordinator MUST automatically re-query `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>` after each landed wave, kill landed workers per wave to keep the board and context lean, and chain Wave 1 through Wave N until `DAG_COMPLETE` (observing an advisory soft cap of `<= 8` tickets—emitting an advisory notice recommending `/implement-spawn` fallback or wave-batched swarms when total DAG size exceeds `8`, without hard-aborting). Upon `DAG_COMPLETE` (with `state.json` and `task-graph.md` synchronized via `agy-matt resolve`), the Coordinator MUST emit a concise completion summary (`N/N` resolved, landed commits, model-tier summary) and direct the operator back to the **Command Center (CC) tab** so CC queries live `agy-matt status --json --feature <slug>` and owns Stage III routing (`/code-review --fix` -> Security Gate -> `/pr`), **strictly prohibiting emitting `/code-review --fix` or any downstream starter prompt block inside the `/swarm` tab** (ADR 0044 Command Center Prompt Exclusivity). **Lazy Verifier Activation** remains enforced (forbidding Turn 1 `swarm{action: "add"}` for `@verifier`; scaling 1 `@verifier` per 2–4 `@author` workers; always spawning Lazy `@verifier` on the Strong / Reasoning tier `Neon` / `inherit`): clean 2-ticket leaf waves (`<= 1` retry cycle per worker, `0` schema migrations/mutations, `0` Domain A/B attack-surface edits, and `100%` Deep Verification reported in `stage1-<NN>.md` and the board completion summary) MAY use the Coordinator **Fast Path** directly to the physical Double-Verification Gate on integrated `HEAD`, whereas waves with `>= 3` parallel `@author` workers or any risky slice (schema mutations/migrations, Domain A/B attack-surface edits, retries `>= 2`, or `Unverified` warnings in `stage1-<NN>.md` / board summary) MUST trigger Strong-tier Lazy `@verifier`.

**Seam**: `skills/to-tickets/references/swarm-dag-playbook.md`, `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, `agents/spec-implementer.md`, `scripts/agy_matt/cli.py#main`, `scripts/internal/verify_integrity.py#FrontmatterValidator.validate_skill_reference_navigation`, `scripts/internal/verify_integrity.py#LinkIntegrityValidator.validate_all`

#### Scenario: [SWARM-DAG-01] Playbook establishes dynamic-tiered wave protocol without adding a 28th skill or breaking reference navigation
- GIVEN `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/to-tickets/references/swarm-dag-playbook.md`
- WHEN `./scripts/verify-plugin-integrity.sh` (`FrontmatterValidator.validate_skill()`, `LinkIntegrityValidator.validate_all()`) and `FrontmatterValidator.validate_skill_reference_navigation(Path("skills/to-tickets/SKILL.md"))` execute
- THEN `skills/` MUST remain strictly at `27` skills (zero 28th `/swarm-dag` skill and zero collision with built-in `/swarm`)
- AND `skills/to-tickets/references/swarm-dag-playbook.md` MUST stay under `24,000` bytes, contain valid backlinks to `../SKILL.md` and `../../ask-matt/SKILL.md`, zero heading anchor collisions, and document proactive Wave-1 `swarm{action: "models"}` discovery (`{Neon, Hydrogen}` allowlist, excluding `Carbon`/`Sonnet`/`Opus`), 2-tier routing, in-place `swarm{action: "model"}` escalation, board tier logging, and the full wave loop (`agy-matt status --json --feature <slug>` -> `agy-matt claim` -> `swarm{action: "add", name: "ticket-<NN>", workspace: "share"}` -> landing -> `agy-matt resolve` -> `kill` -> next wave)

#### Scenario: [SWARM-LAND-01] Worktree-Commit-Then-Land Contract separates inherit [PRUNE-01] from share worktree commits and Coordinator resolve
- GIVEN `agents/spec-implementer.md` and `skills/to-tickets/references/swarm-dag-playbook.md` governing an active `/swarm` wave (`workspace: "share"`) vs single-ticket `/implement` (`Workspace: "inherit"`)
- WHEN an `@author` worker completes Red-Green-Refactor TDD on its isolated `workspace: "share"` branch and hands off to the Swarm Coordinator
- THEN `agents/spec-implementer.md` MUST preserve `[PRUNE-01]` (no intermediate `git commit`) strictly for `Workspace: "inherit"` under `/implement`, while requiring `workspace: "share"` `@author` workers to commit verified TDD source/test changes atomically on their isolated worktree branch, write `.scratch/<slug>/stage1-<NN>.md`, and post the branch, commit SHA, retry count, and 3-Tier Verification status on the swarm board without calling `agy-matt resolve` (`[GATE-01]`)
- AND the Swarm Coordinator MUST sequentially merge or cherry-pick the worker branch onto `feat/<feature-slug>`, pass the physical Double-Verification Gate on `HEAD`, run `.agents/plugins/agy-matt/scripts/agy-matt resolve <NN> <commit-sha> --feature <slug>` using the landed commit SHA on `feat/<feature-slug>`, and only then call `swarm{action: "kill", name: "ticket-<NN>"}`

#### Scenario: [SWARM-WAVE-01] Multi-wave auto-chaining completes Wave 1..N within soft cap and clears clean 2-ticket leaf waves via Fast Path
- GIVEN a multi-wave feature DAG of `<= 8` tickets where Wave 1 consists of 2 clean orthogonal leaf tickets (`<= 1` retry each, `0` schema/attack-surface edits, `100%` Deep Verification in `stage1-<NN>.md`)
- WHEN the Swarm Coordinator lands Wave 1 onto `feat/<feature-slug>`, passes physical Double-Verification on `HEAD`, executes `agy-matt resolve` per ticket, and kills Wave 1 workers
- THEN the Coordinator MAY bypass spawning a separate `@verifier` for that clean 2-ticket leaf wave, automatically re-query `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>`, and chain Wave 2 through Wave N inside the same `/swarm` session without pausing for manual operator report-back
- AND upon reaching `DAG_COMPLETE`, the fresh-tab Coordinator MUST conclude with a concise completion summary confirming `state.json` and `task-graph.md` synchronization and directing the operator back to the **Command Center (CC) tab** (strictly prohibiting emitting `/code-review --fix` or any downstream starter prompt block inside the `/swarm` tab)

#### Scenario: [ERR-SWARM-DAG-01] Merge conflict during Coordinator landing aborts cleanly without clobbering orthogonal siblings
- GIVEN two completed `workspace: "share"` `@author` branches (`ticket-01` and `ticket-02`) where `ticket-01` lands cleanly onto `feat/<feature-slug>` but merging `ticket-02` hits a Git merge conflict
- WHEN the Swarm Coordinator attempts to merge `ticket-02` onto `feat/<feature-slug>`
- THEN `skills/to-tickets/references/swarm-dag-playbook.md` MUST require executing `git merge --abort` immediately so `feat/<feature-slug>` preserves `ticket-01`'s landed state cleanly without calling `agy-matt resolve` or `swarm{action: "kill"}` on `ticket-02`
- AND the Coordinator MUST resolve the conflict in `ticket-02`'s isolated worktree (or via targeted conflict resolution) and re-pass Double-Verification before landing and resolving `ticket-02`

#### Scenario: [ERR-SWARM-DAG-02] Two-failure Attack-the-Premise circuit breaker and premature worktree kill prohibition
- GIVEN an `@author` worker failing `>= 2` consecutive verification/fix cycles on `ticket-03`, OR a Coordinator about to call `swarm{action: "kill", name: "ticket-03"}` prior to `git merge` and `agy-matt resolve`
- WHEN the Coordinator evaluates worker recovery and worktree cleanup rules in `skills/to-tickets/references/swarm-dag-playbook.md`
- THEN after 2 failed cycles the playbook MUST trip the Attack-the-Premise circuit breaker—halting blind retries, unclaiming via `.agents/plugins/agy-matt/scripts/agy-matt claim 03 --unclaim --feature <slug>`, and escalating cleanly to the operator without corrupting `state.json`
- AND the playbook MUST strictly forbid calling `swarm{action: "kill"}` before the worker's commits have landed on `feat/<feature-slug>` and `agy-matt resolve` has exited `0` (preventing irreversible worktree deletion)

#### Scenario: [EDGE-SWARM-DAG-01] Risky 2-ticket wave or >= 3 parallel worker wave disables Fast Path and mandates Lazy @verifier
- GIVEN a `/swarm` wave containing either (a) `>= 3` parallel `@author` workers, OR (b) 2 `@author` workers where at least one worker modified schema/migrations or Domain A/B attack surfaces, exceeded `>= 2` retry cycles, or recorded `Unverified` warnings in `.scratch/<slug>/stage1-<NN>.md`
- WHEN all `@author` workers commit to their `workspace: "share"` branches and post completion on the swarm board
- THEN Turn 1 MUST NOT have spawned `@verifier` (preserving Lazy Verifier Activation)
- AND the Coordinator Fast Path MUST be disabled, mandating Lazy `@verifier` spawn (1 `@verifier` per 2–4 `@author` workers) to inspect the risky branches before Coordinator landing and `agy-matt resolve`

#### Scenario: [EDGE-SWARM-DAG-02] Seam-mutex overlap serialization and > 8 ticket advisory soft-cap fallback
- GIVEN an unblocked `readyFrontier` containing two tickets declaring an identical file in `**Seam:**` (`[SEAM-MUTEX-01]`) OR a feature DAG exceeding the `8`-ticket advisory soft cap
- WHEN the Swarm Coordinator prepares the next wave in `skills/to-tickets/references/swarm-dag-playbook.md`
- THEN the Coordinator MUST hold the overlapping-seam sibling out of the concurrent `workspace: "share"` wave (claiming and spawning only orthogonal seams)
- AND when total DAG tickets exceed `8`, the playbook MUST emit an advisory notice recommending `/implement-spawn --feature <slug> --frontier --auto` or wave-batched `/swarm` sessions without hard-aborting execution

#### Scenario: [ERR-SWARM-DAG-03] Playbook prohibits hardcoded vendor model IDs, excluded model families, and kill-on-escalation
- GIVEN `skills/to-tickets/references/swarm-dag-playbook.md` audited against ADR 0066 model-policy and recovery constraints
- WHEN the integrity and unit test suite inspects `skills/to-tickets/references/swarm-dag-playbook.md`
- THEN the playbook MUST contain zero hardcoded versioned vendor slugs (`gemini-2`, `gemini-3`, `gemini-4`, `claude-3`, `claude-4`, `gpt-4`, `gpt-5`, `Model: "pro"`, `--model=flash`)
- AND the playbook MUST explicitly prohibit auto-selecting `Carbon`, `Sonnet`, or `Opus`, prohibit invoking `swarm{action: "kill"}` to perform a model upgrade, and prohibit emitting `/code-review --fix` or downstream starter prompts inside the `/swarm` tab upon `DAG_COMPLETE`

#### Scenario: [EDGE-SWARM-DAG-03] Lazy verifier always runs on Strong tier even when wave authors ran on Fast tier
- GIVEN a `/swarm` wave of `>= 3` orthogonal leaf `@author` workers spawned on the Fast / Executor tier (`Hydrogen`) that complete and post board summaries
- WHEN the Swarm Coordinator triggers **Lazy `@verifier`** after Turn-1 `@author` completion
- THEN Turn 1 MUST NOT have spawned `@verifier`
- AND the spawned Lazy `@verifier` MUST execute strictly on the Strong / Reasoning tier (`Neon` / `inherit`) rather than `Hydrogen` or any excluded model family

### Requirement: Antigravity Model Mode Guidance and Multi-Phase Swarm Fit Matrix
The master flow router (`skills/ask-matt/SKILL.md`) MUST centralize concise **Antigravity Model Mode Guidance** and a **Multi-Phase `/swarm` Fit Matrix** (cross-referenced from `skills/to-tickets/references/command-center-routing-and-cockpit.md` and `skills/to-tickets/references/swarm-dag-playbook.md`) while preserving zero-bloat structural invariants under ADR 0059:
1. **Zero Rule Bloat & Inherit-First Agent Preservation**: Adding or refining this guidance MUST add zero bytes to `rules/AGENTS.md` (preserving its `<= 7,000`-byte cap enforced by `ManifestValidator.validate_rule_size_limit()`), MUST keep all 8 `agents/*.md` manifests strictly at `model: inherit` (verified by `FrontmatterValidator.validate_agent()` with zero hardcoded vendor or `pro`/`flash` pins), MUST rely strictly on existing structural/link/routing validators (`scripts/internal/verify_integrity.py` and `scripts/internal/verify_routing.py`) with zero brittle prose-regex validators, and MUST preserve `verify_routing.py` accuracy at `>= 95%` with `0` description collisions.
2. **Empirically Verified Model Mode Contrast & Work-Type Dynamic Model Tiering**: `skills/ask-matt/SKILL.md` Section 6 MUST explicitly contrast:
   - **Antigravity Orchestrator Mode** (Planner + Executor dual-model conversation setting, where `model: inherit` subagents invoked during execution turns inherit the Executor model without double orchestration): Recommended for single-session execution phases (`/implement`, `/implement --direct`, `/lite`, `/diagnosing-bugs`).
   - **Single Strong Model + Work-Type Dynamic Model Tiering** (`Neon` Coordinator + dynamic `{Neon, Hydrogen}` workers): Recommended for `/swarm` Coordinator sessions (avoiding redundant Plan-Execute handoffs on every board message because worker tiering is handled dynamically by `swarm-dag-playbook.md`) and pure reasoning/review phases (`/grill-with-docs`, `/to-spec`, `/to-tickets`, `/code-review`, `/security-audit`).
   - **Strict `{Neon, Hydrogen}` Allowlist & In-Place Escalation**: `/swarm` Coordinators proactively query `swarm{action: "models"}` once at Wave 1 strictly within `{Neon, Hydrogen}` (explicitly excluding `Carbon`, `Sonnet`, and `Opus`), routing standard vertical leaf `@author` tickets to Fast (`Hydrogen`, with graceful `inherit` fallback if unavailable), keeping High-Risk `@author` tickets and Lazy `@verifier` on Strong (`Neon` / `inherit`), and escalating struggling `Hydrogen` workers in-place to `Neon` via `swarm{action: "model"}` without hardcoded versioned vendor slugs anywhere in `skills/` or `agents/*.md`.
3. **Multi-Phase `/swarm` Fit Matrix**: `skills/ask-matt/SKILL.md` MUST classify phase suitability clearly:
   - **High-Value `/swarm` Fits**: Parallel multi-ticket implementation waves (`>= 2` orthogonal tickets), large cross-domain review + security + fix sweeps, 3-variant UI `/prototype` exploration, parallel `/diagnosing-bugs` hypothesis falsification, and large-repo `/improve-codebase-architecture` module deepening.
   - **Avoid `/swarm` (Prefer Single-Session)**: Sequential conversational/reasoning phases (`/grill-with-docs`, `/to-spec`, `/to-tickets`), single-ticket `/implement`, scoped 1–3 file `/lite`, and `/pr` final reconciliation.

**Seam**: `skills/ask-matt/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, `skills/to-tickets/references/swarm-dag-playbook.md`, `rules/AGENTS.md`, `agents/spec-implementer.md`, `scripts/internal/verify_integrity.py#FrontmatterValidator.validate_agent`, `scripts/internal/verify_integrity.py#ManifestValidator.validate_rule_size_limit`, `scripts/internal/verify_routing.py#run_routing_evaluation`

#### Scenario: [MODEL-GUIDE-01] ask-matt Section 6 contrasts Orchestrator Mode against Single Strong Model plus Neon-Hydrogen Dynamic Model Tiering
- GIVEN `skills/ask-matt/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/to-tickets/references/swarm-dag-playbook.md`
- WHEN an operator consults `/ask-matt` or the Command Center / Swarm references for model mode selection or `/swarm` suitability
- THEN `skills/ask-matt/SKILL.md` MUST explicitly contrast **Antigravity Orchestrator Mode** (`/implement`, `/implement --direct`, `/lite`, `/diagnosing-bugs`) against **Single Strong Model + Work-Type Dynamic Model Tiering** (`/swarm` Coordinator on `Neon` + proactive Wave-1 `swarm{action: "models"}` strictly within `{Neon, Hydrogen}`, explicitly excluding `Carbon`, `Sonnet`, and `Opus`, with `Hydrogen` leaf workers, `Neon` / `inherit` High-Risk `@author` + Lazy `@verifier`, and in-place `swarm{action: "model"}` escalation), plus Single Strong Model for pure reasoning/review phases (`/grill-with-docs`, `/to-spec`, `/to-tickets`, `/code-review`, `/security-audit`) and the **Multi-Phase `/swarm` Fit Matrix**
- AND `skills/to-tickets/references/command-center-routing-and-cockpit.md` and `skills/to-tickets/references/swarm-dag-playbook.md` MUST cross-reference `skills/ask-matt/SKILL.md` cleanly with valid Markdown links verified by `LinkIntegrityValidator.validate_all()`

#### Scenario: [MODEL-GUIDE-02] Zero rule bloat, inherit-first agents, and zero brittle prose-regex validators preserved
- GIVEN `rules/AGENTS.md`, all 8 `agents/*.md` manifests, `scripts/internal/verify_integrity.py`, and `scripts/internal/verify_routing.py`
- WHEN `./scripts/verify-plugin-integrity.sh --run-tests` executes after updating Model Mode Guidance
- THEN `rules/AGENTS.md` MUST remain unmutated at its baseline byte budget (`<= 7,000` bytes via `ManifestValidator.validate_rule_size_limit()`), all 8 `agents/*.md` manifests MUST remain strictly at `model: inherit`, `verify_integrity.py` MUST contain zero new prose-regex validators targeting model-mode prose, and `verify_routing.py` MUST pass with `>= 95%` accuracy and `0` collisions

#### Scenario: [ERR-MODEL-GUIDE-01] Structural validators reject hardcoded model pins in agents or rule size-budget overflow
- GIVEN a modified `agents/spec-implementer.md` pinning a non-`inherit` model OR a modified `rules/AGENTS.md` exceeding `7,000` bytes
- WHEN `FrontmatterValidator.validate_agent()` and `ManifestValidator.validate_rule_size_limit()` execute
- THEN validation MUST fail with exit code `1` emitting `AGENT_MODEL_POLICY_VIOLATION` or `RULE_SIZE_LIMIT_EXCEEDED` without relaxing structural gates

#### Scenario: [EDGE-MODEL-GUIDE-01] Proactive Wave-1 swarm models discovery uses zero hardcoded vendor IDs and falls back cleanly to inherit
- GIVEN all modified skill/reference docs (`skills/ask-matt/SKILL.md`, `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/swarm-dag-playbook.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, `skills/ask-matt/references/STARTER-PROMPTS.md`, `skills/implement-spawn/SKILL.md`) and all 8 `agents/*.md` manifests
- WHEN static verification scans for forbidden hardcoded model identifiers and checks fallback behavior when `Hydrogen` is absent from `swarm{action: "models"}`
- THEN zero forbidden hardcoded versioned vendor slugs (`gemini-2`, `gemini-3`, `gemini-4`, `claude-3`, `claude-4`, `gpt-4`, `gpt-5`, `Model: "pro"`, `--model=flash`) may appear across any targeted skill, reference, or agent manifest
- AND `swarm{action: "models"}` MUST be queried proactively at Wave 1 strictly within `{Neon, Hydrogen}` with safe fallback to `inherit` (omitting `model`) whenever `Hydrogen` is unavailable, while preserving explicit operator overrides at highest precedence

#### Scenario: [ERR-MODEL-GUIDE-02] Guidance audit rejects Orchestrator recommendation for swarm, excluded family auto-selection, or rules bloat
- GIVEN `skills/ask-matt/SKILL.md`, `skills/to-tickets/references/swarm-dag-playbook.md`, and `rules/AGENTS.md`
- WHEN `./scripts/verify-plugin-integrity.sh --run-tests` and `scripts/internal/verify_routing.py` audit the guidance and structural invariants
- THEN `rules/AGENTS.md` MUST remain strictly unmutated within its `<= 7,000`-byte cap (`ManifestValidator.validate_rule_size_limit()`), `skills/ask-matt/SKILL.md` MUST stay `<= 24,000` bytes with `>= 95%` routing accuracy and `0` description collisions, and neither `ask-matt` nor `swarm-dag-playbook.md` may recommend Antigravity Orchestrator Mode for `/swarm` Coordinators or allow auto-selecting `Carbon`, `Sonnet`, or `Opus`

### Requirement: Work-Type Dynamic Model Tiering and In-Place Worker Escalation for Native Swarm
The DAG-Aware Native Swarm operational protocol (`skills/to-tickets/references/swarm-dag-playbook.md`), master model-mode reference (`skills/ask-matt/SKILL.md`), and worker/state/integrity contracts (`agents/spec-implementer.md`, `scripts/agy_matt/state.py`, `scripts/internal/verify_integrity.py`) MUST enforce **Work-Type Dynamic Model Tiering**, **In-Place Worker Escalation**, deterministic **High-Risk Floor** precedence, and swarm board observability strictly within the `{Neon, Hydrogen}` model-family allowlist:
1. **Proactive Wave-1 Discovery & Strict `{Neon, Hydrogen}` Allowlist**:
   - At Wave 1 startup of a DAG-Aware Native `/swarm` session, the Coordinator MUST invoke `swarm{action: "models"}` once to discover live model identifiers in the operator's plan and map them strictly within the two-family allowlist **`{Neon, Hydrogen}`**:
     - **Allowed Swarm Model Families**: **`Neon`** (Strong / Reasoning Tier) and **`Hydrogen`** (Fast / Executor Tier) ONLY.
     - **Excluded Swarm Model Families (Never Auto-Select)**: **`Carbon`**, **`Sonnet`**, and **`Opus`** (and any other non-Neon / non-Hydrogen model families) MUST NEVER be auto-selected by the Swarm Coordinator for `@author` or `@verifier` workers, even when listed in `swarm{action: "models"}`.
     - **Strong / Reasoning Tier Resolution**: Resolves to the live **`Neon`** entry from `swarm{action: "models"}` (or Coordinator `inherit` by omitting `model` when the Coordinator already runs `Neon`).
     - **Fast / Executor Tier Resolution**: Resolves to the live **`Hydrogen`** entry from `swarm{action: "models"}`. If `swarm{action: "models"}` fails, returns an empty catalog, omits `Hydrogen`, or exposes only excluded model families (`Carbon`, `Sonnet`, `Opus`), the Coordinator MUST fall back gracefully to `inherit` (omitting `model` in `swarm{action: "add"}`), log the fallback on the swarm board (e.g., `models discovery fallback -> inherit`), and MUST NEVER substitute `Carbon`, `Sonnet`, or `Opus`.
   - Zero hardcoded versioned vendor model slugs (`gemini-2`, `gemini-3`, `gemini-4`, `claude-3`, `claude-4`, `gpt-4`, `gpt-5`, `Model: "pro"`, `--model=flash`) may appear in `skills/` or `agents/*.md`. All 8 bundled `agents/*.md` manifests MUST remain strictly at `model: inherit` (enforced by `FrontmatterValidator.validate_agent()`).
2. **Two-Tier Work-Type Routing Matrix (`Hydrogen` vs `Neon`)**:
   - **Fast / Executor Tier (`Hydrogen`)** (`swarm{action: "add", name: "ticket-<NN>", workspace: "share", model: "<resolved-hydrogen>", ...}`): Standard/routine `@author` vertical leaf tickets with clear Given/When/Then acceptance criteria, isolated single-file seams, CRUD/UI/CLI/test work, focused local refactors, docs/config updates, and `[PRUNE]`/`[SUBTRACT]` cleanup tickets.
   - **Strong / Reasoning Tier (`Neon` / `inherit`)** (`swarm{action: "add", ...}` omitting `model` when Coordinator runs `Neon`, or `model: "<resolved-neon>"`): The **Swarm Coordinator** session itself (Single Strong Model: `Neon`), High-Risk/Complex `@author` tickets (Foundation-First `Ticket 01` DB schemas/migrations/auth boundaries, tickets touching Domain A/B attack surfaces such as `auth`, `middleware`, `api`/`routes`, `scripts/*.py` with `subprocess`/`sqlite3`/`tempfile`, or `hooks.json`, and complex concurrency/state-machine/algorithmic core seams), and **Lazy `@verifier`** workers.
3. **Deterministic Routing Precedence & High-Risk Floor**:
   - Worker tier selection MUST follow strict deterministic precedence:
     `Explicit Operator Override` > `Coordinator High-Risk Floor (Domain A/B attack surfaces or Foundation-First schema/migrations auto-elevate to strong)` > `Ticket **Model Tier:** Hint` > `Default fast (standard leaf @author)`.
4. **In-Place Worker Escalation (`swarm{action: "model"}` — `Hydrogen` -> `Neon` Only)**:
   - When a Fast-tier (`Hydrogen`) `@author` worker fails its first verification cycle due to non-trivial reasoning, typing, or architectural complexity (distinct from a trivial syntax/lint typo), the Coordinator MUST upgrade that worker in-place strictly to **`Neon`** via `swarm{action: "model", name: "ticket-<NN>", model: "<resolved-neon>"}` for retry cycle 2—preserving the worker's conversation history and isolated `workspace: "share"` worktree without calling `swarm{action: "kill"}` and without ever escalating to `Carbon`, `Sonnet`, or `Opus`.
   - If `Neon` is unavailable in `swarm{action: "models"}` (including when Wave-1 `swarm{action: "models"}` failed, returned empty, or exposed only excluded families), the Coordinator MUST stay safely on the worker's current tier rather than selecting an excluded model family or calling `swarm{action: "kill"}`.
   - Escalated workers remain strictly bounded by the two-failure **Attack-the-Premise** circuit breaker (halting after 2 consecutive verification failures, running `.agents/plugins/agy-matt/scripts/agy-matt claim <NN> --unclaim --feature <slug>`, preserving the unlanded worktree without `swarm{action: "kill"}`, and escalating to the operator).
5. **Swarm Board Tier Observability (Zero `state.json` Mutation)**:
   - During every wave dispatch and upon every in-place escalation, the Coordinator MUST log resolved worker model tier assignments directly on the swarm board (e.g., `ticket-01 -> strong (Neon / inherit)`, `ticket-02 -> fast (Hydrogen)`, `ticket-02 escalated fast (Hydrogen) -> strong (Neon)`) without modifying `.scratch/<slug>/state.json` schema (`SCHEMA_VERSION == 2`).

**Seam**: `skills/to-tickets/references/swarm-dag-playbook.md`, `skills/ask-matt/SKILL.md`, `agents/spec-implementer.md`, `scripts/agy_matt/state.py#load_state`, `scripts/internal/verify_integrity.py#FrontmatterValidator.validate_agent`, `scripts/internal/verify_integrity.py#FrontmatterValidator.validate_skill_reference_navigation`

#### Scenario: [TIER-DISC-01] Wave-1 proactive swarm models discovery maps Neon and Hydrogen allowlist and logs board assignments
- GIVEN a DAG-Aware Native `/swarm` session starting Wave 1 on `feat/<feature-slug>` where `swarm{action: "models"}` returns live `Neon`, `Hydrogen`, `Carbon`, `Sonnet`, and `Opus` entries
- WHEN the Swarm Coordinator executes Wave-1 pre-dispatch discovery under `skills/to-tickets/references/swarm-dag-playbook.md`
- THEN the Coordinator MUST invoke `swarm{action: "models"}` once at Wave 1 startup to resolve live `Neon` (Strong tier) and `Hydrogen` (Fast tier) identifiers strictly from the `{Neon, Hydrogen}` allowlist with zero hardcoded versioned vendor slugs in `skills/` or `agents/*.md`
- AND the Coordinator MUST log each worker's resolved tier assignment directly on the swarm board (e.g., `ticket-01 -> strong (Neon / inherit)`, `ticket-02 -> fast (Hydrogen)`) without mutating `.scratch/<slug>/state.json` schema (`SCHEMA_VERSION == 2`)

#### Scenario: [TIER-ROUTE-01] Two-tier Work-Type Routing Matrix assigns standard leaf authors to Hydrogen and high-risk authors plus Lazy verifier to Neon
- GIVEN an orthogonal `/swarm` wave containing a Foundation-First schema/auth ticket (`ticket-01`), two routine vertical leaf tickets (`ticket-02` CRUD/CLI slice, `ticket-03` `[PRUNE]` cleanup), and a triggered **Lazy `@verifier`**
- WHEN the Swarm Coordinator spawns `@author` workers and later spawns Lazy `@verifier` after `@author` completion
- THEN `ticket-02` and `ticket-03` MUST be spawned on the Fast / Executor tier (`Hydrogen`, passing `model: "<resolved-hydrogen>"` in `swarm{action: "add"}`), while `ticket-01` and Lazy `@verifier` MUST be spawned on the Strong / Reasoning tier (`Neon` / `inherit`)
- AND all 8 bundled `agents/*.md` manifests MUST remain strictly at `model: inherit` as verified by `FrontmatterValidator.validate_agent()`

#### Scenario: [TIER-ESC-01] In-place escalation upgrades failing Hydrogen author to Neon via swarm model without kill
- GIVEN a Fast-tier (`Hydrogen`) `@author` worker `ticket-02` on `workspace: "share"` that fails its first verification cycle due to non-trivial reasoning, type-system, or architectural complexity
- WHEN the Swarm Coordinator evaluates retry cycle 2 recovery under `skills/to-tickets/references/swarm-dag-playbook.md`
- THEN the Coordinator MUST escalate `ticket-02` in-place strictly to `Neon` via `swarm{action: "model", name: "ticket-02", model: "<resolved-neon>"}` without calling `swarm{action: "kill"}`, preserving the worker's conversation history and isolated worktree branch
- AND the Coordinator MUST post an escalation observability line on the swarm board (e.g., `ticket-02 escalated fast (Hydrogen) -> strong (Neon)`) without modifying `.scratch/<slug>/state.json`

#### Scenario: [ERR-TIER-EXCL-01] Excluded model families are never auto-selected and missing, empty, or failed swarm models discovery degrades safely
- GIVEN a `swarm{action: "models"}` call that (a) exposes `Carbon`, `Sonnet`, and `Opus` with no `Hydrogen` entry (or ONLY excluded families), (b) fails with an error or returns an empty catalog during Wave-1 dispatch, OR (c) lacks a `Neon` entry (or failed/returned empty) during an in-place escalation attempt
- WHEN the Swarm Coordinator resolves Fast-tier worker assignment at Wave 1 or Strong-tier escalation on retry cycle 2
- THEN the Coordinator MUST NEVER auto-select `Carbon`, `Sonnet`, or `Opus` (or any non-`{Neon, Hydrogen}` model family) for any `@author` or `@verifier` worker
- AND in cases (a) and (b) at Wave 1 the Coordinator MUST fall back gracefully to `inherit` (omitting `model` in `swarm{action: "add"}`) and log the fallback on the swarm board without mutating `.scratch/<slug>/state.json`, and in case (c) during escalation the Coordinator MUST remain safely on the worker's current tier without calling `swarm{action: "kill"}`

#### Scenario: [ERR-TIER-FLOOR-01] High-Risk Floor overrides mistaken fast hint on attack-surface or schema tickets while honoring explicit operator override
- GIVEN (a) a ticket touching a Domain A/B attack surface (`auth`, `middleware`, `api`/`routes`, `scripts/*.py` with `subprocess`/`sqlite3`/`tempfile`, or `hooks.json`) or Foundation-First schema/migrations erroneously annotated with `**Model Tier:** fast` and no operator override, versus (b) a ticket with an explicit operator override in the `/swarm` prompt
- WHEN the Swarm Coordinator evaluates the deterministic routing precedence chain
- THEN in case (a) the **Coordinator High-Risk Floor** MUST override the mistaken `**Model Tier:** fast` hint and elevate the `@author` worker to `strong` (`Neon` / `inherit`)
- AND in case (b) the **Explicit Operator Override** MUST take highest precedence above the High-Risk Floor, ticket hint, and default `fast` rule

#### Scenario: [EDGE-TIER-BREAKER-01] Trivial lint failure avoids escalation and second failure post-escalation trips Attack-the-Premise circuit breaker
- GIVEN a Fast-tier (`Hydrogen`) `@author` worker experiencing (a) a trivial syntax/lint/import typo on retry cycle 1, OR (b) a second consecutive verification failure on retry cycle 2 after already escalating `Hydrogen` -> `Neon` via `swarm{action: "model"}`
- WHEN the Swarm Coordinator applies escalation eligibility and the two-failure Attack-the-Premise circuit breaker
- THEN in case (a) the worker MUST remain on `Hydrogen` without unnecessary escalation to `Neon`
- AND in case (b) the Coordinator MUST trip the Attack-the-Premise circuit breaker—halting further retries, running `.agents/plugins/agy-matt/scripts/agy-matt claim <NN> --unclaim --feature <slug>`, preserving the unlanded worktree without calling `swarm{action: "kill"}`, and escalating cleanly to the operator with `.scratch/<slug>/state.json` schema intact

### Requirement: Optional Ticket Model Tier Advisory Hint with Zero-Schema Backward Compatibility
The ticket decomposition skill (`skills/to-tickets/SKILL.md`) and both canonical ticket templates (`skills/to-tickets/resources/ticket-template-local.md` and `skills/to-tickets/resources/ticket-template-github.md`) MUST support an optional advisory `**Model Tier:**` metadata field (`fast | strong`) while preserving 100% backward compatibility with legacy tickets, `parse_ticket_markdown()`, `ManifestValidator.validate_ticket_templates()`, and `.scratch/<slug>/state.json` (`SCHEMA_VERSION == 2`):
1. **Optional Template Metadata Field**: Both `skills/to-tickets/resources/ticket-template-local.md` and `skills/to-tickets/resources/ticket-template-github.md` MUST declare an optional advisory `**Model Tier:**` metadata line inside the top ticket metadata key-value header block (immediately below `**Guardrails:**`, using canonical bold-colon `**Model Tier:**` syntax with allowed values `fast | strong`), explaining that `fast` marks standard vertical leaf slices (`Hydrogen`) and `strong` marks Foundation-First schema/migrations, Domain A/B attack surfaces, or complex concurrency/state-machine seams (`Neon` / `inherit`), subject to Coordinator High-Risk Floor and explicit operator override.
2. **Zero Code/Schema Mutation & Legacy Ticket Compatibility (YAGNI Reuse)**: `scripts/agy_matt/dag.py`, `scripts/agy_matt/state.py`, and `scripts/internal/verify_integrity.py` MUST be reused as-is with **zero production parser, schema, or prose-regex validator mutations** (`**Model Tier:**` MUST NOT be added to `ManifestValidator.REQUIRED_TICKET_METADATA_KEYS`, `TicketMarkdownMetadata`, or `.scratch/<slug>/state.json` `SCHEMA_VERSION == 2`). Legacy or manually authored tickets omitting `**Model Tier:**` MUST parse cleanly via `scripts/agy_matt/dag.py#parse_ticket_markdown`, hydrate `state.json` cleanly via `scripts/agy_matt/state.py#load_state`, and route deterministically via Coordinator risk heuristics (High-Risk Floor -> `strong`; standard leaf -> `fast`).
3. **Malformed Hint Safety**: Any non-canonical or unrecognized value in `**Model Tier:**` (e.g., an excluded model name such as `carbon`, `sonnet`, `opus`, or blank text) MUST NEVER be forwarded raw as a `model` parameter to `swarm{action: "add"}`; the Coordinator MUST ignore invalid hint values and fall back to deterministic High-Risk Floor / default-`fast` heuristics.

**Seam**: `skills/to-tickets/SKILL.md`, `skills/to-tickets/resources/ticket-template-local.md`, `skills/to-tickets/resources/ticket-template-github.md`, `scripts/agy_matt/dag.py#parse_ticket_markdown`, `scripts/agy_matt/state.py#load_state`, `scripts/internal/verify_integrity.py#ManifestValidator.validate_ticket_templates`

#### Scenario: [TIER-HINT-01] Local and GitHub ticket templates declare optional Model Tier hint and pass template and DAG parsers
- GIVEN `skills/to-tickets/SKILL.md`, `skills/to-tickets/resources/ticket-template-local.md`, and `skills/to-tickets/resources/ticket-template-github.md` updated with optional `**Model Tier:**` (`fast | strong`) guidance
- WHEN `ManifestValidator.validate_ticket_templates(Path("skills/to-tickets/resources"))` and `parse_ticket_markdown()` execute against a ticket containing `**Model Tier:** fast` and a ticket containing `**Model Tier:** strong`
- THEN `ManifestValidator.validate_ticket_templates()` MUST pass with zero errors and both templates MUST explicitly document `**Model Tier:**` as optional (`fast | strong`)
- AND `parse_ticket_markdown()` MUST extract `tid`, `title`, `status`, `blockers`, `seam`, and `commit_sha` accurately without interference from the `**Model Tier:**` line

#### Scenario: [ERR-TIER-HINT-01] Invalid Model Tier hint values fall back safely and template validator still rejects missing required metadata keys
- GIVEN (a) a ticket specifying a malformed or excluded `**Model Tier:**` value (`carbon`, `opus`, `gpt-5`, or blank) evaluated by the Swarm Coordinator, OR (b) a mutated ticket template missing a required key (`**Status:**`, `**Blocked by:**`, `**Seam:**`, or `**Verification:**`) while keeping `**Model Tier:**`
- WHEN the Coordinator parses the hint in case (a) and `ManifestValidator.validate_ticket_templates()` validates the mutated template in case (b)
- THEN in case (a) the Coordinator MUST reject forwarding the invalid value to `swarm{action: "add"}` and fall back deterministically to the High-Risk Floor / default-`fast` routing rules
- AND in case (b) `ManifestValidator.validate_ticket_templates()` MUST fail with `TEMPLATE_MISSING_METADATA` without relaxing required metadata validation

#### Scenario: [EDGE-TIER-HINT-01] Legacy tickets omitting Model Tier remain 100% compatible with dag.py and state.json v2
- GIVEN a legacy `.scratch/<slug>/issues/01-legacy.md` ticket file that omits `**Model Tier:**` entirely alongside an existing `.scratch/<slug>/state.json` (`schemaVersion: 2`)
- WHEN `parse_ticket_markdown()` parses the ticket and `load_state()` loads `.scratch/<slug>/state.json`
- THEN both `parse_ticket_markdown()` and `load_state()` MUST succeed with zero errors and zero new required keys in `state.json` (`SCHEMA_VERSION == 2`)
- AND the Swarm Coordinator MUST classify the legacy ticket seamlessly via Coordinator High-Risk Floor (`strong`) or standard leaf fallback (`fast`)

### Requirement: Transient Git Lock Deferral and Idempotent Single-Wave Watch Re-Attach
The Feature State Store (`scripts/agy_matt/state.py`), phase reconciliation engine (`scripts/agy_matt/phase.py`), maintenance-only tab spawner (`scripts/agy_matt/spawner.py`), package exports (`scripts/agy_matt/__init__.py`), unified CLI (`scripts/agy_matt/cli.py`), and watcher runbook (`skills/implement-spawn/SKILL.md`) SHALL preserve all existing **Transient Git Lock Deferral**, **Zero-Auto-Delete** (`[ERR-GITLOCK-01]`), and **Idempotent `--watch --single-wave` Re-Attach** guarantees while adding **Lock-Wait Git Probe Suppression** and non-destructive **Lock Contention Forensics**:
1. **Strict Zero-Auto-Delete & Ban on Destructive Lock-Cleanup CLI Flags**:
   - Preserve `[ERR-GITLOCK-01]` strictly: neither `phase.py` nor `spawner.py` may ever unlink or delete `.git/index.lock` automatically.
   - Neither `scripts/agy_matt/spawner.py#build_spawn_parser` nor `scripts/agy_matt/cli.py#build_parser` may expose a `--clean-stale-lock` (or equivalent lock-deletion) CLI flag.
2. **Strict `git status` Suppression During `except GitLockError:` Deferral Ticks**:
   - Inside `run_multi_wave_loop()`'s `except GitLockError:` branch, `_monitor_active_tickets()` MUST execute with `allow_git_probe=False` (forwarding `include_git=False` into `probe_worker_activity()`), guaranteeing zero `git status` or `git log` subprocesses are spawned while `.git/index.lock` contention is active while continuing to evaluate cheap O(1)/bounded signals (`state.json`, `execution-state.json`, `ticket`, `stage1`, `transcript.jsonl`, `subagent_transcript`, `seam`).
3. **Non-Destructive Lock Contention Forensics (`collect_git_lock_forensics()` & Grace-Timeout Diagnostic)**:
   - Export public function `collect_git_lock_forensics(ws_root: Path, *, now: float | None = None, proc_dir: Path | None = None) -> str` from `scripts/agy_matt/spawner.py` (`__all__`) and re-export from `scripts/agy_matt/__init__.py` (`__all__`).
   - `collect_git_lock_forensics()` MUST:
     - Reuse existing `_find_git_root` and `_find_git_lock` imported from `scripts/agy_matt/phase.py` (never duplicating lockfile discovery; supporting both standard `.git/index.lock` and worktree `gitdir:` pointers, and returning `size=unavailable, age=unavailable` when `ws_root` is not a Git repository).
     - Inspect lockfile `stat()` inside `try/except (FileNotFoundError, PermissionError, OSError)`, reporting `size=<N>B` and `age=<M>s` (`int(max(0.0, ref_now - st.st_mtime))`, where `ref_now = time.time() if now is None else float(now)`), or `size=unavailable` and `age=unavailable` if the lockfile vanished or cannot be stat'd.
     - Inspect `proc_root = Path("/proc") if proc_dir is None else proc_dir`: if `proc_root.is_dir()`, scan numeric PID entries reading `<pid>/comm` (falling back to `<pid>/cmdline` split on NUL `b"\x00"` taking `Path(argv[0]).name` when `comm` is missing, empty, or raises `OSError`) and count processes whose exact executable basename equals `"git"` or starts with `"git-"` (case-insensitive, excluding unrelated processes such as `digit` or Python scripts whose arguments mention git), silently skipping per-PID `FileNotFoundError`/`PermissionError`/`OSError`. If `proc_root` does not exist (non-Linux host) or listing `proc_root` raises `PermissionError`/`OSError`, report `local_git_pids=unavailable`.
     - Format the telemetry string deterministically as:
       `lock_forensics(size=<N>B|unavailable, age=<M>s|unavailable, local_git_pids=<count|unavailable>)`
     - Whenever `lock_size == 0` AND `local_git_pids == 0`, append the explicit advisory:
       `Advisory: 0-byte .git/index.lock with 0 local git PIDs — confirm no host/Windows/IDE Git process is active before removing .git/index.lock.`
   - When `run_multi_wave_loop()` exceeds `git_lock_grace_seconds`, append `| {collect_git_lock_forensics(ws_root, now=lock_now)}` to the `🛑 [ERR-RECONCILE-FAILED]` diagnostic without unlinking `.git/index.lock`:
     `🛑 [ERR-RECONCILE-FAILED] Persistent Git lock contention exceeded grace window ({int(git_lock_grace_seconds)}s): {exc} | {forensics}`

Physical Testing Seam: `scripts/agy_matt/spawner.py` (`collect_git_lock_forensics`, `run_multi_wave_loop`, `build_spawn_parser`), `scripts/agy_matt/phase.py` (`reconcile_feature`), `scripts/agy_matt/cli.py` (`build_parser`), `scripts/agy_matt/__init__.py`

#### Scenario: [GITLOCK-01] Transient git index lock is deferred across poll ticks while JSON activity probes continue and lock timer resets on recovery
- GIVEN an active `in-progress` Ticket `01` with persisted `conversationId` in `.scratch/lock-demo/state.json`, a `run_multi_wave_loop()` call with `git_lock_grace_seconds=60.0`, `heartbeat_interval=30.0`, and `poll_interval=2.0`, where `reconcile_fn` raises `GitLockError` for three consecutive ticks (`t=0s`, `t=10s`, `t=35s`) before succeeding at `t=40s` and later encountering a second transient `GitLockError` at `t=50s` that clears at `t=55s` with Ticket `01` resolved
- WHEN `run_multi_wave_loop()` executes with injectable `clock_fn` and `sleep_fn`
- THEN the loop MUST NOT abort on the transient `GitLockError` ticks, MUST emit `[GIT_LOCK_WAIT]` immediately at `t=0s`, suppress duplicate `[GIT_LOCK_WAIT]` at `t=10s`, emit a throttled `[GIT_LOCK_WAIT]` at `t=35s`, and continue evaluating `probe_worker_activity()` via `state.json` during lock ticks
- AND once reconciliation succeeds at `t=40s`, the lock grace timer MUST reset so the second lock at `t=50s` receives a fresh `60.0s` budget and the loop exits `0` with `DAG_COMPLETE` after Ticket `01` resolves

#### Scenario: [WATCH-REATTACH-01] Idempotent --watch --single-wave re-attach hydrates conversationId and exits cleanly on wave completion without spawn_wave_fn crash
- GIVEN a 2-ticket feature DAG (`01` blocking `02`) where Ticket `01` is `in-progress` with `conversationId == "11111111-2222-3333-4444-555555555555"` persisted in `state.json` and Ticket `02` is `ready-for-agent`
- WHEN `spawn_main(["--watch", "--single-wave", "--feature", "<slug>", "--root", "<ws>"])` re-attaches and Ticket `01` resolves with a verified commit during watch polling
- THEN `spawn_main()` MUST hydrate `initial_spawned_conversations={"01": "11111111-2222-3333-4444-555555555555"}` and `watch_attached=True` into `run_multi_wave_loop()` (enabling `transcript.jsonl` activity probing and quiescence checking)
- AND once Ticket `01` resolves and becomes quiescent, `run_multi_wave_loop()` MUST emit `[TICKET_RESOLVED] Ticket 01 | progress=1/2 resolved` and exit `0` with `status == "SINGLE_WAVE_COMPLETE"` without crashing on `spawn_wave_fn=None` or spawning Ticket `02`

#### Scenario: [ERR-GITLOCK-01] Persistent stale git lock exceeding grace window aborts cleanly, invalid grace config fails fast, and standalone CLI preserves fail-fast GitLockError
- GIVEN (a) a stale `.git/index.lock` causing `reconciler` to raise `GitLockError` continuously past `git_lock_grace_seconds=60.0` in `run_multi_wave_loop()`, (b) `run_multi_wave_loop(..., git_lock_grace_seconds=0)` or `git_lock_grace_seconds=-5` or `git_lock_grace_seconds=True`, AND (c) standalone `reconcile_feature()`, `start_phase()`, and `report_phase()` invoked while `.git/index.lock` exists on disk
- WHEN each operation executes
- THEN case (a) MUST abort with `WaveLoopOutcome(status="ERROR", exit_code=1, ...)` and diagnostic containing `🛑 [ERR-RECONCILE-FAILED]` while leaving `.git/index.lock` and `state.json` unmutated
- AND case (b) MUST fail fast with `status == "ERROR"`, `exit_code == 1`, and `🛑 [ERR-CONFIG-FAILED]`
- AND case (c) MUST raise `GitLockError` (satisfying `isinstance(exc, StateConflictError)`) immediately (CLI exit `1`) without deleting `.git/index.lock` or mutating `state.json`

#### Scenario: [ERR-GITLOCK-02] Non-lock StateConflictError and exhausted pre-flight GitLockError fail immediately without silent deferral
- GIVEN (a) a repository in Detached HEAD state where `reconcile_feature()` raises bare `StateConflictError` (not `GitLockError`) inside `run_multi_wave_loop()`, AND (b) a wave-spawning invocation `spawn_main(["--frontier", "--feature", "<slug>"])` facing a persistent `.git/index.lock` that never clears within `DEFAULT_PREFLIGHT_GIT_LOCK_GRACE_SECONDS` (`10.0s`)
- WHEN `run_multi_wave_loop()` executes in case (a) and `spawn_main()` executes in case (b)
- THEN case (a) MUST abort on the very first tick with `status == "ERROR"`, `exit_code == 1`, and `🛑 [ERR-RECONCILE-FAILED]` without emitting `[GIT_LOCK_WAIT]`
- AND case (b) MUST exhaust the bounded `10.0s` pre-flight retry window and exit `1` with `🛑 [ERR-CLAIM-FAILED]` without mutating ticket claims or removing `.git/index.lock`

#### Scenario: [ERR-GITLOCK-03] Corrupt execution-state.json degrades silently during lock-wait probe while corrupt state.json aborts cleanly
- GIVEN an active `in-progress` Ticket `01` (with `initial_spawned_conversations=None`, testing tick-1 `active_started_at` initialization) where `reconcile_fn` raises `GitLockError` on tick 1 (`t=0s`) and (a) `.scratch/lock-io/execution-state.json` contains truncated invalid JSON (`{"activeStage":`), before the lock clears on tick 2 with Ticket `01` resolved, OR (b) `.scratch/lock-io/state.json` itself contains corrupt JSON during the `GitLockError` fallback read
- WHEN `run_multi_wave_loop()` executes with `git_lock_grace_seconds=60.0`
- THEN case (a) MUST NOT crash with `KeyError` or `JSONDecodeError`, MUST emit `[GIT_LOCK_WAIT]`, degrade `probe_worker_activity()` cleanly to `stage="unknown"`, and exit `0` (`DAG_COMPLETE`) once the lock clears
- AND case (b) MUST abort cleanly with `WaveLoopOutcome(status="ERROR", exit_code=1, ...)` and diagnostic containing `🛑 [ERR-RECONCILE-FAILED]`

#### Scenario: [EDGE-WATCH-REATTACH-01] Zero in-progress tickets on --watch --single-wave attach, pre-flight lock deferral into watch loop, and CC recovery runbook parity
- GIVEN (a) a 2-ticket DAG where Ticket `01` already resolved before CC re-attached (`0` tickets `in-progress`, Ticket `02` still `ready-for-agent`), (b) a 1-ticket DAG where all tickets already resolved (`0` `in-progress`) while `.git/index.lock` is briefly held during pre-flight and clears on tick 1 of `run_multi_wave_loop()`, AND (c) an inspection of `skills/implement-spawn/SKILL.md`
- WHEN `spawn_main(["--watch", "--single-wave", "--feature", "<slug>", "--root", "<ws>"])` executes for cases (a) and (b) and `skills/implement-spawn/SKILL.md` is audited
- THEN case (a) MUST exit `0` cleanly with `SINGLE_WAVE_COMPLETE` (never failing with `spawn_wave_fn=None`), and case (b) MUST defer the pre-flight `GitLockError` into `run_multi_wave_loop()` and exit `0` with `DAG_COMPLETE` once the lock clears
- AND `skills/implement-spawn/SKILL.md` MUST document the CC watcher recovery contract (`agy-matt status --json --feature <slug>` -> `agy-matt spawn --watch --single-wave --feature <slug>`), retain the Maintenance-Only Fallback notice, and remain strictly `<= 20,000` body bytes (and `<= 24,000` validator ceiling)

#### Scenario: [FORENSICS-01] Grace-window expiration emits Lock Contention Forensics with 0-byte/0-PID host-Git advisory while leaving .git/index.lock untouched
- GIVEN a Git workspace with an empty 0-byte `.git/index.lock` whose mtime is `65` seconds before `now`, a mock `proc_dir` containing zero `git` processes, and `run_multi_wave_loop()` with `git_lock_grace_seconds=60.0` where `reconcile_fn` continuously raises `GitLockError` past `60.0s`
- WHEN `run_multi_wave_loop()` exceeds `git_lock_grace_seconds`
- THEN it MUST abort with `WaveLoopOutcome(status="ERROR", exit_code=1, ...)` whose diagnostic contains `🛑 [ERR-RECONCILE-FAILED]`, `lock_forensics(size=0B, age=65s, local_git_pids=0)`, AND the advisory reminding the operator to confirm no host/Windows/IDE Git process is active before removing `.git/index.lock`
- AND `.git/index.lock` MUST still physically exist on disk untouched

#### Scenario: [FORENSICS-02] Lock-wait deferral ticks strictly suppress git status probing while continuing O(1)/bounded probes
- GIVEN an active `in-progress` Ticket `01` whose `reconcile_fn` raises `GitLockError` across multiple poll ticks past `15.0s` inactivity while `subprocess.run` is instrumented to fail if any `git` command is invoked inside `probe_worker_activity()`
- WHEN `run_multi_wave_loop()` executes the `except GitLockError:` deferral ticks before the lock clears
- THEN zero `git status` or `git log` subprocesses MUST be spawned during lock-wait ticks (`include_git=False`)
- AND `probe_worker_activity()` MUST still evaluate `state.json`, `execution-state.json`, `transcript.jsonl`, `subagent_transcript`, and `seam` cleanly

#### Scenario: [ERR-FORENSICS-01] Lock forensics degrades gracefully to unavailable on non-Linux hosts, PermissionError, non-Git workspaces, or vanished lockfiles, and no --clean-stale-lock CLI flag exists
- GIVEN (a) `collect_git_lock_forensics()` invoked with a nonexistent `proc_dir` (simulating macOS/Windows), (b) a `proc_dir` whose listing raises `PermissionError` alongside a vanished `.git/index.lock` (or non-Git workspace directory), AND (c) `build_spawn_parser()` and `cli.py#build_parser()` parsed with `--clean-stale-lock`
- WHEN `collect_git_lock_forensics()` executes for cases (a) and (b) and the CLI parsers inspect `--clean-stale-lock`
- THEN case (a) MUST return `local_git_pids=unavailable` without crashing, and case (b) MUST return `lock_forensics(size=unavailable, age=unavailable, local_git_pids=unavailable)` without emitting the 0-byte advisory or raising an exception
- AND both CLI parsers MUST reject `--clean-stale-lock` as an unrecognized argument

#### Scenario: [EDGE-FORENSICS-01] Non-zero lock size or active git PID suppresses stale 0-byte advisory, cmdline fallback works when comm is unreadable, worktree gitdir locks resolve accurately, and non-git PIDs are excluded
- GIVEN (a) a mock `proc_dir` containing PID `100` (`comm="git"`), PID `101` (`comm` missing/unreadable, `cmdline="/usr/bin/git-receive-pack\0repo\0"`), PID `102` (`comm="digit"`), and PID `103` (`comm="python3"`, `cmdline="python3\0agy-matt\0status\0"`) alongside a 0-byte `.git/index.lock`, AND (b) a Git worktree whose `.git` file points via `gitdir: ...` to a `128`-byte `index.lock` with `0` local git PIDs
- WHEN `collect_git_lock_forensics()` inspects both workspaces
- THEN case (a) MUST report `local_git_pids=2` (counting `git` via `comm` and `git-receive-pack` via `cmdline` argv[0] basename fallback, excluding `digit` and `python3`) and MUST NOT emit the `0 local git PIDs` stale-lock advisory
- AND case (b) MUST follow the worktree `gitdir:` pointer, report `size=128B` and `local_git_pids=0`, and MUST NOT emit the `0-byte` stale-lock advisory

### Requirement: Multi-Context Inception Whitelist with Safety Boundaries
The specification preflight engine (`scripts/agy_matt/spec.py`, exposing `_extract_custom_domain_paths()`, `_is_inception_doc()`, and `run_spec_preflight()`) and specification runbook (`skills/to-spec/SKILL.md` Step 1) MUST enforce the **Multi-Context Inception Whitelist** so multi-context monorepos pass `agy-matt spec --preflight <slug>` safely without weakening `[ERR-BRANCH-DIRTY]` code-hygiene guards:
1. **Excluded Subtree & Path Safety Guard (Evaluated First in `_is_inception_doc()`)**:
   - Normalize path separators (`\` -> `/`) and unconditionally return `False` for empty strings, NUL bytes (`\x00`), absolute paths (leading `/` or Windows drive prefix `<letter>:`), any empty (`""`), `.`, or `..` path segment, any path rooted under `docs/specs/` or containing a contiguous `("docs", "specs")` segment pair (`**/docs/specs/**`), OR any path containing a segment in `{".scratch", ".worktrees", ".agents", "node_modules", ".git"}`—ensuring vendored plugin bundles, scratch artifacts, worktrees, and Tier 3 spec files are NEVER auto-staged or committed by `run_spec_preflight()` and always fail with `🛑 [ERR-BRANCH-DIRTY]`.
2. **Canonical Multi-Context Filenames at Any Confined Depth**:
   - Whitelist canonical domain inception filenames at root OR any confined nested bounded-context depth: `**/GLOSSARY.md`, `**/GLOSSARY-MAP.md`, and `**/CONTEXT.md`.
   - Whitelist Markdown ADR documents directly under any confined `docs/adr/` directory segment (`**/docs/adr/*.md`, i.e., `len(parts) >= 3 and parts[-3] == "docs" and parts[-2] == "adr" and parts[-1].endswith(".md")`). Non-Markdown files inside `docs/adr/` (such as `.py`, `.sh`, `.ts`, or `.json` files) MUST return `False` and fail `run_spec_preflight()` with `🛑 [ERR-BRANCH-DIRTY]`.
3. **Single-Segment `<placeholder>` Template Expansion from `docs/agents/domain.md`**:
   - `_extract_custom_domain_paths(repo_root)` MUST parse both literal paths AND template paths containing `<placeholder>` tokens (`<[A-Za-z0-9_.-]+>`, such as `cooking/<project-id>/GLOSSARY.md`, `services/<context>/DOMAIN.md`, or `src/<context>/docs/adr/`) from `docs/agents/domain.md`. It MUST strip only exact leading `./` prefixes (`while cleaned.startswith("./"): cleaned = cleaned[2:]` — NEVER `lstrip("./")`, which would strip `../` traversal), reject `http://`, `https://`, leading `/`, `..`/`.` segments, `docs/specs/` (`**/docs/specs/**`), excluded subtrees (`.scratch/`, `.worktrees/`, `.agents/`, `node_modules/`, `.git/`), and non-`.md` file paths, and MUST require any directory template ending in `/` to contain **at least one concrete literal path segment** (rejecting all-placeholder directory wildcards such as `<context>/` that would match arbitrary repository Markdown files).
   - `_is_inception_doc()` MUST compile each `<placeholder>` token strictly to a single non-traversal segment regex (`(?![.]{1,2}(?:/|\Z))[A-Za-z0-9._-]+`, rejecting `/`, `.`, `..`, and multi-segment substitutions). Directory paths/templates ending with `/` MUST match only `.md` files beneath that directory (rejecting non-`.md` files with `🛑 [ERR-BRANCH-DIRTY]`).
4. **Runbook Synchronization (`skills/to-spec/SKILL.md`)**:
   - Update `skills/to-spec/SKILL.md` Step 1 bullet 3 to accurately describe the **Multi-Context Inception Whitelist** (`**/GLOSSARY.md`, `**/GLOSSARY-MAP.md`, `**/CONTEXT.md`, `**/docs/adr/*.md`, plus literal and `<placeholder>` paths in `docs/agents/domain.md`, while excluding `docs/specs/` and `.scratch/`, `.worktrees/`, `.agents/`, `node_modules/`, `.git/`).

Physical Testing Seam: `scripts/agy_matt/spec.py` (`_extract_custom_domain_paths`, `_is_inception_doc`, `run_spec_preflight`, `SpecPreflightError`), `skills/to-spec/SKILL.md`

#### Scenario: [PREFLIGHT-CTX-01] Nested multi-context canonical inception docs and domain.md placeholder templates pass spec --preflight onto feat/<slug>
- GIVEN a Git repository on `main` whose `docs/agents/domain.md` declares `cooking/<project-id>/GLOSSARY.md`, `services/<context>/DOMAIN-NOTES.md`, and `src/<context>/docs/adr/`, with uncommitted files `cooking/alpha/GLOSSARY.md`, `packages/core/GLOSSARY-MAP.md`, `services/billing/CONTEXT.md`, `services/billing/DOMAIN-NOTES.md`, and `src/orders/docs/adr/0003-events.md` (and zero dirty source code files)
- WHEN `run_spec_preflight("multi-ctx-test", root_dir=repo)` (or `agy-matt spec --preflight multi-ctx-test --root <repo> --json`) executes
- THEN preflight MUST exit `0` (`ok == True`), create and switch to `feat/multi-ctx-test`, stage and commit all five nested inception documents onto `feat/multi-ctx-test`, leave `git status --porcelain` clean, and leave `main` completely unmutated

#### Scenario: [ERR-PREFLIGHT-CTX-01] Excluded subtrees, docs/specs/, and non-markdown files inside docs/adr/ are rejected with [ERR-BRANCH-DIRTY]
- GIVEN a Git repository on `main` containing any uncommitted file in: (a) `.scratch/demo/GLOSSARY.md`, (b) `.worktrees/wt-1/GLOSSARY.md`, (c) `.agents/plugins/agy-matt/GLOSSARY.md`, (d) `node_modules/pkg/GLOSSARY.md`, (e) `docs/specs/core/spec.md`, OR (f) `docs/adr/script.py` / `cooking/alpha/docs/adr/helper.sh`
- WHEN `run_spec_preflight("dirty-guard-test", root_dir=repo)` executes for each case
- THEN every case MUST raise `SpecPreflightError` with `code == "ERR-BRANCH-DIRTY"` (`🛑 [ERR-BRANCH-DIRTY]`, CLI exit `1`) BEFORE creating or checking out `feat/dirty-guard-test`, leaving `main` and the working tree untouched

#### Scenario: [ERR-PREFLIGHT-CTX-02] Placeholder expansion rejects multi-segment matches, traversal segments, wildcard-only templates, and non-markdown payloads in directory templates
- GIVEN `docs/agents/domain.md` declaring `services/<context>/DOMAIN-NOTES.md`, `src/<context>/docs/adr/`, `<any-dir>/`, `../outside/GLOSSARY.md`, and `.agents/<plugin>/GLOSSARY.md`
- WHEN `_extract_custom_domain_paths()` parses `docs/agents/domain.md` and `_is_inception_doc()` evaluates (a) `services/a/b/DOMAIN-NOTES.md` (multi-segment), (b) `services/../DOMAIN-NOTES.md` (traversal), (c) `services/./DOMAIN-NOTES.md` (dot segment), (d) `src/orders/docs/adr/migrate.py` (non-`.md` inside directory template), (e) `.agents/custom/GLOSSARY.md` (excluded subtree), (f) `src/README.md` (wildcard-only `<any-dir>/` MUST be discarded), OR (g) `outside/GLOSSARY.md` (`../outside/GLOSSARY.md` MUST NOT be stripped into a valid path)
- THEN `_extract_custom_domain_paths()` MUST discard `<any-dir>/`, `../outside/GLOSSARY.md`, and `.agents/<plugin>/GLOSSARY.md`, and `_is_inception_doc()` MUST return `False` for every case (a)–(f) (and `outside/GLOSSARY.md` is not extracted from `../outside/GLOSSARY.md`), causing `run_spec_preflight()` to abort with `🛑 [ERR-BRANCH-DIRTY]`

#### Scenario: [EDGE-PREFLIGHT-CTX-01] Multi-context monorepo without customized domain.md, renamed inception docs, and to-spec Step 1 parity
- GIVEN (a) a Git repository on `main` with NO `docs/agents/domain.md` containing a modified nested `apps/trading/GLOSSARY.md` and a git-renamed `apps/trading/docs/adr/0001-old.md -> apps/trading/docs/adr/0001-new.md`, AND (b) an audit of `skills/to-spec/SKILL.md` Step 1
- WHEN `run_spec_preflight("no-domain-md", root_dir=repo)` executes and `skills/to-spec/SKILL.md` is inspected
- THEN preflight MUST succeed (`exit 0`), switching to `feat/no-domain-md` and committing both inception changes onto `feat/no-domain-md` while leaving `main` untouched
- AND `skills/to-spec/SKILL.md` Step 1 MUST accurately document canonical nested multi-context inception docs (`**/GLOSSARY.md`, `**/GLOSSARY-MAP.md`, `**/CONTEXT.md`, `**/docs/adr/*.md`), `<placeholder>` domain templates, and excluded subtrees (`.scratch/`, `.worktrees/`, `.agents/`, `node_modules/`)

### Requirement: CLI-Exclusive State Bootstrapping and Actionable Missing-Field Recovery Diagnostics
The ticket decomposition runbooks (`skills/to-tickets/SKILL.md` and `skills/to-tickets/references/command-center-routing-and-cockpit.md`) and Feature State Store validator (`scripts/agy_matt/state.py#_validate_and_build_state`) MUST enforce **CLI-Exclusive State Bootstrapping** while preserving the 10-subcommand CLI surface (`scripts/agy_matt/cli.py#build_parser`, ADR 0059):
1. **Absolute Ban on Manual `state.json` Authoring & Step 3–4 Harmonization (`skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`)**:
   - Explicitly prohibit agents from hand-authoring `.scratch/<feature-slug>/state.json` (parallel to `[DISK-01]` prohibition on manual `task-graph.md`), removing all legacy schema v1 manual field snippets (`feature`, `createdAt`, `activePhase: "implementation"`, `fixLoopCount: 0`, `reviewedCommits: []` persistence instructions) from `skills/to-tickets/SKILL.md` and `skills/to-tickets/references/command-center-routing-and-cockpit.md`.
   - Reorder Steps 3–4 cleanly in `skills/to-tickets/SKILL.md` so Step 3 publishes `.scratch/<feature-slug>/issues/<NN>-<slug>.md` tickets first (retaining `[CLONE-01]`, `[UP-03]`, and optional `**Model Tier:**`), and Step 4 designates `.agents/plugins/agy-matt/scripts/agy-matt render --feature <feature-slug>` as the **sole canonical initializer** that atomically bootstraps schema v2 `.scratch/<feature-slug>/state.json` and unidirectionally projects `.scratch/<feature-slug>/task-graph.md` (preserving `[DISK-01]`, `[DISK-02]`, `[BAN-01]`, `[ANCH-01]`, `[STATE-01]`, `[SYNC-01]`, `[ERR-SCAFFOLD-EMPTY]`, and `<= 24,000` body bytes).
   - Preserve the exact 10 canonical CLI subcommands in `scripts/agy_matt/cli.py#build_parser` (`claim`, `resolve`, `report`, `render`, `reconcile`, `spec`, `status`, `spawn`, `update`, `research`) with zero 11th `init` subcommand.
2. **Actionable Missing-Field Recovery Diagnostic (`scripts/agy_matt/state.py#_validate_and_build_state`)**:
   - Whenever `_validate_and_build_state()` detects a missing required top-level field in `_REQUIRED_TOP_LEVEL_FIELDS` (such as `phases`, `schemaVersion`, `tickets`, `title`, `mission`, `branch`, `updatedAt`, or `reviewedCommits`), it MUST raise `StateValidationError` preserving the exact backward-compatible prefix followed by the actionable recovery hint:
     `f"{source}: missing required top-level field '{req_field}'. Do not hand-author state.json; remove the incomplete file and run '.agents/plugins/agy-matt/scripts/agy-matt render --feature {slug}' to bootstrap schema v2 state.json automatically."`
     (deriving `slug` from `source.parent.name` when non-empty and not in `(".", "..")`, falling back to `"<feature-slug>"`).
   - Validation MUST remain strictly non-destructive: `load_state()` MUST NOT delete or overwrite the incomplete `state.json` on disk, and CLI invocations encountering it MUST exit with code `2`.

Physical Testing Seam: `scripts/agy_matt/state.py` (`_validate_and_build_state`, `load_state`, `StateValidationError`), `scripts/agy_matt/cli.py` (`build_parser`, `_cmd_render`, `main`), `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`

#### Scenario: [STATE-BOOT-01] CLI-Exclusive State Bootstrapping via agy-matt render and reordered to-tickets Steps 3-4 preserving 10 CLI subcommands
- GIVEN a feature directory `.scratch/boot-demo/issues/` containing valid ticket markdown files and NO `state.json`, alongside `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `scripts/agy_matt/cli.py#build_parser`
- WHEN `.agents/plugins/agy-matt/scripts/agy-matt render --feature boot-demo --root <ws>` executes and the runbooks plus CLI parser are audited
- THEN `agy-matt render` MUST exit `0`, bootstrap a schema v2 `.scratch/boot-demo/state.json` containing all required top-level fields (`schemaVersion: 2`, `phases` `"1"`..`"7"`, `tickets`, `reviewedCommits`), and project `.scratch/boot-demo/task-graph.md` unidirectionally
- AND `skills/to-tickets/SKILL.md` MUST sequence ticket authoring (Step 3) before `agy-matt render --feature <feature-slug>` bootstrapping (Step 4), BOTH runbooks MUST explicitly prohibit hand-authoring `state.json` with zero legacy v1 manual snippet lines, and `build_parser()` MUST expose strictly the 10 canonical subcommands with zero `init` subcommand

#### Scenario: [ERR-STATE-BOOT-01] Hand-authored incomplete v1 state.json missing phases fails with actionable recovery hint and CLI exit 2 without mutating disk
- GIVEN a feature directory `.scratch/manual-v1/` containing an incomplete hand-authored `state.json` (`{"feature": "manual-v1", "createdAt": "2026-12-22T00:00:00Z", "activePhase": "implementation", "fixLoopCount": 0, "reviewedCommits": []}`) missing required v2 top-level fields (starting with `schemaVersion` or `phases`)
- WHEN `load_state()` or `agy-matt render --feature manual-v1 --root <ws>` executes
- THEN `load_state()` MUST raise `StateValidationError` (and CLI MUST exit `2`) whose message retains `<source>: missing required top-level field '<field>'` AND includes the actionable hint directing removal of the incomplete file and execution of `.agents/plugins/agy-matt/scripts/agy-matt render --feature manual-v1`
- AND the incomplete `state.json` on disk MUST remain byte-for-byte unmutated

#### Scenario: [EDGE-STATE-BOOT-01] Removing incomplete state.json and re-running agy-matt render recovers cleanly without corrupting ticket frontmatter
- GIVEN the `.scratch/manual-v1/` workspace from `[ERR-STATE-BOOT-01]` containing valid `issues/01-task.md` (`Status: ready-for-agent`) after removing the incomplete `state.json` per the recovery hint
- WHEN `agy-matt render --feature manual-v1 --root <ws>` executes
- THEN the CLI MUST exit `0`, generate a valid schema v2 `state.json` passing `load_state()`, render `task-graph.md`, and leave `issues/01-task.md` uncorrupted on disk

### Requirement: Single-File Serial Coalescing and Intermediate Serial Fast Path
The ticket decomposition runbook (`skills/to-tickets/SKILL.md`) and single-ticket execution runbooks (`skills/implement/SKILL.md` and `skills/implement/references/error-handling-and-recovery.md`) MUST codify **Single-File Serial Coalescing** and the **Intermediate Serial Fast Path** while preserving all risk gates, progressive disclosure ceilings, and routing evaluator thresholds:
1. **Single-File Serial Coalescing (`skills/to-tickets/SKILL.md`, `[UP-02]` / `[SEAM-MUTEX-01]`)**:
   - Under Core Invariant 5 (`[UP-02]` / `[SEAM-MUTEX-01]`), retain `4–6` related Given/When/Then scenarios as the default **Cohesive Slice Sizing** target for multi-file features, and add explicit **Single-File Serial Coalescing** guidance: when a feature targets a single physical source file (zero parallel execution benefit under `[SEAM-MUTEX-01]`), coalesce requirements into `1` cohesive ticket when `<= 8` scenarios fit comfortably in one clean session, or into `2–3` coarser sequential slices (`Blocked by:`) when exceeding 8 scenarios, rather than fragmenting into `5+` micro-tickets.
   - Preserve `[UP-01]`, `[UP-02]`, `[UP-03]`, `[OWN-01]`, `[SEAM-MUTEX-01]`, `[CLONE-01]`, and `skills/to-tickets/SKILL.md <= 24,000` body bytes.
2. **Intermediate Serial Fast Path Calibration (`skills/implement/SKILL.md`, `skills/implement/references/error-handling-and-recovery.md`)**:
   - Under `skills/implement/SKILL.md` Step 3 (*Adaptive Review Gate*, `[ADAPT-01]` / `[ADAPT-02]`) and `skills/implement/references/error-handling-and-recovery.md` Section 2 (*Adaptive Review Escalation Matrix*), clarify that non-final intermediate slices in a serial single-file (`[SEAM-MUTEX-01]`) chain achieving `<= 1` retry cycle, `100% Deep Verification` (zero `Unverified` warnings), and zero auth/tenancy, public attack-surface (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`), or destructive schema edits MAY take the **Fast Path** (`[ADAPT-01]`) directly to Step 4 (*Double-Verification Gate*), deferring holistic cross-slice review to the final slice and Phase 5 `/code-review`.
   - Keep Stage 2 Active Improvement Worker (`[ADAPT-02]`) strictly mandatory on any slice—including intermediate serial slices—exhibiting `>= 2` retry cycles, any `Unverified` warnings or mock boundaries, auth/tenancy/public attack-surface edits, or schema mutations/migrations.
   - Preserve `skills/implement/SKILL.md <= 250` physical lines and `<= 24,000` body bytes, the `../SKILL.md` backlink in `skills/implement/references/error-handling-and-recovery.md`, `LinkIntegrityValidator.validate_all()`, and `scripts/internal/verify_routing.py#run_routing_evaluation` (`>= 95%` accuracy, `0` collisions).

Physical Testing Seam: `skills/to-tickets/SKILL.md`, `skills/implement/SKILL.md`, `skills/implement/references/error-handling-and-recovery.md`, `scripts/internal/verify_integrity.py` (`FrontmatterValidator.validate_skill`, `FrontmatterValidator.validate_skill_reference_navigation`, `LinkIntegrityValidator.validate_all`), `scripts/internal/verify_routing.py` (`run_routing_evaluation`)

#### Scenario: [SERIAL-COAL-01] Single-File Serial Coalescing in to-tickets and Intermediate Serial Fast Path in implement runbooks
- GIVEN `skills/to-tickets/SKILL.md`, `skills/implement/SKILL.md`, and `skills/implement/references/error-handling-and-recovery.md`
- WHEN audited for `[UP-02]` / `[SEAM-MUTEX-01]` sizing rules and `[ADAPT-01]` / `[ADAPT-02]` Adaptive Review Gate criteria
- THEN `skills/to-tickets/SKILL.md` MUST codify **Single-File Serial Coalescing** (`1` cohesive ticket for `<= 8` scenarios or `2–3` coarser slices rather than `5+` micro-tickets when targeting a single physical source file under `[SEAM-MUTEX-01]`) while preserving the `4–6` scenario multi-file default
- AND BOTH `skills/implement/SKILL.md` Step 3 and `skills/implement/references/error-handling-and-recovery.md` Section 2 MUST authorize non-final intermediate slices in a serial single-file chain with `<= 1` retry cycle, `100% Deep Verification`, and zero auth/tenancy/attack-surface/destructive schema edits to take the Fast Path (`[ADAPT-01]`), deferring holistic cross-slice review to the final slice and Phase 5 `/code-review`

#### Scenario: [ERR-SERIAL-COAL-01] Genuine risk triggers still mandate Stage 2 review on intermediate serial slices and structural ceilings remain green
- GIVEN an intermediate slice in a serial single-file chain exhibiting any of: `>= 2` retry cycles, `Unverified` warnings, auth/tenancy or public attack-surface edits (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`), or destructive/structural schema mutations, alongside the repository structural validator suite
- WHEN evaluating the Adaptive Review Escalation Matrix and executing `./scripts/verify-plugin-integrity.sh` plus `scripts/internal/verify_routing.py`
- THEN BOTH `skills/implement/SKILL.md` and `skills/implement/references/error-handling-and-recovery.md` MUST require mandatory Stage 2 Active Improvement Worker escalation (`[ADAPT-02]`) on every listed risk trigger without exception
- AND `skills/implement/SKILL.md` MUST remain strictly `<= 250` physical lines, all modified skills MUST remain `<= 24,000` body bytes with valid reference navigation and zero broken links, and `run_routing_evaluation()` MUST pass with `>= 95%` accuracy and `0` collisions

#### Scenario: [EDGE-SERIAL-COAL-01] Final serial slice and multi-file parallel features preserve standard holistic review and 4-6 scenario Cohesive Slice Sizing
- GIVEN either (a) the final slice of a 2–3 ticket serial single-file chain, OR (b) a multi-file feature spanning orthogonal physical seams
- WHEN applying `skills/to-tickets/SKILL.md` sizing and `skills/implement/SKILL.md` Step 3 routing
- THEN the multi-file feature MUST continue using `4–6` scenarios per orthogonal seam slice (enabling parallel `/swarm` dispatch), and the final slice of a serial single-file chain MUST remain outside the intermediate-slice Fast Path exemption so holistic review occurs before Phase 5 `/code-review`

### Requirement: Caller-Scoped Phase Reporting (--from-cc)
The phase reporting engine (`scripts/agy_matt/phase.py`, exposing `report_phase()` and greenfield constant `CC_REPORT_CONTINUATION_NOTICE` added on this seam) and unified CLI (`scripts/agy_matt/cli.py`, exposing `build_parser()`, `_cmd_report()`, and `main()`) MUST implement **Caller-Scoped Phase Reporting (`--from-cc`)** to distinguish direct Command Center orchestration calls from isolated evaluation worker tabs:
1. **Opt-In `from_cc: bool = False` API & `--from-cc` CLI Flag**:
   - Export `CC_REPORT_CONTINUATION_NOTICE: str = "ℹ️ Recorded in Command Center context. Continue active CC orchestration."` from `scripts/agy_matt/phase.py` (`__all__`) and `scripts/agy_matt/__init__.py` (`__all__`).
   - Add backward-compatible optional keyword-only argument `from_cc: bool = False` to `report_phase()` in `scripts/agy_matt/phase.py`.
   - Add boolean flag `--from-cc` (`dest="from_cc"`, `action="store_true"`) to the `report` subparser in `scripts/agy_matt/cli.py#build_parser` and forward `from_cc=bool(getattr(args, "from_cc", False))` inside `_cmd_report()`.
2. **Default Worker-Tab Parity (`from_cc=False`)**:
   - When `from_cc=False` (default when `--from-cc` is omitted), `report_phase()` and `agy-matt report` MUST remain 100% unchanged: `PhaseTransitionResult.banner` holds the exact `format_stop_turn_banner(phase_name, clean_verdict)` output containing `🛑 STOP TURN: Phase evaluation complete.` and `Return to the Command Center (CC) session to report this result.`, including for `agy-matt report security-audit PASS --bypassed` (protecting isolated worker-tab `/security-audit` Step 1.4 *Lean Bypass*).
3. **Command Center Context Suppression (`from_cc=True` / `--from-cc`)**:
   - When `from_cc=True` (`--from-cc`), `report_phase()` MUST perform identical input validation (`validate_report_inputs()`), Git lock checking (`_require_no_git_lock()`), upstream prerequisite checking, `state.json` atomic persistence, unidirectional `task-graph.md` rendering, and machine-readable `payload` formatting (`CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`, `PR_RESULT`).
   - Instead of emitting the worker `STOP TURN` banner, `report_phase()` MUST set `PhaseTransitionResult.banner = ""` and replace the trailing `{banner}` footer in `PhaseTransitionResult.message` with `CC_REPORT_CONTINUATION_NOTICE` (`ℹ️ Recorded in Command Center context. Continue active CC orchestration.`) so neither `res.banner`, `res.message`, nor CLI `stdout` contains `🛑 STOP TURN`, `STOP TURN`, or `Return to the Command Center`.
4. **Fail-Fast Validation & `--start --from-cc` Idempotency**:
   - Passing `--from-cc` alongside invalid inputs (invalid verdict, `--bypassed` with `FAIL`, `--start`, or non-Phase-6, orphan `--bypass-reason`, `NOT_RUN` with `PASS`, unmet upstream prerequisites, or active `.git/index.lock`) MUST fail fast identically (`StateValidationError` exit `2`, `GitLockError`/`StateConflictError` exit `1`) without mutating `state.json` or emitting either `STOP TURN` or `CC_REPORT_CONTINUATION_NOTICE`.
   - Passing `--from-cc` alongside `--start` (`agy-matt report <phase> --start --from-cc --feature <slug>`) MUST succeed cleanly with exit code `0` (preserving `start_phase()` behavior with zero `STOP TURN` banner).

Physical Testing Seam: `scripts/agy_matt/phase.py` (`report_phase`, `start_phase`, `format_stop_turn_banner`, `validate_report_inputs`), `scripts/agy_matt/cli.py` (`build_parser`, `_cmd_report`, `main`)

#### Scenario: [FROMCC-01] agy-matt report with --from-cc suppresses STOP TURN, emits CC continuation notice, and preserves state, task-graph, and payload parity
- GIVEN a feature workspace where Phase 5 `code-review PASS` has cleared and Phase 6 is `⏳ ready-for-audit`
- WHEN `agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <slug> --from-cc --root <ws>` executes (and when `report_phase(..., from_cc=True)` executes directly)
- THEN the CLI MUST exit `0` and `stdout` MUST contain `SECURITY_AUDIT_RESULT`, `verdict: PASS`, and `ℹ️ Recorded in Command Center context. Continue active CC orchestration.`
- AND `PhaseTransitionResult.banner` MUST equal `""`, and neither `stdout` nor `PhaseTransitionResult.message` may contain `🛑 STOP TURN`, `STOP TURN`, or `Return to the Command Center`
- AND `state.json` (`phases["6"].status == "⏭️ bypassed (0 attack surface files detected)"`, `phases["7"].status == "⏳ ready-for-pr"`, `activePhase == "pr"`) and rendered `task-graph.md` MUST be identical to the default `from_cc=False` transition

#### Scenario: [FROMCC-02] Default agy-matt report without --from-cc preserves mandatory STOP TURN banner including security-audit --bypassed Lean Bypass
- GIVEN a feature workspace where Phase 5 `code-review PASS` has cleared
- WHEN `agy-matt report security-audit PASS --bypassed --feature <slug> --root <ws>` and `agy-matt report pr PASS --feature <slug> --root <ws>` execute WITHOUT `--from-cc`
- THEN both CLI invocations MUST exit `0` and emit the exact `🛑 STOP TURN: Phase evaluation complete.` and `Return to the Command Center (CC) session to report this result.` banner verbatim without emitting `CC_REPORT_CONTINUATION_NOTICE`

#### Scenario: [ERR-FROMCC-01] Invalid arguments, NOT_RUN guard, unmet prerequisites, or active git lock with --from-cc fail fast without emitting continuation notice
- GIVEN a feature workspace invoked with `--from-cc` under: (a) invalid verdict `MAYBE`, (b) `code-review PASS --bypassed --from-cc`, (c) `code-review PASS --reviewer-status NOT_RUN --from-cc`, (d) `pr PASS --from-cc` before Phase 5/6 clearance, (e) an active `.git/index.lock`, (f) `security-audit --start --bypassed --from-cc`, OR (g) `security-audit PASS --bypass-reason "orphan" --from-cc`
- WHEN `agy-matt report ... --from-cc` executes
- THEN cases (a)–(c), (f), and (g) MUST exit `2` (`StateValidationError`, with `[ERR-REV-NOTRUN]` on case (c)) and cases (d)–(e) MUST exit `1` (`StateConflictError` / `GitLockError`)
- AND `state.json` MUST remain unmutated on disk and neither `stdout` nor `stderr` may emit `🛑 STOP TURN` or `ℹ️ Recorded in Command Center context.`

#### Scenario: [EDGE-FROMCC-01] --start --from-cc succeeds idempotently and from_cc=True works uniformly across code-review, security-audit, and pr for PASS and FAIL
- GIVEN a feature workspace with Phase 4 resolved
- WHEN executing `agy-matt report code-review --start --from-cc --feature <slug>`, `agy-matt report code-review FAIL --findings "Missing test" --from-cc --feature <slug>`, `agy-matt report code-review PASS --from-cc --feature <slug>`, `agy-matt report security-audit PASS --from-cc --feature <slug>`, and `agy-matt report pr PASS --from-cc --feature <slug>`
- THEN every invocation MUST exit `0`, update `state.json` and `task-graph.md` accurately (`fixLoopCount == 1` after FAIL, clean completion after PASS), emit the canonical machine-readable payload (`CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`, `PR_RESULT`), emit `ℹ️ Recorded in Command Center context. Continue active CC orchestration.` on every verdict report, and emit zero `STOP TURN` tokens across all five invocations

### Requirement: Lock-Free Read-Only Git Invariant and Throttled Git Activity Probing
All read-only Git subprocess invocations across `scripts/agy_matt/` (`scripts/agy_matt/spawner.py`, `scripts/agy_matt/phase.py`, `scripts/agy_matt/spec.py`, `scripts/agy_matt/state.py`, `scripts/agy_matt/cli.py`) and `scripts/internal/adaptive_gate.py` MUST enforce the **Lock-Free Read-Only Git Invariant** while leaving write Git invocations untouched, and `scripts/agy_matt/spawner.py` MUST upgrade its Git activity probe to NUL-delimited, `10.0s`-bounded, lazy throttled execution:
1. **Universal Read-Only Lock Suppression (`--no-optional-locks` + `GIT_OPTIONAL_LOCKS=0`)**:
   - Every read-only Git subprocess call MUST pass `"--no-optional-locks"` as the global option immediately after `"git"` (e.g., `["git", "--no-optional-locks", "status", ...]`) AND pass an isolated child environment mapping copying `os.environ` with `"GIT_OPTIONAL_LOCKS": "0"` (never mutating the parent process `os.environ`):
     - `scripts/agy_matt/spawner.py` (`_collect_git_activity_mtimes()`): `log -1 --format=%ct`, `status --porcelain -z -uall`.
     - `scripts/agy_matt/phase.py`: `_find_git_root()` (`rev-parse --show-toplevel`), `_has_git_head()` (`rev-parse --verify HEAD^{commit}`), `_is_detached_head()` (`symbolic-ref -q HEAD`), `_current_git_branch()` (`rev-parse --abbrev-ref HEAD`), `_resolve_base_branch()` (both `rev-parse --verify <ref>^{commit}` sites), `_get_scoped_commits()` (`log ... --format=%H%x1f%s%x1f%b%x1e`).
     - `scripts/agy_matt/spec.py`: `SpecCoverageChecker.check_coverage_string()` (`show HEAD~1:<rel_path>`) and read-only `_run_git()` calls in `run_spec_preflight()` (`branch --show-current`, `status --porcelain -z -uall`, `rev-parse --git-dir`, `rev-parse --git-common-dir`, `show-ref --verify --quiet ...`, `for-each-ref ...`, `diff --cached --name-only -z`).
     - `scripts/agy_matt/state.py`: `_is_git_repo()` (`rev-parse --is-inside-work-tree`), `normalize_commit_sha()` (`rev-parse --verify <ref>^{commit}`), `_detect_git_branch()` (`rev-parse --abbrev-ref HEAD`).
     - `scripts/agy_matt/cli.py`: `_detect_branch()` (`rev-parse --abbrev-ref HEAD`).
     - `scripts/internal/adaptive_gate.py`: `is_schema_modified()` (`status --porcelain -- prisma/schema.prisma schema.prisma`), `_has_dirty_source_files()` (`status --porcelain`), `check_unsignaled_ticket_commits()` (aliased as `handle_stop()`, covering `rev-parse HEAD`, `log -1 --format=%B`, `rev-parse --abbrev-ref HEAD`).
   - **Write Command Exclusion**: Write Git commands—specifically `git clone` in `scripts/agy_matt/updater.py` (`fetch_bundle_to_staging()`) and `checkout`, `add`, `commit` in `scripts/agy_matt/spec.py` (`_run_git()` / `run_spec_preflight()`)—MUST NOT pass `--no-optional-locks` and MUST NOT inject `GIT_OPTIONAL_LOCKS=0`. In `scripts/agy_matt/spec.py`, `_run_git(repo_root: Path, *args: str, read_only: bool | None = None)` MUST honor an explicit `bool` `read_only` override directly, and when `read_only is None` classify `is_read_only = bool(args) and (args[0] in {"status", "log", "rev-parse", "symbolic-ref", "show", "show-ref", "for-each-ref", "diff"} or args[:2] == ("branch", "--show-current"))`. When `is_read_only` is `True`, execute `["git", "--no-optional-locks", *args]` with `env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}`; when `False` (`checkout`, `add`, `commit`, or empty `args`), execute `["git", *args]` with default `env=None`.
2. **NUL-Delimited `git status` & Raised `10.0s` Timeout (`scripts/agy_matt/spawner.py`, `scripts/agy_matt/__init__.py`)**:
   - Export typed constants `DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS: float = 10.0` and `DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS: float = 15.0` in `scripts/agy_matt/spawner.py` (`__all__`) and re-export in `scripts/agy_matt/__init__.py` (`__all__`).
   - `_collect_git_activity_mtimes()` MUST run `["git", "--no-optional-locks", "log", "-1", "--format=%ct"]` and `["git", "--no-optional-locks", "status", "--porcelain", "-z", "-uall"]`, both with `timeout=DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS` (`10.0`s) and `env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}`. On unborn HEAD (`git log -1` non-zero exit), degrade silently and continue to `git status`.
   - Reuse existing `_parse_porcelain_z` from `scripts/agy_matt/spec.py` (avoiding duplicate NUL parsers) to parse `status --porcelain -z -uall` into `(xy, path, orig_path)` tuples: for renames/copies (`"R" in xy or "C" in xy`, e.g., `R  new\0old\0`, `RM new\0old\0`, `C  new\0old\0`), consume and discard `orig_path` and stat only the destination `path`; for deleted entries (` D`, `D `) whose target no longer exists on disk, skip silently without raising; for modified/added/untracked (` M`, `M `, `A `, `??`), stat `path` directly. Skip `.scratch` / `.scratch/...` entries, enforce workspace **Path Confinement Invariant** via existing `resolve_confined_path(ws_root, path, must_exist=False, allow_equal=False)` (catching `PathConfinementError`/`OSError` to reject `..`, NUL bytes, or symlinks escaping `ws_root.resolve()`), handle paths containing spaces, quotes, or non-ASCII characters verbatim without C-quoting mangling, and record the freshest valid file mtime `<= now + 1.0` (clipped to `now`).
3. **Backward-Compatible `include_git` Parameter & Lazy 15-Second Throttling (`scripts/agy_matt/spawner.py`)**:
   - Extend `probe_worker_activity()` with an additive keyword-only parameter `include_git: bool = True` (preserving 100% backward compatibility for direct callers and unit tests). When `include_git=False`, `probe_worker_activity()` MUST NOT invoke `_collect_git_activity_mtimes()` or spawn any `git` subprocess.
   - Inside `run_multi_wave_loop()`, maintain `last_git_probe_at: dict[str, float] = {}` alongside `active_started_at` / `last_heartbeat_at` (cleaning up `last_git_probe_at.pop(tracked_tid, None)` whenever a ticket leaves `active_wait_set`). `_monitor_active_tickets()` MUST evaluate cheap O(1)/bounded signals first (`probe_worker_activity(..., now=now_mon, include_git=False)`) using `now_mon = float(clock())` and invoke `git` probing (`include_git=True`) ONLY when ALL three conditions hold:
     - (a) the poll tick is NOT inside the `except GitLockError:` deferral branch (`allow_git_probe=True`),
     - (b) the cheap probe reports `inactivity_seconds >= DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS` (`15.0`s), AND
     - (c) either `tid not in last_git_probe_at` OR `(now_mon - last_git_probe_at[tid]) >= DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS` (`15.0`s).
   - Whenever `include_git=True` executes for `tid`, record `last_git_probe_at[tid] = now_mon` unconditionally (even if `git` times out, fails, or finds no changes, preventing 2-second retry storms) and use the refreshed `ActivityProbeResult` for stall evaluation and heartbeat formatting. On `except GitLockError:` deferral ticks (`allow_git_probe=False`), NEVER invoke `include_git=True` and NEVER mutate `last_git_probe_at`.

Physical Testing Seam: `scripts/agy_matt/spawner.py`, `scripts/agy_matt/phase.py`, `scripts/agy_matt/spec.py`, `scripts/agy_matt/state.py`, `scripts/agy_matt/cli.py`, `scripts/agy_matt/updater.py`, `scripts/agy_matt/__init__.py`, `scripts/internal/adaptive_gate.py`

#### Scenario: [LOCKFREE-01] All read-only Git subprocess invocations across agy_matt and adaptive_gate pass --no-optional-locks and GIT_OPTIONAL_LOCKS=0 while write commands remain untouched
- GIVEN a temporary Git workspace exercised via public seams across `spawner.py` (`probe_worker_activity`), `phase.py` (`reconcile_feature`), `spec.py` (`run_spec_preflight`, `SpecCoverageChecker.check_coverage_string`), `state.py` (`normalize_commit_sha`, `resolve_feature_dir`), `cli.py` (`main(["status", ...])` / bootstrap), and `adaptive_gate.py` (`is_schema_modified`, `resolve_verification_runner`, `check_unsignaled_ticket_commits`) with `subprocess.run` calls captured at the external OS boundary
- WHEN every read-only Git inspection executes across those 6 modules
- THEN every single read-only `git` command vector MUST begin with `["git", "--no-optional-locks", <subcommand>, ...]` AND pass `env["GIT_OPTIONAL_LOCKS"] == "0"` in the subprocess environment
- AND zero read-only inspections may mutate parent `os.environ` or create `.git/index.lock` on disk

#### Scenario: [LOCKFREE-02] NUL-delimited git status --porcelain -z -uall handles spaced, quoted, renamed, copied, untracked, and deleted paths with 10.0s subprocess timeout
- GIVEN a Git workspace containing a modified file whose path includes spaces and quotes (`src/my file "quoted".py`), a renamed file (`R  new name.py\0old name.py\0`), a copied file (`C  copy name.py\0src orig.py\0`), an untracked nested file (`?? nested/new.py\0`), and a deleted file (` D gone.py\0`) updated `5` seconds before `now`
- WHEN `probe_worker_activity(..., include_git=True)` inspects the workspace
- THEN `_collect_git_activity_mtimes()` MUST invoke `git --no-optional-locks log -1 --format=%ct` and `git --no-optional-locks status --porcelain -z -uall` both with `timeout=DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS` (`10.0`)
- AND reusing `_parse_porcelain_z`, the parser MUST stat modified/untracked files and rename/copy destinations accurately without misinterpreting consumed `orig_path` tokens, skip deleted files silently, and return the fresh `git` mtime

#### Scenario: [LOCKFREE-03] run_multi_wave_loop throttles git status probing when cheap probes are fresh (< 15s) or within the 15s cooldown and cleans up resolved tickets while preserving include_git=True default
- GIVEN an active `in-progress` Ticket `01` monitored inside `run_multi_wave_loop()` across poll ticks at `t=0s` (transcript updated at `t=0s`, inactivity `0s < 15s`), `t=20s` (inactivity `20s >= 15s`, first git probe), `t=24s` (inactivity `24s >= 15s`, `4s` since last git probe `< 15s`), and `t=36s` (inactivity `36s >= 15s`, `16s` since last git probe `>= 15s`), followed by Ticket `01` resolving and leaving `active_wait_set`, alongside a direct call `probe_worker_activity(feature_dir, "01", started_at=0.0, now=100.0)` omitting `include_git`
- WHEN `run_multi_wave_loop()` runs those poll ticks and direct `probe_worker_activity()` executes
- THEN `run_multi_wave_loop()` MUST skip `git status` at `t=0s` (cheap probe `< 15s` old), invoke `git status` at `t=20s` (recording `last_git_probe_at["01"] = 20.0`), skip `git status` at `t=24s` (within `15s` cooldown), invoke `git status` again at `t=36s`, and evict `"01"` from `last_git_probe_at` once Ticket `01` leaves `active_wait_set`
- AND the direct `probe_worker_activity()` call omitting `include_git` MUST default to `include_git=True` and continue collecting Git activity for full backward compatibility

#### Scenario: [ERR-LOCKFREE-01] Write Git commands never receive --no-optional-locks, unborn HEAD degrades cleanly, and timed-out or failing Git probes respect the 15s cooldown
- GIVEN (a) `updater.py#fetch_bundle_to_staging()` falling back to `git clone --depth 1 --branch ...`, (b) `spec.py#run_spec_preflight()` executing `git checkout -b feat/<slug>`, `git add`, and `git commit`, (c) a fresh Git repository with unborn HEAD (`git log -1` exiting `128`) and an untracked modified file, AND (d) `run_multi_wave_loop()` when `git status` raises `subprocess.TimeoutExpired` at `t=20s` followed by a tick at `t=24s`
- WHEN each operation executes
- THEN `git clone` in `updater.py` and `checkout` / `add` / `commit` in `spec.py` MUST NOT pass `--no-optional-locks` or set `GIT_OPTIONAL_LOCKS=0`
- AND case (c) MUST catch the non-zero `git log` silently and still return the untracked file's mtime from `git status`, while case (d) MUST catch `TimeoutExpired` silently AND still record `last_git_probe_at[tid] = 20.0` so the `t=24s` tick does not trigger a 2-second retry storm

#### Scenario: [EDGE-LOCKFREE-01] .scratch exclusions, escaping paths, and non-Git directory fallback preserve confinement and parent environment isolation
- GIVEN (a) a Git workspace where only `.scratch/<slug>/temp.txt` and a symlink escaping `ws_root` appear in `git status --porcelain -z -uall`, AND (b) a non-Git workspace directory (no `.git` entry) with an updated source file outside `.scratch/`
- WHEN `probe_worker_activity(..., include_git=True)` executes in both workspaces while `"GIT_OPTIONAL_LOCKS"` is absent from parent `os.environ`
- THEN case (a) MUST ignore `.scratch/` entries and reject escaping symlinks without counting external file mtimes
- AND case (b) MUST fall back cleanly to the bounded directory walk excluding `.scratch`/`.git`/`excluded_dir`, while `"GIT_OPTIONAL_LOCKS"` remains absent from parent `os.environ`

### Requirement: Subagent-Aware and Seam-Aware Multi-Layer Activity Probing
The multi-wave tab spawner (`scripts/agy_matt/spawner.py`), package exports (`scripts/agy_matt/__init__.py`), and unified CLI (`scripts/agy_matt/cli.py`) MUST extend **Inactivity-Based Stall Detection** in `probe_worker_activity()` with **Subagent-Aware Activity Probing** and **Direct O(1) Seam & Sibling Artifact Probing** while strictly preserving `DEFAULT_STALL_TIMEOUT_SECONDS = 600` and verbatim `format_progress_heartbeat()` output (`[EDGE-CCSYNC-01]`):
1. **Exported Probing Constants & Single-Source Stall Timeout Wiring (`scripts/agy_matt/spawner.py`, `scripts/agy_matt/cli.py`, `scripts/agy_matt/__init__.py`)**:
   - Export typed constants `DEFAULT_SUBAGENT_MAX_DEPTH: int = 2`, `DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES: int = 10 * 1024 * 1024` (`10 MiB`), and `DEFAULT_SEAM_SIBLING_SCAN_LIMIT: int = 200` in `scripts/agy_matt/spawner.py` (`__all__`) and re-export in `scripts/agy_matt/__init__.py` (`__all__`).
   - Retain `DEFAULT_STALL_TIMEOUT_SECONDS: int = 600` unchanged and wire `scripts/agy_matt/cli.py#build_parser` (`p_spawn`'s `--stall-timeout` default and help text) directly to `DEFAULT_STALL_TIMEOUT_SECONDS` imported from `.spawner` instead of duplicating literal `600`.
   - Preserve `format_progress_heartbeat()` output verbatim: `[PROGRESS] Ticket <NN> | stage=<stage> | last_tool=<N>s ago | elapsed=<M>m` (never appending `src=<source>`).
2. **Child Subagent Transcript Probing (`source="subagent_transcript"`, Depth `<= 2`)**:
   - When `probe_worker_activity()` resolves a readable parent `transcript_path`, perform a bounded **head scan from byte offset `0`** opened in binary mode (`"rb"`), reading at most `DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES` (`10 * 1024 * 1024` bytes) per transcript file (never reading tail offsets or reading beyond the cap). If the file exceeds `DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES` and the bounded slice terminates mid-line (`not raw.endswith(b"\n")`), discard the truncated trailing partial line after the last `b"\n"`; decode bytes as UTF-8 with `errors="replace"` so a corrupt byte on an unrelated line never aborts valid JSONL records, and skip malformed JSON lines silently.
   - Extract child `conversationId` values **strictly** from valid JSONL object lines where:
     - `record.get("type") == "GENERIC"`, AND
     - `isinstance(record.get("content"), str)` and `"Created the following subagent:"` appears in `content`, AND
     - Decoding the JSON object beginning at the first `"{"` after `"Created the following subagent:"` (via `json.JSONDecoder().raw_decode`) yields a `dict` with a non-empty string `"conversationId"`.
   - Ignore random UUIDs appearing in plain prose, `PLANNER_RESPONSE` text, tool outputs outside `type == "GENERIC"`, or malformed JSON snippets.
   - Resolve every extracted child ID strictly via existing `resolve_transcript_path(child_cid, app_data_dir=app_data_dir)` (enforcing the **Path Confinement Invariant**: rejecting `..`, `/`, `\`, NUL bytes, invalid IDs, and symlinks escaping `<app_data_dir>/brain/`).
   - Perform cycle-safe **breadth-first (BFS)** traversal (tracking `visited_ids` seeded with the parent `conversation_id` and `visited_paths` seeded with resolved parent `transcript_path` so shared descendants are always discovered at minimum hop distance) up to `DEFAULT_SUBAGENT_MAX_DEPTH` (`2` hops: scan depth `0` to discover Level-1 depth `1`, scan depth `1` to discover Level-2 depth `2`, stat depth `1..2` only; never scanning depth `>= 2` or statting depth `>= 3`).
   - Record the freshest valid mtime (`<= now + 1.0`, clipped to `now`) across all reachable confined child transcripts at depth `1..2` as candidate source `"subagent_transcript"`. Degrade silently on missing, unreadable (`PermissionError`/`EACCES`), corrupt, cyclic, or oversized files.
3. **Direct O(1) Seam & Sibling Artifact Probing (`source="seam"`)**:
   - Resolve the active ticket's `**Seam:**` file path reusing existing `scripts/agy_matt/spawner.py` helpers: attempt `load_state(base_dir)` (catching `StateError`/`FileNotFoundError`/`OSError`) and call existing `_get_ticket_seam_file(base_dir, state, tid, ws_root)`; if `state.json` is unavailable, corrupt, or omits `tid`, fall back to `_resolve_ticket_file(base_dir, tid)` with `strip_fenced_code_blocks` + `SEAM_LINE_RE` + `_extract_seam_file_path(raw_seam, ws_root)`. If the extracted seam string is empty, return `None` cleanly.
   - Enforce strict workspace **Path Confinement Invariant** via existing `resolve_confined_path(ws_root, seam_rel, must_exist=False, allow_equal=False)` (catching `PathConfinementError`/`OSError` -> return `None` with zero external stats and zero sibling scans): rejects empty seams, NUL bytes, `..` traversal, absolute paths outside `ws_root`, and symlinks whose `.resolve()` escapes `ws_root.resolve()`.
   - Always stat the confined seam target file itself first (if it exists as a regular file, independently of the sibling cap). Whether the seam target already exists or is a not-yet-created greenfield file, inspect `seam_path.parent` if and only if `seam_path.parent` exists as a directory, resolves inside `ws_root.resolve()` (including `seam_path.parent == ws_root.resolve()` for repo-root seams), and is neither `.git`/`.scratch` nor nested beneath `.git`/`.scratch`:
     - Read entries via non-recursive `os.scandir(parent_resolved)` sorted lexicographically ascending by `entry.name` for deterministic behavior across filesystems.
     - Skip the seam target itself (already stat'd), subdirectories, entries whose `name.startswith(".")` (excluding all dotfiles, `.git`, and `.scratch`), and any symlink whose `.resolve()` escapes `ws_root.resolve()`.
     - Stat at most `DEFAULT_SEAM_SIBLING_SCAN_LIMIT` (`200`) direct sibling regular files to keep filesystem `stat()` I/O strictly O(1).
   - Record the freshest valid mtime (`<= now + 1.0`, clipped to `now`) across the seam target and scanned direct siblings as candidate source `"seam"`, detecting in-place edits and `.gitignore`d sibling build artifacts (such as `.ex4` binaries) without spawning `git status`.
4. **Deterministic `_SOURCE_PRIORITY` Ordering**:
   - Tie-break equal freshest mtimes strictly using:
     `"transcript.jsonl": 8`, `"subagent_transcript": 7`, `"execution-state.json": 6`, `"state.json": 5`, `"stage1": 4`, `"ticket": 3`, `"seam": 2`, `"git": 1`, `"started_at": 0`.

Physical Testing Seam: `scripts/agy_matt/spawner.py` (`probe_worker_activity`, `resolve_transcript_path`, `format_progress_heartbeat`, `run_multi_wave_loop`, `DEFAULT_STALL_TIMEOUT_SECONDS`), `scripts/agy_matt/cli.py` (`build_parser`), `scripts/agy_matt/__init__.py`

#### Scenario: [SUBPROBE-01] Child subagent transcript probing detects Level-1 and Level-2 subagent activity and prevents false STALL_DETECTED while parent transcript is silent
- GIVEN an active `in-progress` Ticket `02` whose parent `transcript.jsonl` has been silent for `700` seconds (`> 600s` stall threshold) and contains a `type: "GENERIC"` JSONL record with `content` `"Created the following subagent:\n{\"conversationId\": \"child-lvl1-uuid\"}"`, where `child-lvl1-uuid`'s transcript spawns a Level-2 child `"child-lvl2-uuid"` whose `transcript.jsonl` was updated `15` seconds ago
- WHEN `probe_worker_activity()` and `run_multi_wave_loop()` evaluate worker liveness
- THEN `probe_worker_activity()` MUST resolve both confined child transcripts up to depth `2`, return `source == "subagent_transcript"` with `inactivity_seconds == 15.0`
- AND `run_multi_wave_loop()` MUST emit `[PROGRESS] Ticket 02 | stage=... | last_tool=15s ago | elapsed=...m` and MUST NOT trigger `[STALL_DETECTED]`

#### Scenario: [SEAMPROBE-01] Direct O(1) seam and sibling artifact probing detects in-place seam edits and gitignored build outputs without invoking git status
- GIVEN an active `in-progress` Ticket `02` in a Git workspace whose `**Seam:**` declares `src/indicators/ind_fibo.mq4#OnCalculate`, where `.gitignore` ignores `*.ex4`, and a compiled sibling artifact `src/indicators/ind_fibo.ex4` (or the seam target itself) was written `8` seconds ago while parent `transcript.jsonl` and `state.json` are `650` seconds old
- WHEN `probe_worker_activity(..., include_git=False)` evaluates worker liveness
- THEN `probe_worker_activity()` MUST return `source == "seam"` with `inactivity_seconds == 8.0` without spawning any `git` subprocess
- AND when `run_multi_wave_loop()` evaluates the ticket, the fresh `< 15s` `"seam"` signal MUST bypass redundant `git status` invocation altogether

#### Scenario: [SUBPROBE-02] Deterministic _SOURCE_PRIORITY tie-breaking, shared DEFAULT_STALL_TIMEOUT_SECONDS wiring in cli.py, and verbatim heartbeat format preserved
- GIVEN (a) a worker whose `transcript.jsonl`, `subagent_transcript`, `execution-state.json`, `state.json`, `stage1`, `ticket`, `seam`, and `git` timestamps tie at identical mtime `t=1000.0` (tested pairwise down the ladder), (b) `cli.py#build_parser()` inspecting the `spawn` subparser's `--stall-timeout` default, AND (c) `format_progress_heartbeat()` called with `source="subagent_transcript"` or `source="seam"`
- WHEN each seam executes
- THEN `probe_worker_activity()` MUST break ties strictly in priority order `transcript.jsonl > subagent_transcript > execution-state.json > state.json > stage1 > ticket > seam > git > started_at`
- AND `cli.py`'s `p_spawn` `--stall-timeout` default MUST equal `DEFAULT_STALL_TIMEOUT_SECONDS` (`600`) imported from `scripts/agy_matt/spawner.py` (never diverging), and `format_progress_heartbeat()` MUST emit verbatim `[PROGRESS] Ticket <NN> | stage=<stage> | last_tool=<N>s ago | elapsed=<M>m` without appending `src=`

#### Scenario: [ERR-SUBPROBE-01] Path traversal, escaping symlinks, non-GENERIC UUID prose, corrupt JSONL, unreadable child transcripts, cyclic subagent graphs, and oversized transcripts degrade safely
- GIVEN a parent `transcript.jsonl` containing (a) a `type: "GENERIC"` subagent record with traversal ID `"../../etc/passwd"` and an escaping symlink inside `<app_data_dir>/brain/`, (b) a `type: "PLANNER_RESPONSE"` prose line mentioning `"Created the following subagent:\n{\"conversationId\": \"decoy-uuid\"}"`, (c) truncated corrupt JSON lines and an unreadable (`PermissionError`) child transcript, (d) a cyclic pair where child A references parent/child A, AND (e) a `> 10 MiB` transcript with a subagent record located past the `10 MiB` head-scan cap (plus a corrupt `state.json` alongside a valid ticket markdown `**Seam:**` file)
- WHEN `probe_worker_activity()` executes
- THEN traversal IDs and escaping symlinks MUST be rejected by `resolve_transcript_path()`, decoy UUIDs outside `type == "GENERIC"` MUST be ignored, cycles MUST terminate without infinite recursion, corrupt lines and unreadable child transcripts MUST degrade silently, head reads MUST stop cleanly at `DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES` (`10 MiB`) ignoring any truncated trailing line, and corrupt `state.json` MUST fall back cleanly to the ticket markdown `**Seam:**` without crashing

#### Scenario: [EDGE-SUBPROBE-01] Depth > 2 grandchildren are ignored, sibling scan deterministically sorts and caps at 200 entries, greenfield/repo-root seams work safely, and escaping seam symlinks are rejected
- GIVEN (a) a 3-hop subagent chain (parent depth `0` -> L1 depth `1` -> L2 depth `2` -> L3 depth `3`) where only L3 was updated `2` seconds ago, (b) a seam parent directory containing `250` sibling files (`s000.txt`..`s249.txt`) plus a hidden `.secret` dotfile modified `1` second ago and the seam target itself modified `4` seconds ago, (c) a greenfield ticket whose `**Seam:**` targets `src/new_mod.py` (not yet created on disk) while sibling `src/helper.py` was updated `6` seconds ago, and a repo-root seam `app.py` (whose parent is `ws_root` alongside `.git`/`.scratch`), AND (d) a ticket whose `**Seam:**` points to `../../outside.py`, a missing seam/parent directory, or a symlink escaping `ws_root`
- WHEN `probe_worker_activity(..., include_git=False)` evaluates all four cases
- THEN case (a) MUST NOT traverse or stat depth `3` (`L3`)
- AND case (b) MUST skip `.secret` (and `.git`/`.scratch`), deterministically sort entries by `entry.name` ascending and bound sibling `stat()` calls to at most `DEFAULT_SEAM_SIBLING_SCAN_LIMIT` (`200`), and always include the seam target's own `4s`-old mtime
- AND case (c) MUST detect `src/helper.py` (`6s` ago) for the greenfield seam and stat repo-root `app.py` while skipping `.git`/`.scratch`/dotfiles
- AND case (d) MUST reject escaping seam paths/symlinks and non-existent parent directories cleanly without statting outside `ws_root` or raising an exception

### Requirement: Sandbox-Native Python Verification Guidance in Ticket Generation
The ticket decomposition runbook (`skills/to-tickets/SKILL.md`) and both ticket templates (`skills/to-tickets/resources/ticket-template-local.md` and `skills/to-tickets/resources/ticket-template-github.md`) MUST extend Upstream Ticket Generation Standards (`[UP-01]`) with concise, sandbox-native Python verification guidance so generated `**Verification:**` commands execute reliably under Antigravity's standard sandbox (`BypassSandbox: false`):
1. **Sandbox-Native Python Verification Preference (`[UP-01]`)**:
   - `skills/to-tickets/SKILL.md` (`[UP-01]` under Core Invariants §5) and both `skills/to-tickets/resources/ticket-template-local.md` and `skills/to-tickets/resources/ticket-template-github.md` (`**Verification:**` metadata placeholder) MUST prefer sandbox-native Python test commands that do not write to `~/.local/share/uv/`:
     - `python3 -m unittest discover -s <dir> -p "test_*.py" -k "<tag>"`
     - `.venv/bin/pytest <file> -k "<tag>" --maxfail=1`
     - `python3 -m pytest <file> -k "<tag>" --maxfail=1`
   - Explicitly warn against emitting bare `uv run pytest` (which fails under `BypassSandbox: false` when writing cache/tool files under `~/.local/share/uv/`), instructing that whenever `uv` is unavoidable the command MUST prefix `UV_CACHE_DIR=/tmp/uv-cache`.
2. **Existing Structural & Contract Parity**:
   - All existing `[UP-01]`, `[UP-02]`, `[UP-03]`, `[OWN-01]`, `[SEAM-MUTEX-01]`, `[CLONE-01]`, `Cohesive Slice Sizing`, `Model Tier`, `#symbol` concrete seam anchors, targeted `-t`/`-k` selector mandates, whole-suite prohibition, `## Completion Protocol`, and `skills/to-tickets/SKILL.md <= 24,000` body bytes MUST remain 100% intact and pass `./scripts/verify-plugin-integrity.sh` with zero errors.

Physical Testing Seam: `skills/to-tickets/SKILL.md`, `skills/to-tickets/resources/ticket-template-local.md`, `skills/to-tickets/resources/ticket-template-github.md`, `scripts/internal/verify_integrity.py`

#### Scenario: [PYVERIFY-01] to-tickets SKILL.md and both ticket templates recommend sandbox-native Python verification commands over bare uv run pytest
- GIVEN `skills/to-tickets/SKILL.md`, `skills/to-tickets/resources/ticket-template-local.md`, and `skills/to-tickets/resources/ticket-template-github.md`
- WHEN the `[UP-01]` `**Verification:**` guidance in all three files is inspected
- THEN all three files MUST prefer sandbox-native Python test invocations (`python3 -m unittest`, `.venv/bin/pytest`, or `python3 -m pytest`) with targeted `-k` selectors and explicitly advise against bare `uv run pytest` (specifying `UV_CACHE_DIR=/tmp/uv-cache` when `uv` is unavoidable)

#### Scenario: [ERR-PYVERIFY-01] Integrity validators reject regressions to missing template contracts or oversized skill bodies while passing with new Python guidance
- GIVEN the updated `skills/to-tickets/SKILL.md`, `skills/to-tickets/resources/ticket-template-local.md`, and `skills/to-tickets/resources/ticket-template-github.md`
- WHEN `FrontmatterValidator.validate_skill()`, `ManifestValidator.validate_ticket_templates()`, `LinkIntegrityValidator.validate_all()`, and `./scripts/verify-plugin-integrity.sh` execute
- THEN all integrity checks MUST pass with exit code `0`, confirming `skills/to-tickets/SKILL.md` body stays `<= 24,000` bytes and retains `[UP-01]`, `[UP-02]`, `[UP-03]`, `[CLONE-01]`, `#symbol` seams, `Model Tier`, and `## Completion Protocol`

#### Scenario: [EDGE-PYVERIFY-01] UV_CACHE_DIR=/tmp/uv-cache escape hatch preserves targeted -k/-t filtering and bans whole-suite runners
- GIVEN a Python repository where `uv` is the only installed test launcher
- WHEN an agent follows the `[UP-01]` `**Verification:**` contract in `skills/to-tickets/SKILL.md` and the ticket templates
- THEN the guidance MUST require both `UV_CACHE_DIR=/tmp/uv-cache` AND a targeted file/scenario selector (`-k "<tag>" --maxfail=1`), continuing to prohibit broad repository-wide test commands
