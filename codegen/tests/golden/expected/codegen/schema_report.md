# Schema compatibility report

**Release summary:** Rolling deploy.

Compared against: nothing (every message is new)

## New messages

- `refdata/Book` (r1)
  - Migration, pre-deploy: `infra/clickhouse/migrations/refdata/Books/r0001__pre.sql`
- `refdata/Desk` (r1)
- `refdata/Region` (r1)
  - Migration, pre-deploy: `infra/clickhouse/migrations/refdata/Regions/r0001__pre.sql`
- `refdata/RecordHeader` (r1)
- `refdata/{Entity}Record` (r1)
- `refdata/Upsert{Entity}` (r1)
- `refdata/Deactivate{Entity}` (r1)
- `mktdata/Quote` (r1)
  - Migration, pre-deploy: `infra/clickhouse/migrations/mktdata/Quotes/r0001__pre.sql`
- `mktdata/Tick` (r1)
- `mktdata/Fixing` (r1)
  - Migration, pre-deploy: `infra/clickhouse/migrations/mktdata/Fixings/r0001__pre.sql`
- `mktdata/RecordHeader` (r1)
- `mktdata/{Entity}Record` (r1)
- `mktdata/{Entity}RecordMessage` (r1)
