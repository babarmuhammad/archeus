"""fyq671: conflicts that need an owner ruling. Each strict xfail states the behaviour a
Qwen review asks for; the current code (or a pinned test) does the opposite. When the owner
rules, remove the marker, or delete the pin if the current behaviour is kept."""

import os
from types import SimpleNamespace as NS

import pytest

from archeus.core.application import authorization as AU
from archeus.core.application import commands


@pytest.mark.xfail(strict=True, reason='OWNER: section 29.3 wording; Qwen asks refusal of a non-intact plan to be blocked')
def test_a_refusal_of_a_plan_that_fails_its_digest_check_is_blocked(monkeypatch):
    plan = NS(id='p1', state='PROPOSED', digest='d1')
    a = NS(id='ap1', kind='plan', state='PENDING', expires_at='2099', mission_id='m1',
           plan_id='p1', plan_digest='d1', task_id=None)
    mission = NS(id='m1', state='AWAITING_APPROVAL')
    monkeypatch.setattr(AU.rows, 'get', lambda conn, kind, id_: NS(entity=mission))
    monkeypatch.setattr(commands, 'active_plan', lambda conn, mid: NS(entity=plan))
    monkeypatch.setattr(AU, 'intact', lambda conn, p: False)
    monkeypatch.setattr(AU, '_awaiting', lambda conn, a, m: True)
    monkeypatch.setattr(AU, 'current', lambda conn, m, p: (True, ''))
    assert AU.ineligible(None, a, now='2026-01-01T00:00:00Z', approve=False) is not None


@pytest.mark.xfail(strict=True, reason='OWNER: a route approval whose route decision is gone is superseded with no re-ask (authorization.py:811-817)')
def test_a_route_approval_whose_route_decision_is_gone_is_not_superseded(monkeypatch):
    events = []
    row = NS(entity=NS(id='ap1', kind='route', presented={'against': {'route_decision': 'rd1'}},
                       mission_id='m1'))
    monkeypatch.setattr(AU, '_stale', lambda a, pv, su: True)
    monkeypatch.setattr(AU, 'policy_version', lambda rules: 1)
    monkeypatch.setattr(AU, 'user_rules', lambda conn: {})
    monkeypatch.setattr(AU.rows, 'get', lambda conn, kind, id_: None)
    monkeypatch.setattr(AU.lifecycle, 'fire', lambda *a, **k: events.append(k) or (row, None))
    monkeypatch.setattr(AU, 'caused_by', lambda e: None)
    monkeypatch.setattr(AU, '_answer', lambda tx, row, **k: {'changed': k.get('changed', True)})
    tx = NS(conn=None, cause=None)
    AU._approve(tx, 'actor', None, None, row, None, None, None, None, None, None)
    assert events == []


@pytest.mark.xfail(strict=True, reason='OWNER: tests/test_plugins_worktrees.py pins dirty 0 for an unreadable status')
def test_an_unreadable_status_is_not_reported_as_a_clean_tree(monkeypatch):
    from test_plugins_worktrees import _two_trees_git
    from claude_sessions import worktrees
    _two_trees_git(monkeypatch, diffs={'/wt-a': 'x.py\n', '/wt-b': 'x.py\n'}, status={'/wt-b': None})
    b = worktrees.board('/repo')
    assert next(w for w in b['worktrees'] if w['name'] == 'wt-b')['dirty'] is None


@pytest.mark.xfail(strict=True, reason='OWNER: tests/test_fyq585_latch_release.py pins release on a read error; Qwen 2460 #1 asks the opposite')
def test_an_unreadable_latch_lock_is_not_moved_aside(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    real_holds = quota._holds
    monkeypatch.setattr(quota, '_holds', lambda p, t: None if p == lock else real_holds(p, t))
    with quota._latch_lock():
        pass
    assert os.path.exists(lock)
