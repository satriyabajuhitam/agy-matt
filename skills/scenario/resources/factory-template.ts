/**
 * skills/scenario/resources/factory-template.ts
 * Dual-Mode Type-Safe Scenario Fixture Blueprint (Antigravity Edition)
 *
 * Implements Matt Pocock Total TypeScript standards:
 * - Zero `any`: pure generics, type narrowing, and strict ORM type inference.
 * - Dual-Mode: Mode `--memory` (pure in-memory JS objects) & Mode `--db` (relational DB persistence).
 * - Deterministic sequence counters with global reset capability for test isolation.
 * - Topological multi-entity scenario graph composition.
 */

// ============================================================================
// 1. Deterministic Sequence Generator & Counter Registry
// ============================================================================

const activeSequences: Array<{ reset: () => void }> = [];

/**
 * Creates a deterministic sequence generator that yields unique, incrementing values.
 * Counters start at 1 and advance sequentially (1, 2, 3...).
 *
 * @example
 * const userEmailSeq = sequence(id => `user_${id}@example.test`);
 * const e1 = userEmailSeq(); // 'user_1@example.test'
 * const e2 = userEmailSeq(); // 'user_2@example.test'
 */
export function sequence<T>(generator: (id: number) => T): () => T {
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

/**
 * Resets all registered sequence counters back to 0.
 * Call this in `beforeEach` or `afterEach` test lifecycle hooks to guarantee test isolation.
 */
export function resetSequences(): void {
  for (const seq of activeSequences) {
    seq.reset();
  }
}

// ============================================================================
// 2. Factory Definition Contract
// ============================================================================

export interface FactoryConfig<
  TModel extends Record<string, unknown>,
  TInput extends Record<string, unknown> = Partial<TModel>,
  TClient = unknown
> {
  /**
   * Generates default attributes for the in-memory model.
   * Can invoke sequence generators for unique fields (id, email, slugs).
   */
  defaultAttributes: () => TModel;

  /**
   * Transforms in-memory attributes or inputs into the database insertion payload.
   * If omitted, falls back to direct payload forwarding.
   */
  toInput?: (attributes: TModel, overrides?: Partial<TInput>) => TInput;

  /**
   * Persists the record to the relational database using the provided ORM client.
   * Injects records into the active worktree database (`DATABASE_URL`).
   */
  insert?: (data: TInput, client: TClient) => Promise<TModel>;
}

export interface Factory<
  TModel extends Record<string, unknown>,
  TInput extends Record<string, unknown> = Partial<TModel>,
  TClient = unknown
> {
  /**
   * Mode `--memory`: Generates a pure in-memory JavaScript object.
   * Fast, zero-dependency, and ideal for TDD unit tests, UI prototype variants, and mocks.
   */
  build(overrides?: Partial<TModel>): TModel;

  /**
   * Mode `--db`: Persists the entity into the relational database.
   * Connects to the isolated worktree database (`DATABASE_URL`) via the ORM client.
   */
  create(overrides?: Partial<TInput>, client?: TClient): Promise<TModel>;

  /**
   * Builds an array of in-memory models.
   */
  buildList(count: number, overrides?: Partial<TModel>): TModel[];

  /**
   * Persists an array of models into the relational database.
   */
  createList(count: number, overrides?: Partial<TInput>, client?: TClient): Promise<TModel[]>;
}

/**
 * Type guard verifying that a value is a valid non-null object record.
 */
function isRecordObject<T extends Record<string, unknown>>(value: unknown): value is T {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Type-safe default input mapping that merges default model attributes with caller overrides.
 * Used when a custom `toInput` transformation is not specified in the factory configuration.
 */
function defaultMapToInput<
  TModel extends Record<string, unknown>,
  TInput extends Record<string, unknown>
>(defaults: TModel, overrides?: Partial<TInput>): TInput {
  const merged: unknown = Object.assign({}, defaults, overrides);
  if (!isRecordObject<TInput>(merged)) {
    throw new TypeError("Failed to map factory attributes: merged input must be a non-null object");
  }
  return merged;
}

/**
 * Defines a dual-mode type-safe factory for a given domain entity.
 */
export function defineFactory<
  TModel extends Record<string, unknown>,
  TInput extends Record<string, unknown> = Partial<TModel>,
  TClient = unknown
>(config: FactoryConfig<TModel, TInput, TClient>): Factory<TModel, TInput, TClient> {
  return {
    build(overrides?: Partial<TModel>): TModel {
      const defaults = config.defaultAttributes();
      return {
        ...defaults,
        ...overrides,
      };
    },

    async create(overrides?: Partial<TInput>, client?: TClient): Promise<TModel> {
      const defaults = config.defaultAttributes();

      if (config.insert && client) {
        const input = config.toInput
          ? config.toInput(defaults, overrides)
          : defaultMapToInput(defaults, overrides);
        return config.insert(input, client);
      }

      // Mode `--memory` fallback: when no relational insert handler or client is supplied,
      // return the in-memory domain model with merged attributes.
      return {
        ...defaults,
        ...overrides,
      } as TModel;
    },

    buildList(count: number, overrides?: Partial<TModel>): TModel[] {
      const list: TModel[] = [];
      for (let i = 0; i < count; i++) {
        list.push(this.build(overrides));
      }
      return list;
    },

    async createList(count: number, overrides?: Partial<TInput>, client?: TClient): Promise<TModel[]> {
      const list: TModel[] = [];
      for (let i = 0; i < count; i++) {
        list.push(await this.create(overrides, client));
      }
      return list;
    },
  };
}

// ============================================================================
// 3. Example Reference Blueprint (Prisma & Drizzle Schema Inference)
// ============================================================================

/**
 * Types inferred directly from ORM schemas.
 * In a real application, replace these sample interfaces with:
 *
 * For Prisma:
 *   import type { Prisma, User, Organization, Subscription } from '@prisma/client';
 *   type UserInput = Prisma.UserCreateInput;
 *   type UserRecord = User;
 *
 * For Drizzle:
 *   import type { InferInsertModel, InferSelectModel } from 'drizzle-orm';
 *   import { users, organizations, subscriptions } from '@/db/schema';
 *   type UserInput = InferInsertModel<typeof users>;
 *   type UserRecord = InferSelectModel<typeof users>;
 */

export interface OrganizationModel {
  id: string;
  name: string;
  slug: string;
  plan: "FREE" | "PRO" | "ENTERPRISE";
  createdAt: Date;
}

export interface UserModel {
  id: string;
  organizationId: string;
  email: string;
  name: string;
  role: "OWNER" | "ADMIN" | "MEMBER";
  isActive: boolean;
  createdAt: Date;
}

export interface SubscriptionModel {
  id: string;
  organizationId: string;
  status: "ACTIVE" | "PAST_DUE" | "CANCELED";
  seats: number;
  currentPeriodEnd: Date;
}

// Mock ORM Client Interface for Blueprint Reference
export interface MockDatabaseClient {
  organization: {
    create: (args: { data: Partial<OrganizationModel> }) => Promise<OrganizationModel>;
  };
  user: {
    create: (args: { data: Partial<UserModel> }) => Promise<UserModel>;
  };
  subscription: {
    create: (args: { data: Partial<SubscriptionModel> }) => Promise<SubscriptionModel>;
  };
}

// Reference Sequences
export const orgSlugSeq = sequence(id => `acme-org-${id}`);
export const userEmailSeq = sequence(id => `developer_${id}@test.local`);
export const recordIdSeq = sequence(id => `rec_${id}`);

// Reference Factories
export const organizationFactory = defineFactory<OrganizationModel, Partial<OrganizationModel>, MockDatabaseClient>({
  defaultAttributes: () => ({
    id: recordIdSeq(),
    name: "Acme Corporation",
    slug: orgSlugSeq(),
    plan: "PRO",
    createdAt: new Date(),
  }),
  insert: async (data, client) => client.organization.create({ data }),
});

export const userFactory = defineFactory<UserModel, Partial<UserModel>, MockDatabaseClient>({
  defaultAttributes: () => ({
    id: recordIdSeq(),
    organizationId: "org_default",
    email: userEmailSeq(),
    name: "Alex Mercer",
    role: "MEMBER",
    isActive: true,
    createdAt: new Date(),
  }),
  insert: async (data, client) => client.user.create({ data }),
});

export const subscriptionFactory = defineFactory<SubscriptionModel, Partial<SubscriptionModel>, MockDatabaseClient>({
  defaultAttributes: () => ({
    id: recordIdSeq(),
    organizationId: "org_default",
    status: "ACTIVE",
    seats: 5,
    currentPeriodEnd: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000),
  }),
  insert: async (data, client) => client.subscription.create({ data }),
});

// Default Multi-Entity Scenarios (Topological Foreign-Key Ordering)
export const defaultScenarios = {
  /**
   * Topological Insertion Order:
   * 1. Organization (Root parent)
   * 2. User (Belongs to Organization via organizationId)
   * 3. Subscription (Belongs to Organization via organizationId)
   */
  "multi-tenant-active-billing": async (client?: MockDatabaseClient) => {
    const organization = client
      ? await organizationFactory.create({ plan: "PRO", name: "MultiTenant Corp" }, client)
      : organizationFactory.build({ plan: "PRO", name: "MultiTenant Corp" });

    const admin = client
      ? await userFactory.create({ organizationId: organization.id, role: "OWNER" }, client)
      : userFactory.build({ organizationId: organization.id, role: "OWNER" });

    const subscription = client
      ? await subscriptionFactory.create({ organizationId: organization.id, status: "ACTIVE" }, client)
      : subscriptionFactory.build({ organizationId: organization.id, status: "ACTIVE" });

    return { organization, admin, subscription };
  },

  "enterprise-org-with-members": async (client?: MockDatabaseClient) => {
    const organization = client
      ? await organizationFactory.create({ plan: "ENTERPRISE", name: "Enterprise Giant" }, client)
      : organizationFactory.build({ plan: "ENTERPRISE", name: "Enterprise Giant" });

    const owner = client
      ? await userFactory.create({ organizationId: organization.id, role: "OWNER" }, client)
      : userFactory.build({ organizationId: organization.id, role: "OWNER" });

    const members = client
      ? await userFactory.createList(3, { organizationId: organization.id, role: "MEMBER" }, client)
      : userFactory.buildList(3, { organizationId: organization.id, role: "MEMBER" });

    return { organization, owner, members };
  },
};

// ============================================================================
// 4. Multi-Entity Scenario Registry & Composer Function
// ============================================================================

export type ScenarioHandler<TResult, TClient> = (client?: TClient) => Promise<TResult>;
export type ScenarioRegistry<TClient> = Record<string, ScenarioHandler<unknown, TClient>>;

/**
 * Composes multi-entity fixture graphs in strict foreign-key topological order.
 * Enables one-line test setup for complex relational states (e.g. multi-tenant active billing).
 *
 * @example
 * const { organization, admin, subscription } = await createScenario(
 *   'multi-tenant-active-billing',
 *   prismaClient
 * );
 */
export async function createScenario<
  TScenarios extends Record<string, ScenarioHandler<unknown, TClient>>,
  K extends keyof TScenarios,
  TClient = unknown
>(
  name: K,
  client: TClient | undefined,
  customScenarios: TScenarios
): Promise<Awaited<ReturnType<TScenarios[K]>>>;

export async function createScenario<K extends keyof typeof defaultScenarios>(
  name: K,
  client?: MockDatabaseClient
): Promise<Awaited<ReturnType<(typeof defaultScenarios)[K]>>>;

export async function createScenario(
  name: string,
  client?: unknown,
  customScenarios?: Record<string, ScenarioHandler<unknown, unknown>>
): Promise<unknown> {
  const registry = customScenarios ?? defaultScenarios;
  if (!Object.prototype.hasOwnProperty.call(registry, name)) {
    throw new Error(
      `Scenario '${name}' is not registered. Available: ${Object.keys(registry).join(", ")}`
    );
  }
  const handler = registry[name as keyof typeof registry];
  if (typeof handler !== "function") {
    throw new Error(`Scenario '${name}' is not a valid callable scenario handler.`);
  }
  return await handler(client);
}
