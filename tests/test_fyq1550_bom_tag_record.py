"""fyq1550 (from fyq1542 hand-back): tags and record readers refuse UTF-8 BOM files.

_tags_file_kind and _load_record opened files with encoding='utf-8', so a BOM-prefixed
tags.json or session-agents.json failed json.load: the tags writer refused to save over it
and the record writer treated it as unreadable. They now read with 'utf-8-sig', as the
sibling readers already do.

Everything runs in tmp_path; the payloads are built at run time.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from claude_sessions import sessions  # noqa: E402


def test_tags_file_kind_accepts_a_utf8_bom_object(tmp_path):
    path = tmp_path / 'tags.json'
    path.write_bytes(json.dumps({'sid-1': ['alpha']}).encode('utf-8-sig'))

    assert sessions._tags_file_kind(str(path)) is True


def test_load_record_reads_a_utf8_bom_object(tmp_path):
    record = {'sid-1': 'value'}
    path = tmp_path / 'session-agents.json'
    path.write_bytes(json.dumps(record).encode('utf-8-sig'))

    assert sessions._load_record(str(path)) == record


def test_save_tags_over_a_bom_file_is_not_refused(tmp_path):
    (tmp_path / 'tags.json').write_bytes(json.dumps({'sid-1': ['alpha']}).encode('utf-8-sig'))

    assert sessions.save_tags(str(tmp_path), {'sid-1': ['alpha', 'beta']}) is not False
    assert json.loads((tmp_path / 'tags.json').read_text(encoding='utf-8')) == {'sid-1': ['alpha', 'beta']}


def test_save_session_agents_over_a_bom_file_is_not_refused(tmp_path):
    (tmp_path / 'session-agents.json').write_bytes(json.dumps({'sid-1': ['a']}).encode('utf-8-sig'))

    assert sessions.save_session_agents(str(tmp_path), 'sid-2', ['b']) is not False
    assert json.loads((tmp_path / 'session-agents.json').read_text(encoding='utf-8')) == {
        'sid-1': ['a'], 'sid-2': ['b']}
