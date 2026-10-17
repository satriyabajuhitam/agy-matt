# Out-of-Scope Knowledge Base

The `.out-of-scope/` directory in a repository stores durable records of rejected feature requests and architectural non-goals.

It serves two primary engineering purposes:
1. **Institutional Memory**: Captures why an enhancement was rejected so the architectural rationale and product philosophy are preserved permanently even after issues are closed.
2. **Deduplication**: When new issues or community requests arrive proposing previously rejected ideas, the triage engine surfaces historical decisions immediately instead of re-litigating settled discussions.

---

## Directory Structure

```text
.out-of-scope/
├── dark-mode.md
├── plugin-system.md
├── graphql-api.md
└── runtime-schema-generation.md
```

### Concept-Centric Organization
Create one file per **concept**, never per individual issue number. Multiple issues requesting the same capability or variants of it are grouped under a single concept file.

---

## Document Structure & Format

Each document should be authored in clear, design-document prose. Use technical rationale, interface diagrams, and code snippets to communicate constraints clearly to future maintainers and agents.

```markdown
# Concept Name

Executive summary statement defining what this project does not support.

## Why this is out of scope

Articulate the technical, architectural, or product philosophy reasons:
- **Architectural Contradiction**: How this feature violates core domain boundaries or ADRs.
- **Maintenance Overhead**: Disproportionate long-term cognitive or testing burden.
- **Target Audience Alignment**: Why this capability belongs in downstream consumers or external plugins rather than core.

```typescript
// Include illustrative code or interface snippets showing the structural conflict:
interface CoreConfig {
  immutableStrategy: true; // Runtime mutations conflict with compiler invariants
}
```

## Prior requests

- #42: "Add dark mode support"
- #87: "Night theme for accessibility"
- #134: "Dark theme option"
- #204: "OLED black theme"
```

---

## Authoring Guidelines

### 1. Naming the File
Use a concise, kebab-case identifier reflecting the domain concept: `dark-mode.md`, `runtime-schema-generation.md`, `custom-database-adapters.md`. The filename must be immediately recognizable without opening the file.

### 2. Writing Substantive, Durable Reasons
Avoid transient, deferral rationales (e.g. *"We are too busy right now"* or *"Team bandwidth is limited this quarter"*). Those are temporary delays, not architectural rejections.

Durable rationales cite:
- **Project Scope & Mission**: *"This CLI compiles static schemas; dynamic runtime introspection belongs in client libraries."*
- **Technical & Invariant Conflicts**: *"Supporting asynchronous hooks requires converting synchronous parser pipelines into async event emitters, reducing throughput by 40%."*
- **Alternative Recommended Patterns**: Document how users should accomplish their goal outside of core.

---

## Lifecycle Rules

### When to Check `.out-of-scope/`
During Step 1 of Triage (**Gather Context**), inspect all files in `.out-of-scope/`:
1. Match incoming issues against concept documents by **semantic similarity**, not literal keywords (e.g. "night mode" or "high-contrast theme" matches `dark-mode.md`).
2. If a match is detected, immediately surface it to the maintainer via `ask_question`:
   > *"This issue resembles `.out-of-scope/dark-mode.md` (rejected in #42 due to static palette assumptions). Do you wish to confirm the rejection or reconsider?"*
3. Actions:
   - **Confirm Rejection**: Append the new issue to `## Prior requests` in the concept file, post a polite closing comment citing the rationale, and close as `wontfix`.
   - **Reconsider**: If the maintainer decides to reopen the conversation, update or archive the `.out-of-scope/` file and proceed with normal triage.
   - **Distinct Need**: If the maintainer clarifies the request is different, proceed through normal triage.

### When to Write to `.out-of-scope/`
Write to `.out-of-scope/` **ONLY** when an **enhancement** is intentionally rejected as `wontfix`.

> **CRITICAL INVARIANT: Never Record "Already Implemented" Features Here**
> If an issue is closed as `wontfix` because the feature **already exists in the codebase**, do **NOT** create a file in `.out-of-scope/`. Recording existing features as out-of-scope creates false negative deduplication signals. Instead, post a comment pointing the user directly to the existing API or documentation.

> **CRITICAL INVARIANT: Never Record Bug Reports Here**
> Bugs are either valid defects to fix or invalid reports. Rejections for bugs do not belong in `.out-of-scope/`.

### Updating or Deleting Concept Files
If product strategy shifts or foundational refactoring removes the blocking constraint:
- Delete or move the `.out-of-scope/<concept>.md` document.
- Past issues remain closed as historical records; do not retroactively mass-reopen old issues.
- The new incoming issue that triggered reconsideration proceeds through normal triage into [`grill-with-docs`](../../grill-with-docs/SKILL.md) and [`to-spec`](../../to-spec/SKILL.md).
