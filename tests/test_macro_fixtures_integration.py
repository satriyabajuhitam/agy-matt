#!/usr/bin/env python3
"""
End-to-end Integration Test Suite for Track 6:
Macro-Refactoring Engine & Type-Safe State Fixtures (/codemod & /scenario).
Conforms strictly to Ticket 04 acceptance criteria and ADR 0005.

Tests the full end-to-end lifecycle:
1. Generating a scenario fixture with sequence counters and overrides
2. Running an AST codemod transform against it
3. Verifying verification / compiler check green
4. Asserting that the auto-rollback gate cleanly restores git state upon intentional syntax error
5. Verifying plugin.json manifest registration and suggestedPrompts synchronization
6. Verifying cross-component user story fulfillment (all 10 stories)
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestMacroFixturesIntegration(unittest.TestCase):
    """Integration test suite connecting scenario fixture generation and codemod transformations."""

    def setUp(self):
        self.codemod_script = REPO_ROOT / "scripts" / "codemod.sh"
        self.assertTrue(self.codemod_script.exists(), "scripts/codemod.sh must exist")
        self.assertTrue(os.access(self.codemod_script, os.X_OK), "scripts/codemod.sh must be executable")

    def _setup_git_repo(self, repo_dir: Path):
        """Initializes a clean git repository for testing auto-rollback and transforms."""
        subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test Agent"], cwd=str(repo_dir), check=True)
        subprocess.run(["git", "config", "user.email", "agent@example.com"], cwd=str(repo_dir), check=True)
        (repo_dir / "package.json").write_text('{"type": "module"}\n', encoding="utf-8")
        subprocess.run(["git", "add", "package.json"], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: setup repo and package.json"], cwd=str(repo_dir), check=True, capture_output=True)

    def test_end_to_end_scenario_generation_codemod_and_auto_rollback(self):
        """
        Tests the complete end-to-end workflow:
        1. Scaffold a type-safe scenario fixture under tests/factories/
        2. Scaffold a consumer service using the fixture
        3. Run a codemod transform migrating a property across fixture and consumer
        4. Verify compiler check passes and changes are applied
        5. Run a broken codemod that introduces a syntax error
        6. Verify auto-rollback gate intercepts failure and restores working tree cleanly
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            # Step 1: Generate Scenario Fixture
            factories_dir = repo_dir / "tests" / "factories"
            factories_dir.mkdir(parents=True)
            fixture_file = factories_dir / "userFactory.js"
            fixture_file.write_text(
                "let userSeq = 0;\n"
                "export function createUser(overrides = {}) {\n"
                "  userSeq += 1;\n"
                "  return {\n"
                "    id: `usr_${userSeq}`,\n"
                "    name: `User ${userSeq}`,\n"
                "    role: 'MEMBER',\n"
                "    ...overrides,\n"
                "  };\n"
                "}\n",
                encoding="utf-8",
            )

            # Step 2: Generate Consumer Service
            src_dir = repo_dir / "src"
            src_dir.mkdir(parents=True)
            consumer_file = src_dir / "userService.js"
            consumer_file.write_text(
                "import { createUser } from '../tests/factories/userFactory.js';\n"
                "\n"
                "export function getAdminUser() {\n"
                "  return createUser({ role: 'ADMIN' });\n"
                "}\n",
                encoding="utf-8",
            )

            # Commit clean initial state
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: initial scenario fixture and service"], cwd=str(repo_dir), check=True, capture_output=True)

            # Step 3: Author valid AST codemod transform
            # Migrates property 'role' -> 'userRole' across all files
            transformer_script = repo_dir / "migrate-role.cjs"
            transformer_script.write_text(
                "#!/usr/bin/env node\n"
                "const fs = require('fs');\n"
                "const path = require('path');\n"
                "\n"
                "function transformFile(filePath) {\n"
                "  if (!fs.existsSync(filePath)) return;\n"
                "  let content = fs.readFileSync(filePath, 'utf8');\n"
                "  content = content.replace(/role:/g, 'userRole:');\n"
                "  fs.writeFileSync(filePath, content, 'utf8');\n"
                "}\n"
                "\n"
                "transformFile('tests/factories/userFactory.js');\n"
                "transformFile('src/userService.js');\n",
                encoding="utf-8",
            )
            transformer_script.chmod(0o755)

            # Commit the transformer so working tree is clean before running codemod
            subprocess.run(["git", "add", "migrate-role.cjs"], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: add migration transform"], cwd=str(repo_dir), check=True, capture_output=True)

            # Compiler check command verifies syntax of both files
            compiler_check_cmd = "node -c tests/factories/userFactory.js && node -c src/userService.js"

            # Execute codemod runner
            res_pass = subprocess.run(
                [
                    str(self.codemod_script),
                    "--script",
                    str(transformer_script),
                    "--runner",
                    "node",
                    "--compiler-check",
                    compiler_check_cmd,
                    "--verbose",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )

            # Assert Step 4: Verification Gate Green
            self.assertEqual(res_pass.returncode, 0, f"Codemod must exit 0: {res_pass.stderr}")
            self.assertIn("[SUCCESS]", res_pass.stdout)
            fixture_transformed = fixture_file.read_text(encoding="utf-8")
            consumer_transformed = consumer_file.read_text(encoding="utf-8")
            self.assertIn("userRole: 'MEMBER'", fixture_transformed)
            self.assertIn("userRole: 'ADMIN'", consumer_transformed)
            self.assertNotIn("role: 'MEMBER'", fixture_transformed)

            # Commit the successful migration so tree is clean again
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat: migrate role to userRole"], cwd=str(repo_dir), check=True, capture_output=True)

            pre_break_fixture = fixture_file.read_text(encoding="utf-8")
            pre_break_consumer = consumer_file.read_text(encoding="utf-8")

            # Step 5: Author broken codemod that introduces syntax error
            broken_transformer = repo_dir / "break-syntax.cjs"
            broken_transformer.write_text(
                "#!/usr/bin/env node\n"
                "const fs = require('fs');\n"
                "// Corrupt the fixture with broken syntax\n"
                "fs.appendFileSync('tests/factories/userFactory.js', '\\nconst broken = ;;; intentional syntax error!!!\\n');\n",
                encoding="utf-8",
            )
            broken_transformer.chmod(0o755)

            subprocess.run(["git", "add", "break-syntax.cjs"], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: add broken transform"], cwd=str(repo_dir), check=True, capture_output=True)

            # Execute codemod runner with breaking transform
            res_fail = subprocess.run(
                [
                    str(self.codemod_script),
                    "--script",
                    str(broken_transformer),
                    "--runner",
                    "node",
                    "--compiler-check",
                    compiler_check_cmd,
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )

            # Assert Step 6: Auto-rollback gate triggers and restores clean state
            self.assertNotEqual(res_fail.returncode, 0, "Codemod must fail when compiler check fails")
            self.assertIn("AUTO-ROLLBACK", res_fail.stderr + res_fail.stdout)

            # Crucial Auto-Rollback assertions
            status_res = subprocess.run(["git", "status", "--porcelain"], cwd=str(repo_dir), capture_output=True, text=True)
            self.assertEqual(status_res.stdout.strip(), "", "Working tree must be 100% clean after auto-rollback")

            restored_fixture = fixture_file.read_text(encoding="utf-8")
            restored_consumer = consumer_file.read_text(encoding="utf-8")
            self.assertEqual(restored_fixture, pre_break_fixture, "Fixture must be restored byte-for-byte to clean state")
            self.assertEqual(restored_consumer, pre_break_consumer, "Consumer must be restored byte-for-byte to clean state")

    def test_dry_run_preview_on_scenario_fixture(self):
        """Verifies that --dry-run prints a git diff --stat preview and automatically restores git state."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            factories_dir = repo_dir / "tests" / "factories"
            factories_dir.mkdir(parents=True)
            fixture_file = factories_dir / "itemFactory.js"
            fixture_file.write_text("export const item = { count: 1 };\n", encoding="utf-8")

            transformer = repo_dir / "transform.cjs"
            transformer.write_text(
                "#!/usr/bin/env node\n"
                "const fs = require('fs');\n"
                "fs.writeFileSync('tests/factories/itemFactory.js', 'export const item = { count: 999 };\\n');\n",
                encoding="utf-8",
            )
            transformer.chmod(0o755)

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "initial state"], cwd=str(repo_dir), check=True, capture_output=True)

            original_content = fixture_file.read_text(encoding="utf-8")

            res = subprocess.run(
                [
                    str(self.codemod_script),
                    "--script",
                    str(transformer),
                    "--runner",
                    "node",
                    "--dry-run",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )

            self.assertEqual(res.returncode, 0)
            self.assertIn("[DRY-RUN]", res.stdout)
            self.assertIn("itemFactory.js", res.stdout)

            # Working tree must be untouched after dry-run
            status_res = subprocess.run(["git", "status", "--porcelain"], cwd=str(repo_dir), capture_output=True, text=True)
            self.assertEqual(status_res.stdout.strip(), "")
            self.assertEqual(fixture_file.read_text(encoding="utf-8"), original_content)

    def test_plugin_manifest_registers_codemod_and_scenario(self):
        """Acceptance Criteria 1: plugin.json registers codemod & scenario and includes suggested prompts."""
        manifest_path = REPO_ROOT / "plugin.json"
        self.assertTrue(manifest_path.exists(), "plugin.json must exist")
        data = json.loads(manifest_path.read_text(encoding="utf-8"))

        # Verify skills manifest array
        self.assertIn("skills", data, "plugin.json must contain 'skills' array")
        skills = data.get("skills", [])
        self.assertIn("./skills/codemod", skills, "plugin.json skills array must include './skills/codemod'")
        self.assertIn("./skills/scenario", skills, "plugin.json skills array must include './skills/scenario'")

        # Verify suggestedPrompts
        suggested_prompts = data.get("suggestedPrompts", [])
        self.assertTrue(
            any("/codemod" in prompt for prompt in suggested_prompts),
            "suggestedPrompts must include an entry for (/codemod)",
        )
        self.assertTrue(
            any("/scenario" in prompt for prompt in suggested_prompts),
            "suggestedPrompts must include an entry for (/scenario)",
        )

    def test_user_stories_cross_component_verification(self):
        """Verifies end-to-end fulfillment of all 10 user stories from track-6 spec.md."""
        # Story 1 & 2: codemod skill runbook and auto-rollback gate
        codemod_skill = REPO_ROOT / "skills" / "codemod" / "SKILL.md"
        self.assertTrue(codemod_skill.exists())
        codemod_content = codemod_skill.read_text(encoding="utf-8")
        self.assertIn("Auto-Rollback Gate", codemod_content)

        # Story 3: --dry-run
        self.assertIn("--dry-run", codemod_content)

        # Story 4: ts-morph and native-ts templates exist
        ts_morph = REPO_ROOT / "skills" / "codemod" / "resources" / "ts-morph-transformer.ts"
        native_ts = REPO_ROOT / "skills" / "codemod" / "resources" / "native-ts-transformer.ts"
        self.assertTrue(ts_morph.exists())
        self.assertTrue(native_ts.exists())

        # Story 5, 6, 7: scenario skill runbook and factory template
        scenario_skill = REPO_ROOT / "skills" / "scenario" / "SKILL.md"
        self.assertTrue(scenario_skill.exists())
        scenario_content = scenario_skill.read_text(encoding="utf-8")
        self.assertIn("--memory", scenario_content)
        self.assertIn("--db", scenario_content)

        factory_template = REPO_ROOT / "skills" / "scenario" / "resources" / "factory-template.ts"
        self.assertTrue(factory_template.exists())
        factory_content = factory_template.read_text(encoding="utf-8")
        self.assertIn("sequence", factory_content)
        self.assertIn("defineFactory", factory_content)
        self.assertIn("createScenario", factory_content)

        # Story 8: to-tickets Expand-Contract references codemod
        to_tickets = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        self.assertTrue(to_tickets.exists())
        self.assertIn("/codemod", to_tickets.read_text(encoding="utf-8"))

        # Story 9: tdd and prototype reference scenario
        tdd_skill = REPO_ROOT / "skills" / "tdd" / "SKILL.md"
        prototype_skill = REPO_ROOT / "skills" / "prototype" / "SKILL.md"
        self.assertIn("/scenario", tdd_skill.read_text(encoding="utf-8"))
        self.assertIn("/scenario", prototype_skill.read_text(encoding="utf-8"))

        # Story 10: ask-matt routes codemod and scenario
        ask_matt = REPO_ROOT / "skills" / "ask-matt" / "SKILL.md"
        phase_boundaries = REPO_ROOT / "skills" / "ask-matt" / "references" / "PHASE-BOUNDARIES.md"
        self.assertIn("/codemod", ask_matt.read_text(encoding="utf-8"))
        self.assertIn("/scenario", ask_matt.read_text(encoding="utf-8"))
        self.assertIn("/codemod", phase_boundaries.read_text(encoding="utf-8"))
        self.assertIn("/scenario", phase_boundaries.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
