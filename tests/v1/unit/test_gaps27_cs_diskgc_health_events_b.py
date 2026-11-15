"""T-2033 · probe round 2 for claude_sessions/diskgc.py, health.py, events.py,
notify.py, proc.py, transcripts.py and worklog.py.

Pinned elsewhere, not repeated: test_gaps27_cs_diskgc_a, test_gaps27_diskgc_a,
test_gaps27_cs_health_transcripts_a, test_gaps27_cs_events_a, test_gaps27_cs_notify_a,
test_gaps27_cs_proc_a, test_gaps27_cs_worklog_a, test_gaps27_worklog_a, and the older
test_gaps6/_gaps21 diskgc files (which pin retention 0 and -5 to one day).

Every spawn and kill is a recorder on os.kill, os.killpg or notify.send. Files live under
tmp_path. No real process is started or signalled.
"""

import json
import math
import os
import time

import pytest

from claude_sessions import diskgc, events, health, notify, proc, sessions, store, worklog

SECRET = 'sk-ant-api03-Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z'


@pytest.fixture(autouse=True)
def _no_real_config(monkeypatch, tmp_path):
    monkeypatch.setattr(diskgc._c, 'all_config_dirs', lambda: [])
    monkeypatch.setattr(diskgc._c, 'config_dir', str(tmp_path / 'home'))


def _aged(path, days):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'x' * 10)
    t = time.time() - days * 86400
    os.utime(path, (t, t))
    return path


# ── diskgc ───────────────────────────────────────────────────

def test_an_infinite_days_argument_deletes_nothing(tmp_path):
    acct = tmp_path / 'acct'
    old = _aged(acct / 'file-history' / 's1' / 'a.bin', 400)
    r = diskgc.run(days=math.inf, apply=True, cfgdir=str(acct))
    assert r['files'] == 0
    assert old.exists()


def test_a_nan_days_argument_falls_back_to_the_policy_window(tmp_path):
    acct = tmp_path / 'acct'
    _aged(acct / 'file-history' / 's1' / 'a.bin', 40)
    r = diskgc.run(days=math.nan, apply=False, cfgdir=str(acct))
    assert r['accounts'][0]['days'] == diskgc.DEFAULT_DAYS
    assert r['files'] == 1


# ── events ───────────────────────────────────────────────────

_OSC = '\x1b]0;owned\x07'


def _event(**over):
    ev = {'ts': 1000.0, 'lvl': 'error', 'src': 's', 'msg': 'boom', 'detail': '', 'proj': ''}
    ev.update(over)
    return ev


@pytest.mark.parametrize('field, line', [
    pytest.param('msg', 'events.py:238', marks=pytest.mark.xfail(
        strict=True, reason="events.py:238 msg reaches render.trunc, which keeps escape "
        "sequences, with no clean(); an OSC title sequence is drawn in the pager")),
    pytest.param('detail', 'events.py:243', marks=pytest.mark.xfail(
        strict=True, reason="events.py:243 detail lines reach the pager without clean(); "
        "an OSC title sequence survives")),
    pytest.param('proj', 'events.py:240', marks=pytest.mark.xfail(
        strict=True, reason="events.py:240 proj reaches the pager without clean(); "
        "an OSC title sequence survives")),
    pytest.param('src', 'events.py:237', marks=pytest.mark.xfail(
        strict=True, reason="events.py:237 src reaches the pager without clean(); "
        "an OSC title sequence survives")),
])
def test_an_escape_sequence_in_an_event_field_is_not_drawn(field, line):
    text = '\n'.join(events._lines([_event(**{field: 'x' + _OSC + 'y'})], 80))
    assert '\x1b]' not in text, line


# ── notify ───────────────────────────────────────────────────

@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr(notify, 'send', lambda title, message='': calls.append((title, message)) or True)
    return calls


@pytest.mark.parametrize('label, status, seconds, detail, exc', [
    pytest.param('Job', 'done', float('nan'), '', ValueError, marks=pytest.mark.xfail(
        strict=True, raises=ValueError, reason="notify.py:123 int(nan) in the detail "
        "default raises out of job_finished; the never-raises promise is broken")),
    pytest.param('Job', 'done', float('inf'), '', OverflowError, marks=pytest.mark.xfail(
        strict=True, raises=OverflowError, reason="notify.py:123 int(inf) in the detail "
        "default raises out of job_finished")),
    pytest.param('Job', 'done', None, 'x', TypeError, marks=pytest.mark.xfail(
        strict=True, raises=TypeError, reason="notify.py:118 None < MIN_SECONDS raises "
        "TypeError out of job_finished")),
    pytest.param(('a', 'b'), 'done', 60, 'x', TypeError, marks=pytest.mark.xfail(
        strict=True, raises=TypeError, reason="notify.py:123 a tuple label is formatted "
        "with % and raises TypeError out of job_finished")),
])
def test_job_finished_never_raises_on_odd_inputs(sent, label, status, seconds, detail, exc):
    assert notify.job_finished(label, status, seconds, detail) is False
    assert sent == []


# ── proc ─────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="proc.py:347 kill_pid_tree int()s a fractional pid "
                   "and signals the truncated pid (4242.9 -> 4242) instead of refusing")
def test_a_fractional_pid_is_refused_not_truncated_into_another_signal(monkeypatch):
    sent = []
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 77)
    monkeypatch.setattr(os, 'getpgid', lambda pid: 99, raising=False)
    monkeypatch.setattr(os, 'kill', lambda pid, sig: sent.append(pid))
    assert proc.kill_pid_tree(4242.9, 77) is False  # proc.py:347 int() truncates
    assert sent == []


@pytest.mark.parametrize('pid', [0, -1, '0'])
def test_pid_zero_and_negative_are_never_signalled(monkeypatch, pid):
    sent = []
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(os, 'kill', lambda p, s: sent.append(p))
    monkeypatch.setattr(os, 'killpg', lambda p, s: sent.append(('group', p)), raising=False)
    assert proc.kill_pid_tree(pid, 77) is False
    assert sent == []


# ── worklog ──────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=TypeError, reason="worklog.py:285 ', '.join over a "
                   "files list of non-strings raises TypeError out of render_digest, which "
                   "takes the session-start digest down")
def test_a_non_string_file_entry_does_not_break_the_digest(monkeypatch):
    entry = {'ended_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
             'summary': 'refactor the loader', 'files': [1, 2]}
    monkeypatch.setattr(worklog, 'load_worklog', lambda _p: [entry])
    text = worklog.render_digest('/unused')
    assert 'refactor the loader' in text


@pytest.mark.xfail(strict=True, reason="worklog.py:190 last_error takes _err_text "
                   "(worklog.py:203-213) unredacted, and worklog.json stores it")
def test_a_secret_in_a_failed_tool_result_is_not_stored_in_last_error(tmp_path):
    tp = tmp_path / 's.jsonl'
    rows = [
        {'type': 'user', 'message': {'role': 'user', 'content': 'Fix the loader'}},
        {'type': 'user', 'message': {'role': 'user', 'content': [
            {'type': 'tool_result', 'is_error': True,
             'content': 'auth failed for key %s' % SECRET}]}},
    ]
    tp.write_text('\n'.join(json.dumps(r) for r in rows), encoding='utf-8')
    _, _, marks = worklog.summarize_transcript(str(tp), '')
    assert SECRET not in marks['last_error']  # worklog.py:190 stores _err_text unredacted


# ── health ───────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="health.py:215 the session-log goal is written "
                   "without redact(); the preview from sessions.py:249 is raw user text, "
                   "so a key typed into a prompt lands in .archeus/session-log.md")
def test_a_secret_in_the_session_goal_is_not_written_to_the_session_log(monkeypatch, tmp_path):
    transcript = tmp_path / 'sess.jsonl'
    transcript.write_text('', encoding='utf-8')
    project = tmp_path / 'proj'
    project.mkdir()
    monkeypatch.setattr(store, 'transcript_path', lambda _f, _s: str(transcript))
    monkeypatch.setattr(sessions, 'get_session_info', lambda _p: ('deploy with ' + SECRET, 1))
    monkeypatch.setattr(sessions, 'session_changed_files', lambda _p: [])
    assert health.append_session_log(str(project), str(tmp_path), 'abcdef1234567890') is True
    log = (project / '.archeus' / 'session-log.md').read_text(encoding='utf-8')
    assert SECRET not in log
