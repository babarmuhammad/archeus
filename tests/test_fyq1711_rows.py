"""fyq1711: owner rows Q434, Q347 a, Q350 a, Q353 a and Q335 a."""

import os

import pytest

from archeus.api import auth
from archeus.core.application import sessions as S
from archeus.core.automation import matcher
from archeus.core.sessions import service as SV
from archeus.core.verification import reviewer
from archeus.harnesses.sessions import ClaudeCodeSessions
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from v1.integration.test_skeleton import core  # noqa: F401 (fixture)
from v1.unit import test_gaps_core_sessions_service as g

from test_fyq1606_handback_review import _reviewing_with_open_hand_back, _record_accept, worker

DAY = 86400


def _lock(f, device='d'):
    for _ in range(f.LIMIT):
        f.failed(device)
    return f.lock_of(device)[0]


def _proved_after(gap):
    now = [0.0]
    f = auth.StepUpFailures(clock=lambda: now[0])
    _lock(f)
    now[0] = f.WAIT_S + 1
    _lock(f)                                    # the second lockout, armed here
    now[0] += gap
    f.reset('d')
    return f


def test_a_correct_pin_a_day_after_the_last_lockout_brings_the_first_wait_back():
    f = _proved_after(DAY)
    assert _lock(f) == f.WAIT_S


def test_a_correct_pin_inside_a_day_of_the_last_lockout_keeps_the_repeats():
    f = _proved_after(DAY - 1)
    assert _lock(f) == 4 * f.WAIT_S


@pytest.mark.parametrize('op', ['glob', 'not_glob'])
def test_a_value_longer_than_the_cap_passes_no_glob_test(op):
    pattern = 'a*' if op == 'glob' else 'b*'
    trigger = {'kind': 'event', 'type': 't', 'where': {'k': {op: pattern}}}
    assert matcher.matches(trigger, 't', {'k': 'a' * matcher.MAX_VALUE})[0] is True
    assert matcher.matches(trigger, 't', {'k': 'a' * (matcher.MAX_VALUE + 1)}) == (False, None)


def test_an_exact_value_longer_than_the_cap_still_compares():
    long = 'a' * (matcher.MAX_VALUE + 1)
    trigger = {'kind': 'event', 'type': 't', 'where': {'k': long}}
    assert matcher.matches(trigger, 't', {'k': long})[0] is True


def test_a_review_with_nothing_executed_is_not_independent():
    assert reviewer.independent(('fake', 'acc_1', 'm-large'), []) is False


@pytest.fixture
def rig(tmp_path, monkeypatch):
    work = tmp_path / 'work'
    work.mkdir()
    r = g.Rig(work)
    monkeypatch.setattr(SV, 'rows', r.rows)
    return r


def _broken(ref, home, cwd):
    raise PermissionError('/private/path')


def test_a_resume_whose_session_cannot_be_checked_is_refused_and_moves_nothing(rig):
    s = rig.session(state='OPEN')
    rig.fa.locate = _broken
    with pytest.raises(SV.Refused) as e:
        rig.service.resume(g.SYSTEM, session_id=s.id, request_id='r1')
    assert 'could not be checked' in str(e.value) and '/private' not in str(e.value)
    assert rig.calls(S.vanished) == [] and rig.calls(S.resume) == [] and s.state == 'OPEN'


def test_a_handoff_whose_source_cannot_be_checked_is_refused(rig):
    s = rig.session(state='OPEN')
    rig.fa.locate = _broken
    with pytest.raises(SV.Refused, match='could not be checked'):
        rig.service.handoff(g.SYSTEM, source_session_id=s.id, request_id='r1',
                            harness_id='fake_b')
    assert rig.calls(S.handoff) == []


def test_a_transcript_that_cannot_be_read_is_an_error_not_an_absence(tmp_path, monkeypatch):
    home, cwd = tmp_path / 'home', str(tmp_path / 'work')
    (home / 'projects').mkdir(parents=True)
    real = os.stat

    def stat(path, *a, **kw):
        if str(path).endswith('.jsonl'):
            raise PermissionError(path)
        return real(path, *a, **kw)

    a = ClaudeCodeSessions()
    assert a.locate('ref-1', str(home), cwd) is None        # not there: an answer
    monkeypatch.setattr(os, 'stat', stat)
    with pytest.raises(PermissionError):
        a.locate('ref-1', str(home), cwd)


def test_an_accept_held_by_a_hand_back_stops_the_engine_under_its_own_label(core, monkeypatch):
    monkeypatch.setattr(worker.C, 'end_call', lambda tx, **kw: None)
    mid, plan_id, _eid = _reviewing_with_open_hand_back(core)
    _record_accept(core, mid, plan_id, [])
    assert core.engine.step(mid)['stop'] == 'handback_open'
