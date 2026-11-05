### Trigger D: External Fact-Finding & API Discovery $\to$ Auto-Dispatch `primary-researcher`
- **Detection**: An architectural decision depends on external library behavior, unfamiliar third-party APIs, or conflicting documentation.
- **Mandatory Actions**:
  1. Do NOT browse dozens of web pages or flood the primary chat with raw documentation dumps.
  2. Dispatch the dedicated `primary-researcher` subagent:
     - **TypeName**: `"self"` / `primary-researcher`
     - **Workspace**: `"inherit"`
     - **Model**: `"flash"` (optimized for high-speed read/search sweeps)
     - **Prompt**: Specific factual question with Tier 1/2 primary source constraint.
  3. Receive the cited Markdown note from `.scratch/research/<slug>.md` and present the factual conclusion to the user.

---

### Trigger F: Throwaway Spikes & Runnable Proof $\to$ Auto-Dispatch `prototype-builder`
- **Detection**: A question about complex state transitions, algorithm feasibility, or UI layouts requires runnable proof before specification.
- **Mandatory Actions**:
  1. Do NOT build experimental spikes on the main development branch.
  2. Dispatch the dedicated `prototype-builder` subagent:
     - **TypeName**: `"self"` / `prototype-builder`
     - **Workspace**: `"branch"` (Isolated disposable branch)
     - **Prompt**: Instruct the subagent to produce either a Logic Prototype (single-file HTML demo) or UI Prototype (3 structural variants with floating switcher).
  3. Review the empirical findings to ground the upstream `/to-spec` document.
