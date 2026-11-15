"""T-2065 · round-2 probes for claude_sessions/mcp.py and the GUI MCP endpoints in
claude_sessions/gui_api.py, plus the .mcp.json readers in archeus/harnesses/sources.py
that the card names. Not duplicated from test_gaps27_cs_mcp_a (line shapes, CRLF,
BOM, secrets in status rows, the detail pager), test_gaps27_cs_mcp_agents_skills_b
(TUI dash-name guard, the remove flash), test_gaps27_cs_gui_api_readers_b (detail
argv fence and redaction), test_gaps3/7/26 and test_gaps27_cs_connections_memory_b
(the '-->' marker refusal).

Probes (file:line at the worktree tip):
 1. mcp.py:101           XFAIL (strict): a server named 'checking-...' is dropped as the
                         'Checking MCP server health' header
 2. mcp.py:365           XFAIL (strict): the TUI HTTP add passes a target that starts with
                         '-' as a bare argv token (no '--' fence)
 3. gui_api.py:2214      XFAIL (strict): api_mcp_remove sends a name starting with '-'
                         as a bare argv token
  4. gui_api.py:2225      XFAIL (strict): api_mcp_add sends a name starting with '-' as a
                         bare argv token; the TUI refuses it, the GUI does not
 5. gui_api.py:2227      XFAIL (strict): api_mcp_add http url starting with '-' is a flag
 6. gui_api.py:2217      XFAIL (strict): api_mcp_remove returns the raw CLI error text,
                         where a Bearer token is printed
 7. gui_api.py:2237      XFAIL (strict): api_mcp_add returns the raw CLI error text, where
                         a Bearer token is printed (api_mcp_detail redacts; add does not)
 8. gui_api.py:2244      XFAIL (strict): api_mcp_add with headers that are not a list or
                         text raises TypeError out of the endpoint instead of refusing
 9. gui_api.py:2230      pass: a stdio command starting with '-' is fenced by '--'
10. mcp.py:96-104       pass: ANSI colour codes around the status symbol still classify
11. mcp.py:103-104      pass: a Windows drive colon in the command does not change the name
12. mcp.py:97-112       pass: non-string stdout yields [] and is cached (no respawn)
13. mcp.py:105-112      pass: status words in another language follow the symbol
14. mcp.py:173-200      pass: an MCP name with separators or device names never names a file
15. mcp.py:173-200      pass: a failed CLAUDE.md replace leaves the old file intact
16. sources.py:188-191  pass: .mcp.json shapes (list, non-dict mcpServers, non-dict entry,
                         BOM, non-UTF-8 bytes) give names or a clean error, never a raise
17. sources.py:188-191  pass: env values in .mcp.json never come back from the names reader

Pinned, reporting only:
 - gui_api.py:2225-2229 and mcp.py:375-392 are not pinned for the header value shape
   (the header text is passed through as one argv token; no test covers its '-' start).
 - sources.py:188-191 returns raw .mcp.json keys, control characters included; whether
   the screen cleans them is outside this card (the row builder is not in mcp.py).

Every config root is under tmp_path with HOME and USERPROFILE pointed there. The CLI,
the runner, the prompts and the editor are faked. No subprocess is started, no network
is used and no account home is read.
"""
import os
from types import SimpleNamespace

import pytest

from claude_sessions import config as _c
from claude_sessions import gui_api
from claude_sessions import proc as _proc

_real_get_claude_exe = _c.get_claude_exe
_c.get_claude_exe = lambda: None                # noqa: E731 — import guard only
try:
    from claude_sessions import mcp as mcp_mod
finally:
    _c.get_claude_exe = _real_get_claude_exe

from archeus.harnesses import sources  # noqa: E402

FAKE_EXE = os.path.join('C:', os.sep, 'fake', 'claude.exe')
HEADER = 'Checking MCP server health...\n\n'
BEARER = 'Bearer abcdef0123456789xyz'


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setattr(mcp_mod, '_status_cache', {})
    monkeypatch.setattr(mcp_mod, 'get_claude_exe', lambda: FAKE_EXE)
    monkeypatch.setattr(_c, 'account_env', lambda cfgdir=None: {})


def _fake_cli(monkeypatch, stdout='', stderr='', returncode=0):
    calls = []

    def run(argv, **kw):
        calls.append(list(argv))
        return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)

    monkeypatch.setattr(_proc, 'run', run)
    return calls


def _fenced(argv, token):
    """The token is an operand, not an option: the word before it is '--'."""
    return argv[argv.index(token) - 1] == '--'


# ── 1. server names that begin with the header word ─────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/mcp.py:101 line.lower().startswith('checking') drops a server "
    "named 'checking-...' along with the 'Checking MCP server health' header"))
def test_a_server_named_checking_is_listed(monkeypatch):
    _fake_cli(monkeypatch, HEADER + 'checking-srv: npx checking-server - ✔ Connected\n')
    names = [n for n, _s in mcp_mod.get_mcp_status(refresh=True)]
    assert 'checking-srv' in names


# ── 2-5. option-shaped names and targets reaching argv ──────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/mcp.py:365 args += [target] sends an HTTP target starting with '-' "
    "as a bare argv token, while the name is refused at mcp.py:343"))
def test_tui_http_target_starting_with_a_dash_is_not_a_flag(monkeypatch):
    texts = iter(['srv', '-h', ''])
    menus = iter(['http', 'local'])
    calls = []
    monkeypatch.setattr(mcp_mod, 'text_input', lambda *a, **k: next(texts))
    monkeypatch.setattr(mcp_mod, 'menu', lambda *a, **k: next(menus))
    monkeypatch.setattr(mcp_mod, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(mcp_mod, '_mcp_run',
                        lambda args, label, **kw: calls.append(list(args)) or ('', False))
    mcp_mod._mcp_add_flow()
    assert calls and _fenced(calls[0], '-h'), calls


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/gui_api.py:2214 api_mcp_remove passes body['name'] as a bare argv "
    "token; api_mcp_detail fences the same input with '--' at gui_api.py:2208"))
def test_gui_remove_name_starting_with_a_dash_is_fenced(monkeypatch):
    calls = _fake_cli(monkeypatch)
    gui_api.api_mcp_remove({}, {'name': '-x', 'scope': 'local'})
    assert calls and _fenced(calls[-1], '-x'), calls


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/gui_api.py:2225 api_mcp_add passes body['name'] as a bare argv token; "
    "the TUI refuses the same name at mcp.py:343"))
def test_gui_add_name_starting_with_a_dash_is_fenced(monkeypatch):
    calls = _fake_cli(monkeypatch)
    gui_api.api_mcp_add({}, {'name': '-x', 'transport': 'stdio', 'command': 'npx srv'})
    assert calls and _fenced(calls[-1], '-x'), calls


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/gui_api.py:2227 api_mcp_add passes the http url as a bare argv token, "
    "so a url starting with '-' is read as a flag"))
def test_gui_add_http_url_starting_with_a_dash_is_fenced(monkeypatch):
    calls = _fake_cli(monkeypatch)
    gui_api.api_mcp_add({}, {'name': 'srv', 'transport': 'http', 'url': '-h'})
    assert calls and _fenced(calls[-1], '-h'), calls


def test_gui_stdio_command_starting_with_a_dash_follows_the_fence(monkeypatch):
    calls = _fake_cli(monkeypatch)
    gui_api.api_mcp_add({}, {'name': 'srv', 'transport': 'stdio', 'command': '-x --y'})
    assert _fenced(calls[-1], '-x')


# ── 6-7. error text reaching the GUI ────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/gui_api.py:2217 api_mcp_remove returns the raw CLI output as 'error'; "
    "api_mcp_detail redacts its output at gui_api.py:2210"))
def test_gui_remove_error_text_is_redacted(monkeypatch):
    _fake_cli(monkeypatch, stderr='error: remove failed, auth %s' % BEARER, returncode=1)
    out = gui_api.api_mcp_remove({}, {'name': 'srv', 'scope': 'local'})
    assert BEARER not in out['error']


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/gui_api.py:2237 api_mcp_add returns the raw CLI output as 'error'; "
    "api_mcp_detail redacts its output at gui_api.py:2210"))
def test_gui_add_error_text_is_redacted(monkeypatch):
    _fake_cli(monkeypatch, stderr='error: add failed, header %s' % BEARER, returncode=1)
    out = gui_api.api_mcp_add({}, {'name': 'srv', 'transport': 'stdio', 'command': 'npx x'})
    assert out['ok'] is False
    assert BEARER not in out['error']


# ── 8. wrong-type input ─────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/gui_api.py:2244 _lines iterates a non-list header/env value, so an int "
    "raises TypeError out of api_mcp_add instead of a clean refusal"))
def test_gui_add_with_a_non_list_header_is_refused_cleanly(monkeypatch):
    _fake_cli(monkeypatch)
    try:
        out = gui_api.api_mcp_add({}, {'name': 'srv', 'transport': 'http',
                                        'url': 'https://x.example.com/mcp', 'headers': 5})
    except ValueError:
        return
    assert out['ok'] is False


# ── pins: correct shapes that already hold ──────────────────────────────────

def test_sgr_colour_codes_around_the_status_still_classify(monkeypatch):
    out = (HEADER + 'alpha: npx a - \x1b[32m✔ Connected\x1b[0m\n'
           + 'beta: npx b - \x1b[31m✘ Failed to connect\x1b[0m\n')
    _fake_cli(monkeypatch, out)
    assert mcp_mod.get_mcp_status(refresh=True) == [('alpha', 'ok'), ('beta', 'fail')]


def test_a_windows_drive_colon_in_the_command_does_not_change_the_name(monkeypatch):
    _fake_cli(monkeypatch, HEADER + 'srv: C:\\tools\\srv.exe --port 9 - ✔ Connected\n')
    assert mcp_mod.get_mcp_status(refresh=True) == [('srv', 'ok')]


def test_non_string_stdout_is_an_empty_list_and_is_cached(monkeypatch):
    calls = _fake_cli(monkeypatch, stdout=None, stderr=None)
    assert mcp_mod.get_mcp_status(refresh=True) == []
    assert mcp_mod.get_mcp_status() == []
    assert len(calls) == 1


def test_status_words_in_another_language_follow_the_symbol(monkeypatch):
    out = (HEADER + 'alpha: npx a - ✔ Verbunden\n'
           + 'beta: npx b - ✘ Fehler beim Verbinden\n')
    _fake_cli(monkeypatch, out)
    assert mcp_mod.get_mcp_status(refresh=True) == [('alpha', 'ok'), ('beta', 'fail')]


def test_an_mcp_name_with_separators_or_device_names_names_no_file(tmp_path, monkeypatch):
    target = tmp_path / 'acct' / 'CLAUDE.md'
    target.parent.mkdir()
    monkeypatch.setattr(_c, 'global_claude_md_for', lambda cfgdir=None: str(target))
    for name in ('..', 'CON', 'a/b', 'a\\b'):
        assert mcp_mod.update_global_claude_md_mcp(name, 'DOC') is True
    assert sorted(os.listdir(target.parent)) == ['CLAUDE.md']


def test_a_failed_claude_md_replace_leaves_the_old_file_intact(tmp_path, monkeypatch):
    target = tmp_path / 'CLAUDE.md'
    target.write_text('# keep me\n', encoding='utf-8')
    monkeypatch.setattr(_c, 'global_claude_md_for', lambda cfgdir=None: str(target))

    def boom(src, dst):
        raise OSError('disk full')

    monkeypatch.setattr(os, 'replace', boom)
    assert mcp_mod.update_global_claude_md_mcp('srv', 'DOC') is False
    assert target.read_text(encoding='utf-8') == '# keep me\n'


@pytest.mark.parametrize('raw, expected', [
    (b'["not", "an", "object"]', ([], 'not a JSON object')),
    (b'{"mcpServers": ["a", "b"]}', ([], None)),
    (b'{"mcpServers": {"ok": {"command": "x"}, "bad": 7}}', (['bad', 'ok'], None)),
    (b'\xef\xbb\xbf{"mcpServers": {"bom": {}}}', (['bom'], None)),
    (b'\xff\xfe{"mcpServers": {}}', ([], 'not JSON')),
])
def test_mcp_json_shapes_give_names_or_a_clean_error(tmp_path, raw, expected):
    p = tmp_path / '.mcp.json'
    p.write_bytes(raw)
    names, err = sources._mcp_names(str(p))
    assert (names, err) == expected


def test_env_values_in_mcp_json_never_come_back_from_the_names_reader(tmp_path):
    secret = 'sk-live-abcdef0123456789'
    p = tmp_path / '.mcp.json'
    p.write_text('{"mcpServers": {"srv": {"command": "npx", '
                 '"env": {"API_KEY": "%s"}}}}' % secret, encoding='utf-8')
    names, err = sources._mcp_names(str(p))
    assert names == ['srv'] and err is None
    assert secret not in repr((names, err))
