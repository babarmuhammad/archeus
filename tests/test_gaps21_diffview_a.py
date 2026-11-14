"""T-1697: gap probes for claude_sessions/diffview.py.

Selected branches (source lines in this worktree):
1. stat 41-45 and colorize 52-53: an added or removed line whose text starts with
   '++' or '--' is diffed as '+++' or '----' and taken for a file header. STRICT XFAIL.
2. unified and stat on None on both sides: empty, no crash.
3. CRLF text: no carriage return reaches the diff lines; a CRLF edit counts once each way.
4. a 300 000-character line: counted as one line and kept whole.
5. NUL bytes: record and read_version round-trip them.
6. CJK and ZWJ emoji: stat counts the changed line; record and read_version round-trip.
   The module has no display-width logic, so there is nothing else to probe.
7. versions 223 and last_change 300 with a non-object index row: must not raise. STRICT XFAIL.
8. read_version 233-234 with ts 'inf': must return '' like the other bad timestamps. STRICT XFAIL.

Covered elsewhere, not repeated: unified and stat on ordinary text and colorize tags
(tests/test_diffview.py:13-24), the snapshot round trip (:37), trim and index limits
(tests/test_gaps12_diffview_a.py), a non-list index (test_gaps12_diffview_a.py:100).
"""

import pytest

from claude_sessions import diffview as D


@pytest.mark.xfail(strict=True, reason=(
    "diffview.py:42-44 and :52-53: a diff line '+++x' or '----' is taken for a "
    "file header by stat() and colorize(), so the count and the colour are wrong"))
@pytest.mark.parametrize('old, new, expected', [
    ('a\n', 'a\n++counter\n', (1, 0)),
    ('a\n---\n', 'a\n', (0, 1)),
])
def test_stat_counts_lines_that_look_like_headers(old, new, expected):
    assert D.stat(old, new) == expected


def test_no_text_on_either_side_is_an_empty_diff():
    assert D.unified(None, None) == []
    assert D.stat(None, None) == (0, 0)
    assert D.stat('', 'x\n') == (1, 0)


def test_crlf_text_diffs_without_carriage_returns():
    old = 'one\r\ntwo\r\n'
    new = 'one\r\nthree\r\n'
    lines = D.unified(old, new, 'f')
    assert D.stat(old, new) == (1, 1)
    assert all('\r' not in ln for ln in lines)
    assert '-two' in lines and '+three' in lines


def test_a_very_long_line_is_one_line_and_is_kept_whole():
    long_line = 'x' * 300_000
    old = 'head\n'
    new = 'head\n' + long_line + '\n'
    assert D.stat(old, new) == (1, 0)
    assert any(long_line in ln for ln in D.colorize(D.unified(old, new, 'f')))


def test_nul_bytes_round_trip_through_a_snapshot(tmp_path):
    body = 'a\x00b\n'
    root = str(tmp_path)
    assert D.record(root, '', 'claude_md', body, 'new\n') is True
    ts = D.versions(root, '', 'claude_md')[0]['ts']
    assert D.read_version(root, '', 'claude_md', ts) == body
    assert D.stat(body, 'new\n') == (1, 1)


def test_wide_and_joined_characters_round_trip_and_count_as_one_line(tmp_path):
    old = '漢字 \U0001f1ef\U0001f1f5 \U0001f468‍\U0001f469‍\U0001f467\n'
    new = '漢字 \U0001f1ef\U0001f1f5 \U0001f468‍\U0001f469‍\U0001f466\n'
    root = str(tmp_path)
    assert D.stat(old, new) == (1, 1)
    assert D.record(root, '', 'system_prompt', old, new) is True
    ts = D.versions(root, '', 'system_prompt')[0]['ts']
    assert D.read_version(root, '', 'system_prompt', ts) == old


@pytest.mark.xfail(strict=True, reason=(
    "diffview.py:223 (versions) and :300 (last_change): _read_index keeps any list, "
    "so one non-object row raises AttributeError; only a non-list index is guarded"))
@pytest.mark.parametrize('call', ['versions', 'last_change'])
def test_a_non_object_index_row_does_not_raise(tmp_path, call):
    d = tmp_path / '.archeus' / 'snapshots'
    d.mkdir(parents=True)
    (d / 'index.json').write_text(
        '[{"key": "claude_md", "ts": 5, "added": 1, "removed": 0}, 1]', encoding='utf-8')
    (d / 'claude_md.5.prev').write_text('x', encoding='utf-8')
    getattr(D, call)(str(tmp_path), '', 'claude_md')


@pytest.mark.xfail(strict=True, reason=(
    "diffview.py:233-234: read_version catches TypeError and ValueError only, so "
    "int(float('inf')) raises OverflowError instead of returning ''"))
def test_an_infinite_timestamp_reads_as_gone(tmp_path):
    assert D.read_version(str(tmp_path), '', 'claude_md', 'inf') == ''
