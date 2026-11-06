#!/usr/bin/env python3
"""
Unit tests for Ticket 10: Polyglot Threat Vector Matrix in Security Auditor & Code Reviewer Prompts.
Validates scenarios [SEC-POLY-01] through [SEC-POLY-05], [ERR-SEC-POLY-01], [ERR-SEC-POLY-02],
[EDGE-SEC-POLY-01], and [EDGE-SEC-POLY-02].
"""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestPolyglotThreatVectorMatrix(unittest.TestCase):
    def setUp(self) -> None:
        self.security_auditor_path = REPO_ROOT / "agents" / "security-auditor.md"
        self.code_reviewer_path = REPO_ROOT / "agents" / "code-reviewer.md"
        self.assertTrue(self.security_auditor_path.exists(), "agents/security-auditor.md must exist")
        self.assertTrue(self.code_reviewer_path.exists(), "agents/code-reviewer.md must exist")
        self.auditor_text = self.security_auditor_path.read_text(encoding="utf-8")
        self.reviewer_text = self.code_reviewer_path.read_text(encoding="utf-8")

    def test_sec_poly_01_tenancy_and_bola_idor_across_all_four_languages(self) -> None:
        """[SEC-POLY-01]: Tenancy & BOLA/IDOR evaluation across TS, Python, Go, and Rust."""
        text = self.auditor_text
        self.assertIn("BOLA", text)
        self.assertIn("IDOR", text)

        # TypeScript ORM coverage
        self.assertTrue("Prisma" in text or "Drizzle" in text, "Must reference Prisma/Drizzle in TS")
        # Python ORM coverage
        self.assertTrue("SQLAlchemy" in text or "Django" in text, "Must reference SQLAlchemy/Django in Python")
        # Go ORM/query coverage
        self.assertTrue("GORM" in text or "sqlc" in text, "Must reference GORM/sqlc in Go")
        # Rust ORM/query coverage
        self.assertTrue("SQLx" in text or "Diesel" in text, "Must reference SQLx/Diesel in Rust")

        # Invariant & severity
        self.assertIn("tenant", text.lower())
        self.assertIn("Critical", text)

    def test_sec_poly_02_unauthenticated_boundary_endpoints_across_frameworks(self) -> None:
        """[SEC-POLY-02]: Unauthenticated boundary endpoint detection across TS, Python, Go, Rust."""
        text = self.auditor_text

        # TypeScript Next.js Server Actions
        self.assertTrue("Server Action" in text or "'use server'" in text)
        # Python FastAPI / Flask
        self.assertTrue("FastAPI" in text or "Flask" in text, "Must reference FastAPI/Flask in Python")
        # Go Gin / Echo
        self.assertTrue("Gin" in text or "Echo" in text, "Must reference Gin/Echo in Go")
        # Rust Axum / Actix
        self.assertTrue("Axum" in text or "Actix" in text, "Must reference Axum/Actix in Rust")

        # Severity requirement: High severity rating
        self.assertIn("High", text)

    def test_sec_poly_03_boundary_schema_validation_across_ecosystems(self) -> None:
        """[SEC-POLY-03]: Boundary schema validation across Zod, Pydantic v2, Go validator, and Serde."""
        text = self.auditor_text
        self.assertTrue("Zod" in text or "Valibot" in text)
        self.assertIn("Pydantic", text)
        self.assertTrue("validator" in text or "go-playground" in text)
        self.assertIn("Serde", text)

    def test_sec_poly_04_mass_assignment_prevention_across_ecosystems(self) -> None:
        """[SEC-POLY-04]: Polyglot mass assignment prevention."""
        text = self.auditor_text
        self.assertIn("Mass Assignment", text)
        # Unpacking / spread checks across ecosystems
        self.assertTrue("..." in text or "spread" in text or "Object.assign" in text)
        self.assertTrue("**kwargs" in text or "model_dump" in text or "unpack" in text)
        self.assertTrue("Unmarshal" in text or "struct" in text or "binding" in text)

    def test_sec_poly_05_client_secret_exposure_detection(self) -> None:
        """[SEC-POLY-05]: Polyglot client secret and credential exposure detection."""
        text = self.auditor_text
        self.assertTrue("Secret" in text and "Exposure" in text)
        self.assertTrue("process.env" in text or "'use client'" in text)
        self.assertTrue("os.environ" in text or "settings" in text or "template" in text)

    def test_edge_sec_poly_01_architectural_exemption_comment(self) -> None:
        """[EDGE-SEC-POLY-01]: Legitimate public endpoint recognition via explicit architectural annotation."""
        text = self.auditor_text
        self.assertTrue(
            "exemption" in text.lower() or "public endpoint" in text.lower(),
            "Must document architectural exemption for legitimate unauthenticated endpoints",
        )

    def test_edge_sec_poly_02_multi_language_changeset_without_cross_contamination(self) -> None:
        """[EDGE-SEC-POLY-02]: Multi-language changeset audit integrity without heuristic cross-contamination."""
        text = self.auditor_text
        self.assertTrue(
            "cross-contamination" in text.lower() or "per-language" in text.lower() or "ecosystem heuristics" in text.lower() or "multi-language" in text.lower(),
            "Must mandate evaluating files against respective language heuristics without cross-contamination",
        )

    def test_err_sec_poly_01_blocking_gate_on_polyglot_violations(self) -> None:
        """[ERR-SEC-POLY-01]: Auditor blocking gate on polyglot security findings."""
        text = self.auditor_text
        self.assertTrue(
            "FAIL" in text or "BLOCKED" in text,
            "Auditor must produce FAIL or BLOCKED verdict on Critical/High violations",
        )
        self.assertIn("Critical", text)
        self.assertIn("High", text)

    def test_err_sec_poly_02_empty_or_malformed_diff_handling(self) -> None:
        """[ERR-SEC-POLY-02]: Empty or malformed diff input handling."""
        text = self.auditor_text
        self.assertTrue(
            "empty" in text.lower() or "malformed" in text.lower() or "no reviewable code changes" in text.lower(),
            "Must handle empty or malformed diffs without emitting false-green PASS",
        )

    def test_code_reviewer_axis_a_polyglot_threat_checks(self) -> None:
        """Verify code-reviewer Axis A references polyglot security threats."""
        text = self.reviewer_text
        self.assertIn("Axis A", text)
        self.assertTrue(
            "security" in text.lower() or "threat" in text.lower() or "idor" in text.lower() or "bola" in text.lower(),
            "Axis A must reference security threat checks",
        )
        self.assertTrue(
            "pydantic" in text.lower() or "serde" in text.lower() or "polyglot" in text.lower(),
            "Axis A must reference polyglot validation standards",
        )
        # Verify 5 threat vectors awareness in Axis A
        self.assertTrue(
            "tenancy" in text.lower() or "idor" in text.lower() or "bola" in text.lower(),
            "Axis A must check tenancy/IDOR",
        )
        self.assertTrue(
            "unauthenticated" in text.lower() or "server action" in text.lower() or "route" in text.lower(),
            "Axis A must check unauthenticated boundary endpoints",
        )
        self.assertTrue(
            "mass assignment" in text.lower() or "allowlist" in text.lower() or "unpack" in text.lower(),
            "Axis A must check mass assignment",
        )
        self.assertTrue(
            "secret" in text.lower() or "credential" in text.lower(),
            "Axis A must check secret/credential exposure",
        )


if __name__ == "__main__":
    unittest.main()
