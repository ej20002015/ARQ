# ARQ consolidated roadmap

This roadmap is optimized for a small team and evolves the existing repository rather than replacing it. Phases describe architectural sequence and exit conditions; individual tasks and defects should be tracked in the issue tracker.

## Phase 0 — Repair current correctness defects

Stabilise the existing reference-data and market-data foundations before extending them. For market data, establish the minimum durable separation between authoritative source observations and rebuildable current-state distribution; the common event envelope, complete temporal model and historical correction workflows remain in later phases.

1. [x] Fix the ClickHouse `MktName`/`MarketName` mismatch.
2. [x] Configure authoritative Kafka consumers with `read_committed`.
3. [x] Make Redis market-state and offset updates atomic.
4. [x] Fix market tombstones.
5. [x] Reconcile snapshot updates per partition without offset regression.
6. [x] Separate authoritative market observations from current-state distribution so current-market selection is deterministic and restart-safe.
   - [x] Publish automated feed output to durable, non-compacted `ARQ.MktData.Observations.<Entity>` topics, keyed by market, entity type and entity ID, with an explicit finite retention window defining the downstream projector recovery SLA; permanent history belongs in the ClickHouse observation projection.
   - [x] Add `MktDataCurrentProcessor` to reconstruct per-key selection state from compacted `ARQ.MktData.Current.<Entity>` topics and transactionally publish current-state changes while committing consumed observation offsets.
   - [x] Select greater-effective-time observations, resolve equal-effective-time observations by later observation-stream order and retain logical inactive current records so older observations cannot resurrect deleted state.
   - [x] Enforce stable key-to-partition routing for each market object.
   - [x] Make `MktDataLiveProjector` consume only current-state topics, atomically project current records and current-topic watermarks into Redis, and fan out those current changes through NATS.
7. [x] Remove the `ARQCore`/`ARQMarket` dependency cycle.
8. [x] Fix code-generation invalidation so definition changes regenerate every affected artifact.
9. [x] Ensure as many parts of the codebase as possible (within reason) are covered by unit tests
10. [x] Use Google Benchmark to measure `Market::update` across representative market and update-batch sizes, validating whether full immutable-snapshot copying is acceptable for the initial FX workload.
11. [x] Provide a coherent live-update or invalidation path for reference-data read caches.

**Exit condition:** Known correctness defects in the existing reference and market pipelines are repaired and their deterministic logic is covered by unit tests.

## Phase 1 — Establish schema evolution and compatibility

Complete this before introducing durable trade schemas. The agreed design, including the programmer workflow, change catalogue and deployment procedures, is in [Schema evolution design](../design/schema-evolution.md).

### Implementation steps

1. [x] Breaking baseline: explicit entity and field ids, no refdata UUID in entity data, explicit presence, generator tests and stale-output CI check.
2. [x] Generator core refactor into a generic message model with refdata/mktdata profiles; record headers defined in TOML.
3. [x] Resolver, lock files, change classifier, compatibility report and CI gates.
4. [x] Field and entity statuses, legacy fields and `upcast()` hooks.
5. [x] Generated forward-only ClickHouse migrations with pre/post-deploy phases and the `arq-migrate` applier.
6. [x] Payload regression tests and `buf breaking`. The forward-compatibility test is deferred until rolling deploys are in use (type widening is now a two-release change instead); the hand-written converter completeness test was dropped.
7. [ ] Exercise the representative changes end to end and document the workflow.

### Compatibility rules

- Current code can read every persisted record still retained anywhere (Kafka, Redis, ClickHouse), however old. Ephemeral NATS messages only need compatibility with the previous release.
- Every entity, message and field has a permanent explicit id; the field id is its Protobuf field number. Ids, retired names and physical SQL column/table names are never reused.
- One canonical type per entity. Retired fields are reserved; legacy fields are readable only through a hand-written `upcast()` at the serialisation boundary.
- New fields are optional or declare a default. Type or meaning changes use a new field id; key, identity or structural changes use a new entity.
- Schema history lives in Git: TOML definitions, generated lock files, migrations and golden fixtures.
- Database migrations are generated, forward-only and idempotent, split into pre-deploy and post-deploy phases, and applied by a separate deployment job.
- Changes in the safe set (add, rename, deprecate, retire optional) support N-1 rolling deployment; other changes use a coordinated cutover.

### CI gates

CI rejects:

- Changed or reused ids, names or physical columns, and type changes on an existing id.
- New required fields without a default.
- Lock files or generated output that differ from the definitions.
- Missing or edited merged migrations, and unresolved migration stubs.
- Failure to read any golden fixture, or a safe-set change the previous release cannot read.
- Wire-breaking changes to hand-written protos (`buf breaking`).

**Exit condition:** A developer can add, rename, deprecate, retire and change the type or meaning of a field, and add or retire an entity, using the documented workflow. Current code replays all golden fixtures, and a populated ClickHouse database upgrades through the checked-in migrations.

## Phase 2 — Correct package boundaries and shared semantics

1. Keep stable platform foundations free of generated asset/customer types.
2. Introduce compile-time distribution composition for selected modules.
3. Define a common durable event envelope containing event ID, aggregate ID/version, schema version, correlation, causation, actor, source and relevant timestamps.
4. Standardise business-effective, source, recorded/ingestion and processing times.
5. Define immutable reference and market snapshot identity/revision.
6. Define correction, cancellation, replay and idempotency behaviour.
7. Define a common command-outcome contract that separates transport acknowledgement, durable business completion and ephemeral notification. Include command ID, idempotency key, durable/queryable status and recovery after a lost response.
8. Add consumer lag, projection watermark, DLQ count, command latency and snapshot age metrics.

**Exit condition:** Platform foundations can support long-lived trade facts without depending on one asset class or one schema version.

## Phase 3 — Build FX reference and market foundations

Add the minimum domain required for FX spot and forwards:

1. Currencies and currency conventions.
2. Currency pairs and quotation conventions.
3. London and relevant currency calendars.
4. Settlement conventions and spot-date calculation.
5. Users, desks, books and legal entities.
6. Counterparties and client accounts.
7. Market-data sources and provenance.
8. FX spot rates.
9. Forward points or discount curves, according to the selected initial pricing convention.
10. Versioned reference and market snapshots.
11. Manual correction workflow with effective and recorded times.
12. Original-as-known and latest-corrected historical queries.
13. Build a replay-idempotent ClickHouse market-observation audit/time-series projection that consumes within the configured Kafka observation-retention window and permanently retains event and source identity, Kafka source position and original durable payloads where required.
14. Define when Kafka null tombstones may replace logical inactive current records and be garbage-collected so lagging consumers, audit replay and projection rebuilds cannot miss market deactivations.
15. Durable official EOD market retention.
16. Migrate reference-data commands away from NATS-only outcomes. Command results must be durable, idempotent and queryable; Kafka command ingress may remain, while NATS is used only to notify clients that status or projected state has changed.
17. Establish nightly Kubernetes end-to-end regression coverage for the reference-data and market-data pipelines, reusing the production deployment configuration and covering duplicates, late and equal-effective-time observations, logical tombstones, aborted transactions, service restarts, consumer rebalances and repeatable projection replay.

All additions must exercise the schema-evolution process from Phase 1.

**Exit condition:** ARQ can construct a reproducible typed FX market for a supported valuation time, distinguish original from corrected historical knowledge and demonstrate that its deployed reference and market pipelines replay to a convergent state.

## Phase 4 — Implement the authoritative trade foundation

### Trade aggregate

Define a stable trade envelope and an FX spot economic payload including:

- Trade ID and optimistic version.
- Product type and schema version.
- Book, counterparty and trader.
- Trade, effective and settlement dates.
- Lifecycle state.
- Economic terms.
- Creation, submission, approval and modification provenance.
- External identifiers where applicable.

### Lifecycle

Implement:

1. Create and edit draft.
2. Submit for approval.
3. Reject or return to draft.
4. Approve with `approver != submitter`.
5. Amend with optimistic concurrency and explicit reapproval rules.
6. Cancel with effective time, actor and reason.
7. Mature according to calendar/lifecycle processing.
8. Query current and historical trade versions.
9. Durable command status and idempotency keys.
10. Complete audit and provenance.
11. Apply the shared command-outcome contract from the outset: no trade command may depend on receiving an ephemeral NATS reply to determine its authoritative result.

Orders remain a separate future aggregate.

**Exit condition:** ARQ is a reliable system of record for an FX spot trade, including concurrency, four-eyes approval, correction and replay.

## Phase 5 — Positions, valuation, P&L and basic risk

1. Derive positions from active trade and lifecycle events.
2. Partition positions by relevant legal entity, desk, book, counterparty, currency and settlement dimensions.
3. Make projections rebuildable and watermark-aware.
4. Implement typed local FX spot valuation.
5. Produce contractual cashflows.
6. Add spot delta and currency exposures.
7. Add realised and unrealised P&L.
8. Record trade/position, reference snapshot, market snapshot, model/configuration and calculation-run versions.
9. Define a small extensible risk-measure API only after implementing concrete measures.
10. Reconcile trades, positions, cashflows and P&L.

**Exit condition:** An approved FX spot trade flows deterministically into positions, P&L and basic risk and can be reproduced later.

## Phase 6 — Deliver the first coherent web workflow

Using the C# gateway/bindings and React application, implement:

1. Trade capture ticket and draft management.
2. Pending-approval queue and four-eyes approval/rejection.
3. Trade blotter with lifecycle history.
4. Position, P&L and basic risk views.
5. Authorized reference and market correction screens.
6. HTTP command APIs with durable command status.
7. Redis-backed query projections.
8. NATS-triggered WebSocket or SignalR updates.
9. Authentication and desk/book entitlements.
10. Protected operational/admin endpoints.

Gateways query read projections and authoritative services; they do not independently reconstruct authoritative state from Kafka.

**Exit condition:** A dealer and approver can complete the full FX spot workflow through the web client.

## Phase 7 — EOD and historical reruns

1. Configure the London cut time and business calendar.
2. Seal official trade/position, reference and market cuts.
3. Run the same financial libraries through batch orchestration.
4. Persist EOD positions, market data, valuations, P&L and risk.
5. Support corrected reruns using the same business as-of time and a new snapshot revision.
6. Retain original and corrected runs.
7. Compare runs and explain which corrected inputs changed.
8. Add replay, reconciliation and operational recovery procedures.

**Exit condition:** Any official EOD result can be reproduced, and corrected reruns remain distinguishable from their originals.

## Phase 8 — Extend to FX forwards

1. Add forward economics and lifecycle rules.
2. Add broken-date settlement support.
3. Add curves/forward points and model versioning.
4. Implement forward PV, cashflows, carry, theta and currency risk.
5. Extend positions, P&L explain and web capture.
6. Confirm that the product is added through module composition and schema evolution without asset-specific changes to stable platform foundations.

This phase is an architectural test: if forwards require special cases throughout core services, the boundaries need correction.

## Deliberately deferred

Until the FX vertical slice is coherent:

- Runtime installation of financial plugins.
- A universal dynamically typed market.
- Additional asset classes.
- Order and execution management.
- Complex multi-source market consolidation.
- Strategy runtime and backtesting.
- Distributed scenario grids.
- Excel integration.
- Production Python packaging.
- Additional messaging technologies.
- Highly generalized risk interfaces without concrete measures.

## Critical path

```text
correctness repairs
    -> schema evolution
    -> temporal and event semantics
    -> package/module composition
    -> FX reference and market foundation
    -> trade lifecycle
    -> positions and valuation
    -> web workflow
    -> EOD
    -> FX forwards
```

From Phase 1 onward, every new financial field, event and table should use the same schema-evolution process. The FX vertical slice should continuously test the platform architecture rather than bypassing it.
