"""FYQ-437: rows from the Qwen audit T-9098..9200 that still hold on the current code.

Each test fails before its guard and passes after it."""

import contextlib
import time
from types import SimpleNamespace

import pytest

from archeus.core.application import errors
from archeus.core.application import sessions as S
from archeus.core.execution import manager as M
from archeus.core.execution.manager import ExecutionManager
from archeus.core.sessions import service as SV
from v1.unit import test_gaps_core_sessions_service as g
from v1.unit.test_gaps_core_verification_reviewer import _Rig


@pytest.fixture
def rig(tmp_path, monkeypatch):
    work = tmp_path / 'work'
    work.mkdir()
    r = g.Rig(work)
    monkeypatch.setattr(SV, 'rows', r.rows)
    return r


@pytest.fixture
def reviewer_rig():
    r = _Rig()
    yield r
    r.close()


# ── 9122 F4: a vanish that fails is not reported as a move ──

def test_a_vanish_that_fails_is_not_reported_as_moved(rig, monkeypatch):
    rig.session(state='OPEN', provider_session_ref='ref-gone')
    rig.fa.locate = lambda ref, home, cwd: None
    real_do = rig.service._do

    def do(command, *a, **kw):
        if command is S.vanished:
            raise RuntimeError('writer busy')
        return real_do(command, *a, **kw)
    monkeypatch.setattr(rig.service, '_do', do)
    assert rig.service.sweep()['moved'] == []


# ── 9195 F6: a lost race on one account does not end the ceiling pass ──

def _ceiling_pass(monkeypatch, usage, stop_raises):
    monkeypatch.setattr(M.rows, 'get', lambda r, kind, id_: SimpleNamespace(entity=SimpleNamespace(
        id=id_, harness_id='fake', home_ref=None)))
    monkeypatch.setattr(M.rows, 'where', lambda r, kind, account_id: [
        SimpleNamespace(entity=SimpleNamespace(allocation_pct=80))])
    stops = []
    m = ExecutionManager.__new__(ExecutionManager)
    m.db = SimpleNamespace(read=contextlib.nullcontext)
    m._do = lambda command, **kw: None
    m.usage = SimpleNamespace(read=lambda a: usage[a['id']])

    def stop(aid, reason, why):
        if aid in stop_raises:
            raise errors.LOST_RACE[2](aid, 1, 2)
        stops.append((aid, reason))
    m._stop_account = stop
    m._ceilings([SimpleNamespace(account_id=a, state='RUNNING') for a in usage])
    return stops


def test_a_lost_race_on_one_account_does_not_skip_the_others(monkeypatch):
    full = {'windows': {'5h': 90.0}, 'observed_at': time.time(), 'source': 'feed'}
    usage = {'a_race': full, 'b_breach': full}
    assert _ceiling_pass(monkeypatch, usage, stop_raises={'a_race'}) == [('b_breach', 'ceiling')]


# ── 9197 2: the review prompt scrubs the user-profile paths in mission text ──

def test_the_review_prompt_scrubs_a_profile_path_in_the_objective(reviewer_rig):
    r = reviewer_rig
    mid = r.mission(objective='Fix the build under C:\\Users\\alice\\proj')
    r.plan(mid)
    assert 'alice' not in r.prompt(mid)
