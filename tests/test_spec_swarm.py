#!/usr/bin/env python3
"""
tests/test_spec_swarm.py
Unit test suite for Track 34: Adversarial Red-Team Spec Auditor & Seam Verification (to-spec).
Covers Ticket 01: Two-Stage Ephemeral Spec Swarm Orchestration ([SWARM-01], [SWARM-02]).
"""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))


class TestSWARMSpecOrchestration(unittest.TestCase):
    """Verifies Requirement: Two-Stage Ephemeral Spec Swarm Orchestration ([SWARM-01], [SWARM-02])."""

    def setUp(self):
        self.to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.assertTrue(self.to_spec_path.is_file(), "skills/to-spec/SKILL.md must exist")
        self.to_spec_content = self.to_spec_path.read_text(encoding="utf-8")

    def test_swarm_01_two_stage_ephemeral_subagent_swarm_dispatch(self):
        """[SWARM-01] Two-stage ephemeral subagent swarm dispatch in skills/to-spec/SKILL.md."""
        content = self.to_spec_content

        self.assertIn(
            "Pipeline Coordinator",
            content,
            "skills/to-spec/SKILL.md must transition primary orchestrator to Pipeline Coordinator persona",
        )

        self.assertIn("Spec Drafter", content)
        self.assertIn('TypeName: "self"', content)
        self.assertIn('Role: "Spec Drafter"', content)
        self.assertIn('Workspace: "inherit"', content)
        self.assertRegex(
            content,
            r"\.scratch/<feature-slug>/spec\.md|\.scratch/<slug>/spec\.md",
            "skills/to-spec/SKILL.md must draft spec directly to disk at .scratch/<feature-slug>/spec.md",
        )

        self.assertIn("Adversarial Spec Auditor", content)
        self.assertRegex(
            content,
            r"(?i)pristine context window|0 prior tokens",
            "skills/to-spec/SKILL.md must specify Stage 2 Auditor runs with pristine context window",
        )

        self.assertIn("<original_task>", content)
        self.assertIn("<prior_attempt>", content)
        self.assertIn("<instructions>", content)

        self.assertRegex(
            content,
            r"15,?000 tokens",
            "skills/to-spec/SKILL.md must mandate primary context window remains lean (< 15,000 tokens)",
        )

    def test_swarm_02_single_turn_direct_escape_hatch_and_circuit_breaker(self):
        """[SWARM-02] Single-turn direct escape hatch (--direct) and failure circuit breaker."""
        content = self.to_spec_content

        self.assertIn(
            "--direct",
            content,
            "skills/to-spec/SKILL.md must document --direct escape hatch flag",
        )
        self.assertRegex(
            content,
            r"(?i)--direct.*?primary session",
            "skills/to-spec/SKILL.md must document that --direct synthesizes directly in the primary session",
        )

        self.assertRegex(
            content,
            r"(?i)circuit breaker",
            "skills/to-spec/SKILL.md must document circuit breaker tripping on failure",
        )
        self.assertRegex(
            content,
            r"(?i)failure lineage",
            "skills/to-spec/SKILL.md must document emitting diagnostic alert with failure lineage",
        )


class TestSEAMPhysicalVerification(unittest.TestCase):
    """Verifies Requirement: Mandatory Physical Testing Seam Verification ([SEAM-01], [SEAM-02])."""

    def setUp(self):
        self.to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.assertTrue(self.to_spec_path.is_file(), "skills/to-spec/SKILL.md must exist")
        self.to_spec_content = self.to_spec_path.read_text(encoding="utf-8")

    def test_seam_01_physical_source_file_inspection_and_export_validation(self):
        """[SEAM-01] Physical source file inspection and export validation using read_file."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?i)Step 2:\s*Establish & Verify Testing Seams \(Mandatory Physical Testing Seam Verification Protocol\)\s*\(\[SEAM-01\],\s*\[SEAM-02\]\)",
            "skills/to-spec/SKILL.md Step 2 must be titled with Mandatory Physical Testing Seam Verification Protocol",
        )
        self.assertRegex(
            content,
            r"(?i)Stage 2 Adversarial Spec Auditor MUST physically inspect.*?using `?read_file`?",
            "skills/to-spec/SKILL.md must mandate Stage 2 Auditor physically inspects using read_file",
        )
        self.assertRegex(
            content,
            r"(?i)public functions,\s*API routes,\s*or CLI flags exist in the physical codebase",
            "skills/to-spec/SKILL.md must mandate verifying public functions, API routes, or CLI flags exist in physical codebase",
        )
        self.assertRegex(
            content,
            r"(?i)non-existent files or unexported symbols",
            "skills/to-spec/SKILL.md must address non-existent files or unexported symbols",
        )
        self.assertRegex(
            content,
            r"(?i)refactors? the testing seam in-place in `?\.scratch/<feature-slug>/spec\.md`? to target the actual public module boundary",
            "skills/to-spec/SKILL.md must require refactoring hallucinated or unexported seams in-place to target actual public boundary",
        )

    def test_seam_02_greenfield_contract_and_private_mocking_rejection(self):
        """[SEAM-02] Greenfield module contract declaration and private mocking rejection."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?i)verifies parent package boundaries",
            "skills/to-spec/SKILL.md must mandate verifying parent package boundaries for greenfield modules",
        )
        self.assertRegex(
            content,
            r"(?i)new public interface contract requiring vertical slice scaffolding in Ticket 01",
            "skills/to-spec/SKILL.md must specify declaring a new public interface contract requiring vertical slice scaffolding in Ticket 01",
        )
        self.assertRegex(
            content,
            r"(?i)anchor a testing seam to a private internal helper or mock internal implementation details",
            "skills/to-spec/SKILL.md must prohibit anchoring seams to private internal helpers or mocking internal details",
        )
        self.assertRegex(
            content,
            r"(?i)rejects the seam as a violation and rewrites the scenario in-place to exercise the highest public boundary",
            "skills/to-spec/SKILL.md must require rewriting seams to exercise the highest public boundary",
        )

    def test_seam_03_stage2_instructions_and_double_verification_gate(self):
        """[SEAM-01, SEAM-02] Verifies Stage 2 instructions and physical Double-Verification Gate in to-spec."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?is)`?<instructions>`?:.*?read_file.*?\[SEAM-01\].*?\[SEAM-02\]",
            "skills/to-spec/SKILL.md must encapsulate SEAM-01 and SEAM-02 directives in Stage 2 Three-Tag instructions",
        )
        self.assertRegex(
            content,
            r"(?is)Step 4:\s*Double-Verification Gate & Specification Grammar Validation",
            "skills/to-spec/SKILL.md Step 4 must be titled Double-Verification Gate & Specification Grammar Validation",
        )
        self.assertRegex(
            content,
            r"(?is)Double-Verification Gate.*?Physical Seam Existence & Interface Contract Check.*?\[SEAM-01\],\s*\[SEAM-02\]",
            "skills/to-spec/SKILL.md Step 4 must execute physical seam existence and interface contract check at Double-Verification Gate",
        )


class TestQUOTAAdversarialScenarios(unittest.TestCase):
    """Verifies Requirement: Adversarial Scenario Quota & Anti-Happy-Path Enforcement ([QUOTA-01], [QUOTA-02])."""

    def setUp(self):
        self.to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.assertTrue(self.to_spec_path.is_file(), "skills/to-spec/SKILL.md must exist")
        self.to_spec_content = self.to_spec_path.read_text(encoding="utf-8")

    def test_quota_01_mandatory_error_or_boundary_scenario_per_requirement(self):
        """[QUOTA-01] Mandatory error ([ERR-xx]) or boundary ([EDGE-xx]) scenario per requirement."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?i)Adversarial Scenario Quota & Anti-Happy-Path Enforcement.*?\[QUOTA-01\],?\s*\[QUOTA-02\]",
            "skills/to-spec/SKILL.md Step 3 must have a dedicated Adversarial Scenario Quota section with [QUOTA-01], [QUOTA-02]",
        )
        self.assertRegex(
            content,
            r"(?i)every requirement MUST contain at least one negative scenario\s*\(`?\[ERR-xx\]`?\)\s*or boundary scenario\s*\(`?\[EDGE-xx\]`?\)",
            "skills/to-spec/SKILL.md must mandate that every requirement contains at least one negative or boundary scenario",
        )
        self.assertRegex(
            content,
            r"(?i)requirements lacking negative scenarios are rejected by the auditor for in-place enrichment",
            "skills/to-spec/SKILL.md must require auditor to reject requirements lacking negative scenarios for in-place enrichment",
        )

    def test_quota_02_three_category_failure_coverage_and_in_place_injection(self):
        """[QUOTA-02] Three risk categories coverage and in-place scenario injection."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?i)Boundary & Schema Validation Failure",
            "skills/to-spec/SKILL.md must specify category (1) Boundary & Schema Validation Failure",
        )
        self.assertRegex(
            content,
            r"(?i)External Dependency & IO/Network Failure",
            "skills/to-spec/SKILL.md must specify category (2) External Dependency & IO/Network Failure",
        )
        self.assertRegex(
            content,
            r"(?i)State Conflicts & Concurrency/Idempotency",
            "skills/to-spec/SKILL.md must specify category (3) State Conflicts & Concurrency/Idempotency",
        )
        self.assertRegex(
            content,
            r"(?i)if any category is missing or a requirement contains only happy-path scenarios",
            "skills/to-spec/SKILL.md must identify missing categories or happy-path only requirements",
        )
        self.assertRegex(
            content,
            r"(?i)auditor actively synthesizes missing scenarios and injects the Given/When/Then steps directly into `?\.scratch/<feature-slug>/spec\.md`? in-place",
            "skills/to-spec/SKILL.md must mandate in-place synthesis and injection into .scratch/<feature-slug>/spec.md",
        )

    def test_quota_03_stage2_instructions_quota_directives(self):
        """[QUOTA-01, QUOTA-02] Verifies Stage 2 Three-Tag instructions encapsulate quota directives."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?is)`?<instructions>`?:.*?\[QUOTA-01\].*?\[QUOTA-02\]",
            "skills/to-spec/SKILL.md Stage 2 Three-Tag instructions must reference [QUOTA-01] and [QUOTA-02]",
        )


class TestDIFFBaselineDiffCheck(unittest.TestCase):
    """Verifies Requirement: Mechanical Baseline Diff Check for Brownfield Delta Specifications ([DIFF-01], [DIFF-02])."""

    def setUp(self):
        self.to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.assertTrue(self.to_spec_path.is_file(), "skills/to-spec/SKILL.md must exist")
        self.to_spec_content = self.to_spec_path.read_text(encoding="utf-8")

    def test_diff_01_baseline_scenario_preservation_and_additive_discipline(self):
        """[DIFF-01] Baseline scenario preservation and Additive Scenario Discipline on delta specifications."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?i)Mechanical Baseline Diff Check for Brownfield Delta Specifications.*?\[DIFF-01\],?\s*\[DIFF-02\]",
            "skills/to-spec/SKILL.md Step 3 must contain Mechanical Baseline Diff Check section with [DIFF-01], [DIFF-02]",
        )
        self.assertRegex(
            content,
            r"(?i)all baseline scenarios not declared in `?## REMOVED Requirements`? remain intact",
            "skills/to-spec/SKILL.md must mandate verifying baseline scenarios not in REMOVED Requirements remain intact",
        )
        self.assertRegex(
            content,
            r"(?i)Additive Scenario Discipline is preserved",
            "skills/to-spec/SKILL.md must mandate that Additive Scenario Discipline is preserved",
        )

    def test_diff_02_detection_and_in_place_restoration_of_omitted_scenarios(self):
        """[DIFF-02] Detection and in-place restoration of silently dropped baseline scenarios."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?i)delta specification draft that silently omits or alters an unmentioned baseline scenario",
            "skills/to-spec/SKILL.md must address delta spec drafts silently omitting unmentioned baseline scenarios",
        )
        self.assertRegex(
            content,
            r"(?i)restores? the omitted baseline scenario in-place into the delta specification",
            "skills/to-spec/SKILL.md must require restoring omitted baseline scenarios in-place into delta spec",
        )
        self.assertRegex(
            content,
            r"(?i)advisory notice in the audit report confirming mechanical restoration",
            "skills/to-spec/SKILL.md must mandate appending an advisory notice confirming mechanical restoration",
        )

    def test_diff_03_stage2_instructions_diff_directives(self):
        """[DIFF-01, DIFF-02] Verifies Stage 2 Three-Tag instructions encapsulate baseline diff directives."""
        content = self.to_spec_content

        self.assertRegex(
            content,
            r"(?is)`?<instructions>`?:.*?\[DIFF-01\].*?\[DIFF-02\]",
            "skills/to-spec/SKILL.md Stage 2 Three-Tag instructions must reference [DIFF-01] and [DIFF-02]",
        )

    def test_diff_04_spec_engine_diff_check_intact_baseline(self):
        """[DIFF-01] Spec engine verifies intact baseline scenarios under Additive Scenario Discipline."""
        from scripts.internal.verify_spec import SpecBaselineDiffChecker

        living_spec = (
            "# Spec: Identity & Access\n\n"
            "Domain: auth\n"
            "Status: ready-for-agent\n\n"
            "## Requirements\n\n"
            "### Requirement: User Authentication\n"
            "User auth system.\n\n"
            "#### Scenario: [AUTH-01] Standard login\n"
            "- GIVEN valid credentials\n"
            "- WHEN user submits login form\n"
            "- THEN user is authenticated\n\n"
            "#### Scenario: [AUTH-02] Invalid password lockout\n"
            "- GIVEN invalid password entered 5 times\n"
            "- WHEN user submits next login\n"
            "- THEN account is locked\n"
        )

        delta_spec = (
            "# Spec Delta: Enhanced Auth\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## MODIFIED Requirements\n\n"
            "### Requirement: User Authentication\n"
            "User auth with MFA.\n\n"
            "#### Scenario: [AUTH-01] Standard login with MFA\n"
            "- GIVEN valid credentials and MFA token\n"
            "- WHEN user submits login form\n"
            "- THEN user is authenticated\n"
        )

        checker = SpecBaselineDiffChecker()
        result = checker.diff_check(delta_spec, living_spec)

        self.assertIn("omitted_scenarios", result)
        self.assertEqual(len(result["omitted_scenarios"]), 1)
        self.assertEqual(result["omitted_scenarios"][0]["tag"], "AUTH-02")
        self.assertFalse(result["valid"])

    def test_diff_05_spec_engine_restoration_and_advisory_notice(self):
        """[DIFF-02] Spec engine restores silently dropped baseline scenario and appends advisory notice."""
        from scripts.internal.verify_spec import SpecBaselineDiffChecker

        living_spec = (
            "# Spec: Identity & Access\n\n"
            "Domain: auth\n"
            "Status: ready-for-agent\n\n"
            "## Requirements\n\n"
            "### Requirement: User Authentication\n"
            "User auth system.\n\n"
            "#### Scenario: [AUTH-01] Standard login\n"
            "- GIVEN valid credentials\n"
            "- WHEN user submits login form\n"
            "- THEN user is authenticated\n\n"
            "#### Scenario: [AUTH-02] Invalid password lockout\n"
            "- GIVEN invalid password entered 5 times\n"
            "- WHEN user submits next login\n"
            "- THEN account is locked\n"
        )

        delta_spec = (
            "# Spec Delta: Enhanced Auth\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## MODIFIED Requirements\n\n"
            "### Requirement: User Authentication\n"
            "User auth with MFA.\n\n"
            "#### Scenario: [AUTH-01] Standard login with MFA\n"
            "- GIVEN valid credentials and MFA token\n"
            "- WHEN user submits login form\n"
            "- THEN user is authenticated\n"
        )

        checker = SpecBaselineDiffChecker()
        restored_spec, advisory_notices = checker.restore_omitted_scenarios(delta_spec, living_spec)

        self.assertIn("[AUTH-02] Invalid password lockout", restored_spec)
        self.assertTrue(any("AUTH-02" in notice for notice in advisory_notices))

        recheck = checker.diff_check(restored_spec, living_spec)
        self.assertTrue(recheck["valid"])
        self.assertEqual(len(recheck["omitted_scenarios"]), 0)

    def test_diff_06_cli_diff_check_detection_and_restore(self):
        """[DIFF-01, DIFF-02] Verifies CLI ./scripts/verify-spec.sh --diff-check detection and in-place --restore."""
        verify_script = REPO_ROOT / "scripts" / "verify-spec.sh"
        self.assertTrue(verify_script.is_file(), "scripts/verify-spec.sh must exist")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            living_file = tmp / "living_spec.md"
            delta_file = tmp / "delta_spec.md"

            living_file.write_text(
                "# Spec: Core Domain\n\n"
                "Domain: core\n"
                "Status: ready-for-agent\n\n"
                "## Requirements\n\n"
                "### Requirement: Processing Pipeline\n"
                "Pipeline description.\n\n"
                "#### Scenario: [PIPE-01] Stream ingestion\n"
                "- GIVEN data stream\n"
                "- WHEN received\n"
                "- THEN ingested\n\n"
                "#### Scenario: [PIPE-02] Stream backpressure\n"
                "- GIVEN buffer full\n"
                "- WHEN next frame arrives\n"
                "- THEN pause producer\n",
                encoding="utf-8",
            )

            delta_file.write_text(
                "# Spec Delta: Optimized Pipeline\n\n"
                "Target Domain: core\n"
                f"Target Spec: {living_file}\n"
                "Status: ready-for-agent\n\n"
                "## MODIFIED Requirements\n\n"
                "### Requirement: Processing Pipeline\n"
                "Faster pipeline.\n\n"
                "#### Scenario: [PIPE-01] Stream ingestion v2\n"
                "- GIVEN zero-copy stream\n"
                "- WHEN received\n"
                "- THEN ingested fast\n",
                encoding="utf-8",
            )

            proc = subprocess.run(
                [str(verify_script), "--diff-check", str(delta_file), "--target", str(living_file)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Baseline Diff Check failed", proc.stderr)
            self.assertIn("PIPE-02", proc.stderr)

            restore_proc = subprocess.run(
                [str(verify_script), "--diff-check", str(delta_file), "--target", str(living_file), "--restore"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(restore_proc.returncode, 0)
            self.assertIn("Restored omitted baseline scenario", restore_proc.stdout)

            restored_content = delta_file.read_text(encoding="utf-8")
            self.assertIn("[PIPE-02] Stream backpressure", restored_content)

            pass_proc = subprocess.run(
                [str(verify_script), "--diff-check", str(delta_file), "--target", str(living_file)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(pass_proc.returncode, 0)
            self.assertIn("Baseline Diff Check passed", pass_proc.stdout)

    def test_diff_07_title_case_section_header_and_spacing_resilience(self):
        """[DIFF-02] Verifies title case '## Modified Requirements' and heading spacing resilience during restore."""
        from scripts.internal.verify_spec import SpecBaselineDiffChecker

        living_spec = (
            "# Spec: Identity\n\n"
            "Domain: auth\n"
            "Status: ready-for-agent\n\n"
            "## Requirements\n\n"
            "### Requirement: User Authentication\n"
            "User auth system.\n\n"
            "#### Scenario: [AUTH-01] Standard login\n"
            "- GIVEN valid credentials\n"
            "- WHEN user submits login form\n"
            "- THEN user is authenticated\n\n"
            "#### Scenario: [AUTH-02] Invalid password lockout\n"
            "- GIVEN invalid password entered 5 times\n"
            "- WHEN user submits next login\n"
            "- THEN account is locked\n"
        )

        delta_spec = (
            "# Spec Delta: Enhanced Auth\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## Modified Requirements\n\n"
            "###  Requirement: User Authentication\n"
            "User auth with MFA.\n\n"
            "#### Scenario: [AUTH-01] Standard login with MFA\n"
            "- GIVEN valid credentials and MFA token\n"
            "- WHEN user submits login form\n"
            "- THEN user is authenticated\n"
        )

        checker = SpecBaselineDiffChecker()
        restored_spec, notices = checker.restore_omitted_scenarios(delta_spec, living_spec)

        self.assertIn("[AUTH-02] Invalid password lockout", restored_spec)
        self.assertTrue(any("AUTH-02" in n for n in notices))

        recheck = checker.diff_check(restored_spec, living_spec)
        self.assertTrue(recheck["valid"])
        self.assertEqual(len(recheck["omitted_scenarios"]), 0)

    def test_diff_08_conflicting_tags_same_name_detected_as_omitted(self):
        """[DIFF-01, DIFF-02] Conflicting scenario tags with identical names must not falsely match."""
        from scripts.internal.verify_spec import SpecBaselineDiffChecker

        living_spec = (
            "# Spec: Identity\n\n"
            "Domain: auth\n"
            "Status: ready-for-agent\n\n"
            "## Requirements\n\n"
            "### Requirement: User Authentication\n"
            "User auth system.\n\n"
            "#### Scenario: [AUTH-01] User login\n"
            "- GIVEN valid credentials\n"
            "- WHEN user logs in\n"
            "- THEN user is logged in\n"
        )

        # Delta spec defines AUTH-02 with the exact same name, omitting baseline AUTH-01
        delta_spec = (
            "# Spec Delta: Enhanced Auth\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## MODIFIED Requirements\n\n"
            "### Requirement: User Authentication\n"
            "Updated auth system.\n\n"
            "#### Scenario: [AUTH-02] User login\n"
            "- GIVEN biometric token\n"
            "- WHEN user logs in\n"
            "- THEN user is logged in\n"
        )

        checker = SpecBaselineDiffChecker()
        result = checker.diff_check(delta_spec, living_spec)

        self.assertFalse(result["valid"])
        self.assertEqual(len(result["omitted_scenarios"]), 1)
        self.assertEqual(result["omitted_scenarios"][0]["tag"], "AUTH-01")

    def test_diff_09_scenario_level_removed_requirements(self):
        """[DIFF-01] Scenarios explicitly declared in REMOVED Requirements must not be flagged as omitted."""
        from scripts.internal.verify_spec import SpecBaselineDiffChecker

        living_spec = (
            "# Spec: Identity\n\n"
            "Domain: auth\n"
            "Status: ready-for-agent\n\n"
            "## Requirements\n\n"
            "### Requirement: User Authentication\n"
            "User auth system.\n\n"
            "#### Scenario: [AUTH-01] Modern login\n"
            "- GIVEN credentials\n"
            "- WHEN user logs in\n"
            "- THEN success\n\n"
            "#### Scenario: [AUTH-02] Legacy MD5 hash login\n"
            "- GIVEN MD5 password\n"
            "- WHEN user logs in\n"
            "- THEN legacy auth\n"
        )

        delta_spec = (
            "# Spec Delta: Modernized Auth\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## MODIFIED Requirements\n\n"
            "### Requirement: User Authentication\n"
            "Auth without legacy MD5.\n\n"
            "#### Scenario: [AUTH-01] Modern login\n"
            "- GIVEN credentials\n"
            "- WHEN user logs in\n"
            "- THEN success\n\n"
            "## REMOVED Requirements\n\n"
            "### Requirement: User Authentication\n"
            "#### Scenario: [AUTH-02] Legacy MD5 hash login\n"
            "Deprecating MD5 support completely.\n"
        )

        checker = SpecBaselineDiffChecker()
        result = checker.diff_check(delta_spec, living_spec)

        self.assertTrue(result["valid"])
        self.assertEqual(len(result["omitted_scenarios"]), 0)
        self.assertEqual(result["total_baseline"], 1)
        self.assertEqual(len(result["intact_scenarios"]), 1)
        self.assertEqual(result["intact_scenarios"][0]["tag"], "AUTH-01")

    def test_diff_10_missing_target_file_handling(self):
        """[DIFF-01] Missing target living specification must raise FileNotFoundError."""
        from scripts.internal.verify_spec import SpecBaselineDiffChecker

        checker = SpecBaselineDiffChecker()
        with tempfile.TemporaryDirectory() as tmpdir:
            delta_file = Path(tmpdir) / "delta_spec.md"
            delta_file.write_text(
                "# Spec Delta: Test\n\n"
                "Target Domain: non_existent_domain_xyz\n"
                "Target Spec: /non/existent/path/spec.md\n"
                "Status: ready-for-agent\n\n"
                "## MODIFIED Requirements\n\n"
                "### Requirement: Some Req\n"
                "#### Scenario: [REQ-01] Some test\n"
                "- GIVEN a\n- WHEN b\n- THEN c\n",
                encoding="utf-8",
            )

            with self.assertRaises(FileNotFoundError):
                checker.diff_check_files(delta_file, target_path="/non/existent/path/spec.md")

    def test_diff_11_multiple_omitted_scenarios_restoration_order_and_format(self):
        """[DIFF-02] Multiple omitted baseline scenarios are restored in order and validate under SpecValidator."""
        from scripts.internal.verify_spec import SpecBaselineDiffChecker, SpecValidator

        living_spec = (
            "# Spec: Pipeline\n\n"
            "Domain: stream\n"
            "Status: ready-for-agent\n\n"
            "## Requirements\n\n"
            "### Requirement: Ingestion Engine\n"
            "Ingestion description.\n\n"
            "#### Scenario: [PIPE-01] Stream ingestion\n"
            "- GIVEN stream\n"
            "- WHEN active\n"
            "- THEN ingest\n\n"
            "#### Scenario: [PIPE-02] Backpressure throttle\n"
            "- GIVEN buffer high\n"
            "- WHEN frame arrives\n"
            "- THEN throttle\n\n"
            "#### Scenario: [PIPE-03] Overflow drop policy\n"
            "- GIVEN buffer full\n"
            "- WHEN frame arrives\n"
            "- THEN drop and log alert\n"
        )

        delta_spec = (
            "# Spec Delta: Stream Pipeline Update\n\n"
            "Target Domain: stream\n"
            "Target Spec: docs/specs/stream/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## MODIFIED Requirements\n\n"
            "### Requirement: Ingestion Engine\n"
            "Optimized ingestion.\n\n"
            "#### Scenario: [PIPE-01] Stream ingestion v2\n"
            "- GIVEN zero-copy stream\n"
            "- WHEN active\n"
            "- THEN ingest zero-copy\n"
        )

        checker = SpecBaselineDiffChecker()
        restored_spec, notices = checker.restore_omitted_scenarios(delta_spec, living_spec)

        self.assertIn("[PIPE-02] Backpressure throttle", restored_spec)
        self.assertIn("[PIPE-03] Overflow drop policy", restored_spec)
        self.assertEqual(len(notices), 2)

        # Confirm restored spec re-checks cleanly
        recheck = checker.diff_check(restored_spec, living_spec)
        self.assertTrue(recheck["valid"])
        self.assertEqual(len(recheck["omitted_scenarios"]), 0)

        # Confirm restored spec is grammatically valid
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_spec = Path(tmpdir) / "spec.md"
            tmp_spec.write_text(restored_spec, encoding="utf-8")
            validator = SpecValidator()
            val_res = validator.validate_file(tmp_spec, strict=False)
            self.assertTrue(val_res["valid"], f"Restored spec validation failed: {val_res.get('errors')}")


class TestGATEDoubleVerificationAndCockpitSync(unittest.TestCase):
    """Verifies Requirement: Double-Verification Gate, Bounded Output & Task Graph Cockpit Sync ([GATE-01], [GATE-02])."""

    def setUp(self):
        self.to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.assertTrue(self.to_spec_path.is_file(), "skills/to-spec/SKILL.md must exist")
        self.to_spec_content = self.to_spec_path.read_text(encoding="utf-8")

    def test_gate_01_mechanical_validation_and_task_graph_cockpit_sync(self):
        """[GATE-01] Mechanical strict grammar validation and Task Graph Cockpit sync."""
        content = self.to_spec_content

        self.assertIn(
            "[GATE-01]",
            content,
            "skills/to-spec/SKILL.md must explicitly reference scenario tag [GATE-01] in Step 4",
        )
        self.assertRegex(
            content,
            r"\./scripts/verify-spec\.sh\s+--validate\s+(\.scratch/<feature-slug>/spec\.md|<path[_-]to[_-]spec>)\s+--strict",
            "skills/to-spec/SKILL.md must execute ./scripts/verify-spec.sh --validate <path> --strict",
        )
        self.assertRegex(
            content,
            r"(?i)exit code 0",
            "skills/to-spec/SKILL.md must assert exit code 0 for the Double-Verification Gate",
        )
        self.assertRegex(
            content,
            r"(?i)Layer 1 Phase 2\s*\((?:Living\s*/\s*Delta Spec|Living Spec|Delta Spec)\)",
            "skills/to-spec/SKILL.md must reference updating Layer 1 Phase 2 (Living / Delta Spec)",
        )
        self.assertRegex(
            content,
            r"\.scratch/<feature-slug>/task-graph\.md",
            "skills/to-spec/SKILL.md must specify target task graph file at .scratch/<feature-slug>/task-graph.md",
        )
        self.assertIn(
            "✅ completed",
            content,
            "skills/to-spec/SKILL.md must specify updating Phase 2 status to '✅ completed'",
        )

    def test_gate_02_bounded_chat_transcript_output_and_recommend_and_stop_handoff(self):
        """[GATE-02] Bounded chat transcript output and Recommend-and-Stop handoff."""
        content = self.to_spec_content

        self.assertIn(
            "[GATE-02]",
            content,
            "skills/to-spec/SKILL.md must explicitly reference scenario tag [GATE-02] in Step 5",
        )
        self.assertRegex(
            content,
            r"(?i)MUST NOT dump the raw specification content",
            "skills/to-spec/SKILL.md must prohibit dumping raw specification content into chat transcript",
        )
        self.assertRegex(
            content,
            r"(?i)15 lines or fewer|<=\s*15 lines",
            "skills/to-spec/SKILL.md must strictly bound chat output to 15 lines or fewer",
        )
        self.assertRegex(
            content,
            r"(?i)requirements count",
            "skills/to-spec/SKILL.md chat summary must display requirements count",
        )
        self.assertRegex(
            content,
            r"(?i)happy vs adversarial scenario metrics",
            "skills/to-spec/SKILL.md chat summary must display happy vs adversarial scenario metrics",
        )
        self.assertRegex(
            content,
            r"(?i)verified physical seams",
            "skills/to-spec/SKILL.md chat summary must display verified physical seams",
        )
        self.assertRegex(
            content,
            r"/to-tickets\s+\.scratch/<feature-slug>/spec\.md",
            "skills/to-spec/SKILL.md must output exact execution command: /to-tickets .scratch/<feature-slug>/spec.md",
        )
        self.assertRegex(
            content,
            r"(?i)Recommend-and-Stop|concludes? its turn without making further tool calls",
            "skills/to-spec/SKILL.md must enforce Recommend-and-Stop discipline",
        )

    def test_gate_01_functional_double_verification_gate_exit_codes(self):
        """[GATE-01] Functional verification of verify-spec.sh --validate --strict."""
        verify_script = REPO_ROOT / "scripts" / "verify-spec.sh"
        self.assertTrue(verify_script.is_file(), "scripts/verify-spec.sh must exist")

        with tempfile.TemporaryDirectory() as tmpdir:
            valid_spec_file = Path(tmpdir) / "valid_spec.md"
            valid_spec_file.write_text(
                "# Spec: Gate Test\n\n"
                "Domain: test\n"
                "Status: ready-for-agent\n\n"
                "## Requirements\n\n"
                "### Requirement: Sample Verification\n"
                "Sample description.\n\n"
                "#### Scenario: [GATE-01] Strict validation\n"
                "- GIVEN valid syntax\n"
                "- WHEN gate runs\n"
                "- THEN exit code 0\n\n"
                "#### Scenario: [ERR-01] Adversarial validation failure\n"
                "- GIVEN invalid syntax\n"
                "- WHEN gate runs\n"
                "- THEN exit code non-zero\n",
                encoding="utf-8",
            )
            res_valid = subprocess.run(
                [str(verify_script), "--validate", str(valid_spec_file), "--strict"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_valid.returncode, 0, f"Expected 0 but got {res_valid.returncode}: {res_valid.stderr}")

            invalid_spec_file = Path(tmpdir) / "invalid_spec.md"
            invalid_spec_file.write_text(
                "# Spec: Gate Test Invalid\n\n"
                "Domain: test\n"
                "Status: ready-for-agent\n\n"
                "## Requirements\n\n"
                "### Requirement: Broken Verification\n"
                "Missing THEN step.\n\n"
                "#### Scenario: [GATE-02] Broken scenario\n"
                "- GIVEN broken syntax\n"
                "- WHEN gate runs\n",
                encoding="utf-8",
            )
            res_invalid = subprocess.run(
                [str(verify_script), "--validate", str(invalid_spec_file), "--strict"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res_invalid.returncode, 0, "Invalid spec should fail strict validation")


if __name__ == "__main__":
    unittest.main()




