"""T-2229 Qwen review, findings F1-F6: probes and pins.

Each probe is a strict xfail that fails for the reason in its marker; a fix
turns it into a plain test. Pins hold the behaviour a refuted finding claimed
was missing. Fixtures live in tmp_path under a fake config dir; nothing reads a
real account home and no binary is run (proc.run is replaced where needed).
"""

import json
import os
from types import SimpleNamespace

import pytest

from claude_sessions import automode, connections, diskgc, health
from claude_sessions import lessons, loops, memory, migrate, proc


def _write_settings(cfgdir, data):
    os.makedirs(cfgdir, exist_ok=True)
    with open(os.path.join(cfgdir, 'settings.json'), 'w', encoding='utf-8') as f:
        json.dump(data, f)


# F1 (REFUTED): an absent tags.json loads as {} (jsonstore defaults expect=dict
# to dict()), so the .items() call is safe. Pin it.
def test_f1_absent_tags_file_does_not_break_the_disk_gc(tmp_path):
    cfg = str(tmp_path / 'acct')
    proj = os.path.join(cfg, 'projects', 'p1')
    os.makedirs(proj)
    open(os.path.join(proj, 'abc.name'), 'w').close()
    got = diskgc._referenced_sessions(cfg, apply=False)
    assert got is not None and 'abc' in got


# F2 (REFUTED): hooks._save already refuses an unreadable settings.json, so
# set_environment cannot overwrite it. Pin the refusal and the normal write.
def test_f2_unreadable_settings_file_is_not_overwritten_by_set_environment(tmp_path):
    cfg = str(tmp_path / 'acct')
    os.makedirs(cfg)
    path = os.path.join(cfg, 'settings.json')
    os.mkdir(path)  # present but unopenable, like a file held by another process
    ok, _msg = automode.set_environment(['our rule'], cfg)
    assert ok is False
    assert os.path.isdir(path)


def test_f2_pin_set_environment_keeps_the_users_other_settings(tmp_path):
    cfg = str(tmp_path / 'acct')
    _write_settings(cfg, {'hooks': {'Stop': []}, 'permissions': {'allow': ['Bash(ls)']}})
    ok, _msg = automode.set_environment(['our rule'], cfg)
    assert ok is True
    with open(os.path.join(cfg, 'settings.json'), encoding='utf-8') as f:
        data = json.load(f)
    assert data['hooks'] == {'Stop': []} and data['permissions'] == {'allow': ['Bash(ls)']}
    assert data['autoMode']['environment'][0] == '$defaults'


# F3 (REAL): a model answering on a 0-100 scale is stored as-is, and the
# auto-approve gate (confidence >= 0.8) then approves it.
@pytest.mark.xfail(strict=True, reason='F3: lesson confidence 90 is kept unbounded, so the 0.8 auto-approve gate passes it')
def test_f3_lesson_confidence_is_bounded_to_zero_one(monkeypatch, tmp_path):
    monkeypatch.setattr(lessons, '_transcript_tail', lambda proj, sid: 'a transcript')
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: {'lessons': [
        {'title': 'Build', 'summary': 'use the pinned build', 'kind': 'decision',
         'confidence': 90, 'files': []}]})
    out = lessons.extract_lessons(str(tmp_path), str(tmp_path), 'sid-1')
    assert out and 0.0 <= out[0]['confidence'] <= 1.0


def test_f3_pin_a_proper_fraction_still_auto_approves(monkeypatch, tmp_path):
    monkeypatch.setattr(lessons, '_transcript_tail', lambda proj, sid: 'a transcript')
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: {'lessons': [
        {'title': 'Build', 'summary': 'use the pinned build', 'kind': 'decision',
         'confidence': 0.9, 'files': []}]})
    out = lessons.extract_lessons(str(tmp_path), str(tmp_path), 'sid-1')
    assert out[0]['confidence'] == 0.9


# F4 (REAL): the redaction test runs on the lowercased word, and the AWS key
# pattern is upper-case only, so the lowercased key is counted and written.
@pytest.mark.xfail(strict=True, reason='F4: redact() is tested after lower(); an upper-case AKIA key passes as akia... and becomes an allowlist candidate')
def test_f4_upper_case_key_used_as_a_command_word_is_not_counted(tmp_path):
    key = 'AKIA' + 'IOSFODNN7EXAMPLE'
    proj = tmp_path / 'proj'
    proj.mkdir()
    line = json.dumps({'message': {'content': [
        {'type': 'tool_use', 'name': 'Bash', 'input': {'command': key + ' --x'}}]}})
    (proj / 's1.jsonl').write_text('\n'.join([line] * 3), encoding='utf-8')
    got = health.frequent_bash_commands(str(proj))
    assert not [w for w, _c in got if w.startswith('akia')]


def test_f4_pin_ordinary_command_word_is_still_counted(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    line = json.dumps({'message': {'content': [
        {'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'Git status'}}]}})
    (proj / 's1.jsonl').write_text('\n'.join([line] * 3), encoding='utf-8')
    assert ('git', 3) in health.frequent_bash_commands(str(proj))


# F5 (REAL): one unlistable directory makes os.walk's onerror set `truncated`,
# and the loop then breaks at the next directory, dropping its files.
@pytest.mark.xfail(strict=True, reason='F5: an unreadable directory stops the walk, so later directories are never listed')
def test_f5_an_unlistable_directory_does_not_stop_the_source_walk(monkeypatch, tmp_path):
    def fake_walk(top, onerror=None, **kwargs):
        yield (top, ['bad', 'ok', 'more'], ['top.py'])
        onerror(PermissionError(13, 'denied', os.path.join(top, 'bad')))
        yield (os.path.join(top, 'ok'), [], ['ok.py'])
        yield (os.path.join(top, 'more'), [], ['more.py'])

    monkeypatch.setattr(connections.os, 'walk', fake_walk)
    files, truncated = connections._walk_source_files(str(tmp_path), 100)
    assert any(p.endswith('more.py') for p in files)
    assert truncated is True


# F6 (REAL): the old scheduled task's delete return code is ignored, and the
# loop is re-registered anyway, leaving two tasks.
@pytest.mark.xfail(strict=True, reason='F6: a failed schtasks /delete is ignored and the loop is re-registered beside the old task')
def test_f6_a_failed_old_task_delete_does_not_reschedule_the_loop(monkeypatch, tmp_path):
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setattr(loops, '_load', lambda cfgdir=None: [{'id': 'abc', 'interval': '1h'}])

    def fake_run(args, **kwargs):
        rc = 1 if args[:2] == ['schtasks', '/delete'] else 0
        return SimpleNamespace(returncode=rc, stdout='', stderr='')

    rescheduled = []
    monkeypatch.setattr(proc, 'run', fake_run)
    monkeypatch.setattr(loops, 'schedule', lambda *a, **k: (rescheduled.append(a), (True, 'ok'))[1])
    failed = []
    migrate._sweep_loops(str(tmp_path), [], failed)
    assert rescheduled == []
    assert failed
