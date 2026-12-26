"""pv20-fyq1232 (P24 C3): the archeus_update job downloads without installing, a
restart is refused while other jobs run, and the update status carries the failed
marker and the staged flag. Fakes only: no pip, no network, no relaunch; the
archeus home is a temp folder.
"""
import inspect
import json
import os
import threading
import time

import pytest

from claude_sessions import config as config_mod
from claude_sessions import gui_api
from claude_sessions import jsonstore
from claude_sessions import notify
from claude_sessions import versions as v


def _no_install(*args, **kwargs):
    raise AssertionError('this job must not install')


@pytest.fixture
def home(monkeypatch, tmp_path):
    monkeypatch.setattr(config_mod, 'config_dir', str(tmp_path / 'home'))
    monkeypatch.setattr(notify, 'job_finished', lambda *a, **k: None)
    monkeypatch.setattr(v, 'self_install_mode', lambda: 'pip')
    monkeypatch.setattr(v, 'self_installed', lambda: '1.6.0')
    monkeypatch.setattr(v, 'update_self', _no_install)
    monkeypatch.setattr(v, 'download_update', _no_install)
    return tmp_path / 'home'


def _run(body):
    jid = gui_api.api_job_start({}, dict(body, kind='archeus_update'))['job']
    for _ in range(1000):
        job = gui_api._job(jid)
        if job['status'] not in ('running', 'awaiting'):
            return job
        time.sleep(0.01)
    raise AssertionError('the archeus_update job did not finish')


def test_download_job_returns_with_the_staged_version_and_never_installs(home, monkeypatch):
    monkeypatch.setattr(v, 'download_update', lambda: '/staged/1.7.0')
    job = _run({'restart': False})
    assert job['status'] == 'done', job['error']
    assert '1.7.0' in job['result']['message']


def test_a_failed_download_is_an_error_of_the_job(home, monkeypatch):
    monkeypatch.setattr(v, 'download_update', lambda: None)
    job = _run({'restart': False})
    assert job['status'] == 'error'
    assert 'download' in job['error']


def test_pipx_download_job_downloads_nothing_and_says_restart_upgrades(home, monkeypatch):
    monkeypatch.setattr(v, 'self_install_mode', lambda: 'pipx')
    job = _run({'restart': False})
    assert job['status'] == 'done', job['error']
    assert 'pipx' in job['result']['message']


def test_restart_is_refused_while_another_job_runs_and_names_it(home):
    gate = threading.Event()
    gui_api.start_job('Building modules', lambda: gate.wait(5))
    try:
        job = _run({'restart': True})
    finally:
        gate.set()
    assert job['status'] == 'error'
    assert 'Building modules' in job['error']


def test_restart_runs_the_restart_install_when_nothing_else_runs(home, monkeypatch):
    calls = []
    monkeypatch.setattr(v, 'update_self', lambda **k: (calls.append(k) or (True, 'Installing')))
    job = _run({'restart': True})
    assert job['status'] == 'done', job['error']
    assert calls == [{'restart': True}]


def test_update_self_has_no_wait_parameter():
    assert 'wait' not in inspect.signature(v.update_self).parameters


def test_self_update_state_reports_staged_and_failed_without_deleting_the_marker(home, monkeypatch):
    monkeypatch.setattr(v, 'self_status', lambda refresh=False: {'update': True, 'latest': '1.7.0'})
    jsonstore.save(v._self_cache_path(), {'latest': '1.7.0', 'fetched': 0})
    os.makedirs(v._staged_folder('1.7.0'))
    marker = v._update_failed_path()
    os.makedirs(os.path.dirname(marker), exist_ok=True)
    with open(marker, 'w', encoding='utf-8') as f:
        f.write('boom\n')
    state = gui_api._self_update_state(refresh=False)
    assert state['staged'] is True
    assert state['update_failed'] is True
    assert state['update_log'] == v._update_log_path()
    assert os.path.isfile(marker)
    json.dumps(state)
