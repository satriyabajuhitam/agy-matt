#!/usr/bin/env python3
"""
tests/test_routing_evaluator.py
Unit tests for the Zero-Dependency Python 3 Lexical Routing Evaluator & Collision Gate.
Verifies suffix stemming, tokenization, term frequency weighting, cosine similarity,
pairwise owner assertions, collision gate thresholds, and CLI execution.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Add scripts directory to sys.path to import verify_routing
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts" / "internal"))

import verify_routing  # type: ignore[import-not-found]


class TestStemmerAndTokenizer(unittest.TestCase):
    """Verifies lightweight suffix stemmer and tokenizer behavior."""

    def test_suffix_stemmer_inflections(self) -> None:
        """Verifies suffix stemming for -ing, -ed, -es, -s, -al, and doubled consonants."""
        cases = {
            "testing": "test",
            "tested": "test",
            "tests": "test",
            "refactoring": "refactor",
            "debugging": "debug",
            "stopping": "stop",
            "running": "run",
            "planning": "plan",
            "branches": "branch",
            "fixes": "fix",
            "classes": "class",
            "architectural": "architectur",
            "behavioral": "behavior",
            # Short words should be preserved
            "run": "run",
            "fix": "fix",
            "is": "is",
            "as": "as",
        }
        for word, expected in cases.items():
            with self.subTest(word=word):
                self.assertEqual(verify_routing.stem(word), expected)

    def test_tokenize_and_stop_words(self) -> None:
        """Verifies token extraction, lowercasing, and stop word stripping."""
        text = "This is a Test for the Refactoring and Debugging Engine!"
        tokens = verify_routing.tokenize(text, remove_stop_words=True)
        # 'this', 'is', 'a', 'for', 'the', 'and' are stop words
        self.assertIn("test", tokens)
        self.assertIn("refactor", tokens)
        self.assertIn("debug", tokens)
        self.assertIn("engine", tokens)
        self.assertNotIn("this", tokens)
        self.assertNotIn("is", tokens)
        self.assertNotIn("the", tokens)


class TestTFIDFAndVectorization(unittest.TestCase):
    """Verifies term frequency weighting (2x on skill name) and vector math."""

    def test_skill_name_2x_weight(self) -> None:
        """Verifies tokens appearing in skill names receive 2x weight relative to description."""
        skill_name = "diagnosing-bugs"
        description = "A skill for diagnosing and hunting bugs in production."
        
        doc = verify_routing.SkillDocument(
            name=skill_name,
            description=description,
            path=Path("skills/diagnosing-bugs/SKILL.md"),
        )
        # 'diagnos' appears once in name (weight 2) and once in description (weight 1) -> total 3
        # 'bug' appears once in name (weight 2) and once in description (weight 1) -> total 3
        # 'hunt' appears once in description -> total 1
        tf = doc.term_frequencies
        self.assertEqual(tf.get("diagnos"), 3.0)
        self.assertEqual(tf.get("bug"), 3.0)
        self.assertEqual(tf.get("hunt"), 1.0)

    def test_cosine_similarity_calculation(self) -> None:
        """Verifies cosine similarity calculation between sparse term vectors."""
        vec1 = {"test": 2.0, "refactor": 1.0}
        vec2 = {"test": 2.0, "refactor": 1.0}
        vec3 = {"debug": 3.0, "bug": 2.0}

        # Identical vectors should have similarity 1.0
        self.assertAlmostEqual(verify_routing.cosine_similarity(vec1, vec2), 1.0, places=4)
        # Orthogonal vectors should have similarity 0.0
        self.assertAlmostEqual(verify_routing.cosine_similarity(vec1, vec3), 0.0, places=4)
        # Empty vector should return 0.0
        self.assertEqual(verify_routing.cosine_similarity({}, vec1), 0.0)


class TestPairwiseOwnerAssertions(unittest.TestCase):
    """Verifies negative test case pairwise owner outranking logic."""

    def test_pairwise_owner_strictly_outranks(self) -> None:
        """Verifies pairwise check passes when declared owner outranks target skill."""
        scores = {
            "tdd": 0.45,
            "implement": 0.65,
            "code-review": 0.10,
        }
        # In a negative test case for 'tdd' where declared owner is 'implement':
        # 'implement' (0.65) > 'tdd' (0.45) -> PASS
        passed, msg = verify_routing.verify_pairwise_owner(
            target_skill="tdd",
            declared_owner="implement",
            scores=scores,
        )
        self.assertTrue(passed)
        self.assertIn("strictly outranks", msg)

    def test_pairwise_owner_fails_when_target_outranks_or_ties(self) -> None:
        """Verifies pairwise check fails when declared owner does not strictly outrank target."""
        scores = {
            "tdd": 0.65,
            "implement": 0.45,
        }
        # 'implement' (0.45) <= 'tdd' (0.65) -> FAIL
        passed, msg = verify_routing.verify_pairwise_owner(
            target_skill="tdd",
            declared_owner="implement",
            scores=scores,
        )
        self.assertFalse(passed)
        self.assertIn("failed to outrank", msg)


class TestCollisionGate(unittest.TestCase):
    """Verifies collision detection across skill descriptions with warning and error thresholds."""

    def test_collision_warning_and_error(self) -> None:
        """Verifies collision gate flags >=0.50 as warning and >=0.75 as error."""
        docs = [
            verify_routing.SkillDocument(
                name="skill-a",
                description="Strict test-driven development engine enforcing the red-green-refactor loop.",
                path=Path("skills/skill-a/SKILL.md"),
            ),
            verify_routing.SkillDocument(
                name="skill-b",
                description="Strict test-driven development engine enforcing red-green-refactor loops completely.",
                path=Path("skills/skill-b/SKILL.md"),
            ),
            verify_routing.SkillDocument(
                name="skill-c",
                description="Interactive bash wizard for infrastructure credentials and cloud OAuth provisioning.",
                path=Path("skills/skill-c/SKILL.md"),
            ),
        ]
        matrix = verify_routing.CollisionMatrix(docs, warn_threshold=0.50, error_threshold=0.75)
        collisions = matrix.compute_collisions()

        # skill-a and skill-b should have a high collision (>= 0.75 error)
        error_pairs = [c for c in collisions if c.severity == "ERROR"]
        self.assertTrue(len(error_pairs) >= 1)
        self.assertEqual(error_pairs[0].skill_a, "skill-a")
        self.assertEqual(error_pairs[0].skill_b, "skill-b")

        # skill-a and skill-c should not collide
        ac_pairs = [c for c in collisions if (c.skill_a == "skill-a" and c.skill_b == "skill-c") or (c.skill_a == "skill-c" and c.skill_b == "skill-a")]
        self.assertEqual(len(ac_pairs), 0)


class TestRoutingEvaluatorCLI(unittest.TestCase):
    """Verifies CLI execution, argument parsing, and return codes."""

    def test_cli_execution_with_real_catalog(self) -> None:
        """Verifies running verify_routing.py against repository catalog returns exit code 0."""
        cmd = [
            sys.executable,
            str(REPO_ROOT / "scripts" / "internal" / "verify_routing.py"),
            "--skills-dir",
            str(REPO_ROOT / "skills"),
            "--evals-dir",
            str(REPO_ROOT / "evals" / "cases"),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(
            result.returncode,
            0,
            f"verify_routing.py failed with stderr:\n{result.stderr}\nstdout:\n{result.stdout}",
        )
        self.assertIn("COLLISION GATE SUMMARY", result.stdout)
        self.assertIn("ROUTING EVALUATION SUMMARY", result.stdout)
        self.assertIn("Result: EVALUATION PASSED", result.stdout)

    def test_verify_plugin_integrity_shell_script(self) -> None:
        """Verifies verify-plugin-integrity.sh executes routing by default and respects --skip-routing."""
        import shutil
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            for dir_name in ("scripts", "skills", "agents", "rules", "evals", "templates"):
                src = REPO_ROOT / dir_name
                if src.is_dir():
                    shutil.copytree(src, root / dir_name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            if (REPO_ROOT / "docs" / "agents").is_dir():
                shutil.copytree(REPO_ROOT / "docs" / "agents", root / "docs" / "agents")
            for fname in ("plugin.json", "hooks.json", "icon.png", "install.sh", "uninstall.sh"):
                if (REPO_ROOT / fname).is_file():
                    shutil.copy2(REPO_ROOT / fname, root / fname)
            (root / "README.md").write_text("# agy-matt\n\nRouting evaluator fixture.\n", encoding="utf-8")

            # 1. Default execution includes routing evaluation
            cmd_default = ["bash", str(root / "scripts" / "verify-plugin-integrity.sh")]
            res_default = subprocess.run(cmd_default, cwd=str(root), capture_output=True, text=True)
            self.assertEqual(res_default.returncode, 0, f"Script failed: {res_default.stderr}\n{res_default.stdout}")
            self.assertIn("ROUTING EVALUATION SUMMARY", res_default.stdout)
            self.assertIn("COLLISION GATE SUMMARY", res_default.stdout)

            # 2. Bypass flag skips routing evaluation
            cmd_skip = ["bash", str(root / "scripts" / "verify-plugin-integrity.sh"), "--skip-routing"]
            res_skip = subprocess.run(cmd_skip, cwd=str(root), capture_output=True, text=True)
            self.assertEqual(res_skip.returncode, 0, f"Script failed: {res_skip.stderr}\n{res_skip.stdout}")
            self.assertNotIn("ROUTING EVALUATION SUMMARY", res_skip.stdout)
            self.assertIn("Status: CLEAN", res_skip.stdout)


class TestEvalsCasesIntegrity(unittest.TestCase):
    """Verifies schema validity and dynamic 1:1 catalog coverage across all skills (ADR 0059)."""

    def test_all_discovered_skills_have_evaluation_cases(self) -> None:
        """Verifies every discovered skill under skills/*/SKILL.md has 1:1 evals/cases/<slug>.json parity."""
        skills_dir = REPO_ROOT / "skills"
        evals_dir = REPO_ROOT / "evals" / "cases"

        skill_slugs = {p.name for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").exists()}
        eval_slugs = {p.stem for p in evals_dir.glob("*.json") if p.is_file()}

        self.assertGreaterEqual(
            len(skill_slugs),
            27,
            f"Expected >= 27 skills under ADR 0059 flexible catalog (including lite & spec-drift), found {len(skill_slugs)}",
        )
        self.assertIn("lite", skill_slugs)
        self.assertIn("spec-drift", skill_slugs)
        self.assertEqual(
            eval_slugs,
            skill_slugs,
            f"1:1 skill-to-eval parity mismatch; missing_evals={sorted(skill_slugs - eval_slugs)}, orphan_evals={sorted(eval_slugs - skill_slugs)}",
        )

        for slug in sorted(skill_slugs):
            case_path = evals_dir / f"{slug}.json"
            self.assertTrue(case_path.exists(), f"Missing evaluation case JSON for skill: {slug}")

            data = json.loads(case_path.read_text(encoding="utf-8"))
            self.assertEqual(data.get("skill_name"), slug)

            trigger = data.get("trigger", {})
            positives = trigger.get("positive", [])
            negatives = trigger.get("negative", [])

            self.assertGreaterEqual(len(positives), 2, f"Skill {slug} has fewer than 2 positive cases")
            self.assertGreaterEqual(len(negatives), 1, f"Skill {slug} has no negative pairwise cases")

            for neg in negatives:
                self.assertIn("prompt", neg)
                self.assertIn("owner", neg)
                owner = neg["owner"]
                self.assertIn(owner, skill_slugs, f"Negative case for {slug} references non-existent owner: {owner}")
                self.assertNotEqual(owner, slug, f"Negative case for {slug} cannot declare itself as owner")


if __name__ == "__main__":
    unittest.main()
