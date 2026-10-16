---
name: writing-for-agents
description: >-
  Reference and meta-engineering discipline for writing documents agents consume
  (skills, AGENTS.md, runbooks, and context pointers). Covers the two loads,
  progressive disclosure, completion criteria, leading words, and no-op pruning.
---

# Writing for Agents (Antigravity Edition)

An authoritative meta-engineering reference for authoring any document an AI agent consumes: an Antigravity skill, an `AGENTS.md` / `RULES.md` file, a runbook, or an architectural reference reached by a pointer.

While packaging varies across tools, the cognitive writing discipline is universal: the same levers make every document predictable, ensuring the agent executes the same **disciplined process** on every run rather than producing erratic output.

When authoring or refactoring a skill, read [SKILL-MECHANICS.md](references/SKILL-MECHANICS.md) for frontmatter rules, invocation choices, and router patterns.

---

## High-Level Document Architecture

```mermaid
flowchart TD
    POINTER["Context Pointer<br/>(Skill Description or AGENTS.md link)"] --> WINDOW["Agent Context Window<br/>(Context Load Budget)"]
    WINDOW --> TIER1["Tier 1: In-File Steps<br/>(Sequential operational actions with sharp completion criteria)"]
    WINDOW --> TIER2["Tier 2: In-File Reference<br/>(Co-located rules and domain definitions)"]
    TIER2 -->|Progressive Disclosure| TIER3["Tier 3: Disclosed Reference<br/>(references/*.md loaded only when specific branch triggers)"]
```

---

## 1. Context Pointers

A **context pointer** is a reference held inside the agent's context that names an out-of-context document and encodes the exact condition for reaching it.
- A skill's `description` field is a context pointer.
- A single-line link in `AGENTS.md` is a context pointer.

The pointer's **wording**, not its destination, dictates whether and how reliably the agent reaches the material. A vital document hidden behind a weakly worded pointer causes severe variance bugs.

### Context Pointer Authoring Invariants:
1. **Front-Load the Leading Word**: The opening 3–5 tokens of the pointer do the heavy triggering work in attention heads.
2. **One Trigger Per Branch**: A branch is a distinct case the document handles. Synonyms that rename the same case waste context load—collapse them and keep only genuinely distinct branches.
3. **Cut Identity Already Carried in the Body**: Omit file formats, generic fluff, or metadata that the document itself establishes once opened.

---

## 2. The Two Loads

Every line of instruction you add spends one of two finite budgets:

### Context Load (The Machine's Window)
The permanent token and attention cost of always-loaded material inside the agent's prompt window: `AGENTS.md` rules, system prompts, and skill descriptions.
- **The Failure Mode**: When context load bloats, the model's attention thins across the excess tokens. Every extra line makes every other line less likely to be followed.

### Cognitive Load (The Human's Index)
The memory cost imposed on the human developer: remembering which documents exist and when to invoke each one.
- **The Trade-Off**: Cognitive load is the price of human agency. Spend it where human judgment is required; remove it where automated discovery should take over.

---

## 3. The Information Hierarchy

Every agent document is composed of two fundamental content types:
1. **Steps**: Sequential, ordered actions the agent must perform.
2. **Reference**: Invariants, rules, definitions, and facts consulted on demand.

### The 3-Tier Hierarchy Ladder

Rank every piece of information according to how immediately the agent requires it:

1. **Tier 1: In-File Step**: The primary spine. What the agent executes, in strict chronological order.
2. **Tier 2: In-File Reference**: Consulted on demand during execution. A flat peer-set of rules or invariants grouped under clear headings.
3. **Tier 3: Disclosed Reference**: Pushed out into a separate file (`references/`) and reached only when a context pointer fires.

### Progressive Disclosure
Progressive disclosure is the deliberate move down the ladder—extracting deep reference out of the main file and placing it behind a pointer so the primary operational spine remains clean and legible.
- **The Branching Test**: Inline what *every* run needs; push behind a pointer what only *some* branches reach.
- **Sprawl**: The failure mode where a document becomes excessively long even though every line is individually valid. The cure is progressive disclosure.

### Co-Location
Keep a concept's definition, operational rules, edge cases, and caveats grouped together under a single heading. Never fragment a single concept across multiple disparate sections.

---

## 4. Steps and Completion Criteria

Every step must conclude with an explicit **completion criterion**—the observable condition that signals the work is finished.

### The Two Levers:
- **Clarity**: Can the agent unambiguously distinguish *done* from *not-done*? A vague criterion (e.g. *"ensure architecture is sound"*) triggers **premature completion**—the agent rushes to declare the step done because visible downstream steps pull attention forward.
- **Demand**: How much rigor the criterion enforces. *"Every modified model accounted for in GLOSSARY.md"* forces exhaustive legwork where *"produce a list"* invites cutting corners.

> **Rule**: The strongest completion criteria are both **empirically checkable** (e.g. `tsc --noEmit` exits 0) and **exhaustive**.

---

## 5. Leading Words vs The Negation Trap

### Leading Words
A **leading word** is a compact, high-leverage concept already deeply ingrained in the model's pretraining:
- Examples: *tight*, *red-capable*, *tracer bullet*, *fog of war*, *load-bearing*, *seam*.
- Repeated as an intentional anchor token, it recruits rich pretrained priors using minimal context load.

### The Negation Trap (Don't Think of an Elephant)
Steering an agent by prohibition ("Do not do X") drags the forbidden concept directly into the context window, strongly activating it and making it **more likely to occur**.
- **Prompt the Positive**: State the target behavior directly (*"Write concise one-line comments"* rather than *"Do not write long, rambling, multi-paragraph comments"*).
- If a prohibition is strictly necessary as a hard guardrail, **always pair it immediately with the positive target** so the agent's attention lands on what to do.

---

## 6. Pruning Discipline & Eliminating No-Ops

### 1. Single Source of Truth
Every rule or domain definition must have exactly one authoritative home. Duplicating rules across multiple files multiplies maintenance drag and artificially inflates context weight.

### 2. Environment as Source of Truth
The environment (`package.json`, `.env.example`, `--help` outputs, directory trees) is already a source of truth. Never duplicate facts the agent can inspect in milliseconds via the terminal. Document only what the agent *cannot* find by looking: unwritten conventions, architectural rationales, and hidden gotchas.

### 3. The No-Op Test
Audit documents sentence by sentence:
> *"Does this sentence alter the agent's behavior compared to its default pretraining?"*
If the agent already performs the behavior by default, the sentence is a **no-op** that pays context load to achieve nothing: **delete the entire sentence**.

### 4. Sediment Purging
Sediment consists of stale defensive rules accumulated from long-resolved bugs. Audit documents regularly to core down through sediment and retain only active, load-bearing instructions.

---

## Reference Guides
- [SKILL-MECHANICS.md](references/SKILL-MECHANICS.md): Frontmatter schemas, invocation models, and router skill mechanics.
- [AUDIT-CHECKLIST.md](references/AUDIT-CHECKLIST.md): Actionable 5-dimension audit checklist for reviewing and pruning agent documentation.
