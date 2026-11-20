"""fyq182 hunt: strict xfail probes for claude_sessions/gui_api.py and web/app.js.

Each probe fails today for the stated reason (run with --runxfail to see it).
Faked: the hook file loader and setter, the agent writer and folder, the skill
folder, the usage entry list. Nothing spawns a process or touches a real account.
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from claude_sessions import agents, gui_api, hooks, skills  # noqa: E402

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), 'claude_sessions', 'web', 'app.js')


@pytest.mark.xfail(strict=True, reason="usage/daily: a negative days reaches timedelta and raises OverflowError (500)")
def test_usage_daily_negative_days_is_bad_request(monkeypatch):
    monkeypatch.setattr(gui_api, '_entries', lambda hid='': [])
    with pytest.raises(ValueError):
        gui_api.call(gui_api.api_usage_daily, {'days': '-1000000000000'}, None)


@pytest.mark.xfail(strict=True, reason="hooks/label: index -1 is accepted and labels the last hook")
def test_hooks_label_negative_index_is_not_found(monkeypatch):
    calls = []
    entries = [{'hooks': [{'type': 'command', 'command': 'first'}]},
               {'hooks': [{'type': 'command', 'command': 'second'}]}]
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {'hooks': {'Stop': entries}})
    monkeypatch.setattr(hooks, 'set_label', lambda *a, **k: calls.append((a, k)))
    out = gui_api.api_hooks_label({}, {'event': 'Stop', 'index': -1, 'name': 'x'})
    assert out['ok'] is False
    assert calls == []


@pytest.mark.xfail(strict=True, reason="agent create: a failed write still answers ok true")
def test_agent_create_reports_failed_write(monkeypatch, tmp_path):
    monkeypatch.setattr(agents, 'user_agents_dir', lambda: str(tmp_path))
    monkeypatch.setattr(agents, 'write_agent', lambda *a, **k: False)
    out = gui_api.api_agent_create({}, {'name': 'reader', 'description': 'd', 'scope': 'user'})
    assert out['ok'] is False


@pytest.mark.xfail(strict=True, reason="check_params: a non-string body/text/interval reaches str methods and 500s")
def test_non_string_body_field_is_bad_request(monkeypatch, tmp_path):
    monkeypatch.setattr(skills, 'personal_dir', lambda cfgdir=None: str(tmp_path))
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_skill_create, {}, {'name': 'x', 'scope': 'user', 'body': 5})
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_loop_start, {},
                     {'path': 'p', 'enc': 'e', 'kind': 'schedule', 'interval': 5})


@pytest.mark.xfail(strict=True, reason="web/app.js: a failed memory toggle is toasted with the green ok class")
def test_failed_toast_is_not_styled_ok():
    with open(WEB, encoding='utf-8') as f:
        src = f.read()
    bad = re.findall(r"toast\(r\.ok\?'[^']*':'Failed','ok'\)", src)
    assert bad == []
