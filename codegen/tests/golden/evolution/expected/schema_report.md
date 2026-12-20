# Schema compatibility report

**Release summary:** CUTOVER required (Quote).

Compared against: base locks supplied by the caller

## New messages

- `mktdata/Fixing` (r1)
  - Migration, pre-deploy: `infra/clickhouse/migrations/mktdata/Fixings/r0001__pre.sql`

## `mktdata/Quote` (r1 -> r2)

- **cosmetic**: comment changed
- **cosmetic**: field 1 'bid' comment changed
- **cutover**: field 2 'ask' becomes legacy
  - Implement upcast() for it.
  - Deploy: coordinated cutover (docs/design/schema-evolution.md#82-cutover-changes).
- **safe, 2 releases**: field 3 'size' type widened from uint8 to uint32
  - Don't write values outside the old range until the next release: N-1 readers silently truncate them.
  - Its column is modified pre-deploy; ClickHouse rewrites the parts of large tables.
- **safe**: field 4 'venue' retired
  - DESTRUCTIVE: its data is dropped post-deploy and no longer readable. Use legacy to keep it.
- **safe, 2 releases**: field 5 'firm' becomes optional
  - Keep writing it until the next release: N-1 readers still require it.
- **safe**: field 6 'spread' default changes from 0.5 to 1.0
  - Only affects records from writers that never set it; they now read the new default.
- **safe**: field 7 'mid' added (default 0.0)
  - Rolling deploy. Its column is added pre-deploy.
- **safe**: field 8 'source' added (optional)
  - Rolling deploy. Its column is added pre-deploy.
- Migration, pre-deploy: `infra/clickhouse/migrations/mktdata/Quotes/r0002__pre.sql`
- Migration, post-deploy: `infra/clickhouse/migrations/mktdata/Quotes/r0002__post.sql` (DESTRUCTIVE)

## `mktdata/Trade` (r1 -> r2)

- **safe**: retired
  - DESTRUCTIVE: its data is dropped post-deploy and no longer readable. Use legacy to keep it.
- Migration, post-deploy: `infra/clickhouse/migrations/mktdata/Trades/r0002__post.sql` (DESTRUCTIVE)
