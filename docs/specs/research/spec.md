# Spec: Thesis-Antithesis Fact Verification & Bounded Citation Engine

Domain: research
Status: ready-for-agent

## Context & Motivation
Technical research under the `/research` skill serves as a vital upstream feeder for specification synthesis (`/to-spec`), throwaway spikes (`/prototype`), and architectural grilling (`/grill-with-docs`). However, single-agent fact-finding suffers from four compounding architectural failure modes:

1. **Confirmation Bias & Stale Documentation Traps**:
   When prompted with a technical question, an isolated single-stage agent frequently anchors on the first matching tutorial or outdated documentation page, failing to cross-examine whether the API has been superseded, renamed, or deprecated in newer releases.
2. **Hallucinated Host Project Compatibility**:
   Single-stage researchers evaluate documentation in an abstract vacuum without inspecting the host repository's runtime environment or package manifests (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`). Consequently, research notes often recommend libraries requiring language features or runtime versions incompatible with the host project (e.g., proposing Node 22 APIs for a project constrained to Node 18 LTS).
3. **Broken or Uncompiled Code Snippets**:
   Code snippets included in research notes often contain broken syntax, invalid type definitions, or unverified import paths. When downstream agents consume these notes during `/to-spec` or `/implement`, broken snippets trigger compiler failures and unnecessary debugging cycles.
4. **Primary Session Context Bloat**:
   Dumping raw documentation excerpts, extensive web scrapes, and multi-page research narratives directly into the primary conversation window floods the token budget, accelerating premature auto-compaction and degrading reasoning during subsequent planning phases.

Codified in [ADR 0046](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0046-thesis-antithesis-fact-verification-and-bounded-citation-engine.md) and aligned with the swarm paradigms of [ADR 0031](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md), [ADR 0034](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0034-adversarial-spec-auditor-and-seam-verification.md), and [ADR 0038](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0038-three-stage-ephemeral-bug-isolator-and-falsification-engine.md), this specification establishes the **Two-Stage Thesis-Antithesis Boost Swarm**, **Physical Dependency Grounding Protocol**, **Snippet Compilation & Sanity Gate**, **Bounded Citation Output Invariant**, **Pipeline Coordinator Double-Verification Gate**, and **Pluggable Discovery Provider** within `/research`. The primary conversation thread acts strictly as a lean Pipeline Coordinator delegating heavy fact-finding and adversarial cross-examination across pristine ephemeral subagents, ensuring zero monolithic browsing in the primary session, bounded chat summaries ($\le 3$ bullet points), and verifiable on-disk research notes.

## Requirements
### Requirement: Two-Stage Ephemeral Boost Swarm Orchestration
The `/research` execution engine and primary Pipeline Coordinator MUST orchestrate a dialectical Two-Stage Ephemeral Boost Swarm, decoupling technical research into an initial Stage 1 Thesis Builder (`primary-researcher`) and an adversarial Stage 2 Adversarial Fact-Checker (`primary-researcher`) executing in an isolated context window with zero monolithic research in the primary session.

#### Scenario: [SWARM-01] Two-stage ephemeral research swarm dispatch and execution
- GIVEN a technical research query or API inquiry received in the primary session
- WHEN the operator invokes `/research <query>` without flags
- THEN the primary session assumes the Pipeline Coordinator persona
- AND the coordinator dispatches Stage 1 Primary Fact-Finder (`primary-researcher`, `Role: "Primary Fact-Finder"`, `Workspace: "inherit"`, `Model: "flash"`) in an isolated subagent context
- AND the Stage 1 worker traces technical assertions to Tier 1 and Tier 2 primary sources and persists an initial thesis buffer to `.scratch/research/<slug>.stage1.md`
- AND upon receiving the completion message from Stage 1, the coordinator dispatches Stage 2 Adversarial Fact-Checker as a separate subagent with a pristine context window containing 0 prior conversational tokens
- AND the primary chat session context window remains lean (< 15,000 tokens), preventing premature auto-compaction

#### Scenario: [SWARM-02] Standardized Three-Tag Worker Handoff Contract across stages
- GIVEN Stage 1 has persisted the initial thesis draft to `.scratch/research/<slug>.stage1.md`
- WHEN the coordinator dispatches the Stage 2 Adversarial Fact-Checker
- THEN the coordinator formats the subagent prompt strictly adhering to the Three-Tag Contract enclosing `<original_task>`, `<prior_attempt>`, and `<instructions>`
- AND the `<original_task>` block specifies the original research question and constraints
- AND the `<prior_attempt>` block contains the disk path `.scratch/research/<slug>.stage1.md` and an excerpt of the Stage 1 thesis claims
- AND the `<instructions>` block directs Stage 2 to probe for deprecations, breaking changes, inspect local repository manifests, and write the finalized report to `.scratch/research/<slug>.md`
- AND the handoff passes explicit disk paths without dumping raw web scrapes or intermediate tool logs into the chat transcript

#### Scenario: [ERR-SWARM-01] Prohibition of primary session monolithic browsing and context saturation
- GIVEN the primary session is in the Pipeline Coordinator persona handling `/research`
- WHEN the query requires reading multiple web pages or documentation trees
- THEN the coordinator is strictly barred from calling `search_web`, `read_url_content`, or executing monolithic research directly in the primary session
- AND the coordinator delegates all external reading legwork to ephemeral subagents
- AND if a monolithic browsing attempt is initiated, the coordinator self-correction guard halts the call and routes execution to Stage 1 subagent dispatch

#### Scenario: [ERR-SWARM-02] Malformed handoff payload rejection and missing stage 1 buffer handling
- GIVEN Stage 1 reports completion but `.scratch/research/<slug>.stage1.md` is missing on disk or empty
- WHEN the coordinator prepares to dispatch Stage 2
- THEN the coordinator validates the existence and non-zero byte size of `.scratch/research/<slug>.stage1.md`
- AND the coordinator intercepts the missing payload error before calling `invoke_subagent`
- AND the coordinator aborts Stage 2 dispatch, logs `STAGE1_BUFFER_MISSING`, and prompts Stage 1 for buffer regeneration

#### Scenario: [ERR-SWARM-03] Strict prohibition of cross-stage subagent conversation reuse ([EPHM-02])
- GIVEN Stage 1 (`primary-researcher`) has concluded and returned its thesis buffer path
- WHEN the coordinator advances to Stage 2 (Adversarial Fact-Checker)
- THEN the coordinator is strictly prohibited from sending instructions via `send_message` to the Stage 1 conversation ID
- AND the coordinator invokes a new subagent instance via `invoke_subagent` with a fresh conversation ID and empty conversational memory
- AND if a cross-stage `send_message` attempt is detected, the runtime halts the operation citing invariant `[EPHM-02]`

#### Scenario: [EDGE-SWARM-01] Stage 1 inquiry unresolvable or contradictory source deadlock escalation
- GIVEN a research inquiry where official Tier 1 documentation contradicts itself across versions or vendor pages
- WHEN Stage 1 attempts to reconcile the authoritative truth
- THEN Stage 1 documents the conflicting primary source claims with exact URLs in `.scratch/research/<slug>.stage1.md`
- AND Stage 2 ingests the conflicting evidence, conducts a targeted adversarial cross-check against repository issues or changelogs, and annotates the divergence in `## Invalidation & Antithesis Audit`
- AND the finalized note marks the finding confidence as Medium with explicit rationale for developer review

#### Scenario: [ERR-SWARM-04] Graceful disk write failure handling on protected or exhausted scratch partition
- GIVEN Stage 1 attempts to persist `.scratch/research/<slug>.stage1.md`
- WHEN the `.scratch/research/` target directory is read-only, permissions are denied, or the filesystem runs out of disk space
- THEN the subagent catches the filesystem I/O exception
- AND the subagent logs `SCRATCH_WRITE_ERROR` with path and error details
- AND the subagent reports the I/O failure cleanly to the coordinator via `send_message` without crashing or entering an unhandled loop
- AND the coordinator halts the swarm, alerting the operator to inspect scratch disk permissions

#### Scenario: [EDGE-SWARM-02] Concurrent swarm isolation and unique staging buffer locking
- GIVEN multiple research queries dispatched concurrently by parallel coordinators or multi-agent tasks
- WHEN concurrent research swarms execute in the same repository workspace
- THEN each swarm instance operates with a distinct subagent conversation ID and slug-scoped buffer paths (`.scratch/research/<slug>-<id>.stage1.md`)
- AND file writes use atomic replacement or isolated naming to prevent race conditions or cross-talk between parallel research threads
- AND each coordinator receives and double-verifies only its designated research note

### Requirement: Mandatory Physical Dependency Grounding
The Stage 2 Adversarial Fact-Checker subagent and grounding engine MUST physically inspect local repository dependency manifests via `read_file` to evaluate whether researched APIs, language versions, and library primitives are compatible with the host project's runtime environment before finalizing recommendations.

#### Scenario: [GROUND-01] Physical inspection of host package manifests and version compatibility validation
- GIVEN the host repository contains one or more dependency manifests (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`)
- WHEN the Stage 2 Adversarial Fact-Checker executes its audit
- THEN the worker physically reads the relevant manifest file using `read_file`
- AND the worker cross-references the researched library, target API version, and minimum runtime requirements against the versions declared in the manifest
- AND the worker records the verified compatibility status in the `## Invalidation & Antithesis Audit` and `## Caveats, Constraints & Breaking Changes` sections of `.scratch/research/<slug>.md`

#### Scenario: [GROUND-02] Conflicting dependency primitive and duplicate capability detection
- GIVEN the host project manifest already declares an equivalent utility or architectural primitive (e.g. existing `zod` schema validator when research evaluates `valibot`, or existing `jose` when research evaluates `jsonwebtoken`)
- WHEN Stage 2 evaluates the researched solution against the host environment
- THEN the worker identifies the redundant architectural primitive or version collision
- AND the worker records a duplicate capability warning in the research note
- AND the worker provides an architectural trade-off analysis between adopting the new dependency versus leveraging the pre-installed workspace primitive

#### Scenario: [ERR-GROUND-01] Detection and quarantine of incompatible language runtime constraints
- GIVEN the host repository specifies a runtime constraint (e.g., `"node": ">=18.0.0 <19.0.0"` in `package.json` or `target-version = "py310"` in `pyproject.toml`)
- WHEN the Stage 1 thesis recommends an API or library requiring a higher runtime (e.g., Node 22 native fetch features or Python 3.12 type parameter syntax)
- THEN Stage 2 detects the runtime version incompatibility during physical manifest inspection
- AND Stage 2 flags the claim as invalid for the active repository in `## Invalidation & Antithesis Audit`
- AND Stage 2 provides an adapted alternative or polyfill compatible with the host project's declared runtime

#### Scenario: [EDGE-GROUND-01] Greenfield or polyglot repository without standard root manifests
- GIVEN a greenfield repository or isolated directory without standard package manifests at the workspace root
- WHEN Stage 2 attempts physical dependency grounding
- THEN the worker searches parent directories and subdirectories for nested project roots
- AND if no manifest is discovered, the worker logs `NO_LOCAL_MANIFEST_DETECTED` in the audit notes
- AND the worker explicitly states in the research note that version compatibility is ungrounded and requires verification when project manifests are initialized

#### Scenario: [ERR-GROUND-02] Incompatible peer dependency collision and pinned lockfile conflict detection
- GIVEN the host repository contains a lockfile (`package-lock.json`, `poetry.lock`, or `Cargo.lock`) with pinned dependency versions
- WHEN Stage 2 evaluates a researched third-party library whose peer dependencies strictly require an incompatible major or minor version of an existing locked package
- THEN Stage 2 detects the peer dependency version collision during physical lockfile inspection
- AND Stage 2 flags the collision with exact version mismatch details in `## Invalidation & Antithesis Audit`
- AND Stage 2 downgrades the recommendation confidence and provides migration alternatives that avoid breaking existing locked dependencies

### Requirement: Code Snippet Compilation & Sanity Gate
The research engine and citation validator MUST enforce strict syntax and typing validation on all code snippets within research notes, requiring unverified or theoretical code examples to be explicitly tagged with `[UNVERIFIED_SNIPPET]` or `[THEORETICAL]`.

#### Scenario: [SNIP-01] Syntax verification and typing validation for supported polyglot snippets
- GIVEN a research note containing code blocks in supported languages (TypeScript, JavaScript, Python, Go, Rust)
- WHEN the Stage 2 Adversarial Fact-Checker audits the code snippets
- THEN the worker inspects each snippet for valid syntax, proper imports, and conforming type annotations
- AND if the snippet exercises public APIs documented in Tier 1 sources with known signatures, the worker verifies signature conformity
- AND the worker includes the validated snippet in `## Technical Findings & Verified Behavior` without unverified warning tags

#### Scenario: [SNIP-02] Explicit mandatory tagging for unverified and theoretical snippets
- GIVEN a code snippet where the underlying library types or runtime compiler cannot be verified against physical host manifests or authoritative source definitions
- WHEN the research note is drafted or finalized
- THEN the authoring subagent MUST prefix the code block or its introductory header with `[UNVERIFIED_SNIPPET]` or `[THEORETICAL]`
- AND the snippet MUST include a comment explaining the unverified assumption (e.g., theoretical API syntax from upcoming draft specification)
- AND downstream consumers are alerted that the snippet requires isolated prototyping before specification synthesis

#### Scenario: [ERR-SNIP-01] Invalidation and correction of Stage 1 broken snippets in Stage 2 audit
- GIVEN Stage 1 produces a code snippet containing invalid syntax, hallucinated methods, or deprecated API calls
- WHEN the Stage 2 Adversarial Fact-Checker audits the snippet
- THEN Stage 2 identifies the syntactic defect or deprecated invocation
- AND Stage 2 logs the invalid snippet and root failure reason in `## Invalidation & Antithesis Audit`
- AND Stage 2 replaces the broken snippet in `## Technical Findings & Verified Behavior` with the corrected, working Tier 1 verified implementation

#### Scenario: [EDGE-SNIP-01] Multi-language polyglot snippet blocks in single research note
- GIVEN a research investigation comparing multi-language implementations (e.g. comparing Rust and TypeScript boundary serialization)
- WHEN snippets in multiple distinct programming languages are included in the same note
- THEN each snippet block MUST be declared with its explicit language identifier (` ```typescript `, ` ```rust `, ` ```python `, ` ```go `)
- AND each block MUST be individually validated or tagged with `[UNVERIFIED_SNIPPET]` or `[THEORETICAL]` according to its respective language syntax rules

#### Scenario: [ERR-SNIP-02] Rejection of malformed code fences and unparseable syntax blocks
- GIVEN a draft research note containing unclosed markdown code fences, malformed triple-backtick delimiters, or syntactically invalid code blocks lacking syntax tags
- WHEN the Stage 2 Adversarial Fact-Checker or validator parses the note
- THEN the parsing engine detects the malformed code fence delimiter or unparseable snippet syntax
- AND Stage 2 rejects the malformed snippet block, logging `MALFORMED_CODE_FENCE`
- AND Stage 2 normalizes the code block delimiters to standard 3-backtick or 4-backtick fences with valid language identifiers before finalizing `.scratch/research/<slug>.md`

### Requirement: Bounded Citation Note Schema & Citation Table
The research engine MUST persist finalized research findings to an on-disk Markdown report at `.scratch/research/<slug>.md` conforming strictly to the Bounded Citation Note schema, pairing every technical assertion with an authoritative Tier 1 or Tier 2 citation, recording an Invalidation & Antithesis Audit section, and capping primary chat transcript output to $\le 3$ bullet points.

#### Scenario: [NOTE-01] Complete Bounded Citation Note schema structure and citation table persistence
- GIVEN a completed research investigation under `/research`
- WHEN the finalized note is written to `.scratch/research/<slug>.md`
- THEN the document MUST contain a top-level `# Research Note: <Topic Title>` header
- AND the document MUST contain a metadata block with Date, Target Framework/Library, and Status
- AND the document MUST contain `## Executive Summary` capped at $\le 3$ concise sentences providing the direct answer
- AND the document MUST contain `## Technical Findings & Verified Behavior` with structured sections and code blocks
- AND the document MUST contain `## Citation & Evidence Table` pairing every technical assertion with Primary Source, Exact URL Anchor, and Source Tier
- AND the document MUST contain `## Invalidation & Antithesis Audit` detailing Stage 2 challenges, overturned claims, and verified facts
- AND the document MUST contain `## Caveats, Constraints & Breaking Changes` and `## Recommended Next Step`

#### Scenario: [NOTE-02] Primary chat summary output strictly bounded to $\le 3$ high-impact bullet points
- GIVEN the Stage 2 worker has written the finalized note to `.scratch/research/<slug>.md`
- WHEN the Pipeline Coordinator reports the findings in the primary session chat transcript
- THEN the coordinator output is strictly capped at $\le 3$ concise bullet points summarizing the core factual conclusion
- AND the output includes a clickable `file://` link to the on-disk note
- AND the output includes the recommended copy-pasteable next-phase command (`/to-spec`, `/prototype`, or `/grill-with-docs`)
- AND raw documentation excerpts, multi-paragraph prose, and scraped markdown are strictly barred from the chat transcript

#### Scenario: [ERR-NOTE-01] Strict ban on untrusted Tier 3 secondary sources without Tier 1 verification
- GIVEN a candidate research claim supported solely by an untrusted Tier 3 domain (e.g. Medium, Dev.to, ad-heavy tutorial blog, or unverified Reddit/forum thread)
- WHEN the researcher gathers evidence for the Citation & Evidence Table
- THEN the subagent is strictly prohibited from citing the Tier 3 source as authoritative proof
- AND the subagent MUST locate the underlying Tier 1 official documentation or GitHub source commit that establishes the fact
- AND if no Tier 1 or Tier 2 source can be discovered, the claim MUST NOT be asserted as verified and MUST be logged under Caveats as unverified

#### Scenario: [EDGE-NOTE-01] Slug collision prevention and incremental research note versioning
- GIVEN an existing research note already exists at `.scratch/research/<slug>.md` from a previous session
- WHEN a new research query produces the same topic slug
- THEN the research engine checks for the existing file on disk
- AND if the query represents an updated investigation of the same topic, the engine creates an incremental revision (e.g. `.scratch/research/<slug>-v2.md` or archives the previous note to `.scratch/research/archive/`)
- AND the coordinator alerts the operator of the previous note reference without silently overwriting unreviewed historical research

#### Scenario: [ERR-NOTE-02] Rejection of malformed frontmatter metadata and missing citation table columns
- GIVEN a research note where the frontmatter metadata block is unparseable or `## Citation & Evidence Table` omits mandatory column headers (`Primary Source`, `Exact URL Anchor`, `Source Tier`)
- WHEN the note is parsed by the mechanical schema validator
- THEN the validator rejects the note, outputting `SCHEMA_VIOLATION_MISSING_COLUMNS` or `INVALID_FRONTMATTER`
- AND Stage 2 intercepts the validation rejection and repairs the table columns and frontmatter structure in-place before handoff to the coordinator

### Requirement: Pipeline Coordinator Double-Verification Gate
The Pipeline Coordinator in the primary session MUST execute an empirical Double-Verification Gate against the finalized research note on disk before concluding the turn under the Recommend-and-Stop invariant.

#### Scenario: [GATE-01] Autonomous on-disk research note structure and citation verification
- GIVEN Stage 2 has reported completion via `send_message` with note path `.scratch/research/<slug>.md`
- WHEN the Pipeline Coordinator receives the completion signal
- THEN the coordinator does NOT assume completion solely from the subagent's message
- AND the coordinator executes `./scripts/verify-research.sh --validate .scratch/research/<slug>.md`
- AND the coordinator confirms that the note physically exists, contains all mandatory schema sections, possesses at least one valid Tier 1 or Tier 2 citation, and has clean snippet tags
- AND the verification command exits with status code 0

#### Scenario: [GATE-02] Recommend-and-Stop phase boundary enforcement and downstream routing
- GIVEN the Double-Verification Gate has passed with exit code 0
- WHEN the coordinator prepares its turn response
- THEN the coordinator outputs the $\le 3$ bullet point summary, the note file link, and recommends the appropriate downstream phase (`/to-spec` or `/prototype`)
- AND the coordinator concludes its turn immediately under the Recommend-and-Stop invariant
- AND the coordinator is strictly barred from modifying production source code, editing test files, or executing subsequent phase workflows autonomously

#### Scenario: [ERR-GATE-01] Double-Verification Gate rejection on missing file or malformed schema
- GIVEN a completed subagent message reporting a note path, but the file is missing from disk or fails `./scripts/verify-research.sh`
- WHEN the coordinator runs the Double-Verification Gate
- THEN the verification script exits with a non-zero status code and outputs specific validation errors
- AND the coordinator rejects the completion, logs `RESEARCH_NOTE_VERIFICATION_FAILED`, and re-dispatches Stage 2 with targeted error feedback
- AND the coordinator does NOT emit the completion summary until verification passes

#### Scenario: [ERR-GATE-02] Remediation circuit breaker on repeated verification failure
- GIVEN Stage 2 remediation has been dispatched following a verification failure
- WHEN Stage 2 fails verification a second consecutive time (`fixLoopCount >= 2`)
- THEN the coordinator activates the research remediation circuit breaker
- AND the coordinator halts automated retries, logs `RESEARCH_CIRCUIT_BREAKER_TRIGGERED`, and presents the raw validation errors to the operator
- AND the coordinator requests operator guidance under Recommend-and-Stop rather than entering an infinite retry loop

#### Scenario: [EDGE-GATE-01] Idempotent Double-Verification Gate re-execution on updated research notes
- GIVEN a previously verified research note at `.scratch/research/<slug>.md` that has been updated or refreshed with new findings
- WHEN the coordinator re-runs `./scripts/verify-research.sh --validate .scratch/research/<slug>.md`
- THEN the Double-Verification Gate executes idempotently without stale cache interference or false negatives
- AND the gate re-evaluates all citations, snippet tags, and schema sections from disk HEAD
- AND the verification command exits with status code 0, confirming the updated note is valid

### Requirement: Pluggable Discovery Provider & Neural Search Acceleration
The research discovery subsystem MUST implement a pluggable discovery provider architecture that defaults to zero-dependency native Antigravity primitives (`search_web`, `read_url_content`) with HTTP 304 conditional cache acceleration, while activating opt-in neural search backends when environment discovery tokens are detected, preserving canonical Tier 1/2 source gating across all transports.

#### Scenario: [PROV-01] Default zero-dependency native tool transport with HTTP 304 cache acceleration
- GIVEN an environment without external search API keys (`EXA_API_KEY` and `CONTEXT7_TOKEN` are unset)
- WHEN a research subagent performs fact-finding
- THEN the discovery layer routes all queries through native Antigravity primitives (`search_web`, `read_url_content`)
- AND fetch requests are intercepted by `hooks/research-cache.sh` computing URL SHA-256 hashes and issuing HTTP conditional requests with `If-None-Match`
- AND if the remote server responds with HTTP 304 Not Modified, the cached body is returned with exit code 2, conserving tokens and bypassing external downloads
- AND zero external subscription tokens or dependencies are required

#### Scenario: [PROV-02] Opt-in neural search acceleration via semantic discovery provider
- GIVEN `EXA_API_KEY` or `CONTEXT7_TOKEN` is present in the execution environment
- WHEN the research discovery subsystem is invoked
- THEN `scripts/internal/search_provider.py` activates the neural discovery transport adapter
- AND the adapter routes initial query sweeps through neural embeddings, enabling semantic filtering, direct Markdown content extraction, and suppression of SEO content farms
- AND candidate URLs are returned to the research subagent for primary source extraction

#### Scenario: [ERR-PROV-01] Graceful degradation to native transport on neural provider failure
- GIVEN `EXA_API_KEY` or `CONTEXT7_TOKEN` is set, but the external API endpoint times out, returns HTTP 401/429, or experiences network failure
- WHEN `scripts/internal/search_provider.py` executes a search query
- THEN the provider intercepts the external error without crashing
- AND the provider logs `NEURAL_DISCOVERY_FALLBACK` with failure details
- AND the provider automatically degrades to the native Antigravity tool transport (`search_web`), allowing research to proceed seamlessly

#### Scenario: [EDGE-PROV-01] Preservation of strict source hierarchy gating regardless of search transport
- GIVEN search results returned by either the native transport or neural discovery provider
- WHEN candidate sources are evaluated for citation in the research note
- THEN all results MUST be evaluated against the strict source hierarchy rules
- AND any domain not qualifying as Tier 1 (canonical docs, specs, official GitHub) or Tier 2 (maintainer release notes) is filtered out or flagged for verification
- AND the search transport is treated strictly as an untrusted retrieval mechanism, never as an authority on source trustworthiness

#### Scenario: [ERR-PROV-02] Discovery provider network timeout and transient connection retry backoff
- GIVEN a research subagent performing discovery via either native tools or neural adapter
- WHEN the network connection experiences transient packet loss, DNS resolution failure, or HTTP socket timeout (> 10s)
- THEN the discovery provider catches the connection timeout without throwing an unhandled exception
- AND the provider executes up to 2 retry attempts with exponential backoff (1s, 2s)
- AND if all retries fail, the provider logs `NETWORK_DISCOVERY_TIMEOUT` and surfaces an actionable unreachable-source warning to the research worker

#### Scenario: [EDGE-PROV-02] Stale cache revalidation and corrupted cache entry recovery
- GIVEN an existing cache file in `.scratch/cache/<hash>.json` that contains corrupted or truncated JSON data
- WHEN `hooks/research-cache.sh` inspects the cache entry during URL fetch interception
- THEN the hook handles the JSON parse exception gracefully without failing the tool call
- AND the hook evicts the corrupted cache file from `.scratch/cache/`
- AND the hook executes a fresh HTTP request, stores the new valid body and ETag in `.scratch/cache/<hash>.json`, and exits with code 0

### Requirement: Direct Research Escape Hatch (`--direct`)
The `/research` skill MUST support a `--direct` operational escape hatch for low-risk factual lookups, single-parameter clarifications, and CLI syntax checks, executing a single-stage fact-finding subagent directly to `.scratch/research/<slug>.md` while bypassing the Stage 2 adversarial audit.

#### Scenario: [DIRECT-01] Single-stage direct research execution for low-risk queries
- GIVEN a low-risk factual inquiry (e.g. verifying CLI command flags or checking an API parameter name)
- WHEN the operator invokes `/research <query> --direct`
- THEN the Pipeline Coordinator skips the Stage 2 Adversarial Fact-Checker dispatch
- AND the coordinator dispatches only Stage 1 (`primary-researcher`, `Role: "Primary Fact-Finder"`, `Model: "flash"`)
- AND Stage 1 writes the finalized cited research note directly to `.scratch/research/<slug>.md`
- AND the note records that Stage 2 was bypassed under the `--direct` escape hatch

#### Scenario: [DIRECT-02] Snippet tagging and Tier 1/2 citation preservation under direct mode
- GIVEN `/research` is executed with the `--direct` flag
- WHEN the Stage 1 subagent drafts `.scratch/research/<slug>.md`
- THEN all code snippets MUST still adhere to the Snippet Compilation & Sanity Gate, requiring `[UNVERIFIED_SNIPPET]` or `[THEORETICAL]` tags if not verified
- AND the Citation & Evidence Table MUST still contain $\ge 1$ Tier 1 or Tier 2 authoritative citation
- AND the Pipeline Coordinator MUST still execute the Double-Verification Gate before concluding under Recommend-and-Stop

#### Scenario: [ERR-DIRECT-01] Prohibition of direct mode bypass on architectural or dependency decisions
- GIVEN an inquiry involving major library selection, security-critical authentication primitives, or complex architectural trade-offs
- WHEN the operator attempts to invoke `/research` with `--direct`
- THEN the coordinator issues a prominent warning that `--direct` bypasses adversarial dependency grounding and deprecation audits
- AND the coordinator recommends running the full two-stage swarm while still permitting the operator to proceed if explicitly confirmed

#### Scenario: [EDGE-DIRECT-01] Ambiguous source escalation from direct mode to full boost swarm
- GIVEN `/research <query> --direct` is invoked for what appeared to be a simple API lookup
- WHEN Stage 1 discovers that authoritative Tier 1 sources are contradictory, major versions have diverging behaviors, or project compatibility cannot be ascertained
- THEN Stage 1 documents the ambiguity and explicitly sets `Escalation-Recommended: true` in the note metadata
- AND the coordinator reports the finding in chat, advising the operator that `--direct` is insufficient and recommending a full Two-Stage Swarm re-run

### Requirement: Subagent Orchestration Integration & Trigger D Governance
The Antigravity subagent orchestration subsystem MUST govern research delegation through Trigger D in `rules/orchestration/trigger-d-f-research-and-spikes.md`, enforcing bounded subagent execution, read-only tool confinement, zero recursive subagent nesting, and clean conversation isolation.

#### Scenario: [ORCH-01] Automatic Trigger D activation on external dependency or API ambiguity
- GIVEN the primary session detects that an upcoming planning, specification, or implementation decision depends on external third-party library behavior or unfamiliar APIs
- WHEN the decision point is reached during `/grill-with-docs`, `/wayfinder`, or `/to-spec`
- THEN the agent automatically triggers Trigger D (External Fact-Finding & API Discovery)
- AND the agent pauses the active discussion, formulates a bounded research question, and dispatches the research swarm
- AND upon research swarm completion, the agent resumes the parent workflow with cited empirical findings

#### Scenario: [ORCH-02] Confinement to read-only tools and structural ban on recursive subagent spawning
- GIVEN a `primary-researcher` subagent dispatched under Trigger D
- WHEN the subagent inspects its available toolset
- THEN the subagent is provisioned strictly with read-only tools (`read_file`, `read_url_content`, `search_web`, `write_file` confined to `.scratch/research/`, and `send_message`)
- AND the subagent is strictly deprived of `invoke_subagent`, `define_subagent`, and general write access to production directories
- AND recursive subagent spawning loops are physically eliminated by tool configuration

#### Scenario: [ERR-ORCH-01] Violation detection on recursive subagent invocation or unauthorized tool access
- GIVEN a research subagent that attempts to invoke a subagent or edit production source files outside `.scratch/`
- WHEN the tool execution is evaluated
- THEN the Antigravity runtime or tool policy blocks the invocation with a permission violation
- AND the subagent reports the constraint error and completes its task within its authorized read-only boundaries

#### Scenario: [EDGE-ORCH-01] Subagent execution timeout handling and clean resource teardown
- GIVEN a `primary-researcher` subagent dispatched under Trigger D that exceeds execution timeout or token limit
- WHEN the subagent process hangs or fails to return a completion message within the bounded deadline
- THEN the coordinator terminates the subagent task cleanly via task management primitives
- AND the coordinator checks `.scratch/research/` for any partial findings buffer already persisted to disk
- AND the coordinator alerts the operator of the subagent timeout while preserving any gathered citations for human inspection

### Requirement: Mechanical Research Note Validator CLI & Integrity Suite
The codebase MUST provide a zero-dependency mechanical research note validator CLI (`scripts/verify-research.sh` backed by `scripts/internal/verify_research.py`) integrated into the plugin verification suite (`scripts/verify-plugin-integrity.sh`) that validates on-disk research notes for schema completeness, Tier 1/2 citation compliance, snippet tagging, and manifest grounding evidence.

#### Scenario: [CLI-01] CLI verification of compliant research note exiting with code 0
- GIVEN a valid research note at `.scratch/research/<slug>.md` containing all required headers, $\ge 1$ Tier 1/2 citation, properly tagged or verified snippets, and an Invalidation & Antithesis Audit section
- WHEN the operator or coordinator executes `./scripts/verify-research.sh --validate .scratch/research/<slug>.md`
- THEN the validator parses the note AST using Python 3 stdlib without external packages
- AND the validator asserts schema conformance, verifies citation URLs format, validates snippet tags, and checks grounding records
- AND the command outputs a clean validation report and exits with status code 0

#### Scenario: [CLI-02] Integration of research note verification into plugin integrity suite
- GIVEN the plugin integrity test suite executed via `./scripts/verify-plugin-integrity.sh`
- WHEN the integrity suite executes
- THEN the integrity test invokes `scripts/internal/verify_research.py` in self-test mode
- AND the self-test verifies that compliant notes pass and malformed notes fail deterministically
- AND the integrity suite confirms the presence and executable permissions of `scripts/verify-research.sh`

#### Scenario: [ERR-CLI-01] CLI detection and diagnostic error reporting for missing sections or uncited claims
- GIVEN a research note missing `## Invalidation & Antithesis Audit`, lacking `## Citation & Evidence Table`, or containing an `## Executive Summary` exceeding 3 sentences
- WHEN `./scripts/verify-research.sh --validate <path>` is executed
- THEN the validator detects the schema violations
- AND the validator outputs specific, actionable diagnostic error messages identifying the exact missing sections or formatting violations
- AND the command exits with non-zero exit code 1

#### Scenario: [ERR-CLI-02] CLI rejection of unverified untagged code snippets
- GIVEN a research note containing code blocks in supported languages without either verified API references or mandatory `[UNVERIFIED_SNIPPET]` / `[THEORETICAL]` tags
- WHEN `./scripts/verify-research.sh --validate <path> --strict` is executed
- THEN the validator parses the code block tokens and preceding headings
- AND the validator flags each untagged unverified code snippet with an error
- AND the validator rejects the note with exit code 1, reporting `UNTAGGED_UNVERIFIED_SNIPPET`

#### Scenario: [ERR-CLI-03] CLI rejection on malformed citation table markdown or invalid metadata block
- GIVEN a research note where the `## Citation & Evidence Table` has invalid markdown pipe delimiters, missing required header rows, or unparseable URL anchors
- WHEN `./scripts/verify-research.sh --validate <path>` is executed
- THEN the validator flags the malformed table structure with line numbers and specific formatting errors
- AND the command exits with non-zero status code 1, reporting `MALFORMED_CITATION_TABLE`
- AND the validator provides an example of the required table schema in the error output

#### Scenario: [EDGE-CLI-01] Idempotent CLI re-validation with structured JSON output flag
- GIVEN a valid or invalid research note evaluated by external automation or CI pipelines
- WHEN `./scripts/verify-research.sh --validate <path> --json` is executed
- THEN the validator outputs a strictly formatted JSON payload with keys `valid`, `errors`, `warnings`, `citation_count`, `tier_breakdown`, and `snippets_verified`
- AND the command returns exit code 0 when valid or exit code 1 when invalid
- AND the JSON output is machine-readable on stdout with diagnostic errors isolated from stdout
