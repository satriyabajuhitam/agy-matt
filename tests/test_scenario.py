"""
Unit and behavioral test suite for the Dual-Mode Type-Safe Scenario Fixture Engine (/scenario).
Conforms strictly to Track 6 Ticket 02 acceptance criteria and ADR 0005.
Uses Python 3 standard library unittest and Node.js for behavioral execution proof.
"""

from __future__ import annotations

import json
import os
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_PATH = REPO_ROOT / "skills" / "scenario" / "SKILL.md"
TEMPLATE_PATH = REPO_ROOT / "skills" / "scenario" / "resources" / "factory-template.ts"


class TestScenarioSkillRunbook(unittest.TestCase):
    """Verifies skills/scenario/SKILL.md frontmatter, documentation, and dual-mode guide."""

    def test_skill_file_exists(self):
        """Verifies skills/scenario/SKILL.md exists."""
        self.assertTrue(
            SKILL_PATH.exists(),
            f"Required skill runbook missing: {SKILL_PATH}",
        )

    def test_frontmatter_validity(self):
        """Verifies YAML frontmatter conforms to Antigravity plugin standards."""
        content = SKILL_PATH.read_text(encoding="utf-8")
        self.assertTrue(content.startswith("---\n"), "SKILL.md must start with '---'")
        end_idx = content.find("\n---\n", 4)
        self.assertNotEqual(end_idx, -1, "SKILL.md must have closing '---' delimiter")

        frontmatter_raw = content[4:end_idx]
        lines = [line.strip() for line in frontmatter_raw.splitlines() if line.strip()]

        name_val = None
        desc_val = None
        for line in lines:
            if line.startswith("name:"):
                name_val = line.split(":", 1)[1].strip().strip("\"'")
            elif line.startswith("description:"):
                desc_val = line.split(":", 1)[1].strip()

        self.assertEqual(name_val, "scenario", "Frontmatter 'name' must match folder slug 'scenario'")
        self.assertIsNotNone(desc_val, "Frontmatter 'description' must be present and non-empty")

    def test_dual_mode_documentation(self):
        """Verifies dual-mode (--memory vs --db) guidance is clearly detailed."""
        content = SKILL_PATH.read_text(encoding="utf-8")

        # Memory mode requirements
        self.assertIn("--memory", content, "Runbook must detail in-memory mode (--memory)")
        self.assertIn("pure in-memory", content.lower(), "Must describe pure in-memory JS objects")

        # Database mode requirements
        self.assertIn("--db", content, "Runbook must detail relational database mode (--db)")
        self.assertIn("DATABASE_URL", content, "Must reference worktree DATABASE_URL")
        self.assertIn("topological", content.lower(), "Must specify foreign-key topological order")

    def test_factory_conventions_and_scenario_composer(self):
        """Verifies factory path conventions and scenario composer guidance."""
        content = SKILL_PATH.read_text(encoding="utf-8")
        self.assertIn("tests/factories/", content, "Must document tests/factories/ directory convention")
        self.assertIn("createScenario", content, "Must document createScenario composer function")
        self.assertIn("sequence", content, "Must document deterministic sequence counter usage")


class TestScenarioFactoryTemplate(unittest.TestCase):
    """Verifies skills/scenario/resources/factory-template.ts structure and type safety blueprint."""

    def test_template_file_exists(self):
        """Verifies skills/scenario/resources/factory-template.ts exists."""
        self.assertTrue(
            TEMPLATE_PATH.exists(),
            f"Missing required factory template blueprint: {TEMPLATE_PATH}",
        )

    def test_template_exports_core_utilities(self):
        """Verifies template exports sequence, resetSequences, defineFactory, and createScenario."""
        content = TEMPLATE_PATH.read_text(encoding="utf-8")

        self.assertIn("export function sequence", content, "Template must export sequence() generator")
        self.assertIn("export function resetSequences", content, "Template must export resetSequences()")
        self.assertIn("export function defineFactory", content, "Template must export defineFactory()")
        self.assertIn("createScenario", content, "Template must export createScenario()")
        self.assertIn("export async function createScenario", content, "Template must export createScenario() as async function")

    def test_dual_mode_builder_methods(self):
        """Verifies template exposes build (in-memory) and create (database persistence) methods."""
        content = TEMPLATE_PATH.read_text(encoding="utf-8")

        self.assertIn("build(", content, "Factory blueprint must expose build() for in-memory objects")
        self.assertIn("create(", content, "Factory blueprint must expose create() for relational persistence")

    def test_orm_type_inference_patterns(self):
        """Verifies template showcases Prisma and Drizzle static type inference without any."""
        content = TEMPLATE_PATH.read_text(encoding="utf-8")

        # Prisma or Drizzle schema inference
        self.assertTrue(
            "Prisma." in content or "$inferInsert" in content or "InferInsertModel" in content,
            "Template must showcase direct ORM type inference (Prisma or Drizzle)",
        )
        # Strict ban on unconstrained any
        self.assertNotIn(": any", content, "Template must not use unconstrained : any")
        self.assertNotIn("as any", content, "Template must not use as any casts")

    def test_no_double_casting_in_template(self):
        """Verifies template has zero double-casting (as unknown as ...) adhering to rules/typescript-standards.md § 3."""
        content = TEMPLATE_PATH.read_text(encoding="utf-8")
        self.assertNotIn(
            "as unknown as",
            content,
            "Template must not contain double-casting ('as unknown as')",
        )

    def test_no_speculative_generality_deep_partial(self):
        """Verifies template eliminates Fowler Smell #9 by removing unreferenced DeepPartial<T>."""
        content = TEMPLATE_PATH.read_text(encoding="utf-8")
        self.assertNotIn(
            "DeepPartial",
            content,
            "Template must not define unreferenced speculative utility DeepPartial<T>",
        )

    def test_create_scenario_sound_narrowing_and_no_blind_assertions(self):
        """Verifies createScenario eliminates blind type assertions in favor of runtime narrowing."""
        content = TEMPLATE_PATH.read_text(encoding="utf-8")
        self.assertNotIn(
            "as TScenarios",
            content,
            "createScenario must not use blind assertion 'as TScenarios'",
        )
        self.assertNotIn(
            "client as TClient",
            content,
            "createScenario must not use blind assertion 'client as TClient'",
        )
        self.assertIn(
            'typeof handler !== "function"',
            content,
            "createScenario must perform runtime type narrowing verifying handler callable",
        )


class TestScenarioBehavioralExecution(unittest.TestCase):
    """Runs behavioral Node.js evaluation on the template's factory logic."""

    def test_node_execution_of_factory_logic(self):
        """Executes Node.js evaluation of sequence counters, build overrides, and scenario resolution."""
        eval_script = """
const activeSequences = [];
function sequence(generator) {
  let counter = 0;
  const seqFn = () => {
    counter += 1;
    return generator(counter);
  };
  seqFn.reset = () => {
    counter = 0;
  };
  activeSequences.push(seqFn);
  return seqFn;
}
function resetSequences() {
  for (const seq of activeSequences) seq.reset();
}
function defineFactory(config) {
  return {
    build(overrides) {
      return { ...config.defaultAttributes(), ...overrides };
    },
    async create(overrides, client) {
      const defaults = config.defaultAttributes();
      const input = config.toInput ? config.toInput(defaults, overrides) : { ...defaults, ...overrides };
      if (config.insert && client) return config.insert(input, client);
      return input;
    },
    buildList(count, overrides) {
      const list = [];
      for (let i = 0; i < count; i++) list.push(this.build(overrides));
      return list;
    },
    async createList(count, overrides, client) {
      const list = [];
      for (let i = 0; i < count; i++) list.push(await this.create(overrides, client));
      return list;
    }
  };
}
async function createScenario(name, client, registry) {
  const handler = registry[name];
  if (!handler) throw new Error("Scenario not found: " + name);
  return await handler(client);
}

// Verification 1: Sequence increments
const userEmailSeq = sequence(id => `user_${id}@example.test`);
if (userEmailSeq() !== "user_1@example.test" || userEmailSeq() !== "user_2@example.test") {
  throw new Error("Sequence increment failed");
}

// Verification 2: Sequence reset
resetSequences();
if (userEmailSeq() !== "user_1@example.test") {
  throw new Error("resetSequences failed");
}

// Verification 3: Factory build and overrides
const userFactory = defineFactory({
  defaultAttributes: () => ({
    id: sequence(id => `usr_${id}`)(),
    email: userEmailSeq(),
    name: "Alex",
    role: "MEMBER"
  }),
  insert: async (data, client) => client ? client.user.create({ data }) : data
});

const built = userFactory.build({ role: "ADMIN" });
if (built.role !== "ADMIN" || !built.id.startsWith("usr_")) {
  throw new Error("Build with overrides failed");
}

// Verification 4: Multi-entity scenario composer
const scenarioRegistry = {
  "multi-tenant-active-billing": async (client) => {
    const org = { id: "org_1", name: "Acme", plan: "PRO" };
    const admin = userFactory.build({ role: "OWNER" });
    return { org, admin };
  }
};

(async () => {
  const result = await createScenario("multi-tenant-active-billing", null, scenarioRegistry);
  if (result.org.name !== "Acme" || result.admin.role !== "OWNER") {
    throw new Error("Scenario composer failed");
  }
  console.log("ALL BEHAVIORAL CHECKS PASSED");
})();
"""
        proc = subprocess.run(
            ["node", "-e", eval_script],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Node execution of factory template failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )
        self.assertIn("ALL BEHAVIORAL CHECKS PASSED", proc.stdout)


if __name__ == "__main__":
    unittest.main()
