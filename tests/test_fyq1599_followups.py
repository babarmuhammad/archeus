"""fyq1599 follow-ups (owner answers Q323, Q328, Q330, 2026-12-14): a None policy value is
a 400 and a partial update still works; a harness whose discover() raised says so; a
RUNNING execution whose body cannot be read is a doctor finding that names its id."""
from types import SimpleNamespace

import pytest

from archeus.api import routes
from archeus.core import doctor as doc
from archeus.core.application import resources
from archeus.core.execution import manager
from archeus.infra.db import connection, migrate


class _NoWrites:
    """A transaction that must not be touched: any call is a write attempt."""

    def __getattr__(self, name):
        raise AssertionError('a refused policy update reached the transaction: %s' % name)


@pytest.fixture
def no_auth(monkeypatch):
    monkeypatch.setattr(resources, '_user', lambda actor, what: None)
    monkeypatch.setattr(resources.lifecycle, 'load', lambda tx, cls, id: None)


# Q323: an explicit None is refused with ValueError (400) before anything is written

def test_fyq1599_q323_an_explicit_none_policy_value_is_refused_and_writes_nothing(no_auth):
    with pytest.raises(ValueError):
        resources.set_resource_policy(_NoWrites(), actor=None, account_id='a1', priority=None)


# Q323: the route passes only the keys the body sends, so a partial update still works

class _Db:
    def read(self):
        class _Ctx:
            def __enter__(self_inner):
                return None

            def __exit__(self_inner, *a):
                return False
        return _Ctx()


def _req(body, captured, run=None):
    def default_run(fn, kwargs, **_):
        captured.update(kwargs)
        return {}
    api = SimpleNamespace(db=_Db(), resources=SimpleNamespace(
        usage_measures=lambda harness_id, home_ref: ()))
    return SimpleNamespace(body=body, params={'id': 'a1'}, api=api,
                           run=run or default_run)


@pytest.fixture
def account(monkeypatch):
    monkeypatch.setattr(routes.queries, 'get_account',
                        lambda conn, id: {'harness_id': 'h1', 'home_ref': None})


def test_fyq1599_q323_a_partial_policy_update_sends_only_the_keys_in_the_body(account):
    captured = {}
    routes.set_resource_policy(_req({'priority': 3}, captured))
    assert captured['priority'] == 3
    assert 'allocation_pct' not in captured and 'consumption' not in captured


def test_fyq1599_q323_an_explicit_none_in_the_route_is_refused_before_any_write(account,
                                                                              no_auth):
    def run(fn, kwargs, **_):
        return fn(_NoWrites(), actor=None, **kwargs)
    with pytest.raises(ValueError):
        routes.set_resource_policy(_req({'priority': None}, {}, run=run))


# Q330: the harness view says whether discover() failed

class _Adapter:
    def __init__(self, fail):
        self.id, self.fail = 'h1', fail

    def discover(self):
        if self.fail:
            raise RuntimeError('boom')
        return SimpleNamespace(installed=False, version=None)


def test_fyq1599_q330_the_harness_view_is_unprobed_when_discover_raised():
    assert resources.harness_view(_Adapter(fail=True), exempt=False)['unprobed'] is True


def test_fyq1599_q330_the_harness_view_is_probed_when_discover_answered():
    assert resources.harness_view(_Adapter(fail=False), exempt=False)['unprobed'] is False


# Q328: a RUNNING execution whose body cannot be read is a doctor finding that names it

class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0]

    def __iter__(self):
        return iter(self.rows)


class _Conn:
    def execute(self, sql, *a):
        if 'integrity_check' in sql:
            return _Rows([('ok',)])
        if 'MAX(seq)' in sql:
            return _Rows([(0,)])
        if "state = 'RUNNING'" in sql:
            return _Rows([('x1', '[not json')])
        return _Rows([])

    def close(self):
        pass


def test_fyq1599_q328_doctor_names_a_running_execution_with_an_unreadable_body(
        tmp_path, monkeypatch, capsys):
    db = tmp_path / 'archeus.db'
    db.write_bytes(b'')
    hook = tmp_path / 'hook.py'
    hook.write_text('x = 1\n', encoding='utf-8')
    monkeypatch.setattr(connection, 'db_path', lambda: str(db))
    monkeypatch.setattr(connection, 'inspect', lambda path: _Conn())
    monkeypatch.setattr(migrate, 'version', lambda conn: 1)
    monkeypatch.setattr(migrate, 'migrations', lambda: [(1, 'x')])
    monkeypatch.setattr(manager, 'HOOK', str(hook))
    code = doc.doctor()
    out = capsys.readouterr().out
    assert 'FINDING execution x1 RUNNING' in out
    assert code & doc.DOCTOR_UNREADABLE
