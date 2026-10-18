# Repository Constraints & Quality Gates

This document defines the non-negotiable quality floor, machine-verifiable numerical thresholds, and expiring exceptions for this project. Enforced automatically by the Adaptive Quality Gate (`scripts/adaptive-gate.sh`) on agent termination (`Stop` lifecycle hook).

---

## Floor Rules

The following invariants represent the project's non-negotiable quality baseline. Any PR or agent turn violating these rules is rejected:

1. **Ban on New Compiler Suppressions**: Never introduce `@ts-ignore`, `@ts-nocheck`, or blind type assertions (`as unknown as TargetType`). Strict type inference and schema boundaries are mandatory.
2. **Ban on New Linter Suppressions**: Never introduce `eslint-disable`, `biome-ignore`, or equivalent inline rule bypasses to make CI pass.
3. **Ban on Empty Stubs & Placeholders**: Never commit empty function stubs, unhandled `todo()`, ellipsis comments (`// ... existing code ...`), or mocked interfaces without working implementations.
4. **Ban on Deleted or Skipped Tests**: Never delete existing tests, downgrade assertions, or mark tests with `.skip()` or `.only()` to mask regressions or simulate green builds.
5. **Strict Boundary Validation**: External data entering the application (HTTP request bodies, URL search params, environment variables, filesystem I/O) must be validated via schema parsers (e.g., Zod) rather than unconstrained `any`.

---

## Numerical Thresholds

The following machine-verifiable commands are executed dynamically during quality gate enforcement. All commands must succeed with exit code 0:

| Dimension | Target Value | Verification Command | Notes |
| :--- | :--- | :--- | :--- |
| Type Safety | 0 errors | `tsc --noEmit` | Project-wide strict TypeScript compiler check |
| Lint & Formatting | 0 warnings/errors | `npm run lint` | Static analysis and style guide conformance |
| Secret Scanning | 0 credentials | `gitleaks detect --redact` | Scan staged git diff for leaked tokens or credentials |
| Test Coverage | >= 80% coverage | `npm run test:coverage` | Branch and statement test coverage floor |
| Security Vulnerabilities | 0 high/critical | `npm audit --audit-level=high` | Dependency audit for known CVEs |

---

## Expiring Exceptions

Temporary exemptions to floor rules or numerical thresholds must be explicitly recorded below with an owner, rationale, and a strict ISO-8601 expiration date. The Adaptive Quality Gate automatically rejects builds if an exception's expiration date has elapsed:

| ID | Dimension | Rationale | Expiration Date | Owner | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| EXP-001 | Test Coverage | Legacy reporting module pending refactor under Track 3 | 2026-12-31 | @core-team | Active |

### Exception Management Protocol
- **No Indefinite Exceptions**: All exceptions must include a realistic expiration date ($\le 90$ days from authoring).
- **Hard Gate on Expiry**: If `today > Expiration Date`, the Adaptive Quality Gate fails immediately until the exception is resolved or formally renegotiated.
- **Ratcheting Invariant**: When an exception is resolved, it must be removed from this table. Lowering quality bars permanently is prohibited.
