# Spec: Lean Rules Architecture & Truncation-Resilient Progressive Skills

Domain: lean-rules-architecture
Status: Deprecated

> **Deprecated (`AUD-033`)**: The nested `rules/` `@[...]` include architecture specified here was superseded by [ADR 0059](../../adr/0059-native-first-alignment-anti-bloat-and-structural-validation.md) in favor of Antigravity's native 1-level `rules/` loader (`rules/AGENTS.md` + `trigger: glob` language rules). Retained solely as historical reference.

## Context & Motivation
Under Antigravity's customization specification, workspace rules (`GEMINI.md` / `AGENTS.md`) are always-on instructions injected directly into every turn within the `<user_rules>` system block. The Antigravity runtime enforces a strict **Per-File Size Limit of 24 KB (24,000 bytes)** after expanding native include directives (`@[label](path)`), silently truncating rule text on line boundaries whenever content exceeds this cap.

In `agy-matt`, the master rules composer [`rules/AGENTS.md`](../../../rules/AGENTS.md) expanded to **54,620 bytes**, causing Antigravity to silently drop **29,833 bytes** (>54% of total rules). Crucial operational guardrails—notably `subagent-orchestration.md` (defining the Anti-Monolithic Invariant and Single-Ticket Micro-Swarm triggers) and `prompt-engineering-discipline.md`—were 100% truncated from `<user_rules>` across all sessions. When downstream repositories (such as `agy-memory`) experienced automatic session compaction, the ephemeral skill instructions were wiped from active context, and with rules truncated, the agent operated without system-level guardrails, falling into inline code editing bias in the primary session.

Furthermore, skills designed for deep work (such as `writing-for-agents`) frequently remained dormant because passive frontmatter descriptions failed to match real-time prompt authoring and subagent brief construction.

This specification formalizes the **Lean Rules Architecture & Truncation-Resilient Progressive Skills Engine** ([ADR 0016](../../../docs/adr/0016-lean-rules-architecture-and-progressive-skills-refactoring.md)), establishing a lean tricameral rule composition under 20 KB, the Dual-Anchor Activation Pattern to awaken dormant skills on-demand, an automated mechanical size guard in the validator suite, and clean manifest synchronization.

---

## Requirements

### Requirement: Tricameral Lean Rules Decomposition
The plugin's master composer (`rules/AGENTS.md`) MUST be restructured into a tricameral architecture composed strictly of invariant-only modules, guaranteeing that the total expanded rule footprint does not exceed 20,000 bytes.

#### Scenario: [RULE-01] Expanded rule footprint strictly below 20 KB ceiling
- GIVEN the master rules document `rules/AGENTS.md` and its referenced include files
- WHEN all `@[label](path)` directives are recursively expanded into a single continuous document
- THEN the total byte size of the expanded document MUST be less than or equal to 20,000 bytes (`<= 20,000 bytes`)
- AND Antigravity runtime MUST be able to inject the complete rule set into `<user_rules>` with zero truncation

#### Scenario: [RULE-02] Negative behavioral guardrails preserved in concise form
- GIVEN the behavioral guardrails module `rules/gemini-behavior-guardrails.md`
- WHEN inspected for operational constraints
- THEN it MUST preserve hard rules for Anti-Lazy Truncation, Mandatory Read-Before-Write, Anti-Sycophancy, False Green Prohibition, and Host Sandbox Protocol
- AND it MUST eliminate redundant narrative explanations and verbose failure mode examples to fit within 4,000 bytes

#### Scenario: [RULE-03] Process and swarm invariants survival across session compaction
- GIVEN the operational invariants module `rules/operational-invariants.md`
- WHEN inspected for process boundaries
- THEN it MUST explicitly define the Anti-Monolithic Invariant (prohibiting inline code editing in the primary session without `--direct`)
- AND it MUST mandate the Pipeline Coordinator persona for feature and ticket implementation
- AND it MUST enforce the Recommend-and-Stop protocol and Never Reopen Settled Plans invariant
- AND it MUST NOT inline the full 8 subagent trigger runbooks or debate matrices

#### Scenario: [RULE-04] Universal code quality and comment discipline
- GIVEN the code quality invariants module `rules/code-quality-invariants.md`
- WHEN inspected for engineering standards
- THEN it MUST define Clean Comment Discipline prohibiting Fowler Smell #13 (obvious syntax-repeating comments)
- AND it MUST enforce boundary parsing with schemas and type narrowing
- AND it MUST enforce terminal output as ground truth and seam-level behavior testing
- AND it MUST remain language-agnostic across TypeScript and Python workspaces

---

### Requirement: Dual-Anchor Activation Pattern
The plugin MUST implement the Dual-Anchor Activation Pattern to autonomously awaken dormant skills without introducing new skill definitions, combining action-oriented frontmatter triggers with mandatory rule referral invariants.

#### Scenario: [ANCHOR-01] Semantic frontmatter trigger expansion for writing-for-agents
- GIVEN the skill manifest `skills/writing-for-agents/SKILL.md`
- WHEN its YAML frontmatter `description` is parsed by Antigravity's skill catalog
- THEN the description MUST explicitly include operational triggers: prompt engineering, subagent task briefs, XML delimiters, context budgeting, and chain-of-thought sequencing
- AND the description MUST specify: `Use when constructing subagent prompts, task briefs, skills, rules, AGENTS.md, or system prompts`

#### Scenario: [ANCHOR-02] Semantic frontmatter tuning for architectural and review skills
- GIVEN the skills `skills/codebase-design/SKILL.md`, `skills/domain-modeling/SKILL.md`, and `skills/code-review/SKILL.md`
- WHEN their YAML frontmatter `description` fields are inspected
- THEN each description MUST define concrete action verbs and operational trigger criteria (e.g., seam placement, deletion test, 3-gate ADR evaluation, Total TypeScript standards)
- AND the total number of skills in the plugin manifest MUST remain exactly 25

#### Scenario: [ANCHOR-03] Binding Rule Pointers embedded in operational invariants
- GIVEN the operational invariants module `rules/operational-invariants.md`
- WHEN an agent prepares to construct subagent briefs or design architectural boundaries
- THEN the module MUST contain explicit single-line Binding Rule Pointers legally mandating the agent to read `skills/writing-for-agents/SKILL.md` or `skills/codebase-design/SKILL.md`
- AND the rule pointers MUST NOT inline the multi-page procedural text of those skills into the always-on rules

---

### Requirement: Automated Mechanical Size Guard
The plugin validator suite MUST deterministically assert that `rules/AGENTS.md` and all resolved includes strictly comply with the 20,000-byte cap, preventing silent truncation regressions in CI and pre-commit hooks.

#### Scenario: [GATE-01] Deterministic integrity pass when rules comply with size ceiling
- GIVEN `rules/AGENTS.md` and all its composed modules whose total expanded size is `<= 20,000 bytes`
- WHEN `scripts/internal/verify_integrity.py` executes `validate_rule_size_limit`
- THEN the validation step MUST pass with clean status and record zero diagnostic errors
- AND `./scripts/verify-plugin-integrity.sh` MUST exit with code 0

#### Scenario: [GATE-02] Pre-commit and CI rejection when expanded rules exceed ceiling
- GIVEN a modification to any rule file that causes the total expanded footprint of `rules/AGENTS.md` to exceed 20,000 bytes
- WHEN `./scripts/verify-plugin-integrity.sh` is invoked
- THEN the integrity validator MUST fail with exit code 1
- AND the output MUST report a clear error detailing the actual byte count, the 20,000-byte threshold, and the overflow magnitude

---

### Requirement: Routing Evaluation & Collision Gate Invariance
The expanded skill frontmatter descriptions MUST preserve 100% collision-free status across all pairwise skill comparisons and pass all routing evaluation benchmarks.

#### Scenario: [EVAL-01] Zero collision across 300 pairwise comparisons
- GIVEN all 25 skill definitions in `skills/` with expanded frontmatters
- WHEN `scripts/internal/verify_integrity.py` executes the collision gate evaluation
- THEN the total number of detected collisions across all 300 pairwise comparisons MUST be 0 (`Warnings: 0 | Errors: 0`)

#### Scenario: [EVAL-02] Positive routing evaluation for prompt engineering queries
- GIVEN updated evaluation cases in `evals/cases/writing-for-agents.json` containing prompt engineering and subagent brief queries
- WHEN the lexical routing evaluator executes
- THEN all positive prompt cases for `writing-for-agents` MUST resolve with 100% precision
- AND overall suite accuracy MUST remain `>= 95%` (expected 100%)

---

### Requirement: Downstream Plugin Manifest Synchronization
The plugin distribution templates MUST reference `"agy-matt"` uniformly, eliminating stale references to legacy identifiers.

#### Scenario: [SYNC-01] Uniform plugin manifest naming in templates and configs
- GIVEN declarative configuration templates in `templates/` and `.agents/`
- WHEN inspected for plugin identification
- THEN all plugin include declarations and manifest identifiers MUST resolve strictly to `"agy-matt"`
- AND no active configuration may reference legacy `"agy-pocock"`

---

## Testing Decisions

### 1. Primary Testing Seams
- **Integrity & Size Seam**: `scripts/internal/verify_integrity.py` (`validate_rule_size_limit`, `validate_rules_architecture`, and `check_skill_collisions`).
- **Behavioral & Unit Seam**: `tests/test_prompt_and_swarm_ux.py` authoring deterministic test suites for rule expansion, byte measurement, truncation limits, and routing precision.
- **Whole-Plugin Integrity Seam**: `./scripts/verify-plugin-integrity.sh` exercising the entire validator suite end-to-end.

### 2. Deterministic Verification Commands
```bash
./scripts/verify-spec.sh --validate .scratch/lean-rules-architecture/spec.md --strict
./scripts/verify-plugin-integrity.sh
python3 -m unittest discover tests/ -p "test_prompt_and_swarm_ux.py"
```
