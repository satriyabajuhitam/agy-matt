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
