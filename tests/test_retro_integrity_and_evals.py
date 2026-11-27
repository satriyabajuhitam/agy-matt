#!/usr/bin/env python3
"""
tests/test_retro_integrity_and_evals.py
Comprehensive TDD suite for Ticket 04 (retro-boundary-and-three-stage-flow):
- [MOD-COCKPIT-01]: Three-stage task-graph template & DEFAULT_TASK_GRAPH_TEMPLATE (zero Stage IV / Phase 8)
- [EDGE-ECO-01]: load_task_graph_template() missing/unreadable fallback to 3-stage DEFAULT_TASK_GRAPH_TEMPLATE
- [ECO-INTEG-01]: ManifestValidator.validate_retro_boundary_and_three_stage_invariants() & run_integrity_check()
- [ERR-ECO-01]: Fail-fast ValidationError diagnostics on Stage IV regression, vendor path leakage, or main-flow reclassification
- [ERR-ECO-02]: Clean trapping of malformed hook JSON, unreadable retro SKILL.md, and pairwise pr vs retro misrouting
- [ECO-EVAL-01]: evals/cases/retro.json positive on-demand friction prompts & negative code-review/pr pairwise assertions
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import (
    DEFAULT_TASK_GRAPH_TEMPLATE,
    ManifestValidator,
    ValidationError,
    load_task_graph_template,
    run_integrity_check,
)
from scripts.internal.verify_routing import run_routing_evaluation


def _seed_compliant_retro_workspace(root: Path) -> None:
    """Copy the minimal compliant files needed for retro boundary & 3-stage invariant checks."""
    rel_files = (
        "skills/retro/SKILL.md",
        "skills/retro/resources/retro-artifact-template.md",
        "skills/retro/resources/hook-proposal-template.json",
        "skills/ask-matt/SKILL.md",
        "skills/to-tickets/resources/task-graph-template.md",
    )
    for rel in rel_files:
        src = REPO_ROOT / rel
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


class TestThreeStageTaskGraphTemplateAndFallback(unittest.TestCase):
    """[MOD-COCKPIT-01] & [EDGE-ECO-01] tests for task-graph-template.md, DEFAULT_TASK_GRAPH_TEMPLATE, and contract validator."""

    def setUp(self) -> None:
        self.validator = ManifestValidator()
        self.template_path = REPO_ROOT / "skills" / "to-tickets" / "resources" / "task-graph-template.md"

    def test_mod_cockpit_01_template_and_default_are_strictly_three_stage(self) -> None:
        """[MOD-COCKPIT-01] Both on-disk template and DEFAULT_TASK_GRAPH_TEMPLATE define Stages I-III (Phases 1-7) with zero Stage IV / Phase 8."""
        content = self.template_path.read_text(encoding="utf-8")
        for label, tmpl in (("task-graph-template.md", content), ("DEFAULT_TASK_GRAPH_TEMPLATE", DEFAULT_TASK_GRAPH_TEMPLATE)):
            with self.subTest(target=label):
                self.assertIn("## Stage I: Inception & Architecture", tmpl)
                self.assertIn("## Stage II: Implementation Swarm", tmpl)
                self.assertIn("## Stage III: Verification & Delivery", tmpl)
                for phase_num in ("1", "2", "3", "5", "6", "7"):
                    self.assertRegex(tmpl, rf"(?m)^\|\s*{phase_num}\s*\|")
                self.assertNotIn("## Stage IV", tmpl)
                self.assertNotIn("Stage IV: Retrospective", tmpl)
                self.assertNotRegex(tmpl, r"(?m)^\|\s*8\s*\|\s*Retrospective\b")

                is_valid, errors = self.validator.validate_task_graph_template_contract(tmpl)
                self.assertTrue(is_valid, f"{label} failed template contract validation: {errors}")

    def test_mod_cockpit_01_rejects_stage_iv_and_phase_8_regressions(self) -> None:
        """[MOD-COCKPIT-01] [ERR-ECO-01] validate_task_graph_template_contract() rejects ## Stage IV and | 8 | Retrospective."""
        clean = self.template_path.read_text(encoding="utf-8")

        with_stage_iv = clean + "\n## Stage IV: Retrospective\n| # | Phase | Status | Command | Deliverable |\n| :-: | :--- | :---: | :--- | :--- |\n"
        ok_iv, errs_iv = self.validator.validate_task_graph_template_contract(with_stage_iv)
        self.assertFalse(ok_iv)
        self.assertTrue(any("[ERR-TMPL-CORRUPT]" in err and "Stage IV" in err for err in errs_iv), errs_iv)

        with_phase_8 = clean + "| 8 | Retrospective | ⬜ pending | `/retro` | Automated Checks & Hooks |\n"
        ok_p8, errs_p8 = self.validator.validate_task_graph_template_contract(with_phase_8)
        self.assertFalse(ok_p8)
        self.assertTrue(any("[ERR-TMPL-CORRUPT]" in err and ("Stage IV" in err or "Phase 8" in err) for err in errs_p8), errs_p8)

        with_h3_stage_iv = clean + "\n### Stage IV: Retrospective\n"
        ok_h3_iv, errs_h3_iv = self.validator.validate_task_graph_template_contract(with_h3_stage_iv)
        self.assertFalse(ok_h3_iv)
        self.assertTrue(any("[ERR-TMPL-CORRUPT]" in err and "Stage IV" in err for err in errs_h3_iv), errs_h3_iv)

        with_bold_phase_8 = clean + "| **8** | Retro | ⬜ pending | `/retro` | Hooks |\n"
        ok_bp8, errs_bp8 = self.validator.validate_task_graph_template_contract(with_bold_phase_8)
        self.assertFalse(ok_bp8)
        self.assertTrue(any("[ERR-TMPL-CORRUPT]" in err and "Phase 8" in err for err in errs_bp8), errs_bp8)

    def test_edge_eco_01_missing_or_unreadable_template_falls_back_to_three_stage_default(self) -> None:
        """[EDGE-ECO-01] Missing or unreadable task-graph-template.md traps IO error, emits [ERR-TMPL-NOT-FOUND], and returns 3-stage default."""
        with tempfile.TemporaryDirectory() as tmp:
            empty_root = Path(tmp) / "missing_repo"
            empty_root.mkdir(parents=True, exist_ok=True)

            content, diagnostic = load_task_graph_template(root_dir=empty_root)
            self.assertIsNotNone(diagnostic)
            self.assertIn("[ERR-TMPL-NOT-FOUND]", str(diagnostic))
            self.assertEqual(content, DEFAULT_TASK_GRAPH_TEMPLATE)
            self.assertNotIn("Stage IV", content)
            self.assertNotRegex(content, r"(?m)^\|\s*8\s*\|\s*Retrospective\b")

            # Unreadable file simulation
            tmpl_file = empty_root / "skills" / "to-tickets" / "resources" / "task-graph-template.md"
            tmpl_file.parent.mkdir(parents=True, exist_ok=True)
            tmpl_file.write_text("# placeholder\n", encoding="utf-8")

            with patch.object(Path, "read_text", side_effect=PermissionError("Permission denied")):
                unreadable_content, unreadable_diag = load_task_graph_template(root_dir=empty_root)

            self.assertIsNotNone(unreadable_diag)
            self.assertIn("[ERR-TMPL-NOT-FOUND]", str(unreadable_diag))
            self.assertEqual(unreadable_content, DEFAULT_TASK_GRAPH_TEMPLATE)
            self.assertNotIn("Stage IV", unreadable_content)


class TestRetroBoundaryAndThreeStageIntegrityGate(unittest.TestCase):
    """[ECO-INTEG-01], [ERR-ECO-01], [ERR-ECO-02] tests for ManifestValidator.validate_retro_boundary_and_three_stage_invariants."""

    def setUp(self) -> None:
        self.validator = ManifestValidator()

    def test_eco_integ_01_compliant_repo_passes_retro_integrity_gate(self) -> None:
        """[ECO-INTEG-01] Compliant repository passes validate_retro_boundary_and_three_stage_invariants() and run_integrity_check() with 0 errors."""
        scanned, errors = self.validator.validate_retro_boundary_and_three_stage_invariants(REPO_ROOT)
        self.assertGreaterEqual(scanned, 4)
        self.assertEqual(errors, [], f"Expected zero integrity violations on REPO_ROOT, got: {[e.format(REPO_ROOT) for e in errors]}")
        self.assertEqual(run_integrity_check(REPO_ROOT, no_color=True), 0)

    def test_err_eco_01_verify_integrity_cli_fails_on_stage_iv_template_regression(self) -> None:
        """[ERR-ECO-01] verify_integrity.py CLI --validate-template exits non-zero on Stage IV regression in task-graph-template.md."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            tmpl = root / "skills" / "to-tickets" / "resources" / "task-graph-template.md"
            tmpl.write_text(
                tmpl.read_text(encoding="utf-8") + "\n## Stage IV: Retrospective\n| # | Phase | Status | Command | Deliverable |\n| :-: | :--- | :---: | :--- | :--- |\n| 8 | Retrospective | ⬜ pending | `/retro` | Automated Checks & Hooks |\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "internal" / "verify_integrity.py"),
                    "--validate-template",
                    "--root",
                    str(root),
                ],
                capture_output=True,
                text=True,
                timeout=15.0,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("Stage IV", proc.stdout + proc.stderr)

    def test_err_eco_01_rejects_missing_boundary_guard_and_unqualified_consumer_paths(self) -> None:
        """[ERR-ECO-01] Fails with ValidationError on missing guard, unqualified consumer rules/AGENTS.md or hooks.json, legacy verify-build.sh, or retro under main-flow."""
        # Case A: Missing Consumer Plugin Boundary Guard in skills/retro/SKILL.md
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            retro_skill = root / "skills" / "retro" / "SKILL.md"
            text = retro_skill.read_text(encoding="utf-8")
            retro_skill.write_text(
                text.replace("Consumer Plugin Boundary Guard", "Generic Guard").replace(".agents/plugins/agy-matt/**", "vendor-dir"),
                encoding="utf-8",
            )
            _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
            self.assertTrue(any(isinstance(e, ValidationError) and e.file_path == retro_skill for e in errs), errs)

        # Case B: Unqualified consumer rules/AGENTS.md in skills/retro/SKILL.md
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            retro_skill = root / "skills" / "retro" / "SKILL.md"
            retro_skill.write_text(
                retro_skill.read_text(encoding="utf-8") + "\n- In Consumer Mode, add coding standards directly to `rules/AGENTS.md`.\n",
                encoding="utf-8",
            )
            _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
            self.assertTrue(any(e.file_path == retro_skill and "rules/AGENTS.md" in e.message for e in errs), errs)

        # Case C: Unqualified root hooks.json in skills/retro/resources/retro-artifact-template.md
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            retro_tmpl = root / "skills" / "retro" / "resources" / "retro-artifact-template.md"
            retro_tmpl.write_text(
                retro_tmpl.read_text(encoding="utf-8").replace("`.agents/hooks.json`", "`hooks.json`"),
                encoding="utf-8",
            )
            _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
            self.assertTrue(any(e.file_path == retro_tmpl for e in errs), errs)

        # Case D: Legacy ./skills/implement/scripts/verify-build.sh in hook-proposal-template.json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            hook_json = root / "skills" / "retro" / "resources" / "hook-proposal-template.json"
            payload = json.loads(hook_json.read_text(encoding="utf-8"))
            payload["workspace-quality-gate"]["Stop"][0]["command"] = "./skills/implement/scripts/verify-build.sh"
            hook_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
            self.assertTrue(any(e.file_path == hook_json and "verify-build.sh" in e.message for e in errs), errs)

        # Case E: retro reclassified under main-flow in skills/ask-matt/SKILL.md
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            ask_matt = root / "skills" / "ask-matt" / "SKILL.md"
            ask_matt.write_text(
                ask_matt.read_text(encoding="utf-8").replace(
                    "| Repeat workflow friction, want automated checks or hooks | `engineering` | Run `/retro` |",
                    "| Repeat workflow friction, want automated checks or hooks | `main-flow` | Run `/retro` |",
                ),
                encoding="utf-8",
            )
            _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
            self.assertTrue(any(e.file_path == ask_matt for e in errs), errs)

    def test_err_eco_01_adversarial_clause_and_prefix_bypasses_are_rejected(self) -> None:
        """[ERR-ECO-01] Adversarial 'instead of', './hooks.json', Consumer+Authoring clause co-occurrence, and unbackticked main-flow bypasses are caught."""
        # Case 1: 'instead of' / 'rather than' after bad path must NOT suppress rules/AGENTS.md or ./hooks.json violations
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            retro_skill = root / "skills" / "retro" / "SKILL.md"
            retro_skill.write_text(
                retro_skill.read_text(encoding="utf-8")
                + "\n- Target `rules/AGENTS.md` instead of `AGENTS.md`.\n"
                + "- Write `./hooks.json` rather than `.agents/hooks.json`.\n",
                encoding="utf-8",
            )
            _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
            retro_msgs = [e.message for e in errs if e.file_path == retro_skill]
            self.assertTrue(any("rules/AGENTS.md" in m for m in retro_msgs), retro_msgs)
            self.assertTrue(any("hooks.json" in m for m in retro_msgs), retro_msgs)

        # Case 2: Consumer Mode + Authoring Mode co-occurrence on same clause must NOT excuse root hooks.json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            retro_tmpl = root / "skills" / "retro" / "resources" / "retro-artifact-template.md"
            retro_tmpl.write_text(
                retro_tmpl.read_text(encoding="utf-8")
                + "\n- Target `hooks.json` in Consumer Mode (same as Authoring Mode).\n",
                encoding="utf-8",
            )
            _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
            self.assertTrue(any(e.file_path == retro_tmpl and "hooks.json" in e.message for e in errs), errs)

        # Case 3: skills/implement/scripts/verify-build.sh without leading './'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            hook_json = root / "skills" / "retro" / "resources" / "hook-proposal-template.json"
            payload = json.loads(hook_json.read_text(encoding="utf-8"))
            payload["workspace-quality-gate"]["Stop"][0]["command"] = "bash skills/implement/scripts/verify-build.sh"
            hook_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
            self.assertTrue(any(e.file_path == hook_json and "verify-build.sh" in e.message for e in errs), errs)

        # Case 4: Unbackticked retro / main-flow in S_MAIN and Quick-Reference Matrix
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            ask_matt = root / "skills" / "ask-matt" / "SKILL.md"
            content = ask_matt.read_text(encoding="utf-8")
            content = content.replace("MF5 --> MF6", 'MF5 --> MF6\n        MF6 --> X1["retro"]')
            content = content.replace(
                "| Repeat workflow friction, want automated checks or hooks | `engineering` | Run `/retro` |",
                "| Repeat workflow friction, want automated checks or hooks | main-flow | Run retro |",
            )
            ask_matt.write_text(content, encoding="utf-8")
            _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
            ask_msgs = [e.message for e in errs if e.file_path == ask_matt]
            self.assertTrue(any("S_MAIN" in m for m in ask_msgs), ask_msgs)
            self.assertTrue(any("Quick-Reference Matrix" in m for m in ask_msgs), ask_msgs)

    def test_err_eco_02_traps_malformed_hook_json_and_unreadable_retro_skill(self) -> None:
        """[ERR-ECO-02] Traps malformed JSON and PermissionError cleanly into ValidationError without unhandled exceptions."""
        # Case A: Malformed JSON in hook-proposal-template.json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            hook_json = root / "skills" / "retro" / "resources" / "hook-proposal-template.json"
            hook_json.write_text("{ invalid json: [", encoding="utf-8")

            _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
            self.assertTrue(
                any(e.file_path == hook_json and "JSON" in e.message.upper() for e in errs),
                f"Expected structured JSON ValidationError, got: {errs}",
            )

        # Case B: Unreadable skills/retro/SKILL.md (chmod 000 when non-root, plus PermissionError fallback if root)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_compliant_retro_workspace(root)
            retro_skill = root / "skills" / "retro" / "SKILL.md"
            original_read_text = Path.read_text

            def _raise_on_retro(path_obj: Path, *args: object, **kwargs: object) -> str:
                if path_obj.resolve() == retro_skill.resolve():
                    raise PermissionError("Permission denied")
                return original_read_text(path_obj, *args, **kwargs)  # type: ignore[arg-type]

            if os.geteuid() != 0:
                retro_skill.chmod(0o000)
                try:
                    _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)
                finally:
                    retro_skill.chmod(0o644)
            else:
                with patch.object(Path, "read_text", autospec=True, side_effect=_raise_on_retro):
                    _, errs = self.validator.validate_retro_boundary_and_three_stage_invariants(root)

            self.assertTrue(
                any(e.file_path == retro_skill and e.category == "FILE_READ_ERROR" for e in errs),
                f"Expected FILE_READ_ERROR ValidationError for unreadable SKILL.md, got: {errs}",
            )


class TestRetroRoutingEvaluations(unittest.TestCase):
    """[ECO-EVAL-01] & [ERR-ECO-02] tests for evals/cases/retro.json and verify_routing.py."""

    def test_eco_eval_01_retro_evals_cover_code_review_and_pr_with_clean_routing(self) -> None:
        """[ECO-EVAL-01] evals/cases/retro.json includes positive friction prompts and negative code-review + pr owners, passing 100% Rank-1 and 0 collisions."""
        retro_eval_path = REPO_ROOT / "evals" / "cases" / "retro.json"
        data = json.loads(retro_eval_path.read_text(encoding="utf-8"))
        self.assertEqual(data.get("skill_name"), "retro")

        trigger = data.get("trigger", {})
        positives = trigger.get("positive", [])
        negatives = trigger.get("negative", [])

        self.assertGreaterEqual(len(positives), 3)
        owners = {item.get("owner") for item in negatives if isinstance(item, dict)}
        self.assertIn("code-review", owners, "evals/cases/retro.json must include negative pairwise assertion for code-review")
        self.assertIn("pr", owners, "evals/cases/retro.json must include negative pairwise assertion for pr")

        passed, summary = run_routing_evaluation(
            skills_dir=REPO_ROOT / "skills",
            evals_dir=REPO_ROOT / "evals" / "cases",
        )
        self.assertTrue(passed, f"Routing evaluation failed:\n{summary}")
        self.assertIn("Errors: 0", summary)
        self.assertIn("(100.0%)", summary)

    def test_err_eco_02_misrouted_post_pr_prompt_fails_routing_gate_nonzero(self) -> None:
        """[ERR-ECO-02] verify_routing.py exits non-zero when a smooth post-PR delivery prompt misroutes to retro instead of pr."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            skills_dir = tmp_root / "skills"
            evals_dir = tmp_root / "evals" / "cases"
            skills_dir.mkdir(parents=True, exist_ok=True)
            evals_dir.mkdir(parents=True, exist_ok=True)

            # Copy retro, pr, code-review skills
            for skill_name in ("retro", "pr", "code-review"):
                src_dir = REPO_ROOT / "skills" / skill_name
                dst_dir = skills_dir / skill_name
                dst_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_dir / "SKILL.md", dst_dir / "SKILL.md")

            # Inject a smooth post-PR prompt claimed for owner 'pr' that lexically favors 'retro'
            misrouted_eval = {
                "skill_name": "retro",
                "trigger": {
                    "positive": [
                        "Conduct retrospective on coding session to audit agent environment",
                    ],
                    "negative": [
                        {
                            "prompt": "After completing coding session pull request delivery smoothly, run retro environment check",
                            "owner": "pr",
                        }
                    ],
                },
            }
            (evals_dir / "retro.json").write_text(json.dumps(misrouted_eval, indent=2), encoding="utf-8")

            passed, summary = run_routing_evaluation(skills_dir=skills_dir, evals_dir=evals_dir)
            self.assertFalse(passed, f"Expected misrouted post-PR prompt to fail routing gate:\n{summary}")
            self.assertIn("[PAIRWISE-FAIL]", summary)
            self.assertIn("Owner 'pr'", summary)
            self.assertIn("target 'retro'", summary)

            proc = subprocess.run(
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
                timeout=15.0,
            )
            self.assertNotEqual(proc.returncode, 0, f"Expected non-zero exit code on misrouted post-PR prompt:\n{proc.stdout}")
            self.assertIn("[PAIRWISE-FAIL]", proc.stdout)


if __name__ == "__main__":
    unittest.main()
