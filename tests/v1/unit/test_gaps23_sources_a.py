"""Gap probes for archeus/harnesses/sources.py (T-1728).

Malformed source files: a permission list written as a string, a plugin manifest
whose `skills` is not a list, and an account MCP table that is a list. Every home
is a tmp_path tree, and `managed` is pointed at a file that does not exist so the
host's own managed settings are never read.
"""

import json
import os

import pytest

from archeus.harnesses import sources as S


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(data if isinstance(data, str) else json.dumps(data))


def _take(home, opt_ins=(), **kw):
    return S.take(str(home), None, list(opt_ins),
                  managed=str(home / 'no-managed.json'), **kw)


def test_an_account_mcp_table_that_is_a_list_admits_no_server(tmp_path):
    _write(str(tmp_path / '.claude.json'), {'mcpServers': ['db']})
    inv = _take(tmp_path, [('account', 'mcp', 'db')])
    found = [i for i in inv['items'] if i['type'] == 'mcp_server']
    assert [(i['name'], i['status']) for i in found] == [('db', 'not_found')]
    assert inv['flags']['mcp_servers'] == []


@pytest.mark.xfail(strict=True, reason="archeus/harnesses/sources.py:182 iterates a string "
                   "`permissions.allow` one character at a time: 'allow: B', 'allow: a', ...")
def test_a_permission_list_written_as_a_string_is_not_split_into_characters():
    items = S._settings_items({'permissions': {'allow': 'Bash(ls)'}})
    names = [name for kind, name in items if kind == 'permission']
    assert names in ([], ['allow: Bash(ls)'])


@pytest.mark.xfail(strict=True, reason="archeus/harnesses/sources.py:152 iterates a non-list "
                   "plugin manifest `skills` value: TypeError out of take")
@pytest.mark.parametrize('declared', [5, True])
def test_a_non_list_skills_value_in_a_plugin_manifest_does_not_stop_take(tmp_path, declared):
    home = tmp_path / 'home'
    plugin = home / 'plugins' / 'pl' / '1'
    _write(str(plugin / '.claude-plugin' / 'plugin.json'), {'name': 'pl', 'skills': declared})
    _write(str(home / 'plugins' / 'installed_plugins.json'),
           {'version': 2, 'plugins': {'pl@m': [{'installPath': str(plugin)}]}})
    _write(str(home / 'settings.json'), {'enabledPlugins': {'pl@m': True}})
    inv = _take(home)
    assert [i['name'] for i in inv['items'] if i['type'] == 'plugin'] == ['pl@m']
