# Command Center Routing, Cockpit & Fix-Loop Reference

[← Back to to-tickets SKILL.md](../SKILL.md)

Detailed Command Center report-back loop, Three-Stage Task Cockpit layout, Dual-Domain Security Audit gate, Fix-Loop Circuit Breaker, and Dual-Engine Multi-Ticket routing rules.

---

## Modular Three-Stage Task Graph Cockpit Format

Generated deterministically by `.agents/plugins/agy-matt/scripts/agy-matt render --feature <feature-slug>` directly to `.scratch/<feature-slug>/task-graph.md` (no Brain UI Artifact mirroring `[DISK-02]`, `[BAN-01]`; no raw starter prompt code blocks `[DASH-01]`; Mermaid `graph TD` pruned by default `[MOD-COCKPIT-01]`, opt-in via `--render-dashboard --mermaid`):

- **Header**: `# 🧭 Task Graph: <Feature Title>`, `> **Mission**: ...`, `> **Current Stage**: Stage I — Inception & Architecture`
- **Stage I: Inception & Architecture (Command Center)**: Phases 1–3 (`/grill-with-docs`, `/to-spec`, `/to-tickets`)
- **Stage II: Implementation Swarm**: Progress count, Active Frontier links (`- [01: Title](issues/01-...md)`), and 5-column status table (`| Ticket | Title | Blockers | Status | Verified Commit |`)
- **Stage III: Verification & Delivery (Evaluation Pipeline)**: Phases 5–7 (`/code-review`, `/security-audit` `(optional / attack-surface dependent)`, `/pr`)

---

## Command Center Report-Back Loop & Refresh Protocol

1. **Session Anchor State (`state.json`) ([ANCH-01], [STATE-01], [SYNC-01])**:
   Persist `.scratch/<feature-slug>/state.json` (`feature`, `createdAt`, `activePhase: "implementation"`, `fixLoopCount: 0`, `reviewedCommits: []`). Micro ticket files stay locked at `Status: resolved` across review phases; macro phase progression updates `activePhase` in `state.json`.
2. **In-Place Dashboard Refresh ([REACT-01], [REFRESH-01])**:
   On worker completion report, immediately rescan `.scratch/<feature-slug>/issues/` and `.scratch/<feature-slug>/task-graph.md` via `rescan_and_refresh_dashboard` (or `.agents/plugins/agy-matt/scripts/agy-matt render --feature <feature-slug>`), updating resolved commits, active frontier, and stage status in-place.
3. **Lean 3-Line Summary & Frontier Filtering ([DASH-02], [DASH-03], [SUMM-01], [SUMM-02])**:
   - Exclude `in-progress` and `resolved` tickets from chat `/implement` commands; if all active frontier tickets are `in-progress`, emit standby notice:
     `> ⏳ Standby: All active frontier tickets are currently in-progress. Awaiting worker completion before calculating downstream unblocked tickets.`
   - Emit Lean 3-Line Summary (zero Mermaid/table dumps in chat `[SUMM-02]`):
     ```markdown
     📊 **Progress**: `X/N resolved` *(Phase: <Phase Name>)*
     🎯 **Active Frontier**: `/implement .scratch/<slug>/issues/<NN>-<name>.md`
     📁 **Task Graph**: [`.scratch/<slug>/task-graph.md`](file:///path/to/.scratch/<slug>/task-graph.md)
     ```
4. **100% DAG Resolution -> Phase 5 Handoff ([LEAN-CMD-01], ADR 0047)**:
   Mark Phase 4 `✅ completed`, Phase 5 `🟡 in-progress`, set `activePhase: "code-review"` in `state.json`, and emit only:
   ````markdown
   ````bash
   /code-review --fix
   ````
   ````

---

## Post-Review Phase Routing, Security Gate & Fix-Loop Circuit Breaker

### Dual-Domain Attack Surface Routing (`[ROUTE-01]`, `[ROUTE-03]`, `[ROUTE-04]`)
- **Manual / Payload Override**: `audit_required: true`, `--audit`, or `--force-audit` unconditionally triggers `/security-audit`.
- **Domain A (Web & App)**: `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, `'use server'`.
- **Domain B (CLI, Tooling & Platform)**: `scripts/**/*.sh`, `scripts/internal/**/*.py`, `subprocess`/`os.system`, `sqlite3`, `hooks.json`, `hooks/**/*.sh`.
- Emit single-line audit trail (`> 🛡️ Security Gate: Bypassed ...` or `> 🛡️ Security Gate: Trigger H Activated ...`), update `activePhase` (`"security-audit"` or `"pr"`) in `state.json`, and emit a 1-line 4-backtick bash command (`/security-audit --fix` or `/pr`).

### Fallback Verdict Parser & Fix-Loop Circuit Breaker (`[ROUTE-02]`, `[FIX-01]`, `[FIX-02]`)
- If an inbound report deviates from key-value formatting, run regex fallback for `PASS` / `FAIL` tokens or present 1-click `[Confirm PASS]` / `[Confirm FAIL]` confirmation.
- On `verdict: FAIL`, increment `fixLoopCount` in `state.json` and set `activePhase: "fix"`:
  - **`fixLoopCount <= 2`**: Synthesize Fix Brief (findings as Given/When/Then, failing commit SHA, seam, Recommend-and-Stop) and emit `/implement fix` in a 4-backtick bash block.
  - **`fixLoopCount > 2`**: Trip circuit breaker! Set `activePhase: "escalation"` in `state.json`, forbid `/implement fix`, and emit a `> [!CAUTION] Circuit Breaker Tripped: Maximum Fix Loops Exceeded` diagnostic requesting manual operator intervention.

---

## Dual-Engine Multi-Ticket DAG Routing Matrix (`[DUAL-ENG-01]`, `[DUAL-ENG-02]`, `[SWARM-COMP-01]`)

| Frontier State | Engine | Contract |
| :--- | :--- | :--- |
| **Frontier Size `1`** | `/implement <ticket-path>` | Single-ticket 1-turn `invoke_subagent` micro-swarm |
| **Parallel Wave (`>= 2` orthogonal tickets)** | **Native `/swarm`** (`workspace: "share"`) *(Primary)* | Isolated worktrees, `Owns`/`Must Not Touch` boundaries, 1 `@verifier` per 2–4 `@author`, **Lazy Verifier Activation** (never spawn `@verifier` on Turn 1) |
| **Standalone Sidebar Tabs / Shared Tree** | [`/implement-spawn`](../../implement-spawn/SKILL.md) | `.agents/plugins/agy-matt/scripts/agy-matt spawn --feature <slug> --frontier --auto` (`concurrency=1` default, `--allow-shared-tree` for `> 1`, `--native-watch`, `stall_timeout=600s`) |
| **Read-Only Discovery / Evaluation** | `run_workflow` *(Read-Only Only)* | Research or 2-axis review + audit aggregation; agents follow permission preset (pausing in own conversation for ungranted approvals); any `parallel()` failure cancels siblings. Mutable waves barred. |
