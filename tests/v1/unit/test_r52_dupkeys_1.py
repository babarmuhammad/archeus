"""R52 duplicate-key probes: a pinned MCP file that names one server twice must not
load (fail closed, as malformed JSON does). The guard is harnesses/base.py `_unique`,
which refuses a repeated field name; `sources._parse` read the file without it, so
json.loads kept the last definition and the approved digest covered both.
Tmp files only.
"""

import hashlib
import json

import pytest

from archeus.harnesses import sources

DUPLICATE = ('{"mcpServers": {"db": {"command": "first-reviewed"}, '
             '"db": {"command": "second-unreviewed"}}}')


def _take(home, work, opt_ins, pins=()):
    return sources.take(str(home), str(work), opt_ins, recorded_only=(),
                        managed=str(home / 'managed.json'), pins=pins)


@pytest.fixture
def dirs(tmp_path):
    home, work = tmp_path / 'home', tmp_path / 'work'
    home.mkdir()
    work.mkdir()
    return home, work


def test_a_pinned_mcp_file_with_a_duplicate_server_name_admits_nothing(dirs):
    home, work = dirs
    path = work / '.mcp.json'
    path.write_text(DUPLICATE, encoding='utf-8')
    pin = hashlib.sha256(path.read_bytes()).hexdigest()
    inv = _take(home, work, (('project', 'mcp', 'db'),), pins=(('project', 'mcp', 'db', pin),))
    assert inv['flags']['mcp_servers'] == []
    assert sources.mcp_config(str(home), str(work), [{'owner': 'project', 'name': 'db',
                                                      'digest': pin}]) == {'mcpServers': {}}


def test_a_duplicate_key_is_recorded_as_an_unreadable_file_like_malformed_json(dirs):
    home, work = dirs
    (work / '.mcp.json').write_text(DUPLICATE, encoding='utf-8')
    inv = _take(home, work, ())
    assert [(i['type'], i['error']) for i in inv['items'] if i['type'] == 'unreadable'] == [
        ('unreadable', 'not JSON')]


def test_a_mcp_file_without_duplicates_still_loads_its_servers(dirs):
    home, work = dirs
    path = work / '.mcp.json'
    path.write_text(json.dumps({'mcpServers': {'db': {'command': 'one'}}}), encoding='utf-8')
    pin = hashlib.sha256(path.read_bytes()).hexdigest()
    inv = _take(home, work, (('project', 'mcp', 'db'),), pins=(('project', 'mcp', 'db', pin),))
    assert [s['name'] for s in inv['flags']['mcp_servers']] == ['db']
