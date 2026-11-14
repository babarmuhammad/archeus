"""T-1788 (self-carded Haiku probes): claude_sessions/checkpoints.py and term.py,
branches not pinned by test_gaps6_claude_sessions_checkpoints.py,
test_ostyles_checkpoints.py, test_gaps13_term_a.py or test_platform.py.

checkpoints.py (worktree pv20-fxn6):
  test_listing_fault_after_the_directory_check_reads_as_no_store   :52-55, :106-110
  test_blank_and_null_file_paths_are_not_edits                      :89-91
  test_read_version_default_limit_is_400000_characters              :134-141

term.py (worktree pv20-fxn6):
  test_kbhit_on_posix_asks_select_without_waiting_and_survives_faults  :37-43
  test_kbhit_on_windows_defers_to_msvcrt                               :38-39
  test_windows_decoder_maps_prefixes_and_drops_unknown_extended_keys  :71-86
  test_enable_vt_on_windows_sets_the_vt_flag_and_reports_failure      :152-167
  test_restore_after_two_enable_calls_returns_the_original_mode       :152-188 (defect)
  test_restore_swallows_a_failed_restore                              :181-188
  test_clear_writes_the_erase_sequence_or_calls_cls                   :191-197

Every home, config dir and terminal call is faked; nothing reads the real user
home, spawns a process or touches a real tty.
"""

import atexit
import os
import sys
from types import SimpleNamespace

import pytest

from claude_sessions import checkpoints as c
from claude_sessions import term, transcripts


def test_listing_fault_after_the_directory_check_reads_as_no_store(monkeypatch, tmp_path):
    sdir = tmp_path / 'file-history' / 's'
    sdir.mkdir(parents=True)

    def vanished(path):
        raise OSError('directory removed after isdir')

    monkeypatch.setattr(c, 'os', SimpleNamespace(path=os.path, listdir=vanished))
    monkeypatch.setattr(c, '_edited_paths', lambda p: pytest.fail('no store, no parse'))
    assert c.history('s', 'unused.jsonl', str(tmp_path)) == {
        'recognised': True, 'files': [], 'orphans': 0, 'store': False}


def test_blank_and_null_file_paths_are_not_edits(monkeypatch):
    content = [
        {'type': 'tool_use', 'name': 'Write', 'input': {'file_path': ''}},
        {'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': None}},
        {'type': 'tool_use', 'name': 'Edit', 'input': None},
        {'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': '/kept.py'}},
    ]
    monkeypatch.setattr(transcripts, 'iter_json',
                        lambda *a, **kw: iter([{'message': {'content': content}}]))
    assert c._edited_paths('unused.jsonl') == ['/kept.py']


def test_read_version_default_limit_is_400000_characters(tmp_path):
    sdir = tmp_path / 'file-history' / 's'
    sdir.mkdir(parents=True)
    (sdir / f'{c._key("file")}@v1').write_text('a' * 400010, encoding='utf-8')
    assert len(c.read_version('s', 'file', 1, str(tmp_path))) == 400000


# ── term.py ──────────────────────────────────────────────────


def test_kbhit_on_posix_asks_select_without_waiting_and_survives_faults(monkeypatch):
    calls = []

    def ready(rlist, wlist, xlist, timeout):
        calls.append(timeout)
        return (rlist, [], [])

    monkeypatch.setattr(term, 'msvcrt', None)
    monkeypatch.setattr(term, 'select', SimpleNamespace(select=ready), raising=False)
    assert term.kbhit() is True
    assert calls == [0]

    def broken(*a):
        raise OSError('stdin closed')

    monkeypatch.setattr(term, 'select', SimpleNamespace(select=broken), raising=False)
    assert term.kbhit() is False


def test_kbhit_on_windows_defers_to_msvcrt(monkeypatch):
    monkeypatch.setattr(term, 'msvcrt', SimpleNamespace(kbhit=lambda: 'from msvcrt'))
    assert term.kbhit() == 'from msvcrt'


def test_windows_decoder_maps_prefixes_and_drops_unknown_extended_keys(monkeypatch):
    feed = [b'\xe0', b'S', b'\x00', b'\x99', b'\xe0', b'\x99', b'\r', b'\x1b', b'\x08',
            b'\t', b'a']
    monkeypatch.setattr(term, 'BACKEND', 'windows')
    monkeypatch.setattr(term, 'getch', lambda: feed.pop(0))
    assert term.key_event() == ('del',)
    assert term.key_event() is None
    assert term.key_event() is None
    assert term.key_event() == ('enter',)
    assert term.key_event() == ('esc',)
    assert term.key_event() == ('back',)
    assert term.key_event() == ('tab',)
    assert term.key_event() == ('char', 'a')
    assert feed == []


@pytest.mark.parametrize('console_ok, set_ok, expected', [
    (1, 1, True),
    (0, 1, False),
    (1, 0, False),
])
def test_enable_vt_on_windows_sets_the_vt_flag_and_reports_failure(
        monkeypatch, console_ok, set_ok, expected):
    set_calls = []

    def get_mode(handle, ref):
        assert handle == 'h'
        ref.value = 0x3
        return console_ok

    def set_mode(handle, value):
        set_calls.append((handle, value))
        return set_ok

    kernel32 = SimpleNamespace(GetStdHandle=lambda n: 'h' if n == -11 else None,
                               GetConsoleMode=get_mode, SetConsoleMode=set_mode)
    fake_ctypes = SimpleNamespace(windll=SimpleNamespace(kernel32=kernel32),
                                  c_ulong=lambda: SimpleNamespace(value=0),
                                  byref=lambda x: x)
    monkeypatch.setitem(sys.modules, 'ctypes', fake_ctypes)
    monkeypatch.setattr(term, 'WINDOWS', True)
    assert term.enable_vt() is expected
    assert set_calls == ([('h', 0x7)] if console_ok else [])


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/term.py:172 a second enable_vt() '
                          'saves the cbreak mode over the original, so restore() '
                          'leaves the tty in cbreak; reached via ui.py:23 then app.py:581')
def test_restore_after_two_enable_calls_returns_the_original_mode(monkeypatch):
    state = {'mode': 'cooked'}
    restored = []

    def setcbreak(fd):
        state['mode'] = 'cbreak'

    def tcsetattr(fd, when, attrs):
        restored.append(attrs)
        state['mode'] = attrs

    fake_termios = SimpleNamespace(TCSADRAIN=1, tcgetattr=lambda fd: state['mode'],
                                   tcsetattr=tcsetattr, error=OSError)
    monkeypatch.setattr(term, 'WINDOWS', False)
    monkeypatch.setattr(term, 'termios', fake_termios, raising=False)
    monkeypatch.setattr(term, 'tty', SimpleNamespace(setcbreak=setcbreak), raising=False)
    monkeypatch.setattr(term, 'sys', SimpleNamespace(stdin=SimpleNamespace(fileno=lambda: 0)))
    monkeypatch.setattr(term, '_saved_tty', None)
    monkeypatch.setattr(atexit, 'register', lambda fn: None)

    term.enable_vt()
    term.enable_vt()
    term.restore()
    assert restored == ['cooked']


def test_restore_swallows_a_failed_restore(monkeypatch):
    def refuse(fd, when, attrs):
        raise OSError('tty gone')

    fake_termios = SimpleNamespace(TCSADRAIN=1, tcsetattr=refuse)
    monkeypatch.setattr(term, 'WINDOWS', False)
    monkeypatch.setattr(term, 'termios', fake_termios, raising=False)
    monkeypatch.setattr(term, 'sys', SimpleNamespace(stdin=SimpleNamespace(fileno=lambda: 0)))
    monkeypatch.setattr(term, '_saved_tty', ['saved'])
    term.restore()
    assert term._saved_tty is None


def test_clear_writes_the_erase_sequence_or_calls_cls(monkeypatch, capsys):
    monkeypatch.setattr(term, 'os', SimpleNamespace(name='posix'))
    term.clear()
    assert capsys.readouterr().out == '\x1b[2J\x1b[H'

    ran = []
    monkeypatch.setattr(term, 'os', SimpleNamespace(name='nt', system=ran.append))
    term.clear()
    assert ran == ['cls']
    assert capsys.readouterr().out == ''
