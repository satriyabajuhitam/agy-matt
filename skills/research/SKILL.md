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

---

## Two-Stage Ephemeral Boost Swarm {#two_stage_swarm}

The `/research` skill orchestrates a **dialectical Two-Stage Ephemeral Boost Swarm** to separate the fact-finding legwork from adversarial cross-examination, keeping both phases isolated in pristine subagent context windows and the primary Pipeline Coordinator session lean (< 15,000 tokens).

### Stage 1: Thesis Builder (Primary Fact-Finder)

**Dispatch parameters:**
```json
{
  "TypeName": "primary-researcher",
  "Role": "Primary Fact-Finder",
  "Workspace": "inherit",
  "Model": "flash"
}
```

**Stage 1 responsibilities:**
1. Trace all technical assertions to Tier 1 / Tier 2 primary sources.
2. Persist the initial thesis buffer to **`.scratch/research/<slug>.stage1.md`** before reporting completion.
3. Report completion to the coordinator with a structured `send_message` including the buffer path.

### Buffer Validation & Context Isolation {#buffer_validation}

To preserve primary session token budget and guarantee handoff integrity across swarm stages, the Pipeline Coordinator strictly enforces the following boundary invariants:

#### Prohibition of Primary Browsing & Context Saturation ([ERR-SWARM-01])
- **Anti-Monolithic Invariant**: When handling `/research`, the primary coordinator session is strictly barred from invoking `search_web`, `read_url_content`, or performing monolithic browsing and document scraping directly in the primary session.
- **Context Saturation Prevention**: Direct web fetching saturates the coordinator conversation context with raw markup, large text dumps, and unverified prose, quickly breaching the operational context ceiling.
- **Mandatory Delegation**: All external web discovery, documentation browsing, and source fetching must be delegated exclusively to ephemeral subagents (`primary-researcher`, `Role: "Primary Fact-Finder"`).
- **Self-Correction Guard**: If a monolithic browsing attempt is initiated in the primary session, the coordinator self-correction guard halts the tool call immediately and redirects execution to Stage 1 subagent dispatch.

#### Stage 1 Buffer Pre-Dispatch Validation ([ERR-SWARM-02])
- **Physical Buffer Validation**: Before advancing to Stage 2 (`invoke_subagent`), the coordinator MUST physically validate the existence, non-zero byte size, and non-empty content of the Stage 1 thesis buffer at `.scratch/research/<slug>.stage1.md`.
- **Malformed Payload Interception**: If Stage 1 reports completion but `.scratch/research/<slug>.stage1.md` is missing on disk, has a file size of 0 bytes, or contains whitespace only:
  1. Intercept the missing payload error before calling `invoke_subagent`.
  2. Log `STAGE1_BUFFER_MISSING` with the target file path.
  3. Abort Stage 2 dispatch immediately.
  4. Prompt Stage 1 for buffer regeneration before retrying handoff.
- **Verification Command**: The coordinator verifies buffer integrity via:
  ```bash
  python3 scripts/internal/verify_research.py --validate-stage1 .scratch/research/<slug>.stage1.md
  # or via wrapper script:
  ./scripts/verify-research.sh --validate-stage1 .scratch/research/<slug>.stage1.md
  ```
  Stage 2 dispatch proceeds only when the command exits code 0.

### Stage 2: Adversarial Fact-Checker (Fresh Context Window)

Stage 2 is dispatched as a **brand-new subagent** (`invoke_subagent`) with a fresh conversation ID and zero prior conversational tokens. The coordinator MUST NOT send instructions via `send_message` to the Stage 1 conversation ID ([EPHM-02]).

**[SWARM-02] Three-Tag Handoff Contract — Stage 2 dispatch prompt template:**

````markdown
<original_task>
<research_question>The original research question and version/framework constraints.</research_question>
<target_note>The final synthesized note must be written to `.scratch/research/<slug>.md`.</target_note>
</original_task>

<prior_attempt>
<stage1_buffer>.scratch/research/<slug>.stage1.md</stage1_buffer>
<stage1_claims>
  <!-- Provide a focused excerpt of Stage 1 key claims and finding headlines only.
       Do NOT dump raw web scrapes or intermediate tool logs here. -->
</stage1_claims>
</prior_attempt>

<instructions>
You are the Stage 2 Adversarial Fact-Checker. Your mandate is to attack and cross-examine the
Stage 1 thesis buffer at `.scratch/research/<slug>.stage1.md`. Specifically:

1. Read the Stage 1 buffer from disk via the path in `<prior_attempt>`.
2. Probe for deprecations, breaking API changes, and missing version constraints.
3. Inspect local repository manifests (`package.json`, `pyproject.toml`, `go.mod`, etc.)
   to validate version compatibility against the project's actual dependency tree.
4. Annotate any invalidated claim in a `## Invalidation & Antithesis Audit` section.
5. Write the finalized, synthesized research note to `.scratch/research/<slug>.md`
   following the [Research Note Template](resources/research-note-template.md).
6. Send a structured completion message to the coordinator with status and the final note path.
</instructions>
````

**Handoff hygiene**: The `<prior_attempt>` block must pass explicit disk paths only. Raw web scrapes, HTML dumps, or intermediate tool logs MUST NOT appear in the chat transcript.

### Stage 2 Completion

Upon receiving the Stage 2 completion message, the coordinator double-verifies that `.scratch/research/<slug>.md` exists on disk before surfacing findings to the developer or piping into the next phase (`/to-spec`, `/prototype`, or `/grilling`).

---

## Direct Research Escape Hatch (`--direct`) {#direct_mode}

The `/research` skill provides a `--direct` operational escape hatch (`/research <query> --direct`) for low-risk factual lookups, single-parameter clarifications, and CLI syntax checks.

### Single-Stage Direct Execution ([DIRECT-01])
When `--direct` is passed:
1. **Stage 2 Bypass**: The Pipeline Coordinator skips the Stage 2 Adversarial Fact-Checker dispatch.
2. **Stage 1 Fact-Finder Dispatch**: The coordinator dispatches only Stage 1:
   ```json
   {
     "TypeName": "primary-researcher",
     "Role": "Primary Fact-Finder",
     "Workspace": "inherit",
     "Model": "flash"
   }
   ```
3. **Direct Note Persistence**: Stage 1 writes the cited research note directly to `.scratch/research/<slug>.md`.
4. **Bypass Record**: The note explicitly records that Stage 2 was bypassed under the `--direct` escape hatch (e.g. `**Stage 2:** Bypassed (--direct)` in frontmatter and in `## Invalidation & Antithesis Audit`).

### Snippet Tagging & Citation Preservation ([DIRECT-02])
Direct mode bypasses adversarial cross-examination, but never compromises empirical verification integrity:
- **Snippet Sanity Gate**: All code snippets MUST still adhere to the Snippet Compilation & Sanity Gate. Untagged snippets not backed by Tier 1 citations or stdlib imports are strictly banned; unverified code must be tagged with `[UNVERIFIED_SNIPPET]` or `[THEORETICAL]`.
- **Authoritative Citations**: The Citation & Evidence Table MUST still contain >= 1 Tier 1 or Tier 2 authoritative citation.
- **Double-Verification Gate**: The coordinator executes mechanical validation (`./scripts/verify-research.sh --direct <note>`) before concluding under Recommend-and-Stop.

### Architectural Decision Safeguards ([ERR-DIRECT-01])
- **Prohibition on High-Risk Topics**: Direct mode bypass is prohibited for major library selection, security-critical authentication primitives, or complex architectural trade-offs.
- **Warning & Swarm Recommendation**: If `--direct` is invoked on an architectural decision, the coordinator warns the operator that `--direct` bypasses adversarial dependency grounding and deprecation audits, recommending a full Two-Stage Swarm unless explicitly reconfirmed.

### Ambiguous Source Escalation ([EDGE-DIRECT-01])
- **Ambiguity Detection**: If Stage 1 uncovers conflicting Tier 1 sources, diverging version behaviors, or project compatibility cannot be ascertained, Stage 1 documents the ambiguity and sets `**Escalation-Recommended:** true` in note metadata.
- **Swarm Re-Run Recommendation**: The coordinator alerts the operator in chat that `--direct` is insufficient and recommends re-running a full Two-Stage Swarm.

---

## Primary Chat Summary & Bounded Citation Output ([NOTE-02]) {#bounded_output}

To prevent conversational context bloat and ensure crisp handoffs across engineering phases, research findings in the primary session chat transcript MUST observe the **Bounded Citation Output Invariant**:

1. **Strictly Capped Bullets**: Coordinator output is strictly capped at <= 3 concise bullet points summarizing the core factual conclusions.
2. **Clickable Link**: The output includes a clickable `file://` link to the on-disk note (e.g. `[<slug>.md](file:///srv/agy-workspaces/booster/agy-matt/.scratch/research/<slug>.md)`).
3. **Downstream Command**: The output provides the recommended next-phase command (`/to-spec`, `/prototype`, `/grilling`, or `/grill-with-docs`).
4. **Prohibition of Dumps**: Raw documentation excerpts, multi-paragraph prose, HTML tags, and scraped markdown are strictly barred from the chat transcript.

