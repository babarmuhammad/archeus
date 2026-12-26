"""R52 probes for claude_sessions/claude_md.py (sentinel block splice), mcp.py (the
global CLAUDE.md MCP section writer) and system_prompt.py (the merged system prompt).

Strict xfails name the source line they fail on:
  system_prompt.py  a non-UTF-8 prompt file is read with errors='ignore', which
                    drops its accented bytes silently

Every other probe is a branch no existing test names. No process is started and
every file lives under tmp_path.
"""

import os

import pytest

from claude_sessions import claude_md as cm
from claude_sessions import mcp as mcp_mod
from claude_sessions import system_prompt as sp

MS = cm._MEMORY_START
ME = cm._MEMORY_END


def _section(body):
    return f"{MS}\n## Project memory\n{body}\n{ME}\n"


def test_a_stray_start_stops_at_a_crlf_blank_line_and_keeps_the_prose_after_it():
    text = 'keep\r\n' + MS + '\r\necho\r\n\r\nuser prose\r\n'
    assert cm._drop_blocks(text, MS, ME) == 'keep\r\nuser prose\r\n'


def test_a_block_appended_to_an_empty_file_gives_a_title_and_one_block(tmp_path):
    p = tmp_path / 'CLAUDE.md'
    p.write_text('', encoding='utf-8', newline='')
    ok, old, new = cm.upsert_block(str(tmp_path), MS, ME, _section('body'))
    assert ok is True and old == ''
    assert new.startswith('# ' + tmp_path.name + '\n\n')
    assert new.count(MS) == 1 and new.count(ME) == 1
    assert p.read_bytes().decode('utf-8') == new


@pytest.mark.xfail(strict=True, reason='OWNER: fyq1450 refuses a CLAUDE.md whose archeus markers are not exactly one START then one END (owner r52:345); this pin expects the old repair. Recommend: keep the refusal and retire or rewrite this pin.')
def test_an_unclosed_start_stays_as_prose_and_a_fresh_block_follows_it(tmp_path):
    (tmp_path / 'CLAUDE.md').write_text('keep\n' + MS + '\nprose\n', encoding='utf-8', newline='')
    ok, _old, new = cm.upsert_block(str(tmp_path), MS, ME, _section('fresh'))
    assert ok is True
    assert 'prose' in new and 'keep' in new
    assert cm.block_span(new, MS, ME) is not None
    assert 'fresh' in new[new.index(MS, new.index('prose')):]


def test_the_mcp_block_in_a_crlf_global_file_uses_crlf_throughout(tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    old_block = '<!-- MCP:srv:START -->\r\n## MCP: srv\r\nold\r\n<!-- MCP:srv:END -->\r\n'
    (home / 'CLAUDE.md').write_bytes(('keep\r\n' + old_block + 'after\r\n').encode('utf-8'))
    assert mcp_mod.update_global_claude_md_mcp('srv', 'new doc', cfgdir=str(home)) is True
    out = (home / 'CLAUDE.md').read_bytes().decode('utf-8')
    assert 'new doc' in out and 'old' not in out.replace('new doc', '')
    assert out.replace('\r\n', '').count('\n') == 0


def test_a_prompt_path_with_spaces_and_unicode_is_created_and_written(tmp_path):
    out = tmp_path / 'Progetto è 1' / 'out dir' / 'merged.txt'
    got = sp.merged_system_prompt(str(tmp_path / 'missing prompt.txt'), 'POINTER', str(out))
    assert got == str(out)
    assert out.read_text(encoding='utf-8') == 'POINTER'


def test_a_missing_base_prompt_file_merges_to_the_pointer_alone(tmp_path):
    out = tmp_path / 'merged.txt'
    sp.merged_system_prompt(str(tmp_path / 'absent.txt'), 'POINTER', str(out))
    assert out.read_text(encoding='utf-8') == 'POINTER'


@pytest.mark.xfail(strict=True, reason='system_prompt.py merged_system_prompt reads a non-UTF-8 prompt with errors=ignore, dropping the accented byte')
def test_an_accented_cp1252_prompt_keeps_its_letters_in_the_merge(tmp_path):
    base = tmp_path / 'system-prompt.txt'
    base.write_bytes(b'Caff\xe8 e cornetto\r\n')
    out = tmp_path / 'merged.txt'
    sp.merged_system_prompt(str(base), 'POINTER', str(out))
    assert 'Caffè e cornetto' in out.read_text(encoding='utf-8')
