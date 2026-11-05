# Diagnosing Bugs: Probe Catalogue and Falsification Reference

<a id="navigation_anchors"></a>
[← Back to diagnosing-bugs SKILL.md](../SKILL.md)

This reference document details diagnostic probe registries, instrumentation tool hierarchies, and falsifiable prediction procedures for `/diagnosing-bugs`.

---

## 1. Diagnostic Workspace Contract ([DISK-01])

All diagnostic artifacts SHALL be encapsulated under `.scratch/diagnostics/<bug-id>/`:
- The engine initializes `.scratch/diagnostics/<bug-id>/` containing `repro.sh`, `diagnosis.md`, and `probes.json` (and `remediation.patch` during fix stages).
- All temporary scratch logs, trace captures, and patch diffs are written strictly inside `.scratch/diagnostics/<bug-id>/`.
- No scratch files or temporary scripts are placed in repository root or source directories (`src/`, `lib/`, etc.).
- **Workspace Disk Exhaustion Recovery ([ERR-DISK-01])**: If disk space is exhausted (`ENOSPC`) during probe trace logging, the write operation catches `OSError: [Errno 28] No space left on device`. The worker halts trace streaming, truncates trace logs to the last 10 critical lines, and preserves core diagnostic findings.

---

## 2. Probe Registry Protocol ([DISK-02])

All temporary debug log statements injected into code SHALL be registered in `probes.json` and mechanically purged prior to resolution:
- When Stage 2 tests hypotheses via runtime instrumentation, the worker injects tagged log statements (`[DEBUG-xxxx]`) into application source files.
- The worker records each probe tag, file path, and line number in `.scratch/diagnostics/<bug-id>/probes.json`.
- **Non-Colliding Probe Tag Generation ([EDGE-PROBE-02])**: Parallel subagent workers or concurrent investigations derive unique, non-colliding probe IDs using UUID-based or nanosecond-timestamped tags (`[DEBUG-<uuid8>]`). Each worker registers its probes in its isolated `.scratch/diagnostics/<bug-id>/probes.json` without cross-worker collision.
- **Multi-File Reverse-Line Order Purge ([EDGE-PROBE-01])**: When injecting multiple distinct probes across three different source files (or multiple probes in the same file), `probes.json` records an array of entries mapping each unique tag to its file and initial line anchor. During cleanup, the worker purges probes using `replace_file_content` in reverse line order to prevent line-offset corruption across multiple edits in the same file.
- **Corrupted Registry Fallback Scan ([ERR-PROBE-02])**: If `.scratch/diagnostics/<bug-id>/probes.json` is corrupted with malformed JSON or missing required fields (`tag`, `file`, `line`), the parser detects the schema validation failure. The engine falls back to a deterministic fallback regex scan (`git grep -n '\[DEBUG-[a-zA-Z0-9_-]\+\]'`) across tracked repository files, purges all discovered probes, restores valid JSON formatting to `probes.json`, and confirms zero remaining probes.
- **Double-Verification Purge Gate ([ERR-PROBE-01])**: Prior to stage conclusion, the worker removes all registered probes and the gate executes `git grep '[DEBUG-'`. If an unpurged probe is detected, the gate rejects stage completion with exit code 1, emitting an error with the offending file and line. The coordinator blocks ticket resolution until the probe is completely purged.

---

## 3. Diagnostic Tool Hierarchy

1. **Targeted Unit / Function Breakpoints**: REPL inspection where available.
2. **Targeted Tagged Logs**: Place logs strictly at the boundaries that differentiate hypotheses. Never log everything indiscriminately.
3. **Unique Log Tagging**: Tag every temporary probe with a unique prefix, e.g.:
   ```typescript
   console.log('[DEBUG-e8a1] Poller state before lock:', state);
   ```
   Tagged logs enable clean, single-command cleanup in Phase 6.
4. **Performance Regressions**:
   Do not rely on print logs for performance investigations. Establish baseline metrics (timing harness, `performance.now()`, query execution plan, profiler), bisect the offending commit or function, and measure empirically.

---

## 4. Falsifiable Hypothesis Template & Circuit Breaker Protocol

### Falsifiable Hypothesis Template
Every hypothesis must make an explicit, testable prediction:
> *"If `<root-cause-X>` is the cause, then `<changing variable Y>` will make the bug disappear / `<changing variable Z>` will make it worse."*

### The Attack the Premise Circuit Breaker (2-Failure Invariant)
If **two consecutive fix attempts or hypothesis predictions fail** against the same deterministic regression test command (`exit code != 0`), the circuit breaker trips immediately. A third patch attempt is STRICTLY PROHIBITED.

#### Circuit Breaker Schema:
1. **Shared Premise Block**:
   ```markdown
   <shared_premise>
   [Explicit statement of the underlying assumption or mental model common to both failed attempts.]
   </shared_premise>
   ```
2. **Falsification Test Block**:
   ```markdown
   <falsification_test>
   [Command, tagged probe [DEBUG-xxxx], or targeted assertion executed to directly prove or disprove this premise]
   [Observed empirical output / runtime trace]
   [Verdict: FALSIFIED | CONFIRMED | UNRESOLVED_ERROR]
   </falsification_test>
   ```

3. **Circuit Breaker Edge Cases**:
   - **Third Speculative Patch Prohibition ([ERR-CB-01])**: Source edits for a third attempt without `<shared_premise>` are aborted.
   - **Confirmed Premise with Persistent Concurrency Deadlock ([EDGE-CB-01])**: Isolates concurrency locks in `diagnosis.md` and isolates test harness rather than mutating domain code.
   - **Malformed Circuit Breaker Payload ([ERR-CB-02])**: Coordinator schema validator rejects unclosed tags or missing `Verdict:`.
   - **Falsification Probe Timeout ([ERR-CB-03])**: If probe hangs > 10s, record `Verdict: UNRESOLVED_ERROR`.
   - **Multi-Component Distributed Circuit Breaker ([EDGE-CB-02])**: Aggregates failure counters across services; trips after 2 cumulative failures on the same repro command.

---

[← Back to diagnosing-bugs SKILL.md](../SKILL.md)
