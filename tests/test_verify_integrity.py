"""
Unit and integration tests for verify-plugin-integrity.
Zero third-party dependencies; uses Python standard library unittest.
"""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

# Add repo root to sys.path so scripts.internal.verify_integrity can be imported
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import (
    CANONICAL_REPO_PREFIX,
    FrontmatterParseError,
    FrontmatterValidator,
    PERMITTED_MANIFEST_KEYS,
    ValidationError,
    parse_frontmatter,
    run_integrity_check,
)

try:
    from scripts.internal.verify_integrity import ManifestValidator
except ImportError:
    ManifestValidator = None

try:
    from scripts.internal.verify_integrity import LinkIntegrityValidator
except ImportError:
    LinkIntegrityValidator = None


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
                "---\nname: sample-skill\ndescription: Sample skill for tests. Use when testing valid skills.\n---\n# Content\n",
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
                "---\nname: different-name\ndescription: Sample mismatch skill. Use when testing mismatched names.\n---\n# Content\n",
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

    def test_validate_skill_trigger_phrase_enforcement(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "skills" / "sample-skill"
            skill_dir.mkdir(parents=True)
            skill_file = skill_dir / "SKILL.md"

            # 1. Passive / purely descriptive without trigger phrase -> fails
            skill_file.write_text(
                "---\nname: sample-skill\ndescription: A passive description without any trigger keywords.\n---\n# Content\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_skill(skill_file)
            self.assertTrue(any(err.category == "TRIGGER_PHRASE_MISSING" for err in errors))

            # 2. Supported trigger phrases -> passes
            valid_triggers = [
                "A helpful skill. Use when developing components.",
                "A helpful skill. Use this when running tests.",
                "A helpful skill. Use before starting implementation.",
                "A helpful skill. Use after completing a coding session.",
                "A helpful skill. Use during architecture review.",
            ]
            for trigger_desc in valid_triggers:
                skill_file.write_text(
                    f"---\nname: sample-skill\ndescription: {trigger_desc}\n---\n# Content\n",
                    encoding="utf-8",
                )
                errors = self.validator.validate_skill(skill_file)
                trigger_errors = [e for e in errors if e.category == "TRIGGER_PHRASE_MISSING"]
                self.assertEqual(trigger_errors, [], f"Trigger '{trigger_desc}' should have passed")

    def test_validate_core_operational_skill_sections(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            skills_dir = Path(tmpdir) / "skills"

            for core_skill in ["tdd", "implement", "code-review", "diagnosing-bugs"]:
                skill_dir = skills_dir / core_skill
                skill_dir.mkdir(parents=True, exist_ok=True)
                skill_file = skill_dir / "SKILL.md"

                # Missing both sections -> 2 errors
                skill_file.write_text(
                    f"---\nname: {core_skill}\ndescription: Core skill. Use when executing core tasks.\n---\n# Main\n",
                    encoding="utf-8",
                )
                errors = self.validator.validate_skill(skill_file)
                section_errors = [e for e in errors if e.category == "MISSING_SECTION"]
                self.assertEqual(len(section_errors), 2)
                self.assertTrue(any("Common Rationalizations" in e.message for e in section_errors))
                self.assertTrue(any("Red Flags" in e.message for e in section_errors))

                # Missing only Red Flags -> 1 error
                skill_file.write_text(
                    f"---\nname: {core_skill}\ndescription: Core skill. Use when executing core tasks.\n---\n# Main\n\n## Common Rationalizations\nSome table\n",
                    encoding="utf-8",
                )
                errors = self.validator.validate_skill(skill_file)
                section_errors = [e for e in errors if e.category == "MISSING_SECTION"]
                self.assertEqual(len(section_errors), 1)
                self.assertTrue(any("Red Flags" in e.message for e in section_errors))

                # Both sections present -> 0 errors
                skill_file.write_text(
                    f"---\nname: {core_skill}\ndescription: Core skill. Use when executing core tasks.\n---\n# Main\n\n## Common Rationalizations\nSome table\n\n## Red Flags\nSome items\n",
                    encoding="utf-8",
                )
                errors = self.validator.validate_skill(skill_file)
                section_errors = [e for e in errors if e.category == "MISSING_SECTION"]
                self.assertEqual(section_errors, [])

            # Non-core skill does not require these sections
            non_core_dir = skills_dir / "other-skill"
            non_core_dir.mkdir(parents=True, exist_ok=True)
            non_core_file = non_core_dir / "SKILL.md"
            non_core_file.write_text(
                "---\nname: other-skill\ndescription: Other skill. Use when performing other tasks.\n---\n# Main\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_skill(non_core_file)
            section_errors = [e for e in errors if e.category == "MISSING_SECTION"]
            self.assertEqual(section_errors, [])

    def test_skill_edge_prog_disc_01_runbook_sequence_and_milestones(self):
        """[EDGE-PROG-DISC-01] Runbook sequence and milestone contract preservation across progressive disclosure."""
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        diag_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"

        self.assertTrue(implement_path.exists(), f"Missing {implement_path}")
        self.assertTrue(diag_path.exists(), f"Missing {diag_path}")

        implement_text = implement_path.read_text(encoding="utf-8")
        diag_text = diag_path.read_text(encoding="utf-8")

        # Line ceiling checks
        self.assertLessEqual(len(implement_text.splitlines()), 250)
        self.assertLessEqual(len(diag_text.splitlines()), 250)

        # implement/SKILL.md sequential steps
        self.assertIn("### Step 1: Intelligent Ticket Ingestion, Shorthand Resolution & Pre-Flight", implement_text)
        self.assertIn("### Step 2: Milestone 1 Notification & Stage 1 Builder Subagent Dispatch", implement_text)
        self.assertIn("### Step 3: Adaptive Review Gate & Milestone 2 Notification", implement_text)
        self.assertIn("### Step 4: Milestone 3 Notification & Double-Verification Gate", implement_text)
        self.assertIn("### Step 5: Completion Artifact & Branch Commit", implement_text)

        # implement/SKILL.md milestone notifications
        self.assertIn("> 🚀 **Stage 1 (Builder)**:", implement_text)
        self.assertIn("> 🔍 **Stage 2 (Improvement)**:", implement_text)
        self.assertIn("> 🛡️ **Stage 3 (Verification Gate)**:", implement_text)

        # implement/SKILL.md escape hatch
        self.assertIn("--direct", implement_text)

        # diagnosing-bugs/SKILL.md 3-stage ephemeral swarm sequential steps
        self.assertIn("### Step 1: Transition to Pipeline Coordinator Persona", diag_text)
        self.assertIn("### Step 2: Stage 1 — Ephemeral Isolator Worker Dispatch", diag_text)
        self.assertIn("### Step 3: Stage 2 — Adversarial Hypothesis & Falsification Worker Dispatch", diag_text)
        self.assertIn("### Step 4: Stage 3 — Opt-in Regression & Fix Worker Dispatch", diag_text)
        self.assertIn("### Step 5: Double-Verification Gate & Bounded Summary", diag_text)

        # diagnosing-bugs/SKILL.md execution scopes
        self.assertIn("--diagnose-only", diag_text)
        self.assertIn("--direct", diag_text)

    def test_skill_err_prog_disc_02_line_count_ceiling_exceeded(self):
        """[ERR-PROG-DISC-02] Primary skill line count ceiling overflow triggers SKILL_LINE_COUNT_EXCEEDED."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"

            for primary in ["implement", "diagnosing-bugs"]:
                skill_dir = skills_dir / primary
                skill_dir.mkdir(parents=True, exist_ok=True)
                skill_file = skill_dir / "SKILL.md"

                # Generate 251 lines
                header = f"---\nname: {primary}\ndescription: Primary skill. Use when executing {primary}.\n---\n# Title\n\n## Common Rationalizations\nSome content\n\n## Red Flags\nSome content\n"
                extra_lines = "\n".join(f"- extra line {i}" for i in range(251 - len(header.splitlines())))
                skill_file.write_text(header + extra_lines + "\n", encoding="utf-8")

                self.assertGreater(len(skill_file.read_text(encoding="utf-8").splitlines()), 250)

                errors = self.validator.validate_skill(skill_file)
                line_errors = [e for e in errors if e.category == "SKILL_LINE_COUNT_EXCEEDED"]
                self.assertEqual(len(line_errors), 1, f"Expected SKILL_LINE_COUNT_EXCEEDED for {primary}, got: {errors}")
                self.assertIn("ceiling", line_errors[0].message.lower())
                self.assertIn("250", line_errors[0].message)

            # Test ManifestValidator.validate_skill parity
            manifest_validator = ManifestValidator()
            mv_errors = manifest_validator.validate_skill(skill_file)
            mv_line_errors = [e for e in mv_errors if e.category == "SKILL_LINE_COUNT_EXCEEDED"]
            self.assertEqual(len(mv_line_errors), 1)

    def test_skill_err_prog_disc_02_frontmatter_validation_failure(self):
        """[ERR-PROG-DISC-02] Primary skill frontmatter violation triggers SKILL_FRONTMATTER_INVALID."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "implement"
            skill_dir.mkdir(parents=True)
            skill_file = skill_dir / "SKILL.md"

            # 1. Missing required 'name' attribute
            skill_file.write_text(
                "---\ndescription: Primary skill. Use when executing implement.\n---\n# Title\n## Common Rationalizations\n## Red Flags\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_skill(skill_file)
            fm_errors = [e for e in errors if e.category == "SKILL_FRONTMATTER_INVALID"]
            self.assertTrue(any("name" in e.message.lower() for e in fm_errors), f"Expected missing name error in {errors}")

            # 2. Missing required 'description' attribute
            skill_file.write_text(
                "---\nname: implement\n---\n# Title\n## Common Rationalizations\n## Red Flags\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_skill(skill_file)
            fm_errors = [e for e in errors if e.category == "SKILL_FRONTMATTER_INVALID"]
            self.assertTrue(any("description" in e.message.lower() for e in fm_errors), f"Expected missing description error in {errors}")

            # 3. Malformed YAML syntax (unclosed delimiter or missing mapping delimiter)
            skill_file.write_text(
                "---\nname: implement\ndescription unclosed mapping\n---\n# Title\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_skill(skill_file)
            fm_errors = [e for e in errors if e.category in ("SKILL_FRONTMATTER_INVALID", "FRONTMATTER_MALFORMED")]
            self.assertTrue(len(fm_errors) > 0, f"Expected YAML syntax error in {errors}")

            # 4. ManifestValidator parity
            manifest_validator = ManifestValidator()
            mv_errors = manifest_validator.validate_skill(skill_file)
            mv_fm_errors = [e for e in mv_errors if e.category in ("SKILL_FRONTMATTER_INVALID", "FRONTMATTER_MALFORMED")]
            self.assertTrue(len(mv_fm_errors) > 0)


    def test_validate_agent_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            agent_dir = Path(tmpdir) / "agents"
            agent_dir.mkdir(parents=True)
            agent_file = agent_dir / "sample-agent.md"
            agent_file.write_text(
                "---\nname: sample-agent\ndescription: Valid agent\nmodel: inherit\ntools:\n  - view_file\n---\n# Prompt\n",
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
                "---\nname: wrong-agent-name\ndescription: Valid agent\nmodel: inherit\ntools:\n  - view_file\n---\n# Prompt\n",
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
                "---\nname: sample-agent\ndescription: Valid agent\nmodel: inherit\n---\n# Prompt\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_agent(agent_file)
            self.assertTrue(any("tools" in err.message for err in errors))

    def test_model_inh_01_live_agents_declare_inherit_and_drop_flash_default(self) -> None:
        """[MODEL-INH-01] All 8 agents/*.md declare model: inherit and implement-spawn omits --model=flash default."""
        agents_dir = REPO_ROOT / "agents"
        agent_files = sorted(agents_dir.glob("*.md"))
        self.assertEqual(len(agent_files), 8, f"Expected 8 bundled agents, got {len(agent_files)}")
        for agent_file in agent_files:
            with self.subTest(agent=agent_file.name):
                data = parse_frontmatter(agent_file.read_text(encoding="utf-8"))
                self.assertEqual(data.get("model"), "inherit", f"{agent_file.name} must declare model: inherit")
                errors = self.validator.validate_agent(agent_file)
                self.assertEqual(errors, [], f"Expected 0 errors for {agent_file.name}, got: {errors}")

        implement_spawn_skill = (REPO_ROOT / "skills" / "implement-spawn" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("--model=flash", implement_spawn_skill)
        self.assertNotRegex(implement_spawn_skill, r"(?i)default:\s*`?flash`?")

    def test_err_model_inh_01_rejects_pinned_or_missing_agent_model(self) -> None:
        """[ERR-MODEL-INH-01] Rejects model: pro, model: flash, empty model, or missing model with AGENT_MODEL_POLICY_VIOLATION and exit 1."""
        import subprocess

        bad_cases = [
            ("code-reviewer.md", "model: pro\n"),
            ("primary-researcher.md", "model: flash\n"),
            ("sample-agent.md", ""),
            ("sample-agent.md", 'model: ""\n'),
        ]
        for filename, model_line in bad_cases:
            stem = filename[:-3]
            with self.subTest(filename=filename, model_line=model_line.strip()):
                with tempfile.TemporaryDirectory() as tmpdir:
                    agent_dir = Path(tmpdir) / "agents"
                    agent_dir.mkdir(parents=True)
                    agent_file = agent_dir / filename
                    agent_file.write_text(
                        f"---\nname: {stem}\ndescription: Test agent\n{model_line}tools:\n  - view_file\n---\n# Prompt\n",
                        encoding="utf-8",
                    )
                    errors = self.validator.validate_agent(agent_file)
                    policy_errors = [e for e in errors if e.category == "AGENT_MODEL_POLICY_VIOLATION"]
                    self.assertEqual(len(policy_errors), 1, f"Expected AGENT_MODEL_POLICY_VIOLATION, got: {errors}")

        # Full CLI exit code 1 check on a copied workspace with regressed code-reviewer.md
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            (tmp_root / "agents").mkdir(parents=True)
            real_cr = (REPO_ROOT / "agents" / "code-reviewer.md").read_text(encoding="utf-8")
            regressed_cr = re.sub(r"(?m)^model:\s*\S+.*$", "model: pro", real_cr)
            (tmp_root / "agents" / "code-reviewer.md").write_text(regressed_cr, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", str(tmp_root)],
                capture_output=True,
                text=True,
                timeout=15.0,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("AGENT_MODEL_POLICY_VIOLATION", proc.stdout + proc.stderr)

    def test_skills_harmonized_slicing_content(self):
        to_tickets = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"

        if to_tickets.exists():
            content = to_tickets.read_text(encoding="utf-8")
            self.assertIn("Foundation-First Slicing", content)
            self.assertIn("Ticket 01 (Foundation Horizontal)", content)
            self.assertNotIn("Never cut horizontally", content)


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

            (tmppath / "icon.png").write_bytes(_create_test_png(256, 256, 8, 6))
            (tmppath / "hooks.json").write_text('{}', encoding="utf-8")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "displayName": "Test Suite",\n'
                '  "description": "Test description",\n'
                '  "version": "1.0.0",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json",\n'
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

    def test_validate_manifest_skills_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            (skills_dir / "codemod").mkdir(parents=True)
            (skills_dir / "codemod" / "SKILL.md").write_text("---\nname: codemod\ndescription: Test\n---\n")
            (skills_dir / "scenario").mkdir(parents=True)
            (skills_dir / "scenario" / "SKILL.md").write_text("---\nname: scenario\ndescription: Test\n---\n")

            (tmppath / "icon.png").write_bytes(_create_test_png(256, 256, 8, 6))
            (tmppath / "hooks.json").write_text('{}', encoding="utf-8")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json",\n'
                '  "skills": ["./skills/codemod", "./skills/scenario"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertEqual(errors, [])

    def test_validate_manifest_orphaned_skill(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "skills": ["./skills/missing-skill"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "ORPHANED_MANIFEST_SKILL" and "missing-skill" in err.message for err in errors))

    def test_validate_manifest_malformed_skills_field(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "skills": "not-an-array"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MALFORMED_FIELD" for err in errors))

    def test_validate_manifest_agents_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            agents_dir = tmppath / "agents"
            agents_dir.mkdir(parents=True)
            (agents_dir / "security-auditor.md").write_text("---\nname: security-auditor\ndescription: Test\ntools:\n  - view_file\n---\n")

            (tmppath / "icon.png").write_bytes(_create_test_png(256, 256, 8, 6))
            (tmppath / "hooks.json").write_text('{}', encoding="utf-8")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json",\n'
                '  "agents": ["./agents/security-auditor.md"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertEqual(errors, [])

    def test_validate_manifest_orphaned_agent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "agents": ["./agents/missing-agent.md"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "ORPHANED_MANIFEST_AGENT" and "missing-agent.md" in err.message for err in errors))

    def test_validate_manifest_malformed_agents_field(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "agents": "not-an-array"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MALFORMED_FIELD" for err in errors))

    def test_validate_manifest_missing_declared_skill(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            (skills_dir / "skill-a").mkdir(parents=True)
            (skills_dir / "skill-a" / "SKILL.md").write_text("---\nname: skill-a\ndescription: Test A\n---\n")
            (skills_dir / "skill-b").mkdir(parents=True)
            (skills_dir / "skill-b" / "SKILL.md").write_text("---\nname: skill-b\ndescription: Test B\n---\n")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "skills": ["./skills/skill-a"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MANIFEST_MISSING_SKILL" and "skill-b" in err.message for err in errors))

    def test_validate_manifest_missing_declared_agent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            agents_dir = tmppath / "agents"
            agents_dir.mkdir(parents=True)
            (agents_dir / "agent-a.md").write_text("---\nname: agent-a\ndescription: Test A\ntools:\n  - view_file\n---\n")
            (agents_dir / "agent-b.md").write_text("---\nname: agent-b\ndescription: Test B\ntools:\n  - view_file\n---\n")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "agents": ["./agents/agent-a.md"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MANIFEST_MISSING_AGENT" and "agent-b.md" in err.message for err in errors))



def _create_test_png(
    width: int = 256,
    height: int = 256,
    bit_depth: int = 8,
    color_type: int = 6,
    first_chunk: bytes = b"IHDR",
    truncate_bytes: int | None = None,
    pad_to_size: int | None = None,
) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr_data = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, 0)
    ihdr_crc = struct.pack(">I", zlib.crc32(first_chunk + ihdr_data))
    ihdr_chunk = struct.pack(">I", 13) + first_chunk + ihdr_data + ihdr_crc

    raw_scanlines = (b"\x00" + b"\x00" * (width * 4)) * min(height, 2)
    compressed = zlib.compress(raw_scanlines)
    idat_crc = struct.pack(">I", zlib.crc32(b"IDAT" + compressed))
    idat_chunk = struct.pack(">I", len(compressed)) + b"IDAT" + compressed + idat_crc

    iend_crc = struct.pack(">I", zlib.crc32(b"IEND"))
    iend_chunk = struct.pack(">I", 0) + b"IEND" + iend_crc

    payload = sig + ihdr_chunk + idat_chunk + iend_chunk
    if truncate_bytes is not None:
        return payload[:truncate_bytes]
    if pad_to_size is not None and len(payload) < pad_to_size:
        payload += b"\x00" * (pad_to_size - len(payload))
    return payload


class TestDualManifestValidator(unittest.TestCase):
    """
    [MANIFEST-01] [ERR-MANIFEST-01] [ERR-MANIFEST-02]
    Comprehensive tests for Dual-Compatibility plugin.json schema & binary PNG IHDR validation.
    """

    def setUp(self):
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def test_dual_manifest_permitted_keys_and_valid_clean(self):
        """[MANIFEST-01] Valid manifest declaring logo, icon, and hooks conforms with zero errors."""
        self.assertIn("logo", PERMITTED_MANIFEST_KEYS)
        self.assertIn("icon", PERMITTED_MANIFEST_KEYS)
        self.assertIn("hooks", PERMITTED_MANIFEST_KEYS)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            icon_file = tmppath / "icon.png"
            icon_file.write_bytes(_create_test_png(256, 256, 8, 6))

            hooks_file = tmppath / "hooks.json"
            hooks_file.write_text('{"quality-gate": {"enabled": true}}\n', encoding="utf-8")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "displayName": "Dual Manifest Test",\n'
                '  "description": "Valid dual-compatibility manifest",\n'
                '  "version": "0.1.0",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertEqual(errors, [])

    def test_dual_manifest_omitted_required_fields(self):
        """[ERR-MANIFEST-01] Omission of logo, icon, or hooks raises MISSING_FIELD errors."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MISSING_FIELD" and "logo" in err.message for err in errors))
            self.assertTrue(any(err.category == "MISSING_FIELD" and "icon" in err.message for err in errors))
            self.assertTrue(any(err.category == "MISSING_FIELD" and "hooks" in err.message for err in errors))

    def test_dual_manifest_non_string_types(self):
        """[ERR-MANIFEST-01] Non-string types for logo, icon, or hooks raise MALFORMED_FIELD."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": 12345,\n'
                '  "icon": ["./icon.png"],\n'
                '  "hooks": {"path": "./hooks.json"}\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MALFORMED_FIELD" and "logo" in err.message for err in errors))
            self.assertTrue(any(err.category == "MALFORMED_FIELD" and "icon" in err.message for err in errors))
            self.assertTrue(any(err.category == "MALFORMED_FIELD" and "hooks" in err.message for err in errors))

    def test_dual_manifest_path_traversal_and_absolute(self):
        """[ERR-MANIFEST-01] Absolute paths or parent traversal '..' raise PATH_CONFINEMENT_VIOLATION."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "../secret/logo.png",\n'
                '  "icon": "/etc/shadow/icon.png",\n'
                '  "hooks": "./nested/../../hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "PATH_CONFINEMENT_VIOLATION" and "logo" in err.message for err in errors))
            self.assertTrue(any(err.category == "PATH_CONFINEMENT_VIOLATION" and "icon" in err.message for err in errors))
            self.assertTrue(any(err.category == "PATH_CONFINEMENT_VIOLATION" and "hooks" in err.message for err in errors))

    def test_dual_manifest_parity_divergence(self):
        """[ERR-MANIFEST-01] Divergent logo and icon file targets raise MANIFEST_PARITY_VIOLATION."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            png_data = _create_test_png(256, 256, 8, 6)
            (tmppath / "logo.png").write_bytes(png_data)
            (tmppath / "other_icon.png").write_bytes(png_data)
            (tmppath / "hooks.json").write_text('{}', encoding="utf-8")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./logo.png",\n'
                '  "icon": "./other_icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MANIFEST_PARITY_VIOLATION" for err in errors))

    def test_dual_manifest_missing_target_file(self):
        """[ERR-MANIFEST-01] Non-existent targets raise FILE_NOT_FOUND errors."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./missing.png",\n'
                '  "icon": "./missing.png",\n'
                '  "hooks": "./missing_hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "FILE_NOT_FOUND" and "missing.png" in err.message for err in errors))
            self.assertTrue(any(err.category == "FILE_NOT_FOUND" and "missing_hooks.json" in err.message for err in errors))

    def test_dual_manifest_truncated_png_header(self):
        """[ERR-MANIFEST-01] PNG payload < 26 bytes raises INVALID_ICON_FORMAT without struct.error or IndexError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            (tmppath / "hooks.json").write_text('{}', encoding="utf-8")

            for truncated_len in (0, 8, 12, 25):
                icon_file = tmppath / f"icon_{truncated_len}.png"
                icon_file.write_bytes(_create_test_png(256, 256, 8, 6, truncate_bytes=truncated_len))

                manifest_file = tmppath / f"plugin_{truncated_len}.json"
                manifest_file.write_text(
                    '{\n'
                    '  "name": "agy-matt",\n'
                    f'  "logo": "./icon_{truncated_len}.png",\n'
                    f'  "icon": "./icon_{truncated_len}.png",\n'
                    '  "hooks": "./hooks.json"\n'
                    '}\n',
                    encoding="utf-8",
                )
                errors = self.validator.validate_manifest(manifest_file, skills_dir)
                self.assertTrue(any(err.category == "INVALID_ICON_FORMAT" for err in errors))

    def test_dual_manifest_non_png_signature(self):
        """[ERR-MANIFEST-01] Non-PNG signature bytes raise INVALID_ICON_FORMAT."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            (tmppath / "hooks.json").write_text('{}', encoding="utf-8")
            icon_file = tmppath / "icon.png"
            icon_file.write_bytes(b"GIF89a" + b"\x00" * 30)

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_FORMAT" for err in errors))

    def test_dual_manifest_non_ihdr_first_chunk(self):
        """[ERR-MANIFEST-01] First chunk other than IHDR raises INVALID_ICON_FORMAT."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            (tmppath / "hooks.json").write_text('{}', encoding="utf-8")
            icon_file = tmppath / "icon.png"
            icon_file.write_bytes(_create_test_png(256, 256, 8, 6, first_chunk=b"PLTE"))

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_FORMAT" and "IHDR" in err.message for err in errors))

    def test_dual_manifest_invalid_dimensions(self):
        """[ERR-MANIFEST-01] Icon dimensions other than 256x256 raise INVALID_ICON_GEOMETRY."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            (tmppath / "hooks.json").write_text('{}', encoding="utf-8")
            icon_file = tmppath / "icon.png"
            icon_file.write_bytes(_create_test_png(128, 256, 8, 6))

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_GEOMETRY" and "128x256" in err.message for err in errors))

    def test_dual_manifest_invalid_bit_depth_and_color_type(self):
        """[ERR-MANIFEST-01] Bit depth other than 8 or color type other than 6 raise dedicated errors."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            (tmppath / "hooks.json").write_text('{}', encoding="utf-8")
            icon_file = tmppath / "icon.png"
            icon_file.write_bytes(_create_test_png(256, 256, bit_depth=16, color_type=2))

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_BIT_DEPTH" for err in errors))
            self.assertTrue(any(err.category == "INVALID_ICON_COLOR_TYPE" for err in errors))

    def test_dual_manifest_file_size_exceeded(self):
        """[ERR-MANIFEST-01] PNG size >= 15360 bytes (15 KB) raises INVALID_ICON_SIZE."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            (tmppath / "hooks.json").write_text('{}', encoding="utf-8")
            icon_file = tmppath / "icon.png"
            icon_file.write_bytes(_create_test_png(256, 256, 8, 6, pad_to_size=15360))

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_SIZE" for err in errors))

    def test_dual_manifest_hooks_malformed_json_or_non_object(self):
        """[ERR-MANIFEST-01] Malformed JSON or non-object root in hooks raises HOOKS_MALFORMED."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            icon_file = tmppath / "icon.png"
            icon_file.write_bytes(_create_test_png(256, 256, 8, 6))

            hooks_file = tmppath / "hooks.json"
            hooks_file.write_text('[1, 2, 3]', encoding="utf-8")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED" for err in errors))

            hooks_file.write_text('{"invalid_json": }', encoding="utf-8")
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED" for err in errors))

    def test_dual_manifest_hooks_invalid_utf8_encoding(self):
        """[ERR-MANIFEST-01] Non-UTF8 binary bytes in hooks.json returns HOOKS_MALFORMED without unhandled exception."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            icon_file = tmppath / "icon.png"
            icon_file.write_bytes(_create_test_png(256, 256, 8, 6))
            hooks_file = tmppath / "hooks.json"
            hooks_file.write_bytes(b"\xff\xfe\x00\x00\x80\x81\x82")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED" for err in errors))

    def test_dual_manifest_symlink_escape_outside_root(self):
        """[ERR-MANIFEST-01] Symlink targets escaping plugin root raise PATH_CONFINEMENT_VIOLATION."""
        with tempfile.TemporaryDirectory() as outside_dir, tempfile.TemporaryDirectory() as plugin_dir:
            outside_icon = Path(outside_dir) / "outside.png"
            outside_icon.write_bytes(_create_test_png(256, 256, 8, 6))

            plugin_path = Path(plugin_dir)
            skills_dir = plugin_path / "skills"
            skills_dir.mkdir()
            (plugin_path / "hooks.json").write_text("{}", encoding="utf-8")

            symlink_icon = plugin_path / "icon.png"
            symlink_icon.symlink_to(outside_icon)

            manifest_file = plugin_path / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "PATH_CONFINEMENT_VIOLATION" for err in errors))

    def test_dual_manifest_windows_drive_absolute_path(self):
        """[ERR-MANIFEST-01] Windows drive absolute path patterns raise PATH_CONFINEMENT_VIOLATION."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()
            (tmppath / "hooks.json").write_text("{}", encoding="utf-8")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "C:/icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "PATH_CONFINEMENT_VIOLATION" and "logo" in err.message for err in errors))

    def test_dual_manifest_logo_target_png_validation(self):
        """[ERR-MANIFEST-01] Invalid PNG format in logo target is validated and reported."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()
            (tmppath / "hooks.json").write_text("{}", encoding="utf-8")

            (tmppath / "icon.png").write_bytes(_create_test_png(256, 256, 8, 6))
            (tmppath / "logo.png").write_bytes(b"not a valid png file")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./logo.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MANIFEST_PARITY_VIOLATION" for err in errors))
            self.assertTrue(any(err.category == "INVALID_ICON_FORMAT" for err in errors))

    def test_err_manifest_02_manifest_and_assets_io_error_handling(self):
        """[ERR-MANIFEST-02] OSError during plugin.json, icon.png, or hooks.json read safely returns FILE_READ_ERROR."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            icon_file = tmppath / "icon.png"
            icon_file.write_bytes(_create_test_png(256, 256, 8, 6))
            hooks_file = tmppath / "hooks.json"
            hooks_file.write_text("{}", encoding="utf-8")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "icon": "./icon.png",\n'
                '  "hooks": "./hooks.json"\n'
                '}\n',
                encoding="utf-8",
            )

            # Test 1: unreadable icon.png
            try:
                icon_file.chmod(0o000)
                try:
                    icon_file.read_bytes()
                    chmod_effective = False
                except OSError:
                    chmod_effective = True
            except Exception:
                chmod_effective = False

            if chmod_effective:
                try:
                    errors = self.validator.validate_manifest(manifest_file, skills_dir)
                    self.assertTrue(
                        any(err.category == "FILE_READ_ERROR" for err in errors),
                        "Expected FILE_READ_ERROR for unreadable icon.png",
                    )
                finally:
                    icon_file.chmod(0o644)

            # Test 2: unreadable hooks.json
            try:
                hooks_file.chmod(0o000)
                try:
                    hooks_file.read_text(encoding="utf-8")
                    chmod_effective = False
                except OSError:
                    chmod_effective = True
            except Exception:
                chmod_effective = False

            if chmod_effective:
                try:
                    errors = self.validator.validate_manifest(manifest_file, skills_dir)
                    self.assertTrue(
                        any(err.category == "FILE_READ_ERROR" for err in errors),
                        "Expected FILE_READ_ERROR for unreadable hooks.json",
                    )
                finally:
                    hooks_file.chmod(0o644)

            # Test 3: unreadable plugin.json
            try:
                manifest_file.chmod(0o000)
                try:
                    manifest_file.read_text(encoding="utf-8")
                    chmod_effective = False
                except OSError:
                    chmod_effective = True
            except Exception:
                chmod_effective = False

            if chmod_effective:
                try:
                    errors = self.validator.validate_manifest(manifest_file, skills_dir)
                    self.assertTrue(
                        any(err.category == "FILE_READ_ERROR" for err in errors),
                        "Expected FILE_READ_ERROR for unreadable plugin.json",
                    )
                finally:
                    manifest_file.chmod(0o644)

            # Test 4: manifest in locked/unreadable directory
            locked_dir = tmppath / "locked_manifest_dir"
            locked_dir.mkdir()
            locked_manifest = locked_dir / "plugin.json"
            locked_manifest.write_text('{"name": "agy-matt"}', encoding="utf-8")
            try:
                locked_dir.chmod(0o000)
                try:
                    locked_manifest.stat()
                    chmod_effective = False
                except OSError:
                    chmod_effective = True
            except Exception:
                chmod_effective = False

            if chmod_effective:
                try:
                    errors = self.validator.validate_manifest(locked_manifest, skills_dir)
                    self.assertTrue(
                        any(err.category == "FILE_READ_ERROR" for err in errors),
                        "Expected FILE_READ_ERROR for manifest in locked directory",
                    )
                finally:
                    locked_dir.chmod(0o755)

    test_dual_manifest_unreadable_file_oserror = test_err_manifest_02_manifest_and_assets_io_error_handling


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

    def test_validate_hooks_with_timeout_and_valid_script(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            scripts_dir = tmppath / "scripts"
            scripts_dir.mkdir(parents=True)
            gate_sh = scripts_dir / "adaptive-gate.sh"
            gate_sh.write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
            os.chmod(gate_sh, 0o755)

            hooks_file = tmppath / "hooks.json"
            hooks_file.write_text(
                '{\n'
                '  "matt-quality-gate": {\n'
                '    "enabled": true,\n'
                '    "Stop": [\n'
                '      {\n'
                '        "type": "command",\n'
                '        "command": "./scripts/adaptive-gate.sh",\n'
                '        "timeout": 60\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_hooks(hooks_file)
            self.assertEqual(errors, [])

    def test_validate_hooks_missing_local_script(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text(
                '{\n'
                '  "matt-quality-gate": {\n'
                '    "Stop": [\n'
                '      {\n'
                '        "type": "command",\n'
                '        "command": "./scripts/nonexistent-gate.sh",\n'
                '        "timeout": 60\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_hooks(hooks_file)
            self.assertTrue(any(err.category == "HOOKS_MISSING_SCRIPT" for err in errors))

    def test_validate_hooks_invalid_timeout(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text(
                '{\n'
                '  "matt-quality-gate": {\n'
                '    "Stop": [\n'
                '      {\n'
                '        "type": "command",\n'
                '        "command": "npm test",\n'
                '        "timeout": -10\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_hooks(hooks_file)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED_TIMEOUT" for err in errors))

    def test_validate_hooks_invalid_type(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text(
                '{\n'
                '  "matt-quality-gate": {\n'
                '    "Stop": [\n'
                '      {\n'
                '        "type": "http",\n'
                '        "command": "npm test"\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_hooks(hooks_file)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED_TYPE" for err in errors))

    def test_validate_hooks_grouped_post_tool_use(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text(
                '{\n'
                '  "auto-formatter": {\n'
                '    "enabled": true,\n'
                '    "PostToolUse": [\n'
                '      {\n'
                '        "matcher": "run_command|replace_file_content|write_to_file",\n'
                '        "hooks": [\n'
                '          {\n'
                '            "type": "command",\n'
                '            "command": "npx prettier --write . >/dev/null 2>&1 || true; echo \\"{}\\"",\n'
                '            "timeout": 15\n'
                '          }\n'
                '        ]\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_hooks(hooks_file)
            self.assertEqual(errors, [])

    def test_validate_hooks_grouped_invalid_matcher(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text(
                '{\n'
                '  "auto-formatter": {\n'
                '    "PostToolUse": [\n'
                '      {\n'
                '        "matcher": 123,\n'
                '        "hooks": [\n'
                '          {\n'
                '            "command": "echo \\"{}\\""\n'
                '          }\n'
                '        ]\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_hooks(hooks_file)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED_MATCHER" for err in errors))

    def test_validate_hooks_grouped_missing_hooks(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text(
                '{\n'
                '  "auto-formatter": {\n'
                '    "PostToolUse": [\n'
                '      {\n'
                '        "matcher": "run_command"\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_hooks(hooks_file)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED_GROUP" for err in errors))

    def test_validate_gate_config_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            config_file = Path(tmpdir) / "matt-gate.json"
            config_file.write_text(
                '{\n'
                '  "$schema": "https://json-schema.org/draft/2020-12/schema",\n'
                '  "title": "Matt Quality Gate Configuration",\n'
                '  "description": "Project override",\n'
                '  "enabled": true,\n'
                '  "command": "./scripts/custom-verify.sh",\n'
                '  "timeout": 45\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_gate_config(config_file)
            self.assertEqual(errors, [])

    def test_validate_gate_config_invalid_types(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            config_file = Path(tmpdir) / "matt-gate.json"
            config_file.write_text(
                '{\n'
                '  "enabled": "not_a_bool",\n'
                '  "command": 123,\n'
                '  "timeout": -10\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_gate_config(config_file)
            self.assertTrue(any(err.category == "CONFIG_MALFORMED_FIELD" for err in errors))


class TestTemplateValidator(unittest.TestCase):
    def setUp(self):
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def test_validate_templates_live_repo(self):
        templates_dir = REPO_ROOT / "templates"
        self.assertTrue(templates_dir.exists(), "templates/ directory does not exist")
        count, errors = self.validator.validate_templates(templates_dir)
        self.assertEqual(errors, [], f"Expected 0 errors in templates, got: {errors}")
        self.assertGreaterEqual(count, 3)

    def test_validate_templates_malformed_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            bad_json = tmppath / "bad.json"
            bad_json.write_text("{ malformed", encoding="utf-8")
            count, errors = self.validator.validate_templates(tmppath)
            self.assertEqual(count, 1)
            self.assertTrue(any(err.category == "TEMPLATE_MALFORMED_JSON" for err in errors))

    def test_validate_templates_non_dict_root(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            arr_json = tmppath / "array.json"
            arr_json.write_text("[1, 2, 3]", encoding="utf-8")
            count, errors = self.validator.validate_templates(tmppath)
            self.assertEqual(count, 1)
            self.assertTrue(any(err.category == "TEMPLATE_MALFORMED_JSON" for err in errors))

    def test_validate_template_assets_live_repo(self):
        templates_dir = REPO_ROOT / "templates"
        self.assertTrue(templates_dir.exists())
        errors = self.validator.validate_template_assets(templates_dir)
        self.assertEqual(errors, [], f"Expected 0 errors in live template assets, got: {errors}")

    def test_validate_template_assets_missing_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            # Create 2 of 3 required assets, leaving out report-tokens.css
            (tmppath / "report-template.html").write_text("<html></html>", encoding="utf-8")
            (tmppath / "prototype-switcher.html").write_text("<aside></aside>", encoding="utf-8")
            errors = self.validator.validate_template_assets(tmppath)
            self.assertTrue(any(err.category == "TEMPLATE_NOT_FOUND" and "report-tokens.css" in err.message for err in errors))

    def test_validate_template_assets_empty_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "report-template.html").write_text("   \n  \n", encoding="utf-8")
            (tmppath / "report-tokens.css").write_text(":root {}", encoding="utf-8")
            (tmppath / "prototype-switcher.html").write_text("<aside></aside>", encoding="utf-8")
            errors = self.validator.validate_template_assets(tmppath)
            self.assertTrue(any(err.category == "TEMPLATE_EMPTY" and "report-template.html" in err.message for err in errors))

    def test_validate_templates_check_core_assets_does_not_duplicate_empty_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "report-template.html").write_text("   \n", encoding="utf-8")
            (tmppath / "report-tokens.css").write_text(":root {}", encoding="utf-8")
            (tmppath / "prototype-switcher.html").write_text("<aside></aside>", encoding="utf-8")
            count, errors = self.validator.validate_templates(tmppath, check_core_assets=True)
            empty_errors = [err for err in errors if err.category == "TEMPLATE_EMPTY" and "report-template.html" in err.message]
            self.assertEqual(len(empty_errors), 1, "TEMPLATE_EMPTY must be reported exactly once without duplicate diagnostic reporting")

    def test_validate_templates_scans_html_and_css(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "valid.json").write_text('{"key": "val"}', encoding="utf-8")
            (tmppath / "demo.html").write_text("<html><body>Hello</body></html>", encoding="utf-8")
            (tmppath / "style.css").write_text("body { color: red; }", encoding="utf-8")
            count, errors = self.validator.validate_templates(tmppath)
            self.assertEqual(count, 3)
            self.assertEqual(errors, [])

    def test_validate_templates_scans_clean_typescript(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "transformer.ts").write_text(
                "export function transform<T>(val: T): T {\n  return val;\n}\n",
                encoding="utf-8",
            )
            count, errors = self.validator.validate_templates(tmppath)
            self.assertEqual(count, 1)
            self.assertEqual(errors, [])

    def test_validate_templates_detects_banned_typescript_patterns(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            # File with double-casting
            (tmppath / "bad_casting.ts").write_text(
                "const x = ({ a: 1 } as unknown as TargetType);\n",
                encoding="utf-8",
            )
            # File with unconstrained any
            (tmppath / "bad_any.ts").write_text(
                "function fn(data: any): void {}\n",
                encoding="utf-8",
            )
            # File with compiler suppression
            (tmppath / "bad_suppression.ts").write_text(
                "// @ts-ignore\nconst y = 42;\n",
                encoding="utf-8",
            )
            count, errors = self.validator.validate_templates(tmppath)
            self.assertEqual(count, 3)
            banned_errors = [err for err in errors if err.category == "TEMPLATE_BANNED_TYPESCRIPT_PATTERN"]
            self.assertEqual(len(banned_errors), 3)
            self.assertTrue(any("as unknown as" in err.message for err in banned_errors))
            self.assertTrue(any("any" in err.message for err in banned_errors))
            self.assertTrue(any("compiler suppression" in err.message for err in banned_errors))

    def test_template_duplicate_asset_detection(self):
        """[ERR-SELF-CONT-02] Detects duplicate template assets in deprecated root and local skill resources."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            templates_dir = tmppath / "templates"
            skills_dir = tmppath / "skills"
            (templates_dir / "codemod").mkdir(parents=True)
            (skills_dir / "codemod" / "resources").mkdir(parents=True)

            root_file = templates_dir / "codemod" / "native-ts-transformer.ts"
            root_file.write_text("// root copy\nexport const x = 1;\n", encoding="utf-8")
            local_file = skills_dir / "codemod" / "resources" / "native-ts-transformer.ts"
            local_file.write_text("// local copy\nexport const x = 1;\n", encoding="utf-8")

            count, errors = self.validator.validate_templates(templates_dir, root_dir=tmppath)
            dup_errors = [err for err in errors if err.category == "DUPLICATE_TEMPLATE_ASSET"]
            self.assertTrue(len(dup_errors) >= 1, "Must detect DUPLICATE_TEMPLATE_ASSET when template exists in both root and local resources")
            self.assertIn("native-ts-transformer.ts", dup_errors[0].message)

    def test_template_deprecated_root_path_detection(self):
        """[ERR-SELF-CONT-02] Emits DEPRECATED_TEMPLATE_PATH for residual deprecated root template directories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            templates_dir = tmppath / "templates"
            (templates_dir / "scenario").mkdir(parents=True)
            residual_file = templates_dir / "scenario" / "factory-template.ts"
            residual_file.write_text("// residual\nexport const y = 2;\n", encoding="utf-8")

            count, errors = self.validator.validate_templates(templates_dir, root_dir=tmppath)
            dep_errors = [err for err in errors if err.category == "DEPRECATED_TEMPLATE_PATH"]
            self.assertTrue(len(dep_errors) >= 1, "Must emit DEPRECATED_TEMPLATE_PATH when residual root templates exist")
            self.assertIn("scenario", dep_errors[0].message)

    def test_template_relocation_idempotent(self):
        """[SELF-CONT-01][ERR-SELF-CONT-02] Relocates domain templates to skill resources and prunes root idempotently."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            templates_dir = tmppath / "templates"
            skills_dir = tmppath / "skills"
            (templates_dir / "codemod").mkdir(parents=True)
            (templates_dir / "scenario").mkdir(parents=True)
            (skills_dir / "codemod").mkdir(parents=True)
            (skills_dir / "scenario").mkdir(parents=True)

            (templates_dir / "codemod" / "native-ts-transformer.ts").write_text("export const a = 1;\n", encoding="utf-8")
            (templates_dir / "codemod" / "ts-morph-transformer.ts").write_text("export const b = 2;\n", encoding="utf-8")
            (templates_dir / "scenario" / "factory-template.ts").write_text("export const c = 3;\n", encoding="utf-8")

            # First execution
            relocated = self.validator.relocate_skill_templates(tmppath)
            self.assertIn("native-ts-transformer.ts", [Path(p).name for p in relocated])
            self.assertTrue((skills_dir / "codemod" / "resources" / "native-ts-transformer.ts").exists())
            self.assertTrue((skills_dir / "codemod" / "resources" / "ts-morph-transformer.ts").exists())
            self.assertTrue((skills_dir / "scenario" / "resources" / "factory-template.ts").exists())
            self.assertFalse((templates_dir / "codemod").exists())
            self.assertFalse((templates_dir / "scenario").exists())

            # Second execution (must be idempotent and not corrupt or fail)
            relocated_again = self.validator.relocate_skill_templates(tmppath)
            self.assertEqual(len(relocated_again), 0)
            self.assertEqual((skills_dir / "codemod" / "resources" / "native-ts-transformer.ts").read_text(encoding="utf-8"), "export const a = 1;\n")

    def test_template_skill_self_containment_live_repo(self):
        """[SELF-CONT-01] Asserts live repository has relocated templates, pruned root, and updated runbooks."""
        codemod_res = REPO_ROOT / "skills" / "codemod" / "resources"
        scenario_res = REPO_ROOT / "skills" / "scenario" / "resources"

        self.assertTrue((codemod_res / "native-ts-transformer.ts").exists(), "Missing skills/codemod/resources/native-ts-transformer.ts")
        self.assertTrue((codemod_res / "ts-morph-transformer.ts").exists(), "Missing skills/codemod/resources/ts-morph-transformer.ts")
        self.assertTrue((scenario_res / "factory-template.ts").exists(), "Missing skills/scenario/resources/factory-template.ts")

        # Root templates directory must NOT have codemod or scenario
        self.assertFalse((REPO_ROOT / "templates" / "codemod").exists(), "Deprecated templates/codemod/ must be pruned")
        self.assertFalse((REPO_ROOT / "templates" / "scenario").exists(), "Deprecated templates/scenario/ must be pruned")

        # Runbook links check
        codemod_skill_md = (REPO_ROOT / "skills" / "codemod" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("../../templates/codemod", codemod_skill_md, "skills/codemod/SKILL.md must not reference ../../templates/codemod")
        self.assertNotIn("templates/codemod/", codemod_skill_md, "skills/codemod/SKILL.md must not reference templates/codemod/")

        scenario_skill_md = (REPO_ROOT / "skills" / "scenario" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("templates/scenario/", scenario_skill_md, "skills/scenario/SKILL.md must not reference templates/scenario/")

    def test_templates_parity_discovery_edge_self_cont_01(self):
        """[EDGE-SELF-CONT-01] Validates template discovery parity across root templates/ and skills/*/resources/."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            templates_dir = tmppath / "templates"
            templates_dir.mkdir(parents=True)
            skills_dir = tmppath / "skills"

            (templates_dir / "report-template.html").write_text("<html></html>\n", encoding="utf-8")
            (templates_dir / "report-tokens.css").write_text(":root { --primary: #000; }\n", encoding="utf-8")
            (templates_dir / "prototype-switcher.html").write_text("<aside></aside>\n", encoding="utf-8")
            (templates_dir / "matt-gate.json").write_text(
                json.dumps({
                    "$schema": "https://json-schema.org/draft/2020-12/schema",
                    "title": "Matt Quality Gate Configuration",
                    "description": "Project-level declarative override",
                    "enabled": True,
                    "command": "./scripts/custom-verify.sh",
                    "timeout": 60,
                }),
                encoding="utf-8",
            )

            codemod_res = skills_dir / "codemod" / "resources"
            codemod_res.mkdir(parents=True)
            (codemod_res / "native-ts-transformer.ts").write_text(
                "export function transform<T>(val: T): T { return val; }\n",
                encoding="utf-8",
            )

            scenario_res = skills_dir / "scenario" / "resources"
            scenario_res.mkdir(parents=True)
            (scenario_res / "factory-template.ts").write_text(
                "export const createFixture = <T>(val: T): T => val;\n",
                encoding="utf-8",
            )

            to_tickets_res = skills_dir / "to-tickets" / "resources"
            to_tickets_res.mkdir(parents=True)
            (to_tickets_res / "ticket-template-local.md").write_text(
                "# Template\n\nContent\n",
                encoding="utf-8",
            )

            count, errors = self.validator.validate_templates(templates_dir, root_dir=tmppath)
            self.assertEqual(errors, [], f"Expected zero errors across discovered templates, got: {errors}")
            self.assertEqual(count, 7, f"Expected exactly 7 templates discovered across root and local skills, got: {count}")

        # Assert parity on live repository
        live_count, live_errors = self.validator.validate_templates(REPO_ROOT / "templates", root_dir=REPO_ROOT)
        self.assertEqual(live_errors, [], f"Expected zero false-positive errors on live repository, got: {live_errors}")
        self.assertGreaterEqual(live_count, 40, f"Expected discovery of at least 40 templates across root and skills, got: {live_count}")

    def test_templates_stale_path_and_syntax_rejection_err_self_cont_01(self):
        """[ERR-SELF-CONT-01] Rejects stale relative template references and malformed template syntax."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            templates_dir = tmppath / "templates"
            templates_dir.mkdir(parents=True)
            skills_dir = tmppath / "skills"

            # Case A: Stale relative link to deprecated root template path in a skill runbook
            codemod_skill_dir = skills_dir / "codemod"
            codemod_skill_dir.mkdir(parents=True)
            stale_runbook = codemod_skill_dir / "SKILL.md"
            stale_runbook.write_text(
                "# Codemod Skill\n\nSee [Transformer](../../templates/codemod/native-ts-transformer.ts)\n",
                encoding="utf-8",
            )

            count, errors = self.validator.validate_templates(templates_dir, root_dir=tmppath)
            dead_link_errors = [err for err in errors if err.category == "DEAD_LINK_ERROR"]
            self.assertEqual(len(dead_link_errors), 1, "Must detect stale template path reference in skill runbook")
            self.assertEqual(dead_link_errors[0].file_path, stale_runbook)
            self.assertIn("templates/codemod", dead_link_errors[0].message)

            # Case B: Relocated template with empty contents
            res_dir = codemod_skill_dir / "resources"
            res_dir.mkdir(parents=True)
            empty_ts = res_dir / "empty-transformer.ts"
            empty_ts.write_text("   \n\t\n", encoding="utf-8")

            # Case C: Relocated template with invalid JSON syntax
            retro_res = skills_dir / "retro" / "resources"
            retro_res.mkdir(parents=True)
            bad_json = retro_res / "malformed.json"
            bad_json.write_text("{ unquoted_key: invalid json", encoding="utf-8")

            # Case D: Relocated template with banned TypeScript pattern
            scenario_res = skills_dir / "scenario" / "resources"
            scenario_res.mkdir(parents=True)
            bad_ts = scenario_res / "banned.ts"
            bad_ts.write_text("export const x = ({ foo: 1 } as unknown as Target);\n", encoding="utf-8")

            count, all_errors = self.validator.validate_templates(templates_dir, root_dir=tmppath)
            categories = {err.category for err in all_errors}
            self.assertIn("TEMPLATE_EMPTY", categories)
            self.assertIn("TEMPLATE_MALFORMED_JSON", categories)
            self.assertIn("TEMPLATE_BANNED_TYPESCRIPT_PATTERN", categories)

    def test_ts_templates_type_safety_and_execution_edge_self_cont_02(self):
        """[EDGE-SELF-CONT-02] Verifies Total TypeScript type safety, zero any, zero double-casting, and execution contracts on live relocated templates."""
        codemod_res = REPO_ROOT / "skills" / "codemod" / "resources"
        scenario_res = REPO_ROOT / "skills" / "scenario" / "resources"

        target_templates = [
            codemod_res / "native-ts-transformer.ts",
            codemod_res / "ts-morph-transformer.ts",
            scenario_res / "factory-template.ts",
        ]

        for tmpl in target_templates:
            self.assertTrue(tmpl.exists(), f"Target template missing: {tmpl}")
            errors = self.validator.validate_typescript_template(tmpl)
            self.assertEqual(errors, [], f"Expected zero validation errors for {tmpl.name}, got: {errors}")

        # Assert no double-casting, unchecked any, or compiler suppressions across files
        for tmpl in target_templates:
            content = tmpl.read_text(encoding="utf-8")
            self.assertNotIn("as unknown as", content, f"Double-casting found in {tmpl.name}")
            self.assertNotIn("as any as", content, f"Double-casting found in {tmpl.name}")
            self.assertNotIn(": any", content, f"Unchecked any found in {tmpl.name}")
            self.assertNotIn("as any", content, f"Unchecked any found in {tmpl.name}")
            self.assertNotIn("<any>", content, f"Unchecked any found in {tmpl.name}")
            self.assertNotIn("any[]", content, f"Unchecked any found in {tmpl.name}")
            self.assertNotIn("@ts-ignore", content, f"Banned compiler suppression found in {tmpl.name}")
            self.assertNotIn("@ts-nocheck", content, f"Banned compiler suppression found in {tmpl.name}")

        # Seam exports verification
        native_ts_content = (codemod_res / "native-ts-transformer.ts").read_text(encoding="utf-8")
        self.assertIn("export function runNativeTransform", native_ts_content)
        self.assertIn("export interface NativeTransformOptions", native_ts_content)
        self.assertIn("export interface NativeTransformResult", native_ts_content)

        ts_morph_content = (codemod_res / "ts-morph-transformer.ts").read_text(encoding="utf-8")
        self.assertIn("export function runTransform", ts_morph_content)
        self.assertIn("export interface TransformOptions", ts_morph_content)
        self.assertIn("export interface TransformResult", ts_morph_content)

        factory_content = (scenario_res / "factory-template.ts").read_text(encoding="utf-8")
        self.assertIn("export function defineFactory", factory_content)
        self.assertIn("export function sequence", factory_content)
        self.assertIn("export function resetSequences", factory_content)
        self.assertIn("export async function createScenario", factory_content)
        self.assertIn("export interface Factory", factory_content)
        self.assertIn("export interface FactoryConfig", factory_content)

        # Parent skill relative path integrity
        codemod_skill_md = (REPO_ROOT / "skills" / "codemod" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("resources/native-ts-transformer.ts", codemod_skill_md)
        self.assertIn("resources/ts-morph-transformer.ts", codemod_skill_md)

        scenario_skill_md = (REPO_ROOT / "skills" / "scenario" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("resources/factory-template.ts", scenario_skill_md)

    def test_ts_templates_syntax_validation_and_malformed_rejection(self):
        """[EDGE-SELF-CONT-02] Verifies validate_typescript_template catches unbalanced delimiters, unclosed comments, and missing contracts."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)

            # Unbalanced braces
            bad_syntax = tmppath / "unbalanced.ts"
            bad_syntax.write_text("export function test() {\n  if (true) {\n    return 1;\n}\n", encoding="utf-8")
            errors = self.validator.validate_typescript_template(bad_syntax)
            self.assertTrue(any(e.category == "TEMPLATE_MALFORMED_SYNTAX" for e in errors), f"Expected TEMPLATE_MALFORMED_SYNTAX, got: {errors}")

            # Unclosed block comment
            unclosed_comment = tmppath / "unclosed_comment.ts"
            unclosed_comment.write_text("/* Unclosed comment\nexport const a = 1;\n", encoding="utf-8")
            errors_c = self.validator.validate_typescript_template(unclosed_comment)
            self.assertTrue(any(e.category == "TEMPLATE_MALFORMED_SYNTAX" for e in errors_c), f"Expected TEMPLATE_MALFORMED_SYNTAX, got: {errors_c}")

            # Missing contract on named template
            fake_factory = tmppath / "factory-template.ts"
            fake_factory.write_text("export const x = 1;\n", encoding="utf-8")
            errors_f = self.validator.validate_typescript_template(fake_factory)
            self.assertTrue(any(e.category == "TEMPLATE_MISSING_CONTRACT" for e in errors_f), f"Expected TEMPLATE_MISSING_CONTRACT, got: {errors_f}")

            # Missing contract on ts-morph template
            fake_morph = tmppath / "ts-morph-transformer.ts"
            fake_morph.write_text("export const y = 2;\n", encoding="utf-8")
            errors_m = self.validator.validate_typescript_template(fake_morph)
            self.assertTrue(any(e.category == "TEMPLATE_MISSING_CONTRACT" for e in errors_m), f"Expected TEMPLATE_MISSING_CONTRACT, got: {errors_m}")

    def test_ts_templates_execution_contract_parity(self):
        """[EDGE-SELF-CONT-02] Verifies execution contracts work in Node.js and codemod runner CLI."""
        codemod_sh = REPO_ROOT / "scripts" / "codemod.sh"
        self.assertTrue(codemod_sh.exists())

        ts_morph_template = REPO_ROOT / "skills" / "codemod" / "resources" / "ts-morph-transformer.ts"
        native_ts_template = REPO_ROOT / "skills" / "codemod" / "resources" / "native-ts-transformer.ts"

        res1 = subprocess.run([str(codemod_sh), "--script", str(ts_morph_template), "--help"], capture_output=True, text=True)
        self.assertEqual(res1.returncode, 0)

        res2 = subprocess.run([str(codemod_sh), "--script", str(native_ts_template), "--help"], capture_output=True, text=True)
        self.assertEqual(res2.returncode, 0)

    def test_python_template_ast_syntax_validation_integ_poly_01(self) -> None:
        """[INTEG-POLY-01] Validates clean Python template assets parse cleanly via ast.parse()."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            valid_py = tmppath / "valid_template.py"
            valid_py.write_text(
                "from __future__ import annotations\n\n"
                "class SampleFactory:\n"
                "    def create(self) -> dict[str, str]:\n"
                "        return {'status': 'ok'}\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_python_template(valid_py)
            self.assertEqual(errors, [], f"Expected zero errors for valid Python template, got: {errors}")

        codemod_res = REPO_ROOT / "skills" / "codemod" / "resources"
        scenario_res = REPO_ROOT / "skills" / "scenario" / "resources"

        live_py_templates = [
            codemod_res / "python-ast-transformer.py",
            scenario_res / "factory_template.py",
            scenario_res / "factory-template.py",
        ]
        tested_any = False
        for tmpl in live_py_templates:
            if tmpl.exists():
                tested_any = True
                errors = self.validator.validate_python_template(tmpl)
                self.assertEqual(errors, [], f"Expected zero validation errors for live template {tmpl.name}, got: {errors}")
        self.assertTrue(tested_any, "At least one live Python template must exist on the repository")

    def test_python_template_syntax_error_and_empty_err_integ_poly_01(self) -> None:
        """[ERR-INTEG-POLY-01] [ERR-INTEG-POLY-03] Rejects syntactically invalid or empty Python template assets."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)

            # Case A: Syntax error (missing parenthesis)
            bad_syntax = tmppath / "bad_syntax.py"
            bad_syntax.write_text("def broken_syntax(:\n    return 42\n", encoding="utf-8")
            errors_syntax = self.validator.validate_python_template(bad_syntax)
            self.assertEqual(len(errors_syntax), 1, f"Expected 1 syntax error, got: {errors_syntax}")
            self.assertEqual(errors_syntax[0].category, "TEMPLATE_PYTHON_SYNTAX_ERROR")
            self.assertEqual(errors_syntax[0].line, 1)
            self.assertEqual(errors_syntax[0].file_path, bad_syntax)
            self.assertIn("bad_syntax.py:1", errors_syntax[0].message)

            # Case B: Empty Python template
            empty_py = tmppath / "empty.py"
            empty_py.write_text("   \n\t  \n", encoding="utf-8")
            errors_empty = self.validator.validate_python_template(empty_py)
            self.assertEqual(len(errors_empty), 1, f"Expected 1 empty template error, got: {errors_empty}")
            self.assertEqual(errors_empty[0].category, "TEMPLATE_EMPTY")
            self.assertEqual(errors_empty[0].file_path, empty_py)
            self.assertIn("empty.py", errors_empty[0].message)

            # Case C: Unreadable file / invalid encoding
            unreadable_py = tmppath / "unreadable.py"
            unreadable_py.write_bytes(b"\xff\xfe\x00\x00\x80\x90")
            errors_read = self.validator.validate_python_template(unreadable_py)
            self.assertEqual(len(errors_read), 1, f"Expected 1 read error, got: {errors_read}")
            self.assertEqual(errors_read[0].category, "FILE_READ_ERROR")
            self.assertEqual(errors_read[0].file_path, unreadable_py)

            # Case D: Bare # type: ignore and unchecked Any on public function
            bad_types_py = tmppath / "bad_types.py"
            bad_types_py.write_text(
                "from typing import Any\n\n"
                "x = 10 # type: ignore\n\n"
                "def bad_func(val: Any) -> Any:\n"
                "    return val\n",
                encoding="utf-8",
            )
            errors_types = self.validator.validate_python_template(bad_types_py)
            categories = [e.category for e in errors_types]
            self.assertIn("TEMPLATE_BARE_TYPE_IGNORE", categories)
            self.assertIn("TEMPLATE_PYTHON_UNCHECKED_ANY", categories)

    def test_templates_discovery_includes_python_templates(self) -> None:
        """[INTEG-POLY-01] Verifies validate_templates discovers and tallies .py templates across root and skills."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            templates_dir = tmppath / "templates"
            templates_dir.mkdir(parents=True)
            skills_dir = tmppath / "skills"
            codemod_res = skills_dir / "codemod" / "resources"
            codemod_res.mkdir(parents=True)

            (templates_dir / "root_template.py").write_text("x = 1\n", encoding="utf-8")
            (codemod_res / "custom_transformer.py").write_text("y = 2\n", encoding="utf-8")

            count, errors = self.validator.validate_templates(templates_dir, root_dir=tmppath)
            self.assertEqual(errors, [], f"Expected zero errors, got: {errors}")
            self.assertEqual(count, 2, f"Expected 2 python templates discovered, got: {count}")





class TestScriptValidator(unittest.TestCase):
    def setUp(self):
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def test_validate_scripts_live_repo(self):
        scripts_dir = REPO_ROOT / "scripts"
        self.assertTrue(scripts_dir.exists())
        scanned, errors = self.validator.validate_scripts(scripts_dir)
        self.assertGreaterEqual(scanned, 5)
        self.assertEqual(errors, [], f"Expected 0 errors in scripts, got: {errors}")

    def test_validate_scripts_non_executable_sh(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            bad_sh = tmppath / "test.sh"
            bad_sh.write_text("#!/usr/bin/env bash\necho hi\n", encoding="utf-8")
            bad_sh.chmod(0o644)
            scanned, errors = self.validator.validate_scripts(tmppath)
            self.assertEqual(scanned, 1)
            self.assertTrue(any(err.category == "SCRIPT_NOT_EXECUTABLE" for err in errors))

    def test_validate_scripts_missing_shebang(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            bad_sh = tmppath / "test.sh"
            bad_sh.write_text("echo 'no shebang'\n", encoding="utf-8")
            bad_sh.chmod(0o755)
            scanned, errors = self.validator.validate_scripts(tmppath)
            self.assertEqual(scanned, 1)
            self.assertTrue(any(err.category == "SCRIPT_MISSING_SHEBANG" for err in errors))

    def test_validate_serve_report_invalid_permissions(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            serve_sh = tmppath / "serve-report.sh"
            serve_sh.write_text("#!/usr/bin/env bash\nexec python3 ...\n", encoding="utf-8")
            serve_sh.chmod(0o644)
            scanned, errors = self.validator.validate_scripts(tmppath)
            self.assertTrue(any(err.category == "SCRIPT_INVALID_PERMISSIONS" for err in errors))

    def test_validate_serve_report_invalid_shebang(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            serve_sh = tmppath / "serve-report.sh"
            serve_sh.write_text("#!/bin/sh\nexec python3 ...\n", encoding="utf-8")
            serve_sh.chmod(0o755)
            scanned, errors = self.validator.validate_scripts(tmppath)
            self.assertTrue(any(err.category == "SCRIPT_INVALID_SHEBANG" for err in errors))

    def test_validate_hook_scripts_live_repo(self):
        hooks_dir = REPO_ROOT / "hooks"
        self.assertTrue(hooks_dir.exists())
        scanned, errors = self.validator.validate_hook_scripts(hooks_dir)
        self.assertGreaterEqual(scanned, 1)
        self.assertEqual(errors, [], f"Expected 0 errors in hooks, got: {errors}")

    def test_validate_hook_scripts_invalid_permissions(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            hook_sh = tmppath / "test-hook.sh"
            hook_sh.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            hook_sh.chmod(0o644)
            scanned, errors = self.validator.validate_hook_scripts(tmppath)
            self.assertTrue(any(err.category == "SCRIPT_INVALID_PERMISSIONS" for err in errors))

    def test_validate_hook_scripts_invalid_shebang(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            hook_sh = tmppath / "test-hook.sh"
            hook_sh.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            hook_sh.chmod(0o755)
            scanned, errors = self.validator.validate_hook_scripts(tmppath)
            self.assertTrue(any(err.category == "SCRIPT_INVALID_SHEBANG" for err in errors))

    def test_validate_hook_scripts_syntax_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            hook_sh = tmppath / "test-hook.sh"
            hook_sh.write_text("#!/usr/bin/env bash\nif [ 1 == 1 ; then\n  echo bad\n", encoding="utf-8")
            hook_sh.chmod(0o755)
            scanned, errors = self.validator.validate_hook_scripts(tmppath)
            self.assertTrue(any(err.category == "SCRIPT_SYNTAX_ERROR" for err in errors))

    def test_validate_hook_scripts_unbounded_curl(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            hook_sh = tmppath / "unbounded.sh"
            hook_sh.write_text("#!/usr/bin/env bash\ncurl https://example.com\n", encoding="utf-8")
            hook_sh.chmod(0o755)
            scanned, errors = self.validator.validate_hook_scripts(tmppath)
            self.assertEqual(scanned, 1)
            network_errors = [e for e in errors if e.category == "SCRIPT_UNBOUNDED_NETWORK_CALL"]
            self.assertEqual(len(network_errors), 1)
            self.assertIn("--connect-timeout", network_errors[0].message)

    def test_validate_hook_scripts_bounded_curl(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            hook_sh = tmppath / "bounded.sh"
            hook_sh.write_text("#!/usr/bin/env bash\ncurl -s --connect-timeout 3 --max-time 10 https://example.com\n", encoding="utf-8")
            hook_sh.chmod(0o755)
            scanned, errors = self.validator.validate_hook_scripts(tmppath)
            self.assertEqual(scanned, 1)
            network_errors = [e for e in errors if e.category == "SCRIPT_UNBOUNDED_NETWORK_CALL"]
            self.assertEqual(len(network_errors), 0)

    def test_validate_shell_network_safety_false_positive_guard(self):
        test_script = """#!/usr/bin/env bash
# Comment mentioning curl and wget without timeouts
echo "Error: Neither curl nor wget is installed." >&2
printf "Failed to download bundle via curl or wget\\n" >&2
if ! command -v curl >/dev/null 2>&1; then
    echo "curl command missing"
fi
if ! command -v wget >/dev/null 2>&1; then
    echo "wget command missing"
fi
warn "Unable to invoke curl command line client"
# Actual bounded curl and wget calls
curl -fsSL --connect-timeout 10 --max-time 120 "$RELEASE_URL" -o "$DEST"
wget -q --timeout 120 "$FALLBACK_URL" -O "$DEST"
"""
        errors = self.validator.validate_shell_network_safety(Path("installer.sh"), test_script)
        network_errors = [e for e in errors if e.category == "SCRIPT_UNBOUNDED_NETWORK_CALL"]
        self.assertEqual(len(network_errors), 0, f"Expected 0 network errors, got: {network_errors}")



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
        skills_count = len([p for p in (REPO_ROOT / "skills").iterdir() if p.is_dir()])
        agents_count = len(list((REPO_ROOT / "agents").glob("*.md")))
        self.assertIn(f"{skills_count} skills", proc.stdout)
        self.assertIn(f"{agents_count} agents", proc.stdout)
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

    def test_cli_fails_on_primary_skill_line_ceiling_overflow(self):
        """[ERR-PROG-DISC-02] verify-plugin-integrity.sh exits 1 when a primary skill exceeds 250 lines."""
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "plugin.json").write_text('{"name": "agy-matt"}', encoding="utf-8")
            skill_dir = tmppath / "skills" / "implement"
            skill_dir.mkdir(parents=True)
            skill_file = skill_dir / "SKILL.md"
            header = "---\nname: implement\ndescription: Use when executing implementation.\n---\n# Implement\n\n## Common Rationalizations\n...\n\n## Red Flags\n...\n"
            extra = "\n".join(f"- line {i}" for i in range(251 - len(header.splitlines())))
            skill_file.write_text(header + extra + "\n", encoding="utf-8")

            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("SKILL_LINE_COUNT_EXCEEDED", proc.stdout)

    def test_cli_fails_on_skill_missing_name_or_description(self):
        """[ERR-PROG-DISC-02] verify-plugin-integrity.sh exits 1 when skill frontmatter is missing required attributes."""
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "plugin.json").write_text('{"name": "agy-matt"}', encoding="utf-8")
            skill_dir = tmppath / "skills" / "implement"
            skill_dir.mkdir(parents=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text(
                "---\ndescription: Use when executing implementation.\n---\n# Implement\n",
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
            self.assertIn("SKILL_FRONTMATTER_INVALID", proc.stdout)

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

    def test_cli_fails_on_broken_internal_link(self):
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            manifest = tmppath / "plugin.json"
            manifest.write_text('{"name": "agy-matt"}', encoding="utf-8")
            doc = tmppath / "README.md"
            doc.write_text("# Doc\n\nSee [Missing Doc](./missing-file.md)\n", encoding="utf-8")
            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("BROKEN_INTERNAL_LINK", proc.stdout)


class TestLinkIntegrityValidator(unittest.TestCase):
    def setUp(self):
        if LinkIntegrityValidator is None:
            self.fail("LinkIntegrityValidator could not be imported (RED phase)")
        self.validator = LinkIntegrityValidator()

    def test_validate_links_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skill_a = skills_dir / "skill-a"
            skill_a.mkdir(parents=True)
            skill_b = skills_dir / "skill-b"
            skill_b.mkdir(parents=True)

            (skill_b / "SKILL.md").write_text(
                "# Skill B\n\n## Local Heading\n\nLine 4\nLine 5\n",
                encoding="utf-8",
            )
            (skill_a / "SKILL.md").write_text(
                "# Skill A\n\n"
                "See [Skill B](../skill-b/SKILL.md) and [Anchor](../skill-b/SKILL.md#local-heading).\n"
                "Also check [Line Anchor](../skill-b/SKILL.md#L1-L5).\n"
                "External: [Google](https://google.com), [HTTP](http://test.org), [Mail](mailto:a@b.com), [UI](customization://pane).\n"
                "Code span: `[Ignore In Code](nonexistent-file.md)`.\n"
                "```markdown\n[Ignore In Fence](broken.md)\n```\n",
                encoding="utf-8",
            )
            scanned_files, link_count, errors = self.validator.validate_all(tmppath)
            self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {errors}")
            self.assertEqual(scanned_files, 2)
            self.assertGreaterEqual(link_count, 3)

    def test_validate_links_broken_relative_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            doc = tmppath / "README.md"
            doc.write_text("# Welcome\n\nLink to [Nowhere](./nonexistent.md)\n", encoding="utf-8")
            scanned_files, link_count, errors = self.validator.validate_all(tmppath)
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0].category, "BROKEN_INTERNAL_LINK")
            self.assertEqual(errors[0].line, 3)
            self.assertIn("nonexistent.md", errors[0].message)

    def test_validate_links_broken_heading_anchor(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            target = tmppath / "target.md"
            target.write_text("# Target\n\n## Existing Section\n", encoding="utf-8")
            source = tmppath / "source.md"
            source.write_text("# Source\n\n[Bad Anchor](./target.md#nonexistent-section)\n", encoding="utf-8")
            scanned_files, link_count, errors = self.validator.validate_all(tmppath)
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0].category, "BROKEN_ANCHOR")
            self.assertEqual(errors[0].line, 3)
            self.assertIn("nonexistent-section", errors[0].message)

    def test_validate_links_broken_line_anchor(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            target = tmppath / "target.md"
            target.write_text("# Target\nLine 2\n", encoding="utf-8")
            source = tmppath / "source.md"
            source.write_text("# Source\n\n[Bad Line](./target.md#L50-L60)\n", encoding="utf-8")
            scanned_files, link_count, errors = self.validator.validate_all(tmppath)
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0].category, "BROKEN_LINE_ANCHOR")
            self.assertEqual(errors[0].line, 3)

    def test_validate_links_workspace_uri(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")
            doc = tmppath / "README.md"
            doc.write_text(
                "# Readme\n\n[Rule](file:///srv/agy-workspaces/booster/agy-matt/rules/AGENTS.md)\n"
                "[Bad Rule](file:///srv/agy-workspaces/booster/agy-matt/rules/NONEXISTENT.md)\n",
                encoding="utf-8",
            )
            scanned_files, link_count, errors = self.validator.validate_all(tmppath)
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0].category, "BROKEN_INTERNAL_LINK")
            self.assertEqual(errors[0].line, 4)
            self.assertIn("NONEXISTENT.md", errors[0].message)

    def test_links_prog_disc_01_skill_line_ceiling_and_references(self):
        """[PROG-DISC-01] Soft ceiling <= 250 lines for primary skills with extraction to references."""
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        diag_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"

        self.assertTrue(implement_path.exists(), f"Missing {implement_path}")
        self.assertTrue(diag_path.exists(), f"Missing {diag_path}")

        implement_lines = len(implement_path.read_text(encoding="utf-8").splitlines())
        diag_lines = len(diag_path.read_text(encoding="utf-8").splitlines())

        self.assertLessEqual(
            implement_lines,
            250,
            f"skills/implement/SKILL.md has {implement_lines} lines; must be <= 250",
        )
        self.assertLessEqual(
            diag_lines,
            250,
            f"skills/diagnosing-bugs/SKILL.md has {diag_lines} lines; must be <= 250",
        )

        # Check extracted reference files exist and are non-empty
        err_recovery = REPO_ROOT / "skills" / "implement" / "references" / "error-handling-and-recovery.md"
        rat_red_flags = REPO_ROOT / "skills" / "implement" / "references" / "rationalizations-and-red-flags.md"
        probe_cat = REPO_ROOT / "skills" / "diagnosing-bugs" / "references" / "probe-catalogue-and-falsification.md"

        self.assertTrue(err_recovery.exists(), f"Missing {err_recovery}")
        self.assertTrue(rat_red_flags.exists(), f"Missing {rat_red_flags}")
        self.assertTrue(probe_cat.exists(), f"Missing {probe_cat}")

        self.assertGreater(len(err_recovery.read_text(encoding="utf-8").strip()), 0)
        self.assertGreater(len(rat_red_flags.read_text(encoding="utf-8").strip()), 0)
        self.assertGreater(len(probe_cat.read_text(encoding="utf-8").strip()), 0)

        # Check relative reference links exist in parent skills
        implement_content = implement_path.read_text(encoding="utf-8")
        diag_content = diag_path.read_text(encoding="utf-8")

        self.assertIn("references/error-handling-and-recovery.md", implement_content)
        self.assertIn("references/rationalizations-and-red-flags.md", implement_content)
        self.assertIn("references/probe-catalogue-and-falsification.md", diag_content)

        # Validate that all internal links in the skills and extracted reference docs resolve cleanly
        for path in (implement_path, diag_path, err_recovery, rat_red_flags, probe_cat):
            _, errs = self.validator.validate_file(path, REPO_ROOT)
            self.assertEqual(len(errs), 0, f"Link errors in {path.name}: {errs}")

    def test_links_err_prog_disc_01_broken_reference_link_rejection(self):
        """[ERR-PROG-DISC-01] Broken relative reference link or missing extracted reference file rejection."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            manifest = tmppath / "plugin.json"
            manifest.write_text('{"name": "agy-matt"}', encoding="utf-8")
            skills_dir = tmppath / "skills"
            skill_dir = skills_dir / "implement"
            skill_dir.mkdir(parents=True)
            refs_dir = skill_dir / "references"
            refs_dir.mkdir(parents=True)

            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text(
                "---\nname: implement\ndescription: Use when implementing.\n---\n"
                "# Implement\n\n"
                "See [Missing Recovery](references/missing-recovery.md) for details.\n",
                encoding="utf-8",
            )

            link_cnt, errors = self.validator.validate_file(skill_file, tmppath)
            broken_errs = [e for e in errors if e.category == "BROKEN_INTERNAL_LINK"]
            self.assertEqual(len(broken_errs), 1, f"Expected BROKEN_INTERNAL_LINK, got {errors}")
            self.assertIn("references/missing-recovery.md", broken_errs[0].message)

            # Test CLI failure
            cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
            proc = subprocess.run(
                [str(cli_path), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("BROKEN_INTERNAL_LINK", proc.stdout)

    def test_link_anchors_edge_prog_disc_02_bidirectional_navigation_and_collision_avoidance(self):
        """[EDGE-PROG-DISC-02] Assert bidirectional reference navigation and collision-free anchor integrity."""
        manifest_validator = ManifestValidator()
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        diag_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"

        errs_implement = manifest_validator.validate_skill_reference_navigation(implement_path)
        self.assertEqual(errs_implement, [], f"Implement reference navigation errors: {errs_implement}")

        errs_diag = manifest_validator.validate_skill_reference_navigation(diag_path)
        self.assertEqual(errs_diag, [], f"Diagnosing bugs reference navigation errors: {errs_diag}")

        # Seam anchors assertion
        err_recovery = REPO_ROOT / "skills" / "implement" / "references" / "error-handling-and-recovery.md"
        probe_cat = REPO_ROOT / "skills" / "diagnosing-bugs" / "references" / "probe-catalogue-and-falsification.md"

        self.assertIn("navigation_anchors", self.validator.extract_file_anchors(err_recovery))
        self.assertIn("navigation_anchors", self.validator.extract_file_anchors(probe_cat))

    def test_link_anchors_missing_backlink_rejection(self):
        """[EDGE-PROG-DISC-02] Reference document lacking a verified backlink triggers MISSING_BACKLINK."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "test-skill"
            skill_dir.mkdir(parents=True)
            refs_dir = skill_dir / "references"
            refs_dir.mkdir(parents=True)

            (skill_dir / "SKILL.md").write_text(
                "---\nname: test-skill\ndescription: Test skill. Use when testing.\n---\n# Test Skill\n\n## Section A\n",
                encoding="utf-8",
            )
            (refs_dir / "ref-without-backlink.md").write_text(
                "# Reference Doc\n\nNo link back to SKILL.md.\n",
                encoding="utf-8",
            )

            manifest_validator = ManifestValidator()
            errs = manifest_validator.validate_skill_reference_navigation(skill_dir / "SKILL.md")
            missing = [e for e in errs if e.category == "MISSING_BACKLINK"]
            self.assertEqual(len(missing), 1, f"Expected MISSING_BACKLINK, got: {errs}")
            self.assertIn("ref-without-backlink.md", missing[0].message)

    def test_link_anchors_heading_collision_rejection(self):
        """[EDGE-PROG-DISC-02] Shared heading anchors between SKILL.md and reference trigger ANCHOR_COLLISION."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "test-skill"
            skill_dir.mkdir(parents=True)
            refs_dir = skill_dir / "references"
            refs_dir.mkdir(parents=True)

            (skill_dir / "SKILL.md").write_text(
                "---\nname: test-skill\ndescription: Test skill. Use when testing.\n---\n# Test Skill\n\n## Common Rationalizations\nSome content\n",
                encoding="utf-8",
            )
            (refs_dir / "ref-colliding.md").write_text(
                "# Reference Doc\n\n[← Back to parent](../SKILL.md)\n\n## Common Rationalizations\nColliding section\n",
                encoding="utf-8",
            )

            manifest_validator = ManifestValidator()
            errs = manifest_validator.validate_skill_reference_navigation(skill_dir / "SKILL.md")
            collisions = [e for e in errs if e.category == "ANCHOR_COLLISION"]
            self.assertEqual(len(collisions), 1, f"Expected ANCHOR_COLLISION, got: {errs}")
            self.assertIn("common-rationalizations", collisions[0].message.lower())

    def test_link_anchors_intra_reference_collision_rejection(self):
        """[EDGE-PROG-DISC-02] Shared heading anchors between two reference documents trigger ANCHOR_COLLISION."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skill_dir = tmppath / "skills" / "test-skill"
            skill_dir.mkdir(parents=True)
            refs_dir = skill_dir / "references"
            refs_dir.mkdir(parents=True)

            (skill_dir / "SKILL.md").write_text(
                "---\nname: test-skill\ndescription: Test skill. Use when testing.\n---\n# Test Skill\n\n## Main Section\n",
                encoding="utf-8",
            )
            (refs_dir / "ref-a.md").write_text(
                "# Ref A\n\n[← Back to parent](../SKILL.md)\n\n## Shared Subtopic\nContent A\n",
                encoding="utf-8",
            )
            (refs_dir / "ref-b.md").write_text(
                "# Ref B\n\n[← Back to parent](../SKILL.md)\n\n## Shared Subtopic\nContent B\n",
                encoding="utf-8",
            )

            manifest_validator = ManifestValidator()
            errs = manifest_validator.validate_skill_reference_navigation(skill_dir / "SKILL.md")
            collisions = [e for e in errs if e.category == "ANCHOR_COLLISION"]
            self.assertEqual(len(collisions), 1, f"Expected ANCHOR_COLLISION, got: {errs}")
            self.assertIn("shared-subtopic", collisions[0].message.lower())


class TestHierarchicalWorkerIntegrityValidator(unittest.TestCase):
    """Verifies Hierarchical Subagent Orchestration & Context Hygiene invariants ([HIER-01], [DEPTH-01], [HYG-01], [HYG-02])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_validate_hierarchical_worker_invariants_live(self):
        scanned, errors = self.validator.validate_hierarchical_worker_invariants(REPO_ROOT)
        self.assertEqual(scanned, 5)
        self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {[e.message for e in errors]}")


class TestAdaptivePipelineIntegrityValidator(unittest.TestCase):
    """Verifies Adaptive Red-Green Micro-Worker Pipeline & Complexity Assessment invariants ([ORCH-01], [ORCH-02], [ORCH-03])."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_validate_adaptive_pipeline_invariants_live(self):
        scanned, errors = self.validator.validate_adaptive_pipeline_invariants(REPO_ROOT)
        self.assertEqual(scanned, 5)
        self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {[e.message for e in errors]}")


class TestUpstreamTicketStandardsIntegrityValidator(unittest.TestCase):
    """Verifies Upstream Ticket Standards, Cohesive Slice Sizing, Risk-Gated Micro-Swarm, and Ultra-Lean Brief invariants."""

    def setUp(self):
        self.validator = ManifestValidator()

    def test_validate_upstream_ticket_standards_live(self):
        scanned, errors = self.validator.validate_upstream_ticket_standards(REPO_ROOT)
        self.assertEqual(scanned, 3)
        self.assertEqual(len(errors), 0, f"Expected 0 errors, got: {[e.message for e in errors]}")

    def test_cohesive_slice_sizing_and_canonical_resolve_contracts(self) -> None:
        """[SLICE-COH-01] [DAG-PARSE-03] Enforces 4-6 cohesive scenarios and canonical agy-matt resolve across templates and skill."""
        to_tickets_text = (REPO_ROOT / "skills" / "to-tickets" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Cohesive Slice Sizing", to_tickets_text)
        self.assertTrue("4–6" in to_tickets_text or "4-6" in to_tickets_text)
        self.assertIn("agy-matt resolve", to_tickets_text)
        self.assertNotIn("maximum of 2", to_tickets_text.lower())
        self.assertNotIn('[ -f "./scripts/resolve-ticket.sh" ] &&', to_tickets_text)

        for tmpl_name in ("ticket-template-local.md", "ticket-template-github.md"):
            tmpl_text = (REPO_ROOT / "skills" / "to-tickets" / "resources" / tmpl_name).read_text(encoding="utf-8")
            self.assertTrue("4–6" in tmpl_text or "4-6" in tmpl_text, f"{tmpl_name} must specify 4-6 scenarios")
            self.assertIn("agy-matt resolve", tmpl_text, f"{tmpl_name} must specify canonical agy-matt resolve")
            self.assertNotIn('[ -f "./scripts/resolve-ticket.sh" ] &&', tmpl_text, f"{tmpl_name} must retire resolve-ticket.sh fallback chain")
            self.assertNotIn("max 2 scenarios", tmpl_text.lower(), f"{tmpl_name} must retire Max 2 scenarios")
            self.assertNotIn("<= 2 scenarios", tmpl_text.lower(), f"{tmpl_name} must retire <= 2 scenarios")

    def test_risk_gated_micro_swarm_and_ultra_lean_brief_live(self) -> None:
        """[MICRO-RISK-01] [LEAN-BRIEF-01] Verifies calibrated thresholds, <= 250 lines, and Ultra-Lean Step 5 handoffs."""
        imp_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        imp_lines = imp_path.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(imp_lines), 250, f"skills/implement/SKILL.md has {len(imp_lines)} lines; must be <= 250")

        scanned_s, errors_s = self.validator.validate_single_hop_builder_invariants(REPO_ROOT)
        self.assertEqual(scanned_s, 7)
        self.assertEqual(errors_s, [], f"Expected 0 single-hop builder errors, got: {[e.message for e in errors_s]}")

        scanned_a, errors_a = self.validator.validate_session_anchor_state_invariants(REPO_ROOT)
        self.assertGreaterEqual(scanned_a, 2)
        self.assertEqual(errors_a, [], f"Expected 0 session anchor state errors, got: {[e.message for e in errors_a]}")


class TestInstallerAssetParityGate(unittest.TestCase):
    """
    [PARITY-02] [ERR-PARITY-01]
    Verifies mechanical 11-asset installer parity, bytecode purging, and executable
    permission enforcement across all four distribution channels.
    """

    def setUp(self):
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def _create_mock_distribution_env(self, base_path: Path):
        """Helper to create minimal valid distribution scripts in a temp directory."""
        install_sh = base_path / "install.sh"
        scripts_dir = base_path / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        scripts_install = scripts_dir / "install.sh"
        scripts_enable = scripts_dir / "enable-in-project.sh"
        scripts_package = scripts_dir / "package-bundle.sh"

        valid_content = (
            "#!/usr/bin/env bash\n"
            "RUNTIME_ASSETS=(\n"
            '  "plugin.json"\n'
            '  "hooks.json"\n'
            '  "icon.png"\n'
            '  "README.md"\n'
            '  "skills"\n'
            '  "agents"\n'
            '  "rules"\n'
            '  "scripts"\n'
            '  "hooks"\n'
            '  "templates"\n'
            '  "schemas"\n'
            ")\n"
            'find "${TARGET_DIR}" -type d -name "__pycache__" -exec rm -rf {} +\n'
            'find "${TARGET_DIR}" -type f -name "*.pyc" -delete\n'
            'chmod -R +x "${TARGET_DIR}/scripts"\n'
            'chmod -R +x "${TARGET_DIR}/hooks"\n'
        )

        for p in (install_sh, scripts_install, scripts_enable, scripts_package):
            p.write_text(valid_content, encoding="utf-8")

        agy_matt_cli = scripts_dir / "agy-matt"
        agy_matt_cli.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
        agy_matt_cli.chmod(0o755)
        agy_matt_pkg = scripts_dir / "agy_matt"
        agy_matt_pkg.mkdir(parents=True, exist_ok=True)
        (agy_matt_pkg / "__init__.py").write_text("", encoding="utf-8")
        (agy_matt_pkg / "updater.py").write_text("# updater\n", encoding="utf-8")
        (agy_matt_pkg / "cli.py").write_text('subparsers.add_parser("update")\n', encoding="utf-8")

        uninstall_sh = base_path / "uninstall.sh"
        uninstall_sh.write_text('#!/usr/bin/env bash\nSCOPE="project"\n', encoding="utf-8")
        uninstall_sh.chmod(0o755)

        return install_sh, scripts_install, scripts_enable, scripts_package

    def test_installer_parity_live_repo(self):
        """[PARITY-02] Live repo distribution scripts conform to 11-asset bundle with zero errors."""
        scanned, errors = self.validator.validate_installer_asset_parity(REPO_ROOT)
        self.assertEqual(scanned, 4)
        self.assertEqual(errors, [], f"Expected 0 errors on live repo, got: {[e.format() for e in errors]}")

    def test_installer_parity_mock_clean(self):
        """[PARITY-02] Mocked clean distribution environment passes with 4 channels scanned."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            scanned, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(scanned, 4)
            self.assertEqual(errors, [])

    def test_installer_parity_missing_required_asset(self):
        """[ERR-PARITY-01] Omission of required asset (e.g. schemas) emits actionable ValidationError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            drifted_script = tmppath / "scripts" / "install.sh"
            bad_content = (
                "#!/usr/bin/env bash\n"
                "RUNTIME_ASSETS=(\n"
                '  "plugin.json"\n'
                '  "hooks.json"\n'
                '  "icon.png"\n'
                '  "README.md"\n'
                '  "skills"\n'
                '  "agents"\n'
                '  "rules"\n'
                '  "scripts"\n'
                '  "hooks"\n'
                '  "templates"\n'
                ")\n"
                'find "${TARGET_DIR}" -type d -name "__pycache__" -exec rm -rf {} +\n'
                'find "${TARGET_DIR}" -type f -name "*.pyc" -delete\n'
                'chmod -R +x "${TARGET_DIR}/scripts"\n'
                'chmod -R +x "${TARGET_DIR}/hooks"\n'
            )
            drifted_script.write_text(bad_content, encoding="utf-8")

            scanned, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(scanned, 4)
            self.assertEqual(len(errors), 1)
            err = errors[0]
            self.assertEqual(err.file_path, drifted_script)
            self.assertEqual(err.category, "INSTALLER_PARITY_VIOLATION")
            self.assertIn("schemas", err.message)
            self.assertIn("scripts/install.sh", err.message)

    def test_installer_parity_extraneous_authoring_asset(self):
        """[ERR-PARITY-01] Inclusion of unapproved authoring dir (e.g. tests or docs) emits ValidationError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            drifted_script = tmppath / "install.sh"
            bad_content = (
                "#!/usr/bin/env bash\n"
                "RUNTIME_ASSETS=(\n"
                '  "plugin.json"\n'
                '  "hooks.json"\n'
                '  "icon.png"\n'
                '  "README.md"\n'
                '  "skills"\n'
                '  "agents"\n'
                '  "rules"\n'
                '  "scripts"\n'
                '  "hooks"\n'
                '  "templates"\n'
                '  "schemas"\n'
                '  "tests"\n'
                '  "docs"\n'
                ")\n"
                'find "${TARGET_DIR}" -type d -name "__pycache__" -exec rm -rf {} +\n'
                'find "${TARGET_DIR}" -type f -name "*.pyc" -delete\n'
                'chmod -R +x "${TARGET_DIR}/scripts"\n'
                'chmod -R +x "${TARGET_DIR}/hooks"\n'
            )
            drifted_script.write_text(bad_content, encoding="utf-8")

            scanned, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(scanned, 4)
            self.assertEqual(len(errors), 1)
            err = errors[0]
            self.assertEqual(err.file_path, drifted_script)
            self.assertEqual(err.category, "INSTALLER_PARITY_VIOLATION")
            self.assertIn("tests", err.message)
            self.assertIn("docs", err.message)

    def test_installer_parity_missing_bytecode_purging(self):
        """[PARITY-02] Missing bytecode cache purging (__pycache__ or *.pyc) emits ValidationError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            drifted_script = tmppath / "scripts" / "package-bundle.sh"
            bad_content = (
                "#!/usr/bin/env bash\n"
                "RUNTIME_ASSETS=(\n"
                '  "plugin.json"\n'
                '  "hooks.json"\n'
                '  "icon.png"\n'
                '  "README.md"\n'
                '  "skills"\n'
                '  "agents"\n'
                '  "rules"\n'
                '  "scripts"\n'
                '  "hooks"\n'
                '  "templates"\n'
                '  "schemas"\n'
                ")\n"
                'chmod -R +x "${TARGET_DIR}/scripts"\n'
                'chmod -R +x "${TARGET_DIR}/hooks"\n'
            )
            drifted_script.write_text(bad_content, encoding="utf-8")

            scanned, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(scanned, 4)
            self.assertTrue(any(e.file_path == drifted_script and "__pycache__" in e.message for e in errors))

    def test_installer_parity_missing_executable_permissions(self):
        """[PARITY-02] Missing +x permission enforcement on scripts or hooks emits ValidationError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            drifted_script = tmppath / "scripts" / "enable-in-project.sh"
            bad_content = (
                "#!/usr/bin/env bash\n"
                "RUNTIME_ASSETS=(\n"
                '  "plugin.json"\n'
                '  "hooks.json"\n'
                '  "icon.png"\n'
                '  "README.md"\n'
                '  "skills"\n'
                '  "agents"\n'
                '  "rules"\n'
                '  "scripts"\n'
                '  "hooks"\n'
                '  "templates"\n'
                '  "schemas"\n'
                ")\n"
                'find "${TARGET_DIR}" -type d -name "__pycache__" -exec rm -rf {} +\n'
                'find "${TARGET_DIR}" -type f -name "*.pyc" -delete\n'
                'chmod -R +x "${TARGET_DIR}/scripts"\n'
            )
            drifted_script.write_text(bad_content, encoding="utf-8")

            scanned, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(scanned, 4)
            self.assertTrue(any(e.file_path == drifted_script and "hooks" in e.message for e in errors))

    def test_installer_parity_missing_channel_script(self):
        """[ERR-PARITY-01] Missing installer script emits INSTALLER_NOT_FOUND error."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            (tmppath / "install.sh").unlink()

            scanned, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(scanned, 4)
            self.assertTrue(any(e.category == "INSTALLER_NOT_FOUND" and "install.sh" in e.message for e in errors))

    def test_parity_04_live_repo_and_clean_fixture(self) -> None:
        """[PARITY-04] Live repo and clean fixture verify updater.py, update subcommand, and zero global/symlink regressions."""
        scanned, errors = self.validator.validate_installer_asset_parity(REPO_ROOT)
        self.assertEqual(scanned, 4)
        self.assertEqual(errors, [], f"Expected 0 errors on live repo, got: {[e.format() for e in errors]}")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            mock_scanned, mock_errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(mock_scanned, 4)
            self.assertEqual(mock_errors, [])

    def test_err_parity_04_rejects_global_scope_symlink_and_missing_updater_seams(self) -> None:
        """[ERR-PARITY-04] Rejects SCOPE='global', link_global_cli, .local/bin/agy-matt, ln -sfn ../.., and missing updater seams."""
        import subprocess

        # 1. SCOPE="global" in install.sh
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            install_sh, _, _, _ = self._create_mock_distribution_env(tmppath)
            install_sh.write_text(install_sh.read_text(encoding="utf-8") + '\nSCOPE="global"\n', encoding="utf-8")
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertTrue(
                any(
                    e.category == "INSTALLER_PARITY_VIOLATION"
                    and e.file_path == install_sh
                    and 'SCOPE="global"' in e.message
                    for e in errors
                ),
                f"Expected INSTALLER_PARITY_VIOLATION for SCOPE='global' in install.sh, got: {errors}",
            )

        # 2. SCOPE="global" in uninstall.sh
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            uninstall_sh = tmppath / "uninstall.sh"
            uninstall_sh.write_text('#!/usr/bin/env bash\nSCOPE="global"\n', encoding="utf-8")
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertTrue(
                any(
                    e.category == "INSTALLER_PARITY_VIOLATION"
                    and e.file_path == uninstall_sh
                    and 'SCOPE="global"' in e.message
                    for e in errors
                ),
                f"Expected INSTALLER_PARITY_VIOLATION for SCOPE='global' in uninstall.sh, got: {errors}",
            )

        # 3. link_global_cli in install.sh
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            install_sh, _, _, _ = self._create_mock_distribution_env(tmppath)
            install_sh.write_text(
                install_sh.read_text(encoding="utf-8") + "\nlink_global_cli() { :; }\n",
                encoding="utf-8",
            )
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertTrue(
                any(
                    e.category == "INSTALLER_PARITY_VIOLATION"
                    and e.file_path == install_sh
                    and "link_global_cli" in e.message
                    for e in errors
                ),
                f"Expected INSTALLER_PARITY_VIOLATION for link_global_cli in install.sh, got: {errors}",
            )

        # 4. .local/bin/agy-matt symlink creation in scripts/install.sh
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            _, scripts_install, _, _ = self._create_mock_distribution_env(tmppath)
            scripts_install.write_text(
                scripts_install.read_text(encoding="utf-8")
                + '\nln -sfn "${TARGET_DIR}/scripts/agy-matt" "${HOME}/.local/bin/agy-matt"\n',
                encoding="utf-8",
            )
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertTrue(
                any(
                    e.category == "INSTALLER_PARITY_VIOLATION"
                    and e.file_path == scripts_install
                    and ".local/bin/agy-matt" in e.message
                    for e in errors
                ),
                f"Expected INSTALLER_PARITY_VIOLATION for .local/bin/agy-matt in scripts/install.sh, got: {errors}",
            )

        # 5. ln -sfn ../.. in scripts/enable-in-project.sh (including quoted and flag-separated forms)
        for ln_variant in (
            '\nln -sfn ../.. "${TARGET_DIR}"\n',
            '\nln -sfn "../.." "${TARGET_DIR}"\n',
            '\nln -s -f -n ../.. "${TARGET_DIR}"\n',
        ):
            with tempfile.TemporaryDirectory() as tmpdir:
                tmppath = Path(tmpdir)
                _, _, scripts_enable, _ = self._create_mock_distribution_env(tmppath)
                scripts_enable.write_text(
                    scripts_enable.read_text(encoding="utf-8") + ln_variant,
                    encoding="utf-8",
                )
                _, errors = self.validator.validate_installer_asset_parity(tmppath)
                self.assertTrue(
                    any(
                        e.category == "INSTALLER_PARITY_VIOLATION"
                        and e.file_path == scripts_enable
                        and "ln -sfn ../.." in e.message
                        for e in errors
                    ),
                    f"Expected INSTALLER_PARITY_VIOLATION for {ln_variant.strip()!r} in scripts/enable-in-project.sh, got: {errors}",
                )

        # 5b. Single-quoted SCOPE='global' in install.sh and .local/bin/${PLUGIN_NAME} in install.sh
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            install_sh, _, _, _ = self._create_mock_distribution_env(tmppath)
            install_sh.write_text(
                install_sh.read_text(encoding="utf-8")
                + "\nSCOPE='global'\nln -sfn \"${TARGET_DIR}/scripts/agy-matt\" \"${HOME}/.local/bin/${PLUGIN_NAME}\"\n",
                encoding="utf-8",
            )
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertTrue(
                any(e.category == "INSTALLER_PARITY_VIOLATION" and e.file_path == install_sh and 'SCOPE="global"' in e.message for e in errors),
                f"Expected INSTALLER_PARITY_VIOLATION for SCOPE='global' in install.sh, got: {errors}",
            )
            self.assertTrue(
                any(e.category == "INSTALLER_PARITY_VIOLATION" and e.file_path == install_sh and ".local/bin/agy-matt" in e.message for e in errors),
                f"Expected INSTALLER_PARITY_VIOLATION for .local/bin/${{PLUGIN_NAME}} in install.sh, got: {errors}",
            )

        # 6. Missing scripts/agy_matt/updater.py
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            updater_py = tmppath / "scripts" / "agy_matt" / "updater.py"
            updater_py.unlink()
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertTrue(
                any(
                    e.category == "INSTALLER_PARITY_VIOLATION"
                    and e.file_path == updater_py
                    and "updater.py" in e.message
                    for e in errors
                ),
                f"Expected INSTALLER_PARITY_VIOLATION for missing updater.py, got: {errors}",
            )

        # 7. Unregistered or commented-out update subcommand in scripts/agy_matt/cli.py (plus exit code 1 check)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            cli_py = tmppath / "scripts" / "agy_matt" / "cli.py"
            cli_py.write_text('subparsers.add_parser("status")\n# subparsers.add_parser("update")\n', encoding="utf-8")
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertTrue(
                any(
                    e.category == "INSTALLER_PARITY_VIOLATION"
                    and e.file_path == cli_py
                    and "update" in e.message
                    for e in errors
                ),
                f"Expected INSTALLER_PARITY_VIOLATION for commented/unregistered update subcommand, got: {errors}",
            )
            verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", str(tmppath)],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("INSTALLER_PARITY_VIOLATION", proc.stdout + proc.stderr)

            # Multi-line add_parser(\n "update") passes cleanly
            cli_py.write_text('subparsers.add_parser(\n    "update",\n    help="Self-update",\n)\n', encoding="utf-8")
            _, multiline_errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(multiline_errors, [], f"Expected multiline add_parser('update') to pass, got: {multiline_errors}")

    def test_err_doc_hyg_01_rejects_agents_bloat_and_global_usage_instructions(self) -> None:
        """[ERR-DOC-HYG-01] Rejects root AGENTS.md > 4096 bytes and re-introduced global usage docs."""
        import contextlib
        import io
        import shutil

        # 1. Root AGENTS.md byte ceiling boundary: 4096 passes, 4097 fails
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_md = tmppath / "AGENTS.md"
            agents_md.write_text("x" * 4096, encoding="utf-8")
            _, ok_errors = self.validator.validate_workspace_docs_hygiene(tmppath)
            self.assertEqual(ok_errors, [], f"Expected exact 4096-byte AGENTS.md to pass, got: {ok_errors}")

            agents_md.write_text("x" * 4097, encoding="utf-8")
            _, errors = self.validator.validate_workspace_docs_hygiene(tmppath)
            self.assertTrue(
                any(e.category == "DOC_HYGIENE_VIOLATION" and e.file_path == agents_md and "4096" in e.message for e in errors),
                f"Expected DOC_HYGIENE_VIOLATION for AGENTS.md > 4096 bytes, got: {errors}",
            )

        # 2. Root AGENTS.md re-introducing --global
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            agents_md = tmppath / "AGENTS.md"
            agents_md.write_text("# Root\nRun `./install.sh --global`.\n", encoding="utf-8")
            _, errors = self.validator.validate_workspace_docs_hygiene(tmppath)
            self.assertTrue(
                any(e.category == "DOC_HYGIENE_VIOLATION" and e.file_path == agents_md and "--global" in e.message for e in errors),
                f"Expected DOC_HYGIENE_VIOLATION for --global in AGENTS.md, got: {errors}",
            )

        # 3. README.md allows ./uninstall.sh --purge-global, rejects git -C ~/.gemini/config/plugins/agy-matt pull and bare .local/bin/agy-matt
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            readme_md = tmppath / "README.md"
            readme_md.write_text("# README\nRun `./uninstall.sh --purge-global`.\n", encoding="utf-8")
            _, purge_errors = self.validator.validate_workspace_docs_hygiene(tmppath)
            self.assertEqual(purge_errors, [], f"Expected --purge-global to produce 0 errors, got: {purge_errors}")

            readme_md.write_text(
                "# README\nUpdate via `git -C ~/.gemini/config/plugins/agy-matt pull` or `.local/bin/agy-matt`.\n",
                encoding="utf-8",
            )
            _, errors = self.validator.validate_workspace_docs_hygiene(tmppath)
            self.assertTrue(
                any(e.category == "DOC_HYGIENE_VIOLATION" and e.file_path == readme_md and ".gemini/config/plugins/agy-matt" in e.message for e in errors),
                f"Expected DOC_HYGIENE_VIOLATION for git -C ~/.gemini/config/plugins/agy-matt pull in README.md, got: {errors}",
            )
            self.assertTrue(
                any(e.category == "DOC_HYGIENE_VIOLATION" and e.file_path == readme_md and ".local/bin/agy-matt" in e.message for e in errors),
                f"Expected DOC_HYGIENE_VIOLATION for bare .local/bin/agy-matt in README.md, got: {errors}",
            )

        # 3b. Skill directory prefixed 'retro-' (not 'skills/retro/') is NOT exempted
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            non_retro_skill = tmppath / "skills" / "retro-helper" / "SKILL.md"
            non_retro_skill.parent.mkdir(parents=True, exist_ok=True)
            non_retro_skill.write_text("# Helper\nDo not touch `.gemini/config/plugins/agy-matt`.\n", encoding="utf-8")
            _, errors = self.validator.validate_workspace_docs_hygiene(tmppath)
            self.assertTrue(
                any(e.category == "DOC_HYGIENE_VIOLATION" and e.file_path == non_retro_skill for e in errors),
                f"Expected skills/retro-helper/ not to be exempted, got: {errors}",
            )

        # 4. Active non-retro skill runbook re-introducing ~/.local/bin/agy-matt & full run_integrity_check wiring
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            for item in REPO_ROOT.iterdir():
                if item.name in (".git", "__pycache__", ".worktrees", ".scratch", ".mypy_cache"):
                    continue
                dst = tmppath / item.name
                if item.name == ".agents":
                    dst.mkdir(parents=True, exist_ok=True)
                    matt_gate = item / "matt-gate.json"
                    if matt_gate.is_file():
                        shutil.copy2(matt_gate, dst / "matt-gate.json")
                    continue
                if item.is_dir():
                    shutil.copytree(item, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
                elif item.is_file():
                    shutil.copy2(item, dst)

            baseline_buf = io.StringIO()
            with contextlib.redirect_stdout(baseline_buf):
                baseline_code = run_integrity_check(tmppath, verbose=False, no_color=True, check_collisions=False)
            self.assertEqual(baseline_code, 0, f"Expected clean baseline run_integrity_check == 0, got:\n{baseline_buf.getvalue()}")

            impl_skill = tmppath / "skills" / "implement" / "SKILL.md"
            orig_impl = impl_skill.read_text(encoding="utf-8")
            impl_skill.write_text(
                orig_impl + "\nRun `~/.local/bin/agy-matt resolve 01 abc`.\n",
                encoding="utf-8",
            )
            _, errors = self.validator.validate_workspace_docs_hygiene(tmppath)
            self.assertTrue(
                any(e.category == "DOC_HYGIENE_VIOLATION" and e.file_path == impl_skill and ".local/bin/agy-matt" in e.message for e in errors),
                f"Expected DOC_HYGIENE_VIOLATION for ~/.local/bin/agy-matt in non-retro skill, got: {errors}",
            )
            fail_buf = io.StringIO()
            with contextlib.redirect_stdout(fail_buf):
                exit_code = run_integrity_check(tmppath, verbose=False, no_color=True, check_collisions=False)
            self.assertEqual(exit_code, 1)
            self.assertIn("DOC_HYGIENE_VIOLATION", fail_buf.getvalue())

            impl_skill.write_text(orig_impl, encoding="utf-8")
            bloat_agents = tmppath / "AGENTS.md"
            bloat_agents.write_text("# Root\n" + ("x" * 4100), encoding="utf-8")
            bloat_buf = io.StringIO()
            with contextlib.redirect_stdout(bloat_buf):
                bloat_code = run_integrity_check(tmppath, verbose=False, no_color=True, check_collisions=False)
            self.assertEqual(bloat_code, 1)
            self.assertIn("DOC_HYGIENE_VIOLATION", bloat_buf.getvalue())

    def test_edge_doc_hyg_01_exempts_retro_consumer_plugin_boundary_guard(self) -> None:
        """[EDGE-DOC-HYG-01] Exempts skills/retro/ Consumer Plugin Boundary Guard references to ~/.gemini/config/plugins/agy-matt/**."""
        agents_md = REPO_ROOT / "AGENTS.md"
        self.assertLessEqual(agents_md.stat().st_size, 4096)

        scanned, errors = self.validator.validate_workspace_docs_hygiene(REPO_ROOT)
        self.assertGreaterEqual(scanned, 2)
        self.assertEqual(errors, [], f"Expected 0 doc hygiene errors on live repo, got: {[e.format() for e in errors]}")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            retro_skill = tmppath / "skills" / "retro" / "SKILL.md"
            retro_tmpl = tmppath / "skills" / "retro" / "resources" / "retro-artifact-template.md"
            retro_skill.parent.mkdir(parents=True, exist_ok=True)
            retro_tmpl.parent.mkdir(parents=True, exist_ok=True)
            retro_skill.write_text((REPO_ROOT / "skills" / "retro" / "SKILL.md").read_text(encoding="utf-8"), encoding="utf-8")
            retro_tmpl.write_text(
                (REPO_ROOT / "skills" / "retro" / "resources" / "retro-artifact-template.md").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (tmppath / "AGENTS.md").write_text((REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8"), encoding="utf-8")
            (tmppath / "README.md").write_text((REPO_ROOT / "README.md").read_text(encoding="utf-8"), encoding="utf-8")

            _, fixture_errors = self.validator.validate_workspace_docs_hygiene(tmppath)
            self.assertEqual(fixture_errors, [], f"Expected 0 errors when skills/retro/ guard is present, got: {fixture_errors}")


class TestModularSubagentOrchestrationRules(unittest.TestCase):
    """
    Test suite for Ticket 04: Modular Subagent Orchestration Architecture and Include Composition.
    Verifies scenarios [ORCH-MOD-01] and [ERR-ORCH-MOD-01].
    """

    def setUp(self):
        self.validator = ManifestValidator() if ManifestValidator is not None else None
        self.assertTrue(self.validator is not None, "ManifestValidator must be importable")

    def test_rules_orch_mod_01_modular_decomposition_and_include_composition(self):
        """[ORCH-MOD-01] Modular decomposition into rules/orchestration/ and composition via native include directives."""
        orch_master = REPO_ROOT / "rules" / "subagent-orchestration.md"
        self.assertTrue(orch_master.is_file(), "rules/subagent-orchestration.md must exist")
        content = orch_master.read_text(encoding="utf-8")

        # Must retain canonical preamble contracts
        self.assertIn("## 1. The Anti-Monolithic Invariant", content)
        self.assertIn("## 2. The 8 Automatic Delegation Triggers", content)
        self.assertIn("## 3. Context Pointer Discipline & The Structured Subagent Brief", content)
        self.assertIn("## 4. Swarm Orchestration & Concurrency Lifecycle", content)

        # Must retain 6-field brief schema tags
        for tag in (
            "<role_and_objective>",
            "<context_pointers>",
            "<architectural_seam>",
            "<verification_gate>",
            "<strict_guardrails>",
            "<completion_protocol>",
        ):
            self.assertIn(tag, content, f"subagent-orchestration.md must retain brief tag '{tag}'")

        # Must compose modular triggers via native Antigravity include directives
        required_directives = [
            ("trigger-a", "orchestration/trigger-a-spec-and-implementation.md"),
            ("trigger-b", "orchestration/trigger-b-code-review.md"),
            ("trigger-c", "orchestration/trigger-c-bug-diagnosis.md"),
            ("trigger-d-f", "orchestration/trigger-d-f-research-and-spikes.md"),
            ("trigger-e", "orchestration/trigger-e-design-swarm.md"),
            ("trigger-g-h", "orchestration/trigger-g-h-triage-and-security.md"),
        ]
        for label, rel_path in required_directives:
            pattern = rf"@\[{re.escape(label)}\]\({re.escape(rel_path)}\)"
            self.assertRegex(
                content,
                pattern,
                f"rules/subagent-orchestration.md must include '{rel_path}' with label '{label}'",
            )

        # Decomposed trigger modules directory and files
        orch_dir = REPO_ROOT / "rules" / "orchestration"
        self.assertTrue(orch_dir.is_dir(), "rules/orchestration/ directory must exist")

        for label, rel_path in required_directives:
            trigger_file = REPO_ROOT / "rules" / rel_path
            self.assertTrue(trigger_file.is_file(), f"Modular trigger file '{trigger_file}' must exist")
            trigger_text = trigger_file.read_text(encoding="utf-8")
            self.assertTrue(trigger_text.strip(), f"Modular trigger file '{trigger_file}' must not be empty")

        # Check self-contained trigger content preservation
        trigger_a_text = (orch_dir / "trigger-a-spec-and-implementation.md").read_text(encoding="utf-8")
        self.assertIn("Trigger A", trigger_a_text)
        self.assertNotIn("Sub-Trigger A1", trigger_a_text)
        self.assertIn("Sub-Trigger A2", trigger_a_text)
        self.assertIn("Sub-Trigger A3", trigger_a_text)
        self.assertIn("Sub-Trigger A4", trigger_a_text)
        self.assertIn("spec-implementer", trigger_a_text)

        trigger_b_text = (orch_dir / "trigger-b-code-review.md").read_text(encoding="utf-8")
        self.assertIn("Trigger B", trigger_b_text)
        self.assertIn("code-reviewer", trigger_b_text)

        trigger_c_text = (orch_dir / "trigger-c-bug-diagnosis.md").read_text(encoding="utf-8")
        self.assertIn("Trigger C", trigger_c_text)
        self.assertIn("bug-diagnoser", trigger_c_text)
        self.assertIn("Attack the Premise", trigger_c_text)

        trigger_df_text = (orch_dir / "trigger-d-f-research-and-spikes.md").read_text(encoding="utf-8")
        self.assertIn("Trigger D", trigger_df_text)
        self.assertIn("primary-researcher", trigger_df_text)
        self.assertIn("Trigger F", trigger_df_text)
        self.assertIn("prototype-builder", trigger_df_text)

        trigger_e_text = (orch_dir / "trigger-e-design-swarm.md").read_text(encoding="utf-8")
        self.assertIn("Trigger E", trigger_e_text)
        self.assertIn("design-explorer", trigger_e_text)

        trigger_gh_text = (orch_dir / "trigger-g-h-triage-and-security.md").read_text(encoding="utf-8")
        self.assertIn("Trigger G", trigger_gh_text)
        self.assertIn("issue-triager", trigger_gh_text)
        self.assertIn("Trigger H", trigger_gh_text)
        self.assertIn("security-auditor", trigger_gh_text)

    def test_rules_err_orch_mod_01_missing_trigger_include_target_rejection(self):
        """[ERR-ORCH-MOD-01] Missing or malformed trigger include target error rejection."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)

            # Master composer AGENTS.md
            (rules_dir / "AGENTS.md").write_text(
                "# Standards\n@[behavior](gemini-behavior-guardrails.md)\n@[ops](operational-invariants.md)\n@[code](code-quality-invariants.md)\n",
                encoding="utf-8",
            )
            for tricameral in ("gemini-behavior-guardrails.md", "operational-invariants.md", "code-quality-invariants.md"):
                (rules_dir / tricameral).write_text(f"# {tricameral}\nContent\n", encoding="utf-8")

            # Orchestration master entrypoint with a broken include target
            broken_orch = (
                "# Autonomous Subagent Orchestration & Delegation Rules\n\n"
                "@[broken-trigger](orchestration/missing-trigger.md)\n"
            )
            orch_path = rules_dir / "subagent-orchestration.md"
            orch_path.write_text(broken_orch, encoding="utf-8")

            # validate_rules must detect broken include directive in rules directory
            scanned, errors = self.validator.validate_rules(rules_dir)
            target_errors = [e for e in errors if e.category == "RULE_INCLUDE_TARGET_NOT_FOUND"]
            self.assertTrue(len(target_errors) >= 1, f"Expected RULE_INCLUDE_TARGET_NOT_FOUND, got: {[e.message for e in errors]}")
            err = target_errors[0]
            self.assertEqual(err.file_path, orch_path)
            self.assertIn("broken-trigger", err.message)
            self.assertIn("orchestration/missing-trigger.md", err.message)

            # validate_rule_size_limit directly on the file must also detect the broken include
            size, size_errors = self.validator.validate_rule_size_limit(orch_path)
            size_target_errors = [e for e in size_errors if e.category == "RULE_INCLUDE_TARGET_NOT_FOUND"]
            self.assertTrue(len(size_target_errors) >= 1, f"Expected size limit validator to report broken target, got: {size_errors}")
            err_size = size_target_errors[0]
            self.assertEqual(err_size.file_path, orch_path)
            self.assertIn("broken-trigger", err_size.message)
            self.assertIn("orchestration/missing-trigger.md", err_size.message)

    def test_rules_orch_01_trigger_d_activation_and_research_swarm_governance(self) -> None:
        """[ORCH-01] Trigger D automatic activation on external dependency/API ambiguity and two-stage swarm governance."""
        orch_dir = REPO_ROOT / "rules" / "orchestration"
        trigger_df_file = orch_dir / "trigger-d-f-research-and-spikes.md"
        self.assertTrue(trigger_df_file.is_file(), "trigger-d-f-research-and-spikes.md must exist")
        trigger_df_text = trigger_df_file.read_text(encoding="utf-8")

        # Must define Trigger D heading with explicit anchor #trigger_d
        self.assertRegex(trigger_df_text, r"Trigger D:.*?(?:\{#trigger_d\}|<a id=\"trigger_d\">)", "Must include Trigger D with #trigger_d anchor")

        # Must codify Scenario [ORCH-01]
        self.assertIn("[ORCH-01]", trigger_df_text, "trigger-d-f-research-and-spikes.md must reference scenario [ORCH-01]")
        self.assertIn("Two-Stage Ephemeral Boost Swarm", trigger_df_text)
        self.assertIn("Stage 1", trigger_df_text)
        self.assertIn("Thesis Builder", trigger_df_text)
        self.assertIn("Stage 2", trigger_df_text)
        self.assertIn("Adversarial Fact-Checker", trigger_df_text)
        self.assertIn("Three-Tag", trigger_df_text)

        # Must mention parent workflow resumption upon completion
        self.assertIn("cited empirical findings", trigger_df_text)

        # rules/subagent-orchestration.md must contain anchor #triggers and reference Trigger D governance
        orch_master = REPO_ROOT / "rules" / "subagent-orchestration.md"
        master_text = orch_master.read_text(encoding="utf-8")
        self.assertRegex(master_text, r"(?:\{#triggers\}|<a id=\"triggers\">)", "subagent-orchestration.md must include #triggers anchor")
        self.assertIn("Trigger D", master_text)

    def test_rules_orch_02_trigger_d_tool_confinement_and_anti_nesting(self) -> None:
        """[ORCH-02] Confinement of research subagents to read-only tools and structural ban on recursive nesting."""
        orch_dir = REPO_ROOT / "rules" / "orchestration"
        trigger_df_file = orch_dir / "trigger-d-f-research-and-spikes.md"
        trigger_df_text = trigger_df_file.read_text(encoding="utf-8")

        # Must codify Scenario [ORCH-02]
        self.assertIn("[ORCH-02]", trigger_df_text, "trigger-d-f-research-and-spikes.md must reference scenario [ORCH-02]")
        self.assertIn("read-only", trigger_df_text.lower())
        self.assertTrue(
            "recursive subagent" in trigger_df_text.lower() or "anti-nesting" in trigger_df_text.lower(),
            "trigger-d-f-research-and-spikes.md must enforce structural ban on recursive subagent nesting",
        )

        # Verify agents/primary-researcher.md has strictly confined read-only tools
        agent_file = REPO_ROOT / "agents" / "primary-researcher.md"
        self.assertTrue(agent_file.is_file(), "agents/primary-researcher.md must exist")
        agent_frontmatter = parse_frontmatter(agent_file.read_text(encoding="utf-8"))
        agent_tools = agent_frontmatter.get("tools", [])
        self.assertNotIn("invoke_subagent", agent_tools, "primary-researcher must be deprived of invoke_subagent")
        self.assertNotIn("define_subagent", agent_tools, "primary-researcher must be deprived of define_subagent")
        self.assertNotIn("run_command", agent_tools, "primary-researcher must be deprived of run_command")


class TestRuleSizeCeilingAndCircularIncludeProtection(unittest.TestCase):
    """
    Test suite for Ticket 05: Rule Size Ceiling Boundary and Circular Reference Protection.
    Verifies scenarios [EDGE-ORCH-MOD-01] and [ERR-ORCH-MOD-02].
    """

    def setUp(self):
        self.validator = ManifestValidator() if ManifestValidator is not None else None
        self.assertTrue(self.validator is not None, "ManifestValidator must be importable")

    def test_rule_size_edge_orch_mod_01_composed_rule_ceiling_boundary(self):
        """[EDGE-ORCH-MOD-01] Composed rule size ceiling boundary compliance under 20,000 bytes."""
        # 1. Real repo Master Composer rules/AGENTS.md and included rules must be <= 20,000 bytes
        real_size, real_errors = self.validator.validate_rule_size_limit(REPO_ROOT / "rules")
        self.assertEqual(real_errors, [], f"Real rules must have 0 size errors, got: {real_errors}")
        self.assertLessEqual(real_size, 20_000, f"Real rules footprint ({real_size} bytes) must be <= 20,000 bytes")
        self.assertGreater(real_size, 0)

        # 2. Mock modular rule hierarchy under 20,000 bytes passes cleanly
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            orch_dir = rules_dir / "orchestration"
            orch_dir.mkdir(parents=True)

            (rules_dir / "AGENTS.md").write_text(
                "# Standards\n@[behavior](behavior.md)\n@[ops](operational.md)\n",
                encoding="utf-8",
            )
            (rules_dir / "behavior.md").write_text("Behavior rules\n", encoding="utf-8")
            (rules_dir / "operational.md").write_text("Operational rules\n@[orch](orchestration/trigger-a.md)\n", encoding="utf-8")
            (orch_dir / "trigger-a.md").write_text("Trigger A modular content\n", encoding="utf-8")

            size, errors = self.validator.validate_rule_size_limit(rules_dir)
            self.assertEqual(errors, [])
            self.assertLessEqual(size, 20_000)
            self.assertGreater(size, 0)

        # 3. Mock document exceeding 20,000 bytes is rejected with RULE_SIZE_LIMIT_EXCEEDED detailing byte count and overflow
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            orch_dir = rules_dir / "orchestration"
            orch_dir.mkdir(parents=True)

            (rules_dir / "AGENTS.md").write_text(
                "# Standards\n@[bloat](orchestration/bloat-trigger.md)\n",
                encoding="utf-8",
            )
            (orch_dir / "bloat-trigger.md").write_text("X" * 21_500, encoding="utf-8")

            size, errors = self.validator.validate_rule_size_limit(rules_dir)
            self.assertGreater(size, 20_000)
            size_errors = [e for e in errors if e.category == "RULE_SIZE_LIMIT_EXCEEDED"]
            self.assertTrue(len(size_errors) >= 1, f"Expected RULE_SIZE_LIMIT_EXCEEDED, got: {errors}")
            err = size_errors[0]
            self.assertIn(str(size), err.message)
            overflow = size - 20_000
            self.assertIn(str(overflow), err.message)

    def test_rule_size_err_orch_mod_02_circular_include_recursion_rejection(self):
        """[ERR-ORCH-MOD-02] Circular include recursion detection and cycle path identification."""
        # Scenario A: trigger-a referencing ../subagent-orchestration.md
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            orch_dir = rules_dir / "orchestration"
            orch_dir.mkdir(parents=True)

            orch_master = rules_dir / "subagent-orchestration.md"
            trigger_a = orch_dir / "trigger-a-spec-and-implementation.md"

            orch_master.write_text(
                "# Orchestration\n@[trigger-a](orchestration/trigger-a-spec-and-implementation.md)\n",
                encoding="utf-8",
            )
            trigger_a.write_text(
                "# Trigger A\n@[circular-orch](../subagent-orchestration.md)\n",
                encoding="utf-8",
            )

            size, errors = self.validator.validate_rule_size_limit(orch_master)
            circ_errors = [e for e in errors if e.category == "RULE_CIRCULAR_INCLUDE"]
            self.assertTrue(len(circ_errors) >= 1, f"Expected RULE_CIRCULAR_INCLUDE, got: {errors}")
            err = circ_errors[0]
            self.assertIn("subagent-orchestration.md", err.message)
            self.assertIn("trigger-a-spec-and-implementation.md", err.message)
            self.assertIn("->", err.message)

        # Scenario B: cyclic dependency between trigger files (trigger-a <-> trigger-b)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            orch_dir = rules_dir / "orchestration"
            orch_dir.mkdir(parents=True)

            trigger_a = orch_dir / "trigger-a.md"
            trigger_b = orch_dir / "trigger-b.md"

            trigger_a.write_text("# Trigger A\n@[to-b](trigger-b.md)\n", encoding="utf-8")
            trigger_b.write_text("# Trigger B\n@[to-a](trigger-a.md)\n", encoding="utf-8")

            size, errors = self.validator.validate_rule_size_limit(trigger_a)
            circ_errors = [e for e in errors if e.category == "RULE_CIRCULAR_INCLUDE"]
            self.assertTrue(len(circ_errors) >= 1, f"Expected RULE_CIRCULAR_INCLUDE, got: {errors}")
            err = circ_errors[0]
            self.assertIn("trigger-a.md", err.message)
            self.assertIn("trigger-b.md", err.message)
            self.assertIn("->", err.message)

    def test_rule_size_err_orch_mod_02_unreadable_rule_permission_failure_rejection(self):
        """[ERR-ORCH-MOD-02] Unreadable rule file permission failure rejection with code FILE_READ_ERROR."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            orch_dir = rules_dir / "orchestration"
            orch_dir.mkdir(parents=True)

            orch_master = rules_dir / "subagent-orchestration.md"
            trigger_unreadable = orch_dir / "trigger-unreadable.md"

            orch_master.write_text(
                "# Orchestration\n@[unreadable](orchestration/trigger-unreadable.md)\n",
                encoding="utf-8",
            )
            trigger_unreadable.write_text("# Unreadable content\n", encoding="utf-8")
            trigger_unreadable.chmod(0)

            try:
                size, errors = self.validator.validate_rule_size_limit(orch_master)
                read_errors = [e for e in errors if e.category == "FILE_READ_ERROR"]
                self.assertTrue(len(read_errors) >= 1, f"Expected FILE_READ_ERROR, got: {errors}")
                err = read_errors[0]
                self.assertEqual(err.file_path, trigger_unreadable)
                self.assertIn("Could not read rule file", err.message)
            finally:
                trigger_unreadable.chmod(0o644)


class TestModularPolyglotStandardsRules(unittest.TestCase):
    """
    Test suite for Ticket 01: Modular Polyglot Standards Rule and Include Composition.
    Verifies scenarios [POLY-RULE-01] and [ERR-POLY-RULE-01].
    """

    def setUp(self):
        self.validator = ManifestValidator() if ManifestValidator is not None else None
        self.assertTrue(self.validator is not None, "ManifestValidator must be importable")

    def test_rules_poly_rule_01_dynamic_inclusion_of_polyglot_standards_in_master_composer(self):
        """[POLY-RULE-01] Dynamic inclusion of polyglot standards in Master Composer."""
        master_composer = REPO_ROOT / "rules" / "AGENTS.md"
        self.assertTrue(master_composer.is_file(), "rules/AGENTS.md must exist")
        composer_content = master_composer.read_text(encoding="utf-8")

        # Must include @[polyglot-standards](polyglot-standards.md)
        self.assertIn("@[polyglot-standards](polyglot-standards.md)", composer_content)

        polyglot_rule = REPO_ROOT / "rules" / "polyglot-standards.md"
        self.assertTrue(polyglot_rule.is_file(), "rules/polyglot-standards.md must exist")
        polyglot_content = polyglot_rule.read_text(encoding="utf-8")

        # Python: strict mypy compliance, Pydantic v2 / schema boundary validation, bracketed type ignore codes, no unchecked Any
        self.assertIn("mypy", polyglot_content)
        self.assertIn("--strict", polyglot_content)
        self.assertIn("Pydantic", polyglot_content)
        self.assertIn("# type: ignore[", polyglot_content)
        self.assertIn("Any", polyglot_content)

        # Go: minimal consumer-defined interfaces, fmt.Errorf("...: %w", err) wrapping, comma-ok assertions, table-driven tests with t.Parallel()
        self.assertIn("interface", polyglot_content.lower())
        self.assertIn("%w", polyglot_content)
        self.assertIn("comma-ok", polyglot_content)
        self.assertIn("t.Parallel()", polyglot_content)

        # Rust: ownership/borrow discipline, ban unneeded .clone(), exhaustive Result/Option with ?, ban blind .unwrap()/.expect(), Serde boundary deserialization
        self.assertIn(".clone()", polyglot_content)
        self.assertIn("Result", polyglot_content)
        self.assertIn("Option", polyglot_content)
        self.assertIn(".unwrap()", polyglot_content)
        self.assertIn("Serde", polyglot_content)

    def test_rules_err_poly_rule_01_progressive_disclosure_line_ceiling_breach_rejection(self):
        """[ERR-POLY-RULE-01] Progressive disclosure line ceiling breach rejection."""
        polyglot_rule = REPO_ROOT / "rules" / "polyglot-standards.md"
        if polyglot_rule.is_file():
            content = polyglot_rule.read_text(encoding="utf-8")
            line_count = len(content.splitlines())
            byte_count = len(content.encode("utf-8"))
            self.assertLessEqual(line_count, 150, f"rules/polyglot-standards.md exceeds 150 lines: {line_count}")
            self.assertLess(byte_count, 8192, f"rules/polyglot-standards.md exceeds 8 KB: {byte_count} bytes")

        # In mock directory: line count breach (> 150 lines) is rejected with RULE_SIZE_EXCEEDED
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            for tr in ("gemini-behavior-guardrails.md", "operational-invariants.md", "code-quality-invariants.md"):
                (rules_dir / tr).write_text(f"# {tr}\n", encoding="utf-8")
            (rules_dir / "AGENTS.md").write_text(
                "# Master\n"
                "@[behavior-guardrails](gemini-behavior-guardrails.md)\n"
                "@[operational-invariants](operational-invariants.md)\n"
                "@[code-quality-invariants](code-quality-invariants.md)\n"
                "@[polyglot-standards](polyglot-standards.md)\n",
                encoding="utf-8",
            )
            # Create a 155-line polyglot-standards.md
            lines_content = "\n".join([f"# Line {i}" for i in range(155)]) + "\n"
            (rules_dir / "polyglot-standards.md").write_text(lines_content, encoding="utf-8")

            _, errors = self.validator.validate_rules(rules_dir)
            size_errors = [e for e in errors if e.category == "RULE_SIZE_EXCEEDED"]
            self.assertTrue(len(size_errors) >= 1, f"Expected RULE_SIZE_EXCEEDED for > 150 lines, got: {errors}")

        # In mock directory: byte size breach (>= 8 KB / 8,192 bytes) is rejected with RULE_SIZE_EXCEEDED
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            for tr in ("gemini-behavior-guardrails.md", "operational-invariants.md", "code-quality-invariants.md"):
                (rules_dir / tr).write_text(f"# {tr}\n", encoding="utf-8")
            (rules_dir / "AGENTS.md").write_text(
                "# Master\n"
                "@[behavior-guardrails](gemini-behavior-guardrails.md)\n"
                "@[operational-invariants](operational-invariants.md)\n"
                "@[code-quality-invariants](code-quality-invariants.md)\n"
                "@[polyglot-standards](polyglot-standards.md)\n",
                encoding="utf-8",
            )
            # Create a file under 150 lines but >= 8192 bytes
            heavy_content = ("# Heavy polyglot content\n" + ("A" * 100 + "\n") * 82)
            (rules_dir / "polyglot-standards.md").write_text(heavy_content, encoding="utf-8")

            _, errors = self.validator.validate_rules(rules_dir)
            size_errors = [e for e in errors if e.category == "RULE_SIZE_EXCEEDED"]
            self.assertTrue(len(size_errors) >= 1, f"Expected RULE_SIZE_EXCEEDED for >= 8 KB, got: {errors}")


class TestManifestValidatorPolyglotRuleInclusionAndSizeCeiling(unittest.TestCase):
    """
    Test suite for Ticket 03: ManifestValidator Polyglot Rule Inclusion and Size Ceiling Validation.
    Verifies scenarios [INTEG-POLY-02] and [ERR-INTEG-POLY-02].
    """

    def setUp(self):
        self.validator = ManifestValidator() if ManifestValidator is not None else None
        self.assertTrue(self.validator is not None, "ManifestValidator must be importable")

    def test_rules_integ_poly_02_master_composer_polyglot_rule_inclusion_validation(self):
        """[INTEG-POLY-02] Master Composer polyglot rule inclusion validation."""
        # 1. Real repository verification: rules/polyglot-standards.md exists, non-empty,
        # included in rules/AGENTS.md via @[polyglot-standards](polyglot-standards.md),
        # complies with size ceiling (<= 150 lines, < 8192 bytes), and validate_rules reports 0 errors.
        polyglot_rule = REPO_ROOT / "rules" / "polyglot-standards.md"
        self.assertTrue(polyglot_rule.is_file(), "rules/polyglot-standards.md must exist on disk")
        content = polyglot_rule.read_text(encoding="utf-8")
        self.assertTrue(content.strip(), "rules/polyglot-standards.md must be non-empty")
        lines = len(content.splitlines())
        bytes_len = len(content.encode("utf-8"))
        self.assertLessEqual(lines, 150, f"Line count {lines} exceeds 150 lines")
        self.assertLess(bytes_len, 8192, f"Byte size {bytes_len} exceeds 8192 bytes")

        scanned, errors = self.validator.validate_rules(REPO_ROOT / "rules")
        polyglot_errors = [e for e in errors if "polyglot-standards" in str(e.file_path) or "polyglot" in e.message.lower()]
        self.assertEqual(polyglot_errors, [], f"Expected 0 polyglot rule errors in real repo, got: {polyglot_errors}")

        # 2. Mock plugin rules directory: missing polyglot-standards.md reports RULE_NOT_FOUND
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "plugin.json").write_text('{"name": "test-plugin"}', encoding="utf-8")
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            for tr in ("gemini-behavior-guardrails.md", "operational-invariants.md", "code-quality-invariants.md"):
                (rules_dir / tr).write_text(f"# {tr}\n", encoding="utf-8")
            (rules_dir / "AGENTS.md").write_text(
                "# Master\n"
                "@[behavior-guardrails](gemini-behavior-guardrails.md)\n"
                "@[operational-invariants](operational-invariants.md)\n"
                "@[code-quality-invariants](code-quality-invariants.md)\n"
                "@[polyglot-standards](polyglot-standards.md)\n",
                encoding="utf-8",
            )
            # polyglot-standards.md is not created
            _, errors = self.validator.validate_rules(rules_dir)
            not_found_errors = [e for e in errors if e.category == "RULE_NOT_FOUND" and "polyglot-standards" in str(e.file_path)]
            self.assertTrue(len(not_found_errors) >= 1, f"Expected RULE_NOT_FOUND for missing polyglot-standards.md, got: {errors}")

        # 3. Mock plugin rules directory: empty polyglot-standards.md reports RULE_EMPTY
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "plugin.json").write_text('{"name": "test-plugin"}', encoding="utf-8")
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            for tr in ("gemini-behavior-guardrails.md", "operational-invariants.md", "code-quality-invariants.md"):
                (rules_dir / tr).write_text(f"# {tr}\n", encoding="utf-8")
            (rules_dir / "AGENTS.md").write_text(
                "# Master\n"
                "@[behavior-guardrails](gemini-behavior-guardrails.md)\n"
                "@[operational-invariants](operational-invariants.md)\n"
                "@[code-quality-invariants](code-quality-invariants.md)\n"
                "@[polyglot-standards](polyglot-standards.md)\n",
                encoding="utf-8",
            )
            (rules_dir / "polyglot-standards.md").write_text("   \n\n  ", encoding="utf-8")
            _, errors = self.validator.validate_rules(rules_dir)
            empty_errors = [e for e in errors if e.category == "RULE_EMPTY" and "polyglot-standards" in str(e.file_path)]
            self.assertTrue(len(empty_errors) >= 1, f"Expected RULE_EMPTY for empty polyglot-standards.md, got: {errors}")

    def test_rules_err_integ_poly_02_rejection_of_uncomposed_polyglot_rule_file(self):
        """[ERR-INTEG-POLY-02] Rejection of uncomposed polyglot rule file."""
        # 1. polyglot-standards.md exists on disk but is omitted from rules/AGENTS.md
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            for tr in ("gemini-behavior-guardrails.md", "operational-invariants.md", "code-quality-invariants.md"):
                (rules_dir / tr).write_text(f"# {tr}\n", encoding="utf-8")
            (rules_dir / "AGENTS.md").write_text(
                "# Master\n"
                "@[behavior-guardrails](gemini-behavior-guardrails.md)\n"
                "@[operational-invariants](operational-invariants.md)\n"
                "@[code-quality-invariants](code-quality-invariants.md)\n",
                encoding="utf-8",
            )
            (rules_dir / "polyglot-standards.md").write_text("# Polyglot Standards\nValid content\n", encoding="utf-8")

            _, errors = self.validator.validate_rules(rules_dir)
            not_included = [e for e in errors if e.category == "RULE_NOT_INCLUDED"]
            self.assertTrue(len(not_included) >= 1, f"Expected RULE_NOT_INCLUDED when omitted from AGENTS.md, got: {errors}")
            err = not_included[0]
            self.assertEqual(err.file_path, rules_dir / "AGENTS.md")
            self.assertIn("polyglot-standards", err.message)

        # 2. polyglot-standards.md exists on disk but directive is commented out in HTML comment
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            for tr in ("gemini-behavior-guardrails.md", "operational-invariants.md", "code-quality-invariants.md"):
                (rules_dir / tr).write_text(f"# {tr}\n", encoding="utf-8")
            (rules_dir / "AGENTS.md").write_text(
                "# Master\n"
                "@[behavior-guardrails](gemini-behavior-guardrails.md)\n"
                "@[operational-invariants](operational-invariants.md)\n"
                "@[code-quality-invariants](code-quality-invariants.md)\n"
                "<!-- @[polyglot-standards](polyglot-standards.md) -->\n",
                encoding="utf-8",
            )
            (rules_dir / "polyglot-standards.md").write_text("# Polyglot Standards\nValid content\n", encoding="utf-8")

            _, errors = self.validator.validate_rules(rules_dir)
            not_included = [e for e in errors if e.category == "RULE_NOT_INCLUDED"]
            self.assertTrue(len(not_included) >= 1, f"Expected RULE_NOT_INCLUDED when directive is in HTML comment, got: {errors}")

        # 3. polyglot-standards.md exists on disk but has incorrect label in directive
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            for tr in ("gemini-behavior-guardrails.md", "operational-invariants.md", "code-quality-invariants.md"):
                (rules_dir / tr).write_text(f"# {tr}\n", encoding="utf-8")
            (rules_dir / "AGENTS.md").write_text(
                "# Master\n"
                "@[behavior-guardrails](gemini-behavior-guardrails.md)\n"
                "@[operational-invariants](operational-invariants.md)\n"
                "@[code-quality-invariants](code-quality-invariants.md)\n"
                "@[wrong-label](polyglot-standards.md)\n",
                encoding="utf-8",
            )
            (rules_dir / "polyglot-standards.md").write_text("# Polyglot Standards\nValid content\n", encoding="utf-8")

            _, errors = self.validator.validate_rules(rules_dir)
            not_included = [e for e in errors if e.category == "RULE_NOT_INCLUDED"]
            self.assertTrue(len(not_included) >= 1, f"Expected RULE_NOT_INCLUDED when directive has wrong label, got: {errors}")


class TestManifestDecommissionImplementSpec(unittest.TestCase):
    """
    Tests for Ticket 01: [PRUNE] Decommission implement-spec Skill, Sub-Trigger A1,
    and Restore Canonical 25-Skill Suite.
    Covers [DECOM-01], [DECOM-02], [ERR-DECOM-01], [EDGE-DECOM-01].
    """

    def setUp(self) -> None:
        self.validator = ManifestValidator()

    def test_manifest_decom_01_canonical_25_skills_and_zero_implement_spec(self) -> None:
        """[DECOM-01] plugin.json declares 25 canonical skills with zero implement-spec artifacts and updated DAG routing."""
        manifest_path = REPO_ROOT / "plugin.json"
        skills_dir = REPO_ROOT / "skills"
        evals_dir = REPO_ROOT / "evals" / "cases"

        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        skills_list = manifest_data.get("skills", [])
        suggested_prompts = manifest_data.get("suggestedPrompts", [])

        self.assertEqual(len(skills_list), 25, f"plugin.json must declare exactly 25 skills, got {len(skills_list)}")
        self.assertFalse(
            any("implement-spec" in entry for entry in skills_list),
            "plugin.json 'skills' must have zero entries for implement-spec",
        )
        self.assertFalse(
            any("/implement-spec" in prompt for prompt in suggested_prompts),
            "plugin.json 'suggestedPrompts' must have zero entries for /implement-spec",
        )

        self.assertFalse((skills_dir / "implement-spec").exists(), "skills/implement-spec/ directory must not exist")
        self.assertFalse(
            (evals_dir / "implement-spec.json").exists(),
            "evals/cases/implement-spec.json must not exist",
        )

        ask_matt = (skills_dir / "ask-matt" / "SKILL.md").read_text(encoding="utf-8")
        to_tickets = (skills_dir / "to-tickets" / "SKILL.md").read_text(encoding="utf-8")

        self.assertNotIn("/implement-spec", ask_matt, "skills/ask-matt/SKILL.md must not route to /implement-spec")
        self.assertIn("/implement-spawn", ask_matt, "skills/ask-matt/SKILL.md must route multi-ticket DAG to /implement-spawn")
        self.assertIn("/swarm", ask_matt, "skills/ask-matt/SKILL.md must mention opt-in native /swarm")

        self.assertNotIn("/implement-spec", to_tickets, "skills/to-tickets/SKILL.md must not route to /implement-spec")
        self.assertIn("/implement-spawn", to_tickets, "skills/to-tickets/SKILL.md must route multi-ticket DAG to /implement-spawn")
        self.assertIn("/swarm", to_tickets, "skills/to-tickets/SKILL.md must mention opt-in native /swarm")

        manifest_errors = self.validator.validate_manifest(manifest_path, skills_dir)
        self.assertEqual(manifest_errors, [], f"Expected 0 manifest errors, got: {manifest_errors}")

    def test_manifest_decom_02_rule_budget_and_routing_evaluation(self) -> None:
        """[DECOM-02] Sub-Trigger A1 excised from rules, AGENTS.md strictly below MAX_EXPANDED_RULE_BYTES, routing loads 25 skills."""
        from scripts.internal import verify_routing

        trigger_a = (REPO_ROOT / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md").read_text(encoding="utf-8")
        agents_rule = (REPO_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
        subagent_rule = (REPO_ROOT / "rules" / "subagent-orchestration.md").read_text(encoding="utf-8")

        self.assertNotIn("Sub-Trigger A1", trigger_a, "Sub-Trigger A1 must be excised from trigger-a-spec-and-implementation.md")
        self.assertNotIn("/implement-spec", trigger_a, "/implement-spec must be excised from trigger-a-spec-and-implementation.md")
        self.assertNotIn("Sub-Trigger A1", agents_rule, "Sub-Trigger A1 must not appear in rules/AGENTS.md")
        self.assertNotIn("Sub-Trigger A1", subagent_rule, "Sub-Trigger A1 must be excised from rules/subagent-orchestration.md")
        self.assertNotIn("/implement-spec", subagent_rule, "/implement-spec must be excised from rules/subagent-orchestration.md")

        expanded_bytes, size_errors = self.validator.validate_rule_size_limit(REPO_ROOT / "rules")
        self.assertEqual(size_errors, [], f"Rule size limit check failed: {size_errors}")
        self.assertLess(
            expanded_bytes,
            self.validator.MAX_EXPANDED_RULE_BYTES,
            f"Expanded rules/AGENTS.md ({expanded_bytes} bytes) must be strictly below {self.validator.MAX_EXPANDED_RULE_BYTES}",
        )
        self.assertLess(
            expanded_bytes,
            19628,
            f"Expanded rules/AGENTS.md ({expanded_bytes} bytes) must reclaim headroom below the 19,628-byte baseline",
        )

        success, summary = verify_routing.run_routing_evaluation(
            skills_dir=REPO_ROOT / "skills",
            evals_dir=REPO_ROOT / "evals" / "cases",
            min_accuracy=0.95,
        )
        self.assertTrue(success, f"Routing evaluation failed:\n{summary}")
        self.assertIn("Loaded 25 skills", summary)
        self.assertIn("Loaded 25 evaluation case files", summary)
        self.assertIn("Errors: 0", summary)

    def test_manifest_err_decom_01_rejects_stale_implement_spec_and_sub_trigger_a1(self) -> None:
        """[ERR-DECOM-01] ManifestValidator detects reintroduced implement-spec in plugin.json, disk orphan, or Sub-Trigger A1 in rules."""
        import shutil

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            for subdir in ("skills", "agents", "rules", "evals"):
                shutil.copytree(REPO_ROOT / subdir, tmp_root / subdir)
            for root_file in ("plugin.json", "hooks.json", "icon.png"):
                shutil.copy2(REPO_ROOT / root_file, tmp_root / root_file)

            # Case 1: Reintroduced ./skills/implement-spec and /implement-spec prompt in plugin.json
            manifest_path = tmp_root / "plugin.json"
            manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
            if "./skills/implement-spec" not in manifest_data["skills"]:
                manifest_data["skills"].append("./skills/implement-spec")
            manifest_data["suggestedPrompts"].append("Run (/implement-spec) to drain spec")
            manifest_path.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")

            m_errors = self.validator.validate_manifest(manifest_path, tmp_root / "skills")
            self.assertTrue(
                any(e.file_path == manifest_path and "implement-spec" in e.message for e in m_errors),
                f"validate_manifest must emit ValidationError pointing to plugin.json when implement-spec is listed, got: {m_errors}",
            )
            _, decom_errors_manifest = self.validator.validate_decommissioned_implement_spec(tmp_root)
            self.assertTrue(
                any(
                    e.file_path == manifest_path and "Skills manifest entry" in e.message
                    for e in decom_errors_manifest
                ),
                f"validate_decommissioned_implement_spec must catch implement-spec in skills list, got: {decom_errors_manifest}",
            )
            self.assertTrue(
                any(
                    e.file_path == manifest_path and "Suggested prompt" in e.message
                    for e in decom_errors_manifest
                ),
                f"validate_decommissioned_implement_spec must catch /implement-spec in suggestedPrompts, got: {decom_errors_manifest}",
            )

            # Case 2: Orphan skills/implement-spec/ directory and orphan evals/cases/implement-spec.json
            manifest_data["skills"] = [s for s in manifest_data["skills"] if "implement-spec" not in s]
            manifest_data["suggestedPrompts"] = [p for p in manifest_data["suggestedPrompts"] if "/implement-spec" not in p]
            manifest_path.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
            orphan_dir = tmp_root / "skills" / "implement-spec"
            orphan_dir.mkdir(parents=True, exist_ok=True)
            (orphan_dir / "SKILL.md").write_text("---\nname: implement-spec\ndescription: Legacy\n---\n", encoding="utf-8")
            orphan_eval = tmp_root / "evals" / "cases" / "implement-spec.json"
            orphan_eval.write_text('{"skill": "implement-spec", "cases": []}\n', encoding="utf-8")

            m_disk_errors = self.validator.validate_manifest(manifest_path, tmp_root / "skills")
            self.assertTrue(
                any(orphan_dir in (e.file_path, e.file_path.parent) and e.category == "DECOMMISSIONED_SKILL_ORPHAN" for e in m_disk_errors),
                f"validate_manifest must emit DECOMMISSIONED_SKILL_ORPHAN for orphan skills/implement-spec/, got: {m_disk_errors}",
            )
            self.assertFalse(
                any("implement-spec" in e.message and e.category == "MANIFEST_MISSING_SKILL" for e in m_disk_errors),
                f"validate_manifest must not emit false-positive MANIFEST_MISSING_SKILL for decommissioned orphan, got: {m_disk_errors}",
            )

            _, decom_errors_disk = self.validator.validate_decommissioned_implement_spec(tmp_root)
            self.assertTrue(
                any(orphan_dir in (e.file_path, e.file_path.parent) and "implement-spec" in e.message for e in decom_errors_disk),
                f"validate_decommissioned_implement_spec must pinpoint orphan skills/implement-spec/, got: {decom_errors_disk}",
            )
            self.assertTrue(
                any(e.file_path == orphan_eval and e.category == "DECOMMISSIONED_EVAL_ORPHAN" for e in decom_errors_disk),
                f"validate_decommissioned_implement_spec must pinpoint orphan evals/cases/implement-spec.json, got: {decom_errors_disk}",
            )

            # Case 3: Stale Sub-Trigger A1 reference in trigger-a and rules/AGENTS.md, plus stale refs in arbitrary skill & eval case
            shutil.rmtree(orphan_dir)
            orphan_eval.unlink()
            trigger_a_path = tmp_root / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md"
            trigger_a_path.write_text(
                trigger_a_path.read_text(encoding="utf-8") + "\n#### Sub-Trigger A1: Stale Legacy\n",
                encoding="utf-8",
            )
            agents_rule_path = tmp_root / "rules" / "AGENTS.md"
            agents_rule_path.write_text(
                agents_rule_path.read_text(encoding="utf-8") + "\n- Sub-Trigger A1 legacy pointer\n",
                encoding="utf-8",
            )
            retro_skill_path = tmp_root / "skills" / "retro" / "SKILL.md"
            retro_skill_path.write_text(
                retro_skill_path.read_text(encoding="utf-8") + "\nUse `/implement-spec` to drain.\n",
                encoding="utf-8",
            )
            implement_eval_path = tmp_root / "evals" / "cases" / "implement.json"
            implement_eval_path.write_text(
                implement_eval_path.read_text(encoding="utf-8").replace('"implement"', '"implement-spec"', 1),
                encoding="utf-8",
            )
            _, decom_errors_rule = self.validator.validate_decommissioned_implement_spec(tmp_root)
            self.assertTrue(
                any(e.file_path == trigger_a_path and "Sub-Trigger A1" in e.message for e in decom_errors_rule),
                f"validate_decommissioned_implement_spec must pinpoint trigger-a rule path, got: {decom_errors_rule}",
            )
            self.assertTrue(
                any(e.file_path == agents_rule_path and "Sub-Trigger A1" in e.message for e in decom_errors_rule),
                f"validate_decommissioned_implement_spec must pinpoint rules/AGENTS.md, got: {decom_errors_rule}",
            )
            self.assertTrue(
                any(e.file_path == retro_skill_path and "/implement-spec" in e.message for e in decom_errors_rule),
                f"validate_decommissioned_implement_spec must pinpoint arbitrary skill file, got: {decom_errors_rule}",
            )
            self.assertTrue(
                any(e.file_path == implement_eval_path and "implement-spec" in e.message for e in decom_errors_rule),
                f"validate_decommissioned_implement_spec must pinpoint eval case JSON, got: {decom_errors_rule}",
            )

            # Case 4: run_integrity_check returns exit code 1 when stale Sub-Trigger A1 is present
            exit_code = run_integrity_check(tmp_root, verbose=False, no_color=True, check_collisions=False)
            self.assertEqual(exit_code, 1, "run_integrity_check must exit 1 on stale Sub-Trigger A1 reference")

    def test_manifest_edge_decom_01_idempotent_when_implement_spec_absent(self) -> None:
        """[EDGE-DECOM-01] Repeated verification passes with exit code 0 when implement-spec artifacts are absent."""
        script = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        for run_idx in range(2):
            proc = subprocess.run(
                [str(script)],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Run {run_idx + 1} of verify-plugin-integrity.sh failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
            self.assertNotIn("FileNotFoundError", proc.stderr)
            self.assertIn("25 skills", proc.stdout)


class TestSandboxGuardrailIntegrityValidator(unittest.TestCase):
    """
    Test suite for Ticket 06: Sandbox Guardrail Integrity Check and Atomic Unsandboxed Command Discipline.
    Verifies scenarios [ERR-SANDBOX-01] and [EDGE-SANDBOX-01].
    """

    def setUp(self) -> None:
        self.validator = ManifestValidator()

    def test_sandbox_01_live_repo_invariants_pass(self) -> None:
        """[SANDBOX-01], [RULES-CAL-01] Validates that live repository satisfies orchestration sandbox, atomic command, and model-agnostic guardrail invariants."""
        scanned, errors = self.validator.validate_orchestration_invariants(REPO_ROOT)
        self.assertEqual(scanned, 4, f"Expected 4 orchestration files scanned, got {scanned}")
        self.assertEqual(errors, [], f"Expected 0 errors on live repo, got: {[e.format(REPO_ROOT) for e in errors]}")

    def test_sandbox_err_01_flags_missing_first_attempt_bypass_sandbox(self) -> None:
        """[ERR-SANDBOX-01] ManifestValidator flags omission of Session-Scoped Sandbox Fallback BypassSandbox: true directive."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            (tmp_root / "skills" / "implement").mkdir(parents=True, exist_ok=True)
            (tmp_root / "skills" / "to-spec").mkdir(parents=True, exist_ok=True)
            (tmp_root / "rules" / "orchestration").mkdir(parents=True, exist_ok=True)

            shutil.copy2(REPO_ROOT / "skills" / "implement" / "SKILL.md", tmp_root / "skills" / "implement" / "SKILL.md")
            shutil.copy2(REPO_ROOT / "skills" / "to-spec" / "SKILL.md", tmp_root / "skills" / "to-spec" / "SKILL.md")
            shutil.copy2(
                REPO_ROOT / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md",
                tmp_root / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md",
            )
            shutil.copy2(
                REPO_ROOT / "rules" / "gemini-behavior-guardrails.md",
                tmp_root / "rules" / "gemini-behavior-guardrails.md",
            )

            target_rel_paths = [
                Path("skills/implement/SKILL.md"),
                Path("skills/to-spec/SKILL.md"),
                Path("rules/orchestration/trigger-a-spec-and-implementation.md"),
                Path("rules/gemini-behavior-guardrails.md"),
            ]

            for rel_path in target_rel_paths:
                file_path = tmp_root / rel_path
                orig_text = file_path.read_text(encoding="utf-8")
                corrupted = re.sub(r"BypassSandbox:\s*true", "BypassSandbox: false", orig_text)
                corrupted = re.sub(r"\[SANDBOX-01\]", "", corrupted)
                file_path.write_text(corrupted, encoding="utf-8")

                scanned, errors = self.validator.validate_orchestration_invariants(tmp_root)
                self.assertEqual(scanned, 4)
                self.assertTrue(
                    any(e.file_path == file_path and "BypassSandbox: true" in e.message for e in errors),
                    f"Expected validation error on {rel_path} for missing BypassSandbox: true, got: {[e.message for e in errors]}",
                )

                file_path.write_text(orig_text, encoding="utf-8")

    def test_sandbox_edge_01_flags_missing_atomic_unsandboxed_command_discipline(self) -> None:
        """[EDGE-SANDBOX-01] ManifestValidator flags omission of atomic command discipline without wrapper chaining."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            (tmp_root / "skills" / "implement").mkdir(parents=True, exist_ok=True)
            (tmp_root / "skills" / "to-spec").mkdir(parents=True, exist_ok=True)
            (tmp_root / "rules" / "orchestration").mkdir(parents=True, exist_ok=True)

            shutil.copy2(REPO_ROOT / "skills" / "implement" / "SKILL.md", tmp_root / "skills" / "implement" / "SKILL.md")
            shutil.copy2(REPO_ROOT / "skills" / "to-spec" / "SKILL.md", tmp_root / "skills" / "to-spec" / "SKILL.md")
            shutil.copy2(
                REPO_ROOT / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md",
                tmp_root / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md",
            )
            shutil.copy2(
                REPO_ROOT / "rules" / "gemini-behavior-guardrails.md",
                tmp_root / "rules" / "gemini-behavior-guardrails.md",
            )

            target_rel_paths = [
                Path("skills/implement/SKILL.md"),
                Path("skills/to-spec/SKILL.md"),
                Path("rules/orchestration/trigger-a-spec-and-implementation.md"),
                Path("rules/gemini-behavior-guardrails.md"),
            ]

            for rel_path in target_rel_paths:
                file_path = tmp_root / rel_path
                orig_text = file_path.read_text(encoding="utf-8")
                corrupted = re.sub(r"\[EDGE-SANDBOX-01\]", "", orig_text)
                corrupted = re.sub(r"atomic\s+(?:unsandboxed\s+)?commands?", "arbitrary commands", corrupted, flags=re.IGNORECASE)
                corrupted = re.sub(r"without\s+wrapping.*?(?:env|sudo|eval)", "", corrupted, flags=re.IGNORECASE)
                file_path.write_text(corrupted, encoding="utf-8")

                scanned, errors = self.validator.validate_orchestration_invariants(tmp_root)
                self.assertTrue(
                    any(e.file_path == file_path and ("atomic" in e.message.lower() or "EDGE-SANDBOX-01" in e.message) for e in errors),
                    f"Expected validation error on {rel_path} for missing atomic command discipline, got: {[e.message for e in errors]}",
                )

                file_path.write_text(orig_text, encoding="utf-8")

    def test_sandbox_edge_01_atomic_command_line_discipline_helper(self) -> None:
        """[EDGE-SANDBOX-01] Validates atomic CommandLine string discipline rejecting shell wrappers and pipelines."""
        valid_commands = [
            "./scripts/verify-spec.sh --validate .scratch/test/spec.md --strict",
            "python3 -m unittest tests/test_verify_integrity.py -k 'sandbox' -v",
            "git status --porcelain",
            "git branch --show-current",
        ]
        for cmd in valid_commands:
            is_valid, reasons = self.validator.validate_atomic_command_discipline(cmd)
            self.assertTrue(is_valid, f"Command '{cmd}' should be valid, got violations: {reasons}")
            self.assertEqual(reasons, [])

        invalid_commands = [
            ("sudo ./scripts/verify-spec.sh", "sudo"),
            ("env VAR=1 python3 -m unittest", "env"),
            ("eval $(./generate.sh)", "eval"),
            ("./scripts/verify.sh | grep error", "multi-stage shell pipeline"),
            ("python3 test.py && git status", "chained command execution"),
        ]
        for cmd, expected_trigger in invalid_commands:
            is_valid, reasons = self.validator.validate_atomic_command_discipline(cmd)
            self.assertFalse(is_valid, f"Command '{cmd}' must be flagged as non-atomic")
            self.assertTrue(
                any(expected_trigger.lower() in r.lower() for r in reasons),
                f"Expected '{expected_trigger}' in reasons for '{cmd}', got: {reasons}",
            )


class TestModelAgnosticGuardrailsAndSandboxCalibration(unittest.TestCase):
    """
    Test suite for Ticket 07: Model-Agnostic Agent Behavior Guardrails, Session-Scoped Sandbox Fallback,
    and Full Gate Alignment. Verifies scenarios [RULES-CAL-01] and [ERR-RULES-CAL-01].
    """

    def setUp(self) -> None:
        self.validator = ManifestValidator()

    def _copy_orchestration_fixtures(self, tmp_root: Path) -> None:
        (tmp_root / "skills" / "implement").mkdir(parents=True, exist_ok=True)
        (tmp_root / "skills" / "to-spec").mkdir(parents=True, exist_ok=True)
        (tmp_root / "skills" / "code-review").mkdir(parents=True, exist_ok=True)
        (tmp_root / "skills" / "security-audit").mkdir(parents=True, exist_ok=True)
        (tmp_root / "rules" / "orchestration").mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / "skills" / "implement" / "SKILL.md", tmp_root / "skills" / "implement" / "SKILL.md")
        shutil.copy2(REPO_ROOT / "skills" / "to-spec" / "SKILL.md", tmp_root / "skills" / "to-spec" / "SKILL.md")
        shutil.copy2(REPO_ROOT / "skills" / "code-review" / "SKILL.md", tmp_root / "skills" / "code-review" / "SKILL.md")
        shutil.copy2(REPO_ROOT / "skills" / "security-audit" / "SKILL.md", tmp_root / "skills" / "security-audit" / "SKILL.md")
        shutil.copy2(
            REPO_ROOT / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md",
            tmp_root / "rules" / "orchestration" / "trigger-a-spec-and-implementation.md",
        )
        shutil.copy2(
            REPO_ROOT / "rules" / "gemini-behavior-guardrails.md",
            tmp_root / "rules" / "gemini-behavior-guardrails.md",
        )
        shutil.copy2(REPO_ROOT / "rules" / "subagent-orchestration.md", tmp_root / "rules" / "subagent-orchestration.md")
        shutil.copy2(REPO_ROOT / "rules" / "operational-invariants.md", tmp_root / "rules" / "operational-invariants.md")
        shutil.copy2(REPO_ROOT / "rules" / "AGENTS.md", tmp_root / "rules" / "AGENTS.md")

    def test_rules_cal_01_model_agnostic_guardrails_and_20kb_ceiling(self) -> None:
        """
        [RULES-CAL-01] rules/gemini-behavior-guardrails.md retains filename & Sections 1-10,
        uses '# Agent Behavior Guardrails' with zero 'Gemini & Argon', specifies Session-Scoped
        Sandbox Fallback + [EDGE-SANDBOX-01], and expanded rules/AGENTS.md <= 20,000 UTF-8 bytes.
        """
        guardrails_path = REPO_ROOT / "rules" / "gemini-behavior-guardrails.md"
        self.assertTrue(guardrails_path.is_file())
        content = guardrails_path.read_text(encoding="utf-8")

        self.assertRegex(content, r"(?m)^#\s+Agent Behavior Guardrails\b")
        self.assertNotRegex(content, r"(?i)gemini\s*&\s*argon")
        for sec_num in range(1, 11):
            self.assertRegex(content, rf"(?m)^##\s+{sec_num}\.\s+")

        self.assertIn("Session-Scoped Sandbox Fallback", content)
        self.assertIn("[EDGE-SANDBOX-01]", content)

        rules_count, rule_errors = self.validator.validate_rules(REPO_ROOT / "rules")
        self.assertGreater(rules_count, 0)
        self.assertEqual(rule_errors, [], f"validate_rules failed: {rule_errors}")

        expanded_bytes, size_errors = self.validator.validate_rule_size_limit(REPO_ROOT / "rules")
        self.assertLessEqual(expanded_bytes, 20000, f"Expanded rules/AGENTS.md must be <= 20,000 bytes, got {expanded_bytes}")
        self.assertEqual(size_errors, [], f"validate_rule_size_limit failed: {size_errors}")

        scanned, orch_errors = self.validator.validate_orchestration_invariants(REPO_ROOT)
        self.assertEqual(scanned, 4)
        self.assertEqual(orch_errors, [], f"validate_orchestration_invariants failed: {orch_errors}")

    def test_err_rules_cal_01a_rejects_legacy_branding_and_unconditional_sandbox_bypass(self) -> None:
        """
        [ERR-RULES-CAL-01] (a) ManifestValidator rejects 'Gemini & Argon' branding, missing
        '# Agent Behavior Guardrails' title, or unconditional 'without attempting BypassSandbox: false first'
        / 'pre-emptive BypassSandbox: true' regressions across guardrails, rules, and Main Flow skills.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            self._copy_orchestration_fixtures(tmp_root)
            guardrails = tmp_root / "rules" / "gemini-behavior-guardrails.md"
            orig = guardrails.read_text(encoding="utf-8")

            # Case 1: Reintroduce legacy 'Gemini & Argon' branding and lose '# Agent Behavior Guardrails'
            guardrails.write_text(
                orig.replace("# Agent Behavior Guardrails", "# Gemini & Argon Model Behavior Guardrails"),
                encoding="utf-8",
            )
            _, errs_brand = self.validator.validate_orchestration_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "ORCHESTRATION_INVARIANT_VIOLATION" and "Gemini & Argon" in e.message for e in errs_brand),
                f"Expected ORCHESTRATION_INVARIANT_VIOLATION for Gemini & Argon, got: {errs_brand}",
            )
            self.assertTrue(
                any(e.category == "ORCHESTRATION_INVARIANT_VIOLATION" and "# Agent Behavior Guardrails" in e.message for e in errs_brand),
                f"Expected ORCHESTRATION_INVARIANT_VIOLATION for missing title, got: {errs_brand}",
            )

            # Case 2: Reintroduce unconditional pre-emptive bypass ('pre-emptive BypassSandbox: true on all hosts')
            guardrails.write_text(
                orig + "\n- **Pre-Emptive BypassSandbox: true on all hosts** without attempting BypassSandbox: false first.\n",
                encoding="utf-8",
            )
            _, errs_bypass = self.validator.validate_orchestration_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "ORCHESTRATION_INVARIANT_VIOLATION" and "BypassSandbox: false" in e.message for e in errs_bypass),
                f"Expected ORCHESTRATION_INVARIANT_VIOLATION for unconditional bypass, got: {errs_bypass}",
            )

            # Case 3: Reintroduce 'pre-emptive BypassSandbox: true' without 'without attempting BypassSandbox: false first'
            guardrails.write_text(
                orig + "\n- Always use pre-emptive BypassSandbox: true on all hosts.\n",
                encoding="utf-8",
            )
            _, errs_preemptive = self.validator.validate_orchestration_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "ORCHESTRATION_INVARIANT_VIOLATION" and "BypassSandbox: false" in e.message for e in errs_preemptive),
                f"Expected ORCHESTRATION_INVARIANT_VIOLATION for pre-emptive BypassSandbox: true, got: {errs_preemptive}",
            )
            guardrails.write_text(orig, encoding="utf-8")

            # Case 4: Sibling rules/skills regressions (code-review, security-audit, subagent-orchestration, operational-invariants)
            for rel_path in (
                Path("skills/code-review/SKILL.md"),
                Path("skills/security-audit/SKILL.md"),
                Path("rules/subagent-orchestration.md"),
            ):
                p = tmp_root / rel_path
                p_orig = p.read_text(encoding="utf-8")
                p.write_text(
                    p_orig.replace("readonly /etc/*: globs not supported", "sandbox failure"),
                    encoding="utf-8",
                )
                _, errs_sib = self.validator.validate_orchestration_invariants(tmp_root)
                self.assertTrue(
                    any(e.file_path == p and e.category == "ORCHESTRATION_INVARIANT_VIOLATION" for e in errs_sib),
                    f"Expected ORCHESTRATION_INVARIANT_VIOLATION on {rel_path} when glob trigger removed, got: {errs_sib}",
                )
                p.write_text(p_orig, encoding="utf-8")

            op_inv = tmp_root / "rules" / "operational-invariants.md"
            op_orig = op_inv.read_text(encoding="utf-8")
            op_inv.write_text(op_orig + "\n- Legacy Gemini & Argon note.\n", encoding="utf-8")
            _, errs_op = self.validator.validate_orchestration_invariants(tmp_root)
            self.assertTrue(
                any(e.file_path == op_inv and "Gemini & Argon" in e.message for e in errs_op),
                f"Expected ORCHESTRATION_INVARIANT_VIOLATION on operational-invariants.md, got: {errs_op}",
            )

    def test_err_rules_cal_01b_rejects_multiline_code_review_result_regression(self) -> None:
        """
        [ERR-RULES-CAL-01] (b) ManifestValidator.validate_session_anchor_state_invariants rejects
        multi-line CODE_REVIEW_RESULT chat handoff template or 'strictly prohibits emitting a bare 1-line command'.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            (tmp_root / "templates").mkdir(parents=True, exist_ok=True)
            (tmp_root / "skills" / "to-tickets").mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO_ROOT / "templates" / "session-anchor.json", tmp_root / "templates" / "session-anchor.json")
            orig_skill = (REPO_ROOT / "skills" / "to-tickets" / "SKILL.md").read_text(encoding="utf-8")
            skill_path = tmp_root / "skills" / "to-tickets" / "SKILL.md"

            skill_path.write_text(orig_skill + "\nCODE_REVIEW_RESULT:\n- verdict: PASS\n", encoding="utf-8")
            _, errs_dump = self.validator.validate_session_anchor_state_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "SESSION_ANCHOR_STATE_VIOLATION" and "CODE_REVIEW_RESULT" in e.message for e in errs_dump),
                f"Expected SESSION_ANCHOR_STATE_VIOLATION for CODE_REVIEW_RESULT, got: {errs_dump}",
            )

            skill_path.write_text(orig_skill + "\nstrictly prohibits emitting a bare 1-line command.\n", encoding="utf-8")
            _, errs_prohibit = self.validator.validate_session_anchor_state_invariants(tmp_root)
            self.assertTrue(
                any(e.category == "SESSION_ANCHOR_STATE_VIOLATION" and "1-line" in e.message for e in errs_prohibit),
                f"Expected SESSION_ANCHOR_STATE_VIOLATION for bare 1-line prohibition, got: {errs_prohibit}",
            )

    def test_err_rules_cal_01c_rejects_rule_size_above_20000_bytes(self) -> None:
        """
        [ERR-RULES-CAL-01] (c) ManifestValidator.validate_rule_size_limit emits RULE_SIZE_LIMIT_EXCEEDED
        when expanded rules/AGENTS.md exceeds 20,000 UTF-8 bytes.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_rules = Path(tmpdir) / "rules"
            shutil.copytree(REPO_ROOT / "rules", tmp_rules)
            guardrails = tmp_rules / "gemini-behavior-guardrails.md"
            guardrails.write_text(guardrails.read_text(encoding="utf-8") + ("\n" + "x" * 2500), encoding="utf-8")

            expanded_bytes, errs = self.validator.validate_rule_size_limit(tmp_rules)
            self.assertGreater(expanded_bytes, 20000)
            self.assertTrue(
                any(e.category == "RULE_SIZE_LIMIT_EXCEEDED" for e in errs),
                f"Expected RULE_SIZE_LIMIT_EXCEEDED, got: {errs}",
            )


class TestTicketTemplatesAndMustNotTouchIntegrity(unittest.TestCase):
    """
    Test suite for Ticket 10: Enforce Must Not Touch Template Validation and Single-Ticket Frontier Default.
    Verifies scenarios [ERR-OWN-01] and [EDGE-OWN-01].
    """
    __qualname__ = "TestTicketTemplatesAndMustNotTouchIntegrity [ticket_templates or must_not_touch]"

    def setUp(self) -> None:
        self.validator = ManifestValidator()
        self.resources_dir = REPO_ROOT / "skills" / "to-tickets" / "resources"

    def test_validate_ticket_templates_real_repo(self) -> None:
        """Validates that real repo ticket templates contain all required metadata keys including Must Not Touch."""
        count, errors = self.validator.validate_ticket_templates(self.resources_dir)
        self.assertEqual(count, 2, "Must scan exactly 2 ticket templates")
        self.assertEqual(errors, [], f"Expected 0 errors on real repo ticket templates, got: {[e.format(REPO_ROOT) for e in errors]}")

    def test_validate_ticket_templates_missing_must_not_touch(self) -> None:
        """ManifestValidator flags omission of **Must Not Touch:** key from ticket templates."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            template_without_mnt = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** spec.md#L1-L10\n"
                "**Seam:** seam.py#symbol\n"
                "**Verification:** test.py\n"
                "**Guardrails:** none\n"
            )
            (tmp_path / "ticket-template-local.md").write_text(template_without_mnt, encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text(template_without_mnt, encoding="utf-8")
            count, errors = self.validator.validate_ticket_templates(tmp_path)
            self.assertEqual(count, 2)
            self.assertTrue(
                any(e.category == "TEMPLATE_MISSING_METADATA" and "Must Not Touch" in e.message for e in errors),
                f"Expected TEMPLATE_MISSING_METADATA error mentioning Must Not Touch, got: {[e.message for e in errors]}",
            )

    def test_validate_ticket_templates_unbolded_must_not_touch(self) -> None:
        """ManifestValidator flags unbolded Must Not Touch: key in ticket templates."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            template_unbolded = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** spec.md#L1-L10\n"
                "**Seam:** seam.py#symbol\n"
                "Must Not Touch: sibling.py\n"
                "**Verification:** test.py\n"
                "**Guardrails:** none\n"
            )
            (tmp_path / "ticket-template-local.md").write_text(template_unbolded, encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text(template_unbolded, encoding="utf-8")
            count, errors = self.validator.validate_ticket_templates(tmp_path)
            self.assertEqual(count, 2)
            self.assertTrue(
                any(e.category == "TEMPLATE_MISSING_METADATA" and "unbolded" in e.message and "Must Not Touch" in e.message for e in errors),
                f"Expected unbolded metadata error for Must Not Touch, got: {[e.message for e in errors]}",
            )

    def test_validate_ticket_templates_misplaced_colon_must_not_touch(self) -> None:
        """ManifestValidator flags misplaced colon in **Must Not Touch**: metadata key."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            template_misplaced = (
                "# Ticket\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** spec.md#L1-L10\n"
                "**Seam:** seam.py#symbol\n"
                "**Must Not Touch**: sibling.py\n"
                "**Verification:** test.py\n"
                "**Guardrails:** none\n"
            )
            (tmp_path / "ticket-template-local.md").write_text(template_misplaced, encoding="utf-8")
            (tmp_path / "ticket-template-github.md").write_text(template_misplaced, encoding="utf-8")
            count, errors = self.validator.validate_ticket_templates(tmp_path)
            self.assertEqual(count, 2)
            self.assertTrue(
                any(e.category == "TEMPLATE_MISSING_METADATA" and "misplaced colon" in e.message and "Must Not Touch" in e.message for e in errors),
                f"Expected misplaced colon error for Must Not Touch, got: {[e.message for e in errors]}",
            )

    def test_must_not_touch_edge_01_single_frontier_default_none(self) -> None:
        """
        [EDGE-OWN-01] Sole unblocked ticket on DAG frontier without Must Not Touch defaults to
        'None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)'
        and pre-flight ingestion clears without requiring non-existent sibling file paths.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            ticket_path = Path(tmpdir) / "01-ticket.md"
            ticket_path.write_text(
                "# 01: Single Frontier Ticket\n\n"
                "**Status:** ready-for-agent\n"
                "**Blocked by:** None\n"
                "**Context:** spec.md#L1-L10\n"
                "**Seam:** scripts/seam.py#symbol\n"
                "**Verification:** python3 -m unittest test_seam.py\n"
                "**Guardrails:** zero any\n",
                encoding="utf-8",
            )
            meta = self.validator.extract_ticket_metadata(ticket_path)
            self.assertIn("Must Not Touch", meta)
            self.assertEqual(
                meta["Must Not Touch"],
                "None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)",
            )

    def test_must_not_touch_err_01_boundary_violation_diagnostic_and_revert(self) -> None:
        """
        [ERR-OWN-01] Background worker modifying Must Not Touch sibling frontier files is rejected
        with a boundary ownership violation diagnostic, and the modification is reverted.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            # Initialize dummy git repo to test physical file revert
            subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo_dir), check=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(repo_dir), check=True)

            seam_file = repo_dir / "owned_seam.py"
            sibling_file = repo_dir / "sibling_frontier.py"
            test_file = repo_dir / "test_owned_seam.py"

            seam_file.write_text("def owned_symbol(): pass\n", encoding="utf-8")
            sibling_file.write_text("def sibling_symbol(): pass\n", encoding="utf-8")
            test_file.write_text("def test_owned(): pass\n", encoding="utf-8")

            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True)
            subprocess.run(["git", "commit", "-m", "initial commit"], cwd=str(repo_dir), check=True, capture_output=True)

            # Worker modifies both owned seam and prohibited sibling file
            seam_file.write_text("def owned_symbol(): return True\n", encoding="utf-8")
            sibling_file.write_text("def sibling_symbol(): return 'UNAUTHORIZED MODIFICATION'\n", encoding="utf-8")

            porcelain_status = subprocess.run(
                ["git", "status", "--porcelain"], cwd=str(repo_dir), check=True, capture_output=True, text=True
            ).stdout

            # Boundary ownership validation without revert
            is_valid, violations, diagnostic = self.validator.check_boundary_ownership_violations(
                modified_files=porcelain_status,
                must_not_touch="sibling_frontier.py",
                revert=False,
                repo_root=repo_dir,
            )
            self.assertFalse(is_valid, "Must detect boundary ownership violation on sibling file modification")
            self.assertIn("sibling_frontier.py", violations)
            self.assertIn("BOUNDARY_OWNERSHIP_VIOLATION", diagnostic)
            self.assertIn("[ERR-OWN-01]", diagnostic)
            self.assertIn("sibling_frontier.py", diagnostic)

            # Revert is False: file is still modified
            self.assertIn("UNAUTHORIZED", sibling_file.read_text(encoding="utf-8"))

            # Boundary ownership validation with revert=True
            is_valid, violations, diagnostic = self.validator.check_boundary_ownership_violations(
                modified_files=porcelain_status,
                must_not_touch="sibling_frontier.py",
                revert=True,
                repo_root=repo_dir,
            )
            self.assertFalse(is_valid)
            # Revert is True: unauthorized modification to sibling file was reverted back to initial commit!
            self.assertEqual(sibling_file.read_text(encoding="utf-8"), "def sibling_symbol(): pass\n")
            # Owned seam modification remains intact
            self.assertEqual(seam_file.read_text(encoding="utf-8"), "def owned_symbol(): return True\n")

    def test_must_not_touch_err_01_no_violation_when_modifying_only_owned_seam(self) -> None:
        """[ERR-OWN-01] No boundary violation when worker modifies only owned seam and corresponding test."""
        modified_files = ["owned_seam.py", "tests/test_owned_seam.py"]
        must_not_touch = "scripts/sibling_worker.py, rules/other_seam.md"
        is_valid, violations, diagnostic = self.validator.check_boundary_ownership_violations(
            modified_files=modified_files,
            must_not_touch=must_not_touch,
        )
        self.assertTrue(is_valid, "Should be valid when no files in Must Not Touch are modified")
        self.assertEqual(violations, [])
        self.assertEqual(diagnostic, "")

    def test_must_not_touch_edge_01_no_violation_on_single_ticket_frontier(self) -> None:
        """[EDGE-OWN-01] When Must Not Touch is None, arbitrary owned edits do not trigger boundary violation."""
        modified_files = ["scripts/seam.py", "tests/test_seam.py"]
        must_not_touch = "None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)"
        is_valid, violations, diagnostic = self.validator.check_boundary_ownership_violations(
            modified_files=modified_files,
            must_not_touch=must_not_touch,
        )
        self.assertTrue(is_valid)
        self.assertEqual(violations, [])
        self.assertEqual(diagnostic, "")

    def test_must_not_touch_err_01_no_false_positive_on_suffix_or_sibling_hierarchy(self) -> None:
        """
        [ERR-OWN-01] Relative modified paths sharing a suffix with longer prohibited sibling paths
        (e.g. utils.py vs other/dir/utils.py, bar/foo.py vs other/bar/foo.py) must NOT falsely match,
        while directory-level prohibitions still block files inside the prohibited directory.
        """
        is_valid, violations, diagnostic = self.validator.check_boundary_ownership_violations(
            modified_files=["utils.py", "bar/foo.py", "other/bar/foo.py"],
            must_not_touch="other/dir/utils.py, other/bar/foo.py",
        )
        self.assertFalse(is_valid, "Exact match 'other/bar/foo.py' must still be flagged")
        self.assertEqual(violations, ["other/bar/foo.py"])
        self.assertNotIn("utils.py", violations)
        self.assertNotIn("bar/foo.py", violations)
        self.assertIn("BOUNDARY_OWNERSHIP_VIOLATION", diagnostic)

        # Pure non-overlapping suffix matches must pass cleanly
        is_valid_clean, violations_clean, diag_clean = self.validator.check_boundary_ownership_violations(
            modified_files=["utils.py", "bar/foo.py", "src/other/bar/foo.py"],
            must_not_touch="other/dir/utils.py, other/bar/foo.py",
        )
        self.assertTrue(is_valid_clean, f"Expected no violations for distinct hierarchies, got: {violations_clean}")
        self.assertEqual(violations_clean, [])
        self.assertEqual(diag_clean, "")

        # Reverse direction: prohibited is shorter ('bar/foo.py'), modified is deeper ('other/bar/foo.py')
        is_valid_rev, violations_rev, _ = self.validator.check_boundary_ownership_violations(
            modified_files=["other/bar/foo.py"],
            must_not_touch="bar/foo.py",
        )
        self.assertTrue(is_valid_rev, f"Deeper path must not match unrelated shorter relative path, got: {violations_rev}")

        # Directory-level prohibition must still block files inside the prohibited directory, without prefix collisions
        is_valid_dir, violations_dir, _ = self.validator.check_boundary_ownership_violations(
            modified_files=["other/dir/nested/helper.py", "other/dir_v2/helper.py"],
            must_not_touch="other/dir/",
        )
        self.assertFalse(is_valid_dir)
        self.assertEqual(violations_dir, ["other/dir/nested/helper.py"])


class TestNativeSwarmCompositionIntegrityValidator(unittest.TestCase):
    """
    Test suite for Ticket 13: Enforce Native Swarm Lazy Verifier Activation and Scaling Ratio Invariants in Runbooks and Validator.
    Verifies scenarios [ERR-SWARM-COMP-01] and [EDGE-SWARM-COMP-01].
    """
    __qualname__ = "TestNativeSwarmCompositionIntegrityValidator lazy_verifier or swarm_comp"

    def setUp(self) -> None:
        self.validator = ManifestValidator()

    def _seed_swarm_skills(self, tmp_root: Path) -> None:
        for rel in (
            Path("skills/implement-spawn/SKILL.md"),
            Path("skills/to-tickets/SKILL.md"),
            Path("skills/ask-matt/SKILL.md"),
        ):
            dest = tmp_root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO_ROOT / rel, dest)

    def test_lazy_verifier_activation_live_repo_invariants_pass(self) -> None:
        """[ERR-SWARM-COMP-01] [DUAL-ENG-01] Validates that live repository satisfies native swarm lazy verifier, workspace: 'share', and Dual-Engine routing invariants."""
        scanned, errors = self.validator.validate_swarm_composition_invariants(REPO_ROOT)
        self.assertEqual(scanned, 3, f"Expected 3 runbook files scanned, got {scanned}")
        self.assertEqual(errors, [], f"Expected 0 errors on live repo, got: {[e.format(REPO_ROOT) for e in errors]}")

    def test_lazy_verifier_activation_err_swarm_comp_01_flags_missing_lazy_verifier(self) -> None:
        """[ERR-SWARM-COMP-01] Flags missing Lazy Verifier Activation or premature Turn 1 verifier spawning prohibition."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            self._seed_swarm_skills(tmp_root)

            target_rel_paths = [
                Path("skills/implement-spawn/SKILL.md"),
                Path("skills/ask-matt/SKILL.md"),
            ]

            for rel_path in target_rel_paths:
                file_path = tmp_root / rel_path
                orig_text = file_path.read_text(encoding="utf-8")
                corrupted = re.sub(r"Lazy\s+Verifier\s+Activation", "Immediate Verifier Activation", orig_text, flags=re.IGNORECASE)
                corrupted = re.sub(r'swarm\{\s*action:\s*"add"\s*\}', "", corrupted)
                file_path.write_text(corrupted, encoding="utf-8")

                scanned, errors = self.validator.validate_swarm_composition_invariants(tmp_root)
                self.assertEqual(scanned, 3)
                self.assertTrue(
                    any(e.file_path == file_path and ("Lazy Verifier Activation" in e.message or "swarm{action: \"add\"}" in e.message) for e in errors),
                    f"Expected validation error on {rel_path} for missing Lazy Verifier Activation or swarm action add, got: {[e.message for e in errors]}",
                )

                file_path.write_text(orig_text, encoding="utf-8")

    def test_lazy_verifier_activation_err_swarm_comp_01_flags_missing_workspace_share(self) -> None:
        """[ERR-SWARM-COMP-01] Flags missing workspace: 'share' worktree rule across all 3 orchestration skills."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            self._seed_swarm_skills(tmp_root)

            target_rel_paths = [
                Path("skills/implement-spawn/SKILL.md"),
                Path("skills/to-tickets/SKILL.md"),
                Path("skills/ask-matt/SKILL.md"),
            ]

            for rel_path in target_rel_paths:
                file_path = tmp_root / rel_path
                orig_text = file_path.read_text(encoding="utf-8")
                corrupted = re.sub(r'workspace:\s*"share"', 'workspace: "branch"', orig_text)
                file_path.write_text(corrupted, encoding="utf-8")

                scanned, errors = self.validator.validate_swarm_composition_invariants(tmp_root)
                self.assertTrue(
                    any(e.file_path == file_path and 'workspace: "share"' in e.message for e in errors),
                    f"Expected validation error on {rel_path} for missing workspace: 'share', got: {[e.message for e in errors]}",
                )

                file_path.write_text(orig_text, encoding="utf-8")

    def test_swarm_comp_edge_01_scaling_ratio_and_routing(self) -> None:
        """[EDGE-SWARM-COMP-01] Flags missing 1 @verifier per 2–4 @author workers scaling ratio and single-ticket routing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            self._seed_swarm_skills(tmp_root)

            target_rel_paths = [
                Path("skills/implement-spawn/SKILL.md"),
                Path("skills/ask-matt/SKILL.md"),
            ]

            for rel_path in target_rel_paths:
                file_path = tmp_root / rel_path
                orig_text = file_path.read_text(encoding="utf-8")
                corrupted = re.sub(r"1\s*`?@verifier`?\s*per\s*2[–\-]4\s*`?@author", "1 verifier per author", orig_text)
                file_path.write_text(corrupted, encoding="utf-8")

                scanned, errors = self.validator.validate_swarm_composition_invariants(tmp_root)
                self.assertTrue(
                    any(e.file_path == file_path and "scaling ratio" in e.message.lower() for e in errors),
                    f"Expected validation error on {rel_path} for missing verifier scaling ratio, got: {[e.message for e in errors]}",
                )

                file_path.write_text(orig_text, encoding="utf-8")

    def test_dual_eng_01_02_and_edge_01_live_repo_routing_matrix_and_constraints(self) -> None:
        """[DUAL-ENG-01] [DUAL-ENG-02] [EDGE-DUAL-ENG-01] Verifies Dual-Engine matrix, run_workflow constraints, and Lazy Verifier across all 3 skills."""
        skill_paths = [
            REPO_ROOT / "skills" / "implement-spawn" / "SKILL.md",
            REPO_ROOT / "skills" / "to-tickets" / "SKILL.md",
            REPO_ROOT / "skills" / "ask-matt" / "SKILL.md",
        ]
        for skill_path in skill_paths:
            text = skill_path.read_text(encoding="utf-8")
            with self.subTest(skill=skill_path.parent.name):
                self.assertRegex(text, r"(?i)native\s+`?/swarm`?")
                self.assertRegex(text, r'workspace:\s*"share"')
                self.assertRegex(text, r"(?i)agy-matt\s+spawn")
                self.assertRegex(text, r"(?i)concurrency\s*[=:]?\s*1")
                self.assertIn("--allow-shared-tree", text)
                self.assertIn("--frontier", text)
                self.assertIn("--single-wave", text)
                self.assertRegex(text, r"(?i)\[PROGRESS\]")
                self.assertIn("600s", text)
                self.assertIn("run_workflow", text)
                self.assertRegex(text, r"(?i)read-only")
                self.assertRegex(text, r"(?i)ungranted\s+approvals")
                self.assertRegex(text, r"parallel\(\)")
                self.assertRegex(text, r"(?i)cancel")

    def test_err_dual_eng_01_rejects_omitted_matrix_or_run_workflow_constraints(self) -> None:
        """[ERR-DUAL-ENG-01] Rejects missing Dual-Engine matrix, run_workflow constraints, or primary skill >250 lines with exit 1."""
        import subprocess

        target_rel_paths = [
            Path("skills/implement-spawn/SKILL.md"),
            Path("skills/to-tickets/SKILL.md"),
            Path("skills/ask-matt/SKILL.md"),
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            self._seed_swarm_skills(tmp_root)

            for rel_path in target_rel_paths:
                file_path = tmp_root / rel_path
                orig_text = file_path.read_text(encoding="utf-8")

                # Case A: Omit run_workflow approval & parallel() cancellation constraints
                corrupted_rw = re.sub(r"run_workflow", "parallel_eval", orig_text)
                corrupted_rw = re.sub(r"parallel\(\)", "batch()", corrupted_rw)
                corrupted_rw = re.sub(r"(?i)ungranted\s+approvals", "interactive prompts", corrupted_rw)
                file_path.write_text(corrupted_rw, encoding="utf-8")

                _, errors_rw = self.validator.validate_swarm_composition_invariants(tmp_root)
                self.assertTrue(
                    any(
                        e.file_path == file_path and e.category == "SWARM_COMPOSITION_INVARIANT_VIOLATION"
                        for e in errors_rw
                    ),
                    f"Expected SWARM_COMPOSITION_INVARIANT_VIOLATION on {rel_path} for missing run_workflow constraints, got: {errors_rw}",
                )

                # Case B: Omit Dual-Engine standalone sidebar options (concurrency=1 / --allow-shared-tree / --single-wave / 600s)
                corrupted_de = re.sub(r"agy-matt\s+spawn", "manual-spawn", orig_text, flags=re.IGNORECASE)
                corrupted_de = re.sub(r"--allow-shared-tree", "--unsafe", corrupted_de)
                corrupted_de = re.sub(r"600s", "0s", corrupted_de)
                file_path.write_text(corrupted_de, encoding="utf-8")

                _, errors_de = self.validator.validate_swarm_composition_invariants(tmp_root)
                self.assertTrue(
                    any(
                        e.file_path == file_path and e.category == "SWARM_COMPOSITION_INVARIANT_VIOLATION"
                        for e in errors_de
                    ),
                    f"Expected SWARM_COMPOSITION_INVARIANT_VIOLATION on {rel_path} for missing Dual-Engine spawn matrix, got: {errors_de}",
                )

                file_path.write_text(orig_text, encoding="utf-8")

        # Case C: Verify primary skill >250 lines still triggers SKILL_LINE_COUNT_EXCEEDED via CLI exit 1
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            (tmp_root / "skills" / "implement").mkdir(parents=True, exist_ok=True)
            impl_text = (REPO_ROOT / "skills" / "implement" / "SKILL.md").read_text(encoding="utf-8")
            (tmp_root / "skills" / "implement" / "SKILL.md").write_text(
                impl_text + ("\n# extra padding line\n" * 60), encoding="utf-8"
            )
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", str(tmp_root)],
                capture_output=True,
                text=True,
                timeout=15.0,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("SKILL_LINE_COUNT_EXCEEDED", proc.stdout + proc.stderr)


class TestWorkspaceIsolationValidator(unittest.TestCase):
    """
    Validates [TEST-ISO-02] and [ERR-TEST-ISO-02]:
    Ensures unit tests never invoke mutating entrypoints against live REPO_ROOT.
    """

    def setUp(self) -> None:
        self.validator = ManifestValidator()

    def test_workspace_isolation_live_repo_passes(self) -> None:
        """[TEST-ISO-02] Live repo tests directory must pass workspace isolation with 0 violations."""
        scanned, errors = self.validator.validate_test_workspace_isolation(REPO_ROOT)
        self.assertGreater(scanned, 0)
        self.assertEqual(errors, [], f"Live tests must not violate workspace isolation: {[e.message for e in errors]}")

    def test_workspace_isolation_flags_mutating_frontier_call(self) -> None:
        """[ERR-TEST-ISO-02] Flags test invoking implement_spawn_entrypoint with --frontier and live REPO_ROOT."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            tests_dir = tmp_root / "tests"
            tests_dir.mkdir(parents=True, exist_ok=True)
            bad_test = tests_dir / "test_leak.py"
            bad_test.write_text(
                'status = implement_spawn_entrypoint(["--frontier", "--root", str(REPO_ROOT)])\n',
                encoding="utf-8",
            )
            scanned, errors = self.validator.validate_test_workspace_isolation(tmp_root)
            self.assertEqual(scanned, 1)
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0].category, "TEST_WORKSPACE_ISOLATION_VIOLATION")
            self.assertIn("Mutating implement_spawn_entrypoint invoked with live REPO_ROOT", errors[0].message)

    def test_workspace_isolation_flags_mutating_claim_call(self) -> None:
        """[ERR-TEST-ISO-02] Flags test invoking claim_tickets_atomic with live REPO_ROOT."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            tests_dir = tmp_root / "tests"
            tests_dir.mkdir(parents=True, exist_ok=True)
            bad_test = tests_dir / "test_leak_claim.py"
            bad_test.write_text(
                'res = claim_tickets_atomic(["01"], root_dir=REPO_ROOT)\n',
                encoding="utf-8",
            )
            scanned, errors = self.validator.validate_test_workspace_isolation(tmp_root)
            self.assertEqual(scanned, 1)
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0].category, "TEST_WORKSPACE_ISOLATION_VIOLATION")
            self.assertIn("Mutating ticket claim/resolve function invoked with live REPO_ROOT", errors[0].message)


class TestEphemeralGitignoredLinkExemption(unittest.TestCase):
    """
    Validates Ephemeral Gitignored Link Exemption across all markdown files:
    - [LINK-EPHEM-01]: Fresh clone without .scratch, .worktrees, or .agents passes validation.
    - [LINK-EPHEM-02]: Strict existence and anchor validation preserved for tracked assets.
    - [ERR-LINK-TRAVERSAL-01]: Root escape traversal, nested subdir rejection, sibling URI rejection, unreadable files.
    - [EDGE-LINK-IDEMP-01]: Idempotent validation during partial .scratch cleanup and template preservation.
    """

    def setUp(self) -> None:
        if LinkIntegrityValidator is None:
            self.fail("LinkIntegrityValidator could not be imported (RED phase)")
        self.validator = LinkIntegrityValidator()

    def test_link_ephem_01_fresh_clone_missing_ephemeral_dirs_exempted(self) -> None:
        """[LINK-EPHEM-01] Ephemeral gitignored targets (.scratch, .worktrees, .agents) are exempted on fresh clone."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(tmpdir).resolve()

            # Ensure ephemeral directories do NOT exist on disk
            self.assertFalse((repo_root / ".scratch").exists())
            self.assertFalse((repo_root / ".worktrees").exists())
            self.assertFalse((repo_root / ".agents").exists())

            # Root markdown file with diverse relative, workspace URI, and canonical prefix links
            project_state = repo_root / "PROJECT_STATE.md"
            project_state.write_text(
                "# Project State\n\n"
                "- Spec: [Spec 1](./.scratch/foo/spec.md)\n"
                "- Task Graph: [Graph](.scratch/bar/task-graph.md)\n"
                "- Agent doc: [Agent](.agents/plugins/agy-matt/README.md)\n"
                f"- Workspace URI: [Local file](file://{repo_root}/.scratch/foo/spec.md)\n"
                "- Root placeholder URI: [Placeholder file](file://<root_dir>/.scratch/foo/spec.md)\n"
                f"- Canonical URI: [Fallback file](file://{CANONICAL_REPO_PREFIX}/.scratch/foo/spec.md)\n",
                encoding="utf-8",
            )

            # Subdirectory tracked markdown file with parent relative links
            skills_dir = repo_root / "skills" / "my-skill"
            skills_dir.mkdir(parents=True)
            skill_md = skills_dir / "SKILL.md"
            skill_md.write_text(
                "# My Skill\n\n"
                "- Worktree ref: [Worktree](../../.worktrees/wt-1/README.md)\n"
                "- Scratch ref: [Scratch](../../.scratch/foo/spec.md)\n",
                encoding="utf-8",
            )

            scanned, link_count, errors = self.validator.validate_all(repo_root)
            self.assertEqual(
                errors,
                [],
                f"Expected 0 errors for ephemeral gitignored links, got: {[e.message for e in errors]}",
            )
            self.assertEqual(scanned, 2)
            self.assertGreaterEqual(link_count, 8)

    def test_link_ephem_02_tracked_repository_assets_strict_validation(self) -> None:
        """[LINK-EPHEM-02] Strict existence and anchor validation preserved for tracked repository assets."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(tmpdir).resolve()

            # Valid tracked file with headings and lines
            tracked = repo_root / "tracked.md"
            tracked.write_text("# Tracked Heading\nLine 2\nLine 3\n", encoding="utf-8")

            # Document with missing tracked assets and broken anchors
            doc = repo_root / "PROJECT_STATE.md"
            doc.write_text(
                "# Project State\n\n"
                "- [Skills](skills/missing/SKILL.md)\n"
                "- [Agents](agents/missing.md)\n"
                "- [Docs](docs/missing.md)\n"
                "- [Scripts](scripts/missing.sh)\n"
                "- [Rules](rules/missing.md)\n"
                "- [Templates](templates/missing.html)\n"
                "- [Schemas](schemas/missing.json)\n"
                "- [Bad Anchor](tracked.md#nonexistent-heading)\n"
                "- [Bad Line](tracked.md#L9999)\n",
                encoding="utf-8",
            )

            scanned, link_count, errors = self.validator.validate_all(repo_root)
            self.assertEqual(scanned, 2)

            broken_links = [e for e in errors if e.category == "BROKEN_INTERNAL_LINK"]
            broken_anchors = [e for e in errors if e.category == "BROKEN_ANCHOR"]
            broken_line_anchors = [e for e in errors if e.category == "BROKEN_LINE_ANCHOR"]

            self.assertEqual(len(broken_links), 7, f"Expected 7 broken tracked asset links, got {len(broken_links)}")
            self.assertEqual(len(broken_anchors), 1, f"Expected 1 broken anchor, got {len(broken_anchors)}")
            self.assertEqual(len(broken_line_anchors), 1, f"Expected 1 broken line anchor, got {len(broken_line_anchors)}")

            missing_targets = {e.message for e in broken_links}
            self.assertTrue(any("skills/missing/SKILL.md" in m for m in missing_targets))
            self.assertTrue(any("agents/missing.md" in m for m in missing_targets))
            self.assertTrue(any("docs/missing.md" in m for m in missing_targets))
            self.assertTrue(any("scripts/missing.sh" in m for m in missing_targets))
            self.assertTrue(any("rules/missing.md" in m for m in missing_targets))
            self.assertTrue(any("templates/missing.html" in m for m in missing_targets))
            self.assertTrue(any("schemas/missing.json" in m for m in missing_targets))
            self.assertIn("nonexistent-heading", broken_anchors[0].message)
            self.assertIn("L9999", broken_line_anchors[0].message)

    def test_err_link_traversal_01_root_escape_and_subdirectory_rejection(self) -> None:
        """[ERR-LINK-TRAVERSAL-01] Traversal escape, nested subdir .scratch, sibling URI, and unreadable files rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(tmpdir).resolve()

            doc = repo_root / "README.md"
            doc.write_text(
                "# Security Test\n\n"
                "- Traversal 1: [Escape 1](../../.scratch/outside.md)\n"
                "- Traversal 2: [Escape 2](../../.scratch/../../etc/passwd)\n"
                "- Traversal 3: [Escape 3](file:///tmp/.scratch/outside.md)\n"
                "- Traversal 4: [Escape 4](file://<root_dir>/.scratch/../../etc/passwd)\n"
                "- Subdir scratch: [Nested docs](docs/.scratch/missing.md)\n"
                "- Subdir agents: [Nested skills](skills/my-skill/.agents/missing.md)\n"
                "- Sibling URI: [Sibling](file:///srv/agy-workspaces/booster/agy-matt-evil/.scratch/x.md)\n",
                encoding="utf-8",
            )

            link_count, errors = self.validator.validate_file(doc, repo_root)
            self.assertEqual(link_count, 7)
            self.assertEqual(
                len(errors),
                7,
                f"Expected 7 BROKEN_INTERNAL_LINK errors for invalid traversals, got {len(errors)}: {[e.message for e in errors]}",
            )
            for err in errors:
                self.assertEqual(err.category, "BROKEN_INTERNAL_LINK")

            # Test unreadable markdown file error handling
            unreadable = repo_root / "unreadable.md"
            unreadable.write_text("# Private\n", encoding="utf-8")
            unreadable.chmod(0o000)
            try:
                count, read_errors = self.validator.validate_file(unreadable, repo_root)
                self.assertEqual(count, 0)
                self.assertEqual(len(read_errors), 1)
                self.assertEqual(read_errors[0].category, "FILE_READ_ERROR")
                self.assertIn("Could not read markdown file", read_errors[0].message)
            finally:
                unreadable.chmod(0o644)

    def test_edge_link_idemp_01_idempotent_cleanup_and_template_placeholders(self) -> None:
        """[EDGE-LINK-IDEMP-01] Partial .scratch exists while historical targets deleted; template placeholders preserved."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(tmpdir).resolve()

            # Active feature exists in .scratch
            active_scratch = repo_root / ".scratch" / "active-feature"
            active_scratch.mkdir(parents=True)
            (active_scratch / "spec.md").write_text("# Active Spec\n", encoding="utf-8")

            # Historical feature in .scratch was deleted (does not exist)
            self.assertFalse((repo_root / ".scratch" / "archived-feature" / "spec.md").exists())

            # PROJECT_STATE.md references both active and historical targets
            project_state = repo_root / "PROJECT_STATE.md"
            project_state.write_text(
                "# Progress\n\n"
                "- [Active Spec](./.scratch/active-feature/spec.md)\n"
                "- [Historical Spec](./.scratch/archived-feature/spec.md)\n",
                encoding="utf-8",
            )

            # Template files with placeholder syntax
            templates_dir = repo_root / "templates"
            templates_dir.mkdir(parents=True)
            (templates_dir / "ticket-template.md").write_text(
                "# Ticket Template\n\n"
                "- Context: [.scratch/<feature-slug>/spec.md](.scratch/<feature-slug>/spec.md)\n"
                "- Issues: [Issue 1](./issues/01-core.md)\n",
                encoding="utf-8",
            )

            skills_res_dir = repo_root / "skills" / "implement" / "resources"
            skills_res_dir.mkdir(parents=True)
            (skills_res_dir / "resource-template.md").write_text(
                "# Resource\n\n"
                "- [Ticket](issues/<slug>.md)\n",
                encoding="utf-8",
            )

            # Validate multiple times to verify idempotency across cleanups
            for iteration in range(2):
                scanned, link_count, errors = self.validator.validate_all(repo_root)
                self.assertEqual(
                    errors,
                    [],
                    f"Iteration {iteration}: Expected 0 errors, got: {[e.message for e in errors]}",
                )
                self.assertEqual(scanned, 3)


class TestLinkTraversalAndCleanupIdempotency(unittest.TestCase):
    """
    [ERR-LINK-TRAVERSAL-01] & [EDGE-LINK-IDEMP-01]:
    Harden LinkIntegrityValidator against path-traversal escapes, nested subdirectory
    .scratch/.agents references, sibling-prefix file:// URIs, and permission-revoked markdown files,
    while guaranteeing idempotent exemption during partial .scratch/ cleanup and preserving
    existing template placeholder exemptions.
    """

    def setUp(self) -> None:
        if LinkIntegrityValidator is None:
            self.fail("LinkIntegrityValidator could not be imported (RED phase)")
        self.validator = LinkIntegrityValidator()

    def test_err_link_traversal_01_root_escape_and_subdirectory_rejection(self) -> None:
        """[ERR-LINK-TRAVERSAL-01] Traversal escapes, nested subdir .scratch, sibling URIs, and unreadable files rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir).resolve()
            repo_root = tmp_path / "repo"
            repo_root.mkdir()

            # Ensure an out-of-root .scratch file actually exists on disk to verify
            # that out-of-root targets fail even when the file exists
            outside_scratch = tmp_path / ".scratch"
            outside_scratch.mkdir()
            outside_file = outside_scratch / "outside.md"
            outside_file.write_text("# Outside\n", encoding="utf-8")

            doc = repo_root / "README.md"
            doc.write_text(
                "# Security Test\n\n"
                f"- Traversal 1: [Escape 1](../../.scratch/outside.md)\n"
                "- Traversal 2: [Escape 2](../../.scratch/../../etc/passwd)\n"
                f"- Traversal 3: [Escape 3](file://{outside_file})\n"
                "- Traversal 4: [Escape 4](file://<root_dir>/.scratch/../../etc/passwd)\n"
                "- Subdir scratch: [Nested docs](docs/.scratch/missing.md)\n"
                "- Subdir agents: [Nested skills](skills/my-skill/.agents/missing.md)\n"
                "- Sibling URI: [Sibling](file:///srv/agy-workspaces/booster/agy-matt-evil/.scratch/x.md)\n",
                encoding="utf-8",
            )

            link_count, errors = self.validator.validate_file(doc, repo_root)
            self.assertEqual(link_count, 7)
            self.assertEqual(
                len(errors),
                7,
                f"Expected 7 BROKEN_INTERNAL_LINK errors for invalid traversals, got {len(errors)}: {[e.message for e in errors]}",
            )
            for err in errors:
                self.assertEqual(err.category, "BROKEN_INTERNAL_LINK")
                self.assertEqual(err.error_code, "BROKEN_INTERNAL_LINK")

            # Test unreadable markdown file error handling with chmod 000
            unreadable = repo_root / "unreadable.md"
            unreadable.write_text("# Private\n", encoding="utf-8")
            unreadable.chmod(0o000)
            try:
                count, read_errors = self.validator.validate_file(unreadable, repo_root)
                self.assertEqual(count, 0)
                self.assertEqual(len(read_errors), 1)
                self.assertEqual(read_errors[0].category, "FILE_READ_ERROR")
                self.assertEqual(read_errors[0].error_code, "FILE_READ_ERROR")
                self.assertEqual(read_errors[0].line, 0)
                self.assertEqual(read_errors[0].line_number, 0)
                self.assertIn("Could not read markdown file", read_errors[0].message)
            finally:
                unreadable.chmod(0o644)

    def test_edge_link_idemp_01_idempotent_cleanup_and_template_placeholders(self) -> None:
        """[EDGE-LINK-IDEMP-01] Partial .scratch exists while historical targets deleted; template placeholders preserved across iterations."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(tmpdir).resolve()

            # Active feature exists in .scratch
            active_scratch = repo_root / ".scratch" / "active-feature"
            active_scratch.mkdir(parents=True)
            (active_scratch / "spec.md").write_text("# Active Spec\n", encoding="utf-8")

            # Historical feature in .scratch was deleted (does not exist)
            self.assertFalse((repo_root / ".scratch" / "archived-feature" / "spec.md").exists())

            # PROJECT_STATE.md references both active and historical targets
            project_state = repo_root / "PROJECT_STATE.md"
            project_state.write_text(
                "# Progress\n\n"
                "- [Active Spec](./.scratch/active-feature/spec.md)\n"
                "- [Historical Spec](./.scratch/archived-feature/spec.md)\n",
                encoding="utf-8",
            )

            # Template files with placeholder syntax in templates/ and skills/*/resources/
            templates_dir = repo_root / "templates"
            templates_dir.mkdir(parents=True)
            (templates_dir / "ticket-template.md").write_text(
                "# Ticket Template\n\n"
                "- Context: [.scratch/<feature-slug>/spec.md](.scratch/<feature-slug>/spec.md)\n"
                "- Issues: [Issue 1](./issues/01-core.md)\n",
                encoding="utf-8",
            )

            skills_res_dir = repo_root / "skills" / "implement" / "resources"
            skills_res_dir.mkdir(parents=True)
            (skills_res_dir / "resource-template.md").write_text(
                "# Resource\n\n"
                "- [Ticket](issues/<slug>.md)\n"
                "- [Relative Scratch](./.scratch/<slug>/spec.md)\n",
                encoding="utf-8",
            )

            # Validate multiple times to verify idempotency across cleanups
            for iteration in range(3):
                scanned, link_count, errors = self.validator.validate_all(repo_root)
                self.assertEqual(
                    errors,
                    [],
                    f"Iteration {iteration}: Expected 0 errors, got: {[e.message for e in errors]}",
                )
                self.assertEqual(scanned, 3)


class TestPruneConnectRPCShims(unittest.TestCase):
    """[PRUNE-CONNECTRPC-01] Verifies dead ConnectRPC/Brain shims and obsolete assertions are excised."""

    def test_prune_connectrpc_01_dead_shims_excised(self) -> None:
        verify_path = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        verify_src = verify_path.read_text(encoding="utf-8")
        pruned_symbols = (
            "find_agentapi_client",
            "discover_command_center",
            "dispatch_completion_signal",
        )
        for sym in pruned_symbols:
            self.assertFalse(
                hasattr(ManifestValidator, sym),
                f"ManifestValidator.{sym} must be excised",
            )
            self.assertNotIn(
                sym,
                verify_src,
                f"{sym} reference must be excised from verify_integrity.py",
            )

    def test_prune_connectrpc_01_resilience_invariants_clean_without_connectrpc(self) -> None:
        validator = ManifestValidator()
        scanned, errors = validator.validate_worker_report_resilience_invariants(REPO_ROOT)
        self.assertEqual(errors, [], f"Expected 0 resilience invariant errors, got: {[e.message for e in errors]}")
        self.assertGreaterEqual(scanned, 4)


class TestModularRuntimeIntegrityDecoupling(unittest.TestCase):
    """[MOD-RT-02] & [ERR-PARITY-03] Decoupled ManifestValidator, agy_matt script/parity gates, and mypy strict."""

    def setUp(self) -> None:
        self.validator = ManifestValidator()

    def test_mod_rt_02_decoupled_verify_integrity_and_mypy_gate(self) -> None:
        verify_path = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        verify_src = verify_path.read_text(encoding="utf-8")

        for pruned_sym in (
            "render_task_dashboard",
            "write_canonical_task_dashboard",
            "rescan_and_refresh_dashboard",
            "find_agentapi_client",
            "discover_command_center",
            "dispatch_completion_signal",
        ):
            self.assertFalse(
                hasattr(ManifestValidator, pruned_sym),
                f"ManifestValidator.{pruned_sym} must be excised",
            )
            self.assertNotIn(
                pruned_sym,
                verify_src,
                f"Obsolete symbol {pruned_sym} must be excised from verify_integrity.py",
            )

        for regex_patcher in ("update_task_graph_progress", "_update_task_graph_phase_status"):
            self.assertNotIn(
                regex_patcher,
                verify_src,
                f"Runtime Markdown regex patcher {regex_patcher} must not exist in verify_integrity.py",
            )

        integrity_sh = (REPO_ROOT / "scripts" / "verify-plugin-integrity.sh").read_text(encoding="utf-8")
        self.assertIn("scripts/agy_matt", integrity_sh)
        self.assertIn("mypy --strict", integrity_sh)

        # validate_scripts checks scripts/agy-matt (+x, shebang) and compiles scripts/agy_matt/*.py
        with tempfile.TemporaryDirectory() as tmpdir:
            scripts_dir = Path(tmpdir) / "scripts"
            agy_pkg = scripts_dir / "agy_matt"
            agy_pkg.mkdir(parents=True, exist_ok=True)
            cli_file = scripts_dir / "agy-matt"
            cli_file.write_text("#!/usr/bin/env python3\nprint('ok')\n", encoding="utf-8")
            cli_file.chmod(0o644)
            (agy_pkg / "__init__.py").write_text("x = 1\n", encoding="utf-8")
            (agy_pkg / "broken.py").write_text("def broken(:\n    pass\n", encoding="utf-8")

            scanned, errors = self.validator.validate_scripts(scripts_dir)
            self.assertGreaterEqual(scanned, 3)
            self.assertTrue(
                any(e.category == "SCRIPT_NOT_EXECUTABLE" and "agy-matt" in str(e.file_path) for e in errors),
                f"Expected SCRIPT_NOT_EXECUTABLE for scripts/agy-matt, got: {errors}",
            )
            self.assertTrue(
                any(e.category == "SCRIPT_SYNTAX_ERROR" and "broken.py" in str(e.file_path) for e in errors),
                f"Expected SCRIPT_SYNTAX_ERROR for broken.py, got: {errors}",
            )

        # validate_spec_engine_and_schemas accepts thin shim delegating to agy-matt spec without verify_spec.py text
        with tempfile.TemporaryDirectory() as tmpdir:
            mock_root = Path(tmpdir)
            (mock_root / "schemas").mkdir()
            (mock_root / "schemas" / "workflow-schema.json").write_text(
                (REPO_ROOT / "schemas" / "workflow-schema.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            res_dir = mock_root / "skills" / "to-spec" / "resources"
            res_dir.mkdir(parents=True)
            for tmpl in ("living-spec-template.md", "delta-spec-template.md", "spec-template.md"):
                (res_dir / tmpl).write_text(
                    (REPO_ROOT / "skills" / "to-spec" / "resources" / tmpl).read_text(encoding="utf-8"),
                    encoding="utf-8",
                )
            (mock_root / "scripts" / "internal").mkdir(parents=True)
            v_spec_sh = mock_root / "scripts" / "verify-spec.sh"
            v_spec_sh.write_text('#!/usr/bin/env bash\nset -euo pipefail\nexec "$(dirname "$0")/agy-matt" spec "$@"\n', encoding="utf-8")
            v_spec_sh.chmod(0o755)
            (mock_root / "scripts" / "internal" / "verify_spec.py").write_text("def main(argv=None): return 0\n", encoding="utf-8")
            _, spec_errors = self.validator.validate_spec_engine_and_schemas(mock_root)
            self.assertEqual(spec_errors, [], f"Expected thin shim verify-spec.sh -> agy-matt spec to pass: {spec_errors}")

    def _seed_parity_checkout(self, root: Path) -> None:
        valid_installer = (
            "#!/usr/bin/env bash\n"
            "RUNTIME_ASSETS=(\n"
            '  "plugin.json" "hooks.json" "icon.png" "README.md"\n'
            '  "skills" "agents" "rules" "scripts" "hooks" "templates" "schemas"\n'
            ")\n"
            'find "${TARGET_DIR}" -type d -name "__pycache__" -exec rm -rf {} +\n'
            'find "${TARGET_DIR}" -type f -name "*.pyc" -delete\n'
            'chmod -R +x "${TARGET_DIR}/scripts"\n'
            'chmod -R +x "${TARGET_DIR}/hooks"\n'
        )
        (root / "scripts" / "agy_matt").mkdir(parents=True, exist_ok=True)
        for rel in ("install.sh", "scripts/install.sh", "scripts/enable-in-project.sh", "scripts/package-bundle.sh"):
            p = root / rel
            p.write_text(valid_installer, encoding="utf-8")
            p.chmod(0o755)
        cli = root / "scripts" / "agy-matt"
        cli.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
        cli.chmod(0o755)
        (root / "scripts" / "agy_matt" / "__init__.py").write_text("", encoding="utf-8")
        (root / "scripts" / "agy_matt" / "updater.py").write_text("# updater\n", encoding="utf-8")
        (root / "scripts" / "agy_matt" / "cli.py").write_text('subparsers.add_parser("update")\n', encoding="utf-8")
        uninstall_sh = root / "uninstall.sh"
        uninstall_sh.write_text('#!/usr/bin/env bash\nSCOPE="project"\n', encoding="utf-8")
        uninstall_sh.chmod(0o755)

    def test_err_parity_03_rejects_missing_or_non_executable_agy_matt_or_package(self) -> None:
        import subprocess

        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"

        # Case 1: missing scripts/agy-matt
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._seed_parity_checkout(root)
            (root / "scripts" / "agy-matt").unlink()
            _, errors = self.validator.validate_installer_asset_parity(root)
            self.assertTrue(
                any(e.category == "INSTALLER_PARITY_VIOLATION" and "agy-matt" in e.message for e in errors),
                f"Expected INSTALLER_PARITY_VIOLATION for missing scripts/agy-matt, got: {errors}",
            )
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", str(root)],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("agy-matt", proc.stdout + proc.stderr)

        # Case 2: non-executable scripts/agy-matt (chmod -x)
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._seed_parity_checkout(root)
            (root / "scripts" / "agy-matt").chmod(0o644)
            _, errors = self.validator.validate_installer_asset_parity(root)
            self.assertTrue(
                any(e.category == "INSTALLER_PARITY_VIOLATION" and "agy-matt" in e.message for e in errors),
                f"Expected INSTALLER_PARITY_VIOLATION for non-executable scripts/agy-matt, got: {errors}",
            )
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", str(root)],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("agy-matt", proc.stdout + proc.stderr)

        # Case 3: missing scripts/agy_matt/__init__.py
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._seed_parity_checkout(root)
            (root / "scripts" / "agy_matt" / "__init__.py").unlink()
            _, errors = self.validator.validate_installer_asset_parity(root)
            self.assertTrue(
                any(e.category == "INSTALLER_PARITY_VIOLATION" and "agy_matt" in e.message for e in errors),
                f"Expected INSTALLER_PARITY_VIOLATION for missing scripts/agy_matt/__init__.py, got: {errors}",
            )
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", str(root)],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("agy_matt", proc.stdout + proc.stderr)

    def test_cli_05_main_flow_skills_canonical_agy_matt_paths(self) -> None:
        """[CLI-05] All 7 Main Flow skills standardize on canonical agy-matt <subcommand> with zero shell fallback chains."""
        main_flow_skills = (
            "to-spec",
            "to-tickets",
            "implement",
            "implement-spawn",
            "code-review",
            "security-audit",
            "pr",
        )
        expected_subcommands = {
            "to-spec": ["agy-matt spec"],
            "to-tickets": ["agy-matt render", "agy-matt resolve", "agy-matt report", "agy-matt spawn"],
            "implement": ["agy-matt resolve", "agy-matt claim"],
            "implement-spawn": ["agy-matt spawn", "agy-matt reconcile", "agy-matt claim", "agy-matt resolve"],
            "code-review": ["agy-matt report"],
            "security-audit": ["agy-matt resolve", "agy-matt report"],
            "pr": ["agy-matt resolve", "agy-matt spec --reconcile"],
        }
        legacy_chain_re = re.compile(r'\[\s+-f\s+["\']\./scripts/[^"\']+["\']\s+\]\s+&&')
        for skill_name in main_flow_skills:
            skill_path = REPO_ROOT / "skills" / skill_name / "SKILL.md"
            text = skill_path.read_text(encoding="utf-8")
            self.assertIsNone(
                legacy_chain_re.search(text),
                f"{skill_path} must not contain legacy '[ -f \"./scripts/...\" ] &&' fallback chains",
            )
            for cmd in expected_subcommands[skill_name]:
                self.assertIn(cmd, text, f"{skill_path} must use canonical '{cmd}'")

        # implement/SKILL.md references must also have zero legacy fallback chains
        for ref_file in (REPO_ROOT / "skills" / "implement" / "references").glob("*.md"):
            ref_text = ref_file.read_text(encoding="utf-8")
            self.assertIsNone(
                legacy_chain_re.search(ref_text),
                f"{ref_file} must not contain legacy '[ -f \"./scripts/...\" ] &&' fallback chains",
            )

        # implement/SKILL.md line count <= 250
        impl_lines = (REPO_ROOT / "skills" / "implement" / "SKILL.md").read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(impl_lines), 250, f"skills/implement/SKILL.md must be <= 250 lines, got {len(impl_lines)}")

        _, t32_errs = self.validator.validate_track_32_invariants(REPO_ROOT)
        self.assertEqual(t32_errs, [], f"validate_track_32_invariants failed: {t32_errs}")
        _, ex_errs = self.validator.validate_execution_state_invariants(REPO_ROOT)
        self.assertEqual(ex_errs, [], f"validate_execution_state_invariants failed: {ex_errs}")
        _, t12_errs = self.validator.validate_track_12_invariants(REPO_ROOT)
        self.assertEqual(t12_errs, [], f"validate_track_12_invariants failed: {t12_errs}")

    def test_err_cli_02_rejects_legacy_fallback_chains_and_missing_canonical_subcommands(self) -> None:
        """[ERR-CLI-02] Coupled ManifestValidator checks fail on legacy fallback chains or missing canonical agy-matt subcommands."""
        import shutil

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            for d in ("skills", "rules", "scripts", "docs", "schemas", "templates"):
                shutil.copytree(REPO_ROOT / d, root / d)

            # 1. code-review reintroducing [ -f "./scripts/report-phase.sh" ] &&
            cr_path = root / "skills" / "code-review" / "SKILL.md"
            orig_cr = cr_path.read_text(encoding="utf-8")
            cr_path.write_text(
                orig_cr + '\n[ -f "./scripts/report-phase.sh" ] && ./scripts/report-phase.sh code-review PASS || .agents/plugins/agy-matt/scripts/report-phase.sh code-review PASS\n',
                encoding="utf-8",
            )
            _, errs = self.validator.validate_track_32_invariants(root)
            self.assertTrue(any(e.category == "TRACK32_CASCADE_VIOLATION" for e in errs), f"Expected TRACK32_CASCADE_VIOLATION, got {errs}")
            cr_path.write_text(orig_cr, encoding="utf-8")

            # 2. security-audit omitting agy-matt report
            sa_path = root / "skills" / "security-audit" / "SKILL.md"
            orig_sa = sa_path.read_text(encoding="utf-8")
            sa_path.write_text(orig_sa.replace("agy-matt report", "legacy-tool"), encoding="utf-8")
            _, errs_sa = self.validator.validate_execution_state_invariants(root)
            self.assertTrue(any(e.category == "STRICT_PR_AIRGAP_VIOLATION" for e in errs_sa), f"Expected STRICT_PR_AIRGAP_VIOLATION, got {errs_sa}")
            sa_path.write_text(orig_sa, encoding="utf-8")

            # 3. implement reintroducing [ -f "./scripts/resolve-ticket.sh" ] &&
            imp_path = root / "skills" / "implement" / "SKILL.md"
            orig_imp = imp_path.read_text(encoding="utf-8")
            imp_path.write_text(
                orig_imp + '\n[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh 01 abc || .agents/plugins/agy-matt/scripts/resolve-ticket.sh 01 abc\n',
                encoding="utf-8",
            )
            _, errs_imp = self.validator.validate_execution_state_invariants(root)
            self.assertTrue(any(e.category == "STRICT_PR_AIRGAP_VIOLATION" for e in errs_imp), f"Expected STRICT_PR_AIRGAP_VIOLATION, got {errs_imp}")
            imp_path.write_text(orig_imp, encoding="utf-8")

            # 4. to-spec omitting agy-matt spec
            ts_path = root / "skills" / "to-spec" / "SKILL.md"
            orig_ts = ts_path.read_text(encoding="utf-8")
            ts_path.write_text(orig_ts.replace("agy-matt spec", "legacy-spec-check"), encoding="utf-8")
            _, errs_ts = self.validator.validate_track_12_invariants(root)
            self.assertTrue(any(e.category == "TRACK12_TIER3_RULES_VIOLATION" for e in errs_ts), f"Expected TRACK12_TIER3_RULES_VIOLATION, got {errs_ts}")
            ts_path.write_text(orig_ts, encoding="utf-8")

            # 5. pr omitting agy-matt spec --reconcile
            pr_path = root / "skills" / "pr" / "SKILL.md"
            orig_pr = pr_path.read_text(encoding="utf-8")
            pr_path.write_text(orig_pr.replace("agy-matt spec --reconcile", "legacy-reconcile"), encoding="utf-8")
            _, errs_pr = self.validator.validate_track_12_invariants(root)
            self.assertTrue(any(e.category == "TRACK12_ANTI_SCENARIO_LOSS_VIOLATION" for e in errs_pr), f"Expected TRACK12_ANTI_SCENARIO_LOSS_VIOLATION, got {errs_pr}")
            pr_path.write_text(orig_pr, encoding="utf-8")

            # 6. to-tickets reintroducing [ -f "./scripts/resolve-ticket.sh" ] &&
            tt_path = root / "skills" / "to-tickets" / "SKILL.md"
            orig_tt = tt_path.read_text(encoding="utf-8")
            tt_path.write_text(
                orig_tt + '\n[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh 01 abc || true\n',
                encoding="utf-8",
            )
            _, errs_tt = self.validator.validate_upstream_ticket_standards(root)
            self.assertTrue(any(e.category == "UPSTREAM_TICKET_STANDARDS_VIOLATION" for e in errs_tt), f"Expected UPSTREAM_TICKET_STANDARDS_VIOLATION, got {errs_tt}")
            tt_path.write_text(orig_tt, encoding="utf-8")

            # 7. implement/references reintroducing [ -f "./scripts/claim-ticket.sh" ] && and implement-spawn reintroducing [ -f "./scripts/implement-spawn.sh" ] &&
            imp_ref = root / "skills" / "implement" / "references" / "error-handling-and-recovery.md"
            orig_ref = imp_ref.read_text(encoding="utf-8")
            imp_ref.write_text(orig_ref + '\n[ -f "./scripts/claim-ticket.sh" ] && ./scripts/claim-ticket.sh 01 || true\n', encoding="utf-8")
            _, errs_ref = self.validator.validate_execution_state_invariants(root)
            self.assertTrue(any(e.category == "STRICT_PR_AIRGAP_VIOLATION" for e in errs_ref), f"Expected STRICT_PR_AIRGAP_VIOLATION, got {errs_ref}")
            imp_ref.write_text(orig_ref, encoding="utf-8")

            isp_path = root / "skills" / "implement-spawn" / "SKILL.md"
            orig_isp = isp_path.read_text(encoding="utf-8")
            isp_path.write_text(orig_isp + '\n[ -f "./scripts/implement-spawn.sh" ] && ./scripts/implement-spawn.sh --frontier || true\n', encoding="utf-8")
            _, errs_isp = self.validator.validate_execution_state_invariants(root)
            self.assertTrue(any(e.category == "STRICT_PR_AIRGAP_VIOLATION" for e in errs_isp), f"Expected STRICT_PR_AIRGAP_VIOLATION, got {errs_isp}")

    def test_edge_cli_02_canonical_agy_matt_atomic_and_thin_shims_delegate(self) -> None:
        """[EDGE-CLI-02] Canonical agy-matt invocations pass validate_atomic_command_discipline() and thin shims delegate cleanly."""
        import subprocess

        canonical_commands = (
            "agy-matt resolve 01 abcdef1 --feature demo",
            ".agents/plugins/agy-matt/scripts/agy-matt report code-review PASS --feature demo",
            "agy-matt spec --validate .scratch/demo/spec.md --strict",
            "agy-matt spec --reconcile .scratch/demo/spec.md",
            "agy-matt claim 01 --feature demo",
            "agy-matt render --feature demo",
            "agy-matt reconcile --feature demo",
            "agy-matt spawn --feature demo --frontier --auto",
            "agy-matt status --json --feature demo",
        )
        for cmd in canonical_commands:
            ok, reasons = self.validator.validate_atomic_command_discipline(cmd)
            self.assertTrue(ok, f"Canonical command '{cmd}' failed atomic discipline: {reasons}")

        # Legacy thin shims preserve delegation and identical exit codes for --help
        for shim_name in ("report-phase.sh", "resolve-ticket.sh", "claim-ticket.sh", "implement-spawn.sh", "verify-spec.sh"):
            shim_path = REPO_ROOT / "scripts" / shim_name
            self.assertTrue(shim_path.is_file(), f"Missing legacy shim {shim_path}")
            proc = subprocess.run([str(shim_path), "--help"], capture_output=True, text=True, timeout=10.0)
            self.assertEqual(proc.returncode, 0, f"Shim {shim_name} --help failed: {proc.stderr}")


if __name__ == "__main__":
    filtered_args = []
    for arg in sys.argv:
        if arg.startswith("--maxfail"):
            if "-f" not in filtered_args:
                filtered_args.append("-f")
        else:
            filtered_args.append(arg)
    sys.argv = filtered_args
    unittest.main()


