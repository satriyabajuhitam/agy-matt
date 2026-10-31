#!/usr/bin/env python3
"""
scripts/internal/verify_architecture_workspace.py
Core execution engine and validator for the Architecture Workspace Contract.
Enforces on-disk directory structure encapsulation under .scratch/architecture/<module-slug>/,
prohibits repository root or source tree contamination, and enforces ADR 0035 Brain UI write deprecation.
Zero third-party dependencies; implements [DISK-01] and [DISK-03].
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

ARCHETYPE_VARIANT_A = "variant-a"
ARCHETYPE_VARIANT_B = "variant-b"
ARCHETYPE_VARIANT_C = "variant-c"

ARCHETYPE_ALIASES: dict[str, str] = {
    "variant-a": ARCHETYPE_VARIANT_A,
    "minimalist": ARCHETYPE_VARIANT_A,
    "minimalist-deep-module": ARCHETYPE_VARIANT_A,
    "variant-b": ARCHETYPE_VARIANT_B,
    "extensible": ARCHETYPE_VARIANT_B,
    "extensible-builder": ARCHETYPE_VARIANT_B,
    "composable-pipeline": ARCHETYPE_VARIANT_B,
    "variant-c": ARCHETYPE_VARIANT_C,
    "common-path": ARCHETYPE_VARIANT_C,
    "common-path-zero-config": ARCHETYPE_VARIANT_C,
}

ARCHETYPE_METADATA: dict[str, dict[str, str]] = {
    ARCHETYPE_VARIANT_A: {
        "name": "Variant A (Minimalist Deep Module)",
        "file_name": "variant-a.md",
        "focus": "1–2 entry points, maximum encapsulation, hides internal state machines, coordination, and private complexity behind a simple seam.",
        "anti_patterns": "Avoid shallow passthrough wrappers, leaky state, or excessive config parameters.",
    },
    ARCHETYPE_VARIANT_B: {
        "name": "Variant B (Extensible Builder / Composable Pipeline)",
        "file_name": "variant-b.md",
        "focus": "Fluent builders, composable stages, pluggable middleware, and ports & adapters open for caller extension while maintaining cohesive depth.",
        "anti_patterns": "Avoid fragmented layers where callers must assemble 10 tiny pieces just to perform standard actions.",
    },
    ARCHETYPE_VARIANT_C: {
        "name": "Variant C (Common-Path Zero-Config)",
        "file_name": "variant-c.md",
        "focus": "Single-function convenience entry point with sensible opinionated defaults for 90% of callers, layered cleanly over an underlying deep engine.",
        "anti_patterns": "Avoid rigid interfaces that cannot accommodate customized options or force edge cases into awkward workarounds.",
    },
}


class ArchitectureWorkspaceError(RuntimeError, ValueError):
    """Raised when an architecture workspace contract violation occurs ([DISK-01], [DISK-03])."""

    def __init__(self, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class ArchitectureWorkspaceResult(tuple):
    """
    Structured outcome of validate_workspace_contract.
    Subclasses 2-tuple (is_valid, errors) for backward compatibility with tuple unpacking,
    while exposing structured attributes.
    """

    is_valid: bool
    errors: list[str]
    workspace: Path | None
    proposals_dir: Path | None
    critiques_dir: Path | None

    def __new__(
        cls,
        is_valid: bool,
        errors: list[str],
        workspace: Path | None = None,
        proposals_dir: Path | None = None,
        critiques_dir: Path | None = None,
    ) -> ArchitectureWorkspaceResult:
        inst = super().__new__(cls, (is_valid, errors))
        inst.is_valid = is_valid
        inst.errors = errors
        inst.workspace = workspace
        inst.proposals_dir = proposals_dir
        inst.critiques_dir = critiques_dir
        return inst


def validate_module_slug(module_slug: str) -> str:
    """
    Validates and normalizes module slug for architecture workspace paths ([DISK-01]).
    Rejects path traversal (e.g. '../'), empty strings, and non-kebab-case characters.
    """
    if not isinstance(module_slug, str):
        raise ArchitectureWorkspaceError(f"Invalid module slug type: {type(module_slug).__name__}. Must be string.")

    cleaned_slug = module_slug.strip()
    if not cleaned_slug:
        raise ArchitectureWorkspaceError("Module slug cannot be empty or whitespace only.")

    if "/" in cleaned_slug or "\\" in cleaned_slug or ".." in cleaned_slug:
        raise ArchitectureWorkspaceError(
            f"Path traversal characters or separators detected in module slug '{module_slug}'."
        )

    if not SLUG_PATTERN.match(cleaned_slug):
        raise ArchitectureWorkspaceError(
            f"Invalid module slug format '{module_slug}'. Must be lowercase kebab-case (e.g. 'order-pipeline')."
        )

    return cleaned_slug


def get_architecture_workspace_dir(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
) -> Path:
    """
    Derives authoritative workspace directory path for a given module slug.
    """
    cleaned_slug = validate_module_slug(module_slug)
    if base_dir is not None:
        return (Path(base_dir).resolve() / cleaned_slug).resolve()
    root = Path(repo_root).resolve()
    return (root / ".scratch" / "architecture" / cleaned_slug).resolve()


def init_architecture_workspace(
    repo_root: Path | str,
    module_slug: str,
    base_dir: Path | None = None,
) -> dict[str, Path]:
    """
    Initializes on-disk workspace directory structure for the Design It Twice swarm ([DISK-01]).
    Creates .scratch/architecture/<module-slug>/ with proposals/ and critiques/ subdirectories.
    """
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)

    try:
        ws_dir.mkdir(parents=True, exist_ok=True)
        proposals_dir = ws_dir / "proposals"
        critiques_dir = ws_dir / "critiques"
        proposals_dir.mkdir(parents=True, exist_ok=True)
        critiques_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ArchitectureWorkspaceError(
            f"Failed to initialize architecture workspace at '{ws_dir}': {e}",
            exit_code=1,
        ) from e

    return {
        "workspace": ws_dir,
        "proposals": ws_dir / "proposals",
        "critiques": ws_dir / "critiques",
        "debate_matrix": ws_dir / "debate-matrix.md",
        "migration_assessment": ws_dir / "migration-assessment.md",
        "report_html": ws_dir / "report.html",
    }


def validate_workspace_paths(
    repo_root: Path | str,
    module_slug: str,
    paths: Sequence[Path | str],
    base_dir: Path | None = None,
) -> bool:
    """
    Asserts that all referenced artifact paths reside strictly within the workspace directory ([DISK-01]).
    Prohibits writes to repository root or source tree (src/).
    """
    root = Path(repo_root).resolve()
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    src_dir = (root / "src").resolve()

    for item in paths:
        path = Path(item).resolve()

        if path.is_relative_to(ws_dir):
            continue

        if path.is_relative_to(src_dir):
            raise ArchitectureWorkspaceError(
                f"Prohibited source tree write detected: '{path}'. "
                f"All architectural exploration artifacts must be encapsulated in '{ws_dir}' [DISK-01]."
            )

        if path.is_relative_to(root) and path.parent == root:
            raise ArchitectureWorkspaceError(
                f"Prohibited repository root write detected: '{path}'. "
                f"All architectural exploration artifacts must be encapsulated in '{ws_dir}' [DISK-01]."
            )

        raise ArchitectureWorkspaceError(
            f"Prohibited outside write detected: '{path}'. "
            f"Artifact must reside within workspace '{ws_dir}' [DISK-01]."
        )

    return True


def validate_workspace_contract(
    repo_root: Path | str,
    module_slug: str,
    paths_or_artifacts: Sequence[Path | str] | None = None,
    app_data_dir: Path | str | None = None,
    base_dir: Path | None = None,
) -> ArchitectureWorkspaceResult:
    """
    Validates complete Architecture Workspace Contract ([DISK-01], [DISK-03]).
    Checks directory structure, artifact containment, and verifies zero Brain UI leaks.
    """
    errors: list[str] = []
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    proposals_dir = ws_dir / "proposals"
    critiques_dir = ws_dir / "critiques"

    if not ws_dir.is_dir():
        errors.append(f"Workspace directory does not exist: {ws_dir}")
    if not proposals_dir.is_dir():
        errors.append(f"Proposals subdirectory does not exist: {proposals_dir}")
    if not critiques_dir.is_dir():
        errors.append(f"Critiques subdirectory does not exist: {critiques_dir}")

    # Validate file containment if artifacts supplied
    if paths_or_artifacts is not None:
        root = Path(repo_root).resolve()
        src_dir = (root / "src").resolve()
        for item in paths_or_artifacts:
            path = Path(item).resolve()
            if not path.is_relative_to(ws_dir):
                if path.is_relative_to(src_dir):
                    errors.append(f"Prohibited source tree artifact: {path}")
                elif path.is_relative_to(root):
                    errors.append(f"Prohibited repository root artifact: {path}")
                else:
                    errors.append(f"Prohibited outside artifact: {path}")

    # Enforce Brain UI artifact write deprecation ([DISK-03], ADR 0035)
    if app_data_dir is not None:
        brain_root = (Path(app_data_dir).resolve() / "brain").resolve()
        if brain_root.exists():
            brain_artifacts: list[Path] = []
            for root_dir, _, files in os.walk(brain_root):
                for file_name in files:
                    if file_name.endswith((".md", ".html", ".ast", ".json")):
                        brain_artifacts.append(Path(root_dir) / file_name)

            if brain_artifacts:
                first_leak = brain_artifacts[0]
                raise ArchitectureWorkspaceError(
                    f"Brain UI artifact write detected in '{first_leak}': "
                    f"violates ADR 0035 deprecation rules and [DISK-03]. "
                    f"Filesystem on disk ({ws_dir}) serves as sole authoritative source of truth."
                )

    is_valid = len(errors) == 0
    return ArchitectureWorkspaceResult(
        is_valid=is_valid,
        errors=errors,
        workspace=ws_dir if ws_dir.is_dir() else None,
        proposals_dir=proposals_dir if proposals_dir.is_dir() else None,
        critiques_dir=critiques_dir if critiques_dir.is_dir() else None,
    )


def write_workspace_artifact(
    repo_root: Path | str,
    module_slug: str,
    relative_path: Path | str,
    content: str,
    app_data_dir: Path | str | None = None,
    base_dir: Path | None = None,
) -> Path:
    """
    Safely writes an architectural artifact directly to the on-disk workspace ([DISK-01], [DISK-03]).
    Guarantees zero writes to repository root, source tree, or Brain UI directories.
    """
    ws_dir = get_architecture_workspace_dir(repo_root, module_slug, base_dir=base_dir)
    target_path = (ws_dir / relative_path).resolve()

    if not target_path.is_relative_to(ws_dir):
        raise ArchitectureWorkspaceError(
            f"Path traversal detected in relative_path '{relative_path}'. "
            f"Must resolve inside workspace '{ws_dir}'."
        )

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(content, encoding="utf-8")

    # Enforce zero writes to Brain UI
    if app_data_dir is not None:
        brain_root = (Path(app_data_dir).resolve() / "brain").resolve()
        if brain_root.exists():
            for root_dir, _, files in os.walk(brain_root):
                if files:
                    raise ArchitectureWorkspaceError(
                        f"Brain UI artifact write detected in '{root_dir}': "
                        f"violates ADR 0035 deprecation rules and [DISK-03]."
                    )

    return target_path


def normalize_archetype(archetype: str) -> str:
    """Normalizes and validates archetypal design variant identifier ([SWARM-01])."""
    if not isinstance(archetype, str):
        raise ArchitectureWorkspaceError(f"Invalid archetype type: {type(archetype).__name__}. Must be string.")
    cleaned = archetype.strip().lower()
    if cleaned not in ARCHETYPE_ALIASES:
        raise ArchitectureWorkspaceError(
            f"Unknown archetype '{archetype}'. Must be one of: {list(ARCHETYPE_ALIASES.keys())}."
        )
    return ARCHETYPE_ALIASES[cleaned]


def build_stage1_design_explorer_brief(
    repo_root: Path | str,
    module_slug: str,
    archetype: str,
    module_path: str | None = None,
    shared_notes_path: str | None = None,
) -> dict[str, Any]:
    """
    [SWARM-01] Generates Structured Subagent Brief for Stage 1 Architectural Design Explorer (design-explorer)
    with pristine context window (0 prior tokens), Workspace: 'inherit', Model: 'pro',
    and targeted Archetypal Design Brief (Variant A, B, or C) exploring the problem space independently.
    """
    cleaned_slug = validate_module_slug(module_slug)
    canonical_archetype = normalize_archetype(archetype)
    meta = ARCHETYPE_METADATA[canonical_archetype]

    ws_dir = get_architecture_workspace_dir(repo_root, cleaned_slug)
    proposal_path = str((ws_dir / "proposals" / meta["file_name"]).resolve())
    rel_proposal_path = f".scratch/architecture/{cleaned_slug}/proposals/{meta['file_name']}"
    target_mod = module_path or f"src/{cleaned_slug.replace('-', '/')}.ts"

    prompt = f"""<role_and_objective>
Explore and author an independent interface architecture for module '{cleaned_slug}' adhering strictly to {meta['name']}.
Operate in complete isolation without seeing rival archetype briefs, and persist your complete 5-section proposal directly to disk at:
{rel_proposal_path}
</role_and_objective>

<context_pointers>
- Target Module Seam: {target_mod}
- Architecture Workspace: .scratch/architecture/{cleaned_slug}/
- Target Proposal File: {rel_proposal_path}
- Shared Notes: {shared_notes_path or f'.scratch/architecture/{cleaned_slug}/notes.md'}
</context_pointers>

<architectural_seam>
Archetype Focus: {meta['name']}
- Core Directive: {meta['focus']}
- Invariant & Boundary Discipline: {meta['anti_patterns']}
- Apply the Deletion Test: Ensure complexity concentrates behind this interface rather than dispersing across callers.
</architectural_seam>

<verification_gate>
Interface Validation:
1. Interface signatures must be valid TypeScript with zero `any` or blind type assertions.
2. Complete 5 required sections: Interface Signature, Caller Usage Example, Behind the Seam (Hidden Complexity), Adapter & Seam Strategy, and Architectural Trade-offs.
3. Write complete proposal directly to disk: {rel_proposal_path}
</verification_gate>

<strict_guardrails>
- Zero tolerance on `any` and blind type assertions (`as TargetType`).
- Parse boundaries with schemas (Zod/Valibot); use discriminated unions for state and errors.
- Independent Exploration: Do not attempt to read or reconcile rival proposals.
- Strict disk-only persistence: Persist proposal to {rel_proposal_path}; do not write to appDataDir/brain/.
- Prohibition of intermediate commits [PRUNE-01]: All files must remain in working tree without executing git commit.
- Anti-lazy truncation: Write complete, drop-in proposals with zero placeholder ellipses.
</strict_guardrails>

<completion_protocol>
Upon writing the complete proposal to {rel_proposal_path}, report stage completion via send_message:
{{
  "status": "COMPLETED",
  "phase": "PASS_1_PROPOSAL",
  "archetype": "{canonical_archetype}",
  "proposal_file": "{rel_proposal_path}",
  "key_advantage": "<1 sentence summarizing highest leverage point>",
  "key_drawback": "<1 sentence summarizing main architectural trade-off>"
}}
</completion_protocol>"""

    return {
        "TypeName": "design-explorer",
        "Role": "Architectural Design Explorer",
        "Model": "pro",
        "Workspace": "inherit",
        "prompt": prompt,
        "archetype": canonical_archetype,
        "target_proposal_path": proposal_path,
    }


def validate_ephemeral_conversation_isolation(
    stage_conversations: dict[int, Sequence[str]] | Sequence[tuple[int, Sequence[str]]],
) -> bool:
    """
    [SWARM-02] Validates that each stage dispatches fresh subagent instances with clean context windows (0 prior tokens).
    Strictly prohibits subagent conversation IDs from Stage 1 or prior stages from being reused via send_message
    in subsequent stages ([EPHM-02]).
    """
    if isinstance(stage_conversations, dict):
        stages = sorted(stage_conversations.items(), key=lambda x: x[0])
    else:
        stages = list(stage_conversations)

    seen_ids: dict[str, int] = {}

    for stage_num, conv_ids in stages:
        if not isinstance(stage_num, int) or stage_num < 1:
            raise ArchitectureWorkspaceError(f"Stage number must be positive integer, got {stage_num!r}")
        if not isinstance(conv_ids, (list, tuple)):
            raise ArchitectureWorkspaceError(
                f"Stage {stage_num} conversation IDs must be sequence, got {type(conv_ids).__name__}"
            )

        for cid in conv_ids:
            if not isinstance(cid, str) or not cid.strip():
                raise ArchitectureWorkspaceError(f"Stage {stage_num} contains invalid conversation ID: {cid!r}")
            clean_cid = cid.strip()
            if clean_cid in seen_ids:
                prior_stage = seen_ids[clean_cid]
                raise ArchitectureWorkspaceError(
                    f"[EPHM-02] Ephemeral context isolation violation: conversation ID '{clean_cid}' "
                    f"from Stage {prior_stage} was reused in Stage {stage_num}. "
                    "Each stage must dispatch fresh subagent instances with pristine context windows (0 prior tokens)."
                )
            seen_ids[clean_cid] = stage_num

    return True


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for standalone architecture workspace verification."""
    parser = argparse.ArgumentParser(
        description="Verify Architecture Workspace Contract on disk ([DISK-01], [DISK-03])."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="Repository root directory (defaults to current directory).",
    )
    parser.add_argument(
        "--module-slug",
        type=str,
        required=True,
        help="Module identifier slug (e.g. 'order-pipeline').",
    )
    parser.add_argument(
        "--check-brain",
        type=Path,
        default=None,
        help="Path to appDataDir to verify zero Brain UI leaks conforming to ADR 0035.",
    )

    args = parser.parse_args(argv)

    try:
        result = validate_workspace_contract(
            repo_root=args.root,
            module_slug=args.module_slug,
            app_data_dir=args.check_brain,
        )
        if not result.is_valid:
            print(f"ERROR: Architecture workspace contract validation failed for '{args.module_slug}':", file=sys.stderr)
            for err in result.errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        print(f"✓ Architecture workspace contract verified for '{args.module_slug}': {result.workspace}")
        return 0
    except ArchitectureWorkspaceError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return e.exit_code


if __name__ == "__main__":
    sys.exit(main())
