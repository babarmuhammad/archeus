"""R52 probes for the Qwen T-2210 review, execution manager and origin classifier.

Source: archeus/core/execution/origin.py (classify), archeus/core/execution/manager.py
(_tail, _billed, _ceilings). Each strict xfail names the file:line that raises, and runs
the claimed input through the real function with only the store and the usage feed faked.
"""

import contextlib
from types import SimpleNamespace

import pytest

from archeus.core.execution import manager as M
from archeus.core.execution import origin
from archeus.core.execution.manager import ExecutionManager


def _bare_manager():
    return object.__new__(ExecutionManager)


@pytest.mark.xfail(strict=True, raises=KeyError, reason='origin.py:29 classify indexes the kinds '
                   'table with the first letter of every import line; a git rename R is not in it, '
                   'so one line aborts the whole tick (T-2210 F1)')
def test_a_rename_line_in_the_import_does_not_raise():
    origin.classify(['R  old.py -> new.py'], 1)


@pytest.mark.xfail(strict=True, raises=KeyError, reason='manager.py:613 _tail reads ev[\'model\'] '
                   'with no guard on a model event that lacks the key (T-2210 F2)')
def test_a_model_event_without_a_model_name_does_not_stop_the_pass():
    class Adapter:
        def inspect(self, handle, offset):
            return SimpleNamespace(events=[{'type': 'model'}], offset=offset + 1)

    m = _bare_manager()
    e = SimpleNamespace(id='e1', account_id=None)
    p = {'adapter': Adapter(), 'handle': None, 'offset': 0, 'served': None, 'events': 0,
         'lines': [], 'usage': None}
    m._tail(e, p)


@pytest.mark.xfail(strict=True, raises=KeyError, reason='manager.py:1303 _billed indexes billed[0] '
                   'on a mapping with one key, a KeyError (T-2210 F2)')
def test_billed_with_one_mapped_model_does_not_raise():
    assert M._billed({'model': 'm'}, {'a': 1}) is None


@pytest.mark.xfail(strict=True, raises=TypeError, reason='manager.py:933 math.isnan(v) on a None '
                   'or string usage window raises TypeError inside the tick (T-2210 F3)')
def test_a_non_numeric_usage_window_does_not_stop_the_ceiling_pass(monkeypatch):
    account = SimpleNamespace(id='acc1', harness_id='h', home_ref='r', allocation_pct=90)
    policy = SimpleNamespace(entity=SimpleNamespace(allocation_pct=90))

    class DB:
        def read(self):
            return contextlib.nullcontext(object())

    monkeypatch.setattr(M.rows, 'get', lambda conn, cls, i: SimpleNamespace(entity=account))
    monkeypatch.setattr(M.rows, 'where', lambda conn, cls, **kw: [policy])
    m = _bare_manager()
    m.db = DB()
    m.usage = SimpleNamespace(read=lambda q: {'windows': {'5h': None}})
    m._do = lambda fn, **kw: None
    m._stop_account = lambda *a, **kw: None
    m._ceilings([SimpleNamespace(account_id='acc1', state='RUNNING')])


@pytest.mark.xfail(strict=True, raises=ValueError, reason='manager.py:926 (pol,) = rows.where(...) '
                   'unpacks exactly one ResourcePolicy; an account with no policy row raises '
                   'ValueError inside the tick (T-2210 F3)')
def test_an_account_without_a_resource_policy_row_does_not_stop_the_ceiling_pass(monkeypatch):
    account = SimpleNamespace(id='acc1', harness_id='h', home_ref='r', allocation_pct=90)

    class DB:
        def read(self):
            return contextlib.nullcontext(object())

    monkeypatch.setattr(M.rows, 'get', lambda conn, cls, i: SimpleNamespace(entity=account))
    monkeypatch.setattr(M.rows, 'where', lambda conn, cls, **kw: [])
    m = _bare_manager()
    m.db = DB()
    m.usage = SimpleNamespace(read=lambda q: {'windows': {'5h': 10}})
    m._do = lambda fn, **kw: None
    m._stop_account = lambda *a, **kw: None
    m._ceilings([SimpleNamespace(account_id='acc1', state='RUNNING')])
