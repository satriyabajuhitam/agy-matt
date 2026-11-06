#!/usr/bin/env python3
"""
Unit and behavioral test suite for Zero-Dependency Python AST Transformer Template.
Verifies all scenarios for Ticket 06:
- [PY-AST-01] Zero-dependency stdlib imports, parsing, unparsing
- [PY-AST-02] Codebase-wide symbol and function renaming in <2 seconds
- [PY-AST-03] Import statement rewriting and module path mutation
- [PY-AST-04] Function signature and parameter list modification
- [ERR-PY-AST-01] Syntax error handling in target source files
- [ERR-PY-AST-02] Malformed transformation CLI argument rejection
- [ERR-PY-AST-03] Target file write permission error handling
- [EDGE-PY-AST-01] Preservation of top-level docstrings and shebang lines
- [EDGE-PY-AST-02] Idempotent transformation across consecutive runs
- [EDGE-PY-AST-03] Zero-match target glob handling
"""

import ast
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import List, Dict

REPO_ROOT = Path(__file__).resolve().parent.parent
TRANSFORMER_PATH = REPO_ROOT / "skills" / "codemod" / "resources" / "python-ast-transformer.py"


class TestPythonASTTransformer(unittest.TestCase):
    """Test suite covering all specification scenarios for python-ast-transformer.py."""

    def setUp(self) -> None:
        self.transformer_path = TRANSFORMER_PATH

    # -------------------------------------------------------------------------
    # [PY-AST-01] Zero-dependency stdlib Python AST parsing and unparsing
    # -------------------------------------------------------------------------

    def test_py_ast_01_zero_dependency_stdlib_imports(self) -> None:
        """[PY-AST-01]: Imports ONLY Python standard library modules without third-party dependencies."""
        self.assertTrue(self.transformer_path.exists(), f"Transformer script must exist at {self.transformer_path}")

        source = self.transformer_path.read_text(encoding="utf-8")
        parsed = ast.parse(source)

        allowed_stdlib_modules = {
            "ast",
            "argparse",
            "pathlib",
            "sys",
            "os",
            "typing",
            "dataclasses",
            "time",
            "shutil",
            "stat",
            "glob",
            "__future__",
        }

        imported_modules: List[str] = []
        for node in ast.walk(parsed):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top_mod = alias.name.split(".")[0]
                    imported_modules.append(top_mod)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    top_mod = node.module.split(".")[0]
                    imported_modules.append(top_mod)

        for mod in imported_modules:
            self.assertIn(
                mod,
                allowed_stdlib_modules,
                f"Forbidden third-party or unexpected module imported: '{mod}'"
            )

    def test_py_ast_01_ast_parsing_and_unparsing(self) -> None:
        """[PY-AST-01]: Successfully parses Python source files into ast.AST and re-emits formatted code via ast.unparse()."""
        # Help flag should succeed with exit code 0
        res = subprocess.run(
            [sys.executable, str(self.transformer_path), "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"transformer --help failed: {res.stderr}")
        self.assertIn("usage:", (res.stdout + res.stderr).lower())
        self.assertIn("--rename-symbol", res.stdout + res.stderr)
        self.assertIn("--rewrite-import", res.stdout + res.stderr)

    # -------------------------------------------------------------------------
    # [PY-AST-02] Codebase-wide symbol and function renaming in <2 seconds
    # -------------------------------------------------------------------------

    def test_py_ast_02_symbol_and_function_renaming_performance(self) -> None:
        """[PY-AST-02]: Batch renames functions/symbols across 50+ files in under 2.0 seconds."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_path = Path(tmpdir)
            files: List[Path] = []
            file_count = 55

            for i in range(file_count):
                f = temp_path / f"module_{i:03d}.py"
                f.write_text(
                    f'"""Module {i} docstring."""\n'
                    f"def old_helper(val: int) -> int:\n"
                    f"    return val * 2\n\n"
                    f"def caller_{i}() -> int:\n"
                    f"    res = old_helper({i})\n"
                    f"    return res\n",
                    encoding="utf-8",
                )
                files.append(f)

            start_time = time.perf_counter()
            res = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    str(temp_path / "*.py"),
                    "--rename-symbol",
                    "old_helper:new_helper",
                ],
                capture_output=True,
                text=True,
            )
            elapsed = time.perf_counter() - start_time

            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
            self.assertLess(elapsed, 2.0, f"Transformation took {elapsed:.3f}s, exceeding 2.0s requirement")

            for f in files:
                content = f.read_text(encoding="utf-8")
                self.assertNotIn("old_helper", content, f"File {f.name} still contains old_helper")
                self.assertIn("def new_helper(val: int) -> int:", content)
                self.assertIn("res = new_helper(", content)

    def test_py_ast_02_class_and_async_function_renaming(self) -> None:
        """[PY-AST-02]: Renames classes, async functions, and attribute call sites."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_path = Path(tmpdir)
            target = temp_path / "service.py"
            target.write_text(
                "class OldService:\n"
                "    async def old_fetch(self) -> str:\n"
                "        return 'data'\n\n"
                "async def run():\n"
                "    svc = OldService()\n"
                "    return await svc.old_fetch()\n",
                encoding="utf-8",
            )

            res = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    str(target),
                    "--rename-symbol",
                    "OldService:NewService",
                    "--rename-symbol",
                    "old_fetch:new_fetch",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")

            content = target.read_text(encoding="utf-8")
            self.assertIn("class NewService:", content)
            self.assertIn("async def new_fetch(self) -> str:", content)
            self.assertIn("svc = NewService()", content)
            self.assertIn("await svc.new_fetch()", content)
            self.assertNotIn("OldService", content)
            self.assertNotIn("old_fetch", content)

    # -------------------------------------------------------------------------
    # [PY-AST-03] Import statement rewriting and module path mutation
    # -------------------------------------------------------------------------

    def test_py_ast_03_import_rewriting_and_module_path_mutation(self) -> None:
        """[PY-AST-03]: Rewrites module paths and imported aliases while preserving unmodified imports."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_path = Path(tmpdir)
            target = temp_path / "imports_test.py"
            target.write_text(
                '"""Module docstring."""\n'
                "import sys\n"
                "import legacy_pkg\n"
                "import legacy_pkg.utils as lu\n"
                "from legacy_pkg import helper, Client\n"
                "from standard_pkg import safe_fn\n\n"
                "def run():\n"
                "    return helper()\n",
                encoding="utf-8",
            )

            res = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    str(target),
                    "--rewrite-import",
                    "legacy_pkg:modern_pkg",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")

            content = target.read_text(encoding="utf-8")
            self.assertIn("import sys", content)
            self.assertIn("import modern_pkg", content)
            self.assertIn("import modern_pkg.utils as lu", content)
            self.assertIn("from modern_pkg import helper, Client", content)
            self.assertIn("from standard_pkg import safe_fn", content)
            self.assertNotIn("legacy_pkg", content)

    # -------------------------------------------------------------------------
    # [PY-AST-04] Function signature and parameter list modification
    # -------------------------------------------------------------------------

    def test_py_ast_04_function_signature_and_param_modification(self) -> None:
        """[PY-AST-04]: Safely mutates function args (ast.arguments) with typed parameters and defaults."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_path = Path(tmpdir)
            target = temp_path / "signature_test.py"
            target.write_text(
                "def calculate(base: int, deprecated_flag: bool = False) -> int:\n"
                "    return base * 10\n\n"
                "def other_func():\n"
                "    pass\n",
                encoding="utf-8",
            )

            # Test adding a parameter and removing deprecated_flag
            res = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    str(target),
                    "--add-param",
                    "calculate:multiplier: int = 1",
                    "--remove-param",
                    "calculate:deprecated_flag",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")

            content = target.read_text(encoding="utf-8")
            self.assertTrue(
                "multiplier: int = 1" in content or "multiplier: int=1" in content,
                f"Expected parameter 'multiplier: int = 1' or 'multiplier: int=1' in content, got:\n{content}"
            )
            self.assertNotIn("deprecated_flag", content)
            self.assertIn("def other_func():", content)

            # Check that AST is valid Python
            ast.parse(content)

    # -------------------------------------------------------------------------
    # [ERR-PY-AST-01] Syntax error handling in target source files
    # -------------------------------------------------------------------------

    def test_err_py_ast_01_syntax_error_handling(self) -> None:
        """[ERR-PY-AST-01]: Logs structured error with line/col on SyntaxError and exits non-zero."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_path = Path(tmpdir)
            target = temp_path / "broken.py"
            target.write_text("def broken_syntax(:\n    pass\n", encoding="utf-8")

            res = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    str(target),
                    "--rename-symbol",
                    "foo:bar",
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("SyntaxError", res.stderr)
            self.assertIn(str(target), res.stderr)
            self.assertIn("1", res.stderr)  # Line 1

    # -------------------------------------------------------------------------
    # [ERR-PY-AST-02] Malformed transformation CLI argument rejection
    # -------------------------------------------------------------------------

    def test_err_py_ast_02_malformed_cli_args_rejection(self) -> None:
        """[ERR-PY-AST-02]: Rejects arguments missing colon delimiter or empty target with code 1."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_path = Path(tmpdir)
            valid_file = temp_path / "valid.py"
            valid_file.write_text("def test(): pass\n", encoding="utf-8")

            # Missing colon in --rename-symbol
            res = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    str(valid_file),
                    "--rename-symbol",
                    "missing_colon_format",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("Error:", res.stderr)
            self.assertIn("delimiter", res.stderr.lower())

            # Missing colon in --rewrite-import
            res2 = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    str(valid_file),
                    "--rewrite-import",
                    "no_colon_import",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res2.returncode, 1)
            self.assertIn("Error:", res2.stderr)

            # Empty --target
            res3 = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    "",
                    "--rename-symbol",
                    "a:b",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res3.returncode, 1)
            self.assertIn("Error:", res3.stderr)

            # Verify file was not modified
            self.assertEqual(valid_file.read_text(encoding="utf-8"), "def test(): pass\n")

    # -------------------------------------------------------------------------
    # [ERR-PY-AST-03] Target file write permission error handling
    # -------------------------------------------------------------------------

    def test_err_py_ast_03_permission_error_handling(self) -> None:
        """[ERR-PY-AST-03]: Logs structured error when target file lacks write permission and exits non-zero."""
        # Only run on platforms where chmod works as expected (non-root)
        if os.getuid() == 0:
            self.skipTest("Root user bypasses filesystem permission checks")

        with tempfile.TemporaryDirectory() as tmpdir:
            temp_path = Path(tmpdir)
            target = temp_path / "readonly.py"
            target.write_text("def old_name(): pass\n", encoding="utf-8")

            # Make file read-only
            target.chmod(stat.S_IREAD)

            try:
                res = subprocess.run(
                    [
                        sys.executable,
                        str(self.transformer_path),
                        "--target",
                        str(target),
                        "--rename-symbol",
                        "old_name:new_name",
                    ],
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(res.returncode, 0)
                self.assertIn(str(target), res.stderr)
                self.assertTrue(
                    "PermissionError" in res.stderr or "Permission denied" in res.stderr or "OSError" in res.stderr,
                    f"Expected permission error in stderr, got: {res.stderr}"
                )
            finally:
                # Restore write permissions for cleanup
                target.chmod(stat.S_IREAD | stat.S_IWRITE)

    # -------------------------------------------------------------------------
    # [EDGE-PY-AST-01] Preservation of top-level docstrings and shebang lines
    # -------------------------------------------------------------------------

    def test_edge_py_ast_01_shebang_and_docstring_preservation(self) -> None:
        """[EDGE-PY-AST-01]: Preserves shebang header, module docstring, and executable file mode."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_path = Path(tmpdir)
            script_file = temp_path / "cli_tool.py"
            original_code = (
                "#!/usr/bin/env python3\n"
                '"""Executable CLI tool docstring."""\n\n'
                "def old_main():\n"
                "    print('running')\n\n"
                "if __name__ == '__main__':\n"
                "    old_main()\n"
            )
            script_file.write_text(original_code, encoding="utf-8")
            script_file.chmod(0o755)

            res = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    str(script_file),
                    "--rename-symbol",
                    "old_main:new_main",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")

            new_content = script_file.read_text(encoding="utf-8")
            lines = new_content.splitlines()

            # Verify line 1 is shebang
            self.assertEqual(lines[0], "#!/usr/bin/env python3")
            # Verify module docstring is preserved
            self.assertIn("Executable CLI tool docstring.", new_content)
            # Verify symbol renamed
            self.assertIn("def new_main():", new_content)
            self.assertIn("new_main()", new_content)
            self.assertNotIn("old_main", new_content)

            # Verify file remains executable (0o755)
            mode = script_file.stat().st_mode & 0o777
            self.assertEqual(mode, 0o755, f"Expected 0o755 permissions, got {oct(mode)}")

    # -------------------------------------------------------------------------
    # [EDGE-PY-AST-02] Idempotent transformation across consecutive runs
    # -------------------------------------------------------------------------

    def test_edge_py_ast_02_idempotency(self) -> None:
        """[EDGE-PY-AST-02]: Consecutive runs detect target state and produce 0 additional modifications."""
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_path = Path(tmpdir)
            target = temp_path / "idempotent.py"
            target.write_text("def target_func(): pass\n", encoding="utf-8")

            # First run: transforms target_func to renamed_func
            res1 = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    str(target),
                    "--rename-symbol",
                    "target_func:renamed_func",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res1.returncode, 0, f"run 1 stderr: {res1.stderr}")
            content_after_run1 = target.read_text(encoding="utf-8")
            mtime_after_run1 = target.stat().st_mtime_ns

            time.sleep(0.01)

            # Second run: identical flags
            res2 = subprocess.run(
                [
                    sys.executable,
                    str(self.transformer_path),
                    "--target",
                    str(target),
                    "--rename-symbol",
                    "target_func:renamed_func",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res2.returncode, 0, f"run 2 stderr: {res2.stderr}")
            content_after_run2 = target.read_text(encoding="utf-8")
            mtime_after_run2 = target.stat().st_mtime_ns

            self.assertEqual(content_after_run1, content_after_run2)
            # File should not have been re-written if unchanged
            self.assertEqual(mtime_after_run1, mtime_after_run2)

    # -------------------------------------------------------------------------
    # [EDGE-PY-AST-03] Zero-match target glob handling
    # -------------------------------------------------------------------------

    def test_edge_py_ast_03_zero_match_glob(self) -> None:
        """[EDGE-PY-AST-03]: Exits cleanly with code 0 when target glob matches zero files."""
        res = subprocess.run(
            [
                sys.executable,
                str(self.transformer_path),
                "--target",
                "nonexistent_subfolder_xyz123/**/*.py",
                "--rename-symbol",
                "foo:bar",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}")
        self.assertIn("No files matched", res.stdout + res.stderr)


import types


class TestTransformASTSeam(unittest.TestCase):
    """Direct programmatic tests for the transform_ast architectural seam."""

    mod: types.ModuleType

    @classmethod
    def setUpClass(cls) -> None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("python_ast_transformer", TRANSFORMER_PATH)
        assert spec is not None and spec.loader is not None
        cls.mod = importlib.util.module_from_spec(spec)
        sys.modules["python_ast_transformer"] = cls.mod
        spec.loader.exec_module(cls.mod)

    def test_seam_with_string_input_returns_transformed_string(self) -> None:
        """transform_ast with string input parses, transforms, and unparses string."""
        src = (
            "def calculate(val: int) -> int:\n"
            "    return val * 2\n"
        )
        res = self.mod.transform_ast(src, rename_symbols={"calculate": "compute"})
        self.assertIsInstance(res, str)
        self.assertIn("def compute(val: int) -> int:", res)
        self.assertNotIn("calculate", res)

    def test_seam_with_ast_input_returns_transformed_ast(self) -> None:
        """transform_ast with ast.AST input returns mutated ast.AST instance."""
        tree = ast.parse("class OldModel: pass")
        res = self.mod.transform_ast(tree, rename_symbols={"OldModel": "NewModel"})
        self.assertIsInstance(res, ast.AST)
        unparsed = ast.unparse(res)
        self.assertIn("class NewModel", unparsed)

    def test_seam_preserves_shebang_header(self) -> None:
        """transform_ast preserves shebang when input string begins with #!."""
        src = (
            "#!/usr/bin/env python3\n"
            "def run(): pass\n"
        )
        res = self.mod.transform_ast(src, rename_symbols={"run": "execute"})
        self.assertTrue(res.startswith("#!/usr/bin/env python3\n"))
        self.assertIn("def execute():", res)

    def test_seam_parameter_manipulation(self) -> None:
        """transform_ast adds, removes, and renames parameters programmatically."""
        src = (
            "def greet(name: str, old_flag: bool = False) -> str:\n"
            "    return f'Hello, {name}'\n"
        )
        res = self.mod.transform_ast(
            src,
            add_params={"greet": ["suffix: str = '!'"]},
            remove_params={"greet": {"old_flag"}},
            rename_params={"greet": {"name": "user_name"}},
        )
        self.assertNotIn("old_flag", res)
        self.assertTrue("user_name: str" in res)
        self.assertIn("suffix: str", res)
        self.assertIn("f'Hello, {user_name}'", res)


if __name__ == "__main__":
    unittest.main()

