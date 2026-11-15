"""Edge probes for archeus/core/domain (ids, entities, state machines, guards) and
archeus/core/missions/intent.py, called directly with no Core, process or socket.

Passing probes pin edge behaviour that is right today. Strict xfails name a
source defect at file:line: a wrong-typed value leaves the entity as a TypeError
or AttributeError where the module promises a ValueError (the contract the
digest fix in test_gaps_core_domain_entities_b.py already holds the source to).
"""

import contextlib
import dataclasses
from types import SimpleNamespace

import pytest

from archeus.core.domain import entities as E
from archeus.core.domain import guards, ids, states
from archeus.core.missions import intent
from archeus.core.application import grammar
from archeus.node import attest

ULID = ids.encode(1_800_000_000_000, 0x1234_5678_9ABC_DEF0_1234)
GLOBAL = ids.GLOBAL_WORKSPACE


def _user(**kw):
    base = dict(id=ids.new_id('user'), display_name='Ada')
    base.update(kw)
    return E.User(**base)


def _mission(**kw):
    base = dict(id=ids.new_id('mission'), workspace_id=GLOBAL, title='T', objective='O')
    base.update(kw)
    return E.Mission(**base)


# ── ids ──────────────────────────────────────────────────────────────────────

def test_a_fixed_clock_mints_unique_strictly_increasing_ids(monkeypatch):
    monkeypatch.setattr(ids.time, 'time', lambda: 1_800_000_000.0)
    monkeypatch.setattr(ids, '_last', [0, 0])
    minted = [ids.new_ulid() for _ in range(2000)]
    assert len(set(minted)) == 2000
    assert minted == sorted(minted)
    assert {ids.ulid_ms(m) for m in minted} == {1_800_000_000_000}
    assert all(ids.is_ulid(m) for m in minted)


@pytest.mark.parametrize('bad', [
    '\x00', 'x\x00', '\x00' * 25,
    '\u0663', '\uff11', '\u00b2',                      # Arabic-Indic, fullwidth, superscript digits
    '\n', '\t', '\u00a0', '\u200b',                    # trailing whitespace and zero-width
], ids=['nul', 'nul_mid', 'nul_run', 'arabic_digit', 'fullwidth_digit', 'superscript_two',
        'newline', 'tab', 'nbsp', 'zero_width_space'])
def test_an_id_tail_with_odd_characters_is_never_an_id(bad):
    value = 'msn_' + ULID[:26 - len(bad)] + bad
    assert ids.is_id(value, 'mission') is False
    assert ids.kind_of(value) is None
    with pytest.raises(ValueError):
        ids.ulid_ms(value[4:])


@pytest.mark.parametrize('value', [
    'msn_' + ULID[:25], 'msn_' + ULID + 'A', 'msn_' + ULID[:24],
    'msn_' + ULID.lower(), 'msn_' + ULID[:-1] + 'i',
], ids=['short_by_one', 'long_by_one', 'short_by_two', 'lower_case', 'letter_i'])
def test_wrong_length_and_case_tails_are_refused_by_kind_of_too(value):
    assert ids.is_id(value, 'mission') is False
    assert ids.kind_of(value) is None


def test_an_id_with_a_second_separator_is_not_a_ulid_tail():
    assert ids.kind_of('msn_' + ULID + '_x') is None
    assert ids.is_id('msn_' + ULID + '_x', 'mission') is False


# ── entities: construction and values ────────────────────────────────────────

@pytest.mark.parametrize('bad', [True, False, float('nan'), float('inf'), -float('inf'),
                                 -(10 ** 70), 1.0, '1'],
                         ids=['true', 'false', 'nan', 'inf', 'neg_inf', 'huge_negative',
                              'float_one', 'str_one'])
def test_a_count_field_refuses_bools_floats_and_non_finite_numbers(bad):
    with pytest.raises(ValueError):
        _user(last_ack_event_seq=bad)


def test_a_caller_list_is_copied_into_the_entity_and_the_entity_stays_hashable():
    roots = ['D:/a']
    project = E.Project(id=ids.new_id('project'), workspace_id=GLOBAL, name='p',
                        root_paths=roots)
    roots.append('D:/b')
    assert project.root_paths == ('D:/a',)
    assert hash(project) == hash(dataclasses.replace(project))


def test_equal_entities_are_equal_and_hash_alike_and_differ_on_any_field():
    a = _user(id='usr_' + ULID, display_name='Ada')
    b = _user(id='usr_' + ULID, display_name='Ada')
    c = _user(id='usr_' + ULID, display_name='Ada', last_ack_event_seq=1)
    assert a == b and hash(a) == hash(b)
    assert a != c
    assert a != {'id': a.id, 'display_name': 'Ada'}


def test_a_principal_list_of_scopes_equals_the_tuple_it_becomes():
    as_list = E.Principal(id=ids.new_id('principal'), kind='user_device',
                          scopes=['observe', 'approve'])
    as_tuple = E.Principal(id=as_list.id, kind='user_device', scopes=('observe', 'approve'))
    assert as_list.scopes == ('observe', 'approve')
    assert as_list == as_tuple


@pytest.mark.parametrize('value', [' ', '\t\n', '   '], ids=['space', 'tab_newline', 'run'])
def test_a_whitespace_only_name_is_refused(value):
    with pytest.raises(ValueError):
        _user(display_name=value)


# ── attest._finite: the clock and cost checks read the same numbers ─────────

@pytest.mark.parametrize('value', [float('nan'), float('inf'), -float('inf'), 10 ** 400,
                                   True, False, '5', None, [1]],
                         ids=['nan', 'inf', 'neg_inf', 'int_past_float', 'true', 'false',
                              'str', 'none', 'list'])
def test_finite_refuses_what_is_no_clock_or_amount(value):
    assert attest._finite(value) is False


@pytest.mark.parametrize('value', [0, -0.0, 1e308, 2 ** 53 + 1, 1_700_000_000_000],
                         ids=['zero', 'neg_zero', 'max_ish_float', 'above_2_53', 'ms_clock'])
def test_finite_accepts_every_finite_int_and_float(value):
    assert attest._finite(value) is True


# ── state machines and guards ────────────────────────────────────────────────

def test_targets_hands_back_a_fresh_dict_the_table_cannot_be_edited_through():
    start = states.initial('mission')
    offered = states.targets('mission', start)
    assert offered
    offered.clear()
    assert states.targets('mission', start)


@pytest.mark.parametrize('trigger', ['NOPE', None, '', 1, b'approve'],
                         ids=['unknown', 'none', 'empty', 'int', 'bytes'])
def test_evaluating_an_unknown_or_missing_trigger_is_a_lookup_error(trigger):
    with pytest.raises(LookupError):
        guards.evaluate('mission', trigger, None, None)


# ── missions/intent.py: reading and the control path ─────────────────────────

class _DB:
    def read(self):
        return contextlib.nullcontext(None)


def _intents(**kw):
    conv = SimpleNamespace(harnesses=lambda: (), follow_mission=lambda: None)
    return intent.Intents(_DB(), actor='test', calls=None, conversations=conv, **kw)


def _event(type_, payload, subject_id='msn_probe', seq=5):
    return SimpleNamespace(seq=seq, type=type_, payload=payload,
                           subject=SimpleNamespace(id=subject_id))


def _cards_rows(messages):
    def get(conn, cls, entity_id):
        if cls is E.Message:
            found = messages.get(entity_id)
            return None if found is None else SimpleNamespace(entity=found)
        return None
    return get


def _archeus(*cards):
    return E.Message(id=ids.new_id('message'), conversation_id=ids.new_id('conversation'),
                     author='archeus', text='When was it?', cards=tuple(cards))


@pytest.mark.parametrize('card_type', ['clarification', 'challenge'])
def test_a_reply_to_an_archeus_question_names_the_card_it_answers(monkeypatch, card_type):
    ref = {'kind': 'meeting', 'id': ids.new_id('meeting')}
    question = _archeus({'type': card_type, 'ref': ref})
    monkeypatch.setattr(intent.rows, 'get', _cards_rows({question.id: question}))
    assert intent._asked(None, question.id) == ref


def test_a_reply_that_asks_nothing_or_is_not_archeus_names_no_card(monkeypatch):
    question = _archeus({'type': 'plan', 'ref': {'kind': 'plan', 'id': ids.new_id('plan')}})
    user_turn = E.Message(id=ids.new_id('message'), conversation_id=ids.new_id('conversation'),
                          author='user', text='hi',
                          cards=({'type': 'clarification',
                                  'ref': {'kind': 'meeting', 'id': ids.new_id('meeting')}},))
    monkeypatch.setattr(intent.rows, 'get',
                        _cards_rows({question.id: question, user_turn.id: user_turn}))
    assert intent._asked(None, None) is None
    assert intent._asked(None, 'msg_' + ULID) is None
    assert intent._asked(None, question.id) is None
    assert intent._asked(None, user_turn.id) is None


def test_an_archeus_turn_is_never_read_and_names_no_work():
    it = _intents()
    read = []
    it.read = lambda message_id: read.append(message_id)
    assert it._handle(_event('message.created', {'author': 'archeus'})) == ''
    assert read == []


@pytest.mark.parametrize('type_, payload', [
    ('mission.state_changed', {'to': 'EXECUTING'}),
    ('mission.state_changed', {'to': 'PAUSED'}),
    ('task.state_changed', {'to': 'COMPLETED'}),
    ('mission.state_changed', {}),
], ids=['executing', 'paused', 'task_completed', 'no_target'])
def test_an_event_that_neither_finishes_a_mission_nor_is_a_turn_does_nothing(type_, payload):
    assert _intents()._handle(_event(type_, payload)) == ''


@pytest.mark.parametrize('to', ['COMPLETED', 'CANCELLED'])
def test_a_finished_mission_reports_the_ideas_it_carried(monkeypatch, to):
    it = _intents()
    seen = {}

    def do(command, **kw):
        seen.update(kw)
        return {'ideas': 2}

    monkeypatch.setattr(it, '_do', do)
    assert it._handle(_event('mission.state_changed', {'to': to}, subject_id='msn_probe')) == \
        'ideas:2'
    assert seen == {'mission_id': 'msn_probe', 'to': to}


@pytest.mark.parametrize('branch', ['read', 'follow'])
def test_a_failing_handler_reports_a_redacted_error_line(monkeypatch, branch):
    secret = 'sk-ant-' + 'A' * 24
    boom = ValueError('leaked ' + secret)
    it = _intents()
    if branch == 'read':
        def fail(message_id):
            raise boom
        monkeypatch.setattr(it, 'read', fail)
        event = _event('message.created', {'author': 'user'})
    else:
        def fail(command, **kw):
            raise boom
        monkeypatch.setattr(it, '_do', fail)
        event = _event('mission.state_changed', {'to': 'CANCELLED'})
    out = it._handle(event)
    assert out.startswith('error: ValueError: ')
    assert secret not in out


@pytest.mark.xfail(strict=True, reason=(
    "intent.py:112 `if not msg.text` passes a turn of only whitespace or zero-width characters: "
    "Message has no _TEXT check (entities.py:594-610), so it stores them and the brain is asked "
    "about them. The comment there says an empty utterance is nothing to read."))
@pytest.mark.parametrize('text', ['\u200b\u2060', ' \t\n', '   '],
                         ids=['zero_width', 'whitespace', 'spaces'])
def test_a_turn_of_only_invisible_characters_is_nothing_to_read(monkeypatch, text):
    msg = E.Message(id=ids.new_id('message'), conversation_id=ids.new_id('conversation'),
                    author='user', text=text)
    asked = []

    def fake_get(conn, cls, entity_id):
        if cls is E.Message:
            return SimpleNamespace(entity=msg)
        if cls is E.Conversation:
            return SimpleNamespace(entity=SimpleNamespace(mission_id=None))
        return None

    monkeypatch.setattr(intent.rows, 'get', fake_get)
    monkeypatch.setattr(intent.rows, 'where', lambda conn, cls, **eq: [])
    monkeypatch.setattr(grammar, 'resolve', lambda *a, **k: None)
    it = _intents()
    it._brain = lambda message, ask: asked.append(message.id) or 'x'
    assert it.read(msg.id) == ''
    assert asked == []


# ── entities: wrong types must be the ValueError the module promises ────────

@pytest.mark.xfail(strict=True, reason=(
    "entities.py:786 Mission._check formats '%r' % self.held_from; a list is coerced to a "
    "tuple first (entities.py __post_init__), so '%r' % () raises TypeError (not enough "
    "arguments) and a two-item tuple raises TypeError too, not the ValueError the message names"))
@pytest.mark.parametrize('bad', [[], ['EXECUTING', 'PAUSED']], ids=['empty', 'two'])
def test_a_mission_held_from_that_is_a_list_is_refused_as_a_value_error(bad):
    with pytest.raises(ValueError, match='held_from'):
        _mission(held_from=bad)


@pytest.mark.xfail(strict=True, reason=(
    "entities.py:1238 Verification._check reads self.subject.kind with no isinstance check: "
    "a non-Ref subject raises AttributeError, not the ValueError the other refusals raise"))
@pytest.mark.parametrize('bad', [True, 'task'], ids=['bool', 'str'])
def test_a_verification_subject_that_is_not_a_reference_is_a_value_error(bad):
    with pytest.raises(ValueError):
        E.Verification(id=ids.new_id('verification'), subject=bad, verifier='code')


@pytest.mark.xfail(strict=True, reason=(
    "entities.py:612 Message._check iterates self.cards without a type check: a non-iterable "
    "cards value raises TypeError, not the ValueError the card check raises"))
@pytest.mark.parametrize('bad', [123, True], ids=['int', 'bool'])
def test_message_cards_that_are_not_a_list_are_a_value_error(bad):
    with pytest.raises(ValueError):
        E.Message(id=ids.new_id('message'), conversation_id=ids.new_id('conversation'),
                  author='archeus', text='hi', cards=bad)


@pytest.mark.xfail(strict=True, reason=(
    "entities.py:472 KnowledgeItem._check calls self.text.encode('utf-8') before any type "
    "check: a non-string text raises AttributeError, not a ValueError"))
@pytest.mark.parametrize('bad', [123, True], ids=['int', 'bool'])
def test_a_knowledge_text_that_is_not_a_string_is_a_value_error(bad):
    with pytest.raises(ValueError):
        E.KnowledgeItem(id=ids.new_id('knowledge_item'), workspace_id=GLOBAL, type='LESSON',
                        title='retry once', text=bad)


@pytest.mark.xfail(strict=True, reason=(
    "entities.py:237 Device._check runs PIN_HASH.fullmatch on the raw value: a non-string "
    "pin_hash raises TypeError, not the ValueError 'is not a pbkdf2_sha256 record'"))
@pytest.mark.parametrize('bad', [123, b'pbkdf2'], ids=['int', 'bytes'])
def test_a_device_pin_hash_that_is_not_a_string_is_a_value_error(bad):
    with pytest.raises(ValueError):
        E.Device(id=ids.new_id('device'), principal_id=ids.new_id('principal'), name='phone',
                 platform='ios', pin_hash=bad)


@pytest.mark.xfail(strict=True, reason=(
    "entities.py:195 Principal._check calls set(self.scopes) with no type check: a scalar "
    "scopes value raises TypeError, not the ValueError a bad scope raises"))
def test_principal_scopes_that_are_not_a_collection_are_a_value_error():
    with pytest.raises(ValueError):
        E.Principal(id=ids.new_id('principal'), kind='user_device', scopes=123)
