"""Gap tests for claude_sessions/status_hook.py: config-dir resolution, state mapping, ghost reaping and read_all."""

import io
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import status_hook as sh


@pytest.fixture(autouse=True)
def _no_real_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)


def _transcript(cfg, sid='abc-123'):
    return os.path.join(str(cfg), 'projects', 'enc', sid + '.jsonl')


def _payload(cfg, event, sid='abc-123', **extra):
    return {'hook_event_name': event, 'session_id': sid, 'transcript_path': _transcript(cfg, sid), **extra}


def _write_state(cfg, name, text):
    d = cfg / sh.DIRNAME
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(text, encoding='utf-8')
    return d / name


def test_cfgdir_from_transcript_path(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'env'))
    sh.handle(_payload(cfg, 'Stop'))
    assert sh.read_all(str(cfg)) == {'abc-123': 'idle'}
    assert not (tmp_path / 'env' / sh.DIRNAME).exists()


@pytest.mark.parametrize('transcript', ['projects/x/y.jsonl', 'elsewhere/x.jsonl'])
def test_relative_or_foreign_transcript_falls_back_to_env(tmp_path, monkeypatch, transcript):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'env'))
    if transcript.startswith('elsewhere'):
        transcript = str(tmp_path / transcript)
    sh.handle({'hook_event_name': 'Stop', 'session_id': 'abc-123', 'transcript_path': transcript})
    assert sh.read_all(str(tmp_path / 'env')) == {'abc-123': 'idle'}


def test_no_env_and_no_transcript_falls_back_to_home(tmp_path, monkeypatch):
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)
    sh.handle({'hook_event_name': 'Stop', 'session_id': 'abc-123'})
    assert sh.read_all(str(tmp_path / 'home' / '.claude')) == {'abc-123': 'idle'}


@pytest.mark.parametrize('event, extra, want', [
    ('UserPromptSubmit', {}, 'working'),
    ('Stop', {}, 'idle'),
    ('SessionStart', {}, None),
    ('Notification', {'notification_type': 'auth_success'}, None),
    ('Notification', {'notification_type': 'idle_prompt'}, 'idle'),
    ('Notification', {'notification_type': 'permission_prompt'}, 'needs_input'),
    ('Notification', {'notification_type': None}, 'needs_input'),
    ('Notification', {}, 'needs_input'),
])
def test_notification_kind_mapping(event, extra, want):
    assert sh._state({'hook_event_name': event, **extra}) == want


@pytest.mark.parametrize('sid', ['', 'abc\n', '..', '../x', 'a b'])
def test_session_id_must_fullmatch(tmp_path, sid):
    sh.handle(_payload(tmp_path, 'Stop', sid=sid))
    assert not (tmp_path / sh.DIRNAME).exists()


def test_session_end_on_missing_file_is_quiet(tmp_path, monkeypatch):
    sh.handle(_payload(tmp_path, 'SessionEnd', sid='never-seen'))

    def refuse(_path):
        raise OSError('busy')
    monkeypatch.setattr(sh.os, 'remove', refuse)
    sh.handle(_payload(tmp_path, 'SessionEnd'))


def test_no_temp_file_left_after_write(tmp_path):
    sh.handle(_payload(tmp_path, 'Stop'))
    assert sorted(os.listdir(tmp_path / sh.DIRNAME)) == ['abc-123.json']


def test_unknown_state_is_skipped_not_reaped(tmp_path):
    p = _write_state(tmp_path, 'abc-123.json', json.dumps({'state': 'bogus', 'ts': time.time()}))
    assert sh.read_all(str(tmp_path)) == {}
    assert p.exists()


def test_corrupt_state_file_is_skipped_and_kept(tmp_path):
    bad = {'broken.json': 'not json', 'list.json': '[1]', 'nots.json': json.dumps({'state': 'idle'})}
    for name, text in bad.items():
        _write_state(tmp_path, name, text)
    assert sh.read_all(str(tmp_path)) == {}
    assert all((tmp_path / sh.DIRNAME / n).exists() for n in bad)


def test_missing_dir_is_empty_mapping(tmp_path):
    assert sh.read_all(str(tmp_path / 'nope')) == {}


@pytest.mark.xfail(strict=True, reason=(
    "status_hook.py:79-80 read_all reaps only when now - ts >= TTL; a future ts (clock stepped back) "
    "gives a negative age and the state is kept and reported as working"))
def test_future_ts_is_a_ghost(tmp_path):
    p = _write_state(tmp_path, 'abc-123.json',
                     json.dumps({'state': 'working', 'ts': time.time() + 7 * 86400}))
    assert sh.read_all(str(tmp_path)) == {}
    assert not p.exists()


@pytest.mark.xfail(strict=True, reason=(
    "status_hook.py:79-80 read_all: a NaN ts makes now - ts >= TTL False, so the state is kept "
    "and reported as working forever"))
def test_nan_ts_is_a_ghost(tmp_path):
    p = _write_state(tmp_path, 'abc-123.json', '{"state": "working", "ts": NaN}')
    assert sh.read_all(str(tmp_path)) == {}
    assert not p.exists()


@pytest.mark.xfail(strict=True, reason=(
    "status_hook.py:79-80 read_all: an Infinity ts gives a -inf age, so the state is kept "
    "and reported as working forever"))
def test_infinite_ts_is_a_ghost(tmp_path):
    p = _write_state(tmp_path, 'abc-123.json', '{"state": "working", "ts": Infinity}')
    assert sh.read_all(str(tmp_path)) == {}
    assert not p.exists()


def test_main_never_fails_the_agent(tmp_path, monkeypatch):
    for stdin in ('not json', '[]', ''):
        monkeypatch.setattr(sys, 'stdin', io.StringIO(stdin))
        assert sh.main() == 0

    def explode(_data):
        raise RuntimeError('handle failed')
    monkeypatch.setattr(sh, 'handle', explode)
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(_payload(tmp_path, 'Stop'))))
    assert sh.main() == 0
