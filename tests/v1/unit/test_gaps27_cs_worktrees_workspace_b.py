"""T-2019 (phase P20, round 2): claude_sessions/worktrees.py, checkpoints.py,
workspace.py, clientstate.py and cluster_spec.py probes that the round-1 files
(test_gaps27_cs_worktrees_a, _checkpoints_a, _workspace_a, _clientstate_a,
_cluster_spec_a, _checkpoint_handoff_a) and the older gaps files do not pin.

Strict xfails, each checked against the source path and against tests/ before it
was kept (no existing test pins the current behaviour on purpose):

  1. worktrees.py:129-133  `_changed_files` does not unquote git's C-quoted names
  2. worktrees.py:113-114  `_dirty_files` splits every RC line on ' -> ', so a
                           literal arrow inside a rename's name is cut in three
  3. workspace.py:217      a NaN schema_version passes the "cannot compare" guard
  4. workspace.py:844      the TUI status screen raises on a non-object operation record
  5. clientstate.py:203-212 `_age` raises ValueError on NaN, so usage_rollup raises
  6. clientstate.py:257    daemon_roster raises ValueError on a NaN updatedAt (same `_age`)
  7. clientstate.py:91-92  a NaN usageCount is kept as the count instead of read as 0
  8. checkpoints.py:46     `_key` encodes a lone surrogate with 'replace', so it
                           collides with a path that really holds '?'

Caveat for 5-7: Claude Code writes JSON with JSON.stringify, which never emits NaN;
these are robustness defects under hand-edited or corrupt input.

Pinned, reporting only (not xfailed):
  - tests/test_plugins_worktrees.py:540 expects board() to report dirty 0 when
    `git status` cannot be read (worktrees.py:236 `len(files or ())`), not None.
    That is a swallowed failure shown as clean; the pin is deliberate by its name.
  - tests/test_gaps6_claude_sessions_worktrees_a.py:117 expects diff() == '' on failure.
  - tests/test_gaps24_cluster_spec_a.py:37-42 expects lod_for(NaN) to return a shell key.
  - tests/v1/unit/test_gaps27_cs_workspace_a.py:142-160 pin bool, 2.0 and '2' schema versions.

Everything runs on tmp_path with faked git output; no process is launched.
"""

import json
import math
import os

import pytest

from claude_sessions import checkpoints as c
from claude_sessions import clientstate as cs
from claude_sessions import worktrees as w
from claude_sessions import workspace as ws


# ── worktrees.py ─────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "worktrees.py:133 _changed_files returns git's C-quoted spelling of a name with a "
    "double quote; _unquote (worktrees.py:63) is applied to status lines only"))
def test_a_committed_change_to_a_quoted_name_is_listed_unquoted(monkeypatch):
    monkeypatch.setattr(w, '_git', lambda *a, **kw: '"a\\"b.txt"\nplain.py\n')
    assert w._changed_files('tree', 'a' * 40, []) == {'a"b.txt', 'plain.py'}


@pytest.mark.xfail(strict=True, reason=(
    "worktrees.py:114 a rename whose original name holds ' -> ' is split into three "
    "names; the comment at :112 says a literal arrow must not matter"))
def test_a_rename_from_a_name_with_a_literal_arrow_keeps_it_whole(monkeypatch):
    monkeypatch.setattr(w, '_git', lambda *a, **kw: 'R  x -> y.txt -> z.txt\n')
    assert w._dirty_files('tree') == ['x -> y.txt', 'z.txt']


def test_a_nul_in_the_worktree_path_is_refused_without_raising(tmp_path):
    path = os.path.join(str(tmp_path), 'wt\x00evil')
    assert w.remove(path) == (False, 'could not read the worktree state — nothing removed')


def test_a_nul_in_the_branch_is_refused_without_raising(tmp_path):
    ok, msg = w.merge_into_main(str(tmp_path), 'feat\x00x')
    assert ok is False and isinstance(msg, str)


# ── checkpoints.py ───────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "checkpoints.py:46 `_key` encodes with errors='replace', so a lone surrogate and a "
    "literal '?' produce the same key and one file's snapshot is read as the other's"))
def test_distinct_paths_never_share_a_snapshot_key():
    assert c._key('a\ud800') != c._key('a?')


# ── workspace.py ─────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "workspace.py:217 `version > SCHEMA_VERSION` is False for NaN, so a NaN "
    "schema_version is read as current and overwritten; the comment at :216 says an "
    "incomparable version is refused like a newer one"))
def test_a_nan_schema_version_is_refused_like_a_newer_one(tmp_path):
    p = ws._candidate_paths(str(tmp_path), None)[0]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('{"schema_version": NaN, "operations": {}}')
    got = ws.load_manifest(str(tmp_path))
    assert got.get('_newer') is True


@pytest.mark.xfail(strict=True, reason=(
    "workspace.py:844 workspace_status_screen calls o.get on every operation value, so "
    "one non-object record raises AttributeError; compute_status tolerates it (pinned in "
    "test_gaps27_cs_workspace_a.py:185) but the screen does not"))
def test_the_status_screen_survives_a_non_object_operation_record(tmp_path, monkeypatch):
    from claude_sessions import diffview, health, render, ui
    p = ws._candidate_paths(str(tmp_path), None)[0]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump({'schema_version': 1, 'operations': {'scaffold': 'oops'}, 'baseline': {}}, f)
    monkeypatch.setattr(ui, 'wait_event', lambda: ('esc', None))
    monkeypatch.setattr(render, 'render_frame', lambda frame: None)
    monkeypatch.setattr(health, 'check_project', lambda *a, **k: [])
    monkeypatch.setattr(diffview, 'last_change', lambda *a, **k: None)
    ws.workspace_status_screen(str(tmp_path))


# ── clientstate.py ───────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "clientstate.py:203-212 `_age` only rejects bool and non-numbers; NaN falls through "
    "and '%d' % nan raises ValueError, so usage_rollup raises on agentLastUsed NaN"))
def test_a_nan_agent_timestamp_is_blank_not_a_crash(tmp_path):
    (tmp_path / '.claude.json').write_text('{"agentLastUsed": {"c": NaN}}', encoding='utf-8')
    got = cs.usage_rollup(cfgdir=str(tmp_path))
    assert got['agents'] == [{'name': 'c', 'count': 0, 'last_used': ''}]


@pytest.mark.xfail(strict=True, reason=(
    "clientstate.py:257 daemon_roster passes a NaN updatedAt to the same `_age` "
    "(clientstate.py:203-212), which raises ValueError instead of reading as blank"))
def test_a_nan_roster_timestamp_is_blank_not_a_crash(tmp_path):
    (tmp_path / 'daemon').mkdir()
    (tmp_path / 'daemon' / 'roster.json').write_text(
        '{"workers": {}, "updatedAt": NaN}', encoding='utf-8')
    assert cs.daemon_roster(cfgdir=str(tmp_path))['updated'] == ''


@pytest.mark.xfail(strict=True, reason=(
    "clientstate.py:91-92 a NaN usageCount is a float, so it is kept as the row count; "
    "the non-numeric branch right below reads it as 0 (pinned in test_gaps27_clientstate_a.py:118)"))
def test_a_nan_usage_count_is_read_as_zero(tmp_path):
    (tmp_path / '.claude.json').write_text(
        '{"skillUsage": {"x": {"usageCount": NaN}}}', encoding='utf-8')
    [row] = cs.usage_rollup(cfgdir=str(tmp_path))['skills']
    assert math.isfinite(row['count'])
