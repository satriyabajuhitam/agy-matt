# Code Quality & Architectural Invariants

Engineering standards and architectural invariants across all codebases.

---

## 1. Clean Comment Discipline (Ban on Fowler Smell #13)

- **Strict Ban on Obvious Comments**: Never write "What-comments" repeating syntax (Fowler Smell #13: Obvious Comments).
- **The Why-Comment Invariant**: Reserve comments exclusively for non-obvious context: architectural invariants, RFCs, or bug workarounds.

---

## 2. Parse at Boundaries & Scoped Assertions

- **Boundary Invariant**: Parse untrusted edge data through runtime schema validators (Zod, Valibot, Pydantic).
- **Blind Assertion Ban**: Never use `as TargetType` or double-casting. Narrow via discriminated unions or runtime guards.
- **Scoped DOM Assertions Exemption**: Scoped assertions on DOM event targets (e.g., `e.target as HTMLInputElement`, `as HTMLSelectElement`, `as HTMLFormElement`) are authorized where DOM event typing lacks target elements.

---

## 3. Red-Green-Refactor & Terminal Ground Truth

- **RGR at Public Seams**: Write minimal failing behavior tests exercising public seams before implementation. Mock only external boundaries.
- **Terminal Output as Truth**: Code correctness is proven strictly by actual terminal exit code 0 (`tsc --noEmit`, test suites). Mental simulation is forbidden.

---

## 4. Deep Modules, Deletion Test & 3-Tier Knowledge

- **Deep Modules**: Simple interfaces hiding substantial internal complexity. Avoid shallow wrappers.
- **Deletion Test**: A feature must be cleanly removable by deleting its dedicated module directory and 1-2 call sites with zero cascading breakage.
- **3-Tier Knowledge Hierarchy**: Tier 1 `GLOSSARY.md` (ubiquitous vocabulary), Tier 2 `docs/adr/` (decision records), Tier 3 `docs/specs/<domain>/spec.md` (living specifications).

---

## 5. Pre-Review Static Typing & Public Seam Integrity ([TYPE-01])

- **Static Type Verification Mandate**: Before calling `/code-review` or requesting review, all staged changes MUST pass static type verification (`python3 -m mypy src/`, `tsc --noEmit`). Zero compiler or typechecker errors allowed.
- **Unchecked Any & Missing Types Ban ([ERR-POLY-RULE-03])**: Public function parameters and return types at architectural seams must be explicitly typed across TypeScript, Python, Go, and Rust. Unchecked `Any` casts, missing parameter annotations, or missing return types on public seams are strictly prohibited.

---

## 6. Multiline Anchor Invariant for Ticket Status Parsers ([ANCHOR-RULE-01])

- **Strict Start-of-Line Anchor Mandate**: All regex patterns matching ticket frontmatter or markdown metadata statuses (e.g., `Status: resolved`, `**Status:** in-progress`) across watcher engines, reconciliation parsers, and linters MUST enforce multiline start-of-line anchors `(?im)^\s*(?:\*\*Status:\*\*|Status:)\s*`.
- **Prose Match Trap Ban**: Unanchored pattern searches (e.g., `(?i)(?:Status:)\s*resolved\b`) that risk matching inline markdown prose, template instructions, or ticket commentary are strictly prohibited.
