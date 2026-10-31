# Spec: Multi-Perspective 'Design It Twice' Architecture Swarm

Domain: improve-codebase-architecture
Status: ready-for-agent

## Context & Motivation
Architectural module design and structural refactoring under the `/improve-codebase-architecture` skill represent high-leverage activities in autonomous software engineering. John Ousterhout's foundational principle in *A Philosophy of Software Design* emphasizes **"Design It Twice"**: never settle on the first design that comes to mind, as the initial thought is almost always shallow, biased toward familiar patterns, or blind to critical edge cases.

In autonomous agent environments, monolithic architecture reviews suffer from four compounding failure modes:
1. **Premature Convergence & First-Idea Anchoring**: An agent tasked with designing an interface or refactoring a shallow wrapper invariably anchors to the most obvious pattern (typically a thin facade or simple pass-through function), declaring premature victory without exploring competing paradigms.
2. **Context Window Flooding from Exploratory Scans**: Running repository-wide AST scans, inspecting call sites across dozens of files, and generating multiple interface variations inside a single conversation thread consumes 30,000+ tokens rapidly, inducing premature auto-compaction and wiping out original architectural constraints.
3. **Absence of Adversarial Stress-Testing**: Monolithic proposals lack critical cross-examination. Edge-case failure modes, leaky implementation details, and clumsy call-site ergonomics are only discovered during implementation or code review when rework is costly.
4. **Caller Blast Radius Neglect**: Redesigning a public module boundary frequently alters signatures across many call sites. Without explicit migration planning, downstream implementation workers either stall or resort to fragmented, error-prone manual edits across the codebase.

Codified in [ADR 0039](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0039-multi-perspective-design-it-twice-architecture-swarm.md) and aligned with the swarm paradigms of [ADR 0031](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md), [ADR 0032](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0032-evaluation-phase-resilience-and-ephemeral-remediation.md), [ADR 0034](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0034-adversarial-spec-auditor-and-seam-verification.md), [ADR 0035](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md), and [ADR 0038](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0038-three-stage-ephemeral-bug-isolator-and-falsification-engine.md), this specification establishes the **Multi-Perspective 'Design It Twice' Architecture Swarm**, the **Architecture Workspace Contract (`.scratch/architecture/<module-slug>/`)**, **Dual Architecture Execution Scopes**, **Caller Blast Radius & Prescriptive Codemod Recipe**, and the **Deterministic 4-Tier Double-Verification Gate** within `/improve-codebase-architecture`. The primary conversation thread acts strictly as a lean Pipeline Coordinator delegating heavy exploratory and critique work across pristine ephemeral subagents, ensuring zero monolithic interface drafting in the primary session, bounded chat summaries ($\le 15$ lines), and deterministic phase handoffs.

---

## Requirements
### Requirement: Three-Stage Ephemeral Architecture Swarm Pipeline
The `/improve-codebase-architecture` skill and subagent orchestration engine SHALL operate as a Three-Stage Ephemeral Swarm where module deepening is decoupled into Stage 1 (Parallel Multi-Archetype Exploration - Pass 1), Stage 2 (Adversarial Cross-Examination - Pass 2), and Stage 3 (Synthesis & Codemod Migration Assessment), coordinated by the primary session without monolithic interface drafting or context window flooding.

#### Scenario: [SWARM-01] Multi-archetype parallel generation
- GIVEN a module boundary selected for architectural deepening
- WHEN the coordinator initiates Stage 1 of the Design It Twice swarm
- THEN the coordinator dispatches 2 to 3 ephemeral `design-explorer` subagents concurrently (`Workspace: "inherit"`, `Model: "pro"`)
- AND each subagent receives an explicit, contrasting Archetypal Design Brief (Variant A: Minimalist Deep Module, Variant B: Extensible Builder / Composable Pipeline, Variant C: Common-Path Zero-Config)
- AND each worker independently explores the problem space without seeing rival briefs
- AND each worker persists a complete self-contained interface proposal to `.scratch/architecture/<module-slug>/proposals/variant-[a|b|c].md`

#### Scenario: [SWARM-02] Ephemeral context isolation and clean conversation boundaries
- GIVEN Stage 1 workers have completed their proposal writes
- WHEN the coordinator advances to Stage 2 (Adversarial Cross-Examination) and Stage 3 (Synthesis)
- THEN each stage dispatches fresh subagent instances with clean context windows (0 prior tokens)
- AND subagent conversation IDs from Stage 1 are strictly prohibited from being reused via `send_message` in subsequent stages ([EPHM-02])
- AND the primary coordinator chat context remains lean (< 15,000 tokens), preventing Antigravity auto-compaction amnesia

#### Scenario: [SWARM-03] Adversarial cross-critique dispatch across rival archetypes
- GIVEN variant proposals generated on disk in Stage 1
- WHEN the coordinator executes Stage 2 (Adversarial Cross-Examination)
- THEN the coordinator cross-dispatches rival proposals to fresh subagents using the standardized Subagent Critique Brief
- AND each worker audits the rival design against three vulnerability axes: Edge-Case Failure Modes, Call-Site Cognitive Friction, and Leaky Abstractions
- AND each worker evaluates the rival design against the Deletion Test and Two-Adapter Law
- AND workers persist structured critique markdown files directly to `.scratch/architecture/<module-slug>/critiques/`

#### Scenario: [SWARM-04] Optimal hybrid design synthesis and debate matrix generation
- GIVEN completed proposals in `proposals/` and critiques in `critiques/`
- WHEN Stage 3 (Synthesis Worker) executes
- THEN the worker compiles the Cross-Examination Debate Matrix contrasting all variants across interface surface width, hidden complexity, adversarial vulnerabilities, and counter-defenses into `.scratch/architecture/<module-slug>/debate-matrix.md`
- AND the worker synthesizes an opinionated optimal hybrid design capturing the strengths of multiple archetypes (such as a Common-Path convenience entry point layered over a Minimalist deep core)
- AND the worker renders the visual Before/After HTML report (`report.html`) utilizing `templates/report-template.html` and `templates/report-tokens.css`

#### Scenario: [ERR-SWARM-01] Subagent failure and timeout circuit breaker handling
- GIVEN a Stage 1 or Stage 2 subagent that times out, encounters an execution crash, or fails to emit structured output within 120 seconds
- WHEN the coordinator monitors background task completion
- THEN the coordinator trips the subagent circuit breaker, logging a structured failure event
- AND if at least 2 distinct variant proposals have successfully persisted to disk, the coordinator proceeds to Stage 2 and Stage 3 with the surviving variants
- AND if fewer than 2 variants succeed, the coordinator aborts with an actionable error and halts rather than proceeding with a single biased monolithic proposal

#### Scenario: [ERR-SWARM-02] Monolithic interface drafting prohibition in primary session
- GIVEN the primary session operating as the Pipeline Coordinator
- WHEN an architectural deepening request is processed
- THEN the coordinator is strictly prohibited from drafting concrete TypeScript interface signatures or module implementations directly in the primary conversation
- AND if monolithic interface drafting is attempted in the primary session, the invariant validator rejects the action and forces delegation to Stage 1 `design-explorer` subagents

#### Scenario: [ERR-SWARM-03] Malformed subagent proposal payload and schema validation failure
- GIVEN a Stage 1 `design-explorer` subagent that completes execution but emits malformed JSON or omits mandatory sections from the 5-section proposal schema
- WHEN the coordinator receives the proposal via `send_message` and validates its structure
- THEN the schema validator rejects the payload and marks the variant as structurally invalid
- AND if at least 2 other valid variant proposals exist on disk, the coordinator drops the invalid proposal and advances to Stage 2 with the surviving variants
- AND if fewer than 2 valid proposals remain, the coordinator halts the swarm with exit code 1, reporting the exact schema validation failure without guessing or accepting partial definitions

#### Scenario: [EDGE-SWARM-01] Two-variant minimum degradation on constrained modules
- GIVEN a highly constrained or specialized utility module where a third archetype (e.g. Common-Path Zero-Config) is semantically inapplicable
- WHEN the coordinator configures the Stage 1 archetypal design briefs
- THEN the coordinator adapts the swarm configuration to dispatch exactly 2 contrasting archetypes (Variant A: Minimalist Deep Module and Variant B: Extensible Pipeline)
- AND Stage 2 cross-examination pairs the two variants bidirectionally
- AND the debate matrix records the two-way comparison while preserving full adversarial rigor

### Requirement: Architecture Workspace Contract
All architectural exploration artifacts, variant proposals, rival critiques, comparison matrices, caller blast radius assessments, and visual HTML reports SHALL be encapsulated strictly on disk within `.scratch/architecture/<module-slug>/`, preserving the filesystem as the single source of truth and bounding chat output to $\le 15$ lines.

#### Scenario: [DISK-01] On-disk directory structure creation and file isolation
- GIVEN a module identified by slug `<module-slug>`
- WHEN the Design It Twice swarm initializes
- THEN the engine creates directory `.scratch/architecture/<module-slug>/` with subdirectories `proposals/` and `critiques/`
- AND all Stage 1 variant proposals are written to `proposals/variant-[a|b|c].md`
- AND all Stage 2 cross-critiques are written to `critiques/critique-[rival-pair].md`
- AND Stage 3 outputs `debate-matrix.md`, `migration-assessment.md`, and `report.html` directly within `.scratch/architecture/<module-slug>/`
- AND no intermediate scratch files, raw AST dumps, or architecture notes are written to the repository root or source tree

#### Scenario: [DISK-02] Lean transcript output bounding
- GIVEN the 3-stage architecture swarm has completed and passed verification
- WHEN the coordinator presents findings to the operator in the primary chat session
- THEN the coordinator strictly bounds the transcript output to $\le 15$ lines
- AND the summary contains clickable `file://` links to `.scratch/architecture/<module-slug>/debate-matrix.md` and `migration-assessment.md`
- AND the summary contains the local preview server URL to `report.html` (e.g. `http://localhost:4173/...`)
- AND the summary concludes immediately with Recommend-and-Stop

#### Scenario: [DISK-03] Brain UI artifact write deprecation and disk-only persistence
- GIVEN the execution of Stage 1, Stage 2, or Stage 3 workers
- WHEN architecture proposals, debate matrices, or HTML reports are authored
- THEN the engine writes exclusively to `.scratch/architecture/<module-slug>/` using standard file tools
- AND the engine strictly avoids writing UI markdown artifacts to `<appDataDir>/brain/` conforming to ADR 0035 deprecation rules
- AND the filesystem on disk serves as the sole authoritative source of truth

#### Scenario: [ERR-DISK-01] Workspace directory collision and clean cache eviction
- GIVEN an existing directory `.scratch/architecture/<module-slug>/` from a previous aborted or completed run
- WHEN a new architecture swarm is launched for the same `<module-slug>`
- THEN the engine archives or evicts stale workspace contents cleanly prior to Stage 1 dispatch
- AND no residual proposal files from prior runs leak into current cross-examination critiques
- AND the initialization logs clean eviction of prior artifacts

#### Scenario: [EDGE-DISK-01] Module slug sanitization and path normalization
- GIVEN a target module path with nested directories, special characters, or uppercase letters (e.g. `src/Auth/session-manager.ts`)
- WHEN the engine derives the workspace identifier
- THEN the slug is deterministically normalized to lower-kebab-case (e.g. `auth-session-manager`)
- AND the resulting path `.scratch/architecture/auth-session-manager/` is structurally safe across Linux, macOS, and WSL2 environments

#### Scenario: [ERR-DISK-02] Workspace initialization IO failure and filesystem permission error
- GIVEN a read-only filesystem, denied directory write permissions, or exhausted disk space at `.scratch/architecture/<module-slug>/`
- WHEN the engine attempts to initialize the workspace directory structure
- THEN the initialization handler catches the IO exception immediately and aborts with exit code 1
- AND the coordinator logs an actionable error message specifying the exact unwriteable path and permissions barrier
- AND no subagents are spawned, preventing unpersisted in-memory exploratory drift

#### Scenario: [ERR-DISK-03] Concurrent workspace lock contention and collision prevention
- GIVEN an active architecture swarm running on module slug `<module-slug>` holding a valid lock file `.scratch/architecture/<module-slug>/.lock`
- WHEN a concurrent or second swarm invocation targets the identical module slug
- THEN the workspace lock checker detects the active PID or unexpired lock timestamp
- AND the engine rejects the second invocation with exit code 1, emitting a concurrency conflict notice
- AND the active swarm's files and directory structure are safeguarded from concurrent overwrite or corruption

### Requirement: Dual Execution Scopes & Workflow Integration
The `/improve-codebase-architecture` skill SHALL support three distinct execution scopes: Scope 1 (Survey-First Discovery across repository churn hotspots), Scope 2 (Targeted Module Deepening directly launching the 3-stage swarm on a specified path), and Scope 3 (`--direct` single-turn hotfix escape hatch).

#### Scenario: [SCOPE-01] Whole-repo survey transition to targeted deepening swarm
- GIVEN an operator invoking `/improve-codebase-architecture` without path arguments
- WHEN Phase 1 (Scoping & Churn Analysis) executes
- THEN the engine analyzes git commit churn across the last 50 commits to identify hotspot modules
- AND the engine generates visual candidate cards in `.scratch/reports/<timestamp>.html` and launches `scripts/serve-report.sh`
- AND the coordinator prompts the operator for candidate selection via `ask_question`
- AND upon operator selection, the engine automatically transitions the chosen module into the 3-Stage Design It Twice swarm under `.scratch/architecture/<selected-module-slug>/`

#### Scenario: [SCOPE-02] Direct targeted module invocation bypassing repo survey
- GIVEN an operator invoking `/improve-codebase-architecture <module-path>` with an explicit module path (e.g. `/improve-codebase-architecture src/auth/token-service.ts`)
- WHEN the command executes
- THEN the engine bypasses repository-wide git churn analysis and initial survey report generation
- AND the engine immediately initializes `.scratch/architecture/<module-slug>/`
- AND the engine directly launches the 3-Stage Design It Twice swarm targeting the specified module seam

#### Scenario: [SCOPE-03] Single-turn direct escape hatch for lightweight helper refactoring
- GIVEN an operator invoking `/improve-codebase-architecture --direct <module-path>` for a minor internal helper or low-risk utility
- WHEN the command executes
- THEN the coordinator is permitted to sketch an improved deep interface directly in the primary session in a single turn without spawning background subagents
- AND the coordinator verifies the proposal against Total TypeScript standards and the Deletion Test
- AND the coordinator presents the sketch and concludes with Recommend-and-Stop

#### Scenario: [ERR-SCOPE-01] Non-existent module path validation and rejection
- GIVEN an operator invoking `/improve-codebase-architecture <module-path>`
- WHEN `<module-path>` does not exist on disk or resolves to an invalid target
- THEN the path validator intercepts the command with exit code 1
- AND the coordinator emits an actionable error message indicating the file was not found
- AND no subagents or architecture scratch directories are spawned

#### Scenario: [EDGE-SCOPE-01] Survey candidate rejection and ADR recording offer
- GIVEN an operator reviewing candidate cards generated during Scope 1 survey
- WHEN the operator rejects the deepening candidates with a load-bearing architectural reason (e.g. external regulatory constraint or upcoming upstream deprecation)
- THEN the coordinator records the rejection rationale
- AND the coordinator offers to capture the decision as an ADR in `docs/adr/` via `ask_question` to prevent future reviews from re-suggesting the rejected pattern

#### Scenario: [ERR-SCOPE-02] Ambiguous or conflicting execution flag combinations
- GIVEN an operator invoking `/improve-codebase-architecture` with conflicting arguments, such as passing `--direct` without specifying a target `<module-path>` or combining survey mode with targeted deepening flags
- WHEN the CLI argument parser processes the command
- THEN the argument validator rejects the command with exit code 1
- AND the coordinator emits precise syntax usage showing that `--direct` requires a concrete file path
- AND the engine halts prior to initiating churn analysis or directory creation

#### Scenario: [EDGE-SCOPE-02] Shallow git clone or sparse commit history during repository survey
- GIVEN a newly initialized repository or shallow git clone (`--depth 1`) containing fewer than 5 commits
- WHEN Phase 1 (Scoping & Churn Analysis) executes `git log -n 50`
- THEN the churn analyzer detects insufficient commit history (< 5 commits) without crashing
- AND the engine automatically falls back from churn-based hotspot ranking to structural AST complexity scanning across public exported interfaces
- AND the coordinator informs the operator of the fallback mode in the survey summary report

### Requirement: Caller Blast Radius & Prescriptive Codemod Recipe
Stage 3 of the architecture swarm SHALL audit active caller call sites across the repository, compute the Caller Blast Radius Score, and generate an automated AST transformation recipe under `/codemod` with auto-rollback safety whenever 3 or more caller files are impacted.

#### Scenario: [MOD-01] Caller blast radius calculation and call-site enumeration
- GIVEN an optimal hybrid module interface synthesized in Stage 3
- WHEN Stage 3 audits existing caller references across the codebase
- THEN the worker executes AST query or symbol search identifying all import statements and call sites invoking the prior module interface
- AND the worker enumerates affected file paths, line numbers, and invocation signatures
- AND the worker calculates the Caller Blast Radius Score defined by the count of distinct caller files and total invocation sites
- AND the worker records the findings in `.scratch/architecture/<module-slug>/migration-assessment.md`

#### Scenario: [MOD-02] Automated codemod script generation for high blast radius
- GIVEN a Caller Blast Radius Score indicating 3 or more caller files ($\ge 3$) are impacted by the redesigned seam
- WHEN Stage 3 evaluates the migration strategy
- THEN Stage 3 MUST generate a deterministic AST transformation script (using `ts-morph` or the TypeScript compiler API) conforming to the `/codemod` skill specification
- AND the codemod script includes a 3-step auto-rollback safety gate: clean git status check prior to transform, AST migration execution, and automatic rollback (`git checkout -- .`) if compiler checks fail (`tsc --noEmit`)
- AND Stage 3 embeds the runnable codemod recipe into `.scratch/architecture/<module-slug>/migration-assessment.md`

#### Scenario: [MOD-03] Low blast radius manual migration recipe
- GIVEN a Caller Blast Radius Score indicating fewer than 3 caller files (< 3) are impacted
- WHEN Stage 3 evaluates the migration strategy
- THEN Stage 3 provides an explicit, line-by-line manual refactoring guide in `.scratch/architecture/<module-slug>/migration-assessment.md`
- AND the guide documents exact Before/After call-site diffs for each affected file
- AND the guide omits automated codemod script generation, avoiding unnecessary script overhead for localized changes

#### Scenario: [ERR-MOD-01] Unresolved dynamic imports and reflection caller detection
- GIVEN a module with dynamic imports (`import(...)`), reflection, or untyped caller references across the codebase
- WHEN Stage 3 audits caller call sites
- THEN the AST query flags ambiguous or dynamic call sites as high-risk migration warnings
- AND Stage 3 highlights the unresolvable call sites in `migration-assessment.md` with explicit remediation instructions
- AND the blast radius calculation treats ambiguous dynamic references as requiring manual human review

#### Scenario: [ERR-MOD-02] Syntax errors in caller files during AST call-site audit
- GIVEN one or more consumer files in the repository containing syntax errors or unparseable TypeScript tokens
- WHEN Stage 3 audits active caller references across the codebase
- THEN the AST parser traps the syntax exceptions per file without aborting the entire repository scan
- AND the worker flags the unparseable caller files under a dedicated "Unparseable Callers" warning table in `migration-assessment.md`
- AND the blast radius calculator includes the flagged files in the high-risk manual review tally while continuing to audit all syntactically valid caller files

#### Scenario: [ERR-MOD-03] Dirty working tree detection before automated codemod execution
- GIVEN a generated codemod script embedded in `migration-assessment.md` with 3-step auto-rollback safety
- WHEN Step 1 of the auto-rollback gate executes `git status --porcelain` and detects uncommitted modified or staged files
- THEN the safety gate halts execution immediately with exit code 1
- AND the script emits an error message refusing to execute AST transformations on a dirty git working tree
- AND the source code is protected against accidental overwrite, loss of unstaged work, or contaminated rollbacks

### Requirement: Deterministic 4-Tier Double-Verification Gate
Prior to presenting findings or recommendations to the operator, the Pipeline Coordinator SHALL execute a deterministic 4-Tier Double-Verification Gate validating physical disk artifacts, TypeScript interface syntax and typing integrity, Ousterhout depth and Deletion Test metrics, and local preview server availability.

#### Scenario: [GATE-01] 4-tier verification execution and gate clearance
- GIVEN Stage 3 has completed its synthesis and migration assessment
- WHEN the coordinator triggers the Double-Verification Gate
- THEN Tier 1 mechanically asserts existence and non-zero size of all required workspace files (`proposals/variant-[a|b|c].md`, `critiques/`, `debate-matrix.md`, `migration-assessment.md`, `report.html`)
- AND Tier 2 validates that all proposed TypeScript interfaces contain valid syntax, zero unannotated `any`, explicit boundary schemas, and discriminated error unions
- AND Tier 3 verifies that proposals document the Ousterhout depth ratio and pass the Deletion Test (proving complexity concentrates behind the interface rather than dispersing across callers)
- AND Tier 4 launches `scripts/serve-report.sh` and verifies HTTP 200 response on the assigned preview port
- AND upon all 4 tiers passing with exit code 0, the coordinator declares verification clearance

#### Scenario: [ERR-GATE-01] Rejection of invalid TypeScript syntax or missing deletion test
- GIVEN an architecture proposal containing invalid TypeScript syntax, blind type assertions (`as unknown as T`), unannotated `any`, or omitting the Deletion Test justification
- WHEN Tier 2 or Tier 3 executes
- THEN the gate fails with exit code 1, emitting specific syntactic or architectural violation details
- AND the coordinator rejects the proposal, returning it to Stage 3 for remediation
- AND no summary is delivered to the operator until all verification checks pass cleanly

#### Scenario: [ERR-GATE-02] Missing required workspace disk artifacts
- GIVEN a completed swarm where `debate-matrix.md` or `migration-assessment.md` failed to write to `.scratch/architecture/<module-slug>/`
- WHEN Tier 1 executes
- THEN the gate detects the missing file(s) and halts with exit code 1
- AND the coordinator reports the missing workspace artifact and blocks presentation to the operator
- AND the gate prevents partial or corrupted design handoffs

#### Scenario: [GATE-02] Preview server daemon launch and URL confirmation
- GIVEN valid HTML report generated at `.scratch/architecture/<module-slug>/report.html`
- WHEN Tier 4 executes
- THEN the coordinator starts the report preview daemon via `scripts/serve-report.sh .scratch/architecture/<module-slug>/report.html`
- AND the script returns a reachable localhost or LAN preview URL
- AND the coordinator captures the exact URL for inclusion in the lean chat summary

#### Scenario: [ERR-GATE-03] Preview server port collision and daemon bind failure
- GIVEN the default preview server port (4173) is already bound by an existing process or daemon
- WHEN Tier 4 executes `scripts/serve-report.sh .scratch/architecture/<module-slug>/report.html`
- THEN the preview server script automatically attempts binding to incremental fallback ports (4174 through 4180)
- AND if all fallback ports are exhausted or socket binding is prohibited by system policy, the verification gate halts with exit code 1
- AND the coordinator reports the preview daemon bind failure while outputting the absolute file path for offline browser inspection

#### Scenario: [EDGE-GATE-01] Partial or zero-byte HTML report generation detection
- GIVEN a synthesized `report.html` that is empty (0 bytes) or truncated before closing the `</html>` root tag
- WHEN Tier 1 and Tier 4 inspect the generated HTML artifact
- THEN the verification gate detects the incomplete file payload and fails with exit code 1
- AND the coordinator returns the task to Stage 3 with a prescriptive error to re-render `report.html` from templates
- AND the gate prevents broken or partial reports from being launched on the preview server

### Requirement: Downstream Phase Routing & Recommend-and-Stop
Upon successful clearance of the Double-Verification Gate, the coordinator SHALL classify the architectural outcome, recommend the exact downstream workflow phase, and terminate its turn with Recommend-and-Stop, strictly barring autonomous code modifications or ticket creation in the current turn.

#### Scenario: [ROUT-01] Strict phase routing recommendation based on target module classification
- GIVEN a verified architecture design in `.scratch/architecture/<module-slug>/`
- WHEN the coordinator formulates the downstream handoff recommendation
- THEN for a brownfield modification to an existing living specification domain, the coordinator recommends `/to-spec --delta <domain>`
- AND for a greenfield new capability or domain without an existing living spec, the coordinator recommends `/to-spec` followed by `/to-tickets`
- AND for a standalone, self-contained ticket or bug refactor, the coordinator recommends `/implement <ticket-path>`
- AND the coordinator provides a ready-to-run starter prompt for the recommended command

#### Scenario: [ROUT-02] Recommend-and-stop termination upon gate clearance
- GIVEN clearance of the Double-Verification Gate and emission of the lean summary
- WHEN the coordinator concludes its turn
- THEN the coordinator halts execution immediately without making code edits, modifying production source files, or executing tickets
- AND the coordinator awaits explicit operator instruction before any downstream phase begins

#### Scenario: [ERR-ROUT-01] Barring autonomous cross-phase traversal and unauthorized code mutations
- GIVEN the completion of the architecture swarm
- WHEN the agent evaluates its next operational step
- THEN the agent is strictly prohibited from autonomously crossing into `/to-spec`, `/to-tickets`, or `/implement` without an explicit operator command ([AIRGAP-03])
- AND if the agent attempts an autonomous phase transition or edits source files in the same turn, the phase guard blocks the action citing airgap violation

#### Scenario: [EDGE-ROUT-01] Target module lacking designated domain classification
- GIVEN a deepened module that spans multiple domain boundaries or lacks a pre-existing directory in `docs/specs/<domain>/`
- WHEN the coordinator determines the downstream specification route
- THEN the coordinator recommends greenfield `/to-spec` with an explicit prompt to define the new domain slug
- AND the coordinator queries `GLOSSARY.md` to suggest the closest matching domain vocabulary
- AND the coordinator presents the recommendation and halts immediately under Recommend-and-Stop

#### Scenario: [ERR-ROUT-02] Premature downstream phase transition blocked prior to gate clearance
- GIVEN an operator attempting to invoke `/to-spec` or `/implement` before the 4-Tier Double-Verification Gate has passed with exit code 0
- WHEN the phase coordinator evaluates transition pre-conditions
- THEN the phase transition guard intercepts the command and halts execution with exit code 1
- AND the coordinator enumerates the failed verification tiers in chat
- AND the system strictly refuses to proceed to downstream specification or implementation until all 4 verification tiers pass cleanly
