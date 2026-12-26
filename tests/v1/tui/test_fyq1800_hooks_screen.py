"""Row 37, list only: the terminal screen shows an account's or a project's hooks."""
from archeus.cli._api import endpoints

from .test_fyq1776_tools_list import _app, _listing, _item, _text


def _hook(**kw):
    return dict({'event': 'PreToolUse', 'when': 'before Claude runs a tool', 'matcher': 'Bash',
                 'type': 'command', 'command': 'guard.sh --strict', 'cut': False, 'timeout': 30,
                 'source': 'account', 'from': 'this account’s settings', 'on': True,
                 'off': None}, **kw)


def _hooks(rows, **kw):
    return dict({'owner': 'account', 'owner_id': 'acc_1', 'hooks': rows, 'notes': ['A note.'],
                 'unreadable': [], 'skipped': 0, 'more': 0, 'read': True}, **kw)


def _with(app, answer):
    app.core.data[endpoints.list_hooks(owner='acc_1')] = answer
    app.core.data[endpoints.list_loadable(owner='acc_1')] = _listing('acc_1', [
        _item('source', 'user', title='this account’s settings', brings='2 hooks')])
    app.cache.clear()
    app.frame()
    app.press(next(a for a in app._doc.acts if a['key'] == 'H'))
    app.frame()
    return _text(app)


def test_the_count_leads_to_the_list_and_each_hook_is_shown():
    app = _app()
    text = _with(app, _hooks([
        _hook(), _hook(command=None, type='prompt', matcher='', on=False, off='Kept switched off.',
                       timeout=None, event='Stop', when='when Claude finishes a turn'),
        _hook(command='long', cut=True)],
        unreadable=[{'file': 'settings.local.json', 'error': 'not JSON'}], skipped=2, more=7))
    for said in ('Before Claude runs a tool', 'PreToolUse', 'Bash', 'guard.sh --strict', '30 s',
                 'this account’s settings', 'Switched off', 'Kept switched off.', 'prompt',
                 'long … (cut)', 'settings.local.json', 'not JSON', '2 entries', '7 more',
                 'A note.'):
        assert said in text, said


def test_without_admin_the_screen_says_why_and_reads_nothing():
    app = _app(scopes=['observe', 'control'])
    assert 'does not hold the “admin” scope, so it cannot list the hooks' in _text(app)
    assert not [p for p in app.core.gets if p.startswith('/v1/opt-ins/hooks')]
    assert not [a for a in app._doc.acts if a['key'] == 'H']
