"""pv20-fyq1369 (triage-qwen-r64-1310 F1, F2, F4, F9; triage-qwen-r65-1340 gui_api F2, F3,
F4, F5c): a workspace file keeps its prior hash while git is down only while it is still a
regular file on disk, a falsy project_path keeps the prior hashes, and the GUI restart
hand-off refuses a second hand-off, never leaves a pending hold without a deadline, releases
the hold under _JOBS_LOCK and says a restart is staged. Fakes only: no restart, no update,
no network.
"""
import os
import threading
import time

import pytest

from claude_sessions import config as config_mod
from claude_sessions import gui_api
from claude_sessions import notify
from claude_sessions import versions as v
from claude_sessions import workspace as w

README_TEXT = '# the project readme\n'


@pytest.fixture
def git_down(monkeypatch):
    monkeypatch.setattr(w, '_git_head', lambda path: None)
    monkeypatch.setattr(w, '_has_git_entry', lambda path: True)


@pytest.fixture
def home(tmp_path, monkeypatch, git_down):
    archeus = tmp_path / 'archeus-home'
    claude = tmp_path / 'claude-config'
    archeus.mkdir()
    claude.mkdir()
    monkeypatch.setenv('ARCHEUS_HOME', str(archeus))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(claude))
    return tmp_path


def _readme_hash_after_first_run(proj):
    (proj / 'README.md').write_text(README_TEXT, encoding='utf-8')
    got = w.update_manifest(str(proj), None, 'scaffold')
    sha = got['file_hashes']['README.md']['sha256']
    assert sha
    return sha


def test_a_readme_replaced_by_a_directory_drops_its_prior_hash(home):
    proj = home / 'plain'
    proj.mkdir()
    before = _readme_hash_after_first_run(proj)
    (proj / 'README.md').unlink()
    (proj / 'README.md').mkdir()
    got = w.update_manifest(str(proj), None, 'memory')
    assert got['file_hashes']['README.md']['sha256'] == ''
    assert before


def test_a_readme_turned_into_a_dangling_link_drops_its_prior_hash(home):
    proj = home / 'plain'
    proj.mkdir()
    _readme_hash_after_first_run(proj)
    (proj / 'README.md').unlink()
    try:
        os.symlink(str(proj / 'nowhere.md'), str(proj / 'README.md'))
    except OSError:
        pytest.skip('symlinks need a privilege on this machine')
    got = w.update_manifest(str(proj), None, 'memory')
    assert got['file_hashes']['README.md']['sha256'] == ''


def test_a_readme_that_cannot_be_stat_ed_keeps_its_prior_hash(home, monkeypatch):
    proj = home / 'plain'
    proj.mkdir()
    before = _readme_hash_after_first_run(proj)
    real_lstat, real_stat = os.lstat, os.stat

    def denied_after(real):
        def wrapper(path, *a, **k):
            if str(path).endswith('README.md'):
                raise PermissionError(13, 'denied')
            return real(path, *a, **k)
        return wrapper

    monkeypatch.setattr(w.os, 'lstat', denied_after(real_lstat))
    monkeypatch.setattr(w.os, 'stat', denied_after(real_stat))
    got = w.update_manifest(str(proj), None, 'memory')
    assert got['file_hashes']['README.md']['sha256'] == before


def test_a_falsy_project_path_keeps_the_prior_file_hashes(home):
    proj = home / 'plain'
    proj.mkdir()
    before = _readme_hash_after_first_run(proj)
    got = w.update_manifest('', str(proj), 'memory')
    assert got is not None
    assert got['file_hashes']['README.md']['sha256'] == before


@pytest.mark.xfail(strict=True, reason='OWNER: a deleted README writes readme_hash "" and '
                   'the reader then calls it fresh forever. Pinned as intended by '
                   'test_fyq846_baseline_unmeasured.py::test_a_missing_readme_still_records_no_hash. '
                   'Recommend keeping the prior readme_hash, so the deletion reads stale')
def test_a_deleted_readme_does_not_erase_the_freshness_baseline(home):
    proj = home / 'plain'
    proj.mkdir()
    before = _readme_hash_after_first_run(proj)
    (proj / 'README.md').unlink()
    got = w.update_manifest(str(proj), None, 'memory')
    assert got['baseline']['readme_hash'] == before


# ── gui_api restart hand-off ─────────────────────────────────────────

@pytest.fixture
def restart_home(monkeypatch, tmp_path):
    monkeypatch.setattr(config_mod, 'config_dir', str(tmp_path / 'home'))
    monkeypatch.setattr(notify, 'job_finished', lambda *a, **k: None)
    monkeypatch.setattr(v, 'self_install_mode', lambda: 'pip')
    monkeypatch.setattr(v, 'self_installed', lambda: '1.6.0')
    monkeypatch.setattr(gui_api, '_RESTART_PENDING', 0.0)
    monkeypatch.setattr(gui_api, '_RESTART_HANDED_OFF', False, raising=False)
    return tmp_path / 'home'


def _wait(jid):
    for _ in range(1000):
        job = gui_api._job(jid)
        if job['status'] not in ('running', 'awaiting'):
            return job
        time.sleep(0.01)
    raise AssertionError('the archeus_update job did not finish')


def _restart(**kw):
    return gui_api.api_job_start({}, {'kind': 'archeus_update', 'restart': True})['job']


def test_a_second_restart_hand_off_is_refused_after_the_hold_has_passed(restart_home, monkeypatch):
    calls = []
    monkeypatch.setattr(v, 'update_self',
                        lambda restart=False, defer=False: calls.append(1) or (True, 'restarting'))
    assert _wait(_restart())['status'] == 'done'
    monkeypatch.setattr(gui_api, '_RESTART_PENDING', time.monotonic() - 1)
    second = _wait(_restart())
    assert second['status'] == 'error'
    assert calls == [1]


def test_the_hold_is_a_finite_deadline_while_update_self_runs(restart_home, monkeypatch):
    seen = {}

    def fake_update_self(restart=False, defer=False):
        seen['pending'] = gui_api._RESTART_PENDING
        return False, 'boom'

    monkeypatch.setattr(v, 'update_self', fake_update_self)
    assert _wait(_restart())['status'] == 'error'
    assert seen['pending'] != float('inf')
    assert 0 < seen['pending'] - time.monotonic() <= 61


def test_a_failed_hand_off_releases_the_hold_under_the_jobs_lock(restart_home, monkeypatch):
    entered = threading.Event()
    go = threading.Event()

    def fake_update_self(restart=False, defer=False):
        entered.set()
        go.wait(5)
        return False, 'boom'

    monkeypatch.setattr(v, 'update_self', fake_update_self)
    jid = _restart()
    assert entered.wait(5)
    with gui_api._JOBS_LOCK:
        go.set()
        time.sleep(0.3)
        held = gui_api._RESTART_PENDING
    assert _wait(jid)['status'] == 'error'
    assert held != 0.0


def test_a_job_refused_during_a_staged_restart_says_it_is_staged(restart_home, monkeypatch):
    monkeypatch.setattr(gui_api, '_RESTART_PENDING', time.monotonic() + 30)
    with pytest.raises(gui_api.Conflict) as exc:
        gui_api.start_job('late job', lambda: None)
    msg = exc.value.body['error']
    assert 'archeus is restarting' not in msg
    assert 'staged' in msg and 'wait' in msg


def test_a_path_that_cannot_be_statted_keeps_its_prior_hash(monkeypatch):
    # Codex delta31: a symlink whose target raises PermissionError passes lstat but not stat
    def deny(path, *a, **k):
        raise PermissionError(13, 'denied')
    monkeypatch.setattr(w.os, 'stat', deny)
    assert w._kept_on_disk('anything') is True
