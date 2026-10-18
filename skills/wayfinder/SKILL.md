---
name: wayfinder
description: >-
  Navigate and chart massive, foggy greenfield initiatives or complex architectural overhauls
  as a shared map of decision tickets. Resolves decisions one by one, dispatches background
  research subagents and isolated prototype branches, and hands off to /to-spec when the route clears.
  Use when navigating and mapping massive, foggy greenfield initiatives or architectural overhauls.
---

# Wayfinder: Architecture Decision Navigator (Antigravity Edition)

Chart and navigate an expansive, foggy initiative (a greenfield project, multi-session epic, or legacy overhaul) as a **shared map of decision tickets** on your issue tracker.

---

## Core Invariants

### 1. Plan, Don't Do & Decisions, Not Deliverables
Wayfinder is an architectural planning and navigation engine. Each ticket resolves an open question or decision, not an incremental slice of feature code. When the way is clear, **hand off to `/to-spec`**—do not jump into ad-hoc building inside the map.

### 2. Refer By Name, Never Bare Numbers
Always refer to the map and tickets by their descriptive **Name / Title**, embedding the link inside the name (e.g. `[Auth Provider Selection](link)`), never as a bare `#42`.

### 3. Session Budget Invariant
**Never resolve more than one ticket per session** (with the exception of parallel background research subagents). Sizing each decision to a fresh context window preserves reasoning sharpness in the ~150k token smart zone.

---

## Anatomy of the Map

The map is a single issue on the configured tracker (labeled `wayfinder:map`). It serves as an **index**, not a data silo.

```markdown
## Destination
<What reaching the destination looks like: the spec, locked architecture decision, or migrated schema. One or two lines; orients every session.>

## Notes
<Domain vocabulary, rules to respect, standing architectural preferences>

## Decisions so far
<!-- One line per closed ticket: index only, link out for details -->
- [<closed ticket title>](link): <one-line summary of decision>

## Not yet specified (Fog of War)
<!-- Suspected decisions not yet sharp enough to ticket. Graduates as the frontier advances -->

## Out of scope
<!-- Work deliberately ruled beyond the destination. Closed permanently, never graduates -->
```

---

## The 4 Ticket Types (`wayfinder:<type>`)

Every ticket is labeled `wayfinder:<type>` and carries no triage labels:

| Type | Nature | Execution Engine |
| :--- | :--- | :--- |
| **`grilling`** | HITL | Structured interview with Bang Ben to settle an architectural trade-off. |
| **`research`** | AFK | Dispatched to Antigravity's background `research` subagent (`Model: "flash"`). |
| **`prototype`** | AFK / HITL | Small throwaway spike executed in an isolated workspace branch (`Workspace: "branch"`). |
| **`task`** | AFK / HITL | Prerequisite manual setup (cloud permissions, credentials, data moving) that unblocks decisions. |

---

## Antigravity Superpowers Integration

### 1. Cognitive Boost Mode (`/boost`)
When charting a new map, recommend **`/boost`** mode. Deep multi-perspective reasoning prevents blind spots when scoping the *Destination* and fanning out breadth-first across the fog.

### 2. Interactive Map Artifact & Mermaid Fog Visualizer
Render the active map state as an Antigravity Artifact using the [Fog Visualizer Template](./resources/fog-visualizer-template.md). Highlights the *Destination* (Gold), *Decisions So Far* (Green), *Active Frontier* (Blue), and *Fog of War* (Dashed Gray).

### 3. Parallel Background Research Subagents
During charting, immediately spawn native `research` subagents (`invoke_subagent`) in parallel for all identified `research` tickets, capturing findings on throwaway branches without stalling the conversation.

### 4. Isolated Prototype Spikes (`Workspace: "branch"`)
When tackling a `prototype` ticket, launch a subagent with `Workspace: "branch"` so throwaway code is explored in complete isolation without polluting the main working branch.

---

## Execution Modes

### Mode A: Chart the Map (New Initiative)
1. **Name the Destination**: Run `/grill-with-docs` (and `/domain-modeling`) to lock what the map is navigating toward.
2. **Breadth-First Exploration**: Fan out across the space. If no fog emerges (the route is obvious and fits one session), stop: wayfinder is not needed.
3. **Create the Map**: Initialize `wayfinder:map` with *Destination*, *Notes*, and initial fog in *Not yet specified*.
4. **Create & Wire Tickets**: Create first-generation tickets and wire blocking edges in a second pass.
5. **Fire Research Subagents**: Spawn background `research` subagents for all `research` tickets.
6. **Stop**: Charting is one complete session; do not resolve tickets in the same session.

### Mode B: Work Through the Map (Resolving Decisions)
1. Load the low-resolution map index.
2. Identify the **Frontier**: Select the first unblocked, unclaimed ticket.
3. **Claim the Ticket**: Assign it to yourself immediately before doing any work.
4. **Resolve by Type**: Execute as `grilling`, `research`, `prototype`, or `task`.
5. **Record & Graduate**:
   - Post the resolution comment and close the ticket.
   - Append one-line summary to *Decisions so far* in the map.
   - Graduate now-specifiable fog from *Not yet specified* into fresh child tickets.
   - Rule out-of-scope items if the decision pruned branches.
6. **Hand-Off**: When all tickets are closed and *Not yet specified* is empty, hand off to **`/to-spec`**.
