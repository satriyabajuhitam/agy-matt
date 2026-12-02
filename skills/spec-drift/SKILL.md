---
name: spec-drift
description: >-
  Detect divergence between Tier 3 living specifications (docs/specs) and live
  codebase behavior via hybrid mechanical CLI checks and read-only semantic comparison.
  Classifies Missing Behavior, Logic Divergence, and Undocumented Change into a dated
  drift report without mutating repository files.
  Use when checking living specs and glossary terms for out-of-band drift or running scheduled spec-drift checks.
---

# Spec-Drift: Hybrid Living Specification Drift Auditor

Run a strictly read-only, two-layer audit comparing Tier 3 Living Specifications (`docs/specs/<domain>/spec.md`) and canonical terminology (`GLOSSARY.md`) against the live codebase, persisting a combined report exclusively to `.scratch/reports/<YYYY-MM-DD>-spec-drift.md` and halting under **Recommend-and-Stop**.

> **Operational Invariant: Strictly Read-Only Audit (`[EDGE-SDRIFT-01]`)**
> `/spec-drift` is an observer, never a mutator. It MUST NEVER edit or write production code, test files, `docs/specs/<domain>/spec.md`, `GLOSSARY.md`, `docs/adr/`, or `state.json`, and MUST NEVER execute `git add` or `git commit`. Ideal for on-demand checks and recurring `/schedule` automations.

---

## Two-Layer Hybrid Audit Workflow

```mermaid
flowchart TD
    L1["Layer 1: Mechanical CLI<br/>agy-matt spec drift --all --json"] --> EXIT{"Exit Code?"}
    EXIT -- "1 (IO / Usage Error)" --> ERR1["Record ERROR<br/>Skip clean claim -> Report"]
    EXIT -- "0 (Clean) or 2 (Drift)" --> L2["Layer 2: Semantic Subagent<br/>TypeName: 'research', Model: 'inherit', Workspace: 'inherit'"]
    L2 --> GUARD{"Subagent Valid?"}
    GUARD -- "Fail (retry max_retries=1)" --> NOTRUN["Record NOT_RUN & ERROR<br/>Block False-Green Clean"]
    GUARD -- "OK (3 Buckets)" --> REP["Write .scratch/reports/&lt;YYYY-MM-DD&gt;-spec-drift.md<br/>(write_file without ArtifactMetadata)"]
    ERR1 --> REP
    NOTRUN --> REP
    REP --> STOP["<= 15-Line Chat Summary + file:// Link<br/>Recommend-and-Stop"]
```

### Layer 1 — Mechanical CLI Execution
1. Execute the deterministic mechanical drift checker first (never skip straight to semantic review):
   - Full repository scan:
     ```bash
     .agents/plugins/agy-matt/scripts/agy-matt spec drift --all --json
     ```
   - Domain or file-scoped scan (when invoked with a `<domain>` slug or spec path):
     ```bash
     .agents/plugins/agy-matt/scripts/agy-matt spec drift <domain|path> --json
     ```
2. Parse the JSON payload (`status`, `exit_code`, `checked_specs`, `drift_count`, `findings`, `errors`) and handle exit codes deterministically:
   - **Exit code `0` (`"CLEAN"`)**: Zero mechanical findings (`missing_path`, `missing_symbol`, `lingering_assumption_tag`). Proceed to Layer 2.
   - **Exit code `2` (`"DRIFT_DETECTED"`)**: Capture every mechanical finding (`spec_file`, `category`, `requirement`, `target`, `line`, `message`) and proceed to Layer 2 so the final report reflects both mechanical and semantic divergence.
   - **Exit code `1` (`"ERROR"` / missing `docs/specs/` / IO or usage failure)**: **Halt clean audit immediately**. Do not emit a clean report; skip Layer 2 (recorded as `NOT_RUN`), record `"ERROR"` and the CLI `errors` payload explicitly in `.scratch/reports/<YYYY-MM-DD>-spec-drift.md` and chat output, then stop under **Recommend-and-Stop**.

### Layer 2 — Read-Only Semantic Audit
1. For each checked spec in `checked_specs`, dispatch a read-only semantic audit subagent via `invoke_subagent`:
   - `TypeName`: `"research"`
   - `Model`: `"inherit"`
   - `Workspace`: `"inherit"`
   - Context pointers: `docs/specs/<domain>/spec.md`, `GLOSSARY.md` (if present), and the source/seam paths listed in `## Testing Seams` or requirement descriptions.
2. Instruct the subagent to compare every Tier 3 `GIVEN/WHEN/THEN` scenario and `GLOSSARY.md` term against the live implementation and classify semantic findings strictly into three buckets:
   - **Missing Behavior**: A documented `GIVEN/WHEN/THEN` scenario or requirement in `docs/specs/<domain>/spec.md` is missing or unimplemented in live code.
   - **Logic Divergence**: Live code implements the capability, but its behavior, invariants, edge cases, or `GLOSSARY.md` domain rules contradict the living specification.
   - **Undocumented Change**: Significant live behavior, public seams, CLI options, or domain contracts exist in code without corresponding Tier 3 scenarios or `GLOSSARY.md` definitions.
3. **Failed-Reviewer Guard (`[ERR-SDRIFT-01]`)**:
   - If a semantic subagent times out, errors, or returns empty/unusable output, retry at most once (`max_retries = 1`) with a fresh subagent invocation.
   - If the retry also fails, halt further retries, record Layer 2 status explicitly as `NOT_RUN` and overall audit status as `"ERROR"` in `.scratch/reports/<YYYY-MM-DD>-spec-drift.md` and chat output, and **never** emit a false-green clean audit report even when Layer 1 returned exit `0`.

---

## Strict Write Boundary & Output Contract

1. **Single Permitted Output Path**: Persist the combined Layer 1 + Layer 2 report via `write_file` (`Overwrite: true` when re-running on the same date, **without `ArtifactMetadata`**) exclusively to:
   - `.scratch/reports/<YYYY-MM-DD>-spec-drift.md`
2. **Prohibited Mutations (`[EDGE-SDRIFT-01]`)**:
   - NEVER call `edit_file` or `write_file` on any production source file, test file, `docs/specs/<domain>/spec.md` (`docs/specs/`), `GLOSSARY.md`, `docs/adr/`, or `.scratch/<feature-slug>/state.json`.
   - NEVER execute `git add` or `git commit` (including on `.scratch/reports/`).
3. **Report Sections**:
   - **Audit Status & Metadata**: Date, scope (`--all` or `<domain|path>`), overall status (`CLEAN`, `DRIFT_DETECTED`, or `"ERROR"` / `NOT_RUN`), Layer 1 exit code, and Layer 2 subagent status.
   - **Layer 1: Mechanical Findings**: Table of `missing_path`, `missing_symbol`, and `lingering_assumption_tag` findings from `agy-matt spec drift --json` (or `"None"` / `"ERROR"`).
   - **Layer 2: Semantic Findings**: Grouped strictly under `### Missing Behavior`, `### Logic Divergence`, and `### Undocumented Change` with `spec_file`, requirement/scenario tag, and live code file/line pointers (or `NOT_RUN` / `"ERROR"` if the Failed-Reviewer Guard triggered).
   - **Recommended Follow-Up Commands**: Concrete read-only next-step recommendations (`/to-spec --delta <domain>` to reconcile specs with intentional code changes, or `/lite` / `/implement` to bring drifted code back into spec compliance).
4. **Bounded Chat Summary (`<= 15` Lines) & Recommend-and-Stop**:
   - Emit a `<= 15`-line summary in chat containing:
     - Overall audit verdict (`CLEAN`, `DRIFT_DETECTED`, or `"ERROR"` / `NOT_RUN`), Layer 1 exit code, and counts for *Missing Behavior*, *Logic Divergence*, and *Undocumented Change*
     - Clickable `file://` link to `.scratch/reports/<YYYY-MM-DD>-spec-drift.md`
     - Actionable next commands (`/to-spec --delta <domain>` or targeted `/lite` / `/implement` fix)
     - A brief note that this read-only audit is suitable for recurring `/schedule` runs
   - Halt immediately under **Recommend-and-Stop**.
