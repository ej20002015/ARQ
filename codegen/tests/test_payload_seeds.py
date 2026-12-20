"""Tests for the payload regression seeds `bld.sh cg` writes for new message revisions.

Run with: python -m pytest codegen/tests
"""

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / 'codegen' / 'script'))

import payloads  # noqa: E402


def field(id, name, type=None, optional=False, status='active', proto_type=None, **extra):
    return {'id': id, 'name': name, 'type': type, 'optional': optional, 'status': status,
            'proto_type': proto_type or type, **extra}


HEADER = {'name': 'RecordHeader', 'revision': 2, 'status': 'active', 'fields': [
    field(1, 'uuid', 'uuid'),
    field(2, 'isActive', 'bool', default=True),
    field(3, 'lastUpdatedTs', 'datetime'),
]}

ENTITY = {'name': 'User', 'revision': 3, 'status': 'active', 'fields': [
    field(1, 'userID', 'string'),
    field(2, 'desk', 'string', optional=True),
    field(3, 'old', 'string', status='legacy'),
]}

RECORD = {'name': '{Entity}Record', 'revision': 1, 'status': 'active', 'fields': [
    field(1, 'header', proto_type='RecordHeader'),
    field(2, 'data', proto_type='{Entity}'),
]}

UPSERT = {'name': 'Upsert{Entity}', 'revision': 4, 'status': 'active', 'fields': [
    field(1, 'targetUUID', 'uuid', proto_type='ARQ.Proto.ID.UUID'),
    field(2, '{Entity}', proto_type='ARQ.Proto.RD.{Entity}'),
]}

MESSAGE = {'name': '{Entity}RecordMessage', 'revision': 5, 'status': 'active', 'fields': [
    field(1, 'record', proto_type='{Entity}Record'),
    field(2, 'mktName', 'string'),
]}

DEACTIVATE = {'name': 'Deactivate{Entity}', 'revision': 6, 'status': 'active', 'fields': [
    field(1, 'targetUUID', 'uuid', proto_type='ARQ.Proto.ID.UUID'),
]}


def seed(out: Path, entities=(ENTITY,), wrappers=(RECORD, UPSERT, MESSAGE, DEACTIVATE)):
    return payloads.write_seeds(out, 'refdata', HEADER, list(entities), list(wrappers))


def case_dir(out: Path, message: str, revision: str) -> Path:
    return out / payloads.PAYLOADS_DIR / 'refdata' / 'User' / message / revision


def read(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def test_revision_directories_name_every_revision_the_bytes_depend_on(tmp_path):
    written = {p.relative_to(tmp_path / payloads.PAYLOADS_DIR).as_posix() for p in seed(tmp_path)}
    assert written == {
        'refdata/User/Record/r3_h2_w1',
        'refdata/User/Upsert/r3_w4',
        'refdata/User/RecordMessage/r3_h2_w1-5',
        'refdata/User/Deactivate/w6',
    }


def test_full_sets_every_field_and_minimal_leaves_optionals_null(tmp_path):
    seed(tmp_path)
    directory = case_dir(tmp_path, 'Record', 'r3_h2_w1')
    assert read(directory / 'full.expected.json') == {
        'header': {'uuid': '00000000-0000-7000-8000-000000000001', 'isActive': False,
                   'lastUpdatedTs': '2023-11-14T22:13:23.000003Z'},
        'data': {'userID': 'userID-1', 'desk': 'desk-2'},
    }
    assert read(directory / 'minimal.expected.json')['data'] == {'userID': 'userID-1', 'desk': None}


def test_entity_field_of_a_command_is_data_and_nested_wrappers_are_built(tmp_path):
    seed(tmp_path)
    assert 'data' in read(case_dir(tmp_path, 'Upsert', 'r3_w4') / 'full.expected.json')
    message = read(case_dir(tmp_path, 'RecordMessage', 'r3_h2_w1-5') / 'full.expected.json')
    assert list(message) == ['record', 'mktName']
    assert list(message['record']) == ['header', 'data']


def test_minimal_is_left_out_when_it_equals_full(tmp_path):
    seed(tmp_path)
    assert sorted(p.name for p in case_dir(tmp_path, 'Deactivate', 'w6').iterdir()) == ['full.expected.json']


def test_existing_directories_are_never_touched(tmp_path):
    seed(tmp_path)
    edited = case_dir(tmp_path, 'Record', 'r3_h2_w1') / 'full.expected.json'
    edited.write_text('{"edited": true}\n', encoding='utf-8')
    assert seed(tmp_path) == []
    assert read(edited) == {'edited': True}


def test_retired_entities_get_no_seeds(tmp_path):
    assert seed(tmp_path, entities=[{**ENTITY, 'status': 'retired'}]) == []


@pytest.mark.parametrize('type_name, expected', [
    ('string', 'f-7'), ('double', 7.25), ('bool', True), ('uint8', 49), ('uint32', 700007),
    ('int32', -700007), ('int64', -7000000000007), ('uuid', '00000000-0000-7000-8000-000000000007'),
    ('datetime', '2023-11-14T22:13:27.000007Z'),
])
def test_sample_values_are_derived_from_type_and_id(type_name, expected):
    assert payloads.sample_value(field(7, 'f', type_name)) == expected


def test_an_unknown_type_is_an_error():
    with pytest.raises(ValueError, match='No payload sample value'):
        payloads.sample_value(field(1, 'f', 'decimal128'))
