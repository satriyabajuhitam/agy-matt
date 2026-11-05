"""
skills/scenario/resources/factory_template.py
Dual-Mode Type-Safe Scenario Fixture Blueprint (Antigravity Python Edition)

Implements Matt Pocock engineering standards for Python:
- Monotonically increasing thread-safe sequence generators with global test isolation reset.
- Mode `--memory`: pure in-memory fixture generation for Pydantic v2 domain models.
- Deep partial attribute override merging with callable/sequence resolution.
- Strict boundary validation: invalid types or missing required fields raise ValidationError.
"""

from __future__ import annotations

import threading
from typing import (
    Any,
    Callable,
    Dict,
    Generic,
    List,
    Mapping,
    Optional,
    Type,
    TypeVar,
    Union,
)

try:
    from pydantic import BaseModel, ValidationError
except ImportError:  # pragma: no cover
    BaseModel = None  # type: ignore[assignment, misc]
    ValidationError = TypeError  # type: ignore[assignment, misc]

T = TypeVar("T")
TModel = TypeVar("TModel", bound=Any)


# ============================================================================
# 1. Deterministic Sequence Generator & Counter Registry
# ============================================================================

class SequenceGenerator(Generic[T]):
    """Thread-safe deterministic sequence counter generator.

    Guarantees monotonically increasing sequence values starting at 1 across
    concurrent test worker threads protected by an internal reentrant lock.
    """

    def __init__(self, generator_fn: Callable[[int], T]) -> None:
        self._generator_fn = generator_fn
        self._counter: int = 0
        self._lock = threading.Lock()

    def __call__(self) -> T:
        with self._lock:
            self._counter += 1
            current = self._counter
        return self._generator_fn(current)

    def reset(self) -> None:
        with self._lock:
            self._counter = 0


_active_sequences: List[SequenceGenerator[Any]] = []
_registry_lock = threading.Lock()


def sequence(generator_fn: Callable[[int], T]) -> SequenceGenerator[T]:
    """Creates a deterministic sequence generator yielding incrementing values.

    Counters start at 1 and advance sequentially (1, 2, 3...) per invocation.
    Each sequence instance registers itself into the global reset registry.

    Example:
        user_email_seq = sequence(lambda n: f"user_{n}@example.com")
        e1 = user_email_seq()  # 'user_1@example.com'
        e2 = user_email_seq()  # 'user_2@example.com'
    """
    seq = SequenceGenerator(generator_fn)
    with _registry_lock:
        _active_sequences.append(seq)
    return seq


def reset_sequences() -> None:
    """Resets all registered sequence counters back to 0.

    Invoked in test setup/teardown lifecycle fixtures to ensure deterministic test isolation.
    """
    with _registry_lock:
        for seq in _active_sequences:
            seq.reset()


# ============================================================================
# 2. Attribute Merging & Value Resolution Utilities
# ============================================================================

def deep_merge(target: Any, source: Any) -> Any:
    """Recursively merges source values or dictionaries into target without in-place mutation.

    If target is a Pydantic model instance, its attribute dictionary is extracted
    prior to merging to support partial nested updates.
    """
    if hasattr(target, "model_dump") and callable(target.model_dump):
        target = target.model_dump()

    if isinstance(target, dict) and isinstance(source, dict):
        merged: Dict[str, Any] = target.copy()
        for key, value in source.items():
            if key in merged:
                merged[key] = deep_merge(merged[key], value)
            else:
                merged[key] = value
        return merged
    return source


def resolve_value(val: Any) -> Any:
    """Recursively resolves callables, sequences, and factory builders in nested structures."""
    if callable(val) and not isinstance(val, type):
        return resolve_value(val())
    if isinstance(val, dict):
        return {k: resolve_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [resolve_value(item) for item in val]
    return val


# ============================================================================
# 3. In-Memory Pydantic v2 Factory Engine (--memory)
# ============================================================================

class Factory(Generic[TModel]):
    """Type-safe factory returning validated Pydantic model instances."""

    def __init__(
        self,
        model_cls: Type[TModel],
        default_builder: Optional[Callable[[], Dict[str, Any]]] = None,
        defaults: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.model_cls = model_cls
        self.default_builder = default_builder
        self.defaults: Dict[str, Any] = defaults or {}

    def build(self, **overrides: Any) -> TModel:
        """Generates an in-memory Pydantic model instance with merged attributes."""
        base_attributes: Dict[str, Any] = {}
        if self.default_builder is not None:
            builder_attrs = self.default_builder()
            if isinstance(builder_attrs, dict):
                base_attributes.update(builder_attrs)

        merged_defaults = deep_merge(base_attributes, self.defaults)
        merged_payload = deep_merge(merged_defaults, overrides)
        resolved_payload = resolve_value(merged_payload)

        return self.model_cls(**resolved_payload)

    def __call__(self, **overrides: Any) -> TModel:
        """Syntactic shortcut allowing factory instance invocation directly."""
        return self.build(**overrides)

    def build_list(self, count: int, **overrides: Any) -> List[TModel]:
        """Generates a list of validated in-memory model instances."""
        return [self.build(**overrides) for _ in range(count)]


def define_factory(
    model_cls: Type[TModel],
    default_builder_fn: Optional[Union[Callable[[], Dict[str, Any]], Dict[str, Any]]] = None,
    **defaults: Any,
) -> Factory[TModel]:
    """Defines an in-memory factory for a domain model.

    Args:
        model_cls: Pydantic BaseModel class to instantiate.
        default_builder_fn: Optional callable producing base attributes, or initial dict.
        **defaults: Static or sequence attributes for the model.
    """
    builder_fn: Optional[Callable[[], Dict[str, Any]]] = None

    if default_builder_fn is not None:
        if callable(default_builder_fn):
            builder_fn = default_builder_fn
        elif isinstance(default_builder_fn, dict):
            defaults = deep_merge(default_builder_fn, defaults)
        else:
            raise TypeError(
                f"default_builder_fn must be callable or dict, got {type(default_builder_fn).__name__}"
            )

    return Factory(
        model_cls=model_cls,
        default_builder=builder_fn,
        defaults=defaults,
    )


# ============================================================================
# 4. Multi-Entity Scenario Composer
# ============================================================================

def create_scenario(
    name: str,
    registry: Mapping[str, Callable[..., Any]],
    *args: Any,
    **kwargs: Any,
) -> Any:
    """Executes a registered scenario composer function by name.

    Raises:
        KeyError: If scenario name is unregistered, listing all available scenario names.
    """
    if name not in registry:
        registered = sorted(list(registry.keys()))
        raise KeyError(
            f"Scenario '{name}' not found in registry. Registered scenarios: {registered}"
        )

    handler = registry[name]
    if not callable(handler):
        raise TypeError(f"Scenario handler for '{name}' must be callable, got {type(handler).__name__}")

    return handler(*args, **kwargs)
