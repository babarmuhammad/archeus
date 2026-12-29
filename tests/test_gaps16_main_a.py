from claude_sessions import main
from claude_sessions import config as _c
from claude_sessions import omniroute
from claude_sessions import ui


FULL_OPTS = {'effort': 'high', 'model': 'm-1', 'perm': 'acceptEdits',
             'name': 'nm', 'worktree': 'wt', 'cfgdir': 'cfgdir',
             'agent': 'ag', 'agents_json': 'agj', 'max_thinking': '8000',
             'subagent_model': 'sm', 'provider': 'omni-1',
             'provider_model': 'qwen-x'}


def _no_menu(*_a, **_k):
    raise AssertionError('menu must not be called')


def test_pick_provider_model_plain_kind(monkeypatch):
    seen = []

    def fake_input(prompt, default=''):
        seen.append((prompt, default))
        return typed

    monkeypatch.setattr(ui, 'text_input', fake_input)
    monkeypatch.setattr(main, 'menu', _no_menu)
    prof = {'name': 'p', 'kind': 'anthropic', 'model': 'claude-x'}

    typed = 'typed-id'
    assert main._pick_provider_model(prof) == 'typed-id'
    typed = ''
    assert main._pick_provider_model(prof) == 'claude-x'
    assert seen == [('Model id', 'claude-x'), ('Model id', 'claude-x')]
    assert main._pick_provider_model(None) == ''


def test_pick_provider_model_catalogue_error_falls_back(monkeypatch):
    def boom(base_url, api_key=''):
        raise RuntimeError('down')

    monkeypatch.setattr(omniroute, 'list_models', boom)
    monkeypatch.setattr(main, 'menu', _no_menu)
    prof = {'name': 'omni', 'kind': 'omniroute', 'model': 'm0',
            'base_url': 'http://x', 'api_key': ''}

    assert main._pick_provider_model(prof) == 'm0'


def test_pick_provider_model_empty_catalogue(monkeypatch):
    monkeypatch.setattr(omniroute, 'list_models', lambda b, k='': [])
    monkeypatch.setattr(main, 'menu', _no_menu)
    prof = {'name': 'omni', 'kind': 'omniroute', 'model': 'm0'}

    assert main._pick_provider_model(prof) == 'm0'


def test_pick_provider_model_menu_escape_and_pick(monkeypatch):
    monkeypatch.setattr(omniroute, 'list_models',
                        lambda b, k='': [('m1', 'One'), ('m2', 'Two')])
    calls = []

    def fake_menu(items, title, *a, **k):
        calls.append((items, title))
        return picked

    monkeypatch.setattr(main, 'menu', fake_menu)
    prof = {'name': 'omni', 'kind': 'omniroute', 'model': 'm0'}

    picked = None
    assert main._pick_provider_model(prof) == 'm0'
    picked = 'm2'
    assert main._pick_provider_model(prof) == 'm2'

    items, title = calls[0]
    assert items[0] == ('◉  auto/coding (dynamic router)', omniroute.AUTO_MODEL)
    assert items[1:] == [('●  One', 'm1'), ('●  Two', 'm2')]
    assert title == 'MODEL  /  omni'


def test_build_choice_line_strips_pipes_and_sentinels(monkeypatch):
    monkeypatch.setattr(main, 'config_dir', 'cfgdir')
    opts = {'effort': 'hi|gh', 'model': '', 'perm': 'p', 'name': 'n',
            'worktree': '', 'cfgdir': 'c|fg'}

    line = main.build_choice_line('p', None, 'ch', opts)

    assert line == 'v8|p|-|ch|high|-|p|n|-|cfg|-|-|-|-|-|-'

    line = main.build_choice_line('p', 'enc', 'ch',
                                  {'effort': '', 'model': '', 'perm': '',
                                   'name': '', 'worktree': ''})
    assert line.split('|')[9] == 'cfgdir'


def test_choice_line_v8_roundtrip():
    line = main.build_choice_line('/p', 'enc', 'ch', FULL_OPTS)
    path, enc, choice, opts = main.parse_choice_line(line + '\r\n')

    assert (path, enc, choice) == ('/p', 'enc', 'ch')
    assert opts == FULL_OPTS


def test_parse_legacy_and_short_lines():
    path, enc, choice, opts = main.parse_choice_line('p|e|ch|eff|mod')

    assert (path, enc, choice) == ('p', 'e', 'ch')
    assert opts['effort'] == 'eff' and opts['model'] == 'mod'
    assert opts['provider'] == '' and opts['provider_model'] == ''

    assert main.parse_choice_line('p')[:3] == ('p', '', '')
    assert main.parse_choice_line('v8|p')[:3] == ('p', '', '')


def test_parse_strips_crlf_and_sentinel():
    line = 'v8|p|-|-|-|-|-|-|-|-|-|-|-|-|-|-\r\n'
    path, enc, choice, opts = main.parse_choice_line(line)

    assert (path, enc, choice) == ('p', '', '')
    assert all(v == '' for v in opts.values())


def test_parse_v7_provider_from_active_profile(monkeypatch):
    monkeypatch.setattr(_c, 'active_provider', lambda s=None: {'id': 'omni-1'})
    line = 'v7|p|enc|ch|eff|mod|perm|nm|wt|cfg|ag|agj|mt|sm|qwen-x'

    _, _, _, opts = main.parse_choice_line(line)

    assert opts['provider_model'] == 'qwen-x'
    assert opts['provider'] == 'omni-1'
    assert opts['model'] == 'mod'


def test_parse_v7_no_active_provider(monkeypatch):
    monkeypatch.setattr(_c, 'active_provider', lambda s=None: None)
    line = 'v7|p|enc|ch|eff|mod|perm|nm|wt|cfg|ag|agj|mt|sm|qwen-x'

    _, _, _, opts = main.parse_choice_line(line)

    assert opts['provider'] == ''
    assert opts['provider_model'] == 'qwen-x'


def test_parse_unknown_version_shape():
    path, enc, choice, opts = main.parse_choice_line('v9|p|e|c|eff|mod')

    assert path == 'v9' and enc == 'p' and choice == 'e'
    assert opts['effort'] == 'c' and opts['model'] == 'eff'
