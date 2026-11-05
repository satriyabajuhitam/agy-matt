### Trigger C: Tough Bugs, Race Conditions, & Regressions $\to$ Auto-Dispatch `bug-diagnoser` (Sub-Trigger C: Three-Stage Ephemeral Bug Isolator Swarm)
- **Detection**: An intermittent, non-deterministic, flaky failure, a complex multi-file regression, or invoking `/diagnosing-bugs`.
- **The Pipeline Coordinator Invariant & Anti-Monolithic Debugging**:
  - The primary conversation thread acts strictly as the **Pipeline Coordinator**.
  - Monolithic debugging, speculative code patching, and inline execution of diagnostic probes in the primary session are strictly prohibited (**Anti-Monolithic Invariant**).
  - Isolating diagnostic traces, stack dumps, and probe experiments across ephemeral subagents preserves a lean primary context window (< 15,000 tokens).
- **Execution Scopes & Hotfix Escape Hatch**:
  - **`--direct`**: Hotfix escape hatch for trivial, deterministic bugs. Executes in the primary session under strict 2-failure circuit breaker rules without spawning background subagents.
  - **`--diagnose-only`**: Concludes after Stage 2 completion; delivers the verified `repro.sh`, `diagnosis.md`, and proven root cause without mutating source code.
- **Three-Stage Ephemeral Swarm Topology & Handoff Lifecycle**:
  1. **Stage 1: Ephemeral Isolator Worker Dispatch (`bug-diagnoser`)**:
     - Dispatched via `invoke_subagent`:
       - **TypeName**: `"self"` / `bug-diagnoser`
       - **Role**: `"Bug Isolator"`
       - **Workspace**: `"inherit"`
     - Focuses exclusively on establishing a deterministic, tight pass/fail reproduction harness (< 5s) without guessing causes or reading unconstrained source code. Minimizes reproduction to load-bearing elements.
     - Persists standalone reproduction harness directly on disk at `.scratch/diagnostics/<bug-id>/repro.sh`.
     - Reports stage completion via `send_message` with reproduction exit codes and minimization summary.
  2. **Stage 2: Adversarial Hypothesis & Falsification Worker Dispatch & Three-Tag Contract**:
     - Dispatched via `invoke_subagent` as a distinct subagent:
       - **TypeName**: `"self"`
       - **Role**: `"Hypothesis & Falsification Worker"`
       - **Workspace**: `"inherit"`
       - **Pristine Context Window**: Spawns with 0 prior tokens, insulated from Stage 1 conversation bloat.
       - **Standardized Three-Tag Worker Handoff Contract**: State is encapsulated strictly using three tags without dumping raw terminal traces:
         ````markdown
         <original_symptom>
         Verbatim error message, stack trace, bug report description, or failure observed in test suites.
         </original_symptom>

         <repro_command>
         Pointer to .scratch/diagnostics/<bug-id>/repro.sh and exact reproduction execution command.
         </repro_command>

         <instructions>
         Hypothesis formulation and probe instrumentation directives:
         1. Formulate 3 to 5 ranked, falsifiable predictions with observable outputs before instrumenting code.
         2. Instrument tagged debug probes ([DEBUG-xxxx]), register in .scratch/diagnostics/<bug-id>/probes.json, execute repro.sh, and validate traces.
         3. Enforce the Attack the Premise circuit breaker: halt on 2 consecutive failures.
         4. Mechanically purge all injected probes from codebase before concluding stage.
         5. Write complete diagnostic findings to .scratch/diagnostics/<bug-id>/diagnosis.md.
         </instructions>
         ````
  3. **Stage 3: Opt-in Regression & Fix Worker Dispatch**:
     - Dispatched via `invoke_subagent`:
       - **TypeName**: `"self"` / `spec-implementer`
       - **Role**: `"Regression & Fix Worker"`
       - **Workspace**: `"inherit"`
       - **Pristine Context Window**: Spawns with 0 prior tokens, receiving `<original_symptom>`, `<repro_command>`, and `<instructions>`.
     - Writes a permanent regression test strictly at the verified public architectural seam (`[SEAM-01]`). Prohibits shallow internal private function mocking (`[ERR-SEAM-01]`). If no clean seam exists, records Architectural Seam Finding in `.scratch/diagnostics/<bug-id>/seam-finding.md` and hands off to `/improve-codebase-architecture` (`[SEAM-02]`).
     - Applies the minimal production fix in-place, verifying clean compiler (`tsc --noEmit`) and test suite exit code 0.
  4. **The Attack the Premise Circuit Breaker (2-Failure Invariant)**:
     - When testing hypothesis predictions or attempting patches against the deterministic reproduction command (`repro.sh`):
       - If **two consecutive attempts fail** (`exit code != 0`), the circuit breaker trips immediately.
       - The worker is **STRICTLY PROHIBITED** from writing a third speculative patch attempt before isolating the underlying false premise into `<shared_premise>` and executing a targeted `<falsification_test>`.
       - If the premise deadlocks or hypotheses are exhausted, yield to the coordinator to escalate to the operator via `ask_question`.
  5. **Double-Verification Gate & Bounded Output**:
     - The coordinator independently executes `repro.sh` and the full test suite in the primary terminal (exit code 0).
     - Verifies probe cleanup gate (`git grep '[DEBUG-'` returns 0).
     - Strictly bounds chat transcript summary to $\le 15$ lines with Recommend-and-Stop.
  6. **Downstream Phase Routing & Airgap Preservation ([ROUT-01], [ROUT-02], [AIRGAP-01], [AIRGAP-03])**:
     - Following Double-Verification Gate clearance, the coordinator formulates downstream phase recommendations:
       - Stage 3 Fix Applied on HEAD: Recommend `/code-review` (Phase 5) $\to$ `/security-audit` (Phase 6) $\to$ `/pr` (Phase 7).
       - Observational Scope (`--diagnose-only`): Recommend `/diagnosing-bugs` without flags or `/implement <ticket>` to apply fix.
       - Architectural Seam Finding ([SEAM-02]): Recommend `/improve-codebase-architecture`.
     - **Recommend-and-Stop**: Coordinator concludes turn immediately without code edits. Autonomous crossing into `/code-review`, `/security-audit`, or `/pr` is strictly prohibited ([AIRGAP-01], [AIRGAP-03]).
