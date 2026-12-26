"""
scripts/agy_matt/__init__.py

Plugin-private modular runtime namespace for agy-matt.
Pins Python imports strictly to the canonical plugin scripts directory so consumer
workspace scripts/internal/ directories can never shadow plugin runtime modules.
"""

from __future__ import annotations

from pathlib import Path
import sys

PACKAGE_DIR: Path = Path(__file__).resolve().parent
SCRIPTS_DIR: Path = PACKAGE_DIR.parent
PLUGIN_ROOT: Path = SCRIPTS_DIR.parent


def bootstrap_plugin_runtime() -> Path:
    """
    Pin the canonical plugin scripts directory at sys.path[0] so package imports
    resolve strictly from the plugin bundle regardless of caller cwd or PYTHONPATH.
    Returns the canonical plugin root directory.
    """
    scripts_str = str(SCRIPTS_DIR)
    if not sys.path or sys.path[0] != scripts_str:
        if scripts_str in sys.path:
            sys.path.remove(scripts_str)
        sys.path.insert(0, scripts_str)
    return PLUGIN_ROOT


def get_plugin_root() -> Path:
    """Return the canonical resolved plugin installation root directory."""
    return PLUGIN_ROOT


bootstrap_plugin_runtime()

if not __package__:
    __package__ = "agy_matt"

from .cli import build_parser, main
from .dag import (
    DagCycleError,
    DagValidationResult,
    compute_active_frontier,
    parse_ticket_blockers,
    topological_sort_tickets,
    validate_dag,
)
from .phase import (
    CC_REPORT_CONTINUATION_NOTICE,
    PhaseTransitionResult,
    ReconciliationSummary,
    format_phase_signal,
    format_stop_turn_banner,
    matches_ticket_commit,
    reconcile_feature,
    report_phase,
    scan_resolved_ticket_ids,
    start_phase,
)
from .renderer import (
    ScaffoldEmptyError,
    render_task_graph,
    write_task_graph,
)
from .spec import (
    Requirement,
    Scenario,
    SpecAST,
    SpecASTParser,
    SpecBaselineDiffChecker,
    SpecCoverageChecker,
    SpecPreflightError,
    SpecPreflightResult,
    SpecReconciler,
    SpecSeamVerifier,
    SpecValidator,
    run_spec_preflight,
)
from .spawner import (
    DEFAULT_GIT_LOCK_GRACE_SECONDS,
    DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS,
    DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS,
    DEFAULT_HEARTBEAT_INTERVAL_SECONDS,
    DEFAULT_MAX_CONCURRENCY,
    DEFAULT_POLL_INTERVAL_SECONDS,
    DEFAULT_PREFLIGHT_GIT_LOCK_GRACE_SECONDS,
    DEFAULT_PREFLIGHT_GIT_LOCK_SLEEP_SECONDS,
    DEFAULT_SAFE_CONCURRENCY,
    DEFAULT_SEAM_SIBLING_SCAN_LIMIT,
    DEFAULT_STALL_TIMEOUT_SECONDS,
    DEFAULT_SUBAGENT_MAX_DEPTH,
    DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES,
    ActivityProbeResult,
    SpawnTabResult,
    WaveLoopOutcome,
    build_spawn_parser,
    build_worker_prompt,
    collect_git_lock_forensics,
    enforce_one_way_contract,
    extract_conversation_id_from_payload,
    format_progress_heartbeat,
    is_worker_quiescent,
    probe_worker_activity,
    resolve_transcript_path,
    resolve_worker_model,
    run_multi_wave_loop,
    spawn_conversation_tab,
    spawn_main,
    validate_worker_model,
)
from .state import (
    PHASE_KEYS,
    SCHEMA_VERSION,
    FeatureState,
    GitLockError,
    PathConfinementError,
    PhaseState,
    StateConflictError,
    StateError,
    StatePersistenceError,
    StateValidationError,
    TicketState,
    claim_ticket,
    load_state,
    migrate_legacy_session,
    normalize_commit_sha,
    resolve_confined_path,
    resolve_feature_dir,
    resolve_ticket,
    resolve_workspace_root,
    save_state,
    short_commit_sha,
    unclaim_ticket,
    validate_feature_slug,
)
from .updater import (
    CANONICAL_RUNTIME_ASSETS,
    DEFAULT_BASE_URL,
    DEFAULT_BRANCH,
    DEFAULT_REPO,
    UpdateConfig,
    UpdateError,
    UpdateResult,
    UpdateValidationError,
    atomic_swap_bundle,
    fetch_bundle_to_staging,
    resolve_plugin_target,
    run_self_update,
    validate_staged_bundle,
)

__all__ = [
    "CANONICAL_RUNTIME_ASSETS",
    "CC_REPORT_CONTINUATION_NOTICE",
    "DEFAULT_BASE_URL",
    "DEFAULT_BRANCH",
    "DEFAULT_GIT_LOCK_GRACE_SECONDS",
    "DEFAULT_GIT_PROBE_MIN_INTERVAL_SECONDS",
    "DEFAULT_GIT_SUBPROCESS_TIMEOUT_SECONDS",
    "DEFAULT_HEARTBEAT_INTERVAL_SECONDS",
    "DEFAULT_MAX_CONCURRENCY",
    "DEFAULT_POLL_INTERVAL_SECONDS",
    "DEFAULT_PREFLIGHT_GIT_LOCK_GRACE_SECONDS",
    "DEFAULT_PREFLIGHT_GIT_LOCK_SLEEP_SECONDS",
    "DEFAULT_REPO",
    "DEFAULT_SAFE_CONCURRENCY",
    "DEFAULT_SEAM_SIBLING_SCAN_LIMIT",
    "DEFAULT_STALL_TIMEOUT_SECONDS",
    "DEFAULT_SUBAGENT_MAX_DEPTH",
    "DEFAULT_TRANSCRIPT_SCAN_MAX_BYTES",
    "PACKAGE_DIR",
    "PHASE_KEYS",
    "PLUGIN_ROOT",
    "SCHEMA_VERSION",
    "SCRIPTS_DIR",
    "ActivityProbeResult",
    "DagCycleError",
    "DagValidationResult",
    "FeatureState",
    "GitLockError",
    "PathConfinementError",
    "PhaseState",
    "PhaseTransitionResult",
    "ReconciliationSummary",
    "Requirement",
    "ScaffoldEmptyError",
    "Scenario",
    "SpecAST",
    "SpecASTParser",
    "SpecBaselineDiffChecker",
    "SpecCoverageChecker",
    "SpecPreflightError",
    "SpecPreflightResult",
    "SpecReconciler",
    "SpecSeamVerifier",
    "SpecValidator",
    "SpawnTabResult",
    "StateConflictError",
    "StateError",
    "StatePersistenceError",
    "StateValidationError",
    "TicketState",
    "UpdateConfig",
    "UpdateError",
    "UpdateResult",
    "UpdateValidationError",
    "WaveLoopOutcome",
    "atomic_swap_bundle",
    "bootstrap_plugin_runtime",
    "build_parser",
    "build_spawn_parser",
    "build_worker_prompt",
    "claim_ticket",
    "collect_git_lock_forensics",
    "compute_active_frontier",
    "enforce_one_way_contract",
    "extract_conversation_id_from_payload",
    "fetch_bundle_to_staging",
    "format_phase_signal",
    "format_progress_heartbeat",
    "format_stop_turn_banner",
    "get_plugin_root",
    "is_worker_quiescent",
    "load_state",
    "main",
    "matches_ticket_commit",
    "migrate_legacy_session",
    "normalize_commit_sha",
    "parse_ticket_blockers",
    "probe_worker_activity",
    "reconcile_feature",
    "render_task_graph",
    "report_phase",
    "resolve_confined_path",
    "resolve_feature_dir",
    "resolve_plugin_target",
    "resolve_ticket",
    "resolve_transcript_path",
    "resolve_worker_model",
    "resolve_workspace_root",
    "run_multi_wave_loop",
    "run_self_update",
    "run_spec_preflight",
    "save_state",
    "scan_resolved_ticket_ids",
    "short_commit_sha",
    "spawn_conversation_tab",
    "spawn_main",
    "start_phase",
    "topological_sort_tickets",
    "unclaim_ticket",
    "validate_dag",
    "validate_feature_slug",
    "validate_staged_bundle",
    "validate_worker_model",
    "write_task_graph",
]
