---
name: wizard
description: >-
  Generate an interactive bash wizard that walks a human through manual procedures only they can perform
  (infrastructure provisioning, credentials/secrets, cloud dashboards, cutovers).
  Use when generating interactive bash wizards for manual human procedures like cloud setup or secrets.
---

# Wizard (Antigravity Edition)

An engineering discipline for authoring interactive, terminal-driven bash wizards that guide human developers through manual setup procedures that only humans can perform.

A **wizard** eliminates the friction of complex manual setups: it opens target dashboard URLs in the developer's browser, gives click-by-click instructions, captures values securely (including hidden secret input), idempotently persists them to `.env` and GitHub Actions secrets (`gh secret set`), and provides a clean summary of completed stages.

---

## The Iron Invariant: Agent vs Human Division of Labor

> **Never invoke or generate a wizard for steps an AI agent can execute directly.**

| Permitted for a Wizard | Banned for a Wizard (Agent Must Do Directly) |
| :--- | :--- |
| Capturing third-party dashboard API keys (Stripe, OpenAI, Supabase, AWS). | Running local database migrations (`npm run db:migrate`). |
| OAuth application registration in developer portals. | Installing packages or modifying `package.json`. |
| Irreversible production cutovers requiring human executive sign-off. | Creating or editing local config files. |
| Authenticating browser-based 2FA / hardware security keys. | Writing tests or generating boilerplate code. |

---

## High-Level Execution Workflow

```mermaid
flowchart TD
    REQ["Human Setup Request / Missing Credentials"] --> P1["Step 1: Scope the Procedure<br/>(Scan .env.example & CI workflows for secrets.*)"]
    P1 --> P1_GATE["Interactive Stage Gate via ask_question<br/>(Confirm stage list & captured values with developer)"]
    P1_GATE --> P2["Step 2: Map Each Stage's Journey<br/>(Trace exact dashboard URLs & click paths)"]
    P2 --> P3["Step 3: Author the Wizard Script<br/>(Copy wizard-template.sh & author stages below marker)"]
    P3 --> P4["Step 4: Static Verification & Hand-off<br/>(bash -n, chmod +x, static trace; DO NOT run end-to-end)"]
```

---

## Step 1: Scope the Procedure

Before writing any script, inspect the repository to map every required manual step and captured value:
1. **Local Configuration Scans**: Inspect `.env`, `.env.example`, `.env.local`, `docker-compose.yml`, and `README.md`.
2. **CI / CD Workflow Scans**: Inspect `.github/workflows/*.yml`. Every reference to `secrets.<NAME>` or `vars.<NAME>` is a value the wizard should configure.
3. **Migration & Cutover Audits**: Identify the current state, target state, and irreversible operations.
4. **Interactive Stage Gate**: Present the ordered list of stages and captured variables to the developer via `ask_question`:
   - Name of each stage.
   - Values captured and persistence destination (`.env`, GitHub secret, both, or action-only).
   - Visibility (`ask` for public values vs `ask_secret` for hidden credentials).

---

## Step 2: Map Each Stage's Journey

For each stage, write the exact journey a developer must follow in the browser:
- Which URL to open.
- The precise navigation breadcrumb: *"Dashboard → Developers → API Keys → Reveal Key → Copy"*.
- The variable name into which the value is recorded.

> **CRITICAL RULE**: Never invent dashboard UI steps. If the current layout of a third-party dashboard is unknown or ambiguous, check official documentation or explicitly ask the developer.

---

## Step 3: Author the Wizard Script

Copy the official library template from [wizard-template.sh](templates/wizard-template.sh) to the target path (e.g. `.scratch/setup.sh` or `scripts/setup-services.sh`):

```bash
cp /srv/agy-workspaces/booster/agy-matt/skills/wizard/templates/wizard-template.sh scripts/setup-services.sh
```

### Script Structure & Rules:
1. **Never edit above the `# STAGES` marker**: The library provides battle-tested cross-platform browser opening (`wslview`, `explorer.exe`, `xdg-open`, `open`), terminal clearing, ANSI color palettes, `.env` file mode `0600` protection, and `gh` CLI secret setters.
2. **Author the stages inside `run_wizard()`**:
   - Set `TOTAL_STAGES` to the exact count of stages.
   - Use `banner "Title"` for the opening frame.
   - Create one `stage "Name"` per logical human task.
   - Use `say "..."` for context and `step "..."` for actionable browser clicks.
   - Use `open_url "https://..."` to launch the browser *before* requesting input.
   - Use `ask VAR "Prompt"` for public identifiers (e.g. App ID, Client ID).
   - Use `ask_secret VAR "Prompt"` for sensitive tokens, API keys, and passwords.
   - Use `write_env VAR "$VAR"` for local persistence (idempotent, supports re-runs).
   - Use `set_secret VAR "$VAR"` only for values needed by GitHub Actions CI.
   - Use `confirm "Question"` as a `[y/N]` gate before any irreversible action.

See [WIZARD-PATTERNS.md](references/WIZARD-PATTERNS.md) for complete reference implementations (Stripe, Supabase, OAuth, Cutovers).

---

## Step 4: Verify and Hand Off

Execute static validation and deliver the execution instructions:

1. **Syntax Validation**:
   ```bash
   bash -n scripts/setup-services.sh
   ```
2. **Make Executable**:
   ```bash
   chmod +x scripts/setup-services.sh
   ```
3. **Static Trace Audit**:
   - **DO NOT run the wizard end-to-end**: The wizard opens browser windows and blocks on interactive human stdin.
   - Statically trace every captured variable from Step 1 to verify it has matching `write_env` and `set_secret` calls.
   - Verify that every `set_secret` variable name exactly matches the corresponding `secrets.*` identifier in `.github/workflows/`.
4. **Developer Hand-Off**:
   - Instruct the developer to execute the script in their terminal:
     ```bash
     bash scripts/setup-services.sh
     ```
   - If the script is a repeatable onboarding asset, commit it and link it in `README.md`. If it is a one-off setup, mark it for deletion upon completion.
