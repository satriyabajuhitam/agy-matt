# UI Prototype Guide

A **UI Prototype** generates **three radically different UI variations** on a single route, switchable from a floating bottom bar (`?variant=A|B|C`).

Use this when the question is about **visual layout, component hierarchy, or user affordances**—when someone would otherwise spend days debating between vague mental mockups.

*(If the question is about business logic, data models, or state transitions, use [LOGIC.md](LOGIC.md) instead).*

---

## 1. The Two Sub-Shapes: Strongly Prefer Sub-Shape A

A UI prototype is much easier to evaluate when it is **grounded in the real application**: surrounded by the actual navigation, existing headers, real authentication state, and realistic data density.

### Sub-Shape A: Adjustment to an Existing Page (Preferred Default)
- Mount the variants on the **existing route**, switchable via the `?variant=` URL search parameter.
- All real data fetching, authentication, and layout chrome remain intact; **only the rendered component subtree changes**.
- If prototyping a new widget or section that belongs inside an existing page (e.g. a new analytics card in the dashboard or a new step in settings), it is still Sub-Shape A: mount the variants inside that host page.

### Sub-Shape B: A Standalone Throwaway Page (Last Resort Only)
- Use only when prototyping an entirely new top-level surface that genuinely has no existing host page.
- Create a throwaway route following the project's native routing conventions (e.g., `app/prototype-checkout/page.tsx` or `pages/prototype/checkout.tsx`).
- Name it clearly with `prototype` so it is impossible to confuse with production code.
- Mount the same floating switcher bar.

---

## 2. The 6-Step Execution Process

### 1. State the Question and Target 3 Variants
Default to **exactly 3 variants** (`A`, `B`, `C`). More than 5 introduces cognitive clutter and dilutes structural distinction.

Document the plan at the top of the file:
> *"Three variants of the Team Settings view, switchable via `?variant=`, mounted on `/settings/team`."*

### 2. Generate Radically Different Structural Variants
Create 3 separate component implementations (`VariantA`, `VariantB`, `VariantC`).
Hold each to these constraints:
- **Structurally Divergent**: Change the information hierarchy, reading pattern, or primary affordance:
  - *Variant A*: Dense data table with inline editing and keyboard shortcuts.
  - *Variant B*: Visual card grid with progressive disclosure modal drawers.
  - *Variant C*: Split master-detail pane with instant live preview.
- **Project Component Library**: Use the project's existing styling system (Tailwind CSS, shadcn/ui, Radix, CSS modules).
- **No Shared Layout Traps**: Avoid forcing all variants into a shared wrapper layout if that restricts structural freedom.

### 3. Wire the Variants via Route Switcher
Render the active variant based on the `?variant=` search parameter:

```tsx
// Example in Next.js / React Router
export default function TeamSettingsPage({ searchParams }: PageProps) {
  const currentVariant = searchParams.variant ?? 'A';
  const data = useTeamData();

  return (
    <div className="relative min-h-screen">
      {currentVariant === 'A' && <VariantA data={data} />}
      {currentVariant === 'B' && <VariantB data={data} />}
      {currentVariant === 'C' && <VariantC data={data} />}

      <PrototypeSwitcher
        variants={[
          { key: 'A', name: 'Dense Table' },
          { key: 'B', name: 'Card Grid' },
          { key: 'C', name: 'Split Pane' },
        ]}
        currentVariant={currentVariant}
      />
    </div>
  );
}
```

### 4. Deploy the Floating Switcher Bar
Use the pre-built [PrototypeSwitcher.tsx](../resources/PrototypeSwitcher.tsx) component.
Features:
- Fixed bottom-center floating pill with high visual contrast.
- Previous (`←`) and Next (`→`) cycle buttons with wrap-around.
- Keyboard arrow listener: pressing `←` or `→` cycles variants (automatically disabled when an `<input>` or `<textarea>` is focused).
- URL synchronization: updates search params cleanly so URLs are shareable.
- Production guard: automatically returns `null` when `process.env.NODE_ENV === 'production'`.

### 5. Present to Stakeholders
Share the route with stakeholders (`/settings/team?variant=A`).
Stakeholders can quickly toggle between options. The most valuable feedback is often hybrid synthesis:
> *"I love the density of Variant A's table, but I want Variant C's detail drawer."*

### 6. Absorb the Winner and Clean Up
Once a direction is chosen:
1. **Promote the Winner**: Refactor the chosen layout into clean, production-grade code with proper error handling and tests (via `/tdd`).
2. **Preserve the Spike**: Commit the 3 variants to a throwaway branch (`prototype/team-settings-variants`) or attach screenshots to the issue ticket.
3. **Purge Main**: Delete the losing variants and the `PrototypeSwitcher` import completely from the main branch.

---

## Anti-Patterns

| Anti-Pattern | Why It Fails | What to Do Instead |
| :--- | :--- | :--- |
| **Cosmetic-Only Variants** | Changing only accent colors or padding isn't prototyping—it's wallpaper. | Force structural differences: table vs cards vs split-pane vs wizard. |
| **Connecting to Real Mutations** | Wiring prototype buttons to real database writes risks corrupting test environments. | Use read-only data and mock client-side mutation stubs. The question is visual/interaction design, not backend durability. |
| **Promoting Directly to Production** | Prototype code intentionally skips edge-case handling and accessible ARIA attributes. | Treat the prototype as an architectural blueprint. Rebuild the winning structure cleanly with `/tdd`. |
| **Leaving Switchers in Main** | Unused variant components and prototype switchers left on `main` become stale dead code. | Delete losers immediately once the design decision is locked. |
