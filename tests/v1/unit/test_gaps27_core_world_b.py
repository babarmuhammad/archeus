"""T-2104 probes for archeus/core/world: inspection manifests, the digest's
drift fix across a cursor. Passing probes pin behaviour that is right today;
each strict xfail names the source line it is about. git is answered by a fake
and no process may start; the filesystem is tmp_path only. Probes already in
test_gaps27_core_world_a.py, test_gaps17/25 and test_gaps_core_world_*.py are
not repeated (the directory symlink walk, the requirements secret in a key=value
line, the `<2`/`>=2` operator blindness pinned by test_gaps20_world_drift_a.py,
and the status reason that is unscrubbed without homes pinned by
test_gaps_core_world_status.py g12).
"""

import json
import os
import subprocess

import pytest

from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.world import digest, inspection
from archeus.infra.db import Database
from claude_sessions import repos

SECRET = 'sk-' + 'ant-' + 'api03-' + 'A' * 24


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


def _proj(tmp_path, files, name='proj'):
    root = tmp_path / name
    root.mkdir(exist_ok=True)
    for rel, body in files.items():
        p = root.joinpath(*rel.split('/'))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding='utf-8', newline='\n')
    return str(root)


def _stored(obs, payload):
    return json.dumps([obs, payload], sort_keys=True)


# ── passing pins ────────────────────────────────────────────────────────────

def test_a_requirement_secret_in_its_spec_is_masked_and_the_name_stays(tmp_path):
    root = _proj(tmp_path, {'requirements.txt': 'flask==' + SECRET + '\n'})
    obs, payload = inspection.inspect(root)
    assert [d['name'] for d in payload['dependencies']] == ['flask']
    assert SECRET not in _stored(obs, payload)


# ── strict xfails: real source defects ──────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="inspection.py:192-193 package.json dependency specs are "
                   "stored as read (str(spec)), never redacted, so a key in a version reaches the "
                   "observation, the payload artifact and drift reasons; requirements specs pass "
                   "through redact() at inspection.py:157")
def test_a_secret_written_as_a_package_json_version_is_not_stored(tmp_path):
    root = _proj(tmp_path, {'package.json': json.dumps({'dependencies': {'left-pad': SECRET}})})
    obs, payload = inspection.inspect(root)
    assert SECRET not in _stored(obs, payload)


@pytest.mark.xfail(strict=True, reason="inspection.py:200-201 Cargo.toml dependency versions are "
                   "stored unredacted (only the requirements/pyproject spec at inspection.py:157 "
                   "is passed through redact())")
def test_a_secret_written_as_a_cargo_version_is_not_stored(tmp_path):
    root = _proj(tmp_path, {'Cargo.toml': '[package]\nname = "x"\n\n[dependencies]\n'
                                          'serde = "%s"\n' % SECRET})
    obs, payload = inspection.inspect(root)
    assert SECRET not in _stored(obs, payload)


@pytest.mark.xfail(strict=True, reason="inspection.py:157 the requirement NAME is normalised "
                   "and stored unredacted (redact() covers only the spec), so a bare key line in "
                   "a requirements file becomes a dependency name in the observation")
def test_a_bare_secret_line_in_requirements_is_not_stored_as_a_name(tmp_path):
    root = _proj(tmp_path, {'requirements.txt': SECRET + '==1.0\nflask==2.0\n'})
    obs, payload = inspection.inspect(root)
    assert SECRET.lower() not in _stored(obs, payload).lower()


@pytest.mark.xfail(strict=True, reason="inspection.py:180-184 _dependencies follows a manifest "
                   "symlink (os.path.isfile and open both follow it) and reads a file outside "
                   "the repository; its dependencies are then stored as this repository's")
def test_a_manifest_symlinked_from_outside_the_repository_is_not_read(tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'requirements.txt').write_text('outsidepkg==1.0\n', encoding='utf-8')
    root = _proj(tmp_path, {'app/main.py': 'x = 1\n'})
    try:
        os.symlink(str(outside / 'requirements.txt'), os.path.join(root, 'requirements.txt'))
    except OSError:
        pytest.skip('this platform will not create a file symlink here')
    _obs, payload = inspection.inspect(root)
    assert 'outsidepkg' not in [d['name'] for d in payload['dependencies']]


@pytest.fixture
def rdb():
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def who():
    return Ref('user_device', ids.new_id('principal'))


def _ev(who, type_, kind, eid, **payload):
    return new_event(type_, Ref(kind, eid), who, payload=payload)


def _arch(who, rid, frm, to):
    return _ev(who, 'architecture.state_changed', 'repository', rid, **{'from': frm, 'to': to})


def _seed(db, who, events):
    def cmd(tx, *, actor):
        for e in events:
            tx.append(e)
    db.writer.execute(cmd, {'actor': who})


@pytest.mark.xfail(strict=True, reason="digest.py:86-88 left_drift is remembered only inside one "
                   "read: a DRIFTED->STALE move the owner's cursor already passed leaves the "
                   "later STALE->CONSISTENT fix as `progressed` (digest.py:65-67), though the "
                   "module doc promises the eventual fix still surfaces as drift_cleared")
def test_a_fix_after_the_cursor_passed_its_drift_is_still_drift_cleared(rdb, who):
    rid = ids.new_id('repository')
    _seed(rdb, who, events=[_arch(who, rid, 'DRIFTED', 'STALE'),
                            _arch(who, rid, 'STALE', 'CONSISTENT')])
    with rdb.read() as conn:
        (g,) = digest.digest(conn, since=1)['groups']
    assert g['headline'] == 'drift_cleared'
