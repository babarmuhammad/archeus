"""R52 T-2229 probes for Qwen findings F8-F12 (checkpoints, settings writers,
lessons, harnesses, repos).

Each strict xfail fails for the reason in its marker. When its fix lands the
marker is removed and the probe becomes a plain pin. Fixtures live in tmp_path
under a fake config dir; nothing reads an account home, a real settings file,
a real binary or the network.
"""

import json
import os

import pytest

from claude_sessions import checkpoints as c, config as _c, harnesses as h, lessons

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


def _launch_keys(monkeypatch, settings):
    monkeypatch.setattr(h, 'exe', lambda hid=None: None)
    monkeypatch.setattr(_c, 'load_settings', lambda: settings)
    return [r['key'] for r in h.launch_targets()]


def test_string_providers_disabled_hides_the_provider(monkeypatch):
    keys = _launch_keys(monkeypatch, {
        'providers': [{'id': 'ollama', 'name': 'Ollama'}],
        'providers_disabled': 'ollama',
    })
    assert 'provider:ollama' not in keys


def test_non_dict_provider_entry_does_not_break_the_picker(monkeypatch):
    keys = _launch_keys(monkeypatch, {
        'providers': ['junk', {'id': 'p1', 'name': 'A'}],
    })
    assert keys == ['claude', 'provider:p1']


def test_exe_found_under_a_profile_path_with_glob_characters(monkeypatch, tmp_path):
    from claude_sessions import proc
    profile = tmp_path / 'mab[dev]'
    binary = profile / '.local' / 'bin' / 'codex.exe'
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b'')
    monkeypatch.setattr(_c, '_USERPROFILE', str(profile))
    monkeypatch.setattr(_c, 'load_settings', lambda: {})
    monkeypatch.setattr(proc, 'which', lambda name: None)
    assert h.exe('codex') == os.path.normpath(str(binary))


def _lesson_entity(lid, status):
    return {'id': lid, 'name': 'first', 'type': 'lesson', 'summary': 'use tabs',
            'kind': 'convention', 'confidence': 0.5, 'status': status, 'sid': 's0',
            'sids': ['s0'], 'last_used': 0, 'repo': '', 'module': '(project)',
            'source_files': [], 'rank': 0}


@pytest.mark.xfail(strict=True, reason=(
    "F12: the scan holds the graph across its Claude calls, so an approval made in the "
    "review screen meanwhile is overwritten by the scan's next save"))
def test_approval_made_during_a_scan_survives_the_scans_next_save(monkeypatch, tmp_path):
    from claude_sessions import memory
    monkeypatch.setattr(_c, 'load_settings', lambda: {})
    project = str(tmp_path / 'proj')
    graph = memory._empty()
    graph['entities'].append(_lesson_entity('lesson:s0:0', 'pending'))
    memory.save_memory(project, None, graph)
    scan = memory.load_memory(project, None)
    lessons._set_status(project, None, 'lesson:s0:0', 'approved')
    lessons.merge_lessons(scan, [{'title': 'second', 'summary': 'use spaces',
                                  'kind': 'convention', 'confidence': 0.5, 'files': []}], 's1')
    memory.save_memory(project, None, scan)
    after = {e['id']: e.get('status') for e in memory.load_memory(project, None)['entities']}
    assert after['lesson:s0:0'] == 'approved'


@pytest.mark.xfail(strict=True, reason=(
    "F11: .git/HEAD is read as utf-8, so a byte order mark makes head_branch return '' "
    "and the repository shows as detached"))
def test_head_branch_survives_a_byte_order_mark(tmp_path):
    from claude_sessions import repos
    repo = tmp_path / 'repo'
    (repo / '.git').mkdir(parents=True)
    (repo / '.git' / 'HEAD').write_bytes(b'\xef\xbb\xbfref: refs/heads/main\n')
    assert repos.head_branch(str(repo)) == 'main'


@pytest.mark.xfail(strict=True, reason=(
    "F11: a .git file read as utf-8 keeps its byte order mark, so 'gitdir:' is not "
    "recognised and the linked worktree is not classified"))
def test_gitfile_with_byte_order_mark_resolves_its_gitdir(tmp_path):
    from claude_sessions import repos
    wt = tmp_path / 'wt'
    wt.mkdir()
    (wt / '.git').write_bytes(b'\xef\xbb\xbfgitdir: ../main/.git/worktrees/wt\n')
    assert repos._gitdir(str(wt)) == os.path.normpath(
        str(tmp_path / 'main' / '.git' / 'worktrees' / 'wt'))


@pytest.mark.xfail(strict=True, reason=(
    "F11: versions._clone_head reads .git/HEAD as utf-8, so a byte order mark is returned "
    "as part of the 12-character version string"))
def test_clone_head_survives_a_byte_order_mark(tmp_path):
    from claude_sessions import versions
    root = tmp_path / 'mkt'
    (root / '.git').mkdir(parents=True)
    (root / '.git' / 'HEAD').write_bytes(b'\xef\xbb\xbf' + b'a' * 40 + b'\n')
    assert versions._clone_head(str(root)) == 'a' * 12
