"""Triage r55 rows T2313-F3..F8, T2313-F11 and T9097-F2..F5, each with a red test first.

Seams: the quarantine log is a tmp_path file, the denial log a tmp_path folder, the
UI screens are driven through the scripted-event helper of test_gaps11_ui_a, and the
transcript pager is replaced by a recorder. Nothing here runs the Claude CLI.
"""

import json
import logging
import os
import sys
import threading
from contextlib import contextmanager

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.node import isolation
from claude_sessions import automode as a
from claude_sessions import proc, render, store, system_prompt, term, transcript
from claude_sessions import ui


# ── T2313-F4, F5, F6, F7, F8: the quarantine ledger cursor ──

def _released(execution_id):
    return json.dumps({'op': 'released', 'execution_id': execution_id, 'at': 1.0},
                      sort_keys=True) + '\n'


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    log = tmp_path / 'quarantine.jsonl'
    monkeypatch.setattr(isolation, 'quarantine_log', lambda: str(log))
    monkeypatch.setattr(isolation, 'isolation_dir', lambda: str(tmp_path))
    obj = object.__new__(isolation.Isolation)
    obj.faults, obj._released, obj._confined = {}, set(), set()
    obj._reconciled, obj.invalid, obj.notes = {}, {}, []
    obj._note = obj.notes.append
    obj._report_invalid = lambda key, problem: obj.invalid.setdefault(key, problem)
    obj._boundary = object()
    obj._ledger_pos, obj._ledger_lines, obj._ledger_seen = 0, 0, {}
    obj._ledger_file, obj._ledger_lock = None, threading.RLock()
    return obj, log


EXE_A = 'exe_' + '0' * 26
EXE_B = 'exe_' + '1' * 26
EXE_C = 'exe_' + '2' * 26


def test_the_ledger_returns_a_copy_not_the_live_cursor_dict(ledger):
    obj, log = ledger
    log.write_text(_released(EXE_A), encoding='utf-8')
    got = obj._ledger()
    obj._ledger_seen.pop(EXE_A)
    assert EXE_A in got


def test_two_readers_do_not_double_count_lines(ledger, monkeypatch):
    obj, log = ledger
    log.write_text(_released(EXE_A), encoding='utf-8')
    gate, entered = threading.Event(), threading.Event()
    real_loads = isolation.json.loads
    first_reader = []

    def gated(text, **kwargs):
        if not first_reader:
            first_reader.append(threading.current_thread())
            entered.set()
            gate.wait(5)
        return real_loads(text, **kwargs)
    monkeypatch.setattr(isolation.json, 'loads', gated)

    t1 = threading.Thread(target=obj._ledger)
    t1.start()
    assert entered.wait(5)
    t2 = threading.Thread(target=obj._ledger)
    t2.start()
    t2.join(0.2)
    gate.set()
    t1.join(5)
    t2.join(5)
    assert not t1.is_alive() and not t2.is_alive()
    assert obj._ledger_lines == 1
    assert list(obj._ledger_seen) == [EXE_A]


def test_a_torn_tail_is_not_fused_with_the_next_record(ledger):
    obj, log = ledger
    log.write_text('{"op": "quarantine", "execution_id": "' + EXE_A, encoding='utf-8')
    obj.release(EXE_B)
    got = obj._ledger()
    assert 'quarantine.jsonl:1' in obj.invalid
    assert EXE_B in got


def test_a_replaced_ledger_is_read_from_its_start(ledger, tmp_path):
    obj, log = ledger
    log.write_text(_released(EXE_A), encoding='utf-8')
    assert set(obj._ledger()) == {EXE_A}
    new = tmp_path / 'replacement.jsonl'
    new.write_text(_released(EXE_B) + _released(EXE_C), encoding='utf-8')
    os.replace(new, log)
    assert set(obj._ledger()) == {EXE_B, EXE_C}


def test_an_untrusted_line_leaves_a_released_entry_in_place(ledger):
    obj, log = ledger
    obj._released.add(EXE_A)
    log.write_text(json.dumps({'op': 'bogus', 'execution_id': EXE_A, 'at': 1.0}) + '\n',
                   encoding='utf-8')
    obj._ledger()
    assert EXE_A in obj._released
    assert 'quarantine.jsonl:1' in obj.invalid


# ── T9097-F3: term reads guarded against a closed or failing tty ──

class _Stdin:
    def fileno(self):
        return 0


def test_getch_timeout_turns_a_failing_read_into_no_key(monkeypatch):
    monkeypatch.setattr('select.select', lambda r, w, x, t: (r, [], []))
    monkeypatch.setattr(term.os, 'read', _raise_oserror)
    monkeypatch.setattr(term.sys, 'stdin', _Stdin())
    assert term._getch_timeout(0.1) == b''


def test_getch_turns_a_failing_read_into_end_of_input(monkeypatch):
    monkeypatch.setattr(term, 'msvcrt', None)
    monkeypatch.setattr(term, '_pushed', [])
    monkeypatch.setattr(term, '_eof', False)
    monkeypatch.setattr(term.os, 'read', _raise_oserror)
    monkeypatch.setattr(term.sys, 'stdin', _Stdin())
    assert term.getch() == b''
    assert term._eof is True


def _raise_oserror(*_args):
    raise OSError('tty gone')


# ── T9097-F4: the transcript time column shows the epoch itself ──

def test_a_message_at_the_epoch_shows_its_time(monkeypatch, tmp_path):
    jsonl = tmp_path / 'session.jsonl'
    jsonl.write_text('', encoding='utf-8')
    shown = []
    monkeypatch.setattr(transcript.store, 'transcript_path', lambda *_: str(jsonl))
    monkeypatch.setattr(transcript, '_read_error', lambda _p: None)
    monkeypatch.setattr(transcript, 'iter_transcript',
                        lambda _p: [{'role': 'user', 'text': 'hi',
                                     'ts': '1970-01-01T00:00:00Z'}])
    monkeypatch.setattr(transcript, 'load_name', lambda *_: '')
    monkeypatch.setattr('claude_sessions.stats.get_session_stats_cached', lambda _p: {})
    monkeypatch.setattr(ui, 'pager', lambda title, lines, **kw: shown.append(lines))
    transcript.view_transcript('proj', 'sid', 'name', str(tmp_path))
    header = render.strip_ansi(shown[0][0])
    assert 'You' in header
    assert any(c.isdigit() for c in header.split('You', 1)[1])


# ── T9097-F5: the system prompt file is read once, through a closed handle ──

def test_the_system_prompt_file_is_opened_once(monkeypatch, tmp_path):
    sp = tmp_path / 'system-prompt.txt'
    sp.write_bytes('﻿Rules é'.encode('utf-8'))
    opened = []
    real_open = open

    def counting(path, *args, **kwargs):
        if os.fspath(path) == str(sp):
            opened.append(path)
        return real_open(path, *args, **kwargs)
    monkeypatch.setattr('builtins.open', counting)
    out = system_prompt.merged_system_prompt(str(sp), 'POINTER', str(tmp_path / 'out.txt'))
    assert len(opened) == 1
    assert real_open(out, encoding='utf-8').read() == 'Rules é\n\nPOINTER'


def test_a_utf16_system_prompt_keeps_its_text(tmp_path):
    sp = tmp_path / 'system-prompt.txt'
    sp.write_bytes('Régles'.encode('utf-16'))
    out = system_prompt.merged_system_prompt(str(sp), 'P', str(tmp_path / 'out.txt'))
    assert open(out, encoding='utf-8').read() == 'Régles\n\nP'


# ── T9097-F2: POSIX folder browser suggests the root and shows a native separator ──

@contextmanager
def _as_posix():
    # pathlib reads os.name at call time, so a monkeypatch would break pytest's own
    # failure report; the patch lives only inside the block
    real_name, real_sep = os.name, os.sep
    os.name, os.sep = 'posix', '/'
    try:
        yield
    finally:
        os.name, os.sep = real_name, real_sep


def test_empty_input_on_posix_suggests_the_root():
    with _as_posix():
        got = ui.path_completions('')
    assert got == ('', '', ['/'])


def test_posix_folder_suggestions_are_shown_with_the_native_separator(monkeypatch, tmp_path):
    from test_gaps11_ui_a import _drive, _type
    (tmp_path / 'child').mkdir()
    typed = str(tmp_path) + '/'
    with _as_posix():
        result, frames, _ = _drive(monkeypatch, _type(typed) + [('esc',)],
                                   ui.path_input, 'Folder?', '')
    assert result is None
    shown = [line for line in frames[-1] if 'child' in line]
    assert shown and shown[0].rstrip().endswith('child/')


# ── T2313-F3: the reset call gets its own budget ──

def test_reset_gets_the_same_budget_as_a_read(monkeypatch):
    seen = []
    monkeypatch.setattr(a, '_claude', lambda: 'claude.exe')
    monkeypatch.setattr(proc, 'run', lambda *args, **kw: seen.append(kw.get('timeout')))
    a.reset()
    assert seen and seen[0] == a._RESET_TIMEOUT == a._TIMEOUT == 5
    a.config_json()
    assert seen[1] == a._TIMEOUT == 5


# ── T2313-F11: the denial log never appends without the lock, and rotation says why it failed ──

def test_a_denial_is_not_appended_while_another_writer_holds_the_lock(monkeypatch, tmp_path):
    monkeypatch.setattr(store, 'workdir', lambda _p: str(tmp_path))
    with proc.file_lock(str(tmp_path / 'denied.jsonl.lock'), wait=1.0):
        assert a.record(str(tmp_path), 'Bash', 'MARKER', 'r') is False
    assert not (tmp_path / 'denied.jsonl').exists()


def test_a_refused_rotation_is_logged_once_and_does_not_raise(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(a, '_MAX_BYTES', 1024)
    monkeypatch.setattr(a, '_KEEP_BYTES', 512)
    log = tmp_path / 'denied.jsonl'
    log.write_text(''.join(json.dumps({'n': i, 'pad': 'x' * 60}) + '\n' for i in range(30)),
                   encoding='utf-8')

    def refuse(src, dst):
        raise PermissionError('in use')
    monkeypatch.setattr(os, 'replace', refuse)
    with caplog.at_level(logging.WARNING, logger='archeus'):
        a._rotate(str(log))
    assert len([r for r in caplog.records if 'denied' in r.getMessage()]) == 1
