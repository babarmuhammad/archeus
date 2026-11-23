"""T-1677: claude_sessions/context_inject.py gap probes.

Four probes for branches no test pinned: the header title fallback to the session
id, an empty transcript and a second write replacing the first, the no-sessions
refusal before any menu, and the Claude branch refusing when claude.exe is
missing (no launch, no spawn).

Already pinned elsewhere and not repeated: tests/test_context_inject.py and
tests/test_gaps6_claude_sessions_context_inject_a.py / _b.py (target and source
cancel, account order, alternate-harness argv and spawn failures, verbatim
message rendering, unreadable base prompt, manual name beats AI title, the
context writer reading only the selected transcript).
"""

import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from harness import Sandbox
from claude_sessions import (config as config_mod, context_inject as ci,
                             harnesses, sessions as sessions_mod, stats,
                             store, transcript, ui)
from claude_sessions.paths import encode_component

SID = 'abcdef1234567890'


@pytest.fixture
def ctx(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    cfg = tmp_path / 'claude-cfg'
    proj = tmp_path / 'proj'
    proj.mkdir()
    enc = encode_component(str(proj))
    folder = cfg / 'projects' / enc
    folder.mkdir(parents=True)
    ctx_file = tmp_path / 'ctx' / 'injected-context.md'
    monkeypatch.setattr(ci, 'CTX_FILE', str(ctx_file))
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(store, 'transcript_path', lambda f, s: str(tmp_path / 'x.jsonl'))
    monkeypatch.setattr(sessions_mod, 'get_session_title', lambda p: None)
    monkeypatch.setattr(sessions_mod, 'load_name', lambda f, s: None)
    monkeypatch.setattr(harnesses, 'instances',
                        lambda: [('default', str(cfg), 'claude')])
    monkeypatch.setattr(harnesses, 'of', lambda d=None: {'id': harnesses.DEFAULT})
    monkeypatch.setattr(sessions_mod, 'account_folders_for',
                        lambda e: [('default', str(folder))])
    monkeypatch.setattr(sessions_mod, 'scan_sessions',
                        lambda f: [(100, SID, 'preview', 1)])
    return SimpleNamespace(cfg=cfg, proj=proj, folder=folder, ctx_file=ctx_file,
                           root=tmp_path, monkeypatch=monkeypatch)


def _msgs(monkeypatch, msgs):
    monkeypatch.setattr(transcript, 'iter_transcript', lambda p, **k: list(msgs))


def test_header_falls_back_to_the_session_id_when_nothing_names_it(ctx):
    _msgs(ctx.monkeypatch, [{'role': 'user', 'text': 'hi'}])
    path, title = ci._write_context_file(str(ctx.proj), str(ctx.folder), SID, 'default')
    assert title == SID[:8]
    text = open(path, encoding='utf-8').read()
    assert text.splitlines()[0] == '# Prior session context — ' + SID[:8]
    assert '(account: default)' in text


def test_a_second_write_replaces_the_first_and_an_empty_transcript_is_a_header(ctx):
    _msgs(ctx.monkeypatch, [{'role': 'user', 'text': 'FIRST-RUN'}])
    ci._write_context_file(str(ctx.proj), str(ctx.folder), SID, 'default')
    _msgs(ctx.monkeypatch, [])
    path, _title = ci._write_context_file(str(ctx.proj), str(ctx.folder), SID, 'default')
    text = open(path, encoding='utf-8').read()
    assert 'FIRST-RUN' not in text
    assert text == '# Prior session context — %s\n(account: default)\n\n' % SID[:8]


def test_no_sessions_under_any_account_says_so_and_never_opens_a_menu(ctx, monkeypatch):
    monkeypatch.setattr(sessions_mod, 'account_folders_for', lambda e: [])
    flashed = []
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: flashed.append((msg, k)))

    def no_menu(*a, **k):
        raise AssertionError('no menu may open when there is nothing to pick')
    monkeypatch.setattr(ui, 'menu', no_menu)
    monkeypatch.setattr(ci.subprocess, 'call', lambda *a, **k: pytest.fail('launched'))

    assert ci.run(str(ctx.proj), str(ctx.folder), 'proj') is False
    assert flashed and 'No sessions found' in flashed[0][0]
    assert flashed[0][1].get('ok') is False
    assert not list(ctx.ctx_file.parent.glob('injected-context-*.md'))


def test_claude_target_without_an_executable_launches_nothing(ctx, monkeypatch):
    _msgs(monkeypatch, [{'role': 'user', 'text': 'hi'}])
    monkeypatch.setattr(ui, 'menu', lambda items, title, *a, **k: 0)
    flashed = []
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: flashed.append(msg))
    monkeypatch.setattr(ui, '_cls', lambda: None)
    monkeypatch.setattr(config_mod, 'get_claude_exe', lambda: None)
    monkeypatch.setattr(ci.subprocess, 'call', lambda *a, **k: pytest.fail('spawned'))

    assert ci.run(str(ctx.proj), str(ctx.folder), 'proj') is False
    assert flashed == ['claude.exe not found']
