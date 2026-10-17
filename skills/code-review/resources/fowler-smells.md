# Fowler Baseline Code Smells Reference

This baseline provides a standardized catalog of 12 Fowler code smells (_Refactoring_, ch.3) used during the Standards review axis.

> **Operational Precedence**:
> 1. **Repo Standards Override**: Documented project standards always take precedence. If a repository standard endorses a pattern that the baseline flags, suppress the smell.
> 2. **Judgement Calls**: Baseline smells are labeled heuristics, not dogmatic violations. Always evaluate whether the pattern genuinely harms maintainability in context.
> 3. **Skip Tool-Enforced Issues**: Skip formatting, semicolon checks, or anything already handled by ESLint, Prettier, or `tsc`.

---

## The 12 Canonical Smells

### 1. Mysterious Name
- **What it is**: A function, variable, parameter, or type whose name fails to reveal what it does, represents, or returns.
- **Remedy**: Rename to an intention-revealing name. If no clear name emerges, the abstraction itself is likely muddled.

### 2. Duplicated Code
- **What it is**: The same or near-identical logic appears in multiple hunks or files across the diff.
- **Remedy**: Extract the shared logic into a helper function or module and reference it from both locations.

### 3. Feature Envy
- **What it is**: A function or method that accesses the fields or functions of another object more than its own.
- **Remedy**: Move the function (or the envious part) onto the object whose data it consumes.

### 4. Data Clumps
- **What it is**: The same group of fields or parameters frequently appear together across function signatures.
- **Remedy**: Bundle them into a dedicated interface or branded type.

### 5. Primitive Obsession
- **What it is**: Using generic primitives (`string`, `number`) to represent rich domain concepts (e.g., `UserId`, `Email`, `Currency`).
- **Remedy**: Introduce a branded type or dedicated domain value object.

### 6. Repeated Switches
- **What it is**: The exact same `switch` or `if/else` discriminator chain on a type or tag is repeated across multiple files.
- **Remedy**: Replace with polymorphism or a centralized lookup map.

### 7. Shotgun Surgery
- **What it is**: A single conceptual change forces many small, scattered edits across disparate modules.
- **Remedy**: Reorganize the code so that logic that changes together resides in the same deep module.
- **Full-Stack Exemption**: Adding or altering a relational database column naturally touches the ORM schema, database migration, domain service, and UI form. When changes represent a cohesive vertical data slice, do not flag as Shotgun Surgery.

### 8. Divergent Change
- **What it is**: A single module or file is modified for several unrelated reasons or features.
- **Remedy**: Split the module along separate responsibilities (Single Responsibility Principle).

### 9. Speculative Generality
- **What it is**: Generic abstractions, unused parameters, or hooks added for speculative future needs that the spec did not ask for.
- **Remedy**: Delete speculative code. Inline until a concrete second use-case emerges.

### 10. Message Chains
- **What it is**: Long navigation chains like `a.b().c().d()` where the caller is coupled to intermediate structural details.
- **Remedy**: Hide the traversal behind a higher-level method on the root object (`Hide Delegate`).

### 11. Middle Man
- **What it is**: A class or helper function that does little else besides forwarding calls to another target.
- **Remedy**: Remove the middleman and call the underlying service directly.
- **Full-Stack Exemption**: Thin HTTP/RPC controllers, Next.js Route Handlers, Remix actions/loaders, and Server Action adapters that parse/validate boundary requests and delegate to application services are legitimate boundary adapters, not Middle Man smells.

### 12. Refused Bequest
- **What it is**: A subclass or interface implementer that overrides, ignores, or throws on most inherited methods.
- **Remedy**: Replace inheritance with composition.
