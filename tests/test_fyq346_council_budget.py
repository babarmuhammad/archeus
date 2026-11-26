import time

from claude_sessions import plan_execute


def test_council_spends_one_plan_timeout_across_all_its_calls(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(plan_execute, '_plan_timeout', lambda: 100)

    def fake_headless(model, prompt, cwd, prov_env=None, cfgdir='', prof=None,
                      timeout=None):
        clock[0] += 100 if timeout is None else timeout
        return ''

    monkeypatch.setattr(plan_execute, '_headless', fake_headless)

    plan = 'x' * 60
    assert plan_execute.optimize_plan_council('task', plan, '/cwd') == plan
    assert clock[0] <= 100
