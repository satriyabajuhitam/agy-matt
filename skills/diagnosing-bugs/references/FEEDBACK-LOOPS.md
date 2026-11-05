# Feedback Loop Construction & Tightening Guide

[← Back to diagnosing-bugs SKILL.md](../SKILL.md)

This reference outlines the 10 canonical feedback loop strategies for `diagnosing-bugs`, providing practical patterns, tightening heuristics, and escalation protocols for flaky or non-deterministic failures.

---

## 1. The 10 Feedback Loop Archetypes

Build the loop at the highest seam that reliably reaches the bug code path while remaining fast and deterministic.

### 1. Failing Test at the Nearest Seam
- **When to use**: Pure logic errors, data transformations, API route controllers, or module interactions with accessible seams.
- **Implementation**:
  ```typescript
  import { describe, it, expect } from 'vitest';
  import { parseUserFilter } from './filter-parser';

  describe('Bug Repro: Filter parser drops nested condition', () => {
    it('reproduces failure with complex nested OR clauses', () => {
      const input = { or: [{ status: 'active' }, { and: [{ role: 'admin' }] }] };
      const result = parseUserFilter(input);
      // Fails on current code; passes once fixed
      expect(result).toEqual({ $or: [{ status: 'active' }, { role: 'admin' }] });
    });
  });
  ```
- **Execution**: `npm test -- filter-parser.test.ts` (Target: < 2s).

---

### 2. Curl / HTTP Script Against Local Dev Server
- **When to use**: Backend HTTP endpoints, middleware routing, authentication pipelines, or webhook processing.
- **Implementation**:
  ```bash
  #!/usr/bin/env bash
  set -euo pipefail
  
  # Ensure credentials remain in environment
  RESPONSE=$(curl -s -w "\nHTTP_STATUS:%{http_code}" \
    -H "Authorization: Bearer ${TEST_API_TOKEN:-fake_token}" \
    -H "Content-Type: application/json" \
    -d '{"action":"sync","payload":{}}' \
    http://localhost:3000/api/sync)

  BODY=$(echo "$RESPONSE" | sed -e '$d')
  STATUS=$(echo "$RESPONSE" | tail -n 1 | cut -d: -f2)

  echo "Status: $STATUS"
  echo "Body: $BODY"

  # Exit 1 when the bug occurs
  if [ "$STATUS" -eq 500 ]; then
    echo "FAILED: Caught 500 Internal Error bug"
    exit 1
  fi
  ```

---

### 3. CLI Invocation with Fixture Input
- **When to use**: Command-line utilities, parsers, compilers, formatters, and data export scripts.
- **Implementation**:
  ```bash
  # Diff stdout against known good snapshot
  ./bin/cli process-file --input ./fixtures/broken-case.json | diff -u ./fixtures/expected-output.json -
  ```

---

### 4. Headless Browser Script (Playwright / Puppeteer)
- **When to use**: Front-end UI regressions, hydration errors, DOM state corruptions, and race conditions in client navigation.
- **Implementation**:
  ```typescript
  import { test, expect } from '@playwright/test';

  test('Bug Repro: Modal submit button remains disabled after form fill', async ({ page }) => {
    await page.goto('http://localhost:3000/settings');
    await page.click('button[data-testid="edit-profile"]');
    await page.fill('input[name="displayName"]', 'New Name');
    
    const submitBtn = page.locator('button[type="submit"]');
    // Fails because button wrongly remains disabled
    await expect(submitBtn).toBeEnabled({ timeout: 2000 });
  });
  ```

---

### 5. Replay Captured Trace
- **When to use**: Issues triggered by third-party webhooks, corrupt event payloads, or production edge-case payloads.
- **Implementation**:
  - Save the sanitized, redacted event payload to `test/fixtures/payload-20261016.json`.
  - Pipe the recorded trace directly through the system's entry-point handler:
    ```bash
    node -e "
      const handler = require('./dist/webhook-handler');
      const fixture = require('./test/fixtures/payload-20261016.json');
      handler.processWebhook(fixture).catch(err => {
        console.error('Bug caught:', err.message);
        process.exit(1);
      });
    "
    ```

---

### 6. Throwaway Minimal Harness
- **When to use**: Deep subsystem issues with excessive external dependencies (database, Redis, external APIs).
- **Implementation**: Create a self-contained Node/Python script under `.scratch/harness.ts` that mocks peripheral adapters and calls the internal function directly.
  ```typescript
  // .scratch/harness.ts
  import { TaskQueue } from '../src/queue';
  import { MemoryAdapter } from '../src/adapters/memory';

  async function run() {
    const queue = new TaskQueue({ storage: new MemoryAdapter() });
    await queue.enqueue({ id: '1', retries: 3 });
    const job = await queue.poll();
    if (!job) throw new Error('Bug reproduced: job was dropped during poll');
    console.log('Passed');
  }
  run();
  ```

---

### 7. Property / Fuzzing Loop
- **When to use**: "Sometimes wrong output", parser edge cases, boundary math errors, or state transitions that break on uncommon input shapes.
- **Implementation**:
  ```typescript
  import fc from 'fast-check';
  import { calculateDiscount } from './pricing';

  test('fuzz pricing engine: discount can never exceed base price', () => {
    fc.assert(
      fc.property(fc.nat(10000), fc.float({ min: 0, max: 2 }), (basePrice, multiplier) => {
        const discount = calculateDiscount(basePrice, multiplier);
        return discount >= 0 && discount <= basePrice;
      }),
      { numRuns: 1000 }
    );
  });
  ```

---

### 8. Automated Bisection Harness (`git bisect run`)
- **When to use**: Regressions introduced somewhere between two known Git commits, releases, or tags.
- **Implementation**:
  1. Write a standalone check script `scripts/check-regression.sh`:
     ```bash
     #!/usr/bin/env bash
     npm run build --silent || exit 125 # Skip unbuildable commits
     npm test -- test/regression.spec.ts
     ```
  2. Launch automated bisection:
     ```bash
     git bisect start HEAD <last-known-good-commit>
     git bisect run scripts/check-regression.sh
     ```

---

### 9. Differential Loop
- **When to use**: Refactor regressions, migrations, or engine replacements where the new implementation should match the legacy implementation.
- **Implementation**:
  ```bash
  # Diff outputs of legacy implementation vs new candidate
  python legacy_calculator.py --input "$INPUT" > /tmp/legacy.out
  node new_calculator.js --input "$INPUT" > /tmp/new.out
  diff -u /tmp/legacy.out /tmp/new.out
  ```

---

### 10. Human-in-the-Loop (HITL) Script
- **When to use**: Final resort when the reproduction demands complex human authentication (OAuth, 2FA, biometric, hardware tokens) or visual physical verification.
- **Implementation**:
  Use `scripts/hitl-loop.template.sh`. The agent executes the script; the developer follows terminal prompts; structured observations are parsed as `KEY=VALUE`.

---

## 2. Tightening the Feedback Loop

A feedback loop is a debugging product. Tighten it across three dimensions:

| Dimension | Sloppy Loop | Tight Loop |
| :--- | :--- | :--- |
| **Speed** | 45-second end-to-end container spinup | 1.8-second targeted unit test or isolated script |
| **Sharpness** | `exit 1` on any failure or crash | Exact assertion on error message, status code, or field diff |
| **Determinism** | Fails 1 out of 5 runs due to network latency | Frozen system clock (`vi.useFakeTimers()`), seeded RNG, mocked I/O |

---

## 3. Non-Deterministic & Flaky Bugs

Do not accept "it only reproduces 2% of the time". A 2% reproduction rate makes hypothesis testing agonizing and inconclusive.

### Tactics to Elevate Reproduction Rate to ≥ 50%:
1. **Looping**: Run the trigger in a tight loop of 100 iterations.
2. **Timing Squeeze**: Inject microsecond delays or artificial async pauses (`await new Promise(r => setTimeout(r, 10))`) around suspected race conditions.
3. **Concurrency Stress**: Fire 50 concurrent requests simultaneously using `Promise.all()` or `xargs -P 10`.
4. **Resource Constraints**: Artificially throttle bandwidth or limit CPU execution threads.

---

## 4. When You Genuinely Cannot Build a Loop

If after exhausting all 10 archetypes no pass/fail feedback loop can be constructed, **STOP IMMEDIATELY**. Never proceed to hypothesizing or guessing code fixes without a loop.

### Escalation Protocol:
1. Summarize all 10 approaches evaluated and why each was blocked.
2. Formulate an explicit request for the developer via `ask_question`:
   - **Option A**: Temporary access to an environment or container where the issue reproduces.
   - **Option B**: A sanitized, redacted trace artifact (HAR file, network dump, detailed server log dump with timestamps).
   - **Option C**: Permission to inject temporary, non-blocking telemetry probes into the staging/dev environment.

---

[← Back to diagnosing-bugs SKILL.md](../SKILL.md)

