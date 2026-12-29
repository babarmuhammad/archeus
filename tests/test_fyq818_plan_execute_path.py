import os

from claude_sessions import config, launch, plan_execute, sessions, system_prompt


def test_provider_env_cannot_drop_the_project_extra_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda proj: ['/proj/tools'])
    monkeypatch.setattr(launch, 'project_add_dirs', lambda proj: [])
    monkeypatch.setattr(system_prompt, 'merged_system_prompt', lambda *a, **k: None)
    monkeypatch.setattr(plan_execute.store, 'workfile',
                        lambda project, name: str(tmp_path / name), raising=False)
    monkeypatch.setenv('PATH', '/usr/bin')
    _, env = plan_execute.build_exec_launch(str(tmp_path), str(tmp_path), 'task', '',
                                            prov_env={'PATH': '/provider/bin'})
    assert env['PATH'].split(os.pathsep)[0] == '/proj/tools'
