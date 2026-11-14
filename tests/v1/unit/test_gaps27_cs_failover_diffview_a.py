"""T-1872 (P20): probes for claude_sessions/failover.py and claude_sessions/diffview.py.

Passing probes pin edge behaviour the source already gets right. Each strict xfail
names the source line that disagrees with a premise, and the fixture is checked
separately so a fixture mistake cannot hide as an xfail.

failover.py: candidates and failover_models_of on empty, duplicate, falsy, non-str
and odd profiles (failover.py:119-129, config.py:1423-1427); a two-model cycle is
bounded (failover.py:398-466); a leading '-' model name only travels in the JSON body
(no argv, no spawn); omniroute.load_dead/load_alive ignore NaN, string and bool
timestamps; omniroute.save_dead against a BOM or unreadable cache (omniroute.py:379-401).

diffview.py: empty diffs, CRLF, the no-newline marker line, control characters and
tabs on the screen (colorize, diffview.py:63-75), wide and huge lines through
render.fit, invalid UTF-8 snapshots (diffview.py:162-169), bad timestamps in
read_version and restore (diffview.py:247-290), and versions() with one bad index
timestamp (diffview.py:240).

No subprocess, socket or real home: every path lives under tmp_path or is monkeypatched.
"""

import builtins
import json
import os
import subprocess
import time
import types

import pytest

from claude_sessions import config, diffview, failover, jsonstore, omniroute, render, ui


class _Resp:
    def __init__(self, status, body=b''):
        self.status = status
        self._body = body

    def read(self, n=-1):
        body, self._body = self._body, b''
        return body


class _Conn:
    def close(self):
        pass


def _handler(prof, script):
    h = object.__new__(failover._Handler)
    h.command = 'POST'
    h.path = '/v1/messages'
    sent, replies = [], []

    def _open(p, body, timeout=None):
        sent.append(json.loads(body)['model'])
        item = script[len(sent) - 1]
        if isinstance(item, BaseException):
            raise item
        return _Conn(), item

    h._profile = lambda: prof
    h._open = _open
    h._note = lambda *a: None
    h._learn = lambda *a: None
    h._relay = lambda resp, conn, extra: replies.append(('relay', resp.status, extra))
    h._json = lambda code, payload: replies.append(('json', code, payload))
    h._passthrough = lambda body: replies.append(('pass', body))
    return h, sent, replies


# ── failover: candidates and settings ────────────────────────────

def test_candidates_empty_and_missing_inputs_give_nothing():
    assert failover.candidates(None, {}) == []
    assert failover.candidates('', {'failover_models': []}) == []
    assert failover.candidates('  ', {'failover_models': ['', '   ']}) == []


def test_candidates_dedupes_after_strip_and_keeps_primary_first():
    prof = {'failover_models': ['B', ' A ', 'B', 'C']}
    assert failover.candidates('A', prof) == ['A', 'B', 'C']


def test_candidates_drops_falsy_and_keeps_numbers_as_text():
    prof = {'failover_models': [None, 0, False, '', 7, 'Z']}
    assert failover.candidates(None, prof) == ['7', 'Z']


@pytest.mark.parametrize('prof, want', [
    (None, []),
    ({}, []),
    ({'failover_models': None}, []),
    ({'failover_models': 'X'}, ['X']),
    ({'failover_models': ' X '}, ['X']),
    ({'failover_models': ['', '  ']}, []),
])
def test_failover_models_of_odd_profiles(prof, want):
    assert config.failover_models_of(prof) == want


@pytest.mark.xfail(strict=True, reason=(
    "config.py:1427 a hand-edited non-list failover_models (5, true, 1.5) is iterated "
    "as-is and raises TypeError; config.py:1426 only special-cases str"))
@pytest.mark.parametrize('value', [5, True, 1.5])
def test_failover_models_of_non_iterable_value_does_not_raise(value):
    assert config.failover_models_of({'failover_models': value}) == []


# ── failover: the retry loop ─────────────────────────────────────

def test_two_model_cycle_is_bounded_and_exhausts():
    prof = {'failover_models': ['B']}
    h, sent, replies = _handler(prof, [
        _Resp(500, b'{"error":{"message":"x"}}'),
        OSError('connection refused'),
    ])
    h._failover(json.dumps({'model': 'A', 'messages': []}).encode())
    assert sent == ['A', 'B']
    kind, code, payload = replies[-1]
    assert kind == 'json' and code == 502
    assert payload['error']['type'] == 'failover_exhausted'
    assert [a['model'] for a in payload['error']['attempts']] == ['A', 'B']


@pytest.mark.parametrize('body', [b'not json', b'[1]', b'{"messages": []}'])
def test_bodies_without_a_routable_model_pass_through_untouched(body):
    h, sent, replies = _handler({'failover_models': ['B']}, [])
    h._failover(body)
    assert replies == [('pass', body)] and sent == []


def test_single_candidate_passes_through_without_opening_upstream():
    body = json.dumps({'model': 'A'}).encode()
    h, sent, replies = _handler({'failover_models': ['A', ' ']}, [])
    h._failover(body)
    assert replies == [('pass', body)] and sent == []


def test_option_shaped_model_names_travel_in_the_body_never_argv(monkeypatch):
    def no_spawn(*a, **k):
        raise AssertionError('failover must not start a process')
    monkeypatch.setattr(subprocess, 'Popen', no_spawn)
    monkeypatch.setattr(subprocess, 'run', no_spawn)
    h, sent, replies = _handler({'failover_models': ['--dangerously-x']}, [_Resp(200)])
    h._failover(json.dumps({'model': '-m'}).encode())
    assert sent == ['-m']
    assert replies[-1][0] == 'relay' and replies[-1][2]['X-Archeus-Model'] == '-m'


# ── omniroute cache read by failover ─────────────────────────────

@pytest.fixture
def dead_cache(monkeypatch, tmp_path):
    path = tmp_path / 'omniroute-dead.json'
    monkeypatch.setattr(omniroute, 'dead_path', lambda: str(path))
    return path


def test_load_dead_and_alive_ignore_nan_string_and_bool_timestamps(dead_cache):
    now = time.time()
    dead_cache.write_text(json.dumps({
        'nan': {'status': 'gone', 'ts': float('nan')},
        'text': {'status': 'gone', 'ts': 'soon'},
        'flag': {'status': 'gone', 'ts': True},
        'ok': {'status': 'gone', 'ts': now},
        'live': {'status': 'works', 'ts': now},
        'live-nan': {'status': 'works', 'ts': float('nan')},
        'live-text': {'status': 'works', 'ts': '1'},
    }), encoding='utf-8')
    assert omniroute.load_dead() == {'ok': 'gone'}
    assert omniroute.load_alive() == ['live']


_BOM = b'\xef\xbb\xbf'


def _bom_cache(path, now):
    path.write_bytes(_BOM + json.dumps({'gone-model': {'status': 'gone', 'ts': now}}).encode('utf-8'))


def test_bom_cache_is_valid_to_the_shared_reader(dead_cache):
    _bom_cache(dead_cache, time.time())
    assert 'gone-model' in jsonstore.load(str(dead_cache), expect=dict)


@pytest.mark.xfail(strict=True, reason=(
    "omniroute.py:387 save_dead reads with plain utf-8 json.load, so a BOM cache that "
    "jsonstore.load accepts (utf-8-sig) fails there, and omniroute.py:389 then rewrites "
    "the file with only the new verdicts, dropping the saved gone model"))
def test_save_dead_keeps_the_verdicts_of_a_bom_cache(dead_cache):
    _bom_cache(dead_cache, time.time())
    omniroute.save_dead([{'id': 'new', 'ok': True}])
    kept = json.loads(dead_cache.read_bytes().decode('utf-8-sig'))
    assert 'gone-model' in kept and 'new' in kept


def _deny_reads(monkeypatch, path):
    real_open = builtins.open
    target = str(path)

    def guarded(file, mode='r', *a, **k):
        if str(file) == target and 'r' in mode and '+' not in mode:
            raise PermissionError(13, 'read denied by fake', target)
        return real_open(file, mode, *a, **k)
    monkeypatch.setattr(builtins, 'open', guarded)


def test_unreadable_cache_is_marked_by_the_shared_reader(dead_cache, monkeypatch):
    dead_cache.write_bytes(b'{}')
    _deny_reads(monkeypatch, dead_cache)
    key = os.path.abspath(str(dead_cache))
    try:
        jsonstore.load(str(dead_cache), expect=dict)
        assert key in jsonstore.unreadable
    finally:
        jsonstore.unreadable.discard(key)


@pytest.mark.xfail(strict=True, reason=(
    "omniroute.py:386-391 save_dead treats an unreadable cache as empty, then writes "
    "over it at omniroute.py:401; jsonstore.load marks such a file unreadable and "
    "config.py:851 save_settings refuses to write it"))
def test_save_dead_does_not_overwrite_an_unreadable_cache(dead_cache, monkeypatch):
    original = json.dumps({'gone-model': {'status': 'gone', 'ts': time.time()}}).encode('utf-8')
    dead_cache.write_bytes(original)
    _deny_reads(monkeypatch, dead_cache)
    omniroute.save_dead([{'id': 'new', 'ok': True}])
    assert dead_cache.read_bytes() == original


# ── diffview: diffs, empty input, line endings, markers ──────────

@pytest.fixture
def screen(monkeypatch):
    s = types.SimpleNamespace(pages=[], frames=[], events=[])
    monkeypatch.setattr(ui, 'pager', lambda crumbs, lines, hint='', header_lines=None, **kw:
                        s.pages.append(list(lines)))
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'wait_event', lambda: s.events.pop(0))
    monkeypatch.setattr(render, 'frame_height', lambda: 0)
    monkeypatch.setattr(render, 'render_frame', lambda frame: s.frames.append(list(frame)))
    return s


def test_empty_inputs_give_no_diff_and_no_stat():
    assert diffview.unified('', '') == []
    assert diffview.unified(None, None) == []
    assert diffview.stat('', '') == (0, 0)
    assert diffview.colorize([]) == []


def test_show_on_empty_pair_says_no_changes(screen):
    diffview.show('', '', 'notes.md')
    assert any('no changes' in ln for ln in screen.pages[-1])


def test_confirm_with_empty_old_shows_full_text_and_approves(screen):
    screen.events.append(('enter',))
    assert diffview.confirm('', 'hello\nworld', 'notes.md') is True
    assert any('hello' in ln for ln in screen.frames[0])


def test_crlf_text_diffs_without_carriage_returns():
    old, new = 'a\r\nb\r\n', 'a\r\nB\r\n'
    assert diffview.stat(old, new) == (1, 1)
    assert not any('\r' in ln for ln in diffview.unified(old, new, 'f'))


def test_content_line_that_looks_like_a_header_inside_a_hunk_is_counted():
    assert diffview.stat('--x\n', 'y\n') == (1, 1)


def test_no_newline_marker_line_is_left_as_plain_context():
    marker = '\\ No newline at end of file'
    lines = diffview.colorize(['-a', marker, '+b'])
    assert lines[1] == marker


# ── diffview: what reaches the screen ────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "diffview.py:63-75 colorize passes line bytes through; the screen path (ui.pager, "
    "render.fit) never calls render.clean (render.py:42), so an escape or C0/bidi "
    "control in a diffed line reaches the terminal"))
@pytest.mark.parametrize('ch', ['\x1b[2J', '\x00', '\x07', '‮'])
def test_control_characters_in_diff_lines_are_neutralised(ch):
    out = diffview.colorize(diffview.unified('a\n', 'a' + ch + '\n'))
    assert not any(ch in ln for ln in out)


@pytest.mark.xfail(strict=True, reason=(
    "diffview.py:75 colorize keeps a tab; render.fit counts it as one column "
    "(render.py:50 _char_width, category Cc) while the terminal advances to the next "
    "tab stop, so the row overruns its frame. render.clean (render.py:42) expands tabs "
    "but diffview never calls it"))
def test_tab_in_diff_line_does_not_reach_the_screen_raw():
    out = diffview.colorize(diffview.unified('x\n', 'x\ty\n'))
    assert not any('\t' in ln for ln in out)


def test_wide_characters_fit_the_column_count_exactly():
    assert render.disp_width(render.fit('日本語テキスト', 7)) == 7
    assert render.disp_width(render.fit('日本語', 4)) == 4


def test_huge_line_is_cut_to_the_frame_width():
    out = diffview.colorize(diffview.unified('', 'x' * 300_000 + '\n'))
    assert render.disp_width(render.fit(out[-1], 80)) == 80


def test_snapshot_with_invalid_utf8_reads_back_without_raising(tmp_path):
    p = tmp_path / 'claude_md.prev'
    p.write_bytes(b'ok\xff\xfe line\n')
    assert diffview._read_text(str(p)) == 'ok line\n'


# ── diffview: snapshot history and timestamps ────────────────────

@pytest.fixture
def snapshots(tmp_path):
    proj, folder = tmp_path / 'proj', tmp_path / 'folder'
    proj.mkdir()
    folder.mkdir()
    return str(proj), str(folder)


def test_versions_lists_recorded_versions_newest_first(snapshots):
    proj, folder = snapshots
    assert diffview.record(proj, folder, 'claude_md', 'v1\n', 'v2\nmore\n')
    assert diffview.record(proj, folder, 'claude_md', 'v2\nmore\n', 'v3\n')
    entries = diffview.versions(proj, folder, 'claude_md')
    assert len(entries) == 2
    assert entries[0]['ts'] > entries[1]['ts']


@pytest.mark.parametrize('ts', [float('nan'), float('inf'), '1e999', 'soon', None])
def test_bad_timestamp_reads_as_empty_and_restore_refuses(snapshots, ts):
    proj, folder = snapshots
    assert diffview.read_version(proj, folder, 'claude_md', ts) == ''
    assert diffview.restore(proj, folder, 'claude_md', ts) == (
        False, 'that version is no longer on disk')


@pytest.mark.xfail(strict=True, reason=(
    "diffview.py:240 versions() calls int(e['ts']) on every index entry of the key, so "
    "one damaged or non-numeric timestamp raises ValueError into the history view, "
    "although the module docstring (diffview.py:4-7) says helpers are best-effort"))
def test_versions_survives_one_bad_index_timestamp(snapshots):
    proj, folder = snapshots
    assert diffview.record(proj, folder, 'claude_md', 'v1\n', 'v2\n')
    d = diffview._candidate_dirs(proj, folder)[0]
    idx_path = os.path.join(d, diffview._INDEX)
    with open(idx_path, encoding='utf-8') as f:
        idx = json.load(f)
    idx.append({'ts': 'abc', 'key': 'claude_md', 'added': 0, 'removed': 0})
    with open(idx_path, 'w', encoding='utf-8') as f:
        json.dump(idx, f)
    assert len(diffview.versions(proj, folder, 'claude_md')) == 1
