#!/usr/bin/env python3
"""
tests/test_spec_engine.py
Comprehensive unit test suite for the Living Specifications & Brownfield Delta Engine.
Verifies AST parsing, validation error reporting, Additive Scenario Merging,
idempotent reconciliation, coverage checking, and declarative workflow DAG verification.
"""

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Add project root to sys.path so scripts.internal modules can be imported directly
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_spec import (
    SpecASTParser,
    SpecValidator,
    SpecReconciler,
    SpecCoverageChecker,
    WorkflowDAGChecker,
    Requirement,
    Scenario,
    SpecAST,
)
from scripts.internal.verify_integrity import ManifestValidator


SAMPLE_DELTA_SPEC = """# Spec Delta: OAuth2 Refresh Token Rotation

Target Domain: auth
Target Spec: docs/specs/auth/spec.md
Status: ready-for-agent

## Context & Motivation
Rotate refresh tokens on every refresh request to prevent replay attacks.

## ADDED Requirements
### Requirement: Token Revocation
The auth module MUST revoke all tokens in a family upon detecting replay.
#### Scenario: [AUTH-03] Replay Attack Detected
- GIVEN a previously used refresh token is presented
- WHEN the token refresh endpoint is invoked
- THEN all tokens in the token family are revoked
- AND an alert is emitted to the audit log

## MODIFIED Requirements
### Requirement: Token Refresh
The auth module SHALL issue a new refresh token with each refresh request.
#### Scenario: [AUTH-01] Successful Token Refresh
- GIVEN a valid active refresh token
- WHEN the client requests a token refresh
- THEN a new access token is returned
- AND a new refresh token is issued

## REMOVED Requirements
### Requirement: Legacy Session Auth
Deprecated legacy cookie session endpoint replaced by OAuth2 bearer tokens.
"""

SAMPLE_LIVING_SPEC = """# Spec: Authentication System

Domain: auth
Status: ready-for-agent

## Context & Motivation
Baseline authentication and authorization contracts.

## Requirements
### Requirement: Token Refresh
The auth module guarantees token refresh functionality.
#### Scenario: [AUTH-01] Successful Token Refresh
- GIVEN a valid refresh token
- WHEN the refresh endpoint is invoked
- THEN a new access token is issued

#### Scenario: [AUTH-02] Expired Token Rejected
- GIVEN an expired refresh token
- WHEN the refresh endpoint is invoked
- THEN an HTTP 401 Unauthorized error is returned

#### Scenario: [AUTH-04] Rate Limiting On Refresh
- GIVEN a client exceeding 10 refresh attempts per minute
- WHEN the refresh endpoint is invoked
- THEN an HTTP 429 Too Many Requests error is returned

### Requirement: Legacy Session Auth
The auth module supports legacy cookies for backward compatibility.
#### Scenario: [AUTH-LEGACY-01] Cookie Session Login
- GIVEN valid credentials
- WHEN login endpoint is invoked
- THEN a session cookie is set
"""


class TestSpecASTParser(unittest.TestCase):
    """Verifies AST parsing of Delta and Living Specifications."""

    def setUp(self):
        self.parser = SpecASTParser()

    def test_parse_delta_spec(self):
        ast = self.parser.parse_string(SAMPLE_DELTA_SPEC)
        self.assertEqual(ast.spec_type, "delta")
        self.assertEqual(ast.title, "OAuth2 Refresh Token Rotation")
        self.assertEqual(ast.headers.get("Target Domain"), "auth")
        self.assertEqual(ast.headers.get("Target Spec"), "docs/specs/auth/spec.md")
        self.assertEqual(ast.headers.get("Status"), "ready-for-agent")
        self.assertIn("Rotate refresh tokens", ast.context)

        # ADDED Requirements
        self.assertEqual(len(ast.added_requirements), 1)
        added_req = ast.added_requirements[0]
        self.assertEqual(added_req.name, "Token Revocation")
        self.assertIn("The auth module MUST revoke", added_req.description)
        self.assertEqual(len(added_req.scenarios), 1)
        scenario = added_req.scenarios[0]
        self.assertEqual(scenario.tag, "AUTH-03")
        self.assertEqual(scenario.name, "Replay Attack Detected")
        self.assertEqual(len(scenario.steps), 4)
        self.assertTrue(scenario.steps[0].startswith("GIVEN"))
        self.assertTrue(scenario.steps[1].startswith("WHEN"))
        self.assertTrue(scenario.steps[2].startswith("THEN"))
        self.assertTrue(scenario.steps[3].startswith("AND"))

        # MODIFIED Requirements
        self.assertEqual(len(ast.modified_requirements), 1)
        mod_req = ast.modified_requirements[0]
        self.assertEqual(mod_req.name, "Token Refresh")
        self.assertEqual(len(mod_req.scenarios), 1)
        self.assertEqual(mod_req.scenarios[0].tag, "AUTH-01")

        # REMOVED Requirements
        self.assertEqual(len(ast.removed_requirements), 1)
        rem_req = ast.removed_requirements[0]
        self.assertEqual(rem_req.name, "Legacy Session Auth")
        self.assertIn("Deprecated legacy cookie", rem_req.description)

    def test_parse_living_spec(self):
        ast = self.parser.parse_string(SAMPLE_LIVING_SPEC)
        self.assertEqual(ast.spec_type, "living")
        self.assertEqual(ast.title, "Authentication System")
        self.assertEqual(ast.headers.get("Domain"), "auth")
        self.assertEqual(len(ast.requirements), 2)

        req1 = ast.requirements[0]
        self.assertEqual(req1.name, "Token Refresh")
        self.assertEqual(len(req1.scenarios), 3)
        self.assertEqual(req1.scenarios[0].tag, "AUTH-01")
        self.assertEqual(req1.scenarios[1].tag, "AUTH-02")
        self.assertEqual(req1.scenarios[2].tag, "AUTH-04")

        req2 = ast.requirements[1]
        self.assertEqual(req2.name, "Legacy Session Auth")
        self.assertEqual(len(req2.scenarios), 1)

    def test_parse_scenario_without_tag(self):
        content = """# Spec: User Profile
Domain: users

## Requirements
### Requirement: Profile View
#### Scenario: Viewing Own Profile
- GIVEN an authenticated user
- WHEN navigating to /profile
- THEN the user profile is displayed
"""
        ast = self.parser.parse_string(content)
        self.assertEqual(len(ast.requirements), 1)
        sc = ast.requirements[0].scenarios[0]
        self.assertIsNone(sc.tag)
        self.assertEqual(sc.name, "Viewing Own Profile")
        self.assertEqual(len(sc.steps), 3)


class TestSpecValidator(unittest.TestCase):
    """Verifies grammar, header normalization, and scenario completeness checks."""

    def setUp(self):
        self.validator = SpecValidator()

    def test_validate_valid_delta_spec(self):
        result = self.validator.validate_string(SAMPLE_DELTA_SPEC)
        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["stats"]["domain"], "auth")
        self.assertEqual(result["stats"]["added_requirements"], 1)
        self.assertEqual(result["stats"]["modified_requirements"], 1)
        self.assertEqual(result["stats"]["removed_requirements"], 1)
        self.assertEqual(result["stats"]["total_scenarios"], 2)

    def test_validate_valid_living_spec(self):
        result = self.validator.validate_string(SAMPLE_LIVING_SPEC)
        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["stats"]["domain"], "auth")
        self.assertEqual(result["stats"]["requirements"], 2)
        self.assertEqual(result["stats"]["total_scenarios"], 4)

    def test_validate_missing_title(self):
        bad_spec = """Target Domain: auth\n\n## ADDED Requirements\n### Requirement: Foo\n#### Scenario: Bar\n- GIVEN x\n- WHEN y\n- THEN z\n"""
        result = self.validator.validate_string(bad_spec)
        self.assertFalse(result["valid"])
        self.assertTrue(any("title" in err.lower() for err in result["errors"]))

    def test_validate_missing_domain(self):
        bad_spec = """# Spec Delta: Auth\n\n## ADDED Requirements\n### Requirement: Foo\n#### Scenario: Bar\n- GIVEN x\n- WHEN y\n- THEN z\n"""
        result = self.validator.validate_string(bad_spec)
        self.assertFalse(result["valid"])
        self.assertTrue(any("domain" in err.lower() for err in result["errors"]))

    def test_validate_incomplete_scenario_missing_then(self):
        bad_spec = """# Spec: Auth\nDomain: auth\n\n## Requirements\n### Requirement: Foo\n#### Scenario: Bar\n- GIVEN x\n- WHEN y\n"""
        result = self.validator.validate_string(bad_spec)
        self.assertFalse(result["valid"])
        self.assertTrue(any("THEN" in err for err in result["errors"]))

    def test_validate_strict_mode_untagged_scenario(self):
        spec = """# Spec: Auth\nDomain: auth\n\n## Requirements\n### Requirement: Foo\nThe module MUST work.\n#### Scenario: Untagged Scenario\n- GIVEN x\n- WHEN y\n- THEN z\n"""
        result_lenient = self.validator.validate_string(spec, strict=False)
        self.assertTrue(result_lenient["valid"])

        result_strict = self.validator.validate_string(spec, strict=True)
        self.assertFalse(result_strict["valid"])
        self.assertTrue(any("tag" in err.lower() for err in result_strict["errors"]))

    def test_validate_strict_mode_step_ordering(self):
        spec = """# Spec: Auth\nDomain: auth\n\n## Requirements\n### Requirement: Foo\nThe module MUST work.\n#### Scenario: [AUTH-01] Out of Order\n- WHEN y\n- GIVEN x\n- THEN z\n"""
        result_strict = self.validator.validate_string(spec, strict=True)
        self.assertFalse(result_strict["valid"])
        self.assertTrue(any("ordering" in err.lower() or "order" in err.lower() for err in result_strict["errors"]))

    def test_validate_file_with_directory(self):
        """Verifies validate_file accepts a directory path containing spec.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / "feat"
            feat_dir.mkdir()
            (feat_dir / "spec.md").write_text(SAMPLE_DELTA_SPEC, encoding="utf-8")
            res = self.validator.validate_file(feat_dir)
            self.assertTrue(res["valid"])


class TestAdditiveScenarioMergingAndReconciler(unittest.TestCase):
    """Verifies Additive Scenario Merging and idempotent reconciliation."""

    def setUp(self):
        self.reconciler = SpecReconciler()

    def test_scenario_omission_trap_prevention(self):
        """
        When modifying a requirement with only 1 scenario, all other preexisting
        scenarios in the living baseline MUST be preserved without loss.
        """
        reconciled_md = self.reconciler.reconcile_strings(SAMPLE_DELTA_SPEC, SAMPLE_LIVING_SPEC)

        parser = SpecASTParser()
        ast = parser.parse_string(reconciled_md)

        # Requirement 'Token Refresh' was modified with [AUTH-01].
        # Preexisting scenarios [AUTH-02] and [AUTH-04] MUST still exist!
        token_refresh_req = next(r for r in ast.requirements if r.name == "Token Refresh")
        scenario_tags = [s.tag for s in token_refresh_req.scenarios]

        self.assertIn("AUTH-01", scenario_tags)
        self.assertIn("AUTH-02", scenario_tags)
        self.assertIn("AUTH-04", scenario_tags)
        self.assertEqual(len(token_refresh_req.scenarios), 3)

        # AUTH-01 steps must be updated to the delta version
        auth_01 = next(s for s in token_refresh_req.scenarios if s.tag == "AUTH-01")
        self.assertTrue(any("new refresh token is issued" in step for step in auth_01.steps))

    def test_added_requirement_is_appended(self):
        reconciled_md = self.reconciler.reconcile_strings(SAMPLE_DELTA_SPEC, SAMPLE_LIVING_SPEC)
        parser = SpecASTParser()
        ast = parser.parse_string(reconciled_md)

        req_names = [r.name for r in ast.requirements]
        self.assertIn("Token Revocation", req_names)
        revocation_req = next(r for r in ast.requirements if r.name == "Token Revocation")
        self.assertEqual(revocation_req.scenarios[0].tag, "AUTH-03")

    def test_removed_requirement_is_excised(self):
        reconciled_md = self.reconciler.reconcile_strings(SAMPLE_DELTA_SPEC, SAMPLE_LIVING_SPEC)
        parser = SpecASTParser()
        ast = parser.parse_string(reconciled_md)

        req_names = [r.name for r in ast.requirements]
        # Legacy Session Auth was in REMOVED Requirements, so it must NOT be in living spec!
        self.assertNotIn("Legacy Session Auth", req_names)

    def test_idempotency_byte_identical(self):
        """
        Re-reconciling the delta onto an already reconciled living spec must yield
        a byte-identical output with zero duplicated sections or orphaned headers.
        """
        pass1_md = self.reconciler.reconcile_strings(SAMPLE_DELTA_SPEC, SAMPLE_LIVING_SPEC)
        pass2_md = self.reconciler.reconcile_strings(SAMPLE_DELTA_SPEC, pass1_md)

        self.assertEqual(pass1_md, pass2_md)
        self.assertEqual(pass1_md.count("## Requirements"), 1)
        self.assertEqual(pass1_md.count("### Requirement: Token Refresh"), 1)
        self.assertEqual(pass1_md.count("### Requirement: Token Revocation"), 1)

    def test_greenfield_target_creation(self):
        """
        When target living spec does not exist, reconciler creates it from ADDED requirements.
        """
        reconciled_md = self.reconciler.reconcile_strings(SAMPLE_DELTA_SPEC, "")
        parser = SpecASTParser()
        ast = parser.parse_string(reconciled_md)

        self.assertEqual(ast.spec_type, "living")
        self.assertEqual(ast.headers.get("Domain"), "auth")
        self.assertTrue(any(r.name == "Token Revocation" for r in ast.requirements))

    def test_greenfield_reconciliation_with_living_requirements(self):
        """
        When target living spec does not exist and input spec uses ## Requirements,
        reconciler synthesizes living spec with all requirements and scenarios.
        """
        spec_content = """# Spec: Storage Service
Domain: storage
Status: ready-for-agent

## Requirements
### Requirement: Blob Storage
Guarantees object upload and download.
#### Scenario: [BLOB-01] Upload Object
- GIVEN valid binary payload
- WHEN upload endpoint invoked
- THEN object stored with status 201
"""
        reconciled_md = self.reconciler.reconcile_strings(spec_content, "")
        parser = SpecASTParser()
        ast = parser.parse_string(reconciled_md)

        self.assertEqual(ast.spec_type, "living")
        self.assertEqual(ast.headers.get("Domain"), "storage")
        self.assertEqual(len(ast.requirements), 1)
        self.assertEqual(ast.requirements[0].name, "Blob Storage")
        self.assertEqual(len(ast.requirements[0].scenarios), 1)
        self.assertEqual(ast.requirements[0].scenarios[0].tag, "BLOB-01")

    def test_reconcile_living_requirements_idempotency(self):
        """
        Reconciling a spec containing ## Requirements repeatedly onto living spec
        must be 100% idempotent and produce byte-identical output with zero duplication.
        """
        spec_content = """# Spec: Storage Service
Domain: storage
Status: ready-for-agent

## Requirements
### Requirement: Blob Storage
Guarantees object upload and download.
#### Scenario: [BLOB-01] Upload Object
- GIVEN valid binary payload
- WHEN upload endpoint invoked
- THEN object stored with status 201
"""
        pass1 = self.reconciler.reconcile_strings(spec_content, "")
        pass2 = self.reconciler.reconcile_strings(spec_content, pass1)
        pass3 = self.reconciler.reconcile_strings(pass1, pass2)

        self.assertEqual(pass1, pass2)
        self.assertEqual(pass2, pass3)
        self.assertEqual(pass2.count("### Requirement: Blob Storage"), 1)
        self.assertEqual(pass2.count("#### Scenario: [BLOB-01]"), 1)

    def test_reconcile_files_with_directory(self):
        """Verifies reconcile_files accepts directory paths containing spec.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            src_dir = Path(tmpdir) / "src_feat"
            src_dir.mkdir()
            (src_dir / "spec.md").write_text(SAMPLE_DELTA_SPEC, encoding="utf-8")
            tgt_dir = Path(tmpdir) / "tgt_feat"
            tgt_dir.mkdir()
            (tgt_dir / "spec.md").write_text(SAMPLE_LIVING_SPEC, encoding="utf-8")

            reconciled = self.reconciler.reconcile_files(src_dir, tgt_dir, dry_run=True)
            self.assertIn("# Spec: Authentication System", reconciled)
            self.assertIn("Token Revocation", reconciled)


class TestSpecCoverageChecker(unittest.TestCase):
    """Verifies mapping between Delta Specification and implementation issue files."""

    def setUp(self):
        self.checker = SpecCoverageChecker()

    def test_coverage_with_living_spec_requirements(self):
        """
        Verifies that check_coverage handles specifications defined under ## Requirements.
        """
        living_spec = """# Spec: Storage Service
Domain: storage
Status: ready-for-agent

## Requirements
### Requirement: Blob Storage
Guarantees object upload and download.
#### Scenario: [BLOB-01] Upload Object
- GIVEN valid binary payload
- WHEN upload endpoint invoked
- THEN object stored with status 201
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            issues_dir = Path(tmpdir)
            issue1 = issues_dir / "01-blob-storage.md"
            issue1.write_text("""# 01: Blob Storage
Requirement: Blob Storage
Scenario: [BLOB-01] Upload Object
""", encoding="utf-8")

            report = self.checker.check_coverage_string(living_spec, issues_dir)
            self.assertTrue(report["covered"])
            self.assertEqual(report["coverage_percent"], 100.0)
            self.assertEqual(report["total_requirements"], 1)
            self.assertEqual(report["total_scenarios"], 1)
            self.assertEqual(report["uncovered_requirements"], [])
            self.assertEqual(report["uncovered_scenarios"], [])

    def test_coverage_fully_mapped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            issues_dir = Path(tmpdir)
            issue1 = issues_dir / "01-token-revocation.md"
            issue1.write_text("""# 01: Token Revocation
Covers Requirement: Token Revocation
Implements Scenario: [AUTH-03] Replay Attack Detected
""", encoding="utf-8")

            issue2 = issues_dir / "02-token-rotation.md"
            issue2.write_text("""# 02: Token Rotation
Updates Requirement: Token Refresh
Scenario: [AUTH-01] Successful Token Refresh
Pruning Requirement: Legacy Session Auth
""", encoding="utf-8")

            report = self.checker.check_coverage_string(SAMPLE_DELTA_SPEC, issues_dir)
            self.assertTrue(report["covered"])
            self.assertEqual(report["coverage_percent"], 100.0)
            self.assertEqual(report["uncovered_requirements"], [])
            self.assertEqual(report["uncovered_scenarios"], [])

    def test_coverage_unmapped_detected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            issues_dir = Path(tmpdir)
            issue1 = issues_dir / "01-only-one-ticket.md"
            issue1.write_text("""# 01: Only One
Covers Requirement: Token Revocation
Scenario: [AUTH-03] Replay Attack Detected
""", encoding="utf-8")

            report = self.checker.check_coverage_string(SAMPLE_DELTA_SPEC, issues_dir)
            self.assertFalse(report["covered"])
            self.assertLess(report["coverage_percent"], 100.0)
            self.assertIn("Token Refresh", report["uncovered_requirements"])
            self.assertIn("AUTH-01", report["uncovered_scenarios"])

    def test_check_coverage_file_with_directory_paths(self):
        """
        Verifies that check_coverage_file accepts directory paths and resolves spec.md and issues/.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / "my-feature"
            feat_dir.mkdir()
            (feat_dir / "spec.md").write_text(SAMPLE_DELTA_SPEC, encoding="utf-8")
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir()
            (issues_dir / "01.md").write_text("# 01\nRequirement: Token Revocation\nScenario: [AUTH-03]\n", encoding="utf-8")
            (issues_dir / "02.md").write_text("# 02\nRequirement: Token Refresh\nScenario: [AUTH-01]\nRequirement: Legacy Session Auth\n", encoding="utf-8")

            report = self.checker.check_coverage_file(feat_dir, issues_dir)
            self.assertTrue(report["covered"])
            self.assertEqual(report["coverage_percent"], 100.0)

    def test_check_coverage_delta_spec_filters_baseline_living_scenarios(self):
        """
        [RETRO-C3] Verifies that check_coverage on a delta spec filters out unchanged baseline scenarios
        present in the target living specification, requiring ticket coverage only for delta scenarios.
        """
        living_spec_content = """# Spec: Core Payment Service
Domain: payment
Status: ready-for-agent

## Requirements
### Requirement: Payment Processing
Process cards and record ledger entries.
#### Scenario: [PAY-01] Process Credit Card Charge
- GIVEN a valid credit card
- WHEN payment is charged
- THEN return 200 OK
#### Scenario: [PAY-02] Reject Expired Card
- GIVEN an expired credit card
- WHEN payment is charged
- THEN return 400 Bad Request
"""
        delta_spec_content = """# Spec Delta: Payment 3D Secure Verification
Target Domain: payment
Target Spec: docs/specs/payment/spec.md
Status: ready-for-agent

## Context & Motivation
Add 3DS verification.

## MODIFIED Requirements
### Requirement: Payment Processing
Process cards with optional 3DS challenge.
#### Scenario: [PAY-01] Process Credit Card Charge
- GIVEN a valid credit card
- WHEN payment is charged
- THEN return 200 OK
#### Scenario: [PAY-02] Reject Expired Card
- GIVEN an expired credit card
- WHEN payment is charged
- THEN return 400 Bad Request
#### Scenario: [PAY-03] Challenge 3DS Card
- GIVEN a 3DS-enrolled card
- WHEN payment is charged
- THEN trigger challenge redirect
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            living_file = Path(tmpdir) / "living-spec.md"
            living_file.write_text(living_spec_content, encoding="utf-8")

            issues_dir = Path(tmpdir) / "issues"
            issues_dir.mkdir()
            # Only ticket covering the new delta scenario PAY-03
            (issues_dir / "01.md").write_text("# 01\nRequirement: Payment Processing\nScenario: [PAY-03]\n", encoding="utf-8")

            report = self.checker.check_coverage_string(
                delta_spec_content,
                issues_dir,
                target_spec=living_file,
            )
            # Must achieve 100% coverage because PAY-01 and PAY-02 are baseline scenarios
            self.assertTrue(report["covered"])
            self.assertEqual(report["coverage_percent"], 100.0)
            self.assertEqual(report["total_scenarios"], 1)
            self.assertEqual(report["covered_scenarios"], ["PAY-03"])
            self.assertEqual(report["uncovered_scenarios"], [])


class TestWorkflowDAGChecker(unittest.TestCase):
    """Verifies declarative workflow schema DAG validation and prerequisite phase gates."""

    def setUp(self):
        self.checker = WorkflowDAGChecker()
        self.schema_path = REPO_ROOT / "schemas" / "workflow-schema.json"

    def test_schema_file_exists_and_is_valid_json(self):
        self.assertTrue(self.schema_path.exists(), f"Missing {self.schema_path}")
        data = json.loads(self.schema_path.read_text(encoding="utf-8"))
        self.assertIn("phases", data)
        self.assertIn("spec", data["phases"])
        self.assertIn("tickets", data["phases"])
        self.assertIn("implementation", data["phases"])

    def test_check_dag_valid_prerequisites(self):
        result = self.checker.check_dag(self.schema_path, "tickets", workspace_root=REPO_ROOT)
        self.assertTrue(result["valid"])
        self.assertIn("spec", result["prerequisites"])

    def test_check_dag_unknown_phase(self):
        result = self.checker.check_dag(self.schema_path, "non-existent-phase", workspace_root=REPO_ROOT)
        self.assertFalse(result["valid"])
        self.assertTrue(any("unknown" in err.lower() for err in result["errors"]))

    def test_check_dag_cycle_detection(self):
        cyclic_schema = {
            "phases": {
                "a": {"prerequisites": ["b"], "required_artifacts": []},
                "b": {"prerequisites": ["a"], "required_artifacts": []},
            }
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(cyclic_schema, f)
            temp_path = Path(f.name)

        try:
            result = self.checker.check_dag(temp_path, "a", workspace_root=REPO_ROOT)
            self.assertFalse(result["valid"])
            self.assertTrue(any("cycle" in err.lower() for err in result["errors"]))
        finally:
            if temp_path.exists():
                temp_path.unlink()


class TestCLIRunner(unittest.TestCase):
    """Verifies scripts/verify-spec.sh execution, permissions, shebang, and proxying."""

    def setUp(self):
        self.script_path = REPO_ROOT / "scripts" / "verify-spec.sh"

    def test_script_permissions_and_shebang(self):
        self.assertTrue(self.script_path.exists(), f"Missing {self.script_path}")
        mode = self.script_path.stat().st_mode
        self.assertTrue(mode & stat.S_IXUSR, "verify-spec.sh is not executable")
        self.assertEqual(mode & 0o777, 0o755, f"verify-spec.sh must be 0755, got {oct(mode & 0o777)}")

        content = self.script_path.read_text(encoding="utf-8")
        first_line = content.splitlines()[0]
        self.assertEqual(first_line, "#!/usr/bin/env bash")

    def test_cli_validate_invocation(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(SAMPLE_DELTA_SPEC)
            temp_path = Path(f.name)

        try:
            proc = subprocess.run(
                [str(self.script_path), "--validate", str(temp_path), "--json"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["valid"])
            self.assertEqual(payload["stats"]["domain"], "auth")
        finally:
            if temp_path.exists():
                temp_path.unlink()

    def test_cli_reconcile_dry_run(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as delta_f, \
             tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as living_f:
            delta_f.write(SAMPLE_DELTA_SPEC)
            delta_f.flush()
            living_f.write(SAMPLE_LIVING_SPEC)
            living_f.flush()

            proc = subprocess.run(
                [
                    str(self.script_path),
                    "--reconcile", str(delta_f.name),
                    "--target", str(living_f.name),
                    "--dry-run",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
            self.assertIn("Token Revocation", proc.stdout)
            self.assertIn("AUTH-04", proc.stdout)  # Preserved preexisting scenario

            # Ensure dry run did NOT modify living_f on disk
            current_living = Path(living_f.name).read_text(encoding="utf-8")
            self.assertEqual(current_living, SAMPLE_LIVING_SPEC)

            Path(delta_f.name).unlink(missing_ok=True)
            Path(living_f.name).unlink(missing_ok=True)

    def test_cli_check_coverage_invocation(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as delta_f, \
             tempfile.TemporaryDirectory() as issues_dir:
            delta_f.write(SAMPLE_DELTA_SPEC)
            delta_f.flush()

            issue1 = Path(issues_dir) / "01-ticket.md"
            issue1.write_text("""# Ticket 01
Requirement: Token Revocation
Scenario: [AUTH-03] Replay Attack Detected
Requirement: Token Refresh
Scenario: [AUTH-01] Successful Token Refresh
Requirement: Legacy Session Auth
""", encoding="utf-8")

            proc = subprocess.run(
                [
                    str(self.script_path),
                    "--check-coverage", str(delta_f.name), issues_dir,
                    "--json",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["covered"])
            self.assertEqual(payload["coverage_percent"], 100.0)

            Path(delta_f.name).unlink(missing_ok=True)

    def test_cli_check_coverage_auto_discovery(self):
        """Verifies CLI --check-coverage auto-discovers spec and issues in .scratch directory."""
        proc = subprocess.run(
            [
                str(self.script_path),
                "--check-coverage",
                "--json",
            ],
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["covered"])
        self.assertIn("auto_discovered", payload)
        self.assertTrue(payload["auto_discovered"]["delta_file"].endswith("spec.md"))

    def test_cli_check_coverage_with_feature_directory_arg(self):
        """Verifies CLI --check-coverage accepts a feature directory path containing spec.md and issues/."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / "my-feature"
            feat_dir.mkdir()
            (feat_dir / "spec.md").write_text(SAMPLE_DELTA_SPEC, encoding="utf-8")
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir()
            (issues_dir / "01.md").write_text("# 01\nRequirement: Token Revocation\nScenario: [AUTH-03]\n", encoding="utf-8")
            (issues_dir / "02.md").write_text("# 02\nRequirement: Token Refresh\nScenario: [AUTH-01]\nRequirement: Legacy Session Auth\n", encoding="utf-8")

            proc = subprocess.run(
                [
                    str(self.script_path),
                    "--check-coverage",
                    str(feat_dir),
                    "--json",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["covered"])
            self.assertEqual(payload["coverage_percent"], 100.0)

    def test_cli_check_dag_invocation(self):
        schema_path = REPO_ROOT / "schemas" / "workflow-schema.json"
        proc = subprocess.run(
            [
                str(self.script_path),
                "--check-dag", str(schema_path), "implementation",
                "--json",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["valid"])
        self.assertTrue(payload["satisfied"])
        self.assertIn("spec", payload["prerequisites"])
        self.assertIn("tickets", payload["prerequisites"])

    def test_tier_3_templates_exist_and_validate(self):
        delta_template = REPO_ROOT / "skills" / "to-spec" / "resources" / "delta-spec-template.md"
        living_template = REPO_ROOT / "skills" / "to-spec" / "resources" / "living-spec-template.md"
        self.assertTrue(delta_template.is_file(), f"Missing {delta_template}")
        self.assertTrue(living_template.is_file(), f"Missing {living_template}")

        delta_content = delta_template.read_text(encoding="utf-8")
        living_content = living_template.read_text(encoding="utf-8")

        # Extract markdown blocks and test validity with SpecValidator
        validator = SpecValidator()
        delta_blocks = re.findall(r"```markdown\s*\n(.*?)\n```", delta_content, re.DOTALL)
        self.assertTrue(len(delta_blocks) > 0, "No markdown block found in delta-spec-template.md")
        # Replace sample placeholders with concrete values
        concrete_delta = delta_blocks[0].replace("{Feature Title}", "Sample Feature")
        concrete_delta = concrete_delta.replace("{domain-slug}", "sample_domain")
        concrete_delta = concrete_delta.replace("{module}", "sample_module")
        res = validator.validate_string(concrete_delta, strict=False)
        self.assertTrue(res["valid"], f"Validation failed for delta-spec-template: {res.get('errors')}")

        living_blocks = re.findall(r"```markdown\s*\n(.*?)\n```", living_content, re.DOTALL)
        self.assertTrue(len(living_blocks) > 0, "No markdown block found in living-spec-template.md")
        concrete_living = living_blocks[0].replace("{Domain or System Name}", "Sample Domain")
        concrete_living = concrete_living.replace("{domain-slug}", "sample_domain")
        concrete_living = concrete_living.replace("{module}", "sample_module")
        res_living = validator.validate_string(concrete_living, strict=False)
        self.assertTrue(res_living["valid"], f"Validation failed for living-spec-template: {res_living.get('errors')}")

    def test_skills_to_spec_dual_mode_documentation(self):
        skill_md = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        content = skill_md.read_text(encoding="utf-8")
        self.assertIn("Greenfield", content)
        self.assertIn("Brownfield Delta", content)
        self.assertIn("delta-spec-template.md", content)
        self.assertIn("living-spec-template.md", content)
        self.assertIn("verify-spec.sh", content)

    def test_architectural_principles_tier_3_rules(self):
        rule_md = REPO_ROOT / "rules" / "architectural-principles.md"
        content = rule_md.read_text(encoding="utf-8")
        self.assertIn("The 3-Tier Knowledge Hierarchy (Glossary, ADR, Living Specs)", content)
        self.assertIn("docs/specs/<domain>/spec.md", content)
        self.assertIn("permanent behavioral contracts", content.lower())
        self.assertIn("Delta Specification", content)

    def test_domain_docs_3_tier_hierarchy(self):
        domain_md = REPO_ROOT / "docs" / "agents" / "domain.md"
        content = domain_md.read_text(encoding="utf-8")
        self.assertIn("GLOSSARY.md", content)
        self.assertIn("docs/adr/", content)
        self.assertIn("docs/specs/", content)
        self.assertIn("Tier 3", content)

    # --- Track 12 Ticket 03: Downstream Flow Harmonization & Guardrails ---

    def test_to_tickets_delta_slicing_rule(self):
        """Verifies skills/to-tickets/SKILL.md defines the Delta Slicing Rule and Ticket 01 [PRUNE]."""
        to_tickets_md = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        content = to_tickets_md.read_text(encoding="utf-8")
        self.assertIn("Delta Slicing Rule", content)
        self.assertIn("## REMOVED Requirements", content)
        self.assertIn("Ticket 01 `[PRUNE]`", content)
        self.assertTrue(
            "subtract-before-add" in content.lower(),
            "skills/to-tickets/SKILL.md must reinforce the Subtract-Before-Add invariant",
        )

    def test_implement_scenario_binding(self):
        """Verifies skills/implement/SKILL.md instructs binding Given/When/Then scenarios to Red-phase tests."""
        implement_md = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        content = implement_md.read_text(encoding="utf-8")
        self.assertIn("Given/When/Then Scenario Binding", content)
        self.assertIn("GIVEN", content)
        self.assertIn("WHEN", content)
        self.assertIn("THEN", content)
        self.assertTrue(
            "Anti-Invention Invariant" in content or "anti-invention" in content.lower(),
            "skills/implement/SKILL.md must include Anti-Invention Invariant for scenario tests",
        )

    def test_code_reviewer_agent_tripartite_audit(self):
        """Verifies agents/code-reviewer.md defines the tripartite Axis B Spec Conformance checklist."""
        reviewer_md = REPO_ROOT / "agents" / "code-reviewer.md"
        content = reviewer_md.read_text(encoding="utf-8")
        self.assertIn("Tripartite", content)
        self.assertIn("ADDED Requirements Audit", content)
        self.assertIn("MODIFIED Behaviors Audit", content)
        self.assertIn("REMOVED Requirements Audit", content)

    def test_code_review_skill_tripartite_audit(self):
        """Verifies skills/code-review/SKILL.md mandates the tripartite Spec Conformance audit."""
        skill_md = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        content = skill_md.read_text(encoding="utf-8")
        self.assertIn("Tripartite Spec Audit", content)
        self.assertTrue(
            "ADDED" in content and "MODIFIED" in content and "REMOVED" in content,
            "skills/code-review/SKILL.md must cover ADDED, MODIFIED, and REMOVED spec audit checks",
        )

    def test_pr_skill_pre_pr_reconciliation_and_delta(self):
        """Verifies skills/pr/SKILL.md reconciles living specs, stages them in git, and injects delta summary."""
        pr_md = REPO_ROOT / "skills" / "pr" / "SKILL.md"
        content = pr_md.read_text(encoding="utf-8")
        self.assertIn("verify-spec.sh --reconcile", content)
        self.assertIn("docs/specs/<domain>/spec.md", content)
        self.assertIn("## Specification Delta", content)
        self.assertIn("Pre-PR Living Spec Reconciliation", content)

    def test_guardrails_section_8_anti_scenario_loss(self):
        """Verifies rules/gemini-behavior-guardrails.md has Section 8 Anti-Scenario-Loss Invariant."""
        guardrails_md = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        content = guardrails_md.read_text(encoding="utf-8")
        self.assertRegex(
            content,
            r"(?m)^##\s+8\.\s+Anti-Scenario-Loss Invariant",
            "rules/gemini-behavior-guardrails.md must include Section 8 'Anti-Scenario-Loss Invariant'",
        )
        self.assertIn("Scenario Omission Trap", content)
        self.assertIn("Additive Scenario Discipline", content)
        self.assertIn("## MODIFIED Requirements", content)
        self.assertIn("verify-spec.sh --reconcile", content)

    def test_agents_rule_master_composer_summaries(self):
        """Verifies rules/AGENTS.md summarizes 3-Tier Knowledge Hierarchy and Anti-Scenario-Loss Invariant."""
        agents_md = REPO_ROOT / "rules" / "AGENTS.md"
        content = agents_md.read_text(encoding="utf-8")
        self.assertIn("Anti-Scenario-Loss Invariant", content)
        self.assertTrue(
            "3-tier knowledge hierarchy" in content.lower() or "3-Tier Knowledge Hierarchy" in content,
            "rules/AGENTS.md must summarize 3-Tier Knowledge Hierarchy",
        )

    # --- Track 12 Ticket 04: Mechanical Integrity Validator & Evals ---

    def test_validate_spec_engine_and_schemas_real_repo(self):
        """Verifies validate_spec_engine_and_schemas passes with 0 errors on real repository."""
        validator = ManifestValidator()
        count, errors = validator.validate_spec_engine_and_schemas(REPO_ROOT)
        self.assertGreaterEqual(count, 5, "Must scan at least 5 spec engine components")
        self.assertEqual(errors, [], f"Expected 0 errors on real repo, got: {errors}")

    def test_validate_spec_engine_and_schemas_missing_workflow_schema(self):
        """Verifies failure when schemas/workflow-schema.json is missing."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            count, errors = validator.validate_spec_engine_and_schemas(tmp_root)
            self.assertTrue(
                any(e.category == "SPEC_SCHEMA_VIOLATION" and "workflow-schema.json" in e.message for e in errors),
                "Must report SPEC_SCHEMA_VIOLATION when workflow-schema.json is missing",
            )

    def test_validate_spec_engine_and_schemas_missing_required_phase(self):
        """Verifies failure when workflow-schema.json is missing a required lifecycle phase."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            schemas_dir = tmp_root / "schemas"
            schemas_dir.mkdir(parents=True)
            schema_file = schemas_dir / "workflow-schema.json"
            schema_file.write_text(json.dumps({
                "$schema": "http://json-schema.org/draft-07/schema#",
                "title": "Test Schema",
                "phases": {
                    "inception": {"description": "desc", "prerequisites": [], "required_artifacts": []}
                }
            }), encoding="utf-8")
            count, errors = validator.validate_spec_engine_and_schemas(tmp_root)
            self.assertTrue(
                any(e.category == "SPEC_SCHEMA_VIOLATION" and "missing required phase" in e.message for e in errors),
                "Must report SPEC_SCHEMA_VIOLATION when a required phase is missing",
            )

    def test_validate_spec_engine_and_schemas_script_permissions(self):
        """Verifies failure when scripts/verify-spec.sh is not executable."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            scripts_dir = tmp_root / "scripts"
            scripts_dir.mkdir(parents=True)
            script_file = scripts_dir / "verify-spec.sh"
            script_file.write_text("#!/usr/bin/env bash\nset -euo pipefail\npython3 verify_spec.py\n", encoding="utf-8")
            script_file.chmod(0o644)
            count, errors = validator.validate_spec_engine_and_schemas(tmp_root)
            self.assertTrue(
                any(e.category == "SPEC_SCRIPT_VIOLATION" and "not marked executable" in e.message for e in errors),
                "Must report SPEC_SCRIPT_VIOLATION when scripts/verify-spec.sh is not executable",
            )

    def test_validate_spec_engine_and_schemas_template_validation(self):
        """Verifies failure when a required specification template is missing or empty."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            tmpl_dir = tmp_root / "skills" / "to-spec" / "resources"
            tmpl_dir.mkdir(parents=True)
            empty_tmpl = tmpl_dir / "delta-spec-template.md"
            empty_tmpl.write_text("   \n", encoding="utf-8")
            count, errors = validator.validate_spec_engine_and_schemas(tmp_root)
            self.assertTrue(
                any(e.category == "SPEC_TEMPLATE_VIOLATION" for e in errors),
                "Must report SPEC_TEMPLATE_VIOLATION when a template is empty",
            )

    def test_validate_track_12_invariants_real_repo(self):
        """Verifies validate_track_12_invariants passes with 0 errors on real repository."""
        validator = ManifestValidator()
        count, errors = validator.validate_track_12_invariants(REPO_ROOT)
        self.assertEqual(count, 5, "Must validate 5 Track 12 invariants")
        self.assertEqual(errors, [], f"Expected 0 errors on real repo, got: {errors}")

    def test_validate_track_12_invariants_missing_section_8(self):
        """Verifies failure when rules/gemini-behavior-guardrails.md lacks Section 8."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir(parents=True)
            guardrails_file = rules_dir / "gemini-behavior-guardrails.md"
            guardrails_file.write_text("# Guardrails\n## 1. Anti-Truncation\n", encoding="utf-8")
            count, errors = validator.validate_track_12_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "TRACK12_ANTI_SCENARIO_LOSS_VIOLATION" for e in errors),
                "Must report TRACK12_ANTI_SCENARIO_LOSS_VIOLATION when Section 8 is missing",
            )

    def test_validate_track_12_invariants_missing_tier_3(self):
        """Verifies failure when rules/architectural-principles.md lacks Tier 3 Living Specs."""
        validator = ManifestValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            rules_dir = tmp_root / "rules"
            rules_dir.mkdir(parents=True)
            principles_file = rules_dir / "architectural-principles.md"
            principles_file.write_text("# Principles\n## Deep Modules\n", encoding="utf-8")
            count, errors = validator.validate_track_12_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "TRACK12_TIER3_RULES_VIOLATION" for e in errors),
                "Must report TRACK12_TIER3_RULES_VIOLATION when Tier 3 Living Specs is missing",
            )

    def test_spec_validator_rejects_greenfield_when_living_spec_exists(self):
        """[ROUT-01] Verifies that attempting greenfield spec outside docs/specs/<domain>/ when living spec exists is rejected."""
        validator = SpecValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            living_dir = tmp_root / "docs" / "specs" / "test_domain"
            living_dir.mkdir(parents=True)
            living_file = living_dir / "spec.md"
            living_file.write_text(
                "# Spec: Test Domain\n\nDomain: test_domain\nStatus: ready-for-agent\n\n## Requirements\n\n### Requirement: Base\nDesc.\n\n#### Scenario: [B-01] Base\n- GIVEN x\n- WHEN y\n- THEN z\n",
                encoding="utf-8",
            )

            scratch_dir = tmp_root / ".scratch" / "feature"
            scratch_dir.mkdir(parents=True)
            scratch_file = scratch_dir / "spec.md"
            scratch_file.write_text(
                "# Spec: Feature\n\nDomain: test_domain\nStatus: ready-for-agent\n\n## Requirements\n\n### Requirement: Feat\nDesc.\n\n#### Scenario: [F-01] Feat\n- GIVEN x\n- WHEN y\n- THEN z\n",
                encoding="utf-8",
            )

            res = validator.validate_file(scratch_file, strict=True, workspace_root=tmp_root)
            self.assertFalse(res["valid"])
            self.assertTrue(
                any("Living specification for domain 'test_domain' already exists" in err for err in res["errors"]),
                f"Expected living spec existence error, got: {res['errors']}",
            )

    def test_spec_validator_accepts_delta_when_living_spec_exists(self):
        """[ROUT-01] Verifies that Delta Specification format is accepted when living spec exists."""
        validator = SpecValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            living_dir = tmp_root / "docs" / "specs" / "test_domain"
            living_dir.mkdir(parents=True)
            living_file = living_dir / "spec.md"
            living_file.write_text(
                "# Spec: Test Domain\n\nDomain: test_domain\nStatus: ready-for-agent\n\n## Requirements\n\n### Requirement: Base\nDesc.\n\n#### Scenario: [B-01] Base\n- GIVEN x\n- WHEN y\n- THEN z\n",
                encoding="utf-8",
            )

            scratch_dir = tmp_root / ".scratch" / "feature"
            scratch_dir.mkdir(parents=True)
            scratch_file = scratch_dir / "spec.md"
            scratch_file.write_text(
                "# Spec Delta: Feature Delta\n\nTarget Domain: test_domain\nTarget Spec: docs/specs/test_domain/spec.md\nStatus: ready-for-agent\n\n## Context & Motivation\nContext.\n\n## ADDED Requirements\n\n### Requirement: Feat\nDesc.\n\n#### Scenario: [F-01] Feat\n- GIVEN x\n- WHEN y\n- THEN z\n",
                encoding="utf-8",
            )

            res = validator.validate_file(scratch_file, strict=True, workspace_root=tmp_root)
            self.assertTrue(res["valid"], f"Expected delta spec to pass validation, got errors: {res.get('errors')}")

    def test_spec_validator_accepts_living_spec_file_itself(self):
        """[ROUT-01] Verifies that validating the living spec file itself passes without false rejection."""
        validator = SpecValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            living_dir = tmp_root / "docs" / "specs" / "test_domain"
            living_dir.mkdir(parents=True)
            living_file = living_dir / "spec.md"
            living_file.write_text(
                "# Spec: Test Domain\n\nDomain: test_domain\nStatus: ready-for-agent\n\n## Requirements\n\n### Requirement: Base\nDesc.\n\n#### Scenario: [B-01] Base\n- GIVEN x\n- WHEN y\n- THEN z\n",
                encoding="utf-8",
            )

            res = validator.validate_file(living_file, strict=True, workspace_root=tmp_root)
            self.assertTrue(res["valid"], f"Expected living spec file to pass, got errors: {res.get('errors')}")


if __name__ == "__main__":
    unittest.main()
