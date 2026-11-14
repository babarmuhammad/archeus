"""T-1848 — round-27 probes for claude_sessions/accounts.py (CLAUDE_CONFIG_DIR account selection, roster).

Source at worktree HEAD (pv20-fxv3). Branches probed, with the source lines they lean on:
 1. accounts.py:37-40          roster entries of the wrong shape (non-dict, empty, no dir) are skipped (passes)
 2. accounts.py:39-40         a non-string dir reaches the rows (strict xfail, defect)
 3. accounts.py:40            a non-string name reaches the rows and cannot be selected (strict xfail, defect;
                              _account_actions accounts.py:283-284 matches by name only)
 4. accounts.py:38-40, 96     two rows with one name produce colliding menu values (strict xfail, defect)
 5. accounts.py:26-29, 34-40  '~' spelling, trailing separator and $VAR spelling of the active dir match the row (passes)
 6. accounts.py:44-45         a relative dir is kept relative (strict xfail, defect: makedirs at accounts.py:255
                              and the child's CLAUDE_CONFIG_DIR resolve it against whatever cwd they run in)
 7. accounts.py:26-29         a UNC dir survives _resolved unchanged and matches itself (passes)
 8. accounts.py:28, 26-29     './rel' and 'rel' compare equal through normpath (passes)
 9. accounts.py:94, 96        an account name with separators and colons round-trips through the 'acct:' menu
                              value into _account_actions (passes)
10. accounts.py:94            a name carrying a newline or an ANSI clear-screen sequence reaches the menu label
                              unescaped (strict xfail, defect)
11. accounts.py:34-40        an active setting pointing at a missing folder is listed active and creates nothing (passes)
12. accounts.py:308-310      switch after an unreadable settings file must not write (passes)
13. accounts.py:308-310      switch flashes success although save_settings returned False (strict xfail, defect;
                              config.py:843-844 refuses the write, accounts.py ignores the result)
14. accounts.py:346-347      remove flashes success although save_settings returned False (strict xfail, defect)
15. accounts.py:336-347      removing an account never deletes its folder or the files inside (passes)

Not repeated here, already pinned: non-list accounts and non-str claude_config_dir (test_gaps27_accounts_a),
case-only difference (test_gaps27_accounts_a), '..' and trailing separator on same_account_dir
(test_gaps27_accounts_a), '~' alias and remove clearing the selection (test_gaps3_claude_sessions_accounts,
test_gaps7_claude_sessions_accounts).

Fakes only: every config root is under tmp_path through the Sandbox harness, HOME and USERPROFILE point at
tmp_path, the menu, text prompts, flash, confirm and the rotation badges are seamed. No account home, no
credential file, no subprocess, no network.
"""

import os

import pytest

from claude_sessions import accounts, config, harnesses, jsonstore


class _Box:
    def __init__(self, root):
        self.settings = root / 'archeus.json'


@pytest.fixture
def box(monkeypatch, tmp_path):
    sb = _Box(tmp_path)
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    monkeypatch.setattr(config, '_USERPROFILE', str(tmp_path))
    monkeypatch.setattr(config, 'settings_file', str(sb.settings))
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(accounts, '_rotation_tag', lambda d: '')
    monkeypatch.setattr(accounts, '_rotation_summary', lambda: 'off')
    return sb


def _flashes(monkeypatch):
    out = []
    monkeypatch.setattr(accounts, 'flash', lambda m, ok=True, secs=0: out.append(m))
    return out


def _homes_items(monkeypatch, s):
    items = []

    def fake_menu(entries, title, *a, **k):
        items.extend(entries)
        return 'back'

    monkeypatch.setattr(accounts, 'menu', fake_menu)
    monkeypatch.setattr(accounts._c, 'load_settings', lambda: s)
    accounts._homes_menu(harnesses.DEFAULT)
    return items


def _account_values(items):
    return [v for _label, v in items if isinstance(v, str) and v.startswith('acct:')]


def test_roster_entries_of_the_wrong_shape_are_skipped(box, tmp_path):
    """accounts.py:37-40 — only dict entries with a truthy dir become rows."""
    good = str(tmp_path / 'ok')
    rows = accounts._accounts({
        'claude_config_dir': '',
        'accounts': ['str-entry', 5, None, ['x'],
                     {'name': 'empty', 'dir': ''}, {'name': 'none', 'dir': None},
                     {'name': 'nodir'}, {'dir': ''}, {'name': 'ok', 'dir': good}],
    })

    assert [r[0] for r in rows] == ['default', 'ok']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:39-40 a truthy non-string dir (5) is taken as a row dir')
def test_non_string_dir_never_becomes_a_row_dir(box):
    rows = accounts._accounts({'claude_config_dir': '',
                               'accounts': [{'name': 'w', 'dir': 5}]})

    assert all(isinstance(d, str) for _n, d, _a in rows)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:40 a non-string name (5) becomes the row name, and '
                          'accounts.py:283-284 cannot match it, so the row cannot be selected')
def test_non_string_name_never_becomes_a_row_name(box, tmp_path):
    rows = accounts._accounts({'claude_config_dir': '',
                               'accounts': [{'name': 5, 'dir': str(tmp_path / 'w')}]})

    assert all(isinstance(n, str) for n, _d, _a in rows)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:38-40 and 96 two rows named w yield one menu value '
                          'acct:w, and accounts.py:283-284 always acts on the first')
def test_duplicate_names_give_distinct_menu_values(box, monkeypatch, tmp_path):
    s = {'claude_config_dir': '',
         'accounts': [{'name': 'w', 'dir': str(tmp_path / 'a')},
                      {'name': 'w', 'dir': str(tmp_path / 'b')}]}

    values = _account_values(_homes_items(monkeypatch, s))

    assert len(set(values)) == len(values)


def test_tilde_trailing_separator_and_env_var_spellings_match_the_row(box, monkeypatch, tmp_path):
    """accounts.py:26-29 normalises both sides through _resolved (expanduser + expandvars)."""
    monkeypatch.setenv('ARCHEUS_FXV3_ROOT', str(tmp_path))
    target = str(tmp_path / 'acct')

    rows = accounts._accounts({'claude_config_dir': '~/acct/',
                               'accounts': [{'name': 'tilde', 'dir': target}]})
    assert {n: a for n, _d, a in rows} == {'default': False, 'tilde': True}

    rows = accounts._accounts({'claude_config_dir': '$ARCHEUS_FXV3_ROOT/acct',
                               'accounts': [{'name': 'envvar', 'dir': '~/acct'}]})
    assert {n: a for n, _d, a in rows} == {'default': False, 'envvar': True}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:44-45 a relative login dir stays relative, so '
                          'accounts.py:255 creates it and the child reads it against whatever cwd applies')
def test_relative_login_dir_resolves_to_an_absolute_path(box, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    assert os.path.isabs(accounts._resolved('acct-rel'))


def test_relative_spellings_of_one_dir_compare_equal(box, monkeypatch, tmp_path):
    """accounts.py:28 compares normpath of both sides, so './x' and 'x' are one account."""
    monkeypatch.chdir(tmp_path)

    assert accounts.same_account_dir('./acct-rel', 'acct-rel') is True
    assert accounts.same_account_dir('acct-rel', 'acct-other') is False


def test_unc_dir_survives_resolution_and_matches_itself(box):
    """accounts.py:44-45 expands only $VAR and ~, so a UNC path is returned as written."""
    unc = '\\\\server\\share\\acct'

    assert accounts._resolved(unc) == unc
    assert accounts.same_account_dir(unc, unc) is True


def test_account_name_with_separators_and_colons_round_trips_to_its_dir(box, monkeypatch, tmp_path):
    """accounts.py:94-96 builds 'acct:<name>' and accounts.py:306 slices it back; the name survives."""
    name = 'team/a:b'
    target = str(tmp_path / 'team-a')
    s = config.load_settings()
    s['accounts'] = [{'name': name, 'dir': target}]
    config.save_settings(s)
    flashes = _flashes(monkeypatch)

    value = f'acct:{name}'
    assert value in _account_values(_homes_items(monkeypatch, config.load_settings()))

    monkeypatch.setattr(accounts, 'menu', lambda *a, **k: 'switch')
    accounts._account_actions(config.load_settings(), value[5:])

    assert config.load_settings()['claude_config_dir'] == target
    assert flashes and 'Active account' in flashes[-1]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:94 the account name goes into the menu label raw, so a '
                          'newline or an ANSI clear-screen sequence in settings reaches the terminal')
def test_control_characters_in_account_name_do_not_reach_the_menu_label(box, monkeypatch, tmp_path):
    s = {'claude_config_dir': '',
         'accounts': [{'name': 'w\n\x1b[2Jx', 'dir': str(tmp_path / 'w')}]}

    labels = [lbl for lbl, v in _homes_items(monkeypatch, s) if v and str(v).startswith('acct:')]

    assert labels
    assert not any('\n' in lbl or '\x1b[2J' in lbl for lbl in labels)


def test_active_setting_pointing_at_a_missing_folder_is_listed_and_creates_nothing(box, monkeypatch, tmp_path):
    """accounts.py:34-40 and 94 read the setting only; a missing dir is not created by listing it."""
    missing = tmp_path / 'gone'
    s = {'claude_config_dir': str(missing),
         'accounts': [{'name': 'w', 'dir': str(missing)}]}

    rows = accounts._accounts(s)
    items = _homes_items(monkeypatch, s)

    assert {n: a for n, _d, a in rows} == {'default': False, 'w': True}
    assert _account_values(items) == ['acct:default', 'acct:w']
    assert not missing.exists()


def test_switch_after_unreadable_settings_does_not_overwrite_them(box, monkeypatch, tmp_path):
    """config.py:843-844 refuses a save when the settings path was unreadable on load."""
    box.settings.mkdir()
    spied = []
    monkeypatch.setattr(config, 'write_atomic', lambda *a, **k: spied.append(a) or True)
    flashes = _flashes(monkeypatch)
    s = config.load_settings()
    assert os.path.abspath(str(box.settings)) in jsonstore.unreadable
    s['accounts'] = [{'name': 'w', 'dir': str(tmp_path / 'w')}]
    monkeypatch.setattr(accounts, 'menu', lambda *a, **k: 'switch')

    accounts._account_actions(s, 'w')

    assert spied == [], 'a save reached the disk after the settings file was unreadable'
    assert box.settings.is_dir()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:308-310 the switch flashes success although '
                          'save_settings returned False (config.py:843-844 refused the write)')
def test_switch_does_not_report_success_when_the_save_was_refused(box, monkeypatch, tmp_path):
    box.settings.mkdir()
    flashes = _flashes(monkeypatch)
    s = config.load_settings()
    s['accounts'] = [{'name': 'w', 'dir': str(tmp_path / 'w')}]
    monkeypatch.setattr(accounts, 'menu', lambda *a, **k: 'switch')

    accounts._account_actions(s, 'w')

    assert not any('Active account' in m for m in flashes)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: accounts.py:346-347 the remove flashes success although '
                          'save_settings returned False (config.py:843-844 refused the write)')
def test_remove_does_not_report_success_when_the_save_was_refused(box, monkeypatch, tmp_path):
    box.settings.mkdir()
    flashes = _flashes(monkeypatch)
    s = config.load_settings()
    s['accounts'] = [{'name': 'w', 'dir': str(tmp_path / 'w')}]
    monkeypatch.setattr(accounts, 'menu', lambda *a, **k: 'remove')

    accounts._account_actions(s, 'w')

    assert not any('Removed' in m for m in flashes)


def test_removing_an_account_never_deletes_its_folder(box, monkeypatch, tmp_path):
    """accounts.py:336-347 drops the roster row only; the folder and its files stay byte-identical."""
    acct = tmp_path / 'acct-work'
    acct.mkdir()
    keep = acct / '.credentials-probe.txt'
    keep.write_text('kept', encoding='utf-8')
    s = config.load_settings()
    s['accounts'] = [{'name': 'work', 'dir': str(acct)}]
    config.save_settings(s)
    flashes = _flashes(monkeypatch)
    monkeypatch.setattr(accounts, 'menu', lambda *a, **k: 'remove')

    accounts._account_actions(config.load_settings(), 'work')

    assert acct.is_dir()
    assert keep.read_text(encoding='utf-8') == 'kept'
    assert config.load_settings()['accounts'] == []
    assert flashes and 'directory on disk is untouched' in flashes[-1]
