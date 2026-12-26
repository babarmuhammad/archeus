import pytest

from claude_sessions import config, gui_api, plan_execute, store, ui
from claude_sessions.paths import encode_component


@pytest.mark.parametrize('call', ['plan', 'council'])
def test_a_background_planning_call_uses_the_settings_of_its_own_account(call, tmp_path, monkeypatch):
    cwd = str(tmp_path / 'repo')
    seen = []
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'claude.exe')
    monkeypatch.setattr(plan_execute, 'save_plan', lambda *a: True)
    monkeypatch.setattr(ui, 'run_with_progress_stdin', lambda args, *a, **k: seen.append(args) or ('p', False))
    monkeypatch.setattr(gui_api, '_run_cancellable', lambda args, **k: seen.append(args) or 'p')

    def ask(account):
        if call == 'plan':
            plan_execute._plan('task', 'm', cwd, cfgdir=account)
        else:
            plan_execute._headless('m', 'hi', cwd, cfgdir=account)
        return seen[-1]

    one, two = str(tmp_path / 'one'), str(tmp_path / 'two')
    folder = store.project_folder(one, encode_component(cwd))
    settings = tmp_path / 'one' / 'projects' / encode_component(cwd) / 'claude-settings.json'
    settings.parent.mkdir(parents=True)
    settings.write_text('{}', encoding='utf-8')
    assert str(settings).startswith(folder)
    args = ask(one)
    assert args[args.index('--settings') + 1] == str(settings)
    assert '--settings' not in ask(two)
