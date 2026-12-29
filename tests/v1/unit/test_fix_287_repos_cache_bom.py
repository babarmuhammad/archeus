"""T-3209: the repos cache is read with plain utf-8, so one BOM empties it and
forces a full re-scan every poll — read it as utf-8-sig (repos.py `_load_cache`).

A Notepad-saved `archeus-repostate.json` starts with EF BB BF; plain utf-8 hands
`json.load` a leading U+FEFF, the bare `except Exception` returns {}, the
statusline's temp+replace save rewrites the file emptied, and every 10 s poll
pays a full walk of every repo. The pin: a BOM-prefixed cache holding one
usable entry must still load that entry.

The config dir is isolated exactly as tests/test_gaps19_repos_a.py does, all
writes land under tmp_path, `repos._fields` is faked to raise so git can never
run, and `jsonstore.unreadable` is asserted only for the paths these tests
exercise.
"""

import json
import os
import time

from claude_sessions import config as cfg
from claude_sessions import jsonstore, repos


def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(cfg, 'config_dir', str(tmp_path / 'cfg'))
    os.makedirs(str(tmp_path / 'cfg'), exist_ok=True)

    def no_fields(*a, **k):
        raise AssertionError('git must not run here')
    monkeypatch.setattr(repos, '_fields', no_fields)


def _entry(tmp_path):
    # the `_usable` shape for the 'repos' part: numeric `at`, and paths in `list`
    return {'at': time.time(), 'list': [str(tmp_path / 'alpha')], 'dirty': 0}


def test_bom_prefixed_cache_still_loads_its_entries(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    key = os.path.abspath(repos._cache_file())
    entry = _entry(tmp_path)
    with open(repos._cache_file(), 'wb') as f:
        f.write(b'\xef\xbb\xbf' + json.dumps({'repos': {'alpha': entry}})
                .encode('utf-8'))
    # plain utf-8 here raises on the BOM, the bare except returns {}, and the
    # next save rewrites an emptied cache — a permanent miss, one full
    # re-scan of every repo per poll
    assert repos._load_cache()['repos'] == {'alpha': entry}
    assert key not in jsonstore.unreadable


def test_missing_cache_returns_empty(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    key = os.path.abspath(repos._cache_file())
    assert repos._load_cache() == {}
    assert key not in jsonstore.unreadable


def test_corrupt_bytes_still_return_empty_bom_fix_or_not(tmp_path, monkeypatch):
    # the BOM fix must not turn genuine corruption into a load
    _isolate(monkeypatch, tmp_path)
    key = os.path.abspath(repos._cache_file())
    for junk in (b'\xef\xbb\xbf{"repos": {"alpha": {',       # BOM + truncated
                 b'\xef\xbb\xbfnot json at all\n'):           # BOM + garbage
        with open(repos._cache_file(), 'wb') as f:
            f.write(junk)
        assert repos._load_cache() == {}
    # the quarantine moved the file aside, so this path is not "unreadable"
    assert key not in jsonstore.unreadable


def test_save_cache_round_trips_through_load(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    entry = _entry(tmp_path)
    repos._save_cache({'repos': {'alpha': entry}})
    with open(repos._cache_file(), encoding='utf-8') as f:
        on_disk = json.load(f)
    assert on_disk['repos'] == {'alpha': entry}
    assert repos._load_cache()['repos'] == {'alpha': entry}
