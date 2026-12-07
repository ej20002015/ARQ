"""Tests for permanent entity and member ids in the codegen definitions.

Run with: python -m pytest codegen/tests
"""

import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / 'codegen' / 'script'))

import gen  # noqa: E402

TYPES_TOML = (REPO_ROOT / 'codegen' / 'definitions' / 'types.toml').read_text()


def write_definitions(tmp_path: Path, kind: str, entities_toml: str) -> Path:
    defs = tmp_path / 'definitions'
    defs.mkdir()
    (defs / 'types.toml').write_text(TYPES_TOML)
    (defs / f'{kind}_entities.toml').write_text(entities_toml)
    return defs


def load(defs: Path, tmp_path: Path) -> gen.CodeGenerator:
    generator = gen.CodeGenerator(defs, REPO_ROOT / 'codegen' / 'templates', tmp_path / 'out',
                                  cache_file=tmp_path / 'cache.json')
    generator.load_types_definition()
    generator.load_entity_definitions()
    return generator


def entity(entity_id='1', members='{ id = 1, name = "a", type = "double" }', name='E'):
    id_line = f'id = {entity_id}\n' if entity_id is not None else ''
    return f'''
[[entities]]
{id_line}name = "{name}"
name_plural = "{name}s"
type_string = "{name}"
members = [ {members} ]
'''


def test_valid_definitions_load(tmp_path):
    defs = write_definitions(tmp_path, 'mktdata', entity() + entity('2', name='F'))
    generator = load(defs, tmp_path)
    assert [e.data['id'] for e in generator.entities_by_type['mktdata']] == [1, 2]


@pytest.mark.parametrize('members, message', [
    ('{ name = "a", type = "double" }', "missing its permanent 'id'"),
    ('{ id = "1", name = "a", type = "double" }', 'non-integer id'),
    ('{ id = true, name = "a", type = "double" }', 'non-integer id'),
    ('{ id = 0, name = "a", type = "double" }', 'must be between 1'),
    ('{ id = 536870912, name = "a", type = "double" }', 'must be between 1'),
    ('{ id = 19000, name = "a", type = "double" }', 'reserved by Protobuf'),
    ('{ id = 1, name = "a", type = "double" }, { id = 1, name = "b", type = "double" }',
     "uses id 1, already used by 'a'"),
])
def test_invalid_member_ids_are_rejected(tmp_path, members, message):
    defs = write_definitions(tmp_path, 'refdata', entity(members=members))
    with pytest.raises(gen.CodeGenerationError, match=re.escape(message)):
        load(defs, tmp_path)


def test_missing_entity_id_is_rejected(tmp_path):
    defs = write_definitions(tmp_path, 'mktdata', entity(entity_id=None))
    with pytest.raises(gen.CodeGenerationError, match="missing its permanent 'id'"):
        load(defs, tmp_path)


def test_duplicate_entity_ids_are_rejected(tmp_path):
    defs = write_definitions(tmp_path, 'mktdata', entity('1') + entity('1', name='F'))
    with pytest.raises(gen.CodeGenerationError, match="entity 'F' uses id 1, already used by 'E'"):
        load(defs, tmp_path)


def test_proto_field_numbers_come_from_ids_not_declaration_order(tmp_path):
    members = ('{ id = 3, name = "ask", type = "double" }, '
               '{ id = 1, name = "mid", type = "double" }, '
               '{ id = 2, name = "bid", type = "double", optional = true }')
    defs = write_definitions(tmp_path, 'mktdata', entity('7', members=members, name='Quote'))
    generator = load(defs, tmp_path)
    generator.setup_jinja_environment()
    generator.generate_for_entity_type('mktdata')

    proto = (tmp_path / 'out' / 'proto' / 'mktdata_entities.proto').read_text()
    message = proto[proto.index('message Quote '):]
    message = message[:message.index('}')]
    fields = re.findall(r'^\s*(optional )?double (\w+) = (\d+);', message, re.MULTILINE)
    # Emitted in id order, every scalar with explicit presence
    assert [(opt, name, int(num)) for opt, name, num in fields] == [
        ('optional ', 'mid', 1), ('optional ', 'bid', 2), ('optional ', 'ask', 3)]
    assert re.search(r'repeated QuoteRecord quotes = 7;', proto)


def test_refdata_entity_message_has_no_inline_uuid(tmp_path):
    defs = write_definitions(tmp_path, 'refdata', entity(members='{ id = 1, name = "code", type = "string" }'))
    generator = load(defs, tmp_path)
    generator.setup_jinja_environment()
    generator.generate_for_entity_type('refdata')

    proto = (tmp_path / 'out' / 'proto' / 'refdata_entities.proto').read_text()
    message = proto[proto.index('message E '):]
    message = message[:message.index('}')]
    assert 'uuid' not in message
    assert 'optional string code = 1;' in message
