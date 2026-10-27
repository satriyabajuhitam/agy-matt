# Issue Tracker: Local Markdown

Issues and specifications for this repository live as Markdown files in `.scratch/`.

## Conventions

- **Directory structure**: One feature per directory: `.scratch/<feature-slug>/`.
- **Specification**: `.scratch/<feature-slug>/spec.md`.
- **Session anchor**: `.scratch/<feature-slug>/session.json` (persists Command Center conversation ID and metadata).
- **Task graph**: `.scratch/<feature-slug>/task-graph.md` (persistent physical single source of truth for the Dual-Layer Task Graph Cockpit, persisting exclusively to the workspace filesystem with zero Brain UI Artifact mirroring).
- **Implementation issues**: One file per ticket at `.scratch/<feature-slug>/issues/<NN>-<slug>.md`, numbered sequentially from `01`. Never combine multiple tickets into a single file.
- **Triage state**: Recorded as a `Status:` metadata line near the top of each issue file (e.g., `Status: ready-for-agent`). See `triage-labels.md` for role strings.
- **Discussion history**: Comments and updates append to the bottom of the file under a `## Comments` heading.

## Operational Workflows

- **Publish to the issue tracker**: Create a new file under `.scratch/<feature-slug>/` (creating parent directories if needed).
- **Fetch the relevant ticket**: Read the file at the referenced `.scratch/` path.

## Wayfinding Operations

Used by `/wayfinder` to manage deep exploratory efforts. The **map** is a file with one child file per ticket:

- **Map**: `.scratch/<effort>/map.md` (containing *Notes*, *Decisions-so-far*, and *Fog*).
- **Child ticket**: `.scratch/<effort>/issues/<NN>-<slug>.md`, numbered from `01`, containing the question or hypothesis. A `Type:` line records the ticket type (`research`, `prototype`, `grilling`, `task`); a `Status:` line records `claimed` or `resolved`.
- **Blocking**: A `Blocked by: <NN>, <NN>` line near the top. A ticket is unblocked when every issue file it lists has status `resolved`.
- **Frontier**: Scan `.scratch/<effort>/issues/` for files that are open, unblocked, and unclaimed. Under the Multi-Frontier principle, all unblocked and unclaimed tickets constitute the active frontier, immediately eligible for parallel worker session execution.
- **Claim**: Set `Status: claimed` and save before commencing work.
- **Resolve**: Append the answer under an `## Answer` heading, set `Status: resolved`, and append a context pointer (gist + relative link) to the map's *Decisions-so-far* in `map.md`.

## Antigravity Artifacts vs. Repository Assets

Interactive markdown artifacts generated during sessions (such as review summaries, design trees, or task graphs) live in the Antigravity AppData brain directory (`<appDataDir>/brain/<conversation-id>/`), NOT in the project repository:
- **Never use relative repository paths** (e.g. `./artifact.md` or `../artifact.md`) in persistent repository files (`PROJECT_STATE.md`, `spec.md`, `issues/*.md`) to link to session artifacts. Doing so will trigger `[BROKEN_INTERNAL_LINK]` violations during mechanical integrity checks.
- Refer to session artifacts by their descriptive code label in repository docs (e.g., `` `track-2-code-review.md` artifact ``), reserving clickable markdown links for files that physically exist within the repository clone.

