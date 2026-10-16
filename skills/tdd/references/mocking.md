# When to Mock: Guidelines & Boundary Design

Mocking is a powerful technique when applied correctly, and a source of extreme test brittleness when misapplied.

The cardinal rule: **Mock at system boundaries only.**

---

## 1. System Boundaries vs Internal Boundaries

### Mock at System Boundaries:
System boundaries are points where your application interfaces with external, non-deterministic, or out-of-process resources:
- **External Network APIs** (Stripe, GitHub API, SendGrid, Auth0).
- **External Clock / Time** (mocking `Date.now()`, timers, or timeouts for deterministic execution).
- **System Randomness** (crypto UUID generators or random number engines).
- **Physical Hardware / Out-of-Process Services** (printers, third-party message queues).

### Never Mock Internal Code:
Never mock:
- Your own classes, services, or repository modules.
- Helper functions or internal utilities you control.
- Internal collaborators within the same bounded context.
- Database queries if an in-memory or lightweight containerized test database is feasible.

> [!WARNING]
> If a test requires mocking an internal module that you wrote in the same codebase, that is an immediate signal of **tight coupling** or **an incorrect testing seam**. Refactor the seam instead of adding a mock.

---

## 2. Designing for Mockability

### Pattern 1: Dependency Injection (DI)
Pass external clients and dependencies into functions or constructors rather than instantiating them inline.

#### Bad: Hardcoded Instantiation
```typescript
// HARD TO TEST: Instantiates third-party client internally
export async function chargeCustomer(orderId: string, amount: number) {
  const stripe = new Stripe(process.env.STRIPE_SECRET_KEY!);
  return stripe.charges.create({ amount, currency: "usd" });
}
```

#### Good: Injected Client Boundary
```typescript
// EASY TO TEST: Injected interface boundary
export interface PaymentGateway {
  charge(amount: number, currency: string): Promise<{ id: string; status: "succeeded" | "failed" }>;
}

export async function chargeCustomer(
  orderId: string,
  amount: number,
  gateway: PaymentGateway
) {
  return gateway.charge(amount, "usd");
}
```

---

### Pattern 2: SDK-Style Interfaces vs Generic Fetchers
Create specific, typed methods for each external operation rather than relying on generic HTTP fetchers with dynamic routing.

#### Bad: Generic Fetcher
```typescript
// BAD: Mocking requires conditional URL inspection inside the mock
interface HttpClient {
  fetch(url: string, options?: RequestInit): Promise<Response>;
}
```

#### Good: Explicit Operation Interface
```typescript
// GOOD: Each operation has an explicit contract and isolated mock response
export interface UserDirectoryClient {
  getUser(id: string): Promise<UserProfile>;
  listOrganizationMembers(orgId: string): Promise<UserProfile[]>;
}
```

**Benefits of SDK-style interfaces**:
- Each test mock returns a deterministic, typed payload.
- No conditional URL routing logic inside test setup.
- TypeScript compiler immediately catches signature changes.

---

## 3. In-Memory Fakes vs Spy Mocks

Where possible, prefer lightweight **In-Memory Fakes** over complex mock verification (`jest.fn()` / `vi.fn()`):

```typescript
// In-Memory Fake for testing
export class InMemoryUserRepository implements UserRepository {
  private users = new Map<string, User>();

  async save(user: User): Promise<void> {
    this.users.set(user.id, user);
  }

  async findById(id: string): Promise<User | null> {
    return this.users.get(id) ?? null;
  }
}
```

**Why Fakes are Superior**:
- Fakes adhere to the exact same TypeScript interface as the production adapter.
- Tests exercise realistic retrieval behavior without assertions on private spy call counts.
- Reusable across dozens of test suites without repeating mock boilerplate.
