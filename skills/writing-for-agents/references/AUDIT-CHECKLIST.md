# Agent Document Audit Checklist

Use this 6-dimension audit checklist when authoring, reviewing, or refactoring documents consumed by AI agents (`SKILL.md`, `AGENTS.md`, `RULES.md`, runbooks, and prompt templates).

---

## Dimension 1: The Two Loads Balance

- [ ] **Context Pointer Pruning**: Is every always-loaded description (in frontmatter or `AGENTS.md`) front-loaded with the core leading word?
- [ ] **Trigger Disambiguation**: Does the pointer list distinct trigger branches rather than repeating synonyms for the same case?
- [ ] **Invocation Accuracy**: If a skill is only ever triggered manually by a human, is `disable-model-invocation: true` set to avoid wasting permanent context load?
- [ ] **Router Consolidation**: If user-invoked skills have multiplied, are they indexed under a single router skill rather than cluttering cognitive memory?

---

## Dimension 2: Progressive Disclosure & Co-Location

- [ ] **Information Hierarchy Ranking**: Are content types properly ranked?
  - Tier 1: In-file operational steps (what the agent executes in sequence).
  - Tier 2: In-file reference (rules and definitions consulted on demand).
  - Tier 3: Disclosed reference (deep reference pushed out to `references/` files).
- [ ] **Sprawl Prevention**: Is the primary file tight and scannable, or does reference sprawl bury the sequential steps?
- [ ] **Branching Test**: Is material that is only needed along specific execution branches pushed behind context pointers?
- [ ] **Co-Location Integrity**: Are a concept's definition, rules, and edge cases grouped together under a single heading, rather than fragmented across multiple sections?

---

## Dimension 3: Completion Criteria Sharpness

- [ ] **Anti-Premature Completion**: Does every step terminate on an explicit, verifiable completion condition rather than a vague bound (e.g. *"ensure understanding is reached"*)?
- [ ] **Empirical Checkability**: Can the agent unambiguously test whether the step is done (e.g. *"test command exits 0"*, *"tsc --noEmit / mypy --strict / go vet / cargo check returns zero errors"*)?
- [ ] **Exhaustiveness Bar (Demand)**: Does the criterion demand thorough legwork (e.g. *"every modified model accounted for"* rather than *"produce a list"*)?
- [ ] **Post-Completion Shielding**: If post-completion steps pull the agent to rush forward, are later steps hidden across a subagent boundary?

---

## Dimension 4: Leading Words vs Negation

- [ ] **Pretrained Concept Recruitment**: Does the document use dense, high-leverage leading words already rich in the model's pretraining (*tight*, *red-capable*, *tracer bullet*, *fog of war*, *load-bearing*)?
- [ ] **Elimination of Restatements**: Are multi-sentence descriptions collapsed into established leading tokens?
- [ ] **Positive Target Formulation**: Are instructions phrased positively describing what *to* do, rather than forbidding actions?
- [ ] **Elephant Guardrail Check**: If a negative prohibition exists ("Do not use X"), is it strictly paired with the positive replacement ("Use Y instead") to prevent the forbidden concept from dominating context?

---

## Dimension 5: Pruning & No-Ops Elimination

- [ ] **Single Source of Truth**: Does each architectural rule live in exactly one authoritative document?
- [ ] **Environment as Source of Truth**: Does the document avoid caching facts that the agent can inspect directly via the terminal (`package.json` scripts, directory layout, `--help` commands)?
- [ ] **No-Op Hunting**: Has every sentence been evaluated against the default model behavior? (If the agent would already do it by default, delete the sentence).
- [ ] **Sediment Purging**: Have stale historical layers, obsolete warnings, and defensive rules from past resolved bugs been deleted?

---

## Dimension 6: Antigravity Platform Hygiene & Strict Validation

- [ ] **24,000-Byte Body Ceiling**: Are all `SKILL.md`, `agents/*.md`, and `rules/*.md` bodies strictly `< 24,000` bytes (targeting `<= 16 KB` for skills and `<= 18 KB` for agents)?
- [ ] **1-Level Rules & `trigger:` Frontmatter**: Do all rules live 1 level deep in `rules/*.md` with valid `trigger:` (`always_on`, `model_decision`, `glob` with `globs:`, or `manual`)?
- [ ] **Canonical Tool & Model Policy**: Are canonical Antigravity tool names (`read_file`, `edit_file`, `write_file`, `run_command`, `send_message`, `invoke_subagent`) used throughout, with deprecated tool aliases, legacy `Model:` pins, and personal/host paths absent, and `model: inherit` on subagents?
- [ ] **Strict CLI Gate**: Does `agy plugin validate --strict` exit `0` with zero warnings or errors?
