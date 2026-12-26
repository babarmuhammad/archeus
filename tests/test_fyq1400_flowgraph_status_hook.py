"""Qwen r67 S3 rows: flowgraph open-call and lane caps, FIFO re-insert, the memo return
type (T-2705 F4-F7), and the status hook's restore and report paths (T-2704 F4-F7)."""

import builtins
import io
import json
import os
import sys

import pytest

from claude_sessions import flowgraph, status_hook

SID = 'fyq1400-session'
DATA = {'session_id': SID, 'hook_event_name': 'UserPromptSubmit'}


def _ts(sec):
    return '2026-09-01T10:00:%02d.000Z' % sec


def _write(path, objs):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        for o in objs:
            f.write(json.dumps(o) + '\n')
    return str(path)


def _call(uid, tid, sec):
    return {'type': 'assistant', 'uuid': uid, 'timestamp': _ts(sec),
            'message': {'role': 'assistant', 'content': [
                {'type': 'tool_use', 'id': tid, 'name': 'Bash', 'input': {'command': 'x'}}]}}


def _result(uid, tid, sec):
    return {'type': 'user', 'uuid': uid, 'timestamp': _ts(sec),
            'message': {'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': tid, 'content': 'ok'}]}}


def _side(uid, parent, sec):
    return {'type': 'assistant', 'uuid': uid, 'parentUuid': parent, 'isSidechain': True,
            'timestamp': _ts(sec), 'message': {'role': 'assistant', 'content': [
                {'type': 'text', 'text': 'subagent'}]}}


def test_a_call_without_a_usable_id_does_not_evict_an_open_call_at_the_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(flowgraph, '_MAP_CAP', 1)
    p = _write(tmp_path / 'c.jsonl', [_call('a1', 'A', 0), _call('b1', 'B', 1),
                                      _call('x1', '', 2), _result('r1', 'A', 3)])
    results = [e for e in flowgraph.build_events(p) if e['type'] == 'result']
    assert results[0]['ref'] is not None, 'a refused insert must not drop the oldest open call'


def test_a_re_opened_call_id_moves_to_the_back_of_the_fifo(tmp_path, monkeypatch):
    monkeypatch.setattr(flowgraph, '_MAP_CAP', 2)
    p = _write(tmp_path / 'f.jsonl', [_call('a1', 'A', 0), _call('b1', 'B', 1),
                                      _call('a2', 'A', 2), _call('c1', 'C', 3),
                                      _call('d1', 'D', 4), _result('r1', 'A', 5)])
    results = [e for e in flowgraph.build_events(p) if e['type'] == 'result']
    assert results[0]['ref'] is not None, 'the re-opened id is the newest, so it is not the one evicted'


def test_the_lane_map_at_the_cap_evicts_one_entry_not_all(tmp_path, monkeypatch):
    monkeypatch.setattr(flowgraph, '_MAP_CAP', 2)
    p = _write(tmp_path / 'l.jsonl', [_side('u1', None, 1), _side('u2', None, 2),
                                      _side('u3', None, 3), _side('u4', 'u3', 4),
                                      _side('u5', 'u3', 5)])
    evs = [e for e in flowgraph.build_events(p) if e['type'] == 'assistant']
    assert evs[-1]['lane'] == evs[3]['lane'] == 3, 'u5 continues u3, whose lane survives the cap'


def test_events_memo_returns_one_return_type_on_every_arm(tmp_path, monkeypatch):
    monkeypatch.setattr(flowgraph, '_TAIL_MEMO', {})
    p = _write(tmp_path / 'm.jsonl', [_call('a1', 'A', 0)])
    assert not isinstance(flowgraph._events_memo(p, 'claude'), list)
    assert not isinstance(flowgraph._events_memo(p, 'claude'), list)
    assert not isinstance(flowgraph._events_memo(str(tmp_path / 'missing.jsonl'), 'claude'), list)
    monkeypatch.setattr(flowgraph, '_TAIL_MEMO_MAX_BYTES', 0)
    assert not isinstance(flowgraph._events_memo(p, 'claude'), list)


# ---- status_hook -------------------------------------------------------------

class _FailWrite:
    """A handle whose first write fails after the open has truncated the file."""

    def __init__(self, f):
        self._f = f

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._f.close()
        return False

    def write(self, s):
        raise OSError(28, 'No space left on device')

    def __getattr__(self, name):
        return getattr(self._f, name)


def _setup(tmp_path, monkeypatch, old=None):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path))
    d = tmp_path / status_hook.DIRNAME
    d.mkdir()
    path = str(d / ('%s.json' % SID))
    if old is not None:
        with open(path, 'wb') as f:
            f.write(old)
    monkeypatch.setattr(status_hook.os, 'replace', _deny_replace)
    return path


def _deny_replace(src, dst):
    raise PermissionError(13, 'denied')


def _spy_open(monkeypatch, path, behave):
    """Opens of the state file go through `behave(n, mode)`: 'real', 'fail' or 'failwrite'."""
    real = builtins.open
    modes = []

    def fake(file, mode='r', *a, **kw):
        if os.path.abspath(str(file)) != os.path.abspath(path):
            return real(file, mode, *a, **kw)
        modes.append(mode)
        action = behave(len(modes), mode)
        if action == 'fail':
            raise PermissionError(13, 'denied')
        if action == 'failwrite':
            return _FailWrite(real(file, mode, *a, **kw))
        return real(file, mode, *a, **kw)

    monkeypatch.setattr(status_hook, 'open', fake, raising=False)
    return modes


def _read(path):
    with open(path, 'rb') as f:
        return f.read()


OLD = b'{"state": "idle", "ts": 1}'


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: the restore runs after an open-for-write that failed before truncating. '
    'Recommend restoring only once the open succeeded, and then updating the two pins '
    'test_fyq1304_qwen_patches.py::test_failed_in_place_write_puts_the_old_state_back and '
    'test_fyq1328_gateway_omniroute_flow_hook.py::test_a_failed_restore_is_logged_by_error_class_without_the_state_bytes'))
def test_a_failed_open_for_write_that_never_truncated_does_not_restore(tmp_path, monkeypatch):
    path = _setup(tmp_path, monkeypatch, old=OLD)
    modes = _spy_open(monkeypatch, path, lambda n, mode: 'fail' if mode == 'w' else 'real')
    with pytest.raises(PermissionError):
        status_hook.handle(DATA)
    assert modes == ['rb', 'w'], 'no restore: the file was never truncated'
    assert _read(path) == OLD


def test_an_unreadable_state_file_is_not_treated_as_absent(tmp_path, monkeypatch, capsys):
    path = _setup(tmp_path, monkeypatch, old=OLD)
    _spy_open(monkeypatch, path,
              lambda n, mode: 'fail' if mode == 'rb' else ('failwrite' if n == 2 else 'real'))
    with pytest.raises(OSError):
        status_hook.handle(DATA)
    assert capsys.readouterr().err.startswith('status_hook:'), \
        'a file that existed and could not be backed up must be reported'


def test_a_report_that_cannot_write_stderr_never_replaces_the_original_error(tmp_path, monkeypatch):
    path = _setup(tmp_path, monkeypatch, old=OLD)
    _spy_open(monkeypatch, path, lambda n, mode: 'real' if n == 1 else ('failwrite' if n == 2 else 'fail'))

    class _Broken:
        def write(self, s):
            raise RuntimeError('stderr is broken')

    monkeypatch.setattr(sys, 'stderr', _Broken())
    with pytest.raises(OSError) as exc:
        status_hook.handle(DATA)
    assert exc.value.errno == 28, 'the original write error reaches the caller, not the report failure'


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: the recovery restore opens the state file with wb, which truncates before the old bytes '
    'are back. Recommend opening r+b, writing, then truncating to the new length; that needs '
    'test_fyq1328_gateway_omniroute_flow_hook.py::test_a_failed_restore_is_logged_by_error_class_without_the_state_bytes '
    'changed, since its fake fails only write-mode opens'))
def test_the_recovery_path_writes_back_without_truncating_first(tmp_path, monkeypatch):
    path = _setup(tmp_path, monkeypatch, old=OLD)
    modes = _spy_open(monkeypatch, path,
                      lambda n, mode: 'real' if n == 1 else ('failwrite' if n == 2 else 'real'))
    with pytest.raises(OSError):
        status_hook.handle(DATA)
    assert 'wb' not in modes, 'restoring with wb truncates before the bytes are back on disk'
    assert _read(path) == OLD
