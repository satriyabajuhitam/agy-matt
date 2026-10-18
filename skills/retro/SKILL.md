---
name: retro
description: >-
  Conduct a retrospective on a coding session to audit and improve the agent's environment.
  Analyzes session friction across 7 categories, turns mechanical mistakes into automated
  checks or lifecycle hooks, and reserves coding standards for the reviewer agent.
  Use after completing a coding session to audit environment friction and synthesize automated checks or hooks.
---

# Retro: Agent Environment Auditor (Antigravity Edition)

Conduct a retrospective on a development session to improve the coding agent's **environment** for all future runs.

> **Operational Invariant: Audit the Environment, Not the Code**
> `/retro` does not review feature code (that is the role of `/code-review`). It investigates friction, dead ends, and mistakes during a session to make the agent's environment more ergonomic, deterministic, and self-correcting.

---

## When to Reach for `/retro`

- **After a high-friction session**: The agent struggled to find files, made mistakes an automated check could have prevented, or hit walls due to missing access.
- **After fixing a hard bug (`/diagnosing-bugs`)**: To determine what check, hook, or test would have prevented the bug in the first place.
- *Smooth sessions have little to teach*: Do not run `/retro` after trivial, frictionless tasks where no meaningful environment improvements exist.

---

## The Core Rule: Implementer vs. Reviewer Context Pressure

All development involves two distinct agent roles:
1. **The Implementer Agent**: Carries the highest context pressure. It reads files, writes code, experiments, and debugs.
2. **The Reviewer Agent**: Carries minimal context pressure. It only inspects a diff.

> **Crucial Rule**: Never add new coding standards to `AGENTS.md`—it inflates the context window of every single implementer session. Direct coding standards to `rules/AGENTS.md` or `CODING_STANDARDS.md` where the **reviewer agent** enforces them.

---

## The 7 Audit Categories

| Category | Indicator of Friction | Remediation Action |
| :--- | :--- | :--- |
| **1. Navigation** | Agent spent multiple turns searching for a file or dependency | Add a **navigation pointer** in an existing file the agent already reads (`AGENTS.md` or `GLOSSARY.md`). |
| **2. Automated Checks** | Agent made a mechanical mistake (syntax, import shape, type error) | Create an **automated check**: compiler check, linter rule, or Antigravity Hook (`hooks.json`). |
| **3. Coding Standards** | Reviewer agent missed a nuanced design or style mistake | Add a targeted heuristic rule to `CODING_STANDARDS.md` for the reviewer. |
| **4. Rules Bloat** | `AGENTS.md` has grown large or unwieldy | Move domain rules into modular files under `.agents/rules/` or into automated checks. |
| **5. Tool Economy** | Agent executed verbose tool calls flooding the context | Streamline command outputs (e.g. pipe to `jq`, limit search depths). |
| **6. No-Ops** | Instructions in rule files that never actually affect behavior | Delete the redundant prose (**Delete No-Ops**). |
| **7. Information Access** | Agent lacked visibility into logs, databases, or services | Broaden access: pipe server logs to a file, provide read-only CLI access. |

---

## Mechanical Mistakes vs. Judgement Calls

Before drafting any recommendation, classify the issue:
- **Mechanical Violations** (fixed syntax, banned API, wrong directory, missing `tsc` check):  
  $\rightarrow$ **Must become a deterministic check!** Propose an Antigravity Hook (e.g., `Stop` gate or `PostToolUse` script) or a linter rule. Never solve a mechanical mistake with prose rules.
- **Judgement Calls** (architectural consistency, readability, design taste):  
  $\rightarrow$ Propose a concise rule in `CODING_STANDARDS.md` for the Reviewer agent.

---

## Execution Runbook

### Step 1: Ingest Session Evidence
Inspect the primary sources for the session:
1. Read the session transcript log: `.gemini/antigravity/brain/<id>/transcript.jsonl` (or task logs).
2. Inspect the git commit history: `git log -n 5 --stat`.
3. Note where errors, repeated retries, or excessive tool turns occurred.

### Step 2: Formulate Candidates in Severity Order
Synthesize candidate improvements across the 7 categories. Order candidates by severity (highest impact on future runs first).

### Step 3: Present Proposals via Antigravity Artifact
Render the findings using the [Retro Artifact Template](./resources/retro-artifact-template.md):
- Group findings by category.
- Clearly differentiate mechanical check proposals from prose rules.
- If proposing an Antigravity Hook, provide the exact JSON snippet matching [Hook Proposal Template](./resources/hook-proposal-template.json).

### Step 4: Human-in-the-Loop Sign-Off
- Await the user's explicit confirmation via `ask_question` or prompt before modifying any file, rule, or hook.
- Only apply the specific improvements that the user selects.
