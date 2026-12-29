"""Fixes from triage fyq1025 (Qwen T-2554 F4, F7; T-2552 F7, F8). Each test fails on 65353a3f."""
import os
from types import SimpleNamespace

import pytest

from archeus.core import homes as homes_mod
from archeus.core.application import resources as R
from archeus.core.execution.manager import ExecutionManager
from claude_sessions import jsonstore


class _FakeHomes:
    def __init__(self, *a, **k):
        self.patterns = []
        self.norms = set()


class _FakeRegistry:
    def __init__(self, adapters):
        self._adapters = adapters

    def ids(self):
        return list(self._adapters)

    def get(self, i):
        return self._adapters[i]


def test_homes_skips_an_adapter_with_no_default_account(monkeypatch):
    monkeypatch.setattr(homes_mod, 'Homes', _FakeHomes)
    monkeypatch.setattr(R, 'rows', SimpleNamespace(where=lambda conn, entity, **kw: []))
    monkeypatch.setattr(R, '_decision_homes', lambda conn: ({}, _FakeHomes()))
    reg = _FakeRegistry({'none': SimpleNamespace(default_account=lambda: None)})
    R.homes(None, reg, ())          # an AttributeError here stops every accounts listing


@pytest.mark.parametrize('bad', [None, '60', True])
def test_start_timeout_and_lost_after_are_refused_unless_finite_seconds(bad):
    work = SimpleNamespace(policy=None, missions=None, router=None)
    with pytest.raises((TypeError, ValueError)):
        ExecutionManager(None, actor=None, registry=None, work=work, node=object(),
                         start_timeout=bad)
    with pytest.raises((TypeError, ValueError)):
        ExecutionManager(None, actor=None, registry=None, work=work, node=object(),
                         lost_after=bad)


@pytest.mark.xfail(strict=True, reason='OWNER: jsonstore.load quarantines a valid file that '
                   'json cannot parse (RecursionError); the pinned 200k-bracket test needs '
                   'the same outcome for an unclosed file')
def test_a_valid_state_file_too_deep_to_parse_is_left_in_place(tmp_path, monkeypatch):
    monkeypatch.setattr(jsonstore, 'unreadable', set())

    def too_deep(fp):
        raise RecursionError('maximum recursion depth exceeded')

    p = tmp_path / 'archeus.json'
    p.write_text('{"a": 1}', encoding='utf-8')
    monkeypatch.setattr(jsonstore.json, 'load', too_deep)
    jsonstore.load(str(p), expect=dict)
    assert p.exists()


def test_a_quarantined_copy_of_a_state_file_is_made_private(tmp_path, monkeypatch):
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    modes = []
    monkeypatch.setattr(jsonstore.os, 'chmod', lambda path, mode: modes.append((path, mode)))
    p = tmp_path / 'archeus.json'
    p.write_text('{"provider_api_key": "x"', encoding='utf-8')     # truncated
    jsonstore.load(str(p), expect=dict)
    dest = jsonstore.last_corruption[os.path.abspath(str(p))]
    assert dest and (dest, 0o600) in modes


@pytest.fixture
def db(archeus_home):
    from archeus.infra.db import Database
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


@pytest.mark.xfail(strict=True, reason='OWNER: register_device supersede revokes every ACTIVE '
                   'device holding the slot, whichever principal it belongs to')
def test_a_slot_taken_by_another_principal_does_not_revoke_that_device(db):
    """Recommendation: scope the supersede to the registering principal (or a
    `<principal>:<slot>` namespace). The pinned slot test in
    test_gaps_core_application_commands.py uses one actor, so the owner decides."""
    import hashlib
    from archeus.core.application import commands
    from archeus.core.domain import entities, ids
    from archeus.core.domain.values import Ref
    from archeus.infra.db import rows

    def register(actor):
        token = hashlib.sha256(ids.new_id('device').encode()).hexdigest()
        return db.writer.execute(commands.register_device, dict(
            actor=actor, name='c', platform='web', token_hash=token, scopes=('observe',),
            supersede='desktop shell'))

    mine = register(Ref('user_device', ids.new_id('principal')))
    register(Ref('user_device', ids.new_id('principal')))
    with db.read() as c:
        assert rows.get(c, entities.Device, mine['device_id']).entity.state == 'ACTIVE'


def test_a_registry_line_without_a_pid_does_not_stall_reconcile():
    """A corrupt registry line is unconfirmed: nothing is tombstoned or ended, the
    execution stays watched (Q91 reverses T-2554 F11's "as good as no line"; the LOST
    limit is pinned in test_p24_fyq1231_unconfirmed_grace.py)."""
    from types import SimpleNamespace
    from archeus.core.domain import ids
    from archeus.core.execution.manager import ExecutionManager

    class _Node:
        def files(self, execution_id):
            return (None, {'create_time': 7.0, 'process_seq': 1}, False)

        def alive(self, handle):
            return False

        def _registry(self, line):
            pass

    m = ExecutionManager.__new__(ExecutionManager)
    m._procs, m._noted, m._isolation_fault = {}, set(), None
    m._unconfirmed_since = {}
    m.node = _Node()
    m.calls = []
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {'refused': False}
    m._adapter = lambda e, handle=None: pytest.fail('the adapter must not be reached')
    m._reload = lambda e: e
    m._tombstone = lambda e: m.calls.append(('tombstone', {}))
    e = SimpleNamespace(id=ids.new_id('execution'), state='RUNNING', isolated=False,
                        process_seq=1, pid=None, usage=None, stream_offset=0, stop_reason=None,
                        context=None)
    assert m._reconcile_one(e, False) is False
    assert m.calls == []
