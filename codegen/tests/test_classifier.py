"""Classifier tests: one per row of the change catalogue (docs/design/schema-evolution.md section 6).

Run with: python -m pytest codegen/tests/test_classifier.py
"""

import copy
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / 'codegen' / 'script'))

from classifier import ChangeClass, classify  # noqa: E402

COSMETIC = ChangeClass.COSMETIC
SAFE = ChangeClass.SAFE
SAFE_TWO_RELEASES = ChangeClass.SAFE_TWO_RELEASES
CUTOVER = ChangeClass.CUTOVER
REJECTED = ChangeClass.REJECTED

TYPES = {
    'double': ('double', 'double', 'Float64', 'Decimal'),
    'int64':  ('int64', 'int64_t', 'Int64', 'Integer'),
    'uint8':  ('uint32', 'uint8_t', 'UInt8', 'Integer'),
    'uint32': ('uint32', 'uint32_t', 'UInt32', 'Integer'),
    'string': ('string', 'std::string', 'String', 'String'),
}


def field(id, name, type='double', optional=False, status='active', **extra):
    proto_type, cpp_type, sql_type, fmt = TYPES[type]
    return {
        'id': id, 'name': name, 'status': status, 'type': type, 'proto_type': proto_type,
        'is_message_type': False, 'cpp_type': cpp_type, 'sql_type': sql_type, 'optional': optional,
        'column': name[0].upper() + name[1:], 'format': fmt, 'ui_read_only': False, **extra,
    }


def eq_price(*extra_fields):
    return {
        'kind': 'mktdata', 'name': 'EQPrice', 'id': 2, 'revision': 3, 'status': 'active',
        'name_plural': 'EQPrices', 'comment': 'Pricing information for an equity.',
        'physical': {
            'table': 'MktData.EQPrices', 'type_string': 'EQP',
            'observation_topic': 'ARQ.MktData.Observations.EQP', 'current_topic': 'ARQ.MktData.Current.EQP',
        },
        'fields': [
            field(1, 'last'),
            field(6, 'volume', 'int64'),
            field(7, 'vwap', optional=True),
            *extra_fields,
        ],
    }


def edited(lock, field_id=None, **changes):
    """A copy of `lock` with `changes` applied to the field `field_id`, or to the message."""
    copied = copy.deepcopy(lock)
    target = next(f for f in copied['fields'] if f['id'] == field_id) if field_id else copied
    target.update(changes)
    return copied


def without_field(lock, field_id):
    copied = copy.deepcopy(lock)
    copied['fields'] = [f for f in copied['fields'] if f['id'] != field_id]
    return copied


def with_fields(lock, *fields):
    copied = copy.deepcopy(lock)
    copied['fields'].extend(fields)
    return copied


def classes(changes):
    return {change.change_class for change in changes}


def assert_classified(base, resolved, *expected):
    changes = classify(base, resolved)
    assert classes(changes) == set(expected), changes
    for change in changes:
        assert change.description, change
    return changes


# --- Messages -------------------------------------------------------------------------------------

def test_new_message_is_safe():
    assert_classified(None, eq_price(), SAFE)


def test_unchanged_message_has_no_changes():
    assert classify(eq_price(), eq_price()) == []


def test_rename_entity_is_safe():
    assert_classified(eq_price(), edited(eq_price(), name='EquityPrice', name_plural='EquityPrices'), SAFE)


def test_entity_comment_change_is_cosmetic():
    assert_classified(eq_price(), edited(eq_price(), comment='Equity prices.'), COSMETIC)


def test_deprecate_entity_is_safe():
    assert_classified(eq_price(), edited(eq_price(), status='deprecated'), SAFE)


def test_retire_entity_is_safe():
    deprecated = edited(eq_price(), status='deprecated')
    assert_classified(deprecated, edited(deprecated, status='retired'), SAFE)


def test_entity_removed_from_definitions_is_rejected():
    assert_classified(eq_price(), None, REJECTED)


def test_key_change_is_rejected_as_new_lineage():
    base = edited(eq_price(), key='last')
    assert_classified(base, edited(base, key='vwap'), REJECTED)


# --- Fields ---------------------------------------------------------------------------------------

def test_add_optional_field_is_safe():
    assert_classified(eq_price(), with_fields(eq_price(), field(8, 'open', optional=True)), SAFE)


def test_add_non_optional_field_with_default_is_safe():
    assert_classified(eq_price(), with_fields(eq_price(), field(8, 'open', default=0.0)), SAFE)


def test_add_non_optional_field_without_default_is_rejected():
    assert_classified(eq_price(), with_fields(eq_price(), field(8, 'open')), REJECTED)


def test_rename_field_is_safe():
    assert_classified(eq_price(), edited(eq_price(), 1, name='lastTradePrice'), SAFE)


@pytest.mark.parametrize('changes', [
    {'comment': 'The last traded price.'},
    {'index_type': 'NonUnique'},
    {'format': 'Integer'},
    {'ui_read_only': True},
])
def test_comment_index_and_ui_changes_are_cosmetic(changes):
    assert_classified(eq_price(), edited(eq_price(), 1, **changes), COSMETIC)


def test_deprecate_field_is_safe():
    assert_classified(eq_price(), edited(eq_price(), 1, status='deprecated'), SAFE)


def test_retire_optional_field_is_safe():
    assert_classified(eq_price(), edited(eq_price(), 7, status='retired'), SAFE)


def test_retire_non_optional_field_directly_is_rejected():
    assert_classified(eq_price(), edited(eq_price(), 6, status='retired'), REJECTED)


def test_deprecate_and_make_optional_is_first_of_two_releases():
    assert_classified(eq_price(), edited(eq_price(), 6, status='deprecated', optional=True), SAFE_TWO_RELEASES)


def test_retire_deprecated_optional_field_is_safe():
    base = edited(eq_price(), 6, status='deprecated', optional=True)
    assert_classified(base, edited(base, 6, status='retired'), SAFE)


def test_widen_type_with_same_wire_type_takes_two_releases():
    # N-1 readers narrow the wire value, so writers must stay within the old range for a release
    base = with_fields(eq_price(), field(8, 'lotSize', 'uint8'))
    assert_classified(base, edited(base, 8, type='uint32', cpp_type='uint32_t', sql_type='UInt32'), SAFE_TWO_RELEASES)


def test_narrow_type_is_rejected():
    base = with_fields(eq_price(), field(8, 'lotSize', 'uint32'))
    assert_classified(base, edited(base, 8, type='uint8', cpp_type='uint8_t', sql_type='UInt8'), REJECTED)


def test_change_wire_type_in_place_is_rejected():
    resolved = edited(eq_price(), 1, type='int64', proto_type='int64', cpp_type='int64_t', sql_type='Int64')
    assert_classified(eq_price(), resolved, REJECTED)


def test_new_field_with_old_field_made_legacy_is_cutover():
    resolved = with_fields(edited(eq_price(), 6, name='sessionVolume', status='legacy'),
                           field(8, 'intervalVolume', 'int64', optional=True))
    assert CUTOVER in classes(classify(eq_price(), resolved))


def test_change_field_id_in_place_is_rejected():
    resolved = with_fields(without_field(eq_price(), 7), field(8, 'vwap', optional=True))
    assert REJECTED in classes(classify(eq_price(), resolved))


def test_delete_member_line_is_rejected():
    assert_classified(eq_price(), without_field(eq_price(), 7), REJECTED)


def test_make_optional_field_non_optional_is_rejected():
    assert_classified(eq_price(), edited(eq_price(), 7, optional=False), REJECTED)


@pytest.mark.parametrize('reused', [
    field(7, 'midVwap', optional=True),
    field(8, 'vwap', optional=True, column='VwapNew'),
    field(8, 'vwapNew', optional=True, column='Vwap'),
], ids=['id', 'name', 'column'])
def test_reusing_a_retired_id_name_or_column_is_rejected(reused):
    base = edited(eq_price(), 7, status='retired')
    resolved = copy.deepcopy(base)
    if reused['id'] == 7:
        resolved['fields'] = [reused if f['id'] == 7 else f for f in resolved['fields']]
    else:
        resolved['fields'].append(reused)
    assert REJECTED in classes(classify(base, resolved))


# --- Rules beyond the catalogue -------------------------------------------------------------------

def test_hand_edited_physical_name_is_rejected():
    resolved = edited(eq_price(), physical={**eq_price()['physical'], 'table': 'MktData.Other'})
    assert_classified(eq_price(), resolved, REJECTED)


def test_new_physical_name_recorded_by_the_profile_is_cosmetic():
    resolved = edited(eq_price(), physical={**eq_price()['physical'], 'redis_prefix': 'EQP'})
    assert_classified(eq_price(), resolved, COSMETIC)


def test_type_alias_that_resolves_differently_is_rejected():
    assert_classified(eq_price(), edited(eq_price(), 1, sql_type='Decimal(18, 8)'), REJECTED)


def test_hand_edited_column_is_rejected():
    assert_classified(eq_price(), edited(eq_price(), 1, column='LastPrice'), REJECTED)


def test_changing_a_default_is_safe():
    base = edited(eq_price(), 1, default=0.0)
    assert_classified(base, edited(base, 1, default=1.0), SAFE)


@pytest.mark.parametrize('status', ['active', 'deprecated', 'legacy'])
def test_un_retiring_a_field_is_rejected(status):
    base = edited(eq_price(), 7, status='retired')
    assert_classified(base, edited(base, 7, status=status), REJECTED)


def test_reviving_a_legacy_field_is_rejected():
    base = edited(eq_price(), 6, status='legacy')
    assert_classified(base, edited(base, 6, status='active'), REJECTED)


def test_retiring_a_legacy_optional_field_is_safe():
    base = edited(eq_price(), 7, status='legacy')
    assert_classified(base, edited(base, 7, status='retired'), SAFE)


def test_one_change_per_field_with_the_most_severe_class():
    changes = classify(eq_price(), edited(eq_price(), 6, name='sessionVolume', comment='x', status='legacy'))
    assert len(changes) == 1
    assert changes[0].change_class == CUTOVER
    assert "field 6 'volume'" in changes[0].description
