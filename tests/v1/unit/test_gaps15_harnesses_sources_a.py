"""T-1509: uncovered branches of archeus/harnesses/sources.py lines 119-240 (_pinned_json,
_skills, _plugin_skills, _settings_items, _claude_mds, _isolated_why). Helpers are called
directly against tmp_path fakes: no account home, plugin install or subprocess.

Ranked as the card asks: fail-closed reads first, then parsing edges, then labels.
The card's probe 4 (an integer `skills` raising TypeError) is not pinned here: see the
report. Its place is taken by the declared-directory expansion at sources.py:161-162.
Settings are never written by this file except as tmp_path fixtures.
"""

import hashlib
import os
from pathlib import Path

from archeus.harnesses import sources as S


def _w(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))
    return path


def test_pinned_json_parses_only_bytes_that_match_the_pin(tmp_path):
    # sources.py:124-126: no pin, a changed file or a missing file loads nothing
    f = _w(tmp_path / '.mcp.json', '{"mcpServers": {"a": {}}}')
    digest = hashlib.sha256(f.read_bytes()).hexdigest()
    assert S._pinned_json(str(f), None) is None
    assert S._pinned_json(str(f), '0' * 64) is None
    assert S._pinned_json(str(tmp_path / 'absent.json'), digest) is None
    assert S._pinned_json(str(f), digest) == {'mcpServers': {'a': {}}}


def test_skills_lists_only_directories_that_hold_skill_md(tmp_path):
    # sources.py:137-143: a directory without SKILL.md and a loose file are omitted,
    # a missing or non-directory root gives []
    root = tmp_path / 'skills'
    _w(root / 'beta' / 'SKILL.md', 'x')
    _w(root / 'alpha' / 'SKILL.md', 'x')
    (root / 'empty').mkdir()
    _w(root / 'loose.txt', 'x')
    assert S._skills(str(root)) == ['alpha', 'beta']
    assert S._skills(str(tmp_path / 'absent')) == []
    assert S._skills(str(root / 'loose.txt')) == []


def test_declared_non_string_entries_are_skipped_and_a_bare_string_is_one_path(tmp_path):
    # sources.py:152-156: None and 3 are skipped; a bare string is one path, not a list
    p = tmp_path / 'plug'
    _w(p / 'one' / 'SKILL.md', 'x')
    assert S._plugin_skills(str(p), [None, 3, 'one']) == ['one']
    assert S._plugin_skills(str(p), 'one') == ['one']


def test_declared_directory_without_skill_md_brings_its_children(tmp_path):
    # sources.py:161-162: a declared directory holding skills, not a skill itself
    p = tmp_path / 'plug'
    _w(p / 'bundle' / 'x' / 'SKILL.md', 'x')
    _w(p / 'bundle' / 'y' / 'SKILL.md', 'x')
    assert S._plugin_skills(str(p), 'bundle') == ['x', 'y']


def test_declared_path_outside_the_plugin_is_not_read(tmp_path):
    # sources.py:154: _inside is false for ../escape, so its SKILL.md is never read
    p = tmp_path / 'plug'
    p.mkdir()
    _w(tmp_path / 'escape' / 'SKILL.md', '---\nname: stolen\n---\n')
    assert S._plugin_skills(str(p), '../escape') == []


def test_skill_name_comes_from_front_matter_else_from_the_directory(tmp_path):
    # sources.py:157-160: `name:` in the front matter wins; without it, the basename
    p = tmp_path / 'plug'
    _w(p / 'sk' / 'alpha' / 'SKILL.md', '---\nname: beta\n---\nbody\n')
    _w(p / 'sk' / 'gamma' / 'SKILL.md', '---\ndescription: none\n---\n')
    assert S._plugin_skills(str(p), ['sk/alpha', 'sk/gamma']) == ['beta', 'gamma']


def test_name_after_the_closing_fence_is_not_the_skill_name(tmp_path):
    # sources.py:159: only the front matter (before the closing ---) is searched
    p = tmp_path / 'plug'
    _w(p / 'delta' / 'SKILL.md', '---\ndescription: x\n---\nname: late\n')
    assert S._plugin_skills(str(p), 'delta') == ['delta']


def test_settings_items_skip_malformed_hooks_disabled_plugins_and_never_env():
    # sources.py:166-184: non-dict groups, non-dict hooks, a hook without a command, an
    # empty command, a non-list event value and a disabled plugin are skipped; env is never read
    d = {
        'hooks': {
            'PreToolUse': 'not-a-list',
            'Stop': [
                'not-a-group',
                {'hooks': ['not-a-hook', {'type': 'prompt'}, {'command': ''},
                           {'command': 'echo ok'}]},
            ],
        },
        'enabledPlugins': {'on@market': True, 'off@market': False},
        'permissions': {'allow': ['Bash(ls)']},
        'env': {'TOKEN': 'value-secret'},
    }
    assert S._settings_items(d) == [('hook', 'Stop: echo ok'), ('plugin', 'on@market'),
                                    ('permission', 'allow: Bash(ls)')]


def test_claude_mds_for_no_workdir_is_empty():
    # sources.py:217-218
    assert S._claude_mds(None) == []
    assert S._claude_mds('') == []


def test_claude_mds_lists_workdir_then_each_ancestor_and_stops_below_the_root(tmp_path):
    # sources.py:219-229: the three workdir entries first, then each ancestor with its full
    # path as label; the filesystem root's own CLAUDE.md is not reached
    wd = tmp_path / 'a' / 'b'
    out = S._claude_mds(str(wd))
    assert out[:3] == [
        ('project', 'CLAUDE.md', os.path.join(str(wd), 'CLAUDE.md')),
        ('project', '.claude/CLAUDE.md', os.path.join(str(wd), '.claude', 'CLAUDE.md')),
        ('local', 'CLAUDE.local.md', os.path.join(str(wd), 'CLAUDE.local.md')),
    ]
    ancestor = os.path.join(str(tmp_path / 'a'), 'CLAUDE.md')
    assert out[3] == ('project', ancestor, ancestor)
    assert len(out) % 3 == 0
    root_md = os.path.join(Path(tmp_path).anchor, 'CLAUDE.md')
    assert all(path != root_md for _src, _label, path in out)


def test_isolated_why_names_the_reason_per_source_and_type():
    # sources.py:232-239 (ADR-0053 A2)
    assert S._isolated_why('project', 'mcp_server') == S.ISOLATED_NO_MCP
    assert S._isolated_why('user', 'hook') == S.ISOLATED_NOT_MATERIALISED
    assert S._isolated_why('plugin:x@m', 'skill') == S.ISOLATED_NOT_MATERIALISED
    assert S._isolated_why('project', 'plugin') == S.ISOLATED_NOT_MATERIALISED
    assert S._isolated_why('local', 'plugin') == S.ISOLATED_NOT_MATERIALISED
    assert S._isolated_why('project', 'skill') is None
