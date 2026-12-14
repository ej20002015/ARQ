"""Tests for arq-migrate.

The unit tests need nothing running. The ClickHouse tests run against a real server named by
ARQ_TEST_CLICKHOUSE=host:port and drop the RefData, MktData and ARQ_Meta databases, so point them only
at a throwaway server, e.g.:

    docker run -d --name arq-ch-test -p 19000:9000 clickhouse/clickhouse-server
    ARQ_TEST_CLICKHOUSE=localhost:19000 python -m pytest tools/arq_migrate/tests
"""

import os
import shutil
import sys
from pathlib import Path

import pytest

TOOL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = TOOL_DIR.parents[1]
sys.path.insert(0, str(TOOL_DIR))
sys.path.insert(0, str(REPO_ROOT / 'codegen' / 'script'))
sys.path.insert(0, str(REPO_ROOT / 'codegen' / 'tests'))

import arq_migrate  # noqa: E402
from arq_migrate import Migration, MigrationError  # noqa: E402

BASELINE = """-- Hand-written.

CREATE DATABASE IF NOT EXISTS ARQ_Meta;

CREATE TABLE IF NOT EXISTS ARQ_Meta.SchemaMigrations (`Path` String) ENGINE = MergeTree ORDER BY Path;
"""


def write(directory: Path, files: dict) -> Path:
    for name, text in files.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    return directory


class FakeClickHouse:
    """Records statements and keeps SchemaMigrations in memory."""

    def __init__(self, fail_on: str = ''):
        self.statements = []
        self.recorded = {}
        self.fail_on = fail_on

    def execute(self, statement, params=None):
        if statement.startswith('SELECT count() FROM system.tables'):
            return [(1,)]
        if statement.startswith('SELECT Path, argMax'):
            return list(self.recorded.items())
        if statement.startswith('INSERT INTO ARQ_Meta.SchemaMigrations'):
            for path, checksum, _ in params:
                self.recorded[path] = checksum
            return []
        if self.fail_on and self.fail_on in statement:
            raise RuntimeError('boom')
        self.statements.append(statement)
        return []


def test_statements_split_at_line_ending_semicolons():
    text = "-- Generated.\n-- ARQ-TODO: nothing\n\nCREATE TABLE t\n(\n    `A` String COMMENT 'a; b'\n);\n\nALTER TABLE t DROP COLUMN IF EXISTS `B`;\n"
    assert arq_migrate.split_statements(text) == [
        "CREATE TABLE t\n(\n    `A` String COMMENT 'a; b'\n)",
        'ALTER TABLE t DROP COLUMN IF EXISTS `B`',
    ]


def test_migrations_are_ordered_by_revision_within_each_table(tmp_path):
    write(tmp_path, {
        '000_baseline.sql': BASELINE,
        'mktdata/EQPrices/r0010__pre.sql': 'SELECT 10;\n',
        'mktdata/EQPrices/r0002__post.sql': 'SELECT 2;\n',
        'mktdata/EQPrices/r0002__pre.sql': 'SELECT 2;\n',
        'refdata/Users/r0001__pre.sql': 'SELECT 1;\n',
    })
    baseline, migrations = arq_migrate.read_migrations(tmp_path)
    assert baseline.path == '000_baseline.sql'
    assert [m.path for m in migrations] == [
        'mktdata/EQPrices/r0002__pre.sql', 'mktdata/EQPrices/r0002__post.sql',
        'mktdata/EQPrices/r0010__pre.sql', 'refdata/Users/r0001__pre.sql',
    ]


def test_unexpected_file_is_refused(tmp_path):
    write(tmp_path, {'000_baseline.sql': BASELINE, 'refdata/Users/notes.sql': ''})
    with pytest.raises(MigrationError, match='Unexpected file'):
        arq_migrate.read_migrations(tmp_path)


def test_pre_applies_baseline_and_pending_pre_migrations_only(tmp_path):
    write(tmp_path, {
        '000_baseline.sql': BASELINE,
        'refdata/Users/r0001__pre.sql': 'CREATE TABLE u;\n',
        'refdata/Users/r0002__post.sql': 'DROP COLUMN x;\n',
    })
    db = FakeClickHouse()
    assert arq_migrate.migrate(db, tmp_path, 'pre') == 1
    assert db.statements[-1] == 'CREATE TABLE u'
    assert set(db.recorded) == {'refdata/Users/r0001__pre.sql'}

    assert arq_migrate.migrate(db, tmp_path, 'pre') == 0
    assert arq_migrate.migrate(db, tmp_path, 'post') == 1
    assert db.statements[-1] == 'DROP COLUMN x'


def test_failed_migration_is_not_recorded(tmp_path):
    write(tmp_path, {'000_baseline.sql': BASELINE, 'refdata/Users/r0001__pre.sql': 'CREATE TABLE u;\nALTER bad;\n'})
    db = FakeClickHouse(fail_on='ALTER bad')
    with pytest.raises(MigrationError, match="refdata/Users/r0001__pre.sql failed and wasn't recorded"):
        arq_migrate.migrate(db, tmp_path, 'pre')
    assert db.recorded == {}


@pytest.mark.parametrize('change, error', [
    (lambda d: (d / 'refdata/Users/r0001__pre.sql').write_text('CREATE TABLE v;\n'), 'has changed since it was applied'),
    (lambda d: (d / 'refdata/Users/r0001__pre.sql').unlink(), 'was applied but no longer exists'),
])
def test_changed_or_missing_applied_migration_is_refused(tmp_path, change, error):
    write(tmp_path, {'000_baseline.sql': BASELINE, 'refdata/Users/r0001__pre.sql': 'CREATE TABLE u;\n',
                     'refdata/Users/r0002__pre.sql': 'ALTER TABLE u ADD COLUMN c String;\n'})
    db = FakeClickHouse()
    db.recorded['refdata/Users/r0001__pre.sql'] = Migration('', 'pre', 'CREATE TABLE u;\n').checksum
    change(tmp_path)
    with pytest.raises(MigrationError, match=error):
        arq_migrate.migrate(db, tmp_path, 'pre')
    assert db.statements == []


def test_status_lists_every_state(tmp_path):
    write(tmp_path, {'000_baseline.sql': BASELINE, 'refdata/Users/r0001__pre.sql': 'A;\n',
                     'refdata/Users/r0002__pre.sql': 'B;\n', 'refdata/Users/r0003__pre.sql': 'C;\n'})
    db = FakeClickHouse()
    db.recorded = {'refdata/Users/r0001__pre.sql': Migration('', 'pre', 'A;\n').checksum,
                   'refdata/Users/r0002__pre.sql': 'stale', 'refdata/Users/r0000__pre.sql': 'gone'}
    assert [line.split()[0] for line in arq_migrate.status(db, tmp_path)] == ['applied', 'CHANGED', 'pending', 'MISSING']


def test_connection_comes_from_the_environment_datasource_file(tmp_path):
    write(tmp_path, {'etc/ARQ/ARQLib/datasources/DEV.toml': """
[data_sources.ClickHouseDB]
type = "ClickHouse"
[data_sources.ClickHouseDB.conn_props.Main]
hostname = "ch.dev"
port = 9000
username = "migrator"
"""})
    config = arq_migrate.find_datasource_file(tmp_path, 'DEV')
    assert arq_migrate.read_connection(config, 'ClickHouseDB', 'Main') == arq_migrate.Connection('ch.dev', 9000, 'migrator', None)
    with pytest.raises(MigrationError, match="No datasource configuration for environment 'PROD'"):
        arq_migrate.find_datasource_file(tmp_path, 'PROD')


def test_repository_datasources_are_found():
    assert arq_migrate.find_datasource_file(REPO_ROOT, 'DEFAULT') == REPO_ROOT / 'ARQLib' / 'etc' / 'datasources' / 'DEFAULT.toml'


# --------------------------------------------------------------------------------------------------
# Against a real ClickHouse
# --------------------------------------------------------------------------------------------------

CLICKHOUSE = os.environ.get('ARQ_TEST_CLICKHOUSE')
needs_clickhouse = pytest.mark.skipif(not CLICKHOUSE, reason='set ARQ_TEST_CLICKHOUSE=host:port to run')


@pytest.fixture
def clickhouse():
    host, port = CLICKHOUSE.rsplit(':', 1)
    db = arq_migrate.ClickHouse(arq_migrate.Connection(host, int(port)))
    for database in ('RefData', 'MktData', 'ARQ_Meta'):
        db.execute(f'DROP DATABASE IF EXISTS {database} SYNC')
    return db


def repository_copy(tmp_path: Path) -> Path:
    root = tmp_path / 'repo'
    shutil.copytree(REPO_ROOT / 'infra' / 'clickhouse' / 'migrations', root / 'infra' / 'clickhouse' / 'migrations')
    shutil.copytree(REPO_ROOT / 'codegen' / 'schema' / 'locks', root / 'codegen' / 'schema' / 'locks')
    return root


def migrations_dir(root: Path) -> Path:
    return root / 'infra' / 'clickhouse' / 'migrations'


def locks_dir(root: Path) -> Path:
    return root / 'codegen' / 'schema' / 'locks'


@needs_clickhouse
def test_empty_database_migrates_to_the_locks(clickhouse, tmp_path):
    """Every checked-in migration, applied from an empty database, gives exactly the schema the locks describe."""
    root = repository_copy(tmp_path)
    assert arq_migrate.verify(clickhouse, migrations_dir(root), locks_dir(root))
    arq_migrate.migrate(clickhouse, migrations_dir(root), 'pre')
    arq_migrate.migrate(clickhouse, migrations_dir(root), 'post')
    assert arq_migrate.verify(clickhouse, migrations_dir(root), locks_dir(root)) == []
    assert all(line.startswith('applied') for line in arq_migrate.status(clickhouse, migrations_dir(root)))


@needs_clickhouse
def test_half_applied_migration_can_be_run_again(clickhouse, tmp_path):
    root = repository_copy(tmp_path)
    baseline, migrations = arq_migrate.read_migrations(migrations_dir(root))
    arq_migrate.apply(clickhouse, baseline, record=False)
    arq_migrate.apply(clickhouse, migrations[0], record=False)
    arq_migrate.migrate(clickhouse, migrations_dir(root), 'pre')
    arq_migrate.migrate(clickhouse, migrations_dir(root), 'pre')
    assert arq_migrate.verify(clickhouse, migrations_dir(root), locks_dir(root)) == []


@needs_clickhouse
def test_changed_migration_is_refused(clickhouse, tmp_path):
    root = repository_copy(tmp_path)
    arq_migrate.migrate(clickhouse, migrations_dir(root), 'pre')
    applied = next(migrations_dir(root).glob('refdata/*/r0001__pre.sql'))
    applied.write_text(applied.read_text() + '\n-- edited\n')
    with pytest.raises(MigrationError, match='has changed since it was applied'):
        arq_migrate.migrate(clickhouse, migrations_dir(root), 'pre')


@needs_clickhouse
def test_generated_schema_change_upgrades_existing_data(clickhouse, tmp_path):
    """Codegen a change to a populated r1 table: an added field with a default, a field that becomes
    legacy and loses its default, a widened type and a retired field."""
    from test_locks import mktdata, run
    import locks

    base_definitions = mktdata().replace('type = "double" }', 'type = "double", default = 1.0 },\n'
                                         '    { id = 3, name = "lots", type = "uint8", optional = true },\n'
                                         '    { id = 4, name = "venue", type = "string", optional = true }')
    changed = (base_definitions
               .replace('default = 1.0 }', 'default = 1.0, status = "legacy" }')
               .replace('"lots", type = "uint8"', '"lots", type = "uint32"')
               .replace('"venue", type = "string", optional = true }', '"venue", type = "string", optional = true, status = "retired" },\n'
                        '    { id = 5, name = "open", type = "double", default = 2.5 }'))
    run(tmp_path, base_definitions, 'base')
    shutil.copytree(tmp_path / 'base', tmp_path / 'out', dirs_exist_ok=True)
    run(tmp_path, changed, 'out', base_locks=locks.read_lock_tree(tmp_path / 'base'))

    for root in (tmp_path / 'base', tmp_path / 'out'):
        shutil.copy(REPO_ROOT / 'infra' / 'clickhouse' / 'migrations' / '000_baseline.sql', migrations_dir(root))

    arq_migrate.migrate(clickhouse, migrations_dir(tmp_path / 'base'), 'pre')
    clickhouse.execute("INSERT INTO MktData.EQPrices (MarketName, ID, AsofTs, Last, Volume, Lots, Venue) "
                       "VALUES ('LIVE', 'VOD', now64(6), 7.5, 10, 3, 'LSE')")

    out = tmp_path / 'out'
    arq_migrate.migrate(clickhouse, migrations_dir(out), 'pre')
    assert arq_migrate.verify(clickhouse, migrations_dir(out), locks_dir(out)) == []
    clickhouse.execute("INSERT INTO MktData.EQPrices (MarketName, ID, AsofTs, Volume, Lots) VALUES ('LIVE', 'VOD', now64(6), 11, 70000)")
    arq_migrate.migrate(clickhouse, migrations_dir(out), 'post')
    assert arq_migrate.verify(clickhouse, migrations_dir(out), locks_dir(out)) == []

    rows = clickhouse.execute('SELECT Last, Lots, Open FROM MktData.EQPrices ORDER BY Volume')
    assert rows == [(7.5, 3, 2.5), (None, 70000, 2.5)]


@needs_clickhouse
def test_golden_evolution_migrations_apply_over_data(clickhouse, tmp_path):
    """The golden migrations for one change of each kind run on a populated table."""
    root = tmp_path / 'repo'
    golden = REPO_ROOT / 'codegen' / 'tests' / 'golden' / 'evolution' / 'expected' / 'infra' / 'clickhouse' / 'migrations'
    shutil.copytree(golden, migrations_dir(root))
    shutil.copy(REPO_ROOT / 'infra' / 'clickhouse' / 'migrations' / '000_baseline.sql', migrations_dir(root))
    later = [path for path in migrations_dir(root).rglob('r0002__*.sql')]
    held_back = {path: path.read_text() for path in later}
    for path in later:
        path.unlink()

    arq_migrate.migrate(clickhouse, migrations_dir(root), 'pre')
    clickhouse.execute("INSERT INTO MktData.Quotes (MarketName, ID, AsofTs, Bid, Size, Venue, Firm) "
                       "VALUES ('LIVE', 'VOD', now64(6), 1.5, 200, 'LSE', 1)")

    for path, text in held_back.items():
        path.write_text(text)
    arq_migrate.migrate(clickhouse, migrations_dir(root), 'pre')
    clickhouse.execute("INSERT INTO MktData.Quotes (MarketName, ID, AsofTs, Bid, Size) VALUES ('LIVE', 'VOD', now64(6), 1.6, 70000)")
    arq_migrate.migrate(clickhouse, migrations_dir(root), 'post')

    rows = clickhouse.execute('SELECT Bid, Ask, Size, Firm, Spread, Mid, Source FROM MktData.Quotes ORDER BY Bid')
    assert rows == [(1.5, 0.0, 200, 1, 0.5, 0.0, None), (1.6, None, 70000, None, 1.0, 0.0, None)]
    columns = {name for (name,) in clickhouse.execute("SELECT name FROM system.columns WHERE database = 'MktData' AND table = 'Quotes'")}
    assert 'Venue' not in columns
    assert clickhouse.execute("SELECT count() FROM system.tables WHERE database = 'MktData' AND name = 'Trades'") == [(0,)]
