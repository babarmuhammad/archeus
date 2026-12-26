"""OWNER pins: each test states the behaviour the review asks for and is xfail(strict=True)
because the current behaviour is an owner decision (see the reason on each test).
A strict xfail flips to a failure once the owner rules and the fix lands, which forces
the pin to be updated in the same change.
"""

import itertools
import os
import time

import pytest

from claude_sessions import checkpoints, memory, workspace


@pytest.mark.xfail(strict=True, reason='OWNER (T-2441 F4): diff_versions reads both snapshots whole '
                                       'on a request handler; recommendation: cap at 400000 and say '
                                       '"truncated" in the diff. Pinned by test_diff_versions_sees_change_past_400000_chars')
def test_diff_versions_says_when_the_diff_is_truncated(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(checkpoints, '_sdir', lambda sid, cfgdir=None: str(tmp_path))
    key = checkpoints._key('big.txt')
    (tmp_path / f'{key}@v1').write_text('a' * 3_000_000 + 'X\n', encoding='utf-8')
    (tmp_path / f'{key}@v2').write_text('a' * 3_000_000 + 'Y\n', encoding='utf-8')
    assert 'truncated' in checkpoints.diff_versions('sid', 'big.txt', 1, 2)


@pytest.mark.xfail(strict=True, reason='OWNER (T-2443 F2): a file over the hash cap is keyed by '
                                       'size+mtime, so a touch-only change is reported as changed and '
                                       'costs a Claude call; recommendation: hash a bounded window or '
                                       'stream the hash, then drop the mtime from the token')
def test_touch_only_change_of_a_huge_file_is_not_a_change(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(workspace, '_HASH_CAP_BYTES', 10)     # every file counts as "huge"
    f = tmp_path / 'big.md'
    f.write_text('x' * 100, encoding='utf-8')
    units = [('repo', 'mod', [str(f)])]
    todo, _gone, cur = memory._changed_units(str(tmp_path), units, {'provenance': {}})
    rel = memory._rel(str(tmp_path), str(f))
    mem = {'provenance': {rel: {'sig': memory._file_sig(str(f)), 'hash': cur[rel]}}}
    st = os.stat(f)
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))   # touch, same bytes

    todo, _gone, _cur = memory._changed_units(str(tmp_path), units, mem)
    assert todo == []


@pytest.mark.xfail(strict=True, reason='OWNER (T-2443 F1): every refresh of a corrupt manifest copies '
                                       'it to a new nanosecond-named sidecar, so a failing save piles up '
                                       'copies; recommendation: name the sidecar by content hash so '
                                       'identical corrupt bytes keep one copy')
def test_repeated_refresh_of_a_corrupt_manifest_keeps_one_sidecar(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    project = tmp_path / 'project'
    (project / '.archeus').mkdir(parents=True)
    manifest = project / '.archeus' / workspace.MANIFEST_NAME
    manifest.write_text('{not json', encoding='utf-8')
    monkeypatch.setattr(workspace, '_gather_live', lambda *a, **k: {
        'repo': {}, 'file_hashes': {}, 'claude_md_files': [], 'sessions': []})
    monkeypatch.setattr(workspace, 'save_manifest', lambda *a, **k: False)   # the write keeps failing
    ticks = itertools.count(time.time_ns(), 1000)       # Windows' own clock can stand still between two
    monkeypatch.setattr(workspace.time, 'time_ns', lambda: next(ticks))

    for _ in range(2):
        workspace.update_manifest(str(project), None, 'test')

    sidecars = [p for p in os.listdir(project / '.archeus') if '.corrupt-' in p]
    assert len(sidecars) <= 1
