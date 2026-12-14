"""Tests for lock resolution against base locks, revisions and the compatibility report.

Run with: python -m pytest codegen/tests/test_locks.py
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / 'codegen' / 'script'))

import gen  # noqa: E402
import locks  # noqa: E402
from classifier import Change, ChangeClass  # noqa: E402

TYPES_TOML = (REPO_ROOT / 'codegen' / 'definitions' / 'types.toml').read_text()

MKTDATA = '''
[record_header]
members = [ {{ id = 1, name = "id", type = "string" }} ]

[[entities]]
id = 2
name = "{name}"
name_plural = "{name}s"
type_string = "{type_string}"
comment = "{comment}"
members = [
    {{ id = 1, name = "{field}", type = "double" }},
    {{ id = 2, name = "volume", type = "int64", optional = true }},
]
'''


def mktdata(name='EQPrice', field='last', comment='Equity prices.', type_string='EQP'):
    return MKTDATA.format(name=name, field=field, comment=comment, type_string=type_string)


def run(tmp_path: Path, definitions: str, out: str, base_locks=None, base_ref=None) -> gen.CodeGenerator:
    defs = Path(tempfile.mkdtemp(dir=tmp_path, prefix='definitions-'))
    (defs / 'types.toml').write_text(TYPES_TOML)
    (defs / 'mktdata_entities.toml').write_text(definitions)
    out_dir = tmp_path / out
    out_dir.mkdir(exist_ok=True)
    generator = gen.CodeGenerator(defs, REPO_ROOT / 'codegen' / 'templates', out_dir,
                                  cache_file=tmp_path / f'cache-{out}.json',
                                  base_ref=base_ref, base_locks=base_locks)
    generator.load()
    generator.setup_jinja_environment()
    generator.generate_all()
    return generator


@pytest.fixture
def classify_as(monkeypatch):
    """Replace classify() for changed messages, so these tests don't depend on its rules."""
    def install(change_class):
        def fake(base, resolved):
            if base is None:
                return [Change(ChangeClass.SAFE, 'new message')]
            return [] if base == resolved else [Change(change_class, 'changed')]
        monkeypatch.setattr(gen, 'classify', fake)
    return install


def lock_path(root: Path, name: str) -> Path:
    return root / locks.entity_lock_path('mktdata', name)


def read_lock(root: Path, name: str) -> dict:
    return locks.loads(lock_path(root, name).read_text(encoding='utf-8'))


def test_locks_round_trip(tmp_path):
    run(tmp_path, mktdata(), 'out')
    for path in (tmp_path / 'out' / locks.LOCKS_DIR).rglob('*.lock.toml'):
        text = path.read_text(encoding='utf-8')
        assert locks.dumps(locks.loads(text)) == text


def test_every_message_starts_at_revision_1(tmp_path):
    generator = run(tmp_path, mktdata(), 'out')
    assert {r.name: r.resolved['revision'] for r in generator.results} == {
        'EQPrice': 1, 'RecordHeader': 1, '{Entity}Record': 1, '{Entity}RecordMessage': 1,
    }


def test_rename_pins_physical_names_and_moves_the_lock(tmp_path, classify_as):
    classify_as(ChangeClass.SAFE)
    run(tmp_path, mktdata(), 'base')
    base = locks.read_lock_tree(tmp_path / 'base')
    shutil.copytree(tmp_path / 'base' / locks.LOCKS_DIR, tmp_path / 'out' / locks.LOCKS_DIR)

    run(tmp_path, mktdata(name='EquityPrice', field='lastTradePrice'), 'out', base_locks=base)

    out = tmp_path / 'out'
    assert not lock_path(out, 'EQPrice').exists()
    lock = read_lock(out, 'EquityPrice')
    assert lock['physical']['table'] == 'MktData.EQPrices'
    assert lock['physical']['observation_topic_resource'] == 'arq-mktdata-observations-eqprice'
    assert lock['fields'][0]['name'] == 'lastTradePrice'
    assert lock['fields'][0]['column'] == 'Last'

    schema = (out / 'infra' / 'clickhouse' / 'mktdata_dbschema.sql').read_text()
    assert 'CREATE TABLE IF NOT EXISTS MktData.EQPrices' in schema
    assert '`Last` Float64' in schema


@pytest.mark.parametrize('change_class, revision', [
    (ChangeClass.SAFE, 2),
    (ChangeClass.CUTOVER, 2),
    (ChangeClass.COSMETIC, 1),
])
def test_revision_bumps_once_per_branch_for_schema_changes(tmp_path, classify_as, change_class, revision):
    classify_as(change_class)
    run(tmp_path, mktdata(), 'base')
    base = locks.read_lock_tree(tmp_path / 'base')

    run(tmp_path, mktdata(comment='Changed.'), 'out', base_locks=base)
    assert read_lock(tmp_path / 'out', 'EQPrice')['revision'] == revision

    run(tmp_path, mktdata(comment='Changed again.'), 'again', base_locks=base)
    assert read_lock(tmp_path / 'again', 'EQPrice')['revision'] == revision


def test_rejected_change_fails_without_writing_locks(tmp_path, classify_as):
    classify_as(ChangeClass.REJECTED)
    run(tmp_path, mktdata(), 'base')
    base = locks.read_lock_tree(tmp_path / 'base')

    with pytest.raises(gen.CodeGenerationError, match='Rejected schema changes to EQPrice'):
        run(tmp_path, mktdata(comment='Changed.'), 'out', base_locks=base)
    assert not (tmp_path / 'out' / locks.LOCKS_DIR).exists()
    assert 'REJECTED changes (EQPrice)' in (tmp_path / 'out' / gen.REPORT_PATH).read_text()


def test_cutover_is_summarised_in_the_report(tmp_path, classify_as):
    classify_as(ChangeClass.CUTOVER)
    run(tmp_path, mktdata(), 'base')
    base = locks.read_lock_tree(tmp_path / 'base')

    run(tmp_path, mktdata(comment='Changed.'), 'out', base_locks=base)
    report = (tmp_path / 'out' / gen.REPORT_PATH).read_text()
    assert '## `mktdata/EQPrice` (r1 -> r2)' in report
    assert '**Release summary:** CUTOVER required (EQPrice).' in report


def test_type_string_is_permanent(tmp_path):
    run(tmp_path, mktdata(), 'base')
    base = locks.read_lock_tree(tmp_path / 'base')
    with pytest.raises(gen.CodeGenerationError, match="changes type_string from 'EQP'"):
        run(tmp_path, mktdata(type_string='EQX'), 'out', base_locks=base)


@pytest.mark.parametrize('attribute, error', [
    ('status = "obsolete"', "unknown status 'obsolete'"),
    ('optional = true, default = 0.0', "is optional, so it can't have a default"),
    ('default = "x"', "has default 'x', which isn't a valid double"),
    ('default = inf', "which isn't a valid double"),
])
def test_invalid_status_and_default_are_rejected(tmp_path, attribute, error):
    definitions = mktdata().replace('type = "double" }', f'type = "double", {attribute} }}')
    with pytest.raises(gen.CodeGenerationError, match=error):
        run(tmp_path, definitions, 'out')


def test_default_needs_a_type_with_literals(tmp_path):
    definitions = mktdata().replace('type = "double" }', 'type = "datetime", default = 0 }')
    with pytest.raises(gen.CodeGenerationError, match="doesn't support defaults"):
        run(tmp_path, definitions, 'out')


def test_legacy_entity_is_rejected(tmp_path):
    definitions = mktdata(comment='Equity prices."\nstatus = "legacy')
    with pytest.raises(gen.CodeGenerationError, match="can't have status 'legacy'"):
        run(tmp_path, definitions, 'out')


def test_legacy_header_member_is_rejected(tmp_path):
    definitions = mktdata().replace('type = "string" }', 'type = "string", status = "legacy" }', 1)
    with pytest.raises(gen.CodeGenerationError, match="can't have status 'legacy'"):
        run(tmp_path, definitions, 'out')


def test_statuses_defaults_and_notes_are_locked(tmp_path):
    definitions = mktdata().replace('type = "int64", optional = true }',
                                    'type = "int64", optional = true, status = "retired", note = "Unused." }')
    definitions = definitions.replace('type = "double" }', 'type = "double", default = 1.5 }')
    run(tmp_path, definitions, 'out')
    fields = {f['name']: f for f in read_lock(tmp_path / 'out', 'EQPrice')['fields']}
    assert fields['volume']['status'] == 'retired'
    assert fields['volume']['note'] == 'Unused.'
    assert fields['last']['default'] == 1.5


def test_legacy_struct_is_named_after_the_entity_revision(tmp_path, classify_as):
    classify_as(ChangeClass.SAFE)
    legacy = mktdata().replace('optional = true }', 'optional = true, status = "legacy" }')
    run(tmp_path, legacy, 'base')
    upcasters = tmp_path / 'base' / 'ARQLib' / 'ARQMarket' / 'inc' / 'mktdata_upcasters.h'
    assert 'void upcast( EQPrice& current, Legacy::EQPriceLegacyFieldsR1 legacy );' in upcasters.read_text()
    base = locks.read_lock_tree(tmp_path / 'base')

    run(tmp_path, legacy.replace('Equity prices.', 'Changed.'), 'out', base_locks=base)
    upcasters = tmp_path / 'out' / 'ARQLib' / 'ARQMarket' / 'inc' / 'mktdata_upcasters.h'
    assert 'void upcast( EQPrice& current, Legacy::EQPriceLegacyFieldsR2 legacy );' in upcasters.read_text()


def test_base_locks_come_from_the_merge_base(tmp_path, classify_as):
    classify_as(ChangeClass.SAFE)
    repo = tmp_path / 'repo'
    repo.mkdir()

    def git(*args):
        subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True)

    git('init', '-b', 'master')
    git('config', 'user.email', 'test@example.com')
    git('config', 'user.name', 'Test')
    run(tmp_path, mktdata(), 'repo')
    git('add', '.')
    git('commit', '-m', 'base')
    git('checkout', '-b', 'feature')

    run(tmp_path, mktdata(comment='Changed.'), 'repo', base_ref='master')
    assert read_lock(repo, 'EQPrice')['revision'] == 2
    assert 'Compared against: master at ' in (repo / gen.REPORT_PATH).read_text()

    with pytest.raises(gen.CodeGenerationError, match="Can't find the merge-base"):
        run(tmp_path, mktdata(), 'repo', base_ref='no-such-ref')
