"""Gap tests for gui.state_payload, the boot payload the SPA reads on load.

The payload is readable by anything that reaches the page, so the provider and
otel tests plant synthetic canaries and assert they never appear in the JSON.
Every store, config, session, harness and model read is faked; config_dir is a
tmp_path directory and gui.list_projects is a constant list.
"""
import json
import os

import pytest

from claude_sessions import config, gui, harnesses, models, session_menu, sessions, store, themes

CANARY = 'sk-canary-synthetic-payload'
CANARY_OTEL = 'Authorization=Bearer canary-synthetic-otel'


@pytest.fixture
def boot(monkeypatch, tmp_path):
    s = {}
    cfg = os.path.join(str(tmp_path), 'cfg')
    monkeypatch.setattr(gui, 'load_settings', lambda: s)
    monkeypatch.setattr(gui, 'list_projects', lambda: [])
    monkeypatch.setattr(gui, 'all_config_dirs', lambda: [('work', os.path.join(str(tmp_path), 'work'))])
    monkeypatch.setattr(config, 'config_dir', cfg)
    monkeypatch.setattr(sessions, 'load_recent_sessions', lambda n=5: [])
    monkeypatch.setattr(sessions, 'load_name', lambda f, sid: '')
    monkeypatch.setattr(sessions, 'get_session_title', lambda p: '')
    monkeypatch.setattr(sessions, 'format_age', lambda m: '5m')
    monkeypatch.setattr(store, 'project_folder',
                        lambda cfgdir, enc: os.path.join(str(tmp_path), 'p', enc))
    monkeypatch.setattr(store, 'transcript_path', lambda f, sid: os.path.join(f, sid + '.jsonl'))
    monkeypatch.setattr(config, 'models', lambda *a: (['m1'], {'m1': 'Model one'}))
    monkeypatch.setattr(config, 'model_card_rows', lambda *a: [])
    monkeypatch.setattr(config, 'launch_presets', lambda: [])
    monkeypatch.setattr(config, 'advise', lambda m, e: ('ok', ''))
    monkeypatch.setattr(config, 'perm_note', lambda p, m, routed='': ('info', ''))
    monkeypatch.setattr(config, 'frontier_rows', lambda: [])
    monkeypatch.setattr(config, 'provider_profiles', lambda s=None: [])
    monkeypatch.setattr(config, 'hidden_projects', lambda s=None: set())
    monkeypatch.setattr(models, 'retired_pins', lambda: [])
    monkeypatch.setattr(harnesses, 'launch_targets', lambda: [])
    monkeypatch.setattr(harnesses, 'default_target', lambda: 'claude')
    monkeypatch.setattr(harnesses, 'ids', lambda: [])
    monkeypatch.setattr(session_menu, 'key_rows', lambda: [])
    return s


def test_state_payload_providers_carry_no_key(boot, monkeypatch):
    monkeypatch.setattr(config, 'provider_profiles', lambda s=None: [
        {'id': 'p1', 'name': 'Gate', 'api_key': CANARY, 'gateway_target_api_key': CANARY}])

    p = gui.state_payload()

    assert p['providers'][0]['api_key_set'] is True
    assert p['providers'][0]['gateway_target_api_key_set'] is True
    assert CANARY not in json.dumps(p)


def test_state_payload_otel_write_only(boot):
    boot['otel_enabled'] = True
    boot['otel_headers'] = CANARY_OTEL
    boot['otel_endpoint'] = 'http://127.0.0.1:4318'

    p = gui.state_payload()

    assert p['otel_has_headers'] is True
    assert p['otel_enabled'] is True
    assert p['otel_endpoint'] == 'http://127.0.0.1:4318'
    assert 'otel_headers' not in p
    assert CANARY_OTEL not in json.dumps(p)


def test_state_payload_recent_name_fallbacks(boot, monkeypatch, tmp_path):
    cfg = os.path.join(str(tmp_path), 'cfg')
    rows = [
        {'project_path': '/x/alpha', 'encoded_name': 'E1', 'session_id': 'named',
         'cfgdir': cfg, 'preview': 'ignored', 'timestamp': 1.0},
        {'project_path': '/x/alpha', 'encoded_name': 'E1', 'session_id': 'titled',
         'cfgdir': cfg, 'preview': 'ignored', 'timestamp': 1.0},
        {'project_path': '/x/alpha', 'encoded_name': 'E1', 'session_id': 'preview',
         'cfgdir': cfg, 'preview': 'Preview text', 'timestamp': 1.0},
        {'project_path': '/x/alpha', 'encoded_name': 'E1', 'session_id': 'abcdefghijklmnop',
         'cfgdir': cfg, 'timestamp': None},
    ]
    monkeypatch.setattr(sessions, 'load_recent_sessions', lambda n=5: rows)
    monkeypatch.setattr(sessions, 'load_name', lambda f, sid: 'Saved name' if sid == 'named' else '')
    monkeypatch.setattr(sessions, 'get_session_title',
                        lambda p: 'From transcript' if p.endswith('titled.jsonl') else '')

    recent = {r['sid']: r for r in gui.state_payload()['recent']}

    assert recent['named']['name'] == 'Saved name'
    assert recent['titled']['name'] == 'From transcript'
    assert recent['preview']['name'] == 'Preview text'
    assert recent['abcdefghijklmnop']['name'] == 'abcdefgh'
    assert recent['named']['age'] == '5m'
    assert recent['abcdefghijklmnop']['age'] == ''
    assert recent['named']['project'] == 'alpha'


def test_state_payload_recent_without_encoded_name(boot, monkeypatch, tmp_path):
    cfg = os.path.join(str(tmp_path), 'cfg')
    rows = [
        {'project_path': '/x/n', 'session_id': 'sx', 'cfgdir': cfg, 'timestamp': 1.0},
        {'project_path': '/x/e', 'encoded_name': 'E9', 'session_id': 'sy',
         'cfgdir': cfg, 'timestamp': 1.0},
    ]
    calls = []
    monkeypatch.setattr(sessions, 'load_recent_sessions', lambda n=5: rows)
    monkeypatch.setattr(store, 'project_folder', lambda cfgdir, enc: calls.append(enc) or 'PF')

    recent = {r['sid']: r for r in gui.state_payload()['recent']}

    assert calls == ['E9']
    assert recent['sx']['encoded'] == ''
    assert recent['sx']['cfgdir'] == cfg


def test_state_payload_empty_settings_defaults(boot):
    p = gui.state_payload()

    assert p['ui_mode'] == 'tui'
    assert p['gui_shell'] == 'auto'
    assert p['auto_update'] == 'notify'
    assert p['memory_budget'] == 600
    assert p['headless_budget_usd'] == 0
    assert p['notifications'] is True
    assert p['theme'] == 'default'
    assert p['motion'] == 'full'
    assert p['stage'] == 'lite'
    assert p['surface'] == 0
    assert p['brightness'] == 0
    assert p['side_w'] == 0
    assert p['nav_h'] == 0
    assert p['skin'] == ''
    assert p['world'] == ''
    assert p['otel_enabled'] is False
    assert p['otel_protocol'] == 'http/protobuf'
    assert p['otel_has_headers'] is False
    assert p['defaults'] == {'effort': '', 'model': '', 'perm': '',
                             'max_thinking': '', 'subagent_model': ''}


def test_state_payload_world_validated(boot):
    boot['world'] = 'no-such-world'
    assert gui.state_payload()['world'] == ''

    boot['world'] = 'anime'
    assert gui.state_payload()['world'] == 'anime'


def test_state_payload_geometry_ints(boot):
    boot['side_w'] = '340'
    boot['nav_h'] = None

    p = gui.state_payload()

    assert p['side_w'] == 340
    assert p['nav_h'] == 0


def test_state_payload_options_nesting(boot, monkeypatch):
    monkeypatch.setattr(config, 'models', lambda *a: (['m1', 'm2'], {'m1': 'One', 'm2': 'Two'}))
    monkeypatch.setattr(config, 'perm_note', lambda p, m, routed='': (p, m))
    monkeypatch.setattr(config, 'advise', lambda m, e: (e, m))
    monkeypatch.setattr(config, 'model_card_rows', lambda *a: [['m1', 'card']])
    monkeypatch.setattr(config, 'launch_presets', lambda: [('n', 'd', 'f')])
    monkeypatch.setattr(config, 'frontier_rows', lambda: [('r', 's')])
    monkeypatch.setattr(models, 'retired_pins', lambda: ['old'])

    opts = gui.state_payload()['options']

    assert opts['models'] == ['m1', 'm2']
    assert opts['model_labels'] == {'m1': 'One', 'm2': 'Two'}
    assert opts['efforts'] == config.EFFORTS
    assert set(opts['perm_notes']) == set(config.PERMS)
    assert opts['perm_notes'][config.PERMS[0]]['m1'] == [config.PERMS[0], 'm1']
    assert opts['advice']['m2'][config.EFFORTS[0]] == [config.EFFORTS[0], 'm2']
    assert opts['model_cards'] == [['m1', 'card']]
    assert opts['presets'] == [['n', 'd', 'f']]
    assert opts['model_retired'] == ['old']
    assert opts['frontier'] == [['r', 's']]


def test_state_payload_harness_fields(boot, monkeypatch, tmp_path):
    monkeypatch.setattr(harnesses, 'launch_targets', lambda: [{'id': 'claude'}])
    monkeypatch.setattr(harnesses, 'default_target', lambda: 'claude')
    boot['harnesses_disabled'] = ('codex',)
    boot['providers_disabled'] = ('p9',)
    boot['headless_harness'] = 'claude'

    p = gui.state_payload()

    assert p['launch_targets'] == [{'id': 'claude'}]
    assert p['launch_default'] == 'claude'
    assert p['harnesses_disabled'] == ['codex']
    assert isinstance(p['harnesses_disabled'], list)
    assert p['providers_disabled'] == ['p9']
    assert isinstance(p['providers_disabled'], list)
    assert p['headless_harness'] == 'claude'
    work = os.path.join(str(tmp_path), 'work')
    # fyq1579: each account row carries its home key, as every home the server sends
    from claude_sessions import denygen, harnesses as _hk
    assert p['accounts'] == [{'name': 'work', 'dir': work,
                              'key': _hk.home_key(work, denygen._case_insensitive_fs())}]
    assert p['active_cfgdir'] == config.config_dir


def test_state_payload_tui_keys_and_skins_shape(boot, monkeypatch):
    monkeypatch.setattr(session_menu, 'key_rows', lambda: [('ctrl+x', 'Quit'), ('?', 'Help')])

    p = gui.state_payload()

    assert p['tui_keys'] == [['ctrl+x', 'Quit'], ['?', 'Help']]
    assert p['themes'] == {n: dict(v) for n, v in themes.PALETTES.items()}
    assert p['themes'] is not themes.PALETTES
    for name in themes.SKINS:
        assert p['skins'][name] == dict(themes.SKINS[name])
        assert p['skins'][name] is not themes.SKINS[name]
    for name in themes.WORLDS:
        assert p['worlds'][name] is not themes.WORLDS[name]
    assert p['classic_skins'] == list(themes.CLASSIC_SKINS)
    assert isinstance(p['classic_skins'], list)
