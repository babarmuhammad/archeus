"""T-1746 (P20, round 28): uncovered branches of archeus/cli/tui/screens.py, found by reading
the module end to end and grepping tests/v1 for each branch's words. No source file is edited.

Probes (line numbers in archeus/cli/tui/screens.py):
1. card(): the emergency-stop card's command carries no confirmation (342-353, the Act at
   345-349). STRICT XFAIL: the SPA strip confirms its emergency stop (tests/v1/e2e/
   test_spa_strip.py:14, :278), the card says it runs the strip's own command (343-344), and
   About's E asks first (1063-1066).
2. fresh(): a pending view says it is updating and names its event (145-157, words 152-156).
3. fresh(): a reconnecting connection keeps the data and says it may be out of date (67-68,
   152-153).
4. fresh(): an unreadable view says unavailable and gives no event number (65-66, 152-156).
5. approval_card(): a decision made by this client says so, with its age (699-703).
6. approval_card(): the plan summary defaults its author to model-written and drops control
   characters (694-698).
7. entry(): an architecture-drift item links to its project, or to the World list (604-606,
   616-621).
8. trace(): the attempts are said to be cut when Core truncates them (1431-1432).
9. work(): a project route reads that project's missions and says so (452-457).

Seams are those of test_gaps_cli_tui_screens.py (a scripted core behind app.core, an injected
style and clock, stream=False); the helpers are imported from it. No process, socket, terminal
or user config.
"""

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import screens as SC
from v1.unit.test_gaps_cli_tui_screens import (NOW_ISO, act, approval_row, attention_item,
                                               make_app, mission_row, render, said, sync_view)


@pytest.mark.xfail(strict=True, reason=(
    'screens.py:345-349: the emergency-stop card Act has no confirm, so one E press posts the '
    'stop at once (app.py:466-470 runs it without a prompt). The SPA strip confirms its '
    'emergency stop (tests/v1/e2e/test_spa_strip.py:14, :278) and the card says it runs the '
    "strip's own command (screens.py:343-344); About's E asks first (screens.py:1063-1066). "
    'No test pins the missing confirm: test_chat_verbs.py:48-58 and '
    'test_gaps_cli_tui_screens.py:260-268 call the run directly.'))
def test_the_card_emergency_stop_asks_for_confirmation_as_the_strip_does():
    app, _core = make_app({endpoints.status(): {'armed': True}})
    doc = render(app, SC.card, {'id': 'msg1'}, 0,
                 {'ref': {'kind': 'intent', 'id': 'i1'}, 'type': 'estop'})
    assert isinstance(act(doc, 'E')['confirm'], str)


def _seed(app, path, **entry):
    app.cache[path] = dict({'gen': app.conn['gen'], 'error': None, 'stale': False,
                            'data': {'missions': []}, 'seq': 7}, **entry)


def test_fresh_says_a_pending_view_is_updating_and_names_its_event():
    app, _core = make_app()
    app.conn = dict(app.conn, conn='live')
    path = endpoints.list_missions()
    _seed(app, path, stale=True)
    text = SC.fresh(app, path)
    assert 'updating…' in text and 'as of event 7' in text


def test_fresh_says_a_reconnecting_view_may_be_out_of_date_and_keeps_its_data():
    app, _core = make_app()
    app.conn = dict(app.conn, conn='reconnecting')
    path = endpoints.list_missions()
    _seed(app, path)
    text = SC.fresh(app, path)
    assert 'may be out of date' in text and 'as of event 7' in text


def test_fresh_says_an_unreadable_view_is_unavailable_with_no_event_number():
    app, _core = make_app()
    app.conn = dict(app.conn, conn='live')
    path = endpoints.list_missions()
    _seed(app, path, error='unreachable', data=None)
    text = SC.fresh(app, path)
    assert 'unavailable' in text and 'as of event' not in text


def test_a_decision_made_by_this_client_says_so_with_its_age():
    a = approval_row(state='APPROVED', decided_by='p1', decided_at=NOW_ISO)
    app, _core = make_app({endpoints.get_approval('ap1'): a,
                           endpoints.sync(): sync_view(principal='p1')})
    doc = render(app, SC.approval_card, 'ap1')
    assert 'Decided just now on this client' in said(doc)
    assert 'on another client' not in said(doc)


def test_the_plan_summary_defaults_its_author_and_drops_control_characters():
    presented = {'scope': 'deploy v2', 'why': 'it touches prod',
                 'consequences': {'approve': 'it runs', 'reject': 'it does not'},
                 'what': [], 'against': {'plan': {'version': 2, 'summary': 'Ship\x1b[2J it'}},
                 'reusable': None}
    a = approval_row(presented=presented)
    app, _core = make_app({endpoints.get_approval('ap1'): a, endpoints.sync(): sync_view()})
    doc = render(app, SC.approval_card, 'ap1')
    text = said(doc)
    assert 'Plan summary, model-written: Ship' in text
    assert '\x1b' not in text


def test_an_architecture_drift_item_links_to_its_project_or_to_the_world_list():
    app, _core = make_app()
    doc = render(app, SC.entry, attention_item('drift', 'OPEN', iid='d1', project_id='p1'))
    assert 'Architecture drift' in doc.lines[0]['text']
    assert doc.lines[0]['target'] == ('go', {'view': 'world', 'project': 'p1'})
    doc = render(app, SC.entry, attention_item('drift', 'OPEN', iid='d2'))
    assert doc.lines[0]['target'] == ('go', {'view': 'world'})


def test_trace_says_when_only_the_most_recent_attempts_are_shown():
    t = {'events': [], 'truncated': False, 'executions': [], 'executions_truncated': True,
         'lessons': [], 'lessons_more': False, 'policy_decisions': [], 'route_decisions': []}
    app, _core = make_app({endpoints.mission_trace('m1'): t})
    doc = render(app, SC.trace, mission_row('m1'), None)
    assert 'Only the most recent attempts are shown.' in said(doc)
    assert 'Only the most recent events are shown.' not in said(doc)


def test_work_scoped_to_a_project_reads_that_projects_missions():
    app, core = make_app({endpoints.list_missions(project='p1'): {'missions': []}})
    app.route = {'view': 'work', 'project': 'p1'}
    doc = render(app, SC.work)
    assert 'Missions of one project · [Esc] all missions' in said(doc)
    assert endpoints.list_missions(project='p1') in core.gets
