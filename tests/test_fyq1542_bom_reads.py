"""fyq1542 (from Qwen review T-2748, triage rows 2 and 5): text reads that miss BOM and UTF-16 files.

Row 2: textdecode drops every BOM-less UTF-16 reading that contains a NUL, so a JSON state file
       padded with trailing NUL code units is quarantined. The trailing padding is stripped before
       judging; NULs inside the text still refuse the reading.
Row 5: tags.json, session-agents.json, session-providers.json and connections-cache.json are read
       with encoding='utf-8', so a UTF-8 BOM or UTF-16 file reads as empty. They go through the
       jsonstore parser instead.

Everything runs in tmp_path; the payloads are built at run time.
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from claude_sessions import connections, jsonstore, sessions, textdecode  # noqa: E402


def test_a_padded_bomless_utf16_json_loads_through_jsonstore(tmp_path):
    # Trailing NUL code units are padding, not text: the payload must load, not be quarantined.
    data = {'a': 1, 'b': 'x'}
    path = tmp_path / 'state.json'
    path.write_bytes(json.dumps(data).encode('utf-16-le') + b'\x00\x00')

    assert jsonstore.load(str(path), default={}) == data
    assert path.exists()
    assert not list(tmp_path.glob('state.json.corrupt-*'))


def test_a_nul_inside_the_text_still_refuses_the_bomless_reading():
    # 'a\x00b' has a NUL between two characters: no reading of it is text, so none is returned.
    assert textdecode.bomless_utf16('a\x00b'.encode('utf-16-le')) is None


@pytest.mark.parametrize('bom_encoding', ['utf-8-sig', 'utf-16'], ids=['utf8-bom', 'utf16-bom'])
def test_tags_json_with_a_bom_returns_its_tags(tmp_path, bom_encoding):
    tags = {'sid-1': ['alpha', 'beta']}
    (tmp_path / 'tags.json').write_bytes(json.dumps(tags).encode(bom_encoding))

    assert sessions.load_tags(str(tmp_path)) == tags


@pytest.mark.parametrize('bom_encoding', ['utf-8-sig', 'utf-16'], ids=['utf8-bom', 'utf16-bom'])
@pytest.mark.parametrize('loader, name', [
    (sessions.load_session_agents, 'session-agents.json'),
    (sessions.load_session_providers, 'session-providers.json'),
], ids=['agents', 'providers'])
def test_session_records_with_a_bom_return_their_content(tmp_path, bom_encoding, loader, name):
    record = {'sid-1': 'value'}
    (tmp_path / name).write_bytes(json.dumps(record).encode(bom_encoding))

    assert loader(str(tmp_path)) == record


@pytest.mark.parametrize('bom_encoding', ['utf-8-sig', 'utf-16'], ids=['utf8-bom', 'utf16-bom'])
def test_connections_cache_with_a_bom_is_read(tmp_path, bom_encoding):
    cache = {'nodes': [], 'meta': {'signature': 'x'}}
    path = connections._cache_path(str(tmp_path), '')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(json.dumps(cache).encode(bom_encoding))

    assert connections._load_cache(str(tmp_path), '') == cache
