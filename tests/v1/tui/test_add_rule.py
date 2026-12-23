"""A policy rule is added from the screen (p16 Autonomy): tried first with the route's extra
rule, then saved with the same body."""
import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import present as P

from .conftest import app_on, mission, plain
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from .conftest import core  # noqa: F401 (fixture)

TODAY = '2026-12-23'


def _draft(**kw):
    return dict(dict(where='all', ref='', cls='git_push', decision='DENY', limit='branches',
                     patterns='', outside='ASK', expires='', example=''), **kw)


def _act(app, label):
    app.frame()
    return next((a for a in app._doc.acts if a['label'] == label), None)


def _text(app):
    app.frame()
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


@pytest.mark.parametrize('kw, decision', [
    (dict(), 'DENY'),
    (dict(decision='ALLOW', cls='git_push'), 'ALLOW'),
    (dict(decision='ALLOW_WITHIN_BOUNDARY', patterns='main', example='main'),
     'ALLOW_WITHIN_BOUNDARY'),
    (dict(decision='ALLOW_WITHIN_BOUNDARY', patterns='main', example='dev'), 'ASK'),
    (dict(decision='ALLOW_WITHIN_BOUNDARY', limit='paths', patterns='src/**',
          example='src/a.py', cls='write_repo'), 'ALLOW_WITHIN_BOUNDARY'),
])
def test_what_the_form_builds_is_judged_and_then_written_by_core(core, kw, decision):
    form = P.rule_form(_draft(**kw), TODAY, [])
    assert form['why'] is None
    got = core.http('POST', '/v1/policies/simulate', body={
        'action': form['action'], 'mission_id': form['mission_id'],
        'extra_rules': [form['rule']]})
    assert got.status == 200, got.body
    assert got.json()['decision'] == decision, got.json()['reason']
    r = core.http('POST', '/v1/policies/rules',
                  body=dict(form['rule'], idempotency_key='k-' + decision + kw.get('example', '')))
    assert r.status == 200, r.body


def test_a_mission_rule_is_tried_in_that_mission(core):
    mid = mission(core)
    form = P.rule_form(_draft(where='mission', ref=mid), TODAY, [])
    got = core.http('POST', '/v1/policies/simulate', body={
        'action': form['action'], 'mission_id': form['mission_id'],
        'extra_rules': [form['rule']]})
    assert got.json()['decision'] == 'DENY', got.body


def test_a_rule_is_tried_before_it_can_be_saved(core):
    app = app_on(core)
    app.go({'view': 'control', 'section': 'autonomy'})
    assert _act(app, 'Save the rule') is None
    values = {'where': 'all', 'cls': 'git_push', 'decision': 'deny'}
    act = _act(app, 'Try a new rule')
    app.execute(act, values)
    assert 'A deny is locked' in _text(app) and 'With this rule the policy would decide DENY' in _text(app)
    assert core.http('GET', '/v1/policies').json()['rules'] == []
    save = _act(app, 'Save the rule')
    app.execute(save, {})
    rule, = core.http('GET', '/v1/policies').json()['rules']
    assert (rule['scope_level'], rule['action_class'], rule['decision'], rule['locked']) == \
        ('USER', 'git_push', 'DENY', True), plain(app)
    assert _act(app, 'Save the rule') is None


def test_a_draft_core_would_misread_is_not_sent(core):
    app = app_on(core)
    app.go({'view': 'control', 'section': 'autonomy'})
    app.execute(_act(app, 'Try a new rule'), {'where': 'mission', 'ref': 'no such mission',
                                              'cls': 'git_push', 'decision': 'deny'})
    assert app.status[2] and _act(app, 'Save the rule') is None


def test_the_simulation_asks_with_a_target_when_none_is_typed(core):
    app = app_on(core)
    app.go({'view': 'control', 'section': 'autonomy'})
    app.execute(_act(app, 'Simulate'), {'class': 'git_push', 'target': ''})
    assert 'The policy would decide' in _text(app)
