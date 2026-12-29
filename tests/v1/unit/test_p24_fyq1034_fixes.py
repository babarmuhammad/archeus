import sys
import contextlib
import io
import os
from types import SimpleNamespace

import pytest

from archeus.cli.tui import client as C
from archeus.core.application import resources
from archeus.core.domain import ids
from archeus.core.execution import manager as M

from .test_pins_core_execution_manager import _binding, _e, _grant_rows, _live, _mgr

EID = ids.new_id('execution')


def test_an_adapter_error_persisted_as_a_note_drops_the_home_path():
    text = resources._adapter_error(OSError('cannot read C:/Users/alice/.codex/auth.json'))
    assert 'alice' not in text
    assert text.startswith('OSError: ')


def test_a_stream_id_in_non_ascii_digits_is_ignored():
    core = C.Core.__new__(C.Core)
    wire = io.BytesIO('id: \u0663\nevent: message\ndata: 1\n\n'.encode('utf-8'))
    core._open = lambda *a, **k: contextlib.nullcontext(wire)
    frames = [f for f in core.events() if f.get('event') != C.OPENED]
    assert frames == [{'event': 'message', 'data': 1}]


def test_an_unreadable_stream_at_spawn_raises_instead_of_reading_from_zero(monkeypatch):
    def denied(path):
        raise PermissionError(13, 'sharing violation')
    monkeypatch.setattr(os.path, 'getsize', denied)
    with pytest.raises(PermissionError):
        M.ExecutionManager._offset(SimpleNamespace(id=EID))


def test_a_missing_stream_at_spawn_starts_at_zero(monkeypatch):
    def missing(path):
        raise FileNotFoundError(2, 'no stream yet')
    monkeypatch.setattr(os.path, 'getsize', missing)
    assert M.ExecutionManager._offset(SimpleNamespace(id=EID)) == 0


def test_a_harness_unregistered_since_the_grant_denies_without_raising(monkeypatch):
    m = _mgr()
    e = _live()
    _grant_rows(monkeypatch, m, e)

    def gone(harness_id):
        raise KeyError(harness_id)
    m.registry = SimpleNamespace(get=gone)
    assert m.broker_live(_binding(execution_id=e.id), 'b' * 64) is False


def test_an_unreadable_stream_after_the_broker_grant_revokes_the_grant(monkeypatch):
    from .test_pins_core_execution_manager import _mission, _spawn_rig
    m = _spawn_rig(monkeypatch, disarms=(False, False))
    # an isolated spawn is refused off Windows, before the broker grant this test is about
    monkeypatch.setattr(M, 'sys', SimpleNamespace(
        platform='win32', executable=sys.executable, base_prefix=sys.base_prefix))
    m.switches = SimpleNamespace(broker_dispatch=True)
    m.broker = object()
    m.node.isolation = SimpleNamespace(requested=lambda execution_id, adapter: True)
    revoked = []
    m._broker_grant = lambda e, account, seq: ('brk_tok', 4000, 'd' * 64)
    m._revoke_broker = lambda e, brk: revoked.append(brk)

    def denied(e):
        raise PermissionError(13, 'sharing violation')
    m._offset = denied
    monkeypatch.setattr(M.staging, "stage", lambda source, hook: "C:/staged")
    assert m._spawn(_e(), _mission()) is True
    assert revoked == [('brk_tok', 4000, 'd' * 64)]
