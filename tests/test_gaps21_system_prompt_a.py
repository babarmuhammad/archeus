"""T-1690 — gap tests for `claude_sessions/system_prompt.py` at worktree branch pv20-fxe8.

Probes (branches no existing test pins; existing coverage is in
test_gaps3_claude_sessions_system_prompt.py and test_gaps7_claude_sessions_system_prompt.py):
 1. :17-19   a base file that starts with a UTF-8 BOM keeps the BOM in the merged output
             (strict xfail: system_prompt.py:18 reads with encoding='utf-8' and str.strip()
             does not remove U+FEFF; the repo's own test at test_gaps3 :490 says no BOM
             may reach a file Claude reads)
 2. :18-19   a CRLF base merges with no stray carriage returns in the text Claude reads
 3. :18      a multi-megabyte base is merged whole, pointer last
 4. :18      non-UTF-8 base bytes are dropped (errors='ignore') and do not raise
 5. :17      a base path that is a directory is treated as absent: pointer alone
 6. :20      a bare relative out_path: os.makedirs('') raises (strict xfail:
             system_prompt.py:20 has no guard for a dirname of ''; open() accepts the name)
 7. :63-64   CLAUDE.md past 3000 characters is cut at the cap before it reaches the prompt
 8. :65-66   a whitespace-only existing system prompt adds no EXISTING block

Every path is under tmp_path; the model runner, editor, UI and history seams are faked.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import system_prompt, memory  # noqa: E402

BOM = b'\xef\xbb\xbf'


@pytest.fixture(autouse=True)
def _fake_home(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))


def _text(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


@pytest.mark.xfail(strict=True, reason=(
    "system_prompt.py:18 reads the base with encoding='utf-8' and .strip() does not "
    "remove U+FEFF, so the merged file starts with the BOM bytes; test_gaps3 :490 "
    "requires that no BOM reach a file Claude reads"))
def test_bom_in_base_is_kept_in_merged_output(tmp_path):
    base = tmp_path / 'base.txt'
    base.write_bytes(BOM + b'Rule one\nRule two\n')
    out = tmp_path / 'out' / 'merged.txt'
    system_prompt.merged_system_prompt(str(base), 'POINTER', str(out))
    assert not out.read_bytes().startswith(BOM)


def test_crlf_base_merges_without_stray_carriage_returns(tmp_path):
    base = tmp_path / 'base.txt'
    base.write_bytes(b'Rule one\r\nRule two\r\n\r\n')
    out = tmp_path / 'merged.txt'
    system_prompt.merged_system_prompt(str(base), 'POINTER', str(out))
    assert _text(out) == 'Rule one\nRule two\n\nPOINTER'


def test_multi_megabyte_base_is_merged_whole(tmp_path):
    base = tmp_path / 'big.txt'
    lines = [f'rule {i:07d} keep this line\n' for i in range(150_000)]
    base.write_text(''.join(lines), encoding='utf-8')
    out = tmp_path / 'merged.txt'
    system_prompt.merged_system_prompt(str(base), 'POINTER', str(out))
    text = _text(out)
    assert text.startswith('rule 0000000 keep this line\n')
    assert text.endswith('rule 0149999 keep this line\n\nPOINTER')
    assert text.count('keep this line') == 150_000


def test_non_utf8_base_bytes_are_dropped_and_do_not_raise(tmp_path):
    base = tmp_path / 'base.txt'
    base.write_bytes(b'Caf\xe9 rules\nLine two\n')
    out = tmp_path / 'merged.txt'
    system_prompt.merged_system_prompt(str(base), 'POINTER', str(out))
    assert _text(out) == 'Caf rules\nLine two\n\nPOINTER'


def test_base_path_that_is_a_directory_is_treated_as_absent(tmp_path):
    base_dir = tmp_path / 'system-prompt.txt'
    base_dir.mkdir()
    out = tmp_path / 'merged.txt'
    system_prompt.merged_system_prompt(str(base_dir), 'POINTER', str(out))
    assert _text(out) == 'POINTER'


@pytest.mark.xfail(strict=True, reason=(
    "system_prompt.py:20 calls os.makedirs(os.path.dirname(out_path)) with a bare "
    "filename, i.e. os.makedirs(''), which raises FileNotFoundError; open() accepts "
    "the same name"))
def test_bare_relative_out_path_is_written_in_the_working_directory(tmp_path, monkeypatch):
    base = tmp_path / 'base.txt'
    base.write_text('Rule one\n', encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    ret = system_prompt.merged_system_prompt(str(base), 'POINTER', 'bare.txt')
    assert ret == 'bare.txt'
    assert _text(tmp_path / 'bare.txt') == 'Rule one\n\nPOINTER'


def _run_generate(monkeypatch, tmp_path, claude_md=None, existing=None):
    proj = tmp_path / 'proj'
    proj.mkdir()
    if claude_md is not None:
        (proj / 'CLAUDE.md').write_text(claude_md, encoding='utf-8')
    folder = tmp_path / 'folder'
    folder.mkdir()
    sp = folder / 'system-prompt.txt'
    if existing is not None:
        sp.write_text(existing, encoding='utf-8')

    captured = {}

    def fake_claude_stdin(prompt, cwd, timeout=None, crumbs=None, label=None):
        captured['prompt'] = prompt
        return ''

    monkeypatch.setattr(system_prompt, 'get_claude_exe', lambda: 'claude.exe')
    monkeypatch.setattr(system_prompt, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(system_prompt, '_cls', lambda: None)
    monkeypatch.setattr(system_prompt, 'pause', lambda *a, **k: None)
    monkeypatch.setattr(system_prompt, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(memory, '_claude_stdin', fake_claude_stdin)
    monkeypatch.setattr(memory, 'last_call_cancelled', False, raising=False)
    monkeypatch.setattr(memory, 'why_failed', lambda msg: msg)

    system_prompt.ai_generate_system_prompt(str(sp), 'alpha', str(proj), str(folder))
    return captured.get('prompt', '')


def test_generate_cuts_claude_md_at_3000_characters(monkeypatch, tmp_path):
    prompt = _run_generate(monkeypatch, tmp_path, claude_md='a' * 3000 + 'TAILMARK')
    assert 'a' * 3000 in prompt
    assert 'TAILMARK' not in prompt


def test_generate_whitespace_only_existing_prompt_adds_no_existing_block(monkeypatch, tmp_path):
    prompt = _run_generate(monkeypatch, tmp_path, existing='   \n\t\n')
    assert 'EXISTING SYSTEM PROMPT' not in prompt
