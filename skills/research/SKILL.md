---
name: research
description: >-
  Investigate a question against high-trust primary sources in the background and capture the
  findings as a cited Markdown note. Uses bounded read-only subagents to prevent recursive
  spawning and keep the main context window unpolluted.
  Use when investigating technical questions against high-trust primary sources in the background.
---

# Research: Delegated Background Fact-Finding (Antigravity Edition)

Delegate external reading legwork to a **bounded background subagent**, keeping your primary conversation context clean while tracing every factual claim directly to authoritative primary sources.

---

## Core Invariants

1. **Delegated Legwork, Not Outsourced Thinking**: Research delivers a cited Markdown note to feed `/grilling`, `/to-spec`, or `/prototype`. The primary agent and operator retain decision authority.
2. **High-Trust Primary Sources Only**: Trace every claim to Tier 1/2 sources (official docs, W3C/IETF/ECMA specs, first-party GitHub code, or maintainer docs) per [SOURCE-HIERARCHY.md](references/SOURCE-HIERARCHY.md).
3. **Bounded Subagent Execution**: Delegate to **`primary-researcher`** (`TypeName: "primary-researcher"`, inherit model tier per `model: inherit` with zero `Model:` override). Its read-only + web-search toolset excludes subagent spawning, preventing recursive loops.
4. **Output to File or Artifact**: Persist findings using [research-note-template.md](resources/research-note-template.md) at `.scratch/research/<slug>.md` (or render as an Antigravity Artifact) so stale notes never pollute `git main`. Permanent decisions belong in `docs/adr/` via [`/domain-modeling`](../domain-modeling/SKILL.md).

---

## Skill Phase Boundaries

| Need | Skill | Primary Artifact |
| :--- | :--- | :--- |
| **External facts a decision awaits** | **`research`** | Cited Markdown Note (`.scratch/research/<slug>.md`) |
| **Interactive design trade-offs** | **`grilling`** | Design Tree & Frontier rounds |
| **Durable architecture & domain terms** | **`grill-with-docs`** | ADR (`docs/adr/`) & `GLOSSARY.md` |
| **Code spike / state demo** | **`prototype`** | `generative_ui` HTML demo or 3 UI variants |
| **Foggy greenfield roadmap** | **`wayfinder`** | Decision Map (`wayfinder:map`) |

---

## Two-Stage Ephemeral Boost Swarm {#two_stage_swarm}

The `/research` skill executes a **dialectical Two-Stage Ephemeral Boost Swarm**, keeping the primary **Pipeline Coordinator** session lean (`< 15,000` tokens):

```mermaid
flowchart TD
    S1["1. Formulate Question<br/>(Precise versions & scope)"] --> S2["2. Stage 1: Thesis Builder<br/>(primary-researcher -> .scratch/research/<slug>.stage1.md)"]
    S2 --> V1["3. Validate Stage 1 Buffer<br/>(agy-matt research --validate-stage1)"]
    V1 --> S3["4. Stage 2: Adversarial Fact-Checker<br/>(Fresh primary-researcher via Three-Tag Contract)"]
    S3 --> V2["5. Double-Verification Gate<br/>(agy-matt research --validate)"]
    V2 --> OUT["6. Bounded Summary (<= 3 bullets)<br/>(Recommend-and-Stop)"]
```

### Stage 1: Thesis Builder (Primary Fact-Finder)
Dispatch a fresh `primary-researcher` subagent:
```json
{
  "TypeName": "primary-researcher",
  "Role": "Primary Fact-Finder",
  "Workspace": "inherit"
}
```
1. Trace all assertions to Tier 1 / Tier 2 sources using `search_web` and authoritative URLs.
2. Persist the initial thesis buffer to **`.scratch/research/<slug>.stage1.md`** using [research-note-template.md](resources/research-note-template.md).
3. Report completion via `send_message` with the buffer path.

### Buffer Validation & Context Isolation {#buffer_validation}

#### Prohibition of Primary Browsing & Context Saturation ([ERR-SWARM-01])
- **Anti-Monolithic Invariant**: When handling `/research`, the primary coordinator session is strictly barred from invoking `search_web`, URL-fetching tools, or performing monolithic browsing directly in the primary session.
- **Mandatory Delegation**: All external discovery and source inspection must run inside ephemeral `primary-researcher` subagents; any primary-session browsing attempt is aborted and redirected to Stage 1 dispatch.

#### Stage 1 Buffer Pre-Dispatch Validation ([ERR-SWARM-02])
- Before dispatching Stage 2, physically verify `.scratch/research/<slug>.stage1.md` exists and is non-empty. If missing, 0 bytes, or whitespace-only, log `STAGE1_BUFFER_MISSING`, abort Stage 2 dispatch, and regenerate Stage 1.
- **Verification Command**:
  ```bash
  .agents/plugins/agy-matt/scripts/agy-matt research --validate-stage1 .scratch/research/<slug>.stage1.md
  ```

### Stage 2: Adversarial Fact-Checker (Fresh Context Window)
Dispatch a **brand-new** `primary-researcher` subagent (`invoke_subagent`, 0 prior tokens). Reusing the Stage 1 conversation ID via `send_message` is strictly barred (`[EPHM-02]`).

**[SWARM-02] Three-Tag Handoff Contract:**
````markdown
<original_task>
<research_question>Original question, version, and framework constraints.</research_question>
<target_note>Write final synthesized note to `.scratch/research/<slug>.md`.</target_note>
</original_task>

<prior_attempt>
<stage1_buffer>.scratch/research/<slug>.stage1.md</stage1_buffer>
<stage1_claims>
  <!-- Concise headline claims only; NEVER dump raw scrapes or tool logs. -->
</stage1_claims>
</prior_attempt>

<instructions>
You are the Stage 2 Adversarial Fact-Checker. Attack and cross-examine `.scratch/research/<slug>.stage1.md`:
1. Read the Stage 1 buffer from disk via `<prior_attempt>`.
2. Probe for deprecations, breaking API changes, and version mismatches.
3. Inspect local manifests (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`) to verify compatibility.
4. Record invalidated or suspect claims under `## Invalidation & Antithesis Audit`.
5. Write the final note to `.scratch/research/<slug>.md` conforming to `resources/research-note-template.md`, then report completion via `send_message`.
</instructions>
````

---

## Coordinator Double-Verification Gate & Circuit Breaker {#double_verification_gate}

### Autonomous On-Disk Verification ([GATE-01])
Upon Stage 2 completion, execute the mechanical validator and assert exit code `0`:
```bash
.agents/plugins/agy-matt/scripts/agy-matt research --validate .scratch/research/<slug>.md
```
Confirms on-disk existence, all 6 mandatory sections (`## Executive Summary`, `## Technical Findings & Verified Behavior`, `## Citation & Evidence Table`, `## Invalidation & Antithesis Audit`, `## Caveats, Constraints & Breaking Changes`, `## Recommended Next Step`), `>= 1` Tier 1/2 citation URL, and snippet tags (`[VERIFIED]`, `[GROUNDED]`, `[UNVERIFIED_SNIPPET]`, `[THEORETICAL]`).

### Gate Clearance & Recommend-and-Stop ([GATE-02])
On exit code `0`, output the bounded summary (`[NOTE-02]`) and halt under **Recommend-and-Stop** without editing production code or crossing phases autonomously.

### Rejection & Circuit Breaker ([ERR-GATE-01], [ERR-GATE-02], [EDGE-GATE-01])
- **First Failure ([ERR-GATE-01])**: Log `RESEARCH_NOTE_VERIFICATION_FAILED` and re-dispatch a fresh Stage 2 worker with exact validator errors (`fixLoopCount = 1`).
- **Circuit Breaker ([ERR-GATE-02])**: On a second consecutive failure (`fixLoopCount >= 2`), log `RESEARCH_CIRCUIT_BREAKER_TRIGGERED`, surface raw errors, and halt under **Recommend-and-Stop**.
- **Idempotency ([EDGE-GATE-01])**: Re-running `--validate` re-evaluates the disk file cleanly without stale cache state.

---

## Direct Research Escape Hatch (`--direct`) {#direct_mode}

Use `/research <query> --direct` strictly for low-risk factual lookups or CLI syntax checks:
1. **Single-Stage Execution ([DIRECT-01])**: Skip Stage 2; dispatch only Stage 1 (`primary-researcher`, `Workspace: "inherit"`) to write `.scratch/research/<slug>.md` directly, recording `**Stage 2:** Bypassed (--direct)` in metadata and `## Invalidation & Antithesis Audit`.
2. **Integrity & Verification ([DIRECT-02])**: Preserve snippet tags and `>= 1` Tier 1/2 citation; verify via `.agents/plugins/agy-matt/scripts/agy-matt research --direct .scratch/research/<slug>.md`.
3. **High-Risk Guard ([ERR-DIRECT-01])**: Warn and recommend a full Two-Stage Swarm for library selection, auth/security primitives, or architectural trade-offs.
4. **Ambiguity Escalation ([EDGE-DIRECT-01])**: If Tier 1 sources conflict or version compatibility is uncertain, set `**Escalation-Recommended:** true` and recommend re-running a full Two-Stage Swarm.

---

## Primary Chat Summary & Bounded Citation Output ([NOTE-02]) {#bounded_output}

1. **Strictly Capped Bullets**: Output `<= 3` concise bullet points summarizing key findings.
2. **Clickable Link**: Include a relative/clickable link to `.scratch/research/<slug>.md` (e.g., `[<slug>.md](.scratch/research/<slug>.md)`).
3. **Next Command**: Recommend `/to-spec`, `/prototype`, `/grilling`, or `/grill-with-docs`, then halt.
4. **No Raw Dumps**: Never paste scraped HTML, raw documentation blocks, or multi-paragraph prose into chat.

---

## Supporting References & Resources

- [Source Hierarchy Guide](references/SOURCE-HIERARCHY.md): Tier 1, Tier 2, and banned Tier 3 source definitions.
- [Research Note Template](resources/research-note-template.md): Canonical output schema.
