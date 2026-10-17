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


class TestSecurityAuditSkill(unittest.TestCase):
    def setUp(self):
        self.skill_file = REPO_ROOT / "skills" / "security-audit" / "SKILL.md"
        self.template_file = REPO_ROOT / "skills" / "security-audit" / "resources" / "audit-report-template.md"

    def test_security_audit_skill_file_exists(self):
        """Ticket 02 AC: skills/security-audit/SKILL.md must exist."""
        self.assertTrue(
            self.skill_file.is_file(),
            f"Missing skill runbook: {self.skill_file}",
        )

    def test_security_audit_skill_frontmatter(self):
        """Ticket 02 AC: Frontmatter must declare valid name and description."""
        self.assertTrue(self.skill_file.is_file(), "Skill file must exist")
        content = self.skill_file.read_text(encoding="utf-8")
        self.assertTrue(content.startswith("---"), "Must start with frontmatter delimiter")

        parts = content.split("---", 2)
        self.assertGreaterEqual(len(parts), 3, "Frontmatter must be closed")
        frontmatter = parts[1]

        self.assertRegex(frontmatter, r"name:\s*security-audit", "Frontmatter must declare 'name: security-audit'")
        self.assertRegex(frontmatter, r"description:\s*", "Frontmatter must declare description")

    def test_security_audit_skill_cli_options(self):
        """Ticket 02 AC: CLI options (--staged, --branch, --all) must be documented in runbook."""
        self.assertTrue(self.skill_file.is_file(), "Skill file must exist")
        content = self.skill_file.read_text(encoding="utf-8")

        self.assertIn("--staged", content, "Must document --staged scoping option")
        self.assertIn("--branch", content, "Must document --branch scoping option")
        self.assertIn("--all", content, "Must document --all scoping option")

    def test_security_audit_skill_phase_boundaries_and_recommend_and_stop(self):
        """Ticket 02 AC: Clear phase boundaries and Recommend-and-Stop invariant."""
        self.assertTrue(self.skill_file.is_file(), "Skill file must exist")
        content = self.skill_file.read_text(encoding="utf-8")

        self.assertTrue(
            any(t in content for t in ["Recommend and Stop", "Recommend-and-Stop", "Recommend & Stop"]),
            "Must enforce Recommend-and-Stop operational invariant",
        )
        self.assertIn("Phase Boundaries", content, "Must define clear phase boundaries")

    def test_security_audit_report_template_exists_and_structure(self):
        """Ticket 02 AC: audit-report-template.md must exist with standard structure."""
        self.assertTrue(
            self.template_file.is_file(),
            f"Missing audit report template: {self.template_file}",
        )
        content = self.template_file.read_text(encoding="utf-8")

        self.assertIn("Executive", content, "Template must include Executive Summary")
        self.assertIn("Threat Matrix", content, "Template must include Threat Matrix table")
        self.assertTrue(
            any(t in content for t in ["Vulnerability Findings", "Code Evidence", "Detailed Findings"]),
            "Template must include detailed findings / code evidence hunks",
        )
        self.assertTrue(
            any(t in content for t in ["Remediation Patch", "Remediation Diff", "Remediation Patches"]),
            "Template must include remediation diff sections",
        )
        self.assertIn(".scratch/security/audit-", content, "Template must document .scratch/security/audit-<sha>.md convention")

    def test_security_audit_standalone_and_response_instructions(self):
        """Ticket 02 AC: Instructions for standalone on-demand execution and responding to findings."""
        self.assertTrue(self.skill_file.is_file(), "Skill file must exist")
        content = self.skill_file.read_text(encoding="utf-8")

        self.assertTrue(
            any(t in content for t in ["Standalone", "On-Demand", "on-demand"]),
            "Must provide standalone / on-demand usage instructions",
        )
        self.assertTrue(
            any(t in content for t in ["Responding to Findings", "Response Protocol", "Remediation"]),
            "Must provide instructions for responding to findings",
        )


class TestTriggerHOrchestration(unittest.TestCase):
    def setUp(self):
        self.rules_file = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.pr_skill_file = REPO_ROOT / "skills" / "pr" / "SKILL.md"
        self.ask_matt_file = REPO_ROOT / "skills" / "ask-matt" / "SKILL.md"
        self.phase_boundaries_file = (
            REPO_ROOT / "skills" / "ask-matt" / "references" / "PHASE-BOUNDARIES.md"
        )

    def test_subagent_orchestration_trigger_h_codified(self):
        """Ticket 03 AC: rules/subagent-orchestration.md codified with Trigger H (Detection, Actions, Globs)."""
        content = self.rules_file.read_text(encoding="utf-8")

        # Must define Trigger H
        self.assertIn("Trigger H", content, "Must declare Trigger H in subagent-orchestration.md")
        self.assertIn("security-auditor", content, "Trigger H must dispatch security-auditor subagent")

        # Must specify public attack surface detection globs
        self.assertIn("**/api/**", content)
        self.assertIn("**/routes/**", content)
        self.assertIn("**/server-actions/**", content)
        self.assertIn("**/*.action.ts", content)
        self.assertIn("**/middleware.ts", content)
        self.assertIn("**/auth/**", content)
        self.assertIn("'use server'", content)

        # Must mandate Workspace: 'inherit'
        self.assertIn('"inherit"', content)

    def test_subagent_orchestration_trigger_count(self):
        """Ticket 03 AC: Update orchestration rules to reference 8-subagent suite and 8 triggers."""
        content = self.rules_file.read_text(encoding="utf-8")
        self.assertIn("8-subagent suite", content, "Must reference 8-subagent suite")
        self.assertTrue(
            any(t in content for t in ["8 Automatic Delegation Triggers", "8 Delegation Triggers"]),
            "Must reference 8 Automatic Delegation Triggers",
        )

    def test_pr_skill_trigger_h_and_severity_gate(self):
        """Ticket 03 AC: skills/pr/SKILL.md updated with Step 2 Trigger H inspection and severity gates."""
        content = self.pr_skill_file.read_text(encoding="utf-8")

        # Step 2 / Trigger H gate
        self.assertTrue(
            any(t in content for t in ["Trigger H", "Attack Surface Security Gate", "Security Gate"]),
            "PR skill must include Trigger H / Pre-PR Attack Surface Security Gate",
        )
        self.assertIn("security-auditor", content, "PR skill must dispatch security-auditor subagent")
        self.assertIn(".scratch/security/audit-", content, "PR skill must await .scratch/security/audit-<sha>.md")

        # Non-attack surface bypass with zero overhead
        self.assertTrue(
            any(t in content.lower() for t in ["bypass", "zero overhead", "non-security"]),
            "PR skill must specify non-attack surface bypass with zero overhead",
        )

        # Critical / High blocking gate
        self.assertTrue(
            any(t in content for t in ["Critical", "High"]),
            "PR skill must define Critical / High severity handling",
        )
        self.assertTrue(
            any(t in content.lower() for t in ["halt", "block", "remediation diff", "remediation patch"]),
            "PR skill must enforce blocking gate with remediation diffs for Critical/High",
        )

        # Medium / Low advisory pass
        self.assertTrue(
            any(t in content for t in ["Medium", "Low"]),
            "PR skill must define Medium / Low severity handling",
        )
        self.assertTrue(
            any(t in content for t in ["Merge Danger", "Blast Radius"]),
            "PR skill must append Medium/Low advisory findings to Merge Danger / Blast Radius",
        )

    def test_ask_matt_skill_registered_security_audit(self):
        """Ticket 03 AC: skills/ask-matt/SKILL.md updated with 25 skills and /security-audit."""
        content = self.ask_matt_file.read_text(encoding="utf-8")

        self.assertTrue(
            any(t in content for t in ["25-skill", "25 Skills", "25 skills"]),
            "ask-matt must reference 25 skills ecosystem",
        )
        self.assertIn("/security-audit", content, "ask-matt must route /security-audit")
        self.assertIn("Engineering Operations", content, "security-audit must be under Engineering Operations")

    def test_phase_boundaries_security_audit_transition(self):
        """Ticket 03 AC: PHASE-BOUNDARIES.md updated with /security-audit under Specialized Transitions."""
        content = self.phase_boundaries_file.read_text(encoding="utf-8")

        self.assertIn("/security-audit", content, "PHASE-BOUNDARIES.md must register /security-audit")
        self.assertTrue(
            any(t in content for t in ["Recommend and Stop", "Trigger H", "Attack Surface"]),
            "PHASE-BOUNDARIES.md must document operational boundary behavior for security audit",
        )

    def test_attack_surface_matcher_logic(self):
        """Ticket 03 AC: Attack surface matching logic correctly isolates sensitive files."""
        patterns = [
            r"(^|/)api(/.*|$)",
            r"(^|/)routes(/.*|$)",
            r"(^|/)server-actions(/.*|$)",
            r".*\.action\.ts$",
            r"(^|/)middleware\.ts$",
            r"(^|/)auth(/.*|$)",
        ]

        def is_attack_surface(path: str, file_content: str = "") -> bool:
            if "'use server'" in file_content or '"use server"' in file_content:
                return True
            for pat in patterns:
                if re.search(pat, path):
                    return True
            return False

        # Positive matches
        self.assertTrue(is_attack_surface("src/api/users.ts"))
        self.assertTrue(is_attack_surface("app/routes/admin.ts"))
        self.assertTrue(is_attack_surface("src/server-actions/order.ts"))
        self.assertTrue(is_attack_surface("actions/checkout.action.ts"))
        self.assertTrue(is_attack_surface("src/middleware.ts"))
        self.assertTrue(is_attack_surface("middleware.ts"))
        self.assertTrue(is_attack_surface("lib/auth/session.ts"))
        self.assertTrue(is_attack_surface("components/Cart.tsx", "'use server'\nexport async function checkout() {}"))

        # Negative matches (bypass with zero overhead)
        self.assertFalse(is_attack_surface("styles/main.css"))
        self.assertFalse(is_attack_surface("docs/readme.md"))
        self.assertFalse(is_attack_surface("tests/unit.test.ts"))
        self.assertFalse(is_attack_surface("components/Button.tsx", "export function Button() { return <button/> }"))


if __name__ == "__main__":
    unittest.main()
