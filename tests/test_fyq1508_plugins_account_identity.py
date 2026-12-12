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
import sys

from claude_sessions import config as _c
from claude_sessions import gui_api, plugins
from test_fyq1505_plugins_versions_races import _run

USERPROFILE = os.path.join(os.sep, 'h')
DEFAULT = os.path.join(USERPROFILE, '.claude')   # accounts[0]: the built-in ~/.claude
ACTIVE = os.path.join(USERPROFILE, 'work')       # the second home, set as active


def _api(monkeypatch):
    """What api_plugins({}) answers for a blank account while ACTIVE is the active home."""
    monkeypatch.setattr(_c, 'config_dir', ACTIVE)
    monkeypatch.setattr(_c, '_USERPROFILE', USERPROFILE)
    monkeypatch.setattr(_c, 'load_settings', lambda: {'accounts': [{'name': 'Work', 'dir': ACTIVE}]})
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


def test_case_only_difference_stays_distinct_when_server_is_case_sensitive(monkeypatch):
    answer = _api(monkeypatch)
    answer['case_insensitive'] = False
    assert _page_same(answer, os.path.join(USERPROFILE, 'Work'), ACTIVE)['same'] is False


def test_case_only_difference_folds_when_server_is_case_insensitive(monkeypatch):
    answer = _api(monkeypatch)
    answer['case_insensitive'] = True
    assert _page_same(answer, os.path.join(USERPROFILE, 'Work'), ACTIVE)['same'] is True


def test_server_reports_the_case_rule_of_its_own_os(monkeypatch):
    assert _api(monkeypatch)['case_insensitive'] is (sys.platform in ('win32', 'darwin'))
