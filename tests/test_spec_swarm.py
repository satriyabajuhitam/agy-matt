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

        self.orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        from scripts.internal.verify_integrity import ManifestValidator
        self.orch_content = ManifestValidator().read_rule_content(self.orch_path)

        self.op_path = REPO_ROOT / "rules" / "operational-invariants.md"
        self.assertTrue(self.op_path.is_file(), "rules/operational-invariants.md must exist")
        self.op_content = self.op_path.read_text(encoding="utf-8")

        self.agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(self.agents_path.is_file(), "rules/AGENTS.md must exist")
        self.agents_content = self.agents_path.read_text(encoding="utf-8")

    def _extract_preflight_gate_script(self) -> str:
        """Extracts the executable Pre-Flight Feature Branch Gate bash snippet from skills/to-spec/SKILL.md."""
        match = re.search(r"```bash\s*\n(# Pre-Flight Feature Branch Gate.*?)\n```", self.to_spec_content, re.DOTALL)
        self.assertIsNotNone(match, "skills/to-spec/SKILL.md must contain executable bash block for Pre-Flight Feature Branch Gate")
        return match.group(1)

    def test_swarm_on_feature_branch(self):
        """[SWARM-01] GIVEN settled design decisions and verified feat/<feature-slug> branch, WHEN /to-spec is invoked, THEN transition to Pipeline Coordinator and execute Drafter and Auditor on feature branch (< 15,000 tokens)."""
        content = self.to_spec_content
        orch = self.orch_content

        self.assertIn("[SWARM-01]", content, "skills/to-spec/SKILL.md must reference scenario [SWARM-01]")
        self.assertIn("[SWARM-01]", orch, "rules/subagent-orchestration.md must reference scenario [SWARM-01]")
        self.assertIn("[SWARM-01]", self.op_content, "rules/operational-invariants.md must reference scenario [SWARM-01]")
        self.assertIn("[SWARM-01]", self.agents_content, "rules/AGENTS.md must reference scenario [SWARM-01]")

        self.assertIn(
            "Pipeline Coordinator",
            content,
            "skills/to-spec/SKILL.md must transition primary orchestrator to Pipeline Coordinator persona",
        )
        self.assertIn(
            "Pipeline Coordinator",
            orch,
            "rules/subagent-orchestration.md must transition primary orchestrator to Pipeline Coordinator persona",
        )

        self.assertIn("Spec Drafter", content)
        self.assertIn('TypeName: "self"', content)
        self.assertIn('Role: "Spec Drafter"', content)
        self.assertIn('Workspace: "inherit"', content)
        self.assertRegex(
            content,
            r"feat/<feature-slug>|feat/.*branch",
            "skills/to-spec/SKILL.md must specify Stage 1 Drafter executes on the checked-out feat/<feature-slug> branch",
        )
        self.assertRegex(
            content,
            r"\.scratch/<feature-slug>/spec\.md|\.scratch/<slug>/spec\.md",
            "skills/to-spec/SKILL.md must draft spec directly to disk at .scratch/<feature-slug>/spec.md",
        )

        self.assertIn("Adversarial Spec Auditor", content)
        self.assertRegex(
            content,
            r'Role.*?"Adversarial Spec Auditor"',
            "skills/to-spec/SKILL.md must specify Stage 2 Auditor role",
        )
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
        self.assertRegex(
            orch,
            r"15,?000 tokens",
            "rules/subagent-orchestration.md must mandate primary context window remains lean (< 15,000 tokens)",
        )

        sub_a4_match = re.search(r"(?s)Sub-Trigger\s+A4:.*?(?=###\s+Trigger\s+[B-Z]|\Z)", orch)
        self.assertIsNotNone(sub_a4_match, "rules/subagent-orchestration.md must declare Sub-Trigger A4")
        sub_a4 = sub_a4_match.group(0)

        self.assertIn("feat/<feature-slug>", sub_a4)
        self.assertIn('Workspace: "inherit"', sub_a4)
        self.assertIn("Spec Drafter", sub_a4)
        self.assertIn("Adversarial Spec Auditor", sub_a4)

        gate_script = self._extract_preflight_gate_script()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            subprocess.run(["git", "init"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "checkout", "-B", "main"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp, check=True, capture_output=True)
            dummy = tmp / "README.md"
            dummy.write_text("# Test\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=tmp, check=True, capture_output=True)

            res = subprocess.run(
                ["bash", "-c", gate_script, "--", "sample-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"Expected gate script exit 0: {res.stderr}")
            current_branch = subprocess.run(
                ["git", "branch", "--show-current"],
                cwd=tmp,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.assertEqual(current_branch, "feat/sample-feature")

            uncommitted = tmp / "dirty.txt"
            uncommitted.write_text("dirty\n", encoding="utf-8")
            res_dirty = subprocess.run(
                ["bash", "-c", gate_script, "--", "sample-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_dirty.returncode, 1, "Pre-flight gate must halt before subagents are dispatched on dirty tree")
            self.assertIn("[ERR-BRANCH-DIRTY]", res_dirty.stdout + res_dirty.stderr)

    def test_swarm_circuit_breaker(self):
        """[SWARM-02] GIVEN operator invoking /to-spec --direct OR subagent failure, THEN handle single-turn direct synthesis OR trip circuit breaker with failure lineage."""
        content = self.to_spec_content
        orch = self.orch_content

        self.assertIn("[SWARM-02]", content, "skills/to-spec/SKILL.md must reference scenario [SWARM-02]")
        self.assertIn("[SWARM-02]", orch, "rules/subagent-orchestration.md must reference scenario [SWARM-02]")
        self.assertIn("[SWARM-02]", self.op_content, "rules/operational-invariants.md must reference scenario [SWARM-02]")
        self.assertIn("[SWARM-02]", self.agents_content, "rules/AGENTS.md must reference scenario [SWARM-02]")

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
            r"(?i)without spawning background subagents",
            "skills/to-spec/SKILL.md must document that --direct avoids spawning background subagents",
        )
        self.assertRegex(
            content,
            r"(?i)Double-Verification Gate",
            "skills/to-spec/SKILL.md must document advancing to Double-Verification Gate under --direct",
        )

        sub_a4_match = re.search(r"(?s)Sub-Trigger\s+A4:.*?(?=###\s+Trigger\s+[B-Z]|\Z)", orch)
        self.assertIsNotNone(sub_a4_match)
        sub_a4 = sub_a4_match.group(0)

        self.assertRegex(
            sub_a4,
            r"(?i)--direct.*?primary session",
            "rules/subagent-orchestration.md Sub-Trigger A4 must document --direct synthesizing directly in primary session",
        )
        self.assertRegex(
            sub_a4,
            r"(?i)without spawning background subagents",
            "rules/subagent-orchestration.md Sub-Trigger A4 must document bypassing subagents under --direct",
        )

        self.assertRegex(
            content,
            r"(?i)circuit breaker",
            "skills/to-spec/SKILL.md must document circuit breaker tripping on failure",
        )
        self.assertRegex(
            content,
            r"(?i)halting retries",
            "skills/to-spec/SKILL.md must document halting retries when circuit breaker trips",
        )
        self.assertRegex(
            sub_a4,
            r"(?i)circuit breaker",
            "rules/subagent-orchestration.md Sub-Trigger A4 must document circuit breaker tripping on failure",
        )
        self.assertRegex(
            sub_a4,
            r"(?i)halting retries",
            "rules/subagent-orchestration.md Sub-Trigger A4 must document halting retries when circuit breaker trips",
        )

        for trigger_cond in ("syntax error", "timeout", "empty file"):
            self.assertRegex(
                content,
                rf"(?i){trigger_cond}",
                f"skills/to-spec/SKILL.md must document circuit breaker trigger on {trigger_cond}",
            )
            self.assertRegex(
                sub_a4,
                rf"(?i){trigger_cond}",
                f"rules/subagent-orchestration.md Sub-Trigger A4 must document circuit breaker trigger on {trigger_cond}",
            )

        for field in ("Input", "Expected", "Actual", "Root Cause"):
            self.assertIn(
                field,
                content,
                f"skills/to-spec/SKILL.md failure lineage must contain '{field}' field",
            )
            self.assertIn(
                field,
                sub_a4,
                f"rules/subagent-orchestration.md Sub-Trigger A4 failure lineage must contain '{field}' field",
            )

        simulated_lineage = {
            "Input": ".scratch/test-feature/spec.md",
            "Expected": "Valid specification draft conforming to grammar on disk",
            "Actual": "Unrecoverable syntax errors or empty file generated",
            "Root Cause": "Subagent timed out before writing valid specification sections",
        }
        for req_field in ("Input", "Expected", "Actual", "Root Cause"):
            self.assertIn(req_field, simulated_lineage)
            self.assertTrue(len(simulated_lineage[req_field]) > 0)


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
            r"(?:\./scripts/verify-spec\.sh|(?:\.agents/plugins/agy-matt/scripts/)?agy-matt\s+spec)\s+--validate\s+(\.scratch/<feature-slug>/spec\.md|<path[_-]to[_-]spec>)\s+--strict",
            "skills/to-spec/SKILL.md must execute agy-matt spec --validate <path> --strict",
        )
        self.assertRegex(
            content,
            r"(?i)exit code 0",
            "skills/to-spec/SKILL.md must assert exit code 0 for the Double-Verification Gate",
        )
        self.assertRegex(
            content,
            r"(?i)(?:Stage I|Layer 1) Phase 2\s*\((?:Living\s*/\s*Delta Spec|Living Spec|Delta Spec)\)",
            "skills/to-spec/SKILL.md must reference updating Stage I Phase 2 (Living / Delta Spec)",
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


class TestBRANCHPreflightGate(unittest.TestCase):
    """Verifies Requirement: Pre-Flight Feature Branch Inception & Working Tree Integrity Gate ([ERR-BRANCH-DIRTY], [ERR-BRANCH-NESTED], [ERR-BRANCH-SLUG], [ERR-BRANCH-LOCK])."""

    def setUp(self):
        self.to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.assertTrue(self.to_spec_path.is_file(), "skills/to-spec/SKILL.md must exist")
        self.to_spec_content = self.to_spec_path.read_text(encoding="utf-8")

    def _extract_preflight_gate_script(self) -> str:
        """Extracts the executable Pre-Flight Feature Branch Gate bash snippet from skills/to-spec/SKILL.md."""
        match = re.search(r"```bash\s*\n(# Pre-Flight Feature Branch Gate.*?)\n```", self.to_spec_content, re.DOTALL)
        self.assertIsNotNone(match, "skills/to-spec/SKILL.md must contain executable bash block for Pre-Flight Feature Branch Gate")
        return match.group(1)

    def _init_clean_repo(self, tmp: Path) -> None:
        """Initializes a clean git repository on branch main with an initial commit."""
        subprocess.run(["git", "init"], cwd=tmp, check=True, capture_output=True)
        subprocess.run(["git", "checkout", "-B", "main"], cwd=tmp, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp, check=True, capture_output=True)

        initial_file = tmp / "README.md"
        initial_file.write_text("initial\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=tmp, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=tmp, check=True, capture_output=True)

    def test_branch_dirty_rejection_on_uncommitted_changes(self):
        """[ERR-BRANCH-DIRTY] GIVEN uncommitted modifications in the workspace, WHEN /to-spec is invoked, THEN halt with exit code 1 and actionable diagnostic."""
        content = self.to_spec_content

        self.assertIn("[ERR-BRANCH-DIRTY]", content, "skills/to-spec/SKILL.md must reference scenario tag [ERR-BRANCH-DIRTY]")
        self.assertIn("git status --porcelain", content, "skills/to-spec/SKILL.md must specify checking working tree cleanliness via git status --porcelain")
        self.assertRegex(content, r"(?i)exit code 1", "skills/to-spec/SKILL.md must specify halting with exit code 1 upon dirty working tree")
        self.assertRegex(content, r"(?i)commit or stash", "skills/to-spec/SKILL.md must output diagnostic directing operator to commit or stash changes")

        gate_script = self._extract_preflight_gate_script()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            self._init_clean_repo(tmp)

            dirty_file = tmp / "uncommitted.txt"
            dirty_file.write_text("dirty\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", "-c", gate_script, "--", "test-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1, f"Expected exit code 1 for dirty working tree, got {res.returncode}")
            output = res.stdout + res.stderr
            self.assertIn("[ERR-BRANCH-DIRTY]", output, "Error output must include scenario tag [ERR-BRANCH-DIRTY]")
            self.assertRegex(output, r"(?i)commit or stash", "Diagnostic must direct operator to commit or stash changes")

    def test_branch_nested_rejection_on_unmerged_non_base_branch(self):
        """[ERR-BRANCH-NESTED] GIVEN active git branch is unrelated non-base branch, WHEN /to-spec is invoked, THEN halt with exit code 1 and actionable diagnostic."""
        content = self.to_spec_content

        self.assertIn("[ERR-BRANCH-NESTED]", content, "skills/to-spec/SKILL.md must reference scenario tag [ERR-BRANCH-NESTED]")
        self.assertIn("git branch --show-current", content, "skills/to-spec/SKILL.md must specify checking active git branch via git branch --show-current")
        self.assertRegex(content, r"(?i)main\b.*?\bmaster", "skills/to-spec/SKILL.md must specify validating against authoritative base branch main or master")
        self.assertRegex(content, r"(?i)nested feature branch", "skills/to-spec/SKILL.md must output diagnostic preventing nested feature branching")

        gate_script = self._extract_preflight_gate_script()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            self._init_clean_repo(tmp)

            subprocess.run(["git", "checkout", "-b", "feat/unrelated-work"], cwd=tmp, check=True, capture_output=True)

            res = subprocess.run(
                ["bash", "-c", gate_script, "--", "test-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1, f"Expected exit code 1 for nested feature branch, got {res.returncode}")
            output = res.stdout + res.stderr
            self.assertIn("[ERR-BRANCH-NESTED]", output, "Error output must include scenario tag [ERR-BRANCH-NESTED]")
            self.assertRegex(output, r"(?i)nested feature branch|switch to 'main' or 'master'", "Diagnostic must prevent nested branching")

    def test_branch_slug_rejection_on_malformed_or_empty_slug(self):
        """[ERR-BRANCH-SLUG] GIVEN empty, whitespace, or invalid slug, WHEN /to-spec is invoked, THEN halt with exit code 1 and actionable diagnostic."""
        content = self.to_spec_content

        self.assertIn("[ERR-BRANCH-SLUG]", content, "skills/to-spec/SKILL.md must reference scenario tag [ERR-BRANCH-SLUG]")
        self.assertIn("^[a-z0-9]+(-[a-z0-9]+)*$", content, "skills/to-spec/SKILL.md must require regex matching ^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertRegex(content, r"(?i)kebab-case", "skills/to-spec/SKILL.md must specify lowercase kebab-case slug format")
        self.assertRegex(content, r"(?i)exit code 1", "skills/to-spec/SKILL.md must specify halting with exit code 1 upon invalid slug")

        gate_script = self._extract_preflight_gate_script()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            self._init_clean_repo(tmp)

            res_no_arg = subprocess.run(
                ["bash", "-c", gate_script],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_no_arg.returncode, 1, "Expected exit code 1 when invoked with no arguments")
            output_no_arg = res_no_arg.stdout + res_no_arg.stderr
            self.assertIn("[ERR-BRANCH-SLUG]", output_no_arg, "Error output for missing slug must include [ERR-BRANCH-SLUG]")

            invalid_slugs = [
                "",
                "   ",
                "\t",
                "InvalidSlug",
                "invalid_slug",
                "-leading-hyphen",
                "trailing-hyphen-",
                "double--hyphen",
                "nested/branch",
                "slug.with.dots",
                "slug$special",
                "space in slug",
            ]
            for bad_slug in invalid_slugs:
                res = subprocess.run(
                    ["bash", "-c", gate_script, "--", bad_slug],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 1, f"Expected exit code 1 for invalid slug '{bad_slug}', got {res.returncode}")
                output = res.stdout + res.stderr
                self.assertIn("[ERR-BRANCH-SLUG]", output, f"Error output for '{bad_slug}' must include scenario tag [ERR-BRANCH-SLUG]")
                self.assertIn("^[a-z0-9]+(-[a-z0-9]+)*$", output, f"Output for '{bad_slug}' must cite kebab-case regex requirement")

            valid_slugs = ["auth", "valid-feature-slug", "track-45", "auth-token-refresh-v2"]
            for ok_slug in valid_slugs:
                res_valid = subprocess.run(
                    ["bash", "-c", gate_script, "--", ok_slug],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res_valid.returncode, 0, f"Expected exit code 0 for valid slug '{ok_slug}', got {res_valid.returncode}: {res_valid.stderr}")
                active_branch = subprocess.run(["git", "branch", "--show-current"], cwd=tmp, capture_output=True, text=True).stdout.strip()
                self.assertEqual(active_branch, f"feat/{ok_slug}")
                subprocess.run(["git", "checkout", "main"], cwd=tmp, check=True, capture_output=True)

    def test_branch_lock_failure_diagnostics(self):
        """[ERR-BRANCH-LOCK] GIVEN git index/ref lock contention or filesystem IO error, WHEN branch inception is attempted, THEN halt with exit code 1 and actionable diagnostic."""
        content = self.to_spec_content

        self.assertIn("[ERR-BRANCH-LOCK]", content, "skills/to-spec/SKILL.md must reference scenario tag [ERR-BRANCH-LOCK]")
        self.assertIn(".git/index.lock", content, "skills/to-spec/SKILL.md must reference .git/index.lock")
        self.assertRegex(content, r"(?i)lock contention|filesystem permission", "skills/to-spec/SKILL.md must address lock contention or filesystem permissions")
        self.assertRegex(content, r"(?i)exit code 1", "skills/to-spec/SKILL.md must specify halting with exit code 1 on lock contention")

        gate_script = self._extract_preflight_gate_script()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            self._init_clean_repo(tmp)

            lock_file = tmp / ".git" / "index.lock"
            lock_file.write_text("locked\n", encoding="utf-8")

            res_lock = subprocess.run(
                ["bash", "-c", gate_script, "--", "test-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_lock.returncode, 1, f"Expected exit code 1 for .git/index.lock contention, got {res_lock.returncode}")
            output_lock = res_lock.stdout + res_lock.stderr
            self.assertIn("[ERR-BRANCH-LOCK]", output_lock, "Error output must include scenario tag [ERR-BRANCH-LOCK]")
            self.assertRegex(output_lock, r"(?i)lock contention|filesystem permission", "Diagnostic must direct operator to resolve lock contention")

            lock_file.unlink()
            head_lock = tmp / ".git" / "HEAD.lock"
            head_lock.write_text("locked\n", encoding="utf-8")

            res_head_lock = subprocess.run(
                ["bash", "-c", gate_script, "--", "test-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_head_lock.returncode, 1, f"Expected exit code 1 for .git/HEAD.lock contention, got {res_head_lock.returncode}")
            output_head = res_head_lock.stdout + res_head_lock.stderr
            self.assertIn("[ERR-BRANCH-LOCK]", output_head, "Error output must include scenario tag [ERR-BRANCH-LOCK]")
            self.assertRegex(output_head, r"(?i)lock contention|filesystem permission", "Diagnostic must direct operator to resolve lock contention")

            head_lock.unlink()
            ref_lock_dir = tmp / ".git" / "refs" / "heads" / "feat"
            ref_lock_dir.mkdir(parents=True, exist_ok=True)
            ref_lock = ref_lock_dir / "test-feature.lock"
            ref_lock.write_text("locked\n", encoding="utf-8")

            res_ref_lock = subprocess.run(
                ["bash", "-c", gate_script, "--", "test-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_ref_lock.returncode, 1, f"Expected exit code 1 for ref lock contention, got {res_ref_lock.returncode}")
            output_ref = res_ref_lock.stdout + res_ref_lock.stderr
            self.assertIn("[ERR-BRANCH-LOCK]", output_ref, "Error output must include scenario tag [ERR-BRANCH-LOCK]")
            self.assertRegex(output_ref, r"(?i)lock contention|filesystem permission", "Diagnostic must direct operator to resolve lock contention")
            ref_lock.unlink()
            ref_lock_dir.rmdir()

            refs_heads_dir = tmp / ".git" / "refs" / "heads"
            try:
                os.chmod(refs_heads_dir, 0o555)
                res_perm = subprocess.run(
                    ["bash", "-c", gate_script, "--", "test-feature"],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res_perm.returncode, 1, f"Expected exit code 1 for filesystem permission error, got {res_perm.returncode}")
                output_perm = res_perm.stdout + res_perm.stderr
                self.assertIn("[ERR-BRANCH-LOCK]", output_perm, "Error output must include scenario tag [ERR-BRANCH-LOCK]")
                self.assertRegex(output_perm, r"(?i)lock contention|filesystem permission", "Diagnostic must direct operator to resolve filesystem permissions")
            finally:
                os.chmod(refs_heads_dir, 0o755)

    def test_branch_creation_on_clean_working_tree(self):
        """[BRANCH-01] GIVEN clean working tree on main, WHEN /to-spec is invoked, THEN checkout -b feat/<slug> and run within branch."""
        content = self.to_spec_content

        self.assertIn("[BRANCH-01]", content, "skills/to-spec/SKILL.md must reference scenario tag [BRANCH-01]")
        self.assertIn("git checkout -b", content, "skills/to-spec/SKILL.md must specify git checkout -b for branch creation")

        gate_script = self._extract_preflight_gate_script()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            self._init_clean_repo(tmp)

            res = subprocess.run(
                ["bash", "-c", gate_script, "--", "feature-alpha"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"Expected exit code 0 for branch creation, got {res.returncode}: {res.stderr}")
            active_branch = subprocess.run(["git", "branch", "--show-current"], cwd=tmp, capture_output=True, text=True).stdout.strip()
            self.assertEqual(active_branch, "feat/feature-alpha")

    def test_branch_exists_idempotent_checkout(self):
        """[EDGE-BRANCH-EXISTS] GIVEN target branch already exists locally or remotely, WHEN /to-spec is invoked on clean tree, THEN safely checkout without duplicate branch errors or crashing."""
        content = self.to_spec_content

        self.assertIn("[EDGE-BRANCH-EXISTS]", content, "skills/to-spec/SKILL.md must reference scenario tag [EDGE-BRANCH-EXISTS]")
        self.assertRegex(content, r"(?i)idempotent.*checkout", "skills/to-spec/SKILL.md must document idempotent feature branch checkout")

        gate_script = self._extract_preflight_gate_script()

        # Sub-case A: Local branch already exists
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            self._init_clean_repo(tmp)

            subprocess.run(["git", "branch", "feat/local-exists"], cwd=tmp, check=True, capture_output=True)

            res = subprocess.run(
                ["bash", "-c", gate_script, "--", "local-exists"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"Expected exit code 0 for existing local branch, got {res.returncode}: {res.stderr}")
            active_branch = subprocess.run(["git", "branch", "--show-current"], cwd=tmp, capture_output=True, text=True).stdout.strip()
            self.assertEqual(active_branch, "feat/local-exists")

        # Sub-case B: Remote branch already exists on origin
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            origin = tmp / "origin.git"
            subprocess.run(["git", "init", "--bare", str(origin)], check=True, capture_output=True)

            local = tmp / "local"
            subprocess.run(["git", "clone", str(origin), str(local)], check=True, capture_output=True)
            subprocess.run(["git", "checkout", "-B", "main"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=local, check=True, capture_output=True)

            readme = local / "README.md"
            readme.write_text("initial\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "push", "origin", "main"], cwd=local, check=True, capture_output=True)

            subprocess.run(["git", "checkout", "-b", "feat/remote-exists"], cwd=local, check=True, capture_output=True)
            feature_file = local / "feature.txt"
            feature_file.write_text("remote feature\n", encoding="utf-8")
            subprocess.run(["git", "add", "feature.txt"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "remote feature commit"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "push", "origin", "feat/remote-exists"], cwd=local, check=True, capture_output=True)

            subprocess.run(["git", "checkout", "main"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "branch", "-D", "feat/remote-exists"], cwd=local, check=True, capture_output=True)

            res_remote = subprocess.run(
                ["bash", "-c", gate_script, "--", "remote-exists"],
                cwd=local,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_remote.returncode, 0, f"Expected exit code 0 for existing remote branch, got {res_remote.returncode}: {res_remote.stderr}")
            active_branch_remote = subprocess.run(["git", "branch", "--show-current"], cwd=local, capture_output=True, text=True).stdout.strip()
            self.assertEqual(active_branch_remote, "feat/remote-exists")

        # Sub-case C: Remote branch exists on custom remote (e.g. upstream)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            upstream = tmp / "upstream.git"
            subprocess.run(["git", "init", "--bare", str(upstream)], check=True, capture_output=True)

            local = tmp / "local"
            subprocess.run(["git", "clone", str(upstream), str(local)], check=True, capture_output=True)
            subprocess.run(["git", "remote", "rename", "origin", "upstream"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "checkout", "-B", "main"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=local, check=True, capture_output=True)

            readme = local / "README.md"
            readme.write_text("initial\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "push", "upstream", "main"], cwd=local, check=True, capture_output=True)

            subprocess.run(["git", "checkout", "-b", "feat/upstream-exists"], cwd=local, check=True, capture_output=True)
            feature_file = local / "feature.txt"
            feature_file.write_text("upstream feature\n", encoding="utf-8")
            subprocess.run(["git", "add", "feature.txt"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "upstream feature commit"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "push", "upstream", "feat/upstream-exists"], cwd=local, check=True, capture_output=True)

            subprocess.run(["git", "checkout", "main"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "branch", "-D", "feat/upstream-exists"], cwd=local, check=True, capture_output=True)

            res_upstream = subprocess.run(
                ["bash", "-c", gate_script, "--", "upstream-exists"],
                cwd=local,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_upstream.returncode, 0, f"Expected exit code 0 for existing upstream branch, got {res_upstream.returncode}: {res_upstream.stderr}")
            active_branch_upstream = subprocess.run(["git", "branch", "--show-current"], cwd=local, capture_output=True, text=True).stdout.strip()
            self.assertEqual(active_branch_upstream, "feat/upstream-exists")

        # Sub-case D: Ambiguous remote branch tracking across multiple remotes
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            origin = tmp / "origin.git"
            upstream = tmp / "upstream.git"
            subprocess.run(["git", "init", "--bare", str(origin)], check=True, capture_output=True)
            subprocess.run(["git", "init", "--bare", str(upstream)], check=True, capture_output=True)

            local = tmp / "local"
            subprocess.run(["git", "clone", str(origin), str(local)], check=True, capture_output=True)
            subprocess.run(["git", "remote", "add", "upstream", str(upstream)], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "checkout", "-B", "main"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=local, check=True, capture_output=True)

            readme = local / "README.md"
            readme.write_text("initial\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "push", "origin", "main"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "push", "upstream", "main"], cwd=local, check=True, capture_output=True)

            subprocess.run(["git", "checkout", "-b", "feat/multi-remote"], cwd=local, check=True, capture_output=True)
            feature_file = local / "feature.txt"
            feature_file.write_text("multi remote feature\n", encoding="utf-8")
            subprocess.run(["git", "add", "feature.txt"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "multi remote feature commit"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "push", "origin", "feat/multi-remote"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "push", "upstream", "feat/multi-remote"], cwd=local, check=True, capture_output=True)

            subprocess.run(["git", "checkout", "main"], cwd=local, check=True, capture_output=True)
            subprocess.run(["git", "branch", "-D", "feat/multi-remote"], cwd=local, check=True, capture_output=True)

            res_multi = subprocess.run(
                ["bash", "-c", gate_script, "--", "multi-remote"],
                cwd=local,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_multi.returncode, 0, f"Expected exit code 0 for ambiguous multi-remote branch, got {res_multi.returncode}: {res_multi.stderr}")
            active_branch_multi = subprocess.run(["git", "branch", "--show-current"], cwd=local, capture_output=True, text=True).stdout.strip()
            self.assertEqual(active_branch_multi, "feat/multi-remote")

        # Sub-case E: Substring branch collision does not falsely trigger checkout or crash
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            self._init_clean_repo(tmp)

            subprocess.run(["git", "branch", "archive/feat/sub-collision"], cwd=tmp, check=True, capture_output=True)

            res_sub = subprocess.run(
                ["bash", "-c", gate_script, "--", "sub-collision"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_sub.returncode, 0, f"Expected exit code 0 when archive branch exists, got {res_sub.returncode}: {res_sub.stderr}")
            active_branch_sub = subprocess.run(["git", "branch", "--show-current"], cwd=tmp, capture_output=True, text=True).stdout.strip()
            self.assertEqual(active_branch_sub, "feat/sub-collision")

        # Sub-case F: Tag collision creates branch without detaching HEAD
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            self._init_clean_repo(tmp)

            subprocess.run(["git", "tag", "feat/tag-collision"], cwd=tmp, check=True, capture_output=True)

            res_tag = subprocess.run(
                ["bash", "-c", gate_script, "--", "tag-collision"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_tag.returncode, 0, f"Expected exit code 0 when tag exists, got {res_tag.returncode}: {res_tag.stderr}")
            active_branch_tag = subprocess.run(["git", "branch", "--show-current"], cwd=tmp, capture_output=True, text=True).stdout.strip()
            self.assertEqual(active_branch_tag, "feat/tag-collision")


class TestEVALSpecSwarmIntegrity(unittest.TestCase):
    """Verifies Requirement: Mechanical Integrity Evaluator & Swarm Invariant Verification ([EVAL-01], [EVAL-02])."""

    def setUp(self):
        self.to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.assertTrue(self.to_spec_path.is_file(), "skills/to-spec/SKILL.md must exist")
        self.to_spec_content = self.to_spec_path.read_text(encoding="utf-8")

        self.orch_path = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(self.orch_path.is_file(), "rules/subagent-orchestration.md must exist")
        from scripts.internal.verify_integrity import ManifestValidator
        self.orch_content = ManifestValidator().read_rule_content(self.orch_path)

    def test_eval_01_manifest_and_integrity_validator_enforcement(self):
        """[EVAL-01] ManifestValidator verifies to-spec SKILL.md and rules/subagent-orchestration.md invariants."""
        from scripts.internal.verify_integrity import ManifestValidator

        validator = ManifestValidator()
        self.assertTrue(
            hasattr(validator, "validate_spec_swarm_invariants"),
            "ManifestValidator must implement validate_spec_swarm_invariants method",
        )

        invariants_scanned, errors = validator.validate_spec_swarm_invariants(REPO_ROOT)
        self.assertGreater(invariants_scanned, 0, "Expected at least 1 invariant scanned")
        self.assertEqual(len(errors), 0, f"Expected 0 integrity validation errors, got: {errors}")

        self.assertIn("Two-Stage Ephemeral Spec Swarm", self.to_spec_content)
        self.assertIn("Mandatory Physical Testing Seam Verification Protocol", self.to_spec_content)
        self.assertRegex(self.to_spec_content, r"(?i)15 lines or fewer|<=\s*15 lines")

        self.assertIn("/to-spec", self.orch_content)
        self.assertRegex(self.orch_content, r"(?i)Two-Stage Ephemeral Spec Swarm")
        self.assertIn("<original_task>", self.orch_content)
        self.assertIn("<prior_attempt>", self.orch_content)
        self.assertIn("<instructions>", self.orch_content)

        self.assertRegex(self.to_spec_content, r"Pre-Flight (?:Feature )?Branch (?:Alignment|Inception)")
        for branch_tag in ("[BRANCH-01]", "[ERR-BRANCH-DIRTY]", "[ERR-BRANCH-NESTED]", "[ERR-BRANCH-SLUG]", "[ERR-BRANCH-LOCK]", "[EDGE-BRANCH-EXISTS]"):
            self.assertIn(branch_tag, self.to_spec_content, f"skills/to-spec/SKILL.md must reference {branch_tag}")
        self.assertIn("git status --porcelain", self.to_spec_content)
        self.assertIn("git branch --show-current", self.to_spec_content)

        self.assertRegex(self.orch_content, r"checked-out\s+`?feat/<feature-slug>`?\s+branch")
        self.assertRegex(self.orch_content, r"(?i)Pre-Flight (?:Feature )?Branch Gate")

        to_tickets_content = (REPO_ROOT / "skills" / "to-tickets" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("feat/<feature-slug>", to_tickets_content)
        self.assertRegex(to_tickets_content, r"git branch --show-current|git branch matches `?feat/<feature-slug>`?")

        implement_content = (REPO_ROOT / "skills" / "implement" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("feat/<feature-slug>", implement_content)
        self.assertIn("git branch --show-current", implement_content)

    def test_eval_01_spec_swarm_validator_negative_detections(self):
        """[EVAL-01] Validates that ManifestValidator.validate_spec_swarm_invariants detects missing invariants."""
        from scripts.internal.verify_integrity import ManifestValidator

        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            skills_dir = tmp / "skills" / "to-spec"
            skills_dir.mkdir(parents=True)
            to_spec_file = skills_dir / "SKILL.md"
            to_spec_file.write_text(self.to_spec_content, encoding="utf-8")

            rules_dir = tmp / "rules"
            rules_dir.mkdir(parents=True)
            orch_file = rules_dir / "subagent-orchestration.md"
            orch_file.write_text(
                (REPO_ROOT / "rules" / "subagent-orchestration.md").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            orch_sub_src = REPO_ROOT / "rules" / "orchestration"
            if orch_sub_src.is_dir():
                import shutil
                shutil.copytree(orch_sub_src, rules_dir / "orchestration")

            agents_file = rules_dir / "AGENTS.md"
            agents_file.write_text((REPO_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8"), encoding="utf-8")

            op_file = rules_dir / "operational-invariants.md"
            op_file.write_text((REPO_ROOT / "rules" / "operational-invariants.md").read_text(encoding="utf-8"), encoding="utf-8")

            scanned, baseline_errors = validator.validate_spec_swarm_invariants(tmp)
            self.assertEqual(len(baseline_errors), 0, f"Baseline fixture must pass with 0 errors, got: {baseline_errors}")

            corrupt_skill = self.to_spec_content.replace("[SWARM-01]", "[CORRUPT-01]")
            to_spec_file.write_text(corrupt_skill, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("SWARM-01" in e.message for e in errs), "Must detect missing [SWARM-01] in SKILL.md")
            to_spec_file.write_text(self.to_spec_content, encoding="utf-8")

            corrupt_branch01 = self.to_spec_content.replace("[BRANCH-01]", "[CORRUPT-BRANCH-01]")
            to_spec_file.write_text(corrupt_branch01, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("BRANCH-01" in e.message for e in errs), "Must detect missing [BRANCH-01] in SKILL.md")
            to_spec_file.write_text(self.to_spec_content, encoding="utf-8")

            corrupt_dirty = self.to_spec_content.replace("[ERR-BRANCH-DIRTY]", "[CORRUPT-DIRTY]")
            to_spec_file.write_text(corrupt_dirty, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("ERR-BRANCH-DIRTY" in e.message for e in errs), "Must detect missing [ERR-BRANCH-DIRTY] in SKILL.md")
            to_spec_file.write_text(self.to_spec_content, encoding="utf-8")

            corrupt_gate = re.sub(r"Pre-Flight (?:Feature )?Branch (?:Alignment|Inception)", "Generic Gate", self.to_spec_content)
            to_spec_file.write_text(corrupt_gate, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("Pre-Flight" in e.message and "Branch" in e.message for e in errs), "Must detect missing Pre-Flight Branch Alignment Gate in SKILL.md")
            to_spec_file.write_text(self.to_spec_content, encoding="utf-8")

            corrupt_porcelain = self.to_spec_content.replace("git status --porcelain", "git status")
            to_spec_file.write_text(corrupt_porcelain, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("git status --porcelain" in e.message for e in errs), "Must detect missing git status --porcelain in SKILL.md")
            to_spec_file.write_text(self.to_spec_content, encoding="utf-8")

            corrupt_show = self.to_spec_content.replace("git branch --show-current", "git branch")
            to_spec_file.write_text(corrupt_show, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("git branch --show-current" in e.message for e in errs), "Must detect missing git branch --show-current in SKILL.md")
            to_spec_file.write_text(self.to_spec_content, encoding="utf-8")

            corrupt_direct = self.to_spec_content.replace("--direct", "--custom-direct")
            to_spec_file.write_text(corrupt_direct, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("--direct" in e.message for e in errs), "Must detect missing --direct in SKILL.md")
            to_spec_file.write_text(self.to_spec_content, encoding="utf-8")

            corrupt_orch = self.orch_content.replace("feat/<feature-slug>", "feat/corrupt-branch")
            orch_file.write_text(corrupt_orch, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("feat/<feature-slug>" in e.message for e in errs), "Must detect missing feat/<feature-slug> in Sub-Trigger A4")
            orch_file.write_text(self.orch_content, encoding="utf-8")

            corrupt_binding = re.sub(r"checked-out\s+`?feat/<feature-slug>`?\s+branch", "detached HEAD", self.orch_content)
            orch_file.write_text(corrupt_binding, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("feature branch dispatch binding" in e.message for e in errs), "Must detect missing feature branch dispatch binding in Sub-Trigger A4")
            orch_file.write_text(self.orch_content, encoding="utf-8")

            corrupt_cb = re.sub(r"(?i)circuit breaker", "generic error handler", self.orch_content)
            orch_file.write_text(corrupt_cb, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("circuit breaker" in e.message for e in errs), "Must detect missing circuit breaker in Sub-Trigger A4")
            orch_file.write_text(self.orch_content, encoding="utf-8")

            # Downstream assertion gates negative detections (when skills exist)
            to_tickets_dir = tmp / "skills" / "to-tickets"
            to_tickets_dir.mkdir(parents=True)
            to_tickets_file = to_tickets_dir / "SKILL.md"
            to_tickets_content = (REPO_ROOT / "skills" / "to-tickets" / "SKILL.md").read_text(encoding="utf-8")
            to_tickets_file.write_text(to_tickets_content, encoding="utf-8")

            implement_dir = tmp / "skills" / "implement"
            implement_dir.mkdir(parents=True)
            implement_file = implement_dir / "SKILL.md"
            implement_content = (REPO_ROOT / "skills" / "implement" / "SKILL.md").read_text(encoding="utf-8")
            implement_file.write_text(implement_content, encoding="utf-8")

            scanned_full, errors_full = validator.validate_spec_swarm_invariants(tmp)
            self.assertEqual(len(errors_full), 0, f"Full fixtures must pass with 0 errors, got: {errors_full}")

            corrupt_tickets = to_tickets_content.replace("feat/<feature-slug>", "feat/corrupt-slug")
            to_tickets_file.write_text(corrupt_tickets, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("skills/to-tickets/SKILL.md must verify active git branch matches feat/<feature-slug>" in e.message for e in errs))
            to_tickets_file.write_text(to_tickets_content, encoding="utf-8")

            corrupt_impl = implement_content.replace("git branch --show-current", "git branch")
            implement_file.write_text(corrupt_impl, encoding="utf-8")
            _, errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any("skills/implement/SKILL.md must check branch via git branch --show-current" in e.message for e in errs))
            implement_file.write_text(implement_content, encoding="utf-8")

    def test_eval_02_e2e_swarm_topology(self):
        """[EVAL-02] Verifies swarm topology (Stage 1 drafter/researcher, Stage 2 auditor/reviewer/explorer)."""
        orch = self.orch_content

        self.assertRegex(
            orch,
            r"Sub-Trigger\s+A4:\s+Two-Stage Ephemeral Spec Swarm",
            "rules/subagent-orchestration.md must declare Sub-Trigger A4: Two-Stage Ephemeral Spec Swarm",
        )

        self.assertRegex(
            orch,
            r"(?is)Stage 1:.*?Spec Drafter.*?(?:spec-implementer|primary-researcher|TypeName:\s*\"self\")",
            "Sub-Trigger A4 must document Stage 1 Spec Drafter dispatching spec-implementer / primary-researcher or TypeName 'self'",
        )

        self.assertRegex(
            orch,
            r"(?is)Stage 2:.*?Adversarial Spec Auditor.*?(?:code-reviewer|design-explorer|adversarial worker)",
            "Sub-Trigger A4 must document Stage 2 Adversarial Spec Auditor dispatching code-reviewer / design-explorer / adversarial worker",
        )

        self.assertRegex(
            orch,
            r"(?i)pristine context window|0 prior tokens",
            "Sub-Trigger A4 must document pristine context window for Stage 2 Auditor",
        )

        self.assertIn("<original_task>", orch)
        self.assertIn("<prior_attempt>", orch)
        self.assertIn("<instructions>", orch)

    def test_eval_02_e2e_physical_seam_validation(self):
        """[EVAL-02] Physical seam validation via ./scripts/verify-spec.sh --verify-seams."""
        verify_script = REPO_ROOT / "scripts" / "verify-spec.sh"
        self.assertTrue(verify_script.is_file(), "scripts/verify-spec.sh must exist")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            valid_spec = tmp / "valid_seam_spec.md"
            valid_spec.write_text(
                "# Spec: Seam Verification Pass\n\n"
                "Domain: verification\n"
                "Status: ready-for-agent\n\n"
                "## User Stories & Testing Seams\n"
                "- Primary Seam: `scripts/internal/verify_integrity.py`\n\n"
                "## Requirements\n\n"
                "### Requirement: Seam Checking\n"
                "Verifies valid seam.\n\n"
                "#### Scenario: [SEAM-01] Valid seam inspection\n"
                "- GIVEN an existing source file\n"
                "- WHEN seam is verified\n"
                "- THEN verify-seams succeeds\n",
                encoding="utf-8",
            )

            res_valid = subprocess.run(
                [str(verify_script), "--verify-seams", str(valid_spec), "--repo-root", str(REPO_ROOT)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                res_valid.returncode,
                0,
                f"Expected verify-seams exit 0 for valid file but got {res_valid.returncode}: {res_valid.stderr}",
            )
            self.assertIn("scripts/internal/verify_integrity.py", res_valid.stdout)

            invalid_spec = tmp / "invalid_seam_spec.md"
            invalid_spec.write_text(
                "# Spec: Seam Verification Fail\n\n"
                "Domain: verification\n"
                "Status: ready-for-agent\n\n"
                "## User Stories & Testing Seams\n"
                "- Primary Seam: `src/nonexistent/hallucinated_module.ts`\n\n"
                "## Requirements\n\n"
                "### Requirement: Seam Checking\n"
                "Verifies invalid seam.\n\n"
                "#### Scenario: [SEAM-01] Missing seam inspection\n"
                "- GIVEN a missing source file\n"
                "- WHEN seam is verified\n"
                "- THEN verify-seams fails\n",
                encoding="utf-8",
            )

            res_invalid = subprocess.run(
                [str(verify_script), "--verify-seams", str(invalid_spec), "--repo-root", str(REPO_ROOT)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(
                res_invalid.returncode,
                0,
                "Expected verify-seams non-zero exit for non-existent seam file",
            )

    def test_eval_02_e2e_adversarial_scenario_quota_injection(self):
        """[EVAL-02] Adversarial scenario quota injection (Gherkin scenarios with error/edge cases)."""
        content = self.to_spec_content

        # Verifies requirements contain negative [ERR-xx] or boundary [EDGE-xx] scenarios
        self.assertRegex(
            content,
            r"(?i)every requirement MUST contain at least one negative scenario\s*\(`?\[ERR-xx\]`?\)\s*or boundary scenario\s*\(`?\[EDGE-xx\]`?\)",
        )

        # Probes across 3 mandatory failure categories
        self.assertIn("Boundary & Schema Validation Failure", content)
        self.assertIn("External Dependency & IO/Network Failure", content)
        self.assertIn("State Conflicts & Concurrency/Idempotency", content)

        # In-place injection
        self.assertRegex(
            content,
            r"(?i)injects? the Given/When/Then steps directly into `?\.scratch/<feature-slug>/spec\.md`? in-place",
        )

    def test_eval_02_e2e_baseline_diff_protection_and_reconcile(self):
        """[EVAL-02] Baseline diff protection (--reconcile and --diff-check preserving baseline scenarios)."""
        from scripts.internal.verify_spec import SpecBaselineDiffChecker, SpecReconciler

        living_spec = (
            "# Spec: User Management\n\n"
            "Domain: users\n"
            "Status: ready-for-agent\n\n"
            "## Requirements\n\n"
            "### Requirement: User Profile\n"
            "User profile management.\n\n"
            "#### Scenario: [USER-01] Fetch profile\n"
            "- GIVEN existing user\n"
            "- WHEN profile requested\n"
            "- THEN return user details\n\n"
            "#### Scenario: [USER-02] Update display name\n"
            "- GIVEN valid new name\n"
            "- WHEN display name updated\n"
            "- THEN name is updated\n"
        )

        delta_spec = (
            "# Spec Delta: Extended Profile\n\n"
            "Target Domain: users\n"
            "Target Spec: docs/specs/users/spec.md\n"
            "Status: ready-for-agent\n\n"
            "## MODIFIED Requirements\n\n"
            "### Requirement: User Profile\n"
            "User profile management with avatar.\n\n"
            "#### Scenario: [USER-01] Fetch profile with avatar\n"
            "- GIVEN existing user with avatar\n"
            "- WHEN profile requested\n"
            "- THEN return user details and avatar url\n"
        )

        # 1. Baseline diff check detects omission of [USER-02]
        checker = SpecBaselineDiffChecker()
        diff_res = checker.diff_check(delta_spec, living_spec)
        self.assertFalse(diff_res["valid"])
        self.assertEqual(len(diff_res["omitted_scenarios"]), 1)
        self.assertEqual(diff_res["omitted_scenarios"][0]["tag"], "USER-02")

        # 2. Reconciler preserves [USER-02] in living spec via Additive Scenario Merging
        reconciler = SpecReconciler()
        reconciled = reconciler.reconcile_strings(delta_spec, living_spec)
        self.assertIn("[USER-01] Fetch profile with avatar", reconciled)
        self.assertIn("[USER-02] Update display name", reconciled)



    def test_eval_01_rules_agents_and_operational_invariants_sub_trigger_a4_enforcement(self):
        """[EVAL-01] Validates rules/AGENTS.md and operational-invariants.md reference Sub-Trigger A4."""
        from scripts.internal.verify_integrity import ManifestValidator

        # 1. Assert rules/AGENTS.md references Sub-Trigger A4 / Two-Stage Ephemeral Spec Swarm
        agents_content = (REPO_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
        self.assertTrue(
            "Sub-Trigger A4" in agents_content or "Two-Stage Ephemeral Spec Swarm" in agents_content,
            "rules/AGENTS.md must reference Sub-Trigger A4 or Two-Stage Ephemeral Spec Swarm",
        )

        # 2. Assert rules/operational-invariants.md references Sub-Trigger A4
        op_content = (REPO_ROOT / "rules" / "operational-invariants.md").read_text(encoding="utf-8")
        self.assertTrue(
            "Sub-Trigger A4" in op_content or "Two-Stage Ephemeral Spec Swarm" in op_content,
            "rules/operational-invariants.md must reference Sub-Trigger A4 or Two-Stage Ephemeral Spec Swarm",
        )

        # 3. Assert validator flags violations when missing
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            rules_dir = tmp / "rules"
            rules_dir.mkdir()
            skills_dir = tmp / "skills" / "to-spec"
            skills_dir.mkdir(parents=True)

            # Copy valid to-spec skill and subagent-orchestration
            (skills_dir / "SKILL.md").write_text(self.to_spec_content, encoding="utf-8")
            (rules_dir / "subagent-orchestration.md").write_text(self.orch_content, encoding="utf-8")

            # Missing Sub-Trigger A4 in rules/AGENTS.md
            (rules_dir / "AGENTS.md").write_text("# Master Composer\nNo sub-trigger here\n", encoding="utf-8")
            (rules_dir / "operational-invariants.md").write_text("# Op Invariants\nNo sub-trigger here\n", encoding="utf-8")

            scanned, errors = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(
                any("rules/AGENTS.md must reference Sub-Trigger A4" in e.message for e in errors),
                "Validator must report violation when rules/AGENTS.md lacks Sub-Trigger A4",
            )
            self.assertTrue(
                any("rules/operational-invariants.md must reference Sub-Trigger A4" in e.message for e in errors),
                "Validator must report violation when rules/operational-invariants.md lacks Sub-Trigger A4",
            )

    def test_eval_02_e2e_seam_verification_symbol_and_line_anchors(self):
        """[EVAL-02] Physical seam verification supports #symbol, :symbol, and :line suffixes."""
        verify_script = REPO_ROOT / "scripts" / "verify-spec.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            spec_file = tmp / "symbol_seam_spec.md"
            spec_file.write_text(
                "# Spec: Symbol Anchors\n\n"
                "Domain: verification\n"
                "Status: ready-for-agent\n\n"
                "## User Stories & Testing Seams\n"
                "- Primary Seam: `scripts/internal/verify_integrity.py#validate_spec_swarm_invariants`\n"
                "- Secondary Seam: `scripts/internal/verify_integrity.py:ManifestValidator`\n"
                "- Line Seam: `scripts/internal/verify_integrity.py:42`\n\n"
                "## Requirements\n\n"
                "### Requirement: Seam Checking\n"
                "#### Scenario: [SEAM-01] Valid seam\n"
                "- GIVEN valid seams with symbols\n"
                "- WHEN seam verified\n"
                "- THEN exit 0\n",
                encoding="utf-8",
            )
            res = subprocess.run(
                [str(verify_script), "--verify-seams", str(spec_file), "--repo-root", str(REPO_ROOT)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"Expected 0 but got {res.returncode}: {res.stderr}")
            self.assertIn("scripts/internal/verify_integrity.py", res.stdout)

    def test_eval_02_e2e_greenfield_localized_context_and_hallucination_rejection(self):
        """[EVAL-02] Greenfield inspection is localized and rejects hallucinated seams despite intro greenfield mentions."""
        verify_script = REPO_ROOT / "scripts" / "verify-spec.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)

            # Adversarial test: General greenfield project in header, but hallucinated seam in body -> MUST FAIL
            bad_spec = tmp / "hallucinated_with_intro_greenfield.md"
            bad_spec.write_text(
                "# Spec: Greenfield System Architecture\n\n"
                "This is a massive greenfield platform build from scratch.\n"
                "Domain: greenfield\n"
                "Status: ready-for-agent\n\n"
                "## User Stories & Testing Seams\n"
                "- Primary Seam: `src/hallucinated/nonexistent_seam.ts`\n\n"
                "## Requirements\n\n"
                "### Requirement: Test\n"
                "#### Scenario: [REQ-01] Test\n"
                "- GIVEN a\n- WHEN b\n- THEN c\n",
                encoding="utf-8",
            )
            res_bad = subprocess.run(
                [str(verify_script), "--verify-seams", str(bad_spec), "--repo-root", str(REPO_ROOT)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res_bad.returncode, 0, "Seam verifier must NOT allow hallucinated seam due to intro greenfield")
            self.assertIn("Referenced testing seam does not exist on disk", res_bad.stderr)

            # Explicit localized greenfield contract -> MUST PASS
            good_spec = tmp / "explicit_greenfield_contract.md"
            good_spec.write_text(
                "# Spec: Explicit Greenfield Contract\n\n"
                "Domain: core\n"
                "Status: ready-for-agent\n\n"
                "## User Stories & Testing Seams\n"
                "- Primary Seam (Greenfield public interface contract requiring vertical slice scaffolding in Ticket 01): `src/core/new_engine.ts`\n\n"
                "## Requirements\n\n"
                "### Requirement: Core Engine\n"
                "#### Scenario: [CORE-01] Engine start\n"
                "- GIVEN new engine\n- WHEN started\n- THEN ok\n",
                encoding="utf-8",
            )
            res_good = subprocess.run(
                [str(verify_script), "--verify-seams", str(good_spec), "--repo-root", str(REPO_ROOT)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_good.returncode, 0, f"Expected 0 for explicit greenfield contract but got {res_good.returncode}: {res_good.stderr}")
            self.assertIn("[GREENFIELD CONTRACT] src/core/new_engine.ts", res_good.stdout)

    def test_eval_02_e2e_empty_spec_and_json_error_handling(self):
        """[EVAL-02] Empty spec file and missing file return valid JSON errors under --json."""
        verify_script = REPO_ROOT / "scripts" / "verify-spec.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            empty_spec = tmp / "empty_spec.md"
            empty_spec.write_text("   \n\n  ", encoding="utf-8")

            res_empty = subprocess.run(
                [str(verify_script), "--verify-seams", str(empty_spec), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res_empty.returncode, 0)
            import json
            data = json.loads(res_empty.stdout)
            self.assertFalse(data["valid"])
            self.assertIn("Specification content is empty", data["errors"][0])

            res_missing = subprocess.run(
                [str(verify_script), "--verify-seams", str(tmp / "nonexistent.md"), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res_missing.returncode, 0)
            data_missing = json.loads(res_missing.stdout)
            self.assertFalse(data_missing["valid"])
            self.assertTrue(any("not found" in err for err in data_missing["errors"]))

    def test_eval_02_e2e_preflight_branch_lifecycle_test_cases(self):
        """[EVAL-02] Test suite covers working tree hygiene, slug validation, lock contention, idempotent checkout, and swarm execution."""
        test_file_content = (REPO_ROOT / "tests" / "test_spec_swarm.py").read_text(encoding="utf-8")

        self.assertIn("def test_branch_dirty_rejection_on_uncommitted_changes", test_file_content)
        self.assertIn("def test_branch_slug_rejection_on_malformed_or_empty_slug", test_file_content)
        self.assertIn("def test_branch_nested_rejection_on_unmerged_non_base_branch", test_file_content)
        self.assertIn("def test_branch_lock_failure_diagnostics", test_file_content)
        self.assertIn("def test_branch_exists_idempotent_checkout", test_file_content)
        self.assertIn("def test_branch_creation_on_clean_working_tree", test_file_content)
        self.assertIn("def test_swarm_on_feature_branch", test_file_content)


class TestBranchFirstInceptionCommit(unittest.TestCase):
    """[BRANCH-FIRST-01] [ERR-BRANCH-FIRST-01] [EDGE-BRANCH-FIRST-01] Branch-First /to-spec Step 1 tests."""

    def setUp(self) -> None:
        self.to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        self.to_spec_content = self.to_spec_path.read_text(encoding="utf-8")
        match = re.search(
            r"```bash\s*\n(# Pre-Flight Feature Branch Gate.*?)\n```",
            self.to_spec_content,
            re.DOTALL,
        )
        self.assertIsNotNone(match, "skills/to-spec/SKILL.md must define Pre-Flight Feature Branch Gate bash block")
        assert match is not None
        self.gate_script = match.group(1)

    def _init_repo(self, tmp: Path) -> str:
        subprocess.run(["git", "init"], cwd=tmp, check=True, capture_output=True)
        subprocess.run(["git", "checkout", "-B", "main"], cwd=tmp, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp, check=True, capture_output=True)
        (tmp / "README.md").write_text("base\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=tmp, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=tmp, check=True, capture_output=True)
        return subprocess.run(
            ["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True
        ).stdout.strip()

    def test_branch_first_01_switches_before_committing_context_and_custom_domain_docs(self) -> None:
        """[BRANCH-FIRST-01] Checks out feat/<slug> BEFORE committing GLOSSARY.md, GLOSSARY-MAP.md, CONTEXT.md, docs/adr/*, and custom docs/agents/domain.md paths; leaves main untouched."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "docs" / "agents").mkdir(parents=True)
            (tmp / "docs" / "agents" / "domain.md").write_text(
                "# Domain Docs\n\n- Custom domain model: `docs/domain-model.md`\n",
                encoding="utf-8",
            )
            base_sha = self._init_repo(tmp)
            subprocess.run(["git", "add", "docs/agents/domain.md"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add domain config"], cwd=tmp, check=True, capture_output=True)
            main_sha_before = subprocess.run(
                ["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True
            ).stdout.strip()
            self.assertNotEqual(main_sha_before, base_sha)

            # Create uncommitted inception domain documents on main
            (tmp / "GLOSSARY.md").write_text("# Glossary\n", encoding="utf-8")
            (tmp / "GLOSSARY-MAP.md").write_text("# Map\n", encoding="utf-8")
            (tmp / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")
            (tmp / "docs" / "adr").mkdir(parents=True, exist_ok=True)
            (tmp / "docs" / "adr" / "0057-new.md").write_text("# ADR 0057\n", encoding="utf-8")
            (tmp / "docs" / "domain-model.md").write_text("# Domain Model\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", "-c", self.gate_script, "--", "my-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"Expected exit 0, got {res.returncode}:\nSTDOUT:{res.stdout}\nSTDERR:{res.stderr}")

            active_branch = subprocess.run(
                ["git", "branch", "--show-current"], cwd=tmp, check=True, capture_output=True, text=True
            ).stdout.strip()
            self.assertEqual(active_branch, "feat/my-feature")

            main_sha_after = subprocess.run(
                ["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True
            ).stdout.strip()
            self.assertEqual(main_sha_after, main_sha_before, "main branch MUST NOT receive any inception commit")

            feat_sha = subprocess.run(
                ["git", "rev-parse", "feat/my-feature"], cwd=tmp, check=True, capture_output=True, text=True
            ).stdout.strip()
            self.assertNotEqual(feat_sha, main_sha_before)

            committed_files = subprocess.run(
                ["git", "diff-tree", "--no-commit-id", "--name-only", "-r", "feat/my-feature"],
                cwd=tmp,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.splitlines()
            for expected in (
                "GLOSSARY.md",
                "GLOSSARY-MAP.md",
                "CONTEXT.md",
                "docs/adr/0057-new.md",
                "docs/domain-model.md",
            ):
                self.assertIn(expected, committed_files, f"Expected {expected} committed on feat/my-feature")

            porcelain = subprocess.run(
                ["git", "status", "--porcelain"], cwd=tmp, check=True, capture_output=True, text=True
            ).stdout.strip()
            self.assertEqual(porcelain, "", f"Working tree should be clean after inception commit, got: {porcelain}")

    def test_err_branch_first_01_rejects_mixed_dirty_code_slug_nested_and_lock_without_touching_main(self) -> None:
        """[ERR-BRANCH-FIRST-01] Rejects (a) mixed dirty tree (CONTEXT.md + src/app.ts), (b) dirty src/app.py, (c) invalid slug, (d) unrelated branch, (e) .git/index.lock / read-only .git without touching main."""
        # (a) Mixed dirty working tree: uncommitted CONTEXT.md + src/app.ts
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            main_sha = self._init_repo(tmp)
            (tmp / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")
            (tmp / "src").mkdir()
            (tmp / "src" / "app.ts").write_text("export const x = 1;\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", "-c", self.gate_script, "--", "my-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("[ERR-BRANCH-DIRTY]", res.stdout + res.stderr)
            self.assertEqual(
                subprocess.run(["git", "branch", "--show-current"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(),
                "main",
            )
            self.assertEqual(
                subprocess.run(["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(),
                main_sha,
            )
            branches = subprocess.run(["git", "branch"], cwd=tmp, check=True, capture_output=True, text=True).stdout
            self.assertNotIn("feat/my-feature", branches)

        # (b) Dirty src/app.py alone
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            main_sha = self._init_repo(tmp)
            (tmp / "src").mkdir()
            (tmp / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", "-c", self.gate_script, "--", "my-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("[ERR-BRANCH-DIRTY]", res.stdout + res.stderr)
            self.assertEqual(
                subprocess.run(["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(),
                main_sha,
            )

        # (c) Invalid slug Bad_Slug!
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            main_sha = self._init_repo(tmp)
            (tmp / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", "-c", self.gate_script, "--", "Bad_Slug!"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("[ERR-BRANCH-SLUG]", res.stdout + res.stderr)
            self.assertEqual(
                subprocess.run(["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(),
                main_sha,
            )

        # (d) Unrelated active branch feat/other
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            main_sha = self._init_repo(tmp)
            subprocess.run(["git", "checkout", "-b", "feat/other"], cwd=tmp, check=True, capture_output=True)
            (tmp / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", "-c", self.gate_script, "--", "my-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("[ERR-BRANCH-NESTED]", res.stdout + res.stderr)
            self.assertEqual(
                subprocess.run(["git", "branch", "--show-current"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(),
                "feat/other",
            )
            self.assertEqual(
                subprocess.run(["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(),
                main_sha,
            )

        # (e) .git/index.lock, .git/HEAD.lock, and read-only .git with dirty CONTEXT.md
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            main_sha = self._init_repo(tmp)
            (tmp / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")
            (tmp / ".git" / "index.lock").write_text("lock\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", "-c", self.gate_script, "--", "my-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("[ERR-BRANCH-LOCK]", res.stdout + res.stderr)
            self.assertEqual(
                subprocess.run(["git", "branch", "--show-current"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(),
                "main",
            )
            self.assertEqual(
                subprocess.run(["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(),
                main_sha,
            )

            # Also check .git/HEAD.lock
            (tmp / ".git" / "index.lock").unlink()
            (tmp / ".git" / "HEAD.lock").write_text("lock\n", encoding="utf-8")
            res_head = subprocess.run(
                ["bash", "-c", self.gate_script, "--", "my-feature"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_head.returncode, 1)
            self.assertIn("[ERR-BRANCH-LOCK]", res_head.stdout + res_head.stderr)
            (tmp / ".git" / "HEAD.lock").unlink()

            # Also check read-only .git directory causing git checkout -b IO failure
            import os
            refs_heads = tmp / ".git" / "refs" / "heads"
            os.chmod(refs_heads, 0o555)
            os.chmod(tmp / ".git", 0o555)
            try:
                res_ro = subprocess.run(
                    ["bash", "-c", self.gate_script, "--", "my-feature"],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                )
            finally:
                os.chmod(tmp / ".git", 0o755)
                os.chmod(refs_heads, 0o755)
            self.assertEqual(res_ro.returncode, 1)
            self.assertIn("[ERR-BRANCH-LOCK]", res_ro.stdout + res_ro.stderr)
            self.assertEqual(
                subprocess.run(["git", "branch", "--show-current"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(),
                "main",
            )
            self.assertEqual(
                subprocess.run(["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(),
                main_sha,
            )

    def test_branch_first_handles_staged_rename_deletion_and_readonly_on_feature_branch(self) -> None:
        """[BRANCH-FIRST-01] [ERR-BRANCH-FIRST-01] Handles staged rename (git mv) / deletion of inception docs and read-only .git when already on feat/<slug>."""
        import os

        # 1. Staged rename + staged deletion of inception docs on main -> committed strictly on feat/<slug>
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "docs" / "agents").mkdir(parents=True)
            (tmp / "docs" / "agents" / "domain.md").write_text("- Custom: `./docs/domain-model.md`\n", encoding="utf-8")
            (tmp / "GLOSSARY.md").write_text("# Glossary\n", encoding="utf-8")
            (tmp / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")
            self._init_repo(tmp)
            subprocess.run(["git", "add", "docs/agents/domain.md", "GLOSSARY.md", "CONTEXT.md"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add inception baselines"], cwd=tmp, check=True, capture_output=True)
            main_sha_before = subprocess.run(["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip()

            subprocess.run(["git", "mv", "GLOSSARY.md", "GLOSSARY-MAP.md"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "rm", "CONTEXT.md"], cwd=tmp, check=True, capture_output=True)
            (tmp / "docs" / "domain-model.md").write_text("# Domain Model\n", encoding="utf-8")

            res = subprocess.run(["bash", "-c", self.gate_script, "--", "rename-feature"], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"Expected exit 0, got {res.returncode}:\nSTDOUT:{res.stdout}\nSTDERR:{res.stderr}")
            self.assertEqual(subprocess.run(["git", "branch", "--show-current"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(), "feat/rename-feature")
            self.assertEqual(subprocess.run(["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(), main_sha_before)
            self.assertEqual(subprocess.run(["git", "status", "--porcelain"], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip(), "")

        # 2. Already on feat/<slug> with read-only .git emits [ERR-BRANCH-LOCK]
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            self._init_repo(tmp)
            subprocess.run(["git", "checkout", "-b", "feat/ro-feature"], cwd=tmp, check=True, capture_output=True)
            (tmp / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")
            os.chmod(tmp / ".git", 0o555)
            try:
                res = subprocess.run(["bash", "-c", self.gate_script, "--", "ro-feature"], cwd=tmp, capture_output=True, text=True)
            finally:
                os.chmod(tmp / ".git", 0o755)
            self.assertEqual(res.returncode, 1)
            self.assertIn("[ERR-BRANCH-LOCK]", res.stdout + res.stderr)

    def test_edge_branch_first_01_idempotent_checkout_commits_on_existing_feature_branch(self) -> None:
        """[EDGE-BRANCH-FIRST-01] Idempotent checkout onto existing feat/existing-track commits GLOSSARY.md, CONTEXT.md, docs/adr/0058-decision.md strictly on feature branch."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            main_sha = self._init_repo(tmp)
            subprocess.run(["git", "branch", "feat/existing-track"], cwd=tmp, check=True, capture_output=True)

            (tmp / "GLOSSARY.md").write_text("# Glossary\n", encoding="utf-8")
            (tmp / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")
            (tmp / "docs" / "adr").mkdir(parents=True, exist_ok=True)
            (tmp / "docs" / "adr" / "0058-decision.md").write_text("# ADR 0058\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", "-c", self.gate_script, "--", "existing-track"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"Expected exit 0, got {res.returncode}:\nSTDOUT:{res.stdout}\nSTDERR:{res.stderr}")
            self.assertIn("[EDGE-BRANCH-EXISTS]", res.stdout + res.stderr)

            active_branch = subprocess.run(
                ["git", "branch", "--show-current"], cwd=tmp, check=True, capture_output=True, text=True
            ).stdout.strip()
            self.assertEqual(active_branch, "feat/existing-track")

            main_sha_after = subprocess.run(
                ["git", "rev-parse", "main"], cwd=tmp, check=True, capture_output=True, text=True
            ).stdout.strip()
            self.assertEqual(main_sha_after, main_sha)

            committed_files = subprocess.run(
                ["git", "diff-tree", "--no-commit-id", "--name-only", "-r", "feat/existing-track"],
                cwd=tmp,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.splitlines()
            for expected in ("GLOSSARY.md", "CONTEXT.md", "docs/adr/0058-decision.md"):
                self.assertIn(expected, committed_files)

    def test_validate_spec_swarm_invariants_enforces_branch_first_and_whitelists(self) -> None:
        """ManifestValidator.validate_spec_swarm_invariants rejects commit-before-checkout ordering and missing CONTEXT.md/GLOSSARY-MAP.md/domain.md whitelist support."""
        import shutil
        from scripts.internal.verify_integrity import ManifestValidator

        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / "skills" / "to-spec").mkdir(parents=True)
            (tmp / "rules").mkdir(parents=True)
            (tmp / "skills" / "to-spec" / "SKILL.md").write_text(self.to_spec_content, encoding="utf-8")
            for rname in ("subagent-orchestration.md", "AGENTS.md", "operational-invariants.md"):
                (tmp / "rules" / rname).write_text((REPO_ROOT / "rules" / rname).read_text(encoding="utf-8"), encoding="utf-8")
            shutil.copytree(REPO_ROOT / "rules" / "orchestration", tmp / "rules" / "orchestration")

            _, base_errs = validator.validate_spec_swarm_invariants(tmp)
            self.assertEqual(base_errs, [], f"Baseline must pass: {base_errs}")

            # 1. Missing CONTEXT.md in whitelist
            (tmp / "skills" / "to-spec" / "SKILL.md").write_text(
                self.to_spec_content.replace("CONTEXT.md", "OTHER.md"), encoding="utf-8"
            )
            _, errs_ctx = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any(e.category == "SPEC_SWARM_VIOLATION" and "CONTEXT.md" in e.message for e in errs_ctx))

            # 2. Commit before checkout ordering regression
            inverted = self.to_spec_content.replace(
                "# Pre-Flight Feature Branch Gate",
                "# Pre-Flight Feature Branch Gate\ngit commit -m 'premature'\n",
                1,
            )
            (tmp / "skills" / "to-spec" / "SKILL.md").write_text(inverted, encoding="utf-8")
            _, errs_order = validator.validate_spec_swarm_invariants(tmp)
            self.assertTrue(any(e.category == "SPEC_SWARM_VIOLATION" and "Branch-First" in e.message for e in errs_order))

if __name__ == "__main__":
    unittest.main()




