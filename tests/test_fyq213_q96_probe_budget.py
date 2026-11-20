"""fyq213 probes for owner answer Q96: provider_probe reads an explicit 0 as the
default (`or 3`, `or 45`) and accepts negatives. Absent keys keep the defaults.
Strict xfails until the fix flips them. The job closure is captured instead of
run on a thread, and test_live is faked, so nothing reaches a network.
"""

import time

import pytest

from claude_sessions import gui_api, omniroute


@pytest.fixture
def probe_env(monkeypatch):
    jobs, probed, seen = [], [], []

    def fake_start(label, fn, inputs=None):
        jobs.append(fn)
        return 'job'

    def fake_live(base, mid, api_key='', timeout=30):
        probed.append(mid)
        return True, mid, ''

    real = omniroute.probe_models

    def spy(base, ids, api_key='', **kw):
        seen.append(kw)
        return real(base, ids, api_key, **kw)

    monkeypatch.setattr(gui_api, 'start_job', fake_start)
    monkeypatch.setattr(gui_api, '_job_profile',
                        lambda b: {'base_url': 'http://probe.invalid', 'api_key': 'k'})
    monkeypatch.setattr(omniroute, 'test_live', fake_live)
    monkeypatch.setattr(omniroute, 'load_alive', lambda: {})
    monkeypatch.setattr(omniroute, 'save_dead', lambda res, clear=False: None)
    monkeypatch.setattr(omniroute, 'probe_models', spy)
    return jobs, probed, seen


def _models(n):
    return ['m%d' % i for i in range(n)]


def test_q96_absent_keys_keep_the_defaults(probe_env):
    jobs, _probed, seen = probe_env
    gui_api.api_job_start(None, {'kind': 'provider_probe', 'models': _models(5), 'full': True})
    jobs[0]()
    assert seen[0]['want'] == 3
    assert seen[0]['budget'] == 45
    assert seen[0]['timeout'] == 15


@pytest.mark.xfail(strict=True, reason="Q96: explicit budget 0 is read as 45 s, so real billed probes still run")
def test_q96_explicit_zero_budget_probes_nothing(probe_env, monkeypatch):
    jobs, probed, _seen = probe_env
    monkeypatch.setattr(time, 'time', lambda: 1000.0)   # fixed clock: elapsed is exactly 0
    gui_api.api_job_start(None, {'kind': 'provider_probe', 'models': _models(5),
                                 'budget': 0, 'full': True})
    jobs[0]()
    assert probed == []


@pytest.mark.xfail(strict=True, reason="Q96: explicit want 0 is read as 3, so only three candidates are probed")
def test_q96_explicit_zero_want_means_all_candidates(probe_env):
    jobs, _probed, seen = probe_env
    gui_api.api_job_start(None, {'kind': 'provider_probe', 'models': _models(5),
                                 'want': 0, 'full': True})
    jobs[0]()
    assert seen[0]['want'] == 0


@pytest.mark.xfail(strict=True, reason="Q96: a negative budget is accepted instead of refused")
@pytest.mark.parametrize('name', ['budget', 'want'])
def test_q96_negative_budget_or_want_is_refused(probe_env, name):
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_job_start(None, {'kind': 'provider_probe', name: -1})
