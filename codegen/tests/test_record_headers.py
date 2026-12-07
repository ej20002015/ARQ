"""Tests for the [record_header] each entity profile reads from its definitions file.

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

ENTITY = '''
[[entities]]
id = 1
name = "E"
name_plural = "Es"
type_string = "E"
members = [ {members} ]
'''

HEADER = '''
[record_header]
comment = "Header."
members = [ {members} ]
'''

SCALAR_MEMBER = '{ id = 1, name = "a", type = "double" }'


def write_definitions(tmp_path: Path, files: dict[str, str]) -> Path:
    defs = tmp_path / 'definitions'
    defs.mkdir()
    (defs / 'types.toml').write_text(TYPES_TOML)
    for name, content in files.items():
        (defs / name).write_text(content)
    return defs


def generator_for(defs: Path, tmp_path: Path) -> gen.CodeGenerator:
    generator = gen.CodeGenerator(defs, REPO_ROOT / 'codegen' / 'templates', tmp_path / 'out',
                                  cache_file=tmp_path / 'cache.json')
    generator.load()
    generator.setup_jinja_environment()
    return generator


def proto_message(proto: str, name: str) -> str:
    body = proto[proto.index(f'message {name}\n'):]
    return body[:body.index('}')]


@pytest.mark.parametrize('kind', ['refdata', 'mktdata'])
def test_record_header_is_required(tmp_path, kind):
    defs = write_definitions(tmp_path, {f'{kind}_entities.toml': ENTITY.replace('{members}', SCALAR_MEMBER)})
    with pytest.raises(gen.CodeGenerationError, match=r"\[record_header\] is missing"):
        generator_for(defs, tmp_path)


def test_record_header_member_ids_are_validated(tmp_path):
    header = HEADER.replace('{members}', '{ id = 1, name = "a", type = "bool" }, { id = 1, name = "b", type = "bool" }')
    defs = write_definitions(tmp_path, {'mktdata_entities.toml': header + ENTITY.replace('{members}', SCALAR_MEMBER)})
    with pytest.raises(gen.CodeGenerationError, match="'RecordHeader' in mktdata_entities.toml: member 'b' uses id 1"):
        generator_for(defs, tmp_path)


def test_entity_members_must_be_scalars(tmp_path):
    header = HEADER.replace('{members}', '{ id = 1, name = "a", type = "bool" }')
    entity = ENTITY.replace('{members}', '{ id = 1, name = "ref", type = "uuid" }')
    defs = write_definitions(tmp_path, {'refdata_entities.toml': header + entity})
    with pytest.raises(gen.CodeGenerationError, match="entity members must be scalars"):
        generator_for(defs, tmp_path)


def test_unknown_definitions_file_is_rejected(tmp_path):
    defs = write_definitions(tmp_path, {'equity_entities.toml': ''})
    with pytest.raises(gen.CodeGenerationError, match="Unknown definitions file equity_entities.toml"):
        generator_for(defs, tmp_path)


def test_record_header_is_rendered_from_its_definition(tmp_path):
    header = HEADER.replace('{members}', '''
    { id = 3, name = "ref",      type = "uuid" },
    { id = 1, name = "isActive", type = "bool", cpp_default = "true" },
    { id = 2, name = "source",   type = "string", optional = true },
''')
    defs = write_definitions(tmp_path, {'mktdata_entities.toml': header + ENTITY.replace('{members}', SCALAR_MEMBER)})
    generator_for(defs, tmp_path).generate_for_kind('mktdata')
    out = tmp_path / 'out'

    proto = (out / 'proto' / 'mktdata_entities.proto').read_text()
    message = proto_message(proto, 'RecordHeader')
    assert re.search(r'^\s*ARQ\.Proto\.ID\.UUID ref = 3;', message, re.MULTILINE)
    assert 'optional bool is_active = 1;' in message
    assert 'optional string source = 2;' in message
    assert 'RecordHeader header = 1;' in proto

    struct = (out / 'ARQLib' / 'ARQMarket' / 'inc' / 'mktdata_entities.h').read_text()
    assert re.search(r'bool\s+isActive = true;', struct)
    assert re.search(r'std::optional<std::string> source;', struct)

    converters = (out / 'ARQLib' / 'ARQProtobuf' / 'src' / 'md_entity_proto_converters.cpp').read_text()
    assert 'ARQ::Proto::toProto( arqRecordHeader.ref, protoRecordHeader->mutable_ref() );' in converters
    assert 'ARQ::Proto::fromProto( protoRecordHeader.ref() )' in converters
    assert 'if( arqRecordHeader.source )' in converters
    assert '"RecordHeader", "is_active"' in converters
    assert '"RecordHeader", "source"' not in converters
