import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox
from claude_sessions import ctxaudit, hooks


def test_an_unreadable_hook_config_is_listed_not_omitted(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')

    def boom(cfgdir=None):
        raise OSError('simulated unreadable settings')
    monkeypatch.setattr(hooks, '_load', boom)
    items = ctxaudit.audit_items(actual, folder, settings={})
    rows = [i for i in items if i['label'].startswith('hook SessionStart')]
    assert rows and any('could not' in w for w in rows[0]['warnings'])
