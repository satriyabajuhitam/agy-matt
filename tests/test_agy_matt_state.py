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
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.agy_matt.state import (
    FeatureState,
    PhaseState,
    StateConflictError,
    StatePersistenceError,
    StateValidationError,
    TicketState,
    load_state,
    migrate_legacy_session,
    normalize_commit_sha,
    save_state,
    short_commit_sha,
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
        "8": PhaseState(status="⬜ pending", deliverable="Automated Checks & Hooks"),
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
            "8": {"status": "⬜ pending", "deliverable": "Automated Checks & Hooks", "verdict": None, "fixLoopCount": 0, "updatedAt": None},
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

            self.assertEqual(set(raw["phases"].keys()), {"1", "2", "3", "4", "5", "6", "7", "8"})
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

        # 4. Phase key outside "1".."8" and missing phase key
        payload_extra_phase = _valid_state_payload()
        phases_extra = dict(payload_extra_phase["phases"])  # type: ignore[arg-type]
        phases_extra["9"] = {"status": "⬜ pending", "deliverable": "extra", "verdict": None, "fixLoopCount": 0, "updatedAt": None}
        payload_extra_phase["phases"] = phases_extra
        cases.append(("phase_key_outside_1_8", json.dumps(payload_extra_phase), "phases"))

        payload_missing_phase = _valid_state_payload()
        phases_missing = dict(payload_missing_phase["phases"])  # type: ignore[arg-type]
        del phases_missing["8"]
        payload_missing_phase["phases"] = phases_missing
        cases.append(("missing_phase_8", json.dumps(payload_missing_phase), "phases"))

        # 5. Negative fixLoopCount and bool fixLoopCount
        for bad_loop_name, bad_loop_val in (("negative", -1), ("bool", True)):
            payload_bad_loop = _valid_state_payload()
            phases_bad_loop = dict(payload_bad_loop["phases"])  # type: ignore[arg-type]
            p5 = dict(phases_bad_loop["5"])  # type: ignore[arg-type]
            p5["fixLoopCount"] = bad_loop_val
            phases_bad_loop["5"] = p5
            payload_bad_loop["phases"] = phases_bad_loop
            cases.append((f"{bad_loop_name}_fixLoopCount", json.dumps(payload_bad_loop), "fixLoopCount"))

        # 6. Non-list blockers and non-string items in blockers
        payload_bad_blockers = _valid_state_payload()
        t_dict = dict(payload_bad_blockers["tickets"])  # type: ignore[arg-type]
        t01 = dict(t_dict["01"])  # type: ignore[arg-type]
        t01["blockers"] = "00"
        t_dict["01"] = t01
        payload_bad_blockers["tickets"] = t_dict
        cases.append(("non_list_blockers", json.dumps(payload_bad_blockers), "blockers"))

        payload_bad_blocker_item = _valid_state_payload()
        t_dict_bi = dict(payload_bad_blocker_item["tickets"])  # type: ignore[arg-type]
        t01_bi = dict(t_dict_bi["01"])  # type: ignore[arg-type]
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
            t_dict2 = dict(payload_bad_sha["tickets"])  # type: ignore[arg-type]
            t01_2 = dict(t_dict2["01"])  # type: ignore[arg-type]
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
            t_orig = dict(payload_bad_tid["tickets"])  # type: ignore[arg-type]
            t_entry = dict(t_orig["01"])  # type: ignore[arg-type]
            payload_bad_tid["tickets"] = {bad_tid: t_entry}
            cases.append((f"invalid_ticket_id_{bad_tid}", json.dumps(payload_bad_tid), "tickets"))

        payload_mismatch = _valid_state_payload()
        t_mm = dict(payload_mismatch["tickets"])  # type: ignore[arg-type]
        t01_mm = dict(t_mm["01"])  # type: ignore[arg-type]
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


if __name__ == "__main__":
    unittest.main()
