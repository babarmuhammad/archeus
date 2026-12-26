"""R52 probes for claude_sessions/agents.py (frontmatter read and file naming),
themes.py (hex colour parsing) and sessions.py (a transcript with a damaged tail).

Every probe here is a branch no existing test names. Round-5 defect fixed on this
branch: themes._rgb refused any hex length other than 3, 4, 6 or 8 by silently
masking it into a colour.

Every other probe is a branch no existing test names. Every file lives under tmp_path.
"""

import json

import pytest

from claude_sessions import agents
from claude_sessions import sessions
from claude_sessions import themes


@pytest.mark.parametrize('h', ['#12345', '#1234567', '#ffffffffff', '#ffffffffffff'])
def test_a_hex_colour_of_an_unsupported_length_is_refused(h):
    try:
        themes._rgb(h)
    except ValueError:
        return
    assert False, h


def test_short_and_alpha_hex_colours_drop_alpha_and_expand_digits():
    assert themes._rgb('#f80') == (255, 136, 0)
    assert themes._rgb('#ff8000ff') == (255, 128, 0)


def test_agent_file_with_a_bom_and_crlf_frontmatter_reads_its_fields(tmp_path):
    p = tmp_path / 'a.md'
    p.write_bytes(b'\xef\xbb\xbf---\r\nname: reviewer\r\ndescription: looks at diffs\r\n---\r\n\r\nBody\r\n')
    meta, body = agents.parse_agent(str(p))
    assert meta == {'name': 'reviewer', 'description': 'looks at diffs'}
    assert body.strip() == 'Body'


def test_agent_file_without_a_closing_fence_has_no_meta_and_keeps_the_whole_text(tmp_path):
    text = '---\nname: broken\nno closing fence here\n'
    p = tmp_path / 'b.md'
    p.write_text(text, encoding='utf-8')
    meta, body = agents.parse_agent(str(p))
    assert meta == {}
    assert body == text


def test_agent_file_name_cannot_leave_its_folder_and_device_names_are_renamed():
    assert agents._slug('../../etc/x') == 'etc-x'
    assert agents._slug('CON') == 'con-agent'
    assert agents._slug('') == 'agent'


def test_a_transcript_with_a_truncated_and_invalid_tail_keeps_the_good_records(tmp_path):
    good = json.dumps({'type': 'user', 'message': {'role': 'user', 'content': 'first question'}})
    p = tmp_path / 's.jsonl'
    p.write_bytes(good.encode('utf-8') + b'\n' + b'{"type": "user", "mess\x00\xff\xfe')
    s = sessions.get_session_stats(str(p))
    assert s['preview'] == 'first question'


def test_a_transcript_that_vanishes_reads_as_empty_stats(tmp_path):
    s = sessions.get_session_stats(str(tmp_path / 'gone.jsonl'))
    assert s['count'] == 0
    assert s['preview'] == ''
