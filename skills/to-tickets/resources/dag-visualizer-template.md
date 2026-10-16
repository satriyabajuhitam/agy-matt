# DAG Task Graph Visualization Template

Use this Mermaid syntax to render an interactive Directed Acyclic Graph (DAG) artifact for the user when breaking down a specification in `/to-tickets`.

---

```mermaid
graph TD
    %% Styling classes
    classDef frontier fill:#0E8A16,stroke:#095C0E,stroke-width:2px,color:#fff;
    classDef blocked fill:#1F2428,stroke:#586069,stroke-width:1px,color:#c9d1d9;
    classDef contract fill:#D93F0B,stroke:#9E2C04,stroke-width:2px,color:#fff;

    %% Ticket Nodes: [NN: Title]
    T01["01: Prefactor & Establish Seam"]:::frontier
    T02["02: Core Schema & Validation Slice"]:::blocked
    T03["03: Business Logic & Service Slice"]:::blocked
    T04["04: UI / CLI Interaction Slice"]:::blocked
    T05["05: End-to-End Verification"]:::blocked

    %% Dependency Edges (A --> B means A blocks B / B depends on A)
    T01 --> T02
    T01 --> T03
    T02 --> T04
    T03 --> T04
    T04 --> T05
```

---

## Guidelines for Visualizing
1. **Highlight the Frontier**: Apply the `frontier` class (Green) to tickets with zero open blockers so the user immediately sees what can start right now.
2. **Parallel Branches**: Clearly show tickets that can run simultaneously across independent Git Worktrees.
3. **Expand-Contract Nodes**: Highlight the Contract cleanup ticket in Orange (`contract`) at the bottom of a wide refactor tree.
