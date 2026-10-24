# ADR 0028: Dual-Domain Attack Surface Matrix & Security Gate Routing Transparency

## Status
Accepted

## Context
In [ADR 0022](0022-full-cycle-phase-orchestrator-and-intelligent-routing.md), we established the Phase Routing State Machine (`route_code_review_verdict()`) and the Trigger H Security Gate (`evaluate_trigger_h()`), governing whether a codebase transition advances from `/code-review` to `/security-audit` or directly to `/pr`.

In practice across recent autonomous delivery cycles (e.g., Track 23 and Track 24), the Command Center consistently bypassed `/security-audit` and jumped straight to `/pr`. Investigation into this behavior revealed three core architectural limitations:

1. **Web-Centric Attack Surface Bias**:
   - `TRIGGER_H_PATTERNS` in `scripts/internal/verify_integrity.py` was hardcoded exclusively to Next.js/Web full-stack conventions (`**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, and files declaring `'use server'`).
   - In developer tooling, Antigravity plugins, and CLI engines (such as `agy-matt`), no web routes or server actions exist. However, critical system attack surfaces are prevalent:
     - Subprocess boundary execution (`subprocess.run`, `os.system`, argument vector injection).
     - Database query parameters (`sqlite3` parameterized binding in discovery cascades).
     - IPC ConnectRPC communications (`agentapi_client.py send` argument parsing and newline sanitization).
     - Ephemeral filesystem deletions and shell helpers (`scripts/*.sh`, `prune-worktrees.sh`).
     - Lifecycle hook definitions (`hooks.json`).
   - Consequently, diffs modifying sensitive execution helpers were classified as `trigger_matched = False`, allowing major tooling modifications to bypass security review entirely.

2. **Silent Bypass & Operator Ambiguity**:
   - When Trigger H returned `False`, the Command Center transitioned immediately to `activePhase: "pr"` and emitted the Structured Session Brief for `/pr` without logging the evaluation result.
   - This "silent bypass" created reasonable doubt for the operator regarding whether the agent omitted the security phase due to an intentional evaluation or model hallucination/context loss.

3. **Inflexible Pattern-Only Gates (Lack of Manual Override)**:
   - The engine lacked an explicit mechanism for human operators or reviewer agents to force a security audit on complex architectural refactors that touched non-standard paths.

---

## Decision

We establish three binding architectural mechanisms to ensure rigorous, context-aware security auditing and transparent phase progression:

### 1. Dual-Domain Attack Surface Matrix
We expand `evaluate_trigger_h` to evaluate two distinct attack surface domains across staged diffs and modified file lists:

1. **Domain A (Web & Application Endpoints)**:
   - `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, and any file containing `'use server'`.
2. **Domain B (CLI, Tooling, & Platform Infrastructure)**:
   - All shell scripts (`scripts/**/*.sh`).
   - Python execution scripts and internal helpers (`scripts/internal/**/*.py`).
   - Files importing or executing system processes (`subprocess`, `os.system`, `shlex`).
   - Files querying local SQLite databases (`sqlite3`).
   - Lifecycle hook manifests (`hooks.json`) and hook runner scripts (`hooks/**/*.sh`).
   - Cross-conversation IPC clients (`agentapi_client.py`).

**Lean Bypass Preservation**: Diffs strictly confined to living specifications (`docs/specs/**`), architectural records (`docs/adr/**`, `GLOSSARY.md`), standalone skill runbooks (`skills/**/SKILL.md`), prompt templates, or isolated unit tests (`tests/**`) that do not alter execution scripts remain classified as **Clean**, advancing directly to `/pr` without synthetic overhead.

### 2. Security Decision Audit Trail (Ban on Silent Bypasses)
- The Command Center MUST emit an explicit, single-line log blockquote to chat immediately upon evaluating the code review verdict:
  - **When Bypassed**:
    `> 🛡️ Security Gate: Bypassed (0 attack surface files detected in diff). Advancing directly to /pr.`
  - **When Activated**:
    `> 🛡️ Security Gate: Trigger H Activated (Attack surfaces detected: <file-list>). Advancing to /security-audit.`
- The audit trail removes all guesswork, providing indisputable proof of rule-driven phase selection.

### 3. Explicit Audit Override (`--audit` / `audit_required`)
We introduce deterministic manual override mechanisms:
1. **Signal Payload Override**: Reviewer sessions can append `audit_required: true` to the `CODE_REVIEW_RESULT` payload to mandate an audit regardless of file patterns.
2. **CLI / Command Center Flag**: Invocations of Command Center orchestration supporting `--audit` or `--force-audit` will force `trigger_matched = True`, routing the workflow through `/security-audit` before PR authoring.

---

## Consequences

### Positive
- **Complete Attack Surface Coverage**: Developer tooling, CLI scripts, and subprocess execution are protected by the same automated security gate that protects web applications.
- **Operator Trust & Visibility**: The Single-Line Audit Trail guarantees transparent phase transitions, confirming that bypasses are deliberate and rule-verified.
- **Safety with Flexibility**: Operators retain final authority to mandate security audits via explicit override flags whenever architectural risk warrants it.

### Negative / Trade-offs
- Tooling and script changes will spend a brief extra cycle in `/security-audit` prior to `/pr`. However, this is an intentional, high-value trade-off that prevents severe vulnerabilities (such as command injection or unescaped shell execution) in production developer environments.
