# Skill Mechanics

The skill-specific operational branch of [`writing-for-agents`](../SKILL.md): what changes when the document is an Antigravity skill (frontmatter metadata, the invocation choice, and router skills). Everything else regarding prompt writing is governed by the universal reference in `SKILL.md`.

---

## 1. The Invocation Choice: Balancing the Two Loads

Antigravity skills support two primary invocation models, trading **context load** against **cognitive load**:

### Model-Invoked Skills
- **Behavior**: The skill retains a rich `description` in its YAML frontmatter. Antigravity continuously indexes this description into the model's top-level context, allowing agents to discover and fire the skill autonomously (or via other orchestrator skills).
- **Human Access**: The human developer can still invoke it directly by typing `/skill-name`. Model-invocation always *includes* user invocation; a description only adds autonomous discovery.
- **Budget Impact**: Imposes permanent **context load** on every single conversation turn.
- **Frontmatter Mechanics**:
  ```yaml
  ---
  name: diagnosing-bugs
  description: >-
    Diagnosis loop for hard bugs, flakiness, and regressions. Builds a tight pass/fail
    feedback loop before hypothesizing, reproduces and minimizes to load-bearing elements.
  ---
  ```
- **Authoring Rule**: The description is a high-stakes **context pointer**. Front-load leading words, eliminate redundant branch synonyms, and state exact trigger conditions.

---

### User-Invoked Skills
- **Behavior**: The skill removes itself from the agent's autonomous discovery. It can only be invoked when the human explicitly triggers it (e.g. typing `/retro` or clicking a button in the UI).
- **Budget Impact**: Imposes **zero context load** across turns, but spends **cognitive load**—the human is the index and must remember the skill exists.
- **Frontmatter Mechanics**:
  ```yaml
  ---
  name: retro
  description: Weekly agent environment auditor for investigating friction across 7 categories.
  disable-model-invocation: true
  ---
  ```
- **Authoring Rule**: The description is strictly human-facing: a single-line summary with all triggering keyword lists stripped out.

---

### When to Choose Which
- **Choose Model-Invoked**: When the agent must reach the skill autonomously during multi-step reasoning, or when other orchestrator skills must delegate sub-tasks to it.
- **Choose User-Invoked**: When the skill represents a high-level milestone, an intentional human workflow transition (e.g. `/retro`, `/setup-matt-pocock-skills`), or a manual audit that should never fire spontaneously.

---

## 2. Splitting by Invocation

When refactoring a large document or skill:
- **The Invocation Cut**: Split off a new model-invoked skill only when you have a **distinct leading word** that should trigger it on its own (a trigger term developers actually use in prompts), or when another skill must programmatically invoke it.
- **Cost Awareness**: Every new model-invoked skill spends context load for its always-loaded description. Ensure the independent reach justifies the token spend.

---

## 3. Router Skills: Curing Cognitive Load

When user-invoked skills multiply past what human memory can effortlessly track, that accumulated cognitive load is resolved by a **Router Skill** (e.g. [`ask-matt`](../../ask-matt/SKILL.md)):
- A single user-invoked skill that maps the entire ecosystem and recommends the exact flow based on user intent.
- Operates on the "Recommend and Stop" principle: it guides the human to the right specialized skill without polluting context or attempting to execute the downstream workflow itself.
- Visualizes decision boundaries using Mermaid flowcharts and phase boundary matrices.

---

## 4. Antigravity Body Limits, Schema & `agy plugin validate --strict`

- **24,000-Byte Silent Cutoff**: Antigravity's plugin loader truncates `SKILL.md`, `agents/*.md`, and `rules/*.md` bodies beyond **24,000 bytes** without crashing at runtime. Target `<= 16 KB` for skills and `<= 18 KB` for agents using progressive disclosure (`references/*.md`).
- **Valid Skill Frontmatter Keys**: `name` (must match directory slug), `description` (with trigger phrasing `Use when...`), and optional `disable-model-invocation: true` for explicit human commands.
- **Valid Agent Frontmatter Keys**: `name` (must match filename stem), `description`, `tools` (canonical names: `read_file`, `edit_file`, `write_file`, `run_command`, `send_message`, `invoke_subagent`), `subagent`, `mainAgent`, `model: inherit`, `commandExecutionPolicy`, `skills`. Never declare invalid keys such as `role:`.
- **Pre-Flight Check**: Run `agy plugin validate --strict` (or `agy plugin validate --json .`) to fail on any body-size overflow, ignored nested rule, or malformed frontmatter before release.
