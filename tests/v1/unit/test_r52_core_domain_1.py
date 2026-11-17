"""R52 probes for the domain slice: `archeus/core/domain/states.py` (the edge table's
trigger, guard and terminal invariants), `ids.py` (prefixes, ULID shape, monotonic
minting, kind and token namespaces), `instants.py` (RFC 3339 parsing, leap values,
fractions, offsets, the reset written form) and `entities.py` (`from_dict` and
`to_dict`, equality, the shape coercions, and one timestamp helper). Skipped on
purpose: names, titles, priority and expected_version, which the r51 builds cover.
Pure functions only: no database, no process, no network, no sleep.
"""

import dataclasses
import sys
from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.domain import entities, ids, states
from archeus.core.domain.values import Ref
from archeus.core.domain.entities import _instant
from archeus.core.domain.instants import ahead, instant

PRE_311 = sys.version_info < (3, 11)


# ── states ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('machine', states.MACHINES)
def test_no_machine_offers_one_trigger_two_targets_from_one_state(machine):
    seen = {}
    for frm, to, trig, _g in states.edges(machine):
        if trig is not None:
            assert seen.setdefault((frm, trig), to) == to, (frm, trig)


_MACHINE_PARAMS = [
    pytest.param(m, marks=pytest.mark.xfail(
        strict=True, reason='execution_node RETIRED is a dead end; see the retired-node test'))
    if m == 'execution_node' else m for m in states.MACHINES]


@pytest.mark.parametrize('machine', _MACHINE_PARAMS)
def test_every_non_terminal_state_can_leave_and_every_state_is_reachable(machine):
    ed = states.edges(machine)
    out = {frm for frm, _to, _t, _g in ed}
    terms = states.terminal(machine)
    init, reach, todo = states.initial(machine), set(), []
    reach.add(init)
    todo.append(init)
    while todo:
        cur = todo.pop()
        for frm, to, _t, _g in ed:
            if frm == cur and to != states.END and to not in reach:
                reach.add(to)
                todo.append(to)
    for s in states.states(machine):
        if s not in terms:
            assert s in out, '%s has no way out' % s
        assert s in reach, '%s cannot be reached from %s' % (s, init)


def test_mission_terminals_and_initial_state_are_exactly_the_documented_ones():
    assert states.initial('mission') == 'CREATED'
    assert states.terminal('mission') == frozenset({'COMPLETED', 'CANCELLED'})
    assert states.targets('mission', 'PLANNING') == {
        'plan_needs_approval': 'APPROVAL_REQUIRED', 'plan_auto_approved': 'APPROVED',
        'cancel': 'CANCELLED'}


def test_every_guarded_trigger_names_an_edge_the_table_really_has():
    for machine, triggers in states._GUARDED.items():
        have = {t for _f, _to, t, _g in states.edges(machine)}
        assert set(triggers) <= have, (machine, set(triggers) - have)


def test_a_transition_proof_is_frozen_once_made():
    proof = states.TransitionProof(entity_id='msn_x', version=1, frm='PLANNING', to='APPROVED',
                                   trigger='plan_auto_approved')
    with pytest.raises(dataclasses.FrozenInstanceError):
        proof.to = 'CANCELLED'


@pytest.mark.xfail(strict=True, reason='archeus/core/domain/states.py:_EDGES execution_node, '
                   'RETIRED has no RETIRED --> [*] edge, so terminal() does not report it; it is '
                   'a dead end like the other terminals')
def test_a_retired_node_is_a_terminal_state():
    assert 'RETIRED' in states.terminal('execution_node')


# ── ids ─────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('kind', sorted(ids.PREFIXES))
def test_a_new_id_has_its_kinds_prefix_and_is_accepted_only_as_that_kind(kind):
    value = ids.new_id(kind)
    assert value.startswith(ids.PREFIXES[kind] + '_') and len(value) == len(ids.PREFIXES[kind]) + 27
    assert ids.is_id(value, kind)
    assert ids.kind_of(value) == kind
    other = next(k for k in ids.PREFIXES if k != kind)
    assert not ids.is_id(value, other)


def test_an_id_is_never_read_as_a_token_and_a_token_never_as_an_id():
    execution = ids.new_id('execution')
    assert ids.token_kind(execution) is None
    token = 'hook_' + 'A' * 43
    assert ids.token_kind(token) == 'execution'
    assert ids.kind_of(token) is None and not ids.is_id(token, 'execution')
    assert ids.kind_of(ids.GLOBAL_WORKSPACE) == 'workspace'
    assert ids.is_id(ids.GLOBAL_WORKSPACE, 'workspace')


def test_a_ulid_is_26_crockford_characters_with_a_first_character_of_seven_or_less():
    value = ids.new_ulid(at_ms=0, entropy=0)
    assert value == '0' * 26 and ids.is_ulid(value) and ids.ulid_ms(value) == 0
    top = ids.encode(ids._MAX_MS, ids._MAX_RAND)
    assert top[0] == '7' and ids.ulid_ms(top) == ids._MAX_MS
    assert not ids.is_ulid('8' + '0' * 25)
    assert not ids.is_ulid('0' * 25) and not ids.is_ulid('0' * 25 + 'I')
    assert not ids.is_ulid(ids.encode(ids._MAX_MS, ids._MAX_RAND).lower())


def test_encode_refuses_a_bool_and_an_out_of_range_component():
    with pytest.raises(TypeError):
        ids.encode(True, 0)
    with pytest.raises(ValueError):
        ids.encode(ids._MAX_MS + 1, 0)
    with pytest.raises(ValueError):
        ids.encode(0, ids._MAX_RAND + 1)


def test_ids_minted_in_one_process_sort_in_the_order_they_were_made():
    made = [ids.new_ulid() for _ in range(2000)]
    assert made == sorted(made) and len(set(made)) == len(made)


# ── instants ────────────────────────────────────────────────────────────────

def test_an_offset_is_kept_and_a_naive_time_is_utc():
    at = instant('2026-05-01T10:00:00+02:00')
    assert at.utcoffset() == timedelta(hours=2) and at.astimezone(timezone.utc).hour == 8
    naive = instant('2026-05-01T10:00:00')
    assert naive.tzinfo is not None and naive.utcoffset() == timedelta(0)


@pytest.mark.parametrize('text', ['2026-02-30T10:00:00Z', '2026-05-01T23:59:60Z',
                                  '2026-05-01T24:00:00Z', 'not a time', '', None, 20260501])
def test_an_impossible_or_non_text_time_is_not_a_time(text):
    assert instant(text) is None


def test_nanoseconds_are_cut_to_microseconds_and_the_rest_of_the_time_is_kept():
    at = instant('2026-05-01T10:00:00.123456789Z')
    assert (at.microsecond, at.hour, at.utcoffset()) == (123456, 10, timedelta(0))


@pytest.mark.xfail(PRE_311, strict=True, reason='archeus/core/domain/instants.py:_micro, a '
                   'fraction of one or two digits is left as it is and Python 3.10 '
                   'fromisoformat refuses it, so a valid RFC 3339 reset time is not a time')
def test_a_one_digit_fraction_is_a_time():
    at = instant('2026-05-01T10:00:00.5Z')
    assert at is not None and at.microsecond == 500000


def test_an_ahead_reset_is_written_in_its_own_offset_and_in_utc_milliseconds():
    now = datetime(2026, 5, 1, 7, 0, tzinfo=timezone.utc)
    got = ahead('2026-05-01T10:00:00.123456+02:00', now)
    assert got == {'at': '2026-05-01T10:00:00.123+02:00', 'key': '2026-05-01T08:00:00.123Z'}
    assert ahead('2026-05-01T06:59:00Z', now) is None
    assert ahead('2026-05-01T10:00:00Z', None) is None


def test_a_reset_whose_utc_form_leaves_the_platform_range_is_not_written():
    now = datetime(2026, 5, 1, tzinfo=timezone.utc)
    assert ahead('9999-12-31T23:00:00-05:00', now) is None


# ── entities ────────────────────────────────────────────────────────────────

def _user(**kw):
    return entities.User(id=ids.new_id('user'), display_name='Ada', **kw)


def test_an_entity_round_trips_through_its_dict_and_a_different_id_is_a_different_entity():
    u = _user(last_ack_event_seq=4)
    again = entities.User.from_dict(u.to_dict())
    assert again == u and again.to_dict() == u.to_dict()
    twin = dataclasses.replace(u, id=ids.new_id('user'))
    assert twin != u and twin.to_dict() != u.to_dict()


def test_from_dict_refuses_an_unknown_field_and_a_missing_required_one():
    base = _user().to_dict()
    with pytest.raises(ValueError, match='unknown fields'):
        entities.User.from_dict(dict(base, nickname='a'))
    without = {k: v for k, v in base.items() if k != 'display_name'}
    with pytest.raises(ValueError, match='missing fields'):
        entities.User.from_dict(without)


@pytest.mark.parametrize('field,value', [
    ('display_name', 5), ('last_ack_event_seq', '5'), ('last_ack_event_seq', 5.0),
    ('last_ack_event_seq', True), ('last_ack_event_seq', -1),
])
def test_a_wrongly_typed_field_is_refused_not_coerced(field, value):
    base = _user().to_dict()
    with pytest.raises(ValueError):
        entities.User.from_dict(dict(base, **{field: value}))


def test_a_list_read_from_json_becomes_the_tuple_the_entity_holds():
    p = entities.Principal(id=ids.new_id('principal'), kind='user_device', scopes=['observe'])
    assert p.scopes == ('observe',)
    with pytest.raises(ValueError):
        entities.Principal(id=ids.new_id('principal'), kind='user_device', scopes=[1])


def test_a_ref_read_from_json_becomes_a_ref_and_a_malformed_one_is_refused():
    assert Ref.from_wire({'kind': 'user', 'id': ids.new_id('user')}).kind == 'user'
    with pytest.raises(ValueError):
        Ref.from_wire({'kind': 'user'})


def test_an_entity_timestamp_reads_an_offset_and_a_zulu_time_the_same_instant():
    assert _instant('2026-05-01T10:00:00+02:00') == _instant('2026-05-01T08:00:00Z')


@pytest.mark.xfail(PRE_311, strict=True, reason='archeus/core/domain/entities.py:_instant takes no '
                   'RFC 3339 nanoseconds (instants.instant does, T-2141), so an entity stamp such '
                   'as 10:00:00.123456789Z is refused on Python 3.10')
def test_an_entity_timestamp_with_nanoseconds_is_read():
    assert _instant('2026-05-01T10:00:00.123456789Z').microsecond == 123456
