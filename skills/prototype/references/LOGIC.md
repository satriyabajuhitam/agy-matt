# Logic Prototype Guide

A **Logic Prototype** is a single, self-contained HTML file (a **shareable interactive demo**) that lets anyone drive a state model by clicking buttons.

Use this when the question is about **business logic, state transitions, or data shapes**—the kind of logic that looks reasonable on paper but reveals flaws only when pushed through concrete cases.

Because it is a single file with zero dependencies and nothing to install, you can hand it to anyone (a designer, product manager, or domain expert) and let them experience the model firsthand.

---

## When to Choose This Shape

- *"I'm not sure if this state machine handles the edge case where X happens, then Y is cancelled."*
- *"Does this data schema actually allow representing multi-tenant team hierarchies?"*
- *"I want to feel what the public state API should look like before writing backend services."*
- Any scenario where a stakeholder needs to **press buttons and watch state change**.

*(If the question is "what should this screen look like," use [UI.md](UI.md) instead).*

---

## The 5-Step Execution Process

### 1. State the Question Explicitly
Before writing code, define what state model and question you are prototyping.
- Write a one-paragraph question at the top of the demo in a visible introduction panel.
- Example: *"Can a user upgrade their subscription during an active refund dispute without leaving an orphaned billing state?"*

### 2. Isolate the Logic in a Portable Pure Module
Place the core logic in a dedicated `<script>` block designed as a **small, pure, dependency-free module** whose state transitions can later be lifted into your production codebase (TypeScript, Python, Go, or Rust).

Pick the appropriate state representation:
- **A pure reducer**: `(state, action) => nextState`. Best for discrete events and a single state tree.
- **A state machine**: explicit states, valid transitions, and guards. Best when answering *"which actions are legal right now"*.
- **Pure domain functions**: simple functional transformations over plain data objects.
- **A lightweight state class**: when the module genuinely encapsulates ongoing internal lifecycle.

> [!CRITICAL]
> **Keep the module 100% pure.** Never reference `document`, `window`, or DOM event handlers inside the logic module. The surrounding HTML shell calls into the module; the module never reaches outward.

### 3. Build the Single Shareable HTML Shell
Combine HTML, CSS, and JavaScript into **one single file**. No React, no Vite, no bundlers, no npm install. It must open immediately upon double-clicking.

Structure the page with a clean, top-to-bottom hierarchy:
1. **Header & Context**: Title, the core question, and a one-line summary of assumptions.
2. **Current State Panel**: The complete relevant state rendered as clean, labeled domain fields (not an unformatted JSON dump). Highlight values that changed on the last action.
3. **Free-Play Buttons**: One button for every possible action. Clicking any button dispatches the action to the pure module and re-renders the state panel.
4. **Guided Walkthrough Tabs (Scenarios)**: Tabbed scenarios for edge cases and happy paths:
   - Scenario description explaining what is happening and what to observe.
   - Ordered step-by-step buttons that guide the user through the exact reproduction sequence.
   - Each walkthrough starts from a known, reset state.

### 4. Share and Evaluate
Render the prototype primarily via native `generative_ui` / interactive Antigravity HTML Artifact (or open the standalone HTML file in a browser without starting background servers).
- Walk through the guided scenarios.
- Note any unexpected state or illegal transitions: *"Wait, why was the refund issued if the invoice was already cancelled?"*
- Those moments expose flaws in the **underlying concept**, which is the exact goal of the prototype.

### 5. Capture the Winner and Clean Up
1. **Absorb the Decision**: Extract the validated pure reducer/functions from the `<script>` tag and place them in your production codebase (`src/domain/...`).
2. **Preserve the Artifact**: Commit the complete single-file HTML demo to an isolated branch (`prototype/feature-name`) or attach it to the tracking issue.
3. **Clean Up**: Never ship the prototype HTML shell into production bundles.

---

## Anti-Patterns

| Anti-Pattern | Why It Fails | What to Do Instead |
| :--- | :--- | :--- |
| **Writing Unit Tests** | Tests slow down rapid exploration and solidify assumptions prematurely. | Don't write tests for throwaway spikes. Test the extracted code later using `/tdd`. |
| **Wiring to Real Databases** | Introduces setup friction, migrations, and network noise. | Keep state in memory. |
| **Coupling Logic to the DOM** | Mixing DOM manipulation with domain logic prevents clean extraction into production code. | Keep the logic function/reducer completely pure; let the UI shell call it. |
| **Reaching for Frameworks** | Requiring `npm install` or a dev server prevents instant sharing with non-developers. | Keep it in a single plain HTML file. |
| **Speculative Generalization** | Adding configuration flags for hypothetical future features wastes the spike. | Answer only the single question at hand. |
