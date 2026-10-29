# Code Quality & Architectural Invariants

Universal engineering standards and architectural invariants across all codebases.

---

## 1. Clean Comment Discipline (Ban on Fowler Smell #13)

- **Strict Ban on Obvious Comments**: Never write "What-comments" repeating syntax or narrating code (Fowler Smell #13: Obvious Comments). Comments repeating syntax clutter diffs and rot.
- **The Why-Comment Invariant**: Reserve comments exclusively for non-obvious context: architectural invariants, RFC requirements, or upstream bug workarounds.

```typescript
// ❌ Redundant "What-comment" (syntax repetition / AI noise)
if (!user.isAuthenticated) return new Response(null, { status: 401 });

// ✅ Clean "Why-comment" (RFC requirement / non-obvious constraint)
// Workers drop Authorization on redirects (RFC 7235).
if (!user.isAuthenticated) return handleAuthRedirect(request);
```

---

## 2. Parse at Boundaries & Scoped Assertions

- **Boundary Invariant**: Parse untrusted edge data through runtime schema validators (Zod, Valibot, Pydantic). Derive static types from schemas.
- **Blind Assertion Ban**: Never use `as TargetType` or double-casting. Narrow via discriminated unions or runtime guards.
- **Scoped DOM Assertions Exemption**: Scoped assertions on DOM event targets (e.g., `e.target as HTMLInputElement`, `as HTMLSelectElement`, `as HTMLFormElement`) are authorized where DOM event typing lacks target elements.

---

## 3. Red-Green-Refactor & Terminal Ground Truth

- **RGR at Public Seams**: Write a minimal failing behavior test exercising public seams before code implementation. Ban mocking internal helpers; only mock external network or non-deterministic OS boundaries.
- **Terminal Output as Truth**: Code correctness is proven strictly by actual terminal exit code 0 (`tsc --noEmit`, test suites). Mental simulation is forbidden.

---

## 4. Deep Modules, Deletion Test & 3-Tier Knowledge

- **Deep Modules**: Simple interfaces hiding substantial internal complexity. Avoid shallow wrappers.
- **Deletion Test**: A feature must be cleanly removable by deleting its dedicated module directory and 1-2 call sites with zero cascading breakage.
- **3-Tier Knowledge Hierarchy**: Tier 1 `GLOSSARY.md` (ubiquitous vocabulary), Tier 2 `docs/adr/` (decision records), Tier 3 `docs/specs/<domain>/spec.md` (living specifications).

---

## 5. Pre-Review Static Typing & Public Seam Integrity ([TYPE-01])

- **Static Type Verification Mandate**: Before calling `/code-review` or requesting review, all staged changes MUST pass static type verification (`python3 -m mypy src/` for Python, `tsc --noEmit` for TypeScript). Zero compiler or typechecker errors allowed.
- **Unchecked Any & Missing Types Ban**: Public function parameters and return types at architectural seams must be explicitly typed. Unchecked `Any` casts, missing parameter annotations, or missing return types on public seams are strictly prohibited.
