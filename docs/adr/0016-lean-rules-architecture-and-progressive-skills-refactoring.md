# ADR 0016: Lean Rules Architecture & Truncation-Resilient Progressive Skills

## Status
Superseded/Calibrated by [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md) (nested `rules/` `@[...]` include layout retired in favor of 1-level native `rules/`; progressive skills disclosure preserved)

## Context
In Antigravity, workspace rules (`GEMINI.md` / `AGENTS.md`) serve as always-on system instructions injected into every agent turn within the `<user_rules>` system block. Sesuai spesifikasi resmi Antigravity ([`rules.md`](file:///home/agyuser/.gemini/antigravity/builtin/skills/agy-customizations/docs/rules.md)), the runtime enforces a strict **Per-File Size Limit of 24 KB (24,000 bytes)** after expanding native include directives (`@[label](path)`), silently truncating rule text on line boundaries whenever content exceeds the cap.

Empirical investigation across cross-project sessions (notably `agy-memory` session `32495955-87b7-4bc8-b76e-b1fd149fc54d` and active `agy-matt` turns) revealed three critical architectural failure modes:

1. **Catastrophic Silent Rule Truncation (>54% Dropped)**:
   The master rules composer [`rules/AGENTS.md`](file:///srv/agy-workspaces/booster/agy-matt/rules/AGENTS.md) expanded to **54,620 bytes**, triggering Antigravity's 24 KB per-file ceiling and causing **29,833 bytes** to be dropped silently.
   Crucial operational guardrails—specifically `rules/subagent-orchestration.md` (23,006 bytes, defining the Anti-Monolithic Invariant and Single-Ticket Micro-Swarm triggers) and `rules/prompt-engineering-discipline.md` (5,881 bytes)—were 100% truncated out of the system prompt across all sessions.

2. **Compaction Vulnerability in Downstream Workspaces**:
   In long-running sessions, Antigravity triggers automatic session compaction (`# Resuming from a compaction`). Because the skill runbook (`skills/implement/SKILL.md`) is loaded ephemerally into conversational working memory rather than system rules, compaction summaries erased the procedural micro-swarm instructions. With `subagent-orchestration.md` simultaneously truncated from `<user_rules>`, the agent operated with zero active guardrails against inline code editing, succumbing to LLM completion bias and modifying production files directly in the primary session.

3. **Knowledge Allocation Anti-Pattern (Rules Bloat vs. Dormant Skills)**:
   Rules suffered from knowledge sprawl—accumulating detailed runbooks for 8 distinct subagent triggers, Ousterhout deep module design theory, Total TypeScript coding styles, and meta-prompt authoring. Conversely, dedicated on-demand skills (such as [`skills/writing-for-agents/SKILL.md`](file:///srv/agy-workspaces/booster/agy-matt/skills/writing-for-agents/SKILL.md) and [`skills/codebase-design/SKILL.md`](file:///srv/agy-workspaces/booster/agy-matt/skills/codebase-design/SKILL.md)) remained "dormant" because their passive frontmatter descriptions failed to trigger autonomous agent invocation during prompt construction or seam placement.

## Decision
We resolve the 24 KB rule overflow and dormant skill gap through a **Lean Rules Architecture & Dual-Anchor Progressive Activation Model**:

### 1. Tricameral Lean Rules Architecture (< 12 KB Total Expanded Footprint)
We restructure `rules/` into three compact, invariant-only modules, eliminating verbose background narratives and language-specific typing tutorials from always-on rules:
- **`gemini-behavior-guardrails.md` (~4.0 KB)**: Core negative behavioral guardrails: Anti-Lazy Truncation, Mandatory Read-Before-Write, Anti-Sycophancy, Prohibition of Premature Victory ("False Green"), and Host Sandbox Protocol.
- **`operational-invariants.md` (~3.5 KB)**: Core execution and swarm invariants: Anti-Monolithic Invariant (prohibiting inline code editing in the primary session without `--direct`), Pipeline Coordinator Mandate, Recommend-and-Stop Invariant, and Never Reopen Settled Plans.
- **`code-quality-invariants.md` (~2.5 KB)**: Universal code discipline: Clean Comment Discipline (prohibiting Fowler Smell #13 / syntax-repeating comments), Parse at Boundaries, Terminal Output as Ground Truth, and Red-Green-Refactor at Seams.

### 2. Dual-Anchor Activation Pattern (Frontmatter Trigger + Binding Rule Pointer)
Rather than authoring new skills (which would risk routing collisions and inflate the 25-skill catalog), non-invariant procedures and deep domain knowledge are reallocated to existing canonical skills using a two-anchor mechanism:
- **Anchor 1: Semantic Trigger Tuning (YAML Frontmatter)**:
  Skill descriptions in `SKILL.md` are upgraded from passive documentation labels into active operational triggers defining explicit verbs and conditions:
  - `writing-for-agents`: Explicitly covers prompt engineering, XML delimiters, subagent task briefs, and context budgeting.
  - `codebase-design`: Explicitly covers module interface design, seam placement, and deletion tests.
  - `domain-modeling`: Explicitly covers GLOSSARY synchronization and 3-gate ADR management.
  - `code-review`: Explicitly covers staged diff evaluation against Total TypeScript standards and Fowler smells.
- **Anchor 2: Binding Rule Pointers (Single-Line Invariants in `rules/`)**:
  Rules embed concise, legally binding referral invariants mandating just-in-time skill inspection:
  - *Subagent Prompting Invariant*: When synthesizing subagent briefs or prompts via `invoke_subagent`, the agent MUST apply the prompt engineering standards in `skills/writing-for-agents/SKILL.md`.
  - *Architectural Seam Invariant*: When placing module boundaries or refactoring components, the agent MUST consult `skills/codebase-design/SKILL.md`.

### 3. Automated Mechanical Size Guard
To permanently prevent future rule bloat regressions:
- [`scripts/internal/verify_integrity.py`](file:///srv/agy-workspaces/booster/agy-matt/scripts/internal/verify_integrity.py) is enhanced with an automated **Mechanical Size Guard**.
- The validator parses `rules/AGENTS.md`, resolves all `@[label](path)` includes recursively, and asserts that the combined byte length does not exceed **20,000 bytes** (`MAX_EXPANDED_RULE_BYTES = 20_000`, providing a 4,000-byte safety margin below Antigravity's 24,000-byte cap).
- Any commit or verification run causing rule files to overflow 20 KB immediately fails with exit code 1.

## Consequences
- **Zero Silent Truncation**: Total expanded rule size drops by over 75% (from 54.6 KB to ~11–12 KB), guaranteeing 100% of rules are injected into `<user_rules>` without runtime truncation.
- **Compaction & Session Immunity**: Essential process boundaries (Anti-Monolithic Invariant, Pipeline Coordinator mandate) survive session compaction, preventing inline code editing violations in downstream repositories (e.g. `agy-memory`).
- **Zero Routing Collisions**: Preserves the 25 canonical Matt Pocock skills suite without introducing redundant or overlapping skill definitions.
- **Dormant Skill Awakening**: High-leverage capabilities (prompt engineering, architectural design) are autonomously activated when needed via semantic frontmatter triggers and binding rule pointers.
- **Polyglot & Multi-Project Portability**: Eliminates TypeScript-specific bloat from root rules, allowing `agy-matt` rules to govern Python, Rust, and polyglot workspaces cleanly.
