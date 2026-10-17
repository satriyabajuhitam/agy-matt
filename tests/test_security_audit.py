"""
Unit tests for Track 7: Semantic Defense-in-Depth & Pre-PR Security Gate.
Validates agents/security-auditor.md manifest, threat vectors, severity rubric,
remediation diff requirements, and output artifact path conventions.
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestSecurityAuditorAgent(unittest.TestCase):
    def setUp(self):
        self.agent_file = REPO_ROOT / "agents" / "security-auditor.md"

    def test_security_auditor_file_exists(self):
        """Ticket 01 AC: agents/security-auditor.md must exist."""
        self.assertTrue(
            self.agent_file.is_file(),
            f"Missing subagent manifest: {self.agent_file}",
        )

    def test_security_auditor_frontmatter(self):
        """Ticket 01 AC: Frontmatter must declare valid name, description, tools, and model."""
        content = self.agent_file.read_text(encoding="utf-8")
        self.assertTrue(content.startswith("---"), "Must start with YAML frontmatter delimiter '---'")

        parts = content.split("---", 2)
        self.assertGreaterEqual(len(parts), 3, "Frontmatter must have opening and closing '---'")
        frontmatter = parts[1]

        # Name must be security-auditor
        self.assertRegex(frontmatter, r"name:\s*security-auditor", "Frontmatter must declare 'name: security-auditor'")

        # Tools must declare read-only inspection tools
        self.assertIn("tools:", frontmatter)
        self.assertIn("- view_file", frontmatter)
        self.assertIn("- send_message", frontmatter)

        # Must not include code-modifying tools like replace_file_content
        self.assertNotIn("- replace_file_content", frontmatter, "Security auditor must remain read-only on project code")

        # Subagent flag
        self.assertIn("subagent: true", frontmatter)

    def test_security_auditor_threat_vectors(self):
        """Ticket 01 AC: Prompt must codify all 5 Full-Stack Threat Vectors with AST/code pattern examples."""
        content = self.agent_file.read_text(encoding="utf-8")

        # Vector 1: Tenancy & BOLA/IDOR
        self.assertTrue(
            any(t in content for t in ["Tenancy", "BOLA", "IDOR", "tenantId", "session.userId"]),
            "Must codify Tenancy & BOLA/IDOR vector",
        )

        # Vector 2: Unauthenticated Server Actions
        self.assertTrue(
            any(t in content for t in ["'use server'", "Server Action", "unauthenticated", "Server Actions"]),
            "Must codify Unauthenticated Server Actions vector",
        )

        # Vector 3: Boundary Input Validation
        self.assertTrue(
            any(t in content for t in ["Boundary Input Validation", "Zod", "Valibot", "schema"]),
            "Must codify Boundary Input Validation vector",
        )

        # Vector 4: Mass Assignment Prevention
        self.assertTrue(
            any(t in content for t in ["Mass Assignment", "spread", "allowlist", "..."]),
            "Must codify Mass Assignment Prevention vector",
        )

        # Vector 5: Client Secret Exposure
        self.assertTrue(
            any(t in content for t in ["Client Secret Exposure", "'use client'", "STRIPE_SECRET", "DATABASE_URL"]),
            "Must codify Client Secret Exposure vector",
        )

    def test_security_auditor_severity_rubric(self):
        """Ticket 01 AC: Strict severity rubric defined (Critical, High, Medium, Low)."""
        content = self.agent_file.read_text(encoding="utf-8")

        self.assertIn("Critical", content)
        self.assertIn("High", content)
        self.assertIn("Medium", content)
        self.assertIn("Low", content)

        # Critical definitions
        self.assertTrue(
            any(t in content.lower() for t in ["remote execution", "idor", "secret leak", "data compromise"]),
            "Critical tier must cover remote execution, direct IDOR, or secret leaks",
        )

        # High definitions
        self.assertTrue(
            any(t in content.lower() for t in ["unauthenticated server action", "mass assignment"]),
            "High tier must cover unauthenticated server actions or unvalidated mass assignment",
        )

    def test_security_auditor_remediation_diffs_and_artifact_path(self):
        """Ticket 01 AC: Remediation patch diffs required for Critical/High, and output artifact path specified."""
        content = self.agent_file.read_text(encoding="utf-8")

        # Remediation patch diff mandate
        self.assertTrue(
            any(t in content for t in ["remediation patch", "remediation diff", "patch diff", "Remediation"]),
            "Must mandate remediation diff generation for Critical/High findings",
        )

        # Output artifact path convention
        self.assertIn(".scratch/security/audit-", content, "Must declare output artifact path convention .scratch/security/audit-<sha>.md")


if __name__ == "__main__":
    unittest.main()
