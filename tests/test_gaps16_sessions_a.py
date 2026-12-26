"""T-1521 · Close the test gaps in claude_sessions/sessions.py recent and
last-session store across accounts (load_recent_sessions, load_last_session,
save_last_session).

Source range: ``claude_sessions/sessions.py`` lines 565-637 at worktree tip
9df6af9c (card line numbers were at 96c7af15). Highest-risk branches first: the
cross-account merge and validity filter (they decide what a user can resume),
then the save path.

Candidate probes, not measured coverage:
 1. sessions.py:565-606  merge across the active store and every account, dedupe by sid,
                         newest first, stop at n -> test_recent_merges_accounts_dedupes_sid
 2. sessions.py:581-583  old single-dict store wrapped as one entry
                         -> test_recent_accepts_old_single_entry
 3. sessions.py:595-603  incomplete, stale-path and missing-transcript entries skipped
                         -> test_recent_skips_incomplete_and_stale
 4. sessions.py:594      entry without cfgdir gets config_dir; cfgdir key carried
                         -> test_recent_cfgdir_default
 5. sessions.py:579-582  unreadable or non-JSON store skipped -> test_recent_skips_corrupt_store
 6. sessions.py:583      shape probe: JSON number store treated as absent
                         -> test_recent_non_list_store_shape, test_recent_mixed_timestamp_entry_skipped,
                            test_recent_stale_dup_does_not_hide_valid
 7. sessions.py:609-612  load_last_session returns first valid or None
                         -> test_load_last_session_first_or_none
 8. sessions.py:615-635  newest first, dedupe by sid, five at most
                         -> test_save_last_session_newest_first_cap_five
 9. sessions.py:636-637  write failure swallowed -> test_save_last_session_swallows_write_error
10. sessions.py:629-634  non-dict entry skipped, valid entries kept
                         -> test_save_last_session_non_dict_entry_skipped
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config, sessions as s, store  # noqa: E402


@pytest.fixture
def env(monkeypatch, tmp_path):
    active = tmp_path / 'active'
    acct_a = tmp_path / 'acct-a'
    acct_b = tmp_path / 'acct-b'
    proj = tmp_path / 'proj'
    for d in (active, acct_a, acct_b, proj):
        d.mkdir()
    last = tmp_path / 'last-session.json'

    def project_folder(cfgdir, enc):
        return os.path.join(str(cfgdir), 'projects', enc)

    def transcript_path(folder, sid):
        return os.path.join(folder, sid + '.jsonl')

    monkeypatch.setattr(store, 'project_folder', project_folder)
    monkeypatch.setattr(store, 'transcript_path', transcript_path)
    monkeypatch.setattr(s, 'config_dir', str(active))
    monkeypatch.setattr(s, 'last_session_file', str(last))
    monkeypatch.setattr(config, 'all_config_dirs',
                        lambda: [('a', str(acct_a)), ('b', str(acct_b))])

    class Env:
        pass

    e = Env()
    e.active, e.acct_a, e.acct_b, e.proj, e.last = active, acct_a, acct_b, proj, last
    e.store_a = acct_a / 'projects' / 'last-session.json'
    e.store_b = acct_b / 'projects' / 'last-session.json'
    return e


def entry(env, sid, ts, cfgdir, **over):
    d = {'project_path': str(env.proj), 'encoded_name': 'enc-' + sid,
         'session_id': sid, 'timestamp': ts, 'cfgdir': str(cfgdir)}
    d.update(over)
    return d


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding='utf-8')


def touch(env, e):
    p = store.transcript_path(store.project_folder(e['cfgdir'], e['encoded_name']), e['session_id'])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8').close()


def sids(rows):
    return [r['session_id'] for r in rows]


def test_recent_merges_accounts_dedupes_sid(env):
    a1 = entry(env, 's1', 300, env.acct_a)
    a2 = entry(env, 's2', 200, env.acct_a)
    b3 = entry(env, 's3', 250, env.acct_b)
    dup = entry(env, 's1', 100, env.active)
    write(env.last, [dup])
    write(env.store_a, [a1, a2])
    write(env.store_b, [b3])
    for e in (a1, a2, b3, dup):
        touch(env, e)
    got = s.load_recent_sessions(5)
    assert sids(got) == ['s1', 's3', 's2']
    assert got[0]['cfgdir'] == str(env.acct_a)
    assert sids(s.load_recent_sessions(2)) == ['s1', 's3']


def test_recent_accepts_old_single_entry(env):
    old = entry(env, 'old', 50, env.active)
    write(env.last, old)
    touch(env, old)
    assert sids(s.load_recent_sessions(5)) == ['old']


def test_recent_skips_incomplete_and_stale(env):
    ok = entry(env, 'ok', 900, env.active)
    no_path = entry(env, 'nopath', 800, env.active, project_path='')
    no_enc = entry(env, 'noenc', 700, env.active, encoded_name='')
    no_sid = entry(env, '', 600, env.active)
    stale = entry(env, 'stale', 500, env.active, project_path=str(env.proj / 'gone'))
    no_file = entry(env, 'nofile', 400, env.active)
    write(env.last, [no_path, no_enc, no_sid, stale, no_file, ok])
    for e in (ok, stale):
        touch(env, e)
    assert sids(s.load_recent_sessions(5)) == ['ok']


def test_recent_cfgdir_default(env):
    bare = entry(env, 'bare', 10, env.active)
    del bare['cfgdir']
    explicit = entry(env, 'explicit', 20, env.acct_b)
    write(env.last, [bare, explicit])
    touch(env, dict(bare, cfgdir=str(env.active)))
    touch(env, explicit)
    got = {r['session_id']: r for r in s.load_recent_sessions(5)}
    assert got['bare']['cfgdir'] == str(env.active)
    assert got['explicit']['cfgdir'] == str(env.acct_b)


def test_recent_skips_corrupt_store(env):
    env.last.write_text('not json {', encoding='utf-8')
    good = entry(env, 'good', 5, env.acct_a)
    write(env.store_a, [good])
    touch(env, good)
    assert sids(s.load_recent_sessions(5)) == ['good']


def test_recent_non_list_store_shape(env):
    """A valid-JSON number is not a dict or list: the store is treated as absent."""
    env.last.write_text('5', encoding='utf-8')
    good = entry(env, 'good', 5, env.acct_a)
    write(env.store_a, [good])
    touch(env, good)
    assert sids(s.load_recent_sessions(5)) == ['good']


def test_recent_mixed_timestamp_entry_skipped(env):
    str_ts = entry(env, 'strts', 0, env.active, timestamp='900')
    ok = entry(env, 'ok', 100, env.active)
    write(env.last, [str_ts, ok])
    for e in (str_ts, ok):
        touch(env, e)
    assert sids(s.load_recent_sessions(5)) == ['ok']


def test_recent_stale_dup_does_not_hide_valid(env):
    stale = entry(env, 'same', 900, env.active, project_path=str(env.proj / 'gone'))
    valid = entry(env, 'same', 100, env.active)
    write(env.last, [stale, valid])
    touch(env, valid)
    assert sids(s.load_recent_sessions(5)) == ['same']


def test_load_last_session_first_or_none(env):
    assert s.load_last_session() is None
    stale = entry(env, 'stale', 900, env.active)
    ok = entry(env, 'ok', 100, env.active)
    write(env.last, [stale, ok])
    touch(env, ok)
    assert s.load_last_session()['session_id'] == 'ok'


def test_save_last_session_newest_first_cap_five(env):
    for sid in 'abcdef':
        s.save_last_session(str(env.proj), 'enc-' + sid, sid)
    saved = json.loads(env.last.read_text(encoding='utf-8'))
    assert sids(saved) == ['f', 'e', 'd', 'c', 'b']
    s.save_last_session(str(env.proj), 'enc-c', 'c')
    assert sids(json.loads(env.last.read_text(encoding='utf-8'))) == ['c', 'f', 'e', 'd', 'b']


def test_save_last_session_wraps_legacy_dict(env):
    write(env.last, entry(env, 'old', 1, env.active))
    s.save_last_session(str(env.proj), 'enc-new', 'new')
    assert sids(json.loads(env.last.read_text(encoding='utf-8'))) == ['new', 'old']


def test_save_last_session_swallows_write_error(env, monkeypatch):
    def boom(path, obj, indent=2, mode=None):
        raise OSError('disk full')

    monkeypatch.setattr(config, 'write_json_atomic', boom)
    assert s.save_last_session(str(env.proj), 'enc-x', 'x') is None
    assert not env.last.exists()


def test_save_last_session_non_dict_entry_skipped(env):
    write(env.last, ['junk', entry(env, 'kept', 1, env.active)])
    s.save_last_session(str(env.proj), 'enc-new', 'new')
    assert sids(json.loads(env.last.read_text(encoding='utf-8'))) == ['new', 'kept']
