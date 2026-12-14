"""Tests for the ClickHouse migrations generated from the lock diff.

Run with: python -m pytest codegen/tests/test_migrations.py
"""

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gen  # noqa: E402
import locks  # noqa: E402
import migrations  # noqa: E402
from test_locks import mktdata, run  # noqa: E402

EQPRICES = migrations.MIGRATIONS_DIR / 'mktdata' / 'EQPrices'


def branch_from(tmp_path: Path, base_definitions: str, definitions: str):
    """Generate `base_definitions` as master, then `definitions` in a checkout of it."""
    run(tmp_path, base_definitions, 'base')
    base = locks.read_lock_tree(tmp_path / 'base')
    shutil.copytree(tmp_path / 'base', tmp_path / 'out', dirs_exist_ok=True)
    return run(tmp_path, definitions, 'out', base_locks=base), tmp_path / 'out'


def statements(root: Path, name: str) -> str:
    return (root / EQPRICES / name).read_text(encoding='utf-8')


def test_new_entity_creates_its_table(tmp_path):
    run(tmp_path, mktdata(), 'out')
    sql = statements(tmp_path / 'out', 'r0001__pre.sql')
    assert sql.startswith(migrations.BANNER)
    assert 'CREATE TABLE IF NOT EXISTS MktData.EQPrices' in sql
    assert '    `Last` Float64,\n    `Volume` Nullable(Int64),\n' in sql
    assert "ORDER BY (`MarketName`, `ID`, `AsofTs`, `_LastUpdatedTs`)\nCOMMENT 'Equity prices.';" in sql
    assert not (tmp_path / 'out' / EQPRICES / 'r0001__post.sql').exists()


def test_comments_are_escaped(tmp_path):
    run(tmp_path, mktdata(comment="Prices, 'last' first"), 'out')
    assert r"COMMENT 'Prices, \'last\' first'" in statements(tmp_path / 'out', 'r0001__pre.sql')


def test_added_field_is_added_pre_deploy(tmp_path):
    added = mktdata().replace('optional = true }', 'optional = true },\n    { id = 3, name = "open", type = "double", default = 1.5, comment = "Open." }')
    generator, out = branch_from(tmp_path, mktdata(), added)
    assert statements(out, 'r0002__pre.sql').endswith(
        "\nALTER TABLE MktData.EQPrices ADD COLUMN IF NOT EXISTS `Open` Float64 DEFAULT 1.5 COMMENT 'Open.';\n")
    assert statements(out, 'r0001__pre.sql') == statements(tmp_path / 'base', 'r0001__pre.sql')
    assert '- Migration, pre-deploy: `infra/clickhouse/migrations/mktdata/EQPrices/r0002__pre.sql`' \
        in (out / gen.REPORT_PATH).read_text()


def test_retired_field_is_dropped_post_deploy(tmp_path):
    retired = mktdata().replace('optional = true }', 'optional = true, status = "retired" }')
    _, out = branch_from(tmp_path, mktdata(), retired)
    assert 'ALTER TABLE MktData.EQPrices DROP COLUMN IF EXISTS `Volume`;' in statements(out, 'r0002__post.sql')
    assert not (out / EQPRICES / 'r0002__pre.sql').exists()
    assert 'r0002__post.sql` (DESTRUCTIVE)' in (out / gen.REPORT_PATH).read_text()


def test_legacy_field_loses_its_default_and_becomes_nullable(tmp_path):
    base = mktdata().replace('type = "double" }', 'type = "double", default = 0.0 }')
    legacy = base.replace('default = 0.0 }', 'default = 0.0, status = "legacy" }')
    _, out = branch_from(tmp_path, base, legacy)
    sql = statements(out, 'r0002__pre.sql')
    remove = 'ALTER TABLE MktData.EQPrices MODIFY COLUMN IF EXISTS `Last` REMOVE DEFAULT;'
    modify = 'ALTER TABLE MktData.EQPrices MODIFY COLUMN IF EXISTS `Last` Nullable(Float64);'
    assert remove in sql and modify in sql and sql.index(remove) < sql.index(modify)


def test_widened_type_is_modified(tmp_path):
    base = mktdata().replace('"volume", type = "int64"', '"volume", type = "uint8"')
    _, out = branch_from(tmp_path, base, base.replace('"volume", type = "uint8"', '"volume", type = "uint32"'))
    assert 'MODIFY COLUMN IF EXISTS `Volume` Nullable(UInt32);' in statements(out, 'r0002__pre.sql')


def test_comment_change_rides_along_with_a_schema_change(tmp_path):
    changed = mktdata(comment='Equity prices, renamed.').replace('type = "double" }', 'type = "double", comment = "Last trade." }') \
        .replace('optional = true }', 'optional = true, status = "deprecated" }')
    _, out = branch_from(tmp_path, mktdata(), changed)
    sql = statements(out, 'r0002__pre.sql')
    assert "COMMENT COLUMN IF EXISTS `Last` 'Last trade.';" in sql
    assert "MODIFY COMMENT 'Equity prices, renamed.';" in sql


def test_retired_entity_is_dropped_post_deploy(tmp_path):
    deprecated = mktdata(comment='Equity prices."\nstatus = "deprecated')
    _, out = branch_from(tmp_path, deprecated, deprecated.replace('status = "deprecated"', 'status = "retired"'))
    assert 'DROP TABLE IF EXISTS MktData.EQPrices;' in statements(out, 'r0002__post.sql')


def test_reverted_branch_change_removes_its_migration(tmp_path):
    added = mktdata().replace('optional = true }', 'optional = true },\n    { id = 3, name = "open", type = "double", optional = true }')
    _, out = branch_from(tmp_path, mktdata(), added)
    assert (out / EQPRICES / 'r0002__pre.sql').exists()
    run(tmp_path, mktdata(), 'out', base_locks=locks.read_lock_tree(tmp_path / 'base'))
    assert not (out / EQPRICES / 'r0002__pre.sql').exists()
    assert (out / EQPRICES / 'r0001__pre.sql').exists()


def test_header_change_needs_hand_written_sql(tmp_path):
    header = '{ id = 1, name = "id", type = "string" }'
    changed = mktdata().replace(header, header + ', { id = 2, name = "source", type = "string", optional = true }')
    with pytest.raises(gen.CodeGenerationError, match=migrations.TODO_MARKER):
        branch_from(tmp_path, mktdata(), changed)
    stub = tmp_path / 'out' / migrations.MIGRATIONS_DIR / 'mktdata' / migrations.HEADER_DIR / 'r0002__pre.sql'
    assert f'-- {migrations.TODO_MARKER}: RecordHeader changes from r1 to r2' in stub.read_text()

    resolved = migrations.BANNER + '\nALTER TABLE MktData.EQPrices ADD COLUMN IF NOT EXISTS `Source` Nullable(String);\n'
    stub.write_text(resolved)
    run(tmp_path, changed, 'out', base_locks=locks.read_lock_tree(tmp_path / 'base'))
    assert stub.read_text() == resolved
