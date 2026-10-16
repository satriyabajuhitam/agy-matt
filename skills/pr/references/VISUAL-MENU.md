# The Visual Menu Guide

The primary goal of the **Summary** section in a Pull Request is to convey the architectural essence of a change in under 5 seconds. Rather than burying reviewers in paragraphs of prose, select the smallest visual representation that makes the core mechanism unmistakable.

---

## The 7 Visual Archetypes

### 1. Pseudocode (Logic & Algorithmic State)
Use pseudocode when the change modifies algorithms, conditional branching, or state machine transitions without getting bogged down in syntax or types.

```text
on(save)
  if content is unchanged
    return cached result
  validate payload against schema
  write new content
  invalidate downstream caches
  return fresh result
```

---

### 2. Call Trees (Runtime Control Flow)
Use call trees to depict how functions or procedures invoke each other across architectural boundaries during a user action.

```text
submitOrderForm
  validateCustomerEligibility
    checkCreditLimit
  createPendingInvoice
    persistInvoiceRecord
    enqueuePaymentJob
  dispatchConfirmationEmail
  navigateToOrderSuccess
```

---

### 3. Component Trees (UI Hierarchy & State Boundaries)
Use component trees when refactoring frontend user interfaces. Include file locations, state hooks, and key module boundaries.

```text
<OrderDashboard> (apps/web/src/routes/orders.tsx)
  useOrderStream()
  <OrderFilterToolbar>
    <DateRangePicker>
    <StatusFilterDropdown>
  <OrderTable> (packages/ui/src/table.tsx)
    <OrderRow>
      <ActionMenu>
        <CancelOrderButton> (requires permission: order.cancel)
```

---

### 4. Shallow File Trees (Structural Refactors & Responsibilities)
Use shallow file trees when files are renamed, moved, consolidated, or split to clarify module ownership. Keep the tree 1–2 levels deep and annotate responsibilities.

```text
src/
├── core/             # pure domain models, zero external dependencies
├── adapters/         # database, HTTP clients, third-party integrations
│   ├── stripe.ts
│   └── supabase.ts
├── ports/            # interface definitions and contract boundaries
└── workers/          # background job consumers
```

---

### 5. Mermaid Diagrams (Component Interaction & Protocols)
Use Mermaid sequence or state diagrams when the change involves asynchronous message passing, client-daemon communication, or state transitions.

```mermaid
sequenceDiagram
    autonumber
    actor Developer
    participant UI as Antigravity IDE
    participant Daemon as Language Daemon
    participant Compiler as tsc Worker

    Developer->>UI: Trigger Code Review
    UI->>Daemon: Dispatch diff inspection
    Daemon->>Compiler: Verify type diagnostics
    Compiler-->>Daemon: Zero errors found
    Daemon-->>UI: Stream formatted review card
    UI-->>Developer: Render interactive decision modal
```

---

### 6. Semantic Diffs (Targeted Delta Views)
Use semantic diffs when the surrounding structure is already familiar to the reviewer, and the entire point of the PR is a specific delta.

#### A. Component Diff
```diff
 <SessionPage>
   useSessionEvents()
   <SessionToolbar>
+    <RunSkillButton variant="primary" />
+    <BranchSwitcher />
   <SessionTimeline>
-    <LegacyLogStream />
+    <InteractiveLogStream filterLevel="warn" />
```

#### B. File Layout Diff
```diff
 src/
 ├── commands/
+│   └── triage.ts          # handles inbound issue triage
 ├── queue/
-└── worker.ts              # monolithic worker script
+└── workers/
+    ├── email-worker.ts
+    └── sync-worker.ts
```

#### C. Call Tree Diff
```diff
 processWebhook
   verifySignature
   parsePayload
-  handleLegacyEvent
+  handleNormalizedEvent
+    recordTelemetry
+    notifySubscribers
```

#### D. State Control-Flow Diff
```diff
 on(receiveMessage)
-  appendMessage(msg)
+  if (isDuplicate(msg.id)) return
+  appendMessage(msg)
+  triggerNotification(msg)
```

---

### 7. Full Target Block (New Architecture or Target Shape)
Use a full code block when the change introduces a brand-new interface, when omitting context would hide ownership, or when reviewers need to verify a copyable export shape.

```typescript
export interface WebhookHandlerConfig {
  signingSecret: string;
  toleratedSkewSeconds?: number;
  onDispatchError?: (err: Error, payload: unknown) => void;
  storageAdapter: QueueStorageAdapter;
}

export function createWebhookHandler(config: WebhookHandlerConfig): RequestHandler {
  // Pure functional handler isolated from HTTP frameworks
}
```

---

## Placement & Authoring Guidelines

1. **One or Two, Never All**: Select 1–2 visuals that best explain the change. Do not overwhelm the reviewer with redundant diagrams.
2. **Adjacent Commentary**: Place the visual immediately preceding or succeeding the concise sentence it illustrates.
3. **Domain Vocabulary**: All labels in trees and diagrams must use canonical terms from `GLOSSARY.md` (e.g. `module`, `seam`, `adapter`, `depth`).
4. **Signal-to-Noise**: Strip out unrelated helpers, utility imports, and irrelevant DOM attributes. If a line does not directly contribute to understanding the change, delete it from the visual.
