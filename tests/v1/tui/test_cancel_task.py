"""Owner Q444: the TUI's plan tab cancels one task, after a typed `y`."""
import pytest

from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

MID = 'msn_1'


def _task(key, state, **kw):
    return dict({'id': 'tsk_' + key, 'key': key, 'title': 'Title ' + key, 'kind': 'research',
                 'state': state, 'depends_on': [], 'acceptance': [], 'version': 3}, **kw)


def _app(capability='local', first='READY', in_force=True, mission='EXECUTING'):
    plan = {'id': 'pln_1', 'plan_version': 1, 'state': 'APPROVED', 'in_force': in_force,
            'current': True, 'waves': [['t1', 't3'], ['t2']], 'serialised': [],
            'tasks': [_task('t1', first), _task('t2', 'PENDING', depends_on=['t1']),
                      _task('t3', 'RUNNING')]}
    app = _StubApp({
        endpoints.get_mission(MID): {'id': MID, 'title': 'Ship', 'state': mission,
                                     'objective': 'o', 'version': 2},
        endpoints.get_mission_plan(MID): {'versions': [], 'plan': plan},
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control'],
                                      'capabilities': {'step_up': capability}}}})
    app.open('mission', MID, 'plan')
    app.frame()
    return app


def _acts(app):
    return [a for x in app._doc.lines for a in x['acts'] if a['label'] == 'Cancel task']


def test_every_task_offers_cancel_and_a_running_one_says_why_not():
    t1, t3, t2 = _acts(_app())
    assert t1['disabled'] is None and t2['disabled'] is None
    assert 'stop its execution first' in t3['disabled']
    assert t1['confirm'].startswith('Cancel task t1 · Title t1.') and 't2 · Title t2' in t1['confirm']
    assert t1['fields'] == []


def test_nothing_is_sent_until_y_is_typed():
    app = _app()
    sent = []
    app.core.post = lambda path, body: sent.append((path, body)) or {}
    app.press(_acts(app)[0])
    app.handle(('char', 'n'))
    assert sent == []
    app.press(_acts(app)[0])
    app.handle(('char', 'y'))
    ((path, body),) = sent
    assert path == endpoints.cancel_task('tsk_t1') and body['expected_version'] == 3
    assert body['idempotency_key'] and 'step_up' not in body


@pytest.mark.parametrize('capability, fields, off', [('pin', ['step_up'], False),
                                                     ('none', [], True)])
def test_a_paired_client_gives_its_pin_or_is_told_why_not(capability, fields, off):
    act = _acts(_app(capability))[0]
    assert [f[0] for f in act['fields']] == fields
    assert bool(act['disabled'] and 'no PIN' in act['disabled']) is off


@pytest.mark.parametrize('kw, left', [({'first': 'SUCCEEDED'}, 2), ({'in_force': False}, 0),
                                      ({'mission': 'COMPLETED'}, 0)])
def test_nothing_is_offered_where_no_cancel_can_ever_work(kw, left):
    assert len(_acts(_app(**kw))) == left
