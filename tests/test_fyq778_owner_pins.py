"""fyq778 OWNER pins: Qwen findings the triage could not fix alone. Each is a strict
xfail: it fails today, the owner ruling or the file owner's change turns it green,
and then strict mode reports it so the marker is removed (the pin is never rewritten)."""

import inspect
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from archeus.cli.tui import _tables, sync
from archeus.core.application import authorization as A
from archeus.core.application import automations, conversation
from archeus.cli.tui import screens

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


@pytest.mark.xfail(strict=True, reason='OWNER (T-9341 F2): an APPROVED route approval is never '
                   'expired (authorization.py:987 counts only kind action; resources.py:44 sets a 24 h TTL) '
                   'and reusable is task-lifetime (resources.py:808): ruling needed on which wins')
def test_an_approved_route_approval_past_its_expiry_is_swept(monkeypatch):
    a = SimpleNamespace(id='ap1', kind='route', state='APPROVED', expires_at=NOW - timedelta(hours=1))
    fired = []
    monkeypatch.setattr(A, '_expirable', lambda conn: [SimpleNamespace(entity=a)])
    monkeypatch.setattr(A.lifecycle, 'fire', lambda tx, cls, id_, trigger, **kw: fired.append(id_))
    A.expire_due(SimpleNamespace(conn=None, now=NOW), actor=None)
    assert fired == ['ap1']


@pytest.mark.xfail(strict=True, reason='OWNER (T-9341 F3): confirm_by_message cancels with no guard '
                   '(conversation.py:316-318); a terminal mission raises IllegalTrigger, not a quiet reply. '
                   'conversation.py is owned by another card')
def test_confirm_stop_on_a_terminal_mission_is_not_an_exception():
    src = inspect.getsource(conversation.Conversations.confirm_by_message)
    assert 'IllegalTrigger' in src


@pytest.mark.xfail(strict=True, reason='OWNER (T-9341 F4): mission_insp hardcodes the pending kind as plan '
                   '(screens.py:1208) and the status line cannot name another kind; screens.py is owned by '
                   'another card')
def test_the_mission_inspector_does_not_invent_a_plan_approval():
    src = inspect.getsource(screens)
    assert "pending_approval={'kind': 'plan'}" not in src


def test_a_frame_with_an_empty_id_makes_no_read_stale():
    stale = sync.stale_by({'data': {'subject': {'kind': 'plan', 'id': ''}}})
    paths = ('/v1/plans/', '/v1/missions/msn_1/plan', '/v1/attention', '/v1/world/graph')
    assert [p for p in paths if stale(p)] == []


@pytest.mark.xfail(strict=True, reason='OWNER (T-9341 F7): stale() treats an unreadable subject as '
                   'not stale (automations.py:118), so the claim proceeds; fail-open versus fail-closed '
                   'is a policy ruling')
def test_an_unreadable_subject_cannot_be_confirmed_fresh(monkeypatch):
    e = SimpleNamespace(type='mission.state_changed', payload={'to': 'CANCELLED'},
                        subject=SimpleNamespace(kind='mission', id='m1'), seq=3)
    monkeypatch.setattr(automations, '_current', lambda conn, ev: None)
    assert automations.stale(None, e) is not None

