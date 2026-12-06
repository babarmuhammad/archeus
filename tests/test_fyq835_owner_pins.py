"""fyq835 OWNER pins: each finding below conflicts with a pinned test or an open
ruling. Strict xfail: the day the ruling lands and the fix is made, the marker
comes off."""

import inspect
import os

import pytest

from claude_sessions import config as _c
from claude_sessions import llmcall, provision, stats


@pytest.mark.xfail(strict=True, reason='OWNER: budget_args returns [] (no cap) for an unreadable '
                   'headless_budget_usd; tests/test_gaps13_llmcall_a.py:65-79 pins the fail-open '
                   'answer for "abc" and for a raising settings read')
def test_an_unreadable_budget_cap_falls_back_to_one_dollar(monkeypatch):
    monkeypatch.setattr(_c, 'load_settings', lambda: {'headless_budget_usd': 'abc'})
    assert llmcall.budget_args() == ['--max-budget-usd', '1']


@pytest.mark.xfail(strict=True, reason='OWNER: migrate.sweep closes its gate on a first crontab read '
                   'that gave no answer by design (docstring of migrate._mark_sweep_done, "unless a '
                   'WRITE failed"); tests/test_gaps3_claude_sessions_migrate_b.py pins the '
                   'no-crontab answer as nothing-to-do')
def test_an_unanswered_first_crontab_read_keeps_the_gate_open(monkeypatch, tmp_path):
    from claude_sessions import loops, migrate, proc
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'run', lambda argv, **kw: None)
    monkeypatch.setattr(loops, '_load', lambda cfgdir=None: [{'id': 'abc123', 'interval': '15m'}])
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    assert failed


@pytest.mark.xfail(strict=True, reason='OWNER: provision.apply calls review(name, marketplace) without '
                   'the account; tests/test_gaps6_claude_sessions_provision_b.py:137 pins the '
                   'two-argument review callable, so the account argument needs a ruling')
def test_the_plugin_review_is_given_the_account_being_provisioned():
    assert 'review(pname or key, mkt, cfgdir=cfgdir)' in inspect.getsource(provision.apply)


@pytest.mark.xfail(strict=True, reason='OWNER: stats.cache_file is a seam (tests/conftest.py:56,396-400, '
                   'tests/harness.py:190) set at import; a use-time path would ignore it and write '
                   'into a real account folder under test')
def test_the_stats_cache_follows_the_active_account(monkeypatch, tmp_path):
    other = tmp_path / 'other-account'
    other.mkdir()
    monkeypatch.setattr(_c, 'config_dir', str(other))
    monkeypatch.setattr(stats, '_disk_cache', {'p': {}})
    monkeypatch.setattr(stats, '_cache_dirty', True)
    stats.save_disk_cache()
    assert os.path.exists(os.path.join(str(other), 'archeus-stats-cache.json'))


@pytest.mark.xfail(strict=True, reason='OWNER: ai_generate_system_prompt treats an unreadable prior prompt '
                   'as absent and overwrites it; tests/test_gaps3_claude_sessions_system_prompt.py:'
                   'keeps-working pin and tests/test_gaps27_system_prompt_a.py directory pin assert '
                   'generation continues past an unreadable prior prompt')
def test_an_unreadable_system_prompt_is_not_overwritten(monkeypatch, tmp_path):
    from claude_sessions import memory, diffview, system_prompt
    sp = tmp_path / 'system-prompt.md'
    sp.write_text('the user prompt', encoding='utf-8')
    written = []
    monkeypatch.setattr(system_prompt, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(system_prompt, '_read_claude_md', lambda p: '')
    monkeypatch.setattr(system_prompt, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(system_prompt, 'pause', lambda *a, **k: None)
    monkeypatch.setattr(system_prompt, '_cls', lambda: None)

    def locked(path):
        raise PermissionError('locked')
    monkeypatch.setattr(system_prompt, '_read_prompt', locked)
    monkeypatch.setattr(memory, '_claude_stdin', lambda *a, **k: 'NEW PROMPT')
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    monkeypatch.setattr(_c, 'write_atomic', lambda p, t: written.append(p) or True)
    system_prompt.ai_generate_system_prompt(str(sp), 'proj', str(tmp_path), str(tmp_path))
    assert written == []
