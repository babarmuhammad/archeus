"""T-1926 probes for archeus/core/world: digest, drift, inspection, status, worker.

Passing probes pin edge behaviour that is right today. Each strict xfail names
the source line it is about. git is answered by a fake and every OS call that
could spawn a process is guarded; the filesystem is tmp_path only.
"""

import hashlib
import json
import os
import subprocess
import types
from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.application import world as app_world
from archeus.core.world import drift, inspection, worker
from claude_sessions import repos

SECRET = 'sk-ant-api03-' + 'A' * 24


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))

    def git(args, cwd, timeout=None):
        return '' if list(args)[0] == 'status' else None
    monkeypatch.setattr(repos, '_git', git)

    def no_process(*a, **k):
        raise AssertionError('a world test spawned a process')
    monkeypatch.setattr(subprocess, 'Popen', no_process)
    monkeypatch.setattr(subprocess, 'run', no_process)


def _proj(tmp_path, files=None, name='proj'):
    root = tmp_path / name
    root.mkdir(exist_ok=True)
    for rel, body in (files or {}).items():
        p = root.joinpath(*rel.split('/'))
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(body, bytes):
            p.write_bytes(body)
        else:
            p.write_text(body, encoding='utf-8', newline='\n')
    return str(root)


# ── inspection: missing, empty, non-git, binary, many ───────────────────────

def test_an_empty_folder_inspects_to_an_empty_complete_observation(tmp_path):
    root = _proj(tmp_path)
    obs, payload = inspection.inspect(root)
    assert payload['files'] == [] and payload['edges'] == [] and payload['dependencies'] == []
    assert payload['truncated'] is False and payload['nested'] == []
    assert obs['complete'] is True and obs['dirty'] is False
    assert obs['languages'] == [] and obs['frameworks'] == [] and obs['notes'] == []


def test_a_folder_that_is_gone_is_repository_missing_for_both_reads(tmp_path):
    gone = str(tmp_path / 'gone')
    with pytest.raises(inspection.Unreadable) as inspected:
        inspection.inspect(gone)
    assert inspected.value.reason == 'repository_missing'
    with pytest.raises(inspection.Unreadable) as head:
        inspection.head_revision(gone)
    assert head.value.reason == 'repository_missing'


def test_a_non_git_folder_has_no_head_but_still_inspects(tmp_path):
    root = _proj(tmp_path, {'app/main.py': 'x = 1\n'})
    with pytest.raises(inspection.Unreadable) as head:
        inspection.head_revision(root)
    assert head.value.reason == 'head_unresolvable'
    _obs, payload = inspection.inspect(root)
    assert payload['files'] == ['app/main.py']


def test_a_non_utf8_manifest_keeps_its_readable_lines(tmp_path):
    root = _proj(tmp_path, {'requirements.txt': b'flask==2.0\n\xff\xfe\x80bad line\nrequests>=2\n'})
    obs, _payload = inspection.inspect(root)
    assert [d['name'] for d in obs['dependencies']] == ['flask', 'requests']
    assert obs['notes'] == []


def test_a_secret_in_a_source_file_is_not_digested(tmp_path):
    root = _proj(tmp_path, {'app/config.py': 'API_KEY = "%s"\nimport os\n' % SECRET})
    obs, payload = inspection.inspect(root)
    assert SECRET not in json.dumps([obs, payload], sort_keys=True)


def test_a_symlinked_directory_outside_the_project_is_not_walked(tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'secret.py').write_text('x = 1\n', encoding='utf-8')
    root = _proj(tmp_path, {'app/core.py': 'y = 2\n'})
    try:
        os.symlink(str(outside), os.path.join(root, 'linked'), target_is_directory=True)
    except OSError:
        pytest.skip('this platform will not create a directory symlink here')
    _obs, payload = inspection.inspect(root)
    assert payload['files'] == ['app/core.py']


def test_a_tree_of_three_hundred_files_is_observed_whole(tmp_path):
    files = {'pkg/m%03d.py' % i: 'v = %d\n' % i for i in range(300)}
    root = _proj(tmp_path, files)
    obs, payload = inspection.inspect(root)
    assert len(payload['files']) == 300
    assert payload['truncated'] is False and obs['complete'] is True
    assert obs['languages'] == [['Python', 300]]


# ── inspection: no git, no file contents, no fixtures ───────────────────────

def test_a_url_requirement_line_is_not_a_dependency():
    assert inspection._requirement('https://example.org/pkg-1.0.whl', 'requirements.txt') is None
    assert inspection._requirement('-r other.txt', 'requirements.txt') is None


# ── drift: identical and empty snapshots ────────────────────────────────────

def test_two_identical_snapshots_change_nothing():
    snap = {'files': ['a.py', 'b.py'],
            'dependencies': [{'name': 'flask', 'spec': '==2.0', 'manifest': 'requirements.txt'}]}
    assert inspection.diff(snap, snap) == {
        'files_added': 0, 'files_removed': 0, 'dependencies_added': [],
        'dependencies_removed': [], 'dependencies_changed': []}
    obs = {'test_commands': ['python -m pytest'], 'build_commands': [], 'agent_config': [],
           'frameworks': []}
    assert 'changed' not in inspection.diff(snap, snap, obs, dict(obs))
    assert inspection.models_added(snap, snap) == []


def test_two_empty_snapshots_change_nothing_and_a_first_one_has_no_diff():
    empty = {'files': [], 'dependencies': []}
    assert inspection.diff(empty, empty) == {
        'files_added': 0, 'files_removed': 0, 'dependencies_added': [],
        'dependencies_removed': [], 'dependencies_changed': []}
    assert inspection.diff(None, empty) is None
    assert inspection.models_added(None, empty) == []


def test_no_constraints_have_the_token_of_an_empty_list_and_nothing_to_find():
    assert drift.token([]) == hashlib.sha256(b'[]').hexdigest()
    empty = {'files': [], 'edges': [], 'dependencies': [], 'truncated': False}
    assert drift.evaluate(empty, []) == []
    assert drift.violated([]) is False


# ── worker: due-ness on odd clocks and stored times ─────────────────────────

NOW = datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)


def _failed(attempts, failed_at, failure='error: boom'):
    row = types.SimpleNamespace(attempts=attempts, failure=failure, failed_at=failed_at)
    return types.SimpleNamespace(entity=row)


def _due(failed):
    return worker.World(None, actor='probe', clock=lambda: NOW.timestamp())._due(failed)


def test_a_failure_stamped_in_the_future_is_not_due_yet():
    assert _due(_failed(1, (NOW + timedelta(hours=1)).isoformat())) is False


def test_a_failure_stamped_long_ago_is_due():
    assert _due(_failed(1, (NOW - timedelta(days=400)).isoformat())) is True


def test_an_exhausted_failure_is_never_due_even_long_ago():
    assert _due(_failed(app_world.MAX_ATTEMPTS,(NOW - timedelta(days=400)).isoformat())) is False


def test_an_uncounted_failure_is_due_at_once_whatever_its_stamp():
    future = (NOW + timedelta(hours=1)).isoformat()
    assert _due(_failed(1, future, failure='revision_moved_during')) is True


def test_a_z_suffixed_stamp_and_an_offset_stamp_are_the_same_instant():
    assert worker._epoch('2026-11-15T12:00:00Z') == worker._epoch('2026-11-15T12:00:00+00:00')


# ── strict xfails: real source defects ──────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/world/inspection.py:151 `_requirement` keeps the whole tail of a requirements "
    "line as the spec, unredacted, so an sk-ant key in a manifest is stored in the inspection row "
    "and its payload artifact; core/redact.py exists for this and other digested text uses it"))
def test_a_secret_in_a_manifest_is_not_stored_in_the_digest(tmp_path):
    root = _proj(tmp_path, {'requirements.txt': 'ANTHROPIC_API_KEY=%s\nflask==2.0\n' % SECRET})
    obs, payload = inspection.inspect(root)
    assert SECRET not in json.dumps([obs, payload], sort_keys=True)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/world/worker.py:37 `BACKOFF_S * 2 ** (attempts - 1)` raises OverflowError from "
    "attempts 1025 on instead of returning the documented cap (latent: _due stops at MAX_ATTEMPTS)"))
def test_backoff_caps_even_for_a_count_too_large_for_a_float():
    assert worker.backoff(2000) == worker.BACKOFF_MAX_S


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/world/inspection.py:299 `dep` keys dependencies by (manifest, name) in a dict, "
    "so two lines for one package (an environment-marker split) collapse to the last one and a "
    "change to the first is not named"))
def test_a_change_to_one_of_two_marker_split_lines_is_named():
    before = {'files': [], 'dependencies': [
        {'name': 'pywin32', 'spec': '>=305', 'manifest': 'requirements.txt'},
        {'name': 'pywin32', 'spec': '>=306', 'manifest': 'requirements.txt'}]}
    after = {'files': [], 'dependencies': [
        {'name': 'pywin32', 'spec': '>=307', 'manifest': 'requirements.txt'},
        {'name': 'pywin32', 'spec': '>=306', 'manifest': 'requirements.txt'}]}
    assert inspection.diff(before, after)['dependencies_changed'] == ['pywin32']


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/world/inspection.py:132 and :144-151: a Windows drive path such as "
    "C:\\wheels\\pkg.whl matches _REQ_NAME as the package 'c' with spec ':\\wheels\\...', while "
    "URL lines are skipped by the same function"))
def test_a_local_drive_path_line_is_not_a_dependency():
    assert inspection._requirement('C:\\wheels\\pkg-1.0-py3-none-any.whl', 'requirements.txt') is None
