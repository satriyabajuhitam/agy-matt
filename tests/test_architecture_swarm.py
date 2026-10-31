#!/usr/bin/env python3
"""
tests/test_architecture_swarm.py
Unit test suite for Track 39 / Ticket 01: Greenfield Test Suite & Architecture Workspace Validator.
Validates scenarios [DISK-01] and [DISK-03] in .scratch/boost-swarm-architecture/spec.md,
ADR 0039, and scripts/internal/verify_architecture_workspace.py.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import get_type_hints

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_architecture_workspace import (
    ARCHETYPE_VARIANT_A,
    ARCHETYPE_VARIANT_B,
    ARCHETYPE_VARIANT_C,
    ArchitectureWorkspaceError,
    ArchitectureWorkspaceResult,
    acquire_workspace_lock,
    build_stage1_design_explorer_brief,
    build_stage2_critique_brief,
    build_stage3_synthesis_brief,
    compile_debate_matrix,
    evict_stale_workspace,
    init_architecture_workspace,
    release_workspace_lock,
    render_report_html,
    validate_critique_content,
    validate_debate_matrix_content,
    validate_ephemeral_conversation_isolation,
    validate_workspace_concurrency,
    validate_workspace_contract,
    validate_workspace_paths,
    workspace_lock,
    write_workspace_artifact,
    SCOPE_1_SURVEY,
    SCOPE_2_TARGETED,
    SCOPE_3_DIRECT,
    ArchitectureScopeConfig,
    analyze_repository_churn,
    build_adr_offer_on_rejection,
    resolve_architecture_execution_scope,
    slugify_module_path,
    transition_survey_candidate_to_swarm,
    CallerCallSite,
    BlastRadiusScore,
    calculate_caller_blast_radius,
    scan_caller_references,
    generate_codemod_recipe,
    compile_migration_assessment,
    validate_migration_assessment_content,
    DoubleVerificationResult,
    execute_double_verification_gate,
    verify_tier1_artifacts,
    verify_tier2_interfaces,
    verify_tier3_depth_and_deletion,
    verify_tier4_preview_server,
    launch_preview_daemon,
    launch_preview_server,
    format_lean_summary,
    ROUTE_BROWNFIELD_DELTA,
    ROUTE_GREENFIELD_SPEC,
    ROUTE_STANDALONE_IMPLEMENT,
    DownstreamRouteRecommendation,
    resolve_downstream_route,
    validate_downstream_transition_preconditions,
    WorkspaceInitResult,
    WorkspaceConcurrencyResult,
    PreviewServerResult,
    SubagentBrief,
    Stage1DesignExplorerBrief,
    Stage2CritiqueBrief,
    Stage3SynthesisBrief,
    CallerCallSiteDict,
    ChurnHotspot,
    ChurnAnalysisResult,
    AdrOfferResult,
    WorkspaceLockData,
)
from scripts.internal.verify_integrity import ManifestValidator, ValidationError


class TestSWARMThreeStageArchitecturePipeline(unittest.TestCase):
    """
    Test suite validating the Three-Stage Ephemeral Architecture Swarm Pipeline ([SWARM-01], [SWARM-02]).
    Enforces parallel multi-archetype exploration (Stage 1), ephemeral context isolation ([EPHM-02]),
    and end-to-end swarm pipeline seam verification.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_swarm_pipeline_")
        self.repo_root = Path(self.temp_dir).resolve()
        self.skill_path = REPO_ROOT / "skills" / "improve-codebase-architecture" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/improve-codebase-architecture/SKILL.md must exist")
        self.skill_content = self.skill_path.read_text(encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_SWARM_01_multi_archetype_parallel_generation(self) -> None:
        """
        [SWARM-01]: GIVEN a module boundary selected for architectural deepening,
        WHEN the coordinator initiates Stage 1 of the Design It Twice swarm,
        THEN the coordinator dispatches 2 to 3 ephemeral design-explorer subagents concurrently (Workspace: 'inherit', Model: 'pro'),
        AND each subagent receives an explicit, contrasting Archetypal Design Brief (Variant A, B, C),
        AND each worker independently explores the problem space without seeing rival briefs,
        AND each worker persists a complete self-contained interface proposal to .scratch/architecture/<module-slug>/proposals/variant-[a|b|c].md.
        """
        content = self.skill_content

        # Verifies skill markdown contains [SWARM-01] and required invariants
        self.assertIn("[SWARM-01]", content)
        self.assertIn("Pipeline Coordinator", content)
        self.assertRegex(content, r"(?i)zero\s+monolithic\s+architecture|monolithic\s+interface\s+drafting.*?prohibited")
        self.assertIn("design-explorer", content)
        self.assertRegex(content, r'(?:\*\*)?Model(?:\*\*)?:\s*[`"]*pro[`"]*')
        self.assertRegex(content, r'(?:\*\*)?Workspace(?:\*\*)?:\s*[`"]*inherit[`"]*')

        # Multi-archetype contrasting briefs
        self.assertIn("Variant A", content)
        self.assertRegex(content, r"(?i)minimalist\s+deep\s+module")
        self.assertIn("Variant B", content)
        self.assertRegex(content, r"(?i)extensible\s+builder|composable\s+pipeline")
        self.assertIn("Variant C", content)
        self.assertRegex(content, r"(?i)common-path\s+zero-config")

        # Independent exploration and output file path
        self.assertRegex(content, r"(?i)without\s+seeing\s+rival\s+briefs|independently\s+explores")
        self.assertRegex(content, r"\.scratch/architecture/<module-slug>/proposals/variant-\[a\|b\|c\]\.md|\.scratch/architecture/.*?/proposals/variant-")

        # Programmatic helper verification: build_stage1_design_explorer_brief
        module_slug = "auth-session-manager"
        init_architecture_workspace(self.repo_root, module_slug)

        brief_a = build_stage1_design_explorer_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
            archetype=ARCHETYPE_VARIANT_A,
            module_path="src/auth/session.ts",
        )
        brief_b = build_stage1_design_explorer_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
            archetype=ARCHETYPE_VARIANT_B,
            module_path="src/auth/session.ts",
        )
        brief_c = build_stage1_design_explorer_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
            archetype=ARCHETYPE_VARIANT_C,
            module_path="src/auth/session.ts",
        )

        # Invocations must target design-explorer with pro model and inherit workspace
        for brief in [brief_a, brief_b, brief_c]:
            self.assertEqual(brief["TypeName"], "design-explorer")
            self.assertEqual(brief["Model"], "pro")
            self.assertEqual(brief["Workspace"], "inherit")
            self.assertEqual(brief["Role"], "Architectural Design Explorer")
            self.assertIn("<role_and_objective>", brief["prompt"])
            self.assertIn("<context_pointers>", brief["prompt"])
            self.assertIn("<architectural_seam>", brief["prompt"])
            self.assertIn("<verification_gate>", brief["prompt"])
            self.assertIn("<strict_guardrails>", brief["prompt"])
            self.assertIn("<completion_protocol>", brief["prompt"])

        # Targeted output paths
        self.assertTrue(brief_a["target_proposal_path"].endswith("variant-a.md"))
        self.assertTrue(brief_b["target_proposal_path"].endswith("variant-b.md"))
        self.assertTrue(brief_c["target_proposal_path"].endswith("variant-c.md"))

        # Contrasting archetypes without rival brief contamination
        self.assertIn("Minimalist Deep Module", brief_a["prompt"])
        self.assertNotIn("Extensible Builder", brief_a["prompt"])
        self.assertIn("Extensible Builder", brief_b["prompt"])
        self.assertNotIn("Minimalist Deep Module", brief_b["prompt"])
        self.assertIn("Common-Path Zero-Config", brief_c["prompt"])

        # Invalid archetype rejection
        with self.assertRaises(ArchitectureWorkspaceError):
            build_stage1_design_explorer_brief(
                repo_root=self.repo_root,
                module_slug=module_slug,
                archetype="unknown-variant",
            )

    def test_SWARM_02_ephemeral_context_isolation_and_clean_conversation_boundaries(self) -> None:
        """
        [SWARM-02]: GIVEN Stage 1 workers have completed their proposal writes,
        WHEN the coordinator advances to Stage 2 (Adversarial Cross-Examination) and Stage 3 (Synthesis),
        THEN each stage dispatches fresh subagent instances with clean context windows (0 prior tokens),
        AND subagent conversation IDs from Stage 1 are strictly prohibited from being reused via send_message in subsequent stages ([EPHM-02]),
        AND the primary coordinator chat context remains lean (< 15,000 tokens), preventing Antigravity auto-compaction amnesia.
        """
        content = self.skill_content

        # Verifies skill markdown contains [SWARM-02] and isolation invariants
        self.assertIn("[SWARM-02]", content)
        self.assertIn("[EPHM-02]", content)
        self.assertRegex(content, r"(?i)fresh\s+subagent\s+instances|clean\s+context\s+windows|0\s+prior\s+tokens")
        self.assertRegex(content, r"(?i)strictly\s+prohibited\s+from\s+being\s+reused|conversation\s+id\s+reuse\s+prohibited")
        self.assertRegex(content, r"(?i)15,?000\s+tokens|lean\s+context\s+window")

        # Programmatic helper verification: validate_ephemeral_conversation_isolation
        # Clean execution across 3 stages
        valid_stages = {
            1: ["conv-stage1-worker-a", "conv-stage1-worker-b", "conv-stage1-worker-c"],
            2: ["conv-stage2-critique-ab", "conv-stage2-critique-bc"],
            3: ["conv-stage3-synthesis"],
        }
        self.assertTrue(validate_ephemeral_conversation_isolation(valid_stages))

        # Reusing a Stage 1 conversation ID in Stage 2 must be rejected with ArchitectureWorkspaceError
        reused_in_stage2 = {
            1: ["conv-worker-alpha", "conv-worker-beta"],
            2: ["conv-worker-alpha", "conv-worker-gamma"],  # Reused conv-worker-alpha
            3: ["conv-worker-delta"],
        }
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_stage2:
            validate_ephemeral_conversation_isolation(reused_in_stage2)
        self.assertIn("[EPHM-02]", str(ctx_stage2.exception))
        self.assertIn("conv-worker-alpha", str(ctx_stage2.exception))

        # Reusing a Stage 1 conversation ID in Stage 3 must be rejected with ArchitectureWorkspaceError
        reused_in_stage3 = {
            1: ["conv-worker-1", "conv-worker-2"],
            2: ["conv-worker-3"],
            3: ["conv-worker-1"],  # Reused conv-worker-1
        }
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_stage3:
            validate_ephemeral_conversation_isolation(reused_in_stage3)
        self.assertIn("[EPHM-02]", str(ctx_stage3.exception))
        self.assertIn("conv-worker-1", str(ctx_stage3.exception))

        # Reusing a Stage 2 conversation ID in Stage 3 must also be rejected
        reused_stage2_in_3 = {
            1: ["conv-w1", "conv-w2"],
            2: ["conv-w3"],
            3: ["conv-w3"],  # Reused conv-w3
        }
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_stage23:
            validate_ephemeral_conversation_isolation(reused_stage2_in_3)
        self.assertIn("[EPHM-02]", str(ctx_stage23.exception))

    def test_three_stage_swarm_pipeline(self) -> None:
        """
        Target Seam Seam-Binding: tests/test_architecture_swarm.py#test_three_stage_swarm_pipeline.
        Exercises the Three-Stage Ephemeral Architecture Swarm Pipeline end-to-end across [SWARM-01] and [SWARM-02].
        """
        module_slug = "order-intake-pipeline"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Stage 1: Generate briefs and persist proposals to disk
        brief_a = build_stage1_design_explorer_brief(self.repo_root, module_slug, ARCHETYPE_VARIANT_A)
        brief_b = build_stage1_design_explorer_brief(self.repo_root, module_slug, ARCHETYPE_VARIANT_B)
        brief_c = build_stage1_design_explorer_brief(self.repo_root, module_slug, ARCHETYPE_VARIANT_C)

        write_workspace_artifact(self.repo_root, module_slug, "proposals/variant-a.md", "# Variant A Proposal")
        write_workspace_artifact(self.repo_root, module_slug, "proposals/variant-b.md", "# Variant B Proposal")
        write_workspace_artifact(self.repo_root, module_slug, "proposals/variant-c.md", "# Variant C Proposal")

        # Stage 2: Cross-examination critiques written to disk
        write_workspace_artifact(self.repo_root, module_slug, "critiques/critique-variant-a-vs-b.md", "# Critique A vs B")
        write_workspace_artifact(self.repo_root, module_slug, "critiques/critique-variant-b-vs-c.md", "# Critique B vs C")

        # Stage 3: Synthesis artifacts written to disk
        write_workspace_artifact(self.repo_root, module_slug, "debate-matrix.md", "# Debate Matrix")
        write_workspace_artifact(self.repo_root, module_slug, "migration-assessment.md", "# Migration Assessment")
        write_workspace_artifact(self.repo_root, module_slug, "report.html", "<html>Report</html>")

        # Verify ephemeral conversation isolation across 3 distinct stages
        conversation_topology = {
            1: ["conv-stage1-a", "conv-stage1-b", "conv-stage1-c"],
            2: ["conv-stage2-critique-ab", "conv-stage2-critique-bc"],
            3: ["conv-stage3-synth"],
        }
        self.assertTrue(validate_ephemeral_conversation_isolation(conversation_topology))

        # Verify workspace contract holds
        contract_result = validate_workspace_contract(self.repo_root, module_slug)
        self.assertTrue(contract_result.is_valid, f"Contract should be valid, got errors: {contract_result.errors}")

    def test_SWARM_03_adversarial_cross_critique_dispatch(self) -> None:
        """
        [SWARM-03]: GIVEN variant proposals generated on disk in Stage 1,
        WHEN the coordinator executes Stage 2 (Adversarial Cross-Examination),
        THEN the coordinator cross-dispatches rival proposals to fresh subagents using the standardized Subagent Critique Brief,
        AND each worker audits the rival design against three vulnerability axes: Edge-Case Failure Modes, Call-Site Cognitive Friction, and Leaky Abstractions,
        AND each worker evaluates the rival design against the Deletion Test and Two-Adapter Law,
        AND workers persist structured critique markdown files directly to .scratch/architecture/<module-slug>/critiques/.
        """
        content = self.skill_content

        # Verifies skill markdown contains [SWARM-03] and required invariants
        self.assertIn("[SWARM-03]", content)
        self.assertRegex(content, r"(?i)subagent\s+critique\s+brief|adversarial\s+cross-examination")
        self.assertRegex(content, r"(?i)edge-case\s+failure\s+modes|edge-case\s+vulnerabilities")
        self.assertRegex(content, r"(?i)call-site\s+cognitive\s+friction|cognitive\s+load")
        self.assertRegex(content, r"(?i)leaky\s+abstractions")
        self.assertIn("Deletion Test", content)
        self.assertIn("Two-Adapter Law", content)
        self.assertRegex(content, r"\.scratch/architecture/<module-slug>/critiques/|\.scratch/architecture/.*?/critiques/")

        # Verify agents/design-explorer.md documentation
        agent_path = REPO_ROOT / "agents" / "design-explorer.md"
        self.assertTrue(agent_path.is_file(), "agents/design-explorer.md must exist")
        agent_content = agent_path.read_text(encoding="utf-8")
        self.assertIn("[SWARM-03]", agent_content)
        self.assertRegex(agent_content, r"(?i)edge-case\s+(?:failure\s+modes|vulnerabilities)")
        self.assertRegex(agent_content, r"(?i)cognitive\s+(?:friction|load)")
        self.assertRegex(agent_content, r"(?i)leaky\s+abstractions")
        self.assertIn("Deletion Test", agent_content)
        self.assertIn("Two-Adapter Law", agent_content)
        self.assertIn(".scratch/architecture/<module-slug>/critiques/", agent_content)

        # Verify rules/subagent-orchestration.md Trigger E documentation
        rules_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(rules_path.is_file(), "rules/subagent-orchestration.md must exist")
        rules_content = rules_path.read_text(encoding="utf-8")
        self.assertIn("[SWARM-03]", rules_content)
        self.assertRegex(rules_content, r"(?i)edge-case\s+(?:failure\s+modes|vulnerabilities)")
        self.assertRegex(rules_content, r"(?i)cognitive\s+(?:friction|load)")
        self.assertRegex(rules_content, r"(?i)leaky\s+abstractions")
        self.assertIn("Deletion Test", rules_content)
        self.assertIn("Two-Adapter Law", rules_content)

        # Programmatic helper verification: build_stage2_critique_brief
        module_slug = "auth-session-manager"
        init_architecture_workspace(self.repo_root, module_slug)

        # Reject identical archetype self-critique
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_identical:
            build_stage2_critique_brief(
                repo_root=self.repo_root,
                module_slug=module_slug,
                author_archetype=ARCHETYPE_VARIANT_A,
                rival_archetype=ARCHETYPE_VARIANT_A,
            )
        self.assertIn("identical", str(ctx_identical.exception).lower())

        # Reject unknown archetype
        with self.assertRaises(ArchitectureWorkspaceError):
            build_stage2_critique_brief(
                repo_root=self.repo_root,
                module_slug=module_slug,
                author_archetype=ARCHETYPE_VARIANT_A,
                rival_archetype="unknown-rival",
            )

        # Valid brief construction
        brief = build_stage2_critique_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
            author_archetype=ARCHETYPE_VARIANT_A,
            rival_archetype=ARCHETYPE_VARIANT_B,
            module_path="src/auth/session.ts",
        )

        self.assertEqual(brief["TypeName"], "design-explorer")
        self.assertEqual(brief["Model"], "pro")
        self.assertEqual(brief["Workspace"], "inherit")
        self.assertEqual(brief["author_archetype"], ARCHETYPE_VARIANT_A)
        self.assertEqual(brief["rival_archetype"], ARCHETYPE_VARIANT_B)
        self.assertTrue(brief["target_critique_path"].endswith("critique-variant-a-vs-variant-b.md"))

        prompt = brief["prompt"]
        self.assertIn("<role_and_objective>", prompt)
        self.assertIn("<context_pointers>", prompt)
        self.assertIn("<architectural_seam>", prompt)
        self.assertIn("<verification_gate>", prompt)
        self.assertIn("<strict_guardrails>", prompt)
        self.assertIn("<completion_protocol>", prompt)
        self.assertIn("Edge-Case Failure Modes", prompt)
        self.assertIn("Call-Site Cognitive Friction", prompt)
        self.assertIn("Leaky Abstractions", prompt)
        self.assertIn("Deletion Test", prompt)
        self.assertIn("Two-Adapter Law", prompt)
        self.assertIn(".scratch/architecture/auth-session-manager/critiques/", prompt)

        # Validation helper: validate_critique_content
        valid_critique = """# Critique: Variant A auditing Variant B
## 1. Edge-Case Failure Modes
Under concurrent token refresh, builder chain drops intermediate cancellation tokens.
## 2. Call-Site Cognitive Friction
Callers must assemble 4 builder stages just to inspect standard session status.
## 3. Leaky Abstractions
Exposes internal state machine transition states to caller callbacks.
## 4. Deletion Test & Two-Adapter Law
Fails deletion test because complexity scatters into builder stages; satisfies two-adapter law via fake adapter.
## 5. Counter-Defense & Hybrid Synthesis
Recommend wrapping extensible builder inside a minimalist deep module entry point.
"""
        self.assertTrue(validate_critique_content(valid_critique))

        invalid_critique_missing_axes = """# Incomplete Critique
Just some informal notes without required axes or deletion test.
"""
        with self.assertRaises(ArchitectureWorkspaceError):
            validate_critique_content(invalid_critique_missing_axes)

    def test_SWARM_04_optimal_hybrid_synthesis_and_debate_matrix(self) -> None:
        """
        [SWARM-04]: GIVEN completed proposals in proposals/ and critiques in critiques/,
        WHEN Stage 3 (Synthesis Worker) executes,
        THEN the worker compiles the Cross-Examination Debate Matrix contrasting all variants across interface surface width, hidden complexity, adversarial vulnerabilities, and counter-defenses into .scratch/architecture/<module-slug>/debate-matrix.md,
        AND the worker synthesizes an opinionated optimal hybrid design capturing the strengths of multiple archetypes (such as a Common-Path convenience entry point layered over a Minimalist deep core),
        AND the worker renders the visual Before/After HTML report (report.html) utilizing templates/report-template.html and templates/report-tokens.css.
        """
        content = self.skill_content

        # Verifies skill markdown contains [SWARM-04] and required invariants
        self.assertIn("[SWARM-04]", content)
        self.assertIn("debate-matrix.md", content)
        self.assertRegex(content, r"(?i)interface\s+surface")
        self.assertRegex(content, r"(?i)hidden\s+complexity")
        self.assertRegex(content, r"(?i)adversarial\s+vulnerabilities|vulnerabilities")
        self.assertRegex(content, r"(?i)counter-defenses|rebuttal")
        self.assertRegex(content, r"(?i)optimal\s+hybrid\s+design|hybrid\s+model")
        self.assertIn("report.html", content)
        self.assertIn("templates/report-template.html", content)
        self.assertIn("templates/report-tokens.css", content)

        # Verify agents/design-explorer.md documentation
        agent_path = REPO_ROOT / "agents" / "design-explorer.md"
        agent_content = agent_path.read_text(encoding="utf-8")
        self.assertIn("[SWARM-04]", agent_content)
        self.assertIn("debate-matrix.md", agent_content)
        self.assertIn("report.html", agent_content)
        self.assertRegex(agent_content, r"(?i)optimal\s+hybrid")

        # Verify rules/subagent-orchestration.md Trigger E documentation
        rules_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        rules_content = rules_path.read_text(encoding="utf-8")
        self.assertIn("[SWARM-04]", rules_content)
        self.assertIn("debate-matrix.md", rules_content)
        self.assertRegex(rules_content, r"(?i)optimal\s+hybrid")

        # Programmatic helper verification: build_stage3_synthesis_brief
        module_slug = "auth-session-manager"
        init_architecture_workspace(self.repo_root, module_slug)

        brief = build_stage3_synthesis_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
            module_path="src/auth/session.ts",
        )

        self.assertEqual(brief["TypeName"], "design-explorer")
        self.assertEqual(brief["Model"], "pro")
        self.assertEqual(brief["Workspace"], "inherit")
        self.assertEqual(brief["Role"], "Architecture Synthesis & Migration Assessor")
        self.assertTrue(brief["target_debate_matrix_path"].endswith("debate-matrix.md"))
        self.assertTrue(brief["target_report_html_path"].endswith("report.html"))

        prompt = brief["prompt"]
        self.assertIn("<role_and_objective>", prompt)
        self.assertIn("<context_pointers>", prompt)
        self.assertIn("<architectural_seam>", prompt)
        self.assertIn("<verification_gate>", prompt)
        self.assertIn("<strict_guardrails>", prompt)
        self.assertIn("<completion_protocol>", prompt)
        self.assertIn("debate-matrix.md", prompt)
        self.assertIn("interface surface width", prompt.lower())
        self.assertIn("hidden complexity", prompt.lower())
        self.assertIn("adversarial vulnerabilities", prompt.lower())
        self.assertIn("counter-defenses", prompt.lower())
        self.assertIn("optimal hybrid design", prompt.lower())
        self.assertIn("report.html", prompt)
        self.assertIn("templates/report-template.html", prompt)
        self.assertIn("templates/report-tokens.css", prompt)

        # Helper verification: compile_debate_matrix & validate_debate_matrix_content
        matrix_md = compile_debate_matrix(
            module_slug=module_slug,
            variants_data={
                "variant-a": {
                    "name": "Variant A (Minimalist Deep Module)",
                    "interface_surface": "1-2 functions (createSessionManager)",
                    "hidden_complexity": "Maximum (encapsulates cache, token exchange, retries)",
                    "vulnerabilities": "Rigid for callers requiring customized middleware hooks",
                    "counter_defenses": "Provide plugin callback slot while keeping core seam deep",
                },
                "variant-b": {
                    "name": "Variant B (Extensible Builder)",
                    "interface_surface": "Fluent builder with 6 chained methods",
                    "hidden_complexity": "Moderate (callers assemble pipeline steps)",
                    "vulnerabilities": "Call-site friction; boilerplate for standard common path",
                    "counter_defenses": "Provide predefined factory preset for common case",
                },
            },
            hybrid_design="Common-Path convenience helper layered cleanly over a Minimalist deep core engine.",
        )
        self.assertIn("| Dimension / Criterion |", matrix_md)
        self.assertIn("Interface Surface Width", matrix_md)
        self.assertIn("Hidden Complexity", matrix_md)
        self.assertIn("Adversarial Vulnerabilities", matrix_md)
        self.assertIn("Counter-Defenses", matrix_md)
        self.assertIn("Optimal Hybrid Design", matrix_md)
        self.assertTrue(validate_debate_matrix_content(matrix_md))

        # Helper verification: render_report_html
        report_html = render_report_html(
            repo_root=self.repo_root,
            module_slug=module_slug,
            module_title="Auth Session Manager Deepening",
            debate_matrix_content=matrix_md,
            hybrid_summary="Common-Path layered over Minimalist core",
        )
        self.assertIn("<!doctype html>", report_html.lower())
        self.assertIn("report-tokens.css", report_html)
        self.assertIn("Auth Session Manager Deepening", report_html)
        self.assertIn("Optimal Hybrid Design", report_html)

    def test_adversarial_cross_critique_and_synthesis(self) -> None:
        """
        Target Seam Seam-Binding: tests/test_architecture_swarm.py#test_adversarial_cross_critique_and_synthesis.
        Verifies Stage 2 Adversarial Cross-Examination ([SWARM-03]) and Stage 3 Optimal Hybrid Synthesis ([SWARM-04])
        end-to-end within the Architecture Workspace Contract.
        """
        module_slug = "order-dispatch-coordinator"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Stage 1: Proposals on disk
        write_workspace_artifact(
            self.repo_root,
            module_slug,
            "proposals/variant-a.md",
            "# Variant A (Minimalist Deep Module)\nexport interface OrderDispatcher { dispatch(order: Order): Promise<DispatchResult>; }",
        )
        write_workspace_artifact(
            self.repo_root,
            module_slug,
            "proposals/variant-b.md",
            "# Variant B (Extensible Pipeline)\nexport class OrderPipelineBuilder { addStage(stage: Stage): this; build(): Pipeline; }",
        )

        # Stage 2: Generate brief and write valid critiques to disk
        critique_brief_ab = build_stage2_critique_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
            author_archetype=ARCHETYPE_VARIANT_A,
            rival_archetype=ARCHETYPE_VARIANT_B,
        )
        self.assertTrue(critique_brief_ab["target_critique_path"].endswith("critique-variant-a-vs-variant-b.md"))

        critique_content_ab = """# Critique: Variant A evaluating Variant B
## 1. Edge-Case Failure Modes
Pipeline builder lacks transactional rollback when third stage fails asynchronously.
## 2. Call-Site Cognitive Friction
Every caller must manually wire 4 stages even for standard priority orders.
## 3. Leaky Abstractions
Exposes internal stage queue buffer objects directly to caller callbacks.
## 4. Deletion Test & Two-Adapter Law
Fails deletion test by scattering dispatch logic across 5 files; meets two-adapter law via mock stage.
## 5. Counter-Defense & Hybrid Synthesis
Layer a single-call dispatch function over the extensible pipeline stages.
"""
        write_workspace_artifact(
            self.repo_root,
            module_slug,
            "critiques/critique-variant-a-vs-variant-b.md",
            critique_content_ab,
        )
        self.assertTrue(validate_critique_content(critique_content_ab))

        # Stage 3: Generate synthesis brief, debate matrix, and report.html
        synth_brief = build_stage3_synthesis_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
        )
        self.assertEqual(synth_brief["Role"], "Architecture Synthesis & Migration Assessor")

        debate_matrix_md = compile_debate_matrix(
            module_slug=module_slug,
            variants_data={
                "variant-a": {
                    "name": "Variant A (Minimalist)",
                    "interface_surface": "1 entry point",
                    "hidden_complexity": "High internal queue and retry logic",
                    "vulnerabilities": "Inflexible for custom priority stages",
                    "counter_defenses": "Add optional middleware pipeline hook",
                },
                "variant-b": {
                    "name": "Variant B (Extensible)",
                    "interface_surface": "Fluent builder with 5 methods",
                    "hidden_complexity": "Low-to-moderate; logic in caller wiring",
                    "vulnerabilities": "High cognitive friction and boilerplate",
                    "counter_defenses": "Provide default pipeline presets",
                },
            },
            hybrid_design="Common-Path convenience dispatch method layered over extensible deep stage pipeline core.",
        )
        write_workspace_artifact(self.repo_root, module_slug, "debate-matrix.md", debate_matrix_md)
        self.assertTrue(validate_debate_matrix_content(debate_matrix_md))

        report_html_content = render_report_html(
            repo_root=self.repo_root,
            module_slug=module_slug,
            module_title="Order Dispatch Deepening",
            debate_matrix_content=debate_matrix_md,
            hybrid_summary="Common-Path layered over Extensible core",
        )
        write_workspace_artifact(self.repo_root, module_slug, "report.html", report_html_content)
        write_workspace_artifact(self.repo_root, module_slug, "migration-assessment.md", "# Migration Assessment\n0 callers affected.")

        # Validate complete workspace contract passes
        contract_res = validate_workspace_contract(self.repo_root, module_slug)
        self.assertTrue(contract_res.is_valid, f"Contract should pass: {contract_res.errors}")
        self.assertTrue((ws_dir / "critiques" / "critique-variant-a-vs-variant-b.md").is_file())
        self.assertTrue((ws_dir / "debate-matrix.md").is_file())
        self.assertTrue((ws_dir / "report.html").is_file())

    def test_MOD_01_caller_blast_radius_calculation_and_call_site_enumeration(self) -> None:
        """
        [MOD-01]: GIVEN an optimal hybrid module interface synthesized in Stage 3,
        WHEN Stage 3 audits existing caller references across the codebase,
        THEN the worker executes AST query or symbol search identifying all import statements and call sites invoking the prior module interface,
        AND the worker enumerates affected file paths, line numbers, and invocation signatures,
        AND the worker calculates the Caller Blast Radius Score defined by the count of distinct caller files and total invocation sites,
        AND the worker records the findings in .scratch/architecture/<module-slug>/migration-assessment.md.
        """
        content = self.skill_content

        # Verifies skill markdown contains [MOD-01] and required blast radius invariants
        self.assertIn("[MOD-01]", content)
        self.assertRegex(content, r"(?i)caller\s+blast\s+radius")
        self.assertRegex(content, r"(?i)distinct\s+caller\s+files")
        self.assertRegex(content, r"(?i)total\s+invocation\s+sites|call\s+sites")
        self.assertIn("migration-assessment.md", content)

        # Verify agents/design-explorer.md documentation
        agent_path = REPO_ROOT / "agents" / "design-explorer.md"
        agent_content = agent_path.read_text(encoding="utf-8")
        self.assertIn("[MOD-01]", agent_content)
        self.assertIn("migration-assessment.md", agent_content)
        self.assertRegex(agent_content, r"(?i)caller\s+blast\s+radius")

        # Verify rules/subagent-orchestration.md Trigger E documentation
        rules_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        rules_content = rules_path.read_text(encoding="utf-8")
        self.assertIn("[MOD-01]", rules_content)
        self.assertIn("migration-assessment.md", rules_content)

        # Programmatic helper verification: calculate_caller_blast_radius & scan_caller_references
        call_sites = [
            CallerCallSite(file_path="src/controllers/orderController.ts", line_number=14, invocation_signature="dispatch(order)"),
            CallerCallSite(file_path="src/controllers/orderController.ts", line_number=45, invocation_signature="dispatch(retryOrder)"),
            CallerCallSite(file_path="src/services/billingService.ts", line_number=22, invocation_signature="dispatch(invoiceOrder)"),
            CallerCallSite(file_path="src/workers/queueProcessor.ts", line_number=88, invocation_signature="dispatch(msg.order)"),
        ]
        score = calculate_caller_blast_radius(call_sites)
        self.assertEqual(score.distinct_caller_files, 3)
        self.assertEqual(score.total_invocation_sites, 4)
        self.assertTrue(score.is_high_blast_radius)

        # Test scan_caller_references on filesystem
        src_dir = self.repo_root / "src"
        src_dir.mkdir(parents=True, exist_ok=True)
        file1 = src_dir / "user_service.ts"
        file1.write_text("import { SessionManager } from '../auth/session';\nconst sm = new SessionManager();\nsm.validateToken(t);", encoding="utf-8")
        file2 = src_dir / "api_handler.ts"
        file2.write_text("import { SessionManager } from '../auth/session';\nsm.validateToken(req.token);", encoding="utf-8")

        scanned = scan_caller_references(
            repo_root=self.repo_root,
            target_symbol="SessionManager",
            search_dirs=["src"],
        )
        self.assertGreaterEqual(len(scanned), 2)
        scanned_score = calculate_caller_blast_radius(scanned)
        self.assertEqual(scanned_score.distinct_caller_files, 2)
        self.assertFalse(scanned_score.is_high_blast_radius)

        # Verify compile_migration_assessment generates structured markdown with blast radius and call sites
        module_slug = "auth-session"
        assessment_md = compile_migration_assessment(
            module_slug=module_slug,
            target_module="src/auth/session.ts",
            call_sites=call_sites,
            hybrid_summary="Common-Path layered over Minimalist core",
        )
        self.assertIn("# Migration Assessment: auth-session", assessment_md)
        self.assertIn("Caller Blast Radius Score", assessment_md)
        self.assertIn("Distinct Caller Files: 3", assessment_md)
        self.assertIn("Total Invocation Sites: 4", assessment_md)
        self.assertIn("src/controllers/orderController.ts", assessment_md)
        self.assertIn("src/services/billingService.ts", assessment_md)
        self.assertIn("src/workers/queueProcessor.ts", assessment_md)
        self.assertTrue(validate_migration_assessment_content(assessment_md))

    def test_MOD_02_automated_codemod_script_generation_for_high_blast_radius(self) -> None:
        """
        [MOD-02]: GIVEN a Caller Blast Radius Score indicating 3 or more caller files (>= 3) are impacted by the redesigned seam,
        WHEN Stage 3 evaluates the migration strategy,
        THEN Stage 3 MUST generate a deterministic AST transformation script (using ts-morph or the TypeScript compiler API) conforming to the /codemod skill specification,
        AND the codemod script includes a 3-step auto-rollback safety gate: clean git status check prior to transform, AST migration execution, and automatic rollback (git checkout -- .) if compiler checks fail (tsc --noEmit),
        AND Stage 3 embeds the runnable codemod recipe into .scratch/architecture/<module-slug>/migration-assessment.md.
        """
        content = self.skill_content

        # Verifies skill markdown contains [MOD-02] and required invariants
        self.assertIn("[MOD-02]", content)
        self.assertRegex(content, r"(?i)3\s+or\s+more\s+caller\s+files|>=?\s*3\s+caller\s+files")
        self.assertRegex(content, r"(?i)ts-morph|typescript\s+compiler\s+api")
        self.assertIn("/codemod", content)
        self.assertRegex(content, r"(?i)3-step\s+auto-rollback|auto-rollback\s+safety")
        self.assertIn("git status --porcelain", content)
        self.assertIn("git checkout -- .", content)
        self.assertIn("tsc --noEmit", content)

        # Verify agents/design-explorer.md documentation
        agent_path = REPO_ROOT / "agents" / "design-explorer.md"
        agent_content = agent_path.read_text(encoding="utf-8")
        self.assertIn("[MOD-02]", agent_content)
        self.assertIn("3-step auto-rollback", agent_content)
        self.assertIn("git status --porcelain", agent_content)
        self.assertIn("git checkout -- .", agent_content)
        self.assertIn("tsc --noEmit", agent_content)

        # Verify rules/subagent-orchestration.md Trigger E documentation
        rules_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        rules_content = rules_path.read_text(encoding="utf-8")
        self.assertIn("[MOD-02]", rules_content)
        self.assertIn("3-step auto-rollback", rules_content)

        # Programmatic helper: generate_codemod_recipe
        module_slug = "auth-session-manager"
        recipe = generate_codemod_recipe(
            module_slug=module_slug,
            target_module="src/auth/session.ts",
            transform_description="Migrate legacy SessionManager.validateToken to session.authenticate()",
            engine="ts-morph",
        )
        self.assertIn("Step 1: Pre-Flight Check (git status --porcelain)", recipe)
        self.assertIn("git status --porcelain", recipe)
        self.assertIn("Step 2: AST Transform Execution", recipe)
        self.assertIn("ts-morph", recipe)
        self.assertIn("Step 3: Verification & Auto-Rollback Gate", recipe)
        self.assertIn("tsc --noEmit", recipe)
        self.assertIn("git checkout -- .", recipe)
        self.assertIn("./scripts/codemod.sh", recipe)

        # Test high blast radius migration assessment embeds runnable codemod recipe
        high_blast_call_sites = [
            CallerCallSite("src/a.ts", 10, "oldCall()"),
            CallerCallSite("src/b.ts", 20, "oldCall()"),
            CallerCallSite("src/c.ts", 30, "oldCall()"),
        ]
        high_assessment_md = compile_migration_assessment(
            module_slug=module_slug,
            target_module="src/auth/session.ts",
            call_sites=high_blast_call_sites,
            codemod_script=recipe,
        )
        self.assertIn("High Blast Radius (>= 3 caller files)", high_assessment_md)
        self.assertIn("Automated Prescriptive Codemod Recipe", high_assessment_md)
        self.assertIn("git status --porcelain", high_assessment_md)
        self.assertIn("tsc --noEmit", high_assessment_md)
        self.assertIn("git checkout -- .", high_assessment_md)
        self.assertTrue(validate_migration_assessment_content(high_assessment_md))

        # Test validator rejects high blast radius without 3-step auto-rollback gate
        invalid_high_assessment = """# Migration Assessment: test-slug
## Caller Blast Radius Score
- Distinct Caller Files: 3
- Total Invocation Sites: 3
High Blast Radius (>= 3 caller files)
## Affected Call Sites
- `src/a.ts`:10 - call()
- `src/b.ts`:20 - call()
- `src/c.ts`:30 - call()
## Prescriptive Codemod Recipe
Missing rollback safety gates!
"""
        self.assertFalse(validate_migration_assessment_content(invalid_high_assessment))

    def test_caller_blast_radius_and_codemod(self) -> None:
        """
        Target Seam Seam-Binding: tests/test_architecture_swarm.py#test_caller_blast_radius_and_codemod.
        Verifies Stage 3 Caller Blast Radius scoring ([MOD-01]) and Prescriptive Codemod Recipe Engine ([MOD-02])
        within the Three-Stage Ephemeral Architecture Swarm Pipeline.
        """
        module_slug = "payment-gateway-adapter"
        init_architecture_workspace(self.repo_root, module_slug)

        # 1. Verify Stage 3 synthesis brief includes MOD-01 and MOD-02 directives
        brief = build_stage3_synthesis_brief(
            repo_root=self.repo_root,
            module_slug=module_slug,
            module_path="src/payments/gateway.ts",
        )
        prompt = brief["prompt"]
        self.assertIn("[MOD-01]", prompt)
        self.assertIn("[MOD-02]", prompt)
        self.assertIn("Caller Blast Radius", prompt)
        self.assertIn("3-step auto-rollback", prompt)

        # 2. Simulate 4 caller files invoking old seam (High Blast Radius)
        call_sites = [
            CallerCallSite("src/checkout/flow.ts", 42, "gateway.processPayment(payload)"),
            CallerCallSite("src/subscriptions/renewal.ts", 108, "gateway.processPayment(subPayload)"),
            CallerCallSite("src/webhooks/stripe.ts", 55, "gateway.processPayment(event)"),
            CallerCallSite("src/admin/refunds.ts", 19, "gateway.processPayment(refund)"),
        ]
        score = calculate_caller_blast_radius(call_sites)
        self.assertEqual(score.distinct_caller_files, 4)
        self.assertEqual(score.total_invocation_sites, 4)
        self.assertTrue(score.is_high_blast_radius)

        # 3. Generate recipe & compile complete migration-assessment.md
        recipe = generate_codemod_recipe(
            module_slug=module_slug,
            target_module="src/payments/gateway.ts",
            transform_description="Replace processPayment with unified executeTransaction()",
            engine="ts-morph",
        )
        assessment_content = compile_migration_assessment(
            module_slug=module_slug,
            target_module="src/payments/gateway.ts",
            call_sites=call_sites,
            hybrid_summary="Unified transaction entry point encapsulating fraud checks and retry backoff",
            codemod_script=recipe,
        )

        # 4. Write artifact via write_workspace_artifact and validate
        write_workspace_artifact(
            self.repo_root,
            module_slug,
            "migration-assessment.md",
            assessment_content,
        )
        self.assertTrue(validate_migration_assessment_content(assessment_content))

        # 5. Low blast radius branch verification (< 3 callers -> manual guide)
        low_call_sites = [
            CallerCallSite("src/internal/tool.ts", 12, "gateway.processPayment(toolPayload)"),
        ]
        low_assessment = compile_migration_assessment(
            module_slug=module_slug,
            target_module="src/payments/gateway.ts",
            call_sites=low_call_sites,
            hybrid_summary="Unified transaction entry point",
        )
        self.assertIn("Low Blast Radius (< 3 caller files)", low_assessment)
        self.assertIn("Manual Migration Guide", low_assessment)
        self.assertTrue(validate_migration_assessment_content(low_assessment))

    test_MOD_03_caller_blast_radius_and_codemod_integration = test_caller_blast_radius_and_codemod


class TestDISKArchitectureWorkspaceContract(unittest.TestCase):
    """
    Test cases validating the Architecture Workspace Contract on disk ([DISK-01], [DISK-03]).
    Ensures directory encapsulation under .scratch/architecture/<module-slug>/,
    prohibits repository root or source tree contamination, and enforces Brain UI write deprecation.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_arch_ws_")
        self.repo_root = Path(self.temp_dir).resolve()
        (self.repo_root / "src").mkdir(parents=True, exist_ok=True)
        self.app_data_dir = self.repo_root / "app_data"
        (self.app_data_dir / "brain" / "conv-arch-01").mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_disk_01_workspace_initialization_directory_structure(self) -> None:
        """
        [DISK-01]: GIVEN a module identified by slug <module-slug>,
        WHEN the Design It Twice swarm initializes,
        THEN the engine creates directory .scratch/architecture/<module-slug>/ with subdirectories proposals/ and critiques/.
        """
        module_slug = "auth-session-manager"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)

        expected_ws = self.repo_root / ".scratch" / "architecture" / module_slug
        self.assertTrue(expected_ws.is_dir(), "Workspace directory must be created")
        self.assertEqual(ws_paths["workspace"], expected_ws)

        proposals_dir = expected_ws / "proposals"
        critiques_dir = expected_ws / "critiques"
        self.assertTrue(proposals_dir.is_dir(), "proposals/ subdirectory must exist")
        self.assertTrue(critiques_dir.is_dir(), "critiques/ subdirectory must exist")
        self.assertEqual(ws_paths["proposals"], proposals_dir)
        self.assertEqual(ws_paths["critiques"], critiques_dir)

    def test_disk_01_stage_artifacts_contract_and_paths(self) -> None:
        """
        [DISK-01]: Stage 1 variant proposals write to proposals/variant-[a|b|c].md,
        Stage 2 cross-critiques write to critiques/critique-[rival-pair].md,
        Stage 3 outputs debate-matrix.md, migration-assessment.md, and report.html within the workspace.
        """
        module_slug = "order-intake-pipeline"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Write Stage 1 variant proposals
        stage1_files = [
            ws_dir / "proposals" / "variant-a.md",
            ws_dir / "proposals" / "variant-b.md",
            ws_dir / "proposals" / "variant-c.md",
        ]
        for f in stage1_files:
            f.write_text(f"# Proposal {f.name}\nInterface definition.", encoding="utf-8")

        # Write Stage 2 critiques
        stage2_files = [
            ws_dir / "critiques" / "critique-variant-a-vs-b.md",
            ws_dir / "critiques" / "critique-variant-b-vs-c.md",
        ]
        for f in stage2_files:
            f.write_text(f"# Critique {f.name}\nAdversarial evaluation.", encoding="utf-8")

        # Write Stage 3 synthesis artifacts
        stage3_files = [
            ws_dir / "debate-matrix.md",
            ws_dir / "migration-assessment.md",
            ws_dir / "report.html",
        ]
        for f in stage3_files:
            f.write_text(f"<!-- {f.name} -->\nContent", encoding="utf-8")

        all_artifacts = stage1_files + stage2_files + stage3_files
        result = validate_workspace_contract(self.repo_root, module_slug, paths_or_artifacts=all_artifacts)
        self.assertTrue(result.is_valid, f"Workspace contract should be valid, errors: {result.errors}")
        self.assertEqual(len(result.errors), 0)

    def test_disk_01_prohibits_repository_root_or_source_tree_writes(self) -> None:
        """
        [DISK-01]: Prohibits intermediate scratch files, raw AST dumps, or architecture notes
        from being written to the repository root or source tree.
        """
        module_slug = "payment-gateway"
        init_architecture_workspace(self.repo_root, module_slug)

        # Attempt to validate a file in repo root
        root_leak = self.repo_root / "temp_dump.ast"
        root_leak.write_text("ast dump", encoding="utf-8")

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_root:
            validate_workspace_paths(self.repo_root, module_slug, [root_leak])
        self.assertIn("root", str(ctx_root.exception).lower())

        # Attempt to validate a file in source tree (src/)
        src_leak = self.repo_root / "src" / "scratch_notes.md"
        src_leak.write_text("notes", encoding="utf-8")

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_src:
            validate_workspace_paths(self.repo_root, module_slug, [src_leak])
        self.assertIn("source", str(ctx_src.exception).lower())

    def test_disk_01_validate_workspace_contract_fails_when_leaks_exist(self) -> None:
        """
        [DISK-01]: validate_workspace_contract reports invalid status if any path leaks outside workspace.
        """
        module_slug = "notification-hub"
        init_architecture_workspace(self.repo_root, module_slug)

        leak_path = self.repo_root / "src" / "leaked_variant.md"
        leak_path.write_text("leaked", encoding="utf-8")

        result = validate_workspace_contract(self.repo_root, module_slug, paths_or_artifacts=[leak_path])
        self.assertFalse(result.is_valid)
        self.assertTrue(any("source" in err.lower() or "outside" in err.lower() for err in result.errors))

    def test_disk_03_brain_ui_artifact_write_deprecation(self) -> None:
        """
        [DISK-03]: GIVEN the execution of Stage 1, Stage 2, or Stage 3 workers,
        WHEN architecture proposals, debate matrices, or HTML reports are authored,
        THEN the engine strictly avoids writing UI markdown artifacts to <appDataDir>/brain/
        conforming to ADR 0035 deprecation rules, AND the filesystem on disk serves as the sole authoritative source of truth.
        """
        module_slug = "telemetry-collector"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Write valid workspace files
        (ws_dir / "debate-matrix.md").write_text("# Matrix", encoding="utf-8")

        # Simulate empty brain dir - contract must pass
        conv_brain_dir = self.app_data_dir / "brain" / "conv-arch-01"
        self.assertEqual(list(conv_brain_dir.iterdir()), [])

        result = validate_workspace_contract(
            self.repo_root,
            module_slug,
            app_data_dir=self.app_data_dir,
        )
        self.assertTrue(result.is_valid)

        # Now simulate an illegal Brain UI markdown artifact write
        illegal_brain_artifact = conv_brain_dir / "debate-matrix.md"
        illegal_brain_artifact.write_text("# Leaked into Brain UI", encoding="utf-8")

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_brain:
            validate_workspace_contract(
                self.repo_root,
                module_slug,
                app_data_dir=self.app_data_dir,
            )
        self.assertIn("brain", str(ctx_brain.exception).lower())
        self.assertIn("adr 0035", str(ctx_brain.exception).lower())

    def test_disk_03_write_workspace_artifact_helper_enforces_disk_only(self) -> None:
        """
        [DISK-03]: write_workspace_artifact safely writes to .scratch/architecture/<module-slug>/
        and asserts zero leakage to <appDataDir>/brain/.
        """
        module_slug = "auth-router"
        init_architecture_workspace(self.repo_root, module_slug)

        conv_brain_dir = self.app_data_dir / "brain" / "conv-arch-01"

        # Author an artifact via helper
        written_path = write_workspace_artifact(
            self.repo_root,
            module_slug,
            relative_path="proposals/variant-a.md",
            content="# Variant A Interface\nexport interface Router {}",
            app_data_dir=self.app_data_dir,
        )

        expected_path = self.repo_root / ".scratch" / "architecture" / module_slug / "proposals" / "variant-a.md"
        self.assertEqual(written_path, expected_path)
        self.assertTrue(expected_path.is_file())
        self.assertIn("Variant A", expected_path.read_text(encoding="utf-8"))

        # Confirm zero writes to Brain directory
        self.assertEqual(list(conv_brain_dir.iterdir()), [], "Brain directory must remain completely empty")

    def test_disk_01_invalid_slug_path_traversal_rejection(self) -> None:
        """
        [DISK-01]: Path traversal attacks or invalid module slugs must be rejected with ArchitectureWorkspaceError.
        """
        invalid_slugs = [
            "../../escape",
            "../bad",
            "/absolute/path",
            "",
            "   ",
            "module/with/subdirs",
        ]
        for bad_slug in invalid_slugs:
            with self.assertRaises(ArchitectureWorkspaceError, msg=f"Should reject slug: {bad_slug!r}"):
                init_architecture_workspace(self.repo_root, bad_slug)

            with self.assertRaises(ArchitectureWorkspaceError, msg=f"Should reject slug: {bad_slug!r}"):
                validate_workspace_contract(self.repo_root, bad_slug)

    def test_workspace_initialization(self) -> None:
        """
        Target Seam Seam-Binding: tests/test_architecture_swarm.py#test_workspace_initialization.
        Exercises public initialization seam directly.
        """
        module_slug = "seam-test-module"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        self.assertTrue(ws_paths["workspace"].is_dir())
        self.assertTrue(ws_paths["proposals"].is_dir())
        self.assertTrue(ws_paths["critiques"].is_dir())

    def test_disk_01_cli_runner_success_and_failure(self) -> None:
        """
        [DISK-01]: CLI main() validates workspace contract from command line.
        """
        from scripts.internal.verify_architecture_workspace import main

        module_slug = "cli-test-module"
        init_architecture_workspace(self.repo_root, module_slug)

        # Successful CLI verification
        exit_code_ok = main(["--root", str(self.repo_root), "--module-slug", module_slug])
        self.assertEqual(exit_code_ok, 0)

        # Failure on non-existent workspace
        exit_code_err = main(["--root", str(self.repo_root), "--module-slug", "non-existent-module"])
        self.assertEqual(exit_code_err, 1)

    def test_disk_01_and_disk_03_in_spec_and_adr(self) -> None:
        """
        Verifies [DISK-01] and [DISK-03] requirements are documented in spec and ADR 0039.
        """
        spec_path = REPO_ROOT / ".scratch" / "boost-swarm-architecture" / "spec.md"
        self.assertTrue(spec_path.is_file())
        spec_text = spec_path.read_text(encoding="utf-8")
        self.assertIn("[DISK-01]", spec_text)
        self.assertIn("[DISK-03]", spec_text)
        self.assertIn(".scratch/architecture/<module-slug>/", spec_text)

        adr_path = REPO_ROOT / "docs" / "adr" / "0039-multi-perspective-design-it-twice-architecture-swarm.md"
        self.assertTrue(adr_path.is_file())
        adr_text = adr_path.read_text(encoding="utf-8")
        self.assertIn("Architecture Workspace Contract", adr_text)
        self.assertIn(".scratch/architecture/<module-slug>/", adr_text)


class TestERR_DISKArchitectureWorkspaceConcurrency(unittest.TestCase):
    """
    Test suite validating Architecture Workspace Contract & Lock Concurrency Protection
    ([ERR-DISK-01], [ERR-DISK-03]).
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_arch_concurrency_")
        self.repo_root = Path(self.temp_dir).resolve()
        (self.repo_root / "src").mkdir(parents=True, exist_ok=True)
        self.skill_path = REPO_ROOT / "skills" / "improve-codebase-architecture" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file())
        self.skill_content = self.skill_path.read_text(encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_workspace_concurrency_and_locks(self) -> None:
        """
        Target Seam Seam-Binding: tests/test_architecture_swarm.py#test_workspace_concurrency_and_locks.
        Validates [ERR-DISK-03] concurrency contention detection, active lock rejection with exit code 1,
        and lock release / lifecycle.
        """
        module_slug = "order-processing-engine"
        init_architecture_workspace(self.repo_root, module_slug)

        # 1. Acquire workspace lock
        lock_file = acquire_workspace_lock(self.repo_root, module_slug)
        self.assertTrue(lock_file.is_file(), ".lock file must exist after acquisition")

        lock_data = json.loads(lock_file.read_text(encoding="utf-8"))
        self.assertIn("pid", lock_data)
        self.assertIn("timestamp", lock_data)
        self.assertEqual(lock_data["module_slug"], module_slug)

        # 2. Concurrency collision: A second process/caller attempts validation/initiation
        simulated_other_pid = os.getpid() + 9999
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_conflict:
            validate_workspace_concurrency(
                self.repo_root,
                module_slug,
                current_pid=simulated_other_pid,
            )
        self.assertEqual(ctx_conflict.exception.exit_code, 1)
        self.assertIn("concurrency conflict", str(ctx_conflict.exception).lower())
        self.assertIn(str(lock_data["pid"]), str(ctx_conflict.exception))

        # 3. Concurrent initialization is also rejected with exit code 1
        with self.assertRaises(ArchitectureWorkspaceError) as ctx_init:
            init_architecture_workspace(
                self.repo_root,
                module_slug,
                current_pid=simulated_other_pid,
            )
        self.assertEqual(ctx_init.exception.exit_code, 1)

        # 4. Release lock cleanly
        released = release_workspace_lock(self.repo_root, module_slug)
        self.assertTrue(released)
        self.assertFalse(lock_file.is_file())

        # 5. Subsequent concurrency check passes after release
        status = validate_workspace_concurrency(self.repo_root, module_slug)
        self.assertFalse(status["active"])

    def test_ERR_DISK_01_stale_workspace_cache_eviction(self) -> None:
        """
        [ERR-DISK-01]: GIVEN an existing directory .scratch/architecture/<module-slug>/ from a previous aborted or completed run,
        WHEN a new architecture swarm is launched for the same <module-slug>,
        THEN the engine archives or evicts stale workspace contents cleanly prior to Stage 1 dispatch,
        AND no residual proposal files from prior runs leak into current cross-examination critiques,
        AND the initialization logs clean eviction of prior artifacts.
        """
        module_slug = "auth-session-cache"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Populate with stale artifacts from a prior run
        stale_proposal_1 = ws_dir / "proposals" / "variant-old.md"
        stale_proposal_2 = ws_dir / "proposals" / "variant-a.md"
        stale_critique = ws_dir / "critiques" / "critique-stale.md"
        stale_matrix = ws_dir / "debate-matrix.md"
        stale_report = ws_dir / "report.html"
        stale_notes = ws_dir / "stale_notes.txt"

        for f in [stale_proposal_1, stale_proposal_2, stale_critique, stale_matrix, stale_report, stale_notes]:
            f.write_text("prior aborted run data", encoding="utf-8")

        # Re-initialize workspace (simulating new swarm launch for same module slug)
        new_ws = init_architecture_workspace(self.repo_root, module_slug, evict_stale=True)
        self.assertIn("evicted_files", new_ws)
        evicted_names = [p.name for p in new_ws["evicted_files"]]
        self.assertIn("variant-old.md", evicted_names)
        self.assertIn("critique-stale.md", evicted_names)
        self.assertIn("debate-matrix.md", evicted_names)
        self.assertIn("report.html", evicted_names)

        # Proposals and critiques directories must now be clean
        self.assertEqual(list((ws_dir / "proposals").iterdir()), [])
        self.assertEqual(list((ws_dir / "critiques").iterdir()), [])
        self.assertFalse(stale_matrix.exists())
        self.assertFalse(stale_report.exists())

    def test_ERR_DISK_03_active_pid_concurrency_collision_rejection(self) -> None:
        """
        [ERR-DISK-03]: Active PID in .lock file must trigger concurrency collision error with exit code 1.
        """
        module_slug = "payment-router"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Write active lock with current active PID
        active_lock_path = ws_dir / ".lock"
        active_lock_path.write_text(
            json.dumps({
                "pid": os.getpid(),
                "timestamp": time.time(),
                "created_at": datetime.now(timezone.utc).isoformat(),
                "module_slug": module_slug,
                "ttl_seconds": 3600,
            }),
            encoding="utf-8",
        )

        simulated_second_caller_pid = os.getpid() + 12345
        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            validate_workspace_concurrency(
                self.repo_root,
                module_slug,
                current_pid=simulated_second_caller_pid,
            )
        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn("concurrency conflict", str(ctx.exception).lower())

    def test_ERR_DISK_03_unexpired_timestamp_concurrency_collision_rejection(self) -> None:
        """
        [ERR-DISK-03]: Unexpired lock timestamp triggers collision rejection even if PID is not active.
        """
        module_slug = "user-profile-sync"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Write lock with simulated non-existent PID but unexpired timestamp (created 5 seconds ago)
        dead_pid = 99999999
        active_lock_path = ws_dir / ".lock"
        active_lock_path.write_text(
            json.dumps({
                "pid": dead_pid,
                "timestamp": time.time() - 5.0,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "module_slug": module_slug,
                "ttl_seconds": 3600,
            }),
            encoding="utf-8",
        )

        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            validate_workspace_concurrency(
                self.repo_root,
                module_slug,
                current_pid=os.getpid(),
                lock_timeout_seconds=3600.0,
            )
        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn("concurrency conflict", str(ctx.exception).lower())

    def test_ERR_DISK_03_stale_lock_reclamation(self) -> None:
        """
        [ERR-DISK-03]: Dead PID AND expired timestamp constitutes a stale lock that is safely reclaimed.
        """
        module_slug = "inventory-ledger"
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = ws_paths["workspace"]

        # Write stale lock: dead PID and expired timestamp (created 7200 seconds ago, ttl=3600)
        dead_pid = 99999999
        stale_lock_path = ws_dir / ".lock"
        stale_lock_path.write_text(
            json.dumps({
                "pid": dead_pid,
                "timestamp": time.time() - 7200.0,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "module_slug": module_slug,
                "ttl_seconds": 3600,
            }),
            encoding="utf-8",
        )

        status = validate_workspace_concurrency(
            self.repo_root,
            module_slug,
            current_pid=os.getpid(),
            lock_timeout_seconds=3600.0,
            reclaim_stale=True,
        )
        self.assertTrue(status.get("stale_reclaimed", False))
        self.assertFalse(stale_lock_path.exists())

    def test_ERR_DISK_03_workspace_lock_context_manager(self) -> None:
        """
        [ERR-DISK-03]: workspace_lock context manager guarantees safe acquisition and release.
        """
        module_slug = "checkout-flow"
        init_architecture_workspace(self.repo_root, module_slug)

        lock_path = self.repo_root / ".scratch" / "architecture" / module_slug / ".lock"
        self.assertFalse(lock_path.exists())

        with workspace_lock(self.repo_root, module_slug) as acquired_lock:
            self.assertTrue(acquired_lock.is_file())
            self.assertEqual(acquired_lock, lock_path)

        self.assertFalse(lock_path.exists(), "Lock must be released upon exiting context")

    def test_ERR_DISK_01_and_03_in_skill_markdown(self) -> None:
        """
        Verifies [ERR-DISK-01] and [ERR-DISK-03] requirements and invariants are codified in SKILL.md.
        """
        content = self.skill_content
        self.assertIn("[ERR-DISK-01]", content)
        self.assertIn("[ERR-DISK-03]", content)
        self.assertRegex(content, r"(?i)clean\s+stale\s+cache\s+eviction|evicts\s+all\s+prior\s+aborted")
        self.assertRegex(content, r"(?i)concurrency\s+lock|collision\s+prevention")
        self.assertIn(".scratch/architecture/<module-slug>/.lock", content)

    def test_ERR_DISK_03_cli_concurrency_and_lock_operations(self) -> None:
        """
        [ERR-DISK-03]: CLI handles --acquire-lock, --check-concurrency, and --release-lock.
        """
        from scripts.internal.verify_architecture_workspace import main

        module_slug = "cli-lock-module"
        init_architecture_workspace(self.repo_root, module_slug)

        # Acquire lock via CLI
        code_acquire = main(["--root", str(self.repo_root), "--module-slug", module_slug, "--acquire-lock"])
        self.assertEqual(code_acquire, 0)
        lock_file = self.repo_root / ".scratch" / "architecture" / module_slug / ".lock"
        self.assertTrue(lock_file.is_file())

        # Check concurrency passes for owning process
        code_check = main(["--root", str(self.repo_root), "--module-slug", module_slug, "--check-concurrency"])
        self.assertEqual(code_check, 0)

        # Release lock via CLI
        code_release = main(["--root", str(self.repo_root), "--module-slug", module_slug, "--release-lock"])
        self.assertEqual(code_release, 0)
        self.assertFalse(lock_file.is_file())


class TestSCOPEArchitectureExecutionScopes(unittest.TestCase):
    """
    Test suite validating the Dual Architecture Execution Scopes & Workflow Integration
    ([SCOPE-01], [SCOPE-02], [SCOPE-03], [ERR-SCOPE-01], [EDGE-SCOPE-01], [ERR-SCOPE-02], [EDGE-SCOPE-02]).
    Enforces Survey-First Discovery (Scope 1), Targeted Module Deepening (Scope 2),
    and Single-Turn Direct Escape Hatch (Scope 3).
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_scope_pipeline_")
        self.repo_root = Path(self.temp_dir).resolve()
        (self.repo_root / "src" / "auth").mkdir(parents=True, exist_ok=True)
        (self.repo_root / "src" / "utils").mkdir(parents=True, exist_ok=True)
        self.skill_path = REPO_ROOT / "skills" / "improve-codebase-architecture" / "SKILL.md"
        self.assertTrue(self.skill_path.is_file(), "skills/improve-codebase-architecture/SKILL.md must exist")
        self.skill_content = self.skill_path.read_text(encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_dual_execution_scopes(self) -> None:
        """
        Target Seam Seam-Binding: tests/test_architecture_swarm.py#test_dual_execution_scopes.
        Exercises dual operational execution scopes across Scope 1 (Survey-First Discovery),
        Scope 2 (Targeted Module Deepening), and Scope 3 (--direct single-turn hotfix).
        """
        scope1_cfg = resolve_architecture_execution_scope([], repo_root=self.repo_root, git_commit_count=50)
        self.assertEqual(scope1_cfg.scope, SCOPE_1_SURVEY)
        self.assertTrue(scope1_cfg.is_survey)
        self.assertFalse(scope1_cfg.is_targeted)
        self.assertFalse(scope1_cfg.is_direct)
        self.assertIsNone(scope1_cfg.module_path)
        self.assertFalse(scope1_cfg.fallback_active)

        candidate_ws = transition_survey_candidate_to_swarm(self.repo_root, "src/auth/session-token.ts")
        self.assertTrue(candidate_ws["workspace"].is_dir())
        self.assertTrue(candidate_ws["proposals"].is_dir())
        self.assertTrue(candidate_ws["critiques"].is_dir())

        sample_file = self.repo_root / "src" / "auth" / "session-token.ts"
        sample_file.write_text("export interface SessionToken {}", encoding="utf-8")
        scope2_cfg = resolve_architecture_execution_scope(["src/auth/session-token.ts"], repo_root=self.repo_root)
        self.assertEqual(scope2_cfg.scope, SCOPE_2_TARGETED)
        self.assertTrue(scope2_cfg.is_targeted)
        self.assertFalse(scope2_cfg.is_survey)
        self.assertEqual(scope2_cfg.module_slug, "session-token")
        self.assertIsNotNone(scope2_cfg.workspace_paths)
        self.assertTrue(scope2_cfg.workspace_paths["workspace"].is_dir())

        helper_file = self.repo_root / "src" / "utils" / "string-formatter.ts"
        helper_file.write_text("export function formatStr(): string { return ''; }", encoding="utf-8")
        scope3_cfg = resolve_architecture_execution_scope(["--direct", "src/utils/string-formatter.ts"], repo_root=self.repo_root)
        self.assertEqual(scope3_cfg.scope, SCOPE_3_DIRECT)
        self.assertTrue(scope3_cfg.is_direct)
        self.assertEqual(scope3_cfg.module_slug, "string-formatter")

    def test_SCOPE_01_whole_repo_survey_discovery_and_transition(self) -> None:
        """
        [SCOPE-01]: GIVEN an operator invoking /improve-codebase-architecture without path arguments,
        WHEN Phase 1 (Scoping & Churn Analysis) executes,
        THEN the engine analyzes git commit churn across the last 50 commits to identify hotspot modules,
        AND the engine generates visual candidate cards in .scratch/reports/<timestamp>.html and launches scripts/serve-report.sh,
        AND the coordinator prompts the operator for candidate selection via ask_question,
        AND upon operator selection, the engine automatically transitions the chosen module into the 3-Stage Design It Twice swarm under .scratch/architecture/<selected-module-slug>/.
        """
        content = self.skill_content

        self.assertIn("[SCOPE-01]", content)
        self.assertRegex(content, r"(?i)last\s+50\s+commits|commit\s+churn")
        self.assertRegex(content, r"\.scratch/reports/.*?\.html|\.scratch/reports/<timestamp>")
        self.assertIn("scripts/serve-report.sh", content)
        self.assertIn("ask_question", content)
        self.assertIn(".scratch/architecture/<selected-module-slug>/", content)

        scope_cfg = resolve_architecture_execution_scope([], repo_root=self.repo_root, git_commit_count=50)
        self.assertEqual(scope_cfg.scope, SCOPE_1_SURVEY)
        self.assertTrue(scope_cfg.is_survey)
        self.assertIsNone(scope_cfg.module_path)
        self.assertIsNone(scope_cfg.module_slug)

        ws_paths = transition_survey_candidate_to_swarm(self.repo_root, "src/billing/payment-gateway.ts")
        expected_ws = self.repo_root / ".scratch" / "architecture" / "payment-gateway"
        self.assertEqual(ws_paths["workspace"], expected_ws)
        self.assertTrue(expected_ws.is_dir())
        self.assertTrue(ws_paths["proposals"].is_dir())
        self.assertTrue(ws_paths["critiques"].is_dir())

    def test_SCOPE_02_targeted_module_deepening_direct_invocation(self) -> None:
        """
        [SCOPE-02]: GIVEN an operator invoking /improve-codebase-architecture <module-path> with an explicit module path,
        WHEN the command executes,
        THEN the engine bypasses repository-wide git churn analysis and initial survey report generation,
        AND the engine immediately initializes .scratch/architecture/<module-slug>/,
        AND the engine directly launches the 3-Stage Design It Twice swarm targeting the specified module seam.
        """
        content = self.skill_content

        self.assertIn("[SCOPE-02]", content)
        self.assertRegex(content, r"(?i)bypasses\s+repository-wide|bypasses.*?churn")
        self.assertRegex(content, r"(?i)immediately\s+initializes.*?\.scratch/architecture/")
        self.assertRegex(content, r"(?i)directly\s+launches.*?swarm")

        target_file = self.repo_root / "src" / "auth" / "token-service.ts"
        target_file.write_text("export interface TokenService { verify(): boolean; }", encoding="utf-8")

        scope_cfg = resolve_architecture_execution_scope(["src/auth/token-service.ts"], repo_root=self.repo_root)
        self.assertEqual(scope_cfg.scope, SCOPE_2_TARGETED)
        self.assertTrue(scope_cfg.is_targeted)
        self.assertFalse(scope_cfg.is_survey)
        self.assertEqual(scope_cfg.module_slug, "token-service")
        self.assertIsNotNone(scope_cfg.workspace_paths)

        expected_ws = self.repo_root / ".scratch" / "architecture" / "token-service"
        self.assertEqual(scope_cfg.workspace_paths["workspace"], expected_ws)
        self.assertTrue(expected_ws.is_dir())
        self.assertTrue(scope_cfg.workspace_paths["proposals"].is_dir())
        self.assertTrue(scope_cfg.workspace_paths["critiques"].is_dir())

    def test_SCOPE_03_single_turn_direct_escape_hatch(self) -> None:
        """
        [SCOPE-03]: GIVEN an operator invoking /improve-codebase-architecture --direct <module-path> for a minor internal helper,
        WHEN the command executes,
        THEN the coordinator is permitted to sketch an improved deep interface directly in the primary session in a single turn without spawning background subagents,
        AND the coordinator verifies the proposal against Total TypeScript standards and the Deletion Test,
        AND the coordinator presents the sketch and concludes with Recommend-and-Stop.
        """
        content = self.skill_content

        self.assertIn("[SCOPE-03]", content)
        self.assertIn("--direct", content)
        self.assertRegex(content, r"(?i)single-turn|single\s+turn")
        self.assertIn("Total TypeScript", content)
        self.assertIn("Deletion Test", content)
        self.assertIn("Recommend-and-Stop", content)

        util_file = self.repo_root / "src" / "utils" / "date-parser.ts"
        util_file.write_text("export function parseDate(d: string): Date { return new Date(d); }", encoding="utf-8")

        scope_cfg = resolve_architecture_execution_scope(["--direct", "src/utils/date-parser.ts"], repo_root=self.repo_root)
        self.assertEqual(scope_cfg.scope, SCOPE_3_DIRECT)
        self.assertTrue(scope_cfg.is_direct)
        self.assertEqual(scope_cfg.module_slug, "date-parser")

    def test_ERR_SCOPE_01_non_existent_module_path_rejection(self) -> None:
        """
        [ERR-SCOPE-01]: GIVEN an operator invoking /improve-codebase-architecture <module-path>,
        WHEN <module-path> does not exist on disk or resolves to an invalid target,
        THEN the path validator intercepts the command with exit code 1,
        AND the coordinator emits an actionable error message indicating the file was not found,
        AND no subagents or architecture scratch directories are spawned.
        """
        content = self.skill_content

        self.assertIn("[ERR-SCOPE-01]", content)
        self.assertRegex(content, r"(?i)does\s+not\s+exist|file\s+not\s+found|non-existent")
        self.assertRegex(content, r"(?i)exit\s+code\s+1")

        non_existent_path = "src/auth/ghost-service.ts"
        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            resolve_architecture_execution_scope([non_existent_path], repo_root=self.repo_root)

        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn("not found", str(ctx.exception).lower())
        self.assertIn(non_existent_path, str(ctx.exception))

        ws_candidate = self.repo_root / ".scratch" / "architecture" / "ghost-service"
        self.assertFalse(ws_candidate.exists(), "No architecture workspace should be initialized on invalid path")

    def test_ERR_SCOPE_01_directory_target_rejection(self) -> None:
        """
        [ERR-SCOPE-01]: When <module-path> resolves to an existing directory instead of a module file,
        the validator intercepts the command with exit code 1 and prevents workspace creation.
        """
        dir_path = self.repo_root / "src" / "auth"
        self.assertTrue(dir_path.is_dir())

        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            resolve_architecture_execution_scope(["src/auth"], repo_root=self.repo_root)

        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn("invalid target", str(ctx.exception).lower())

        ws_candidate = self.repo_root / ".scratch" / "architecture" / "auth"
        self.assertFalse(ws_candidate.exists(), "No architecture workspace should be initialized on directory target")

    def test_ERR_SCOPE_01_whitespace_only_path_rejection(self) -> None:
        """
        [ERR-SCOPE-01]: Reject empty or whitespace-only paths with exit code 1 rather than silently starting Scope 1.
        """
        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            resolve_architecture_execution_scope(["   "], repo_root=self.repo_root)
        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn("empty or whitespace only", str(ctx.exception).lower())

    def test_ERR_SCOPE_01_default_repo_root_validation(self) -> None:
        """
        [ERR-SCOPE-01]: When repo_root is None, resolution falls back to cwd and enforces disk validation.
        """
        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            resolve_architecture_execution_scope(["src/nonexistent-absent-ghost.ts"], repo_root=None)
        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn("not found", str(ctx.exception).lower())

    def test_EDGE_SCOPE_01_survey_candidate_rejection_and_adr_recording_offer(self) -> None:
        """
        [EDGE-SCOPE-01]: GIVEN an operator reviewing candidate cards generated during Scope 1 survey,
        WHEN the operator rejects the deepening candidates with a load-bearing architectural reason,
        THEN the coordinator records the rejection rationale,
        AND the coordinator offers to capture the decision as an ADR in docs/adr/ via ask_question to prevent future reviews from re-suggesting the rejected pattern.
        """
        content = self.skill_content

        self.assertIn("[EDGE-SCOPE-01]", content)
        self.assertRegex(content, r"(?i)rejection\s+rationale|rejects\s+the\s+deepening")
        self.assertIn("docs/adr/", content)
        self.assertIn("ask_question", content)

        offer = build_adr_offer_on_rejection(
            module_name="token-service",
            rejection_reason="Regulatory compliance model mandates separate deployment units for token generation.",
        )
        self.assertEqual(offer["module"], "token-service")
        self.assertIn("Regulatory compliance", offer["rejection_reason"])
        self.assertIn("docs/adr/", offer["suggested_adr_path"])
        self.assertIn("ask_question_prompt", offer)
        self.assertIn("[EDGE-SCOPE-01]", offer["ask_question_prompt"])
        self.assertIn("options", offer)
        self.assertTrue(len(offer["options"]) >= 2)

    def test_EDGE_SCOPE_01_empty_rejection_reason_validation(self) -> None:
        """
        [EDGE-SCOPE-01]: Empty or whitespace rejection reason raises error with exit code 1.
        """
        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            build_adr_offer_on_rejection("token-service", "   ")
        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn("empty or whitespace", str(ctx.exception).lower())

    def test_ERR_SCOPE_02_ambiguous_or_conflicting_execution_flags(self) -> None:
        """
        [ERR-SCOPE-02]: GIVEN an operator invoking /improve-codebase-architecture with conflicting arguments,
        such as passing --direct without specifying a target <module-path> or combining survey mode with targeted deepening flags,
        WHEN the CLI argument parser processes the command,
        THEN the argument validator rejects the command with exit code 1,
        AND the coordinator emits precise syntax usage showing that --direct requires a concrete file path,
        AND the engine halts prior to initiating churn analysis or directory creation.
        """
        content = self.skill_content

        self.assertIn("[ERR-SCOPE-02]", content)
        self.assertRegex(content, r"(?i)conflicting\s+arguments|--direct\s+without\s+specifying")
        self.assertRegex(content, r"(?i)exit\s+code\s+1")

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_no_path:
            resolve_architecture_execution_scope(["--direct"], repo_root=self.repo_root)
        self.assertEqual(ctx_no_path.exception.exit_code, 1)
        self.assertIn("--direct requires a concrete file path", str(ctx_no_path.exception))

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_too_many:
            resolve_architecture_execution_scope(["--direct", "file1.ts", "file2.ts"], repo_root=self.repo_root)
        self.assertEqual(ctx_too_many.exception.exit_code, 1)

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_conflicting:
            resolve_architecture_execution_scope(["file1.ts", "file2.ts"], repo_root=self.repo_root)
        self.assertEqual(ctx_conflicting.exception.exit_code, 1)
        self.assertIn("conflicting", str(ctx_conflicting.exception).lower())

    def test_ERR_SCOPE_02_survey_flag_combinations_and_unknown_flags(self) -> None:
        """
        [ERR-SCOPE-02]: Survey mode flags combinations, duplicate --direct, and unrecognized flags.
        """
        survey_cfg = resolve_architecture_execution_scope(["--survey"], repo_root=self.repo_root, git_commit_count=50)
        self.assertEqual(survey_cfg.scope, SCOPE_1_SURVEY)

        sample_file = self.repo_root / "src" / "auth" / "sample.ts"
        sample_file.write_text("export const x = 1;", encoding="utf-8")

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_survey_conflict:
            resolve_architecture_execution_scope(["--survey", "src/auth/sample.ts"], repo_root=self.repo_root)
        self.assertEqual(ctx_survey_conflict.exception.exit_code, 1)
        self.assertIn("combining survey mode", str(ctx_survey_conflict.exception).lower())

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_dup:
            resolve_architecture_execution_scope(["--direct", "--direct", "src/auth/sample.ts"], repo_root=self.repo_root)
        self.assertEqual(ctx_dup.exception.exit_code, 1)
        self.assertIn("duplicate --direct", str(ctx_dup.exception).lower())

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_unknown:
            resolve_architecture_execution_scope(["--unsupported-flag"], repo_root=self.repo_root)
        self.assertEqual(ctx_unknown.exception.exit_code, 1)
        self.assertIn("unrecognized flag", str(ctx_unknown.exception).lower())

    def test_EDGE_SCOPE_02_shallow_or_sparse_commit_history_fallback(self) -> None:
        """
        [EDGE-SCOPE-02]: GIVEN a newly initialized repository or shallow git clone (--depth 1) containing fewer than 5 commits,
        WHEN Phase 1 (Scoping & Churn Analysis) executes git log -n 50,
        THEN the churn analyzer detects insufficient commit history (< 5 commits) without crashing,
        AND the engine automatically falls back from churn-based hotspot ranking to structural AST complexity scanning across public exported interfaces,
        AND the coordinator informs the operator of the fallback mode in the survey summary report.
        """
        content = self.skill_content

        self.assertIn("[EDGE-SCOPE-02]", content)
        self.assertRegex(content, r"(?i)fewer\s+than\s+5\s+commits|< 5 commits|shallow\s+git\s+clone")
        self.assertRegex(content, r"(?i)structural\s+ast\s+complexity")
        self.assertRegex(content, r"(?i)without\s+crashing")

        churn_sparse = analyze_repository_churn(repo_root=self.repo_root, git_commit_count=3)
        self.assertTrue(churn_sparse["fallback_active"])
        self.assertEqual(churn_sparse["fallback_mode"], "structural_ast_complexity")
        self.assertIn("[EDGE-SCOPE-02]", churn_sparse["summary_note"])
        self.assertIn("AST complexity", churn_sparse["summary_note"])
        self.assertEqual(churn_sparse["hotspots"], [])

        churn_normal = analyze_repository_churn(repo_root=self.repo_root, git_commit_count=50)
        self.assertFalse(churn_normal["fallback_active"])
        self.assertIsNone(churn_normal["fallback_mode"])
        self.assertIsInstance(churn_normal["hotspots"], list)

    def test_slugify_module_path_consistency_and_edge_cases(self) -> None:
        """
        Validates module slugification across Path and string inputs, PascalCase conversions,
        compound extensions (.service.ts, .test.ts, .d.ts), and invalid inputs.
        """
        self.assertEqual(slugify_module_path(Path("src/auth/token-service.service.ts")), "token-service-service")
        self.assertEqual(slugify_module_path("src/auth/token-service.service.ts"), "token-service-service")

        self.assertEqual(slugify_module_path(Path("src/auth/session.token.ts")), "session-token")
        self.assertEqual(slugify_module_path("src/auth/session.token.ts"), "session-token")

        self.assertEqual(slugify_module_path("src/auth/TokenService.ts"), "token-service")
        self.assertEqual(slugify_module_path("src/billing/OrderIntakePipeline.spec.ts"), "order-intake-pipeline")
        self.assertEqual(slugify_module_path("src/types/token-provider.d.ts"), "token-provider")

        with self.assertRaises(ArchitectureWorkspaceError):
            slugify_module_path("   ")
        with self.assertRaises(ArchitectureWorkspaceError):
            slugify_module_path(".")

    def test_SCOPE_CLI_execution_via_main(self) -> None:
        """
        Validates CLI execution of scope resolution via main() conforming to [SCOPE-01], [SCOPE-02], [SCOPE-03].
        """
        from scripts.internal.verify_architecture_workspace import main

        code_s1 = main(["--root", str(self.repo_root), "--resolve-scope"])
        self.assertEqual(code_s1, 0)

        target_file = self.repo_root / "src" / "auth" / "cli-target.ts"
        target_file.write_text("export const cli = true;", encoding="utf-8")

        code_s2 = main(["--root", str(self.repo_root), "--resolve-scope", "src/auth/cli-target.ts"])
        self.assertEqual(code_s2, 0)

        code_s3 = main(["--root", str(self.repo_root), "--resolve-scope", "--direct", "src/auth/cli-target.ts"])
        self.assertEqual(code_s3, 0)

        code_err_direct = main(["--root", str(self.repo_root), "--resolve-scope", "--direct"])
        self.assertEqual(code_err_direct, 1)

        code_err_not_found = main(["--root", str(self.repo_root), "--resolve-scope", "src/auth/absent-file.ts"])
        self.assertEqual(code_err_not_found, 1)

    def _create_valid_gate_workspace(self, module_slug: str = "order-pipeline") -> Path:
        """Helper to create a fully compliant architecture workspace for Double-Verification Gate."""
        ws_paths = init_architecture_workspace(self.repo_root, module_slug)
        ws_dir = Path(ws_paths["workspace"])
        proposals_dir = ws_dir / "proposals"
        critiques_dir = ws_dir / "critiques"

        proposal_template = """# {title}

## 1. Architectural Seam & Problem Context
Encapsulates order intake, pricing logic, and transaction boundaries.

## 2. Public Interface Definition (TypeScript Signature)
```ts
import { z } from "zod";

export const OrderSchema = z.object({
  id: z.string().min(1),
  amountCents: z.number().int().positive(),
});
export type Order = z.infer<typeof OrderSchema>;

export type OrderError = "INSUFFICIENT_FUNDS" | "DUPLICATE_ORDER";

export type OrderResult =
  | { success: true; orderId: string; timestamp: number }
  | { success: false; error: OrderError };

export interface OrderPipeline {
  submitOrder(order: Order): Promise<OrderResult>;
  cancelOrder(orderId: string): Promise<OrderResult>;
}
```

## 3. Ousterhout Depth Ratio & Interface Simplicity
Ousterhout depth ratio: 8.2. Interface simplicity (2 simple entry points) conceals internal complexity of validation stages, currency conversion, locking, and audit persistence across 380 lines.

## 4. Deletion Test Justification
Passes the Deletion Test: complexity concentrates behind the interface rather than dispersing across callers. Removing the module directory leaves exactly 2 call sites in the API router cleanly removable with zero cascading breakage across other subsystems.

## 5. Archetypal Trade-Offs
Minimalist surface area requires extensions to be added directly to internal modules.
"""

        (proposals_dir / "variant-a.md").write_text(
            proposal_template.replace("{title}", "Variant A (Minimalist Deep Module)"), encoding="utf-8"
        )
        (proposals_dir / "variant-b.md").write_text(
            proposal_template.replace("{title}", "Variant B (Extensible Builder)"), encoding="utf-8"
        )
        (proposals_dir / "variant-c.md").write_text(
            proposal_template.replace("{title}", "Variant C (Common-Path Zero-Config)"), encoding="utf-8"
        )

        critique_content = """# Stage 2 Cross-Examination Critique

## 1. Edge-Case Failure Modes & Unhandled Vulnerabilities
Evaluated edge-case failure modes under network partition and duplicate payloads.

## 2. Hidden Cognitive Friction & Call-Site Burden
Audited call-site cognitive friction and cognitive load for client callers.

## 3. Leaky Abstractions & Seam Fragility
No leaky abstraction detected across the public boundary.

## 4. Deletion Test Evaluation
Conforms to Deletion Test with zero cascading breakage.

## 5. Two-Adapter Law Compliance
Verifies Two-Adapter Law with distinct production and in-memory test adapters.
"""
        (critiques_dir / "variant-a-critique.md").write_text(critique_content, encoding="utf-8")
        (critiques_dir / "variant-b-critique.md").write_text(critique_content, encoding="utf-8")
        (critiques_dir / "variant-c-critique.md").write_text(critique_content, encoding="utf-8")

        debate_content = """# Cross-Examination Debate Matrix

| Variant | Interface Surface Width | Hidden Complexity | Adversarial Vulnerabilities | Counter-Defenses |
|---|---|---|---|---|
| Variant A | 2 entry points | State machine | Edge cases | Schema guard |
| Variant B | Builder pattern | Middleware | Configuration overhead | Defaults |
| Variant C | Single function | Deep engine | Extensibility ceiling | Escape hatch |

## Optimal Hybrid Design
Layer a Common-Path entry point over the Variant A Minimalist Deep core.
"""
        (ws_dir / "debate-matrix.md").write_text(debate_content, encoding="utf-8")

        migration_content = """# Migration Assessment
## Caller Blast Radius Score
- Distinct Caller Files: 1
- Total Invocation Sites: 2

## Affected Call Sites
- `src/api/routes.ts`: line 42: `submitOrder(order)`
"""
        (ws_dir / "migration-assessment.md").write_text(migration_content, encoding="utf-8")

        html_content = render_report_html(
            repo_root=self.repo_root,
            module_slug=module_slug,
            module_title="Order Intake Pipeline",
            debate_matrix_content=debate_content,
            hybrid_summary="Common-Path layered over Minimalist Deep core.",
        )
        (ws_dir / "report.html").write_text(html_content, encoding="utf-8")

        return ws_dir

    def test_GATE_01_four_tier_verification_execution_and_gate_clearance(self) -> None:
        """
        [GATE-01]: GIVEN Stage 3 has completed its synthesis and migration assessment,
        WHEN the coordinator triggers the Double-Verification Gate,
        THEN Tier 1 mechanically asserts existence and non-zero size of all required workspace files
        (proposals/variant-[a|b|c].md, critiques/, debate-matrix.md, migration-assessment.md, report.html),
        AND Tier 2 validates that all proposed TypeScript interfaces contain valid syntax, zero unannotated any,
        explicit boundary schemas, and discriminated error unions,
        AND Tier 3 verifies that proposals document the Ousterhout depth ratio and pass the Deletion Test,
        AND Tier 4 launches scripts/serve-report.sh and verifies HTTP 200 response on the assigned preview port,
        AND upon all 4 tiers passing with exit code 0, the coordinator declares verification clearance.
        """
        content = self.skill_content

        self.assertIn("[GATE-01]", content)
        self.assertIn("Double-Verification Gate", content)
        self.assertRegex(content, r"(?is)tier\s*1.*?workspace\s+files|tier\s*1.*?(?:physical\s+disk|physical\s+workspace)")
        self.assertRegex(content, r"(?is)tier\s*2.*?typescript\s+interface|zero\s+unannotated\s+any")
        self.assertRegex(content, r"(?is)tier\s*3.*?ousterhout\s+depth|deletion\s+test")
        self.assertRegex(content, r"(?is)tier\s*4.*?serve-report\.sh|http\s+200")
        self.assertRegex(content, r"(?i)exit\s+code\s+0")

        module_slug = "order-pipeline"
        self._create_valid_gate_workspace(module_slug)

        # Execute programmatic 4-tier verification gate
        result = execute_double_verification_gate(
            repo_root=self.repo_root,
            module_slug=module_slug,
            start_port=4173,
            max_port=4180,
            skip_daemon_launch=True,
        )

        self.assertIsInstance(result, DoubleVerificationResult)
        self.assertTrue(result.is_valid)
        self.assertEqual(result.exit_code, 0)
        self.assertTrue(result.tier1_passed)
        self.assertTrue(result.tier2_passed)
        self.assertTrue(result.tier3_passed)
        self.assertTrue(result.tier4_passed)
        self.assertEqual(result.errors, [])
        self.assertIsNotNone(result.preview_url)
        self.assertIn("4173", result.preview_url)

        # Lean summary protocol (bounded to <= 15 lines)
        self.assertIsNotNone(result.lean_summary)
        summary_lines = result.lean_summary.strip().splitlines()
        self.assertLessEqual(len(summary_lines), 15, "Chat output must be strictly bounded to <= 15 lines")
        self.assertIn("file://", result.lean_summary)
        self.assertIn(result.preview_url, result.lean_summary)

    def test_GATE_02_preview_server_daemon_launch_and_url_confirmation(self) -> None:
        """
        [GATE-02]: GIVEN valid HTML report generated at .scratch/architecture/<module-slug>/report.html,
        WHEN Tier 4 executes,
        THEN the coordinator starts the report preview daemon via scripts/serve-report.sh,
        AND the script returns a reachable localhost or LAN preview URL,
        AND the coordinator captures the exact URL for inclusion in the lean chat summary.
        """
        content = self.skill_content

        self.assertIn("[GATE-02]", content)
        self.assertIn("scripts/serve-report.sh", content)
        self.assertRegex(content, r"(?i)preview\s+url")
        self.assertRegex(content, r"(?i)lean\s+(?:chat\s+)?summary|15\s+lines")

        module_slug = "preview-module"
        ws_dir = self._create_valid_gate_workspace(module_slug)
        report_file = ws_dir / "report.html"

        # Test launch_preview_daemon helper
        preview_info = launch_preview_daemon(
            report_path=report_file,
            start_port=4173,
            max_port=4180,
            verify_http=False,
        )

        self.assertIn("url", preview_info)
        self.assertIn("port", preview_info)
        self.assertIn("http://localhost:", preview_info["url"])
        self.assertTrue(preview_info["url"].endswith("/report.html"))

    def test_ERR_GATE_01_rejection_of_invalid_typescript_syntax_or_missing_deletion_test(self) -> None:
        """
        [ERR-GATE-01]: GIVEN an architecture proposal containing invalid TypeScript syntax,
        blind type assertions (as unknown as T), unannotated any, or omitting the Deletion Test justification,
        WHEN Tier 2 or Tier 3 executes,
        THEN the gate fails with exit code 1, emitting specific syntactic or architectural violation details,
        AND the coordinator rejects the proposal, returning it to Stage 3 for remediation,
        AND no summary is delivered to the operator until all verification checks pass cleanly.
        """
        content = self.skill_content

        self.assertIn("[ERR-GATE-01]", content)
        self.assertRegex(content, r"(?i)invalid\s+typescript|blind\s+type\s+assertion|unannotated\s+any")
        self.assertRegex(content, r"(?i)deletion\s+test\s+justification")
        self.assertRegex(content, r"(?i)exit\s+code\s+1")

        module_slug = "bad-ts-module"
        ws_dir = self._create_valid_gate_workspace(module_slug)
        proposal_a = ws_dir / "proposals" / "variant-a.md"

        # 1. Proposal with unannotated any
        bad_any_content = proposal_a.read_text(encoding="utf-8").replace(
            "export interface OrderPipeline {",
            "export interface OrderPipeline {\n  handleAny(data: any): any;",
        )
        proposal_a.write_text(bad_any_content, encoding="utf-8")
        tier2_ok, tier2_errs = verify_tier2_interfaces(self.repo_root, module_slug)
        self.assertFalse(tier2_ok)
        self.assertTrue(any("any" in err.lower() for err in tier2_errs))

        # 2. Proposal with blind type assertion (as unknown as T)
        bad_assertion_content = proposal_a.read_text(encoding="utf-8").replace(
            "handleAny(data: any): any;",
            "badCast(data: string): OrderResult {\n    return data as unknown as OrderResult;\n  }",
        )
        proposal_a.write_text(bad_assertion_content, encoding="utf-8")
        tier2_ok, tier2_errs = verify_tier2_interfaces(self.repo_root, module_slug)
        self.assertFalse(tier2_ok)
        self.assertTrue(any("as unknown as" in err.lower() or "blind type assertion" in err.lower() for err in tier2_errs))

        # 3. Proposal with missing boundary schema
        proposal_no_schema = proposal_a.read_text(encoding="utf-8").replace("import { z } from \"zod\";", "").replace("z.object", "// no schema")
        proposal_a.write_text(proposal_no_schema, encoding="utf-8")
        tier2_ok, tier2_errs = verify_tier2_interfaces(self.repo_root, module_slug)
        self.assertFalse(tier2_ok)
        self.assertTrue(any("schema" in err.lower() for err in tier2_errs))

        # Restore valid proposal A, then corrupt Deletion Test (Tier 3)
        self._create_valid_gate_workspace(module_slug)
        proposal_no_deletion = proposal_a.read_text(encoding="utf-8").replace(
            "## 4. Deletion Test Justification", "## 4. Alternate Notes"
        ).replace("Deletion Test", "Skipped Section")
        proposal_a.write_text(proposal_no_deletion, encoding="utf-8")

        tier3_ok, tier3_errs = verify_tier3_depth_and_deletion(self.repo_root, module_slug)
        self.assertFalse(tier3_ok)
        self.assertTrue(any("deletion test" in err.lower() for err in tier3_errs))

        # Test execute_double_verification_gate failure with exit code 1
        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            execute_double_verification_gate(
                repo_root=self.repo_root,
                module_slug=module_slug,
                skip_daemon_launch=True,
            )
        self.assertEqual(ctx.exception.exit_code, 1)

    def test_ERR_GATE_02_missing_required_workspace_disk_artifacts(self) -> None:
        """
        [ERR-GATE-02]: GIVEN a completed swarm where debate-matrix.md or migration-assessment.md
        failed to write to .scratch/architecture/<module-slug>/,
        WHEN Tier 1 executes,
        THEN the gate detects the missing file(s) and halts with exit code 1,
        AND the coordinator reports the missing workspace artifact and blocks presentation to the operator,
        AND the gate prevents partial or corrupted design handoffs.
        """
        content = self.skill_content

        self.assertIn("[ERR-GATE-02]", content)
        self.assertRegex(content, r"(?i)missing\s+required\s+workspace|debate-matrix\.md|migration-assessment\.md")
        self.assertRegex(content, r"(?i)halts\s+with\s+exit\s+code\s+1")

        module_slug = "missing-files-module"
        ws_dir = self._create_valid_gate_workspace(module_slug)

        # Remove debate-matrix.md
        (ws_dir / "debate-matrix.md").unlink()
        tier1_ok, tier1_errs = verify_tier1_artifacts(self.repo_root, module_slug)
        self.assertFalse(tier1_ok)
        self.assertTrue(any("debate-matrix.md" in err for err in tier1_errs))

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_matrix:
            execute_double_verification_gate(
                repo_root=self.repo_root,
                module_slug=module_slug,
                skip_daemon_launch=True,
            )
        self.assertEqual(ctx_matrix.exception.exit_code, 1)
        self.assertIn("debate-matrix.md", str(ctx_matrix.exception))

        # Restore matrix, remove migration-assessment.md
        (ws_dir / "debate-matrix.md").write_text("# Matrix", encoding="utf-8")
        (ws_dir / "migration-assessment.md").unlink()
        tier1_ok, tier1_errs = verify_tier1_artifacts(self.repo_root, module_slug)
        self.assertFalse(tier1_ok)
        self.assertTrue(any("migration-assessment.md" in err for err in tier1_errs))

    def test_ERR_GATE_03_preview_server_port_collision_and_fallback_exhaustion(self) -> None:
        """
        [ERR-GATE-03]: GIVEN the default preview server port (4173) is already bound by an existing process,
        WHEN Tier 4 executes scripts/serve-report.sh,
        THEN the preview server script automatically attempts binding to incremental fallback ports (4174 through 4180),
        AND if all fallback ports are exhausted or socket binding is prohibited by system policy, the verification gate halts with exit code 1,
        AND the coordinator reports the preview daemon bind failure while outputting the absolute file path for offline browser inspection.
        """
        import socket

        content = self.skill_content

        self.assertIn("[ERR-GATE-03]", content)
        self.assertRegex(content, r"(?i)4173|4174\s+through\s+4180|incremental\s+fallback\s+ports")
        self.assertRegex(content, r"(?i)exhausted|bind\s+failure")
        self.assertRegex(content, r"(?i)offline\s+browser\s+inspection|absolute\s+file\s+path")

        module_slug = "port-collision-module"
        ws_dir = self._create_valid_gate_workspace(module_slug)
        report_file = ws_dir / "report.html"

        # Bind 4173 to force fallback to 4174
        s_4173 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s_4173.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s_4173.bind(("127.0.0.1", 4173))
            s_4173.listen(1)

            # launch_preview_daemon should find 4174
            preview_info = launch_preview_daemon(
                report_path=report_file,
                start_port=4173,
                max_port=4180,
                verify_http=False,
            )
            self.assertEqual(preview_info["port"], 4174)
        finally:
            s_4173.close()

        # Simulate exhaustion of ports 4173 through 4180
        sockets: list[socket.socket] = []
        try:
            for p in range(4173, 4181):
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    s.bind(("127.0.0.1", p))
                    s.listen(1)
                    sockets.append(s)
                except OSError:
                    pass

            with self.assertRaises(ArchitectureWorkspaceError) as ctx_exhausted:
                launch_preview_daemon(
                    report_path=report_file,
                    start_port=4173,
                    max_port=4180,
                    verify_http=False,
                )
            self.assertEqual(ctx_exhausted.exception.exit_code, 1)
            self.assertIn("[ERR-GATE-03]", str(ctx_exhausted.exception))
            self.assertIn(str(report_file.resolve()), str(ctx_exhausted.exception))
        finally:
            for s in sockets:
                s.close()

    def test_EDGE_GATE_01_partial_or_zero_byte_html_report_generation_detection(self) -> None:
        """
        [EDGE-GATE-01]: GIVEN a synthesized report.html that is empty (0 bytes) or truncated before closing the </html> root tag,
        WHEN Tier 1 and Tier 4 inspect the generated HTML artifact,
        THEN the verification gate detects the incomplete file payload and fails with exit code 1,
        AND the coordinator returns the task to Stage 3 with a prescriptive error to re-render report.html from templates,
        AND the gate prevents broken or partial reports from being launched on the preview server.
        """
        content = self.skill_content

        self.assertIn("[EDGE-GATE-01]", content)
        self.assertRegex(content, r"(?i)0\s+bytes|empty|truncated.*?</html>")
        self.assertRegex(content, r"(?i)re-render\s+`?report\.html`?\s+from\s+templates")
        self.assertRegex(content, r"(?i)exit\s+code\s+1")

        module_slug = "edge-html-module"
        ws_dir = self._create_valid_gate_workspace(module_slug)
        report_file = ws_dir / "report.html"

        # 1. Zero-byte (0 bytes) report.html
        report_file.write_text("", encoding="utf-8")
        tier1_ok, tier1_errs = verify_tier1_artifacts(self.repo_root, module_slug)
        self.assertFalse(tier1_ok)
        self.assertTrue(any("[EDGE-GATE-01]" in err and "empty" in err.lower() for err in tier1_errs))

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_empty:
            execute_double_verification_gate(
                repo_root=self.repo_root,
                module_slug=module_slug,
                skip_daemon_launch=True,
            )
        self.assertEqual(ctx_empty.exception.exit_code, 1)
        self.assertIn("re-render report.html from templates", str(ctx_empty.exception))

        # 2. Truncated report.html missing </html> tag
        report_file.write_text("<!doctype html><html><body><h1>Incomplete</h1>", encoding="utf-8")
        tier1_ok, tier1_errs = verify_tier1_artifacts(self.repo_root, module_slug)
        self.assertFalse(tier1_ok)
        self.assertTrue(any("[EDGE-GATE-01]" in err and "</html>" in err for err in tier1_errs))

        with self.assertRaises(ArchitectureWorkspaceError) as ctx_truncated:
            execute_double_verification_gate(
                repo_root=self.repo_root,
                module_slug=module_slug,
                skip_daemon_launch=True,
            )
        self.assertEqual(ctx_truncated.exception.exit_code, 1)
        self.assertIn("re-render report.html from templates", str(ctx_truncated.exception))

    def test_GATE_CLI_execution_via_main(self) -> None:
        """
        Validates CLI execution of Double-Verification Gate via main() with --verify-gate.
        """
        from scripts.internal.verify_architecture_workspace import main

        module_slug = "cli-gate-module"
        self._create_valid_gate_workspace(module_slug)

        code_pass = main(["--root", str(self.repo_root), "--module-slug", module_slug, "--verify-gate"])
        self.assertEqual(code_pass, 0)

        # Corrupt file
        (self.repo_root / ".scratch" / "architecture" / module_slug / "debate-matrix.md").unlink()
        code_fail = main(["--root", str(self.repo_root), "--module-slug", module_slug, "--verify-gate"])
        self.assertEqual(code_fail, 1)


class TestPhaseRoutingAndIntegrityEvaluator(unittest.TestCase):
    """
    Test suite validating Downstream Phase Routing & Integrity Evaluator
    ([ROUT-01], [ROUT-02], [ERR-ROUT-01], [EDGE-ROUT-01], [ERR-ROUT-02], [AIRGAP-03]).
    Asserts strict phase routing recommendation based on target module classification,
    Recommend-and-Stop termination upon gate clearance, and ManifestValidator.validate_track_35_invariants.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_phase_routing_")
        self.repo_root = Path(self.temp_dir).resolve()
        self.skill_path = REPO_ROOT / "skills" / "improve-codebase-architecture" / "SKILL.md"
        self.skill_content = self.skill_path.read_text(encoding="utf-8")
        self.rules_orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.rules_orch_content = self.rules_orch_path.read_text(encoding="utf-8")
        self.rules_agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        self.rules_agents_content = self.rules_agents_path.read_text(encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_valid_gate_workspace(self, module_slug: str) -> Path:
        """Helper to scaffold a complete workspace passing the 4-tier Double-Verification Gate."""
        ws_dir = self.repo_root / ".scratch" / "architecture" / module_slug
        proposals_dir = ws_dir / "proposals"
        critiques_dir = ws_dir / "critiques"
        proposals_dir.mkdir(parents=True, exist_ok=True)
        critiques_dir.mkdir(parents=True, exist_ok=True)

        proposal_template = """# {title}

## 1. Architectural Seam & Problem Context
Encapsulates domain logic and transaction boundaries.

## 2. Public Interface Definition (TypeScript Signature)
```ts
import { z } from "zod";

export const ProcessItemSchema = z.object({
  id: z.string().min(1),
  data: z.record(z.string(), z.unknown()),
});
export type ProcessItem = z.infer<typeof ProcessItemSchema>;

export type ProcessError = "INVALID_PAYLOAD" | "EXECUTION_FAILURE";

export type ProcessResult =
  | { success: true; id: string; timestamp: number }
  | { success: false; error: ProcessError };

export interface ItemProcessor {
  processItem(item: ProcessItem): Promise<ProcessResult>;
}
```

## 3. Ousterhout Depth Ratio & Interface Simplicity
Ousterhout depth ratio: 8.5. Interface simplicity (1 simple entry point) conceals internal complexity.

## 4. Deletion Test Justification
Passes the Deletion Test: complexity concentrates behind the interface rather than dispersing across callers. Removing the module directory leaves exactly 1 call site cleanly removable with zero cascading breakage.

## 5. Archetypal Trade-Offs
Minimalist surface area requires extensions to be added directly to internal modules.
"""

        for variant in ["variant-a.md", "variant-b.md", "variant-c.md"]:
            (proposals_dir / variant).write_text(
                proposal_template.replace("{title}", f"Proposal: {variant}"),
                encoding="utf-8",
            )

        critique_content = """# Stage 2 Cross-Examination Critique

## 1. Edge-Case Failure Modes & Unhandled Vulnerabilities
Evaluated edge-case failure modes under network partition and duplicate payloads.

## 2. Hidden Cognitive Friction & Call-Site Burden
Audited call-site cognitive friction and cognitive load for client callers.

## 3. Leaky Abstractions & Seam Fragility
No leaky abstraction detected across the public boundary.

## 4. Deletion Test Evaluation
Conforms to Deletion Test with zero cascading breakage.
"""
        (critiques_dir / "critique-a-vs-b.md").write_text(critique_content, encoding="utf-8")

        debate_content = (
            "# Debate Matrix\n\n"
            "| Dimension | Variant A | Variant B | Variant C |\n"
            "| :--- | :--- | :--- | :--- |\n"
            "| Surface | 1 method | Builder | Preset |\n"
        )
        (ws_dir / "debate-matrix.md").write_text(debate_content, encoding="utf-8")

        migration_content = (
            "# Migration Assessment\n\n"
            "## Caller Blast Radius Score\n"
            "- Distinct Caller Files: 1\n"
            "- Total Invocation Sites: 1\n"
        )
        (ws_dir / "migration-assessment.md").write_text(migration_content, encoding="utf-8")

        html_content = render_report_html(
            repo_root=self.repo_root,
            module_slug=module_slug,
            module_title="Verified Module",
            debate_matrix_content=debate_content,
            hybrid_summary="Optimal hybrid design.",
        )
        (ws_dir / "report.html").write_text(html_content, encoding="utf-8")
        return ws_dir

    def test_ROUT_01_phase_routing_recommendation_brownfield_greenfield_standalone(self) -> None:
        """
        [ROUT-01]: GIVEN a verified architecture design in .scratch/architecture/<module-slug>/,
        WHEN the coordinator formulates the downstream handoff recommendation,
        THEN for a brownfield modification to an existing living specification domain,
          the coordinator recommends /to-spec --delta <domain>,
        AND for a greenfield new capability or domain without an existing living spec,
          the coordinator recommends /to-spec followed by /to-tickets,
        AND for a standalone, self-contained ticket or bug refactor,
          the coordinator recommends /implement <ticket-path>,
        AND the coordinator provides a ready-to-run starter prompt for the recommended command.
        """
        # Case 1: Brownfield modification to existing living spec domain
        module_slug = "auth-session-deepening"
        self._create_valid_gate_workspace(module_slug)
        specs_auth_dir = self.repo_root / "docs" / "specs" / "auth"
        specs_auth_dir.mkdir(parents=True, exist_ok=True)
        (specs_auth_dir / "spec.md").write_text("# Auth Living Spec\n", encoding="utf-8")

        rec_brownfield = resolve_downstream_route(
            repo_root=self.repo_root,
            module_slug=module_slug,
            target_module="src/auth/session.ts",
            forced_domain="auth",
        )
        self.assertEqual(rec_brownfield.route_type, ROUTE_BROWNFIELD_DELTA)
        self.assertIn("/to-spec --delta auth", rec_brownfield.command)
        self.assertIn("/to-spec --delta auth", rec_brownfield.starter_prompt)
        self.assertEqual(rec_brownfield.domain_slug, "auth")

        # Case 2: Greenfield new capability / domain without existing living spec
        greenfield_slug = "payment-split-engine"
        self._create_valid_gate_workspace(greenfield_slug)
        rec_greenfield = resolve_downstream_route(
            repo_root=self.repo_root,
            module_slug=greenfield_slug,
            target_module="src/billing/splitter.ts",
        )
        self.assertEqual(rec_greenfield.route_type, ROUTE_GREENFIELD_SPEC)
        self.assertEqual(rec_greenfield.command, "/to-spec")
        self.assertIn("/to-tickets", rec_greenfield.starter_prompt)
        self.assertIn(greenfield_slug, rec_greenfield.starter_prompt)

        # Case 3: Standalone, self-contained ticket or bug refactor
        ticket_slug = "fix-deadlock"
        self._create_valid_gate_workspace(ticket_slug)
        ticket_file = ".scratch/issues/42-fix-deadlock.md"
        rec_standalone = resolve_downstream_route(
            repo_root=self.repo_root,
            module_slug=ticket_slug,
            is_standalone_ticket=True,
            ticket_path=ticket_file,
        )
        self.assertEqual(rec_standalone.route_type, ROUTE_STANDALONE_IMPLEMENT)
        self.assertEqual(rec_standalone.command, f"/implement {ticket_file}")
        self.assertIn(f"/implement {ticket_file}", rec_standalone.starter_prompt)

        # Assert documentation in skill and rules
        self.assertIn("[ROUT-01]", self.skill_content)
        self.assertIn("/to-spec --delta", self.skill_content)
        self.assertIn("/to-tickets", self.skill_content)
        self.assertIn("/implement", self.skill_content)
        self.assertIn("[ROUT-01]", self.rules_orch_content)

    def test_ROUT_02_recommend_and_stop_termination_and_airgap_preservation(self) -> None:
        """
        [ROUT-02]: GIVEN clearance of the Double-Verification Gate and emission of the lean summary,
        WHEN the coordinator concludes its turn,
        THEN the coordinator halts execution immediately without making code edits, modifying production source files,
        or executing tickets,
        AND the coordinator awaits explicit operator instruction before any downstream phase begins.
        """
        self.assertIn("[ROUT-02]", self.skill_content)
        self.assertIn("Recommend-and-Stop", self.skill_content)
        self.assertRegex(self.skill_content, r"(?i)without\s+making\s+code\s+edits|awaits?\s+explicit\s+operator")

        self.assertIn("[ROUT-02]", self.rules_orch_content)
        self.assertRegex(self.rules_orch_content, r"(?s)(?i)Trigger\s+E.*?Recommend-and-Stop")

    def test_ERR_ROUT_01_autonomous_phase_traversal_and_code_mutation_airgap_block(self) -> None:
        """
        [ERR-ROUT-01]: GIVEN the completion of the architecture swarm,
        WHEN the agent evaluates its next operational step,
        THEN the agent is strictly prohibited from autonomously crossing into /to-spec, /to-tickets, or /implement
        without an explicit operator command ([AIRGAP-03]),
        AND if the agent attempts an autonomous phase transition or edits source files in the same turn,
        the phase guard blocks the action citing airgap violation.
        """
        self.assertIn("[ERR-ROUT-01]", self.skill_content)
        self.assertIn("[AIRGAP-03]", self.skill_content)
        self.assertRegex(self.skill_content, r"(?i)strictly\s+prohibited.*?crossing\s+into")

        self.assertIn("[ERR-ROUT-01]", self.rules_orch_content)
        self.assertIn("[AIRGAP-03]", self.rules_orch_content)

    def test_EDGE_ROUT_01_unclassified_module_domain_glossary_fallback(self) -> None:
        """
        [EDGE-ROUT-01]: GIVEN a deepened module that spans multiple domain boundaries or lacks a pre-existing directory
        in docs/specs/<domain>/,
        WHEN the coordinator determines the downstream specification route,
        THEN the coordinator recommends greenfield /to-spec with an explicit prompt to define the new domain slug,
        AND the coordinator queries GLOSSARY.md to suggest the closest matching domain vocabulary,
        AND the coordinator presents the recommendation and halts immediately under Recommend-and-Stop.
        """
        module_slug = "cross-cutting-event-bus"
        self._create_valid_gate_workspace(module_slug)

        # Create GLOSSARY.md with relevant domain terms
        glossary_path = self.repo_root / "GLOSSARY.md"
        glossary_path.write_text(
            "# Ubiquitous Domain Glossary\n\n"
            "### Event Streaming\n"
            "Asynchronous message bus dispatching domain events.\n\n"
            "### Order Intake\n"
            "Customer order capture pipeline.\n\n"
            "### Bus Dispatcher\n"
            "Central event bus orchestrator.\n",
            encoding="utf-8",
        )

        rec = resolve_downstream_route(
            repo_root=self.repo_root,
            module_slug=module_slug,
            target_module="src/events/bus.ts",
        )
        self.assertEqual(rec.route_type, ROUTE_GREENFIELD_SPEC)
        self.assertTrue(len(rec.suggested_glossary_terms) > 0)
        self.assertTrue(any("event" in t.lower() or "bus" in t.lower() for t in rec.suggested_glossary_terms))

        self.assertIn("[EDGE-ROUT-01]", self.skill_content)
        self.assertIn("GLOSSARY.md", self.skill_content)

    def test_ERR_ROUT_02_premature_transition_blocked_before_gate_clearance(self) -> None:
        """
        [ERR-ROUT-02]: GIVEN an operator attempting to invoke /to-spec or /implement before the
        4-Tier Double-Verification Gate has passed with exit code 0,
        WHEN the phase coordinator evaluates transition pre-conditions,
        THEN the phase transition guard intercepts the command and halts execution with exit code 1,
        AND the coordinator enumerates the failed verification tiers in chat,
        AND the system strictly refuses to proceed to downstream specification or implementation
        until all 4 verification tiers pass cleanly.
        """
        module_slug = "unverified-module"
        ws_dir = self.repo_root / ".scratch" / "architecture" / module_slug
        ws_dir.mkdir(parents=True, exist_ok=True)
        # Missing required proposals and debate matrix

        with self.assertRaises(ArchitectureWorkspaceError) as ctx:
            validate_downstream_transition_preconditions(self.repo_root, module_slug)

        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn("[ERR-ROUT-02]", str(ctx.exception))
        self.assertIn("Tier 1", str(ctx.exception))

        self.assertIn("[ERR-ROUT-02]", self.skill_content)
        self.assertRegex(self.skill_content, r"(?i)halts?\s+execution\s+with\s+exit\s+code\s+1")

    def test_validate_track_35_invariants_real_repo(self) -> None:
        """
        Verifies ManifestValidator.validate_track_35_invariants passes with 0 errors on real repository.
        """
        validator = ManifestValidator()
        self.assertTrue(hasattr(validator, "validate_track_35_invariants"), "ManifestValidator must define validate_track_35_invariants")
        scanned, errors = validator.validate_track_35_invariants(REPO_ROOT)
        self.assertGreaterEqual(scanned, 6, "Must scan at least 6 track 35 invariants")
        self.assertEqual(
            errors,
            [],
            "Real repository must pass all Track 35 architecture swarm & phase routing invariants with 0 errors: "
            + "; ".join(e.format(REPO_ROOT) for e in errors),
        )

    def test_validate_track_35_invariants_detects_corruptions(self) -> None:
        """
        Verifies ManifestValidator.validate_track_35_invariants reports errors when invariants are corrupted.
        """
        validator = ManifestValidator()
        tmp_root = Path(self.temp_dir) / "corrupt_track35"
        tmp_root.mkdir(parents=True, exist_ok=True)

        # 1. Missing skill file
        scanned, errors = validator.validate_track_35_invariants(tmp_root)
        self.assertTrue(any("skills/improve-codebase-architecture/SKILL.md" in e.message for e in errors))

        # Copy real files into tmp_root
        shutil.copytree(REPO_ROOT / "skills", tmp_root / "skills", dirs_exist_ok=True)
        shutil.copytree(REPO_ROOT / "rules", tmp_root / "rules", dirs_exist_ok=True)

        # Baseline: clean copy passes
        _, clean_errs = validator.validate_track_35_invariants(tmp_root)
        self.assertEqual(clean_errs, [])

        # 2. Corrupt skill by removing [ROUT-01]
        skill_file = tmp_root / "skills" / "improve-codebase-architecture" / "SKILL.md"
        corrupt_skill = skill_file.read_text(encoding="utf-8").replace("[ROUT-01]", "[CORRUPT-ROUT]")
        skill_file.write_text(corrupt_skill, encoding="utf-8")
        _, errs = validator.validate_track_35_invariants(tmp_root)
        self.assertTrue(any("[ROUT-01]" in e.message for e in errs))

        # Restore skill
        skill_file.write_text(self.skill_content, encoding="utf-8")

        # 3. Corrupt rules/subagent-orchestration.md Trigger E
        orch_file = tmp_root / "rules" / "subagent-orchestration.md"
        corrupt_orch = orch_file.read_text(encoding="utf-8").replace("Trigger E:", "Trigger Corrupt:")
        orch_file.write_text(corrupt_orch, encoding="utf-8")
        _, errs2 = validator.validate_track_35_invariants(tmp_root)
        self.assertTrue(any("Trigger E" in e.message for e in errs2))

    def test_ROUT_CLI_execution_via_main(self) -> None:
        """
        Validates CLI execution of phase routing recommendation via main() with --recommend-route.
        """
        from scripts.internal.verify_architecture_workspace import main

        module_slug = "cli-route-module"
        self._create_valid_gate_workspace(module_slug)

        code_pass = main(["--root", str(self.repo_root), "--module-slug", module_slug, "--recommend-route"])
        self.assertEqual(code_pass, 0)


class TestArchitectureTypedDictContracts(unittest.TestCase):
    """
    Regression test suite covering TypedDict schemas and concrete type contracts across public seams
    in scripts/internal/verify_architecture_workspace.py.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="test_arch_typed_dict_")
        self.repo_root = Path(self.temp_dir).resolve()

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_workspace_init_result_schema(self) -> None:
        expected_keys = {
            "workspace", "proposals", "critiques", "debate_matrix",
            "migration_assessment", "report_html", "lock_file", "evicted_files"
        }
        hints = get_type_hints(WorkspaceInitResult)
        self.assertEqual(set(hints.keys()), expected_keys)
        self.assertEqual(hints["workspace"], Path)
        self.assertEqual(hints["proposals"], Path)
        self.assertEqual(hints["critiques"], Path)
        self.assertEqual(hints["debate_matrix"], Path)
        self.assertEqual(hints["migration_assessment"], Path)
        self.assertEqual(hints["report_html"], Path)
        self.assertEqual(hints["lock_file"], Path)
        self.assertEqual(hints["evicted_files"], list[Path])

        ws_res = init_architecture_workspace(self.repo_root, "test-mod")
        self.assertIsInstance(ws_res, dict)
        for key in expected_keys:
            self.assertIn(key, ws_res)
        self.assertIsInstance(ws_res["workspace"], Path)
        self.assertIsInstance(ws_res["evicted_files"], list)

        transition_res = transition_survey_candidate_to_swarm(self.repo_root, "src/auth/session.ts")
        self.assertIsInstance(transition_res, dict)
        for key in expected_keys:
            self.assertIn(key, transition_res)

    def test_workspace_concurrency_result_schema(self) -> None:
        expected_keys = {"locked", "active", "lock_file", "stale_reclaimed", "owned_by_current", "pid"}
        self.assertEqual(set(WorkspaceConcurrencyResult.__annotations__.keys()), expected_keys)

        res = validate_workspace_concurrency(self.repo_root, "test-mod")
        self.assertIsInstance(res, dict)
        self.assertIn("locked", res)
        self.assertIn("active", res)
        self.assertIn("lock_file", res)
        self.assertIn("stale_reclaimed", res)
        self.assertFalse(res["locked"])
        self.assertFalse(res["active"])
        self.assertIsInstance(res["lock_file"], Path)

    def test_preview_server_result_schema(self) -> None:
        expected_keys = {"port", "url", "network_url", "target"}
        self.assertEqual(set(PreviewServerResult.__annotations__.keys()), expected_keys)

        ws_res = init_architecture_workspace(self.repo_root, "test-mod")
        report_file = ws_res["report_html"]
        report_file.write_text("<!DOCTYPE html><html><body>Report</body></html>", encoding="utf-8")

        res = launch_preview_server(report_file, verify_http=False)
        self.assertIsInstance(res, dict)
        for key in expected_keys:
            self.assertIn(key, res)
        self.assertIsInstance(res["port"], int)
        self.assertIsInstance(res["url"], str)
        self.assertIsInstance(res["network_url"], str)
        self.assertIsInstance(res["target"], str)
        self.assertTrue(res["url"].startswith("http://localhost:"))

    def test_subagent_brief_schemas_and_inheritance(self) -> None:
        base_keys = {"TypeName", "Role", "Model", "Workspace", "prompt"}
        self.assertEqual(set(SubagentBrief.__annotations__.keys()), base_keys)

        s1_brief = build_stage1_design_explorer_brief(self.repo_root, "test-mod", ARCHETYPE_VARIANT_A)
        self.assertIsInstance(s1_brief, dict)
        for key in base_keys | {"archetype", "target_proposal_path"}:
            self.assertIn(key, s1_brief)
        self.assertEqual(s1_brief["archetype"], ARCHETYPE_VARIANT_A)

        s2_brief = build_stage2_critique_brief(
            self.repo_root,
            "test-mod",
            author_archetype=ARCHETYPE_VARIANT_A,
            rival_archetype=ARCHETYPE_VARIANT_B,
        )
        self.assertIsInstance(s2_brief, dict)
        for key in base_keys | {"author_archetype", "rival_archetype", "target_critique_path"}:
            self.assertIn(key, s2_brief)
        self.assertEqual(s2_brief["author_archetype"], ARCHETYPE_VARIANT_A)
        self.assertEqual(s2_brief["rival_archetype"], ARCHETYPE_VARIANT_B)

        s3_brief = build_stage3_synthesis_brief(self.repo_root, "test-mod")
        self.assertIsInstance(s3_brief, dict)
        for key in base_keys | {"target_debate_matrix_path", "target_migration_path", "target_report_html_path"}:
            self.assertIn(key, s3_brief)

    def test_caller_call_site_dict_contract(self) -> None:
        self.assertEqual(
            set(CallerCallSiteDict.__annotations__.keys()),
            {"file_path", "line_number", "invocation_signature"},
        )

        dict_call_sites: list[CallerCallSiteDict] = [
            {"file_path": "src/auth/service.ts", "line_number": 12, "invocation_signature": "login()"},
            {"file_path": "src/api/routes.ts", "line_number": 45, "invocation_signature": "login()"},
            {"file_path": "src/cli/index.ts", "line_number": 88, "invocation_signature": "login()"},
        ]
        score = calculate_caller_blast_radius(dict_call_sites)
        self.assertEqual(score.distinct_caller_files, 3)
        self.assertEqual(score.total_invocation_sites, 3)
        self.assertTrue(score.is_high_blast_radius)

        assessment = compile_migration_assessment(
            module_slug="test-mod",
            target_module="src/auth/service.ts",
            call_sites=dict_call_sites,
        )
        self.assertIn("Distinct Caller Files: 3", assessment)
        self.assertIn("Total Invocation Sites: 3", assessment)
        self.assertIn("High Blast Radius", assessment)

    def test_churn_analysis_and_hotspot_schemas(self) -> None:
        self.assertEqual(set(ChurnHotspot.__annotations__.keys()), {"path", "churn_count"})
        self.assertEqual(
            set(ChurnAnalysisResult.__annotations__.keys()),
            {"commit_count", "fallback_active", "fallback_mode", "summary_note", "hotspots"},
        )
        res = analyze_repository_churn(repo_root=self.repo_root, min_commits=5, git_commit_count=2)
        self.assertIsInstance(res, dict)
        self.assertTrue(res["fallback_active"])
        self.assertEqual(res["fallback_mode"], "structural_ast_complexity")
        self.assertIsInstance(res["hotspots"], list)

    def test_public_seam_static_type_contracts_eliminate_unconstrained_any(self) -> None:
        hints_init = get_type_hints(init_architecture_workspace)
        self.assertEqual(hints_init["return"], WorkspaceInitResult)

        hints_concurrency = get_type_hints(validate_workspace_concurrency)
        self.assertEqual(hints_concurrency["return"], WorkspaceConcurrencyResult)

        hints_preview = get_type_hints(launch_preview_server)
        self.assertEqual(hints_preview["return"], PreviewServerResult)

        hints_s1 = get_type_hints(build_stage1_design_explorer_brief)
        self.assertEqual(hints_s1["return"], Stage1DesignExplorerBrief)

        hints_s2 = get_type_hints(build_stage2_critique_brief)
        self.assertEqual(hints_s2["return"], Stage2CritiqueBrief)

        hints_s3 = get_type_hints(build_stage3_synthesis_brief)
        self.assertEqual(hints_s3["return"], Stage3SynthesisBrief)

        hints_trans = get_type_hints(transition_survey_candidate_to_swarm)
        self.assertEqual(hints_trans["return"], WorkspaceInitResult)


if __name__ == "__main__":
    unittest.main()

