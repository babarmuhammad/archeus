"""The plan timeout ceiling is its own constant, not proc.RUN_LIMIT."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as _c
from claude_sessions import plan_execute
from claude_sessions import proc


def _clean_env(monkeypatch):
    monkeypatch.delenv('ARCHEUS_PLAN_TIMEOUT', raising=False)
    monkeypatch.setattr(_c, 'load_settings', lambda: {})


def test_ceiling_is_its_own_named_constant():
    """The cap is PLAN_TIMEOUT_MAX=3600 in plan_execute, not proc.RUN_LIMIT."""
    assert plan_execute.PLAN_TIMEOUT_MAX == 3600


def test_env_value_above_ceiling_is_capped_to_3600(monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.setenv('ARCHEUS_PLAN_TIMEOUT', '7200')
    assert plan_execute._env_timeout() == 3600
    assert plan_execute._plan_timeout() == 3600


def test_env_value_of_3000_is_kept(monkeypatch):
    """3000 used to be silently cut to proc.RUN_LIMIT (1800)."""
    _clean_env(monkeypatch)
    monkeypatch.setenv('ARCHEUS_PLAN_TIMEOUT', '3000')
    assert plan_execute._env_timeout() == 3000
    assert plan_execute._plan_timeout() == 3000


def test_settings_value_above_ceiling_is_capped_and_3000_kept(monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.setattr(_c, 'load_settings', lambda: {'plan_timeout_sec': 7200})
    assert plan_execute._plan_timeout() == 3600
    monkeypatch.setattr(_c, 'load_settings', lambda: {'plan_timeout_sec': 3000})
    assert plan_execute._plan_timeout() == 3000


def test_proc_run_limit_change_does_not_move_the_ceiling(monkeypatch):
    """Changing the pip-restore limit must not move the plan ceiling in
    either direction: a lower RUN_LIMIT must not clamp, a higher one must
    not raise the cap above 3600."""
    _clean_env(monkeypatch)
    monkeypatch.setattr(proc, 'RUN_LIMIT', 100)
    monkeypatch.setenv('ARCHEUS_PLAN_TIMEOUT', '3000')
    assert plan_execute._env_timeout() == 3000
    assert plan_execute._plan_timeout() == 3000
    monkeypatch.setenv('ARCHEUS_PLAN_TIMEOUT', '7200')
    assert plan_execute._env_timeout() == 3600
    assert plan_execute._plan_timeout() == 3600
    monkeypatch.delenv('ARCHEUS_PLAN_TIMEOUT')
    monkeypatch.setattr(_c, 'load_settings', lambda: {'plan_timeout_sec': 3000})
    assert plan_execute._plan_timeout() == 3000


def test_default_is_unchanged(monkeypatch):
    _clean_env(monkeypatch)
    assert plan_execute._PLAN_TIMEOUT == 900
    assert plan_execute._plan_timeout() == 900
    assert plan_execute._env_timeout() == 900


def test_bad_values_still_fall_back_to_the_default(monkeypatch):
    """Bad/zero/negative values keep their existing handling: default 900."""
    _clean_env(monkeypatch)
    monkeypatch.setenv('ARCHEUS_PLAN_TIMEOUT', 'not-a-number')
    assert plan_execute._env_timeout() == 900
    assert plan_execute._plan_timeout() == 900
    monkeypatch.setenv('ARCHEUS_PLAN_TIMEOUT', '0')
    assert plan_execute._env_timeout() == 900
    assert plan_execute._plan_timeout() == 900
    monkeypatch.setenv('ARCHEUS_PLAN_TIMEOUT', '-5')
    assert plan_execute._env_timeout() == 900
    assert plan_execute._plan_timeout() == 900
    _clean_env(monkeypatch)
    monkeypatch.setattr(_c, 'load_settings', lambda: {'plan_timeout_sec': 'abc'})
    assert plan_execute._plan_timeout() == 900
