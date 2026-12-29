import sys
import logging
from types import SimpleNamespace

from archeus.core.execution import manager as M

from .test_pins_core_execution_manager import (_binding, _e, _grant_rows, _kw, _live, _mgr,
                                               _mission, _spawn_rig)


def _broker_rig(monkeypatch):
    m = _spawn_rig(monkeypatch, disarms=(False, False))
    # an isolated spawn is refused off Windows, before anything these tests are about
    monkeypatch.setattr(M, 'sys', SimpleNamespace(
        platform='win32', executable=sys.executable, base_prefix=sys.base_prefix))
    m.switches = SimpleNamespace(broker_dispatch=True)
    m.broker = object()
    m.node.isolation = SimpleNamespace(requested=lambda execution_id, adapter: True)
    revoked, released = [], []
    m._broker_grant = lambda e, account, seq: ('brk_tok', 4000, 'd' * 64)
    m._revoke_broker = lambda e, brk: revoked.append(brk)
    m._release_isolation = lambda e: released.append(e.id)
    monkeypatch.setattr(M.staging, 'stage', lambda source, hook: 'C:/staged')
    def denied(e):
        raise PermissionError(13, 'sharing violation')
    m._offset = denied
    return m, revoked, released


def test_an_unreadable_stream_at_spawn_ends_charged_and_releases_what_it_took(monkeypatch, caplog):
    m, revoked, released = _broker_rig(monkeypatch)
    e = _e()
    with caplog.at_level(logging.ERROR, logger='archeus.execution'):
        assert m._spawn(e, _mission()) is True
    refused = _kw(m, 'refuse')
    assert len(refused) == 1
    assert refused[0]['stop_reason'] == 'workspace'
    assert 'PermissionError' in refused[0]['reason']
    assert revoked == [('brk_tok', 4000, 'd' * 64)]
    assert released == [e.id]
    assert [r.getMessage() for r in caplog.records].count(
        'the stream could not be read at spawn: PermissionError') == 1
    assert 'record_process' not in [n for n, _ in m.calls]


def test_a_harness_unregistered_since_the_grant_is_logged_once_per_execution(monkeypatch, caplog):
    m = _mgr()
    e = _live()
    _grant_rows(monkeypatch, m, e)

    def gone(harness_id):
        raise KeyError(harness_id)
    m.registry = SimpleNamespace(get=gone)
    binding = _binding(execution_id=e.id)
    with caplog.at_level(logging.WARNING, logger='archeus.execution'):
        assert m.broker_live(binding, 'b' * 64) is False
        assert m.broker_live(binding, 'b' * 64) is False
    lines = [r.getMessage() for r in caplog.records if binding.harness_id in r.getMessage()]
    assert lines == ['execution %s: harness_unregistered:%s' % (e.id, binding.harness_id)]
