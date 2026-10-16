# Good and Bad Tests: A Comparative Guide

A robust test verifies **observable behavior through public interfaces (seams)**, not transient internal implementation details. 

Code can be refactored entirely; good tests should survive untouched.

---

## 1. Integration-Style Public Tests vs Implementation Tests

### The Good: Observable Behavior
Tests what callers and users care about. Uses the public interface only.

```typescript
// GOOD: Tests observable behavior through the public boundary
test("user can checkout with valid cart", async () => {
  const cart = createCart();
  cart.add(sampleProduct);

  const result = await checkout(cart, validPaymentMethod);

  expect(result.status).toBe("confirmed");
  expect(result.orderId).toBeDefined();
});
```

**Characteristics**:
- Verifies capabilities and contracts users/callers depend on.
- Uses public APIs only.
- Survives internal class/module refactoring.
- Describes **WHAT** happens, not **HOW**.
- One logical assertion block per test.

---

### The Bad: Coupling to Internal Implementation Details
Couples the test to internal classes, private methods, or execution mechanics.

```typescript
// BAD: Tests internal implementation details
test("checkout calls paymentService.process with cart total", async () => {
  const mockPayment = jest.mock(paymentService);

  await checkout(cart, paymentMethod);

  // Coupling: Asserting exact internal method calls
  expect(mockPayment.process).toHaveBeenCalledWith(cart.total);
});
```

**Red Flags**:
- Mocking internal collaborators or internal functions that you own.
- Asserting on call counts (`toHaveBeenCalledTimes(1)`) or internal call orders.
- Tests break when you rename an internal function or refactor a class, even though the feature works identically.
- Test name describes **HOW** rather than **WHAT**.

---

## 2. Interface Verification vs Database Backdoors

### The Bad: Bypassing Interface to Verify
Reaching behind the interface into raw database tables or private state to check effects.

```typescript
// BAD: Bypasses the public seam to check private persistence state
test("createUser saves to database", async () => {
  await createUser({ name: "Alice", email: "alice@example.com" });

  // Direct DB query couples test to schema implementation
  const row = await db.query("SELECT * FROM users WHERE email = ?", ["alice@example.com"]);
  expect(row).toBeDefined();
  expect(row.name).toBe("Alice");
});
```

### The Good: Verifying Through Interface
Verifies effects through public getters or query methods exposed by the module.

```typescript
// GOOD: Verifies user retrieval through the domain interface
test("createUser makes user retrievable by ID", async () => {
  const user = await createUser({ name: "Alice", email: "alice@example.com" });

  const retrieved = await getUserById(user.id);

  expect(retrieved).toMatchObject({
    name: "Alice",
    email: "alice@example.com",
  });
});
```

---

## 3. Independent Truth vs Tautological Assertions

### The Bad: Tautological Tests (Tests That Cannot Fail)
The assertion computes the expected value using the exact same formula or helper function as the code under test.

```typescript
// BAD: Expected value recomputes the implementation logic
test("calculateTotal sums line items with tax", () => {
  const items = [{ price: 10 }, { price: 5 }];
  const taxRate = 0.1;

  // Tautology: If the formula is wrong in production, it's wrong here too
  const expected = items.reduce((sum, i) => sum + i.price, 0) * (1 + taxRate);

  expect(calculateTotal(items, taxRate)).toBe(expected);
});
```

### The Good: Independent, Known-Good Values
The expected value is derived from an external specification, worked example, or known literal.

```typescript
// GOOD: Expected value is an independent, hardcoded literal
test("calculateTotal sums line items with 10% tax", () => {
  const items = [{ price: 10 }, { price: 5 }]; // Subtotal: 15
  const taxRate = 0.1;                          // Tax: 1.50 -> Total: 16.50

  expect(calculateTotal(items, taxRate)).toBe(16.5);
});
```

---

## 4. Type-Level Tests (TypeScript / Vitest)

For TypeScript libraries and complex domain models, test static type inferences alongside runtime assertions:

```typescript
import { expectTypeOf } from "vitest";
import { parseUserPayload } from "./user";

test("parseUserPayload infers strong domain types", () => {
  const user = parseUserPayload({ id: "usr_123", role: "admin" });

  // Runtime assertion
  expect(user.role).toBe("admin");

  // Type-level assertion
  expectTypeOf(user.role).toEqualTypeOf<"admin" | "member">();
  expectTypeOf(user.id).toBeString();
});
```

---

## Quick Checklist Before Approving a Test

1. [ ] Does this test touch only the public seam?
2. [ ] If I rewrite the internal helper functions from scratch, will this test still pass?
3. [ ] Are the assertions based on hardcoded, independent fixtures rather than re-computed formulas?
4. [ ] Does the test name state the user/caller capability?
5. [ ] Is the test free of mocks for internal modules?
