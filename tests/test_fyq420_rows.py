"""fyq420 rows: each test fails on the defect its row names.

Nothing here opens a database, a socket or a real config dir: the step-up request
and the Homes rows are stand-ins.
"""

import logging
import sys
import types

import pytest

from archeus.api import routes
from archeus.core.application import resources
from archeus.core.homes import scrub_text

HOME = '/mnt/c/Users/alice/.claude'
WTXT = 'backup at C:\\Users\\alice\\.claude\\projects\\a.jsonl'
PTXT = 'backup at ' + HOME + '/projects/a.jsonl'
SCRUBBED = 'backup at its home/projects/a.jsonl'


class _StepUp:
    def begin(self, device):
        return False

    def locked(self, device):
        return True

    def lock_of(self, device):
        return 900.0, 900


class _Req:
    principal = {'device_id': 'dev-fyq420', 'origin': 'paired', 'paired': True}

    def __init__(self):
        self.api = types.SimpleNamespace(step_up=_StepUp())

    def run(self, *a, **k):
        raise RuntimeError('revoke is down')


class _FifthWrongPin(_StepUp):
    def failed(self, device):
        return True


def test_failed_lockout_audit_write_is_logged_with_the_device(caplog, monkeypatch):
    # Stale since A-PIN-1206e (merge 8e4ce25b): no device revoke any more; the owed
    # lockout row's failed write is what gets logged, with the device.
    monkeypatch.setattr(routes, '_owed_audit', {})
    req = _Req()
    req.api.step_up = _FifthWrongPin()
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        routes._step_up_failed(req)
        with pytest.raises(routes.Refused) as refused:
            routes._with_step_up(req, 'pin', lambda verdict: None)
    assert refused.value.status == 429
    assert any('dev-fyq420' in r.getMessage() and r.levelno == logging.WARNING
               for r in caplog.records)


def _build(monkeypatch, home):
    monkeypatch.setattr(resources, 'rows', types.SimpleNamespace(
        where=lambda conn, cls, **kw: [
            types.SimpleNamespace(entity=types.SimpleNamespace(home_ref=home))]
        if cls is resources.entities.Account else [],
        listed=lambda conn, cls, **kw: []))
    return resources.homes(types.SimpleNamespace(), None, (), shorts=lambda _: None)


def test_windows_spelling_of_a_posix_home_scrubs_on_a_posix_core(monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'linux')
    h = _build(monkeypatch, HOME)
    assert scrub_text(WTXT, h) == 'backup at its home\\projects\\a.jsonl'


def test_posix_spelling_still_scrubs_on_a_posix_core(monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'linux')
    h = _build(monkeypatch, HOME)
    assert scrub_text(PTXT, h) == SCRUBBED
