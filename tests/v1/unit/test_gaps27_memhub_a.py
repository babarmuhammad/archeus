"""Gap probes for claude_sessions/memhub.py (T-1812).

Probes the branches no existing memhub test pins: _newest over empty, missing,
reordered and duplicate paths (memhub.py:18-27); last_written reading only the
project's own rules folder, skipping directories, keeping an mtime of exactly zero
(memhub.py:50-72) and taking the newest snapshot across roots (memhub.py:57-70);
the boolean guard on the per-project flag setters, which set_prompt_hook and
set_worklog enforce (memhub.py:231-232, 245-246) and set_auto_memory and
set_memory_rules do not (memhub.py:260, 280); and a null per-project entry in
settings (memhub.py:236, 250, 295). Seams: config.load_settings and save_settings on
an in-memory dict, or config.settings_file on a tmp file for the null case,
hooks.across_accounts recorded, memory, recall, diffview, workspace and worklog
lookups faked, every path under tmp_path. memhub.py reads no file as text, so BOM
and CRLF do not apply here.
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from claude_sessions import config, diffview, hooks, memhub, memory, recall, workspace, worklog


@pytest.fixture
def world(monkeypatch, tmp_path):
    settings = {'project_defaults': {}, 'memory_rules': True, 'memory_prompt_hook': False}
    monkeypatch.setattr(config, 'load_settings', lambda: settings)
    monkeypatch.setattr(config, 'save_settings', lambda s: settings.update(s))
    monkeypatch.setattr(diffview, '_candidate_dirs', lambda p, f: [])
    monkeypatch.setattr(workspace, '_candidate_paths', lambda p, f: [])
    monkeypatch.setattr(memory, '_mem_dirs', lambda p, f: [])
    monkeypatch.setattr(recall, 'hits_log_path', lambda p, f: str(tmp_path / 'hits.log'))
    monkeypatch.setattr(memory, 'dirty_log_path', lambda p: str(tmp_path / 'dirty.log'))
    monkeypatch.setattr(worklog, 'worklog_path', lambda p: str(tmp_path / 'worklog.json'))
    return settings


def _stamp(path, mtime):
    path.write_text('x', encoding='utf-8')
    os.utime(path, (mtime, mtime))
    return str(path)


def test_newest_picks_the_latest_mtime_in_any_order(tmp_path):
    """memhub.py:18-27 keeps the running maximum, so input order must not matter."""
    a = _stamp(tmp_path / 'a', 5)
    b = _stamp(tmp_path / 'b', 9)
    c = _stamp(tmp_path / 'c', 2)

    assert memhub._newest([a, b, c]) == 9
    assert memhub._newest([c, b, a]) == 9


def test_newest_is_none_for_no_paths_or_only_missing_ones(tmp_path):
    """memhub.py:19-21 and 22-24: an OSError skips the path, so nothing found is None."""
    assert memhub._newest([]) is None
    assert memhub._newest([str(tmp_path / 'gone'), '']) is None


def test_newest_of_one_path_repeated_is_that_mtime(tmp_path):
    """memhub.py:25-26 accepts the same path several times without changing the answer."""
    f = _stamp(tmp_path / 'f', 42)

    assert memhub._newest([f, f, f]) == 42


def test_last_written_reads_only_the_project_rules_folder(world, tmp_path):
    """memhub.py:50 builds the rules path from project_path alone; proj_folder rules
    are not the project's rule files and must not date the rules row."""
    proj_rules = tmp_path / 'proj' / '.claude' / 'rules'
    folder_rules = tmp_path / 'folder' / '.claude' / 'rules'
    proj_rules.mkdir(parents=True)
    folder_rules.mkdir(parents=True)
    _stamp(folder_rules / 'archeus-mem-x.md', 7_000_000)

    out = memhub.last_written(str(tmp_path / 'proj'), str(tmp_path / 'folder'))

    assert 'rules' not in out


def test_last_written_without_a_rules_folder_names_no_rules(world, tmp_path):
    """memhub.py:51-55: a missing rules folder is an OSError, which yields an empty list."""
    (tmp_path / 'proj').mkdir()

    out = memhub.last_written(str(tmp_path / 'proj'), None)

    assert 'rules' not in out


@pytest.mark.xfail(strict=True, raises=AssertionError,
                          reason='defect: claude_sessions/memhub.py:52-53 lists any archeus-mem-* name, directories included, against the one-file premise at memhub.py:41-43')
def test_last_written_does_not_date_the_rules_row_off_a_directory(world, tmp_path):
    """memhub.py:41-43 says a row is dated only when the artifact is exactly one file;
    memhub.py:52-53 keeps any archeus-mem-* name, so a directory of that name dates it."""
    rules = tmp_path / 'proj' / '.claude' / 'rules'
    (rules / 'archeus-mem-folder').mkdir(parents=True)

    out = memhub.last_written(str(tmp_path / 'proj'), None)

    assert 'rules' not in out


@pytest.mark.xfail(strict=True, raises=AssertionError,
                          reason='defect: claude_sessions/memhub.py:72 `if v` drops a valid epoch-zero mtime')
def test_last_written_keeps_a_rule_file_whose_mtime_is_exactly_zero(world, tmp_path):
    """memhub.py:72 filters with `if v`, which drops a legitimate epoch-zero mtime (0.0)
    the same way it drops None for a missing artifact."""
    rules = tmp_path / 'proj' / '.claude' / 'rules'
    rules.mkdir(parents=True)
    _stamp(rules / 'archeus-mem-r.md', 0)

    out = memhub.last_written(str(tmp_path / 'proj'), None)

    assert out.get('rules') == 0


def test_last_written_snapshot_is_newest_across_duplicate_roots(world, monkeypatch, tmp_path):
    """memhub.py:57-70 gathers snapshot entries from every root; a root listed twice
    must not change the newest mtime (memhub.py:70 via _newest)."""
    d1 = tmp_path / 'snap1'
    d2 = tmp_path / 'snap2'
    d1.mkdir()
    d2.mkdir()
    _stamp(d1 / 'a.snap', 3)
    _stamp(d2 / 'b.snap', 7)
    monkeypatch.setattr(diffview, '_candidate_dirs', lambda p, f: [str(d1), str(d1), str(d2)])

    out = memhub.last_written(str(tmp_path / 'proj'), None)

    assert out['snapshots'] == 7


def test_last_written_leaves_the_snapshot_row_out_when_no_snapshot_dir_exists(world, monkeypatch, tmp_path):
    """memhub.py:58-61 swallows the listdir OSError and memhub.py:70 then drops the
    empty None, so a project with no snapshots has no snapshots row."""
    monkeypatch.setattr(diffview, '_candidate_dirs', lambda p, f: [str(tmp_path / 'absent')])

    out = memhub.last_written(str(tmp_path / 'proj'), None)

    assert 'snapshots' not in out


@pytest.mark.parametrize('setter, value', [
    (memhub.set_prompt_hook, 0),
    (memhub.set_prompt_hook, 'true'),
    (memhub.set_worklog, 0),
    (memhub.set_worklog, 'true'),
])
def test_prompt_and_worklog_setters_refuse_a_non_bool_and_save_nothing(setter, value, world, monkeypatch):
    """memhub.py:231-232 and 245-246 raise before any install or save, for every non-bool."""
    installed = []
    monkeypatch.setattr(hooks, 'across_accounts', installed.append)

    with pytest.raises(ValueError):
        setter('enc', value)

    assert world['project_defaults'] == {}
    assert installed == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                          reason="defect: claude_sessions/memhub.py:280 bool(on) stores 'false' as True; siblings refuse non-bools at memhub.py:231-232 and 245-246")
def test_auto_memory_flag_refuses_a_string_instead_of_storing_it_as_true(world):
    """memhub.py:280 coerces with bool(on), so the string 'false' is stored as True and
    the background scheduler starts. The sibling setters refuse non-bools
    (memhub.py:231-232, 245-246), so the premise is that this one should too."""
    try:
        stored = memhub.set_auto_memory('enc', 'false')
    except ValueError:
        return

    assert stored is False
    assert world['project_defaults']['enc']['auto_memory'] is False


@pytest.mark.xfail(strict=True, raises=AssertionError,
                          reason="defect: claude_sessions/memhub.py:260 bool(on) stores 'false' as True; siblings refuse non-bools at memhub.py:231-232 and 245-246")
def test_memory_rules_flag_refuses_a_string_instead_of_storing_it_as_true(world):
    """memhub.py:260 coerces with bool(on): the string 'false' turns path-scoped rules
    on, while the sibling flag setters refuse non-bools (memhub.py:231-232, 245-246)."""
    try:
        result = memhub.set_memory_rules('false')
    except ValueError:
        return

    assert result is False
    assert world['memory_rules'] is False


@pytest.mark.xfail(strict=True, raises=TypeError,
                          reason='defect: claude_sessions/memhub.py:236 indexes a null per-project entry; read paths at memhub.py:84 and 295 use `or {}`')
def test_prompt_hook_setter_replaces_a_null_project_entry(world):
    """memhub.py:84 and 295 read a null per-project entry as absent (`or {}`), but
    memhub.py:236 does setdefault(enc, {}) and then indexes the result, which is None
    for a null entry, so the write raises instead of replacing it."""
    world['project_defaults'] = {'enc': None}

    memhub.set_prompt_hook('enc', False)

    assert world['project_defaults']['enc'] == {'memory_hook': False}


@pytest.mark.xfail(strict=True, raises=AttributeError,
                          reason='defect: claude_sessions/memhub.py:250 chains setdefault on a null project_defaults loaded by config.py:450-455')
def test_worklog_setter_survives_a_null_project_defaults_in_the_settings_file(monkeypatch, tmp_path):
    """memhub.py:250 calls setdefault('project_defaults', {}) on a loaded settings dict.
    A settings.json holding "project_defaults": null loads through config.load_settings
    (config.py:450-455 only normalises a dict), so setdefault returns None and the
    chained setdefault raises AttributeError. memhub.py:295 reads the same key with
    `or {}`, which shows the null case is meant to be handled."""
    path = tmp_path / 'archeus.json'
    path.write_text(json.dumps({'project_defaults': None}), encoding='utf-8')
    saved = []
    monkeypatch.setattr(config, 'settings_file', str(path))
    monkeypatch.setattr(config, 'save_settings', saved.append)
    monkeypatch.setattr(hooks, 'across_accounts', lambda fn: None)

    memhub.set_worklog('enc', False)

    assert saved and saved[-1]['project_defaults']['enc']['worklog'] is False
