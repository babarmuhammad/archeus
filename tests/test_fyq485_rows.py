import contextlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / 'archeus-home'
    monkeypatch.setenv('ARCHEUS_HOME', str(path))
    return path


class _Writer:
    """Records the command names a worker sends; answers the ones that need an id."""

    def __init__(self, answers=None):
        self.names, self.kws = [], {}
        self.answers = answers or {}

    def execute(self, command, kw):
        name = command.__name__
        self.names.append(name)
        self.kws.setdefault(name, []).append(kw)
        return self.answers.get(name)


class _Db:
    def __init__(self, writer):
        self.writer = writer
        self.depth = 0

    @contextlib.contextmanager
    def read(self):
        self.depth += 1
        try:
            yield None
        finally:
            self.depth -= 1


def test_a_writer_closed_raised_by_an_own_call_adapter_propagates(home, monkeypatch):
    from archeus.core import calls
    from archeus.core.application import resources
    from archeus.infra.db.writer import WriterClosed
    from archeus.harnesses import fake
    adapter = fake.FakeCaller(id='fakeh')

    def closing(self, spec):
        raise WriterClosed('core is stopping')
    monkeypatch.setattr(fake.FakeCaller, 'call', closing)
    decision = {'result': 'selected', 'harness_id': 'fakeh', 'account_id': 'a1',
                'account_ref': None, 'model': 'm', 'candidates': []}
    snap = {'accounts': [{'harness': 'fakeh', 'id': 'a1', 'ref': None, 'home_ref': None}]}
    monkeypatch.setattr(resources, 'call_snapshot',
                        lambda *a, **k: ({}, snap, {}))
    writer = _Writer({'record_call_route': {'route_decision_id': 'rd1', 'decision': decision,
                                             'snapshot': snap}})
    own = calls.OwnCalls(_Db(writer), actor=None, callers=[adapter],
                         preference=SimpleNamespace(get=lambda: None))
    with pytest.raises(WriterClosed):
        own.run(purpose='lesson', source={'kind': 'x', 'id': 'x'}, workspace_id='w',
                project_id=None, prompt='p', schema=None, check=None, workdir='.')


def test_an_unreadable_previous_blob_is_no_baseline_not_a_wedged_inspection(home, monkeypatch):
    from archeus.core.world import worker as W
    from archeus.infra.artifacts import store
    writer = _Writer({'begin_inspection': {'inspection_id': 'i1'}})
    w = W.World(_Db(writer), actor=None)
    monkeypatch.setattr(W.inspection, 'inspect', lambda path: ({}, {'models': []}))
    monkeypatch.setattr(W.inspection, 'head_revision', lambda path: 'HEAD2')
    monkeypatch.setattr(store, 'put', lambda data, home=None: 'sha-new')
    monkeypatch.setattr(store, 'get', lambda sha, home=None: (_ for _ in ()).throw(
        FileNotFoundError(sha)))
    monkeypatch.setattr(w, '_previous', lambda repo_id, head: SimpleNamespace(
        payload_sha256='gone', to_dict=lambda: {}))
    monkeypatch.setattr(w, '_assess', lambda *a, **k: None)
    w._inspect(SimpleNamespace(id='r1', path='/repo', project_id='p1'), 'HEAD2', None, None)
    assert writer.names[-1] == 'complete_inspection'
    assert writer.kws['complete_inspection'][0]['diff_from_previous'] is None
    assert 'fail_inspection' not in writer.names


def test_pending_reads_repository_heads_outside_the_read_snapshot(home, monkeypatch):
    from archeus.core.domain import entities
    from archeus.core.world import worker as W
    writer = _Writer()
    db = _Db(writer)
    w = W.World(db, actor=None)
    repo = SimpleNamespace(id='r1', path='/repo', project_id='p1', architecture_state='UNKNOWN',
                           last_revision=None, evaluated_against=None, last_inspection_id=None)

    def where(conn, cls, **kw):
        if cls is entities.Repository:
            return [SimpleNamespace(entity=repo)]
        return []
    seen = []

    def head(path):
        seen.append(db.depth)
        return 'HEAD1'
    monkeypatch.setattr(W.rows, 'where', where)
    monkeypatch.setattr(W.world, 'constraints', lambda conn, project_id: [])
    monkeypatch.setattr(W.drift, 'token', lambda cs: 'tok')
    monkeypatch.setattr(W.world, 'completed_inspection', lambda conn, rid, head: None)
    monkeypatch.setattr(W.inspection, 'head_revision', head)
    assert w.pending() == 1
    assert seen == [0]


def test_status_scrubs_a_non_text_reason_instead_of_raising(monkeypatch):
    from archeus.core.world import status
    homes = SimpleNamespace(_key_rx=None, keys={}, patterns=[])
    assert status._scrubbed(42, homes) == '42'


def test_run_stops_the_core_when_the_banner_cannot_be_written(home, monkeypatch):
    from archeus.core import runtime
    state = {}

    class FakeCore:
        warning = None

        def __init__(self, **kw):
            state['core'] = self
            self.stopped = False

        def start(self):
            pass

        def wait(self):
            return 0

        def stop(self):
            self.stopped = True
    monkeypatch.setattr(runtime, 'Core', FakeCore)

    class Cp1252Out:
        def write(self, text):
            raise UnicodeEncodeError('cp1252', text, 0, 1, 'no em dash')

        def flush(self):
            pass
    with pytest.raises(UnicodeEncodeError):
        runtime.run(out=Cp1252Out(), err=Cp1252Out())
    assert state['core'].stopped


def test_core_stop_joins_the_execution_verify_and_loop_workers_without_pv20(home):
    from archeus.core import runtime
    joined = []

    class Worker:
        def __init__(self, name):
            self.name = name

        def stop(self):
            pass

        def join(self, timeout):
            joined.append(self.name)
            return False
    core = runtime.Core.__new__(runtime.Core)
    import threading
    for name in ('api', 'server', 'metrics', 'automation', 'policy', 'plan', 'verify',
                 'intent', 'knowledge', 'world', 'exec', 'loop', 'pv20', 'db', 'lock',
                 '_log_handler'):
        setattr(core, name, None)
    core.exec, core.verify, core.loop = Worker('exec'), Worker('verify'), Worker('loop')
    core._done = threading.Event()
    core.stop()
    assert sorted(joined) == ['exec', 'loop', 'verify']
