"""quota.py preflight decision path (quota.py 441-540): preflight, _apply,
_note_rotation, _ask, _pick_auto. Settings, account env, the prompt surfaces
and the rotation log are faked; the latch file is under tmp_path and the real
config dir is never read.

The cached-decision rotation event is a strict xfail (quota.py:481 and 498):
the cached path records the active account as the source, not the exhausted one.
"""

import time

import pytest

from claude_sessions import config as _c
from claude_sessions import quota, rotate

EXE = ['claude', '-p', 'x']


def _env(cfgdir):
    return {'CLAUDE_CONFIG_DIR': cfgdir}


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(_c, 'load_settings',
                        lambda: {'headless_quota': 'prompt'})
    monkeypatch.setattr(_c, 'account_env',
                        lambda cfgdir=None, harness=None: {'CLAUDE_CONFIG_DIR': cfgdir})
    monkeypatch.setattr(quota, '_interactive', lambda: False)
    monkeypatch.setattr(quota, '_job', lambda: None)
    monkeypatch.setattr(quota, 'headroom', lambda exclude=None: [])
    monkeypatch.setattr(rotate, 'spent', lambda cfgdir=None: False)
    quota.reset()
    yield
    quota.reset()


@pytest.fixture
def rec(monkeypatch):
    rec = {'report': [], 'note': [], 'ask': []}
    monkeypatch.setattr(quota, '_report', lambda why: rec['report'].append(why))
    monkeypatch.setattr(rotate, 'note',
                        lambda frm, to, why='': rec['note'].append((frm, to, why)))
    return rec


def _exhausted(monkeypatch, *cfgdirs):
    monkeypatch.setattr(quota, 'reason',
                        lambda cfgdir=None: 'limit full' if cfgdir in cfgdirs else '')


def _answer(monkeypatch, rec, *answers):
    queue = list(answers)

    def ask(why, alts, mode):
        rec['ask'].append((why, alts, mode))
        return queue.pop(0)
    monkeypatch.setattr(quota, '_ask', ask)


def test_fresh_decision_records_the_exhausted_account(monkeypatch, rec, tmp_path):
    b, c = str(tmp_path / 'b'), str(tmp_path / 'c')
    _exhausted(monkeypatch, b)
    _answer(monkeypatch, rec, c)
    assert quota.preflight(EXE, _env(b)) == (_env(c), '')
    assert rec['note'] == [(b, c, 'limit full')]


@pytest.mark.xfail(strict=True, reason=(
    "quota.py:481 reuses the cached decision through _apply without cfgdir, "
    "so quota.py:498 passes frm=None and rotate.py:403 names the ACTIVE account "
    "as the source instead of the exhausted one"))
def test_cached_decision_records_the_exhausted_account(monkeypatch, rec, tmp_path):
    b, c = str(tmp_path / 'b'), str(tmp_path / 'c')
    _exhausted(monkeypatch, b)
    quota._decided[quota._key(b)] = (c, time.time() + 900)
    assert quota.preflight(EXE, _env(b)) == (_env(c), '')
    assert rec['note'] == [(b, c, 'limit full')]


def test_preflight_off_and_no_reason_pass_through(monkeypatch, rec, tmp_path):
    b = str(tmp_path / 'b')
    _exhausted(monkeypatch, b)
    _answer(monkeypatch, rec, None)
    monkeypatch.setattr(_c, 'load_settings', lambda: {'headless_quota': 'off'})
    assert quota.preflight(EXE, _env(b)) == (_env(b), '')
    monkeypatch.setattr(_c, 'load_settings',
                        lambda: {'headless_quota': 'prompt'})
    _exhausted(monkeypatch)
    assert quota.preflight(EXE, _env(b)) == (_env(b), '')
    assert quota._decided == {}
    assert rec['ask'] == []


def test_preflight_provider_routed_call_passes(monkeypatch, rec, tmp_path):
    b = str(tmp_path / 'b')
    _exhausted(monkeypatch, b)
    _answer(monkeypatch, rec, None)
    env = {'CLAUDE_CONFIG_DIR': b, 'ANTHROPIC_BASE_URL': 'http://localhost:9'}
    assert quota.preflight(EXE, env) == (env, '')
    assert rec['ask'] == [] and rec['note'] == []


def test_preflight_non_claude_and_non_inference_pass(monkeypatch, rec, tmp_path):
    b = str(tmp_path / 'b')
    _exhausted(monkeypatch, b)
    _answer(monkeypatch, rec, None)
    assert quota.preflight(['claude', 'mcp', 'list'], _env(b)) == (_env(b), '')
    codex_env = {'CODEX_HOME': b}
    assert quota.preflight(['codex', 'exec', 'x'], codex_env) == (codex_env, '')
    assert rec['ask'] == [] and rec['report'] == []


def test_preflight_settings_failure_defaults_to_prompt(monkeypatch, rec, tmp_path):
    b = str(tmp_path / 'b')
    _exhausted(monkeypatch, b)
    _answer(monkeypatch, rec, None)

    def broken():
        raise OSError('settings unreadable')
    monkeypatch.setattr(_c, 'load_settings', broken)
    assert quota.preflight(EXE, _env(b)) == (_env(b), 'limit full')
    assert rec['ask'] == [('limit full', [], 'prompt')]


def test_cached_decision_reused_without_asking(monkeypatch, rec, tmp_path):
    b, c = str(tmp_path / 'b'), str(tmp_path / 'c')
    _exhausted(monkeypatch, b)
    _answer(monkeypatch, rec, c)
    first = quota.preflight(EXE, _env(b))
    second = quota.preflight(EXE, _env(b))
    assert first == second == (_env(c), '')
    assert [w for w, _a, _m in rec['ask']] == ['limit full']


def test_apply_blocked_and_run_anyway(rec, tmp_path):
    b = str(tmp_path / 'b')
    env = _env(b)
    assert quota._apply(None, env, 'limit full', b) == (env, 'limit full')
    assert rec['report'] == ['limit full']
    assert quota._apply('', env, 'limit full', b) == (env, '')
    assert rec['report'] == ['limit full'] and rec['note'] == []


def test_apply_switch_records_one_rotation(rec, tmp_path):
    b, c = str(tmp_path / 'b'), str(tmp_path / 'c')
    assert quota._apply(c, _env(b), 'limit full', b) == (_env(c), '')
    assert rec['note'] == [(b, c, 'limit full')]


def test_apply_switch_survives_a_rotate_error(monkeypatch, tmp_path):
    b, c = str(tmp_path / 'b'), str(tmp_path / 'c')

    def boom(frm, to, why=''):
        raise RuntimeError('event log locked')
    monkeypatch.setattr(rotate, 'note', boom)
    assert quota._apply(c, _env(b), 'limit full', b) == (_env(c), '')


def test_ask_routes_by_mode_and_context(monkeypatch, tmp_path):
    b = str(tmp_path / 'b')
    alts = [('b', b, 5.0)]
    monkeypatch.setattr(quota, '_pick_auto', lambda a: ('auto', a))
    monkeypatch.setattr(quota, '_ask_tui', lambda why, a: ('tui', why, a))
    monkeypatch.setattr(quota, '_ask_gui',
                        lambda job, why, a: ('gui', job, why, a))

    monkeypatch.setattr(quota, '_interactive', lambda: True)
    assert quota._ask('limit full', alts, 'auto') == ('auto', alts)
    assert quota._ask('limit full', alts, 'prompt') == ('tui', 'limit full', alts)

    monkeypatch.setattr(quota, '_interactive', lambda: False)
    monkeypatch.setattr(quota, '_job', lambda: 'JOB')
    assert quota._ask('limit full', alts, 'prompt') == (
        'gui', 'JOB', 'limit full', alts)
    assert quota._ask('limit full', [], 'prompt') is None

    monkeypatch.setattr(quota, '_job', lambda: None)
    assert quota._ask('limit full', alts, 'prompt') is None


def test_pick_auto_skips_spent_and_falls_back(monkeypatch, tmp_path):
    a, b, c = (str(tmp_path / n) for n in 'abc')
    alts = [('a', a, 1.0), ('b', b, 2.0), ('c', c, 3.0)]
    assert quota._pick_auto([]) is None

    monkeypatch.setattr(rotate, 'spent', lambda cfgdir=None: cfgdir == a)
    assert quota._pick_auto(alts) == b

    monkeypatch.setattr(rotate, 'spent', lambda cfgdir=None: True)
    assert quota._pick_auto(alts) == a

    def boom(cfgdir=None):
        raise RuntimeError('usage cache unreadable')
    monkeypatch.setattr(rotate, 'spent', boom)
    assert quota._pick_auto(alts) == a
