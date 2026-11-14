"""T-1920 (P20 probe card): edge and hostile-input probes for three V1 engine modules,
`archeus/core/missions/intent.py`, `archeus/core/calls.py` and `archeus/core/metrics.py`.

Probes that pin correct behaviour pass. A probe that finds a real source defect is
held as a strict xfail that names the file:line it is aimed at, so the test flips to
XPASS (a failure) the day the defect is fixed. Nothing here writes outside tmp_path,
spawns a process, opens a socket or sleeps: the database is the archeus_home fixture's
temporary one, adapters are FakeCaller subclasses, and intent probes use no database
at all (the row lookup is replaced by a stub on the shared rows module).

Intent probes not held here, on purpose: a whitespace-only message is refused before it
is stored (conversation.py:82 `post_message`), so the intent worker's own empty-text
guard is never the one that matters; control characters and newlines in a user turn
reach the grammar and the brain prompt, and the brain module, not intent.py, decides
how user text is framed; a secret in a user turn is passed to the brain unscrubbed on
purpose (brain/intent.py:143 scrubs only non-user text). Those belong to the brain and
grammar cards.
"""

import json
import math
import types

import pytest

from archeus.core import calls as OC
from archeus.core import metrics
from archeus.core import ports
from archeus.core.application import calls as C
from archeus.core.application import commands
from archeus.core.domain import entities
from archeus.core.domain.values import Ref
from archeus.core.missions import intent as mi
from archeus.harnesses import base
from archeus.harnesses.fake import FakeCaller
from archeus.infra.db import Database, rows

SECRET = 'sk-ant-api03-EXAMPLEKEY0123456789'
OK = base.CallResult(parsed={'ok': True})


@pytest.fixture
def db(archeus_home, tmp_path, monkeypatch):
    monkeypatch.setattr(OC, 'stop_sentinel', lambda: str(tmp_path / 'STOP'))
    d = Database.open()
    yield d
    d.close()


class Scripted(FakeCaller):
    def __init__(self, id, results):
        super().__init__(id)
        self.results = list(results)

    def call(self, spec):
        self.sent.append((spec, spec.prompt))
        return self.results.pop(0) if len(self.results) > 1 else self.results[0]


class Raiser(FakeCaller):
    def call(self, spec):
        self.sent.append((spec, spec.prompt))
        raise RuntimeError('auth refused for %s' % SECRET)


def _system(db):
    return Ref('system', db.writer.execute(commands.register_principal, {
        'kind': 'system', 'scopes': ('system',)})['id'])


def _own(db, caller, timeout_s=OC.DEFAULT_TIMEOUT_S):
    user = Ref('user_device', db.writer.execute(commands.register_principal, {
        'kind': 'user_device', 'scopes': ('observe', 'control', 'approve', 'admin')})['id'])
    db.writer.execute(C.decide_provider_terms, {'actor': user, 'harness_id': 'pi',
                                                'headless': 'permitted'})
    return OC.OwnCalls(db, actor=_system(db), callers=[caller],
                       preference=ports.FixedOwnCallPreference(harness='pi'),
                       timeout_s=timeout_s)


def _ask(own, **kw):
    one = dict(purpose='knowledge_extraction', workspace_id='ws_global',
               source={'kind': 'mission', 'id': 'msn_x'}, project_id=None, prompt='p',
               schema=None, check=lambda p: [], workdir='.')
    return own.run(**dict(one, **kw))


def _decisions(db):
    with db.read() as c:
        return [r.entity for r in rows.where(c, entities.RouteDecision)]


# ── calls: intent-free helpers ───────────────────────────────────────────────


def test_an_answer_with_no_json_is_named_as_such_by_the_validator():
    assert OC._problems(None, None, lambda p: []) == ['the answer carried no JSON']


def test_a_zero_figure_is_a_real_count_and_survives_the_sum():
    assert OC._add({'tokens_in': 0}, {'tokens_in': 0}, first=False) == {'tokens_in': 0}


def test_a_huge_integer_figure_is_summed_exactly():
    big = 10 ** 30
    assert OC._add({'tokens_in': big}, {'tokens_in': 1}, first=False) == {'tokens_in': big + 1}


def test_the_configured_timeout_reaches_the_adapter_unchanged(db):
    caller = Scripted('pi', [OK])
    assert _ask(_own(db, caller, timeout_s=30)).state == 'ok'
    assert caller.sent[-1][0].limits == {'timeout_s': 30}


def test_a_long_prompt_reaches_the_adapter_whole(db):
    caller = Scripted('pi', [OK])
    prompt = 'x' * 2_000_000
    assert _ask(_own(db, caller), prompt=prompt).state == 'ok'
    assert caller.sent[-1][0].prompt == prompt


def test_an_answer_with_no_json_fails_after_its_retry_with_the_reason(db):
    caller = Scripted('pi', [base.CallResult(parsed=None)])
    got = _ask(_own(db, caller))
    assert (got.state, got.attempts, got.detail) == ('invalid', 2,
                                                     'the answer carried no JSON')


# ── calls: defects ───────────────────────────────────────────────────────────


@pytest.mark.xfail(strict=True, reason="calls.py:159-160 _add keeps a negative usage "
                   "figure as a count; a token count below zero is not a count")
def test_a_negative_usage_figure_is_not_summed_into_the_ledger():
    got = OC._add({}, {'tokens_in': -5}, first=True)
    assert 'tokens_in' not in got or got['tokens_in'] >= 0


@pytest.mark.xfail(strict=True, reason="calls.py:159-160 _add keeps NaN and infinity as "
                   "usage figures (isinstance float passes); they are not counts")
@pytest.mark.parametrize('value', [float('nan'), float('inf')])
def test_a_non_finite_usage_figure_is_not_kept(value):
    got = OC._add({}, {'tokens_in': value}, first=True)
    assert 'tokens_in' not in got or math.isfinite(got['tokens_in'])


@pytest.mark.xfail(strict=True, reason="calls.py:57-60 and 132: OwnCalls takes any timeout_s "
                   "and hands a zero, negative or NaN one to the adapter as the call's limit")
@pytest.mark.parametrize('timeout', [-1, 0, float('nan')])
def test_the_adapter_is_never_handed_a_non_positive_timeout(db, timeout):
    caller = Scripted('pi', [OK])
    _ask(_own(db, caller, timeout_s=timeout))
    assert caller.sent and caller.sent[-1][0].limits['timeout_s'] > 0


@pytest.mark.xfail(strict=True, reason="calls.py:138 an adapter exception's message goes "
                   "to the route decision's stored reason unredacted (no redact call on "
                   "the path, unlike every other writer of text that leaves a process)")
def test_an_adapter_exception_carrying_a_secret_is_stored_redacted(db):
    _ask(_own(db, Raiser('pi')))
    reasons = [d.outcome.get('reason', '') for d in _decisions(db) if d.outcome]
    assert reasons and all(SECRET not in r for r in reasons)


# ── intent: stubbed row lookups, no database ─────────────────────────────────


def _message(author, cards=()):
    return types.SimpleNamespace(entity=types.SimpleNamespace(author=author, cards=list(cards)))


@pytest.fixture
def stored(monkeypatch):
    def use(found):
        monkeypatch.setattr(mi.rows, 'get', lambda conn, kind, rid: found.get(rid))
    return use


def test_no_reply_asks_nothing():
    assert mi._asked(None, None) is None


def test_a_reply_to_a_missing_message_asks_nothing(stored):
    stored({})
    assert mi._asked(None, 'msg_gone') is None


def test_a_clarification_card_on_archeus_s_own_message_is_the_question(stored):
    stored({'msg_q': _message('archeus', [{'type': 'clarification', 'ref': {'kind': 'meeting',
                                                                             'id': 'mtg_1'}}])})
    assert mi._asked(None, 'msg_q') == {'kind': 'meeting', 'id': 'mtg_1'}


def test_a_challenge_card_is_a_question_too(stored):
    stored({'msg_c': _message('archeus', [{'type': 'challenge', 'ref': {'kind': 'intent',
                                                                         'id': 'int_1'}}])})
    assert mi._asked(None, 'msg_c') == {'kind': 'intent', 'id': 'int_1'}


def test_a_card_forged_on_a_user_message_asks_nothing(stored):
    stored({'msg_f': _message('user', [{'type': 'clarification', 'ref': {'kind': 'meeting',
                                                                          'id': 'mtg_1'}}])})
    assert mi._asked(None, 'msg_f') is None


def test_an_archeus_message_with_only_other_cards_asks_nothing(stored):
    stored({'msg_o': _message('archeus', [{'type': 'approval', 'ref': {'kind': 'x', 'id': 'y'}}])})
    assert mi._asked(None, 'msg_o') is None


def _event(etype, payload, subject='msg_1', seq=1):
    return types.SimpleNamespace(type=etype, payload=payload, seq=seq,
                                 subject=types.SimpleNamespace(id=subject))


def _worker():
    return mi.Intents(None, actor=None, calls=None, conversations=None)


@pytest.mark.parametrize('etype', ['run.started', 'something.new', ''])
def test_an_event_kind_the_worker_does_not_read_is_skipped_silently(etype):
    assert _worker()._handle(_event(etype, {})) == ''


def test_a_mission_that_is_still_running_carries_no_idea_with_it():
    assert _worker()._handle(_event('mission.state_changed', {'to': 'RUNNING'})) == ''


def test_a_user_turn_whose_payload_is_unreadable_fails_that_event_alone():
    got = _worker()._handle(_event('message.created', None))
    assert got.startswith('error: AttributeError')


@pytest.mark.xfail(strict=True, reason="intent.py:89 a handler exception's message is returned "
                   "unredacted; consumers.deliver stores str(result) as the event's effect")
def test_an_intent_failure_carrying_a_secret_is_stored_redacted(monkeypatch):
    def leak(self, message_id):
        raise RuntimeError('auth refused for %s' % SECRET)
    monkeypatch.setattr(mi.Intents, 'read', leak)
    got = _worker()._handle(_event('message.created', {'author': 'user'}))
    assert SECRET not in got


# ── metrics ──────────────────────────────────────────────────────────────────

DAY = '2026-10-17'
T = DAY + 'T10:00:00.000Z'
META = {'version': 1, 'created_at': T, 'updated_at': T, 'created_by': 'p', 'updated_by': 'p'}
_SEQ = iter(range(1, 10 ** 6))


def _put(tx, *, rows):
    for table, cols in rows:
        tx.execute('INSERT INTO %s (%s) VALUES (%s)' % (table, ','.join(cols),
                                                        ','.join('?' * len(cols))),
                   list(cols.values()))


def put(db, *rows_):
    db.writer.execute(_put, {'rows': list(rows_)})


def mission(mid, created=T):
    return 'missions', dict(META, id=mid, workspace_id='wsp', state='RUNNING', body='{}',
                            created_at=created)


def event(sid, to, at=T):
    return 'events', {'id': 'evt%d' % next(_SEQ), 'type': 'mission.state_changed', 'at': at,
                      'actor_kind': 'system', 'actor_id': 'p', 'cause_chain': '[]',
                      'subject_kind': 'mission', 'subject_id': sid, 'workspace_id': 'wsp',
                      'visibility': 'user', 'payload': json.dumps({'to': to})}


def route(rid, body, mission_id=None):
    return 'route_decisions', dict(META, id=rid, mission_id=mission_id, task_id=None,
                                   created_at=T, body=json.dumps(body))


def usage(uid, body, route_decision_id):
    return 'usage_ledger', dict(META, id=uid, route_decision_id=route_decision_id,
                                execution_id=None, body=json.dumps(body))


def _figures(db):
    with db.read() as conn:
        return metrics.compute(conn, DAY)


def test_one_completed_mission_is_its_own_median(db):
    put(db, mission('m1', created=DAY + 'T09:00:00.000Z'),
        event('m1', 'COMPLETED', at=DAY + 'T10:00:00.000Z'))
    assert _figures(db)['median_time_to_complete_s'] == 3600.0


def test_a_day_of_hundreds_of_completions_counts_and_medians_whole(db):
    rows_ = []
    for i in range(500):
        rows_.append(mission('m%d' % i, created=DAY + 'T09:00:00.000Z'))
        rows_.append(event('m%d' % i, 'COMPLETED', at=DAY + 'T10:00:00.000Z'))
    put(db, *rows_)
    got = _figures(db)
    assert (got['missions_completed'], got['missions_failed']) == (500, 0)
    assert got['median_time_to_complete_s'] == 3600.0


@pytest.mark.xfail(strict=True, reason="metrics.py:50-51 a mission whose created_at is after "
                   "its completion yields a negative duration, and the median takes it")
def test_a_negative_duration_never_reaches_the_median(db):
    put(db, mission('m1', created=DAY + 'T11:00:00.000Z'),
        event('m1', 'COMPLETED', at=DAY + 'T10:00:00.000Z'))
    median = _figures(db)['median_time_to_complete_s']
    assert median is None or median >= 0
