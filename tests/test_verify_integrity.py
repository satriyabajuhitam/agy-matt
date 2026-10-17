"""
Unit and integration tests for verify-plugin-integrity.
Zero third-party dependencies; uses Python standard library unittest.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Add repo root to sys.path so scripts.internal.verify_integrity can be imported
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import (
    FrontmatterParseError,
    FrontmatterValidator,
    parse_frontmatter,
    run_integrity_check,
)

try:
    from scripts.internal.verify_integrity import ManifestValidator
except ImportError:
    # Expected during initial RED test phase before ManifestValidator is implemented
    ManifestValidator = None


class TestFrontmatterParser(unittest.TestCase):
    def setUp(self):
        if parse_frontmatter is None:
            self.fail("scripts.internal.verify_integrity module could not be imported (RED phase)")

    def test_parse_valid_frontmatter_simple(self):
        text = """---
name: my-skill
description: A short description
---
# Main Content
"""
        data = parse_frontmatter(text)
        self.assertEqual(data.get("name"), "my-skill")
        self.assertEqual(data.get("description"), "A short description")

    def test_parse_folded_scalar(self):
        text = """---
name: complex-skill
description: >-
  First line of description.
  Second line of description.
---
# Body
"""
        data = parse_frontmatter(text)
        self.assertEqual(data.get("name"), "complex-skill")
        self.assertIn("First line of description.", data.get("description", ""))
        self.assertIn("Second line of description.", data.get("description", ""))

    def test_parse_list_and_booleans(self):
        text = """---
name: agent-one
description: Description
tools:
  - view_file
  - run_command
subagent: true
mainAgent: false
---
"""
        data = parse_frontmatter(text)
        self.assertEqual(data.get("name"), "agent-one")
        self.assertEqual(data.get("tools"), ["view_file", "run_command"])
        self.assertIs(data.get("subagent"), True)
        self.assertIs(data.get("mainAgent"), False)

    def test_missing_frontmatter_raises_error(self):
        text = "# No frontmatter here"
        with self.assertRaises(FrontmatterParseError):
            parse_frontmatter(text)

    def test_unclosed_frontmatter_raises_error(self):
        text = "---\nname: unclosed\n"
        with self.assertRaises(FrontmatterParseError):
            parse_frontmatter(text)


class TestFrontmatterValidator(unittest.TestCase):
    def setUp(self):
        if FrontmatterValidator is None:
            self.fail("FrontmatterValidator could not be imported (RED phase)")
        self.validator = FrontmatterValidator()

    def test_validate_skill_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "skills" / "sample-skill"
            skill_dir.mkdir(parents=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text(
                "---\nname: sample-skill\ndescription: A valid skill\n---\n# Content\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_skill(skill_file)
            self.assertEqual(errors, [])

    def test_validate_skill_name_mismatch(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "skills" / "sample-skill"
            skill_dir.mkdir(parents=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text(
                "---\nname: different-name\ndescription: Mismatched name\n---\n# Content\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_skill(skill_file)
            self.assertTrue(any("Strict Naming Invariant" in err.message for err in errors))

    def test_validate_skill_missing_description(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "skills" / "sample-skill"
            skill_dir.mkdir(parents=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text(
                "---\nname: sample-skill\n---\n# Content\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_skill(skill_file)
            self.assertTrue(any("description" in err.message for err in errors))

    def test_validate_agent_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            agent_dir = Path(tmpdir) / "agents"
            agent_dir.mkdir(parents=True)
            agent_file = agent_dir / "sample-agent.md"
            agent_file.write_text(
                "---\nname: sample-agent\ndescription: Valid agent\ntools:\n  - view_file\n---\n# Prompt\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_agent(agent_file)
            self.assertEqual(errors, [])

    def test_validate_agent_name_mismatch(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            agent_dir = Path(tmpdir) / "agents"
            agent_dir.mkdir(parents=True)
            agent_file = agent_dir / "sample-agent.md"
            agent_file.write_text(
                "---\nname: wrong-agent-name\ndescription: Valid agent\ntools:\n  - view_file\n---\n# Prompt\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_agent(agent_file)
            self.assertTrue(any("Strict Naming Invariant" in err.message for err in errors))

    def test_validate_agent_missing_tools(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            agent_dir = Path(tmpdir) / "agents"
            agent_dir.mkdir(parents=True)
            agent_file = agent_dir / "sample-agent.md"
            agent_file.write_text(
                "---\nname: sample-agent\ndescription: Valid agent\n---\n# Prompt\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_agent(agent_file)
            self.assertTrue(any("tools" in err.message for err in errors))


class TestManifestValidator(unittest.TestCase):
    def setUp(self):
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def test_validate_manifest_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            (skills_dir / "ask-matt").mkdir(parents=True)
            (skills_dir / "ask-matt" / "SKILL.md").write_text("---\nname: ask-matt\ndescription: Test\n---\n")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "displayName": "Test Suite",\n'
                '  "description": "Test description",\n'
                '  "version": "1.0.0",\n'
                '  "suggestedPrompts": ["Help me (/ask-matt)"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertEqual(errors, [])

    def test_validate_manifest_unrecognized_key(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "author": "Matt Pocock",\n'
                '  "homepage": "https://totaltypescript.com"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "ILLEGAL_MANIFEST_FIELD" and "author" in err.message for err in errors))
            self.assertTrue(any(err.category == "ILLEGAL_MANIFEST_FIELD" and "homepage" in err.message for err in errors))

    def test_validate_manifest_name_mismatch(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "wrong-name"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MANIFEST_NAME_MISMATCH" for err in errors))

    def test_validate_manifest_orphaned_suggested_prompt(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "suggestedPrompts": ["Route me (/missing-skill)"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "ORPHANED_SUGGESTED_PROMPT" and "missing-skill" in err.message for err in errors))

    def test_validate_manifest_malformed_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text('{ invalid json', encoding="utf-8")
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MANIFEST_MALFORMED" for err in errors))

    def test_validate_manifest_missing_name(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text('{"description": "no name"}', encoding="utf-8")
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MISSING_FIELD" for err in errors))


class TestHooksValidator(unittest.TestCase):
    def setUp(self):
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def test_validate_hooks_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text(
                '{\n'
                '  "quality-gate": {\n'
                '    "enabled": true,\n'
                '    "Stop": [\n'
                '      {\n'
                '        "type": "command",\n'
                '        "command": "npm test"\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_hooks(hooks_file)
            self.assertEqual(errors, [])

    def test_validate_hooks_empty_command(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text(
                '{\n'
                '  "quality-gate": {\n'
                '    "Stop": [\n'
                '      {\n'
                '        "type": "command",\n'
                '        "command": "   "\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_hooks(hooks_file)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED_COMMAND" for err in errors))

    def test_validate_hooks_missing_command(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text(
                '{\n'
                '  "quality-gate": {\n'
                '    "Stop": [\n'
                '      {\n'
                '        "type": "command"\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_hooks(hooks_file)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED_COMMAND" for err in errors))

    def test_validate_hooks_malformed_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text('{ bad json', encoding="utf-8")
            errors = self.validator.validate_hooks(hooks_file)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED" for err in errors))


class TestCLIExecution(unittest.TestCase):
    def test_script_exists_and_is_executable(self):
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        self.assertTrue(cli_path.exists(), "verify-plugin-integrity.sh does not exist")
        self.assertTrue(os.access(cli_path, os.X_OK), "verify-plugin-integrity.sh is not executable")

    def test_cli_runs_on_live_repo(self):
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        if not cli_path.exists():
            self.fail("verify-plugin-integrity.sh missing (RED phase)")
        proc = subprocess.run([str(cli_path)], cwd=str(REPO_ROOT), capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"CLI failed with output:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("22 skills", proc.stdout)
        self.assertIn("7 agents", proc.stdout)
        self.assertIn("CLEAN", proc.stdout)

    def test_cli_fails_on_broken_workspace(self):
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_skills_dir = Path(tmpdir) / "skills" / "broken-slug"
            bad_skills_dir.mkdir(parents=True)
            bad_skill_file = bad_skills_dir / "SKILL.md"
            bad_skill_file.write_text(
                "---\nname: mismatched-name\ndescription: Bad skill\n---\n# Body\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("Strict Naming Invariant violation", proc.stdout)

    def test_cli_fails_on_malformed_yaml(self):
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_skills_dir = Path(tmpdir) / "skills" / "bad-yaml"
            bad_skills_dir.mkdir(parents=True)
            bad_skill_file = bad_skills_dir / "SKILL.md"
            bad_skill_file.write_text(
                "No frontmatter delimiters here\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("FRONTMATTER_MALFORMED", proc.stdout)

    def test_cli_fails_on_illegal_manifest_key(self):
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            manifest = tmppath / "plugin.json"
            manifest.write_text('{"name": "agy-matt", "invalidKey": 123}', encoding="utf-8")
            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("ILLEGAL_MANIFEST_FIELD", proc.stdout)

    def test_cli_fails_on_orphaned_suggested_prompt(self):
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            manifest = tmppath / "plugin.json"
            manifest.write_text('{"name": "agy-matt", "suggestedPrompts": ["Ask (/non-existent)"]}', encoding="utf-8")
            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("ORPHANED_SUGGESTED_PROMPT", proc.stdout)

    def test_cli_fails_on_malformed_hooks(self):
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            manifest = tmppath / "plugin.json"
            manifest.write_text('{"name": "agy-matt"}', encoding="utf-8")
            hooks = tmppath / "hooks.json"
            hooks.write_text('{"bundle": {"Stop": [{"command": ""}]}}', encoding="utf-8")
            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("HOOKS_MALFORMED_COMMAND", proc.stdout)


if __name__ == "__main__":
    unittest.main()


