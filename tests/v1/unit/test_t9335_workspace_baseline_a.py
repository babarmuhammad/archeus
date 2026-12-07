"""T-3254: one failed `git rev-parse` writes an empty freshness baseline into the
manifest forever (review id: QWEN-REVIEW-T-9326-qwen.md finding 2).

The chain, as re-verified in this snapshot (int36 4d3bb543) of
`claude_sessions/workspace.py`:

* :95-105   `_git_head` folds "git could not answer" (`_git` returned None) into
            the same ('', '', '') it returns for a genuine non-repo.
* :115-116  `_sha256_file` maps an unreadable file to '' — same shape as empty.
* :490-494  `update_manifest` stores both observations into m['repo'] /
            m['file_hashes'] with no guard.
* :529-536  a baseline op then stamps head_at_gen='' and readme_hash='' into
            m['baseline'] and operations[op].
* :593-595  `_last_gen`'s own docstring names this failure class: a record that
            cannot show its evidence "would report `fresh` on no evidence at all".
* :644-645  the reader treats an empty baseline as "nothing to compare", so every
            commit is fresh forever after one transient git failure.
* :661      the honest not-a-repo branch the fix must keep reachable.

Probes 1, 2 and 5 are RED on the unfixed module (they pin the fix); 3 and 4 are
GREEN today and must stay green — they are the guards against a fix that simply
stops writing, or that turns "git says this is not a repo" into a permanently
remembered sha.

The rig (monkeypatched `w._gather_live` + the `_live(**over)` snapshot builder)
is copied from tests/test_gaps6_claude_sessions_workspace_b.py:162-176; the
`repos._git` fake follows tests/v1/unit/test_gaps27_cs_workspace_a.py:300-309.
"""

import copy
import hashlib
import os
import types

import pytest

import claude_sessions
from claude_sessions import claude_md
from claude_sessions import memory as memory_mod
from claude_sessions import repos
from claude_sessions import workspace as w

REAL_GATHER_LIVE = w._gather_live

SHA_A = 'a' * 40
SHA_C = 'c' * 40
SHA_MOVED = 'b' * 40
README_TEXT = '# the project readme\n'
HASH_A = hashlib.sha256(README_TEXT.encode('utf-8')).hexdigest()


def _live(**over):
    """A complete live snapshot as _gather_live would return it (shape copied
    from tests/test_gaps6_claude_sessions_workspace_b.py:162-176). repo_ready
    defaults True — a snapshot from before T-3254 that says nothing is a
    snapshot that answered."""
    live = {
        'repo': {'head_sha': SHA_A, 'head_short': SHA_A[:7], 'branch': 'main'},
        'file_hashes': {'README.md': {'exists': True, 'sha256': HASH_A}},
        'claude_md_files': [],
        'sessions': {'analyzed_count': 3, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp_live': [],
        'mcp_ready': True,
        'repo_ready': True,
        'claim_conflicts': None,
    }
    live.update(over)
    return live


def _unanswerable_live(**over):
    """The live read could not ask git at all: empty fields AND repo_ready=False."""
    return _live(repo={'head_sha': '', 'head_short': '', 'branch': ''},
                 file_hashes={'README.md': {'exists': True, 'sha256': ''}},
                 repo_ready=False, **over)


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A real project directory with README.md and CLAUDE.md on disk; refreshes
    drive the real load_manifest/save_manifest, only _gather_live is faked."""
    proj = tmp_path / 'project'
    proj.mkdir()
    (proj / 'README.md').write_text(README_TEXT, encoding='utf-8')
    (proj / 'CLAUDE.md').write_text('# claude\n', encoding='utf-8')
    monkeypatch.setattr(w._c, 'log',
                        types.SimpleNamespace(exception=lambda *a, **k: None))

    def refresh(live, op):
        monkeypatch.setattr(w, '_gather_live',
                            lambda p, f: copy.deepcopy(live))
        got = w.update_manifest(str(proj), None, op)
        assert got is not None, 'update_manifest failed under the fakes'
        return got

    return proj, refresh


def _states(checks):
    return {c['name']: c['state'] for c in checks}


def test_an_unanswerable_git_read_does_not_blank_the_recorded_repo(project):
    """RED today: a refresh whose live read could not ask git overwrites the
    stored repo record and the README hash with empties."""
    proj, refresh = project
    refresh(_live(), 'scaffold')

    got = refresh(_unanswerable_live(), 'memory')

    assert got['repo']['head_sha'] == SHA_A
    assert got['file_hashes']['README.md']['sha256'] == HASH_A
    # and the damage must not survive to the next reader either
    disk = w.load_manifest(str(proj), None)
    assert disk['repo']['head_sha'] == SHA_A
    assert disk['file_hashes']['README.md']['sha256'] == HASH_A


def test_an_unanswerable_read_does_not_arm_the_freshness_check_off(project,
                                                                    monkeypatch):
    """RED today: after one unanswerable baseline op the stored baseline is
    ('', '') and the real reader reports every moved HEAD as fresh forever."""
    proj, refresh = project
    first = refresh(_live(), 'scaffold')
    # the healthy baseline the first refresh stamps (shape pinned by
    # tests/test_gaps6_claude_sessions_workspace_b.py:399-401)
    assert first['baseline']['head_at_gen'] == SHA_A
    assert first['baseline']['readme_hash'] == HASH_A

    got = refresh(_unanswerable_live(), 'memory')

    assert got['baseline'] == {'head_at_gen': SHA_A, 'readme_hash': HASH_A,
                               'sessions_at_gen': 3, 'op': 'memory',
                               'last_run': got['baseline']['last_run']}
    assert got['operations']['memory']['head_at_gen'] == SHA_A
    assert got['operations']['memory']['readme_hash'] == HASH_A

    # the consequence the review named, through the REAL reader: once HEAD has
    # moved, the two checks that read the baseline must not report fresh.
    monkeypatch.setattr(w, '_gather_live', REAL_GATHER_LIVE)  # un-fake the rig
    md_path = str(proj / 'CLAUDE.md')
    monkeypatch.setattr(claude_md, 'resolve_memory_files',
                        lambda p: [('project', md_path, True, [])])
    monkeypatch.setattr(memory_mod, 'load_memory', lambda *a, **k: {})
    monkeypatch.setattr(w, '_global_md_paths', lambda: [])
    monkeypatch.setattr(claude_sessions, 'mcp',
                        types.SimpleNamespace(_mcp_ready=True, mcp_servers=[]),
                        raising=False)
    monkeypatch.setattr(w, '_git_head', lambda p: (SHA_MOVED, SHA_MOVED[:7], 'main'))
    _m, _live_facts, checks, _score, _safe = w.compute_status(str(proj), None)
    states = _states(checks)
    assert states['repo'] == 'stale', 'moved HEAD reported fresh on a blanked baseline'
    assert states['claude_md_fresh'] == 'stale'


def test_a_real_repo_still_records_what_git_said(project):
    """GREEN today, must stay green: with an answered read the second sha is
    recorded and the baseline moves to it — the guard against a fix that simply
    stops writing."""
    proj, refresh = project
    refresh(_live(), 'scaffold')

    got = refresh(_live(repo={'head_sha': SHA_C, 'head_short': SHA_C[:7],
                              'branch': 'main'}), 'memory')

    assert got['repo']['head_sha'] == SHA_C
    assert got['baseline']['head_at_gen'] == SHA_C
    assert got['baseline']['readme_hash'] == HASH_A
    assert got['operations']['memory']['head_at_gen'] == SHA_C


def test_a_directory_that_is_not_a_repo_still_records_no_repo(project):
    """GREEN today: git ANSWERED 'no HEAD' (the honest triple with
    repo_ready=True) — the empties are recorded, no stale SHA_A survives, and
    the reader takes the not-a-git-repo branch (workspace.py:661)."""
    proj, refresh = project
    refresh(_live(), 'scaffold')

    got = refresh(_live(repo={'head_sha': '', 'head_short': '', 'branch': ''}),
                  'memory')

    assert got['repo'] == {'head_sha': '', 'head_short': '', 'branch': ''}
    repo_checks = [c for c in got['validation']['checks'] if c['name'] == 'repo']
    assert repo_checks[0]['detail'] == 'not a git repo'
    assert repo_checks[0]['applicable'] is False


def test_git_head_tells_a_failed_command_apart_from_no_head(tmp_path, monkeypatch):
    """RED today: at the source of it all — _git answering None (git missing,
    the 15 s timeout, a failed command) must not collapse into the non-repo
    triple; _git answering '' must keep returning it (the pattern of
    tests/v1/unit/test_gaps27_cs_workspace_a.py:300-309)."""
    monkeypatch.setattr(repos, '_git', lambda args, cwd, timeout=15: None)
    assert w._git_head(str(tmp_path)) is None

    monkeypatch.setattr(repos, '_git', lambda args, cwd, timeout=15: '')
    assert w._git_head(str(tmp_path)) == ('', '', '')
