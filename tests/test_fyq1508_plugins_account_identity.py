"""fyq1508 (Codex delta45 rows #1 and #2): the Plugins page compares accounts with
values the server never sent.

- #1: a blank account (the '' chip) was taken as accounts[0], the default
  ~/.claude, but the server resolves a blank cfgdir to the ACTIVE home. api_plugins
  now names that home (active_dir) and the page takes it from there.
- #2: acctNorm lowercased every path, so two homes differing only by case compared
  equal. The server says whether paths are case-insensitive (case_insensitive) and
  the page lowercases only then.

The check runs the real api_plugins answer through the real app.js pgPlugins and
sameAcct, in the node harness of fyq1505 (a vm with a scripted fetch).
"""
import json
import os

from claude_sessions import config as _c
from claude_sessions import denygen, gui_api, plugins
from test_fyq1505_plugins_versions_races import _run

USERPROFILE = os.path.abspath(os.path.join(os.sep, 'h'))   # with a drive on Windows
DEFAULT = os.path.join(USERPROFILE, '.claude')   # accounts[0]: the built-in ~/.claude
ACTIVE = os.path.join(USERPROFILE, 'work')       # the second home, set as active


def _api(monkeypatch):
    """What api_plugins({}) answers for a blank account while ACTIVE is the active home."""
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)
    monkeypatch.setattr(_c, 'config_dir', ACTIVE)
    monkeypatch.setattr(_c, '_USERPROFILE', USERPROFILE)
    monkeypatch.setattr(_c, 'load_settings', lambda: {
        'accounts': [{'name': 'Work', 'dir': ACTIVE}], 'claude_config_dir': ACTIVE})
    monkeypatch.setattr(plugins, 'summary', lambda cfg_dir=None: {
        'plugins': [], 'marketplaces': [], 'can': [], 'readonly': False})
    monkeypatch.setattr(plugins, 'recommendations', lambda cfg_dir=None: [])
    return gui_api.api_plugins({}, None)


def _page_same(answer, a, b):
    """Feed ANSWER to pgPlugins for the blank chip, then compare A and B with sameAcct."""
    return _run(f"""
        PLACCT = '';
        const pg = pgPlugins(NAV_ID);
        const p1 = await take('/api/plugins'); const p2 = await take('/api/versions');
        p1.ok({json.dumps(answer)}); p2.ok({{}});
        await pg;
        return {{ home: DEFAULT_HOME, same: sameAcct({json.dumps(a)}, {json.dumps(b)}) }};
    """)


def test_blank_account_is_the_active_home_not_the_first_account(monkeypatch):
    answer = _api(monkeypatch)
    assert answer['active_dir'] == ACTIVE
    assert _page_same(answer, '', ACTIVE)['same'] is True
    assert _page_same(answer, '', DEFAULT)['same'] is False


def test_page_follows_the_server_key_for_a_case_only_difference(monkeypatch):
    # the server decides whether two spellings are one home (fyq1564); the page compares the key it sends
    answer = _api(monkeypatch)
    answer['accounts'] = [{'name': 'Work', 'dir': ACTIVE, 'key': 'K-ACTIVE'},
                          {'name': 'WORK', 'dir': ACTIVE.upper(), 'key': 'K-OTHER'}]
    answer['active_key'] = 'K-ACTIVE'
    assert _page_same(answer, ACTIVE.upper(), ACTIVE)['same'] is False
    answer['accounts'][1]['key'] = 'K-ACTIVE'
    assert _page_same(answer, ACTIVE.upper(), ACTIVE)['same'] is True


def test_server_case_rule_is_the_one_the_filesystem_helper_gives(monkeypatch):
    # was a pin of the expression against itself; now the helper the server uses decides
    monkeypatch.setattr(denygen, '_case_insensitive_fs', lambda: True)
    assert _api(monkeypatch)['case_insensitive'] is True
    monkeypatch.setattr(denygen, '_case_insensitive_fs', lambda: False)
    assert _api(monkeypatch)['case_insensitive'] is False
