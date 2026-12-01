# ADR 0003: Generative UI, Visual Report Presets, and Local Report Preview Server

## Status
Accepted — Calibrated by [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md) (local HTTP preview server retired in favor of native `generative_ui` / HTML Artifacts)

## Context
The `agy-matt` plugin includes visual engineering skills—notably `/improve-codebase-architecture` (which surveys shallow modules and proposes deepening opportunities) and `/prototype` (which builds rapid logic and UI throwaway spikes). However:
1. Visual reports were previously generated with ad-hoc styling and direct CDN dependencies without standard semantic design tokens or offline fallback stylesheets.
2. In remote Linux/WSL2 development environments, presenting visual reports merely as filesystem paths (`file:///...`) creates friction because user browsers running on host operating systems (e.g., Windows/macOS) cannot always seamlessly resolve internal WSL2 file paths or open them without manual path translations.
3. Adding Node/npm-based preview servers (such as `vite` or `serve`) would violate the plugin's core invariant: remaining a 100% standalone, zero-dependency Antigravity plugin without `package.json` or `node_modules`.

## Decision
1. **Zero-Dependency Report Preview Server (`scripts/serve-report.sh`)**:
   We implement a lightweight local HTTP preview server CLI backed by a Python 3 stdlib runner (`scripts/internal/report_server.py`).
   - **Port Allocation**: Dynamically defaults to port `4173` with automatic scanning for the next available port if occupied.
   - **Network Binding**: Binds to `0.0.0.0` (with `http://localhost:<port>/...` output) ensuring seamless accessibility across WSL2, host Windows/macOS browsers, and LAN environments.
   - **Clickable Terminal URL**: Formats and prints a prominent, clickable `http://localhost:<port>/<report>.html` URL in stdout.
   - **Cross-Platform Browser Launcher**: Enables automatic browser launching via cross-platform openers (`wslview`, `explorer.exe`, `xdg-open`, `open`) when invoked by agents, with a `--no-open` flag for headless/CI environments.
   - **Server Lifecycle**: Enforces a default 10-minute (600s) idle timeout to prevent orphaned background processes, while supporting `--timeout <seconds>`, `--no-timeout` for extended review sessions, and `--daemon` mode for automated agent test runs.
2. **Storage Convention (`.scratch/reports/` & `.scratch/prototypes/`)**:
   Generated HTML reports and prototype outputs are standardized under git-ignored `.scratch/reports/` and `.scratch/prototypes/` directories, keeping the workspace root pristine while providing persistent session access.
3. **Standardized Visual Report Preset (`templates/report-template.html`)**:
   We provide a production-ready, responsive HTML template featuring:
   - Side-by-side Before/After architectural comparison cards with embedded Mermaid.js diagrams.
   - Ousterhout module depth criteria badges (`Strong`, `Worth exploring`, `Speculative`) and architectural category tags (`in-process`, `local-substitutable`, `ports & adapters`).
   - Dual-mode theming (Light and Dark) driven by semantic design tokens.
4. **Design Token Specification (`templates/report-tokens.css`)**:
   We establish a canonical design token stylesheet declaring semantic CSS custom properties for surfaces, borders, text contrast, seams, and leakage indicators. The stylesheet acts as an offline-first fallback and aligns with Antigravity Generative UI conventions.
5. **Floating Prototype Switcher Preset (`templates/prototype-switcher.html`)**:
   We provide a zero-dependency, vanilla HTML/JS floating variant switcher bar that can be injected into any static HTML spike or logic demo, driving structural variants via query parameters (`?variant=A|B|C`).

## Consequences
- **Instant Browser Access**: Users can inspect architectural reports in their host browser with a single click or automatic launch, eliminating WSL2 path translation barriers.
- **Zero Ecosystem Bloat**: Requires zero npm packages or build pipelines, preserving the repository's strict zero-dependency invariant.
- **Consistent Visual Language**: All architectural deepening proposals and interactive spikes share an authoritative, high-contrast visual design standard.
