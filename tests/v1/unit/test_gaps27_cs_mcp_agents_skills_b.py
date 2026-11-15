"""T-2022 · round-2 probes for claude_sessions/mcp.py, agents.py, skills.py and
plugins.py. Not duplicated from test_gaps27_cs_mcp_a, _agents_a, _skills_a,
_plugins_a, _connections_a or test_gaps27_skillscan_a.

Probes (file:line at the worktree tip):
 1. agents.py:37-54      BOM and CRLF agent frontmatter parse to clean values (pass)
 2. skills.py:103-135    CRLF folded description joins its continuation lines (pass)
 3. agents.py:37 /       a frontmatter block with no closing fence reads as no meta
    skills.py:103          and the whole text as body, in both parsers (pass)
 4. plugins.py:449-453   a leading '-' id is refused before any CLI call (pass)
 5. plugins.py:449       a non-string plugin name is refused cleanly (pass)
 6. mcp.py:399-403       a successful remove flashes Removed (pass)
 7. agents.py:66         XFAIL: a failed write truncates the agent file it replaces
 8. skills.py:147        XFAIL: a failed write truncates the SKILL.md it replaces
 9. skills.py:817        XFAIL: a failed write truncates the SKILL.md it replaces (raw path)
10. mcp.py:399-403       XFAIL: a failed remove still flashes Removed
11. mcp.py:354 / 386     XFAIL: a name starting with '-' lands in an option position of argv
12. plugins.py:427       XFAIL: update_marketplaces with a non-string name raises AttributeError
13. plugins.py:450       XFAIL: remove_plugin with a non-string key raises AttributeError
14. plugins.py:463       XFAIL: update_plugin with a non-string key raises AttributeError

Pinned, reporting only (existing tests, not xfailed here):
 - mcp.py:386-392 detail pager shows `claude mcp get` output verbatim, env values
   and header values included (test_gaps27_cs_mcp_a probe 7).
 - agents.py:56-70 write_agent stringifies a list value into the frontmatter line
   (test_gaps27_cs_agents_a.py:125), so tools=['Read'] becomes a Python repr line.

Every root is under tmp_path with HOME and USERPROFILE pointed there. proc.run is
replaced by a function that fails the test if it is reached. The CLI, the menu,
the prompt, the flash and the pager are faked. No subprocess is started.
"""
import threading
from types import SimpleNamespace

import pytest

from claude_sessions import agents, plugins, skills
from claude_sessions import config as _c
from claude_sessions import proc as _proc

FAKE_EXE = 'C:\\fake\\claude.exe'

_real_get_claude_exe = _c.get_claude_exe
_real_start = threading.Thread.start
_c.get_claude_exe = lambda: None                # noqa: E731 — import guard only
threading.Thread.start = lambda self: None      # the module starts a poller on import
try:
    from claude_sessions import mcp as mcp_mod
finally:
    _c.get_claude_exe = _real_get_claude_exe
    threading.Thread.start = _real_start


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setattr(mcp_mod, 'get_claude_exe', lambda: FAKE_EXE)
    monkeypatch.setattr(mcp_mod, 'mcp_servers', [])

    def no_real_process(*a, **k):
        raise AssertionError('a probe reached proc.run')

    monkeypatch.setattr(_proc, 'run', no_real_process)


@pytest.fixture
def flashes(monkeypatch):
    seen = []
    monkeypatch.setattr(mcp_mod, 'flash', lambda msg, ok=True, secs=0.8: seen.append((msg, ok)))
    return seen


# ── passing pins ─────────────────────────────────────────────────────────────

def test_agent_bom_and_crlf_frontmatter_parse_to_clean_values(tmp_path):
    p = tmp_path / 'a.md'
    p.write_bytes('\ufeff---\r\nname: reviewer\r\ndescription: checks code\r\n'
                  '---\r\n\r\nBody line\r\n'.encode('utf-8'))

    meta, body = agents.parse_agent(str(p))

    assert meta == {'name': 'reviewer', 'description': 'checks code'}
    assert 'Body line' in body and '\ufeff' not in body


def test_skill_folded_description_with_crlf_joins_its_continuation_lines(tmp_path):
    d = tmp_path / 's'
    d.mkdir()
    (d / 'SKILL.md').write_bytes(b'---\r\nname: s\r\ndescription: >-\r\n'
                                 b'  first line\r\n  second line\r\n---\r\nBody\r\n')

    meta, _body = skills.parse_skill(str(d))

    assert meta['description'] == 'first line second line'
    assert meta['name'] == 's'


@pytest.mark.parametrize('kind', ['agent', 'skill'])
def test_frontmatter_without_a_closing_fence_is_all_body(tmp_path, kind):
    text = '---\nname: x\ndescription: y\nthe rest of the file\n'
    if kind == 'agent':
        p = tmp_path / 'x.md'
        p.write_text(text, encoding='utf-8')
        meta, body = agents.parse_agent(str(p))
    else:
        d = tmp_path / 'x'
        d.mkdir()
        (d / 'SKILL.md').write_text(text, encoding='utf-8')
        meta, body = skills.parse_skill(str(d))

    assert meta == {}
    assert body == text


def test_remove_plugin_with_a_leading_dash_is_refused_before_the_cli(monkeypatch):
    calls = []
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: calls.append(a) or (True, ''))

    ok, msg = plugins.remove_plugin('-rf')

    assert ok is False and msg
    assert calls == []


def test_install_plugin_with_a_non_string_name_is_refused(monkeypatch):
    calls = []
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: calls.append(a) or (True, ''))

    ok, msg = plugins.install_plugin(['x'], 'm')

    assert ok is False and msg
    assert calls == []


def test_a_successful_remove_flashes_removed_and_leaves_the_detail(monkeypatch, flashes):
    runs = []

    def run_mcp(args, label, **kw):
        runs.append(args)
        return ('', False)

    keys = iter(['d'])
    monkeypatch.setattr(mcp_mod, '_mcp_run', run_mcp)
    monkeypatch.setattr(mcp_mod, 'pager', lambda *a, **k: next(keys, 'q'))
    monkeypatch.setattr(mcp_mod, 'menu', lambda *a, **k: 'local')
    monkeypatch.setattr(mcp_mod, 'confirm', lambda *a, **k: True)

    mcp_mod._mcp_detail('srv')

    assert ['remove', 'srv', '-s', 'local'] in runs
    assert flashes == [('Removed srv', True)]


# ── strict xfails: source defects ────────────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="agents.py:66 write_agent opens the agent file 'w' before "
                      "encoding its text, so a body that cannot be encoded leaves "
                      "the existing file empty and returns False")
def test_a_failed_agent_write_keeps_the_agent_it_was_replacing(tmp_path):
    p = tmp_path / 'reviewer.md'
    p.write_text('---\nname: reviewer\n---\n\nold body\n', encoding='utf-8')

    assert agents.write_agent(str(p), {'name': 'reviewer'}, 'new \ud800 body') is False

    assert p.read_text(encoding='utf-8') == '---\nname: reviewer\n---\n\nold body\n'


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="skills.py:147 write_skill opens SKILL.md 'w' before encoding "
                      "its text, so a failed write empties the skill it replaces")
def test_a_failed_skill_write_keeps_the_skill_it_was_replacing(tmp_path):
    d = tmp_path / 'reviewer'
    d.mkdir()
    (d / 'SKILL.md').write_text('---\nname: reviewer\n---\n\nold body\n', encoding='utf-8')

    assert skills.write_skill(str(d), {'name': 'reviewer'}, 'new \ud800 body') is False

    assert (d / 'SKILL.md').read_text(encoding='utf-8') == '---\nname: reviewer\n---\n\nold body\n'


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="skills.py:817 write_skill_raw opens SKILL.md 'w' before encoding "
                      "its content, so a failed write empties the skill it replaces")
def test_a_failed_raw_skill_write_keeps_the_skill_it_was_replacing(tmp_path):
    d = tmp_path / 'reviewer'
    d.mkdir()
    (d / 'SKILL.md').write_text('old skill\n', encoding='utf-8')

    assert skills.write_skill_raw(str(tmp_path), 'reviewer', 'new \ud800 skill') == ''

    assert (d / 'SKILL.md').read_text(encoding='utf-8') == 'old skill\n'


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="mcp.py:399-403 _mcp_detail ignores the remove result and flashes "
                      "'Removed' even when claude mcp remove failed (None)")
def test_a_failed_remove_is_not_reported_as_removed(monkeypatch, flashes):
    keys = iter(['d'])
    monkeypatch.setattr(mcp_mod, '_mcp_run', lambda args, label, **kw: (None, False))
    monkeypatch.setattr(mcp_mod, 'pager', lambda *a, **k: next(keys, 'q'))
    monkeypatch.setattr(mcp_mod, 'menu', lambda *a, **k: 'local')
    monkeypatch.setattr(mcp_mod, 'confirm', lambda *a, **k: True)

    mcp_mod._mcp_detail('srv')

    assert not any(msg.startswith('Removed') for msg, _ok in flashes), flashes


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="mcp.py:354 and :386 put a user-typed server name before the "
                      "options in `claude mcp add`, so a name such as '-h' is read as "
                      "a flag; a clean refusal is expected")
def test_a_server_name_starting_with_a_dash_is_not_sent_as_a_flag(monkeypatch):
    texts = iter(['-h', 'npx srv', ''])
    menus = iter(['stdio', 'local'])
    calls = []
    monkeypatch.setattr(mcp_mod, 'text_input', lambda *a, **k: next(texts))
    monkeypatch.setattr(mcp_mod, 'menu', lambda *a, **k: next(menus))
    monkeypatch.setattr(mcp_mod, '_mcp_run',
                        lambda args, label, **kw: calls.append(args) or ('', False))

    mcp_mod._mcp_add_flow()

    assert not calls or '-h' not in calls[0], calls


@pytest.mark.xfail(strict=True, raises=AttributeError,
               reason="plugins.py:427 update_marketplaces calls .strip() on a non-string "
                      "name; a refusal tuple is expected")
def test_update_marketplaces_refuses_a_non_string_name(monkeypatch):
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: (True, ''))

    ok, msg = plugins.update_marketplaces(5)

    assert ok is False and msg


@pytest.mark.xfail(strict=True, raises=AttributeError,
               reason="plugins.py:450 remove_plugin calls .strip() on a non-string key; "
                      "a refusal tuple is expected")
def test_remove_plugin_refuses_a_non_string_key(monkeypatch):
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: (True, ''))

    ok, msg = plugins.remove_plugin(5)

    assert ok is False and msg


@pytest.mark.xfail(strict=True, raises=AttributeError,
               reason="plugins.py:463 update_plugin calls .strip() on a non-string key; "
                      "a refusal tuple is expected")
def test_update_plugin_refuses_a_non_string_key(monkeypatch):
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: (True, ''))

    ok, msg = plugins.update_plugin(['x'])

    assert ok is False and msg
