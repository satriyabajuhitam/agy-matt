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
from typing import Optional, Dict, Any, List

REPO_ROOT = Path(__file__).resolve().parent.parent
RESOURCES_DIR = REPO_ROOT / "skills" / "scenario" / "resources"
if str(RESOURCES_DIR) not in sys.path:
    sys.path.insert(0, str(RESOURCES_DIR))

from factory_template import (
    sequence,
    reset_sequences,
    define_factory,
    Factory,
    create_scenario,
    deep_merge,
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

    def setUp(self):
        reset_sequences()

    def tearDown(self):
        reset_sequences()

    def test_deterministic_monotonically_increasing_sequence(self):
        """[PY-SCEN-01]: Successive calls produce deterministic, monotonically increasing values."""
        user_seq = sequence(lambda n: f"user_{n}@example.com")
        self.assertEqual(user_seq(), "user_1@example.com")
        self.assertEqual(user_seq(), "user_2@example.com")
        self.assertEqual(user_seq(), "user_3@example.com")

    def test_global_reset_sequences_isolation(self):
        """[PY-SCEN-01]: reset_sequences resets counters to initial state (1) for test isolation."""
        user_seq = sequence(lambda n: f"user_{n}@example.com")
        order_seq = sequence(lambda n: f"order_{n:04d}")

        self.assertEqual(user_seq(), "user_1@example.com")
        self.assertEqual(user_seq(), "user_2@example.com")
        self.assertEqual(order_seq(), "order_0001")

        reset_sequences()

        self.assertEqual(user_seq(), "user_1@example.com")
        self.assertEqual(order_seq(), "order_0001")

    def test_individual_sequence_reset(self):
        """Verifies individual sequence instance reset method resets only that sequence."""
        seq_a = sequence(lambda n: f"A_{n}")
        seq_b = sequence(lambda n: f"B_{n}")

        self.assertEqual(seq_a(), "A_1")
        self.assertEqual(seq_a(), "A_2")
        self.assertEqual(seq_b(), "B_1")

        seq_a.reset()
        self.assertEqual(seq_a(), "A_1")
        self.assertEqual(seq_b(), "B_2")

    def test_concurrent_sequence_generation_thread_safety(self):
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

    def setUp(self):
        reset_sequences()

    def tearDown(self):
        reset_sequences()

    def test_in_memory_fixture_generation_with_defaults(self):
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

    def test_dynamic_override_kwargs_merging(self):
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

    def test_deep_partial_attribute_override_merging(self):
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

    def test_builder_function_support(self):
        """Verifies define_factory supports a callable default builder function."""
        def default_builder():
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

    def test_build_list_generates_multiple_instances(self):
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

    def test_schema_validation_error_on_invalid_types(self):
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

    def test_schema_validation_error_on_missing_required_fields(self):
        """[ERR-PY-SCEN-01]: Missing required fields raise ValidationError at boundary."""
        incomplete_factory = define_factory(UserModel, name="Only Name Provided")

        with self.assertRaises(ValidationError) as ctx:
            incomplete_factory()

        err_msg = str(ctx.exception)
        self.assertTrue("id" in err_msg or "email" in err_msg)


class TestScenarioComposer(unittest.TestCase):
    """Verifies multi-entity scenario composer and error handling."""

    def setUp(self):
        reset_sequences()

    def tearDown(self):
        reset_sequences()

    def test_create_scenario_success(self):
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

    def test_create_scenario_missing_registration_raises_informative_error(self):
        """[ERR-PY-SCEN-02]: Unregistered factory/scenario raises KeyError with available keys."""
        registry = {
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
    """Verifies resource file conventions and symlink alias."""

    def test_resource_files_exist(self):
        """Verifies skills/scenario/resources/factory_template.py and alias factory-template.py exist."""
        mod_file = RESOURCES_DIR / "factory_template.py"
        alias_file = RESOURCES_DIR / "factory-template.py"

        self.assertTrue(mod_file.exists(), f"Missing {mod_file}")
        self.assertTrue(alias_file.exists(), f"Missing alias {alias_file}")


if __name__ == "__main__":
    unittest.main()
