## Parent
Part of #{parent_issue_number}

**Status:** ready-for-agent
**Blocked by:** {List references to blocking issues, e.g., "#12, #14", or "None (Frontier - can start immediately)". Omit when set via native tracker dependency edges.}
**Context:** <spec_reference_or_url#Lxx-Lyy>
**Seam:** <path/to/file.ts#symbol_or_handler (Concrete public architectural seam: file path and exported symbol, class, or handler. Canonical owned-file ("Owns") target. Broad directories or ambiguous module paths are strictly prohibited.)>
**Must Not Touch:** {Comma-separated list of physical file paths owned by sibling active-frontier tickets to prevent boundary collisions during concurrent execution, or "None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)".}
**Verification:** <Targeted test command (e.g., npm test -- tests/<target>.test.ts -t "<scenario>" --bail 1; for Python prefer sandbox-native python3 -m unittest discover -s <dir> -p "test_*.py" -k "<tag>", .venv/bin/pytest <file> -k "<tag>" --maxfail=1, or python3 -m pytest <file> -k "<tag>" --maxfail=1; avoid bare uv run pytest—when uv is unavoidable, use UV_CACHE_DIR=/tmp/uv-cache uv run pytest <file> -k "<tag>" --maxfail=1). Broad repository test suites strictly prohibited.>
**Guardrails:** Follow TDD Red-Green-Refactor, zero any, no internal mocking, verify tsc --noEmit.
**Model Tier:** {Optional advisory hint (`fast | strong`; omit if unspecified): `fast` for standard vertical leaf slices (`Hydrogen`); `strong` for Foundation-First schema/migrations, Domain A/B attack surfaces, or complex concurrency/state-machine seams (`Neon` / `inherit`), subject to Coordinator High-Risk Floor and explicit operator override. Excluded or arbitrary values (`carbon`, `sonnet`, `opus`, or blank) are disallowed and fall back safely to Coordinator High-Risk Floor / default-`fast` heuristics.}

## What to build:
{Describe the end-to-end demonstrable behavior this ticket makes work, written from the user's perspective, not a layer-by-layer technical checklist.}

## Acceptance Criteria
- [ ] **[SCENARIO-01]**: {Observable Given/When/Then behavior criterion 1}
- [ ] **[SCENARIO-02]**: {Observable Given/When/Then behavior criterion 2 (Cohesive Slice Sizing: target 4–6 related scenarios per single-seam slice; split only across distinct seams, conflicting files, or context bounds)}

## Execution Notes
- Target Seam: {Specify the exact concrete architectural seam (path/to/file.ts#symbol) where external behavior will be tested. Broad directories prohibited.}
- Sizing: Cohesive Slice Sizing targeting 4–6 related Given/When/Then scenarios on a single seam/domain slice fitting completely within one clean context window (~150k token smart zone).

## Completion Protocol
1. Verify behavior with targeted test suite (`Verification` command above) asserting clean exit code 0.
2. Verify static typing and compiler integrity with zero errors.
3. Commit verified slice to Git HEAD (`git commit -m "feat(<scope>): <description>"`).
4. Resolve ticket on disk by executing: `.agents/plugins/agy-matt/scripts/agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>` (atomically marks ticket as `Status: resolved`, records verified commit, and synchronizes `.scratch/<feature-slug>/task-graph.md` on disk; manual markdown edits strictly prohibited).
5. Conclude turn with Recommend-and-Stop: emit a concise 2-line completion confirmation and advise the operator to report back to the Command Center (CC). Strictly prohibited from generating downstream ticket starter prompts.

