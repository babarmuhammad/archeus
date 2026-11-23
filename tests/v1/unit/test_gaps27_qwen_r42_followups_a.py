"""T-1992: follow-ups from the Qwen round-42 review of claude_sessions (see
QWEN-REVIEW-T-1928-qwen.md, findings 1-9 of the review bundle).

Seven probes, one per item the card names. Each fails on the code before the fix
for the stated reason:

 1. codex.transcript_path returns the index's rollout_path with no containment
    check (_count gets _under_home, the path opener does not); _under_home raises
    TypeError for a non-TEXT SQLite value.                          (codex.py:79,172)
 2. loops._num accepts NaN, inf and bool; listing then does int(NaN).  (loops.py:87)
 3. api_agent_create checks os.path.isabs where its siblings use paths.resolve_dir.
                                                                        (gui_api.py:1843)
 4. _account_actions for a duplicate-name Codex/pi row looks the row up by name
    only, so login opens the built-in home and rename/remove flash success
    without writing.                                                    (accounts.py:302)
 5. Five save_settings call sites ignore a False result and report success.
                                                             (accounts.py:196,206,218,284,350)
 6. codex._config_model reads ./config.toml for a falsy home.           (codex.py:734)
 7. api_extra_paths_set: a non-str element is a 500, and its write result is
    discarded (sessions.save_extra_paths returned None).           (gui_api.py:3165)

Faked: every config and home env var, the settings file, the harness homes, the
rotation state, every menu, prompt and flash in accounts, and the SQLite index,
which is built under tmp_path. Nothing spawns a process or opens a socket.
"""

import copy
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from claude_sessions import accounts, agents, codex, harnesses, loops, rotate, sessions  # noqa: E402
from claude_sessions import config as _c  # noqa: E402
from claude_sessions import gui_api  # noqa: E402

ENV_KEYS = ('HOME', 'USERPROFILE', 'CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'APPDATA', 'LOCALAPPDATA')


@pytest.fixture
def home(monkeypatch, tmp_path):
    root = tmp_path / 'home'
    root.mkdir()
    for k in ENV_KEYS:
        monkeypatch.setenv(k, str(root))
    return root


# ── 1. codex transcript containment ──────────────────────────

_THREAD_COLS = ('id', 'rollout_path', 'cwd', 'preview', 'first_user_message',
                'model', 'tokens_used', 'git_branch', 'archived',
                'updated_at_ms', 'created_at_ms')
_CWD = 'C:\\work\\alpha'


def _index(home_dir, rollout):
    home_dir.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(home_dir / 'state_5.sqlite'))
    con.execute('CREATE TABLE threads (%s)' % ', '.join(_THREAD_COLS))
    con.execute('INSERT INTO threads VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                ('s1', rollout, _CWD, 'hi', 'hi', 'gpt-5', 1, 'main', 0, 9, 9))
    con.commit()
    con.close()
    return os.path.join(str(home_dir), 'projects', codex._enc(_CWD))


def test_transcript_path_refuses_a_rollout_outside_the_codex_home(home, tmp_path):
    codex_home = tmp_path / 'codex-home'
    outside = tmp_path / 'elsewhere' / 'secret.jsonl'
    outside.parent.mkdir()
    outside.write_text('{}\n', encoding='utf-8')
    folder = _index(codex_home, str(outside))

    assert codex.transcript_path(folder, 's1') == ''


def test_transcript_path_still_returns_a_rollout_inside_the_codex_home(home, tmp_path):
    codex_home = tmp_path / 'codex-home'
    inside = codex_home / 'sessions' / 'rollout-s1.jsonl'
    inside.parent.mkdir(parents=True)
    inside.write_text('{}\n', encoding='utf-8')
    folder = _index(codex_home, str(inside))

    assert codex.transcript_path(folder, 's1') == str(inside)


def test_a_non_text_rollout_path_is_refused_not_raised(home, tmp_path):
    codex_home = tmp_path / 'codex-home'
    folder = _index(codex_home, 123)

    assert codex._under_home(str(codex_home), 123) is False
    assert codex.transcript_path(folder, 's1') == ''
    assert [r[3] for r in codex.scan(folder)] == [0]


# ── 2. loops._num refuses non-finite and bool ────────────────

@pytest.mark.parametrize('v', [float('nan'), float('inf'), float('-inf'), True, False, '5', None])
def test_num_refuses_non_finite_bool_and_non_numbers(v):
    assert loops._num(v) is None


@pytest.mark.parametrize('v', [0, 5, 2.5])
def test_num_keeps_finite_numbers(v):
    assert loops._num(v) == v


def test_a_nan_expiry_does_not_break_the_loops_listing(home, tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    (cfg / 'archeus-loops.json').write_text(
        '{"loops": [{"id": "ab12cd34", "kind": "schedule", "expires": NaN, '
        '"stopped": false, "started": 1.0}]}', encoding='utf-8')
    monkeypatch.setattr(loops, 'is_scheduled', lambda _id: False)

    out = loops.listing(str(cfg), with_activity=False)

    assert [r['id'] for r in out] == ['ab12cd34']


# ── 3. api_agent_create validates the project path ───────────

@pytest.fixture
def agent_dirs(home, tmp_path, monkeypatch):
    root = tmp_path / 'cfg'
    root.mkdir()
    monkeypatch.setattr(_c, 'config_dir', str(root))
    monkeypatch.setattr(agents, 'user_agents_dir', lambda cfgdir=None: str(root / 'agents'))
    return root


def test_agent_create_refuses_a_project_path_that_is_not_an_existing_directory(agent_dirs, tmp_path):
    missing = tmp_path / 'nowhere'

    with pytest.raises(gui_api.BadRequest):
        gui_api.api_agent_create({}, {'name': 'x', 'scope': 'project', 'path': str(missing)})

    assert not (missing / '.claude').exists()


def test_agent_create_refuses_a_relative_project_path(agent_dirs):
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_agent_create({}, {'name': 'x', 'scope': 'project', 'path': 'no-such-dir'})


# ── 4-5. accounts: duplicate Codex rows, and every save_settings site ──

class _Ui:
    def __init__(self):
        self.menus = []
        self.texts = []
        self.flashes = []
        self.saves = []
        self.save_ok = True
        self.confirm_ans = False
        self.logins = []


@pytest.fixture
def ui(home, tmp_path, monkeypatch):
    u = _Ui()

    def fake_menu(items, title=''):
        return u.menus.pop(0)

    def fake_save(s):
        u.saves.append(copy.deepcopy(s))
        return u.save_ok

    monkeypatch.setattr(accounts, 'menu', fake_menu)
    monkeypatch.setattr(accounts, 'text_input', lambda *a, **k: u.texts.pop(0))
    monkeypatch.setattr(accounts, 'confirm', lambda *a, **k: u.confirm_ans)
    monkeypatch.setattr(accounts, 'flash', lambda msg, ok=True, secs=None: u.flashes.append((msg, ok)))
    monkeypatch.setattr(accounts, '_login', lambda d, hid=None: u.logins.append((d, hid)))
    monkeypatch.setattr(_c, 'load_settings', lambda *a, **k: {})
    monkeypatch.setattr(_c, 'save_settings', fake_save)
    monkeypatch.setattr(rotate, 'state', lambda: {'mode': 'off', 'threshold': 80.0, 'accounts': []})
    monkeypatch.setattr(rotate, 'ensure_hook', lambda: None)
    monkeypatch.setattr(rotate, 'is_enabled', lambda d: False)
    return u


@pytest.fixture
def twin_codex(monkeypatch, tmp_path):
    a = str(tmp_path / 'codex-a')
    b = str(tmp_path / 'codex-b')
    monkeypatch.setattr(harnesses, 'homes',
                        lambda hid=None: [('gpt', a), ('gpt', b)])
    return a, b


def _ok_flash(ui):
    return [m for m, ok in ui.flashes if ok]


def test_login_on_a_duplicate_named_codex_row_opens_that_row_not_the_built_in_home(
        ui, twin_codex, tmp_path):
    a, b = twin_codex
    ui.menus = ['login']
    s = {'homes': {'codex': [{'name': 'gpt', 'dir': a}, {'name': 'gpt', 'dir': b}]}}

    accounts._account_actions(s, b, 'codex', str(tmp_path / '.codex'))

    assert ui.logins == [(b, 'codex')]


def test_rename_of_a_duplicate_named_codex_row_renames_only_that_row(ui, twin_codex):
    a, b = twin_codex
    ui.menus = ['rename']
    ui.texts = ['renamed']
    s = {'homes': {'codex': [{'name': 'gpt', 'dir': a}, {'name': 'gpt', 'dir': b}]}}

    accounts._account_actions(s, b, 'codex', 'built-in')

    assert ui.saves[-1]['homes']['codex'] == [{'name': 'gpt', 'dir': a},
                                              {'name': 'renamed', 'dir': b}]


def test_remove_of_a_duplicate_named_codex_row_removes_only_that_row(ui, twin_codex):
    a, b = twin_codex
    ui.menus = ['remove']
    s = {'homes': {'codex': [{'name': 'gpt', 'dir': a}, {'name': 'gpt', 'dir': b}]}}

    accounts._account_actions(s, b, 'codex', 'built-in')

    assert ui.saves[-1]['homes']['codex'] == [{'name': 'gpt', 'dir': a}]


def test_a_failed_mode_save_is_reported_not_a_success(ui):
    ui.save_ok = False
    ui.menus = ['__mode__', 'auto', 'back']

    accounts._rotation_menu()

    assert any(not ok for _m, ok in ui.flashes)


def test_a_failed_threshold_save_is_reported(ui):
    ui.save_ok = False
    ui.menus = ['__thr__', 'back']
    ui.texts = ['75']

    accounts._rotation_menu()

    assert any(not ok for _m, ok in ui.flashes)


def test_a_failed_rotation_toggle_save_is_reported(ui):
    ui.save_ok = False
    ui.menus = ['acct:/some/dir', 'back']

    accounts._rotation_menu()

    assert any(not ok for _m, ok in ui.flashes)


def test_a_failed_add_login_save_is_not_reported_as_added(ui, tmp_path):
    ui.save_ok = False
    ui.texts = ['work', str(tmp_path / 'new-login')]
    ui.confirm_ans = False

    accounts._add_account({'homes': {}}, 'codex')

    assert not any('added' in m for m in _ok_flash(ui))
    assert any(not ok for _m, ok in ui.flashes)


def test_a_failed_rename_save_is_not_reported_as_renamed(ui, monkeypatch, tmp_path):
    ui.save_ok = False
    ui.menus = ['rename']
    ui.texts = ['new']
    s = {'homes': {'codex': [{'name': 'work', 'dir': str(tmp_path / 'w')}]}}
    monkeypatch.setattr(harnesses, 'homes',
                        lambda hid=None: [('work', str(tmp_path / 'w'))])

    accounts._account_actions(s, 'work', 'codex', 'built-in')

    assert not any('Renamed' in m for m in _ok_flash(ui))
    assert any(not ok for _m, ok in ui.flashes)


# ── 6. codex._config_model refuses a falsy home ──────────────

def test_config_model_with_no_home_does_not_read_the_working_directory(monkeypatch, tmp_path):
    work = tmp_path / 'work'
    work.mkdir()
    (work / 'config.toml').write_text('model = "rogue-model"\n', encoding='utf-8')
    monkeypatch.chdir(work)

    assert codex._config_model('') == ''
    assert codex._config_model(None) == ''


def test_config_model_still_reads_the_home_it_is_given(monkeypatch, tmp_path):
    work = tmp_path / 'work'
    work.mkdir()
    (work / 'config.toml').write_text('model = "rogue-model"\n', encoding='utf-8')
    monkeypatch.chdir(work)
    codex_home = tmp_path / 'codex-home'
    codex_home.mkdir()
    (codex_home / 'config.toml').write_text('model = "gpt-5.5"\n', encoding='utf-8')

    assert codex._config_model(str(codex_home)) == 'gpt-5.5'


# ── 7. api_extra_paths_set: element types and write result ───

def test_extra_paths_set_refuses_a_non_string_element_as_bad_request(home, tmp_path):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()

    with pytest.raises(gui_api.BadRequest):
        gui_api.api_extra_paths_set({}, {'cfgdir': str(cfg), 'enc': 'proj-a',
                                         'paths': ['docs', 5]})


def test_extra_paths_set_reports_a_failed_write(home, tmp_path, monkeypatch):
    # no cfgdir: an unknown home is refused (400) before the write, which is not
    # the failure this test is about; the active account is the known one
    monkeypatch.setattr(sessions, 'save_extra_paths', lambda folder, paths: False)

    out = gui_api.api_extra_paths_set({}, {'enc': 'proj-a', 'paths': ['docs']})

    assert out['ok'] is False


def test_save_extra_paths_reports_success(home, tmp_path):
    folder = tmp_path / 'folder'
    folder.mkdir()

    assert sessions.save_extra_paths(str(folder), ['docs']) is True
    assert (folder / 'extra-paths.txt').read_text(encoding='utf-8') == 'docs'
