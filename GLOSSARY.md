# agy-matt Domain Glossary

Authoritative domain language and concepts for the `agy-matt` Antigravity Plugin and its autonomous engineering operating system.

## Language

**Mechanical Integrity**:
Automated, deterministic verification guaranteeing that all plugin components (skills, subagents, rules, manifest, hooks) conform to structural, syntactic, and referential constraints prior to deployment or commit.
_Avoid_: Build test, linting pass

**Plugin Integrity Validator**:
The deterministic, zero-dependency validation suite (`scripts/verify-plugin-integrity.sh`) responsible for enforcing schema conformance, manifest synchronization, and internal link integrity.
_Avoid_: Linter, test runner

**Manifest Synchronization**:
The structural and referential alignment between declared plugin manifest metadata (`plugin.json` schema and `suggestedPrompts`) and the physical filesystem discovery roots (`skills/`, `agents/`, `rules/`), ensuring zero orphaned references or missing discovery targets.
_Avoid_: Manifest registration, schema binding

**Internal Link Integrity**:
Referential completeness of relative markdown file paths and section anchors across repository documentation and skill assets without external network queries.
_Avoid_: Dead link check, web crawler

**Strict Naming Invariant**:
The structural validation rule requiring that a skill's or subagent's declared `name` in YAML frontmatter exactly matches its filesystem identifier (`skills/<slug>/` or `agents/<slug>.md`).
_Avoid_: Name convention, directory mapping

**Offline Link Verification**:
The practice of validating markdown relative paths and workspace-scoped file URIs strictly against local disk state without network calls or remote DNS resolution.
_Avoid_: Link crawling, remote validation

