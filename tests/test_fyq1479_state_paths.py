"""fyq1479: state-file and path defects from the Qwen reviews T-2721 and T-2728."""

import os
import subprocess
import sys

import pytest

from claude_sessions import diskgc, gui_api, memhub

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_sweep_keeps_a_list_form_last_session_store_and_its_sessions(tmp_path):
    projects = tmp_path / 'projects'
    enc = projects / 'proj-1'
    enc.mkdir(parents=True)
    (projects / 'last-session.json').write_text(
        '[{"session_id": "sid-live", "project_path": "/p", "timestamp": 1}]', encoding='utf-8')
    transcript = enc / 'sid-live.jsonl'
    transcript.write_text('{}\n', encoding='utf-8')
    old = os.path.getmtime(transcript) - 100 * 86400
    os.utime(transcript, (old, old))

    res = diskgc.run(days=30, apply=True, cfgdir=str(tmp_path))

    assert (projects / 'last-session.json').is_file()
    assert not list(projects.glob('last-session.json.corrupt-*'))
    assert len(res['accounts']) == 1
    assert res['accounts'][0]['kept_referenced'] == 1
    assert transcript.is_file()


def test_gui_import_of_jsonstore_works_in_a_fresh_process_without_config_dir(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ('CLAUDE_CONFIG_DIR', 'PYTHONPATH')}
    env['HOME'] = env['USERPROFILE'] = str(tmp_path)
    code = 'import sys; sys.path.insert(0, %r); import claude_sessions.jsonstore' % ROOT
    r = subprocess.run([sys.executable, '-I', '-c', code], env=env, cwd=str(tmp_path),
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr


def test_memory_toggles_refuses_a_path_that_is_not_a_known_project(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(memhub, 'set_memory_rules', lambda *a: calls.append(a))
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_memory_toggles, {},
                     {'rules': True, 'path': str(tmp_path / 'not-a-project')})
    assert calls == []
