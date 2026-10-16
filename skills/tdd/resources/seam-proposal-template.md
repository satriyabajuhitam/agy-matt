# Seam Proposal Template

Before writing any test or implementing behavior, propose the public testing boundaries using this contract. Agreeing on seams up front ensures tests focus on critical paths rather than internal mechanics.

---

## 1. Ticket & Context Summary
- **Ticket / Feature**: `[Ticket Title / Identifier]`
- **Spec / Acceptance Criteria**: `[Link to Spec or Story]`
- **Relevant Domain Terms (`GLOSSARY.md`)**: `[Term 1, Term 2]`

---

## 2. Testing Seams Table

| Seam Identifier | Public Interface Boundary | What it Catches (Guarantees) | What it Misses (Deliberately Delegated) | Mocking / Double Strategy | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`Seam-1: <Name>`** | `Module.functionSignature(args): ReturnType` | Core domain validation, state transformation, success response. | Network latency, actual database driver query timing. | In-memory repository fake. | `[Proposed / Confirmed]` |
| **`Seam-2: <Name>`** | `HTTP Controller Route POST /api/v1/...` | Request payload schema parsing, status code mapping, auth rejection. | Downstream third-party webhook delivery. | Injected mock third-party payment gateway client. | `[Proposed / Confirmed]` |

---

## 3. Seam Review Questions

1. **Is the interface sufficiently deep?**
   - Does this seam hide internal complexity behind a clean, simple public contract?
2. **Are all expected values independent?**
   - Are the test assertions using known literals, specification constants, or verified fixtures (no tautologies)?
3. **Are mocks isolated to system boundaries?**
   - Does any proposed test mock internal modules or classes? *(If yes, reject the proposal and shift the seam outward).*
