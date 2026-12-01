#!/usr/bin/env python3
"""
tests/test_egm_lite_and_drift.py
TDD test suite for Ticket 05: Standalone Fast-Track Lite Execution Skill (/lite).
Covers scenarios [LITE-01], [LITE-02], [ERR-LITE-01], [ERR-LITE-02], [ERR-LITE-03], and [EDGE-LITE-01].
"""

from __future__ import annotations

import json
import re
import sys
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


if __name__ == "__main__":
    unittest.main()
