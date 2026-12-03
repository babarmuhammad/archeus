"""T-3147: the autoMode menu's Reset row must ask before removing the account's rules.

ui._automode_menu called automode.reset(cfgdir) straight from the pick. Every other
removal in the product confirms with danger=True. Probes:
 1. decline: confirm() answers No, automode.reset is never called (RED before the fix)
 2. confirm: confirm() asks with danger=True and answers Yes, reset runs once (GREEN control)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import automode  # noqa: E402
from claude_sessions import config as _c  # noqa: E402
from claude_sessions import ui  # noqa: E402


def _rig(monkeypatch, tmp_path, answer):
    cfgdir = str(tmp_path / 'acct')
    resets, asked = [], []
    answers = iter([('acct', 'work', cfgdir), 'reset', 'back'])
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [('work', cfgdir)])
    monkeypatch.setattr(automode, 'default_mode', lambda d=None: None)
    monkeypatch.setattr(automode, 'environment', lambda d=None: [])
    monkeypatch.setattr(automode, 'reset', lambda d=None: resets.append(d) or (True, 'reset'))
    monkeypatch.setattr(ui, 'menu', lambda *a, **k: next(answers))
    monkeypatch.setattr(ui, 'flash', lambda *a, **k: None)

    def fake_confirm(question, **k):
        asked.append(k)
        return answer
    monkeypatch.setattr(ui, 'confirm', fake_confirm)
    return cfgdir, resets, asked


def test_declining_the_reset_confirm_keeps_the_rules(monkeypatch, tmp_path):
    cfgdir, resets, asked = _rig(monkeypatch, tmp_path, answer=False)
    ui._automode_menu()
    assert asked == [{'danger': True}]
    assert resets == []


def test_confirming_the_reset_runs_it_once(monkeypatch, tmp_path):
    cfgdir, resets, asked = _rig(monkeypatch, tmp_path, answer=True)
    ui._automode_menu()
    assert asked == [{'danger': True}]
    assert resets == [cfgdir]
