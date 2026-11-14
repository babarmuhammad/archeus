"""T-1784 — round-27 gap probes for claude_sessions/accounts.py (CLAUDE_CONFIG_DIR account selection).

Probes, source at worktree HEAD (pv20-fxn2):
 1. accounts.py:35  the built-in default row is not active when the setting is the default
    dir spelled out as an absolute path (strict xfail, defect)
 2. accounts.py:26-27, 43  a non-string claude_config_dir setting raises from _accounts
    (strict xfail, defect; config.py:873 guards the same value with isinstance)
 3. accounts.py:36  a non-list accounts value raises from _accounts (strict xfail, defect;
    config.py:931 guards the same value)
 4. accounts.py:256 and 278  adding a login named 'default' is accepted, then switching to it
    selects the built-in default home (strict xfail, defect; rename at accounts.py:314 refuses
    the same name)
 5. accounts.py:21-30  a trailing separator and an unnormalised '..' spelling of one dir are the
    same account (passes)
 6. accounts.py:21-30  case-only difference is one account exactly where normcase folds case
    (passes)
 7. accounts.py:256-258  a login dir that is an existing regular file is refused before any
    save or login prompt (passes)
 8. accounts.py:17-18, 42-43  '' resolves to the default home and '$VAR' expands (passes)

Closest existing tests, not repeated here: tests/test_accounts.py,
tests/test_account_scope.py, tests/test_gaps3_claude_sessions_accounts.py (probes 10 and 11
cover alias and empty-setting matching, probe 2 covers malformed rows, probe 5 covers rename
collisions, and the 'default' name is not exercised by add), tests/test_gaps26_config_a.py
(numeric override and non-list accounts in config.py only).

Fakes only: every home and config path is under tmp_path, HOME, USERPROFILE and the config
module's _USERPROFILE are monkeypatched, and text, confirm, flash and save_settings are seamed.
No credential file, no real account home, no subprocess, no network.
"""

import os

import pytest

from claude_sessions import accounts


@pytest.fixture
def home(monkeypatch, tmp_path):
    h = tmp_path / 'home'
    h.mkdir()
    monkeypatch.setenv('HOME', str(h))
    monkeypatch.setenv('USERPROFILE', str(h))
    monkeypatch.setattr(accounts._c, '_USERPROFILE', str(h))
    return h


def _seams(monkeypatch, texts=(), confirm_answer=False):
    prompts, flashes, confirms, saved = [], [], [], []
    left = list(texts)

    def fake_text(prompt, default=''):
        prompts.append(prompt)
        return left.pop(0)

    def fake_confirm(*a, **k):
        confirms.append(a)
        return confirm_answer

    monkeypatch.setattr(accounts, 'text_input', fake_text)
    monkeypatch.setattr(accounts, 'confirm', fake_confirm)
    monkeypatch.setattr(accounts, 'flash', lambda m, ok=True, secs=0: flashes.append((m, ok)))
    monkeypatch.setattr(accounts._c, 'save_settings', lambda s: saved.append(dict(s)))
    return prompts, flashes, confirms, saved


@pytest.mark.xfail(strict=True, raises=AssertionError, reason='defect: accounts.py:35 default row is active only for an empty setting, not for the default dir spelled out')
def test_default_row_is_active_when_setting_is_the_default_dir_spelled_out(home):
    rows = accounts._accounts({'claude_config_dir': str(home / '.claude'),
                               'accounts': []})

    assert rows[0] == ('default', '', True), \
        'the setting names the default home, so the default row must be ACTIVE '\
        '(accounts.py:35 only tests for an empty setting)'


@pytest.mark.xfail(strict=True, raises=TypeError, reason='defect: accounts.py:43 _resolved receives the int setting via same_account_dir (accounts.py:26-27); config.py:873 guards the same value')
def test_non_string_config_dir_setting_does_not_crash_the_account_list(home, tmp_path):
    rows = accounts._accounts({'claude_config_dir': 5,
                               'accounts': [{'name': 'w', 'dir': str(tmp_path / 'w')}]})

    assert [r[0] for r in rows] == ['default', 'w']


@pytest.mark.xfail(strict=True, raises=TypeError, reason='defect: accounts.py:36 iterates a non-list accounts value; config.py:931 guards the same value')
def test_non_list_accounts_setting_does_not_crash_the_account_list(home):
    rows = accounts._accounts({'claude_config_dir': '', 'accounts': 5})

    assert rows == [('default', '', True)]


@pytest.mark.xfail(strict=True, raises=AssertionError, reason='defect: accounts.py:256 add accepts the name default and accounts.py:278 maps it to the built-in home; rename at accounts.py:314 refuses it')
def test_login_named_default_does_not_switch_to_the_built_in_home(monkeypatch, home, tmp_path):
    login_dir = tmp_path / 'acct-default'
    prompts, flashes, confirms, saved = _seams(monkeypatch, texts=['default', str(login_dir)])
    s = {'claude_config_dir': '', 'accounts': []}

    accounts._add_account(s)
    assert saved and saved[-1]['accounts'] == [{'name': 'default', 'dir': str(login_dir)}], \
        'the add itself should persist the login'

    menu_answers = iter(['switch'])
    monkeypatch.setattr(accounts, 'menu', lambda items, title, *a, **k: next(menu_answers))
    accounts._account_actions(saved[-1], 'default')

    assert saved[-1]['claude_config_dir'] == str(login_dir), \
        'switching to the login named default selected the built-in home '\
        '(accounts.py:278 maps any row named default to the empty sentinel)'


def test_trailing_separator_and_dotdot_spelling_are_the_same_account(tmp_path):
    target = str(tmp_path / 'acct')
    spelled = os.path.join(str(tmp_path), 'x', '..', 'acct') + os.sep

    assert accounts.same_account_dir(target + os.sep, target) is True
    assert accounts.same_account_dir(spelled, target) is True
    assert accounts.same_account_dir(str(tmp_path / 'acct2'), target) is False


def test_case_only_difference_matches_exactly_where_the_os_folds_case(tmp_path):
    d = str(tmp_path / 'Acct')

    assert accounts.same_account_dir(d, d.swapcase()) is (
        os.path.normcase(d) == os.path.normcase(d.swapcase()))


def test_login_dir_that_is_a_regular_file_is_refused_before_any_save(monkeypatch, home, tmp_path):
    not_a_dir = tmp_path / 'not-a-dir'
    not_a_dir.write_text('x', encoding='utf-8')
    prompts, flashes, confirms, saved = _seams(monkeypatch, texts=['work', str(not_a_dir)])
    s = {'claude_config_dir': '', 'accounts': []}

    accounts._add_account(s)

    assert saved == [], 'a dir that cannot be created was persisted'
    assert confirms == [], 'the login prompt ran after the dir failed'
    assert s['accounts'] == []
    assert len(flashes) == 1 and flashes[0][1] is False
    assert 'Could not create dir' in flashes[0][0]


def test_resolved_maps_empty_to_default_home_and_expands_env_vars(monkeypatch, home, tmp_path):
    monkeypatch.setenv('ARCHEUS_PROBE_ROOT', str(tmp_path))

    assert accounts._resolved('') == os.path.join(str(home), '.claude')
    assert os.path.normpath(accounts._resolved('$ARCHEUS_PROBE_ROOT/acct')) == \
        os.path.normpath(os.path.join(str(tmp_path), 'acct'))
