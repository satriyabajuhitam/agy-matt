"""
Unit and behavioral test suite for Python Scenario Factory Blueprint and Sequence Generator.
Conforms strictly to Track 6 Ticket 08 acceptance criteria [PY-SCEN-01] and [PY-SCEN-02].
"""

import concurrent.futures
import os
import sys
from pathlib import Path
import unittest

from pydantic import BaseModel, Field, ValidationError
from typing import Optional, Dict, Any, List, Callable

REPO_ROOT = Path(__file__).resolve().parent.parent
RESOURCES_DIR = REPO_ROOT / "skills" / "scenario" / "resources"
if str(RESOURCES_DIR) not in sys.path:
    sys.path.insert(0, str(RESOURCES_DIR))

from factory_template import (  # type: ignore[import-not-found]
    sequence,
    reset_sequences,
    define_factory,
    Factory,
    create_scenario,
    deep_merge,
    topological_sort_models,
    create_db_seeder,
    DatabaseSeeder,
    TopologicalSortError,
    SeedingError,
)



class UserModel(BaseModel):
    id: int
    email: str
    name: str = "Default User"
    role: str = "MEMBER"
    is_active: bool = True
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ProfileModel(BaseModel):
    bio: str
    website: Optional[str] = None
    preferences: Dict[str, Any] = Field(default_factory=dict)


class UserWithProfileModel(BaseModel):
    id: int
    email: str
    profile: ProfileModel


class TestDeterministicSequenceGenerator(unittest.TestCase):
    """Verifies [PY-SCEN-01] and [EDGE-PY-SCEN-02] deterministic sequence generation and test isolation."""

    def setUp(self) -> None:
        reset_sequences()

    def tearDown(self) -> None:
        reset_sequences()

    def test_deterministic_monotonically_increasing_sequence(self) -> None:
        """[PY-SCEN-01]: Successive calls produce deterministic, monotonically increasing values."""
        user_seq = sequence(lambda n: f"user_{n}@example.com")
        self.assertEqual(user_seq(), "user_1@example.com")
        self.assertEqual(user_seq(), "user_2@example.com")
        self.assertEqual(user_seq(), "user_3@example.com")

    def test_global_reset_sequences_isolation(self) -> None:
        """[PY-SCEN-01]: reset_sequences resets counters to initial state (1) for test isolation."""
        user_seq = sequence(lambda n: f"user_{n}@example.com")
        order_seq = sequence(lambda n: f"order_{n:04d}")

        self.assertEqual(user_seq(), "user_1@example.com")
        self.assertEqual(user_seq(), "user_2@example.com")
        self.assertEqual(order_seq(), "order_0001")

        reset_sequences()

        self.assertEqual(user_seq(), "user_1@example.com")
        self.assertEqual(order_seq(), "order_0001")

    def test_individual_sequence_reset(self) -> None:
        """Verifies individual sequence instance reset method resets only that sequence."""
        seq_a = sequence(lambda n: f"A_{n}")
        seq_b = sequence(lambda n: f"B_{n}")

        self.assertEqual(seq_a(), "A_1")
        self.assertEqual(seq_a(), "A_2")
        self.assertEqual(seq_b(), "B_1")

        seq_a.reset()
        self.assertEqual(seq_a(), "A_1")
        self.assertEqual(seq_b(), "B_2")

    def test_concurrent_sequence_generation_thread_safety(self) -> None:
        """[EDGE-PY-SCEN-02]: Sequence generation is thread-safe under concurrent execution."""
        counter_seq = sequence(lambda n: n)
        total_requests = 1000
        worker_threads = 10

        def fetch_numbers(count: int) -> List[int]:
            return [counter_seq() for _ in range(count)]

        with concurrent.futures.ThreadPoolExecutor(max_workers=worker_threads) as executor:
            futures = [
                executor.submit(fetch_numbers, total_requests // worker_threads)
                for _ in range(worker_threads)
            ]
            all_numbers: List[int] = []
            for future in concurrent.futures.as_completed(futures):
                all_numbers.extend(future.result())

        self.assertEqual(len(all_numbers), total_requests)
        self.assertEqual(len(set(all_numbers)), total_requests)
        self.assertEqual(min(all_numbers), 1)
        self.assertEqual(max(all_numbers), total_requests)


class TestInMemoryPydanticFactory(unittest.TestCase):
    """Verifies [PY-SCEN-02] and [ERR-PY-SCEN-01] in-memory Pydantic v2 fixture generation."""

    def setUp(self) -> None:
        reset_sequences()

    def tearDown(self) -> None:
        reset_sequences()

    def test_in_memory_fixture_generation_with_defaults(self) -> None:
        """[PY-SCEN-02]: Creates typed factory returning validated Pydantic model instances."""
        user_id_seq = sequence(lambda n: n)
        user_email_seq = sequence(lambda n: f"member_{n}@acme.corp")

        user_factory = define_factory(
            UserModel,
            id=user_id_seq,
            email=user_email_seq,
            name="Alice Cooper",
            role="ADMIN",
        )

        user1 = user_factory.build()
        self.assertIsInstance(user1, UserModel)
        self.assertEqual(user1.id, 1)
        self.assertEqual(user1.email, "member_1@acme.corp")
        self.assertEqual(user1.name, "Alice Cooper")
        self.assertEqual(user1.role, "ADMIN")
        self.assertTrue(user1.is_active)

        user2 = user_factory()
        self.assertIsInstance(user2, UserModel)
        self.assertEqual(user2.id, 2)
        self.assertEqual(user2.email, "member_2@acme.corp")

    def test_dynamic_override_kwargs_merging(self) -> None:
        """[PY-SCEN-02]: Optional override kwargs dynamically merge with default attributes."""
        user_factory = define_factory(
            UserModel,
            id=sequence(lambda n: n),
            email=sequence(lambda n: f"u_{n}@domain.com"),
            name="Default Name",
            role="MEMBER",
        )

        custom_user = user_factory(
            name="Custom Name",
            role="SUPERADMIN",
            is_active=False,
        )

        self.assertEqual(custom_user.name, "Custom Name")
        self.assertEqual(custom_user.role, "SUPERADMIN")
        self.assertFalse(custom_user.is_active)
        self.assertEqual(custom_user.id, 1)
        self.assertEqual(custom_user.email, "u_1@domain.com")

    def test_deep_partial_attribute_override_merging(self) -> None:
        """[PY-SCEN-02]: Nested dictionary attributes merge deeply with partial overrides."""
        factory = define_factory(
            UserWithProfileModel,
            id=sequence(lambda n: n),
            email=sequence(lambda n: f"test_{n}@example.com"),
            profile={
                "bio": "Software Engineer",
                "website": "https://example.com",
                "preferences": {
                    "theme": "dark",
                    "notifications": {"email": True, "sms": False},
                },
            },
        )

        user = factory(
            profile={
                "preferences": {
                    "notifications": {"sms": True},
                }
            }
        )

        self.assertEqual(user.profile.bio, "Software Engineer")
        self.assertEqual(user.profile.website, "https://example.com")
        self.assertEqual(user.profile.preferences["theme"], "dark")
        self.assertEqual(user.profile.preferences["notifications"]["email"], True)
        self.assertEqual(user.profile.preferences["notifications"]["sms"], True)

    def test_builder_function_support(self) -> None:
        """Verifies define_factory supports a callable default builder function."""
        def default_builder() -> Dict[str, Any]:
            return {
                "id": 99,
                "email": "builder@example.com",
                "metadata": {"source": "builder_fn"},
            }

        factory = define_factory(UserModel, default_builder)
        instance = factory(name="Overridden Name")
        self.assertEqual(instance.id, 99)
        self.assertEqual(instance.email, "builder@example.com")
        self.assertEqual(instance.name, "Overridden Name")
        self.assertEqual(instance.metadata["source"], "builder_fn")

    def test_build_list_generates_multiple_instances(self) -> None:
        """Verifies build_list produces an array of uniquely incremented model instances."""
        user_factory = define_factory(
            UserModel,
            id=sequence(lambda n: n),
            email=sequence(lambda n: f"usr_{n}@test.org"),
            role="TESTER",
        )

        users = user_factory.build_list(5, role="GUEST")
        self.assertEqual(len(users), 5)
        for i, u in enumerate(users, start=1):
            self.assertIsInstance(u, UserModel)
            self.assertEqual(u.id, i)
            self.assertEqual(u.email, f"usr_{i}@test.org")
            self.assertEqual(u.role, "GUEST")

    def test_schema_validation_error_on_invalid_types(self) -> None:
        """[ERR-PY-SCEN-01]: Schema validation failure on invalid factory override attributes."""
        user_factory = define_factory(
            UserModel,
            id=sequence(lambda n: n),
            email="valid@example.com",
        )

        with self.assertRaises(ValidationError) as ctx:
            user_factory(id="not-an-integer-or-coercible-string-xyz-!!!")

        err_msg = str(ctx.exception)
        self.assertIn("id", err_msg)

    def test_schema_validation_error_on_missing_required_fields(self) -> None:
        """[ERR-PY-SCEN-01]: Missing required fields raise ValidationError at boundary."""
        incomplete_factory = define_factory(UserModel, name="Only Name Provided")

        with self.assertRaises(ValidationError) as ctx:
            incomplete_factory()

        err_msg = str(ctx.exception)
        self.assertTrue("id" in err_msg or "email" in err_msg)


class TestScenarioComposer(unittest.TestCase):
    """Verifies multi-entity scenario composer and error handling."""

    def setUp(self) -> None:
        reset_sequences()

    def tearDown(self) -> None:
        reset_sequences()

    def test_create_scenario_success(self) -> None:
        """Verifies create_scenario invokes scenario generator registered in registry."""
        user_factory = define_factory(
            UserModel,
            id=sequence(lambda n: n),
            email=sequence(lambda n: f"agent_{n}@ai.com"),
        )

        registry = {
            "onboarded_team": lambda: {
                "owner": user_factory(role="OWNER"),
                "member": user_factory(role="MEMBER"),
            }
        }

        result = create_scenario("onboarded_team", registry)
        self.assertIn("owner", result)
        self.assertIn("member", result)
        self.assertEqual(result["owner"].id, 1)
        self.assertEqual(result["owner"].role, "OWNER")
        self.assertEqual(result["member"].id, 2)
        self.assertEqual(result["member"].role, "MEMBER")

    def test_create_scenario_missing_registration_raises_informative_error(self) -> None:
        """[ERR-PY-SCEN-02]: Unregistered factory/scenario raises KeyError with available keys."""
        registry: Dict[str, Callable[[], Dict[str, Any]]] = {
            "scenario_alpha": lambda: {},
            "scenario_beta": lambda: {},
        }

        with self.assertRaises(KeyError) as ctx:
            create_scenario("scenario_gamma", registry)

        err_msg = str(ctx.exception)
        self.assertIn("scenario_gamma", err_msg)
        self.assertIn("scenario_alpha", err_msg)
        self.assertIn("scenario_beta", err_msg)


class TestFileConventionsAndSymlink(unittest.TestCase):
    """Verifies canonical Python factory template resource file exists without hyphenated duplicate."""

    def test_resource_files_exist(self) -> None:
        """Verifies skills/scenario/resources/factory_template.py exists and duplicate factory-template.py is removed."""
        mod_file = RESOURCES_DIR / "factory_template.py"
        alias_file = RESOURCES_DIR / "factory-template.py"

        self.assertTrue(mod_file.exists(), f"Missing {mod_file}")
        self.assertFalse(alias_file.exists(), f"Duplicate alias should be removed: {alias_file}")


# ============================================================================
# SQLAlchemy 2.0 Test Models for Topological Sorting & Seeding
# ============================================================================

from sqlalchemy import ForeignKey, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class SqlTestBase(DeclarativeBase):
    pass


class SqlTenant(SqlTestBase):
    __tablename__ = "sql_tenants"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)


class SqlUser(SqlTestBase):
    __tablename__ = "sql_users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(Integer, ForeignKey("sql_tenants.id"))
    manager_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("sql_users.id"), nullable=True)
    email: Mapped[str] = mapped_column(String(100), unique=True)


class SqlProject(SqlTestBase):
    __tablename__ = "sql_projects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(Integer, ForeignKey("sql_tenants.id"))
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("sql_users.id"))
    title: Mapped[str] = mapped_column(String(100))


class SqlNodeA(SqlTestBase):
    __tablename__ = "sql_node_a"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    b_id: Mapped[int] = mapped_column(Integer, ForeignKey("sql_node_b.id"), nullable=False)


class SqlNodeB(SqlTestBase):
    __tablename__ = "sql_node_b"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    a_id: Mapped[int] = mapped_column(Integer, ForeignKey("sql_node_a.id"), nullable=False)


class SqlCompany(SqlTestBase):
    __tablename__ = "sql_companies"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50))
    ceo_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("sql_employees.id"), nullable=True)


class SqlEmployee(SqlTestBase):
    __tablename__ = "sql_employees"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("sql_companies.id"))
    name: Mapped[str] = mapped_column(String(50))


class TestTopologicalSortModels(unittest.TestCase):
    """Verifies [PY-SCEN-03] and [EDGE-PY-SCEN-01] model dependency analysis and topological sorting."""

    def test_topological_sort_linear_and_dag_hierarchy(self) -> None:
        """[PY-SCEN-03]: Sorts table insertions in topological foreign-key order (parent before child)."""
        # Given arbitrary order: Project depends on Tenant and User; User depends on Tenant.
        models = [SqlProject, SqlUser, SqlTenant]
        sorted_models = topological_sort_models(models)

        # Tenant must precede User, and User must precede Project
        self.assertEqual(list(sorted_models), [SqlTenant, SqlUser, SqlProject])

    def test_topological_sort_detects_self_referential_dependency(self) -> None:
        """[EDGE-PY-SCEN-01]: Detects self-referential relationships and enables two-pass insertion."""
        # SqlUser has manager_id -> SqlUser.id
        sorted_models = topological_sort_models([SqlUser, SqlTenant])

        self.assertEqual(list(sorted_models), [SqlTenant, SqlUser])
        # Two-pass field metadata recorded for self-referential manager_id
        two_pass_fields = getattr(sorted_models, "two_pass_fields", [])
        self.assertTrue(any(f.fk_column == "manager_id" for f in two_pass_fields))

    def test_topological_sort_unresolvable_circular_dependency_raises_error(self) -> None:
        """[EDGE-PY-SCEN-01]: Non-nullable mutual dependencies raise descriptive TopologicalSortError."""
        with self.assertRaises(TopologicalSortError) as ctx:
            topological_sort_models([SqlNodeA, SqlNodeB])

        err_msg = str(ctx.exception)
        self.assertTrue("Circular" in err_msg or "cycle" in err_msg.lower())
        self.assertTrue("SqlNodeA" in err_msg or "sql_node_a" in err_msg)

    def test_topological_sort_resolves_circular_with_nullable_fk(self) -> None:
        """[EDGE-PY-SCEN-01]: Resolves mutual cycle with nullable FK via two-pass insertion strategy."""
        plan = topological_sort_models([SqlCompany, SqlEmployee])

        # Both models included in plan
        self.assertEqual(len(plan), 2)
        # Deferred FK recorded for two-pass insertion
        two_pass_fields = getattr(plan, "two_pass_fields", [])
        self.assertTrue(any(f.fk_column == "ceo_id" for f in two_pass_fields))


class TestRelationalDatabaseSeeder(unittest.TestCase):
    """Verifies [PY-SCEN-03], [ERR-PY-SCEN-03], and [EDGE-PY-SCEN-01] database seeding and rollback."""

    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        SqlTestBase.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        reset_sequences()

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_seeder_persists_in_topological_order_and_propagates_fks(self) -> None:
        """[PY-SCEN-03]: Seeds entities in topological order and dynamically propagates foreign keys."""
        with self.session_factory() as session:
            seeder = create_db_seeder(session)

            # Passed in non-topological order: Project, User, Tenant
            results = seeder.seed([
                (SqlProject, {"title": "Lunar Launch"}),
                (SqlUser, {"email": "commander@lunar.corp"}),
                (SqlTenant, {"name": "Lunar Operations"}),
            ])

            seeded_tenant = results[SqlTenant][0]
            seeded_user = results[SqlUser][0]
            seeded_project = results[SqlProject][0]

            self.assertIsNotNone(seeded_tenant.id)
            self.assertIsNotNone(seeded_user.id)
            self.assertIsNotNone(seeded_project.id)

            # Parent entity (Tenant) was seeded before User, and PK propagated to user.tenant_id
            self.assertEqual(seeded_user.tenant_id, seeded_tenant.id)
            # Primary keys propagated to child foreign keys
            self.assertEqual(seeded_project.tenant_id, seeded_tenant.id)
            self.assertEqual(seeded_project.user_id, seeded_user.id)

            # Verify records exist in DB
            db_user = session.get(SqlUser, seeded_user.id)
            self.assertIsNotNone(db_user)
            assert db_user is not None
            self.assertEqual(db_user.email, "commander@lunar.corp")

    def test_seeder_transaction_rollback_on_constraint_failure(self) -> None:
        """[ERR-PY-SCEN-03]: Database insert constraint violation triggers session.rollback() and re-raises."""
        with self.session_factory() as session:
            seeder = create_db_seeder(session)

            # Seed an initial valid tenant and user
            seeder.seed_entity(SqlTenant, name="Alpha Corp")
            seeder.seed_entity(SqlUser, email="unique@alpha.com")

            # Attempt to seed an entity with duplicate email (unique constraint violation)
            with self.assertRaises(SeedingError) as ctx:
                seeder.seed_entity(SqlUser, email="unique@alpha.com")

            err_msg = str(ctx.exception)
            self.assertIn("SqlUser", err_msg)

            # Verify transaction was rolled back and session has no uncommitted pending objects
            self.assertEqual(len(session.new), 0)

    def test_seeder_two_pass_circular_and_self_referential_resolution(self) -> None:
        """[EDGE-PY-SCEN-01]: Executes two-pass insertion for circular and self-referential relationships."""
        with self.session_factory() as session:
            seeder = create_db_seeder(session)

            # Seed circular models: SqlCompany and SqlEmployee
            results = seeder.seed([
                (SqlCompany, {"name": "Apex Holdings"}),
                (SqlEmployee, {"name": "Alice CEO"}),
            ])

            company = results[SqlCompany][0]
            employee = results[SqlEmployee][0]

            self.assertIsNotNone(company.id)
            self.assertIsNotNone(employee.id)
            # Two-pass insertion resolved: company.ceo_id points to employee.id, employee.company_id points to company.id
            self.assertEqual(employee.company_id, company.id)
            self.assertEqual(company.ceo_id, employee.id)


if __name__ == "__main__":
    unittest.main()

