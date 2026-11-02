---
name: research
description: >-
  Investigate a question against high-trust primary sources in the background and capture the
  findings as a cited Markdown note. Uses bounded read-only subagents to prevent recursive
  spawning and keep the main context window unpolluted.
  Use when investigating technical questions against high-trust primary sources in the background.
---

# Research: Delegated Background Fact-Finding (Antigravity Edition)

The `/research` skill delegates external reading legwork to a **bounded background subagent**, ensuring your active conversation context remains clean while facts are traced directly to their authoritative primary sources.

---

## Core Invariants

### 1. Delegated Legwork, Not Outsourced Thinking
Research is legwork you delegate, not decisions you outsource. The output is a factual, cited Markdown document you can grill, synthesize into a specification (`/to-spec`), or use in an architectural debate. The primary agent and developer retain full decision-making authority.

### 2. High-Trust Primary Sources Only
Every claim must be traced back to the primary source that owns the truth (official documentation, published specifications, first-party GitHub source code, or official API schemas).
- Never accept a secondary blog post or third-party tutorial when the official source is accessible.
- Comply strictly with the [Source Hierarchy Guide](references/SOURCE-HIERARCHY.md).

### 3. Bounded Subagent Execution (Preventing Issue #530)
In unconstrained agent systems, research prompts frequently suffer from **recursive subagent spawning** (a subagent invoking another subagent, consuming hundreds of thousands of tokens).
- In Antigravity, research tasks MUST be delegated to the dedicated **`primary-researcher`** subagent (`TypeName: "primary-researcher"` or `"research"`, `Model: "flash"`).
- This subagent operates exclusively with **read-only tools** (search, URL reading, codebase browsing) and lacks subagent-spawning tools, structurally eliminating recursive loops.

### 4. Output to File or Artifact, Never Ephemeral Chat
The deliverable is a single, permanent Markdown document—never an ephemeral wall of chat text that disappears when the session resets.
- Every claim in the document must include an inline link or explicit citation.
- Use the standard [Research Note Template](resources/research-note-template.md).

### 5. Repository Hygiene: Keep Cruft Out of Git Main
Research files record facts that are true on the day they are written; stale research notes poison future repository reads.
- **Default Location**: Write notes to `.scratch/research/<slug>.md` (which is git-ignored by default) or render as an Antigravity Markdown Artifact.
- Permanent architectural decisions belong in ADRs (`docs/adr/`) via [`/domain-modeling`](../domain-modeling/SKILL.md), not in raw research notes.

---

## Skill Phase Boundaries: When to Reach for What

| Need | Appropriate Skill | Primary Artifact |
| :--- | :--- | :--- |
| **External facts a decision is waiting on** | **`research`** | Cited Markdown Note (`.scratch/research/<slug>.md`) |
| **Interactive design decision with developer** | **`grilling`** | Design Tree & Frontier rounds |
| **Durable architecture decision & domain terms** | **`grill-with-docs`** | ADR (`docs/adr/`) & `GLOSSARY.md` |
| **Code proof / spike in active codebase** | **`prototype`** | HTML demo or 3 UI variants (`?variant=`) |
| **Large-scale foggy greenfield roadmap** | **`wayfinder`** | Decision Map (`wayfinder:map` issue) |

---

## Execution Workflow

```mermaid
flowchart TD
    S1["1. Formulate Question<br/>(Precise, verifiable, bounded scope)"] --> S2["2. Dispatch Background Subagent<br/>(invoke_subagent with TypeName: 'research')"]
    S2 --> S3["3. Trace Primary Sources<br/>(Inspect official docs, repos, specs)"]
    S3 --> S4["4. Synthesize Cited Note<br/>(Apply research-note-template.md)"]
    S4 --> S5["5. Save to .scratch/research/<br/>(Prevent git main poisoning)"]
    S5 --> S6["6. Wakeup & Hand-Off<br/>(Feed findings to /to-spec or /prototype)"]
```

### Step 1: Formulate the Research Question
State the question with precision, including applicable versions, frameworks, and boundaries:
- *Bad*: "Research auth libraries for Next.js."
- *Good*: "Does Better Auth support multi-tenant organization scoping with PostgreSQL adapter in Next.js 15 App Router? Trace exact API signatures and schema requirements."

### Step 2: Dispatch Bounded Background Subagent
Invoke the background research subagent (`primary-researcher` or built-in `research`):
```json
{
  "TypeName": "primary-researcher",
  "Role": "Documentation Researcher",
  "Prompt": "Investigate whether Better Auth supports multi-tenant organization scoping with PostgreSQL in Next.js 15. Consult only official documentation (better-auth.com) and the official GitHub repository. Save a cited findings note to .scratch/research/better-auth-multitenancy.md following the research-note-template."
}
```

### Step 3: Source Verification & Fact Tracing
The subagent reads only Tier 1 / Tier 2 sources:
1. Search and inspect the official docs via `read_url_content` or `search_web`.
2. Inspect library source code or types directly from GitHub if documentation is ambiguous.
3. Validate version numbers and breaking changes against changelogs.

### Step 4: Synthesize Cited Note
Draft the note conforming to [Research Note Template](resources/research-note-template.md):
- **Executive Summary**: Direct answer in 2-3 sentences.
- **Key Findings**: Structured technical points with code snippets.
- **Citation Table**: Every factual claim paired with an authoritative URL.
- **Caveats & Edge Cases**: Unsupported features, runtime requirements, or known bugs.

### Step 5: Deliver & Hand-Off
Save the note in `.scratch/research/<slug>.md`.
When the subagent completes, notify the primary conversation thread with a concise 3-bullet summary and link to the generated note. Proceed immediately to the next phase (`/to-spec`, `/prototype`, or `/grilling`).

---

## Anti-Patterns

| Anti-Pattern | Why It Fails | Antidote |
| :--- | :--- | :--- |
| **Unbounded General Subagents** | General agents possess subagent tools and can spawn recursive loops (#530). | Always invoke dedicated `TypeName: "primary-researcher"` (or `"research"`) subagents with read-only tools. |
| **Secondary Blog Citations** | Medium / Dev.to posts often describe obsolete or incorrect versions. | Follow claims back to the official documentation or source code. |
| **Committing Research to Git Main** | Stale research notes rot and mislead future agents reading the codebase. | Store in `.scratch/research/` or Antigravity Artifacts. Put durable decisions in ADRs. |
| **Uncited Statements** | Assertions without URLs require manual re-verification by developers. | Mandate a direct URL anchor for every technical claim. |
| **Chat Wall-of-Text** | Printing long research summaries directly into chat clutters context and is lost on restart. | Always write to a dedicated Markdown file. |

---

## Supporting References & Resources

- [Source Hierarchy Guide](references/SOURCE-HIERARCHY.md): Clear Tier 1, Tier 2, and Forbidden source definitions.
- [Research Note Template](resources/research-note-template.md): Standardized Markdown template for cited research notes.
