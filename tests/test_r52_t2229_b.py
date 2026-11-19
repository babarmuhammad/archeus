"""R52 T-2229 probes for Qwen findings F8-F12 (checkpoints, settings writers,
lessons, harnesses, repos).

Each strict xfail fails for the reason in its marker. When its fix lands the
marker is removed and the probe becomes a plain pin. Fixtures live in tmp_path
under a fake config dir; nothing reads an account home, a real settings file,
a real binary or the network.
"""

import json

import pytest

from claude_sessions import checkpoints as c, lessons

SID = 'sess-1'
EDITED = '/work/a.txt'


def _history_fixture(tmp_path, suffixes):
    key = c._key(EDITED)
    sdir = tmp_path / 'file-history' / SID
    sdir.mkdir(parents=True)
    for suffix in suffixes:
        (sdir / f'{key}@v{suffix}').write_text(f'body {suffix}', encoding='utf-8')
    jsonl = tmp_path / 'session.jsonl'
    line = {'message': {'content': [
        {'type': 'tool_use', 'name': 'Write', 'input': {'file_path': EDITED}}]}}
    jsonl.write_text(json.dumps(line) + '\n', encoding='utf-8')
    return str(jsonl)


def test_every_listed_checkpoint_version_is_readable(tmp_path):
    jsonl = _history_fixture(tmp_path, ['01'])
    hist = c.history(SID, jsonl, str(tmp_path))
    for f in hist['files']:
        for ver in f['versions']:
            assert c.read_version(SID, f['path'], ver['v'], str(tmp_path)) is not None


def test_zero_padded_snapshot_is_not_listed_as_a_version(tmp_path):
    jsonl = _history_fixture(tmp_path, ['01', '2'])
    hist = c.history(SID, jsonl, str(tmp_path))
    assert [v['v'] for f in hist['files'] for v in f['versions']] == [2]


def _lesson_mem(last_used):
    return {'session_counter': 5, 'entities': [
        {'id': 'lesson:a:0', 'type': 'lesson', 'status': 'approved', 'last_used': last_used}]}


@pytest.mark.xfail(strict=True, reason=(
    "F9: memory_lessons_ttl given as the string '30' makes apply_decay compare int <= str "
    "and raise TypeError after the paid lesson calls have run"))
def test_string_ttl_does_not_crash_decay_and_uses_the_default(tmp_path):
    mem = _lesson_mem(last_used=4)
    removed = lessons.apply_decay(mem, settings={'memory_lessons_ttl': '30'})
    assert removed == 0
    assert len(mem['entities']) == 1


@pytest.mark.xfail(strict=True, reason=(
    "F9: memory_lessons_ttl 0 evicts an approved lesson last used one session ago; "
    "owner decision, see the owner question for F9"))
def test_zero_ttl_keeps_lesson_used_last_session(tmp_path):
    mem = _lesson_mem(last_used=4)
    removed = lessons.apply_decay(mem, settings={'memory_lessons_ttl': 0})
    assert removed == 0
