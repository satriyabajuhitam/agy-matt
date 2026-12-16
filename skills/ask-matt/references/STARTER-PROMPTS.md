# Ready-to-Run Starter Prompts Reference

[← Back to ask-matt SKILL.md](../SKILL.md)

When routing to a downstream phase, prefer concise 1-line starter commands inside 4-backtick bash blocks from Command Center sessions (`[BIFUR-01]`, `[LEAN-CMD-01]`). When explicit context pointers are required, use the templates below.

---

## Brownfield Delta Specification Prompt

````markdown
```markdown
/to-spec --delta <domain>
Context: docs/specs/<domain>/spec.md#L1-L120
Target Domain: <domain>
Output: .scratch/<feature-slug>/spec.md
Instructions:
1. Inspect existing living specification at docs/specs/<domain>/spec.md.
2. Synthesize delta requirements into ## ADDED Requirements, ## MODIFIED Requirements, and ## REMOVED Requirements.
3. Enforce Additive Scenario Merging: preserve all unmentioned baseline Given/When/Then scenarios.
4. Verify highest architectural seams and define explicit [TAG-ID] scenario tags.
5. Publish to issue tracker with ready-for-agent label.
```
````

## Greenfield Specification Prompt

````markdown
```markdown
/to-spec <domain>
Context: Settled conversation decisions, GLOSSARY.md, docs/adr/
Output: docs/specs/<domain>/spec.md
Instructions:
1. Verify highest architectural seams for the new domain.
2. Author comprehensive Given/When/Then scenarios for all baseline requirements.
3. Establish Tier 3 Living System Specification and publish with ready-for-agent label.
```
````

## Single-Ticket Micro-Swarm Prompt

````markdown
```markdown
/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md
```
````
*(Workers automatically ingest `Context:`, `Seam:`, and `Verification:` metadata from the ticket file on disk. Use strictly when unblocked frontier size is `1`, suppressing `/swarm`.)*

## Multi-Ticket DAG Native `/swarm` Prompt

Use for `>= 2` orthogonal unblocked frontier tickets (`<= 8` advisory soft cap) following the [DAG-Aware Native Swarm Playbook](../../to-tickets/references/swarm-dag-playbook.md) and [Ask Matt Model Mode Guidance](../SKILL.md). (`/implement-spawn` is omitted from default handoffs as a maintenance-only fallback for `> 8`-ticket sequential sidebar-tab DAGs or unattended standalone terminal runs.)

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
