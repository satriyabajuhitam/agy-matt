---
trigger: glob
globs: "**/*.ts, **/*.tsx, **/*.mts, **/*.cts"
description: "Total TypeScript rigor: zero any, native inference, ban on blind assertions, boundary schema parsing, and compiler-driven verification."
---

# TypeScript Rigor & Type-Driven Standards

## 1. Zero Tolerance on `any`

- **Absolute Prohibition**: Never introduce `any`—as a parameter type, return type, variable annotation, generic argument, or type assertion (`as any`).
- **Alternatives**:
  - Use `unknown` with runtime narrowing, type predicates (`value is Foo`), or assertion guards when input shapes vary.
  - Use constrained generics (`<T extends Record<string, unknown>>`) for polymorphic helpers.
  - Wrap untyped third-party libraries behind a typed adapter or local `.d.ts` declaration instead of leaking `any`.

## 2. Inference Over Annotation Clutter

- Let TypeScript infer local variables, loop iterators, object literals, and unambiguous return types.
- Annotate explicitly at public module interfaces, exported function boundaries, ambiguous generic calls, and complex state initialization (`useState<User | null>(null)`).

## 3. Strict Ban on Blind Type Assertions

- Never silence the compiler with `as TargetType`, double-casting (`as unknown as TargetType`), `@ts-ignore`, or `@ts-nocheck`.
- Narrow discriminated unions via `switch (event.type)` or validate runtime shapes at boundaries.
- **Permitted Exception**: Scoped DOM event target assertions (e.g., `e.target as HTMLInputElement`, `as HTMLSelectElement`, `as HTMLFormElement`) where standard DOM event typing lacks target specificity.

## 4. Parse at Boundaries, Don't Validate

- Parse all external untrusted inputs (HTTP payloads, env vars, files, DB rows) through runtime schema validators (Zod, Valibot).
- Derive static types directly from schemas (`type User = z.infer<typeof UserSchema>`) so runtime validation and static types never drift.

## 5. The Compiler as Pair Programmer

- Treat `tsc --noEmit` exiting `0` across the project as non-negotiable proof of type safety.
