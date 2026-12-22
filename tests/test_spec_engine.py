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

# Add project root to sys.path so scripts.agy_matt modules can be imported directly
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.agy_matt.spec import (
    DriftFinding,
    SpecASTParser,
    SpecBaselineDiffChecker,
    SpecDriftChecker,
    SpecDriftReport,
    SpecPreflightError,
    SpecValidator,
    SpecReconciler,
    SpecCoverageChecker,
    Requirement,
    Scenario,
    SpecAST,
    _extract_custom_domain_paths,
    _is_inception_doc,
    _mask_markdown_exemptions,
    parse_spec_cli_args,
    run_spec_preflight,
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

    def setUp(self) -> None:
        self.parser = SpecASTParser()

    def test_parse_delta_spec(self) -> None:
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

    def test_parse_living_spec(self) -> None:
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

    def test_parse_scenario_without_tag(self) -> None:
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

    def setUp(self) -> None:
        self.validator = SpecValidator()

    def test_validate_valid_delta_spec(self) -> None:
        result = self.validator.validate_string(SAMPLE_DELTA_SPEC)
        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["stats"]["domain"], "auth")
        self.assertEqual(result["stats"]["added_requirements"], 1)
        self.assertEqual(result["stats"]["modified_requirements"], 1)
        self.assertEqual(result["stats"]["removed_requirements"], 1)
        self.assertEqual(result["stats"]["total_scenarios"], 2)

    def test_validate_valid_living_spec(self) -> None:
        result = self.validator.validate_string(SAMPLE_LIVING_SPEC)
        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["stats"]["domain"], "auth")
        self.assertEqual(result["stats"]["requirements"], 2)
        self.assertEqual(result["stats"]["total_scenarios"], 4)

    def test_validate_missing_title(self) -> None:
        bad_spec = """Target Domain: auth\n\n## ADDED Requirements\n### Requirement: Foo\n#### Scenario: Bar\n- GIVEN x\n- WHEN y\n- THEN z\n"""
        result = self.validator.validate_string(bad_spec)
        self.assertFalse(result["valid"])
        self.assertTrue(any("title" in err.lower() for err in result["errors"]))

    def test_validate_missing_domain(self) -> None:
        bad_spec = """# Spec Delta: Auth\n\n## ADDED Requirements\n### Requirement: Foo\n#### Scenario: Bar\n- GIVEN x\n- WHEN y\n- THEN z\n"""
        result = self.validator.validate_string(bad_spec)
        self.assertFalse(result["valid"])
        self.assertTrue(any("domain" in err.lower() for err in result["errors"]))

    def test_validate_incomplete_scenario_missing_then(self) -> None:
        bad_spec = """# Spec: Auth\nDomain: auth\n\n## Requirements\n### Requirement: Foo\n#### Scenario: Bar\n- GIVEN x\n- WHEN y\n"""
        result = self.validator.validate_string(bad_spec)
        self.assertFalse(result["valid"])
        self.assertTrue(any("THEN" in err for err in result["errors"]))

    def test_validate_strict_mode_untagged_scenario(self) -> None:
        spec = """# Spec: Auth\nDomain: auth\n\n## Requirements\n### Requirement: Foo\nThe module MUST work.\n#### Scenario: Untagged Scenario\n- GIVEN x\n- WHEN y\n- THEN z\n"""
        result_lenient = self.validator.validate_string(spec, strict=False)
        self.assertTrue(result_lenient["valid"])

        result_strict = self.validator.validate_string(spec, strict=True)
        self.assertFalse(result_strict["valid"])
        self.assertTrue(any("tag" in err.lower() for err in result_strict["errors"]))

    def test_validate_strict_mode_step_ordering(self) -> None:
        spec = """# Spec: Auth\nDomain: auth\n\n## Requirements\n### Requirement: Foo\nThe module MUST work.\n#### Scenario: [AUTH-01] Out of Order\n- WHEN y\n- GIVEN x\n- THEN z\n"""
        result_strict = self.validator.validate_string(spec, strict=True)
        self.assertFalse(result_strict["valid"])
        self.assertTrue(any("ordering" in err.lower() or "order" in err.lower() for err in result_strict["errors"]))

    def test_validate_file_with_directory(self) -> None:
        """Verifies validate_file accepts a directory path containing spec.md."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / "feat"
            feat_dir.mkdir()
            (feat_dir / "spec.md").write_text(SAMPLE_DELTA_SPEC, encoding="utf-8")
            res = self.validator.validate_file(feat_dir)
            self.assertTrue(res["valid"])

    def test_assump_01_acked_assumption_with_scheduled_test_passes_strict(self) -> None:
        """[ASSUMP-01]: Bare [⏳ ACK] paired with scheduled empirical test within 2 non-empty lines passes strict validation."""
        spec_content = (
            "# Spec Delta: OAuth Refresh\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n\n"
            "## ADDED Requirements\n"
            "### Requirement: Token Refresh Window\n"
            "Assume OAuth refresh token grace window is 60s [⏳ ACK]\n"
            "\n"
            "<!-- comment line does not consume non-empty budget -->\n"
            "Scheduled empirical test: tests/test_oauth_refresh.py\n\n"
            "#### Scenario: [AUTH-10] Grace Window\n"
            "- GIVEN an expired access token\n"
            "- WHEN refreshed within 60s\n"
            "- THEN a new access token is issued\n"
        )
        res = self.validator.validate_string(spec_content, strict=True)
        self.assertTrue(res["valid"], msg=res["errors"])
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["warnings"], [])
        self.assertEqual(res["stats"]["unverified_assumptions"], 0)
        self.assertEqual(res["stats"]["acked_assumptions"], 1)

        same_line_spec = (
            "# Spec Delta: OAuth Refresh\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n\n"
            "## ADDED Requirements\n"
            "### Requirement: Token Refresh Window\n"
            "Assume OAuth refresh token grace window is 60s [⏳ ACK] (`pytest tests/test_oauth_refresh.py`)\n\n"
            "#### Scenario: [AUTH-10] Grace Window\n"
            "- GIVEN an expired access token\n"
            "- WHEN refreshed within 60s\n"
            "- THEN a new access token is issued\n"
        )
        res_same = self.validator.validate_string(same_line_spec, strict=True)
        self.assertTrue(res_same["valid"], msg=res_same["errors"])
        self.assertEqual(res_same["stats"]["acked_assumptions"], 1)

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            spec_path = ws / "delta.md"
            spec_path.write_text(spec_content, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts" / "agy-matt"), "spec", "validate", str(spec_path), "--strict", "--json"],
                cwd=str(ws),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["valid"])
            self.assertEqual(payload["stats"]["unverified_assumptions"], 0)
            self.assertEqual(payload["stats"]["acked_assumptions"], 1)

    def test_err_assump_01_unverified_and_unscheduled_ack_fail_strict_warn_lenient(self) -> None:
        """[ERR-ASSUMP-01]: Bare [⚠️ UNVERIFIED] and unscheduled [⏳ ACK] fail --strict with 1-indexed lines and warn when strict=False."""
        unverified_spec = (
            "# Spec Delta: OAuth Refresh\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n\n"
            "## ADDED Requirements\n"
            "### Requirement: Token Refresh Window\n"
            "Assume upstream endpoint supports PKCE downgrade [⚠️ UNVERIFIED].\n\n"
            "#### Scenario: [AUTH-11] PKCE\n"
            "- GIVEN an auth code\n"
            "- WHEN exchanged\n"
            "- THEN token is returned\n"
        )
        lenient_u = self.validator.validate_string(unverified_spec, strict=False)
        self.assertTrue(lenient_u["valid"])
        self.assertEqual(lenient_u["stats"]["unverified_assumptions"], 1)
        self.assertEqual(lenient_u["stats"]["acked_assumptions"], 0)
        self.assertTrue(any("8" in w and "empirical" in w.lower() for w in lenient_u["warnings"]), msg=lenient_u["warnings"])

        unscheduled_ack_spec = (
            "# Spec Delta: OAuth Refresh\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n\n"
            "## ADDED Requirements\n"
            "### Requirement: Token Refresh Window\n"
            "Assume retry jitter uses 500ms floor [⏳ ACK].\n"
            "Line one without commitment.\n"
            "Line two without commitment.\n"
            "Scheduled empirical test: tests/test_too_far.py\n\n"
            "#### Scenario: [AUTH-12] Jitter\n"
            "- GIVEN a transient 503\n"
            "- WHEN retried\n"
            "- THEN backoff applies\n"
        )
        lenient_a = self.validator.validate_string(unscheduled_ack_spec, strict=False)
        self.assertTrue(lenient_a["valid"])
        self.assertEqual(lenient_a["stats"]["unverified_assumptions"], 0)
        self.assertEqual(lenient_a["stats"]["acked_assumptions"], 1)
        self.assertTrue(any("8" in w and "test" in w.lower() for w in lenient_a["warnings"]), msg=lenient_a["warnings"])

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            u_path = ws / "unverified.md"
            a_path = ws / "unscheduled.md"
            u_path.write_text(unverified_spec, encoding="utf-8")
            a_path.write_text(unscheduled_ack_spec, encoding="utf-8")

            proc_u = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts" / "agy-matt"), "spec", "validate", str(u_path), "--strict"],
                cwd=str(ws),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_u.returncode, 1, msg=f"STDOUT: {proc_u.stdout}\nSTDERR: {proc_u.stderr}")
            self.assertIn("8", proc_u.stderr)
            self.assertIn("empirical", proc_u.stderr.lower())

            proc_a = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts" / "agy-matt"), "spec", "validate", str(a_path), "--strict", "--json"],
                cwd=str(ws),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_a.returncode, 1, msg=f"STDOUT: {proc_a.stdout}\nSTDERR: {proc_a.stderr}")
            payload_a = json.loads(proc_a.stdout)
            self.assertFalse(payload_a["valid"])
            self.assertTrue(any("8" in err and "test" in err.lower() for err in payload_a["errors"]), msg=payload_a["errors"])

    def test_edge_assump_01_code_spans_fences_and_comments_exempt(self) -> None:
        """[EDGE-ASSUMP-01]: Inline code spans, fenced blocks, and HTML comments citing assumption tags pass strict mode with 0 counts."""
        spec_content = (
            "# Spec Delta: Assumption Docs\n\n"
            "Target Domain: auth\n"
            "Target Spec: docs/specs/auth/spec.md\n\n"
            "## ADDED Requirements\n"
            "### Requirement: Assumption Documentation\n"
            "Document `[⚠️ UNVERIFIED]` and `` `[⏳ ACK]` `` inside inline code spans.\n"
            "```markdown\n"
            "Example bare [⚠️ UNVERIFIED] and [⏳ ACK] in backtick fence.\n"
            "```\n"
            "~~~\n"
            "Example [⚠️ UNVERIFIED] in tilde fence.\n"
            "~~~\n"
            "<!--\n"
            "Multiline comment [⏳ ACK] and [⚠️ UNVERIFIED]\n"
            "-->\n\n"
            "#### Scenario: [AUTH-13] Exempt Docs\n"
            "- GIVEN a spec documenting assumption tags in code spans\n"
            "- WHEN validated strictly\n"
            "- THEN zero false positives occur\n"
        )
        res = self.validator.validate_string(spec_content, strict=True)
        self.assertTrue(res["valid"], msg=res["errors"])
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["warnings"], [])
        self.assertEqual(res["stats"]["unverified_assumptions"], 0)
        self.assertEqual(res["stats"]["acked_assumptions"], 0)


class TestAdditiveScenarioMergingAndReconciler(unittest.TestCase):
    """Verifies Additive Scenario Merging and idempotent reconciliation."""

    def setUp(self) -> None:
        self.reconciler = SpecReconciler()

    def test_scenario_omission_trap_prevention(self) -> None:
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

    def test_added_requirement_is_appended(self) -> None:
        reconciled_md = self.reconciler.reconcile_strings(SAMPLE_DELTA_SPEC, SAMPLE_LIVING_SPEC)
        parser = SpecASTParser()
        ast = parser.parse_string(reconciled_md)

        req_names = [r.name for r in ast.requirements]
        self.assertIn("Token Revocation", req_names)
        revocation_req = next(r for r in ast.requirements if r.name == "Token Revocation")
        self.assertEqual(revocation_req.scenarios[0].tag, "AUTH-03")

    def test_removed_requirement_is_excised(self) -> None:
        reconciled_md = self.reconciler.reconcile_strings(SAMPLE_DELTA_SPEC, SAMPLE_LIVING_SPEC)
        parser = SpecASTParser()
        ast = parser.parse_string(reconciled_md)

        req_names = [r.name for r in ast.requirements]
        # Legacy Session Auth was in REMOVED Requirements, so it must NOT be in living spec!
        self.assertNotIn("Legacy Session Auth", req_names)

    def test_idempotency_byte_identical(self) -> None:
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

    def test_greenfield_target_creation(self) -> None:
        """
        When target living spec does not exist, reconciler creates it from ADDED requirements.
        """
        reconciled_md = self.reconciler.reconcile_strings(SAMPLE_DELTA_SPEC, "")
        parser = SpecASTParser()
        ast = parser.parse_string(reconciled_md)

        self.assertEqual(ast.spec_type, "living")
        self.assertEqual(ast.headers.get("Domain"), "auth")
        self.assertTrue(any(r.name == "Token Revocation" for r in ast.requirements))

    def test_greenfield_reconciliation_with_living_requirements(self) -> None:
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

    def test_reconcile_living_requirements_idempotency(self) -> None:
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

    def test_reconcile_files_with_directory(self) -> None:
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

    def setUp(self) -> None:
        self.checker = SpecCoverageChecker()

    def test_coverage_with_living_spec_requirements(self) -> None:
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

    def test_coverage_fully_mapped(self) -> None:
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

    def test_coverage_unmapped_detected(self) -> None:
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

    def test_check_coverage_file_with_directory_paths(self) -> None:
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

    def test_check_coverage_delta_spec_filters_baseline_living_scenarios(self) -> None:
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


class TestCLIRunner(unittest.TestCase):
    """Verifies scripts/agy-matt spec execution, permissions, shebang, and subcommand parity."""

    def setUp(self) -> None:
        self.script_path = REPO_ROOT / "scripts" / "agy-matt"

    def test_script_permissions_and_shebang(self) -> None:
        self.assertTrue(self.script_path.exists(), f"Missing {self.script_path}")
        mode = self.script_path.stat().st_mode
        self.assertTrue(mode & stat.S_IXUSR, "scripts/agy-matt is not executable")
        self.assertEqual(mode & 0o777, 0o755, f"scripts/agy-matt must be 0755, got {oct(mode & 0o777)}")

        content = self.script_path.read_text(encoding="utf-8")
        first_line = content.splitlines()[0]
        self.assertEqual(first_line, "#!/usr/bin/env python3")

    def test_cli_validate_invocation(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(SAMPLE_DELTA_SPEC)
            temp_path = Path(f.name)

        try:
            proc = subprocess.run(
                [str(self.script_path), "spec", "--validate", str(temp_path), "--json"],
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

    def test_cli_reconcile_dry_run(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as delta_f, \
             tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as living_f:
            delta_f.write(SAMPLE_DELTA_SPEC)
            delta_f.flush()
            living_f.write(SAMPLE_LIVING_SPEC)
            living_f.flush()

            proc = subprocess.run(
                [
                    str(self.script_path),
                    "spec",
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

    def test_cli_check_coverage_invocation(self) -> None:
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
                    "spec",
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

    def test_cli_check_coverage_auto_discovery(self) -> None:
        """Verifies CLI spec --check-coverage auto-discovers spec and issues in .scratch directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "auto-feature"
            feat_dir.mkdir(parents=True)
            (feat_dir / "spec.md").write_text(SAMPLE_DELTA_SPEC, encoding="utf-8")
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir()
            (issues_dir / "01.md").write_text(
                "# 01\nRequirement: Token Revocation\nScenario: [AUTH-03]\n"
                "Requirement: Token Refresh\nScenario: [AUTH-01]\nRequirement: Legacy Session Auth\n",
                encoding="utf-8",
            )

            proc = subprocess.run(
                [
                    str(self.script_path),
                    "spec",
                    "--check-coverage",
                    "--json",
                ],
                cwd=tmpdir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["covered"])
            self.assertIn("auto_discovered", payload)
            self.assertTrue(payload["auto_discovered"]["delta_file"].endswith("spec.md"))

    def test_cli_check_coverage_with_feature_directory_arg(self) -> None:
        """Verifies CLI spec --check-coverage accepts a feature directory path containing spec.md and issues/."""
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
                    "spec",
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

    def test_tier_3_templates_exist_and_validate(self) -> None:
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

    def test_domain_docs_3_tier_hierarchy(self) -> None:
        domain_md = REPO_ROOT / "docs" / "agents" / "domain.md"
        content = domain_md.read_text(encoding="utf-8")
        self.assertIn("GLOSSARY.md", content)
        self.assertIn("docs/adr/", content)
        self.assertIn("docs/specs/", content)
        self.assertIn("Tier 3", content)

    # --- Track 12 Ticket 03: Downstream Flow Harmonization & Guardrails ---

    def test_to_tickets_delta_slicing_rule(self) -> None:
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

    def test_code_reviewer_agent_tripartite_audit(self) -> None:
        """Verifies agents/code-reviewer.md defines the tripartite Axis B Spec Conformance checklist."""
        reviewer_md = REPO_ROOT / "agents" / "code-reviewer.md"
        content = reviewer_md.read_text(encoding="utf-8")
        self.assertIn("Tripartite", content)
        self.assertIn("ADDED Requirements Audit", content)
        self.assertIn("MODIFIED Behaviors Audit", content)
        self.assertIn("REMOVED Requirements Audit", content)

    def test_code_review_skill_tripartite_audit(self) -> None:
        """Verifies skills/code-review/SKILL.md mandates the tripartite Spec Conformance audit."""
        skill_md = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        content = skill_md.read_text(encoding="utf-8")
        self.assertIn("Tripartite Spec Audit", content)
        self.assertTrue(
            "ADDED" in content and "MODIFIED" in content and "REMOVED" in content,
            "skills/code-review/SKILL.md must cover ADDED, MODIFIED, and REMOVED spec audit checks",
        )

    def test_agents_rule_master_composer_summaries(self) -> None:
        """Verifies rules/AGENTS.md summarizes 3-Tier Knowledge Hierarchy and Anti-Scenario-Loss."""
        agents_md = REPO_ROOT / "rules" / "AGENTS.md"
        content = agents_md.read_text(encoding="utf-8")
        self.assertIn("Anti-Scenario-Loss", content)
        self.assertTrue(
            "3-tier knowledge hierarchy" in content.lower() or "3-Tier Knowledge Hierarchy" in content,
            "rules/AGENTS.md must summarize 3-Tier Knowledge Hierarchy",
        )

    def test_spec_validator_rejects_greenfield_when_living_spec_exists(self) -> None:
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

    def test_spec_validator_accepts_delta_when_living_spec_exists(self) -> None:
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

    def test_spec_validator_accepts_living_spec_file_itself(self) -> None:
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

    def test_cli_root_flag_resolves_targets_outside_cwd(self) -> None:
        """Verifies spec reconcile, diff-check, check-coverage, and verify-seams respect --root/--repo-root from an unrelated cwd."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            ws = base / "ws"
            elsewhere = base / "elsewhere"
            elsewhere.mkdir()
            (ws / "docs" / "specs" / "auth").mkdir(parents=True)
            (ws / "docs" / "specs" / "auth" / "spec.md").write_text(SAMPLE_LIVING_SPEC, encoding="utf-8")
            scratch = ws / ".scratch" / "oauth-delta"
            (scratch / "issues").mkdir(parents=True)
            (scratch / "spec.md").write_text(SAMPLE_DELTA_SPEC, encoding="utf-8")
            (scratch / "issues" / "01.md").write_text(
                "# 01\nRequirement: Token Revocation\nScenario: [AUTH-03]\n"
                "Requirement: Token Refresh\nScenario: [AUTH-01]\nRequirement: Legacy Session Auth\n",
                encoding="utf-8",
            )

            p_diff = subprocess.run(
                [str(self.script_path), "spec", "--diff-check", "--root", str(ws), "--json"],
                cwd=str(elsewhere),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_diff.returncode, 1, msg=p_diff.stderr)
            self.assertIn("omitted_scenarios", p_diff.stdout)

            p_cov = subprocess.run(
                [str(self.script_path), "spec", "--check-coverage", "--root", str(ws), "--json"],
                cwd=str(elsewhere),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_cov.returncode, 0, msg=f"STDOUT: {p_cov.stdout}\nSTDERR: {p_cov.stderr}")
            self.assertTrue(json.loads(p_cov.stdout)["covered"])

            p_seam = subprocess.run(
                [str(self.script_path), "spec", "--verify-seams", "--repo-root", str(ws), "--json"],
                cwd=str(elsewhere),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_seam.returncode, 0, msg=f"STDOUT: {p_seam.stdout}\nSTDERR: {p_seam.stderr}")
            self.assertTrue(json.loads(p_seam.stdout)["valid"])

            p_rec = subprocess.run(
                [str(self.script_path), "spec", "--reconcile", "--root", str(ws)],
                cwd=str(elsewhere),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_rec.returncode, 0, msg=f"STDOUT: {p_rec.stdout}\nSTDERR: {p_rec.stderr}")
            reconciled_living = (ws / "docs" / "specs" / "auth" / "spec.md").read_text(encoding="utf-8")
            self.assertIn("[AUTH-03]", reconciled_living)


class TestSpecTargetPathConfinementSecurity(unittest.TestCase):
    """[SEC-02] Regression tests enforcing workspace confinement for Target Spec/Domain headers."""

    def _make_delta(self, target_spec: str | None = None, target_domain: str = "auth") -> str:
        header_lines = [f"Target Domain: {target_domain}"]
        if target_spec is not None:
            header_lines.append(f"Target Spec: {target_spec}")
        header_lines.append("Status: ready-for-agent")
        headers = "\n".join(header_lines)
        return (
            "# Spec Delta: Security Test\n\n"
            f"{headers}\n\n"
            "## Context & Motivation\nTest confinement.\n\n"
            "## ADDED Requirements\n\n"
            "### Requirement: Guarded Path\nThe module MUST reject traversal.\n\n"
            "#### Scenario: [SEC-02-T1] Path Check\n"
            "- GIVEN an untrusted header\n"
            "- WHEN processed\n"
            "- THEN it is rejected\n"
        )

    def _make_living(self, domain: str) -> str:
        return (
            "# Spec: Living Security Test\n\n"
            f"Domain: {domain}\n"
            "Status: ready-for-agent\n\n"
            "## Requirements\n\n"
            "### Requirement: Guarded Path\nThe module MUST reject traversal.\n\n"
            "#### Scenario: [SEC-02-L1] Path Check\n"
            "- GIVEN an untrusted header\n"
            "- WHEN processed\n"
            "- THEN it is rejected\n"
        )

    def test_sec02_reconcile_rejects_traversal_absolute_nul_and_symlink_escape(self) -> None:
        reconciler = SpecReconciler()
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            ws = base / "ws"
            ws.mkdir()
            outside_dir = base / "outside"
            outside_dir.mkdir()
            outside_file = outside_dir / "pwned.md"

            (ws / "docs" / "specs").mkdir(parents=True)
            (ws / "docs" / "specs" / "linked").symlink_to(outside_dir)

            bad_deltas = [
                ("traversal_spec", self._make_delta(target_spec="../../outside/pwned.md")),
                ("abs_spec", self._make_delta(target_spec=str(outside_file))),
                ("nul_spec", self._make_delta(target_spec="docs/specs/auth\x00/spec.md")),
                ("symlink_spec", self._make_delta(target_spec="docs/specs/linked/pwned.md")),
                ("traversal_domain", self._make_delta(target_spec=None, target_domain="../../../outside")),
                ("abs_domain", self._make_delta(target_spec=None, target_domain="/tmp/outside")),
                ("symlink_domain", self._make_delta(target_spec=None, target_domain="linked")),
            ]

            for label, content in bad_deltas:
                delta_file = ws / f"delta_{label}.md"
                delta_file.write_text(content, encoding="utf-8")
                with self.subTest(label=label):
                    with self.assertRaises(ValueError):
                        reconciler.reconcile_files(delta_file, workspace_root=ws)
                    self.assertFalse(outside_file.exists(), f"Outside file created for {label}")
                    self.assertFalse((outside_dir / "spec.md").exists(), f"Outside spec.md created for {label}")

    def test_sec02_diff_check_rejects_untrusted_headers(self) -> None:
        checker = SpecBaselineDiffChecker()
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            ws = base / "ws"
            ws.mkdir()
            outside_dir = base / "outside"
            outside_dir.mkdir()
            outside_file = outside_dir / "spec.md"
            outside_file.write_text(self._make_living("auth"), encoding="utf-8")

            (ws / "docs" / "specs").mkdir(parents=True)
            (ws / "docs" / "specs" / "linked").symlink_to(outside_dir)

            bad_deltas = [
                ("traversal_spec", self._make_delta(target_spec="../../outside/spec.md")),
                ("abs_spec", self._make_delta(target_spec=str(outside_file))),
                ("nul_spec", self._make_delta(target_spec="docs/specs/auth\x00/spec.md")),
                ("symlink_spec", self._make_delta(target_spec="docs/specs/linked/spec.md")),
                ("traversal_domain", self._make_delta(target_spec=None, target_domain="../../../outside")),
                ("symlink_domain", self._make_delta(target_spec=None, target_domain="linked")),
            ]

            for label, content in bad_deltas:
                delta_file = ws / f"delta_{label}.md"
                delta_file.write_text(content, encoding="utf-8")
                with self.subTest(label=label):
                    with self.assertRaises(ValueError):
                        checker.diff_check_files(delta_file, workspace_root=ws)

    def test_sec02_coverage_checker_rejects_untrusted_headers(self) -> None:
        checker = SpecCoverageChecker()
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            ws = base / "ws"
            ws.mkdir()
            issues_dir = ws / "issues"
            issues_dir.mkdir()
            (issues_dir / "01.md").write_text("# 01\nRequirement: Guarded Path\nScenario: [SEC-02-T1]\n", encoding="utf-8")

            outside_dir = base / "outside"
            outside_dir.mkdir()
            outside_file = outside_dir / "spec.md"
            outside_file.write_text(self._make_living("auth"), encoding="utf-8")

            (ws / "docs" / "specs").mkdir(parents=True)
            (ws / "docs" / "specs" / "linked").symlink_to(outside_dir)

            bad_contents = [
                ("traversal_spec", self._make_delta(target_spec="../../outside/spec.md")),
                ("abs_spec", self._make_delta(target_spec=str(outside_file))),
                ("nul_spec", self._make_delta(target_spec="docs/specs/auth\x00/spec.md")),
                ("symlink_spec", self._make_delta(target_spec="docs/specs/linked/spec.md")),
                ("traversal_domain", self._make_delta(target_spec=None, target_domain="../../../outside")),
                ("symlink_domain", self._make_delta(target_spec=None, target_domain="linked")),
            ]

            for label, content in bad_contents:
                with self.subTest(label=label):
                    with self.assertRaises(ValueError):
                        checker.check_coverage_string(content, issues_dir, workspace_root=ws)

    def test_sec02_validator_rejects_untrusted_headers(self) -> None:
        validator = SpecValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            ws = base / "ws"
            ws.mkdir()
            outside_dir = base / "outside"
            outside_dir.mkdir()
            (outside_dir / "spec.md").write_text(self._make_living("auth"), encoding="utf-8")

            (ws / "docs" / "specs").mkdir(parents=True)
            (ws / "docs" / "specs" / "linked").symlink_to(outside_dir)

            bad_specs = [
                ("living_traversal_domain", self._make_living("../../../outside")),
                ("living_abs_domain", self._make_living("/tmp/outside")),
                ("living_nul_domain", self._make_living("auth\x00evil")),
                ("living_symlink_domain", self._make_living("linked")),
                ("delta_traversal_spec", self._make_delta(target_spec="../../outside/spec.md")),
                ("delta_abs_spec", self._make_delta(target_spec=str(outside_dir / "spec.md"))),
                ("delta_symlink_spec", self._make_delta(target_spec="docs/specs/linked/spec.md")),
            ]

            for label, content in bad_specs:
                spec_file = ws / f"{label}.md"
                spec_file.write_text(content, encoding="utf-8")
                for strict_mode in (False, True):
                    with self.subTest(label=label, strict=strict_mode):
                        with self.assertRaises(ValueError):
                            validator.validate_file(spec_file, strict=strict_mode, workspace_root=ws)

    def test_sec02_allows_valid_relative_headers_and_explicit_target_overrides(self) -> None:
        reconciler = SpecReconciler()
        diff_checker = SpecBaselineDiffChecker()
        cov_checker = SpecCoverageChecker()
        validator = SpecValidator()

        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            ws = base / "ws"
            ws.mkdir()
            outside_target = base / "explicit_outside_living.md"
            outside_target.write_text(self._make_living("auth"), encoding="utf-8")

            delta_file = ws / "delta.md"
            delta_file.write_text(self._make_delta(target_spec="docs/specs/auth/spec.md"), encoding="utf-8")
            issues_dir = ws / "issues"
            issues_dir.mkdir()
            (issues_dir / "01.md").write_text("# 01\nRequirement: Guarded Path\nScenario: [SEC-02-T1]\n", encoding="utf-8")

            # Valid workspace-relative header works cleanly
            val_rep = validator.validate_file(delta_file, strict=True, workspace_root=ws)
            self.assertTrue(val_rep["valid"], val_rep["errors"])

            reconciler.reconcile_files(delta_file, workspace_root=ws)
            ws_living = ws / "docs" / "specs" / "auth" / "spec.md"
            self.assertTrue(ws_living.is_file())

            cov_rep = cov_checker.check_coverage_string(
                delta_file.read_text(encoding="utf-8"), issues_dir, workspace_root=ws
            )
            self.assertTrue(cov_rep["covered"])

            # Explicit caller-supplied target_path / target_spec outside ws continues working
            reconciler.reconcile_files(delta_file, target_path=outside_target, workspace_root=ws)
            self.assertIn("[SEC-02-T1]", outside_target.read_text(encoding="utf-8"))
            diff_rep = diff_checker.diff_check_files(delta_file, target_path=outside_target, workspace_root=ws)
            self.assertIn("omitted_scenarios", diff_rep)
            cov_override = cov_checker.check_coverage_string(
                delta_file.read_text(encoding="utf-8"),
                issues_dir,
                target_spec=outside_target,
                workspace_root=ws,
            )
            self.assertTrue(cov_override["covered"])


class TestSpecDriftChecker(unittest.TestCase):
    """Tests for SpecDriftChecker and `agy-matt spec drift` mechanical drift detection."""

    def setUp(self) -> None:
        self.script_path = REPO_ROOT / "scripts" / "agy-matt"

    def _run_cli(
        self, args: list[str], *, cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(self.script_path), *args],
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
        )

    def test_drift_01_clean_living_spec(self) -> None:
        """[DRIFT-01] Clean living spec exits 0 with deterministic CLEAN JSON report."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            ws = base / "ws"
            elsewhere = base / "elsewhere"
            elsewhere.mkdir()

            (ws / "scripts" / "billing").mkdir(parents=True)
            (ws / "scripts" / "billing" / "ledger.py").write_text(
                "def compute_balance(entries: list[int]) -> int:\n    return sum(entries)\n",
                encoding="utf-8",
            )
            (ws / "docs" / "specs" / "billing").mkdir(parents=True)
            (ws / "docs" / "specs" / "billing" / "spec.md").write_text(
                "# Spec: Billing Engine\n\n"
                "Domain: billing\n"
                "Status: ready-for-agent\n\n"
                "## Requirements\n\n"
                "### Requirement: Balance Calculation\n"
                "The billing service `scripts/billing/ledger.py` (`compute_balance()`) MUST compute ledger balances.\n\n"
                "#### Scenario: [BILL-01] Sum entries\n"
                "- GIVEN ledger entries\n"
                "- WHEN compute_balance runs\n"
                "- THEN total balance is returned\n",
                encoding="utf-8",
            )

            proc = self._run_cli(
                ["spec", "drift", "billing", "--root", str(ws), "--json"],
                cwd=elsewhere,
            )
            self.assertEqual(proc.returncode, 0, f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["status"], "CLEAN")
            self.assertEqual(payload["exit_code"], 0)
            self.assertEqual(payload["drift_count"], 0)
            self.assertEqual(payload["checked_specs"], ["docs/specs/billing/spec.md"])
            self.assertEqual(payload["findings"], [])
            self.assertEqual(payload["errors"], [])

            # Legacy --drift flag normalization via CLI
            proc_legacy = self._run_cli(
                ["spec", "--drift", "billing", "--root", str(ws), "--json"],
                cwd=elsewhere,
            )
            self.assertEqual(proc_legacy.returncode, 0, proc_legacy.stderr)
            self.assertEqual(json.loads(proc_legacy.stdout)["status"], "CLEAN")

            # Direct Python API seam
            report: SpecDriftReport = SpecDriftChecker().check_target("billing", workspace_root=ws)
            self.assertEqual(report["status"], "CLEAN")
            self.assertEqual(report["exit_code"], 0)

    def test_drift_02_missing_path_symbol_and_lingering_tag(self) -> None:
        """[DRIFT-02] Missing path, missing Python symbol, and lingering tag exit 2 with accurate findings."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "scripts" / "payments").mkdir(parents=True)
            (ws / "scripts" / "payments" / "gateway.py").write_text(
                "__all__ = ['process_payment', 'GatewayClient']\n\n"
                "def process_payment() -> bool:\n    return True\n\n"
                "class GatewayClient:\n"
                "    def capture(self) -> None:\n        pass\n",
                encoding="utf-8",
            )
            (ws / "docs" / "specs" / "payments").mkdir(parents=True)
            spec_lines = [
                "# Spec: Payments",
                "",
                "Domain: payments",
                "Status: ready-for-agent",
                "",
                "## Requirements",
                "",
                "### Requirement: Payment Gateway",
                "Deleted adapter `scripts/payments/deleted.py` is no longer present.",
                "Physical Testing Seam: `scripts/payments/gateway.py` (`process_payment()`, `legacy_charge()`)",
                "Assume idempotency window is 24h [⚠️ UNVERIFIED] until verified.",
                "",
                "#### Scenario: [PAY-01] Capture payment",
                "- GIVEN valid payment",
                "- WHEN capture runs",
                "- THEN payment succeeds",
            ]
            (ws / "docs" / "specs" / "payments" / "spec.md").write_text(
                "\n".join(spec_lines) + "\n", encoding="utf-8"
            )

            proc = self._run_cli(
                ["spec", "drift", "docs/specs/payments/spec.md", "--root", str(ws), "--json"]
            )
            self.assertEqual(proc.returncode, 2, f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["status"], "DRIFT_DETECTED")
            self.assertEqual(payload["exit_code"], 2)
            self.assertEqual(payload["drift_count"], 3)
            self.assertEqual(payload["errors"], [])

            findings: list[DriftFinding] = payload["findings"]
            by_cat = {f["category"]: f for f in findings}
            self.assertEqual(
                set(by_cat.keys()),
                {"missing_path", "missing_symbol", "lingering_assumption_tag"},
            )

            self.assertEqual(by_cat["missing_path"]["spec_file"], "docs/specs/payments/spec.md")
            self.assertEqual(by_cat["missing_path"]["requirement"], "Payment Gateway")
            self.assertEqual(by_cat["missing_path"]["target"], "scripts/payments/deleted.py")
            self.assertEqual(by_cat["missing_path"]["line"], 9)

            self.assertEqual(by_cat["missing_symbol"]["spec_file"], "docs/specs/payments/spec.md")
            self.assertEqual(by_cat["missing_symbol"]["requirement"], "Payment Gateway")
            self.assertIn("legacy_charge", by_cat["missing_symbol"]["target"])
            self.assertEqual(by_cat["missing_symbol"]["line"], 10)

            self.assertEqual(
                by_cat["lingering_assumption_tag"]["spec_file"], "docs/specs/payments/spec.md"
            )
            self.assertEqual(by_cat["lingering_assumption_tag"]["requirement"], "Payment Gateway")
            self.assertEqual(by_cat["lingering_assumption_tag"]["line"], 11)

    def test_err_drift_01_path_confinement_and_io_errors(self) -> None:
        """[ERR-DRIFT-01] Traversal, symlink escape, missing domain/dir, corrupt UTF-8, unreadable, and SyntaxError exit 1."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            ws = base / "ws"
            ws.mkdir()
            outside = base / "outside"
            outside.mkdir()
            outside_spec = outside / "spec.md"
            outside_spec.write_text("# Spec: Outside\nDomain: outside\n", encoding="utf-8")

            # (a) Path traversal
            p_trav = self._run_cli(
                ["spec", "drift", "../outside/spec.md", "--root", str(ws), "--json"]
            )
            self.assertEqual(p_trav.returncode, 1, p_trav.stdout + p_trav.stderr)
            trav_json = json.loads(p_trav.stdout)
            self.assertEqual(trav_json["status"], "ERROR")
            self.assertEqual(trav_json["exit_code"], 1)
            self.assertTrue(trav_json["errors"])

            # (b) Symlink escape
            (ws / "docs" / "specs" / "escape").mkdir(parents=True)
            (ws / "docs" / "specs" / "escape" / "spec.md").symlink_to(outside_spec)
            p_sym = self._run_cli(
                ["spec", "drift", "docs/specs/escape/spec.md", "--root", str(ws), "--json"]
            )
            self.assertEqual(p_sym.returncode, 1, p_sym.stdout + p_sym.stderr)
            self.assertEqual(json.loads(p_sym.stdout)["status"], "ERROR")

            # (c) Nonexistent domain
            p_ghost = self._run_cli(
                ["spec", "drift", "ghost-domain", "--root", str(ws), "--json"]
            )
            self.assertEqual(p_ghost.returncode, 1, p_ghost.stdout + p_ghost.stderr)
            self.assertEqual(json.loads(p_ghost.stdout)["status"], "ERROR")

            # (d) --all when docs/specs/ is missing or empty
            ws_empty = base / "ws_empty"
            ws_empty.mkdir()
            p_missing_dir = self._run_cli(
                ["spec", "drift", "--all", "--root", str(ws_empty), "--json"]
            )
            self.assertEqual(p_missing_dir.returncode, 1, p_missing_dir.stdout + p_missing_dir.stderr)
            self.assertEqual(json.loads(p_missing_dir.stdout)["status"], "ERROR")

            (ws_empty / "docs" / "specs").mkdir(parents=True)
            p_empty_dir = self._run_cli(
                ["spec", "drift", "--all", "--root", str(ws_empty), "--json"]
            )
            self.assertEqual(p_empty_dir.returncode, 1, p_empty_dir.stdout + p_empty_dir.stderr)
            self.assertEqual(json.loads(p_empty_dir.stdout)["status"], "ERROR")

            # (e) Corrupt non-UTF-8 spec file
            (ws / "docs" / "specs" / "corrupt").mkdir(parents=True)
            (ws / "docs" / "specs" / "corrupt" / "spec.md").write_bytes(b"\xff\xfe\x00bad")
            p_corrupt = self._run_cli(
                ["spec", "drift", "corrupt", "--root", str(ws), "--json"]
            )
            self.assertEqual(p_corrupt.returncode, 1, p_corrupt.stdout + p_corrupt.stderr)
            self.assertEqual(json.loads(p_corrupt.stdout)["status"], "ERROR")

            # (f) Unreadable (chmod 000) spec file
            if os.geteuid() != 0:
                (ws / "docs" / "specs" / "locked").mkdir(parents=True)
                locked_spec = ws / "docs" / "specs" / "locked" / "spec.md"
                locked_spec.write_text("# Spec: Locked\nDomain: locked\n", encoding="utf-8")
                locked_spec.chmod(0o000)
                try:
                    p_locked = self._run_cli(
                        ["spec", "drift", "locked", "--root", str(ws), "--json"]
                    )
                    self.assertEqual(p_locked.returncode, 1, p_locked.stdout + p_locked.stderr)
                    self.assertEqual(json.loads(p_locked.stdout)["status"], "ERROR")
                finally:
                    locked_spec.chmod(0o644)

            # (g) Python seam SyntaxError
            (ws / "scripts").mkdir(parents=True)
            (ws / "scripts" / "broken.py").write_text("def oops(:\n    pass\n", encoding="utf-8")
            (ws / "docs" / "specs" / "syntax").mkdir(parents=True)
            (ws / "docs" / "specs" / "syntax" / "spec.md").write_text(
                "# Spec: Broken Seam\nDomain: syntax\n\n## Requirements\n"
                "### Requirement: Broken\n"
                "Physical Testing Seam: `scripts/broken.py` (`oops`)\n",
                encoding="utf-8",
            )
            p_syn = self._run_cli(["spec", "drift", "syntax", "--root", str(ws), "--json"])
            self.assertEqual(p_syn.returncode, 1, p_syn.stdout + p_syn.stderr)
            syn_json = json.loads(p_syn.stdout)
            self.assertEqual(syn_json["status"], "ERROR")
            self.assertEqual(syn_json["exit_code"], 1)
            self.assertTrue(syn_json["errors"])

    def test_err_drift_02_usage_and_invalid_cli_flags(self) -> None:
        """[ERR-DRIFT-02] Missing target/--all, mutually exclusive args, invalid slug, and unknown flags exit 1."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "docs" / "specs" / "billing").mkdir(parents=True)
            (ws / "docs" / "specs" / "billing" / "spec.md").write_text(
                "# Spec: Billing\nDomain: billing\n\n## Requirements\n"
                "### Requirement: Ok\nClean.\n",
                encoding="utf-8",
            )

            cases = [
                ["spec", "drift", "--root", str(ws), "--json"],
                ["spec", "drift", "billing", "--all", "--root", str(ws), "--json"],
                ["spec", "drift", "Bad_Domain!", "--root", str(ws), "--json"],
                ["spec", "drift", "billing", "--unknown-flag", "--root", str(ws), "--json"],
            ]
            for argv in cases:
                with self.subTest(argv=argv):
                    proc = self._run_cli(argv)
                    self.assertEqual(
                        proc.returncode,
                        1,
                        f"Expected exit 1 for {argv}, got {proc.returncode}\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}",
                    )
                    payload = json.loads(proc.stdout)
                    self.assertEqual(payload["status"], "ERROR")
                    self.assertEqual(payload["exit_code"], 1)
                    self.assertTrue(payload["errors"])

            # Non-JSON unknown flag must also exit 1 with diagnostic on stderr
            proc_plain = self._run_cli(["spec", "drift", "--unknown-flag"])
            self.assertEqual(proc_plain.returncode, 1)
            self.assertTrue(proc_plain.stderr.strip())

    def test_edge_drift_01_all_sorted_exemptions_and_scratch_paths(self) -> None:
        """[EDGE-DRIFT-01] Multi-domain --all scans in sorted order and ignores code-span tags, fences, and .scratch/ paths."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "scripts" / "core").mkdir(parents=True)
            (ws / "scripts" / "core" / "service.py").write_text(
                "class Engine:\n"
                "    def run(self) -> None:\n        pass\n",
                encoding="utf-8",
            )
            (ws / "docs" / "specs" / "beta").mkdir(parents=True)
            (ws / "docs" / "specs" / "alpha").mkdir(parents=True)

            (ws / "docs" / "specs" / "alpha" / "spec.md").write_text(
                "# Spec: Alpha\nDomain: alpha\n\n"
                "## Testing Seams\n"
                "- `scripts/core/service.py` (`Engine`, `Engine.run`)\n"
                "- `scripts/future/planned.py` (to be created in Ticket 02)\n\n"
                "## Requirements\n"
                "### Requirement: Exemption Rules\n"
                "Prose documents `[⚠️ UNVERIFIED]` and `[⏳ ACK]` inside backticks.\n"
                "Also references `.scratch/<slug>/spec.md`, `.worktrees/w1/a.py`, `.agents/rules/x.md`, "
                "`docs/specs/<domain>/spec.md`, `ledger.py`, and https://example.com/a/b.py.\n"
                "```markdown\n"
                "[⚠️ UNVERIFIED] inside fence\n"
                "missing/in/fence.py\n"
                "```\n"
                "<!-- [⏳ ACK] and missing/in/comment.py -->\n",
                encoding="utf-8",
            )
            (ws / "docs" / "specs" / "beta" / "spec.md").write_text(
                "# Spec: Beta\nDomain: beta\n\n## Requirements\n"
                "### Requirement: Anchor Seam\n"
                "Uses `scripts/core/service.py#Engine.run`.\n",
                encoding="utf-8",
            )

            proc = self._run_cli(["spec", "drift", "--all", "--root", str(ws), "--json"])
            self.assertEqual(proc.returncode, 0, f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["status"], "CLEAN")
            self.assertEqual(payload["exit_code"], 0)
            self.assertEqual(payload["drift_count"], 0)
            self.assertEqual(
                payload["checked_specs"],
                ["docs/specs/alpha/spec.md", "docs/specs/beta/spec.md"],
            )
            self.assertEqual(payload["findings"], [])
            self.assertEqual(payload["errors"], [])

    def test_drift_ts_js_exports_mask_helper_and_parse_args(self) -> None:
        """Verifies TS/JS export symbol checking, _mask_markdown_exemptions line preservation, and --drift normalization."""
        ns = parse_spec_cli_args(["--drift", "billing", "--json"])
        self.assertEqual(ns.command, "drift")
        self.assertEqual(ns.target, "billing")
        self.assertTrue(ns.json)

        sample_md = (
            "line1 `[⚠️ UNVERIFIED]`\n"
            "line2 `` `[⏳ ACK]` ``\n"
            "```\n"
            "line4 [⚠️ UNVERIFIED]\n"
            "```\n"
            "<!--\n"
            "line7 [⏳ ACK]\n"
            "-->\n"
            "line9 [⚠️ UNVERIFIED]\n"
        )
        masked = _mask_markdown_exemptions(sample_md)
        self.assertEqual(masked.count("\n"), sample_md.count("\n"))
        masked_lines = masked.splitlines()
        self.assertNotIn("UNVERIFIED", masked_lines[0])
        self.assertNotIn("ACK", masked_lines[1])
        self.assertNotIn("UNVERIFIED", masked_lines[3])
        self.assertNotIn("ACK", masked_lines[6])
        self.assertIn("[⚠️ UNVERIFIED]", masked_lines[8])

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "src" / "web").mkdir(parents=True)
            (ws / "src" / "web" / "api.ts").write_text(
                "export async function fetchQuote(): Promise<void> {}\n"
                "export interface Quote { id: string; }\n"
                "const helper = () => 1;\n"
                "export { helper as formatQuote };\n",
                encoding="utf-8",
            )
            (ws / "docs" / "specs" / "web").mkdir(parents=True)
            (ws / "docs" / "specs" / "web" / "spec.md").write_text(
                "# Spec: Web\nDomain: web\n\n## Requirements\n"
                "### Requirement: Web API\n"
                "Physical Testing Seam: `src/web/api.ts` (`fetchQuote`, `Quote`, `formatQuote`, `missingExport`)\n",
                encoding="utf-8",
            )
            rep = SpecDriftChecker().check_target("web", workspace_root=ws)
            self.assertEqual(rep["status"], "DRIFT_DETECTED")
            self.assertEqual(rep["exit_code"], 2)
            self.assertEqual(rep["drift_count"], 1)
            self.assertEqual(rep["findings"][0]["category"], "missing_symbol")
            self.assertIn("missingExport", rep["findings"][0]["target"])

    def test_drift_adversarial_edge_vectors(self) -> None:
        """Adversarial regression vectors: stray ticks, bold seam headers, AnnAssign __all__, sentence paths, tilde fences, mixed --all errors, Windows/NUL targets."""
        # 1. Stray unclosed backtick must not mask subsequent paragraphs' assumption tags; nested tilde fences must hold until matching length.
        stray_md = (
            "### Requirement: First\n"
            "Use ` as delimiter.\n\n"
            "### Requirement: Second\n"
            "Assume X [⚠️ UNVERIFIED] and `ok`.\n"
            "~~~~markdown\n"
            "~~~\n"
            "[⏳ ACK] inside 4-tilde fence\n"
            "~~~~\n"
        )
        masked = _mask_markdown_exemptions(stray_md)
        self.assertEqual(masked.count("\n"), stray_md.count("\n"))
        self.assertIn("[⚠️ UNVERIFIED]", masked)
        self.assertNotIn("[⏳ ACK]", masked)

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            checker = SpecDriftChecker()

            # 2. Windows drive prefix & NUL byte confinement rejection
            for bad_target in ("C:\\outside\\spec.md", "C:billing", "bad\x00domain"):
                bad_rep = checker.check_target(bad_target, workspace_root=ws)
                self.assertEqual(bad_rep["status"], "ERROR")
                self.assertEqual(bad_rep["exit_code"], 1)

            # 3. Bold multi-word seam header outside requirements, sentence-ending missing path, AsyncFunctionDef + AnnAssign __all__
            (ws / "scripts" / "async_mod").mkdir(parents=True)
            (ws / "scripts" / "async_mod" / "worker.py").write_text(
                "__all__: list[str] = ['ExportedViaAnnAll']\n"
                "async def run_job() -> None:\n    pass\n",
                encoding="utf-8",
            )
            (ws / "docs" / "specs" / "alpha").mkdir(parents=True)
            (ws / "docs" / "specs" / "alpha" / "spec.md").write_text(
                "# Spec: Alpha\nDomain: alpha\n\n"
                "**Physical Testing Seam:** `scripts/async_mod/worker.py` (`run_job`, `ExportedViaAnnAll`, `missing_async`)\n\n"
                "## Requirements\n"
                "### Requirement: Sentence Path\n"
                "Consult scripts/async_mod/gone.py. Also scripts/async_mod/worker.py.bak should not trigger.\n",
                encoding="utf-8",
            )
            alpha_rep = checker.check_target("alpha", workspace_root=ws)
            self.assertEqual(alpha_rep["status"], "DRIFT_DETECTED")
            self.assertEqual(alpha_rep["exit_code"], 2)
            targets = {(f["category"], f["target"]) for f in alpha_rep["findings"]}
            self.assertEqual(
                targets,
                {
                    ("missing_symbol", "scripts/async_mod/worker.py#missing_async"),
                    ("missing_path", "scripts/async_mod/gone.py"),
                },
            )

            # 4. Multi-domain --all with one drift spec + one corrupt UTF-8 spec must exit 1 (ERROR)
            (ws / "docs" / "specs" / "zeta").mkdir(parents=True)
            (ws / "docs" / "specs" / "zeta" / "spec.md").write_bytes(b"\xff\xfe\x00bad")
            all_rep = checker.check_all(workspace_root=ws)
            self.assertEqual(all_rep["status"], "ERROR")
            self.assertEqual(all_rep["exit_code"], 1)
            self.assertTrue(all_rep["errors"])
            self.assertTrue(all_rep["findings"])

    def test_drift_03_nested_ephemeral_paths_and_drift_ignore_directive(self) -> None:
        """[DRIFT-03] Nested ephemeral path segments and active <!-- drift-ignore --> lines exempt path/symbol checks only."""
        # Verify _mask_markdown_exemptions supports mask_html_comments=False while preserving default=True
        comment_md = "before `<!-- drift-ignore -->` <!-- drift-ignore -->\n"
        self.assertNotIn("drift-ignore", _mask_markdown_exemptions(comment_md))
        preserved = _mask_markdown_exemptions(
            comment_md, mask_inline_code=True, mask_html_comments=False
        )
        self.assertEqual(preserved.count("\n"), comment_md.count("\n"))
        self.assertEqual(preserved.count("drift-ignore"), 1)
        self.assertIn("<!-- drift-ignore -->", preserved)

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "scripts" / "core").mkdir(parents=True)
            (ws / "scripts" / "core" / "mod.py").write_text(
                "def real_sym() -> None:\n    pass\n",
                encoding="utf-8",
            )
            (ws / "docs" / "specs" / "ephem").mkdir(parents=True)
            spec_lines = [
                "# Spec: Ephemeral And Ignore",
                "Domain: ephem",
                "",
                "## Requirements",
                "### Requirement: Drift Exemptions",
                "Nested ephemeral refs `docs/.scratch/missing.md`, `pkg/.agents/tmp.md`, and `a/b/.worktrees/w1/foo.py` are ignored.",
                "Illustrative prose mentions `src/app.ts` and `scripts/core/mod.py#NonExistentSym` <!-- drift-ignore -->",
                "Case-insensitive ignore mentions `src/legacy.ts` <!--   DRIFT-IGNORE  -->",
                "Adjacent non-annotated line references `src/real_missing.ts` and `docs/.scratchpad/still_missing.md`.",
                "Non-annotated symbol seam: `scripts/core/mod.py#AlsoMissing`",
            ]
            (ws / "docs" / "specs" / "ephem" / "spec.md").write_text(
                "\n".join(spec_lines) + "\n", encoding="utf-8"
            )

            report = SpecDriftChecker().check_spec_file(
                "docs/specs/ephem/spec.md", workspace_root=ws
            )
            self.assertEqual(report["status"], "DRIFT_DETECTED")
            self.assertEqual(report["exit_code"], 2)
            self.assertEqual(report["errors"], [])

            observed = {(f["category"], f["target"], f["line"]) for f in report["findings"]}
            self.assertEqual(
                observed,
                {
                    ("missing_path", "src/real_missing.ts", 9),
                    ("missing_path", "docs/.scratchpad/still_missing.md", 9),
                    ("missing_symbol", "scripts/core/mod.py#AlsoMissing", 10),
                },
            )

        # (c) Reconciled live agy-matt living spec exits 0 CLEAN with drift_count 0
        proc_live = self._run_cli(
            ["spec", "drift", "agy-matt", "--root", str(REPO_ROOT), "--json"]
        )
        self.assertEqual(
            proc_live.returncode, 0, f"STDOUT: {proc_live.stdout}\nSTDERR: {proc_live.stderr}"
        )
        live_payload = json.loads(proc_live.stdout)
        self.assertEqual(live_payload["status"], "CLEAN")
        self.assertEqual(live_payload["exit_code"], 0)
        self.assertEqual(live_payload["drift_count"], 0)
        self.assertEqual(live_payload["checked_specs"], ["docs/specs/agy-matt/spec.md"])
        self.assertEqual(live_payload["findings"], [])
        self.assertEqual(live_payload["errors"], [])

    def test_edge_drift_02_drift_ignore_security_and_boundaries(self) -> None:
        """[EDGE-DRIFT-02] drift-ignore never suppresses lingering assumption tags and never triggers from fences or inline backticks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "docs" / "specs" / "edge").mkdir(parents=True)
            spec_lines = [
                "# Spec: Edge Boundaries",
                "Domain: edge",
                "",
                "## Requirements",
                "### Requirement: Directive Security",
                "Line with `src/fake.py` and bare [⚠️ UNVERIFIED] tag <!-- drift-ignore -->",
                "Line with `src/fake2.py` and bare [⏳ ACK] tag <!-- drift-ignore -->",
                "```markdown",
                "<!-- drift-ignore -->",
                "```",
                "Prose after fence referencing `src/also_missing.py`.",
                "Prose documenting `<!-- drift-ignore -->` alongside real missing `src/unexempted.py`.",
                "Prose documenting `` `<!-- drift-ignore -->` `` alongside real missing `src/unexempted2.py`.",
            ]
            (ws / "docs" / "specs" / "edge" / "spec.md").write_text(
                "\n".join(spec_lines) + "\n", encoding="utf-8"
            )

            report = SpecDriftChecker().check_spec_file(
                "docs/specs/edge/spec.md", workspace_root=ws
            )
            self.assertEqual(report["status"], "DRIFT_DETECTED")
            self.assertEqual(report["exit_code"], 2)
            self.assertEqual(report["errors"], [])

            observed = {(f["category"], f["target"], f["line"]) for f in report["findings"]}
            self.assertEqual(
                observed,
                {
                    ("lingering_assumption_tag", "[⚠️ UNVERIFIED]", 6),
                    ("lingering_assumption_tag", "[⏳ ACK]", 7),
                    ("missing_path", "src/also_missing.py", 11),
                    ("missing_path", "src/unexempted.py", 12),
                    ("missing_path", "src/unexempted2.py", 13),
                },
            )

    def test_err_drift_03_bounded_inspection_and_checked_specs(self) -> None:
        """[ERR-DRIFT-03] Enforces exact 2 MiB spec / 5 MiB seam pre-read ceilings, deduplicated errors, and excludes failed reads from checked_specs."""
        self.assertEqual(SpecDriftChecker.MAX_SPEC_BYTES, 2 * 1024 * 1024)
        self.assertEqual(SpecDriftChecker.MAX_SEAM_SOURCE_BYTES, 5 * 1024 * 1024)

        checker = SpecDriftChecker()

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "scripts" / "seams").mkdir(parents=True)
            (ws / "src" / "seams").mkdir(parents=True)

            # (a) Living Spec exact MAX_SPEC_BYTES (accepted) vs MAX_SPEC_BYTES + 1 (rejected pre-read)
            spec_header = (
                b"# Spec: Exact Size\nDomain: exact\n\n## Requirements\n"
                b"### Requirement: Exact\nClean.\n"
            )
            exact_spec = ws / "docs" / "specs" / "exact" / "spec.md"
            exact_spec.parent.mkdir(parents=True)
            exact_spec.write_bytes(
                spec_header + b" " * (SpecDriftChecker.MAX_SPEC_BYTES - len(spec_header))
            )
            self.assertEqual(exact_spec.stat().st_size, SpecDriftChecker.MAX_SPEC_BYTES)

            rep_exact = checker.check_spec_file("docs/specs/exact/spec.md", workspace_root=ws)
            self.assertEqual(rep_exact["status"], "CLEAN", rep_exact)
            self.assertEqual(rep_exact["exit_code"], 0)
            self.assertEqual(rep_exact["checked_specs"], ["docs/specs/exact/spec.md"])
            self.assertEqual(rep_exact["errors"], [])

            # Oversized spec containing invalid UTF-8 bytes must fail on size limit BEFORE read_bytes()/decode()
            big_spec = ws / "docs" / "specs" / "oversized" / "spec.md"
            big_spec.parent.mkdir(parents=True)
            big_spec.write_bytes(b"\xff" * (SpecDriftChecker.MAX_SPEC_BYTES + 1))
            self.assertEqual(big_spec.stat().st_size, SpecDriftChecker.MAX_SPEC_BYTES + 1)

            rep_big = checker.check_spec_file("docs/specs/oversized/spec.md", workspace_root=ws)
            self.assertEqual(rep_big["status"], "ERROR")
            self.assertEqual(rep_big["exit_code"], 1)
            self.assertEqual(rep_big["checked_specs"], [])
            self.assertEqual(len(rep_big["errors"]), 1)
            self.assertIn("2097152", rep_big["errors"][0])
            self.assertNotIn("utf-8", rep_big["errors"][0].lower())

            proc_big = self._run_cli(
                ["spec", "drift", "oversized", "--root", str(ws), "--json"]
            )
            self.assertEqual(proc_big.returncode, 1, proc_big.stdout + proc_big.stderr)
            big_payload = json.loads(proc_big.stdout)
            self.assertEqual(big_payload["status"], "ERROR")
            self.assertEqual(big_payload["exit_code"], 1)
            self.assertEqual(big_payload["checked_specs"], [])
            self.assertEqual(len(big_payload["errors"]), 1)

            # (b) .py and .ts seam sources at exact MAX_SEAM_SOURCE_BYTES (accepted) vs +1 (rejected once when referenced twice)
            py_exact = ws / "scripts" / "seams" / "exact_mod.py"
            py_prefix = b"def exact_py_fn() -> None:\n    pass\n#"
            py_exact.write_bytes(
                py_prefix + b"a" * (SpecDriftChecker.MAX_SEAM_SOURCE_BYTES - len(py_prefix))
            )
            self.assertEqual(py_exact.stat().st_size, SpecDriftChecker.MAX_SEAM_SOURCE_BYTES)

            ts_exact = ws / "src" / "seams" / "exact_mod.ts"
            ts_prefix = b"export function exactTsFn(): void {}\n//"
            ts_exact.write_bytes(
                ts_prefix + b"a" * (SpecDriftChecker.MAX_SEAM_SOURCE_BYTES - len(ts_prefix))
            )
            self.assertEqual(ts_exact.stat().st_size, SpecDriftChecker.MAX_SEAM_SOURCE_BYTES)

            seam_ok_spec = ws / "docs" / "specs" / "seam-ok" / "spec.md"
            seam_ok_spec.parent.mkdir(parents=True)
            seam_ok_spec.write_text(
                "# Spec: Seam Exact\nDomain: seam-ok\n\n## Requirements\n"
                "### Requirement: Exact Seams\n"
                "Physical Testing Seam: `scripts/seams/exact_mod.py` (`exact_py_fn`) and `src/seams/exact_mod.ts` (`exactTsFn`)\n",
                encoding="utf-8",
            )
            rep_seam_ok = checker.check_spec_file("docs/specs/seam-ok/spec.md", workspace_root=ws)
            self.assertEqual(rep_seam_ok["status"], "CLEAN", rep_seam_ok)
            self.assertEqual(rep_seam_ok["exit_code"], 0)
            self.assertEqual(rep_seam_ok["errors"], [])

            # Oversized .py seam with invalid syntax referenced TWICE must fail on size limit once (pre-read / pre-ast.parse)
            py_big = ws / "scripts" / "seams" / "huge_mod.py"
            py_bad_prefix = b"def invalid_syntax(:\n    pass\n#"
            py_big.write_bytes(
                py_bad_prefix
                + b"a" * (SpecDriftChecker.MAX_SEAM_SOURCE_BYTES + 1 - len(py_bad_prefix))
            )
            self.assertEqual(py_big.stat().st_size, SpecDriftChecker.MAX_SEAM_SOURCE_BYTES + 1)

            ts_big = ws / "src" / "seams" / "huge_mod.ts"
            ts_big.write_bytes(b"\xff" * (SpecDriftChecker.MAX_SEAM_SOURCE_BYTES + 1))
            self.assertEqual(ts_big.stat().st_size, SpecDriftChecker.MAX_SEAM_SOURCE_BYTES + 1)

            seam_big_spec = ws / "docs" / "specs" / "seam-big" / "spec.md"
            seam_big_spec.parent.mkdir(parents=True)
            seam_big_spec.write_text(
                "# Spec: Seam Huge\nDomain: seam-big\n\n## Requirements\n"
                "### Requirement: Oversized Py Seam\n"
                "First ref: `scripts/seams/huge_mod.py` (`sym_one`)\n"
                "Second ref: `scripts/seams/huge_mod.py#sym_two`\n",
                encoding="utf-8",
            )
            rep_py_big = checker.check_spec_file("docs/specs/seam-big/spec.md", workspace_root=ws)
            self.assertEqual(rep_py_big["status"], "ERROR")
            self.assertEqual(rep_py_big["exit_code"], 1)
            self.assertEqual(rep_py_big["findings"], [])
            self.assertEqual(len(rep_py_big["errors"]), 1, rep_py_big["errors"])
            self.assertIn("5242880", rep_py_big["errors"][0])
            self.assertNotIn("syntax", rep_py_big["errors"][0].lower())

            seam_ts_big_spec = ws / "docs" / "specs" / "seam-ts-big" / "spec.md"
            seam_ts_big_spec.parent.mkdir(parents=True)
            seam_ts_big_spec.write_text(
                "# Spec: Seam Huge TS\nDomain: seam-ts-big\n\n## Requirements\n"
                "### Requirement: Oversized TS Seam\n"
                "First ref: `src/seams/huge_mod.ts` (`symOne`)\n"
                "Second ref: `src/seams/huge_mod.ts#symTwo`\n",
                encoding="utf-8",
            )
            rep_ts_big = checker.check_spec_file(
                "docs/specs/seam-ts-big/spec.md", workspace_root=ws
            )
            self.assertEqual(rep_ts_big["status"], "ERROR")
            self.assertEqual(rep_ts_big["exit_code"], 1)
            self.assertEqual(rep_ts_big["findings"], [])
            self.assertEqual(len(rep_ts_big["errors"]), 1, rep_ts_big["errors"])
            self.assertIn("5242880", rep_ts_big["errors"][0])
            self.assertNotIn("utf-8", rep_ts_big["errors"][0].lower())

            # (c) Unreadable (chmod 000) and non-UTF-8 specs excluded from checked_specs in both check_spec_file() and check_all()
            ws_all = Path(tmpdir) / "ws_all"
            (ws_all / "docs" / "specs" / "alpha").mkdir(parents=True)
            (ws_all / "docs" / "specs" / "alpha" / "spec.md").write_text(
                "# Spec: Alpha\nDomain: alpha\n\n## Requirements\n### Requirement: Ok\nClean.\n",
                encoding="utf-8",
            )
            (ws_all / "docs" / "specs" / "bad-utf8").mkdir(parents=True)
            (ws_all / "docs" / "specs" / "bad-utf8" / "spec.md").write_bytes(b"\xff\xfe\x00bad")
            (ws_all / "docs" / "specs" / "too-big").mkdir(parents=True)
            (ws_all / "docs" / "specs" / "too-big" / "spec.md").write_bytes(
                b"x" * (SpecDriftChecker.MAX_SPEC_BYTES + 1)
            )

            rep_utf8 = checker.check_spec_file("docs/specs/bad-utf8/spec.md", workspace_root=ws_all)
            self.assertEqual(rep_utf8["status"], "ERROR")
            self.assertEqual(rep_utf8["exit_code"], 1)
            self.assertEqual(rep_utf8["checked_specs"], [])

            locked_spec: Path | None = None
            expected_err_count = 2
            if os.geteuid() != 0:
                (ws_all / "docs" / "specs" / "locked").mkdir(parents=True)
                locked_spec = ws_all / "docs" / "specs" / "locked" / "spec.md"
                locked_spec.write_text("# Spec: Locked\nDomain: locked\n", encoding="utf-8")
                locked_spec.chmod(0o000)
                expected_err_count = 3

            try:
                if locked_spec is not None:
                    rep_locked = checker.check_spec_file(
                        "docs/specs/locked/spec.md", workspace_root=ws_all
                    )
                    self.assertEqual(rep_locked["status"], "ERROR")
                    self.assertEqual(rep_locked["exit_code"], 1)
                    self.assertEqual(rep_locked["checked_specs"], [])

                rep_all = checker.check_all(workspace_root=ws_all)
                self.assertEqual(rep_all["status"], "ERROR")
                self.assertEqual(rep_all["exit_code"], 1)
                self.assertEqual(rep_all["checked_specs"], ["docs/specs/alpha/spec.md"])
                self.assertEqual(len(rep_all["errors"]), expected_err_count)
            finally:
                if locked_spec is not None:
                    locked_spec.chmod(0o644)

    def test_drift_03_and_sec_01_adversarial_regressions(self) -> None:
        """Adversarial regressions: line-break alignment, path canonicalization, paren seam ignore, tilde/multi-tick masks, and seam error dedup."""
        checker = SpecDriftChecker()

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "scripts" / "core").mkdir(parents=True)
            (ws / "scripts" / "core" / "mod.py").write_text(
                "def real_sym() -> None:\n    pass\n", encoding="utf-8"
            )
            (ws / "scripts" / "core" / "broken.py").write_text(
                "def broken(:\n    pass\n", encoding="utf-8"
            )
            (ws / "scripts" / "seams").mkdir(parents=True)
            (ws / "scripts" / "seams" / "huge.py").write_bytes(
                b"#" * (SpecDriftChecker.MAX_SEAM_SOURCE_BYTES + 1)
            )
            (ws / "docs" / "specs" / "adv").mkdir(parents=True)

            spec_lines = [
                "# Spec: Adversarial Drift",
                "Domain: adv",
                "",
                "## Requirements",
                "### Requirement: Adversarial",
                "Physical Testing Seam: `scripts/core/mod.py` (`real_sym`, `MissingParen`) <!-- drift-ignore -->",
                "Physical Testing Seam: `scripts/core/mod.py` (`MissingParen2`) and [⚠️ UNVERIFIED] <!-- drift-ignore -->",
                "Bare repeated dot-slash `././foo.py` is ignored; lookalikes `docs/my.scratchpad/foo.py`, `src/agents_helper.py`, `src/.agents_backup/foo.py` are checked.",
                "Multi-tick ``<!-- drift-ignore -->`` and ```<!-- drift-ignore -->``` do not exempt `src/miss_ticks.py`.",
                "~~~markdown",
                "<!-- drift-ignore -->",
                "~~~",
                "Line after tilde fence references `src/miss_tilde.py`.",
                "Non-ignore comment <!-- note --> does not exempt `src/miss_comment.py`.",
                "Paired comments <!-- note --> <!-- DRIFT-IGNORE --> exempt `src/exempt_paired.py`.",
                "Inline formfeed `a\x0cb` must not shift subsequent lines.",
                "After formfeed: `src/exempt_after_ff.py` <!-- drift-ignore -->",
                "After formfeed unexempted: `src/miss_after_ff.py` and [⏳ ACK]",
                "Duplicate broken seam refs: `scripts/core/broken.py#a` and `scripts/core/./broken.py#b`",
                "Duplicate oversized seam refs: `scripts/seams/huge.py#x` and `scripts/seams/./huge.py#y`",
            ]
            content = "\n".join(spec_lines) + "\n"
            self.assertEqual(
                len(_mask_markdown_exemptions(content, mask_inline_code=False).splitlines()),
                len(_mask_markdown_exemptions(content, mask_inline_code=True, mask_html_comments=False).splitlines()),
            )
            (ws / "docs" / "specs" / "adv" / "spec.md").write_text(content, encoding="utf-8")

            report = checker.check_spec_file("docs/specs/adv/spec.md", workspace_root=ws)
            self.assertEqual(report["status"], "ERROR")
            self.assertEqual(report["exit_code"], 1)
            self.assertEqual(report["checked_specs"], ["docs/specs/adv/spec.md"])
            self.assertEqual(len(report["errors"]), 2, report["errors"])
            self.assertTrue(any("scripts/core/broken.py" in e for e in report["errors"]))
            self.assertTrue(any("scripts/seams/huge.py" in e for e in report["errors"]))

            observed = {(f["category"], f["target"], f["line"]) for f in report["findings"]}
            # Line 16 contains \x0c inside inline code, so str.splitlines() splits it across lines 16-17.
            self.assertEqual(
                observed,
                {
                    ("lingering_assumption_tag", "[⚠️ UNVERIFIED]", 7),
                    ("missing_path", "docs/my.scratchpad/foo.py", 8),
                    ("missing_path", "src/agents_helper.py", 8),
                    ("missing_path", "src/.agents_backup/foo.py", 8),
                    ("missing_path", "src/miss_ticks.py", 9),
                    ("missing_path", "src/miss_tilde.py", 13),
                    ("missing_path", "src/miss_comment.py", 14),
                    ("missing_path", "src/miss_after_ff.py", 19),
                    ("lingering_assumption_tag", "[⏳ ACK]", 19),
                },
            )


class TestMultiContextSpecPreflightWhitelist(unittest.TestCase):
    """Behavior tests for Multi-Context Inception Whitelist & safety boundaries."""

    def _init_repo(self, root: Path, *, with_domain_md: bool = False) -> str:
        def git(*args: str) -> str:
            proc = subprocess.run(
                ["git", *args],
                cwd=str(root),
                capture_output=True,
                text=True,
                check=True,
            )
            return proc.stdout.strip()

        git("init", "-b", "main")
        git("config", "user.email", "tester@example.com")
        git("config", "user.name", "Test User")
        (root / "README.md").write_text("# Test Repo\n", encoding="utf-8")
        if with_domain_md:
            domain_md = root / "docs" / "agents" / "domain.md"
            domain_md.parent.mkdir(parents=True, exist_ok=True)
            domain_md.write_text(
                "# Domain Layout\n"
                "- Cooking glossary: `cooking/<project-id>/GLOSSARY.md`\n"
                "- Service notes: `services/<context>/DOMAIN-NOTES.md`\n"
                "- Order ADRs: `src/<context>/docs/adr/`\n",
                encoding="utf-8",
            )
        git("add", "-A")
        git("commit", "-m", "chore: initial commit")
        return git("rev-parse", "HEAD")

    def _git(self, root: Path, *args: str) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=True,
        )
        return proc.stdout.strip()

    def test_preflight_ctx_01_nested_canonical_and_placeholder_templates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            main_sha = self._init_repo(repo, with_domain_md=True)
            uncommitted_docs = [
                "cooking/alpha/GLOSSARY.md",
                "packages/core/GLOSSARY-MAP.md",
                "services/billing/CONTEXT.md",
                "services/billing/DOMAIN-NOTES.md",
                "src/orders/docs/adr/0003-events.md",
            ]
            for rel in uncommitted_docs:
                target = repo / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f"# {rel}\n", encoding="utf-8")

            res = run_spec_preflight("multi-ctx-test", root_dir=repo)
            self.assertTrue(res.ok)
            self.assertEqual(res.branch, "feat/multi-ctx-test")
            self.assertEqual(res.action, "created")
            self.assertEqual(sorted(res.committed_inception_docs), sorted(uncommitted_docs))
            self.assertEqual(self._git(repo, "branch", "--show-current"), "feat/multi-ctx-test")
            self.assertEqual(self._git(repo, "status", "--porcelain"), "")
            self.assertEqual(self._git(repo, "rev-parse", "main"), main_sha)

    def test_err_preflight_ctx_01_excluded_subtrees_specs_and_non_md_adrs(self) -> None:
        dirty_cases = [
            ".scratch/demo/GLOSSARY.md",
            ".worktrees/wt-1/GLOSSARY.md",
            ".agents/plugins/agy-matt/GLOSSARY.md",
            "node_modules/pkg/GLOSSARY.md",
            "docs/specs/core/spec.md",
            "packages/auth/docs/specs/GLOSSARY.md",
            "docs/adr/script.py",
            "cooking/alpha/docs/adr/helper.sh",
        ]
        for rel in dirty_cases:
            with self.subTest(dirty_path=rel):
                with tempfile.TemporaryDirectory() as tmp:
                    repo = Path(tmp)
                    main_sha = self._init_repo(repo, with_domain_md=False)
                    target = repo / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("dirty\n", encoding="utf-8")

                    with self.assertRaises(SpecPreflightError) as ctx:
                        run_spec_preflight("dirty-guard-test", root_dir=repo)

                    self.assertEqual(ctx.exception.code, "ERR-BRANCH-DIRTY")
                    self.assertEqual(ctx.exception.exit_code, 1)
                    self.assertEqual(self._git(repo, "branch", "--show-current"), "main")
                    self.assertEqual(self._git(repo, "rev-parse", "main"), main_sha)
                    branches = self._git(repo, "branch", "--list", "feat/dirty-guard-test")
                    self.assertEqual(branches, "")
                    self.assertIn(rel, self._git(repo, "status", "--porcelain", "-uall"))

        unsafe_direct_inputs = [
            ".git/hooks/GLOSSARY.md",
            "",
            "a\x00b/GLOSSARY.md",
            "/abs/GLOSSARY.md",
            "C:\\repo\\GLOSSARY.md",
            "services//GLOSSARY.md",
        ]
        for rel in unsafe_direct_inputs:
            with self.subTest(unsafe_input=rel):
                self.assertFalse(_is_inception_doc(rel, []))

    def test_err_preflight_ctx_02_placeholder_safety_and_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            domain_md = repo / "docs" / "agents" / "domain.md"
            domain_md.parent.mkdir(parents=True, exist_ok=True)
            domain_md.write_text(
                "# Domain Layout\n"
                "- `services/<context>/DOMAIN-NOTES.md`\n"
                "- `src/<context>/docs/adr/`\n"
                "- `<any-dir>/`\n"
                "- `../outside/GLOSSARY.md`\n"
                "- `.agents/<plugin>/GLOSSARY.md`\n"
                "- `src/`\n"
                "- `./services/<context>/EXTRA.md`\n",
                encoding="utf-8",
            )

            extracted = _extract_custom_domain_paths(repo)
            self.assertEqual(
                extracted,
                [
                    "services/<context>/DOMAIN-NOTES.md",
                    "services/<context>/EXTRA.md",
                    "src/<context>/docs/adr/",
                ],
            )

            rejected_candidates = [
                "services/a/b/DOMAIN-NOTES.md",
                "services/../DOMAIN-NOTES.md",
                "services/./DOMAIN-NOTES.md",
                "src/orders/docs/adr/migrate.py",
                ".agents/custom/GLOSSARY.md",
                "src/README.md",
                "../outside/GLOSSARY.md",
                "outside/DOMAIN.md",
            ]
            for rel in rejected_candidates:
                with self.subTest(rejected=rel):
                    self.assertFalse(_is_inception_doc(rel, extracted))
            self.assertNotIn("outside/GLOSSARY.md", extracted)
            self.assertNotIn("../outside/GLOSSARY.md", extracted)

            for dirty_rel in (
                "services/a/b/DOMAIN-NOTES.md",
                "src/orders/docs/adr/migrate.py",
                "src/README.md",
            ):
                with self.subTest(preflight_dirty=dirty_rel):
                    with tempfile.TemporaryDirectory() as git_tmp:
                        git_repo = Path(git_tmp)
                        self._init_repo(git_repo, with_domain_md=False)
                        dm = git_repo / "docs" / "agents" / "domain.md"
                        dm.parent.mkdir(parents=True, exist_ok=True)
                        dm.write_text(domain_md.read_text(encoding="utf-8"), encoding="utf-8")
                        self._git(git_repo, "add", "docs/agents/domain.md")
                        self._git(git_repo, "commit", "-m", "docs: add domain map")

                        target = git_repo / dirty_rel
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text("dirty\n", encoding="utf-8")

                        with self.assertRaises(SpecPreflightError) as ctx:
                            run_spec_preflight("bad-template-test", root_dir=git_repo)
                        self.assertEqual(ctx.exception.code, "ERR-BRANCH-DIRTY")
                        self.assertEqual(ctx.exception.exit_code, 1)
                        self.assertEqual(self._git(git_repo, "branch", "--show-current"), "main")

    def test_edge_preflight_ctx_01_no_domain_md_renames_and_skill_doc_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self._init_repo(repo, with_domain_md=False)
            glossary = repo / "apps" / "trading" / "GLOSSARY.md"
            old_adr = repo / "apps" / "trading" / "docs" / "adr" / "0001-old.md"
            glossary.parent.mkdir(parents=True, exist_ok=True)
            old_adr.parent.mkdir(parents=True, exist_ok=True)
            glossary.write_text("# Trading Glossary\n", encoding="utf-8")
            old_adr.write_text("# ADR 0001\n", encoding="utf-8")
            self._git(repo, "add", "-A")
            self._git(repo, "commit", "-m", "docs: initial trading inception docs")
            main_sha = self._git(repo, "rev-parse", "HEAD")

            glossary.write_text("# Trading Glossary\n\n- Lot: trading unit\n", encoding="utf-8")
            self._git(
                repo,
                "mv",
                "apps/trading/docs/adr/0001-old.md",
                "apps/trading/docs/adr/0001-new.md",
            )

            res = run_spec_preflight("no-domain-md", root_dir=repo)
            self.assertTrue(res.ok)
            self.assertEqual(res.branch, "feat/no-domain-md")
            self.assertEqual(self._git(repo, "branch", "--show-current"), "feat/no-domain-md")
            self.assertEqual(self._git(repo, "status", "--porcelain"), "")
            self.assertEqual(self._git(repo, "rev-parse", "main"), main_sha)

        skill_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        skill_text = skill_path.read_text(encoding="utf-8")
        parts = skill_text.split("---", 2)
        body = parts[2] if len(parts) == 3 else skill_text
        self.assertLessEqual(len(body.encode("utf-8")), 24000)

        step1_section = skill_text.split("### Step 2:", 1)[0]
        for token in (
            "**/GLOSSARY.md",
            "**/GLOSSARY-MAP.md",
            "**/CONTEXT.md",
            "**/docs/adr/*.md",
            "<placeholder>",
            ".scratch/",
            ".worktrees/",
            ".agents/",
            "node_modules/",
            "docs/specs/",
        ):
            self.assertIn(token, step1_section)

    def test_sec_01_mixed_case_excluded_inception_subtrees_rejected(self) -> None:
        from scripts.agy_matt.spec import _compile_custom_domain_pattern, _is_inception_doc

        for blocked_path in (
            ".SCRATCH/feat/GLOSSARY.md",
            ".Agents/plugin/CONTEXT.md",
            "DOCS/SPECS/domain/docs/adr/0001.md",
            ".GIT/GLOSSARY.md",
            "NODE_MODULES/pkg/GLOSSARY.md",
            ".WORKTREES/w/CONTEXT.md",
        ):
            self.assertFalse(_is_inception_doc(blocked_path, []), f"Expected blocked: {blocked_path}")
            self.assertIsNone(_compile_custom_domain_pattern(blocked_path), f"Expected rejected pattern: {blocked_path}")

    def test_sec_03_adjacent_placeholders_rejected_in_custom_domain_pattern(self) -> None:
        from scripts.agy_matt.spec import _compile_custom_domain_pattern

        self.assertIsNone(_compile_custom_domain_pattern("docs/<a><b>.md"))
        self.assertIsNone(_compile_custom_domain_pattern("src/<a><b><c><d><e>.md"))
        self.assertIsNotNone(_compile_custom_domain_pattern("packages/<org>-<pkg>/GLOSSARY.md"))


if __name__ == "__main__":
    unittest.main()
