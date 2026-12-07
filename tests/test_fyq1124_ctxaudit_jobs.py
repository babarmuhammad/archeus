"""fyq1124: CLAUDE.md prune and scaffold run as jobs; ctxaudit writers share the path lock."""
import os
import threading
import time

import pytest

from claude_sessions import claude_md as cm
from claude_sessions import config as cfg
from claude_sessions import ctxaudit, diffview, gui_api, sessions, workspace


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(cm, '_git', lambda args, repo: '')
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [])
    monkeypatch.setattr(cm, 'read_extra_paths', lambda proj_folder: [])
    monkeypatch.setattr(cfg, 'load_settings', lambda: {})
    monkeypatch.setattr(sessions, 'project_session_folders', lambda pf, *a, **k: [])
    monkeypatch.setattr(diffview, 'record', lambda *a, **k: None)
    monkeypatch.setattr(workspace, 'update_manifest', lambda *a, **k: None)
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: None)


def _known(monkeypatch, path):
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', str(path), 'enc', None)])


def _wait(jid):
    for _ in range(1000):
        job = gui_api._JOBS[jid]
        if job['status'] not in ('running', 'awaiting'):
            return job
        time.sleep(0.02)
    raise AssertionError('job did not finish')


def test_scaffold_returns_a_job_and_writes_the_same_bytes(offline, monkeypatch, tmp_path):
    direct = tmp_path / 'a' / 'alpha'
    direct.mkdir(parents=True)
    cm.scaffold_claude_md(str(direct), None)
    via_job = tmp_path / 'b' / 'alpha'
    via_job.mkdir(parents=True)
    _known(monkeypatch, via_job)

    gate = threading.Event()
    real = cm.scaffold_claude_md
    monkeypatch.setattr(cm, 'scaffold_claude_md',
                        lambda p, f: gate.wait(10) and real(p, f))
    out = gui_api.call(gui_api.api_claude_md_scaffold, {}, {'path': str(via_job), 'enc': 'enc'})
    assert out['ok'] and out['job']
    assert not (via_job / 'CLAUDE.md').exists(), 'the write must not happen on the request thread'
    gate.set()
    job = _wait(out['job'])
    assert job['status'] == 'done'
    assert (via_job / 'CLAUDE.md').read_bytes() == (direct / 'CLAUDE.md').read_bytes()


def test_prune_returns_a_job_and_writes_the_same_bytes(offline, monkeypatch, tmp_path):
    seed = tmp_path / 'seed'
    seed.mkdir()
    cm.scaffold_claude_md(str(seed), None)
    seeded = (seed / 'CLAUDE.md').read_bytes()
    direct = tmp_path / 'a' / 'alpha'
    via_job = tmp_path / 'b' / 'alpha'
    for d in (direct, via_job):
        d.mkdir(parents=True)
        (d / 'CLAUDE.md').write_bytes(seeded)
    cm.prune_claude_md(str(direct), None)
    _known(monkeypatch, via_job)

    out = gui_api.call(gui_api.api_ctxaudit_prune, {}, {'path': str(via_job), 'enc': 'enc'})
    assert out['ok'] and out['job']
    job = _wait(out['job'])
    assert job['status'] == 'done' and job['result']['ok'] is True
    assert (via_job / 'CLAUDE.md').read_bytes() == (direct / 'CLAUDE.md').read_bytes()


def test_prune_without_claude_md_reports_not_ok_on_the_job(offline, monkeypatch, tmp_path):
    proj = tmp_path / 'alpha'
    proj.mkdir()
    _known(monkeypatch, proj)
    out = gui_api.call(gui_api.api_ctxaudit_prune, {}, {'path': str(proj), 'enc': 'enc'})
    job = _wait(out['job'])
    assert job['result'] == {'ok': False, 'error': 'no CLAUDE.md in this project'}


def test_compact_section_and_keep_fence_do_not_lose_each_other(tmp_path, monkeypatch):
    md = tmp_path / 'CLAUDE.md'
    md.write_text('# P\n\ndeploy script here\n', encoding='utf-8')
    real_write = cfg.write_atomic
    rivals = []

    def write_with_rival(path, text, *a, **k):
        if not rivals:
            rival = threading.Thread(target=ctxaudit.append_compact_section, args=(str(tmp_path),))
            rivals.append(rival)
            rival.start()
            rival.join(0.5)      # with the path lock the rival waits here, until we have written
        return real_write(path, text, *a, **k)

    monkeypatch.setattr(cfg, 'write_atomic', write_with_rival)
    assert ctxaudit.protect_section(str(md), 'deploy script') is True
    rivals[0].join(10)
    final = md.read_text(encoding='utf-8')
    assert cfg._KEEP_START in final
    assert ctxaudit.COMPACT_HEADING in final, 'the compact section was lost'
