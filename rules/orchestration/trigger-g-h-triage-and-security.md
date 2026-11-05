### Trigger G: Inbound Issue & External PR Triage $\to$ Auto-Dispatch `issue-triager`
- **Detection**: Multiple external bug reports, issues, or community pull requests arrive and require classification.
- **Mandatory Actions**:
  1. Dispatch the dedicated `issue-triager` subagent:
     - **TypeName**: `"self"` / `issue-triager`
     - **Workspace**: `"inherit"`
     - **Prompt**: Issue/PR reference ID with instruction to verify claims empirically and query `.out-of-scope/`.
  2. Receive the 5-state classification and durable agent brief.

---

### Trigger H: Pre-PR Attack Surface Security Gate $\to$ Auto-Dispatch `security-auditor`
- **Detection**: A pull request is being prepared (`/pr`), staged changes are evaluated, and the git diff modifies files matching the **Dual-Domain Attack Surface Matrix** ([ROUTE-01], [BRIEF-02]) or an explicit manual override is active ([ROUTE-04]):
  - **Domain A (Web & Application Endpoints)**: `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, or files declaring `'use server'`.
  - **Domain B (CLI, Tooling & Platform Infrastructure)**: Shell scripts (`scripts/**/*.sh`), internal helpers (`scripts/internal/**/*.py`), process execution (`subprocess`, `os.system`), SQLite database queries (`sqlite3`), and lifecycle hooks (`hooks.json`, `hooks/**/*.sh`).
  - **Explicit Manual Override ([ROUTE-04])**: Inbound review payload specifies `audit_required: true` or Command Center is invoked with `--audit` / `--force-audit`, unconditionally setting `trigger_matched = True`.
- **Mandatory Actions**:
  1. Do NOT generate the PR body or bypass the security check when attack surfaces are modified or manual override is active.
  2. Inspect the staged diff using the Dual-Domain Attack Surface Matrix. If non-attack surface changes (UI styling, documentation, unit tests), bypass Trigger H with zero overhead.
  3. Emit the **Security Decision Audit Trail** ([ROUTE-03]): The Command Center MUST output an explicit single-line log blockquote to chat declaring whether the security audit phase was activated or bypassed along with exact file matches or clean evaluation reason (`> 🛡️ Security Gate: ...`).
  4. Dispatch the dedicated `security-auditor` subagent in read-only mode:
     - **TypeName**: `"self"` / `security-auditor`
     - **Workspace**: `"inherit"`
     - **Model**: `"inherit"`
     - **Prompt**: Direct the subagent to audit the staged changes against the 5 full-stack threat vectors (IDOR/tenancy, unauthenticated server actions, schema validation, mass assignment, client secret exposure) and output `.scratch/<feature-slug>/security-audit.md` (or `.scratch/security/security-audit-<sha>.md`).
  5. Enforce the Severity Gate:
     - **Critical / High Findings**: Halt PR generation immediately with formatted remediation patch diffs; demand resolution before proceeding.
     - **Medium / Low Findings**: Advisory pass; append findings summary and recommendations under `## Merge Danger (Blast Radius)` in the PR description.
