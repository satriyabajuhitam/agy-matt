"""
Unit tests for Track 7: Semantic Defense-in-Depth & Pre-PR Security Gate.
Validates agents/security-auditor.md manifest, threat vectors, severity rubric,
remediation diff requirements, and output artifact path conventions.
"""

import json
import re
import unittest
from dataclasses import dataclass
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


@dataclass
class SecurityFinding:
    id: str
    vector: str
    severity: str  # "Critical", "High", "Medium", "Low"
    file_path: str
    line: int
    rule_id: str
    summary: str
    code_hunk: str = ""
    remediation_diff: str = ""


@dataclass
class AuditResult:
    status: str  # "BLOCKED", "ADVISORY", "CLEAN"
    findings: list[SecurityFinding]
    remediation_required: bool
    blast_radius_summary: str = ""


class SemanticSecurityAnalyzer:
    """
    Zero-dependency semantic security analyzer evaluating TypeScript / Next.js code
    against the 5 Full-Stack Threat Vectors and Trigger H attack surface detection.
    """

    ATTACK_SURFACE_PATTERNS: tuple[str, ...] = (
        r"(^|/)api(/.*|$)",
        r"(^|/)routes(/.*|$)",
        r"(^|/)server-actions(/.*|$)",
        r".*\.action\.ts$",
        r"(^|/)middleware\.ts$",
        r"(^|/)auth(/.*|$)",
    )

    @classmethod
    def is_attack_surface(cls, file_path: str, content: str = "") -> bool:
        if "'use server'" in content or '"use server"' in content:
            return True
        for pat in cls.ATTACK_SURFACE_PATTERNS:
            if re.search(pat, file_path):
                return True
        return False

    @classmethod
    def audit_tenancy(cls, file_path: str, content: str) -> list[SecurityFinding]:
        """Vector 1: Detects database mutations lacking tenant/user scoping."""
        findings: list[SecurityFinding] = []
        mutation_pattern = re.compile(
            r"(?:db|prisma)\.[a-zA-Z0-9_]+\.(update|delete|upsert|updateMany|deleteMany)\s*\(\s*\{",
            re.MULTILINE,
        )
        for m in mutation_pattern.finditer(content):
            call_start = m.start()
            line_no = content[:call_start].count("\n") + 1
            snippet = content[call_start : call_start + 600]
            where_match = re.search(r"where:\s*\{([^}]+)\}", snippet)
            if where_match:
                where_clause = where_match.group(1)
                # Check for tenant/user isolation identifiers
                if not re.search(r"\b(tenantId|userId|orgId|accountId)\b", where_clause):
                    finding_id = f"SEC-TENANCY-{len(findings) + 1:02d}"
                    remediation = (
                        f"--- a/{file_path}\n"
                        f"+++ b/{file_path}\n"
                        f"@@ -{line_no},3 +{line_no},4 @@\n"
                        f"   where: {{\n"
                        f"+    tenantId: session.tenantId,\n"
                        f"     id,\n"
                        f"   }}"
                    )
                    findings.append(
                        SecurityFinding(
                            id=finding_id,
                            vector="Tenancy & BOLA/IDOR",
                            severity="Critical",
                            file_path=file_path,
                            line=line_no,
                            rule_id="tenancy-isolation-missing",
                            summary="Database mutation lacks tenant or authenticated user scoping predicate in 'where' clause",
                            code_hunk=snippet[:200],
                            remediation_diff=remediation,
                        )
                    )
        return findings

    @classmethod
    def audit_server_actions(cls, file_path: str, content: str) -> list[SecurityFinding]:
        """Vector 2: Detects exported Server Actions executing without caller authentication."""
        findings: list[SecurityFinding] = []
        if "'use server'" not in content and '"use server"' not in content:
            return findings

        # Find exported async functions
        action_pattern = re.compile(
            r"export\s+(?:async\s+function\s+([a-zA-Z0-9_]+)|const\s+([a-zA-Z0-9_]+)\s*=\s*async)",
            re.MULTILINE,
        )
        for m in action_pattern.finditer(content):
            func_name = m.group(1) or m.group(2) or "anonymousAction"
            action_start = m.start()
            line_no = content[:action_start].count("\n") + 1
            body_snippet = content[action_start : action_start + 800]

            # Verify presence of session/auth checks
            if not re.search(
                r"\b(auth|getSession|currentUser|verifySession|requireAuth|getServerSession)\s*\(",
                body_snippet,
            ):
                finding_id = f"SEC-ACTION-{len(findings) + 1:02d}"
                remediation = (
                    f"--- a/{file_path}\n"
                    f"+++ b/{file_path}\n"
                    f"@@ -{line_no},3 +{line_no},6 @@\n"
                    f" export async function {func_name}() {{\n"
                    f"+  const session = await auth();\n"
                    f"+  if (!session) throw new Error('Unauthorized');\n"
                    f"   // verified logic\n"
                    f" }}"
                )
                findings.append(
                    SecurityFinding(
                        id=finding_id,
                        vector="Unauthenticated Server Actions",
                        severity="High",
                        file_path=file_path,
                        line=line_no,
                        rule_id="unauthenticated-server-action",
                        summary=f"Exported Server Action '{func_name}' does not authenticate caller before executing business logic",
                        code_hunk=body_snippet[:200],
                        remediation_diff=remediation,
                    )
                )
        return findings

    @classmethod
    def audit_input_boundaries(cls, file_path: str, content: str) -> list[SecurityFinding]:
        """Vector 3: Detects request payloads consumed without boundary schema validation (Zod/Valibot)."""
        findings: list[SecurityFinding] = []
        body_pattern = re.compile(r"(?:await\s+req\.json\(\)|request\.json\(\)|\breq\.body\b)")
        m = body_pattern.search(content)
        if m:
            # Check if schema parse is called
            if not re.search(r"\b(parse|safeParse|validate)\s*\(", content):
                line_no = content[: m.start()].count("\n") + 1
                finding_id = f"SEC-BOUNDARY-{len(findings) + 1:02d}"
                remediation = (
                    f"--- a/{file_path}\n"
                    f"+++ b/{file_path}\n"
                    f"@@ -{line_no},2 +{line_no},3 @@\n"
                    f"   const body = await req.json();\n"
                    f"+  const data = RequestSchema.parse(body);\n"
                )
                findings.append(
                    SecurityFinding(
                        id=finding_id,
                        vector="Boundary Input Validation",
                        severity="High",
                        file_path=file_path,
                        line=line_no,
                        rule_id="unvalidated-boundary-input",
                        summary="Request body consumed without runtime schema parsing (Zod/Valibot)",
                        code_hunk=content[m.start() : m.start() + 200],
                        remediation_diff=remediation,
                    )
                )
        return findings

    @classmethod
    def audit_mass_assignment(cls, file_path: str, content: str) -> list[SecurityFinding]:
        """Vector 4: Detects raw object spreads into ORM mutation data fields."""
        findings: list[SecurityFinding] = []
        spread_pattern = re.compile(
            r"data:\s*\{\s*\.\.\.(?:req\.body|body|input|payload|params)\s*\}",
            re.MULTILINE,
        )
        for m in spread_pattern.finditer(content):
            line_no = content[: m.start()].count("\n") + 1
            finding_id = f"SEC-MASS-{len(findings) + 1:02d}"
            remediation = (
                f"--- a/{file_path}\n"
                f"+++ b/{file_path}\n"
                f"@@ -{line_no},3 +{line_no},4 @@\n"
                f"-  data: {{ ...input }},\n"
                f"+  data: {{ title: input.title, description: input.description }},"
            )
            findings.append(
                SecurityFinding(
                    id=finding_id,
                    vector="Mass Assignment Prevention",
                    severity="High",
                    file_path=file_path,
                    line=line_no,
                    rule_id="raw-object-spread-mass-assignment",
                    summary="Raw request object spread directly into ORM data property without explicit field allowlist",
                    code_hunk=content[m.start() : m.start() + 150],
                    remediation_diff=remediation,
                )
            )
        return findings

    @classmethod
    def audit_client_secret_exposure(cls, file_path: str, content: str) -> list[SecurityFinding]:
        """Vector 5: Detects private server secrets accessed in client components ('use client')."""
        findings: list[SecurityFinding] = []
        if not re.search(r"^\s*['\"]use client['\"];?", content, re.MULTILINE):
            return findings

        secret_pattern = re.compile(
            r"process\.env\.(?!NEXT_PUBLIC_|PUBLIC_)([A-Z0-9_]*(?:SECRET|KEY|PASSWORD|TOKEN|DATABASE|URL|PRIVATE|CREDENTIAL)[A-Z0-9_]*)",
            re.MULTILINE,
        )
        for m in secret_pattern.finditer(content):
            var_name = m.group(1)
            line_no = content[: m.start()].count("\n") + 1
            finding_id = f"SEC-LEAK-{len(findings) + 1:02d}"
            remediation = (
                f"--- a/{file_path}\n"
                f"+++ b/{file_path}\n"
                f"@@ -{line_no},1 +{line_no},1 @@\n"
                f"-  const secret = process.env.{var_name};\n"
                f"+  // Move server secrets to dedicated Server Actions or API routes"
            )
            findings.append(
                SecurityFinding(
                    id=finding_id,
                    vector="Client Secret Exposure",
                    severity="Critical",
                    file_path=file_path,
                    line=line_no,
                    rule_id="client-secret-leak",
                    summary=f"Server secret 'process.env.{var_name}' accessed inside client component ('use client')",
                    code_hunk=content[m.start() : m.start() + 120],
                    remediation_diff=remediation,
                )
            )
        return findings

    @classmethod
    def audit_file(cls, file_path: str, content: str) -> list[SecurityFinding]:
        """Runs all 5 threat audit vectors against a single file."""
        findings: list[SecurityFinding] = []
        findings.extend(cls.audit_tenancy(file_path, content))
        findings.extend(cls.audit_server_actions(file_path, content))
        findings.extend(cls.audit_input_boundaries(file_path, content))
        findings.extend(cls.audit_mass_assignment(file_path, content))
        findings.extend(cls.audit_client_secret_exposure(file_path, content))
        return findings

    @classmethod
    def evaluate_severity_gate(cls, findings: list[SecurityFinding]) -> AuditResult:
        """Enforces the PR severity gate policy: Critical/High blocks PR, Medium/Low is advisory."""
        has_blocking = any(f.severity in ("Critical", "High") for f in findings)
        if has_blocking:
            diff_sections = [
                f"### Remediation for {f.id} ({f.severity})\n```diff\n{f.remediation_diff}\n```"
                for f in findings
                if f.remediation_diff
            ]
            summary = (
                f"BLOCKED: Audit identified {len(findings)} vulnerability finding(s) with Critical or High severity.\n"
                f"Remediation patches must be applied before PR generation can proceed.\n\n"
                + "\n\n".join(diff_sections)
            )
            return AuditResult(
                status="BLOCKED",
                findings=findings,
                remediation_required=True,
                blast_radius_summary=summary,
            )
        elif findings:
            advisory_lines = [
                f"- **[{f.severity}]** `{f.file_path}:{f.line}` ({f.vector}): {f.summary}"
                for f in findings
            ]
            summary = (
                "### Pre-PR Security Advisory\n"
                "The following non-blocking security items were noted during semantic review:\n"
                + "\n".join(advisory_lines)
            )
            return AuditResult(
                status="ADVISORY",
                findings=findings,
                remediation_required=False,
                blast_radius_summary=summary,
            )
        else:
            return AuditResult(
                status="CLEAN",
                findings=[],
                remediation_required=False,
                blast_radius_summary="No attack surface vulnerabilities detected.",
            )

    @classmethod
    def parse_audit_report(cls, markdown_text: str) -> list[SecurityFinding]:
        """Parses a generated audit report markdown artifact (.scratch/security/audit-<sha>.md)."""
        findings: list[SecurityFinding] = []
        # Parse threat matrix table rows: | ID | Vector | Severity | Location | Summary |
        row_pattern = re.compile(
            r"\|\s*([A-Z0-9-]+)\s*\|\s*([^|]+)\s*\|\s*(Critical|High|Medium|Low)\s*\|\s*([^|:]+):(\d+)\s*\|\s*([^|]+)\|"
        )
        for m in row_pattern.finditer(markdown_text):
            f_id = m.group(1).strip()
            vector = m.group(2).strip()
            severity = m.group(3).strip()
            file_path = m.group(4).strip()
            line = int(m.group(5).strip())
            summary = m.group(6).strip()
            findings.append(
                SecurityFinding(
                    id=f_id,
                    vector=vector,
                    severity=severity,
                    file_path=file_path,
                    line=line,
                    rule_id=f_id.lower(),
                    summary=summary,
                )
            )
        return findings


class TestThreatVector1TenancyIDOR(unittest.TestCase):
    """Verifies Vector 1: Tenancy & BOLA/IDOR isolation."""

    def test_detects_mutation_lacking_tenant_filter(self):
        code = """
        export async function updateInvoice(req: Request) {
            const { id, amount } = req.params;
            return await db.invoice.update({
                where: { id },
                data: { amount },
            });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_tenancy("src/api/invoice.ts", code)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "Critical")
        self.assertEqual(findings[0].vector, "Tenancy & BOLA/IDOR")
        self.assertIn("tenantId", findings[0].remediation_diff)

    def test_passes_mutation_with_explicit_tenant_id(self):
        code = """
        export async function updateInvoice(req: Request) {
            const { id, amount } = req.params;
            return await db.invoice.update({
                where: { id, tenantId: session.tenantId },
                data: { amount },
            });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_tenancy("src/api/invoice.ts", code)
        self.assertEqual(len(findings), 0)

    def test_passes_mutation_with_session_user_id(self):
        code = """
        export async function cancelOrder(orderId: string, session: Session) {
            return await prisma.order.delete({
                where: { id: orderId, userId: session.userId },
            });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_tenancy("src/actions/order.ts", code)
        self.assertEqual(len(findings), 0)

    def test_ignores_non_mutation_read_queries(self):
        code = """
        export async function getPublicProfile(id: string) {
            return await db.profile.findUnique({
                where: { id },
            });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_tenancy("src/api/profile.ts", code)
        self.assertEqual(len(findings), 0)


class TestThreatVector2ServerActions(unittest.TestCase):
    """Verifies Vector 2: Unauthenticated Server Actions."""

    def test_detects_unauthenticated_server_action(self):
        code = """
        'use server';

        export async function deleteProject(id: string) {
            await db.project.delete({ where: { id, tenantId: '123' } });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_server_actions("actions/project.action.ts", code)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "High")
        self.assertEqual(findings[0].vector, "Unauthenticated Server Actions")
        self.assertIn("auth()", findings[0].remediation_diff)

    def test_passes_server_action_with_auth_call(self):
        code = """
        'use server';

        export async function deleteProject(id: string) {
            const session = await auth();
            if (!session) throw new Error("Unauthorized");
            await db.project.delete({ where: { id, tenantId: session.tenantId } });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_server_actions("actions/project.action.ts", code)
        self.assertEqual(len(findings), 0)

    def test_passes_server_action_with_get_session(self):
        code = """
        'use server';

        export const updateBio = async (newBio: string) => {
            const session = await getSession();
            if (!session?.userId) throw new Error("Unauthorized");
            await db.profile.update({
                where: { userId: session.userId, tenantId: session.tenantId },
                data: { bio: newBio },
            });
        };
        """
        findings = SemanticSecurityAnalyzer.audit_server_actions("actions/profile.action.ts", code)
        self.assertEqual(len(findings), 0)

    def test_ignores_functions_without_use_server(self):
        code = """
        // Regular utility file
        export async function formatData(raw: string) {
            return raw.trim().toUpperCase();
        }
        """
        findings = SemanticSecurityAnalyzer.audit_server_actions("src/utils/format.ts", code)
        self.assertEqual(len(findings), 0)


class TestThreatVector3InputBoundaries(unittest.TestCase):
    """Verifies Vector 3: Boundary Input Validation."""

    def test_detects_unvalidated_request_body_in_database_call(self):
        code = """
        export async function POST(req: Request) {
            const body = await req.json();
            return await db.project.create({ data: body });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_input_boundaries("app/api/projects/route.ts", code)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "High")
        self.assertEqual(findings[0].vector, "Boundary Input Validation")

    def test_passes_request_with_zod_parse(self):
        code = """
        export async function POST(req: Request) {
            const body = await req.json();
            const data = ProjectSchema.parse(body);
            return await db.project.create({ data });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_input_boundaries("app/api/projects/route.ts", code)
        self.assertEqual(len(findings), 0)

    def test_passes_request_with_valibot_safeparse(self):
        code = """
        export async function POST(req: Request) {
            const body = await req.json();
            const result = v.safeParse(ProjectSchema, body);
            if (!result.success) throw new Error("Invalid payload");
            return await db.project.create({ data: result.output });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_input_boundaries("app/api/projects/route.ts", code)
        self.assertEqual(len(findings), 0)


class TestThreatVector4MassAssignment(unittest.TestCase):
    """Verifies Vector 4: Mass Assignment Prevention."""

    def test_detects_raw_object_spread_into_orm_mutation(self):
        code = """
        export async function updateSettings(userId: string, input: Record<string, unknown>) {
            return await db.userSettings.update({
                where: { userId, tenantId },
                data: { ...input },
            });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_mass_assignment("src/api/settings.ts", code)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "High")
        self.assertEqual(findings[0].vector, "Mass Assignment Prevention")

    def test_passes_explicit_allowlisted_field_assignment(self):
        code = """
        export async function updateSettings(userId: string, input: any) {
            return await db.userSettings.update({
                where: { userId, tenantId },
                data: {
                    theme: input.theme,
                    notificationsEnabled: Boolean(input.notificationsEnabled),
                },
            });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_mass_assignment("src/api/settings.ts", code)
        self.assertEqual(len(findings), 0)

    def test_passes_picked_schema_object_assignment(self):
        code = """
        export async function updateSettings(userId: string, input: unknown) {
            const safeData = SettingsUpdateSchema.parse(input);
            return await db.userSettings.update({
                where: { userId, tenantId },
                data: safeData,
            });
        }
        """
        findings = SemanticSecurityAnalyzer.audit_mass_assignment("src/api/settings.ts", code)
        self.assertEqual(len(findings), 0)


class TestThreatVector5ClientSecretExposure(unittest.TestCase):
    """Verifies Vector 5: Client Secret Exposure."""

    def test_detects_stripe_secret_in_client_component(self):
        code = """
        'use client';

        export function CheckoutButton() {
            const secret = process.env.STRIPE_SECRET_KEY;
            return <button data-key={secret}>Pay Now</button>;
        }
        """
        findings = SemanticSecurityAnalyzer.audit_client_secret_exposure("components/Checkout.tsx", code)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "Critical")
        self.assertEqual(findings[0].vector, "Client Secret Exposure")
        self.assertIn("STRIPE_SECRET_KEY", findings[0].summary)

    def test_detects_database_url_in_client_component(self):
        code = """
        'use client';

        const dbUrl = process.env.DATABASE_URL;
        export function StatusBadge() {
            return <span>DB: {dbUrl ? "configured" : "none"}</span>;
        }
        """
        findings = SemanticSecurityAnalyzer.audit_client_secret_exposure("components/Status.tsx", code)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "Critical")
        self.assertIn("DATABASE_URL", findings[0].summary)

    def test_passes_next_public_prefixed_client_env(self):
        code = """
        'use client';

        export function AnalyticsTracker() {
            const pubKey = process.env.NEXT_PUBLIC_STRIPE_KEY;
            const appUrl = process.env.NEXT_PUBLIC_APP_URL;
            return <div data-key={pubKey} data-url={appUrl} />;
        }
        """
        findings = SemanticSecurityAnalyzer.audit_client_secret_exposure("components/Analytics.tsx", code)
        self.assertEqual(len(findings), 0)

    def test_passes_server_secret_in_server_component(self):
        code = """
        // Server Component (no 'use client')
        import Stripe from 'stripe';

        export const stripe = new Stripe(process.env.STRIPE_SECRET_KEY!);
        """
        findings = SemanticSecurityAnalyzer.audit_client_secret_exposure("lib/stripe.ts", code)
        self.assertEqual(len(findings), 0)


class TestTriggerHAttackSurfaceMatcher(unittest.TestCase):
    """Verifies Trigger H Attack Surface Pattern Matching logic."""

    def test_matches_api_route_and_server_action_paths(self):
        attack_paths = [
            "src/api/v1/billing.ts",
            "app/routes/api/session.ts",
            "src/server-actions/user.ts",
            "actions/membership.action.ts",
            "middleware.ts",
            "src/middleware.ts",
            "lib/auth/lucia.ts",
        ]
        for p in attack_paths:
            self.assertTrue(
                SemanticSecurityAnalyzer.is_attack_surface(p),
                f"Path '{p}' should match attack surface",
            )

    def test_matches_inline_use_server_content(self):
        self.assertTrue(
            SemanticSecurityAnalyzer.is_attack_surface("components/Card.tsx", "'use server'\nexport async function f() {}"),
        )
        self.assertTrue(
            SemanticSecurityAnalyzer.is_attack_surface("utils/mutate.ts", '"use server";\nexport async function f() {}'),
        )

    def test_skips_presentation_and_documentation_paths(self):
        safe_paths = [
            "styles/global.css",
            "docs/specs/spec-01.md",
            "README.md",
            "tests/unit.test.ts",
            "public/favicon.ico",
            "locales/id.json",
        ]
        for p in safe_paths:
            self.assertFalse(
                SemanticSecurityAnalyzer.is_attack_surface(p),
                f"Path '{p}' should not trigger attack surface inspection",
            )


class TestSeverityEnforcementGate(unittest.TestCase):
    """Verifies PR severity enforcement: Critical/High blocks PR, Medium/Low is advisory."""

    def test_critical_finding_blocks_pr_and_requires_diff(self):
        findings = [
            SecurityFinding(
                id="SEC-TENANCY-01",
                vector="Tenancy & BOLA/IDOR",
                severity="Critical",
                file_path="src/api/invoice.ts",
                line=14,
                rule_id="tenancy-isolation-missing",
                summary="Missing tenant filter in update query",
                remediation_diff="--- a/src/api/invoice.ts\n+++ b/src/api/invoice.ts\n@@ -14,2 +14,3 @@\n+ tenantId: session.tenantId,",
            )
        ]
        result = SemanticSecurityAnalyzer.evaluate_severity_gate(findings)
        self.assertEqual(result.status, "BLOCKED")
        self.assertTrue(result.remediation_required)
        self.assertIn("BLOCKED", result.blast_radius_summary)
        self.assertIn("Remediation for SEC-TENANCY-01 (Critical)", result.blast_radius_summary)

    def test_high_finding_blocks_pr_and_requires_diff(self):
        findings = [
            SecurityFinding(
                id="SEC-ACTION-01",
                vector="Unauthenticated Server Actions",
                severity="High",
                file_path="actions/user.action.ts",
                line=5,
                rule_id="unauthenticated-server-action",
                summary="Unauthenticated server action export",
                remediation_diff="--- a/actions/user.action.ts\n+++ b/actions/user.action.ts\n+ const session = await auth();",
            )
        ]
        result = SemanticSecurityAnalyzer.evaluate_severity_gate(findings)
        self.assertEqual(result.status, "BLOCKED")
        self.assertTrue(result.remediation_required)
        self.assertIn("BLOCKED", result.blast_radius_summary)

    def test_medium_and_low_findings_produce_advisory_in_merge_danger(self):
        findings = [
            SecurityFinding(
                id="SEC-SUGGEST-01",
                vector="Security Hardening",
                severity="Medium",
                file_path="src/components/Header.tsx",
                line=22,
                rule_id="missing-csp-header",
                summary="Content-Security-Policy nonce recommended for script tag",
            ),
            SecurityFinding(
                id="SEC-INFO-01",
                vector="Information Disclosure",
                severity="Low",
                file_path="src/api/status.ts",
                line=10,
                rule_id="verbose-status-header",
                summary="Server runtime version disclosed in response headers",
            ),
        ]
        result = SemanticSecurityAnalyzer.evaluate_severity_gate(findings)
        self.assertEqual(result.status, "ADVISORY")
        self.assertFalse(result.remediation_required)
        self.assertIn("Pre-PR Security Advisory", result.blast_radius_summary)
        self.assertIn("[Medium]", result.blast_radius_summary)
        self.assertIn("[Low]", result.blast_radius_summary)

    def test_clean_findings_pass_pr_gate(self):
        result = SemanticSecurityAnalyzer.evaluate_severity_gate([])
        self.assertEqual(result.status, "CLEAN")
        self.assertFalse(result.remediation_required)
        self.assertIn("No attack surface vulnerabilities detected", result.blast_radius_summary)


class TestAuditReportSynthesisAndParsing(unittest.TestCase):
    """Verifies report markdown parsing adhering to audit-report-template.md."""

    def test_parses_audit_report_markdown_matrix(self):
        sample_report = """# Semantic Security Audit Report: abc1234

## Threat Matrix
| ID | Vector | Severity | Location | Summary |
| :--- | :--- | :--- | :--- | :--- |
| SEC-01 | Tenancy & BOLA/IDOR | Critical | src/api/invoices.ts:42 | Missing tenantId predicate in update |
| SEC-02 | Unauthenticated Server Actions | High | app/actions/user.action.ts:18 | Exported action lacks auth() check |

## Remediation Patches
### Remediation for SEC-01
```diff
--- a/src/api/invoices.ts
+++ b/src/api/invoices.ts
@@ -42,1 +42,2 @@
+  tenantId: session.tenantId,
```
"""
        findings = SemanticSecurityAnalyzer.parse_audit_report(sample_report)
        self.assertEqual(len(findings), 2)
        self.assertEqual(findings[0].id, "SEC-01")
        self.assertEqual(findings[0].vector, "Tenancy & BOLA/IDOR")
        self.assertEqual(findings[0].severity, "Critical")
        self.assertEqual(findings[0].file_path, "src/api/invoices.ts")
        self.assertEqual(findings[0].line, 42)

        self.assertEqual(findings[1].id, "SEC-02")
        self.assertEqual(findings[1].severity, "High")
        self.assertEqual(findings[1].file_path, "app/actions/user.action.ts")
        self.assertEqual(findings[1].line, 18)

    def test_extracts_unified_remediation_diffs(self):
        sample_report = """# Semantic Security Audit Report

## Threat Matrix
| ID | Vector | Severity | Location | Summary |
| SEC-01 | Client Secret Exposure | Critical | components/Pay.tsx:12 | process.env.STRIPE_SECRET leaked |
"""
        findings = SemanticSecurityAnalyzer.parse_audit_report(sample_report)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "Critical")
        self.assertEqual(findings[0].file_path, "components/Pay.tsx")


class TestPluginManifestRegistration(unittest.TestCase):
    """Ticket 04 AC: Verifies plugin.json registers security-audit skill, security-auditor subagent, and suggested prompt."""

    def setUp(self):
        self.manifest_file = REPO_ROOT / "plugin.json"

    def test_plugin_manifest_registers_security_audit_skill(self):
        self.assertTrue(self.manifest_file.is_file(), "plugin.json must exist")
        data = json.loads(self.manifest_file.read_text(encoding="utf-8"))
        skills = data.get("skills", [])
        self.assertIn(
            "./skills/security-audit",
            skills,
            "plugin.json 'skills' array must include './skills/security-audit'",
        )

    def test_plugin_manifest_registers_security_auditor_agent(self):
        self.assertTrue(self.manifest_file.is_file(), "plugin.json must exist")
        data = json.loads(self.manifest_file.read_text(encoding="utf-8"))
        agents = data.get("agents", [])
        self.assertTrue(
            "./agents/security-auditor.md" in agents or "./agents/security-auditor" in agents,
            "plugin.json 'agents' array must include './agents/security-auditor.md'",
        )

    def test_plugin_manifest_registers_suggested_prompt(self):
        self.assertTrue(self.manifest_file.is_file(), "plugin.json must exist")
        data = json.loads(self.manifest_file.read_text(encoding="utf-8"))
        suggested_prompts = data.get("suggestedPrompts", [])
        self.assertTrue(
            any("/security-audit" in prompt for prompt in suggested_prompts),
            "suggestedPrompts must include a prompt referencing (/security-audit)",
        )


if __name__ == "__main__":
    unittest.main()
