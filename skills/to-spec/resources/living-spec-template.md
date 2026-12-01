# Living System Specification Template

Use this canonical template when authoring baseline specifications for greenfield domains via `/to-spec` where no existing specification (`docs/specs/<domain>/spec.md`) exists yet.

---

```markdown
# Spec: {Domain or System Name}

Domain: {domain-slug}
Status: ready-for-agent

## Context & Motivation
{Describe the domain responsibility, system architecture context, and core business problem solved by this domain.}

## Requirements

### Requirement: {Primary Requirement Name}
The {module} MUST {state the clear, unambiguous behavioral guarantee}.

#### Scenario: [{TAG-ID}] {Primary Behavioral Scenario}
- GIVEN {precondition or system initial state}
- WHEN {action, invocation, or event occurs}
- THEN {observable result or external behavioral assertion}
- AND {optional secondary assertion}

### Requirement: {Secondary Requirement Name}
The {module} MUST {state the secondary behavioral guarantee}.

#### Scenario: [{TAG-ID}] {Secondary Behavioral Scenario}
- GIVEN {precondition or system initial state}
- WHEN {action, invocation, or event occurs}
- THEN {observable result or external behavioral assertion}
```

---

## Authoring Rules & Guidelines

1. **Greenfield Domain Creation**:
   - Activate this template whenever `docs/specs/<domain>/spec.md` does not yet exist.
   - Outputs an authoritative, permanent baseline living specification for the domain.

2. **Permanent Behavioral Contract (Tier 3 Invariant)**:
   - Once merged, living specifications in `docs/specs/<domain>/spec.md` become permanent behavioral contracts.
   - Future changes to this domain cannot break or silently alter these requirements without an explicit Brownfield Delta Specification (`# Spec Delta:`).

3. **Strict BDD Scenario Grammar**:
   - Every requirement in `## Requirements` must define one or more explicit scenarios.
   - Every scenario heading must follow `#### Scenario: [{TAG-ID}] {Scenario Name}`.
   - Every scenario must include ordered `GIVEN`, `WHEN`, and `THEN` bullet steps.

4. **Validation Gate**:
   - Validate syntax and completeness before publishing or task slicing:
     ```bash
     .agents/plugins/agy-matt/scripts/agy-matt spec validate <path_to_spec> --strict
     ```
