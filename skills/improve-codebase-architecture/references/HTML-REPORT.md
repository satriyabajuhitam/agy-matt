# HTML Report Format & Visual Patterns

[← Back to improve-codebase-architecture SKILL.md](../SKILL.md)

The architectural review report is rendered **primarily as an interactive Antigravity `generative_ui` / HTML Artifact** for direct in-editor inspection without starting a background HTTP preview server. When an offline static file is needed, save a single self-contained HTML file using [`templates/report-template.html`](../../../templates/report-template.html) and [`templates/report-tokens.css`](../../../templates/report-tokens.css) purely as static HTML reference.

Tailwind CSS and Mermaid are loaded via CDN. Hand-crafted CSS/SVG divs are mixed with Mermaid to prevent visual monotony.

---

## 1. Document Scaffold

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>Architecture Review: [Project Name]</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script type="module">
      import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
      mermaid.initialize({ startOnLoad: true, theme: "neutral", securityLevel: "loose" });
    </script>
    <style>
      .seam { stroke-dasharray: 4 4; }
      .leak { stroke: #dc2626; stroke-width: 2px; }
      .deep-module { background: linear-gradient(135deg, #0f172a, #1e293b); }
    </style>
  </head>
  <body class="bg-stone-50 text-slate-900 font-sans antialiased">
    <main class="max-w-5xl mx-auto px-6 py-12 space-y-12">
      <!-- 1. Header & Visual Legend -->
      <!-- 2. Candidate Cards Section -->
      <!-- 3. Top Recommendation Section -->
    </main>
  </body>
</html>
```

---

## 2. Header & Visual Legend

A compact, functional header showing the repo name, date, and visual legend:
- **Solid Box**: Module boundary.
- **Dashed Line**: Seam under test.
- **Red Line**: Leaking dependency or coupling across seams.
- **Thick Dark Box**: Deep module consolidation.

---

## 3. Candidate Card Structure

Every candidate is rendered in an `<article class="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-6">`:

1. **Title & Badges**:
   - Title: Action-oriented (e.g., *"Consolidate Order Intake Pipeline"*).
   - Recommendation Badge:
     - `Strong`: `bg-emerald-100 text-emerald-800`
     - `Worth exploring`: `bg-amber-100 text-amber-800`
     - `Speculative`: `bg-slate-100 text-slate-800`
   - Category Tag: `in-process`, `local-substitutable`, `ports & adapters`, `mock`.
2. **Files Affected**:
   - Monospaced chip list: `font-mono text-xs text-slate-600 bg-slate-50 px-2 py-1 rounded`.
3. **Before / After Diagram**:
   - Two columns (`grid grid-cols-1 md:grid-cols-2 gap-4`).
   - Left: Current shallow/leaking architecture.
   - Right: Proposed deepened module architecture.
4. **Summary & Wins**:
   - **Problem**: Exactly one sentence describing the pain point.
   - **Solution**: Exactly one sentence describing the consolidation.
   - **Wins**: $\le 6$ words per bullet in strict design vocabulary (*"locality: eliminates 3 shallow wrappers"*, *"tests hit one stable seam"*, *"pricing stops leaking across boundary"*).
5. **ADR Warning Callout** (if applicable):
   - Amber callout: `bg-amber-50 border-l-4 border-amber-500 p-4 text-xs`.

---

## 4. Visual Diagram Patterns

Mix patterns across candidates to fit the specific architectural friction:

### Pattern A: Mermaid Flowchart (Dependency & Leakage Graphs)
Best for call stacks and leaking dependencies:
```html
<div class="rounded-lg border border-slate-200 bg-white p-4">
  <div class="text-xs uppercase font-semibold text-slate-400 mb-2">Before: Leaking Call Stack</div>
  <pre class="mermaid">
    flowchart LR
      A[OrderController] --> B[OrderValidator]
      B --> C[OrderRepo]
      C -.leak.-> D[PricingClient]
      classDef leak stroke:#dc2626,stroke-width:2px;
      class C,D leak
  </pre>
</div>
```

### Pattern B: Hand-Built Deep Box (Consolidation)
Best for illustrating that multiple shallow files become internal functions inside one deep module:
```html
<div class="rounded-lg border border-slate-200 bg-white p-4 flex flex-col justify-center">
  <div class="text-xs uppercase font-semibold text-emerald-600 mb-2">After: Deep Intake Module</div>
  <div class="deep-module text-white rounded-lg p-5 border-2 border-slate-700 shadow-md">
    <div class="font-bold text-sm text-sky-400 uppercase tracking-wider mb-2">OrderIntake Module (Seam)</div>
    <div class="grid grid-cols-2 gap-2 text-xs text-slate-300">
      <div class="bg-slate-800 p-2 rounded border border-slate-700">Internal Validator</div>
      <div class="bg-slate-800 p-2 rounded border border-slate-700">Internal Pricing Logic</div>
      <div class="bg-slate-800 p-2 rounded border border-slate-700 col-span-2">Internal Persistence Adapter</div>
    </div>
  </div>
</div>
```

### Pattern C: Mass Diagram (Interface vs Implementation Surface)
Two stacked bars per module illustrating the ratio of interface to implementation:
- **Before (Shallow)**: Interface bar is almost as tall as implementation bar.
- **After (Deep)**: Interface bar is a thin sliver; implementation bar is tall.

---

## 5. Top Recommendation Section

Conclude the report with a focused, elevated card:
- Highest-leverage candidate headline.
- 2-sentence rationale on why this refactor unlocks the highest immediate testing velocity or AI-navigability.
- Anchor link to jump directly to the candidate card.
