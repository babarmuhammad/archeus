"""R52 hunt D probes for claude_sessions/hooks.py and agents.py.

Each probe states the correct behaviour and is a strict xfail until the defect is
fixed (or, for a product decision, stays xfail with an owner question). Everything
runs in tmp_path: settings and agent folders are built there, the model call and
the UI prompts are stubbed, and no account home is read.
"""

import json
import os

import pytest

from claude_sessions import agents
from claude_sessions import hooks
from claude_sessions import memory


def _settings(tmp_path, body):
    (tmp_path / 'settings.json').write_text(json.dumps(body), encoding='utf-8')
    return tmp_path


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='hooks._ai_hook appends to settings hooks without the shape '
                          'guard add_hook uses, so a list-shaped hooks block crashes')
def test_ai_hook_leaves_a_non_object_hooks_block_alone(tmp_path, monkeypatch):
    cfg = _settings(tmp_path, {'hooks': []})
    monkeypatch.setattr(hooks, 'text_input', lambda *a, **k: 'log every stop')
    monkeypatch.setattr(hooks, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(memory, '_claude_json',
                        lambda *a, **k: {'event': 'Stop', 'command': 'echo done', 'matcher': ''})
    monkeypatch.setattr('claude_sessions.claude_md._pager_confirm',
                        lambda *a, **k: True)

    hooks._ai_hook(str(cfg))

    assert json.loads((cfg / 'settings.json').read_text(encoding='utf-8')) == {'hooks': []}


@pytest.mark.xfail(strict=True,
                   reason='sync_project_agents trusts the project manifest: a name it lists '
                          'is removed even when the file is the user\'s own, so a forged '
                          'manifest deletes a user agent')
def test_sync_keeps_a_user_agent_that_a_manifest_merely_names(tmp_path):
    project = tmp_path / 'proj'
    dest = project / '.claude' / 'agents'
    dest.mkdir(parents=True)
    mine = dest / 'mine.md'
    mine.write_text('---\nname: mine\n---\n\nmy own agent\n', encoding='utf-8')
    (dest / agents._MANIFEST).write_text(json.dumps(['mine.md']), encoding='utf-8')

    agents.sync_project_agents(str(project), [], routed=False)

    assert mine.read_text(encoding='utf-8').endswith('my own agent\n')
