"""
tests/test_agy_matt_state.py

Public-seam behavior tests for the Feature State Store (`scripts/agy_matt/state.py`):
- [STATE-01] Schema-validated state.json v2 atomic persistence
- [STATE-02] Safe lazy one-time migration from legacy session.json
- [ERR-STATE-01] Strict boundary validation rejecting corrupt/invalid state.json
- [ERR-STATE-02] Atomic write failure safety in read-only directory
- [EDGE-STATE-03] Coexisting state.json strictly supersedes stale session.json
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.agy_matt.state import (
    FeatureState,
    PathConfinementError,
    PhaseState,
    StateConflictError,
    StatePersistenceError,
    StateValidationError,
    TicketState,
    claim_ticket,
    load_state,
    migrate_legacy_session,
    normalize_commit_sha,
    resolve_feature_dir,
    resolve_ticket,
    save_state,
    short_commit_sha,
    unclaim_ticket,
    validate_feature_slug,
)


def _default_phases() -> dict[str, PhaseState]:
    return {
        "1": PhaseState(status="✅ completed", deliverable="`GLOSSARY.md`, `docs/adr/`"),
        "2": PhaseState(status="✅ completed", deliverable="`.scratch/demo/spec.md`"),
        "3": PhaseState(status="✅ completed", deliverable="`.scratch/demo/issues/*.md`"),
        "4": PhaseState(status="🟡 in-progress (1/2 resolved)", deliverable="Verified Commits on HEAD"),
        "5": PhaseState(status="⬜ pending", deliverable="`.scratch/demo/code-review.md`", verdict=None, fixLoopCount=0),
        "6": PhaseState(status="⬜ pending", deliverable="`.scratch/demo/security-audit.md`", verdict=None, fixLoopCount=0),
        "7": PhaseState(status="⬜ pending", deliverable="Draft PR & Spec Reconciliation"),
    }


def _valid_state_payload() -> dict[str, object]:
    return {
        "schemaVersion": 2,
        "feature": "demo-feature",
        "title": "Demo Feature",
        "mission": "Deliver Demo Feature safely.",
        "branch": "feat/demo-feature",
        "createdAt": "2026-11-26T12:00:00Z",
        "updatedAt": "2026-11-26T12:05:00Z",
        "activePhase": "implementation",
        "phases": {
            "1": {"status": "✅ completed", "deliverable": "`GLOSSARY.md`, `docs/adr/`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "2": {"status": "✅ completed", "deliverable": "`.scratch/demo-feature/spec.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "3": {"status": "✅ completed", "deliverable": "`.scratch/demo-feature/issues/*.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "4": {"status": "🟡 in-progress (1/2 resolved)", "deliverable": "Verified Commits on HEAD", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "5": {"status": "⬜ pending", "deliverable": "`.scratch/demo-feature/code-review.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "6": {"status": "⬜ pending", "deliverable": "`.scratch/demo-feature/security-audit.md`", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
            "7": {"status": "⬜ pending", "deliverable": "Draft PR & Spec Reconciliation", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
        },
        "tickets": {
            "01": {
                "file": "01-core-store.md",
                "title": "Core Store",
                "blockers": [],
                "seam": "scripts/agy_matt/state.py#load_state",
                "status": "resolved",
                "commitSha": "a480929a480929a480929a480929a480929a4809",
                "claimedBy": "worker-1",
                "claimedAt": "2026-11-26T12:01:00Z",
                "resolvedAt": "2026-11-26T12:04:00Z",
                "stage": "BUILDER_GREEN",
            },
        },
        "reviewedCommits": ["a480929a480929a480929a480929a480929a4809"],
    }


def _as_object_dict(value: object) -> dict[str, object]:
    assert isinstance(value, dict), f"Expected dict, got {type(value).__name__}"
    return {str(k): v for k, v in value.items()}


class TestFeatureStateStore(unittest.TestCase):
    def test_state_01_save_state_v2_atomic_persistence(self) -> None:
        """[STATE-01] save_state writes schemaVersion 2 JSON atomically with zero .tmp leftovers."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "demo-feature"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            (issues_dir / "01-core.md").write_text("# 01: Core\n**Status:** resolved\n**Blocked by:** None\n", encoding="utf-8")
            (issues_dir / "02-api.md").write_text("# 02: API\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")

            state = FeatureState(
                schemaVersion=2,
                feature="demo-feature",
                title="Demo Feature",
                mission="Deliver Demo Feature end-to-end.",
                branch="feat/demo-feature",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:10:00Z",
                activePhase="implementation",
                phases=_default_phases(),
                tickets={
                    "01": TicketState(
                        file="01-core.md",
                        title="Core",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#load_state",
                        status="resolved",
                        commitSha="deadbeef0123456789abcdef0123456789abcdef",
                        resolvedAt="2026-11-26T12:05:00Z",
                    ),
                    "02": TicketState(
                        file="02-api.md",
                        title="API",
                        blockers=["01"],
                        seam="scripts/agy_matt/api.py#run",
                        status="ready-for-agent",
                    ),
                },
                reviewedCommits=["deadbeef0123456789abcdef0123456789abcdef"],
            )

            written_path = save_state(feat_dir, state)
            self.assertEqual(written_path, feat_dir / "state.json")
            self.assertTrue(written_path.is_file())

            tmp_leftovers = [p.name for p in feat_dir.iterdir() if ".tmp" in p.name]
            self.assertEqual(tmp_leftovers, [])

            raw = json.loads(written_path.read_text(encoding="utf-8"))
            self.assertEqual(raw["schemaVersion"], 2)
            for key in (
                "schemaVersion",
                "feature",
                "title",
                "mission",
                "branch",
                "createdAt",
                "updatedAt",
                "activePhase",
                "phases",
                "tickets",
                "reviewedCommits",
            ):
                self.assertIn(key, raw)

            self.assertEqual(set(raw["phases"].keys()), {"1", "2", "3", "4", "5", "6", "7"})
            self.assertEqual(set(raw["tickets"].keys()), {"01", "02"})
            self.assertIsInstance(raw["tickets"]["02"]["blockers"], list)
            self.assertEqual(raw["tickets"]["02"]["blockers"], ["01"])

            reloaded = load_state(feat_dir)
            self.assertEqual(reloaded, state)

    def test_state_02_lazy_migration_from_legacy_session_json(self) -> None:
        """[STATE-02] load_state and migrate_legacy_session synthesize state.json v2 once without mutating session.json."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "legacy-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            (issues_dir / "01-init.md").write_text(
                textwrap.dedent("""\
                    # 01: Init Module
                    **Status:** resolved
                    **Blocked by:** None
                    **Seam:** scripts/agy_matt/state.py#load_state
                    **Verified Commit:** A480929
                """),
                encoding="utf-8",
            )
            (issues_dir / "02-next.md").write_text(
                textwrap.dedent("""\
                    # 02: Next Module
                    **Status:** ready-for-agent
                    **Blocked by:** 01
                    **Seam:** scripts/agy_matt/dag.py#validate_dag
                """),
                encoding="utf-8",
            )

            legacy_session = {
                "feature": "legacy-feat",
                "createdAt": "2026-11-26T10:00:00Z",
                "activePhase": "code-review",
                "fixLoopCount": 1,
                "reviewedCommits": ["A480929", "deadbeef"],
                "phaseOverrides": {
                    "5": "🔄 fix-loop (attempt 1/2)",
                    "security-audit": "⬜ pending",
                },
                "branch": "feat/legacy-feat",
                "remediated": True,
                "commitSha": "CAFEBABE",
                "failingPhase": "5",
                "auditBypassed": False,
            }
            session_path = feat_dir / "session.json"
            original_session_bytes = (json.dumps(legacy_session, indent=2) + "\n").encode("utf-8")
            session_path.write_bytes(original_session_bytes)

            migrated = load_state(feat_dir)
            state_path = feat_dir / "state.json"
            self.assertTrue(state_path.is_file())
            self.assertEqual(session_path.read_bytes(), original_session_bytes)

            self.assertEqual(migrated.schemaVersion, 2)
            self.assertEqual(migrated.feature, "legacy-feat")
            self.assertEqual(migrated.createdAt, "2026-11-26T10:00:00Z")
            self.assertEqual(migrated.branch, "feat/legacy-feat")
            self.assertEqual(migrated.activePhase, "code-review")
            self.assertEqual(migrated.phases["5"].status, "🔄 fix-loop (attempt 1/2)")
            self.assertEqual(migrated.phases["5"].fixLoopCount, 1)
            self.assertEqual(migrated.phases["6"].status, "⬜ pending")
            self.assertIn("a480929", migrated.reviewedCommits)
            self.assertIn("deadbeef", migrated.reviewedCommits)
            self.assertIn("cafebabe", migrated.reviewedCommits)

            self.assertEqual(set(migrated.tickets.keys()), {"01", "02"})
            self.assertEqual(migrated.tickets["01"].status, "resolved")
            self.assertEqual(migrated.tickets["01"].commitSha, "a480929")
            self.assertEqual(migrated.tickets["02"].blockers, ["01"])
            self.assertEqual(migrated.tickets["02"].seam, "scripts/agy_matt/dag.py#validate_dag")

            # Mutate session.json to prove subsequent load_state() reads state.json directly
            stale_session = dict(legacy_session)
            stale_session["activePhase"] = "stale-phase-ignored"
            session_path.write_text(json.dumps(stale_session), encoding="utf-8")

            second_load = load_state(feat_dir)
            self.assertEqual(second_load.activePhase, "code-review")

        # Also verify explicit migrate_legacy_session() with featureSlug fallback
        with tempfile.TemporaryDirectory() as tmpdir2:
            feat_dir2 = Path(tmpdir2) / ".scratch" / "slug-fallback"
            (feat_dir2 / "issues").mkdir(parents=True)
            session_path2 = feat_dir2 / "session.json"
            legacy_slug_session = {
                "featureSlug": "slug-fallback",
                "createdAt": "2026-11-26T11:00:00Z",
                "activePhase": "implementation",
                "fixLoopCount": 0,
                "reviewedCommits": [],
                "phaseOverrides": {"5": "✅ completed"},
                "auditBypassed": True,
            }
            orig_bytes2 = json.dumps(legacy_slug_session).encode("utf-8")
            session_path2.write_bytes(orig_bytes2)

            migrated2 = migrate_legacy_session(feat_dir2)
            self.assertEqual(migrated2.feature, "slug-fallback")
            self.assertEqual(migrated2.phases["5"].status, "✅ completed")
            self.assertIn("bypassed", migrated2.phases["6"].status.lower())
            self.assertEqual(session_path2.read_bytes(), orig_bytes2)
            self.assertTrue((feat_dir2 / "state.json").is_file())

    def test_err_state_01_boundary_validation_rejects_corrupt_state(self) -> None:
        """[ERR-STATE-01] load_state rejects invalid JSON, schemaVersion, phases, tickets, fixLoopCount, blockers, and commitSha without mutating file."""
        cases: list[tuple[str, str, str]] = []

        # 1. Truncated JSON
        cases.append(("truncated_json", '{"schemaVersion": 2, "feature": ', "state.json"))

        # 2. Unsupported schemaVersion (99, "2", bool)
        for bad_ver in (99, "2", True):
            payload = _valid_state_payload()
            payload["schemaVersion"] = bad_ver
            cases.append((f"bad_schemaVersion_{bad_ver!r}", json.dumps(payload), "schemaVersion"))

        # 3. Non-mapping phases / tickets
        payload_bad_phases = _valid_state_payload()
        payload_bad_phases["phases"] = ["1", "2"]
        cases.append(("non_mapping_phases", json.dumps(payload_bad_phases), "phases"))

        payload_bad_tickets = _valid_state_payload()
        payload_bad_tickets["tickets"] = ["01"]
        cases.append(("non_mapping_tickets", json.dumps(payload_bad_tickets), "tickets"))

        # 4. Phase key outside "1".."7" and missing phase key
        payload_extra_phase = _valid_state_payload()
        phases_extra = _as_object_dict(payload_extra_phase["phases"])
        phases_extra["9"] = {"status": "⬜ pending", "deliverable": "extra", "verdict": None, "fixLoopCount": 0, "updatedAt": None}
        payload_extra_phase["phases"] = phases_extra
        cases.append(("phase_key_outside_1_7", json.dumps(payload_extra_phase), "phases"))

        payload_missing_phase = _valid_state_payload()
        phases_missing = _as_object_dict(payload_missing_phase["phases"])
        del phases_missing["7"]
        payload_missing_phase["phases"] = phases_missing
        cases.append(("missing_phase_7", json.dumps(payload_missing_phase), "phases"))

        # 5. Negative fixLoopCount and bool fixLoopCount
        for bad_loop_name, bad_loop_val in (("negative", -1), ("bool", True)):
            payload_bad_loop = _valid_state_payload()
            phases_bad_loop = _as_object_dict(payload_bad_loop["phases"])
            p5 = _as_object_dict(phases_bad_loop["5"])
            p5["fixLoopCount"] = bad_loop_val
            phases_bad_loop["5"] = p5
            payload_bad_loop["phases"] = phases_bad_loop
            cases.append((f"{bad_loop_name}_fixLoopCount", json.dumps(payload_bad_loop), "fixLoopCount"))

        # 6. Non-list blockers and non-string items in blockers
        payload_bad_blockers = _valid_state_payload()
        t_dict = _as_object_dict(payload_bad_blockers["tickets"])
        t01 = _as_object_dict(t_dict["01"])
        t01["blockers"] = "00"
        t_dict["01"] = t01
        payload_bad_blockers["tickets"] = t_dict
        cases.append(("non_list_blockers", json.dumps(payload_bad_blockers), "blockers"))

        payload_bad_blocker_item = _valid_state_payload()
        t_dict_bi = _as_object_dict(payload_bad_blocker_item["tickets"])
        t01_bi = _as_object_dict(t_dict_bi["01"])
        t01_bi["blockers"] = [1]
        t_dict_bi["01"] = t01_bi
        payload_bad_blocker_item["tickets"] = t_dict_bi
        cases.append(("non_str_blocker_item", json.dumps(payload_bad_blocker_item), "blockers"))

        # 7. Malformed non-hex / bool / newline commitSha
        for sha_case, bad_sha in (
            ("injection", "abc; rm -rf /"),
            ("bool", True),
            ("newline", "deadbeef\n"),
            ("too_short", "abc"),
        ):
            payload_bad_sha = _valid_state_payload()
            t_dict2 = _as_object_dict(payload_bad_sha["tickets"])
            t01_2 = _as_object_dict(t_dict2["01"])
            t01_2["commitSha"] = bad_sha
            t_dict2["01"] = t01_2
            payload_bad_sha["tickets"] = t_dict2
            cases.append((f"malformed_commitSha_{sha_case}", json.dumps(payload_bad_sha), "commitSha"))

        # 8. Malformed reviewedCommits entry
        for rev_case, bad_rev in (
            ("injection", ["abc; rm -rf /"]),
            ("whitespace", ["  a480929  "]),
            ("non_list", "a480929"),
        ):
            payload_bad_rev = _valid_state_payload()
            payload_bad_rev["reviewedCommits"] = bad_rev
            cases.append((f"malformed_reviewedCommits_{rev_case}", json.dumps(payload_bad_rev), "reviewedCommits"))

        # 9. Non-object top-level JSON and schemaVersion None
        for root_case, root_text in (("array", "[]"), ("null", "null"), ("string", '"hello"')):
            cases.append((f"non_object_root_{root_case}", root_text, "root"))

        payload_none_ver = _valid_state_payload()
        payload_none_ver["schemaVersion"] = None
        cases.append(("none_schemaVersion", json.dumps(payload_none_ver), "schemaVersion"))

        # 10. Missing required top-level fields
        for missing_key in ("title", "mission", "branch", "reviewedCommits", "feature"):
            payload_missing = _valid_state_payload()
            del payload_missing[missing_key]
            cases.append((f"missing_top_level_{missing_key}", json.dumps(payload_missing), missing_key))

        # 11. Invalid ticket IDs (non-2-digit and mismatched with file prefix)
        for bad_tid in ("1", "001", "bad-id"):
            payload_bad_tid = _valid_state_payload()
            t_orig = _as_object_dict(payload_bad_tid["tickets"])
            t_entry = _as_object_dict(t_orig["01"])
            payload_bad_tid["tickets"] = {bad_tid: t_entry}
            cases.append((f"invalid_ticket_id_{bad_tid}", json.dumps(payload_bad_tid), "tickets"))

        payload_mismatch = _valid_state_payload()
        t_mm = _as_object_dict(payload_mismatch["tickets"])
        t01_mm = _as_object_dict(t_mm["01"])
        t01_mm["file"] = "02-mismatched.md"
        t_mm["01"] = t01_mm
        payload_mismatch["tickets"] = t_mm
        cases.append(("mismatched_ticket_file_id", json.dumps(payload_mismatch), "tickets.01.file"))

        for case_name, raw_text, expected_field in cases:
            with self.subTest(case=case_name):
                with tempfile.TemporaryDirectory() as tmpdir:
                    feat_dir = Path(tmpdir) / ".scratch" / "corrupt-feat"
                    feat_dir.mkdir(parents=True)
                    state_path = feat_dir / "state.json"
                    raw_bytes = raw_text.encode("utf-8")
                    state_path.write_bytes(raw_bytes)

                    with self.assertRaises(StateValidationError) as ctx:
                        load_state(feat_dir)

                    err_msg = str(ctx.exception)
                    self.assertIn(str(state_path), err_msg)
                    self.assertIn(expected_field, err_msg)
                    self.assertEqual(state_path.read_bytes(), raw_bytes)

        # 12. Non-UTF8 bytes in state.json must raise StateValidationError without mutating file
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "nonutf8-feat"
            feat_dir.mkdir(parents=True)
            state_path = feat_dir / "state.json"
            bad_bytes = b"\xff\xfe\x00\x80"
            state_path.write_bytes(bad_bytes)

            with self.assertRaises(StateValidationError) as ctx:
                load_state(feat_dir)
            self.assertIn(str(state_path), str(ctx.exception))
            self.assertEqual(state_path.read_bytes(), bad_bytes)

    def test_err_state_02_save_state_readonly_dir_preserves_existing_state(self) -> None:
        """[ERR-STATE-02] save_state raises StatePersistenceError on read-only dir without partial .tmp or clobbering."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "ro-feat"
            feat_dir.mkdir(parents=True)

            initial_state = FeatureState(
                schemaVersion=2,
                feature="ro-feat",
                title="Readonly Feature",
                mission="Preserve existing state on write error.",
                branch="feat/ro",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:00:00Z",
                activePhase="implementation",
                phases=_default_phases(),
                tickets={},
                reviewedCommits=[],
            )
            state_path = save_state(feat_dir, initial_state)
            original_bytes = state_path.read_bytes()

            updated_state = FeatureState(
                schemaVersion=2,
                feature="ro-feat",
                title="Updated Title",
                mission="Should not overwrite.",
                branch="feat/ro",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:30:00Z",
                activePhase="code-review",
                phases=_default_phases(),
                tickets={},
                reviewedCommits=["a480929"],
            )

            if os.geteuid() != 0:
                os.chmod(feat_dir, 0o555)
                try:
                    with self.assertRaises(StatePersistenceError) as ctx:
                        save_state(feat_dir, updated_state)
                    self.assertIsInstance(ctx.exception, OSError)
                finally:
                    os.chmod(feat_dir, 0o755)

            tmp_leftovers = [p.name for p in feat_dir.iterdir() if ".tmp" in p.name]
            self.assertEqual(tmp_leftovers, [])
            self.assertEqual(state_path.read_bytes(), original_bytes)

            with patch("scripts.agy_matt.state.os.replace", side_effect=OSError("simulated replace failure")):
                with self.assertRaises(StatePersistenceError):
                    save_state(feat_dir, updated_state)

            tmp_leftovers_after = [p.name for p in feat_dir.iterdir() if ".tmp" in p.name]
            self.assertEqual(tmp_leftovers_after, [])
            self.assertEqual(state_path.read_bytes(), original_bytes)

    def test_edge_state_03_existing_state_json_strictly_precedes_stale_session_json(self) -> None:
        """[EDGE-STATE-03] Coexisting state.json takes strict precedence over stale session.json without merging or mutation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "coexist-feat"
            feat_dir.mkdir(parents=True)

            phases = _default_phases()
            phases["5"] = PhaseState(
                status="✅ completed",
                deliverable="`.scratch/coexist-feat/code-review.md`",
                verdict="PASS",
                fixLoopCount=0,
                updatedAt="2026-11-26T13:00:00Z",
            )
            authoritative = FeatureState(
                schemaVersion=2,
                feature="coexist-feat",
                title="Coexist Feature",
                mission="State JSON wins.",
                branch="feat/coexist",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T13:00:00Z",
                activePhase="code-review",
                phases=phases,
                tickets={},
                reviewedCommits=["a480929"],
            )
            state_path = save_state(feat_dir, authoritative)
            state_bytes = state_path.read_bytes()

            stale_session = {
                "feature": "coexist-feat",
                "createdAt": "2026-11-26T12:00:00Z",
                "activePhase": "implementation",
                "fixLoopCount": 9,
                "reviewedCommits": ["deadbeef"],
                "phaseOverrides": {"5": "⬜ pending"},
            }
            session_path = feat_dir / "session.json"
            session_bytes = (json.dumps(stale_session, indent=2) + "\n").encode("utf-8")
            session_path.write_bytes(session_bytes)

            loaded = load_state(feat_dir)
            self.assertEqual(loaded.activePhase, "code-review")
            self.assertEqual(loaded.phases["5"].status, "✅ completed")
            self.assertEqual(loaded.reviewedCommits, ["a480929"])
            self.assertEqual(state_path.read_bytes(), state_bytes)
            self.assertEqual(session_path.read_bytes(), session_bytes)
            self.assertIsNotNone(StateConflictError)

            self.assertEqual(short_commit_sha(None), "-")
            self.assertEqual(short_commit_sha(""), "-")
            self.assertEqual(short_commit_sha("A480929a480929a480929a480929a480929a4809"), "a480929")
            self.assertEqual(normalize_commit_sha("CAFEBABE", repo_dir=feat_dir), "cafebabe")
            with self.assertRaises(StateValidationError):
                normalize_commit_sha("abc; rm -rf /", repo_dir=feat_dir)
            with self.assertRaises(StateValidationError):
                normalize_commit_sha("--help", repo_dir=feat_dir)

            # Direct migrate_legacy_session() must also respect existing state.json idempotently
            remigrated = migrate_legacy_session(feat_dir)
            self.assertEqual(remigrated.activePhase, "code-review")
            self.assertEqual(state_path.read_bytes(), state_bytes)
            self.assertEqual(session_path.read_bytes(), session_bytes)

    def test_state_04_silent_strip_legacy_phase_8_and_normalize_active_phase(self) -> None:
        """[STATE-04] load_state silently strips legacy phases['8'] and normalizes activePhase retro/retrospective/8 to pr."""
        for legacy_active in ("retro", "retrospective", "8", "/retro", "phase-8"):
            with self.subTest(legacy_active=legacy_active):
                with tempfile.TemporaryDirectory() as tmpdir:
                    feat_dir = Path(tmpdir) / ".scratch" / "legacy-phase8"
                    (feat_dir / "issues").mkdir(parents=True)
                    payload = _valid_state_payload()
                    payload["activePhase"] = legacy_active
                    phases = _as_object_dict(payload["phases"])
                    phases["7"] = {
                        "status": "✅ completed",
                        "deliverable": "Draft PR & Spec Reconciliation",
                        "verdict": "PASS",
                        "fixLoopCount": 0,
                        "updatedAt": "2026-11-26T12:10:00Z",
                    }
                    phases["8"] = {
                        "status": "⏳ ready-for-retro",
                        "deliverable": "Automated Checks & Hooks",
                        "verdict": None,
                        "fixLoopCount": 0,
                        "updatedAt": "2026-11-26T12:10:00Z",
                    }
                    payload["phases"] = phases

                    state_path = feat_dir / "state.json"
                    state_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

                    loaded = load_state(feat_dir)
                    self.assertEqual(tuple(loaded.phases.keys()), ("1", "2", "3", "4", "5", "6", "7"))
                    self.assertNotIn("8", loaded.phases)
                    self.assertEqual(loaded.activePhase, "pr")
                    self.assertEqual(loaded.phases["7"].status, "✅ completed")

                    save_state(feat_dir, loaded)
                    persisted = json.loads(state_path.read_text(encoding="utf-8"))
                    self.assertEqual(tuple(persisted["phases"].keys()), ("1", "2", "3", "4", "5", "6", "7"))
                    self.assertNotIn("8", persisted["phases"])
                    self.assertEqual(persisted["activePhase"], "pr")

    def test_err_state_03_rejects_phase_8_on_save_and_extra_keys_on_load(self) -> None:
        """[ERR-STATE-03] save_state rejects phase key '8' and load_state rejects unrecognized extra keys without mutating disk."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "err-state-03"
            (feat_dir / "issues").mkdir(parents=True)

            valid_phases = _default_phases()
            bad_phases = dict(valid_phases)
            bad_phases["8"] = PhaseState(status="⬜ pending", deliverable="Automated Checks & Hooks")
            bad_state = FeatureState(
                schemaVersion=2,
                feature="err-state-03",
                title="Err State 03",
                mission="Verify Phase 8 rejection on write.",
                branch="feat/err-state-03",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:05:00Z",
                activePhase="pr",
                phases=bad_phases,
                tickets={},
                reviewedCommits=[],
            )

            good_state = FeatureState(
                schemaVersion=2,
                feature="err-state-03",
                title="Err State 03",
                mission="Verify Phase 8 rejection on write.",
                branch="feat/err-state-03",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:05:00Z",
                activePhase="pr",
                phases=valid_phases,
                tickets={},
                reviewedCommits=[],
            )
            state_path = save_state(feat_dir, good_state)
            before_bytes = state_path.read_bytes()

            with self.assertRaises(StateValidationError) as ctx_save:
                save_state(feat_dir, bad_state)
            self.assertIn("8", str(ctx_save.exception))
            self.assertEqual(state_path.read_bytes(), before_bytes)

            for bad_key in ("0", "9", "retro", "foo"):
                with self.subTest(bad_key=bad_key):
                    payload = _valid_state_payload()
                    phases_obj = _as_object_dict(payload["phases"])
                    phases_obj[bad_key] = {
                        "status": "⬜ pending",
                        "deliverable": "extra",
                        "verdict": None,
                        "fixLoopCount": 0,
                        "updatedAt": None,
                    }
                    payload["phases"] = phases_obj
                    raw_bytes = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
                    state_path.write_bytes(raw_bytes)
                    with self.assertRaises(StateValidationError) as ctx_load:
                        load_state(feat_dir)
                    self.assertIn(bad_key, str(ctx_load.exception))
                    self.assertEqual(state_path.read_bytes(), raw_bytes)

    def test_edge_state_04_migrate_legacy_session_strips_phase_8_and_retro_overrides(self) -> None:
        """[EDGE-STATE-04] migrate_legacy_session strips 8/retro/retrospective phaseOverrides and normalizes activePhase to pr."""
        for legacy_active in ("retro", "retrospective", "8", "/retro", "phase-8"):
            with self.subTest(legacy_active=legacy_active):
                with tempfile.TemporaryDirectory() as tmpdir:
                    feat_dir = Path(tmpdir) / ".scratch" / "legacy-mig"
                    (feat_dir / "issues").mkdir(parents=True)
                    session_path = feat_dir / "session.json"
                    legacy_session: dict[str, object] = {
                        "feature": "legacy-mig",
                        "createdAt": "2026-11-26T10:00:00Z",
                        "activePhase": legacy_active,
                        "fixLoopCount": 0,
                        "reviewedCommits": [],
                        "phaseOverrides": {
                            "7": "✅ completed",
                            "8": "⏳ ready-for-retro",
                            "retro": "⬜ pending",
                            "/retro": "⬜ pending",
                            "retrospective": "🟡 in-progress",
                            "phase-8": "⬜ pending",
                        },
                    }
                    orig_bytes = (json.dumps(legacy_session, indent=2) + "\n").encode("utf-8")
                    session_path.write_bytes(orig_bytes)

                    migrated = migrate_legacy_session(feat_dir)
                    self.assertEqual(migrated.activePhase, "pr")
                    self.assertEqual(tuple(migrated.phases.keys()), ("1", "2", "3", "4", "5", "6", "7"))
                    self.assertEqual(migrated.phases["7"].status, "✅ completed")
                    self.assertNotIn("8", migrated.phases)
                    self.assertEqual(session_path.read_bytes(), orig_bytes)

                    persisted = json.loads((feat_dir / "state.json").read_text(encoding="utf-8"))
                    self.assertEqual(tuple(persisted["phases"].keys()), ("1", "2", "3", "4", "5", "6", "7"))
                    self.assertEqual(persisted["activePhase"], "pr")

    def test_edge_state_05_read_only_and_post_save_load_state_idempotency(self) -> None:
        """[EDGE-STATE-05] Repeated load_state calls do not mutate disk and post-save reloads remain idempotent."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "idempotent-strip"
            (feat_dir / "issues").mkdir(parents=True)
            payload = _valid_state_payload()
            payload["activePhase"] = "retro"
            phases = _as_object_dict(payload["phases"])
            phases["8"] = {
                "status": "⏳ ready-for-retro",
                "deliverable": "Automated Checks & Hooks",
                "verdict": None,
                "fixLoopCount": 0,
                "updatedAt": None,
            }
            payload["phases"] = phases

            state_path = feat_dir / "state.json"
            orig_bytes = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
            state_path.write_bytes(orig_bytes)

            first = load_state(feat_dir)
            second = load_state(feat_dir)
            self.assertEqual(state_path.read_bytes(), orig_bytes)
            self.assertEqual(first, second)
            self.assertEqual(first.activePhase, "pr")
            self.assertEqual(tuple(first.phases.keys()), ("1", "2", "3", "4", "5", "6", "7"))

            save_state(feat_dir, first)
            cleaned_bytes = state_path.read_bytes()
            self.assertNotEqual(cleaned_bytes, orig_bytes)
            third = load_state(feat_dir)
            fourth = load_state(feat_dir)
            self.assertEqual(third, first)
            self.assertEqual(fourth, first)
            self.assertEqual(state_path.read_bytes(), cleaned_bytes)
            self.assertNotIn('"8"', cleaned_bytes.decode("utf-8"))

    def test_state_02_edge_corrupt_session_and_fenced_ticket_metadata(self) -> None:
        """[STATE-02] Corrupt session.json raises StateValidationError and fenced ticket examples do not overwrite frontmatter."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "edge-legacy"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            (issues_dir / "01-fenced.md").write_text(
                textwrap.dedent("""\
                    # 01: Fenced Metadata Guard
                    **Status:** ready-for-agent
                    **Blocked by:** None
                    **Seam:** scripts/agy_matt/state.py#load_state
                    **Verified Commit:** `A480929`

                    ```markdown
                    **Status:** resolved
                    **Blocked by:** 99
                    ```
                """),
                encoding="utf-8",
            )

            session_path = feat_dir / "session.json"
            session_path.write_text("{corrupt", encoding="utf-8")
            with self.assertRaises(StateValidationError) as ctx:
                load_state(feat_dir)
            self.assertIn(str(session_path), str(ctx.exception))

            session_path.write_text(
                json.dumps({
                    "feature": "edge-legacy",
                    "activePhase": "code-review",
                    "fixLoopCount": 1,
                    "remediated": True,
                }),
                encoding="utf-8",
            )
            migrated = load_state(feat_dir)
            self.assertEqual(migrated.tickets["01"].status, "ready-for-agent")
            self.assertEqual(migrated.tickets["01"].blockers, [])
            self.assertEqual(migrated.tickets["01"].commitSha, "a480929")
            self.assertEqual(migrated.phases["5"].status, "✅ completed")
            self.assertEqual(migrated.phases["5"].verdict, "PASS")

    def _init_git_repo(self, repo_dir: Path) -> tuple[str, str, str]:
        """Initialize an isolated temp Git repo and return (commit_sha, tree_sha, blob_sha)."""
        subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True, text=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo_dir), check=True, capture_output=True)
        sample_file = repo_dir / "hello.txt"
        sample_file.write_text("hello agy-matt\n", encoding="utf-8")
        subprocess.run(["git", "add", "hello.txt"], cwd=str(repo_dir), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "feat: initial commit"], cwd=str(repo_dir), check=True, capture_output=True)
        commit_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(repo_dir), text=True).strip()
        tree_sha = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=str(repo_dir), text=True).strip()
        blob_sha = subprocess.check_output(["git", "rev-parse", "HEAD:hello.txt"], cwd=str(repo_dir), text=True).strip()
        return commit_sha, tree_sha, blob_sha

    def test_state_03_git_commit_sha_normalization_and_short_projection(self) -> None:
        """[STATE-03] normalize_commit_sha resolves 7-char, 40-char, and HEAD to canonical 40-char SHA; short_commit_sha projects 7-char."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            full_sha, _, _ = self._init_git_repo(repo_dir)
            short_sha = full_sha[:7]

            self.assertEqual(len(full_sha), 40)
            self.assertEqual(normalize_commit_sha(short_sha, repo_dir=repo_dir), full_sha)
            self.assertEqual(normalize_commit_sha(short_sha.upper(), repo_root=repo_dir), full_sha)
            self.assertEqual(normalize_commit_sha(full_sha.upper(), cwd=repo_dir), full_sha)
            self.assertEqual(normalize_commit_sha("HEAD", repo_dir=repo_dir), full_sha)

            self.assertEqual(short_commit_sha(full_sha), short_sha)
            self.assertEqual(short_commit_sha(full_sha.upper()), short_sha)
            self.assertEqual(short_commit_sha(short_sha.upper()), short_sha)
            self.assertEqual(short_commit_sha(None), "-")
            self.assertEqual(short_commit_sha(""), "-")

            # Verify resolve_ticket persists canonical 40-char SHA in state.json
            feat_dir = repo_dir / ".scratch" / "sha-feature"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            (issues_dir / "01-sha.md").write_text(
                "# 01: SHA Normalization\n**Status:** in-progress\n**Blocked by:** None\n",
                encoding="utf-8",
            )
            state = FeatureState(
                schemaVersion=2,
                feature="sha-feature",
                title="SHA Feature",
                mission="Verify canonical SHA persistence.",
                branch="feat/sha-feature",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:00:00Z",
                activePhase="implementation",
                phases=_default_phases(),
                tickets={
                    "01": TicketState(
                        file="01-sha.md",
                        title="SHA Normalization",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#normalize_commit_sha",
                        status="in-progress",
                        claimedBy="worker-1",
                        claimedAt="2026-11-26T12:01:00Z",
                    ),
                },
                reviewedCommits=[],
            )
            save_state(feat_dir, state)

            resolved_state = resolve_ticket(feat_dir, "01", short_sha)
            self.assertEqual(resolved_state.tickets["01"].status, "resolved")
            self.assertEqual(resolved_state.tickets["01"].commitSha, full_sha)
            self.assertIsNotNone(resolved_state.tickets["01"].resolvedAt)
            self.assertEqual(resolved_state.reviewedCommits, [full_sha])
            self.assertEqual(short_commit_sha(resolved_state.tickets["01"].commitSha), short_sha)

            reloaded = load_state(feat_dir)
            self.assertEqual(reloaded.tickets["01"].commitSha, full_sha)
            ticket_text = (issues_dir / "01-sha.md").read_text(encoding="utf-8")
            self.assertIn("**Status:** resolved", ticket_text)

    def test_edge_state_02_non_git_fallback_and_non_commit_rejection(self) -> None:
        """[EDGE-STATE-02] Non-Git hex SHA normalizes cleanly without crash; Git non-hex, short/ambiguous, and tree/blob SHAs raise StateValidationError."""
        with tempfile.TemporaryDirectory() as non_git_tmp:
            non_git_dir = Path(non_git_tmp)
            self.assertEqual(normalize_commit_sha("A1B2C3D", repo_dir=non_git_dir), "a1b2c3d")
            self.assertEqual(
                normalize_commit_sha("DEADBEEF0123456789ABCDEF0123456789ABCDEF", repo_dir=non_git_dir),
                "deadbeef0123456789abcdef0123456789abcdef",
            )
            with self.assertRaises(StateValidationError):
                normalize_commit_sha("not-a-sha!", repo_dir=non_git_dir)
            with self.assertRaises(StateValidationError):
                normalize_commit_sha("abc", repo_dir=non_git_dir)

        with tempfile.TemporaryDirectory() as git_tmp:
            repo_dir = Path(git_tmp)
            _, tree_sha, blob_sha = self._init_git_repo(repo_dir)

            for invalid_ref in ("not-a-sha!", "abc", tree_sha, blob_sha, tree_sha[:7], blob_sha[:7]):
                with self.subTest(invalid_ref=invalid_ref):
                    with self.assertRaises(StateValidationError):
                        normalize_commit_sha(invalid_ref, repo_dir=repo_dir)

    def test_edge_state_01_concurrent_claim_conflict_and_idempotent_resolve(self) -> None:
        """[EDGE-STATE-01] Re-resolving with short SHA is idempotent; claiming in-progress or resolved raises StateConflictError without disk mutation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            full_sha, _, _ = self._init_git_repo(repo_dir)
            short_sha = full_sha[:7]

            feat_dir = repo_dir / ".scratch" / "concurrency-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            t01_path = issues_dir / "01-done.md"
            t02_path = issues_dir / "02-wip.md"
            t03_path = issues_dir / "03-open.md"
            t01_path.write_text("# 01: Done\n**Status:** resolved\n**Blocked by:** None\n", encoding="utf-8")
            t02_path.write_text("# 02: WIP\n**Status:** in-progress\n**Blocked by:** 01\n", encoding="utf-8")
            t03_path.write_text("# 03: Open\n**Status:** ready-for-agent\n**Blocked by:** 01\n", encoding="utf-8")

            original_resolved_at = "2026-11-26T12:04:00Z"
            initial = FeatureState(
                schemaVersion=2,
                feature="concurrency-feat",
                title="Concurrency Feature",
                mission="Verify concurrency guards and idempotency.",
                branch="feat/concurrency-feat",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:05:00Z",
                activePhase="implementation",
                phases=_default_phases(),
                tickets={
                    "01": TicketState(
                        file="01-done.md",
                        title="Done",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#resolve_ticket",
                        status="resolved",
                        commitSha=full_sha,
                        claimedBy="worker-1",
                        claimedAt="2026-11-26T12:01:00Z",
                        resolvedAt=original_resolved_at,
                        stage="BUILDER_GREEN",
                    ),
                    "02": TicketState(
                        file="02-wip.md",
                        title="WIP",
                        blockers=["01"],
                        seam="scripts/agy_matt/state.py#claim_ticket",
                        status="in-progress",
                        claimedBy="worker-2",
                        claimedAt="2026-11-26T12:05:00Z",
                    ),
                    "03": TicketState(
                        file="03-open.md",
                        title="Open",
                        blockers=["01"],
                        seam="scripts/agy_matt/state.py#unclaim_ticket",
                        status="ready-for-agent",
                    ),
                },
                reviewedCommits=[full_sha],
            )
            state_path = save_state(feat_dir, initial)

            # 1. Re-resolving Ticket 01 using 7-char prefix succeeds idempotently
            re_resolved = resolve_ticket(feat_dir, "01", short_sha)
            self.assertEqual(re_resolved.tickets["01"].status, "resolved")
            self.assertEqual(re_resolved.tickets["01"].commitSha, full_sha)
            self.assertEqual(re_resolved.tickets["01"].resolvedAt, original_resolved_at)
            self.assertEqual(re_resolved.reviewedCommits, [full_sha])

            state_bytes_before_conflict = state_path.read_bytes()
            t01_bytes_before = t01_path.read_bytes()
            t02_bytes_before = t02_path.read_bytes()

            # 2. Claiming in-progress Ticket 02 or resolved Ticket 01 raises StateConflictError without mutating disk
            with self.assertRaises(StateConflictError):
                claim_ticket(feat_dir, "02", claimed_by="worker-3")
            with self.assertRaises(StateConflictError):
                claim_ticket(feat_dir, "01", claimed_by="worker-3")

            self.assertEqual(state_path.read_bytes(), state_bytes_before_conflict)
            self.assertEqual(t01_path.read_bytes(), t01_bytes_before)
            self.assertEqual(t02_path.read_bytes(), t02_bytes_before)

            # 3. Claiming open Ticket 03 succeeds, and unclaiming resets cleanly; unclaiming resolved raises StateConflictError
            claimed_03 = claim_ticket(feat_dir, "03", claimed_by="worker-4")
            self.assertEqual(claimed_03.tickets["03"].status, "in-progress")
            self.assertEqual(claimed_03.tickets["03"].claimedBy, "worker-4")
            self.assertIsNotNone(claimed_03.tickets["03"].claimedAt)
            self.assertIn("**Status:** in-progress", t03_path.read_text(encoding="utf-8"))

            unclaimed_03 = unclaim_ticket(feat_dir, "03")
            self.assertEqual(unclaimed_03.tickets["03"].status, "ready-for-agent")
            self.assertIsNone(unclaimed_03.tickets["03"].claimedBy)
            self.assertIsNone(unclaimed_03.tickets["03"].claimedAt)
            self.assertIn("**Status:** ready-for-agent", t03_path.read_text(encoding="utf-8"))

            with self.assertRaises(StateConflictError):
                unclaim_ticket(feat_dir, "01")

            # 4. Resolving Ticket 01 with a conflicting different commit SHA raises StateConflictError
            subprocess.run(["git", "commit", "--allow-empty", "-m", "feat: second commit"], cwd=str(repo_dir), check=True, capture_output=True)
            second_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(repo_dir), text=True).strip()
            self.assertNotEqual(second_sha, full_sha)
            with self.assertRaises(StateConflictError):
                resolve_ticket(feat_dir, "01", second_sha)
            self.assertEqual(load_state(feat_dir).tickets["01"].commitSha, full_sha)

            # 5. Resolving Ticket 03 using HEAD resolves to second_sha (40-char)
            resolved_03 = resolve_ticket(feat_dir, "03", "HEAD")
            self.assertEqual(resolved_03.tickets["03"].commitSha, second_sha)
            self.assertIn(second_sha, resolved_03.reviewedCommits)

    def test_fenced_code_block_status_not_misclassified(self) -> None:
        """[ANCHOR-RULE-01] Plain Status: inside a fenced code block must not misclassify a ticket without **Status:**."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "fence-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)
            (issues_dir / "01-fenced.md").write_text(
                textwrap.dedent(
                    """\
                    # 01: Fenced Example
                    **Blocked by:** None

                    Example snippet:
                    ```markdown
                    Status: resolved
                    ```
                    """
                ),
                encoding="utf-8",
            )
            (feat_dir / "session.json").write_text(
                json.dumps({"feature": "fence-feat", "activePhase": "implementation"}),
                encoding="utf-8",
            )
            migrated = migrate_legacy_session(feat_dir)
            self.assertEqual(migrated.tickets["01"].status, "ready-for-agent")

    def test_sec01_ticket_file_traversal_and_absolute_paths_rejected(self) -> None:
        """[SEC-01] Path traversal, separators, NUL bytes, and absolute paths in TicketState.file raise PathConfinementError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            outside_target = root / "01-outside.md"
            outside_target.write_text("# 01: Secret\n**Status:** untouched\n", encoding="utf-8")
            original_outside = outside_target.read_text(encoding="utf-8")

            feat_dir = root / "workspace" / ".scratch" / "sec01-feat"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            bad_files = [
                "../01-outside.md",
                "../../../01-outside.md",
                str(outside_target),
                "/etc/passwd",
                "sub/01-nested.md",
                r"sub\01-nested.md",
                "01-evil\x00.md",
                ".",
                "..",
                "01-a..b.md",
            ]
            for bad_file in bad_files:
                with self.subTest(bad_file=bad_file):
                    payload = _valid_state_payload()
                    payload["tickets"] = {
                        "01": {
                            "file": bad_file,
                            "title": "Malicious",
                            "blockers": [],
                            "seam": "",
                            "status": "ready-for-agent",
                            "commitSha": None,
                            "claimedBy": None,
                            "claimedAt": None,
                            "resolvedAt": None,
                        }
                    }
                    (feat_dir / "state.json").write_text(json.dumps(payload), encoding="utf-8")
                    with self.assertRaises(PathConfinementError):
                        load_state(feat_dir)
                    with self.assertRaises(PathConfinementError):
                        claim_ticket(feat_dir, "01", claimed_by="attacker")
                    with self.assertRaises(PathConfinementError):
                        resolve_ticket(feat_dir, "01", "a1b2c3d")

                    bad_state = FeatureState(
                        schemaVersion=2,
                        feature="sec01-feat",
                        title="Sec01",
                        mission="Test",
                        branch="feat/sec01",
                        createdAt="2026-11-26T12:00:00Z",
                        updatedAt="2026-11-26T12:00:00Z",
                        activePhase="implementation",
                        phases=_default_phases(),
                        tickets={"01": TicketState(file=bad_file, title="Malicious")},
                        reviewedCommits=[],
                    )
                    with self.assertRaises(PathConfinementError):
                        save_state(feat_dir, bad_state)

            self.assertEqual(outside_target.read_text(encoding="utf-8"), original_outside)

    def test_sec01_symlinked_issues_dir_and_ticket_files_rejected(self) -> None:
        """[SEC-01] Symlinked issues/ directory and symlinked ticket files raise PathConfinementError without mutating targets or state.json."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            outside_dir = root / "outside-dir"
            outside_dir.mkdir()
            outside_ticket = outside_dir / "01-secret.md"
            outside_ticket.write_text("# 01: Secret External\n**Status:** untouched\n", encoding="utf-8")
            original_outside = outside_ticket.read_text(encoding="utf-8")

            # Case 1: Symlinked ticket file inside real issues/ directory
            feat_file_link = root / "ws1" / ".scratch" / "feat-file-link"
            issues_1 = feat_file_link / "issues"
            issues_1.mkdir(parents=True)
            (issues_1 / "01-secret.md").symlink_to(outside_ticket)

            state_1 = FeatureState(
                schemaVersion=2,
                feature="feat-file-link",
                title="File Symlink",
                mission="Test",
                branch="feat/file-link",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:00:00Z",
                activePhase="implementation",
                phases=_default_phases(),
                tickets={"01": TicketState(file="01-secret.md", title="Secret", status="ready-for-agent")},
                reviewedCommits=[],
            )
            state_1_path = save_state(feat_file_link, state_1)
            state_1_bytes = state_1_path.read_bytes()

            with self.assertRaises(PathConfinementError):
                claim_ticket(feat_file_link, "01", claimed_by="worker")
            self.assertEqual(state_1_path.read_bytes(), state_1_bytes)
            self.assertEqual(outside_ticket.read_text(encoding="utf-8"), original_outside)

            with self.assertRaises(PathConfinementError):
                resolve_ticket(feat_file_link, "01", "a1b2c3d")
            self.assertEqual(state_1_path.read_bytes(), state_1_bytes)
            self.assertEqual(outside_ticket.read_text(encoding="utf-8"), original_outside)

            # Unclaiming an in-progress ticket backed by a symlinked ticket file must also raise PathConfinementError
            state_1_ip = FeatureState(
                schemaVersion=2,
                feature="feat-file-link",
                title="File Symlink",
                mission="Test",
                branch="feat/file-link",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:00:00Z",
                activePhase="implementation",
                phases=_default_phases(),
                tickets={
                    "01": TicketState(
                        file="01-secret.md",
                        title="Secret",
                        status="in-progress",
                        claimedBy="worker",
                    )
                },
                reviewedCommits=[],
            )
            state_1_ip_path = save_state(feat_file_link, state_1_ip)
            state_1_ip_bytes = state_1_ip_path.read_bytes()
            with self.assertRaises(PathConfinementError):
                unclaim_ticket(feat_file_link, "01")
            self.assertEqual(state_1_ip_path.read_bytes(), state_1_ip_bytes)
            self.assertEqual(outside_ticket.read_text(encoding="utf-8"), original_outside)

            # Migration scan must also reject symlinked ticket file
            feat_mig_file = root / "ws1-mig" / ".scratch" / "feat-mig-file"
            (feat_mig_file / "issues").mkdir(parents=True)
            (feat_mig_file / "issues" / "01-secret.md").symlink_to(outside_ticket)
            (feat_mig_file / "session.json").write_text(
                json.dumps({"feature": "feat-mig-file", "activePhase": "implementation"}),
                encoding="utf-8",
            )
            with self.assertRaises(PathConfinementError):
                migrate_legacy_session(feat_mig_file)

            # Case 2: Symlinked issues/ directory pointing outside feature_dir
            feat_dir_link = root / "ws2" / ".scratch" / "feat-dir-link"
            feat_dir_link.mkdir(parents=True)
            (feat_dir_link / "issues").symlink_to(outside_dir)

            state_2 = FeatureState(
                schemaVersion=2,
                feature="feat-dir-link",
                title="Dir Symlink",
                mission="Test",
                branch="feat/dir-link",
                createdAt="2026-11-26T12:00:00Z",
                updatedAt="2026-11-26T12:00:00Z",
                activePhase="implementation",
                phases=_default_phases(),
                tickets={"01": TicketState(file="01-secret.md", title="Secret", status="ready-for-agent")},
                reviewedCommits=[],
            )
            state_2_path = save_state(feat_dir_link, state_2)
            state_2_bytes = state_2_path.read_bytes()

            with self.assertRaises(PathConfinementError):
                claim_ticket(feat_dir_link, "01", claimed_by="worker")
            self.assertEqual(state_2_path.read_bytes(), state_2_bytes)
            self.assertEqual(outside_ticket.read_text(encoding="utf-8"), original_outside)

            feat_mig_dir = root / "ws2-mig" / ".scratch" / "feat-mig-dir"
            feat_mig_dir.mkdir(parents=True)
            (feat_mig_dir / "issues").symlink_to(outside_dir)
            (feat_mig_dir / "session.json").write_text(
                json.dumps({"feature": "feat-mig-dir", "activePhase": "implementation"}),
                encoding="utf-8",
            )
            with self.assertRaises(PathConfinementError):
                migrate_legacy_session(feat_mig_dir)

    @staticmethod
    def _init_branch_repo(repo: Path, branch: str = "main") -> str:
        def _git(*args: str) -> str:
            proc = subprocess.run(
                ["git", *args],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=True,
            )
            return proc.stdout.strip()

        _git("init", "-b", "main")
        _git("config", "user.name", "Test User")
        _git("config", "user.email", "test@example.com")
        (repo / "README.md").write_text("# Test\n", encoding="utf-8")
        _git("add", "README.md")
        _git("commit", "-m", "chore: init")
        if branch != "main":
            _git("checkout", "-b", branch)
        return _git("rev-parse", "HEAD")

    @staticmethod
    def _seed_active_feature(root: Path, slug: str) -> Path:
        feat_dir = root / ".scratch" / slug
        issues_dir = feat_dir / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)
        (issues_dir / "01-task.md").write_text(
            f"# 01: Task for {slug}\n\n**Status:** ready-for-agent\n**Blocked by:** None\n",
            encoding="utf-8",
        )
        return feat_dir

    def test_feat_01_explicit_feature_strict_precedence(self) -> None:
        """[FEAT-01] Explicit feature=<slug> resolves strictly to .scratch/<slug> without inspecting sibling features."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "repo"
            root.mkdir()
            self._init_branch_repo(root, branch="main")
            alpha_dir = self._seed_active_feature(root, "alpha-sync")
            beta_dir = self._seed_active_feature(root, "beta-orchestration")
            # Corrupt sibling state.json to prove sibling is never read during explicit --feature lookup
            (alpha_dir / "state.json").write_text("{corrupt-json", encoding="utf-8")

            resolved = resolve_feature_dir(root, feature="beta-orchestration")
            self.assertEqual(resolved.resolve(), beta_dir.resolve())

            # Explicit feature takes strict precedence even if feature_dir is also passed
            resolved_prec = resolve_feature_dir(
                root, feature="beta-orchestration", feature_dir=alpha_dir
            )
            self.assertEqual(resolved_prec.resolve(), beta_dir.resolve())

    def test_feat_02_auto_detection_single_feature_and_unique_branch(self) -> None:
        """[FEAT-02] Auto-detects sole feature on main and unique branch match across multiple features."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root_single = Path(tmpdir) / "single-repo"
            root_single.mkdir()
            self._init_branch_repo(root_single, branch="main")
            sole_dir = self._seed_active_feature(root_single, "sole-feature")

            resolved_single = resolve_feature_dir(root_single)
            self.assertEqual(resolved_single.resolve(), sole_dir.resolve())

            root_multi = Path(tmpdir) / "multi-repo"
            root_multi.mkdir()
            self._init_branch_repo(root_multi, branch="feat/beta")
            self._seed_active_feature(root_multi, "alpha")
            beta_dir = self._seed_active_feature(root_multi, "beta")

            resolved_branch = resolve_feature_dir(root_multi)
            self.assertEqual(resolved_branch.resolve(), beta_dir.resolve())

    def test_edge_feat_01_prefix_overlapping_slugs_resolve_by_exact_branch_suffix(self) -> None:
        """[EDGE-FEAT-01] Prefix-overlapping slugs (auth vs auth-v2) resolve uniquely by exact branch suffix on feat/auth-v2."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "repo"
            root.mkdir()
            self._init_branch_repo(root, branch="feat/auth-v2")
            auth_dir = self._seed_active_feature(root, "auth")
            auth_v2_dir = self._seed_active_feature(root, "auth-v2")

            resolved = resolve_feature_dir(root)
            self.assertEqual(resolved.resolve(), auth_v2_dir.resolve())

            subprocess.run(
                ["git", "checkout", "-b", "feat/auth"],
                cwd=str(root),
                capture_output=True,
                text=True,
                check=True,
            )
            resolved_v1 = resolve_feature_dir(root)
            self.assertEqual(resolved_v1.resolve(), auth_dir.resolve())

    def test_err_feat_01_ambiguity_traversal_and_unreadable_scratch_fail_fast(self) -> None:
        """[ERR-FEAT-01] Ambiguous multi-feature branches, invalid/escaping slugs, and chmod 000 .scratch fail fast."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            outside = base / "outside"
            outside.mkdir()

            # (a1) Multi-feature on main, master, detached HEAD, and unrelated branch feat/other
            repo = base / "repo"
            repo.mkdir()
            head_sha = self._init_branch_repo(repo, branch="main")
            self._seed_active_feature(repo, "alpha")
            self._seed_active_feature(repo, "beta")

            for branch_cmd in (
                [],  # main
                ["checkout", "-b", "master"],
                ["checkout", "-b", "feat/other"],
                ["checkout", "--detach", head_sha],
            ):
                if branch_cmd:
                    subprocess.run(
                        ["git", *branch_cmd],
                        cwd=str(repo),
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                with self.subTest(branch_cmd=branch_cmd):
                    with self.assertRaises(PathConfinementError) as ctx:
                        resolve_feature_dir(repo)
                    msg = str(ctx.exception)
                    self.assertIn("alpha", msg)
                    self.assertIn("beta", msg)
                    self.assertLess(msg.index("alpha"), msg.index("beta"))
                    self.assertIn("--feature", msg)

            # (a2) Multi-feature in non-git directory
            non_git = base / "non-git"
            non_git.mkdir()
            self._seed_active_feature(non_git, "alpha")
            self._seed_active_feature(non_git, "beta")
            with self.assertRaises(PathConfinementError) as ctx_nongit:
                resolve_feature_dir(non_git)
            self.assertIn("alpha", str(ctx_nongit.exception))
            self.assertIn("beta", str(ctx_nongit.exception))
            self.assertIn("--feature", str(ctx_nongit.exception))

            # (b) Zero active features -> PathConfinementError
            empty_ws = base / "empty-ws"
            (empty_ws / ".scratch").mkdir(parents=True)
            with self.assertRaises(PathConfinementError):
                resolve_feature_dir(empty_ws)

            # (c) Invalid / traversal / NUL / missing slugs & escaping symlink
            for bad_slug in ("../outside", "a/b", "bad\x00slug", "", ".", ".."):
                with self.subTest(bad_slug=bad_slug):
                    with self.assertRaises(PathConfinementError):
                        validate_feature_slug(bad_slug)
                    with self.assertRaises(PathConfinementError):
                        resolve_feature_dir(repo, feature=bad_slug)

            with self.assertRaises(PathConfinementError):
                resolve_feature_dir(repo, feature="nonexistent-feature")

            escape_link = repo / ".scratch" / "escape-link"
            escape_link.symlink_to(outside)
            with self.assertRaises(PathConfinementError):
                resolve_feature_dir(repo, feature="escape-link")
            escape_link.unlink()

            # Regular file inside .scratch/ must not resolve as a feature directory
            (repo / ".scratch" / "plain-file").write_text("not a dir\n", encoding="utf-8")
            with self.assertRaises(PathConfinementError):
                resolve_feature_dir(repo, feature="plain-file")

            # (d) chmod 000 on .scratch/ -> StatePersistenceError
            if os.geteuid() != 0:
                scratch_dir = repo / ".scratch"
                os.chmod(scratch_dir, 0o000)
                try:
                    with self.assertRaises(StatePersistenceError):
                        resolve_feature_dir(repo)
                    with self.assertRaises(StatePersistenceError):
                        resolve_feature_dir(repo, feature="alpha")
                finally:
                    os.chmod(scratch_dir, 0o755)

    def test_is_legacy_retro_phase_and_normalize_ticket_id_helpers(self) -> None:
        """Shared state helpers classify legacy Phase 8 / retro variants and normalize ticket IDs consistently."""
        from scripts.agy_matt.state import is_legacy_retro_phase, normalize_ticket_id

        for legacy in ("retro", "retrospective", "8", "/retro", " /RETRO ", "phase-8", "phase_8", "phase 8"):
            with self.subTest(legacy=legacy):
                self.assertTrue(is_legacy_retro_phase(legacy))

        for non_legacy in ("1", "7", "pr", "code-review", "security-audit", "", "80"):
            with self.subTest(non_legacy=non_legacy):
                self.assertFalse(is_legacy_retro_phase(non_legacy))

        self.assertEqual(normalize_ticket_id("#1"), "01")
        self.assertEqual(normalize_ticket_id("01"), "01")
        self.assertEqual(normalize_ticket_id("ticket-2"), "02")
        self.assertEqual(normalize_ticket_id("03-core.md"), "03")

    def test_edge_ccsync_01_backward_compatible_conversation_id_load_and_save(self) -> None:
        """[EDGE-CCSYNC-01] Legacy v2 state.json omitting conversationId loads cleanly, normalizes blanks/whitespace, and saves explicit conversationId."""
        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "ccsync-compat"
            (feat_dir / "issues").mkdir(parents=True)
            state_path = feat_dir / "state.json"

            # Legacy payload omits conversationId on 01, sets null/blank/padded on 02-05
            payload = _valid_state_payload()
            tickets = _as_object_dict(payload["tickets"])
            base_t = _as_object_dict(tickets["01"])
            self.assertNotIn("conversationId", base_t)

            t02 = dict(base_t)
            t02["file"] = "02-null.md"
            t02["conversationId"] = None
            t03 = dict(base_t)
            t03["file"] = "03-empty.md"
            t03["conversationId"] = ""
            t04 = dict(base_t)
            t04["file"] = "04-whitespace.md"
            t04["conversationId"] = "   \t\n  "
            t05 = dict(base_t)
            t05["file"] = "05-padded.md"
            t05["conversationId"] = "  conv-uuid-123  "

            tickets["02"] = t02
            tickets["03"] = t03
            tickets["04"] = t04
            tickets["05"] = t05
            payload["tickets"] = tickets

            orig_bytes = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
            state_path.write_bytes(orig_bytes)

            loaded = load_state(feat_dir)
            self.assertEqual(state_path.read_bytes(), orig_bytes)
            self.assertIsNone(loaded.tickets["01"].conversationId)
            self.assertIsNone(loaded.tickets["02"].conversationId)
            self.assertIsNone(loaded.tickets["03"].conversationId)
            self.assertIsNone(loaded.tickets["04"].conversationId)
            self.assertEqual(loaded.tickets["05"].conversationId, "conv-uuid-123")

            # Verify save_state normalizes whitespace-only -> None, trims non-empty, and serializes conversationId on every ticket
            loaded.tickets["02"].conversationId = "   \n  "
            loaded.tickets["03"].conversationId = "  conv-uuid-456  "
            save_state(feat_dir, loaded)

            saved_raw = json.loads(state_path.read_text(encoding="utf-8"))
            saved_tickets = saved_raw["tickets"]
            for tid in ("01", "02", "03", "04", "05"):
                self.assertIn("conversationId", saved_tickets[tid])
            self.assertIsNone(saved_tickets["01"]["conversationId"])
            self.assertIsNone(saved_tickets["02"]["conversationId"])
            self.assertEqual(saved_tickets["03"]["conversationId"], "conv-uuid-456")
            self.assertIsNone(saved_tickets["04"]["conversationId"])
            self.assertEqual(saved_tickets["05"]["conversationId"], "conv-uuid-123")

            reloaded = load_state(feat_dir)
            self.assertIsNone(reloaded.tickets["02"].conversationId)
            self.assertEqual(reloaded.tickets["03"].conversationId, "conv-uuid-456")

            # Verify lazy migration from legacy session.json initializes conversationId=None and serializes null
            legacy_dir = Path(tmpdir) / ".scratch" / "ccsync-legacy-migrate"
            legacy_issues = legacy_dir / "issues"
            legacy_issues.mkdir(parents=True)
            (legacy_issues / "01-legacy.md").write_text(
                "# 01: Legacy\n**Status:** ready-for-agent\n**Blocked by:** None\n",
                encoding="utf-8",
            )
            (legacy_dir / "session.json").write_text(
                json.dumps(
                    {
                        "feature": "ccsync-legacy-migrate",
                        "createdAt": "2026-11-26T10:00:00Z",
                        "activePhase": "implementation",
                        "fixLoopCount": 0,
                        "reviewedCommits": [],
                    }
                ),
                encoding="utf-8",
            )
            migrated = migrate_legacy_session(legacy_dir)
            self.assertIsNone(migrated.tickets["01"].conversationId)
            migrated_raw = json.loads((legacy_dir / "state.json").read_text(encoding="utf-8"))
            self.assertIn("conversationId", migrated_raw["tickets"]["01"])
            self.assertIsNone(migrated_raw["tickets"]["01"]["conversationId"])

    def test_err_ccsync_01_conversation_id_validation_rejects_non_string_before_disk_mutation(self) -> None:
        """[ERR-CCSYNC-01] load_state, save_state, and claim_ticket reject non-null non-string conversationId values without mutating disk."""
        invalid_values: tuple[object, ...] = (123, True, False, ["conv-1"], {"id": "conv-1"}, 3.14)
        for bad_val in invalid_values:
            with self.subTest(bad_val=bad_val):
                with tempfile.TemporaryDirectory() as tmpdir:
                    feat_dir = Path(tmpdir) / ".scratch" / "ccsync-invalid"
                    issues_dir = feat_dir / "issues"
                    issues_dir.mkdir(parents=True)
                    t01_path = issues_dir / "01-open.md"
                    t01_path.write_text("# 01: Open\n**Status:** ready-for-agent\n**Blocked by:** None\n", encoding="utf-8")

                    valid_state = FeatureState(
                        schemaVersion=2,
                        feature="ccsync-invalid",
                        title="Invalid Guard",
                        mission="Verify non-string conversationId rejection.",
                        branch="feat/ccsync-invalid",
                        createdAt="2026-12-03T12:00:00Z",
                        updatedAt="2026-12-03T12:00:00Z",
                        activePhase="implementation",
                        phases=_default_phases(),
                        tickets={
                            "01": TicketState(
                                file="01-open.md",
                                title="Open",
                                blockers=[],
                                seam="scripts/agy_matt/state.py#TicketState",
                                status="ready-for-agent",
                            ),
                        },
                        reviewedCommits=[],
                    )
                    state_path = save_state(feat_dir, valid_state)
                    valid_bytes = state_path.read_bytes()
                    t01_bytes = t01_path.read_bytes()

                    # 1. save_state rejects non-string conversationId before mutating disk
                    bad_state = load_state(feat_dir)
                    setattr(bad_state.tickets["01"], "conversationId", bad_val)
                    with self.assertRaises(StateValidationError) as ctx_save:
                        save_state(feat_dir, bad_state)
                    self.assertIn("conversationId", str(ctx_save.exception))
                    self.assertEqual(state_path.read_bytes(), valid_bytes)

                    # 2. claim_ticket rejects non-string conversation_id before mutating disk
                    bad_kwargs: dict[str, object] = {"conversation_id": bad_val}
                    with self.assertRaises(StateValidationError) as ctx_claim:
                        claim_ticket(feat_dir, "01", claimed_by="worker-1", **bad_kwargs)  # type: ignore[arg-type]
                    self.assertIn("conversation", str(ctx_claim.exception).lower())
                    self.assertEqual(state_path.read_bytes(), valid_bytes)
                    self.assertEqual(t01_path.read_bytes(), t01_bytes)

                    # 3. load_state rejects non-string conversationId in state.json without mutating disk
                    corrupt_payload = _valid_state_payload()
                    c_tickets = _as_object_dict(corrupt_payload["tickets"])
                    c_t01 = _as_object_dict(c_tickets["01"])
                    c_t01["conversationId"] = bad_val
                    c_tickets["01"] = c_t01
                    corrupt_payload["tickets"] = c_tickets
                    corrupt_bytes = (json.dumps(corrupt_payload, indent=2) + "\n").encode("utf-8")
                    state_path.write_bytes(corrupt_bytes)

                    with self.assertRaises(StateValidationError) as ctx_load:
                        load_state(feat_dir)
                    self.assertIn("tickets.01.conversationId", str(ctx_load.exception))
                    self.assertEqual(state_path.read_bytes(), corrupt_bytes)

    def test_err_ccsync_01_claim_conflict_preserves_conversation_id_and_disk(self) -> None:
        """[ERR-CCSYNC-01] claim_ticket persists trimmed conversation_id on unclaimed tickets, leaves existing intact on None/blank, and preserves existing on conflict."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            full_sha, _, _ = self._init_git_repo(repo_dir)
            feat_dir = repo_dir / ".scratch" / "ccsync-claim"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            t01_path = issues_dir / "01-open.md"
            t02_path = issues_dir / "02-open-existing.md"
            t03_path = issues_dir / "03-wip.md"
            t04_path = issues_dir / "04-done.md"
            t01_path.write_text("# 01: Open\n**Status:** ready-for-agent\n**Blocked by:** None\n", encoding="utf-8")
            t02_path.write_text("# 02: Open Existing\n**Status:** ready-for-agent\n**Blocked by:** None\n", encoding="utf-8")
            t03_path.write_text("# 03: WIP\n**Status:** in-progress\n**Blocked by:** None\n", encoding="utf-8")
            t04_path.write_text("# 04: Done\n**Status:** resolved\n**Blocked by:** None\n", encoding="utf-8")

            initial = FeatureState(
                schemaVersion=2,
                feature="ccsync-claim",
                title="Claim ConversationId",
                mission="Verify claim_ticket conversation_id semantics.",
                branch="feat/ccsync-claim",
                createdAt="2026-12-03T12:00:00Z",
                updatedAt="2026-12-03T12:00:00Z",
                activePhase="implementation",
                phases=_default_phases(),
                tickets={
                    "01": TicketState(
                        file="01-open.md",
                        title="Open",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#claim_ticket",
                        status="ready-for-agent",
                        conversationId=None,
                    ),
                    "02": TicketState(
                        file="02-open-existing.md",
                        title="Open Existing",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#claim_ticket",
                        status="ready-for-agent",
                        conversationId="conv-existing-02",
                    ),
                    "03": TicketState(
                        file="03-wip.md",
                        title="WIP",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#claim_ticket",
                        status="in-progress",
                        claimedBy="worker-a",
                        claimedAt="2026-12-03T12:01:00Z",
                        conversationId="conv-wip-03",
                    ),
                    "04": TicketState(
                        file="04-done.md",
                        title="Done",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#claim_ticket",
                        status="resolved",
                        commitSha=full_sha,
                        resolvedAt="2026-12-03T12:02:00Z",
                        conversationId="conv-done-04",
                    ),
                },
                reviewedCommits=[full_sha],
            )
            state_path = save_state(feat_dir, initial)

            # 1. Valid claim with padded conversation_id trims and persists
            claimed_01 = claim_ticket(feat_dir, "01", claimed_by="worker-1", conversation_id="  conv-new-01  ")
            self.assertEqual(claimed_01.tickets["01"].status, "in-progress")
            self.assertEqual(claimed_01.tickets["01"].conversationId, "conv-new-01")
            self.assertEqual(load_state(feat_dir).tickets["01"].conversationId, "conv-new-01")

            # 2. Valid claim with None or whitespace-only conversation_id leaves existing conversationId unchanged
            claimed_02 = claim_ticket(feat_dir, "02", claimed_by="worker-2", conversation_id="   ")
            self.assertEqual(claimed_02.tickets["02"].status, "in-progress")
            self.assertEqual(claimed_02.tickets["02"].conversationId, "conv-existing-02")
            self.assertEqual(load_state(feat_dir).tickets["02"].conversationId, "conv-existing-02")

            unclaimed_02 = unclaim_ticket(feat_dir, "02")
            self.assertIsNone(unclaimed_02.tickets["02"].conversationId)
            # Re-set existing conversationId, claim with default None (preserved), then unclaim and claim with replacement
            seeded_02 = load_state(feat_dir)
            seeded_02.tickets["02"].conversationId = "conv-existing-02"
            save_state(feat_dir, seeded_02)
            claimed_02_none = claim_ticket(feat_dir, "02", claimed_by="worker-2b")
            self.assertEqual(claimed_02_none.tickets["02"].conversationId, "conv-existing-02")
            unclaim_ticket(feat_dir, "02")
            claimed_02_new = claim_ticket(feat_dir, "02", claimed_by="worker-2c", conversation_id="  conv-new-02  ")
            self.assertEqual(claimed_02_new.tickets["02"].conversationId, "conv-new-02")

            # 3. Conflict on in-progress or resolved raises StateConflictError without mutating disk or conversationId
            before_bytes = state_path.read_bytes()
            t03_before = t03_path.read_bytes()
            t04_before = t04_path.read_bytes()

            with self.assertRaises(StateConflictError):
                claim_ticket(feat_dir, "03", claimed_by="worker-intruder", conversation_id="conv-hijack")
            with self.assertRaises(StateConflictError):
                claim_ticket(feat_dir, "04", claimed_by="worker-intruder", conversation_id="conv-hijack")
            # Non-string conversation_id on already-claimed/resolved ticket still fails validation first
            bad_conv_kwargs: dict[str, object] = {"conversation_id": 123}
            with self.assertRaises(StateValidationError):
                claim_ticket(feat_dir, "03", claimed_by="worker-intruder", **bad_conv_kwargs)  # type: ignore[arg-type]
            with self.assertRaises(StateValidationError):
                claim_ticket(feat_dir, "04", claimed_by="worker-intruder", **bad_conv_kwargs)  # type: ignore[arg-type]

            self.assertEqual(state_path.read_bytes(), before_bytes)
            self.assertEqual(t03_path.read_bytes(), t03_before)
            self.assertEqual(t04_path.read_bytes(), t04_before)
            reloaded = load_state(feat_dir)
            self.assertEqual(reloaded.tickets["03"].conversationId, "conv-wip-03")
            self.assertEqual(reloaded.tickets["04"].conversationId, "conv-done-04")

    def test_err_ccsync_01_unclaim_clears_and_resolve_preserves_conversation_id(self) -> None:
        """[ERR-CCSYNC-01] resolve_ticket preserves conversationId; unclaim_ticket clears conversationId even when other claim fields are already None."""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            full_sha, _, _ = self._init_git_repo(repo_dir)
            short_sha = full_sha[:7]
            feat_dir = repo_dir / ".scratch" / "ccsync-lifecycle"
            issues_dir = feat_dir / "issues"
            issues_dir.mkdir(parents=True)

            (issues_dir / "01-resolve.md").write_text("# 01: Resolve\n**Status:** in-progress\n**Blocked by:** None\n", encoding="utf-8")
            (issues_dir / "02-unclaim.md").write_text("# 02: Unclaim\n**Status:** in-progress\n**Blocked by:** None\n", encoding="utf-8")
            (issues_dir / "03-stale-conv.md").write_text("# 03: Stale Conv\n**Status:** ready-for-agent\n**Blocked by:** None\n", encoding="utf-8")
            (issues_dir / "04-clean.md").write_text("# 04: Clean\n**Status:** ready-for-agent\n**Blocked by:** None\n", encoding="utf-8")

            initial = FeatureState(
                schemaVersion=2,
                feature="ccsync-lifecycle",
                title="Lifecycle ConversationId",
                mission="Verify resolve preserves and unclaim clears conversationId.",
                branch="feat/ccsync-lifecycle",
                createdAt="2026-12-03T12:00:00Z",
                updatedAt="2026-12-03T12:00:00Z",
                activePhase="implementation",
                phases=_default_phases(),
                tickets={
                    "01": TicketState(
                        file="01-resolve.md",
                        title="Resolve",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#resolve_ticket",
                        status="in-progress",
                        claimedBy="worker-1",
                        claimedAt="2026-12-03T12:01:00Z",
                        stage="BUILDER_GREEN",
                        conversationId="conv-resolve-01",
                    ),
                    "02": TicketState(
                        file="02-unclaim.md",
                        title="Unclaim",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#unclaim_ticket",
                        status="in-progress",
                        claimedBy="worker-2",
                        claimedAt="2026-12-03T12:01:00Z",
                        stage="BUILDER_GREEN",
                        conversationId="conv-unclaim-02",
                    ),
                    "03": TicketState(
                        file="03-stale-conv.md",
                        title="Stale Conv",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#unclaim_ticket",
                        status="ready-for-agent",
                        claimedBy=None,
                        claimedAt=None,
                        stage=None,
                        conversationId="conv-stale-03",
                    ),
                    "04": TicketState(
                        file="04-clean.md",
                        title="Clean",
                        blockers=[],
                        seam="scripts/agy_matt/state.py#unclaim_ticket",
                        status="ready-for-agent",
                        claimedBy=None,
                        claimedAt=None,
                        stage=None,
                        conversationId=None,
                    ),
                },
                reviewedCommits=[],
            )
            state_path = save_state(feat_dir, initial)

            # 1. resolve_ticket preserves conversationId (both initial resolve and SHA-upgrading idempotent re-resolve)
            resolved_01 = resolve_ticket(feat_dir, "01", short_sha)
            self.assertEqual(resolved_01.tickets["01"].status, "resolved")
            self.assertEqual(resolved_01.tickets["01"].conversationId, "conv-resolve-01")
            self.assertEqual(load_state(feat_dir).tickets["01"].conversationId, "conv-resolve-01")

            re_resolved_01 = resolve_ticket(feat_dir, "01", full_sha)
            self.assertEqual(re_resolved_01.tickets["01"].commitSha, full_sha)
            self.assertEqual(re_resolved_01.tickets["01"].conversationId, "conv-resolve-01")
            self.assertEqual(load_state(feat_dir).tickets["01"].conversationId, "conv-resolve-01")

            # Unclaiming resolved ticket still raises StateConflictError and preserves conversationId
            with self.assertRaises(StateConflictError):
                unclaim_ticket(feat_dir, "01")
            self.assertEqual(load_state(feat_dir).tickets["01"].conversationId, "conv-resolve-01")

            # 2. unclaim_ticket on active in-progress ticket clears conversationId alongside claim fields
            unclaimed_02 = unclaim_ticket(feat_dir, "02")
            self.assertEqual(unclaimed_02.tickets["02"].status, "ready-for-agent")
            self.assertIsNone(unclaimed_02.tickets["02"].claimedBy)
            self.assertIsNone(unclaimed_02.tickets["02"].claimedAt)
            self.assertIsNone(unclaimed_02.tickets["02"].stage)
            self.assertIsNone(unclaimed_02.tickets["02"].conversationId)
            self.assertIsNone(load_state(feat_dir).tickets["02"].conversationId)

            # 3. unclaim_ticket on ready-for-agent ticket with only conversationId set MUST NOT short-circuit
            before_03_bytes = state_path.read_bytes()
            unclaimed_03 = unclaim_ticket(feat_dir, "03")
            self.assertIsNone(unclaimed_03.tickets["03"].conversationId)
            self.assertNotEqual(state_path.read_bytes(), before_03_bytes)
            raw_after_03 = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertIsNone(raw_after_03["tickets"]["03"]["conversationId"])

            # 4. unclaim_ticket on completely clean ready-for-agent ticket remains idempotent
            before_04_bytes = state_path.read_bytes()
            unclaim_ticket(feat_dir, "04")
            self.assertEqual(state_path.read_bytes(), before_04_bytes)

    def test_sec_03_conversation_id_rejects_malformed_strings_before_disk_mutation(self) -> None:
        """[SEC-03] load_state, save_state, and claim_ticket reject malformed conversationId strings before touching disk."""
        malformed_ids = (
            "conv 01",
            "conv\n01",
            "conv\r01",
            "conv\t01",
            "conv\x0001",
            "conv\x1b01",
            "..",
            "../evil",
            "conv..01",
            ".hidden",
            "conv/01",
            "conv\\01",
            "foo)[x](y)",
            "[title](https://evil.example)",
        )
        for bad_cid in malformed_ids:
            with self.subTest(bad_cid=bad_cid), tempfile.TemporaryDirectory() as tmpdir:
                repo_dir = Path(tmpdir)
                self._init_git_repo(repo_dir)
                feat_dir = repo_dir / ".scratch" / "sec03-conv-id"
                issues_dir = feat_dir / "issues"
                issues_dir.mkdir(parents=True)
                ticket_path = issues_dir / "01-sec03.md"
                ticket_path.write_text(
                    "# 01: Sec03\n**Status:** ready-for-agent\n**Blocked by:** None\n",
                    encoding="utf-8",
                )

                good_state = FeatureState(
                    schemaVersion=2,
                    feature="sec03-conv-id",
                    title="Sec03 ConversationId",
                    mission="Verify strict conversationId boundary validation.",
                    branch="feat/sec03-conv-id",
                    createdAt="2026-12-03T12:00:00Z",
                    updatedAt="2026-12-03T12:00:00Z",
                    activePhase="implementation",
                    phases=_default_phases(),
                    tickets={
                        "01": TicketState(
                            file="01-sec03.md",
                            title="Sec03",
                            blockers=[],
                            seam="scripts/agy_matt/state.py",
                            status="ready-for-agent",
                            conversationId=None,
                        )
                    },
                    reviewedCommits=[],
                )
                state_path = save_state(feat_dir, good_state)
                state_before = state_path.read_bytes()
                ticket_before = ticket_path.read_bytes()

                # 1. save_state rejects malformed conversationId before mutating disk
                bad_state = load_state(feat_dir)
                bad_state.tickets["01"].conversationId = bad_cid
                with self.assertRaises(StateValidationError) as ctx_save:
                    save_state(feat_dir, bad_state)
                self.assertIn("conversationId", str(ctx_save.exception))
                self.assertEqual(state_path.read_bytes(), state_before)

                # 2. claim_ticket rejects malformed conversation_id before mutating state.json or frontmatter
                with self.assertRaises(StateValidationError):
                    claim_ticket(feat_dir, "01", claimed_by="worker-1", conversation_id=bad_cid)
                self.assertEqual(state_path.read_bytes(), state_before)
                self.assertEqual(ticket_path.read_bytes(), ticket_before)

                # 3. load_state rejects malformed conversationId on disk without mutating state.json
                corrupt_raw = json.loads(state_before.decode("utf-8"))
                corrupt_raw["tickets"]["01"]["conversationId"] = bad_cid
                corrupt_bytes = (json.dumps(corrupt_raw, indent=2) + "\n").encode("utf-8")
                state_path.write_bytes(corrupt_bytes)
                with self.assertRaises(StateValidationError) as ctx_load:
                    load_state(feat_dir)
                self.assertIn("tickets.01.conversationId", str(ctx_load.exception))
                self.assertEqual(state_path.read_bytes(), corrupt_bytes)

    def test_err_state_boot_01_missing_field_recovery_hint_and_gitlock_hierarchy(self) -> None:
        """[ERR-STATE-BOOT-01] Missing required top-level fields emit exact recovery hint non-destructively, and GitLockError subclasses StateConflictError."""
        import scripts.agy_matt as agy_matt_pkg
        import scripts.agy_matt.phase as phase_mod
        from scripts.agy_matt.state import GitLockError, _validate_and_build_state

        self.assertTrue(issubclass(GitLockError, StateConflictError))
        self.assertIs(GitLockError.__bases__[0], StateConflictError)
        self.assertIs(phase_mod.GitLockError, GitLockError)
        self.assertIn("GitLockError", phase_mod.__all__)
        self.assertIs(agy_matt_pkg.GitLockError, GitLockError)
        self.assertIn("GitLockError", agy_matt_pkg.__all__)

        with tempfile.TemporaryDirectory() as tmpdir:
            feat_dir = Path(tmpdir) / ".scratch" / "manual-v1"
            feat_dir.mkdir(parents=True)
            state_path = feat_dir / "state.json"
            incomplete_payload = {
                "feature": "manual-v1",
                "createdAt": "2026-12-22T00:00:00Z",
                "activePhase": "implementation",
                "fixLoopCount": 0,
                "reviewedCommits": [],
            }
            raw_bytes = (json.dumps(incomplete_payload, indent=2) + "\n").encode("utf-8")
            state_path.write_bytes(raw_bytes)

            with self.assertRaises(StateValidationError) as ctx:
                load_state(feat_dir)

            msg = str(ctx.exception)
            expected_msg = (
                f"{state_path}: missing required top-level field 'schemaVersion'. "
                "Do not hand-author state.json; remove the incomplete file and run "
                "'.agents/plugins/agy-matt/scripts/agy-matt render --feature manual-v1' "
                "to bootstrap schema v2 state.json automatically."
            )
            self.assertEqual(msg, expected_msg)
            self.assertEqual(state_path.read_bytes(), raw_bytes)

            # When schemaVersion is present but phases is missing, hint identifies 'phases'
            missing_phases = _valid_state_payload()
            del missing_phases["phases"]
            mp_bytes = (json.dumps(missing_phases, indent=2) + "\n").encode("utf-8")
            state_path.write_bytes(mp_bytes)
            with self.assertRaises(StateValidationError) as ctx_mp:
                load_state(feat_dir)
            self.assertEqual(
                str(ctx_mp.exception),
                f"{state_path}: missing required top-level field 'phases'. "
                "Do not hand-author state.json; remove the incomplete file and run "
                "'.agents/plugins/agy-matt/scripts/agy-matt render --feature manual-v1' "
                "to bootstrap schema v2 state.json automatically.",
            )
            self.assertEqual(state_path.read_bytes(), mp_bytes)

        # Fallback slug when source parent name is empty / '.'
        with self.assertRaises(StateValidationError) as ctx_fallback:
            _validate_and_build_state({}, Path("state.json"))
        self.assertIn(
            ".agents/plugins/agy-matt/scripts/agy-matt render --feature <feature-slug>",
            str(ctx_fallback.exception),
        )

        # Fallback slug when source parent name contains shell metacharacters (SEC-02)
        for unsafe_dir in ("foo$(whoami)", "foo;id", "foo bar", "foo`id`", "foo'bar"):
            with self.assertRaises(StateValidationError) as ctx_unsafe:
                _validate_and_build_state({}, Path(".scratch") / unsafe_dir / "state.json")
            msg = str(ctx_unsafe.exception)
            self.assertIn(
                ".agents/plugins/agy-matt/scripts/agy-matt render --feature <feature-slug>",
                msg,
            )
            self.assertNotIn(f"--feature {unsafe_dir}", msg)


if __name__ == "__main__":
    unittest.main()
