# ARQ schema evolution design

Status: **agreed design for Phase 1**, 7 December 2026. Implementation progress is tracked in §11; steps 1 to 3 are implemented so far.

---

## 1. Goals and guarantees

1. **Programmers edit TOML.** Definitions in `codegen/definitions/` stay the only hand-edited source of schema. Everything else is generated or is a small, named, hand-written function.
2. **One canonical type per entity/message.** Current code works with one C++ (and C#) type. Historical shapes are visible only to hand-written upcasters, and only where a human decision was needed.
3. **Read-anything-retained.** Current code can read **every persisted record that is still retained anywhere**, however old and however many releases ago it was written: Kafka topics of every kind (observations, current/compacted, refdata updates, commands), Redis and ClickHouse. Retention decides how much history exists. It is never shortened or lengthened by the schema design. The guarantee starts at the Phase 1 baseline (§11 step 1). Earlier dev data is discarded.
4. **N‑1 rolling compatibility for the safe set.** For the changes in §6 marked *safe*, release N and release N‑1 can run side by side in either direction, so a normal rolling deploy works. Other changes use a coordinated cutover (§8).
5. **Ephemeral messages** (NATS-only: `MarketUpdateBatch`, `RefDataCommandResponse`) only need N‑1 ↔ N compatibility.
6. **Git is the registry.** Schema history lives in checked-in TOML, lock files, migrations and regression payloads. There is no central schema service. Concurrent development is handled by git conflicts plus CI checks.
7. **Same workflow for every kind.** Refdata entities, mktdata entities and their record headers follow identical rules, because the rules live in a shared generator core.

Non-goals for Phase 1: a second SQL backend, dual-write tooling for rolling semantic changes, gateway JSON/HTTP API versioning, and new-lineage tooling (designed here, built when first needed).

---

## 2. Concepts

| Term | Meaning |
|---|---|
| **Message** | A named structure with permanently numbered fields. It is the generator's core model. Everything below is a message plus extras. |
| **Profile** | The extras a kind of message gets. `refdata`: record header, `XRecord` wrapper, commands, ClickHouse table, Kafka command/update topics, caches, C# repository. `mktdata`: record header, `XRecord`/`XRecordMessage`, `RecordCollection` slot, observation/current topics, ClickHouse table, Redis keys. A `common` profile for plain value types arrives with the first one that needs generated C++ (§9). |
| **Durability** | `persisted` (default; full read-anything-retained guarantee, payload regression tests) or `ephemeral` (N‑1 only). Entities are always `persisted`. |
| **Field id** | The field's permanent Protobuf field number, unique within its message, never reused. It is the field's identity for codegen, migrations and compatibility checks. There is no separate identifier. |
| **Message id** | Permanent integer per message within its kind. Used as the `RecordCollection` tag for mktdata and as the lock key. Never reused. |
| **Physical names** | SQL table and column names, Kafka topic names, Redis key prefixes and `type_string`. Set when first created, then pinned in the lock so that domain renames never move data. |
| **Lock** | Generated, checked-in, fully resolved description of one message (`*.lock.toml`). **Templates render from locks only.** |
| **Revision** | Integer per message, bumped once per PR that changes the message's schema-relevant content. Used for naming migrations and regression payloads and in reports. Readers never dispatch on it. |
| **Status** | Lifecycle of a field or message: `active`, `deprecated`, `legacy`, `retired` (§3.3). |

---

## 3. The DSL

### 3.1 Files

```
codegen/definitions/
  types.toml               # type aliases (unchanged, plus 'decimal' etc. as added)
  refdata_entities.toml    # [record_header] + [[entities]] with the refdata profile
  mktdata_entities.toml    # [record_header] + [[entities]] with the mktdata profile
```

### 3.2 Entities and record headers

```toml
[[entities]]
id = 2                       # permanent; never reused
name = "EQPrice"
name_plural = "EQPrices"
type_string = "EQP"
comment = "Pricing information for an equity."
members = [
  { id = 1, name = "last",   type = "double" },
  { id = 2, name = "bid",    type = "double" },
  { id = 3, name = "ask",    type = "double" },
  { id = 4, name = "open",   type = "double" },
  { id = 5, name = "close",  type = "double" },
  { id = 6, name = "volume", type = "int64" },
  { id = 7, name = "vwap",   type = "double", optional = true },
]

[record_header]             # one per profile file; rendered as MD::RecordHeader
members = [
  { id = 1, name = "id",            type = "string" },
  { id = 2, name = "asofTs",        type = "datetime" },
  { id = 3, name = "isActive",      type = "bool" },
  { id = 4, name = "lastUpdatedTs", type = "datetime" },
  { id = 5, name = "lastUpdatedBy", type = "string" },
]
```

Member attributes:

| Attribute | Required | Meaning |
|---|---|---|
| `id` | yes | Permanent field number, 1–536,870,911, not 19000–19999, unique in the message and never reused (including by retired fields). |
| `name`, `type`, `comment`, `index_type`, `ui_read_only`, `format` | as today | Unchanged meaning. |
| `optional = true` | no | Domain value is `std::optional`. Absent on read → `nullopt`. |
| `default = <value>` | no | For a non-optional field: value used when a reader finds it absent (older writer). Lets you add a non-optional field safely. |
| `status` | no (default `active`) | `deprecated`, `legacy` or `retired` (§3.3). |
| `note` | no | Free text, for example why a field was retired. Shown in the report. |

Entities accept `status` too (§3.3).

**Rules the resolver enforces:**
- A field that exists in the base lock (§4) **can't disappear** from the TOML. To remove it, set `status = "retired"` (or `legacy`). Retired history therefore stays inline and visible.
- Refdata entities don't carry `uuid` in their data (it lives in the record header). Field ids start at 1 for every kind.

### 3.3 Statuses

| Status | In canonical C++/C# type? | Written? | Read from old data? | Proto | SQL |
|---|---|---|---|---|---|
| `active` | yes | yes | yes | normal field | column |
| `deprecated` | yes, with `[[deprecated]]` / `[Obsolete]` | yes | yes | `[deprecated = true]` | column |
| `legacy` | **no**, only in a generated `Legacy::<Name>LegacyFieldsR<revision>` struct passed to `upcast()` | no | yes, via `upcast()` | normal field (decode only) | column kept as `Nullable`, read by the upcaster |
| `retired` | no | no | **no** (value ignored) | `reserved <id>; reserved "<name>";` | **column dropped automatically** (post-deploy, §7) |

How to choose:
- `deprecated` is a warning period. Use it to give callers time, and it is **required before retiring a non-optional field in a rolling deploy** (§6).
- `legacy` means "this data still matters for history, so read it and convert it into the current model".
- `retired` means "throw this data away". The physical column, the proto field and the C++ member all go.

The same statuses apply to whole entities/messages:
- `deprecated`: the type is marked deprecated: `option deprecated` in proto and `[Obsolete]` in C#. In C++ it only gets a doc comment, because the generic `Traits<T>`/dispatch code instantiates every entity and would warn on every build.
- `retired`: the type is removed, its message id is reserved, and its table and topics are dropped post-deploy.
- `legacy`: the type is decode-only, and a hand-written converter maps it to a successor (§6.4). Rejected until new-lineage tooling exists. Record header fields can't be `legacy` either.

---

## 4. The generation pipeline

```
TOML ──► resolver ──► locks (codegen/schema/locks/**.lock.toml) ──► templates ──► generated code, protos, SQL, manifests
            ▲                         │
            │                         ├─► migrations (infra/clickhouse/migrations/**)
     base locks from                  ├─► compatibility report (codegen/schema_report.md + console)
     merge-base with master           └─► payload regression registry
```

### 4.1 Locks

One lock per message: `codegen/schema/locks/<kind>/<Name>.lock.toml`. A lock contains the fully resolved definition:
- message id, revision, status;
- physical names (table, topics, Redis prefix, `type_string`);
- for every field ever used: id, name, status, resolved proto type, C++ type, SQL type, presence, default, physical column, comment, index type and UI format.

The record header and the wrappers generated by profiles (`XRecord`, `XRecordMessage`, `UpsertX`/`DeactivateX`) are also locked, in `codegen/schema/locks/<kind>/_wrappers.lock.toml`. Wrapper fields are declared in the profile classes in `codegen/script/gen.py`, with an `{Entity}` placeholder, and locked once per kind rather than once per entity. `RecordCollection` has no lock of its own: its tags are the entity ids, which the entity locks already pin. Record header columns are still written literally by the SQL templates until the step 5 migration renderer takes them over.

### 4.2 What `bld.sh cg` does

1. Resolves the TOML (type aliases, defaults, and physical names carried over from the base lock).
2. Reads the **base locks** from `git merge-base HEAD origin/master` (`--base-ref` picks another ref; `--no-base` treats every message as new). CI checks out full history so the merge-base exists.
3. Diffs resolved vs base by id and classifies each change (§6).
4. Writes locks. The revision is base revision + 1 if anything schema-relevant changed, otherwise unchanged (cosmetic edits such as comments update the lock without a bump). Iterating on a branch never inflates revisions.
5. Writes or overwrites this branch's migration files for each changed message (§7).
6. Renders all templates **from the locks**.
7. Prints the compatibility report and writes it to `codegen/schema_report.md`.
8. Fails on rejected changes and on `ARQ-TODO` markers left in migration stubs.

There is no separate "accept" step. The deliberate review is the PR diff of TOML, locks, migrations, generated code and the report.

**Automatic pinning, made visible.** When you rename a field or entity, the resolver keeps the physical column, table, topic, Redis prefix and `type_string` from the base lock. You don't write anything extra, and the lock diff shows the pinning.

### 4.3 Concurrency

- Changes to **different** messages touch different lock and migration files, so they merge independently.
- Two PRs changing the **same** message both write `rN+1` into the same lock and create the same migration file name. Git reports a conflict, the second author rebases and re-runs `bld.sh cg`, and their change becomes `rN+2`.
- CI re-runs the classification of the PR head against `master`'s locks, so a hand-edited lock can't hide a reused id or an unsafe change.

---

## 5. Reading, writing and upcasting

### 5.1 Explicit presence

Every generated proto scalar uses proto3 `optional` (explicit presence, so `has_x()` exists). This is wire-compatible with today's fields. It lets readers tell "an older writer never sent this field" from "the value was 0", which the rules below depend on. Converters enforce domain rules: if a non-optional field is absent, use its `default`; if there is no default, it's a decode error.

### 5.2 Reading

The generated `fromProto()` for a message:
1. fills active and deprecated fields, applying defaults or raising errors as above;
2. if the message has legacy fields, fills `Legacy::<Name>LegacyFieldsR<revision>` and calls `upcast( current, std::move( legacy ) )`.

The generated ClickHouse readers do the same from columns: they select active and legacy columns and call **the same `upcast()`**. One hand-written function covers both storage paths. Legacy columns are `Nullable`, because rows written after a field became legacy leave them NULL, and they are read with `argMax(tuple(col), …).1` so that a newer NULL isn't skipped in favour of an older value.

```cpp
// generated: ARQLib/ARQMarket/inc/mktdata_upcasters.h
namespace ARQ::MD::Legacy { struct EQPriceLegacyFieldsR4 { std::optional<int64_t> volume; }; }
namespace ARQ::MD::Upcasters { ARQMarket_API void upcast( EQPrice& current, Legacy::EQPriceLegacyFieldsR4 legacy ); }   // you implement this
```

- Hand-written upcasters live alongside the other source files of the library that owns the kind: `ARQLib/ARQCore/src/<kind>_upcasters.cpp` (e.g. `refdata_upcasters.cpp`) or `ARQLib/ARQMarket/src/<kind>_upcasters.cpp` (e.g. `mktdata_upcasters.cpp`), with tests in that library's `test/` folder.
- `current` arrives with every active and deprecated field already decoded, and the upcaster fills in what the legacy fields imply. The legacy struct is taken by value so its strings can be moved from.
- A missing implementation is a **link error**, so you can't forget one. The struct is named after the entity's revision, so **any** change to the entity renames it and the old upcaster stops compiling until someone revisits it.
- An upcaster that throws rejects that record as a decode error.
- Upcasters must be deterministic, use only the record being read, and never invent values that can't be derived. Use `nullopt` or a typed "unknown" instead.

Unknown fields (written by a newer release) are ignored. Retired fields in old payloads are ignored.

### 5.3 Writing

Writers write only the canonical form: active and deprecated fields. They never write legacy or retired fields. Kafka producers also add the header `arq-schema: <Name>@r<revision>`. It is diagnostic only, and no reader uses it.

---

## 6. Change catalogue

Every change the resolver detects falls into one of four classes:
- **safe**: rolling deploy, N‑1 compatible both ways;
- **safe (2 releases)**: safe if split across two releases as described;
- **cutover**: needs the coordinated procedure in §8.2;
- **rejected**: the build fails with a message saying what to do instead.

### 6.1 Fields

| Change | Class | What the programmer does | Generated | Deploy notes in report |
|---|---|---|---|---|
| Add optional field | safe | Add `{ id = next, …, optional = true }` | Proto field, `ADD COLUMN … Nullable(T)` (pre) | "Rolling deploy. Migration runs pre-deploy." |
| Add non-optional field with `default` | safe | Add with `default = …` | Proto field, `ADD COLUMN … DEFAULT …` (pre) | Same as above |
| Add non-optional field without `default` | rejected | — | — | "Add `optional = true` or a `default`." |
| Rename field | safe | Change `name`, then fix call sites (compiler finds them) | Same id, pinned column. Proto/C++/C# names change. No migration. | "No data change. HTTP/JSON consumers of this name are affected." |
| Change comment / index / UI format | safe (cosmetic) | Edit | Lock updated, no revision bump. Index changes regenerate caches. | — |
| Deprecate | safe | `status = "deprecated"` | `[[deprecated]]`/`[Obsolete]`, proto `deprecated` | "Callers get warnings." |
| Retire optional field | safe | `status = "retired"` | Proto `reserved`, member removed, `DROP COLUMN IF EXISTS` (**post**) | "Destructive: column dropped after rollout. Old values are no longer readable. Use `legacy` if you need them." |
| Retire non-optional field | safe (2 releases) | Release 1: `deprecated` plus `optional = true` or a `default`. Release 2: `retired`. | As above, in release 2 | Release 1 lets N‑1 readers cope when release 2 stops writing it. The tool rejects going straight from active non-optional to retired. |
| Widen type, same wire type (e.g. `uint8`→`uint32`) | safe (2 releases) | Release 1: change `type`; readers accept the wider range but writers stay within the old one. Release 2: write the full range. | `MODIFY COLUMN` in release 1 (pre; ClickHouse rewrites parts, flagged for large tables) | N‑1 readers narrow the wire value and would silently truncate a value outside the old range. |
| Change type, different wire type (e.g. `double`→`decimal`) | cutover | Add a new field with a new id. Mark the old field `legacy`. Implement `upcast()`. | New proto field + `ADD COLUMN` (pre). Old column kept. | Cutover. "Implement `upcast()` for …" |
| Change meaning (same type) | cutover | Same as above: **same id means same meaning, so new meaning means new id** | Same as above | Cutover |
| Change a field's id or type in place | rejected | — | — | "Ids and wire types are permanent. Add a new field." |
| Reuse a retired id, name or column | rejected | — | — | — |
| Delete a member line from the TOML | rejected | — | — | "Set `status = "retired"` instead." |

The classifier (`codegen/script/classifier.py`) also applies these rules, which the table doesn't spell out: narrowing a type, making an optional field non-optional, un-retiring a field or entity, reviving a `legacy` field, changing what a `types.toml` alias resolves to, and hand-editing a pinned column or physical name are rejected. Making a field optional without retiring it is *safe (2 releases)*. Changing a `default` is safe, but older records then read the new value. Each field gets one change in the report, with the most severe class of everything that changed on it.

### 6.2 Entities and messages

| Change | Class | What the programmer does | Generated |
|---|---|---|---|
| Add entity/message | safe | Add a block with the next unused id | Lock r1, `CREATE TABLE` (pre), topic manifests, all code |
| Rename entity | safe | Change `name` / `name_plural` | Types renamed. Table, topics, Redis prefix and `type_string` pinned. |
| Deprecate entity | safe | `status = "deprecated"` | Type marked deprecated |
| Retire entity | safe | `status = "retired"` (after deprecation if anything outside the repo uses it) | Type and code removed. Id reserved (and reserved in `RecordCollection`). `DROP TABLE IF EXISTS` and topic deletion listed as **post**-deploy steps. |
| Change key / identity, split, merge, move kind | new lineage (§6.4) | — | — |

### 6.3 Worked examples

Each of these takes one PR (two where marked).

**Add `Currency.numericCode` (refdata).** Add `{ id = 5, name = "numericCode", type = "string", optional = true }`. `bld.sh cg` writes `Currency.lock.toml` r2 and `refdata/Currency/r0002__pre.sql` (`ADD COLUMN IF NOT EXISTS NumericCode Nullable(String)`). Commit and use a rolling deploy. Old records and rows read as `nullopt`.

**Rename `User.fullName` → `displayName` (refdata) and `EQPrice.last` → `lastTradePrice` (mktdata).** Change the names and fix callers. The lock shows `column = "FullName"` / `"Last"` carried over. No migration. Rolling deploy.

**Retire `EQPrice.vwap` (mktdata, optional).** `status = "retired"`. The generated post-deploy migration drops `Vwap`. The report warns that this is destructive.

**Retire `User.email` (refdata, non-optional), 2 releases.** PR 1: `status = "deprecated", optional = true`. PR 2 (a later release): `status = "retired"`.

**`FXRate` prices `double` → `decimal` (mktdata), cutover.** Add `{ id = 4, name = "mid", type = "decimal" }` (and the same for `bid`/`ask`), rename old ids 1–3 to `midDouble`… with `status = "legacy"`, and implement:

```cpp
void upcast( FXRate& c, Legacy::FXRateLegacyFieldsR2 l )
{
    if( l.midDouble ) c.mid = Decimal::fromDouble( *l.midDouble, /*dp*/ 8 );   // rounding rule is your decision
    …
}
```

**`EQPrice.volume` changes meaning, cutover.** Rename id 6 to `sessionVolume` (meaning unchanged, name made accurate). Add `{ id = 8, name = "intervalVolume", type = "int64", optional = true }`. Old records have `intervalVolume = nullopt`, because it can't be derived. If `sessionVolume` should leave the model, mark it `legacy` and write an `upcast()` that ignores it or maps it to wherever it belongs.

**Add a `CurrencyPair` entity, then later retire `EQPrice`.** Add a block with the next id. Rolling. Later, `EQPrice` `status = "retired"`: the type disappears, and the table and topic are dropped post-deploy.

### 6.4 New lineage (key, identity and structural changes)

Option A's upcaster maps **one old record to one current record with the same key on the same topic and table**. These changes break that and get a new entity instead:
- **key changes**, e.g. rekeying `FXRate` from a pair string to `(base, quote)`. Kafka partitioning and compaction, Redis keys and the ClickHouse `ORDER BY`/`GROUP BY` all depend on the key;
- **splits and merges**, e.g. `Currency` → `Currency` + `CurrencyConventions`;
- **moving between kinds or topics**, e.g. refdata → mktdata.

Procedure: add the successor entity (new id, new table and topics). Mark the old entity `legacy` with `successor = "<Name>"`. Write `convert( const Legacy::Old& ) -> std::vector<New>`. Switch writers. Readers that need history read both lineages through the converter. Retire the old lineage once it's no longer needed.

Field-level reshapes stay inside Option A, using new fields + legacy + `upcast()`. For example: nesting `bid`/`ask` into a `quote` message, or replacing `tradingDesk` with a repeated `tradingDesks`.

Tooling for this (converter scaffolding, dual-topic readers) is **deferred** until the first real case. The rules above apply from day one.

---

## 7. SQL migrations

### 7.1 Layout

```
infra/clickhouse/migrations/
  000_baseline.sql                 # hand-written: CREATE DATABASE IF NOT EXISTS RefData, MktData, ARQ_Meta;
                                   #               ARQ_Meta.SchemaMigrations table
  refdata/Currencies/r0001__pre.sql  # CREATE TABLE (the old fresh-install DDL goes away)
  refdata/Currencies/r0002__pre.sql
  mktdata/EQPrices/r0003__post.sql
  mktdata/_header/r0002__pre.sql     # record header changes: always a hand-written stub
```

- Each entity's directory is named after its table, not the entity: the table is pinned in the lock, so renaming an entity never moves a merged file. The `rNNNN` is the entity's lock revision.

- The fresh-install DDL (`infra/clickhouse/*_dbschema.sql`) is removed. A new database is baseline + all migrations, so there is one path.
- The phase is in the file name: `__pre` runs before the rollout (expansions), `__post` runs after a successful rollout (drops). A revision can have one of each.
- Statements are **idempotent** (`IF NOT EXISTS` / `IF EXISTS`). ClickHouse DDL isn't transactional, so a crash between running DDL and recording it must be safe to simply re-run.
- Merged migration files are immutable, and CI enforces that.

### 7.2 Generation (dev time, `bld.sh cg`)

Generated automatically from the lock diff, through a dialect renderer (ClickHouse now; the diff itself is dialect-neutral):
- `CREATE TABLE` (pre) for a new entity;
- `ADD COLUMN` (pre) for new active fields;
- `MODIFY COLUMN` (pre) for safe widening;
- `COMMENT COLUMN` (cosmetic, pre);
- `DROP COLUMN` (post) for retired fields;
- `DROP TABLE` (post) for retired entities.

Each new revision's file holds the cumulative diff from the base lock, so a branch that changes an entity twice still gets one file, and codegen deletes it again if the change is reverted. Comment changes are cosmetic and don't bump the revision, so they reach ClickHouse with the next schema change of that entity. A field that becomes `legacy` loses its `DEFAULT` and becomes `Nullable`, so rows written afterwards leave it NULL.

Record header columns belong to the profile's storage (`Storage` in `codegen/script/gen.py`), not to the entity locks, so a header change always produces a stub under `<kind>/_header/`.

**Stubs.** When a change probably needs hand-written SQL (a key or `ORDER BY` change in a new lineage, a backfill you might want so analytics queries see the upcast values, or anything the renderer can't express), the generator writes the file with an `-- ARQ-TODO: <what to decide>` marker. `bld.sh cg` and CI fail until the marker is replaced by SQL or by a comment explaining why none is needed. Once the marker is gone, codegen leaves the file alone.

### 7.3 Application (deploy time, `tools/arq_migrate`)

A small in-repo Python tool (no external migration framework). ClickHouse needs idempotent non-transactional DDL and our pre/post phases, neither of which off-the-shelf tools model well.

- `arq-migrate pre`: applies `000_baseline.sql` (idempotent) and then every pending `__pre` file, ordered by revision within each message (cross-message order is irrelevant). It records `(path, checksum, phase, applied_at)` in `ARQ_Meta.SchemaMigrations`.
- `arq-migrate post`: the same for `__post` files. It only runs after the rollout has succeeded.
- `arq-migrate verify`: compares `system.columns`/`system.tables` with the locks.
- `arq-migrate status`: lists applied and pending migrations.
- It refuses to run if an applied file's checksum has changed, or an applied file is gone.
- A file is recorded only after all its statements succeed. A failed file is simply run again.
- It connects through the same datasource TOML as the services: `<env>.toml` (`--env`, else `$ARQ_env`, else `DEFAULT`), data source `ClickHouseDB`, connection `Main`. The client is `clickhouse-driver`, over the native port the services use.

Pre and post sets are independent because physical names are never reused, so a pending post migration can't block a later pre migration.

For now it is run by hand from a developer machine, around a deploy:

```
pip install -r tools/arq_migrate/requirements.txt
python tools/arq_migrate/arq_migrate.py status --env DEV   # what will run
python tools/arq_migrate/arq_migrate.py pre --env DEV      # before the new images roll out
#   ...roll out the new images...
python tools/arq_migrate/arq_migrate.py post --env DEV     # once no old pod is left
python tools/arq_migrate/arq_migrate.py verify --env DEV
```

`--env DEV` reads `ARQLib/etc/datasources/DEV.toml`, whose cluster host names resolve while connected to the cluster (e.g. with Telepresence). Automating these steps, as Jobs ordered around the rollout, waits for the release and deployment design: they need deploys to be git changes of a pinned image tag, which today's floating `:master` tag isn't.

---

## 8. Deployment

### 8.1 Safe changes (rolling)

1. `arq-migrate pre` (adds only, so N‑1 is unaffected: inserts name their columns and new columns are nullable or defaulted).
2. Normal rolling update of affected services, in any order. Mixed N‑1/N pods in one consumer group are fine.
3. `arq-migrate post` (drops of retired columns or tables; N‑1 pods are gone by now).
4. Apply any topic deletions the report lists.

Rollback before step 3 is just redeploying N‑1.

### 8.2 Cutover changes

For the affected entities only:
1. Pause producers (feeds, command ingress).
2. Let consumers drain to their watermarks, then scale affected consumers to 0.
3. `arq-migrate pre`.
4. Deploy new readers/processors, then new writers.
5. Resume producers.
6. `arq-migrate post`.

Rollback to N‑1 is only possible until new-format data has been written. After that, roll forward.

A later option (deferred) is expand/contract with dual-writing, which makes these changes rolling at the cost of two PRs.

### 8.3 What the report says

Every change gets its class, the migrations it produced, and explicit deploy steps:

```
EQPrice r3 -> r4
  [cutover]  field 6 'volume' -> legacy 'sessionVolume'; new field 8 'intervalVolume'
             - implement upcast(EQPrice&, EQPriceLegacyFieldsR4)     (ARQLib/ARQMarket/src/mktdata_upcasters.cpp)
             - review the seeded payload cases, then bld.sh pl write
             - deploy: coordinated cutover for EQPrice producers/consumers (docs/design/schema-evolution.md#82)
  [safe]     field 7 'vwap' retired
             - post-deploy: mktdata/EQPrice/r0004__post.sql  DROP COLUMN Vwap   (DESTRUCTIVE)
User r2 -> r3
  [safe, 2 releases]  field 3 'email' deprecated + optional
             - next release may retire it
Release summary: CUTOVER required (EQPrice). 1 pre, 1 post migration.
```

---

## 9. Non-entity messages

| Group | Examples | Treatment |
|---|---|---|
| Record headers | `RD::RecordHeader`, `MD::RecordHeader` | `[record_header]` in the profile's own definitions file. Same message model, rules and regression payloads as entities; locked with the wrappers. |
| Profile wrappers | `XRecord`, `XRecordMessage`, `RecordCollection`, `UpsertX`, `DeactivateX` | Fields declared in the profile classes. Locked in `_wrappers.lock.toml` (`RecordCollection` through the entity ids). Same rules and regression payloads (all persisted). Fixed fields move into the profile file (e.g. a `[command]` table) when they first need to change. |
| Shared persisted value types with generated C++ | Phase 2 event envelope and command outcomes, Phase 4 trade events, later. | A `common` profile (`common_types.toml`) that generates the proto, the C++ struct into the owning module and its converters. Built with its first user. |
| Ephemeral | `MarketUpdateBatch`, `RefDataCommandResponse` (NATS) | Stay hand-written `.proto` with hand-written converters. CI runs `buf breaking` (WIRE rules, `proto/buf.yaml`) over all of `proto/` against the merge-base with master; the same script (`proto/check_breaking.cmake`) is the `proto_breaking` ctest, labelled `schema` so ordinary test runs skip it; run it with `bld pb`, using the buf that `bld c` downloads. Can move to the `common` profile whenever generation would help. |
| Persisted hand-written | `StreamTopicPartitionOffset` (stored in Redis), `UUID` | Hand-written `.proto` with explicit presence, hand-written C++ types and converters (the C++ types are richer than plain structs). Covered by `buf breaking` and the payload regression tests (step 6). The `uuid` type alias maps record-header fields onto `ARQ.Proto.ID.UUID`. |

**Rule:** business facts (trades, lifecycle and domain events, commands, and anything audit, valuation or replay depends on) are always TOML-defined and generated. Hand-written protos are limited to infrastructure plumbing types and ephemeral NATS messages. Their fields, C++ types and converters are maintained by hand, so a hand-written type that starts changing regularly moves into the generator.

The generic part is the generator's core (message model, lock, classifier, migrations, upcasters). There is deliberately **no runtime dynamic type layer**.

---

## 10. Tests and CI gates

**Generator (pytest, `codegen/tests/`):**
- classifier: one test per row of §6;
- resolver: pinning on rename, id/range/reuse errors, deleted-member rejection, revision counting against a base;
- migration rendering and stub/`ARQ-TODO` detection;
- golden-output tests of every template against a small sample definition set.

**Payload regression tests (`tools/payload_regression`, ctest `payload_regression_check`, label `payloads`):**
- A case is `tools/payload_regression/etc/payloads/<type>/<revision>/<name>.bin` plus its reviewed `<name>.expected.json`: the value the current code reads from the bytes, as ARQJson renders it. Generated types live under `<kind>/<Entity>/<Message>/` (e.g. `refdata/User/Record/`), hand-written ones under `misc/<Type>/`. A generated revision directory names every lock revision the bytes depend on (`r` entity, `h` record header, `w` wrapper(s), e.g. `r1_h1_w1`); a hand-written type's is any name, bumped by hand when its `.proto` changes.
- A case with only an `.expected.json` is *pending*. When a generated message reaches a revision with no case directory, `bld.sh cg` seeds `full` (every field set, values derived from field ids) and `minimal` (every optional field null) there, and never touches an existing directory. Hand-written cases, and extra variations of any type, are added by writing the JSON by hand.
- `bld.sh pl [check|write|accept] [--filter <path>,...]`:
  - `write` freezes each pending case: it reads the JSON with the current code, writes the Protobuf bytes, and refuses unless they read back as the same JSON (so a misspelt or missing field is caught; give absent optionals as `null`).
  - `check` (the ctest) decodes every `.bin` with the current code and compares it with its `.expected.json`. Pending cases and directories with no registered type fail.
  - `accept` prints and takes each changed `.expected.json`.
  - `--filter` takes paths under `etc/payloads`: a kind, type, revision or case.
- The tool maps each type directory to its C++ type: generated entries in `src/gen_*_payloads.cpp`, hand-written ones in `src/registry.cpp`.
- `.bin` files are immutable once merged (CI). Only `.expected.json` may change, and only together with an upcaster or deliberate rendering change. Retiring an entity deletes its cases.

**Forward-compat test (deferred):** the previous release's tool (built from the merge-base with `master` in CI) decodes the current revision's regression payloads for every message whose change is not a cutover, and its view must match the new `expected.json` on the keys it knows. Deferred until rolling deploys are in use: protobuf skips unknown fields, and the one safe change that breaks N-1 readers (type widening, which they truncate) is classified *safe (2 releases)*.

**Hand-written converter completeness (not planned):** a descriptor walk asserting a fully populated value sets every proto field. Dropped for now; the hand-written types are few and covered by their converter tests and regression payloads.

**Upcasters:** unit tests beside each function.

**ClickHouse (real ClickHouse in CI):**
- baseline + all migrations on an empty database equals the locks (`arq-migrate verify`);
- populated r1 tables upgraded through all migrations read back correctly through the generated readers and upcasters;
- re-running a half-applied migration is a no-op;
- a changed checksum is refused.

**CI gates:**
- generated output and locks match the TOML (regenerate, then `git diff --exit-code`);
- the classification against `master` has no rejected changes;
- no `ARQ-TODO` markers;
- merged migrations and regression payloads (`.bin`) are unchanged;
- regression payloads exist for every current revision (seeded by `cg`, so the stale-output check catches missing ones) and decode (`payload_regression_check`);
- `buf breaking` passes for hand-written protos;
- a PR containing cutover changes must carry the `schema-cutover` label (so the deploy plan is acknowledged).

---

## 11. Phase 1 implementation plan

1. **Breaking baseline.** *(done)* Explicit entity and member ids everywhere, validated by the generator (based on the `validate_protobuf_field_ids` work from the earlier local draft). Proto field numbers and `RecordCollection` tags come from ids, never declaration order. `uuid` removed from refdata entity types and messages (it lives in the record header / command target). Explicit presence on every generated scalar, with required fields enforced by the generated converters, including record headers and commands. Generator tests (`codegen/tests`) and a CI job that fails on stale generated output. Dev data in Kafka, Redis and ClickHouse must be discarded when this is deployed. Everything starts at r1.
2. **Generator core refactor.** *(done)* Message model + profiles, with golden-output tests written *before* the refactor to prove the outputs are unchanged. Record headers defined as `[record_header]` in each profile's definitions file; shared proto conversion macros used by every generated converter. `StreamTopicPartitionOffset` and `UUID` stay hand-written protos with explicit presence (§9).
3. **Resolver + locks + classifier + report**, with `bld.sh cg` integration, base locks from the merge-base, and CI gates. *(done)*
4. **Statuses and upcasting.** *(done, before migrations)* `status`, `default` and `note` in the TOML. Deprecated attributes (C++ members, proto, C# via SWIG `%feature("cs:attributes")`), with the warnings suppressed in generated code. Read-side defaults in converters and ClickHouse `DEFAULT`s. Reserved ids and names for retired fields and entities. `Legacy::<Name>LegacyFieldsR<revision>` structs and `upcast()` hooks in the proto and ClickHouse readers. Revision exposed on `Traits<T>` and `Meta::EntityMetadata`. Until migrations exist, a status change against an existing database needs its columns altered by hand.
5. **Migrations.** *(done)* Baseline, renderer, pre/post files, stubs, `tools/arq_migrate` (run by hand for now, §7.3), ClickHouse integration tests (a CI job with a ClickHouse service container). Fresh-install DDL removed. Running migrations as part of a deploy waits for the release/deployment design.
6. **Payload regression tests** (`bld.sh pl`) and `buf breaking`. *(done)* The forward-compat test is deferred and the hand-written converter completeness test dropped (§10).
7. **Prove it.** Perform the §6.3 examples on a branch (keep `Currency.numericCode` for real), document the workflow in `docs/`, update the roadmap and AGENTS.md rules, and meet the Phase 1 exit condition.

**Deferred:** a second SQL dialect, expand/contract dual-write generation, new-lineage tooling, `arq-schema` header consumers, JSON/HTTP API versioning, moving NATS-only messages into the DSL, and the `common` profile (§9).

**Good slices for Evan** (per AGENTS.md): the shape of the legacy struct and `upcast()` API (step 4), and the classifier rules (step 3).
