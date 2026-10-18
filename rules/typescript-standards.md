# TypeScript Rigor & Type-Driven Standards

These standards enforce Matt Pocock's (Total TypeScript) core engineering philosophy across all codebases managed by the `agy-matt` plugin.

---

## 1. Zero Tolerance on `any`

- **Absolute Prohibition**: Never introduce `any` into a codebase—neither as a parameter type, return type, variable annotation, nor via type assertions (`as any`).
- **The Correct Alternatives**:
  - If the type is genuinely unknown, use `unknown` accompanied by strict type narrowing, type predicates (`value is string`), or runtime assertion guards.
  - If a function operates across varying data shapes, use constrained generics (`<T extends Record<string, unknown>>`) rather than `any`.
  - Never silence third-party library gaps with `any`; author a local ambient declaration (`.d.ts`) or wrap the library behind a typed adapter.

---

## 2. Inference Over Annotation Clutter

- **Let TypeScript Work**: Prefer native type inference for local variables, loop iterators, object literals, and function return types when the intent is unambiguous.
- **Where Annotations Belong**:
  - Public module interfaces and exported function signatures (document the boundary contract).
  - Explicit generic arguments when the compiler cannot infer intent.
  - Complex state initialization (e.g., empty arrays or polymorphic reducers: `useState<User | null>(null)`).
- **Anti-Pattern**:
  ```typescript
  // ❌ Cluttered, redundant annotation
  const count: number = 42;
  const user: User = getUser();
  
  // ✅ Clean, idiomatic inference
  const count = 42;
  const user = getUser();
  ```

---

## 3. Strict Ban on Blind Type Assertions

- **No Compiler Silencing**: Do not use `as TargetType` or double-casting (`as unknown as TargetType`) to force the compiler to agree with assumptions.
- **The Remedy**:
  - Narrow unions using discriminant properties (`switch (event.type)`).
  - Validate shapes at runtime before casting.
  - If a cast seems unavoidable, isolate it within a single dedicated, well-tested boundary adapter or custom type predicate function.
- **Permitted Exception (Scoped DOM Assertions)**: Scoped type assertions on browser DOM event targets (e.g., `e.target as HTMLInputElement`, `as HTMLSelectElement`, `as HTMLFormElement`) are explicitly permitted where standard DOM event typing lacks specific target elements and runtime narrowing produces unnecessary abstraction sprawl.
- **Never Use `@ts-ignore` / `@ts-nocheck`**: Fixing the type signature is mandatory. Suppressing the compiler is considered broken code.

---

## 4. Parse at Boundaries, Don't Validate

- **The Boundary Invariant**: Data entering the system from external untrusted sources (HTTP requests, files, environment variables, user input, database rows) must be parsed through a runtime schema validator (e.g., Zod, Valibot).
- **Single Source of Truth**: Always derive static TypeScript types directly from schemas via inference (`type User = z.infer<typeof UserSchema>`), guaranteeing that runtime validation and static types never drift out of sync.

---

## 5. The Compiler as Pair Programmer

- Treat `tsc --noEmit` as an automated, non-negotiable proof of correctness.
- Code is not finished when it "looks right in the editor"—it is only finished when the TypeScript compiler confirms zero errors and zero diagnostic warnings across the entire project.

---

## 6. Clean Comment Discipline & Ban on Obvious Comments

- **The Anti-Pattern (Fowler Smell #13: Obvious Comments)**: AI models and developers under completion bias frequently litter code with redundant "What-comments" that merely restate what the syntax already makes obvious (e.g., `// return user`, `// iterate over items`, `// check if valid`). These syntax-repeating comments clutter diffs, waste token context, and quickly rot as code evolves.
- **The Strict Ban**:
  - **NEVER** write "What-comments" that merely repeat syntax or narrate executable code. If the code is readable, the comment is pure noise.
  - Comments are strictly prohibited from repeating function names, variable assignments, loops, simple conditionals, or standard API calls.
- **Where Comments Belong (The "Why-Comment" Invariant)**:
  - Reserve comments exclusively for non-obvious context, rationale, and external constraints that the code cannot express on its own:
    1. *Architectural Invariants & Non-Obvious Trade-offs*: Why a seemingly suboptimal data structure or algorithm was chosen over an intuitive alternative.
    2. *External Protocols, Specs & Standards*: RFC citations, third-party API quirks, browser-specific edge cases, or cloud provider limitations.
    3. *Security & Isolation Boundaries*: Justification for critical tenancy constraints, cryptographic operations, or sanitization steps.
    4. *Upstream Bug Mitigations & Temporary Workarounds*: Direct links to upstream issues, PRs, or compiler defect trackers explaining why normal idioms fail.
- **Anti-Pattern vs Clean Discipline**:
  ```typescript
  // ❌ Cluttered, redundant "What-comment" (syntax repetition / AI slop)
  // Check if user is authenticated
  if (!user.isAuthenticated) {
    // Return unauthorized response
    return new Response(null, { status: 401 });
  }

  // ✅ Clean, high-leverage "Why-comment" (external constraint / RFC rationale)
  // Cloudflare Workers drop Authorization headers on cross-origin redirects (RFC 7235).
  // Explicitly preserve the token in the session cookie before redirecting to auth gateway.
  if (!user.isAuthenticated) {
    return handleCrossDomainAuthRedirect(request);
  }
  ```

