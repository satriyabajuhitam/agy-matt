# ADR 0066: Work-Type Dynamic Model Tiering and In-Place Escalation for Native `/swarm`

## Status
Accepted — Amends [ADR 0065](./0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md) Decision #5 (Swarm Worker Model Routing) while preserving ADR 0065's Single Strong Model Coordinator guidance and `agents/*.md` `model: inherit` invariant.

## Context
Under [ADR 0065](./0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md), `/swarm` Coordinators run on a **Single Strong Model** (e.g., Gemini 4 Neon) to avoid redundant Plan-Execute handoffs on every swarm board message, while `swarm{action: "add"}` defaulted to omitting `model` (`inherit`) unless the operator explicitly requested a faster tier. In practice, this caused every parallel `@author` worker—including routine vertical/leaf implementation tickets, tests, UI/CLI slices, and `[PRUNE]` cleanups—to inherit the Coordinator's heavy reasoning model, losing the speed and quota efficiency that single-session `/implement` already achieves through Antigravity Orchestrator Mode (Planner + fast Executor).

## Decision

1. **Proactive Wave-1 Model Discovery (Zero Hardcoded Vendor IDs)**:
   - At Wave 1 startup of a DAG-Aware Native `/swarm` session, the Coordinator proactively queries `swarm{action: "models"}` once to map live available models in the operator's plan into two capability tiers without hardcoding vendor model strings in `skills/` or `agents/*.md`:
     - **Strong / Reasoning Tier**: The Coordinator's own model (`inherit`, e.g., Neon-class reasoning tier).
     - **Fast / Executor Tier**: The fastest/lightweight execution model returned by `swarm{action: "models"}` (e.g., Hydrogen-class executor tier), falling back safely to `inherit` (omitting `model`) whenever the account catalog exposes no distinct fast execution tier.
   - All 8 bundled `agents/*.md` manifests remain strictly at `model: inherit` (enforced by `FrontmatterValidator.validate_agent()`) so single-session `/implement`, `/lite`, and `/diagnosing-bugs` continue leveraging Antigravity Orchestrator Mode cleanly.

2. **Two-Tier Work-Type Routing Matrix**:
   - **Fast / Executor Tier** (`swarm{action: "add", ..., model: "<fast-tier>"}`):
     - Standard/routine `@author` vertical leaf tickets with clear Given/When/Then acceptance criteria, isolated single-file seams, CRUD/UI/CLI/test work, focused local refactors, docs/config updates, and `[PRUNE]`/`[SUBTRACT]` cleanup tickets.
   - **Strong / Reasoning Tier** (`swarm{action: "add", ...}` omitting `model` / `inherit`):
     - The **Swarm Coordinator** session itself (Single Strong Model).
     - High-risk/complex `@author` tickets: Foundation-First slices (`Ticket 01` DB schemas/migrations/auth boundaries), tickets touching Domain A/B attack surfaces (`auth`, `middleware`, `api/routes`, `scripts/*.py` with `subprocess`/`sqlite3`/`tempfile`, `hooks.json`), or complex concurrency/state-machine/algorithmic core seams.
     - **Lazy `@verifier`** workers (spawned only on `>= 3` worker waves or risky waves).

3. **In-Place Worker Escalation via `swarm{action: "model"}`**:
   - When a Fast/Executor-tier `@author` worker fails its first verification cycle due to non-trivial reasoning, typing, or architectural complexity (rather than a trivial syntax/lint typo), the Coordinator upgrades that worker in-place to the Strong/Reasoning tier via `swarm{action: "model", name: "ticket-<NN>", model: "<strong-tier>"}` for retry cycle 2, preserving conversation history and isolated worktree progress without calling `swarm{action: "kill"}`, while remaining strictly bounded by the two-failure Attack-the-Premise circuit breaker.

4. **Optional `**Model Tier:**` Ticket Hint, Routing Precedence & High-Risk Floor**:
   - `/to-tickets` emits an optional advisory field `**Model Tier:** fast | strong` in ticket templates (`ticket-template-local.md` and `ticket-template-github.md`) leveraging its Single Strong Model decomposition context.
   - Legacy or manually authored tickets omitting `**Model Tier:**` remain 100% compatible via the Coordinator's deterministic risk heuristics, with zero changes required to `.scratch/<slug>/state.json` schema.
   - Routing precedence is strictly deterministic:
     `Explicit Operator Override` > `Coordinator High-Risk Floor (Domain A/B attack surfaces or Foundation-First schema/migrations auto-elevate to strong)` > `Ticket **Model Tier:** Hint` > `Default fast (standard leaf @author)`.

5. **Model-Picker Handoff Tip & Swarm Board Observability**:
   - When `/to-tickets` emits the multi-ticket `/swarm` starter block (frontier `>= 2`), it includes a single concise model-picker tip immediately above the 4-backtick fence reminding the operator to run the `/swarm` tab on a **Single Strong Model** (avoiding Antigravity Orchestrator double-orchestration because worker tiering is handled dynamically by the playbook), while preserving copy-paste purity of the 4-backtick block across `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/ask-matt/references/STARTER-PROMPTS.md`.
   - `skills/ask-matt/SKILL.md` Section 6 sharpens the explicit contrast between **Antigravity Orchestrator Mode** (single-session `/implement`, `/implement --direct`, `/lite`, `/diagnosing-bugs`) and **Single Strong Model + Work-Type Dynamic Model Tiering** (`/swarm`), adding zero bytes to `rules/AGENTS.md`.
   - During each wave dispatch (and upon any in-place escalation), the Coordinator logs the resolved worker model tier assignments directly on the swarm board (e.g., `ticket-01 -> strong (inherit)`, `ticket-02 -> fast (<resolved-model>)`, or `ticket-02 escalated fast -> strong`) without mutating `.scratch/<slug>/state.json` schema.

## Considered Options
- **Retain Default `inherit` for All `/swarm` Workers (Rejected)**: Forces every parallel leaf ticket onto the heavy Coordinator model unless operators manually repeat override instructions every session.
- **Run `/swarm` Coordinator Under Antigravity Orchestrator Mode (Rejected)**: Introduces redundant internal Planner-Executor handoffs on every swarm board message (double orchestration, per ADR 0065).
- **Hardcode Vendor Model IDs or `pro`/`flash` in Skills/Agents (Rejected)**: Breaks portability across plans (Free/Pro/Ultra/Workspace/BYOK) and violates `FrontmatterValidator.validate_agent()`.
- **Three-Tier Worker Classification or Mandatory `state.json` Schema Extension (Rejected)**: Adds unnecessary classification ambiguity and schema migration burden for marginal benefit over a crisp 2-tier Fast/Strong split with in-place escalation.

## Consequences
### Positive
- Brings Orchestrator-grade speed and quota efficiency (Strong Coordinator + Fast Leaf Workers) to parallel native `/swarm` waves without double orchestration.
- Keeps security-sensitive, schema-foundation, complex-logic, and Lazy `@verifier` workloads protected on the Strong tier, with automatic in-place recovery if a fast-tier ticket proves harder than expected.
- Preserves 100% backward compatibility with existing `state.json` files, legacy tickets, and `agents/*.md` `model: inherit` contracts.

### Trade-offs
- Adds one lightweight `swarm{action: "models"}` discovery call at Wave 1 of each `/swarm` session.
- Requires keeping the `/swarm` starter block synchronized across `skills/to-tickets/SKILL.md`, `skills/to-tickets/references/command-center-routing-and-cockpit.md`, and `skills/ask-matt/references/STARTER-PROMPTS.md`, and updating ADR 0065's corresponding living spec and test assertions.
