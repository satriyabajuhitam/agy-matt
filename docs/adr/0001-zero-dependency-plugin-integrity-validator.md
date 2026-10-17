# ADR 0001: Zero-Dependency Plugin Integrity Validator

## Context
The `agy-matt` repository packages 22 standalone engineering skills, 7 specialized subagents, and modular behavioral rules into an official Antigravity Plugin. The workspace is intentionally lightweight: it contains no `package.json`, `npm`, or `node_modules`. We require a robust, fast (<1s) mechanical integrity validator (`scripts/verify-plugin-integrity.sh`) capable of parsing YAML frontmatter, validating JSON schemas (`plugin.json`, `hooks.json`), verifying internal Markdown link integrity, and asserting manifest synchronization.

## Decision
We implement `scripts/verify-plugin-integrity.sh` as a POSIX-compliant Bash wrapper delegating structural parsing and link verification to an internal Python 3 Standard Library script (`scripts/internal/verify_integrity.py`). The script relies solely on Python's built-in modules (`pathlib`, `re`, `json`, `sys`) with zero third-party pip or npm dependencies. Link validation is strictly offline and scoped to local relative file paths and section anchors, bypassing external HTTP(S) network calls.

## Consequences
- **Portability**: The validator executes instantly in any Linux/macOS environment with Python 3 and Bash without running `npm install` or `pip install`.
- **Determinism**: Zero network dependency prevents CI/pre-commit flakiness or sandbox permission blocks.
- **Maintainability**: Complex multiline YAML parsing and regex link checking remain robust and maintainable compared to brittle Bash/sed/awk pipelines.
