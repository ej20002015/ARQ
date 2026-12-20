"""Classifies the difference between a message's base lock and its newly resolved lock
(docs/design/schema-evolution.md section 6).

A lock is the dict described in locks.py. `base` is the lock on the merge-base with master and
`resolved` the lock resolved from the current definitions; either may be None, for a message that
is new or that has disappeared from the definitions. Both carry the base revision, so a message
with no changes has `base == resolved`.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

DESIGN = 'docs/design/schema-evolution.md'


class ChangeClass(Enum):
    COSMETIC = 'cosmetic'
    SAFE = 'safe'
    SAFE_TWO_RELEASES = 'safe, 2 releases'
    CUTOVER = 'cutover'
    REJECTED = 'rejected'


SEVERITY = list(ChangeClass)


@dataclass(frozen=True)
class Change:
    change_class: ChangeClass
    description: str
    actions: Tuple[str, ...] = ()


# Type alias changes that keep the wire type and only widen the range a reader accepts.
WIDENINGS = {('uint8', 'uint32')}

COSMETIC_FIELD_KEYS = ('comment', 'note', 'index_type', 'format', 'ui_read_only', 'cpp_default')
TYPE_KEYS = ('type', 'cpp_type', 'sql_type')


def classify(base: Optional[Dict[str, Any]], resolved: Optional[Dict[str, Any]]) -> List[Change]:
    if base is None:
        return [Change(ChangeClass.SAFE, 'new message')]
    if base == resolved:
        return []
    if resolved is None:
        return [Change(ChangeClass.REJECTED, 'removed from the definitions',
                       ("Set status = \"retired\" instead of deleting it.",))]
    return _message_changes(base, resolved) + _field_changes(base, resolved)


def _message_changes(base: Dict[str, Any], resolved: Dict[str, Any]) -> List[Change]:
    changes = []

    status_change = _status_change('message', base, resolved, retirable=True)
    if status_change:
        changes.append(status_change)

    if base.get('key') != resolved.get('key'):
        changes.append(Change(ChangeClass.REJECTED, f"key changes from {base.get('key')!r} to {resolved.get('key')!r}",
                              (f"A key change needs a new lineage ({DESIGN}#64-new-lineage-key-identity-and-structural-changes).",)))

    renamed = [key for key in ('name', 'name_plural') if base.get(key) != resolved.get(key)]
    if renamed:
        changes.append(Change(ChangeClass.SAFE, 'renamed ' + ', '.join(
            f"{key} '{base.get(key)}' -> '{resolved.get(key)}'" for key in renamed),
            ('Storage, topics and type_string stay pinned. HTTP/JSON consumers of the name are affected.',)))

    base_physical, physical = base.get('physical', {}), resolved.get('physical', {})
    moved = [key for key in base_physical if physical.get(key) != base_physical[key]]
    if moved:
        changes.append(Change(ChangeClass.REJECTED, f"physical names change: {', '.join(moved)}",
                              ('Physical names are permanent. Regenerate the lock instead of editing it.',)))
    elif physical != base_physical:
        changes.append(Change(ChangeClass.COSMETIC, 'records new physical names'))

    cosmetic = [key for key in ('comment', 'note') if base.get(key) != resolved.get(key)]
    if cosmetic:
        changes.append(Change(ChangeClass.COSMETIC, f"{' and '.join(cosmetic)} changed"))

    return changes


def _field_changes(base: Dict[str, Any], resolved: Dict[str, Any]) -> List[Change]:
    base_fields = {f['id']: f for f in base['fields']}
    fields = {f['id']: f for f in resolved['fields']}
    changes = []

    for field_id, base_field in base_fields.items():
        if field_id not in fields:
            changes.append(Change(ChangeClass.REJECTED, f"{_label(base_field)} deleted",
                                  ("Set status = \"retired\" instead of deleting the member.",)))

    for field_id, field in fields.items():
        base_field = base_fields.get(field_id)
        if base_field is None:
            changes.append(_added_field(field, base_fields.values()))
        elif base_field != field:
            changes.append(_changed_field(base_field, field))
    return changes


def _added_field(field: Dict[str, Any], base_fields) -> Change:
    label = _label(field)
    for base_field in base_fields:
        if base_field['status'] == 'retired' and base_field['name'] == field['name']:
            return Change(ChangeClass.REJECTED, f"{label} reuses the name of retired field {base_field['id']}",
                          ('Names of retired fields are reserved. Choose another name.',))
        if field.get('column') and base_field.get('column') == field['column']:
            return Change(ChangeClass.REJECTED, f"{label} reuses column '{field['column']}' of field {base_field['id']}",
                          ('Columns are never reused. Choose another name.',))
    if field['status'] in ('legacy', 'retired'):
        return Change(ChangeClass.REJECTED, f"{label} added with status '{field['status']}'",
                      ('A new field starts active or deprecated.',))
    if not field['optional'] and 'default' not in field:
        return Change(ChangeClass.REJECTED, f"{label} added as non-optional without a default",
                      ('Add optional = true or a default, so readers can cope with older records.',))
    presence = 'optional' if field['optional'] else f"default {field['default']!r}"
    return Change(ChangeClass.SAFE, f"{label} added ({presence})",
                  ('Rolling deploy. Its column is added pre-deploy.',))


def _changed_field(base: Dict[str, Any], field: Dict[str, Any]) -> Change:
    label = _label(base)
    if base['status'] == 'retired':
        return Change(ChangeClass.REJECTED, f"{label} is retired but has changed",
                      ('Retired ids are reserved forever. Add a new field with a new id.',))

    found: List[Change] = []

    if base.get('proto_type') != field.get('proto_type') or base.get('is_message_type') != field.get('is_message_type'):
        found.append(Change(ChangeClass.REJECTED, f"wire type changes from {base.get('proto_type')} to {field.get('proto_type')}",
                            ('Ids and wire types are permanent. Add a new field, mark this one legacy and implement upcast().',)))
    elif base.get('type') != field.get('type'):
        if (base.get('type'), field.get('type')) in WIDENINGS:
            found.append(Change(ChangeClass.SAFE_TWO_RELEASES, f"type widened from {base['type']} to {field['type']}",
                                ("Don't write values outside the old range until the next release: N-1 readers silently truncate them.",
                                 'Its column is modified pre-deploy; ClickHouse rewrites the parts of large tables.')))
        else:
            found.append(Change(ChangeClass.REJECTED, f"type changes from {base.get('type')} to {field.get('type')}",
                                ('Only widening within the same wire type is allowed in place. Add a new field instead.',)))
    elif any(base.get(key) != field.get(key) for key in TYPE_KEYS):
        found.append(Change(ChangeClass.REJECTED, f"type alias '{base.get('type')}' now resolves differently",
                            ('Type aliases in types.toml are permanent. Add a new alias and a new field.',)))

    if base.get('column') != field.get('column'):
        found.append(Change(ChangeClass.REJECTED, f"column changes from '{base.get('column')}' to '{field.get('column')}'",
                            ('Columns are pinned. Regenerate the lock instead of editing it.',)))

    if base.get('primary_key') != field.get('primary_key'):
        found.append(Change(ChangeClass.REJECTED, 'primary key changes',
                            (f"A key change needs a new lineage ({DESIGN}#64-new-lineage-key-identity-and-structural-changes).",)))

    if base['optional'] and not field['optional']:
        found.append(Change(ChangeClass.REJECTED, 'becomes non-optional',
                            ('Older records and N-1 writers may leave it absent. Keep it optional.',)))
    elif not base['optional'] and field['optional']:
        found.append(Change(ChangeClass.SAFE_TWO_RELEASES, 'becomes optional',
                            ('Keep writing it until the next release: N-1 readers still require it.',)))

    if base.get('default') != field.get('default'):
        found.append(Change(ChangeClass.SAFE, f"default changes from {base.get('default')!r} to {field.get('default')!r}",
                            ('Only affects records from writers that never set it; they now read the new default.',)))

    status_change = _status_change('field', base, field, retirable=base['optional'] or 'default' in base)
    if status_change:
        found.append(status_change)

    if base['name'] != field['name']:
        found.append(Change(ChangeClass.SAFE, f"renamed to '{field['name']}'",
                            ('No data change. HTTP/JSON consumers of this name are affected.',)))

    cosmetic = [key for key in COSMETIC_FIELD_KEYS if base.get(key) != field.get(key)]
    if cosmetic:
        found.append(Change(ChangeClass.COSMETIC, f"{', '.join(cosmetic)} changed"))

    known = {'id', 'name', 'status', 'optional', 'default', 'column', 'primary_key', 'proto_type',
             'is_message_type', *TYPE_KEYS, *COSMETIC_FIELD_KEYS}
    unknown = sorted(key for key in {*base, *field} - known if base.get(key) != field.get(key))
    if unknown:
        found.append(Change(ChangeClass.REJECTED, f"unclassified change to {', '.join(unknown)}",
                            ('Teach codegen/script/classifier.py about this attribute.',)))

    return Change(max((c.change_class for c in found), key=SEVERITY.index),
                  f"{label} " + '; '.join(c.description for c in found),
                  tuple(action for c in found for action in c.actions))


def _status_change(what: str, base: Dict[str, Any], resolved: Dict[str, Any], retirable: bool) -> Optional[Change]:
    old, new = base['status'], resolved['status']
    if old == new:
        return None
    if old == 'retired':
        return Change(ChangeClass.REJECTED, f"status changes from retired to {new}",
                      ('Retired ids are reserved forever. Add a new one instead.',))
    if new == 'retired':
        if not retirable:
            return Change(ChangeClass.REJECTED, 'retired while non-optional',
                          ('First release: status = "deprecated" with optional = true or a default. Retire it in a later release.',))
        return Change(ChangeClass.SAFE, 'retired',
                      ('DESTRUCTIVE: its data is dropped post-deploy and no longer readable. Use legacy to keep it.',))
    if new == 'legacy':
        return Change(ChangeClass.CUTOVER, 'becomes legacy',
                      ('Implement upcast() for it.',
                       f"Deploy: coordinated cutover ({DESIGN}#82-cutover-changes)."))
    if old == 'legacy':
        return Change(ChangeClass.REJECTED, f"status changes from legacy to {new}",
                      ('Legacy data is decode-only. Add a new field instead.',))
    if new == 'deprecated':
        return Change(ChangeClass.SAFE, 'deprecated', ('Callers get deprecation warnings.',))
    return Change(ChangeClass.SAFE, f"status changes from {old} to {new}")


def _label(field: Dict[str, Any]) -> str:
    return f"field {field['id']} '{field['name']}'"
