"""T-1573 · test gaps in claude_sessions/memdirty_hook.py: the edited-path log,
its size cap, the execution stand-down and the payload guards (30-97 at tip
d4999921).

Seams: claude_sessions.memory.dirty_log_path -> a tmp_path file, memdirty_hook
.MAX_LINES, sys.stdin -> io.StringIO. In-process, no subprocess.
"""

import io
import json
import os
import sys

import pytest

from claude_sessions import memdirty_hook as md
from claude_sessions import memory


@pytest.fixture
def log(monkeypatch, tmp_path):
    p = tmp_path / 'memory' / 'dirty.log'
    monkeypatch.setattr(memory, 'dirty_log_path', lambda cwd: str(p))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    return p


def _feed(monkeypatch, payload):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(sys, 'stdin', io.StringIO(text))


def test_record_empty_path_noop(log, tmp_path):
    assert md.record(str(tmp_path), '') == 0
    assert not log.parent.exists()


def test_dirty_log_path_delegates(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(memory, 'dirty_log_path', lambda cwd: seen.append(cwd) or 'SENTINEL')
    proj = os.path.join(str(tmp_path), 'proj')
    assert md.dirty_log_path(proj) == 'SENTINEL'
    assert seen == [proj]


def test_record_creates_parent_dirs(log, tmp_path):
    assert md.record(str(tmp_path), os.path.join(str(tmp_path), 'a.py')) == 0
    assert log.is_file()


def test_record_size_cap_stops_appending(log, tmp_path, monkeypatch):
    monkeypatch.setattr(md, 'MAX_LINES', 2)
    log.parent.mkdir(parents=True)
    log.write_bytes(b'x' * 521)
    assert md.record(str(tmp_path), os.path.join(str(tmp_path), 'a.py')) == 0
    assert log.read_bytes() == b'x' * 521


def test_record_size_cap_boundary_still_appends(log, tmp_path, monkeypatch):
    monkeypatch.setattr(md, 'MAX_LINES', 2)
    log.parent.mkdir(parents=True)
    log.write_bytes(b'x' * 520)
    md.record(str(tmp_path), os.path.join(str(tmp_path), 'a.py'))
    assert log.stat().st_size > 520


def test_record_appends_absolute_line(log, tmp_path):
    p1 = os.path.join(str(tmp_path), 'src', 'a.py')
    p2 = os.path.join(str(tmp_path), 'b.py')
    md.record(str(tmp_path), p1)
    md.record(str(tmp_path), p2)
    with open(log, encoding='utf-8') as f:
        assert f.read() == os.path.abspath(p1) + '\n' + os.path.abspath(p2) + '\n'


def test_record_refuses_absolute_path_outside_the_project(log, tmp_path):
    assert md.record(str(tmp_path), '/etc/hosts') == 0
    assert not log.exists()


def test_record_refuses_sibling_sharing_the_project_name_prefix(log, tmp_path):
    sibling = os.path.join(str(tmp_path) + 'x', 'a.py')
    assert md.record(str(tmp_path), sibling) == 0
    assert not log.exists()


def test_record_oserror_swallowed(log, tmp_path):
    log.mkdir(parents=True)
    assert md.record(str(tmp_path), os.path.join(str(tmp_path), 'a.py')) == 0
    assert log.is_dir()


def test_main_stands_down_inside_execution(log, monkeypatch):
    monkeypatch.setenv('ARCHEUS_EXECUTION_ID', 'exe_T')
    reads = []

    class _Boom:
        def read(self, *a):
            reads.append(1)
            raise AssertionError('stdin must not be read')

    monkeypatch.setattr(sys, 'stdin', _Boom())
    assert md.main() == 0
    assert reads == []
    assert not log.exists()


@pytest.mark.parametrize('raw', [
    'not json',
    '["a.py"]',
    {'hook_event_name': 'PreToolUse', 'tool_input': {'file_path': 'a.py'}},
    {'hook_event_name': 'PostToolUseFailure', 'tool_input': {'file_path': 'a.py'}},
])
def test_main_ignores_other_events_and_bad_json(log, monkeypatch, tmp_path, raw):
    if isinstance(raw, dict):
        raw = dict(raw, cwd=str(tmp_path))
    _feed(monkeypatch, raw)
    assert md.main() == 0
    assert not log.exists()


@pytest.mark.parametrize('ti, expected', [
    ({'file_path': '/a', 'notebook_path': '/n'}, '/a'),
    ({'notebook_path': '/n'}, '/n'),
    ({}, ''),
])
def test_main_path_field_precedence(monkeypatch, tmp_path, ti, expected):
    seen = []
    monkeypatch.setattr(md, 'record', lambda cwd, path: seen.append((cwd, path)) or 0)
    _feed(monkeypatch, {'hook_event_name': 'PostToolUse', 'cwd': str(tmp_path),
                        'tool_input': ti})
    assert md.main() == 0
    assert seen == [(str(tmp_path), expected)]


def test_main_cwd_falls_back_to_process_cwd(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(md, 'record', lambda cwd, path: seen.append(cwd) or 0)
    monkeypatch.chdir(tmp_path)
    _feed(monkeypatch, {'hook_event_name': 'PostToolUse',
                        'tool_input': {'file_path': 'a.py'}})
    assert md.main() == 0
    assert seen == [os.getcwd()]


def test_main_non_dict_tool_input_ignored(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(md, 'record', lambda cwd, path: seen.append(path) or 0)
    _feed(monkeypatch, {'hook_event_name': 'PostToolUse', 'cwd': str(tmp_path),
                        'tool_input': 'a.py'})
    assert md.main() == 0
    assert seen == []
