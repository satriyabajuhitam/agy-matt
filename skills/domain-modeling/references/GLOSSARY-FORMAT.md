# GLOSSARY.md Format

The repository glossary is the authoritative record of ubiquitous domain language.

> **Scope Invariant**: `GLOSSARY.md` must be completely devoid of implementation details. It is strictly a glossary of business and domain concepts, not a scratch pad or architectural spec.

---

## Single-Context Template

```markdown
# {Domain / Context Name}

{1-2 sentence description explaining what this context is and why it exists.}

## Language

**Order**:
A customer's confirmed request to purchase one or more items.
_Avoid_: Purchase, transaction

**Invoice**:
A formal request for payment sent to a customer following fulfillment.
_Avoid_: Bill, receipt

**Customer**:
An individual or organization that places orders.
_Avoid_: Client, buyer, account
```

---

## Formatting Rules

1. **Be Opinionated**: When multiple synonyms exist, choose the canonical term and list the rejected alternatives under `_Avoid_`.
2. **Concise Definitions**: Limit definitions to 1-2 tight sentences defining what the concept **is**, not how it is implemented in code.
3. **Domain-Specific Terms Only**: Do not include generic software engineering terms (e.g., `Timeout`, `Handler`, `Middleware`).
4. **Group by Subheadings**: When the vocabulary grows beyond 10-15 terms, group them under natural conceptual headings.

---

## Multi-Context Repositories (`GLOSSARY-MAP.md`)

In multi-context or monorepo setups, place a `GLOSSARY-MAP.md` at the repository root linking each bounded context's local glossary:

```markdown
# Glossary Map

## Contexts

- [Ordering](./src/ordering/GLOSSARY.md): Receives and processes customer orders.
- [Billing](./src/billing/GLOSSARY.md): Generates invoices and tracks payments.
- [Fulfillment](./src/fulfillment/GLOSSARY.md): Coordinates warehouse picking, packing, and dispatch.

## Inter-Context Relationships

- **Ordering → Fulfillment**: Ordering emits `OrderPlaced` events; Fulfillment begins picking.
- **Fulfillment → Billing**: Fulfillment emits `ShipmentDispatched` events; Billing issues invoices.
- **Shared Entities**: `CustomerId` and `CurrencyAmount` shared between Ordering and Billing.
```
