"""T-1774 — gap tests for `claude_sessions/system_prompt.py` at worktree branch pv20-fxm1.

Probes (branches not pinned by test_gaps3, test_gaps7, test_gaps21 system_prompt tests):
 1. :17-19   a base holding only a UTF-8 BOM and whitespace merges to the pointer alone
 2. :17-19   a zero-byte base file merges to the pointer alone
 3. :20-23   base and output paths with spaces and non-ASCII directory names work
 4. :52-56   an existing system prompt that is a directory is read as empty, no raise
 5. :37-42   an empty CLAUDE.md adds no CLAUDE.MD CONTENT block (:63-64)
 6. :40      a CLAUDE.md with a non-UTF-8 byte is read with the byte dropped, no raise
 7. :49,:67  a None answer from the extra-instructions prompt adds no ADDITIONAL block
 8. :54      strict xfail: a BOM at the start of the existing prompt reaches the model
             (system_prompt.py:54 reads utf-8, while :18 reads the same kind of file
             as utf-8-sig, so the BOM code point survives into the EXISTING block)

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


def test_bom_only_base_writes_the_pointer_alone(tmp_path):
    base = tmp_path / 'base.txt'
    base.write_bytes(BOM + b' \n\t\n')
    out = tmp_path / 'merged.txt'
    system_prompt.merged_system_prompt(str(base), 'POINTER', str(out))
    assert out.read_bytes() == b'POINTER'


def test_zero_byte_base_writes_the_pointer_alone(tmp_path):
    base = tmp_path / 'base.txt'
    base.write_bytes(b'')
    out = tmp_path / 'merged.txt'
    system_prompt.merged_system_prompt(str(base), 'POINTER', str(out))
    assert _text(out) == 'POINTER'


def test_spaced_and_non_ascii_paths_are_created_and_written(tmp_path):
    base = tmp_path / 'my projects' / 'base file.txt'
    base.parent.mkdir(parents=True)
    base.write_text('Regola uno\n', encoding='utf-8')
    out = tmp_path / 'Ünïcode dir' / 'sub dir' / 'out file.txt'
    ret = system_prompt.merged_system_prompt(str(base), 'POINTER', str(out))
    assert ret == str(out)
    assert _text(out) == 'Regola uno\n\nPOINTER'


def _run_generate(monkeypatch, tmp_path, claude_md=None, extra=''):
    proj = tmp_path / 'proj'
    proj.mkdir()
    if claude_md is not None:
        (proj / 'CLAUDE.md').write_bytes(claude_md)
    folder = tmp_path / 'folder'
    folder.mkdir()
    sp = folder / 'system-prompt.txt'

    captured = {}

    def fake_claude_stdin(prompt, cwd, timeout=None, crumbs=None, label=None):
        captured['prompt'] = prompt
        return ''

    monkeypatch.setattr(system_prompt, 'get_claude_exe', lambda: 'claude.exe')
    monkeypatch.setattr(system_prompt, 'text_input', lambda *a, **k: extra)
    monkeypatch.setattr(system_prompt, '_cls', lambda: None)
    monkeypatch.setattr(system_prompt, 'pause', lambda *a, **k: None)
    monkeypatch.setattr(system_prompt, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(memory, '_claude_stdin', fake_claude_stdin)
    monkeypatch.setattr(memory, 'last_call_cancelled', False, raising=False)
    monkeypatch.setattr(memory, 'why_failed', lambda msg: msg)

    return sp, folder, proj, captured


def _generate(monkeypatch, tmp_path, claude_md=None, extra='', existing=None):
    sp, folder, proj, captured = _run_generate(monkeypatch, tmp_path, claude_md, extra)
    if existing is not None:
        existing(sp)
    system_prompt.ai_generate_system_prompt(str(sp), 'alpha', str(proj), str(folder))
    return captured.get('prompt', '')


def test_generate_existing_prompt_that_is_a_directory_adds_no_existing_block(monkeypatch, tmp_path):
    def as_directory(sp):
        sp.mkdir()

    prompt = _generate(monkeypatch, tmp_path, existing=as_directory)
    assert 'Compose the text of a system prompt' in prompt
    assert 'EXISTING SYSTEM PROMPT' not in prompt


def test_generate_empty_claude_md_adds_no_context_block(monkeypatch, tmp_path):
    prompt = _generate(monkeypatch, tmp_path, claude_md=b'')
    assert 'CLAUDE.MD CONTENT' not in prompt


def test_generate_non_utf8_claude_md_is_read_without_raising(monkeypatch, tmp_path):
    prompt = _generate(monkeypatch, tmp_path, claude_md=b'Caf\xe9 notes\n')
    assert 'CLAUDE.MD CONTENT' in prompt
    assert 'Caf notes' in prompt


def test_generate_none_extra_instructions_adds_no_block(monkeypatch, tmp_path):
    prompt = _generate(monkeypatch, tmp_path, extra=None)
    assert 'ADDITIONAL INSTRUCTIONS' not in prompt
    assert 'Compose the text of a system prompt' in prompt


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason='defect: claude_sessions/system_prompt.py:54 reads the existing prompt as utf-8 '
           'while :18 reads the same file kind as utf-8-sig; the BOM code point reaches the model',
)
def test_generate_existing_bom_is_not_sent_to_the_model(monkeypatch, tmp_path):
    def with_bom(sp):
        sp.write_bytes(BOM + b'KEEP ME')

    prompt = _generate(monkeypatch, tmp_path, existing=with_bom)
    assert 'EXISTING SYSTEM PROMPT' in prompt and 'KEEP ME' in prompt
    assert '﻿' not in prompt
