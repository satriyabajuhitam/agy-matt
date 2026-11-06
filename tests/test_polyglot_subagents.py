#!/usr/bin/env python3
"""
Behavioral tests for Polyglot Subagent Verification Invariant across subagent prompts,
ManifestValidator mechanical audits, and Adaptive Quality Gate cascade resolution.
"""

import contextlib
import io
import json
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.adaptive_gate import resolve_verification_runner, run_adaptive_gate
from scripts.internal.verify_integrity import ManifestValidator, run_integrity_check


def _marker(code: str) -> str:
    return "[" + code + "]"


class TestPolyglotSubagentVerification(unittest.TestCase):
    def setUp(self) -> None:
        self.validator = ManifestValidator()
        self.implementer_path = REPO_ROOT / "agents" / "spec-implementer.md"
        self.diagnoser_path = REPO_ROOT / "agents" / "bug-diagnoser.md"
        self.reviewer_path = REPO_ROOT / "agents" / "code-reviewer.md"

    def test_polyglot_01_subagent_prompts_prioritize_ticket_verification_and_cascade(self) -> None:
        # Scenario: [POLY-01]
        self.assertTrue(
            hasattr(self.validator, "validate_polyglot_subagent_verification_invariants"),
            "ManifestValidator must expose validate_polyglot_subagent_verification_invariants",
        )
        scanned, errors = self.validator.validate_polyglot_subagent_verification_invariants(REPO_ROOT)
        self.assertGreaterEqual(scanned, 6)
        self.assertEqual(
            errors,
            [],
            f"Expected zero polyglot verification violations on REPO_ROOT, got: {[e.format(REPO_ROOT) for e in errors]}",
        )

        implementer_text = self.implementer_path.read_text(encoding="utf-8")
        diagnoser_text = self.diagnoser_path.read_text(encoding="utf-8")
        reviewer_text = self.reviewer_path.read_text(encoding="utf-8")

        self.assertIn("## Core Operational Invariants", implementer_text)

        cascade_tokens = (
            "Verification:",
            "./scripts/verify-build.sh",
            "./scripts/verify-plugin-integrity.sh",
            "tsc --noEmit",
            "python3 -m mypy",
            "cargo check",
            "go vet",
        )
        for agent_name, text in (
            ("spec-implementer.md", implementer_text),
            ("bug-diagnoser.md", diagnoser_text),
            ("code-reviewer.md", reviewer_text),
        ):
            for token in cascade_tokens:
                self.assertIn(token, text, f"{agent_name} must reference {token}")

        suppression_tokens = (
            "any",
            "@ts-ignore",
            "@ts-expect-error",
            "@ts-nocheck",
            "# type: ignore",
            "#[allow(",
            "//nolint",
        )
        for agent_name, text in (
            ("spec-implementer.md", implementer_text),
            ("code-reviewer.md", reviewer_text),
        ):
            for token in suppression_tokens:
                self.assertIn(token, text, f"{agent_name} must prohibit {token}")

        self.assertIn(_marker("HYG-01"), implementer_text)
        self.assertIn("-t", implementer_text)
        self.assertIn("--bail 1", implementer_text)
        self.assertIn(_marker("IMPR-01"), reviewer_text)
        self.assertIn(_marker("IMPR-02"), reviewer_text)
        self.assertIn(_marker("TYPE-01"), implementer_text)
        self.assertIn(_marker("TYPE-01"), reviewer_text)

    def test_err_polyglot_01_integrity_gate_validator_rejects_hardcoded_typescript_mandates(self) -> None:
        # Scenario: [ERR-POLY-01]
        self.assertTrue(
            hasattr(self.validator, "validate_polyglot_subagent_verification_invariants"),
            "ManifestValidator must expose validate_polyglot_subagent_verification_invariants",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            agents_dir = tmp_root / "agents"
            agents_dir.mkdir(parents=True)
            for src in (self.implementer_path, self.diagnoser_path, self.reviewer_path):
                shutil.copy2(src, agents_dir / src.name)

            (agents_dir / "spec-implementer.md").write_text(
                "---\nname: spec-implementer\ndescription: test\nsubagent: true\nmainAgent: false\n---\n"
                "## Core Operational Invariants\n"
                "3. **Zero Compiler Forgiveness**: Always ensure `tsc --noEmit` passes with 0 errors.\n",
                encoding="utf-8",
            )
            _, impl_errors = self.validator.validate_polyglot_subagent_verification_invariants(tmp_root)
            self.assertTrue(
                any(
                    e.file_path.name == "spec-implementer.md"
                    and "Polyglot Verification Invariant" in e.message
                    for e in impl_errors
                ),
                f"Expected ValidationError for spec-implementer.md, got: {impl_errors}",
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            agents_dir = tmp_root / "agents"
            agents_dir.mkdir(parents=True)
            for src in (self.implementer_path, self.diagnoser_path, self.reviewer_path):
                shutil.copy2(src, agents_dir / src.name)

            (agents_dir / "bug-diagnoser.md").write_text(
                "---\nname: bug-diagnoser\ndescription: test\nsubagent: true\nmainAgent: false\n---\n"
                "## Phase 4: Regression Lock & Handoff\n"
                "4. Run `tsc --noEmit` to verify zero type regressions.\n",
                encoding="utf-8",
            )
            _, bug_errors = self.validator.validate_polyglot_subagent_verification_invariants(tmp_root)
            self.assertTrue(
                any(
                    e.file_path.name == "bug-diagnoser.md"
                    and "Polyglot Verification Invariant" in e.message
                    for e in bug_errors
                ),
                f"Expected ValidationError for bug-diagnoser.md, got: {bug_errors}",
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            for item in REPO_ROOT.iterdir():
                if item.name in (".git", "__pycache__"):
                    continue
                dst = tmp_root / item.name
                if item.name in ("agents", "rules"):
                    shutil.copytree(item, dst)
                elif item.name == ".agents":
                    dst.mkdir(parents=True)
                    matt_gate = item / "matt-gate.json"
                    if matt_gate.is_file():
                        shutil.copy2(matt_gate, dst / "matt-gate.json")
                    plugins_dir = dst / "plugins"
                    plugins_dir.mkdir(parents=True)
                    (plugins_dir / "agy-matt").symlink_to(tmp_root)
                elif item.is_file():
                    shutil.copy2(item, dst)
                else:
                    dst.symlink_to(item)

            baseline_buf = io.StringIO()
            with contextlib.redirect_stdout(baseline_buf):
                baseline_exit = run_integrity_check(tmp_root, no_color=True)
            self.assertEqual(
                baseline_exit,
                0,
                f"Expected clean baseline exit 0 before injecting regression, got:\n{baseline_buf.getvalue()}",
            )

            # 1. Reject regressed code-reviewer.md in full run_integrity_check
            reviewer_copy = tmp_root / "agents" / "code-reviewer.md"
            original_reviewer = reviewer_copy.read_text(encoding="utf-8")
            regressed_reviewer = re.sub(
                r"- \*\*Polyglot Verification Proof of Correctness.*?\n",
                "- **Compiler Proof of Correctness**: Demand non-negotiable verification via `tsc --noEmit` and focused tests exiting with code 0.\n",
                original_reviewer,
            )
            self.assertNotEqual(regressed_reviewer, original_reviewer)
            reviewer_copy.write_text(regressed_reviewer, encoding="utf-8")

            regressed_buf = io.StringIO()
            with contextlib.redirect_stdout(regressed_buf):
                exit_code = run_integrity_check(tmp_root, no_color=True)
            self.assertEqual(exit_code, 1)
            self.assertIn("POLYGLOT_VERIFICATION_VIOLATION", regressed_buf.getvalue())
            self.assertIn("Polyglot Verification Invariant", regressed_buf.getvalue())
            self.assertIn("agents/code-reviewer.md", regressed_buf.getvalue())
            reviewer_copy.write_text(original_reviewer, encoding="utf-8")

            # 2. Reject regressed spec-implementer.md in full run_integrity_check
            implementer_copy = tmp_root / "agents" / "spec-implementer.md"
            original_implementer = implementer_copy.read_text(encoding="utf-8")
            regressed_implementer = re.sub(
                r"3\. \*\*Polyglot Verification Invariant & Zero Static Forgiveness.*?\n",
                "3. **Zero Compiler Forgiveness**: Always ensure `tsc --noEmit` passes with 0 errors.\n",
                original_implementer,
            )
            self.assertNotEqual(regressed_implementer, original_implementer)
            implementer_copy.write_text(regressed_implementer, encoding="utf-8")

            regressed_buf = io.StringIO()
            with contextlib.redirect_stdout(regressed_buf):
                exit_code = run_integrity_check(tmp_root, no_color=True)
            self.assertEqual(exit_code, 1)
            self.assertIn("POLYGLOT_VERIFICATION_VIOLATION", regressed_buf.getvalue())
            self.assertIn("Polyglot Verification Invariant", regressed_buf.getvalue())
            self.assertIn("agents/spec-implementer.md", regressed_buf.getvalue())
            implementer_copy.write_text(original_implementer, encoding="utf-8")

            # 3. Reject regressed bug-diagnoser.md in full run_integrity_check
            diagnoser_copy = tmp_root / "agents" / "bug-diagnoser.md"
            original_diagnoser = diagnoser_copy.read_text(encoding="utf-8")
            regressed_diagnoser = re.sub(
                r"4\. \*\*Polyglot Verification Invariant.*?\n",
                "4. Run `tsc --noEmit` to verify zero type regressions.\n",
                original_diagnoser,
            )
            self.assertNotEqual(regressed_diagnoser, original_diagnoser)
            diagnoser_copy.write_text(regressed_diagnoser, encoding="utf-8")

            regressed_buf = io.StringIO()
            with contextlib.redirect_stdout(regressed_buf):
                exit_code = run_integrity_check(tmp_root, no_color=True)
            self.assertEqual(exit_code, 1)
            self.assertIn("POLYGLOT_VERIFICATION_VIOLATION", regressed_buf.getvalue())
            self.assertIn("Polyglot Verification Invariant", regressed_buf.getvalue())
            self.assertIn("agents/bug-diagnoser.md", regressed_buf.getvalue())
            diagnoser_copy.write_text(original_diagnoser, encoding="utf-8")

            # Verify restoration returns cleanly to exit code 0
            clean_buf = io.StringIO()
            with contextlib.redirect_stdout(clean_buf):
                clean_exit = run_integrity_check(tmp_root, no_color=True)
            self.assertEqual(clean_exit, 0)

    test_err_polyglot_01_validator_rejects_hardcoded_typescript_only_mandates = (
        test_err_polyglot_01_integrity_gate_validator_rejects_hardcoded_typescript_mandates
    )

    def test_edge_polyglot_01_python_bash_plugin_workspace_resolves_without_npm_or_tsc(self) -> None:
        # Scenario: [EDGE-POLY-01]
        with tempfile.TemporaryDirectory() as tmpdir:
            py_root = Path(tmpdir)
            tests_dir = py_root / "tests"
            tests_dir.mkdir(parents=True)
            (tests_dir / "test_sample.py").write_text(
                "import unittest\n\n"
                "class TestSample(unittest.TestCase):\n"
                "    def test_ok(self) -> None:\n"
                "        self.assertEqual(2 + 2, 4)\n",
                encoding="utf-8",
            )

            cmd_stdlib, _ = resolve_verification_runner(py_root)
            self.assertEqual(cmd_stdlib, "python3 -m unittest discover -s tests")

            issues_dir = py_root / ".scratch" / "demo-feature" / "issues"
            issues_dir.mkdir(parents=True)
            ticket_file = issues_dir / "01-sample.md"
            ticket_file.write_text(
                "# 01: Sample Slice\n\n"
                "**Status:** in-progress\n"
                "**Blocked by:** None\n"
                "**Verification:** python3 -m unittest tests/test_sample.py -v\n",
                encoding="utf-8",
            )

            cmd_explicit, _ = resolve_verification_runner(py_root, ticket_path=ticket_file)
            self.assertEqual(cmd_explicit, "python3 -m unittest tests/test_sample.py -v")

            cmd_active, _ = resolve_verification_runner(py_root)
            self.assertEqual(cmd_active, "python3 -m unittest tests/test_sample.py -v")

            gate_res = run_adaptive_gate(py_root, json.dumps({"terminationReason": "NO_TOOL_CALL"}))
            self.assertEqual(gate_res, {})

            cli_proc = subprocess.run(
                [str(REPO_ROOT / "scripts" / "adaptive-gate.sh"), "--root", str(py_root)],
                input=json.dumps({"terminationReason": "NO_TOOL_CALL"}),
                text=True,
                capture_output=True,
                cwd=str(REPO_ROOT),
                timeout=15,
            )
            self.assertEqual(cli_proc.returncode, 0)
            self.assertEqual(cli_proc.stdout.strip(), "{}")

            scripts_dir = py_root / "scripts"
            scripts_dir.mkdir(parents=True)
            integrity_script = scripts_dir / "verify-plugin-integrity.sh"
            integrity_script.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            integrity_script.chmod(integrity_script.stat().st_mode | stat.S_IEXEC)

            cmd_tier1, _ = resolve_verification_runner(py_root)
            self.assertEqual(cmd_tier1, "./scripts/verify-plugin-integrity.sh")

            cmd_ticket_first, _ = resolve_verification_runner(py_root, ticket_path=ticket_file)
            self.assertEqual(cmd_ticket_first, "python3 -m unittest tests/test_sample.py -v")

    def test_edge_polyglot_01_typescript_workspace_strictly_enforces_tsc_noemit(self) -> None:
        # Scenario: [EDGE-POLY-01]
        with tempfile.TemporaryDirectory() as tmpdir:
            ts_root = Path(tmpdir)
            (ts_root / "tsconfig.json").write_text('{"compilerOptions": {"strict": true}}\n', encoding="utf-8")

            cmd_default, _ = resolve_verification_runner(ts_root)
            self.assertEqual(cmd_default, "tsc --noEmit")

            src_dir = ts_root / "src"
            src_dir.mkdir(parents=True)
            (src_dir / "feature.test.ts").write_text("// test placeholder\n", encoding="utf-8")

            issues_dir = ts_root / ".scratch" / "ts-feature" / "issues"
            issues_dir.mkdir(parents=True)
            ts_ticket = issues_dir / "01-ts-slice.md"
            ts_ticket.write_text(
                "# 01: TypeScript Slice\n\n"
                "**Status:** in-progress\n"
                "**Blocked by:** None\n"
                "**Verification:** npx vitest run src/feature.test.ts\n",
                encoding="utf-8",
            )

            cmd_with_ticket, _ = resolve_verification_runner(ts_root, ticket_path=ts_ticket)
            self.assertIsNotNone(cmd_with_ticket)
            assert cmd_with_ticket is not None
            self.assertIn("tsc --noEmit", cmd_with_ticket)
            self.assertIn("npx vitest run src/feature.test.ts", cmd_with_ticket)

            cmd_active_ts, _ = resolve_verification_runner(ts_root)
            self.assertIsNotNone(cmd_active_ts)
            assert cmd_active_ts is not None
            self.assertIn("tsc --noEmit", cmd_active_ts)
            self.assertIn("npx vitest run src/feature.test.ts", cmd_active_ts)

    def test_polyglot_rule_02_python_strict_typing_and_boundary_schema_invariants(self) -> None:
        """Scenario: [POLY-RULE-02] Python strict typing and boundary schema parsing enforcement."""
        polyglot_rule = REPO_ROOT / "rules" / "polyglot-standards.md"
        self.assertTrue(polyglot_rule.is_file(), "rules/polyglot-standards.md must exist")
        content = polyglot_rule.read_text(encoding="utf-8")

        self.assertIn(_marker("POLY-RULE-02"), content)
        self.assertIn("mypy --strict", content)
        self.assertIn("public function signatures", content)
        self.assertIn("module boundaries", content)
        self.assertIn("Pydantic v2", content)
        self.assertIn("BaseModel", content)
        self.assertIn("# type: ignore[", content)
        self.assertIn("bracketed error code", content)
        self.assertIn("object", content)
        self.assertIn("TypeVar", content)
        self.assertIn("typing.Protocol", content)

    def test_polyglot_rule_03_go_minimal_consumer_interfaces_and_error_wrapping(self) -> None:
        """Scenario: [POLY-RULE-03] Go minimal consumer interfaces and error wrapping enforcement."""
        polyglot_rule = REPO_ROOT / "rules" / "polyglot-standards.md"
        self.assertTrue(polyglot_rule.is_file(), "rules/polyglot-standards.md must exist")
        content = polyglot_rule.read_text(encoding="utf-8")

        self.assertIn(_marker("POLY-RULE-03"), content)
        self.assertIn("consumer-defined interfaces", content)
        self.assertIn("caller", content)
        self.assertIn("%w", content)
        self.assertIn("fmt.Errorf", content)
        self.assertIn("comma-ok", content)
        self.assertIn("t.Parallel()", content)

    def test_polyglot_rule_04_rust_ownership_and_error_propagation(self) -> None:
        """Scenario: [POLY-RULE-04] Rust ownership discipline and strict error propagation enforcement."""
        polyglot_rule = REPO_ROOT / "rules" / "polyglot-standards.md"
        self.assertTrue(polyglot_rule.is_file(), "rules/polyglot-standards.md must exist")
        content = polyglot_rule.read_text(encoding="utf-8")

        self.assertIn(_marker("POLY-RULE-04"), content)
        self.assertIn(".clone()", content)
        self.assertIn("hot", content)
        self.assertIn("Result<T, E>", content)
        self.assertIn("Option<T>", content)
        self.assertIn(".unwrap()", content)
        self.assertIn(".expect()", content)
        self.assertIn("Serde", content)

    def test_polyglot_err_01_progressive_disclosure_line_and_byte_ceiling(self) -> None:
        """Scenario: [ERR-POLY-RULE-01] Progressive disclosure line ceiling breach rejection."""
        polyglot_rule = REPO_ROOT / "rules" / "polyglot-standards.md"
        self.assertTrue(polyglot_rule.is_file(), "rules/polyglot-standards.md must exist")
        content = polyglot_rule.read_text(encoding="utf-8")

        lines = len(content.splitlines())
        raw_bytes = len(content.encode("utf-8"))
        self.assertLessEqual(lines, 150, f"rules/polyglot-standards.md has {lines} lines, exceeding 150 limit")
        self.assertLess(raw_bytes, 8192, f"rules/polyglot-standards.md has {raw_bytes} bytes, exceeding 8 KB limit")

        # Verify expanded AGENTS.md complies with MAX_EXPANDED_RULE_BYTES (20,000)
        expanded_size, size_errors = self.validator.validate_rule_size_limit(REPO_ROOT / "rules")
        self.assertEqual(size_errors, [])
        self.assertLessEqual(expanded_size, 20_000)

    def test_polyglot_err_02_reviewer_rejects_bare_type_suppression(self) -> None:
        """Scenario: [ERR-POLY-RULE-02] Detection and rejection of bare type suppression in polyglot codebases."""
        reviewer_text = self.reviewer_path.read_text(encoding="utf-8")
        self.assertIn(_marker("ERR-POLY-RULE-02"), reviewer_text)
        self.assertIn("# type: ignore", reviewer_text)
        self.assertIn("//nolint", reviewer_text)
        self.assertIn("blocking violation", reviewer_text)

    def test_polyglot_err_03_reviewer_rejects_unannotated_public_seams(self) -> None:
        """Scenario: [ERR-POLY-RULE-03] Rejection of unannotated public function signatures on polyglot seams."""
        reviewer_text = self.reviewer_path.read_text(encoding="utf-8")
        self.assertIn(_marker("ERR-POLY-RULE-03"), reviewer_text)
        self.assertIn(_marker("TYPE-01"), reviewer_text)
        self.assertIn("public function signatures", reviewer_text)

    def test_polyglot_edge_01_safe_boundary_adapter_isolation(self) -> None:
        """Scenario: [EDGE-POLY-RULE-01] Safe boundary adapter isolation for untyped third-party dependencies."""
        polyglot_rule = REPO_ROOT / "rules" / "polyglot-standards.md"
        self.assertTrue(polyglot_rule.is_file(), "rules/polyglot-standards.md must exist")
        content = polyglot_rule.read_text(encoding="utf-8")

        self.assertIn(_marker("EDGE-POLY-RULE-01"), content)
        self.assertIn("py.typed", content)
        self.assertIn("adapter", content)
        self.assertIn("typing.Protocol", content)


if __name__ == "__main__":
    unittest.main()

