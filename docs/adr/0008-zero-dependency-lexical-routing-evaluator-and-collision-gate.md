# ADR 0008: Zero-Dependency Lexical Routing Evaluator & Collision Gate

## Status
Accepted

## Context
Following a comparative investigation of `addyosmani/agent-skills` (cataloging SDLC release gates, eval suites, and lexical collision gates), two structural reliability gaps were identified in the `agy-matt` ecosystem:
1. **Absence of Zero-Token Routing Verification**:
   While `agy-matt` possesses mechanical integrity validation (`scripts/verify-plugin-integrity.sh`) ensuring frontmatter and manifest validity, it lacked a deterministic mechanism to verify whether natural language user prompts correctly route to the expected skill without incurring costly LLM evaluation API overhead.
2. **Catalog Collision Risks Across Specialized Skills**:
   The `agy-matt` engineering suite contains 25 highly specialized skills with tightly related technical domains (e.g., `grilling` vs `grill-with-docs`, `implement` vs `implement-spec`, `tdd` vs `implement`). Without automated lexical overlap analysis, ambiguous or overlapping descriptions in `SKILL.md` frontmatter can cause model routing confusion or trigger cannibalization.

## Decision
We establish a zero-dependency lexical routing evaluation and collision detection engine implemented in pure Python 3 stdlib:

1. **Pure Python 3 TF-IDF Engine (`scripts/internal/verify_routing.py`)**:
   - Implemented strictly with Python standard library modules (`math`, `re`, `json`, `pathlib`) with zero third-party dependencies (`nltk`, `scikit-learn`, or Node.js).
   - Features lightweight tokenization, stop word stripping, and suffix stemming (`-ing`, `-ed`, `-es`, `-al`, doubling consonant collapse).
   - Implements $2\times$ term weighting for skill names relative to description tokens.
   - Calculates cosine similarity between normalized query vectors and skill corpus vectors.

2. **Standardized Evals Suite (`evals/cases/<skill-slug>.json`) & Pairwise Owner Assertions**:
   - Each skill declares a test specification mapping:
     - `trigger.positive`: Natural language prompts that MUST achieve Rank #1 routing for the target skill.
     - `trigger.negative`: Ambiguous prompts accompanied by a declared `owner` skill that MUST strictly outrank the target skill, preventing vacuous passes.
   - Enforces a $\ge 95\%$ Rank-1 threshold across all positive test cases.

3. **Mechanical Collision Gate**:
   - Calculates pairwise cosine similarities across all skill descriptions in `skills/*/SKILL.md`.
   - Thresholds:
     - **Warning ($\ge 0.50$)**: Diagnostic alert highlighting potential descriptive ambiguity.
     - **Error ($\ge 0.75$)**: Hard mechanical failure in `./scripts/verify-plugin-integrity.sh` that halts commit/CI and mandates distinctive prompt triggers.

4. **Integrated Execution Invariant**:
   - The lexical evaluator and collision gate are executed by default as an integral phase of `./scripts/verify-plugin-integrity.sh`, preserving an optional `--skip-routing` bypass flag for rapid local checks.

## Consequences
- **Instant Deterministic Verification**: Routing accuracy and catalog hygiene are verified in $<100\text{ms}$ during pre-commit and CI without external API tokens or network latency.
- **Permanent Prevention of Trigger Collisions**: Closely related skills are mathematically guarded against descriptive cannibalization.
- **Architectural Purity Preserved**: The plugin remains 100% standalone and decoupled, requiring only Python 3 and Bash.
