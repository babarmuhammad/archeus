"""fyq1131: a guard written by an earlier Archeus version is still Archeus's.

The old block-rm-rf command (commit 3f23fea7, claude_sessions/hooks.py) is written
into a temp settings.json. Re-adding the template must replace that entry in place,
not add a second one, and removing the hook must remove the old entry.
"""

import json

import pytest

from claude_sessions import gui_api, hooks

OLD_RM_PATTERN = (r'\b(?:rm(?=\s)(?=[^;&|\n]*(?:\s-\w*[rR]|\s--recursive))'
                  r'(?=[^;&|\n]*(?:\s-\w*[fF]|\s--force))'
                  r'|(?i:remove-item(?=\s)(?=[^;&|\n]*\s-recurse\b)(?=[^;&|\n]*\s-force\b)))')
OLD_CMD = hooks._py_hook('guard_hook.py', 'command "%s" "rm -rf blocked"' % OLD_RM_PATTERN, fail=2)


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    d = tmp_path / 'claude'
    d.mkdir()
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(d))
    entry = {'matcher': 'Bash', 'hooks': [{'type': 'command', 'command': OLD_CMD}]}
    (d / 'settings.json').write_text(json.dumps({'hooks': {'PreToolUse': [entry]}}), encoding='utf-8')
    return d


def _rm_entries(cfg):
    s = json.loads((cfg / 'settings.json').read_text(encoding='utf-8'))
    return [e for e in s.get('hooks', {}).get('PreToolUse', [])
            if any('rm -rf blocked' in h.get('command', '') for h in e.get('hooks', []))]


def test_re_adding_the_template_replaces_the_old_guard_in_place(cfg):
    gui_api.api_hooks_template({}, {'key': 'block-rm-rf', 'cfgdir': str(cfg)})
    entries = _rm_entries(cfg)
    assert len(entries) == 1
    assert entries[0]['hooks'][0]['command'] == hooks.TEMPLATES['block-rm-rf']['entry']['hooks'][0]['command']


def test_removing_the_old_guard_removes_it(cfg):
    assert len(_rm_entries(cfg)) == 1
    assert hooks.remove_hook('PreToolUse', 0, enabled=True, cfgdir=str(cfg))
    assert _rm_entries(cfg) == []
