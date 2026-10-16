# Architecture Design Vocabulary

When scanning, discussing, or proposing codebase architecture improvements, you must use these terms **with surgical precision**. 

Imprecise vocabulary breeds vague architecture. Adhere to these exact definitions.

---

## The Core Terms

```mermaid
flowchart LR
    subgraph DeepModule["Deep Module (High Leverage)"]
        direction TB
        I["Simple, Narrow Interface<br/>(The Seam)"]
        subgraph Impl["Rich, Encapsulated Implementation"]
            A["Core Logic"]
            B["Validation"]
            C["State Management"]
            D["Error Recovery"]
        end
        I --> Impl
    end
```

### 1. Module
A cohesive unit of code with a distinct **interface** and an **implementation**.
- **Use**: "Order intake module", "Authentication module".
- **Forbidden Substitutes**: Do not substitute *component*, *service*, *layer*, or *unit*.

### 2. Interface
The public surface a module exposes to callers (functions, methods, types, events).
- **The Golden Rule**: The interface is the **test surface**.
- **Forbidden Substitutes**: Do not substitute *API* or *signature*.

### 3. Depth (Deep vs Shallow)
The ratio between the functionality provided by a module's implementation and the complexity of its interface.
- **Deep Module**: An interface that is simple relative to the power and complexity hidden behind it (e.g. Unix file I/O: `open`, `read`, `write`, `close`). High leverage, easy to test, resilient to refactoring.
- **Shallow Module**: An interface nearly as complex as its implementation. Modules that merely forward calls or apply one-line transformations without hiding complexity.
- **Phrasing**: "The billing client is shallow: 8 methods for 8 raw REST calls."

### 4. Seam
The agreed public boundary where tests observe and verify behavior without reaching inside.
- **Rule**: Tests live strictly at seams.
- **Forbidden Substitutes**: Do not substitute *boundary* or *perimeter*.

### 5. Adapter
A specialized translation module bridging a seam to an external dependency.
- **The Adapter Test**: *"One adapter = hypothetical seam; two adapters = real seam."*
  - Example: A Payment adapter with a Stripe implementation for production and an In-Memory implementation for tests proves a real, verified seam.

### 6. Leverage
The amount of capability a caller gains relative to the cognitive burden of using the interface.
- A high-leverage module takes simple inputs and handles validation, concurrency, caching, and recovery internally.
- Phrasing: *"Consolidating these wrappers gives high leverage: callers invoke one method instead of orchestrating three."*

### 7. Locality
Keeping code that changes together physically colocated within the same module.
- Anti-locality occurs when logic is split across artificial layers (controller, validator, handler, mapper, repo), forcing developers to touch 5 files for a single field change.
- Phrasing: *"Improves locality: all invoice state transitions live in one file."*

---

## The Deletion Test

The primary heuristic for identifying a shallow module:

> **"If we delete this intermediate layer, does complexity concentrate into a cohesive, testable module, or does it merely disperse into chaos?"**

- **If complexity concentrates**: The module was shallow overhead. Delete it and absorb its logic into the deepened module.
- **If complexity disperses**: The module was providing genuine abstraction and separation. Keep it.

---

## Banned Phrasing vs Approved Phrasing

| Banned Phrasing | Approved Phrasing | Rationale |
| :--- | :--- | :--- |
| *"Makes the code cleaner and easier to maintain."* | *"Increases locality: bugs concentrate in one module rather than across 4 wrappers."* | Concrete architectural mechanism, not subjective aesthetic. |
| *"Refactor this service into smaller components."* | *"Deepen this module: narrow the interface and absorb helper wrappers."* | Prevents shallow fragmentation. |
| *"Add a boundary around the API."* | *"Establish a seam with two adapters (production and test)."* | Actionable testing contract. |
