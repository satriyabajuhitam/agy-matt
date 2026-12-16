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
import textwrap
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
    LinkIntegrityValidator,
    ManifestValidator,
    PERMITTED_MANIFEST_KEYS,
    ValidationError,
    parse_frontmatter,
    run_integrity_check,
)


class TestFrontmatterParser(unittest.TestCase):
    def setUp(self) -> None:
        if parse_frontmatter is None:
            self.fail("scripts.internal.verify_integrity module could not be imported (RED phase)")

    def test_parse_valid_frontmatter_simple(self) -> None:
        text = """---
name: my-skill
description: A short description
---
# Main Content
"""
        data = parse_frontmatter(text)
        self.assertEqual(data.get("name"), "my-skill")
        self.assertEqual(data.get("description"), "A short description")

    def test_parse_folded_scalar(self) -> None:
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
        self.assertIn("First line of description.", str(data.get("description", "")))
        self.assertIn("Second line of description.", str(data.get("description", "")))

    def test_parse_list_and_booleans(self) -> None:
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

    def test_missing_frontmatter_raises_error(self) -> None:
        text = "# No frontmatter here"
        with self.assertRaises(FrontmatterParseError):
            parse_frontmatter(text)

    def test_unclosed_frontmatter_raises_error(self) -> None:
        text = "---\nname: unclosed\n"
        with self.assertRaises(FrontmatterParseError):
            parse_frontmatter(text)


class TestFrontmatterValidator(unittest.TestCase):
    def setUp(self) -> None:
        if FrontmatterValidator is None:
            self.fail("FrontmatterValidator could not be imported (RED phase)")
        self.validator = FrontmatterValidator()

    def test_validate_skill_clean(self) -> None:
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

    def test_validate_skill_name_mismatch(self) -> None:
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

    def test_validate_skill_missing_description(self) -> None:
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

    def test_validate_skill_trigger_phrase_enforcement(self) -> None:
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

    def test_validate_core_operational_skill_sections(self) -> None:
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

    def test_skill_edge_prog_disc_01_runbook_sequence_and_milestones(self) -> None:
        """[EDGE-PROG-DISC-01] [TELEM-01] [ERR-TELEM-01] Runbook sequence and Native Progress Telemetry contracts."""
        implement_path = REPO_ROOT / "skills" / "implement" / "SKILL.md"
        rat_path = REPO_ROOT / "skills" / "implement" / "references" / "rationalizations-and-red-flags.md"
        to_spec_path = REPO_ROOT / "skills" / "to-spec" / "SKILL.md"
        code_review_path = REPO_ROOT / "skills" / "code-review" / "SKILL.md"
        ask_matt_path = REPO_ROOT / "skills" / "ask-matt" / "SKILL.md"
        diag_path = REPO_ROOT / "skills" / "diagnosing-bugs" / "SKILL.md"

        for path in (implement_path, rat_path, to_spec_path, code_review_path, ask_matt_path, diag_path):
            self.assertTrue(path.exists(), f"Missing {path}")

        implement_text = implement_path.read_text(encoding="utf-8")
        rat_text = rat_path.read_text(encoding="utf-8")
        to_spec_text = to_spec_path.read_text(encoding="utf-8")
        code_review_text = code_review_path.read_text(encoding="utf-8")
        ask_matt_text = ask_matt_path.read_text(encoding="utf-8")
        diag_text = diag_path.read_text(encoding="utf-8")

        # Line & byte ceiling checks
        self.assertLessEqual(len(implement_text.splitlines()), 250)
        self.assertLessEqual(len(diag_text.splitlines()), 250)
        for skill_name, skill_text in (
            ("implement/SKILL.md", implement_text),
            ("to-spec/SKILL.md", to_spec_text),
            ("code-review/SKILL.md", code_review_text),
            ("ask-matt/SKILL.md", ask_matt_text),
        ):
            self.assertLessEqual(
                len(skill_text.encode("utf-8")),
                24000,
                f"{skill_name} exceeds 24,000 UTF-8 bytes",
            )

        # implement/SKILL.md sequential steps (clean ADR 0063 headings)
        self.assertIn("### Step 1: Ticket Ingestion, Concurrency Guard & Pre-Flight", implement_text)
        self.assertIn("### Step 2: Builder Subagent Dispatch", implement_text)
        self.assertIn("### Step 3: Adaptive Review Gate", implement_text)
        self.assertIn("### Step 4: Double-Verification Gate", implement_text)
        self.assertIn("### Step 5: Resolution, Completion Artifact & Single-Ticket Termination", implement_text)
        self.assertIn("**Same-Turn Verification Continuation ([CONT-01])**", implement_text)

        # implement/SKILL.md escape hatch
        self.assertIn("--direct", implement_text)

        # Native Progress Telemetry (ADR 0063) enforcement
        for orchestrator_name, orchestrator_text in (
            ("skills/implement/SKILL.md", implement_text),
            ("skills/to-spec/SKILL.md", to_spec_text),
            ("skills/code-review/SKILL.md", code_review_text),
        ):
            self.assertIn("update_steps", orchestrator_text, f"{orchestrator_name} must mandate update_steps")
            self.assertIn("update_focus", orchestrator_text, f"{orchestrator_name} must mandate update_focus")

        self.assertIn("Native Progress Telemetry", ask_matt_text)
        self.assertIn("Native Progress Telemetry", rat_text)

        # Strict absence of legacy Single-Notification Stream strings
        for legacy_name, legacy_text in (
            ("skills/implement/SKILL.md", implement_text),
            ("skills/implement/references/rationalizations-and-red-flags.md", rat_text),
            ("skills/code-review/SKILL.md", code_review_text),
            ("skills/ask-matt/SKILL.md", ask_matt_text),
        ):
            self.assertNotIn(
                "Single-Notification Stream",
                legacy_text,
                f"Prohibited legacy Single-Notification Stream found in {legacy_name}",
            )

        # Strict absence of retired manual progress blockquotes
        retired_blockquotes = (
            "> 🚀 **Stage 1 (Builder)**:",
            "> 🔍 **Stage 2 (Improvement)**:",
            "> 🛡️ **Stage 3 (Verification Gate)**:",
            "> 📝 **Stage 1 (Spec Drafter)**:",
            "> 🔍 **Stage 2 (Adversarial Auditor)**:",
            "> 🔍 **Code Review**:",
        )
        for orchestrator_name, orchestrator_text in (
            ("skills/implement/SKILL.md", implement_text),
            ("skills/to-spec/SKILL.md", to_spec_text),
            ("skills/code-review/SKILL.md", code_review_text),
        ):
            for blockquote in retired_blockquotes:
                self.assertNotIn(
                    blockquote,
                    orchestrator_text,
                    f"Retired manual progress blockquote {blockquote!r} found in {orchestrator_name}",
                )

        # diagnosing-bugs/SKILL.md 3-stage ephemeral swarm sequential steps
        self.assertIn("### Step 1: Transition to Pipeline Coordinator Persona", diag_text)
        self.assertIn("### Step 2: Stage 1 — Ephemeral Isolator Worker Dispatch", diag_text)
        self.assertIn("### Step 3: Stage 2 — Adversarial Hypothesis & Falsification Worker Dispatch", diag_text)
        self.assertIn("### Step 4: Stage 3 — Opt-in Regression & Fix Worker Dispatch", diag_text)
        self.assertIn("### Step 5: Double-Verification Gate & Bounded Summary", diag_text)

        # diagnosing-bugs/SKILL.md execution scopes
        self.assertIn("--diagnose-only", diag_text)
        self.assertIn("--direct", diag_text)

    def test_skill_err_prog_disc_02_line_count_ceiling_exceeded(self) -> None:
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

    def test_skill_err_prog_disc_02_frontmatter_validation_failure(self) -> None:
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


    def test_validate_agent_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            agent_dir = Path(tmpdir) / "agents"
            agent_dir.mkdir(parents=True)
            agent_file = agent_dir / "sample-agent.md"
            agent_file.write_text(
                "---\nname: sample-agent\ndescription: Valid agent\nmodel: inherit\ntools:\n  - read_file\n---\n# Prompt\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_agent(agent_file)
            self.assertEqual(errors, [])

    def test_validate_agent_name_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            agent_dir = Path(tmpdir) / "agents"
            agent_dir.mkdir(parents=True)
            agent_file = agent_dir / "sample-agent.md"
            agent_file.write_text(
                "---\nname: wrong-agent-name\ndescription: Valid agent\nmodel: inherit\ntools:\n  - read_file\n---\n# Prompt\n",
                encoding="utf-8",
            )
            errors = self.validator.validate_agent(agent_file)
            self.assertTrue(any("Strict Naming Invariant" in err.message for err in errors))

    def test_validate_agent_missing_tools(self) -> None:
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
                # Ticket 05 trims agents/security-auditor.md below 24,000 bytes; Ticket 01 keeps agents/ untouched
                errors = [e for e in self.validator.validate_agent(agent_file) if e.category != "AGENT_BODY_SIZE_EXCEEDED"]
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
                        f"---\nname: {stem}\ndescription: Test agent\n{model_line}tools:\n  - read_file\n---\n# Prompt\n",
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

    def test_skills_harmonized_slicing_content(self) -> None:
        to_tickets = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"

        if to_tickets.exists():
            content = to_tickets.read_text(encoding="utf-8")
            self.assertIn("Foundation-First Slicing", content)
            self.assertIn("Ticket 01", content)
            self.assertNotIn("Never cut horizontally", content)


class TestManifestValidator(unittest.TestCase):
    def setUp(self) -> None:
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def test_validate_manifest_clean(self) -> None:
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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "displayName": "Test Suite",\n'
                '  "description": "Test description",\n'
                '  "version": "1.0.0",\n'
                '  "logo": "./icon.png",\n'
                '  "suggestedPrompts": ["Help me (/ask-matt)"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertEqual(errors, [])

    def test_validate_manifest_unrecognized_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "unknownCustomKey": "unexpected",\n'
                '  "extraProp": 123\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "ILLEGAL_MANIFEST_FIELD" and "unknownCustomKey" in err.message for err in errors))
            self.assertTrue(any(err.category == "ILLEGAL_MANIFEST_FIELD" and "extraProp" in err.message for err in errors))

    def test_validate_manifest_name_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "wrong-name"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MANIFEST_NAME_MISMATCH" for err in errors))

    def test_validate_manifest_orphaned_suggested_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "suggestedPrompts": ["Route me (/missing-skill)"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "ORPHANED_SUGGESTED_PROMPT" and "missing-skill" in err.message for err in errors))

    def test_validate_manifest_malformed_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text('{ invalid json', encoding="utf-8")
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MANIFEST_MALFORMED" for err in errors))

    def test_validate_manifest_missing_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text('{"description": "no name"}', encoding="utf-8")
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MISSING_FIELD" and "name" in err.message for err in errors))

    def test_validate_manifest_rejects_retired_skills_and_agents_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            (tmppath / "icon.png").write_bytes(_create_test_png(256, 256, 8, 6))
            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png",\n'
                '  "skills": ["./skills/ask-matt"],\n'
                '  "agents": ["./agents/spec-implementer.md"]\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "ILLEGAL_MANIFEST_FIELD" and "skills" in err.message for err in errors))
            self.assertTrue(any(err.category == "ILLEGAL_MANIFEST_FIELD" and "agents" in err.message for err in errors))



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
    [MANIFEST-03] [ERR-MANIFEST-03] [ERR-MANIFEST-02]
    Comprehensive tests for official v1 plugin.json schema & binary PNG IHDR validation.
    """

    def setUp(self) -> None:
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def test_dual_manifest_permitted_keys_and_valid_clean(self) -> None:
        """[MANIFEST-03] Valid v1 manifest declaring $schema and logo conforms with zero errors; retired keys are excluded."""
        self.assertIn("logo", PERMITTED_MANIFEST_KEYS)
        self.assertIn("$schema", PERMITTED_MANIFEST_KEYS)
        for retired in ("icon", "hooks", "agents", "skills"):
            self.assertNotIn(retired, PERMITTED_MANIFEST_KEYS)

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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "displayName": "V1 Manifest Test",\n'
                '  "description": "Valid v1 manifest",\n'
                '  "version": "0.1.0",\n'
                '  "logo": "./icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertEqual(errors, [])

    def test_dual_manifest_omitted_optional_v1_fields_and_missing_name(self) -> None:
        """[STRUCT-GATE-01] Valid v1 metadata fields pass with $schema + logo; omitting name triggers MISSING_FIELD."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()
            (tmppath / "icon.png").write_bytes(_create_test_png(256, 256, 8, 6))

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "author": "satriyabajuhitam",\n'
                '  "repository": "https://github.com/satriyabajuhitam/agy-matt",\n'
                '  "license": "MIT",\n'
                '  "keywords": ["tdd"],\n'
                '  "logo": "./icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertEqual(errors, [], f"Expected v1 manifest keys without icon/hooks to pass, got: {errors}")

            manifest_file.write_text('{"$schema": "https://antigravity.google/schemas/v1/plugin.json", "logo": "./icon.png", "description": "missing name"}', encoding="utf-8")
            missing_errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MISSING_FIELD" and "name" in err.message for err in missing_errors))

    def test_dual_manifest_non_string_types(self) -> None:
        """[ERR-MANIFEST-03] Non-string types for logo or $schema raise MALFORMED_FIELD."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "$schema": 123,\n'
                '  "name": "agy-matt",\n'
                '  "logo": 12345\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "MALFORMED_FIELD" and "logo" in err.message for err in errors))
            self.assertTrue(any(err.category == "MALFORMED_FIELD" and "$schema" in err.message for err in errors))

    def test_dual_manifest_path_traversal_and_absolute(self) -> None:
        """[ERR-MANIFEST-03] Absolute paths or parent traversal '..' in logo raise PATH_CONFINEMENT_VIOLATION."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            manifest_file = tmppath / "plugin.json"
            for bad_logo in ("../secret/logo.png", "/etc/shadow/icon.png", "./nested/../../icon.png"):
                manifest_file.write_text(
                    json.dumps({
                        "$schema": "https://antigravity.google/schemas/v1/plugin.json",
                        "name": "agy-matt",
                        "logo": bad_logo,
                    }),
                    encoding="utf-8",
                )
                errors = self.validator.validate_manifest(manifest_file, skills_dir)
                self.assertTrue(any(err.category == "PATH_CONFINEMENT_VIOLATION" and "logo" in err.message for err in errors))

    def test_dual_manifest_missing_target_file(self) -> None:
        """[ERR-MANIFEST-03] Non-existent logo target raises FILE_NOT_FOUND error."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./missing.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "FILE_NOT_FOUND" and "missing.png" in err.message for err in errors))

    def test_dual_manifest_truncated_png_header(self) -> None:
        """[ERR-MANIFEST-03] PNG payload < 26 bytes raises INVALID_ICON_FORMAT without struct.error or IndexError."""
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
                    '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                    '  "name": "agy-matt",\n'
                    f'  "logo": "./icon_{truncated_len}.png"\n'
                    '}\n',
                    encoding="utf-8",
                )
                errors = self.validator.validate_manifest(manifest_file, skills_dir)
                self.assertTrue(any(err.category == "INVALID_ICON_FORMAT" for err in errors))

    def test_dual_manifest_non_png_signature(self) -> None:
        """[ERR-MANIFEST-03] Non-PNG signature bytes raise INVALID_ICON_FORMAT."""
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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_FORMAT" for err in errors))

    def test_dual_manifest_non_ihdr_first_chunk(self) -> None:
        """[ERR-MANIFEST-03] First chunk other than IHDR raises INVALID_ICON_FORMAT."""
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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_FORMAT" and "IHDR" in err.message for err in errors))

    def test_dual_manifest_invalid_dimensions(self) -> None:
        """[ERR-MANIFEST-03] Icon dimensions other than 256x256 raise INVALID_ICON_GEOMETRY."""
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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_GEOMETRY" and "128x256" in err.message for err in errors))

    def test_dual_manifest_invalid_bit_depth_and_color_type(self) -> None:
        """[ERR-MANIFEST-03] Bit depth other than 8 or color type other than 6 raise dedicated errors."""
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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_BIT_DEPTH" for err in errors))
            self.assertTrue(any(err.category == "INVALID_ICON_COLOR_TYPE" for err in errors))

    def test_dual_manifest_file_size_exceeded(self) -> None:
        """[ERR-MANIFEST-03] PNG size >= 15360 bytes (15 KB) raises INVALID_ICON_SIZE."""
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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_SIZE" for err in errors))

    def test_dual_manifest_hooks_malformed_json_or_non_object(self) -> None:
        """[ERR-MANIFEST-03] Malformed JSON or non-object root in hooks.json raises HOOKS_MALFORMED."""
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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED" for err in errors))

            hooks_file.write_text('{"invalid_json": }', encoding="utf-8")
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED" for err in errors))

    def test_dual_manifest_hooks_invalid_utf8_encoding(self) -> None:
        """[ERR-MANIFEST-03] Non-UTF8 binary bytes in hooks.json returns HOOKS_MALFORMED without unhandled exception."""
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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED" for err in errors))

    def test_dual_manifest_symlink_escape_outside_root(self) -> None:
        """[ERR-MANIFEST-03] Symlink targets escaping plugin root raise PATH_CONFINEMENT_VIOLATION."""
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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "PATH_CONFINEMENT_VIOLATION" for err in errors))

    def test_dual_manifest_windows_drive_absolute_path(self) -> None:
        """[ERR-MANIFEST-03] Windows drive absolute path patterns raise PATH_CONFINEMENT_VIOLATION."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()
            (tmppath / "hooks.json").write_text("{}", encoding="utf-8")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "C:/icon.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "PATH_CONFINEMENT_VIOLATION" and "logo" in err.message for err in errors))

    def test_dual_manifest_logo_target_png_validation(self) -> None:
        """[ERR-MANIFEST-03] Invalid PNG format in logo target is validated and reported."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            skills_dir = tmppath / "skills"
            skills_dir.mkdir()
            (tmppath / "hooks.json").write_text("{}", encoding="utf-8")

            (tmppath / "logo.png").write_bytes(b"not a valid png file")

            manifest_file = tmppath / "plugin.json"
            manifest_file.write_text(
                '{\n'
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./logo.png"\n'
                '}\n',
                encoding="utf-8",
            )
            errors = self.validator.validate_manifest(manifest_file, skills_dir)
            self.assertTrue(any(err.category == "INVALID_ICON_FORMAT" for err in errors))

    def test_err_manifest_02_manifest_and_assets_io_error_handling(self) -> None:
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
                '  "$schema": "https://antigravity.google/schemas/v1/plugin.json",\n'
                '  "name": "agy-matt",\n'
                '  "logo": "./icon.png"\n'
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
    def setUp(self) -> None:
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def test_validate_hooks_clean(self) -> None:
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

    def test_validate_hooks_empty_command(self) -> None:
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

    def test_validate_hooks_missing_command(self) -> None:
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

    def test_validate_hooks_malformed_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            hooks_file = Path(tmpdir) / "hooks.json"
            hooks_file.write_text('{ bad json', encoding="utf-8")
            errors = self.validator.validate_hooks(hooks_file)
            self.assertTrue(any(err.category == "HOOKS_MALFORMED" for err in errors))

    def test_validate_hooks_with_timeout_and_valid_script(self) -> None:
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

    def test_validate_hooks_missing_local_script(self) -> None:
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

    def test_validate_hooks_invalid_timeout(self) -> None:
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

    def test_validate_hooks_invalid_type(self) -> None:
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

    def test_validate_hooks_grouped_post_tool_use(self) -> None:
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

    def test_validate_hooks_grouped_invalid_matcher(self) -> None:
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

    def test_validate_hooks_grouped_missing_hooks(self) -> None:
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

    def test_validate_gate_config_clean(self) -> None:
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

    def test_validate_gate_config_invalid_types(self) -> None:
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
    def setUp(self) -> None:
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def test_validate_templates_live_repo(self) -> None:
        templates_dir = REPO_ROOT / "templates"
        self.assertTrue(templates_dir.exists(), "templates/ directory does not exist")
        count, errors = self.validator.validate_templates(templates_dir)
        self.assertEqual(errors, [], f"Expected 0 errors in templates, got: {errors}")
        self.assertGreaterEqual(count, 3)

    def test_validate_templates_malformed_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            bad_json = tmppath / "bad.json"
            bad_json.write_text("{ malformed", encoding="utf-8")
            count, errors = self.validator.validate_templates(tmppath)
            self.assertEqual(count, 1)
            self.assertTrue(any(err.category == "TEMPLATE_MALFORMED_JSON" for err in errors))

    def test_validate_templates_non_dict_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            arr_json = tmppath / "array.json"
            arr_json.write_text("[1, 2, 3]", encoding="utf-8")
            count, errors = self.validator.validate_templates(tmppath)
            self.assertEqual(count, 1)
            self.assertTrue(any(err.category == "TEMPLATE_MALFORMED_JSON" for err in errors))

    def test_validate_template_assets_live_repo(self) -> None:
        templates_dir = REPO_ROOT / "templates"
        self.assertTrue(templates_dir.exists())
        errors = self.validator.validate_template_assets(templates_dir)
        self.assertEqual(errors, [], f"Expected 0 errors in live template assets, got: {errors}")

    def test_validate_template_assets_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            # Create 2 of 3 required assets, leaving out report-tokens.css
            (tmppath / "report-template.html").write_text("<html></html>", encoding="utf-8")
            (tmppath / "prototype-switcher.html").write_text("<aside></aside>", encoding="utf-8")
            errors = self.validator.validate_template_assets(tmppath)
            self.assertTrue(any(err.category == "TEMPLATE_NOT_FOUND" and "report-tokens.css" in err.message for err in errors))

    def test_validate_template_assets_empty_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "report-template.html").write_text("   \n  \n", encoding="utf-8")
            (tmppath / "report-tokens.css").write_text(":root {}", encoding="utf-8")
            (tmppath / "prototype-switcher.html").write_text("<aside></aside>", encoding="utf-8")
            errors = self.validator.validate_template_assets(tmppath)
            self.assertTrue(any(err.category == "TEMPLATE_EMPTY" and "report-template.html" in err.message for err in errors))

    def test_validate_templates_check_core_assets_does_not_duplicate_empty_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "report-template.html").write_text("   \n", encoding="utf-8")
            (tmppath / "report-tokens.css").write_text(":root {}", encoding="utf-8")
            (tmppath / "prototype-switcher.html").write_text("<aside></aside>", encoding="utf-8")
            count, errors = self.validator.validate_templates(tmppath, check_core_assets=True)
            empty_errors = [err for err in errors if err.category == "TEMPLATE_EMPTY" and "report-template.html" in err.message]
            self.assertEqual(len(empty_errors), 1, "TEMPLATE_EMPTY must be reported exactly once without duplicate diagnostic reporting")

    def test_validate_templates_scans_html_and_css(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "valid.json").write_text('{"key": "val"}', encoding="utf-8")
            (tmppath / "demo.html").write_text("<html><body>Hello</body></html>", encoding="utf-8")
            (tmppath / "style.css").write_text("body { color: red; }", encoding="utf-8")
            count, errors = self.validator.validate_templates(tmppath)
            self.assertEqual(count, 3)
            self.assertEqual(errors, [])

    def test_validate_templates_scans_clean_typescript(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            (tmppath / "transformer.ts").write_text(
                "export function transform<T>(val: T): T {\n  return val;\n}\n",
                encoding="utf-8",
            )
            count, errors = self.validator.validate_templates(tmppath)
            self.assertEqual(count, 1)
            self.assertEqual(errors, [])

    def test_validate_templates_detects_banned_typescript_patterns(self) -> None:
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

    def test_template_duplicate_asset_detection(self) -> None:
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

    def test_template_deprecated_root_path_detection(self) -> None:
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

    def test_template_relocation_idempotent(self) -> None:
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

    def test_template_skill_self_containment_live_repo(self) -> None:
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

    def test_templates_parity_discovery_edge_self_cont_01(self) -> None:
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
        self.assertGreaterEqual(live_count, 34, f"Expected discovery of at least 34 templates across root and skills, got: {live_count}")

    def test_templates_stale_path_and_syntax_rejection_err_self_cont_01(self) -> None:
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

    def test_ts_templates_type_safety_and_execution_edge_self_cont_02(self) -> None:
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

    def test_ts_templates_syntax_validation_and_malformed_rejection(self) -> None:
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

    def test_ts_templates_execution_contract_parity(self) -> None:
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
    def setUp(self) -> None:
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def test_validate_scripts_live_repo(self) -> None:
        scripts_dir = REPO_ROOT / "scripts"
        self.assertTrue(scripts_dir.exists())
        scanned, errors = self.validator.validate_scripts(scripts_dir)
        self.assertGreaterEqual(scanned, 5)
        self.assertEqual(errors, [], f"Expected 0 errors in scripts, got: {errors}")

    def test_validate_scripts_non_executable_sh(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            bad_sh = tmppath / "test.sh"
            bad_sh.write_text("#!/usr/bin/env bash\necho hi\n", encoding="utf-8")
            bad_sh.chmod(0o644)
            scanned, errors = self.validator.validate_scripts(tmppath)
            self.assertEqual(scanned, 1)
            self.assertTrue(any(err.category == "SCRIPT_NOT_EXECUTABLE" for err in errors))

    def test_validate_scripts_missing_shebang(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            bad_sh = tmppath / "test.sh"
            bad_sh.write_text("echo 'no shebang'\n", encoding="utf-8")
            bad_sh.chmod(0o755)
            scanned, errors = self.validator.validate_scripts(tmppath)
            self.assertEqual(scanned, 1)
            self.assertTrue(any(err.category == "SCRIPT_MISSING_SHEBANG" for err in errors))

    def test_validate_serve_report_invalid_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            strict_sh = tmppath / "setup-worktree-env.sh"
            strict_sh.write_text("#!/usr/bin/env bash\nexec python3 ...\n", encoding="utf-8")
            strict_sh.chmod(0o644)
            scanned, errors = self.validator.validate_scripts(tmppath)
            self.assertTrue(any(err.category == "SCRIPT_INVALID_PERMISSIONS" for err in errors))

    def test_validate_serve_report_invalid_shebang(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            strict_sh = tmppath / "setup-worktree-env.sh"
            strict_sh.write_text("#!/bin/sh\nexec python3 ...\n", encoding="utf-8")
            strict_sh.chmod(0o755)
            scanned, errors = self.validator.validate_scripts(tmppath)
            self.assertTrue(any(err.category == "SCRIPT_INVALID_SHEBANG" for err in errors))

    def test_validate_hook_scripts_absent_when_pruned(self) -> None:
        """[EDGE-HOOK-BOUND-02] validate_hook_scripts returns 0 cleanly when hooks/ is pruned."""
        hooks_dir = REPO_ROOT / "hooks"
        self.assertFalse(hooks_dir.exists(), "hooks/ directory must be removed after research-cache.sh excision")
        scanned, errors = self.validator.validate_hook_scripts(hooks_dir)
        self.assertEqual(scanned, 0)
        self.assertEqual(errors, [])

    def test_validate_hook_scripts_invalid_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            hook_sh = tmppath / "test-hook.sh"
            hook_sh.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            hook_sh.chmod(0o644)
            scanned, errors = self.validator.validate_hook_scripts(tmppath)
            self.assertTrue(any(err.category == "SCRIPT_INVALID_PERMISSIONS" for err in errors))

    def test_validate_hook_scripts_invalid_shebang(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            hook_sh = tmppath / "test-hook.sh"
            hook_sh.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            hook_sh.chmod(0o755)
            scanned, errors = self.validator.validate_hook_scripts(tmppath)
            self.assertTrue(any(err.category == "SCRIPT_INVALID_SHEBANG" for err in errors))

    def test_validate_hook_scripts_syntax_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            hook_sh = tmppath / "test-hook.sh"
            hook_sh.write_text("#!/usr/bin/env bash\nif [ 1 == 1 ; then\n  echo bad\n", encoding="utf-8")
            hook_sh.chmod(0o755)
            scanned, errors = self.validator.validate_hook_scripts(tmppath)
            self.assertTrue(any(err.category == "SCRIPT_SYNTAX_ERROR" for err in errors))

    def test_validate_hook_scripts_unbounded_curl(self) -> None:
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

    def test_validate_hook_scripts_bounded_curl(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            hook_sh = tmppath / "bounded.sh"
            hook_sh.write_text("#!/usr/bin/env bash\ncurl -s --connect-timeout 3 --max-time 10 https://example.com\n", encoding="utf-8")
            hook_sh.chmod(0o755)
            scanned, errors = self.validator.validate_hook_scripts(tmppath)
            self.assertEqual(scanned, 1)
            network_errors = [e for e in errors if e.category == "SCRIPT_UNBOUNDED_NETWORK_CALL"]
            self.assertEqual(len(network_errors), 0)

    def test_validate_shell_network_safety_false_positive_guard(self) -> None:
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
    def test_script_exists_and_is_executable(self) -> None:
        cli_path = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        self.assertTrue(cli_path.exists(), "verify-plugin-integrity.sh does not exist")
        self.assertTrue(os.access(cli_path, os.X_OK), "verify-plugin-integrity.sh is not executable")

    def test_cli_runs_on_clean_fixture_workspace(self) -> None:
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "icon.png").write_bytes(_create_test_png(256, 256, 8, 6))
            (root / "hooks.json").write_text('{"matt-quality-gate": {"enabled": true, "Stop": [{"type": "command", "command": "true", "timeout": 60}]}}', encoding="utf-8")
            (root / "plugin.json").write_text(
                '{"$schema": "https://antigravity.google/schemas/v1/plugin.json", "name": "agy-matt", "logo": "./icon.png"}',
                encoding="utf-8",
            )
            skill_dir = root / "skills" / "demo-skill"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("---\nname: demo-skill\ndescription: Demo skill. Use when testing.\n---\n# Demo\n", encoding="utf-8")
            agent_dir = root / "agents"
            agent_dir.mkdir(parents=True)
            (agent_dir / "demo-agent.md").write_text("---\nname: demo-agent\ndescription: Demo\nmodel: inherit\ntools:\n  - read_file\n---\n# Agent\n", encoding="utf-8")
            rules_dir = root / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "AGENTS.md").write_text("# Rules\nUniversal invariants.\n", encoding="utf-8")
            (rules_dir / "python-standards.md").write_text("---\ntrigger: glob\nglobs: \"**/*.py\"\ndescription: Python rules\n---\n# Python\n", encoding="utf-8")
            proc = subprocess.run([sys.executable, str(verify_py), "--root", str(root), "--no-color"], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("1 skills", proc.stdout)
            self.assertIn("1 agents", proc.stdout)
            self.assertIn("CLEAN", proc.stdout)

    def test_cli_fails_on_broken_workspace(self) -> None:
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_skills_dir = Path(tmpdir) / "skills" / "broken-slug"
            bad_skills_dir.mkdir(parents=True)
            bad_skill_file = bad_skills_dir / "SKILL.md"
            bad_skill_file.write_text(
                "---\nname: mismatched-name\ndescription: Bad skill\n---\n# Body\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("Strict Naming Invariant violation", proc.stdout)

    def test_cli_fails_on_malformed_yaml(self) -> None:
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_skills_dir = Path(tmpdir) / "skills" / "bad-yaml"
            bad_skills_dir.mkdir(parents=True)
            bad_skill_file = bad_skills_dir / "SKILL.md"
            bad_skill_file.write_text(
                "No frontmatter delimiters here\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("FRONTMATTER_MALFORMED", proc.stdout)

    def test_cli_fails_on_illegal_manifest_key(self) -> None:
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            manifest = tmppath / "plugin.json"
            manifest.write_text('{"name": "agy-matt", "invalidKey": 123}', encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("ILLEGAL_MANIFEST_FIELD", proc.stdout)

    def test_cli_fails_on_primary_skill_line_ceiling_overflow(self) -> None:
        """[ERR-PROG-DISC-02] verify_integrity.py exits 1 when a primary skill exceeds 250 lines."""
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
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
                [sys.executable, str(verify_py), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("SKILL_LINE_COUNT_EXCEEDED", proc.stdout)

    def test_cli_fails_on_skill_missing_name_or_description(self) -> None:
        """[ERR-PROG-DISC-02] verify_integrity.py exits 1 when skill frontmatter is missing required attributes."""
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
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
                [sys.executable, str(verify_py), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("SKILL_FRONTMATTER_INVALID", proc.stdout)

    def test_cli_fails_on_orphaned_suggested_prompt(self) -> None:
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            manifest = tmppath / "plugin.json"
            manifest.write_text('{"name": "agy-matt", "suggestedPrompts": ["Ask (/non-existent)"]}', encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("ORPHANED_SUGGESTED_PROMPT", proc.stdout)

    def test_cli_fails_on_malformed_hooks(self) -> None:
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            manifest = tmppath / "plugin.json"
            manifest.write_text('{"name": "agy-matt"}', encoding="utf-8")
            hooks = tmppath / "hooks.json"
            hooks.write_text('{"bundle": {"Stop": [{"command": ""}]}}', encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("HOOKS_MALFORMED_COMMAND", proc.stdout)

    def test_cli_fails_on_broken_internal_link(self) -> None:
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            manifest = tmppath / "plugin.json"
            manifest.write_text('{"name": "agy-matt"}', encoding="utf-8")
            doc = tmppath / "README.md"
            doc.write_text("# Doc\n\nSee [Missing Doc](./missing-file.md)\n", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("BROKEN_INTERNAL_LINK", proc.stdout)


class TestLinkIntegrityValidator(unittest.TestCase):
    def setUp(self) -> None:
        if LinkIntegrityValidator is None:
            self.fail("LinkIntegrityValidator could not be imported (RED phase)")
        self.validator = LinkIntegrityValidator()

    def test_validate_links_clean(self) -> None:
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

    def test_validate_links_broken_relative_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            doc = tmppath / "README.md"
            doc.write_text("# Welcome\n\nLink to [Nowhere](./nonexistent.md)\n", encoding="utf-8")
            scanned_files, link_count, errors = self.validator.validate_all(tmppath)
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0].category, "BROKEN_INTERNAL_LINK")
            self.assertEqual(errors[0].line, 3)
            self.assertIn("nonexistent.md", errors[0].message)

    def test_validate_links_broken_heading_anchor(self) -> None:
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

    def test_validate_links_broken_line_anchor(self) -> None:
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

    def test_validate_links_workspace_uri(self) -> None:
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

    def test_links_prog_disc_01_skill_line_ceiling_and_references(self) -> None:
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

    def test_links_err_prog_disc_01_broken_reference_link_rejection(self) -> None:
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
            verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", tmpdir, "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FAILED", proc.stdout)
            self.assertIn("BROKEN_INTERNAL_LINK", proc.stdout)

    def test_link_anchors_edge_prog_disc_02_bidirectional_navigation_and_collision_avoidance(self) -> None:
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

    def test_link_anchors_missing_backlink_rejection(self) -> None:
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

    def test_link_anchors_heading_collision_rejection(self) -> None:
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

    def test_link_anchors_intra_reference_collision_rejection(self) -> None:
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


class TestInstallerAssetParityGate(unittest.TestCase):
    """
    [PARITY-02] [PARITY-05] [ERR-PARITY-01] [ERR-PARITY-05]
    Verifies mechanical 9-asset installer parity, bytecode purging, dynamic counts,
    and executable permission enforcement across all four distribution channels + updater.py.
    """

    def setUp(self) -> None:
        if ManifestValidator is None:
            self.fail("ManifestValidator could not be imported (RED phase)")
        self.validator = ManifestValidator()

    def _create_mock_distribution_env(self, base_path: Path) -> tuple[Path, Path, Path, Path]:
        """Helper to create minimal valid 9-asset distribution scripts in a temp directory."""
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
            '  "templates"\n'
            ")\n"
            'find "${TARGET_DIR}" -type d -name "__pycache__" -exec rm -rf {} +\n'
            'find "${TARGET_DIR}" -type f -name "*.pyc" -delete\n'
            'chmod -R +x "${TARGET_DIR}/scripts"\n'
        )

        for p in (install_sh, scripts_install, scripts_enable, scripts_package):
            p.write_text(valid_content, encoding="utf-8")

        agy_matt_cli = scripts_dir / "agy-matt"
        agy_matt_cli.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
        agy_matt_cli.chmod(0o755)
        agy_matt_pkg = scripts_dir / "agy_matt"
        agy_matt_pkg.mkdir(parents=True, exist_ok=True)
        (agy_matt_pkg / "__init__.py").write_text("", encoding="utf-8")
        (agy_matt_pkg / "updater.py").write_text(
            "CANONICAL_RUNTIME_ASSETS = (\n"
            '    "plugin.json", "hooks.json", "icon.png", "README.md",\n'
            '    "skills", "agents", "rules", "scripts", "templates",\n'
            ")\n",
            encoding="utf-8",
        )
        (agy_matt_pkg / "cli.py").write_text('subparsers.add_parser("update")\n', encoding="utf-8")

        uninstall_sh = base_path / "uninstall.sh"
        uninstall_sh.write_text('#!/usr/bin/env bash\nSCOPE="project"\n', encoding="utf-8")
        uninstall_sh.chmod(0o755)

        return install_sh, scripts_install, scripts_enable, scripts_package

    def test_installer_parity_live_repo(self) -> None:
        """[PARITY-02] [PARITY-05] Live repo distribution scripts conform to 9-asset bundle with zero errors."""
        scanned, errors = self.validator.validate_installer_asset_parity(REPO_ROOT)
        self.assertEqual(scanned, 4)
        self.assertEqual(errors, [], f"Expected 0 errors on live repo, got: {[e.format() for e in errors]}")

    def test_installer_parity_mock_clean(self) -> None:
        """[PARITY-02] Mocked clean distribution environment passes with 4 channels scanned."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            scanned, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(scanned, 4)
            self.assertEqual(errors, [])

    def test_installer_parity_missing_required_asset(self) -> None:
        """[ERR-PARITY-01] Omission of required asset (e.g. templates) emits actionable ValidationError."""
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
                ")\n"
                'find "${TARGET_DIR}" -type d -name "__pycache__" -exec rm -rf {} +\n'
                'find "${TARGET_DIR}" -type f -name "*.pyc" -delete\n'
                'chmod -R +x "${TARGET_DIR}/scripts"\n'
            )
            drifted_script.write_text(bad_content, encoding="utf-8")

            scanned, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(scanned, 4)
            self.assertEqual(len(errors), 1)
            err = errors[0]
            self.assertEqual(err.file_path, drifted_script)
            self.assertEqual(err.category, "INSTALLER_PARITY_VIOLATION")
            self.assertIn("templates", err.message)
            self.assertIn("scripts/install.sh", err.message)

    def test_installer_parity_extraneous_authoring_asset(self) -> None:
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
                '  "templates"\n'
                '  "tests"\n'
                '  "docs"\n'
                ")\n"
                'find "${TARGET_DIR}" -type d -name "__pycache__" -exec rm -rf {} +\n'
                'find "${TARGET_DIR}" -type f -name "*.pyc" -delete\n'
                'chmod -R +x "${TARGET_DIR}/scripts"\n'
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

    def test_installer_parity_missing_bytecode_purging(self) -> None:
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
                '  "templates"\n'
                ")\n"
                'chmod -R +x "${TARGET_DIR}/scripts"\n'
            )
            drifted_script.write_text(bad_content, encoding="utf-8")

            scanned, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(scanned, 4)
            self.assertTrue(any(e.file_path == drifted_script and "__pycache__" in e.message for e in errors))

    def test_installer_parity_missing_executable_permissions(self) -> None:
        """[PARITY-02] Missing +x permission enforcement on scripts emits ValidationError."""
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
                '  "templates"\n'
                ")\n"
                'find "${TARGET_DIR}" -type d -name "__pycache__" -exec rm -rf {} +\n'
                'find "${TARGET_DIR}" -type f -name "*.pyc" -delete\n'
            )
            drifted_script.write_text(bad_content, encoding="utf-8")

            scanned, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(scanned, 4)
            self.assertTrue(any(e.file_path == drifted_script and "scripts" in e.message for e in errors))

    def test_err_parity_05_rejects_legacy_hooks_schemas_and_hardcoded_counts(self) -> None:
        """[ERR-PARITY-05] Rejects legacy hooks/schemas drift in installers or updater.py and hardcoded 25 skills / 7 rules banners."""
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"

        # 1. Installer retaining legacy hooks and schemas
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            install_sh, _, _, _ = self._create_mock_distribution_env(tmppath)
            install_sh.write_text(
                install_sh.read_text(encoding="utf-8").replace('"templates"\n', '"hooks"\n  "templates"\n  "schemas"\n'),
                encoding="utf-8",
            )
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertTrue(
                any(
                    e.category == "INSTALLER_PARITY_VIOLATION"
                    and e.file_path == install_sh
                    and "hooks" in e.message
                    and "schemas" in e.message
                    for e in errors
                ),
                f"Expected INSTALLER_PARITY_VIOLATION for legacy hooks/schemas, got: {errors}",
            )
            proc = subprocess.run([sys.executable, str(verify_py), "--root", str(tmppath)], capture_output=True, text=True, timeout=10.0)
            self.assertEqual(proc.returncode, 1)

        # 2. updater.py CANONICAL_RUNTIME_ASSETS retaining hooks/schemas
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            updater_py = tmppath / "scripts" / "agy_matt" / "updater.py"
            updater_py.write_text(
                "CANONICAL_RUNTIME_ASSETS = (\n"
                '    "plugin.json", "hooks.json", "icon.png", "README.md",\n'
                '    "skills", "agents", "rules", "scripts", "hooks", "templates", "schemas",\n'
                ")\n",
                encoding="utf-8",
            )
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertTrue(
                any(
                    e.category == "INSTALLER_PARITY_VIOLATION"
                    and e.file_path == updater_py
                    and "hooks" in e.message
                    for e in errors
                ),
                f"Expected INSTALLER_PARITY_VIOLATION for drifted updater.py, got: {errors}",
            )

        # 3. Installer reintroducing hardcoded "25 Skills" or "7 rules"
        for snippet in ('echo "25 Standalone Skills"', 'echo "7 engineering standards rules"'):
            with tempfile.TemporaryDirectory() as tmpdir:
                tmppath = Path(tmpdir)
                _, _, _, scripts_package = self._create_mock_distribution_env(tmppath)
                scripts_package.write_text(
                    scripts_package.read_text(encoding="utf-8") + f"\n{snippet}\n",
                    encoding="utf-8",
                )
                _, errors = self.validator.validate_installer_asset_parity(tmppath)
                self.assertTrue(
                    any(
                        e.category == "INSTALLER_PARITY_VIOLATION"
                        and e.file_path == scripts_package
                        for e in errors
                    ),
                    f"Expected INSTALLER_PARITY_VIOLATION for hardcoded banner {snippet!r}, got: {errors}",
                )

        # 4. updater.py missing CANONICAL_RUNTIME_ASSETS declaration completely
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            self._create_mock_distribution_env(tmppath)
            updater_py = tmppath / "scripts" / "agy_matt" / "updater.py"
            updater_py.write_text("# updater without declaration\n", encoding="utf-8")
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertTrue(
                any(
                    e.category == "INSTALLER_PARITY_VIOLATION"
                    and e.file_path == updater_py
                    and "CANONICAL_RUNTIME_ASSETS" in e.message
                    for e in errors
                ),
                f"Expected INSTALLER_PARITY_VIOLATION for missing CANONICAL_RUNTIME_ASSETS, got: {errors}",
            )

        # 5. Inline comments inside RUNTIME_ASSETS=(...) do not corrupt parity parsing
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            install_sh, _, _, _ = self._create_mock_distribution_env(tmppath)
            install_sh.write_text(
                install_sh.read_text(encoding="utf-8").replace('"templates"\n', '"templates"  # canonical 9-asset end\n'),
                encoding="utf-8",
            )
            _, errors = self.validator.validate_installer_asset_parity(tmppath)
            self.assertEqual(errors, [], f"Inline comment inside RUNTIME_ASSETS should be ignored, got: {errors}")

    def test_installer_parity_missing_channel_script(self) -> None:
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
            for p in self._create_mock_distribution_env(tmppath):
                p.chmod(0o755)
            (tmppath / "icon.png").write_bytes(_create_test_png(256, 256, 8, 6))
            (tmppath / "hooks.json").write_text(
                '{"matt-quality-gate": {"enabled": true, "Stop": [{"type": "command", "command": "true", "timeout": 60}]}}',
                encoding="utf-8",
            )
            (tmppath / "plugin.json").write_text(
                '{"$schema": "https://antigravity.google/schemas/v1/plugin.json", "name": "agy-matt", "logo": "./icon.png"}',
                encoding="utf-8",
            )
            (tmppath / "AGENTS.md").write_text("# Root Manifesto\nClean workspace manifesto.\n", encoding="utf-8")
            (tmppath / "README.md").write_text("# README\nWorkspace-scoped plugin.\n", encoding="utf-8")
            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "AGENTS.md").write_text("# Universal Rules\nClean rules.\n", encoding="utf-8")
            (rules_dir / "python-standards.md").write_text(
                "---\ntrigger: glob\nglobs: \"**/*.py\"\ndescription: Python rules\n---\n# Python\n",
                encoding="utf-8",
            )
            impl_skill = tmppath / "skills" / "implement" / "SKILL.md"
            impl_skill.parent.mkdir(parents=True, exist_ok=True)
            orig_impl = (
                "---\nname: implement\ndescription: Implement tickets. Use when implementing.\n---\n"
                "# Implement\n\n## Common Rationalizations\nNone.\n\n## Red Flags\nNone.\n"
            )
            impl_skill.write_text(orig_impl, encoding="utf-8")
            (tmppath / "agents").mkdir(parents=True, exist_ok=True)
            (tmppath / "agents" / "spec-implementer.md").write_text(
                "---\nname: spec-implementer\ndescription: Builder\nmodel: inherit\ntools:\n  - read_file\n---\n# Builder\n",
                encoding="utf-8",
            )
            tmpl_dir = tmppath / "templates"
            tmpl_dir.mkdir(parents=True, exist_ok=True)
            (tmpl_dir / "report-template.html").write_text("<html></html>\n", encoding="utf-8")
            (tmpl_dir / "report-tokens.css").write_text(":root {}\n", encoding="utf-8")
            (tmpl_dir / "prototype-switcher.html").write_text("<aside></aside>\n", encoding="utf-8")
            (tmpl_dir / "CONSTRAINTS.md").write_text(
                "## Floor Rules\nNo @ts-ignore, no eslint-disable, no stub or deleted tests.\n\n"
                "## Numerical Thresholds\n| Dimension | Target Value | Verification Command |\n| :--- | :--- | :--- |\n\n"
                "## Expiring Exceptions\n| ID | Dimension | Rationale | Expiration Date |\n| :--- | :--- | :--- | :--- |\n",
                encoding="utf-8",
            )
            res_dir = tmppath / "skills" / "to-tickets" / "resources"
            res_dir.mkdir(parents=True, exist_ok=True)
            tmpl_text = (
                "# Ticket\n**Context:** spec.md\n**Seam:** seam.py\n"
                "**Must Not Touch:** None\n**Verification:** python3 -m unittest\n**Guardrails:** TDD\n"
            )
            (res_dir / "ticket-template-local.md").write_text(tmpl_text, encoding="utf-8")
            (res_dir / "ticket-template-github.md").write_text(tmpl_text, encoding="utf-8")
            (res_dir / "task-graph-template.md").write_text(
                "# Task Graph\n\n> **Mission**: Demo\n\n## Stage I: Inception\n"
                "| # | Phase | Status | Command | Deliverable |\n| :-: | :--- | :---: | :--- | :--- |\n"
                "| 1 | A | ✅ | `/a` | `a` |\n| 2 | B | ✅ | `/b` | `b` |\n| 3 | C | ✅ | `/c` | `c` |\n\n"
                "## Stage II: Swarm\n```mermaid\ngraph TD\n```\n"
                "### Status Progress Table\n| Ticket | Title | Blockers | Status | Verified Commit |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n\n"
                "## Stage III: Delivery\n| # | Phase | Status | Command | Deliverable |\n"
                "| :-: | :--- | :---: | :--- | :--- |\n"
                "| 5 | E | ⬜ | `/e` | `e` |\n| 6 | F | ⬜ | `/f` | `f` |\n| 7 | G | ⬜ | `/g` | `g` |\n",
                encoding="utf-8",
            )

            baseline_buf = io.StringIO()
            with contextlib.redirect_stdout(baseline_buf):
                baseline_code = run_integrity_check(tmppath, verbose=False, no_color=True, check_collisions=False)
            self.assertEqual(baseline_code, 0, f"Expected clean baseline run_integrity_check == 0, got:\n{baseline_buf.getvalue()}")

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




class TestModularRuntimeIntegrityDecoupling(unittest.TestCase):
    """[MOD-RT-02] & [ERR-PARITY-03] Decoupled ManifestValidator, agy_matt script/parity gates."""

    def setUp(self) -> None:
        self.validator = ManifestValidator()

    def test_mod_rt_02_decoupled_verify_integrity_scripts_gate(self) -> None:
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

    def _seed_parity_checkout(self, root: Path) -> None:
        valid_installer = (
            "#!/usr/bin/env bash\n"
            "RUNTIME_ASSETS=(\n"
            '  "plugin.json" "hooks.json" "icon.png" "README.md"\n'
            '  "skills" "agents" "rules" "scripts" "templates"\n'
            ")\n"
            'find "${TARGET_DIR}" -type d -name "__pycache__" -exec rm -rf {} +\n'
            'find "${TARGET_DIR}" -type f -name "*.pyc" -delete\n'
            'chmod -R +x "${TARGET_DIR}/scripts"\n'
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
        (root / "scripts" / "agy_matt" / "updater.py").write_text(
            "CANONICAL_RUNTIME_ASSETS = (\n"
            '    "plugin.json", "hooks.json", "icon.png", "README.md",\n'
            '    "skills", "agents", "rules", "scripts", "templates",\n'
            ")\n",
            encoding="utf-8",
        )
        (root / "scripts" / "agy_matt" / "cli.py").write_text('subparsers.add_parser("update")\n', encoding="utf-8")
        uninstall_sh = root / "uninstall.sh"
        uninstall_sh.write_text('#!/usr/bin/env bash\nSCOPE="project"\n', encoding="utf-8")
        uninstall_sh.chmod(0o755)

    def test_err_parity_03_rejects_missing_or_non_executable_agy_matt_or_package(self) -> None:
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._seed_parity_checkout(root)
            (root / "scripts" / "agy-matt").unlink()
            _, errors = self.validator.validate_installer_asset_parity(root)
            self.assertTrue(any(e.category == "INSTALLER_PARITY_VIOLATION" and "agy-matt" in e.message for e in errors))
            proc = subprocess.run([sys.executable, str(verify_py), "--root", str(root)], capture_output=True, text=True, timeout=10.0)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("agy-matt", proc.stdout + proc.stderr)

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._seed_parity_checkout(root)
            (root / "scripts" / "agy-matt").chmod(0o644)
            _, errors = self.validator.validate_installer_asset_parity(root)
            self.assertTrue(any(e.category == "INSTALLER_PARITY_VIOLATION" and "agy-matt" in e.message for e in errors))

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._seed_parity_checkout(root)
            (root / "scripts" / "agy_matt" / "__init__.py").unlink()
            _, errors = self.validator.validate_installer_asset_parity(root)
            self.assertTrue(any(e.category == "INSTALLER_PARITY_VIOLATION" and "agy_matt" in e.message for e in errors))


class TestHookPruningAndStructure(unittest.TestCase):
    """[EDGE-HOOK-BOUND-02] Verifies research-cache hook, tests/test_research_cache.sh, and PreToolUse entries are excised."""

    def test_edge_hook_bound_02_research_cache_excised(self) -> None:
        self.assertFalse((REPO_ROOT / "hooks" / "research-cache.sh").exists())
        self.assertFalse((REPO_ROOT / "hooks").exists())
        self.assertFalse((REPO_ROOT / "tests" / "test_research_cache.sh").exists())

        hooks_json_path = REPO_ROOT / "hooks.json"
        self.assertTrue(hooks_json_path.is_file())
        hooks_data = json.loads(hooks_json_path.read_text(encoding="utf-8"))
        self.assertNotIn("matt-research-cache", hooks_data)
        raw_hooks = hooks_json_path.read_text(encoding="utf-8")
        self.assertNotIn("PreToolUse", raw_hooks)
        self.assertNotIn("research-cache", raw_hooks)
        self.assertIn("matt-quality-gate", hooks_data)

        errors = ManifestValidator().validate_hooks(hooks_json_path)
        self.assertEqual(errors, [], f"Expected 0 hooks.json validation errors, got: {errors}")


class TestGlobRulesAndBudget(unittest.TestCase):
    """[GLOB-RULE-01] [ERR-GLOB-RULE-01] [EDGE-GLOB-RULE-01] Native 1-level glob-triggered rules and <= 7,000 B AGENTS.md."""

    def setUp(self) -> None:
        self.validator = ManifestValidator()

    def test_glob_rule_01_live_rules_layout_and_budget(self) -> None:
        rules_dir = REPO_ROOT / "rules"
        self.assertTrue(rules_dir.is_dir())
        subdirs = [p for p in rules_dir.rglob("*") if p.is_dir()]
        self.assertEqual(subdirs, [], f"Nested subdirectories prohibited in rules/: {subdirs}")

        expected_files = {
            "AGENTS.md",
            "typescript-standards.md",
            "python-standards.md",
            "go-standards.md",
            "rust-standards.md",
        }
        actual_files = {p.name for p in rules_dir.iterdir() if p.is_file()}
        self.assertEqual(actual_files, expected_files)

        agents_path = rules_dir / "AGENTS.md"
        agents_bytes = agents_path.read_bytes()
        self.assertLessEqual(len(agents_bytes), 7000, f"rules/AGENTS.md is {len(agents_bytes)} bytes (> 7000)")
        agents_text = agents_bytes.decode("utf-8")
        self.assertNotRegex(agents_text, r"@\[[^\]]*\]\([^)]+\)")
        for banned_dump in ("[BIFUR-", "[IMPR-", "[DASH-", "[ANCHOR-RULE-01]"):
            self.assertNotIn(banned_dump, agents_text)

        scanned, rule_errors = self.validator.validate_rules(rules_dir)
        self.assertEqual(scanned, 5)
        self.assertEqual(rule_errors, [], f"Expected 0 rule errors on live rules/, got: {[e.format() for e in rule_errors]}")
        _, size_errors = self.validator.validate_rule_size_limit(rules_dir)
        self.assertEqual(size_errors, [], f"Expected 0 rule size errors, got: {[e.format() for e in size_errors]}")

    def test_edge_glob_rule_01_language_glob_isolation(self) -> None:
        rules_dir = REPO_ROOT / "rules"
        expected_globs = {
            "typescript-standards.md": ("*.ts", "*.tsx", "*.mts", "*.cts"),
            "python-standards.md": ("*.py",),
            "go-standards.md": ("*.go",),
            "rust-standards.md": ("*.rs",),
        }
        for filename, required_tokens in expected_globs.items():
            fm = parse_frontmatter((rules_dir / filename).read_text(encoding="utf-8"))
            self.assertEqual(fm.get("trigger"), "glob", f"{filename} must declare trigger: glob")
            globs_val = fm.get("globs")
            self.assertIsInstance(globs_val, str, f"{filename} globs must be a comma-separated string")
            for token in required_tokens:
                self.assertIn(token, str(globs_val))
            for other_file, other_tokens in expected_globs.items():
                if other_file == filename:
                    continue
                for other_tok in other_tokens:
                    self.assertNotIn(other_tok, str(globs_val), f"{filename} must isolate globs from {other_file}")

    def test_err_glob_rule_01_rejects_missing_trigger_globs_nested_dir_and_bloat(self) -> None:
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "plugin.json").write_text('{"name": "agy-matt"}', encoding="utf-8")
            rules_dir = root / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "AGENTS.md").write_text("# Universal Rules\nClean.\n", encoding="utf-8")

            # (a1) Missing frontmatter entirely
            no_fm = rules_dir / "no-trigger.md"
            no_fm.write_text("# Missing Frontmatter\n", encoding="utf-8")
            _, errs_a1 = self.validator.validate_rules(rules_dir)
            self.assertTrue(any(e.file_path == no_fm and e.category in ("RULE_MISSING_TRIGGER", "FRONTMATTER_MALFORMED") for e in errs_a1))
            no_fm.unlink()

            # (a2) Frontmatter present but missing 'trigger:' key -> CLI exits 1
            fm_no_trig = rules_dir / "fm-no-trigger.md"
            fm_no_trig.write_text("---\ndescription: Missing trigger\n---\n# Rule\n", encoding="utf-8")
            _, errs_a2 = self.validator.validate_rules(rules_dir)
            self.assertTrue(any(e.file_path == fm_no_trig and e.category == "RULE_MISSING_TRIGGER" for e in errs_a2))
            proc_a2 = subprocess.run([sys.executable, str(verify_py), "--root", str(root), "--no-color"], capture_output=True, text=True)
            self.assertEqual(proc_a2.returncode, 1)
            self.assertIn("RULE_MISSING_TRIGGER", proc_a2.stdout)
            fm_no_trig.unlink()

            # (b) trigger: glob without globs
            no_globs = rules_dir / "missing-globs.md"
            no_globs.write_text("---\ntrigger: glob\ndescription: Missing globs\n---\n# Rule\n", encoding="utf-8")
            _, errs_b = self.validator.validate_rules(rules_dir)
            self.assertTrue(any(e.file_path == no_globs and e.category == "RULE_MISSING_GLOBS" for e in errs_b))
            no_globs.unlink()

            # (c) Invalid trigger value and model_decision missing description
            bad_trig = rules_dir / "bad-trigger.md"
            bad_trig.write_text("---\ntrigger: alwaysOn\n---\n# Rule\n", encoding="utf-8")
            _, errs_c = self.validator.validate_rules(rules_dir)
            self.assertTrue(any(e.file_path == bad_trig and e.category == "RULE_INVALID_TRIGGER" for e in errs_c))
            bad_trig.unlink()

            md_no_desc = rules_dir / "md-no-desc.md"
            md_no_desc.write_text("---\ntrigger: model_decision\n---\n# Rule\n", encoding="utf-8")
            _, errs_md = self.validator.validate_rules(rules_dir)
            self.assertTrue(any(e.file_path == md_no_desc and e.category == "RULE_MISSING_DESCRIPTION" for e in errs_md))
            md_no_desc.unlink()

            # (d) Nested rules/orchestration/ subdirectory -> CLI exits 1
            nested_dir = rules_dir / "orchestration"
            nested_dir.mkdir(parents=True)
            (nested_dir / "trigger-a.md").write_text("---\ntrigger: always_on\n---\n# Nested\n", encoding="utf-8")
            _, errs_d = self.validator.validate_rules(rules_dir)
            self.assertTrue(any(e.category == "RULE_NESTED_SUBDIRECTORY" for e in errs_d))
            proc_d = subprocess.run([sys.executable, str(verify_py), "--root", str(root), "--no-color"], capture_output=True, text=True)
            self.assertEqual(proc_d.returncode, 1)
            self.assertIn("RULE_NESTED_SUBDIRECTORY", proc_d.stdout)
            shutil.rmtree(nested_dir)

            # (e) Line-leading and inline @[...] include inside rules/AGENTS.md (code span allowed)
            (rules_dir / "AGENTS.md").write_text("# Rules\n`@[ignored](example.md)`\n- See @[extra](extra.md)\n", encoding="utf-8")
            _, errs_e = self.validator.validate_rules(rules_dir)
            self.assertTrue(any(e.category == "RULE_INCLUDE_FORBIDDEN" for e in errs_e))
            (rules_dir / "AGENTS.md").write_text("# Rules\nExample `@[ignored](example.md)` only.\n", encoding="utf-8")
            _, errs_e_ok = self.validator.validate_rules(rules_dir)
            self.assertEqual(errs_e_ok, [])

            # (f) Exact 7,000-byte boundary passes, 7,001 UTF-8 bytes fails with CLI exit 1
            (rules_dir / "AGENTS.md").write_bytes(b"a" * 7000)
            _, errs_7000 = self.validator.validate_rules(rules_dir)
            self.assertEqual(errs_7000, [])
            (rules_dir / "AGENTS.md").write_text("é" * 3501, encoding="utf-8")  # 7,002 UTF-8 bytes
            _, errs_f = self.validator.validate_rules(rules_dir)
            self.assertTrue(any(e.category == "RULE_SIZE_LIMIT_EXCEEDED" for e in errs_f))
            _, errs_size = self.validator.validate_rule_size_limit(rules_dir)
            self.assertTrue(any(e.category == "RULE_SIZE_LIMIT_EXCEEDED" for e in errs_size))
            proc_f = subprocess.run([sys.executable, str(verify_py), "--root", str(root), "--no-color"], capture_output=True, text=True)
            self.assertEqual(proc_f.returncode, 1)
            self.assertIn("RULE_SIZE_LIMIT_EXCEEDED", proc_f.stdout)


class TestStructuralGateAndBodyCeiling(unittest.TestCase):
    """[STRUCT-GATE-01] [ERR-PROG-DISC-03] Enforces < 2000 lines, Buckets A-D purge, and 24,000-byte skill/agent body caps."""

    def test_struct_gate_01_line_count_and_bucket_purge(self) -> None:
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        lines = verify_py.read_text(encoding="utf-8").splitlines()
        self.assertLess(len(lines), 2000, f"verify_integrity.py has {len(lines)} lines; must be < 2000")

        purged_methods = (
            "validate_track_10_invariants",
            "validate_spec_engine_and_schemas",
            "validate_research_engine",
            "validate_track_12_invariants",
            "validate_track_13_invariants",
            "validate_track_14_invariants",
            "validate_hierarchical_worker_invariants",
            "validate_adaptive_pipeline_invariants",
            "validate_orchestration_routing_invariants",
            "validate_upstream_ticket_standards",
            "validate_execution_state_invariants",
            "validate_retro_boundary_and_three_stage_invariants",
            "validate_polyglot_subagent_verification_invariants",
            "validate_decommissioned_implement_spec",
            "persist_session_anchor",
            "evaluate_trigger_h",
            "route_review_failure",
            "synthesize_subagent_brief",
        )
        for method_name in purged_methods:
            self.assertFalse(hasattr(ManifestValidator, method_name), f"Bucket A-D method '{method_name}' must be purged")

    def test_err_prog_disc_03_24000_byte_skill_and_agent_body_cap(self) -> None:
        fm_validator = FrontmatterValidator()
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            skill_dir = root / "skills" / "big-skill"
            skill_dir.mkdir(parents=True)
            skill_file = skill_dir / "SKILL.md"
            skill_fm = "---\nname: big-skill\ndescription: Skill cap test. Use when testing.\n---\n"
            skill_file.write_text(skill_fm + ("x" * 24000), encoding="utf-8")
            self.assertEqual(fm_validator.validate_skill(skill_file), [])

            skill_file.write_text(skill_fm + ("x" * 24001), encoding="utf-8")
            skill_errs = fm_validator.validate_skill(skill_file)
            self.assertTrue(any(e.category == "SKILL_BODY_SIZE_EXCEEDED" and "24,000" in e.message for e in skill_errs))

            agents_dir = root / "agents"
            agents_dir.mkdir(parents=True)
            agent_file = agents_dir / "big-agent.md"
            agent_fm = "---\nname: big-agent\ndescription: Agent cap test\nmodel: inherit\ntools:\n  - read_file\n---\n"
            agent_file.write_text(agent_fm + ("y" * 24000), encoding="utf-8")
            self.assertEqual(fm_validator.validate_agent(agent_file), [])

            agent_file.write_text(agent_fm + ("y" * 24001), encoding="utf-8")
            agent_errs = fm_validator.validate_agent(agent_file)
            self.assertTrue(any(e.category == "AGENT_BODY_SIZE_EXCEEDED" and "24,000" in e.message for e in agent_errs))

            # Full CLI check exits 1 on > 24,000-byte skill/agent body
            (root / "plugin.json").write_text('{"name": "agy-matt"}', encoding="utf-8")
            verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
            proc = subprocess.run([sys.executable, str(verify_py), "--root", str(root), "--no-color"], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("SKILL_BODY_SIZE_EXCEEDED", proc.stdout)
            self.assertIn("AGENT_BODY_SIZE_EXCEEDED", proc.stdout)


class TestOfficialV1ManifestCompliance(unittest.TestCase):
    """[MANIFEST-03] [ERR-MANIFEST-03] [EDGE-MANIFEST-02] Strict v1 plugin.json and zero-dependency static icon checks."""

    def setUp(self) -> None:
        self.validator = ManifestValidator()

    def test_manifest_03_live_plugin_json_v1_compliance(self) -> None:
        """[MANIFEST-03] Live plugin.json conforms strictly to official v1 schema with <=3 suggestedPrompts and zero retired keys."""
        manifest_path = REPO_ROOT / "plugin.json"
        skills_dir = REPO_ROOT / "skills"
        data = json.loads(manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(data.get("$schema"), "https://antigravity.google/schemas/v1/plugin.json")
        self.assertEqual(data.get("logo"), "./icon.png")
        for metadata_key in ("author", "repository", "license", "keywords"):
            self.assertIn(metadata_key, data, f"Missing v1 metadata key '{metadata_key}'")
        for retired_key in ("icon", "hooks", "agents", "skills"):
            self.assertNotIn(retired_key, data, f"Retired key '{retired_key}' must be removed from plugin.json")
            self.assertNotIn(retired_key, PERMITTED_MANIFEST_KEYS, f"Retired key '{retired_key}' must not be permitted")

        prompts = data.get("suggestedPrompts", [])
        self.assertIsInstance(prompts, list)
        self.assertLessEqual(len(prompts), 3)
        self.assertGreaterEqual(len(prompts), 1)

        errors = self.validator.validate_manifest(manifest_path, skills_dir)
        self.assertEqual(errors, [], f"Live plugin.json failed v1 validation: {errors}")

    def test_err_manifest_03_rejects_retired_keys_missing_schema_over_3_prompts_and_bad_logo(self) -> None:
        """[ERR-MANIFEST-03] Validator rejects icon/hooks/agents/skills, missing $schema, >3 suggestedPrompts, and invalid/missing logo."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            skills_dir = root / "skills"
            (skills_dir / "ask-matt").mkdir(parents=True)
            (skills_dir / "ask-matt" / "SKILL.md").write_text("---\nname: ask-matt\ndescription: Help\n---\n", encoding="utf-8")
            (root / "icon.png").write_bytes(_create_test_png(256, 256, 8, 6))
            (root / "hooks.json").write_text("{}", encoding="utf-8")

            # 1. Retired keys
            for retired in ("icon", "hooks", "agents", "skills"):
                payload: dict[str, object] = {
                    "$schema": "https://antigravity.google/schemas/v1/plugin.json",
                    "name": "agy-matt",
                    "logo": "./icon.png",
                    retired: "./icon.png" if retired != "skills" else ["./skills/ask-matt"],
                }
                mf = root / "plugin.json"
                mf.write_text(json.dumps(payload), encoding="utf-8")
                errs = self.validator.validate_manifest(mf, skills_dir)
                self.assertTrue(
                    any(e.category == "ILLEGAL_MANIFEST_FIELD" and retired in e.message for e in errs),
                    f"Expected ILLEGAL_MANIFEST_FIELD for '{retired}', got {errs}",
                )

            # 2. Missing $schema
            mf = root / "plugin.json"
            mf.write_text(json.dumps({"name": "agy-matt", "logo": "./icon.png"}), encoding="utf-8")
            errs_no_schema = self.validator.validate_manifest(mf, skills_dir)
            self.assertTrue(any(e.category == "MISSING_FIELD" and "$schema" in e.message for e in errs_no_schema))

            # 3. > 3 suggestedPrompts
            mf.write_text(
                json.dumps({
                    "$schema": "https://antigravity.google/schemas/v1/plugin.json",
                    "name": "agy-matt",
                    "logo": "./icon.png",
                    "suggestedPrompts": ["A", "B", "C", "D"],
                }),
                encoding="utf-8",
            )
            errs_prompts = self.validator.validate_manifest(mf, skills_dir)
            self.assertTrue(any(e.category == "SUGGESTED_PROMPTS_LIMIT_EXCEEDED" for e in errs_prompts))

            # 4. Missing logo
            mf.write_text(
                json.dumps({
                    "$schema": "https://antigravity.google/schemas/v1/plugin.json",
                    "name": "agy-matt",
                }),
                encoding="utf-8",
            )
            errs_no_logo = self.validator.validate_manifest(mf, skills_dir)
            self.assertTrue(any(e.category == "MISSING_FIELD" and "logo" in e.message for e in errs_no_logo))

            # 5. Embedded NUL byte in logo, empty suggestedPrompts entry, non-bool disabled, and non-list keywords
            mf.write_text(
                json.dumps({
                    "$schema": "https://antigravity.google/schemas/v1/plugin.json",
                    "name": "agy-matt",
                    "logo": "./icon\x00.png",
                    "suggestedPrompts": ["   "],
                    "disabled": "false",
                    "keywords": "tdd",
                }),
                encoding="utf-8",
            )
            errs_edge = self.validator.validate_manifest(mf, skills_dir)
            self.assertTrue(any(e.category == "PATH_CONFINEMENT_VIOLATION" and "logo" in e.message for e in errs_edge))
            self.assertTrue(any(e.category == "MALFORMED_FIELD" and "suggestedPrompts" in e.message for e in errs_edge))
            self.assertTrue(any(e.category == "MALFORMED_FIELD" and "disabled" in e.message for e in errs_edge))
            self.assertTrue(any(e.category == "MALFORMED_FIELD" and "keywords" in e.message for e in errs_edge))

    def test_edge_manifest_02_static_icon_validated_without_generate_icon_module(self) -> None:
        """[EDGE-MANIFEST-02] generate_icon.py and test_generate_icon.py are deleted and static icon.png validates cleanly."""
        self.assertFalse((REPO_ROOT / "scripts" / "internal" / "generate_icon.py").exists())
        self.assertFalse((REPO_ROOT / "tests" / "test_generate_icon.py").exists())

        verify_src = (REPO_ROOT / "scripts" / "internal" / "verify_integrity.py").read_text(encoding="utf-8")
        self.assertNotIn("import generate_icon", verify_src)
        self.assertNotIn("generate_icon(", verify_src)

        icon_bytes = (REPO_ROOT / "icon.png").read_bytes()
        self.assertLess(len(icon_bytes), 15360)
        self.assertTrue(icon_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(icon_bytes[12:16], b"IHDR")
        width, height, bit_depth, color_type = struct.unpack(">IIBB", icon_bytes[16:26])
        self.assertEqual((width, height, bit_depth, color_type), (256, 256, 8, 6))


class TestNativePlatformValidateGate(unittest.TestCase):
    """[PLAT-VAL-01] [ERR-PLAT-VAL-01] [EDGE-PLAT-VAL-01] [EDGE-PLAT-VAL-02] Native agy plugin validate & unittest discover gate."""

    def _build_clean_plugin_fixture(self, root: Path, *, include_tests: bool = True) -> None:
        for dir_name in ("scripts", "skills", "agents", "rules", "evals", "templates"):
            src = REPO_ROOT / dir_name
            if src.is_dir():
                shutil.copytree(src, root / dir_name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        if (REPO_ROOT / "docs" / "agents").is_dir():
            shutil.copytree(REPO_ROOT / "docs" / "agents", root / "docs" / "agents")
        for fname in ("plugin.json", "hooks.json", "icon.png", "install.sh", "uninstall.sh"):
            if (REPO_ROOT / fname).is_file():
                shutil.copy2(REPO_ROOT / fname, root / fname)
        (root / "README.md").write_text("# agy-matt\n\nClean test fixture.\n", encoding="utf-8")
        if include_tests:
            tests_dir = root / "tests"
            tests_dir.mkdir(parents=True, exist_ok=True)
            (tests_dir / "__init__.py").write_text("", encoding="utf-8")
            (tests_dir / "test_smoke.py").write_text(
                "import unittest\n\nclass TestSmoke(unittest.TestCase):\n    def test_ok(self) -> None:\n        self.assertTrue(True)\n",
                encoding="utf-8",
            )

    def test_plat_val_01_and_edge_plat_val_02_contract_and_full_pass(self) -> None:
        """[PLAT-VAL-01] [EDGE-PLAT-VAL-02] verify-plugin-integrity.sh wires agy plugin validate, synced MYPY_TARGETS, and unittest discover."""
        gate_sh = REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"
        content = gate_sh.read_text(encoding="utf-8")
        self.assertIn("/home/agyuser/.local/bin/agy", content)
        self.assertIn("plugin validate --json", content)
        self.assertIn("unittest discover", content)
        self.assertNotIn("test_research_cache.sh", content)
        self.assertNotIn("search_provider.py", content)

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._build_clean_plugin_fixture(root)
            proc = subprocess.run(
                ["bash", str(root / "scripts" / "verify-plugin-integrity.sh"), "--run-tests"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
            self.assertIn("agy plugin validate --json", proc.stdout)
            self.assertIn("ROUTING EVALUATION SUMMARY", proc.stdout)
            self.assertIn("Status: ALL AUTOMATED TESTS & INTEGRITY INVARIANTS PASSED.", proc.stdout)

    def test_err_plat_val_01_fails_on_agy_warning_or_error_and_discovered_test_failure(self) -> None:
        """[ERR-PLAT-VAL-01] Integrity gate fails fast with diagnostics on agy plugin validate warnings/errors or failing discovered tests."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._build_clean_plugin_fixture(root)
            # Introduce a skill > 24,000 bytes or rule missing trigger (agy plugin validate emits error/warning)
            (root / "rules" / "broken-rule.md").write_text("# Missing trigger frontmatter\n", encoding="utf-8")
            proc_rule = subprocess.run(
                ["bash", str(root / "scripts" / "verify-plugin-integrity.sh"), "--skip-routing"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_rule.returncode, 1, proc_rule.stdout + proc_rule.stderr)
            self.assertIn("broken-rule.md", proc_rule.stderr + proc_rule.stdout)
            self.assertNotIn("ALL AUTOMATED TESTS & INTEGRITY INVARIANTS PASSED", proc_rule.stdout)

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._build_clean_plugin_fixture(root)
            fake_agy = root / "fake-agy.sh"
            fake_agy.write_text(
                '#!/usr/bin/env bash\n'
                'echo \'{"dir":".","findings":[{"severity":"warning","file":"plugin.json","message":"unknown field \\"x\\" is ignored"}]}\'\n'
                'exit 0\n',
                encoding="utf-8",
            )
            fake_agy.chmod(0o755)
            env = dict(os.environ)
            env["AGY_CLI_BIN"] = str(fake_agy)
            proc_warn = subprocess.run(
                ["bash", str(root / "scripts" / "verify-plugin-integrity.sh"), "--skip-routing"],
                cwd=str(root),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_warn.returncode, 1, proc_warn.stdout + proc_warn.stderr)
            self.assertIn("unknown field", proc_warn.stderr + proc_warn.stdout)
            self.assertNotIn("ALL AUTOMATED TESTS & INTEGRITY INVARIANTS PASSED", proc_warn.stdout)

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._build_clean_plugin_fixture(root)
            (root / "tests" / "test_discovered_fail.py").write_text(
                "import unittest\n\nclass TestFail(unittest.TestCase):\n    def test_boom(self) -> None:\n        self.fail('intentional discovered failure')\n",
                encoding="utf-8",
            )
            proc_test = subprocess.run(
                ["bash", str(root / "scripts" / "verify-plugin-integrity.sh"), "--skip-routing", "--run-tests"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_test.returncode, 1, proc_test.stdout + proc_test.stderr)
            self.assertIn("intentional discovered failure", proc_test.stderr + proc_test.stdout)
            self.assertNotIn("ALL AUTOMATED TESTS & INTEGRITY INVARIANTS PASSED", proc_test.stdout)

    def test_edge_plat_val_01_graceful_skip_when_agy_binary_absent(self) -> None:
        """[EDGE-PLAT-VAL-01] Missing agy CLI binary emits informational skip notice while executing Python integrity, routing, mypy, and unittest discover."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._build_clean_plugin_fixture(root)
            env = dict(os.environ)
            env["AGY_CLI_BIN"] = ""
            proc = subprocess.run(
                ["bash", str(root / "scripts" / "verify-plugin-integrity.sh"), "--run-tests"],
                cwd=str(root),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
            self.assertIn("skipping native agy plugin validate", proc.stdout.lower())
            self.assertIn("ROUTING EVALUATION SUMMARY", proc.stdout)
            self.assertIn("Status: ALL AUTOMATED TESTS & INTEGRITY INVARIANTS PASSED.", proc.stdout)

    def test_err_plat_val_01_blocks_non_authoring_warning_on_agents_md_and_supports_root_flag_with_run_tests(self) -> None:
        """[ERR-PLAT-VAL-01] [PLAT-VAL-01] Non-authoring warnings on AGENTS.md fail the gate, and --root/--no-color compose cleanly with --run-tests."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            self._build_clean_plugin_fixture(root)
            fake_agy = root / "fake-agy-agents-warn.sh"
            fake_agy.write_text(
                '#!/usr/bin/env bash\n'
                'echo \'{"dir":".","findings":[{"severity":"warning","file":"AGENTS.md","message":"unexpected malformed section"}]}\'\n'
                'exit 0\n',
                encoding="utf-8",
            )
            fake_agy.chmod(0o755)
            env = dict(os.environ)
            env["AGY_CLI_BIN"] = str(fake_agy)
            proc_agents_warn = subprocess.run(
                ["bash", str(REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"), "--root", str(root), "--skip-routing", "--no-color"],
                cwd=str(REPO_ROOT),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_agents_warn.returncode, 1, proc_agents_warn.stdout + proc_agents_warn.stderr)
            self.assertIn("unexpected malformed section", proc_agents_warn.stderr + proc_agents_warn.stdout)
            self.assertNotIn("ALL AUTOMATED TESTS & INTEGRITY INVARIANTS PASSED", proc_agents_warn.stdout)

            proc_root_tests = subprocess.run(
                ["bash", str(REPO_ROOT / "scripts" / "verify-plugin-integrity.sh"), "--root", str(root), "--run-tests", "--no-color"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_root_tests.returncode, 0, f"STDOUT:\n{proc_root_tests.stdout}\nSTDERR:\n{proc_root_tests.stderr}")
            self.assertIn("Status: ALL AUTOMATED TESTS & INTEGRITY INVARIANTS PASSED.", proc_root_tests.stdout)


def _check_turn1_doc_budgets(repo_root: Path) -> list[str]:
    """Validate Turn-1 root documentation size ceilings (PROJECT_STATE <= 15 KB, ARCHITECTURE <= 10 KB)."""
    violations: list[str] = []
    budgets = (("PROJECT_STATE.md", 15000), ("ARCHITECTURE.md", 10000))
    for rel_name, max_bytes in budgets:
        target = repo_root / rel_name
        if not target.is_file():
            violations.append(f"{rel_name} missing")
            continue
        actual = target.stat().st_size
        if actual > max_bytes:
            violations.append(f"{rel_name} size {actual} bytes exceeds ceiling {max_bytes} bytes")
    return violations


def _is_scratch_tier3_prune_safe(repo_root: Path, candidate: Path) -> bool:
    """Enforce DEC-05 confinement: allow pruning only known Tier 3 names inside <repo_root>/.scratch/."""
    scratch_root = (repo_root / ".scratch").resolve()
    resolved = candidate.resolve()
    try:
        rel = resolved.relative_to(scratch_root)
    except ValueError:
        return False
    return len(rel.parts) == 1 and rel.parts[0] in {"boost-lab", "cache", "agent-skills-repo"}


class TestRootDocHygieneAndScratchRetention(unittest.TestCase):
    """[DOC-HYG-03] [ERR-DOC-HYG-02] [EDGE-DOC-HYG-02] [SCRATCH-RET-01] [ERR-SCRATCH-01] [EDGE-SCRATCH-01]."""

    def test_doc_hyg_03_turn1_budgets_synced_docs_adr_statuses_and_specs(self) -> None:
        """[DOC-HYG-03] Turn-1 root docs stay within byte budgets and knowledge docs/ADRs/specs pass hygiene checks."""
        if LinkIntegrityValidator is None:
            self.fail("LinkIntegrityValidator could not be imported")

        budget_violations = _check_turn1_doc_budgets(REPO_ROOT)
        self.assertEqual(budget_violations, [], f"Turn-1 budget violations: {budget_violations}")

        project_state_path = REPO_ROOT / "PROJECT_STATE.md"
        architecture_path = REPO_ROOT / "ARCHITECTURE.md"
        self.assertLessEqual(
            project_state_path.stat().st_size + architecture_path.stat().st_size,
            25000,
            "Combined Turn-1 docs (PROJECT_STATE.md + ARCHITECTURE.md) must stay <= 25 KB",
        )

        project_state = project_state_path.read_text(encoding="utf-8")
        self.assertIn("## Current State", project_state)
        self.assertNotIn("Bang Ben", project_state)
        self.assertNotIn("/srv/agy-workspaces", project_state)
        self.assertTrue((REPO_ROOT / "docs" / "archive" / "PROJECT_STATE_HISTORY.md").is_file())

        architecture = architecture_path.read_text(encoding="utf-8")
        self.assertIn("9", architecture)
        self.assertIn("agy_matt", architecture)
        for stale in ("Bang Ben", "hooks/research-cache.sh", "scripts/serve-report.sh", "rules/subagent-orchestration.md"):
            self.assertNotIn(stale, architecture)

        glossary = (REPO_ROOT / "GLOSSARY.md").read_text(encoding="utf-8")
        self.assertIn("**Report Preview Server** *(Retired under ADR 0059)*", glossary)
        self.assertIn("9 canonical assets", glossary)
        self.assertNotIn("in always-on rules (`rules/operational-invariants.md`)", glossary)
        self.assertNotIn("codified under `rules/polyglot-standards.md`", glossary)
        self.assertNotIn("`scripts/`, `hooks/`, `templates/`, `schemas/`", glossary)

        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Main Flow (5 Skills)", readme)
        self.assertIn("Engineering (9 Skills)", readme)
        self.assertNotIn("Main Flow (6 Skills)", readme)
        self.assertNotIn("11-asset", readme)
        self.assertNotIn("PR --> R[\"/retro", readme)
        self.assertIn("Polyglot", readme)

        coding_standards = (REPO_ROOT / "CODING_STANDARDS.md").read_text(encoding="utf-8")
        self.assertIn("[ANCHOR-RULE-01]", coding_standards)
        self.assertIn("-> None", coding_standards)
        for dead in ("rules/subagent-orchestration.md", "rules/gemini-behavior-guardrails.md", "scripts/verify-research.sh", "reserving non-zero exits strictly for intentional stop gates"):
            self.assertNotIn(dead, coding_standards)

        domain_doc = (REPO_ROOT / "docs" / "agents" / "domain.md").read_text(encoding="utf-8")
        self.assertIn("agy-matt spec --reconcile", domain_doc)
        self.assertNotIn("./scripts/verify-spec.sh --reconcile", domain_doc)

        issue_tracker_doc = (REPO_ROOT / "docs" / "agents" / "issue-tracker.md").read_text(encoding="utf-8")
        self.assertIn("state.json", issue_tracker_doc)
        self.assertIn("Tier 1", issue_tracker_doc)
        self.assertIn("Tier 2", issue_tracker_doc)
        self.assertIn("Tier 3", issue_tracker_doc)

        early_and_superseded = (
            "0001", "0002", "0003", "0004", "0005", "0006", "0007", "0008", "0009", "0010", "0011", "0015", "0016",
            "0021", "0022", "0024", "0026", "0027", "0033", "0036", "0042", "0043", "0052",
        )
        adr_dir = REPO_ROOT / "docs" / "adr"
        for num in early_and_superseded:
            matches = list(adr_dir.glob(f"{num}-*.md"))
            self.assertEqual(len(matches), 1, f"Expected 1 ADR for {num}")
            adr_text = matches[0].read_text(encoding="utf-8")
            self.assertRegex(adr_text, r"(?m)^## Status\s*$", f"Missing '## Status' in {matches[0].name}")

        for superseded_num in ("0010", "0011", "0021", "0022", "0024", "0026", "0027", "0033", "0036", "0052"):
            adr_file = next(adr_dir.glob(f"{superseded_num}-*.md"))
            self.assertIn("Superseded", adr_file.read_text(encoding="utf-8"), f"{adr_file.name} must indicate Superseded")

        for deprecated_spec in ("implement-spec", "lean-rules-architecture"):
            spec_text = (REPO_ROOT / "docs" / "specs" / deprecated_spec / "spec.md").read_text(encoding="utf-8")
            self.assertRegex(spec_text, r"(?im)^Status:\s*Deprecated\b")

        for living_spec in (
            "implement",
            "implement-spawn",
            "research",
            "diagnosing-bugs",
            "improve-codebase-architecture",
            "polyglot-standards-and-ast-automation",
            "to-spec",
        ):
            spec_text = (REPO_ROOT / "docs" / "specs" / living_spec / "spec.md").read_text(encoding="utf-8")
            self.assertNotIn("file:///srv/agy-workspaces", spec_text, f"{living_spec}/spec.md contains hardcoded host URI")

        _, _, link_errors = LinkIntegrityValidator().validate_all(REPO_ROOT)
        self.assertEqual(link_errors, [], f"Repo link validation failed: {link_errors}")

    def test_err_doc_hyg_02_rejects_oversized_root_docs_and_broken_archive_adr_links(self) -> None:
        """[ERR-DOC-HYG-02] Fails fast when Turn-1 docs exceed size caps or archived/ADR docs contain broken links."""
        if LinkIntegrityValidator is None:
            self.fail("LinkIntegrityValidator could not be imported")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            (tmp_root / "PROJECT_STATE.md").write_text("x" * 15001, encoding="utf-8")
            (tmp_root / "ARCHITECTURE.md").write_text("y" * 10001, encoding="utf-8")
            violations = _check_turn1_doc_budgets(tmp_root)
            self.assertEqual(len(violations), 2)

            archive_dir = tmp_root / "docs" / "archive"
            archive_dir.mkdir(parents=True)
            (archive_dir / "PROJECT_STATE_HISTORY.md").write_text("[Broken](../../missing.md)\n", encoding="utf-8")
            adr_dir = tmp_root / "docs" / "adr"
            adr_dir.mkdir(parents=True)
            (adr_dir / "0001-test.md").write_text(
                "# ADR 0001\n[Broken ADR](../../nope.md)\n[Broken Anchor](#nonexistent-section)\n",
                encoding="utf-8",
            )

            _, _, errs = LinkIntegrityValidator().validate_all(tmp_root)
            broken_files = {e.file_path.name for e in errs if e.category == "BROKEN_INTERNAL_LINK"}
            broken_anchor_files = {e.file_path.name for e in errs if e.category == "BROKEN_ANCHOR"}
            self.assertIn("PROJECT_STATE_HISTORY.md", broken_files)
            self.assertIn("0001-test.md", broken_files)
            self.assertIn("0001-test.md", broken_anchor_files)

    def test_edge_doc_hyg_02_preserves_0050_adr_filenames_with_ab_banners(self) -> None:
        """[EDGE-DOC-HYG-02] Both docs/adr/0050-* filenames remain intact with explicit 0050-A / 0050-B banners."""
        adr_dir = REPO_ROOT / "docs" / "adr"
        adr_a = adr_dir / "0050-decommission-implement-spec-and-swarm-main-flow-optimizations.md"
        adr_b = adr_dir / "0050-filesystem-background-watcher-and-reactive-auto-chaining.md"
        self.assertTrue(adr_a.is_file())
        self.assertTrue(adr_b.is_file())
        text_a = adr_a.read_text(encoding="utf-8")[:600]
        text_b = adr_b.read_text(encoding="utf-8")[:600]
        self.assertIn("0050-A", text_a)
        self.assertIn("0050-B", text_a)
        self.assertIn("0050-B", text_b)
        self.assertIn("0050-A", text_b)

    def test_doc_scratch_ret_01_err_scratch_01_and_edge_scratch_01_retention_policy(self) -> None:
        """[SCRATCH-RET-01] [ERR-SCRATCH-01] [EDGE-SCRATCH-01] Tier 3 throwaway dirs removed while Tier 1 active tracks preserved."""
        scratch_dir = REPO_ROOT / ".scratch"
        for tier3 in ("boost-lab", "cache", "agent-skills-repo"):
            self.assertFalse((scratch_dir / tier3).exists(), f"Tier 3 directory .scratch/{tier3} should be removed")
        if scratch_dir.is_dir():
            self.assertTrue((scratch_dir / "repo-audit").is_dir())
            self.assertTrue((scratch_dir / "repo-audit-remediation").is_dir())

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            (tmp_root / ".scratch" / "repo-audit-remediation").mkdir(parents=True)
            (tmp_root / ".scratch" / "boost-lab").mkdir(parents=True)
            (tmp_root / "docs").mkdir(parents=True)

            self.assertFalse(_is_scratch_tier3_prune_safe(tmp_root, tmp_root / ".scratch" / "repo-audit-remediation"))
            self.assertFalse(_is_scratch_tier3_prune_safe(tmp_root, tmp_root / ".scratch" / "custom-feature"))
            self.assertFalse(_is_scratch_tier3_prune_safe(tmp_root, tmp_root / "docs"))
            self.assertFalse(_is_scratch_tier3_prune_safe(tmp_root, tmp_root / ".scratch" / ".." / "docs"))
            self.assertTrue(_is_scratch_tier3_prune_safe(tmp_root, tmp_root / ".scratch" / "boost-lab"))

            escaped_link = tmp_root / ".scratch" / "cache"
            escaped_link.symlink_to(tmp_root / "docs")
            self.assertFalse(_is_scratch_tier3_prune_safe(tmp_root, escaped_link))
            escaped_link.unlink()

            for tier3_name in ("boost-lab", "cache", "agent-skills-repo"):
                target = tmp_root / ".scratch" / tier3_name
                if target.exists() and _is_scratch_tier3_prune_safe(tmp_root, target):
                    shutil.rmtree(target)
                # Re-running cleanup on absent directory remains idempotent without error
                if target.exists() and _is_scratch_tier3_prune_safe(tmp_root, target):
                    shutil.rmtree(target)
                self.assertFalse(target.exists())
            self.assertTrue((tmp_root / ".scratch" / "repo-audit-remediation").is_dir())

    def test_err_poly_02_rejects_personal_host_role_model_state_and_legacy_tool_drift(self) -> None:
        """[ERR-POLY-02] Validator rejects Bang Ben, /srv/agy-workspaces/, role:, Model: 'pro', session.json, and view_file."""
        fm_validator = FrontmatterValidator()
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        skill_cases: list[tuple[str, str]] = [
            ("Bang Ben", "participant User as Bang Ben"),
            ("/srv/agy-workspaces/", "See /srv/agy-workspaces/project/file.md"),
            ('Model: "pro"', 'Invoke subagent with Model: "pro"'),
            ("session.json", "Update legacy session.json state"),
            ("agentapi_client.py", "Call agentapi_client.py directly"),
            ("view_file", "Use view_file to read the target"),
        ]
        for label, snippet in skill_cases:
            with self.subTest(scope="skill", pattern=label):
                with tempfile.TemporaryDirectory() as tmpdir:
                    root = Path(tmpdir)
                    (root / "plugin.json").write_text(
                        json.dumps({"$schema": "https://antigravity.google/schemas/v1/plugin.json", "name": "agy-matt", "logo": "icon.png"}),
                        encoding="utf-8",
                    )
                    (root / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">IIBB", 256, 256, 8, 6) + b"\x00" * 10)
                    sdir = root / "skills" / "demo-skill"
                    sdir.mkdir(parents=True)
                    skill_file = sdir / "SKILL.md"
                    skill_file.write_text(
                        f"---\nname: demo-skill\ndescription: Use when testing hygiene.\n---\n# Demo\n\n{snippet}\n",
                        encoding="utf-8",
                    )
                    errs = fm_validator.validate_skill(skill_file)
                    self.assertTrue(
                        any(e.category == "POLYGLOT_HYGIENE_VIOLATION" and "SKILL.md" in e.format(root) for e in errs),
                        f"Expected POLYGLOT_HYGIENE_VIOLATION for {label}, got: {errs}",
                    )
                    proc = subprocess.run(
                        [sys.executable, str(verify_py), "--root", str(root), "--no-color"],
                        capture_output=True,
                        text=True,
                        timeout=15.0,
                    )
                    self.assertNotEqual(proc.returncode, 0, f"Expected non-zero CLI exit for skill drift '{label}'")
                    self.assertIn("SKILL.md", proc.stdout + proc.stderr)

        agent_cases: list[tuple[str, str, str]] = [
            ("role:", "role: reviewer\n", "Normal prompt body"),
            ("Bang Ben", "", "Author: Bang Ben"),
            ("/srv/agy-workspaces/", "", "Path: /srv/agy-workspaces/demo"),
            ('Model: "pro"', "", 'Model: "pro"'),
            ("session.json", "", "Read session.json"),
            ("view_file", "", "Call view_file on disk"),
        ]
        for label, extra_fm, body_line in agent_cases:
            with self.subTest(scope="agent", pattern=label):
                with tempfile.TemporaryDirectory() as tmpdir:
                    root = Path(tmpdir)
                    (root / "plugin.json").write_text(
                        json.dumps({"$schema": "https://antigravity.google/schemas/v1/plugin.json", "name": "agy-matt", "logo": "icon.png"}),
                        encoding="utf-8",
                    )
                    (root / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">IIBB", 256, 256, 8, 6) + b"\x00" * 10)
                    adir = root / "agents"
                    adir.mkdir(parents=True)
                    agent_file = adir / "demo-agent.md"
                    agent_file.write_text(
                        f"---\nname: demo-agent\ndescription: Demo agent\nmodel: inherit\n{extra_fm}tools:\n  - read_file\n---\n{body_line}\n",
                        encoding="utf-8",
                    )
                    errs = fm_validator.validate_agent(agent_file)
                    self.assertTrue(
                        any(e.category in ("POLYGLOT_HYGIENE_VIOLATION", "AGENT_ILLEGAL_FRONTMATTER_KEY") for e in errs),
                        f"Expected [ERR-POLY-02] error for agent '{label}', got: {errs}",
                    )
                    proc = subprocess.run(
                        [sys.executable, str(verify_py), "--root", str(root), "--no-color"],
                        capture_output=True,
                        text=True,
                        timeout=15.0,
                    )
                    self.assertNotEqual(proc.returncode, 0, f"Expected non-zero CLI exit for agent drift '{label}'")
                    self.assertIn("demo-agent.md", proc.stdout + proc.stderr)


class TestUpstreamShapingAndRuleGuardrails(unittest.TestCase):
    """[ERR-UPSTR-01] [EDGE-UPSTR-01] Verifies rules/AGENTS.md minimal guardrails, <= 7,000 B cap, and skill reference integrity."""

    def test_err_upstr_01_rejects_rules_overflow_and_broken_to_spec_reference_link(self) -> None:
        """[ERR-UPSTR-01] Integrity validator rejects rules/AGENTS.md > 7,000 UTF-8 bytes and broken to-spec reference links."""
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        mv = ManifestValidator()
        liv = LinkIntegrityValidator()

        # (a) Synthetic rules/AGENTS.md > 7,000 UTF-8 bytes triggers RULE_SIZE_LIMIT_EXCEEDED and CLI exit 1
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "plugin.json").write_text(
                json.dumps({"$schema": "https://antigravity.google/schemas/v1/plugin.json", "name": "agy-matt", "logo": "icon.png"}),
                encoding="utf-8",
            )
            (root / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">IIBB", 256, 256, 8, 6) + b"\x00" * 10)
            rules_dir = root / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "AGENTS.md").write_bytes(b"x" * 7001)

            _, rule_errs = mv.validate_rules(rules_dir)
            self.assertTrue(any(e.category == "RULE_SIZE_LIMIT_EXCEEDED" for e in rule_errs))
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", str(root), "--no-color"],
                capture_output=True,
                text=True,
                timeout=15.0,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("RULE_SIZE_LIMIT_EXCEEDED", proc.stdout + proc.stderr)

        # (b) Synthetic skills/to-spec/SKILL.md with broken relative link to references/ fails LinkIntegrityValidator and CLI exit 1
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "plugin.json").write_text(
                json.dumps({"$schema": "https://antigravity.google/schemas/v1/plugin.json", "name": "agy-matt", "logo": "icon.png"}),
                encoding="utf-8",
            )
            (root / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">IIBB", 256, 256, 8, 6) + b"\x00" * 10)
            rules_dir = root / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "AGENTS.md").write_text("# Universal Rules\nClean.\n", encoding="utf-8")
            to_spec_dir = root / "skills" / "to-spec"
            to_spec_dir.mkdir(parents=True)
            (to_spec_dir / "SKILL.md").write_text(
                "---\nname: to-spec\ndescription: Synthesize specs. Use when synthesizing specifications.\n---\n"
                "# To-Spec\nSee [Broken Guide](./references/nonexistent-guide.md).\n",
                encoding="utf-8",
            )

            _, _, link_errs = liv.validate_all(root)
            self.assertTrue(any(e.category == "BROKEN_INTERNAL_LINK" and e.file_path.name == "SKILL.md" for e in link_errs))
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", str(root), "--no-color"],
                capture_output=True,
                text=True,
                timeout=15.0,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("BROKEN_INTERNAL_LINK", proc.stdout + proc.stderr)

    def test_edge_upstr_01_rules_agents_guardrails_and_byte_budget(self) -> None:
        """[EDGE-UPSTR-01] rules/AGENTS.md carries Failed-Reviewer Guard & Assumption Lifecycle Tagging within <= 7,000 UTF-8 bytes."""
        agents_path = REPO_ROOT / "rules" / "AGENTS.md"
        agents_bytes = agents_path.read_bytes()
        self.assertLessEqual(len(agents_bytes), 7000, f"rules/AGENTS.md is {len(agents_bytes)} bytes (> 7000)")

        agents_text = agents_bytes.decode("utf-8")
        for token in (
            "Failed-Reviewer Guard",
            "NOT_RUN",
            "Assumption Lifecycle Tagging",
            "[⚠️ UNVERIFIED]",
            "[⏳ ACK]",
        ):
            self.assertIn(token, agents_text, f"Missing [EDGE-UPSTR-01] guardrail token '{token}' in rules/AGENTS.md")

        _, rule_errors = ManifestValidator().validate_rules(REPO_ROOT / "rules")
        self.assertEqual(rule_errors, [], f"Expected 0 rule errors on live rules/, got: {[e.format() for e in rule_errors]}")


class TestModelModeGuidanceAndSpawnerFreeze(unittest.TestCase):
    """[MODEL-GUIDE-01] [MODEL-GUIDE-02] [ERR-MODEL-GUIDE-01] [ERR-MODEL-GUIDE-02] [EDGE-MODEL-GUIDE-01] [SPAWN-FREEZE-01]"""

    def test_model_guide_01_centralized_model_mode_and_swarm_fit_matrix(self) -> None:
        """[MODEL-GUIDE-01] ask-matt contrasts Orchestrator Mode vs Single Strong Model + Dynamic Model Tiering."""
        ask_matt = (REPO_ROOT / "skills" / "ask-matt" / "SKILL.md").read_text(encoding="utf-8")

        for token in (
            "Antigravity Orchestrator Mode",
            "/implement",
            "/implement --direct",
            "/lite",
            "/diagnosing-bugs",
            "Single Strong Model",
            "Work-Type Dynamic Model Tiering",
            "/swarm",
            "fresh tab",
            "Neon",
            "Hydrogen",
            "{Neon, Hydrogen}",
            "Carbon",
            "Sonnet",
            "Opus",
            "/grill-with-docs",
            "/to-spec",
            "/to-tickets",
            "/code-review",
            "/security-audit",
            'swarm{action: "add"}',
            'swarm{action: "models"}',
            'swarm{action: "model"}',
            "inherit",
            "High-Risk",
            "@verifier",
            "Multi-Phase `/swarm` Fit Matrix",
            "High-Value `/swarm` Fits",
            "Avoid `/swarm`",
        ):
            self.assertIn(token, ask_matt, f"Missing [MODEL-GUIDE-01] token {token!r} in skills/ask-matt/SKILL.md")

    def test_model_guide_02_zero_rule_bloat_inherit_agents_and_valid_links(self) -> None:
        """[MODEL-GUIDE-02] rules/AGENTS.md <= 7,000 B, all 8 agents inherit, and skill byte/link checks pass."""
        mv = ManifestValidator()
        fv = FrontmatterValidator()
        liv = LinkIntegrityValidator()

        rules_bytes = (REPO_ROOT / "rules" / "AGENTS.md").read_bytes()
        self.assertLessEqual(len(rules_bytes), 7000)
        rule_len, rule_errs = mv.validate_rule_size_limit(REPO_ROOT)
        self.assertLessEqual(rule_len, 7000)
        self.assertEqual(rule_errs, [])

        agent_files = sorted((REPO_ROOT / "agents").glob("*.md"))
        self.assertEqual(len(agent_files), 8)
        for af in agent_files:
            data = parse_frontmatter(af.read_text(encoding="utf-8"))
            self.assertEqual(data.get("model"), "inherit", f"{af.name} must remain model: inherit")
            self.assertEqual(fv.validate_agent(af), [])

        for rel in ("skills/ask-matt/SKILL.md", "skills/to-tickets/SKILL.md", "skills/implement-spawn/SKILL.md"):
            skill_path = REPO_ROOT / rel
            self.assertLessEqual(len(skill_path.read_bytes()), 24000, f"{rel} exceeds 24,000 UTF-8 bytes")
            self.assertEqual(fv.validate_skill(skill_path), [])

        _, _, link_errs = liv.validate_all(REPO_ROOT)
        self.assertEqual(link_errs, [], f"Expected 0 link errors, got: {[e.format() for e in link_errs]}")

    def test_err_model_guide_01_rejects_pinned_agent_model_and_rules_overflow(self) -> None:
        """[ERR-MODEL-GUIDE-01] Non-inherit spec-implementer or >7000B rules/AGENTS.md fails with exit 1."""
        verify_py = REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"
        fv = FrontmatterValidator()
        mv = ManifestValidator()

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "plugin.json").write_text(
                json.dumps({"$schema": "https://antigravity.google/schemas/v1/plugin.json", "name": "agy-matt", "logo": "icon.png"}),
                encoding="utf-8",
            )
            (root / "icon.png").write_bytes(
                b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">IIBB", 256, 256, 8, 6) + b"\x00" * 10
            )
            rules_dir = root / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "AGENTS.md").write_text("# Universal Rules\nClean.\n", encoding="utf-8")
            agents_dir = root / "agents"
            agents_dir.mkdir(parents=True)
            spec_impl = agents_dir / "spec-implementer.md"
            spec_impl.write_text(
                "---\nname: spec-implementer\ndescription: Test implementer\nmodel: pro\ntools:\n  - read_file\n---\n# Prompt\n",
                encoding="utf-8",
            )

            agent_errs = fv.validate_agent(spec_impl)
            self.assertTrue(any(e.category == "AGENT_MODEL_POLICY_VIOLATION" for e in agent_errs))
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", str(root), "--no-color"],
                capture_output=True,
                text=True,
                timeout=15.0,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("AGENT_MODEL_POLICY_VIOLATION", proc.stdout + proc.stderr)

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "plugin.json").write_text(
                json.dumps({"$schema": "https://antigravity.google/schemas/v1/plugin.json", "name": "agy-matt", "logo": "icon.png"}),
                encoding="utf-8",
            )
            (root / "icon.png").write_bytes(
                b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">IIBB", 256, 256, 8, 6) + b"\x00" * 10
            )
            rules_dir = root / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "AGENTS.md").write_bytes(b"r" * 7001)

            _, size_errs = mv.validate_rule_size_limit(root)
            self.assertTrue(any(e.category == "RULE_SIZE_LIMIT_EXCEEDED" for e in size_errs))
            proc = subprocess.run(
                [sys.executable, str(verify_py), "--root", str(root), "--no-color"],
                capture_output=True,
                text=True,
                timeout=15.0,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("RULE_SIZE_LIMIT_EXCEEDED", proc.stdout + proc.stderr)

    def test_edge_model_guide_01_dynamic_swarm_models_and_zero_hardcoded_vendor_ids(self) -> None:
        """[EDGE-MODEL-GUIDE-01] [ERR-MODEL-GUIDE-02] Dynamic {Neon, Hydrogen} tiering, exclusion, safe inherit fallback, no Orchestrator for /swarm, and zero vendor slugs."""
        ask_matt = (REPO_ROOT / "skills" / "ask-matt" / "SKILL.md").read_text(encoding="utf-8")
        starter = (REPO_ROOT / "skills" / "ask-matt" / "references" / "STARTER-PROMPTS.md").read_text(encoding="utf-8")
        to_tickets = (REPO_ROOT / "skills" / "to-tickets" / "SKILL.md").read_text(encoding="utf-8")
        cockpit = (REPO_ROOT / "skills" / "to-tickets" / "references" / "command-center-routing-and-cockpit.md").read_text(encoding="utf-8")
        playbook = (REPO_ROOT / "skills" / "to-tickets" / "references" / "swarm-dag-playbook.md").read_text(encoding="utf-8")
        implement_spawn = (REPO_ROOT / "skills" / "implement-spawn" / "SKILL.md").read_text(encoding="utf-8")

        self.assertIn('swarm{action: "models"}', ask_matt)
        self.assertIn('swarm{action: "model"}', ask_matt)
        self.assertIn("{Neon, Hydrogen}", ask_matt)
        self.assertRegex(ask_matt, r"omitting\s+`model`\s*\(`inherit`\)")
        self.assertRegex(ask_matt, r"(?is)exclud(?:e|ing)[^.\n]*Carbon[^.\n]*Sonnet[^.\n]*Opus")
        self.assertRegex(ask_matt, r"(?is)(?:never|avoid|not)[^.\n]*Orchestrator Mode[^.\n]*/swarm")
        self.assertNotRegex(ask_matt, r"(?is)Recommended for[^.\n]*/swarm[^.\n]*Orchestrator Mode")

        forbidden_ids = (
            "gemini-2",
            "gemini-3",
            "gemini-4",
            "claude-3",
            "claude-4",
            "gpt-4",
            "gpt-5",
            'Model: "pro"',
            "--model=flash",
        )
        targets = [
            ("skills/ask-matt/SKILL.md", ask_matt),
            ("skills/ask-matt/references/STARTER-PROMPTS.md", starter),
            ("skills/to-tickets/SKILL.md", to_tickets),
            ("skills/to-tickets/references/command-center-routing-and-cockpit.md", cockpit),
            ("skills/to-tickets/references/swarm-dag-playbook.md", playbook),
            ("skills/implement-spawn/SKILL.md", implement_spawn),
        ]
        for af in sorted((REPO_ROOT / "agents").glob("*.md")):
            targets.append((f"agents/{af.name}", af.read_text(encoding="utf-8")))

        for label, text in targets:
            for forbidden in forbidden_ids:
                self.assertNotIn(forbidden, text, f"Forbidden hardcoded model token {forbidden!r} in {label}")

    def test_spawn_freeze_01_maintenance_only_fallback_and_preserved_constraints(self) -> None:
        """[SPAWN-FREEZE-01] Both ask-matt and implement-spawn classify /implement-spawn as maintenance-only fallback."""
        ask_matt = (REPO_ROOT / "skills" / "ask-matt" / "SKILL.md").read_text(encoding="utf-8")
        implement_spawn = (REPO_ROOT / "skills" / "implement-spawn" / "SKILL.md").read_text(encoding="utf-8")

        for label, text in (("skills/ask-matt/SKILL.md", ask_matt), ("skills/implement-spawn/SKILL.md", implement_spawn)):
            lowered = text.lower()
            self.assertIn("maintenance-only fallback", lowered, f"Missing maintenance-only fallback in {label}")
            self.assertIn("bugfixes only", lowered, f"Missing bugfixes only in {label}")
            self.assertIn("zero new parallel-orchestration features", lowered, f"Missing feature freeze phrase in {label}")
            self.assertIn("> 8", text, f"Missing > 8 ticket threshold in {label}")
            self.assertIn("--frontier --auto", text, f"Missing --frontier --auto in {label}")
            self.assertIn("Lazy Verifier Activation", text, f"Missing Lazy Verifier Activation in {label}")
            self.assertIn("run_workflow", text, f"Missing run_workflow constraint in {label}")
            self.assertIn("parallel()", text, f"Missing parallel() failure constraint in {label}")

        self.assertIn("Unified In-Process Auto-Watch", implement_spawn)
        self.assertIn("Native Progress Telemetry", ask_matt)
        self.assertIn("--direct", ask_matt)
        self.assertIn("`swarm-dag-playbook.md`", ask_matt)
        self.assertNotRegex(ask_matt, r"\[[^\]]*\]\([^)]*swarm-dag-playbook\.md[^)]*\)")
        self.assertNotRegex(implement_spawn, r"\[[^\]]*\]\([^)]*swarm-dag-playbook\.md[^)]*\)")


class TestDualHandoffWiringAndArchitectureSync(unittest.TestCase):
    """Structural, navigation, link, and parity tests for Dual Handoff, Dynamic Tiering, and Architecture Sync."""

    @staticmethod
    def _extract_four_backtick_swarm_block_and_tip(text: str) -> tuple[str, str]:
        pattern = re.compile(r"^([ \t]*)````[^\n]*\n(.*?)^\1````", flags=re.DOTALL | re.MULTILINE)
        for match in pattern.finditer(text):
            dedented = textwrap.dedent(match.group(2)).strip()
            if dedented.startswith("/swarm") or "\n/swarm\n" in dedented:
                prefix_lines = [ln.strip() for ln in text[: match.start()].splitlines() if ln.strip()]
                tip_line = prefix_lines[-1] if prefix_lines else ""
                return tip_line, dedented
        return "", ""

    @classmethod
    def _extract_four_backtick_swarm_block(cls, text: str) -> str:
        _, block = cls._extract_four_backtick_swarm_block_and_tip(text)
        return block

    @staticmethod
    def _audit_swarm_handoff_parity(docs: dict[str, str]) -> list[str]:
        """Return validation errors if tip placement, fence parity, stale directives, or vendor slugs fail."""
        errors: list[str] = []
        forbidden_inside_fence = (
            "omitting model so workers inherit",
            "omitting `model` so workers `inherit`",
            "/code-review --fix",
            "/implement-spawn",
            "fresh tab",
            "Single Strong Model",
            "Orchestrator Mode",
            "Model-Picker Tip",
        )
        forbidden_vendor_slugs = (
            "gemini-2",
            "gemini-3",
            "gemini-4",
            "claude-3",
            "claude-4",
            "gpt-4",
            "gpt-5",
            'Model: "pro"',
            "--model=flash",
        )
        tips: dict[str, str] = {}
        blocks: dict[str, str] = {}
        for name, content in docs.items():
            for slug in forbidden_vendor_slugs:
                if slug in content:
                    errors.append(f"HARDCODED_VENDOR_SLUG:{name}:{slug}")
            tip, block = TestDualHandoffWiringAndArchitectureSync._extract_four_backtick_swarm_block_and_tip(content)
            if not block:
                errors.append(f"MISSING_SWARM_BLOCK:{name}")
                continue
            tips[name] = tip
            blocks[name] = block
            if not tip or "Model-Picker Tip" not in tip or "fresh tab" not in tip or "Neon" not in tip or "Orchestrator Mode" not in tip:
                errors.append(f"MISSING_OR_INVALID_PRE_FENCE_TIP:{name}:{tip!r}")
            for token in forbidden_inside_fence:
                if token in block:
                    errors.append(f"FORBIDDEN_INSIDE_FENCE:{name}:{token}")

        unique_blocks = set(blocks.values())
        if len(unique_blocks) > 1:
            errors.append("SWARM_BLOCK_PARITY_MISMATCH")
        unique_tips = set(tips.values())
        if len(unique_tips) > 1:
            errors.append("PRE_FENCE_TIP_PARITY_MISMATCH")
        return errors

    def test_dual_eng_01_02_to_tickets_navigation_and_links(self) -> None:
        """[DUAL-ENG-01] [DUAL-ENG-02] Verified navigation, backlinks, byte caps, and relative links."""
        fv = FrontmatterValidator()
        liv = LinkIntegrityValidator()

        to_tickets_skill = REPO_ROOT / "skills" / "to-tickets" / "SKILL.md"
        self.assertLessEqual(len(to_tickets_skill.read_bytes()), 24000)
        self.assertEqual(fv.validate_skill(to_tickets_skill), [])
        self.assertEqual(fv.validate_skill_reference_navigation(to_tickets_skill), [])

        _, _, link_errs = liv.validate_all(REPO_ROOT)
        self.assertEqual(link_errs, [], f"Expected 0 link errors, got: {[e.format() for e in link_errs]}")

        to_tickets_text = to_tickets_skill.read_text(encoding="utf-8")
        cockpit_text = (REPO_ROOT / "skills" / "to-tickets" / "references" / "command-center-routing-and-cockpit.md").read_text(encoding="utf-8")
        starter_text = (REPO_ROOT / "skills" / "ask-matt" / "references" / "STARTER-PROMPTS.md").read_text(encoding="utf-8")

        self.assertIn("swarm-dag-playbook.md)", to_tickets_text)
        self.assertIn("command-center-routing-and-cockpit.md)", to_tickets_text)
        self.assertIn("../ask-matt/SKILL.md)", to_tickets_text)

        self.assertIn("(../SKILL.md)", cockpit_text)
        self.assertIn("(./swarm-dag-playbook.md)", cockpit_text)
        self.assertIn("(../../ask-matt/SKILL.md)", cockpit_text)

        self.assertIn("(../SKILL.md)", starter_text)
        self.assertIn("(../../to-tickets/references/swarm-dag-playbook.md)", starter_text)

        for label, text in (
            ("skills/to-tickets/SKILL.md", to_tickets_text),
            ("skills/to-tickets/references/command-center-routing-and-cockpit.md", cockpit_text),
        ):
            self.assertIn("Lazy Verifier Activation", text, f"Missing Lazy Verifier Activation in {label}")
            self.assertIn("run_workflow", text, f"Missing run_workflow scope in {label}")
            self.assertIn("parallel()", text, f"Missing parallel() cancellation constraint in {label}")
            self.assertIn("maintenance-only fallback", text.lower(), f"Missing maintenance-only fallback in {label}")

    def test_dual_handoff_01_standardized_four_backtick_swarm_block_parity(self) -> None:
        """[DUAL-HANDOFF-01] [EDGE-DUAL-HANDOFF-01] Pre-fence tip and 4-backtick /swarm block match across all 3 docs."""
        paths = (
            REPO_ROOT / "skills" / "to-tickets" / "SKILL.md",
            REPO_ROOT / "skills" / "to-tickets" / "references" / "command-center-routing-and-cockpit.md",
            REPO_ROOT / "skills" / "ask-matt" / "references" / "STARTER-PROMPTS.md",
        )
        docs = {p.name: p.read_text(encoding="utf-8") for p in paths}
        parity_errors = self._audit_swarm_handoff_parity(docs)
        self.assertEqual(parity_errors, [], f"Dual Handoff parity audit failed: {parity_errors}")

        for name, text in docs.items():
            tip, block = self._extract_four_backtick_swarm_block_and_tip(text)
            self.assertTrue(tip, f"Missing pre-fence tip line in {name}")
            self.assertTrue(block, f"Missing 4-backtick /swarm starter block in {name}")
            for required in (
                "<feature-slug>",
                ".scratch/<slug>/task-graph.md",
                ".agents/plugins/agy-matt/skills/to-tickets/references/swarm-dag-playbook.md",
                ".agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>",
                'swarm{action: "models"}',
                "{Neon, Hydrogen}",
                "Carbon",
                "Sonnet",
                "Opus",
                'swarm{action: "model"}',
                "Hydrogen",
                "Neon",
                "Lazy Verifier Activation",
                "DAG_COMPLETE",
                "Command Center",
            ):
                self.assertIn(required, block, f"Missing {required!r} inside /swarm starter block of {name}")

        to_tickets_text = docs["SKILL.md"]
        self.assertIn("**Model Tier:**", to_tickets_text)
        self.assertIn("fast | strong", to_tickets_text)
        self.assertIn("/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md", to_tickets_text)
        self.assertIn("suppress", to_tickets_text.lower())

    def test_err_dual_handoff_02_parity_anti_leakage_and_slug_rejection(self) -> None:
        """[ERR-DUAL-HANDOFF-02] Rejects fence drift, tip leakage inside fence, stale directives, and vendor slugs."""
        valid_tip = '> **Model-Picker Tip:** Open a **fresh tab** on a **Single Strong Model (`Neon`)** (never inside Command Center or Antigravity Orchestrator Mode—worker tiering across `{Neon, Hydrogen}` is handled dynamically by the playbook).'
        valid_block = "/swarm\nFeature: <feature-slug>\n1. Use `{Neon, Hydrogen}`."
        base_doc = f"{valid_tip}\n````markdown\n{valid_block}\n````\n"

        # 1. Cross-doc divergence
        drifted_doc = f"{valid_tip}\n````markdown\n{valid_block}\nExtra line\n````\n"
        self.assertIn("SWARM_BLOCK_PARITY_MISMATCH", self._audit_swarm_handoff_parity({"a": base_doc, "b": drifted_doc}))

        # 2. Tip prose leakage inside 4-backtick fence
        leaked_doc = f"{valid_tip}\n````markdown\n/swarm\nOpen a fresh tab on Single Strong Model.\n````\n"
        errs_leaked = self._audit_swarm_handoff_parity({"a": leaked_doc})
        self.assertTrue(any(e.startswith("FORBIDDEN_INSIDE_FENCE:a:fresh tab") for e in errs_leaked))

        # 3. Stale directives inside /swarm block
        stale_doc = f"{valid_tip}\n````markdown\n/swarm\nSpawn workers omitting model so workers inherit, then emit /code-review --fix.\n````\n"
        errs_stale = self._audit_swarm_handoff_parity({"a": stale_doc})
        self.assertTrue(any("omitting model so workers inherit" in e for e in errs_stale))
        self.assertTrue(any("/code-review --fix" in e for e in errs_stale))

        # 4. Hardcoded vendor slug
        slug_doc = f"{valid_tip}\n````markdown\n/swarm\nUse gemini-4 here.\n````\n"
        errs_slug = self._audit_swarm_handoff_parity({"a": slug_doc})
        self.assertIn("HARDCODED_VENDOR_SLUG:a:gemini-4", errs_slug)

    def test_err_dual_eng_01_navigation_backlink_anchor_and_line_ceiling(self) -> None:
        """[ERR-DUAL-ENG-01] Rejects missing backlink, heading anchor collision, and >250-line primary skills."""
        fv = FrontmatterValidator()

        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "skills" / "to-tickets"
            refs_dir = skill_dir / "references"
            refs_dir.mkdir(parents=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text(
                (REPO_ROOT / "skills" / "to-tickets" / "SKILL.md").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            playbook = refs_dir / "swarm-dag-playbook.md"
            playbook.write_text("# Playbook Without Backlink\n\nNo parent link here.\n", encoding="utf-8")
            errs = fv.validate_skill_reference_navigation(skill_file)
            self.assertTrue(
                any(e.category == "MISSING_BACKLINK" and e.file_path.name == "swarm-dag-playbook.md" for e in errs),
                f"Expected MISSING_BACKLINK, got: {errs}",
            )

            playbook.write_text("# Playbook\n\n[Back](../SKILL.md)\n\n## Core Invariants\n\nCollision.\n", encoding="utf-8")
            errs_col = fv.validate_skill_reference_navigation(skill_file)
            self.assertTrue(
                any(e.category == "ANCHOR_COLLISION" and e.file_path.name == "swarm-dag-playbook.md" for e in errs_col),
                f"Expected ANCHOR_COLLISION, got: {errs_col}",
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            for primary in ("implement", "diagnosing-bugs"):
                p_dir = Path(tmpdir) / "skills" / primary
                p_dir.mkdir(parents=True)
                p_file = p_dir / "SKILL.md"
                base_text = (REPO_ROOT / "skills" / primary / "SKILL.md").read_text(encoding="utf-8")
                padded = base_text + ("\n<!-- line -->" * 260)
                p_file.write_text(padded, encoding="utf-8")
                errs_line = fv.validate_skill(p_file)
                self.assertTrue(
                    any(e.category == "SKILL_LINE_COUNT_EXCEEDED" for e in errs_line),
                    f"Expected SKILL_LINE_COUNT_EXCEEDED for {primary}, got: {errs_line}",
                )

    def test_err_dual_handoff_01_broken_link_and_anchor_in_handoff_docs(self) -> None:
        """[ERR-DUAL-HANDOFF-01] LinkIntegrityValidator emits BROKEN_INTERNAL_LINK and BROKEN_ANCHOR with file/line."""
        liv = LinkIntegrityValidator()

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "skills" / "to-tickets" / "references").mkdir(parents=True)
            (root / "skills" / "ask-matt" / "references").mkdir(parents=True)

            (root / "skills" / "to-tickets" / "SKILL.md").write_text("# To-Tickets\n", encoding="utf-8")
            (root / "skills" / "ask-matt" / "SKILL.md").write_text("# Ask Matt\n", encoding="utf-8")
            cockpit = root / "skills" / "to-tickets" / "references" / "command-center-routing-and-cockpit.md"
            cockpit.write_text("# Cockpit\n\n[Back](../SKILL.md#nonexistent-anchor)\n", encoding="utf-8")
            starter = root / "skills" / "ask-matt" / "references" / "STARTER-PROMPTS.md"
            starter.write_text("# Starter\n\n[Missing](./does-not-exist.md)\n", encoding="utf-8")

            _, _, errs = liv.validate_all(root)
            self.assertTrue(
                any(e.category == "BROKEN_ANCHOR" and e.file_path.name == "command-center-routing-and-cockpit.md" and e.line == 3 for e in errs),
                f"Expected BROKEN_ANCHOR at line 3, got: {[e.format() for e in errs]}",
            )
            self.assertTrue(
                any(e.category == "BROKEN_INTERNAL_LINK" and e.file_path.name == "STARTER-PROMPTS.md" and e.line == 3 for e in errs),
                f"Expected BROKEN_INTERNAL_LINK at line 3, got: {[e.format() for e in errs]}",
            )

    def test_err_model_guide_01_agent_inherit_and_rule_size_live_and_negative(self) -> None:
        """[ERR-MODEL-GUIDE-01] Live agents inherit, live rules/AGENTS.md <= 7000B, and violations fail cleanly."""
        fv = FrontmatterValidator()
        mv = ManifestValidator()

        for af in sorted((REPO_ROOT / "agents").glob("*.md")):
            self.assertEqual(fv.validate_agent(af), [], f"Live agent failed validation: {af.name}")

        rule_bytes, rule_errs = mv.validate_rule_size_limit(REPO_ROOT)
        self.assertLessEqual(rule_bytes, 7000)
        self.assertEqual(rule_errs, [])

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "agents").mkdir()
            (root / "rules").mkdir()
            bad_agent = root / "agents" / "code-reviewer.md"
            bad_agent.write_text("---\nname: code-reviewer\ndescription: Reviewer\nmodel: flash\n---\n# Prompt\n", encoding="utf-8")
            self.assertTrue(any(e.category == "AGENT_MODEL_POLICY_VIOLATION" for e in fv.validate_agent(bad_agent)))

            (root / "rules" / "AGENTS.md").write_bytes(b"x" * 7001)
            _, size_errs = mv.validate_rule_size_limit(root)
            self.assertTrue(any(e.category == "RULE_SIZE_LIMIT_EXCEEDED" for e in size_errs))

    def test_architecture_and_project_state_track_70_and_71_sync(self) -> None:
        """[SPAWN-FREEZE-01] ARCHITECTURE.md and PROJECT_STATE.md reflect Track 70, Track 71, ADR 0065/0066, and spawner freeze."""
        arch = (REPO_ROOT / "ARCHITECTURE.md").read_text(encoding="utf-8")
        state = (REPO_ROOT / "PROJECT_STATE.md").read_text(encoding="utf-8")
        adr_count = len(list((REPO_ROOT / "docs" / "adr").glob("*.md")))

        self.assertIn("swarm-dag-playbook.md", arch)
        self.assertIn("maintenance-only fallback", arch.lower())
        self.assertIn("skills/ask-matt/SKILL.md", arch)
        self.assertIn("{Neon, Hydrogen}", arch)
        self.assertIn('swarm{action: "model"}', arch)
        self.assertIn("0066", arch)

        self.assertIn(f"ADRs (`{adr_count}` records:", state)
        self.assertIn("Track 70", state)
        self.assertIn("Track 71", state)
        self.assertIn("dag-aware-native-swarm", state)
        self.assertIn("swarm-dynamic-model-tiering", state)
        self.assertIn("0065", state)
        self.assertIn("0066", state)
        self.assertIn("maintenance-only", state.lower())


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
