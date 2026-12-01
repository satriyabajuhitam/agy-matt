#!/usr/bin/env python3
"""
Comprehensive Polyglot Automation Test Suite and Regression Verification.

Validates the full polyglot engineering automation surface:
- [CASCADE-05]: scripts/codemod.sh dry-run mode diff inspection and guaranteed rollback.
- [INTEG-POLY-03]: Referential integrity of internal polyglot documentation links
  (docs/adr/0045-*.md, rules/polyglot-standards.md, and polyglot glossary anchors).
- Runner auto-detection and 4-tier compiler cascade rollback behavior on failure.
- Zero-dependency Python AST transformer execution (<2s deterministic mutation).
- Scenario factory fixture sequence isolation and topological database seeder sorting.
- Plugin integrity verification asserting exit code 0 on ./scripts/verify-plugin-integrity.sh.

Ticket: 11 (Track 6 / Polyglot Standards & AST Automation)
"""

from __future__ import annotations

import ast
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Type

REPO_ROOT = Path(__file__).resolve().parent.parent

# Register scenario resources in sys.path for factory_template imports
SCENARIO_RESOURCES_DIR = REPO_ROOT / "skills" / "scenario" / "resources"
if str(SCENARIO_RESOURCES_DIR) not in sys.path:
    sys.path.insert(0, str(SCENARIO_RESOURCES_DIR))

# Register scripts.internal in sys.path for verify_integrity imports
INTERNAL_SCRIPTS_DIR = REPO_ROOT / "scripts" / "internal"
if str(INTERNAL_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(INTERNAL_SCRIPTS_DIR))

try:
    from scripts.internal.verify_integrity import LinkIntegrityValidator, ValidationError
except ImportError:
    from verify_integrity import LinkIntegrityValidator, ValidationError  # type: ignore[import-not-found,no-redef]

from factory_template import (  # type: ignore[import-not-found]
    TopologicalPlan,
    TopologicalSortError,
    reset_sequences,
    sequence,
    topological_sort_models,
)

try:
    from sqlalchemy import ForeignKey, Integer, String
    from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
    HAS_SQLALCHEMY = True
except ImportError:
    HAS_SQLALCHEMY = False


class TestPolyglotAutomation(unittest.TestCase):
    """Authoritative test suite for polyglot automation, rollback guarantees, and referential integrity."""

    def setUp(self) -> None:
        self.repo_root = REPO_ROOT
        self.codemod_script = self.repo_root / "scripts" / "codemod.sh"
        self.transformer_script = self.repo_root / "skills" / "codemod" / "resources" / "python-ast-transformer.py"
        self.factory_template = self.repo_root / "skills" / "scenario" / "resources" / "factory_template.py"
        self.verify_script = self.repo_root / "scripts" / "verify-plugin-integrity.sh"
        self.validator = LinkIntegrityValidator()

    def _setup_git_repo(self, repo_dir: Path) -> None:
        """Initializes a clean Git repository in a temporary directory for isolated rollback testing."""
        subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Polyglot Tester"], cwd=str(repo_dir), check=True)
        subprocess.run(["git", "config", "user.email", "tester@example.com"], cwd=str(repo_dir), check=True)

        sample_file = repo_dir / "sample.py"
        sample_file.write_text("def initial_handler() -> str:\n    return 'initial_value'\n", encoding="utf-8")

        subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(repo_dir), check=True, capture_output=True)

    # -------------------------------------------------------------------------
    # Scenario: [CASCADE-05] Dry-run mode diff inspection and guaranteed rollback
    # -------------------------------------------------------------------------

    def test_polyglot_cascade_05_dry_run_mode_diff_and_guaranteed_rollback(self) -> None:
        """[CASCADE-05]: Executes transform in dry-run mode, displays diff --stat, and rolls back cleanly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            sample_file = repo_dir / "sample.py"
            initial_content = sample_file.read_text(encoding="utf-8")

            # Create a transformer script that modifies sample.py and creates an untracked file
            transformer = repo_dir / "transform.py"
            transformer.write_text(
                "from pathlib import Path\n"
                "p = Path('sample.py')\n"
                "p.write_text(p.read_text().replace('initial_value', 'dry_run_preview_value'))\n"
                "untracked = Path('untracked_preview.tmp')\n"
                "untracked.write_text('temporary preview artifact\\n')\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: add transformer"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.codemod_script),
                    "--script",
                    str(transformer),
                    "--dry-run",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )

            # Exit code must be 0 for dry-run
            self.assertEqual(res.returncode, 0, f"Expected dry-run exit 0, got {res.returncode}. Stderr: {res.stderr}")

            # Dry-run headers and preview diff must be presented
            self.assertIn("[DRY-RUN] Codemod preview changes:", res.stdout)
            self.assertIn("sample.py", res.stdout)
            self.assertIn("[DRY-RUN] Rolling back changes to preserve clean working tree...", res.stdout)
            self.assertIn("[DRY-RUN] Working tree clean.", res.stdout)

            # Assert target file was cleanly rolled back to its exact initial content
            restored_content = sample_file.read_text(encoding="utf-8")
            self.assertEqual(restored_content, initial_content, "Target file was not reverted by dry-run rollback")

            # Assert untracked artifacts were purged by git clean -fd
            untracked_file = repo_dir / "untracked_preview.tmp"
            self.assertFalse(untracked_file.exists(), "Untracked artifact was not wiped out by dry-run git clean -fd")

            # Assert git working tree is completely clean
            status_res = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(status_res.stdout.strip(), "", "Working tree was left dirty after dry-run invocation")

    def test_polyglot_cascade_05_dry_run_verbose_diff_preview(self) -> None:
        """[CASCADE-05]: In verbose mode, dry-run prints detailed git diff chunk before guaranteed rollback."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            sample_file = repo_dir / "sample.py"
            initial_content = sample_file.read_text(encoding="utf-8")

            transformer = repo_dir / "transform.py"
            transformer.write_text(
                "from pathlib import Path\n"
                "p = Path('sample.py')\n"
                "p.write_text(p.read_text().replace('initial_value', 'verbose_preview_diff_token'))\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: add transformer"], cwd=str(repo_dir), check=True, capture_output=True)

            res = subprocess.run(
                [
                    str(self.codemod_script),
                    "--script",
                    str(transformer),
                    "--dry-run",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )

            self.assertEqual(res.returncode, 0, f"Expected verbose dry-run exit 0, got {res.returncode}. Stderr: {res.stderr}")
            self.assertIn("[VERBOSE] [DRY-RUN] Detailed diff preview:", res.stdout)
            self.assertIn("+    return 'verbose_preview_diff_token'", res.stdout)
            self.assertIn("-    return 'initial_value'", res.stdout)
            self.assertIn("[DRY-RUN] Working tree clean.", res.stdout)

            # Verify working tree remains untouched
            self.assertEqual(sample_file.read_text(encoding="utf-8"), initial_content)
            status_res = subprocess.run(["git", "status", "--porcelain"], cwd=str(repo_dir), capture_output=True, text=True, check=True)
            self.assertEqual(status_res.stdout.strip(), "")

    # -------------------------------------------------------------------------
    # Scenario: [INTEG-POLY-03] Referential integrity of internal polyglot documentation links
    # -------------------------------------------------------------------------

    def test_polyglot_integ_poly_03_referential_link_integrity_live_repo(self) -> None:
        """[INTEG-POLY-03]: Validates internal links to ADR 0045, native polyglot rules, and glossary anchors."""
        adr_file = self.repo_root / "docs" / "adr" / "0045-polyglot-quality-standards-and-ast-fixture-automation.md"
        glossary_file = self.repo_root / "GLOSSARY.md"

        self.assertTrue(adr_file.is_file(), f"ADR 0045 file must exist at {adr_file}")
        self.assertTrue(glossary_file.is_file(), f"GLOSSARY.md must exist at {glossary_file}")
        for rule_name in ("python-standards.md", "go-standards.md", "rust-standards.md"):
            rule_file = self.repo_root / "rules" / rule_name
            self.assertTrue(rule_file.is_file(), f"Polyglot rule must exist at {rule_file}")

        _, adr_errors = self.validator.validate_file(adr_file, self.repo_root)
        self.assertEqual(
            adr_errors,
            [],
            f"Expected zero link errors in ADR 0045, got: {[e.format(self.repo_root) for e in adr_errors]}",
        )

    def test_polyglot_integ_poly_03_referential_link_integrity_synthetic(self) -> None:
        """[INTEG-POLY-03]: Detects valid and broken links to ADR 0045, polyglot rules, and glossary anchors."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)

            # Recreate referenced assets
            adr_dir = tmppath / "docs" / "adr"
            adr_dir.mkdir(parents=True)
            adr_doc = adr_dir / "0045-polyglot-quality-standards-and-ast-fixture-automation.md"
            adr_doc.write_text("# ADR 0045: Polyglot Quality Standards\n\n## Context\n\nPolyglot decisions.\n", encoding="utf-8")

            rules_dir = tmppath / "rules"
            rules_dir.mkdir(parents=True)
            rule_doc = rules_dir / "polyglot-standards.md"
            rule_doc.write_text(
                "# Polyglot Standards\n\n"
                "<a id=\"polyglot_standards\"></a>\n"
                "## Python Typing\n\n"
                "Strict mypy typing.\n",
                encoding="utf-8",
            )

            glossary_doc = tmppath / "GLOSSARY.md"
            glossary_doc.write_text("# agy-matt Domain Glossary\n\n## Language\n\nGlossary terms.\n", encoding="utf-8")

            # Document with valid links
            valid_doc = tmppath / "valid.md"
            valid_doc.write_text(
                "# Valid Document\n\n"
                "Referencing [ADR 0045](./docs/adr/0045-polyglot-quality-standards-and-ast-fixture-automation.md).\n"
                "Referencing [ADR Context](./docs/adr/0045-polyglot-quality-standards-and-ast-fixture-automation.md#context).\n"
                "Referencing [Polyglot Rule](./rules/polyglot-standards.md#polyglot_standards).\n"
                "Referencing [Python Heading](./rules/polyglot-standards.md#python-typing).\n"
                "Referencing [Glossary Language](./GLOSSARY.md#language).\n",
                encoding="utf-8",
            )

            files_count, links_count, errors = self.validator.validate_all(tmppath)
            self.assertEqual(errors, [], f"Expected zero errors for valid polyglot links, got: {errors}")
            self.assertGreaterEqual(links_count, 5)

            # Document with broken ADR link, broken rule file link, and broken anchor
            broken_doc = tmppath / "broken.md"
            broken_doc.write_text(
                "# Broken Document\n\n"
                "Line 3: [Missing ADR](./docs/adr/0045-nonexistent-polyglot.md)\n"
                "Line 4: [Missing Rule](./rules/nonexistent-polyglot-rule.md)\n"
                "Line 5: [Missing Anchor](./rules/polyglot-standards.md#nonexistent-anchor)\n",
                encoding="utf-8",
            )

            _, _, broken_errors = self.validator.validate_all(tmppath)
            self.assertEqual(len(broken_errors), 3, f"Expected exactly 3 validation errors, got: {broken_errors}")

            broken_adr_err = next((e for e in broken_errors if "0045-nonexistent-polyglot.md" in e.message), None)
            self.assertIsNotNone(broken_adr_err)
            assert broken_adr_err is not None
            self.assertEqual(broken_adr_err.category, "BROKEN_INTERNAL_LINK")
            self.assertEqual(broken_adr_err.line, 3)

            broken_rule_err = next((e for e in broken_errors if "nonexistent-polyglot-rule.md" in e.message), None)
            self.assertIsNotNone(broken_rule_err)
            assert broken_rule_err is not None
            self.assertEqual(broken_rule_err.category, "BROKEN_INTERNAL_LINK")
            self.assertEqual(broken_rule_err.line, 4)

            broken_anchor_err = next((e for e in broken_errors if "nonexistent-anchor" in e.message), None)
            self.assertIsNotNone(broken_anchor_err)
            assert broken_anchor_err is not None
            self.assertEqual(broken_anchor_err.category, "BROKEN_ANCHOR")
            self.assertEqual(broken_anchor_err.line, 5)

    # -------------------------------------------------------------------------
    # Runner auto-detection and 4-tier compiler cascade rollback behavior
    # -------------------------------------------------------------------------

    def test_polyglot_runner_autodetection_and_compiler_cascade_rollback(self) -> None:
        """Verifies runner auto-detection for Python scripts and 4-tier compiler cascade rollback on failure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            sample_file = repo_dir / "sample.py"
            initial_content = sample_file.read_text(encoding="utf-8")

            # 1. Runner auto-detection: Python script without explicit --runner
            py_transformer = repo_dir / "transform.py"
            py_transformer.write_text(
                "from pathlib import Path\n"
                "p = Path('sample.py')\n"
                "p.write_text(p.read_text().replace('initial_value', 'runner_autodetect_success'))\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: add py transformer"], cwd=str(repo_dir), check=True, capture_output=True)

            res_auto = subprocess.run(
                [
                    str(self.codemod_script),
                    "--script",
                    str(py_transformer),
                    "--compiler-check",
                    "python3 -c 'import sys; sys.exit(0)'",
                    "--verbose",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_auto.returncode, 0, f"Auto-detection run failed: {res_auto.stderr}")
            self.assertIn("python", res_auto.stdout)
            self.assertIn("runner_autodetect_success", sample_file.read_text(encoding="utf-8"))

            # Reset working tree for rollback assertion
            subprocess.run(["git", "checkout", "--", "."], cwd=str(repo_dir), check=True, capture_output=True)
            self.assertEqual(sample_file.read_text(encoding="utf-8"), initial_content)

            # 2. 4-tier compiler cascade failure rollback:
            # When compiler verification fails, changes must be reverted and exit 1 returned.
            failing_compiler_cmd = "sh -c 'echo SYNTAX_OR_TYPE_ERROR_REPORTED >&2; exit 1'"
            res_fail = subprocess.run(
                [
                    str(self.codemod_script),
                    "--script",
                    str(py_transformer),
                    "--compiler-check",
                    failing_compiler_cmd,
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_fail.returncode, 1, "Expected exit code 1 when compiler check fails")
            self.assertIn("[AUTO-ROLLBACK]", res_fail.stderr + res_fail.stdout)
            self.assertIn("SYNTAX_OR_TYPE_ERROR_REPORTED", res_fail.stderr)

            # Verify that sample.py content was restored to clean pre-flight state
            self.assertEqual(sample_file.read_text(encoding="utf-8"), initial_content)
            status_res = subprocess.run(["git", "status", "--porcelain"], cwd=str(repo_dir), capture_output=True, text=True, check=True)
            self.assertEqual(status_res.stdout.strip(), "")

    # -------------------------------------------------------------------------
    # Zero-dependency Python AST transformer execution
    # -------------------------------------------------------------------------

    def test_polyglot_python_ast_transformer_execution(self) -> None:
        """Verifies zero-dependency Python AST transformer execution and deterministic AST refactoring."""
        self.assertTrue(self.transformer_script.is_file(), f"Transformer script missing: {self.transformer_script}")

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            self._setup_git_repo(repo_dir)

            source_file = repo_dir / "service.py"
            source_file.write_text(
                "def legacy_calculate(amount: int) -> int:\n"
                "    return amount * 2\n\n"
                "def process_order(price: int) -> int:\n"
                "    total = legacy_calculate(price)\n"
                "    return total\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: add service.py"], cwd=str(repo_dir), check=True, capture_output=True)

            # Direct invocation of python-ast-transformer.py
            res_ast = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_script),
                    "--target",
                    str(source_file),
                    "--rename-symbol",
                    "legacy_calculate:modern_calculate",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_ast.returncode, 0, f"AST transformer failed: {res_ast.stderr}")

            transformed_content = source_file.read_text(encoding="utf-8")
            self.assertNotIn("legacy_calculate", transformed_content)
            self.assertIn("def modern_calculate(amount: int) -> int:", transformed_content)
            self.assertIn("total = modern_calculate(price)", transformed_content)

            # Validate syntax through standard library ast.parse()
            parsed_tree = ast.parse(transformed_content)
            self.assertIsInstance(parsed_tree, ast.Module)

            # Execute via scripts/codemod.sh with compiler verification
            subprocess.run(["git", "commit", "-am", "chore: rename calculation symbol"], cwd=str(repo_dir), check=True, capture_output=True)

            wrapper_script = repo_dir / "run_ast.py"
            wrapper_script.write_text(
                "import subprocess, sys\n"
                "from pathlib import Path\n"
                f"cmd = [sys.executable, r'{self.transformer_script}', '--target', 'service.py', '--rename-symbol', 'process_order:execute_order']\n"
                "res = subprocess.run(cmd)\n"
                "sys.exit(res.returncode)\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: add wrapper"], cwd=str(repo_dir), check=True, capture_output=True)

            res_codemod = subprocess.run(
                [
                    str(self.codemod_script),
                    "--script",
                    str(wrapper_script),
                    "--compiler-check",
                    "python3 -m py_compile service.py",
                ],
                cwd=str(repo_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_codemod.returncode, 0, f"codemod.sh AST execution failed: {res_codemod.stderr}")
            self.assertIn("execute_order", source_file.read_text(encoding="utf-8"))

    # -------------------------------------------------------------------------
    # Scenario factory fixture sequence isolation and topological sorting
    # -------------------------------------------------------------------------

    def test_polyglot_scenario_seeder_isolation(self) -> None:
        """Verifies sequence counter isolation and relational model topological sorting."""
        # 1. Sequence generator isolation across tests
        seq1 = sequence(lambda n: f"user_{n}@example.com")
        self.assertEqual(seq1(), "user_1@example.com")
        self.assertEqual(seq1(), "user_2@example.com")

        # Global test isolation reset
        reset_sequences()
        self.assertEqual(seq1(), "user_1@example.com")

        # 2. Topological sort dependency ordering
        if not HAS_SQLALCHEMY:
            self.skipTest("SQLAlchemy not installed, skipping topological model sorting")

        class SqlTestBase(DeclarativeBase):
            pass

        class SqlTenant(SqlTestBase):
            __tablename__ = "polyglot_tenants"
            id: Mapped[int] = mapped_column(Integer, primary_key=True)
            name: Mapped[str] = mapped_column(String(50))

        class SqlUser(SqlTestBase):
            __tablename__ = "polyglot_users"
            id: Mapped[int] = mapped_column(Integer, primary_key=True)
            tenant_id: Mapped[int] = mapped_column(Integer, ForeignKey("polyglot_tenants.id"))
            email: Mapped[str] = mapped_column(String(50))

        class SqlPost(SqlTestBase):
            __tablename__ = "polyglot_posts"
            id: Mapped[int] = mapped_column(Integer, primary_key=True)
            user_id: Mapped[int] = mapped_column(Integer, ForeignKey("polyglot_users.id"))
            title: Mapped[str] = mapped_column(String(100))

        # Pass in reverse order: Post -> User -> Tenant
        models = [SqlPost, SqlUser, SqlTenant]
        plan: TopologicalPlan = topological_sort_models(models)
        sorted_models = list(plan)

        # Invariant: Parent must precede child in foreign-key insertion order
        self.assertEqual(sorted_models, [SqlTenant, SqlUser, SqlPost])

        # 3. Cyclic dependency error detection
        class SqlCycleA(SqlTestBase):
            __tablename__ = "polyglot_cycle_a"
            id: Mapped[int] = mapped_column(Integer, primary_key=True)
            b_id: Mapped[int] = mapped_column(Integer, ForeignKey("polyglot_cycle_b.id"), nullable=False)

        class SqlCycleB(SqlTestBase):
            __tablename__ = "polyglot_cycle_b"
            id: Mapped[int] = mapped_column(Integer, primary_key=True)
            a_id: Mapped[int] = mapped_column(Integer, ForeignKey("polyglot_cycle_a.id"), nullable=False)

        with self.assertRaises(TopologicalSortError) as ctx:
            topological_sort_models([SqlCycleA, SqlCycleB], handle_cycles=False)
        self.assertIn("Circular", str(ctx.exception))

    # -------------------------------------------------------------------------
    # Plugin integrity verification
    # -------------------------------------------------------------------------

    def test_polyglot_plugin_integrity_verification_exit_zero(self) -> None:
        """Verifies ./scripts/verify-plugin-integrity.sh passes with clean exit code 0 on an isolated clean plugin copy."""
        self.assertTrue(self.verify_script.is_file(), f"Verification script missing: {self.verify_script}")
        self.assertTrue(os.access(self.verify_script, os.X_OK), "verify-plugin-integrity.sh must be executable (+x)")

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            for dir_name in ("scripts", "skills", "agents", "rules", "evals", "templates"):
                src = self.repo_root / dir_name
                if src.is_dir():
                    shutil.copytree(src, root / dir_name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            if (self.repo_root / "docs" / "agents").is_dir():
                shutil.copytree(self.repo_root / "docs" / "agents", root / "docs" / "agents")
            for fname in ("plugin.json", "hooks.json", "icon.png", "install.sh", "uninstall.sh"):
                if (self.repo_root / fname).is_file():
                    shutil.copy2(self.repo_root / fname, root / fname)
            (root / "README.md").write_text("# agy-matt\n\nClean polyglot fixture.\n", encoding="utf-8")

            res = subprocess.run(
                ["bash", str(root / "scripts" / "verify-plugin-integrity.sh")],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                res.returncode,
                0,
                f"Plugin integrity check failed with exit code {res.returncode}.\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}",
            )
            self.assertIn("CLEAN — All integrity invariants passed.", res.stdout)
            self.assertIn("ROUTING EVALUATION SUMMARY", res.stdout)
            self.assertIn("EVALUATION PASSED", res.stdout)


if __name__ == "__main__":
    unittest.main()
