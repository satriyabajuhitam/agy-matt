# ADR 0066: Work-Type Dynamic Model Tiering and In-Place Escalation for Native `/swarm`

## Status
Accepted — Amends [ADR 0065](./0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md) Decision #3 (`DAG_COMPLETE` Handoff) and Decision #5 (Swarm Worker Model Routing) while preserving ADR 0065's Single Strong Model Coordinator guidance and `agents/*.md` `model: inherit` invariant.

## Context
Under [ADR 0065](./0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md), `/swarm` Coordinators run on a **Single Strong Model** (e.g., Gemini 4 Neon) to avoid redundant Plan-Execute handoffs on every swarm board message, while `swarm{action: "add"}` defaulted to omitting `model` (`inherit`) unless the operator explicitly requested a faster tier. In practice, this caused every parallel `@author` worker—including routine vertical/leaf implementation tickets, tests, UI/CLI slices, and `[PRUNE]` cleanups—to inherit the Coordinator's heavy reasoning model, losing the speed and quota efficiency that single-session `/implement` already achieves through Antigravity Orchestrator Mode (Planner + fast Executor).

## Decision

1. **Proactive Wave-1 Discovery with Strict `{Neon, Hydrogen}` Allowlist (Zero Hardcoded Versioned Vendor IDs)**:
   - At Wave 1 startup of a DAG-Aware Native `/swarm` session, the Coordinator proactively queries `swarm{action: "models"}` once to map live available models in the operator's plan strictly within a two-family allowlist—**Neon** and **Hydrogen**—without hardcoding versioned vendor model slugs (`gemini-4`, `claude-4`, `gpt-5`, `Model: "pro"`, `--model=flash`) in `skills/` or `agents/*.md`:
     - **Allowed Swarm Model Families**: **`Neon`** (Strong / Reasoning Tier) and **`Hydrogen`** (Fast / Executor Tier) ONLY.
     - **Excluded Swarm Model Families (Never Auto-Select)**: **`Carbon`**, **`Sonnet`**, and **`Opus`** (and any other non-Neon / non-Hydrogen models) MUST NEVER be auto-selected by the Swarm Coordinator for `@author` or `@verifier` workers, even when listed in `swarm{action: "models"}`.
     - **Strong / Reasoning Tier**: Resolved live **`Neon`** entry (or Coordinator `inherit` when the Coordinator is already on `Neon`).
     - **Fast / Executor Tier**: Resolved live **`Hydrogen`** entry from `swarm{action: "models"}`, falling back safely to `inherit` (omitting `model`) if no `Hydrogen` entry is exposed—never substituting `Carbon`, `Sonnet`, or `Opus`.
   - All 8 bundled `agents/*.md` manifests remain strictly at `model: inherit` (enforced by `FrontmatterValidator.validate_agent()`) so single-session `/implement`, `/lite`, and `/diagnosing-bugs` continue leveraging Antigravity Orchestrator Mode cleanly.

2. **Two-Tier Work-Type Routing Matrix (`Hydrogen` vs `Neon`)**:
   - **Fast / Executor Tier (`Hydrogen`)** (`swarm{action: "add", ..., model: "<resolved-hydrogen>"}`):
     - Standard/routine `@author` vertical leaf tickets with clear Given/When/Then acceptance criteria, isolated single-file seams, CRUD/UI/CLI/test work, focused local refactors, docs/config updates, and `[PRUNE]`/`[SUBTRACT]` cleanup tickets.
   - **Strong / Reasoning Tier (`Neon` / `inherit`)** (`swarm{action: "add", ...}` omitting `model` when Coordinator runs `Neon`, or `model: "<resolved-neon>"`):
     - The **Swarm Coordinator** session itself (Single Strong Model: `Neon`).
     - High-risk/complex `@author` tickets: Foundation-First slices (`Ticket 01` DB schemas/migrations/auth boundaries), tickets touching Domain A/B attack surfaces (`auth`, `middleware`, `api/routes`, `scripts/*.py` with `subprocess`/`sqlite3`/`tempfile`, `hooks.json`), or complex concurrency/state-machine/algorithmic core seams.
     - **Lazy `@verifier`** workers (spawned only on `>= 3` worker waves or risky waves).

3. **In-Place Worker Escalation via `swarm{action: "model"}` (`Hydrogen` -> `Neon` Only)**:
   - When a Fast/Executor-tier (`Hydrogen`) `@author` worker fails its first verification cycle due to non-trivial reasoning, typing, or architectural complexity (rather than a trivial syntax/lint typo), the Coordinator upgrades that worker in-place strictly to **`Neon`** via `swarm{action: "model", name: "ticket-<NN>", model: "<resolved-neon>"}` for retry cycle 2—preserving conversation history and isolated worktree progress without calling `swarm{action: "kill"}` and without ever escalating to `Carbon`, `Sonnet`, or `Opus` (falling back safely to current tier if `Neon` is unavailable in `swarm{action: "models"}`)—while remaining strictly bounded by the two-failure Attack-the-Premise circuit breaker.

4. **Optional `**Model Tier:**` Ticket Hint, Routing Precedence & High-Risk Floor**:
   - `/to-tickets` emits an optional advisory field `**Model Tier:** fast | strong` in ticket templates (`ticket-template-local.md` and `ticket-template-github.md`) leveraging its Single Strong Model decomposition context.
   - Legacy or manually authored tickets omitting `**Model Tier:**` remain 100% compatible via the Coordinator's deterministic risk heuristics, with zero changes required to `.scratch/<slug>/state.json` schema.
   - Routing precedence is strictly deterministic:
     `Explicit Operator Override` > `Coordinator High-Risk Floor (Domain A/B attack surfaces or Foundation-First schema/migrations auto-elevate to strong)` > `Ticket **Model Tier:** Hint` > `Default fast (standard leaf @author)`.

5. **Fresh-Tab Model-Picker Handoff Tip & Swarm Board Observability**:
   - When `/to-tickets` emits the multi-ticket `/swarm` starter block (frontier `>= 2`), it includes a single concise model-picker tip immediately above the 4-backtick fence reminding the operator to open a **fresh tab** on a **Single Strong Model (`Neon`)** (never inside the Command Center tab, and avoiding Antigravity Orchestrator double-orchestration because worker tiering across `{Neon, Hydrogen}` is handled dynamically by the playbook), while preserving copy-paste purity of the 4-backtick block across `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/ask-matt/references/STARTER-PROMPTS.md`.
   - `skills/ask-matt/SKILL.md` Section 6 sharpens the explicit contrast between **Antigravity Orchestrator Mode** (single-session `/implement`, `/implement --direct`, `/lite`, `/diagnosing-bugs`) and **Single Strong Model + Work-Type Dynamic Model Tiering** (`/swarm`), adding zero bytes to `rules/AGENTS.md`.
   - During each wave dispatch (and upon any in-place escalation), the Coordinator logs the resolved worker model tier assignments directly on the swarm board (e.g., `ticket-01 -> strong (Neon / inherit)`, `ticket-02 -> fast (Hydrogen)`, or `ticket-02 escalated fast (Hydrogen) -> strong (Neon)`) without mutating `.scratch/<slug>/state.json` schema.

6. **Strict Command Center Hub (`DAG_COMPLETE` Report-Back — Amends ADR 0065 Decision #3)**:
   - Because `/swarm` runs in an isolated fresh tab to protect the Command Center context window, upon reaching `DAG_COMPLETE` (all tickets landed on `feat/<feature-slug>` and resolved via `agy-matt resolve`, leaving `.scratch/<slug>/state.json` and `task-graph.md` synchronized at `N/N resolved`), the Swarm Coordinator MUST NOT emit `/code-review --fix` or any downstream starter prompt block inside the `/swarm` tab.
   - Instead, restoring [ADR 0044](./0044-command-center-prompt-exclusivity-and-worker-termination-protocol.md) Command Center Prompt Exclusivity across both `/implement` and `/swarm`, the Coordinator emits a concise `DAG_COMPLETE` completion summary (`N/N` tickets resolved, landed commits, model-tier summary) and directs the operator back to the **Command Center (CC) tab**, where CC queries live `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>` and owns Stage III routing (`/code-review --fix` -> Dual-Domain Security Gate -> `/pr`).

## Considered Options
- **Retain Default `inherit` for All `/swarm` Workers (Rejected)**: Forces every parallel leaf ticket onto the heavy Coordinator model unless operators manually repeat override instructions every session.
- **Allow Arbitrary Models (`Carbon`, `Sonnet`, `Opus`) in Auto-Routing (Rejected)**: Risks unexpected quota burn, cross-vendor latency/pricing surprises, or non-uniform tool behavior during parallel waves; confining `/swarm` strictly to `{Neon, Hydrogen}` keeps cost, quota, and latency predictable.
- **Run `/swarm` Coordinator Under Antigravity Orchestrator Mode (Rejected)**: Introduces redundant internal Planner-Executor handoffs on every swarm board message (double orchestration, per ADR 0065).
- **Hardcode Versioned Vendor Model IDs or `pro`/`flash` in Skills/Agents (Rejected)**: Breaks portability across plans (Free/Pro/Ultra/Workspace/BYOK) and violates `FrontmatterValidator.validate_agent()`.
- **Three-Tier Worker Classification or Mandatory `state.json` Schema Extension (Rejected)**: Adds unnecessary classification ambiguity and schema migration burden for marginal benefit over a crisp 2-tier Fast/Strong split with in-place escalation.

## Consequences
### Positive
- Brings Orchestrator-grade speed and quota efficiency (Strong Coordinator + Fast Leaf Workers) to parallel native `/swarm` waves without double orchestration.
- Keeps security-sensitive, schema-foundation, complex-logic, and Lazy `@verifier` workloads protected on the Strong tier, with automatic in-place recovery if a fast-tier ticket proves harder than expected.
- Preserves 100% backward compatibility with existing `state.json` files, legacy tickets, and `agents/*.md` `model: inherit` contracts.

### Trade-offs
- Adds one lightweight `swarm{action: "models"}` discovery call at Wave 1 of each `/swarm` session.
- Requires keeping the `/swarm` starter block synchronized across `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/ask-matt/references/STARTER-PROMPTS.md`, and updating ADR 0065's corresponding living spec and test assertions.
