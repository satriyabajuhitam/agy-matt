---
name: prototype
description: >-
  Build throwaway code to rapidly answer a design question. Routes to Logic Prototypes
  (single-file shareable HTML demos pushing state models) or UI Prototypes (radically
  different variants with a floating switcher bar).
  Use when building throwaway spikes to rapidly answer design questions with HTML demos or variant switchers.
---

# Prototype: Throwaway Spikes That Settle Uncertainties (Antigravity Edition)

A prototype is **throwaway code that answers a question**. The question determines the architecture of the prototype.

---

## 1. Pick a Branch

Before writing a single line of code, identify which question is being answered:

| Question | Branch | Primary Artifact |
| :--- | :--- | :--- |
| **"Does this logic / state model feel right?"** | **Logic Prototype** → [`references/LOGIC.md`](references/LOGIC.md) | Single self-contained shareable HTML demo (pure logic module, state panel, free-play buttons, guided scenario tabs). |
| **"What should this look like?"** | **UI Prototype** → [`references/UI.md`](references/UI.md) | 3 radically different structural variants on a single route, switchable via floating bottom bar (`?variant=A\|B\|C`). |

> [!IMPORTANT]
> The two branches produce fundamentally different artifacts. Getting the branch wrong wastes the entire prototype. If ambiguous, check the target area: a backend service/state machine indicates a **Logic** prototype; a page, modal, or layout indicates a **UI** prototype.

---

## 2. Universal Prototype Rules (Both Branches)

1. **Throwaway from Day One**:
   - Clearly name files with `prototype` or place them in `.scratch/` / isolated spike branches.
   - Never write unit tests or speculative abstractions for prototype code.
2. **Trivial to Run**:
   - A logic demo must open instantly on double-click in any browser (or render inline via Antigravity Generative UI).
   - A UI prototype must start with a single project command (`pnpm dev`, `npm start`).
3. **No Persistence by Default**:
   - State lives strictly in memory. Do not connect to production databases or persistent stores unless persistence latency/schema is the exact question under test (in which case, use a local SQLite file named `PROTOTYPE_WIPE_ME.db`).
   - Use [`/scenario --memory`](../scenario/SKILL.md) to generate rich, typed mock domain fixtures in memory without database dependencies.
4. **Skip the Polish**:
   - Zero error handling beyond what makes the happy/unhappy path runnable.
   - The sole purpose is learning and settling uncertainty fast.
5. **Surface the State**:
   - Every action or variant switch must visibly render the resulting state.
6. **Capture & Clean Up**:
   - Once validated, lift the pure logic or winning UI variant into production code.
   - Commit the prototype spike as a primary source to an isolated throwaway branch or issue comment.
   - Remove prototype switchers and losing variants completely from `main`.

---

## 3. Google Antigravity Native Integration

### Floating Prototype Switcher Preset & UI Spikes
For UI Prototype spikes, utilize the standalone zero-dependency preset [`templates/prototype-switcher.html`](../../templates/prototype-switcher.html) styled with [`templates/report-tokens.css`](../../templates/report-tokens.css):
- Embed the switcher markup and scoped script directly into your spike demo.
- Assign `data-variant="A"`, `data-variant="B"`, or `data-variant="C"` attributes to your structural variant containers. The switcher automatically handles visibility toggling, URL query parameter synchronization (`?variant=A|B|C`), and hotkey shortcuts (`1`, `2`, `3`, `ArrowLeft`, `ArrowRight`).
- Organize prototype outputs under `.scratch/prototypes/<timestamp>-<slug>.html` (or `.scratch/prototypes/<name>.html`).

### Generative UI & Interactive Artifacts (Primary Rendering Path)
In Google Antigravity, render Logic Prototypes and standalone HTML spikes **primarily via native `generative_ui` / interactive HTML Artifacts** so reviewers can test and click through state transitions directly in the IDE without starting background HTTP preview servers.

### Standalone HTML & Project Dev Server Fallback
- **Logic Prototypes**: Save standalone single-file HTML demos under `.scratch/prototypes/<timestamp>-<slug>.html` when shareable offline HTML files are requested.
- **UI Prototypes**: Embed [`templates/prototype-switcher.html`](../../templates/prototype-switcher.html) styled with [`templates/report-tokens.css`](../../templates/report-tokens.css) (`data-variant="A|B|C"`, `?variant=A|B|C`, hotkeys `1`/`2`/`3`/`ArrowLeft`/`ArrowRight`), or mount variants inside the project's native dev server (`npm start` / `pnpm dev`).

### Rapid In-Memory Fixtures via `/scenario --memory`
When prototypes require realistic state models or domain entity graphs (e.g., users with subscriptions, products with variants, order pipelines), use [`/scenario --memory`](../scenario/SKILL.md) to generate lightweight, type-safe in-memory factory fixtures (`buildUser()`, `createScenario()`). This keeps prototype code completely detached from database setup or migration steps while preserving type accuracy and realistic mock data.

### Isolated Spike Workspaces (Trigger F: `Workspace: "branch"`)
When exploring disruptive UI spikes or deep architectural rewrites:
- Dispatch the dedicated `prototype-builder` subagent (`TypeName: "prototype-builder"`) with `Workspace: "branch"`.
- The subagent executes the spike in a fully isolated cloned repository without touching your active working branch.
- If approved, cherry-pick the validated files back into the primary workspace.

---

## 4. Supporting Guides & Templates

- **[Floating Prototype Switcher Preset](../../templates/prototype-switcher.html)**: Standalone vanilla HTML/JS switcher bar with URL param sync, hotkeys, and data-variant toggling.
- **[Design Token Specification](../../templates/report-tokens.css)**: Authoritative design tokens for light/dark themes and UI prototypes.
- **[Type-Safe Scenario Fixtures (`/scenario`)](../scenario/SKILL.md)**: Type-safe in-memory mock state and factory generator.
- **[Logic Prototype Guide](references/LOGIC.md)**: Isolating pure modules, building readable state panels, and authoring guided walkthrough scenarios.
- **[UI Prototype Guide](references/UI.md)**: Generating 3 structurally divergent variants, Sub-shape A vs B, and floating switcher mechanics.
- **[Logic Demo Template](resources/logic-demo-template.html)**: Clean, zero-dependency HTML/CSS/JS template with pure reducer and tabbed walkthroughs.
- **[Prototype Switcher Component (React)](resources/PrototypeSwitcher.tsx)**: Production-guarded floating bottom bar component for React/Next.js/Vite.
