"""Rows 33-35 (Q469): the terminal screen lists what an account or a project has
and switches it."""
from archeus.cli._api import endpoints

from .test_acceptance import _StubApp


def _item(kind, name, **kw):
    return dict({'kind': kind, 'name': name, 'from': 'the account’s .claude.json', 'on': False,
                 'opted_in': False, 'fixed': None, 'note': None, 'brings': '', 'skills': [],
                 'confirm': None if kw.get('fixed') else 'Switch on %s?' % name, 'digest': None, 'title': name, 'elsewhere': None,
                 'opt_in_id': None,
                 'state': 'switched on here' if kw.get('on') else 'not switched on here'}, **kw)


def _listing(owner, items, **kw):
    return dict({'owner': owner, 'owner_id': owner, 'items': items, 'unreadable': [],
                 'notes': []}, **kw)


def _app(scopes=('observe', 'control', 'admin')):
    app = _StubApp({
        endpoints.list_harnesses(): {'harnesses': []},
        endpoints.list_accounts(): {'accounts': [
            {'id': 'acc_1', 'label': 'Work', 'harness_id': 'claude_code'}]},
        endpoints.list_projects(): {'projects': [{'id': 'prj_1', 'name': 'atlas'}]},
        endpoints.list_loadable(owner='acc_1'): _listing('acc_1', [
            _item('mcp', 'gh', confirm='Switch on the MCP server gh?'),
            _item('plugin', 'old@mkt', on=True, opted_in=True, skills=['fmt'],
                  brings='1 skill'),
            _item('plugin', 'x@mkt', on=True, fixed='Loaded with the user settings.'),
            _item('source', 'user', title='this account’s settings', confirm='Switch on it?',
                  elsewhere='Also switched on for project p.'),
            _item('plugin', '[redacted]', on=True, opted_in=True, opt_in_id='opi_9')],
            unreadable=[{'file': 'settings.json', 'error': 'not JSON'}]),
        endpoints.list_loadable(owner='prj_1'): _listing('prj_1', [
            _item('mcp', 'db', digest='a' * 64, confirm='Switch on db?')]),
        endpoints.list_route_decisions(): {'route_decisions': []},
        endpoints.attention_items(): {'items': [], 'count': 0},
        endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'origin': 'local', 'scopes': list(scopes),
                                      'capabilities': {'step_up': 'local'}}}})
    app.sent = []
    app.core.post = lambda path, body: app.sent.append((path, body)) or {}
    app.go({'view': 'control', 'section': 'resources'})
    app.frame()
    return app


def _text(app):
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def _row_act(app, name, label):
    return next(a for x in app._doc.lines for a in x['acts'] if a['ident'].endswith(':' + name)
                and a['label'] == label)


def test_the_list_says_each_items_state_and_switches_it():
    app = _app()
    text = _text(app)
    assert 'gh' in text and 'fmt' in text and 'Loaded with the user settings.' in text
    assert 'settings.json' in text and 'not JSON' in text
    assert 'What runs started by Archeus may load' in text
    assert 'This account’s settings not switched on here' in ' '.join(text.replace('·', ' ').split())
    assert 'Also switched on for project p.' in text
    for word in ('execution', 'materialised', 'source'):
        assert word not in text.split('What runs started')[1].split('Recent routing')[0]
    assert not any(a['ident'].endswith(':x@mkt') for x in app._doc.lines for a in x['acts'])

    app.press(_row_act(app, 'old@mkt', 'Switch off'))
    assert app.mode is None                                     # off never asks
    ((path, body),) = app.sent
    assert (path, body['opted_in'], body['name']) == (endpoints.set_opt_in(), False, 'old@mkt')

    app.sent.clear()
    app.frame()
    app.press(_row_act(app, 'gh', 'Switch on'))
    assert app.mode['kind'] == 'confirm' and not app.sent
    app.handle(('char', 'y'))
    assert app.sent[0][1]['opted_in'] is True and 'shown_digest' not in app.sent[0][1]

    app.sent.clear()
    app.frame()
    app.press(_row_act(app, '[redacted]', 'Switch off'))
    assert app.sent[0][1]['opt_in_id'] == 'opi_9'

    app.sent.clear()
    app.press(next(a for a in app._doc.acts if a['key'] == 'O'))
    app.frame()
    assert 'atlas' in _text(app) and 'db' in _text(app)
    app.press(_row_act(app, 'db', 'Switch on'))
    app.handle(('char', 'y'))
    assert app.sent[0][1]['shown_digest'] == 'a' * 64


def test_a_switch_made_elsewhere_rereads_the_list():
    app = _app()
    path = endpoints.list_loadable(owner='acc_1')
    app.q.put(('frame', {'event': 'opt_in.changed',
                         'data': {'subject': {'kind': 'opt_in', 'id': 'opi_1'}}}))
    app.pump()
    assert app.cache[path]['stale']


def test_an_observe_only_client_is_told_the_scope_and_nothing_is_read():
    app = _app(scopes=['observe'])
    assert 'does not hold the “control” scope' in _text(app)
    assert not [p for p in app.core.gets if p.startswith('/v1/opt-ins')]
