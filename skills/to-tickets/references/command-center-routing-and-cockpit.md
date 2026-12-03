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
3. **Always-Live State Rule, Native Steps Sync & Canonical 3-Bullet Progress Card ([DASH-02], [DASH-03], [SUMM-01], [SUMM-02], [CCSYNC-02])**:
   - **Always-Live State Rule**: Before reporting status, handling wave transitions, or answering progress inquiries, Command Center MUST run `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>` and hydrate native `update_steps` (1 item per ticket mapped from `tickets`: `resolved` -> `done`, `in-progress` -> `in_progress`, otherwise `pending`, using plain imperative titles free of `"Stage N"` prefixes) + `update_focus`. Never recycle ticket IDs or `conversation://` links from earlier chat turns.
   - **Per-Wave Command Center Sync (`ANTIGRAVITY_AGENT=1`)**: `/implement-spawn --frontier --auto` executes `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --single-wave --feature <slug>` (`BypassSandbox: true`, `WaitMsBeforeAsync: 5000`); each `SINGLE_WAVE_COMPLETE` wakeup refreshes live status and chains the next wave until `DAG_COMPLETE`.
   - Exclude `in-progress` and `resolved` tickets from chat `/implement` commands; if all active frontier tickets are `in-progress`, emit standby notice:
     `> ⏳ Standby: All active frontier tickets are currently in-progress. Awaiting worker completion before calculating downstream unblocked tickets.`
   - Emit the CommonMark-safe 3-bullet **Canonical CC Progress Card** (zero Mermaid/table dumps in chat `[SUMM-02]`):
     ```markdown
     - 📊 **Progress**: `X/N resolved` · `Y in-progress`
     - 🛠️ **Active**: [`<NN>: <Title>`](conversation://<uuid>) *(or `None` when complete)*
     - 📁 **Task Graph**: [`.scratch/<slug>/task-graph.md`](file:///<abs-path>/.scratch/<slug>/task-graph.md)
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

### Dual-Domain Attack Surface Routing (`[ROUTE-01]`, `[ROUTE-03]`, `[ROUTE-04]`, `[CCBYP-01]`, `[ERR-CCBYP-01]`)
- **Manual / Payload Override (Non-Bypassable)**: `audit_required: true`, `--audit`, `--force-audit`, or `--all` unconditionally triggers `/security-audit`.
- **Domain A (Web & App, Non-Bypassable)**: `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, `'use server'`.
- **Domain B (CLI, Tooling & Platform, Non-Bypassable)**: `*.sh`, `scripts/**/*.sh`, `scripts/**/*.py` (including `scripts/internal/**/*.py`) with `subprocess`/`os.system`/`sqlite3`/`tempfile`, `hooks.json`, `hooks/**/*.sh`.
- **Zero-Attack-Surface Bypass Path (`[CCBYP-01]`)**: When zero Domain A or Domain B attack surfaces are touched and no manual override is active:
  1. Emit the single-line blockquote `> 🛡️ Security Gate: Bypassed (0 attack surface files detected)`.
  2. Persist Phase 6 bypass clearance via the standalone atomic invocation (zero `&&`, `||`, `;`, `|` shell chaining):
     ```bash
     .agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug>
     ```
     **Strict Prohibition**: Never edit `activePhase: "pr"` directly in `.scratch/<feature-slug>/state.json` without persisting the Phase 6 bypass through `agy-matt report`.
  3. Only after `agy-matt report` exits `0`, emit the 1-line 4-backtick `/pr` starter command.
- **Attack-Surface / Override Path**: Emit `> 🛡️ Security Gate: Trigger H Activated ...`, run `.agents/plugins/agy-matt/scripts/agy-matt report security-audit --start --feature <feature-slug>` (or set `activePhase: "security-audit"`), and emit `/security-audit --fix` in a 1-line 4-backtick bash block.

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
