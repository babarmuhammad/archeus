"""T-1856 - gap probes for claude_sessions/workspace.py, branches no existing test pins.

Existing coverage this file does not repeat: tests/test_workspace.py,
tests/test_gaps6_claude_sessions_workspace_a.py and _b.py, tests/test_gaps13_workspace_a.py,
tests/test_gaps15_workspace_a.py, tests/test_gaps16_workspace_a.py, tests/test_gaps24_workspace_a.py.

Stored-record shape (load_manifest, _migrate, _last_gen, _evaluate):
 1. :202         a UTF-8 BOM plus CRLF line endings loads (utf-8-sig)
 2. :204-205     operations as a list is the _corrupt sentinel; status is unsafe
 3. :192,:206    schema_version as bool True is read as v1 and migrated
 4. :206-209,:467 schema_version 2.0 is _newer and update_manifest leaves the bytes alone
 5. :206,:467    schema_version "2" raises in the newer check, is read as _corrupt, and
                 update_manifest overwrites it (defect: the downgrade guard fails open)
 6. :655         sessions_at_gen NaN makes new sessions read as fresh (defect)
 7. :655         sessions_at_gen "3" raises TypeError in status (defect)
 8. :574-578     an operation record that is a string raises in _last_gen (defect)
 9. :578         last_run str and int in two baseline ops raise in max() (defect)
10. :495-498,:530-533 update over a string op record returns None, nothing raises

Unreadable state:
11. :200-212,:466-469,:527 a denied read followed by update_manifest overwrites the
                 manifest (defect: the _corrupt sentinel is popped and saved)
12. :556,:593-597 a denied read through compute_status changes no bytes and is unsafe

Paths (_candidate_paths, save_manifest, load_manifest):
13. :153-159,:196-213 a unicode, spaced path round-trips through save and load
14. :153-156    a '..' segment and a trailing separator address the same manifest
15. :153-159    a UNC project path builds the candidate joined, not normalised
16. :153-156,:196 a case-swapped path reads the same manifest only where the file system folds case
17. :225-227    a missing project folder takes the manifest in proj_folder and creates nothing
18. :225,:227,:530 a missing project and no folder: save returns False, update returns None

Launch options and git argv (update_manifest opts, _git_head):
19. :495-498    option-shaped, blank and None opts/choice values are stored verbatim
20. :97-101     _git_head passes the project path as cwd and each argv token in its own slot;
                 repos._git is faked, so no process starts

Names shown in the TUI and claim parsing:
21. :796,:812-815 a control character in the folder name is not echoed raw into the frame
22. :309-340    CRLF and a BOM in CLAUDE.md still produce the claim conflict

Seams: _gather_live is replaced by a fixed live snapshot, _global_md_paths returns [],
config.log is a recorder, repos._git and the TUI wait/render calls are faked. Every file
lives under tmp_path. No subprocess, no socket, no real home, no ~/.claude.
"""

import builtins
import errno
import json
import os
from pathlib import Path

import pytest

from claude_sessions import config as _c
from claude_sessions import diffview, health, render, ui, workspace
from claude_sessions import repos


class _QuietLog:
    def exception(self, *a, **k):
        pass


def _live(**over):
    base = {
        'repo': {'head_sha': '', 'head_short': '', 'branch': ''},
        'file_hashes': {},
        'claude_md_files': [],
        'sessions': {'analyzed_count': 0, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp_live': [],
        'mcp_ready': True,
        'claim_conflicts': None,
    }
    base.update(over)
    return base


@pytest.fixture(autouse=True)
def _stub_live(monkeypatch):
    monkeypatch.setattr(workspace, '_gather_live', lambda p, f: _live())
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    monkeypatch.setattr(_c, 'log', _QuietLog())


def _manifest_path(project):
    return workspace._candidate_paths(str(project), None)[0]


def _put(project, data):
    p = _manifest_path(project)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(data if isinstance(data, bytes) else data.encode('utf-8'))
    return p


def _read(path):
    return Path(path).read_bytes()


def _deny_read(monkeypatch, path):
    real = builtins.open

    def deny(file, *a, **k):
        if os.fspath(file) == path:
            raise PermissionError(errno.EACCES, 'synthetic denial', path)
        return real(file, *a, **k)
    monkeypatch.setattr(builtins, 'open', deny)


def _stored(**over):
    m = workspace._empty_manifest()
    m.update(over)
    return m


def _baseline(sessions_at_gen, head=''):
    return {'head_at_gen': head, 'readme_hash': '', 'sessions_at_gen': sessions_at_gen,
            'op': 'scaffold', 'last_run': '2026-11-01T00:00:00+00:00'}


def test_bom_and_crlf_manifest_loads(tmp_path):
    """workspace.py:202 opens with utf-8-sig, so a BOM and CRLF line endings both parse."""
    body = json.dumps(_stored(generated_at='2026-11-01T00:00:00+00:00'), indent=2)
    _put(tmp_path, b'\xef\xbb\xbf' + body.replace('\n', '\r\n').encode('utf-8'))
    got = workspace.load_manifest(str(tmp_path))
    assert not got.get('_corrupt')
    assert got['generated_at'] == '2026-11-01T00:00:00+00:00'


def test_operations_as_list_is_corrupt_and_status_is_unsafe(tmp_path):
    """workspace.py:204-205 rejects a non-dict operations value into the _corrupt sentinel;
    :593-597 and :697 turn that into an invalid manifest check and safe_to_launch False."""
    _put(tmp_path, json.dumps(_stored(operations=['scaffold'])))
    m, _live_, checks, _score, safe = workspace.compute_status(str(tmp_path))
    assert m.get('_corrupt') is True
    assert not safe
    assert [c['state'] for c in checks if c['name'] == 'manifest'] == ['invalid']


def test_schema_version_bool_true_is_read_as_v1_and_migrated(tmp_path):
    """workspace.py:206 compares True > 1, which is False, so the file is not _newer;
    :192 then stamps the current schema version."""
    _put(tmp_path, json.dumps({'schema_version': True}))
    got = workspace.load_manifest(str(tmp_path))
    assert not got.get('_corrupt') and not got.get('_newer')
    assert got['schema_version'] == workspace.SCHEMA_VERSION


def test_newer_float_schema_is_not_rewritten_by_update(tmp_path):
    """workspace.py:206-209 flags schema 2.0 as _newer and :467-468 returns None before
    any write, so the newer file's bytes are kept."""
    p = _put(tmp_path, json.dumps({'schema_version': 2.0, 'operations': {}}))
    before = _read(p)
    assert workspace.update_manifest(str(tmp_path), None, 'scaffold') is None
    assert _read(p) == before


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: workspace.py:206 and :467 - a string schema_version raises in the '
                          'newer check, is read as _corrupt, and update_manifest (which pops _corrupt) '
                          'overwrites the file, so the _newer guard fails open for non-int versions')
def test_string_schema_version_is_not_overwritten_by_update(tmp_path):
    p = _put(tmp_path, json.dumps({'schema_version': '2', 'operations': {}, 'note': 'keep'}))
    before = _read(p)
    workspace.update_manifest(str(tmp_path), None, 'scaffold')
    assert _read(p) == before


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: workspace.py:655 - NaN sessions_at_gen makes "5 > nan" False, so '
                          'new sessions read as fresh instead of stale')
def test_nan_sessions_baseline_does_not_report_fresh(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, '_gather_live',
                        lambda p, f: _live(sessions={'analyzed_count': 5, 'first_ts': 0,
                                                     'last_ts': 0, 'range_days': 0}))
    _put(tmp_path, json.dumps(_stored(baseline=_baseline(float('nan')),
                                      operations={'scaffold': {'last_run': 'x'}})))
    _m, _l, checks, _s, _safe = workspace.compute_status(str(tmp_path))
    assert [c['state'] for c in checks if c['name'] == 'sessions'] == ['stale']


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: workspace.py:655 - sessions_at_gen stored as "3" makes the int '
                          'comparison raise, so status crashes instead of reporting the baseline')
def test_string_sessions_baseline_does_not_crash_status(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, '_gather_live',
                        lambda p, f: _live(sessions={'analyzed_count': 5, 'first_ts': 0,
                                                     'last_ts': 0, 'range_days': 0}))
    _put(tmp_path, json.dumps(_stored(baseline=_baseline('3'))))
    workspace.compute_status(str(tmp_path))


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: workspace.py:575 - a string operation record calls .get() in '
                          '_last_gen, so status crashes instead of skipping the record')
def test_string_operation_record_does_not_crash_status(tmp_path):
    _put(tmp_path, json.dumps(_stored(operations={'scaffold': 'oops'})))
    workspace.compute_status(str(tmp_path))


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: workspace.py:578 - max() over last_run values of mixed type '
                          '(str and int) raises TypeError in _last_gen')
def test_mixed_type_last_run_does_not_crash_status(tmp_path):
    ops = {'scaffold': {'last_run': '2026-11-01T00:00:00+00:00', 'sessions_at_gen': 0},
           'memory': {'last_run': 5, 'sessions_at_gen': 0}}
    _put(tmp_path, json.dumps(_stored(operations=ops)))
    workspace.compute_status(str(tmp_path))


def test_update_over_string_operation_record_returns_none_and_keeps_file(tmp_path):
    """workspace.py:495 dict('oops') raises inside the best-effort block, :530-533 logs it and
    returns None, so the stored file is not replaced."""
    p = _put(tmp_path, json.dumps(_stored(operations={'scaffold': 'oops'})))
    before = _read(p)
    assert workspace.update_manifest(str(tmp_path), None, 'scaffold') is None
    assert _read(p) == before


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: workspace.py:200-212 turns a denied read into _corrupt, then '
                          ':466-469 pops the sentinel and :527 saves over the file, losing its history')
def test_unreadable_manifest_is_not_overwritten_by_update(tmp_path, monkeypatch):
    p = _put(tmp_path, json.dumps(_stored(operations={'scaffold': {'last_run': 'x'}})))
    before = _read(p)
    _deny_read(monkeypatch, _manifest_path(tmp_path))
    workspace.update_manifest(str(tmp_path), None, 'scaffold')
    assert _read(p) == before


def test_unreadable_manifest_is_unsafe_and_untouched_by_status(tmp_path, monkeypatch):
    """workspace.py:556 is read-only and :593-597 reports the denied read as invalid."""
    p = _put(tmp_path, json.dumps(_stored(operations={'scaffold': {'last_run': 'x'}})))
    before = _read(p)
    _deny_read(monkeypatch, _manifest_path(tmp_path))
    m, _l, checks, _s, safe = workspace.compute_status(str(tmp_path))
    assert m.get('_corrupt') is True and not safe
    assert [c['state'] for c in checks if c['name'] == 'manifest'] == ['invalid']
    assert _read(p) == before


def test_unicode_and_spaced_project_path_round_trips(tmp_path):
    """workspace.py:153-159 joins the path, :222-234 creates the folder and writes, and
    :196-213 reads it back under the same unicode, spaced name."""
    project = tmp_path / 'проект 1 é 空格'
    project.mkdir()
    assert workspace.save_manifest(str(project), _stored(generated_at='t'))
    got = workspace.load_manifest(str(project))
    assert not got.get('_corrupt') and got['generated_at'] == 't'


def test_dotdot_and_trailing_separator_address_one_manifest(tmp_path):
    """workspace.py:153-156 joins the raw string, so 'sub/..' and a trailing separator name
    the same file that the plain project path names."""
    project = tmp_path / 'proj'
    (project / 'sub').mkdir(parents=True)
    workspace.save_manifest(str(project), _stored(generated_at='same'))
    for variant in (str(project / 'sub' / '..'), str(project) + os.sep):
        assert workspace.load_manifest(variant)['generated_at'] == 'same'


def test_unc_project_path_builds_candidate_by_join(tmp_path):
    """workspace.py:153-159 joins a UNC path with os.path.join, not a normalised form."""
    unc = '\\\\server\\share\\proj'
    got = workspace._candidate_paths(unc, '\\\\server\\share\\folder')
    assert got == [os.path.join(unc, workspace.MANIFEST_DIR, workspace.MANIFEST_NAME),
                   os.path.join('\\\\server\\share\\folder', workspace.MANIFEST_DIR,
                                workspace.MANIFEST_NAME)]


def test_case_swapped_path_reads_same_manifest_only_where_case_folds(tmp_path):
    """workspace.py:153-156 and :196 pass the path through unchanged, so a case variant
    reads the file on a case-insensitive file system and finds nothing on a case-sensitive one."""
    project = tmp_path / 'CaseProj'
    project.mkdir()
    workspace.save_manifest(str(project), _stored(generated_at='cased'))
    alt = str(project).swapcase()
    got = workspace.load_manifest(alt)
    if os.path.isdir(alt):
        assert got['generated_at'] == 'cased'
    else:
        assert got['generated_at'] == '' and not got.get('_corrupt')


def test_missing_project_folder_writes_into_proj_folder_and_creates_nothing(tmp_path):
    """workspace.py:225-227 drops a missing project path, so :227-233 writes to the folder
    candidate and never recreates the project directory."""
    project = tmp_path / 'gone'
    folder = tmp_path / 'folder'
    folder.mkdir()
    assert workspace.save_manifest(str(project), _stored(generated_at='f'), str(folder))
    assert not project.exists()
    assert workspace.load_manifest(str(project), str(folder))['generated_at'] == 'f'


def test_missing_project_and_no_folder_saves_nothing(tmp_path):
    """workspace.py:225-227 leaves no candidate, :234 returns False, and :530 makes
    update_manifest return None; nothing is created under tmp_path."""
    project = tmp_path / 'gone'
    assert workspace.save_manifest(str(project), _stored()) is False
    assert workspace.update_manifest(str(project), None, 'scaffold') is None
    assert list(tmp_path.iterdir()) == []


def test_launch_opts_keep_option_shaped_and_blank_values_verbatim(tmp_path):
    """workspace.py:495-498 stores the caller's opts and choice exactly; an option-shaped
    string, a blank string and None each round-trip without being parsed."""
    opts = {'effort': '-p', 'model': ' ', 'perm': None}
    choice = '--model=opus  --dangerously-skip-permissions'
    workspace.update_manifest(str(tmp_path), None, 'launch', choice=choice, opts=opts)
    rec = workspace.load_manifest(str(tmp_path))['operations']['launch']
    assert rec['choice'] == choice
    assert rec['opts'] == opts


def test_git_head_passes_each_argv_token_and_cwd_exactly(tmp_path, monkeypatch):
    """workspace.py:97-101 calls repos._git with a literal argv list and the project path as
    cwd; a path with spaces and a leading dash stays in its own slot. The process start is faked."""
    calls = []

    def fake_git(args, cwd, timeout=15):
        calls.append((list(args), cwd))
        return 'abc1234\n' if args[0] == 'rev-parse' else 'main\n'
    monkeypatch.setattr(repos, '_git', fake_git)
    path = str(tmp_path / '-C spaced dir')
    assert workspace._git_head(path) == ('abc1234', 'abc1234'[:7], 'main')
    assert calls == [(['rev-parse', 'HEAD'], path), (['branch', '--show-current'], path)]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: workspace.py:796 - the folder basename reaches render.header '
                          'unsanitised; statusline.py:186 passes the same kind of name through render.clean')
def test_status_screen_header_does_not_echo_control_characters(tmp_path, monkeypatch):
    """workspace.py:796 takes the folder basename as the header crumb and :812-815 renders it;
    an ESC sequence in the name must not reach the frame as a live escape."""
    frames = []
    monkeypatch.setattr(render, 'render_frame', lambda frame: frames.append(list(frame)))
    monkeypatch.setattr(ui, 'wait_event', lambda: ('enter', None))
    monkeypatch.setattr(health, 'check_project', lambda *a, **k: [])
    monkeypatch.setattr(diffview, 'last_change', lambda *a, **k: None)
    project = str(tmp_path / 'pro\x1b[31mj')
    workspace.workspace_status_screen(project)
    assert frames
    assert not any('\x1b[31m' in line for line in frames[0])


def test_crlf_and_bom_claude_md_still_conflicts_with_graph(tmp_path):
    """workspace.py:330 and :339-340 read the manual half; the BOM and CRLF do not hide the
    29-versus-32 palettes claim from _claims."""
    md = '﻿# Project\r\n\r\nThe app ships 29 palettes today.\r\n'
    mem = {'entities': [{'summary': 'The app ships 32 palettes.'}]}
    assert workspace._claim_conflicts(md, mem) == [('palettes', 29, 32)]
