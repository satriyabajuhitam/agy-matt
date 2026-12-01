# Delta Specification Template

Use this canonical template when authoring brownfield modifications via `/to-spec` where an existing living specification (`docs/specs/<domain>/spec.md`) already exists.

---

```markdown
# Spec Delta: {Feature Title}

Target Domain: {domain-slug}
Target Spec: docs/specs/{domain-slug}/spec.md
Status: ready-for-agent

## Context & Motivation
{Describe the business driver, architectural motivation, or problem requiring this delta. Highlight why the existing living specification is being modified.}

## ADDED Requirements

### Requirement: {New Requirement Name}
The {module} MUST {state the clear, unambiguous behavioral guarantee}.

#### Scenario: [{TAG-ID}] {Scenario Name}
- GIVEN {precondition or system initial state}
- WHEN {action, invocation, or event occurs}
- THEN {observable result or external behavioral assertion}
- AND {optional secondary assertion}

## MODIFIED Requirements

### Requirement: {Existing Requirement Name}
The {module} SHALL {state the updated behavioral guarantee replacing or amending previous behavior}.

#### Scenario: [{TAG-ID}] {Updated or New Scenario Name}
- GIVEN {precondition or system initial state}
- WHEN {action, invocation, or event occurs}
- THEN {observable updated result}

## REMOVED Requirements

### Requirement: {Obsolete Requirement Name}
{Provide clear deprecation rationale explaining why this requirement is being removed. Detail the expected scope of dead code and tests to be pruned in downstream Ticket 01 [PRUNE].}
```

---

## Authoring Rules & Guidelines

1. **Brownfield Delta Activation**:
   - Activate this template whenever `docs/specs/<domain>/spec.md` exists for the target domain.
   - Do NOT rewrite or restate unchanged baseline requirements from the living spec. Focus exclusively on the delta.

2. **Additive Scenario Merging Invariant**:
   - In `## MODIFIED Requirements`, specify only the scenarios being added or changed.
   - The reconciliation engine (`.agents/plugins/agy-matt/scripts/agy-matt spec reconcile`) preserves all unmentioned preexisting scenarios from the living specification.
   - Never omit existing scenarios to represent deletions. Requirements and scenarios are deleted exclusively via `## REMOVED Requirements`.

3. **Strict BDD Scenario Grammar**:
   - Every requirement in `## ADDED Requirements` and `## MODIFIED Requirements` must have at least one scenario.
   - Every scenario heading must follow `#### Scenario: [{TAG-ID}] {Scenario Name}`.
   - Every scenario must include ordered `GIVEN`, `WHEN`, and `THEN` bullet steps.

4. **Validation Gate**:
   - Validate syntax and completeness before task deconstruction:
     ```bash
     .agents/plugins/agy-matt/scripts/agy-matt spec validate <path_to_spec> --strict
     ```
