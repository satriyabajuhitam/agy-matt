---
name: codemod
description: >-
  Execute targeted TypeScript Abstract Syntax Tree (AST) transformations across the codebase in <2 seconds,
  protected by a deterministic 3-step auto-rollback gate (clean git status check, AST transform, and automatic git rollback on compiler errors).
  Use when executing targeted TypeScript AST migrations or transformations with auto-rollback safety.
---

# Codemod: Deterministic AST Transformations (Antigravity Edition)

Execute targeted TypeScript Abstract Syntax Tree (AST) transformations across a repository in $<2$ seconds, completely bypassing LLM token consumption and hallucination risks during wide codebase refactoring.

> **The Core Invariant: The 3-Step Auto-Rollback Gate**
> Any batch code modification MUST be protected by deterministic pre-checks and automated rollbacks:
> 1. Working tree must be pristine (`git status --porcelain`).
> 2. Transform executes mechanically via AST parsing.
> 3. If `tsc --noEmit` fails or if `--dry-run` is active, the workspace immediately reverts via `git checkout -- .`, ensuring zero partially broken states.

---

## Why Codemods? Eliminating the Caller Migration Token Trap

When performing wide architectural refactoring—such as the "Migrate" phase of the Expand-Contract Pattern ([`skills/to-tickets/`](../to-tickets/SKILL.md)) or updating callers after deep module refactoring ([`skills/improve-codebase-architecture/`](../improve-codebase-architecture/SKILL.md))—updating dozens of call sites across a repository manually or via sequential LLM file edits triggers the **Caller Migration Token Trap**:
- 50 files $\times$ ~3,000 tokens per file edit = 150k+ tokens consumed.
- Conversation context overflows the model's high-precision "smart zone".
- LLMs risk introducing subtle syntax hallucinations or missing imports.
- Sequential chat round-trips take 20–40 minutes.

With `/codemod`, an agent or developer authors a concise 20-line AST transformer script once. The CLI runner applies it across hundreds of files in $<2$ seconds with mechanical precision, zero token cost, and guaranteed compiler verification.

---

## The 3-Step Auto-Rollback Gate Protocol

```mermaid
flowchart TD
    START["Invocation: ./scripts/codemod.sh --script <path>"] --> S1["Step 1: Pre-Flight Check<br/>git status --porcelain"]
    S1 -->|Dirty working tree| S1_REJECT["Exit 1 (Reject)<br/>Prompt user to stash or commit"]
    S1 -->|Clean working tree| S2["Step 2: AST Transform Execution<br/>npx tsx <script> --target <glob>"]
    S2 -->|Execution error| S2_ROLLBACK["Auto-Rollback (git checkout -- .)<br/>Exit script error code"]
    S2 -->|Success| S3_DECIDE{"Dry Run Active?<br/>(--dry-run)"}
    S3_DECIDE -->|Yes| S3_DRY["Print git diff --stat<br/>Auto-Rollback (git checkout -- .)<br/>Exit 0"]
    S3_DECIDE -->|No| S3_COMPILER["Step 3: Verification Gate<br/>tsc --noEmit"]
    S3_COMPILER -->|Compilation failed| S3_ROLLBACK["[AUTO-ROLLBACK] Error Detected<br/>git checkout -- . && git clean -fd<br/>Exit 1"]
    S3_COMPILER -->|0 Errors (Green)| SUCCESS["[SUCCESS] Changes Committed / Staged<br/>0 TypeScript Errors"]
```

### Step 1: Pre-Flight Clean Git Status Check
Before touching any file on disk, `scripts/codemod.sh` inspects `git status --porcelain`. If any uncommitted or untracked changes exist, execution halts immediately:
```bash
Error: Working tree contains uncommitted changes. Stash or commit before running codemod.
```
This invariant guarantees that if an AST script produces invalid code, the runner can safely execute `git checkout -- .` without destroying unrelated in-flight work.

### Step 2: Deterministic AST Execution
The transformer script parses code into an AST and applies structured tree mutations. Codemods can be authored using either:
- **`ts-morph`** ([`templates/codemod/ts-morph-transformer.ts`](../../templates/codemod/ts-morph-transformer.ts)): High-level API for intuitive symbol renaming, import updates, and interface refactoring.
- **Native TypeScript Compiler API** ([`templates/codemod/native-ts-transformer.ts`](../../templates/codemod/native-ts-transformer.ts)): Zero third-party dependencies; uses built-in `typescript` compiler AST visitors (`ts.transform`, `ts.visitEachChild`).

### Step 3: Verification & Auto-Rollback Gate
Following transformation:
- If `--dry-run` was supplied: outputs `git diff --stat` to preview touched files, then immediately runs `git checkout -- .` to restore the working tree to a pristine state.
- In standard mode: runs `tsc --noEmit` (or custom `--compiler-check <cmd>`). If the compiler detects errors:
  ```text
  [AUTO-ROLLBACK] TypeScript compiler verification failed!
  [AUTO-ROLLBACK] Reverting all file modifications across working tree...
  ```
  The working tree is completely restored. No half-broken state is left behind.

---

## CLI Runner Reference (`scripts/codemod.sh`)

```bash
# Preview changes without modifying files (Dry Run)
./scripts/codemod.sh --script ./scripts/codemods/rename-legacy-id.ts --dry-run

# Execute codemod across specific subfolder
./scripts/codemod.sh --script ./scripts/codemods/rename-legacy-id.ts --target "src/modules/**/*.ts"

# Execute codemod with verbose progress diagnostics
./scripts/codemod.sh --script ./scripts/codemods/rename-legacy-id.ts --verbose

# Execute codemod with custom compiler verification command
./scripts/codemod.sh --script ./scripts/codemods/rename-legacy-id.ts --compiler-check "pnpm run typecheck"
```

### Supported CLI Flags

| Flag | Argument | Description |
| :--- | :--- | :--- |
| `-s, --script` | `<path>` | **Required**. Path to the AST transformer script (`.ts` or `.js`). |
| `-t, --target` | `<glob>` | Target file pattern (default: `**/*.{ts,tsx}`). |
| `-d, --dry-run` | None | Execute transformation, display `git diff --stat`, and automatically roll back. |
| `-v, --verbose` | None | Display detailed diagnostic logs for each step. |
| `--compiler-check` | `<cmd>` | Override verification command (default: `npx tsc --noEmit`). |
| `--runner` | `<cmd>` | Override script runner (default: auto-detect `npx tsx` / `tsx` / `node`). |
| `-h, --help` | None | Display usage instructions and exit. |

---

## Transformer Templates

### 1. `ts-morph` High-Level Transformer
Located at [`templates/codemod/ts-morph-transformer.ts`](../../templates/codemod/ts-morph-transformer.ts). Recommended for:
- Renaming exported interfaces or type aliases across multiple packages.
- Updating method parameters and call-site arguments.
- Reorganizing module imports and exports.

### 2. Zero-Dependency Native Compiler API
Located at [`templates/codemod/native-ts-transformer.ts`](../../templates/codemod/native-ts-transformer.ts). Recommended for:
- Airgapped, offline, or CI environments without access to download `ts-morph`.
- Micro-optimizations where minimal runtime overhead is required.
- Identifier renaming and syntax node swapping.

---

## Integration with Matt Pocock Engineering Skills

1. **Expand-Contract Pattern ([`skills/to-tickets/`](../to-tickets/SKILL.md))**:
   - Ticket 01 (Expand): Introduce new interface alongside old interface.
   - Ticket 02 (Migrate): **Run `/codemod`** to update all callers in $<2$ seconds instead of manual file-by-file edits.
   - Ticket 03 (Contract): Safely delete old deprecated interface.
2. **Deep Module Refactoring ([`skills/improve-codebase-architecture/`](../improve-codebase-architecture/SKILL.md))**:
   - Deepen a module boundary.
   - Run `/codemod` to adapt external callers to the new concise interface.
3. **Master Flow Router ([`skills/ask-matt/`](../ask-matt/SKILL.md))**:
   - When faced with repetitive syntax transformations or wide migrations, `/ask-matt` directs developers directly to `/codemod`.
