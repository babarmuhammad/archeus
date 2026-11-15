"""T-2031 (P20 probe, round 2): hostile model output and wrong-type inputs for
`archeus/core/brain/intent.py`, `archeus/core/calls.py`, `archeus/core/metrics.py` and
`archeus/core/missions/intent.py`.

Not repeated here (already pinned by the round-1 probes and the older core tests): non-finite
and huge confidences, handle exactness, zero-width and whitespace titles, context framing,
non-positive timeouts, negative usage figures, median and negative-duration handling, and
the token and band guards. Strict xfails name the source line that disagrees with the
premise. Metrics rows that Core's entities refuse on write (non-finite or negative cost_usd,
an estimated_cost outside COST_BANDS) are not probed: the metrics pass never reads one.
"""

import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.core import calls as OC
from archeus.core import metrics
from archeus.core import ports
from archeus.core.application import calls as C
from archeus.core.application import commands
from archeus.core.brain import intent as brain
from archeus.core.domain import ids, shapes
from archeus.core.domain.values import Ref
from archeus.core.missions import intent as mi
from archeus.harnesses import base
from archeus.harnesses.fake import FakeCaller
from archeus.infra.db import Database

FACTS = {
    'p1': {'kind': 'project', 'id': 'prj_1'},
    'k1': {'kind': 'knowledge_item', 'id': 'kno_1', 'state': 'CONFIRMED', 'ktype': 'DECISION',
           'source_kind': 'user'},
    'm1': {'kind': 'mission', 'id': 'msn_1', 'state': 'EXECUTING'},
}


def _reading(**kw):
    d = {'kind': 'new_work', 'title': 'Add a flag', 'objective': 'a --flag', 'target': None,
         'project': 'p1', 'mentions': [], 'requirements': [], 'constraints': [],
         'ambiguities': [], 'conflicts': [], 'feedback': None, 'answer': None,
         'confidence': None}
    d.update(kw)
    return d


# ── brain: the schema is the first refusal of model output ───────────────────


@pytest.mark.parametrize('field, value', [
    ('confidence', True),
    ('confidence', '0.5'),
    ('kind', 'delete_everything'),
    ('feedback', {'signal': 'maybe'}),
    ('resource_directive', {'scope': 'forever'}),
])
def test_a_wrong_type_or_unknown_enum_in_the_reading_is_refused_by_the_schema(field, value):
    with pytest.raises(shapes.Invalid):
        shapes.validate(_reading(**{field: value}), brain.SCHEMA)


@pytest.mark.parametrize('field', ['requirements', 'constraints', 'mentions'])
def test_a_list_past_its_cap_is_refused_by_the_schema(field):
    item = ({'text': 'x', 'origin': 'explicit'} if field != 'mentions'
            else {'name': 'x', 'kind': 'project'})
    with pytest.raises(shapes.Invalid, match='has more than 20 items'):
        shapes.validate(_reading(**{field: [item] * 21}), brain.SCHEMA)


def test_a_reading_that_is_not_an_object_is_refused_by_the_schema():
    with pytest.raises(shapes.Invalid, match='must be an object'):
        shapes.validate(['new_work'], brain.SCHEMA)


# ── brain: Core's own check beyond the schema ────────────────────────────────


def test_a_question_claim_that_cites_nothing_is_named():
    got = brain.check(_reading(kind='question', answer=[{'text': 'x', 'refs': []}]), FACTS)
    assert got == ['answer[0] cites nothing']


def test_a_question_with_no_claims_is_refused():
    assert brain.check(_reading(kind='question', answer=None), FACTS) == [
        'a question is answered in claims']


def test_a_claim_that_names_an_unknown_handle_is_refused():
    got = brain.check(_reading(kind='question', answer=[{'text': 'x', 'refs': ['zz9']}]), FACTS)
    assert got == ["answer[0].refs: 'zz9' is not a known handle"]


def test_feedback_with_no_target_is_not_refused_because_it_falls_back_to_the_message():
    assert brain.check(_reading(kind='feedback', target=None,
                                feedback={'signal': 'negative'}), FACTS) == []


@pytest.mark.xfail(strict=True, reason="brain/intent.py:243 check(): `0 <= c <= 1` takes True as 1, "
                   "so a bool confidence passes; the schema refuses it first, so only a caller "
                   "that skips validate reaches it")
def test_a_bool_confidence_is_refused_by_core_check_as_well_as_the_schema():
    assert brain.check(_reading(confidence=True), FACTS) == ['confidence is 0..1']


def test_resolve_turns_every_handle_into_the_kind_and_id_it_names():
    p = brain.resolve(_reading(kind='question', project='p1', target=None,
                               answer=[{'text': 'x', 'refs': ['m1', 'k1']}]), FACTS)
    assert p['project'] == {'kind': 'project', 'id': 'prj_1'}
    assert p['answer'] == [{'text': 'x', 'refs': [{'kind': 'mission', 'id': 'msn_1'},
                                                  {'kind': 'knowledge_item', 'id': 'kno_1'}]}]


def test_handles_are_numbered_per_letter_and_the_subject_and_unknown_kinds_get_none():
    pkg = {'subject_id': 'msg_s', 'items': [
        {'ref': {'kind': 'message', 'id': 'msg_s'}},
        {'ref': {'kind': 'project', 'id': 'a'}},
        {'ref': {'kind': 'project', 'id': 'b'}},
        {'ref': {'kind': 'workspace', 'id': 'w'}},
    ]}
    assert brain.handles(pkg) == [('p1', {'kind': 'project', 'id': 'a'}),
                                  ('p2', {'kind': 'project', 'id': 'b'})]


# ── calls: the call budget and the adapter boundary ──────────────────────────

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


def _ask(own):
    return own.run(purpose='knowledge_extraction', workspace_id='ws_global',
                   source={'kind': 'mission', 'id': 'msn_x'}, project_id=None, prompt='p',
                   schema=None, check=lambda p: [], workdir='.')


def test_a_finite_positive_timeout_is_taken_as_given(db):
    caller = Scripted('pi', [OK])
    assert _ask(_own(db, caller, timeout_s=30)).state == 'ok'
    assert caller.sent[-1][0].limits == {'timeout_s': 30}


@pytest.mark.xfail(strict=True, reason="calls.py:59-61 OwnCalls.__init__ takes any timeout_s, so an "
                   "infinite, bool or string budget is accepted and never refused")
@pytest.mark.parametrize('timeout', [float('inf'), True, '30'])
def test_a_timeout_that_is_not_a_finite_number_is_refused_at_construction(db, timeout):
    with pytest.raises((ValueError, TypeError)):
        _own(db, Scripted('pi', [OK]), timeout_s=timeout)


def test_a_missing_or_none_check_result_counts_as_a_clean_answer():
    assert OC._problems({'a': 1}, None, lambda p: None) == []


def test_a_list_where_the_schema_wants_an_object_is_named_as_such():
    schema = {'type': 'object', 'properties': {'a': {'type': 'integer'}}}
    assert OC._problems([1], schema, lambda p: []) == ['body: must be an object']


@pytest.mark.xfail(strict=True, reason="calls.py:142 run() calls _add outside the adapter try/except, and calls.py:162 "
                   "_add calls .items() on a non-mapping usage: AttributeError out of run() "
                   "instead of the call ending failed")
def test_an_adapter_whose_usage_is_not_a_mapping_ends_the_call_not_the_worker(db):
    caller = Scripted('pi', [base.CallResult(parsed={'ok': True}, usage=['tokens'])])
    assert _ask(_own(db, caller)).state in ('ok', 'failed')


# ── metrics: the day's figures over real rows ────────────────────────────────

DAY = '2026-10-17'
T = DAY + 'T10:00:00.000Z'
META = {'version': 1, 'created_at': T, 'updated_at': T, 'created_by': 'p', 'updated_by': 'p'}
_SEQ = iter(range(1, 10 ** 6))


@pytest.fixture
def mdb(archeus_home):
    d = Database.open()
    yield d
    d.close()


def _put(tx, *, rows):
    for table, cols in rows:
        tx.execute('INSERT INTO %s (%s) VALUES (%s)' % (table, ','.join(cols),
                                                        ','.join('?' * len(cols))),
                   list(cols.values()))


def put(db, *rows_):
    db.writer.execute(_put, {'rows': list(rows_)})


def mission(mid):
    return 'missions', dict(META, id=mid, workspace_id='wsp', state='RUNNING', body='{}',
                            created_at=DAY + 'T09:00:00.000Z')


def event(sid, to):
    return 'events', {'id': 'evt%d' % next(_SEQ), 'type': 'mission.state_changed', 'at': T,
                      'actor_kind': 'system', 'actor_id': 'p', 'cause_chain': '[]',
                      'subject_kind': 'mission', 'subject_id': sid, 'workspace_id': 'wsp',
                      'visibility': 'user', 'payload': '{"to": "%s"}' % to}


def plan(pid, mid, body):
    return 'plans', dict(META, id=pid, mission_id=mid, plan_version=1, state='DRAFT',
                         body=json.dumps(body))


def route(rid, body, mission_id=None):
    return 'route_decisions', dict(META, id=rid, mission_id=mission_id, task_id=None,
                                   created_at=T, body=json.dumps(body))


def usage(uid, body, route_decision_id):
    return 'usage_ledger', dict(META, id=uid, route_decision_id=route_decision_id,
                                execution_id=None, body=json.dumps(body))


def _figures(db):
    with db.read() as conn:
        return metrics.compute(conn, DAY)


def test_a_day_with_only_failed_missions_has_no_median_and_counts_them(mdb):
    put(mdb, mission('m1'), event('m1', 'FAILED'))
    got = _figures(mdb)
    assert (got['missions_completed'], got['missions_failed']) == (0, 1)
    assert got['median_time_to_complete_s'] is None


def test_a_zero_cost_is_a_real_reading_and_not_unknown(mdb):
    put(mdb, mission('m1'), event('m1', 'COMPLETED'),
        plan('p1', 'm1', {'estimated_cost': 'low'}),
        route('r1', {'result': 'selected'}, mission_id='m1'),
        usage('u1', {'cost_usd': 0.0}, route_decision_id='r1'))
    assert _figures(mdb)['cost_per_mission_band'] == {
        'low': {'missions': 1, 'cost_usd_mean': 0.0}}


# ── missions intent: invisible turns are nothing to read ─────────────────────


class _FakeDB:
    @contextmanager
    def read(self):
        yield None


@pytest.mark.xfail(strict=True, reason="missions/intent.py:114 read() strips only category Cf before "
                   "its empty-turn guard, so a turn of U+3164 or U+2800 (Lo / So, invisible) is "
                   "read by the brain as if it said something")
@pytest.mark.parametrize('text', ['ㅤ', '⠀'], ids=['hangul_filler', 'braille_blank'])
def test_a_turn_of_only_invisible_glyphs_is_nothing_to_read(monkeypatch, text):
    msg = SimpleNamespace(id='msg_1', text=text, in_reply_to=None, conversation_id='cnv_1')
    monkeypatch.setattr(mi.rows, 'get', lambda conn, cls, eid: SimpleNamespace(
        entity=msg if cls.__name__ == 'Message' else SimpleNamespace(mission_id=None)))
    monkeypatch.setattr(mi.rows, 'where', lambda conn, cls, **eq: [])
    monkeypatch.setattr(mi.grammar, 'resolve', lambda *a, **k: None)
    reads = []
    monkeypatch.setattr(mi.Intents, '_brain', lambda self, m, ask: reads.append(m) or 'x')
    worker = mi.Intents(_FakeDB(), actor=None, calls=None,
                        conversations=SimpleNamespace(harnesses=lambda: []))
    assert worker.read('msg_1') == '' and reads == []
