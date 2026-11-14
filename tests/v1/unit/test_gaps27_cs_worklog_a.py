"""Gap probes for the worklog hook and the worklog writer (T-1883, P20).

worklog_hook.py: stdin that is empty, not JSON, a JSON list, BOM-prefixed, non-UTF-8 or carries
non-str fields (worklog_hook.py:44-89); the stand-down env guard; a transcript path that is not
a string (worklog_hook.py:45-46). worklog.py: newlines, markdown markers, control characters and
secrets in what gets written and injected (worklog.py:115-116, 185, 197-207, 279-291); '..' and
absolute paths in touched files (worklog.py:100-116); an unreadable worklog.json being replaced
(worklog.py:45-57, jsonstore.py:44-46); an unbounded files list (worklog.py:175, 188); a malformed
entry on disk taking the digest down (worklog.py:278-279).

Seams: worklog.worklog_path and events.record are redirected under tmp_path; config.load_settings
is replaced for the hook; sessions._disk_cache_hit and _disk_cache_store are replaced so no stats
cache is written; USERPROFILE and HOME point at tmp_path; stdin is a StringIO or a TextIOWrapper
over BytesIO. No subprocess, no socket, no real home.
"""

import builtins
import io
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from archeus.core.redact import redact
from claude_sessions import config, events, paths, sessions, worklog, worklog_hook as wh

SECRET = 'sk-ant-api03-Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z'


@pytest.fixture
def proj(tmp_path, monkeypatch):
    root = tmp_path / 'proj'
    root.mkdir()
    store = tmp_path / 'worklog.json'
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    monkeypatch.setattr(worklog, 'worklog_path', lambda p: str(store))
    monkeypatch.setattr(events, 'record', lambda *a, **k: False)
    monkeypatch.setattr(sessions, '_disk_cache_hit', lambda *a: (False, None))
    monkeypatch.setattr(sessions, '_disk_cache_store', lambda *a: None)
    enc = paths.encode_component(os.path.abspath(str(root)))
    monkeypatch.setattr(config, 'load_settings',
                        lambda: {'project_defaults': {enc: {'worklog': True}}})
    return root


def _now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def _user(text):
    return {'type': 'user', 'message': {'role': 'user', 'content': text}}


def _edit(path):
    return {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': path}}]}}


def _failed(content):
    return {'type': 'user', 'message': {'role': 'user', 'content': [
        {'type': 'tool_result', 'is_error': True, 'content': content}]}}


def _transcript(tmp_path, *records, name='t.jsonl'):
    p = tmp_path / name
    p.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in records) + '\n',
                 encoding='utf-8')
    return str(p)


def _run_hook(monkeypatch, text_or_stream):
    stream = text_or_stream if hasattr(text_or_stream, 'read') else io.StringIO(text_or_stream)
    monkeypatch.setattr(sys, 'stdin', stream)
    calls = []
    monkeypatch.setattr(wh, '_capture', lambda cwd, data: calls.append(('capture', cwd, data)) or 0)
    monkeypatch.setattr(wh, '_inject', lambda cwd: calls.append(('inject', cwd)) or 0)
    return calls


# ── hook stdin: quiet exits (passing) ──

@pytest.mark.parametrize('payload', ['', '   ', '{not json', '[1, 2]', '"Stop"', 'null', '42'])
def test_unusable_stdin_exits_zero_without_acting(proj, monkeypatch, payload):
    calls = _run_hook(monkeypatch, payload)
    assert wh.main() == 0
    assert calls == []


def test_non_utf8_stdin_bytes_exit_zero_without_acting(proj, monkeypatch):
    raw = b'\xff\xfe{"hook_event_name": "Stop"}'
    stream = io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8')
    calls = _run_hook(monkeypatch, stream)
    assert wh.main() == 0
    assert calls == []


def test_non_str_cwd_is_treated_as_not_enabled(proj, monkeypatch):
    seen = []
    monkeypatch.setattr(wh, '_enabled_for', lambda cwd: seen.append(cwd) or False)
    calls = _run_hook(monkeypatch, json.dumps({'hook_event_name': 'Stop', 'cwd': ['x']}))
    assert wh.main() == 0
    assert seen == [['x']]
    assert calls == []


def test_non_str_event_name_does_nothing(proj, monkeypatch):
    calls = _run_hook(monkeypatch, json.dumps({'hook_event_name': 7, 'cwd': str(proj)}))
    assert wh.main() == 0
    assert calls == []


def test_stop_without_transcript_path_is_not_captured(proj, monkeypatch):
    seen = []
    monkeypatch.setattr(worklog, 'capture_session', lambda *a: seen.append(a))
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(
        {'hook_event_name': 'Stop', 'cwd': str(proj)})))
    assert wh.main() == 0
    assert seen == []


def test_stop_with_missing_transcript_file_writes_nothing(proj, monkeypatch, tmp_path):
    payload = {'hook_event_name': 'Stop', 'cwd': str(proj),
               'transcript_path': str(tmp_path / 'gone.jsonl')}
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))
    assert wh.main() == 0
    assert not (tmp_path / 'worklog.json').exists()


def test_execution_env_stands_down_without_reading_stdin(proj, monkeypatch):
    class Unreadable:
        def read(self, *a):
            raise AssertionError('stdin must not be read inside an Archeus execution')

    monkeypatch.setenv('ARCHEUS_EXECUTION_ID', 'exe_TEST')
    monkeypatch.setattr(sys, 'stdin', Unreadable())
    assert wh.main() == 0


# ── hook stdin: defects ──

@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "defect: worklog_hook.py:76 json.load rejects a leading UTF-8 BOM (json.loads raises "
    "'Unexpected UTF-8 BOM'), so a BOM-prefixed Stop event is dropped silently at "
    "worklog_hook.py:77-78; utf-8-sig is what jsonstore.py:35 already uses for the same input class"))
def test_bom_prefixed_stop_event_is_still_captured(proj, monkeypatch):
    payload = '﻿' + json.dumps({'hook_event_name': 'Stop', 'cwd': str(proj),
                                     'transcript_path': 'x.jsonl', 'session_id': 's1'})
    stream = io.TextIOWrapper(io.BytesIO(payload.encode('utf-8')), encoding='utf-8')
    calls = _run_hook(monkeypatch, stream)
    assert wh.main() == 0
    assert [c[0] for c in calls] == ['capture']


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "defect: worklog_hook.py:76 reads sys.stdin with the locale codepage (cp1252 on Windows when "
    "piped), so UTF-8 bytes in cwd arrive as mojibake; only stdout is reconfigured at "
    "worklog_hook.py:26-29, so the project resolves to the wrong folder"))
def test_non_ascii_cwd_on_cp1252_stdin_arrives_intact(proj, monkeypatch, tmp_path):
    accented = tmp_path / 'projé'
    raw = json.dumps({'hook_event_name': 'SessionStart', 'cwd': str(accented)},
                     ensure_ascii=False).encode('utf-8')
    stream = io.TextIOWrapper(io.BytesIO(raw), encoding='cp1252')
    seen = []
    monkeypatch.setattr(wh, '_enabled_for', lambda cwd: seen.append(cwd) or False)
    assert wh.main() == 0
    assert seen == [str(accented)]


@pytest.mark.xfail(strict=True, raises=TypeError, reason=(
    "defect: worklog_hook.py:45-46 os.path.isfile(data.get('transcript_path')) raises TypeError "
    "for a non-str value; main() propagates it, although its docstring promises 'exit 0 on every "
    "failure' (worklog_hook.py:9); only the __main__ wrapper at worklog_hook.py:92-96 hides it"))
def test_non_str_transcript_path_still_exits_zero(proj, monkeypatch):
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(
        {'hook_event_name': 'Stop', 'cwd': str(proj), 'transcript_path': ['x.jsonl']})))
    assert wh.main() == 0


# ── writer: what gets written and injected ──

def test_summary_collapses_newlines_and_markdown_stays_inside_its_bullet(proj, monkeypatch, tmp_path):
    tp = _transcript(tmp_path, _user('## Recent work heading\nline two of the request'),
                     _edit(str(proj / 'a.py')))
    entry = worklog.capture_session(str(proj), 's1', tp)
    assert '\n' not in entry['summary']
    digest = worklog.render_digest(str(proj))
    body = digest.split('\n')[1:]
    assert body and all(line.startswith('- ') for line in body)


def test_last_error_is_bounded(tmp_path):
    tp = _transcript(tmp_path, _user('Fix the parser so empty input stops crashing'),
                     _failed('E' * 5000))
    _, _, marks = worklog.summarize_transcript(tp, '')
    assert len(marks['last_error']) <= 120


def test_relative_path_with_dotdot_inside_root_is_normalised(tmp_path):
    root = str(tmp_path / 'proj')
    assert worklog._rel(os.path.join(root, 'a', '..', 'b.py'), root) == 'b.py'


def test_path_outside_root_reduces_to_basename_and_keeps_no_dotdot(tmp_path):
    root = str(tmp_path / 'proj')
    rel = worklog._rel(os.path.join(root, '..', 'outside', 'x.py'), root)
    assert rel == 'x.py'
    assert '..' not in rel


def test_forward_slashes_in_touched_paths_are_module_relative(tmp_path):
    root = str(tmp_path / 'proj')
    assert worklog._rel(os.path.join(root, 'pkg', 'mod.py'), root) == 'pkg/mod.py'


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "defect: worklog.py:116 keeps a newline inside a touched file name, and worklog.py:279-291 "
    "joins it into the digest line unchanged, so one episode spans two lines of the injected block"))
def test_newline_in_touched_file_name_stays_on_one_digest_line(proj, monkeypatch, tmp_path):
    tp = _transcript(tmp_path, _user('Tidy the module names in the package'),
                     _edit('dir/a\nb.py'))
    worklog.capture_session('', 's1', tp)
    entry = worklog.load_worklog('')[-1]
    assert all('\n' not in f for f in entry['files'])
    digest = worklog.render_digest('')
    assert len(digest.split('\n')) == 2


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "defect: worklog.py:185 collapses whitespace but keeps C0 control characters such as ESC, "
    "and worklog.py:280-291 injects the summary raw into the SessionStart context and the log"))
def test_control_characters_do_not_reach_the_digest(proj, monkeypatch, tmp_path):
    tp = _transcript(tmp_path, _user('\x1b[31mred\x1b[0m fix the flaky test\x07'), _edit(str(proj / 'a.py')))
    worklog.capture_session(str(proj), 's1', tp)
    digest = worklog.render_digest(str(proj))
    assert not any(ord(c) < 32 and c not in '\n' or ord(c) == 127 for c in digest)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "defect: worklog.py:185 and :280 write the first user message raw; the same text is redacted "
    "by events.py:100, brief.py:245 and claude_md.py:153, so an API key typed into a prompt is "
    "injected into the next session's context unmasked"))
def test_secret_in_first_message_is_not_injected(proj, monkeypatch, tmp_path):
    assert redact(SECRET) != SECRET
    tp = _transcript(tmp_path, _user(f'Call the API with key {SECRET} and fix the retry loop'),
                     _edit(str(proj / 'a.py')))
    worklog.capture_session(str(proj), 's1', tp)
    assert SECRET not in worklog.render_digest(str(proj))


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "defect: worklog.py:175 and :188 keep every touched path, so one long session stores an "
    "unbounded episode; the module's own budget is about 300 bytes per episode (worklog.py:19-24)"))
def test_session_with_thousands_of_edits_stays_a_bounded_episode(proj, monkeypatch, tmp_path):
    edits = [_edit(str(proj / 'pkg' / f'mod{i}.py')) for i in range(2000)]
    tp = _transcript(tmp_path, _user('Rename the module across the whole package'), *edits)
    entry = worklog.capture_session(str(proj), 's1', tp)
    assert len(json.dumps(entry)) <= 10_000


# ── writer: the log file itself ──

def test_absent_worklog_is_created_on_first_add(proj, tmp_path):
    entries = worklog.add_entry(str(proj), {'session_id': 's1', 'ended_at': _now(),
                                            'summary': 'first', 'files': []})
    assert [e['summary'] for e in entries] == ['first']
    assert (tmp_path / 'worklog.json').exists()


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "defect: worklog.py:45-46 save_worklog writes without consulting jsonstore.unreadable, which "
    "save_settings checks at config.py:851; a worklog.json that could not be read is replaced "
    "by the new entry alone, so the earlier episodes are lost"))
def test_unreadable_worklog_is_not_overwritten(proj, monkeypatch, tmp_path):
    store = tmp_path / 'worklog.json'
    original = json.dumps([{'session_id': 'old', 'ended_at': _now(), 'summary': 'keep me',
                            'files': []}])
    store.write_text(original, encoding='utf-8')
    real_open = builtins.open
    target = os.path.abspath(str(store))

    def locked(file, *a, **k):
        if isinstance(file, (str, os.PathLike)) and os.path.abspath(os.fspath(file)) == target:
            raise PermissionError(13, 'locked by another process', str(store))
        return real_open(file, *a, **k)

    monkeypatch.setattr(builtins, 'open', locked)
    worklog.add_entry(str(proj), {'session_id': 'new', 'ended_at': _now(), 'summary': 'new',
                                  'files': []})
    monkeypatch.setattr(builtins, 'open', real_open)
    assert 'keep me' in store.read_text(encoding='utf-8')


@pytest.mark.xfail(strict=True, raises=TypeError, reason=(
    "defect: worklog.py:278-279 render_digest calls files[:5] on a non-list value read from disk "
    "and the TypeError escapes render_digest, so one malformed entry drops the whole SessionStart "
    "digest (worklog_hook.py:60 has no guard)"))
def test_malformed_entry_on_disk_does_not_hide_the_good_ones(proj, tmp_path):
    good = {'session_id': 'a', 'ended_at': _now(), 'summary': 'good episode', 'files': []}
    bad = {'session_id': 'b', 'ended_at': _now(), 'summary': 'bad episode', 'files': 5}
    (tmp_path / 'worklog.json').write_text(json.dumps([good, bad]), encoding='utf-8')
    digest = worklog.render_digest(str(proj))
    assert 'good episode' in digest


def test_corrupt_worklog_is_moved_aside_not_truncated(proj, tmp_path):
    store = tmp_path / 'worklog.json'
    store.write_text('{"half": ', encoding='utf-8')
    worklog.add_entry(str(proj), {'session_id': 's1', 'ended_at': _now(), 'summary': 'x',
                                  'files': []})
    moved = [p for p in tmp_path.iterdir() if p.name.startswith('worklog.json.corrupt-')]
    assert len(moved) == 1
    assert moved[0].read_text(encoding='utf-8') == '{"half": '
