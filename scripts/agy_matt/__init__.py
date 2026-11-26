"""
scripts/agy_matt/__init__.py

Plugin-private modular runtime namespace for agy-matt.
Exposes core Feature State Store types and operations cleanly via package-relative imports.
"""

from __future__ import annotations

from .state import (
    PHASE_KEYS,
    SCHEMA_VERSION,
    FeatureState,
    PhaseState,
    StateConflictError,
    StateError,
    StatePersistenceError,
    StateValidationError,
    TicketState,
    load_state,
    migrate_legacy_session,
    normalize_commit_sha,
    save_state,
    short_commit_sha,
)

__all__ = [
    "PHASE_KEYS",
    "SCHEMA_VERSION",
    "FeatureState",
    "PhaseState",
    "StateConflictError",
    "StateError",
    "StatePersistenceError",
    "StateValidationError",
    "TicketState",
    "load_state",
    "migrate_legacy_session",
    "normalize_commit_sha",
    "save_state",
    "short_commit_sha",
]
