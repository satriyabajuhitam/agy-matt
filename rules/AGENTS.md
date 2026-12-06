# agy-matt: Universal Engineering & Agent Quality Standards

Always-on behavioral, architectural, and verification invariants for `agy-matt`. Language-specific rules load on demand via glob triggers (`typescript-standards.md`, `python-standards.md`, `go-standards.md`, `rust-standards.md`).

---

## 1. Behavioral Guardrails

- **No Lazy Truncation**: Never emit placeholder comments (`// ... existing code ...`). Every edit must provide complete drop-in code.
- **Read Before Write**: Always inspect target lines with `read_file` before modifying any file.
- **Anti-Sycophancy**: Never rubber-stamp flawed premises. Challenge edge cases, invariants, and assumptions directly.
- **No Premature Victory ("False Green")**: Never claim success from mental simulation. Milestones pass only when actual terminal verification commands (`tsc --noEmit`, `mypy`, test suites, project build scripts) exit `0`.
- **Sandbox Fallback (`[SANDBOX-01]`)**: Attempt `BypassSandbox: false` first. On `readonly /etc/*: globs not supported`, retry and stay on `BypassSandbox: true` for the session. For standalone git-write, network, or GitHub CLI commands blocked by sandbox boundaries (`.git/*.lock: Read-only file system`, network blocked, or `not logged into any GitHub hosts` when `~/.config/gh/hosts.yml` sits outside the sandbox), immediately retry that single atomic command with `BypassSandbox: true` (identical `toolSummary`, zero `timeout`/`env`/`sudo`/`eval` or `if/else` wrappers) while keeping other steps sandboxed.
- **Empirical Question Classification**: Never ask the user about observable codebase facts, types, or tool behavior—inspect files or spike via `/prototype` instead. Reserve user questions strictly for subjective product or business preferences.
- **Nested Code Block Fencing**: Enclosing nested markdown blocks or session briefs must use at least 4 backticks (` ````markdown ` ... ` ```` `).

---

## 2. Phase Boundaries & Execution Discipline

- **Inception & Review Airgap**: During grilling, wayfinding, specification, and evaluation reviews (`/code-review`, `/security-audit`), never edit production code or tests; conclude turns under **Recommend-and-Stop**.
- **Never Reopen Settled Plans**: Once entering `/implement`, planning and architectural specs are sealed. Implement the assigned ticket faithfully or halt with a clear blocker notice.
- **Anti-Scenario-Loss**: Delta specs (`## MODIFIED Requirements`) must remain additive—never silently omit baseline scenarios; place explicit removals under `## REMOVED Requirements` and reconcile via `agy-matt spec --reconcile`.
- **Single-Ticket & PR Airgap**: `/implement <ticket>` bounds strictly to the assigned ticket (never drain the frontier autonomously). Evaluation phases must not draft PR bodies or run `gh pr create` (reserved for `/pr`, which terminates the Main Flow).
- **Subagent Hygiene**: Prefer `Model: "inherit"` unless explicitly overridden, pass context via sparse file pointers, honor `Must Not Touch` boundaries, and report stage completion without intermediate `git commit` or premature ticket resolution when running as a subagent.
- **Failed-Reviewer Guard (`NOT_RUN != PASS`)**: Failed or timed-out review subagents (`NOT_RUN`) never count as `PASS`; never emit or accept `PASS` when any axis or reviewer status is `NOT_RUN`.
- **Assumption Lifecycle Tagging**: Tag unverified external contracts `[⚠️ UNVERIFIED]` during shaping and specs; verify empirically or downgrade to `[⏳ ACK]` with a scheduled empirical test before implementation or review clearance.

---

## 3. Code Quality & Architecture

- **Clean Comment Discipline (Ban on Fowler Smell #13)**: Never write "What-comments" that restate syntax. Reserve comments exclusively for non-obvious "Why" context: architectural invariants, RFC/spec constraints, security boundaries, or upstream workarounds.
- **Parse at Boundaries & Scoped Assertions**: Parse untrusted edge payloads through runtime schema validators (Zod, Valibot, Pydantic, Serde). Never use blind type assertions (`as TargetType`) or double-casting (`as unknown as ...`); narrow via discriminated unions or type guards (scoped DOM target assertions like `e.target as HTMLInputElement` are permitted where DOM typing lacks specificity).
- **Red-Green-Refactor at Public Seams**: Write a failing behavior test at a public architectural seam and verify it fails before writing production code. Mock only external boundaries, never internal helpers.
- **Deep Modules & Deletion Test**: Favor simple interfaces hiding substantial internal complexity over shallow wrapper sprawl. Features must be cleanly removable by deleting their module directory and 1–2 call sites with zero cascading breakage.
- **3-Tier Knowledge Hierarchy**: Synchronize canonical vocabulary in `GLOSSARY.md` (Tier 1), significant architectural forks via 3-gate ADRs in `docs/adr/` (Tier 2), and permanent behavioral contracts in `docs/specs/<domain>/spec.md` (Tier 3).
- **Pre-Review Static Typing Gate (`[TYPE-01]`)**: Before requesting review, all changes must pass static typechecking (`tsc --noEmit`, `python3 -m mypy --strict`, `cargo check`, `go vet`) with zero errors and explicit types on public seam parameters and returns.
- **Physical Seam Mutual Exclusion**: Two tickets declaring the same physical source file in `**Seam:**` must never run concurrently on the unblocked frontier.
