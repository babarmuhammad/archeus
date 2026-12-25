"""What the screens say is true and in a person's words: no internal ids, no Resume Core
refuses, and the verification buttons are named as in the web app."""
import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import screens as SC

from .test_acceptance import _StubApp
from v1.unit.test_gaps_cli_tui_screens import make_app, mission_row, render, said


def _session(mode, state='CLOSED'):
    app = _StubApp({
        endpoints.get_session('ses_1'): {'id': 'ses_1', 'mode': mode, 'state': state,
                                         'harness_id': 'claude_code', 'model': None,
                                         'account_id': None, 'lineage': [], 'targets': []},
        endpoints.list_harnesses(): {'harnesses': []},
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.session_brief('ses_1'): {},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.open('session', 'ses_1', 'lineage')
    app.frame()
    return [a['label'] for a in app._doc.acts]


def test_resume_is_not_offered_for_a_session_core_refuses_to_resume():
    assert 'Resume' not in _session('headless')
    assert 'Resume' in _session('manual')


@pytest.mark.parametrize('state, word', [('PAUSED', 'stays paused'), ('EXECUTING', 'blocked')])
def test_stop_says_where_the_mission_is_left(state, word):
    app = _StubApp({
        endpoints.get_mission('msn_1'): {'id': 'msn_1', 'title': 'Ship', 'state': state,
                                         'objective': 'o', 'version': 2},
        endpoints.get_mission_plan('msn_1'): {'versions': [], 'plan': None},
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.open('mission', 'msn_1', 'outcome')
    app.frame()
    stop, = [a for a in app._doc.acts if a['label'] == 'Stop']
    assert word in stop['confirm']


def test_the_verification_buttons_are_named_as_in_the_web_app():
    app, _core = make_app({endpoints.get_verification('ver_1'): {'criteria': []}})
    item = {'kind': 'verification', 'ref': {'kind': 'verification', 'id': 'ver_1'},
            'state': 'AWAITING_HUMAN', 'reason': None, 'mission_id': None}
    doc = SC.Doc(app, 120)
    SC.verification_decision(app, doc, item, 'head')
    assert [a['label'] for x in doc.lines for a in x['acts']] == ['Mark passed', 'Mark failed']


def test_neither_verification_button_works_before_what_it_asks_is_read():
    app, _core = make_app({})
    item = {'kind': 'verification', 'ref': {'kind': 'verification', 'id': 'ver_1'},
            'state': 'AWAITING_HUMAN', 'reason': 'a test was changed', 'mission_id': None}
    doc = SC.Doc(app, 120)
    SC.verification_decision(app, doc, item, 'head')
    assert ['was not read' in (a['disabled'] or '') for x in doc.lines for a in x['acts']] == [
        True, True]


def test_no_internal_id_in_what_the_terminal_shows():
    import ast
    import re
    from archeus.cli.tui import present as P
    with open(SC.__file__, encoding='utf-8') as f:
        tree = ast.parse(f.read())
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef))
            and n.body and isinstance(n.body[0], ast.Expr)}
    shown = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)
             and isinstance(n.value, str) and id(n) not in docs
             and re.search(r'\(P\d+\)', n.value)]
    assert shown == []
    assert not any('PV-' in v for _k, v in P.inventory_lines({'observed': False, 'items': []}))
