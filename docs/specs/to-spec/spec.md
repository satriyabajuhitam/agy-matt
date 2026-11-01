# Spec: Adversarial Red-Team Spec Auditor & Seam Verification (to-spec)

Domain: to-spec
Status: ready-for-agent

## Context & Motivation
Technical specification authoring under the `/to-spec` skill is the primary bridge between architectural conception (`/grill-with-docs`) and tracer-bullet ticket deconstruction (`/to-tickets`). However, single-session monolithic specification synthesis suffers from four compounding architectural vulnerabilities:

1. **Happy-Path Specification Bias**: Language models instinctively generate nominal Given/When/Then scenarios (valid payloads, successful 200 OK responses, pristine database states), systematically neglecting error states, boundary validation failures, network timeouts, partial failure recovery, and concurrency race conditions. This produces fragile specifications and downstream surprises during implementation.
2. **Hallucinated Testing Seams**: When synthesizing specifications from conversational context alone without active codebase inspection, agents frequently hallucinate testing boundaries—referencing non-existent source files, unexported internal helpers, or unsupported test runners. Downstream TDD workers are then blocked or forced into impromptu architectural drift.
3. **Primary Session Context Bloat**: Drafting a multi-requirement specification directly in the primary conversation thread saturates the coordinator's context window with thousands of tokens of markdown tables and scenario text, triggering premature Antigravity auto-compaction and memory loss during subsequent ticket decomposition.
4. **Silent Scenario Loss in Brownfield Specifications**: When modifying existing living system specifications (`docs/specs/<domain>/spec.md`) via `--delta`, single-turn synthesis frequently omits baseline scenarios or silently rewrites established requirements, violating the Anti-Scenario-Loss Invariant.

Codified in [ADR 0034](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0034-adversarial-spec-auditor-and-seam-verification.md), this specification establishes the **Two-Stage Ephemeral Spec Swarm**, **Physical Testing Seam Verification Protocol**, and **Adversarial Scenario Quota** within `/to-spec`. The primary session acts as a lean Pipeline Coordinator delegating drafting to an ephemeral worker (`TypeName: "self"`), subjecting the draft to an adversarial red-teamer operating with a pristine context window to inspect physical code and inject negative failure scenarios in-place, and enforcing strict Double-Verification before handoff to `/to-tickets`.

## Requirements
### Requirement: Two-Stage Ephemeral Spec Swarm Orchestration
The `/to-spec` skill and engine SHALL operate as a Two-Stage Ephemeral Swarm where specification synthesis is decoupled into Stage 1 (Spec Drafter Worker) and Stage 2 (Adversarial Spec Auditor), coordinated by the primary Pipeline Coordinator on the verified `feat/<feature-slug>` branch without primary context window saturation.

#### Scenario: [SWARM-01] Two-stage ephemeral subagent swarm dispatch on feature branch
- GIVEN settled design decisions and a verified `feat/<feature-slug>` branch
- WHEN the operator invokes `/to-spec`
- THEN the primary orchestrator transitions to the Pipeline Coordinator persona
- AND Stage 1 Drafter and Stage 2 Auditor execute on the feature branch, preserving context window < 15,000 tokens

#### Scenario: [SWARM-02] Single-turn direct escape hatch and failure circuit breaker
- GIVEN an operator invoking `/to-spec --direct` for a trivial single-requirement spec or minor amendment
- WHEN the coordinator processes the invocation
- THEN the coordinator synthesizes the specification directly in the primary session without spawning background subagents and advances to the Double-Verification Gate
- AND if any subagent stage encounters unrecoverable syntax errors, timeout, or empty file generation, the coordinator trips the circuit breaker, halts retries, and emits a high-priority diagnostic alert in chat with failure lineage

### Requirement: Mandatory Physical Testing Seam Verification
The Stage 2 Adversarial Spec Auditor MUST physically inspect target codebase source files, module exports, CLI entrypoints, and test runner configurations using `read_file` to verify that declared testing seams physically exist, correcting or explicitly declaring new contracts in-place.

#### Scenario: [SEAM-01] Physical source file inspection and export validation
- GIVEN an initial specification draft declaring target testing seams
- WHEN the Stage 2 Adversarial Spec Auditor reviews the draft
- THEN the auditor physically inspects the referenced source files and test suites using `read_file`
- AND the auditor confirms that the public functions, API routes, or CLI flags exist in the physical codebase
- AND if a draft references non-existent files or unexported symbols, the auditor refactors the testing seam in-place in `.scratch/<feature-slug>/spec.md` to target the actual public module boundary

#### Scenario: [SEAM-02] Greenfield module contract declaration and private mocking rejection
- GIVEN a draft specification declaring a testing seam
- WHEN the Stage 2 auditor evaluates the seam
- THEN if proposing a brand-new module without existing source files, the auditor verifies parent package boundaries and explicitly declares the seam as a new public interface contract requiring vertical slice scaffolding in Ticket 01
- AND if the draft attempts to anchor a testing seam to a private internal helper or mock internal implementation details, the auditor rejects the seam as a violation and rewrites the scenario in-place to exercise the highest public boundary

### Requirement: Adversarial Scenario Quota & Anti-Happy-Path Enforcement
The Stage 2 Adversarial Spec Auditor MUST enforce the Adversarial Scenario Quota across all requirements in the specification, ensuring every requirement contains at least one negative or boundary scenario probing failure modes.

#### Scenario: [QUOTA-01] Mandatory error or boundary scenario per requirement
- GIVEN a completed specification reviewed by the Stage 2 Auditor
- WHEN evaluating each requirement group
- THEN every requirement MUST contain at least one negative scenario (`[ERR-xx]`) or boundary scenario (`[EDGE-xx]`)
- AND requirements lacking negative scenarios are rejected by the auditor for in-place enrichment

#### Scenario: [QUOTA-02] Three-category failure coverage and in-place scenario injection
- GIVEN the aggregate scenarios across the specification
- WHEN auditing failure mode distribution
- THEN the specification MUST probe at least three risk categories: (1) Boundary & Schema Validation Failure, (2) External Dependency & IO/Network Failure, and (3) State Conflicts & Concurrency/Idempotency
- AND if any category is missing or a requirement contains only happy-path scenarios, the auditor actively synthesizes missing scenarios and injects the Given/When/Then steps directly into `.scratch/<feature-slug>/spec.md` in-place

### Requirement: Mechanical Baseline Diff Check for Brownfield Delta Specifications
For brownfield delta specifications (`--delta`), the Stage 2 Adversarial Spec Auditor and spec engine SHALL mechanically verify that all baseline scenarios from `docs/specs/<domain>/spec.md` are preserved unless explicitly declared under `## REMOVED Requirements`.

#### Scenario: [DIFF-01] Baseline scenario preservation on delta specification
- GIVEN a brownfield delta specification modifying an existing domain
- WHEN the Stage 2 auditor executes the Mechanical Baseline Diff Check against `docs/specs/<domain>/spec.md`
- THEN the auditor verifies that all baseline scenarios not declared in `## REMOVED Requirements` remain intact
- AND the auditor verifies that Additive Scenario Discipline is preserved

#### Scenario: [DIFF-02] Detection and in-place restoration of silently dropped baseline scenario
- GIVEN a delta specification draft that silently omits or alters an unmentioned baseline scenario
- WHEN the Stage 2 auditor detects the scenario omission
- THEN the auditor restores the omitted baseline scenario in-place into the delta specification
- AND the auditor appends an advisory notice in the audit report confirming mechanical restoration

### Requirement: Double-Verification Gate, Bounded Output & Task Graph Cockpit Sync
The primary Pipeline Coordinator MUST mechanically validate the specification, synchronize Layer 1 Phase 2 in the Task Graph Cockpit, and enforce bounded chat output ($\le 15$ lines) before concluding with Recommend-and-Stop.

#### Scenario: [GATE-01] Mechanical strict grammar validation and Task Graph Cockpit sync
- GIVEN a finalized specification written to `.scratch/<feature-slug>/spec.md`
- WHEN the primary Pipeline Coordinator executes the Double-Verification Gate
- THEN the coordinator executes `./scripts/verify-spec.sh --validate .scratch/<feature-slug>/spec.md --strict`, asserting exit code 0
- AND the coordinator updates Layer 1 Phase 2 (Living / Delta Spec) in `.scratch/<feature-slug>/task-graph.md` to `✅ completed`

#### Scenario: [GATE-02] Bounded chat transcript output and Recommend-and-Stop handoff
- GIVEN successful Double-Verification Gate clearance
- WHEN the coordinator formats the chat response
- THEN the chat summary MUST NOT dump the raw specification content into the transcript, strictly bounding chat output to 15 lines or fewer displaying requirements count, happy vs adversarial scenario metrics, and verified physical seams
- AND the coordinator outputs the exact copy-pasteable execution command `/to-tickets .scratch/<feature-slug>/spec.md` and immediately concludes its turn without making further tool calls or initiating implementation

### Requirement: Mechanical Integrity Evaluator & Swarm Invariant Verification
The mechanical integrity validator (`scripts/internal/verify_integrity.py`) SHALL assert that `/to-spec` runbooks, subagent orchestration rules, and brief templates strictly enforce the Two-Stage Ephemeral Swarm, Physical Seam Verification, Adversarial Scenario Quota, and Bounded Verification Output invariants.

#### Scenario: [EVAL-01] Manifest and integrity validator enforcement
- GIVEN the plugin repository source files
- WHEN `./scripts/verify-plugin-integrity.sh` is executed
- THEN `ManifestValidator` verifies that `skills/to-spec/SKILL.md` documents the Two-Stage Ephemeral Swarm, physical seam inspection, and bounded output
- AND `ManifestValidator` verifies that `rules/subagent-orchestration.md` codifies the `/to-spec` subagent delegation trigger and Three-Tag handoff contract

#### Scenario: [EVAL-02] End-to-end spec swarm test suite
- GIVEN the test suite in `tests/test_spec_swarm.py`
- WHEN pytest executes the spec swarm test cases
- THEN all tests pass with 100% clean exit code 0
- AND tests verify swarm topology, physical seam validation, adversarial scenario quota injection, and baseline diff enforcement

### Requirement: Pre-Flight Feature Branch Inception & Working Tree Integrity Gate
Before subagent dispatch or file creation, the `/to-spec` engine MUST verify working tree cleanliness (`git status --porcelain`), verify base branch alignment (`main` or `master`), and deterministically create and switch to the feature branch `feat/<feature-slug>`.

#### Scenario: [BRANCH-01] Deterministic feature branch creation and checkout on clean working tree
- GIVEN a clean working tree on `main`
- WHEN `/to-spec <feature-slug>` is invoked
- THEN the engine executes `git checkout -b feat/<feature-slug>`
- AND subsequent subagent stages run within this branch

#### Scenario: [ERR-BRANCH-DIRTY] Rejection on uncommitted changes
- GIVEN uncommitted modifications in the workspace
- WHEN `/to-spec` is invoked
- THEN the engine halts execution with exit code 1
- AND the engine outputs a diagnostic directing the operator to commit or stash changes

#### Scenario: [ERR-BRANCH-NESTED] Rejection on unmerged non-base branch
- GIVEN the active git branch is an unrelated non-base branch (e.g. another feature branch)
- WHEN `/to-spec` is invoked
- THEN the engine halts execution with exit code 1
- AND the engine outputs a diagnostic preventing nested feature branching

#### Scenario: [ERR-BRANCH-SLUG] Malformed or empty feature slug rejection
- GIVEN an invocation of `/to-spec` with an empty, whitespace, or invalid feature slug containing illegal characters
- WHEN the Pre-Flight Feature Branch Gate validates the target branch identifier
- THEN the engine rejects the input with exit code 1
- AND the engine outputs an actionable diagnostic requiring a lowercase kebab-case slug format matching `^[a-z0-9]+(-[a-z0-9]+)*$`

#### Scenario: [ERR-BRANCH-LOCK] Git locking or filesystem permission failure during branch creation
- GIVEN a Git index lock (`.git/index.lock`) or filesystem write permission error during branch inception
- WHEN the engine attempts to execute `git checkout -b feat/<feature-slug>`
- THEN the engine catches the IO/filesystem failure and halts execution with exit code 1
- AND the engine emits an actionable diagnostic directing the operator to resolve lock contention or filesystem permissions

#### Scenario: [EDGE-BRANCH-EXISTS] Idempotent checkout when feature branch already exists locally
- GIVEN the target branch `feat/<feature-slug>` already exists locally or remotely
- WHEN `/to-spec <feature-slug>` is invoked on a clean working tree
- THEN the engine safely executes `git checkout feat/<feature-slug>` without creating duplicate branch references or crashing
- AND subsequent subagent stages resume execution within the existing feature branch
