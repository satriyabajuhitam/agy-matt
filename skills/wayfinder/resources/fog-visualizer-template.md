# Wayfinder Fog of War & Decision Graph Template

Use this Mermaid diagram template when rendering an interactive Wayfinder Map artifact in Antigravity.

---

```mermaid
graph TD
    %% Styling classes
    classDef dest fill:#D97706,stroke:#B45309,stroke-width:3px,color:#fff;
    classDef settled fill:#059669,stroke:#047857,stroke-width:2px,color:#fff;
    classDef frontier fill:#2563EB,stroke:#1D4ED8,stroke-width:2px,color:#fff;
    classDef fog fill:#374151,stroke:#6B7280,stroke-width:1px,stroke-dasharray: 5 5,color:#D1D5DB;
    classDef outscope fill:#DC2626,stroke:#991B1B,stroke-width:1px,color:#fff,stroke-dasharray: 2 2;

    %% 1. Destination Node (Gold)
    DEST["🎯 Destination: {Core Outcome}"]:::dest

    %% 2. Settled Decisions (Green)
    D1["✅ [Decision 1 Title]"]:::settled
    D2["✅ [Decision 2 Title]"]:::settled

    %% 3. Active Frontier (Blue - Available to Claim Now)
    F1["⚡ [Frontier Ticket 1 Title] (research)"]:::frontier
    F2["⚡ [Frontier Ticket 2 Title] (grilling)"]:::frontier

    %% 4. Fog of War (Dashed Gray)
    FOG1["🌫️ Fog: {Suspected Question A}"]:::fog
    FOG2["🌫️ Fog: {Suspected Question B}"]:::fog

    %% 5. Out of Scope (Red)
    OUT1["❌ [Out of Scope Decision]"]:::outscope

    %% Graph Edges
    D1 --> F1
    D2 --> F2
    F1 --> FOG1
    F2 --> FOG2
    FOG1 --> DEST
    FOG2 --> DEST
```

---

## Guidelines for Visualizing Wayfinder Maps
1. **Highlight the Frontier**: Blue (`frontier`) nodes denote tickets unblocked and ready for immediate claiming.
2. **Fog Graduation**: As frontier tickets are resolved, move the downstream dashed gray (`fog`) node into a crisp Blue or Green ticket.
3. **Low-Res vs High-Res**: The visualizer should provide a high-level topographical orientation, leaving specific inquiry details inside individual ticket issues.
