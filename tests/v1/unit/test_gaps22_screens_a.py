"""T-1715: uncovered branches of archeus/cli/tui/screens.py, found by a line trace of the
unit screen tests (tests/v1/unit/test_gaps*_cli_tui_screens*.py, test_fix_screens.py).
No source file is edited.

Probes: evidence with no verifications and no review, the check marks and exit codes,
the review actions of a mission in REVIEWING, the versions list of a plan, a context
package with exclusions and conflicts, the timeline's older-events act, a session brief
with and without a mission, the About screen with Core's health and with a refused read,
the challenge, clarification and route-explanation cards, and the attention entries
that link out or carry a reason and a reset.

Seams are those of test_gaps_cli_tui_screens.py (a scripted core behind app.core, an
injected style and clock, stream=False); the helpers are imported from it. No process,
socket, terminal or user config.
"""

from archeus.cli._api import endpoints
from archeus.cli.tui import client as C
from archeus.cli.tui import screens as SC
from v1.unit.test_gaps_cli_tui_screens import (NOW_ISO, act, all_acts, attention_item, lines,
                                               make_app, mission_row, render, said, sync_view)


def test_evidence_of_a_mission_with_nothing_verified_or_reviewed_says_so():
    app, _core = make_app({endpoints.list_verifications('m1'): {'verifications': []},
                           endpoints.list_reviews('m1'): {'reviews': []}})
    doc = render(app, SC.evidence, mission_row('m1', state='EXECUTING'), None)
    text = said(doc)
    assert 'Nothing has been verified yet.' in text
    assert 'No review yet.' in text
    assert all_acts(doc) == []


def test_evidence_marks_each_check_result_and_names_a_task_check():
    verification = {'id': 'v1', 'state': 'FAILED', 'subject': {'kind': 'task', 'id': 't1'},
                    'verifier': 'tests', 'revision': 'abcdef1234567890',
                    'checks': [{'name': 'unit', 'result': 'pass'},
                               {'name': 'lint', 'result': 'fail', 'exit_code': 2},
                               {'name': 'odd', 'result': 'timeout'},
                               {'name': 'skipme', 'result': 'skip'}]}
    app, _core = make_app({endpoints.list_verifications('m1'): {'verifications': [verification]},
                           endpoints.list_reviews('m1'): {'reviews': []}})
    doc = render(app, SC.evidence, mission_row('m1'), None)
    text = lines(doc)
    assert any('task check' in ln and 'tests' in ln and 'at abcdef1234' in ln for ln in text)
    assert any(ln.strip() == '✓ unit — pass' for ln in text)
    assert any(ln.strip() == '✕ lint — fail (exit 2)' for ln in text)
    assert any(ln.strip() == '- skipme — skip' for ln in text)
    assert any(ln.strip() == '! odd — timeout' for ln in text)


def test_a_mission_in_review_offers_accept_request_changes_and_reject_as_reviews():
    app, core = make_app({endpoints.list_verifications('m1'): {'verifications': []},
                          endpoints.list_reviews('m1'): {'reviews': []}})
    doc = render(app, SC.evidence, mission_row('m1', state='REVIEWING'), None)
    assert 'Your review is recorded as a review of its own' in said(doc)
    assert sorted(a['key'] for a in all_acts(doc)) == ['A', 'C', 'X']
    assert act(doc, 'A')['ident'] == 'review:m1:accept'
    assert act(doc, 'C')['ident'] == 'review:m1:changes_requested'
    assert act(doc, 'X')['ident'] == 'review:m1:reject'
    assert act(doc, 'C')['confirm'] is None
    assert act(doc, 'A')['confirm'] == ('Accept the result: the mission completes. '
                                        'It cannot be undone.')
    assert act(doc, 'X')['confirm'] == 'Reject the result. It cannot be undone.'
    act(doc, 'C')['run']('k1', {'note': 'tighten the tests'})
    assert core.posts == [(endpoints.review_mission('m1'),
                           {'verdict': 'changes_requested', 'note': 'tighten the tests',
                            'idempotency_key': 'k1'})]


def test_plan_versions_mark_what_a_version_replaces_and_a_missing_predecessor():
    p = {'id': 'pl2', 'plan_version': 2, 'state': 'APPROVED', 'in_force': True, 'current': True,
         'tasks': [], 'waves': []}
    versions = [{'id': 'pl1', 'plan_version': 1, 'state': 'SUPERSEDED',
                 'supersedes_plan_id': None},
                {'id': 'pl2', 'plan_version': 2, 'state': 'APPROVED',
                 'supersedes_plan_id': 'pl1'},
                {'id': 'pl3', 'plan_version': 3, 'state': 'REJECTED',
                 'supersedes_plan_id': 'gone'}]
    app, _core = make_app()
    doc = render(app, SC.plan_tab, mission_row('m1'), {'plan': p, 'versions': versions})
    text = lines(doc)
    v3 = next(ln for ln in text if ln.strip().startswith('v3'))
    v2 = next(ln for ln in text if ln.strip().startswith('v2') and 'replaces' in ln)
    v1 = next(ln for ln in text if ln.strip().startswith('v1'))
    assert 'replaces v?' in v3
    assert 'replaces v1' in v2 and 'in force' in v2
    assert 'replaces' not in v1
    assert [ln.strip().split()[0] for ln in text if ln.strip().startswith('v')][:3] == [
        'v3', 'v2', 'v1']


def test_a_context_package_lists_items_exclusions_and_conflicts_and_none_is_said():
    ctx = {'id': 'ctx1', 'as_of_seq': 9, 'budget': {'used_tokens': 10, 'limit_tokens': 100},
           'items': [{'level': 1, 'type': 'fact', 'store': 'knowledge', 'freshness': 'fresh',
                      'reason': 'matches', 'ref': {'kind': 'knowledge_item', 'id': 'k1'}}],
           'excluded': [{'ref': {'kind': 'knowledge_item', 'id': 'k2'}, 'freshness': 'stale',
                         'reason': 'superseded'}],
           'conflicts': [{'kind': 'fact', 'reason': 'disagree', 'preferred': 'k1'}]}
    app, _core = make_app()
    doc = render(app, SC.why, dict(mission_row('m1'), context_package=ctx), None)
    text = said(doc)
    assert 'Package ctx1 · as of event 9 · 10 of 100 tokens' in text
    assert 'fact' in text and 'knowledge' in text and 'matches' in text
    assert '1 excluded' in text and 'knowledge_item k2 (stale): superseded' in text
    assert 'Conflict (fact): disagree — preferred k1' in text
    assert ('open', 'context_package', 'ctx1', None) in [ln['target'] for ln in doc.lines]

    app, _core = make_app()
    doc = render(app, SC.why, mission_row('m1'), None)
    assert 'No context package recorded yet.' in said(doc)


def test_the_timeline_offers_older_events_only_while_core_has_them_and_loads_the_cursor():
    path = endpoints.mission_timeline('m1', limit=50, before=None)
    event = {'seq': 4, 'type': 'mission.changed', 'subject': {'kind': 'mission', 'id': 'm1'},
             'at': NOW_ISO, 'payload': {'reason': 'paused', 'to': 'PAUSED'},
             'cause_chain': [1, 2]}
    app, _core = make_app({path: {'events': [event], 'next_before': 'cursor-9'}})
    doc = render(app, SC.timeline, mission_row('m1'), None)
    text = said(doc)
    assert '4 mission.changed mission — paused → PAUSED' in text
    assert 'caused by 2 earlier event(s)' in text
    older = act(doc, 'L')
    assert older['ident'] == 'older:m1'
    older['run'](None, {})
    assert app.ui['timeline:m1'] == [None, 'cursor-9']

    app, _core = make_app({path: {'events': [], 'next_before': None}})
    doc = render(app, SC.timeline, mission_row('m1'), None)
    assert 'No events yet.' in said(doc)
    assert all_acts(doc) == []


def test_a_session_brief_with_no_mission_says_so_and_flags_a_stale_context():
    path = endpoints.session_brief('s1')
    app, _core = make_app({path: {'as_of_seq': 7, 'mission': None,
                                  'changes': {'groups': []},
                                  'context': {'missing_information': [], 'stale': True}}})
    doc = render(app, SC.session_brief, 's1')
    text = said(doc)
    assert 'As of event 7.' in text
    assert 'This session continues no mission.' in text
    assert 'Nothing changed.' in text and 'No missing information recorded.' in text
    assert 'The context this session had is stale: resuming rebuilds it.' in text
    assert 'Nothing waits here.' in text

    app, _core = make_app({path: {
        'as_of_seq': 8,
        'mission': {'id': 'm1', 'title': 'Ship', 'objective': 'It ships', 'state': 'EXECUTING'},
        'changes': {'groups': [{'ref': {'kind': 'mission', 'id': 'm1'},
                                'headline': 'progressed', 'count': 2}]},
        'context': {'missing_information': ['the deploy key'], 'stale': False}}})
    doc = render(app, SC.session_brief, 's1')
    text = said(doc)
    assert 'Ship — It ships' in text
    assert 'mission m1 · progressed · 2' in text
    assert 'the deploy key' in text
    assert 'stale' not in text
    targets = [ln['target'] for ln in doc.lines]
    assert ('open', 'mission', 'm1', 'why') in targets
    assert ('open', 'mission', 'm1', None) in targets


def test_about_shows_core_and_this_client_and_names_a_refused_health_read():
    health = {'core': {'version': '1.2.3', 'schema': 4, 'started_at': NOW_ISO},
              'engine': {'state': 'running', 'parked': 0},
              'world': {'state': 'ok'}, 'knowledge': {'state': 'ok'},
              'intent': {'state': 'ok'}, 'plan': {'state': 'ok'}, 'policy': {'state': 'ok'}}
    app, _core = make_app({endpoints.health(): health,
                           endpoints.sync(): sync_view()})
    doc = render(app, SC.about)
    text = said(doc)
    assert '1.2.3' in text and 'running (0 parked)' in text
    assert 'world ok · knowledge ok · intent ok · plan ok · policy ok' in text
    assert 'Terminal (local)' in text and '0 – 5' in text
    assert act(doc, 'E')['confirm'].endswith('Missions are not lost; they wait.')
    assert act(doc, 'R')['confirm'] is None

    app, _core = make_app({endpoints.health(): C.CoreError(503, 'unavailable'),
                           endpoints.sync(): sync_view()})
    doc = render(app, SC.about)
    text = said(doc)
    assert "Core's health is unavailable" in text
    assert 'Running' not in text and 'Version' not in text


def test_challenge_clarification_and_route_explanation_cards_offer_their_answers():
    intent = {'type': 'challenge', 'ref': {'kind': 'intent', 'id': 'i1'}}
    app, core = make_app()
    doc = render(app, SC.card, {'id': 'm1'}, 0, intent)
    assert 'Archeus disagrees with what is recorded. Keep going, or drop it?' in said(doc)
    assert act(doc, 'Y')['ident'] == 'card:m1:0:y'
    assert act(doc, 'N')['ident'] == 'card:m1:0:n'
    act(doc, 'N')['run']('k', {})
    assert core.posts == [(endpoints.clarify_intent('i1'), {'choice': 'drop',
                                                            'idempotency_key': 'k'})]

    clar = {'type': 'clarification', 'ref': {'kind': 'intent', 'id': 'i2'}}
    app, core = make_app()
    doc = render(app, SC.card, {'id': 'm1'}, 1, clar)
    assert 'Archeus needs an answer before it can start.' in said(doc)
    answer = act(doc, 'W')
    assert answer['ident'] == 'card:m1:1:w'
    assert answer['fields'] == [('answer', 'Your answer', True)]
    answer['run']('k2', {'answer': 'the staging one'})
    assert core.posts == [(endpoints.clarify_intent('i2'), {'text': 'the staging one',
                                                             'idempotency_key': 'k2'})]

    route = {'type': 'route_explanation', 'ref': {'kind': 'route_decision', 'id': 'rd1'}}
    app, _core = make_app({endpoints.get_route_decision('rd1'): {'explanation': 'routed to fake'}})
    doc = render(app, SC.card, {'id': 'm1'}, 2, route)
    assert doc.lines[0]['text'] == '    [route explanation] routed to fake'
    assert doc.lines[0]['target'] == ('open', 'route_decision', 'rd1', None)
    app, _core = make_app({endpoints.get_route_decision('rd1'): {}})
    doc = render(app, SC.card, {'id': 'm1'}, 2, route)
    assert doc.lines[0]['text'] == '    [route explanation] route decision rd1'


def test_attention_rows_link_out_and_carry_their_reason_reset_and_knowledge_actions():
    automation = attention_item('automation', 'SUSPENDED', 'a1', reason='paused by you',
                                until='2026-10-30T12:05:00Z')
    app, _core = make_app()
    doc = render(app, SC.entry, automation)
    assert doc.lines[0]['target'] == ('go', {'view': 'control', 'section': 'automations'})
    assert doc.lines[1]['text'] == '    paused by you'
    assert doc.lines[2]['text'].strip().startswith('resets')

    drift = attention_item('drift', 'DRIFT', 'd1', project_id='p1')
    doc = render(app, SC.entry, drift)
    assert doc.lines[0]['target'] == ('go', {'view': 'world', 'project': 'p1'})
    doc = render(app, SC.entry, attention_item('drift', 'DRIFT', 'd2'))
    assert doc.lines[0]['target'] == ('go', {'view': 'world'})

    account = attention_item('account', 'LIMITED', 'acc1', reason_code='limited')
    doc = render(app, SC.entry, account)
    assert 'Account at its usage limit' in doc.lines[0]['text']
    assert doc.lines[0]['target'] == ('go', {'view': 'control', 'section': 'resources'})

    knowledge = attention_item('knowledge', 'CANDIDATE', 'k1', reason='Prefers tabs',
                               reason_code='PREFERENCE')
    app, core = make_app()
    doc = render(app, SC.entry, knowledge)
    assert doc.lines[0]['target'] == ('open', 'knowledge_item', 'k1', None)
    assert doc.lines[1]['text'] == '    Remember: Prefers tabs (preference)'
    assert act(doc, 'D')['confirm'] == 'Dismiss this proposal: Archeus will not remember it.'
    act(doc, 'D')['run']('k', {})
    assert core.posts == [(endpoints.reject_knowledge('k1'), {'idempotency_key': 'k'})]
