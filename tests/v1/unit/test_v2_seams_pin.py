"""Pins the V1 seams the V2 assistant layer needs (section 13 rows marked EXISTS).

Each test pins one row as the 2026-12 seam audit describes it. A V1 change that
removes the seam turns its test red. Pure unit tests: no network, no display,
no mocks of the pinned thing (stand-ins only for inputs the pinned function
reads).
"""

import dataclasses
import inspect
from pathlib import Path
from types import SimpleNamespace

from archeus.api import auth, routes, schemas
from archeus.core.application import attention, conversation, grammar
from archeus.core.domain import entities, shapes, states
from archeus.core.planning import validate
from archeus.infra.eventlog import outbox
from archeus.node import isolation

ROOT = Path(__file__).resolve().parents[3]
DECISIONS = ROOT / 'docs' / 'architecture' / 'decisions'


def _text(path):
    """A doc's text with line breaks folded, so a phrase wrapped over lines still matches."""
    return ' '.join(path.read_text(encoding='utf-8').split())


def test_s01_attention_item_has_ref_and_no_own_id_or_version():
    """V2-A3b: the attention item carries `ref{kind,id}` and no id or version of its own."""
    row = SimpleNamespace(entity=SimpleNamespace(id='r1'), updated_at='2026-12-03T00:00:00Z')
    item = attention._item('approval', 'approval', row, 'open', 'x')
    assert item['ref'] == {'kind': 'approval', 'id': 'r1'}
    assert 'id' not in item and 'version' not in item


def test_s02_reconnect_replay_is_events_after_cursor_and_attention_is_off_it():
    """V2-A3b, V2-A2: SSE replays from the outbox by cursor; Attention has no cursor replay (its timeline only decodes rows, attention.py:161)."""
    params = inspect.signature(outbox.events_after).parameters
    assert 'cursor' in params and 'limit' in params
    assert not hasattr(attention, 'events_after')


def test_s03_message_entity_has_the_fields_v2_extends():
    """V2-A1: Message is the turn entity, with the text, author and reply fields V2 adds modality to."""
    fields = {f.name for f in dataclasses.fields(entities.Message)}
    assert {'id', 'conversation_id', 'author', 'text', 'in_reply_to', 'cards'} <= fields


def test_s04_device_origin_is_the_registration_path_with_local_default():
    """V2-A1 (partial: the credential read's device_origin key is not pinned; it needs seeded rows)."""
    field = entities.Device.__dataclass_fields__['origin']
    assert field.default == 'local'
    assert entities.Device._CHOICES['origin'] == ('local', 'paired')


def test_s05_post_message_refuses_an_unknown_voice_block():
    """V2-A1: POST_MESSAGE is a closed schema, so a `voice` key is refused until V2 adds one."""
    assert 'voice' not in schemas.POST_MESSAGE['properties']
    assert not schemas.POST_MESSAGE.get('open')
    body = {'text': 'hi', 'idempotency_key': 'k1', 'voice': {'engine': 'x'}}
    try:
        shapes.validate(body, schemas.POST_MESSAGE)
    except shapes.Invalid:
        return
    raise AssertionError('POST_MESSAGE accepted an unknown voice key')


def test_s06_local_token_holds_every_scope():
    """V2-A1, V2-A3a: the local token (and so any process reading the file) holds all four scopes."""
    assert auth.LOCAL_SCOPES == auth.SCOPES
    assert set(auth.LOCAL_SCOPES) == {'observe', 'control', 'approve', 'admin'}


def test_s07_apply_control_acts_on_a_verb_and_message_id_with_no_modality():
    """V2-A1, V2-A2: a resolved control verb is applied from its verb and message id alone."""
    params = inspect.signature(conversation.Conversations.apply_control).parameters
    assert {'message_id', 'verb', 'target', 'arg'} <= set(params)
    assert 'modality' not in params


def test_s08_decide_and_confirm_take_the_verb_from_the_message_path():
    """V2-A1 (T1), V2-A2 (T3): decide and confirm take their verb and message id from the text path."""
    assert 'decide' in inspect.signature(conversation.decide_by_message).parameters
    assert 'message_id' in inspect.signature(
        conversation.Conversations.confirm_by_message).parameters


def test_s09_route_dispatch_picks_decision_confirm_or_plain_path():
    """V2-A1: routes.post_message dispatches a body to confirm, decide (needs approve), or a plain turn."""
    calls = []

    class Req:
        params = {'id': 'c1'}

        def __init__(self, body, scopes):
            self.body = body
            self.principal = {'scopes': scopes}
            self.api = SimpleNamespace(conversations=SimpleNamespace(
                confirm_by_message=lambda: None))

        def run(self, fn, args):
            calls.append(fn.__name__)
            return ('ran', fn.__name__)

    def confirm_by_message():
        pass

    req = Req({'text': 'stop', 'confirm': {'message_id': 'm1'}}, ('control',))
    req.api.conversations.confirm_by_message = confirm_by_message
    assert routes.post_message(req)[1] == ('ran', 'confirm_by_message')
    assert routes.post_message(Req({'text': 'hi'}, ('control',)))[1] == ('ran', 'post_message')
    try:
        routes.post_message(Req({'text': 'ok', 'decision': {'approval_id': 'a', 'action_hash': 'h'}},
                                ('control',)))
    except routes.Refused:
        pass
    else:
        raise AssertionError('a decision without the approve scope was not refused')
    assert calls == ['confirm_by_message', 'post_message']


def test_s10_bare_stop_parses_to_the_stop_verb_partial():
    """V2-A2 (partial: the stop_running-or-cancel split needs a mission row; only the parse is pinned)."""
    assert grammar.VERBS['stop'] == 'stop'
    assert grammar.parse('stop') == grammar.Parsed('stop', '')


def test_s11_adr_0050_says_a_spoken_stop_goes_through_the_grammar():
    """V2-A2: ADR-0050 section 4 is the text the V2 stop rule must amend."""
    text = _text(DECISIONS / 'ADR-0050.md')
    assert 'A spoken "stop" is a user message and goes through the grammar' in text


def test_s12_adr_0050_and_0042_say_never_accepted_by_voice_alone():
    """V2-A1: the 'by voice alone' wording in ADR-0050 section 2 and ADR-0042 section 7."""
    assert 'never accepted by voice alone' in _text(DECISIONS / 'ADR-0050.md')
    assert 'never accepted by voice alone' in _text(DECISIONS / 'ADR-0042.md')


def test_s13_csp_script_src_is_self_with_no_wasm_eval():
    """V2-A1 (option B), V2-A0c: script-src is 'self' only, so WASM compile is blocked."""
    assert "script-src 'self';" in auth.CSP
    assert 'wasm-unsafe-eval' not in auth.CSP


def test_s17_empty_touches_adds_no_edge_and_problems_does_not_read_it():
    """PV-28 (V1.x part): serialise adds no edge for empty touches, and problems raises nothing about touches."""
    tasks = [{'key': 'a', 'touches': []}, {'key': 'b', 'touches': []}]
    _, added = validate.serialise(tasks)
    assert added == []
    assert not any('touches' in p for p in validate.problems(
        [{'key': 'a', 'title': 't', 'kind': 'code', 'touches': []}]))


def test_s18_task_machine_has_paused_and_skipped_but_no_rejected():
    """PV-23, PV-28: the task states V2 maps to A2A names are PAUSED and SKIPPED; REJECTED is absent."""
    task_states = states.states('task')
    assert 'PAUSED' in task_states and 'SKIPPED' in task_states
    assert 'REJECTED' not in task_states


def test_s19_attention_kinds_are_a_fixed_tuple_that_includes_mission():
    """PV-28 (V1.x part): KINDS is a fixed tuple and reuses the 'mission' kind for card reasons."""
    assert isinstance(attention.KINDS, tuple)
    assert 'mission' in attention.KINDS


def test_s22_broad_principals_include_all_application_packages():
    """V2-A5, V2-A4: the broad-principal list the ACL checks use names ALL APPLICATION PACKAGES."""
    assert isolation.BROAD_PRINCIPALS['S-1-15-2-1'] == 'ALL APPLICATION PACKAGES'
    assert 'S-1-1-0' in isolation.BROAD_PRINCIPALS
