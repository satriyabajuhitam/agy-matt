# Ready-to-Run Starter Prompts Reference

[← Back to ask-matt SKILL.md](../SKILL.md)

When routing to a downstream phase, prefer concise 1-line starter commands inside 4-backtick bash blocks from Command Center sessions (`[BIFUR-01]`, `[LEAN-CMD-01]`). When explicit context pointers are required, use the templates below.

---

## Brownfield Delta Specification Prompt

````markdown
```markdown
/to-spec --delta <domain>
Context: docs/specs/<domain>/spec.md#L1-L120
Target Domain: <domain>
Output: .scratch/<feature-slug>/spec.md
Instructions:
1. Inspect existing living specification at docs/specs/<domain>/spec.md.
2. Synthesize delta requirements into ## ADDED Requirements, ## MODIFIED Requirements, and ## REMOVED Requirements.
3. Enforce Additive Scenario Merging: preserve all unmentioned baseline Given/When/Then scenarios.
4. Verify highest architectural seams and define explicit [TAG-ID] scenario tags.
5. Publish to issue tracker with ready-for-agent label.
```
````

## Greenfield Specification Prompt

````markdown
```markdown
/to-spec <domain>
Context: Settled conversation decisions, GLOSSARY.md, docs/adr/
Output: docs/specs/<domain>/spec.md
Instructions:
1. Verify highest architectural seams for the new domain.
2. Author comprehensive Given/When/Then scenarios for all baseline requirements.
3. Establish Tier 3 Living System Specification and publish with ready-for-agent label.
```
````

## Single-Ticket Micro-Swarm Prompt

````markdown
```markdown
/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md
```
````
*(Workers automatically ingest `Context:`, `Seam:`, and `Verification:` metadata from the ticket file on disk.)*
