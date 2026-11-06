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
    Protocol,
    Sequence,
    Set,
    Tuple,
    Type,
    TypeVar,
    Union,
    cast,
)


try:
    from pydantic import BaseModel, ValidationError
except ImportError:  # pragma: no cover
    BaseModel = None  # type: ignore[assignment, misc]
    ValidationError = TypeError  # type: ignore[assignment, misc]

T = TypeVar("T")
TModel = TypeVar("TModel", bound=Any)
TEntity = TypeVar("TEntity")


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

def deep_merge(target: object, source: object) -> object:
    """Recursively merges source values or dictionaries into target without in-place mutation.

    If target is a Pydantic model instance, its attribute dictionary is extracted
    prior to merging to support partial nested updates.
    """
    if hasattr(target, "model_dump") and callable(getattr(target, "model_dump", None)):
        target = getattr(target, "model_dump")()

    if isinstance(target, dict) and isinstance(source, dict):
        merged: Dict[str, Any] = target.copy()
        for key, value in source.items():
            if key in merged:
                merged[key] = deep_merge(merged[key], value)
            else:
                merged[key] = value
        return merged
    return source


def resolve_value(val: object) -> object:
    """Recursively resolves callables, sequences, and factory builders in nested structures."""
    if callable(val) and not isinstance(val, type):
        fn = cast(Callable[..., object], val)
        return resolve_value(fn())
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
        payload_dict = cast(Dict[str, Any], resolved_payload) if isinstance(resolved_payload, dict) else {}

        return cast(TModel, self.model_cls(**payload_dict))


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
            defaults = cast(Dict[str, Any], deep_merge(default_builder_fn, defaults))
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
    registry: Mapping[str, Callable[..., object]],
    *args: object,
    **kwargs: object,
) -> object:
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


# ============================================================================
# 5. Relational Database Seeder & Topological Foreign-Key Ordering (--db)
# ============================================================================

class TopologicalSortError(RuntimeError):
    """Raised when topological foreign-key ordering encounters unresolvable cyclic dependencies."""

    def __init__(self, message: str, cycle: Optional[List[Type[Any]]] = None) -> None:
        super().__init__(message)
        self.cycle: List[Type[Any]] = cycle or []


class SeedingError(RuntimeError):
    """Raised when database entity seeding fails, wrapping the underlying database error."""

    def __init__(
        self,
        message: str,
        entity_cls: Optional[Type[Any]] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.entity_cls = entity_cls
        self.attributes = attributes


class TwoPassField:
    """Represents a foreign-key relationship requiring two-pass insertion (self-ref or circular)."""

    def __init__(
        self,
        model: Type[Any],
        fk_column: str,
        target_model: Type[Any],
        target_column: str,
        is_self_referential: bool = False,
    ) -> None:
        self.model = model
        self.fk_column = fk_column
        self.target_model = target_model
        self.target_column = target_column
        self.is_self_referential = is_self_referential

    def __repr__(self) -> str:
        return (
            f"TwoPassField({self.model.__name__}.{self.fk_column} -> "
            f"{self.target_model.__name__}.{self.target_column}, self_ref={self.is_self_referential})"
        )


class TopologicalPlan(List[Type[Any]]):
    """Ordered sequence of models with metadata for two-pass resolution and circular detection."""

    def __init__(
        self,
        models: Sequence[Type[Any]],
        two_pass_fields: Optional[List[TwoPassField]] = None,
        cycles_detected: Optional[List[List[Type[Any]]]] = None,
    ) -> None:
        super().__init__(models)
        self.models: List[Type[Any]] = list(models)
        self.two_pass_fields: List[TwoPassField] = two_pass_fields or []
        self.cycles_detected: List[List[Type[Any]]] = cycles_detected or []


def _extract_fk_descriptor(fk: object) -> tuple[str, str, str, bool]:
    """Extracts target table, foreign key column, target column, and nullability from an FK descriptor.

    Returns:
        tuple[str, str, str, bool]: (target_table_name, fk_col, target_col, is_nullable)
    """
    col = getattr(fk, "column", None)
    col_table = getattr(col, "table", None)
    if col_table is not None and hasattr(col_table, "name"):
        target_table_name = str(col_table.name)
    else:
        colspec = getattr(fk, "_colspec", "")
        target_table_name = str(colspec).split(".")[0]

    parent = getattr(fk, "parent", None)
    fk_col = str(parent.name) if parent is not None and hasattr(parent, "name") else ""
    target_col = str(col.name) if col is not None and hasattr(col, "name") else "id"
    is_nullable = bool(getattr(parent, "nullable", True))

    return target_table_name, fk_col, target_col, is_nullable


def topological_sort_models(
    models: Sequence[Type[Any]],
    handle_cycles: bool = True,
) -> TopologicalPlan:
    """Analyzes model foreign-key dependencies and sorts them in topological insertion order.

    Ensures parent entities (e.g. Tenant) are sorted before dependent child entities
    (e.g. User, Project). Detects self-referential relationships and mutual cycles,
    resolving them via two-pass insertion metadata or raising TopologicalSortError.
    """
    if not models:
        return TopologicalPlan([])

    table_to_model: Dict[str, Type[Any]] = {}
    for m in models:
        if hasattr(m, "__table__") and hasattr(m.__table__, "name"):
            table_to_model[m.__table__.name] = m
        table_to_model[m.__name__] = m

    model_list = list(models)
    model_set = set(model_list)

    dependencies: Dict[Type[Any], Set[Type[Any]]] = {m: set() for m in model_list}
    fk_edges: Dict[Tuple[Type[Any], Type[Any]], List[Tuple[str, str, bool]]] = {}
    two_pass_fields: List[TwoPassField] = []

    for m in model_list:
        if hasattr(m, "__table__") and hasattr(m.__table__, "foreign_keys"):
            for fk in m.__table__.foreign_keys:
                target_table_name, fk_col, target_col, is_nullable = _extract_fk_descriptor(fk)

                target_model = table_to_model.get(target_table_name)
                if target_model and target_model in model_set:
                    if target_model == m:
                        two_pass_fields.append(
                            TwoPassField(
                                model=m,
                                fk_column=fk_col,
                                target_model=m,
                                target_column=target_col,
                                is_self_referential=True,
                            )
                        )
                    else:
                        dependencies[m].add(target_model)
                        fk_edges.setdefault((m, target_model), []).append(
                            (fk_col, target_col, is_nullable)
                        )

    def run_kahn(
        deps: Dict[Type[Any], Set[Type[Any]]],
    ) -> Tuple[List[Type[Any]], Dict[Type[Any], Set[Type[Any]]]]:
        current_deps = {m: set(p) for m, p in deps.items()}
        ready = [m for m in model_list if len(current_deps[m]) == 0]
        ordered: List[Type[Any]] = []

        while ready:
            node = ready.pop(0)
            ordered.append(node)
            for m in model_list:
                if node in current_deps[m]:
                    current_deps[m].remove(node)
                    if len(current_deps[m]) == 0 and m not in ordered and m not in ready:
                        ready.append(m)

        return ordered, current_deps

    ordered, remaining_deps = run_kahn(dependencies)

    if len(ordered) == len(model_list):
        return TopologicalPlan(ordered, two_pass_fields=two_pass_fields)

    unresolved = [m for m in model_list if len(remaining_deps[m]) > 0]

    cycles: List[List[Type[Any]]] = []
    visited: Set[Type[Any]] = set()
    for start_node in unresolved:
        if start_node in visited:
            continue
        cycle_path: List[Type[Any]] = []
        curr = start_node
        while curr not in cycle_path:
            cycle_path.append(curr)
            next_nodes = [p for p in remaining_deps[curr] if p in unresolved]
            if not next_nodes:
                break
            curr = next_nodes[0]
        if curr in cycle_path:
            idx = cycle_path.index(curr)
            actual_cycle = cycle_path[idx:]
            cycles.append(actual_cycle)
            visited.update(actual_cycle)

    if not handle_cycles:
        cycle_names = " -> ".join(m.__name__ for m in (cycles[0] if cycles else unresolved))
        raise TopologicalSortError(
            f"Circular foreign-key dependency detected between models: {cycle_names}.",
            cycle=cycles[0] if cycles else unresolved,
        )

    cycle_resolved = False
    for cycle in cycles:
        nullable_edge: Optional[Tuple[Type[Any], Type[Any], str, str]] = None
        for i in range(len(cycle)):
            source = cycle[i]
            target = cycle[(i + 1) % len(cycle)]
            for fk_col, target_col, is_nullable in fk_edges.get((source, target), []):
                if is_nullable:
                    nullable_edge = (source, target, fk_col, target_col)
                    break
            if nullable_edge:
                break

        if nullable_edge:
            source, target, fk_col, target_col = nullable_edge
            two_pass_fields.append(
                TwoPassField(
                    model=source,
                    fk_column=fk_col,
                    target_model=target,
                    target_column=target_col,
                    is_self_referential=False,
                )
            )
            if target in dependencies[source]:
                dependencies[source].remove(target)
            cycle_resolved = True
        else:
            cycle_names = " <-> ".join(m.__name__ for m in cycle)
            raise TopologicalSortError(
                f"Circular foreign-key dependency detected between models: {cycle_names}. "
                "Cannot resolve via two-pass insertion because all foreign keys are non-nullable.",
                cycle=cycle,
            )

    if cycle_resolved:
        ordered, remaining_deps = run_kahn(dependencies)
        if len(ordered) == len(model_list):
            return TopologicalPlan(
                ordered,
                two_pass_fields=two_pass_fields,
                cycles_detected=cycles,
            )

    cycle_names = " -> ".join(m.__name__ for m in unresolved)
    raise TopologicalSortError(
        f"Circular foreign-key dependency detected between models: {cycle_names}.",
        cycle=unresolved,
    )


class DbSessionProtocol(Protocol):
    """Structural protocol defining standard relational database session transaction lifecycle methods."""

    def add(self, instance: object) -> None: ...
    def flush(self) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


class DatabaseSeeder:
    """Relational database seeder with topological foreign-key ordering and transaction safety."""

    def __init__(
        self,
        session: DbSessionProtocol | object,
        models: Optional[Sequence[Type[object]]] = None,
    ) -> None:
        self.session: Any = session
        self.models: List[Type[Any]] = list(models) if models else []
        self._seeded_instances: Dict[Type[Any], List[Any]] = {}
        self._table_to_model: Dict[str, Type[Any]] = {}
        if models:
            for m in models:
                if hasattr(m, "__table__") and hasattr(m.__table__, "name"):
                    self._table_to_model[m.__table__.name] = m
                self._table_to_model[m.__name__] = m

    def _register_model(self, model_cls: Type[Any]) -> None:
        if model_cls not in self.models:
            self.models.append(model_cls)
        if hasattr(model_cls, "__table__") and hasattr(model_cls.__table__, "name"):
            self._table_to_model[model_cls.__table__.name] = model_cls
        self._table_to_model[model_cls.__name__] = model_cls

    def _propagate_foreign_keys(self, model_cls: Type[Any], attrs: Dict[str, Any]) -> None:
        """Dynamically propagates primary key references from parent entities to child foreign keys."""
        if not hasattr(model_cls, "__table__") or not hasattr(model_cls.__table__, "foreign_keys"):
            return

        for fk in model_cls.__table__.foreign_keys:
            target_table, fk_col, target_col, _ = _extract_fk_descriptor(fk)
            if not fk_col:
                continue

            if fk_col not in attrs or attrs[fk_col] is None:
                target_model = self._table_to_model.get(target_table)
                if not target_model:
                    for seeded_cls in self._seeded_instances:
                        if hasattr(seeded_cls, "__table__") and getattr(seeded_cls.__table__, "name", "") == target_table:
                            target_model = seeded_cls
                            break

                if target_model and target_model in self._seeded_instances:
                    parent_instances = self._seeded_instances[target_model]
                    if parent_instances:
                        latest_parent = parent_instances[-1]
                        pk_val = getattr(latest_parent, target_col, None)
                        if pk_val is not None:
                            attrs[fk_col] = pk_val

    def seed_entity(self, model: Type[TEntity], **attributes: object) -> TEntity:
        """Seeds a single entity instance, dynamically propagating foreign keys and ensuring rollback on error."""
        self._register_model(model)
        attrs = dict(attributes)
        self._propagate_foreign_keys(model, attrs)

        try:
            instance = model(**attrs)
            self.session.add(instance)
            self.session.flush()
            self.session.commit()
            self._seeded_instances.setdefault(model, []).append(instance)
            return instance
        except Exception as exc:
            self.session.rollback()
            raise SeedingError(
                f"Seeding failed for entity {model.__name__} with attributes {attributes}: {exc}",
                entity_cls=model,
                attributes=attributes,
            ) from exc

    def seed(
        self,
        items: Union[
            Sequence[Tuple[Type[Any], Dict[str, Any]]],
            Mapping[Type[Any], Union[Dict[str, Any], Sequence[Dict[str, Any]]]],
        ],
    ) -> Dict[Type[Any], List[Any]]:
        """Seeds multiple entities in foreign-key topological order with dynamic PK propagation.

        Supports two-pass insertion for circular and self-referential relationships.
        Rolls back the active transaction and raises SeedingError on constraint failure.
        """
        items_by_model: Dict[Type[Any], List[Dict[str, Any]]] = {}
        models_order_hint: List[Type[Any]] = []

        if isinstance(items, Mapping):
            for model_cls, record_or_list in items.items():
                self._register_model(model_cls)
                if model_cls not in models_order_hint:
                    models_order_hint.append(model_cls)
                if isinstance(record_or_list, (list, tuple)):
                    items_by_model[model_cls] = [dict(r) for r in record_or_list]
                elif isinstance(record_or_list, dict):
                    items_by_model[model_cls] = [dict(record_or_list)]
        else:
            for model_cls, record_attrs in items:
                self._register_model(model_cls)
                if model_cls not in models_order_hint:
                    models_order_hint.append(model_cls)
                items_by_model.setdefault(model_cls, []).append(dict(record_attrs))

        plan = topological_sort_models(models_order_hint)

        two_pass_field_map: Dict[Tuple[Type[Any], str], TwoPassField] = {
            (f.model, f.fk_column): f for f in plan.two_pass_fields
        }

        seeded_results: Dict[Type[Any], List[Any]] = {}
        deferred_updates: List[Tuple[Any, TwoPassField, Any]] = []

        try:
            for model_cls in plan:
                records = items_by_model.get(model_cls, [])
                for record_attrs in records:
                    attrs = dict(record_attrs)

                    deferred_for_record: List[Tuple[str, TwoPassField, Any]] = []
                    for (m, fk_col), tpf in two_pass_field_map.items():
                        if m == model_cls:
                            original_val = attrs.get(fk_col)
                            attrs[fk_col] = None
                            deferred_for_record.append((fk_col, tpf, original_val))

                    self._propagate_foreign_keys(model_cls, attrs)

                    instance = model_cls(**attrs)
                    self.session.add(instance)
                    self.session.flush()

                    seeded_results.setdefault(model_cls, []).append(instance)
                    self._seeded_instances.setdefault(model_cls, []).append(instance)

                    for fk_col, tpf, original_val in deferred_for_record:
                        deferred_updates.append((instance, tpf, original_val))

            for instance, tpf, original_val in deferred_updates:
                resolved_fk_val: Any = original_val
                if resolved_fk_val is None:
                    target_instances = seeded_results.get(tpf.target_model, [])
                    if target_instances:
                        if tpf.is_self_referential:
                            if len(target_instances) > 1 and instance != target_instances[0]:
                                resolved_fk_val = getattr(target_instances[0], tpf.target_column, None)
                        else:
                            latest_target = target_instances[-1]
                            resolved_fk_val = getattr(latest_target, tpf.target_column, None)

                if resolved_fk_val is not None:
                    setattr(instance, tpf.fk_column, resolved_fk_val)
                    self.session.add(instance)
                    self.session.flush()

            self.session.commit()
            return seeded_results

        except Exception as exc:
            self.session.rollback()
            raise SeedingError(
                f"Database seeding transaction failed and was rolled back: {exc}",
            ) from exc


def create_db_seeder(
    session: DbSessionProtocol | object,
    models: Optional[Sequence[Type[object]]] = None,
) -> DatabaseSeeder:
    """Creates a relational DatabaseSeeder instance bound to an active database session."""
    return DatabaseSeeder(session=session, models=models)

