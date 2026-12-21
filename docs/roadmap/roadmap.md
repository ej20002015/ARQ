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

## Phase 2 — Unify the platform record and time model

Establish the shared model that every data pillar (reference, market, trade and risk) follows before introducing trades. Durable facts live on the Kafka log with a common header and two times; authoritative inputs are commands with durable outcomes; processors decide and projectors build rebuildable views. Pillar-specific needs stay in each pillar's own header.

1. Add a generated common record header beneath the reference- and market-data headers, carrying: record kind (command, command outcome, entity version, observation, event), entity id, schema id, key, effective time, recorded time and actor. The schema id is the entity id plus its lock-file revision (and the wrappers revision), exposed as constants on generated types.
2. Take recorded time from the Kafka broker: configure `message.timestamp.type=LogAppendTime` on ARQ topics, never set recorded time when writing, fill it from record metadata when deserialising, and persist it in projections (ClickHouse, Redis, NATS fan-out). This replaces the service-stamped `lastUpdatedTs`.
3. Give every fact an effective time. It is user-settable and defaults to now; market data's `asofTs` becomes its effective time, and reference-data commands accept an optional effective time.
4. Select current reference data by effective time with a `RefDataCurrentProcessor` and compacted current topics, following the market-data rule: latest effective time, then latest recorded time. Reference-data ClickHouse reads and the live cache use the same rule, and history queries take an effective time and an optional known-as-of recorded time. Future-dated facts remain deferred for both pillars.
5. Make command outcomes durable. Commands carry a command ID and idempotency key; the executor records an accepted or rejected outcome (with reason) in the same transaction as the resulting facts; outcomes are queryable by command ID; NATS only notifies that an outcome or projected state has changed. Apply this to reference-data commands now; trades use it from the outset.
6. Add a schema baseline reset for pre-production breaking changes, building on the generator's `--no-base` option: regenerate lock files, migrations and payload fixtures from the current definitions as if starting again.
7. Document the platform model in `ARCHITECTURE.md`: the data pillars, layered record headers, effective and recorded time, commands versus observations, processors (deciders and selectors) and projectors, projections storing source offsets atomically with their state and notifying only after applying, idempotent application of updates, and named markets with sealed EOD markets.

Until ARQ has a production deployment, changes may reset the schema baseline instead of following the evolution workflow. The header changes in this phase are expected to.

To consider when building against the common header (not yet decided):

- Headers serve the platform and entity data serves the domain: calculation and domain APIs return entity data (for example `const FXRate&`), with full records available through record-level accessors such as `getRecord` for audit, debugging and tooling. `MarketSnapshot::get` currently returns the whole record.
- Calculation lineage is recorded once per snapshot (its effective as-of and source position), not per value.
- Recorded time is filled when deserialising, so only readers that ask for records pay for it.
- The in-memory cost of extra header fields, especially strings such as the key and actor, should be measured with the `Market::update` benchmark before slimming the in-memory form.

**Exit condition:** Reference- and market-data facts carry the common header with broker-recorded and effective times, current reference data is selected by effective time, reference-data command outcomes are durable and queryable, and the platform model is documented.

## Phase 3 — Implement the authoritative trade foundation

Build trade capture and lifecycle before market and pricing foundations, adding only the reference data that trades need.

### Reference data for trades

1. Currencies and currency pairs, with quotation conventions.
2. Users, desks, books and legal entities.
3. Counterparties and client accounts.

Settlement dates are entered explicitly until calendars and spot-date calculation arrive in Phase 4.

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
11. Apply the durable command-outcome model from Phase 2 from the outset: no trade command may depend on receiving an ephemeral NATS reply to determine its authoritative result.

Orders remain a separate future aggregate.

All additions use the schema-evolution process from Phase 1, or a baseline reset while ARQ is pre-production.

**Exit condition:** ARQ is a reliable system of record for an FX spot trade, including concurrency, four-eyes approval, correction and replay.

## Phase 4 — Build FX reference and market foundations

Add the remaining reference and market domain required to value FX spot and forwards:

1. London and relevant currency calendars.
2. Settlement conventions and spot-date calculation.
3. Market-data sources and provenance.
4. FX spot rates.
5. Forward points or discount curves, according to the selected initial pricing convention.
6. Versioned reference and market snapshots.
7. Manual correction workflow with effective and recorded times.
8. Original-as-known and latest-corrected historical queries.
9. Build a replay-idempotent ClickHouse market-observation audit/time-series projection that consumes within the configured Kafka observation-retention window and permanently retains event and source identity, Kafka source position and original durable payloads where required.
10. Define when Kafka null tombstones may replace logical inactive current records and be garbage-collected so lagging consumers, audit replay and projection rebuilds cannot miss market deactivations.
11. Durable official EOD market retention.
12. Establish nightly Kubernetes end-to-end regression coverage for the reference-data and market-data pipelines, reusing the production deployment configuration and covering duplicates, late and equal-effective-time observations, logical tombstones, aborted transactions, service restarts, consumer rebalances and repeatable projection replay.

All additions use the schema-evolution process from Phase 1, or a baseline reset while ARQ is pre-production.

**Exit condition:** ARQ can construct a reproducible typed FX market for a supported valuation time, distinguish original from corrected historical knowledge and demonstrate that its deployed reference and market pipelines replay to a convergent state.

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
- Compile-time distribution composition machinery; ARQ is delivered as source, so composition is a choice of CMake targets until a customer distribution needs more.
- A shared stream-processing framework for processors and projectors. They follow Kafka Streams concepts (streams, tables, state stores, exactly-once processing); extract common code once a third authoritative processor exists.
- Platform-wide view positions and staleness tooling: per-projection offset and time lag metrics, a "wait until caught up to end offsets" helper, and snapshot-plus-follow loading for ClickHouse-backed views. Revisit when building EOD and official runs, an integration-test harness, or new load-then-subscribe clients such as the reference-data cache and web blotter.

## Critical path

```text
correctness repairs
    -> schema evolution
    -> unified record and time model
    -> trade lifecycle (with the reference data it needs)
    -> FX reference and market foundation
    -> positions and valuation
    -> web workflow
    -> EOD
    -> FX forwards
```

Once ARQ has a production deployment, every new financial field, event and table must use the schema-evolution process; until then a baseline reset is allowed. The FX vertical slice should continuously test the platform architecture rather than bypassing it.
