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

1. **Session Anchor State (`state.json`) ([ANCH-01], [STATE-01], [SYNC-01], [STATE-BOOT-01])**:
   **Strict Prohibition**: Never hand-author or manually create `.scratch/<feature-slug>/state.json`. `.agents/plugins/agy-matt/scripts/agy-matt render --feature <feature-slug>` is the sole canonical bootstrapper that initializes schema v2 `state.json` from `.scratch/<feature-slug>/issues/*.md` and projects `task-graph.md`. Micro ticket files stay locked at `Status: resolved` across review phases; macro phase progression updates `activePhase` in `state.json` via `agy-matt report`.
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
     .agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug> --from-cc
     ```
     **Strict Prohibition**: Never edit `activePhase: "pr"` directly in `.scratch/<feature-slug>/state.json` without persisting the Phase 6 bypass through `agy-matt report`.
  3. Only after `agy-matt report` exits `0`, emit the 1-line 4-backtick `/pr` starter command.
- **Attack-Surface / Override Path**: Emit `> 🛡️ Security Gate: Trigger H Activated ...`, run `.agents/plugins/agy-matt/scripts/agy-matt report security-audit --start --feature <feature-slug> --from-cc` (or omit `--from-cc` outside Command Center; never edit `activePhase` manually), and emit `/security-audit --fix` in a 1-line 4-backtick bash block.

### Fallback Verdict Parser & Fix-Loop Circuit Breaker (`[ROUTE-02]`, `[FIX-01]`, `[FIX-02]`)
- If an inbound report deviates from key-value formatting, run regex fallback for `PASS` / `FAIL` tokens or present 1-click `[Confirm PASS]` / `[Confirm FAIL]` confirmation.
- On `verdict: FAIL`, increment `fixLoopCount` in `state.json` and set `activePhase: "fix"`:
  - **`fixLoopCount <= 2`**: Synthesize Fix Brief (findings as Given/When/Then, failing commit SHA, seam, Recommend-and-Stop) and emit `/implement fix` in a 4-backtick bash block.
  - **`fixLoopCount > 2`**: Trip circuit breaker! Set `activePhase: "escalation"` in `state.json`, forbid `/implement fix`, and emit a `> [!CAUTION] Circuit Breaker Tripped: Maximum Fix Loops Exceeded` diagnostic requesting manual operator intervention.

---

## Dual-Engine Multi-Ticket DAG Routing Matrix (`[DUAL-ENG-01]`, `[DUAL-ENG-02]`, `[EDGE-DUAL-ENG-01]`, `[SPAWN-FREEZE-01]`)

| Frontier State | Engine | Contract |
| :--- | :--- | :--- |
| **Frontier Size `1`** | `/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md` | Single-ticket 1-turn `invoke_subagent` micro-swarm (`Workspace: "inherit"`); suppresses `/swarm` starter block (`[EDGE-DUAL-HANDOFF-01]`). |
| **Parallel Wave (`>= 2` orthogonal tickets, `<= 8` advisory soft cap)** | **Native `/swarm`** (`workspace: "share"`) *(Primary)* | Follows [DAG-Aware Native Swarm Playbook](./swarm-dag-playbook.md): isolated Git worktrees, `Owns`/`Must Not Touch` boundaries, Worktree-Commit-Then-Land, multi-wave auto-chaining to `DAG_COMPLETE`, 1 `@verifier` per 2–4 `@author`, **Lazy Verifier Activation** (never spawn `@verifier` on Turn 1), and [Ask Matt Model Mode Guidance](../../ask-matt/SKILL.md) (`[MODEL-GUIDE-01]`). |
| **`> 8`-Ticket Sequential Sidebar-Tab DAG / Standalone Terminal** | [`/implement-spawn`](../../implement-spawn/SKILL.md) *(Maintenance-Only Fallback)* | **Maintenance-only fallback** (bugfixes only, zero new parallel-orchestration features; `[SPAWN-FREEZE-01]`): `.agents/plugins/agy-matt/scripts/agy-matt spawn --feature <slug> --frontier --auto` (serial `concurrency=1` default, `--allow-shared-tree` for `> 1`, `--native-watch`, `--single-wave` opt-in, `stall_timeout=600s`). |
| **Read-Only Discovery / Evaluation** | `run_workflow` *(Read-Only Only)* | Research or 2-axis review + audit aggregation; workflow agents follow the active permission preset (pausing in their own conversation for ungranted approvals); any single failure inside `parallel()` cancels all sibling agents. Mutable implementation waves strictly barred. |

---

## Step 5 Dual Handoff Output Specification (`[DUAL-HANDOFF-01]`, `[EDGE-DUAL-HANDOFF-01]`)

- **Frontier Size `1`**: Emit strictly the single 1-line command in a 4-backtick bash block and suppress both the model-picker tip line and the multi-ticket `/swarm` starter block:
  ````bash
  /implement .scratch/<feature-slug>/issues/<NN>-<slug>.md
  ````
- **Frontier Size `>= 2` Orthogonal Tickets**: Emit **both** individual 1-line `/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md` commands (preserving `[DASH-02]`), the single concise model-picker tip line immediately above (outside) the fence, **and** the standardized 4-backtick `/swarm` starter block below (identical field-for-field with [`SKILL.md`](../SKILL.md) and [`STARTER-PROMPTS.md`](../../ask-matt/references/STARTER-PROMPTS.md)), while omitting `/implement-spawn` from default chat handoff output:
  > **Model-Picker Tip:** Open a **fresh tab** on a **Single Strong Model (`Neon`)** (never inside Command Center or Antigravity Orchestrator Mode—worker tiering across `{Neon, Hydrogen}` is handled dynamically by the playbook).
  ````markdown
  /swarm
  Feature: <feature-slug>
  Task Graph: .scratch/<slug>/task-graph.md
  Playbook: .agents/plugins/agy-matt/skills/to-tickets/references/swarm-dag-playbook.md
  Instructions:
  1. Verify current branch is `feat/<feature-slug>`, query `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>`, and run `swarm{action: "models"}` once at Wave 1 strictly within `{Neon, Hydrogen}` (never auto-select `Carbon`, `Sonnet`, or `Opus`; degrade safely to `inherit` if unavailable).
  2. Follow `.agents/plugins/agy-matt/skills/to-tickets/references/swarm-dag-playbook.md` strictly: filter `readyFrontier` by `[SEAM-MUTEX-01]` (`<= 8`-ticket advisory soft cap), run `agy-matt claim`, and spawn parallel `@author` workers (`workspace: "share"`) via Work-Type Dynamic Model Tiering (`Hydrogen` for standard leaf slices; `Neon` / `inherit` for High-Risk / Foundation-First slices; escalate non-trivial cycle-1 failures in-place via `swarm{action: "model"}` `Hydrogen` -> `Neon`).
  3. Enforce Lazy Verifier Activation (forbid Turn 1 `swarm{action: "add"}` for `@verifier`; spawn Lazy `@verifier` strictly on `Neon` / `inherit` at 1 `@verifier` per 2–4 `@author` workers; Coordinator Fast Path only on clean 2-ticket leaf waves).
  4. Land branches sequentially onto `feat/<feature-slug>`, run the physical Double-Verification Gate on `HEAD`, run `agy-matt resolve`, and clean up landed workers (`swarm{action: "kill"}`).
  5. Auto-chain Wave 1..N via `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>` until `DAG_COMPLETE`, then emit a concise summary and report `DAG_COMPLETE` back to the Command Center tab (Strict CC Hub handoff; never emit downstream review prompts inside `/swarm`).
  ````
