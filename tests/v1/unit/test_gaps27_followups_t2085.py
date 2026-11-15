"""T-2085: follow-ups to T-2078 for `claude_sessions/ui.py` and `claude_sessions/config.py`.

Covered: every settings-screen save site and the failover save flash only report
"Saved" when save_settings returned True (refused writes flash ok=False), and
named_dirs drops an account whose name is not a non-empty str.

Seams follow tests/v1/unit/test_gaps27_cs_ui_screens_b.py: menu and text_input are
scripted, flash is recorded, the settings file lives under tmp_path, and a refused
write is simulated by making config.write_atomic return False. Nothing opens a
terminal, spawns a process or touches the network.
"""

import json

import pytest

from claude_sessions import config as _c
from claude_sessions import failover, ui


@pytest.fixture
def home(monkeypatch, tmp_path):
    root = tmp_path / 'home'
    root.mkdir()
    monkeypatch.setenv('USERPROFILE', str(root))
    monkeypatch.setenv('HOME', str(root))
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)
    monkeypatch.setattr(_c, '_USERPROFILE', str(root))
    monkeypatch.setattr(_c, 'settings_file', str(root / '.claude' / 'archeus.json'))
    monkeypatch.setattr(ui, 'find_editor', lambda: None)
    monkeypatch.setattr(ui, 'get_claude_exe', lambda: None)
    monkeypatch.setattr(_c, 'models', lambda *a: (['claude-test-model'], ['Test model']))
    monkeypatch.chdir(tmp_path)
    return root


@pytest.fixture
def flashes(monkeypatch):
    calls = []
    monkeypatch.setattr(ui, 'flash', lambda msg, ok=True, secs=0.8: calls.append((msg, ok)))
    return calls


def _seed(home, data):
    cfg = home / '.claude' / 'archeus.json'
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps(data), encoding='utf-8')
    return cfg


def _script(monkeypatch, menus, texts=()):
    menu_seq, text_seq = list(menus), list(texts)

    def fake_menu(items, title, *a, **k):
        assert menu_seq, f'menu shown with no answer left: {title!r}'
        return menu_seq.pop(0)

    monkeypatch.setattr(ui, 'menu', fake_menu)
    monkeypatch.setattr(ui, 'text_input', lambda prompt, default='': text_seq.pop(0))


# (menu answers, text answers) for each settings-screen save site
SAVE_SITES = [
    pytest.param(('claude_exe', 'back'), ('',), id='claude_exe'),
    pytest.param(('claude_config_dir', 'back'), ('',), id='claude_config_dir'),
    pytest.param(('headless_budget_usd', 'back'), ('2',), id='budget'),
    pytest.param(('headless_harness_model', 'back'), ('m',), id='harness_model'),
    pytest.param(('auto_update', 'off', 'back'), (), id='auto_update'),
    pytest.param(('notifications', 'off', 'back'), (), id='notifications'),
    pytest.param(('ui_mode', 'gui', 'back'), (), id='ui_mode'),
    pytest.param(('extract_model', '__default__', 'back'), (), id='extract_model'),
    pytest.param(('headless_harness', '__auto__', 'back'), (), id='headless_harness'),
]


@pytest.mark.parametrize('menus, texts', SAVE_SITES)
def test_settings_save_that_is_refused_is_not_reported_as_saved(
        monkeypatch, home, flashes, menus, texts):
    _seed(home, {})
    monkeypatch.setattr(_c, 'write_atomic', lambda *a, **k: False)
    _script(monkeypatch, menus, texts)
    ui.settings_menu()
    assert flashes, 'a refused save must say so'
    assert not any(ok for _msg, ok in flashes)


@pytest.mark.parametrize('menus, texts', SAVE_SITES)
def test_settings_save_that_lands_is_reported_as_saved(monkeypatch, home, flashes, menus, texts):
    _seed(home, {})
    _script(monkeypatch, menus, texts)
    ui.settings_menu()
    assert any(ok for _msg, ok in flashes)
    assert not any(not ok for _msg, ok in flashes)


def test_failover_models_save_that_is_refused_is_not_reported_as_saved(monkeypatch, home, flashes):
    _seed(home, {'provider_active': 'p1',
                 'providers': [{'id': 'p1', 'name': 'Local'}]})
    monkeypatch.setattr(_c, 'write_atomic', lambda *a, **k: False)
    monkeypatch.setattr(failover, 'is_ready', lambda prof: False)
    monkeypatch.setattr(failover, 'port_of', lambda prof: 4000)
    _script(monkeypatch, ('models', 'back'), ('gpt-a',))
    ui._failover_menu()
    assert flashes and not any(ok for _msg, ok in flashes)


# ── config.named_dirs: account names must be non-empty strings ──

@pytest.mark.parametrize('bad_name', [5, ['x'], None, '', {'k': 'v'}, True])
def test_named_dirs_drops_an_account_whose_name_is_not_a_non_empty_str(tmp_path, bad_name):
    default = str(tmp_path / 'home' / '.claude')
    bad = str(tmp_path / 'bad')
    good = str(tmp_path / 'good')
    out = _c.named_dirs('default', default, [
        {'name': bad_name, 'dir': bad},
        {'name': 'good', 'dir': good},
    ])
    assert out == [('default', default), ('good', good)]


def test_named_dirs_still_defaults_a_missing_name_to_the_dir(tmp_path):
    default = str(tmp_path / 'home' / '.claude')
    other = str(tmp_path / 'other')
    assert _c.named_dirs('default', default, [{'dir': other}]) == [
        ('default', default), (other, other)]


def test_all_config_dirs_never_yields_a_non_str_account_name(monkeypatch, home):
    other = str(home / 'other')
    monkeypatch.setattr(_c, 'load_settings', lambda: {'accounts': [
        {'name': 5, 'dir': str(home / 'a')},
        {'name': ['x'], 'dir': str(home / 'b')},
        {'name': 'work', 'dir': other},
    ]})
    out = _c.all_config_dirs()
    assert all(isinstance(n, str) and n for n, _d in out)
    assert [n for n, _d in out] == ['default', 'work']
