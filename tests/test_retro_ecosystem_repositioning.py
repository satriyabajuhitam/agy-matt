#!/usr/bin/env python3
"""
tests/test_retro_ecosystem_repositioning.py
Contract tests for Ticket 03 of retro-boundary-and-three-stage-flow:
- [ECO-FLOW-01]: /retro reclassified under engineering (5 Main Flow, 9 Engineering, 25 total)
- [MOD-COCKPIT-01]: skills/to-tickets/SKILL.md aligned to Three-Stage Main Flow (Phases 1-7)
- [EXCL-01] & [EXCL-02]: Prompt Exclusivity scoped to Main Flow phases while forbidding /retro emission
- [BIFUR-02] & [EDGE-BIFUR-02]: Main Flow terminates at /pr without Phase 8 framing and rules <= 20,000 bytes
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.internal.verify_integrity import MAX_EXPANDED_RULE_BYTES, ManifestValidator


def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


def _extract_between(text: str, start_marker: str, end_marker: str) -> str:
    start_idx = text.find(start_marker)
    if start_idx == -1:
        raise AssertionError(f"Start marker not found: {start_marker!r}")
    end_idx = text.find(end_marker, start_idx + len(start_marker))
    if end_idx == -1:
        raise AssertionError(f"End marker not found after {start_marker!r}: {end_marker!r}")
    return text[start_idx:end_idx]


class TestRetroEcosystemRepositioning(unittest.TestCase):
    """Contract tests enforcing [ECO-FLOW-01], [MOD-COCKPIT-01], [EXCL-01]/[EXCL-02], [BIFUR-02]/[EDGE-BIFUR-02]."""

    def test_ask_matt_moves_retro_from_main_flow_to_engineering(self) -> None:
        content = _read("skills/ask-matt/SKILL.md")

        s_main = _extract_between(content, 'subgraph S_MAIN["3. The Main Flow', "end")
        self.assertNotIn("MF7", s_main)
        self.assertNotIn("/retro", s_main)
        self.assertIn('MF6["/pr', s_main)

        s_eng = _extract_between(content, 'subgraph S_ENG["4. Engineering Operations"]', "end")
        self.assertNotIn("MF7", s_eng)
        self.assertIn("/retro", s_eng)

        sec_main = _extract_between(
            content,
            "## 3. The Main Flow: Inception to Shipped Code",
            "## 4. Engineering Operations: Specialized Multipliers",
        )
        self.assertNotIn("/retro", sec_main)
        self.assertNotIn("8. **`/retro`**", sec_main)
        self.assertIn("7. **`/pr`**", sec_main)

        sec_eng = _extract_between(
            content,
            "## 4. Engineering Operations: Specialized Multipliers",
            "## 5. Reference & Productivity Skills",
        )
        self.assertIn("/retro", sec_eng)

        matrix = content[content.index("## Routing Quick-Reference Matrix") :]
        retro_rows = [line for line in matrix.splitlines() if "`/retro`" in line or "Run `/retro`" in line]
        self.assertEqual(len(retro_rows), 1, f"Expected exactly 1 matrix row for /retro, got: {retro_rows}")
        self.assertIn("`engineering`", retro_rows[0])
        self.assertNotIn("`main-flow`", retro_rows[0])

    def test_catalog_docs_reflect_5_main_flow_9_engineering_25_total(self) -> None:
        agents_md = _read("AGENTS.md")
        self.assertIn("Standalone Skills Completed (25 / 25)", agents_md)
        self.assertIn("### Main Flow (5)", agents_md)
        self.assertNotIn("### Main Flow (6)", agents_md)
        self.assertIn("### Engineering (9)", agents_md)
        self.assertNotIn("### Engineering (8)", agents_md)

        agents_main = _extract_between(agents_md, "### Main Flow (5)", "### Shaping (3)")
        self.assertNotIn("skills/retro/", agents_main)
        for skill in ("grill-with-docs", "to-spec", "to-tickets", "implement", "code-review"):
            self.assertIn(f"skills/{skill}/", agents_main)

        agents_eng = _extract_between(agents_md, "### Engineering (9)", "### Reference Skills (5)")
        self.assertIn("skills/retro/", agents_eng)

        project_state = _read("PROJECT_STATE.md")
        self.assertIn("Completed Skills (25 / 25)", project_state)
        self.assertIn("### 🔄 Main Flow (5 Skills)", project_state)
        self.assertNotIn("### 🔄 Main Flow (6 Skills)", project_state)
        self.assertIn("### ⚙️ Engineering (9 Skills)", project_state)
        self.assertNotIn("### ⚙️ Engineering (8 Skills)", project_state)

        ps_main = _extract_between(project_state, "### 🔄 Main Flow (5 Skills)", "### 🧭 Shaping (3 Skills)")
        self.assertNotIn("`retro`", ps_main)
        for skill in ("grill-with-docs", "to-spec", "to-tickets", "implement", "code-review"):
            self.assertIn(f"**`{skill}`**", ps_main)

        ps_eng = _extract_between(project_state, "### ⚙️ Engineering (9 Skills)", "### 📚 Reference Skills (5 Skills)")
        retro_table_rows = [line for line in ps_eng.splitlines() if "**`retro`**" in line]
        self.assertEqual(len(retro_table_rows), 1)
        self.assertIn("`engineering`", retro_table_rows[0])
        self.assertNotIn("`main-flow`", retro_table_rows[0])

        arch_md = _read("ARCHITECTURE.md")
        self.assertIn("25-skill", arch_md)
        s_main_match = re.search(r'S_MAIN\["([^"]+)"\]', arch_md)
        s_eng_match = re.search(r'S_ENG\["([^"]+)"\]', arch_md)
        self.assertIsNotNone(s_main_match, "Expected S_MAIN node in ARCHITECTURE.md")
        self.assertIsNotNone(s_eng_match, "Expected S_ENG node in ARCHITECTURE.md")
        assert s_main_match is not None and s_eng_match is not None
        self.assertIn("Main Flow (5)", s_main_match.group(1))
        self.assertNotIn("retro", s_main_match.group(1))
        self.assertIn("Engineering (9)", s_eng_match.group(1))
        self.assertIn("retro", s_eng_match.group(1))

    def test_to_tickets_runbook_aligns_to_three_stage_main_flow(self) -> None:
        content = _read("skills/to-tickets/SKILL.md")
        self.assertIn("Three-Stage", content)
        self.assertNotIn("Four-Stage", content)
        self.assertNotIn("4-stage", content)
        self.assertNotIn("Stage IV", content)
        self.assertNotIn("Phase 8", content)
        self.assertNotIn("/retro", content)
        self.assertIn("Stage I", content)
        self.assertIn("Stage II", content)
        self.assertIn("Stage III", content)
        self.assertIn("Phases 5-7", content)

    def test_prompt_exclusivity_scopes_main_flow_and_forbids_retro_emission(self) -> None:
        implement_skill = _read("skills/implement/SKILL.md")
        self.assertNotIn("Phase 8", implement_skill)
        self.assertNotIn("Stage IV", implement_skill)
        excl_line = next(
            (line for line in implement_skill.splitlines() if "Command Center Prompt Exclusivity ([EXCL-01])" in line),
            "",
        )
        self.assertTrue(excl_line, "Missing [EXCL-01] line in skills/implement/SKILL.md")
        self.assertIn("`/implement`, `/code-review`, `/security-audit`, `/pr`", excl_line)
        self.assertIn("Main Flow", excl_line)

        supp_line = next(
            (line for line in implement_skill.splitlines() if "Worker Downstream Prompt Suppression ([EXCL-02])" in line),
            "",
        )
        self.assertTrue(supp_line, "Missing [EXCL-02] line in skills/implement/SKILL.md")
        self.assertIn("/retro", supp_line)

        rat_ref = _read("skills/implement/references/rationalizations-and-red-flags.md")
        self.assertNotIn("Phase 8", rat_ref)
        self.assertNotIn("Stage IV", rat_ref)
        rat_excl_line = next(
            (line for line in rat_ref.splitlines() if "Command Center Prompt Exclusivity ([EXCL-01], [EXCL-02])" in line),
            "",
        )
        self.assertTrue(rat_excl_line, "Missing [EXCL-01]/[EXCL-02] row in rationalizations-and-red-flags.md")
        self.assertIn("`/implement`, `/code-review`, `/security-audit`, `/pr`", rat_excl_line)
        self.assertIn("/retro", rat_excl_line)

        code_review = _read("skills/code-review/SKILL.md")
        self.assertNotIn("Phase 8", code_review)
        self.assertNotIn("Stage IV", code_review)
        self.assertIn("/retro", code_review)
        self.assertIn("[EXCL-01]", code_review)
        self.assertIn("[EXCL-02]", code_review)

    def test_pr_and_guardrails_terminate_main_flow_at_pr_and_preserve_rule_budget(self) -> None:
        pr_skill = _read("skills/pr/SKILL.md")
        self.assertNotIn("Phase 8", pr_skill)
        self.assertNotIn("Stage IV", pr_skill)
        self.assertIn("[EDGE-BIFUR-02]", pr_skill)
        self.assertIn("[BIFUR-02]", pr_skill)
        self.assertIn("/retro", pr_skill)
        self.assertRegex(pr_skill, r"(?i)forbid|forbidden|prohibit")

        guardrails = _read("rules/gemini-behavior-guardrails.md")
        self.assertNotIn("Phase 8", guardrails)
        self.assertNotIn("Stage IV", guardrails)
        self.assertIn("[EDGE-BIFUR-02]", guardrails)
        self.assertIn("[BIFUR-02]", guardrails)
        self.assertIn("/retro", guardrails)
        self.assertRegex(guardrails, r"\[EDGE-BIFUR-02\].*forbid.*/retro")

        rules_agents = _read("rules/AGENTS.md")
        self.assertNotIn("Phase 8", rules_agents)
        self.assertNotIn("Stage IV", rules_agents)
        self.assertIn("[BIFUR-02]", rules_agents)
        self.assertIn("[EDGE-BIFUR-02]", rules_agents)

        validator = ManifestValidator()
        expanded_bytes, errors = validator.validate_rule_size_limit(REPO_ROOT)
        self.assertEqual(errors, [], f"Rule size validation errors: {errors}")
        self.assertLessEqual(
            expanded_bytes,
            MAX_EXPANDED_RULE_BYTES,
            f"Expanded rules/AGENTS.md ({expanded_bytes} bytes) exceeds {MAX_EXPANDED_RULE_BYTES} bytes",
        )


if __name__ == "__main__":
    unittest.main()
