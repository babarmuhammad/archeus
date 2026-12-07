"""P24 review fixes (fyq981): MCP detail masking, MCP scope and command checks,
and the cfgdir gate on plugin and MCP routes."""

import os

import pytest

from claude_sessions import gui_api, mcp, plugins

DETAIL = (
    "srv-one:\n"
    "  Scope: Local config (private to you in this project)\n"
    "  Status: ✓ Connected\n"
    "  Type: stdio\n"
    "  Command: npx\n"
    "  Args: -y some-pkg\n"
    "  Environment:\n"
    "    API_BASE=https://api.example.invalid\n"
    "    MY_SETTING=hunter2hunter2hunter2\n"
    "    GITHUB_PAT=[redacted]\n"
    "    DB_URL=postgres://[redacted]@db.example.invalid/x\n"
    "  Headers:\n"
    "    X-Custom-Key: plainvalue12345678\n"
    "    Authorization: [redacted]\n"
)
PLANTED = ('hunter2hunter2hunter2', 'plainvalue12345678')
KEYS = ('MY_SETTING', 'X-Custom-Key', 'API_BASE', 'Authorization')
UNCHANGED = ('  Scope: Local config (private to you in this project)',
             '  Status: ✓ Connected', '  Command: npx', '  Args: -y some-pkg')


def _calls(monkeypatch):
    calls = []
    monkeypatch.setattr(mcp, 'mcp_cli', lambda args, cfgdir=None, timeout=60:
                        calls.append(list(args)) or (True, DETAIL))
    return calls


def test_a_block_line_without_a_separator_is_masked_whole():
    out = mcp.mask_detail('  Environment:\n    plainkeyonly-secret\n')
    assert 'plainkeyonly-secret' not in out and '[redacted]' in out


def test_api_detail_hides_env_and_header_values(monkeypatch):
    _calls(monkeypatch)
    text = gui_api.api_mcp_detail({'name': 'srv-one'}, None)['text']
    for v in PLANTED:
        assert v not in text
    for k in KEYS:
        assert k in text
    for line in UNCHANGED:
        assert line in text.splitlines()


@pytest.mark.xfail(strict=True, reason='OWNER: the TUI pager still shows mcp get values verbatim '
                   '(pinned by test_detail_pager_shows_mcp_get_output_verbatim); recommend masking '
                   'the values through mcp.mask_detail as the GUI does')
def test_tui_detail_hides_env_and_header_values(monkeypatch):
    shown = []
    monkeypatch.setattr(mcp, '_mcp_run', lambda args, label, **kw: (DETAIL, False))
    monkeypatch.setattr(mcp, 'pager', lambda crumbs, lines, **kw: shown.append('\n'.join(lines)))
    mcp._mcp_detail('srv-one')
    text = shown[0]
    for v in PLANTED:
        assert v not in text
    for k in KEYS:
        assert k in text
    for line in UNCHANGED:
        assert line in text.splitlines()


@pytest.mark.parametrize('scope', ['-s', '--x', 'project; rm', 'LOCAL', ''])
def test_api_add_refuses_a_scope_outside_the_allowlist(monkeypatch, scope):
    calls = _calls(monkeypatch)
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_mcp_add({}, {'name': 'srv', 'transport': 'stdio', 'command': 'npx x',
                                 'scope': scope})
    assert calls == []


@pytest.mark.parametrize('scope', ['-s', '--x', 'everywhere'])
def test_api_remove_refuses_a_scope_outside_the_allowlist(monkeypatch, scope):
    calls = _calls(monkeypatch)
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_mcp_remove({}, {'name': 'srv', 'scope': scope})
    assert calls == []


@pytest.mark.parametrize('body', [{'name': 'srv', 'transport': 'stdio'},
                                  {'name': 'srv', 'transport': 'stdio', 'command': None}])
def test_api_add_refuses_a_missing_command(monkeypatch, body):
    calls = _calls(monkeypatch)
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_mcp_add({}, body)
    assert calls == []


def _unregistered_home(tmp_path):
    d = tmp_path / 'victim'
    d.mkdir()
    return str(d)


@pytest.mark.parametrize('spell', ['plain', 'trailing', 'dotdot', 'upper'])
def test_cfgdir_outside_known_homes_is_a_400_and_runs_nothing(monkeypatch, tmp_path, spell):
    victim = _unregistered_home(tmp_path)
    if spell == 'trailing':
        victim += os.sep
    elif spell == 'dotdot':
        victim = os.path.join(victim, '..', 'victim')
    elif spell == 'upper':
        victim = victim.upper()
    ran = []
    monkeypatch.setattr(plugins, 'install_plugin', lambda *a, **k: ran.append(a) or (True, 'x'))
    monkeypatch.setattr(plugins, 'add_marketplace', lambda *a, **k: ran.append(a) or (True, 'x'))
    monkeypatch.setattr(mcp, 'mcp_cli', lambda *a, **k: ran.append(a) or (True, ''))
    routes = [
        (gui_api.api_plugin_install, {'name': 'p', 'marketplace': 'm', 'cfgdir': victim}),
        (gui_api.api_plugin_marketplace_add, {'source': 'x/y', 'cfgdir': victim}),
        (gui_api.api_mcp_add, {'name': 'srv', 'transport': 'stdio', 'command': 'npx x',
                               'cfgdir': victim}),
    ]
    for fn, body in routes:
        with pytest.raises(gui_api.BadRequest):
            gui_api.call(fn, None, body)
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_mcp_detail, {'name': 'srv', 'cfgdir': victim}, None)
    assert ran == []
