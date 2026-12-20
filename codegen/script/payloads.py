"""Seed cases for the payload regression tests (tools/payload_regression).

When a message reaches a revision with no case directory yet, `full` (every field set) and `minimal` (every
optional field absent) are written there as `.expected.json` files: pending cases that `bld.sh pl write` turns
into `.bin` files. An existing directory is never touched, so seeds can be edited before they are frozen."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

PAYLOADS_DIR = Path('tools/payload_regression/etc/payloads')
EXPECTED_SUFFIX = '.expected.json'
ENTITY_PLACEHOLDER = '{Entity}'

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def sample_value(field: Dict[str, Any]) -> Any:
    """A deterministic value derived from the field's type and id (not its name, apart from strings),
    different from the type's default."""
    field_id, field_type = field['id'], field['type']
    if field_type == 'string':
        return f"{field['name']}-{field_id}"
    if field_type == 'double':
        return field_id + 0.25
    if field_type == 'bool':
        return field.get('default') is not True
    if field_type == 'uint8':
        return (field_id * 7) % 256
    if field_type == 'uint32':
        return field_id * 100000 + 7
    if field_type == 'int32':
        return -(field_id * 100000 + 7)
    if field_type == 'int64':
        return -(field_id * 1000000000000 + 7)
    if field_type == 'datetime':
        moment = _EPOCH + timedelta(microseconds=1700000000000000 + field_id * 1000001)
        return moment.strftime('%Y-%m-%dT%H:%M:%S.%fZ')
    if field_type == 'uuid':
        return f"00000000-0000-7000-8000-{field_id:012x}"
    raise ValueError(f"No payload sample value for type '{field_type}' (field {field['name']})")


def _live_fields(lock: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [f for f in lock['fields'] if f['status'] in ('active', 'deprecated')]


def message_sample(lock: Dict[str, Any], full: bool) -> Dict[str, Any]:
    return {f['name']: sample_value(f) if full or not f['optional'] else None for f in _live_fields(lock)}


class _Sample:
    """One wrapper's sample, and every revision its bytes depend on."""

    def __init__(self, header: Dict[str, Any], entity: Dict[str, Any], wrappers: Dict[str, Dict[str, Any]]):
        self.header, self.entity, self.wrappers = header, entity, wrappers
        self.uses_entity = self.uses_header = False
        self.wrapper_revisions: List[int] = []

    def build(self, wrapper: Dict[str, Any], full: bool) -> Dict[str, Any]:
        value = {}
        for field in _live_fields(wrapper):
            proto_type = field['proto_type'].split('.')[-1]
            if proto_type == ENTITY_PLACEHOLDER:
                self.uses_entity = True
                key = 'data' if field['name'] == ENTITY_PLACEHOLDER else field['name']
                value[key] = message_sample(self.entity, full)
            elif proto_type == self.header['name']:
                self.uses_header = True
                value[field['name']] = message_sample(self.header, full)
            elif proto_type in self.wrappers:
                value[field['name']] = self.build(self.wrappers[proto_type], full)
            else:
                value[field['name']] = sample_value(field) if full or not field['optional'] else None
        self.wrapper_revisions.append(wrapper['revision'])
        return value

    def revision_dir(self) -> str:
        parts = []
        if self.uses_entity:
            parts.append(f"r{self.entity['revision']}")
        if self.uses_header:
            parts.append(f"h{self.header['revision']}")
        parts.append('w' + '-'.join(str(r) for r in self.wrapper_revisions))
        return '_'.join(parts)


def write_seeds(output_dir: Path, kind: str, header: Dict[str, Any], entities: List[Dict[str, Any]],
                wrappers: List[Dict[str, Any]]) -> List[Path]:
    """Writes the seeds of every (entity, wrapper) whose current revision has no case directory.
    Returns the directories written."""
    wrappers_by_name = {w['name']: w for w in wrappers}
    written = []
    for entity in entities:
        if entity['status'] == 'retired':
            continue
        for wrapper in wrappers:
            cases: Dict[str, Dict[str, Any]] = {}
            revision: Optional[str] = None
            for name, full in (('full', True), ('minimal', False)):
                sample = _Sample(header, entity, wrappers_by_name)
                value = sample.build(wrapper, full)
                revision = sample.revision_dir()
                if value not in cases.values():
                    cases[name] = value

            message_dir = wrapper['name'].replace(ENTITY_PLACEHOLDER, '')
            case_dir = output_dir / PAYLOADS_DIR / kind / entity['name'] / message_dir / revision
            if case_dir.exists():
                continue
            case_dir.mkdir(parents=True)
            for name, value in cases.items():
                with open(case_dir / f'{name}{EXPECTED_SUFFIX}', 'w', encoding='utf-8', newline='\n') as f:
                    f.write(json.dumps(value, indent=2, ensure_ascii=False) + '\n')
            written.append(case_dir)
    return written
