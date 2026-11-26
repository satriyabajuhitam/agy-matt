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

from .state import (
    PHASE_KEYS,
    SCHEMA_VERSION,
    FeatureState,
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

__all__ = [
    "PACKAGE_DIR",
    "PHASE_KEYS",
    "PLUGIN_ROOT",
    "SCHEMA_VERSION",
    "SCRIPTS_DIR",
    "FeatureState",
    "PathConfinementError",
    "PhaseState",
    "StateConflictError",
    "StateError",
    "StatePersistenceError",
    "StateValidationError",
    "TicketState",
    "bootstrap_plugin_runtime",
    "claim_ticket",
    "get_plugin_root",
    "load_state",
    "migrate_legacy_session",
    "normalize_commit_sha",
    "resolve_confined_path",
    "resolve_feature_dir",
    "resolve_ticket",
    "resolve_workspace_root",
    "save_state",
    "short_commit_sha",
    "unclaim_ticket",
    "validate_feature_slug",
]
