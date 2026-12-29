import subprocess

from test_gui_parity import Sandbox, _req, _seed, _serve, _wait_job


def test_plan_launch_does_not_start_a_session_when_the_edited_plan_is_not_saved(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, enc, _folder, _sids = _seed(sb, monkeypatch)
    from claude_sessions import config as config_mod2, plan_execute
    monkeypatch.setattr(config_mod2, 'get_claude_exe', lambda: r'C:\fake.exe')
    monkeypatch.setattr(plan_execute, 'write_plan_file', lambda *a: '')
    started = []
    monkeypatch.setattr(subprocess, 'Popen', lambda args, **k: started.append(args) or None)
    srv, base = _serve()
    try:
        code, d = _req(base + '/api/job', {'kind': 'plan_launch', 'path': actual, 'enc': enc,
                                           'cfgdir': str(sb.cfg), 'task': 'do a thing',
                                           'plan_text': '1. the plan the user edited'})
        st = _wait_job(base, d['job'], 'done', 'error')
        assert st['status'] == 'error'
        assert started == []
    finally:
        srv.shutdown()
