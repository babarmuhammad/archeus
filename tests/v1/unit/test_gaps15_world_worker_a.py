"""T-1504: gap probes for archeus/core/world/worker.py's inspect and assess steps, with every seam faked.

Probes already pinned by test_gaps_core_world_worker.py (pass_once stop, extractor bug,
vanished repository, revision moved during the walk, capped revision, corrupt previous
payload, unverifiable payload, backoff) are not repeated here.
"""

import contextlib
import logging
from types import SimpleNamespace

import pytest

from archeus.core.application import lifecycle, world
from archeus.core.world import drift, inspection
from archeus.core.world.worker import World
from archeus.infra.artifacts import store as artifacts


class _Db:
    @contextlib.contextmanager
    def read(self):
        yield None


def _worker(calls, answer=None):
    w = World(_Db(), actor='actor-1')

    def run(command, **kw):
        calls.append((command, kw))
        if command is world.begin_inspection:
            return {'inspection_id': 'I1'}
        return answer(command, kw) if answer else {}
    w._run = run
    return w


def _assess_inputs(monkeypatch):
    seen = {}
    monkeypatch.setattr(world, 'constraints', lambda conn, pid: ('CS', pid))
    monkeypatch.setattr(drift, 'evaluate', lambda payload, cs: seen.update(
        payload=payload, cs=cs) or ['finding'])
    monkeypatch.setattr(drift, 'token', lambda cs: 'TOK-%s' % (cs[0],))
    return seen


def test_a_lost_race_on_the_assessment_is_logged_and_not_raised(monkeypatch, caplog):
    """worker.py:174-177: record_assessment's VersionConflict (constraints changed after the
    read) is logged at info and swallowed; the next pass evaluates again."""
    _assess_inputs(monkeypatch)

    def lose(command, kw):
        raise lifecycle.VersionConflict('pj', 'OLD', 'NEW')
    w = _worker([], answer=lose)
    repo = SimpleNamespace(id='R1', project_id='pj')
    with caplog.at_level(logging.INFO, logger='archeus.core'):
        assert w._assess(repo, 'I1', {'k': 1}) is None
    assert 'world lost a race on R1' in caplog.text


def test_an_assessment_failure_that_is_not_a_race_reaches_the_caller(monkeypatch):
    """worker.py:174 (`except errors.LOST_RACE`): only a race is caught; any other error
    from record_assessment propagates and is not written as a race."""
    _assess_inputs(monkeypatch)

    def fail(command, kw):
        raise RuntimeError('store down')
    w = _worker([], answer=fail)
    with pytest.raises(RuntimeError, match='store down'):
        w._assess(SimpleNamespace(id='R1', project_id='pj'), 'I1', {'k': 1})


def test_assess_without_a_payload_reads_it_from_the_artifact_at_payload_sha256(monkeypatch):
    """worker.py:166-167: a plan 'assess' item carries only the finished inspection row, so
    the payload is loaded from the artifact store at the row's payload_sha256."""
    seen = _assess_inputs(monkeypatch)
    got = {}

    def get(sha):
        got['sha'] = sha
        return b'{"k":1}'
    monkeypatch.setattr(artifacts, 'get', get)
    calls = []
    w = _worker(calls)
    row = SimpleNamespace(entity=SimpleNamespace(id='I9', payload_sha256='SHA9'))
    w._assess(SimpleNamespace(id='R1', project_id='pj'), row)
    assert got == {'sha': 'SHA9'}
    assert seen['payload'] == {'k': 1}
    command, kw = calls[-1]
    assert (command, kw['inspection_id']) == (world.record_assessment, 'I9')


def test_the_assessment_is_evaluated_against_the_constraints_and_records_their_token(monkeypatch):
    """worker.py:170-173: drift.evaluate gets the payload and the project's constraints,
    and record_assessment is told the token of those same constraints."""
    seen = _assess_inputs(monkeypatch)
    calls = []
    w = _worker(calls)
    w._assess(SimpleNamespace(id='R1', project_id='pj'), 'I1', {'k': 1})
    assert seen == {'payload': {'k': 1}, 'cs': ('CS', 'pj')}
    command, kw = calls[-1]
    assert command is world.record_assessment
    assert (kw['findings'], kw['evaluated_against'], kw['repository_id']) == (
        ['finding'], 'TOK-CS', 'R1')


def _inspect_rig(monkeypatch, payload):
    monkeypatch.setattr(inspection, 'inspect', lambda path: ('OBS', payload))
    monkeypatch.setattr(inspection, 'head_revision', lambda path: 'H')
    stored = {}

    def put(data):
        stored['data'] = data
        return 'SHA'
    monkeypatch.setattr(artifacts, 'put', put)
    calls = []
    w = _worker(calls)
    w._assess = lambda *a, **k: None
    return w, calls, stored


def test_a_first_inspection_stores_sorted_compact_json_and_no_diff(monkeypatch):
    """worker.py:151-158: the payload is stored as sorted-key compact JSON; its sha and size
    reach complete_inspection; with no previous inspection the change is None and the
    models list is empty, and diff/models_added are never called."""
    w, calls, stored = _inspect_rig(monkeypatch, {'b': 1, 'a': [1, 2]})
    w._previous = lambda repository_id, head: None
    w._inspect(SimpleNamespace(id='R1', path='/r', project_id='pj'), 'H', None, None)
    assert stored['data'] == b'{"a":[1,2],"b":1}'
    command, kw = calls[-1]
    assert command is world.complete_inspection
    assert kw == {'inspection_id': 'I1', 'observation': 'OBS',
                  'payload_sha256': 'SHA', 'payload_size': len(stored['data']),
                  'diff_from_previous': None, 'models_added': []}


def test_a_previous_inspection_feeds_its_payload_row_and_obs_to_diff_and_models(monkeypatch):
    """worker.py:155-158: with a previous COMPLETED inspection, its stored payload is the
    'before' of inspection.diff (given the previous row as a dict and this observation)
    and of models_added; their results are what complete_inspection records."""
    w, calls, _ = _inspect_rig(monkeypatch, {'b': 1})
    previous = SimpleNamespace(payload_sha256='PSHA', to_dict=lambda: {'row': 1})
    w._previous = lambda repository_id, head: previous
    monkeypatch.setattr(artifacts, 'get', lambda sha: b'{"a":1}' if sha == 'PSHA' else None)
    seen = {}
    monkeypatch.setattr(inspection, 'diff', lambda *a: seen.setdefault('diff', a) and 'CHG')
    monkeypatch.setattr(inspection, 'models_added',
                        lambda before, payload: seen.setdefault('models', (before, payload))
                        and ['m'])
    w._inspect(SimpleNamespace(id='R1', path='/r', project_id='pj'), 'H', None, None)
    assert seen['diff'] == ({'a': 1}, {'b': 1}, {'row': 1}, 'OBS')
    assert seen['models'] == ({'a': 1}, {'b': 1})
    kw = calls[-1][1]
    assert (kw['diff_from_previous'], kw['models_added']) == ('CHG', ['m'])


class _BusyWriter:
    def execute(self, command, args):
        raise RuntimeError('2 commands already queued')


def test_fyq5_a_failed_event_log_prune_does_not_end_the_sweep():
    """Qwen F5: retain() runs before the sweep on the worker thread. A prune that cannot
    be queued must be logged, not raised: the exception would end the engine's pass loop."""
    w = World(SimpleNamespace(read=_Db().read, writer=_BusyWriter()), actor='actor-1')
    w._run = lambda command, **kw: {'failed': 0}
    assert w.sweep() == 0
    assert w.pruned_at is not None


def test_an_unreadable_payload_is_no_progress_so_the_runtime_waits(monkeypatch):
    # world/worker.py pass_once() (T-2803 F1): an unreadable payload is no assessment, but the
    # pass still reported changed, so the runtime ran the next pass at once: a spin
    w = World(_Db(), actor='actor-1')
    repo = SimpleNamespace(id='R1', project_id='pj', path='/repo')
    insp = SimpleNamespace(entity=SimpleNamespace(id='I1', payload_sha256='sha'))

    def gone(_sha):
        raise OSError('payload blob missing')
    monkeypatch.setattr(artifacts, 'get', gone)
    monkeypatch.setattr(w, '_run', lambda command, **kw: {})     # the count is a writer command
    monkeypatch.setattr(w, 'retain', lambda: None)
    monkeypatch.setattr(w, '_heads', lambda: {})
    monkeypatch.setattr(w, 'plan', lambda conn, heads: [
        ('assess', SimpleNamespace(entity=repo), {'inspection': insp})])
    assert w.pass_once() == {'changed': False, 'done': 1}


def test_the_runtime_poll_interval_is_the_one_the_world_pause_uses():
    # world/worker.py (T-2803 F4): UNCOUNTED_PAUSE_S was a copy of runtime's WORLD_POLL_S
    from archeus.core import runtime
    from archeus.core.world import worker as WORLD
    assert runtime.WORLD_POLL_S is WORLD.WORLD_POLL_S
    assert WORLD.UNCOUNTED_PAUSE_S == WORLD.WORLD_POLL_S
