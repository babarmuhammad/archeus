"""T-2194: probes of archeus/core/application/calls.py and archeus/core/application/outcomes.py
for usage and cost totals that are dropped, double-counted or mis-ended, and for values a real
route sends. Existing pins (test_gaps6, test_gaps_core_calls, test_gaps3_*, test_outcomes_*,
test_gaps14) are not repeated here.

- test_an_unavailable_retry_keeps_the_ledger_row_of_the_attempt_that_ran
    archeus/core/calls.py:148 XFAIL: attempt 2 'unavailable' ends with usage=None, so attempt 1
    (which ran and reported tokens) leaves no usage row at all.
- test_a_retry_that_times_out_with_no_figures_still_leaves_one_ledger_row
    archeus/core/calls.py:148 pin: a later attempt that reports nothing still writes one row,
    basis none (unknown, never a part read as the whole, ADR-0048 section 3).
- test_a_model_refusal_is_a_partial_total_and_a_refusal_without_figures_still_has_a_row
    archeus/core/calls.py:148 and archeus/harnesses/calls.py:64 pin: model_unavailable is a run,
    partial when it reported figures, a row with basis none when it did not.
- test_source_bytes_sums_the_latest_completed_inspection_of_every_repository
    archeus/core/application/outcomes.py:247-254 pin: two completed repositories add up, a failed
    third one adds nothing, and the ratio is over that sum.

Real-database tests use the db fixture; the graph test uses fake rows (monkeypatched rows.where and
rows.get) and needs no database.
"""

import os
from types import SimpleNamespace

import pytest

from archeus.core import calls as OC
from archeus.core import ports
from archeus.core.application import calls as C
from archeus.core.application import commands, outcomes, resources
from archeus.core.domain import entities
from archeus.core.domain.values import Ref
from archeus.harnesses import base
from archeus.harnesses.fake import FakeCaller
from archeus.infra.db import Database, rows


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


class Scripted(FakeCaller):
    """Hands out prepared CallResults in turn, keeping the last one."""

    def __init__(self, id, results):
        super().__init__(id)
        self.results = list(results)

    def call(self, spec):
        self.sent.append((spec, spec.prompt))
        return self.results.pop(0) if len(self.results) > 1 else self.results[0]


def _actors(db):
    def reg(kind, scopes):
        return Ref(kind, db.writer.execute(commands.register_principal, {
            'kind': kind, 'scopes': scopes})['id'])
    return reg('system', ('system',)), reg('user_device', ('observe', 'control', 'approve',
                                                            'admin'))


def _own(db, system, callers, harness='pi'):
    return OC.OwnCalls(db, actor=system, callers=callers,
                       preference=ports.FixedOwnCallPreference(harness=harness))


def _ask(own, **kw):
    one = dict(purpose='knowledge_extraction', workspace_id='ws_global',
               source={'kind': 'mission', 'id': 'msn_x'}, project_id=None, prompt='p',
               schema=None, check=lambda p: [], workdir='.')
    return own.run(**dict(one, **kw))


def _permit(db, user, harness):
    db.writer.execute(C.decide_provider_terms, {'actor': user, 'harness_id': harness,
                                                'headless': 'permitted'})


def _ledgers(db):
    with db.read() as c:
        return [r.entity for r in rows.where(c, entities.UsageLedger)]


def _decisions(db):
    with db.read() as c:
        return [r.entity for r in rows.where(c, entities.RouteDecision)]


def _no_json(usage):
    """An answer the Core cannot read (no JSON): a problem, so the call is retried once."""
    return base.CallResult(text='not json at all', parsed=None, usage=usage)


def test_an_unavailable_retry_keeps_the_ledger_row_of_the_attempt_that_ran(db):
    system, user = _actors(db)
    _permit(db, user, 'pi')
    scripted = Scripted('pi', [_no_json({'tokens_in': 20, 'tokens_out': 10}),
                               base.CallResult(error='unavailable', detail='spawn failed')])
    got = _ask(_own(db, system, [scripted]))
    assert (got.state, got.attempts) == ('unavailable', 2)
    (rd,) = _decisions(db)
    assert rd.outcome['state'] == 'unavailable'
    # attempt 1 ran and reported figures: its consumption must have a row (ADR-0048 D-25.3)
    assert len(_ledgers(db)) == 1


def test_a_retry_that_times_out_with_no_figures_keeps_the_earlier_attempts_figures(db):
    """calls.py:148 with a timeout: attempt 2 reports nothing, so it erases nothing (owner
    answer r51, T-2197): attempt 1's real figures stay, as a partial total, one row. A part
    is never read as the whole."""
    system, user = _actors(db)
    _permit(db, user, 'pi')
    scripted = Scripted('pi', [_no_json({'tokens_in': 20}),
                               base.CallResult(error='timeout', detail='timed out')])
    got = _ask(_own(db, system, [scripted]))
    assert (got.state, got.attempts) == ('timeout', 2)
    (led,) = _ledgers(db)
    assert (led.basis, led.tokens_in, led.tokens_out) == ('partial', 20, None)


def test_a_call_that_fails_before_its_spawn_is_a_failure_but_not_a_call(db):
    """T-2197: a working directory that cannot be made ends the call 'failed' with nothing
    spawned: the outcome says so, and no usage row counts it as a call."""
    system, user = _actors(db)
    _permit(db, user, 'pi')
    scripted = Scripted('pi', [base.CallResult(text='', parsed={}, usage={})])

    def no_directory(rd):
        raise OSError('no room')
    got = _ask(_own(db, system, [scripted]), workdir=no_directory)
    assert got.state == 'failed'
    assert [d.outcome['state'] for d in _decisions(db)] == ['failed']
    assert _ledgers(db) == []


def test_by_model_ignores_a_pass_on_a_run_that_ended_in_error(monkeypatch):
    tables = {
        'Task': [SimpleNamespace(id='t1', kind='k')],
        'Verification': [SimpleNamespace(id='v1', execution_id='e1', state='PASSED')],
        'Execution': [SimpleNamespace(id='e1', task_id='t1', mission_id='m1', model='mod',
                                      effort='low', state='ENDED_ERROR', charged=True)],
    }
    monkeypatch.setattr(outcomes.rows, 'where', lambda conn, cls, **eq: [
        SimpleNamespace(entity=e) for e in tables.get(cls.__name__, ())])
    conn = SimpleNamespace(execute=lambda *a, **k: [])
    (g,) = outcomes.by_model(conn)
    assert (g['executions'], g['passed'], g['unverified']) == (1, 0, 1)


def test_by_context_is_unchanged_and_still_counts_a_pass_on_a_run_that_ended_in_error(monkeypatch):
    # the owner's rule names by_model only; by_context keeps counting the verification as passed
    tables = {
        'Task': [SimpleNamespace(id='t1', kind='k')],
        'Verification': [SimpleNamespace(id='v1', execution_id='e1', state='PASSED')],
        'Execution': [SimpleNamespace(id='e1', task_id='t1', mission_id='m1', model='mod',
                                      effort='low', state='ENDED_ERROR', charged=True)],
    }
    monkeypatch.setattr(outcomes.rows, 'where', lambda conn, cls, **eq: [
        SimpleNamespace(entity=e) for e in tables.get(cls.__name__, ())])
    conn = SimpleNamespace(execute=lambda *a, **k: [])
    (g,) = outcomes.by_context(conn)
    assert (g['executions'], g['passed'], g['unverified']) == (1, 1, 0)


def test_a_model_refusal_is_a_partial_total_and_a_refusal_without_figures_still_has_a_row(db):
    """harnesses/calls.py:64 maps a refused model to `model_unavailable`, a state that did run.
    With figures the row is partial; with none it is basis none. Both keep a row."""
    system, user = _actors(db)
    _permit(db, user, 'pi')
    with_figures = Scripted('pi', [base.CallResult(error='model_unavailable',
                                                   detail='model refused',
                                                   usage={'tokens_in': 4, 'tokens_out': 1})])
    got = _ask(_own(db, system, [with_figures]))
    assert (got.state, got.attempts, got.detail) == ('model_unavailable', 1, 'model refused')
    without = Scripted('pi', [base.CallResult(error='model_unavailable', detail='refused')])
    _ask(_own(db, system, [without]))
    decided = [d.outcome['state'] for d in _decisions(db)]
    assert decided == ['model_unavailable', 'model_unavailable']
    first, second = _ledgers(db)
    assert (first.basis, first.tokens_in, first.tokens_out) == ('partial', 4, 1)
    assert (second.basis, second.tokens_in, second.tokens_out) == ('none', None, None)


def test_source_bytes_sums_the_latest_completed_inspection_of_every_repository(monkeypatch):
    """outcomes.py:247-254: each repository's latest COMPLETED inspection adds its artifact
    size to the source, a FAILED inspection adds nothing, and the ratio is graph over that
    sum. 'abcd' is four bytes of graph; 30 + 70 is the source."""
    sizes = {'a1': 30, 'a2': 70}
    tables = {
        'KnowledgeItem': [SimpleNamespace(project_id='p', state='CONFIRMED', title='abcd',
                                          text='')],
        'Repository': [SimpleNamespace(id=r, project_id='p', removed_at=None)
                       for r in ('r1', 'r2', 'r3')],
        'RepositoryInspection': [
            SimpleNamespace(id='i1', repository_id='r1', state='COMPLETED', payload_sha256='a1'),
            SimpleNamespace(id='i2', repository_id='r2', state='COMPLETED', payload_sha256='a2'),
            SimpleNamespace(id='i3', repository_id='r3', state='FAILED', payload_sha256='a1'),
        ],
    }

    def where(conn, cls, **eq):
        return [SimpleNamespace(entity=e) for e in tables.get(cls.__name__, ())
                if all(getattr(e, k) == v for k, v in eq.items())]

    def get(conn, cls, id_):
        return SimpleNamespace(entity=SimpleNamespace(size=sizes[id_]))

    monkeypatch.setattr(outcomes.rows, 'where', where)
    monkeypatch.setattr(outcomes.rows, 'get', get)
    assert outcomes.graph_size(None) == [
        {'project_id': 'p', 'items': 1, 'graph_bytes': 4, 'source_bytes': 100,
         'ratio': 0.04}]


def _stop_sentinel_file():
    from archeus.infra.paths import stop_sentinel
    os.makedirs(os.path.dirname(stop_sentinel()), exist_ok=True)
    return stop_sentinel()


def test_an_emergency_stop_raised_during_the_first_attempt_stops_the_retry(db):
    """fyq1620: the stop check ran once before the attempt loop, so a retry after an
    invalid answer spawned again while the e-stop was on (calls.py attempt loop)."""
    system, user = _actors(db)
    _permit(db, user, 'pi')

    class StopOnFirst(Scripted):
        def call(self, spec):
            if not self.sent:
                open(_stop_sentinel_file(), 'w').close()
            return super().call(spec)

    scripted = StopOnFirst('pi', [_no_json({'tokens_in': 20, 'tokens_out': 10})])
    try:
        got = _ask(_own(db, system, [scripted]))
    finally:
        if os.path.exists(_stop_sentinel_file()):
            os.remove(_stop_sentinel_file())
    assert len(scripted.sent) == 1
    assert (got.state, got.attempts) == ('unavailable', 1)
    (rd,) = _decisions(db)
    assert rd.outcome['state'] == 'unavailable' and 'the retry did not run: emergency stop' in rd.outcome['reason']
    assert [(led.tokens_in, led.tokens_out) for led in _ledgers(db)] == [(20, 10)]


def test_provider_terms_revoked_during_the_first_attempt_stop_the_retry(db, monkeypatch):
    """fyq1620: the provider-terms gate is read before each spawn, not only before the first."""
    system, user = _actors(db)
    _permit(db, user, 'pi')
    monkeypatch.setattr(OC, 'is_fake_caller', lambda adapter: False)
    terms = iter(['permitted', 'revoked'])
    monkeypatch.setattr(OC, '_terms_state', lambda terms_, harness: next(terms))
    scripted = Scripted('pi', [_no_json({'tokens_in': 20, 'tokens_out': 10})])
    got = _ask(_own(db, system, [scripted]))
    assert len(scripted.sent) == 1
    assert (got.state, got.attempts) == ('gated', 1)
    assert [(led.tokens_in, led.tokens_out) for led in _ledgers(db)] == [(20, 10)]
