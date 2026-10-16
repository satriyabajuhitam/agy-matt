---
name: codebase-design
description: >-
  Shared architectural vocabulary and methodology for designing deep modules. Use when designing
  or improving module interfaces, identifying deepening opportunities, placing seams, and maximizing testability.
---

# Codebase Design (Antigravity Edition)

An architectural discipline and canonical vocabulary for designing **deep modules**: high-leverage behavior encapsulated behind a compact, intuitive interface, positioned at a clean seam, and testable directly through that interface.

Use this methodology whenever code is being designed from scratch, refactored, or reviewed. The ultimate objectives are **leverage for callers**, **locality for maintainers**, and **unambiguous testability for everyone**.

---

## Canonical Glossary

Use these terms with strict precision. **Never substitute generic synonyms** ("component", "service", "API", or "boundary"). Consistent language across agents, tickets, and human developers is mandatory.

| Canonical Term | Definition & Contract | Banned Synonyms |
| :--- | :--- | :--- |
| **`Module`** | Any cohesive software entity that possesses an interface and an implementation. Intentionally scale-agnostic: a pure function, class, package, or tier-spanning slice. | *unit, component, service* |
| **`Interface`** | Everything a caller must know to use the module correctly: type signatures, invariants, ordering constraints, error modes, configuration requirements, and performance characteristics. | *API, signature* |
| **`Implementation`** | The body of code hidden inside the module that fulfills its interface contract. Distinct from *adapter*. | *body, internal class* |
| **`Depth`** | Leverage at the interface. The volume of behavior and capability a caller or test can exercise per unit of interface complexity they must learn. | *lines of code, size* |
| **`Seam`** *(Michael Feathers)* | A location where you can alter program behavior without editing source code at that location; the exact architectural place where a module's interface lives. | *boundary* |
| **`Adapter`** | A concrete entity that satisfies an interface at a seam. Describes an architectural *role* (what slot it fills), not its substance. | *wrapper, plugin* |
| **`Leverage`** | The benefit callers receive from depth: more capability per unit of interface learned. One deep implementation pays dividends across N call sites and M tests. | *power, abstraction* |
| **`Locality`** | The benefit maintainers receive from depth: bug fixes, invariants, performance optimizations, and domain rules concentrate in one place rather than dispersing across callers. | *clean code, DRY* |

---

## Deep vs Shallow Modules

### Deep Module (Target State)
A small, compact interface shielding a powerful, comprehensive implementation. Callers learn very little to accomplish a great deal.

```text
┌──────────────────────────────────────┐
│       Small, Compact Interface       │  ← Few entry points, simple parameters
├──────────────────────────────────────┤
│                                      │
│                                      │
│        Deep Implementation           │  ← Complex state, validation, retry,
│                                      │    and algorithmic logic encapsulated
│                                      │
└──────────────────────────────────────┘
```

### Shallow Module (Anti-Pattern to Avoid)
A large, sprawling interface covering a trivial, pass-through implementation. The interface imposes substantial cognitive burden without providing meaningful leverage.

```text
┌────────────────────────────────────────────────────────┐
│               Large, Sprawling Interface               │  ← Many methods, complex options
├────────────────────────────────────────────────────────┤
│  Thin Implementation (Pass-Through / Trivial Wrapper)  │  ← Barely earns its keep
└────────────────────────────────────────────────────────┘
```

### The Deepening Heuristic Questions
When drafting or reviewing an interface, interrogate it across three dimensions:
1. *Can I reduce the number of exposed methods or entry points?*
2. *Can I simplify the parameter contracts (e.g. sensible defaults, self-contained domain types)?*
3. *Can I push more coordination, error handling, and complexity inside the module?*

---

## Core Invariants

### 1. Depth is a Property of the Interface, Not the Code Volume
A deep module can be internally composed of small, modular private units; those units simply remain private. A module can have **internal seams** (used by its internal implementation) separate from its **external seam** (presented to callers and consumers).

### 2. The Deletion Test
Apply the **deletion test** to every candidate module:
> *"If we imagine deleting this module, does complexity vanish, or does it reappear scattered across N call sites?"*
- If complexity vanishes, the module was an unnecessary shallow pass-through: delete or inline it.
- If complexity disperses into chaos across callers, the module was earning its keep: deepen it further.

### 3. The Interface is the Test Surface
Callers and automated tests cross the **exact same seam**. If a test feels forced to peek past the public interface into private internals or mock internal helper functions, the module's interface is the wrong shape.

### 4. The Two-Adapter Law
> **"One adapter means a hypothetical seam. Two adapters means a real one."**
Never introduce a port interface unless at least two distinct adapters exist or are immediately necessary (typically production execution + deterministic in-memory testing).

---

## Designing for Testability

High-leverage interfaces make automated testing natural and frictionless:

### 1. Accept Dependencies, Never Instantiate Them
```typescript
// HIGH TESTABILITY: Accepts dependencies at its seam
export function createOrderProcessor(orders: OrderRepository, payments: PaymentPort) { ... }

// LOW TESTABILITY: Hardcodes dependency instantiation
export function processOrder(order: Order) {
  const payments = new StripeClient(process.env.STRIPE_KEY!);
}
```

### 2. Return Results, Avoid Hidden Side Effects
```typescript
// HIGH TESTABILITY: Pure return value, easily asserted
export function calculatePricingTier(cart: Cart): PricingResult { ... }

// LOW TESTABILITY: Mutates external mutable objects in place
export function applyPricing(cart: Cart): void {
  cart.total = cart.items.reduce(...) - cart.discount;
}
```

### 3. Small Surface Area
Fewer entry points require fewer test suites. Simpler parameters require less synthetic test fixture setup.

---

## High-Level Execution Workflow

```mermaid
flowchart TD
    INVOKE["Module Design / Deepening Triggered"] --> AUDIT["Evaluate Depth & Seam Placement<br/>(Apply Deletion Test & Check Two-Adapter Law)"]
    AUDIT --> DEP["Classify Dependency Categories<br/>(In-process | Local-substitutable | Remote-owned | True external)"]
    DEP --> TWICE["Design It Twice Exploration<br/>(Spawn parallel subagents with contrasting design briefs)"]
    TWICE --> COMPARE["Contrast Candidates on Depth & Locality<br/>(Evaluate trade-offs & formulate opinionated recommendation)"]
    COMPARE --> GATE["Interactive Decision Gate via ask_question<br/>(Maintainer approves winning or hybrid interface)"]
    GATE --> SEAM["Verify Seam Testability<br/>(Ensure interface is the test surface for /tdd and /implement)"]
```

---

## Going Deeper
- [DEEPENING.md](references/DEEPENING.md): Detailed breakdown of the 4 dependency categories, seam discipline, and the replace-don't-layer testing strategy.
- [DESIGN-IT-TWICE.md](references/DESIGN-IT-TWICE.md): Complete instructions for running parallel subagent swarms to explore contrasting interface variants.
