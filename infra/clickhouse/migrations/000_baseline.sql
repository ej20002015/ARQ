-- Hand-written. Applied by `arq-migrate pre` before any other migration, every time, so every
-- statement must stay idempotent.

CREATE DATABASE IF NOT EXISTS RefData;

CREATE DATABASE IF NOT EXISTS MktData;

CREATE DATABASE IF NOT EXISTS ARQ_Meta;

CREATE TABLE IF NOT EXISTS ARQ_Meta.SchemaMigrations
(
    `Path` String COMMENT 'Migration file, relative to infra/clickhouse/migrations',
    `Checksum` FixedString(64) COMMENT 'SHA-256 of the file as applied, hex encoded',
    `Phase` LowCardinality(String) COMMENT 'pre or post',
    `AppliedTs` DateTime64(6) DEFAULT now64(6) COMMENT 'When the migration finished'
)
ENGINE = MergeTree
ORDER BY (Path, AppliedTs)
COMMENT 'Migrations applied by tools/arq-migrate. A file is recorded only after all its statements succeed.';
