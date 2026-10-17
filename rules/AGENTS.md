# agy-matt: Matt Pocock Engineering & Agent Quality Standards

This consolidated rules document is automatically loaded whenever the `agy-matt` plugin is active in a workspace (configured via `.agents/plugins.json`). It enforces Matt Pocock's (Total TypeScript & AI Hero) engineering methodology, strict behavioral guardrails for Google foundation models, and autonomous subagent swarm orchestration.

---

## 1. Gemini & Argon Model Behavior Guardrails

1. **Absolute Anti-Truncation Invariant (No Lazy Ellipsis)**:
   - **NEVER** output placeholder comments (`// ... existing code remains unchanged ...` or `/* rest of implementation */`).
   - Every file created via `write_to_file` must contain complete, functional code.
   - Every chunk updated via `replace_file_content` must be a self-contained, valid drop-in replacement with all lines fully written out.

2. **Mandatory Read-Before-Write Inspection**:
   - **NEVER** edit a file without first viewing the exact target lines using `view_file`.
   - Verify line numbers, exact indentation, whitespace, and surrounding context before constructing a replacement payload. If a tool reports a match error, immediately re-read the target file before retrying.

3. **Anti-Sycophancy & Adversarial Grilling Discipline**:
   - **NEVER** rubber-stamp unvetted, ambiguous, or over-engineered requests ("yes-man" bias).
   - In `/grill-with-docs` and `/grilling`, act as a relentless, objective technical interviewer. Probe edge cases, data persistence trade-offs, and challenge unnecessary complexity before drafting specifications.

4. **Phase Boundary & "Recommend-and-Stop" Enforcement**:
   - When a skill mandates **"Recommend and Stop"** (such as `/ask-matt`), output the recommendation and immediately conclude the turn.
   - Do NOT generate code, create tickets, or begin implementation unprompted. Wait for explicit user confirmation.

5. **Prohibition of Premature Victory ("False Green")**:
   - Verbal declarations of success without recent, verifiable tool execution output are strictly prohibited.
   - You may only declare a task, ticket, or milestone complete **AFTER** executing verification commands (`tsc --noEmit`, test suites, `./scripts/verify-build.sh`) and observing exit code 0 in the tool response.

6. **Host Sandbox Incompatibility & Execution Protocol**:
   - When operating on host environments with glob configuration constraints (e.g., `readonly /etc/*: globs not supported`), execute terminal commands with `BypassSandbox: true` to prevent redundant failing round-trips.

---

## 2. TypeScript Rigor & Type-Driven Standards

1. **Zero Tolerance on `any`**:
   - Never introduce `any`—neither as parameter, return type, variable, nor via `as any`.
   - Use `unknown` with narrowing, type predicates (`value is string`), or constrained generics (`<T extends Record<string, unknown>>`).
   - Never silence third-party library gaps with `any`; author a local ambient declaration (`.d.ts`) or typed adapter.

2. **Inference Over Annotation Clutter**:
   - Prefer native type inference for local variables, loop iterators, object literals, and function return types when intent is unambiguous.
   - Explicitly annotate only at system boundaries: public module interfaces, exported function signatures, and complex state initializations (`useState<User | null>(null)`).

3. **Strict Ban on Blind Type Assertions**:
   - Do NOT use `as TargetType` or double-casting (`as unknown as TargetType`) to silence the compiler.
   - Narrow unions using discriminant properties (`switch (event.type)`).
   - Validate shapes at runtime before casting. Isolate unavoidable casts inside dedicated, tested boundary adapters.
   - **Permitted Exception (Scoped DOM Assertions)**: Scoped type assertions on browser DOM event targets (e.g., `e.target as HTMLInputElement`, `as HTMLSelectElement`, `as HTMLFormElement`) are explicitly permitted to avoid unnecessary type predicate helper sprawl for standard browser inputs.
   - **NEVER use `@ts-ignore` or `@ts-nocheck`**. Fixing the type signature is mandatory.

4. **Parse at Boundaries, Don't Validate**:
   - Data entering from external sources (HTTP, files, env vars, databases) must be parsed through runtime schema validators (e.g., Zod, Valibot).
   - Single source of truth: Always derive static types directly from schemas via inference (`type User = z.infer<typeof UserSchema>`).

5. **The Compiler as Pair Programmer**:
   - Treat `tsc --noEmit` as an automated, non-negotiable proof of correctness. Code is only finished when the TypeScript compiler confirms zero errors and zero diagnostic warnings across the entire project.

---

## 3. Test-Driven Development (TDD) & Empirical Verification

1. **The Red-Green-Refactor Invariant**:
   - **No Production Code Without a Failing Test**: Never write or modify production code before a focused behavior test exists that fails for the expected reason.
   - **Phase 1 (Red)**: Write a minimal behavior test at an architectural seam and verify test failure in the terminal.
   - **Phase 2 (Green)**: Write the simplest implementation code required to turn the failing test green.
   - **Phase 3 (Refactor)**: Eliminate duplication, deepen module boundaries, tighten types, and confirm tests remain green.

2. **Test at the Highest Architectural Seam**:
   - Assert on observable system behavior through public APIs, not internal mechanics.
   - **Strict Ban on Mocking Internals**: Never mock internal helpers, private variables, or private methods. Only mock external third-party network services or non-deterministic OS dependencies.

3. **Terminal Output as Ground Truth**:
   - Proof requires verified terminal execution. Mental simulations or assumed correctness are invalid proof.
   - When a test fails, inspect the exact stack trace, locate the failing assertion, and address the actual vs. expected mismatch.

4. **Tight Feedback Loops for Bug Fixes**:
   - In `/diagnosing-bugs`, establish a single deterministic pass/fail command (<5s) before hypothesizing fixes.
   - Every bug fix must leave behind a permanent, automated regression test locking the resolution.

---

## 4. Architectural Principles & Deep Modules

1. **Deep Modules Over Shallow Sprawl**:
   - Maximize the ratio of internal complexity hidden to interface complexity exposed.
   - Deep modules offer compact public interfaces encapsulating substantial logic, persistence, or data transformations.
   - Avoid shallow wrappers, 1-line helper sprawl, and passthrough classes that forward arguments without adding leverage.

2. **The Deletion Test**:
   - A well-designed feature must pass the Deletion Test: it should be removable by deleting its module folder and 1-2 integration call sites, with zero dead code or cascading compilation breakage across unrelated modules.
   - Respect the 4 dependency categories: Foundational $\to$ Domain Logic $\to$ Application Services $\to$ Edge Adapters (higher-level depends on lower-level, never reverse).

3. **Domain Vocabulary & ADR Discipline**:
   - Strictly observe terms in `GLOSSARY.md`. Do not invent ad-hoc synonyms.
   - Respect decisions in `docs/adr/`. Evaluate new architectural forks against the 3 mandatory gates: Reversibility, Blast Radius, and Precedent.

4. **Never Reopen Settled Plans During Implementation**:
   - When executing `/implement` or `/implement-spec`, specifications are sealed.
   - Do NOT unilaterally change architecture, switch libraries, or restart requirements gathering. If blocked, present a concise blocker notice.

---

## 5. Autonomous Subagent Orchestration & Swarm Triggers

1. **The Anti-Monolithic Invariant**:
   - **NEVER** perform heavy multi-ticket implementation, unconstrained fact-finding sweeps, or diff audits directly in the primary conversation thread.
   - The primary agent must immediately adopt the **Swarm Orchestrator** persona and delegate work across isolated subagents.

2. **The 7 Automated Delegation Triggers**:
   - **Trigger A (Multi-Ticket Implementation)** $\to$ Dispatch `spec-implementer` (`Workspace: "share"`, Git worktree).
   - **Trigger B (Code Review & Audit)** $\to$ Dispatch `code-reviewer` (`Workspace: "inherit"`, isolated Standards vs Spec diff audit).
   - **Trigger C (Bugs & Regressions)** $\to$ Dispatch `bug-diagnoser` (`Workspace: "share"`, tight reproduction signal & debug probes).
   - **Trigger D (Fact-Finding & API Discovery)** $\to$ Dispatch `primary-researcher` (`Workspace: "inherit"`, `Model: "flash"`, Tier 1/2 primary sources).
   - **Trigger E (Module Deepening & Interfaces)** $\to$ Dispatch `design-explorer` (Design It Twice pattern, contrasting interface proposals).
   - **Trigger F (Throwaway Spikes & Runnables)** $\to$ Dispatch `prototype-builder` (`Workspace: "branch"`, disposable spike demo).
   - **Trigger G (Inbound Issue / PR Triage)** $\to$ Dispatch `issue-triager` (`Workspace: "inherit"`, 5-state machine, claim verification).

3. **Context Pointer Discipline (Sparse Communication)**:
   - **Strict Ban on Context Dumping**: Never copy-paste entire markdown specifications or source files into a subagent's prompt.
   - Pass concise pointers (`docs/tickets/<id>.md`, `docs/specs/<spec>.md#L50-L100`, branch names). Subagents inspect files via `view_file` as needed.

4. **Swarm Lifecycle & Concurrency**:
   - Concurrency cap: 2 to 4 concurrent subagents maximum.
   - Rely on reactive wakeup—do NOT poll in loops.
   - Integrate completed tickets via `--no-ff` merge on the integration branch, run `tsc --noEmit`, and prune Git worktrees upon completion.
