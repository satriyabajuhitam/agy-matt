### Trigger B: Code Review & Pre-Merge Audit $\to$ Auto-Dispatch `code-reviewer`
- **Detection**: User requests a code review, an audit of staged changes, or when an integration branch completes all tickets before opening a PR.
- **Mandatory Actions**:
  1. Do NOT review the diff in the primary conversation (avoids anchoring bias and context pollution).
  2. Dispatch the dedicated `code-reviewer` subagent:
     - **TypeName**: `"self"` / `code-reviewer`
     - **Workspace**: `"inherit"`
     - **Prompt**: Explicitly designate whether to audit **Axis A (Standards)** against `rules/typescript-standards.md` & Fowler smells, or **Axis B (Spec Conformance)** against `spec.md`.
  3. Collate the clean, unpolluted findings and present them objectively to the user.
