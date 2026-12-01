# ADR 0046: Two-Stage Thesis-Antithesis Boost Swarm, Physical Dependency Grounding, and Bounded Citation Engine

## Status
Accepted

## Context
Technical research under the `/research` skill serves as a vital upstream feeder for specification synthesis (`/to-spec`), throwaway spikes (`/prototype`), and architectural grilling (`/grill-with-docs`). However, single-agent fact-finding suffers from four compounding architectural failure modes:

1. **Confirmation Bias & Stale Documentation Traps**:
   When prompted with a technical question, an isolated single-stage agent frequently anchors on the first matching tutorial or outdated documentation page, failing to cross-examine whether the API has been superseded, renamed, or deprecated in newer releases.
2. **Hallucinated Host Project Compatibility**:
   Single-stage researchers evaluate documentation in an abstract vacuum without inspecting the host repository's runtime environment or package manifests (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`). Consequently, research notes often recommend libraries requiring language features or runtime versions incompatible with the host project (e.g., proposing Node 22 APIs for a project constrained to Node 18 LTS).
3. **Broken or Uncompiled Code Snippets**:
   Code snippets included in research notes often contain broken syntax, invalid type definitions, or unverified import paths. When downstream agents consume these notes during `/to-spec` or `/implement`, broken snippets trigger compiler failures and unnecessary debugging cycles.
4. **Primary Session Context Bloat**:
   Dumping raw documentation excerpts, extensive web scrapes, and multi-page research narratives directly into the primary conversation window floods the token budget, accelerating premature auto-compaction and degrading reasoning during subsequent planning phases.

To eliminate these vulnerabilities, we adapt the Three-Tier Ephemeral Swarm and Adversarial Improvement paradigms established in [ADR 0031](./0031-three-tier-swarm-and-ephemeral-context-hygiene.md), [ADR 0034](./0034-adversarial-spec-auditor-and-seam-verification.md), and [ADR 0038](./0038-three-stage-ephemeral-bug-isolator-and-falsification-engine.md) directly into the fact-finding lifecycle of `/research`.

---

## Decision

We formally decide to establish the **Two-Stage Thesis-Antithesis Boost Swarm**, **Physical Dependency Grounding Protocol**, **Snippet Compilation & Sanity Gate**, and **Bounded Citation Output Invariant** within `/research`:

```mermaid
flowchart TD
    Coord["Pipeline Coordinator (Primary Session)<br/>- Preserves Lean Context Window (< 15k tokens)<br/>- Zero Monolithic Research Invariant"]

    Coord -->|Stage 1: invoke_subagent| Thesis["Stage 1: Primary Fact-Finder (Thesis Builder)<br/>- TypeName: 'primary-researcher'<br/>- Gathers Tier 1/2 Primary Sources<br/>- Drafts initial findings & citations to .scratch/research/<slug>.stage1.md"]

    Thesis -->|Draft Buffer on Disk & Completion Message| Coord

    Coord -->|Stage 2: invoke_subagent (NEW CONTEXT)| Antithesis["Stage 2: Adversarial Fact-Checker (Devil's Advocate)<br/>- Pristine Context Window (Three-Tag Contract)<br/>- Mandatory Physical Manifest Inspection via read_file<br/>- Probes breaking changes, deprecations & runtime conflicts<br/>- Audits snippet syntax & flags unverified code<br/>- Writes finalized note to .scratch/research/<slug>.md"]

    Antithesis -->|Synthesized Note on Disk & Invalidation Log| Coord

    Coord --> Gate["Double-Verification Gate<br/>- Validates note on disk (.scratch/research/<slug>.md)<br/>- Confirms Tier 1/2 citation table & audit section<br/>- Chat summary strictly bounded to <= 3 bullet points"]

    Gate --> Stop["Recommend-and-Stop<br/>- Recommends downstream phase (/to-spec or /prototype)<br/>- Concludes turn immediately"]
```

### 1. Two-Stage Ephemeral Swarm Topology
- **Pipeline Coordinator Exclusivity**: The primary conversation thread acts strictly as the Pipeline Coordinator. Inline web scraping or monolithic documentation browsing within the primary session is prohibited.
- **Stage 1 (Primary Fact-Finder - Thesis Builder)**:
  - Dispatched via `invoke_subagent` (`TypeName: "primary-researcher"`, `Role: "Primary Fact-Finder"`, `Workspace: "inherit"`, `Model: "flash"`).
  - Traces technical claims directly to Tier 1 and Tier 2 authoritative sources (official documentation, formal RFCs/specifications, official GitHub source repositories).
  - Saves an initial thesis draft to `.scratch/research/<slug>.stage1.md` containing core assertions, code snippets, and source URLs.
- **Stage 2 (Adversarial Fact-Checker - Devil's Advocate)**:
  - Dispatched via `invoke_subagent` (`TypeName: "primary-researcher"`, `Role: "Adversarial Fact-Checker"`, `Workspace: "inherit"`, `Model: "flash"`) with a **pristine context window** (zero prior conversational tokens).
  - Receives context via the **Three-Tag Worker Handoff Contract** (`<original_task>`, `<prior_attempt>`, `<instructions>`).
  - Actively challenges Stage 1 findings: searches for deprecation notices, breaking changes in subsequent releases, API edge cases, and architectural caveats.
  - Synthesizes the finalized research note directly to `.scratch/research/<slug>.md`, integrating a dedicated `## Invalidation & Antithesis Audit` section detailing challenged or overturned assertions.

### 2. Mandatory Physical Dependency Grounding
- The Stage 2 Adversarial Fact-Checker **MUST physically inspect local repository dependency manifests** (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`) using `read_file`.
- The auditor must verify:
  1. The target library and version researched are compatible with the host project's language version, runtime constraints, and peer dependencies.
  2. The researched solution does not introduce conflicting architectural primitives or duplicate existing workspace capabilities.
- If an incompatibility is detected, the auditor must flag the conflict prominently in the research note and document the version delta.

### 3. Snippet Compilation & Sanity Gate
- Every code snippet included in the research note must undergo syntax and typing validation:
  1. Snippets in supported languages (TypeScript/Python/Go/Rust) must be checked for valid syntax and correct exported API usage.
  2. If a code snippet cannot be verified against physical types or compilers, it **MUST be explicitly labeled with `[UNVERIFIED_SNIPPET]` or `[THEORETICAL]`**.
  3. If Stage 2 discovers that a snippet from Stage 1 fails compilation or relies on deprecated APIs, the failure must be logged in `## Invalidation & Antithesis Audit` and corrected in the finalized code block.

### 4. Double-Verification Gate & Bounded Citation Output Invariant
- Upon receiving completion from Stage 2, the Pipeline Coordinator executes a mechanical verification check on `.scratch/research/<slug>.md`:
  - Confirms the document physically exists on disk.
  - Verifies the presence of the `## Executive Summary` ($\le 3$ sentences), `## Citation & Evidence Table` (with $\ge 1$ Tier 1 or Tier 2 URL), and `## Invalidation & Antithesis Audit`.
- **Bounded Citation Output Invariant**: Chat transcript output emitted by the coordinator is strictly capped at **$\le 3$ high-impact bullet points**, followed by a clickable `file://` link to the on-disk note and copy-pasteable next-phase command. Raw documentation dumping in chat is strictly prohibited.

### 5. The `--direct` Escape Hatch
- For low-risk factual lookups, simple CLI syntax checks, or minor parameter clarifications, the operator may pass `--direct` (`/research <query> --direct`).
- Under `--direct`, the Pipeline Coordinator executes a single-stage fact-finding subagent (Stage 1 only) and bypasses the Stage 2 adversarial audit, writing directly to `.scratch/research/<slug>.md`.

### 6. Pluggable Discovery Provider (Opt-In with Graceful Fallback)
- **Zero-Dependency Native Baseline**: The default discovery transport strictly employs native Antigravity primitives (`search_web`, `read_url_content`) *(originally paired with `hooks/research-cache.sh`, later retired under [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md))*. This guarantees 100% out-of-the-box functionality across any environment with zero external API keys or subscription requirements.
- **Opt-In Neural Search Acceleration**: When external semantic discovery tokens (`EXA_API_KEY` or `CONTEXT7_TOKEN`) are detected in the execution environment, the discovery subsystem activates a pluggable neural adapter (`scripts/internal/search_provider.py`). This adapter routes initial query sweeps through neural embeddings, enabling semantic filtering, direct Markdown extraction, and elimination of third-party SEO spam.
- **Strict Source Hierarchy Preservation**: Regardless of whether search results originate from native tools or neural APIs (Exa.ai / Context7), the discovery layer acts strictly as a retrieval transport. All surfaced evidence MUST still be traced and gated against canonical Tier 1 (official docs, RFCs, GitHub source) and Tier 2 (release notes) domains, and MUST be subjected to Stage 2 adversarial manifest verification.

---

## Consequences

### Positive
- **Dialectical Truth Gating**: Thesis-Antithesis interplay actively weeds out deprecated APIs, stale blog tips, and confirmation bias before plans harden.
- **Repository-Grounded Research**: Physical inspection of local manifests ensures proposed solutions actually work within the project's existing runtime and dependency matrix.
- **Snippet Reliability**: Prevents non-compiling or hallucinated code snippets from contaminating downstream specifications and TDD cycles.
- **Context Window Hygiene**: Keeps large documentation payloads on disk (`.scratch/research/<slug>.md`), maintaining a lean primary session transcript ($< 15,000$ tokens).
- **Flexible High-Signal Discovery**: Provides opt-in neural search acceleration via Exa.ai or Context7 while preserving 100% standalone, zero-dependency portability on stock environments.

### Negative
- **Latency Overhead**: Running two sequential subagent dispatches introduces ~30–60 seconds of additional turnaround time (mitigated by the `--direct` escape hatch for trivial queries).
- **Dual-Path Transport Testing**: Maintaining a pluggable adapter requires behavioral test coverage for both native tools and external neural API fallbacks.
