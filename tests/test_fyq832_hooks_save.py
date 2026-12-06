import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import gui_api, hooks


def test_template_install_reports_a_refused_settings_write(monkeypatch, tmp_path):
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {})
    monkeypatch.setattr(hooks, '_save', lambda d, cfgdir=None: False)
    r = gui_api.api_hooks_template({}, {'key': 'block-rm-rf', 'cfgdir': str(tmp_path)})
    assert r.get('ok') is False


def test_purge_reports_a_refused_settings_write(monkeypatch, tmp_path):
    cmd = 'python broken.py'
    d = {'hooks': {'PreToolUse': [{'matcher': '', 'hooks': [{'type': 'command', 'command': cmd}]}]}}
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: d)
    monkeypatch.setattr(hooks, '_is_broken', lambda c: c == cmd)
    monkeypatch.setattr(hooks, '_archeus_wrote', lambda h: True)
    monkeypatch.setattr(hooks, '_save', lambda d, cfgdir=None: False)
    r = gui_api.api_hooks_purge({}, {'cfgdir': str(tmp_path)})
    assert r.get('ok') is False
