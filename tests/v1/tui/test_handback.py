"""Q321: an incomplete hand-back holds the accept, and the Evidence tab is where the person
waives it with a reason."""
from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

MID = 'msn_1'


def _app(mission='REVIEWING', **execution):
    plan = {'id': 'pln_1', 'plan_version': 1, 'state': 'APPROVED', 'in_force': True,
            'current': True, 'waves': [['t1']], 'serialised': [],
            'tasks': [{'id': 'tsk_1', 'key': 't1', 'title': 'Add', 'kind': 'code_change',
                       'state': 'SUCCEEDED', 'depends_on': [], 'version': 3}]}
    app = _StubApp({
        endpoints.get_mission(MID): {'id': MID, 'title': 'Ship', 'state': mission,
                                     'objective': 'o', 'version': 2},
        endpoints.get_mission_plan(MID): {'versions': [], 'plan': plan},
        endpoints.list_verifications(MID): {'verifications': []},
        endpoints.list_reviews(MID): {'reviews': []},
        endpoints.list_task_executions('tsk_1'): {'executions': [dict(
            {'id': 'exe_1', 'attempt': 2, 'report_status': 'report_missing',
             'handback_waiver': None}, **execution)]},
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control', 'approve'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.open('mission', MID, 'evidence')
    app.frame()
    return app


def _acts(app):
    return [a for x in app._doc.lines for a in x['acts'] if a['label'] == 'Waive the report']


def _text(app):
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def test_an_open_hand_back_is_said_and_waived_with_a_reason():
    app = _app()
    assert 'Attempt 2 of t1 · Add ended without its report' in _text(app)
    act, = _acts(app)
    assert act['scope'] == 'approve' and act['fields'][0][0] == 'reason' and act['fields'][0][2]
    sent = []
    app.core.post = lambda path, body: sent.append((path, body)) or {}
    act['run']('key-1', {'reason': 'I read the diff'})
    assert sent == [(endpoints.waive_execution_handback('exe_1'),
                     {'reason': 'I read the diff', 'idempotency_key': 'key-1'})]


def test_nothing_is_offered_once_waived_or_outside_review():
    assert not _acts(_app(handback_waiver='read it'))
    assert not _acts(_app(report_status=None))
    assert not _acts(_app(mission='EXECUTING'))
