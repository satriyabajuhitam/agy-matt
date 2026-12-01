# ADR 0060: EGM-Inspired Adversarial Hardening, Hybrid Spec Drift Audit, and Fast-Track Lite Execution

## Status
Accepted — Anchored on [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md); governs the unified `--delta agy-matt` specification and implementation track.

## Context

Benchmarking `agy-matt` against Google's open-source Elephant-Goldfish Model (`google/elephant-goldfish-model`) revealed high-leverage adversarial verification disciplines that close four remaining gaps without reintroducing multi-stage ceremony bloat:

1. **Self-Containment & Zero-Decision Blind Spots in Spec Auditing**: `/to-spec` Stage 2 validates physical seams, adversarial scenario quotas, and mechanical baseline diffs, but does not enforce a naive-reader *Paraphrase-First* comprehension test, a *Zero-Decision Rule* check, or explicit codebase reuse verification before `/to-tickets`.
2. **Evaluation Triage & Silent Subagent Failure Gaps**: `/code-review` and `/security-audit` lack an explicit distinction between evidence-backed `CONTEST` vs. out-of-band human `ESCALATE`, *Settled-vs-Fixed* re-opening and churn escalation rules, and a hard guard ensuring a failed/timed-out reviewer subagent (`NOT_RUN`) can never count as `PASS` / zero findings.
3. **Unchecked Living Spec Drift**: Tier 3 Living Specs (`docs/specs/<domain>/spec.md`) reconcile cleanly during `/pr`, yet out-of-band edits or hotfixes can silently diverge code from documented behavioral contracts with no periodic drift audit.
4. **Single-Session Small-Task Gap**: `/implement` enforces strict DAG-ticket invariants (**Never Reopen the Plan**, **Pre-Flight Ticket Rejection Gate**), leaving 1–3 file refactors and bug fixes caught between full `/to-spec` + `/to-tickets` ceremony and completely unguarded ad-hoc coding.

## Decision

We adopt a single unified delta track (`--delta agy-matt`) governed by five architectural pillars:

1. **Targeted Hardening of Existing Skills (Zero New-Skill Bloat for Batch 1)**:
   - **`/to-spec` Stage 2 Adversarial Auditor**: Require a 2–5 sentence `## Naive-Reader Paraphrase` (*What this proposes* and *Current system baseline per spec*) before auditing seams/scenarios, enforce the **Zero-Decision Spec Rule** (no unresolved schema/API/error-handling decisions left to `spec-implementer`), and perform an explicit codebase reuse check (YAGNI).
   - **`/code-review` & `/security-audit`**: Adopt **Four-Category Review Triage** (`PROPOSE FIX`, `CONTEST` with checkable file/symbol evidence, `ESCALATE` for out-of-band human context, `DECLINE` for non-blocking Nits), **Failed-Reviewer Guard** (max 1 retry; otherwise record `NOT_RUN` and hard-block `agy-matt report ... PASS`), and **Settled-vs-Fixed + Churn Detection** while preserving the bounded `fixLoopCount >= 2` circuit breaker.
   - **`/grilling` & `/grill-with-docs`**: Enforce **Assumption Lifecycle Tagging** (`[⚠️ UNVERIFIED]`, `[⏳ ACK]`) and **Contradiction Auditing** (halt before editing files when new input contradicts settled ADRs/decisions).
   - **`/improve-codebase-architecture` (`design-explorer`)**: Add an opt-in **TRIZ False-Compromise Lens** at Stage 2 Cross-Examination backed by a concise 10-pattern catalog in `references/` (keeping `SKILL.md` well under 24 KB), strictly requiring `"No false compromise detected"` when balanced and mandatory *Secondary Operational Liabilities* on any suggested pattern.

2. **Standalone Fast-Track Skill (`/lite`) Instead of `/implement --lite`**:
   - Introduce `/lite` as a dedicated 5-phase single-session workflow: (1) *Critique Pause* (read-only code grounding & assumption tagging), (2) *Checklist* (`.scratch/lite/<slug>-checklist.md`, baseline `git rev-parse HEAD`, optional pre-exec fresh spec review when touching >=2 production files, public APIs, or `[⚠️ UNVERIFIED]`/`[⏳ ACK]`), (3) *Exec* (strict checklist scope + Red-Green TDD / compiler verification), (4) *Fresh Diff Review* (fresh-context read-only `code-reviewer` subagent, binary `[✅ LGTM]` vs findings, auditing lingering assumption tags), and (5) *Triage & Close* (4-category triage).
   - Supports both concise phase commands (`checklist`, `exec`, `review`) and natural chat confirmation; emits a mandatory escalation advisory to `/grill-with-docs` + `/to-spec` whenever scope exceeds **3 production files** or spans cross-domain schema migrations.
   - Preserves `/implement`'s strict Pre-Flight Ticket Rejection Gate (`[REJ-01]`) and **Never Reopen the Plan** invariant under ADR 0059's *Flexible Skill Catalog*.

3. **Hybrid Living Spec Drift Audit (`agy-matt spec drift` + `/spec-drift`)**:
   - Extend `scripts/agy_matt/spec.py` with a deterministic mechanical `spec drift [domain|path] [--all] [--json]` subcommand verifying referenced file paths, seam symbols, and absence of lingering `[⚠️ UNVERIFIED]` / `[⏳ ACK]` tags in Tier 3 `docs/specs/<domain>/spec.md`, returning deterministic exit codes: `0` (clean), `2` (drift detected), `1` (usage/IO error).
   - Pair it with a strictly read-only standalone `/spec-drift` skill that runs `agy-matt spec drift --all --json`, dispatches read-only semantic subagent verification comparing `GIVEN/WHEN/THEN` scenarios and `GLOSSARY.md` against live code (*Missing Behavior*, *Logic Divergence*, *Undocumented Change*), writes `.scratch/reports/<YYYY-MM-DD>-spec-drift.md`, and terminates under **Recommend-and-Stop** without auto-mutating code or specs (ideal for recurring `/schedule` audits).

4. **Strict Mechanical Gating on `[⚠️ UNVERIFIED]` Assumptions**:
   - `[⚠️ UNVERIFIED]` tags inside `.scratch/<feature-slug>/spec.md` hard-block `agy-matt spec validate --strict` until either empirically verified (tag removed) or explicitly downgraded to `[⏳ ACK]` paired with a scheduled empirical test plan.
   - Any `[⏳ ACK]` tag lingering in implementation diffs is flagged during `/code-review` and `/lite` Fresh Diff Review until the scheduled empirical test is implemented and verified.

5. **Minimal Always-On Rule Footprint (`rules/AGENTS.md`)**:
   - Keep full operational procedures inside their respective skills and `references/` files, adding only 1–2 ultra-concise global guardrail lines to `rules/AGENTS.md` covering the **Failed-Reviewer Guard** (`NOT_RUN != PASS`) and **Assumption Lifecycle Tagging** (`[⚠️ UNVERIFIED]` / `[⏳ ACK]`) while staying comfortably below the 20 KB Mechanical Size Guard.

## Considered Options

- **Overloading `/implement --lite` (Rejected)**: Violates `/implement`'s **Never Reopen the Plan** and **Pre-Flight Ticket Rejection Gate** invariants, bloating its runbook with dual-mode branching.
- **Folding Drift Detection into `/retro` or Making It Prompt-Only (Rejected)**: Conflates session-friction/hook retrospectives with periodic domain contract auditing; prompt-only auditing lacks deterministic filesystem verification, CI-friendly exit codes, and unit testability.
- **Advisory-Only `[⚠️ UNVERIFIED]` Warnings (Rejected)**: Allows unverified external API assumptions to leak silently into `/to-tickets` and worker implementation without forcing either empirical verification or an explicit `[⏳ ACK]` test commitment.
- **Adopting EGM's 5-Stage Spec Review Loop & `/egm-bootstrap` Folder READMEs (Rejected)**: Introduces excessive upstream ceremony and redundant leaf-folder documentation surfaces that duplicate `agy-matt`'s 3-Tier Knowledge Hierarchy and conflict with ADR 0059's anti-bloat posture.
- **Splitting Batch 1 and Batch 2 into Separate Tracks (Rejected)**: Doubles routing-eval verification, release cycles, and workspace sync overhead for closely coupled contracts (such as Assumption Lifecycle Tagging and Four-Category Review Triage spanning both batches).

## Consequences

### Positive
- Eliminates silent spec/code drift via deterministic CLI checks (`0`/`2`/`1`) plus scheduled read-only semantic audits.
- Closes the 1–3 file single-session workflow gap cleanly via `/lite` without compromising `/implement`'s DAG purity.
- Hardens spec quality, review trustworthiness (`NOT_RUN != PASS`, `ESCALATE`), and assumption traceability across the entire Main Flow with minimal permanent context overhead.

### Negative
- Expands the skill catalog from `25` to `27` skills (`/lite`, `/spec-drift`), requiring dedicated routing evaluation suites (`evals/cases/lite.json`, `evals/cases/spec-drift.json`), updated routing in `skills/ask-matt/SKILL.md`, and passing the pairwise Collision Gate (`< 0.50` / `< 0.75`).
- `agy-matt spec validate --strict` will reject specs containing unresolved `[⚠️ UNVERIFIED]` tags until cleared or explicitly converted to `[⏳ ACK]`.
