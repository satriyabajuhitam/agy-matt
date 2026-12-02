---
name: lite
description: >-
  Fast-track lite single-session workflow for scoped 1-3 file changes, quick patches, or local
  cleanups with critique pause, baseline checklist, bounded edits, and fresh diff check.
  Use when making small scoped edits, quick fixes, or local refactors across 1 to 3 files in a single session.
---

# Lite: Standalone Fast-Track Execution Engine

Execute small, scoped changes (`1–3` production files), targeted bug fixes, and local refactors in a single session—bypassing `/to-spec` and `/to-tickets` ceremony while preserving adversarial critique, baseline checklist scoping, TDD verification, and fresh-context diff review without altering [`/implement`](../implement/SKILL.md).

> **Operational Invariant: Strict Scope Ceiling (`<= 3` Production Files)**
> `/lite` MUST never silently exceed `3` production files or modify cross-domain schema/database migrations. Whenever blast radius crosses that boundary, halt and emit the **Mandatory Escalation Advisory**.

---

## Workflow Overview & Ergonomic Controls

```mermaid
flowchart TD
    P1["1. Critique Pause (Read-Only)"] --> ESC{"Scope >= 4 prod files<br/>or schema migration?"}
    ESC -- Yes --> ADV["Mandatory Escalation Advisory<br/>(/grill-with-docs + /to-spec)"]
    ESC -- No --> GIT{"git rev-parse --verify HEAD"}
    GIT -- Non-zero --> HALT["Halt: Git Baseline Required"]
    GIT -- OK --> P2["2. Checklist (.scratch/lite/&lt;slug&gt;-checklist.md)"]
    P2 --> GATE{"Adaptive Pre-Exec Gate<br/>(>=2 prod files, public API/CLI, or tags)"}
    GATE -- Trigger --> REV0["Read-Only Checklist Review"]
    GATE -- Bypass --> P3["3. Exec (Bounded TDD + Checks)"]
    REV0 --> P3
    P3 --> P4["4. Fresh Diff Review (code-reviewer)"]
    P4 --> P5["5. Triage & Close (Recommend-and-Stop)"]
```

- **Ergonomic Phase Controls**: Accept both concise phase commands (`checklist`, `exec`, `review`) and natural conversational confirmation (`"looks good"`, `"proceed"`, `"lanjut"`).
- **Mandatory Escalation Advisory (`[ERR-LITE-01]`)**: Whenever grounded or discovered scope spans `>= 4` production files (initially in Phase 1/2 or mid-Phase 3) OR modifies cross-domain schema/database migrations, refuse to silently bypass the 3-file boundary and direct the operator to [`/grill-with-docs`](../grill-with-docs/SKILL.md) and [`/to-spec`](../to-spec/SKILL.md) (or `/to-spec --delta <domain>` if a living spec exists under `docs/specs/`).

---

## 5-Phase Single-Session Runbook

### Phase 1 — Critique Pause (Strictly Read-Only)
1. **Grounded Read-Only Inspection**: Inspect target production files and existing tests via `read_file` with **zero workspace mutations** (no `write_file`, `edit_file`, or mutating shell commands).
2. **Adversarial Grounding & Reuse**: Challenge edge cases, failure modes, and caller impact; verify existing codebase helpers can be reused instead of duplicated.
3. **Assumption Lifecycle Tagging**: Tag any unverified external contract, API behavior, or runtime invariant with `[⚠️ UNVERIFIED]`. Every `[⚠️ UNVERIFIED]` tag MUST be empirically resolved or explicitly downgraded to `[⏳ ACK]` paired with a concrete scheduled test before entering Phase 3.
4. **Scope Check**: If the grounded blast radius spans `>= 4` production files or touches cross-domain schema/database migrations, emit the **Mandatory Escalation Advisory** and stop.
5. **Transition**: Present critique findings and await operator confirmation (`checklist`, `"looks good"`, `"proceed"`, or `"lanjut"`).

### Phase 2 — Checklist (`.scratch/lite/<slug>-checklist.md`)
1. **Git Baseline Precondition (`[ERR-LITE-03]`)**: Run `git rev-parse --verify HEAD`. If the workspace is outside a Git repository or has an unborn `HEAD` (non-zero exit), **halt immediately before creating `.scratch/lite/<slug>-checklist.md` or modifying any source file** and emit an actionable Git baseline diagnostic instructing the operator to initialize Git (`git init`) or create an initial baseline commit so Phase 4's `git diff <baseline-sha>` review remains deterministic.
2. **Single-File Checklist Persistence**: Write **only** `.scratch/lite/<slug>-checklist.md` via `write_file` **without `ArtifactMetadata`** (and **never** run `git add .scratch/`). Record:
   - Baseline SHA from `git rev-parse --verify HEAD`
   - Bounded checklist (`<= 3` production files + paired test files)
   - Exact verification commands (targeted tests + static/compiler checks)
   - Any active `[⚠️ UNVERIFIED]` / `[⏳ ACK]` tags and scheduled empirical test paths
3. **Adaptive Pre-Exec Review Gate (`[LITE-02]`)**:
   - Dispatch a fresh read-only checklist review (`code-reviewer`, `Model: "inherit"`, `Workspace: "inherit"`) ONLY when the checklist:
     1. Touches `>= 2` production files (`2` or `3` production files); OR
     2. Alters public APIs, exported signatures, or CLI seams; OR
     3. Carries `[⚠️ UNVERIFIED]` or `[⏳ ACK]` tags.
   - Cleanly **bypass** the Adaptive Pre-Exec Review Gate for trivial 1-file private helper edits with zero assumption tags and no public API/CLI seam changes.
4. **Transition**: Await operator confirmation (`exec`, `"looks good"`, `"proceed"`, or `"lanjut"`).

### Phase 3 — Exec (Strict Checklist Scope & TDD)
1. **Strict Scope Enforcement**: Edit **strictly** within the approved checklist scope (`<= 3` production files plus their paired test files). Never silently touch out-of-checklist files. If execution reveals a 4th production file is needed (`>= 4` production files) or a cross-domain schema/database migration is required, **halt immediately** and emit the **Mandatory Escalation Advisory** (`/grill-with-docs` + `/to-spec` / `--delta <domain>`).
2. **Red-Green-Refactor TDD**: Follow [`skills/tdd/SKILL.md`](../tdd/SKILL.md) at public seams (failing test first -> minimal production fix -> clean refactor).
3. **Assumption Closure**: Ensure every `[⚠️ UNVERIFIED]` tag is resolved and every `[⏳ ACK]` scheduled test is implemented and passing before leaving Phase 3.
4. **Polyglot Verification (`[POLY-01]`, `[TYPE-01]`)**: Run all checklist verification commands (`./scripts/verify-plugin-integrity.sh`, `./scripts/verify-build.sh`, `tsc --noEmit`, `python3 -m mypy --strict`, `cargo check`, `go vet`, and targeted test suites) exiting `0` with zero blind type suppression (`any`, `@ts-ignore`, bare `# type: ignore`).
5. **Transition**: Advance on `review` or natural confirmation (`"looks good"`, `"proceed"`, `"lanjut"`).

### Phase 4 — Fresh Diff Review (Strictly Read-Only)
1. **Baseline Diff Dispatch**: Inspect the full working diff against the Phase 2 baseline SHA (`git diff <baseline-sha>`) via a fresh-context, read-only `code-reviewer` subagent ([`agents/code-reviewer.md`](../../agents/code-reviewer.md), `Model: "inherit"`, `Workspace: "inherit"`), adhering to [`rules/AGENTS.md`](../../rules/AGENTS.md).
2. **Binary Verdict & Assumption Audit**: Require a strict binary verdict—`[✅ LGTM]` vs itemized findings—and flag any lingering bare `[⏳ ACK]` marker in the diff as an actionable `PROPOSE FIX` finding until its scheduled test exists and passes.
3. **Failed-Reviewer Guard (`[ERR-LITE-02]`)**: If `code-reviewer` times out, errors, or returns empty output, retry at most once (`max_retries = 1`). If the retry also fails, record Phase 4 status explicitly as `NOT_RUN`, **hard-block `[✅ LGTM]`**, and surface the failure clearly to the operator rather than closing with a false-green review.

### Phase 5 — Triage & Close
1. **Four-Category Review Triage**: Classify every Phase 4 finding strictly into one category:
   - `PROPOSE FIX`: Validated defect (or lingering bare `[⏳ ACK]`) requiring a concrete patch.
   - `CONTEST`: Disputed finding — MUST cite checkable file path + symbol/line range or terminal command output evidence (bare "intentional" dismissals are rejected).
   - `ESCALATE`: Finding requiring out-of-band or human context — hard-blocks `[✅ LGTM]` clearance and halts for human decision.
   - `DECLINE`: Non-blocking Nit with brief justification.
2. **Bounded Remediation (`fixLoopCount < 2`)**: Apply approved fixes strictly within checklist scope (`<= 3` production files + test files), re-run verification commands, and re-run fresh diff review (`git diff <baseline-sha>`). If findings persist or exceed `fixLoopCount < 2`, halt and escalate to the operator.
3. **Recommend-and-Stop Closure**: Present the final diff review verdict, passing verification commands, and `.scratch/lite/<slug>-checklist.md` path, then conclude cleanly under **Recommend-and-Stop**.
   - **Prohibited at Close**: Do NOT draft `.scratch/pr-body.md`, do NOT run `gh pr create`, do NOT mutate `docs/specs/` or `.scratch/<feature-slug>/state.json`, and do NOT auto-commit without explicit operator request.

---

## Common Rationalizations & Red Flags

| Rationalization | Reality / Enforced Guardrail |
| :--- | :--- |
| *"It's just a 4th helper file—I'll edit it quickly without escalating."* | **Strictly barred (`[ERR-LITE-01]`).** `>= 4` production files or cross-domain migrations require `/grill-with-docs` + `/to-spec` (`--delta <domain>`). |
| *"No git commits yet, so I'll skip the baseline SHA and review later."* | **Strictly barred (`[ERR-LITE-03]`).** Non-zero `git rev-parse --verify HEAD` halts Phase 2 before creating `.scratch/lite/<slug>-checklist.md`. |
| *"The reviewer timed out, but my tests passed—let's call it LGTM."* | **Strictly barred (`[ERR-LITE-02]`).** Retry at most once (`max_retries = 1`), otherwise record `NOT_RUN` and hard-block `[✅ LGTM]`. |
| *"I'll write the PR body or update `docs/specs/` to finish cleanly."* | **Strictly barred.** `/lite` concludes under **Recommend-and-Stop** without `.scratch/pr-body.md`, `gh pr create`, `docs/specs/`, or `state.json` mutations. |

**Red Flags**: Editing files in Phase 1, passing `ArtifactMetadata` to `.scratch/lite/<slug>-checklist.md`, running `git add .scratch/`, skipping the Adaptive Pre-Exec Review Gate on `>= 2` files / public APIs / assumption tags, or skipping `NOT_RUN` blocking.
