# agy-matt Domain Glossary

Authoritative domain language and concepts for the `agy-matt` Antigravity Plugin and its autonomous engineering operating system.

## Language

**Mechanical Integrity**:
Automated, deterministic verification guaranteeing that all plugin components (skills, subagents, rules, manifest, hooks) conform to structural, syntactic, and referential constraints prior to deployment or commit.
_Avoid_: Build test, linting pass

**Plugin Integrity Validator**:
The deterministic, zero-dependency validation suite (`scripts/verify-plugin-integrity.sh`) responsible for enforcing schema conformance, manifest synchronization, and internal link integrity.
_Avoid_: Linter, test runner

**Manifest Synchronization**:
The structural and referential alignment between declared plugin manifest metadata (`plugin.json` schema and `suggestedPrompts`) and the physical filesystem discovery roots (`skills/`, `agents/`, `rules/`), ensuring zero orphaned references or missing discovery targets.
_Avoid_: Manifest registration, schema binding

**Internal Link Integrity**:
Referential completeness of relative markdown file paths and section anchors across repository documentation and skill assets without external network queries.
_Avoid_: Dead link check, web crawler

**Strict Naming Invariant**:
The structural validation rule requiring that a skill's or subagent's declared `name` in YAML frontmatter exactly matches its filesystem identifier (`skills/<slug>/` or `agents/<slug>.md`).
_Avoid_: Name convention, directory mapping

**Offline Link Verification**:
The practice of validating markdown relative paths and workspace-scoped file URIs strictly against local disk state without network calls or remote DNS resolution.
_Avoid_: Link crawling, remote validation

**Adaptive Quality Gate**:
The automated lifecycle inspection mechanism (`scripts/adaptive-gate.sh`) that dynamically interrogates the workspace project to resolve and execute the appropriate verification runner (`verify-build.sh`, `tsc`, `cargo`, `go`, `pytest`) on agent `Stop` events without requiring static pre-configuration.
_Avoid_: Test script, stop hook

**Swarm Hygiene**:
The automated maintenance and garbage collection (`scripts/prune-worktrees.sh`) of ephemeral Git worktrees and temporary ticket branches spawned by parallel subagents (`Workspace: "share"`), preventing directory locking and orphan branch accumulation.
_Avoid_: Worktree cleanup, branch deletion

**Termination Reason Filtering**:
The lifecycle hook protocol filtering `terminationReason` payloads to ensure quality gate continuations (`decision: "continue"`) only trigger on natural agent completion (`NO_TOOL_CALL`), preventing infinite blocking loops when the user cancels or an error occurs.
_Avoid_: Hook filtering, cancel bypass

**Cascade Detection Priority**:
The deterministic 4-tier precedence order used by the Adaptive Quality Gate to select test/typecheck runners: explicit local script $\rightarrow$ declarative config $\rightarrow$ toolchain heuristics $\rightarrow$ graceful fallback.
_Avoid_: Runner order, fallback order

**Report Preview Server** *(Retired under ADR 0059)*:
A legacy Python-driven local HTTP daemon and CLI runner (`scripts/serve-report.sh`, retired in Track 66 per ADR 0059 and superseded by native `generative_ui` / HTML Artifacts) that previously served generated HTML architecture reports and UI prototypes on a localhost/WSL2 port.
_Avoid_: Web server, dev server

**Visual Report Preset**:
A standalone, responsive HTML/CSS template (`templates/report-template.html`) styled via hybrid CDN and embedded design tokens, rendering deep module candidate cards and Before/After Mermaid diagrams for architectural reviews.
_Avoid_: Report theme, HTML layout

**Floating Prototype Switcher**:
A zero-dependency vanilla HTML/JS control bar (`templates/prototype-switcher.html`) injected into static prototypes to switch structural variants dynamically via query parameters (`?variant=A|B|C`).
_Avoid_: Variant selector, toggle widget

**Design Token Specification**:
A standardized set of semantic CSS custom properties (`templates/report-tokens.css`) defining surfaces, typography, seams, leakage indicators, and recommendation badges across light and dark themes for generative UI artifacts.
_Avoid_: Color palette, style sheet

**Foundation-First Slicing**:
The task graph decomposition strategy for full-stack specifications where Ticket 01 (Foundation Horizontal) establishes core schemas, database migrations, base layouts, and auth boundaries, after which all downstream tickets (Ticket 02+) are strictly executed as tracer-bullet vertical slices.
_Avoid_: Pure horizontal layering, ungrounded vertical slicing

**Embedded Database Isolation**:
The integration testing strategy executing real database engines in-process (such as PGlite WebAssembly or isolated in-memory SQLite instances) per subagent Git worktree, satisfying Matt Pocock's zero-internal-mocking invariant without requiring a Docker daemon.
_Avoid_: External database container, shared database locking

**Worktree Environment Provisioner**:
The automated setup utility (`scripts/setup-worktree-env.sh`) that provisions Git worktrees with necessary uncommitted artifacts (`.env.test`, symlinked `node_modules`, and isolated test database names) prior to subagent dispatch.
_Avoid_: Manual worktree setup, repetitive npm installation

**Deterministic AST Codemod**:
An automated TypeScript transformation script (`skills/codemod/`) that performs syntax-tree refactoring across dozens or hundreds of files deterministically in $<2$s with a 3-step auto-rollback gate, resolving the token-budget bottleneck of LLM-based file edits during the Expand-Contract "Migrate" phase.
_Avoid_: Batch script, regex find-and-replace, LLM multi-file edit

**Auto-Rollback Gate**:
A deterministic safety mechanism within `/codemod` that checks for a clean git working tree prior to transformation, runs TypeScript compiler checks (`tsc --noEmit`) post-transformation, and automatically executes `git checkout -- .` if compiler errors are detected, guaranteeing zero half-broken codebase states.
_Avoid_: Revert script, undo edit

**Type-Safe Scenario Engine**:
A dual-mode fixture and state generator (`skills/scenario/`) that synthesizes TypeScript factory functions directly derived from domain ORM models (Prisma/Drizzle) for fast in-memory TDD unit tests (`--memory`) and topologically ordered relational database seeding (`--db`).
_Avoid_: Dummy data generator, mock maker

**Semantic Security Audit**:
An automated, zero-dependency static inspection (`skills/security-audit/`) evaluating staged git diffs against 5 full-stack vulnerability vectors (BOLA/IDOR tenancy, unauthenticated server actions, mass assignment, client secret leakage, XSS sinks) prior to pull request generation.
_Avoid_: Vulnerability scan, DAST test, penetration test

**Trigger H (Attack Surface Security Gate)**:
The autonomous subagent orchestration trigger dispatching `agents/security-auditor.md` conditionally during `/pr` if and only if git diff touches public attack surfaces (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, `middleware.ts`), bypassing execution on purely presentational changes.
_Avoid_: Security hook, PR gate, commit checker

**Tenancy Isolation Invariant**:
The architectural rule requiring that every database mutation query explicitly filters by `tenantId` or verified `session.userId` derived from server context, preventing Broken Object Level Authorization (BOLA/IDOR) vulnerabilities.
_Avoid_: Multi-tenant filter, user check

**Ready-to-Run Starter Prompt**:
A standardized, copy-pasteable markdown code block embedded in task tickets and completion summaries, enabling developers to instantly launch single-ticket execution (`/implement`), post-implementation reviews (`/code-review`), or pull request creation (`/pr`) in fresh conversation sessions without manually drafting instructions or context.
_Avoid_: Ticket command, starter snippet

**Structured Subagent Brief**:
A standardized, 6-field operational instruction format (`Role & Objective`, `Exact File/Line Pointers`, `Architectural Seam`, `Verification Command`, `Strict Guardrails`, `Completion Protocol`) passed to subagents during swarm delegation, replacing ambiguous prose prompts with zero-hallucination execution parameters.
_Avoid_: Subagent prompt, task description

**Prompt Engineering Discipline**:
The systematic authoring standards for agent-to-agent and agent-to-human instructions, enforcing semantic XML delimiters, positive steering, context-load budgeting, and anti-truncation rigor to guarantee deterministic execution across frontier foundation models.
_Avoid_: Prompt hacking, prompt crafting

**High-Signal Context Pointer**:
A compact file and line anchor reference (`file.ts#L10-L50`) paired with explicit semantic boundaries, providing subagents with sufficient operational context to navigate codebases without consuming context load through raw file dumps.
_Avoid_: File link, code dump

**Command Center Session**:
The primary conversation session originating from `/grill-with-docs`, `/to-spec`, and `/to-tickets` that retains full architectural inception context, serving as the single source of truth for flow orchestration, task graph state, upfront ticket prompt generation, and review handoffs.
_Avoid_: Main chat, planning thread

**Worker Session**:
An ephemeral, single-ticket implementation conversation session (`/implement <ticket-path>`) focused strictly on test-driven development, compiler verification, and commit execution without orchestration overhead or responsibility for generating downstream prompts.
_Avoid_: Coding session, dev tab

**Report-Back Loop**:
The development interaction pattern where developers return to the Command Center session to report ticket completion and receive prompt handoffs for subsequent unblocked tickets or post-implementation reviews.
_Avoid_: Status check, ticket reporting

**Lexical Routing Evaluator**:
A deterministic, zero-dependency TF-IDF engine (`scripts/internal/verify_routing.py`) that evaluates and ranks skill relevance against natural language test prompts using weighted term frequencies ($2\times$ weight on skill name) and suffix stemming.
_Avoid_: Semantic router, LLM classifier

**Pairwise Owner Assertion**:
A routing evaluation invariant for negative prompt cases requiring that a declared owning skill strictly outranks the target skill under test, preventing false passes (*vacuous pass*).
_Avoid_: Negative test check, owner check

**Collision Gate**:
An automated mechanical integrity barrier calculating pairwise cosine similarities across all skill descriptions in `skills/*/SKILL.md`, emitting warnings for similarities $\ge 0.50$ and hard CI errors for similarities $\ge 0.75$ to prevent routing ambiguity and duplicate triggers.
_Avoid_: Duplicate check, similarity threshold

**Skill Case Evaluation Suite**:
A collection of declarative JSON test specifications stored under `evals/cases/<skill-slug>.json` defining positive trigger prompts and negative owner assertions used to benchmark routing fidelity.
_Avoid_: Prompt tests, eval benchmarks

**Pre-Release Fan-Out Gate**:
A concurrent 1-turn release orchestration pattern (`/ship`) within `skills/pr/SKILL.md` that simultaneously dispatches `code-reviewer` and `security-auditor` in parallel, synthesizing findings into a unified `GO | NO-GO` verdict and enforcing a mandatory Rollback Plan (trigger conditions, rollback procedure, estimated RTO) for all releases.
_Avoid_: Release gate, ship checklist

**WebFetch Research Cache Hook** *(Retired under ADR 0059)*:
A legacy `PreToolUse` lifecycle hook (`hooks/research-cache.sh`, retired in Track 66 per ADR 0059) that hashed target URLs via SHA-256 and attempted HTTP 304 conditional revalidation before Antigravity's native `PreToolUse` fail-open specification rendered custom cache hooks redundant.
_Avoid_: Web cache, URL proxy

**Empirical Question Gate**:
An autonomous decision invariant prohibiting agents from asking users technical, behavioral, or architectural choices via `ask_question` whenever the answer can be determined empirically by running a prototype, test, benchmark, or code inspection.
_Avoid_: User inquiry, decision prompt

**Clean Comment Discipline**:
The code hygiene standard (Fowler Smell #13: Obvious Comments) prohibiting redundant comments that merely describe syntax or obvious operations ("What-comments"), while requiring concise rationale strictly for non-obvious constraints, business rules, or security invariants ("Why-comments").
_Avoid_: Commenting standards, docstring rules

**Attack the Premise Circuit Breaker**:
A diagnostic debugging invariant requiring that when two consecutive bug fix attempts fail on the same regression gate, the agent must halt further patches, explicitly extract the shared premise between both attempts, and directly falsify that premise before proceeding.
_Avoid_: Retry limit, debug loop breaker

**Subtract-Before-Add Step**:
An architectural sequencing discipline requiring the explicit removal or deprecation of dead code and obsolete layers prior to building new abstractions or implementing expanded functionality on top of a module.
_Avoid_: Pre-refactoring, cleanup ticket

**Adversarial Interrogation Protocol**:
A cross-examination procedure during architectural design exploration where competing subagents actively critique the edge cases, cognitive load, and leakage risks of rival proposals before synthesizing recommendations for user review.
_Avoid_: Design review, peer check

**Workspace-Level Plugin Invariant**:
The mandatory architectural rule enforcing strictly workspace-scoped plugin installation (`.agents/plugins/agy-matt/`) from GitHub with zero global installation (`~/.gemini/config/plugins/agy-matt`) and zero global PATH binaries (`~/.local/bin/agy-matt`), guaranteeing per-project context isolation while retaining defense-in-depth lifecycle guards against manual global placement.
_Avoid_: Dual-scope global installation, hardcoded global path assumption, unguarded global stop hook

**No-Project Gate Bypass**:
The lifecycle guard in the Adaptive Quality Gate (`scripts/internal/adaptive_gate.py`) that immediately disarms (`{}`) when a hook stdin payload lacks a valid active `workspacePaths` entry (such as no-project CLI sessions) or resolves onto the plugin's own installation directory without an explicit CLI `--root` override.
_Avoid_: CWD fallback leak, plugin self-gating

**Ephemeral Gitignored Link Exemption**:
The integrity validation rule in `scripts/internal/verify_integrity.py` excluding markdown references targeting gitignored ephemeral local directories (`.scratch/`, `.worktrees/`, `.agents/`) from `BROKEN_INTERNAL_LINK` failures so fresh GitHub clones and CI checkouts pass `./scripts/verify-plugin-integrity.sh`.
_Avoid_: Mandatory local scratch folder, false dead-link failure

**Canonical Plugin Discovery Root**:
The standard native directory (`.agents/plugins/<plugin-name>/`) specified by official Google Antigravity documentation that is discovered automatically by the Antigravity App, CLI, and IDE without requiring secondary path configurations or JSON manifests.
_Avoid_: Custom plugin path, json config override

**Dual-Strategy Plugin Activation**:
The deployment and onboarding pattern implemented in `scripts/enable-in-project.sh` providing machine-local symbolic links for rapid booster development and Git submodules (`--submodule`) for collaborative team repositories.
_Avoid_: Hardcoded path injection, copy-paste installation

**Host Workspace Target Ingestion**:
The lifecycle hook resolution mechanism extracting `workspacePaths[0]` from Antigravity's stdin metadata payload, ensuring quality gates inspect the host project rather than the plugin's own directory.
_Avoid_: Working directory heuristic, repo git root guessing

**Bi-Directional Plugin Transition**:
The automated activation protocol in `scripts/enable-in-project.sh` that cleans `.gitignore` entries when moving to Git submodules and de-indexes submodules when switching back to local symbolic links.
_Avoid_: Manual gitignore editing, dirty submodule state

**Emergency Gate Bypass**:
The declarative environment variable (`AGY_MATT_SKIP_GATE=1`) or configuration override allowing developers to temporarily bypass the Adaptive Quality Gate during rapid spikes without modifying plugin sources.
_Avoid_: Disabling plugin, hacking hook scripts

**Clean Standalone Distribution**:
The canonical deployment standard where an Antigravity plugin is installed as an uncoupled, physical directory within a target project's `.agents/plugins/<plugin-name>/` containing strictly runtime assets, guaranteeing complete isolation from authoring workspaces, zero fragile machine-specific symbolic links, and clean git version control compatibility.
_Avoid_: Machine-local symlink distribution, dirty gitignore injection, git submodule coupling

**Runtime Plugin Bundle**:
The self-contained deployable unit of `agy-matt` (`plugin.json`, `hooks.json`, `icon.png`, `README.md`, `skills/`, `agents/`, `rules/`, `scripts/`, `templates/` — 9 canonical assets after retiring `hooks/` and `schemas/` under ADR 0059) packaged for downstream consumer projects, strictly excluding developer metadata, authoring tests, routing evals, internal ADR documentation, and development state files.
_Avoid_: Full repository clone, monorepo copy-paste, internal test suite leaking

**Living System Specification**:
The evergreen, canonical behavioral contract located at `docs/specs/<domain>/spec.md` documenting observable capabilities and seam contracts currently guaranteed by a bounded domain, serving as the permanent source of behavioral truth across agent sessions.
_Avoid_: Architecture doc, technical requirements document, wiki page

**Delta Specification**:
A targeted, change-scoped specification format residing in `.scratch/<feature-slug>/spec.md` that explicitly categorizes proposed modifications against existing living specifications using `ADDED`, `MODIFIED`, and `REMOVED` requirements accompanied by BDD-style Given/When/Then scenarios.
_Avoid_: Full spec rewrite, patch note, feature brief

**Additive Scenario Merging**:
The reconciliation algorithm employed by the specification engine that updates matching scenarios and appends new ones while strictly preserving preexisting baseline scenarios during requirement modifications, preventing catastrophic scenario loss caused by LLM token truncation.
_Avoid_: Block replacement, blind overwrite, spec stomping

**Scenario Omission Trap**:
The failure mode in upstream Spec-Driven Development tools where an AI coding assistant, updating only a single scenario under a modified requirement, accidentally triggers the deletion of all unmentioned preexisting scenarios due to naive whole-block replacement.
_Avoid_: Silent spec deletion, LLM truncation bug

**Idempotent Spec Reconciliation**:
The mechanical process (`.agents/plugins/agy-matt/scripts/agy-matt spec --reconcile`) of applying a delta specification's intent onto a target living specification such that repeated executions produce identical AST states, enabling seamless re-application following Git branch rebases without line-offset merge conflicts.
_Avoid_: Git merge patching, manual spec sync

**Declarative Artifact DAG Schema** *(Retired under ADR 0059)*:
A legacy machine-readable JSON schema (`schemas/workflow-schema.json`, retired per ADR 0059 after `state.json` and `agy-matt` phase gates assumed phase-boundary enforcement) previously defining project artifacts and prerequisite phases.
_Avoid_: Prose guidelines, informal workflow steps

**Two-Stage Micro-Swarm**:
The single-ticket execution pattern in `/implement` where the primary session acts as a validating orchestrator, delegating TDD implementation to a background `spec-implementer` subagent (`Workspace: "inherit"`) and post-implementation review to an independent `code-reviewer` subagent, eliminating primary context window degradation and preventing self-review bias.
_Avoid_: Monolithic single-session coding, manual multi-agent choreography

**Double-Verification Gate**:
The non-negotiable verification protocol requiring the primary orchestrator to physically execute the build and test suites (`tsc --noEmit && npm test` or `verify-build.sh`) in the primary session after a worker subagent reports completion, establishing recent terminal output as the ground truth before declaring a ticket resolved.
_Avoid_: Blind trust of subagent exit status, false-green simulation

**Active Improvement Worker**:
An adversarial verification subagent (Stage 2 in the Two-Stage Micro-Swarm) that independently inspects a prior worker's staged code changes, actively seeks to break hypotheses and discover unhandled edge cases, directly patches defects and Fowler smells in-place (`Workspace: "inherit"`), and re-verifies the test suite before submitting its report.
_Avoid_: Passive diff reviewer, read-only auditor

**Skeptical Reporting Protocol**:
The standardized reporting contract requiring worker subagents to explicitly document a Skepticism Disclaimer and categorize verification depth into a 3-tier Verification Record (Deep Verification vs Shallow Verification vs Unverified Hunks), preventing false-green completions.
_Avoid_: Generic completion message, unverified success declaration

**Milestone Notification** *(Retired under ADR 0063)*:
A legacy manual markdown blockquote (`> 🚀 **Stage 1 ...**`, `> 🔍 **Stage 2 ...**`, `> 🛡️ **Stage 3 ...**`, `> 📝 **Stage 1 ...**`) previously emitted by orchestrators upon subagent dispatch or phase transitions; retired under ADR 0063 in favor of **Native Progress Telemetry** (`update_steps`, `update_focus`, and Antigravity's native subagent cards).
_Avoid_: Verbose log streaming, redundant chat progress blockquotes

**Single-Notification Stream Invariant** *(Superseded by Native Progress Telemetry under ADR 0063)*:
A legacy Antigravity 1.x UX discipline (ADR 0017) pairing silent `invoke_subagent` calls with a manual Turn-2 markdown blockquote; superseded under ADR 0063 because Antigravity 2.x natively renders subagent execution pills (`Started <Role>`), live checklists (`update_steps`), and status summaries (`update_focus`).
_Avoid_: Pre-call announcement, duplicate stage notification, manual Turn-2 progress blockquote

**Ticket-Centric Metadata**:
The architectural convention where technical execution contracts (`Context:`, `Seam:`, `Verification:`, `Guardrails:`) are stored exclusively as first-class Markdown key-values within the ticket file as the single source of truth, rather than duplicated across prompts or artifacts.
_Avoid_: Prompt templates, embedded starter prompts, prompt duplication

**Lean Starter Invocation**:
A minimalist, one-line execution command (`/implement 01` or `/implement <ticket-path>`) that eliminates multi-line prompt copy-pasting by having the execution skill autonomously parse ticket metadata directly from the ticket file on disk.
_Avoid_: Multi-line starter prompt, copy-paste prompt block

**Visual Task Dashboard**:
An Antigravity markdown artifact strictly dedicated to rendering interactive Mermaid dependency DAGs and ticket progress state tables, intentionally excluding raw prompt text blocks to maintain a clean visual side-panel dashboard.
_Avoid_: Prompt catalog, prompt task graph

**Dual-Anchor Activation Pattern**:
The architectural pattern ensuring dormant skills are autonomously invoked by agents through two mutually reinforcing anchors: an action-oriented semantic trigger in YAML frontmatter (`description`) and a mandatory single-line referral invariant (*Binding Rule Pointer*) in always-on rules (`rules/AGENTS.md`, consolidating legacy `rules/operational-invariants.md`).
_Avoid_: Skill auto-triggering, heuristic discovery

**Binding Rule Pointer**:
A concise, one-sentence operational invariant embedded within an always-on rule file that legally mandates the agent to read and follow an on-demand skill runbook (`skills/<name>/SKILL.md`) upon encountering a specific architectural, design, or prompt lifecycle seam, preserving the 24 KB rules ceiling.
_Avoid_: Rule link, skill forwarder, rule bookmark

**Mechanical Size Guard**:
An automated, deterministic pre-commit and CI verification check (enforced in `scripts/internal/verify_integrity.py`) that expands all `@[label](path)` directives in `rules/AGENTS.md` and strictly asserts the total aggregated rule footprint does not exceed a hard ceiling (e.g., `<= 20,000 bytes`), preventing silent truncation by the Antigravity 24 KB per-file rule cap.
_Avoid_: Rule size linter, byte checker

**Path Confinement Invariant**:
A boundary input validation invariant mandating that any helper, tool, or validator resolving user-supplied, ticket-supplied, or markdown include file paths MUST verify that the resolved canonical path (`path.resolve()`) resides strictly within authorized repository or workspace boundaries using `.is_relative_to(boundary)`. Rejects directory traversal sequences (`../`) and arbitrary absolute host paths, returning safe `None` or raising `FileNotFoundError`.
_Avoid_: Unbounded path resolution, unchecked path join

**Hierarchical Subagent Orchestration**:
The multi-tiered delegation architecture where a worker subagent acts as a sub-orchestrator, spawning specialized leaf subagents (`Level 2`) to perform bounded, computationally heavy tasks (such as bug diagnosis or primary research) while keeping its own context window shielded from raw output logs.
_Avoid_: Recursive subagent loop, subagent nesting, subagent sprawl

**Strict Level-2 Depth Limit**:
The structural constraint prohibiting worker subagents from delegating beyond Level 2 (Lead Orchestrator $\to$ Worker $\to$ Leaf Diagnoser), strictly barring worker subagents from spawning additional `spec-implementer` subagents to eliminate infinite recursion and context loops.
_Avoid_: Unbounded recursion, arbitrary agent depth

**Adaptive Red-Green Decomposition**:
The dynamic routing mechanism within `/implement` that evaluates ticket complexity (e.g., $\ge 3$ Given/When/Then scenarios, $>2$ architectural modules, or the `--split` flag) to automatically split Stage 1 into decoupled micro-workers: Stage 1A (Test Builder / Red Phase) and Stage 1B (Code Builder / Green Phase with fresh context).
_Avoid_: Manual phase splitting, monolithic worker execution

**Terminal Output Hygiene Protocol**:
The execution guardrail requiring subagents to filter test runner and compiler commands (e.g. running targeted tests via `-t`, `--bail 1`, or piping output) and enforce bounded file reads (`StartLine`/`EndLine`), preventing terminal output dumps from flooding worker context trajectories.
_Avoid_: Raw log dumping, verbose runner execution

**Pre-Flight Ticket Rejection Gate**:
The deterministic validation gate at the inception of `/implement` requiring tickets to strictly contain concrete execution contracts (`Context:` with line anchors, exact module `Seam:`, targeted `Verification:`, and at least 1 `Given/When/Then` scenario). Incomplete or ambiguous tickets are halted and rejected immediately before any codebase exploration or tool execution occurs.
_Avoid_: Permissive ticket parsing, exploratory pre-flight, heuristic guessing

**Zero Primary Session Pre-Execution Invariant**:
The operational rule strictly prohibiting the primary orchestrator session from invoking terminal test runners, compilers, build scripts, or reading more than two files (the ticket and spec anchor) prior to dispatching `spec-implementer` via `invoke_subagent`. Turn 1 and Turn 2 are exclusively reserved for silent subagent dispatch.
_Avoid_: Primary session testing, pre-flight exploratory test runner, orchestrator code simulation

**Upstream Ticket Generation Standards**:
The architectural mandate requiring `/to-tickets` to generate tickets with unambiguous, binding execution contracts: concrete seam anchors (`path/to/file.ts#symbol_or_handler`) and targeted verification test commands with scenario selectors (`-t` / `-k`), strictly prohibiting broad module directories or whole-suite test runners.
_Avoid_: Ambiguous directory seams, global test runner commands, loose ticket templates

**Cohesive Slice Sizing (formerly Tracer-Bullet Slicing Ceiling)**:
The ticket decomposition invariant scoping each implementation ticket to a cohesive vertical slice on a single architectural seam (typically 4–6 related Given/When/Then acceptance scenarios sized for one clean session), replacing the legacy rigid 2-scenario cap to avoid over-fragmentation on high-reasoning models while still splitting cross-seam or context-heavy slices into sequential tickets.
_Avoid_: Rigid 2-scenario micro-slicing, monolithic multi-seam tickets, untruncated feature dumps

**Decentralized Ticket Lifecycle**:
The workflow invariant where the active worker session (`/implement`) directly owns the state machine transitions of its assigned ticket (`ready-for-agent` $\to$ `in-progress` $\to$ `resolved`) on the filesystem, rather than deferring status updates to the Command Center session.
_Avoid_: Centralized ticket tracking, manual status reporting

**Single-Ticket Termination Invariant**:
The operational rule requiring a single-ticket implementation session (`/implement`) to conclude immediately upon completing Stage 3 Double-Verification, creating a commit, and marking the ticket `resolved`. Continuing execution to unassigned tickets is strictly prohibited.
_Avoid_: Autonomous ticket chaining, unbounded implementation session

**Anti-Frontier-Draining Invariant**:
The architectural guardrail strictly prohibiting a single-ticket worker session (`/implement`) from autonomously advancing to, claiming, or draining downstream unblocked tickets in a task graph DAG upon finishing its assigned ticket. Frontier draining is exclusively reserved for `/implement-spawn` and opt-in native `/swarm`.
_Avoid_: Autonomous frontier draining, coordinator overreach, automatic ticket progression

**In-Progress Frontier Filtering**:
The Command Center dynamic filtering mechanism that inspects on-disk ticket states and automatically suppresses `in-progress` tickets from the active frontier recommendation stream (`[DASH-02]`), preventing concurrent worker sessions from claiming the same ticket.
_Avoid_: Duplicate ticket assignment, blind frontier handoff

**Command Center Session Anchor** *(Legacy; unified into Feature State Store)*:
The legacy metadata record (`.scratch/<feature-slug>/session.json`, unified into `.scratch/<feature-slug>/state.json` under ADR 0054) originally capturing the primary Command Center conversation ID, active feature slug, and initialization timestamp.
_Avoid_: Hardcoded conversation ID, ephemeral session pointer, manual session pairing

**Cross-Conversation Autonomous Signal**:
The asynchronous, zero-click event notification dispatched by a worker session upon ticket resolution via ConnectRPC (`agentapi_client.py send`), injecting a `USER_INPUT` turn into the Command Center conversation to trigger autonomous DAG re-scans, task dashboard updates, and frontier handoff emission without operator intervention.
_Avoid_: Manual completion reporting, polling loop, silent finish

**Autonomous Report-Back Loop**:
The decentralized orchestration cycle where single-ticket worker sessions physically claim and resolve tickets on disk, notify the Command Center asynchronously via ConnectRPC, and reactively awaken the Command Center to progress the multi-ticket task graph without operator copy-pasting.
_Avoid_: Human courier reporting, manual turn progression, centralized lockstep loop

**Single-Hop Subagent Builder**:
The execution pattern in `/implement` where a single `spec-implementer` subagent performs the complete vertical slice TDD loop (Red $\rightarrow$ Green $\rightarrow$ Refactor $\rightarrow$ typecheck) within one isolated subagent session, preserving main session context shielding against Antigravity auto-compaction while eliminating multi-worker cold start latency.
_Avoid_: Multi-stage split, single-agent monolithic execution

**Adaptive Review Gate**:
The autonomous heuristic evaluated by the Pipeline Coordinator post-builder to determine whether Stage 2 (`code-reviewer`) is strictly required based on security attack surfaces, architectural blast radius, or subagent skeptical report signals, automatically skipping Stage 2 for clean, isolated leaf tickets to achieve rapid turnaround.
_Avoid_: Mandatory review on every ticket, manual review flag

**Targeted Seam Verification**:
The practice of scoping the primary session Double-Verification Gate strictly to the ticket's tested architectural seam and compiler check (`tsc --noEmit` and focused test command) rather than executing the entire project-wide test suite on individual ticket commits.
_Avoid_: Full regression run on every ticket, blind skip

**Unified Swarm Signal Protocol**:
The standardized, machine-readable Key-Value payload specification governing all asynchronous cross-conversation communications via ConnectRPC (`TICKET_RESOLVED_SIGNAL`, `CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`, `PR_RESULT`), eliminating ambiguous natural language prose and ensuring deterministic parsing across Command Center and Worker sessions.
_Avoid_: Free-form prose signaling, unstructured chat messages

**Last-Ticket Full Wakeup Invariant**:
The lifecycle orchestration rule requiring that resolving the final ticket in a task graph DAG dispatches a full ConnectRPC completion signal (`dag_complete: true`) to the Command Center, superseding legacy suppression ([SUPP-01]) to enable autonomous 100% dashboard completion updates, milestone celebration, and immediate generation of the Structured Session Brief for `/code-review`.
_Avoid_: Last-ticket signal suppression, dormant Command Center, human courier handoff

**Self-Conversation Guard**:
The defensive runtime mechanism inside ticket resolution helpers that inspects target and current conversation IDs (`target_conv_id == current_conv_id`), automatically bypassing ConnectRPC dispatch during single-tab workflows to prevent duplicate turn injection and race conditions while synchronizing disk state locally in-place.
_Avoid_: Self-signaling loop, single-tab race condition, duplicate turn collision

**Macro Phase Synchronization**:
The architectural separation of concerns where individual ticket markdown files (`.scratch/<feature-slug>/issues/*.md`) strictly track micro-level implementation resolution (`Status: resolved`), while macro-level feature readiness across SDLC phases (`implementation` $\to$ `code-review` $\to$ `security-audit` $\to$ `pr`) is synchronized exclusively within `.scratch/<feature-slug>/state.json`.
_Avoid_: Mass ticket status mutation, phase leakage into ticket metadata

**Dynamic Client Discovery**:
The 3-tier resolution cascade (`--client-path` argument $\to$ `AGENTAPI_CLIENT_PATH` environment variable $\to$ `Path.home() / .gemini/config/...` default) used by CLI resolution helpers to locate ConnectRPC execution binaries across diverse developer hosts, environments, and container runtimes without hardcoding absolute user home paths.
_Avoid_: Hardcoded user home path, brittle client lookup

**Non-Blocking Graceful Degradation**:
The reliability design principle treating cross-conversation IPC signals strictly as non-essential ergonomic accelerators, ensuring that Language Server outages, daemon restarts, or network timeouts never revert Git commits, corrupt on-disk ticket resolutions, or fail the execution CLI with non-zero exit codes.
_Avoid_: Hard failure on IPC timeout, commit rollback on signal error

**Dual-Mode Reviewer Invariant**:
The dispatch discipline preserving `agents/code-reviewer.md` as a strictly read-only auditor (`[read_file, run_command, send_message]`) for `/code-review`, while mandating `TypeName: "self"` with `Role: "Active Improvement Worker"` for Stage 2 in `/implement` to inherit file-mutation tools without compromising reviewer immutability.
_Avoid_: Write tool inflation on passive reviewer, lack of mutation tools on active worker, 9th subagent sprawl

**Fail-Safe Escalation Degradation**:
The resilience protocol activating when a Stage 2 review worker experiences IPC timeout, rate limit error, or model quota exhaustion, tagging the escalation as `ESCALATION_BYPASSED_TIMEOUT`, appending an explicit risk advisory to the ticket completion record, and advancing directly to the physical Double-Verification Gate in the primary terminal without looping retries or downgrading to low-reasoning models.
_Avoid_: Infinite retry loops on quota exhaustion, downgrading to low-reasoning models, silent drop of escalation warnings

**Command Center-Scoped Swarm**:
The operational constraint requiring that `/implement-spec` is invoked strictly within an active Command Center session that already houses a decomposed task graph (`.scratch/<feature-slug>/issues/`), decoupling specification validation and DAG confirmation from autonomous execution dispatch.
_Avoid_: Direct unvetted spec execution, bypassing task graph inspection

**Parallel Cross-Conversation Swarm**:
The swarm orchestration architecture where the Command Center concurrently spawns separate top-level Antigravity conversation sessions for all currently unblocked DAG frontier tickets across isolated Git worktrees, achieving true parallel implementation without context window contamination or workspace file collisions.
_Avoid_: Monolithic in-session multi-tasking, sequential single-tab blocking

**Fail-Fast Swarm Halt**:
The circuit breaker discipline in autonomous multi-ticket orchestration where any worker verification failure, build breakage, or unhandled exception immediately halts the entire swarm dispatch, preserves active ticket states on disk, and presents a structured diagnostic report to the operator rather than initiating speculative automated repair attempts.
_Avoid_: Unbounded speculative auto-healing, cascading failure propagation, building on broken foundations

**Dynamic Swarm Worker Pool**:
The concurrency-bounded dispatch mechanism enforcing a hard limit of 2-3 active parallel worker conversation tabs across DAG frontier tickets, replenishing open execution slots dynamically as workers complete and merge slices into the integration branch.
_Avoid_: Unbounded worker spawning, thread flooding, rate-limit starvation

**Atomic Integration Merge**:
The centralized procedure in the Command Center session where incoming verified worker branches (`ticket/<NN>-<slug>`) from isolated Git worktrees are non-fast-forward merged (`git merge --no-ff`) into the integration branch (`feat/spec-*`), followed by an immediate regression compiler/test check.
_Avoid_: Worker-side uncoordinated merging, fast-forward history obliteration

**Conflict Pause Invariant**:
The fail-fast safety protocol triggering an immediate halt of the autonomous swarm if an integration merge encounters unresolvable Git conflicts or regression test failures, escalating git status and conflicted files to the operator without automated destructive rebasing.
_Avoid_: Automated forced rebasing, silent conflict resolution, corrupted codebases

**Bounded Review Fix Loop**:
An autonomous error recovery protocol allowing the Command Center to dispatch at most one targeted fix worker session upon receiving a failing code review or security audit signal (`CODE_REVIEW_RESULT: FAIL`), halting immediately for human guidance if the subsequent re-review does not achieve full compliance.
_Avoid_: Unbounded auto-fix cycles, infinite review loops, speculative code generation

**Autonomous Swarm Teardown**:
The end-of-lifecycle procedure executed by the Command Center following successful pull request publication, which reconciles living specifications, creates a remote draft pull request, and purges all ephemeral Git worktrees and temporary ticket branches via `scripts/prune-worktrees.sh --force`.
_Avoid_: Lingering worktree disk pollution, orphan branch accumulation, manual PR creation

**Dual-Domain Attack Surface Matrix**:
The generalized Trigger H classification engine evaluating both Web attack surfaces (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, `middleware.ts`) and CLI / Tooling / Script attack surfaces (`scripts/**/*.sh`, `scripts/**/*.py` using `subprocess` or `sqlite3`, `hooks.json`, IPC `agentapi_client.py`), ensuring developer tooling and platform infrastructure diffs are evaluated for command injection, shell escapes, and path traversal prior to PR publication.
_Avoid_: Web-only attack surface assumptions, static Next.js regex bias, blind CLI script bypass

**Security Decision Audit Trail**:
The mandatory, single-line explanatory log emitted to chat by the Command Center during post-code-review phase routing, explicitly declaring whether `/security-audit` was triggered or bypassed along with the matched file list or 0-match reason, eliminating silent phase jumps and operator ambiguity.
_Avoid_: Silent security bypass, untracked phase jumping, hidden routing decisions

**Explicit Audit Override**:
The deterministic control mechanism allowing operators to force `/security-audit` execution regardless of automated pattern matching, activated via `audit_required: true` in review payloads or `--audit` / `--force-audit` flags in Command Center invocations.
_Avoid_: Inflexible pattern-only routing, unconfigurable phase bypass, hardcoded trigger gates

**Ticket Execution State Machine**:
The persistent JSON state tracking engine (`.scratch/<feature-slug>/execution-state.json`) initialized on Turn 1 of `/implement <NN>` that records stage-by-stage progression (`STAGE_1_PREFLIGHT` $\to$ `STAGE_2_BUILDER` $\to$ `STAGE_3_ADAPTIVE_REVIEW` $\to$ `STAGE_4_DOUBLE_VERIFY` $\to$ `STAGE_5_COMMIT_AND_RESOLVE`), preventing premature ticket resolution and guiding coordinator transitions after reactive wakeup.
_Avoid_: Unrecorded in-memory execution stage, premature resolution dispatch, jumping from Stage 1 to resolution

**State-Aware Stop Gate Disarm**:
The defensive lifecycle guard in `scripts/internal/adaptive_gate.py` that checks `.scratch/<feature-slug>/execution-state.json` before evaluating unsignaled commits, actively disarming auto-healing signal dispatch while an active ticket remains in pre-verification stages (`STAGE_2_BUILDER`, `STAGE_3_ADAPTIVE_REVIEW`, `STAGE_4_DOUBLE_VERIFY`).
_Avoid_: Intermediate subagent commit interception, duplicate TICKET_RESOLVED_SIGNAL dispatch, hijacking active worker sessions

**Phase Reporting CLI Helper**:
The unified CLI subcommand (`.agents/plugins/agy-matt/scripts/agy-matt report`, superseding legacy `scripts/report-phase.sh` and ConnectRPC IPC) standardizing post-implementation review and audit persistence (`CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`) in `state.json` and `task-graph.md`, enforcing an unambiguous STOP TURN directive.
_Avoid_: Unstructured prose review reporting, manual agentapi_client invocation, off-piste PR authoring in audit sessions

**Strict PR Airgap Invariant**:
The phase boundary rule strictly forbidding review and security audit sessions (`/code-review`, `/security-audit`) from drafting pull request bodies, modifying `.scratch/pr-body.md`, or executing `gh pr create`, isolating PR authoring exclusively to dedicated `/pr` sessions or Command Center delivery dispatchers, even when executing automated remediation via `--fix` ([AIRGAP-01], [AIRGAP-02]).
_Avoid_: PR drafting in security audit session, leaking downstream responsibilities into evaluation phases, context contamination, drafting PRs after `--fix` commits

**Coordinator Commit Authority**:
The architectural invariant concentrating Git commit creation exclusively in the primary Pipeline Coordinator session during Stage 4 following successful Double-Verification Gate clearance, barring background subagents in `Workspace: "inherit"` from creating intermediate commits on HEAD.
_Avoid_: Intermediate subagent git commits, phantom HEAD mutations, premature stop gate triggers

**Manual Operator-Controlled Main Flow**:
The developer-driven delivery pipeline where the human operator explicitly triggers each development phase (`/grill-with-docs`, `/to-spec`, `/to-tickets`, `/implement`, `/code-review`, `/security-audit`, `/pr`, `/retro`), maintaining full human agency, predictable observability, and pristine context boundaries through the Recommend-and-Stop invariant without programmatic cross-conversation IPC.
_Avoid_: Fully autonomous swarm, background courier daemon, unobserved auto-spawning tabs

**Filesystem-as-Truth Lifecycle**:
The state synchronization paradigm where ticket progress, phase transitions, and review findings are persisted deterministically in local files (`.scratch/<feature-slug>/task-graph.md`, ticket frontmatter under `.scratch/<feature-slug>/issues/`, and Git commits) rather than transient cross-conversation memory, background daemons, or network sockets.
_Avoid_: In-memory state bus, ConnectRPC cross-conversation signaling, socket-based state synchronization

**Ephemeral Worker Context**:
The swarm orchestration invariant where sequential pipeline stages (e.g. Stage 1 Builder and Stage 2 Active Improvement Worker) are executed by distinct, newly spawned subagents possessing 100% clean conversation histories, passing state strictly via compact structured markdown summaries rather than reusing exhausted conversation IDs.
_Avoid_: Session reuse, continuous worker conversation, long-turn subagent, context window accumulation

**Three-Tag Worker Handoff Contract**:
The standardized prompt enclosure structure (`<original_task>`, `<prior_attempt>`, `<instructions>`) used to transition execution from a primary worker to an improvement worker, encapsulating original ticket constraints, previous implementation deliverables, and active break-and-fix directives without leaking raw tool logs or verbose compiler transcripts.
_Avoid_: Raw log dump, unstructured handoff brief, conversational context bleeding

**Active Break-and-Fix Protocol**:
The adversarial quality enforcement loop executed by the Stage 2 improvement worker, mandating that the worker independently understand task requirements, actively formulate and execute edge-case failure probes against the prior implementation, patch defects in-place, and expand the test suite before submitting an audit report.
_Avoid_: Passive review, diff spot-check, rubber-stamp verification

**Bounded Verification Output Invariant**:
The coordinator execution constraint requiring the primary Pipeline Coordinator to emit only compressed test summaries (`Passed: X, Failed: 0, Exit: 0`) to the chat transcript upon clean Double-Verification Gate clearance, reserving verbose compiler and test traces exclusively for non-zero exit failures to maintain a lean primary context window (< 15k tokens).
_Avoid_: Verbose test streaming, uncompressed terminal dumping, raw log pollution

**Stage-Gated Single-Dispatch Invariant**:
The execution boundary rule strictly prohibiting background subagents (Stage 1 Builder and Stage 2 Active Improvement Worker) from mutating ticket statuses on disk in `.scratch/`, setting `Status: resolved`, or attempting cross-conversation ConnectRPC IPC. Ticket resolution via `.agents/plugins/agy-matt/scripts/agy-matt resolve` (superseding legacy `scripts/resolve-ticket.sh`) is solely authorized for the primary Pipeline Coordinator in Step 5 after the Double-Verification Gate exits with code 0, operating purely on disk with commit-based idempotency.
_Avoid_: Premature ticket resolution, subagent ticket status mutation, intermediate resolve-ticket execution

**Zero-IPC Filesystem-as-Truth Lifecycle**:
The operational architecture strictly eliminating autonomous ConnectRPC cross-conversation signaling (`agentapi_client.py send`, legacy `[SIG-01]`, `[SIG-02]`, `[WAKE-01]`, `commandCenterConversationId`) across all skills, rules, and runbooks, relying exclusively on local filesystem state, resilient CLI helpers, and operator-controlled hand-offs under Recommend-and-Stop discipline.
_Avoid_: Autonomous cross-conversation IPC, background notification sockets, wake-up daemon signaling

**Resilient Phase Reporting Cascade** *(Superseded by Unified Plugin CLI under ADR 0056/0059)*:
The legacy shell fallback pattern (`[ -f "./scripts/report-phase.sh" ] && ... || .agents/plugins/agy-matt/scripts/report-phase.sh`), superseded by direct invocation of `.agents/plugins/agy-matt/scripts/agy-matt report` (`scripts/agy_matt/phase.py`).
_Avoid_: Hardcoded script paths, consumer workspace Exit 127, unhandled plugin relative path resolution

**Ephemeral Remediation Worker**:
An isolated subagent (`Workspace: "inherit"`) dispatched during evaluation phases (`/code-review` or `/security-audit`) under an explicit `--fix` flag to apply verified in-place code patches and regression tests with pristine context before reporting completion.
_Avoid_: Manual multi-file patching, persistent reviewer session contamination, unverified stylistic edits

**Dual-Domain Threat Scoping**:
The automated detection process in `/security-audit` evaluating both Domain A (Web APIs, routes, server actions, client-server boundaries) and Domain B (CLI scripts, subprocess execution, shell interpolation, path traversal, file permissions) to determine whether an audit is required.
_Avoid_: Web-only security bias, skipping CLI tooling attack surfaces, unobserved shell injection vectors

**Dual-Layer Task Graph Cockpit**:
A unified visual and operational dashboard structure in `task-graph.md` comprising two synchronized layers: a top-level Macro Main Flow Lifecycle Tracker monitoring the 8 sequential software delivery phases, and a bottom-level Micro Ticket DAG and Status Progress Table tracking technical slice dependencies, blockers, and frontier tickets.
_Avoid_: Ticket-only graph, isolated DAG, flat task list

**Canonical On-Disk Task Graph (Unidirectional Dashboard Projection)**:
The persistent, purely generated Markdown cockpit (`.scratch/<feature-slug>/task-graph.md`) rendered unidirectionally and idempotently from the authoritative Feature State Store and on-disk ticket frontmatter. It is never patched in-place via regex and never parsed back as mutable state.
_Avoid_: Mutable Markdown state, regex-patched task graph, reverse-parsed dashboard, ephemeral brain artifact

**Universal Lean On-Disk Lifecycle Protocol**:
The comprehensive engineering operating model where all primary SDLC deliverables (Task Graphs, Two-Axis Code Review reports, and Semantic Security Audit reports) persist exclusively to the physical workspace filesystem under `.scratch/<feature-slug>/`, permanently barring Antigravity Brain UI artifact mirroring (`write_file` with `ArtifactMetadata` to `<appDataDir>/brain/`) and full transcript content dumps in favor of token-bounded chat summaries with clickable `file://` links.
_Avoid_: Brain artifact cards, mirrored UI projection, session-bound reports, transcript markdown dumps

**Lean On-Disk Task Graph Protocol**:
The architectural operating model where `.scratch/<feature-slug>/task-graph.md` is strictly the sole physical source of truth on disk, permanently prohibiting Antigravity Brain UI artifact mirroring (`brain/<conv-id>/task-graph.md`) and prohibiting full markdown progress tables or Mermaid DAG dumps in chat transcripts.
_Avoid_: Brain artifact mirroring, dual-state synchronization, transcript diagram dumps

**Lean 3-Line Summary Protocol**:
The standardized, token-bounded chat notification protocol strictly emitting 3 concise lines (`📊 **Progress**`, `🎯 **Active Frontier**`, `📁 **Task Graph**` with a clickable `file://` link) across Command Center, Worker Sessions, and CLI resolution helpers, eliminating transcript token bloat and LLM reasoning degradation.
_Avoid_: Full markdown table dump in chat, Mermaid transcript dump, verbose status chatter

**Main Flow Lifecycle Tracker**:
The structured tabular section within the Dual-Layer Task Graph Cockpit monitoring macro feature progression across all 8 SDLC phases (Inception, Spec, Tickets, Implementation Swarm, Code Review, Security Audit, PR, Retro), displaying phase numbers, status indicators, executing commands, and linked primary deliverables.
_Avoid_: Micro-only tracker, hidden lifecycle phases, unobserved phase status

**In-Place Dashboard Refresh**:
The autonomous procedure wherein the Command Center agent, upon receiving user input or ticket completion notices, re-scans `.scratch/<feature-slug>/` on disk, recalculates the active frontier, updates `.scratch/<feature-slug>/task-graph.md` directly on the workspace filesystem, and outputs a lean 3-line chat summary with a clickable `file://` link, preventing stale visual state without writing to `<appDataDir>/brain/`.
_Avoid_: Brain UI artifact write, stale dashboard view, passive command center, transcript table dump

**Evaluation Feedback Loop**:
The iterative remediation cycle occurring when post-implementation evaluation gates (`/code-review` or `/security-audit`) detect defects or vulnerabilities, prompting either an in-place remediation via `--fix` or a Command Center-mediated `/implement fix` turn with re-auditing bounded by a 2-cycle circuit breaker (`fixLoopCount <= 2`).
_Avoid_: Naive linear waterfall, infinite review loops, undocumented audit retries

**Dynamic Phase Status**:
The adaptive state indicators in the Main Flow Lifecycle Tracker reflecting real-world conditional execution (`✅ completed`, `🟡 in-progress`, `🔄 fix-loop (attempt N/2)`, `⏭️ bypassed (0 attack surface)`, `⚠️ escalated-to-human`), capturing non-linear feedback loops and skipped evaluation stages directly in the task dashboard.
_Avoid_: Binary pass/fail column, static checklist, inflexible phase progress

**Two-Stage Spec Swarm**:
The ephemeral swarm orchestration architecture in `/to-spec` where specification synthesis is decomposed into Stage 1 (Spec Drafter Worker synthesizing the initial draft to disk) and Stage 2 (Adversarial Spec Auditor operating with a pristine context window to physically inspect seams, inject failure scenarios, and patch the specification in-place), coordinated by the primary session without primary context window pollution.
_Avoid_: Single-session spec drafting, monolithic specification authoring, unverified spec generation

**Physical Seam Verification**:
The pre-specification grounding process where the adversarial auditor actively inspects target codebase files, module exports, and test runners via `read_file` to confirm that declared testing boundaries physically exist in the repository, flagging or correcting hallucinated interfaces before tickets are generated.
_Avoid_: Passive seam assumption, speculative interface drafting, ungrounded testing seam

**Adversarial Scenario Quota**:
The specification completeness constraint mandating that every behavioral requirement in a specification must include at least one negative or boundary scenario (`[ERR-xx]` or `[EDGE-xx]`) covering invalid boundary inputs, dependency/network failures, or state/concurrency conflicts, counteracting natural model happy-path bias.
_Avoid_: Happy-path only specification, optional error scenarios, unconstrained positive bias

**Mechanical Baseline Diff Check**:
The verification protocol ensuring that a brownfield delta specification (`--delta`) preserves all existing baseline scenarios from the living system specification (`docs/specs/<domain>/spec.md`) without silent omission, enforcing Additive Scenario Discipline unless explicitly declared under `## REMOVED Requirements`.
_Avoid_: Silent scenario loss, unverified baseline omission, accidental spec truncation

**Spec Drafter Worker**:
The Stage 1 ephemeral subagent (`TypeName: "self"`, `Role: "Spec Drafter"`, `Workspace: "inherit"`) responsible for synthesizing the initial greenfield or brownfield delta specification draft to disk based on settled architectural decisions and domain vocabulary.
_Avoid_: Monolithic coordinator drafting, unisolated context spec generation

**Adversarial Spec Auditor**:
The Stage 2 ephemeral subagent (`TypeName: "self"`, `Role: "Adversarial Spec Auditor"`, `Workspace: "inherit"`) dispatched with pristine context to physically inspect codebase seams via `read_file`, verify against baseline living specs, and inject required negative (`[ERR-xx]`) and boundary (`[EDGE-xx]`) scenarios in-place.
_Avoid_: Passive spec reviewer, rubber-stamp spec validation, ungrounded auditor

**Guarded Pipeline**:
The autonomous multi-ticket execution engine (`/implement-spec`) orchestrating the end-to-end delivery of an inspected task graph within a single Command Center session, combining automated sequential ticket draining, two-stage micro-swarms per ticket, Double-Verification Gates, anti-tautology scenario tracing, and milestone checkpoints without cross-conversation IPC.
_Avoid_: Blind auto-pilot, unconstrained autonomous loop, fragile cross-tab fleet

**Sequential Dependency Draining**:
The deterministic ticket execution strategy where unblocked DAG frontier tickets are processed sequentially against the integration branch HEAD, guaranteeing that each completed ticket is committed and verified before downstream dependents begin execution, eliminating Git merge contention and worktree index drift.
_Avoid_: Blind parallel worktrees, uncoordinated concurrent branching, speculative multi-ticket merges

**Anti-Tautology Invariant**:
The verification rule mandating that all automated tests generated during ticket implementation must explicitly reference a valid Living Specification scenario identifier (`// Scenario: [TAG-xx]`), prohibiting agents from authoring arbitrary self-validating tests that pass against deviant implementations.
_Avoid_: Tautological tests, self-referential test suites, unanchored unit tests

**Milestone Checkpoints**:
Explicit, interactive pause boundaries in the autonomous pipeline (Checkpoint 1: Post-Implementation Gate upon 100% DAG completion; Checkpoint 2: Pre-PR Release Gate after review and audit clearance) that present synthesized diff evidence and request human sign-off before advancing to publication.
_Avoid_: Unattended PR creation, uninspected macro transitions, silent phase advancement

**Command Center Session (CC Session)**:
The primary conversation session where Inception (Fase 1: `/grill-with-docs`), Specification (Fase 2: `/to-spec`), and DAG Ticket Generation (Fase 3: `/to-tickets`) occur, which subsequently anchors the feature lifecycle as the central state monitor, verification authority, and contextual starter prompt generator for fresh worker sessions.
_Avoid_: Master tab, conversation coordinator, primary loop, background supervisor

**Self-Contained Worker Starter Brief**:
The standardized, copy-pasteable markdown prompt generated by the Command Center agent for a fresh conversation session, encapsulating ticket path, architectural seams, spec scenario tags, verification commands, and strict completion protocol (commit, update task graph, and stop without drafting downstream prompts).
_Avoid_: Simple command prompt, blind invocation, ambiguous handoff, raw slash command

**Multi-Frontier Provisioning**:
The Command Center presentation pattern where multiple unblocked tickets on the active DAG frontier are emitted as discrete, ready-to-run copy-pasteable starter prompts, empowering the operator to execute them in parallel across multiple fresh tabs or sequentially in a single tab.
_Avoid_: Blind single-ticket queue, forced serial lock, unobserved parallel branches

**Self-Healing Task Graph Reconciler**:
The resilience protocol within the Command Center session where, upon operator report of ticket completion, the agent validates physical disk evidence (Git commit logs and ticket frontmatter) and automatically repairs or synchronizes `task-graph.md` if the worker session failed to update it, guaranteeing zero desynchronization.
_Avoid_: Blind user trust, passive state assumption, out-of-sync dashboard

**Contextual Evaluation Brief**:
The enriched starter prompt generated by the Command Center for post-implementation phases (`/code-review`, `/security-audit`, `/pr`) in fresh tabs, embedding living spec paths, modified git ranges, remediation protocols (`--fix`), and clear reporting instructions back to the Command Center.
_Avoid_: Bare slash command, ungrounded review prompt, missing spec context

**Three-Stage Ephemeral Bug Isolator Swarm**:
The multi-stage subagent orchestration architecture for `/diagnosing-bugs` that decouples bug investigation into Stage 1 (Ephemeral Isolator Worker - `bug-diagnoser`), Stage 2 (Adversarial Hypothesis & Falsification Worker), and Stage 3 (Opt-in Regression & Fix Worker), preserving pristine context windows across stages and preventing diagnostic context bloat.
_Avoid_: Monolithic debugging, single-session bug investigation, unisolated diagnosis

**Diagnostic Workspace**:
The canonical, isolated on-disk directory (`.scratch/diagnostics/<bug-id>/`) storing all diagnostic artifacts for a bug investigation, including the standalone reproduction script (`repro.sh`), hypothesis and falsification logs (`diagnosis.md`), active probe registry (`probes.json`), and candidate remediation patches.
_Avoid_: Scratch debug files, inline chat dumps, unorganized diagnostic logs

**Attack the Premise Circuit Breaker**:
The diagnostic safety protocol that halts code modification when two consecutive hypotheses or patch attempts fail against the deterministic regression command, strictly barring further edits until the shared premise is extracted (`<shared_premise>`) and empirically falsified (`<falsification_test>`).
_Avoid_: Patch retry loop, brute-force fixing, unexamined premise assumptions

**Architectural Seam Finding**:
A formal diagnostic finding emitted when a bug cannot be reproduced or guarded at any public module boundary without mocking internal private implementation details, triggering an automated escalation and handoff to `/improve-codebase-architecture` for module interface deepening.
_Avoid_: Untestable bug, internal mocking workaround, shallow test compromise

**Probe Registry Protocol**:
The deterministic tracking mechanism (`probes.json`) recording every temporary `[DEBUG-xxxx]` instrumentation tag inserted into source code during diagnostic falsification, guaranteeing zero-probe pollution prior to ticket resolution via mechanical verification (`git grep '[DEBUG-'`).
_Avoid_: Manual probe cleanup, console log pollution, forgotten debug statements

**Multi-Perspective 'Design It Twice' Architecture Swarm**:
The 3-stage subagent orchestration pipeline within `/improve-codebase-architecture` that adapts John Ousterhout's *Design It Twice* principle by deploying parallel ephemeral subagents (`design-explorer`) to explore competing interface archetypes (Stage 1), cross-critiquing them adversarially for failure modes and ergonomics (Stage 2), and synthesizing an optimal hybrid design with caller codemod migration assessment (Stage 3).
_Avoid_: Single-perspective design, uninspected interface lock-in, superficial refactoring

**Architecture Workspace Contract**:
The standardized, canonical on-disk directory (`.scratch/architecture/<module-slug>/`) isolating all architectural exploration artifacts—including variant proposals (`proposals/`), rival critiques (`critiques/`), the cross-examination debate matrix (`debate-matrix.md`), caller migration assessment (`migration-assessment.md`), and the interactive HTML report (`report.html`)—preserving the filesystem as the single source of truth without polluting chat context or source trees.
_Avoid_: In-memory architecture notes, chat transcript dumps, unorganized design scratchpads

**Archetypal Design Briefs**:
The structured contrasting mandates provided to Stage 1 `design-explorer` workers—Minimalist Deep Module (1-2 entry points, maximum encapsulation), Extensible Builder / Composable Pipeline (pluggable middleware, ports & adapters), and Common-Path Zero-Config (single-function convenience for 90% use cases)—preventing premature convergence on obvious or shallow interfaces.
_Avoid_: Monolithic design brief, unstructured interface brainstorming, biased single prompt

**Cross-Examination Debate Matrix**:
The synthesized multi-dimensional comparison table compiled in Stage 3 from rival cross-critiques, evaluating competing interface proposals across interface surface width, hidden complexity, edge-case failure modes, call-site friction, leaky abstractions, and deletion test leverage.
_Avoid_: Subjective pros/cons list, unverified architectural preference, informal design summary

**Dual Architecture Execution Scopes**:
The operational invocation model supporting both repository-wide structural discovery (`/improve-codebase-architecture`, which runs git churn scans and presents interactive visual candidate cards) and targeted module deepening (`/improve-codebase-architecture <module-path>`, which directly launches the 3-stage Design It Twice swarm for an explicit module seam), alongside the `--direct` single-turn escape hatch.
_Avoid_: Rigid repo-only scanning, manual-only module selection, forced all-or-nothing exploration

**Deterministic Task Graph Scaffolding**:
Programmatic, zero-improvisation generation of `.scratch/<feature-slug>/task-graph.md` executed strictly via CLI runner (`.agents/plugins/agy-matt/scripts/agy-matt render`, backed by `scripts/agy_matt/renderer.py`, superseding legacy `resolve_ticket.py --render-dashboard`), eliminating LLM authoring drift, hallucinatory prompt sections, and structural schema corruption.
_Avoid_: Manual task graph creation, LLM dashboard synthesis, free-text markdown drafting

**Clustered Subgraph Cockpit**:
A Mermaid `graph TD` architecture grouping ticket nodes into semantic visual subgraphs (`subgraph S_RESOLVED`, `subgraph S_FRONTIER`, `subgraph S_IN_PROGRESS`, `subgraph S_BLOCKED`) paired with explicit plaintext label annotations, providing theme-agnostic visual clustering without fragile CSS `classDef` rules.
_Avoid_: Colored CSS graph, flat Mermaid DAG, unclustered ticket nodes

**Topological DAG Integrity Gate**:
An automated cycle and deadlock validator employing topological sorting (Kahn's Algorithm) to assert the acyclic property and reject circular blockers prior to writing or refreshing task graph artifacts on disk.
_Avoid_: Blocker check, manual dependency review, unverified DAG topology

**Pre-Flight Branch Alignment Gate**:
The mandatory initial integrity check executed at Step 1 of `/to-spec` asserting a clean git working tree (`git status --porcelain`) and clean alignment to the base repository branch (`main`/`master`) before creating and switching to the dedicated feature branch (`feat/<feature-slug>`), preventing uncommitted pollution and accidental nested branches.
_Avoid_: Lazy branching, mid-implementation checkout, unverified branch creation

**Feature Branch Inception**:
The architectural principle establishing that a feature's dedicated Git branch (`feat/<feature-slug>`) must be initialized at the specification phase (`/to-spec`)—when the feature slug and scope crystallize—rather than deferred to the implementation phase (`/implement`), ensuring all living specifications, delta specs, and DAG task graphs are tracked within the feature's branch history from inception.
_Avoid_: Late branch creation, dirty main drafting, deferred feature branching

**Universal Feature Branch Naming**:
The canonical git branch naming convention standardizing on `feat/<feature-slug>` across all Main Flow skills (deprecating divergent prefixes like `feat/spec-<slug>`), paired with semantically distinct prefixes for bug remediation (`fix/<bug-slug>`) and architectural refactoring (`refactor/<module-slug>`).
_Avoid_: Divergent branch prefixes, spec-specific branch tags, inconsistent branch naming

**Installer Asset Parity**:
The distribution integrity invariant requiring every local and remote packaging or installation channel to deploy the exact same canonical set of runtime plugin assets, sanitized of bytecode caches and granted executable script/hook permissions.
_Avoid_: Divergent copy lists, partial installer bundle, manual asset sync

**Dual-Compatibility Plugin Manifest**:
The manifest authoring contract declaring native Antigravity visual discovery metadata (`logo`) alongside cross-ecosystem schema fields (`icon`, `hooks`) within `plugin.json`, ensuring native UI badge rendering without sacrificing external plugin audit conformance.
_Avoid_: Icon-only manifest, unverified logo path, undocumented manifest keys

**Identity-Matched Legacy Upgrade**:
The task graph migration rule preserving historical `resolved` statuses and verified commit hashes from pre-clustered flat task graphs if and only if the recorded ticket identity matches the current on-disk issue definition, preventing stale task graph collisions from overwriting newly scaffolded tickets.
_Avoid_: Blind commit inheritance, unconditional frontmatter reset, stale graph carryover

**Polyglot Verification Invariant**:
The language-agnostic subagent quality rule binding zero-error static analysis and test execution dynamically to the active repository's verification contract rather than a hardcoded single-language compiler, while strictly prohibiting type-suppression escape hatches across all ecosystems.
_Avoid_: Hardcoded `tsc`-only prompt, language-locked builder invariant, blind type suppression

**Subagent Orchestration Modules** *(Superseded by Native 1-Level Rules under ADR 0059)*:
The retired decomposition of Trigger A–H rules under `rules/orchestration/` and `rules/subagent-orchestration.md` (superseded under ADR 0059 because Antigravity's native 1-level `rules/` loader ignores nested subdirectories and non-`trigger:` sibling files, shifting workflow orchestration to `skills/` and `rules/AGENTS.md`).
_Avoid_: Monolithic orchestration rule, flat prompt dump, uncomposed trigger file

**Progressive Disclosure Ceiling**:
The soft structural threshold ($\le$ 250 lines) enforced on primary skill runbooks (`SKILL.md`), delegating deep operational error-handling tables, diagnostic catalogs, and edge-case matrices to dedicated files under `references/` to minimize context window bloat during initial skill routing and execution.
_Avoid_: Monolithic runbook, unpartitioned skill prompt, unbounded markdown file

**Skill Self-Containment**:
The architectural property where a skill bundle encapsulates 100% of its required templates, schemas, and references within its own directory hierarchy (`skills/<slug>/resources/` and `skills/<slug>/references/`), eliminating hidden coupling to shared root assets and enabling true standalone portability.
_Avoid_: Shared root dependency, cross-skill template leak, loose global assets

**Command Center Prompt Exclusivity**:
The architectural invariant designating the Command Center (CC) session as the exclusive conversation thread authorized to calculate active DAG frontiers, evaluate attack surfaces for downstream phases, and emit copy-pasteable execution prompts for subsequent workflow phases (`/implement`, `/code-review`, `/security-audit`, `/pr`, `/retro`).
_Avoid_: Worker prompt generation, distributed phase routing, decentralized handoff prompts

**Evaluation In-Session Remediation Window**:
The operational boundary allowing an evaluation session (`/code-review` or `/security-audit`) that detects blocking findings (`verdict: FAIL`) to advise the operator to invoke in-session auto-remediation (`/code-review --fix` or `/security-audit --fix`) within the same session tab. Once a clean `verdict: PASS` is achieved, this remediation window immediately seals, and the session must strictly direct the operator back to the Command Center without emitting downstream phase commands.
_Avoid_: Premature session jump during remediation, downstream phase hopping on PASS

**Session-Scoped Termination Invariant (Bifurcated Recommend-and-Stop)**:
The operational termination protocol distinguishing session responsibilities:
- In the **Command Center Session**: `Recommend-and-Stop` requires presenting the next unblocked starter prompt(s) or evaluation brief and halting execution.
- In **Worker & Evaluation Sessions** (`/implement`, `/code-review`, `/security-audit`, `/pr`): `Recommend-and-Stop` strictly requires confirming local execution, advising the operator to return to the Command Center, and halting execution immediately without generating downstream phase commands or calculating subsequent frontiers.
_Avoid_: Monolithic Recommend-and-Stop, worker downstream drift, blanket next-step emissions

**Polyglot Quality Standards**:
The architectural extension translating Total TypeScript rigor into equivalent strict typechecking, boundary parsing, and error-handling idioms across Python (`mypy --strict`, Pydantic v2 schemas), Go (minimal boundary interfaces, explicit error wrapping with `%w`), and Rust (ownership discipline, strict `Result<T, E>` / `Option<T>` with `?` operator over blind unwrap), codified under native 1-level `trigger: glob` rules (`rules/typescript-standards.md`, `rules/python-standards.md`, `rules/go-standards.md`, `rules/rust-standards.md`) and `rules/AGENTS.md` (superseding monolithic `rules/polyglot-standards.md`).
_Avoid_: TypeScript-only quality standards, loose typing in backends, ecosystem fragmentation

**Zero-Dependency AST Transformer (Stdlib AST Codemod)**:
The macro-refactoring pattern utilizing host standard libraries (such as Python 3 stdlib `ast.NodeTransformer` + `ast.unparse` or native TypeScript Compiler API) to perform deterministic, codebase-wide AST mutations in $<2$ seconds without requiring external compiler wrappers or global pip/npm dependencies inside the core plugin.
_Avoid_: Third-party wrapper codemod, regex batch replacement, unverified batch modification

**Polyglot Compiler Cascade**:
The deterministic 4-tier compiler verification cascade in `scripts/codemod.sh` and execution gates that dynamically infers and executes post-transformation verification (`tsc --noEmit`, `mypy --strict`, `cargo check`, or `go vet`) based on CLI arguments, project build scripts, and root configuration manifests, automatically triggering `git checkout -- .` on syntax or typing regressions.
_Avoid_: Hardcoded tsc runner, blind language assumptions, manual compiler flag passing

**Dual-Mode Polyglot Fixtures**:
Type-safe test state and fixture generation (`/scenario`) synthesized directly from domain models across multiple programming languages, providing deterministic in-memory mock objects (`--memory`) for unit TDD and topologically sorted relational database seeders (`--db`) with foreign-key integrity for worktree integration tests.
_Avoid_: Hand-rolled mock dicts, raw untyped SQL seeders, divergent fixture generators

**Polyglot Threat Vector Matrix**:
The cross-ecosystem vulnerability classification mapping the 5 full-stack threat vectors (IDOR/tenancy, unauthenticated boundary endpoints, schema validation, mass assignment, and secret exposure) across TypeScript (Next.js/Prisma), Python (FastAPI/SQLAlchemy/Django), Go (Gin/GORM/sqlc), and Rust (Axum/Actix/SQLx).
_Avoid_: Single-framework security audit, frontend-only threat modeling, surface-level regex audits

**Thesis-Antithesis Fact Verification**:
The dialectical two-stage research methodology in `/research` where an initial primary fact-finding investigation (Thesis) is systematically attacked by an independent adversarial fact-checker (Antithesis) in an isolated context to discover version incompatibilities, deprecations, and unverified assumptions before finalizing findings.
_Avoid_: Dual-agent research, peer review, unverified fact collection

**Adversarial Fact-Checker**:
The ephemeral Stage 2 subagent role running with a pristine context window that aggressively probes research claims, verifies physical compatibility with local repository manifests (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`), and invalidates broken code snippets or deprecated APIs.
_Avoid_: Research reviewer, critic, passive summary editor

**Bounded Citation Note**:
A structured, on-disk Markdown research report stored in `.scratch/research/<slug>.md` pairing every technical assertion with authoritative Tier 1 or Tier 2 citations, documenting an explicit `Invalidation & Antithesis Audit` section, and reporting to the chat transcript strictly via $\le 3$ summary bullet points.
_Avoid_: Research dump, chat summary, unlinked report

**Snippet Compilation Gate**:
The verification invariant requiring code examples in research notes to either pass syntax/type validation or be explicitly tagged with `[UNVERIFIED_SNIPPET]` or `[THEORETICAL]`, preventing hallucinated or broken code from migrating downstream into specifications or implementation tickets.
_Avoid_: Snippet test, code linting, unverified code inclusion

**Direct Research Escape Hatch (`--direct`)**:
The operational bypass flag (`/research <query> --direct`) permitting the Pipeline Coordinator to dispatch a single-stage fact-finding subagent without the Stage 2 adversarial audit for low-risk, trivial lookups.
_Avoid_: Fast search, single research, unchecked bypass

**Pluggable Discovery Provider**:
The retrieval architecture in `/research` enabling opt-in neural search backends (such as Exa.ai or Context7) when specific environment variables (`EXA_API_KEY`, `CONTEXT7_TOKEN`) are detected, while gracefully defaulting to native Antigravity primitives (`search_web`, `read_file`) with zero external configuration or subscription requirements.
_Avoid_: Hardcoded search engine, proprietary search lock-in, mandatory API key

**Ultra-Lean Handoff**:
The minimal, single-line copy-pasteable slash command handoff emitted exclusively by the Command Center (`/implement <explicit-path>`, `/code-review --fix`, `/security-audit --fix`, `/pr`) enclosed in 4-backtick bash code blocks, eliminating multi-line prompt sediment and narrative language lock-in.
_Avoid_: Multi-line starter prompt, prompt template, verbose handoff block

**Metadata Sediment**:
Redundant multi-line boilerplate, instructions, and context echoed in chat prompts that already exist deterministically in on-disk specifications (`spec.md`), issue files (`issues/*.md`), or Git history.
_Avoid_: Prompt boilerplate, context clutter, redundant instructions

**Evaluation Phase Readiness State**:
An explicit, intermediate lifecycle status (`⏳ ready-for-review`, `⏳ ready-for-audit`, `⏳ ready-for-pr`) in the Layer 1 Lifecycle Table of `.scratch/<feature-slug>/task-graph.md` indicating that all upstream prerequisites are satisfied and the downstream evaluation phase is unblocked, but execution has not yet commenced in an active session.
_Avoid_: False in-progress, premature execution state, passive pending

**Phase Start Claim Protocol**:
The operational command (`.agents/plugins/agy-matt/scripts/agy-matt report <phase> --start`, superseding legacy `./scripts/report-phase.sh`) executed at Step 1 of an evaluation runbook (`/code-review`, `/security-audit`, `/pr`) that atomically transitions the phase status from `⏳ ready-for-<phase>` to `🟡 in-progress` in `.scratch/<feature-slug>/task-graph.md`.
_Avoid_: Auto-in-progress, silent start, unrecorded evaluation start

**Implement-Spawn Engine**:
An ergonomic accelerator skill (`/implement-spawn`) operating within the Command Center that parses unblocked tickets from natural language prompts, quotes, or CLI flags and programmatically spawns fresh worker conversation tabs via `agentapi new-conversation`, eliminating manual copy-paste friction while preserving strict operator agency.
_Avoid_: Autonomous swarm runner, full-auto ticket drainer, manual tab copy-paste

**One-Way Tab Spawning**:
The decoupled, fire-and-forget orchestration model where the Command Center launches dedicated worker tabs with ultra-lean 1-line `/implement` starter commands without establishing cross-conversation IPC return signals or background auto-waking mechanisms, preserving clean context windows and full operator oversight.
_Avoid_: Cross-conversation IPC, two-way signaling loop, auto-waking worker

**Autonomous Pre-Flight Reconcile**:
The automated filesystem inspection step executed prior to ticket spawning (via `.agents/plugins/agy-matt/scripts/agy-matt reconcile`, superseding legacy `./scripts/resolve-ticket.sh --reconcile`) that audits Git commit history on HEAD and ticket frontmatter under `.scratch/<feature-slug>/issues/`, self-healing any unsynchronized ticket states and refreshing the active frontier before launching new tabs.
_Avoid_: Stale frontier spawning, manual state syncing, unverified ticket launches

**Ticket Ingestion & Blocker Validation Gate**:
The deterministic parsing and verification pipeline within `/implement-spawn` that extracts target ticket identifiers from quoted text or explicit numeric arguments, verifies their existence on disk, confirms all topological blockers are `Status: resolved`, and atomically claims the ticket to prevent duplicate spawning.
_Avoid_: Unchecked ticket spawning, regex-only parsing, hallucinated ticket launch

**Physical Seam Mutual Exclusion Invariant**:
The fundamental DAG construction rule requiring that two or more tickets sharing the same physical source file seam must NEVER occupy the active unblocked frontier simultaneously. The downstream ticket must declare an explicit `Blocked by:` dependency on the upstream ticket, serializing execution to eliminate working tree contention, test pollution, and `.git/index.lock` collisions.
_Avoid_: Blind parallel frontier, file race condition, concurrent same-file editing

**Seam Collision Detector**:
The static DAG and runtime validation check (in `/to-tickets` and `/implement-spawn`) that inspects the `**Seam:**` metadata across all candidate frontier tickets and rejects concurrent multi-tab dispatch if duplicate target file paths are detected, automatically forcing sequential execution.
_Avoid_: Unchecked multi-tab launch, silent file overwrite, git collision ignore

**Strict Commit Reconciliation**:
The deterministic ticket-to-commit matching rule requiring explicit ticket identifiers (`ticket <id>`, `[<id>]`, `(#<id>)`) in Git commit messages, strictly barring heuristic inference based purely on modified file seams (*Zero Seam-Only Inference*).
_Avoid_: Heuristic matching, seam-based commit matching, bare number inference

**Hybrid Watcher**:
A zero-token background observation daemon combining low-latency (2-second) local filesystem polling on completion tokens (`.pending_signal_<tid>.json`) with periodic (5-minute) non-disruptive heartbeat logs and extended lifecycle bounds (3600s), eliminating premature timeout wakeups on long-running tickets.
_Avoid_: Cron poller, hard-timeout watcher, chat-polling watcher

**Unified Auto-Backgrounding**:
The execution contract in `.agents/plugins/agy-matt/scripts/agy-matt spawn --watch` (superseding legacy `implement-spawn.sh --auto`) that automatically monitors the filesystem background watcher process directly upon spawning worker tabs, guaranteeing persistent monitoring without requiring secondary orchestrator tool dispatches.
_Avoid_: Manual watcher dispatch, multi-step tab spawning, orchestrator memory dependency

**Workspace Boundary Guard**:
The defensive lifecycle hook isolation architecture ensuring that globally registered Antigravity plugin hooks (`hooks.json`) do not execute commands against, block, or pollute unrelated host workspaces. It combines shell pre-check wrappers in `hooks.json` with payload qualification checks in hook runners.
_Avoid_: Unbounded global hook, foreign project gating, workspace hook pollution

**Workspace Qualification Heuristic**:
The 3-point deterministic validation protocol used by `agy-matt` lifecycle hooks to verify whether an active workspace is explicitly configured for `agy-matt` (authoring repository root, presence of `.agents/plugins/agy-matt/`, or explicit `CONSTRAINTS.md` / `.agents/matt-gate.json`), causing hooks to exit 0 (no-op) immediately on unqualified workspaces.
_Avoid_: Blind workspace execution, universal project gating

**Feature State Store**:
The canonical, schema-validated JSON persistence file (`.scratch/<feature-slug>/state.json`, unifying legacy `session.json` metadata, phase transitions, normalized commit records, and ticket runtime state) that serves alongside ticket frontmatter as the sole authoritative source of truth for Main Flow orchestration.
_Avoid_: Regex-scraped Markdown state, split phaseOverrides drift, mutable dashboard tables

**Plugin-Private Runtime Namespace**:
The isolated Python package namespace (`scripts/agy_matt/`) whose modules resolve imports strictly relative to the plugin installation root rather than the host workspace working directory, eliminating module shadowing against consumer repositories that contain their own `scripts/internal/` directory.
_Avoid_: Shared `scripts.internal` import collision, workspace-shadowed runtime, monolithic 40k-line utility dump

**Dual-Engine Multi-Ticket Orchestration**:
The calibrated Antigravity 2.x execution model pairing native `/swarm` (`workspace: "share"` worktree isolation) as the primary engine for parallel multi-ticket waves, hardened `/implement-spawn` (serialized default concurrency on shared working trees with CLI multi-wave auto-chaining) for standalone sidebar tabs, and `run_workflow` exclusively for read-only discovery and evaluation fan-outs.
_Avoid_: Unisolated parallel tabs on shared working tree, single-ticket wakeup thrashing, interactive mutations inside `run_workflow`

**Inherit-First Model Policy**:
The default model routing invariant requiring all bundled subagents (`agents/*.md`) and `/implement-spawn` fallback sessions to inherit the operator's active model tier without hardcoded legacy pins (`pro`/`flash`), reserving explicit model selection for opt-in CLI overrides and native `/swarm` **Work-Type Dynamic Model Tiering** via `swarm{action: "models"}`.
_Avoid_: Hardcoded legacy tier pinning, silent model downgrading, forced `--model=flash` default

**Unified Plugin CLI**:
The single canonical, workspace-scoped plugin-root-aware command-line entrypoint (`.agents/plugins/agy-matt/scripts/agy-matt <subcommand>`) exposing `spawn`, `claim`, `resolve`, `report`, `render`, `reconcile`, `spec`, `status`, and `update` backed by `scripts/agy_matt/`, eliminating global PATH symlinks (`~/.local/bin/agy-matt`), fragile shell fallback chains, and hardcoded workspace `./scripts/...` assumptions while keeping legacy `.sh` files as thin delegating shims.
_Avoid_: Global CLI symlink (`~/.local/bin/agy-matt`), shell `&& ... || ...` fallback chains, workspace-hardcoded `./scripts/` paths, fragmented script entrypoints

**Inactivity-Based Stall Detection**:
The worker health monitoring heuristic that measures real inactivity by combining `state.json` / `execution-state.json` timestamps with worker `transcript.jsonl` modification times, distinguishing healthy long-running workers from genuinely hung sessions rather than tripping false alarms on wall-clock duration.
_Avoid_: Wall-clock duration timeout, blind stall alert, manual transcript tailing

**Branch-First Inception Commit**:
The `/to-spec` pre-flight sequencing invariant that validates the feature slug, checks base-branch alignment, and executes `git checkout -b feat/<slug>` before committing domain inception documents (`GLOSSARY.md`, `GLOSSARY-MAP.md`, `CONTEXT.md`, `docs/adr/*`, or custom docs declared in `docs/agents/domain.md`), guaranteeing `main` stays completely free of inception commits.
_Avoid_: Pre-checkout commit on `main`, `GLOSSARY.md`-only whitelist, dirty base branch

**Session-Scoped Sandbox Fallback**:
The host execution protocol that attempts sandboxed commands first once per session and switches to direct `BypassSandbox: true` for the remainder of that session only after encountering the Linux `readonly /etc/*: globs not supported` error, preserving Antigravity's native sandbox posture on healthy hosts.
_Avoid_: Unconditional pre-emptive sandbox bypass, repeated failing sandbox round-trips

**Consumer Plugin Boundary Guard**:
The universal operational isolation invariant in `/retro` prohibiting direct edits to installed plugin bundle directories (`.agents/plugins/agy-matt/**` and `~/.gemini/config/plugins/agy-matt/**`) in both Consumer Mode and Authoring Mode; in Consumer Mode, environment remediations are confined strictly to workspace-owned targets (`AGENTS.md`, `CODING_STANDARDS.md`, `.agents/rules/*.md`, `.agents/hooks.json`, project scripts, and CI/linter configs), while Authoring Mode edits canonical source files at the repository root.
_Avoid_: Local vendor patching, mutating installed plugin bundles, editing `.agents/plugins/agy-matt/` in consumer or authoring repos

**Authoring vs. Consumer Mode Detection**:
The deterministic workspace classification rule checking whether `<workspace_root>/plugin.json` exists with exact `"name": "agy-matt"` outside plugin installation paths to distinguish the `agy-matt` authoring repository from downstream consumer workspaces, defaulting fail-closed to Consumer Mode.
_Avoid_: Heuristic repo guessing, checking only for any `plugin.json`, assuming authoring paths in consumer repos

**Upstream Plugin Friction Report**:
A dedicated read-only triage bucket in `/retro` proposals—paired with an opt-in portable note at `.scratch/retro-upstream-agy-matt.md` written only upon operator approval—capturing session friction caused by bugs or gaps in `agy-matt` itself without modifying the local vendored plugin bundle.
_Avoid_: Silently patching vendor bundle, mixing upstream plugin bugs with consumer project fixes

**Three-Stage Main Flow Lifecycle**:
The canonical 3-stage, 7-phase delivery pipeline tracked by `state.json` (`PHASE_KEYS = ("1".."7")`) and `task-graph.md` (`Stage I: Inception & Architecture` Phases 1–3, `Stage II: Implementation Swarm` Phase 4, and `Stage III: Verification & Delivery` Phases 5–7 terminating cleanly at `/pr`), positioning `/retro` strictly as an on-demand Engineering Operation.
_Avoid_: Mandatory Stage IV retrospective gate, lingering Phase 8 `ready-for-retro` status

**Global Install Prohibition**:
The distribution policy strictly forbidding global machine-level installation (`~/.gemini/config/plugins/agy-matt`) and global CLI symlinks (`~/.local/bin/agy-matt`), enforcing hard non-zero rejection of `--global` flags across all installers while providing an explicit `--purge-global` cleanup mechanism for legacy installations.
_Avoid_: Dual-scope global support, silent global fallback, machine-wide plugin symlinks

**Isolated Physical Self-Hosting**:
The dogfooding deployment model inside the `agy-matt` authoring repository where the active workspace plugin (`.agents/plugins/agy-matt/`) is installed as a gitignored, standalone physical runtime bundle fetched from GitHub rather than a `../..` symlink, eliminating self-bricking during feature-branch edits to `skills/`, `rules/`, or `scripts/`.
_Avoid_: Live self-symlink (`../..`), in-place source-as-runtime coupling, committed self-copy

**Atomic Plugin Self-Update**:
The built-in per-project update mechanism (`.agents/plugins/agy-matt/scripts/agy-matt update`) that downloads and validates the canonical 9-asset runtime bundle from GitHub in a temporary staging directory before atomically replacing `.agents/plugins/agy-matt/` with rollback on failure, enabling independent project updates without external wrapper scripts or Git submodules.
_Avoid_: Manual copy-paste updates, committed project updater wrappers, in-place partial overwrites

**Authoring-Only Root Manifesto**:
The strict separation of concerns in the `agy-matt` repository where root `AGENTS.md` carries solely lightweight authoring-repo invariants (language policy, pure plugin layout, startup pointers, and GitHub-first workspace release rules), delegating all engineering standards and workflow rules exclusively to `.agents/plugins/agy-matt/rules/AGENTS.md` to eliminate dual-context duplication.
_Avoid_: Root skill catalog duplication, bloated root `AGENTS.md`, stale rule mirror

**Safe Self-Bootstrapping Migration**:
The Expand-Contract sequencing invariant for modifying `agy-matt`'s own distribution and runtime infrastructure without interrupting active dogfooding workflows: isolating `.agents/plugins/agy-matt/` to a physical GitHub snapshot first, expanding replacement tooling before contracting legacy flags, updating validators and tests in atomic lockstep per slice, and purging global installations only after post-merge verification.
_Avoid_: Big-bang global deletion mid-flight, live symlink self-mutation, unsynchronized parity removals

**Native-First Platform Alignment**:
The architectural evaluation policy benchmarking custom plugin components against current Google Antigravity native primitives and specifications, deprecating or simplifying custom layers whenever native capabilities match or exceed them and retaining custom logic solely for demonstrable unique value.
_Avoid_: Custom wrapper loyalty, blind native duplication, platform-blind maintenance

**Audit Ledger**:
The persistent, cross-phase registry (`AUDIT-LEDGER.md`) recording immutable finding IDs, four-quadrant verdicts (`KEEP`, `SYNC`, `DEPRECATE`, `ADD`), evidence, and cross-file conflict links so multi-session repository audits remain synchronized across context boundaries.
_Avoid_: Chat-only audit notes, single-turn review dump

**Cross-Phase Inbox**:
The persistent handoff queue (`cross-phase-inbox.md`) capturing verification checks discovered during one audit phase that must be empirically resolved in a downstream phase prior to final synthesis.
_Avoid_: Implicit follow-up, cross-session mental todo

**Structural vs. Prose Validation**:
The mechanical integrity philosophy prioritizing machine-verifiable structural and behavioral contracts (manifest schemas, internal link integrity, frontmatter, static typing, routing evals, and CLI/state tests) over brittle regex assertions on markdown prose, enabling rule and skill simplification without cascading false test failures.
_Avoid_: Prose-regex policing, markdown phrase locking, brittle doc assertions

**Clean-Cut Migration Posture**:
The maintenance policy favoring decisive retirement of obsolete legacy shims, deprecated state formats, and redundant wrappers in a single coordinated `agy-matt update` release rather than maintaining indefinite backward-compatibility layers across consumer workspaces.
_Avoid_: Indefinite shim retention, permanent dual-layer legacy

**Fast-Track Lite Execution**:
The standalone single-session workflow (`/lite`) designed for small, scoped changes (1–3 files, targeted refactors, or bug fixes) that bypasses `/to-spec` and `/to-tickets` ceremony while preserving adversarial critique, checklist scoping, TDD verification, and fresh-context diff review without diluting `/implement`'s strict DAG-ticket invariants.
_Avoid_: Ad-hoc unguarded coding, `/implement --lite` overload, full spec ceremony for trivial tasks

**Hybrid Spec Drift Audit**:
The two-layer verification capability combining deterministic mechanical checking (`agy-matt spec drift` validating living spec seams, referenced paths, and symbols against disk) with read-only semantic subagent inspection (`/spec-drift` auditing behavioral divergence between `docs/specs/<domain>/spec.md`, `GLOSSARY.md`, and live code into `.scratch/reports/`).
_Avoid_: Prompt-only drift guessing, mechanical-only path linting, mixing domain drift into `/retro`

**Assumption Lifecycle Tagging**:
The explicit epistemic status contract tracking unverified external contracts across shaping, specification, and review: `[⚠️ UNVERIFIED]` hard-blocks `agy-matt spec validate --strict` until resolved empirically or explicitly downgraded to `[⏳ ACK]` with a scheduled empirical test, and any `[⏳ ACK]` lingering in implementation diffs is flagged during `/code-review` until the scheduled test exists and passes.
_Avoid_: Silent unverified assumptions, untraceable TODO comments, advisory-only unverified contracts

**Paraphrase-First Comprehension Gate**:
The Stage 2 `/to-spec` self-containment test requiring the fresh-context Adversarial Spec Auditor to write a 2–5 sentence naive-reader paraphrase (*What this proposes* and *Current system baseline per spec*) prior to detailed auditing, immediately flagging unparaphrasable requirements as blockers to expose unstated chat-context assumptions.
_Avoid_: Glossary-only term scan, author-session comprehension check

**Zero-Decision Spec Rule**:
The specification completeness invariant requiring `.scratch/<feature-slug>/spec.md` to settle all architectural, schema, API, and error-handling choices before `/to-tickets` so downstream `spec-implementer` workers execute faithfully without inventing unapproved design decisions.
_Avoid_: Implementer-decided schemas, open-ended spec handoffs

**Failed-Reviewer Guard**:
The evaluation reliability invariant in `/code-review`, `/security-audit`, and `/lite` requiring that any reviewer subagent that times out, errors, or returns empty output is retried at most once and otherwise recorded as `NOT_RUN` (never `PASS` or zero findings), hard-blocking `agy-matt report ... PASS` until a valid audit executes.
_Avoid_: Treating timed-out reviewer as PASS, silent axis omission

**Four-Category Review Triage**:
The disciplined evaluation classification contract mapping every review finding to strictly one category—`PROPOSE FIX` (valid patch), `CONTEST` (requires checkable file/symbol evidence), `ESCALATE` (out-of-band/verbal context requiring human decision; cannot auto-pass), or `DECLINE` (non-blocking Nit)—paired with Settled-vs-Fixed re-opening and churn escalation within the existing `fixLoopCount >= 2` circuit breaker.
_Avoid_: Unsubstantiated "intentional" dismissals, auto-passing external context gaps, unbounded review loops

**TRIZ False-Compromise Lens**:
An opt-in Stage 2 cross-examination check in `/improve-codebase-architecture` (`design-explorer`, backed by a compact 10-pattern reference catalog) that surfaces unexamined architectural compromises while enforcing `"No false compromise detected"` on balanced designs and mandatory *Secondary Operational Liabilities* on every proposed pattern.
_Avoid_: Mandatory TRIZ ceremony, speculative pattern inflation, unlisted operational trade-offs

**Explicit Drift-Ignore Directive**:
The auditable, line-level HTML comment marker (`<!-- drift-ignore -->`) in Tier 3 Living Specifications that exempts an illustrative prose line from `SpecDriftChecker` `missing_path` and `missing_symbol` checks without relying on fragile natural-language heuristics and without ever suppressing `lingering_assumption_tag` findings.
_Avoid_: Natural-language prose regex heuristics (`like`/`e.g.`), silent drift suppression, global spec ignore flags

**Unified In-Process Auto-Watch**:
The execution contract in `agy-matt spawn --auto` routing both Antigravity Command Center (`ANTIGRAVITY_AGENT=1`) and standalone terminal invocations directly into the in-process `run_multi_wave_loop()` watcher (supporting `--single-wave`), retiring legacy detached OS watcher daemons (`AGY_DETACH_WATCHER=1`) in alignment with ADR 0059.
_Avoid_: Detached OS watcher daemon, orphan background polling process, ignored `--auto` flag

**Bounded Drift Inspection**:
The defensive file-reading invariant in `SpecDriftChecker` enforcing explicit byte ceilings (`2 MiB` for Living Spec Markdown files, `5 MiB` for `.py`/`.ts`/`.tsx`/`.js`/`.jsx` seam source files) prior to `read_bytes()` / `ast.parse()` and recording paths in `checked_specs` strictly after bounded read and UTF-8 decode succeed.
_Avoid_: Unbounded `read_bytes()`, speculative `checked_specs` logging prior to IO verification

**Sandbox-Native Test Transport**:
The dual-mode test harness strategy for `updater.py` and `install.sh` test suites that keeps production `http://`/`https://`-only URL validation strictly intact while using in-process `urllib` mock handlers and sandbox-fallback `curl` shims (validating `--proto '=http,https'`) whenever loopback `127.0.0.1` sockets are blocked by the sandbox, seamlessly executing real loopback HTTP whenever host or CI sockets are permitted.
_Avoid_: Allowing `file://` URLs in production updater/installer, silent test skipping (`False Green`), mandatory unsandboxed-only unit tests

**Explicit Security Gate Bypass**:
The atomic CLI state-transition contract (`agy-matt report security-audit PASS --bypassed --bypass-reason "<reason>"`) invoked by the Command Center (on zero Dual-Domain attack-surface matches) or `/security-audit` Step 1.4 (*Lean Bypass*) to record Phase 6 as `⏭️ bypassed (<reason>)` with deliverable `N/A (bypassed)`, default `activePhase` to `"pr"`, and unlock Phase 7 from `⬜ pending` to `⏳ ready-for-pr` in `.scratch/<feature-slug>/state.json`.
_Avoid_: Manual `activePhase: "pr"` edits, implicit Phase 6 skipping, premature `ready-for-pr` during Phase 5

**Stale-Bypass Trigger H Guard**:
The `/pr` clearance consumption invariant that honors a recorded Phase 6 `⏭️ bypassed (<reason>)` state in `.scratch/<feature-slug>/state.json` (rendering `- **Security Audit:** BYPASSED (<reason>)` in `## Ship Decision` without invoking standalone `/ship` `security-auditor` fallback), while re-activating Trigger H if and only if commits beyond `state.reviewedCommits` introduce Domain A or Domain B attack-surface changes.
_Avoid_: Treating bypassed Phase 6 as missing standalone report, blindly skipping security review after post-bypass attack-surface commits

**Native Progress Telemetry**:
The Antigravity 2.x Native-First orchestration UX discipline (ADR 0063) that delegates all in-flight progress, subagent dispatch visibility, and stage tracking exclusively to Antigravity's native UI primitives (`update_steps` with plain imperative titles free of `"Stage 1"`/`"Stage 2"` plan prefixes, `update_focus`, and silent `invoke_subagent` calls rendered as native `Started <Role>` cards), banning manual cosmetic progress blockquotes in chat while retaining functional decision logs and risk advisories.
_Avoid_: Manual `> 🚀 **Stage 1 ...**` / `> 🔍 **Stage 2 ...**` progress blockquotes, redundant "Standing by for completion..." chat bubbles, `"Stage N"` prefixes in `update_steps` titles

**Per-Wave Command Center Sync**:
The Command Center auto-chaining pattern (ADR 0064) executing `/implement-spawn --frontier --auto --single-wave` inside Antigravity so each completed wave (`SINGLE_WAVE_COMPLETE`) reactively wakes the Command Center to refresh live `state.json` telemetry (including persisted `TicketState.conversationId`), update native `update_steps` per ticket, render the Canonical CC Progress Card, and immediately launch the next unblocked wave, while standalone terminal `--frontier --auto` retains unattended multi-wave looping with `[WAVE_SPAWNED]` and `[TICKET_RESOLVED]` stdout events.
_Avoid_: Frozen Wave-1 Command Center transcripts during multi-wave execution, guessing active ticket links from stale chat history

**Canonical CC Progress Card**:
The standardized 3-bullet Markdown list (`- 📊 **Progress**: ...`, `- 🛠️ **Active**: ...`, `- 📁 **Task Graph**: ...`) hydrated strictly from live `agy-matt status --json --feature <slug>` output whenever the Command Center reports spawn status, wave transitions, or progress inquiries—preventing CommonMark single-newline paragraph collapse and stale ticket references.
_Avoid_: Unstructured ad-hoc status prose, single-newline non-bullet blocks that collapse onto one line, recycling prior turn ticket links without querying live state

**DAG-Aware Native Swarm**:
The primary multi-wave parallel execution protocol combining Antigravity's native `/swarm` (`workspace: "share"`) in a fresh tab with `agy-matt` DAG state management (`state.json`, `agy-matt claim`, `agy-matt resolve`, and `agy-matt status --json`), packaged as a focused reference playbook (`skills/to-tickets/references/swarm-dag-playbook.md`) rather than a separate skill, auto-chaining orthogonal waves (Wave 1 to Wave N) up to an advisory `<= 8`-ticket soft cap before reporting `DAG_COMPLETE` back to the Command Center tab (Strict CC Hub).
_Avoid_: Generic ungrounded `/swarm`, custom 28th `/swarm-dag` skill, emitting `/code-review --fix` directly inside the `/swarm` tab, running `/swarm` inside the Command Center tab

**Worktree-Commit-Then-Land Contract**:
The ownership boundary governing isolated `workspace: "share"` workers inside a DAG-Aware Native Swarm: each `@author` worker commits verified TDD changes atomically on its isolated worktree branch (without calling `agy-matt resolve`), while the Swarm Coordinator merges or cherry-picks the branch onto `feat/<feature-slug>`, passes the physical Double-Verification Gate on `HEAD`, executes `agy-matt resolve`, and only then terminates the worker via `swarm{action: "kill"}`.
_Avoid_: Uncommitted patch scraping across worktrees, worker-side `agy-matt resolve`, conflating `/implement` `[PRUNE-01]` shared-branch commit bans with isolated `share` worktrees

**Antigravity Orchestrator Mode**:
Antigravity's native dual-model conversation setting pairing a top-tier Planner model (read-only design, planning, and escalation review) with a faster, token-efficient Executor model (edits, builds, tests, and `model: inherit` subagent dispatch), empirically verified as the primary mode for single-session execution (`/implement`, `/implement --direct`, `/lite`, `/diagnosing-bugs`), whereas Single Strong Model sessions remain preferred for `/swarm` Coordinators (avoiding double orchestration) and pure reasoning/review phases.
_Avoid_: Confusing Antigravity's model-selector Orchestrator with `/implement`'s Pipeline Coordinator, hardcoding vendor model IDs in `agents/*.md`, running `/swarm` Coordinators under double orchestration

**Maintenance-Only Spawner Fallback**:
The frozen operational posture of `/implement-spawn` (`scripts/agy_matt/spawner.py`) retained for backward compatibility and bugfixes only, reserved specifically for long sequential DAGs (`> 8` tickets) requiring fresh top-level sidebar tabs per ticket or unattended headless terminal execution (`agy-matt spawn --frontier --auto`), while new parallel-orchestration investment targets DAG-Aware Native Swarm.
_Avoid_: Parallel shared-tree tab spawning as primary engine, deleting `spawner.py` prematurely, expanding `spawner.py` feature scope

**Work-Type Dynamic Model Tiering**:
The native `/swarm` worker routing discipline that discovers live available models once at Wave 1 via `swarm{action: "models"}` and assigns workers strictly within the `{Neon, Hydrogen}` model-family allowlist (explicitly excluding `Carbon`, `Sonnet`, and `Opus`) across two capability tiers—the Fast/Executor tier (`Hydrogen`) for standard vertical/leaf tickets and the Strong/Reasoning tier (`Neon` / `inherit`) for the Swarm Coordinator, high-risk tickets (Foundation-First schema/migrations, Domain A/B attack surfaces, complex concurrency/state machines), and Lazy `@verifier` workers—with graceful fallback to `inherit` and zero hardcoded versioned vendor model IDs.
_Avoid_: Hardcoded versioned vendor model IDs, selecting Carbon/Sonnet/Opus for swarm workers, uniform heavy-model worker sprawl, always-omit-model swarm routing

**In-Place Worker Escalation**:
The native `/swarm` recovery protocol using `swarm{action: "model"}` to upgrade a Fast/Executor-tier (`Hydrogen`) `@author` worker in-place to the Strong/Reasoning tier (`Neon`) after a single reasoning-driven verification failure, preserving conversation context and isolated worktree progress without invoking `swarm{action: "kill"}` and without ever escalating to excluded families (`Carbon`, `Sonnet`, `Opus`), while remaining bounded by the two-failure Attack-the-Premise circuit breaker.
_Avoid_: Kill-and-respawn model upgrade, escalating to Carbon/Sonnet/Opus, blind fast-tier retry thrashing, bypassing two-failure circuit breaker

**Transient Git Lock Deferral**:
The polling resilience invariant in the maintenance-only tab spawner where transient `.git/index.lock` contention during active worker commits is surfaced as a typed `GitLockError` (`StateConflictError` subclass) and tolerated across bounded retry ticks (emitting throttled wait advisories while maintaining JSON-based activity probes) before escalating persistent stale locks, while preserving strict fail-fast semantics for standalone reconciliation and phase-reporting commands.
_Avoid_: Instant watcher crash on active commit lock, forced lockfile deletion, silent infinite spin on stale lock

**Multi-Context Inception Whitelist**:
The `/to-spec` preflight cleanliness extension to Branch-First Inception Commit that permits canonical domain inception documents at any confined bounded-context depth (`**/GLOSSARY.md`, `**/GLOSSARY-MAP.md`, `**/CONTEXT.md`, `**/docs/adr/*.md`) alongside single-segment `<placeholder>` path templates declared in `docs/agents/domain.md`, while continuing to block uncommitted source code, specs, and vendored/scratch directories.
_Avoid_: Root-only `GLOSSARY.md` whitelist, skipping `<placeholder>` domain paths, staging arbitrary modified markdown files

**CLI-Exclusive State Bootstrapping**:
The single-writer persistence invariant prohibiting manual agent authoring of `.scratch/<feature-slug>/state.json`, designating `agy-matt render --feature <slug>` as the sole canonical initializer for schema v2 alongside unidirectional `task-graph.md` projection.
_Avoid_: Hand-authored `state.json` snippets, schema v1 manual templates, redundant `init` CLI subcommand sprawl

**Single-File Serial Coalescing**:
The decomposition and review-calibration discipline for `[SEAM-MUTEX-01]` features targeting a single physical source file: coalescing requirements into fewer cohesive vertical slices in `/to-tickets` (avoiding micro-ticket fragmentation with zero parallelism gain) and permitting clean intermediate serial slices (`<= 1` retry, 100% Deep Verification, zero auth/tenancy/destructive schema edits) to take the Fast Path in `/implement` while reserving holistic multi-slice review for the final slice and Phase 5 `/code-review`.
_Avoid_: Five-ticket single-file micro-slicing, redundant full Stage 2 review on every clean intermediate serial slice, skipping Stage 2 on genuine risk signals

**Caller-Scoped Phase Reporting**:
The explicit caller-context contract (`--from-cc`) on `agy-matt report` distinguishing direct Command Center orchestration calls (which emit a concise continuation confirmation) from isolated evaluation worker tabs (the default mode, preserving the mandatory `🛑 STOP TURN` return banner including worker-tab `/security-audit` Lean Bypass).
_Avoid_: Auto-suppressing `STOP TURN` on `--bypassed`, misleading `STOP TURN` banners inside Command Center sessions

**Lock-Free Read-Only Git Invariant**:
The repository safety rule requiring all read-only Git inspections across `agy-matt` (`status`, `log`, `rev-parse`, `symbolic-ref`, `show`, `diff --cached`, `show-ref`, `for-each-ref`) to execute with `--no-optional-locks` and `GIT_OPTIONAL_LOCKS=0`, guaranteeing that background watchers and lifecycle gates never acquire or orphan `.git/index.lock` on slow or cross-OS filesystems such as WSL/NTFS while leaving write Git commands (`clone`, `checkout`, `add`, `commit`) untouched.
_Avoid_: Default index-refreshing `git status`, blind lockfile auto-deletion, SIGKILL-prone short-timeout polling

**Subagent-Aware Activity Probing**:
The multi-layer inactivity detection protocol in the maintenance-only tab spawner that extends parent `transcript.jsonl` and state probing with path-confined traversal of spawned child subagent transcripts (up to depth 2 via `invoke_subagent` records), direct O(1) `stat()` inspection of the active ticket's `**Seam:**` file and immediate sibling entries (catching gitignored build outputs), and lazy, rate-limited lock-free `git status` fallback—preventing false stall alarms during long subagent runs while preserving the 600-second true-hang threshold and verbatim `[PROGRESS]` heartbeat contract.
_Avoid_: Parent-only transcript polling, inflating stall timeouts to hide blind probes, unthrottled 2-second `git status` loops

**Lock Contention Forensics**:
The non-destructive diagnostic telemetry attached to persistent `[ERR-RECONCILE-FAILED]` lock aborts after the bounded deferral window expires, reporting `.git/index.lock` byte size, age in seconds, and local Git process count without forcibly removing the lockfile—protecting hybrid WSL/Windows workspaces from cross-OS index corruption while giving operators immediate signal to distinguish stale 0-byte locks from active commits.
_Avoid_: Blind WSL `ps`-based `.git/index.lock` auto-deletion, opaque lock timeout errors


