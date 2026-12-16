"""
tests/test_swarm_model_tier_hint.py

Public-seam behavior tests for Ticket 02: Optional Model Tier Advisory Hint
in Ticket Templates with Zero-Schema Backward Compatibility:
- [TIER-HINT-01] Optional Template Header Placement & Parser/Validator Reuse
- [ERR-TIER-HINT-01] Required Metadata Preservation & Malformed Hint Rejection Policy
- [EDGE-TIER-HINT-01] Legacy Ticket & state.json v2 Compatibility (Zero Schema Mutation)
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.agy_matt.dag import (  # noqa: E402
    TicketMarkdownMetadata,
    parse_ticket_markdown,
    validate_dag,
)
from scripts.agy_matt.state import (  # noqa: E402
    SCHEMA_VERSION,
    FeatureState,
    TicketState,
    load_state,
)
from scripts.internal.verify_integrity import (  # noqa: E402
    FrontmatterValidator,
    ManifestValidator,
)

RESOURCES_DIR: Path = REPO_ROOT / "skills" / "to-tickets" / "resources"
LOCAL_TEMPLATE_PATH: Path = RESOURCES_DIR / "ticket-template-local.md"
GITHUB_TEMPLATE_PATH: Path = RESOURCES_DIR / "ticket-template-github.md"

DISALLOWED_VENDOR_SLUG_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bgemini-[0-9]", re.IGNORECASE),
    re.compile(r"\bclaude-[0-9]", re.IGNORECASE),
    re.compile(r"\bgpt-[0-9]", re.IGNORECASE),
    re.compile(r"""\b[Mm]odel:\s*["']?(?:pro|flash)\b["']?"""),
    re.compile(r"--model=(?:pro|flash)\b", re.IGNORECASE),
)


def _extract_header_block(content: str) -> str:
    """Return the top metadata header block preceding '## What to build:'."""
    marker = "## What to build:"
    idx = content.find(marker)
    if idx == -1:
        return content
    return content[:idx]


def _sample_state_payload(feature_slug: str) -> dict[str, object]:
    """Build a minimal valid schemaVersion == 2 state.json payload without model tier keys."""
    return {
        "schemaVersion": 2,
        "feature": feature_slug,
        "title": "Legacy Feature",
        "mission": "Verify zero-schema backward compatibility.",
        "branch": f"feat/{feature_slug}",
        "createdAt": "2026-12-16T06:00:00Z",
        "updatedAt": "2026-12-16T06:05:00Z",
        "activePhase": "implementation",
        "phases": {
            "1": {"status": "✅ completed", "deliverable": "`GLOSSARY.md`, `docs/adr/`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "2": {"status": "✅ completed", "deliverable": f"`.scratch/{feature_slug}/spec.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "3": {"status": "✅ completed", "deliverable": f"`.scratch/{feature_slug}/issues/*.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "4": {"status": "🟡 in-progress (0/1 resolved)", "deliverable": "Verified Commits on HEAD", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "5": {"status": "⬜ pending", "deliverable": f"`.scratch/{feature_slug}/code-review.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "6": {"status": "⬜ pending", "deliverable": f"`.scratch/{feature_slug}/security-audit.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "7": {"status": "⬜ pending", "deliverable": "Draft PR & Spec Reconciliation", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
        },
        "tickets": {
            "01": {
                "file": "01-legacy.md",
                "title": "Legacy Ticket",
                "blockers": [],
                "seam": "scripts/agy_matt/dag.py#parse_ticket_markdown",
                "status": "ready-for-agent",
                "commitSha": None,
                "claimedBy": None,
                "claimedAt": None,
                "resolvedAt": None,
                "stage": None,
            },
        },
        "reviewedCommits": [],
    }


class TestSwarmModelTierHint(unittest.TestCase):
    """Behavior tests for optional **Model Tier:** ticket template metadata and compatibility."""

    def test_tier_hint_01_template_header_placement_and_guidance(self) -> None:
        """[TIER-HINT-01] Both ticket templates declare optional **Model Tier:** directly below **Guardrails:**."""
        for template_path in (LOCAL_TEMPLATE_PATH, GITHUB_TEMPLATE_PATH):
            with self.subTest(template=template_path.name):
                self.assertTrue(template_path.is_file(), f"Missing template: {template_path}")
                content = template_path.read_text(encoding="utf-8")
                header = _extract_header_block(content)
                header_lines = header.splitlines()

                guardrails_idx: int | None = None
                model_tier_idx: int | None = None
                for idx, line in enumerate(header_lines):
                    if line.startswith("**Guardrails:**"):
                        guardrails_idx = idx
                    if line.startswith("**Model Tier:**"):
                        model_tier_idx = idx

                self.assertIsNotNone(guardrails_idx, f"{template_path.name} missing **Guardrails:** in header")
                self.assertIsNotNone(model_tier_idx, f"{template_path.name} missing **Model Tier:** in header")
                assert guardrails_idx is not None and model_tier_idx is not None
                self.assertEqual(
                    model_tier_idx,
                    guardrails_idx + 1,
                    f"{template_path.name} must place **Model Tier:** directly below **Guardrails:**",
                )

                tier_line = header_lines[model_tier_idx]
                tier_lower = tier_line.lower()
                self.assertIn("optional", tier_lower)
                self.assertIn("fast | strong", tier_lower)
                self.assertIn("hydrogen", tier_lower)
                self.assertIn("neon", tier_lower)
                self.assertIn("inherit", tier_lower)
                self.assertIn("high-risk floor", tier_lower)
                self.assertIn("operator override", tier_lower)

                for pattern in DISALLOWED_VENDOR_SLUG_PATTERNS:
                    self.assertIsNone(
                        pattern.search(content),
                        f"{template_path.name} must not contain hardcoded vendor/legacy model slug matching {pattern.pattern!r}",
                    )
                for hygiene_pattern, desc in FrontmatterValidator.POLY_HYGIENE_PATTERNS:
                    self.assertIsNone(
                        hygiene_pattern.search(content),
                        f"{template_path.name} triggered polyglot hygiene pattern ({desc})",
                    )

    def test_tier_hint_01_validator_and_parser_reuse(self) -> None:
        """[TIER-HINT-01] ManifestValidator and parse_ticket_markdown work unchanged with Model Tier hints."""
        validator = ManifestValidator()
        scanned, errors = validator.validate_ticket_templates(RESOURCES_DIR)
        self.assertEqual(scanned, 2)
        self.assertEqual(errors, [], f"Expected zero validation errors, got: {[e.format(REPO_ROOT) for e in errors]}")

        with tempfile.TemporaryDirectory() as tmpdir:
            issues_dir = Path(tmpdir) / ".scratch" / "tier-demo" / "issues"
            issues_dir.mkdir(parents=True)

            fast_ticket = issues_dir / "01-fast-leaf.md"
            fast_ticket.write_text(
                textwrap.dedent(
                    """\
                    # 01: Fast Leaf Slice

                    **Status:** ready-for-agent
                    **Blocked by:** None
                    **Context:** .scratch/tier-demo/spec.md#L1-L20
                    **Seam:** skills/to-tickets/resources/ticket-template-local.md#Model-Tier
                    **Must Not Touch:** scripts/agy_matt/dag.py
                    **Verification:** python3 -m unittest tests/test_swarm_model_tier_hint.py -v
                    **Guardrails:** Follow TDD Red-Green-Refactor.
                    **Model Tier:** fast

                    ## What to build:
                    Leaf slice.
                    """
                ),
                encoding="utf-8",
            )

            strong_ticket = issues_dir / "02-strong-seam.md"
            strong_ticket.write_text(
                textwrap.dedent(
                    """\
                    # 02: Strong Schema Seam

                    **Status:** resolved
                    **Blocked by:** 01
                    **Context:** .scratch/tier-demo/spec.md#L21-L50
                    **Seam:** scripts/agy_matt/state.py#load_state
                    **Must Not Touch:** skills/to-tickets/resources/ticket-template-local.md
                    **Verification:** python3 -m unittest tests/test_agy_matt_state.py -v
                    **Guardrails:** Follow TDD Red-Green-Refactor.
                    **Model Tier:** strong
                    **Verified Commit:** deadbeef1234

                    ## What to build:
                    Strong seam.
                    """
                ),
                encoding="utf-8",
            )

            fast_meta = parse_ticket_markdown(fast_ticket)
            self.assertEqual(fast_meta.tid, "01")
            self.assertEqual(fast_meta.title, "01: Fast Leaf Slice")
            self.assertEqual(fast_meta.status, "ready-for-agent")
            self.assertEqual(fast_meta.blockers, ())
            self.assertEqual(fast_meta.seam, "skills/to-tickets/resources/ticket-template-local.md#Model-Tier")
            self.assertIsNone(fast_meta.commit_sha)

            strong_meta = parse_ticket_markdown(strong_ticket)
            self.assertEqual(strong_meta.tid, "02")
            self.assertEqual(strong_meta.title, "02: Strong Schema Seam")
            self.assertEqual(strong_meta.status, "resolved")
            self.assertEqual(strong_meta.blockers, ("01",))
            self.assertEqual(strong_meta.seam, "scripts/agy_matt/state.py#load_state")
            self.assertEqual(strong_meta.commit_sha, "deadbeef1234")

            dag_res = validate_dag(issues_dir)
            self.assertTrue(dag_res.is_valid, f"DAG validation failed: {dag_res.errors}")
            self.assertEqual(dag_res.topological_order, ["01", "02"])

    def test_err_tier_hint_01_required_metadata_preserved_and_malformed_hint_policy(self) -> None:
        """[ERR-TIER-HINT-01] Missing required keys still raise TEMPLATE_MISSING_METADATA and malformed hints are documented as disallowed."""
        for template_path in (LOCAL_TEMPLATE_PATH, GITHUB_TEMPLATE_PATH):
            with self.subTest(template=template_path.name):
                tier_line_match = re.search(
                    r"^\*\*Model Tier:\*\*[^\n]+$",
                    template_path.read_text(encoding="utf-8"),
                    re.MULTILINE,
                )
                self.assertIsNotNone(tier_line_match, f"{template_path.name} missing **Model Tier:** line")
                assert tier_line_match is not None
                tier_line_lower = tier_line_match.group(0).lower()
                for disallowed_token in ("carbon", "sonnet", "opus", "blank", "disallowed", "fall back"):
                    self.assertIn(
                        disallowed_token,
                        tier_line_lower,
                        f"{template_path.name} **Model Tier:** guidance must mention {disallowed_token!r}",
                    )

        base_lines: list[str] = [
            "# <NN>: <Ticket Title>",
            "**Status:** ready-for-agent",
            "**Blocked by:** None",
            "**Context:** .scratch/demo/spec.md#L1-L10",
            "**Seam:** scripts/agy_matt/dag.py#parse_ticket_markdown",
            "**Must Not Touch:** None",
            "**Verification:** python3 -m unittest tests/test_swarm_model_tier_hint.py -v",
            "**Guardrails:** Follow TDD Red-Green-Refactor.",
            "**Model Tier:** fast",
        ]

        validator = ManifestValidator()
        for required_key in ManifestValidator.REQUIRED_TICKET_METADATA_KEYS:
            with self.subTest(omitted_key=required_key):
                mutated = "\n".join(line for line in base_lines if not line.startswith(required_key)) + "\n"
                self.assertIn("**Model Tier:** fast", mutated)
                with tempfile.TemporaryDirectory() as tmpdir:
                    tmp_path = Path(tmpdir)
                    (tmp_path / "ticket-template-local.md").write_text(mutated, encoding="utf-8")
                    (tmp_path / "ticket-template-github.md").write_text(mutated, encoding="utf-8")
                    scanned, errors = validator.validate_ticket_templates(tmp_path)
                    self.assertEqual(scanned, 2)
                    self.assertTrue(
                        any(e.category == "TEMPLATE_MISSING_METADATA" for e in errors),
                        f"Expected TEMPLATE_MISSING_METADATA when omitting {required_key}, got: {errors}",
                    )

        # Also verify malformed/excluded hint values do not break parse_ticket_markdown()
        with tempfile.TemporaryDirectory() as tmpdir:
            for idx, bad_hint in enumerate(("carbon", "sonnet", "opus", ""), start=1):
                ticket_file = Path(tmpdir) / f"{idx:02d}-malformed.md"
                ticket_file.write_text(
                    textwrap.dedent(
                        f"""\
                        # {idx:02d}: Malformed Hint Ticket

                        **Status:** ready-for-agent
                        **Blocked by:** None
                        **Context:** .scratch/demo/spec.md#L1-L10
                        **Seam:** skills/to-tickets/resources/ticket-template-local.md#Model-Tier
                        **Must Not Touch:** None
                        **Verification:** python3 -m unittest tests/test_swarm_model_tier_hint.py -v
                        **Guardrails:** Follow TDD.
                        **Model Tier:** {bad_hint}
                        """
                    ),
                    encoding="utf-8",
                )
                meta = parse_ticket_markdown(ticket_file)
                self.assertEqual(meta.tid, f"{idx:02d}")
                self.assertEqual(meta.status, "ready-for-agent")

    def test_edge_tier_hint_01_legacy_ticket_and_state_v2_compatibility(self) -> None:
        """[EDGE-TIER-HINT-01] Legacy tickets without Model Tier parse cleanly and hydrate state.json v2."""
        self.assertEqual(SCHEMA_VERSION, 2)
        for key in ManifestValidator.REQUIRED_TICKET_METADATA_KEYS:
            self.assertNotIn("model tier", key.lower())
        self.assertNotIn("model_tier", TicketMarkdownMetadata.__dataclass_fields__)
        self.assertNotIn("modelTier", TicketState.__dataclass_fields__)
        self.assertNotIn("model_tier", TicketState.__dataclass_fields__)

        with tempfile.TemporaryDirectory() as tmpdir:
            feature_dir = Path(tmpdir) / ".scratch" / "legacy-feature"
            issues_dir = feature_dir / "issues"
            issues_dir.mkdir(parents=True)

            legacy_ticket = issues_dir / "01-legacy.md"
            legacy_ticket.write_text(
                textwrap.dedent(
                    """\
                    # 01: Legacy Ticket

                    **Status:** ready-for-agent
                    **Blocked by:** None
                    **Context:** .scratch/legacy-feature/spec.md#L1-L15
                    **Seam:** scripts/agy_matt/dag.py#parse_ticket_markdown
                    **Must Not Touch:** None
                    **Verification:** python3 -m unittest tests/test_agy_matt_dag.py -v
                    **Guardrails:** Follow TDD Red-Green-Refactor.

                    ## What to build:
                    Legacy ticket omitting Model Tier entirely.
                    """
                ),
                encoding="utf-8",
            )

            state_file = feature_dir / "state.json"
            state_file.write_text(
                json.dumps(_sample_state_payload("legacy-feature"), indent=2),
                encoding="utf-8",
            )

            parsed = parse_ticket_markdown(legacy_ticket)
            self.assertEqual(parsed.tid, "01")
            self.assertEqual(parsed.title, "01: Legacy Ticket")
            self.assertEqual(parsed.status, "ready-for-agent")
            self.assertEqual(parsed.blockers, ())
            self.assertEqual(parsed.seam, "scripts/agy_matt/dag.py#parse_ticket_markdown")
            self.assertIsNone(parsed.commit_sha)

            loaded_state = load_state(feature_dir)
            self.assertIsInstance(loaded_state, FeatureState)
            self.assertEqual(loaded_state.schemaVersion, 2)
            self.assertEqual(loaded_state.feature, "legacy-feature")
            self.assertIn("01", loaded_state.tickets)
            self.assertEqual(loaded_state.tickets["01"].file, "01-legacy.md")
            self.assertEqual(loaded_state.tickets["01"].status, "ready-for-agent")


if __name__ == "__main__":
    unittest.main()
