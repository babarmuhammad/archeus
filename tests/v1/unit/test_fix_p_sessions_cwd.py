"""A session's cwd is validated before a session is registered or launched: it
must be an existing absolute directory, inside the project's roots when the
session names a project."""

import os

import pytest

from archeus.core.domain import entities, ids
from archeus.core.application import sessions as S
from archeus.core.sessions import service as SV
from archeus.infra.artifacts import store as artifacts

from .test_gaps_core_sessions_service import USER, Rig


@pytest.fixture
def rig(tmp_path, monkeypatch):
    work = tmp_path / 'work'
    work.mkdir()
    r = Rig(work)
    monkeypatch.setattr(SV, 'rows', r.rows)
    return r


def _project(rig, *roots):
    rig.rows.table[entities.Project] = {}
    return rig.rows.put(entities.Project(id=ids.new_id('project'),
                                         workspace_id=ids.GLOBAL_WORKSPACE, name='p',
                                         root_paths=tuple(str(r) for r in roots))).id


@pytest.mark.parametrize('operation', ['register', 'launch'])
@pytest.mark.parametrize('bad', ['work', '.', '', 'missing-dir'])
def test_a_relative_cwd_is_refused_and_nothing_is_written(rig, operation, bad):
    with pytest.raises(ValueError, match='not absolute'):
        getattr(rig.service, operation)(USER, harness_id='fake_a', cwd=bad)
    assert rig.names() == [] and rig.term.opened == []


def test_a_rootless_cwd_is_refused_on_windows(rig, monkeypatch):
    """ntpath.isabs('\\work') is True on 3.10 and False on 3.13; the cwd must name a drive.
    os.name is faked so the Windows rule runs on any host."""
    monkeypatch.setattr(os, 'name', 'nt')
    with pytest.raises(ValueError, match='not absolute'):
        rig.service.register(USER, harness_id='fake_a', cwd='\\work')
    assert rig.names() == [] and rig.term.opened == []


@pytest.mark.parametrize('operation', ['register', 'launch'])
def test_a_cwd_that_does_not_exist_or_is_a_file_is_refused(rig, tmp_path, operation):
    (tmp_path / 'a-file').write_text('x')
    for bad in (tmp_path / 'gone', tmp_path / 'a-file'):
        with pytest.raises(ValueError, match='not a directory'):
            getattr(rig.service, operation)(USER, harness_id='fake_a', cwd=str(bad))
    assert rig.names() == [] and rig.term.opened == []


def test_a_cwd_outside_the_projects_roots_is_refused(rig, tmp_path):
    root = tmp_path / 'root'
    (root / 'sub').mkdir(parents=True)
    (tmp_path / 'rootless').mkdir()
    pid = _project(rig, root)
    for ok in (root, root / 'sub'):
        rig.service.register(USER, harness_id='fake_a', cwd=str(ok), project_id=pid)
    for bad in (tmp_path, tmp_path / 'rootless', root / 'sub' / '..' / '..' / 'rootless'):
        with pytest.raises(ValueError, match='outside the project'):
            rig.service.register(USER, harness_id='fake_a', cwd=str(bad), project_id=pid)
    assert rig.names() == ['open_session'] * 2


def test_a_session_whose_project_is_gone_is_not_launched(rig):
    """The cwd is checked again at launch: a project that no longer holds it launches nothing."""
    pid = _project(rig, rig.cwd)
    s = rig.session(project_id=pid, launch_seq=1)
    rig.answer(S.launched, {'launch_error': 'project is unknown'})
    rig.rows.table[entities.Project] = {}
    out = rig.service._launch(s.id, None)
    assert out['launched'] is False and rig.term.opened == []


def test_a_delivery_dir_that_resolves_outside_the_workdir_is_refused(rig, monkeypatch):
    """`.archeus/sessions` resolving outside `.archeus` (a link): no copy, no launch.
    realpath is faked because this host cannot create symlinks."""
    pid = _project(rig, rig.cwd)
    s = rig.session(project_id=pid, launch_seq=1)
    link = os.path.normpath(os.path.join(rig.cwd, '.archeus', 'sessions'))
    outside = os.path.join(os.path.dirname(rig.cwd), 'outside')
    real = os.path.realpath
    monkeypatch.setattr(os.path, 'realpath', lambda p: outside
                        if os.path.normpath(p) == link else real(p))
    rig.answer(S.launched, {'launch_error': 'delivery refused'})
    out = rig.service._launch(s.id, artifacts.put(b'BRIEF'), 'the context')
    assert out['launched'] is False and rig.term.opened == []
    assert not os.path.exists(outside)


def test_a_workdir_that_is_itself_a_link_out_of_the_cwd_is_refused_before_anything_is_made(
        rig, monkeypatch):
    """`<cwd>/.archeus` resolving outside the cwd: root and delivery folder would both resolve
    outside and agree, so the namespace itself is checked first, before any helper creates
    it. realpath is faked because this host cannot create symlinks."""
    pid = _project(rig, rig.cwd)
    s = rig.session(project_id=pid, launch_seq=1)
    ns = os.path.normpath(os.path.join(rig.cwd, '.archeus'))
    outside = os.path.join(os.path.dirname(rig.cwd), 'outside')
    real = os.path.realpath

    def fake(p):
        n = os.path.normpath(p)
        return outside + n[len(ns):] if n == ns or n.startswith(ns + os.sep) else real(p)

    monkeypatch.setattr(os.path, 'realpath', fake)
    rig.answer(S.launched, {'launch_error': 'delivery refused'})
    out = rig.service._launch(s.id, artifacts.put(b'BRIEF'), 'the context')
    assert out['launched'] is False and rig.term.opened == []
    assert not os.path.exists(os.path.join(rig.cwd, '.archeus'))
