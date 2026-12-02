#!/usr/bin/env python3
"""
tests/test_egm_lite_and_drift.py
TDD test suite for:
- Ticket 05: Standalone Fast-Track Lite Execution Skill (/lite) ([LITE-01]..[EDGE-LITE-01])
- Ticket 06: Standalone Hybrid Spec Drift Skill (/spec-drift), Router Expansion, and Integrity Sync
  ([SDRIFT-01], [SDRIFT-02], [ERR-SDRIFT-01], [ERR-SDRIFT-02], [EDGE-SDRIFT-01])
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal import verify_routing
from scripts.internal.verify_integrity import (
    MAX_COMPONENT_BODY_BYTES,
    FrontmatterValidator,
    LinkIntegrityValidator,
    ManifestValidator,
    _extract_markdown_body,
    parse_frontmatter,
)


class TestLiteSkillContractAndRouting(unittest.TestCase):
    """[LITE-01]..[EDGE-LITE-01] behavioral contract and routing separation tests for /lite."""

    def setUp(self) -> None:
        self.lite_skill_path = REPO_ROOT / "skills" / "lite" / "SKILL.md"
        self.lite_eval_path = REPO_ROOT / "evals" / "cases" / "lite.json"
        self.implement_skill_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"

    def _read_lite_skill(self) -> str:
        self.assertTrue(
            self.lite_skill_path.is_file(),
            f"Missing standalone lite skill at {self.lite_skill_path}",
        )
        return self.lite_skill_path.read_text(encoding="utf-8")

    def test_edge_lite_01_frontmatter_byte_cap_hygiene_and_implement_isolation(self) -> None:
        """[EDGE-LITE-01] Validates YAML frontmatter, <=24KB body cap, hygiene, links, and /implement isolation."""
        content = self._read_lite_skill()
        fm = parse_frontmatter(content)

        self.assertEqual(fm.get("name"), "lite")
        description = fm.get("description")
        self.assertIsInstance(description, str)
        assert isinstance(description, str)
        self.assertRegex(description, FrontmatterValidator.TRIGGER_PATTERN)

        body_bytes = len(_extract_markdown_body(content).encode("utf-8"))
        self.assertLessEqual(
            body_bytes,
            MAX_COMPONENT_BODY_BYTES,
            f"skills/lite/SKILL.md body ({body_bytes} B) exceeds {MAX_COMPONENT_BODY_BYTES} B",
        )

        fm_validator = FrontmatterValidator()
        fm_errors = fm_validator.validate_skill(self.lite_skill_path)
        self.assertEqual(fm_errors, [], f"FrontmatterValidator errors: {[e.format(REPO_ROOT) for e in fm_errors]}")

        mv = ManifestValidator()
        hygiene_errors = mv._scan_doc_hygiene_file(self.lite_skill_path, "skills/lite/SKILL.md")
        self.assertEqual(hygiene_errors, [], f"Doc hygiene errors: {[e.format(REPO_ROOT) for e in hygiene_errors]}")

        link_validator = LinkIntegrityValidator()
        _, link_errors = link_validator.validate_file(self.lite_skill_path, REPO_ROOT)
        self.assertEqual(link_errors, [], f"Link errors in skills/lite/SKILL.md: {[e.format(REPO_ROOT) for e in link_errors]}")

        implement_content = self.implement_skill_path.read_text(encoding="utf-8")
        self.assertNotIn("--lite", implement_content)
        self.assertIn("[REJ-01]", implement_content)
        self.assertIn("Never Reopen the Plan", implement_content)

    def test_lite_01_five_phase_workflow_controls_and_boundaries(self) -> None:
        """[LITE-01] Verifies 5-phase workflow, per-phase write boundaries, ergonomic controls, and Recommend-and-Stop."""
        content = self._read_lite_skill()

        for marker in (
            "Phase 1",
            "Critique Pause",
            "Phase 2",
            "Checklist",
            ".scratch/lite/<slug>-checklist.md",
            "git rev-parse --verify HEAD",
            "Phase 3",
            "Exec",
            "Phase 4",
            "Fresh Diff Review",
            "git diff <baseline-sha>",
            "code-reviewer",
            "[✅ LGTM]",
            "Phase 5",
            "Triage & Close",
            "Recommend-and-Stop",
        ):
            self.assertIn(marker, content, f"Missing [LITE-01] marker: {marker!r}")

        self.assertIn("[⚠️ UNVERIFIED]", content)
        self.assertIn("[⏳ ACK]", content)
        self.assertIn("ArtifactMetadata", content)
        self.assertIn("git add .scratch/", content)
        self.assertIn("fixLoopCount < 2", content)

        for triage_cat in ("PROPOSE FIX", "CONTEST", "ESCALATE", "DECLINE"):
            self.assertIn(triage_cat, content, f"Missing Four-Category Review Triage category: {triage_cat}")

        for control in ("checklist", "exec", "review", "looks good", "proceed", "lanjut"):
            self.assertIn(control, content, f"Missing ergonomic phase control: {control!r}")

        for forbidden_action in (".scratch/pr-body.md", "gh pr create", "docs/specs/", "state.json"):
            self.assertIn(forbidden_action, content, f"Missing explicit prohibition reference for {forbidden_action!r}")

    def test_lite_02_adaptive_pre_exec_review_gate_and_trivial_bypass(self) -> None:
        """[LITE-02] Verifies Adaptive Pre-Exec Review Gate triggers and 1-file private helper bypass."""
        content = self._read_lite_skill()
        self.assertIn("Adaptive Pre-Exec Review Gate", content)
        self.assertRegex(content, r"`?>=?\s*2`?\s+production\s+files")
        self.assertRegex(content, r"public\s+API|CLI\s+seam")
        self.assertIn("[⚠️ UNVERIFIED]", content)
        self.assertIn("[⏳ ACK]", content)
        self.assertRegex(content, r"(?i)bypass.*1-file\s+private|trivial\s+1-file\s+private")

    def test_err_lite_01_mandatory_escalation_advisory(self) -> None:
        """[ERR-LITE-01] Verifies mandatory escalation advisory at >= 4 production files or cross-domain schema migrations."""
        content = self._read_lite_skill()
        self.assertIn("Mandatory Escalation Advisory", content)
        self.assertRegex(content, r"`?>=?\s*4`?\s+production\s+files|exceeds\s+\*{0,2}3\s+production\s+files")
        self.assertRegex(content, r"(?i)cross-domain\s+schema|database\s+migration")
        self.assertIn("/grill-with-docs", content)
        self.assertIn("/to-spec", content)
        self.assertIn("--delta <domain>", content)

    def test_err_lite_02_failed_reviewer_guard_not_run_blocks_lgtm(self) -> None:
        """[ERR-LITE-02] Verifies Failed-Reviewer Guard retries at most once, records NOT_RUN, and blocks [✅ LGTM]."""
        content = self._read_lite_skill()
        self.assertIn("Failed-Reviewer Guard", content)
        self.assertIn("max_retries = 1", content)
        self.assertIn("NOT_RUN", content)
        self.assertRegex(content, r"(?i)hard-block.*\[✅ LGTM\]|blocks?\s+`?\[✅ LGTM\]")

    def test_err_lite_03_missing_git_or_unborn_head_halts_phase_2(self) -> None:
        """[ERR-LITE-03] Verifies non-zero `git rev-parse --verify HEAD` halts Phase 2 before checklist/code mutations."""
        content = self._read_lite_skill()
        self.assertIn("git rev-parse --verify HEAD", content)
        self.assertRegex(content, r"(?i)unborn\s+`?HEAD`?|outside\s+a\s+Git\s+repo|non-zero")
        self.assertRegex(content, r"(?i)halt\s+immediately\s+before\s+creating\s+`?\.scratch/lite/<slug>-checklist\.md`?")

    def test_edge_lite_01_evals_schema_routing_accuracy_and_collision_bounds(self) -> None:
        """[EDGE-LITE-01] Verifies evals/cases/lite.json schema, Rank-1 positives, pairwise negatives, and collision bounds."""
        self._read_lite_skill()
        self.assertTrue(self.lite_eval_path.is_file(), f"Missing eval suite at {self.lite_eval_path}")

        data = json.loads(self.lite_eval_path.read_text(encoding="utf-8"))
        self.assertEqual(data.get("skill_name"), "lite")

        trigger = data.get("trigger", {})
        positives = trigger.get("positive", [])
        negatives = trigger.get("negative", [])

        self.assertIsInstance(positives, list)
        self.assertGreaterEqual(len(positives), 3, "evals/cases/lite.json must have >= 3 positive prompts")

        self.assertIsInstance(negatives, list)
        owners = {item.get("owner") for item in negatives if isinstance(item, dict)}
        for required_owner in ("implement", "to-spec", "diagnosing-bugs"):
            self.assertIn(required_owner, owners, f"Negative cases must include owner {required_owner!r}")

        skills = verify_routing.load_skills(REPO_ROOT / "skills")
        engine = verify_routing.RoutingEngine(skills)

        for prompt in positives:
            ranked = engine.route(prompt)
            top_skill, top_score = ranked[0]
            self.assertEqual(
                top_skill,
                "lite",
                f"Expected 'lite' at Rank #1 for prompt {prompt!r}, got {top_skill!r} ({top_score:.4f}); top3={ranked[:3]}",
            )

        for neg in negatives:
            prompt = neg["prompt"]
            declared_owner = neg["owner"]
            scores = engine.score_map(prompt)
            passed, detail = verify_routing.verify_pairwise_owner("lite", declared_owner, scores)
            self.assertTrue(passed, f"Pairwise failure for prompt {prompt!r}: {detail}")

        matrix = verify_routing.CollisionMatrix(skills, warn_threshold=0.50, error_threshold=0.75)
        collisions = matrix.compute_collisions()
        lite_errors = [c for c in collisions if c.severity == "ERROR" and "lite" in (c.skill_a, c.skill_b)]
        lite_warnings = [c for c in collisions if c.severity == "WARNING" and "lite" in (c.skill_a, c.skill_b)]
        self.assertEqual(
            lite_errors,
            [],
            f"Collision ERROR >= 0.75 involving lite: {[(c.skill_a, c.skill_b, round(c.similarity, 4)) for c in lite_errors]}",
        )
        self.assertEqual(
            lite_warnings,
            [],
            f"Collision WARNING >= 0.50 involving lite: {[(c.skill_a, c.skill_b, round(c.similarity, 4)) for c in lite_warnings]}",
        )


class TestSpecDriftSkillAndCollisionGate(unittest.TestCase):
    """[SDRIFT-01]..[EDGE-SDRIFT-01] contract, router expansion, and collision gate tests."""

    def setUp(self) -> None:
        self.drift_skill_path = REPO_ROOT / "skills" / "spec-drift" / "SKILL.md"
        self.drift_eval_path = REPO_ROOT / "evals" / "cases" / "spec-drift.json"
        self.ask_matt_path = REPO_ROOT / "skills" / "ask-matt" / "SKILL.md"

    def _read_drift_skill(self) -> str:
        self.assertTrue(
            self.drift_skill_path.is_file(),
            f"Missing standalone spec-drift skill at {self.drift_skill_path}",
        )
        return self.drift_skill_path.read_text(encoding="utf-8")

    def test_sdrift_01_hybrid_two_layer_audit_report_and_summary(self) -> None:
        """[SDRIFT-01] Verifies Layer 1 CLI, Layer 2 read-only research subagent, dated report, and <=15-line summary."""
        content = self._read_drift_skill()
        fm = parse_frontmatter(content)

        self.assertEqual(fm.get("name"), "spec-drift")
        description = fm.get("description")
        self.assertIsInstance(description, str)
        assert isinstance(description, str)
        self.assertRegex(description, FrontmatterValidator.TRIGGER_PATTERN)

        body_bytes = len(_extract_markdown_body(content).encode("utf-8"))
        self.assertLessEqual(
            body_bytes,
            MAX_COMPONENT_BODY_BYTES,
            f"skills/spec-drift/SKILL.md body ({body_bytes} B) exceeds {MAX_COMPONENT_BODY_BYTES} B",
        )

        fm_errors = FrontmatterValidator().validate_skill(self.drift_skill_path)
        self.assertEqual(fm_errors, [], f"FrontmatterValidator errors: {[e.format(REPO_ROOT) for e in fm_errors]}")

        hygiene_errors = ManifestValidator()._scan_doc_hygiene_file(
            self.drift_skill_path, "skills/spec-drift/SKILL.md"
        )
        self.assertEqual(hygiene_errors, [], f"Doc hygiene errors: {[e.format(REPO_ROOT) for e in hygiene_errors]}")

        _, link_errors = LinkIntegrityValidator().validate_file(self.drift_skill_path, REPO_ROOT)
        self.assertEqual(link_errors, [], f"Link errors in skills/spec-drift/SKILL.md: {[e.format(REPO_ROOT) for e in link_errors]}")

        for marker in (
            ".agents/plugins/agy-matt/scripts/agy-matt spec drift --all --json",
            "TypeName",
            "research",
            "Model",
            "inherit",
            "Workspace",
            "GIVEN/WHEN/THEN",
            "GLOSSARY.md",
            "Missing Behavior",
            "Logic Divergence",
            "Undocumented Change",
            ".scratch/reports/<YYYY-MM-DD>-spec-drift.md",
            "ArtifactMetadata",
            "Recommend-and-Stop",
            "/schedule",
            "file://",
        ):
            self.assertIn(marker, content, f"Missing [SDRIFT-01] marker: {marker!r}")

        self.assertRegex(content, r"(?i)<=?\s*15[- ]line|15\s+lines?")

    def test_sdrift_02_catalog_evals_ask_matt_router_and_collisions(self) -> None:
        """[SDRIFT-02] Verifies 27-skill catalog, spec-drift evals, ask-matt router coverage, and zero collisions."""
        self._read_drift_skill()
        self.assertTrue(self.drift_eval_path.is_file(), f"Missing eval suite at {self.drift_eval_path}")

        data = json.loads(self.drift_eval_path.read_text(encoding="utf-8"))
        self.assertEqual(data.get("skill_name"), "spec-drift")

        trigger = data.get("trigger", {})
        positives = trigger.get("positive", [])
        negatives = trigger.get("negative", [])

        self.assertIsInstance(positives, list)
        self.assertGreaterEqual(len(positives), 3, "evals/cases/spec-drift.json must have >= 3 positive prompts")

        self.assertIsInstance(negatives, list)
        owners = {item.get("owner") for item in negatives if isinstance(item, dict)}
        for required_owner in ("retro", "code-review", "to-spec"):
            self.assertIn(required_owner, owners, f"Negative cases must include owner {required_owner!r}")

        skills = verify_routing.load_skills(REPO_ROOT / "skills")
        self.assertGreaterEqual(len(skills), 27, "Expected >= 27 skills in catalog")
        engine = verify_routing.RoutingEngine(skills)

        for prompt in positives:
            ranked = engine.route(prompt)
            top_skill, top_score = ranked[0]
            self.assertEqual(
                top_skill,
                "spec-drift",
                f"Expected 'spec-drift' at Rank #1 for prompt {prompt!r}, got {top_skill!r} ({top_score:.4f}); top3={ranked[:3]}",
            )

        for neg in negatives:
            prompt = neg["prompt"]
            declared_owner = neg["owner"]
            scores = engine.score_map(prompt)
            passed, detail = verify_routing.verify_pairwise_owner("spec-drift", declared_owner, scores)
            self.assertTrue(passed, f"Pairwise failure for prompt {prompt!r}: {detail}")

        matrix = verify_routing.CollisionMatrix(skills, warn_threshold=0.50, error_threshold=0.75)
        collisions = matrix.compute_collisions()
        drift_errors = [c for c in collisions if c.severity == "ERROR" and "spec-drift" in (c.skill_a, c.skill_b)]
        drift_warnings = [c for c in collisions if c.severity == "WARNING" and "spec-drift" in (c.skill_a, c.skill_b)]
        self.assertEqual(
            drift_errors,
            [],
            f"Collision ERROR >= 0.75 involving spec-drift: {[(c.skill_a, c.skill_b, round(c.similarity, 4)) for c in drift_errors]}",
        )
        self.assertEqual(
            drift_warnings,
            [],
            f"Collision WARNING >= 0.50 involving spec-drift: {[(c.skill_a, c.skill_b, round(c.similarity, 4)) for c in drift_warnings]}",
        )

        success, summary = verify_routing.run_routing_evaluation(
            skills_dir=REPO_ROOT / "skills",
            evals_dir=REPO_ROOT / "evals" / "cases",
        )
        self.assertTrue(success, f"Full catalog routing evaluation failed:\n{summary}")

        ask_matt_content = self.ask_matt_path.read_text(encoding="utf-8")
        self.assertNotRegex(ask_matt_content, r"\b25[- ]skills?\b")
        for skill_doc in skills:
            self.assertIn(
                f"/{skill_doc.name}",
                ask_matt_content,
                f"skills/ask-matt/SKILL.md must route to '/{skill_doc.name}' across the 27-skill catalog",
            )
        self.assertEqual(FrontmatterValidator().validate_skill(self.ask_matt_path), [])
        _, ask_link_errors = LinkIntegrityValidator().validate_file(self.ask_matt_path, REPO_ROOT)
        self.assertEqual(ask_link_errors, [], f"Link errors in skills/ask-matt/SKILL.md: {[e.format(REPO_ROOT) for e in ask_link_errors]}")

    def test_err_sdrift_01_cli_error_and_failed_subagent_block_clean_report(self) -> None:
        """[ERR-SDRIFT-01] Verifies exit 1 CLI error and semantic subagent retry limit -> NOT_RUN / ERROR."""
        content = self._read_drift_skill()
        self.assertIn("Failed-Reviewer Guard", content)
        self.assertIn("max_retries = 1", content)
        self.assertIn("NOT_RUN", content)
        self.assertIn('"ERROR"', content)
        self.assertRegex(content, r"(?i)exit\s+(?:code\s+)?`?1`?")
        self.assertRegex(content, r"(?i)false-green|never\s+report(?:ing)?\s+clean")

    @staticmethod
    def _create_synthetic_catalog(
        root: Path,
        skill_specs: tuple[tuple[str, str], ...],
        eval_case: tuple[str, dict[str, object]],
    ) -> tuple[Path, Path]:
        skills_dir = root / "skills"
        evals_dir = root / "evals"
        for name, desc in skill_specs:
            (skills_dir / name).mkdir(parents=True)
            (skills_dir / name / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: >-\n  {desc}\n---\n\n# {name}\n",
                encoding="utf-8",
            )
        evals_dir.mkdir(parents=True)
        eval_slug, eval_payload = eval_case
        (evals_dir / f"{eval_slug}.json").write_text(json.dumps(eval_payload), encoding="utf-8")
        return skills_dir, evals_dir

    @staticmethod
    def _run_verify_routing_cli(skills_dir: Path, evals_dir: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "internal" / "verify_routing.py"),
                "--skills-dir",
                str(skills_dir),
                "--evals-dir",
                str(evals_dir),
            ],
            capture_output=True,
            text=True,
        )

    def test_err_sdrift_02_synthetic_collision_warning_and_error_gate(self) -> None:
        """[ERR-SDRIFT-02] Verifies synthetic >=0.50 WARNING and >=0.75 ERROR causing verify_routing.py exit 1."""
        base_alpha = (
            "alpha-audit",
            "Audit living specification scenarios glossary contracts and semantic drift detection across modules. Use when auditing living specification drift.",
        )
        gamma_wizard = (
            "gamma-wizard",
            "Interactive bash provisioning script for OAuth tokens and Kubernetes infrastructure secrets. Use when provisioning cloud secrets.",
        )

        # Case (a): >= 0.50 and < 0.75 emits WARNING identifying colliding pair, CLI exits 0.
        with tempfile.TemporaryDirectory() as tmpdir_warn:
            skills_w, evals_w = self._create_synthetic_catalog(
                Path(tmpdir_warn),
                (
                    base_alpha,
                    (
                        "beta-audit",
                        "Audit living specification scenarios glossary contracts and semantic drift detection across database schema migrations. Use when auditing schema migrations.",
                    ),
                    gamma_wizard,
                ),
                (
                    "alpha-audit",
                    {
                        "skill_name": "alpha-audit",
                        "trigger": {
                            "positive": ["Run alpha audit for semantic drift detection"],
                            "negative": [{"prompt": "Provision OAuth tokens via gamma wizard", "owner": "gamma-wizard"}],
                        },
                    },
                ),
            )

            docs_w = verify_routing.load_skills(skills_w)
            warn_collisions = verify_routing.CollisionMatrix(docs_w, warn_threshold=0.50, error_threshold=0.75).compute_collisions()
            warn_ab = [c for c in warn_collisions if {c.skill_a, c.skill_b} == {"alpha-audit", "beta-audit"}]
            self.assertEqual(len(warn_ab), 1, f"Expected collision between alpha-audit and beta-audit, got {warn_collisions}")
            self.assertGreaterEqual(warn_ab[0].similarity, 0.50)
            self.assertLess(warn_ab[0].similarity, 0.75)
            self.assertEqual(warn_ab[0].severity, "WARNING")

            ok_warn, summary_warn = verify_routing.run_routing_evaluation(skills_w, evals_w)
            self.assertTrue(ok_warn, f"WARNING-only collision should not fail evaluation:\n{summary_warn}")
            self.assertIn("[WARNING] alpha-audit <-> beta-audit", summary_warn)

            proc_warn = self._run_verify_routing_cli(skills_w, evals_w)
            self.assertEqual(proc_warn.returncode, 0, f"Expected exit 0 on WARNING-only, got {proc_warn.returncode}:\n{proc_warn.stdout}\n{proc_warn.stderr}")
            self.assertIn("[WARNING] alpha-audit <-> beta-audit", proc_warn.stdout)

        # Case (b): >= 0.75 emits ERROR and causes verify_routing.py CLI to exit 1.
        with tempfile.TemporaryDirectory() as tmpdir_err:
            skills_e, evals_e = self._create_synthetic_catalog(
                Path(tmpdir_err),
                (
                    base_alpha,
                    (
                        "beta-audit",
                        "Audit living specification scenarios glossary contracts and semantic drift detection across packages. Use when auditing living specification drift.",
                    ),
                    gamma_wizard,
                ),
                (
                    "gamma-wizard",
                    {
                        "skill_name": "gamma-wizard",
                        "trigger": {
                            "positive": ["Interactive bash provisioning for OAuth tokens and secrets"],
                            "negative": [{"prompt": "Audit living specification drift across modules", "owner": "alpha-audit"}],
                        },
                    },
                ),
            )

            docs_e = verify_routing.load_skills(skills_e)
            err_collisions = verify_routing.CollisionMatrix(docs_e, warn_threshold=0.50, error_threshold=0.75).compute_collisions()
            err_ab = [c for c in err_collisions if {c.skill_a, c.skill_b} == {"alpha-audit", "beta-audit"}]
            self.assertEqual(len(err_ab), 1)
            self.assertGreaterEqual(err_ab[0].similarity, 0.75)
            self.assertEqual(err_ab[0].severity, "ERROR")

            ok_err, summary_err = verify_routing.run_routing_evaluation(skills_e, evals_e)
            self.assertFalse(ok_err)
            self.assertIn("[ERROR] alpha-audit <-> beta-audit", summary_err)

            proc_err = self._run_verify_routing_cli(skills_e, evals_e)
            self.assertEqual(proc_err.returncode, 1, f"Expected verify_routing.py exit 1, got {proc_err.returncode}:\n{proc_err.stdout}\n{proc_err.stderr}")
            self.assertIn("[ERROR] alpha-audit <-> beta-audit", proc_err.stdout)

    def test_edge_sdrift_01_strict_read_only_prohibitions_and_remediation(self) -> None:
        """[EDGE-SDRIFT-01] Verifies strict read-only prohibitions, remediation commands, and Recommend-and-Stop."""
        content = self._read_drift_skill()
        for forbidden in (
            "docs/specs/",
            "GLOSSARY.md",
            "docs/adr/",
            "state.json",
            "git add",
            "git commit",
        ):
            self.assertIn(forbidden, content, f"Missing explicit read-only prohibition for {forbidden!r}")
        self.assertRegex(content, r"(?i)production\s+code|test\s+file")
        self.assertIn("/to-spec --delta <domain>", content)
        self.assertIn("Recommend-and-Stop", content)


if __name__ == "__main__":
    unittest.main()
